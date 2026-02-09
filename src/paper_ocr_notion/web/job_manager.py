"""JobManager — in-process background job queue."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from paper_ocr_notion.ocr.base import OCRProvider
from paper_ocr_notion.ocr.models import OCROptions
from paper_ocr_notion.targets.base import UploadTarget
from paper_ocr_notion.targets.models import PaperMetadata
from paper_ocr_notion.web.models import JobState, PaperProcessingResult

logger = logging.getLogger(__name__)


class JobManager:
    """Manages background OCR → Notion upload jobs."""

    def __init__(
        self,
        ocr_provider: OCRProvider,
        upload_target: UploadTarget,
        max_concurrent: int = 3,
    ) -> None:
        self._ocr = ocr_provider
        self._target = upload_target
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._jobs: dict[str, JobState] = {}

    def create_job(
        self,
        files: list[tuple[str, Path]],
        metadata_list: list[PaperMetadata | None] | None = None,
    ) -> str:
        job_id = str(uuid.uuid4())
        metas = metadata_list or [None] * len(files)
        results = [
            PaperProcessingResult(filename=name)
            for name, _ in files
        ]
        self._jobs[job_id] = JobState(
            job_id=job_id,
            status="pending",
            total=len(files),
            results=results,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        task = asyncio.create_task(
            self._process_job(job_id, files, metas)
        )
        task.add_done_callback(
            lambda t: self._on_task_done(job_id, t)
        )
        logger.info("Job %s created, %d file(s)", job_id, len(files))
        return job_id

    def get_job(self, job_id: str) -> JobState | None:
        return self._jobs.get(job_id)

    async def _process_job(
        self,
        job_id: str,
        files: list[tuple[str, Path]],
        metadata_list: list[PaperMetadata | None],
    ) -> None:
        job = self._jobs[job_id]
        job.status = "processing"
        logger.info("Job %s started, %d file(s)", job_id, len(files))

        try:
            tasks = [
                self._process_file(job, i, name, path, meta)
                for i, ((name, path), meta) in enumerate(zip(files, metadata_list))
            ]
            await asyncio.gather(*tasks, return_exceptions=True)

            succeeded = sum(1 for r in job.results if r.status == "success")
            failed = sum(1 for r in job.results if r.status == "failed")
            job.status = "done" if failed < job.total else "failed"
            logger.info(
                "Job %s finished: status=%s succeeded=%d failed=%d",
                job_id, job.status, succeeded, failed,
            )
        except Exception:
            job.status = "failed"
            logger.exception("Job %s crashed unexpectedly", job_id)
        finally:
            if job.status not in ("done", "failed"):
                job.status = "failed"
                logger.error("Job %s forced to failed (non-terminal state)", job_id)

    async def _process_file(
        self,
        job: JobState,
        index: int,
        filename: str,
        file_path: Path,
        metadata: PaperMetadata | None,
    ) -> None:
        result = job.results[index]
        async with self._semaphore:
            try:
                result.status = "processing"
                result.stage = "ocr_processing"
                logger.info("File %s: OCR started", filename)
                ocr_result = await self._ocr.ocr_from_file(file_path)
                result.ocr_task_id = ocr_result.task_id
                logger.info("File %s: OCR done (task=%s)", filename, ocr_result.task_id)

                result.stage = "uploading_to_notion"
                logger.info("File %s: uploading to Notion", filename)
                meta = metadata or PaperMetadata(title=filename.rsplit(".", 1)[0])
                page_info = await self._target.upload_paper(meta, ocr_result)
                result.notion_page_url = page_info.url
                result.status = "success"
                result.stage = "done"
                logger.info("File %s: success, url=%s", filename, page_info.url)

            except Exception as exc:
                result.status = "failed"
                result.error = str(exc) or repr(exc)
                logger.exception("File %s: failed", filename)

    def _on_task_done(self, job_id: str, task: asyncio.Task) -> None:
        if task.cancelled():
            job = self._jobs.get(job_id)
            if job and job.status not in ("done", "failed"):
                job.status = "failed"
                logger.warning("Job %s task was cancelled", job_id)
        elif task.exception():
            job = self._jobs.get(job_id)
            if job and job.status not in ("done", "failed"):
                job.status = "failed"
                logger.error(
                    "Job %s task exception: %s", job_id, task.exception()
                )

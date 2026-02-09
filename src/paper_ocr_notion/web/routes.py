"""FastAPI routes for web upload interface."""

import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, List

from paper_ocr_notion.targets.models import PaperMetadata
from paper_ocr_notion.web.models import HealthResponse, UploadResponse

if TYPE_CHECKING:
    from paper_ocr_notion.web.job_manager import JobManager

logger = logging.getLogger(__name__)


def create_routes(job_manager: "JobManager"):
    """Create and return a FastAPI APIRouter with upload endpoints."""
    from fastapi import APIRouter, File, HTTPException, UploadFile

    router = APIRouter(prefix="/api")

    @router.post("/upload", response_model=UploadResponse, status_code=202)
    async def upload_files(files: List[UploadFile] = File(...)):
        saved: list[tuple[str, Path]] = []
        for f in files:
            if not f.filename or not f.filename.lower().endswith(".pdf"):
                raise HTTPException(
                    status_code=422,
                    detail=f"Only PDF files accepted: {f.filename}",
                )
            tmp = NamedTemporaryFile(suffix=".pdf", delete=False)
            content = await f.read()
            tmp.write(content)
            tmp.close()
            saved.append((f.filename, Path(tmp.name)))

        job_id = job_manager.create_job(saved)
        return UploadResponse(job_id=job_id)

    @router.get("/jobs/{job_id}")
    async def get_job(job_id: str):
        job = job_manager.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        logger.debug(
            "Job %s poll: status=%s, files=%s",
            job_id, job.status,
            [(r.filename, r.status, r.stage) for r in job.results],
        )
        return job

    @router.get("/health", response_model=HealthResponse)
    async def health_check():
        try:
            notion_ok = await job_manager._target.health_check()
        except Exception:
            notion_ok = False
        return HealthResponse(mineru=True, notion=notion_ok)

    return router

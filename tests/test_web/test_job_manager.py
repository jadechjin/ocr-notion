"""Tests for JobManager."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata
from paper_ocr_notion.web.job_manager import JobManager


def _mock_ocr():
    provider = AsyncMock()
    provider.ocr_from_file = AsyncMock(
        return_value=OCRResult(task_id="t-1", markdown="# Test")
    )
    return provider


def _mock_target():
    target = AsyncMock()
    target.upload_paper = AsyncMock(
        return_value=NotionPageInfo(
            page_id="p-1",
            url="https://notion.so/p-1",
            title="Paper",
            block_count=5,
            created_at="2024-01-01",
        )
    )
    target.health_check = AsyncMock(return_value=True)
    return target


class TestJobManager:
    @pytest.mark.asyncio
    async def test_create_and_complete_job(self, tmp_path: Path):
        pdf1 = tmp_path / "a.pdf"
        pdf1.write_bytes(b"%PDF-1.4")
        pdf2 = tmp_path / "b.pdf"
        pdf2.write_bytes(b"%PDF-1.4")

        jm = JobManager(ocr_provider=_mock_ocr(), upload_target=_mock_target())
        job_id = jm.create_job([("a.pdf", pdf1), ("b.pdf", pdf2)])

        assert job_id is not None
        # Wait for async processing
        await asyncio.sleep(0.5)
        job = jm.get_job(job_id)
        assert job is not None
        assert job.status == "done"
        assert len(job.results) == 2
        for r in job.results:
            assert r.status == "success"
            assert r.notion_page_url == "https://notion.so/p-1"

    @pytest.mark.asyncio
    async def test_partial_failure(self, tmp_path: Path):
        pdf1 = tmp_path / "a.pdf"
        pdf1.write_bytes(b"%PDF-1.4")
        pdf2 = tmp_path / "b.pdf"
        pdf2.write_bytes(b"%PDF-1.4")

        ocr = AsyncMock()
        ocr.ocr_from_file = AsyncMock(
            side_effect=[
                OCRResult(task_id="t-1", markdown="ok"),
                RuntimeError("OCR failed"),
            ]
        )
        jm = JobManager(ocr_provider=ocr, upload_target=_mock_target())
        job_id = jm.create_job([("a.pdf", pdf1), ("b.pdf", pdf2)])

        await asyncio.sleep(0.5)
        job = jm.get_job(job_id)
        assert job.status == "done"  # not all failed
        statuses = [r.status for r in job.results]
        assert "success" in statuses
        assert "failed" in statuses

    @pytest.mark.asyncio
    async def test_job_not_found(self):
        jm = JobManager(ocr_provider=_mock_ocr(), upload_target=_mock_target())
        assert jm.get_job("nonexistent") is None

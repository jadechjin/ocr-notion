"""Tests for web data models."""

from paper_ocr_notion.web.models import (
    HealthResponse,
    JobState,
    PaperProcessingResult,
    ProcessingReport,
    UploadResponse,
)


class TestPaperProcessingResult:
    def test_defaults(self):
        r = PaperProcessingResult(filename="paper.pdf")
        assert r.filename == "paper.pdf"
        assert r.status == "pending"
        assert r.error == ""

    def test_failed(self):
        r = PaperProcessingResult(
            filename="bad.pdf", status="failed", error="OCR timeout"
        )
        assert r.status == "failed"


class TestJobState:
    def test_defaults(self):
        j = JobState(job_id="j-1")
        assert j.status == "pending"
        assert j.total == 0
        assert j.results == []


class TestProcessingReport:
    def test_construction(self):
        report = ProcessingReport(
            job_id="j-1", total=3, succeeded=2, failed=1, skipped=0, results=[]
        )
        assert report.total == 3


class TestUploadResponse:
    def test_construction(self):
        r = UploadResponse(job_id="j-1")
        assert r.job_id == "j-1"


class TestHealthResponse:
    def test_construction(self):
        h = HealthResponse(mineru=True, notion=False)
        assert h.mineru is True
        assert h.notion is False

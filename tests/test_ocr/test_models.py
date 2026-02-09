"""Tests for OCR data models."""

from paper_ocr_notion.ocr.models import (
    OCRImage,
    OCROptions,
    OCRResult,
    OCRSection,
    OCRTable,
    OCRTaskStatus,
)


class TestOCROptions:
    def test_defaults(self):
        opts = OCROptions()
        assert opts.model_version == "vlm"
        assert opts.is_ocr is True
        assert opts.enable_formula is True
        assert opts.enable_table is True
        assert opts.language == "en"
        assert opts.page_ranges is None
        assert opts.timeout_s == 300
        assert opts.poll_interval_s == 5

    def test_custom_values(self):
        opts = OCROptions(model_version="pipeline", language="zh", timeout_s=600)
        assert opts.model_version == "pipeline"
        assert opts.language == "zh"
        assert opts.timeout_s == 600


class TestOCRTaskStatus:
    def test_defaults(self):
        status = OCRTaskStatus(task_id="t-123")
        assert status.task_id == "t-123"
        assert status.state == "pending"
        assert status.extracted_pages == 0
        assert status.total_pages == 0
        assert status.err_msg == ""

    def test_failed_state(self):
        status = OCRTaskStatus(
            task_id="t-456", state="failed", err_msg="unsupported format"
        )
        assert status.state == "failed"
        assert status.err_msg == "unsupported format"

    def test_progress(self):
        status = OCRTaskStatus(
            task_id="t-789", state="running", extracted_pages=5, total_pages=10
        )
        assert status.extracted_pages == 5
        assert status.total_pages == 10


class TestOCRSection:
    def test_construction(self):
        sec = OCRSection(heading="Introduction", level=1, content="Some text")
        assert sec.heading == "Introduction"
        assert sec.level == 1


class TestOCRImage:
    def test_defaults(self):
        img = OCRImage(url="https://example.com/img.png")
        assert img.alt_text == ""
        assert img.caption == ""


class TestOCRTable:
    def test_construction(self):
        tbl = OCRTable(headers=["A", "B"], rows=[["1", "2"]])
        assert len(tbl.headers) == 2
        assert tbl.rows[0] == ["1", "2"]
        assert tbl.caption == ""


class TestOCRResult:
    def test_minimal(self):
        result = OCRResult(task_id="t-1", markdown="# Hello")
        assert result.task_id == "t-1"
        assert result.markdown == "# Hello"
        assert result.sections == []
        assert result.images == []
        assert result.tables == []
        assert result.metadata == {}

    def test_full(self):
        result = OCRResult(
            task_id="t-2",
            markdown="# Test\nContent",
            sections=[OCRSection(heading="Test", level=1, content="Content")],
            images=[OCRImage(url="https://img.com/a.png")],
            tables=[OCRTable(headers=["X"], rows=[["1"]])],
            metadata={"page_count": 5},
        )
        assert len(result.sections) == 1
        assert len(result.images) == 1
        assert len(result.tables) == 1
        assert result.metadata["page_count"] == 5

    def test_serialization_round_trip(self):
        result = OCRResult(task_id="t-3", markdown="test")
        data = result.model_dump()
        restored = OCRResult.model_validate(data)
        assert restored == result

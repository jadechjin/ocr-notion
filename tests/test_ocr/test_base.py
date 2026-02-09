"""Tests for OCRProvider protocol."""

from pathlib import Path

from paper_ocr_notion.ocr.base import OCRProvider
from paper_ocr_notion.ocr.models import OCROptions, OCRResult, OCRTaskStatus


class _ValidProvider:
    async def ocr_from_url(self, url: str, options: OCROptions | None = None) -> OCRResult:
        return OCRResult(task_id="t", markdown="")

    async def ocr_from_file(self, file_path: Path, options: OCROptions | None = None) -> OCRResult:
        return OCRResult(task_id="t", markdown="")

    async def get_task_status(self, task_id: str) -> OCRTaskStatus:
        return OCRTaskStatus(task_id=task_id)


class _MissingMethod:
    async def ocr_from_url(self, url: str, options: OCROptions | None = None) -> OCRResult:
        return OCRResult(task_id="t", markdown="")


class TestOCRProviderProtocol:
    def test_valid_provider_isinstance(self):
        provider = _ValidProvider()
        assert isinstance(provider, OCRProvider)

    def test_missing_method_not_instance(self):
        incomplete = _MissingMethod()
        assert not isinstance(incomplete, OCRProvider)

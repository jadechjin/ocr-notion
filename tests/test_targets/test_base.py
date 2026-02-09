"""Tests for UploadTarget protocol."""

from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.targets.base import UploadTarget
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata


class _ValidTarget:
    async def upload_paper(
        self, metadata: PaperMetadata, content: OCRResult
    ) -> NotionPageInfo:
        return NotionPageInfo(
            page_id="p", url="u", title="t", block_count=0, created_at="now"
        )

    async def check_duplicate(self, doi: str) -> str | None:
        return None

    async def health_check(self) -> bool:
        return True


class _MissingMethod:
    async def upload_paper(
        self, metadata: PaperMetadata, content: OCRResult
    ) -> NotionPageInfo:
        return NotionPageInfo(
            page_id="p", url="u", title="t", block_count=0, created_at="now"
        )


class TestUploadTargetProtocol:
    def test_valid_target_isinstance(self):
        assert isinstance(_ValidTarget(), UploadTarget)

    def test_missing_method_not_instance(self):
        assert not isinstance(_MissingMethod(), UploadTarget)

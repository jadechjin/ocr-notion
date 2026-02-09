"""ContentUploader skill — upload OCR results to a target."""

from __future__ import annotations

from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.targets.base import UploadTarget
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata


class ContentUploader:
    """Upload paper content to an upload target (e.g., Notion)."""

    def __init__(self, target: UploadTarget) -> None:
        self._target = target

    async def upload(
        self, metadata: PaperMetadata, content: OCRResult
    ) -> NotionPageInfo:
        return await self._target.upload_paper(metadata, content)

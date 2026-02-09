"""UploadTarget protocol definition."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata


@runtime_checkable
class UploadTarget(Protocol):
    """Protocol for upload target adapters."""

    async def upload_paper(
        self, metadata: PaperMetadata, content: OCRResult
    ) -> NotionPageInfo: ...

    async def check_duplicate(self, doi: str) -> str | None: ...

    async def health_check(self) -> bool: ...

"""OCRProvider protocol definition."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable

from paper_ocr_notion.ocr.models import OCROptions, OCRResult, OCRTaskStatus


@runtime_checkable
class OCRProvider(Protocol):
    """Protocol for OCR provider adapters."""

    async def ocr_from_url(
        self, url: str, options: OCROptions | None = None
    ) -> OCRResult: ...

    async def ocr_from_file(
        self, file_path: Path, options: OCROptions | None = None
    ) -> OCRResult: ...

    async def get_task_status(self, task_id: str) -> OCRTaskStatus: ...

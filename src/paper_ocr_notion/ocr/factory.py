"""Factory for creating OCR provider instances."""

from __future__ import annotations

from typing import TYPE_CHECKING

from paper_ocr_notion.exceptions import PermanentExternalError
from paper_ocr_notion.ocr.mineru_adapter import MineruAdapter

if TYPE_CHECKING:
    from paper_ocr_notion.ocr.base import OCRProvider


class OCRConfigError(PermanentExternalError):
    """Invalid OCR configuration."""


def create_ocr_provider(
    provider: str = "mineru",
    pipeline_id: str = "",
    base_url: str = "https://mineru.net/api/kie",
    request_timeout_s: int = 30,
) -> OCRProvider:
    if not pipeline_id:
        raise OCRConfigError("OCR pipeline_id is required")
    if provider != "mineru":
        raise OCRConfigError(f"Unknown OCR provider: {provider}")
    return MineruAdapter(
        pipeline_id=pipeline_id,
        base_url=base_url,
        request_timeout_s=request_timeout_s,
    )

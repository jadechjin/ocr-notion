"""Factory for creating upload target instances."""

from __future__ import annotations

from typing import TYPE_CHECKING

from paper_ocr_notion.exceptions import PermanentExternalError
from paper_ocr_notion.targets.notion_adapter import NotionAdapter

if TYPE_CHECKING:
    from paper_ocr_notion.config import NotionConfig
    from paper_ocr_notion.targets.base import UploadTarget


class TargetConfigError(PermanentExternalError):
    """Invalid upload target configuration."""


def create_upload_target(config: NotionConfig) -> UploadTarget:
    if not config.api_token:
        raise TargetConfigError("Notion api_token is required")
    if not config.database_id:
        raise TargetConfigError("Notion database_id is required")
    return NotionAdapter(config=config)

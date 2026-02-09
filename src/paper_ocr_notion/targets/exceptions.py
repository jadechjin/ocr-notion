"""Exception hierarchy for upload targets."""

from __future__ import annotations

from paper_ocr_notion.exceptions import (
    ExternalServiceError,
    PermanentExternalError,
    TransientExternalError,
)


class NotionError(ExternalServiceError):
    """Base for all Notion-specific errors."""


class NotionAuthError(PermanentExternalError):
    """Authentication failure (401)."""


class NotionRateLimitError(TransientExternalError):
    """Rate limit exceeded (429)."""


class NotionNotFoundError(PermanentExternalError):
    """Resource not found (404 — database or page)."""

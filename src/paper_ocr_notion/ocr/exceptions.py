"""Exception hierarchy for OCR providers."""

from __future__ import annotations

from paper_ocr_notion.exceptions import (
    ExternalServiceError,
    PermanentExternalError,
    TransientExternalError,
)


class OCRError(ExternalServiceError):
    """Base for all OCR-specific errors."""


class OCRAuthError(PermanentExternalError):
    """Authentication or authorization failure (401/403)."""


class OCRTimeoutError(TransientExternalError):
    """Poll timeout exceeded while waiting for OCR task."""


class OCRTaskFailedError(PermanentExternalError):
    """OCR task ended with state=failed."""


class OCRUploadError(TransientExternalError):
    """File upload to pre-signed URL failed."""


class OCRRateLimitError(TransientExternalError):
    """Rate limit hit (429)."""


class OCRFileError(PermanentExternalError):
    """Invalid file (wrong type, too large, missing)."""

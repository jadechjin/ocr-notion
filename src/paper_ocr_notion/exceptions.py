"""Shared exception base classes for external service errors."""

from __future__ import annotations


class ExternalServiceError(Exception):
    """Base for all external service errors."""


class TransientExternalError(ExternalServiceError):
    """Retryable external service error (429, 500, 503, timeout)."""


class PermanentExternalError(ExternalServiceError):
    """Non-retryable external service error (401, 403, 404, bad input)."""

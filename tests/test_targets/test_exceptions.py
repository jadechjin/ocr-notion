"""Tests for target exception hierarchy."""

from paper_ocr_notion.exceptions import (
    ExternalServiceError,
    PermanentExternalError,
    TransientExternalError,
)
from paper_ocr_notion.targets.exceptions import (
    NotionAuthError,
    NotionError,
    NotionNotFoundError,
    NotionRateLimitError,
)


class TestNotionExceptionHierarchy:
    def test_notion_error_is_external_service_error(self):
        assert issubclass(NotionError, ExternalServiceError)

    def test_auth_is_permanent(self):
        err = NotionAuthError("401")
        assert isinstance(err, PermanentExternalError)

    def test_rate_limit_is_transient(self):
        err = NotionRateLimitError("429")
        assert isinstance(err, TransientExternalError)

    def test_not_found_is_permanent(self):
        err = NotionNotFoundError("404")
        assert isinstance(err, PermanentExternalError)

    def test_messages_preserved(self):
        for cls in [NotionAuthError, NotionRateLimitError, NotionNotFoundError]:
            assert str(cls("msg")) == "msg"

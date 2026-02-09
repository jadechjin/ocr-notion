"""Tests for shared exception hierarchy."""

from paper_ocr_notion.exceptions import (
    ExternalServiceError,
    PermanentExternalError,
    TransientExternalError,
)


class TestExceptionHierarchy:
    def test_transient_is_external_service_error(self):
        err = TransientExternalError("timeout")
        assert isinstance(err, ExternalServiceError)
        assert isinstance(err, Exception)

    def test_permanent_is_external_service_error(self):
        err = PermanentExternalError("auth failed")
        assert isinstance(err, ExternalServiceError)
        assert isinstance(err, Exception)

    def test_transient_not_permanent(self):
        err = TransientExternalError("429")
        assert not isinstance(err, PermanentExternalError)

    def test_permanent_not_transient(self):
        err = PermanentExternalError("401")
        assert not isinstance(err, TransientExternalError)

    def test_message_preserved(self):
        msg = "service unavailable"
        err = TransientExternalError(msg)
        assert str(err) == msg

    def test_catch_base_catches_both(self):
        errors = [TransientExternalError("a"), PermanentExternalError("b")]
        for err in errors:
            try:
                raise err
            except ExternalServiceError:
                pass  # expected

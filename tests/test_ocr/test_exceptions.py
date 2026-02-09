"""Tests for OCR exception hierarchy."""

from paper_ocr_notion.exceptions import (
    ExternalServiceError,
    PermanentExternalError,
    TransientExternalError,
)
from paper_ocr_notion.ocr.exceptions import (
    OCRAuthError,
    OCRError,
    OCRFileError,
    OCRRateLimitError,
    OCRTaskFailedError,
    OCRTimeoutError,
    OCRUploadError,
)


class TestOCRExceptionHierarchy:
    def test_ocr_error_is_external_service_error(self):
        assert issubclass(OCRError, ExternalServiceError)

    def test_auth_is_permanent(self):
        err = OCRAuthError("401 unauthorized")
        assert isinstance(err, PermanentExternalError)
        assert not isinstance(err, TransientExternalError)

    def test_timeout_is_transient(self):
        err = OCRTimeoutError("poll exceeded 300s")
        assert isinstance(err, TransientExternalError)
        assert not isinstance(err, PermanentExternalError)

    def test_task_failed_is_permanent(self):
        err = OCRTaskFailedError("unsupported format")
        assert isinstance(err, PermanentExternalError)

    def test_upload_error_is_transient(self):
        err = OCRUploadError("upload failed")
        assert isinstance(err, TransientExternalError)

    def test_rate_limit_is_transient(self):
        err = OCRRateLimitError("429")
        assert isinstance(err, TransientExternalError)

    def test_file_error_is_permanent(self):
        err = OCRFileError("not a PDF")
        assert isinstance(err, PermanentExternalError)

    def test_messages_preserved(self):
        msg = "detailed error info"
        for cls in [OCRAuthError, OCRTimeoutError, OCRTaskFailedError,
                    OCRUploadError, OCRRateLimitError, OCRFileError]:
            assert str(cls(msg)) == msg

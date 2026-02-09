"""Tests for OCR factory."""

import pytest

from paper_ocr_notion.ocr.factory import OCRConfigError, create_ocr_provider
from paper_ocr_notion.ocr.mineru_adapter import MineruAdapter


class TestCreateOCRProvider:
    def test_creates_mineru_adapter(self):
        provider = create_ocr_provider(pipeline_id="pipe-123")
        assert isinstance(provider, MineruAdapter)

    def test_empty_pipeline_id_raises(self):
        with pytest.raises(OCRConfigError, match="pipeline_id is required"):
            create_ocr_provider(pipeline_id="")

    def test_unknown_provider_raises(self):
        with pytest.raises(OCRConfigError, match="Unknown OCR provider"):
            create_ocr_provider(provider="deepdoc", pipeline_id="pipe-123")

    def test_custom_base_url(self):
        provider = create_ocr_provider(
            pipeline_id="pipe-123",
            base_url="https://mineru.net/api/kie",
        )
        assert isinstance(provider, MineruAdapter)
        assert provider._base_url == "https://mineru.net/api/kie"

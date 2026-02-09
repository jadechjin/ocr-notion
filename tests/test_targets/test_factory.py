"""Tests for target factory."""

import pytest

from paper_ocr_notion.targets.factory import TargetConfigError, create_upload_target
from paper_ocr_notion.config import NotionConfig
from paper_ocr_notion.targets.notion_adapter import NotionAdapter


class TestCreateUploadTarget:
    def test_creates_notion_adapter(self):
        cfg = NotionConfig(api_token="ntn_xxx", database_id="db-123")
        target = create_upload_target(cfg)
        assert isinstance(target, NotionAdapter)

    def test_empty_token_raises(self):
        cfg = NotionConfig(database_id="db-123")
        with pytest.raises(TargetConfigError, match="api_token is required"):
            create_upload_target(cfg)

    def test_empty_database_id_raises(self):
        cfg = NotionConfig(api_token="ntn_xxx")
        with pytest.raises(TargetConfigError, match="database_id is required"):
            create_upload_target(cfg)

"""Tests for config (OCR, Notion, Web)."""

from paper_ocr_notion.config import AppConfig, NotionConfig, OCRConfig, WebConfig, load_config


class TestConfigDefaults:
    def test_ocr_none_by_default(self):
        cfg = AppConfig()
        assert cfg.ocr is None

    def test_notion_none_by_default(self):
        cfg = AppConfig()
        assert cfg.notion is None

    def test_web_none_by_default(self):
        cfg = AppConfig()
        assert cfg.web is None


class TestOCRConfig:
    def test_defaults(self):
        cfg = OCRConfig()
        assert cfg.provider == "mineru"
        assert cfg.pipeline_id == ""
        assert cfg.base_url == "https://mineru.net/api/kie"
        assert cfg.timeout_s == 300
        assert cfg.max_concurrent == 5


class TestWebConfig:
    def test_defaults(self):
        cfg = WebConfig()
        assert cfg.host == "127.0.0.1"
        assert cfg.port == 8080
        assert cfg.max_upload_size_mb == 200


class TestLoadConfigExtended:
    def test_load_with_mineru(self, monkeypatch):
        monkeypatch.setenv("MINERU_PIPELINE_ID", "pipe-xyz")
        monkeypatch.setenv("MINERU_BASE_URL", "https://mineru.net/api/kie")
        cfg = load_config()
        assert cfg.ocr is not None
        assert cfg.ocr.pipeline_id == "pipe-xyz"
        assert cfg.ocr.base_url == "https://mineru.net/api/kie"

    def test_load_without_mineru(self, monkeypatch):
        monkeypatch.setenv("MINERU_PIPELINE_ID", "")
        cfg = load_config()
        assert cfg.ocr is None

    def test_load_with_notion(self, monkeypatch):
        monkeypatch.setenv("NOTION_API_TOKEN", "ntn_xxx")
        monkeypatch.setenv("NOTION_DATA_SOURCE_ID", "")
        monkeypatch.setenv("NOTION_DATABASE_ID", "db-123")
        monkeypatch.setenv("NOTION_ON_DUPLICATE", "update")
        cfg = load_config()
        assert cfg.notion is not None
        assert cfg.notion.api_token == "ntn_xxx"
        assert cfg.notion.database_id == "db-123"
        assert cfg.notion.on_duplicate == "update"

    def test_load_with_notion_data_source_id_preferred(self, monkeypatch):
        monkeypatch.setenv("NOTION_API_TOKEN", "ntn_xxx")
        monkeypatch.setenv("NOTION_DATA_SOURCE_ID", "ds-123")
        monkeypatch.setenv("NOTION_DATABASE_ID", "db-123")
        cfg = load_config()
        assert cfg.notion is not None
        assert cfg.notion.database_id == "ds-123"

    def test_load_without_notion(self, monkeypatch):
        monkeypatch.setenv("NOTION_API_TOKEN", "")
        monkeypatch.setenv("NOTION_DATA_SOURCE_ID", "")
        monkeypatch.setenv("NOTION_DATABASE_ID", "")
        cfg = load_config()
        assert cfg.notion is None

    def test_load_with_web(self, monkeypatch):
        monkeypatch.setenv("WEB_HOST", "0.0.0.0")
        monkeypatch.setenv("WEB_PORT", "9090")
        cfg = load_config()
        assert cfg.web is not None
        assert cfg.web.host == "0.0.0.0"
        assert cfg.web.port == 9090

    def test_load_without_web(self, monkeypatch):
        monkeypatch.setenv("WEB_HOST", "")
        monkeypatch.setenv("WEB_PORT", "")
        cfg = load_config()
        assert cfg.web is None

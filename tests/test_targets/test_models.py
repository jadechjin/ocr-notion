"""Tests for target data models."""

from paper_ocr_notion.config import NotionConfig
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata


class TestPaperMetadata:
    def test_required_title(self):
        meta = PaperMetadata(title="My Paper")
        assert meta.title == "My Paper"
        assert meta.authors == ""
        assert meta.doi == ""
        assert meta.year is None
        assert meta.tags == []

    def test_full_metadata(self):
        meta = PaperMetadata(
            title="Deep Learning",
            authors="Smith, Jones",
            doi="10.1234/test",
            venue="NeurIPS",
            abstract="We propose...",
            year=2024,
            citation_count=42,
            source_url="https://example.com",
            tags=["ML", "CV"],
        )
        assert meta.year == 2024
        assert len(meta.tags) == 2

    def test_serialization_round_trip(self):
        meta = PaperMetadata(title="Test", doi="10.1/x")
        assert PaperMetadata.model_validate(meta.model_dump()) == meta


class TestNotionPageInfo:
    def test_construction(self):
        info = NotionPageInfo(
            page_id="p-1",
            url="https://notion.so/p-1",
            title="Paper",
            block_count=50,
            created_at="2024-01-01T00:00:00Z",
        )
        assert info.page_id == "p-1"
        assert info.block_count == 50


class TestNotionConfig:
    def test_defaults(self):
        cfg = NotionConfig()
        assert cfg.api_token == ""
        assert cfg.database_id == ""
        assert cfg.version == "2025-09-03"
        assert cfg.rate_limit_rps == 2.5
        assert cfg.max_blocks_per_request == 100
        assert cfg.max_text_length == 2000
        assert cfg.on_duplicate == "skip"

    def test_custom_values(self):
        cfg = NotionConfig(
            api_token="ntn_xxx",
            database_id="db-123",
            on_duplicate="update",
        )
        assert cfg.api_token == "ntn_xxx"
        assert cfg.on_duplicate == "update"

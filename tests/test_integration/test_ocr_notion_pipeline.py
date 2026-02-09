"""Integration test: OCR to Notion pipeline with adapter and target mocks."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from paper_ocr_notion.config import NotionConfig
from paper_ocr_notion.ocr.models import OCROptions
from paper_ocr_notion.skills.content_uploader import ContentUploader
from paper_ocr_notion.skills.ocr_processor import OCRProcessor
from paper_ocr_notion.targets.models import PaperMetadata


class _FakeKIEClient:
    def upload_file(self, file_path: str):
        return [1]

    def get_result(self, file_ids, timeout, poll_interval):
        return {"parse": {"markdown": "# My Paper\n## Abstract\nSome content"}}


def _json_resp(data: dict, status: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code=status,
        content=json.dumps(data).encode(),
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "https://test"),
    )


class TestFullPipeline:
    @pytest.mark.asyncio
    async def test_single_pdf_success(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4 test")

        from paper_ocr_notion.ocr.mineru_adapter import MineruAdapter

        ocr_provider = MineruAdapter(
            pipeline_id="pipe-1",
            client_factory=lambda: _FakeKIEClient(),
        )

        notion_client = AsyncMock(spec=httpx.AsyncClient)
        notion_client.post = AsyncMock(
            return_value=_json_resp(
                {
                    "id": "page-1",
                    "url": "https://notion.so/page-1",
                    "created_time": "2024-01-01T00:00:00Z",
                }
            )
        )

        notion_config = NotionConfig(api_token="ntn_xxx", database_id="db-123")
        from paper_ocr_notion.targets.notion_adapter import NotionAdapter

        upload_target = NotionAdapter(config=notion_config, client=notion_client)

        processor = OCRProcessor(provider=ocr_provider, max_concurrent=2)
        results = await processor.process([pdf], OCROptions(timeout_s=30, poll_interval_s=1))
        assert len(results) == 1
        _, ocr_result = results[0]
        assert not isinstance(ocr_result, Exception)
        assert "My Paper" in ocr_result.markdown

        uploader = ContentUploader(target=upload_target)
        meta = PaperMetadata(title="My Paper", doi="10.1234/test")
        page_info = await uploader.upload(meta, ocr_result)
        assert page_info.page_id == "page-1"

    @pytest.mark.asyncio
    async def test_multiple_files_partial_failure(self, tmp_path: Path):
        pdf1 = tmp_path / "good.pdf"
        pdf1.write_bytes(b"%PDF-1.4")
        pdf2 = tmp_path / "bad.pdf"
        pdf2.write_bytes(b"%PDF-1.4")

        provider = AsyncMock()
        from paper_ocr_notion.ocr.models import OCRResult

        provider.ocr_from_file = AsyncMock(
            side_effect=[
                OCRResult(task_id="t-1", markdown="# Good"),
                RuntimeError("OCR failed for bad.pdf"),
            ]
        )

        processor = OCRProcessor(provider=provider, max_concurrent=2)
        results = await processor.process([pdf1, pdf2])

        assert len(results) == 2
        assert isinstance(results[0][1], OCRResult)
        assert isinstance(results[1][1], RuntimeError)

    @pytest.mark.asyncio
    async def test_dedup_skip(self):
        """Upload same DOI twice with on_duplicate=skip -> 1 page created."""
        notion_client = AsyncMock(spec=httpx.AsyncClient)
        notion_client.post = AsyncMock(
            side_effect=[
                _json_resp({"results": []}),
                _json_resp(
                    {
                        "id": "page-1",
                        "url": "https://notion.so/page-1",
                        "created_time": "2024-01-01",
                    }
                ),
                _json_resp({"results": [{"id": "page-1"}]}),
            ]
        )

        config = NotionConfig(
            api_token="ntn_xxx",
            database_id="db-123",
            on_duplicate="skip",
        )
        from paper_ocr_notion.ocr.models import OCRResult
        from paper_ocr_notion.targets.notion_adapter import NotionAdapter

        target = NotionAdapter(config=config, client=notion_client)

        meta = PaperMetadata(title="Paper", doi="10.1234/test")
        content = OCRResult(task_id="t-1", markdown="# Test")

        r1 = await target.upload_paper(meta, content)
        assert r1.page_id == "page-1"

        r2 = await target.upload_paper(meta, content)
        assert r2.page_id == "page-1"
        assert r2.block_count == 0

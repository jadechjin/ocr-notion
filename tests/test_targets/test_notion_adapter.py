"""Tests for Notion adapter."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import httpx
import pytest

from paper_ocr_notion.exceptions import TransientExternalError
from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.targets.exceptions import (
    NotionAuthError,
    NotionNotFoundError,
    NotionRateLimitError,
)
from paper_ocr_notion.config import NotionConfig
from paper_ocr_notion.targets.models import PaperMetadata
from paper_ocr_notion.targets.notion_adapter import NotionAdapter


def _json_response(data: dict, status: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code=status,
        content=json.dumps(data).encode(),
        headers={"content-type": "application/json"},
        request=httpx.Request("POST", "https://api.notion.com"),
    )


def _config(**kwargs) -> NotionConfig:
    defaults = {"api_token": "ntn_test", "database_id": "db-123"}
    defaults.update(kwargs)
    return NotionConfig(**defaults)


def _metadata(**kwargs) -> PaperMetadata:
    defaults = {"title": "Test Paper"}
    defaults.update(kwargs)
    return PaperMetadata(**defaults)


def _ocr_result(markdown: str = "# Title\nContent") -> OCRResult:
    return OCRResult(task_id="t-1", markdown=markdown)


class TestUploadPaper:
    @pytest.mark.asyncio
    async def test_successful_upload(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({
                "id": "page-1",
                "url": "https://notion.so/page-1",
                "created_time": "2024-01-01T00:00:00Z",
            })
        )
        adapter = NotionAdapter(config=_config(), client=client)
        result = await adapter.upload_paper(_metadata(), _ocr_result())
        assert result.page_id == "page-1"
        assert result.title == "Test Paper"
        assert result.block_count > 0

    @pytest.mark.asyncio
    async def test_properties_mapping(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({
                "id": "p-1", "url": "u", "created_time": "t",
            })
        )
        adapter = NotionAdapter(config=_config(), client=client)
        meta = _metadata(
            authors="Smith",
            doi="10.1234/test",
            venue="NeurIPS",
            year=2024,
            tags=["ML", "CV"],
        )
        await adapter.upload_paper(meta, _ocr_result())

        # Verify the POST body
        call_args = client.post.call_args_list[-1]
        body = call_args.kwargs["json"]
        props = body["properties"]
        assert "标题" in props
        assert "作者" in props
        assert "DOI" in props
        assert props["DOI"]["url"] == "https://doi.org/10.1234/test"
        assert "年份" in props
        assert props["年份"]["number"] == 2024
        assert "标签" in props
        assert len(props["标签"]["multi_select"]) == 2
        assert "阅读状态" in props
        assert "OCR状态" in props

    @pytest.mark.asyncio
    async def test_empty_fields_omitted(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({
                "id": "p-1", "url": "u", "created_time": "t",
            })
        )
        adapter = NotionAdapter(config=_config(), client=client)
        await adapter.upload_paper(_metadata(), _ocr_result())
        body = client.post.call_args_list[-1].kwargs["json"]
        props = body["properties"]
        assert "作者" not in props
        assert "DOI" not in props
        assert "年份" not in props

    @pytest.mark.asyncio
    async def test_large_content_batched(self):
        # Create content that generates >100 blocks
        lines = [f"Paragraph {i}" for i in range(120)]
        md = "\n\n".join(lines)
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({
                "id": "p-1", "url": "u", "created_time": "t",
            })
        )
        client.patch = AsyncMock(
            return_value=_json_response({"results": []})
        )
        adapter = NotionAdapter(config=_config(), client=client)
        result = await adapter.upload_paper(_metadata(), _ocr_result(md))
        assert result.block_count == 120
        # Should have called PATCH at least once for overflow blocks
        assert client.patch.call_count >= 1

    @pytest.mark.asyncio
    async def test_auth_error(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({"error": "unauthorized"}, status=401)
        )
        adapter = NotionAdapter(config=_config(), client=client)
        with pytest.raises(NotionAuthError):
            await adapter.upload_paper(_metadata(), _ocr_result())

    @pytest.mark.asyncio
    async def test_server_error(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({}, status=503)
        )
        adapter = NotionAdapter(config=_config(), client=client)
        with pytest.raises(TransientExternalError):
            await adapter.upload_paper(_metadata(), _ocr_result())


class TestCheckDuplicate:
    @pytest.mark.asyncio
    async def test_found(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({
                "results": [{"id": "existing-page"}],
            })
        )
        adapter = NotionAdapter(config=_config(), client=client)
        result = await adapter.check_duplicate("10.1234/test")
        assert result == "existing-page"

    @pytest.mark.asyncio
    async def test_not_found(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({"results": []})
        )
        adapter = NotionAdapter(config=_config(), client=client)
        result = await adapter.check_duplicate("10.1234/new")
        assert result is None

    @pytest.mark.asyncio
    async def test_doi_prefix_added(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({"results": []})
        )
        adapter = NotionAdapter(config=_config(), client=client)
        await adapter.check_duplicate("10.1234/test")
        body = client.post.call_args.kwargs["json"]
        assert body["filter"]["url"]["equals"] == "https://doi.org/10.1234/test"

    @pytest.mark.asyncio
    async def test_full_url_kept(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({"results": []})
        )
        adapter = NotionAdapter(config=_config(), client=client)
        await adapter.check_duplicate("https://doi.org/10.1234/test")
        body = client.post.call_args.kwargs["json"]
        assert body["filter"]["url"]["equals"] == "https://doi.org/10.1234/test"


class TestDuplicateSkip:
    @pytest.mark.asyncio
    async def test_skip_on_duplicate(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        # First call: check_duplicate finds existing
        # Second call would be create_page (should not happen)
        client.post = AsyncMock(
            return_value=_json_response({
                "results": [{"id": "existing-page"}],
            })
        )
        adapter = NotionAdapter(config=_config(on_duplicate="skip"), client=client)
        meta = _metadata(doi="10.1234/dup")
        result = await adapter.upload_paper(meta, _ocr_result())
        assert result.page_id == "existing-page"
        assert result.block_count == 0
        # Only one POST call (duplicate check), no page creation
        assert client.post.call_count == 1


class TestHealthCheck:
    @pytest.mark.asyncio
    async def test_healthy(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.get = AsyncMock(
            return_value=_json_response({"id": "db-123"})
        )
        adapter = NotionAdapter(config=_config(), client=client)
        assert await adapter.health_check() is True

    @pytest.mark.asyncio
    async def test_unhealthy(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.get = AsyncMock(
            return_value=_json_response({}, status=404)
        )
        adapter = NotionAdapter(config=_config(), client=client)
        assert await adapter.health_check() is False

    @pytest.mark.asyncio
    async def test_network_error(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.get = AsyncMock(side_effect=httpx.RequestError("timeout"))
        adapter = NotionAdapter(config=_config(), client=client)
        assert await adapter.health_check() is False


class TestErrorMapping:
    @pytest.mark.asyncio
    async def test_404_raises_not_found(self):
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(
            return_value=_json_response({}, status=404)
        )
        adapter = NotionAdapter(config=_config(), client=client)
        with pytest.raises(NotionNotFoundError):
            await adapter.check_duplicate("10.1234/x")

    @pytest.mark.asyncio
    async def test_429_raises_rate_limit(self):
        resp = httpx.Response(
            status_code=429,
            content=b"{}",
            headers={"Retry-After": "2"},
            request=httpx.Request("POST", "https://api.notion.com"),
        )
        client = AsyncMock(spec=httpx.AsyncClient)
        client.post = AsyncMock(return_value=resp)
        adapter = NotionAdapter(config=_config(), client=client)
        with pytest.raises(NotionRateLimitError, match="retry after 2"):
            await adapter.check_duplicate("10.1234/x")

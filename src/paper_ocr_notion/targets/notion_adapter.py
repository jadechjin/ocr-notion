"""Notion API adapter - page creation + block append."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx

from paper_ocr_notion.config import NotionConfig
from paper_ocr_notion.exceptions import (
    PermanentExternalError,
    TransientExternalError,
)
from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.targets.block_builder import chunk_blocks, convert, sanitize
from paper_ocr_notion.targets.exceptions import (
    NotionAuthError,
    NotionNotFoundError,
    NotionRateLimitError,
)
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata
from paper_ocr_notion.targets.rate_limiter import AsyncTokenBucket

TITLE = "\u6807\u9898"
READING_STATUS = "\u9605\u8bfb\u72b6\u6001"
OCR_STATUS = "OCR\u72b6\u6001"
UPLOAD_TIME = "\u4e0a\u4f20\u65f6\u95f4"
AUTHORS = "\u4f5c\u8005"
VENUE = "\u671f\u520a"
ABSTRACT = "\u6458\u8981"
YEAR = "\u5e74\u4efd"
PUBLISHED_YEAR = "\u53d1\u8868\u5e74\u4efd"
CITATION_COUNT = "\u5f15\u7528\u6570"
SOURCE_URL = "\u6765\u6e90URL"
LINK = "\u94fe\u63a5"
TAGS = "\u6807\u7b7e"
RESEARCH_FIELD = "\u7814\u7a76\u9886\u57df"


def _sanitize_token(msg: str, token: str) -> str:
    if not token:
        return msg
    return msg.replace(token, "***")


class NotionAdapter:
    """Upload target for Notion API."""

    def __init__(
        self,
        config: NotionConfig,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._config = config
        self._client = client or httpx.AsyncClient(timeout=30.0)
        self._owns_client = client is None
        self._limiter = AsyncTokenBucket(
            rate=config.rate_limit_rps,
            capacity=3,
        )
        self._property_types_cache: dict[str, str] | None = None

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    # --- Public API (UploadTarget protocol) ---

    async def upload_paper(
        self, metadata: PaperMetadata, content: OCRResult
    ) -> NotionPageInfo:
        # Dedup check
        if metadata.doi:
            existing = await self.check_duplicate(metadata.doi)
            if existing and self._config.on_duplicate == "skip":
                return NotionPageInfo(
                    page_id=existing,
                    url=f"https://notion.so/{existing.replace('-', '')}",
                    title=metadata.title,
                    block_count=0,
                    created_at=datetime.now(timezone.utc).isoformat(),
                )

        # Build blocks from OCR content
        clean_md = sanitize(content.markdown)
        blocks = convert(clean_md)
        chunks = chunk_blocks(blocks, self._config.max_blocks_per_request)

        # Create page with first chunk of blocks
        property_types = await self._get_property_types()
        properties = self._map_properties(metadata, property_types)
        first_children = chunks[0] if chunks else []
        page_data = await self._create_page(properties, first_children)

        page_id = page_data["id"]
        page_url = page_data.get("url", "")

        # Append remaining chunks
        for chunk in chunks[1:]:
            await self._append_blocks(page_id, chunk)

        return NotionPageInfo(
            page_id=page_id,
            url=page_url,
            title=metadata.title,
            block_count=len(blocks),
            created_at=page_data.get("created_time", ""),
        )

    async def check_duplicate(self, doi: str) -> str | None:
        doi_url = doi if doi.startswith("http") else f"https://doi.org/{doi}"
        body = {
            "filter": {
                "property": "DOI",
                "url": {"equals": doi_url},
            }
        }
        await self._limiter.acquire()
        try:
            resp = await self._client.post(
                f"https://api.notion.com/v1/{self._collection_path()}/{self._config.database_id}/query",
                json=body,
                headers=self._headers(),
            )
        except httpx.RequestError as exc:
            raise TransientExternalError(
                _sanitize_token(str(exc), self._config.api_token)
            ) from exc
        self._check_error(resp)
        data = resp.json()
        results = data.get("results", [])
        if results:
            return results[0]["id"]
        return None

    async def health_check(self) -> bool:
        try:
            await self._limiter.acquire()
            resp = await self._client.get(
                f"https://api.notion.com/v1/{self._collection_path()}/{self._config.database_id}",
                headers=self._headers(),
            )
            return resp.status_code == 200
        except Exception:
            return False

    # --- Internal API calls ---

    async def _create_page(
        self, properties: dict, children: list[dict]
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "parent": {self._parent_key(): self._config.database_id},
            "properties": properties,
        }
        if children:
            body["children"] = children
        await self._limiter.acquire()
        try:
            resp = await self._client.post(
                "https://api.notion.com/v1/pages",
                json=body,
                headers=self._headers(),
            )
        except httpx.RequestError as exc:
            raise TransientExternalError(
                _sanitize_token(str(exc), self._config.api_token)
            ) from exc
        self._check_error(resp)
        return resp.json()

    async def _append_blocks(
        self, page_id: str, blocks: list[dict]
    ) -> None:
        await self._limiter.acquire()
        try:
            resp = await self._client.patch(
                f"https://api.notion.com/v1/blocks/{page_id}/children",
                json={"children": blocks},
                headers=self._headers(),
            )
        except httpx.RequestError as exc:
            raise TransientExternalError(
                _sanitize_token(str(exc), self._config.api_token)
            ) from exc
        self._check_error(resp)

    async def _get_property_types(self) -> dict[str, str] | None:
        if self._property_types_cache is not None:
            return self._property_types_cache

        await self._limiter.acquire()
        try:
            resp = await self._client.get(
                f"https://api.notion.com/v1/{self._collection_path()}/{self._config.database_id}",
                headers=self._headers(),
            )
        except httpx.RequestError:
            return None
        if not isinstance(resp, httpx.Response) or resp.status_code != 200:
            return None
        try:
            data = resp.json()
        except ValueError:
            return None

        raw_props = data.get("properties")
        if not isinstance(raw_props, dict):
            return None

        property_types: dict[str, str] = {}
        for name, meta in raw_props.items():
            if not isinstance(name, str) or not isinstance(meta, dict):
                continue
            ptype = meta.get("type")
            if isinstance(ptype, str):
                property_types[name] = ptype
        self._property_types_cache = property_types
        return property_types

    # --- Property mapping ---

    def _map_properties(
        self,
        meta: PaperMetadata,
        property_types: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        props: dict[str, Any] = {}

        title_name = self._pick_title_name(property_types)
        props[title_name] = {
            "title": [{"text": {"content": meta.title[:2000]}}]
        }

        reading_name = self._pick_property_name(
            property_types,
            [READING_STATUS],
            {"select", "status"},
        )
        if reading_name:
            props[reading_name] = self._build_status_or_select(
                property_types, reading_name, "\u672a\u8bfb"
            )

        ocr_status_name = self._pick_property_name(
            property_types,
            [OCR_STATUS],
            {"select", "status"},
        )
        if ocr_status_name:
            props[ocr_status_name] = self._build_status_or_select(
                property_types, ocr_status_name, "\u6210\u529f"
            )

        upload_time_name = self._pick_property_name(
            property_types,
            [UPLOAD_TIME],
            {"date"},
        )
        if upload_time_name:
            props[upload_time_name] = {
                "date": {"start": datetime.now(timezone.utc).isoformat()}
            }

        if meta.authors:
            authors_name = self._pick_property_name(
                property_types,
                [AUTHORS],
                {"rich_text"},
            )
            if authors_name:
                props[authors_name] = {
                    "rich_text": [{"text": {"content": meta.authors[:2000]}}]
                }

        if meta.doi:
            doi_name = self._pick_property_name(
                property_types,
                ["DOI"],
                {"url"},
            )
            if doi_name:
                doi_url = (
                    meta.doi
                    if meta.doi.startswith("http")
                    else f"https://doi.org/{meta.doi}"
                )
                props[doi_name] = {"url": doi_url}

        if meta.venue:
            venue_name = self._pick_property_name(
                property_types,
                [VENUE],
                {"rich_text"},
            )
            if venue_name:
                props[venue_name] = {
                    "rich_text": [{"text": {"content": meta.venue[:2000]}}]
                }

        if meta.abstract:
            abstract_name = self._pick_property_name(
                property_types,
                [ABSTRACT],
                {"rich_text"},
            )
            if abstract_name:
                props[abstract_name] = {
                    "rich_text": [{"text": {"content": meta.abstract[:2000]}}]
                }

        if meta.year is not None:
            year_name = self._pick_property_name(
                property_types,
                [YEAR, PUBLISHED_YEAR],
                {"number"},
            )
            if year_name:
                props[year_name] = {"number": meta.year}

        if meta.citation_count is not None:
            citation_name = self._pick_property_name(
                property_types,
                [CITATION_COUNT],
                {"number"},
            )
            if citation_name:
                props[citation_name] = {"number": meta.citation_count}

        if meta.source_url:
            source_name = self._pick_property_name(
                property_types,
                [SOURCE_URL, LINK],
                {"url"},
            )
            if source_name:
                props[source_name] = {"url": meta.source_url}

        if meta.tags:
            tags_name = self._pick_property_name(
                property_types,
                [TAGS, RESEARCH_FIELD],
                {"multi_select"},
            )
            if tags_name:
                props[tags_name] = {
                    "multi_select": [{"name": t} for t in meta.tags]
                }

        return props

    def _pick_title_name(
        self, property_types: dict[str, str] | None
    ) -> str:
        if property_types:
            for name, ptype in property_types.items():
                if ptype == "title":
                    return name
        return TITLE

    def _pick_property_name(
        self,
        property_types: dict[str, str] | None,
        candidates: Iterable[str],
        allowed_types: set[str],
    ) -> str | None:
        names = list(candidates)
        if not names:
            return None
        if property_types is None:
            return names[0]
        for name in names:
            ptype = property_types.get(name)
            if ptype in allowed_types:
                return name
        return None

    def _build_status_or_select(
        self,
        property_types: dict[str, str] | None,
        property_name: str,
        option_name: str,
    ) -> dict[str, Any]:
        prop_type = "select"
        if property_types:
            prop_type = property_types.get(property_name, prop_type)
        if prop_type == "status":
            return {"status": {"name": option_name}}
        return {"select": {"name": option_name}}

    # --- HTTP helpers ---

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._config.api_token}",
            "Notion-Version": self._config.version,
            "Content-Type": "application/json",
        }

    def _collection_path(self) -> str:
        if self._config.version >= "2025-09-03":
            return "data_sources"
        return "databases"

    def _parent_key(self) -> str:
        if self._collection_path() == "data_sources":
            return "data_source_id"
        return "database_id"

    def _error_detail(self, resp: httpx.Response) -> str:
        try:
            body = resp.json()
        except ValueError:
            return ""
        if not isinstance(body, dict):
            return ""
        parts = []
        code = body.get("code")
        message = body.get("message")
        request_id = body.get("request_id")
        if code:
            parts.append(str(code))
        if message:
            parts.append(str(message))
        if request_id:
            parts.append(f"request_id={request_id}")
        if not parts:
            return ""
        return f" ({'; '.join(parts)})"

    def _check_error(self, resp: httpx.Response) -> None:
        if 200 <= resp.status_code < 300:
            return
        detail = self._error_detail(resp)
        if resp.status_code in (401, 403):
            raise NotionAuthError(f"Notion auth failed: {resp.status_code}{detail}")
        if resp.status_code == 404:
            raise NotionNotFoundError(
                f"Notion resource not found: 404{detail}"
            )
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "1"))
            raise NotionRateLimitError(
                f"Rate limited, retry after {retry_after}s{detail}"
            )
        if resp.status_code >= 500:
            raise TransientExternalError(
                f"Notion server error: HTTP {resp.status_code}{detail}"
            )
        raise PermanentExternalError(
            f"Notion request failed: HTTP {resp.status_code}{detail}"
        )

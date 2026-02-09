"""Data models for upload targets."""

from __future__ import annotations

from pydantic import BaseModel


class PaperMetadata(BaseModel):
    """Metadata for a paper to be uploaded."""

    title: str
    authors: str = ""
    doi: str = ""
    venue: str = ""
    abstract: str = ""
    year: int | None = None
    citation_count: int | None = None
    source_url: str = ""
    tags: list[str] = []


class NotionPageInfo(BaseModel):
    """Info about a created Notion page."""

    page_id: str
    url: str
    title: str
    block_count: int
    created_at: str

"""Data models for OCR processing."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class OCROptions(BaseModel):
    """Configuration options for an OCR task."""

    model_version: str = "vlm"
    is_ocr: bool = True
    enable_formula: bool = True
    enable_table: bool = True
    language: str = "en"
    page_ranges: str | None = None
    timeout_s: int = 300
    poll_interval_s: int = 5


class OCRTaskStatus(BaseModel):
    """Status of an in-progress OCR task."""

    task_id: str
    state: Literal["pending", "running", "done", "failed", "converting"] = "pending"
    extracted_pages: int = 0
    total_pages: int = 0
    err_msg: str = ""


class OCRSection(BaseModel):
    """A section extracted from OCR output."""

    heading: str
    level: int
    content: str


class OCRImage(BaseModel):
    """An image extracted from OCR output."""

    url: str
    alt_text: str = ""
    caption: str = ""


class OCRTable(BaseModel):
    """A table extracted from OCR output."""

    headers: list[str]
    rows: list[list[str]]
    caption: str = ""


class OCRResult(BaseModel):
    """Complete result of an OCR processing task."""

    task_id: str
    markdown: str
    sections: list[OCRSection] = []
    images: list[OCRImage] = []
    tables: list[OCRTable] = []
    metadata: dict[str, Any] = {}

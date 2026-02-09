"""Data models for web API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class PaperProcessingResult(BaseModel):
    """Status of a single paper in a job."""

    filename: str
    status: Literal["pending", "processing", "success", "failed", "skipped"] = "pending"
    ocr_task_id: str = ""
    notion_page_url: str = ""
    error: str = ""
    stage: str = ""


class JobState(BaseModel):
    """Current state of a processing job."""

    job_id: str
    status: Literal["pending", "processing", "done", "failed"] = "pending"
    stage: str = ""
    total: int = 0
    results: list[PaperProcessingResult] = []
    created_at: str = ""


class ProcessingReport(BaseModel):
    """Final report for a completed job."""

    job_id: str
    total: int
    succeeded: int
    failed: int
    skipped: int
    results: list[PaperProcessingResult]


class UploadResponse(BaseModel):
    job_id: str


class HealthResponse(BaseModel):
    mineru: bool
    notion: bool

"""Tests for FastAPI routes."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata
from paper_ocr_notion.web.job_manager import JobManager
from paper_ocr_notion.web.models import JobState, PaperProcessingResult


@pytest.fixture
def job_manager():
    ocr = AsyncMock()
    ocr.ocr_from_file = AsyncMock(
        return_value=OCRResult(task_id="t-1", markdown="# Test")
    )
    target = AsyncMock()
    target.upload_paper = AsyncMock(
        return_value=NotionPageInfo(
            page_id="p-1", url="u", title="t", block_count=1, created_at="now"
        )
    )
    target.health_check = AsyncMock(return_value=True)
    return JobManager(ocr_provider=ocr, upload_target=target)


@pytest.fixture
def client(job_manager):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from paper_ocr_notion.web.routes import create_routes

    app = FastAPI()
    app.include_router(create_routes(job_manager))
    return TestClient(app)


class TestUploadEndpoint:
    def test_upload_pdf(self, client):
        resp = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"%PDF-1.4", "application/pdf"))],
        )
        assert resp.status_code == 202
        data = resp.json()
        assert "job_id" in data

    def test_reject_non_pdf(self, client):
        resp = client.post(
            "/api/upload",
            files=[("files", ("test.txt", b"text", "text/plain"))],
        )
        assert resp.status_code == 422


class TestJobEndpoint:
    def test_get_existing_job(self, client, job_manager):
        # Upload first
        resp = client.post(
            "/api/upload",
            files=[("files", ("test.pdf", b"%PDF-1.4", "application/pdf"))],
        )
        job_id = resp.json()["job_id"]
        # Get job
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        assert resp.json()["job_id"] == job_id

    def test_get_missing_job(self, client):
        resp = client.get("/api/jobs/nonexistent")
        assert resp.status_code == 404


class TestHealthEndpoint:
    def test_health_check(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert "mineru" in data
        assert "notion" in data

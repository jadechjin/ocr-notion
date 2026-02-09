"""Tests for OCRProcessor skill."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from paper_ocr_notion.ocr.models import OCROptions, OCRResult
from paper_ocr_notion.skills.ocr_processor import OCRProcessor


def _mock_provider(side_effects: list | None = None):
    provider = AsyncMock()
    result = OCRResult(task_id="t-1", markdown="# Test")
    provider.ocr_from_url = AsyncMock(return_value=result)
    provider.ocr_from_file = AsyncMock(return_value=result)
    if side_effects:
        provider.ocr_from_url = AsyncMock(side_effect=side_effects)
        provider.ocr_from_file = AsyncMock(side_effect=side_effects)
    return provider


class TestOCRProcessor:
    @pytest.mark.asyncio
    async def test_process_urls(self):
        provider = _mock_provider()
        proc = OCRProcessor(provider=provider, max_concurrent=3)
        results = await proc.process(["https://a.com/1.pdf", "https://b.com/2.pdf"])
        assert len(results) == 2
        for name, result in results:
            assert isinstance(result, OCRResult)
        assert provider.ocr_from_url.call_count == 2

    @pytest.mark.asyncio
    async def test_process_files(self):
        provider = _mock_provider()
        proc = OCRProcessor(provider=provider)
        results = await proc.process([Path("/tmp/a.pdf"), Path("/tmp/b.pdf")])
        assert len(results) == 2
        assert provider.ocr_from_file.call_count == 2

    @pytest.mark.asyncio
    async def test_mixed_url_and_file(self):
        provider = _mock_provider()
        proc = OCRProcessor(provider=provider)
        results = await proc.process(["https://x.com/a.pdf", Path("/tmp/b.pdf")])
        assert len(results) == 2
        assert provider.ocr_from_url.call_count == 1
        assert provider.ocr_from_file.call_count == 1

    @pytest.mark.asyncio
    async def test_partial_failure(self):
        provider = AsyncMock()
        provider.ocr_from_url = AsyncMock(
            side_effect=[
                OCRResult(task_id="t-1", markdown="ok"),
                RuntimeError("boom"),
                OCRResult(task_id="t-3", markdown="ok"),
            ]
        )
        proc = OCRProcessor(provider=provider)
        results = await proc.process([
            "https://a.com/1.pdf",
            "https://b.com/2.pdf",
            "https://c.com/3.pdf",
        ])
        assert len(results) == 3
        assert isinstance(results[0][1], OCRResult)
        assert isinstance(results[1][1], RuntimeError)
        assert isinstance(results[2][1], OCRResult)

    @pytest.mark.asyncio
    async def test_string_file_path(self):
        provider = _mock_provider()
        proc = OCRProcessor(provider=provider)
        results = await proc.process(["/tmp/paper.pdf"])
        assert len(results) == 1
        assert provider.ocr_from_file.call_count == 1

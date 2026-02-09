"""Tests for ContentUploader skill."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from paper_ocr_notion.ocr.models import OCRResult
from paper_ocr_notion.skills.content_uploader import ContentUploader
from paper_ocr_notion.targets.models import NotionPageInfo, PaperMetadata


class TestContentUploader:
    @pytest.mark.asyncio
    async def test_successful_upload(self):
        target = AsyncMock()
        target.upload_paper = AsyncMock(
            return_value=NotionPageInfo(
                page_id="p-1",
                url="https://notion.so/p-1",
                title="Paper",
                block_count=10,
                created_at="2024-01-01",
            )
        )
        uploader = ContentUploader(target=target)
        result = await uploader.upload(
            PaperMetadata(title="Paper"),
            OCRResult(task_id="t-1", markdown="content"),
        )
        assert result.page_id == "p-1"
        target.upload_paper.assert_called_once()

    @pytest.mark.asyncio
    async def test_propagates_error(self):
        target = AsyncMock()
        target.upload_paper = AsyncMock(side_effect=RuntimeError("upload failed"))
        uploader = ContentUploader(target=target)
        with pytest.raises(RuntimeError, match="upload failed"):
            await uploader.upload(
                PaperMetadata(title="Paper"),
                OCRResult(task_id="t-1", markdown="content"),
            )

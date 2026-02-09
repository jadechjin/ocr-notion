"""OCRProcessor skill — parallel OCR with bounded concurrency."""

from __future__ import annotations

import asyncio
from pathlib import Path

from paper_ocr_notion.ocr.base import OCRProvider
from paper_ocr_notion.ocr.models import OCROptions, OCRResult


class OCRProcessor:
    """Process multiple files/URLs through OCR with bounded parallelism."""

    def __init__(
        self,
        provider: OCRProvider,
        max_concurrent: int = 5,
    ) -> None:
        self._provider = provider
        self._semaphore = asyncio.Semaphore(max_concurrent)

    async def process(
        self,
        inputs: list[Path | str],
        options: OCROptions | None = None,
    ) -> list[tuple[str, OCRResult | Exception]]:
        tasks = [self._process_one(inp, options) for inp in inputs]
        return await asyncio.gather(*tasks)

    async def _process_one(
        self,
        inp: Path | str,
        options: OCROptions | None,
    ) -> tuple[str, OCRResult | Exception]:
        name = str(inp)
        async with self._semaphore:
            try:
                if isinstance(inp, str) and inp.startswith(("http://", "https://")):
                    result = await self._provider.ocr_from_url(inp, options)
                else:
                    path = inp if isinstance(inp, Path) else Path(inp)
                    result = await self._provider.ocr_from_file(path, options)
                return (name, result)
            except Exception as exc:
                return (name, exc)

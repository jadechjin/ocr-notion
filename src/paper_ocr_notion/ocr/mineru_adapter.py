"""MinerU OCR adapter backed by the official mineru-kie-sdk."""

from __future__ import annotations

import asyncio
import io
import json
import logging
import re
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Callable

import requests

from paper_ocr_notion.exceptions import TransientExternalError
from paper_ocr_notion.ocr.exceptions import (
    OCRFileError,
    OCRTaskFailedError,
    OCRTimeoutError,
)
from paper_ocr_notion.ocr.models import (
    OCRImage,
    OCROptions,
    OCRResult,
    OCRSection,
    OCRTable,
    OCRTaskStatus,
)

_MAX_FILE_SIZE = 200 * 1024 * 1024  # 200 MB
_MAX_PAGES_PER_REQUEST = 10
_MAX_PIPELINE_FILES = 10
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
_MARKDOWN_KEYS = ("markdown", "md", "md_content", "content_markdown")
_MARKDOWN_URL_KEYS = ("full_md_url", "md_url", "markdown_url")
_ZIP_URL_KEYS = ("full_zip_url", "zip_url")

logger = logging.getLogger(__name__)


class MineruAdapter:
    """MinerU OCR provider implemented with official KIE SDK."""

    def __init__(
        self,
        pipeline_id: str,
        base_url: str = "https://mineru.net/api/kie",
        request_timeout_s: int = 30,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        if not pipeline_id:
            raise ValueError("pipeline_id is required")
        self._pipeline_id = pipeline_id
        self._base_url = base_url.rstrip("/")
        self._request_timeout_s = request_timeout_s
        self._client_factory = client_factory or self._default_client_factory
        self._status_cache: dict[str, OCRTaskStatus] = {}

    async def close(self) -> None:
        # Official SDK is sync-only and does not expose async resources to close.
        return None

    async def ocr_from_url(
        self, url: str, options: OCROptions | None = None
    ) -> OCRResult:
        raise OCRFileError(
            "Official MinerU KIE SDK only supports local file upload."
        )

    async def ocr_from_file(
        self, file_path: Path, options: OCROptions | None = None
    ) -> OCRResult:
        opts = options or OCROptions()
        self._validate_file(file_path)

        client = self._client_factory()
        chunks, page_count, temp_chunks = await asyncio.to_thread(
            self._prepare_pdf_chunks,
            file_path,
        )
        required_slots = len(chunks)
        pipeline_file_count = await asyncio.to_thread(
            self._get_pipeline_file_count,
            client,
        )
        if (
            pipeline_file_count is not None
            and pipeline_file_count + required_slots > _MAX_PIPELINE_FILES
        ):
            raise OCRFileError(
                "MinerU pipeline file limit reached: "
                f"used={pipeline_file_count}, needed={required_slots}, "
                f"limit={_MAX_PIPELINE_FILES}. "
                "Create and deploy a new pipeline, then update "
                "MINERU_PIPELINE_ID."
            )

        task_ids: list[str] = []
        markdown_parts: list[str] = []
        sdk_results: list[dict[str, Any]] = []
        last_task_id = ""
        try:
            for idx, chunk_path in enumerate(chunks, start=1):
                file_ids = await asyncio.to_thread(client.upload_file, str(chunk_path))
                if not file_ids:
                    raise OCRTaskFailedError("MinerU SDK returned empty file_ids")
                chunk_task_id = str(file_ids[0])
                last_task_id = chunk_task_id
                task_ids.append(chunk_task_id)
                self._status_cache[chunk_task_id] = OCRTaskStatus(
                    task_id=chunk_task_id,
                    state="running",
                )

                results = await asyncio.to_thread(
                    client.get_result,
                    file_ids,
                    opts.timeout_s,
                    max(1, opts.poll_interval_s),
                )
                markdown = await self._extract_markdown(results)
                self._status_cache[chunk_task_id] = OCRTaskStatus(
                    task_id=chunk_task_id,
                    state="done",
                )
                markdown_parts.append(markdown)
                sdk_results.append(
                    {
                        "chunk_index": idx,
                        "chunk_task_id": chunk_task_id,
                        "results": results,
                    }
                )

            task_id = ",".join(task_ids) if len(task_ids) > 1 else task_ids[0]
            merged_markdown = _merge_markdown(markdown_parts)
            self._status_cache[task_id] = OCRTaskStatus(
                task_id=task_id,
                state="done",
            )
            metadata: dict[str, Any] = {
                "chunked": len(task_ids) > 1,
                "chunk_count": len(task_ids),
                "chunk_task_ids": task_ids,
            }
            if page_count is not None:
                metadata["page_count"] = page_count
            metadata["sdk_results"] = (
                sdk_results[0]["results"] if len(sdk_results) == 1 else sdk_results
            )
            return OCRResult(
                task_id=task_id,
                markdown=merged_markdown,
                sections=_extract_sections(merged_markdown),
                images=_extract_images(merged_markdown),
                tables=_extract_tables(merged_markdown),
                metadata=metadata,
            )
        except TimeoutError as exc:
            msg = str(exc) or "MinerU SDK poll timeout"
            failed_task_id = ",".join(task_ids) if len(task_ids) > 1 else last_task_id
            if failed_task_id:
                self._status_cache[failed_task_id] = OCRTaskStatus(
                    task_id=failed_task_id,
                    state="failed",
                    err_msg=msg,
                )
            raise OCRTimeoutError(msg) from exc
        except ValueError as exc:
            msg = str(exc) or repr(exc)
            raise OCRFileError(msg) from exc
        except requests.RequestException as exc:
            msg = str(exc) or repr(exc)
            failed_task_id = ",".join(task_ids) if len(task_ids) > 1 else last_task_id
            if failed_task_id:
                self._status_cache[failed_task_id] = OCRTaskStatus(
                    task_id=failed_task_id,
                    state="failed",
                    err_msg=msg,
                )
            msg_lower = msg.lower()
            if "处理失败" in msg or "failed" in msg.lower():
                raise OCRTaskFailedError(msg) from exc
            if "number of files exceeds the limit" in msg_lower:
                hint = (
                    "MinerU pipeline has reached its file limit. "
                    "Create and deploy a new pipeline, then update "
                    "MINERU_PIPELINE_ID."
                )
                raise OCRFileError(f"{msg} | {hint}") from exc
            if re.search(r"\b4\d{2}\b", msg):
                hint = (
                    "MinerU rejected the request (HTTP 4xx). "
                    "Check pipeline is deployed and file constraints are met "
                    "(common KIE limits: single file upload, per-pipeline "
                    "total files <= 10, PDF pages <= 10)."
                )
                raise OCRFileError(f"{msg} | {hint}") from exc
            raise TransientExternalError(msg) from exc
        except OCRTaskFailedError:
            raise
        except Exception as exc:
            msg = str(exc) or repr(exc)
            failed_task_id = ",".join(task_ids) if len(task_ids) > 1 else last_task_id
            if failed_task_id:
                self._status_cache[failed_task_id] = OCRTaskStatus(
                    task_id=failed_task_id,
                    state="failed",
                    err_msg=msg,
                )
            raise OCRTaskFailedError(msg) from exc
        finally:
            self._cleanup_temp_files(temp_chunks)

    async def get_task_status(self, task_id: str) -> OCRTaskStatus:
        return self._status_cache.get(
            task_id,
            OCRTaskStatus(task_id=task_id, state="pending"),
        )

    @staticmethod
    def _validate_file(path: Path) -> None:
        if not path.exists():
            raise OCRFileError(f"File not found: {path}")
        if path.suffix.lower() != ".pdf":
            raise OCRFileError(f"Not a PDF file: {path.suffix}")
        size = path.stat().st_size
        if size > _MAX_FILE_SIZE:
            raise OCRFileError(
                f"File too large: {size / 1024 / 1024:.1f}MB (max 200MB)"
            )

    def _prepare_pdf_chunks(
        self, file_path: Path
    ) -> tuple[list[Path], int | None, list[Path]]:
        try:
            from pypdf import PdfReader, PdfWriter
        except ImportError as exc:
            raise OCRTaskFailedError(
                "pypdf is required for page-aware upload. Run: pip install pypdf"
            ) from exc

        try:
            reader = PdfReader(str(file_path))
            page_count = len(reader.pages)
        except Exception as exc:
            logger.warning(
                "Unable to inspect PDF page count for %s, fallback to direct upload: %s",
                file_path,
                exc,
            )
            return [file_path], None, []

        if page_count <= _MAX_PAGES_PER_REQUEST:
            return [file_path], page_count, []

        temp_chunks: list[Path] = []
        chunk_paths: list[Path] = []
        for start in range(0, page_count, _MAX_PAGES_PER_REQUEST):
            writer = PdfWriter()
            end = min(start + _MAX_PAGES_PER_REQUEST, page_count)
            for page_idx in range(start, end):
                writer.add_page(reader.pages[page_idx])
            chunk_no = start // _MAX_PAGES_PER_REQUEST + 1
            tmp = NamedTemporaryFile(
                suffix=f".part{chunk_no}.pdf",
                delete=False,
            )
            try:
                with open(tmp.name, "wb") as out:
                    writer.write(out)
            finally:
                tmp.close()
            chunk_path = Path(tmp.name)
            temp_chunks.append(chunk_path)
            chunk_paths.append(chunk_path)

        logger.info(
            "Split PDF %s into %d chunks for KIE upload (pages=%d, chunk_size=%d)",
            file_path.name,
            len(chunk_paths),
            page_count,
            _MAX_PAGES_PER_REQUEST,
        )
        return chunk_paths, page_count, temp_chunks

    @staticmethod
    def _cleanup_temp_files(paths: list[Path]) -> None:
        for path in paths:
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                logger.warning("Failed to clean temp chunk file %s: %s", path, exc)

    def _default_client_factory(self) -> Any:
        try:
            from mineru_kie_sdk import MineruKIEClient
        except ImportError as exc:
            raise OCRTaskFailedError(
                "mineru-kie-sdk is not installed. Run: pip install mineru-kie-sdk"
            ) from exc
        return MineruKIEClient(
            pipeline_id=self._pipeline_id,
            base_url=self._base_url,
            timeout=self._request_timeout_s,
        )

    @staticmethod
    def _get_pipeline_file_count(client: Any) -> int | None:
        base_url = getattr(client, "base_url", None)
        pipeline_id = getattr(client, "pipeline_id", None)
        if not isinstance(base_url, str) or not pipeline_id:
            return None

        session = getattr(client, "session", None)
        headers = getattr(client, "headers", {}) or {}
        timeout = getattr(client, "timeout", 30)
        url = f"{base_url.rstrip('/')}/restful/pipelines/{pipeline_id}/result"

        try:
            if session is not None and hasattr(session, "get"):
                resp = session.get(url, headers=headers, timeout=timeout)
            else:
                resp = requests.get(url, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            logger.debug(
                "Skip pipeline file-capacity preflight: result request failed: %s",
                exc,
            )
            return None

        if resp.status_code != 200:
            return None
        try:
            payload = resp.json()
        except ValueError:
            return None
        if not isinstance(payload, dict) or payload.get("code") != "succ":
            return None

        data = payload.get("data")
        if not isinstance(data, dict):
            return None
        file_status = data.get("file_status")
        if not isinstance(file_status, list):
            return None
        return len(file_status)

    async def _extract_markdown(self, results: dict[str, Any]) -> str:
        for step in ("parse", "extract", "split"):
            payload = results.get(step)
            if not isinstance(payload, dict):
                continue

            text_values = _find_values(payload, _MARKDOWN_KEYS)
            for value in text_values:
                if isinstance(value, str) and value.strip() and not _is_url(value):
                    return value

            md_urls = _find_values(payload, _MARKDOWN_URL_KEYS)
            for url in md_urls:
                if _is_url(url):
                    markdown = await asyncio.to_thread(
                        _download_text,
                        url,
                        self._request_timeout_s,
                    )
                    if markdown.strip():
                        return markdown

            zip_urls = _find_values(payload, _ZIP_URL_KEYS)
            for url in zip_urls:
                if _is_url(url):
                    zip_bytes = await asyncio.to_thread(
                        _download_bytes,
                        url,
                        self._request_timeout_s,
                    )
                    markdown = await asyncio.to_thread(_extract_markdown_from_zip, zip_bytes)
                    if markdown.strip():
                        return markdown

        parse_payload = results.get("parse")
        if isinstance(parse_payload, dict):
            markdown = _extract_markdown_from_structured_parse(parse_payload)
            if markdown.strip():
                return markdown

        # Fallback: keep structured output in markdown format for Notion upload.
        serialized = json.dumps(results, ensure_ascii=False, indent=2, default=str)
        return f"```json\n{serialized}\n```"


# --- Markdown parsing helpers ---

def _extract_sections(markdown: str) -> list[OCRSection]:
    sections: list[OCRSection] = []
    matches = list(_HEADING_RE.finditer(markdown))
    for i, m in enumerate(matches):
        level = len(m.group(1))
        heading = m.group(2).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        content = markdown[start:end].strip()
        sections.append(OCRSection(heading=heading, level=level, content=content))
    return sections


def _extract_images(markdown: str) -> list[OCRImage]:
    images: list[OCRImage] = []
    for m in _IMAGE_RE.finditer(markdown):
        images.append(OCRImage(url=m.group(2), alt_text=m.group(1)))
    return images


def _extract_tables(markdown: str) -> list[OCRTable]:
    tables: list[OCRTable] = []
    lines = markdown.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("|") and line.endswith("|"):
            header_line = line
            if i + 1 < len(lines) and re.match(
                r"^\|[\s\-:|]+\|$", lines[i + 1].strip()
            ):
                headers = [
                    c.strip() for c in header_line.strip("|").split("|")
                ]
                rows: list[list[str]] = []
                j = i + 2
                while j < len(lines):
                    row_line = lines[j].strip()
                    if not (row_line.startswith("|") and row_line.endswith("|")):
                        break
                    cells = [c.strip() for c in row_line.strip("|").split("|")]
                    rows.append(cells)
                    j += 1
                tables.append(OCRTable(headers=headers, rows=rows))
                i = j
                continue
        i += 1
    return tables


def _is_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def _find_values(payload: Any, keys: tuple[str, ...]) -> list[Any]:
    values: list[Any] = []

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in keys:
                    values.append(value)
                _walk(value)
            return
        if isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(payload)
    return values


def _download_text(url: str, timeout_s: int) -> str:
    resp = requests.get(url, timeout=timeout_s)
    resp.raise_for_status()
    resp.encoding = resp.encoding or "utf-8"
    return resp.text


def _download_bytes(url: str, timeout_s: int) -> bytes:
    resp = requests.get(url, timeout=timeout_s)
    resp.raise_for_status()
    return resp.content


def _extract_markdown_from_zip(zip_data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(zip_data)) as zf:
        for info in zf.infolist():
            name = info.filename
            if name.startswith("/") or ".." in name:
                raise OCRTaskFailedError(f"Zip-slip detected: {name}")
            if name.lower().endswith(".md"):
                return zf.read(info).decode("utf-8", errors="replace")
    return ""


def _extract_markdown_from_structured_parse(parse_payload: dict[str, Any]) -> str:
    flat_lines = _extract_text_lines(parse_payload.get("json_result_flat"))
    if flat_lines:
        return "\n\n".join(flat_lines)

    page_lines = _extract_text_lines(parse_payload.get("json_result"))
    if page_lines:
        return "\n\n".join(page_lines)
    return ""


def _extract_text_lines(node: Any) -> list[str]:
    lines: list[str] = []

    def _append(text: str) -> None:
        cleaned = text.strip()
        if not cleaned:
            return
        if lines and lines[-1] == cleaned:
            return
        lines.append(cleaned)

    def _walk(value: Any) -> None:
        if isinstance(value, dict):
            text = value.get("text")
            if isinstance(text, str):
                _append(text)
            for item in value.values():
                _walk(item)
            return
        if isinstance(value, list):
            for item in value:
                _walk(item)

    _walk(node)
    return lines


def _merge_markdown(chunks: list[str]) -> str:
    parts = [chunk.strip() for chunk in chunks if chunk and chunk.strip()]
    return "\n\n".join(parts)

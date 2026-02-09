"""Tests for MinerU adapter using official KIE SDK wrapper."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
import requests

from paper_ocr_notion.exceptions import TransientExternalError
from paper_ocr_notion.ocr.exceptions import OCRFileError, OCRTaskFailedError, OCRTimeoutError
from paper_ocr_notion.ocr.mineru_adapter import MineruAdapter
from paper_ocr_notion.ocr.models import OCROptions


class _FakeResponse:
    def __init__(
        self,
        *,
        text: str = "",
        content: bytes = b"",
        status_code: int = 200,
        json_data: dict | None = None,
    ):
        self.text = text
        self.content = content
        self.status_code = status_code
        self.encoding = "utf-8"
        self._json_data = json_data

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        if self._json_data is not None:
            return self._json_data
        raise ValueError("No JSON payload")


class _FakeKIEClient:
    def __init__(
        self,
        *,
        upload_file_return: list[int] | None = None,
        get_result_return: dict | None = None,
        upload_file_exc: Exception | None = None,
        get_result_exc: Exception | None = None,
    ) -> None:
        self._upload_file_return = upload_file_return or [101]
        self._get_result_return = get_result_return or {"parse": {"markdown": "# Title"}}
        self._upload_file_exc = upload_file_exc
        self._get_result_exc = get_result_exc

    def upload_file(self, file_path: str):
        if self._upload_file_exc:
            raise self._upload_file_exc
        return self._upload_file_return

    def get_result(self, file_ids, timeout, poll_interval):
        if self._get_result_exc:
            raise self._get_result_exc
        return self._get_result_return


def _make_zip(markdown: str = "# Title\nBody") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("output/result.md", markdown)
    return buf.getvalue()


class TestFileValidation:
    def test_file_not_found(self, tmp_path: Path):
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: _FakeKIEClient())
        with pytest.raises(OCRFileError, match="File not found"):
            adapter._validate_file(tmp_path / "missing.pdf")

    def test_wrong_extension(self, tmp_path: Path):
        txt_file = tmp_path / "paper.txt"
        txt_file.write_text("not a pdf")
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: _FakeKIEClient())
        with pytest.raises(OCRFileError, match="Not a PDF"):
            adapter._validate_file(txt_file)


class TestSDKFlow:
    @pytest.mark.asyncio
    async def test_ocr_from_url_not_supported(self):
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: _FakeKIEClient())
        with pytest.raises(OCRFileError, match="only supports local file upload"):
            await adapter.ocr_from_url("https://example.com/a.pdf")

    @pytest.mark.asyncio
    async def test_success_markdown_inline(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(
            upload_file_return=[2026],
            get_result_return={"parse": {"markdown": "# Paper\nContent"}},
        )
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        result = await adapter.ocr_from_file(pdf, OCROptions(timeout_s=10, poll_interval_s=1))
        assert result.task_id == "2026"
        assert "# Paper" in result.markdown
        status = await adapter.get_task_status("2026")
        assert status.state == "done"

    @pytest.mark.asyncio
    async def test_success_markdown_from_zip_url(self, tmp_path: Path, monkeypatch):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        zip_bytes = _make_zip("# From ZIP\nBody")

        def _fake_get(url: str, timeout: int):
            assert "zip" in url
            return _FakeResponse(content=zip_bytes)

        monkeypatch.setattr("paper_ocr_notion.ocr.mineru_adapter.requests.get", _fake_get)

        client = _FakeKIEClient(
            upload_file_return=[7],
            get_result_return={"parse": {"full_zip_url": "https://cdn.example.com/result.zip"}},
        )
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        result = await adapter.ocr_from_file(pdf)
        assert "From ZIP" in result.markdown

    @pytest.mark.asyncio
    async def test_extracts_structured_parse_text_from_json_result_flat(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(
            get_result_return={
                "parse": {
                    "json_result_flat": [
                        {"text": "First block", "type": "header", "page_idx": 0},
                        {"text": "Second block", "type": "text", "page_idx": 0},
                        {"text": "Third block", "type": "text", "page_idx": 1},
                    ]
                }
            }
        )
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        result = await adapter.ocr_from_file(pdf)
        assert "First block" in result.markdown
        assert "Second block" in result.markdown
        assert "Third block" in result.markdown

    @pytest.mark.asyncio
    async def test_parse_text_key_does_not_short_circuit_structured_content(
        self, tmp_path: Path
    ):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(
            get_result_return={
                "parse": {
                    "text": "only-short-fragment",
                    "json_result_flat": [
                        {"text": "Main content line A", "type": "text", "page_idx": 0},
                        {"text": "Main content line B", "type": "text", "page_idx": 0},
                    ],
                }
            }
        )
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        result = await adapter.ocr_from_file(pdf)
        assert "Main content line A" in result.markdown
        assert "Main content line B" in result.markdown
        assert result.markdown.strip() != "only-short-fragment"

    @pytest.mark.asyncio
    async def test_timeout_mapping(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(get_result_exc=TimeoutError("poll timeout"))
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        with pytest.raises(OCRTimeoutError, match="poll timeout"):
            await adapter.ocr_from_file(pdf)

    @pytest.mark.asyncio
    async def test_request_error_mapping(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(get_result_exc=requests.RequestException("connection reset"))
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        with pytest.raises(TransientExternalError, match="connection reset"):
            await adapter.ocr_from_file(pdf)

    @pytest.mark.asyncio
    async def test_upload_4xx_mapping(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(
            upload_file_exc=requests.RequestException(
                "上传文件失败: 400 Client Error: Bad Request for url: https://mineru.net/api/kie/restful/pipelines/x/upload"
            )
        )
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        with pytest.raises(OCRFileError, match="HTTP 4xx"):
            await adapter.ocr_from_file(pdf)

    @pytest.mark.asyncio
    async def test_pipeline_file_limit_precheck_blocks_upload(
        self, tmp_path: Path, monkeypatch
    ):
        src_pdf = tmp_path / "paper.pdf"
        src_pdf.write_bytes(b"%PDF-1.4")
        chunk1 = tmp_path / "chunk1.pdf"
        chunk2 = tmp_path / "chunk2.pdf"
        chunk1.write_bytes(b"%PDF-1.4")
        chunk2.write_bytes(b"%PDF-1.4")

        class _Session:
            def get(self, url, headers=None, timeout=None):
                return _FakeResponse(
                    status_code=200,
                    json_data={
                        "code": "succ",
                        "data": {"file_status": [{} for _ in range(9)]},
                    },
                )

        class _PrecheckClient:
            def __init__(self) -> None:
                self.base_url = "https://mineru.net/api/kie"
                self.pipeline_id = "pipe-1"
                self.timeout = 30
                self.headers = {}
                self.session = _Session()
                self.upload_calls = 0

            def upload_file(self, file_path: str):
                self.upload_calls += 1
                return [100 + self.upload_calls]

            def get_result(self, file_ids, timeout, poll_interval):
                return {"parse": {"markdown": "# ok"}}

        client = _PrecheckClient()
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)
        monkeypatch.setattr(
            MineruAdapter,
            "_prepare_pdf_chunks",
            lambda self, _path: ([chunk1, chunk2], 12, []),
        )

        with pytest.raises(OCRFileError, match="file limit reached"):
            await adapter.ocr_from_file(src_pdf)
        assert client.upload_calls == 0

    @pytest.mark.asyncio
    async def test_pipeline_limit_message_mapping(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(
            upload_file_exc=requests.RequestException(
                "上传文件失败: The number of files exceeds the limit"
            )
        )
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        with pytest.raises(
            OCRFileError, match="Create and deploy a new pipeline"
        ):
            await adapter.ocr_from_file(pdf)

    @pytest.mark.asyncio
    async def test_processing_failed_mapping(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(get_result_exc=requests.RequestException("处理失败: bad pdf"))
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        with pytest.raises(OCRTaskFailedError, match="处理失败"):
            await adapter.ocr_from_file(pdf)

    @pytest.mark.asyncio
    async def test_fallback_to_json_markdown(self, tmp_path: Path):
        pdf = tmp_path / "paper.pdf"
        pdf.write_bytes(b"%PDF-1.4")

        client = _FakeKIEClient(
            get_result_return={"parse": {"unknown": {"k": "v"}}},
        )
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)

        result = await adapter.ocr_from_file(pdf)
        assert result.markdown.startswith("```json")

    @pytest.mark.asyncio
    async def test_chunked_pdf_merges_markdown(self, tmp_path: Path, monkeypatch):
        src_pdf = tmp_path / "paper.pdf"
        src_pdf.write_bytes(b"%PDF-1.4")
        chunk1 = tmp_path / "chunk1.pdf"
        chunk2 = tmp_path / "chunk2.pdf"
        chunk1.write_bytes(b"%PDF-1.4")
        chunk2.write_bytes(b"%PDF-1.4")

        class _ChunkClient:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def upload_file(self, file_path: str):
                self.calls.append(Path(file_path).name)
                return [100 + len(self.calls)]

            def get_result(self, file_ids, timeout, poll_interval):
                fid = file_ids[0]
                return {"parse": {"markdown": f"# Part {fid}\nBody"}}

        client = _ChunkClient()
        adapter = MineruAdapter(pipeline_id="pipe-1", client_factory=lambda: client)
        monkeypatch.setattr(
            MineruAdapter,
            "_prepare_pdf_chunks",
            lambda self, _path: ([chunk1, chunk2], 12, []),
        )

        result = await adapter.ocr_from_file(src_pdf)
        assert client.calls == ["chunk1.pdf", "chunk2.pdf"]
        assert result.task_id == "101,102"
        assert "# Part 101" in result.markdown
        assert "# Part 102" in result.markdown
        assert result.metadata["chunked"] is True
        assert result.metadata["chunk_count"] == 2
        assert result.metadata["page_count"] == 12

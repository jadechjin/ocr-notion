# paper-ocr-notion

[English](README.md) | [简体中文](README.zh-CN.md)

PDF OCR with MinerU, then upload structured content to Notion.

This project provides:

- A FastAPI web app for drag-and-drop PDF upload.
- An async processing pipeline (`PDF -> OCR -> Markdown -> Notion`).
- A modular adapter design for OCR providers and upload targets.

## Features

- Official MinerU KIE SDK integration.
- Page-aware PDF chunking for MinerU limits (auto-split when pages > 10).
- Markdown extraction with multi-level fallback:
  - direct markdown fields
  - markdown URL
  - zip URL containing markdown
  - structured parse payload (`json_result_flat` / `json_result`)
- Markdown-to-Notion block conversion:
  - headings, paragraphs, lists, quotes, code blocks, images, dividers, equations, tables
- Automatic chunked Notion block append (`max_blocks_per_request`, default `100`).
- Basic DOI duplicate check (`skip` mode).
- Async in-process job queue with per-file status tracking.
- Test coverage for OCR adapter, Notion adapter, web routes, and integration flow.

## Architecture

```text
User (Web UI / API)
        |
        v
FastAPI routes (/api/upload, /api/jobs/{id}, /api/health)
        |
        v
JobManager (async background tasks)
        |
        +--> MineruAdapter (OCR)
        |       - validate PDF
        |       - split pages when needed
        |       - poll MinerU result
        |       - extract markdown
        |
        +--> NotionAdapter (Upload)
                - sanitize markdown
                - convert to Notion blocks
                - create page + append chunks
```

## Requirements

- Python `>= 3.11`
- A deployed MinerU pipeline ID
- A Notion integration token with access to your target database/data source

## Installation

```bash
# 1) Create and activate a virtual environment
python -m venv .venv

# PowerShell
.\.venv\Scripts\Activate.ps1

# 2) Install project (editable) + dev dependencies
pip install -e ".[dev]"
```

## Configuration

Copy `.env.example` to `.env` and fill required values:

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

Key environment variables:

- `MINERU_PIPELINE_ID` (required): MinerU pipeline ID.
- `MINERU_BASE_URL` (optional): default `https://mineru.net/api/kie`.
- `MINERU_TIMEOUT_S` / `MINERU_POLL_INTERVAL_S`: OCR polling behavior.
- `MINERU_MAX_CONCURRENT`: max concurrent files in one job.
- `NOTION_API_TOKEN` (required): Notion integration token.
- `NOTION_DATA_SOURCE_ID` (recommended for `NOTION_VERSION >= 2025-09-03`).
- `NOTION_DATABASE_ID` (legacy fallback).
- `NOTION_VERSION`: default `2025-09-03`.
- `NOTION_RATE_LIMIT_RPS`: default `2.5`.
- `NOTION_MAX_BLOCKS`: max blocks per Notion request (default `100`).
- `NOTION_ON_DUPLICATE`: `skip | update | create` (currently only `skip` has special behavior).
- `WEB_HOST` / `WEB_PORT`: web server bind settings.

## Run

### Option A: Windows helper script

```bat
start.bat
```

Notes:

- `start.bat` uses port `8083` internally.
- It kills existing listeners on that port before starting.

### Option B: Python module

PowerShell:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m paper_ocr_notion.web
```

Bash:

```bash
PYTHONPATH=src .venv/bin/python -m paper_ocr_notion.web
```

Open:

- `http://127.0.0.1:<WEB_PORT>`

## Usage

### Web UI

1. Open the app in your browser.
2. Drag and drop one or more PDF files.
3. Click `Upload & Process`.
4. Watch per-file status updates.
5. Open created Notion page links from the result list.

### API

#### 1) Upload files

```bash
curl -X POST "http://127.0.0.1:8080/api/upload" \
  -F "files=@/path/to/paper1.pdf" \
  -F "files=@/path/to/paper2.pdf"
```

Response:

```json
{
  "job_id": "uuid-string"
}
```

#### 2) Poll job status

```bash
curl "http://127.0.0.1:8080/api/jobs/<job_id>"
```

Response shape:

```json
{
  "job_id": "uuid",
  "status": "pending|processing|done|failed",
  "total": 2,
  "results": [
    {
      "filename": "paper1.pdf",
      "status": "pending|processing|success|failed|skipped",
      "ocr_task_id": "2181,2182",
      "notion_page_url": "https://notion.so/...",
      "error": "",
      "stage": "ocr_processing|uploading_to_notion|done"
    }
  ],
  "created_at": "ISO8601"
}
```

#### 3) Health check

```bash
curl "http://127.0.0.1:8080/api/health"
```

## Notion Upload Behavior

- Page title defaults to the filename (without `.pdf`) when no custom metadata is provided.
- Markdown is sanitized before conversion.
- Text is split to respect Notion text limits (`2000` chars per rich text chunk).
- Blocks are chunked by `NOTION_MAX_BLOCKS` (default `100`) and appended sequentially.
- If DOI exists and `NOTION_ON_DUPLICATE=skip`, no new page is created.

## Testing

Run all tests:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest -q
```

Run a focused subset:

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest tests\test_ocr\test_mineru_file.py -q
```

## Project Structure

```text
.
|-- src/paper_ocr_notion/
|   |-- config.py
|   |-- ocr/
|   |   |-- mineru_adapter.py
|   |   |-- factory.py
|   |   `-- models.py
|   |-- targets/
|   |   |-- notion_adapter.py
|   |   |-- block_builder.py
|   |   `-- factory.py
|   `-- web/
|       |-- app.py
|       |-- routes.py
|       |-- job_manager.py
|       `-- static/
|-- tests/
|-- docs/
|   `-- mineru-sdk-reference.md
|-- .env.example
|-- pyproject.toml
`-- start.bat
```

## Troubleshooting

- `OCR config missing (set MINERU_PIPELINE_ID)`:
  - Your `.env` is missing `MINERU_PIPELINE_ID`.
- `Notion auth failed: 401/403`:
  - Token invalid, or integration is not shared with target database/data source.
- `Notion resource not found: 404`:
  - Wrong `NOTION_DATA_SOURCE_ID` / `NOTION_DATABASE_ID`, or missing access.
- `MinerU pipeline file limit reached`:
  - Pipeline storage slots are full; create/deploy a new pipeline and update ID.
- OCR result looks very short:
  - Check MinerU output and ensure you are on the latest code version with structured parse fallback enabled.

## Known Limitations

- Job state is in memory only (lost on process restart).
- Uploaded temp PDF files are created in OS temp storage and are not explicitly cleaned by route code.
- `NOTION_ON_DUPLICATE=update` is not implemented as update semantics yet.
- `/api/health` reports Notion connectivity, but does not fully validate MinerU pipeline health.

## Contributing

Contributions are welcome. Suggested workflow:

1. Fork and create a feature branch.
2. Add or update tests for your change.
3. Run `pytest` locally.
4. Open a pull request with a clear change summary.

## License

No license file is currently included in this repository.
Add a `LICENSE` file (for example MIT/Apache-2.0) before open-source distribution.

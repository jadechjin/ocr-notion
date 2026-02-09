# MinerU Official SDK Technical Reference

Source pages captured with Playwright on 2026-02-09:
- https://mineru.net/apiManage/kie-sdk
- https://mineru.net/apiManage/kie-usage
- https://mineru.net/apiManage/docs

## 1) SDK package and installation

- Package: `mineru-kie-sdk`
- Install: `pip install mineru-kie-sdk`
- Local editable install (from sdk repo):
  - `cd kie/mineru_kie_sdk`
  - `pip install -e .`

## 2) Primary SDK client

- Class: `MineruKIEClient`
- Constructor parameters:
  - `base_url: str` (example: `https://mineru.net/api/kie`)
  - `pipeline_id: str`
  - `timeout: int = 30`

### Main methods

- `upload_file(file_path)`
  - Input: local file path (`str | Path`)
  - Return: uploaded `file_id` list
- `get_result(file_ids=None, timeout=60, poll_interval=5)`
  - Polls until completion or timeout
  - Return: dict with `parse`, `split`, `extract`

### Utility function

- `guess_file_type(file_input)`
  - Detects extension and MIME type

## 3) SDK error model

Documented exceptions:
- `ValueError`: bad params, unsupported file type, missing/invalid upload context
- `requests.RequestException`: network / HTTP request failures
- `TimeoutError`: polling timeout

Recommended handling:
- catch `ValueError`, `requests.RequestException`, `TimeoutError` separately

## 4) KIE limits and operation notes

From SDK + usage/faq pages:
- KIE SDK currently uses synchronous calls (no native async API)
- Typical polling control: `poll_interval`
- Common failure causes include:
  - pipeline not deployed
  - pipeline file-count limits reached
  - file too large / page count over limits
  - wrong file format

## 5) Related API response shape relevant to OCR integration

From API docs (`/apiManage/docs`) and observed batch result examples:
- Batch result entries can appear as:
  - `state: done|running|failed`
  - `err_msg`
  - `full_zip_url`
- `extract-results` responses may not include `task_id` in done state.
  Integration must not assume `task_id` is always present.

## 6) Why this matters for this project

The previous implementation depended on manual `api/v4` polling and required `task_id` for progress completion. Official SDK path uses:
- `upload_file` -> file IDs
- `get_result` -> SDK-managed polling and result aggregation

This avoids brittle custom polling logic and API-field assumptions.

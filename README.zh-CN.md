# paper-ocr-notion

[English](README.md) | [简体中文](README.zh-CN.md)

使用 MinerU 对 PDF 做 OCR，并将结构化内容上传到 Notion。

本项目提供：

- 一个支持拖拽上传 PDF 的 FastAPI Web 应用
- 一条异步处理链路（`PDF -> OCR -> Markdown -> Notion`）
- 可扩展的适配器架构（OCR Provider / Upload Target）

## 功能特性

- 集成官方 MinerU KIE SDK
- 面向 MinerU 限制的 PDF 自动分片（页数 > 10 时自动拆分）
- 多级 Markdown 提取回退机制：
  - 直接 markdown 字段
  - markdown URL
  - 包含 markdown 的 zip URL
  - 结构化解析结果（`json_result_flat` / `json_result`）
- Markdown -> Notion Block 转换支持：
  - 标题、段落、列表、引用、代码块、图片、分割线、公式、表格
- Notion block 自动分批追加（`max_blocks_per_request`，默认 `100`）
- 基础 DOI 去重检查（`skip` 模式）
- 进程内异步任务队列，支持逐文件状态跟踪
- 覆盖 OCR 适配器、Notion 适配器、Web 路由、集成流程的测试

## 架构

```text
用户 (Web UI / API)
        |
        v
FastAPI routes (/api/upload, /api/jobs/{id}, /api/health)
        |
        v
JobManager (异步后台任务)
        |
        +--> MineruAdapter (OCR)
        |       - 校验 PDF
        |       - 按页分片
        |       - 轮询 MinerU 结果
        |       - 提取 Markdown
        |
        +--> NotionAdapter (上传)
                - 清洗 Markdown
                - 转换 Notion blocks
                - 创建页面并分批追加
```

## 环境要求

- Python `>= 3.11`
- 可用的 MinerU pipeline（已部署）
- 一个有目标数据库/数据源访问权限的 Notion Integration Token

## 安装

```bash
# 1) 创建并激活虚拟环境
python -m venv .venv

# PowerShell
.\.venv\Scripts\Activate.ps1

# 2) 安装项目（可编辑模式）和开发依赖
pip install -e ".[dev]"
```

## 配置

复制 `.env.example` 为 `.env`，并填写必要配置：

```powershell
Copy-Item .env.example .env
```

```bash
cp .env.example .env
```

关键环境变量说明：

- `MINERU_PIPELINE_ID`（必填）：MinerU pipeline ID
- `MINERU_BASE_URL`（可选）：默认 `https://mineru.net/api/kie`
- `MINERU_TIMEOUT_S` / `MINERU_POLL_INTERVAL_S`：OCR 轮询参数
- `MINERU_MAX_CONCURRENT`：单任务最大并发文件数
- `NOTION_API_TOKEN`（必填）：Notion integration token
- `NOTION_DATA_SOURCE_ID`（推荐，`NOTION_VERSION >= 2025-09-03`）
- `NOTION_DATABASE_ID`（兼容旧版 API）
- `NOTION_VERSION`：默认 `2025-09-03`
- `NOTION_RATE_LIMIT_RPS`：默认 `2.5`
- `NOTION_MAX_BLOCKS`：单次 Notion 请求最大 block 数（默认 `100`）
- `NOTION_ON_DUPLICATE`：`skip | update | create`（当前仅 `skip` 有特殊逻辑）
- `WEB_HOST` / `WEB_PORT`：Web 服务监听地址与端口

## 运行

### 方式 A：Windows 启动脚本

```bat
start.bat
```

说明：

- `start.bat` 内部使用端口 `8083`
- 启动前会清理该端口上的已有监听进程

### 方式 B：Python 模块启动

PowerShell：

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m paper_ocr_notion.web
```

Bash：

```bash
PYTHONPATH=src .venv/bin/python -m paper_ocr_notion.web
```

访问：

- `http://127.0.0.1:<WEB_PORT>`

## 使用方式

### Web UI

1. 浏览器打开应用页面
2. 拖拽一个或多个 PDF 文件
3. 点击 `Upload & Process`
4. 查看每个文件的处理状态
5. 在结果区打开 Notion 页面链接

### API

#### 1) 上传文件

```bash
curl -X POST "http://127.0.0.1:8080/api/upload" \
  -F "files=@/path/to/paper1.pdf" \
  -F "files=@/path/to/paper2.pdf"
```

返回：

```json
{
  "job_id": "uuid-string"
}
```

#### 2) 轮询任务状态

```bash
curl "http://127.0.0.1:8080/api/jobs/<job_id>"
```

返回结构：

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

#### 3) 健康检查

```bash
curl "http://127.0.0.1:8080/api/health"
```

## Notion 上传行为说明

- 未提供元数据时，页面标题默认取 PDF 文件名（去掉 `.pdf`）
- 上传前会先清洗 Markdown
- 文本会按 Notion 限制分段（每段 rich text 最长 `2000` 字符）
- blocks 会按 `NOTION_MAX_BLOCKS` 分批并顺序追加
- 当 DOI 存在且 `NOTION_ON_DUPLICATE=skip` 时，不会创建新页面

## 测试

运行全部测试：

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest -q
```

运行指定测试：

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m pytest tests\test_ocr\test_mineru_file.py -q
```

## 项目结构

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

## 常见问题

- `OCR config missing (set MINERU_PIPELINE_ID)`：
  - `.env` 未配置 `MINERU_PIPELINE_ID`
- `Notion auth failed: 401/403`：
  - Token 无效，或 integration 未共享到目标数据库/数据源
- `Notion resource not found: 404`：
  - `NOTION_DATA_SOURCE_ID` / `NOTION_DATABASE_ID` 配置错误，或无访问权限
- `MinerU pipeline file limit reached`：
  - pipeline 文件槽位已满，需要新建并部署 pipeline 后更新 ID
- OCR 结果异常短：
  - 检查 MinerU 返回结构，并确认使用了包含 structured parse 回退逻辑的最新代码

## 已知限制

- 任务状态仅保存在内存，进程重启后会丢失
- 路由层上传的临时 PDF 文件未显式清理
- `NOTION_ON_DUPLICATE=update` 目前未实现真正的更新语义
- `/api/health` 目前只检查 Notion 连通性，不是 MinerU 的完整健康检测

## 贡献

欢迎提交贡献。建议流程：

1. Fork 并创建功能分支
2. 为改动补充或更新测试
3. 本地运行 `pytest`
4. 提交 PR 并说明变更内容与影响

## 许可证

当前仓库尚未包含许可证文件。
如果计划开源分发，建议添加 `LICENSE`（如 MIT / Apache-2.0）。

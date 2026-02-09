"""Configuration loading for paper-ocr-notion."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel


class OCRConfig(BaseModel):
    provider: str = "mineru"
    pipeline_id: str = ""
    base_url: str = "https://mineru.net/api/kie"
    timeout_s: int = 300
    poll_interval_s: int = 5
    max_concurrent: int = 5


class NotionConfig(BaseModel):
    """Configuration for Notion upload target."""

    api_token: str = ""
    # For Notion API >= 2025-09-03 this should be a data_source id.
    # We keep the historical field name for backward compatibility.
    database_id: str = ""
    version: str = "2025-09-03"
    rate_limit_rps: float = 2.5
    max_blocks_per_request: int = 100
    max_text_length: int = 2000
    on_duplicate: str = "skip"  # skip | update | create


class WebConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8080
    max_upload_size_mb: int = 200


class AppConfig(BaseModel):
    ocr: OCRConfig | None = None
    notion: NotionConfig | None = None
    web: WebConfig | None = None


def load_config(env_path: str | Path | None = None) -> AppConfig:
    """Load configuration from environment variables (.env file)."""
    if env_path:
        load_dotenv(env_path)
    else:
        load_dotenv()

    # OCR config - None if no pipeline id
    ocr: OCRConfig | None = None
    mineru_pipeline_id = os.getenv("MINERU_PIPELINE_ID", "")
    if mineru_pipeline_id:
        ocr = OCRConfig(
            provider=os.getenv("MINERU_PROVIDER", "mineru"),
            pipeline_id=mineru_pipeline_id,
            base_url=os.getenv("MINERU_BASE_URL", "https://mineru.net/api/kie"),
            timeout_s=int(os.getenv("MINERU_TIMEOUT_S", "300")),
            poll_interval_s=int(os.getenv("MINERU_POLL_INTERVAL_S", "5")),
            max_concurrent=int(os.getenv("MINERU_MAX_CONCURRENT", "5")),
        )

    # Notion config - None if no token
    notion: NotionConfig | None = None
    notion_token = os.getenv("NOTION_API_TOKEN", "")
    if notion_token:
        notion_target_id = os.getenv("NOTION_DATA_SOURCE_ID") or os.getenv(
            "NOTION_DATABASE_ID", ""
        )
        notion = NotionConfig(
            api_token=notion_token,
            database_id=notion_target_id,
            version=os.getenv("NOTION_VERSION", "2025-09-03"),
            rate_limit_rps=float(os.getenv("NOTION_RATE_LIMIT_RPS", "2.5")),
            max_blocks_per_request=int(os.getenv("NOTION_MAX_BLOCKS", "100")),
            max_text_length=int(os.getenv("NOTION_MAX_TEXT_LENGTH", "2000")),
            on_duplicate=os.getenv("NOTION_ON_DUPLICATE", "skip"),
        )

    # Web config
    web: WebConfig | None = None
    web_host = os.getenv("WEB_HOST")
    web_port = os.getenv("WEB_PORT")
    if web_host or web_port:
        web = WebConfig(
            host=web_host or "127.0.0.1",
            port=int(web_port or "8080"),
            max_upload_size_mb=int(os.getenv("WEB_MAX_UPLOAD_SIZE_MB", "200")),
        )

    return AppConfig(ocr=ocr, notion=notion, web=web)

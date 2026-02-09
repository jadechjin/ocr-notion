"""FastAPI application factory."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from paper_ocr_notion.config import AppConfig


def create_app(config: AppConfig | None = None):
    """Create FastAPI app with routes and static files."""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.staticfiles import StaticFiles

    from paper_ocr_notion.config import load_config
    from paper_ocr_notion.ocr.factory import create_ocr_provider
    from paper_ocr_notion.targets.factory import create_upload_target
    from paper_ocr_notion.web.job_manager import JobManager
    from paper_ocr_notion.web.routes import create_routes

    cfg = config or load_config()

    if not cfg.ocr:
        raise RuntimeError("OCR config missing (set MINERU_PIPELINE_ID)")
    if not cfg.notion:
        raise RuntimeError("Notion config missing (set NOTION_API_TOKEN)")

    ocr_provider = create_ocr_provider(
        provider=cfg.ocr.provider,
        pipeline_id=cfg.ocr.pipeline_id,
        base_url=cfg.ocr.base_url,
        request_timeout_s=cfg.ocr.timeout_s,
    )
    upload_target = create_upload_target(cfg.notion)
    job_manager = JobManager(
        ocr_provider=ocr_provider,
        upload_target=upload_target,
        max_concurrent=cfg.ocr.max_concurrent,
    )

    app = FastAPI(title="Paper OCR + Notion Upload")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(create_routes(job_manager))

    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

    return app

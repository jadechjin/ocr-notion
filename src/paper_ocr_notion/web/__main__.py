"""Entry point: python -m paper_ocr_notion.web"""

from __future__ import annotations

import logging
import sys


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )

    try:
        import uvicorn
    except ImportError:
        print("uvicorn not installed. Run: pip install paper-ocr-notion")
        sys.exit(1)

    from paper_ocr_notion.web.app import create_app
    from paper_ocr_notion.config import load_config

    config = load_config()
    web_cfg = config.web
    host = web_cfg.host if web_cfg else "127.0.0.1"
    port = web_cfg.port if web_cfg else 8080

    app = create_app(config)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()

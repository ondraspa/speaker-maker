#!/usr/bin/env python3
"""Cross-platform launcher for Speaker Studio CAD (Linux, macOS, Windows, Docker/Cloud).

Starts the FastAPI + built React SPA backend on http://127.0.0.1:8765 (or $HOST:$PORT)
and optionally opens the interactive UI in the default browser.
"""

from __future__ import annotations

import argparse
import os
import threading
import time
import webbrowser

import uvicorn


def _open_browser_when_ready(url: str, delay_s: float = 1.2) -> None:
    time.sleep(delay_s)
    webbrowser.open(url)


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch Speaker Studio CAD Web/Desktop Server")
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8765")))
    parser.add_argument("--workers", type=int, default=int(os.getenv("WORKERS", "1")))
    parser.add_argument("--log-level", default=os.getenv("LOG_LEVEL", "info"))
    parser.add_argument("--prod", action="store_true", help="Production mode (0.0.0.0, no browser, proxy headers)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    host = "0.0.0.0" if args.prod and args.host == "127.0.0.1" else args.host
    workers = max(1, args.workers)
    no_browser = args.no_browser or args.prod or os.getenv("NO_BROWSER", "").lower() in ("1", "true", "yes")

    url = f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{args.port}"
    print(f"Starting Speaker Studio CAD at {url} (host={host}, workers={workers}) ...")
    if not no_browser:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

    uvicorn.run(
        "speaker_sim.api:app",
        host=host,
        port=args.port,
        workers=workers,
        log_level=args.log_level,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


if __name__ == "__main__":
    main()

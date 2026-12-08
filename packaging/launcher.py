#!/usr/bin/env python3
"""Standalone cross-platform desktop & CLI entrypoint for packaged Speaker Studio CAD builds.

Works identically inside macOS .app/.dmg, Linux .deb/.rpm/.pkg.tar.zst, and Windows Setup .exe
without requiring a system Python or Node installation.
"""

from __future__ import annotations

import argparse
import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from platformdirs import user_log_dir


def _setup_safe_stdio() -> Path:
    """Redirect stdout/stderr to a rotating user log file when launched windowless (macOS .app / Windows GUI)."""
    log_dir = Path(user_log_dir("speaker-analyzer", "SpeakerAnalyzer"))
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "speaker-studio.log"
    if sys.stdout is None or sys.stderr is None:
        log_file = log_path.open("a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = log_file  # type: ignore[assignment]
        if sys.stderr is None:
            sys.stderr = log_file  # type: ignore[assignment]
    return log_path


def _find_free_port(host: str, preferred: int, max_tries: int = 40) -> int:
    for port in range(preferred, preferred + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return preferred


def _wait_and_open_browser(url: str, timeout_s: float = 15.0) -> None:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with opener.open(f"{url}/api/health", timeout=1.0) as resp:
                if resp.status == 200:
                    webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.2)


def _run_smoke_health_check(host: str, port: int) -> int:
    """Start uvicorn in a daemon thread, verify live HTML + API endpoints, then exit cleanly (used in CI)."""
    import uvicorn
    from speaker_sim.api import app as fastapi_app

    config = uvicorn.Config(
        fastapi_app,
        host=host,
        port=port,
        log_level="warning",
        log_config=None,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 20.0
    ok = False
    last_err = ""
    while time.monotonic() < deadline:
        try:
            with opener.open(f"{base}/api/health", timeout=2.0) as r1:
                assert r1.status == 200 and b'"status":"ok"' in r1.read()
            with opener.open(f"{base}/api/cad/printers", timeout=2.0) as r2:
                assert r2.status == 200 and b"phrozen_mighty_16k" in r2.read()
            with opener.open(f"{base}/", timeout=2.0) as r3:
                body = r3.read()
                assert r3.status == 200 and b'<div id="root">' in body
            # Prove native manifold3d + shapely + trimesh + scipy execute inside the frozen binary!
            import json
            with opener.open(f"{base}/api/default-design", timeout=4.0) as r4:
                design_bytes = r4.read()
            req_cad = urllib.request.Request(
                f"{base}/api/cad/default",
                data=design_bytes,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req_cad, timeout=4.0) as r5:
                cad_bytes = r5.read()
            eval_payload = json.dumps({"design": json.loads(design_bytes), "cad": json.loads(cad_bytes)}).encode("utf-8")
            req_eval = urllib.request.Request(
                f"{base}/api/cad/evaluate",
                data=eval_payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req_eval, timeout=15.0) as r6:
                eval_resp = json.loads(r6.read())
                assert r6.status == 200 and eval_resp["cad_eval"]["exact_metrics"]["watertight"] is True
            ok = True
            break
        except Exception as exc:
            last_err = str(exc)
            time.sleep(0.25)

    server.should_exit = True
    thread.join(timeout=5.0)
    if ok:
        print(f"SMOKE_TEST_OK ({base})")
        return 0
    print(f"SMOKE_TEST_FAILED: {last_err}", file=sys.stderr)
    return 1


def main() -> None:
    log_path = _setup_safe_stdio()

    # Forward `--cli ...` directly to the Typer headless CLI!
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from speaker_sim.cli import app as cli_app

        sys.argv = [sys.argv[0], *sys.argv[2:]]
        cli_app()
        return

    from speaker_sim import __version__

    parser = argparse.ArgumentParser(
        prog="speaker-studio-cad",
        description="Speaker Studio CAD — Parametric 3D Loudspeaker CAD, Acoustics & DFM Suite",
    )
    parser.add_argument("--version", action="version", version=f"Speaker Studio CAD {__version__}")
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8765")))
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser window")
    parser.add_argument(
        "--health-check",
        action="store_true",
        help="Start server, run end-to-end HTTP smoke check against built UI & API, and exit",
    )
    # Ignore macOS Finder Process Serial Number argument (-psn_0_...) when double-clicked as .app
    args, _unknown = parser.parse_known_args()

    # Configure clean logging safe for console=False GUI executables
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_path, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )

    port = _find_free_port(args.host, args.port)

    if args.health_check:
        raise SystemExit(_run_smoke_health_check("127.0.0.1", port))

    import uvicorn
    from speaker_sim.api import app as fastapi_app

    display_host = "127.0.0.1" if args.host == "0.0.0.0" else args.host
    url = f"http://{display_host}:{port}"
    print(f"Speaker Studio CAD v{__version__} starting at {url} (log: {log_path})", flush=True)

    no_browser = args.no_browser or os.getenv("NO_BROWSER", "").lower() in ("1", "true", "yes")
    if not no_browser:
        threading.Thread(target=_wait_and_open_browser, args=(url,), daemon=True).start()

    # Pass log_config=None so uvicorn never calls sys.stdout.isatty() on windowless GUI bundles!
    uvicorn.run(
        fastapi_app,
        host=args.host,
        port=port,
        log_level=os.getenv("LOG_LEVEL", "info"),
        log_config=None,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )


if __name__ == "__main__":
    main()

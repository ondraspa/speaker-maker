# -*- mode: python ; coding: utf-8 -*-
"""Unified Cross-Platform PyInstaller Spec for Speaker Studio CAD (macOS ARM64/x64, Linux, Windows)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

REPO_ROOT = Path(SPECPATH).resolve().parent
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"
EXAMPLES_DIR = REPO_ROOT / "examples"
ICONS_DIR = REPO_ROOT / "packaging" / "icons"
VERSION = os.getenv("APP_VERSION", "1.0.0")

if not (FRONTEND_DIST / "index.html").is_file():
    raise RuntimeError(
        f"Missing built frontend bundle at {FRONTEND_DIST}. Run `cd frontend && npm run build` first."
    )

datas: list[tuple[str, str]] = [
    (str(FRONTEND_DIST), "frontend/dist"),
    (str(EXAMPLES_DIR), "examples"),
]
binaries: list[tuple[str, str]] = []
hiddenimports: list[str] = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
    "multipart",
    "python_multipart",
    "email.mime.multipart",
    "email.mime.text",
]

# Collect native libraries & data cleanly for CAD / geometry / acoustic scientific stack
for pkg in ("manifold3d", "shapely", "trimesh", "ezdxf", "platformdirs"):
    try:
        pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_bins
        hiddenimports += pkg_hidden
    except Exception:
        pass

hiddenimports += collect_submodules("speaker_sim")
hiddenimports += collect_submodules("scipy.special")
hiddenimports += collect_submodules("scipy.optimize")
hiddenimports += collect_submodules("scipy.interpolate")
hiddenimports += collect_submodules("scipy.signal")

a = Analysis(
    [str(REPO_ROOT / "packaging" / "launcher.py")],
    pathex=[str(REPO_ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={
        "matplotlib": {
            "backends": "Agg",
        }
    },
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "IPython", "jupyter"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe_name = "SpeakerStudioCAD" if sys.platform == "win32" else "speaker-studio-cad"
icon_file = (
    str(ICONS_DIR / "speaker-studio-cad.ico")
    if sys.platform == "win32"
    else str(ICONS_DIR / "speaker-studio-cad.icns")
    if sys.platform == "darwin"
    else None
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=exe_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    # Keep console=False on macOS .app / Windows desktop app; launcher redirects stdio cleanly to log file
    console=(sys.platform.startswith("linux")),
    disable_windowed_traceback=False,
    argv_emulation=False,
    icon=icon_file,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="speaker-studio-cad",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Speaker Studio CAD.app",
        icon=str(ICONS_DIR / "speaker-studio-cad.icns"),
        bundle_identifier="dev.antigravity.speaker-studio-cad",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Speaker Studio CAD",
            "CFBundleName": "Speaker Studio CAD",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.graphics-design",
            "NSPrincipalClass": "NSApplication",
        },
    )

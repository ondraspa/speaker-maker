#!/usr/bin/env python3
"""Generate crisp native application icons (.png, .ico, .icns, .svg) for macOS, Linux, and Windows packages."""

from __future__ import annotations

import shutil
import struct
from pathlib import Path

from PIL import Image, ImageDraw


def _render_master_icon(size: int = 1024) -> Image.Image:
    """Render a high-DPI dark studio loudspeaker cabinet icon with cyan-indigo acoustic rings."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Rounded dark navy background with subtle gradient
    pad = int(size * 0.04)
    rad = int(size * 0.21)
    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg_draw = ImageDraw.Draw(bg)
    for y in range(size):
        t = y / max(1, size - 1)
        r = int(15 + (28 - 15) * t)
        g = int(23 + (41 - 23) * t)
        b = int(42 + (68 - 42) * t)
        bg_draw.line([(0, y), (size, y)], fill=(r, g, b, 255))

    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, size - pad, size - pad], radius=rad, fill=255)
    img.paste(bg, (0, 0), mask)

    # Subtle outer cyan bevel border
    draw = ImageDraw.Draw(img)
    bw = max(6, int(size * 0.016))
    draw.rounded_rectangle(
        [pad + bw // 2, pad + bw // 2, size - pad - bw // 2, size - pad - bw // 2],
        radius=rad,
        outline=(56, 189, 248, 175),
        width=bw,
    )

    # Loudspeaker cabinet silhouette
    cx = size // 2
    cab_w = int(size * 0.50)
    cab_h = int(size * 0.72)
    x0, y0 = cx - cab_w // 2, (size - cab_h) // 2
    x1, y1 = cx + cab_w // 2, y0 + cab_h
    cab_r = int(size * 0.075)
    cab_stroke = max(10, int(size * 0.036))

    draw.rounded_rectangle(
        [x0, y0, x1, y1],
        radius=cab_r,
        fill=(22, 33, 55, 235),
        outline=(56, 189, 248, 255),
        width=cab_stroke,
    )

    # Upper tweeter dome
    ty = int(y0 + cab_h * 0.24)
    tr_outer = int(size * 0.088)
    tr_inner = int(size * 0.044)
    draw.ellipse([cx - tr_outer, ty - tr_outer, cx + tr_outer, ty + tr_outer], outline=(129, 140, 248, 255), width=max(8, int(size * 0.022)))
    draw.ellipse([cx - tr_inner, ty - tr_inner, cx + tr_inner, ty + tr_inner], fill=(56, 189, 248, 255))

    # Lower woofer cone + dust cap + acoustic glow ring
    wy = int(y0 + cab_h * 0.65)
    wr_outer = int(size * 0.175)
    wr_mid = int(size * 0.120)
    wr_cap = int(size * 0.062)
    draw.ellipse([cx - wr_outer, wy - wr_outer, cx + wr_outer, wy + wr_outer], fill=(15, 23, 42, 255), outline=(56, 189, 248, 255), width=max(10, int(size * 0.032)))
    draw.ellipse([cx - wr_mid, wy - wr_mid, cx + wr_mid, wy + wr_mid], outline=(129, 140, 248, 220), width=max(6, int(size * 0.016)))
    draw.ellipse([cx - wr_cap, wy - wr_cap, cx + wr_cap, wy + wr_cap], fill=(56, 189, 248, 255))

    # Subtle bottom horn mouth slot
    sw = int(cab_w * 0.56)
    sh = int(size * 0.036)
    sy = int(y1 - cab_h * 0.095)
    draw.rounded_rectangle([cx - sw // 2, sy - sh // 2, cx + sw // 2, sy + sh // 2], radius=sh // 2, fill=(34, 211, 238, 230))

    return img


def _write_icns(master: Image.Image, out_path: Path) -> None:
    """Write a valid Apple .icns file in pure Python (works on macOS, Linux, and Windows!)."""
    import io

    # Modern macOS PNG-backed ICNS icon types
    entries: list[tuple[bytes, int]] = [
        (b"icp4", 16),
        (b"icp5", 32),
        (b"icp6", 64),
        (b"ic07", 128),
        (b"ic08", 256),
        (b"ic09", 512),
        (b"ic10", 1024),
    ]
    chunks: list[bytes] = []
    for ostype, px in entries:
        resized = master.resize((px, px), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        resized.save(buf, format="PNG")
        data = buf.getvalue()
        chunks.append(ostype + struct.pack(">I", len(data) + 8) + data)

    body = b"".join(chunks)
    header = b"icns" + struct.pack(">I", len(body) + 8)
    out_path.write_bytes(header + body)


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    icons_dir = repo_root / "packaging" / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)

    master = _render_master_icon(1024)

    # 1. PNG (512x512) for Linux hicolor & docs
    png_path = icons_dir / "speaker-studio-cad.png"
    master.resize((512, 512), Image.Resampling.LANCZOS).save(png_path, format="PNG")

    # 2. Multi-resolution ICO for Windows Setup & EXE
    ico_path = icons_dir / "speaker-studio-cad.ico"
    master.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    # 3. Apple ICNS for macOS .app bundle
    icns_path = icons_dir / "speaker-studio-cad.icns"
    _write_icns(master, icns_path)

    # 4. Copy scalable SVG icon from frontend/public/favicon.svg
    svg_src = repo_root / "frontend" / "public" / "favicon.svg"
    svg_dst = icons_dir / "speaker-studio-cad.svg"
    if svg_src.is_file():
        shutil.copy2(svg_src, svg_dst)

    print(f"Generated icons in {icons_dir}:")
    for p in sorted(icons_dir.iterdir()):
        print(f"  - {p.name} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()

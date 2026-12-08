"""Cabinet panel cut-list calculator, 2D folding diagram, CSV and PDF report generator."""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.backends.backend_pdf import PdfPages

from speaker_sim.models import SystemDesign


def generate_cutlist_rows(design: SystemDesign) -> list[dict[str, Any]]:
    """Calculate exterior butt-joint cabinet panel cut-list (mm) plus TL internal fold partitions."""
    w = design.baffle.width_mm
    h = design.baffle.height_mm
    d = design.baffle.depth_mm
    t = design.baffle.wall_thickness_mm

    inner_w = max(20.0, w - 2.0 * t)
    inner_h = max(20.0, h - 2.0 * t)
    inner_d = max(20.0, d - 2.0 * t)

    rows: list[dict[str, Any]] = [
        {"panel": "Front Baffle", "qty": 1, "width_mm": round(w, 1), "height_mm": round(h, 1), "thickness_mm": t, "notes": f"Edge: {design.baffle.edge_treatment} ({design.baffle.edge_radius_mm} mm)"},
        {"panel": "Rear Panel", "qty": 1, "width_mm": round(w, 1), "height_mm": round(h, 1), "thickness_mm": t, "notes": "Terminal cup cutout"},
        {"panel": "Side Panels (L/R)", "qty": 2, "width_mm": round(inner_d, 1), "height_mm": round(h, 1), "thickness_mm": t, "notes": "Full height between front & rear"},
        {"panel": "Top & Bottom Panels", "qty": 2, "width_mm": round(inner_w, 1), "height_mm": round(inner_d, 1), "thickness_mm": t, "notes": "Inset between sides"},
    ]

    # Add internal folded Transmission Line partitions if any driver uses a TL topology
    for drv in design.drivers:
        if drv.enabled and drv.enclosure.topology in ("transmission_line", "tapered_tl", "mltl"):
            folds = max(1, drv.enclosure.tl_folds)
            seg_len_mm = (drv.enclosure.tl_length_m * 1e3) / (folds + 1)
            part_len = min(inner_h - 45.0, max(80.0, seg_len_mm - 35.0))
            rows.append(
                {
                    "panel": f"TL Fold Partition ({drv.id})",
                    "qty": folds,
                    "width_mm": round(inner_w, 1),
                    "height_mm": round(part_len, 1),
                    "thickness_mm": t,
                    "notes": f"{folds} internal 180° fold(s), L={drv.enclosure.tl_length_m:.2f}m, throat={drv.enclosure.tl_throat_area_cm2:.0f}cm², mouth={drv.enclosure.tl_mouth_area_cm2:.0f}cm²",
                }
            )
            break

    return rows


def cutlist_to_csv(design: SystemDesign) -> str:
    """Serialize panel cut-list to CSV text."""
    rows = generate_cutlist_rows(design)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["panel", "qty", "width_mm", "height_mm", "thickness_mm", "notes"])
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def generate_cutlist_pdf(design: SystemDesign, out_path: Path | None = None) -> bytes:
    """Generate a 2D enclosure folding diagram + panel cut-list PDF report."""
    rows = generate_cutlist_rows(design)
    w = design.baffle.width_mm
    h = design.baffle.height_mm
    d = design.baffle.depth_mm
    t = design.baffle.wall_thickness_mm

    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        fig = plt.figure(figsize=(11, 8.5), dpi=150)
        fig.suptitle(f"Enclosure Blueprint & Cut-List — {design.name}", fontsize=14, fontweight="bold")

        # Left: Front Baffle Elevation
        ax1 = fig.add_subplot(2, 2, 1)
        ax1.set_title(f"Front Baffle ({w:.0f} × {h:.0f} mm, {design.baffle.edge_treatment} {design.baffle.edge_radius_mm:.0f}mm)")
        ax1.add_patch(patches.Rectangle((0, 0), w, h, fill=False, edgecolor="#1e293b", linewidth=2))
        ax1.add_patch(patches.Rectangle((t, t), w - 2 * t, h - 2 * t, fill=False, edgecolor="#94a3b8", linestyle="--", linewidth=1))
        for drv in design.drivers:
            if not drv.enabled:
                continue
            ax1.add_patch(patches.Circle((drv.baffle_x_mm, drv.baffle_y_mm), drv.ts.diameter_mm / 2.0, fill=False, edgecolor="#2563eb", linewidth=1.5))
            ax1.add_patch(patches.Circle((drv.baffle_x_mm, drv.baffle_y_mm), drv.ts.cutout_mm / 2.0, fill=False, edgecolor="#dc2626", linestyle="--", linewidth=1.2))
            ax1.text(drv.baffle_x_mm, drv.baffle_y_mm, drv.id, ha="center", va="center", fontsize=8, color="#0f172a")
        ax1.set_xlim(-25, w + 25)
        ax1.set_ylim(-25, h + 25)
        ax1.set_aspect("equal", adjustable="box")
        ax1.set_xlabel("Width (mm)")
        ax1.set_ylabel("Height (mm)")
        ax1.grid(True, linestyle=":", alpha=0.5)

        # Right: Side Cross-Section / Folded TL Diagram
        ax2 = fig.add_subplot(2, 2, 2)
        ax2.set_title(f"Side Cross-Section / Folding Diagram (Depth {d:.0f} mm)")
        ax2.add_patch(patches.Rectangle((0, 0), d, h, fill=False, edgecolor="#1e293b", linewidth=2))
        ax2.add_patch(patches.Rectangle((t, t), d - 2 * t, h - 2 * t, fill=False, edgecolor="#64748b", linewidth=1))
        # Draw TL fold partitions if applicable
        tl_drv = next(
            (dr for dr in design.drivers if dr.enabled and dr.enclosure.topology in ("transmission_line", "tapered_tl", "mltl")),
            None,
        )
        if tl_drv is not None:
            folds = max(1, tl_drv.enclosure.tl_folds)
            inner_d = d - 2 * t
            inner_h = h - 2 * t
            step_x = inner_d / (folds + 1)
            gap = max(35.0, inner_h * 0.14)
            for i in range(1, folds + 1):
                px = t + i * step_x
                if i % 2 == 1:
                    ax2.plot([px, px], [t + gap, h - t], color="#0284c7", linewidth=2.5)
                else:
                    ax2.plot([px, px], [t, h - t - gap], color="#0284c7", linewidth=2.5)
            ax2.text(d / 2, h / 2, f"Folded TL\nL={tl_drv.enclosure.tl_length_m:.2f}m", ha="center", va="center", fontsize=9, color="#0369a1", bbox=dict(boxstyle="round", fc="white", alpha=0.8))
        ax2.set_xlim(-25, d + 25)
        ax2.set_ylim(-25, h + 25)
        ax2.set_aspect("equal", adjustable="box")
        ax2.set_xlabel("Depth (mm)")
        ax2.set_ylabel("Height (mm)")
        ax2.grid(True, linestyle=":", alpha=0.5)

        # Bottom: Cut-List Table
        ax3 = fig.add_subplot(2, 1, 2)
        ax3.axis("off")
        table_data = [[r["panel"], str(r["qty"]), f"{r['width_mm']:.1f}", f"{r['height_mm']:.1f}", f"{r['thickness_mm']:.1f}", r["notes"]] for r in rows]
        tbl = ax3.table(
            cellText=table_data,
            colLabels=["Panel", "Qty", "Width (mm)", "Height (mm)", "Thick (mm)", "Notes"],
            loc="center",
            cellLoc="left",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(8.5)
        tbl.scale(1.0, 1.45)

        fig.tight_layout(rect=[0, 0.02, 1, 0.94])
        pdf.savefig(fig)
        plt.close(fig)

    pdf_bytes = buf.getvalue()
    if out_path is not None:
        out_path.write_bytes(pdf_bytes)
    return pdf_bytes

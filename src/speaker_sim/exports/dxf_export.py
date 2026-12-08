"""2D CAD (.dxf) exporter for front baffle, driver cutouts, ports, and folded TL side section."""

from __future__ import annotations

import io
from pathlib import Path

import ezdxf

from speaker_sim.models import SystemDesign


def generate_baffle_dxf(design: SystemDesign, out_path: Path | None = None) -> bytes:
    """Create a 2D DXF (units: mm) with Front Baffle cutouts and Side Folding Elevation."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    msp = doc.modelspace()

    # Create clean CAD layers
    doc.layers.add("OUTLINE", color=7)
    doc.layers.add("CUTOUT", color=1)
    doc.layers.add("FLANGE_RECESS", color=5)
    doc.layers.add("INTERNAL_WALLS", color=3)
    doc.layers.add("EDGE_TREATMENT", color=6)

    w = design.baffle.width_mm
    h = design.baffle.height_mm
    d = design.baffle.depth_mm
    t = design.baffle.wall_thickness_mm

    # 1. Front Baffle Outline (origin 0,0)
    msp.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h), (0, 0)], dxfattribs={"layer": "OUTLINE"})
    msp.add_lwpolyline(
        [(t, t), (w - t, t), (w - t, h - t), (t, h - t), (t, t)],
        dxfattribs={"layer": "INTERNAL_WALLS"},
    )

    # Edge round-over / chamfer reference line
    if design.baffle.edge_treatment != "sharp" and design.baffle.edge_radius_mm > 0:
        r = min(design.baffle.edge_radius_mm, min(w, h) * 0.25)
        msp.add_lwpolyline(
            [(r, r), (w - r, r), (w - r, h - r), (r, h - r), (r, r)],
            dxfattribs={"layer": "EDGE_TREATMENT"},
        )

    # Driver cutouts & flush-mount flange recesses
    for drv in design.drivers:
        if not drv.enabled:
            continue
        cx, cy = drv.baffle_x_mm, drv.baffle_y_mm
        msp.add_circle((cx, cy), radius=drv.ts.cutout_mm / 2.0, dxfattribs={"layer": "CUTOUT"})
        msp.add_circle((cx, cy), radius=drv.ts.diameter_mm / 2.0, dxfattribs={"layer": "FLANGE_RECESS"})

        # Add front port cutout near bottom center if vented
        if drv.enclosure.topology == "vented":
            if drv.enclosure.port_type == "circular":
                pr = drv.enclosure.port_diameter_mm / 2.0
                msp.add_circle((w / 2.0, t + pr + 15.0), radius=pr, dxfattribs={"layer": "CUTOUT"})
            else:
                pw = min(drv.enclosure.port_width_mm, w - 2.0 * t)
                ph = drv.enclosure.port_height_mm
                x0 = (w - pw) / 2.0
                y0 = t + 10.0
                msp.add_lwpolyline(
                    [(x0, y0), (x0 + pw, y0), (x0 + pw, y0 + ph), (x0, y0 + ph), (x0, y0)],
                    dxfattribs={"layer": "CUTOUT"},
                )

    # 2. Side Cross-Section / Folded TL Layout placed to the right of the baffle
    ox = w + 60.0
    msp.add_lwpolyline(
        [(ox, 0), (ox + d, 0), (ox + d, h), (ox, h), (ox, 0)],
        dxfattribs={"layer": "OUTLINE"},
    )
    msp.add_lwpolyline(
        [(ox + t, t), (ox + d - t, t), (ox + d - t, h - t), (ox + t, h - t), (ox + t, t)],
        dxfattribs={"layer": "INTERNAL_WALLS"},
    )

    tl_drv = next(
        (dr for dr in design.drivers if dr.enabled and dr.enclosure.topology in ("transmission_line", "tapered_tl", "mltl")),
        None,
    )
    if tl_drv is not None:
        folds = max(1, tl_drv.enclosure.tl_folds)
        inner_d = d - 2.0 * t
        inner_h = h - 2.0 * t
        step_x = inner_d / (folds + 1)
        gap = max(35.0, inner_h * 0.14)
        for i in range(1, folds + 1):
            px = ox + t + i * step_x
            if i % 2 == 1:
                msp.add_line((px, t + gap), (px, h - t), dxfattribs={"layer": "INTERNAL_WALLS"})
            else:
                msp.add_line((px, t), (px, h - t - gap), dxfattribs={"layer": "INTERNAL_WALLS"})

    text_stream = io.StringIO()
    doc.write(text_stream)
    dxf_bytes = text_stream.getvalue().encode("utf-8")
    if out_path is not None:
        out_path.write_bytes(dxf_bytes)
    return dxf_bytes

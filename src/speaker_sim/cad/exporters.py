"""Production CAD/CAM exporters: Watertight / Bed-Split STL, Multi-Body OBJ, and Nested CNC Stacked-Slices DXF."""

from __future__ import annotations

import io
from pathlib import Path

import ezdxf
import manifold3d as m3d
import numpy as np

from speaker_sim.cad.dfm import compute_printer_bed_layout, generate_cnc_slices
from speaker_sim.cad.kernel import _manifold_to_trimesh, evaluate_cad_solids
from speaker_sim.cad.models import CadDocument
from speaker_sim.models import SystemDesign


def export_cad_stl(
    doc: CadDocument,
    design: SystemDesign,
    segmented: bool = False,
    out_path: Path | None = None,
) -> bytes:
    """Export watertight manifold3d speaker solid as binary .STL (optionally split into print-bed blocks or clamshell halves)."""
    solids = evaluate_cad_solids(doc, design)
    target_solid = solids.outer_shell
    mfg = doc.manufacturing

    if segmented:
        ob = target_solid.bounding_box()
        x0, y0, z0, x1, y1, z1 = [float(v) for v in ob]
        cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
        ow, oh, od = x1 - x0, y1 - y0, z1 - z0
        span = max(ow, oh, od) * 2.5
        wall_t = float(solids.exact_metrics["wall_thickness_mm"])
        pin_r = float(mfg.alignment_pin_diameter_mm) / 2.0

        if mfg.process in ("split_clamshell", "mineral_cast", "cnc_5axis"):
            split_mode = "front_back" if mfg.process == "cnc_5axis" else mfg.clamshell_axis
            if split_mode == "front_back":
                split_z = z1 - max(wall_t * 1.5, 22.0)
                front_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx, cy, split_z + span / 2.0])
                rear_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx, cy, split_z - span / 2.0])
                part_a = target_solid - front_clip
                part_b = target_solid - rear_clip
                for px, py in [
                    (x0 + wall_t * 0.55, y0 + oh * 0.25),
                    (x1 - wall_t * 0.55, y0 + oh * 0.25),
                    (x0 + wall_t * 0.55, y1 - oh * 0.25),
                    (x1 - wall_t * 0.55, y1 - oh * 0.25),
                ]:
                    hole = m3d.Manifold.cylinder(16.0, pin_r + 0.15, pin_r + 0.15, 14, True).translate([px, py, split_z])
                    part_a = part_a - hole
                    part_b = part_b - hole
            else:
                right_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx + span / 2.0, cy, cz])
                left_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx - span / 2.0, cy, cz])
                part_a = target_solid - right_clip
                part_b = target_solid - left_clip
                for py, pz in [
                    (y1 - wall_t * 0.65, cz),
                    (y0 + wall_t * 0.65, cz),
                    (y1 - oh * 0.28, z0 + wall_t * 0.7),
                    (y0 + oh * 0.28, z0 + wall_t * 0.7),
                ]:
                    hole = (
                        m3d.Manifold.cylinder(16.0, pin_r + 0.15, pin_r + 0.15, 14, True)
                        .rotate([0.0, 90.0, 0.0])
                        .translate([cx, py, pz])
                    )
                    part_a = part_a - hole
                    part_b = part_b - hole
            target_solid = part_a + part_b.translate([ow + 35.0, 0.0, 0.0])

        elif mfg.process == "fdm_3d":
            layout = compute_printer_bed_layout(
                ow,
                oh,
                od,
                mfg.printer_bed_x_mm,
                mfg.printer_bed_y_mm,
                mfg.printer_bed_z_mm,
                technology=mfg.printer_technology,
            )
            nx = int(layout["nx"])
            ny = int(layout["ny"])
            nz = int(layout["nz"])
            xs = np.linspace(x0 - 1.0, x1 + 1.0, nx + 1)
            ys = np.linspace(y0 - 1.0, y1 + 1.0, ny + 1)
            zs = np.linspace(z0 - 1.0, z1 + 1.0, nz + 1)
            laid: list[m3d.Manifold] = []
            cursor_x = 0.0
            for ix in range(nx):
                for iy in range(ny):
                    for iz in range(nz):
                        box = m3d.Manifold.cube(
                            [float(xs[ix + 1] - xs[ix]), float(ys[iy + 1] - ys[iy]), float(zs[iz + 1] - zs[iz])],
                            center=True,
                        ).translate(
                            [
                                0.5 * float(xs[ix] + xs[ix + 1]),
                                0.5 * float(ys[iy] + ys[iy + 1]),
                                0.5 * float(zs[iz] + zs[iz + 1]),
                            ]
                        )
                        seg = target_solid ^ box
                        if not seg.is_empty() and seg.volume() > 50.0:
                            sb = seg.bounding_box()
                            sw = float(sb[3] - sb[0])
                            laid.append(seg.translate([cursor_x - float(sb[0]), -float(sb[1]), -float(sb[2])]))
                            cursor_x += sw + 24.0
            if laid:
                combined = laid[0]
                for part in laid[1:]:
                    combined = combined + part
                target_solid = combined

    tm = _manifold_to_trimesh(target_solid)
    stl_bytes = bytes(tm.export(file_type="stl"))
    if out_path is not None:
        out_path.write_bytes(stl_bytes)
    return stl_bytes


def export_cnc_nested_dxf(
    doc: CadDocument,
    design: SystemDesign,
    out_path: Path | None = None,
) -> bytes:
    """Export 2D nested CNC Stacked Slices onto stock sheets with dedicated CAM layers."""
    solids = evaluate_cad_solids(doc, design)
    cnc = generate_cnc_slices(solids, doc)
    nesting = cnc["nesting"]

    dxf = ezdxf.new("R2010")
    dxf.units = ezdxf.units.MM
    msp = dxf.modelspace()

    dxf.layers.add("SHEET_BOUNDARY", color=8)
    dxf.layers.add("OUTER_PROFILE", color=5)
    dxf.layers.add("INNER_POCKET", color=3)
    dxf.layers.add("DOWEL_HOLES", color=1)
    dxf.layers.add("SLICE_LABELS", color=7)

    sw = nesting["sheet_width_mm"]
    sh = nesting["sheet_height_mm"]
    dowel_r = doc.manufacturing.dowel_diameter_mm / 2.0

    for s_idx in range(nesting["sheets_required"]):
        ox = s_idx * (sw + 100.0)
        msp.add_lwpolyline(
            [(ox, 0), (ox + sw, 0), (ox + sw, sh), (ox, sh), (ox, 0)],
            dxfattribs={"layer": "SHEET_BOUNDARY"},
        )

    for sl in nesting["placed_slices"]:
        ox = sl["sheet"] * (sw + 100.0)
        outer = [(pt[0] + ox, pt[1]) for pt in sl["outer_xy"]]
        if len(outer) >= 3:
            msp.add_lwpolyline(outer, close=True, dxfattribs={"layer": "OUTER_PROFILE"})
        for hole in sl["holes_xy"]:
            hpts = [(pt[0] + ox, pt[1]) for pt in hole]
            if len(hpts) >= 3:
                msp.add_lwpolyline(hpts, close=True, dxfattribs={"layer": "INNER_POCKET"})
        for dw in sl["dowels_xy"]:
            msp.add_circle((dw[0] + ox, dw[1]), radius=dowel_r, dxfattribs={"layer": "DOWEL_HOLES"})
        cx, cy = sl["center_xy"]
        msp.add_text(
            f"S{sl['slice_index']}",
            dxfattribs={"layer": "SLICE_LABELS", "height": 14.0, "insert": (cx + ox, cy)},
        )

    stream = io.StringIO()
    dxf.write(stream)
    raw = stream.getvalue().encode("utf-8")
    if out_path is not None:
        out_path.write_bytes(raw)
    return raw

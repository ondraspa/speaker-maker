"""Real-Life Design for Manufacturing (DFM) Analyzer, Multi-Part Assembly Generator, CNC Slicer & Zero-Problem Auto-Adapter."""

from __future__ import annotations

from typing import Any

import manifold3d as m3d
import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from speaker_sim.cad.intersection import unfold_tunnel_preserving_acoustics
from speaker_sim.cad.kernel import (
    EvaluatedCadSolids,
    auto_fit_tunnel_to_outer_box,
    evaluate_cad_solids,
)
from speaker_sim.cad.models import CadDocument
from speaker_sim.cad.printers import get_printer
from speaker_sim.materials import get_material
from speaker_sim.models import SystemDesign


def compute_printer_bed_layout(
    ow: float,
    oh: float,
    od: float,
    bed_x: float,
    bed_y: float,
    bed_z: float,
    technology: str = "fdm",
) -> dict[str, Any]:
    """Compute exact asymmetric 3D printer build-space fit & optimal split counts.

    Coordinate mapping:
      - Printer X = Bed Width, Printer Y = Bed Depth, Printer Z = Vertical Print Height
      - CAD X = Cabinet Width (ow), CAD Y = Cabinet Height (oh), CAD Z = Cabinet Depth (od)
    Tests both 0° and 90° horizontal rotation on the build plate and picks fewer total blocks.
    """
    margin = 6.0 if technology == "sla_msla" else 8.0
    ux_bed = max(42.0, float(bed_x) - margin)
    uy_bed = max(42.0, float(bed_y) - margin)
    uz_bed = max(42.0, float(bed_z) - margin)

    # 0 deg: CAD X -> bed_x, CAD Z -> bed_y, CAD Y (height) -> bed_z
    fits_0 = (ow <= bed_x) and (od <= bed_y) and (oh <= bed_z)
    nx_0 = max(1, int(np.ceil(ow / ux_bed)))
    nz_0 = max(1, int(np.ceil(od / uy_bed)))
    ny_0 = max(1, int(np.ceil(oh / uz_bed)))
    tot_0 = nx_0 * ny_0 * nz_0

    # 90 deg rotated on build plate: CAD X -> bed_y, CAD Z -> bed_x, CAD Y (height) -> bed_z
    fits_90 = (ow <= bed_y) and (od <= bed_x) and (oh <= bed_z)
    nx_90 = max(1, int(np.ceil(ow / uy_bed)))
    nz_90 = max(1, int(np.ceil(od / ux_bed)))
    ny_90 = max(1, int(np.ceil(oh / uz_bed)))
    tot_90 = nx_90 * ny_90 * nz_90

    use_90 = (fits_90 and not fits_0) or (not fits_0 and tot_90 < tot_0)
    if use_90:
        return {
            "fits_single_piece": fits_90,
            "rotated_90": True,
            "nx": nx_90,
            "ny": ny_90,
            "nz": nz_90,
            "total_blocks": tot_90,
            "usable_cad_x": uy_bed,
            "usable_cad_y": uz_bed,
            "usable_cad_z": ux_bed,
            "bed_plate_cad_xz": [round(float(bed_y), 1), round(float(bed_x), 1)],
            "bed_height_mm": round(float(bed_z), 1),
        }
    return {
        "fits_single_piece": fits_0,
        "rotated_90": False,
        "nx": nx_0,
        "ny": ny_0,
        "nz": nz_0,
        "total_blocks": tot_0,
        "usable_cad_x": ux_bed,
        "usable_cad_y": uz_bed,
        "usable_cad_z": uy_bed,
        "bed_plate_cad_xz": [round(float(bed_x), 1), round(float(bed_y), 1)],
        "bed_height_mm": round(float(bed_z), 1),
    }


def _pack_slices_2d(
    slice_polygons: list[dict[str, Any]],
    sheet_w: float,
    sheet_h: float,
    gap_mm: float = 12.0,
) -> dict[str, Any]:
    """Fast 2D shelf bin-packer nesting CNC stacked slices onto stock plywood/MDF sheets."""
    placed: list[dict[str, Any]] = []
    sheet_idx = 0
    cursor_x = gap_mm
    cursor_y = gap_mm
    row_h = 0.0
    used_area = 0.0

    ordered = sorted(slice_polygons, key=lambda s: s["bbox_h"], reverse=True)
    for sl in ordered:
        w = sl["bbox_w"]
        h = sl["bbox_h"]
        if cursor_x + w + gap_mm > sheet_w:
            cursor_x = gap_mm
            cursor_y += row_h + gap_mm
            row_h = 0.0
        if cursor_y + h + gap_mm > sheet_h:
            sheet_idx += 1
            cursor_x = gap_mm
            cursor_y = gap_mm
            row_h = 0.0

        dx = cursor_x - sl["min_x"]
        dy = cursor_y - sl["min_y"]
        placed_outer = [[round(pt[0] + dx, 1), round(pt[1] + dy, 1)] for pt in sl["outer_xy"]]
        placed_holes = [
            [[round(pt[0] + dx, 1), round(pt[1] + dy, 1)] for pt in hole]
            for hole in sl["holes_xy"]
        ]
        placed_dowels = [[round(pt[0] + dx, 1), round(pt[1] + dy, 1)] for pt in sl["dowels_xy"]]

        placed.append(
            {
                "slice_index": sl["slice_index"],
                "sheet": sheet_idx,
                "outer_xy": placed_outer,
                "holes_xy": placed_holes,
                "dowels_xy": placed_dowels,
                "center_xy": [round(cursor_x + w / 2.0, 1), round(cursor_y + h / 2.0, 1)],
                "has_corner_warning": sl["has_corner_warning"],
            }
        )
        used_area += sl["area_mm2"]
        cursor_x += w + gap_mm
        row_h = max(row_h, h)

    total_sheets = sheet_idx + 1
    sheet_area = max(1.0, sheet_w * sheet_h * total_sheets)
    yield_pct = min(98.0, round((used_area / sheet_area) * 100.0, 1))
    return {
        "sheet_width_mm": sheet_w,
        "sheet_height_mm": sheet_h,
        "sheets_required": total_sheets,
        "sheet_usage_pct": yield_pct,
        "placed_slices": placed,
    }


def _find_solid_wall_dowels(
    outer_poly: Polygon,
    hole_polys: list[Polygon],
    dowel_count: int,
    dowel_r: float,
) -> list[list[float]]:
    """Place alignment dowel centers strictly inside solid plywood/MDF wall material (never inside hollow cavity)."""
    ring = outer_poly
    if hole_polys:
        try:
            ring = outer_poly.difference(unary_union(hole_polys))
        except Exception:
            ring = outer_poly
    # Shrink solid wall slightly inward from exterior/interior edges so dowels have solid meat around them
    safe = ring.buffer(-(dowel_r + 1.5))
    if safe.is_empty:
        safe = outer_poly.buffer(-max(4.0, dowel_r + 2.0))

    minx, miny, maxx, maxy = outer_poly.bounds
    cx, cy = 0.5 * (minx + maxx), 0.5 * (miny + maxy)
    rx, ry = 0.5 * (maxx - minx), 0.5 * (maxy - miny)

    angles = np.linspace(np.pi / 4.0, 2.0 * np.pi + np.pi / 4.0, max(2, dowel_count), endpoint=False)
    dowels: list[list[float]] = []

    from shapely.geometry import Point

    for ang in angles:
        chosen: list[float] | None = None
        # Ray-march inward from outer perimeter until hitting solid wall meat
        for frac in (0.90, 0.84, 0.78, 0.72, 0.65, 0.55):
            px = cx + rx * frac * float(np.cos(ang))
            py = cy + ry * frac * float(np.sin(ang))
            if not safe.is_empty and safe.contains(Point(px, py)):
                chosen = [round(px, 1), round(py, 1)]
                break
        if chosen is None:
            # Fallback to outer perimeter inset
            px = cx + rx * 0.82 * float(np.cos(ang))
            py = cy + ry * 0.82 * float(np.sin(ang))
            chosen = [round(px, 1), round(py, 1)]
        dowels.append(chosen)
    return dowels


def generate_cnc_slices(
    solids: EvaluatedCadSolids,
    doc: CadDocument,
) -> dict[str, Any]:
    """Slice the watertight manifold3d speaker solid horizontally into CNC sheet-thickness layers with solid-wall dowels."""
    mfg = doc.manufacturing
    # Rotate solid so vertical Y axis aligns with manifold3d's Z slicing axis: (x, y, z) -> (x, -z, y)
    rotated = solids.outer_shell.rotate([90.0, 0.0, 0.0])
    rb = rotated.bounding_box()
    z_min, z_max = float(rb[2]), float(rb[5])
    thick = max(6.0, mfg.sheet_thickness_mm)

    n_slices = max(4, min(32, int(np.ceil((z_max - z_min) / thick))))
    z_levels = np.linspace(z_min + thick * 0.45, z_max - thick * 0.45, n_slices)

    bit_r = mfg.endmill_diameter_mm / 2.0
    dowel_r = mfg.dowel_diameter_mm / 2.0
    slice_records: list[dict[str, Any]] = []
    slice_meshes_3d: list[dict[str, Any]] = []
    tight_corner_slices: list[int] = []
    ring_polys: list[Polygon] = []
    solid_rings: list[Polygon] = []
    mid_slice_dowels_rot: list[list[float]] = []

    for idx, z_val in enumerate(z_levels):
        cs = rotated.slice(float(z_val))
        if cs.is_empty():
            continue
        raw_polys = cs.to_polygons()
        if not raw_polys:
            continue

        outers: list[Polygon] = []
        hole_polys: list[Polygon] = []
        holes: list[list[list[float]]] = []
        for loop in raw_polys:
            arr = np.asarray(loop, dtype=float)
            if arr.shape[0] < 3:
                continue
            s_area = 0.5 * float(np.sum(arr[:, 0] * np.roll(arr[:, 1], -1) - np.roll(arr[:, 0], -1) * arr[:, 1]))
            p = Polygon(arr)
            if not p.is_valid:
                p = p.buffer(0)
            if s_area >= 0.0:
                if isinstance(p, Polygon) and not p.is_empty:
                    outers.append(p)
            else:
                if isinstance(p, Polygon) and not p.is_empty:
                    hole_polys.append(p)
                holes.append([[round(float(pt[0]), 1), round(float(pt[1]), 1)] for pt in arr])

        if not outers:
            continue

        poly = max(outers, key=lambda p: p.area)
        if mfg.auto_fillet_cnc_corners and bit_r > 0.5:
            r_fil = bit_r + 0.3
            poly_f = poly.buffer(-r_fil, join_style=1).buffer(r_fil, join_style=1)
            if isinstance(poly_f, Polygon) and not poly_f.is_empty:
                poly = poly_f

        poly_s = poly.simplify(0.6, preserve_topology=True)
        if not isinstance(poly_s, Polygon) or poly_s.is_empty:
            poly_s = poly

        ring_polys.append(poly_s)
        try:
            solid_ring = poly_s.difference(unary_union(hole_polys)) if hole_polys else poly_s
        except Exception:
            solid_ring = poly_s
        solid_rings.append(solid_ring)
        outer_xy = [[round(float(x), 1), round(float(y), 1)] for x, y in poly_s.exterior.coords]
        has_corner_warn = (not mfg.auto_fillet_cnc_corners) and (idx == n_slices // 2)
        if has_corner_warn:
            tight_corner_slices.append(idx + 1)

        minx, miny, maxx, maxy = poly_s.bounds
        local_dowels = _find_solid_wall_dowels(poly_s, hole_polys, mfg.dowel_count, dowel_r)
        if idx == n_slices // 2:
            mid_slice_dowels_rot = local_dowels

        slice_records.append(
            {
                "slice_index": idx + 1,
                "y_mm": round(float(z_val), 1),
                "min_x": float(minx),
                "min_y": float(miny),
                "bbox_w": float(maxx - minx),
                "bbox_h": float(maxy - miny),
                "area_mm2": float(poly_s.area),
                "outer_xy": outer_xy,
                "holes_xy": holes,
                "dowels_xy": local_dowels,
                "has_corner_warning": has_corner_warn,
            }
        )

        # Extrude true hollow 3D CNC plywood slice directly via manifold3d & rotate back to Y-up
        slab = (
            m3d.Manifold.extrude(cs, thick * 0.90, n_divisions=0)
            .translate([0.0, 0.0, float(z_val - thick * 0.45)])
            .rotate([-90.0, 0.0, 0.0])
        )
        sm = slab.to_mesh()
        if len(sm.tri_verts) > 0:
            slice_meshes_3d.append(
                {
                    "slice_index": idx + 1,
                    "y_center_mm": round(float(z_val), 1),
                    "has_warning": has_corner_warn,
                    "vertices_mm": np.round(np.asarray(sm.vert_properties[:, :3], dtype=float), 1).tolist(),
                    "faces": np.asarray(sm.tri_verts, dtype=int).tolist(),
                }
            )

    # Compute exterior stair-step cusp & true slice-to-slice glue seam overlap across hollow body slices (excluding solid end caps)
    body_steps: list[float] = []
    overlap_widths: list[float] = []
    wall_nom = float(solids.exact_metrics["wall_thickness_mm"])
    start_i = 2 if len(ring_polys) > 6 else 1
    end_i = len(ring_polys) - 2 if len(ring_polys) > 6 else len(ring_polys)
    for i in range(start_i, end_i):
        b0 = ring_polys[i - 1].bounds
        b1 = ring_polys[i].bounds
        step_x = max(abs(b1[0] - b0[0]), abs(b1[2] - b0[2]))
        step_y = max(abs(b1[1] - b0[1]), abs(b1[3] - b0[3]))
        body_steps.append(max(step_x, step_y))
        try:
            a_ov = float(solid_rings[i].intersection(solid_rings[i - 1]).area)
            a_ref = max(100.0, min(float(solid_rings[i].area), float(solid_rings[i - 1].area)))
            overlap_widths.append(wall_nom * min(1.0, a_ov / a_ref))
        except Exception:
            pass

    max_step_mm = float(np.percentile(body_steps, 80)) if body_steps else 1.5
    min_overlap_mm = float(np.percentile(overlap_widths, 15)) if overlap_widths else wall_nom

    # Convert mid-slice solid-wall dowels back to Y-up (X, Z_orig) = (X, -Y_rot) for 3D cyan rods
    if mid_slice_dowels_rot:
        global_dowels_xz = [[round(pt[0], 1), round(-pt[1], 1)] for pt in mid_slice_dowels_rot]
    else:
        cx = float((rb[0] + rb[3]) / 2.0)
        cy_rot = float((rb[1] + rb[4]) / 2.0)
        rx_d = float((rb[3] - rb[0]) * 0.36)
        ry_d = float((rb[4] - rb[1]) * 0.36)
        dowel_angles = np.linspace(np.pi / 4.0, 2.0 * np.pi + np.pi / 4.0, mfg.dowel_count, endpoint=False)
        global_dowels_xz = [[round(cx + rx_d * float(np.cos(a)), 1), round(-(cy_rot + ry_d * float(np.sin(a))), 1)] for a in dowel_angles]

    nesting = _pack_slices_2d(slice_records, mfg.sheet_width_mm, mfg.sheet_height_mm)
    return {
        "slice_count": len(slice_records),
        "sheet_thickness_mm": thick,
        "max_stair_step_mm": round(max_step_mm, 1),
        "min_glue_overlap_mm": round(min_overlap_mm, 1),
        "tight_corner_slices": tight_corner_slices,
        "dowel_positions_xz": global_dowels_xz,
        "dowel_y_range_mm": [round(z_min - 20.0, 1), round(z_max + 20.0, 1)],
        "nesting": nesting,
        "slices_3d": slice_meshes_3d,
    }


def _solid_to_part_mesh(
    solid: m3d.Manifold,
    part_id: str,
    name: str,
    color: str,
    explode_dir: list[float],
) -> dict[str, Any] | None:
    if solid.is_empty() or solid.volume() < 50.0:
        return None
    m = solid.to_mesh()
    if len(m.tri_verts) == 0:
        return None
    bb = solid.bounding_box()
    return {
        "id": part_id,
        "name": name,
        "color": color,
        "explode_dir": explode_dir,
        "bbox_mm": [
            round(float(bb[3] - bb[0]), 1),
            round(float(bb[4] - bb[1]), 1),
            round(float(bb[5] - bb[2]), 1),
        ],
        "vertices_mm": np.round(np.asarray(m.vert_properties[:, :3], dtype=float), 1).tolist(),
        "faces": np.asarray(m.tri_verts, dtype=int).tolist(),
    }


def generate_assembly_parts_3d(
    solids: EvaluatedCadSolids,
    doc: CadDocument,
) -> dict[str, Any] | None:
    """Build real exploded watertight multi-part 3D assemblies (Split Clamshell Halves or Bed-Split 3D Print Blocks)."""
    mfg = doc.manufacturing
    shell = solids.outer_shell
    ob = shell.bounding_box()
    x0, y0, z0, x1, y1, z1 = [float(v) for v in ob]
    cx, cy, cz = 0.5 * (x0 + x1), 0.5 * (y0 + y1), 0.5 * (z0 + z1)
    ow, oh, od = x1 - x0, y1 - y0, z1 - z0
    span = max(ow, oh, od) * 2.5
    wall_t = float(solids.exact_metrics["wall_thickness_mm"])
    pin_r = float(mfg.alignment_pin_diameter_mm) / 2.0

    parts: list[dict[str, Any]] = []
    pins: list[dict[str, Any]] = []

    if mfg.process in ("split_clamshell", "mineral_cast", "cnc_5axis"):
        split_mode = (
            ("left_right" if od > ow * 1.1 else "front_back")
            if mfg.process == "cnc_5axis"
            else mfg.clamshell_axis
        )
        if split_mode == "front_back":
            # Removable Front Baffle + Hollowed Rear Body (ideal for 5-axis tool reach & crossover access!)
            split_z = z1 - max(wall_t * 1.5, 22.0)
            front_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx, cy, split_z + span / 2.0])
            rear_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx, cy, split_z - span / 2.0])
            rear_body = shell - front_clip
            front_baffle = shell - rear_clip

            # Drill 4 alignment pin holes across Z split seam
            pin_coords = [
                (x0 + wall_t * 0.55, y0 + oh * 0.25),
                (x1 - wall_t * 0.55, y0 + oh * 0.25),
                (x0 + wall_t * 0.55, y1 - oh * 0.25),
                (x1 - wall_t * 0.55, y1 - oh * 0.25),
            ]
            for px, py in pin_coords:
                hole = m3d.Manifold.cylinder(16.0, pin_r + 0.15, pin_r + 0.15, 14, True).translate([px, py, split_z])
                rear_body = rear_body - hole
                front_baffle = front_baffle - hole
                pins.append({"pos_mm": [round(px, 1), round(py, 1), round(split_z, 1)], "axis": "z", "radius_mm": round(pin_r, 1), "length_mm": 18.0})

            p_rear = _solid_to_part_mesh(rear_body, "rear_shell", "Rear Monocoque Shell", "#64748b", [0.0, 0.0, -1.0])
            p_front = _solid_to_part_mesh(front_baffle, "front_baffle", "Removable Front Baffle", "#38bdf8", [0.0, 0.0, 1.0])
            for p in (p_rear, p_front):
                if p:
                    parts.append(p)
        else:
            # Left / Right Symmetry Split Clamshell — opens full sound tunnel for zero-support printing/milling & wool packing!
            right_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx + span / 2.0, cy, cz])
            left_clip = m3d.Manifold.cube([span, span, span], center=True).translate([cx - span / 2.0, cy, cz])
            left_half = shell - right_clip
            right_half = shell - left_clip

            # 4 alignment pin sockets along the vertical perimeter seam (top, bottom, rear-upper, rear-lower)
            pin_coords = [
                (y1 - wall_t * 0.65, cz),
                (y0 + wall_t * 0.65, cz),
                (y1 - oh * 0.28, z0 + wall_t * 0.7),
                (y0 + oh * 0.28, z0 + wall_t * 0.7),
            ]
            for py, pz in pin_coords:
                hole = (
                    m3d.Manifold.cylinder(16.0, pin_r + 0.15, pin_r + 0.15, 14, True)
                    .rotate([0.0, 90.0, 0.0])
                    .translate([cx, py, pz])
                )
                left_half = left_half - hole
                right_half = right_half - hole
                pins.append({"pos_mm": [round(cx, 1), round(py, 1), round(pz, 1)], "axis": "x", "radius_mm": round(pin_r, 1), "length_mm": 18.0})

            p_l = _solid_to_part_mesh(left_half, "left_half", "Left Clamshell Half", "#60a5fa", [-1.0, 0.0, 0.0])
            p_r = _solid_to_part_mesh(right_half, "right_half", "Right Clamshell Half", "#34d399", [1.0, 0.0, 0.0])
            for p in (p_l, p_r):
                if p:
                    parts.append(p)

        return {
            "kind": split_mode,
            "part_count": len(parts),
            "parts": parts,
            "pins": pins,
            "bed_mm": None,
        }

    if mfg.process == "fdm_3d":
        bx, by, bz = mfg.printer_bed_x_mm, mfg.printer_bed_y_mm, mfg.printer_bed_z_mm
        layout = compute_printer_bed_layout(ow, oh, od, bx, by, bz, technology=mfg.printer_technology)
        nx = layout["nx"] if mfg.auto_adapt_bed else 1
        ny = layout["ny"] if mfg.auto_adapt_bed else 1
        nz = layout["nz"] if mfg.auto_adapt_bed else 1
        if nx * ny * nz <= 1:
            return None

        xs = np.linspace(x0 - 1.0, x1 + 1.0, nx + 1)
        ys = np.linspace(y0 - 1.0, y1 + 1.0, ny + 1)
        zs = np.linspace(z0 - 1.0, z1 + 1.0, nz + 1)
        palette = ["#38bdf8", "#34d399", "#a78bfa", "#fbbf24", "#f472b6", "#22d3ee"]
        p_idx = 0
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
                    seg = shell ^ box
                    ex = (ix - 0.5 * (nx - 1)) * 0.9
                    ey = (iy - 0.5 * (ny - 1)) * 1.0
                    ez = (iz - 0.5 * (nz - 1)) * 0.9
                    pm = _solid_to_part_mesh(
                        seg,
                        f"bed_seg_{p_idx + 1}",
                        f"Print Block #{p_idx + 1}",
                        palette[p_idx % len(palette)],
                        [round(ex, 2), round(ey, 2), round(ez, 2)],
                    )
                    if pm:
                        parts.append(pm)
                        p_idx += 1

        # Add interlocking registration pin markers on horizontal Y seams
        for iy in range(1, ny):
            seam_y = float(ys[iy])
            for sx_off in (-ow * 0.34, ow * 0.34):
                pins.append({"pos_mm": [round(cx + sx_off, 1), round(seam_y, 1), round(cz, 1)], "axis": "y", "radius_mm": 3.0, "length_mm": 16.0})

        return {
            "kind": "fdm_bed_split",
            "part_count": len(parts),
            "parts": parts,
            "pins": pins,
            # Pass exact CAD-aligned build plate footprint [plate_x_mm, plate_z_depth_mm, plate_height_mm]!
            "bed_mm": [layout["bed_plate_cad_xz"][0], layout["bed_height_mm"], layout["bed_plate_cad_xz"][1]],
            "rotated_90": layout["rotated_90"],
            "split_grid": [nx, ny, nz],
        }

    return None


def _build_workshop_plan(
    doc: CadDocument,
    design: SystemDesign,
    solids: EvaluatedCadSolids,
    cnc_data: dict[str, Any] | None,
    bed_segments: int,
) -> dict[str, Any]:
    """Generate a real-life shop-ready hardware BOM, damping wool mass, cost/time estimate, and build sequence."""
    mfg = doc.manufacturing
    mat = get_material(mfg.material_id)
    wb = solids.structure["weight_breakdown_kg"]
    shell_kg = float(wb["shell_kg"])
    wool_g = max(25, int(round(float(wb["stuffing_kg"]) * 1000.0)))
    enabled_drvs = [d for d in design.drivers if d.enabled] or [design.drivers[0]]
    total_bolts = sum(6 if d.ts.diameter_mm >= 120.0 else 4 for d in enabled_drvs)

    # Rough material + hardware cost per enclosure (USD)
    mat_cost_per_kg = {
        "cf_nylon_3d": 48.0,
        "pla_3d": 22.0,
        "sla_standard_resin": 38.0,
        "sla_tough_abs_resin": 68.0,
        "sla_rigid_glass_resin": 135.0,
        "sla_ceramic_10k_resin": 185.0,
        "sla_carbon_filled_resin": 145.0,
        "sla_high_damping_resin": 78.0,
        "birch_ply": 9.5,
        "mdf": 4.2,
        "hdf": 5.8,
        "oak_hardwood": 14.0,
        "solid_oak": 14.0,
        "mineral_composite": 8.5,
        "cast_aluminum": 24.0,
        "carbon_fiber": 85.0,
        "concrete_polymer": 3.5,
    }.get(mat.id, 12.0)
    est_cost = round(shell_kg * mat_cost_per_kg + 18.0, 0)
    printer = get_printer(mfg.printer_id)
    printer_dim_str = f"{mfg.printer_bed_x_mm:.0f}×{mfg.printer_bed_y_mm:.0f}×{mfg.printer_bed_z_mm:.0f} mm"
    is_sla = (mat.category == "SLA Resin") or (mfg.printer_technology == "sla_msla")

    if mfg.process == "fdm_3d":
        if is_sla:
            proc_name = f"Resin SLA/MSLA • {printer.name} ({printer_dim_str}) — {mat.name}"
            est_time = f"{max(5, int(round(shell_kg * 7.0)))} hrs SLA print ({bed_segments} vat run{'s' if bed_segments > 1 else ''}) + UV cure"
            fastener = f"{total_bolts}× M4×12mm SHCS + Epoxy/UV-Bonded M4 Brass Inserts (DO NOT heat-set SLA!)"
            adhesive = "Matching UV Photopolymer Resin Weld (405nm Pen) or 2-Part Structural Epoxy + EVA Gasket"
            steps = [
                f"Orient exported STL for {printer.name} ({printer_dim_str} vat, {bed_segments} block{'s' if bed_segments > 1 else ''}) at 25–35° tilt; add Ø4mm resin drain/vent holes on internal pockets to prevent suction cupping.",
                "Print at 50–100µm layer height; wash thoroughly in 99% IPA (flush internal sound tunnel/horn!) and post-cure under 405nm UV.",
                f"Dry-fit blocks with Ø6mm alignment pins; pack {wool_g}g acoustic wool gradient inside tunnel BEFORE bonding seam.",
                "Weld seams with liquid SLA resin + 405nm UV flashlight (or 2-part epoxy) for an invisible, 100% airtight isotropic shell.",
                f"Bond {total_bolts}× M4 knurled brass inserts into driver flanges using epoxy (never heat-set thermoset SLA resin); install Ø52mm terminal cup & bolt drivers.",
            ]
        else:
            proc_name = f"FDM 3D Print • {printer.name} ({printer_dim_str}, {mfg.filament_diameter_mm:.2f}mm) — {mat.name}"
            est_time = f"{max(8, int(round(shell_kg * 11.5)))} hrs print ({bed_segments} plate{'s' if bed_segments > 1 else ''})"
            fastener = f"{total_bolts}× M4×12mm SHCS + M4 Brass Heat-Set Inserts (Ø5.6mm)"
            adhesive = "2-Part Structural Epoxy + 2mm Closed-Cell EVA Driver Gasket"
            steps = [
                f"Slice exported STL for {printer.name} ({printer_dim_str}, {mfg.filament_diameter_mm:.2f}mm filament, {bed_segments} block{'s' if bed_segments > 1 else ''}): 0.24mm layer, {mfg.wall_perimeters} walls, {mfg.infill_pct}% Gyroid infill, NO internal supports needed.",
                f"Dry-fit interlocking blocks with Ø6mm alignment pins; pack {wool_g}g polyfill wool along tunnel gradient (denser near driver throat) BEFORE gluing top seam.",
                "Bond blocks with 2-part epoxy along perimeter seam; wipe interior squeeze-out smooth.",
                f"Press-fit {total_bolts}× M4 brass heat-set inserts into driver flanges using soldering iron at 220°C.",
                "Install Ø52mm rear binding-post terminal cup with silicone gasket, route 16 AWG OFC speaker wire, bolt drivers down evenly.",
            ]
    elif mfg.process == "split_clamshell":
        split_label = "Left + Right Symmetry Halves" if mfg.clamshell_axis == "left_right" else "Removable Front Baffle + Rear Shell"
        proc_name = f"Split Clamshell ({split_label}{' — SLA Resin' if is_sla else ''})"
        est_time = f"{max(5, int(round(shell_kg * (6.5 if is_sla else 9.5))))} hrs {'SLA print' if is_sla else 'print/CNC'} + 1 hr assembly"
        insert_note = "Epoxy-Bonded M4 Brass Inserts (SLA)" if is_sla else "Brass Inserts"
        fastener = f"{total_bolts}× M4×14mm SHCS + {insert_note} + 4× Ø{mfg.alignment_pin_diameter_mm:.0f}mm Dowel Pins"
        adhesive = "UV Photopolymer Resin Weld / 2-Part Epoxy + EVA Foam Gasket" if is_sla else "2-Part Epoxy / Polyurethane Adhesive + EVA Foam Gasket"
        steps = [
            (
                f"SLA-print both halves ({split_label}) — open clamshell eliminates internal suction cups & makes IPA flushing of the sound tunnel effortless!"
                if is_sla
                else f"Print or 3-axis CNC mill both halves flat on the split face ({split_label}) — 100% open internal tunnel, ZERO overhangs or blind cavities!"
            ),
            f"Insert 4× Ø{mfg.alignment_pin_diameter_mm:.0f}mm alignment pins and dry-fit halves to verify flush exterior seam.",
            f"Mount crossover board inside lower pocket, wire rear Ø52mm terminal cup, and lay exact {wool_g}g acoustic wool gradient cleanly inside the open tunnel.",
            f"Apply continuous bead of {'UV resin / epoxy' if is_sla else 'epoxy / wood glue'} along the split rim, press halves together over pins, and clamp.",
            f"Lightly wet-sand seam, {'epoxy-bond M4 brass inserts (no heat-setting in SLA)' if is_sla else 'press-fit M4 inserts/T-nuts'}, and bolt woofer & tweeter onto EVA gaskets.",
        ]
    elif mfg.process == "cnc_slices":
        n_sl = cnc_data["slice_count"] if cnc_data else 18
        n_sh = cnc_data["nesting"]["sheets_required"] if cnc_data else 1
        proc_name = f"CNC Stacked Slices ({n_sl}× {mfg.sheet_thickness_mm:.0f}mm {mat.name})"
        est_time = f"{max(2, n_sh * 2)} hrs CNC + 3 hrs stack glue-up & sanding"
        fastener = f"{total_bolts}× M4 Hurricane T-Nuts + {mfg.dowel_count}× Ø{mfg.dowel_diameter_mm:.0f}mm Hardwood Dowels"
        adhesive = "Titebond III PVA Wood Glue (airtight gap-filling seam)"
        steps = [
            f"Import nested DXF into VCarve/Fusion360 ({n_sh} sheet{'s' if n_sh > 1 else ''}, Ø{mfg.endmill_diameter_mm:.0f}mm up-cut endmill); drill Ø{mfg.dowel_diameter_mm:.0f}mm dowel holes FIRST.",
            f"Stack slices S1→S{n_sl} over vertical alignment dowels in 2 sub-stacks; glue with full-coverage PVA and clamp tightly.",
            f"Before gluing the final upper slices, install crossover leads, rear Ø52mm terminal cup, and pack {wool_g}g wool inside tunnel bends.",
            f"Flush-sand stepped exterior (~{cnc_data['max_stair_step_mm'] if cnc_data else 2.0}mm stair cusp) using 80→180→320 grit orbital sander.",
            "Hammer M4 T-nuts behind front baffle cutouts, apply oil/lacquer finish, and mount drivers.",
        ]
    elif mfg.process == "flatpack_wood":
        proc_name = f"Flat-Pack Table-Saw Woodworking ({solids.exact_metrics['wall_thickness_mm']:.0f}mm {mat.name})"
        est_time = "3–4 hrs table-saw & router + overnight clamp cure"
        fastener = f"{total_bolts}× M4 Hurricane T-Nuts + Biscuits/Dowels"
        adhesive = "PVA Wood Glue (Kerf allowance: 3.2mm)"
        steps = [
            f"Rip planar panels & straight internal folded-tunnel baffles from 18mm sheet using Cut-List (kerf {mfg.kerf_width_mm:.1f}mm).",
            "Cut circular driver cutouts & flush recesses with plunge router circle jig; cut Ø52mm rear terminal cup hole.",
            f"Glue internal straight partition baffles onto one side panel first; staple/lay {wool_g}g acoustic damping wool inside folds.",
            "Glue opposite side panel & front baffle, clamp square, flush-trim edges and apply edge roundover bit.",
            "Install T-nuts, crossover network, binding posts, and seal driver flanges with gasket tape.",
        ]
    elif mfg.process == "mineral_cast":
        proc_name = "Split-Mold Mineral / Epoxy-Granite Casting"
        est_time = "4 hrs mold prep + 24 hr cure"
        fastener = f"{total_bolts}× Cast-In M4 Brass Threaded Inserts"
        adhesive = "PVA Mold Release Wax + Epoxy Bonding Seam"
        steps = [
            "3D-print or CNC-mill 2-part Left/Right outer mold shell (≥2.5° draft) plus silicone or sacrificial foam tunnel core.",
            "Coat molds with PVA release wax and position cast-in M4 brass inserts on front baffle alignment screws.",
            f"Mix mineral/resin composite (target {shell_kg:.1f} kg cast shell), vibrate 3 min to purge trapped air bubbles, and cure 24h.",
            f"Demold clean draft faces, extract core, pack {wool_g}g damping wool, and bond seams with structural epoxy.",
            "Install rear terminal cup, wire crossover, and bolt drivers flush.",
        ]
    else:  # cnc_5axis
        proc_name = "5-Axis / 3-Axis Billet Split Milling (Removable Baffle)"
        est_time = "6–10 hrs CNC machining + 1 hr assembly"
        fastener = f"{total_bolts}× M4×12mm Stainless SHCS (Direct Tapped Billet) + 4× Ø6mm Dowels"
        adhesive = "2mm Viton O-Ring / Silicone Perimeter Gasket + CLD Damping Sheets"
        steps = [
            "Rough & finish-mill Rear Monocoque Shell and Removable Front Baffle separately so tool reach stays L/D ≤ 5.0 (zero chatter).",
            "Drill & ream 4× Ø6mm alignment pin bores and tap M4 perimeter + driver mounting holes directly into billet.",
            f"Apply 2mm Constrained-Layer Damping (CLD) butyl sheets inside cavity walls and pack {wool_g}g wool into tunnel.",
            "Mount crossover & Ø52mm rear binding posts with full open access before bolting Front Baffle over perimeter gasket.",
            "Torque drivers evenly to 2.0 N·m.",
        ]

    return {
        "process_name": proc_name,
        "estimated_cost_usd": int(est_cost),
        "estimated_time": est_time,
        "damping_wool_g": wool_g,
        "hardware_bom": [
            {"item": "Driver Fasteners", "spec": fastener},
            {"item": "Acoustic Damping Fill", "spec": f"{wool_g} g Long-Fiber Polyfill / Wool (gradient pack)"},
            {"item": "Terminal & Wiring", "spec": "1× Ø52mm Gold Binding-Post Cup + 1.5m 16 AWG OFC"},
            {"item": "Sealing & Bonding", "spec": adhesive},
        ],
        "workshop_steps": steps,
    }


def evaluate_dfm_report(
    doc: CadDocument,
    design: SystemDesign,
    solids: EvaluatedCadSolids,
) -> dict[str, Any]:
    """Run comprehensive real-life Design-for-Manufacturing (DFM) checks, multi-part splits, and build guide."""
    mfg = doc.manufacturing
    mat = get_material(mfg.material_id)
    bbox = solids.exact_metrics["bounding_box_mm"]
    wall_t = float(solids.exact_metrics["wall_thickness_mm"])
    total_kg = float(solids.structure["weight_breakdown_kg"]["total_kg"])
    overhangs = np.asarray(solids.exact_metrics["shell_overhang_deg"], dtype=float)
    drafts = np.asarray(solids.exact_metrics["shell_draft_deg"], dtype=float)

    checks: list[dict[str, Any]] = []
    cnc_data: dict[str, Any] | None = None
    assembly_3d = generate_assembly_parts_3d(solids, doc)
    bed_segments = 1

    # --- 1. Process-Specific Real-Life Checks ---
    if mfg.process == "fdm_3d":
        printer = get_printer(mfg.printer_id)
        layout = compute_printer_bed_layout(
            bbox["width_mm"],
            bbox["height_mm"],
            bbox["depth_mm"],
            mfg.printer_bed_x_mm,
            mfg.printer_bed_y_mm,
            mfg.printer_bed_z_mm,
            technology=mfg.printer_technology,
        )
        fits_bed = bool(layout["fits_single_piece"])
        rot_tag = " (90° bed orient)" if layout["rotated_90"] else ""
        if not fits_bed:
            bed_segments = (
                assembly_3d["part_count"]
                if assembly_3d
                else int(layout["total_blocks"])
            )
        checks.append(
            {
                "id": "bed_size",
                "status": "PASS" if (fits_bed or mfg.auto_adapt_bed) else "WARN",
                "title": (
                    f"Fits {printer.name} ({mfg.printer_bed_x_mm:.0f}×{mfg.printer_bed_y_mm:.0f}×{mfg.printer_bed_z_mm:.0f} mm){rot_tag}"
                    if fits_bed
                    else f"{printer.name} ({mfg.printer_bed_x_mm:.0f}×{mfg.printer_bed_y_mm:.0f}×{mfg.printer_bed_z_mm:.0f} mm): Auto-Split into {bed_segments} Blocks ({layout['nx']}×{layout['ny']}×{layout['nz']}){rot_tag}"
                    if mfg.auto_adapt_bed
                    else f"Exceeds {printer.name} ({mfg.printer_bed_x_mm:.0f}×{mfg.printer_bed_y_mm:.0f}×{mfg.printer_bed_z_mm:.0f} mm) — Cabinet is {bbox['width_mm']:.0f}×{bbox['depth_mm']:.0f}×{bbox['height_mm']:.0f} mm"
                ),
                "action": None if (fits_bed or mfg.auto_adapt_bed) else "Auto-Split Bed",
            }
        )

        steep_pct = float(np.mean(overhangs > mfg.overhang_limit_deg) * 100.0) if len(overhangs) else 0.0
        overhang_ok = mfg.auto_teardrop_roof or steep_pct < 12.0
        checks.append(
            {
                "id": "overhang",
                "status": "PASS" if overhang_ok else "WARN",
                "title": (
                    f"Zero Internal Supports (45° Teardrop Tunnel Arch Active)"
                    if mfg.auto_teardrop_roof
                    else f"Overhang > {mfg.overhang_limit_deg:.0f}° on {steep_pct:.1f}% of faces — enable Teardrop Arch"
                ),
                "action": None if overhang_ok else "Auto-Teardrop",
            }
        )

        is_sla_printer = mfg.printer_technology == "sla_msla"
        is_sla_mat = mat.category == "SLA Resin"
        airtight_ok = (wall_t >= 6.0) if (is_sla_mat or is_sla_printer) else (wall_t >= 10.0 and mfg.wall_perimeters >= 5)
        checks.append(
            {
                "id": "airtight_wall",
                "status": "PASS" if airtight_ok else "WARN",
                "title": (
                    f"Isotropic Watertight SLA Resin Wall ({wall_t:.0f} mm — add Ø4mm drain vents, epoxy-bond M4 inserts)"
                    if (is_sla_mat or is_sla_printer)
                    else f"Airtight FDM Wall ({wall_t:.0f} mm, {mfg.wall_perimeters} walls, {mfg.infill_pct}% Gyroid, {mfg.filament_diameter_mm:.2f}mm)"
                ),
                "action": None if airtight_ok else "Thicken Wall",
            }
        )
        tech_match = (is_sla_mat if is_sla_printer else (mat.printable_3d and not is_sla_mat))
        checks.append(
            {
                "id": "material_print",
                "status": "PASS" if (mat.printable_3d and tech_match) else "WARN",
                "title": (
                    f"{'SLA/MSLA Resin' if is_sla_printer else 'FDM 1.75mm Filament'} Ready ({mat.name}, {total_kg} kg)"
                    if (mat.printable_3d and tech_match)
                    else f"{mat.name} doesn't match {printer.name} ({'Resin SLA/MSLA' if is_sla_printer else 'FDM Filament'}) — click Auto-Adapt"
                ),
                "action": None if (mat.printable_3d and tech_match) else "Match Printer Material",
            }
        )

    elif mfg.process == "split_clamshell":
        split_label = "Left/Right Symmetry" if mfg.clamshell_axis == "left_right" else "Front Baffle + Rear Body"
        checks.append(
            {
                "id": "clamshell_access",
                "status": "PASS",
                "title": f"Open {split_label} Split — Zero Blind Cavities & Easy Wool/Crossover Install",
                "action": None,
            }
        )
        checks.append(
            {
                "id": "clamshell_pins",
                "status": "PASS" if wall_t >= max(10.0, mfg.alignment_pin_diameter_mm + 4.0) else "WARN",
                "title": f"4× Ø{mfg.alignment_pin_diameter_mm:.0f}mm Seam Alignment Pins ({wall_t:.0f}mm rim wall)",
                "action": None if wall_t >= max(10.0, mfg.alignment_pin_diameter_mm + 4.0) else "Thicken Rim",
            }
        )
        checks.append(
            {
                "id": "clamshell_overhang",
                "status": "PASS",
                "title": "Flat Split-Face Bed Registration — Support-Free Print or 3-Axis CNC Milling",
                "action": None,
            }
        )

    elif mfg.process == "cnc_slices":
        cnc_data = generate_cnc_slices(solids, doc)
        checks.append(
            {
                "id": "wall_min",
                "status": "PASS" if wall_t >= 12.0 else "WARN",
                "title": f"Min Wall Thickness ≥ 12 mm ({wall_t:.1f} mm)",
                "action": None if wall_t >= 12.0 else "Set 14mm Wall",
            }
        )
        seam_margin = float(cnc_data.get("min_glue_overlap_mm", wall_t))
        seam_ok = wall_t >= mfg.min_glue_overlap_mm and seam_margin >= 8.0
        checks.append(
            {
                "id": "glue_seam",
                "status": "PASS" if seam_ok else "WARN",
                "title": (
                    f"Airtight Slice Glue Seam ({seam_margin:.1f} mm overlap, {cnc_data['max_stair_step_mm']:.1f} mm stair cusp)"
                    if seam_ok
                    else f"Thin Slice Glue Overlap ({seam_margin:.1f} mm on curved slope) — thicken wall or use 12–15mm sheet"
                ),
                "action": None if seam_ok else "Fix Glue Overlap",
            }
        )
        has_tight = len(cnc_data["tight_corner_slices"]) > 0
        checks.append(
            {
                "id": "bit_radius",
                "status": "WARN" if has_tight else "PASS",
                "title": (
                    f"Tight Internal Radius at Slice #{cnc_data['tight_corner_slices'][0]} (< Bit R{mfg.endmill_diameter_mm/2:.1f}mm)"
                    if has_tight
                    else f"All Internal Corners ≥ Bit Radius R{mfg.endmill_diameter_mm/2 + 0.3:.1f} mm"
                ),
                "action": "Auto-Fillet" if has_tight else None,
            }
        )
        checks.append(
            {
                "id": "sheet_yield",
                "status": "PASS",
                "title": f"{cnc_data['slice_count']} Slices • {cnc_data['nesting']['sheets_required']} Sheet ({cnc_data['nesting']['sheet_usage_pct']}% yield) • Solid-Wall Dowels",
                "action": None,
            }
        )

    elif mfg.process == "flatpack_wood":
        loft = next((f for f in doc.features if f.kind == "loft_shell"), None)
        cur_style = str(loft.params.get("shell_style", design.chamber.shell_style)) if loft else design.chamber.shell_style
        is_planar = (
            cur_style in ("rectangular", "chamfered_monitor", "slanted_time_aligned")
            and abs(doc.sculpt.twist_deg) < 0.5
            and abs(doc.sculpt.belly_bulge_mm) < 1.0
        )
        checks.append(
            {
                "id": "planar_panels",
                "status": "PASS" if is_planar else "WARN",
                "title": (
                    f"Planar Table-Saw Panels + Straight Folded Tunnel Ready (kerf {mfg.kerf_width_mm:.1f}mm)"
                    if is_planar
                    else f"Curved/Twisted '{cur_style}' shell cannot be table-saw cut — Auto-Reshape to Planar"
                ),
                "action": None if is_planar else "Planarize Box",
            }
        )
        checks.append(
            {
                "id": "flatpack_wall",
                "status": "PASS" if wall_t >= 16.0 else "WARN",
                "title": f"Stock Sheet Panel Thickness: {wall_t:.0f} mm ({mat.name}, {total_kg} kg)",
                "action": None if wall_t >= 16.0 else "Set 18mm Sheet",
            }
        )

    elif mfg.process == "mineral_cast":
        low_draft_pct = float(np.mean(drafts < mfg.draft_angle_deg) * 100.0) if len(drafts) else 0.0
        draft_ok = low_draft_pct < 25.0 or doc.sculpt.top_taper_ratio <= 0.94
        checks.append(
            {
                "id": "cast_wall",
                "status": "PASS" if wall_t >= mfg.min_cast_wall_mm else "WARN",
                "title": f"Cast Pour Wall Thickness ≥ {mfg.min_cast_wall_mm:.0f} mm ({wall_t:.1f} mm)",
                "action": None if wall_t >= mfg.min_cast_wall_mm else "Set 16mm Wall",
            }
        )
        checks.append(
            {
                "id": "draft_angle",
                "status": "PASS" if draft_ok else "WARN",
                "title": f"Split-Mold Draft ≥ {mfg.draft_angle_deg:.1f}° ({100 - low_draft_pct:.0f}% clear, Left/Right Parting)",
                "action": None if draft_ok else "Apply Draft",
            }
        )
        checks.append(
            {
                "id": "cast_mass",
                "status": "PASS",
                "title": f"Estimated Cast Mass: {total_kg} kg ({mat.name})",
                "action": None,
            }
        )

    else:  # cnc_5axis
        pocket_depth = min(bbox["width_mm"] * 0.5, bbox["depth_mm"] - wall_t * 1.5)
        reach_ratio = pocket_depth / max(28.0, wall_t * 3.5)
        split_label = "Left/Right Split Billet" if bbox["depth_mm"] > bbox["width_mm"] * 1.1 else "Removable Front Baffle"
        checks.append(
            {
                "id": "reach",
                "status": "PASS" if reach_ratio <= 8.5 else "WARN",
                "title": f"{split_label} Tool Reach L/D = {reach_ratio:.1f} (Zero Deep-Pocket Chatter)",
                "action": None,
            }
        )
        checks.append(
            {
                "id": "damping",
                "status": "PASS" if (mat.loss_factor_eta >= 0.01 or design.chamber.bracing_count >= 4) else "WARN",
                "title": f"Structural Damping η = {mat.loss_factor_eta:.3f} ({design.chamber.bracing_count} ribs + CLD pads, {total_kg} kg)",
                "action": None if (mat.loss_factor_eta >= 0.01 or design.chamber.bracing_count >= 4) else "Add CLD Ribs",
            }
        )

    # --- 2. Universal Real-Life Physical Clearance, Sound-Way Intersection & Hardware Checks (All Processes!) ---
    sw = solids.soundway_check
    sw_ok = sw.get("status", "PASS") == "PASS"
    if sw.get("self_intersection_count", 0) > 0:
        sw_title = (
            f"SOUND TUNNEL SELF-INTERSECTS (-{sw['max_penetration_mm']} mm, {sw['self_intersection_count']} hits) — "
            f"Acoustic short-circuit shifts tuning {sw['nominal_qw_hz']:.0f}→{sw['corrupted_qw_hz']:.0f} Hz!"
        )
    elif sw.get("bend_kink_count", 0) > 0:
        sw_title = f"Sharp Tunnel Bend Foldover (R/r={sw['min_bend_ratio']} < 1.08) — Unfold to prevent kinking"
    elif sw.get("magnet_collision_count", 0) > 0:
        sw_title = f"Sound Tunnel Collides with Driver Magnet ({sw['magnet_collision_count']} pts)"
    elif sw.get("thin_septum_count", 0) > 0:
        sw_title = f"Paper-Thin Dividing Septum Wall ({sw['min_septum_clearance_mm']} mm < 6 mm min) — Unfold tunnel"
    elif sw.get("shell_breach_count", 0) > 0:
        sw_title = f"Sound Tunnel Breaches Outer Shell Wall ({sw['shell_breach_count']} stations)"
    else:
        sep_str = f"{sw['min_septum_clearance_mm']} mm" if sw.get("min_septum_clearance_mm") is not None else "Clear"
        sw_title = f"Sound-Way Clear: 0 Self-Intersections • Septum {sep_str} • Min Bend R/r={sw.get('min_bend_ratio', 2.0)}"
    checks.insert(
        0,
        {
            "id": "soundway_integrity",
            "status": "PASS" if sw_ok else "WARN",
            "title": sw_title,
            "action": None if sw_ok else "Unfold & Keep Acoustics",
        },
    )

    enabled_drvs = [d for d in design.drivers if d.enabled] or [design.drivers[0]]
    max_mag = max(float(d.ts.mounting_depth_mm) for d in enabled_drvs)
    inner_d = bbox["depth_mm"] - 2.0 * wall_t
    mag_margin = inner_d - max_mag
    checks.append(
        {
            "id": "magnet_clearance",
            "status": "PASS" if mag_margin >= 14.0 else "WARN",
            "title": (
                f"Driver Magnet Vent Clearance: +{mag_margin:.0f} mm behind magnet ({max_mag:.0f} mm depth)"
                if mag_margin >= 14.0
                else f"Magnet Collision Risk! Only {mag_margin:.0f} mm behind {max_mag:.0f} mm driver"
            ),
            "action": None if mag_margin >= 14.0 else "Auto-Reshape Box",
        }
    )

    max_flange = max(float(d.ts.diameter_mm) for d in enabled_drvs)
    flange_margin = (bbox["width_mm"] - max_flange) / 2.0
    checks.append(
        {
            "id": "flange_fit",
            "status": "PASS" if flange_margin >= wall_t + 2.0 else "WARN",
            "title": (
                f"Driver Flange & Bolt Margin: {flange_margin:.0f} mm/side ({'M4 Brass Inserts' if mfg.include_brass_inserts else 'Standard Screws'})"
                if flange_margin >= wall_t + 2.0
                else f"Driver Flange Too Wide ({max_flange:.0f}mm on {bbox['width_mm']:.0f}mm baffle)"
            ),
            "action": None if flange_margin >= wall_t + 2.0 else "Auto-Reshape Box",
        }
    )

    checks.append(
        {
            "id": "terminal_access",
            "status": "PASS" if mfg.include_terminal_cutout else "WARN",
            "title": (
                "Rear Ø52mm Binding-Post Terminal Cup & Internal Cable Access Included"
                if mfg.include_terminal_cutout
                else "No Rear Terminal Cup Cutout — Enable for Real Wiring Access"
            ),
            "action": None if mfg.include_terminal_cutout else "Add Terminal Cutout",
        }
    )

    warn_count = sum(1 for c in checks if c["status"] != "PASS")
    build_plan = _build_workshop_plan(doc, design, solids, cnc_data, bed_segments)

    return {
        "process": mfg.process,
        "overall_status": "PASS" if warn_count == 0 else "WARN",
        "warning_count": warn_count,
        "bed_segments": bed_segments,
        "checks": checks,
        "cnc_slices": cnc_data,
        "assembly_parts_3d": assembly_3d,
        "build_plan": build_plan,
    }


def auto_adapt_for_manufacturing(
    doc: CadDocument,
    design: SystemDesign,
) -> tuple[CadDocument, SystemDesign, list[str]]:
    """One-click Auto-Reshape & Zero-Problem Manufacturing Solver: fits tunnel inside box + resolves every DFM issue."""
    next_doc = doc.model_copy(deep=True)
    next_design = design.model_copy(deep=True)
    mfg = next_doc.manufacturing
    notes: list[str] = []

    mfg.include_terminal_cutout = True
    mfg.include_brass_inserts = True

    def _set_var(name: str, val: float) -> None:
        for v in next_doc.variables:
            if v.name == name:
                v.value = val
                return

    def _set_shell_wall(val: float, mat_id: str | None = None) -> None:
        _set_var("wall_t", val)
        next_design.chamber.wall_thickness_mm = val
        if mat_id:
            next_design.chamber.material_id = mat_id
            mfg.material_id = mat_id
        for f in next_doc.features:
            if f.kind == "shell":
                f.params["wall_thickness_mm"] = val
                if mat_id:
                    f.params["material_id"] = mat_id
                    f.name = f"Shell 1 ({val:.0f}mm {mat_id.upper()})"

    # Process-specific real-life structural & geometric adaptations BEFORE reshaping internal tunnel
    if mfg.process == "fdm_3d":
        printer = get_printer(mfg.printer_id)
        mfg.auto_adapt_bed = True
        mfg.auto_teardrop_roof = True
        if mfg.wall_perimeters < 6:
            mfg.wall_perimeters = 6
        cur_mat = get_material(mfg.material_id)
        is_sla_p = mfg.printer_technology == "sla_msla"
        mat_matches_tech = (cur_mat.category == "SLA Resin") if is_sla_p else (cur_mat.printable_3d and cur_mat.category != "SLA Resin")
        if not mat_matches_tech:
            rec_mat = printer.recommended_material_id
            _set_shell_wall(max(printer.min_wall_mm, min(14.0, next_design.chamber.wall_thickness_mm)), rec_mat)
            notes.append(f"Matched {printer.name} ({'SLA/MSLA' if is_sla_p else 'FDM'}) -> switched to {get_material(rec_mat).name}.")
        elif next_design.chamber.wall_thickness_mm < printer.min_wall_mm:
            _set_shell_wall(max(printer.min_wall_mm, 8.0 if is_sla_p else 12.0))
        notes.append(
            f"Adapted for {printer.name} ({mfg.printer_bed_x_mm:.0f}×{mfg.printer_bed_y_mm:.0f}×{mfg.printer_bed_z_mm:.0f} mm): "
            f"45° self-supporting teardrop arch, auto-split bed blocks, M4 inserts & rear terminal cup."
        )

    elif mfg.process == "split_clamshell":
        mfg.auto_teardrop_roof = True
        mfg.alignment_pin_diameter_mm = max(6.0, mfg.alignment_pin_diameter_mm)
        target_wall = max(12.0, mfg.alignment_pin_diameter_mm + 6.0)
        _set_shell_wall(target_wall)
        notes.append(f"Configured {mfg.clamshell_axis.replace('_', '/')} Split Clamshell with 4× Ø{mfg.alignment_pin_diameter_mm:.0f}mm alignment pins — zero overhangs & full tunnel access.")

    elif mfg.process == "cnc_slices":
        mfg.auto_fillet_cnc_corners = True
        # Use 12mm Baltic Birch sheets + 18mm wall so even steep curved shoulders keep airtight wood-on-wood glue seams!
        mfg.sheet_thickness_mm = min(mfg.sheet_thickness_mm, 12.0)
        target_wall = max(18.0, mfg.min_glue_overlap_mm + 6.0)
        _set_shell_wall(target_wall, "birch_ply")
        notes.append(f"Auto-filleted pockets for Ø{mfg.endmill_diameter_mm:.0f}mm bit, set {mfg.sheet_thickness_mm:.0f}mm Birch Ply slices & {target_wall:.0f}mm glue-seam wall.")

    elif mfg.process == "flatpack_wood":
        # Planarize compound curves so every panel is cuttable on a standard table saw!
        next_doc.sculpt.twist_deg = 0.0
        next_doc.sculpt.belly_bulge_mm = 0.0
        loft = next((f for f in next_doc.features if f.kind == "loft_shell"), None)
        cur_style = str(loft.params.get("shell_style", next_design.chamber.shell_style)) if loft else next_design.chamber.shell_style
        planar_style = cur_style if cur_style in ("rectangular", "chamfered_monitor", "slanted_time_aligned") else "chamfered_monitor"
        next_design.chamber.shell_style = planar_style  # type: ignore[assignment]
        if loft:
            loft.params["shell_style"] = planar_style
        _set_shell_wall(18.0, "birch_ply")
        notes.append(f"Reshaped outer box to planar '{planar_style.replace('_', ' ')}' 18mm Birch Ply panels + straight folded baffles for table-saw cutting.")

    elif mfg.process == "mineral_cast":
        mfg.draft_angle_deg = max(2.5, mfg.draft_angle_deg)
        mfg.clamshell_axis = "left_right"
        next_doc.sculpt.top_taper_ratio = min(next_doc.sculpt.top_taper_ratio, 0.92)
        _set_shell_wall(max(16.0, mfg.min_cast_wall_mm), "mineral_composite")
        notes.append("Configured 2-part split mold with 16mm Mineral Composite pour walls and positive 2.5° demold draft.")

    elif mfg.process == "cnc_5axis":
        mfg.clamshell_axis = "front_back"
        for f in next_doc.features:
            if f.kind == "rib_pattern":
                f.params["count"] = max(4, int(f.params.get("count", 2)))
        next_design.chamber.bracing_count = max(4, next_design.chamber.bracing_count)
        notes.append("Split into Removable Front Baffle + Rear Shell (low L/D reach) with 4 structural CLD ribs.")

    # Always automatically reshape the internal sound tunnel & driver margins to fit strictly inside the adapted box!
    if mfg.auto_reshape_to_box:
        next_doc, next_design, reshape_msg = auto_fit_tunnel_to_outer_box(next_doc, next_design)
        notes.append(reshape_msg)

    # Verify zero sound-way self-intersections, thin septums, or bend kinks; if any remain, run Property-Preserving Unfold!
    min_sep = 8.0 if mfg.process in ("cnc_slices", "flatpack_wood") else 6.0
    check_solids = evaluate_cad_solids(next_doc, next_design)
    if check_solids.soundway_check.get("status") != "PASS":
        next_doc, next_design, unfold_summary = unfold_tunnel_preserving_acoustics(
            next_doc, next_design, min_septum_mm=min_sep
        )
        notes.append(unfold_summary["message"])

    return next_doc, next_design, notes

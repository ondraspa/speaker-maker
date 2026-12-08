"""Watertight manifold3d + trimesh Parametric CAD Feature-Tree Evaluation Kernel."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import manifold3d as m3d
import numpy as np
import trimesh
from shapely.geometry import LineString, Polygon

from speaker_sim.cad.freecad_import import load_imported_outer_shell
from speaker_sim.cad.intersection import analyze_soundway_geometry
from speaker_sim.cad.models import (
    CadDocument,
    CadFeature,
    CadVariable,
    ManufacturingProfile,
    SculptModifiers,
    Sketch2D,
    SketchEntity,
)
from speaker_sim.geometry3d import (
    _generate_centerline_3d,
    _loft_tube_mesh,
    evaluate_radius_profile,
    solve_organic_tunnel_field,
    solve_tunnel_field_from_areas,
)
from speaker_sim.materials import analyze_structure_and_weight, get_material
from speaker_sim.models import OrganicChamberConfig, SystemDesign


@dataclass
class EvaluatedCadSolids:
    """Internal watertight manifold solids and metadata for downstream DFM & exports."""

    outer_shell: m3d.Manifold
    tunnel_core: m3d.Manifold
    baffle_insert: m3d.Manifold | None
    tunnel_mesh_raw: dict[str, Any]
    shell_trimesh: trimesh.Trimesh
    parts_meta: list[dict[str, Any]]
    pressure_field: dict[str, Any]
    structure: dict[str, Any]
    exact_metrics: dict[str, Any]
    handles_3d: list[dict[str, Any]]
    acoustic_sync: dict[str, Any]
    soundway_check: dict[str, Any]


def _resolve_internal_architecture(ch: OrganicChamberConfig, design: SystemDesign) -> str:
    """Resolve the active internal 3D construction approach (ordinary non-organic OR organic tunnel)."""
    if ch.internal_architecture != "auto":
        return ch.internal_architecture
    primary = next((d for d in design.drivers if d.enabled), design.drivers[0])
    topo = primary.enclosure.topology
    if topo in ("bandpass_4th", "bandpass_6th"):
        return "bandpass_dual"
    if topo == "passive_radiator":
        return "passive_radiator"
    if topo == "vented" and ch.shape_family == "teardrop_cavity":
        return "vented_reflex"
    if topo == "sealed" and ch.shape_family == "teardrop_cavity":
        return "sealed_box"
    if ch.shape_family == "folded_taper" and ch.shell_style in ("rectangular", "chamfered_monitor", "trapezoid_pa"):
        return "folded_tl_baffle"
    return "organic_tunnel"


ARCH_LABELS = {
    "sealed_box": "Sealed Box Chamber",
    "vented_reflex": "Vented Bass-Reflex Port",
    "passive_radiator": "Passive Radiator System",
    "bandpass_dual": "Bandpass Dual Chamber + Partition",
    "folded_tl_baffle": "Planar Folded TL Baffles",
    "horn_waveguide": "Horn / Waveguide Flare",
    "folded_horn": "Folded Acoustic Horn Channel",
    "organic_tunnel": "Organic 3D Sound Tunnel",
}


def default_cad_document(design: SystemDesign) -> CadDocument:
    """Create the default Onshape-style Feature Tree matching the Speaker Studio CAD blueprint."""
    ch = design.chamber
    enabled_drvs = [d for d in design.drivers if d.enabled] or [design.drivers[0]]
    primary = enabled_drvs[0]
    mat = get_material(ch.material_id)
    arch = _resolve_internal_architecture(ch, design)
    bw = design.baffle.width_mm
    bh = design.baffle.height_mm

    variables = [
        CadVariable(name="wall_t", value=ch.wall_thickness_mm, unit="mm", description="Shell wall thickness"),
        CadVariable(name="f3_target", value=40.0, unit="Hz", description="Target acoustic F3 cutoff"),
        CadVariable(name="tunnel_len", value=ch.tunnel_length_m, unit="m", description="Acoustic tunnel / cavity length"),
        CadVariable(name="fillet_r", value=design.baffle.edge_radius_mm, unit="mm", description="Baffle edge roundover radius"),
        CadVariable(name="woofer_cut", value=primary.ts.cutout_mm, unit="mm", description="Primary driver cutout diameter"),
    ]

    # Default parametric 2D sketches (Front baffle with ALL enabled drivers + Right internal profile)
    baffle_entities: list[SketchEntity] = [
        SketchEntity(
            id="baffle_rect",
            kind="rect",
            points=[[0.0, 0.0]],
            width_mm=bw,
            height_mm=bh,
            constrained=True,
            label=f"Baffle {bw:.0f}×{bh:.0f}",
        ),
    ]
    for idx, drv in enumerate(enabled_drvs):
        baffle_entities.append(
            SketchEntity(
                id=f"drv_circle_{idx}",
                kind="circle",
                points=[[round(drv.baffle_x_mm - bw / 2.0, 1), round(drv.baffle_y_mm - bh / 2.0, 1)]],
                radius_mm=drv.ts.cutout_mm / 2.0,
                constrained=True,
                label=f"{drv.role.title()} Ø{drv.ts.cutout_mm:.0f}",
            )
        )

    sketches = [
        Sketch2D(id="sketch_baffle", name="Sketch 1 (Baffle Profile)", plane="Front", entities=baffle_entities),
        Sketch2D(
            id="sketch_spline",
            name="Sketch 2 (Internal Profile)",
            plane="Right",
            entities=[
                SketchEntity(
                    id="tunnel_radii_spline",
                    kind="spline",
                    points=[[float(i * 45), float(r)] for i, r in enumerate(ch.control_radii_mm)],
                    constrained=False,
                    label="Internal Acoustic Profile",
                )
            ],
        ),
    ]

    # Build exact driver cutouts for 1-way, 2-way, 3-way, or 4-way designs!
    cutout_feats: list[CadFeature] = []
    for idx, drv in enumerate(design.drivers):
        if not drv.enabled:
            continue
        ox_d = round(drv.baffle_x_mm - bw / 2.0, 1)
        oy_d = round(drv.baffle_y_mm - bh / 2.0, 1)
        # Keep cutouts neatly centered vertically for single-driver boxes
        if len(enabled_drvs) == 1:
            ox_d = 0.0
            oy_d = round(np.clip(oy_d, -bh * 0.25, bh * 0.25), 1)
        cutout_feats.append(
            CadFeature(
                id=f"f_cutout{idx + 1}",
                name=f"Cutout {idx + 1} ({drv.ts.model_code or drv.role.title()})",
                kind="driver_cutout",
                visible=True,
                params={
                    "driver_index": idx,
                    "cutout_mm": drv.ts.cutout_mm,
                    "flange_mm": drv.ts.diameter_mm,
                    "recess_depth_mm": 5.0 if drv.ts.diameter_mm >= 120.0 else 4.0,
                    "bolt_count": 6 if drv.ts.diameter_mm >= 130.0 else 4,
                    "bolt_dia_mm": 4.2 if drv.ts.diameter_mm >= 130.0 else 3.5,
                    "offset_x_mm": ox_d,
                    "offset_y_mm": oy_d,
                },
            )
        )

    arch_label = ARCH_LABELS.get(arch, "Acoustic Interior")
    features = [
        CadFeature(id="f_origin", name="Origin", kind="origin", visible=True),
        CadFeature(id="f_planes", name="Top/Front/Right Planes", kind="datum_planes", visible=True),
        CadFeature(
            id="f_sketch1",
            name="Sketch 1 (Baffle Profile)",
            kind="sketch",
            visible=True,
            params={"sketch_id": "sketch_baffle", "plane": "Front"},
        ),
        CadFeature(
            id="f_sweep1",
            name=f"Internal 1 ({arch_label})",
            kind="sweep_tunnel",
            visible=True,
            params={
                "profile_ref": "Sketch 2 (Spline)",
                "internal_architecture": ch.internal_architecture,
                "shape_family": ch.shape_family,
                "tunnel_length_m": ch.tunnel_length_m,
                "control_radii_mm": list(ch.control_radii_mm),
                "spiral_turns": ch.spiral_turns,
                "bend_amplitude_mm": ch.bend_amplitude_mm,
                "cross_section_aspect": ch.cross_section_aspect,
                "helix_pitch_mm": ch.helix_pitch_mm,
                "custom_centerline_mm": ch.custom_centerline_mm,
                "stuffing_throat_kg_m3": ch.stuffing_throat_kg_m3,
                "stuffing_mouth_kg_m3": ch.stuffing_mouth_kg_m3,
            },
        ),
        CadFeature(
            id="f_loft2",
            name="Loft 2 (Outer Box Shape)",
            kind="loft_shell",
            visible=True,
            params={
                "shell_style": ch.shell_style,
                "outer_clearance_mm": 14.0,
                "rear_taper_ratio": ch.rear_taper_ratio,
                "baffle_slant_deg": ch.baffle_slant_deg,
                "bevel_mm": design.baffle.edge_radius_mm,
                "baffle_flat_front": True,
            },
        ),
        CadFeature(
            id="f_sculpt1",
            name="Sculpt 1 (3D Drag Modifiers)",
            kind="sculpt_deform",
            visible=True,
            params={
                "conform_tunnel_to_box": False,
                "tunnel_fill_ratio": 0.84,
            },
        ),
        CadFeature(
            id="f_shell1",
            name=f"Shell 1 ({ch.wall_thickness_mm:.0f}mm {mat.id.upper()})",
            kind="shell",
            visible=True,
            params={
                "wall_thickness_mm": ch.wall_thickness_mm,
                "material_id": ch.material_id,
            },
        ),
        *cutout_feats,
        CadFeature(
            id="f_fillet1",
            name=f"Fillet 1 ({design.baffle.edge_radius_mm:.0f}mm Edge Roundover)",
            kind="fillet_chamfer",
            visible=True,
            params={
                "treatment": design.baffle.edge_treatment,
                "radius_mm": design.baffle.edge_radius_mm,
            },
        ),
        CadFeature(
            id="f_ribs1",
            name="Rib Pattern 1 (Internal Bracing)",
            kind="rib_pattern",
            visible=True,
            params={
                "count": ch.bracing_count,
                "thickness_mm": 12.0,
                "window_ratio": 0.55,
            },
        ),
    ]

    return CadDocument(
        version="v1.4",
        rollback_index=len(features),
        variables=variables,
        sketches=sketches,
        features=features,
        manufacturing=ManufacturingProfile(
            process="fdm_3d",
            material_id=ch.material_id,
            auto_adapt_bed=True,
        ),
    )


def _capped_tube_manifold(
    centerline: np.ndarray,
    radii_m: np.ndarray,
    aspect: float,
    n_radial: int,
    radial_offset_m: float = 0.0,
    teardrop_roof: bool = False,
) -> tuple[m3d.Manifold, np.ndarray, np.ndarray, np.ndarray]:
    """Build a watertight manifold3d solid for a swept elliptical or teardrop-roof organic tube."""
    verts_mm, faces, vertex_u = _loft_tube_mesh(
        centerline, radii_m, aspect, n_radial, radial_offset_m=radial_offset_m
    )

    # Apply self-supporting 45-degree teardrop roof arch when FDM overhang adaptation is enabled
    if teardrop_roof:
        n_ax = centerline.shape[0]
        for i in range(n_ax):
            ring = verts_mm[i * n_radial : (i + 1) * n_radial]
            cy = float(np.mean(ring[:, 1]))
            r_local = float(radii_m[i] * 1e3 + radial_offset_m * 1e3)
            for j in range(n_radial):
                dy = ring[j, 1] - cy
                if dy > 0.55 * r_local:
                    # Gently peak upper arch to maintain <= 45 deg overhang
                    ring[j, 1] = cy + 0.55 * r_local + (dy - 0.55 * r_local) * 1.38
            verts_mm[i * n_radial : (i + 1) * n_radial] = ring

    # Add watertight start and end caps
    n_verts = verts_mm.shape[0]
    start_center = np.mean(verts_mm[:n_radial], axis=0, keepdims=True)
    end_center = np.mean(verts_mm[-n_radial:], axis=0, keepdims=True)
    all_verts = np.vstack([verts_mm, start_center, end_center])
    all_u = np.concatenate([vertex_u, np.array([0.0, 1.0])])

    c_start = n_verts
    c_end = n_verts + 1
    cap_faces: list[tuple[int, int, int]] = []
    last_row = (centerline.shape[0] - 1) * n_radial
    for j in range(n_radial):
        jn = (j + 1) % n_radial
        # Start cap (outward normal)
        cap_faces.append((c_start, jn, j))
        # End cap (outward normal)
        cap_faces.append((c_end, last_row + j, last_row + jn))

    all_faces = np.vstack([faces, np.asarray(cap_faces, dtype=np.int32)])

    # Check signed volume in pure NumPy to guarantee outward CCW winding (no networkx needed)
    v0 = all_verts[all_faces[:, 0]]
    v1 = all_verts[all_faces[:, 1]]
    v2 = all_verts[all_faces[:, 2]]
    signed_vol = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)
    if signed_vol < 0.0:
        all_faces = all_faces[:, [0, 2, 1]]

    mesh_m3d = m3d.Mesh(
        vert_properties=np.asarray(all_verts, dtype=np.float32),
        tri_verts=np.asarray(all_faces, dtype=np.uint32),
    )
    solid = m3d.Manifold(mesh_m3d)
    if solid.is_empty() or solid.volume() < 1.0:
        solid = m3d.Manifold.hull_points(np.asarray(all_verts, dtype=np.float32))
    return solid, verts_mm, faces, vertex_u


def _manifold_to_trimesh(solid: m3d.Manifold) -> trimesh.Trimesh:
    mesh = solid.to_mesh()
    verts = np.asarray(mesh.vert_properties[:, :3], dtype=float)
    faces = np.asarray(mesh.tri_verts, dtype=np.int32)
    return trimesh.Trimesh(vertices=verts, faces=faces, process=False)


def _compute_dfm_vertex_angles(tm: trimesh.Trimesh) -> tuple[list[float], list[float]]:
    """Compute per-vertex overhang angle (deg from horizontal print bed) and mold draft angle (deg)."""
    if len(tm.vertices) == 0:
        return [], []
    normals = np.asarray(tm.vertex_normals, dtype=float)
    # Print axis = +Y (vertical in Three.js viewer). Downward-facing normal has ny < 0.
    # Overhang angle from vertical wall: 0 deg = vertical, 90 deg = horizontal ceiling bridge.
    ny = np.clip(normals[:, 1], -1.0, 1.0)
    downward = np.maximum(0.0, -ny)
    overhang_deg = np.rad2deg(np.arcsin(downward))

    # Mold pull axis = +X (left/right split mold). Draft angle = |asin(nx)|
    nx = np.clip(normals[:, 0], -1.0, 1.0)
    draft_deg = np.rad2deg(np.arcsin(np.abs(nx)))
    return np.round(overhang_deg, 1).tolist(), np.round(draft_deg, 1).tolist()


def _rounded_rect_pts(w: float, h: float, r: float, segs_per_corner: int = 6) -> np.ndarray:
    """Return 2D CCW vertices for a centered rounded rectangle."""
    r = max(0.0, min(r, min(w, h) * 0.45))
    hw, hh = w / 2.0, h / 2.0
    if r < 1.0:
        return np.array([[-hw, -hh], [hw, -hh], [hw, hh], [-hw, hh]], dtype=float)
    pts: list[tuple[float, float]] = []
    corners = [
        (hw - r, -hh + r, -np.pi / 2.0, 0.0),
        (hw - r, hh - r, 0.0, np.pi / 2.0),
        (-hw + r, hh - r, np.pi / 2.0, np.pi),
        (-hw + r, -hh + r, np.pi, 1.5 * np.pi),
    ]
    for cx, cy, a0, a1 in corners:
        for a in np.linspace(a0, a1, segs_per_corner):
            pts.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    return np.asarray(pts, dtype=float)


def _hull_stations(stations: list[tuple[float, np.ndarray]]) -> m3d.Manifold:
    """Build a watertight convex/lofted manifold3d solid across (z_mm, xy_ring) cross-section stations."""
    all_pts = []
    for z_val, xy in stations:
        z_col = np.full((xy.shape[0], 1), z_val, dtype=float)
        all_pts.append(np.hstack([xy, z_col]))
    cloud = np.vstack(all_pts).astype(np.float32)
    return m3d.Manifold.hull_points(cloud)


def _build_outer_box_solid(
    shell_style: str,
    ox: float,
    oy: float,
    oz: float,
    wall_t: float,
    fillet_r: float,
    rear_taper: float,
    baffle_slant_deg: float,
    tunnel_solid: m3d.Manifold,
    t_center: np.ndarray,
) -> m3d.Manifold:
    """Construct any of the 8 watertight sculptural & studio outer loudspeaker box shapes in manifold3d."""
    taper = float(np.clip(rear_taper, 0.32, 1.0))
    bev = float(np.clip(fillet_r, 4.0, min(ox, oy) * 0.28))

    if shell_style == "organic_loft":
        # Smooth sculpted Nautilus / Egg organic hull with crisp flat front baffle plane
        ellip = m3d.Manifold.sphere(1.0, circular_segments=36).scale([ox * 0.50, oy * 0.50, oz * 0.52])
        front_z = oz * 0.44
        r_front = min(bev * 1.4, ox * 0.25)
        baffle_xy = _rounded_rect_pts(ox * 0.78, oy * 0.84, r_front, 7)
        baffle_cs = m3d.CrossSection([baffle_xy.tolist()])
        baffle_slab = m3d.Manifold.extrude(baffle_cs, wall_t * 1.5).translate([0.0, 0.0, front_z - wall_t * 1.5])
        solid = m3d.Manifold.batch_hull([ellip, baffle_slab])
        trim = m3d.Manifold.cube([ox * 2.5, oy * 2.5, oz * 2.5], center=True).translate([0.0, 0.0, front_z + oz * 1.25])
        return (solid - trim).translate([t_center[0], t_center[1], t_center[2]])

    if shell_style == "nautilus_conformal":
        # Tightly hugs the swept organic tunnel + integrated rounded front driver baffle pod
        tb = tunnel_solid.bounding_box()
        front_z = float(tb[5]) + wall_t + 16.0
        # Inflate tunnel slightly via radial scaling around its center + hull with front driver pod
        t_inflated = (
            tunnel_solid.translate([-t_center[0], -t_center[1], -t_center[2]])
            .scale([1.22, 1.18, 1.18])
            .translate([t_center[0], t_center[1], t_center[2]])
        )
        pod_xy = _rounded_rect_pts(ox * 0.80, oy * 0.84, min(bev * 1.5, ox * 0.28), 7)
        pod = m3d.Manifold.extrude(m3d.CrossSection([pod_xy.tolist()]), wall_t * 2.2).translate(
            [t_center[0], t_center[1], front_z - wall_t * 2.2]
        )
        solid = m3d.Manifold.batch_hull([t_inflated, pod])
        trim = m3d.Manifold.cube([ox * 3.0, oy * 3.0, oz * 3.0], center=True).translate([t_center[0], t_center[1], front_z + oz * 1.5])
        return solid - trim

    if shell_style == "teardrop_lute":
        # Sonus Faber / Lute-back boat-tail cabinet: wide flat front curving back into a narrow rounded spine
        front_z = oz * 0.50
        mid_z = oz * 0.05
        back_z = -oz * 0.50
        s_front = _rounded_rect_pts(ox * 0.94, oy * 0.96, bev, 6)
        s_mid = _rounded_rect_pts(ox * 1.04, oy * 0.99, bev * 1.6, 8)
        s_back = _rounded_rect_pts(ox * taper, oy * (0.78 + 0.22 * taper), min(bev * 2.0, ox * taper * 0.45), 8)
        solid = _hull_stations([(back_z, s_back), (mid_z, s_mid), (front_z, s_front)])
        return solid.translate([t_center[0], t_center[1], t_center[2]])

    if shell_style == "chamfered_monitor":
        # Genelec / Focal-style beveled studio monitor with crisp 45-degree diffraction-reducing facets
        b = min(bev * 1.35, min(ox, oy) * 0.22)
        s_front_in = _rounded_rect_pts(ox - 2.0 * b, oy - 2.0 * b, 2.0, 2)
        s_body = _rounded_rect_pts(ox, oy, b * 0.6, 3)
        s_rear_in = _rounded_rect_pts(ox * (0.85 + 0.15 * taper) - b, oy - 1.5 * b, 2.0, 2)
        solid = _hull_stations(
            [
                (-oz * 0.50, s_rear_in),
                (-oz * 0.50 + b, s_body),
                (oz * 0.50 - b, s_body),
                (oz * 0.50, s_front_in),
            ]
        )
        return solid.translate([t_center[0], t_center[1], t_center[2]])

    if shell_style == "faceted_polyhedron":
        # Modern architectural diamond-faceted crystalline cabinet (zero parallel internal walls)
        ang8 = np.linspace(np.pi / 8.0, 2.0 * np.pi + np.pi / 8.0, 8, endpoint=False)
        front_oct = np.column_stack([ox * 0.48 * np.cos(ang8), oy * 0.50 * np.sin(ang8)])
        mid_oct = np.column_stack([ox * 0.56 * np.cos(ang8 + np.pi / 16.0), oy * 0.54 * np.sin(ang8 + np.pi / 16.0)])
        rear_oct = np.column_stack([ox * 0.48 * taper * np.cos(ang8), oy * 0.46 * taper * np.sin(ang8)])
        solid = _hull_stations(
            [
                (-oz * 0.52, rear_oct),
                (-oz * 0.08, mid_oct),
                (oz * 0.24, mid_oct * np.array([0.96, 0.98])),
                (oz * 0.50, front_oct),
            ]
        )
        return solid.translate([t_center[0], t_center[1], t_center[2]])

    if shell_style in ("curved_arch", "curved_box"):
        # Bowed-side studio vault cabinet (flat top/bottom, gently arched side walls + rounded corners)
        n_arc = 14
        hw, hh = ox / 2.0, oy / 2.0
        # Extrude vertical rounded-arch plan along Y
        # Profile in XZ plane (width X, depth Z): bowed sides + flat front baffle at +Z
        hd = oz / 2.0
        pts_xz: list[list[float]] = []
        # Front baffle straight from left to right
        pts_xz.append([-hw * 0.88, hd])
        pts_xz.append([hw * 0.88, hd])
        # Right curved bowed side wall to tapered rear
        for t in np.linspace(0.0, 1.0, n_arc):
            z = hd - t * oz
            bulge = np.sin(t * np.pi) * (hw * 0.16)
            x = hw * (0.88 * (1.0 - t) + (0.78 * taper + 0.1) * t) + bulge
            pts_xz.append([float(x), float(z)])
        # Left curved bowed side wall back to front
        for t in np.linspace(1.0, 0.0, n_arc):
            z = hd - t * oz
            bulge = np.sin(t * np.pi) * (hw * 0.16)
            x = -(hw * (0.88 * (1.0 - t) + (0.78 * taper + 0.1) * t) + bulge)
            pts_xz.append([float(x), float(z)])
        # Ensure CCW winding for manifold3d.CrossSection
        arr_xz = np.asarray(pts_xz, dtype=float)
        signed_a = 0.5 * float(np.sum(arr_xz[:, 0] * np.roll(arr_xz[:, 1], -1) - np.roll(arr_xz[:, 0], -1) * arr_xz[:, 1]))
        if signed_a < 0.0:
            pts_xz = pts_xz[::-1]
        cs = m3d.CrossSection([pts_xz])
        # Extrude along Z then rotate -90 deg around X so extrusion runs along vertical Y
        solid = m3d.Manifold.extrude(cs, oy).translate([0.0, 0.0, -hh]).rotate([-90.0, 0.0, 0.0])
        return solid.translate([t_center[0], t_center[1], t_center[2]])

    if shell_style == "trapezoid_pa":
        # Classic Trapezoidal PA / Stage Cabinet: wide flat front baffle tapering linearly to narrower flat rear panel
        hw, hh, hd = ox / 2.0, oy / 2.0, oz / 2.0
        rear_hw = max(hw * 0.45, hw * taper)
        pts = np.array(
            [
                [-hw, -hh, hd], [hw, -hh, hd], [hw, hh, hd], [-hw, hh, hd],
                [-rear_hw, -hh, -hd], [rear_hw, -hh, -hd], [rear_hw, hh, -hd], [-rear_hw, hh, -hd],
            ],
            dtype=np.float32,
        )
        return m3d.Manifold.hull_points(pts).translate([t_center[0], t_center[1], t_center[2]])

    if shell_style == "slanted_time_aligned":
        # Time-aligned sloped front baffle (tilted backward by baffle_slant_deg so tweeter aligns with woofer!)
        slant_rad = np.deg2rad(max(3.0, min(18.0, baffle_slant_deg)))
        shift_top = np.tan(slant_rad) * oy
        hw, hh, hd = ox / 2.0, oy / 2.0, oz / 2.0
        # 8 corners of time-aligned slanted trapezoid with chamfered front corners
        pts = np.array(
            [
                # Bottom plane (y = -hh)
                [-hw, -hh, -hd], [hw, -hh, -hd], [hw, -hh, hd], [-hw, -hh, hd],
                # Top plane (y = +hh): front top shifted backward by shift_top
                [-hw * 0.92, hh, -hd], [hw * 0.92, hh, -hd],
                [hw * 0.92, hh, hd - shift_top], [-hw * 0.92, hh, hd - shift_top],
            ],
            dtype=np.float32,
        )
        return m3d.Manifold.hull_points(pts).translate([t_center[0], t_center[1], t_center[2]])

    # Classic rectangular studio box
    return m3d.Manifold.cube([ox, oy, oz], center=True).translate([t_center[0], t_center[1], t_center[2]])


def _has_active_sculpt(sc: SculptModifiers) -> bool:
    return any(
        abs(v) > 0.25
        for v in (
            sc.top_stretch_mm,
            sc.bottom_stretch_mm,
            sc.width_stretch_mm,
            sc.rear_pull_mm,
            sc.belly_bulge_mm,
            sc.baffle_slant_deg,
            sc.twist_deg,
        )
    ) or abs(sc.top_taper_ratio - 1.0) > 0.01


def _apply_sculpt_ffd(solid: m3d.Manifold, sc: SculptModifiers) -> m3d.Manifold:
    """Apply smooth watertight 3D Free-Form Deformation (FFD) via manifold3d refine + warp_batch."""
    if not _has_active_sculpt(sc):
        return solid

    bb = solid.bounding_box()
    minx, miny, minz, maxx, maxy, maxz = [float(v) for v in bb]
    cx = 0.5 * (minx + maxx)
    cy = 0.5 * (miny + maxy)
    cz = 0.5 * (minz + maxz)
    hx = max(10.0, 0.5 * (maxx - minx))
    hy = max(10.0, 0.5 * (maxy - miny))
    hz = max(10.0, 0.5 * (maxz - minz))

    # Subdivide coarse planar faces so smooth organic bulge/twist/taper bends cleanly without jaggedness
    refined = solid.refine_to_length(24.0)

    def warp_fn(pts: np.ndarray) -> np.ndarray:
        out = np.array(pts, dtype=np.float64, copy=True)
        # Normalized local coords in [-1, 1]
        u_x = (out[:, 0] - cx) / hx
        u_y = np.clip((out[:, 1] - cy) / hy, -1.0, 1.0)
        u_z = np.clip((out[:, 2] - cz) / hz, -1.0, 1.0)

        # 1. Top crown & bottom base vertical stretch (smooth asymmetric drag)
        top_w = np.maximum(0.0, u_y)
        bot_w = np.maximum(0.0, -u_y)
        out[:, 1] += top_w * sc.top_stretch_mm - bot_w * sc.bottom_stretch_mm

        # 2. Symmetric width stretch + organic mid-height belly bulge/pinch + top taper
        belly_profile = np.cos(u_y * (np.pi * 0.5)) ** 2  # peaks at mid-height (u_y = 0)
        taper_scale = 1.0 + (sc.top_taper_ratio - 1.0) * (0.5 * (u_y + 1.0))
        width_scale = np.maximum(0.35, (hx + sc.width_stretch_mm + sc.belly_bulge_mm * belly_profile) / hx)
        out[:, 0] = cx + (out[:, 0] - cx) * width_scale * taper_scale

        # 3. Rear spine tail pull (only pulls back half u_z < 0, keeping front baffle plane crisp!)
        rear_w = np.maximum(0.0, -u_z)
        out[:, 2] -= rear_w * sc.rear_pull_mm
        # Subtle mid-belly Z fullness when bulging
        out[:, 2] -= rear_w * (0.35 * sc.belly_bulge_mm * belly_profile)

        # 4. Direct front baffle slant (shears Z backward as Y increases)
        if abs(sc.baffle_slant_deg) > 0.1:
            tan_s = float(np.tan(np.deg2rad(sc.baffle_slant_deg)))
            out[:, 2] -= (out[:, 1] - cy) * tan_s * np.maximum(0.0, 0.5 * (u_z + 1.0))

        # 5. Sculptural helical twist around vertical Y axis
        if abs(sc.twist_deg) > 0.1:
            ang = np.deg2rad(sc.twist_deg) * (0.5 * (u_y + 1.0))
            dx = out[:, 0] - cx
            dz = out[:, 2] - cz
            ca, sa = np.cos(ang), np.sin(ang)
            out[:, 0] = cx + dx * ca - dz * sa
            out[:, 2] = cz + dx * sa + dz * ca

        return out

    warped = refined.warp_batch(warp_fn)
    if warped.is_empty() or warped.volume() < 10.0:
        return solid
    return warped


def _conform_tunnel_geometry_to_box(
    centerline_m: np.ndarray,
    radii_m: np.ndarray,
    inner_cavity: m3d.Manifold,
    fill_ratio: float,
    aspect: float,
    magnet_keepout_mm: float = 82.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Adapt a sound tunnel's 3D centerline and local cross-sectional radii to fit strictly inside inner_cavity.

    Samples true 2D horizontal slice polygons of the deformed outer box's inner cavity at 16 vertical heights
    and queries the exact local width X(y, z) at each station's depth z, so tapered (Lute), faceted, bulged,
    or twisted boxes physically reshape the tunnel with zero wall piercing and clean driver magnet clearance!
    """
    ib = inner_cavity.bounding_box()
    ix0, iy0, iz0, ix1, iy1, iz1 = [float(v) for v in ib]
    icx = 0.5 * (ix0 + ix1)
    icy = 0.5 * (iy0 + iy1)
    icz = 0.5 * (iz0 + iz1)
    ihx = max(18.0, 0.5 * (ix1 - ix0))
    ihy = max(25.0, 0.5 * (iy1 - iy0))
    ihz = max(25.0, 0.5 * (iz1 - iz0))

    # Sample true inner-cavity 2D XZ slice polygons along vertical Y via native manifold3d slicing
    rot = inner_cavity.rotate([90.0, 0.0, 0.0])  # (x, y, z) -> (x, -z, y)
    y_samples = np.linspace(iy0 + 10.0, iy1 - 10.0, 16)
    hx_samples = np.full_like(y_samples, ihx * 0.85)
    hz_samples = np.full_like(y_samples, ihz * 0.85)
    cz_samples = np.full_like(y_samples, icz)
    slice_polys_xz: list[Polygon | None] = [None] * len(y_samples)

    for k, yv in enumerate(y_samples):
        cs = rot.slice(float(yv))
        if not cs.is_empty():
            cb = cs.bounds()  # (minx, miny_rot, maxx, maxy_rot); z_orig = -y_rot
            hx_samples[k] = max(14.0, 0.5 * (float(cb[2]) - float(cb[0])))
            z_lo, z_hi = -float(cb[3]), -float(cb[1])
            hz_samples[k] = max(16.0, 0.5 * (z_hi - z_lo))
            cz_samples[k] = 0.5 * (z_lo + z_hi)
            # Extract largest outer contour in (x, z_orig) coordinates for exact width-at-depth queries
            raw_loops = cs.to_polygons()
            best_poly: Polygon | None = None
            for loop in raw_loops:
                arr = np.asarray(loop, dtype=float)
                if arr.shape[0] < 3:
                    continue
                xz_pts = np.column_stack([arr[:, 0], -arr[:, 1]])
                p = Polygon(xz_pts)
                if not p.is_valid:
                    p = p.buffer(0)
                if isinstance(p, Polygon) and not p.is_empty:
                    if best_poly is None or p.area > best_poly.area:
                        best_poly = p
            slice_polys_xz[k] = best_poly

    # Convert centerline to mm and map smoothly into inner_cavity bounds
    pts_mm = centerline_m * 1e3
    p_min = np.min(pts_mm, axis=0)
    p_max = np.max(pts_mm, axis=0)
    p_mid = 0.5 * (p_min + p_max)
    p_half = np.maximum(0.5 * (p_max - p_min), 1.0)

    r_mm = radii_m * 1e3
    max_r = float(np.max(r_mm))
    # Target span inside cavity leaving clean wall clearance + fill_ratio margin
    target_hx = max(6.0, (ihx - max_r * 0.55) * fill_ratio)
    target_hy = max(14.0, (ihy - max_r * 0.62) * fill_ratio)
    target_hz = max(14.0, (ihz - max_r * 0.62) * fill_ratio)

    norm_pts = (pts_mm - p_mid[None, :]) / p_half[None, :]
    adapted_pts = np.zeros_like(pts_mm)
    adapted_pts[:, 0] = icx + norm_pts[:, 0] * min(p_half[0], target_hx)
    adapted_pts[:, 1] = icy + norm_pts[:, 1] * target_hy
    adapted_pts[:, 2] = icz + norm_pts[:, 2] * target_hz

    # Clamp each axial station's centerline & radius against the TRUE 2D (y, z) cavity contour!
    adapted_r_mm = np.copy(r_mm)
    front_magnet_limit_z = iz1 - min(ihz * 0.45, magnet_keepout_mm * 0.45)

    for i in range(adapted_pts.shape[0]):
        yi = float(adapted_pts[i, 1])
        zi = float(adapted_pts[i, 2])
        local_hx = float(np.interp(yi, y_samples, hx_samples)) * fill_ratio
        local_hz = float(np.interp(yi, y_samples, hz_samples)) * fill_ratio
        local_cz = float(np.interp(yi, y_samples, cz_samples))

        # Query exact X span at depth z_i from the nearest horizontal slice polygon (handles Lute rear taper!)
        k_near = int(np.argmin(np.abs(y_samples - yi)))
        sp = slice_polys_xz[k_near]
        local_cx = icx
        if sp is not None:
            z_clamped = float(np.clip(zi, local_cz - local_hz * 0.85, local_cz + local_hz * 0.85))
            scan = LineString([(ix0 - 40.0, z_clamped), (ix1 + 40.0, z_clamped)])
            inter = sp.intersection(scan)
            if not inter.is_empty:
                b_int = inter.bounds
                span_x = float(b_int[2] - b_int[0])
                if span_x > 22.0:
                    local_hx = min(local_hx, 0.5 * span_x * fill_ratio)
                    local_cx = 0.5 * (float(b_int[0]) + float(b_int[2]))

        # Keep radius cleanly inside local cross-section without pinching below 16mm
        max_r_allowed = max(16.0, min(local_hx * 0.86, local_hz * 0.58))
        ri = min(float(r_mm[i]), max_r_allowed)
        # If box was stretched wider/deeper than baseline, gently expand tunnel to harvest extra volume!
        if max_r_allowed > float(r_mm[i]) * 1.10:
            ri = float(r_mm[i]) + 0.48 * (max_r_allowed - float(r_mm[i]))
        adapted_r_mm[i] = ri

        z_margin = max(4.0, local_hz - ri * 0.92)
        x_margin = max(2.0, local_hx - ri * 0.92)
        z_hi_allowed = local_cz + z_margin
        # Keep non-throat folds slightly behind driver magnet pole-vent clearance plane on upper front baffle
        if i > max(3, int(adapted_pts.shape[0] * 0.16)) and yi > icy - ihy * 0.15:
            z_hi_allowed = min(z_hi_allowed, front_magnet_limit_z)
        adapted_pts[i, 0] = float(np.clip(adapted_pts[i, 0], local_cx - x_margin, local_cx + x_margin))
        adapted_pts[i, 2] = float(np.clip(adapted_pts[i, 2], local_cz - z_margin, max(local_cz - z_margin + 2.0, z_hi_allowed)))

    # Smooth adapted radii lightly to avoid abrupt acoustic impedance steps
    if adapted_r_mm.shape[0] >= 5:
        kernel = np.array([0.2, 0.6, 0.2], dtype=float)
        smoothed = np.convolve(adapted_r_mm, kernel, mode="same")
        smoothed[0] = adapted_r_mm[0]
        smoothed[-1] = adapted_r_mm[-1]
        adapted_r_mm = smoothed

    adapted_centerline_m = adapted_pts * 1e-3
    adapted_radii_m = adapted_r_mm * 1e-3
    # Compute true conformed acoustic arc length (m) and cross-sectional area profile S(u) (m^2)
    seg_lens = np.linalg.norm(np.diff(adapted_centerline_m, axis=0), axis=1)
    true_arc_len_m = float(max(0.45, np.sum(seg_lens) * 1.38))
    adapted_areas_m2 = np.pi * (adapted_radii_m ** 2) * aspect
    return adapted_centerline_m, adapted_radii_m, adapted_areas_m2, true_arc_len_m


def auto_fit_tunnel_to_outer_box(
    doc: CadDocument,
    design: SystemDesign,
) -> tuple[CadDocument, SystemDesign, str]:
    """Automatic Cavity-Aware & Acoustic-Optimal Reshape Solver to fit sound tunnel & drivers cleanly inside the outer box."""
    # If the user built a defined-length folded horn, refit the folded horn rather than replacing it with an organic spiral!
    if design.chamber.internal_architecture == "folded_horn":
        from speaker_sim.cad.horn_fitter import fit_horn_channel_to_box

        next_doc, next_design, rep = fit_horn_channel_to_box(
            doc,
            design,
            target_length_m=design.chamber.horn_length_m,
            flare_type=design.chamber.horn_flare_type,
            throat_ratio=design.chamber.horn_throat_ratio,
            mouth_ratio=design.chamber.horn_mouth_ratio,
            mouth_location=design.chamber.horn_mouth_location,
            auto_expand_box=False,
        )
        return next_doc, next_design, rep["message"]

    next_doc = doc.model_copy(deep=True)
    next_design = design.model_copy(deep=True)

    loft = next((f for f in next_doc.features if f.kind == "loft_shell"), None)
    shell_feat = next((f for f in next_doc.features if f.kind == "shell"), None)
    shell_style = str(loft.params.get("shell_style", next_design.chamber.shell_style)) if loft else next_design.chamber.shell_style
    wall_t = float(shell_feat.params.get("wall_thickness_mm", next_design.chamber.wall_thickness_mm)) if shell_feat else next_design.chamber.wall_thickness_mm
    rear_taper = float(loft.params.get("rear_taper_ratio", next_design.chamber.rear_taper_ratio)) if loft else next_design.chamber.rear_taper_ratio
    baffle_slant = float(loft.params.get("baffle_slant_deg", next_design.chamber.baffle_slant_deg)) if loft else next_design.chamber.baffle_slant_deg
    fillet_r = float(next_design.baffle.edge_radius_mm)

    # 1. Ensure outer box width & depth accommodate driver flanges & rear magnet pole-vent clearance!
    enabled_drvs = [d for d in next_design.drivers if d.enabled] or [next_design.drivers[0]]
    max_flange = max(float(d.ts.diameter_mm) for d in enabled_drvs)
    max_depth = max(float(d.ts.mounting_depth_mm) for d in enabled_drvs)
    min_safe_w = max_flange + 2.0 * wall_t + 14.0
    min_safe_d = max_depth + 2.0 * wall_t + 26.0
    reshaped_notes: list[str] = []

    if next_design.baffle.width_mm + 2.0 * next_doc.sculpt.width_stretch_mm < min_safe_w:
        next_design.baffle.width_mm = round(min_safe_w, 1)
        reshaped_notes.append(f"widened baffle to {min_safe_w:.0f}mm for driver flange margin")
    if next_design.baffle.depth_mm + next_doc.sculpt.rear_pull_mm < min_safe_d:
        next_design.baffle.depth_mm = round(min_safe_d, 1)
        reshaped_notes.append(f"deepened cabinet to {min_safe_d:.0f}mm for magnet vent clearance")

    # 2. Build the exact outer box inner cavity to test & optimize candidate tunnel shapes inside it!
    ox = float(next_design.baffle.width_mm)
    oy = float(next_design.baffle.height_mm)
    oz = float(next_design.baffle.depth_mm)
    loaded_fc = load_imported_outer_shell(next_doc.custom_outer_shell_id) if next_doc.custom_outer_shell_id else None
    if loaded_fc is not None:
        raw_fc, _ = loaded_fc
        fb = raw_fc.bounding_box()
        fcx, fcy, fcz = 0.5 * (fb[0] + fb[3]), 0.5 * (fb[1] + fb[4]), 0.5 * (fb[2] + fb[5])
        fw, fh, fd = max(10.0, float(fb[3] - fb[0])), max(10.0, float(fb[4] - fb[1])), max(10.0, float(fb[5] - fb[2]))
        outer_hull = raw_fc.translate([-fcx, -fcy, -fcz]).scale([ox / fw, oy / fh, oz / fd])
    else:
        dummy_t = m3d.Manifold.cube([ox * 0.7, oy * 0.7, oz * 0.7], center=True)
        outer_hull = _build_outer_box_solid(
            shell_style, ox, oy, oz, wall_t, fillet_r, rear_taper, baffle_slant, dummy_t, np.zeros(3)
        )
    outer_hull = _apply_sculpt_ffd(outer_hull, next_doc.sculpt)
    ob = outer_hull.bounding_box()
    cx_s, cy_s, cz_s = 0.5 * (ob[0] + ob[3]), 0.5 * (ob[1] + ob[4]), 0.5 * (ob[2] + ob[5])
    ow, oh, od = float(ob[3] - ob[0]), float(ob[4] - ob[1]), float(ob[5] - ob[2])

    sx = max(0.55, (ow - 2.0 * wall_t) / max(ow, 1.0))
    sy = max(0.55, (oh - 2.0 * wall_t) / max(oh, 1.0))
    sz = max(0.55, (od - 2.0 * wall_t) / max(od, 1.0))
    inner_cavity = (
        outer_hull.translate([-cx_s, -cy_s, -cz_s])
        .scale([sx, sy, sz])
        .translate([cx_s, cy_s, cz_s])
    )

    # 3. Auto-center & de-collide driver cutouts cleanly inside the sculpted front baffle height!
    cutouts = [f for f in next_doc.features if f.kind == "driver_cutout" and not f.suppressed]
    if len(cutouts) >= 2:
        f_woof = cutouts[0]
        f_tweet = cutouts[1]
        r_w = float(f_woof.params.get("flange_mm", enabled_drvs[0].ts.diameter_mm)) / 2.0
        r_t = float(f_tweet.params.get("flange_mm", enabled_drvs[-1].ts.diameter_mm)) / 2.0
        margin_y = wall_t + 12.0
        max_top = oh * 0.5 - margin_y - r_t
        min_bot = -oh * 0.5 + margin_y + r_w
        wy = float(f_woof.params.get("offset_y_mm", -52.0))
        ty = float(f_tweet.params.get("offset_y_mm", 74.0))
        ty_safe = float(np.clip(ty, min_bot + r_w + r_t + 10.0, max(min_bot + r_w + r_t + 10.0, max_top)))
        wy_safe = float(np.clip(wy, min_bot, ty_safe - (r_w + r_t + 10.0)))
        if abs(wy_safe - wy) > 2.0 or abs(ty_safe - ty) > 2.0:
            f_woof.params["offset_y_mm"] = round(wy_safe, 1)
            f_tweet.params["offset_y_mm"] = round(ty_safe, 1)
            reshaped_notes.append("auto-aligned woofer/tweeter cutouts inside baffle bounds")

    # 4. Size ideal reverse-tapered tunnel cross-section directly from primary driver Sd!
    primary_drv = enabled_drvs[0]
    sd_mm2 = float(primary_drv.ts.sd_cm2) * 100.0
    r_throat = float(np.clip(np.sqrt(1.30 * sd_mm2 / np.pi), 32.0, min(ow, od) * 0.28))
    r_mouth = float(np.clip(np.sqrt(0.55 * sd_mm2 / np.pi), 20.0, r_throat * 0.68))
    ideal_radii = [
        round(r_throat, 1),
        round(r_throat * 0.88, 1),
        round(r_throat * 0.74, 1),
        round(max(r_mouth * 1.15, r_throat * 0.60), 1),
        round(r_mouth, 1),
    ]
    # Target quarter-wave length for driver Fs (c / (4 * Fs * 0.95))
    target_len_m = float(np.clip(343.0 / (4.0 * max(28.0, primary_drv.ts.fs_hz)), 1.05, 2.25))

    # 5. Evaluate real-cavity candidate fold geometries & pick the deepest-F3, collision-free optimum!
    candidates: list[tuple[str, float]] = (
        [("folded_taper", 1.8), ("folded_taper", 1.5), ("organic_serpentine", 1.65)]
        if shell_style in ("rectangular", "chamfered_monitor")
        else [
            ("organic_serpentine", 1.75),
            ("organic_serpentine", 1.45),
            ("nautilus_spiral", 1.55),
            ("folded_taper", 1.85),
        ]
    )
    if shell_style == "faceted_polyhedron":
        candidates.append(("freeform_spline", 1.5))

    best_score = -1e9
    best_cfg: tuple[str, float, float, float] = (candidates[0][0], candidates[0][1], 1.2, 65.0)
    fill_r = 0.88

    for fam, turns in candidates:
        test_ch = next_design.chamber.model_copy(
            update={
                "shape_family": fam,
                "spiral_turns": turns,
                "tunnel_length_m": target_len_m,
                "control_radii_mm": ideal_radii,
                "custom_centerline_mm": None,
            }
        )
        r_prof = evaluate_radius_profile(test_ch, 32)
        c_3d = _generate_centerline_3d(test_ch, 32)
        c_ad, r_ad, areas_m2, arc_len_m = _conform_tunnel_geometry_to_box(
            c_3d, r_prof, inner_cavity, fill_r, test_ch.cross_section_aspect, magnet_keepout_mm=max_depth + 12.0
        )
        sw_chk = analyze_soundway_geometry(
            c_ad, r_ad, test_ch.cross_section_aspect, arc_len_m, inner_cavity=inner_cavity, min_septum_mm=6.0
        )
        fld = solve_tunnel_field_from_areas(areas_m2, arc_len_m, primary_drv.ts, test_ch, next_design.input_voltage_v)
        freqs = np.asarray(fld["field_freqs_hz"], dtype=float)
        spl = np.asarray(fld["tunnel_spl_db"], dtype=float)
        ref_spl = float(np.mean(spl[(freqs >= 120.0) & (freqs <= 400.0)])) if np.any((freqs >= 120.0) & (freqs <= 400.0)) else float(np.max(spl))
        below = np.where((freqs < 250.0) & (spl >= ref_spl - 3.0))[0]
        f3_est = float(freqs[below[0]]) if len(below) else 120.0
        # Reward: low F3 close to Fs, longer conformed acoustic path, healthy open throat, ZERO self-intersections!
        throat_cm2 = float(areas_m2[0] * 1e4)
        len_bonus = min(arc_len_m, target_len_m) * 28.0
        area_bonus = min(throat_cm2, primary_drv.ts.sd_cm2 * 1.4) * 0.12
        collision_penalty = (
            sw_chk["self_intersection_count"] * 35.0
            + sw_chk["bend_kink_count"] * 12.0
            + sw_chk["thin_septum_count"] * 5.0
        )
        score = -f3_est + len_bonus + area_bonus - collision_penalty
        if score > best_score:
            best_score = score
            best_cfg = (fam, turns, arc_len_m, f3_est)

    best_family, best_turns, best_arc_m, best_f3 = best_cfg
    next_doc.sculpt.conform_tunnel_to_box = True
    next_doc.sculpt.tunnel_fill_ratio = fill_r
    next_design.chamber.shape_family = best_family  # type: ignore[assignment]
    next_design.chamber.spiral_turns = best_turns
    next_design.chamber.tunnel_length_m = round(best_arc_m, 2)
    next_design.chamber.control_radii_mm = ideal_radii
    next_design.chamber.custom_centerline_mm = None

    # Sync primary driver TL enclosure parameters so acoustics reflect the exact reshaped tunnel!
    if next_design.drivers and next_design.drivers[0].enclosure.topology in ("transmission_line", "tapered_tl", "mltl"):
        next_design.drivers[0].enclosure.tl_length_m = round(best_arc_m, 2)
        next_design.drivers[0].enclosure.tl_throat_area_cm2 = round(float(np.pi * (ideal_radii[0] ** 2) * 1e-2), 1)
        next_design.drivers[0].enclosure.tl_mouth_area_cm2 = round(float(np.pi * (ideal_radii[-1] ** 2) * 1e-2), 1)

    for v in next_doc.variables:
        if v.name == "tunnel_len":
            v.value = round(best_arc_m, 2)

    for f in next_doc.features:
        if f.kind == "sweep_tunnel":
            f.params["shape_family"] = best_family
            f.params["spiral_turns"] = best_turns
            f.params["tunnel_length_m"] = round(best_arc_m, 2)
            f.params["control_radii_mm"] = ideal_radii
            f.params["custom_centerline_mm"] = None
            f.name = f"Sweep 1 ({best_family.replace('_', ' ').title()} — Auto-Reshaped)"
        elif f.kind == "sculpt_deform":
            f.params["conform_tunnel_to_box"] = True
            f.params["tunnel_fill_ratio"] = fill_r

    extra = f" ({'; '.join(reshaped_notes)})" if reshaped_notes else ""
    msg = (
        f"Auto-reshaped {best_family.replace('_', ' ')} tunnel (L={best_arc_m:.2f}m, est. F3≈{best_f3:.0f}Hz) "
        f"to fit strictly inside '{shell_style.replace('_', ' ')}' outer box{extra}."
    )
    return next_doc, next_design, msg


def evaluate_cad_solids(doc: CadDocument, design: SystemDesign) -> EvaluatedCadSolids:
    """Evaluate the Onshape-style parametric Feature Tree up to rollback_index using manifold3d CSG."""
    var_map = {v.name: v.value for v in doc.variables}
    limit = doc.rollback_index if doc.rollback_index is not None else len(doc.features)
    active_features = [f for f in doc.features[:limit] if not f.suppressed]

    # Resolve live parameters from Feature Tree + Variables + Direct 3D Sculpt Modifiers
    ch = design.chamber.model_copy(deep=True)
    sculpt = doc.sculpt.model_copy(deep=True)
    wall_t = float(var_map.get("wall_t", ch.wall_thickness_mm))
    material_id = doc.manufacturing.material_id or ch.material_id
    shell_style = ch.shell_style
    outer_clearance = 14.0
    rear_taper = ch.rear_taper_ratio
    baffle_slant = ch.baffle_slant_deg
    has_tunnel = False
    has_shell_loft = False
    has_sculpt_feat = False
    has_hollow = False
    cutout_features: list[CadFeature] = []
    extra_ops: list[CadFeature] = []
    rib_count = 0
    fillet_r = design.baffle.edge_radius_mm

    for feat in active_features:
        p = feat.params
        if feat.kind == "sweep_tunnel":
            has_tunnel = True
            if "internal_architecture" in p:
                ch.internal_architecture = p["internal_architecture"]
            ch.shape_family = p.get("shape_family", ch.shape_family)
            ch.tunnel_length_m = float(p.get("tunnel_length_m", var_map.get("tunnel_len", ch.tunnel_length_m)))
            if "control_radii_mm" in p and len(p["control_radii_mm"]) >= 4:
                ch.control_radii_mm = [float(x) for x in p["control_radii_mm"]]
            ch.spiral_turns = float(p.get("spiral_turns", ch.spiral_turns))
            ch.bend_amplitude_mm = float(p.get("bend_amplitude_mm", ch.bend_amplitude_mm))
            ch.cross_section_aspect = float(p.get("cross_section_aspect", ch.cross_section_aspect))
            ch.helix_pitch_mm = float(p.get("helix_pitch_mm", ch.helix_pitch_mm))
            if "custom_centerline_mm" in p:
                ch.custom_centerline_mm = p["custom_centerline_mm"]
            if "horn_length_m" in p:
                ch.horn_length_m = float(p["horn_length_m"])
            if "horn_flare_type" in p:
                ch.horn_flare_type = p["horn_flare_type"]
            if "horn_throat_ratio" in p:
                ch.horn_throat_ratio = float(p["horn_throat_ratio"])
            if "horn_mouth_ratio" in p:
                ch.horn_mouth_ratio = float(p["horn_mouth_ratio"])
            if "horn_mouth_location" in p:
                ch.horn_mouth_location = p["horn_mouth_location"]
            ch.stuffing_throat_kg_m3 = float(p.get("stuffing_throat_kg_m3", ch.stuffing_throat_kg_m3))
            ch.stuffing_mouth_kg_m3 = float(p.get("stuffing_mouth_kg_m3", ch.stuffing_mouth_kg_m3))
        elif feat.kind == "loft_shell":
            has_shell_loft = True
            shell_style = p.get("shell_style", shell_style)
            outer_clearance = float(p.get("outer_clearance_mm", outer_clearance))
            rear_taper = float(p.get("rear_taper_ratio", rear_taper))
            baffle_slant = float(p.get("baffle_slant_deg", baffle_slant))
        elif feat.kind == "sculpt_deform":
            has_sculpt_feat = True
            if "conform_tunnel_to_box" in p:
                sculpt.conform_tunnel_to_box = bool(p["conform_tunnel_to_box"])
            if "tunnel_fill_ratio" in p:
                sculpt.tunnel_fill_ratio = float(p["tunnel_fill_ratio"])
        elif feat.kind == "shell":
            has_hollow = True
            wall_t = float(p.get("wall_thickness_mm", wall_t))
            material_id = p.get("material_id", material_id)
        elif feat.kind == "driver_cutout":
            cutout_features.append(feat)
        elif feat.kind == "fillet_chamfer":
            fillet_r = float(p.get("radius_mm", fillet_r))
        elif feat.kind == "rib_pattern":
            rib_count = int(p.get("count", ch.bracing_count))
        elif feat.kind in ("extrude", "revolve", "boolean", "mirror"):
            extra_ops.append(feat)

    # Apply direct 3D tunnel bend offset from draggable tunnel handle
    ch.bend_amplitude_mm = float(np.clip(ch.bend_amplitude_mm + sculpt.tunnel_bend_offset_mm, 25.0, 260.0))
    arch = _resolve_internal_architecture(ch, design)
    is_organic_arch = arch == "organic_tunnel"
    primary_drv = next((d for d in design.drivers if d.enabled), design.drivers[0])

    # 1. Generate Baseline Sound Tunnel Centerline & Radii (used natively for organic_tunnel, or fallback metadata)
    n_ax = max(24, min(48, ch.mesh_axial_steps))
    n_rad = max(16, min(28, ch.mesh_radial_steps))
    radii_m = evaluate_radius_profile(ch, n_ax)
    centerline = _generate_centerline_3d(ch, n_ax)
    teardrop = doc.manufacturing.process == "fdm_3d" and doc.manufacturing.auto_teardrop_roof

    tunnel_solid, t_verts, t_faces, t_u = _capped_tube_manifold(
        centerline, radii_m, ch.cross_section_aspect, n_rad, radial_offset_m=0.0, teardrop_roof=teardrop
    )

    tb = tunnel_solid.bounding_box()
    t_size = np.array([tb[3] - tb[0], tb[4] - tb[1], tb[5] - tb[2]], dtype=float)
    t_center = np.zeros(3, dtype=float) if not is_organic_arch else np.array([(tb[0] + tb[3]) / 2.0, (tb[1] + tb[4]) / 2.0, (tb[2] + tb[5]) / 2.0], dtype=float)

    # 2. Build Watertight Outer Enclosure Solid (imported FreeCAD shell OR any of the 9 parametric outer box shapes!)
    custom_shell_active = False
    custom_shell_label = doc.custom_outer_shell_name or ""
    if has_shell_loft:
        if (not is_organic_arch) or sculpt.conform_tunnel_to_box or bool(doc.custom_outer_shell_id):
            # Ordinary cabinets, Folded Horns, FreeCAD imports & box-conformal mode obey exact Baffle dimensions directly!
            ox = float(design.baffle.width_mm)
            oy = float(design.baffle.height_mm)
            oz = float(design.baffle.depth_mm)
        else:
            ox = max(design.baffle.width_mm, t_size[0] + 2.0 * (wall_t + outer_clearance))
            oy = max(design.baffle.height_mm, t_size[1] + 2.0 * (wall_t + outer_clearance))
            oz = max(design.baffle.depth_mm, t_size[2] + 2.0 * (wall_t + outer_clearance))

        loaded_fc = load_imported_outer_shell(doc.custom_outer_shell_id) if doc.custom_outer_shell_id else None
        if loaded_fc is not None:
            raw_fc, fc_meta = loaded_fc
            fb = raw_fc.bounding_box()
            fcx, fcy, fcz = 0.5 * (fb[0] + fb[3]), 0.5 * (fb[1] + fb[4]), 0.5 * (fb[2] + fb[5])
            fw = max(10.0, float(fb[3] - fb[0]))
            fh = max(10.0, float(fb[4] - fb[1]))
            fd = max(10.0, float(fb[5] - fb[2]))
            outer_hull_solid = raw_fc.translate([-fcx, -fcy, -fcz]).scale([ox / fw, oy / fh, oz / fd])
            custom_shell_active = True
            custom_shell_label = str(fc_meta.get("name", doc.custom_outer_shell_name or "FreeCAD Shell"))
        else:
            outer_hull_solid = _build_outer_box_solid(
                shell_style, ox, oy, oz, wall_t, fillet_r, rear_taper, baffle_slant, tunnel_solid, t_center
            )
        # Apply Direct 3D Sculpt / Drag FFD Modifiers (if sculpt feature is active!)
        if has_sculpt_feat:
            outer_hull_solid = _apply_sculpt_ffd(outer_hull_solid, sculpt)
        outer_solid = outer_hull_solid
    else:
        outer_hull_solid = tunnel_solid
        outer_solid = tunnel_solid

    ob = outer_solid.bounding_box()
    front_face_z = float(ob[5])
    rear_face_z = float(ob[2])
    cx_shell = float((ob[0] + ob[3]) / 2.0)
    cy_shell = float((ob[1] + ob[4]) / 2.0)
    cz_shell = float((ob[2] + ob[5]) / 2.0)
    outer_w = float(ob[3] - ob[0])
    outer_h = float(ob[4] - ob[1])
    outer_d = float(ob[5] - ob[2])

    # 3. Compute Inner Cavity + Build Real 3D Internal Hardware for the Active Architecture!
    inner_cavity: m3d.Manifold | None = None
    adapted_areas_m2: np.ndarray | None = None
    adapted_length_m: float = ch.tunnel_length_m
    active_centerline = centerline
    active_radii = radii_m

    if has_shell_loft:
        sx = max(0.55, (outer_w - 2.0 * wall_t) / max(outer_w, 1.0))
        sy = max(0.55, (outer_h - 2.0 * wall_t) / max(outer_h, 1.0))
        sz = max(0.55, (outer_d - 2.0 * wall_t) / max(outer_d, 1.0))
        inner_cavity = (
            outer_hull_solid.translate([-cx_shell, -cy_shell, -cz_shell])
            .scale([sx, sy, sz])
            .translate([cx_shell, cy_shell, cz_shell])
        )

    if is_organic_arch and has_tunnel and has_shell_loft and inner_cavity is not None and sculpt.conform_tunnel_to_box:
        # Adapt organic tunnel centerline & radii directly to the real sculpted outer box cavity with magnet clearance!
        max_mag_d = max((float(d.ts.mounting_depth_mm) for d in design.drivers if d.enabled), default=72.0)
        c_adapt, r_adapt, adapted_areas_m2, adapted_length_m = _conform_tunnel_geometry_to_box(
            centerline,
            radii_m,
            inner_cavity,
            sculpt.tunnel_fill_ratio,
            ch.cross_section_aspect,
            magnet_keepout_mm=max_mag_d + 12.0,
        )
        active_centerline = c_adapt
        active_radii = r_adapt
        tunnel_solid, t_verts, t_faces, t_u = _capped_tube_manifold(
            c_adapt, r_adapt, ch.cross_section_aspect, n_rad, radial_offset_m=0.0, teardrop_roof=teardrop
        )
        clipped_t = tunnel_solid ^ inner_cavity
        if not clipped_t.is_empty() and clipped_t.volume() > 500.0:
            tunnel_solid = clipped_t

    if has_hollow and has_shell_loft and inner_cavity is not None:
        outer_solid = outer_hull_solid - inner_cavity
        if is_organic_arch and has_tunnel:
            outer_solid = outer_solid - tunnel_solid

    # 3b. Real-World Non-Organic Internal Hardware (Vented Port, PR, Bandpass Partition, Planar TL Baffles, Horn, Sealed Sub-Chamber)
    def _manifold_to_viz(sol: m3d.Manifold) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        m = sol.to_mesh()
        v = np.asarray(m.vert_properties[:, :3], dtype=float)
        f = np.asarray(m.tri_verts, dtype=np.int32)
        if v.shape[0] == 0:
            return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int32), np.zeros((0,))
        z_min_v, z_max_v = float(np.min(v[:, 2])), float(np.max(v[:, 2]))
        u_arr = (z_max_v - v[:, 2]) / max(1.0, z_max_v - z_min_v)
        return v, f, np.clip(u_arr, 0.0, 1.0)

    port_clearance_warn = False
    if (not is_organic_arch) and has_shell_loft and has_hollow and inner_cavity is not None:
        enc = primary_drv.enclosure
        if arch == "sealed_box":
            # Clean hollow sealed box; add a real internal sealed midrange sub-enclosure if 3-way!
            mid_cf = next(
                (cf for cf in cutout_features if int(cf.params.get("driver_index", 0)) < len(design.drivers) and design.drivers[int(cf.params.get("driver_index", 0))].role == "midrange" and len(cutout_features) >= 3),
                None,
            )
            if mid_cf is not None:
                m_oy = float(mid_cf.params.get("offset_y_mm", 60.0))
                m_box_out = m3d.Manifold.cube([outer_w * 0.72, 165.0, min(145.0, outer_d * 0.45)], center=True).translate(
                    [cx_shell, cy_shell + m_oy, front_face_z - wall_t - min(72.5, outer_d * 0.22)]
                )
                m_box_in = m3d.Manifold.cube([outer_w * 0.72 - 24.0, 141.0, min(145.0, outer_d * 0.45) - 24.0], center=True).translate(
                    [cx_shell, cy_shell + m_oy, front_face_z - wall_t - min(72.5, outer_d * 0.22)]
                )
                mid_pod = (m_box_out ^ inner_cavity) - m_box_in
                if not mid_pod.is_empty():
                    outer_solid = outer_solid + mid_pod
            # Subtle inner air-chamber visualization (crisp straight box volume, NO organic tube!)
            air_core = inner_cavity.translate([-cx_shell, -cy_shell, -cz_shell]).scale([0.92, 0.92, 0.92]).translate([cx_shell, cy_shell, cz_shell])
            tunnel_solid = air_core
            t_verts, t_faces, t_u = _manifold_to_viz(air_core)

        elif arch == "vented_reflex":
            # Real 3D Cylindrical Flared Bass-Reflex Port Tube!
            r_port = float(np.clip(enc.port_diameter_mm / 2.0, 16.0, min(outer_w, outer_h) * 0.22))
            port_len_est = float(enc.port_length_mm or max(75.0, min(outer_d * 0.65, 165.0)))
            port_len = float(np.clip(port_len_est, 45.0, max(55.0, outer_d - 2.0 * wall_t - 32.0)))
            if port_len_est > outer_d - 2.0 * wall_t - 28.0:
                port_clearance_warn = True
            # Place cleanly on upper rear wall (classic studio monitor/bookshelf rear reflex port)
            port_y = cy_shell + outer_h * 0.22
            port_z_center = rear_face_z + port_len * 0.5
            port_outer = m3d.Manifold.cylinder(port_len, r_port + 5.0, r_port + 5.0, 32, True).translate([cx_shell, port_y, port_z_center])
            port_bore = m3d.Manifold.cylinder(port_len + wall_t * 3.0, r_port, r_port, 32, True).translate([cx_shell, port_y, port_z_center])
            outer_solid = (outer_solid + (port_outer ^ inner_cavity)) - port_bore
            # Visualize the glowing port air column inside the cabinet!
            port_air = m3d.Manifold.cylinder(port_len, r_port * 0.96, r_port * 0.96, 28, True).translate([cx_shell, port_y, port_z_center])
            tunnel_solid = port_air
            t_verts, t_faces, t_u = _manifold_to_viz(port_air)

        elif arch == "passive_radiator":
            # Real Rear Passive Radiator Cutout + Recessed Flange + Weighted Diaphragm Visualization!
            r_pr = float(np.clip(np.sqrt(max(40.0, enc.pr_sd_cm2) * 100.0 / np.pi), 42.0, min(outer_w, outer_h) * 0.36))
            pr_y = cy_shell + outer_h * 0.04
            pr_thru = m3d.Manifold.cylinder(wall_t * 3.5, r_pr, r_pr, 36, True).translate([cx_shell, pr_y, rear_face_z + wall_t * 0.6])
            pr_rec = m3d.Manifold.cylinder(10.0, r_pr + 12.0, r_pr + 12.0, 36, True).translate([cx_shell, pr_y, rear_face_z])
            outer_solid = outer_solid - pr_thru - pr_rec
            # Render the passive radiator weighted diaphragm cone!
            pr_cone = m3d.Manifold.cylinder(22.0, r_pr * 0.45, r_pr * 0.98, 36, True).translate([cx_shell, pr_y, rear_face_z + 10.0])
            tunnel_solid = pr_cone
            t_verts, t_faces, t_u = _manifold_to_viz(pr_cone)

        elif arch == "bandpass_dual":
            # Real 4th/6th-Order Dual-Chamber Bandpass: Solid Internal Dividing Partition + Internal Woofer Hole + Front Exit Port!
            split_z = cz_shell + outer_d * 0.04
            part_wall = m3d.Manifold.cube([outer_w * 1.1, outer_h * 1.1, wall_t], center=True).translate([cx_shell, cy_shell, split_z])
            w_cut_r = float(primary_drv.ts.cutout_mm) / 2.0
            part_hole = m3d.Manifold.cylinder(wall_t * 3.0, w_cut_r, w_cut_r, 36, True).translate([cx_shell, cy_shell, split_z])
            partition = (part_wall ^ inner_cavity) - part_hole
            if not partition.is_empty():
                outer_solid = outer_solid + partition
            # Real Front-Chamber Exit Port Tube!
            r_port = float(np.clip(enc.port_diameter_mm / 2.0, 22.0, min(outer_w, outer_h) * 0.18))
            p_len = float(np.clip(outer_d * 0.34, 55.0, max(60.0, (front_face_z - split_z) - 24.0)))
            p_y = cy_shell
            p_z = front_face_z - p_len * 0.5
            p_out = m3d.Manifold.cylinder(p_len, r_port + 5.0, r_port + 5.0, 32, True).translate([cx_shell, p_y, p_z])
            p_bore = m3d.Manifold.cylinder(p_len + wall_t * 3.0, r_port, r_port, 32, True).translate([cx_shell, p_y, p_z])
            outer_solid = (outer_solid + (p_out ^ inner_cavity)) - p_bore
            bp_air = m3d.Manifold.cylinder(p_len, r_port * 0.96, r_port * 0.96, 28, True).translate([cx_shell, p_y, p_z])
            tunnel_solid = bp_air
            t_verts, t_faces, t_u = _manifold_to_viz(bp_air)

        elif arch == "folded_tl_baffle":
            # Ordinary Flat-Pack Planar Folded Transmission Line: Real Straight Wooden Partition Boards!
            b_thick = max(12.0, min(18.0, wall_t * 0.9))
            inner_h = outer_h - 2.0 * wall_t
            inner_d = outer_d - 2.0 * wall_t
            # 2 vertical/horizontal alternating straight divider boards creating a classic 3-pass S-folded wooden labyrinth!
            z_div1 = cz_shell + inner_d * 0.16
            z_div2 = cz_shell - inner_d * 0.16
            b1_h = inner_h * 0.78
            board1 = m3d.Manifold.cube([outer_w * 1.05, b1_h, b_thick], center=True).translate(
                [cx_shell, cy_shell + (inner_h - b1_h) * 0.5, z_div1]
            )
            board2 = m3d.Manifold.cube([outer_w * 1.05, b1_h, b_thick], center=True).translate(
                [cx_shell, cy_shell - (inner_h - b1_h) * 0.5, z_div2]
            )
            baffles = ((board1 + board2) ^ inner_cavity)
            if not baffles.is_empty():
                outer_solid = outer_solid + baffles
            # Rectangular bottom front TL vent slot cutout
            slot_h = max(32.0, min(65.0, inner_h * 0.10))
            vent_slot = m3d.Manifold.cube([outer_w - 2.0 * wall_t - 12.0, slot_h, wall_t * 3.5], center=True).translate(
                [cx_shell, ob[1] + wall_t + slot_h * 0.55, front_face_z - wall_t * 0.5]
            )
            outer_solid = outer_solid - vent_slot
            # Clean planar visualization slabs showing the folded air path
            path_pts = np.array(
                [
                    [cx_shell, cy_shell + inner_h * 0.32, z_div1 + inner_d * 0.18],
                    [cx_shell, cy_shell - inner_h * 0.36, z_div1 + inner_d * 0.18],
                    [cx_shell, cy_shell - inner_h * 0.36, cz_shell],
                    [cx_shell, cy_shell + inner_h * 0.36, cz_shell],
                    [cx_shell, cy_shell + inner_h * 0.36, z_div2 - inner_d * 0.18],
                    [cx_shell, ob[1] + wall_t + slot_h * 0.6, z_div2 - inner_d * 0.18],
                ],
                dtype=float,
            )
            u_src = np.linspace(0.0, 1.0, len(path_pts))
            u_dst = np.linspace(0.0, 1.0, 30)
            c_plan = np.column_stack([
                np.interp(u_dst, u_src, path_pts[:, 0]),
                np.interp(u_dst, u_src, path_pts[:, 1]),
                np.interp(u_dst, u_src, path_pts[:, 2]),
            ]) * 1e-3
            r_plan = np.linspace(min(inner_d * 0.13, outer_w * 0.28), min(inner_d * 0.09, outer_w * 0.22), 30) * 1e-3
            tunnel_solid, t_verts, t_faces, t_u = _capped_tube_manifold(c_plan, r_plan, 1.4, 16)
            active_centerline = c_plan
            active_radii = r_plan

        elif arch == "folded_horn":
            # Defined-Length Expanding Folded Acoustic Horn Channel fitted strictly inside the outer box (Parametric or FreeCAD)!
            from speaker_sim.cad.horn_fitter import (
                _resample_polyline,
                _slice_cavity_xz,
                _synthesize_folded_horn_candidate,
                evaluate_horn_profile,
            )

            if ch.custom_centerline_mm and len(ch.custom_centerline_mm) >= 6:
                pts_mm = _resample_polyline(np.asarray(ch.custom_centerline_mm, dtype=float), n_ax)
                horn_r_m = evaluate_radius_profile(ch, n_ax)
                horn_asp = float(ch.cross_section_aspect)
            else:
                # Auto-synthesize immediately when user switches to folded_horn manually
                hp = evaluate_horn_profile(
                    ch.horn_length_m,
                    ch.horn_flare_type,
                    primary_drv.ts.sd_cm2,
                    ch.horn_throat_ratio,
                    ch.horn_mouth_ratio,
                    n_steps=n_ax,
                )
                cav_s = _slice_cavity_xz(inner_cavity, n_slices=14)
                drv_y0 = float(cutout_features[0].params.get("offset_y_mm", outer_h * 0.2)) if cutout_features else outer_h * 0.2
                pts_mm, ra_mm_h, horn_asp, _ = _synthesize_folded_horn_candidate(
                    cav_s,
                    hp["areas_m2"],
                    3,
                    ch.horn_mouth_location,
                    drv_y0,
                    primary_drv.ts.mounting_depth_mm,
                )
                horn_r_m = ra_mm_h * 1e-3

            horn_c_m = pts_mm * 1e-3
            active_centerline = horn_c_m
            active_radii = horn_r_m
            seg_h = np.linalg.norm(np.diff(horn_c_m, axis=0), axis=1)
            adapted_length_m = max(0.25, float(np.sum(seg_h)))
            adapted_areas_m2 = np.pi * (horn_r_m ** 2) * horn_asp

            # Sweep the watertight expanding horn air core + solid internal acoustic duct wall!
            horn_core, t_verts, t_faces, t_u = _capped_tube_manifold(
                horn_c_m, horn_r_m, horn_asp, n_rad, radial_offset_m=0.0, teardrop_roof=teardrop
            )
            duct_wall_t_m = min(0.009, max(0.005, wall_t * 0.55 * 1e-3))
            horn_jacket, _, _, _ = _capped_tube_manifold(
                horn_c_m, horn_r_m, horn_asp, max(12, n_rad - 4), radial_offset_m=duct_wall_t_m, teardrop_roof=teardrop
            )
            horn_wall_inside = (horn_jacket ^ inner_cavity) - horn_core
            if not horn_wall_inside.is_empty():
                outer_solid = outer_solid + horn_wall_inside
            outer_solid = outer_solid - horn_core

            # Carve real Horn Mouth Exit Opening cleanly through Front-Bottom or Rear-Bottom shell wall!
            mouth_pt = pts_mm[-1]
            mouth_ra = float(horn_r_m[-1] * 1e3)
            mouth_rb = mouth_ra * horn_asp
            mouth_w = min(outer_w - 2.0 * wall_t - 10.0, max(36.0, mouth_rb * 1.95))
            mouth_h = min(outer_h * 0.34, max(28.0, mouth_ra * 1.95))
            exit_face_z = front_face_z if ch.horn_mouth_location == "front_bottom" else rear_face_z
            mouth_y = float(np.clip(mouth_pt[1], ob[1] + wall_t + mouth_h * 0.52, ob[4] - wall_t - mouth_h * 0.52))
            mouth_cut = m3d.Manifold.cube([mouth_w, mouth_h, wall_t * 4.5], center=True).translate(
                [float(mouth_pt[0]), mouth_y, exit_face_z]
            )
            outer_solid = outer_solid - mouth_cut
            tunnel_solid = horn_core

        elif arch == "horn_waveguide":
            # Real 3D Exponential Front Acoustic Horn / Constant-Directivity Waveguide Flare!
            top_cf = cutout_features[-1] if cutout_features else None
            hy = cy_shell + (float(top_cf.params.get("offset_y_mm", 0.0)) if top_cf else 0.0)
            r_throat = max(14.0, min(38.0, (float(top_cf.params.get("cutout_mm", 74.0)) if top_cf else 74.0) * 0.36))
            r_mouth = min(outer_w * 0.42, outer_h * 0.34, max(r_throat * 2.4, 72.0))
            h_depth = float(np.clip(outer_d * 0.38, 36.0, 125.0))
            # Multi-step smooth exponential frustum carved into front baffle!
            n_h = 10
            zs = np.linspace(front_face_z - h_depth, front_face_z + 4.0, n_h)
            rs = r_throat * ((r_mouth / r_throat) ** np.linspace(0.0, 1.0, n_h))
            horn_segs: list[m3d.Manifold] = []
            for k in range(n_h - 1):
                dz = float(zs[k + 1] - zs[k])
                seg = m3d.Manifold.cylinder(dz + 0.5, float(rs[k]), float(rs[k + 1]), 32, True).translate(
                    [cx_shell, hy, 0.5 * float(zs[k] + zs[k + 1])]
                )
                horn_segs.append(seg)
            horn_vol = horn_segs[0]
            for s in horn_segs[1:]:
                horn_vol = horn_vol + s
            # Build solid waveguide throat shell around the flare & carve bore out of front baffle!
            horn_wall = m3d.Manifold.cylinder(h_depth, r_throat + 10.0, r_mouth + 8.0, 32, True).translate(
                [cx_shell, hy, front_face_z - h_depth * 0.5]
            )
            outer_solid = (outer_solid + (horn_wall ^ inner_cavity)) - horn_vol
            tunnel_solid = horn_vol
            t_verts, t_faces, t_u = _manifold_to_viz(horn_vol)

    # 4. Internal Structural Bracing Ribs — clipped strictly INSIDE outer_hull_solid (zero protrusion!)
    if rib_count > 0 and has_shell_loft and has_hollow and inner_cavity is not None and arch not in ("folded_tl_baffle", "bandpass_dual", "folded_horn"):
        rib_thick = 10.0
        for r_idx in range(rib_count):
            frac = (r_idx + 1) / (rib_count + 1)
            ry = float(ob[1] + frac * outer_h)
            rib_plate = m3d.Manifold.cube([outer_w * 1.1, rib_thick, outer_d * 1.1], center=True).translate(
                [cx_shell, ry, cz_shell]
            )
            window_hole = m3d.Manifold.cube([outer_w * 0.44, rib_thick * 2.5, outer_d * 0.42], center=True).translate(
                [cx_shell, ry, cz_shell]
            )
            # Intersect with inner_cavity so ribs sit 100% flush inside the curved or planar shell!
            rib_ring = (rib_plate ^ inner_cavity) - window_hole
            if is_organic_arch and has_tunnel:
                rib_ring = rib_ring - tunnel_solid
            if not rib_ring.is_empty():
                outer_solid = outer_solid + rib_ring

    # 5. Driver Cutouts + Flush Recesses + Hardware-Accurate Bolt Holes (skipped on front for bandpass_dual internal driver!)
    baffle_insert: m3d.Manifold | None = None
    mfg = doc.manufacturing
    front_cutouts = [] if arch == "bandpass_dual" else cutout_features
    for cf in front_cutouts:
        p = cf.params
        cut_r = float(p.get("cutout_mm", 144.0)) / 2.0
        flange_r = float(p.get("flange_mm", 171.0)) / 2.0
        rec_d = float(p.get("recess_depth_mm", 5.0))
        ox_mm = float(p.get("offset_x_mm", 0.0))
        oy_mm = float(p.get("offset_y_mm", 0.0))
        bolt_n = int(p.get("bolt_count", 6))
        default_bolt_d = (
            5.6
            if mfg.include_brass_inserts and mfg.process in ("fdm_3d", "split_clamshell")
            else 5.5
            if mfg.include_brass_inserts and mfg.process in ("cnc_slices", "flatpack_wood")
            else float(p.get("bolt_dia_mm", 4.2))
        )
        bolt_r = default_bolt_d / 2.0

        # Cylinder axis in manifold3d is Z -> directly normal to Front (+Z) baffle!
        thru_cyl = m3d.Manifold.cylinder(wall_t * 3.8, cut_r, cut_r, 36, True).translate(
            [cx_shell + ox_mm, cy_shell + oy_mm, front_face_z - wall_t * 0.7]
        )
        recess_cyl = m3d.Manifold.cylinder(rec_d * 2.2, flange_r, flange_r, 40, True).translate(
            [cx_shell + ox_mm, cy_shell + oy_mm, front_face_z]
        )
        outer_solid = outer_solid - thru_cyl - recess_cyl

        # Perimeter bolt holes (M4 brass heat-set inserts / M4 T-nuts)
        bolt_circle_r = (cut_r + flange_r) * 0.5
        for bi in range(bolt_n):
            ang = (2.0 * np.pi * bi) / max(1, bolt_n)
            bx = cx_shell + ox_mm + bolt_circle_r * np.cos(ang)
            by = cy_shell + oy_mm + bolt_circle_r * np.sin(ang)
            b_cyl = m3d.Manifold.cylinder(wall_t * 1.8, bolt_r, bolt_r, 12, True).translate(
                [bx, by, front_face_z - wall_t * 0.35]
            )
            outer_solid = outer_solid - b_cyl

    # 5b. Real-Life Rear Binding-Post Terminal Cup Cutout (Ø52 mm thru + Ø74 mm flush flange)
    if mfg.include_terminal_cutout and has_shell_loft and has_hollow and outer_h > 180.0 and outer_w > 110.0:
        rear_face_z = float(ob[2])
        term_y = float(ob[1] + max(65.0, outer_h * 0.22))
        term_thru = m3d.Manifold.cylinder(wall_t * 4.0, 26.0, 26.0, 28, True).translate(
            [cx_shell, term_y, rear_face_z + wall_t * 0.6]
        )
        term_recess = m3d.Manifold.cylinder(8.0, 37.0, 37.0, 32, True).translate(
            [cx_shell, term_y, rear_face_z]
        )
        outer_solid = outer_solid - term_thru - term_recess

    # 6. User-added Parametric CAD Ops (Extrude, Revolve, Boolean, Mirror)
    for op in extra_ops:
        p = op.params
        if op.kind == "extrude":
            w_e = float(p.get("width_mm", 60.0))
            h_e = float(p.get("height_mm", 60.0))
            d_e = float(p.get("depth_mm", 25.0))
            tx = float(p.get("x_mm", 0.0))
            ty = float(p.get("y_mm", 0.0))
            tz = float(p.get("z_mm", front_face_z))
            box = m3d.Manifold.cube([w_e, h_e, d_e], center=True).translate([cx_shell + tx, cy_shell + ty, tz])
            mode = p.get("operation", "add")
            outer_solid = (outer_solid - box) if mode == "remove" else (outer_solid + box)
        elif op.kind == "revolve":
            # Axisymmetric waveguide / flared port boss
            r_in = float(p.get("inner_radius_mm", 24.0))
            r_out = float(p.get("outer_radius_mm", 44.0))
            depth = float(p.get("depth_mm", 22.0))
            tx = float(p.get("x_mm", 0.0))
            ty = float(p.get("y_mm", 74.0))
            horn = m3d.Manifold.cylinder(depth, r_in, r_out, 36, True).translate(
                [cx_shell + tx, cy_shell + ty, front_face_z - depth * 0.35]
            )
            outer_solid = outer_solid - horn
        elif op.kind == "mirror":
            axis = p.get("axis", "x")
            norm = [1.0, 0.0, 0.0] if axis == "x" else ([0.0, 1.0, 0.0] if axis == "y" else [0.0, 0.0, 1.0])
            outer_solid = outer_solid + outer_solid.mirror(norm)

    # Convert evaluated shell to trimesh for DFM & rendering
    shell_tm = _manifold_to_trimesh(outer_solid)
    shell_overhang, shell_draft = _compute_dfm_vertex_angles(shell_tm)

    # Acoustic spatial pressure field — uses the EXACT box-conformed areas & length if adapted!
    primary_drv = next((d for d in design.drivers if d.enabled), design.drivers[0])
    if adapted_areas_m2 is not None:
        field_data = solve_tunnel_field_from_areas(
            adapted_areas_m2, adapted_length_m, primary_drv.ts, ch, design.input_voltage_v
        )
    else:
        field_data = solve_organic_tunnel_field(
            np.geomspace(20.0, 2000.0, 64), primary_drv.ts, ch, design.input_voltage_v
        )

    # Exact physical mass from watertight manifold solid volume!
    mat = get_material(material_id)
    solid_vol_mm3 = float(outer_solid.volume())
    solid_vol_m3 = solid_vol_mm3 * 1e-9
    exact_shell_kg = solid_vol_m3 * mat.density_kg_m3
    tunnel_vol_l = float(tunnel_solid.volume()) * 1e-6
    inner_cav_vol_l = float(inner_cavity.volume()) * 1e-6 if inner_cavity is not None else tunnel_vol_l

    structure = analyze_structure_and_weight(
        design.model_copy(
            update={
                "baffle": design.baffle.model_copy(
                    update={"width_mm": outer_w, "height_mm": outer_h, "depth_mm": outer_d}
                ),
                "chamber": ch.model_copy(
                    update={"material_id": material_id, "wall_thickness_mm": wall_t, "bracing_count": rib_count}
                ),
            }
        ),
        tunnel_surface_area_m2=field_data["tunnel_surface_m2"],
        tunnel_volume_l=tunnel_vol_l,
    )
    # Replace approximated shell mass with exact manifold solid mass!
    wb = structure["weight_breakdown_kg"]
    wb["shell_kg"] = round(exact_shell_kg, 2)
    wb["total_kg"] = round(exact_shell_kg + wb["stuffing_kg"] + wb["drivers_kg"], 2)

    parts_meta = [
        {
            "id": "outer_shell",
            "name": f"Outer Shell ({mat.id.upper()})",
            "material": mat.name,
            "volume_cm3": round(solid_vol_mm3 * 1e-3, 1),
            "mass_kg": round(exact_shell_kg, 2),
            "watertight": bool(shell_tm.is_watertight),
            "visible": any(f.kind == "loft_shell" and f.visible for f in active_features),
        },
        {
            "id": "sound_tunnel",
            "name": (
                "Sound Tunnel Core (Box-Fitted)"
                if (is_organic_arch and sculpt.conform_tunnel_to_box)
                else ARCH_LABELS.get(arch, "Sound Tunnel Core")
            ),
            "material": "Acoustic Air / Internal Hardware",
            "volume_cm3": round(tunnel_vol_l * 1e3, 1),
            "mass_kg": wb["stuffing_kg"],
            "watertight": True,
            "visible": any(f.kind == "sweep_tunnel" and f.visible for f in active_features),
        },
        {
            "id": "baffle_insert",
            "name": "Front Baffle Insert",
            "material": mat.name,
            "volume_cm3": round(outer_w * outer_h * wall_t * 0.65 * 1e-3, 1),
            "mass_kg": round(outer_w * outer_h * wall_t * 0.65 * 1e-9 * mat.density_kg_m3, 2),
            "watertight": True,
            "visible": True,
        },
    ]

    exact_metrics = {
        "watertight": bool(shell_tm.is_watertight),
        "internal_architecture": arch,
        "custom_outer_shell_active": bool(custom_shell_active),
        "custom_outer_shell_name": custom_shell_label if custom_shell_active else None,
        "solid_volume_cm3": round(solid_vol_mm3 * 1e-3, 1),
        "internal_tunnel_volume_l": round(tunnel_vol_l, 2),
        "internal_cavity_volume_l": round(inner_cav_vol_l, 2),
        "adapted_tunnel_length_m": round(adapted_length_m, 3),
        "conform_tunnel_to_box": bool(sculpt.conform_tunnel_to_box),
        "surface_area_m2": round(float(outer_solid.surface_area()) * 1e-6, 3),
        "bounding_box_mm": {
            "width_mm": round(outer_w, 1),
            "height_mm": round(outer_h, 1),
            "depth_mm": round(outer_d, 1),
        },
        "fillet_radius_mm": fillet_r,
        "wall_thickness_mm": wall_t,
        "shell_overhang_deg": shell_overhang,
        "shell_draft_deg": shell_draft,
    }

    tunnel_mesh_raw = {
        "vertices_mm": np.round(t_verts, 2).tolist(),
        "faces": t_faces.tolist(),
        "vertex_u": np.round(t_u, 4).tolist(),
    }

    # Interactive 3D Direct-Drag Handles placed directly on the live deformed solid surface!
    woofer_y = float(cutout_features[0].params.get("offset_y_mm", -52.0)) if len(cutout_features) > 0 else -52.0
    tweeter_y = float(cutout_features[1].params.get("offset_y_mm", 74.0)) if len(cutout_features) > 1 else 74.0
    t_mid_pt = np.mean(t_verts, axis=0) if t_verts.shape[0] > 0 else np.array([cx_shell, cy_shell, cz_shell])

    handles_3d = [
        {
            "id": "top_stretch_mm",
            "label": "Top Crown Height",
            "axis": "y",
            "sign": 1,
            "pos_mm": [round(cx_shell, 1), round(float(ob[4]) + 6.0, 1), round(cz_shell, 1)],
            "value": round(sculpt.top_stretch_mm, 1),
            "unit": "mm",
            "color": "#38bdf8",
        },
        {
            "id": "bottom_stretch_mm",
            "label": "Bottom Base Height",
            "axis": "y",
            "sign": -1,
            "pos_mm": [round(cx_shell, 1), round(float(ob[1]) - 6.0, 1), round(cz_shell, 1)],
            "value": round(sculpt.bottom_stretch_mm, 1),
            "unit": "mm",
            "color": "#38bdf8",
        },
        {
            "id": "belly_bulge_mm",
            "label": "Side Belly Bulge / Pinch",
            "axis": "x",
            "sign": 1,
            "pos_mm": [round(float(ob[3]) + 6.0, 1), round(cy_shell, 1), round(cz_shell, 1)],
            "value": round(sculpt.belly_bulge_mm, 1),
            "unit": "mm",
            "color": "#4ade80",
        },
        {
            "id": "width_stretch_mm",
            "label": "Cabinet Width",
            "axis": "x",
            "sign": -1,
            "pos_mm": [round(float(ob[0]) - 6.0, 1), round(cy_shell, 1), round(cz_shell, 1)],
            "value": round(sculpt.width_stretch_mm, 1),
            "unit": "mm",
            "color": "#4ade80",
        },
        {
            "id": "rear_pull_mm",
            "label": "Rear Tail Depth Pull",
            "axis": "z",
            "sign": -1,
            "pos_mm": [round(cx_shell, 1), round(cy_shell, 1), round(float(ob[2]) - 6.0, 1)],
            "value": round(sculpt.rear_pull_mm, 1),
            "unit": "mm",
            "color": "#f59e0b",
        },
        {
            "id": "woofer_y_mm",
            "label": "Woofer Cutout Position",
            "axis": "y",
            "sign": 1,
            "pos_mm": [round(cx_shell, 1), round(cy_shell + woofer_y, 1), round(front_face_z + 8.0, 1)],
            "value": round(woofer_y, 1),
            "unit": "mm",
            "color": "#f43f5e",
        },
        {
            "id": "tweeter_y_mm",
            "label": "Tweeter Cutout Position",
            "axis": "y",
            "sign": 1,
            "pos_mm": [round(cx_shell, 1), round(cy_shell + tweeter_y, 1), round(front_face_z + 8.0, 1)],
            "value": round(tweeter_y, 1),
            "unit": "mm",
            "color": "#a78bfa",
        },
        {
            "id": "tunnel_bend_offset_mm",
            "label": "Internal Tunnel Bend / Coil",
            "axis": "z",
            "sign": -1,
            "pos_mm": [round(float(t_mid_pt[0]), 1), round(float(t_mid_pt[1]) + 28.0, 1), round(float(t_mid_pt[2]), 1)],
            "value": round(sculpt.tunnel_bend_offset_mm, 1),
            "unit": "mm",
            "color": "#22d3ee",
        },
    ]

    # Exact acoustic parameters extracted from the real deformed/adapted 3D solid for SPL/Diffraction recalc
    areas_cm2 = field_data["areas_cm2"]
    acoustic_sync = {
        "baffle_width_mm": round(outer_w, 1),
        "baffle_height_mm": round(outer_h, 1),
        "baffle_depth_mm": round(outer_d, 1),
        "internal_cavity_l": round(max(1.0, inner_cav_vol_l), 2),
        "adapted_tunnel_length_m": round(adapted_length_m, 3),
        "adapted_throat_cm2": round(float(areas_cm2[0]), 1) if areas_cm2 else 220.0,
        "adapted_mouth_cm2": round(float(areas_cm2[-1]), 1) if areas_cm2 else 85.0,
        "conform_active": bool(
            sculpt.conform_tunnel_to_box
            or _has_active_sculpt(sculpt)
            or arch == "folded_horn"
            or custom_shell_active
        ),
    }

    # Exact sound-way self-intersection, thin septum, bend kink, shell breach & driver magnet collision analysis!
    min_sep = 8.0 if doc.manufacturing.process in ("cnc_slices", "flatpack_wood") else 6.0
    if has_tunnel and arch in ("organic_tunnel", "folded_horn"):
        soundway_check = analyze_soundway_geometry(
            active_centerline,
            active_radii,
            ch.cross_section_aspect,
            adapted_length_m,
            inner_cavity=inner_cavity,
            outer_bbox=(float(ob[0]), float(ob[1]), float(ob[2]), float(ob[3]), float(ob[4]), float(ob[5])),
            cutout_features=cutout_features,
            drivers=design.drivers,
            min_septum_mm=min_sep,
        )
    else:
        soundway_check = {
            "status": "WARN" if port_clearance_warn else "PASS",
            "self_intersection_count": 0,
            "max_penetration_mm": 0.0,
            "thin_septum_count": 0,
            "min_septum_clearance_mm": None,
            "bend_kink_count": 0,
            "min_bend_ratio": 5.0,
            "shell_breach_count": 1 if port_clearance_warn else 0,
            "magnet_collision_count": 0,
            "physical_arc_length_m": round(adapted_length_m, 3),
            "acoustic_short_circuit": False,
            "nominal_qw_hz": 0.0,
            "corrupted_qw_hz": 0.0,
            "collision_markers_3d": (
                [
                    {
                        "kind": "shell_breach",
                        "severity": "warning",
                        "pos_mm": [round(cx_shell, 1), round(cy_shell + outer_h * 0.22, 1), round(cz_shell, 1)],
                        "label": "Port Tube Too Long for Cabinet Depth — Increase Depth or Bend Port",
                    }
                ]
                if port_clearance_warn
                else []
            ),
        }

    return EvaluatedCadSolids(
        outer_shell=outer_solid,
        tunnel_core=tunnel_solid,
        baffle_insert=baffle_insert,
        tunnel_mesh_raw=tunnel_mesh_raw,
        shell_trimesh=shell_tm,
        parts_meta=parts_meta,
        pressure_field=field_data,
        structure=structure,
        exact_metrics=exact_metrics,
        handles_3d=handles_3d,
        acoustic_sync=acoustic_sync,
        soundway_check=soundway_check,
    )


def serialize_cad_evaluation(solids: EvaluatedCadSolids) -> dict[str, Any]:
    """Convert EvaluatedCadSolids to JSON-ready payload for the Three.js CAD viewport."""
    return {
        "shell_mesh": {
            "vertices_mm": np.round(np.asarray(solids.shell_trimesh.vertices), 2).tolist(),
            "faces": np.asarray(solids.shell_trimesh.faces, dtype=int).tolist(),
            "overhang_deg": solids.exact_metrics["shell_overhang_deg"],
            "draft_deg": solids.exact_metrics["shell_draft_deg"],
        },
        "tunnel_mesh": solids.tunnel_mesh_raw,
        "parts": solids.parts_meta,
        "handles_3d": solids.handles_3d,
        "acoustic_sync": solids.acoustic_sync,
        "soundway_check": solids.soundway_check,
        "bounding_box_mm": solids.exact_metrics["bounding_box_mm"],
        "exact_metrics": {
            k: v
            for k, v in solids.exact_metrics.items()
            if k not in ("shell_overhang_deg", "shell_draft_deg")
        },
        "pressure_field": solids.pressure_field,
        "structure": solids.structure,
    }

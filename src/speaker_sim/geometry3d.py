"""3D Parametric & Organic Resonance Chamber / Sound Tunnel Generator, Spatial TMM Pressure Field, Reverse Topology Optimizer, and STL/OBJ Exporter."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import differential_evolution

from speaker_sim.constants import AIR_DENSITY, P_REF, SPEED_OF_SOUND
from speaker_sim.enclosure.common import (
    derive_acoustic_params,
    driver_mechanical_acoustic_impedance,
    voice_coil_impedance,
)
from speaker_sim.enclosure.transmission_line import (
    _fibrous_wave_params,
    _radiation_impedance_piston,
)
from speaker_sim.materials import analyze_structure_and_weight
from speaker_sim.models import DriverTS, OrganicChamberConfig, SystemDesign


def evaluate_radius_profile(chamber: OrganicChamberConfig, n_steps: int) -> np.ndarray:
    """Evaluate smooth C2 cubic spline of cross-sectional radius R(u) in meters across u in [0, 1]."""
    ctrl = np.asarray(chamber.control_radii_mm, dtype=float) * 1e-3
    u_ctrl = np.linspace(0.0, 1.0, len(ctrl))
    cs = CubicSpline(u_ctrl, ctrl, bc_type="natural")
    u_eval = np.linspace(0.0, 1.0, n_steps)
    r_eval = np.clip(cs(u_eval), 0.012, 0.35)
    return r_eval


def _generate_centerline_3d(chamber: OrganicChamberConfig, n_steps: int) -> np.ndarray:
    """Generate 3D centerline coordinates (n_steps, 3) in meters scaled to chamber.tunnel_length_m."""
    # If a property-preserving de-intersected 3D centerline was solved, resample it cleanly to n_steps!
    if chamber.custom_centerline_mm and len(chamber.custom_centerline_mm) >= 6:
        raw = np.asarray(chamber.custom_centerline_mm, dtype=float) * 1e-3
        seg = np.linalg.norm(np.diff(raw, axis=0), axis=1)
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        total = float(cum[-1])
        if total > 1e-4:
            u_src = cum / total
            u_dst = np.linspace(0.0, 1.0, n_steps)
            pts = np.column_stack([
                np.interp(u_dst, u_src, raw[:, 0]),
                np.interp(u_dst, u_src, raw[:, 1]),
                np.interp(u_dst, u_src, raw[:, 2]),
            ])
            pts = pts - np.mean(pts, axis=0, keepdims=True)
            return pts

    u = np.linspace(0.0, 1.0, n_steps)
    family = chamber.shape_family
    amp = chamber.bend_amplitude_mm * 1e-3
    turns = chamber.spiral_turns
    helix_m = chamber.helix_pitch_mm * 1e-3

    if family == "nautilus_spiral":
        # Logarithmic Nautilus spiral in Y-Z plane (with optional lateral X conch helix pitch!)
        theta = u * (2.0 * np.pi * max(1.1, turns))
        r_spiral = 0.145 * (1.0 - 0.68 * u) + 0.025
        if helix_m > 1e-3:
            # True 3D Conch/Snail helix: steps smoothly across X so consecutive coils never collide!
            x = (u - 0.5) * (helix_m * max(1.0, turns))
        else:
            x = 0.012 * np.sin(theta * 0.5)
        y = r_spiral * np.cos(theta - 0.35)
        z = -r_spiral * np.sin(theta - 0.35)
        pts = np.stack([x, y, z], axis=1)
        diffs = np.diff(pts, axis=0)
        raw_len = float(np.sum(np.linalg.norm(diffs, axis=1)))
        phys_scale = min(1.22, max(0.75, (chamber.tunnel_length_m / max(raw_len, 0.2)) * 0.55)) if helix_m <= 1e-3 else (chamber.tunnel_length_m / max(raw_len, 0.2))
        pts = pts * phys_scale
        pts = pts - np.mean(pts, axis=0, keepdims=True)
        return pts
    elif family == "organic_serpentine":
        # Smooth S-curve serpentine wave inside cabinet depth/height
        x = np.zeros_like(u)
        y = -u * (chamber.tunnel_length_m * 0.55)
        z = -amp * np.sin(u * np.pi * (turns * 2.0))
    elif family == "teardrop_cavity":
        # Gentle acoustic horn/teardrop spine curving backward & downward to eliminate parallel walls
        x = np.zeros_like(u)
        y = -amp * 0.8 * np.sin(u * np.pi * 0.85)
        z = -u * (chamber.tunnel_length_m * 0.65)
    elif family == "folded_taper":
        # Smooth U-folded transmission line spine
        x = np.zeros_like(u)
        y = amp * 1.4 * np.cos(u * np.pi * max(1.0, round(turns * 1.5)))
        z = -u * (amp * 2.2)
    else:
        # Freeform organic 3D spline helix-wave
        theta = u * np.pi * turns * 1.8
        x = 0.35 * amp * np.sin(theta)
        y = -u * (chamber.tunnel_length_m * 0.5) + 0.25 * amp * np.cos(theta)
        z = -amp * np.sin(theta * 0.75) - u * 0.22

    pts = np.stack([x, y, z], axis=1)
    # Rescale spine so its exact arc-length equals chamber.tunnel_length_m
    diffs = np.diff(pts, axis=0)
    seg_lens = np.linalg.norm(diffs, axis=1)
    raw_len = float(np.sum(seg_lens))
    if raw_len > 1e-6:
        pts = pts * (chamber.tunnel_length_m / raw_len)
    # Center around origin for clean 3D viewing
    pts = pts - np.mean(pts, axis=0, keepdims=True)
    return pts


def _loft_tube_mesh(
    centerline: np.ndarray,
    radii_m: np.ndarray,
    aspect: float,
    n_radial: int,
    radial_offset_m: float = 0.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sweep elliptical cross-sections along a 3D centerline using parallel-transport frames.

    Returns:
        (vertices [V, 3] in mm, faces [F, 3] int indices, vertex_u [V] normalized axial position in [0, 1])
    """
    n_ax = centerline.shape[0]
    tangents = np.gradient(centerline, axis=0)
    t_norm = np.linalg.norm(tangents, axis=1, keepdims=True)
    tangents = tangents / np.maximum(t_norm, 1e-9)

    # Parallel-transport Frenet frame to avoid twisting artifacts at inflection points
    normals = np.zeros_like(tangents)
    binormals = np.zeros_like(tangents)

    ref = np.array([1.0, 0.0, 0.0])
    if abs(float(np.dot(tangents[0], ref))) > 0.9:
        ref = np.array([0.0, 1.0, 0.0])
    n0 = np.cross(tangents[0], ref)
    n0 = n0 / max(float(np.linalg.norm(n0)), 1e-9)
    normals[0] = n0
    binormals[0] = np.cross(tangents[0], n0)

    for i in range(1, n_ax):
        v = np.cross(tangents[i - 1], tangents[i])
        s = float(np.linalg.norm(v))
        if s < 1e-7:
            normals[i] = normals[i - 1]
        else:
            axis = v / s
            c = float(np.clip(np.dot(tangents[i - 1], tangents[i]), -1.0, 1.0))
            ang = float(np.arccos(c))
            # Rodrigues rotation of normals[i-1] around axis by ang
            n_prev = normals[i - 1]
            n_rot = (
                n_prev * np.cos(ang)
                + np.cross(axis, n_prev) * np.sin(ang)
                + axis * np.dot(axis, n_prev) * (1.0 - np.cos(ang))
            )
            normals[i] = n_rot / max(float(np.linalg.norm(n_rot)), 1e-9)
        binormals[i] = np.cross(tangents[i], normals[i])

    angles = np.linspace(0.0, 2.0 * np.pi, n_radial, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    verts = np.zeros((n_ax * n_radial, 3), dtype=float)
    vertex_u = np.zeros(n_ax * n_radial, dtype=float)
    u_vals = np.linspace(0.0, 1.0, n_ax)

    for i in range(n_ax):
        rx = radii_m[i] + radial_offset_m
        ry = (radii_m[i] * aspect) + radial_offset_m
        ring = (
            centerline[i][None, :]
            + (rx * cos_a)[:, None] * normals[i][None, :]
            + (ry * sin_a)[:, None] * binormals[i][None, :]
        )
        verts[i * n_radial : (i + 1) * n_radial] = ring
        vertex_u[i * n_radial : (i + 1) * n_radial] = u_vals[i]

    faces: list[tuple[int, int, int]] = []
    for i in range(n_ax - 1):
        row0 = i * n_radial
        row1 = (i + 1) * n_radial
        for j in range(n_radial):
            jn = (j + 1) % n_radial
            v00 = row0 + j
            v01 = row0 + jn
            v10 = row1 + j
            v11 = row1 + jn
            faces.append((v00, v10, v11))
            faces.append((v00, v11, v01))

    # Return vertices in millimeters for CAD/STL compatibility
    return verts * 1e3, np.asarray(faces, dtype=np.int32), vertex_u


def _box_shell_mesh(width_mm: float, height_mm: float, depth_mm: float) -> tuple[np.ndarray, np.ndarray]:
    """Create a centered rectangular outer cabinet mesh in mm (8 vertices, 12 triangles)."""
    hw, hh, hd = width_mm / 2.0, height_mm / 2.0, depth_mm / 2.0
    verts = np.array(
        [
            [-hw, -hh, -hd], [hw, -hh, -hd], [hw, hh, -hd], [-hw, hh, -hd],
            [-hw, -hh, hd], [hw, -hh, hd], [hw, hh, hd], [-hw, hh, hd],
        ],
        dtype=float,
    )
    faces = np.array(
        [
            [0, 2, 1], [0, 3, 2],
            [4, 5, 6], [4, 6, 7],
            [0, 1, 5], [0, 5, 4],
            [2, 3, 7], [2, 7, 6],
            [0, 4, 7], [0, 7, 3],
            [1, 2, 6], [1, 6, 5],
        ],
        dtype=np.int32,
    )
    return verts, faces


def solve_tunnel_field_from_areas(
    areas_m2: np.ndarray,
    length_m: float,
    ts: DriverTS,
    chamber: OrganicChamberConfig,
    input_voltage_v: float = 2.83,
) -> dict[str, Any]:
    """Evaluate 2D spatial-frequency TMM acoustic pressure field directly from arbitrary conformed areas S(u)."""
    n_seg = int(areas_m2.shape[0])
    areas_safe = np.maximum(np.asarray(areas_m2, dtype=float), 4e-4)
    dx = max(0.15, float(length_m)) / n_seg
    u_seg = np.linspace(0.0, 1.0, n_seg)
    densities = chamber.stuffing_throat_kg_m3 + (chamber.stuffing_mouth_kg_m3 - chamber.stuffing_throat_kg_m3) * u_seg

    f_map = np.geomspace(20.0, 2000.0, 64)
    omega = 2.0 * np.pi * f_map
    n_f = f_map.shape[0]

    z_term = _radiation_impedance_piston(omega, float(areas_safe[-1]))
    p_profile = np.zeros((n_seg, n_f), dtype=complex)
    u_profile = np.zeros((n_seg, n_f), dtype=complex)

    p_curr = z_term.copy()
    u_curr = np.ones(n_f, dtype=complex)
    p_profile[-1] = p_curr
    u_profile[-1] = u_curr

    for i in range(n_seg - 2, -1, -1):
        gamma, z_spec = _fibrous_wave_params(omega, float(densities[i]))
        zc = z_spec / float(areas_safe[i])
        g_dx = gamma * dx
        ch = np.cosh(g_dx)
        sh = np.sinh(g_dx)
        p_next = ch * p_curr + (zc * sh) * u_curr
        u_next = (sh / zc) * p_curr + ch * u_curr
        p_profile[i] = p_next
        u_profile[i] = u_next
        p_curr, u_curr = p_next, u_next

    tap_idx = int(np.clip(round(chamber.driver_offset_ratio * (n_seg - 1)), 0, n_seg - 2))
    z_ab = p_profile[tap_idx] / np.where(np.abs(u_profile[tap_idx]) < 1e-18, 1e-18, u_profile[tap_idx])

    p_drv = derive_acoustic_params(ts)
    z_vc = voice_coil_impedance(omega, p_drv)
    z_ad = driver_mechanical_acoustic_impedance(omega, p_drv)
    em = (p_drv.bl / p_drv.sd) ** 2
    u_d = ((p_drv.bl / (p_drv.sd * z_vc)) * input_voltage_v) / (z_ad + z_ab + em / z_vc)

    u_mouth = u_d / np.where(np.abs(u_profile[tap_idx]) < 1e-18, 1e-18, u_profile[tap_idx])
    p_field_abs = np.abs(p_profile * u_mouth[None, :])
    col_max = np.maximum(np.max(p_field_abs, axis=0, keepdims=True), 1e-9)
    p_field_norm = p_field_abs / col_max

    u_net = u_d - u_mouth
    pressure_2pi = (1j * omega * AIR_DENSITY * u_net) / (2.0 * np.pi)
    spl_tunnel_db = 20.0 * np.log10(np.maximum(np.abs(pressure_2pi), 1e-12) / P_REF)

    tunnel_vol_l = float(np.sum(areas_safe) * dx * 1e3)
    radii_eq_m = np.sqrt(areas_safe / (np.pi * max(chamber.cross_section_aspect, 0.3)))
    perimeters = 2.0 * np.pi * radii_eq_m * np.sqrt(0.5 * (1.0 + chamber.cross_section_aspect**2))
    tunnel_surface_m2 = float(np.sum(perimeters) * dx)

    return {
        "field_freqs_hz": np.round(f_map, 2).tolist(),
        "axial_u": np.round(u_seg, 4).tolist(),
        "pressure_field_norm": np.round(p_field_norm, 3).tolist(),
        "tunnel_spl_db": np.round(spl_tunnel_db, 2).tolist(),
        "radii_mm": np.round(radii_eq_m * 1e3, 2).tolist(),
        "areas_cm2": np.round(areas_safe * 1e4, 1).tolist(),
        "tunnel_volume_l": round(tunnel_vol_l, 2),
        "tunnel_surface_m2": round(tunnel_surface_m2, 3),
        "effective_length_m": round(float(length_m), 3),
    }


def solve_organic_tunnel_field(
    freqs: np.ndarray,
    ts: DriverTS,
    chamber: OrganicChamberConfig,
    input_voltage_v: float = 2.83,
) -> dict[str, Any]:
    """Solve 1D-3D Transfer Matrix Method along the organic sound tunnel and compute spatial pressure field |P(u, f)|."""
    n_seg = max(24, min(64, chamber.mesh_axial_steps))
    radii_m = evaluate_radius_profile(chamber, n_seg)
    areas_m2 = np.pi * (radii_m ** 2) * chamber.cross_section_aspect
    return solve_tunnel_field_from_areas(areas_m2, chamber.tunnel_length_m, ts, chamber, input_voltage_v)


def build_3d_speaker_model(design: SystemDesign) -> dict[str, Any]:
    """Generate the complete 3D speaker geometry (internal organic tunnel + outer shell + field + weight)."""
    ch = design.chamber
    n_ax = ch.mesh_axial_steps
    n_rad = ch.mesh_radial_steps

    radii_m = evaluate_radius_profile(ch, n_ax)
    centerline = _generate_centerline_3d(ch, n_ax)

    # 1. Internal sound tunnel mesh
    t_verts, t_faces, t_u = _loft_tube_mesh(centerline, radii_m, ch.cross_section_aspect, n_rad, radial_offset_m=0.0)

    # 2. Outer shell mesh (organic loft offset by wall thickness, or rectangular cabinet)
    if ch.shell_style == "organic_loft":
        s_verts, s_faces, _ = _loft_tube_mesh(
            centerline, radii_m, ch.cross_section_aspect, n_rad, radial_offset_m=ch.wall_thickness_mm * 1e-3
        )
    else:
        s_verts, s_faces = _box_shell_mesh(
            design.baffle.width_mm, design.baffle.height_mm, design.baffle.depth_mm
        )

    # Bounding box dimensions (mm) of the 3D shell
    bbox_min = np.min(s_verts, axis=0)
    bbox_max = np.max(s_verts, axis=0)
    bbox_size_mm = (bbox_max - bbox_min).tolist()

    # Acoustic spatial pressure field along the organic tunnel
    primary_drv = next((d for d in design.drivers if d.enabled), design.drivers[0])
    field_data = solve_organic_tunnel_field(
        np.geomspace(20.0, 2000.0, 64),
        primary_drv.ts,
        ch,
        design.input_voltage_v,
    )

    # Material weight & wall resonance analysis
    structure = analyze_structure_and_weight(
        design,
        tunnel_surface_area_m2=field_data["tunnel_surface_m2"],
        tunnel_volume_l=field_data["tunnel_volume_l"],
    )

    return {
        "tunnel_mesh": {
            "vertices_mm": np.round(t_verts, 2).tolist(),
            "faces": t_faces.tolist(),
            "vertex_u": np.round(t_u, 4).tolist(),
        },
        "shell_mesh": {
            "vertices_mm": np.round(s_verts, 2).tolist(),
            "faces": s_faces.tolist(),
        },
        "bounding_box_mm": {
            "width_mm": round(bbox_size_mm[0], 1),
            "height_mm": round(bbox_size_mm[1], 1),
            "depth_mm": round(bbox_size_mm[2], 1),
        },
        "pressure_field": field_data,
        "structure": structure,
    }


def export_model_stl(design: SystemDesign, include_shell: bool = True, out_path: Path | None = None) -> bytes:
    """Export the 3D speaker sound tunnel (+ outer shell) as a binary STL file (units: mm)."""
    model = build_3d_speaker_model(design)
    meshes = [model["tunnel_mesh"]]
    if include_shell:
        meshes.append(model["shell_mesh"])

    tri_chunks: list[bytes] = []
    total_tris = 0
    for mesh in meshes:
        verts = np.asarray(mesh["vertices_mm"], dtype=np.float32)
        faces = np.asarray(mesh["faces"], dtype=np.int32)
        v0 = verts[faces[:, 0]]
        v1 = verts[faces[:, 1]]
        v2 = verts[faces[:, 2]]
        normals = np.cross(v1 - v0, v2 - v0)
        norms = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = normals / np.maximum(norms, 1e-9)

        for k in range(faces.shape[0]):
            tri_chunks.append(
                struct.pack(
                    "<12fH",
                    float(normals[k, 0]), float(normals[k, 1]), float(normals[k, 2]),
                    float(v0[k, 0]), float(v0[k, 1]), float(v0[k, 2]),
                    float(v1[k, 0]), float(v1[k, 1]), float(v1[k, 2]),
                    float(v2[k, 0]), float(v2[k, 1]), float(v2[k, 2]),
                    0,
                )
            )
        total_tris += faces.shape[0]

    header = f"Speaker Analyzer 3D Organic Chamber - {design.name}".encode("ascii", errors="ignore")[:80].ljust(80, b" ")
    stl_bytes = header + struct.pack("<I", total_tris) + b"".join(tri_chunks)
    if out_path is not None:
        out_path.write_bytes(stl_bytes)
    return stl_bytes


def export_model_obj(design: SystemDesign, out_path: Path | None = None) -> str:
    """Export the 3D speaker sound tunnel and outer shell as Wavefront .OBJ (units: mm)."""
    model = build_3d_speaker_model(design)
    lines = [f"# Speaker Analyzer 3D Organic Model — {design.name} (units: mm)"]
    v_offset = 1
    for obj_name, key in (("sound_tunnel", "tunnel_mesh"), ("outer_shell", "shell_mesh")):
        mesh = model[key]
        lines.append(f"o {obj_name}")
        for vx, vy, vz in mesh["vertices_mm"]:
            lines.append(f"v {vx:.3f} {vy:.3f} {vz:.3f}")
        for f0, f1, f2 in mesh["faces"]:
            lines.append(f"f {f0 + v_offset} {f1 + v_offset} {f2 + v_offset}")
        v_offset += len(mesh["vertices_mm"])
    obj_text = "\n".join(lines) + "\n"
    if out_path is not None:
        out_path.write_text(obj_text, encoding="utf-8")
    return obj_text


def optimize_organic_shape_reverse_topology(
    design: SystemDesign,
    driver_index: int = 0,
    target_f3_hz: float = 42.0,
    max_weight_kg: float = 12.0,
    max_volume_l: float = 38.0,
    max_length_m: float = 2.4,
    shape_family: str = "nautilus_spiral",
    max_iter: int = 35,
    seed: int = 42,
) -> tuple[SystemDesign, dict[str, Any]]:
    """Reverse-topology organic shape synthesizer using SciPy differential_evolution.

    Optimizes 6 organic spline control radii + tunnel length + driver offset + stuffing gradient
    to achieve the target F3 and minimal pipe-resonance ripple while obeying size (volume)
    and material weight budgets.
    """
    drv = design.drivers[driver_index]
    f_eval = np.geomspace(20.0, 2000.0, 64)

    # Ideal 4th-order Butterworth target shape at target_f3_hz
    u = f_eval / target_f3_hz
    target_db = 20.0 * np.log10(np.maximum((u**4) / np.sqrt(1.0 + u**8), 1e-6))
    passband = (f_eval >= 220.0) & (f_eval <= 600.0)
    eval_band = (f_eval >= 25.0) & (f_eval <= 650.0)
    mid_band = (f_eval >= 80.0) & (f_eval <= 500.0)

    r_drv_mm = max(35.0, drv.ts.cutout_mm * 0.45)
    bounds = [
        (0.55, max_length_m),          # tunnel_length_m
        (r_drv_mm * 0.85, r_drv_mm * 1.65),  # R0 (throat)
        (r_drv_mm * 0.65, r_drv_mm * 1.55),  # R1
        (r_drv_mm * 0.50, r_drv_mm * 1.40),  # R2
        (r_drv_mm * 0.40, r_drv_mm * 1.25),  # R3
        (r_drv_mm * 0.35, r_drv_mm * 1.15),  # R4
        (r_drv_mm * 0.30, r_drv_mm * 1.05),  # R5 (mouth)
        (0.0, 0.32),                   # driver_offset_ratio
        (1.0, 20.0),                   # stuffing_throat
        (0.0, 10.0),                   # stuffing_mouth
    ]

    def objective(x: np.ndarray) -> float:
        length_m = float(x[0])
        radii = [float(v) for v in x[1:7]]
        offset_r = float(x[7])
        st_t, st_m = float(x[8]), float(x[9])

        cand_ch = design.chamber.model_copy(
            update={
                "enabled": True,
                "shape_family": shape_family,
                "tunnel_length_m": length_m,
                "control_radii_mm": radii,
                "driver_offset_ratio": offset_r,
                "stuffing_throat_kg_m3": st_t,
                "stuffing_mouth_kg_m3": st_m,
                "mesh_axial_steps": 24,
            }
        )
        field = solve_organic_tunnel_field(f_eval, drv.ts, cand_ch, design.input_voltage_v)
        spl = np.asarray(field["tunnel_spl_db"], dtype=float)
        ref = float(np.mean(spl[passband]))
        rel = spl - ref

        mse = float(np.mean((rel[eval_band] - target_db[eval_band]) ** 2))
        ripple = float(np.ptp(rel[mid_band]))
        ripple_pen = max(0.0, ripple - 2.5) ** 2 * 1.2

        # Volume & weight constraint penalties
        vol_l = float(field["tunnel_volume_l"])
        vol_pen = 50.0 * max(0.0, (vol_l - max_volume_l) / max_volume_l) ** 2

        cand_design = design.model_copy(update={"chamber": cand_ch})
        struct = analyze_structure_and_weight(
            cand_design,
            tunnel_surface_area_m2=field["tunnel_surface_m2"],
            tunnel_volume_l=vol_l,
        )
        wt_kg = float(struct["weight_breakdown_kg"]["total_kg"])
        wt_pen = 40.0 * max(0.0, (wt_kg - max_weight_kg) / max_weight_kg) ** 2

        return mse + ripple_pen + vol_pen + wt_pen

    opt = differential_evolution(
        objective,
        bounds=bounds,
        maxiter=max_iter,
        popsize=8,
        tol=1e-2,
        seed=seed,
        polish=True,
    )

    x = opt.x
    best_radii = [round(float(v), 1) for v in x[1:7]]
    best_ch = design.chamber.model_copy(
        update={
            "enabled": True,
            "shape_family": shape_family,
            "tunnel_length_m": round(float(x[0]), 3),
            "control_radii_mm": best_radii,
            "driver_offset_ratio": round(float(x[7]), 3),
            "stuffing_throat_kg_m3": round(float(x[8]), 2),
            "stuffing_mouth_kg_m3": round(float(x[9]), 2),
            "mesh_axial_steps": design.chamber.mesh_axial_steps,
        }
    )

    # Sync primary driver's enclosure to matching tapered TL parameters so main SPL charts reflect it too
    throat_cm2 = round(float(np.pi * (best_radii[0] * 0.1) ** 2 * best_ch.cross_section_aspect), 1)
    mouth_cm2 = round(float(np.pi * (best_radii[-1] * 0.1) ** 2 * best_ch.cross_section_aspect), 1)
    updated_design = design.model_copy(deep=True)
    updated_design.chamber = best_ch
    updated_design.drivers[driver_index].enclosure = updated_design.drivers[driver_index].enclosure.model_copy(
        update={
            "topology": "tapered_tl",
            "tl_length_m": best_ch.tunnel_length_m,
            "tl_throat_area_cm2": throat_cm2,
            "tl_mouth_area_cm2": mouth_cm2,
            "tl_driver_offset_ratio": best_ch.driver_offset_ratio,
            "tl_stuffing_throat_kg_m3": best_ch.stuffing_throat_kg_m3,
            "tl_stuffing_mouth_kg_m3": best_ch.stuffing_mouth_kg_m3,
        }
    )

    model3d = build_3d_speaker_model(updated_design)
    summary = {
        "converged": bool(opt.success),
        "loss": round(float(opt.fun), 4),
        "shape_family": shape_family,
        "optimized_length_m": best_ch.tunnel_length_m,
        "optimized_control_radii_mm": best_radii,
        "tunnel_volume_l": model3d["pressure_field"]["tunnel_volume_l"],
        "total_weight_kg": model3d["structure"]["weight_breakdown_kg"]["total_kg"],
        "bounding_box_mm": model3d["bounding_box_mm"],
    }
    return updated_design, summary

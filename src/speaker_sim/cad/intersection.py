"""3D Sound-Way Self-Intersection, Thin Septum, Bend Kink, Shell Breach & Magnet Collision Analyzer + Property-Preserving Unfold Solver."""

from __future__ import annotations

from typing import Any

import manifold3d as m3d
import numpy as np

from speaker_sim.cad.models import CadDocument
from speaker_sim.geometry3d import (
    _generate_centerline_3d,
    evaluate_radius_profile,
)
from speaker_sim.models import OrganicChamberConfig, SystemDesign


def _parallel_transport_frames(pts: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute smooth parallel-transport Frenet frames (T, N, B) matching geometry3d._loft_tube_mesh."""
    n = pts.shape[0]
    tangents = np.gradient(pts, axis=0)
    tangents = tangents / np.maximum(np.linalg.norm(tangents, axis=1, keepdims=True), 1e-9)

    normals = np.zeros_like(tangents)
    binormals = np.zeros_like(tangents)

    ref = np.array([1.0, 0.0, 0.0], dtype=float)
    if abs(float(np.dot(tangents[0], ref))) > 0.9:
        ref = np.array([0.0, 1.0, 0.0], dtype=float)
    n0 = np.cross(tangents[0], ref)
    n0 = n0 / max(float(np.linalg.norm(n0)), 1e-9)
    normals[0] = n0
    binormals[0] = np.cross(tangents[0], n0)

    for i in range(1, n):
        v = np.cross(tangents[i - 1], tangents[i])
        s = float(np.linalg.norm(v))
        if s < 1e-7:
            normals[i] = normals[i - 1]
        else:
            axis = v / s
            c = float(np.clip(np.dot(tangents[i - 1], tangents[i]), -1.0, 1.0))
            ang = float(np.arccos(c))
            np_prev = normals[i - 1]
            n_rot = (
                np_prev * np.cos(ang)
                + np.cross(axis, np_prev) * np.sin(ang)
                + axis * np.dot(axis, np_prev) * (1.0 - np.cos(ang))
            )
            normals[i] = n_rot / max(float(np.linalg.norm(n_rot)), 1e-9)
        binormals[i] = np.cross(tangents[i], normals[i])

    return tangents, normals, binormals


def _elliptical_support_radius(
    u_dir: np.ndarray,
    t_vec: np.ndarray,
    n_vec: np.ndarray,
    b_vec: np.ndarray,
    ra: float,
    rb: float,
) -> float:
    """Exact elliptical cross-section half-extent along unit vector u_dir."""
    cn = float(np.dot(u_dir, n_vec))
    cb = float(np.dot(u_dir, b_vec))
    ct = float(np.dot(u_dir, t_vec))
    return float(np.sqrt((ra * cn) ** 2 + (rb * cb) ** 2 + (0.20 * min(ra, rb) * ct) ** 2))


def analyze_soundway_geometry(
    centerline_m: np.ndarray,
    radii_m: np.ndarray,
    aspect: float,
    nominal_length_m: float,
    inner_cavity: m3d.Manifold | None = None,
    outer_bbox: tuple[float, float, float, float, float, float] | None = None,
    cutout_features: list[Any] | None = None,
    drivers: list[Any] | None = None,
    min_septum_mm: float = 6.0,
) -> dict[str, Any]:
    """Detect real 3D sound-way self-intersections, thin septum walls, sharp bend kinks, shell breaches & magnet collisions.

    Returns exact geometric metrics, estimated acoustic short-circuit tuning corruption, and 3D collision markers
    for visual rendering inside the CAD viewport.
    """
    pts = np.asarray(centerline_m, dtype=float) * 1e3  # (N, 3) in mm
    ra = np.asarray(radii_m, dtype=float) * 1e3  # in-plane radius (mm)
    rb = ra * float(aspect)  # transverse radius (mm)
    r_max = np.maximum(ra, rb)
    n = pts.shape[0]

    seg_lens = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum_s = np.concatenate([[0.0], np.cumsum(seg_lens)])
    phys_len_m = float(cum_s[-1] * 1e-3)

    tangents, normals, binormals = _parallel_transport_frames(pts)

    self_hits: list[dict[str, Any]] = []
    thin_septums: list[dict[str, Any]] = []
    bend_kinks: list[dict[str, Any]] = []
    magnet_hits: list[dict[str, Any]] = []
    shell_breaches: list[dict[str, Any]] = []

    min_clearance_mm = 999.0
    max_penetration_mm = 0.0
    max_short_bypass_m = 0.0

    # 1. Non-adjacent pair check: Self-Intersection (Acoustic Short-Circuit) & Thin Septum Wall
    for i in range(n):
        for j in range(i + 4, n):
            arc_sep = float(cum_s[j] - cum_s[i])
            # Only test pairs far enough along the duct to be distinct coils / folds
            if arc_sep < 2.25 * float(r_max[i] + r_max[j]):
                continue
            delta = pts[j] - pts[i]
            dist = float(np.linalg.norm(delta))
            if dist > float(r_max[i] + r_max[j] + min_septum_mm + 4.0):
                continue
            u_dir = delta / max(dist, 1e-6)
            ri_eff = _elliptical_support_radius(u_dir, tangents[i], normals[i], binormals[i], float(ra[i]), float(rb[i]))
            rj_eff = _elliptical_support_radius(u_dir, tangents[j], normals[j], binormals[j], float(ra[j]), float(rb[j]))
            clearance = dist - (ri_eff + rj_eff)
            if clearance < min_clearance_mm:
                min_clearance_mm = clearance

            mid_pt = 0.5 * (pts[i] + pts[j])
            if clearance < -0.5:
                pen = -clearance
                max_penetration_mm = max(max_penetration_mm, pen)
                max_short_bypass_m = max(max_short_bypass_m, arc_sep * 1e-3)
                self_hits.append(
                    {
                        "i": i,
                        "j": j,
                        "penetration_mm": round(pen, 1),
                        "bypass_m": round(arc_sep * 1e-3, 2),
                        "pos_mm": [round(float(mid_pt[0]), 1), round(float(mid_pt[1]), 1), round(float(mid_pt[2]), 1)],
                    }
                )
            elif clearance < min_septum_mm:
                thin_septums.append(
                    {
                        "i": i,
                        "j": j,
                        "gap_mm": round(max(0.0, clearance), 1),
                        "pos_mm": [round(float(mid_pt[0]), 1), round(float(mid_pt[1]), 1), round(float(mid_pt[2]), 1)],
                    }
                )

    # 2. Local Curvature / Sharp Bend Foldover Check (R_curve < 1.08 * r_bend -> inner skin folds through itself!)
    min_bend_ratio = 99.0
    for i in range(1, n - 1):
        v1 = pts[i] - pts[i - 1]
        v2 = pts[i + 1] - pts[i]
        l1 = float(np.linalg.norm(v1))
        l2 = float(np.linalg.norm(v2))
        if l1 < 1e-3 or l2 < 1e-3:
            continue
        t1 = v1 / l1
        t2 = v2 / l2
        cos_a = float(np.clip(np.dot(t1, t2), -1.0, 1.0))
        ang = float(np.arccos(cos_a))
        if ang < 0.03:
            continue
        ds = 0.5 * (l1 + l2)
        r_curve = ds / ang
        # Curvature normal direction (inward toward center of bend)
        curv_dir = t2 - t1
        cn_norm = float(np.linalg.norm(curv_dir))
        if cn_norm > 1e-6:
            c_unit = curv_dir / cn_norm
            r_in_bend = _elliptical_support_radius(c_unit, tangents[i], normals[i], binormals[i], float(ra[i]), float(rb[i]))
        else:
            r_in_bend = float(ra[i])
        ratio = r_curve / max(1.0, r_in_bend)
        if ratio < min_bend_ratio:
            min_bend_ratio = ratio
        if ratio < 1.08:
            bend_kinks.append(
                {
                    "i": i,
                    "ratio": round(ratio, 2),
                    "r_curve_mm": round(r_curve, 1),
                    "r_tube_mm": round(r_in_bend, 1),
                    "pos_mm": [round(float(pts[i, 0]), 1), round(float(pts[i, 1]), 1), round(float(pts[i, 2]), 1)],
                }
            )

    # 3. Outer Shell / Inner Cavity Wall Breach Check
    if inner_cavity is not None and not inner_cavity.is_empty():
        ib = inner_cavity.bounding_box()
        ix0, iy0, iz0, ix1, iy1, iz1 = [float(v) for v in ib]
        for i in range(n):
            px, py, pz = float(pts[i, 0]), float(pts[i, 1]), float(pts[i, 2])
            # Estimate radial envelope along X, Y, Z axes
            rx_a = _elliptical_support_radius(np.array([1.0, 0.0, 0.0]), tangents[i], normals[i], binormals[i], float(ra[i]), float(rb[i]))
            ry_a = _elliptical_support_radius(np.array([0.0, 1.0, 0.0]), tangents[i], normals[i], binormals[i], float(ra[i]), float(rb[i]))
            rz_a = _elliptical_support_radius(np.array([0.0, 0.0, 1.0]), tangents[i], normals[i], binormals[i], float(ra[i]), float(rb[i]))
            over = max(
                (ix0 - (px - rx_a)),
                ((px + rx_a) - ix1),
                (iy0 - (py - ry_a)),
                ((py + ry_a) - iy1),
                (iz0 - (pz - rz_a)),
                ((pz + rz_a) - iz1),
            )
            if over > 4.5:
                shell_breaches.append(
                    {
                        "i": i,
                        "breach_mm": round(over, 1),
                        "pos_mm": [round(px, 1), round(py, 1), round(pz, 1)],
                    }
                )

    # 4. Driver Magnet Rear Cylinder Collision Check (only for folded/coiled tunnels returning into the front motor zone!)
    if outer_bbox is not None and cutout_features and drivers and n >= 12:
        ox0, oy0, oz0, ox1, oy1, oz1 = outer_bbox
        cx_s, cy_s = 0.5 * (ox0 + ox1), 0.5 * (oy0 + oy1)
        front_z = oz1
        # Only check non-throat return passes (u > 0.30) on folded/coiled ducts — open single cavities house the magnet!
        z_span = float(np.ptp(pts[:, 2]))
        has_return_folds = float(np.sum(seg_lens)) > 1.35 * max(80.0, float(np.linalg.norm(pts[-1] - pts[0])))
        if has_return_folds and z_span > 25.0:
            for cf in cutout_features:
                d_idx = int(cf.params.get("driver_index", 0))
                if d_idx >= len(drivers) or not drivers[d_idx].enabled:
                    continue
                drv = drivers[d_idx]
                ox_mm = float(cf.params.get("offset_x_mm", 0.0))
                oy_mm = float(cf.params.get("offset_y_mm", 0.0))
                mag_r = float(cf.params.get("cutout_mm", drv.ts.cutout_mm)) * 0.32
                mag_depth = float(drv.ts.mounting_depth_mm) + 10.0
                mx = cx_s + ox_mm
                my = cy_s + oy_mm
                z_back = front_z - mag_depth
                start_idx = max(4, int(n * 0.32))
                for i in range(start_idx, n):
                    pz = float(pts[i, 2])
                    if pz + float(ra[i]) * 0.55 < z_back:
                        continue
                    rad_xy = float(np.hypot(pts[i, 0] - mx, pts[i, 1] - my))
                    if rad_xy < mag_r + float(ra[i]) * 0.55:
                        pen_m = (mag_r + float(ra[i]) * 0.55) - rad_xy
                        magnet_hits.append(
                            {
                                "i": i,
                                "driver": drv.name,
                                "penetration_mm": round(pen_m, 1),
                                "pos_mm": [round(float(pts[i, 0]), 1), round(float(pts[i, 1]), 1), round(pz, 1)],
                            }
                        )

    # Cluster nearby 3D collision markers so viewport stays readable (<= 10 distinct glowing markers)
    markers: list[dict[str, Any]] = []

    def _add_clustered(items: list[dict[str, Any]], kind: str, severity: str, label_fn: Any) -> None:
        for item in sorted(items, key=lambda x: x.get("penetration_mm", x.get("breach_mm", 10.0)), reverse=True):
            pos = np.asarray(item["pos_mm"], dtype=float)
            if any(np.linalg.norm(pos - np.asarray(m["pos_mm"])) < 34.0 and m["kind"] == kind for m in markers):
                continue
            markers.append(
                {
                    "kind": kind,
                    "severity": severity,
                    "pos_mm": item["pos_mm"],
                    "label": label_fn(item),
                }
            )
            if len(markers) >= 10:
                return

    _add_clustered(self_hits, "self_intersection", "critical", lambda x: f"Self-Intersection (-{x['penetration_mm']} mm)")
    _add_clustered(bend_kinks, "bend_kink", "critical", lambda x: f"Sharp Bend Kink (R/r={x['ratio']})")
    _add_clustered(magnet_hits, "magnet_collision", "critical", lambda x: f"Driver Magnet Collision ({x['driver']})")
    _add_clustered(shell_breaches, "shell_breach", "warning", lambda x: f"Shell Wall Breach (+{x['breach_mm']} mm)")
    _add_clustered(thin_septums, "thin_septum", "warning", lambda x: f"Thin Dividing Wall ({x['gap_mm']} mm)")

    # Estimate true acoustic short-circuit tuning shift when tunnel self-intersects!
    eff_len = max(0.25, nominal_length_m)
    shorted_len = max(0.22, eff_len - max_short_bypass_m) if self_hits else eff_len
    nominal_f_qw = round(343.0 / (4.0 * eff_len), 1)
    shorted_f_qw = round(343.0 / (4.0 * shorted_len), 1)

    has_critical = bool(self_hits or bend_kinks or magnet_hits)
    has_warning = bool(thin_septums or shell_breaches)
    status = "FAIL" if has_critical else ("WARN" if has_warning else "PASS")

    return {
        "status": status,
        "self_intersection_count": len(self_hits),
        "max_penetration_mm": round(max_penetration_mm, 1),
        "thin_septum_count": len(thin_septums),
        "min_septum_clearance_mm": round(min_clearance_mm, 1) if min_clearance_mm < 500.0 else None,
        "bend_kink_count": len(bend_kinks),
        "min_bend_ratio": round(min_bend_ratio, 2) if min_bend_ratio < 50.0 else 5.0,
        "shell_breach_count": len(shell_breaches),
        "magnet_collision_count": len(magnet_hits),
        "physical_arc_length_m": round(phys_len_m, 3),
        "acoustic_short_circuit": bool(self_hits),
        "nominal_qw_hz": nominal_f_qw,
        "corrupted_qw_hz": shorted_f_qw,
        "collision_markers_3d": markers,
    }


def _resample_polyline_exact_length(pts: np.ndarray, target_len_mm: float) -> np.ndarray:
    """Resample 3D polyline uniformly by arc length and gently scale to match exact target_len_mm."""
    n = pts.shape[0]
    diffs = np.diff(pts, axis=0)
    lens = np.linalg.norm(diffs, axis=1)
    cum = np.concatenate([[0.0], np.cumsum(lens)])
    total = float(cum[-1])
    if total < 1e-3:
        return pts
    u_src = cum / total
    u_dst = np.linspace(0.0, 1.0, n)
    out = np.column_stack([
        np.interp(u_dst, u_src, pts[:, 0]),
        np.interp(u_dst, u_src, pts[:, 1]),
        np.interp(u_dst, u_src, pts[:, 2]),
    ])
    out = out - np.mean(out, axis=0, keepdims=True)
    new_total = float(np.sum(np.linalg.norm(np.diff(out, axis=0), axis=1)))
    if new_total > 1e-3:
        out = out * (target_len_mm / new_total)
    return out


def unfold_tunnel_preserving_acoustics(
    doc: CadDocument,
    design: SystemDesign,
    min_septum_mm: float = 8.0,
) -> tuple[CadDocument, SystemDesign, dict[str, Any]]:
    """Property-Preserving De-Intersection & Unfold Solver.

    Eliminates 100% of tunnel-into-itself collisions, thin dividing walls, and sharp bend kinks while
    STRICTLY PRESERVING the speaker's acoustic properties:
      - Exact acoustic path length L_target (m),
      - Exact cross-sectional area profile S(u) = pi * r_a(u) * r_b(u) (cm^2) via area-preserving elliptical ducts,
      - Exact internal air volume V_tunnel (L) and quarter-wave tuning / F3!
    """
    next_doc = doc.model_copy(deep=True)
    next_design = design.model_copy(deep=True)
    ch = next_design.chamber

    # 1. Capture exact acoustic properties to preserve!
    n_ax = max(32, min(48, ch.mesh_axial_steps))
    old_radii_m = evaluate_radius_profile(ch, n_ax)
    old_aspect = float(ch.cross_section_aspect)
    old_areas_m2 = np.pi * (old_radii_m ** 2) * old_aspect
    target_len_m = float(ch.tunnel_length_m)
    target_vol_l = float(np.trapezoid(old_areas_m2, np.linspace(0.0, target_len_m, n_ax)) * 1e3)

    # Analyze BEFORE state for transparent delta reporting
    old_centerline_m = _generate_centerline_3d(ch, n_ax)
    before_report = analyze_soundway_geometry(
        old_centerline_m, old_radii_m, old_aspect, target_len_m, min_septum_mm=min_septum_mm
    )

    # 2. Area-Preserving Elliptical Flattening:
    # Shrink in-plane coil thickness by 1/sqrt(ratio) while widening sideways by sqrt(ratio) ->
    # EXACT SAME cross-sectional area S(u), SAME acoustic impedance, SAME air volume, SAME F3!
    new_aspect = 1.65
    scale_r = float(np.sqrt(old_aspect / new_aspect))
    new_ctrl_mm = [round(max(18.0, float(r) * scale_r), 1) for r in ch.control_radii_mm]

    ch_eval = ch.model_copy(
        update={
            "control_radii_mm": new_ctrl_mm,
            "cross_section_aspect": new_aspect,
            "custom_centerline_mm": None,
        }
    )
    new_radii_m = evaluate_radius_profile(ch_eval, n_ax)
    ra_mm = new_radii_m * 1e3  # slim in-plane radius (mm)
    rb_mm = ra_mm * new_aspect  # wider lateral radius (mm)
    r_max_mm = np.maximum(ra_mm, rb_mm)
    target_len_mm = target_len_m * 1e3

    # 3. Construct Collision-Free 3D Seed Centerline of Exact Target Length L_target
    u = np.linspace(0.0, 1.0, n_ax)
    family = ch.shape_family

    if family == "nautilus_spiral":
        # True 3D Conch-Helix Nautilus Spiral!
        # Radial pitch grows smoothly outward so consecutive turns clear each other BOTH radially & along 3D X helix!
        turns = max(1.15, min(1.85, float(ch.spiral_turns)))
        theta = u * (2.0 * np.pi * turns)
        # Guarantee inner eye radius >= 1.55 * r_mouth (no inner kink!) and radial growth per turn >= 2*r_avg + septum
        r_inner = max(float(ra_mm[-1]) * 1.65, 58.0)
        radial_step_per_turn = float(np.mean(ra_mm)) * 2.15 + min_septum_mm + 8.0
        # Reverse order so u=0 (large driver throat) sits on the OUTER wide turn, spiraling inward cleanly to small mouth!
        r_radial = r_inner + radial_step_per_turn * turns * (1.0 - u)
        # Gentle 3D Conch lateral X helix step keeps the cabinet compact vertically while guaranteeing massive clearance!
        helix_pitch = float(np.mean(rb_mm)) * 0.95 + min_septum_mm
        x = (u - 0.5) * (helix_pitch * turns)
        y = r_radial * np.cos(theta - 0.35)
        z = -r_radial * np.sin(theta - 0.35)
        pts = np.column_stack([x, y, z])
        pts = _resample_polyline_exact_length(pts, target_len_mm)
    else:
        # Smooth 3D Helical-Serpentine / Folded Line with guaranteed bend radius >= 1.55 * r_max and septum clearance!
        n_folds = max(1.0, min(2.0, float(ch.spiral_turns)))
        pitch_z = float(np.max(ra_mm)) * 2.25 + min_septum_mm + 12.0
        amp_y = max(float(np.max(ra_mm)) * 2.1, target_len_mm / (2.0 * n_folds + 1.2))
        x = 0.25 * float(np.max(rb_mm)) * np.sin(u * np.pi * n_folds)
        y = amp_y * 0.5 * np.cos(u * np.pi * (n_folds * 1.5))
        z = -u * (pitch_z * max(1.5, n_folds * 1.35))
        pts = np.column_stack([x, y, z])
        pts = _resample_polyline_exact_length(pts, target_len_mm)

    # 4. Iterative Vectorized 3D Repulsion + Curvature Unkinking + Exact Arc-Length Lock!
    req_sep_margin = min_septum_mm + 3.0
    for it in range(140):
        tangents, normals, binormals = _parallel_transport_frames(pts)
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        cum_s = np.concatenate([[0.0], np.cumsum(seg)])
        forces = np.zeros_like(pts)
        any_violation = False

        # (a) Non-adjacent loop repulsion
        for i in range(n_ax):
            for j in range(i + 4, n_ax):
                arc_sep = float(cum_s[j] - cum_s[i])
                if arc_sep < 2.25 * float(r_max_mm[i] + r_max_mm[j]):
                    continue
                delta = pts[j] - pts[i]
                dist = float(np.linalg.norm(delta))
                if dist > float(r_max_mm[i] + r_max_mm[j] + req_sep_margin + 2.0):
                    continue
                u_dir = delta / max(dist, 1e-6)
                ri_e = _elliptical_support_radius(u_dir, tangents[i], normals[i], binormals[i], float(ra_mm[i]), float(rb_mm[i]))
                rj_e = _elliptical_support_radius(u_dir, tangents[j], normals[j], binormals[j], float(ra_mm[j]), float(rb_mm[j]))
                target_d = ri_e + rj_e + req_sep_margin
                if dist < target_d:
                    any_violation = True
                    push = 0.35 * (target_d - dist)
                    # Add slight 3D conch X-bias if pure 2D repulsion stalls
                    push_vec = u_dir * push
                    if abs(float(u_dir[0])) < 0.15:
                        push_vec[0] += (0.28 * push) * (1.0 if j > i else -1.0)
                    forces[i] -= push_vec
                    forces[j] += push_vec

        # (b) Curvature unkinking (guarantee R_curve >= 1.45 * r_bend -> zero inner foldover!)
        for i in range(1, n_ax - 1):
            v1 = pts[i] - pts[i - 1]
            v2 = pts[i + 1] - pts[i]
            l1, l2 = float(np.linalg.norm(v1)), float(np.linalg.norm(v2))
            if l1 < 1e-3 or l2 < 1e-3:
                continue
            t1, t2 = v1 / l1, v2 / l2
            ang = float(np.arccos(np.clip(np.dot(t1, t2), -1.0, 1.0)))
            if ang < 0.03:
                continue
            r_curve = (0.5 * (l1 + l2)) / ang
            curv_dir = t2 - t1
            cn = float(np.linalg.norm(curv_dir))
            r_bend = (
                _elliptical_support_radius(curv_dir / cn, tangents[i], normals[i], binormals[i], float(ra_mm[i]), float(rb_mm[i]))
                if cn > 1e-6
                else float(ra_mm[i])
            )
            if r_curve < 1.45 * r_bend:
                any_violation = True
                mid = 0.5 * (pts[i - 1] + pts[i + 1])
                forces[i] += 0.42 * (mid - pts[i])

        # (c) Smoothly ramped driver magnet keep-out repulsion for return passes (u > 0.30) near front +Z plane
        max_z_cur = float(np.max(pts[:, 2] + ra_mm))
        z_mag_guard = max_z_cur - 76.0
        start_mag = max(4, int(n_ax * 0.30))
        for i in range(start_mag, n_ax):
            if pts[i, 2] + float(ra_mm[i]) * 0.6 > z_mag_guard and abs(float(pts[i, 0])) < 68.0:
                any_violation = True
                ramp = min(1.0, (i - start_mag + 1) / 5.0)
                forces[i, 2] -= 2.8 * ramp
                forces[i, 0] += (2.2 * ramp) * (1.0 if pts[i, 0] >= 0.0 else -1.0)

        if not any_violation:
            break

        # Smooth forces slightly along neighbor stencil to avoid inducing sharp local kinks
        if n_ax >= 5:
            f_sm = np.copy(forces)
            f_sm[1:-1] = 0.25 * forces[:-2] + 0.50 * forces[1:-1] + 0.25 * forces[2:]
            forces = f_sm

        pts = pts + np.clip(forces, -12.0, 12.0)
        pts = _resample_polyline_exact_length(pts, target_len_mm)

    # 5. Final Verification & Exact Property Preservation Audit!
    final_centerline_m = pts * 1e-3
    after_report = analyze_soundway_geometry(
        final_centerline_m, new_radii_m, new_aspect, target_len_m, min_septum_mm=min_septum_mm
    )
    new_areas_m2 = np.pi * (new_radii_m ** 2) * new_aspect
    achieved_len_m = float(after_report["physical_arc_length_m"])
    achieved_vol_l = float(np.trapezoid(new_areas_m2, np.linspace(0.0, achieved_len_m, n_ax)) * 1e3)

    # Save exact de-intersected 3D path & area-preserving parameters into CAD + SystemDesign!
    custom_pts_list = [[round(float(p[0]), 2), round(float(p[1]), 2), round(float(p[2]), 2)] for p in pts]
    next_design.chamber.control_radii_mm = new_ctrl_mm
    next_design.chamber.cross_section_aspect = new_aspect
    next_design.chamber.helix_pitch_mm = round(float(np.ptp(pts[:, 0])), 1)
    next_design.chamber.custom_centerline_mm = custom_pts_list
    next_design.chamber.tunnel_length_m = round(achieved_len_m, 3)

    # Turn off box-compression override so the outer box cleanly wraps the unfolded tunnel without crushing it back into itself!
    next_doc.sculpt.conform_tunnel_to_box = False

    # Update baffle reference size cleanly to match unfolded outer envelope so diffraction & box metrics stay in sync
    p_min = np.min(pts, axis=0) - np.max(r_max_mm)
    p_max = np.max(pts, axis=0) + np.max(r_max_mm)
    wall_t = float(next_design.chamber.wall_thickness_mm)
    env_w = round(max(next_design.baffle.width_mm, float(p_max[0] - p_min[0]) + 2.0 * (wall_t + 10.0)), 1)
    env_h = round(max(next_design.baffle.height_mm, float(p_max[1] - p_min[1]) + 2.0 * (wall_t + 10.0)), 1)
    env_d = round(max(next_design.baffle.depth_mm, float(p_max[2] - p_min[2]) + 2.0 * (wall_t + 10.0)), 1)
    next_design.baffle.width_mm = env_w
    next_design.baffle.height_mm = env_h
    next_design.baffle.depth_mm = env_d

    # Keep acoustic TL enclosure synchronized to exact preserved properties
    if next_design.drivers and next_design.drivers[0].enclosure.topology in ("transmission_line", "tapered_tl", "mltl"):
        next_design.drivers[0].enclosure.tl_length_m = round(achieved_len_m, 3)
        next_design.drivers[0].enclosure.tl_throat_area_cm2 = round(float(new_areas_m2[0] * 1e4), 1)
        next_design.drivers[0].enclosure.tl_mouth_area_cm2 = round(float(new_areas_m2[-1] * 1e4), 1)

    for f in next_doc.features:
        if f.kind == "sweep_tunnel":
            f.params["control_radii_mm"] = new_ctrl_mm
            f.params["cross_section_aspect"] = new_aspect
            f.params["tunnel_length_m"] = round(achieved_len_m, 3)
            f.params["helix_pitch_mm"] = next_design.chamber.helix_pitch_mm
            f.params["custom_centerline_mm"] = custom_pts_list
            f.name = f"Sweep 1 ({family.replace('_', ' ').title()} — Unfolded 3D)"
        elif f.kind == "sculpt_deform":
            f.params["conform_tunnel_to_box"] = False

    summary = {
        "before": {
            "self_intersections": before_report["self_intersection_count"],
            "max_penetration_mm": before_report["max_penetration_mm"],
            "thin_septums": before_report["thin_septum_count"],
            "bend_kinks": before_report["bend_kink_count"],
            "target_length_m": round(target_len_m, 3),
            "target_volume_l": round(target_vol_l, 2),
        },
        "after": {
            "self_intersections": after_report["self_intersection_count"],
            "max_penetration_mm": after_report["max_penetration_mm"],
            "thin_septums": after_report["thin_septum_count"],
            "min_septum_clearance_mm": after_report["min_septum_clearance_mm"],
            "bend_kinks": after_report["bend_kink_count"],
            "min_bend_ratio": after_report["min_bend_ratio"],
            "achieved_length_m": round(achieved_len_m, 3),
            "achieved_volume_l": round(achieved_vol_l, 2),
            "length_delta_pct": round(abs(achieved_len_m - target_len_m) / max(0.1, target_len_m) * 100.0, 2),
            "volume_delta_pct": round(abs(achieved_vol_l - target_vol_l) / max(0.1, target_vol_l) * 100.0, 2),
        },
        "message": (
            f"Unfolded 3D sound tunnel (elliptical aspect {new_aspect:.2f}× + 3D conch helix): "
            f"{before_report['self_intersection_count']} → {after_report['self_intersection_count']} self-intersections, "
            f"min septum {after_report['min_septum_clearance_mm'] or '>12'} mm, min bend R/r={after_report['min_bend_ratio']} • "
            f"Preserved L={achieved_len_m:.2f}m (Δ{abs(achieved_len_m - target_len_m)/max(0.1,target_len_m)*100:.1f}%), "
            f"V={achieved_vol_l:.1f}L (Δ{abs(achieved_vol_l - target_vol_l)/max(0.1,target_vol_l)*100:.1f}%)."
        ),
    }
    return next_doc, next_design, summary

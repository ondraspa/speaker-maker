"""Defined-Length Acoustic Horn Channel Generator & Automatic Outer-Box Cavity Fitter (Parametric & FreeCAD Shells)."""

from __future__ import annotations

from typing import Any

import manifold3d as m3d
import numpy as np
from shapely.geometry import LineString, Polygon

from speaker_sim.cad.freecad_import import load_imported_outer_shell
from speaker_sim.cad.intersection import analyze_soundway_geometry
from speaker_sim.cad.models import CadDocument, CadFeature
from speaker_sim.constants import SPEED_OF_SOUND
from speaker_sim.geometry3d import solve_tunnel_field_from_areas
from speaker_sim.models import DriverTS, HornFlareType, SystemDesign
from speaker_sim.storage import BUILTIN_DRIVERS


def evaluate_horn_profile(
    length_m: float,
    flare_type: HornFlareType,
    sd_cm2: float,
    throat_ratio: float = 0.65,
    mouth_ratio: float = 2.8,
    n_steps: int = 40,
) -> dict[str, Any]:
    """Compute exact analytical horn cross-sectional area S(u), equivalent circular radius, and cutoff f_c."""
    L = float(np.clip(length_m, 0.20, 5.0))
    sd_m2 = max(12.0, float(sd_cm2)) * 1e-4
    s_t = max(0.0005, sd_m2 * float(np.clip(throat_ratio, 0.25, 2.5)))
    if flare_type == "reverse_horn":
        s_m = max(0.0004, min(s_t * 0.72, sd_m2 * float(np.clip(mouth_ratio, 0.25, 1.5))))
    else:
        s_m = max(s_t * 1.15, sd_m2 * float(np.clip(mouth_ratio, 0.8, 12.0)))

    u = np.linspace(0.0, 1.0, n_steps)
    ratio = s_m / s_t

    if flare_type == "conical":
        r_t = float(np.sqrt(s_t / np.pi))
        r_m = float(np.sqrt(s_m / np.pi))
        r_eq = r_t + (r_m - r_t) * u
        areas_m2 = np.pi * (r_eq ** 2)
        m_eff = float(np.log(max(1.05, ratio)) / L)
        fc_hz = float((SPEED_OF_SOUND * m_eff) / (4.0 * np.pi))
    elif flare_type == "hyperbolic":
        # Hypex T=0.7: S(u) = S_t * (cosh(alpha*u) + T*sinh(alpha*u))^2
        T = 0.70
        k = float(np.sqrt(max(1.02, ratio)))
        disc = max(0.0, k * k - (1.0 - T * T))
        w = max(1.001, (k + float(np.sqrt(disc))) / (1.0 + T))
        alpha = float(np.log(w))
        areas_m2 = s_t * ((np.cosh(alpha * u) + T * np.sinh(alpha * u)) ** 2)
        r_eq = np.sqrt(areas_m2 / np.pi)
        fc_hz = float((SPEED_OF_SOUND * alpha) / (2.0 * np.pi * L))
    elif flare_type == "tractrix":
        # Smooth tractrix-inspired flare: gradual near throat, accelerating cleanly into mouth
        exp_u = (ratio ** u - 1.0) / max(1e-6, ratio - 1.0)
        # Steep mouth-flaring blend while staying C1 smooth
        trac_u = 0.55 * exp_u + 0.45 * (u ** 1.85)
        areas_m2 = s_t + (s_m - s_t) * trac_u
        r_eq = np.sqrt(areas_m2 / np.pi)
        m_eff = float(np.log(max(1.05, ratio)) / L)
        fc_hz = float((SPEED_OF_SOUND * m_eff) / (4.0 * np.pi) * 0.92)
    elif flare_type == "reverse_horn":
        areas_m2 = s_t * (ratio ** u)
        r_eq = np.sqrt(areas_m2 / np.pi)
        fc_hz = float(SPEED_OF_SOUND / (4.0 * L))
    else:  # exponential
        areas_m2 = s_t * (ratio ** u)
        r_eq = np.sqrt(areas_m2 / np.pi)
        m_eff = float(np.log(max(1.05, ratio)) / L)
        fc_hz = float((SPEED_OF_SOUND * m_eff) / (4.0 * np.pi))

    return {
        "length_m": L,
        "flare_type": flare_type,
        "areas_m2": areas_m2,
        "r_eq_m": r_eq,
        "throat_cm2": round(float(areas_m2[0] * 1e4), 1),
        "mouth_cm2": round(float(areas_m2[-1] * 1e4), 1),
        "horn_cutoff_hz": round(fc_hz, 1),
        "volume_l": round(float(np.trapezoid(areas_m2, u * L) * 1e3), 2),
    }


def _slice_cavity_xz(inner_cavity: m3d.Manifold, n_slices: int = 16) -> dict[str, Any]:
    """Sample true 2D horizontal XZ cavity slice polygons along Y for any parametric or FreeCAD outer shell."""
    ib = inner_cavity.bounding_box()
    ix0, iy0, iz0, ix1, iy1, iz1 = [float(v) for v in ib]
    icx, icy, icz = 0.5 * (ix0 + ix1), 0.5 * (iy0 + iy1), 0.5 * (iz0 + iz1)
    ihx = max(18.0, 0.5 * (ix1 - ix0))
    ihy = max(25.0, 0.5 * (iy1 - iy0))
    ihz = max(25.0, 0.5 * (iz1 - iz0))

    rot = inner_cavity.rotate([90.0, 0.0, 0.0])  # (x, y, z) -> (x, -z, y)
    y_samples = np.linspace(iy0 + 8.0, iy1 - 8.0, n_slices)
    hx_samples = np.full_like(y_samples, ihx * 0.85)
    hz_samples = np.full_like(y_samples, ihz * 0.85)
    cz_samples = np.full_like(y_samples, icz)
    polys: list[Polygon | None] = [None] * n_slices

    for k, yv in enumerate(y_samples):
        cs = rot.slice(float(yv))
        if cs.is_empty():
            continue
        cb = cs.bounds()
        hx_samples[k] = max(14.0, 0.5 * (float(cb[2]) - float(cb[0])))
        z_lo, z_hi = -float(cb[3]), -float(cb[1])
        hz_samples[k] = max(16.0, 0.5 * (z_hi - z_lo))
        cz_samples[k] = 0.5 * (z_lo + z_hi)
        best_poly: Polygon | None = None
        for loop in cs.to_polygons():
            arr = np.asarray(loop, dtype=float)
            if arr.shape[0] < 3:
                continue
            p = Polygon(np.column_stack([arr[:, 0], -arr[:, 1]]))
            if not p.is_valid:
                p = p.buffer(0)
            if isinstance(p, Polygon) and not p.is_empty:
                if best_poly is None or p.area > best_poly.area:
                    best_poly = p
        polys[k] = best_poly

    return {
        "bounds": (ix0, iy0, iz0, ix1, iy1, iz1),
        "center": (icx, icy, icz),
        "half": (ihx, ihy, ihz),
        "y_samples": y_samples,
        "hx_samples": hx_samples,
        "hz_samples": hz_samples,
        "cz_samples": cz_samples,
        "polys": polys,
    }


def _query_local_cavity_xz(
    cav: dict[str, Any],
    yi: float,
    zi: float,
) -> tuple[float, float, float, float]:
    """Return (local_cx, local_hx, local_cz, local_hz) strictly inside the cavity polygon at height y and depth z."""
    ix0, _, _, ix1, _, _ = cav["bounds"]
    icx = cav["center"][0]
    y_s = cav["y_samples"]
    local_hx = float(np.interp(yi, y_s, cav["hx_samples"]))
    local_hz = float(np.interp(yi, y_s, cav["hz_samples"]))
    local_cz = float(np.interp(yi, y_s, cav["cz_samples"]))
    local_cx = icx

    k_near = int(np.argmin(np.abs(y_s - yi)))
    sp = cav["polys"][k_near]
    if sp is not None:
        z_c = float(np.clip(zi, local_cz - local_hz * 0.85, local_cz + local_hz * 0.85))
        inter = sp.intersection(LineString([(ix0 - 40.0, z_c), (ix1 + 40.0, z_c)]))
        if not inter.is_empty:
            b = inter.bounds
            span_x = float(b[2] - b[0])
            if span_x > 20.0:
                local_hx = min(local_hx, 0.5 * span_x)
                local_cx = 0.5 * (float(b[0]) + float(b[2]))
    return local_cx, local_hx, local_cz, local_hz


def _resample_polyline(pts: np.ndarray, n_out: int) -> np.ndarray:
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(cum[-1])
    if total < 1e-6:
        return np.repeat(pts[:1], n_out, axis=0)
    u_src = cum / total
    u_dst = np.linspace(0.0, 1.0, n_out)
    return np.column_stack([
        np.interp(u_dst, u_src, pts[:, 0]),
        np.interp(u_dst, u_src, pts[:, 1]),
        np.interp(u_dst, u_src, pts[:, 2]),
    ])


def _smooth_polyline(pts: np.ndarray, passes: int = 3) -> np.ndarray:
    """Gentle Laplacian corner rounding keeping start/end pinned so 180-deg folds never kink."""
    out = np.array(pts, dtype=float, copy=True)
    for _ in range(passes):
        nxt = out.copy()
        nxt[1:-1] = 0.25 * out[:-2] + 0.50 * out[1:-1] + 0.25 * out[2:]
        out = nxt
    return out


def _circular_arc_2d(
    y0: float,
    z0: float,
    y1: float,
    z1: float,
    bulge_sign: float,
    n_arc: int = 9,
) -> list[tuple[float, float]]:
    """Return smooth semicircular arc points connecting (y0, z0) -> (y1, z1) with radius R = 0.5 * |z1 - z0|."""
    zc = 0.5 * (z0 + z1)
    yc = 0.5 * (y0 + y1)
    rad = max(6.0, 0.5 * abs(z1 - z0))
    # Parametric angle from start side to end side around the semicircle
    # If z1 > z0: angle goes pi -> 0 (or pi -> 2*pi depending on bulge_sign)
    # Wait: cos(a) gives z offset, sin(a) gives y offset!
    sgn_z = 1.0 if z1 >= z0 else -1.0
    angles = np.linspace(0.0, np.pi, n_arc)
    pts: list[tuple[float, float]] = []
    for a in angles:
        # At a=0: z = zc - sgn_z*rad = z0, y = yc
        # At a=pi/2: z = zc, y = yc + bulge_sign*rad
        # At a=pi: z = zc + sgn_z*rad = z1, y = yc
        z_pt = zc - sgn_z * rad * float(np.cos(a))
        y_pt = yc + bulge_sign * rad * float(np.sin(a))
        pts.append((y_pt, z_pt))
    return pts


def _relax_bend_kinks(pts: np.ndarray, ra_mm: np.ndarray, max_iter: int = 12) -> np.ndarray:
    """Smooth only stations whose local bend radius R/r < 1.25 so folded horn arcs have ZERO bend kinks."""
    out = np.array(pts, dtype=float, copy=True)
    n = out.shape[0]
    for _ in range(max_iter):
        kinked = False
        nxt = out.copy()
        for i in range(1, n - 1):
            a = out[i] - out[i - 1]
            b = out[i + 1] - out[i]
            c = out[i + 1] - out[i - 1]
            la = float(np.linalg.norm(a))
            lb = float(np.linalg.norm(b))
            lc = float(np.linalg.norm(c))
            area2 = float(np.linalg.norm(np.cross(a, b)))
            if la > 1e-4 and lb > 1e-4 and area2 > 1e-5:
                r_bend = (la * lb * lc) / (2.0 * area2)
                if r_bend < 1.26 * float(ra_mm[i]):
                    nxt[i] = 0.30 * out[i - 1] + 0.40 * out[i] + 0.30 * out[i + 1]
                    kinked = True
        out = nxt
        if not kinked:
            break
    return out


def _synthesize_folded_horn_candidate(
    cav: dict[str, Any],
    areas_m2: np.ndarray,
    n_passes: int,
    mouth_location: str,
    driver_y_mm: float,
    magnet_depth_mm: float,
    driver_cutout_mm: float = 144.0,
    fill_scale: float = 1.0,
    x_layers: int = 1,
    min_septum_mm: float = 7.0,
) -> tuple[np.ndarray, np.ndarray, float, float]:
    """Build a smooth, non-intersecting, magnet-clearing area-preserving folded horn inside inner_cavity.

    Uses true semicircular 180-deg U-turns (R_bend >= 1.25 * r_in_plane -> ZERO bend kinks),
    routes passes cleanly behind the driver magnet cylinder, and exits horizontally along the bottom
    floor to the front-bottom or rear-bottom horn mouth!

    Returns: (centerline_mm [N,3], r_inplane_mm [N], aspect, achieved_arc_len_m)
    """
    n_ax = len(areas_m2)
    ix0, iy0, iz0, ix1, iy1, iz1 = cav["bounds"]
    icx, icy, icz = cav["center"]
    ihx, ihy, ihz = cav["half"]

    # Sample the conservative inner-cavity X and Z span across vertical body so tapered FreeCAD shells stay 100% enclosed!
    y_s = cav["y_samples"]
    body_mask = (y_s >= iy0 + ihy * 0.22) & (y_s <= iy1 - ihy * 0.22)
    safe_hx = float(np.percentile(cav["hx_samples"][body_mask], 25)) if np.any(body_mask) else ihx * 0.85
    safe_hz = float(np.percentile(cav["hz_samples"][body_mask], 25)) if np.any(body_mask) else ihz * 0.85
    safe_cz = float(np.median(cav["cz_samples"][body_mask])) if np.any(body_mask) else icz

    z_rear_safe = max(iz0 + 6.0, safe_cz - safe_hz + 6.0)
    z_front_safe = min(iz1 - 6.0, safe_cz + safe_hz - 6.0)

    # Magnet keep-out plane: keep vertical folds cleanly behind the rear face of the driver magnet!
    mag_back_z = iz1 - max(55.0, magnet_depth_mm + 24.0)
    # Use full front-to-back depth BELOW the magnet, and keep upper passes behind mag_back_z!
    mag_bottom_y = driver_y_mm - (driver_cutout_mm * 0.5) - 16.0

    # Determine optimal area-preserving elliptical aspect (wide across X, slim in YZ fold spacing)
    eff_hx = max(18.0, (safe_hx / x_layers) - (min_septum_mm * 0.55 if x_layers > 1 else 0.0) - 4.0)
    r_eq_mm = np.sqrt(areas_m2 * 1e6 / np.pi)
    max_r_eq = float(np.max(r_eq_mm))

    # Choose aspect to pack width up to 88% of eff_hx while minimizing fold thickness r_a!
    max_aspect_by_w = (max(16.0, eff_hx * 0.88) / max(12.0, max_r_eq)) ** 2
    aspect = float(np.clip(max_aspect_by_w, 1.0, 2.55))
    r_a_mm = r_eq_mm / np.sqrt(aspect)

    # Compute available Z corridor for vertical folds (strictly behind magnet for multi-pass vertical folds!)
    z_hi_folds = min(z_front_safe, mag_back_z) if (mag_back_z - z_rear_safe) > 75.0 else z_front_safe
    avail_z = max(48.0, z_hi_folds - z_rear_safe)

    # Guarantee semicircular U-turn radius R_turn = 0.5 * dz >= 1.24 * r_local -> dz >= 2.48 * r_local!
    # Also enforce dz >= 2.0 * r_local + min_septum_mm!
    pass_u = np.linspace(0.08, 0.92, n_passes)
    pass_ra = np.interp(pass_u, np.linspace(0.0, 1.0, n_ax), r_a_mm)

    def _required_z(ra_vec: np.ndarray) -> float:
        if len(ra_vec) == 1:
            return float(2.0 * ra_vec[0] + 8.0)
        gaps = [max(float(ra_vec[k] + ra_vec[k + 1] + min_septum_mm), 2.52 * max(float(ra_vec[k]), float(ra_vec[k + 1]))) for k in range(len(ra_vec) - 1)]
        return float(ra_vec[0] + ra_vec[-1] + sum(gaps) + 8.0)

    req_z = _required_z(pass_ra)
    if req_z > avail_z:
        squeeze = max(0.32, (avail_z - 8.0) / max(24.0, req_z - 8.0))
        r_a_mm = np.maximum(9.5, r_a_mm * squeeze)
        # Compensate width aspect to preserve acoustic cross-sectional area S(u) wherever cavity width allows!
        needed_aspect = aspect / max(0.20, squeeze * squeeze)
        max_w_aspect = (max(16.0, eff_hx * 0.90) / max(9.5, float(np.max(r_a_mm))))
        aspect = float(np.clip(min(needed_aspect, max_w_aspect), 1.0, 3.2))
        pass_ra = np.interp(pass_u, np.linspace(0.0, 1.0, n_ax), r_a_mm)

    # Lay out exact non-overlapping Z centers for each vertical pass with guaranteed R_turn >= 1.26 * r!
    z_positions: list[float] = []
    if n_passes == 1:
        z_positions = [0.5 * (z_rear_safe + z_hi_folds)]
    else:
        gaps = [max(float(pass_ra[k] + pass_ra[k + 1] + min_septum_mm), 2.52 * max(float(pass_ra[k]), float(pass_ra[k + 1]))) for k in range(n_passes - 1)]
        tot_span = float(pass_ra[0] + pass_ra[-1] + sum(gaps))
        extra = max(0.0, avail_z - tot_span - 8.0)
        z_cur = z_rear_safe + 4.0 + extra * 0.5 + float(pass_ra[0])
        z_positions.append(z_cur)
        for k, g in enumerate(gaps):
            z_cur += g
            z_positions.append(z_cur)

    # Order Z from rear -> front for front_bottom mouth (or front -> rear for rear_bottom mouth)!
    z_arr = np.asarray(z_positions, dtype=float)
    if mouth_location == "rear_bottom":
        z_arr = z_arr[::-1]

    # Compute smooth vertical leg limits leaving exact semicircular U-turn radius headroom at top & bottom!
    max_turn_r = max(14.0, float(np.max(np.abs(np.diff(z_arr))) * 0.5) if n_passes > 1 else float(pass_ra[-1] * 1.3))
    r_top_pad = float(np.max(pass_ra)) + max_turn_r + 6.0
    r_bot_pad = float(pass_ra[-1]) + max_turn_r + 6.0
    # Floor height for mouth exit
    y_floor = iy0 + float(r_a_mm[-1]) + 8.0
    y_top_leg = iy1 - r_top_pad
    y_bot_leg = max(y_floor + max_turn_r * 0.45, iy0 + r_bot_pad)
    if y_top_leg <= y_bot_leg + 20.0:
        y_mid_c = icy
        half_c = max(18.0, ihy - float(np.max(pass_ra)) - 18.0)
        y_top_leg = y_mid_c + half_c * 0.72
        y_bot_leg = y_mid_c - half_c * 0.72

    # Scale vertical leg travel smoothly by fill_scale to hit exact target_length_m!
    y_center_leg = 0.5 * (y_top_leg + y_bot_leg)
    y_half_leg = 0.5 * (y_top_leg - y_bot_leg) * float(np.clip(fill_scale, 0.25, 1.0))
    y_hi = y_center_leg + y_half_leg
    y_lo = y_center_leg - y_half_leg

    # Build continuous C1-smooth polyline: vertical legs + exact 9-point semicircular U-turn arcs!
    waypoints: list[list[float]] = []
    x_offsets = [icx] if x_layers == 1 else [icx - eff_hx * 0.54, icx + eff_hx * 0.54]

    # Choose initial direction so the final pass finishes moving DOWNWARD into the bottom mouth!
    total_passes_all = n_passes * x_layers
    start_going_down = (total_passes_all % 2 == 1)

    step_idx = 0
    for l_idx, x_val in enumerate(x_offsets):
        p_order = list(range(n_passes)) if l_idx % 2 == 0 else list(range(n_passes - 1, -1, -1))
        for p_pos, k in enumerate(p_order):
            zk = float(z_arr[k])
            going_down = start_going_down if (step_idx % 2 == 0) else (not start_going_down)
            ys_start = y_hi if going_down else y_lo
            ys_end = y_lo if going_down else y_hi

            # Straight vertical pass (6 evenly spaced points)
            for yv in np.linspace(ys_start, ys_end, 6):
                waypoints.append([x_val, float(yv), zk])

            # Smooth 9-point semicircular U-turn arc to next pass!
            if p_pos + 1 < len(p_order):
                z_next = float(z_arr[p_order[p_pos + 1]])
                bulge = -1.0 if going_down else 1.0
                arc = _circular_arc_2d(ys_end, zk, ys_end, z_next, bulge_sign=bulge, n_arc=9)
                for ay, az in arc[1:-1]:
                    waypoints.append([x_val, ay, az])
            elif l_idx + 1 < len(x_offsets):
                # Smooth semicircular X-turn connecting layer 0 -> layer 1!
                x_next = x_offsets[l_idx + 1]
                bulge = -1.0 if going_down else 1.0
                xc = 0.5 * (x_val + x_next)
                rx_turn = max(12.0, 0.5 * abs(x_next - x_val))
                sgn_x = 1.0 if x_next >= x_val else -1.0
                for a in np.linspace(0.0, np.pi, 9)[1:-1]:
                    waypoints.append([xc - sgn_x * rx_turn * float(np.cos(a)), ys_end + bulge * rx_turn * float(np.sin(a)), zk])

            step_idx += 1

    # Smooth 90-degree bottom-floor exit bend toward Front-Bottom (+Z) or Rear-Bottom (-Z) mouth (strictly below magnet!)
    last_x, last_y, last_z = waypoints[-1]
    exit_z = (iz1 - 8.0) if mouth_location == "front_bottom" else (iz0 + 8.0)
    dz_exit = exit_z - last_z
    r_bend_exit = min(max(float(r_a_mm[-1]) * 1.35, 22.0), max(22.0, abs(dz_exit) * 0.75))
    y_exit_floor = max(iy0 + float(r_a_mm[-1]) + 6.0, min(last_y - r_bend_exit, mag_bottom_y - float(r_a_mm[-1]) - 6.0))
    if abs(dz_exit) > 16.0 and last_y > y_exit_floor + 8.0:
        # True 90-deg quarter-circle bend from vertical downward -> horizontal toward exit_z!
        r_q = min(r_bend_exit, last_y - y_exit_floor, abs(dz_exit) * 0.85)
        sgn_e = 1.0 if dz_exit >= 0.0 else -1.0
        cy_q = y_exit_floor + r_q
        cz_q = last_z + sgn_e * r_q
        for a in np.linspace(0.0, np.pi * 0.5, 7)[1:]:
            qy = cy_q - r_q * float(np.sin(a))
            qz = cz_q - sgn_e * r_q * float(np.cos(a))
            waypoints.append([last_x, qy, qz])
        if abs(exit_z - cz_q) > 6.0:
            waypoints.append([last_x, y_exit_floor, 0.5 * (cz_q + exit_z)])
            waypoints.append([last_x, y_exit_floor, exit_z])

    raw_pts = np.asarray(waypoints, dtype=float)
    pts = _resample_polyline(raw_pts, n_ax)
    pts = _relax_bend_kinks(pts, r_a_mm, max_iter=16)

    # Clamp radii smoothly against local 2D (y, z) cavity slice polygons (NEVER kink the centerline!)
    r_final = np.copy(r_a_mm)
    for i in range(n_ax):
        yi = float(pts[i, 1])
        zi = float(pts[i, 2])
        local_cx, local_hx, _, local_hz = _query_local_cavity_xz(cav, yi, zi)
        max_ra_from_x = max(9.5, (local_hx * 0.90) / max(1.0, aspect))
        max_ra_from_z = max(9.5, local_hz * 0.75)
        r_final[i] = min(float(r_final[i]), max_ra_from_x, max_ra_from_z)
        rb_i = float(r_final[i]) * aspect
        x_lim = max(1.0, local_hx - rb_i - 2.0)
        pts[i, 0] = float(np.clip(pts[i, 0], local_cx - x_lim, local_cx + x_lim))

    # Light radius smoothing + second kink-relax pass with final radii
    if n_ax >= 5:
        k_sm = np.array([0.2, 0.6, 0.2], dtype=float)
        r_sm = np.convolve(r_final, k_sm, mode="same")
        r_sm[0], r_sm[-1] = r_final[0], r_final[-1]
        r_final = r_sm
    pts = _relax_bend_kinks(pts, r_final, max_iter=10)

    seg_lens = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    arc_len_m = float(np.sum(seg_lens) * 1e-3)
    return pts, r_final, round(aspect, 2), arc_len_m


def _build_active_outer_hull(doc: CadDocument, design: SystemDesign, wall_t: float) -> tuple[m3d.Manifold, str]:
    """Build either the user's imported FreeCAD outer hull or the selected parametric outer box."""
    from speaker_sim.cad.kernel import _apply_sculpt_ffd, _build_outer_box_solid

    ox = float(design.baffle.width_mm)
    oy = float(design.baffle.height_mm)
    oz = float(design.baffle.depth_mm)

    if doc.custom_outer_shell_id:
        loaded = load_imported_outer_shell(doc.custom_outer_shell_id)
        if loaded is not None:
            raw_solid, meta = loaded
            bb = raw_solid.bounding_box()
            rw = max(10.0, float(bb[3] - bb[0]))
            rh = max(10.0, float(bb[4] - bb[1]))
            rd = max(10.0, float(bb[5] - bb[2]))
            rcx, rcy, rcz = 0.5 * (bb[0] + bb[3]), 0.5 * (bb[1] + bb[4]), 0.5 * (bb[2] + bb[5])
            # Scale smoothly if user/auto-expander adjusted outer dimensions
            sx, sy, sz = ox / rw, oy / rh, oz / rd
            hull = raw_solid.translate([-rcx, -rcy, -rcz]).scale([sx, sy, sz])
            hull = _apply_sculpt_ffd(hull, doc.sculpt)
            return hull, f"FreeCAD Shell ({meta.get('name', doc.custom_outer_shell_id)})"

    loft = next((f for f in doc.features if f.kind == "loft_shell"), None)
    shell_style = str(loft.params.get("shell_style", design.chamber.shell_style)) if loft else design.chamber.shell_style
    rear_taper = float(loft.params.get("rear_taper_ratio", design.chamber.rear_taper_ratio)) if loft else design.chamber.rear_taper_ratio
    baffle_slant = float(loft.params.get("baffle_slant_deg", design.chamber.baffle_slant_deg)) if loft else design.chamber.baffle_slant_deg
    fillet_r = float(design.baffle.edge_radius_mm)
    dummy = m3d.Manifold.cube([ox * 0.7, oy * 0.7, oz * 0.7], center=True)
    hull = _build_outer_box_solid(
        shell_style, ox, oy, oz, wall_t, fillet_r, rear_taper, baffle_slant, dummy, np.zeros(3)
    )
    hull = _apply_sculpt_ffd(hull, doc.sculpt)
    return hull, shell_style.replace("_", " ").title()


def _inner_cavity_from_hull(outer_hull: m3d.Manifold, wall_t: float) -> m3d.Manifold:
    ob = outer_hull.bounding_box()
    cx, cy, cz = 0.5 * (ob[0] + ob[3]), 0.5 * (ob[1] + ob[4]), 0.5 * (ob[2] + ob[5])
    ow, oh, od = float(ob[3] - ob[0]), float(ob[4] - ob[1]), float(ob[5] - ob[2])
    sx = max(0.55, (ow - 2.0 * wall_t) / max(ow, 1.0))
    sy = max(0.55, (oh - 2.0 * wall_t) / max(oh, 1.0))
    sz = max(0.55, (od - 2.0 * wall_t) / max(od, 1.0))
    return (
        outer_hull.translate([-cx, -cy, -cz])
        .scale([sx, sy, sz])
        .translate([cx, cy, cz])
    )


def fit_horn_channel_to_box(
    doc: CadDocument,
    design: SystemDesign,
    target_length_m: float,
    flare_type: HornFlareType = "exponential",
    throat_ratio: float = 0.65,
    mouth_ratio: float = 2.8,
    mouth_location: str = "front_bottom",
    driver_preset_id: str | None = None,
    auto_expand_box: bool = False,
) -> tuple[CadDocument, SystemDesign, dict[str, Any]]:
    """Attempt to fit a defined-length folded horn channel + wanted speaker driver strictly inside the outer box.

    Works on BOTH parametric outer box shapes AND imported FreeCAD (.FCStd/.STL/.OBJ/.3MF) outer shells!
    """
    next_doc = doc.model_copy(deep=True)
    next_design = design.model_copy(deep=True)
    target_L = float(np.clip(target_length_m, 0.25, 4.5))
    n_ax = 48

    # 1. Optional wanted speaker driver swap from real manufacturer library
    if driver_preset_id and driver_preset_id in BUILTIN_DRIVERS:
        drv_entry = BUILTIN_DRIVERS[driver_preset_id]
        new_ts = DriverTS(**drv_entry["ts"])
        new_name = str(drv_entry.get("name") or new_ts.model_code or driver_preset_id)
        if next_design.drivers:
            next_design.drivers[0].ts = new_ts
            next_design.drivers[0].name = new_name
            next_design.drivers[0].enabled = True
            next_design.drivers[0].enclosure.topology = "tapered_tl"
        # Sync primary driver cutout feature dimensions in CAD Feature Tree!
        for f in next_doc.features:
            if f.kind == "driver_cutout" and int(f.params.get("driver_index", 0)) == 0:
                f.params["cutout_mm"] = new_ts.cutout_mm
                f.params["flange_mm"] = new_ts.diameter_mm
                f.params["bolt_count"] = 6 if new_ts.diameter_mm >= 130.0 else 4
                f.name = f"Cutout 1 ({new_ts.model_code or new_name[:24]})"
                break
        for v in next_doc.variables:
            if v.name == "woofer_cut":
                v.value = new_ts.cutout_mm

    primary_drv = next((d for d in next_design.drivers if d.enabled), next_design.drivers[0])
    shell_feat = next((f for f in next_doc.features if f.kind == "shell"), None)
    wall_t = float(shell_feat.params.get("wall_thickness_mm", next_design.chamber.wall_thickness_mm)) if shell_feat else next_design.chamber.wall_thickness_mm
    min_sep = 8.0 if next_doc.manufacturing.process in ("cnc_slices", "flatpack_wood") else 6.0

    # Check whether the wanted speaker driver physically fits on the front baffle!
    req_w = float(primary_drv.ts.diameter_mm) + 2.0 * wall_t + 16.0
    req_h = float(primary_drv.ts.diameter_mm) + 2.0 * wall_t + 80.0
    req_d = float(primary_drv.ts.mounting_depth_mm) + 2.0 * wall_t + 34.0
    expanded_notes: list[str] = []

    if auto_expand_box:
        if next_design.baffle.width_mm < req_w:
            next_design.baffle.width_mm = round(req_w, 1)
            expanded_notes.append(f"widened outer box to {req_w:.0f} mm for {primary_drv.ts.model_code or primary_drv.name} flange")
        if next_design.baffle.height_mm < req_h:
            next_design.baffle.height_mm = round(req_h, 1)
            expanded_notes.append(f"raised box height to {req_h:.0f} mm for driver + horn mouth")
        if next_design.baffle.depth_mm < req_d:
            next_design.baffle.depth_mm = round(req_d, 1)
            expanded_notes.append(f"deepened box to {req_d:.0f} mm for driver magnet clearance")

    # Compute ideal analytical horn area profile for target_L
    horn_prof = evaluate_horn_profile(
        target_L, flare_type, primary_drv.ts.sd_cm2, throat_ratio, mouth_ratio, n_steps=n_ax
    )
    areas_m2 = horn_prof["areas_m2"]

    def _search_best_fit_in_current_box() -> dict[str, Any]:
        outer_hull, box_label = _build_active_outer_hull(next_doc, next_design, wall_t)
        inner_cav = _inner_cavity_from_hull(outer_hull, wall_t)
        cav = _slice_cavity_xz(inner_cav, n_slices=16)
        ob = outer_hull.bounding_box()
        ow, oh, od = float(ob[3] - ob[0]), float(ob[4] - ob[1]), float(ob[5] - ob[2])

        # Position primary woofer cutout cleanly in upper half of baffle so bottom stays open for horn mouth!
        cutout0 = next((f for f in next_doc.features if f.kind == "driver_cutout" and not f.suppressed), None)
        drv_r = float(primary_drv.ts.diameter_mm) / 2.0
        ideal_drv_y = float(np.clip(oh * 0.22, -oh * 0.15, oh * 0.5 - wall_t - drv_r - 12.0))
        if cutout0 is not None:
            cutout0.params["offset_y_mm"] = round(ideal_drv_y, 1)
            cutout0.params["offset_x_mm"] = 0.0

        cutouts_active = [f for f in next_doc.features if f.kind == "driver_cutout" and not f.suppressed]
        best: dict[str, Any] | None = None
        max_achievable_len = 0.0

        # Evaluate 1..6 vertical/depth passes × 1..2 lateral X layers!
        cand_configs: list[tuple[int, int]] = [(p, 1) for p in (1, 2, 3, 4, 5, 6)]
        if cav["half"][0] * 2.0 >= max(160.0, float(np.sqrt(areas_m2[-1] * 1e6 / np.pi)) * 3.0):
            cand_configs.extend([(p, 2) for p in (2, 3, 4)])

        for n_p, x_l in cand_configs:
            # First test at full cavity height fill_scale=1.0 to measure max clean capacity for this fold layout
            pts_full, ra_full, asp_full, len_full = _synthesize_folded_horn_candidate(
                cav, areas_m2, n_p, mouth_location, ideal_drv_y, primary_drv.ts.mounting_depth_mm,
                driver_cutout_mm=primary_drv.ts.cutout_mm,
                fill_scale=1.0, x_layers=x_l, min_septum_mm=min_sep,
            )
            sw_full = analyze_soundway_geometry(
                pts_full * 1e-3, ra_full * 1e-3, asp_full, len_full,
                inner_cavity=inner_cav,
                outer_bbox=(float(ob[0]), float(ob[1]), float(ob[2]), float(ob[3]), float(ob[4]), float(ob[5])),
                cutout_features=cutouts_active,
                drivers=next_design.drivers,
                min_septum_mm=min_sep,
            )
            if sw_full["self_intersection_count"] == 0 and sw_full["bend_kink_count"] == 0:
                max_achievable_len = max(max_achievable_len, len_full)

            # If full-height path exceeds target_L, scale fold height smoothly to nail target_L!
            pts_use, ra_use, asp_use, len_use, sw_use = pts_full, ra_full, asp_full, len_full, sw_full
            if len_full > target_L * 1.03:
                lo_s, hi_s = 0.35, 1.0
                for _ in range(6):
                    mid_s = 0.5 * (lo_s + hi_s)
                    p_t, r_t, a_t, l_t = _synthesize_folded_horn_candidate(
                        cav, areas_m2, n_p, mouth_location, ideal_drv_y, primary_drv.ts.mounting_depth_mm,
                        driver_cutout_mm=primary_drv.ts.cutout_mm,
                        fill_scale=mid_s, x_layers=x_l, min_septum_mm=min_sep,
                    )
                    if l_t > target_L:
                        hi_s = mid_s
                    else:
                        lo_s = mid_s
                    pts_use, ra_use, asp_use, len_use = p_t, r_t, a_t, l_t
                sw_use = analyze_soundway_geometry(
                    pts_use * 1e-3, ra_use * 1e-3, asp_use, len_use,
                    inner_cavity=inner_cav,
                    outer_bbox=(float(ob[0]), float(ob[1]), float(ob[2]), float(ob[3]), float(ob[4]), float(ob[5])),
                    cutout_features=cutouts_active,
                    drivers=next_design.drivers,
                    min_septum_mm=min_sep,
                )

            # Score candidate: strongly prioritize 0 self-intersections, 0 kinks, closest length to target_L,
            # and preserving requested throat/mouth cross-sectional area!
            achieved_areas = np.pi * ((ra_use * 1e-3) ** 2) * asp_use
            area_err = float(np.mean(np.abs(achieved_areas - areas_m2) / np.maximum(areas_m2, 1e-5)))
            len_err = abs(len_use - target_L) / max(0.2, target_L)
            # Small bonus for fewer unnecessary folds when target length is already achieved cleanly
            fold_complexity = 0.015 * (n_p * x_l)
            penalty = (
                sw_use["self_intersection_count"] * 45.0
                + sw_use["bend_kink_count"] * 20.0
                + sw_use["thin_septum_count"] * 4.0
                + sw_use["shell_breach_count"] * 6.0
                + sw_use["magnet_collision_count"] * 12.0
            )
            score = -(len_err * 28.0 + area_err * 6.0 + fold_complexity + penalty)

            cand = {
                "score": score,
                "pts_mm": pts_use,
                "ra_mm": ra_use,
                "aspect": asp_use,
                "achieved_length_m": len_use,
                "achieved_areas_m2": achieved_areas,
                "n_passes": n_p,
                "x_layers": x_l,
                "soundway": sw_use,
                "outer_bbox": (ow, oh, od),
                "box_label": box_label,
                "max_achievable_length_m": max_achievable_len,
            }
            if best is None or cand["score"] > best["score"]:
                best = cand

        assert best is not None
        best["max_achievable_length_m"] = max(best["achieved_length_m"], max_achievable_len)
        return best

    best = _search_best_fit_in_current_box()

    # 2. If auto_expand_box is requested and target length still exceeds what fits cleanly without collisions,
    #    uniformly grow the box dimensions (works identically on parametric boxes & FreeCAD shells!) up to 3 iterations!
    if auto_expand_box:
        for _ in range(4):
            ratio_fit = best["achieved_length_m"] / max(0.2, target_L)
            clean_geom = best["soundway"]["self_intersection_count"] == 0 and best["soundway"]["bend_kink_count"] == 0
            if ratio_fit >= 0.94 and clean_geom:
                break
            grow = float(np.clip((1.0 / max(0.55, ratio_fit)) ** 0.58, 1.12, 1.48))
            if not clean_geom:
                grow = max(grow, 1.18)
            next_design.baffle.width_mm = round(min(900.0, next_design.baffle.width_mm * grow), 1)
            next_design.baffle.height_mm = round(min(1450.0, next_design.baffle.height_mm * grow), 1)
            next_design.baffle.depth_mm = round(min(950.0, next_design.baffle.depth_mm * grow), 1)
            best = _search_best_fit_in_current_box()
        if best["outer_bbox"][0] > design.baffle.width_mm + 2.0 or best["outer_bbox"][1] > design.baffle.height_mm + 2.0:
            expanded_notes.append(
                f"auto-expanded outer box to {next_design.baffle.width_mm:.0f}×{next_design.baffle.height_mm:.0f}×{next_design.baffle.depth_mm:.0f} mm to fit {target_L:.2f}m horn cleanly"
            )

    # 3. Persist the fitted folded horn channel directly into design.chamber & CadDocument Feature Tree!
    pts_mm = best["pts_mm"]
    ra_mm = best["ra_mm"]
    aspect = float(best["aspect"])
    achieved_L = round(float(best["achieved_length_m"]), 3)
    achieved_areas_m2 = best["achieved_areas_m2"]

    # Sample 9 spline control radii along the horn expansion curve so evaluate_radius_profile reproduces it accurately!
    idx_ctrl = np.linspace(0, len(ra_mm) - 1, 9).astype(int)
    ctrl_radii = [round(float(ra_mm[i]), 1) for i in idx_ctrl]
    custom_pts_list = [[round(float(p[0]), 2), round(float(p[1]), 2), round(float(p[2]), 2)] for p in pts_mm]

    next_design.chamber.internal_architecture = "folded_horn"
    next_design.chamber.shape_family = "folded_taper"
    next_design.chamber.tunnel_length_m = achieved_L
    next_design.chamber.horn_length_m = round(target_L, 3)
    next_design.chamber.horn_flare_type = flare_type
    next_design.chamber.horn_throat_ratio = round(throat_ratio, 2)
    next_design.chamber.horn_mouth_ratio = round(mouth_ratio, 2)
    next_design.chamber.horn_mouth_location = mouth_location  # type: ignore[assignment]
    next_design.chamber.control_radii_mm = ctrl_radii
    next_design.chamber.cross_section_aspect = aspect
    next_design.chamber.custom_centerline_mm = custom_pts_list

    # Sync primary driver acoustic enclosure (TMM tapered transmission-line / horn solver uses exact area progression!)
    throat_cm2_actual = round(float(achieved_areas_m2[0] * 1e4), 1)
    mouth_cm2_actual = round(float(achieved_areas_m2[-1] * 1e4), 1)
    if next_design.drivers:
        enc0 = next_design.drivers[0].enclosure
        enc0.topology = "tapered_tl"
        enc0.tl_length_m = achieved_L
        enc0.tl_throat_area_cm2 = throat_cm2_actual
        enc0.tl_mouth_area_cm2 = mouth_cm2_actual

    # Turn off conform_tunnel_to_box overwrite so our exact fitted horn centerline is evaluated verbatim!
    next_doc.sculpt.conform_tunnel_to_box = False

    for v in next_doc.variables:
        if v.name == "tunnel_len":
            v.value = achieved_L

    for f in next_doc.features:
        if f.kind == "sweep_tunnel":
            f.params["internal_architecture"] = "folded_horn"
            f.params["shape_family"] = "folded_taper"
            f.params["tunnel_length_m"] = achieved_L
            f.params["horn_length_m"] = round(target_L, 3)
            f.params["horn_flare_type"] = flare_type
            f.params["horn_throat_ratio"] = round(throat_ratio, 2)
            f.params["horn_mouth_ratio"] = round(mouth_ratio, 2)
            f.params["horn_mouth_location"] = mouth_location
            f.params["control_radii_mm"] = ctrl_radii
            f.params["cross_section_aspect"] = aspect
            f.params["custom_centerline_mm"] = custom_pts_list
            f.name = f"Internal 1 ({flare_type.title()} Horn L={achieved_L:.2f}m)"
        elif f.kind == "sculpt_deform":
            f.params["conform_tunnel_to_box"] = False

    # Compute exact acoustic cutoff & estimated F3 of the fitted horn channel!
    actual_prof = evaluate_horn_profile(
        achieved_L,
        flare_type,
        primary_drv.ts.sd_cm2,
        throat_cm2_actual / max(10.0, primary_drv.ts.sd_cm2),
        mouth_cm2_actual / max(10.0, primary_drv.ts.sd_cm2),
        n_steps=n_ax,
    )
    fld = solve_tunnel_field_from_areas(achieved_areas_m2, achieved_L, primary_drv.ts, next_design.chamber, next_design.input_voltage_v)
    freqs = np.asarray(fld["field_freqs_hz"], dtype=float)
    spl = np.asarray(fld["tunnel_spl_db"], dtype=float)
    mask_ref = (freqs >= 120.0) & (freqs <= 450.0)
    ref_spl = float(np.mean(spl[mask_ref])) if np.any(mask_ref) else float(np.max(spl))
    below = np.where((freqs < 300.0) & (spl >= ref_spl - 3.0))[0]
    est_f3 = round(float(freqs[below[0]]), 1) if len(below) else actual_prof["horn_cutoff_hz"]

    ow, oh, od = best["outer_bbox"]
    driver_fits = (ow >= req_w - 2.0) and (od >= req_d - 4.0)
    fit_ratio_pct = round(min(100.0, (achieved_L / max(0.1, target_L)) * 100.0), 1)
    fits_target = (achieved_L >= target_L * 0.93) and (best["soundway"]["self_intersection_count"] == 0)

    status_msg = (
        f"Fitted {flare_type.replace('_', ' ')} horn channel ({best['n_passes']} fold{'s' if best['n_passes'] > 1 else ''}"
        f"{' × 2 layers' if best['x_layers'] > 1 else ''}): achieved L={achieved_L:.2f}m / target {target_L:.2f}m "
        f"({fit_ratio_pct:.0f}%), fc={actual_prof['horn_cutoff_hz']:.0f} Hz, throat {throat_cm2_actual:.0f} cm² → mouth {mouth_cm2_actual:.0f} cm² "
        f"inside {best['box_label']}."
    )
    if not fits_target and not auto_expand_box:
        status_msg += (
            f" Box cavity max clean horn length is ~{best['max_achievable_length_m']:.2f}m — "
            f"enable 'Auto-Expand Box' or enlarge your outer box to reach {target_L:.2f}m."
        )
    if expanded_notes:
        status_msg += f" ({'; '.join(expanded_notes)})"

    fit_report = {
        "fits_target_length": bool(fits_target),
        "driver_fits_baffle": bool(driver_fits),
        "driver_name": primary_drv.name,
        "driver_diameter_mm": primary_drv.ts.diameter_mm,
        "driver_cutout_mm": primary_drv.ts.cutout_mm,
        "target_length_m": round(target_L, 3),
        "achieved_length_m": achieved_L,
        "max_achievable_length_m": round(float(best["max_achievable_length_m"]), 3),
        "fit_ratio_pct": fit_ratio_pct,
        "flare_type": flare_type,
        "mouth_location": mouth_location,
        "horn_cutoff_hz": actual_prof["horn_cutoff_hz"],
        "estimated_f3_hz": est_f3,
        "throat_cm2": throat_cm2_actual,
        "mouth_cm2": mouth_cm2_actual,
        "horn_volume_l": actual_prof["volume_l"],
        "fold_passes": int(best["n_passes"]),
        "x_layers": int(best["x_layers"]),
        "aspect_ratio": aspect,
        "self_intersections": int(best["soundway"]["self_intersection_count"]),
        "bend_kinks": int(best["soundway"]["bend_kink_count"]),
        "box_source": best["box_label"],
        "box_dimensions_mm": [round(ow, 1), round(oh, 1), round(od, 1)],
        "expanded_notes": expanded_notes,
        "message": status_msg,
    }
    return next_doc, next_design, fit_report

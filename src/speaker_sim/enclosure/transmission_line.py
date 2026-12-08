"""Acoustic Transmission Line (TL), Reverse-Tapered / Inverse-Horn TL, MLTL (TMM), and Inverse DE Solver."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import differential_evolution

from speaker_sim.constants import AIR_DENSITY, PORT_VELOCITY_WARNING_MS, SPEED_OF_SOUND
from speaker_sim.enclosure.common import (
    DriverAcousticParams,
    EnclosureResult,
    derive_acoustic_params,
    driver_mechanical_acoustic_impedance,
    voice_coil_impedance,
)
from speaker_sim.models import DriverTS, EnclosureConfig


def _segment_profile(
    length_m: float,
    s_throat_m2: float,
    s_mouth_m2: float,
    taper_profile: str,
    stuffing_throat: float,
    stuffing_mouth: float,
    n_segments: int,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Compute segment cross-sectional areas S_i (m^2), stuffing densities rho_i (kg/m^3), and dx (m)."""
    dx = length_m / n_segments
    u = (np.arange(n_segments) + 0.5) / n_segments  # normalized midpoint in (0, 1)
    if taper_profile == "exponential":
        ratio = max(s_mouth_m2, 1e-6) / max(s_throat_m2, 1e-6)
        areas = s_throat_m2 * (ratio ** u)
    else:
        areas = s_throat_m2 + (s_mouth_m2 - s_throat_m2) * u
    densities = stuffing_throat + (stuffing_mouth - stuffing_throat) * u
    return areas, densities, dx


def _fibrous_wave_params(omega: np.ndarray, density_kg_m3: float) -> tuple[np.ndarray, np.ndarray]:
    """Complex propagation constant gamma(w) and specific acoustic impedance z_spec(w) for fibrous damping.

    Uses a smooth empirical Rayleigh / Delany-Bazley fibrous polyester/wool model:
      - Effective speed of sound decreases smoothly with stuffing density (up to ~15% at 25 kg/m^3)
      - Flow resistivity sigma scales roughly with density^1.4 (~180 * rho^1.4 Pa*s/m^2 for Dacron/wool)
    """
    if density_kg_m3 <= 1e-6:
        k0 = omega / SPEED_OF_SOUND
        gamma = 1j * k0 + 1e-4 * np.sqrt(omega / (2.0 * np.pi * 100.0))
        z_spec = np.full_like(omega, AIR_DENSITY * SPEED_OF_SOUND, dtype=complex)
        return gamma, z_spec

    # Empirical flow resistivity for polyfill / long-fiber wool (Pa*s/m^2)
    sigma = 160.0 * (density_kg_m3 ** 1.35)
    # Effective air density (complex due to viscous drag) and bulk modulus (isothermal shift)
    rho_eff = AIR_DENSITY * (1.0 + 0.008 * density_kg_m3) + sigma / (1j * omega)
    c_scale = 1.0 / (1.0 + 0.0055 * min(density_kg_m3, 30.0))
    kappa_eff = AIR_DENSITY * (SPEED_OF_SOUND * c_scale) ** 2

    gamma = 1j * omega * np.sqrt(rho_eff / kappa_eff)
    z_spec = np.sqrt(rho_eff * kappa_eff)
    return gamma, z_spec


def _cascade_tmm_range(
    omega: np.ndarray,
    areas: np.ndarray,
    densities: np.ndarray,
    dx: float,
    start_idx: int,
    end_idx: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Cascade 2x2 acoustic ABCD transfer matrices across segments [start_idx, end_idx)."""
    n_f = omega.shape[0]
    a = np.ones(n_f, dtype=complex)
    b = np.zeros(n_f, dtype=complex)
    c = np.zeros(n_f, dtype=complex)
    d = np.ones(n_f, dtype=complex)

    for i in range(start_idx, end_idx):
        gamma, z_spec = _fibrous_wave_params(omega, float(densities[i]))
        zc = z_spec / float(areas[i])
        g_dx = gamma * dx
        ch = np.cosh(g_dx)
        sh = np.sinh(g_dx)

        # Multiply [a b; c d] @ [ch, zc*sh; sh/zc, ch]
        a_new = a * ch + b * (sh / zc)
        b_new = a * (zc * sh) + b * ch
        c_new = c * ch + d * (sh / zc)
        d_new = c * (zc * sh) + d * ch
        a, b, c, d = a_new, b_new, c_new, d_new

    return a, b, c, d


def _radiation_impedance_piston(omega: np.ndarray, area_m2: float) -> np.ndarray:
    """Low-to-mid frequency acoustic radiation impedance of a flanged circular opening."""
    radius = np.sqrt(area_m2 / np.pi)
    k = omega / SPEED_OF_SOUND
    ka = k * radius
    # Standard Beranek approximation for flanged piston radiation impedance
    r_rad = (AIR_DENSITY * SPEED_OF_SOUND / area_m2) * ((ka**2) / (2.0 + ka**2))
    x_rad = (AIR_DENSITY * SPEED_OF_SOUND / area_m2) * ((8.0 * ka / (3.0 * np.pi)) / (1.0 + 0.5 * ka**2))
    return r_rad + 1j * x_rad


def solve_transmission_line(
    freqs: np.ndarray,
    ts: DriverTS,
    enc: EnclosureConfig,
    input_voltage_v: float = 2.83,
    input_power_w: float = 50.0,
) -> EnclosureResult:
    """Solve Forward TL, Reverse-Tapered/Inverse-Horn TL, or MLTL via segmented Transfer Matrix Method."""
    p = derive_acoustic_params(ts)
    omega = 2.0 * np.pi * freqs

    s_throat = enc.tl_throat_area_cm2 * 1e-4
    s_mouth = enc.tl_mouth_area_cm2 * 1e-4
    n_seg = enc.tl_segments
    areas, densities, dx = _segment_profile(
        enc.tl_length_m,
        s_throat,
        s_mouth,
        enc.tl_taper_profile,
        enc.tl_stuffing_throat_kg_m3,
        enc.tl_stuffing_mouth_kg_m3,
        n_seg,
    )

    # Driver tap index along the line (0 = at closed throat end; >0 = offset driver)
    tap_idx = int(np.clip(round(enc.tl_driver_offset_ratio * n_seg), 0, n_seg - 2))

    # Mouth termination impedance Z_term:
    # For MLTL, add an end-port acoustic mass + loss in series with radiation impedance
    if enc.topology == "mltl":
        s_exit = enc.mltl_port_area_cm2 * 1e-4
        d_port = 2.0 * np.sqrt(s_exit / np.pi)
        l_eff = enc.mltl_port_length_mm * 1e-3 + 0.732 * d_port
        map_port = AIR_DENSITY * l_eff / s_exit
        z_rad = _radiation_impedance_piston(omega, s_exit)
        # Small viscous port loss
        r_port = 0.04 * np.sqrt(omega) * (map_port / max(l_eff, 0.02))
        z_term = z_rad + 1j * omega * map_port + r_port
    else:
        s_exit = s_mouth
        z_term = _radiation_impedance_piston(omega, s_exit)

    # Downstream section: from driver tap -> mouth (indices tap_idx .. n_seg)
    a_dn, b_dn, c_dn, d_dn = _cascade_tmm_range(omega, areas, densities, dx, tap_idx, n_seg)
    # Input impedance looking downstream from driver tap:
    # [P_tap; U_dn] = [A B; C D] [P_m; U_m], with P_m = Z_term * U_m
    denom_dn = c_dn * z_term + d_dn
    z_dn = (a_dn * z_term + b_dn) / denom_dn
    # Ratio of mouth volume velocity U_m to downstream volume velocity U_dn:
    u_m_per_u_dn = 1.0 / denom_dn

    # Upstream closed stub (if driver is offset from closed end, tap_idx > 0):
    if tap_idx > 0:
        a_up, b_up, c_up, d_up = _cascade_tmm_range(omega, areas, densities, dx, 0, tap_idx)
        # Closed rigid end at x=0 has U_0 = 0 => P_tap = A_up * P_0, U_up_into_stub = C_up * P_0
        # Wait: traveling from tap back to closed end: Z_up = A_up / C_up (for symmetric/reciprocal, D_up / C_up)
        # Actually [P_0; U_0=0] -> [P_tap; -U_up] via inverse matrix:
        # P_tap = D_up * P_0, U_up = C_up * P_0 => Z_up = D_up / C_up
        z_up = d_up / np.where(np.abs(c_up) < 1e-18, 1e-18, c_up)
        # Parallel combination of upstream stub and downstream line seen by rear of driver
        z_ab = (z_dn * z_up) / (z_dn + z_up)
        u_dn_per_ud = z_ab / z_dn
    else:
        z_ab = z_dn
        u_dn_per_ud = np.ones_like(omega, dtype=complex)

    # Mouth volume velocity per unit cone volume velocity U_d
    # Rear of cone pushes +U_d into line -> U_m exits mouth in phase with rear wave -> opposite to front wave:
    # Wait: at quarter-wave resonance (90 deg delay), U_m lags U_d by ~90 deg, and combining front (+U_d) and mouth (-U_m)
    # gives constructive reinforcement at 1/4 wave and cancellation at 1/2 wave!
    # Let's verify sign: at DC (w -> 0), a short open pipe passes U_m = +U_d straight through, so rear wave cancels front wave
    # (dipole short circuit): U_net = U_d - U_m -> 0 at DC! At 1/4 wave, line flips phase so U_m and U_d reinforce.
    u_m_per_ud = u_dn_per_ud * u_m_per_u_dn

    # Solve electro-acoustic circuit
    z_vc = voice_coil_impedance(omega, p)
    z_ad = driver_mechanical_acoustic_impedance(omega, p)
    z_mech_total = z_ad + z_ab
    em_factor = (p.bl / p.sd) ** 2
    z_at = z_mech_total + em_factor / z_vc

    u_d = ((p.bl / (p.sd * z_vc)) * input_voltage_v) / z_at
    z_elec = z_vc + em_factor / z_mech_total

    # Far-field pressure summing front cone (+U_d) and vent mouth (-U_m)
    u_net = u_d * (1.0 - u_m_per_ud)
    pressure_2pi = (1j * omega * AIR_DENSITY * u_net) / (2.0 * np.pi)
    if abs(p.sensitivity_offset_db) > 1e-6:
        pressure_2pi = pressure_2pi * (10.0 ** (p.sensitivity_offset_db / 20.0))

    # Cone excursion and mouth/vent air velocity at input_power_w
    v_power_rms = float(np.sqrt(input_power_w * p.re))
    scale_peak = (v_power_rms / input_voltage_v) * np.sqrt(2.0)
    excursion_mm = (np.abs(u_d) * scale_peak / (omega * p.sd)) * 1e3
    vent_vel_ms = (np.abs(u_d * u_m_per_ud) * scale_peak) / s_exit

    # Compute total internal line volume (liters)
    line_vol_l = float(np.sum(areas) * dx * 1e3)
    f_quarter = SPEED_OF_SOUND / (4.0 * enc.tl_length_m)
    taper_ratio = enc.tl_throat_area_cm2 / max(enc.tl_mouth_area_cm2, 1e-3)
    max_vel = float(np.max(vent_vel_ms))

    return EnclosureResult(
        frequencies_hz=freqs,
        pressure_pa=pressure_2pi,
        impedance_ohm=z_elec,
        excursion_mm=excursion_mm,
        port_velocity_ms=vent_vel_ms,
        metrics={
            "topology": enc.topology,
            "tl_length_m": round(enc.tl_length_m, 3),
            "line_volume_l": round(line_vol_l, 2),
            "taper_ratio_throat_to_mouth": round(taper_ratio, 2),
            "quarter_wave_hz": round(f_quarter, 1),
            "driver_offset_ratio": round(enc.tl_driver_offset_ratio, 3),
            "max_port_velocity_ms": round(max_vel, 2),
            "chuffing_warning": max_vel > PORT_VELOCITY_WARNING_MS,
        },
    )


def optimize_inverse_tl(
    freqs: np.ndarray,
    ts: DriverTS,
    base_enc: EnclosureConfig,
    target_f3_hz: float = 38.0,
    max_volume_l: float = 50.0,
    max_length_m: float = 2.8,
    max_iter: int = 45,
    seed: int = 42,
) -> tuple[EnclosureConfig, dict[str, Any]]:
    """Inverse Design Optimization Solver for a Transmission Line / Reverse-Tapered TL.

    Uses SciPy differential_evolution to optimize:
      [length_m, throat_area_ratio_to_sd, taper_ratio_mouth_to_throat,
       driver_offset_ratio, stuffing_throat, stuffing_mouth]
    against an ideal 4th-order Butterworth high-pass target SPL at target_f3_hz,
    subject to max_volume_l and harmonic ripple suppression.
    """
    # Use a compact evaluation grid (15 Hz - 600 Hz) for fast DE convergence
    f_opt = np.geomspace(15.0, 600.0, 96)
    p = derive_acoustic_params(ts)

    # Ideal 4th-order Butterworth target shape normalized to passband (250-500 Hz)
    u = f_opt / target_f3_hz
    target_mag = (u**4) / np.sqrt(1.0 + u**8)
    target_db_rel = 20.0 * np.log10(np.maximum(target_mag, 1e-6))

    # Weights emphasize F3 transition & 1/4-3/4 wave smoothness (25 Hz - 450 Hz)
    weights = np.where((f_opt >= 25.0) & (f_opt <= 450.0), 1.5, 0.5)
    passband_mask = (f_opt >= 220.0) & (f_opt <= 450.0)

    bounds = [
        (0.65, max_length_m),      # length_m
        (0.8, 3.2),                # throat_area / Sd
        (0.25, 1.5),               # mouth_area / throat_area (<1 = reverse-tapered / inverse-horn)
        (0.0, 0.35),               # driver_offset_ratio
        (1.0, 22.0),               # stuffing_throat (kg/m^3)
        (0.0, 12.0),               # stuffing_mouth (kg/m^3)
    ]

    def objective(x: np.ndarray) -> float:
        length_m, throat_mult, mouth_ratio, offset_r, stuff_t, stuff_m = x
        throat_cm2 = ts.sd_cm2 * throat_mult
        mouth_cm2 = max(12.0, throat_cm2 * mouth_ratio)

        # Estimate volume quickly (linear taper)
        vol_l = 0.5 * (throat_cm2 + mouth_cm2) * 1e-4 * length_m * 1e3
        vol_penalty = 0.0
        if vol_l > max_volume_l:
            vol_penalty = 40.0 * ((vol_l - max_volume_l) / max_volume_l) ** 2

        cand = base_enc.model_copy(
            update={
                "topology": "tapered_tl" if mouth_ratio < 0.95 else "transmission_line",
                "tl_length_m": float(length_m),
                "tl_throat_area_cm2": float(throat_cm2),
                "tl_mouth_area_cm2": float(mouth_cm2),
                "tl_driver_offset_ratio": float(offset_r),
                "tl_stuffing_throat_kg_m3": float(stuff_t),
                "tl_stuffing_mouth_kg_m3": float(stuff_m),
                "tl_segments": 24,  # fast evaluation during DE
            }
        )
        res = solve_transmission_line(f_opt, ts, cand)
        spl = res.spl_db
        ref = float(np.mean(spl[passband_mask]))
        rel_spl = spl - ref

        mse = float(np.mean(weights * (rel_spl - target_db_rel) ** 2))
        # Extra penalty for deep pipe cancellation dips (> 4 dB dip in 80-400 Hz)
        mid_mask = (f_opt >= 80.0) & (f_opt <= 400.0)
        ripple = float(np.max(rel_spl[mid_mask]) - np.min(rel_spl[mid_mask]))
        ripple_penalty = max(0.0, ripple - 3.0) ** 2 * 0.8
        return mse + vol_penalty + ripple_penalty

    opt = differential_evolution(
        objective,
        bounds=bounds,
        maxiter=max_iter,
        popsize=10,
        tol=1e-2,
        seed=seed,
        polish=True,
    )

    length_m, throat_mult, mouth_ratio, offset_r, stuff_t, stuff_m = opt.x
    throat_cm2 = round(float(ts.sd_cm2 * throat_mult), 1)
    mouth_cm2 = round(float(max(12.0, throat_cm2 * mouth_ratio)), 1)
    vol_l = 0.5 * (throat_cm2 + mouth_cm2) * 1e-4 * length_m * 1e3
    # Recommend fold count so cabinet height stays reasonable (~0.8-1.1 m)
    folds = int(np.clip(np.ceil(length_m / 0.85) - 1, 1, 4))

    best_enc = base_enc.model_copy(
        update={
            "topology": "tapered_tl" if mouth_ratio < 0.95 else "transmission_line",
            "tl_length_m": round(float(length_m), 3),
            "tl_throat_area_cm2": throat_cm2,
            "tl_mouth_area_cm2": mouth_cm2,
            "tl_driver_offset_ratio": round(float(offset_r), 3),
            "tl_stuffing_throat_kg_m3": round(float(stuff_t), 2),
            "tl_stuffing_mouth_kg_m3": round(float(stuff_m), 2),
            "tl_folds": folds,
            "tl_segments": base_enc.tl_segments,
        }
    )

    # Full-resolution check
    full_res = solve_transmission_line(freqs, ts, best_enc)
    summary = {
        "converged": bool(opt.success),
        "loss": round(float(opt.fun), 4),
        "iterations": int(opt.nit),
        "optimized_length_m": best_enc.tl_length_m,
        "optimized_throat_area_cm2": best_enc.tl_throat_area_cm2,
        "optimized_mouth_area_cm2": best_enc.tl_mouth_area_cm2,
        "taper_ratio_throat_to_mouth": round(throat_cm2 / mouth_cm2, 2),
        "optimized_driver_offset_ratio": best_enc.tl_driver_offset_ratio,
        "optimized_stuffing_throat_kg_m3": best_enc.tl_stuffing_throat_kg_m3,
        "optimized_stuffing_mouth_kg_m3": best_enc.tl_stuffing_mouth_kg_m3,
        "recommended_folds": folds,
        "line_volume_l": round(float(vol_l), 2),
        "metrics": full_res.metrics,
    }
    return best_enc, summary

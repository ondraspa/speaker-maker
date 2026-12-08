"""Bass Reflex (Vented) enclosure physics, B4/QB3/C4 alignments, and port velocity modeling."""

from __future__ import annotations

import numpy as np

from speaker_sim.constants import AIR_DENSITY, PORT_VELOCITY_WARNING_MS, SPEED_OF_SOUND
from speaker_sim.enclosure.common import (
    EnclosureResult,
    derive_acoustic_params,
    solve_driver_with_acoustic_load,
)
from speaker_sim.models import DriverTS, EnclosureConfig


def vented_alignment_params(ts: DriverTS, alignment: str = "b4") -> tuple[float, float]:
    """Return classic (Vb_l, Fb_hz) starting points for B4, QB3, or C4 alignments."""
    al = alignment.lower()
    if al == "b4":
        # Thiele Butterworth 4th order approximation: Vb = 15 * Vas * Qts^2.87, Fb = 0.42 * Fs * Qts^-0.9
        vb = 15.0 * ts.vas_l * (ts.qts ** 2.87)
        fb = 0.42 * ts.fs_hz * (ts.qts ** -0.9)
    elif al == "qb3":
        # Quasi-Butterworth 3 (for low-Qts drivers < 0.38)
        vb = 10.5 * ts.vas_l * (ts.qts ** 2.65)
        fb = 0.48 * ts.fs_hz * (ts.qts ** -0.82)
    else:
        # C4 Chebyshev extended bass (for higher Qts > 0.42)
        vb = 20.0 * ts.vas_l * (ts.qts ** 3.1)
        fb = 0.38 * ts.fs_hz * (ts.qts ** -0.95)
    return float(max(vb, 1.0)), float(max(fb, 15.0))


def compute_port_geometry(enc: EnclosureConfig, cab: float) -> tuple[float, float, float, float]:
    """Compute total port area S_p (m^2), physical length L_p (m), effective length L_eff (m), and Fb (Hz)."""
    if enc.port_type == "slot":
        s_single = (enc.port_width_mm * 1e-3) * (enc.port_height_mm * 1e-3)
        # Equivalent diameter of slot + mild aspect-ratio end correction
        d_eq = 2.0 * np.sqrt(s_single / np.pi)
        end_corr = enc.port_end_correction * d_eq
    else:
        d_eq = enc.port_diameter_mm * 1e-3
        s_single = np.pi * (d_eq / 2.0) ** 2
        end_corr = enc.port_end_correction * d_eq

    s_total = s_single * enc.port_count

    if enc.port_length_mm is not None:
        l_phys = enc.port_length_mm * 1e-3
        l_eff = l_phys + end_corr
        map_val = AIR_DENSITY * l_eff / s_total
        fb_actual = 1.0 / (2.0 * np.pi * np.sqrt(map_val * cab))
    else:
        fb_actual = enc.fb_hz
        wb = 2.0 * np.pi * fb_actual
        map_target = 1.0 / (wb**2 * cab)
        l_eff = map_target * s_total / AIR_DENSITY
        l_phys = max(0.01, l_eff - end_corr)
        l_eff = l_phys + end_corr
        map_val = AIR_DENSITY * l_eff / s_total
        fb_actual = 1.0 / (2.0 * np.pi * np.sqrt(map_val * cab))

    return float(s_total), float(l_phys), float(l_eff), float(fb_actual)


def solve_vented(
    freqs: np.ndarray,
    ts: DriverTS,
    enc: EnclosureConfig,
    input_voltage_v: float = 2.83,
    input_power_w: float = 50.0,
) -> EnclosureResult:
    """Solve 4th-order bass reflex lumped-element acoustic circuit."""
    p = derive_acoustic_params(ts)
    vb_eff_m3 = (enc.vb_l * 1e-3) * enc.fill_factor
    cab = vb_eff_m3 / (AIR_DENSITY * SPEED_OF_SOUND**2)

    s_port, l_phys, l_eff, fb_actual = compute_port_geometry(enc, cab)
    map_val = AIR_DENSITY * l_eff / s_port

    omega = 2.0 * np.pi * freqs
    wb = 2.0 * np.pi * fb_actual

    # Box branch (Cab + absorption Rab) in parallel with leakage Ral and port branch (Map + Rap)
    rab = 1.0 / (wb * cab * enc.qa)
    ral = enc.ql / (wb * cab)
    rap = (wb * map_val) / enc.qp

    y_box = 1.0 / (1.0 / (1j * omega * cab) + rab)
    y_leak = 1.0 / ral
    z_port = 1j * omega * map_val + rap
    y_port = 1.0 / z_port

    z_ab = 1.0 / (y_box + y_leak + y_port)

    # Port volume velocity flows out-of-phase with rear cone wave -> in-phase with front cone wave above Fb:
    # P_box = U_d * Z_ab; U_port_out = -P_box / Z_port (with sign convention so U_net = U_d - U_port_into_box)
    # Specifically, rear of cone pushes +U_d into box, creating +P_box, driving +U_p = P_box / Z_port OUT of port.
    # Front of cone radiates -U_d (opposite side of diaphragm), so net radiation is U_net = U_d - U_p (or U_p - U_d).
    u_port_ratio = z_ab / z_port
    u_net_ratio = 1.0 - u_port_ratio  # cancels below Fb (4th-order HP), sums constructively above Fb

    pressure, z_elec, u_d, exc_mm = solve_driver_with_acoustic_load(
        freqs, p, z_ab, input_voltage_v, input_power_w, radiating_volume_velocity_ratio=u_net_ratio
    )

    # Peak port air velocity (m/s) at input_power_w
    v_power_rms = float(np.sqrt(input_power_w * p.re))
    u_port_power_peak = np.abs(u_d * u_port_ratio) * (v_power_rms / input_voltage_v) * np.sqrt(2.0)
    port_vel_ms = u_port_power_peak / s_port
    max_port_vel = float(np.max(port_vel_ms))

    return EnclosureResult(
        frequencies_hz=freqs,
        pressure_pa=pressure,
        impedance_ohm=z_elec,
        excursion_mm=exc_mm,
        port_velocity_ms=port_vel_ms,
        metrics={
            "topology": "vented",
            "vb_l": round(enc.vb_l, 2),
            "fb_hz": round(fb_actual, 2),
            "port_area_cm2": round(s_port * 1e4, 2),
            "port_length_mm": round(l_phys * 1e3, 1),
            "max_port_velocity_ms": round(max_port_vel, 2),
            "chuffing_warning": max_port_vel > PORT_VELOCITY_WARNING_MS,
        },
    )

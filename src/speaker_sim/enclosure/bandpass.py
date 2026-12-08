"""4th-Order and 6th-Order (Parallel & Series) Bandpass Enclosure Physics."""

from __future__ import annotations

import numpy as np

from speaker_sim.constants import AIR_DENSITY, PORT_VELOCITY_WARNING_MS, SPEED_OF_SOUND
from speaker_sim.enclosure.common import (
    EnclosureResult,
    derive_acoustic_params,
    solve_driver_with_acoustic_load,
)
from speaker_sim.models import DriverTS, EnclosureConfig


def _port_branch(
    omega: np.ndarray,
    cab: float,
    fb_hz: float,
    s_port: float,
    qp: float,
    end_corr_k: float,
) -> tuple[np.ndarray, float]:
    wb = 2.0 * np.pi * fb_hz
    map_val = 1.0 / (wb**2 * cab)
    d_eq = 2.0 * np.sqrt(s_port / np.pi)
    l_eff = map_val * s_port / AIR_DENSITY
    l_phys = max(0.01, l_eff - end_corr_k * d_eq)
    rap = (wb * map_val) / qp
    z_port = 1j * omega * map_val + rap
    return z_port, float(l_phys)


def solve_bandpass(
    freqs: np.ndarray,
    ts: DriverTS,
    enc: EnclosureConfig,
    input_voltage_v: float = 2.83,
    input_power_w: float = 50.0,
) -> EnclosureResult:
    """Solve 4th-order (sealed rear + vented front) or 6th-order (dual-vented) bandpass enclosure."""
    p = derive_acoustic_params(ts)
    omega = 2.0 * np.pi * freqs

    vf_m3 = (enc.vf_l * 1e-3) * enc.fill_factor
    vr_m3 = (enc.vr_l * 1e-3) * enc.fill_factor
    caf = vf_m3 / (AIR_DENSITY * SPEED_OF_SOUND**2)
    car = vr_m3 / (AIR_DENSITY * SPEED_OF_SOUND**2)

    # Port area from enclosure port config
    if enc.port_type == "slot":
        s_port = (enc.port_width_mm * 1e-3) * (enc.port_height_mm * 1e-3) * enc.port_count
    else:
        s_port = np.pi * ((enc.port_diameter_mm * 1e-3) / 2.0) ** 2 * enc.port_count

    # Front vented chamber
    wf = 2.0 * np.pi * enc.fb_front_hz
    z_pf, l_pf = _port_branch(omega, caf, enc.fb_front_hz, s_port, enc.qp, enc.port_end_correction)
    raf = 1.0 / (wf * caf * enc.qa)
    z_caf = 1.0 / (1j * omega * caf) + raf
    z_front = 1.0 / (1.0 / z_caf + 1.0 / z_pf)

    if enc.topology == "bandpass_4th":
        # Sealed rear chamber
        wr = 2.0 * np.pi * p.fs
        rar = 1.0 / (wr * car * enc.qa)
        z_rear = 1.0 / (1j * omega * car) + rar
        z_ab = z_front + z_rear
        # Only front port radiates to outside air
        u_pf_ratio = z_front / z_pf
        u_net_ratio = u_pf_ratio
        l_pr = 0.0
        u_max_port_ratio = np.abs(u_pf_ratio)
    else:
        # 6th-order dual-vented bandpass
        wr = 2.0 * np.pi * enc.fb_rear_hz
        z_pr, l_pr = _port_branch(omega, car, enc.fb_rear_hz, s_port, enc.qp, enc.port_end_correction)
        rar = 1.0 / (wr * car * enc.qa)
        z_car = 1.0 / (1j * omega * car) + rar

        if enc.bp6_type == "series":
            # Series 6th-order: rear chamber vents into front chamber, front chamber vents to outside
            # Rear chamber parallel impedance looking from driver -> Z_car in parallel with (Z_pr + Z_front_loaded)
            # Simplified exact two-node network:
            y_car = 1.0 / z_car
            y_caf = 1.0 / z_caf
            y_pf = 1.0 / z_pf
            y_pr = 1.0 / z_pr
            # Nodal equations:
            # Node R (rear): (y_car + y_pr)*P_r - y_pr*P_f = +U_d
            # Node F (front): -y_pr*P_r + (y_caf + y_pf + y_pr)*P_f = -U_d
            a11 = y_car + y_pr
            a12 = -y_pr
            a22 = y_caf + y_pf + y_pr
            det = a11 * a22 - a12 * a12
            p_r_per_ud = (a22 - a12) / det
            p_f_per_ud = (-a11 + a12) / det
            # Total acoustic load across cone: (P_r - P_f) / U_d
            z_ab = p_r_per_ud - p_f_per_ud
            u_pf_ratio = p_f_per_ud * y_pf
            u_pr_ratio = (p_r_per_ud - p_f_per_ud) * y_pr
            u_net_ratio = -u_pf_ratio
            u_max_port_ratio = np.maximum(np.abs(u_pf_ratio), np.abs(u_pr_ratio))
        else:
            # Parallel 6th-order: both chambers vent independently to outside air
            z_rear = 1.0 / (1.0 / z_car + 1.0 / z_pr)
            z_ab = z_front + z_rear
            u_pf_ratio = z_front / z_pf
            u_pr_ratio = z_rear / z_pr
            # Front and rear are driven in opposite polarity by the cone -> U_net = U_pf - U_pr
            u_net_ratio = u_pf_ratio - u_pr_ratio
            u_max_port_ratio = np.maximum(np.abs(u_pf_ratio), np.abs(u_pr_ratio))

    pressure, z_elec, u_d, exc_mm = solve_driver_with_acoustic_load(
        freqs, p, z_ab, input_voltage_v, input_power_w, radiating_volume_velocity_ratio=u_net_ratio
    )

    v_power_rms = float(np.sqrt(input_power_w * p.re))
    port_vel_ms = (np.abs(u_d) * u_max_port_ratio * (v_power_rms / input_voltage_v) * np.sqrt(2.0)) / s_port
    max_vel = float(np.max(port_vel_ms))

    return EnclosureResult(
        frequencies_hz=freqs,
        pressure_pa=pressure,
        impedance_ohm=z_elec,
        excursion_mm=exc_mm,
        port_velocity_ms=port_vel_ms,
        metrics={
            "topology": enc.topology,
            "vf_l": round(enc.vf_l, 2),
            "vr_l": round(enc.vr_l, 2),
            "fb_front_hz": round(enc.fb_front_hz, 2),
            "fb_rear_hz": round(enc.fb_rear_hz, 2) if enc.topology == "bandpass_6th" else None,
            "front_port_length_mm": round(l_pf * 1e3, 1),
            "rear_port_length_mm": round(l_pr * 1e3, 1) if enc.topology == "bandpass_6th" else None,
            "max_port_velocity_ms": round(max_vel, 2),
            "chuffing_warning": max_vel > PORT_VELOCITY_WARNING_MS,
        },
    )

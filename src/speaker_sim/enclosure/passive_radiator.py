"""Passive Radiator (PR) enclosure lumped-element acoustic model."""

from __future__ import annotations

import numpy as np

from speaker_sim.constants import AIR_DENSITY, SPEED_OF_SOUND
from speaker_sim.enclosure.common import (
    EnclosureResult,
    derive_acoustic_params,
    solve_driver_with_acoustic_load,
)
from speaker_sim.models import DriverTS, EnclosureConfig


def solve_passive_radiator(
    freqs: np.ndarray,
    ts: DriverTS,
    enc: EnclosureConfig,
    input_voltage_v: float = 2.83,
    input_power_w: float = 50.0,
) -> EnclosureResult:
    """Solve passive radiator enclosure including PR compliance (Vas_pr), mass, Fb, and parasitic notch."""
    p = derive_acoustic_params(ts)
    vb_eff_m3 = (enc.vb_l * 1e-3) * enc.fill_factor
    cab = vb_eff_m3 / (AIR_DENSITY * SPEED_OF_SOUND**2)

    # Combined PR acoustic parameters (accounting for pr_count parallel radiators)
    n_pr = enc.pr_count
    sd_pr_total = (enc.pr_sd_cm2 * 1e-4) * n_pr
    vas_pr_total = (enc.pr_vas_l * 1e-3) * n_pr
    cap = vas_pr_total / (AIR_DENSITY * SPEED_OF_SOUND**2)

    # PR acoustic mass from pr_mms_g or pr_fs_hz
    # Map = M_mp_total / Sd_pr_total^2; with n_pr radiators, M_total = n_pr * m_single, Sd_total = n_pr * sd_single
    # => Map = m_single / (n_pr * sd_single^2)
    sd_single = enc.pr_sd_cm2 * 1e-4
    m_single = enc.pr_mms_g * 1e-3
    map_pr = m_single / (n_pr * sd_single**2)

    # Parasitic free-air resonance frequency of the PR (where Z_pr has minimum -> deep acoustic notch)
    fp_hz = 1.0 / (2.0 * np.pi * np.sqrt(map_pr * cap))
    # System box tuning frequency Fb = 1 / (2*pi * sqrt(Map * (Cab || Cap)))
    c_eq = (cab * cap) / (cab + cap)
    fb_hz = 1.0 / (2.0 * np.pi * np.sqrt(map_pr * c_eq))

    omega = 2.0 * np.pi * freqs
    wp = 2.0 * np.pi * fp_hz
    wb = 2.0 * np.pi * fb_hz

    rap = (wp * map_pr) / enc.pr_qmp
    z_pr = 1j * omega * map_pr + 1.0 / (1j * omega * cap) + rap

    rab = 1.0 / (wb * cab * enc.qa)
    ral = enc.ql / (wb * cab)
    y_box = 1.0 / (1.0 / (1j * omega * cab) + rab)
    y_leak = 1.0 / ral
    y_pr = 1.0 / z_pr

    z_ab = 1.0 / (y_box + y_leak + y_pr)
    u_pr_ratio = z_ab / z_pr
    u_net_ratio = 1.0 - u_pr_ratio

    pressure, z_elec, u_d, exc_mm = solve_driver_with_acoustic_load(
        freqs, p, z_ab, input_voltage_v, input_power_w, radiating_volume_velocity_ratio=u_net_ratio
    )

    # PR peak excursion at input_power_w
    v_power_rms = float(np.sqrt(input_power_w * p.re))
    u_pr_power_peak = np.abs(u_d * u_pr_ratio) * (v_power_rms / input_voltage_v) * np.sqrt(2.0)
    pr_exc_mm = (u_pr_power_peak / (omega * sd_pr_total)) * 1e3

    return EnclosureResult(
        frequencies_hz=freqs,
        pressure_pa=pressure,
        impedance_ohm=z_elec,
        excursion_mm=exc_mm,
        port_velocity_ms=np.zeros_like(freqs),
        pr_excursion_mm=pr_exc_mm,
        metrics={
            "topology": "passive_radiator",
            "vb_l": round(enc.vb_l, 2),
            "fb_hz": round(float(fb_hz), 2),
            "pr_parasitic_notch_hz": round(float(fp_hz), 2),
            "max_pr_excursion_mm": round(float(np.max(pr_exc_mm)), 2),
            "pr_xmax_exceeded": bool(np.max(pr_exc_mm) > enc.pr_xmax_mm),
        },
    )

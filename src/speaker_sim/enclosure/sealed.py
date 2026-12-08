"""Sealed (Acoustic Suspension) enclosure physics and Qtc alignment solver."""

from __future__ import annotations

import numpy as np

from speaker_sim.constants import AIR_DENSITY, SPEED_OF_SOUND
from speaker_sim.enclosure.common import (
    EnclosureResult,
    derive_acoustic_params,
    solve_driver_with_acoustic_load,
)
from speaker_sim.models import DriverTS, EnclosureConfig


def sealed_vb_for_qtc(ts: DriverTS, target_qtc: float, fill_factor: float = 1.08) -> float:
    """Calculate required physical internal volume Vb (liters) for a target Qtc alignment.

    Using Qtc / Qts = sqrt(1 + Vas / (fill_factor * Vb)):
      alpha = (Qtc / Qts)^2 - 1
      Vb = Vas / (alpha * fill_factor)
    """
    if target_qtc <= ts.qts * 1.02:
        raise ValueError(
            f"Target Qtc ({target_qtc:.3f}) must exceed driver Qts ({ts.qts:.3f})."
        )
    alpha = (target_qtc / ts.qts) ** 2 - 1.0
    return float(ts.vas_l / (alpha * fill_factor))


def solve_sealed(
    freqs: np.ndarray,
    ts: DriverTS,
    enc: EnclosureConfig,
    input_voltage_v: float = 2.83,
    input_power_w: float = 50.0,
) -> EnclosureResult:
    """Solve sealed box enclosure across freqs."""
    p = derive_acoustic_params(ts)
    vb_l = enc.vb_l
    if enc.target_qtc is not None and enc.target_qtc > ts.qts * 1.02:
        vb_l = sealed_vb_for_qtc(ts, enc.target_qtc, enc.fill_factor)

    vb_eff_m3 = (vb_l * 1e-3) * enc.fill_factor
    cab = vb_eff_m3 / (AIR_DENSITY * SPEED_OF_SOUND**2)

    alpha = p.cas / cab
    fc = p.fs * np.sqrt(1.0 + alpha)
    qtc = p.qts * np.sqrt(1.0 + alpha)

    omega = 2.0 * np.pi * freqs
    wc = 2.0 * np.pi * fc
    # Box absorption resistance Rab in series with Cab, leakage R_al in parallel
    rab = 1.0 / (wc * cab * enc.qa)
    ral = enc.ql / (wc * cab)
    z_cab = 1.0 / (1j * omega * cab) + rab
    z_ab = (z_cab * ral) / (z_cab + ral)

    pressure, z_elec, _, exc_mm = solve_driver_with_acoustic_load(
        freqs, p, z_ab, input_voltage_v, input_power_w
    )

    # Analytical sealed F3 for diagnostics
    term = 1.0 / (qtc**2) - 2.0
    f3_hz = float(fc * np.sqrt(0.5 * (term + np.sqrt(term**2 + 4.0))))

    return EnclosureResult(
        frequencies_hz=freqs,
        pressure_pa=pressure,
        impedance_ohm=z_elec,
        excursion_mm=exc_mm,
        port_velocity_ms=np.zeros_like(freqs),
        metrics={
            "topology": "sealed",
            "vb_l": round(vb_l, 2),
            "vb_effective_l": round(vb_l * enc.fill_factor, 2),
            "alpha": round(float(alpha), 3),
            "fc_hz": round(float(fc), 2),
            "qtc": round(float(qtc), 3),
            "f3_analytical_hz": round(f3_hz, 2),
        },
    )

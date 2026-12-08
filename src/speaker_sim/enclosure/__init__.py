"""Unified enclosure topology dispatcher."""

from __future__ import annotations

import numpy as np

from speaker_sim.enclosure.bandpass import solve_bandpass
from speaker_sim.enclosure.common import EnclosureResult, solve_infinite_baffle
from speaker_sim.enclosure.passive_radiator import solve_passive_radiator
from speaker_sim.enclosure.sealed import sealed_vb_for_qtc, solve_sealed
from speaker_sim.enclosure.transmission_line import optimize_inverse_tl, solve_transmission_line
from speaker_sim.enclosure.vented import solve_vented, vented_alignment_params
from speaker_sim.models import DriverTS, EnclosureConfig


def solve_enclosure(
    freqs: np.ndarray,
    ts: DriverTS,
    enc: EnclosureConfig,
    input_voltage_v: float = 2.83,
    input_power_w: float = 50.0,
) -> EnclosureResult:
    """Dispatch enclosure simulation to the selected topology physics solver."""
    topo = enc.topology
    if topo == "infinite_baffle":
        return solve_infinite_baffle(freqs, ts, input_voltage_v, input_power_w)
    if topo == "sealed":
        return solve_sealed(freqs, ts, enc, input_voltage_v, input_power_w)
    if topo == "vented":
        return solve_vented(freqs, ts, enc, input_voltage_v, input_power_w)
    if topo == "passive_radiator":
        return solve_passive_radiator(freqs, ts, enc, input_voltage_v, input_power_w)
    if topo in ("bandpass_4th", "bandpass_6th"):
        return solve_bandpass(freqs, ts, enc, input_voltage_v, input_power_w)
    if topo in ("transmission_line", "tapered_tl", "mltl"):
        return solve_transmission_line(freqs, ts, enc, input_voltage_v, input_power_w)
    raise ValueError(f"Unsupported enclosure topology: {topo}")


__all__ = [
    "EnclosureResult",
    "solve_enclosure",
    "sealed_vb_for_qtc",
    "vented_alignment_params",
    "optimize_inverse_tl",
]

"""Crossover & Baffle-Step Compensation (Passive ABCD + Active DSP Biquads + Auto-Optimizer)."""

from speaker_sim.crossover.dsp import DspChainResult, export_dsp_filters, solve_dsp_crossover
from speaker_sim.crossover.optimizer import optimize_crossover_and_bsc
from speaker_sim.crossover.passive import (
    PassiveNetworkResult,
    compute_epdr,
    solve_passive_crossover,
    synthesize_passive_filter_values,
)

__all__ = [
    "PassiveNetworkResult",
    "DspChainResult",
    "solve_passive_crossover",
    "solve_dsp_crossover",
    "synthesize_passive_filter_values",
    "compute_epdr",
    "export_dsp_filters",
    "optimize_crossover_and_bsc",
]

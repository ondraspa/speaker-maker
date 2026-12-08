"""Automatic BSC & Multi-Way Crossover Optimizer against real .FRD/.ZMA and baffle diffraction."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import least_squares

from speaker_sim.constants import make_frequency_grid, snap_to_e_series
from speaker_sim.crossover.dsp import solve_dsp_crossover
from speaker_sim.crossover.passive import solve_passive_crossover
from speaker_sim.diffraction import solve_baffle_diffraction
from speaker_sim.enclosure import solve_enclosure
from speaker_sim.io_parsers import hybrid_stitch_response, interpolate_curve_complex
from speaker_sim.models import SystemDesign


def _driver_raw_acoustic_and_z(freqs: np.ndarray, design: SystemDesign, idx: int) -> tuple[np.ndarray, np.ndarray]:
    """Compute pre-crossover complex acoustic pressure (with diffraction & hybrid stitch) and Z(f)."""
    drv = design.drivers[idx]
    enc_res = solve_enclosure(freqs, drv.ts, drv.enclosure, design.input_voltage_v, design.input_power_w)
    diff_res = solve_baffle_diffraction(
        freqs, design.baffle, drv.baffle_x_mm, drv.baffle_y_mm, drv.ts.diameter_mm
    )
    sim_acoustic = enc_res.pressure_pa * diff_res.on_axis_complex

    if drv.frd is not None and drv.hybrid_stitch_enabled:
        acoustic, _ = hybrid_stitch_response(
            freqs, sim_acoustic, drv.frd, drv.stitch_low_hz, drv.stitch_high_hz, drv.z_offset_mm
        )
    elif drv.frd is not None:
        acoustic = interpolate_curve_complex(drv.frd, freqs, is_db=True)
        if abs(drv.z_offset_mm) > 1e-6:
            acoustic = acoustic * np.exp(-1j * 2.0 * np.pi * freqs * (drv.z_offset_mm * 1e-3) / 343.2)
    else:
        acoustic = sim_acoustic
        if abs(drv.z_offset_mm) > 1e-6:
            acoustic = acoustic * np.exp(-1j * 2.0 * np.pi * freqs * (drv.z_offset_mm * 1e-3) / 343.2)

    if drv.zma is not None:
        z_load = interpolate_curve_complex(drv.zma, freqs, is_db=False)
    else:
        z_load = enc_res.impedance_ohm

    return acoustic, z_load


def optimize_crossover_and_bsc(
    design: SystemDesign,
    target_crossover_hz: float | None = None,
    optimize_bsc: bool = True,
    snap_series: str = "e24",
    max_iter: int = 60,
) -> tuple[SystemDesign, dict[str, Any]]:
    """Optimize passive/DSP BSC and crossover values for flat summed SPL & phase coherence."""
    freqs = make_frequency_grid(ppo=24)
    updated = design.model_copy(deep=True)
    enabled_indices = [i for i, d in enumerate(updated.drivers) if d.enabled]
    if not enabled_indices:
        return updated, {"optimized": False, "reason": "No enabled drivers."}

    raw_data = [_driver_raw_acoustic_and_z(freqs, updated, i) for i in enabled_indices]

    # Step 1: Optimize BSC on the primary woofer (first non-tweeter driver with bsc_enabled or woofer role)
    bsc_summary: dict[str, Any] = {}
    if optimize_bsc:
        for local_i, drv_idx in enumerate(enabled_indices):
            drv = updated.drivers[drv_idx]
            if drv.role in ("woofer", "midrange") and drv.crossover.bsc_enabled:
                _, z_load = raw_data[local_i]
                diff_res = solve_baffle_diffraction(
                    freqs, updated.baffle, drv.baffle_x_mm, drv.baffle_y_mm, drv.ts.diameter_mm
                )
                diff_db = diff_res.on_axis_db
                band = (freqs >= 80.0) & (freqs <= min(2000.0, drv.crossover.fc_hz * 0.9))

                if drv.crossover.mode == "passive":
                    def bsc_res(x: np.ndarray) -> np.ndarray:
                        xo_c = drv.crossover.model_copy(update={"bsc_r_ohm": float(x[0]), "bsc_l_mh": float(x[1]), "snap_series": "none"})
                        net = solve_passive_crossover(freqs, xo_c, z_load, drv.ts)
                        comb = diff_db + 20.0 * np.log10(np.maximum(np.abs(net.bsc_only_transfer_fn), 1e-12))
                        return comb[band] - np.mean(comb[band])

                    sol = least_squares(
                        bsc_res,
                        x0=[drv.crossover.bsc_r_ohm, drv.crossover.bsc_l_mh],
                        bounds=([1.0, 0.2], [20.0, 10.0]),
                        max_nfev=max_iter,
                    )
                    r_opt = snap_to_e_series(float(sol.x[0]), snap_series) if snap_series != "none" else round(float(sol.x[0]), 2)
                    l_opt = snap_to_e_series(float(sol.x[1]), snap_series) if snap_series != "none" else round(float(sol.x[1]), 2)
                    drv.crossover.bsc_r_ohm = r_opt
                    drv.crossover.bsc_l_mh = l_opt
                    bsc_summary[drv.id] = {"mode": "passive", "bsc_r_ohm": r_opt, "bsc_l_mh": l_opt}
                elif drv.crossover.mode == "dsp":
                    def bsc_dsp_res(x: np.ndarray) -> np.ndarray:
                        xo_c = drv.crossover.model_copy(
                            update={"dsp_bsc_f0_hz": float(x[0]), "dsp_bsc_gain_db": float(x[1]), "dsp_bsc_q": float(x[2])}
                        )
                        ch = solve_dsp_crossover(freqs, xo_c, updated.sample_rate_hz)
                        comb = diff_db + 20.0 * np.log10(np.maximum(np.abs(ch.bsc_only_transfer_fn), 1e-12))
                        return comb[band] - np.mean(comb[band])

                    sol = least_squares(
                        bsc_dsp_res,
                        x0=[drv.crossover.dsp_bsc_f0_hz, drv.crossover.dsp_bsc_gain_db, drv.crossover.dsp_bsc_q],
                        bounds=([80.0, 0.5, 0.35], [1200.0, 8.0, 1.5]),
                        max_nfev=max_iter,
                    )
                    drv.crossover.dsp_bsc_f0_hz = round(float(sol.x[0]), 1)
                    drv.crossover.dsp_bsc_gain_db = round(float(sol.x[1]), 2)
                    drv.crossover.dsp_bsc_q = round(float(sol.x[2]), 3)
                    bsc_summary[drv.id] = {
                        "mode": "dsp",
                        "f0_hz": drv.crossover.dsp_bsc_f0_hz,
                        "gain_db": drv.crossover.dsp_bsc_gain_db,
                        "q": drv.crossover.dsp_bsc_q,
                    }

    # Step 2: If >= 2 drivers, optimize crossover frequencies & level matching (L-pad / DSP gain)
    # to maximize flatness across the crossover band (150 Hz - 14 kHz)
    if len(enabled_indices) >= 2:
        xo_fc_ref = target_crossover_hz or updated.drivers[enabled_indices[0]].crossover.fc_hz
        # Optimize each adjacent crossover pair's electrical fc & attenuation
        x0: list[float] = []
        lo_b: list[float] = []
        hi_b: list[float] = []

        for drv_idx in enabled_indices:
            drv = updated.drivers[drv_idx]
            x0.append(drv.crossover.fc_hz if target_crossover_hz is None else xo_fc_ref)
            lo_b.append(max(80.0, xo_fc_ref * 0.45))
            hi_b.append(min(15000.0, xo_fc_ref * 2.2))
            if drv.role == "tweeter":
                if drv.crossover.mode == "passive":
                    x0.append(drv.crossover.lpad_atten_db if drv.crossover.lpad_enabled else 2.0)
                    lo_b.append(0.0)
                    hi_b.append(12.0)
                else:
                    x0.append(drv.crossover.dsp_gain_db)
                    lo_b.append(-12.0)
                    hi_b.append(6.0)

        eval_band = (freqs >= 120.0) & (freqs <= 12000.0)

        def sys_residual(x: np.ndarray) -> np.ndarray:
            pos = 0
            p_sum = np.zeros_like(freqs, dtype=complex)
            for local_i, drv_idx in enumerate(enabled_indices):
                drv = updated.drivers[drv_idx]
                fc_val = float(x[pos])
                pos += 1
                upd: dict[str, Any] = {"fc_hz": fc_val, "snap_series": "none"}
                if drv.role == "tweeter":
                    lvl_val = float(x[pos])
                    pos += 1
                    if drv.crossover.mode == "passive":
                        upd["lpad_enabled"] = lvl_val > 0.1
                        upd["lpad_atten_db"] = lvl_val
                        upd["lpad_r_series_ohm"] = None
                        upd["lpad_r_parallel_ohm"] = None
                    else:
                        upd["dsp_gain_db"] = lvl_val

                xo_c = drv.crossover.model_copy(update=upd)
                acoustic, z_load = raw_data[local_i]
                if xo_c.mode == "passive":
                    tf = solve_passive_crossover(freqs, xo_c, z_load, drv.ts).transfer_fn
                elif xo_c.mode == "dsp":
                    tf = solve_dsp_crossover(freqs, xo_c, updated.sample_rate_hz).transfer_fn
                else:
                    tf = np.ones_like(freqs, dtype=complex)
                pol = -1.0 if drv.inverted_polarity else 1.0
                p_sum = p_sum + pol * acoustic * tf

            spl = 20.0 * np.log10(np.maximum(np.abs(p_sum), 1e-12))
            return spl[eval_band] - np.mean(spl[eval_band])

        sol = least_squares(sys_residual, x0=x0, bounds=(lo_b, hi_b), max_nfev=max_iter)

        pos = 0
        for drv_idx in enabled_indices:
            drv = updated.drivers[drv_idx]
            drv.crossover.fc_hz = round(float(sol.x[pos]), 1)
            drv.crossover.snap_series = snap_series
            pos += 1
            if drv.role == "tweeter":
                lvl_val = round(float(sol.x[pos]), 2)
                pos += 1
                if drv.crossover.mode == "passive":
                    drv.crossover.lpad_enabled = lvl_val > 0.1
                    drv.crossover.lpad_atten_db = lvl_val
                    drv.crossover.lpad_r_series_ohm = None
                    drv.crossover.lpad_r_parallel_ohm = None
                else:
                    drv.crossover.dsp_gain_db = lvl_val

        return updated, {
            "optimized": True,
            "cost": round(float(sol.cost), 4),
            "bsc": bsc_summary,
            "snap_series": snap_series,
            "drivers": [
                {
                    "id": updated.drivers[i].id,
                    "fc_hz": updated.drivers[i].crossover.fc_hz,
                    "lpad_atten_db": updated.drivers[i].crossover.lpad_atten_db,
                    "dsp_gain_db": updated.drivers[i].crossover.dsp_gain_db,
                }
                for i in enabled_indices
            ],
        }

    return updated, {"optimized": True, "bsc": bsc_summary, "snap_series": snap_series}

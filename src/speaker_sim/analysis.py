"""Complete 1-to-4 way loudspeaker system acoustic analysis orchestrator."""

from __future__ import annotations

from typing import Any

import numpy as np

from speaker_sim.constants import (
    DEFAULT_PPO,
    P_REF,
    PORT_VELOCITY_WARNING_MS,
    SPEED_OF_SOUND,
    make_frequency_grid,
)
from speaker_sim.crossover import compute_epdr, solve_dsp_crossover, solve_passive_crossover
from speaker_sim.diffraction import solve_baffle_diffraction
from speaker_sim.enclosure import solve_enclosure
from speaker_sim.io_parsers import hybrid_stitch_response, interpolate_curve_complex
from speaker_sim.models import SystemDesign
from speaker_sim.room_placement import solve_room_placement
from speaker_sim.storage import SPEAKER_TYPE_PROFILES


def _compute_impulse_and_step(
    freqs: np.ndarray,
    complex_pressure: np.ndarray,
    fs: int = 48000,
    n_fft: int = 4096,
    window_ms: float = 15.0,
) -> tuple[list[float], list[float], list[float]]:
    """Compute time-domain impulse & step response via IFFT of interpolated complex transfer function."""
    lin_freqs = np.fft.rfftfreq(n_fft, d=1.0 / fs)
    mag_src = np.abs(complex_pressure)
    phase_src = np.unwrap(np.angle(complex_pressure))

    # Interpolate magnitude and unwrapped phase onto linear FFT bins
    mag_lin = np.interp(lin_freqs, freqs, mag_src, left=0.0, right=0.0)
    phase_lin = np.interp(lin_freqs, freqs, phase_src, left=phase_src[0], right=phase_src[-1])

    # Gentle high-frequency cosine taper above 18 kHz to suppress Gibbs ringing
    taper = np.ones_like(lin_freqs)
    hi_mask = lin_freqs > 17500.0
    if np.any(hi_mask):
        t = np.clip((lin_freqs[hi_mask] - 17500.0) / (20000.0 - 17500.0), 0.0, 1.0)
        taper[hi_mask] = 0.5 * (1.0 + np.cos(np.pi * t))
    taper[lin_freqs > 20000.0] = 0.0

    # Add a small causal pre-delay (2 ms) so pre-ringing / minimum-phase onset is clearly visible
    pre_delay_s = 0.002
    h_lin = mag_lin * taper * np.exp(1j * (phase_lin - 2.0 * np.pi * lin_freqs * pre_delay_s))

    ir = np.fft.irfft(h_lin, n=n_fft)
    peak = float(np.max(np.abs(ir)))
    if peak > 1e-12:
        ir = ir / peak

    step = np.cumsum(ir)
    step_peak = float(np.max(np.abs(step)))
    if step_peak > 1e-12:
        step = step / step_peak

    n_samples = min(n_fft // 2, int(round((window_ms * 1e-3) * fs)))
    time_ms = (np.arange(n_samples) / fs) * 1e3 - (pre_delay_s * 1e3)
    return (
        np.round(time_ms, 4).tolist(),
        np.round(ir[:n_samples], 5).tolist(),
        np.round(step[:n_samples], 5).tolist(),
    )


def _find_cutoff_hz(freqs: np.ndarray, spl_db: np.ndarray, ref_db: float, drop_db: float) -> float | None:
    """Find lowest frequency where SPL crosses (ref_db - drop_db) moving downward from passband."""
    target = ref_db - drop_db
    # Look below 300 Hz
    mask = freqs <= 350.0
    f_sub = freqs[mask]
    s_sub = spl_db[mask]
    above = np.where(s_sub >= target)[0]
    if len(above) == 0:
        return None
    first_above = int(above[0])
    if first_above == 0:
        return float(round(f_sub[0], 2))
    # Linear interpolation in log-f between first_above-1 and first_above
    f0, f1 = f_sub[first_above - 1], f_sub[first_above]
    s0, s1 = s_sub[first_above - 1], s_sub[first_above]
    if abs(s1 - s0) < 1e-6:
        return float(round(f1, 2))
    frac = (target - s0) / (s1 - s0)
    f_cross = np.exp(np.log(f0) + frac * (np.log(f1) - np.log(f0)))
    return float(round(f_cross, 2))


def analyze_system(design: SystemDesign, ppo: int = DEFAULT_PPO) -> dict[str, Any]:
    """Run complete acoustic, diffraction, crossover, impedance, and power-limit analysis."""
    freqs = make_frequency_grid(ppo=ppo)
    n_f = freqs.shape[0]

    summed_pressure = np.zeros(n_f, dtype=complex)
    inverted_null_pressure = np.zeros(n_f, dtype=complex)
    total_admittance = np.zeros(n_f, dtype=complex)

    driver_results: list[dict[str, Any]] = []
    primary_diffraction_payload: dict[str, Any] | None = None

    enabled_drivers = [d for d in design.drivers if d.enabled]
    if not enabled_drivers:
        raise ValueError("SystemDesign must contain at least one enabled driver.")

    for idx, drv in enumerate(enabled_drivers):
        # 1. Enclosure model
        enc_res = solve_enclosure(
            freqs, drv.ts, drv.enclosure, design.input_voltage_v, design.input_power_w
        )

        # 2. Baffle diffraction & off-axis polar
        # Flush in-wall / soffit placement acts as true 2pi infinite baffle (eliminates 4pi->2pi baffle step)
        effective_baffle = (
            design.baffle.model_copy(update={"diffraction_enabled": False})
            if (design.placement.enabled and design.placement.preset == "in_wall_flush")
            else design.baffle
        )
        diff_res = solve_baffle_diffraction(
            freqs,
            effective_baffle,
            drv.baffle_x_mm,
            drv.baffle_y_mm,
            drv.ts.diameter_mm,
        )

        # 3. Combine enclosure + baffle diffraction, or hybrid-stitch with measured .FRD
        sim_pressure = enc_res.pressure_pa * diff_res.on_axis_complex
        stitch_offset_db = 0.0
        if drv.frd is not None and drv.hybrid_stitch_enabled:
            # Convert sim_pressure to SPL-referenced linear amplitude before stitching
            sim_spl_lin = sim_pressure / P_REF
            stitched_lin, stitch_offset_db = hybrid_stitch_response(
                freqs,
                sim_spl_lin,
                drv.frd,
                drv.stitch_low_hz,
                drv.stitch_high_hz,
                drv.z_offset_mm,
            )
            raw_acoustic = stitched_lin * P_REF
        elif drv.frd is not None:
            raw_acoustic = interpolate_curve_complex(drv.frd, freqs, is_db=True) * P_REF
            if abs(drv.z_offset_mm) > 1e-6:
                raw_acoustic = raw_acoustic * np.exp(-1j * 2.0 * np.pi * freqs * (drv.z_offset_mm * 1e-3) / SPEED_OF_SOUND)
        else:
            raw_acoustic = sim_pressure
            if abs(drv.z_offset_mm) > 1e-6:
                raw_acoustic = raw_acoustic * np.exp(-1j * 2.0 * np.pi * freqs * (drv.z_offset_mm * 1e-3) / SPEED_OF_SOUND)

        # 4. Electrical impedance load (measured .ZMA or simulated enclosure impedance)
        if drv.zma is not None:
            z_driver = interpolate_curve_complex(drv.zma, freqs, is_db=False)
        else:
            z_driver = enc_res.impedance_ohm

        # 5. Crossover & BSC network
        xo_components: dict[str, Any] = {"mode": drv.crossover.mode}
        if drv.crossover.mode == "passive":
            net = solve_passive_crossover(freqs, drv.crossover, z_driver, drv.ts)
            xo_tf = net.transfer_fn
            bsc_tf = net.bsc_only_transfer_fn
            z_way_in = net.input_impedance_ohm
            xo_components = net.components
        elif drv.crossover.mode == "dsp":
            dsp_res = solve_dsp_crossover(freqs, drv.crossover, design.sample_rate_hz)
            xo_tf = dsp_res.transfer_fn
            bsc_tf = dsp_res.bsc_only_transfer_fn
            z_way_in = z_driver
            xo_components = {
                "mode": "dsp",
                "biquads": [
                    {
                        "label": bq.label,
                        "kind": bq.filter_kind,
                        "f0_hz": bq.f0_hz,
                        "q": bq.q,
                        "gain_db": bq.gain_db,
                        "b0": bq.b0,
                        "b1": bq.b1,
                        "b2": bq.b2,
                        "a1": bq.a1,
                        "a2": bq.a2,
                    }
                    for bq in dsp_res.biquads
                ],
                "gain_db": dsp_res.gain_db,
                "delay_ms": dsp_res.delay_ms,
            }
        else:
            xo_tf = np.ones(n_f, dtype=complex)
            bsc_tf = np.ones(n_f, dtype=complex)
            z_way_in = z_driver

        # Scale cone excursion & port velocity by crossover voltage transfer magnitude
        xo_mag = np.abs(xo_tf)
        excursion_mm = enc_res.excursion_mm * xo_mag
        port_vel_ms = enc_res.port_velocity_ms * xo_mag

        pol = -1.0 if drv.inverted_polarity else 1.0
        filtered_pressure = pol * raw_acoustic * xo_tf
        summed_pressure = summed_pressure + filtered_pressure

        # For inverted-polarity null check: flip polarity of the highest-frequency / second driver
        inv_factor = -1.0 if idx == len(enabled_drivers) - 1 and len(enabled_drivers) >= 2 else 1.0
        inverted_null_pressure = inverted_null_pressure + inv_factor * filtered_pressure

        # Parallel electrical load seen at amplifier terminals (for passive or direct-coupled ways)
        total_admittance = total_admittance + 1.0 / np.where(np.abs(z_way_in) < 1e-6, 1e-6, z_way_in)

        spl_way = 20.0 * np.log10(np.maximum(np.abs(filtered_pressure), 1e-12) / P_REF)
        phase_way = np.rad2deg(np.angle(filtered_pressure))
        diff_db = diff_res.on_axis_db
        bsc_db = 20.0 * np.log10(np.maximum(np.abs(bsc_tf), 1e-12))
        diff_comp_db = diff_db + bsc_db

        # Store primary diffraction + BSC overlay (prefer primary woofer/midwoofer)
        if primary_diffraction_payload is None or drv.role == "woofer":
            primary_diffraction_payload = {
                "driver_id": drv.id,
                "f_step_hz": diff_res.f_step_hz,
                "raw_diffraction_db": np.round(diff_db, 3).tolist(),
                "bsc_transfer_db": np.round(bsc_db, 3).tolist(),
                "compensated_diffraction_db": np.round(diff_comp_db, 3).tolist(),
                "horizontal_polar_db": {
                    ang: np.round(20.0 * np.log10(np.maximum(np.abs(arr), 1e-12)), 3).tolist()
                    for ang, arr in diff_res.horizontal_polar.items()
                },
                "vertical_polar_db": {
                    ang: np.round(20.0 * np.log10(np.maximum(np.abs(arr), 1e-12)), 3).tolist()
                    for ang, arr in diff_res.vertical_polar.items()
                },
            }

        max_exc = float(np.max(excursion_mm))
        max_vel = float(np.max(port_vel_ms))

        driver_results.append(
            {
                "id": drv.id,
                "name": drv.name,
                "role": drv.role,
                "spl_db": np.round(spl_way, 3).tolist(),
                "phase_deg": np.round(phase_way, 2).tolist(),
                "impedance_mag_ohm": np.round(np.abs(z_way_in), 3).tolist(),
                "impedance_phase_deg": np.round(np.rad2deg(np.angle(z_way_in)), 2).tolist(),
                "excursion_mm": np.round(excursion_mm, 3).tolist(),
                "xmax_mm": drv.ts.xmax_mm,
                "xmax_exceeded": max_exc > drv.ts.xmax_mm,
                "max_excursion_mm": round(max_exc, 2),
                "port_velocity_ms": np.round(port_vel_ms, 3).tolist(),
                "max_port_velocity_ms": round(max_vel, 2),
                "chuffing_warning": max_vel > PORT_VELOCITY_WARNING_MS,
                "pr_excursion_mm": (
                    np.round(enc_res.pr_excursion_mm * xo_mag, 3).tolist()
                    if enc_res.pr_excursion_mm is not None
                    else None
                ),
                "enclosure_metrics": enc_res.metrics,
                "crossover_components": xo_components,
                "stitch_offset_db": round(stitch_offset_db, 2),
            }
        )

    # System-level metrics
    summed_spl = 20.0 * np.log10(np.maximum(np.abs(summed_pressure), 1e-12) / P_REF)
    summed_phase = np.rad2deg(np.angle(summed_pressure))
    null_spl = 20.0 * np.log10(np.maximum(np.abs(inverted_null_pressure), 1e-12) / P_REF)

    # Group delay (ms): tau_g = -d(phi_unwrapped) / d(omega) * 1000
    unwrapped_rad = np.unwrap(np.angle(summed_pressure))
    omega = 2.0 * np.pi * freqs
    group_delay_ms = -np.gradient(unwrapped_rad, omega) * 1e3
    group_delay_ms = np.clip(group_delay_ms, -5.0, 60.0)

    # CTA-2034 / Spinorama-style directivity summary from primary diffraction polar curves
    spinorama: dict[str, Any] | None = None
    if primary_diffraction_payload is not None:
        hp = primary_diffraction_payload["horizontal_polar_db"]
        vp = primary_diffraction_payload["vertical_polar_db"]
        on_ax = np.asarray(hp.get("0", primary_diffraction_payload["raw_diffraction_db"]), dtype=float)
        h15 = np.asarray(hp.get("15", on_ax), dtype=float)
        h30 = np.asarray(hp.get("30", on_ax), dtype=float)
        h45 = np.asarray(hp.get("45", on_ax), dtype=float)
        h60 = np.asarray(hp.get("60", on_ax), dtype=float)
        v15 = np.asarray(vp.get("15", on_ax), dtype=float)
        v30 = np.asarray(vp.get("30", on_ax), dtype=float)

        # Listening Window (LW): RMS power average of 0, ±15, ±30 H & ±15 V
        lw_lin = np.mean([10.0 ** (c / 10.0) for c in (on_ax, h15, h30, v15)], axis=0)
        lw_db = 10.0 * np.log10(np.maximum(lw_lin, 1e-12))

        # Early Reflections / Sound Power (SP) weighted spatial average
        sp_lin = (
            0.12 * (10.0 ** (on_ax / 10.0))
            + 0.22 * (10.0 ** (h15 / 10.0))
            + 0.22 * (10.0 ** (h30 / 10.0))
            + 0.16 * (10.0 ** (h45 / 10.0))
            + 0.10 * (10.0 ** (h60 / 10.0))
            + 0.10 * (10.0 ** (v15 / 10.0))
            + 0.08 * (10.0 ** (v30 / 10.0))
        )
        sp_db = 10.0 * np.log10(np.maximum(sp_lin, 1e-12))
        di_db = on_ax - sp_db
        # Shift LW and SP onto the actual system SPL reference for Spinorama plotting
        offset = summed_spl - on_ax
        spinorama = {
            "on_axis_db": np.round(summed_spl, 2).tolist(),
            "listening_window_db": np.round(lw_db + offset, 2).tolist(),
            "sound_power_db": np.round(sp_db + offset, 2).tolist(),
            "directivity_index_db": np.round(di_db, 2).tolist(),
        }

    z_total = 1.0 / np.where(np.abs(total_admittance) < 1e-12, 1e-12, total_admittance)
    z_mag = np.abs(z_total)
    z_phase = np.rad2deg(np.angle(z_total))
    epdr = compute_epdr(z_total)

    # Room Placement & Boundary Loading (SBIR + LF boundary gain + cabin gain)
    room_res = solve_room_placement(freqs, design.placement, baffle_depth_m=design.baffle.depth_mm * 1e-3)
    in_room_pressure = summed_pressure * room_res["boundary_complex"]
    in_room_spl = 20.0 * np.log10(np.maximum(np.abs(in_room_pressure), 1e-12) / P_REF)

    # Reference passband SPL (200 Hz - 1 kHz)
    ref_mask = (freqs >= 200.0) & (freqs <= 1000.0)
    ref_spl_db = float(np.median(summed_spl[ref_mask])) if np.any(ref_mask) else float(np.median(summed_spl))
    ref_in_room_db = float(np.median(in_room_spl[ref_mask])) if np.any(ref_mask) else ref_spl_db

    f3_hz = _find_cutoff_hz(freqs, summed_spl, ref_spl_db, 3.0)
    in_room_f3_hz = _find_cutoff_hz(freqs, in_room_spl, ref_in_room_db, 3.0)
    f6_hz = _find_cutoff_hz(freqs, summed_spl, ref_spl_db, 6.0)
    f10_hz = _find_cutoff_hz(freqs, summed_spl, ref_spl_db, 10.0)

    min_z_idx = int(np.argmin(z_mag))
    min_epdr_idx = int(np.argmin(epdr))

    # Crossover inverted-polarity null depth (dB below summed SPL around crossover region)
    xo_null_depth_db: float | None = None
    if len(enabled_drivers) >= 2:
        fc_est = enabled_drivers[0].crossover.fc_hz
        xo_band = (freqs >= fc_est * 0.5) & (freqs <= fc_est * 2.0)
        if np.any(xo_band):
            xo_null_depth_db = round(float(np.min(null_spl[xo_band] - summed_spl[xo_band])), 2)

    time_ms, impulse_resp, step_resp = _compute_impulse_and_step(
        freqs, summed_pressure, fs=design.sample_rate_hz
    )

    return {
        "name": design.name,
        "speaker_type": design.speaker_type,
        "speaker_type_profile": SPEAKER_TYPE_PROFILES.get(design.speaker_type, {}),
        "frequencies_hz": np.round(freqs, 3).tolist(),
        "system": {
            "spl_db": np.round(summed_spl, 3).tolist(),
            "in_room_spl_db": np.round(in_room_spl, 3).tolist(),
            "phase_deg": np.round(summed_phase, 2).tolist(),
            "group_delay_ms": np.round(group_delay_ms, 3).tolist(),
            "inverted_null_spl_db": np.round(null_spl, 3).tolist(),
            "impedance_mag_ohm": np.round(z_mag, 3).tolist(),
            "impedance_phase_deg": np.round(z_phase, 2).tolist(),
            "epdr_ohm": np.round(epdr, 3).tolist(),
            "time_ms": time_ms,
            "impulse_response": impulse_resp,
            "step_response": step_resp,
            "spinorama": spinorama,
        },
        "room_placement": {
            k: v for k, v in room_res.items() if k != "boundary_complex"
        },
        "diffraction": primary_diffraction_payload,
        "drivers": driver_results,
        "summary": {
            "reference_spl_db": round(ref_spl_db, 2),
            "f3_hz": f3_hz,
            "in_room_f3_hz": in_room_f3_hz,
            "f6_hz": f6_hz,
            "f10_hz": f10_hz,
            "lf_boundary_gain_db": room_res["lf_boundary_gain_db"],
            "speaker_type": design.speaker_type,
            "placement_preset": design.placement.preset,
            "min_impedance_ohm": round(float(z_mag[min_z_idx]), 2),
            "min_impedance_hz": round(float(freqs[min_z_idx]), 1),
            "epdr_min_ohm": round(float(epdr[min_epdr_idx]), 2),
            "epdr_min_hz": round(float(freqs[min_epdr_idx]), 1),
            "crossover_null_depth_db": xo_null_depth_db,
            "max_excursion_mm": round(max(d["max_excursion_mm"] for d in driver_results), 2),
            "any_xmax_exceeded": any(d["xmax_exceeded"] for d in driver_results),
            "max_port_velocity_ms": round(max(d["max_port_velocity_ms"] for d in driver_results), 2),
            "any_chuffing_warning": any(d["chuffing_warning"] for d in driver_results),
            "input_voltage_v": design.input_voltage_v,
            "input_power_w": design.input_power_w,
        },
    }

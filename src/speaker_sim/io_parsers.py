"""Parsers for .FRD / .ZMA measurement files and Hybrid LF/HF Stitching Engine."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Tuple

import numpy as np
from scipy.signal import hilbert

from speaker_sim.constants import SPEED_OF_SOUND
from speaker_sim.models import MeasuredCurve

_SPLIT_RE = re.compile(r"[\s,;]+")


def _synthesize_minimum_phase(freqs: np.ndarray, mag_db: np.ndarray) -> np.ndarray:
    """Reconstruct minimum phase (deg) from log-frequency magnitude (dB) via Hilbert transform."""
    # Resample onto a dense uniform log-frequency grid for accurate discrete Hilbert transform
    log_f = np.log(np.maximum(freqs, 1e-3))
    n_grid = 2048
    u_grid = np.linspace(log_f[0], log_f[-1], n_grid)
    mag_u = np.interp(u_grid, log_f, mag_db)
    # Pad edges gently to minimize FFT wrap-around artifacts
    pad = 256
    mag_padded = np.pad(mag_u, (pad, pad), mode="edge")
    # Convert dB to Nepers: ln(|H|) = mag_dB * ln(10) / 20
    log_amp = mag_padded * (np.log(10.0) / 20.0)
    analytic = hilbert(log_amp)
    # Minimum phase: phi = -imag(hilbert(ln|H|))
    phase_rad_padded = -np.imag(analytic)
    phase_deg_u = np.rad2deg(phase_rad_padded[pad:-pad])
    return np.interp(log_f, u_grid, phase_deg_u)


def parse_frd_zma_text(text: str, source_name: str = "", is_zma: bool = False) -> MeasuredCurve:
    """Parse ASCII .FRD or .ZMA content, normalizing CRLF/LF and mixed delimiters."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    freqs: list[float] = []
    mags: list[float] = []
    phases: list[float] = []
    has_phase_col = True

    for raw_line in normalized.splitlines():
        line = raw_line.strip()
        if not line or line[0] in ("*", "#", ";", "/", "!"):
            continue
        parts = [p for p in _SPLIT_RE.split(line) if p]
        if len(parts) < 2:
            continue
        try:
            f_val = float(parts[0])
            m_val = float(parts[1])
            if f_val <= 0.0:
                continue
            if len(parts) >= 3:
                p_val = float(parts[2])
            else:
                has_phase_col = False
                p_val = 0.0
        except ValueError:
            # Header or metadata line
            continue
        freqs.append(f_val)
        mags.append(m_val)
        phases.append(p_val)

    if len(freqs) < 2:
        raise ValueError(f"Could not parse at least 2 valid frequency rows from '{source_name}'.")

    f_arr = np.asarray(freqs, dtype=float)
    m_arr = np.asarray(mags, dtype=float)
    p_arr = np.asarray(phases, dtype=float)

    # Sort ascending by frequency and deduplicate
    order = np.argsort(f_arr)
    f_arr, m_arr, p_arr = f_arr[order], m_arr[order], p_arr[order]
    f_arr, uniq_idx = np.unique(f_arr, return_index=True)
    m_arr, p_arr = m_arr[uniq_idx], p_arr[uniq_idx]

    phase_synthesized = False
    if not has_phase_col or np.allclose(p_arr, 0.0):
        if is_zma:
            mag_db = 20.0 * np.log10(np.maximum(m_arr, 1e-6))
            p_arr = _synthesize_minimum_phase(f_arr, mag_db)
        else:
            p_arr = _synthesize_minimum_phase(f_arr, m_arr)
        phase_synthesized = True

    return MeasuredCurve(
        frequencies_hz=f_arr.tolist(),
        magnitude=m_arr.tolist(),
        phase_deg=p_arr.tolist(),
        source_name=source_name,
        phase_synthesized=phase_synthesized,
    )


def load_frd_file(path: Path) -> MeasuredCurve:
    return parse_frd_zma_text(path.read_text(encoding="utf-8", errors="replace"), source_name=path.name, is_zma=False)


def load_zma_file(path: Path) -> MeasuredCurve:
    return parse_frd_zma_text(path.read_text(encoding="utf-8", errors="replace"), source_name=path.name, is_zma=True)


def interpolate_curve_complex(
    curve: MeasuredCurve,
    target_freqs: np.ndarray,
    is_db: bool = True,
) -> np.ndarray:
    """Interpolate a MeasuredCurve onto target_freqs in log-frequency space with unwrapped phase."""
    f_src = np.asarray(curve.frequencies_hz, dtype=float)
    m_src = np.asarray(curve.magnitude, dtype=float)
    p_src_rad = np.unwrap(np.deg2rad(np.asarray(curve.phase_deg, dtype=float)))

    log_src = np.log(np.maximum(f_src, 1e-3))
    log_tgt = np.log(np.maximum(target_freqs, 1e-3))

    m_interp = np.interp(log_tgt, log_src, m_src)
    p_interp = np.interp(log_tgt, log_src, p_src_rad)

    if is_db:
        lin_mag = 10.0 ** (m_interp / 20.0)
        return lin_mag * np.exp(1j * p_interp)
    return m_interp * np.exp(1j * p_interp)


def hybrid_stitch_response(
    freqs: np.ndarray,
    sim_lf_complex: np.ndarray,
    meas_frd: MeasuredCurve,
    stitch_low_hz: float = 200.0,
    stitch_high_hz: float = 400.0,
    z_offset_mm: float = 0.0,
) -> Tuple[np.ndarray, float]:
    """Merge simulated LF enclosure+baffle complex pressure with measured .FRD HF data.

    Applies level-alignment across the splice band, raised-cosine complex phase & magnitude
    crossfade, and physical voice-coil Z-offset time delay (e^{-j*w*dz/c}).

    Returns:
        (stitched_complex_pressure, level_offset_db_applied_to_sim)
    """
    meas_complex = interpolate_curve_complex(meas_frd, freqs, is_db=True)

    f_lo = max(20.0, min(stitch_low_hz, stitch_high_hz * 0.9))
    f_hi = max(f_lo * 1.1, stitch_high_hz)

    # Align simulated LF passband level to measured curve inside the splice region
    in_band = (freqs >= f_lo) & (freqs <= f_hi)
    if not np.any(in_band):
        idx_mid = int(np.argmin(np.abs(freqs - np.sqrt(f_lo * f_hi))))
        in_band = np.zeros_like(freqs, dtype=bool)
        in_band[idx_mid] = True

    sim_db = 20.0 * np.log10(np.maximum(np.abs(sim_lf_complex), 1e-12))
    meas_db = 20.0 * np.log10(np.maximum(np.abs(meas_complex), 1e-12))
    level_offset_db = float(np.median(meas_db[in_band] - sim_db[in_band]))
    sim_aligned = sim_lf_complex * (10.0 ** (level_offset_db / 20.0))

    # Align phase continuity at the geometric midpoint of the splice band
    log_f = np.log(freqs)
    log_lo, log_hi = np.log(f_lo), np.log(f_hi)
    t = np.clip((log_f - log_lo) / (log_hi - log_lo), 0.0, 1.0)
    # Smooth raised-cosine weight: 0 -> pure sim LF, 1 -> pure measured HF
    w_meas = 0.5 * (1.0 - np.cos(np.pi * t))

    sim_phase = np.unwrap(np.angle(sim_aligned))
    meas_phase = np.unwrap(np.angle(meas_complex))
    mid_idx = int(np.argmin(np.abs(t - 0.5)))
    # Shift sim_phase by multiples of 2*pi only if needed to avoid phase-wrapping cancellation
    phase_diff = meas_phase[mid_idx] - sim_phase[mid_idx]
    wrapped_shift = 2.0 * np.pi * np.round(phase_diff / (2.0 * np.pi))
    sim_phase_aligned = sim_phase + wrapped_shift

    blended_mag_db = (1.0 - w_meas) * (sim_db + level_offset_db) + w_meas * meas_db
    blended_phase = (1.0 - w_meas) * sim_phase_aligned + w_meas * meas_phase
    stitched = (10.0 ** (blended_mag_db / 20.0)) * np.exp(1j * blended_phase)

    # Apply physical acoustic Z-offset (positive z_offset_mm = voice coil deeper behind baffle)
    if abs(z_offset_mm) > 1e-6:
        delay_s = (z_offset_mm * 1e-3) / SPEED_OF_SOUND
        stitched = stitched * np.exp(-1j * 2.0 * np.pi * freqs * delay_s)

    return stitched, level_offset_db

"""Active DSP biquad filter engine and exporters (MiniDSP, SigmaDSP, CamillaDSP, Equalizer APO)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from speaker_sim.models import CrossoverConfig, SystemDesign


@dataclass
class BiquadSection:
    """Standard Direct-Form II normalized biquad (a0 = 1.0)."""

    label: str
    filter_kind: str  # lowshelf, lowpass, highpass, peaking
    f0_hz: float
    q: float
    gain_db: float
    b0: float
    b1: float
    b2: float
    a1: float
    a2: float

    def evaluate(self, freqs: np.ndarray, fs: int) -> np.ndarray:
        """Evaluate exact digital complex frequency response H(e^{j*w}) at freqs."""
        w = 2.0 * np.pi * freqs / fs
        z_inv = np.exp(-1j * w)
        z_inv2 = z_inv * z_inv
        num = self.b0 + self.b1 * z_inv + self.b2 * z_inv2
        den = 1.0 + self.a1 * z_inv + self.a2 * z_inv2
        return num / den


@dataclass
class DspChainResult:
    """Evaluated DSP chain for one driver way."""

    transfer_fn: np.ndarray
    bsc_only_transfer_fn: np.ndarray
    biquads: list[BiquadSection] = field(default_factory=list)
    gain_db: float = 0.0
    delay_ms: float = 0.0


def _biquad_lowshelf(f0: float, gain_db: float, q: float, fs: int, label: str = "BSC LowShelf") -> BiquadSection:
    a_amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * min(f0, fs * 0.45) / fs
    cos_w0 = float(np.cos(w0))
    sin_w0 = float(np.sin(w0))
    alpha = sin_w0 / (2.0 * max(q, 0.1))
    two_sqrt_a_alpha = 2.0 * float(np.sqrt(a_amp)) * alpha

    b0 = a_amp * ((a_amp + 1.0) - (a_amp - 1.0) * cos_w0 + two_sqrt_a_alpha)
    b1 = 2.0 * a_amp * ((a_amp - 1.0) - (a_amp + 1.0) * cos_w0)
    b2 = a_amp * ((a_amp + 1.0) - (a_amp - 1.0) * cos_w0 - two_sqrt_a_alpha)
    a0 = (a_amp + 1.0) + (a_amp - 1.0) * cos_w0 + two_sqrt_a_alpha
    a1 = -2.0 * ((a_amp - 1.0) + (a_amp + 1.0) * cos_w0)
    a2 = (a_amp + 1.0) + (a_amp - 1.0) * cos_w0 - two_sqrt_a_alpha

    return BiquadSection(label, "lowshelf", f0, q, gain_db, b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)


def _biquad_peaking(f0: float, gain_db: float, q: float, fs: int, label: str = "Notch EQ") -> BiquadSection:
    a_amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * min(f0, fs * 0.45) / fs
    cos_w0 = float(np.cos(w0))
    sin_w0 = float(np.sin(w0))
    alpha = sin_w0 / (2.0 * max(q, 0.1))

    b0 = 1.0 + alpha * a_amp
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a_amp
    a0 = 1.0 + alpha / a_amp
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a_amp

    return BiquadSection(label, "peaking", f0, q, gain_db, b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)


def _biquad_lphp(f0: float, q: float, fs: int, is_hp: bool, label: str) -> BiquadSection:
    w0 = 2.0 * np.pi * min(f0, fs * 0.45) / fs
    cos_w0 = float(np.cos(w0))
    sin_w0 = float(np.sin(w0))
    alpha = sin_w0 / (2.0 * max(q, 0.1))

    if is_hp:
        b0 = (1.0 + cos_w0) / 2.0
        b1 = -(1.0 + cos_w0)
        b2 = (1.0 + cos_w0) / 2.0
    else:
        b0 = (1.0 - cos_w0) / 2.0
        b1 = 1.0 - cos_w0
        b2 = (1.0 - cos_w0) / 2.0

    a0 = 1.0 + alpha
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha
    kind = "highpass" if is_hp else "lowpass"
    return BiquadSection(label, kind, f0, q, 0.0, b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0)


def _biquad_first_order(f0: float, fs: int, is_hp: bool, label: str) -> BiquadSection:
    k = float(np.tan(np.pi * min(f0, fs * 0.45) / fs))
    norm = 1.0 / (1.0 + k)
    if is_hp:
        b0 = norm
        b1 = -norm
    else:
        b0 = k * norm
        b1 = k * norm
    a1 = (k - 1.0) * norm
    kind = "highpass" if is_hp else "lowpass"
    return BiquadSection(label, kind, f0, 0.5, 0.0, b0, b1, 0.0, a1, 0.0)


def _filter_sections(fc: float, alignment: str, is_hp: bool, fs: int, prefix: str) -> list[BiquadSection]:
    al = alignment.lower()
    if al == "bw1":
        return [_biquad_first_order(fc, fs, is_hp, f"{prefix} BW1")]
    if al == "bw2":
        return [_biquad_lphp(fc, 0.7071, fs, is_hp, f"{prefix} BW2")]
    if al == "lr2":
        return [_biquad_lphp(fc, 0.5, fs, is_hp, f"{prefix} LR2")]
    if al == "bessel2":
        return [_biquad_lphp(fc, 0.57735, fs, is_hp, f"{prefix} Bessel2")]
    if al == "bw3":
        return [
            _biquad_first_order(fc, fs, is_hp, f"{prefix} BW3-1"),
            _biquad_lphp(fc, 1.0, fs, is_hp, f"{prefix} BW3-2"),
        ]
    if al == "lr4":
        return [
            _biquad_lphp(fc, 0.7071, fs, is_hp, f"{prefix} LR4-1"),
            _biquad_lphp(fc, 0.7071, fs, is_hp, f"{prefix} LR4-2"),
        ]
    # BW4
    return [
        _biquad_lphp(fc, 0.5412, fs, is_hp, f"{prefix} BW4-1"),
        _biquad_lphp(fc, 1.3066, fs, is_hp, f"{prefix} BW4-2"),
    ]


def solve_dsp_crossover(
    freqs: np.ndarray,
    xo: CrossoverConfig,
    sample_rate_hz: int = 48000,
) -> DspChainResult:
    """Build and evaluate active DSP biquad cascade (BSC shelf + crossover + notch + gain + delay)."""
    biquads: list[BiquadSection] = []
    tf = np.ones(freqs.shape[0], dtype=complex)
    bsc_tf = np.ones(freqs.shape[0], dtype=complex)

    if xo.bsc_enabled:
        bq_bsc = _biquad_lowshelf(xo.dsp_bsc_f0_hz, xo.dsp_bsc_gain_db, xo.dsp_bsc_q, sample_rate_hz)
        biquads.append(bq_bsc)
        bsc_tf = bq_bsc.evaluate(freqs, sample_rate_hz)
        tf = tf * bsc_tf

    if xo.filter_type == "lowpass":
        biquads.extend(_filter_sections(xo.fc_hz, xo.alignment, False, sample_rate_hz, "LP"))
    elif xo.filter_type == "highpass":
        biquads.extend(_filter_sections(xo.fc_hz, xo.alignment, True, sample_rate_hz, "HP"))
    elif xo.filter_type == "bandpass":
        biquads.extend(_filter_sections(xo.fc_hz, xo.alignment, True, sample_rate_hz, "BP-HP"))
        fc_hi = xo.fc_high_hz or (xo.fc_hz * 5.0)
        biquads.extend(_filter_sections(fc_hi, xo.alignment, False, sample_rate_hz, "BP-LP"))

    if xo.notch_enabled:
        biquads.append(_biquad_peaking(xo.notch_f0_hz, -abs(xo.notch_depth_db), xo.notch_q, sample_rate_hz))

    # Evaluate all non-BSC biquads
    start_idx = 1 if xo.bsc_enabled else 0
    for bq in biquads[start_idx:]:
        tf = tf * bq.evaluate(freqs, sample_rate_hz)

    if abs(xo.dsp_gain_db) > 1e-6:
        tf = tf * (10.0 ** (xo.dsp_gain_db / 20.0))

    if xo.dsp_delay_ms > 1e-6:
        tf = tf * np.exp(-1j * 2.0 * np.pi * freqs * (xo.dsp_delay_ms * 1e-3))

    return DspChainResult(
        transfer_fn=tf,
        bsc_only_transfer_fn=bsc_tf,
        biquads=biquads,
        gain_db=xo.dsp_gain_db,
        delay_ms=xo.dsp_delay_ms,
    )


def export_dsp_filters(design: SystemDesign, target_format: str) -> str:
    """Export DSP biquad parameters in MiniDSP, SigmaDSP, CamillaDSP YAML, or Equalizer APO format."""
    fmt = target_format.lower()
    dummy_f = np.array([100.0, 1000.0])
    fs = design.sample_rate_hz

    chains: list[tuple[str, DspChainResult]] = []
    for drv in design.drivers:
        if not drv.enabled:
            continue
        chains.append((drv.id, solve_dsp_crossover(dummy_f, drv.crossover, fs)))

    if fmt == "minidsp":
        # MiniDSP negates a1, a2 in its biquad text format
        lines = [f"# MiniDSP Biquad Export ({design.name}, Fs={fs} Hz)"]
        for drv_id, ch in chains:
            lines.append(f"\n# --- Channel: {drv_id} (Gain: {ch.gain_db:+.2f} dB, Delay: {ch.delay_ms:.3f} ms) ---")
            for idx, bq in enumerate(ch.biquads, 1):
                lines.append(f"biquad{idx},  # {bq.label} ({bq.f0_hz:.1f} Hz, Q={bq.q:.3f})")
                lines.append(f"  b0={bq.b0:.10f},")
                lines.append(f"  b1={bq.b1:.10f},")
                lines.append(f"  b2={bq.b2:.10f},")
                lines.append(f"  a1={-bq.a1:.10f},")
                lines.append(f"  a2={-bq.a2:.10f},")
        return "\n".join(lines) + "\n"

    if fmt == "sigmadsp":
        lines = [f"; SigmaDSP Biquad Coefficients ({design.name}, Fs={fs} Hz)"]
        for drv_id, ch in chains:
            lines.append(f"\n; Channel: {drv_id}")
            for idx, bq in enumerate(ch.biquads, 1):
                lines.append(
                    f"Stage{idx} ({bq.label}): B0={bq.b0:.8f} B1={bq.b1:.8f} B2={bq.b2:.8f} "
                    f"A1={-bq.a1:.8f} A2={-bq.a2:.8f}"
                )
        return "\n".join(lines) + "\n"

    if fmt == "camilladsp":
        lines = [
            f"# CamillaDSP YAML Configuration — {design.name}",
            "devices:",
            f"  samplerate: {fs}",
            "  chunksize: 1024",
            "filters:",
        ]
        for drv_id, ch in chains:
            for idx, bq in enumerate(ch.biquads, 1):
                fname = f"{drv_id}_bq{idx}"
                lines.append(f"  {fname}:")
                lines.append("    type: Biquad")
                lines.append("    parameters:")
                lines.append("      type: Free")
                lines.append(f"      b0: {bq.b0:.10f}")
                lines.append(f"      b1: {bq.b1:.10f}")
                lines.append(f"      b2: {bq.b2:.10f}")
                lines.append(f"      a1: {bq.a1:.10f}")
                lines.append(f"      a2: {bq.a2:.10f}")
            if abs(ch.gain_db) > 1e-4:
                lines.append(f"  {drv_id}_gain:")
                lines.append("    type: Gain")
                lines.append("    parameters:")
                lines.append(f"      gain: {ch.gain_db:.2f}")
            if ch.delay_ms > 1e-4:
                lines.append(f"  {drv_id}_delay:")
                lines.append("    type: Delay")
                lines.append("    parameters:")
                lines.append(f"      delay: {ch.delay_ms:.3f}")
                lines.append("      unit: ms")
        return "\n".join(lines) + "\n"

    # Equalizer APO (.txt)
    lines = [f"# Equalizer APO Config — {design.name} (Fs={fs} Hz)"]
    for drv_id, ch in chains:
        lines.append(f"\n# --- Driver: {drv_id} ---")
        if abs(ch.gain_db) > 1e-4:
            lines.append(f"Preamp: {ch.gain_db:+.2f} dB")
        for bq in ch.biquads:
            if bq.filter_kind == "lowshelf":
                lines.append(f"Filter: ON LSC Fc {bq.f0_hz:.1f} Hz Gain {bq.gain_db:+.2f} dB Q {bq.q:.3f}")
            elif bq.filter_kind == "peaking":
                lines.append(f"Filter: ON PK Fc {bq.f0_hz:.1f} Hz Gain {bq.gain_db:+.2f} dB Q {bq.q:.3f}")
            elif bq.filter_kind == "lowpass":
                lines.append(f"Filter: ON LPQ Fc {bq.f0_hz:.1f} Hz Q {bq.q:.4f}")
            elif bq.filter_kind == "highpass":
                lines.append(f"Filter: ON HPQ Fc {bq.f0_hz:.1f} Hz Q {bq.q:.4f}")
    return "\n".join(lines) + "\n"

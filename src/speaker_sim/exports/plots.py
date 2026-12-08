"""Headless SVG/PNG plot generator (matplotlib Agg) for CLI and Antigravity Skill mode."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from speaker_sim.constants import PORT_VELOCITY_WARNING_MS


def generate_analysis_plots(
    result: dict[str, Any],
    out_dir: Path,
    fmt: str = "svg",
) -> list[Path]:
    """Render all 5 acoustic analysis figures to out_dir as SVG or PNG."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = "png" if fmt.lower() == "png" else "svg"
    freqs = np.asarray(result["frequencies_hz"], dtype=float)
    sys_data = result["system"]
    drivers = result["drivers"]
    created: list[Path] = []

    plt.style.use("dark_background")

    # 1. System SPL + Individual Ways + Inverted Polarity Null
    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=150)
    ax.semilogx(freqs, sys_data["spl_db"], color="#38bdf8", linewidth=2.2, label="System Sum SPL")
    if len(drivers) >= 2:
        ax.semilogx(freqs, sys_data["inverted_null_spl_db"], color="#f43f5e", linestyle="--", linewidth=1.2, alpha=0.8, label="Inverted-Polarity Null")
    for drv in drivers:
        ax.semilogx(freqs, drv["spl_db"], linewidth=1.3, alpha=0.85, label=f"{drv['name']} ({drv['role']})")
    ax.set_xlim(10, 20000)
    ref = result["summary"]["reference_spl_db"]
    ax.set_ylim(ref - 35, ref + 12)
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("SPL (dB @ 1m)")
    ax.set_title(f"System SPL Response — {result['name']} (F3={result['summary']['f3_hz']} Hz)")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(fontsize=8)
    p1 = out_dir / f"01_spl_response.{ext}"
    fig.tight_layout()
    fig.savefig(p1)
    plt.close(fig)
    created.append(p1)

    # 2. Baffle Diffraction & BSC Transfer Function
    diff = result.get("diffraction")
    if diff:
        fig, ax = plt.subplots(figsize=(9, 4.5), dpi=150)
        ax.semilogx(freqs, diff["raw_diffraction_db"], color="#fb923c", linewidth=2.0, label="Raw Baffle Diffraction")
        ax.semilogx(freqs, diff["bsc_transfer_db"], color="#a78bfa", linestyle="--", linewidth=1.5, label="BSC Filter Transfer")
        ax.semilogx(freqs, diff["compensated_diffraction_db"], color="#4ade80", linewidth=2.0, label="Compensated (Diff + BSC)")
        ax.set_xlim(20, 20000)
        ax.set_xlabel("Frequency (Hz)")
        ax.set_ylabel("Relative Level (dB)")
        ax.set_title(f"Baffle Diffraction & BSC (f_step ≈ {diff['f_step_hz']} Hz)")
        ax.grid(True, which="both", alpha=0.25)
        ax.legend(fontsize=8)
        p2 = out_dir / f"02_diffraction_bsc.{ext}"
        fig.tight_layout()
        fig.savefig(p2)
        plt.close(fig)
        created.append(p2)

    # 3. System Electrical Impedance & EPDR
    fig, ax1 = plt.subplots(figsize=(9, 4.5), dpi=150)
    ax1.semilogx(freqs, sys_data["impedance_mag_ohm"], color="#38bdf8", linewidth=2.0, label="|Z| Magnitude (Ω)")
    ax1.semilogx(freqs, sys_data["epdr_ohm"], color="#f43f5e", linestyle="--", linewidth=1.6, label=f"EPDR (min {result['summary']['epdr_min_ohm']} Ω)")
    ax1.set_xlim(10, 20000)
    ax1.set_ylim(0, min(60, max(20, float(np.percentile(sys_data["impedance_mag_ohm"], 98)) * 1.2)))
    ax1.set_xlabel("Frequency (Hz)")
    ax1.set_ylabel("Impedance / EPDR (Ω)", color="#38bdf8")
    ax1.grid(True, which="both", alpha=0.25)
    ax2 = ax1.twinx()
    ax2.semilogx(freqs, sys_data["impedance_phase_deg"], color="#facc15", alpha=0.65, linewidth=1.2, label="Phase (°)")
    ax2.set_ylim(-90, 90)
    ax2.set_ylabel("Phase (deg)", color="#facc15")
    ax1.set_title(f"System Impedance & EPDR (Min |Z|={result['summary']['min_impedance_ohm']} Ω @ {result['summary']['min_impedance_hz']} Hz)")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, fontsize=8, loc="upper right")
    p3 = out_dir / f"03_impedance_epdr.{ext}"
    fig.tight_layout()
    fig.savefig(p3)
    plt.close(fig)
    created.append(p3)

    # 4. Acoustic Phase & Step/Impulse Response
    fig, (ax_p, ax_t) = plt.subplots(2, 1, figsize=(9, 6.0), dpi=150)
    ax_p.semilogx(freqs, sys_data["phase_deg"], color="#38bdf8", linewidth=1.5, label="System Phase")
    for drv in drivers:
        ax_p.semilogx(freqs, drv["phase_deg"], linewidth=1.0, alpha=0.75, label=f"{drv['id']} Phase")
    ax_p.set_xlim(10, 20000)
    ax_p.set_ylim(-185, 185)
    ax_p.set_xlabel("Frequency (Hz)")
    ax_p.set_ylabel("Phase (deg)")
    ax_p.set_title("Acoustic Phase Tracking & Time-Domain Step / Impulse Response")
    ax_p.grid(True, which="both", alpha=0.25)
    ax_p.legend(fontsize=8)

    ax_t.plot(sys_data["time_ms"], sys_data["impulse_response"], color="#38bdf8", linewidth=1.4, label="Impulse")
    ax_t.plot(sys_data["time_ms"], sys_data["step_response"], color="#4ade80", linewidth=1.8, label="Step Response")
    ax_t.set_xlabel("Time (ms)")
    ax_t.set_ylabel("Normalized Amplitude")
    ax_t.grid(True, alpha=0.25)
    ax_t.legend(fontsize=8)
    p4 = out_dir / f"04_phase_step.{ext}"
    fig.tight_layout()
    fig.savefig(p4)
    plt.close(fig)
    created.append(p4)

    # 5. Cone Excursion & Port Velocity
    fig, (ax_e, ax_v) = plt.subplots(2, 1, figsize=(9, 6.0), dpi=150)
    for drv in drivers:
        ax_e.semilogx(freqs, drv["excursion_mm"], linewidth=1.8, label=f"{drv['id']} (Xmax={drv['xmax_mm']}mm)")
        ax_e.axhline(drv["xmax_mm"], linestyle=":", alpha=0.6)
        if drv["max_port_velocity_ms"] > 0.01:
            ax_v.semilogx(freqs, drv["port_velocity_ms"], linewidth=1.8, label=f"{drv['id']} Vent")
    ax_e.set_xlim(10, 500)
    ax_e.set_ylabel("Excursion (mm)")
    ax_e.set_title(f"Mechanical & Aerodynamic Limits @ {result['summary']['input_power_w']} W")
    ax_e.grid(True, which="both", alpha=0.25)
    ax_e.legend(fontsize=8)

    ax_v.axhline(PORT_VELOCITY_WARNING_MS, color="#f43f5e", linestyle="--", linewidth=1.2, label="Chuffing Limit (17 m/s)")
    ax_v.set_xlim(10, 500)
    ax_v.set_xlabel("Frequency (Hz)")
    ax_v.set_ylabel("Port Velocity (m/s)")
    ax_v.grid(True, which="both", alpha=0.25)
    ax_v.legend(fontsize=8)
    p5 = out_dir / f"05_excursion_port_velocity.{ext}"
    fig.tight_layout()
    fig.savefig(p5)
    plt.close(fig)
    created.append(p5)

    return created

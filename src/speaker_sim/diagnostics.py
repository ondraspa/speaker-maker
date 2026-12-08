"""Acoustic Resonance & Problem Diagnostics Engine (Tunnel Modes, Cavity Standing Waves, Wall Bending, Mechanical Limits)."""

from __future__ import annotations

from typing import Any

import numpy as np

from speaker_sim.constants import PORT_VELOCITY_WARNING_MS, SPEED_OF_SOUND
from speaker_sim.models import SystemDesign
from speaker_sim.storage import SPEAKER_TYPE_PROFILES


def diagnose_resonances_and_problems(
    design: SystemDesign,
    analysis_result: dict[str, Any],
    model_3d: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Identify acoustic resonances, standing-wave dips, structural wall modes, and mechanical/electrical issues."""
    issues: list[dict[str, Any]] = []
    freqs = np.asarray(analysis_result["frequencies_hz"], dtype=float)
    sys_spl = np.asarray(analysis_result["system"]["spl_db"], dtype=float)
    summary = analysis_result["summary"]

    # 1. Sound Tunnel Standing-Wave & Pipe Cancellation Diagnostics
    if model_3d and "pressure_field" in model_3d:
        pf = model_3d["pressure_field"]
        f_pf = np.asarray(pf["field_freqs_hz"], dtype=float)
        t_spl = np.asarray(pf["tunnel_spl_db"], dtype=float)
        # Detect local dips (> 3.5 dB below local smoothed envelope) in 70 Hz - 1200 Hz
        band = (f_pf >= 70.0) & (f_pf <= 1200.0)
        if np.sum(band) >= 6:
            f_b = f_pf[band]
            s_b = t_spl[band]
            # Simple 7-point moving median baseline
            k = 7
            padded = np.pad(s_b, k // 2, mode="edge")
            baseline = np.array([np.median(padded[i : i + k]) for i in range(len(s_b))])
            diff = s_b - baseline

            min_i = int(np.argmin(diff))
            if diff[min_i] < -2.8:
                dip_f = float(f_b[min_i])
                issues.append(
                    {
                        "id": "tunnel_cancellation_dip",
                        "severity": "critical" if diff[min_i] < -5.5 else "warning",
                        "category": "Sound Tunnel Mode",
                        "frequency_hz": round(dip_f, 1),
                        "magnitude": f"{diff[min_i]:.1f} dB dip",
                        "title": f"Tunnel Standing-Wave Cancellation at {dip_f:.0f} Hz",
                        "detail": "Half-wave / odd-harmonic out-of-phase cancellation between driver and tunnel mouth.",
                        "recommendation": "Use Reverse-Topology Organic Optimization, increase reverse taper (wider throat -> narrower mouth), or offset driver 18–25% from closed end.",
                    }
                )

            max_i = int(np.argmax(diff))
            if diff[max_i] > 2.8:
                pk_f = float(f_b[max_i])
                issues.append(
                    {
                        "id": "tunnel_harmonic_peak",
                        "severity": "warning",
                        "category": "Sound Tunnel Mode",
                        "frequency_hz": round(pk_f, 1),
                        "magnitude": f"+{diff[max_i]:.1f} dB peak",
                        "title": f"Tunnel Pipe Resonance Peak at {pk_f:.0f} Hz",
                        "detail": "Undamped higher-order quarter-wave harmonic resonance along the sound tunnel.",
                        "recommendation": "Increase throat fibrous stuffing density (8–14 kg/m³) or apply organic cross-section tapering.",
                    }
                )

    # 2. Internal 3D Cavity Standing Waves (Axial Modes)
    w_m = max(0.05, (design.baffle.width_mm - 2.0 * design.baffle.wall_thickness_mm) * 1e-3)
    h_m = max(0.05, (design.baffle.height_mm - 2.0 * design.baffle.wall_thickness_mm) * 1e-3)
    d_m = max(0.05, (design.baffle.depth_mm - 2.0 * design.baffle.wall_thickness_mm) * 1e-3)
    cavity_modes = [
        ("Height Axial (0,1,0)", SPEED_OF_SOUND / (2.0 * h_m)),
        ("Depth Axial (0,0,1)", SPEED_OF_SOUND / (2.0 * d_m)),
        ("Width Axial (1,0,0)", SPEED_OF_SOUND / (2.0 * w_m)),
    ]
    is_organic_shell = design.chamber.enabled and design.chamber.shell_style == "organic_loft"
    for label, f_mode in cavity_modes:
        if f_mode < 1800.0:
            issues.append(
                {
                    "id": f"cavity_{label[:3].lower()}",
                    "severity": "info" if is_organic_shell else "warning",
                    "category": "Internal Cavity Standing Wave",
                    "frequency_hz": round(f_mode, 1),
                    "magnitude": "Dispersed (Organic)" if is_organic_shell else "Parallel-Wall Risk",
                    "title": f"{label} Standing Wave at {f_mode:.0f} Hz",
                    "detail": (
                        "Organic curved shell disperses parallel-wall reflections."
                        if is_organic_shell
                        else "Parallel internal cabinet walls can sustain a strong standing wave at this frequency."
                    ),
                    "recommendation": (
                        "Curved organic walls already suppress this mode; add light polyfill near center."
                        if is_organic_shell
                        else "Switch to Organic Loft / Teardrop shell or add internal damping wool at cavity midpoint."
                    ),
                }
            )

    # 3. Structural Cabinet Wall Bending Modes (from materials.py)
    if model_3d and "structure" in model_3d:
        for wm in model_3d["structure"]["wall_modes"]:
            if wm["severity"] in ("critical", "warning"):
                issues.append(
                    {
                        "id": f"wall_{wm['panel'].lower().replace(' ', '_')}",
                        "severity": wm["severity"],
                        "category": "Cabinet Wall Resonance",
                        "frequency_hz": wm["mode_11_hz"],
                        "magnitude": f"Q ≈ {wm['damping_q']}",
                        "title": f"{wm['panel']} Bending Mode (1,1) at {wm['mode_11_hz']:.0f} Hz",
                        "detail": f"Structural panel mode falls inside active midrange/woofer passband ({model_3d['structure']['material']['name']}).",
                        "recommendation": "Increase wall thickness, add internal cross-bracing, use Organic Loft curvature, or switch to Mineral Composite / CF-Nylon.",
                    }
                )

    # 4. Mechanical Excursion (Xmax) & Port Chuffing & Amplifier Load (EPDR)
    if summary.get("any_xmax_exceeded"):
        issues.append(
            {
                "id": "xmax_exceeded",
                "severity": "critical",
                "category": "Mechanical Limit",
                "frequency_hz": summary.get("f6_hz") or 30.0,
                "magnitude": f"{summary['max_excursion_mm']} mm",
                "title": f"Driver Exceeds Xmax at {summary['input_power_w']} W",
                "detail": "Cone excursion exceeds linear Xmax below tuning or in sub-bass region.",
                "recommendation": "Add a subsonic high-pass filter (25–30 Hz), reduce box volume slightly, or lower input power.",
            }
        )

    if summary.get("any_chuffing_warning"):
        issues.append(
            {
                "id": "port_chuffing",
                "severity": "warning",
                "category": "Aerodynamic Turbulence",
                "frequency_hz": summary.get("f6_hz") or 40.0,
                "magnitude": f"{summary['max_port_velocity_ms']} m/s",
                "title": f"Port / Vent Chuffing Risk ({summary['max_port_velocity_ms']} m/s > {PORT_VELOCITY_WARNING_MS} m/s)",
                "detail": "Peak air velocity in vent/mouth exceeds 5% Mach threshold, risking audible turbulence and compression.",
                "recommendation": "Increase port diameter / tunnel mouth area or add flared radii to port ends.",
            }
        )

    if summary.get("epdr_min_ohm", 8.0) < 3.0:
        issues.append(
            {
                "id": "low_epdr",
                "severity": "warning",
                "category": "Amplifier Load",
                "frequency_hz": summary["epdr_min_hz"],
                "magnitude": f"EPDR {summary['epdr_min_ohm']} Ω",
                "title": f"Difficult Reactive Load (EPDR = {summary['epdr_min_ohm']} Ω @ {summary['epdr_min_hz']} Hz)",
                "detail": "Combined low impedance and reactive phase angle increases amplifier output-stage dissipation.",
                "recommendation": "Enable Zobel impedance linearization or verify amplifier is rated for 2–4 Ω loads.",
            }
        )

    # 5. Room Placement, SBIR & Boundary Loading Diagnostics
    rp = analysis_result.get("room_placement")
    if rp and rp.get("enabled"):
        for idx_n, notch in enumerate(rp.get("sbir_notches", [])):
            nf = float(notch["frequency_hz"])
            if 65.0 <= nf <= 450.0:
                issues.append(
                    {
                        "id": f"sbir_{idx_n}",
                        "severity": "warning" if "Front Wall" in notch["boundary"] or "Desk" in notch["boundary"] else "info",
                        "category": "Room Placement / SBIR",
                        "frequency_hz": nf,
                        "magnitude": f"d = {notch['distance_m']} m",
                        "title": f"{notch['boundary']} Interference Dip near {nf:.0f} Hz",
                        "detail": f"Quarter-wave boundary cancellation caused by speaker placement {notch['distance_m']} m from surface.",
                        "recommendation": "Move speaker closer (<0.20 m) to push SBIR above woofer baffle-step, pull further (>1.1 m), add wall absorber, or use flush in-wall mounting.",
                    }
                )
        # Rear-port choking check when speaker is placed very close to front wall / shelf
        if rp.get("rear_clearance_mm", 999.0) < 95.0 and design.placement.preset != "in_wall_flush":
            has_vent = any(
                d.enabled and d.enclosure.topology in ("vented", "transmission_line", "tapered_tl", "mltl")
                for d in design.drivers
            )
            if has_vent:
                issues.append(
                    {
                        "id": "rear_port_choking",
                        "severity": "warning",
                        "category": "Room Placement / Port Clearance",
                        "frequency_hz": summary.get("f6_hz") or 45.0,
                        "magnitude": f"{rp['rear_clearance_mm']:.0f} mm gap",
                        "title": f"Tight Rear Wall Clearance ({rp['rear_clearance_mm']:.0f} mm) — Rear Port Choking Risk",
                        "detail": "Rear-firing vents or transmission-line mouths placed < 100 mm from a wall detune downward and increase chuffing.",
                        "recommendation": "Route the port/tunnel mouth to the front baffle or bottom plinth, or increase rear wall clearance to ≥ 150 mm.",
                    }
                )
        if rp.get("lf_boundary_gain_db", 0.0) > 6.5:
            issues.append(
                {
                    "id": "corner_bass_boom",
                    "severity": "info",
                    "category": "Room Placement / Boundary Gain",
                    "frequency_hz": 55.0,
                    "magnitude": f"+{rp['lf_boundary_gain_db']} dB LF",
                    "title": f"Strong Room Boundary Bass Gain (+{rp['lf_boundary_gain_db']} dB)",
                    "detail": "Corner / close-wall placement strongly reinforces sub-100 Hz bass.",
                    "recommendation": "Reduce passive BSC shelving or apply a -3 to -5 dB DSP low-shelf trim to keep bass tight.",
                }
            )

    # 6. Speaker Type & Real Driver Mechanical Fit Checks
    st_profile = SPEAKER_TYPE_PROFILES.get(design.speaker_type)
    if st_profile:
        target_f3 = float(st_profile["target_f3_hz"])
        eff_f3 = summary.get("in_room_f3_hz") or summary.get("f3_hz")
        if eff_f3 and eff_f3 > target_f3 * 1.25:
            issues.append(
                {
                    "id": "speaker_type_f3",
                    "severity": "info",
                    "category": f"Speaker Type ({st_profile['label']})",
                    "frequency_hz": eff_f3,
                    "magnitude": f"F3 {eff_f3:.0f} Hz",
                    "title": f"Bass Extension ({eff_f3:.0f} Hz) Above {st_profile['label']} Target ({target_f3:.0f} Hz)",
                    "detail": f"Typical {st_profile['label']} designs reach ~{target_f3:.0f} Hz in-room.",
                    "recommendation": "Run Reverse-Topology Organic Optimizer or select a lower-Fs real driver (e.g. Scan-Speak 18W/8531G00 or Purifi PTT6.5W04).",
                }
            )
    # Check physical driver mounting depth vs cabinet internal depth
    internal_depth_mm = design.baffle.depth_mm - 2.0 * design.baffle.wall_thickness_mm
    for drv in design.drivers:
        if drv.enabled and drv.ts.mounting_depth_mm > internal_depth_mm - 15.0:
            issues.append(
                {
                    "id": f"depth_fit_{drv.id}",
                    "severity": "critical",
                    "category": "Mechanical Clearance",
                    "frequency_hz": drv.ts.fs_hz,
                    "magnitude": f"{drv.ts.mounting_depth_mm:.0f} mm",
                    "title": f"{drv.name} Magnet Depth ({drv.ts.mounting_depth_mm:.0f} mm) Crowds Cabinet Depth ({internal_depth_mm:.0f} mm)",
                    "detail": "Less than 15 mm rear magnet pole-vent clearance inside cabinet.",
                    "recommendation": "Increase cabinet depth or choose a shallower neodymium driver.",
                }
            )

    # Sort by severity (critical -> warning -> info)
    sev_order = {"critical": 0, "warning": 1, "info": 2}
    issues.sort(key=lambda x: (sev_order.get(x["severity"], 9), x["frequency_hz"]))

    health_score = max(
        10,
        100
        - 22 * sum(1 for i in issues if i["severity"] == "critical")
        - 10 * sum(1 for i in issues if i["severity"] == "warning"),
    )

    return {
        "health_score": health_score,
        "critical_count": sum(1 for i in issues if i["severity"] == "critical"),
        "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        "issues": issues,
    }

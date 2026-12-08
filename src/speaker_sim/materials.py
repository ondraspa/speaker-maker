"""Acoustic cabinet material library, structural wall resonance analysis, and weight calculator."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from speaker_sim.models import SystemDesign


@dataclass(frozen=True)
class MaterialSpec:
    """Mechanical & acoustic properties of a loudspeaker enclosure material."""

    id: str
    name: str
    category: str
    density_kg_m3: float
    youngs_modulus_gpa: float
    poisson_ratio: float
    loss_factor_eta: float  # internal structural damping (higher = less wall ringing)
    printable_3d: bool = False
    notes: str = ""


MATERIAL_LIBRARY: dict[str, MaterialSpec] = {
    "birch_ply": MaterialSpec(
        id="birch_ply",
        name="Baltic Birch Plywood",
        category="Wood",
        density_kg_m3=680.0,
        youngs_modulus_gpa=11.0,
        poisson_ratio=0.30,
        loss_factor_eta=0.015,
        notes="High stiffness-to-weight ratio; classic studio monitor cabinet material.",
    ),
    "mdf": MaterialSpec(
        id="mdf",
        name="MDF (Medium Density Fiberboard)",
        category="Wood",
        density_kg_m3=750.0,
        youngs_modulus_gpa=4.0,
        poisson_ratio=0.25,
        loss_factor_eta=0.026,
        notes="Well-damped and isotropic, lower bending stiffness than birch ply.",
    ),
    "hdf": MaterialSpec(
        id="hdf",
        name="HDF (High Density Fiberboard)",
        category="Wood",
        density_kg_m3=860.0,
        youngs_modulus_gpa=5.4,
        poisson_ratio=0.25,
        loss_factor_eta=0.022,
        notes="Denser and stiffer than MDF with strong damping.",
    ),
    "oak_hardwood": MaterialSpec(
        id="oak_hardwood",
        name="Solid Oak / Hardwood",
        category="Wood",
        density_kg_m3=720.0,
        youngs_modulus_gpa=12.2,
        poisson_ratio=0.31,
        loss_factor_eta=0.012,
        notes="Very stiff, lower internal damping; benefits from internal bracing.",
    ),
    "pla_3d": MaterialSpec(
        id="pla_3d",
        name="3D-Printed PLA (Gyroid/Solid)",
        category="3D Print",
        density_kg_m3=1240.0,
        youngs_modulus_gpa=3.4,
        poisson_ratio=0.35,
        loss_factor_eta=0.032,
        printable_3d=True,
        notes="Ideal for organic Nautilus/serpentine prototypes; use curved shells or sand-fill.",
    ),
    "cf_nylon_3d": MaterialSpec(
        id="cf_nylon_3d",
        name="3D-Printed Carbon-Fiber Nylon (PA12-CF)",
        category="3D Print",
        density_kg_m3=1180.0,
        youngs_modulus_gpa=7.8,
        poisson_ratio=0.34,
        loss_factor_eta=0.038,
        printable_3d=True,
        notes="High stiffness + strong polymer damping for 3D-printed organic sound tunnels.",
    ),
    "sla_standard_resin": MaterialSpec(
        id="sla_standard_resin",
        name="SLA Resin — Standard Photopolymer (8K/Clear/Grey)",
        category="SLA Resin",
        density_kg_m3=1180.0,
        youngs_modulus_gpa=2.8,
        poisson_ratio=0.36,
        loss_factor_eta=0.036,
        printable_3d=True,
        notes="Isotropic, airtight glass-smooth internal sound tunnel finish; glue brass inserts (do not heat-set).",
    ),
    "sla_tough_abs_resin": MaterialSpec(
        id="sla_tough_abs_resin",
        name="SLA Resin — Engineering Tough / ABS-Like (Tough 2000)",
        category="SLA Resin",
        density_kg_m3=1190.0,
        youngs_modulus_gpa=2.3,
        poisson_ratio=0.37,
        loss_factor_eta=0.044,
        printable_3d=True,
        notes="High impact resistance and strong acoustic damping (η=0.044); ideal for clamshell waveguides & monitors.",
    ),
    "sla_rigid_glass_resin": MaterialSpec(
        id="sla_rigid_glass_resin",
        name="SLA Resin — Rigid 4000 Glass-Filled Photopolymer",
        category="SLA Resin",
        density_kg_m3=1360.0,
        youngs_modulus_gpa=4.1,
        poisson_ratio=0.33,
        loss_factor_eta=0.030,
        printable_3d=True,
        notes="Glass-reinforced SLA resin with 1.6x higher bending stiffness, zero warp, and precision driver flanges.",
    ),
    "sla_ceramic_10k_resin": MaterialSpec(
        id="sla_ceramic_10k_resin",
        name="SLA Resin — Ceramic-Filled Rigid 10K (Acoustic Stone)",
        category="SLA Resin",
        density_kg_m3=1670.0,
        youngs_modulus_gpa=10.0,
        poisson_ratio=0.29,
        loss_factor_eta=0.025,
        printable_3d=True,
        notes="Industrial ceramic-filled SLA resin: stone-like 10 GPa stiffness and high mass for ultra-low cabinet resonance.",
    ),
    "sla_carbon_filled_resin": MaterialSpec(
        id="sla_carbon_filled_resin",
        name="SLA Resin — Carbon-Filled High-Modulus Photopolymer",
        category="SLA Resin",
        density_kg_m3=1280.0,
        youngs_modulus_gpa=6.5,
        poisson_ratio=0.32,
        loss_factor_eta=0.034,
        printable_3d=True,
        notes="High stiffness-to-weight carbon-filled SLA resin for organic spirals and constant-directivity waveguides.",
    ),
    "sla_high_damping_resin": MaterialSpec(
        id="sla_high_damping_resin",
        name="SLA Resin — Toughened High-Damping Blend (Acoustic)",
        category="SLA Resin",
        density_kg_m3=1160.0,
        youngs_modulus_gpa=1.8,
        poisson_ratio=0.39,
        loss_factor_eta=0.062,
        printable_3d=True,
        notes="Elastomer-toughened SLA photopolymer with ultra-high damping (η=0.062) to eliminate midband wall ringing.",
    ),
    "mineral_composite": MaterialSpec(
        id="mineral_composite",
        name="Acoustic Mineral / Resin-Sand Composite",
        category="Composite",
        density_kg_m3=2150.0,
        youngs_modulus_gpa=24.0,
        poisson_ratio=0.22,
        loss_factor_eta=0.045,
        notes="Ultra-dead cast composite for organic curved shells with minimal wall ringing.",
    ),
    "cast_aluminum": MaterialSpec(
        id="cast_aluminum",
        name="Cast Aluminum Alloy",
        category="Metal",
        density_kg_m3=2700.0,
        youngs_modulus_gpa=69.0,
        poisson_ratio=0.33,
        loss_factor_eta=0.003,
        notes="Extreme stiffness pushes panel modes high; requires constrained-layer damping.",
    ),
    "carbon_fiber": MaterialSpec(
        id="carbon_fiber",
        name="Carbon Fiber Composite Shell",
        category="Composite",
        density_kg_m3=1550.0,
        youngs_modulus_gpa=70.0,
        poisson_ratio=0.28,
        loss_factor_eta=0.009,
        notes="Ultra-lightweight and ultra-stiff; ideal for curved organic enclosures.",
    ),
}


def get_material(material_id: str) -> MaterialSpec:
    return MATERIAL_LIBRARY.get(material_id, MATERIAL_LIBRARY["birch_ply"])


def list_materials() -> list[dict[str, Any]]:
    return [asdict(m) for m in MATERIAL_LIBRARY.values()]


def _plate_bending_mode_hz(
    a_m: float,
    b_m: float,
    h_m: float,
    mat: MaterialSpec,
    m: int = 1,
    n: int = 1,
    curvature_boost: float = 1.0,
) -> float:
    """Clamped-edge rectangular plate bending resonance frequency f_{m,n} (Hz).

    Uses D = E * h^3 / (12 * (1 - nu^2)) and clamped boundary factor (~1.65x over simply supported).
    Curved/organic shells receive a membrane-stiffness boost factor > 1.0.
    """
    e_pa = mat.youngs_modulus_gpa * 1e9
    d_flex = (e_pa * (h_m**3)) / (12.0 * (1.0 - mat.poisson_ratio**2))
    # Clamped plate factor ~ 1.65 for (1,1) mode
    f_ss = (np.pi / 2.0) * np.sqrt(d_flex / (mat.density_kg_m3 * h_m)) * ((m / max(a_m, 0.03)) ** 2 + (n / max(b_m, 0.03)) ** 2)
    return float(f_ss * 1.55 * curvature_boost)


def analyze_structure_and_weight(
    design: SystemDesign,
    tunnel_surface_area_m2: float | None = None,
    tunnel_volume_l: float | None = None,
) -> dict[str, Any]:
    """Compute complete material weight breakdown and panel/shell structural bending resonances."""
    ch = design.chamber
    mat = get_material(ch.material_id)
    h_m = ch.wall_thickness_mm * 1e-3

    w_m = design.baffle.width_mm * 1e-3
    h_cab_m = design.baffle.height_mm * 1e-3
    d_m = design.baffle.depth_mm * 1e-3

    # Effective shell surface area (m^2)
    box_area_m2 = 2.0 * (w_m * h_cab_m + w_m * d_m + h_cab_m * d_m)
    if ch.enabled and ch.shell_style == "organic_loft" and tunnel_surface_area_m2 is not None:
        # Organic loft wraps closely around the sound tunnel
        shell_area_m2 = max(tunnel_surface_area_m2 * 1.15, box_area_m2 * 0.55)
        tunnel_wall_area_m2 = tunnel_surface_area_m2 * 0.55
    else:
        shell_area_m2 = box_area_m2
        tunnel_wall_area_m2 = (tunnel_surface_area_m2 or 0.0) * 0.85

    shell_mass_kg = shell_area_m2 * h_m * mat.density_kg_m3
    tunnel_mass_kg = tunnel_wall_area_m2 * (h_m * 0.7) * mat.density_kg_m3
    bracing_mass_kg = ch.bracing_count * (w_m * d_m * 0.35) * h_m * mat.density_kg_m3

    # Fibrous stuffing mass
    avg_stuff = 0.5 * (ch.stuffing_throat_kg_m3 + ch.stuffing_mouth_kg_m3)
    vol_m3 = (tunnel_volume_l * 1e-3) if tunnel_volume_l is not None else (w_m * h_cab_m * d_m * 0.7)
    stuffing_mass_kg = avg_stuff * vol_m3

    # Estimated driver magnet/frame mass from outer diameter
    driver_mass_kg = 0.0
    for drv in design.drivers:
        if drv.enabled:
            # Empirical driver weight scaling: ~0.4 kg for 1" tweeter, ~1.8 kg for 6.5", ~5.5 kg for 10"
            d_in = drv.ts.diameter_mm / 25.4
            driver_mass_kg += 0.12 * (d_in ** 1.75)

    total_mass_kg = shell_mass_kg + tunnel_mass_kg + bracing_mass_kg + stuffing_mass_kg + driver_mass_kg

    # Panel / Shell structural bending modes
    # Bracing divides the longest span by (1 + bracing_count/2)
    brace_div = 1.0 + 0.55 * ch.bracing_count
    curvature_boost = 1.75 if ch.shell_style == "organic_loft" else (1.3 if ch.shell_style == "curved_box" else 1.0)

    panels = [
        ("Side Wall", d_m, h_cab_m / brace_div),
        ("Front Baffle", w_m, h_cab_m / max(1.0, brace_div * 0.8)),
        ("Rear Wall", w_m, h_cab_m / brace_div),
        ("Top / Bottom", w_m, d_m),
    ]

    wall_modes: list[dict[str, Any]] = []
    for pname, span_a, span_b in panels:
        f11 = _plate_bending_mode_hz(span_a, span_b, h_m, mat, 1, 1, curvature_boost)
        f12 = _plate_bending_mode_hz(span_a, span_b, h_m, mat, 1, 2, curvature_boost)
        # Mechanical Q of wall resonance ≈ 1 / eta
        q_wall = round(1.0 / max(mat.loss_factor_eta, 0.002), 1)
        wall_modes.append(
            {
                "panel": pname,
                "mode_11_hz": round(f11, 1),
                "mode_12_hz": round(f12, 1),
                "damping_q": q_wall,
                "severity": "critical" if f11 < 450.0 and q_wall > 30.0 else ("warning" if f11 < 750.0 else "ok"),
            }
        )

    return {
        "material": asdict(mat),
        "wall_thickness_mm": ch.wall_thickness_mm,
        "shell_style": ch.shell_style,
        "weight_breakdown_kg": {
            "shell_kg": round(shell_mass_kg, 2),
            "internal_tunnel_kg": round(tunnel_mass_kg, 2),
            "bracing_kg": round(bracing_mass_kg, 2),
            "stuffing_kg": round(stuffing_mass_kg, 2),
            "drivers_kg": round(driver_mass_kg, 2),
            "total_kg": round(total_mass_kg, 2),
        },
        "surface_area_m2": round(shell_area_m2, 3),
        "wall_modes": wall_modes,
        "lowest_wall_mode_hz": round(min(m["mode_11_hz"] for m in wall_modes), 1),
    }

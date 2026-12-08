"""Shared electro-mechano-acoustic lumped parameter calculations for loudspeaker enclosures."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from speaker_sim.constants import AIR_DENSITY, P_REF, SPEED_OF_SOUND
from speaker_sim.models import DriverTS


@dataclass
class DriverAcousticParams:
    """Derived acoustic-domain parameters for a driver."""

    sd: float  # m^2
    vas: float  # m^3
    cas: float  # m^5 / N (acoustic compliance)
    mas: float  # kg / m^4 (acoustic mass)
    ras: float  # N*s / m^5 (acoustic mechanical resistance)
    bl: float  # T*m
    mms: float  # kg
    cms: float  # m / N
    rms: float  # N*s / m
    re: float  # Ohms
    le: float  # Henries
    fs: float  # Hz
    qts: float
    qes: float
    qms: float
    xmax_m: float  # m
    sensitivity_offset_db: float = 0.0


@dataclass
class EnclosureResult:
    """Standardized output from any enclosure topology solver."""

    frequencies_hz: np.ndarray
    # Complex far-field acoustic pressure at 1 m for input_voltage_v (in Pascals, 2pi half-space reference)
    pressure_pa: np.ndarray
    # Complex electrical impedance at driver terminals (Ohms)
    impedance_ohm: np.ndarray
    # One-way peak cone excursion at input_power_w (mm)
    excursion_mm: np.ndarray
    # Peak port / vent / mouth air velocity at input_power_w (m/s), zeros if sealed
    port_velocity_ms: np.ndarray
    # Optional PR excursion (mm) for passive radiator
    pr_excursion_mm: np.ndarray | None = None
    # Topology-specific diagnostic metrics (Qtc, Fc, Fb, port_length_mm, etc.)
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def spl_db(self) -> np.ndarray:
        return 20.0 * np.log10(np.maximum(np.abs(self.pressure_pa), 1e-12) / P_REF)

    @property
    def phase_deg(self) -> np.ndarray:
        return np.rad2deg(np.angle(self.pressure_pa))


def derive_acoustic_params(ts: DriverTS) -> DriverAcousticParams:
    """Convert Thiele-Small specs into self-consistent SI acoustic-domain parameters."""
    sd = ts.sd_cm2 * 1e-4  # m^2
    vas = ts.vas_l * 1e-3  # m^3
    ws = 2.0 * np.pi * ts.fs_hz

    # Acoustic compliance Cas = Vas / (rho0 * c^2)
    cas = vas / (AIR_DENSITY * SPEED_OF_SOUND**2)
    cms = cas / (sd**2)
    mas = 1.0 / (ws**2 * cas)
    mms = mas * (sd**2)

    # Mechanical resistance from Qms
    ras = (ws * mas) / ts.qms
    rms = ras * (sd**2)

    # Force factor Bl from Qes and Re: Qes = ws * Mms * Re / Bl^2
    bl_derived = float(np.sqrt(ws * mms * ts.re_ohm / ts.qes))
    bl = ts.bl_tm if ts.bl_tm is not None else bl_derived

    # Reference 2pi half-space sensitivity @ 2.83 V / 1 m from T/S:
    # p_ref(2pi) = rho0 * Bl * Sd * V / (2*pi * 1m * Re * Mms)
    p_ts_2pi = (AIR_DENSITY * bl * sd * 2.83) / (2.0 * np.pi * ts.re_ohm * mms)
    spl_ts_2pi = 20.0 * np.log10(max(p_ts_2pi, 1e-12) / P_REF)
    sens_offset = (ts.sensitivity_db - spl_ts_2pi) if ts.sensitivity_db is not None else 0.0

    return DriverAcousticParams(
        sd=sd,
        vas=vas,
        cas=cas,
        mas=mas,
        ras=ras,
        bl=bl,
        mms=mms,
        cms=cms,
        rms=rms,
        re=ts.re_ohm,
        le=ts.le_mh * 1e-3,
        fs=ts.fs_hz,
        qts=ts.qts,
        qes=ts.qes,
        qms=ts.qms,
        xmax_m=ts.xmax_mm * 1e-3,
        sensitivity_offset_db=sens_offset,
    )


def voice_coil_impedance(omega: np.ndarray, p: DriverAcousticParams) -> np.ndarray:
    """Complex voice coil electrical impedance Z_vc(j*w) = Re + j*w*Le."""
    return p.re + 1j * omega * p.le


def driver_mechanical_acoustic_impedance(omega: np.ndarray, p: DriverAcousticParams) -> np.ndarray:
    """Driver's own mechanical impedance transformed to acoustic domain: Z_ad = Ras + j*w*Mas + 1/(j*w*Cas)."""
    return p.ras + 1j * omega * p.mas + 1.0 / (1j * omega * p.cas)


def solve_driver_with_acoustic_load(
    freqs: np.ndarray,
    p: DriverAcousticParams,
    z_ab: np.ndarray,
    input_voltage_v: float,
    input_power_w: float,
    radiating_volume_velocity_ratio: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Solve coupled electro-acoustic circuit for a driver loaded by enclosure impedance Z_ab(w).

    Circuit in acoustic domain:
      Drive pressure: P_drive = (Bl / (Sd * Z_vc)) * V_in
      Total acoustic impedance: Z_at = Z_ad + Z_ab + (Bl^2 / (Sd^2 * Z_vc))
      Cone volume velocity: U_d = P_drive / Z_at
      Electrical impedance: Z_e = Z_vc + (Bl^2 / Sd^2) / (Z_ad + Z_ab)

    Args:
        radiating_volume_velocity_ratio: U_net / U_d ratio (1.0 for sealed/IB,
            or complex sum ratio for vented/PR/bandpass/TL).

    Returns:
        (pressure_pa_2pi, z_elec_ohm, u_driver_at_v_in, excursion_mm_at_power)
    """
    omega = 2.0 * np.pi * freqs
    z_vc = voice_coil_impedance(omega, p)
    z_ad = driver_mechanical_acoustic_impedance(omega, p)
    z_mech_total = z_ad + z_ab

    # Reflected electrical damping in acoustic domain
    em_factor = (p.bl / p.sd) ** 2
    z_at = z_mech_total + em_factor / z_vc

    # Volume velocity at input_voltage_v (RMS)
    p_drive = (p.bl / (p.sd * z_vc)) * input_voltage_v
    u_d = p_drive / z_at

    # Electrical impedance at driver terminals
    z_elec = z_vc + em_factor / z_mech_total

    # Net radiating volume velocity
    u_net = u_d if radiating_volume_velocity_ratio is None else u_d * radiating_volume_velocity_ratio

    # Far-field on-axis complex pressure at r = 1 m into 2pi half-space:
    # p(r=1m) = j * w * rho0 * U_net / (2 * pi * r)
    pressure_2pi = (1j * omega * AIR_DENSITY * u_net) / (2.0 * np.pi)
    if abs(p.sensitivity_offset_db) > 1e-6:
        pressure_2pi = pressure_2pi * (10.0 ** (p.sensitivity_offset_db / 20.0))

    # Peak cone excursion at input_power_w (referenced to nominal Re: V_rms = sqrt(P * Re))
    v_power_rms = float(np.sqrt(input_power_w * p.re))
    u_d_power_peak = np.abs(u_d) * (v_power_rms / input_voltage_v) * np.sqrt(2.0)
    excursion_mm = (u_d_power_peak / (omega * p.sd)) * 1e3

    return pressure_2pi, z_elec, u_d, excursion_mm


def solve_infinite_baffle(
    freqs: np.ndarray,
    ts: DriverTS,
    input_voltage_v: float = 2.83,
    input_power_w: float = 50.0,
) -> EnclosureResult:
    """Solve free-air / infinite baffle loading (Z_ab = 0)."""
    p = derive_acoustic_params(ts)
    z_ab = np.zeros_like(freqs, dtype=complex)
    pressure, z_elec, _, exc_mm = solve_driver_with_acoustic_load(
        freqs, p, z_ab, input_voltage_v, input_power_w
    )
    return EnclosureResult(
        frequencies_hz=freqs,
        pressure_pa=pressure,
        impedance_ohm=z_elec,
        excursion_mm=exc_mm,
        port_velocity_ms=np.zeros_like(freqs),
        metrics={"topology": "infinite_baffle", "fs_hz": p.fs, "qts": p.qts},
    )

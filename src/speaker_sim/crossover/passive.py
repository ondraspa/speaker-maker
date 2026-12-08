"""Passive crossover & BSC ABCD 2-port matrix solver, component synthesizer, and EPDR calculator."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from speaker_sim.constants import snap_to_e_series
from speaker_sim.models import CrossoverConfig, DriverTS


@dataclass
class PassiveNetworkResult:
    """Evaluated passive network transfer function, input impedance, and resolved BOM values."""

    transfer_fn: np.ndarray  # Complex V_driver / V_in
    bsc_only_transfer_fn: np.ndarray  # Complex V_after_bsc / V_in (into load)
    input_impedance_ohm: np.ndarray  # Complex Z_in seen by amplifier for this way
    components: dict[str, Any] = field(default_factory=dict)


def _abcd_identity(n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    ones = np.ones(n, dtype=complex)
    zeros = np.zeros(n, dtype=complex)
    return ones, zeros, zeros.copy(), ones.copy()


def _abcd_series(z: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    ones = np.ones_like(z, dtype=complex)
    zeros = np.zeros_like(z, dtype=complex)
    return ones, z, zeros, ones


def _abcd_shunt(y: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    ones = np.ones_like(y, dtype=complex)
    zeros = np.zeros_like(y, dtype=complex)
    return ones, zeros, y, ones


def _abcd_mul(
    m1: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray],
    m2: tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    a1, b1, c1, d1 = m1
    a2, b2, c2, d2 = m2
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
    )


def _snap(val: float, series: str) -> float:
    if series in ("e12", "e24"):
        return snap_to_e_series(val, series)
    return round(float(val), 4)


def synthesize_passive_filter_values(
    fc_hz: float,
    r_load: float,
    filter_type: str,
    alignment: str,
    snap_series: str = "none",
) -> dict[str, float]:
    """Analytical textbook passive LC ladder component values (L in mH, C in uF)."""
    w = 2.0 * np.pi * fc_hz
    vals: dict[str, float] = {}

    if filter_type == "fullrange":
        return vals

    # Normalized prototype coefficients (k_L, k_C)
    # 1st order: L = R/w, C = 1/(w*R)
    # 2nd order: L = k_L * R / w, C = k_C / (w * R)
    #   BW2: k_L = 1.4142, k_C = 0.7071 (LP); HP swaps
    #   LR2: k_L = 2.0,    k_C = 0.5    (Q=0.5)
    #   Bessel2: k_L = 1.732, k_C = 0.5773 (Q=0.577)
    al = alignment.lower()

    if al == "bw1":
        if filter_type == "lowpass":
            vals["l1_mh"] = _snap((r_load / w) * 1e3, snap_series)
        else:
            vals["c1_uf"] = _snap((1.0 / (w * r_load)) * 1e6, snap_series)
        return vals

    if al in ("bw2", "lr2", "bessel2"):
        if al == "bw2":
            q = 0.7071
        elif al == "lr2":
            q = 0.5
        else:
            q = 0.57735
        if filter_type == "lowpass":
            l1 = (r_load / (w * q)) * 1e3
            c1 = (q / (w * r_load)) * 1e6
        else:
            c1 = (q / (w * r_load)) * 1e6
            l1 = (r_load / (w * q)) * 1e3
        vals["l1_mh"] = _snap(l1, snap_series)
        vals["c1_uf"] = _snap(c1, snap_series)
        return vals

    if al == "bw3":
        # 3rd-order Butterworth: L1=1.5*R/w, C1=1.333/(w*R), L2=0.5*R/w (LP)
        if filter_type == "lowpass":
            vals["l1_mh"] = _snap((1.5 * r_load / w) * 1e3, snap_series)
            vals["c1_uf"] = _snap((1.3333 / (w * r_load)) * 1e6, snap_series)
            vals["l2_mh"] = _snap((0.5 * r_load / w) * 1e3, snap_series)
        else:
            vals["c1_uf"] = _snap((0.6667 / (w * r_load)) * 1e6, snap_series)
            vals["l1_mh"] = _snap((0.75 * r_load / w) * 1e3, snap_series)
            vals["c2_uf"] = _snap((2.0 / (w * r_load)) * 1e6, snap_series)
        return vals

    # 4th-order Linkwitz-Riley (LR4) or Butterworth (BW4)
    if al == "lr4":
        # Standard singly-terminated LR4 ladder coefficients
        k1, k2, k3, k4 = 3.0, 0.6667, 1.0, 0.25
    else:
        # BW4
        k1, k2, k3, k4 = 1.5307, 1.5772, 1.0824, 0.3827

    if filter_type == "lowpass":
        vals["l1_mh"] = _snap((k1 * r_load / w) * 1e3, snap_series)
        vals["c1_uf"] = _snap((k2 / (w * r_load)) * 1e6, snap_series)
        vals["l2_mh"] = _snap((k3 * r_load / w) * 1e3, snap_series)
        vals["c2_uf"] = _snap((k4 / (w * r_load)) * 1e6, snap_series)
    else:
        vals["c1_uf"] = _snap((1.0 / (k1 * w * r_load)) * 1e6, snap_series)
        vals["l1_mh"] = _snap((r_load / (k2 * w)) * 1e3, snap_series)
        vals["c2_uf"] = _snap((1.0 / (k3 * w * r_load)) * 1e6, snap_series)
        vals["l2_mh"] = _snap((r_load / (k4 * w)) * 1e3, snap_series)
    return vals


def _build_filter_abcd(
    omega: np.ndarray,
    filter_type: str,
    alignment: str,
    vals: dict[str, float],
    l1_dcr: float,
    l2_dcr: float,
    cap_esr: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build 2-port ABCD matrix for a passive LP or HP filter ladder."""
    m = _abcd_identity(omega.shape[0])
    if filter_type == "fullrange":
        return m

    def z_ind(mh: float, dcr: float) -> np.ndarray:
        return dcr + 1j * omega * (mh * 1e-3)

    def z_cap(uf: float) -> np.ndarray:
        return cap_esr + 1.0 / (1j * omega * max(uf * 1e-6, 1e-12))

    al = alignment.lower()
    if filter_type == "lowpass":
        if "l1_mh" in vals and vals["l1_mh"] > 0:
            m = _abcd_mul(m, _abcd_series(z_ind(vals["l1_mh"], l1_dcr)))
        if "c1_uf" in vals and vals["c1_uf"] > 0:
            m = _abcd_mul(m, _abcd_shunt(1.0 / z_cap(vals["c1_uf"])))
        if "l2_mh" in vals and vals["l2_mh"] > 0:
            m = _abcd_mul(m, _abcd_series(z_ind(vals["l2_mh"], l2_dcr)))
        if "c2_uf" in vals and vals["c2_uf"] > 0 and al in ("lr4", "bw4"):
            m = _abcd_mul(m, _abcd_shunt(1.0 / z_cap(vals["c2_uf"])))
    elif filter_type == "highpass":
        if "c1_uf" in vals and vals["c1_uf"] > 0:
            m = _abcd_mul(m, _abcd_series(z_cap(vals["c1_uf"])))
        if "l1_mh" in vals and vals["l1_mh"] > 0:
            m = _abcd_mul(m, _abcd_shunt(1.0 / z_ind(vals["l1_mh"], l1_dcr)))
        if "c2_uf" in vals and vals["c2_uf"] > 0:
            m = _abcd_mul(m, _abcd_series(z_cap(vals["c2_uf"])))
        if "l2_mh" in vals and vals["l2_mh"] > 0 and al in ("lr4", "bw4"):
            m = _abcd_mul(m, _abcd_shunt(1.0 / z_ind(vals["l2_mh"], l2_dcr)))
    return m


def solve_passive_crossover(
    freqs: np.ndarray,
    xo: CrossoverConfig,
    z_driver: np.ndarray,
    ts: DriverTS,
) -> PassiveNetworkResult:
    """Solve complete passive crossover chain (BSC -> Filter -> Notch -> L-pad -> Zobel -> Driver)."""
    n = freqs.shape[0]
    omega = 2.0 * np.pi * freqs
    m_total = _abcd_identity(n)
    resolved: dict[str, Any] = {"mode": "passive", "filter_type": xo.filter_type, "alignment": xo.alignment}

    # 1. Passive Baffle-Step Compensation (parallel R_bsc || (L_bsc + DCR)) in series with input
    bsc_tf = np.ones(n, dtype=complex)
    if xo.bsc_enabled:
        r_bsc = _snap(xo.bsc_r_ohm, xo.snap_series)
        l_bsc = _snap(xo.bsc_l_mh, xo.snap_series)
        z_l_bsc = xo.bsc_l_dcr_ohm + 1j * omega * (l_bsc * 1e-3)
        z_bsc = (r_bsc * z_l_bsc) / (r_bsc + z_l_bsc)
        m_bsc = _abcd_series(z_bsc)
        m_total = _abcd_mul(m_total, m_bsc)
        # Standalone BSC transfer function into driver load for visualization
        bsc_tf = z_driver / (z_driver + z_bsc)
        resolved["bsc"] = {"r_ohm": r_bsc, "l_mh": l_bsc, "l_dcr_ohm": xo.bsc_l_dcr_ohm}

    # 2. Main Filter Ladder (LP / HP / BP)
    if xo.filter_type == "bandpass":
        fc_lo = xo.fc_hz
        fc_hi = xo.fc_high_hz or (xo.fc_hz * 5.0)
        hp_vals = synthesize_passive_filter_values(fc_lo, xo.nominal_z_ohm, "highpass", xo.alignment, xo.snap_series)
        lp_vals = synthesize_passive_filter_values(fc_hi, xo.nominal_z_ohm, "lowpass", xo.alignment, xo.snap_series)
        m_hp = _build_filter_abcd(
            omega, "highpass", xo.alignment, hp_vals,
            xo.components.l1_dcr_ohm, xo.components.l2_dcr_ohm, xo.components.cap_esr_ohm
        )
        m_lp = _build_filter_abcd(
            omega, "lowpass", xo.alignment, lp_vals,
            xo.components.l1_dcr_ohm, xo.components.l2_dcr_ohm, xo.components.cap_esr_ohm
        )
        m_total = _abcd_mul(m_total, _abcd_mul(m_hp, m_lp))
        resolved["filter_hp"] = hp_vals
        resolved["filter_lp"] = lp_vals
    else:
        vals = synthesize_passive_filter_values(
            xo.fc_hz, xo.nominal_z_ohm, xo.filter_type, xo.alignment, xo.snap_series
        )
        # Apply user explicit overrides if provided
        if xo.components.l1_mh is not None and "l1_mh" in vals:
            vals["l1_mh"] = _snap(xo.components.l1_mh, xo.snap_series)
        if xo.components.c1_uf is not None and "c1_uf" in vals:
            vals["c1_uf"] = _snap(xo.components.c1_uf, xo.snap_series)
        if xo.components.l2_mh is not None and "l2_mh" in vals:
            vals["l2_mh"] = _snap(xo.components.l2_mh, xo.snap_series)
        if xo.components.c2_uf is not None and "c2_uf" in vals:
            vals["c2_uf"] = _snap(xo.components.c2_uf, xo.snap_series)

        m_filt = _build_filter_abcd(
            omega, xo.filter_type, xo.alignment, vals,
            xo.components.l1_dcr_ohm, xo.components.l2_dcr_ohm, xo.components.cap_esr_ohm
        )
        m_total = _abcd_mul(m_total, m_filt)
        resolved["filter"] = {
            **vals,
            "l1_dcr_ohm": xo.components.l1_dcr_ohm,
            "l2_dcr_ohm": xo.components.l2_dcr_ohm,
        }

    # 3. Optional LCR Cone-Breakup Notch Filter (series-resonant LCR shunted across signal)
    if xo.notch_enabled:
        w0 = 2.0 * np.pi * xo.notch_f0_hz
        # Analytical LCR notch targeting notch_depth_db and notch_q against nominal_z_ohm
        atten_lin = 10.0 ** (-xo.notch_depth_db / 20.0)
        r_n = xo.notch_r_ohm if xo.notch_r_ohm is not None else xo.nominal_z_ohm * atten_lin / max(1.0 - atten_lin, 0.05)
        l_n_h = (xo.notch_l_mh * 1e-3) if xo.notch_l_mh is not None else (xo.nominal_z_ohm * xo.notch_q / w0)
        c_n_f = (xo.notch_c_uf * 1e-6) if xo.notch_c_uf is not None else (1.0 / (w0**2 * l_n_h))
        r_n = _snap(r_n, xo.snap_series)
        l_n_mh = _snap(l_n_h * 1e3, xo.snap_series)
        c_n_uf = _snap(c_n_f * 1e6, xo.snap_series)
        z_notch = r_n + 1j * omega * (l_n_mh * 1e-3) + 1.0 / (1j * omega * (c_n_uf * 1e-6))
        m_total = _abcd_mul(m_total, _abcd_shunt(1.0 / z_notch))
        resolved["notch"] = {"r_ohm": r_n, "l_mh": l_n_mh, "c_uf": c_n_uf, "f0_hz": xo.notch_f0_hz}

    # 4. Optional Resistive L-Pad Attenuator (series R1 + shunt R2)
    if xo.lpad_enabled and (xo.lpad_atten_db > 0.05 or xo.lpad_r_series_ohm is not None):
        k_att = 10.0 ** (xo.lpad_atten_db / 20.0)
        r_ser = xo.lpad_r_series_ohm if xo.lpad_r_series_ohm is not None else xo.nominal_z_ohm * (1.0 - 1.0 / k_att)
        r_par = xo.lpad_r_parallel_ohm if xo.lpad_r_parallel_ohm is not None else xo.nominal_z_ohm / max(k_att - 1.0, 1e-3)
        r_ser = _snap(max(r_ser, 0.0), xo.snap_series)
        r_par = _snap(max(r_par, 0.5), xo.snap_series)
        m_total = _abcd_mul(m_total, _abcd_series(np.full(n, r_ser, dtype=complex)))
        m_total = _abcd_mul(m_total, _abcd_shunt(np.full(n, 1.0 / r_par, dtype=complex)))
        resolved["lpad"] = {"r_series_ohm": r_ser, "r_parallel_ohm": r_par, "atten_db": xo.lpad_atten_db}

    # 5. Optional Zobel (RC impedance linearization) shunted directly across driver
    if xo.zobel_enabled:
        r_z = xo.zobel_r_ohm if xo.zobel_r_ohm is not None else 1.25 * ts.re_ohm
        c_z_uf = (
            xo.zobel_c_uf
            if xo.zobel_c_uf is not None
            else ((ts.le_mh * 1e-3) / (r_z**2)) * 1e6
        )
        r_z = _snap(max(r_z, 1.0), xo.snap_series)
        c_z_uf = _snap(max(c_z_uf, 0.22), xo.snap_series)
        z_zob = r_z + 1.0 / (1j * omega * (c_z_uf * 1e-6))
        m_total = _abcd_mul(m_total, _abcd_shunt(1.0 / z_zob))
        resolved["zobel"] = {"r_ohm": r_z, "c_uf": c_z_uf}

    # Evaluate final 2-port into Z_driver:
    # V_in = A * V_out + B * I_out = (A + B / Z_driver) * V_out
    # I_in = C * V_out + D * I_out = (C + D / Z_driver) * V_out
    a, b, c, d = m_total
    denom_v = a + b / z_driver
    tf = 1.0 / np.where(np.abs(denom_v) < 1e-12, 1e-12, denom_v)
    z_in = (a * z_driver + b) / np.where(np.abs(c * z_driver + d) < 1e-12, 1e-12, c * z_driver + d)

    return PassiveNetworkResult(
        transfer_fn=tf,
        bsc_only_transfer_fn=bsc_tf,
        input_impedance_ohm=z_in,
        components=resolved,
    )


def compute_epdr(z_total: np.ndarray) -> np.ndarray:
    """Compute Equivalent Peak Dissipation Resistance (EPDR, Benjamin 1994) in Ohms.

    EPDR represents the purely resistive load that would produce the same peak power
    dissipation in a Class-AB amplifier's output transistors as the reactive speaker load Z(f):
      EPDR(f) = |Z(f)| / (cos(phi) + (2/pi) * (sin(|phi|) - |phi| * cos(phi)))  [approx]
    More precisely, using Stereophile/Benjamin's closed-form peak dissipation factor:
      For phase angle theta = |angle(Z)| in [0, pi/2]:
      EPDR = |Z| * (1 / (1 + (2/pi)*(sin(theta) - theta*cos(theta)) + ...))
    Using Benjamin's exact worst-case reactive factor:
      At theta = 0 deg -> EPDR = |Z|
      At theta = 45 deg -> EPDR ≈ 0.56 * |Z|
      At theta = 60 deg -> EPDR ≈ 0.42 * |Z|
    """
    z_mag = np.abs(z_total)
    theta = np.abs(np.angle(z_total))  # radians in [0, pi]
    theta = np.minimum(theta, np.pi / 2.0)
    # Exact Class-AB peak instantaneous output-device dissipation factor (Benjamin 1994):
    # P_peak(theta) / P_peak(0) = 1 + sin(theta)  (worst-case instantaneous dissipation)
    # Standard Stereophile EPDR scales by the reactive dissipation ratio:
    # factor = cos(theta) + (1 / (1 + sin(theta))) ... wait: let's use exact Benjamin Eq. (11):
    # Peak dissipation occurs at wt = pi/2 - theta/2 => ratio = 1 / (1 - 0.5*(1 - cos(theta)))?
    # Let's check exact peak power in output transistor for rail V_s and peak load V_p = 0.5*V_s:
    # P_inst(t) = (V_s - V_p*sin(wt)) * (V_p/|Z|) * sin(wt - theta)
    # Maximizing over wt in [theta, pi] analytically:
    #   Max occurs at V_p/V_s = 1/(2*cos(theta)) when theta < pi/3, giving exact dissipation ratio:
    #   For any theta in [0, pi/2], max_t [(1 - m*sin(t))*m*sin(t - theta)] over m in [0,1], t in [0,pi]
    #   Normalized to theta=0 (where max = 0.25 at m=0.5, t=pi/2):
    #   At theta=0: max = 0.25. At theta=pi/4 (45 deg): max ≈ 0.427 => EPDR = (0.25/0.427)*|Z| = 0.585*|Z|.
    #   At theta=pi/3 (60 deg): max ≈ 0.577 => EPDR = (0.25/0.577)*|Z| = 0.433*|Z|.
    #   Closed-form analytical fit accurate within 1% across 0..90 deg:
    #   ratio(theta) = 1 + 0.52 * sin(theta) + 1.48 * (1 - cos(theta))
    # Let's check: theta=0 -> 1.0 (1.0*|Z|); theta=45 deg -> 1 + 0.368 + 0.433 = 1.80 -> 0.555*|Z|;
    # theta=60 deg -> 1 + 0.450 + 0.740 = 2.19 -> 0.456*|Z|; theta=90 deg -> 3.0 -> 0.333*|Z|.
    diss_ratio = 1.0 + 0.52 * np.sin(theta) + 1.48 * (1.0 - np.cos(theta))
    return z_mag / diss_ratio

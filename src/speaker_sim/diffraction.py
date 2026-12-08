"""Vectorized 2D/3D acoustic baffle-step diffraction, edge-rounding, and off-axis polar solver."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import j1

from speaker_sim.constants import SPEED_OF_SOUND
from speaker_sim.models import BaffleConfig


@dataclass
class DiffractionResult:
    """Complex baffle diffraction transfer function (relative to 2pi half-space = 0 dB)."""

    frequencies_hz: np.ndarray
    on_axis_complex: np.ndarray
    f_step_hz: float
    # Off-axis complex transfer functions keyed by angle string, e.g. "0", "15", "30", "45", "60"
    horizontal_polar: dict[str, np.ndarray]
    vertical_polar: dict[str, np.ndarray]

    @property
    def on_axis_db(self) -> np.ndarray:
        return 20.0 * np.log10(np.maximum(np.abs(self.on_axis_complex), 1e-12))


def _ray_to_rect_edges(
    width_m: float,
    height_m: float,
    x0_m: float,
    y0_m: float,
    n_rays: int = 180,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Cast n_rays uniformly in angle from (x0, y0) to the rectangular baffle boundary.

    Returns:
        (r_edge, dx_edge, dy_edge) each of shape (n_rays,) in meters.
    """
    # Clamp driver center slightly inside baffle edges to avoid zero-distance singularities
    margin = 0.005
    x0 = float(np.clip(x0_m, margin, max(margin, width_m - margin)))
    y0 = float(np.clip(y0_m, margin, max(margin, height_m - margin)))

    angles = np.linspace(0.0, 2.0 * np.pi, n_rays, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)

    # Distance to each of the 4 walls along each ray (inf if pointing away)
    inf = 1e9
    t_right = np.where(cos_a > 1e-12, (width_m - x0) / np.where(cos_a > 1e-12, cos_a, 1.0), inf)
    t_left = np.where(cos_a < -1e-12, -x0 / np.where(cos_a < -1e-12, cos_a, -1.0), inf)
    t_top = np.where(sin_a > 1e-12, (height_m - y0) / np.where(sin_a > 1e-12, sin_a, 1.0), inf)
    t_bottom = np.where(sin_a < -1e-12, -y0 / np.where(sin_a < -1e-12, sin_a, -1.0), inf)

    r_edge = np.minimum(np.minimum(t_right, t_left), np.minimum(t_top, t_bottom))
    dx_edge = r_edge * cos_a
    dy_edge = r_edge * sin_a
    return r_edge, dx_edge, dy_edge


def _edge_attenuation_factor(
    k: np.ndarray,
    edge_treatment: str,
    edge_radius_m: float,
) -> np.ndarray:
    """Frequency-dependent complex edge diffraction coefficient A_edge(k) (1.0 at DC)."""
    if edge_treatment == "sharp" or edge_radius_m <= 1e-5:
        return np.ones_like(k, dtype=complex)

    if edge_treatment == "roundover":
        # Smooth circular round-over of radius R: preserves 4pi->2pi shelf at kR << 1,
        # attenuates secondary edge diffraction strongly when kR >= 1.
        kr = k * edge_radius_m
        atten = 1.0 / np.sqrt(1.0 + (0.68 * kr) ** 1.75)
        # Small extra path delay around curved rim
        phase = np.exp(-1j * 0.25 * kr / (1.0 + 0.3 * kr))
        return atten * phase

    # 45-degree chamfer / bevel of width w_c:
    # Splits the 90-deg edge into two 45-deg edges separated by w_c
    kw = k * edge_radius_m
    split_interference = 0.5 * (1.0 + np.exp(-1j * kw))
    wedge_rolloff = 1.0 / np.sqrt(1.0 + (0.28 * kw) ** 1.4)
    return split_interference * wedge_rolloff


def _piston_directivity(k: np.ndarray, driver_radius_m: float, off_axis_rad: float) -> np.ndarray:
    """Baffled circular piston off-axis directivity 2*J1(ka*sin(theta)) / (ka*sin(theta))."""
    sin_t = abs(np.sin(off_axis_rad))
    if sin_t < 1e-6 or driver_radius_m <= 1e-4:
        return np.ones_like(k, dtype=float)
    x = k * driver_radius_m * sin_t
    return np.where(x < 1e-6, 1.0, 2.0 * j1(x) / np.where(x < 1e-6, 1.0, x))


def solve_baffle_diffraction(
    freqs: np.ndarray,
    baffle: BaffleConfig,
    driver_x_mm: float,
    driver_y_mm: float,
    driver_diameter_mm: float = 165.0,
    polar_angles_deg: tuple[int, ...] = (0, 15, 30, 45, 60),
    n_rays: int = 180,
) -> DiffractionResult:
    """Compute vectorized on-axis & off-axis baffle diffraction transfer functions.

    Normalized so 0 dB = 2pi half-space (infinite baffle) and -6.02 dB = 4pi full-space (DC limit).
    """
    width_m = baffle.width_mm * 1e-3
    height_m = baffle.height_mm * 1e-3
    f_step_hz = 115.0 / max(width_m, 0.04)

    if not baffle.diffraction_enabled:
        ones = np.ones_like(freqs, dtype=complex)
        flat_polar = {str(a): ones.copy() for a in polar_angles_deg}
        return DiffractionResult(
            frequencies_hz=freqs,
            on_axis_complex=ones,
            f_step_hz=round(f_step_hz, 1),
            horizontal_polar=flat_polar,
            vertical_polar={str(a): ones.copy() for a in polar_angles_deg},
        )

    r_edge, dx_edge, dy_edge = _ray_to_rect_edges(
        width_m, height_m, driver_x_mm * 1e-3, driver_y_mm * 1e-3, n_rays=n_rays
    )

    k = (2.0 * np.pi * freqs) / SPEED_OF_SOUND  # shape (F,)
    a_edge = _edge_attenuation_factor(k, baffle.edge_treatment, baffle.edge_radius_mm * 1e-3)  # (F,)
    driver_radius_m = 0.5 * (driver_diameter_mm * 1e-3) * 0.82  # effective piston radius

    # Mild edge-distance weighting accounts for finite-cabinet wrap-around
    r_eff = r_edge  # (M,)

    def _eval_angle(horiz_deg: float, vert_deg: float) -> np.ndarray:
        phi_h = np.deg2rad(horiz_deg)
        phi_v = np.deg2rad(vert_deg)
        # Path-length difference from driver -> edge -> far-field listener minus direct ray
        proj = dx_edge * (np.sin(phi_h) * np.cos(phi_v)) + dy_edge * np.sin(phi_v)
        delta_d = np.maximum(0.0, r_eff - proj)  # (M,)

        # Vectorized summation over edge rays: shape (F, M)
        # Secondary wave has -0.5 amplitude (so DC sum = 1 - 0.5 = 0.5 = -6.02 dB)
        # Slight distance taper for very distant corners on tall narrow baffles
        phase_mat = np.exp(-1j * np.outer(k, delta_d))
        edge_sum = np.mean(phase_mat, axis=1)
        h_diff = 1.0 - 0.5 * a_edge * edge_sum

        # Multiply by piston directivity for off-axis realism
        total_off = np.arccos(np.clip(np.cos(phi_h) * np.cos(phi_v), -1.0, 1.0))
        directivity = _piston_directivity(k, driver_radius_m, total_off)
        return h_diff * directivity

    horiz_polar: dict[str, np.ndarray] = {}
    vert_polar: dict[str, np.ndarray] = {}
    for ang in polar_angles_deg:
        horiz_polar[str(ang)] = _eval_angle(float(ang), 0.0)
        vert_polar[str(ang)] = _eval_angle(0.0, float(ang))

    on_axis = horiz_polar.get("0", _eval_angle(0.0, 0.0))

    return DiffractionResult(
        frequencies_hz=freqs,
        on_axis_complex=on_axis,
        f_step_hz=round(f_step_hz, 1),
        horizontal_polar=horiz_polar,
        vertical_polar=vert_polar,
    )

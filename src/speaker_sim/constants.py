"""Physical acoustic constants and standard electronic component series."""

from __future__ import annotations

import numpy as np

# Acoustic constants at 20 °C, 1 atm
SPEED_OF_SOUND: float = 343.2  # m/s
AIR_DENSITY: float = 1.204  # kg/m^3
P_REF: float = 20e-6  # Pa (0 dB SPL reference)
Z0_AIR: float = AIR_DENSITY * SPEED_OF_SOUND  # ~413.2 Pa*s/m

# Port chuffing warning threshold (m/s, ~5% Mach)
PORT_VELOCITY_WARNING_MS: float = 17.0
PORT_VELOCITY_CRITICAL_MS: float = 25.0

# Master log-frequency grid defaults
F_MIN_HZ: float = 10.0
F_MAX_HZ: float = 20000.0
DEFAULT_PPO: int = 48  # points per octave (~528 points from 10 Hz to 20 kHz)

# Standard E12 and E24 component value mantissas
E12_SERIES: tuple[float, ...] = (
    1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2,
)

E24_SERIES: tuple[float, ...] = (
    1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
    3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1,
)


def make_frequency_grid(
    f_min: float = F_MIN_HZ,
    f_max: float = F_MAX_HZ,
    ppo: int = DEFAULT_PPO,
) -> np.ndarray:
    """Create a logarithmically spaced frequency grid in Hz."""
    n_octaves = np.log2(f_max / f_min)
    n_points = max(64, int(round(n_octaves * ppo)) + 1)
    return np.geomspace(f_min, f_max, n_points)


def snap_to_e_series(value: float, series: str = "e24") -> float:
    """Snap a positive component value to the nearest E12 or E24 standard value."""
    if value <= 0.0:
        return value
    table = E12_SERIES if series.lower() == "e12" else E24_SERIES
    decade = 10.0 ** np.floor(np.log10(value))
    mantissa = value / decade
    # Include 10.0 (next decade's 1.0) so values near 9.6 snap cleanly upward
    candidates = np.array((*table, 10.0), dtype=float)
    idx = int(np.argmin(np.abs(candidates - mantissa)))
    return float(round(candidates[idx] * decade, 6))

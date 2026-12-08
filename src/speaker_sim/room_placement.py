"""Room Placement, Boundary Loading, SBIR (Speaker Boundary Interference Response) & Cabin Gain Physics."""

from __future__ import annotations

from typing import Any

import numpy as np

from speaker_sim.constants import SPEED_OF_SOUND
from speaker_sim.models import RoomPlacementConfig

PLACEMENT_PRESETS: dict[str, dict[str, Any]] = {
    "anechoic_free_field": {
        "label": "Anechoic / Free-Field (4π)",
        "description": "Zero room reflections; pure anechoic reference.",
        "distance_front_wall_m": 3.0,
        "distance_side_wall_m": 3.0,
        "height_above_floor_m": 1.5,
        "listening_distance_m": 1.0,
        "wall_absorption": 0.95,
    },
    "bookshelf_stands": {
        "label": "Free-Standing on Stands (Living Room)",
        "description": "Balanced stereo placement pulled away from front & side walls.",
        "distance_front_wall_m": 0.65,
        "distance_side_wall_m": 0.95,
        "height_above_floor_m": 0.95,
        "listening_distance_m": 2.4,
        "wall_absorption": 0.20,
    },
    "near_wall_desk": {
        "label": "Desktop / Near-Wall Studio Monitor",
        "description": "Close to rear wall & desk surface — strong desk bounce (~200–350 Hz) + boundary lift.",
        "distance_front_wall_m": 0.20,
        "distance_side_wall_m": 0.75,
        "height_above_floor_m": 0.24,
        "listening_distance_m": 0.95,
        "wall_absorption": 0.28,
    },
    "corner_loaded": {
        "label": "Room Corner Placement (π/2)",
        "description": "Strong +6 to +9 dB low-frequency corner horn reinforcement; reduce BSC or bass tuning.",
        "distance_front_wall_m": 0.22,
        "distance_side_wall_m": 0.26,
        "height_above_floor_m": 0.55,
        "listening_distance_m": 2.8,
        "wall_absorption": 0.16,
    },
    "in_wall_flush": {
        "label": "In-Wall / Soffit Flush-Mounted (2π)",
        "description": "Flush mounted inside wall — zero baffle step loss and zero front-wall SBIR notch.",
        "distance_front_wall_m": 0.0,
        "distance_side_wall_m": 1.0,
        "height_above_floor_m": 1.15,
        "listening_distance_m": 2.5,
        "wall_absorption": 0.22,
    },
    "on_shelf_bookshelf": {
        "label": "Inside Bookshelf / Alcove",
        "description": "Tight rear & vertical boundaries; rear ports risk choking (<10 cm clearance).",
        "distance_front_wall_m": 0.07,
        "distance_side_wall_m": 0.30,
        "height_above_floor_m": 0.35,
        "listening_distance_m": 2.2,
        "wall_absorption": 0.22,
    },
    "car_door_cabin": {
        "label": "Car Cabin / Automotive Door",
        "description": "Small pressurized cabin producing ~+9 to +12 dB/oct cabin gain below 65 Hz.",
        "distance_front_wall_m": 0.12,
        "distance_side_wall_m": 0.18,
        "height_above_floor_m": 0.30,
        "listening_distance_m": 1.1,
        "wall_absorption": 0.38,
    },
    "outdoor_open_air": {
        "label": "Outdoor / Open-Air Patio (Ground Plane)",
        "description": "No walls or ceiling — ground reflection only, requires stronger bass output.",
        "distance_front_wall_m": 4.0,
        "distance_side_wall_m": 4.0,
        "height_above_floor_m": 0.90,
        "listening_distance_m": 3.0,
        "wall_absorption": 0.35,
    },
}


def _image_reflection(
    freqs: np.ndarray,
    r_direct: float,
    r_image: float,
    refl_coeff: float,
    hf_rolloff_hz: float,
) -> np.ndarray:
    """Complex pressure contribution of one acoustic image source relative to direct wave."""
    delta_r = max(0.0, r_image - r_direct)
    # Distance attenuation + frequency-dependent directivity/diffusion rolloff (low freq omni, HF beams)
    geom_ratio = r_direct / max(r_image, r_direct + 1e-4)
    hf_atten = 1.0 / np.sqrt(1.0 + (freqs / hf_rolloff_hz) ** 2)
    amp = refl_coeff * geom_ratio * hf_atten
    phase = -2.0 * np.pi * freqs * (delta_r / SPEED_OF_SOUND)
    return amp * np.exp(1j * phase)


def solve_room_placement(
    freqs: np.ndarray,
    placement: RoomPlacementConfig,
    baffle_depth_m: float = 0.28,
) -> dict[str, Any]:
    """Compute complex boundary-loading transfer function H_room(f), SBIR notches & room axial modes."""
    n_f = freqs.shape[0]
    if not placement.enabled or placement.preset == "anechoic_free_field":
        return {
            "enabled": False,
            "preset": placement.preset,
            "boundary_transfer_db": np.zeros(n_f).tolist(),
            "boundary_complex": np.ones(n_f, dtype=complex),
            "sbir_notches": [],
            "room_axial_modes_hz": {},
            "rear_clearance_mm": round(placement.distance_front_wall_m * 1e3, 1),
            "lf_boundary_gain_db": 0.0,
        }

    r_dir = max(0.4, placement.listening_distance_m)
    refl = float(np.sqrt(max(0.02, 1.0 - placement.wall_absorption)))
    d_front = placement.distance_front_wall_m
    d_side = placement.distance_side_wall_m
    h_floor = placement.height_above_floor_m

    # Direct wave = 1.0; accumulate first-order image sources
    h_total = np.ones(n_f, dtype=complex)
    sbir_notches: list[dict[str, Any]] = []

    if placement.preset == "in_wall_flush":
        # Flush 2pi infinite baffle: front wall is at d=0 -> coherent +6 dB LF loading with zero front-wall SBIR notch!
        # Plus mild side-wall & floor reflections
        r_side_img = float(np.sqrt(r_dir**2 + (2.0 * d_side) ** 2))
        r_floor_img = float(np.sqrt(r_dir**2 + (2.0 * h_floor) ** 2))
        h_total = h_total + _image_reflection(freqs, r_dir, r_side_img, refl * 0.75, 450.0)
        h_total = h_total + _image_reflection(freqs, r_dir, r_floor_img, refl * 0.70, 500.0)
    elif placement.preset == "outdoor_open_air":
        # Ground-plane bounce only
        r_floor_img = float(np.sqrt(r_dir**2 + (2.0 * h_floor) ** 2))
        h_total = h_total + _image_reflection(freqs, r_dir, r_floor_img, 0.55, 650.0)
        f_floor_dip = SPEED_OF_SOUND / max(2.0 * (r_floor_img - r_dir), 0.15)
        sbir_notches.append({"boundary": "Ground Bounce", "frequency_hz": round(f_floor_dip, 1), "distance_m": h_floor})
    else:
        # 1. Front wall behind speaker (path difference ≈ 2 * d_front_acoustic)
        d_front_eff = max(0.04, d_front + baffle_depth_m * 0.5)
        r_front_img = r_dir + 2.0 * d_front_eff
        # Rear wave radiates strongly below baffle step (~350 Hz), diminishing at HF
        h_total = h_total + _image_reflection(freqs, r_dir, r_front_img, refl * 0.92, 320.0)
        f_front_sbir = SPEED_OF_SOUND / (4.0 * d_front_eff)
        if 25.0 <= f_front_sbir <= 1500.0:
            sbir_notches.append({"boundary": "Front Wall SBIR", "frequency_hz": round(f_front_sbir, 1), "distance_m": round(d_front, 2)})

        # 2. Nearest side wall
        r_side_img = float(np.sqrt(r_dir**2 + (2.0 * d_side) ** 2))
        h_total = h_total + _image_reflection(freqs, r_dir, r_side_img, refl * 0.80, 480.0)
        f_side_sbir = SPEED_OF_SOUND / max(2.0 * (r_side_img - r_dir), 0.12)
        if 35.0 <= f_side_sbir <= 1800.0:
            sbir_notches.append({"boundary": "Side Wall SBIR", "frequency_hz": round(f_side_sbir, 1), "distance_m": round(d_side, 2)})

        # 3. Floor or Desk bounce
        r_floor_img = float(np.sqrt(r_dir**2 + (2.0 * h_floor) ** 2))
        desk_boost = 0.92 if placement.preset == "near_wall_desk" else 0.78
        h_total = h_total + _image_reflection(freqs, r_dir, r_floor_img, refl * desk_boost, 650.0)
        f_floor_sbir = SPEED_OF_SOUND / max(2.0 * (r_floor_img - r_dir), 0.10)
        if 40.0 <= f_floor_sbir <= 2200.0:
            label = "Desk Surface Bounce" if placement.preset == "near_wall_desk" else "Floor Bounce"
            sbir_notches.append({"boundary": label, "frequency_hz": round(f_floor_sbir, 1), "distance_m": round(h_floor, 2)})

        # 4. Corner second-order image (front+side corner reflection) when close to both walls
        if d_front < 0.45 and d_side < 0.55:
            r_corner = float(np.sqrt((r_dir + 2.0 * d_front_eff) ** 2 + (2.0 * d_side) ** 2))
            h_total = h_total + _image_reflection(freqs, r_dir, r_corner, (refl**2) * 0.85, 220.0)

        # 5. Car cabin pressurization gain (+9-12 dB/oct below ~65 Hz)
        if placement.preset == "car_door_cabin":
            cabin_gain_db = np.where(freqs < 70.0, 9.5 * np.log2(70.0 / np.maximum(freqs, 18.0)), 0.0)
            cabin_gain_db = np.clip(cabin_gain_db, 0.0, 15.0)
            h_total = h_total * (10.0 ** (cabin_gain_db / 20.0))

    # Smooth slightly with 1/6-octave psychoacoustic spatial averaging so comb filter looks realistic (not infinite spikes)
    mag_db_raw = 20.0 * np.log10(np.maximum(np.abs(h_total), 1e-6))
    # Light 5-point triangular smoothing
    kernel = np.array([0.12, 0.22, 0.32, 0.22, 0.12])
    mag_db_smooth = np.convolve(np.pad(mag_db_raw, 2, mode="edge"), kernel, mode="valid")
    # Preserve smooth magnitude while keeping original phase
    h_smooth = (10.0 ** (mag_db_smooth / 20.0)) * np.exp(1j * np.angle(h_total))

    # Fundamental Room Axial Modes (Hz)
    room_modes = {
        "length_100_hz": round(SPEED_OF_SOUND / (2.0 * placement.room_length_m), 1),
        "width_010_hz": round(SPEED_OF_SOUND / (2.0 * placement.room_width_m), 1),
        "height_001_hz": round(SPEED_OF_SOUND / (2.0 * placement.room_height_m), 1),
    }
    lf_mask = (freqs >= 30.0) & (freqs <= 80.0)
    lf_gain_db = round(float(np.mean(mag_db_smooth[lf_mask])), 2) if np.any(lf_mask) else 0.0

    return {
        "enabled": True,
        "preset": placement.preset,
        "boundary_transfer_db": np.round(mag_db_smooth, 2).tolist(),
        "boundary_complex": h_smooth,
        "sbir_notches": sbir_notches,
        "room_axial_modes_hz": room_modes,
        "rear_clearance_mm": round(d_front * 1e3, 1),
        "lf_boundary_gain_db": lf_gain_db,
    }

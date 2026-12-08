"""Cross-platform user data storage (platformdirs), real manufacturer driver catalog, and project templates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from platformdirs import user_data_dir

from speaker_sim.models import (
    BaffleConfig,
    CrossoverConfig,
    DriverConfig,
    DriverTS,
    EnclosureConfig,
    OrganicChamberConfig,
    RoomPlacementConfig,
    SystemDesign,
)

APP_NAME = "speaker-analyzer"
APP_AUTHOR = "antigravity"


def get_data_dir() -> Path:
    """Return platform-appropriate user data directory using pathlib.Path."""
    path = Path(user_data_dir(APP_NAME, APP_AUTHOR))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_drivers_dir() -> Path:
    path = get_data_dir() / "drivers"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_projects_dir() -> Path:
    path = get_data_dir() / "projects"
    path.mkdir(parents=True, exist_ok=True)
    return path


SPEAKER_TYPE_PROFILES: dict[str, dict[str, Any]] = {
    "studio_nearfield": {
        "label": "Studio Nearfield Monitor",
        "target_f3_hz": 45.0,
        "max_ripple_db": 2.5,
        "default_placement": "near_wall_desk",
        "description": "Flat anechoic reference, tight group delay, controlled off-axis directivity for mixing/mastering.",
    },
    "hifi_bookshelf": {
        "label": "Hi-Fi 2-Way Bookshelf",
        "target_f3_hz": 42.0,
        "max_ripple_db": 3.5,
        "default_placement": "bookshelf_stands",
        "description": "Balanced living-room stereo speaker on stands with smooth baffle-step integration.",
    },
    "floorstanding_tower": {
        "label": "Floorstanding Tower / TL",
        "target_f3_hz": 34.0,
        "max_ripple_db": 3.5,
        "default_placement": "bookshelf_stands",
        "description": "Full-range tower or tapered transmission line targeting deep sub-40 Hz bass extension.",
    },
    "subwoofer": {
        "label": "Home Theater / Studio Subwoofer",
        "target_f3_hz": 24.0,
        "max_ripple_db": 4.0,
        "default_placement": "corner_loaded",
        "description": "Dedicated 20–120 Hz LFE/bass engine prioritizing linear Xmax excursion and low port velocity.",
    },
    "desktop_compact": {
        "label": "Compact Desktop / 3D-Printed Monitor",
        "target_f3_hz": 58.0,
        "max_ripple_db": 3.5,
        "default_placement": "near_wall_desk",
        "description": "Compact organic or 3D-printable monitor accounting for desk-bounce notch and near-wall gain.",
    },
    "in_wall_architectural": {
        "label": "In-Wall / Flush Architectural",
        "target_f3_hz": 48.0,
        "max_ripple_db": 3.0,
        "default_placement": "in_wall_flush",
        "description": "2π flush soffit/in-wall speaker with zero baffle step loss and shallow mounting depth check.",
    },
    "pa_high_efficiency": {
        "label": "PA / High-Efficiency 2-Way",
        "target_f3_hz": 55.0,
        "max_ripple_db": 4.5,
        "default_placement": "outdoor_open_air",
        "description": "High-sensitivity (>92 dB) pro-audio cabinet prioritizing SPL output and thermal headroom.",
    },
}


# Curated Real-Manufacturer Driver Catalog (published datasheet Thiele-Small & mechanical specs)
BUILTIN_DRIVERS: dict[str, dict[str, Any]] = {
    # --- SB ACOUSTICS ---
    "sb17nbac35-8": {
        "manufacturer": "SB Acoustics",
        "model": "SB17NBAC35-8",
        "name": "SB Acoustics SB17NBAC35-8 (6.5\" Aluminum)",
        "role": "woofer",
        "cone_material": "Black Anodized Aluminum",
        "recommended_enclosure": "Vented 14–20 L (Fb 40 Hz) or Tapered TL",
        "ts": DriverTS(
            fs_hz=37.0, qts=0.35, qes=0.39, qms=3.5, vas_l=24.5, sd_cm2=134.0,
            xmax_mm=5.5, re_ohm=5.9, le_mh=0.52, bl_tm=7.8, mms_g=16.0,
            sensitivity_db=88.5, diameter_mm=171.0, cutout_mm=144.0, mounting_depth_mm=78.5,
            power_rms_w=60.0, manufacturer="SB Acoustics", model_code="SB17NBAC35-8",
            cone_material="Black Anodized Aluminum",
        ).model_dump(),
    },
    "sb17mfc35-8": {
        "manufacturer": "SB Acoustics",
        "model": "SB17MFC35-8",
        "name": "SB Acoustics SB17MFC35-8 (6.5\" Polypropylene)",
        "role": "woofer",
        "cone_material": "Mineral-Filled Polypropylene",
        "recommended_enclosure": "Vented 16–22 L or Sealed 11 L",
        "ts": DriverTS(
            fs_hz=35.0, qts=0.36, qes=0.41, qms=3.1, vas_l=26.5, sd_cm2=134.0,
            xmax_mm=5.5, re_ohm=6.0, le_mh=0.48, bl_tm=7.3, mms_g=15.5,
            sensitivity_db=88.0, diameter_mm=171.0, cutout_mm=144.0, mounting_depth_mm=78.5,
            power_rms_w=60.0, manufacturer="SB Acoustics", model_code="SB17MFC35-8",
            cone_material="Mineral-Filled Polypropylene",
        ).model_dump(),
    },
    "sb26adc-c000-4": {
        "manufacturer": "SB Acoustics",
        "model": "SB26ADC-C000-4",
        "name": "SB Acoustics SB26ADC-C000-4 (1\" Aluminum Dome)",
        "role": "tweeter",
        "cone_material": "Anodized Aluminum Dome",
        "recommended_enclosure": "Rear-Chambered Tweeter (XO ≥ 2.0 kHz)",
        "ts": DriverTS(
            fs_hz=680.0, qts=0.46, qes=0.58, qms=2.2, vas_l=0.015, sd_cm2=6.2,
            xmax_mm=0.45, re_ohm=3.1, le_mh=0.03, bl_tm=2.4, mms_g=0.33,
            sensitivity_db=90.5, diameter_mm=104.0, cutout_mm=74.0, mounting_depth_mm=28.0,
            power_rms_w=120.0, manufacturer="SB Acoustics", model_code="SB26ADC-C000-4",
            cone_material="Anodized Aluminum Dome",
        ).model_dump(),
    },
    "sb26stac-c000-4": {
        "manufacturer": "SB Acoustics",
        "model": "SB26STAC-C000-4",
        "name": "SB Acoustics SB26STAC-C000-4 (1\" Silk Dome)",
        "role": "tweeter",
        "cone_material": "Coated Silk Fabric Dome",
        "recommended_enclosure": "Rear-Chambered Tweeter (XO ≥ 1.8 kHz)",
        "ts": DriverTS(
            fs_hz=650.0, qts=0.48, qes=0.61, qms=2.2, vas_l=0.015, sd_cm2=6.2,
            xmax_mm=0.5, re_ohm=3.2, le_mh=0.04, bl_tm=2.3, mms_g=0.34,
            sensitivity_db=90.0, diameter_mm=104.0, cutout_mm=74.0, mounting_depth_mm=28.0,
            power_rms_w=120.0, manufacturer="SB Acoustics", model_code="SB26STAC-C000-4",
            cone_material="Coated Silk Fabric Dome",
        ).model_dump(),
    },
    # --- SCAN-SPEAK ---
    "scanspeak-18w-8531g00": {
        "manufacturer": "Scan-Speak",
        "model": "18W/8531G00 Revelator",
        "name": "Scan-Speak 18W/8531G00 Revelator (7\" Sliced Paper)",
        "role": "woofer",
        "cone_material": "Sliced Paper Cone (Revelator)",
        "recommended_enclosure": "Vented 18–28 L (Fb 36 Hz) or Tapered TL",
        "ts": DriverTS(
            fs_hz=28.0, qts=0.35, qes=0.38, qms=4.6, vas_l=59.0, sd_cm2=150.0,
            xmax_mm=6.5, re_ohm=5.8, le_mh=0.35, bl_tm=6.8, mms_g=17.5,
            sensitivity_db=87.0, diameter_mm=182.0, cutout_mm=148.0, mounting_depth_mm=76.0,
            power_rms_w=70.0, manufacturer="Scan-Speak", model_code="18W/8531G00",
            cone_material="Sliced Paper Cone",
        ).model_dump(),
    },
    "scanspeak-15w-8530k00": {
        "manufacturer": "Scan-Speak",
        "model": "15W/8530K00 Revelator",
        "name": "Scan-Speak 15W/8530K00 Revelator (5.5\" Paper)",
        "role": "woofer",
        "cone_material": "Sliced Paper Cone (Revelator)",
        "recommended_enclosure": "Vented 9–14 L (Fb 45 Hz) or Compact Nautilus",
        "ts": DriverTS(
            fs_hz=33.0, qts=0.31, qes=0.34, qms=3.6, vas_l=19.5, sd_cm2=95.0,
            xmax_mm=6.5, re_ohm=5.5, le_mh=0.30, bl_tm=6.6, mms_g=13.5,
            sensitivity_db=85.5, diameter_mm=149.0, cutout_mm=123.0, mounting_depth_mm=69.0,
            power_rms_w=70.0, manufacturer="Scan-Speak", model_code="15W/8530K00",
            cone_material="Sliced Paper Cone",
        ).model_dump(),
    },
    "scanspeak-d2608": {
        "manufacturer": "Scan-Speak",
        "model": "D2608/913000 Discovery",
        "name": "Scan-Speak D2608/913000 (1\" Textile Dome)",
        "role": "tweeter",
        "cone_material": "Treated Textile Dome",
        "recommended_enclosure": "Rear-Chambered Tweeter (XO ≥ 2.0 kHz)",
        "ts": DriverTS(
            fs_hz=720.0, qts=0.48, qes=0.62, qms=2.1, vas_l=0.015, sd_cm2=7.0,
            xmax_mm=0.5, re_ohm=5.8, le_mh=0.04, bl_tm=3.1, mms_g=0.35,
            sensitivity_db=91.2, diameter_mm=104.0, cutout_mm=74.0, mounting_depth_mm=31.0,
            power_rms_w=100.0, manufacturer="Scan-Speak", model_code="D2608/913000",
            cone_material="Treated Textile Dome",
        ).model_dump(),
    },
    "scanspeak-r2604": {
        "manufacturer": "Scan-Speak",
        "model": "R2604/832000",
        "name": "Scan-Speak R2604/832000 (1\" Ring Radiator)",
        "role": "tweeter",
        "cone_material": "Dual-Concentric Ring Radiator",
        "recommended_enclosure": "Rear-Chambered Tweeter (XO ≥ 2.2 kHz)",
        "ts": DriverTS(
            fs_hz=500.0, qts=0.42, qes=0.55, qms=1.8, vas_l=0.014, sd_cm2=7.0,
            xmax_mm=0.5, re_ohm=3.1, le_mh=0.03, bl_tm=2.3, mms_g=0.32,
            sensitivity_db=89.5, diameter_mm=104.0, cutout_mm=74.0, mounting_depth_mm=34.0,
            power_rms_w=100.0, manufacturer="Scan-Speak", model_code="R2604/832000",
            cone_material="Ring Radiator Fabric",
        ).model_dump(),
    },
    # --- PURIFI AUDIO ---
    "purifi-ptt65w04": {
        "manufacturer": "Purifi",
        "model": "PTT6.5W04-01A",
        "name": "Purifi PTT6.5W04-01A (6.5\" Ultra-Low Distortion)",
        "role": "woofer",
        "cone_material": "Anodized Aluminum + Neutral Surround",
        "recommended_enclosure": "Vented / Passive Radiator 12–18 L (Fb 34 Hz)",
        "ts": DriverTS(
            fs_hz=31.5, qts=0.29, qes=0.31, qms=4.3, vas_l=28.0, sd_cm2=132.7,
            xmax_mm=10.0, re_ohm=3.2, le_mh=0.35, bl_tm=6.9, mms_g=21.8,
            sensitivity_db=87.6, diameter_mm=175.0, cutout_mm=147.0, mounting_depth_mm=85.5,
            power_rms_w=120.0, manufacturer="Purifi", model_code="PTT6.5W04-01A",
            cone_material="Aluminum + Neutral Surround",
        ).model_dump(),
    },
    # --- SEAS ---
    "seas-u18rnx-p": {
        "manufacturer": "SEAS",
        "model": "U18RNX/P (H1571)",
        "name": "SEAS Prestige U18RNX/P (7\" Curv Woven)",
        "role": "woofer",
        "cone_material": "Curv Woven Polypropylene",
        "recommended_enclosure": "Vented 18–26 L (Fb 40 Hz) or Tapered TL",
        "ts": DriverTS(
            fs_hz=36.0, qts=0.37, qes=0.45, qms=2.1, vas_l=32.0, sd_cm2=136.0,
            xmax_mm=6.0, re_ohm=6.0, le_mh=0.68, bl_tm=6.8, mms_g=16.5,
            sensitivity_db=88.0, diameter_mm=176.0, cutout_mm=146.0, mounting_depth_mm=78.0,
            power_rms_w=80.0, manufacturer="SEAS", model_code="H1571-08",
            cone_material="Curv Woven Polypropylene",
        ).model_dump(),
    },
    "seas-27tdfc": {
        "manufacturer": "SEAS",
        "model": "27TDFC (H1189)",
        "name": "SEAS Prestige 27TDFC (1\" Sonotex Dome)",
        "role": "tweeter",
        "cone_material": "Sonotex Pre-Coated Fabric",
        "recommended_enclosure": "Rear-Chambered Tweeter (XO ≥ 2.0 kHz)",
        "ts": DriverTS(
            fs_hz=550.0, qts=0.45, qes=0.62, qms=1.65, vas_l=0.015, sd_cm2=7.0,
            xmax_mm=0.5, re_ohm=4.8, le_mh=0.05, bl_tm=3.5, mms_g=0.30,
            sensitivity_db=90.0, diameter_mm=104.0, cutout_mm=73.0, mounting_depth_mm=30.0,
            power_rms_w=90.0, manufacturer="SEAS", model_code="H1189-06",
            cone_material="Sonotex Fabric Dome",
        ).model_dump(),
    },
    # --- DAYTON AUDIO ---
    "dayton-rs180p-8": {
        "manufacturer": "Dayton Audio",
        "model": "RS180P-8",
        "name": "Dayton Audio RS180P-8 (7\" Reference Paper)",
        "role": "woofer",
        "cone_material": "Kevlar/Glass-Fiber Paper Composite",
        "recommended_enclosure": "Vented 18–26 L or Reverse-Tapered TL",
        "ts": DriverTS(
            fs_hz=36.5, qts=0.39, qes=0.45, qms=2.9, vas_l=27.8, sd_cm2=136.8,
            xmax_mm=6.0, re_ohm=6.3, le_mh=0.68, bl_tm=7.4, mms_g=16.5,
            sensitivity_db=87.6, diameter_mm=180.0, cutout_mm=148.0, mounting_depth_mm=79.5,
            power_rms_w=60.0, manufacturer="Dayton Audio", model_code="RS180P-8",
            cone_material="Paper/Kevlar Composite",
        ).model_dump(),
    },
    "dayton-rs150-4": {
        "manufacturer": "Dayton Audio",
        "model": "RS150-4",
        "name": "Dayton Audio RS150-4 (6\" Reference Aluminum)",
        "role": "woofer",
        "cone_material": "Black Anodized Aluminum",
        "recommended_enclosure": "Vented 8–12 L (Fb 46 Hz) or Desktop Monitor",
        "ts": DriverTS(
            fs_hz=47.5, qts=0.41, qes=0.45, qms=4.3, vas_l=10.4, sd_cm2=88.2,
            xmax_mm=5.0, re_ohm=3.1, le_mh=0.42, bl_tm=5.0, mms_g=12.0,
            sensitivity_db=88.1, diameter_mm=152.0, cutout_mm=125.0, mounting_depth_mm=68.5,
            power_rms_w=40.0, manufacturer="Dayton Audio", model_code="RS150-4",
            cone_material="Black Anodized Aluminum",
        ).model_dump(),
    },
    "dayton-rss265ho-4": {
        "manufacturer": "Dayton Audio",
        "model": "RSS265HO-4",
        "name": "Dayton Audio RSS265HO-4 (10\" Reference HO Sub)",
        "role": "subwoofer",
        "cone_material": "Hard Anodized Aluminum",
        "recommended_enclosure": "Sealed 16–22 L or Vented 25–35 L (Fb 28 Hz)",
        "ts": DriverTS(
            fs_hz=26.5, qts=0.38, qes=0.41, qms=5.2, vas_l=32.0, sd_cm2=330.0,
            xmax_mm=12.3, re_ohm=3.3, le_mh=1.25, bl_tm=13.5, mms_g=128.0,
            sensitivity_db=86.2, diameter_mm=266.0, cutout_mm=232.0, mounting_depth_mm=126.0,
            power_rms_w=600.0, manufacturer="Dayton Audio", model_code="RSS265HO-4",
            cone_material="Anodized Aluminum",
        ).model_dump(),
    },
    "dayton-rss315hf-4": {
        "manufacturer": "Dayton Audio",
        "model": "RSS315HF-4",
        "name": "Dayton Audio RSS315HF-4 (12\" Reference HF Sub)",
        "role": "subwoofer",
        "cone_material": "Hard Anodized Aluminum",
        "recommended_enclosure": "Sealed 40–55 L or Vented 70–95 L (Fb 22 Hz)",
        "ts": DriverTS(
            fs_hz=22.4, qts=0.46, qes=0.51, qms=4.7, vas_l=96.0, sd_cm2=498.8,
            xmax_mm=14.0, re_ohm=3.2, le_mh=1.18, bl_tm=13.7, mms_g=188.0,
            sensitivity_db=88.0, diameter_mm=315.0, cutout_mm=282.0, mounting_depth_mm=148.0,
            power_rms_w=400.0, manufacturer="Dayton Audio", model_code="RSS315HF-4",
            cone_material="Anodized Aluminum",
        ).model_dump(),
    },
    "dayton-rst28f-4": {
        "manufacturer": "Dayton Audio",
        "model": "RST28F-4",
        "name": "Dayton Audio RST28F-4 (1-1/8\" Reference Silk Dome)",
        "role": "tweeter",
        "cone_material": "Treated Silk Fabric Dome",
        "recommended_enclosure": "Rear-Chambered Tweeter (XO ≥ 1.8 kHz)",
        "ts": DriverTS(
            fs_hz=635.0, qts=0.68, qes=0.89, qms=2.85, vas_l=0.015, sd_cm2=8.5,
            xmax_mm=0.5, re_ohm=3.0, le_mh=0.04, bl_tm=2.4, mms_g=0.40,
            sensitivity_db=93.5, diameter_mm=104.0, cutout_mm=72.0, mounting_depth_mm=26.0,
            power_rms_w=80.0, manufacturer="Dayton Audio", model_code="RST28F-4",
            cone_material="Treated Silk Dome",
        ).model_dump(),
    },
    # --- PEERLESS BY TYMPHANY ---
    "peerless-sds-p830657": {
        "manufacturer": "Peerless",
        "model": "SDS-P830657",
        "name": "Peerless SDS-P830657 (6.5\" Coated Paper)",
        "role": "woofer",
        "cone_material": "Coated Paper Cone",
        "recommended_enclosure": "Sealed 14–18 L or Vented 22 L (Fb 38 Hz)",
        "ts": DriverTS(
            fs_hz=38.5, qts=0.45, qes=0.51, qms=3.8, vas_l=28.0, sd_cm2=137.0,
            xmax_mm=5.0, re_ohm=6.1, le_mh=0.85, bl_tm=6.5, mms_g=16.5,
            sensitivity_db=87.4, diameter_mm=167.0, cutout_mm=145.0, mounting_depth_mm=72.0,
            power_rms_w=60.0, manufacturer="Peerless", model_code="SDS-P830657",
            cone_material="Coated Paper",
        ).model_dump(),
    },
    "peerless-xxls-12": {
        "manufacturer": "Peerless",
        "model": "XXLS-P830845",
        "name": "Peerless XXLS-P830845 (12\" Aluminum Sub)",
        "role": "subwoofer",
        "cone_material": "Black Anodized Aluminum",
        "recommended_enclosure": "Sealed 35–48 L or Passive Radiator 45 L",
        "ts": DriverTS(
            fs_hz=23.5, qts=0.35, qes=0.38, qms=4.5, vas_l=92.0, sd_cm2=468.0,
            xmax_mm=12.5, re_ohm=3.1, le_mh=1.45, bl_tm=14.4, mms_g=158.0,
            sensitivity_db=88.8, diameter_mm=308.0, cutout_mm=278.0, mounting_depth_mm=146.0,
            power_rms_w=350.0, manufacturer="Peerless", model_code="XXLS-P830845",
            cone_material="Anodized Aluminum",
        ).model_dump(),
    },
    # --- TANG BAND ---
    "tangband-w4-1320": {
        "manufacturer": "Tang Band",
        "model": "W4-1320SIF",
        "name": "Tang Band W4-1320SIF (4\" Bamboo Mid/Fullrange)",
        "role": "midrange",
        "cone_material": "Bamboo Fiber Paper Cone",
        "recommended_enclosure": "Vented 4–6 L or Compact Tapered TL",
        "ts": DriverTS(
            fs_hz=75.0, qts=0.42, qes=0.48, qms=3.3, vas_l=4.2, sd_cm2=57.0,
            xmax_mm=4.0, re_ohm=6.4, le_mh=0.22, bl_tm=4.8, mms_g=4.2,
            sensitivity_db=88.0, diameter_mm=127.0, cutout_mm=102.0, mounting_depth_mm=65.0,
            power_rms_w=25.0, manufacturer="Tang Band", model_code="W4-1320SIF",
            cone_material="Bamboo Fiber Paper",
        ).model_dump(),
    },
    # --- MOREL ---
    "morel-cat308": {
        "manufacturer": "Morel",
        "model": "CAT 308",
        "name": "Morel CAT 308 (1-1/8\" Acuflex Soft Dome)",
        "role": "tweeter",
        "cone_material": "Acuflex Hand-Coated Soft Dome",
        "recommended_enclosure": "Rear-Chambered Tweeter (XO ≥ 1.8 kHz)",
        "ts": DriverTS(
            fs_hz=650.0, qts=0.52, qes=0.68, qms=2.2, vas_l=0.015, sd_cm2=6.0,
            xmax_mm=0.55, re_ohm=5.2, le_mh=0.09, bl_tm=3.5, mms_g=0.44,
            sensitivity_db=90.0, diameter_mm=104.0, cutout_mm=72.0, mounting_depth_mm=33.0,
            power_rms_w=200.0, manufacturer="Morel", model_code="CAT 308",
            cone_material="Acuflex Soft Dome",
        ).model_dump(),
    },
    # --- FAITALPRO (PA / High Efficiency) ---
    "faitalpro-8fe200-8": {
        "manufacturer": "FaitalPRO",
        "model": "8FE200-8",
        "name": "FaitalPRO 8FE200-8 (8\" High-Eff PA Midbass)",
        "role": "woofer",
        "cone_material": "Waterproof Treated Paper",
        "recommended_enclosure": "Vented 18–25 L (Fb 62 Hz) PA 2-Way",
        "ts": DriverTS(
            fs_hz=65.0, qts=0.52, qes=0.56, qms=7.2, vas_l=18.2, sd_cm2=212.0,
            xmax_mm=4.7, re_ohm=5.9, le_mh=0.55, bl_tm=9.8, mms_g=21.1,
            sensitivity_db=95.0, diameter_mm=209.0, cutout_mm=178.0, mounting_depth_mm=84.0,
            power_rms_w=130.0, manufacturer="FaitalPRO", model_code="8FE200-8",
            cone_material="Treated Pro Paper",
        ).model_dump(),
    },
}


def list_drivers() -> list[dict[str, Any]]:
    """List built-in real-manufacturer drivers plus any user-saved driver JSON files."""
    items: list[dict[str, Any]] = [
        {"id": k, "builtin": True, **v} for k, v in BUILTIN_DRIVERS.items()
    ]
    for fp in sorted(get_drivers_dir().glob("*.json")):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            items.append({"id": fp.stem, "builtin": False, **data})
        except Exception:
            continue
    return items


def save_driver(driver_id: str, payload: dict[str, Any]) -> Path:
    """Save a user driver JSON file into the platformdirs driver library."""
    safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in driver_id).strip("_")
    target = get_drivers_dir() / f"{safe_id or 'custom_driver'}.json"
    target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return target


def default_two_way_design() -> SystemDesign:
    """Return a sensible out-of-the-box 2-way bookshelf reference design."""
    woofer = DriverConfig(
        id="woofer",
        name="SB Acoustics SB17NBAC35-8",
        role="woofer",
        baffle_x_mm=110.0,
        baffle_y_mm=165.0,
        z_offset_mm=18.0,
        ts=DriverTS(**BUILTIN_DRIVERS["sb17nbac35-8"]["ts"]),
        enclosure=EnclosureConfig(
            topology="vented",
            vb_l=16.0,
            fb_hz=42.0,
            fill_factor=1.08,
            port_type="circular",
            port_diameter_mm=52.0,
            port_end_correction=0.732,
        ),
        crossover=CrossoverConfig(
            mode="passive",
            filter_type="lowpass",
            alignment="lr2",
            fc_hz=2200.0,
            nominal_z_ohm=8.0,
            bsc_enabled=True,
            bsc_r_ohm=4.7,
            bsc_l_mh=1.8,
            zobel_enabled=True,
        ),
    )
    tweeter = DriverConfig(
        id="tweeter",
        name="Scan-Speak D2608/913000",
        role="tweeter",
        baffle_x_mm=110.0,
        baffle_y_mm=305.0,
        z_offset_mm=4.0,
        inverted_polarity=True,
        ts=DriverTS(**BUILTIN_DRIVERS["scanspeak-d2608"]["ts"]),
        enclosure=EnclosureConfig(topology="sealed", vb_l=0.25, fill_factor=1.0),
        crossover=CrossoverConfig(
            mode="passive",
            filter_type="highpass",
            alignment="lr2",
            fc_hz=2200.0,
            nominal_z_ohm=8.0,
            lpad_enabled=True,
            lpad_atten_db=3.5,
        ),
    )
    return SystemDesign(
        name="Reference 2-Way Bookshelf",
        speaker_type="hifi_bookshelf",
        input_voltage_v=2.83,
        input_power_w=50.0,
        baffle=BaffleConfig(
            width_mm=220.0,
            height_mm=380.0,
            depth_mm=280.0,
            wall_thickness_mm=18.0,
            edge_treatment="roundover",
            edge_radius_mm=19.0,
        ),
        placement=RoomPlacementConfig(
            enabled=True,
            preset="bookshelf_stands",
            distance_front_wall_m=0.60,
            distance_side_wall_m=0.90,
            height_above_floor_m=0.92,
            listening_distance_m=2.4,
        ),
        drivers=[woofer, tweeter],
    )


def builtin_project_templates() -> list[dict[str, Any]]:
    """Return 22 curated real-world commercial & DIY loudspeaker presets separated by frequency range & construction approach."""
    base = default_two_way_design()

    def _entry(
        tid: str,
        design: SystemDesign,
        frequency_band: str,
        band_label: str,
        approach: str,
        is_organic: bool,
        summary: str,
    ) -> dict[str, Any]:
        return {
            "id": tid,
            "name": design.name,
            "category": band_label,
            "frequency_band": frequency_band,
            "band_label": band_label,
            "approach": approach,
            "is_organic": is_organic,
            "summary": summary,
            "design": design.model_dump(),
        }

    # =========================================================================
    # BAND 6 (Index 0 preserved for Nautilus showcase & tests): ORGANIC / SCULPTURAL
    # =========================================================================
    nautilus = base.model_copy(deep=True)
    nautilus.name = "B&W Nautilus-Style 3D Spiral Monitor"
    nautilus.speaker_type = "studio_nearfield"
    nautilus.placement = RoomPlacementConfig(
        enabled=True, preset="near_wall_desk", distance_front_wall_m=0.28,
        distance_side_wall_m=0.80, height_above_floor_m=0.30, listening_distance_m=1.1,
    )
    nautilus.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="organic_tunnel", shape_family="nautilus_spiral",
        shell_style="organic_loft", material_id="cf_nylon_3d", wall_thickness_mm=12.0,
        tunnel_length_m=1.75, control_radii_mm=[96.0, 84.0, 72.0, 60.0, 50.0, 42.0],
        spiral_turns=1.35, bend_amplitude_mm=95.0, driver_offset_ratio=0.18,
        stuffing_throat_kg_m3=10.5, stuffing_mouth_kg_m3=2.0, bracing_count=3,
    )
    nautilus.drivers[0].enclosure.topology = "tapered_tl"
    nautilus.drivers[0].enclosure.tl_length_m = 1.75
    nautilus.drivers[0].enclosure.tl_throat_area_cm2 = 289.0
    nautilus.drivers[0].enclosure.tl_mouth_area_cm2 = 56.0
    nautilus.drivers[0].enclosure.tl_driver_offset_ratio = 0.18

    tangband_org = base.model_copy(deep=True)
    tangband_org.name = "Tang Band W4-1320 Organic Serpentine TL (1-Way)"
    tangband_org.speaker_type = "desktop_compact"
    tangband_org.baffle = BaffleConfig(
        width_mm=175.0, height_mm=420.0, depth_mm=275.0,
        wall_thickness_mm=15.0, edge_treatment="roundover", edge_radius_mm=16.0,
    )
    tangband_org.drivers = [
        DriverConfig(
            id="fullrange", name="Tang Band W4-1320SIF (4\" Bamboo Full-Range)", role="midrange",
            baffle_x_mm=87.5, baffle_y_mm=310.0, z_offset_mm=6.0,
            ts=DriverTS(**BUILTIN_DRIVERS["tangband-w4-1320"]["ts"]),
            enclosure=EnclosureConfig(
                topology="tapered_tl", tl_length_m=1.38, tl_throat_area_cm2=82.0,
                tl_mouth_area_cm2=42.0, tl_driver_offset_ratio=0.16,
            ),
            crossover=CrossoverConfig(mode="passive", filter_type="fullrange", bsc_enabled=True, bsc_r_ohm=5.6, bsc_l_mh=1.2),
        )
    ]
    tangband_org.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="organic_tunnel", shape_family="organic_serpentine",
        shell_style="teardrop_lute", rear_taper_ratio=0.60, material_id="birch_ply",
        wall_thickness_mm=15.0, tunnel_length_m=1.38, control_radii_mm=[52.0, 48.0, 44.0, 40.0, 38.0, 36.0],
        spiral_turns=1.4, bend_amplitude_mm=82.0, stuffing_throat_kg_m3=7.5, stuffing_mouth_kg_m3=1.5, bracing_count=2,
    )

    # =========================================================================
    # BAND 1: SUB-BASS (18 – 80 Hz) — DEDICATED SUBWOOFERS (ORDINARY BOXES)
    # =========================================================================
    sub_sealed_12 = base.model_copy(deep=True)
    sub_sealed_12.name = "SVS SB-2000-Style 12\" Sealed Subwoofer"
    sub_sealed_12.speaker_type = "subwoofer"
    sub_sealed_12.input_power_w = 400.0
    sub_sealed_12.input_voltage_v = 40.0
    sub_sealed_12.placement = RoomPlacementConfig(
        enabled=True, preset="corner_loaded", distance_front_wall_m=0.20,
        distance_side_wall_m=0.25, height_above_floor_m=0.19, listening_distance_m=3.2,
    )
    sub_sealed_12.baffle = BaffleConfig(
        width_mm=370.0, height_mm=380.0, depth_mm=390.0,
        wall_thickness_mm=22.0, edge_treatment="roundover", edge_radius_mm=12.0,
    )
    sub_sealed_12.drivers = [
        DriverConfig(
            id="subwoofer", name="Dayton Audio RSS315HF-4 (12\" Aluminum Sub)", role="subwoofer",
            baffle_x_mm=185.0, baffle_y_mm=190.0, z_offset_mm=24.0,
            ts=DriverTS(**BUILTIN_DRIVERS["dayton-rss315hf-4"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=42.0, stuffing_factor=1.18),
            crossover=CrossoverConfig(mode="dsp", filter_type="lowpass", alignment="lr4", fc_hz=80.0),
        )
    ]
    sub_sealed_12.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="sealed_box", shape_family="teardrop_cavity",
        shell_style="rectangular", material_id="hdf", wall_thickness_mm=22.0,
        tunnel_length_m=0.28, control_radii_mm=[120.0, 120.0, 115.0, 105.0, 95.0, 85.0],
        bracing_count=3,
    )

    sub_vented_12 = base.model_copy(deep=True)
    sub_vented_12.name = "SVS PB-2000-Style 12\" Vented Cinema Sub"
    sub_vented_12.speaker_type = "subwoofer"
    sub_vented_12.input_power_w = 350.0
    sub_vented_12.input_voltage_v = 37.4
    sub_vented_12.placement = RoomPlacementConfig(
        enabled=True, preset="corner_loaded", distance_front_wall_m=0.25,
        distance_side_wall_m=0.30, height_above_floor_m=0.22, listening_distance_m=3.4,
    )
    sub_vented_12.baffle = BaffleConfig(
        width_mm=430.0, height_mm=510.0, depth_mm=490.0,
        wall_thickness_mm=22.0, edge_treatment="chamfer", edge_radius_mm=14.0,
    )
    sub_vented_12.drivers = [
        DriverConfig(
            id="subwoofer", name="Peerless XXLS-12 (12\" Cinema Sub)", role="subwoofer",
            baffle_x_mm=215.0, baffle_y_mm=230.0, z_offset_mm=24.0,
            ts=DriverTS(**BUILTIN_DRIVERS["peerless-xxls-12"]["ts"]),
            enclosure=EnclosureConfig(topology="vented", vb_l=78.0, fb_hz=23.0, port_diameter_mm=100.0, port_length_mm=280.0),
            crossover=CrossoverConfig(mode="dsp", filter_type="lowpass", alignment="lr4", fc_hz=80.0),
        )
    ]
    sub_vented_12.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="vented_reflex", shape_family="teardrop_cavity",
        shell_style="chamfered_monitor", material_id="mdf", wall_thickness_mm=22.0,
        tunnel_length_m=0.32, control_radii_mm=[130.0, 130.0, 125.0, 115.0, 105.0, 95.0],
        bracing_count=4,
    )

    sub_bandpass_10 = base.model_copy(deep=True)
    sub_bandpass_10.name = "4th-Order Dual-Chamber Bandpass 10\" Sub"
    sub_bandpass_10.speaker_type = "subwoofer"
    sub_bandpass_10.input_power_w = 300.0
    sub_bandpass_10.input_voltage_v = 34.6
    sub_bandpass_10.placement = RoomPlacementConfig(
        enabled=True, preset="corner_loaded", distance_front_wall_m=0.22,
        distance_side_wall_m=0.28, height_above_floor_m=0.18, listening_distance_m=3.0,
    )
    sub_bandpass_10.baffle = BaffleConfig(
        width_mm=340.0, height_mm=360.0, depth_mm=440.0,
        wall_thickness_mm=18.0, edge_treatment="chamfer", edge_radius_mm=10.0,
    )
    sub_bandpass_10.drivers = [
        DriverConfig(
            id="subwoofer", name="Dayton Audio RSS265HO-4 (10\" Bandpass Sub)", role="subwoofer",
            baffle_x_mm=170.0, baffle_y_mm=180.0, z_offset_mm=20.0,
            ts=DriverTS(**BUILTIN_DRIVERS["dayton-rss265ho-4"]["ts"]),
            enclosure=EnclosureConfig(
                topology="bandpass_4th", vr_l=20.0, vf_l=16.0, fb_front_hz=68.0,
                port_diameter_mm=85.0, port_length_mm=145.0,
            ),
            crossover=CrossoverConfig(mode="dsp", filter_type="lowpass", alignment="lr4", fc_hz=90.0),
        )
    ]
    sub_bandpass_10.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="bandpass_dual", shape_family="teardrop_cavity",
        shell_style="rectangular", material_id="birch_ply", wall_thickness_mm=18.0,
        tunnel_length_m=0.30, control_radii_mm=[110.0, 110.0, 105.0, 95.0, 85.0, 75.0],
        bracing_count=2,
    )

    sub_compact_10 = base.model_copy(deep=True)
    sub_compact_10.name = "Compact 10\" Sealed Reference Sub (Dayton HO)"
    sub_compact_10.speaker_type = "subwoofer"
    sub_compact_10.input_power_w = 250.0
    sub_compact_10.input_voltage_v = 28.3
    sub_compact_10.placement = RoomPlacementConfig(
        enabled=True, preset="corner_loaded", distance_front_wall_m=0.18,
        distance_side_wall_m=0.22, height_above_floor_m=0.17, listening_distance_m=3.0,
    )
    sub_compact_10.baffle = BaffleConfig(
        width_mm=330.0, height_mm=340.0, depth_mm=340.0,
        wall_thickness_mm=22.0, edge_treatment="chamfer", edge_radius_mm=16.0,
    )
    sub_compact_10.drivers = [
        DriverConfig(
            id="subwoofer", name="Dayton Audio RSS265HO-4 (10\" Aluminum Sub)", role="subwoofer",
            baffle_x_mm=165.0, baffle_y_mm=170.0, z_offset_mm=22.0,
            ts=DriverTS(**BUILTIN_DRIVERS["dayton-rss265ho-4"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=20.0, stuffing_factor=1.18),
            crossover=CrossoverConfig(mode="dsp", filter_type="lowpass", alignment="lr4", fc_hz=85.0),
        )
    ]
    sub_compact_10.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="sealed_box", shape_family="teardrop_cavity",
        shell_style="chamfered_monitor", material_id="hdf", wall_thickness_mm=22.0,
        tunnel_length_m=0.25, control_radii_mm=[108.0, 112.0, 106.0, 94.0, 80.0, 66.0],
        bracing_count=4,
    )

    # =========================================================================
    # BAND 2: BASS / MID-BASS (35 – 300 Hz) — DEDICATED KICK-BASS & WOOFER BINS
    # =========================================================================
    bass_pa_8 = base.model_copy(deep=True)
    bass_pa_8.name = "Pro PA 8\" Trapezoid Kick-Bass Bin (FaitalPRO)"
    bass_pa_8.speaker_type = "pa_high_efficiency"
    bass_pa_8.input_power_w = 130.0
    bass_pa_8.input_voltage_v = 32.0
    bass_pa_8.baffle = BaffleConfig(
        width_mm=280.0, height_mm=410.0, depth_mm=310.0,
        wall_thickness_mm=18.0, edge_treatment="chamfer", edge_radius_mm=10.0,
    )
    bass_pa_8.drivers = [
        DriverConfig(
            id="midbass", name="FaitalPRO 8FE200-8 (8\" Pro Mid-Bass 95dB)", role="woofer",
            baffle_x_mm=140.0, baffle_y_mm=210.0, z_offset_mm=16.0,
            ts=DriverTS(**BUILTIN_DRIVERS["faitalpro-8fe200-8"]["ts"]),
            enclosure=EnclosureConfig(topology="vented", vb_l=22.0, fb_hz=58.0, port_diameter_mm=70.0, port_length_mm=115.0),
            crossover=CrossoverConfig(mode="dsp", filter_type="bandpass", alignment="lr4", fc_hz=50.0, fc_high_hz=320.0),
        )
    ]
    bass_pa_8.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="vented_reflex", shape_family="teardrop_cavity",
        shell_style="trapezoid_pa", rear_taper_ratio=0.65, material_id="birch_ply",
        wall_thickness_mm=18.0, tunnel_length_m=0.22, bracing_count=2,
    )

    bass_pr_65 = base.model_copy(deep=True)
    bass_pr_65.name = "Purifi 6.5\" Passive-Radiator Bass Module"
    bass_pr_65.speaker_type = "hifi_bookshelf"
    bass_pr_65.baffle = BaffleConfig(
        width_mm=220.0, height_mm=340.0, depth_mm=285.0,
        wall_thickness_mm=18.0, edge_treatment="roundover", edge_radius_mm=16.0,
    )
    bass_pr_65.drivers = [
        DriverConfig(
            id="woofer", name="Purifi PTT6.5W04-01A (6.5\" Ultra-Low Dist.)", role="woofer",
            baffle_x_mm=110.0, baffle_y_mm=170.0, z_offset_mm=16.0,
            ts=DriverTS(**BUILTIN_DRIVERS["purifi-ptt65w04"]["ts"]),
            enclosure=EnclosureConfig(
                topology="passive_radiator", vb_l=14.0, fb_hz=34.0,
                pr_sd_cm2=150.0, pr_mms_g=58.0, pr_fs_hz=23.0, pr_qmp=5.0,
            ),
            crossover=CrossoverConfig(mode="dsp", filter_type="lowpass", alignment="lr4", fc_hz=250.0),
        )
    ]
    bass_pr_65.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="passive_radiator", shape_family="teardrop_cavity",
        shell_style="rectangular", material_id="birch_ply", wall_thickness_mm=18.0,
        tunnel_length_m=0.22, bracing_count=2,
    )

    bass_planar_tl = base.model_copy(deep=True)
    bass_planar_tl.name = "Flat-Pack Planar Folded TL Bass Column (7\")"
    bass_planar_tl.speaker_type = "floorstanding_tower"
    bass_planar_tl.baffle = BaffleConfig(
        width_mm=225.0, height_mm=860.0, depth_mm=320.0,
        wall_thickness_mm=18.0, edge_treatment="chamfer", edge_radius_mm=12.0,
    )
    bass_planar_tl.drivers = [
        DriverConfig(
            id="woofer", name="Dayton Audio RS180P-8 (7\" Reference Paper)", role="woofer",
            baffle_x_mm=112.5, baffle_y_mm=680.0, z_offset_mm=15.0,
            ts=DriverTS(**BUILTIN_DRIVERS["dayton-rs180p-8"]["ts"]),
            enclosure=EnclosureConfig(
                topology="tapered_tl", tl_length_m=2.10, tl_throat_area_cm2=205.0,
                tl_mouth_area_cm2=95.0, tl_driver_offset_ratio=0.18,
            ),
            crossover=CrossoverConfig(mode="dsp", filter_type="lowpass", alignment="lr4", fc_hz=280.0),
        )
    ]
    bass_planar_tl.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="folded_tl_baffle", shape_family="folded_taper",
        shell_style="rectangular", material_id="birch_ply", wall_thickness_mm=18.0,
        tunnel_length_m=2.10, bracing_count=2,
    )

    # =========================================================================
    # BAND 3: MIDRANGE (200 Hz – 4 kHz) — DEDICATED MIDRANGE PODS & PA TOPS
    # =========================================================================
    mid_pod_4 = base.model_copy(deep=True)
    mid_pod_4.name = "Dedicated 4\" Sealed Midrange Pod (Tang Band)"
    mid_pod_4.speaker_type = "desktop_compact"
    mid_pod_4.baffle = BaffleConfig(
        width_mm=160.0, height_mm=185.0, depth_mm=175.0,
        wall_thickness_mm=14.0, edge_treatment="chamfer", edge_radius_mm=16.0,
    )
    mid_pod_4.drivers = [
        DriverConfig(
            id="midrange", name="Tang Band W4-1320SIF (4\" Bamboo Midrange)", role="midrange",
            baffle_x_mm=80.0, baffle_y_mm=92.5, z_offset_mm=8.0,
            ts=DriverTS(**BUILTIN_DRIVERS["tangband-w4-1320"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=2.8, stuffing_factor=1.18),
            crossover=CrossoverConfig(mode="dsp", filter_type="bandpass", alignment="lr4", fc_hz=250.0, fc_high_hz=3500.0),
        )
    ]
    mid_pod_4.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="sealed_box", shape_family="teardrop_cavity",
        shell_style="chamfered_monitor", material_id="birch_ply", wall_thickness_mm=14.0,
        tunnel_length_m=0.12, bracing_count=0,
    )

    mid_studio_65 = base.model_copy(deep=True)
    mid_studio_65.name = "Studio 6.5\" Sealed Vocal / Midrange Reference"
    mid_studio_65.speaker_type = "studio_nearfield"
    mid_studio_65.baffle = BaffleConfig(
        width_mm=220.0, height_mm=240.0, depth_mm=220.0,
        wall_thickness_mm=18.0, edge_treatment="roundover", edge_radius_mm=14.0,
    )
    mid_studio_65.drivers = [
        DriverConfig(
            id="midrange", name="SB Acoustics SB17MFC35-8 (6.5\" Poly Mid)", role="midrange",
            baffle_x_mm=110.0, baffle_y_mm=120.0, z_offset_mm=12.0,
            ts=DriverTS(**BUILTIN_DRIVERS["sb17mfc35-8"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=7.2, stuffing_factor=1.18),
            crossover=CrossoverConfig(mode="dsp", filter_type="bandpass", alignment="lr4", fc_hz=180.0, fc_high_hz=2800.0),
        )
    ]
    mid_studio_65.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="sealed_box", shape_family="teardrop_cavity",
        shell_style="rectangular", material_id="mdf", wall_thickness_mm=18.0,
        tunnel_length_m=0.16, bracing_count=1,
    )

    mid_pa_horn = base.model_copy(deep=True)
    mid_pa_horn.name = "PA Mid-High Horn / Waveguide Top (8\" + Dome)"
    mid_pa_horn.speaker_type = "pa_high_efficiency"
    mid_pa_horn.input_power_w = 120.0
    mid_pa_horn.baffle = BaffleConfig(
        width_mm=280.0, height_mm=460.0, depth_mm=290.0,
        wall_thickness_mm=18.0, edge_treatment="chamfer", edge_radius_mm=10.0,
    )
    mid_pa_horn.drivers = [
        DriverConfig(
            id="midbass", name="FaitalPRO 8FE200-8 (8\" High-Eff Mid)", role="woofer",
            baffle_x_mm=140.0, baffle_y_mm=155.0, z_offset_mm=16.0,
            ts=DriverTS(**BUILTIN_DRIVERS["faitalpro-8fe200-8"]["ts"]),
            enclosure=EnclosureConfig(topology="vented", vb_l=18.0, fb_hz=68.0, port_diameter_mm=65.0),
            crossover=CrossoverConfig(mode="passive", filter_type="bandpass", alignment="lr2", fc_hz=100.0, fc_high_hz=2000.0),
        ),
        DriverConfig(
            id="tweeter", name="Dayton Audio RST28F-4 (Waveguide Loaded)", role="tweeter",
            baffle_x_mm=140.0, baffle_y_mm=345.0, z_offset_mm=24.0,
            ts=DriverTS(**BUILTIN_DRIVERS["dayton-rst28f-4"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=0.5),
            crossover=CrossoverConfig(mode="passive", filter_type="highpass", alignment="lr2", fc_hz=2000.0),
        ),
    ]
    mid_pa_horn.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="horn_waveguide", shape_family="teardrop_cavity",
        shell_style="trapezoid_pa", rear_taper_ratio=0.62, material_id="birch_ply",
        wall_thickness_mm=18.0, tunnel_length_m=0.20, bracing_count=2,
    )

    # =========================================================================
    # BAND 4: HIGH / TWEETER (1.8 – 25 kHz) — DEDICATED TWEETER & WAVEGUIDE PODS
    # =========================================================================
    high_waveguide = base.model_copy(deep=True)
    high_waveguide.name = "Constant-Directivity Waveguide Tweeter Pod (1\")"
    high_waveguide.speaker_type = "studio_nearfield"
    high_waveguide.baffle = BaffleConfig(
        width_mm=170.0, height_mm=170.0, depth_mm=140.0,
        wall_thickness_mm=12.0, edge_treatment="roundover", edge_radius_mm=18.0,
    )
    high_waveguide.drivers = [
        DriverConfig(
            id="tweeter", name="SB Acoustics SB26ADC-C000-4 (1\" Al Dome)", role="tweeter",
            baffle_x_mm=85.0, baffle_y_mm=85.0, z_offset_mm=18.0,
            ts=DriverTS(**BUILTIN_DRIVERS["sb26adc-c000-4"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=0.8),
            crossover=CrossoverConfig(mode="dsp", filter_type="highpass", alignment="lr4", fc_hz=2000.0),
        )
    ]
    high_waveguide.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="horn_waveguide", shape_family="teardrop_cavity",
        shell_style="chamfered_monitor", material_id="sla_rigid_glass_resin",
        wall_thickness_mm=12.0, tunnel_length_m=0.11, bracing_count=0,
    )

    high_supertweeter = base.model_copy(deep=True)
    high_supertweeter.name = "Scan-Speak R2604 Super-Tweeter Add-On Pod"
    high_supertweeter.speaker_type = "hifi_bookshelf"
    high_supertweeter.baffle = BaffleConfig(
        width_mm=138.0, height_mm=138.0, depth_mm=145.0,
        wall_thickness_mm=12.0, edge_treatment="roundover", edge_radius_mm=22.0,
    )
    high_supertweeter.drivers = [
        DriverConfig(
            id="tweeter", name="Scan-Speak R2604/832000 (Ring Radiator)", role="tweeter",
            baffle_x_mm=69.0, baffle_y_mm=69.0, z_offset_mm=0.0,
            ts=DriverTS(**BUILTIN_DRIVERS["scanspeak-r2604"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=0.6),
            crossover=CrossoverConfig(mode="passive", filter_type="highpass", alignment="lr2", fc_hz=3500.0),
        )
    ]
    high_supertweeter.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="sealed_box", shape_family="teardrop_cavity",
        shell_style="teardrop_lute", rear_taper_ratio=0.45, material_id="sla_ceramic_10k_resin",
        wall_thickness_mm=12.0, tunnel_length_m=0.11, bracing_count=0,
    )

    # =========================================================================
    # BAND 5: FULL-RANGE 2-WAY & 3-WAY SYSTEMS (30 Hz – 20 kHz)
    # =========================================================================
    ls35a = base.model_copy(deep=True)
    ls35a.name = "BBC LS3/5a-Style Classic Sealed Monitor"
    ls35a.speaker_type = "desktop_compact"
    ls35a.baffle = BaffleConfig(
        width_mm=190.0, height_mm=305.0, depth_mm=165.0,
        wall_thickness_mm=12.0, edge_treatment="sharp", edge_radius_mm=3.0,
    )
    ls35a.drivers[0].name = "Scan-Speak 15W/8530K00 (5.5\")"
    ls35a.drivers[0].ts = DriverTS(**BUILTIN_DRIVERS["scanspeak-15w-8530k00"]["ts"])
    ls35a.drivers[0].enclosure = EnclosureConfig(topology="sealed", vb_l=5.6, stuffing_factor=1.18)
    ls35a.drivers[0].crossover.fc_hz = 2800.0
    ls35a.drivers[0].baffle_x_mm = 95.0
    ls35a.drivers[0].baffle_y_mm = 110.0
    ls35a.drivers[1].name = "Morel CAT 308 (1-1/8\" Silk Dome)"
    ls35a.drivers[1].ts = DriverTS(**BUILTIN_DRIVERS["morel-cat308"]["ts"])
    ls35a.drivers[1].crossover.fc_hz = 2800.0
    ls35a.drivers[1].baffle_x_mm = 95.0
    ls35a.drivers[1].baffle_y_mm = 232.0
    ls35a.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="sealed_box", shape_family="teardrop_cavity",
        shell_style="rectangular", material_id="birch_ply", wall_thickness_mm=12.0,
        tunnel_length_m=0.13, bracing_count=1,
    )

    ls50 = base.model_copy(deep=True)
    ls50.name = "KEF LS50-Style Compact Vented Monitor"
    ls50.speaker_type = "hifi_bookshelf"
    ls50.baffle = BaffleConfig(
        width_mm=200.0, height_mm=302.0, depth_mm=278.0,
        wall_thickness_mm=18.0, edge_treatment="roundover", edge_radius_mm=26.0,
    )
    ls50.drivers[0].name = "Dayton Audio RS150-4 (6\" Aluminum)"
    ls50.drivers[0].ts = DriverTS(**BUILTIN_DRIVERS["dayton-rs150-4"]["ts"])
    ls50.drivers[0].enclosure = EnclosureConfig(topology="vented", vb_l=11.5, fb_hz=52.0, port_diameter_mm=48.0, port_length_mm=130.0)
    ls50.drivers[0].baffle_x_mm = 100.0
    ls50.drivers[0].baffle_y_mm = 108.0
    ls50.drivers[1].name = "SB Acoustics SB26ADC-C000-4"
    ls50.drivers[1].ts = DriverTS(**BUILTIN_DRIVERS["sb26adc-c000-4"]["ts"])
    ls50.drivers[1].baffle_x_mm = 100.0
    ls50.drivers[1].baffle_y_mm = 228.0
    ls50.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="vented_reflex", shape_family="teardrop_cavity",
        shell_style="curved_arch", rear_taper_ratio=0.72, material_id="hdf",
        wall_thickness_mm=18.0, tunnel_length_m=0.22, bracing_count=2,
    )

    genelec = base.model_copy(deep=True)
    genelec.name = "Genelec 8040B-Style Cast Studio Monitor (DSP)"
    genelec.speaker_type = "studio_nearfield"
    genelec.baffle = BaffleConfig(
        width_mm=237.0, height_mm=365.0, depth_mm=223.0,
        wall_thickness_mm=10.0, edge_treatment="roundover", edge_radius_mm=34.0,
    )
    genelec.placement = RoomPlacementConfig(
        enabled=True, preset="near_wall_desk", distance_front_wall_m=0.22,
        distance_side_wall_m=0.75, height_above_floor_m=0.25, listening_distance_m=1.0,
    )
    genelec.drivers[0].name = "SB Acoustics SB17NBAC35-8 (6.5\" Aluminum)"
    genelec.drivers[0].ts = DriverTS(**BUILTIN_DRIVERS["sb17nbac35-8"]["ts"])
    genelec.drivers[0].enclosure = EnclosureConfig(topology="vented", vb_l=11.0, fb_hz=45.0, port_diameter_mm=50.0, port_length_mm=125.0)
    genelec.drivers[0].crossover.mode = "dsp"
    genelec.drivers[0].crossover.alignment = "lr4"
    genelec.drivers[0].crossover.fc_hz = 2200.0
    genelec.drivers[0].crossover.bsc_enabled = True
    genelec.drivers[0].baffle_x_mm = 118.5
    genelec.drivers[0].baffle_y_mm = 132.0
    genelec.drivers[1].name = "SB Acoustics SB26ADC-C000-4 (1\" Al Dome)"
    genelec.drivers[1].ts = DriverTS(**BUILTIN_DRIVERS["sb26adc-c000-4"]["ts"])
    genelec.drivers[1].crossover.mode = "dsp"
    genelec.drivers[1].crossover.alignment = "lr4"
    genelec.drivers[1].crossover.fc_hz = 2200.0
    genelec.drivers[1].baffle_x_mm = 118.5
    genelec.drivers[1].baffle_y_mm = 272.0
    genelec.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="vented_reflex", shape_family="teardrop_cavity",
        shell_style="organic_loft", material_id="cast_aluminum", wall_thickness_mm=10.0,
        tunnel_length_m=0.17, bracing_count=2,
    )

    sonus = base.model_copy(deep=True)
    sonus.name = "Sonus Faber Lute-Back Vented Monitor"
    sonus.speaker_type = "hifi_bookshelf"
    sonus.baffle = BaffleConfig(
        width_mm=235.0, height_mm=410.0, depth_mm=330.0,
        wall_thickness_mm=18.0, edge_treatment="roundover", edge_radius_mm=24.0,
    )
    sonus.drivers[0].name = "Scan-Speak 18W/8531G00 Revelator (7\")"
    sonus.drivers[0].ts = DriverTS(**BUILTIN_DRIVERS["scanspeak-18w-8531g00"]["ts"])
    sonus.drivers[0].enclosure = EnclosureConfig(topology="vented", vb_l=20.0, fb_hz=38.0, port_diameter_mm=62.0, port_length_mm=160.0)
    sonus.drivers[0].baffle_x_mm = 117.5
    sonus.drivers[0].baffle_y_mm = 148.0
    sonus.drivers[1].name = "Scan-Speak D2608/913000 Textile Dome"
    sonus.drivers[1].ts = DriverTS(**BUILTIN_DRIVERS["scanspeak-d2608"]["ts"])
    sonus.drivers[1].baffle_x_mm = 117.5
    sonus.drivers[1].baffle_y_mm = 308.0
    sonus.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="vented_reflex", shape_family="teardrop_cavity",
        shell_style="teardrop_lute", rear_taper_ratio=0.52, material_id="oak_hardwood",
        wall_thickness_mm=18.0, tunnel_length_m=0.26, bracing_count=2,
    )

    pmc = base.model_copy(deep=True)
    pmc.name = "PMC Twenty5-Style Planar Folded TL Tower (SEAS)"
    pmc.speaker_type = "floorstanding_tower"
    pmc.placement = RoomPlacementConfig(
        enabled=True, preset="bookshelf_stands", distance_front_wall_m=0.55,
        distance_side_wall_m=0.85, height_above_floor_m=0.72, listening_distance_m=2.8,
    )
    pmc.drivers[0].name = "SEAS Prestige U18RNX/P (7\" Curv)"
    pmc.drivers[0].ts = DriverTS(**BUILTIN_DRIVERS["seas-u18rnx-p"]["ts"])
    pmc.drivers[1].name = "SEAS Prestige 27TDFC (1\" Sonotex)"
    pmc.drivers[1].ts = DriverTS(**BUILTIN_DRIVERS["seas-27tdfc"]["ts"])
    pmc.baffle = BaffleConfig(
        width_mm=210.0, height_mm=960.0, depth_mm=330.0,
        wall_thickness_mm=18.0, edge_treatment="chamfer", edge_radius_mm=20.0,
    )
    pmc.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="folded_tl_baffle", shape_family="folded_taper",
        shell_style="chamfered_monitor", material_id="birch_ply", wall_thickness_mm=18.0,
        tunnel_length_m=2.20, bracing_count=2,
    )
    pmc.drivers[0].enclosure.topology = "tapered_tl"
    pmc.drivers[0].enclosure.tl_length_m = 2.20
    pmc.drivers[0].enclosure.tl_throat_area_cm2 = 211.0
    pmc.drivers[0].enclosure.tl_mouth_area_cm2 = 79.0
    pmc.drivers[0].baffle_x_mm = 105.0
    pmc.drivers[0].baffle_y_mm = 700.0
    pmc.drivers[1].baffle_x_mm = 105.0
    pmc.drivers[1].baffle_y_mm = 860.0

    vander = base.model_copy(deep=True)
    vander.name = "Vandersteen-Style Time-Aligned Slanted Monitor"
    vander.speaker_type = "hifi_bookshelf"
    vander.baffle = BaffleConfig(
        width_mm=215.0, height_mm=390.0, depth_mm=295.0,
        wall_thickness_mm=18.0, edge_treatment="chamfer", edge_radius_mm=16.0,
    )
    vander.drivers[0].name = "Scan-Speak 15W/8530K00 Revelator (5.5\")"
    vander.drivers[0].ts = DriverTS(**BUILTIN_DRIVERS["scanspeak-15w-8530k00"]["ts"])
    vander.drivers[0].enclosure = EnclosureConfig(topology="vented", vb_l=12.5, fb_hz=44.0, port_diameter_mm=48.0, port_length_mm=145.0)
    vander.drivers[0].z_offset_mm = 4.0
    vander.drivers[0].baffle_x_mm = 107.5
    vander.drivers[0].baffle_y_mm = 142.0
    vander.drivers[1].name = "Scan-Speak R2604 Ring Radiator"
    vander.drivers[1].ts = DriverTS(**BUILTIN_DRIVERS["scanspeak-r2604"]["ts"])
    vander.drivers[1].z_offset_mm = 0.0
    vander.drivers[1].baffle_x_mm = 107.5
    vander.drivers[1].baffle_y_mm = 288.0
    vander.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="vented_reflex", shape_family="teardrop_cavity",
        shell_style="slanted_time_aligned", baffle_slant_deg=10.0, material_id="birch_ply",
        wall_thickness_mm=18.0, tunnel_length_m=0.23, bracing_count=2,
    )

    purifi_ref = base.model_copy(deep=True)
    purifi_ref.name = "Purifi PTT6.5 + Passive Radiator Reference"
    purifi_ref.speaker_type = "hifi_bookshelf"
    purifi_ref.baffle = BaffleConfig(
        width_mm=230.0, height_mm=385.0, depth_mm=295.0,
        wall_thickness_mm=18.0, edge_treatment="chamfer", edge_radius_mm=22.0,
    )
    purifi_ref.drivers[0].name = "Purifi PTT6.5W04-01A (6.5\" Ultra-Low Dist.)"
    purifi_ref.drivers[0].ts = DriverTS(**BUILTIN_DRIVERS["purifi-ptt65w04"]["ts"])
    purifi_ref.drivers[0].enclosure = EnclosureConfig(
        topology="passive_radiator", vb_l=14.0, fb_hz=34.0,
        pr_sd_cm2=150.0, pr_mms_g=58.0, pr_fs_hz=23.0, pr_qmp=5.0,
    )
    purifi_ref.drivers[0].baffle_x_mm = 115.0
    purifi_ref.drivers[0].baffle_y_mm = 140.0
    purifi_ref.drivers[1].name = "SB Acoustics SB26ADC-C000-4"
    purifi_ref.drivers[1].ts = DriverTS(**BUILTIN_DRIVERS["sb26adc-c000-4"]["ts"])
    purifi_ref.drivers[1].baffle_x_mm = 115.0
    purifi_ref.drivers[1].baffle_y_mm = 285.0
    purifi_ref.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="passive_radiator", shape_family="teardrop_cavity",
        shell_style="faceted_polyhedron", rear_taper_ratio=0.65, material_id="birch_ply",
        wall_thickness_mm=18.0, tunnel_length_m=0.23, bracing_count=3,
    )

    studio_3way = base.model_copy(deep=True)
    studio_3way.name = "ATC / JBL-Style 3-Way Studio Tower (10\"+5.5\"+1\")"
    studio_3way.speaker_type = "floorstanding_tower"
    studio_3way.input_power_w = 120.0
    studio_3way.placement = RoomPlacementConfig(
        enabled=True, preset="bookshelf_stands", distance_front_wall_m=0.50,
        distance_side_wall_m=0.90, height_above_floor_m=0.68, listening_distance_m=2.8,
    )
    studio_3way.baffle = BaffleConfig(
        width_mm=310.0, height_mm=940.0, depth_mm=360.0,
        wall_thickness_mm=22.0, edge_treatment="chamfer", edge_radius_mm=16.0,
    )
    studio_3way.drivers = [
        DriverConfig(
            id="woofer", name="Dayton Audio RSS265HO-4 (10\" Bass)", role="subwoofer",
            baffle_x_mm=155.0, baffle_y_mm=300.0, z_offset_mm=22.0,
            ts=DriverTS(**BUILTIN_DRIVERS["dayton-rss265ho-4"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=48.0, stuffing_factor=1.18),
            crossover=CrossoverConfig(mode="dsp", filter_type="lowpass", alignment="lr4", fc_hz=300.0),
        ),
        DriverConfig(
            id="midrange", name="Scan-Speak 15W/8530K00 (5.5\" Sealed Mid)", role="midrange",
            baffle_x_mm=155.0, baffle_y_mm=620.0, z_offset_mm=12.0,
            ts=DriverTS(**BUILTIN_DRIVERS["scanspeak-15w-8530k00"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=5.5, stuffing_factor=1.18),
            crossover=CrossoverConfig(mode="dsp", filter_type="bandpass", alignment="lr4", fc_hz=300.0, fc_high_hz=2600.0),
        ),
        DriverConfig(
            id="tweeter", name="SB Acoustics SB26ADC-C000-4 (1\" Dome)", role="tweeter",
            baffle_x_mm=155.0, baffle_y_mm=805.0, z_offset_mm=0.0,
            ts=DriverTS(**BUILTIN_DRIVERS["sb26adc-c000-4"]["ts"]),
            enclosure=EnclosureConfig(topology="sealed", vb_l=0.5),
            crossover=CrossoverConfig(mode="dsp", filter_type="highpass", alignment="lr4", fc_hz=2600.0),
        ),
    ]
    studio_3way.chamber = OrganicChamberConfig(
        enabled=True, internal_architecture="sealed_box", shape_family="teardrop_cavity",
        shell_style="rectangular", material_id="birch_ply", wall_thickness_mm=22.0,
        tunnel_length_m=0.28, bracing_count=3,
    )

    return [
        # Organic / Sculptural (index 0 preserved for Nautilus showcase & tests)
        _entry("nautilus_organic_2way", nautilus, "organic_sculptural", "Organic / Sculptural", "Organic Sound Tunnel", True, "Tapered logarithmic spiral absorber • PA12-CF / SLA Resin • Self-Intersection demo"),
        # Sub-Bass (18–80 Hz)
        _entry("sub_sealed_12", sub_sealed_12, "sub_bass", "Sub-Bass (18–80 Hz)", "Sealed Box", False, "12\" Dayton RSS315HF-4 in ordinary 42L HDF sealed cube • 400W • flat down to 20 Hz"),
        _entry("sub_vented_12", sub_vented_12, "sub_bass", "Sub-Bass (18–80 Hz)", "Vented Reflex", False, "12\" Peerless XXLS-12 in 78L ported MDF reflex cabinet (Fb 23 Hz, Ø100mm port)"),
        _entry("sub_bandpass_10", sub_bandpass_10, "sub_bass", "Sub-Bass (18–80 Hz)", "4th-Order Bandpass", False, "10\" Dayton HO mounted on internal partition baffle • Dual-chamber 4th-order bandpass"),
        _entry("sub_compact_sealed_10", sub_compact_10, "sub_bass", "Sub-Bass (18–80 Hz)", "Sealed Box", False, "10\" Dayton RSS265HO-4 in compact 20L braced HDF sealed box • corner-loaded"),
        # Bass / Mid-Bass (35–300 Hz)
        _entry("bass_pa_8_vented", bass_pa_8, "bass_midbass", "Bass / Mid-Bass (35–300 Hz)", "Vented Reflex", False, "8\" FaitalPRO 95dB high-efficiency kick-bass in ordinary trapezoidal PA birch cabinet"),
        _entry("bass_purifi_pr_module", bass_pr_65, "bass_midbass", "Bass / Mid-Bass (35–300 Hz)", "Passive Radiator", False, "6.5\" Purifi PTT6.5 + rear weighted Passive Radiator (34 Hz) in compact 14L box"),
        _entry("bass_planar_tl_bin", bass_planar_tl, "bass_midbass", "Bass / Mid-Bass (35–300 Hz)", "Planar Folded TL", False, "7\" Dayton RS180P-8 in ordinary table-saw flat-pack S-folded transmission line column"),
        # Midrange (200 Hz–4 kHz)
        _entry("mid_sealed_pod_4", mid_pod_4, "midrange", "Midrange (200 Hz–4 kHz)", "Sealed Box", False, "4\" Tang Band bamboo cone in dedicated 2.8L sealed chamfered midrange pod"),
        _entry("mid_sealed_65_studio", mid_studio_65, "midrange", "Midrange (200 Hz–4 kHz)", "Sealed Box", False, "6.5\" SB17MFC poly cone in ordinary 7.2L MDF sealed vocal/midrange module"),
        _entry("mid_pa_horn_top", mid_pa_horn, "midrange", "Midrange (200 Hz–4 kHz)", "Horn / Waveguide", False, "8\" FaitalPRO + waveguide-loaded dome in trapezoidal PA mid-high top cabinet"),
        # High / Tweeter (1.8–25 kHz)
        _entry("high_waveguide_pod", high_waveguide, "high_tweeter", "High / Tweeter (1.8–25 kHz)", "Horn / Waveguide", False, "1\" SB26ADC dome in exponential constant-directivity waveguide pod (SLA Rigid 4K)"),
        _entry("high_supertweeter_pod", high_supertweeter, "high_tweeter", "High / Tweeter (1.8–25 kHz)", "Sealed Box", False, "Scan-Speak R2604 ring radiator add-on super-tweeter pod (Ceramic SLA 10K)"),
        # Full-Range 2-Way & 3-Way (30 Hz–20 kHz)
        _entry("bbc_ls35a_sealed", ls35a, "full_range", "Full-Range 2-Way / 3-Way", "Sealed Box", False, "Classic 5.6L ordinary rectangular Birch Ply sealed monitor (Scan-Speak + Morel)"),
        _entry("kef_ls50_compact", ls50, "full_range", "Full-Range 2-Way / 3-Way", "Vented Reflex", False, "11.5L compact rear-ported monitor (Fb 52 Hz) with bowed curved baffle"),
        _entry("genelec_8040_studio", genelec, "full_range", "Full-Range 2-Way / 3-Way", "Vented Reflex", False, "Active DSP LR4 @ 2.2 kHz rear-ported minimum-diffraction cast aluminum monitor"),
        _entry("sonus_faber_lute", sonus, "full_range", "Full-Range 2-Way / 3-Way", "Vented Reflex", False, "20L vented Scan-Speak Revelator 7\" monitor in solid hardwood Lute cabinet"),
        _entry("pmc_tl_tower", pmc, "full_range", "Full-Range 2-Way / 3-Way", "Planar Folded TL", False, "Floorstanding 2.20m straight-baffle folded ATL tower (SEAS U18RNX/P + 27TDFC)"),
        _entry("vandersteen_slanted", vander, "full_range", "Full-Range 2-Way / 3-Way", "Vented Reflex", False, "Physical 10° time-aligned slanted baffle monitor (Scan-Speak 15W + R2604)"),
        _entry("purifi_sb_reference", purifi_ref, "full_range", "Full-Range 2-Way / 3-Way", "Passive Radiator", False, "Purifi PTT6.5 + rear passive radiator + SB26ADC in faceted diamond cabinet"),
        _entry("studio_3way_tower", studio_3way, "full_range", "Full-Range 2-Way / 3-Way", "Sealed Box", False, "True 3-Way ordinary rectangular tower: 10\" sub + isolated sealed 5.5\" mid box + 1\" dome"),
        # Second Organic preset
        _entry("tangband_fullrange_tl", tangband_org, "organic_sculptural", "Organic / Sculptural", "Organic Sound Tunnel", True, "Single 4\" Tang Band bamboo full-range (zero crossover) in organic serpentine TL"),
    ]

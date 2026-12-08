"""Real-world 3D Printer Profiles (FDM & Resin SLA/MSLA) with exact build-space dimensions and DFM defaults."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal


@dataclass(frozen=True)
class PrinterProfile:
    """Physical build envelope and manufacturing defaults for a 3D printer."""

    id: str
    name: str
    brand: str
    technology: Literal["fdm", "sla_msla"]
    bed_x_mm: float  # Width left-right (mm)
    bed_y_mm: float  # Depth front-back (mm)
    bed_z_mm: float  # Vertical build height (mm)
    media_spec: str  # e.g. "1.75mm Filament" or "405nm UV Resin (4K)"
    recommended_material_id: str
    overhang_limit_deg: float = 45.0
    min_wall_mm: float = 10.0
    notes: str = ""


PRINTER_LIBRARY: dict[str, PrinterProfile] = {
    # --- USER'S EXACT PRINTERS (FEATURED FIRST) ---
    "prusa_i3_pro": PrinterProfile(
        id="prusa_i3_pro",
        name="Prusa i3-Pro (1.75mm)",
        brand="Prusa / i3-Pro",
        technology="fdm",
        bed_x_mm=200.0,
        bed_y_mm=200.0,
        bed_z_mm=180.0,
        media_spec="1.75mm Filament (0.4mm Nozzle)",
        recommended_material_id="pla_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="Classic 1.75mm i3-Pro frame (200×200×180 mm); auto-splits larger cabinets with Ø6mm interlocking pins & 45° teardrop roofs.",
    ),
    "anycubic_photon_4k": PrinterProfile(
        id="anycubic_photon_4k",
        name="Anycubic Photon Mono 4K",
        brand="Anycubic",
        technology="sla_msla",
        bed_x_mm=132.0,
        bed_y_mm=80.0,
        bed_z_mm=165.0,
        media_spec="405nm UV Resin (6.23\" 4K Mono, 35µm)",
        recommended_material_id="sla_tough_abs_resin",
        overhang_limit_deg=50.0,
        min_wall_mm=6.0,
        notes="Compact 4K MSLA vat (132×80×165 mm): ideal for precision waveguides, tweeter pods, or multi-block resin-welded monitors.",
    ),
    "phrozen_mighty_16k": PrinterProfile(
        id="phrozen_mighty_16k",
        name="Phrozen Sonic Mighty 16K",
        brand="Phrozen",
        technology="sla_msla",
        bed_x_mm=218.0,
        bed_y_mm=123.0,
        bed_z_mm=235.0,
        media_spec="405nm UV Resin (10.1\" 16K Mono, 14×19µm)",
        recommended_material_id="sla_rigid_glass_resin",
        overhang_limit_deg=50.0,
        min_wall_mm=6.0,
        notes="High-resolution mid-large 16K MSLA vat (218×123×235 mm): prints ultra-smooth isotropic horn channels & split-clamshell monitors.",
    ),
    # --- POPULAR FDM 3D PRINTERS ---
    "prusa_mk4s": PrinterProfile(
        id="prusa_mk4s",
        name="Prusa MK4S / i3 MK3S+",
        brand="Prusa Research",
        technology="fdm",
        bed_x_mm=250.0,
        bed_y_mm=210.0,
        bed_z_mm=220.0,
        media_spec="1.75mm Filament (Nextruder)",
        recommended_material_id="cf_nylon_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="Precision 250×210×220 mm FDM workhorse for PETG, PLA, and PA12-CF enclosures.",
    ),
    "prusa_xl": PrinterProfile(
        id="prusa_xl",
        name="Prusa XL (Large Format)",
        brand="Prusa Research",
        technology="fdm",
        bed_x_mm=360.0,
        bed_y_mm=360.0,
        bed_z_mm=360.0,
        media_spec="1.75mm Filament (Multi-Tool)",
        recommended_material_id="cf_nylon_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="Large 360³ mm CoreXY volume prints most compact bookshelf monitors in 1–2 pieces.",
    ),
    "bambu_a1_mini": PrinterProfile(
        id="bambu_a1_mini",
        name="Bambu Lab A1 Mini",
        brand="Bambu Lab",
        technology="fdm",
        bed_x_mm=180.0,
        bed_y_mm=180.0,
        bed_z_mm=180.0,
        media_spec="1.75mm Filament",
        recommended_material_id="pla_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="Compact 180³ mm desktop printer; great for tweeter pods & segmented horn sections.",
    ),
    "bambu_x1c": PrinterProfile(
        id="bambu_x1c",
        name="Bambu Lab X1C / P1S / A1",
        brand="Bambu Lab",
        technology="fdm",
        bed_x_mm=256.0,
        bed_y_mm=256.0,
        bed_z_mm=256.0,
        media_spec="1.75mm Filament (Enclosed PA12-CF Ready)",
        recommended_material_id="cf_nylon_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="Standard 256³ mm enclosed CoreXY bed ideal for Carbon-Fiber Nylon (PA12-CF) speaker shells.",
    ),
    "creality_ender3": PrinterProfile(
        id="creality_ender3",
        name="Creality Ender 3 / V3 / K1",
        brand="Creality",
        technology="fdm",
        bed_x_mm=220.0,
        bed_y_mm=220.0,
        bed_z_mm=250.0,
        media_spec="1.75mm Filament",
        recommended_material_id="pla_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="Widely available 220×220×250 mm FDM build space.",
    ),
    "creality_k1_max": PrinterProfile(
        id="creality_k1_max",
        name="Creality K1 Max / K2",
        brand="Creality",
        technology="fdm",
        bed_x_mm=300.0,
        bed_y_mm=300.0,
        bed_z_mm=300.0,
        media_spec="1.75mm Filament (Enclosed)",
        recommended_material_id="cf_nylon_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="300³ mm enclosed CoreXY volume for large studio monitors.",
    ),
    "voron_24_350": PrinterProfile(
        id="voron_24_350",
        name="Voron 2.4 (350mm)",
        brand="Voron Design",
        technology="fdm",
        bed_x_mm=350.0,
        bed_y_mm=350.0,
        bed_z_mm=350.0,
        media_spec="1.75mm Filament (High-Temp Chamber)",
        recommended_material_id="cf_nylon_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="350³ mm high-temp enclosed CoreXY ideal for ABS/ASA/PA12-CF full-size acoustic shells.",
    ),
    "elegoo_neptune4_max": PrinterProfile(
        id="elegoo_neptune4_max",
        name="Elegoo Neptune 4 Max",
        brand="Elegoo",
        technology="fdm",
        bed_x_mm=420.0,
        bed_y_mm=420.0,
        bed_z_mm=480.0,
        media_spec="1.75mm Filament (Giant Bed)",
        recommended_material_id="pla_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=12.0,
        notes="Massive 420×420×480 mm build volume fits complete 1-piece bookshelf & horn enclosures!",
    ),
    # --- ADDITIONAL POPULAR RESIN SLA / MSLA PRINTERS ---
    "anycubic_m7_pro": PrinterProfile(
        id="anycubic_m7_pro",
        name="Anycubic Photon Mono M7 Pro",
        brand="Anycubic",
        technology="sla_msla",
        bed_x_mm=223.0,
        bed_y_mm=126.0,
        bed_z_mm=230.0,
        media_spec="405nm UV Resin (10.1\" 14K Heated Vat)",
        recommended_material_id="sla_tough_abs_resin",
        overhang_limit_deg=50.0,
        min_wall_mm=6.0,
        notes="Heated 14K resin vat (223×126×230 mm) handles high-viscosity ceramic/engineering acoustic resins.",
    ),
    "elegoo_saturn4_ultra": PrinterProfile(
        id="elegoo_saturn4_ultra",
        name="Elegoo Saturn 4 Ultra (12K/16K)",
        brand="Elegoo",
        technology="sla_msla",
        bed_x_mm=218.8,
        bed_y_mm=122.8,
        bed_z_mm=220.0,
        media_spec="405nm UV Resin (10\" Tilt-Release)",
        recommended_material_id="sla_tough_abs_resin",
        overhang_limit_deg=50.0,
        min_wall_mm=6.0,
        notes="Fast tilt-release MSLA (218.8×122.8×220 mm) reduces peel force on hollow speaker walls.",
    ),
    "elegoo_jupiter_se": PrinterProfile(
        id="elegoo_jupiter_se",
        name="Elegoo Jupiter SE (Large Resin)",
        brand="Elegoo",
        technology="sla_msla",
        bed_x_mm=277.8,
        bed_y_mm=156.0,
        bed_z_mm=300.0,
        media_spec="405nm UV Resin (12.8\" 6K Mono)",
        recommended_material_id="sla_rigid_glass_resin",
        overhang_limit_deg=50.0,
        min_wall_mm=6.0,
        notes="Large 12.8\" resin build space (278×156×300 mm) prints full waveguide baffles & clamshell halves.",
    ),
    "phrozen_mega_8ks": PrinterProfile(
        id="phrozen_mega_8ks",
        name="Phrozen Sonic Mega 8K S",
        brand="Phrozen",
        technology="sla_msla",
        bed_x_mm=330.0,
        bed_y_mm=185.0,
        bed_z_mm=300.0,
        media_spec="405nm UV Resin (15\" Industrial MSLA)",
        recommended_material_id="sla_ceramic_10k_resin",
        overhang_limit_deg=50.0,
        min_wall_mm=7.0,
        notes="Industrial 15\" resin vat (330×185×300 mm) prints full monitor shells in 1–2 pieces.",
    ),
    "formlabs_form4": PrinterProfile(
        id="formlabs_form4",
        name="Formlabs Form 4",
        brand="Formlabs",
        technology="sla_msla",
        bed_x_mm=200.0,
        bed_y_mm=125.0,
        bed_z_mm=210.0,
        media_spec="405nm Engineering SLA (Rigid 10K / Tough 2000)",
        recommended_material_id="sla_ceramic_10k_resin",
        overhang_limit_deg=50.0,
        min_wall_mm=6.0,
        notes="Engineering SLA ecosystem (200×125×210 mm) with certified Rigid 4K / 10K & Tough 2000 acoustic resins.",
    ),
    "custom_printer": PrinterProfile(
        id="custom_printer",
        name="Custom 3D Printer (Manual X × Y × Z)",
        brand="Custom",
        technology="fdm",
        bed_x_mm=250.0,
        bed_y_mm=250.0,
        bed_z_mm=250.0,
        media_spec="User-Defined Dimensions",
        recommended_material_id="cf_nylon_3d",
        overhang_limit_deg=45.0,
        min_wall_mm=10.0,
        notes="Define any custom build space X (Width) × Y (Depth) × Z (Height) in millimeters.",
    ),
}


def get_printer(printer_id: str) -> PrinterProfile:
    return PRINTER_LIBRARY.get(printer_id, PRINTER_LIBRARY["prusa_i3_pro"])


def list_printers() -> list[dict[str, Any]]:
    return [asdict(p) for p in PRINTER_LIBRARY.values()]

"""Pydantic schemas for the Onshape-style Parametric Acoustic CAD & DFM Adaptation Studio."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class CadVariable(BaseModel):
    """Global parametric #variable driving CAD features and acoustic sync."""

    name: str = Field(..., description="Variable identifier without leading '#', e.g. wall_t")
    value: float
    unit: str = "mm"
    description: str = ""


class SketchEntity(BaseModel):
    """2D geometric entity inside a parametric sketch."""

    id: str
    kind: Literal["rect", "circle", "line", "spline", "arc"]
    points: list[list[float]] = Field(default_factory=list)  # [[x, y], ...] in mm
    radius_mm: Optional[float] = None
    width_mm: Optional[float] = None
    height_mm: Optional[float] = None
    construction: bool = False
    constrained: bool = True
    label: str = ""


class Sketch2D(BaseModel):
    """2D parametric sketch hosted on a datum plane."""

    id: str
    name: str
    plane: Literal["Front", "Top", "Right"] = "Front"
    entities: list[SketchEntity] = Field(default_factory=list)


FeatureKind = Literal[
    "origin",
    "datum_planes",
    "sketch",
    "sweep_tunnel",
    "loft_shell",
    "sculpt_deform",
    "extrude",
    "revolve",
    "shell",
    "driver_cutout",
    "fillet_chamfer",
    "rib_pattern",
    "boolean",
    "mirror",
]


class SculptModifiers(BaseModel):
    """Direct 3D drag/sculpt modifiers & box-conformal sound tunnel adaptation."""

    conform_tunnel_to_box: bool = Field(
        False,
        description="Adapt & constrain internal sound tunnel centerline and cross-sections to fit inside the outer box shape",
    )
    tunnel_fill_ratio: float = Field(0.84, ge=0.4, le=0.96, description="How tightly the adapted tunnel fills the inner box cavity")
    top_stretch_mm: float = Field(0.0, ge=-120.0, le=300.0, description="Drag top crown up/down (mm)")
    bottom_stretch_mm: float = Field(0.0, ge=-120.0, le=300.0, description="Drag bottom base down/up (mm)")
    width_stretch_mm: float = Field(0.0, ge=-80.0, le=200.0, description="Symmetric width pull (mm per side)")
    rear_pull_mm: float = Field(0.0, ge=-100.0, le=260.0, description="Drag rear spine backward/forward (mm)")
    belly_bulge_mm: float = Field(0.0, ge=-60.0, le=120.0, description="Mid-height organic outward bulge or inward pinch (mm)")
    top_taper_ratio: float = Field(1.0, ge=0.5, le=1.35, description="Crown width taper relative to base")
    baffle_slant_deg: float = Field(0.0, ge=-12.0, le=20.0, description="Direct baffle tilt-back slant (deg)")
    twist_deg: float = Field(0.0, ge=-25.0, le=25.0, description="Sculptural helical twist from base to crown (deg)")
    tunnel_bend_offset_mm: float = Field(0.0, ge=-80.0, le=120.0, description="Direct drag offset applied to internal sound tunnel bend/scale (mm)")


class CadFeature(BaseModel):
    """Single chronological feature in the Onshape-style Feature Tree."""

    id: str
    name: str
    kind: FeatureKind
    visible: bool = True
    suppressed: bool = False
    params: dict[str, Any] = Field(default_factory=dict)


ManufacturingProcess = Literal[
    "fdm_3d",
    "cnc_slices",
    "split_clamshell",
    "flatpack_wood",
    "mineral_cast",
    "cnc_5axis",
]


class ManufacturingProfile(BaseModel):
    """Real-world manufacturing machine & material limitations for DFM checks & auto-adaptation."""

    process: ManufacturingProcess = "fdm_3d"
    material_id: str = "cf_nylon_3d"

    # Universal Real-Life Assembly Hardware
    include_terminal_cutout: bool = True
    include_brass_inserts: bool = True
    auto_reshape_to_box: bool = True

    # 3D Printing (FDM / Resin SLA / MSLA)
    printer_id: str = "bambu_x1c"
    printer_technology: Literal["fdm", "sla_msla"] = "fdm"
    filament_diameter_mm: float = Field(1.75, ge=1.0, le=3.5)
    printer_bed_x_mm: float = Field(256.0, ge=50.0, le=1500.0)
    printer_bed_y_mm: float = Field(256.0, ge=50.0, le=1500.0)
    printer_bed_z_mm: float = Field(256.0, ge=50.0, le=1500.0)
    overhang_limit_deg: float = Field(45.0, ge=25.0, le=70.0)
    auto_adapt_bed: bool = True
    auto_teardrop_roof: bool = False
    wall_perimeters: int = Field(6, ge=2, le=20)
    infill_pct: int = Field(40, ge=10, le=100)

    # Split Clamshell (Left/Right or Front/Back Zero-Support Assembly)
    clamshell_axis: Literal["left_right", "front_back"] = "left_right"
    alignment_pin_diameter_mm: float = Field(6.0, ge=3.0, le=14.0)

    # CNC Stacked Slices (Laminated Wood / MDF)
    sheet_thickness_mm: float = Field(18.0, ge=6.0, le=40.0)
    sheet_width_mm: float = Field(1220.0, ge=300.0, le=3000.0)
    sheet_height_mm: float = Field(2440.0, ge=300.0, le=3500.0)
    endmill_diameter_mm: float = Field(6.0, ge=1.5, le=25.0)
    dowel_count: int = Field(4, ge=2, le=8)
    dowel_diameter_mm: float = Field(8.0, ge=3.0, le=20.0)
    min_glue_overlap_mm: float = Field(12.0, ge=4.0, le=35.0)
    auto_fillet_cnc_corners: bool = False
    explode_slices_pct: float = Field(0.0, ge=0.0, le=100.0)

    # Flat-Pack Woodworking
    kerf_width_mm: float = Field(3.2, ge=1.0, le=6.0)

    # Mineral / Resin Casting
    draft_angle_deg: float = Field(2.5, ge=0.5, le=15.0)
    min_cast_wall_mm: float = Field(14.0, ge=6.0, le=40.0)


class CadDocument(BaseModel):
    """Complete parametric CAD Part Studio document synced with a loudspeaker SystemDesign."""

    version: str = "v1.4"
    rollback_index: Optional[int] = None
    custom_outer_shell_id: Optional[str] = None
    custom_outer_shell_name: Optional[str] = None
    variables: list[CadVariable] = Field(default_factory=list)
    sketches: list[Sketch2D] = Field(default_factory=list)
    features: list[CadFeature] = Field(default_factory=list)
    sculpt: SculptModifiers = Field(default_factory=SculptModifiers)
    manufacturing: ManufacturingProfile = Field(default_factory=ManufacturingProfile)

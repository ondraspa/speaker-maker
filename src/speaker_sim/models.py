"""Pydantic v2 data models for drivers, enclosures, baffle geometry, crossovers, and results."""

from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator


class DriverTS(BaseModel):
    """Thiele-Small electro-mechanical parameters for a loudspeaker driver."""

    fs_hz: float = Field(40.0, gt=5.0, le=5000.0, description="Free-air resonance frequency (Hz)")
    qts: float = Field(0.38, gt=0.05, le=3.0, description="Total Q factor at Fs")
    qes: float = Field(0.42, gt=0.05, le=5.0, description="Electrical Q factor at Fs")
    qms: float = Field(4.0, gt=0.2, le=30.0, description="Mechanical Q factor at Fs")
    vas_l: float = Field(22.0, gt=0.01, le=2000.0, description="Equivalent compliance volume (liters)")
    sd_cm2: float = Field(135.0, gt=1.0, le=3000.0, description="Effective piston radiating area (cm^2)")
    xmax_mm: float = Field(6.0, gt=0.05, le=60.0, description="One-way linear excursion limit (mm)")
    re_ohm: float = Field(6.2, gt=0.5, le=64.0, description="Voice coil DC resistance (Ohms)")
    le_mh: float = Field(0.6, ge=0.0, le=20.0, description="Voice coil inductance (mH)")
    bl_tm: Optional[float] = Field(None, gt=0.1, description="Force factor Bl (T*m); auto-derived if omitted")
    mms_g: Optional[float] = Field(None, gt=0.05, description="Moving mass incl. air load (g); auto-derived if omitted")
    cms_mm_n: Optional[float] = Field(None, gt=0.001, description="Suspension compliance (mm/N); auto-derived if omitted")
    sensitivity_db: Optional[float] = Field(None, description="Optional override sensitivity @ 2.83V/1m (dB)")
    diameter_mm: float = Field(165.0, gt=15.0, le=600.0, description="Outer flange diameter (mm)")
    cutout_mm: float = Field(144.0, gt=10.0, le=560.0, description="Baffle cutout diameter (mm)")
    mounting_depth_mm: float = Field(72.0, gt=5.0, le=300.0, description="Rear magnet mounting depth (mm)")
    power_rms_w: float = Field(60.0, gt=2.0, le=5000.0, description="Continuous RMS thermal power rating (W)")
    manufacturer: str = Field("Generic", description="Driver manufacturer name")
    model_code: str = Field("", description="Exact manufacturer part / model number")
    cone_material: str = Field("", description="Diaphragm / cone material")

    @model_validator(mode="after")
    def _ensure_consistency(self) -> "DriverTS":
        # Keep Qts consistent with Qes and Qms if user didn't specify a custom override
        computed_qts = (self.qes * self.qms) / (self.qes + self.qms)
        if abs(self.qts - computed_qts) > 0.15:
            self.qts = round(computed_qts, 4)
        return self


class MeasuredCurve(BaseModel):
    """Parsed .FRD or .ZMA curve data."""

    frequencies_hz: list[float]
    magnitude: list[float]  # dB SPL for FRD, Ohms for ZMA
    phase_deg: list[float]
    source_name: str = ""
    phase_synthesized: bool = False


class EnclosureConfig(BaseModel):
    """Enclosure topology and geometric/acoustic parameters."""

    topology: Literal[
        "infinite_baffle",
        "sealed",
        "vented",
        "passive_radiator",
        "bandpass_4th",
        "bandpass_6th",
        "transmission_line",
        "tapered_tl",
        "mltl",
    ] = "vented"

    # Common enclosure volume & stuffing
    vb_l: float = Field(16.0, gt=0.1, le=2000.0, description="Net internal volume (liters)")
    fill_factor: float = Field(1.08, ge=1.0, le=1.25, description="Isothermal stuffing factor (1.0=empty, 1.2=heavy)")
    ql: float = Field(7.0, ge=2.0, le=50.0, description="Box leakage Q")
    qa: float = Field(15.0, ge=2.0, le=100.0, description="Box absorption Q")
    qp: float = Field(50.0, ge=5.0, le=200.0, description="Port/vent loss Q")

    # Sealed target alignment helper
    target_qtc: Optional[float] = Field(None, ge=0.5, le=1.5, description="Optional target Qtc for sealed auto-Vb")

    # Vented / Bass Reflex parameters
    fb_hz: float = Field(42.0, gt=10.0, le=200.0, description="Box tuning frequency (Hz)")
    port_type: Literal["circular", "slot"] = "circular"
    port_count: int = Field(1, ge=1, le=6)
    port_diameter_mm: float = Field(50.0, gt=10.0, le=300.0)
    port_width_mm: float = Field(180.0, gt=10.0, le=600.0)
    port_height_mm: float = Field(22.0, gt=5.0, le=200.0)
    port_length_mm: Optional[float] = Field(None, gt=10.0, le=1500.0, description="Optional explicit port length; auto-computed from Fb if None")
    port_end_correction: float = Field(0.732, ge=0.5, le=1.0, description="End correction factor (0.732 flanged/unflanged, 0.85 double-flanged)")

    # Passive Radiator parameters
    pr_sd_cm2: float = Field(160.0, gt=10.0, le=3000.0)
    pr_vas_l: float = Field(30.0, gt=0.5, le=2000.0)
    pr_fs_hz: float = Field(28.0, gt=8.0, le=120.0)
    pr_qmp: float = Field(5.0, gt=0.5, le=30.0)
    pr_mms_g: float = Field(45.0, gt=1.0, le=1000.0)
    pr_xmax_mm: float = Field(12.0, gt=1.0, le=80.0)
    pr_count: int = Field(1, ge=1, le=4)

    # Bandpass (4th & 6th order) parameters
    vf_l: float = Field(14.0, gt=0.5, le=1000.0, description="Front chamber volume (liters)")
    vr_l: float = Field(22.0, gt=0.5, le=1000.0, description="Rear chamber volume (liters)")
    fb_front_hz: float = Field(75.0, gt=20.0, le=300.0, description="Front chamber tuning (Hz)")
    fb_rear_hz: float = Field(35.0, gt=12.0, le=150.0, description="Rear chamber tuning (Hz, 6th order)")
    bp6_type: Literal["parallel", "series"] = "parallel"

    # Transmission Line (Forward, Tapered/Inverse-Horn, MLTL) parameters
    tl_length_m: float = Field(1.85, gt=0.2, le=6.0, description="Acoustic line length (m)")
    tl_throat_area_cm2: float = Field(270.0, gt=10.0, le=5000.0, description="Line cross-sectional area at closed/driver end (cm^2)")
    tl_mouth_area_cm2: float = Field(135.0, gt=5.0, le=5000.0, description="Line cross-sectional area at vent mouth (cm^2)")
    tl_taper_profile: Literal["linear", "exponential"] = "linear"
    tl_driver_offset_ratio: float = Field(0.0, ge=0.0, le=0.5, description="Driver distance from closed end / L (e.g. 0.0 or 0.2)")
    tl_stuffing_throat_kg_m3: float = Field(8.0, ge=0.0, le=40.0, description="Fibrous stuffing density at throat (kg/m^3)")
    tl_stuffing_mouth_kg_m3: float = Field(2.0, ge=0.0, le=40.0, description="Fibrous stuffing density at mouth (kg/m^3)")
    tl_segments: int = Field(40, ge=12, le=120)
    tl_folds: int = Field(2, ge=0, le=6, description="Number of internal 180-degree folds for CAD/cut-list")
    # MLTL end-port (used when topology == 'mltl')
    mltl_port_area_cm2: float = Field(35.0, gt=2.0, le=1000.0)
    mltl_port_length_mm: float = Field(100.0, gt=10.0, le=600.0)


class BaffleConfig(BaseModel):
    """Front baffle geometry and edge-rounding treatment."""

    width_mm: float = Field(220.0, gt=40.0, le=2000.0)
    height_mm: float = Field(380.0, gt=40.0, le=3000.0)
    depth_mm: float = Field(280.0, gt=40.0, le=2000.0)
    wall_thickness_mm: float = Field(18.0, gt=3.0, le=60.0)
    edge_treatment: Literal["sharp", "chamfer", "roundover"] = "roundover"
    edge_radius_mm: float = Field(19.0, ge=0.0, le=100.0, description="Round-over radius R or 45-deg chamfer width (mm)")
    diffraction_enabled: bool = True


class PassiveComponentOverrides(BaseModel):
    """Optional explicit passive component values for interactive schematic editing."""

    l1_mh: Optional[float] = Field(None, ge=0.0)
    c1_uf: Optional[float] = Field(None, ge=0.0)
    l2_mh: Optional[float] = Field(None, ge=0.0)
    c2_uf: Optional[float] = Field(None, ge=0.0)
    l1_dcr_ohm: float = Field(0.25, ge=0.0, le=10.0)
    l2_dcr_ohm: float = Field(0.35, ge=0.0, le=10.0)
    cap_esr_ohm: float = Field(0.02, ge=0.0, le=2.0)


class CrossoverConfig(BaseModel):
    """Per-driver passive or active DSP crossover and BSC network."""

    mode: Literal["none", "passive", "dsp"] = "passive"
    filter_type: Literal["fullrange", "lowpass", "highpass", "bandpass"] = "lowpass"
    alignment: Literal["bw1", "bw2", "lr2", "bessel2", "bw3", "lr4", "bw4"] = "lr2"
    fc_hz: float = Field(2200.0, gt=20.0, le=18000.0, description="Primary crossover frequency (Hz)")
    fc_high_hz: Optional[float] = Field(None, gt=40.0, le=18000.0, description="Upper cutoff for bandpass midrange (Hz)")
    nominal_z_ohm: float = Field(8.0, gt=1.0, le=32.0, description="Design load impedance for analytical formula init")
    snap_series: Literal["none", "e12", "e24"] = "none"

    # Passive component overrides (computed analytically if None)
    components: PassiveComponentOverrides = Field(default_factory=PassiveComponentOverrides)

    # Baffle-Step Compensation (BSC)
    bsc_enabled: bool = False
    bsc_r_ohm: float = Field(4.7, ge=0.1, le=50.0, description="Passive BSC parallel resistor (Ohms)")
    bsc_l_mh: float = Field(1.8, ge=0.05, le=20.0, description="Passive BSC parallel inductor (mH)")
    bsc_l_dcr_ohm: float = Field(0.25, ge=0.0, le=5.0)
    # Active DSP BSC shelf parameters
    dsp_bsc_f0_hz: float = Field(350.0, gt=30.0, le=2000.0)
    dsp_bsc_gain_db: float = Field(4.5, ge=-12.0, le=12.0)
    dsp_bsc_q: float = Field(0.707, ge=0.2, le=4.0)

    # Zobel (RC impedance linearization)
    zobel_enabled: bool = False
    zobel_r_ohm: Optional[float] = Field(None, gt=0.5, le=100.0)
    zobel_c_uf: Optional[float] = Field(None, gt=0.1, le=200.0)

    # LCR Cone-Breakup Notch Filter (series LCR shunted across driver)
    notch_enabled: bool = False
    notch_f0_hz: float = Field(4800.0, gt=100.0, le=19000.0)
    notch_depth_db: float = Field(8.0, ge=0.5, le=24.0)
    notch_q: float = Field(4.0, ge=0.5, le=20.0)
    notch_r_ohm: Optional[float] = Field(None, gt=0.1)
    notch_l_mh: Optional[float] = Field(None, gt=0.001)
    notch_c_uf: Optional[float] = Field(None, gt=0.01)

    # Resistive L-Pad Attenuator
    lpad_enabled: bool = False
    lpad_atten_db: float = Field(0.0, ge=0.0, le=24.0)
    lpad_r_series_ohm: Optional[float] = Field(None, ge=0.0)
    lpad_r_parallel_ohm: Optional[float] = Field(None, gt=0.1)

    # Active DSP gain & delay
    dsp_gain_db: float = Field(0.0, ge=-24.0, le=12.0)
    dsp_delay_ms: float = Field(0.0, ge=0.0, le=10.0)


class DriverConfig(BaseModel):
    """Complete configuration for one driver way (Subwoofer, Woofer, Midrange, or Tweeter)."""

    id: str = "woofer"
    name: str = "6.5\" Midwoofer"
    role: Literal["subwoofer", "woofer", "midrange", "tweeter"] = "woofer"
    enabled: bool = True

    # Position on front baffle (mm from bottom-left corner)
    baffle_x_mm: float = Field(110.0, ge=0.0)
    baffle_y_mm: float = Field(165.0, ge=0.0)
    # Acoustic depth offset (mm behind baffle plane, positive = deeper voice coil)
    z_offset_mm: float = Field(14.0, ge=-50.0, le=150.0)
    inverted_polarity: bool = False

    ts: DriverTS = Field(default_factory=DriverTS)
    enclosure: EnclosureConfig = Field(default_factory=EnclosureConfig)
    crossover: CrossoverConfig = Field(default_factory=CrossoverConfig)

    # Optional measured .FRD / .ZMA and hybrid stitching settings
    frd: Optional[MeasuredCurve] = None
    zma: Optional[MeasuredCurve] = None
    hybrid_stitch_enabled: bool = True
    stitch_low_hz: float = Field(200.0, gt=20.0, le=2000.0)
    stitch_high_hz: float = Field(400.0, gt=30.0, le=5000.0)


InternalArchitecture = Literal[
    "auto",
    "sealed_box",
    "vented_reflex",
    "passive_radiator",
    "bandpass_dual",
    "folded_tl_baffle",
    "folded_horn",
    "horn_waveguide",
    "organic_tunnel",
]

HornFlareType = Literal[
    "exponential",
    "hyperbolic",
    "tractrix",
    "conical",
    "reverse_horn",
]


class OrganicChamberConfig(BaseModel):
    """Parametric 3D cabinet & internal acoustic architecture configuration (ordinary & organic approaches)."""

    enabled: bool = True
    internal_architecture: InternalArchitecture = Field(
        "auto",
        description="Internal 3D CAD construction approach: ordinary sealed/vented/PR/bandpass/planar-TL/horn or organic tunnel",
    )
    shape_family: Literal[
        "nautilus_spiral",
        "organic_serpentine",
        "teardrop_cavity",
        "folded_taper",
        "freeform_spline",
    ] = "nautilus_spiral"
    shell_style: Literal[
        "rectangular",
        "chamfered_monitor",
        "slanted_time_aligned",
        "trapezoid_pa",
        "curved_arch",
        "teardrop_lute",
        "faceted_polyhedron",
        "organic_loft",
        "nautilus_conformal",
        "curved_box",
    ] = "organic_loft"
    rear_taper_ratio: float = Field(0.62, ge=0.3, le=1.0, description="Rear width/height taper ratio for lute/teardrop/faceted boxes")
    baffle_slant_deg: float = Field(6.0, ge=0.0, le=20.0, description="Front baffle tilt-back angle for physical time alignment (deg)")
    material_id: str = Field("birch_ply", description="Cabinet/tunnel material ID from MATERIAL_LIBRARY")
    wall_thickness_mm: float = Field(14.0, ge=2.0, le=60.0)
    tunnel_length_m: float = Field(1.65, ge=0.10, le=4.5)
    # 6 normalized spline control radii (mm) from throat (driver end) to mouth (vent end)
    control_radii_mm: list[float] = Field(
        default_factory=lambda: [92.0, 82.0, 72.0, 62.0, 54.0, 48.0],
        min_length=4,
        max_length=12,
    )
    cross_section_aspect: float = Field(1.0, ge=0.4, le=4.0, description="Elliptical height/width ratio (1.0=circular)")
    spiral_turns: float = Field(1.25, ge=0.25, le=2.5, description="Turns for Nautilus spiral or bends for serpentine")
    bend_amplitude_mm: float = Field(85.0, ge=10.0, le=300.0)
    helix_pitch_mm: float = Field(0.0, ge=0.0, le=350.0, description="Lateral 3D helical step per turn to prevent coil self-intersection")
    custom_centerline_mm: Optional[list[list[float]]] = Field(
        None,
        description="Optional exact de-intersected 3D centerline points [[x,y,z], ...] in mm produced by the Unfold or Horn Fitter solver",
    )
    # Defined-Length Acoustic Horn Channel Parameters
    horn_length_m: float = Field(1.45, ge=0.20, le=5.0, description="Target folded horn channel acoustic path length (m)")
    horn_flare_type: HornFlareType = Field("exponential", description="Horn expansion flare profile law")
    horn_throat_ratio: float = Field(0.65, ge=0.25, le=2.0, description="Horn throat area / driver Sd compression ratio")
    horn_mouth_ratio: float = Field(2.60, ge=0.40, le=8.0, description="Horn mouth area / driver Sd expansion ratio")
    horn_mouth_location: Literal["front_bottom", "rear_bottom"] = "front_bottom"
    driver_offset_ratio: float = Field(0.15, ge=0.0, le=0.45)
    stuffing_throat_kg_m3: float = Field(9.0, ge=0.0, le=35.0)
    stuffing_mouth_kg_m3: float = Field(2.0, ge=0.0, le=35.0)
    bracing_count: int = Field(2, ge=0, le=12, description="Internal structural braces / ribs")
    mesh_axial_steps: int = Field(48, ge=16, le=96)
    mesh_radial_steps: int = Field(24, ge=12, le=48)


SpeakerType = Literal[
    "studio_nearfield",
    "hifi_bookshelf",
    "floorstanding_tower",
    "subwoofer",
    "desktop_compact",
    "in_wall_architectural",
    "pa_high_efficiency",
]

PlacementPreset = Literal[
    "anechoic_free_field",
    "bookshelf_stands",
    "near_wall_desk",
    "corner_loaded",
    "in_wall_flush",
    "on_shelf_bookshelf",
    "car_door_cabin",
    "outdoor_open_air",
]


class RoomPlacementConfig(BaseModel):
    """Acoustic environment & physical placement of the loudspeaker inside a room/space."""

    enabled: bool = True
    preset: PlacementPreset = "bookshelf_stands"
    distance_front_wall_m: float = Field(0.55, ge=0.0, le=4.0, description="Distance from speaker front/rear to wall behind it (m)")
    distance_side_wall_m: float = Field(0.85, ge=0.05, le=5.0, description="Distance to nearest side wall (m)")
    height_above_floor_m: float = Field(0.90, ge=0.05, le=2.5, description="Primary woofer height above floor or desk (m)")
    listening_distance_m: float = Field(2.2, ge=0.4, le=10.0, description="Listener distance on axis (m)")
    wall_absorption: float = Field(0.18, ge=0.02, le=0.85, description="Average boundary absorption coefficient (0.15=drywall, 0.55=treated)")
    room_width_m: float = Field(4.2, ge=1.5, le=20.0)
    room_length_m: float = Field(5.4, ge=1.8, le=25.0)
    room_height_m: float = Field(2.65, ge=1.8, le=8.0)


class SystemDesign(BaseModel):
    """Top-level multi-way loudspeaker system configuration (up to 4 drivers)."""

    name: str = "Reference 2-Way Bookshelf"
    speaker_type: SpeakerType = "hifi_bookshelf"
    input_voltage_v: float = Field(2.83, gt=0.1, le=200.0, description="Reference voltage for SPL (2.83V = 1W @ 8 Ohm)")
    input_power_w: float = Field(50.0, gt=0.1, le=5000.0, description="Power level for excursion & port velocity checks (Watts)")
    sample_rate_hz: int = Field(48000, ge=44100, le=192000, description="DSP sample rate for biquad export")
    baffle: BaffleConfig = Field(default_factory=BaffleConfig)
    chamber: OrganicChamberConfig = Field(default_factory=OrganicChamberConfig)
    placement: RoomPlacementConfig = Field(default_factory=RoomPlacementConfig)
    drivers: list[DriverConfig] = Field(default_factory=list, min_length=1, max_length=4)


class OrganicShapeOptimizationRequest(BaseModel):
    """Reverse-topology organic sound tunnel shape generator request."""

    design: SystemDesign
    driver_index: int = 0
    target_f3_hz: float = Field(42.0, gt=18.0, le=140.0)
    max_weight_kg: float = Field(12.0, gt=1.0, le=200.0)
    max_volume_l: float = Field(38.0, gt=2.0, le=400.0)
    max_length_m: float = Field(2.4, gt=0.4, le=4.5)
    shape_family: Literal[
        "nautilus_spiral",
        "organic_serpentine",
        "teardrop_cavity",
        "folded_taper",
        "freeform_spline",
    ] = "nautilus_spiral"
    max_iter: int = Field(35, ge=10, le=150)
    seed: int = 42


class TlOptimizationRequest(BaseModel):
    """Parameters for Inverse Transmission Line optimization."""

    design: SystemDesign
    driver_index: int = 0
    target_f3_hz: float = Field(38.0, gt=15.0, le=120.0)
    max_volume_l: float = Field(50.0, gt=2.0, le=500.0)
    max_length_m: float = Field(2.8, gt=0.5, le=5.0)
    max_iter: int = Field(45, ge=10, le=200)
    seed: int = 42


class CrossoverOptimizationRequest(BaseModel):
    """Parameters for automatic passive/DSP crossover & BSC optimization."""

    design: SystemDesign
    target_crossover_hz: Optional[float] = None
    optimize_bsc: bool = True
    snap_series: Literal["none", "e12", "e24"] = "e24"
    max_iter: int = Field(60, ge=10, le=300)

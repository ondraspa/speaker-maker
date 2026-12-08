export interface DriverTS {
  fs_hz: number;
  qts: number;
  qes: number;
  qms: number;
  vas_l: number;
  sd_cm2: number;
  xmax_mm: number;
  re_ohm: number;
  le_mh: number;
  bl_tm?: number | null;
  mms_g?: number | null;
  cms_mm_n?: number | null;
  sensitivity_db?: number | null;
  diameter_mm: number;
  cutout_mm: number;
  mounting_depth_mm?: number;
  power_rms_w?: number;
  manufacturer?: string;
  model_code?: string;
  cone_material?: string;
}

export interface DriverCatalogItem {
  id: string;
  builtin?: boolean;
  manufacturer?: string;
  model?: string;
  name: string;
  role: "subwoofer" | "woofer" | "midrange" | "tweeter";
  cone_material?: string;
  recommended_enclosure?: string;
  ts: DriverTS;
}

export type SpeakerType =
  | "studio_nearfield"
  | "hifi_bookshelf"
  | "floorstanding_tower"
  | "subwoofer"
  | "desktop_compact"
  | "in_wall_architectural"
  | "pa_high_efficiency";

export type PlacementPreset =
  | "anechoic_free_field"
  | "bookshelf_stands"
  | "near_wall_desk"
  | "corner_loaded"
  | "in_wall_flush"
  | "on_shelf_bookshelf"
  | "car_door_cabin"
  | "outdoor_open_air";

export interface RoomPlacementConfig {
  enabled: boolean;
  preset: PlacementPreset;
  distance_front_wall_m: number;
  distance_side_wall_m: number;
  height_above_floor_m: number;
  listening_distance_m: number;
  wall_absorption: number;
  room_width_m: number;
  room_length_m: number;
  room_height_m: number;
}

export interface MeasuredCurve {
  frequencies_hz: number[];
  magnitude: number[];
  phase_deg: number[];
  source_name: string;
  phase_synthesized: boolean;
}

export type EnclosureTopology =
  | "infinite_baffle"
  | "sealed"
  | "vented"
  | "passive_radiator"
  | "bandpass_4th"
  | "bandpass_6th"
  | "transmission_line"
  | "tapered_tl"
  | "mltl";

export interface EnclosureConfig {
  topology: EnclosureTopology;
  vb_l: number;
  fill_factor: number;
  ql: number;
  qa: number;
  qp: number;
  target_qtc?: number | null;
  fb_hz: number;
  port_type: "circular" | "slot";
  port_count: number;
  port_diameter_mm: number;
  port_width_mm: number;
  port_height_mm: number;
  port_length_mm?: number | null;
  port_end_correction: number;
  pr_sd_cm2: number;
  pr_vas_l: number;
  pr_fs_hz: number;
  pr_qmp: number;
  pr_mms_g: number;
  pr_xmax_mm: number;
  pr_count: number;
  vf_l: number;
  vr_l: number;
  fb_front_hz: number;
  fb_rear_hz: number;
  bp6_type: "parallel" | "series";
  tl_length_m: number;
  tl_throat_area_cm2: number;
  tl_mouth_area_cm2: number;
  tl_taper_profile: "linear" | "exponential";
  tl_driver_offset_ratio: number;
  tl_stuffing_throat_kg_m3: number;
  tl_stuffing_mouth_kg_m3: number;
  tl_segments: number;
  tl_folds: number;
  mltl_port_area_cm2: number;
  mltl_port_length_mm: number;
}

export interface BaffleConfig {
  width_mm: number;
  height_mm: number;
  depth_mm: number;
  wall_thickness_mm: number;
  edge_treatment: "sharp" | "chamfer" | "roundover";
  edge_radius_mm: number;
  diffraction_enabled: boolean;
}

export interface PassiveComponentOverrides {
  l1_mh?: number | null;
  c1_uf?: number | null;
  l2_mh?: number | null;
  c2_uf?: number | null;
  l1_dcr_ohm: number;
  l2_dcr_ohm: number;
  cap_esr_ohm: number;
}

export interface CrossoverConfig {
  mode: "none" | "passive" | "dsp";
  filter_type: "fullrange" | "lowpass" | "highpass" | "bandpass";
  alignment: "bw1" | "bw2" | "lr2" | "bessel2" | "bw3" | "lr4" | "bw4";
  fc_hz: number;
  fc_high_hz?: number | null;
  nominal_z_ohm: number;
  snap_series: "none" | "e12" | "e24";
  components: PassiveComponentOverrides;
  bsc_enabled: boolean;
  bsc_r_ohm: number;
  bsc_l_mh: number;
  bsc_l_dcr_ohm: number;
  dsp_bsc_f0_hz: number;
  dsp_bsc_gain_db: number;
  dsp_bsc_q: number;
  zobel_enabled: boolean;
  zobel_r_ohm?: number | null;
  zobel_c_uf?: number | null;
  notch_enabled: boolean;
  notch_f0_hz: number;
  notch_depth_db: number;
  notch_q: number;
  notch_r_ohm?: number | null;
  notch_l_mh?: number | null;
  notch_c_uf?: number | null;
  lpad_enabled: boolean;
  lpad_atten_db: number;
  lpad_r_series_ohm?: number | null;
  lpad_r_parallel_ohm?: number | null;
  dsp_gain_db: number;
  dsp_delay_ms: number;
}

export interface DriverConfig {
  id: string;
  name: string;
  role: "subwoofer" | "woofer" | "midrange" | "tweeter";
  enabled: boolean;
  baffle_x_mm: number;
  baffle_y_mm: number;
  z_offset_mm: number;
  inverted_polarity: boolean;
  ts: DriverTS;
  enclosure: EnclosureConfig;
  crossover: CrossoverConfig;
  frd?: MeasuredCurve | null;
  zma?: MeasuredCurve | null;
  hybrid_stitch_enabled: boolean;
  stitch_low_hz: number;
  stitch_high_hz: number;
}

export type InternalArchitecture =
  | "auto"
  | "sealed_box"
  | "vented_reflex"
  | "passive_radiator"
  | "bandpass_dual"
  | "folded_tl_baffle"
  | "horn_waveguide"
  | "folded_horn"
  | "organic_tunnel";

export type HornFlareType = "exponential" | "hyperbolic" | "tractrix" | "conical" | "reverse_horn";

export interface SpeakerPresetItem {
  id: string;
  name: string;
  category?: string;
  frequency_band?: "sub_bass" | "bass_midbass" | "midrange" | "high_tweeter" | "full_range" | "organic_sculptural";
  band_label?: string;
  approach?: string;
  is_organic?: boolean;
  summary?: string;
  design: SystemDesign;
}

export interface OrganicChamberConfig {
  enabled: boolean;
  internal_architecture?: InternalArchitecture;
  shape_family:
    | "nautilus_spiral"
    | "organic_serpentine"
    | "teardrop_cavity"
    | "folded_taper"
    | "freeform_spline";
  shell_style:
    | "rectangular"
    | "chamfered_monitor"
    | "trapezoid_pa"
    | "slanted_time_aligned"
    | "curved_arch"
    | "teardrop_lute"
    | "faceted_polyhedron"
    | "organic_loft"
    | "nautilus_conformal"
    | "curved_box";
  rear_taper_ratio?: number;
  baffle_slant_deg?: number;
  material_id: string;
  wall_thickness_mm: number;
  tunnel_length_m: number;
  horn_length_m?: number;
  horn_flare_type?: HornFlareType;
  horn_throat_ratio?: number;
  horn_mouth_ratio?: number;
  horn_mouth_location?: "front_bottom" | "rear_bottom";
  control_radii_mm: number[];
  cross_section_aspect: number;
  spiral_turns: number;
  bend_amplitude_mm: number;
  driver_offset_ratio: number;
  stuffing_throat_kg_m3: number;
  stuffing_mouth_kg_m3: number;
  bracing_count: number;
  mesh_axial_steps: number;
  mesh_radial_steps: number;
}

export interface MaterialSpec {
  id: string;
  name: string;
  category: string;
  density_kg_m3: number;
  youngs_modulus_gpa: number;
  poisson_ratio: number;
  loss_factor_eta: number;
  printable_3d: boolean;
  notes: string;
}

export interface DiagnosticIssue {
  id: string;
  severity: "critical" | "warning" | "info";
  category: string;
  frequency_hz: number;
  magnitude: string;
  title: string;
  detail: string;
  recommendation: string;
}

export interface Model3DResult {
  tunnel_mesh: {
    vertices_mm: number[][];
    faces: number[][];
    vertex_u: number[];
  };
  shell_mesh: {
    vertices_mm: number[][];
    faces: number[][];
  };
  bounding_box_mm: {
    width_mm: number;
    height_mm: number;
    depth_mm: number;
  };
  pressure_field: {
    field_freqs_hz: number[];
    axial_u: number[];
    pressure_field_norm: number[][];
    tunnel_spl_db: number[];
    radii_mm: number[];
    areas_cm2: number[];
    tunnel_volume_l: number;
    tunnel_surface_m2: number;
  };
  structure: {
    material: MaterialSpec;
    wall_thickness_mm: number;
    shell_style: string;
    weight_breakdown_kg: {
      shell_kg: number;
      internal_tunnel_kg: number;
      bracing_kg: number;
      stuffing_kg: number;
      drivers_kg: number;
      total_kg: number;
    };
    surface_area_m2: number;
    wall_modes: Array<{
      panel: string;
      mode_11_hz: number;
      mode_12_hz: number;
      damping_q: number;
      severity: string;
    }>;
    lowest_wall_mode_hz: number;
  };
}

export interface SystemDesign {
  name: string;
  speaker_type?: SpeakerType;
  input_voltage_v: number;
  input_power_w: number;
  sample_rate_hz: number;
  baffle: BaffleConfig;
  chamber: OrganicChamberConfig;
  placement?: RoomPlacementConfig;
  drivers: DriverConfig[];
}

export interface DriverSimResult {
  id: string;
  name: string;
  role: string;
  spl_db: number[];
  phase_deg: number[];
  impedance_mag_ohm: number[];
  impedance_phase_deg: number[];
  excursion_mm: number[];
  xmax_mm: number;
  xmax_exceeded: boolean;
  max_excursion_mm: number;
  port_velocity_ms: number[];
  max_port_velocity_ms: number;
  chuffing_warning: boolean;
  pr_excursion_mm?: number[] | null;
  enclosure_metrics: Record<string, unknown>;
  crossover_components: Record<string, unknown>;
  stitch_offset_db: number;
}

export interface SimulationResult {
  name: string;
  speaker_type?: SpeakerType;
  frequencies_hz: number[];
  system: {
    spl_db: number[];
    in_room_spl_db?: number[];
    phase_deg: number[];
    group_delay_ms?: number[];
    inverted_null_spl_db: number[];
    impedance_mag_ohm: number[];
    impedance_phase_deg: number[];
    epdr_ohm: number[];
    time_ms: number[];
    impulse_response: number[];
    step_response: number[];
    spinorama?: {
      on_axis_db: number[];
      listening_window_db: number[];
      sound_power_db: number[];
      directivity_index_db: number[];
    } | null;
  };
  room_placement?: {
    enabled: boolean;
    preset: PlacementPreset;
    boundary_transfer_db: number[];
    sbir_notches: Array<{ boundary: string; frequency_hz: number; distance_m: number }>;
    room_axial_modes_hz: Record<string, number>;
    rear_clearance_mm: number;
    lf_boundary_gain_db: number;
  };
  diffraction: {
    driver_id: string;
    f_step_hz: number;
    raw_diffraction_db: number[];
    bsc_transfer_db: number[];
    compensated_diffraction_db: number[];
    horizontal_polar_db: Record<string, number[]>;
    vertical_polar_db: Record<string, number[]>;
  } | null;
  drivers: DriverSimResult[];
  summary: {
    reference_spl_db: number;
    f3_hz: number | null;
    in_room_f3_hz?: number | null;
    f6_hz: number | null;
    f10_hz: number | null;
    lf_boundary_gain_db?: number;
    speaker_type?: SpeakerType;
    placement_preset?: PlacementPreset;
    min_impedance_ohm: number;
    min_impedance_hz: number;
    epdr_min_ohm: number;
    epdr_min_hz: number;
    crossover_null_depth_db: number | null;
    max_excursion_mm: number;
    any_xmax_exceeded: boolean;
    max_port_velocity_ms: number;
    any_chuffing_warning: boolean;
    input_voltage_v: number;
    input_power_w: number;
  };
  bom?: Array<{ way: string; block: string; part: string; value: string; spec: string }>;
  cutlist?: Array<{ panel: string; qty: number; width_mm: number; height_mm: number; thickness_mm: number; notes: string }>;
  model3d?: Model3DResult;
  diagnostics?: {
    health_score: number;
    critical_count: number;
    warning_count: number;
    issues: DiagnosticIssue[];
  };
}

export interface ConfigOverlay {
  id: string;
  label: string;
  color: string;
  visible: boolean;
  result: SimulationResult;
}

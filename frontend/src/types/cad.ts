export interface CadVariable {
  name: string;
  value: number;
  unit: string;
  description: string;
}

export interface SketchEntity {
  id: string;
  kind: "rect" | "circle" | "line" | "spline" | "arc";
  points: number[][];
  radius_mm?: number | null;
  width_mm?: number | null;
  height_mm?: number | null;
  construction: boolean;
  constrained: boolean;
  label: string;
}

export interface Sketch2D {
  id: string;
  name: string;
  plane: "Front" | "Top" | "Right";
  entities: SketchEntity[];
}

export type FeatureKind =
  | "origin"
  | "datum_planes"
  | "sketch"
  | "sweep_tunnel"
  | "loft_shell"
  | "sculpt_deform"
  | "extrude"
  | "revolve"
  | "shell"
  | "driver_cutout"
  | "fillet_chamfer"
  | "rib_pattern"
  | "boolean"
  | "mirror";

export interface SculptModifiers {
  conform_tunnel_to_box: boolean;
  tunnel_fill_ratio: number;
  top_stretch_mm: number;
  bottom_stretch_mm: number;
  width_stretch_mm: number;
  rear_pull_mm: number;
  belly_bulge_mm: number;
  top_taper_ratio: number;
  baffle_slant_deg: number;
  twist_deg: number;
  tunnel_bend_offset_mm: number;
}

export interface Handle3D {
  id: string;
  label: string;
  axis: "x" | "y" | "z";
  sign: 1 | -1;
  pos_mm: [number, number, number];
  value: number;
  unit: string;
  color: string;
}

export interface CadFeature {
  id: string;
  name: string;
  kind: FeatureKind;
  visible: boolean;
  suppressed: boolean;
  params: Record<string, unknown>;
}

export type ManufacturingProcess =
  | "fdm_3d"
  | "cnc_slices"
  | "split_clamshell"
  | "flatpack_wood"
  | "mineral_cast"
  | "cnc_5axis";

export interface PrinterProfile {
  id: string;
  name: string;
  brand: string;
  technology: "fdm" | "sla_msla";
  bed_x_mm: number;
  bed_y_mm: number;
  bed_z_mm: number;
  media_spec: string;
  recommended_material_id: string;
  overhang_limit_deg: number;
  min_wall_mm: number;
  notes: string;
}

export interface ImportedShellMeta {
  shell_id: string;
  name: string;
  filename: string;
  width_mm: number;
  height_mm: number;
  depth_mm: number;
  gross_volume_l: number;
  triangles: number;
  watertight: boolean;
  notes: string[];
}

export interface HornFitReport {
  fits_target_length: boolean;
  driver_fits_baffle: boolean;
  driver_name: string;
  driver_diameter_mm: number;
  driver_cutout_mm: number;
  target_length_m: number;
  achieved_length_m: number;
  max_achievable_length_m: number;
  fit_ratio_pct: number;
  flare_type: string;
  mouth_location: string;
  horn_cutoff_hz: number;
  estimated_f3_hz: number;
  throat_cm2: number;
  mouth_cm2: number;
  horn_volume_l: number;
  fold_passes: number;
  x_layers: number;
  aspect_ratio: number;
  self_intersections: number;
  bend_kinks: number;
  box_source: string;
  box_dimensions_mm: [number, number, number];
  expanded_notes: string[];
  message: string;
}

export interface ManufacturingProfile {
  process: ManufacturingProcess;
  material_id: string;
  include_terminal_cutout: boolean;
  include_brass_inserts: boolean;
  auto_reshape_to_box: boolean;
  printer_id?: string;
  printer_technology?: "fdm" | "sla_msla";
  filament_diameter_mm?: number;
  printer_bed_x_mm: number;
  printer_bed_y_mm: number;
  printer_bed_z_mm: number;
  overhang_limit_deg: number;
  auto_adapt_bed: boolean;
  auto_teardrop_roof: boolean;
  wall_perimeters: number;
  infill_pct: number;
  clamshell_axis: "left_right" | "front_back";
  alignment_pin_diameter_mm: number;
  sheet_thickness_mm: number;
  sheet_width_mm: number;
  sheet_height_mm: number;
  endmill_diameter_mm: number;
  dowel_count: number;
  dowel_diameter_mm: number;
  min_glue_overlap_mm: number;
  auto_fillet_cnc_corners: boolean;
  explode_slices_pct: number;
  kerf_width_mm: number;
  draft_angle_deg: number;
  min_cast_wall_mm: number;
}

export interface CadDocument {
  version: string;
  rollback_index: number | null;
  custom_outer_shell_id?: string | null;
  custom_outer_shell_name?: string | null;
  variables: CadVariable[];
  sketches: Sketch2D[];
  features: CadFeature[];
  sculpt: SculptModifiers;
  manufacturing: ManufacturingProfile;
}

export interface CadPartMeta {
  id: string;
  name: string;
  material: string;
  volume_cm3: number;
  mass_kg: number;
  watertight: boolean;
  visible: boolean;
}

export interface CncSlice3D {
  slice_index: number;
  y_center_mm: number;
  has_warning: boolean;
  vertices_mm: number[][];
  faces: number[][];
}

export interface PlacedSlice2D {
  slice_index: number;
  sheet: number;
  outer_xy: number[][];
  holes_xy: number[][][];
  dowels_xy: number[][];
  center_xy: number[];
  has_corner_warning: boolean;
}

export interface AssemblyPart3D {
  id: string;
  name: string;
  color: string;
  explode_dir: [number, number, number];
  bbox_mm: [number, number, number];
  vertices_mm: number[][];
  faces: number[][];
}

export interface AssemblyPin3D {
  pos_mm: [number, number, number];
  axis: "x" | "y" | "z";
  radius_mm: number;
  length_mm: number;
}

export interface WorkshopBuildPlan {
  process_name: string;
  estimated_cost_usd: number;
  estimated_time: string;
  damping_wool_g: number;
  hardware_bom: Array<{ item: string; spec: string }>;
  workshop_steps: string[];
}

export interface DfmReport {
  process: ManufacturingProcess;
  overall_status: "PASS" | "WARN";
  warning_count: number;
  bed_segments: number;
  checks: Array<{
    id: string;
    status: "PASS" | "WARN";
    title: string;
    action: string | null;
  }>;
  cnc_slices: {
    slice_count: number;
    sheet_thickness_mm: number;
    max_stair_step_mm?: number;
    min_glue_overlap_mm?: number;
    tight_corner_slices: number[];
    dowel_positions_xz: number[][];
    dowel_y_range_mm: number[];
    nesting: {
      sheet_width_mm: number;
      sheet_height_mm: number;
      sheets_required: number;
      sheet_usage_pct: number;
      placed_slices: PlacedSlice2D[];
    };
    slices_3d: CncSlice3D[];
  } | null;
  assembly_parts_3d?: {
    kind: string;
    part_count: number;
    parts: AssemblyPart3D[];
    pins: AssemblyPin3D[];
    bed_mm: [number, number, number] | null;
  } | null;
  build_plan?: WorkshopBuildPlan;
}

export interface SoundwayCollisionMarker {
  kind: "self_intersection" | "thin_septum" | "bend_kink" | "magnet_collision" | "shell_breach";
  severity: "critical" | "warning";
  pos_mm: [number, number, number];
  label: string;
}

export interface SoundwayCheck {
  status: "PASS" | "WARN" | "FAIL";
  self_intersection_count: number;
  max_penetration_mm: number;
  thin_septum_count: number;
  min_septum_clearance_mm: number | null;
  bend_kink_count: number;
  min_bend_ratio: number;
  shell_breach_count: number;
  magnet_collision_count: number;
  physical_arc_length_m: number;
  acoustic_short_circuit: boolean;
  nominal_qw_hz: number;
  corrupted_qw_hz: number;
  collision_markers_3d: SoundwayCollisionMarker[];
}

export interface CadEvaluationPayload {
  shell_mesh: {
    vertices_mm: number[][];
    faces: number[][];
    overhang_deg: number[];
    draft_deg: number[];
  };
  tunnel_mesh: {
    vertices_mm: number[][];
    faces: number[][];
    vertex_u: number[];
  };
  parts: CadPartMeta[];
  handles_3d?: Handle3D[];
  soundway_check?: SoundwayCheck;
  acoustic_sync?: {
    baffle_width_mm: number;
    baffle_height_mm: number;
    baffle_depth_mm: number;
    internal_cavity_l: number;
    adapted_tunnel_length_m: number;
    adapted_throat_cm2: number;
    adapted_mouth_cm2: number;
    conform_active: boolean;
  };
  bounding_box_mm: { width_mm: number; height_mm: number; depth_mm: number };
  exact_metrics: {
    watertight: boolean;
    internal_architecture?: string;
    custom_outer_shell_active?: boolean;
    custom_outer_shell_name?: string | null;
    solid_volume_cm3: number;
    internal_tunnel_volume_l: number;
    internal_cavity_volume_l?: number;
    adapted_tunnel_length_m?: number;
    conform_tunnel_to_box?: boolean;
    surface_area_m2: number;
    fillet_radius_mm: number;
    wall_thickness_mm: number;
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
    material: {
      id: string;
      name: string;
      density_kg_m3: number;
      youngs_modulus_gpa: number;
      loss_factor_eta: number;
    };
    weight_breakdown_kg: {
      shell_kg: number;
      internal_tunnel_kg: number;
      bracing_kg: number;
      stuffing_kg: number;
      drivers_kg: number;
      total_kg: number;
    };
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

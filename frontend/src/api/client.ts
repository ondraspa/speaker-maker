import type {
  DriverCatalogItem,
  HornFlareType,
  MaterialSpec,
  MeasuredCurve,
  OrganicChamberConfig,
  SimulationResult,
  SpeakerPresetItem,
  SystemDesign,
} from "../types/acoustic";
import type {
  CadDocument,
  CadEvaluationPayload,
  DfmReport,
  HornFitReport,
  ImportedShellMeta,
  PrinterProfile,
} from "../types/cad";

const API_BASE = "";

async function jsonPost<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}${url}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`API error (${res.status}): ${detail}`);
  }
  return res.json() as Promise<T>;
}

export async function fetchDefaultDesign(): Promise<SystemDesign> {
  const res = await fetch(`${API_BASE}/api/default-design`);
  if (!res.ok) throw new Error("Failed to load default design");
  return res.json() as Promise<SystemDesign>;
}

export async function fetchPresetDrivers(): Promise<DriverCatalogItem[]> {
  const res = await fetch(`${API_BASE}/api/drivers`);
  if (!res.ok) throw new Error("Failed to load drivers");
  return res.json();
}

export async function fetchPlacementPresets(): Promise<
  Record<
    string,
    {
      label: string;
      description: string;
      distance_front_wall_m: number;
      distance_side_wall_m: number;
      height_above_floor_m: number;
      listening_distance_m: number;
      wall_absorption: number;
    }
  >
> {
  const res = await fetch(`${API_BASE}/api/placement-presets`);
  if (!res.ok) throw new Error("Failed to load placement presets");
  return res.json();
}

export async function fetchSpeakerTypes(): Promise<
  Record<
    string,
    {
      label: string;
      target_f3_hz: number;
      max_ripple_db: number;
      default_placement: string;
      description: string;
    }
  >
> {
  const res = await fetch(`${API_BASE}/api/speaker-types`);
  if (!res.ok) throw new Error("Failed to load speaker types");
  return res.json();
}

export async function fetchMaterials(): Promise<MaterialSpec[]> {
  const res = await fetch(`${API_BASE}/api/materials`);
  if (!res.ok) throw new Error("Failed to load materials");
  return res.json();
}

export async function fetchTemplates(): Promise<SpeakerPresetItem[]> {
  const res = await fetch(`${API_BASE}/api/templates`);
  if (!res.ok) throw new Error("Failed to load templates");
  return res.json();
}

export async function fetchPrinters(): Promise<PrinterProfile[]> {
  const res = await fetch(`${API_BASE}/api/cad/printers`);
  if (!res.ok) throw new Error("Failed to load 3D printers");
  return res.json();
}

export async function uploadOuterShell(
  file: File,
  unitScale: number = 1.0,
  zUpToYUp: boolean = true
): Promise<ImportedShellMeta> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(
    `${API_BASE}/api/cad/import-outer-shell?unit_scale=${encodeURIComponent(unitScale)}&z_up_to_y_up=${zUpToYUp}`,
    {
      method: "POST",
      body: form,
    }
  );
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<ImportedShellMeta>;
}

export async function importSampleFreeCadShell(
  kind: "sculpted_horn_box" | "hex_studio_pod" | "compact_photon_pod" = "sculpted_horn_box"
): Promise<ImportedShellMeta> {
  const res = await fetch(`${API_BASE}/api/cad/import-sample-shell?kind=${encodeURIComponent(kind)}`, {
    method: "POST",
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<ImportedShellMeta>;
}

export async function fitHornChannel(params: {
  design: SystemDesign;
  cad: CadDocument;
  target_length_m: number;
  flare_type: HornFlareType;
  throat_ratio: number;
  mouth_ratio: number;
  mouth_location: "front_bottom" | "rear_bottom";
  driver_preset_id?: string | null;
  auto_expand_box: boolean;
}): Promise<{
  cad: CadDocument;
  design: SystemDesign;
  horn_fit: HornFitReport;
  message: string;
  cad_eval: CadEvaluationPayload;
  dfm: DfmReport;
  simulation: SimulationResult;
}> {
  return jsonPost("/api/cad/fit-horn", params);
}

export async function optimizeOrganicShape(
  design: SystemDesign,
  driverIndex: number,
  shapeFamily: OrganicChamberConfig["shape_family"],
  targetF3Hz: number,
  maxWeightKg: number,
  maxVolumeL: number,
  maxLengthM: number
): Promise<{ design: SystemDesign; optimization: Record<string, unknown>; simulation: SimulationResult }> {
  return jsonPost("/api/optimize/organic", {
    design,
    driver_index: driverIndex,
    shape_family: shapeFamily,
    target_f3_hz: targetF3Hz,
    max_weight_kg: maxWeightKg,
    max_volume_l: maxVolumeL,
    max_length_m: maxLengthM,
    max_iter: 30,
  });
}

export async function runSimulation(design: SystemDesign): Promise<SimulationResult> {
  return jsonPost<SimulationResult>("/api/simulate", design);
}

export async function optimizeTl(
  design: SystemDesign,
  driverIndex: number,
  targetF3Hz: number,
  maxVolumeL: number,
  maxLengthM: number
): Promise<{ design: SystemDesign; optimization: Record<string, unknown>; simulation: SimulationResult }> {
  return jsonPost("/api/optimize/tl", {
    design,
    driver_index: driverIndex,
    target_f3_hz: targetF3Hz,
    max_volume_l: maxVolumeL,
    max_length_m: maxLengthM,
    max_iter: 35,
  });
}

export async function optimizeCrossover(
  design: SystemDesign,
  snapSeries: "none" | "e12" | "e24"
): Promise<{ design: SystemDesign; optimization: Record<string, unknown>; simulation: SimulationResult }> {
  return jsonPost("/api/optimize/crossover", {
    design,
    optimize_bsc: true,
    snap_series: snapSeries,
    max_iter: 50,
  });
}

export async function uploadMeasurementFile(
  file: File,
  kind: "frd" | "zma"
): Promise<MeasuredCurve> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/import/${kind}`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json() as Promise<MeasuredCurve>;
}

export async function downloadExport(
  endpoint: string,
  design: SystemDesign,
  filename: string
): Promise<void> {
  const res = await fetch(`${API_BASE}${endpoint}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(design),
  });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function fetchDefaultCad(design: SystemDesign): Promise<CadDocument> {
  return jsonPost<CadDocument>("/api/cad/default", design);
}

export async function evaluateCad(
  design: SystemDesign,
  cad: CadDocument
): Promise<{ cad_eval: CadEvaluationPayload; dfm: DfmReport; simulation: SimulationResult }> {
  return jsonPost("/api/cad/evaluate", { design, cad });
}

export async function autoAdaptCad(
  design: SystemDesign,
  cad: CadDocument
): Promise<{
  cad: CadDocument;
  design: SystemDesign;
  notes: string[];
  cad_eval: CadEvaluationPayload;
  dfm: DfmReport;
  simulation: SimulationResult;
}> {
  return jsonPost("/api/cad/auto-adapt", { design, cad });
}

export async function conformTunnelToBox(
  design: SystemDesign,
  cad: CadDocument
): Promise<{
  cad: CadDocument;
  design: SystemDesign;
  message: string;
  cad_eval: CadEvaluationPayload;
  dfm: DfmReport;
  simulation: SimulationResult;
}> {
  return jsonPost("/api/cad/conform-tunnel", { design, cad });
}

export async function unfoldPreserveAcoustics(
  design: SystemDesign,
  cad: CadDocument
): Promise<{
  cad: CadDocument;
  design: SystemDesign;
  message: string;
  unfold: Record<string, unknown>;
  cad_eval: CadEvaluationPayload;
  dfm: DfmReport;
  simulation: SimulationResult;
}> {
  return jsonPost("/api/cad/unfold-preserve", { design, cad });
}

export async function downloadCadExport(
  endpoint: string,
  design: SystemDesign,
  cad: CadDocument,
  filename: string
): Promise<void> {
  const res = await fetch(`${API_BASE}${endpoint}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ design, cad }),
  });
  if (!res.ok) throw new Error(await res.text());
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

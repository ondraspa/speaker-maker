import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  AudioLines,
  Box,
  CheckSquare,
  CircleDot,
  Copy,
  Cylinder,
  Download,
  FileSpreadsheet,
  FileUp,
  FlipHorizontal2,
  FolderOpen,
  Layers,
  LayoutGrid,
  Move,
  PenTool,
  Redo2,
  RefreshCw,
  RotateCw,
  Scissors,
  Sliders,
  Sparkles,
  Square,
  Undo2,
  Volume2,
  Wrench,
} from "lucide-react";
import {
  autoAdaptCad,
  conformTunnelToBox,
  downloadCadExport,
  downloadExport,
  evaluateCad,
  fetchDefaultCad,
  fetchDefaultDesign,
  fetchMaterials,
  fetchPlacementPresets,
  fetchPresetDrivers,
  fetchPrinters,
  fetchSpeakerTypes,
  fetchTemplates,
  fitHornChannel,
  importSampleFreeCadShell,
  optimizeCrossover,
  optimizeOrganicShape,
  optimizeTl,
  unfoldPreserveAcoustics,
  uploadOuterShell,
} from "./api/client";
import { AcousticCharts, type ChartTab } from "./components/AcousticCharts";
import { BaffleDesigner } from "./components/BaffleDesigner";
import { CrossoverBuilder } from "./components/CrossoverBuilder";
import { DriverManager } from "./components/DriverManager";
import { EnclosurePanel } from "./components/EnclosurePanel";
import { PlacementPanel } from "./components/PlacementPanel";
import { PresetLibraryModal } from "./components/PresetLibraryModal";
import { DfmStudioPanel } from "./components/cad/DfmStudioPanel";
import { FeatureDialog, INTERNAL_ARCHITECTURES, OUTER_BOX_SHAPES } from "./components/cad/FeatureDialog";
import { FeatureTreePanel } from "./components/cad/FeatureTreePanel";
import { HornFitDialog } from "./components/cad/HornFitDialog";
import { Sketcher2D } from "./components/cad/Sketcher2D";
import { Viewport3DCad } from "./components/cad/Viewport3DCad";
import type {
  ConfigOverlay,
  DriverCatalogItem,
  DriverConfig,
  HornFlareType,
  InternalArchitecture,
  MaterialSpec,
  PlacementPreset,
  RoomPlacementConfig,
  SimulationResult,
  SpeakerPresetItem,
  SpeakerType,
  SystemDesign,
} from "./types/acoustic";
import type {
  CadDocument,
  CadEvaluationPayload,
  CadFeature,
  DfmReport,
  FeatureKind,
  HornFitReport,
  ImportedShellMeta,
  ManufacturingProcess,
  ManufacturingProfile,
  PrinterProfile,
  SculptModifiers,
} from "./types/cad";

type DocTab = "part_studio" | "sketcher" | "dfm" | "acoustic" | "export";
type AcousticSubTab = "enclosure" | "room" | "drivers" | "baffle" | "crossover" | "diagnostics";

const DEFAULT_PLACEMENT: RoomPlacementConfig = {
  enabled: true,
  preset: "bookshelf_stands",
  distance_front_wall_m: 0.6,
  distance_side_wall_m: 0.9,
  height_above_floor_m: 0.92,
  listening_distance_m: 2.4,
  wall_absorption: 0.2,
  room_width_m: 4.2,
  room_length_m: 5.4,
  room_height_m: 2.65,
};

const OVERLAY_COLORS = ["#f59e0b", "#ec4899", "#22d3ee", "#a3e635"];

interface HistoryEntry {
  design: SystemDesign;
  cad: CadDocument;
}

export const App: React.FC = () => {
  const [design, setDesignState] = useState<SystemDesign | null>(null);
  const [cad, setCadState] = useState<CadDocument | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [future, setFuture] = useState<HistoryEntry[]>([]);

  const [cadEval, setCadEval] = useState<CadEvaluationPayload | null>(null);
  const [dfm, setDfm] = useState<DfmReport | null>(null);
  const [result, setResult] = useState<SimulationResult | null>(null);

  const [presets, setPresets] = useState<DriverCatalogItem[]>([]);
  const [materials, setMaterials] = useState<MaterialSpec[]>([]);
  const [printers, setPrinters] = useState<PrinterProfile[]>([]);
  const [templates, setTemplates] = useState<SpeakerPresetItem[]>([]);
  const [presetModalOpen, setPresetModalOpen] = useState(false);
  const [hornDialogOpen, setHornDialogOpen] = useState(false);
  const [lastHornFit, setLastHornFit] = useState<HornFitReport | null>(null);
  const [importedShellMeta, setImportedShellMeta] = useState<ImportedShellMeta | null>(null);
  const [placementPresets, setPlacementPresets] = useState<Record<string, { label: string; description: string; distance_front_wall_m: number; distance_side_wall_m: number; height_above_floor_m: number; listening_distance_m: number; wall_absorption: number }>>({});
  const [speakerTypes, setSpeakerTypes] = useState<Record<string, { label: string; target_f3_hz: number; max_ripple_db: number; default_placement: string; description: string }>>({});

  const [docTab, setDocTab] = useState<DocTab>("part_studio");
  const [selectedFeatureId, setSelectedFeatureId] = useState<string | null>("f_sweep1");
  const [showHandles, setShowHandles] = useState(true);
  const [acousticSubTab, setAcousticSubTab] = useState<AcousticSubTab>("enclosure");
  const [chartTab, setChartTab] = useState<ChartTab>("dashboard");
  const [selectedDriverIdx, setSelectedDriverIdx] = useState(0);
  const [overlays, setOverlays] = useState<ConfigOverlay[]>([]);

  const [busyMsg, setBusyMsg] = useState<string | null>(null);
  const [adaptNotes, setAdaptNotes] = useState<string[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const debounceRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // History-aware dual state updater
  const pushState = useCallback(
    (nextDesign: SystemDesign, nextCad: CadDocument) => {
      if (design && cad) {
        setHistory((h) => [...h.slice(-34), { design, cad }]);
        setFuture([]);
      }
      setDesignState(nextDesign);
      setCadState(nextCad);
    },
    [design, cad]
  );

  const handleUndo = useCallback(() => {
    setHistory((h) => {
      if (h.length === 0 || !design || !cad) return h;
      const prev = h[h.length - 1];
      setFuture((f) => [{ design, cad }, ...f.slice(0, 34)]);
      setDesignState(prev.design);
      setCadState(prev.cad);
      return h.slice(0, -1);
    });
  }, [design, cad]);

  const handleRedo = useCallback(() => {
    setFuture((f) => {
      if (f.length === 0 || !design || !cad) return f;
      const next = f[0];
      setHistory((h) => [...h.slice(-34), { design, cad }]);
      setDesignState(next.design);
      setCadState(next.cad);
      return f.slice(1);
    });
  }, [design, cad]);

  // Initial load: default Nautilus Organic Monitor + Onshape Feature Tree
  useEffect(() => {
    fetchDefaultDesign()
      .then(async (d) => {
        const defaultCad = await fetchDefaultCad(d);
        setDesignState(d);
        setCadState(defaultCad);
      })
      .catch((e) => setErrorMsg(String(e)));

    fetchPresetDrivers().then(setPresets).catch(() => {});
    fetchMaterials().then(setMaterials).catch(() => {});
    fetchPrinters().then(setPrinters).catch(() => {});
    fetchTemplates().then(setTemplates).catch(() => {});
    fetchPlacementPresets().then(setPlacementPresets).catch(() => {});
    fetchSpeakerTypes().then(setSpeakerTypes).catch(() => {});
  }, []);

  // Keyboard shortcuts Undo/Redo
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z") {
        e.preventDefault();
        if (e.shiftKey) handleRedo();
        else handleUndo();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [handleUndo, handleRedo]);

  // Live debounced CAD + DFM + Acoustic Evaluation
  useEffect(() => {
    if (!design || !cad) return;
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
    debounceRef.current = window.setTimeout(() => {
      evaluateCad(design, cad)
        .then((resp) => {
          setCadEval(resp.cad_eval);
          setDfm(resp.dfm);
          setResult(resp.simulation);
          setErrorMsg(null);
        })
        .catch((e) => setErrorMsg(String(e)));
    }, 110);
    return () => {
      if (debounceRef.current) window.clearTimeout(debounceRef.current);
    };
  }, [design, cad]);

  if (!design || !cad) {
    return (
      <div style={{ padding: 28, color: "#8ea0ba" }}>
        {errorMsg ? `Backend error: ${errorMsg}` : "Initializing Speaker Studio CAD & Acoustic Engine..."}
      </div>
    );
  }

  const selectedFeature = cad.features.find((f) => f.id === selectedFeatureId) ?? null;
  const activeDriver = design.drivers[selectedDriverIdx] ?? design.drivers[0];
  const activeSimDriver = result?.drivers.find((d) => d.id === activeDriver.id);

  const updateDesign = (nextD: SystemDesign) => pushState(nextD, cad);
  const updateCad = (nextC: CadDocument) => pushState(design, nextC);

  const updateDriver = (idx: number, nextDrv: DriverConfig) => {
    const nextDrivers = design.drivers.map((d, i) => (i === idx ? nextDrv : d));
    // Auto-sync real manufacturer driver cutout & flange diameter directly into the 3D CAD Feature Tree!
    const nextFeatures = cad.features.map((f) => {
      if (f.kind === "driver_cutout" && Number(f.params.driver_index ?? 0) === idx) {
        return {
          ...f,
          name: `Cutout ${idx + 1} (${nextDrv.ts.model_code || nextDrv.name})`,
          params: {
            ...f.params,
            cutout_mm: nextDrv.ts.cutout_mm,
            flange_mm: nextDrv.ts.diameter_mm,
          },
        };
      }
      return f;
    });
    const nextVars =
      idx === 0
        ? cad.variables.map((v) => (v.name === "woofer_cut" ? { ...v, value: nextDrv.ts.cutout_mm } : v))
        : cad.variables;
    pushState({ ...design, drivers: nextDrivers }, { ...cad, features: nextFeatures, variables: nextVars });
  };

  // Sync CAD feature parameter edits directly with SystemDesign (bi-directional CAD <-> Acoustics)
  const handleUpdateFeatureParams = (featureId: string, patch: Record<string, unknown>) => {
    let nextDesign = { ...design, chamber: { ...design.chamber }, baffle: { ...design.baffle } };
    const nextVars = [...cad.variables];
    const nextFeatures = cad.features.map((f) => {
      if (f.id !== featureId) return f;
      const merged = { ...f.params, ...patch };
      if (f.kind === "sweep_tunnel") {
        if (typeof patch.internal_architecture === "string") {
          const arch = patch.internal_architecture as InternalArchitecture;
          nextDesign.chamber.internal_architecture = arch;
          // Bi-directionally sync acoustic enclosure topology when user switches Approach!
          const nextDrvs = nextDesign.drivers.map((d, di) => {
            if (di !== 0) return d;
            const enc = { ...d.enclosure };
            if (arch === "sealed_box") enc.topology = "sealed";
            else if (arch === "vented_reflex") enc.topology = "vented";
            else if (arch === "passive_radiator") enc.topology = "passive_radiator";
            else if (arch === "bandpass_dual") enc.topology = "bandpass_4th";
            else if (arch === "folded_tl_baffle" || arch === "organic_tunnel" || arch === "folded_horn") enc.topology = "tapered_tl";
            return { ...d, enclosure: enc };
          });
          nextDesign = { ...nextDesign, drivers: nextDrvs };
          if (arch === "folded_horn") setHornDialogOpen(true);
        }
        if (typeof patch.shape_family === "string") nextDesign.chamber.shape_family = patch.shape_family as SystemDesign["chamber"]["shape_family"];
        if (typeof patch.tunnel_length_m === "number") {
          nextDesign.chamber.tunnel_length_m = patch.tunnel_length_m;
          const v = nextVars.find((x) => x.name === "tunnel_len");
          if (v) v.value = patch.tunnel_length_m;
        }
        if (typeof patch.spiral_turns === "number") nextDesign.chamber.spiral_turns = patch.spiral_turns;
        if (Array.isArray(patch.control_radii_mm)) nextDesign.chamber.control_radii_mm = patch.control_radii_mm as number[];
      } else if (f.kind === "loft_shell") {
        if (typeof patch.shell_style === "string") nextDesign.chamber.shell_style = patch.shell_style as SystemDesign["chamber"]["shell_style"];
        if (typeof patch.rear_taper_ratio === "number") nextDesign.chamber.rear_taper_ratio = patch.rear_taper_ratio;
        if (typeof patch.baffle_slant_deg === "number") nextDesign.chamber.baffle_slant_deg = patch.baffle_slant_deg;
      } else if (f.kind === "shell") {
        if (typeof patch.wall_thickness_mm === "number") {
          nextDesign.chamber.wall_thickness_mm = patch.wall_thickness_mm;
          const v = nextVars.find((x) => x.name === "wall_t");
          if (v) v.value = patch.wall_thickness_mm;
        }
      } else if (f.kind === "fillet_chamfer") {
        if (typeof patch.radius_mm === "number") {
          nextDesign.baffle.edge_radius_mm = patch.radius_mm;
          const v = nextVars.find((x) => x.name === "fillet_r");
          if (v) v.value = patch.radius_mm;
        }
        if (typeof patch.treatment === "string") {
          nextDesign.baffle.edge_treatment = patch.treatment as SystemDesign["baffle"]["edge_treatment"];
        }
      } else if (f.kind === "rib_pattern" && typeof patch.count === "number") {
        nextDesign.chamber.bracing_count = patch.count;
      }
      return { ...f, params: merged };
    });

    pushState(nextDesign, { ...cad, variables: nextVars, features: nextFeatures });
  };

  const handleChangeVariable = (name: string, val: number) => {
    const nextVars = cad.variables.map((v) => (v.name === name ? { ...v, value: val } : v));
    let nextDesign = { ...design, chamber: { ...design.chamber }, baffle: { ...design.baffle } };
    const nextFeatures = cad.features.map((f) => {
      if (name === "wall_t" && f.kind === "shell") {
        nextDesign.chamber.wall_thickness_mm = val;
        return { ...f, params: { ...f.params, wall_thickness_mm: val } };
      }
      if (name === "tunnel_len" && f.kind === "sweep_tunnel") {
        nextDesign.chamber.tunnel_length_m = val;
        return { ...f, params: { ...f.params, tunnel_length_m: val } };
      }
      if (name === "fillet_r" && f.kind === "fillet_chamfer") {
        nextDesign.baffle.edge_radius_mm = val;
        return { ...f, params: { ...f.params, radius_mm: val } };
      }
      return f;
    });
    pushState(nextDesign, { ...cad, variables: nextVars, features: nextFeatures });
  };

  const handleChangeMaterial = (materialId: string) => {
    const nextDesign = { ...design, chamber: { ...design.chamber, material_id: materialId } };
    const nextFeatures = cad.features.map((f) =>
      f.kind === "shell"
        ? {
            ...f,
            name: `Shell 1 (${nextDesign.chamber.wall_thickness_mm.toFixed(0)}mm ${materialId.toUpperCase()})`,
            params: { ...f.params, material_id: materialId },
          }
        : f
    );
    pushState(nextDesign, {
      ...cad,
      features: nextFeatures,
      manufacturing: { ...cad.manufacturing, material_id: materialId },
    });
  };

  const handleUpdateSculpt = (patch: Partial<SculptModifiers>) => {
    const nextSculpt: SculptModifiers = { ...cad.sculpt, ...patch };
    const nextFeatures = cad.features.map((f) =>
      f.kind === "sculpt_deform"
        ? { ...f, params: { ...f.params, conform_tunnel_to_box: nextSculpt.conform_tunnel_to_box } }
        : f
    );
    updateCad({ ...cad, sculpt: nextSculpt, features: nextFeatures });
  };

  const handleResetSculpt = () => {
    updateCad({
      ...cad,
      sculpt: {
        conform_tunnel_to_box: cad.sculpt.conform_tunnel_to_box,
        tunnel_fill_ratio: 0.84,
        top_stretch_mm: 0,
        bottom_stretch_mm: 0,
        width_stretch_mm: 0,
        rear_pull_mm: 0,
        belly_bulge_mm: 0,
        top_taper_ratio: 1.0,
        baffle_slant_deg: 0,
        twist_deg: 0,
        tunnel_bend_offset_mm: 0,
      },
    });
  };

  const handleConformTunnelToBox = async () => {
    setBusyMsg("Adapting Sound Tunnel to Outer Box Shape...");
    try {
      const resp = await conformTunnelToBox(design, cad);
      pushState(resp.design, resp.cad);
      setCadEval(resp.cad_eval);
      setDfm(resp.dfm);
      setResult(resp.simulation);
    } catch (e) {
      setErrorMsg(String(e));
    } finally {
      setBusyMsg(null);
    }
  };

  const handleDragHandleCommit = (handleId: string, nextValue: number) => {
    if (handleId === "woofer_y_mm" || handleId === "tweeter_y_mm") {
      const idx = handleId === "woofer_y_mm" ? 0 : 1;
      const clampedY = Math.max(-140, Math.min(140, nextValue));
      const nextFeatures = cad.features.map((f) =>
        f.kind === "driver_cutout" && Number(f.params.driver_index ?? 0) === idx
          ? { ...f, params: { ...f.params, offset_y_mm: clampedY } }
          : f
      );
      const nextDrivers = design.drivers.map((d, i) =>
        i === idx
          ? { ...d, baffle_y_mm: Math.max(30, Math.min(design.baffle.height_mm - 30, design.baffle.height_mm / 2 + clampedY)) }
          : d
      );
      pushState({ ...design, drivers: nextDrivers }, { ...cad, features: nextFeatures });
      return;
    }
    // Sculpt modifier handles directly deform the watertight 3D shell & re-adapt tunnel/acoustics!
    handleUpdateSculpt({ [handleId]: nextValue } as Partial<SculptModifiers>);
  };

  const handleAddParametricFeature = (kind: FeatureKind) => {
    // Select existing singleton feature if applicable, otherwise append a new CAD feature
    const existing = cad.features.find((f) => f.kind === kind);
    if (existing && ["sweep_tunnel", "loft_shell", "sculpt_deform", "shell", "fillet_chamfer", "driver_cutout"].includes(kind)) {
      setSelectedFeatureId(existing.id);
      if (kind === "sculpt_deform") setShowHandles(true);
      return;
    }
    const id = `f_${kind}_${Date.now()}`;
    const labelMap: Record<string, string> = {
      extrude: "Extrude Boss 1",
      revolve: "Revolve Waveguide 1",
      boolean: "Boolean Subtract 1",
      mirror: "Mirror Symmetry 1",
    };
    const defaultParams: Record<string, Record<string, unknown>> = {
      extrude: { width_mm: 70, height_mm: 55, depth_mm: 24, x_mm: 0, y_mm: -120, operation: "add" },
      revolve: { inner_radius_mm: 20, outer_radius_mm: 46, depth_mm: 22, x_mm: 0, y_mm: 74 },
      boolean: { operation: "subtract" },
      mirror: { axis: "x" },
    };
    const newFeat: CadFeature = {
      id,
      name: labelMap[kind] ?? `${kind} 1`,
      kind,
      visible: true,
      suppressed: false,
      params: defaultParams[kind] ?? {},
    };
    const nextFeatures = [...cad.features, newFeat];
    pushState(design, { ...cad, features: nextFeatures, rollback_index: nextFeatures.length });
    setSelectedFeatureId(id);
  };

  const handleReverseOptimize = async () => {
    setBusyMsg("Running Reverse-Topology Organic Optimizer...");
    try {
      const f3Var = cad.variables.find((v) => v.name === "f3_target")?.value ?? 40;
      const resp = await optimizeOrganicShape(
        design,
        0,
        design.chamber.shape_family,
        f3Var,
        12.5,
        38.0,
        2.3
      );
      const nextCad = await fetchDefaultCad(resp.design);
      nextCad.manufacturing = cad.manufacturing;
      pushState(resp.design, nextCad);
    } catch (e) {
      setErrorMsg(String(e));
    } finally {
      setBusyMsg(null);
    }
  };

  const handleAutoAdapt = async () => {
    setBusyMsg("Adapting 3D Geometry for Manufacturing...");
    try {
      const resp = await autoAdaptCad(design, cad);
      pushState(resp.design, resp.cad);
      setCadEval(resp.cad_eval);
      setDfm(resp.dfm);
      setResult(resp.simulation);
      setAdaptNotes(resp.notes);
    } catch (e) {
      setErrorMsg(String(e));
    } finally {
      setBusyMsg(null);
    }
  };

  const handleUnfoldPreserve = async () => {
    setBusyMsg("Unfolding Sound Tunnel to Eliminate Intersections (Preserving L, V & F3)...");
    try {
      const resp = await unfoldPreserveAcoustics(design, cad);
      pushState(resp.design, resp.cad);
      setCadEval(resp.cad_eval);
      setDfm(resp.dfm);
      setResult(resp.simulation);
      setAdaptNotes([resp.message]);
    } catch (e) {
      setErrorMsg(String(e));
    } finally {
      setBusyMsg(null);
    }
  };

  const applyImportedShell = (meta: ImportedShellMeta) => {
    setImportedShellMeta(meta);
    const nextDesign: SystemDesign = {
      ...design,
      baffle: {
        ...design.baffle,
        width_mm: meta.width_mm,
        height_mm: meta.height_mm,
        depth_mm: meta.depth_mm,
      },
    };
    const nextCad: CadDocument = {
      ...cad,
      custom_outer_shell_id: meta.shell_id,
      custom_outer_shell_name: meta.name,
    };
    pushState(nextDesign, nextCad);
    setAdaptNotes([`Loaded FreeCAD outer shell '${meta.name}' (${meta.width_mm}×${meta.height_mm}×${meta.depth_mm} mm, ${meta.gross_volume_l} L).`]);
  };

  const handleUploadFreeCadShell = async (file: File) => {
    setBusyMsg(`Importing FreeCAD / 3D Outer Shell (${file.name})...`);
    try {
      const meta = await uploadOuterShell(file, 1.0, true);
      applyImportedShell(meta);
      setHornDialogOpen(true);
    } catch (e) {
      setErrorMsg(String(e));
    } finally {
      setBusyMsg(null);
    }
  };

  const handleLoadSampleFreeCadShell = async (kind: "sculpted_horn_box" | "hex_studio_pod" | "compact_photon_pod") => {
    setBusyMsg("Loading Sample FreeCAD Outer Box...");
    try {
      const meta = await importSampleFreeCadShell(kind);
      applyImportedShell(meta);
      setHornDialogOpen(true);
    } catch (e) {
      setErrorMsg(String(e));
    } finally {
      setBusyMsg(null);
    }
  };

  const handleClearFreeCadShell = () => {
    setImportedShellMeta(null);
    updateCad({ ...cad, custom_outer_shell_id: null, custom_outer_shell_name: null });
  };

  const handleRunHornFit = async (opts: {
    target_length_m: number;
    flare_type: HornFlareType;
    throat_ratio: number;
    mouth_ratio: number;
    mouth_location: "front_bottom" | "rear_bottom";
    driver_preset_id: string | null;
    auto_expand_box: boolean;
  }) => {
    setBusyMsg(`Fitting ${opts.target_length_m.toFixed(2)}m ${opts.flare_type} Horn Channel Inside Outer Box...`);
    try {
      const resp = await fitHornChannel({
        design,
        cad,
        ...opts,
      });
      pushState(resp.design, resp.cad);
      setCadEval(resp.cad_eval);
      setDfm(resp.dfm);
      setResult(resp.simulation);
      setLastHornFit(resp.horn_fit);
      setAdaptNotes([resp.message]);
    } catch (e) {
      setErrorMsg(String(e));
    } finally {
      setBusyMsg(null);
    }
  };

  const handleSelectTemplate = async (tplId: string) => {
    const tpl = templates.find((t) => t.id === tplId);
    if (!tpl) return;
    const nextCad = await fetchDefaultCad(tpl.design);
    pushState(tpl.design, nextCad);
    setSelectedDriverIdx(0);
    setSelectedFeatureId("f_sweep1");
  };

  const handleSaveProject = () => {
    const payload = { design, cad };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${design.name.toLowerCase().replace(/[^a-z0-9]+/g, "_")}.cad.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleLoadProject = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    file.text().then(async (txt) => {
      try {
        const parsed = JSON.parse(txt);
        const loadedDesign: SystemDesign = parsed.design ?? parsed;
        const loadedCad: CadDocument = parsed.cad ?? (await fetchDefaultCad(loadedDesign));
        pushState(loadedDesign, loadedCad);
      } catch (err) {
        alert(`Failed to load project: ${err}`);
      }
    });
    e.target.value = "";
  };

  const handleSnapshotOverlay = () => {
    if (!result) return;
    if (overlays.length >= 4) {
      alert("Maximum 4 overlay configurations reached.");
      return;
    }
    const label = prompt("Overlay label:", `${design.name} #${overlays.length + 1}`) || `Config ${overlays.length + 1}`;
    setOverlays([
      ...overlays,
      { id: `${Date.now()}`, label, color: OVERLAY_COLORS[overlays.length % OVERLAY_COLORS.length], visible: true, result },
    ]);
  };

  const weightKg = cadEval?.structure.weight_breakdown_kg.total_kg ?? result?.model3d?.structure.weight_breakdown_kg.total_kg;
  const f3Hz = result?.summary.f3_hz;
  const dfmStatus = dfm?.overall_status ?? "PASS";
  const healthScore = result?.diagnostics?.health_score;

  return (
    <div className="cad-shell">
      {/* 1. TOP DOCUMENT BAR (Exact Mockup Match) */}
      <header className="cad-docbar">
        <div className="docbar-left">
          <div className="brand-mark">
            <AudioLines size={16} />
          </div>
          <div className="brand-titles">
            <strong>Speaker Studio CAD</strong>
            <input
              type="text"
              value={design.name}
              onChange={(e) => updateDesign({ ...design, name: e.target.value })}
            />
          </div>

          <button className="icon-btn" title="Undo (Ctrl/Cmd+Z)" disabled={history.length === 0} onClick={handleUndo}>
            <Undo2 size={14} />
          </button>
          <button className="icon-btn" title="Redo (Ctrl/Cmd+Shift+Z)" disabled={future.length === 0} onClick={handleRedo}>
            <Redo2 size={14} />
          </button>

          <span className="version-pill">{cad.version}</span>

          <button
            type="button"
            className="pill-btn primary"
            style={{ padding: "4px 10px", fontSize: 11 }}
            onClick={() => setPresetModalOpen(true)}
          >
            <Layers size={12} /> Speaker Presets ({templates.length})
          </button>

          <select
            aria-label="Real Speaker Design Examples"
            value=""
            onChange={(e) => e.target.value && handleSelectTemplate(e.target.value)}
            className="onshape-input"
            style={{ width: 205, padding: "3px 6px", fontSize: 11 }}
          >
            <option value="">Quick Load by Band...</option>
            {(
              [
                ["sub_bass", "Sub-Bass (18–80 Hz)"],
                ["bass_midbass", "Bass / Mid-Bass (35–300 Hz)"],
                ["midrange", "Midrange (200 Hz–4 kHz)"],
                ["high_tweeter", "High / Tweeter (1.8–25 kHz)"],
                ["full_range", "Full-Range 2-Way / 3-Way"],
                ["organic_sculptural", "Organic / Sculptural"],
              ] as const
            ).map(([bandKey, bandTitle]) => {
              const items = templates.filter((t) => t.frequency_band === bandKey);
              if (items.length === 0) return null;
              return (
                <optgroup key={bandKey} label={bandTitle}>
                  {items.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </optgroup>
              );
            })}
          </select>

          <button className="icon-btn" title="Save CAD Project (.json)" onClick={handleSaveProject}>
            <Download size={14} />
          </button>
          <button className="icon-btn" title="Open CAD Project (.json)" onClick={() => fileInputRef.current?.click()}>
            <FolderOpen size={14} />
          </button>
          <input ref={fileInputRef} type="file" accept=".json" style={{ display: "none" }} onChange={handleLoadProject} />
        </div>

        {/* Right Telemetry Strip matching mockup */}
        <div className="telemetry-strip">
          <span>Weight: <strong>{weightKg !== undefined ? `${weightKg} kg` : "—"}</strong></span>
          <span className="telemetry-sep">|</span>
          <span>F3: <strong>{f3Hz ? `${Math.round(f3Hz)} Hz` : "—"}</strong></span>
          <span className="telemetry-sep">|</span>
          <span>
            DFM:{" "}
            <strong style={{ color: dfmStatus === "PASS" ? "#4ade80" : "#f59e0b" }}>
              {dfmStatus}
            </strong>
          </span>
          <span className="telemetry-sep">|</span>
          <span>Health: <strong>{healthScore !== undefined ? `${healthScore}/100` : "—"}</strong></span>
        </div>
      </header>

      {/* 2. CONTEXT-SENSITIVE FEATURE / DFM / ACOUSTIC TOOLBAR */}
      <div className="cad-toolbar">
        {docTab === "part_studio" || docTab === "sketcher" ? (
          <>
            <button className={`tool-btn ${docTab === "sketcher" ? "active" : ""}`} onClick={() => setDocTab("sketcher")}>
              <PenTool size={16} /> Sketch
            </button>
            <button className="tool-btn" onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("extrude"); }}>
              <Square size={16} /> Extrude
            </button>
            <button className="tool-btn" onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("revolve"); }}>
              <RotateCw size={16} /> Revolve
            </button>
            <button className={`tool-btn ${selectedFeature?.kind === "loft_shell" ? "active" : ""}`} onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("loft_shell"); }}>
              <Box size={16} /> Loft
            </button>
            <button className={`tool-btn ${selectedFeature?.kind === "sweep_tunnel" ? "active" : ""}`} onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("sweep_tunnel"); }}>
              <Cylinder size={16} /> Sweep Tunnel
            </button>
            <button
              className={`tool-btn ${hornDialogOpen ? "active" : ""}`}
              title="Create & auto-fit a defined-length folded horn channel inside a parametric or FreeCAD outer box"
              onClick={() => {
                setDocTab("part_studio");
                setHornDialogOpen((v) => !v);
              }}
            >
              <Volume2 size={16} color="#4ade80" /> Horn Channel
            </button>
            <button
              className={`tool-btn ${cad.custom_outer_shell_id ? "active" : ""}`}
              title="Load an outer enclosure shape from FreeCAD (.FCStd, .STL, .OBJ, .3MF) and fit your speaker & horn inside it"
              onClick={() => {
                setDocTab("part_studio");
                setHornDialogOpen(true);
              }}
            >
              <FileUp size={16} color="#38bdf8" /> FreeCAD Box
            </button>
            <button
              className={`tool-btn ${selectedFeature?.kind === "sculpt_deform" ? "active" : ""}`}
              onClick={() => {
                setDocTab("part_studio");
                setShowHandles(true);
                handleAddParametricFeature("sculpt_deform");
              }}
            >
              <Move size={16} color="#22d3ee" /> 3D Sculpt
            </button>
            <button
              className={`tool-btn ${cad.sculpt?.conform_tunnel_to_box ? "active" : ""}`}
              disabled={busyMsg !== null}
              title="Automatically reshape sound tunnel & driver margins to fit strictly inside the outer box"
              onClick={() => {
                setDocTab("part_studio");
                handleConformTunnelToBox();
              }}
            >
              <Sparkles size={16} color="#a78bfa" /> Reshape to Box
            </button>
            <button
              className={`tool-btn ${cadEval?.soundway_check && cadEval.soundway_check.status !== "PASS" ? "active" : ""}`}
              disabled={busyMsg !== null}
              title="Unfold self-intersecting sound tunnel into a manufacturable 3D conch helix while preserving exact L, V & F3"
              onClick={() => {
                setDocTab("part_studio");
                handleUnfoldPreserve();
              }}
            >
              <AlertTriangle
                size={16}
                color={
                  cadEval?.soundway_check?.status === "FAIL"
                    ? "#f87171"
                    : cadEval?.soundway_check?.status === "WARN"
                    ? "#fbbf24"
                    : "#4ade80"
                }
              />{" "}
              Unfold Tunnel
            </button>
            <button className={`tool-btn ${selectedFeature?.kind === "shell" ? "active" : ""}`} onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("shell"); }}>
              <Layers size={16} /> Shell
            </button>
            <button className={`tool-btn ${selectedFeature?.kind === "fillet_chamfer" ? "active" : ""}`} onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("fillet_chamfer"); }}>
              <Sliders size={16} /> Fillet/Chamfer
            </button>
            <button className={`tool-btn ${selectedFeature?.kind === "driver_cutout" ? "active" : ""}`} onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("driver_cutout"); }}>
              <CircleDot size={16} /> Driver Cutout
            </button>
            <button className="tool-btn" onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("boolean"); }}>
              <Copy size={16} /> Boolean
            </button>
            <button className="tool-btn" onClick={() => { setDocTab("part_studio"); handleAddParametricFeature("mirror"); }}>
              <FlipHorizontal2 size={16} /> Mirror
            </button>
            <div className="toolbar-divider" />
            <button className="tool-btn" onClick={() => setDocTab("dfm")}>
              <CheckSquare size={16} color="#4ade80" /> DFM Check
            </button>
            <button className="tool-btn" disabled={busyMsg !== null} onClick={handleReverseOptimize}>
              <RefreshCw size={16} color="#38bdf8" /> Reverse Optimize
            </button>
          </>
        ) : docTab === "dfm" ? (
          <>
            {(
              [
                ["fdm_3d", "3D Print FDM / SLA"],
                ["split_clamshell", "Split Clamshell (2-Half)"],
                ["cnc_slices", "CNC Stacked Slices"],
                ["flatpack_wood", "Flat-Pack Wood"],
                ["mineral_cast", "Mineral / Resin Cast"],
                ["cnc_5axis", "5-Axis CNC"],
              ] as Array<[ManufacturingProcess, string]>
            ).map(([proc, label]) => (
              <button
                key={proc}
                className={`pill-btn ${cad.manufacturing.process === proc ? "active" : ""}`}
                style={{ padding: "6px 12px", fontSize: 11.5 }}
                onClick={() =>
                  updateCad({
                    ...cad,
                    manufacturing: { ...cad.manufacturing, process: proc },
                  })
                }
              >
                {label}
              </button>
            ))}
          </>
        ) : docTab === "acoustic" ? (
          <>
            {(
              [
                ["dashboard", "Dashboard 2×2"],
                ["spl", "SPL & Null"],
                ["room", "Room & SBIR"],
                ["polar", "Spinorama / DI"],
                ["diffraction", "Diffraction & BSC"],
                ["impedance", "Impedance & EPDR"],
                ["phase_step", "Phase / GD / Step"],
                ["power", "Excursion & Vent"],
              ] as Array<[ChartTab, string]>
            ).map(([id, label]) => (
              <button
                key={id}
                className={`pill-btn ${chartTab === id ? "active" : ""}`}
                onClick={() => setChartTab(id)}
              >
                {id === "dashboard" && <LayoutGrid size={12} />}
                {label}
              </button>
            ))}
            <div className="toolbar-divider" />
            <button className="pill-btn" onClick={handleSnapshotOverlay}>
              + Pin Overlay ({overlays.length}/4)
            </button>
          </>
        ) : (
          <div style={{ fontSize: 12, color: "#cbd5e1", display: "flex", gap: 10, alignItems: "center" }}>
            <FileSpreadsheet size={15} color="#38bdf8" />
            <span>Production Export Center — Watertight STL, Nested CNC DXF, Cut-List PDF/CSV, Crossover BOM &amp; DSP Biquads</span>
          </div>
        )}
      </div>

      {/* 3. MAIN WORKSPACE BODY */}
      {docTab === "part_studio" && (
        <div className="cad-body">
          <FeatureTreePanel
            cad={cad}
            parts={cadEval?.parts ?? []}
            selectedFeatureId={selectedFeatureId}
            onSelectFeature={(id) => setSelectedFeatureId(id)}
            onToggleVisible={(id) =>
              updateCad({
                ...cad,
                features: cad.features.map((f) => (f.id === id ? { ...f, visible: !f.visible } : f)),
              })
            }
            onToggleSuppress={(id) =>
              updateCad({
                ...cad,
                features: cad.features.map((f) => (f.id === id ? { ...f, suppressed: !f.suppressed } : f)),
              })
            }
            onDeleteFeature={(id) =>
              updateCad({
                ...cad,
                features: cad.features.filter((f) => f.id !== id),
              })
            }
            onChangeRollback={(idx) => updateCad({ ...cad, rollback_index: idx })}
            onChangeVariable={handleChangeVariable}
          />

          <Viewport3DCad
            cad={cad}
            cadEval={cadEval}
            dfm={dfm}
            mode="part_studio"
            showHandles={showHandles}
            onToggleHandles={() => setShowHandles((v) => !v)}
            onDragHandleCommit={handleDragHandleCommit}
            onUnfoldPreserve={handleUnfoldPreserve}
          >
            {/* Compact Top-Left Outer Box Shape + Placement Quick-Switcher */}
            <div
              style={{
                position: "absolute",
                left: 14,
                top: 12,
                background: "rgba(16, 22, 33, 0.88)",
                backdropFilter: "blur(8px)",
                border: "1px solid #263144",
                borderRadius: 8,
                padding: "5px 10px",
                display: "flex",
                alignItems: "center",
                gap: 8,
                fontSize: 11.5,
                zIndex: 18,
                flexWrap: "wrap",
              }}
            >
              <span style={{ color: "#8ea0ba", fontWeight: 600 }}>Approach:</span>
              <select
                aria-label="Enclosure Approach"
                className="onshape-input"
                style={{ width: 175, padding: "3px 7px", fontSize: 11.2 }}
                value={cadEval?.exact_metrics.internal_architecture ?? design.chamber.internal_architecture ?? "organic_tunnel"}
                onChange={(e) => {
                  const sw = cad.features.find((f) => f.kind === "sweep_tunnel");
                  if (sw) handleUpdateFeatureParams(sw.id, { internal_architecture: e.target.value });
                }}
              >
                {INTERNAL_ARCHITECTURES.map((a) => (
                  <option key={a.value} value={a.value}>{a.label}</option>
                ))}
              </select>

              <span style={{ color: "#8ea0ba", fontWeight: 600 }}>Box:</span>
              {cad.custom_outer_shell_id ? (
                <button
                  type="button"
                  className="pill-btn active"
                  style={{ padding: "3px 8px", fontSize: 10.8 }}
                  onClick={() => setHornDialogOpen(true)}
                  title="Click to manage imported FreeCAD outer box or switch back to parametric shapes"
                >
                  <FileUp size={11} /> FreeCAD: {(cad.custom_outer_shell_name ?? "Custom").slice(0, 18)}
                </button>
              ) : (
                <select
                  aria-label="Outer Box Shape"
                  className="onshape-input"
                  style={{ width: 165, padding: "3px 7px", fontSize: 11.2 }}
                  value={String(cad.features.find((f) => f.kind === "loft_shell")?.params.shell_style ?? design.chamber.shell_style)}
                  onChange={(e) => {
                    const loft = cad.features.find((f) => f.kind === "loft_shell");
                    if (loft) handleUpdateFeatureParams(loft.id, { shell_style: e.target.value });
                  }}
                >
                  <optgroup label="Ordinary Non-Organic Shapes">
                    {OUTER_BOX_SHAPES.filter((s) => s.group === "Ordinary").map((s) => (
                      <option key={s.value} value={s.value}>{s.label}</option>
                    ))}
                  </optgroup>
                  <optgroup label="Sculpted / Organic Shapes">
                    {OUTER_BOX_SHAPES.filter((s) => s.group === "Sculpted / Organic").map((s) => (
                      <option key={s.value} value={s.value}>{s.label}</option>
                    ))}
                  </optgroup>
                </select>
              )}

              <span style={{ color: "#8ea0ba", fontWeight: 600 }}>Room:</span>
              <select
                aria-label="Speaker Placement"
                className="onshape-input"
                style={{ width: 150, padding: "3px 7px", fontSize: 11.2 }}
                value={design.placement?.preset ?? "bookshelf_stands"}
                onChange={(e) => {
                  const key = e.target.value as PlacementPreset;
                  const p = placementPresets[key];
                  const baseP = design.placement ?? DEFAULT_PLACEMENT;
                  updateDesign({
                    ...design,
                    placement: p
                      ? {
                          ...baseP,
                          enabled: key !== "anechoic_free_field",
                          preset: key,
                          distance_front_wall_m: p.distance_front_wall_m,
                          distance_side_wall_m: p.distance_side_wall_m,
                          height_above_floor_m: p.height_above_floor_m,
                          listening_distance_m: p.listening_distance_m,
                          wall_absorption: p.wall_absorption,
                        }
                      : { ...baseP, preset: key },
                  });
                }}
              >
                {Object.entries(placementPresets).map(([key, info]) => (
                  <option key={key} value={key}>{info.label}</option>
                ))}
              </select>
            </div>

            <HornFitDialog
              open={hornDialogOpen}
              design={design}
              cad={cad}
              driversCatalog={presets}
              lastReport={lastHornFit}
              importedShellMeta={importedShellMeta}
              busy={busyMsg !== null}
              onUploadFreeCadShell={handleUploadFreeCadShell}
              onLoadSampleFreeCadShell={handleLoadSampleFreeCadShell}
              onClearFreeCadShell={handleClearFreeCadShell}
              onChangeOuterBoxShape={(shellStyle) => {
                const loft = cad.features.find((f) => f.kind === "loft_shell");
                if (loft) handleUpdateFeatureParams(loft.id, { shell_style: shellStyle });
              }}
              onChangeBoxDims={(patch) =>
                updateDesign({ ...design, baffle: { ...design.baffle, ...patch } })
              }
              onRunHornFit={handleRunHornFit}
              onClose={() => setHornDialogOpen(false)}
            />

            <FeatureDialog
              feature={hornDialogOpen ? null : selectedFeature}
              cad={cad}
              materials={materials}
              onUpdateFeatureParams={handleUpdateFeatureParams}
              onUpdateSculpt={handleUpdateSculpt}
              onResetSculpt={handleResetSculpt}
              onConformTunnel={handleConformTunnelToBox}
              onChangeMaterial={handleChangeMaterial}
              onToggleAutoBed={() =>
                updateCad({
                  ...cad,
                  manufacturing: {
                    ...cad.manufacturing,
                    auto_adapt_bed: !cad.manufacturing.auto_adapt_bed,
                  },
                })
              }
              onClose={() => setSelectedFeatureId(null)}
            />
          </Viewport3DCad>
        </div>
      )}

      {docTab === "sketcher" && (
        <div className="cad-body">
          <FeatureTreePanel
            cad={cad}
            parts={cadEval?.parts ?? []}
            selectedFeatureId={selectedFeatureId}
            onSelectFeature={setSelectedFeatureId}
            onToggleVisible={(id) =>
              updateCad({
                ...cad,
                features: cad.features.map((f) => (f.id === id ? { ...f, visible: !f.visible } : f)),
              })
            }
            onToggleSuppress={(id) =>
              updateCad({
                ...cad,
                features: cad.features.map((f) => (f.id === id ? { ...f, suppressed: !f.suppressed } : f)),
              })
            }
            onDeleteFeature={(id) =>
              updateCad({ ...cad, features: cad.features.filter((f) => f.id !== id) })
            }
            onChangeRollback={(idx) => updateCad({ ...cad, rollback_index: idx })}
            onChangeVariable={handleChangeVariable}
          />
          <Sketcher2D
            cad={cad}
            design={design}
            onUpdateControlRadii={(radiiMm) => {
              const sw = cad.features.find((f) => f.kind === "sweep_tunnel");
              if (sw) handleUpdateFeatureParams(sw.id, { control_radii_mm: radiiMm });
            }}
            onUpdateBaffleDims={(w, h) =>
              updateDesign({ ...design, baffle: { ...design.baffle, width_mm: w, height_mm: h } })
            }
            onFinishSketch={() => setDocTab("part_studio")}
          />
        </div>
      )}

      {docTab === "dfm" && (
        <DfmStudioPanel
          cad={cad}
          cadEval={cadEval}
          dfm={dfm}
          materials={materials}
          printers={printers}
          onChangeMfg={(patch: Partial<ManufacturingProfile>) => {
            const nextMfg = { ...cad.manufacturing, ...patch };
            const nextDesign = patch.material_id
              ? { ...design, chamber: { ...design.chamber, material_id: patch.material_id } }
              : design;
            const nextFeatures = patch.material_id
              ? cad.features.map((f) =>
                  f.kind === "shell"
                    ? {
                        ...f,
                        name: `Shell 1 (${nextDesign.chamber.wall_thickness_mm.toFixed(0)}mm ${patch.material_id!.toUpperCase()})`,
                        params: { ...f.params, material_id: patch.material_id },
                      }
                    : f
                )
              : cad.features;
            pushState(nextDesign, { ...cad, features: nextFeatures, manufacturing: nextMfg });
          }}
          onAutoAdapt={handleAutoAdapt}
          onExportNestedDxf={() => downloadCadExport("/api/cad/export/cnc-dxf", design, cad, "cnc_nested_slices.dxf")}
          onExportSegmentedStl={() =>
            downloadCadExport("/api/cad/export/stl?segmented=true", design, cad, "speaker_segmented_bed.stl")
          }
          onExportSolidStl={() => downloadCadExport("/api/cad/export/stl", design, cad, "speaker_cad_solid.stl")}
          adapting={busyMsg !== null}
          adaptNotes={adaptNotes}
        />
      )}

      {docTab === "acoustic" && (
        <div className="cad-body acoustic-layout">
          <aside className="feature-rail">
            <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", borderBottom: "1px solid var(--border)" }}>
              {(
                [
                  ["enclosure", "Box/TL"],
                  ["room", "Room"],
                  ["drivers", "Drivers"],
                  ["baffle", "Baffle"],
                  ["crossover", "Xover"],
                  ["diagnostics", "Modes"],
                ] as Array<[AcousticSubTab, string]>
              ).map(([id, label]) => (
                <button
                  key={id}
                  className="doc-tab-btn"
                  style={{
                    justifyContent: "center",
                    padding: "8px 2px",
                    fontSize: 10.5,
                    borderBottomColor: acousticSubTab === id ? "#38bdf8" : "transparent",
                    color: acousticSubTab === id ? "#fff" : "#8ea0ba",
                  }}
                  onClick={() => setAcousticSubTab(id)}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="sidebar-body">
              {acousticSubTab === "room" && (
                <PlacementPanel
                  speakerType={design.speaker_type ?? "hifi_bookshelf"}
                  placement={design.placement ?? DEFAULT_PLACEMENT}
                  placementPresets={placementPresets}
                  speakerTypes={speakerTypes}
                  roomSim={result?.room_placement}
                  onChangeSpeakerType={(st: SpeakerType) => updateDesign({ ...design, speaker_type: st })}
                  onChangePlacement={(pl: RoomPlacementConfig) => updateDesign({ ...design, placement: pl })}
                />
              )}
              {acousticSubTab === "enclosure" && (
                <EnclosurePanel
                  driver={activeDriver}
                  simDriver={activeSimDriver}
                  onChange={(nextEnc) => updateDriver(selectedDriverIdx, { ...activeDriver, enclosure: nextEnc })}
                  onOptimizeTl={async (f3, vol, len) => {
                    setBusyMsg("Solving Inverse Transmission Line...");
                    try {
                      const resp = await optimizeTl(design, selectedDriverIdx, f3, vol, len);
                      updateDesign(resp.design);
                    } finally {
                      setBusyMsg(null);
                    }
                  }}
                  optimizingTl={busyMsg !== null}
                />
              )}

              {acousticSubTab === "baffle" && (
                <BaffleDesigner
                  baffle={design.baffle}
                  drivers={design.drivers}
                  selectedDriverIdx={selectedDriverIdx}
                  onSelectDriver={setSelectedDriverIdx}
                  onChangeBaffle={(nb) => updateDesign({ ...design, baffle: nb })}
                  onMoveDriver={(idx, x, y) =>
                    updateDriver(idx, { ...design.drivers[idx], baffle_x_mm: x, baffle_y_mm: y })
                  }
                />
              )}

              {acousticSubTab === "crossover" && (
                <CrossoverBuilder
                  driver={activeDriver}
                  simDriver={activeSimDriver}
                  onChange={(nextXo) => updateDriver(selectedDriverIdx, { ...activeDriver, crossover: nextXo })}
                  onAutoOptimize={async (snap) => {
                    setBusyMsg("Optimizing Crossover & BSC...");
                    try {
                      const resp = await optimizeCrossover(design, snap);
                      updateDesign(resp.design);
                    } finally {
                      setBusyMsg(null);
                    }
                  }}
                  onExportDsp={(fmt) =>
                    downloadExport(
                      `/api/export/dsp?fmt=${fmt}`,
                      design,
                      `crossover_${fmt}.${fmt === "camilladsp" ? "yaml" : "txt"}`
                    )
                  }
                  optimizing={busyMsg !== null}
                />
              )}

              {acousticSubTab === "drivers" && (
                <DriverManager
                  drivers={design.drivers}
                  selectedIdx={selectedDriverIdx}
                  presets={presets}
                  onSelect={setSelectedDriverIdx}
                  onUpdateDriver={updateDriver}
                  onAddDriver={() => {
                    if (design.drivers.length >= 4) return;
                    const n = design.drivers.length + 1;
                    updateDesign({
                      ...design,
                      drivers: [...design.drivers, { ...design.drivers[0], id: `way_${n}`, name: `Way ${n}`, role: "midrange", frd: null, zma: null }],
                    });
                  }}
                  onRemoveDriver={(idx) => {
                    if (design.drivers.length <= 1) return;
                    updateDesign({ ...design, drivers: design.drivers.filter((_, i) => i !== idx) });
                    setSelectedDriverIdx(0);
                  }}
                />
              )}

              {acousticSubTab === "diagnostics" && (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {result?.diagnostics?.issues.map((issue) => (
                    <div
                      key={issue.id}
                      style={{
                        background: "#1a2234",
                        borderLeft: `3px solid ${issue.severity === "critical" ? "#f43f5e" : issue.severity === "warning" ? "#f59e0b" : "#38bdf8"}`,
                        borderRadius: 6,
                        padding: "7px 9px",
                        fontSize: 11,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700 }}>
                        <span>{issue.title}</span>
                        <span>{issue.magnitude}</span>
                      </div>
                      <div style={{ color: "#94a3b8", marginTop: 2 }}>{issue.detail}</div>
                      <div style={{ color: "#4ade80", marginTop: 2 }}>Fix: {issue.recommendation}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </aside>

          <main className="main-area">
            {overlays.length > 0 && (
              <div className="overlay-bar">
                {overlays.map((ov) => (
                  <span key={ov.id} className="overlay-chip">
                    <span className="dot" style={{ background: ov.color }} />
                    <label style={{ cursor: "pointer" }}>
                      <input
                        type="checkbox"
                        checked={ov.visible}
                        onChange={(e) =>
                          setOverlays(overlays.map((x) => (x.id === ov.id ? { ...x, visible: e.target.checked } : x)))
                        }
                        style={{ marginRight: 4 }}
                      />
                      {ov.label}
                    </label>
                    <button
                      onClick={() => setOverlays(overlays.filter((x) => x.id !== ov.id))}
                      style={{ background: "none", border: "none", color: "#94a3b8", cursor: "pointer", padding: 0 }}
                    >
                      ×
                    </button>
                  </span>
                ))}
              </div>
            )}
            <AcousticCharts activeTab={chartTab} result={result} overlays={overlays} />
          </main>
        </div>
      )}

      {docTab === "export" && (
        <div style={{ padding: 18, overflowY: "auto", display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 14 }}>
          <div className="card">
            <div className="card-title">3D CAD &amp; CAM Fabrication Files</div>
            <button className="pill-btn primary" onClick={() => downloadCadExport("/api/cad/export/stl", design, cad, "speaker_cad_solid.stl")}>
              Watertight 3D CAD Solid (.STL)
            </button>
            <button className="pill-btn" onClick={() => downloadCadExport("/api/cad/export/stl?segmented=true", design, cad, "speaker_segmented_bed.stl")}>
              3D-Print Bed-Split Segmented (.STL)
            </button>
            <button className="pill-btn" onClick={() => downloadExport("/api/export/obj", design, "speaker_organic_3d.obj")}>
              Multi-Body Wavefront (.OBJ)
            </button>
            <button className="pill-btn" onClick={() => downloadCadExport("/api/cad/export/cnc-dxf", design, cad, "cnc_nested_slices.dxf")}>
              CNC Stacked-Slices Nested Sheets (.DXF)
            </button>
            <button className="pill-btn" onClick={() => downloadExport("/api/export/dxf", design, "enclosure_baffle.dxf")}>
              2D Front Baffle &amp; Fold Outline (.DXF)
            </button>
            <button className="pill-btn" onClick={() => downloadExport("/api/export/cutlist/pdf", design, "enclosure_blueprint.pdf")}>
              Blueprint &amp; Cut-List Report (.PDF)
            </button>
          </div>

          <div className="card">
            <div className="card-title">Panel Cut-List ({result?.cutlist?.length ?? 0} Items)</div>
            <button className="pill-btn" onClick={() => downloadExport("/api/export/cutlist/csv", design, "cutlist.csv")}>
              Download Cut-List (.CSV)
            </button>
            <table className="data-table">
              <thead><tr><th>Panel</th><th>Qty</th><th>W×H (mm)</th></tr></thead>
              <tbody>
                {result?.cutlist?.map((r, i) => (
                  <tr key={i}><td>{r.panel}</td><td>{r.qty}</td><td>{r.width_mm}×{r.height_mm}</td></tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="card">
            <div className="card-title">Crossover BOM &amp; DSP Biquads</div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <button className="pill-btn" onClick={() => downloadExport("/api/export/bom/csv", design, "crossover_bom.csv")}>BOM .CSV</button>
              <button className="pill-btn" onClick={() => downloadExport("/api/export/dsp?fmt=camilladsp", design, "camilladsp.yaml")}>CamillaDSP</button>
              <button className="pill-btn" onClick={() => downloadExport("/api/export/dsp?fmt=minidsp", design, "minidsp.txt")}>MiniDSP</button>
              <button className="pill-btn" onClick={() => downloadExport("/api/export/dsp?fmt=eqapo", design, "eqapo.txt")}>EqAPO</button>
            </div>
            <table className="data-table">
              <thead><tr><th>Way</th><th>Part</th><th>Value</th></tr></thead>
              <tbody>
                {result?.bom?.map((b, i) => (
                  <tr key={i}><td>{b.way}</td><td>{b.part}</td><td>{b.value}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 4. BOTTOM ONSHAPE DOCUMENT TABS BAR (Exact Mockup Match) */}
      <footer className="cad-bottom-tabs">
        <div className="doc-tabs-group">
          <button className={`doc-tab-btn ${docTab === "part_studio" ? "active" : ""}`} onClick={() => setDocTab("part_studio")}>
            <Box size={13} /> Part Studio 3D
          </button>
          <button className={`doc-tab-btn ${docTab === "sketcher" ? "active" : ""}`} onClick={() => setDocTab("sketcher")}>
            <PenTool size={13} /> 2D Sketcher
          </button>
          <button className={`doc-tab-btn ${docTab === "dfm" ? "active" : ""}`} onClick={() => setDocTab("dfm")}>
            <Wrench size={13} /> DFM &amp; Manufacturing
          </button>
          <button className={`doc-tab-btn ${docTab === "acoustic" ? "active" : ""}`} onClick={() => setDocTab("acoustic")}>
            <Activity size={13} /> Acoustic Analysis
          </button>
          <button className={`doc-tab-btn ${docTab === "export" ? "active" : ""}`} onClick={() => setDocTab("export")}>
            <FileSpreadsheet size={13} /> Cut-List &amp; Export
          </button>
        </div>

        <div
          style={{
            fontSize: 11,
            fontFamily: "var(--font-mono)",
            color: errorMsg ? "#f43f5e" : "#8ea0ba",
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
            maxWidth: "44%",
          }}
          title={busyMsg ?? errorMsg ?? undefined}
        >
          {busyMsg ?? errorMsg ?? (cadEval ? `Manifold3D Watertight • ${cadEval.exact_metrics.solid_volume_cm3} cm³ • ${cadEval.structure.material.name}` : "Ready")}
        </div>
      </footer>

      <PresetLibraryModal
        open={presetModalOpen}
        presets={templates}
        activeDesignName={design.name}
        onSelectPreset={handleSelectTemplate}
        onClose={() => setPresetModalOpen(false)}
      />
    </div>
  );
};

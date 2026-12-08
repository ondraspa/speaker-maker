import React, { useRef, useState } from "react";
import { CheckCircle2, FileUp, Sparkles, TriangleAlert, Upload, X } from "lucide-react";
import type { DriverCatalogItem, HornFlareType, SystemDesign } from "../../types/acoustic";
import type { CadDocument, HornFitReport, ImportedShellMeta } from "../../types/cad";
import { OUTER_BOX_SHAPES } from "./FeatureDialog";

interface HornFitDialogProps {
  open: boolean;
  design: SystemDesign;
  cad: CadDocument;
  driversCatalog: DriverCatalogItem[];
  lastReport: HornFitReport | null;
  importedShellMeta: ImportedShellMeta | null;
  busy: boolean;
  onUploadFreeCadShell: (file: File) => void;
  onLoadSampleFreeCadShell: (kind: "sculpted_horn_box" | "hex_studio_pod" | "compact_photon_pod") => void;
  onClearFreeCadShell: () => void;
  onChangeOuterBoxShape: (shellStyle: string) => void;
  onChangeBoxDims: (patch: { width_mm?: number; height_mm?: number; depth_mm?: number }) => void;
  onRunHornFit: (opts: {
    target_length_m: number;
    flare_type: HornFlareType;
    throat_ratio: number;
    mouth_ratio: number;
    mouth_location: "front_bottom" | "rear_bottom";
    driver_preset_id: string | null;
    auto_expand_box: boolean;
  }) => void;
  onClose: () => void;
}

export const HornFitDialog: React.FC<HornFitDialogProps> = ({
  open,
  design,
  cad,
  driversCatalog,
  lastReport,
  importedShellMeta,
  busy,
  onUploadFreeCadShell,
  onLoadSampleFreeCadShell,
  onClearFreeCadShell,
  onChangeOuterBoxShape,
  onChangeBoxDims,
  onRunHornFit,
  onClose,
}) => {
  const [targetLenM, setTargetLenM] = useState<number>(design.chamber.horn_length_m ?? 1.45);
  const [flareType, setFlareType] = useState<HornFlareType>(design.chamber.horn_flare_type ?? "exponential");
  const [throatRatio, setThroatRatio] = useState<number>(design.chamber.horn_throat_ratio ?? 0.65);
  const [mouthRatio, setMouthRatio] = useState<number>(design.chamber.horn_mouth_ratio ?? 2.8);
  const [mouthLocation, setMouthLocation] = useState<"front_bottom" | "rear_bottom">(
    design.chamber.horn_mouth_location ?? "front_bottom"
  );
  const [selectedDriverId, setSelectedDriverId] = useState<string>("");
  const [autoExpandBox, setAutoExpandBox] = useState<boolean>(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  if (!open) return null;

  const activeDriver = design.drivers[0];
  const hasCustomShell = Boolean(cad.custom_outer_shell_id);
  const currentShellStyle = String(
    cad.features.find((f) => f.kind === "loft_shell")?.params.shell_style ?? design.chamber.shell_style
  );

  return (
    <div
      style={{
        position: "absolute",
        right: 14,
        top: 56,
        width: 334,
        maxHeight: "calc(100% - 114px)",
        overflowY: "auto",
        background: "rgba(18, 25, 38, 0.96)",
        backdropFilter: "blur(12px)",
        border: "1px solid #38bdf8",
        borderRadius: 10,
        boxShadow: "0 16px 40px rgba(0,0,0,0.62)",
        zIndex: 35,
        color: "#e2e8f0",
        fontSize: 11.4,
      }}
    >
      {/* Header */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "8px 12px",
          borderBottom: "1px solid #26334a",
          background: "linear-gradient(90deg, rgba(56,189,248,0.16), rgba(167,139,250,0.08))",
          fontWeight: 700,
          fontSize: 12,
        }}
      >
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <Sparkles size={14} color="#38bdf8" />
          Horn Channel Fitter &amp; FreeCAD Box
        </span>
        <button
          type="button"
          onClick={onClose}
          style={{ background: "none", border: "none", color: "#94a3b8", cursor: "pointer", padding: 2 }}
        >
          <X size={15} />
        </button>
      </div>

      <div style={{ padding: "10px 12px", display: "flex", flexDirection: "column", gap: 10 }}>
        {/* 1. Outer Box Source: Parametric OR FreeCAD Import */}
        <div style={{ background: "#111827", border: "1px solid #243248", borderRadius: 7, padding: 8, display: "flex", flexDirection: "column", gap: 7 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span style={{ fontSize: 10.2, fontWeight: 700, textTransform: "uppercase", color: "#38bdf8", letterSpacing: 0.4 }}>
              1. Outer Box Shape / FreeCAD Import
            </span>
            {hasCustomShell && (
              <button
                type="button"
                onClick={onClearFreeCadShell}
                style={{
                  background: "rgba(244,63,94,0.16)",
                  border: "1px solid rgba(244,63,94,0.45)",
                  color: "#fda4af",
                  borderRadius: 4,
                  fontSize: 9.8,
                  padding: "1px 6px",
                  cursor: "pointer",
                }}
              >
                Use Parametric Box
              </button>
            )}
          </div>

          {hasCustomShell ? (
            <div style={{ background: "rgba(56,189,248,0.12)", border: "1px solid rgba(56,189,248,0.38)", borderRadius: 6, padding: "6px 8px", fontSize: 10.8 }}>
              <div style={{ fontWeight: 700, color: "#7dd3fc" }}>
                FreeCAD Shell Active: {cad.custom_outer_shell_name || "Custom Shell"}
              </div>
              {importedShellMeta && (
                <div style={{ color: "#94a3b8", fontSize: 10, marginTop: 2 }}>
                  Native {importedShellMeta.width_mm}×{importedShellMeta.height_mm}×{importedShellMeta.depth_mm} mm •{" "}
                  {importedShellMeta.gross_volume_l} L • {importedShellMeta.watertight ? "Watertight ✓" : "Repaired"}
                </div>
              )}
            </div>
          ) : (
            <select
              className="onshape-input"
              aria-label="Outer Box Shape in Horn Dialog"
              value={currentShellStyle}
              onChange={(e) => onChangeOuterBoxShape(e.target.value)}
            >
              {OUTER_BOX_SHAPES.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label} ({s.group})
                </option>
              ))}
            </select>
          )}

          {/* Upload FreeCAD / 3D Mesh + Quick Samples */}
          <div style={{ display: "flex", gap: 5 }}>
            <button
              type="button"
              className="pill-btn"
              style={{ flex: 1, justifyContent: "center", fontSize: 10.6, padding: "5px 8px" }}
              disabled={busy}
              onClick={() => fileRef.current?.click()}
            >
              <Upload size={12} /> Load FreeCAD (.FCStd / .STL / .OBJ / .3MF)
            </button>
            <input
              ref={fileRef}
              type="file"
              accept=".fcstd,.FCStd,.stl,.STL,.obj,.OBJ,.3mf,.3MF,.ply,.PLY"
              style={{ display: "none" }}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onUploadFreeCadShell(file);
                e.target.value = "";
              }}
            />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 4 }}>
            <button
              type="button"
              className="pill-btn"
              style={{ justifyContent: "center", fontSize: 9.8, padding: "4px 4px" }}
              disabled={busy}
              onClick={() => onLoadSampleFreeCadShell("sculpted_horn_box")}
              title="Load sample FreeCAD sculpted horn enclosure (240×480×340 mm)"
            >
              <FileUp size={10} /> FC Sculpted
            </button>
            <button
              type="button"
              className="pill-btn"
              style={{ justifyContent: "center", fontSize: 9.8, padding: "4px 4px" }}
              disabled={busy}
              onClick={() => onLoadSampleFreeCadShell("hex_studio_pod")}
              title="Load sample FreeCAD hexagonal faceted horn pod (260×440×310 mm)"
            >
              <FileUp size={10} /> FC Hex Pod
            </button>
            <button
              type="button"
              className="pill-btn"
              style={{ justifyContent: "center", fontSize: 9.8, padding: "4px 4px" }}
              disabled={busy}
              onClick={() => onLoadSampleFreeCadShell("compact_photon_pod")}
              title="Load compact resin-friendly FreeCAD shell (190×320×240 mm)"
            >
              <FileUp size={10} /> FC Compact
            </button>
          </div>

          {/* Editable Outer Box W × H × D (works on both parametric & imported FreeCAD shells!) */}
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 5 }}>
            <div>
              <label style={{ fontSize: 9.6, color: "#94a3b8", display: "block" }}>Width W (mm)</label>
              <input
                type="number"
                className="onshape-input"
                value={Math.round(design.baffle.width_mm)}
                onChange={(e) => onChangeBoxDims({ width_mm: Math.max(80, Number(e.target.value)) })}
              />
            </div>
            <div>
              <label style={{ fontSize: 9.6, color: "#94a3b8", display: "block" }}>Height H (mm)</label>
              <input
                type="number"
                className="onshape-input"
                value={Math.round(design.baffle.height_mm)}
                onChange={(e) => onChangeBoxDims({ height_mm: Math.max(100, Number(e.target.value)) })}
              />
            </div>
            <div>
              <label style={{ fontSize: 9.6, color: "#94a3b8", display: "block" }}>Depth D (mm)</label>
              <input
                type="number"
                className="onshape-input"
                value={Math.round(design.baffle.depth_mm)}
                onChange={(e) => onChangeBoxDims({ depth_mm: Math.max(80, Number(e.target.value)) })}
              />
            </div>
          </div>
        </div>

        {/* 2. Wanted Speaker Driver Size / Manufacturer Model */}
        <div style={{ background: "#111827", border: "1px solid #243248", borderRadius: 7, padding: 8, display: "flex", flexDirection: "column", gap: 5 }}>
          <span style={{ fontSize: 10.2, fontWeight: 700, textTransform: "uppercase", color: "#a78bfa", letterSpacing: 0.4 }}>
            2. Wanted Speaker Driver &amp; Size
          </span>
          <select
            className="onshape-input"
            aria-label="Wanted Speaker Driver"
            value={selectedDriverId}
            onChange={(e) => setSelectedDriverId(e.target.value)}
          >
            <option value="">
              Keep Current: {activeDriver?.ts.model_code || activeDriver?.name} (Ø{activeDriver?.ts.diameter_mm}mm / Cut Ø{activeDriver?.ts.cutout_mm}mm)
            </option>
            {driversCatalog
              .filter((d) => d.role !== "tweeter")
              .map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} — Ø{d.ts.diameter_mm}mm (Cut {d.ts.cutout_mm}mm, Sd {d.ts.sd_cm2}cm²)
                </option>
              ))}
          </select>
        </div>

        {/* 3. Defined-Length Horn Channel Spec */}
        <div style={{ background: "#111827", border: "1px solid #243248", borderRadius: 7, padding: 8, display: "flex", flexDirection: "column", gap: 7 }}>
          <span style={{ fontSize: 10.2, fontWeight: 700, textTransform: "uppercase", color: "#4ade80", letterSpacing: 0.4 }}>
            3. Horn Channel Length &amp; Flare Law
          </span>

          <div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 10.8, marginBottom: 2 }}>
              <label>Target Horn Length (m)</label>
              <strong style={{ color: "#38bdf8", fontFamily: "var(--font-mono)" }}>{targetLenM.toFixed(2)} m</strong>
            </div>
            <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <input
                type="range"
                min={0.35}
                max={3.5}
                step={0.05}
                value={targetLenM}
                onChange={(e) => setTargetLenM(Number(e.target.value))}
                style={{ flex: 1, accentColor: "#38bdf8" }}
              />
              <input
                type="number"
                step={0.05}
                min={0.25}
                max={4.5}
                className="onshape-input"
                style={{ width: 64 }}
                value={targetLenM}
                onChange={(e) => setTargetLenM(Number(e.target.value))}
              />
            </div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
            <div>
              <label style={{ fontSize: 9.8, color: "#94a3b8", display: "block" }}>Flare Expansion</label>
              <select
                className="onshape-input"
                value={flareType}
                onChange={(e) => setFlareType(e.target.value as HornFlareType)}
              >
                <option value="exponential">Exponential Horn</option>
                <option value="hyperbolic">Hyperbolic (Hypex)</option>
                <option value="tractrix">Tractrix Flare</option>
                <option value="conical">Conical Horn</option>
                <option value="reverse_horn">Reverse Taper Horn</option>
              </select>
            </div>
            <div>
              <label style={{ fontSize: 9.8, color: "#94a3b8", display: "block" }}>Mouth Exit</label>
              <select
                className="onshape-input"
                value={mouthLocation}
                onChange={(e) => setMouthLocation(e.target.value as "front_bottom" | "rear_bottom")}
              >
                <option value="front_bottom">Front-Bottom Mouth</option>
                <option value="rear_bottom">Rear-Bottom Mouth</option>
              </select>
            </div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
            <div>
              <label style={{ fontSize: 9.8, color: "#94a3b8", display: "block" }}>Throat Area (×Sd)</label>
              <input
                type="number"
                step={0.05}
                min={0.3}
                max={2.0}
                className="onshape-input"
                value={throatRatio}
                onChange={(e) => setThroatRatio(Number(e.target.value))}
              />
            </div>
            <div>
              <label style={{ fontSize: 9.8, color: "#94a3b8", display: "block" }}>Mouth Area (×Sd)</label>
              <input
                type="number"
                step={0.2}
                min={0.5}
                max={8.0}
                className="onshape-input"
                value={mouthRatio}
                onChange={(e) => setMouthRatio(Number(e.target.value))}
              />
            </div>
          </div>

          <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer", fontSize: 10.8, color: "#cbd5e1" }}>
            <input
              type="checkbox"
              checked={autoExpandBox}
              onChange={(e) => setAutoExpandBox(e.target.checked)}
            />
            Auto-expand outer box if target length exceeds cavity
          </label>
        </div>

        {/* Fit CTA */}
        <button
          type="button"
          className="pill-btn primary"
          style={{ justifyContent: "center", padding: "8px 12px", fontSize: 12, fontWeight: 700 }}
          disabled={busy}
          onClick={() =>
            onRunHornFit({
              target_length_m: targetLenM,
              flare_type: flareType,
              throat_ratio: throatRatio,
              mouth_ratio: mouthRatio,
              mouth_location: mouthLocation,
              driver_preset_id: selectedDriverId || null,
              auto_expand_box: autoExpandBox,
            })
          }
        >
          <Sparkles size={14} />
          {busy ? "Fitting Horn Channel Inside Box..." : "Fit Horn Channel to Outer Box"}
        </button>

        {/* Live Horn Fit Feasibility & Acoustic Cutoff Result */}
        {lastReport && (
          <div
            style={{
              background: lastReport.fits_target_length ? "rgba(22, 163, 74, 0.13)" : "rgba(217, 119, 6, 0.14)",
              border: `1px solid ${lastReport.fits_target_length ? "rgba(74, 222, 128, 0.45)" : "rgba(245, 158, 11, 0.5)"}`,
              borderRadius: 7,
              padding: "8px 9px",
              display: "flex",
              flexDirection: "column",
              gap: 5,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", fontWeight: 700 }}>
              <span style={{ display: "flex", alignItems: "center", gap: 5, color: lastReport.fits_target_length ? "#4ade80" : "#fbbf24" }}>
                {lastReport.fits_target_length ? <CheckCircle2 size={14} /> : <TriangleAlert size={14} />}
                {lastReport.fits_target_length ? "TARGET HORN FITS CLEANLY" : "CAVITY LENGTH LIMITED"}
              </span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 10.6, color: "#e2e8f0" }}>
                {lastReport.fit_ratio_pct.toFixed(0)}%
              </span>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 4, fontFamily: "var(--font-mono)", fontSize: 10 }}>
              <div style={{ background: "#0f172a", padding: "4px 6px", borderRadius: 4 }}>
                <div style={{ color: "#94a3b8", fontSize: 8.8 }}>ACHIEVED L</div>
                <strong style={{ color: "#38bdf8" }}>{lastReport.achieved_length_m.toFixed(2)}m</strong>
              </div>
              <div style={{ background: "#0f172a", padding: "4px 6px", borderRadius: 4 }}>
                <div style={{ color: "#94a3b8", fontSize: 8.8 }}>HORN fc</div>
                <strong style={{ color: "#4ade80" }}>{lastReport.horn_cutoff_hz} Hz</strong>
              </div>
              <div style={{ background: "#0f172a", padding: "4px 6px", borderRadius: 4 }}>
                <div style={{ color: "#94a3b8", fontSize: 8.8 }}>FOLDS / HITS</div>
                <strong style={{ color: lastReport.self_intersections === 0 ? "#4ade80" : "#f87171" }}>
                  {lastReport.fold_passes}× / {lastReport.self_intersections}
                </strong>
              </div>
            </div>

            <div style={{ fontSize: 10.2, color: "#cbd5e1", lineHeight: 1.35 }}>
              {lastReport.throat_cm2} cm² → {lastReport.mouth_cm2} cm² • Est. F3≈{lastReport.estimated_f3_hz} Hz •{" "}
              Driver Flange: {lastReport.driver_fits_baffle ? "Fits ✓" : "Oversized ⚠"}
            </div>
            <div style={{ fontSize: 10, color: "#94a3b8", lineHeight: 1.35 }}>{lastReport.message}</div>
          </div>
        )}
      </div>
    </div>
  );
};

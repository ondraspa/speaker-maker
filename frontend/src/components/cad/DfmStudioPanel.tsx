import React, { useState } from "react";
import type { MaterialSpec } from "../../types/acoustic";
import type {
  CadDocument,
  CadEvaluationPayload,
  DfmReport,
  ManufacturingProfile,
  PrinterProfile,
} from "../../types/cad";
import { Viewport3DCad } from "./Viewport3DCad";

interface DfmStudioPanelProps {
  cad: CadDocument;
  cadEval: CadEvaluationPayload | null;
  dfm: DfmReport | null;
  materials: MaterialSpec[];
  printers: PrinterProfile[];
  onChangeMfg: (patch: Partial<ManufacturingProfile>) => void;
  onAutoAdapt: () => void;
  onExportNestedDxf: () => void;
  onExportSegmentedStl: () => void;
  onExportSolidStl: () => void;
  adapting: boolean;
  adaptNotes: string[];
}

const FEATURED_PRINTER_IDS = new Set(["prusa_i3_pro", "anycubic_photon_4k", "phrozen_mighty_16k"]);

export const DfmStudioPanel: React.FC<DfmStudioPanelProps> = ({
  cad,
  cadEval,
  dfm,
  materials,
  printers,
  onChangeMfg,
  onAutoAdapt,
  onExportNestedDxf,
  onExportSegmentedStl,
  onExportSolidStl,
  adapting,
  adaptNotes,
}) => {
  const [explodePct, setExplodePct] = useState(50);
  const [fdmViewMode, setFdmViewMode] = useState<"assembly" | "heatmap">("assembly");
  const mfg = cad.manufacturing;
  const cnc = dfm?.cnc_slices;
  const nesting = cnc?.nesting;
  const asm = dfm?.assembly_parts_3d;
  const plan = dfm?.build_plan;

  const hasAssembly = Boolean(asm && asm.parts.length > 0);
  const viewportMode: "dfm_cnc" | "dfm_assembly" | "dfm_fdm" =
    mfg.process === "cnc_slices"
      ? "dfm_cnc"
      : hasAssembly && (mfg.process !== "fdm_3d" || fdmViewMode === "assembly")
      ? "dfm_assembly"
      : "dfm_fdm";

  const showExplodeSlider = viewportMode === "dfm_cnc" || viewportMode === "dfm_assembly";

  const splitStlLabel =
    mfg.process === "split_clamshell" || mfg.process === "mineral_cast" || mfg.process === "cnc_5axis"
      ? "Export Split Clamshell Halves STL"
      : "Export Bed-Split Printable STL";

  return (
    <div className="cad-body dfm-layout" style={{ height: "100%" }}>
      {/* Left Column: Manufacturing Constraints + Real-Time DFM Checklist */}
      <aside className="feature-rail" style={{ padding: 12, gap: 9 }}>
        <div className="card-title">Manufacturing Constraints</div>

        <div className="field">
          <label>Material Profile</label>
          <select
            className="onshape-input"
            value={mfg.material_id}
            onChange={(e) => onChangeMfg({ material_id: e.target.value })}
          >
            {materials.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name} ({m.density_kg_m3} kg/m³)
              </option>
            ))}
          </select>
        </div>

        {mfg.process === "cnc_slices" && (
          <div className="field-grid">
            <div className="field">
              <label>Sheet Thick (mm)</label>
              <input
                type="number"
                value={mfg.sheet_thickness_mm}
                onChange={(e) => onChangeMfg({ sheet_thickness_mm: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Endmill Ø (mm)</label>
              <input
                type="number"
                step="0.5"
                value={mfg.endmill_diameter_mm}
                onChange={(e) => onChangeMfg({ endmill_diameter_mm: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Sheet W (mm)</label>
              <input
                type="number"
                value={mfg.sheet_width_mm}
                onChange={(e) => onChangeMfg({ sheet_width_mm: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Dowels (Qty)</label>
              <input
                type="number"
                min={2}
                max={8}
                value={mfg.dowel_count}
                onChange={(e) => onChangeMfg({ dowel_count: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {mfg.process === "fdm_3d" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div className="field">
              <label>3D Printer Model (Build Space)</label>
              <select
                aria-label="3D Printer Model"
                className="onshape-input"
                value={mfg.printer_id ?? "bambu_x1c"}
                onChange={(e) => {
                  const p = printers.find((pr) => pr.id === e.target.value);
                  if (!p) {
                    onChangeMfg({ printer_id: e.target.value });
                    return;
                  }
                  const curMat = materials.find((m) => m.id === mfg.material_id);
                  const curIsSla = curMat?.category === "SLA Resin";
                  const nextIsSla = p.technology === "sla_msla";
                  const shouldSwapMat = !curMat?.printable_3d || curIsSla !== nextIsSla;
                  onChangeMfg({
                    printer_id: p.id,
                    printer_technology: p.technology,
                    printer_bed_x_mm: p.bed_x_mm,
                    printer_bed_y_mm: p.bed_y_mm,
                    printer_bed_z_mm: p.bed_z_mm,
                    overhang_limit_deg: p.overhang_limit_deg,
                    ...(shouldSwapMat ? { material_id: p.recommended_material_id } : {}),
                  });
                }}
              >
                <optgroup label="★ Your Featured Printers">
                  {printers
                    .filter((p) => FEATURED_PRINTER_IDS.has(p.id))
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} — {p.bed_x_mm}×{p.bed_y_mm}×{p.bed_z_mm} mm ({p.technology === "sla_msla" ? "SLA" : "FDM"})
                      </option>
                    ))}
                </optgroup>
                <optgroup label="FDM 1.75mm Filament Printers">
                  {printers
                    .filter((p) => !FEATURED_PRINTER_IDS.has(p.id) && p.id !== "custom_printer" && p.technology === "fdm")
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} — {p.bed_x_mm}×{p.bed_y_mm}×{p.bed_z_mm} mm
                      </option>
                    ))}
                </optgroup>
                <optgroup label="Resin SLA / MSLA Printers">
                  {printers
                    .filter((p) => !FEATURED_PRINTER_IDS.has(p.id) && p.id !== "custom_printer" && p.technology === "sla_msla")
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} — {p.bed_x_mm}×{p.bed_y_mm}×{p.bed_z_mm} mm
                      </option>
                    ))}
                </optgroup>
                <optgroup label="Manual Dimensions">
                  {printers
                    .filter((p) => p.id === "custom_printer")
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                </optgroup>
              </select>
            </div>

            {(() => {
              const activeP = printers.find((p) => p.id === (mfg.printer_id ?? "bambu_x1c"));
              const isSlaP = (mfg.printer_technology ?? activeP?.technology) === "sla_msla";
              return (
                <div
                  style={{
                    background: isSlaP ? "rgba(167,139,250,0.12)" : "rgba(56,189,248,0.10)",
                    border: `1px solid ${isSlaP ? "rgba(167,139,250,0.38)" : "rgba(56,189,248,0.32)"}`,
                    borderRadius: 6,
                    padding: "5px 7px",
                    fontSize: 10.2,
                    color: "#cbd5e1",
                    lineHeight: 1.35,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, color: isSlaP ? "#c4b5fd" : "#7dd3fc" }}>
                    <span>{isSlaP ? "405nm Resin SLA / MSLA" : `FDM ${mfg.filament_diameter_mm ?? 1.75}mm Filament`}</span>
                    <span style={{ fontFamily: "var(--font-mono)" }}>
                      {mfg.printer_bed_x_mm}×{mfg.printer_bed_y_mm}×{mfg.printer_bed_z_mm} mm
                    </span>
                  </div>
                  {activeP?.media_spec && <div style={{ fontSize: 9.6, color: "#94a3b8", marginTop: 1 }}>{activeP.media_spec}</div>}
                </div>
              );
            })()}

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 5 }}>
              <div className="field">
                <label>Bed X (mm)</label>
                <input
                  type="number"
                  min={50}
                  max={1500}
                  aria-label="Printer Bed X Width mm"
                  value={mfg.printer_bed_x_mm}
                  onChange={(e) =>
                    onChangeMfg({
                      printer_id: "custom_printer",
                      printer_bed_x_mm: Math.max(50, Number(e.target.value)),
                    })
                  }
                />
              </div>
              <div className="field">
                <label>Bed Y (mm)</label>
                <input
                  type="number"
                  min={50}
                  max={1500}
                  aria-label="Printer Bed Y Depth mm"
                  value={mfg.printer_bed_y_mm}
                  onChange={(e) =>
                    onChangeMfg({
                      printer_id: "custom_printer",
                      printer_bed_y_mm: Math.max(50, Number(e.target.value)),
                    })
                  }
                />
              </div>
              <div className="field">
                <label>Bed Z (mm)</label>
                <input
                  type="number"
                  min={50}
                  max={1500}
                  aria-label="Printer Bed Z Height mm"
                  value={mfg.printer_bed_z_mm}
                  onChange={(e) =>
                    onChangeMfg({
                      printer_id: "custom_printer",
                      printer_bed_z_mm: Math.max(50, Number(e.target.value)),
                    })
                  }
                />
              </div>
            </div>

            <div className="field-grid">
              <div className="field">
                <label>Printer Tech</label>
                <select
                  className="onshape-input"
                  value={mfg.printer_technology ?? "fdm"}
                  onChange={(e) => onChangeMfg({ printer_technology: e.target.value as "fdm" | "sla_msla" })}
                >
                  <option value="fdm">FDM Filament</option>
                  <option value="sla_msla">Resin SLA / MSLA</option>
                </select>
              </div>
              <div className="field">
                <label>Max Overhang (°)</label>
                <input
                  type="number"
                  value={mfg.overhang_limit_deg}
                  onChange={(e) => onChangeMfg({ overhang_limit_deg: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label>{(mfg.printer_technology ?? "fdm") === "sla_msla" ? "Resin Walls" : "Perimeters"}</label>
                <input
                  type="number"
                  min={2}
                  max={14}
                  value={mfg.wall_perimeters}
                  onChange={(e) => onChangeMfg({ wall_perimeters: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label>{(mfg.printer_technology ?? "fdm") === "sla_msla" ? "Infill / Hollow %" : "Gyroid Infill %"}</label>
                <input
                  type="number"
                  min={10}
                  max={100}
                  value={mfg.infill_pct}
                  onChange={(e) => onChangeMfg({ infill_pct: Number(e.target.value) })}
                />
              </div>
            </div>
          </div>
        )}

        {mfg.process === "split_clamshell" && (
          <div className="field-grid">
            <div className="field">
              <label>Split Plane</label>
              <select
                className="onshape-input"
                value={mfg.clamshell_axis ?? "left_right"}
                onChange={(e) => onChangeMfg({ clamshell_axis: e.target.value as "left_right" | "front_back" })}
              >
                <option value="left_right">Left / Right Symmetry</option>
                <option value="front_back">Front Baffle + Rear Shell</option>
              </select>
            </div>
            <div className="field">
              <label>Align Pin Ø (mm)</label>
              <input
                type="number"
                min={3}
                max={14}
                step="1"
                value={mfg.alignment_pin_diameter_mm ?? 6}
                onChange={(e) => onChangeMfg({ alignment_pin_diameter_mm: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {mfg.process === "flatpack_wood" && (
          <div className="field-grid">
            <div className="field">
              <label>Saw Kerf (mm)</label>
              <input
                type="number"
                step="0.2"
                min={1.5}
                max={6.0}
                value={mfg.kerf_width_mm ?? 3.2}
                onChange={(e) => onChangeMfg({ kerf_width_mm: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Sheet Stock (mm)</label>
              <input
                type="number"
                value={mfg.sheet_thickness_mm}
                onChange={(e) => onChangeMfg({ sheet_thickness_mm: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {mfg.process === "mineral_cast" && (
          <div className="field-grid">
            <div className="field">
              <label>Draft Angle (°)</label>
              <input
                type="number"
                step="0.5"
                value={mfg.draft_angle_deg}
                onChange={(e) => onChangeMfg({ draft_angle_deg: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>Min Pour Wall (mm)</label>
              <input
                type="number"
                value={mfg.min_cast_wall_mm}
                onChange={(e) => onChangeMfg({ min_cast_wall_mm: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {/* Real-Life Hardware & Auto-Reshape Toggles */}
        <div style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 11, color: "#cbd5e1" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={mfg.include_terminal_cutout ?? true}
              onChange={(e) => onChangeMfg({ include_terminal_cutout: e.target.checked })}
            />
            Rear Ø52mm Terminal Cup Cutout
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={mfg.include_brass_inserts ?? true}
              onChange={(e) => onChangeMfg({ include_brass_inserts: e.target.checked })}
            />
            M4 Brass Heat-Set Inserts / T-Nuts
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={mfg.auto_reshape_to_box ?? true}
              onChange={(e) => onChangeMfg({ auto_reshape_to_box: e.target.checked })}
            />
            Auto-Reshape Tunnel Inside Box
          </label>
        </div>

        {/* Real-Time DFM Checklist */}
        <div className="card-title" style={{ marginTop: 2 }}>
          <span>Real-Time DFM Checklist</span>
          <span style={{ color: dfm?.overall_status === "PASS" ? "#4ade80" : "#f59e0b" }}>
            {dfm?.overall_status ?? "—"}
          </span>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 5 }}>
          {dfm?.checks.map((ck) => (
            <div
              key={ck.id}
              style={{
                background: "#1a2233",
                border: `1px solid ${ck.status === "PASS" ? "rgba(74,222,128,0.28)" : "rgba(245,158,11,0.45)"}`,
                borderRadius: 6,
                padding: "6px 8px",
                display: "flex",
                alignItems: "flex-start",
                gap: 7,
                fontSize: 10.8,
              }}
            >
              <span
                style={{
                  background: ck.status === "PASS" ? "#16a34a" : "#d97706",
                  color: "#fff",
                  borderRadius: 4,
                  padding: "1px 5px",
                  fontSize: 9.2,
                  fontWeight: 700,
                  flexShrink: 0,
                }}
              >
                {ck.status}
              </span>
              <span style={{ flex: 1, color: "#e2e8f0", lineHeight: 1.3 }}>{ck.title}</span>
            </div>
          ))}
        </div>

        {adaptNotes.length > 0 && (
          <div style={{ fontSize: 10.6, color: "#4ade80", background: "rgba(22,163,74,0.12)", borderRadius: 6, padding: "6px 8px", lineHeight: 1.35 }}>
            {adaptNotes.join(" ")}
          </div>
        )}

        <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: "auto" }}>
          <button
            className="pill-btn primary"
            style={{ justifyContent: "center", padding: "8px 10px" }}
            disabled={adapting}
            onClick={onAutoAdapt}
          >
            {adapting ? "Reshaping & Fixing..." : "Auto-Reshape & Fix All Problems"}
          </button>
          {mfg.process === "cnc_slices" && (
            <button className="pill-btn" style={{ justifyContent: "center" }} onClick={onExportNestedDxf}>
              Export Nested CNC DXF Sheets
            </button>
          )}
          <button className="pill-btn" style={{ justifyContent: "center" }} onClick={onExportSegmentedStl}>
            {splitStlLabel}
          </button>
          <button className="pill-btn" style={{ justifyContent: "center" }} onClick={onExportSolidStl}>
            Export Full Watertight STL
          </button>
        </div>
      </aside>

      {/* Center: 3D Exploded Multi-Part Assembly / CNC Slices / Overhang Heatmap Viewport */}
      <div style={{ position: "relative", minHeight: 0, display: "flex", flexDirection: "column" }}>
        <Viewport3DCad
          cad={cad}
          cadEval={cadEval}
          dfm={dfm}
          mode={viewportMode}
          explodePct={explodePct}
        />

        {mfg.process === "fdm_3d" && hasAssembly && (
          <div
            style={{
              position: "absolute",
              left: 14,
              top: 12,
              display: "flex",
              gap: 6,
              zIndex: 20,
            }}
          >
            <button
              className={`pill-btn ${fdmViewMode === "assembly" ? "active" : ""}`}
              style={{ fontSize: 11, padding: "4px 10px" }}
              onClick={() => setFdmViewMode("assembly")}
            >
              Bed-Split Blocks ({asm?.part_count})
            </button>
            <button
              className={`pill-btn ${fdmViewMode === "heatmap" ? "active" : ""}`}
              style={{ fontSize: 11, padding: "4px 10px" }}
              onClick={() => setFdmViewMode("heatmap")}
            >
              Overhang Heatmap
            </button>
          </div>
        )}

        {showExplodeSlider && (
          <div
            style={{
              position: "absolute",
              right: 16,
              top: 152,
              background: "rgba(20, 27, 40, 0.92)",
              border: "1px solid #33435e",
              borderRadius: 8,
              padding: "8px 12px",
              width: 185,
              zIndex: 20,
              fontSize: 11,
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
              <span>{viewportMode === "dfm_cnc" ? "Explode Slices:" : "Explode Assembly:"}</span>
              <strong style={{ color: "#38bdf8" }}>{explodePct}%</strong>
            </div>
            <input
              type="range"
              min={0}
              max={100}
              value={explodePct}
              onChange={(e) => setExplodePct(Number(e.target.value))}
              style={{ width: "100%", accentColor: "#38bdf8" }}
            />
          </div>
        )}
      </div>

      {/* Right Column: 2D Nested CNC Sheet Blueprint + Real-Life Workshop Build Guide */}
      <aside className="feature-rail" style={{ borderRight: "none", borderLeft: "1px solid var(--border)", padding: 12, gap: 10 }}>
        {nesting ? (
          <>
            <div className="card-title">
              <span>2D Nested CNC Sheet Preview</span>
            </div>
            <svg
              viewBox={`0 0 ${nesting.sheet_width_mm} ${nesting.sheet_height_mm}`}
              style={{
                width: "100%",
                height: 210,
                background: "#0b111c",
                border: "1px solid #33435e",
                borderRadius: 8,
              }}
            >
              <rect
                x={2}
                y={2}
                width={nesting.sheet_width_mm - 4}
                height={nesting.sheet_height_mm - 4}
                fill="none"
                stroke="#475569"
                strokeWidth="6"
              />
              {nesting.placed_slices
                .filter((s) => s.sheet === 0)
                .map((sl) => (
                  <g key={sl.slice_index}>
                    <polygon
                      points={sl.outer_xy.map((pt) => `${pt[0]},${pt[1]}`).join(" ")}
                      fill="rgba(56,189,248,0.12)"
                      stroke={sl.has_corner_warning ? "#f59e0b" : "#38bdf8"}
                      strokeWidth="5"
                    />
                    {sl.holes_xy.map((hole, hi) => (
                      <polygon
                        key={hi}
                        points={hole.map((pt) => `${pt[0]},${pt[1]}`).join(" ")}
                        fill="#0b111c"
                        stroke="#4ade80"
                        strokeWidth="4"
                      />
                    ))}
                    {sl.dowels_xy.map((dw, di) => (
                      <circle key={di} cx={dw[0]} cy={dw[1]} r={mfg.dowel_diameter_mm * 1.2} fill="#22d3ee" />
                    ))}
                  </g>
                ))}
            </svg>
            <div style={{ textAlign: "center", fontFamily: "var(--font-mono)", fontSize: 11, color: "#cbd5e1" }}>
              Yield: <strong style={{ color: "#4ade80" }}>{nesting.sheet_usage_pct}%</strong> •{" "}
              <strong>{nesting.sheets_required}</strong> Sheet(s) ({nesting.sheet_width_mm}×{nesting.sheet_height_mm} mm)
            </div>
          </>
        ) : null}

        {/* Real-Life Workshop Build Guide & Multi-Part Sizes */}
        {plan && (
          <div className="card" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div className="card-title" style={{ marginBottom: 0 }}>
              <span>Real-Life Workshop Build Guide</span>
            </div>
            <div style={{ fontSize: 11.2, color: "#38bdf8", fontWeight: 600 }}>{plan.process_name}</div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 6, fontFamily: "var(--font-mono)", fontSize: 10.5 }}>
              <div style={{ background: "#0f172a", padding: "6px 7px", borderRadius: 6, border: "1px solid #243045" }}>
                <div style={{ color: "#8ea0ba", fontSize: 9.5 }}>EST. COST</div>
                <strong style={{ color: "#4ade80" }}>${plan.estimated_cost_usd}</strong>
              </div>
              <div style={{ background: "#0f172a", padding: "6px 7px", borderRadius: 6, border: "1px solid #243045" }}>
                <div style={{ color: "#8ea0ba", fontSize: 9.5 }}>WOOL FILL</div>
                <strong style={{ color: "#38bdf8" }}>{plan.damping_wool_g} g</strong>
              </div>
              <div style={{ background: "#0f172a", padding: "6px 7px", borderRadius: 6, border: "1px solid #243045" }}>
                <div style={{ color: "#8ea0ba", fontSize: 9.5 }}>MASS</div>
                <strong style={{ color: "#e2e8f0" }}>{cadEval?.structure.weight_breakdown_kg.total_kg ?? "—"} kg</strong>
              </div>
            </div>
            <div style={{ fontSize: 10.6, color: "#94a3b8" }}>Est. Build Time: <strong style={{ color: "#e2e8f0" }}>{plan.estimated_time}</strong></div>

            {asm && asm.parts.length > 0 && (
              <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                <div style={{ fontSize: 10, color: "#8ea0ba", textTransform: "uppercase", letterSpacing: 0.4 }}>
                  Buildable Part Sizes ({asm.part_count} Watertight Parts)
                </div>
                {asm.parts.map((pt) => (
                  <div
                    key={pt.id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      fontFamily: "var(--font-mono)",
                      fontSize: 10.2,
                      padding: "3px 6px",
                      background: "#0f172a",
                      borderRadius: 4,
                      borderLeft: `3px solid ${pt.color}`,
                    }}
                  >
                    <span>{pt.name}</span>
                    <span style={{ color: "#cbd5e1" }}>{pt.bbox_mm[0]}×{pt.bbox_mm[1]}×{pt.bbox_mm[2]} mm</span>
                  </div>
                ))}
              </div>
            )}

            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ fontSize: 10, color: "#8ea0ba", textTransform: "uppercase", letterSpacing: 0.4 }}>
                Hardware &amp; Consumables BOM
              </div>
              {plan.hardware_bom.map((row) => (
                <div key={row.item} style={{ fontSize: 10.5, lineHeight: 1.3 }}>
                  <strong style={{ color: "#cbd5e1" }}>{row.item}:</strong>{" "}
                  <span style={{ color: "#94a3b8" }}>{row.spec}</span>
                </div>
              ))}
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ fontSize: 10, color: "#8ea0ba", textTransform: "uppercase", letterSpacing: 0.4 }}>
                Step-by-Step Fabrication Sequence
              </div>
              <ol style={{ margin: 0, paddingLeft: 16, fontSize: 10.4, color: "#cbd5e1", display: "flex", flexDirection: "column", gap: 4, lineHeight: 1.35 }}>
                {plan.workshop_steps.map((step, i) => (
                  <li key={i}>{step}</li>
                ))}
              </ol>
            </div>
          </div>
        )}

        {/* Exact Watertight Solid Mass & Structural Modes */}
        {cadEval && (
          <div className="card">
            <div className="card-title">Watertight Solid &amp; Material Specs</div>
            <div style={{ fontFamily: "var(--font-mono)", fontSize: 10.8, display: "flex", flexDirection: "column", gap: 4 }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>Manifold Solid</span>
                <span style={{ color: cadEval.exact_metrics.watertight ? "#4ade80" : "#f59e0b" }}>
                  {cadEval.exact_metrics.watertight ? "WATERTIGHT ✓" : "CHECK"}
                </span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>Wall Solid Volume</span>
                <span>{cadEval.exact_metrics.solid_volume_cm3} cm³</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>Internal Air Tunnel</span>
                <span>{cadEval.exact_metrics.internal_tunnel_volume_l} L</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span>Lowest Wall Mode</span>
                <strong style={{ color: "#f59e0b" }}>{cadEval.structure.lowest_wall_mode_hz} Hz</strong>
              </div>
            </div>
          </div>
        )}
      </aside>
    </div>
  );
};

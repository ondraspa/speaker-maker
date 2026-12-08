import React from "react";
import { Check, X } from "lucide-react";
import type { MaterialSpec } from "../../types/acoustic";
import type { CadDocument, CadFeature, SculptModifiers } from "../../types/cad";

interface FeatureDialogProps {
  feature: CadFeature | null;
  cad: CadDocument;
  materials: MaterialSpec[];
  onUpdateFeatureParams: (featureId: string, paramsPatch: Record<string, unknown>) => void;
  onUpdateSculpt?: (patch: Partial<SculptModifiers>) => void;
  onResetSculpt?: () => void;
  onConformTunnel?: () => void;
  onChangeMaterial: (materialId: string) => void;
  onToggleAutoBed: () => void;
  onClose: () => void;
}

export const OUTER_BOX_SHAPES: Array<{ value: string; label: string; group: "Ordinary" | "Sculpted / Organic" }> = [
  { value: "rectangular", label: "Classic Rectangular Box", group: "Ordinary" },
  { value: "chamfered_monitor", label: "Beveled Studio Box", group: "Ordinary" },
  { value: "trapezoid_pa", label: "Trapezoid PA / Stage Cabinet", group: "Ordinary" },
  { value: "slanted_time_aligned", label: "Slanted Time-Aligned Baffle", group: "Ordinary" },
  { value: "curved_arch", label: "Curved-Side Vault Arch", group: "Sculpted / Organic" },
  { value: "teardrop_lute", label: "Lute / Boat-Tail Tapered", group: "Sculpted / Organic" },
  { value: "faceted_polyhedron", label: "Faceted Polyhedron", group: "Sculpted / Organic" },
  { value: "organic_loft", label: "Organic Egg / Nautilus Hull", group: "Sculpted / Organic" },
  { value: "nautilus_conformal", label: "Conformal Nautilus Pod", group: "Sculpted / Organic" },
];

export const INTERNAL_ARCHITECTURES: Array<{ value: string; label: string }> = [
  { value: "sealed_box", label: "Sealed Box (Ordinary)" },
  { value: "vented_reflex", label: "Vented Reflex + 3D Port (Ordinary)" },
  { value: "passive_radiator", label: "Passive Radiator (Ordinary)" },
  { value: "bandpass_dual", label: "4th/6th Bandpass + Partition (Ordinary)" },
  { value: "folded_tl_baffle", label: "Planar Folded TL Baffles (Ordinary)" },
  { value: "horn_waveguide", label: "Horn / Waveguide Flare (Ordinary)" },
  { value: "folded_horn", label: "Folded Horn Channel (Defined Length)" },
  { value: "organic_tunnel", label: "Organic 3D Sound Tunnel" },
];

export const FeatureDialog: React.FC<FeatureDialogProps> = ({
  feature,
  cad,
  materials,
  onUpdateFeatureParams,
  onUpdateSculpt,
  onResetSculpt,
  onConformTunnel,
  onChangeMaterial,
  onToggleAutoBed,
  onClose,
}) => {
  if (!feature || feature.kind === "origin" || feature.kind === "datum_planes") {
    return null;
  }

  const p = feature.params;

  return (
    <div className="floating-feature-dialog">
      <div className="dialog-header">
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {feature.name.replace(/\s*\([^)]*\)/, "")}
        </span>
        <div style={{ display: "flex", gap: 6 }}>
          <button
            type="button"
            title="Confirm"
            onClick={onClose}
            style={{ background: "none", border: "none", color: "#4ade80", cursor: "pointer", padding: 2 }}
          >
            <Check size={16} strokeWidth={2.5} />
          </button>
          <button
            type="button"
            title="Close"
            onClick={onClose}
            style={{ background: "none", border: "none", color: "#f43f5e", cursor: "pointer", padding: 2 }}
          >
            <X size={16} strokeWidth={2.5} />
          </button>
        </div>
      </div>

      <div className="dialog-body">
        {feature.kind === "sweep_tunnel" && (
          <>
            <div className="dialog-row">
              <label>Approach:</label>
              <select
                className="onshape-input"
                value={String(p.internal_architecture ?? "auto")}
                onChange={(e) => onUpdateFeatureParams(feature.id, { internal_architecture: e.target.value })}
              >
                <option value="auto">Auto (From Topology)</option>
                {INTERNAL_ARCHITECTURES.map((a) => (
                  <option key={a.value} value={a.value}>{a.label}</option>
                ))}
              </select>
            </div>
            <div className="dialog-row">
              <label>Tunnel:</label>
              <select
                className="onshape-input"
                value={String(p.shape_family ?? "nautilus_spiral")}
                onChange={(e) => onUpdateFeatureParams(feature.id, { shape_family: e.target.value })}
              >
                <option value="nautilus_spiral">Nautilus Spiral</option>
                <option value="organic_serpentine">Organic Serpentine</option>
                <option value="teardrop_cavity">Teardrop Cavity</option>
                <option value="folded_taper">Folded Taper</option>
                <option value="freeform_spline">Freeform 3D Spline</option>
              </select>
            </div>
            <div className="dialog-row">
              <label>Length:</label>
              <input
                type="number"
                step="0.05"
                min="0.4"
                max="3.8"
                className="onshape-input"
                value={Number(p.tunnel_length_m ?? 1.75)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { tunnel_length_m: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Turns:</label>
              <input
                type="number"
                step="0.05"
                min="0.3"
                max="2.2"
                className="onshape-input"
                value={Number(p.spiral_turns ?? 1.35)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { spiral_turns: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Material:</label>
              <select
                className="onshape-input"
                value={cad.manufacturing.material_id}
                onChange={(e) => onChangeMaterial(e.target.value)}
              >
                {materials.map((m) => (
                  <option key={m.id} value={m.id}>{m.name}</option>
                ))}
              </select>
            </div>
          </>
        )}

        {feature.kind === "loft_shell" && (
          <>
            <div className="dialog-row">
              <label>Profiles:</label>
              <div className="onshape-selection-pill">Outer Box Loft</div>
            </div>
            <div className="dialog-row">
              <label>Box Shape:</label>
              <select
                className="onshape-input"
                value={String(p.shell_style ?? "organic_loft")}
                onChange={(e) => onUpdateFeatureParams(feature.id, { shell_style: e.target.value })}
              >
                {OUTER_BOX_SHAPES.map((s) => (
                  <option key={s.value} value={s.value}>{s.label}</option>
                ))}
              </select>
            </div>
            <div className="dialog-row">
              <label>Rear Taper:</label>
              <input
                type="number"
                step="0.05"
                min="0.35"
                max="1.0"
                className="onshape-input"
                value={Number(p.rear_taper_ratio ?? 0.62)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { rear_taper_ratio: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Slant (°):</label>
              <input
                type="number"
                step="1"
                min="0"
                max="18"
                className="onshape-input"
                value={Number(p.baffle_slant_deg ?? 6)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { baffle_slant_deg: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Clearance:</label>
              <input
                type="number"
                step="2"
                min="4"
                max="50"
                className="onshape-input"
                value={Number(p.outer_clearance_mm ?? 14)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { outer_clearance_mm: Number(e.target.value) })}
              />
            </div>
          </>
        )}

        {feature.kind === "sculpt_deform" && onUpdateSculpt && (
          <>
            <div className="dialog-row">
              <label>Mode:</label>
              <div className="onshape-selection-pill">3D Drag Handles ON</div>
            </div>
            <div
              className="toggle-row"
              onClick={() => onUpdateSculpt({ conform_tunnel_to_box: !cad.sculpt.conform_tunnel_to_box })}
            >
              <div className={`toggle-switch ${cad.sculpt.conform_tunnel_to_box ? "on" : ""}`} />
              <span>Conform Tunnel to Outer Box</span>
            </div>
            <div className="dialog-row">
              <label>Top (mm):</label>
              <input
                type="number"
                step="5"
                className="onshape-input"
                value={cad.sculpt.top_stretch_mm}
                onChange={(e) => onUpdateSculpt({ top_stretch_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Base (mm):</label>
              <input
                type="number"
                step="5"
                className="onshape-input"
                value={cad.sculpt.bottom_stretch_mm}
                onChange={(e) => onUpdateSculpt({ bottom_stretch_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Width (mm):</label>
              <input
                type="number"
                step="4"
                className="onshape-input"
                value={cad.sculpt.width_stretch_mm}
                onChange={(e) => onUpdateSculpt({ width_stretch_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Belly (mm):</label>
              <input
                type="number"
                step="4"
                className="onshape-input"
                value={cad.sculpt.belly_bulge_mm}
                onChange={(e) => onUpdateSculpt({ belly_bulge_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Rear (mm):</label>
              <input
                type="number"
                step="5"
                className="onshape-input"
                value={cad.sculpt.rear_pull_mm}
                onChange={(e) => onUpdateSculpt({ rear_pull_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Top Taper:</label>
              <input
                type="number"
                step="0.05"
                min="0.5"
                max="1.35"
                className="onshape-input"
                value={cad.sculpt.top_taper_ratio}
                onChange={(e) => onUpdateSculpt({ top_taper_ratio: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Slant / Twist:</label>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4 }}>
                <input
                  type="number"
                  step="1"
                  title="Baffle Slant (deg)"
                  className="onshape-input"
                  value={cad.sculpt.baffle_slant_deg}
                  onChange={(e) => onUpdateSculpt({ baffle_slant_deg: Number(e.target.value) })}
                />
                <input
                  type="number"
                  step="2"
                  title="Twist (deg)"
                  className="onshape-input"
                  value={cad.sculpt.twist_deg}
                  onChange={(e) => onUpdateSculpt({ twist_deg: Number(e.target.value) })}
                />
              </div>
            </div>
            <div style={{ display: "flex", gap: 6, marginTop: 2 }}>
              {onConformTunnel && (
                <button type="button" className="pill-btn primary" style={{ flex: 1, justifyContent: "center", padding: "5px 6px", fontSize: 11 }} onClick={onConformTunnel}>
                  Auto-Reshape to Box
                </button>
              )}
              {onResetSculpt && (
                <button type="button" className="pill-btn" style={{ padding: "5px 8px", fontSize: 11 }} onClick={onResetSculpt}>
                  Reset
                </button>
              )}
            </div>
          </>
        )}

        {feature.kind === "shell" && (
          <>
            <div className="dialog-row">
              <label>Target:</label>
              <div className="onshape-selection-pill">Outer Shell Body</div>
            </div>
            <div className="dialog-row">
              <label>Wall (mm):</label>
              <input
                type="number"
                step="1"
                min="4"
                max="36"
                className="onshape-input"
                value={Number(p.wall_thickness_mm ?? 14)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { wall_thickness_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Material:</label>
              <select
                className="onshape-input"
                value={String(p.material_id ?? cad.manufacturing.material_id)}
                onChange={(e) => {
                  onUpdateFeatureParams(feature.id, { material_id: e.target.value });
                  onChangeMaterial(e.target.value);
                }}
              >
                {materials.map((m) => (
                  <option key={m.id} value={m.id}>{m.name}</option>
                ))}
              </select>
            </div>
          </>
        )}

        {feature.kind === "driver_cutout" && (
          <>
            <div className="dialog-row">
              <label>Face:</label>
              <div className="onshape-selection-pill">Front Baffle (+Z)</div>
            </div>
            <div className="dialog-row">
              <label>Cut Ø mm:</label>
              <input
                type="number"
                step="1"
                className="onshape-input"
                value={Number(p.cutout_mm ?? 144)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { cutout_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Flange Ø:</label>
              <input
                type="number"
                step="1"
                className="onshape-input"
                value={Number(p.flange_mm ?? 171)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { flange_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Y Offset:</label>
              <input
                type="number"
                step="2"
                className="onshape-input"
                value={Number(p.offset_y_mm ?? -52)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { offset_y_mm: Number(e.target.value) })}
              />
            </div>
            <div className="dialog-row">
              <label>Bolts:</label>
              <input
                type="number"
                min="0"
                max="12"
                className="onshape-input"
                value={Number(p.bolt_count ?? 6)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { bolt_count: Number(e.target.value) })}
              />
            </div>
          </>
        )}

        {feature.kind === "fillet_chamfer" && (
          <>
            <div className="dialog-row">
              <label>Edges:</label>
              <div className="onshape-selection-pill">Baffle Perimeter (4)</div>
            </div>
            <div className="dialog-row">
              <label>Type:</label>
              <select
                className="onshape-input"
                value={String(p.treatment ?? "roundover")}
                onChange={(e) => onUpdateFeatureParams(feature.id, { treatment: e.target.value })}
              >
                <option value="roundover">Round-Over Fillet</option>
                <option value="chamfer">45° Chamfer</option>
                <option value="sharp">Sharp 90°</option>
              </select>
            </div>
            <div className="dialog-row">
              <label>Radius:</label>
              <input
                type="number"
                min="0"
                max="45"
                className="onshape-input"
                value={Number(p.radius_mm ?? 19)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { radius_mm: Number(e.target.value) })}
              />
            </div>
          </>
        )}

        {feature.kind === "rib_pattern" && (
          <>
            <div className="dialog-row">
              <label>Region:</label>
              <div className="onshape-selection-pill">Internal Cavity</div>
            </div>
            <div className="dialog-row">
              <label>Rib Count:</label>
              <input
                type="number"
                min="0"
                max="8"
                className="onshape-input"
                value={Number(p.count ?? 3)}
                onChange={(e) => onUpdateFeatureParams(feature.id, { count: Number(e.target.value) })}
              />
            </div>
          </>
        )}

        {(feature.kind === "extrude" || feature.kind === "revolve" || feature.kind === "sketch" || feature.kind === "mirror" || feature.kind === "boolean") && (
          <>
            <div className="dialog-row">
              <label>Target:</label>
              <div className="onshape-selection-pill">{feature.kind.toUpperCase()} Entity</div>
            </div>
            {feature.kind === "extrude" && (
              <>
                <div className="dialog-row">
                  <label>Depth mm:</label>
                  <input
                    type="number"
                    className="onshape-input"
                    value={Number(p.depth_mm ?? 25)}
                    onChange={(e) => onUpdateFeatureParams(feature.id, { depth_mm: Number(e.target.value) })}
                  />
                </div>
                <div className="dialog-row">
                  <label>Mode:</label>
                  <select
                    className="onshape-input"
                    value={String(p.operation ?? "add")}
                    onChange={(e) => onUpdateFeatureParams(feature.id, { operation: e.target.value })}
                  >
                    <option value="add">Add (Boss)</option>
                    <option value="remove">Remove (Pocket)</option>
                  </select>
                </div>
              </>
            )}
            {feature.kind === "revolve" && (
              <div className="dialog-row">
                <label>Flare R:</label>
                <input
                  type="number"
                  className="onshape-input"
                  value={Number(p.outer_radius_mm ?? 44)}
                  onChange={(e) => onUpdateFeatureParams(feature.id, { outer_radius_mm: Number(e.target.value) })}
                />
              </div>
            )}
          </>
        )}

        {/* Signature Blue Toggle from Mockup */}
        <div className="toggle-row" onClick={onToggleAutoBed}>
          <div className={`toggle-switch ${cad.manufacturing.auto_adapt_bed ? "on" : ""}`} />
          <span>
            Auto-Adapt Printer ({cad.manufacturing.printer_bed_x_mm.toFixed(0)}×{cad.manufacturing.printer_bed_y_mm.toFixed(0)}×{cad.manufacturing.printer_bed_z_mm.toFixed(0)}mm)
          </span>
        </div>
      </div>
    </div>
  );
};

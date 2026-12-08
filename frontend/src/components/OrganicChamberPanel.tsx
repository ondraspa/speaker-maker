import React, { useState } from "react";
import type { MaterialSpec, Model3DResult, OrganicChamberConfig } from "../types/acoustic";

interface OrganicChamberPanelProps {
  chamber: OrganicChamberConfig;
  materials: MaterialSpec[];
  model3d?: Model3DResult;
  onChange: (next: OrganicChamberConfig) => void;
  onOptimizeOrganic: (
    shapeFamily: OrganicChamberConfig["shape_family"],
    targetF3: number,
    maxWeightKg: number,
    maxVolumeL: number,
    maxLengthM: number
  ) => void;
  onExportStl: () => void;
  onExportObj: () => void;
  optimizing: boolean;
}

export const OrganicChamberPanel: React.FC<OrganicChamberPanelProps> = ({
  chamber,
  materials,
  model3d,
  onChange,
  onOptimizeOrganic,
  onExportStl,
  onExportObj,
  optimizing,
}) => {
  const [targetF3, setTargetF3] = useState(42);
  const [maxWeightKg, setMaxWeightKg] = useState(11);
  const [maxVolL, setMaxVolL] = useState(36);
  const [maxLenM, setMaxLenM] = useState(2.2);

  const selectedMat = materials.find((m) => m.id === chamber.material_id) ?? model3d?.structure.material;
  const wt = model3d?.structure.weight_breakdown_kg;

  const updateRadius = (idx: number, val: number) => {
    const next = [...chamber.control_radii_mm];
    next[idx] = val;
    onChange({ ...chamber, control_radii_mm: next });
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Reverse-Topology Organic Shape Synthesizer */}
      <div className="card" style={{ borderColor: "#0284c7", background: "#111b2e" }}>
        <div className="card-title">
          <span>Reverse-Topology Shape Generator</span>
        </div>
        <div style={{ fontSize: 11, color: "#94a3b8" }}>
          Synthesize a new organic sound tunnel optimizing spline radii, length &amp; damping for your target F3, size &amp; weight.
        </div>
        <div className="field-grid">
          <div className="field">
            <label>Target F3 (Hz)</label>
            <input type="number" value={targetF3} onChange={(e) => setTargetF3(Number(e.target.value))} />
          </div>
          <div className="field">
            <label>Max Weight (kg)</label>
            <input type="number" step="0.5" value={maxWeightKg} onChange={(e) => setMaxWeightKg(Number(e.target.value))} />
          </div>
          <div className="field">
            <label>Max Volume (L)</label>
            <input type="number" value={maxVolL} onChange={(e) => setMaxVolL(Number(e.target.value))} />
          </div>
          <div className="field">
            <label>Max Length (m)</label>
            <input type="number" step="0.1" value={maxLenM} onChange={(e) => setMaxLenM(Number(e.target.value))} />
          </div>
        </div>
        <button
          className="pill-btn primary"
          disabled={optimizing}
          onClick={() => onOptimizeOrganic(chamber.shape_family, targetF3, maxWeightKg, maxVolL, maxLenM)}
        >
          {optimizing ? "Synthesizing Organic Shape..." : "Synthesize Optimal Organic Shape"}
        </button>
      </div>

      {/* Sound Tunnel Geometry & Organic Spline */}
      <div className="card">
        <div className="card-title">
          <span>3D Sound Tunnel Shape</span>
          {model3d && (
            <span style={{ fontSize: 11, color: "#94a3b8" }}>
              {model3d.pressure_field.tunnel_volume_l} L
            </span>
          )}
        </div>

        <div className="field-grid">
          <div className="field">
            <label>Shape Family</label>
            <select
              value={chamber.shape_family}
              onChange={(e) =>
                onChange({ ...chamber, shape_family: e.target.value as OrganicChamberConfig["shape_family"] })
              }
            >
              <option value="nautilus_spiral">Nautilus Spiral</option>
              <option value="organic_serpentine">Organic Serpentine</option>
              <option value="teardrop_cavity">Teardrop / Egg Cavity</option>
              <option value="folded_taper">Folded Tapered Tunnel</option>
              <option value="freeform_spline">Freeform 3D Helix Spline</option>
            </select>
          </div>
          <div className="field">
            <label>Outer Shell Style</label>
            <select
              value={chamber.shell_style}
              onChange={(e) =>
                onChange({ ...chamber, shell_style: e.target.value as OrganicChamberConfig["shell_style"] })
              }
            >
              <option value="organic_loft">Organic Lofted Shell</option>
              <option value="curved_box">Curved Cabinet</option>
              <option value="rectangular">Rectangular Box</option>
            </select>
          </div>
        </div>

        <div className="field-grid">
          <div className="field">
            <label><span>Length (m)</span><span>{chamber.tunnel_length_m.toFixed(2)} m</span></label>
            <input
              type="range"
              min={0.4}
              max={3.5}
              step={0.05}
              value={chamber.tunnel_length_m}
              onChange={(e) => onChange({ ...chamber, tunnel_length_m: Number(e.target.value) })}
            />
          </div>
          <div className="field">
            <label><span>Turns / Bends</span><span>{chamber.spiral_turns.toFixed(2)}</span></label>
            <input
              type="range"
              min={0.35}
              max={2.2}
              step={0.05}
              value={chamber.spiral_turns}
              onChange={(e) => onChange({ ...chamber, spiral_turns: Number(e.target.value) })}
            />
          </div>
          <div className="field">
            <label><span>Bend Radius</span><span>{chamber.bend_amplitude_mm} mm</span></label>
            <input
              type="range"
              min={30}
              max={200}
              step={5}
              value={chamber.bend_amplitude_mm}
              onChange={(e) => onChange({ ...chamber, bend_amplitude_mm: Number(e.target.value) })}
            />
          </div>
          <div className="field">
            <label><span>Aspect Ratio</span><span>{chamber.cross_section_aspect.toFixed(2)}</span></label>
            <input
              type="range"
              min={0.6}
              max={1.8}
              step={0.05}
              value={chamber.cross_section_aspect}
              onChange={(e) => onChange({ ...chamber, cross_section_aspect: Number(e.target.value) })}
            />
          </div>
        </div>

        <div style={{ fontSize: 11, color: "#94a3b8", marginTop: 2 }}>
          Organic Cross-Section Spline Radii (Throat R0 → Mouth R{chamber.control_radii_mm.length - 1}, mm):
        </div>
        <div className="field-grid">
          {chamber.control_radii_mm.map((r, idx) => (
            <div className="field" key={idx}>
              <label>
                <span>{idx === 0 ? "R0 Throat" : idx === chamber.control_radii_mm.length - 1 ? `R${idx} Mouth` : `R${idx}`}</span>
                <span>{r} mm</span>
              </label>
              <input
                type="range"
                min={20}
                max={160}
                step={2}
                value={r}
                onChange={(e) => updateRadius(idx, Number(e.target.value))}
              />
            </div>
          ))}
        </div>

        <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
          <button className="pill-btn primary" style={{ flex: 1, justifyContent: "center" }} onClick={onExportStl}>
            Export 3D .STL
          </button>
          <button className="pill-btn" style={{ flex: 1, justifyContent: "center" }} onClick={onExportObj}>
            Export 3D .OBJ
          </button>
        </div>
      </div>

      {/* Materials, Wall Thickness & Weight Modeling */}
      <div className="card">
        <div className="card-title">
          <span>Material &amp; Weight Modeling</span>
          {wt && <span style={{ color: "#4ade80" }}>{wt.total_kg} kg</span>}
        </div>

        <div className="field">
          <label>Cabinet / Tunnel Material</label>
          <select
            value={chamber.material_id}
            onChange={(e) => onChange({ ...chamber, material_id: e.target.value })}
          >
            {materials.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name} ({m.density_kg_m3} kg/m³, E={m.youngs_modulus_gpa} GPa)
              </option>
            ))}
          </select>
        </div>

        {selectedMat && (
          <div style={{ fontSize: 11, color: "#94a3b8" }}>
            {selectedMat.notes} {selectedMat.printable_3d ? " [3D-Printable]" : ""}
          </div>
        )}

        <div className="field-grid">
          <div className="field">
            <label><span>Wall Thick</span><span>{chamber.wall_thickness_mm} mm</span></label>
            <input
              type="range"
              min={4}
              max={36}
              step={1}
              value={chamber.wall_thickness_mm}
              onChange={(e) => onChange({ ...chamber, wall_thickness_mm: Number(e.target.value) })}
            />
          </div>
          <div className="field">
            <label><span>Bracing Ribs</span><span>{chamber.bracing_count}</span></label>
            <input
              type="range"
              min={0}
              max={8}
              step={1}
              value={chamber.bracing_count}
              onChange={(e) => onChange({ ...chamber, bracing_count: Number(e.target.value) })}
            />
          </div>
        </div>

        {wt && model3d && (
          <div style={{ fontSize: 11, fontFamily: "var(--font-mono)", borderTop: "1px solid #27324a", paddingTop: 6 }}>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Outer Shell</span><span>{wt.shell_kg} kg</span></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Sound Tunnel Walls</span><span>{wt.internal_tunnel_kg} kg</span></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Bracing + Stuffing</span><span>{(wt.bracing_kg + wt.stuffing_kg).toFixed(2)} kg</span></div>
            <div style={{ display: "flex", justifyContent: "space-between" }}><span>Drivers</span><span>{wt.drivers_kg} kg</span></div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#38bdf8", fontWeight: 700, marginTop: 3 }}>
              <span>Total Weight</span><span>{wt.total_kg} kg</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#fb923c", marginTop: 2 }}>
              <span>Lowest Wall Mode</span><span>{model3d.structure.lowest_wall_mode_hz} Hz</span>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", color: "#94a3b8", marginTop: 2 }}>
              <span>3D Bounding Box</span>
              <span>{model3d.bounding_box_mm.width_mm}×{model3d.bounding_box_mm.height_mm}×{model3d.bounding_box_mm.depth_mm} mm</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

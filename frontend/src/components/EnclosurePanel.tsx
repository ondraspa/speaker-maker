import React, { useState } from "react";
import type { DriverConfig, DriverSimResult, EnclosureConfig, EnclosureTopology } from "../types/acoustic";

interface EnclosurePanelProps {
  driver: DriverConfig;
  simDriver?: DriverSimResult;
  onChange: (next: EnclosureConfig) => void;
  onOptimizeTl: (targetF3: number, maxVolL: number, maxLenM: number) => void;
  optimizingTl: boolean;
}

export const EnclosurePanel: React.FC<EnclosurePanelProps> = ({
  driver,
  simDriver,
  onChange,
  onOptimizeTl,
  optimizingTl,
}) => {
  const enc = driver.enclosure;
  const metrics = simDriver?.enclosure_metrics ?? {};
  const [targetF3, setTargetF3] = useState(38);
  const [maxVolL, setMaxVolL] = useState(48);
  const [maxLenM, setMaxLenM] = useState(2.6);

  const isTl = enc.topology === "transmission_line" || enc.topology === "tapered_tl" || enc.topology === "mltl";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div className="card">
        <div className="card-title">
          <span>Enclosure Topology ({driver.id})</span>
        </div>

        <div className="field">
          <label>Topology</label>
          <select
            value={enc.topology}
            onChange={(e) => onChange({ ...enc, topology: e.target.value as EnclosureTopology })}
          >
            <option value="sealed">Sealed (Acoustic Suspension)</option>
            <option value="vented">Bass Reflex (Vented)</option>
            <option value="passive_radiator">Passive Radiator (PR)</option>
            <option value="bandpass_4th">4th-Order Bandpass</option>
            <option value="bandpass_6th">6th-Order Bandpass</option>
            <option value="transmission_line">Transmission Line (Straight / Expanding)</option>
            <option value="tapered_tl">Reverse-Tapered / Inverse-Horn TL</option>
            <option value="mltl">Mass-Loaded Transmission Line (MLTL)</option>
            <option value="infinite_baffle">Infinite Baffle / Free Air</option>
          </select>
        </div>

        {(enc.topology === "sealed" || enc.topology === "vented" || enc.topology === "passive_radiator") && (
          <div className="field-grid">
            <div className="field">
              <label><span>Volume Vb (L)</span><span>{enc.vb_l} L</span></label>
              <input
                type="range"
                min={0.5}
                max={120}
                step={0.5}
                value={enc.vb_l}
                onChange={(e) => onChange({ ...enc, vb_l: Number(e.target.value), target_qtc: null })}
              />
            </div>
            <div className="field">
              <label><span>Stuffing Factor</span><span>{enc.fill_factor.toFixed(2)}</span></label>
              <input
                type="range"
                min={1.0}
                max={1.2}
                step={0.02}
                value={enc.fill_factor}
                onChange={(e) => onChange({ ...enc, fill_factor: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {enc.topology === "vented" && (
          <div className="field-grid">
            <div className="field">
              <label><span>Tuning Fb (Hz)</span><span>{enc.fb_hz} Hz</span></label>
              <input
                type="range"
                min={20}
                max={90}
                step={1}
                value={enc.fb_hz}
                onChange={(e) => onChange({ ...enc, fb_hz: Number(e.target.value), port_length_mm: null })}
              />
            </div>
            <div className="field">
              <label><span>Port Dia (mm)</span><span>{enc.port_diameter_mm} mm</span></label>
              <input
                type="range"
                min={25}
                max={150}
                step={2}
                value={enc.port_diameter_mm}
                onChange={(e) => onChange({ ...enc, port_diameter_mm: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {enc.topology === "passive_radiator" && (
          <div className="field-grid">
            <div className="field">
              <label><span>PR Mass (g)</span><span>{enc.pr_mms_g} g</span></label>
              <input
                type="range"
                min={10}
                max={250}
                step={5}
                value={enc.pr_mms_g}
                onChange={(e) => onChange({ ...enc, pr_mms_g: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label><span>PR Vas (L)</span><span>{enc.pr_vas_l} L</span></label>
              <input
                type="range"
                min={5}
                max={120}
                step={2}
                value={enc.pr_vas_l}
                onChange={(e) => onChange({ ...enc, pr_vas_l: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {(enc.topology === "bandpass_4th" || enc.topology === "bandpass_6th") && (
          <div className="field-grid">
            <div className="field">
              <label><span>Front Vf (L)</span><span>{enc.vf_l}</span></label>
              <input type="range" min={3} max={80} step={1} value={enc.vf_l} onChange={(e) => onChange({ ...enc, vf_l: Number(e.target.value) })} />
            </div>
            <div className="field">
              <label><span>Rear Vr (L)</span><span>{enc.vr_l}</span></label>
              <input type="range" min={3} max={100} step={1} value={enc.vr_l} onChange={(e) => onChange({ ...enc, vr_l: Number(e.target.value) })} />
            </div>
            <div className="field">
              <label><span>Front Fb (Hz)</span><span>{enc.fb_front_hz}</span></label>
              <input type="range" min={35} max={160} step={2} value={enc.fb_front_hz} onChange={(e) => onChange({ ...enc, fb_front_hz: Number(e.target.value) })} />
            </div>
            {enc.topology === "bandpass_6th" && (
              <div className="field">
                <label><span>Rear Fb (Hz)</span><span>{enc.fb_rear_hz}</span></label>
                <input type="range" min={18} max={80} step={1} value={enc.fb_rear_hz} onChange={(e) => onChange({ ...enc, fb_rear_hz: Number(e.target.value) })} />
              </div>
            )}
          </div>
        )}

        {isTl && (
          <>
            <div className="field-grid">
              <div className="field">
                <label><span>Line Length (m)</span><span>{enc.tl_length_m.toFixed(2)} m</span></label>
                <input
                  type="range"
                  min={0.6}
                  max={3.5}
                  step={0.05}
                  value={enc.tl_length_m}
                  onChange={(e) => onChange({ ...enc, tl_length_m: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label><span>Driver Offset</span><span>{(enc.tl_driver_offset_ratio * 100).toFixed(0)}%</span></label>
                <input
                  type="range"
                  min={0}
                  max={0.4}
                  step={0.02}
                  value={enc.tl_driver_offset_ratio}
                  onChange={(e) => onChange({ ...enc, tl_driver_offset_ratio: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label><span>Throat Area (cm²)</span><span>{enc.tl_throat_area_cm2}</span></label>
                <input
                  type="range"
                  min={60}
                  max={600}
                  step={10}
                  value={enc.tl_throat_area_cm2}
                  onChange={(e) => onChange({ ...enc, tl_throat_area_cm2: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label><span>Mouth Area (cm²)</span><span>{enc.tl_mouth_area_cm2}</span></label>
                <input
                  type="range"
                  min={30}
                  max={600}
                  step={10}
                  value={enc.tl_mouth_area_cm2}
                  onChange={(e) => onChange({ ...enc, tl_mouth_area_cm2: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label><span>Stuffing Throat</span><span>{enc.tl_stuffing_throat_kg_m3} kg/m³</span></label>
                <input
                  type="range"
                  min={0}
                  max={25}
                  step={0.5}
                  value={enc.tl_stuffing_throat_kg_m3}
                  onChange={(e) => onChange({ ...enc, tl_stuffing_throat_kg_m3: Number(e.target.value) })}
                />
              </div>
              <div className="field">
                <label><span>Stuffing Mouth</span><span>{enc.tl_stuffing_mouth_kg_m3} kg/m³</span></label>
                <input
                  type="range"
                  min={0}
                  max={20}
                  step={0.5}
                  value={enc.tl_stuffing_mouth_kg_m3}
                  onChange={(e) => onChange({ ...enc, tl_stuffing_mouth_kg_m3: Number(e.target.value) })}
                />
              </div>
            </div>

            <div className="card" style={{ background: "#111827", marginTop: 4 }}>
              <div className="card-title">Inverse TL Optimizer (Differential Evolution)</div>
              <div className="field-grid">
                <div className="field">
                  <label>Target F3 (Hz)</label>
                  <input type="number" value={targetF3} onChange={(e) => setTargetF3(Number(e.target.value))} />
                </div>
                <div className="field">
                  <label>Max Vol (L)</label>
                  <input type="number" value={maxVolL} onChange={(e) => setMaxVolL(Number(e.target.value))} />
                </div>
              </div>
              <button
                className="pill-btn primary"
                disabled={optimizingTl}
                onClick={() => onOptimizeTl(targetF3, maxVolL, maxLenM)}
              >
                {optimizingTl ? "Solving Inverse TL..." : "Run Inverse TL Solver"}
              </button>
            </div>
          </>
        )}

        {/* Live computed enclosure diagnostics */}
        {Object.keys(metrics).length > 0 && (
          <div style={{ fontSize: 11, fontFamily: "var(--font-mono)", color: "#94a3b8", borderTop: "1px solid #27324a", paddingTop: 6 }}>
            {Object.entries(metrics).map(([k, v]) => (
              <div key={k} style={{ display: "flex", justifyContent: "space-between" }}>
                <span>{k}</span>
                <span style={{ color: "#e2e8f0" }}>{String(v)}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

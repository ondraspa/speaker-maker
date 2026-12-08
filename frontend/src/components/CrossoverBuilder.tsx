import React from "react";
import type { CrossoverConfig, DriverConfig, DriverSimResult } from "../types/acoustic";

interface CrossoverBuilderProps {
  driver: DriverConfig;
  simDriver?: DriverSimResult;
  onChange: (next: CrossoverConfig) => void;
  onAutoOptimize: (snap: "none" | "e12" | "e24") => void;
  onExportDsp: (fmt: string) => void;
  optimizing: boolean;
}

export const CrossoverBuilder: React.FC<CrossoverBuilderProps> = ({
  driver,
  simDriver,
  onChange,
  onAutoOptimize,
  onExportDsp,
  optimizing,
}) => {
  const xo = driver.crossover;
  const resolved = (simDriver?.crossover_components ?? {}) as Record<string, Record<string, number>>;
  const filt = resolved.filter ?? {};

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Visual Schematic Card */}
      <div className="card">
        <div className="card-title">
          <span>Crossover &amp; BSC Schematic ({driver.id})</span>
          <span style={{ fontSize: 11, color: "#94a3b8" }}>{xo.mode.toUpperCase()}</span>
        </div>

        <svg
          viewBox="0 0 340 108"
          style={{ width: "100%", height: 108, background: "#0a0f18", borderRadius: 6, border: "1px solid #27324a" }}
        >
          {/* Main input/ground rails */}
          <line x1="12" y1="34" x2="320" y2="34" stroke="#38bdf8" strokeWidth="2" />
          <line x1="12" y1="88" x2="320" y2="88" stroke="#64748b" strokeWidth="1.5" />
          <text x="14" y="24" fill="#94a3b8" fontSize="9">IN (+)</text>
          <text x="14" y="100" fill="#94a3b8" fontSize="9">GND</text>

          {/* BSC Block */}
          {xo.bsc_enabled && (
            <g>
              <rect x="44" y="20" width="54" height="28" rx="4" fill="#1e293b" stroke="#a78bfa" strokeWidth="1.5" />
              <text x="71" y="33" textAnchor="middle" fill="#e9d5ff" fontSize="8.5" fontWeight="bold">BSC</text>
              <text x="71" y="44" textAnchor="middle" fill="#c4b5fd" fontSize="7.5">
                {xo.mode === "passive" ? `${xo.bsc_l_mh}mH||${xo.bsc_r_ohm}Ω` : `${xo.dsp_bsc_gain_db}dB`}
              </text>
            </g>
          )}

          {/* Filter Block */}
          <g>
            <rect x="112" y="18" width="96" height="32" rx="4" fill="#1e293b" stroke="#38bdf8" strokeWidth="1.6" />
            <text x="160" y="32" textAnchor="middle" fill="#e0f2fe" fontSize="9" fontWeight="bold">
              {xo.filter_type.toUpperCase()} {xo.alignment.toUpperCase()}
            </text>
            <text x="160" y="44" textAnchor="middle" fill="#7dd3fc" fontSize="8">
              {xo.fc_hz} Hz
              {filt.l1_mh ? ` • L1:${filt.l1_mh}mH` : ""}
              {filt.c1_uf ? ` • C1:${filt.c1_uf}µF` : ""}
            </text>
            <line x1="160" y1="50" x2="160" y2="88" stroke="#38bdf8" strokeWidth="1.2" strokeDasharray="3 2" />
          </g>

          {/* L-pad / Zobel / Notch indicator */}
          {(xo.lpad_enabled || xo.zobel_enabled || xo.notch_enabled) && (
            <g>
              <rect x="220" y="20" width="50" height="28" rx="4" fill="#1e293b" stroke="#4ade80" strokeWidth="1.4" />
              <text x="245" y="33" textAnchor="middle" fill="#bbf7d0" fontSize="8">
                {[xo.notch_enabled ? "LCR" : "", xo.lpad_enabled ? "LPAD" : "", xo.zobel_enabled ? "ZOB" : ""]
                  .filter(Boolean)
                  .join("+")}
              </text>
              <line x1="245" y1="48" x2="245" y2="88" stroke="#4ade80" strokeWidth="1.2" />
            </g>
          )}

          {/* Driver symbol */}
          <g>
            <rect x="284" y="42" width="42" height="36" rx="4" fill="#0f172a" stroke="#fb923c" strokeWidth="1.8" />
            <text x="305" y="58" textAnchor="middle" fill="#fed7aa" fontSize="8.5" fontWeight="bold">
              {driver.role.slice(0, 4).toUpperCase()}
            </text>
            <text x="305" y="70" textAnchor="middle" fill="#fdba74" fontSize="7.5">
              {driver.ts.re_ohm}Ω
            </text>
            <line x1="305" y1="34" x2="305" y2="42" stroke="#38bdf8" strokeWidth="1.5" />
            <line x1="305" y1="78" x2="305" y2="88" stroke="#64748b" strokeWidth="1.5" />
          </g>
        </svg>

        <div className="field-grid">
          <div className="field">
            <label>Mode</label>
            <select
              value={xo.mode}
              onChange={(e) => onChange({ ...xo, mode: e.target.value as CrossoverConfig["mode"] })}
            >
              <option value="passive">Passive LC Network</option>
              <option value="dsp">Active DSP Biquads</option>
              <option value="none">Bypass / Direct</option>
            </select>
          </div>
          <div className="field">
            <label>Filter Type</label>
            <select
              value={xo.filter_type}
              onChange={(e) => onChange({ ...xo, filter_type: e.target.value as CrossoverConfig["filter_type"] })}
            >
              <option value="lowpass">Low-Pass</option>
              <option value="highpass">High-Pass</option>
              <option value="bandpass">Band-Pass</option>
              <option value="fullrange">Full-Range</option>
            </select>
          </div>
          <div className="field">
            <label>Alignment</label>
            <select
              value={xo.alignment}
              onChange={(e) => onChange({ ...xo, alignment: e.target.value as CrossoverConfig["alignment"] })}
            >
              <option value="bw1">1st Order (6 dB/oct)</option>
              <option value="bw2">2nd Order Butterworth</option>
              <option value="lr2">2nd Order Linkwitz-Riley</option>
              <option value="bessel2">2nd Order Bessel</option>
              <option value="bw3">3rd Order Butterworth</option>
              <option value="lr4">4th Order Linkwitz-Riley</option>
              <option value="bw4">4th Order Butterworth</option>
            </select>
          </div>
          <div className="field">
            <label>E-Series Snap</label>
            <select
              value={xo.snap_series}
              onChange={(e) => onChange({ ...xo, snap_series: e.target.value as CrossoverConfig["snap_series"] })}
            >
              <option value="none">Exact</option>
              <option value="e12">E12 Standard</option>
              <option value="e24">E24 Standard</option>
            </select>
          </div>
        </div>

        <div className="field">
          <label>
            <span>Crossover Frequency fc (Hz)</span>
            <span>{xo.fc_hz} Hz</span>
          </label>
          <input
            type="range"
            min={80}
            max={8000}
            step={20}
            value={xo.fc_hz}
            onChange={(e) =>
              onChange({
                ...xo,
                fc_hz: Number(e.target.value),
                components: { ...xo.components, l1_mh: null, c1_uf: null, l2_mh: null, c2_uf: null },
              })
            }
          />
        </div>
      </div>

      {/* BSC Card */}
      <div className="card">
        <div className="card-title">
          <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={xo.bsc_enabled}
              onChange={(e) => onChange({ ...xo, bsc_enabled: e.target.checked })}
            />
            Baffle-Step Compensation (BSC)
          </label>
        </div>

        {xo.bsc_enabled && xo.mode === "passive" && (
          <div className="field-grid">
            <div className="field">
              <label>
                <span>R_bsc (Ω)</span>
                <span>{xo.bsc_r_ohm}</span>
              </label>
              <input
                type="range"
                min={1.0}
                max={15.0}
                step={0.1}
                value={xo.bsc_r_ohm}
                onChange={(e) => onChange({ ...xo, bsc_r_ohm: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label>
                <span>L_bsc (mH)</span>
                <span>{xo.bsc_l_mh}</span>
              </label>
              <input
                type="range"
                min={0.2}
                max={6.8}
                step={0.1}
                value={xo.bsc_l_mh}
                onChange={(e) => onChange({ ...xo, bsc_l_mh: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        {xo.bsc_enabled && xo.mode === "dsp" && (
          <div className="field-grid">
            <div className="field">
              <label><span>Shelf f0 (Hz)</span><span>{xo.dsp_bsc_f0_hz}</span></label>
              <input
                type="range"
                min={100}
                max={1000}
                step={10}
                value={xo.dsp_bsc_f0_hz}
                onChange={(e) => onChange({ ...xo, dsp_bsc_f0_hz: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label><span>Shelf Gain (dB)</span><span>{xo.dsp_bsc_gain_db}</span></label>
              <input
                type="range"
                min={0}
                max={8}
                step={0.2}
                value={xo.dsp_bsc_gain_db}
                onChange={(e) => onChange({ ...xo, dsp_bsc_gain_db: Number(e.target.value) })}
              />
            </div>
          </div>
        )}
      </div>

      {/* Zobel, Notch, L-Pad / DSP Gain */}
      <div className="card">
        <div className="card-title">Compensation &amp; Level Matching</div>
        {xo.mode === "passive" ? (
          <>
            <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={xo.zobel_enabled}
                onChange={(e) => onChange({ ...xo, zobel_enabled: e.target.checked })}
              />
              Zobel RC Impedance Linearization
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={xo.notch_enabled}
                onChange={(e) => onChange({ ...xo, notch_enabled: e.target.checked })}
              />
              LCR Cone-Breakup Notch ({xo.notch_f0_hz} Hz, -{xo.notch_depth_db} dB)
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                checked={xo.lpad_enabled}
                onChange={(e) => onChange({ ...xo, lpad_enabled: e.target.checked })}
              />
              Resistive L-Pad Attenuator ({xo.lpad_atten_db} dB)
            </label>
            {xo.lpad_enabled && (
              <div className="field">
                <input
                  type="range"
                  min={0}
                  max={12}
                  step={0.5}
                  value={xo.lpad_atten_db}
                  onChange={(e) =>
                    onChange({
                      ...xo,
                      lpad_atten_db: Number(e.target.value),
                      lpad_r_series_ohm: null,
                      lpad_r_parallel_ohm: null,
                    })
                  }
                />
              </div>
            )}
          </>
        ) : (
          <div className="field-grid">
            <div className="field">
              <label><span>DSP Gain (dB)</span><span>{xo.dsp_gain_db}</span></label>
              <input
                type="range"
                min={-15}
                max={6}
                step={0.2}
                value={xo.dsp_gain_db}
                onChange={(e) => onChange({ ...xo, dsp_gain_db: Number(e.target.value) })}
              />
            </div>
            <div className="field">
              <label><span>DSP Delay (ms)</span><span>{xo.dsp_delay_ms}</span></label>
              <input
                type="range"
                min={0}
                max={2}
                step={0.01}
                value={xo.dsp_delay_ms}
                onChange={(e) => onChange({ ...xo, dsp_delay_ms: Number(e.target.value) })}
              />
            </div>
          </div>
        )}

        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 4 }}>
          <button
            className="pill-btn primary"
            disabled={optimizing}
            onClick={() => onAutoOptimize(xo.snap_series === "none" ? "e24" : xo.snap_series)}
          >
            {optimizing ? "Optimizing..." : "Auto-Optimize Xover & BSC"}
          </button>
          <button className="pill-btn" onClick={() => onExportDsp("camilladsp")}>CamillaDSP YAML</button>
          <button className="pill-btn" onClick={() => onExportDsp("minidsp")}>MiniDSP</button>
          <button className="pill-btn" onClick={() => onExportDsp("eqapo")}>EqAPO</button>
        </div>
      </div>
    </div>
  );
};

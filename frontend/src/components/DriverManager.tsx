import React, { useMemo, useState } from "react";
import { uploadMeasurementFile } from "../api/client";
import type { DriverCatalogItem, DriverConfig } from "../types/acoustic";

interface DriverManagerProps {
  drivers: DriverConfig[];
  selectedIdx: number;
  presets: DriverCatalogItem[];
  onSelect: (idx: number) => void;
  onUpdateDriver: (idx: number, next: DriverConfig) => void;
  onAddDriver: () => void;
  onRemoveDriver: (idx: number) => void;
}

export const DriverManager: React.FC<DriverManagerProps> = ({
  drivers,
  selectedIdx,
  presets,
  onSelect,
  onUpdateDriver,
  onAddDriver,
  onRemoveDriver,
}) => {
  const [brandFilter, setBrandFilter] = useState<string>("ALL");
  const [roleFilter, setRoleFilter] = useState<string>("ALL");

  const drv = drivers[selectedIdx] ?? drivers[0];
  const brands = useMemo(() => {
    const set = new Set<string>();
    presets.forEach((p) => {
      if (p.manufacturer) set.add(p.manufacturer);
    });
    return ["ALL", ...Array.from(set).sort()];
  }, [presets]);

  const filteredCatalog = useMemo(() => {
    return presets.filter((p) => {
      if (brandFilter !== "ALL" && p.manufacturer !== brandFilter) return false;
      if (roleFilter !== "ALL" && p.role !== roleFilter) return false;
      return true;
    });
  }, [presets, brandFilter, roleFilter]);

  if (!drv) return null;

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>, kind: "frd" | "zma") => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const curve = await uploadMeasurementFile(file, kind);
      onUpdateDriver(selectedIdx, { ...drv, [kind]: curve });
    } catch (err) {
      alert(`Failed to parse ${kind.toUpperCase()}: ${err}`);
    }
  };

  const applyCatalogDriver = (item: DriverCatalogItem) => {
    onUpdateDriver(selectedIdx, {
      ...drv,
      name: item.name,
      role: item.role,
      ts: { ...drv.ts, ...item.ts },
    });
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Active System Ways */}
      <div className="card">
        <div className="card-title">
          <span>Active System Ways (1–4)</span>
          {drivers.length < 4 && (
            <button className="pill-btn" style={{ padding: "2px 8px", fontSize: 11 }} onClick={onAddDriver}>
              + Add Way
            </button>
          )}
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          {drivers.map((d, idx) => (
            <button
              key={d.id + idx}
              className={`pill-btn ${idx === selectedIdx ? "active" : ""}`}
              onClick={() => onSelect(idx)}
            >
              {d.id} ({d.role})
            </button>
          ))}
        </div>

        <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", fontSize: 11.5 }}>
          <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
            <input
              type="checkbox"
              checked={drv.enabled}
              onChange={(e) => onUpdateDriver(selectedIdx, { ...drv, enabled: e.target.checked })}
            />
            Enabled
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 5 }}>
            <input
              type="checkbox"
              checked={drv.inverted_polarity}
              onChange={(e) => onUpdateDriver(selectedIdx, { ...drv, inverted_polarity: e.target.checked })}
            />
            Invert Polarity
          </label>
          {drivers.length > 1 && (
            <button
              className="pill-btn"
              style={{ marginLeft: "auto", borderColor: "#f43f5e", color: "#fda4af", padding: "2px 8px" }}
              onClick={() => onRemoveDriver(selectedIdx)}
            >
              Remove
            </button>
          )}
        </div>
      </div>

      {/* Real Manufacturer Driver Database */}
      <div className="card">
        <div className="card-title">
          <span>Real Manufacturer Models ({filteredCatalog.length})</span>
        </div>

        <div className="field-grid">
          <div className="field">
            <label>Manufacturer</label>
            <select value={brandFilter} onChange={(e) => setBrandFilter(e.target.value)}>
              {brands.map((b) => (
                <option key={b} value={b}>{b === "ALL" ? "All Brands" : b}</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Driver Type</label>
            <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
              <option value="ALL">All Roles</option>
              <option value="woofer">Woofer / Midwoofer</option>
              <option value="tweeter">Tweeter</option>
              <option value="subwoofer">Subwoofer</option>
              <option value="midrange">Midrange / Full-Range</option>
            </select>
          </div>
        </div>

        <div style={{ maxHeight: 195, overflowY: "auto", display: "flex", flexDirection: "column", gap: 5 }}>
          {filteredCatalog.map((item) => {
            const isCurrent = drv.ts.model_code && drv.ts.model_code === item.ts.model_code;
            return (
              <div
                key={item.id}
                onClick={() => applyCatalogDriver(item)}
                style={{
                  background: isCurrent ? "rgba(47, 116, 240, 0.22)" : "#0e141f",
                  border: `1px solid ${isCurrent ? "#38bdf8" : "#263144"}`,
                  borderRadius: 6,
                  padding: "6px 8px",
                  cursor: "pointer",
                  display: "flex",
                  flexDirection: "column",
                  gap: 2,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                  <strong style={{ fontSize: 11.5, color: "#f8fafc" }}>
                    {item.manufacturer ? `${item.manufacturer} ${item.model ?? ""}` : item.name}
                  </strong>
                  <span style={{ fontSize: 10, fontFamily: "var(--font-mono)", color: "#38bdf8" }}>
                    {item.role.toUpperCase()}
                  </span>
                </div>
                <div style={{ fontSize: 10.5, fontFamily: "var(--font-mono)", color: "#94a3b8" }}>
                  Fs:{item.ts.fs_hz}Hz • Qts:{item.ts.qts} • Vas:{item.ts.vas_l}L • Xmax:{item.ts.xmax_mm}mm • Ø{item.ts.diameter_mm}mm
                </div>
                {item.cone_material && (
                  <div style={{ fontSize: 10.5, color: "#4ade80" }}>
                    {item.cone_material} {item.recommended_enclosure ? `• ${item.recommended_enclosure}` : ""}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* Detailed Thiele-Small & Physical Specs */}
      <div className="card">
        <div className="card-title">
          <span>Thiele-Small &amp; Mechanical Specs</span>
          {drv.ts.manufacturer && (
            <span style={{ fontSize: 10.5, color: "#8ea0ba" }}>{drv.ts.manufacturer}</span>
          )}
        </div>
        <div className="field-grid">
          {(
            [
              ["fs_hz", "Fs (Hz)"],
              ["qts", "Qts"],
              ["qes", "Qes"],
              ["qms", "Qms"],
              ["vas_l", "Vas (L)"],
              ["sd_cm2", "Sd (cm²)"],
              ["xmax_mm", "Xmax (mm)"],
              ["re_ohm", "Re (Ω)"],
              ["le_mh", "Le (mH)"],
              ["diameter_mm", "Flange Ø (mm)"],
              ["cutout_mm", "Cutout Ø (mm)"],
              ["mounting_depth_mm", "Depth (mm)"],
            ] as const
          ).map(([key, label]) => (
            <div className="field" key={key}>
              <label>{label}</label>
              <input
                type="number"
                step="any"
                value={drv.ts[key] ?? 0}
                onChange={(e) =>
                  onUpdateDriver(selectedIdx, {
                    ...drv,
                    ts: { ...drv.ts, [key]: Number(e.target.value) },
                  })
                }
              />
            </div>
          ))}
        </div>
        <div className="field">
          <label>
            <span>Acoustic Z-Offset (Voice-Coil Depth)</span>
            <span>{drv.z_offset_mm} mm</span>
          </label>
          <input
            type="range"
            min={-20}
            max={60}
            step={1}
            value={drv.z_offset_mm}
            onChange={(e) => onUpdateDriver(selectedIdx, { ...drv, z_offset_mm: Number(e.target.value) })}
          />
        </div>
      </div>

      {/* Measured .FRD / .ZMA Upload & Hybrid Stitching */}
      <div className="card">
        <div className="card-title">Measured .FRD / .ZMA &amp; Hybrid Stitch</div>
        <div className="field-grid">
          <div className="field">
            <label>FRD {drv.frd ? `(${drv.frd.source_name})` : "(None)"}</label>
            <input type="file" accept=".frd,.txt" onChange={(e) => handleFile(e, "frd")} />
          </div>
          <div className="field">
            <label>ZMA {drv.zma ? `(${drv.zma.source_name})` : "(None)"}</label>
            <input type="file" accept=".zma,.txt" onChange={(e) => handleFile(e, "zma")} />
          </div>
        </div>
        <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <input
            type="checkbox"
            checked={drv.hybrid_stitch_enabled}
            onChange={(e) => onUpdateDriver(selectedIdx, { ...drv, hybrid_stitch_enabled: e.target.checked })}
          />
          Hybrid Stitch Sim LF + Measured FRD ({drv.stitch_low_hz}–{drv.stitch_high_hz} Hz)
        </label>
      </div>
    </div>
  );
};

import React, { useState } from "react";
import {
  Box,
  ChevronDown,
  ChevronRight,
  CircleDot,
  Crosshair,
  Cylinder,
  Eye,
  EyeOff,
  Grid,
  Layers,
  PenTool,
  Scissors,
  Sliders,
  Trash2,
} from "lucide-react";
import type { CadDocument, CadFeature, CadPartMeta, FeatureKind } from "../../types/cad";

interface FeatureTreePanelProps {
  cad: CadDocument;
  parts: CadPartMeta[];
  selectedFeatureId: string | null;
  onSelectFeature: (id: string) => void;
  onToggleVisible: (id: string) => void;
  onToggleSuppress: (id: string) => void;
  onDeleteFeature: (id: string) => void;
  onChangeRollback: (idx: number) => void;
  onChangeVariable: (name: string, val: number) => void;
}

function featureIcon(kind: FeatureKind) {
  switch (kind) {
    case "origin":
      return <Crosshair size={13} color="#94a3b8" />;
    case "datum_planes":
      return <Layers size={13} color="#38bdf8" />;
    case "sketch":
      return <PenTool size={13} color="#60a5fa" />;
    case "sweep_tunnel":
      return <Cylinder size={13} color="#38bdf8" />;
    case "loft_shell":
      return <Box size={13} color="#cbd5e1" />;
    case "sculpt_deform":
      return <Sliders size={13} color="#22d3ee" />;
    case "shell":
      return <Box size={13} color="#94a3b8" />;
    case "driver_cutout":
      return <CircleDot size={13} color="#f59e0b" />;
    case "fillet_chamfer":
      return <Sliders size={13} color="#a78bfa" />;
    case "rib_pattern":
      return <Grid size={13} color="#4ade80" />;
    default:
      return <Scissors size={13} color="#cbd5e1" />;
  }
}

export const FeatureTreePanel: React.FC<FeatureTreePanelProps> = ({
  cad,
  parts,
  selectedFeatureId,
  onSelectFeature,
  onToggleVisible,
  onToggleSuppress,
  onDeleteFeature,
  onChangeRollback,
  onChangeVariable,
}) => {
  const [partsOpen, setPartsOpen] = useState(true);
  const [varsOpen, setVarsOpen] = useState(true);

  const rollback = cad.rollback_index ?? cad.features.length;

  return (
    <aside className="feature-rail">
      {/* Feature List Header */}
      <div className="rail-section-header">
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <Layers size={14} color="#38bdf8" />
          Feature List
        </span>
        <span style={{ fontSize: 10.5, fontFamily: "var(--font-mono)", color: "#8ea0ba" }}>
          {rollback}/{cad.features.length}
        </span>
      </div>

      {/* Chronological Feature Tree + Glowing Blue Rollback Bar */}
      <div style={{ padding: "4px 0" }}>
        {cad.features.map((feat: CadFeature, idx: number) => {
          const isRolledBack = idx + 1 > rollback;
          const isSelected = feat.id === selectedFeatureId;
          const isCore = feat.kind === "origin" || feat.kind === "datum_planes";

          return (
            <React.Fragment key={feat.id}>
              <div
                className={`feature-row ${isSelected ? "selected" : ""} ${isRolledBack ? "rolled-back" : ""} ${feat.suppressed ? "suppressed" : ""}`}
                onClick={() => onSelectFeature(feat.id)}
              >
                <button
                  type="button"
                  title={feat.visible ? "Hide" : "Show"}
                  onClick={(e) => {
                    e.stopPropagation();
                    onToggleVisible(feat.id);
                  }}
                  style={{
                    background: "none",
                    border: "none",
                    padding: 0,
                    color: feat.visible ? "#94a3b8" : "#475569",
                    cursor: "pointer",
                    display: "inline-flex",
                  }}
                >
                  {feat.visible ? <Eye size={13} /> : <EyeOff size={13} />}
                </button>

                {featureIcon(feat.kind)}

                <span style={{ flex: 1, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {feat.name}
                </span>

                {!isCore && (
                  <div className="feature-actions">
                    <button
                      type="button"
                      title={feat.suppressed ? "Unsuppress" : "Suppress"}
                      onClick={(e) => {
                        e.stopPropagation();
                        onToggleSuppress(feat.id);
                      }}
                      style={{
                        background: "none",
                        border: "none",
                        color: feat.suppressed ? "#f59e0b" : "#94a3b8",
                        fontSize: 9.5,
                        cursor: "pointer",
                        padding: "0 2px",
                      }}
                    >
                      {feat.suppressed ? "ON" : "SUP"}
                    </button>
                    {["extrude", "revolve", "mirror", "boolean"].includes(feat.kind) && (
                      <button
                        type="button"
                        title="Delete Feature"
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteFeature(feat.id);
                        }}
                        style={{
                          background: "none",
                          border: "none",
                          color: "#f43f5e",
                          cursor: "pointer",
                          padding: 0,
                          display: "inline-flex",
                        }}
                      >
                        <Trash2 size={11} />
                      </button>
                    )}
                  </div>
                )}
              </div>

              {idx + 1 === rollback && <div className="rollback-bar" title="History Rollback Bar" />}
            </React.Fragment>
          );
        })}

        {/* Rollback Slider Control */}
        <div style={{ padding: "4px 12px 8px 12px" }}>
          <input
            type="range"
            min={2}
            max={cad.features.length}
            value={rollback}
            onChange={(e) => onChangeRollback(Number(e.target.value))}
            title="Drag Rollback Bar through Feature History"
            style={{ width: "100%", accentColor: "#2f74f0", height: 4 }}
          />
        </div>
      </div>

      {/* Parts (N) Section */}
      <div
        className="rail-section-header"
        style={{ cursor: "pointer", borderTop: "1px solid var(--border)" }}
        onClick={() => setPartsOpen((o) => !o)}
      >
        <span style={{ display: "flex", alignItems: "center", gap: 5 }}>
          {partsOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
          Parts ({parts.length})
        </span>
      </div>
      {partsOpen && (
        <div style={{ padding: "6px 12px", display: "flex", flexDirection: "column", gap: 5 }}>
          {parts.map((pt) => (
            <div
              key={pt.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                fontSize: 11.5,
                color: "#cbd5e1",
                padding: "3px 4px",
                borderRadius: 4,
              }}
            >
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {pt.name}
              </span>
              <span style={{ fontFamily: "var(--font-mono)", fontSize: 10.5, color: "#8ea0ba" }}>
                {pt.mass_kg} kg
              </span>
            </div>
          ))}
        </div>
      )}

      {/* Variables (#) Section */}
      <div
        className="rail-section-header"
        style={{ cursor: "pointer", borderTop: "1px solid var(--border)", marginTop: "auto" }}
        onClick={() => setVarsOpen((o) => !o)}
      >
        <span style={{ display: "flex", alignItems: "center", gap: 5 }}>
          {varsOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
          Variables (#)
        </span>
      </div>
      {varsOpen && (
        <div style={{ padding: "6px 12px 10px 12px", display: "flex", flexDirection: "column", gap: 5 }}>
          {cad.variables.map((v) => (
            <div
              key={v.name}
              style={{
                display: "grid",
                gridTemplateColumns: "1fr 62px 26px",
                alignItems: "center",
                gap: 6,
                fontFamily: "var(--font-mono)",
                fontSize: 11.5,
              }}
            >
              <span style={{ color: "#93c5fd" }}>#{v.name}</span>
              <input
                type="number"
                step="any"
                value={v.value}
                onChange={(e) => onChangeVariable(v.name, Number(e.target.value))}
                className="onshape-input"
                style={{ padding: "2px 5px", textAlign: "right" }}
              />
              <span style={{ color: "#8ea0ba", fontSize: 10.5 }}>{v.unit}</span>
            </div>
          ))}
        </div>
      )}
    </aside>
  );
};

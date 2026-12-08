import React, { useState } from "react";
import { Camera, ChevronDown } from "lucide-react";

export type CameraPreset = "iso" | "front" | "back" | "right" | "left" | "top" | "bottom";
export type HeatmapMode = "acoustic" | "overhang" | "draft" | "none";

interface ViewCube3DProps {
  onSelectPreset: (preset: CameraPreset) => void;
  showShell: boolean;
  onToggleShell: () => void;
  wireframe: boolean;
  onToggleWireframe: () => void;
  clipEnabled: boolean;
  onToggleClip: () => void;
  heatmapMode: HeatmapMode;
  onChangeHeatmap: (mode: HeatmapMode) => void;
}

export const ViewCube3D: React.FC<ViewCube3DProps> = ({
  onSelectPreset,
  showShell,
  onToggleShell,
  wireframe,
  onToggleWireframe,
  clipEnabled,
  onToggleClip,
  heatmapMode,
  onChangeHeatmap,
}) => {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div
      style={{
        position: "absolute",
        top: 12,
        right: 16,
        zIndex: 25,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: 6,
      }}
    >
      {/* Interactive SVG Isometric ViewCube matching Onshape / Mockup */}
      <svg
        width="98"
        height="92"
        viewBox="0 0 110 104"
        style={{ filter: "drop-shadow(0 6px 14px rgba(0,0,0,0.5))", cursor: "pointer" }}
      >
        {/* Subtle circular orbit ring arrows */}
        <path d="M 24 22 A 42 42 0 0 1 86 22" fill="none" stroke="#64748b" strokeWidth="1.6" />
        <polygon points="86,18 92,24 83,26" fill="#94a3b8" />
        <polygon points="24,18 18,24 27,26" fill="#94a3b8" />

        {/* TOP face */}
        <polygon
          points="55,20 84,33 55,46 26,33"
          fill="#e2e8f0"
          stroke="#475569"
          strokeWidth="1.4"
          onClick={() => onSelectPreset("top")}
        />
        <text
          x="55"
          y="36"
          textAnchor="middle"
          fontSize="9.5"
          fontWeight="700"
          fill="#1e293b"
          style={{ pointerEvents: "none" }}
        >
          TOP
        </text>

        {/* FRONT face (left visible face) */}
        <polygon
          points="26,33 55,46 55,78 26,65"
          fill="#cbd5e1"
          stroke="#475569"
          strokeWidth="1.4"
          onClick={() => onSelectPreset("front")}
        />
        <text
          x="40.5"
          y="58"
          textAnchor="middle"
          fontSize="7.5"
          fontWeight="700"
          fill="#0f172a"
          transform="rotate(24, 40.5, 56)"
          style={{ pointerEvents: "none" }}
        >
          FRONT
        </text>

        {/* RIGHT face */}
        <polygon
          points="55,46 84,33 84,65 55,78"
          fill="#94a3b8"
          stroke="#475569"
          strokeWidth="1.4"
          onClick={() => onSelectPreset("right")}
        />
        <text
          x="69.5"
          y="58"
          textAnchor="middle"
          fontSize="7.5"
          fontWeight="700"
          fill="#0f172a"
          transform="rotate(-24, 69.5, 56)"
          style={{ pointerEvents: "none" }}
        >
          RIGHT
        </text>

        {/* Clickable ISO corner hotspot */}
        <circle
          cx="55"
          cy="46"
          r="6"
          fill="#38bdf8"
          fillOpacity="0.28"
          stroke="#38bdf8"
          strokeWidth="1"
          onClick={() => onSelectPreset("iso")}
        />

        {/* Quick Left / Right / Bottom triangles */}
        <polygon points="10,50 18,45 18,55" fill="#94a3b8" onClick={() => onSelectPreset("left")} />
        <polygon points="100,50 92,45 92,55" fill="#94a3b8" onClick={() => onSelectPreset("back")} />
        <polygon points="55,95 49,87 61,87" fill="#94a3b8" onClick={() => onSelectPreset("bottom")} />
      </svg>

      {/* Camera & View Settings Dropdown Pill */}
      <div style={{ position: "relative" }}>
        <button
          className="pill-btn"
          style={{ padding: "3px 8px", fontSize: 11, background: "rgba(20,27,40,0.9)" }}
          onClick={() => setMenuOpen((v) => !v)}
        >
          <Camera size={12} />
          <ChevronDown size={11} />
        </button>

        {menuOpen && (
          <div
            style={{
              position: "absolute",
              right: 0,
              top: 28,
              width: 190,
              background: "#161e2e",
              border: "1px solid #33435e",
              borderRadius: 8,
              padding: 8,
              boxShadow: "0 12px 28px rgba(0,0,0,0.55)",
              display: "flex",
              flexDirection: "column",
              gap: 6,
              fontSize: 11.5,
            }}
          >
            <button className="pill-btn" style={{ justifyContent: "center" }} onClick={() => { onSelectPreset("iso"); setMenuOpen(false); }}>
              Reset Isometric View
            </button>
            <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
              <input type="checkbox" checked={showShell} onChange={onToggleShell} />
              Translucent Outer Shell
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
              <input type="checkbox" checked={wireframe} onChange={onToggleWireframe} />
              Wireframe Edges
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 6, cursor: "pointer" }}>
              <input type="checkbox" checked={clipEnabled} onChange={onToggleClip} />
              Section Cutaway Plane
            </label>
            <div style={{ borderTop: "1px solid #263144", paddingTop: 5 }}>
              <div style={{ fontSize: 10.5, color: "#8ea0ba", marginBottom: 4 }}>3D Heatmap Overlay</div>
              <select
                className="onshape-input"
                value={heatmapMode}
                onChange={(e) => onChangeHeatmap(e.target.value as HeatmapMode)}
              >
                <option value="acoustic">Acoustic Pressure |P|</option>
                <option value="overhang">DFM Overhang (&gt;45°)</option>
                <option value="draft">Mold Draft Angle</option>
                <option value="none">Clean Solid Shaded</option>
              </select>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

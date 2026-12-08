import React, { useRef, useState } from "react";
import type { BaffleConfig, DriverConfig } from "../types/acoustic";

interface BaffleDesignerProps {
  baffle: BaffleConfig;
  drivers: DriverConfig[];
  selectedDriverIdx: number;
  onSelectDriver: (idx: number) => void;
  onChangeBaffle: (next: BaffleConfig) => void;
  onMoveDriver: (idx: number, xMm: number, yMm: number) => void;
}

export const BaffleDesigner: React.FC<BaffleDesignerProps> = ({
  baffle,
  drivers,
  selectedDriverIdx,
  onSelectDriver,
  onChangeBaffle,
  onMoveDriver,
}) => {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [draggingIdx, setDraggingIdx] = useState<number | null>(null);

  const pad = 28;
  const viewW = baffle.width_mm + pad * 2;
  const viewH = baffle.height_mm + pad * 2;

  const clientToBaffle = (clientX: number, clientY: number) => {
    const svg = svgRef.current;
    if (!svg) return null;
    const rect = svg.getBoundingClientRect();
    const scale = Math.min(rect.width / viewW, rect.height / viewH);
    const renderedW = viewW * scale;
    const renderedH = viewH * scale;
    const offsetX = (rect.width - renderedW) / 2;
    const offsetY = (rect.height - renderedH) / 2;

    const svgX = (clientX - rect.left - offsetX) / scale;
    const svgY = (clientY - rect.top - offsetY) / scale;
    // Flip Y so (0, 0) is bottom-left of baffle
    const bx = Math.max(15, Math.min(baffle.width_mm - 15, svgX - pad));
    const by = Math.max(15, Math.min(baffle.height_mm - 15, baffle.height_mm - (svgY - pad)));
    return { x: Math.round(bx), y: Math.round(by) };
  };

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (draggingIdx === null) return;
    const pt = clientToBaffle(e.clientX, e.clientY);
    if (pt) onMoveDriver(draggingIdx, pt.x, pt.y);
  };

  const rVis = baffle.edge_treatment === "sharp" ? 0 : Math.min(baffle.edge_radius_mm, baffle.width_mm * 0.25);

  return (
    <div className="card">
      <div className="card-title">
        <span>2D Front Baffle Designer (Drag Drivers)</span>
        <span style={{ fontSize: 11, color: "#94a3b8" }}>
          f_step ≈ {Math.round(115000 / Math.max(baffle.width_mm, 40))} Hz
        </span>
      </div>

      <svg
        ref={svgRef}
        viewBox={`0 0 ${viewW} ${viewH}`}
        style={{
          width: "100%",
          height: 240,
          background: "#0a0f18",
          borderRadius: 6,
          border: "1px solid #27324a",
          touchAction: "none",
          cursor: draggingIdx !== null ? "grabbing" : "default",
        }}
        onPointerMove={handlePointerMove}
        onPointerUp={() => setDraggingIdx(null)}
        onPointerLeave={() => setDraggingIdx(null)}
      >
        {/* Outer baffle contour */}
        <rect
          x={pad}
          y={pad}
          width={baffle.width_mm}
          height={baffle.height_mm}
          rx={baffle.edge_treatment === "roundover" ? rVis : 0}
          fill="#1e293b"
          stroke="#38bdf8"
          strokeWidth={2}
        />

        {/* Edge chamfer / round-over inset line */}
        {baffle.edge_treatment !== "sharp" && rVis > 0 && (
          <rect
            x={pad + rVis}
            y={pad + rVis}
            width={Math.max(10, baffle.width_mm - 2 * rVis)}
            height={Math.max(10, baffle.height_mm - 2 * rVis)}
            fill="none"
            stroke="#f59e0b"
            strokeDasharray="5 4"
            strokeWidth={1.3}
          />
        )}

        {/* Centerline guide */}
        <line
          x1={pad + baffle.width_mm / 2}
          y1={pad}
          x2={pad + baffle.width_mm / 2}
          y2={pad + baffle.height_mm}
          stroke="#334155"
          strokeDasharray="4 4"
          strokeWidth={1}
        />

        {/* Draggable drivers */}
        {drivers.map((drv, idx) => {
          if (!drv.enabled) return null;
          const cx = pad + drv.baffle_x_mm;
          const cy = pad + (baffle.height_mm - drv.baffle_y_mm);
          const isSel = idx === selectedDriverIdx;
          return (
            <g
              key={drv.id}
              style={{ cursor: "grab" }}
              onPointerDown={(e) => {
                e.currentTarget.setPointerCapture(e.pointerId);
                onSelectDriver(idx);
                setDraggingIdx(idx);
              }}
            >
              <circle
                cx={cx}
                cy={cy}
                r={drv.ts.diameter_mm / 2}
                fill={isSel ? "rgba(56,189,248,0.22)" : "rgba(148,163,184,0.14)"}
                stroke={isSel ? "#38bdf8" : "#94a3b8"}
                strokeWidth={isSel ? 2.5 : 1.5}
              />
              <circle
                cx={cx}
                cy={cy}
                r={drv.ts.cutout_mm / 2}
                fill="#0f172a"
                stroke="#f43f5e"
                strokeDasharray="3 3"
                strokeWidth={1.2}
              />
              <text
                x={cx}
                y={cy + 3}
                textAnchor="middle"
                fill="#e2e8f0"
                fontSize={Math.max(10, Math.min(16, baffle.width_mm * 0.06))}
                style={{ pointerEvents: "none", userSelect: "none" }}
              >
                {drv.id}
              </text>
            </g>
          );
        })}

        {/* Dimension labels */}
        <text x={pad + baffle.width_mm / 2} y={viewH - 6} textAnchor="middle" fill="#94a3b8" fontSize={12}>
          W: {baffle.width_mm} mm
        </text>
      </svg>

      <div className="field-grid">
        <div className="field">
          <label>
            <span>Width (mm)</span>
            <span>{baffle.width_mm}</span>
          </label>
          <input
            type="range"
            min={100}
            max={600}
            step={5}
            value={baffle.width_mm}
            onChange={(e) => onChangeBaffle({ ...baffle, width_mm: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label>
            <span>Height (mm)</span>
            <span>{baffle.height_mm}</span>
          </label>
          <input
            type="range"
            min={150}
            max={1400}
            step={10}
            value={baffle.height_mm}
            onChange={(e) => onChangeBaffle({ ...baffle, height_mm: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label>
            <span>Depth (mm)</span>
            <span>{baffle.depth_mm}</span>
          </label>
          <input
            type="range"
            min={100}
            max={700}
            step={10}
            value={baffle.depth_mm}
            onChange={(e) => onChangeBaffle({ ...baffle, depth_mm: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label>
            <span>Edge Treatment</span>
          </label>
          <select
            value={baffle.edge_treatment}
            onChange={(e) =>
              onChangeBaffle({
                ...baffle,
                edge_treatment: e.target.value as BaffleConfig["edge_treatment"],
              })
            }
          >
            <option value="sharp">Sharp 90°</option>
            <option value="chamfer">45° Chamfer / Bevel</option>
            <option value="roundover">Round-Over (Radius R)</option>
          </select>
        </div>
      </div>

      {baffle.edge_treatment !== "sharp" && (
        <div className="field">
          <label>
            <span>{baffle.edge_treatment === "roundover" ? "Round-Over Radius R (mm)" : "Chamfer Width (mm)"}</span>
            <span>{baffle.edge_radius_mm} mm</span>
          </label>
          <input
            type="range"
            min={0}
            max={50}
            step={1}
            value={baffle.edge_radius_mm}
            onChange={(e) => onChangeBaffle({ ...baffle, edge_radius_mm: Number(e.target.value) })}
          />
        </div>
      )}

      <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12 }}>
        <input
          type="checkbox"
          checked={baffle.diffraction_enabled}
          onChange={(e) => onChangeBaffle({ ...baffle, diffraction_enabled: e.target.checked })}
        />
        Enable Baffle Diffraction Modeling
      </label>
    </div>
  );
};

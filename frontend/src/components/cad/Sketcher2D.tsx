import React, { useRef, useState } from "react";
import type { SystemDesign } from "../../types/acoustic";
import type { CadDocument } from "../../types/cad";

interface Sketcher2DProps {
  cad: CadDocument;
  design: SystemDesign;
  onUpdateControlRadii: (radiiMm: number[]) => void;
  onUpdateBaffleDims: (widthMm: number, heightMm: number) => void;
  onFinishSketch: () => void;
}

export const Sketcher2D: React.FC<Sketcher2DProps> = ({
  cad,
  design,
  onUpdateControlRadii,
  onUpdateBaffleDims,
  onFinishSketch,
}) => {
  const [plane, setPlane] = useState<"Right" | "Front">("Right");
  const [draggingPt, setDraggingPt] = useState<number | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  const sweepFeat = cad.features.find((f) => f.kind === "sweep_tunnel");
  const radii: number[] = Array.isArray(sweepFeat?.params.control_radii_mm)
    ? (sweepFeat?.params.control_radii_mm as number[])
    : design.chamber.control_radii_mm;

  const handleMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (draggingPt === null || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const sy = ((e.clientY - rect.top) / rect.height) * 420;
    // Map Y in SVG [60..360] -> radius [150..20 mm]
    const newR = Math.round(Math.max(20, Math.min(155, ((370 - sy) / 300) * 140 + 18)));
    const next = [...radii];
    next[draggingPt] = newR;
    onUpdateControlRadii(next);
  };

  // Build smooth SVG polyline/spline path for the 6 control points
  const pts = radii.map((r, idx) => {
    const x = 95 + (idx / Math.max(1, radii.length - 1)) * 530;
    const y = 370 - ((r - 18) / 140) * 300;
    return { x, y, r };
  });

  const pathD = pts
    .map((pt, i) => {
      if (i === 0) return `M ${pt.x} ${pt.y}`;
      const prev = pts[i - 1];
      const cx = (prev.x + pt.x) / 2;
      return `C ${cx} ${prev.y}, ${cx} ${pt.y}, ${pt.x} ${pt.y}`;
    })
    .join(" ");

  return (
    <div className="cad-viewport-stage" style={{ padding: 14, gap: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <button
            className={`pill-btn ${plane === "Right" ? "active" : ""}`}
            onClick={() => setPlane("Right")}
          >
            Sketch 2 — Organic Tunnel Spline (Right Plane)
          </button>
          <button
            className={`pill-btn ${plane === "Front" ? "active" : ""}`}
            onClick={() => setPlane("Front")}
          >
            Sketch 1 — Front Baffle Profile (Front Plane)
          </button>
        </div>

        <div style={{ display: "flex", gap: 10, alignItems: "center", fontSize: 11.5 }}>
          <span style={{ color: "#4ade80" }}>● Fully Constrained</span>
          <span style={{ color: "#38bdf8" }}>● Under-Constrained (Drag)</span>
          <button className="pill-btn primary" onClick={onFinishSketch}>
            ✓ Finish Sketch → 3D
          </button>
        </div>
      </div>

      {plane === "Right" ? (
        <svg
          ref={svgRef}
          viewBox="0 0 720 420"
          style={{
            flex: 1,
            width: "100%",
            background: "#0d1420",
            border: "1px solid #263144",
            borderRadius: 8,
            touchAction: "none",
          }}
          onPointerMove={handleMove}
          onPointerUp={() => setDraggingPt(null)}
          onPointerLeave={() => setDraggingPt(null)}
        >
          <defs>
            <pattern id="cadgrid" width="24" height="24" patternUnits="userSpaceOnUse">
              <path d="M 24 0 L 0 0 0 24" fill="none" stroke="#1e293b" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width="720" height="420" fill="url(#cadgrid)" />

          {/* Construction Centerline */}
          <line x1="60" y1="370" x2="660" y2="370" stroke="#4ade80" strokeDasharray="7 4" strokeWidth="1.4" />
          <text x="66" y="388" fill="#8ea0ba" fontSize="11" fontFamily="monospace">
            Centerline Axis (Throat 0% → Mouth 100%, Length = {design.chamber.tunnel_length_m.toFixed(2)} m)
          </text>

          {/* Filled Tunnel Half-Profile */}
          <path
            d={`${pathD} L ${pts[pts.length - 1].x} 370 L ${pts[0].x} 370 Z`}
            fill="rgba(56, 189, 248, 0.14)"
          />

          {/* C2 Organic Spline Curve (Blue = Draggable Under-Constrained) */}
          <path d={pathD} fill="none" stroke="#38bdf8" strokeWidth="3" />

          {/* Draggable Control Points + Driving Dimension Callouts */}
          {pts.map((pt, idx) => (
            <g
              key={idx}
              style={{ cursor: "ns-resize" }}
              onPointerDown={(e) => {
                e.currentTarget.setPointerCapture(e.pointerId);
                setDraggingPt(idx);
              }}
            >
              <line x1={pt.x} y1={pt.y} x2={pt.x} y2={370} stroke="#334155" strokeDasharray="3 3" />
              <circle cx={pt.x} cy={pt.y} r="7.5" fill="#2f74f0" stroke="#fff" strokeWidth="2" />
              <rect x={pt.x - 28} y={pt.y - 28} width="56" height="18" rx="4" fill="#161f30" stroke="#3b82f6" />
              <text x={pt.x} y={pt.y - 16} textAnchor="middle" fill="#e2e8f0" fontSize="10.5" fontFamily="monospace">
                R{idx}:{pt.r}mm
              </text>
            </g>
          ))}
        </svg>
      ) : (
        <div style={{ flex: 1, display: "grid", gridTemplateColumns: "1fr 240px", gap: 12, minHeight: 0 }}>
          <svg
            viewBox="0 0 520 420"
            style={{ width: "100%", height: "100%", background: "#0d1420", border: "1px solid #263144", borderRadius: 8 }}
          >
            <rect width="520" height="420" fill="url(#cadgrid)" />
            <line x1="260" y1="20" x2="260" y2="400" stroke="#38bdf8" strokeDasharray="6 4" />
            <line x1="60" y1="210" x2="460" y2="210" stroke="#38bdf8" strokeDasharray="6 4" />
            <rect
              x={260 - design.baffle.width_mm * 0.45}
              y={210 - design.baffle.height_mm * 0.42}
              width={design.baffle.width_mm * 0.9}
              height={design.baffle.height_mm * 0.84}
              rx={design.baffle.edge_radius_mm * 0.8}
              fill="rgba(74, 222, 128, 0.08)"
              stroke="#4ade80"
              strokeWidth="2.5"
            />
            {design.drivers.map((drv) => (
              <circle
                key={drv.id}
                cx={260 + (drv.baffle_x_mm - design.baffle.width_mm / 2) * 0.9}
                cy={210 - (drv.baffle_y_mm - design.baffle.height_mm / 2) * 0.84}
                r={(drv.ts.cutout_mm / 2) * 0.85}
                fill="none"
                stroke="#4ade80"
                strokeWidth="2"
              />
            ))}
            <text x="260" y="395" textAnchor="middle" fill="#4ade80" fontSize="12" fontFamily="monospace">
              Width = {design.baffle.width_mm} mm • Height = {design.baffle.height_mm} mm [Fully Constrained]
            </text>
          </svg>

          <div className="card">
            <div className="card-title">Driving Dimensions</div>
            <div className="field">
              <label><span>Baffle Width</span><span>{design.baffle.width_mm} mm</span></label>
              <input
                type="range"
                min={140}
                max={450}
                step={5}
                value={design.baffle.width_mm}
                onChange={(e) => onUpdateBaffleDims(Number(e.target.value), design.baffle.height_mm)}
              />
            </div>
            <div className="field">
              <label><span>Baffle Height</span><span>{design.baffle.height_mm} mm</span></label>
              <input
                type="range"
                min={220}
                max={1200}
                step={10}
                value={design.baffle.height_mm}
                onChange={(e) => onUpdateBaffleDims(design.baffle.width_mm, Number(e.target.value))}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

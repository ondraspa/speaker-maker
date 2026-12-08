import React, { useRef, useState } from "react";
import type {
  PlacementPreset,
  RoomPlacementConfig,
  SimulationResult,
  SpeakerType,
} from "../types/acoustic";

interface PlacementPanelProps {
  speakerType: SpeakerType;
  placement: RoomPlacementConfig;
  placementPresets: Record<
    string,
    {
      label: string;
      description: string;
      distance_front_wall_m: number;
      distance_side_wall_m: number;
      height_above_floor_m: number;
      listening_distance_m: number;
      wall_absorption: number;
    }
  >;
  speakerTypes: Record<
    string,
    {
      label: string;
      target_f3_hz: number;
      max_ripple_db: number;
      default_placement: string;
      description: string;
    }
  >;
  roomSim?: SimulationResult["room_placement"];
  onChangeSpeakerType: (next: SpeakerType) => void;
  onChangePlacement: (next: RoomPlacementConfig) => void;
}

export const PlacementPanel: React.FC<PlacementPanelProps> = ({
  speakerType,
  placement,
  placementPresets,
  speakerTypes,
  roomSim,
  onChangeSpeakerType,
  onChangePlacement,
}) => {
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [dragging, setDragging] = useState(false);

  const pad = 26;
  const mapW = 240;
  const mapH = 190;
  const rw = Math.max(2.0, placement.room_width_m);
  const rl = Math.max(2.5, placement.room_length_m);

  // Convert physical (side_wall_m, front_wall_m) to top-down room SVG coords
  const spkX = pad + Math.min(rw * 0.48, placement.distance_side_wall_m) / rw * mapW;
  const spkY = pad + Math.min(rl * 0.65, placement.distance_front_wall_m) / rl * mapH;
  const listX = pad + mapW * 0.5;
  const listY = Math.min(pad + mapH - 16, spkY + (placement.listening_distance_m / rl) * mapH);

  const handleDrag = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!dragging || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const sx = ((e.clientX - rect.left) / rect.width) * (mapW + pad * 2);
    const sy = ((e.clientY - rect.top) / rect.height) * (mapH + pad * 2);
    const sideM = Math.max(0.05, Math.min(rw * 0.48, ((sx - pad) / mapW) * rw));
    const frontM = Math.max(0.0, Math.min(rl * 0.65, ((sy - pad) / mapH) * rl));
    onChangePlacement({
      ...placement,
      enabled: true,
      distance_side_wall_m: Number(sideM.toFixed(2)),
      distance_front_wall_m: Number(frontM.toFixed(2)),
    });
  };

  const applyPreset = (presetKey: PlacementPreset) => {
    const p = placementPresets[presetKey];
    if (!p) {
      onChangePlacement({ ...placement, preset: presetKey });
      return;
    }
    onChangePlacement({
      ...placement,
      enabled: presetKey !== "anechoic_free_field",
      preset: presetKey,
      distance_front_wall_m: p.distance_front_wall_m,
      distance_side_wall_m: p.distance_side_wall_m,
      height_above_floor_m: p.height_above_floor_m,
      listening_distance_m: p.listening_distance_m,
      wall_absorption: p.wall_absorption,
    });
  };

  const activeTypeInfo = speakerTypes[speakerType];
  const activePresetInfo = placementPresets[placement.preset];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      {/* Speaker Type & Application Profile */}
      <div className="card">
        <div className="card-title">
          <span>Speaker Type &amp; Target</span>
          {activeTypeInfo && (
            <span style={{ color: "#4ade80", fontFamily: "var(--font-mono)" }}>
              F3 ≤ {activeTypeInfo.target_f3_hz} Hz
            </span>
          )}
        </div>
        <div className="field">
          <label>Application / Speaker Class</label>
          <select
            value={speakerType}
            onChange={(e) => onChangeSpeakerType(e.target.value as SpeakerType)}
          >
            {Object.entries(speakerTypes).map(([key, info]) => (
              <option key={key} value={key}>{info.label}</option>
            ))}
          </select>
        </div>
        {activeTypeInfo && (
          <div style={{ fontSize: 11, color: "#8ea0ba" }}>{activeTypeInfo.description}</div>
        )}
      </div>

      {/* Interactive Room Placement Map & Boundary Loading */}
      <div className="card">
        <div className="card-title">
          <span>Speaker Placement &amp; Room</span>
          {roomSim && (
            <span style={{ color: "#38bdf8", fontFamily: "var(--font-mono)" }}>
              {roomSim.lf_boundary_gain_db >= 0 ? `+${roomSim.lf_boundary_gain_db}` : roomSim.lf_boundary_gain_db} dB LF
            </span>
          )}
        </div>

        <div className="field">
          <label>Placement Environment Preset</label>
          <select
            value={placement.preset}
            onChange={(e) => applyPreset(e.target.value as PlacementPreset)}
          >
            {Object.entries(placementPresets).map(([key, info]) => (
              <option key={key} value={key}>{info.label}</option>
            ))}
          </select>
        </div>
        {activePresetInfo && (
          <div style={{ fontSize: 11, color: "#8ea0ba" }}>{activePresetInfo.description}</div>
        )}

        {/* Top-Down Interactive Room Map (Drag Speaker!) */}
        <svg
          ref={svgRef}
          viewBox={`0 0 ${mapW + pad * 2} ${mapH + pad * 2}`}
          style={{
            width: "100%",
            height: 195,
            background: "#0c121d",
            border: "1px solid #263144",
            borderRadius: 6,
            touchAction: "none",
          }}
          onPointerMove={handleDrag}
          onPointerUp={() => setDragging(false)}
          onPointerLeave={() => setDragging(false)}
        >
          {/* Room walls */}
          <rect
            x={pad}
            y={pad}
            width={mapW}
            height={mapH}
            fill="rgba(30, 41, 59, 0.35)"
            stroke="#475569"
            strokeWidth="2"
          />
          <text x={pad + mapW / 2} y={16} textAnchor="middle" fill="#8ea0ba" fontSize="10" fontFamily="monospace">
            FRONT WALL ({rw.toFixed(1)} m)
          </text>
          <text
            x={13}
            y={pad + mapH / 2}
            textAnchor="middle"
            fill="#8ea0ba"
            fontSize="9.5"
            fontFamily="monospace"
            transform={`rotate(-90, 13, ${pad + mapH / 2})`}
          >
            SIDE ({rl.toFixed(1)} m)
          </text>

          {/* SBIR Reflection Path Lines */}
          <line x1={spkX} y1={pad} x2={spkX} y2={spkY} stroke="#f59e0b" strokeDasharray="3 3" strokeWidth="1.2" />
          <line x1={pad} y1={spkY} x2={spkX} y2={spkY} stroke="#38bdf8" strokeDasharray="3 3" strokeWidth="1.2" />
          <line x1={spkX} y1={spkY} x2={listX} y2={listY} stroke="#4ade80" strokeDasharray="4 3" strokeWidth="1.2" />

          {/* Mirrored right stereo speaker ghost */}
          <circle cx={pad + mapW - (spkX - pad)} cy={spkY} r="7" fill="rgba(56,189,248,0.22)" stroke="#38bdf8" strokeDasharray="2 2" />

          {/* Listener Position */}
          <circle cx={listX} cy={listY} r="7" fill="#16a34a" stroke="#bbf7d0" strokeWidth="1.5" />
          <text x={listX} y={listY + 17} textAnchor="middle" fill="#4ade80" fontSize="9.5" fontFamily="monospace">
            Listener ({placement.listening_distance_m.toFixed(1)}m)
          </text>

          {/* Draggable Active Speaker */}
          <g
            style={{ cursor: "grab" }}
            onPointerDown={(e) => {
              e.currentTarget.setPointerCapture(e.pointerId);
              setDragging(true);
            }}
          >
            <circle cx={spkX} cy={spkY} r="10" fill="#2f74f0" stroke="#fff" strokeWidth="2" />
            <text x={spkX + 14} y={spkY + 3} fill="#e2e8f0" fontSize="9.5" fontFamily="monospace">
              dF:{placement.distance_front_wall_m.toFixed(2)}m
            </text>
          </g>
        </svg>

        <div className="field-grid">
          <div className="field">
            <label><span>Front Wall</span><span>{placement.distance_front_wall_m.toFixed(2)} m</span></label>
            <input
              type="range"
              min={0}
              max={2.5}
              step={0.02}
              value={placement.distance_front_wall_m}
              onChange={(e) => onChangePlacement({ ...placement, enabled: true, distance_front_wall_m: Number(e.target.value) })}
            />
          </div>
          <div className="field">
            <label><span>Side Wall</span><span>{placement.distance_side_wall_m.toFixed(2)} m</span></label>
            <input
              type="range"
              min={0.1}
              max={2.5}
              step={0.05}
              value={placement.distance_side_wall_m}
              onChange={(e) => onChangePlacement({ ...placement, enabled: true, distance_side_wall_m: Number(e.target.value) })}
            />
          </div>
          <div className="field">
            <label><span>Floor / Desk H</span><span>{placement.height_above_floor_m.toFixed(2)} m</span></label>
            <input
              type="range"
              min={0.12}
              max={1.8}
              step={0.03}
              value={placement.height_above_floor_m}
              onChange={(e) => onChangePlacement({ ...placement, enabled: true, height_above_floor_m: Number(e.target.value) })}
            />
          </div>
          <div className="field">
            <label><span>Wall Damping α</span><span>{placement.wall_absorption.toFixed(2)}</span></label>
            <input
              type="range"
              min={0.05}
              max={0.75}
              step={0.02}
              value={placement.wall_absorption}
              onChange={(e) => onChangePlacement({ ...placement, enabled: true, wall_absorption: Number(e.target.value) })}
            />
          </div>
        </div>

        {/* Live SBIR Notches & Room Axial Modes Summary */}
        {roomSim && roomSim.enabled && (
          <div style={{ borderTop: "1px solid #263144", paddingTop: 6, fontSize: 11, fontFamily: "var(--font-mono)", display: "flex", flexDirection: "column", gap: 3 }}>
            {roomSim.sbir_notches.map((n, i) => (
              <div key={i} style={{ display: "flex", justifyContent: "space-between", color: "#fbbf24" }}>
                <span>{n.boundary} Dip</span>
                <span>{n.frequency_hz} Hz</span>
              </div>
            ))}
            {roomSim.room_axial_modes_hz && (
              <div style={{ display: "flex", justifyContent: "space-between", color: "#8ea0ba", marginTop: 2 }}>
                <span>Room Modes (L/W/H)</span>
                <span>
                  {roomSim.room_axial_modes_hz.length_100_hz}/{roomSim.room_axial_modes_hz.width_010_hz}/{roomSim.room_axial_modes_hz.height_001_hz} Hz
                </span>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

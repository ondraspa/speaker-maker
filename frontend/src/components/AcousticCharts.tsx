import React, { useState } from "react";
import type { ConfigOverlay, SimulationResult } from "../types/acoustic";
import { PlotlyChart } from "./PlotlyChart";

export type ChartTab = "dashboard" | "spl" | "room" | "polar" | "diffraction" | "impedance" | "phase_step" | "power";

interface AcousticChartsProps {
  activeTab: ChartTab;
  result: SimulationResult | null;
  overlays: ConfigOverlay[];
}

const WAY_COLORS = ["#4ade80", "#fb923c", "#a78bfa", "#facc15"];

export const AcousticCharts: React.FC<AcousticChartsProps> = ({ activeTab, result, overlays }) => {
  const [targetCurve, setTargetCurve] = useState<"none" | "flat" | "tilt">("none");

  if (!result) {
    return (
      <div className="chart-surface" style={{ alignItems: "center", justifyContent: "center", color: "#94a3b8" }}>
        Running acoustic simulation...
      </div>
    );
  }

  const freqs = result.frequencies_hz;
  const visibleOverlays = overlays.filter((o) => o.visible);
  const ref = result.summary.reference_spl_db;

  // VituixCAD-style 2x2 Simultaneous Engineering Overview Dashboard
  if (activeTab === "dashboard") {
    return (
      <div
        className="chart-surface"
        style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gridTemplateRows: "1fr 1fr", gap: 8 }}
      >
        <PlotlyChart
          data={[
            { x: freqs, y: result.system.spl_db, name: "Anechoic SPL", type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 2.2 } },
            ...(result.room_placement?.enabled && result.system.in_room_spl_db
              ? [{ x: freqs, y: result.system.in_room_spl_db, name: "In-Room Placed SPL", type: "scatter", mode: "lines", line: { color: "#4ade80", width: 2.0 } }]
              : []),
            ...(result.drivers.length >= 2
              ? [{ x: freqs, y: result.system.inverted_null_spl_db, name: "Inv Null", type: "scatter", mode: "lines", line: { color: "#f43f5e", width: 1.2, dash: "dash" } }]
              : []),
            ...visibleOverlays.map((ov) => ({
              x: ov.result.frequencies_hz,
              y: ov.result.system.spl_db,
              name: ov.label,
              type: "scatter",
              mode: "lines",
              line: { color: ov.color, width: 1.6, dash: "dot" },
            })),
          ]}
          layout={{
            title: `System SPL (Anechoic F3=${result.summary.f3_hz ?? "—"} Hz${result.summary.in_room_f3_hz ? ` • In-Room ${result.summary.in_room_f3_hz} Hz` : ""})`,
            xaxis: { type: "log", range: [1, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "dB", range: [ref - 32, ref + 14], gridcolor: "#1e293b" },
            margin: { l: 46, r: 16, t: 30, b: 32 },
          }}
        />
        <PlotlyChart
          data={[
            { x: freqs, y: result.system.impedance_mag_ohm, name: "|Z| Ω", type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 2 } },
            { x: freqs, y: result.system.epdr_ohm, name: "EPDR Ω", type: "scatter", mode: "lines", line: { color: "#f43f5e", width: 1.5, dash: "dash" } },
          ]}
          layout={{
            title: `Impedance & EPDR (Min ${result.summary.min_impedance_ohm} / ${result.summary.epdr_min_ohm} Ω)`,
            xaxis: { type: "log", range: [1, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "Ω", rangemode: "tozero", gridcolor: "#1e293b" },
            margin: { l: 46, r: 16, t: 30, b: 32 },
          }}
        />
        <PlotlyChart
          data={[
            {
              x: freqs,
              y: result.system.group_delay_ms ?? [],
              name: "Group Delay (ms)",
              type: "scatter",
              mode: "lines",
              line: { color: "#4ade80", width: 2 },
            },
          ]}
          layout={{
            title: "System Group Delay (ms)",
            xaxis: { type: "log", range: [1, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "ms", range: [-2, 35], gridcolor: "#1e293b" },
            margin: { l: 46, r: 16, t: 30, b: 32 },
          }}
        />
        <PlotlyChart
          data={
            result.diffraction
              ? [
                  { x: freqs, y: result.diffraction.raw_diffraction_db, name: "Raw Diff", type: "scatter", mode: "lines", line: { color: "#fb923c", width: 1.8 } },
                  { x: freqs, y: result.diffraction.compensated_diffraction_db, name: "Diff + BSC", type: "scatter", mode: "lines", line: { color: "#4ade80", width: 2 } },
                ]
              : []
          }
          layout={{
            title: `Baffle Diffraction & BSC (f_step ≈ ${result.diffraction?.f_step_hz ?? "—"} Hz)`,
            xaxis: { type: "log", range: [1.3, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "dB", range: [-12, 5], gridcolor: "#1e293b" },
            margin: { l: 46, r: 16, t: 30, b: 32 },
          }}
        />
      </div>
    );
  }

  if (activeTab === "room") {
    const rp = result.room_placement;
    return (
      <div className="chart-surface" style={{ display: "grid", gridTemplateRows: "1.35fr 1fr", gap: 6 }}>
        <PlotlyChart
          data={[
            { x: freqs, y: result.system.spl_db, name: "Anechoic 4π SPL", type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 2.0, dash: "dash" } },
            {
              x: freqs,
              y: result.system.in_room_spl_db ?? result.system.spl_db,
              name: `In-Room Placed SPL (${rp?.preset ?? "anechoic"})`,
              type: "scatter",
              mode: "lines",
              line: { color: "#4ade80", width: 2.5 },
            },
          ]}
          layout={{
            title: `Anechoic vs. Placed In-Room SPL (LF Boundary Gain: ${rp?.lf_boundary_gain_db ?? 0} dB • In-Room F3: ${result.summary.in_room_f3_hz ?? result.summary.f3_hz ?? "—"} Hz)`,
            xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "SPL (dB)", range: [ref - 32, ref + 14], gridcolor: "#1e293b" },
          }}
        />
        <PlotlyChart
          data={[
            {
              x: freqs,
              y: rp?.boundary_transfer_db ?? freqs.map(() => 0),
              name: "Boundary Loading & SBIR Transfer (dB)",
              type: "scatter",
              mode: "lines",
              fill: "tozeroy",
              line: { color: "#f59e0b", width: 2.2 },
            },
          ]}
          layout={{
            title: "Room Boundary Gain & SBIR (Speaker-Boundary Interference Response)",
            xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 3.5], gridcolor: "#1e293b" },
            yaxis: { title: "Boundary Gain / Notch (dB)", range: [-12, 14], gridcolor: "#1e293b" },
          }}
        />
      </div>
    );
  }

  if (activeTab === "spl") {
    const traces: Array<Record<string, unknown>> = [
      {
        x: freqs,
        y: result.system.spl_db,
        name: "Anechoic Sum SPL",
        type: "scatter",
        mode: "lines",
        line: { color: "#38bdf8", width: 2.6 },
      },
      ...(result.room_placement?.enabled && result.system.in_room_spl_db
        ? [
            {
              x: freqs,
              y: result.system.in_room_spl_db,
              name: `In-Room Placed SPL (${result.room_placement.preset})`,
              type: "scatter",
              mode: "lines",
              line: { color: "#4ade80", width: 2.2 },
            },
          ]
        : []),
    ];

    if (targetCurve !== "none") {
      const targetY = freqs.map((f) =>
        targetCurve === "flat" ? ref : ref - 0.8 * Math.log2(Math.max(f, 20) / 1000)
      );
      traces.push({
        x: freqs,
        y: targetY,
        name: targetCurve === "flat" ? "Flat Target" : "Studio Tilt (-0.8 dB/oct)",
        type: "scatter",
        mode: "lines",
        line: { color: "#94a3b8", width: 1.3, dash: "dashdot" },
      });
    }

    if (result.drivers.length >= 2) {
      traces.push({
        x: freqs,
        y: result.system.inverted_null_spl_db,
        name: "Inverted-Polarity Null",
        type: "scatter",
        mode: "lines",
        line: { color: "#f43f5e", width: 1.4, dash: "dash" },
      });
    }

    result.drivers.forEach((drv, idx) => {
      traces.push({
        x: freqs,
        y: drv.spl_db,
        name: `${drv.id} (${drv.role})`,
        type: "scatter",
        mode: "lines",
        line: { color: WAY_COLORS[idx % WAY_COLORS.length], width: 1.5 },
      });
    });

    visibleOverlays.forEach((ov) => {
      traces.push({
        x: ov.result.frequencies_hz,
        y: ov.result.system.spl_db,
        name: `[Overlay] ${ov.label}`,
        type: "scatter",
        mode: "lines",
        line: { color: ov.color, width: 2, dash: "dot" },
      });
    });

    return (
      <div className="chart-surface" style={{ gap: 6 }}>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 6, fontSize: 11 }}>
          <span style={{ color: "#94a3b8", alignSelf: "center" }}>Target Reference:</span>
          {(["none", "flat", "tilt"] as const).map((t) => (
            <button
              key={t}
              className={`pill-btn ${targetCurve === t ? "active" : ""}`}
              style={{ padding: "2px 8px", fontSize: 11 }}
              onClick={() => setTargetCurve(t)}
            >
              {t === "none" ? "Off" : t === "flat" ? "Flat" : "-0.8 dB/oct Tilt"}
            </button>
          ))}
        </div>
        <div style={{ flex: 1, minHeight: 0 }}>
          <PlotlyChart
            data={traces}
            layout={{
              title: `Complete System SPL Response (Ref ${ref} dB, F3 = ${result.summary.f3_hz ?? "—"} Hz)`,
              xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 4.301], gridcolor: "#1e293b" },
              yaxis: { title: "SPL (dB @ 1m)", range: [ref - 35, ref + 12], gridcolor: "#1e293b" },
            }}
          />
        </div>
      </div>
    );
  }

  // CTA-2034 / Spinorama Directivity & Polar Index View
  if (activeTab === "polar") {
    const sp = result.system.spinorama;
    if (!sp) return <div className="chart-surface">No polar/directivity data.</div>;

    return (
      <div className="chart-surface" style={{ display: "grid", gridTemplateRows: "1.4fr 1fr", gap: 6 }}>
        <PlotlyChart
          data={[
            { x: freqs, y: sp.on_axis_db, name: "On-Axis (0°)", type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 2.3 } },
            { x: freqs, y: sp.listening_window_db, name: "Listening Window (LW)", type: "scatter", mode: "lines", line: { color: "#4ade80", width: 2 } },
            { x: freqs, y: sp.sound_power_db, name: "Sound Power (SP)", type: "scatter", mode: "lines", line: { color: "#f43f5e", width: 2 } },
          ]}
          layout={{
            title: "CTA-2034 / Spinorama Directivity (On-Axis, Listening Window, Sound Power)",
            xaxis: { type: "log", title: "Frequency (Hz)", range: [1.3, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "SPL (dB)", range: [ref - 30, ref + 10], gridcolor: "#1e293b" },
          }}
        />
        <PlotlyChart
          data={[
            {
              x: freqs,
              y: sp.directivity_index_db,
              name: "Sound Power Directivity Index (SP DI)",
              type: "scatter",
              mode: "lines",
              fill: "tozeroy",
              line: { color: "#a78bfa", width: 2 },
            },
          ]}
          layout={{
            title: "Directivity Index (DI = On-Axis − Sound Power)",
            xaxis: { type: "log", title: "Frequency (Hz)", range: [1.3, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "DI (dB)", range: [-2, 16], gridcolor: "#1e293b" },
          }}
        />
      </div>
    );
  }

  if (activeTab === "diffraction") {
    const diff = result.diffraction;
    if (!diff) return <div className="chart-surface">No diffraction data.</div>;

    const traces: Array<Record<string, unknown>> = [
      { x: freqs, y: diff.raw_diffraction_db, name: "Raw Baffle Diffraction (0°)", type: "scatter", mode: "lines", line: { color: "#fb923c", width: 2.2 } },
      { x: freqs, y: diff.bsc_transfer_db, name: "BSC Filter Transfer", type: "scatter", mode: "lines", line: { color: "#a78bfa", width: 1.6, dash: "dash" } },
      { x: freqs, y: diff.compensated_diffraction_db, name: "Compensated (Diffraction + BSC)", type: "scatter", mode: "lines", line: { color: "#4ade80", width: 2.3 } },
    ];

    ["15", "30", "45", "60"].forEach((ang, idx) => {
      if (diff.horizontal_polar_db[ang]) {
        traces.push({
          x: freqs,
          y: diff.horizontal_polar_db[ang],
          name: `Horiz ${ang}°`,
          type: "scatter",
          mode: "lines",
          line: { width: 1.1, dash: "dot", color: ["#38bdf8", "#818cf8", "#c084fc", "#f472b6"][idx] },
        });
      }
    });

    visibleOverlays.forEach((ov) => {
      if (ov.result.diffraction) {
        traces.push({
          x: ov.result.frequencies_hz,
          y: ov.result.diffraction.raw_diffraction_db,
          name: `[Overlay] ${ov.label} Diff`,
          type: "scatter",
          mode: "lines",
          line: { color: ov.color, width: 1.8, dash: "dashdot" },
        });
      }
    });

    return (
      <div className="chart-surface">
        <PlotlyChart
          data={traces}
          layout={{
            title: `Baffle Step Diffraction, BSC & Horizontal Polar (f_step ≈ ${diff.f_step_hz} Hz)`,
            xaxis: { type: "log", title: "Frequency (Hz)", range: [1.3, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "Relative Response (dB)", range: [-18, 6], gridcolor: "#1e293b" },
          }}
        />
      </div>
    );
  }

  if (activeTab === "impedance") {
    const traces: Array<Record<string, unknown>> = [
      { x: freqs, y: result.system.impedance_mag_ohm, name: "System |Z| (Ω)", type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 2.4 } },
      { x: freqs, y: result.system.epdr_ohm, name: `EPDR (Min ${result.summary.epdr_min_ohm} Ω)`, type: "scatter", mode: "lines", line: { color: "#f43f5e", width: 1.8, dash: "dash" } },
      { x: freqs, y: result.system.impedance_phase_deg, name: "Impedance Phase (°)", type: "scatter", mode: "lines", yaxis: "y2", line: { color: "#facc15", width: 1.2 } },
    ];

    visibleOverlays.forEach((ov) => {
      traces.push({
        x: ov.result.frequencies_hz,
        y: ov.result.system.impedance_mag_ohm,
        name: `[Overlay] ${ov.label} |Z|`,
        type: "scatter",
        mode: "lines",
        line: { color: ov.color, width: 1.8, dash: "dot" },
      });
    });

    return (
      <div className="chart-surface">
        <PlotlyChart
          data={traces}
          layout={{
            title: `System Impedance & EPDR (Min |Z| = ${result.summary.min_impedance_ohm} Ω @ ${result.summary.min_impedance_hz} Hz)`,
            xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "Impedance / EPDR (Ω)", rangemode: "tozero", gridcolor: "#1e293b" },
            yaxis2: { title: "Phase (deg)", overlaying: "y", side: "right", range: [-90, 90], showgrid: false },
          }}
        />
      </div>
    );
  }

  if (activeTab === "phase_step") {
    const phaseTraces: Array<Record<string, unknown>> = [
      { x: freqs, y: result.system.phase_deg, name: "System Phase", type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 2 } },
      ...result.drivers.map((drv, idx) => ({
        x: freqs,
        y: drv.phase_deg,
        name: `${drv.id} Phase`,
        type: "scatter",
        mode: "lines",
        line: { color: WAY_COLORS[idx % WAY_COLORS.length], width: 1.3 },
      })),
    ];

    return (
      <div className="chart-surface" style={{ display: "grid", gridTemplateRows: "1fr 1fr", gridTemplateColumns: "1fr 1fr", gap: 6 }}>
        <div style={{ gridColumn: "1 / span 2", minHeight: 0 }}>
          <PlotlyChart
            data={phaseTraces}
            layout={{
              title: "Driver & System Acoustic Phase (deg)",
              xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 4.301], gridcolor: "#1e293b" },
              yaxis: { title: "Phase (°)", range: [-185, 185], gridcolor: "#1e293b" },
            }}
          />
        </div>
        <PlotlyChart
          data={[
            { x: freqs, y: result.system.group_delay_ms ?? [], name: "Group Delay (ms)", type: "scatter", mode: "lines", line: { color: "#fb923c", width: 2 } },
          ]}
          layout={{
            title: "Group Delay (ms)",
            xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 4.301], gridcolor: "#1e293b" },
            yaxis: { title: "ms", range: [-2, 40], gridcolor: "#1e293b" },
          }}
        />
        <PlotlyChart
          data={[
            { x: result.system.time_ms, y: result.system.impulse_response, name: "Impulse", type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 1.5 } },
            { x: result.system.time_ms, y: result.system.step_response, name: "Step", type: "scatter", mode: "lines", line: { color: "#4ade80", width: 2.1 } },
          ]}
          layout={{
            title: "Impulse & Step Response (Z-Offset Aligned)",
            xaxis: { title: "Time (ms)", gridcolor: "#1e293b" },
            yaxis: { title: "Amplitude", range: [-1.1, 1.1], gridcolor: "#1e293b" },
          }}
        />
      </div>
    );
  }

  // Power & Mechanical Limits
  const excTraces: Array<Record<string, unknown>> = [];
  const velTraces: Array<Record<string, unknown>> = [];

  result.drivers.forEach((drv, idx) => {
    const col = WAY_COLORS[idx % WAY_COLORS.length];
    excTraces.push({ x: freqs, y: drv.excursion_mm, name: `${drv.id} Excursion (Xmax=${drv.xmax_mm}mm)`, type: "scatter", mode: "lines", line: { color: col, width: 2 } });
    excTraces.push({ x: [10, 500], y: [drv.xmax_mm, drv.xmax_mm], name: `${drv.id} Xmax`, type: "scatter", mode: "lines", line: { color: col, width: 1, dash: "dot" } });
    if (drv.max_port_velocity_ms > 0.05) {
      velTraces.push({ x: freqs, y: drv.port_velocity_ms, name: `${drv.id} Vent Vel`, type: "scatter", mode: "lines", line: { color: "#38bdf8", width: 2 } });
    }
  });

  velTraces.push({ x: [10, 500], y: [17, 17], name: "Chuffing Limit (17 m/s)", type: "scatter", mode: "lines", line: { color: "#f43f5e", width: 1.5, dash: "dash" } });

  return (
    <div className="chart-surface" style={{ display: "grid", gridTemplateRows: "1fr 1fr", gap: 6 }}>
      <PlotlyChart
        data={excTraces}
        layout={{
          title: `Cone Excursion vs. Xmax @ ${result.summary.input_power_w} W`,
          xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 2.7], gridcolor: "#1e293b" },
          yaxis: { title: "Excursion (mm)", rangemode: "tozero", gridcolor: "#1e293b" },
        }}
      />
      <PlotlyChart
        data={velTraces}
        layout={{
          title: `Port / Vent Air Velocity @ ${result.summary.input_power_w} W`,
          xaxis: { type: "log", title: "Frequency (Hz)", range: [1, 2.7], gridcolor: "#1e293b" },
          yaxis: { title: "Velocity (m/s)", rangemode: "tozero", gridcolor: "#1e293b" },
        }}
      />
    </div>
  );
};

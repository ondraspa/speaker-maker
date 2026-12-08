import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Pause, Play, Scissors, Box, Activity, AlertTriangle } from "lucide-react";
import type { DiagnosticIssue, Model3DResult } from "../types/acoustic";
import { PlotlyChart } from "./PlotlyChart";

interface Speaker3DViewerProps {
  model3d?: Model3DResult;
  diagnostics?: {
    health_score: number;
    critical_count: number;
    warning_count: number;
    issues: DiagnosticIssue[];
  };
}

function pressureToRgb(val: number): [number, number, number] {
  // COMSOL-inspired rainbow-thermal acoustic pressure palette
  const v = Math.max(0, Math.min(1, val));
  if (v < 0.25) {
    const t = v / 0.25;
    return [0.06, 0.22 + 0.52 * t, 0.78 + 0.22 * t];
  }
  if (v < 0.55) {
    const t = (v - 0.25) / 0.3;
    return [0.06 + 0.88 * t, 0.74 + 0.22 * t, 1.0 - 0.86 * t];
  }
  const t = (v - 0.55) / 0.45;
  return [0.96, 0.96 - 0.82 * t, 0.14 - 0.1 * t];
}

export const Speaker3DViewer: React.FC<Speaker3DViewerProps> = ({ model3d, diagnostics }) => {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const [freqIdx, setFreqIdx] = useState(18);
  const [showShell, setShowShell] = useState(true);
  const [wireframe, setWireframe] = useState(false);
  const [clipEnabled, setClipEnabled] = useState(false);
  const [clipPos, setClipPos] = useState(0); // mm along X
  const [animating, setAnimating] = useState(false);
  const [rightTab, setRightTab] = useState<"diagnostics" | "tunnel_map">("diagnostics");

  const freqs = model3d?.pressure_field.field_freqs_hz ?? [];
  const activeFreqHz = freqs[Math.min(freqIdx, Math.max(0, freqs.length - 1))] ?? 120;

  const camStateRef = useRef({
    yaw: 0.72,
    pitch: 0.32,
    distance: 660,
    dragging: false,
    lastX: 0,
    lastY: 0,
  });
  const renderTriggerRef = useRef<(() => void) | null>(null);

  const setCameraPreset = (preset: "iso" | "front" | "side" | "top") => {
    const st = camStateRef.current;
    if (preset === "iso") {
      st.yaw = 0.72;
      st.pitch = 0.32;
      st.distance = 660;
    } else if (preset === "front") {
      st.yaw = 0.0;
      st.pitch = 0.0;
      st.distance = 640;
    } else if (preset === "side") {
      st.yaw = Math.PI / 2;
      st.pitch = 0.0;
      st.distance = 640;
    } else if (preset === "top") {
      st.yaw = 0.0;
      st.pitch = 1.48;
      st.distance = 680;
    }
    renderTriggerRef.current?.();
  };

  useEffect(() => {
    const container = mountRef.current;
    if (!container || !model3d) return;

    const width = container.clientWidth || 640;
    const height = container.clientHeight || 460;

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#090d14");

    const camera = new THREE.PerspectiveCamera(40, width / height, 1, 6000);
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.localClippingEnabled = true;
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    // CAD Studio Three-Point Lighting
    scene.add(new THREE.AmbientLight(0xdbeafe, 0.55));
    const keyLight = new THREE.DirectionalLight(0xffffff, 1.0);
    keyLight.position.set(420, 620, 520);
    scene.add(keyLight);
    const rimLight = new THREE.DirectionalLight(0x38bdf8, 0.5);
    rimLight.position.set(-420, -240, -360);
    scene.add(rimLight);

    // CAD Floor Grid + XYZ Axes Gizmo
    const grid = new THREE.GridHelper(900, 18, 0x1e293b, 0x131b2b);
    grid.position.y = -Math.max(180, model3d.bounding_box_mm.height_mm * 0.55);
    scene.add(grid);
    const axes = new THREE.AxesHelper(90);
    axes.position.set(-220, grid.position.y + 2, -220);
    scene.add(axes);

    // Interactive Section Clipping Plane
    const clipPlanes = clipEnabled ? [new THREE.Plane(new THREE.Vector3(-1, 0, 0), clipPos)] : [];

    // 1. Internal Sound Tunnel Mesh
    const tm = model3d.tunnel_mesh;
    const tGeo = new THREE.BufferGeometry();
    tGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(tm.vertices_mm.flat()), 3));
    tGeo.setIndex(tm.faces.flat());

    const pf = model3d.pressure_field.pressure_field_norm;
    const fCol = Math.min(freqIdx, Math.max(0, (pf[0]?.length ?? 1) - 1));
    const nSeg = pf.length;
    const basePressures = new Float32Array(tm.vertices_mm.length);
    const colors = new Float32Array(tm.vertices_mm.length * 3);

    const paintColors = (phaseScale: number) => {
      for (let i = 0; i < tm.vertices_mm.length; i++) {
        const u = tm.vertex_u[i] ?? 0;
        const segIdx = Math.min(nSeg - 1, Math.max(0, Math.round(u * (nSeg - 1))));
        const pVal = pf[segIdx]?.[fCol] ?? 0.3;
        basePressures[i] = pVal;
        const modulated = animating ? Math.abs(pVal * phaseScale) : pVal;
        const [r, g, b] = pressureToRgb(modulated);
        colors[i * 3] = r;
        colors[i * 3 + 1] = g;
        colors[i * 3 + 2] = b;
      }
      const attr = tGeo.getAttribute("color") as THREE.BufferAttribute | undefined;
      if (attr) {
        attr.needsUpdate = true;
      } else {
        tGeo.setAttribute("color", new THREE.BufferAttribute(colors, 3));
      }
    };

    paintColors(1.0);
    tGeo.computeVertexNormals();

    const tMat = new THREE.MeshStandardMaterial({
      vertexColors: true,
      roughness: 0.36,
      metalness: 0.14,
      side: THREE.DoubleSide,
      wireframe,
      clippingPlanes: clipPlanes,
    });
    const tunnelObj = new THREE.Mesh(tGeo, tMat);
    scene.add(tunnelObj);

    // 2. Outer Shell Mesh (X-Ray / Section-Cuttable)
    let shellObj: THREE.Mesh | null = null;
    if (showShell) {
      const sm = model3d.shell_mesh;
      const sGeo = new THREE.BufferGeometry();
      sGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(sm.vertices_mm.flat()), 3));
      sGeo.setIndex(sm.faces.flat());
      sGeo.computeVertexNormals();
      const sMat = new THREE.MeshPhysicalMaterial({
        color: 0x94a3b8,
        transparent: true,
        opacity: wireframe ? 0.35 : 0.22,
        roughness: 0.22,
        metalness: 0.12,
        depthWrite: false,
        side: THREE.DoubleSide,
        wireframe,
        clippingPlanes: clipPlanes,
      });
      shellObj = new THREE.Mesh(sGeo, sMat);
      scene.add(shellObj);
    }

    const renderScene = () => {
      const st = camStateRef.current;
      const r = st.distance;
      camera.position.set(
        r * Math.cos(st.pitch) * Math.sin(st.yaw),
        r * Math.sin(st.pitch),
        r * Math.cos(st.pitch) * Math.cos(st.yaw)
      );
      camera.lookAt(0, 0, 0);
      renderer.render(scene, camera);
    };

    renderTriggerRef.current = renderScene;
    renderScene();

    let rafId: number | null = null;
    let tPhase = 0;
    if (animating) {
      const loop = () => {
        tPhase += 0.085;
        paintColors(Math.cos(tPhase));
        renderScene();
        rafId = requestAnimationFrame(loop);
      };
      rafId = requestAnimationFrame(loop);
    }

    const onDown = (e: PointerEvent) => {
      camStateRef.current.dragging = true;
      camStateRef.current.lastX = e.clientX;
      camStateRef.current.lastY = e.clientY;
    };
    const onMove = (e: PointerEvent) => {
      if (!camStateRef.current.dragging) return;
      const dx = e.clientX - camStateRef.current.lastX;
      const dy = e.clientY - camStateRef.current.lastY;
      camStateRef.current.lastX = e.clientX;
      camStateRef.current.lastY = e.clientY;
      camStateRef.current.yaw -= dx * 0.008;
      camStateRef.current.pitch = Math.max(-1.45, Math.min(1.45, camStateRef.current.pitch + dy * 0.008));
      renderScene();
    };
    const onUp = () => {
      camStateRef.current.dragging = false;
    };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      camStateRef.current.distance = Math.max(180, Math.min(2200, camStateRef.current.distance + e.deltaY * 0.5));
      renderScene();
    };

    const dom = renderer.domElement;
    dom.addEventListener("pointerdown", onDown);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    dom.addEventListener("wheel", onWheel, { passive: false });

    const obs = new ResizeObserver(() => {
      if (!mountRef.current) return;
      const w = mountRef.current.clientWidth || 640;
      const h = mountRef.current.clientHeight || 460;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      renderScene();
    });
    obs.observe(container);

    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      renderTriggerRef.current = null;
      obs.disconnect();
      dom.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      dom.removeEventListener("wheel", onWheel);
      tGeo.dispose();
      tMat.dispose();
      if (shellObj) {
        shellObj.geometry.dispose();
        (shellObj.material as THREE.Material).dispose();
      }
      renderer.dispose();
    };
  }, [model3d, freqIdx, showShell, wireframe, clipEnabled, clipPos, animating]);

  const jumpToFrequency = (hz: number) => {
    if (!freqs.length) return;
    let best = 0;
    let bestDiff = Infinity;
    freqs.forEach((f, i) => {
      const d = Math.abs(f - hz);
      if (d < bestDiff) {
        bestDiff = d;
        best = i;
      }
    });
    setFreqIdx(best);
  };

  if (!model3d) {
    return (
      <div className="chart-surface" style={{ alignItems: "center", justifyContent: "center", color: "#94a3b8" }}>
        Building 3D organic resonance chamber model...
      </div>
    );
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "1.45fr 1fr", gap: 10, flex: 1, minHeight: 0 }}>
      {/* Left: Commercial CAD/CAE 3D Viewport */}
      <div className="chart-surface" style={{ position: "relative", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6, flexWrap: "wrap" }}>
          <div style={{ display: "flex", gap: 4 }}>
            {(["iso", "front", "side", "top"] as const).map((p) => (
              <button key={p} className="pill-btn" style={{ padding: "3px 8px", fontSize: 10.5 }} onClick={() => setCameraPreset(p)}>
                {p.toUpperCase()}
              </button>
            ))}
          </div>

          <div style={{ display: "flex", gap: 8, fontSize: 11.5, alignItems: "center", flexWrap: "wrap" }}>
            <button
              className={`pill-btn ${animating ? "active" : ""}`}
              style={{ padding: "3px 8px", fontSize: 11 }}
              onClick={() => setAnimating((a) => !a)}
            >
              {animating ? <Pause size={12} /> : <Play size={12} />}
              {animating ? "Pause Wave" : "Animate Wave"}
            </button>
            <label style={{ display: "flex", alignItems: "center", gap: 4, cursor: "pointer" }}>
              <input type="checkbox" checked={showShell} onChange={(e) => setShowShell(e.target.checked)} />
              <Box size={12} /> Shell
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 4, cursor: "pointer" }}>
              <input type="checkbox" checked={wireframe} onChange={(e) => setWireframe(e.target.checked)} />
              Wire
            </label>
            <label style={{ display: "flex", alignItems: "center", gap: 4, cursor: "pointer" }}>
              <input type="checkbox" checked={clipEnabled} onChange={(e) => setClipEnabled(e.target.checked)} />
              <Scissors size={12} /> Section Cut
            </label>
          </div>
        </div>

        {/* Viewport Container + Overlaid Thermal Colorbar Legend */}
        <div style={{ position: "relative", flex: 1, minHeight: 260, borderRadius: 6, overflow: "hidden" }}>
          <div ref={mountRef} style={{ width: "100%", height: "100%", cursor: "grab" }} />
          <div
            style={{
              position: "absolute",
              right: 10,
              top: 10,
              background: "rgba(9, 13, 20, 0.82)",
              border: "1px solid #27324a",
              borderRadius: 6,
              padding: "6px 8px",
              fontSize: 10,
              fontFamily: "var(--font-mono)",
              pointerEvents: "none",
            }}
          >
            <div style={{ color: "#94a3b8", marginBottom: 4 }}>|P(x, f)| Norm</div>
            <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <div
                style={{
                  width: 10,
                  height: 82,
                  borderRadius: 3,
                  background: "linear-gradient(to top, #0f38c7, #0fbdf2, #4ade80, #facc15, #f43f5e)",
                }}
              />
              <div style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", height: 82 }}>
                <span style={{ color: "#fda4af" }}>1.0 Peak</span>
                <span style={{ color: "#fde047" }}>0.5</span>
                <span style={{ color: "#7dd3fc" }}>0.0 Node</span>
              </div>
            </div>
          </div>
        </div>

        {/* Frequency Scrubber & Optional Section-Cut Plane Slider */}
        <div style={{ background: "#0e1420", border: "1px solid #27324a", borderRadius: 6, padding: "7px 10px", display: "flex", flexDirection: "column", gap: 6 }}>
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11.5, marginBottom: 2 }}>
              <span>Standing-Wave Frequency: <strong style={{ color: "#fb923c" }}>{activeFreqHz.toFixed(1)} Hz</strong></span>
              <span style={{ color: "#94a3b8" }}>Drag to Orbit • Scroll to Zoom</span>
            </div>
            <input
              type="range"
              min={0}
              max={Math.max(0, freqs.length - 1)}
              value={freqIdx}
              onChange={(e) => setFreqIdx(Number(e.target.value))}
              style={{ width: "100%", accentColor: "#fb923c" }}
            />
          </div>
          {clipEnabled && (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
                <span>Section Cutaway Plane (X): <strong>{clipPos} mm</strong></span>
              </div>
              <input
                type="range"
                min={-160}
                max={160}
                step={2}
                value={clipPos}
                onChange={(e) => setClipPos(Number(e.target.value))}
                style={{ width: "100%", accentColor: "#38bdf8" }}
              />
            </div>
          )}
        </div>
      </div>

      {/* Right: Switchable Diagnostics OR Tunnel Area/Spectrogram Panel */}
      <div className="chart-surface" style={{ overflowY: "auto", gap: 8 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
          <div style={{ display: "flex", gap: 6 }}>
            <button
              className={`pill-btn ${rightTab === "diagnostics" ? "active" : ""}`}
              style={{ padding: "4px 9px", fontSize: 11 }}
              onClick={() => setRightTab("diagnostics")}
            >
              <AlertTriangle size={12} /> Resonances &amp; Problems
            </button>
            <button
              className={`pill-btn ${rightTab === "tunnel_map" ? "active" : ""}`}
              style={{ padding: "4px 9px", fontSize: 11 }}
              onClick={() => setRightTab("tunnel_map")}
            >
              <Activity size={12} /> Tunnel Profile S(x)
            </button>
          </div>
          {diagnostics && (
            <span
              className="metric-pill"
              style={{
                borderColor: diagnostics.health_score >= 80 ? "#4ade80" : diagnostics.health_score >= 55 ? "#fb923c" : "#f43f5e",
              }}
            >
              Score: <strong>{diagnostics.health_score}/100</strong>
            </span>
          )}
        </div>

        {rightTab === "diagnostics" ? (
          <>
            <div style={{ fontSize: 11, color: "#94a3b8" }}>
              Click any resonance issue or wall mode to jump the 3D heatmap to that frequency.
            </div>
            {diagnostics?.issues.map((issue) => {
              const borderCol =
                issue.severity === "critical" ? "#f43f5e" : issue.severity === "warning" ? "#fb923c" : "#38bdf8";
              return (
                <div
                  key={issue.id}
                  onClick={() => jumpToFrequency(issue.frequency_hz)}
                  style={{
                    background: "#1a2234",
                    borderLeft: `3px solid ${borderCol}`,
                    borderRadius: 6,
                    padding: "8px 10px",
                    cursor: "pointer",
                    display: "flex",
                    flexDirection: "column",
                    gap: 3,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                    <strong style={{ fontSize: 12, color: "#f8fafc" }}>{issue.title}</strong>
                    <span style={{ fontSize: 10.5, fontFamily: "var(--font-mono)", color: borderCol }}>
                      {issue.magnitude}
                    </span>
                  </div>
                  <div style={{ fontSize: 11, color: "#cbd5e1" }}>{issue.detail}</div>
                  <div style={{ fontSize: 11, color: "#4ade80" }}>Fix: {issue.recommendation}</div>
                </div>
              );
            })}

            <div className="card" style={{ marginTop: 4 }}>
              <div className="card-title">Wall Structural Bending Modes ({model3d.structure.material.name})</div>
              <table className="data-table">
                <thead>
                  <tr><th>Panel</th><th>f(1,1)</th><th>f(1,2)</th><th>Q</th></tr>
                </thead>
                <tbody>
                  {model3d.structure.wall_modes.map((m) => (
                    <tr key={m.panel} onClick={() => jumpToFrequency(m.mode_11_hz)} style={{ cursor: "pointer" }}>
                      <td>{m.panel}</td>
                      <td style={{ color: m.severity === "critical" ? "#f43f5e" : m.severity === "warning" ? "#fb923c" : "#4ade80" }}>
                        {m.mode_11_hz} Hz
                      </td>
                      <td>{m.mode_12_hz} Hz</td>
                      <td>{m.damping_q}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div style={{ display: "grid", gridTemplateRows: "1fr 1fr", gap: 8, flex: 1, minHeight: 380 }}>
            <PlotlyChart
              data={[
                {
                  x: model3d.pressure_field.axial_u.map((u) => Math.round(u * 100)),
                  y: model3d.pressure_field.areas_cm2,
                  name: "Area S(x) cm²",
                  type: "scatter",
                  mode: "lines",
                  fill: "tozeroy",
                  line: { color: "#38bdf8", width: 2.2 },
                },
              ]}
              layout={{
                title: "Organic Sound Tunnel Cross-Sectional Area S(x)",
                xaxis: { title: "Tunnel Position (% Throat → Mouth)", gridcolor: "#1e293b" },
                yaxis: { title: "Area (cm²)", rangemode: "tozero", gridcolor: "#1e293b" },
                margin: { l: 50, r: 20, t: 34, b: 40 },
              }}
            />
            <PlotlyChart
              data={[
                {
                  x: model3d.pressure_field.axial_u.map((u) => Math.round(u * 100)),
                  y: model3d.pressure_field.pressure_field_norm.map((row) => row[Math.min(freqIdx, row.length - 1)] ?? 0),
                  name: `|P(x)| @ ${activeFreqHz.toFixed(0)} Hz`,
                  type: "scatter",
                  mode: "lines",
                  fill: "tozeroy",
                  line: { color: "#fb923c", width: 2.2 },
                },
              ]}
              layout={{
                title: `Standing-Wave Pressure Profile Along Tunnel @ ${activeFreqHz.toFixed(1)} Hz`,
                xaxis: { title: "Tunnel Position (% Throat → Mouth)", gridcolor: "#1e293b" },
                yaxis: { title: "Normalized |P|", range: [0, 1.08], gridcolor: "#1e293b" },
                margin: { l: 50, r: 20, t: 34, b: 40 },
              }}
            />
          </div>
        )}
      </div>
    </div>
  );
};

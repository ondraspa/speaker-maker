import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Move, Pause, Play, Scissors } from "lucide-react";
import type { CadDocument, CadEvaluationPayload, DfmReport, Handle3D } from "../../types/cad";
import { ViewCube3D, type CameraPreset, type HeatmapMode } from "./ViewCube3D";

interface Viewport3DCadProps {
  cad: CadDocument;
  cadEval: CadEvaluationPayload | null;
  dfm: DfmReport | null;
  mode?: "part_studio" | "dfm_cnc" | "dfm_fdm" | "dfm_assembly";
  explodePct?: number;
  freqIdx?: number;
  onChangeFreqIdx?: (idx: number) => void;
  showHandles?: boolean;
  onToggleHandles?: () => void;
  onDragHandleCommit?: (handleId: string, nextValue: number) => void;
  onUnfoldPreserve?: () => void;
  children?: React.ReactNode; // Optional floating FeatureDialog
}

function acousticRgb(vRaw: number): [number, number, number] {
  // Glowing cyan -> warm gold -> bright coral-orange matching ui_mockup_cad_studio
  const v = Math.max(0, Math.min(1, vRaw));
  if (v < 0.45) {
    const t = v / 0.45;
    return [0.04 + 0.14 * t, 0.55 + 0.35 * t, 0.88 + 0.1 * t];
  }
  if (v < 0.75) {
    const t = (v - 0.45) / 0.3;
    return [0.18 + 0.78 * t, 0.90 - 0.16 * t, 0.98 - 0.78 * t];
  }
  const t = (v - 0.75) / 0.25;
  return [0.96 + 0.03 * t, 0.74 - 0.38 * t, 0.20 - 0.12 * t];
}

function overhangRgb(deg: number, limit: number): [number, number, number] {
  if (deg <= limit * 0.72) return [0.18, 0.78, 0.36]; // Green PASS
  if (deg <= limit) return [0.96, 0.74, 0.14]; // Amber marginal
  return [0.95, 0.24, 0.28]; // Red steep overhang
}

function draftRgb(deg: number, minDraft: number): [number, number, number] {
  if (deg >= minDraft * 2.0) return [0.18, 0.78, 0.36];
  if (deg >= minDraft) return [0.22, 0.72, 0.92];
  return [0.95, 0.26, 0.30];
}

export const Viewport3DCad: React.FC<Viewport3DCadProps> = ({
  cad,
  cadEval,
  dfm,
  mode = "part_studio",
  explodePct = 0,
  freqIdx: controlledFreqIdx,
  onChangeFreqIdx,
  showHandles = false,
  onToggleHandles,
  onDragHandleCommit,
  onUnfoldPreserve,
  children,
}) => {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const [internalFreqIdx, setInternalFreqIdx] = useState(22);
  const freqIdx = controlledFreqIdx ?? internalFreqIdx;
  const setFreqIdx = onChangeFreqIdx ?? setInternalFreqIdx;
  const [dragHud, setDragHud] = useState<{ label: string; value: number; unit: string; dragging: boolean } | null>(null);

  const [showShell, setShowShell] = useState(true);
  const [wireframe, setWireframe] = useState(false);
  const [clipEnabled, setClipEnabled] = useState(false);
  const [clipPos, setClipPos] = useState(0);
  const [animating, setAnimating] = useState(false);
  const [heatmapMode, setHeatmapMode] = useState<HeatmapMode>(
    mode === "dfm_fdm" ? "overhang" : "acoustic"
  );

  useEffect(() => {
    if (mode === "dfm_fdm") setHeatmapMode("overhang");
    else if (mode === "part_studio") setHeatmapMode("acoustic");
  }, [mode]);

  const camRef = useRef({
    yaw: -0.62, // Isometric view matching ui_mockup_cad_studio (front-left baffle facing camera!)
    pitch: 0.24,
    distance: 780,
    userZoomed: false,
    dragging: false,
    lastX: 0,
    lastY: 0,
  });
  const renderNowRef = useRef<(() => void) | null>(null);

  const computeAutoDistance = () => {
    const bb = cadEval?.bounding_box_mm;
    if (!bb) return 780;
    const extraExplode =
      mode === "dfm_cnc"
        ? (explodePct / 100) * (dfm?.cnc_slices?.slice_count ?? 14) * 16
        : mode === "dfm_assembly"
        ? (explodePct / 100) * 240
        : 0;
    const maxDim = Math.max(bb.width_mm + (mode === "dfm_assembly" ? extraExplode : 0), bb.height_mm + extraExplode, bb.depth_mm + (mode === "dfm_assembly" ? extraExplode * 0.7 : 0), 240);
    // Perspective FOV 38 deg -> distance = maxDim * 2.15 frames the full speaker cleanly with ~18% margin
    return Math.round(maxDim * 2.15);
  };

  useEffect(() => {
    if (!camRef.current.userZoomed && cadEval) {
      camRef.current.distance = computeAutoDistance();
      renderNowRef.current?.();
    }
  }, [cadEval, mode, explodePct]);

  const handlePreset = (preset: CameraPreset) => {
    const st = camRef.current;
    const fitD = computeAutoDistance();
    st.userZoomed = false;
    if (preset === "iso") {
      st.yaw = -0.62;
      st.pitch = 0.24;
      st.distance = fitD;
    } else if (preset === "front") {
      st.yaw = 0;
      st.pitch = 0;
      st.distance = fitD * 0.94;
    } else if (preset === "back") {
      st.yaw = Math.PI;
      st.pitch = 0;
      st.distance = fitD * 0.94;
    } else if (preset === "right") {
      st.yaw = Math.PI / 2;
      st.pitch = 0;
      st.distance = fitD * 0.94;
    } else if (preset === "left") {
      st.yaw = -Math.PI / 2;
      st.pitch = 0;
      st.distance = fitD * 0.94;
    } else if (preset === "top") {
      st.yaw = 0;
      st.pitch = 1.48;
      st.distance = fitD;
    } else if (preset === "bottom") {
      st.yaw = 0;
      st.pitch = -1.48;
      st.distance = fitD;
    }
    renderNowRef.current?.();
  };

  const freqs = cadEval?.pressure_field.field_freqs_hz ?? [];
  const activeFreqHz = freqs[Math.min(freqIdx, Math.max(0, freqs.length - 1))] ?? 140;

  const showDatumPlanes =
    cad.features.find((f) => f.kind === "datum_planes")?.visible !== false && mode === "part_studio";
  const showTunnelFeature =
    cad.features.find((f) => f.kind === "sweep_tunnel")?.visible !== false;
  const showShellFeature =
    cad.features.find((f) => f.kind === "loft_shell")?.visible !== false && showShell;

  useEffect(() => {
    const container = mountRef.current;
    if (!container || !cadEval) return;

    const width = container.clientWidth || 720;
    const height = container.clientHeight || 520;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, width / height, 1, 6000);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.localClippingEnabled = true;
    renderer.setClearColor(0x000000, 0); // Transparent so CSS radial CAD studio gradient shines through!
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    // Three-point CAD studio lighting
    scene.add(new THREE.AmbientLight(0xdbeafe, 0.72));
    const key = new THREE.DirectionalLight(0xffffff, 1.05);
    key.position.set(350, 520, 540);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0x60a5fa, 0.55);
    fill.position.set(-420, -180, 260);
    scene.add(fill);
    const rim = new THREE.DirectionalLight(0x38bdf8, 0.45);
    rim.position.set(120, 280, -480);
    scene.add(rim);

    const clipPlanes = clipEnabled ? [new THREE.Plane(new THREE.Vector3(-1, 0, 0), clipPos)] : [];
    const disposables: Array<{ dispose: () => void }> = [];

    // 1. Onshape-Style Translucent Datum Planes (Top=Green, Front/Right=Blue)
    if (showDatumPlanes) {
      const planeSize = Math.max(300, cadEval.bounding_box_mm.height_mm * 1.18);
      const makePlane = (color: number, rotX: number, rotY: number) => {
        const g = new THREE.PlaneGeometry(planeSize, planeSize);
        const m = new THREE.MeshBasicMaterial({
          color,
          transparent: true,
          opacity: 0.055,
          side: THREE.DoubleSide,
          depthWrite: false,
        });
        const mesh = new THREE.Mesh(g, m);
        mesh.rotation.set(rotX, rotY, 0);
        const edges = new THREE.EdgesGeometry(g);
        const lineMat = new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.48 });
        mesh.add(new THREE.LineSegments(edges, lineMat));
        scene.add(mesh);
        disposables.push(g, m, edges, lineMat);
      };
      // Top plane (XZ, emerald green)
      makePlane(0x4ade80, -Math.PI / 2, 0);
      // Front plane (XY, Onshape blue)
      makePlane(0x3b82f6, 0, 0);
      // Right plane (YZ, Onshape blue)
      makePlane(0x3b82f6, 0, Math.PI / 2);
    }

    // 2. CNC Stacked Slices Exploded Mode (matches ui_mockup_dfm_manufacturing!)
    const cncSlices = dfm?.cnc_slices;
    if (mode === "dfm_cnc" && cncSlices && cncSlices.slices_3d.length > 0) {
      const nS = cncSlices.slices_3d.length;
      const midIdx = (nS - 1) / 2;
      const explodeSpan = (explodePct / 100) * 18;

      cncSlices.slices_3d.forEach((sl, idx) => {
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(sl.vertices_mm.flat()), 3));
        g.setIndex(sl.faces.flat());
        g.computeVertexNormals();
        const mat = new THREE.MeshStandardMaterial({
          color: sl.has_warning ? 0xf59e0b : 0xd4b28c, // Baltic Birch warm wood tone + Amber warning slice!
          roughness: 0.62,
          metalness: 0.05,
          wireframe,
          clippingPlanes: clipPlanes,
        });
        const mesh = new THREE.Mesh(g, mat);
        mesh.position.y = (idx - midIdx) * explodeSpan;
        scene.add(mesh);

        // Crisp dark ply edge contours
        const eGeo = new THREE.EdgesGeometry(g, 28);
        const eMat = new THREE.LineBasicMaterial({
          color: sl.has_warning ? 0xfde047 : 0x3b2f20,
          transparent: true,
          opacity: 0.7,
        });
        mesh.add(new THREE.LineSegments(eGeo, eMat));
        disposables.push(g, mat, eGeo, eMat);
      });

      // Glowing Cyan Vertical Alignment Dowel Rods
      const [yLo, yHi] = cncSlices.dowel_y_range_mm;
      const rodH = (yHi - yLo) + nS * explodeSpan + 45;
      const rodR = cad.manufacturing.dowel_diameter_mm / 2;
      cncSlices.dowel_positions_xz.forEach(([dx, dz]) => {
        const rGeo = new THREE.CylinderGeometry(rodR, rodR, rodH, 16);
        const rMat = new THREE.MeshStandardMaterial({
          color: 0x22d3ee,
          emissive: 0x06b6d4,
          emissiveIntensity: 0.75,
          roughness: 0.25,
        });
        const rod = new THREE.Mesh(rGeo, rMat);
        rod.position.set(dx, (yLo + yHi) / 2, dz);
        scene.add(rod);
        disposables.push(rGeo, rMat);
      });
    } else if (mode === "dfm_assembly" && dfm?.assembly_parts_3d && dfm.assembly_parts_3d.parts.length > 0) {
      // 2b. Multi-Part Exploded Assembly Mode (Split Clamshell Halves OR Bed-Split 3D Print Blocks!)
      const asm = dfm.assembly_parts_3d;
      const explodeDist = (explodePct / 100) * 135;

      // Render internal glowing acoustic sound tunnel inside the opened clamshell
      if (asm.kind !== "fdm_bed_split") {
        const tm = cadEval.tunnel_mesh;
        const pf = cadEval.pressure_field.pressure_field_norm;
        const fCol = Math.min(freqIdx, Math.max(0, (pf[0]?.length ?? 1) - 1));
        const nSeg = pf.length;
        const tCols = new Float32Array(tm.vertices_mm.length * 3);
        for (let i = 0; i < tm.vertices_mm.length; i++) {
          const u = tm.vertex_u[i] ?? 0;
          const segIdx = Math.min(nSeg - 1, Math.max(0, Math.round(u * (nSeg - 1))));
          const [r, g, b] = acousticRgb(pf[segIdx]?.[fCol] ?? 0.4);
          tCols[i * 3] = r;
          tCols[i * 3 + 1] = g;
          tCols[i * 3 + 2] = b;
        }
        const tGeo = new THREE.BufferGeometry();
        tGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(tm.vertices_mm.flat()), 3));
        tGeo.setAttribute("color", new THREE.BufferAttribute(tCols, 3));
        tGeo.setIndex(tm.faces.flat());
        tGeo.computeVertexNormals();
        const tMat = new THREE.MeshStandardMaterial({
          vertexColors: true,
          roughness: 0.32,
          metalness: 0.08,
          transparent: true,
          opacity: 0.82,
          side: THREE.DoubleSide,
        });
        scene.add(new THREE.Mesh(tGeo, tMat));
        disposables.push(tGeo, tMat);
      }

      asm.parts.forEach((part) => {
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(part.vertices_mm.flat()), 3));
        g.setIndex(part.faces.flat());
        g.computeVertexNormals();
        const mat = new THREE.MeshStandardMaterial({
          color: new THREE.Color(part.color),
          roughness: 0.42,
          metalness: 0.16,
          transparent: true,
          opacity: 0.88,
          wireframe,
          clippingPlanes: clipPlanes,
        });
        const mesh = new THREE.Mesh(g, mat);
        mesh.position.set(
          part.explode_dir[0] * explodeDist,
          part.explode_dir[1] * explodeDist,
          part.explode_dir[2] * explodeDist
        );
        scene.add(mesh);

        const eGeo = new THREE.EdgesGeometry(g, 24);
        const eMat = new THREE.LineBasicMaterial({ color: 0xe2e8f0, transparent: true, opacity: 0.35 });
        mesh.add(new THREE.LineSegments(eGeo, eMat));
        disposables.push(g, mat, eGeo, eMat);
      });

      // Glowing Cyan Registration / Alignment Pins along the split seam
      asm.pins.forEach((pin) => {
        const len = pin.length_mm + explodeDist * 0.9;
        const pGeo = new THREE.CylinderGeometry(pin.radius_mm, pin.radius_mm, len, 14);
        const pMat = new THREE.MeshStandardMaterial({
          color: 0x22d3ee,
          emissive: 0x06b6d4,
          emissiveIntensity: 0.85,
          roughness: 0.2,
        });
        const rod = new THREE.Mesh(pGeo, pMat);
        rod.position.set(pin.pos_mm[0], pin.pos_mm[1], pin.pos_mm[2]);
        if (pin.axis === "x") rod.rotation.z = Math.PI / 2;
        else if (pin.axis === "z") rod.rotation.x = Math.PI / 2;
        scene.add(rod);
        disposables.push(pGeo, pMat);
      });

      // Optional 3D Printer Build Plate & Exact Asymmetric 3D Build Volume Envelope Cage
      if (asm.bed_mm) {
        const [bx, byHeight, bzDepth] = asm.bed_mm;
        const bedY = -(cadEval.bounding_box_mm.height_mm * 0.5 + explodeDist * 0.6 + 24);
        const bedGeo = new THREE.PlaneGeometry(bx, bzDepth);
        const bedMat = new THREE.MeshBasicMaterial({
          color: 0x38bdf8,
          transparent: true,
          opacity: 0.12,
          side: THREE.DoubleSide,
        });
        const bed = new THREE.Mesh(bedGeo, bedMat);
        bed.rotation.x = -Math.PI / 2;
        bed.position.y = bedY;
        const bedEdges = new THREE.EdgesGeometry(bedGeo);
        const bedLine = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.85 });
        bed.add(new THREE.LineSegments(bedEdges, bedLine));
        scene.add(bed);

        // Wireframe 3D Build Volume Cage showing exact X × Y_depth × Z_height printer envelope!
        const cageGeo = new THREE.BoxGeometry(bx, byHeight, bzDepth);
        const cageEdges = new THREE.EdgesGeometry(cageGeo);
        const cageMat = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.34 });
        const cage = new THREE.LineSegments(cageEdges, cageMat);
        cage.position.y = bedY + byHeight * 0.5;
        scene.add(cage);

        disposables.push(bedGeo, bedMat, bedEdges, bedLine, cageGeo, cageEdges, cageMat);
      }
    } else {
      // 3. Part Studio / FDM Mode: Watertight Outer Shell + Glowing Acoustic Internal Sound Tunnel
      let tunnelGeo: THREE.BufferGeometry | null = null;
      const pf = cadEval.pressure_field.pressure_field_norm;
      const fCol = Math.min(freqIdx, Math.max(0, (pf[0]?.length ?? 1) - 1));
      const nSeg = pf.length;
      const tm = cadEval.tunnel_mesh;
      const tColors = new Float32Array(tm.vertices_mm.length * 3);

      const paintTunnel = (phaseScale: number) => {
        for (let i = 0; i < tm.vertices_mm.length; i++) {
          const u = tm.vertex_u[i] ?? 0;
          const segIdx = Math.min(nSeg - 1, Math.max(0, Math.round(u * (nSeg - 1))));
          const pVal = pf[segIdx]?.[fCol] ?? 0.35;
          const mod = animating ? Math.abs(pVal * phaseScale) : pVal;
          const [r, g, b] = acousticRgb(mod);
          tColors[i * 3] = r;
          tColors[i * 3 + 1] = g;
          tColors[i * 3 + 2] = b;
        }
        if (tunnelGeo) {
          const attr = tunnelGeo.getAttribute("color") as THREE.BufferAttribute | undefined;
          if (attr) attr.needsUpdate = true;
          else tunnelGeo.setAttribute("color", new THREE.BufferAttribute(tColors, 3));
        }
      };

      if (showTunnelFeature && heatmapMode !== "overhang" && heatmapMode !== "draft") {
        tunnelGeo = new THREE.BufferGeometry();
        tunnelGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(tm.vertices_mm.flat()), 3));
        tunnelGeo.setIndex(tm.faces.flat());
        paintTunnel(1.0);
        tunnelGeo.computeVertexNormals();
        const tMat = new THREE.MeshStandardMaterial({
          vertexColors: true,
          roughness: 0.28,
          metalness: 0.08,
          emissive: 0x0b2030,
          emissiveIntensity: 0.35,
          side: THREE.DoubleSide,
          wireframe,
          clippingPlanes: clipPlanes,
        });
        scene.add(new THREE.Mesh(tunnelGeo, tMat));
        disposables.push(tunnelGeo, tMat);
      }

      if (showShellFeature) {
        const sm = cadEval.shell_mesh;
        const sGeo = new THREE.BufferGeometry();
        sGeo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(sm.vertices_mm.flat()), 3));
        sGeo.setIndex(sm.faces.flat());
        sGeo.computeVertexNormals();

        let sMat: THREE.Material;
        if (heatmapMode === "overhang" || heatmapMode === "draft") {
          const sColors = new Float32Array(sm.vertices_mm.length * 3);
          for (let i = 0; i < sm.vertices_mm.length; i++) {
            const [r, g, b] =
              heatmapMode === "overhang"
                ? overhangRgb(sm.overhang_deg[i] ?? 0, cad.manufacturing.overhang_limit_deg)
                : draftRgb(sm.draft_deg[i] ?? 0, cad.manufacturing.draft_angle_deg);
            sColors[i * 3] = r;
            sColors[i * 3 + 1] = g;
            sColors[i * 3 + 2] = b;
          }
          sGeo.setAttribute("color", new THREE.BufferAttribute(sColors, 3));
          sMat = new THREE.MeshStandardMaterial({
            vertexColors: true,
            roughness: 0.42,
            metalness: 0.08,
            side: THREE.DoubleSide,
            wireframe,
            clippingPlanes: clipPlanes,
          });
        } else {
          // Smoked translucent carbon-gray glass-like shell matching ui_mockup_cad_studio!
          sMat = new THREE.MeshPhysicalMaterial({
            color: 0x4b5563,
            transparent: true,
            opacity: wireframe ? 0.5 : 0.46,
            roughness: 0.28,
            metalness: 0.18,
            depthWrite: false,
            side: THREE.DoubleSide,
            wireframe,
            clippingPlanes: clipPlanes,
          });
        }
        const shellMesh = new THREE.Mesh(sGeo, sMat);
        scene.add(shellMesh);

        // Crisp subtle silhouette edges
        const eGeo = new THREE.EdgesGeometry(sGeo, 34);
        const eMat = new THREE.LineBasicMaterial({ color: 0x94a3b8, transparent: true, opacity: 0.26 });
        shellMesh.add(new THREE.LineSegments(eGeo, eMat));
        disposables.push(sGeo, sMat, eGeo, eMat);
      }

      // Virtual 3D Printer Build Volume Cage in FDM mode
      if (mode === "dfm_fdm" || (cad.manufacturing.process === "fdm_3d" && heatmapMode === "overhang")) {
        const bedGeo = new THREE.BoxGeometry(
          cad.manufacturing.printer_bed_x_mm,
          cad.manufacturing.printer_bed_y_mm,
          cad.manufacturing.printer_bed_z_mm
        );
        const bedEdges = new THREE.EdgesGeometry(bedGeo);
        const bedMat = new THREE.LineBasicMaterial({ color: 0x38bdf8, transparent: true, opacity: 0.42 });
        scene.add(new THREE.LineSegments(bedEdges, bedMat));
        disposables.push(bedGeo, bedEdges, bedMat);
      }

      // Interactive 3D Direct-Drag Gizmo Handles (Shapr3D / SolidWorks Freeform style)
      const handleMeshes: THREE.Mesh[] = [];
      if (mode === "part_studio" && showHandles && cadEval.handles_3d) {
        cadEval.handles_3d.forEach((h: Handle3D) => {
          const hGeo = new THREE.SphereGeometry(8.5, 20, 16);
          const hColor = new THREE.Color(h.color);
          const hMat = new THREE.MeshStandardMaterial({
            color: hColor,
            emissive: hColor,
            emissiveIntensity: 0.65,
            roughness: 0.2,
          });
          const sphere = new THREE.Mesh(hGeo, hMat);
          sphere.position.set(h.pos_mm[0], h.pos_mm[1], h.pos_mm[2]);
          sphere.userData = { handle: h, origPos: new THREE.Vector3(h.pos_mm[0], h.pos_mm[1], h.pos_mm[2]) };

          // White outer halo ring for high visibility over dark CAD background
          const ringGeo = new THREE.RingGeometry(10.5, 13.0, 24);
          const ringMat = new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide, transparent: true, opacity: 0.85 });
          const ring = new THREE.Mesh(ringGeo, ringMat);
          sphere.add(ring);

          // Axis guide stem showing pull direction
          const dirVec = new THREE.Vector3(
            h.axis === "x" ? h.sign * 26 : 0,
            h.axis === "y" ? h.sign * 26 : 0,
            h.axis === "z" ? h.sign * 26 : 0
          );
          const stemGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), dirVec]);
          const stemMat = new THREE.LineBasicMaterial({ color: hColor, transparent: true, opacity: 0.8 });
          sphere.add(new THREE.Line(stemGeo, stemMat));

          scene.add(sphere);
          handleMeshes.push(sphere);
          disposables.push(hGeo, hMat, ringGeo, ringMat, stemGeo, stemMat);
        });
      }

      // 4b. Sound-Way Self-Intersection / Bend-Kink / Magnet-Collision 3D Warning Markers!
      const collisionRings: THREE.Mesh[] = [];
      const markers3d = cadEval.soundway_check?.collision_markers_3d ?? [];
      if (mode === "part_studio" && markers3d.length > 0) {
        markers3d.forEach((mk) => {
          const col = mk.severity === "critical" ? 0xef4444 : 0xf59e0b;
          const mGeo = new THREE.SphereGeometry(7.2, 16, 16);
          const mMat = new THREE.MeshBasicMaterial({
            color: col,
            transparent: true,
            opacity: 0.92,
            depthTest: false,
          });
          const dot = new THREE.Mesh(mGeo, mMat);
          dot.position.set(mk.pos_mm[0], mk.pos_mm[1], mk.pos_mm[2]);
          dot.renderOrder = 25;

          const haloGeo = new THREE.RingGeometry(11.0, 14.5, 24);
          const haloMat = new THREE.MeshBasicMaterial({
            color: col,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0.85,
            depthTest: false,
          });
          const halo = new THREE.Mesh(haloGeo, haloMat);
          halo.renderOrder = 26;
          dot.add(halo);
          collisionRings.push(halo);

          scene.add(dot);
          disposables.push(mGeo, mMat, haloGeo, haloMat);
        });
      }

      // Wave animation loop if enabled
      let rafId: number | null = null;
      let tPhase = 0;
      const renderScene = () => {
        const st = camRef.current;
        const r = st.distance;
        camera.position.set(
          r * Math.cos(st.pitch) * Math.sin(st.yaw),
          r * Math.sin(st.pitch),
          r * Math.cos(st.pitch) * Math.cos(st.yaw)
        );
        camera.lookAt(0, 0, 0);
        // Billboard handle & collision warning rings toward camera
        handleMeshes.forEach((m) => {
          const ring = m.children[0];
          if (ring) ring.quaternion.copy(camera.quaternion);
        });
        collisionRings.forEach((ring) => ring.quaternion.copy(camera.quaternion));
        renderer.render(scene, camera);
      };
      renderNowRef.current = renderScene;
      renderScene();

      if (animating && tunnelGeo) {
        const loop = () => {
          tPhase += 0.09;
          paintTunnel(Math.cos(tPhase));
          renderScene();
          rafId = requestAnimationFrame(loop);
        };
        rafId = requestAnimationFrame(loop);
      }

      const raycaster = new THREE.Raycaster();
      const pointerNdc = new THREE.Vector2();
      const dragPlane = new THREE.Plane();
      const hitPt = new THREE.Vector3();
      let activeHandleMesh: THREE.Mesh | null = null;
      let dragStartPt = new THREE.Vector3();
      let dragStartVal = 0;
      let dragLatestVal = 0;

      const updatePointerNdc = (e: PointerEvent) => {
        const rect = renderer.domElement.getBoundingClientRect();
        pointerNdc.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
        pointerNdc.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      };

      const onDown = (e: PointerEvent) => {
        if (handleMeshes.length > 0) {
          updatePointerNdc(e);
          raycaster.setFromCamera(pointerNdc, camera);
          const hits = raycaster.intersectObjects(handleMeshes, false);
          if (hits.length > 0) {
            const mesh = hits[0].object as THREE.Mesh;
            const h: Handle3D = mesh.userData.handle;
            activeHandleMesh = mesh;
            dragStartVal = h.value;
            dragLatestVal = h.value;
            const camDir = new THREE.Vector3();
            camera.getWorldDirection(camDir);
            dragPlane.setFromNormalAndCoplanarPoint(camDir.negate(), mesh.position);
            if (raycaster.ray.intersectPlane(dragPlane, hitPt)) {
              dragStartPt.copy(hitPt);
            }
            setDragHud({ label: h.label, value: h.value, unit: h.unit, dragging: true });
            renderer.domElement.style.cursor = "grabbing";
            return;
          }
        }
        camRef.current.dragging = true;
        camRef.current.lastX = e.clientX;
        camRef.current.lastY = e.clientY;
      };
      const onMove = (e: PointerEvent) => {
        if (activeHandleMesh) {
          updatePointerNdc(e);
          raycaster.setFromCamera(pointerNdc, camera);
          if (raycaster.ray.intersectPlane(dragPlane, hitPt)) {
            const h: Handle3D = activeHandleMesh.userData.handle;
            const orig: THREE.Vector3 = activeHandleMesh.userData.origPos;
            const deltaVec = hitPt.clone().sub(dragStartPt);
            const axisDelta =
              (h.axis === "x" ? deltaVec.x : h.axis === "y" ? deltaVec.y : deltaVec.z) * h.sign;
            const clampedDelta = Math.max(-140, Math.min(200, axisDelta));
            dragLatestVal = Math.round(dragStartVal + clampedDelta);
            activeHandleMesh.position.copy(orig);
            if (h.axis === "x") activeHandleMesh.position.x += clampedDelta * h.sign;
            if (h.axis === "y") activeHandleMesh.position.y += clampedDelta * h.sign;
            if (h.axis === "z") activeHandleMesh.position.z += clampedDelta * h.sign;
            setDragHud({ label: h.label, value: dragLatestVal, unit: h.unit, dragging: true });
            renderScene();
          }
          return;
        }
        if (camRef.current.dragging) {
          const dx = e.clientX - camRef.current.lastX;
          const dy = e.clientY - camRef.current.lastY;
          camRef.current.lastX = e.clientX;
          camRef.current.lastY = e.clientY;
          camRef.current.yaw -= dx * 0.008;
          camRef.current.pitch = Math.max(-1.46, Math.min(1.46, camRef.current.pitch + dy * 0.008));
          renderScene();
          return;
        }
        // Hover highlight for 3D handles
        if (handleMeshes.length > 0) {
          updatePointerNdc(e);
          raycaster.setFromCamera(pointerNdc, camera);
          const hits = raycaster.intersectObjects(handleMeshes, false);
          handleMeshes.forEach((m) => m.scale.setScalar(1.0));
          if (hits.length > 0) {
            const m = hits[0].object as THREE.Mesh;
            m.scale.setScalar(1.38);
            const h: Handle3D = m.userData.handle;
            renderer.domElement.style.cursor = "move";
            setDragHud({ label: `Drag: ${h.label}`, value: h.value, unit: h.unit, dragging: false });
          } else {
            renderer.domElement.style.cursor = "grab";
            setDragHud(null);
          }
          renderScene();
        }
      };
      const onUp = () => {
        if (activeHandleMesh) {
          const h: Handle3D = activeHandleMesh.userData.handle;
          const committedVal = dragLatestVal;
          activeHandleMesh = null;
          setDragHud(null);
          renderer.domElement.style.cursor = "grab";
          if (Math.abs(committedVal - dragStartVal) >= 1 && onDragHandleCommit) {
            onDragHandleCommit(h.id, committedVal);
          }
          return;
        }
        camRef.current.dragging = false;
      };
      const onWheel = (e: WheelEvent) => {
        e.preventDefault();
        camRef.current.userZoomed = true;
        camRef.current.distance = Math.max(200, Math.min(3000, camRef.current.distance + e.deltaY * 0.55));
        renderScene();
      };
      const dom = renderer.domElement;
      dom.addEventListener("pointerdown", onDown);
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
      dom.addEventListener("wheel", onWheel, { passive: false });

      const obs = new ResizeObserver(() => {
        if (!mountRef.current) return;
        const w = mountRef.current.clientWidth || 720;
        const h = mountRef.current.clientHeight || 520;
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
        renderScene();
      });
      obs.observe(container);

      return () => {
        if (rafId !== null) cancelAnimationFrame(rafId);
        renderNowRef.current = null;
        obs.disconnect();
        dom.removeEventListener("pointerdown", onDown);
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        dom.removeEventListener("wheel", onWheel);
        disposables.forEach((d) => d.dispose());
        renderer.dispose();
      };
    }

    // CNC Exploded mode interaction wiring
    const renderCnc = () => {
      const st = camRef.current;
      const r = st.distance;
      camera.position.set(
        r * Math.cos(st.pitch) * Math.sin(st.yaw),
        r * Math.sin(st.pitch),
        r * Math.cos(st.pitch) * Math.cos(st.yaw)
      );
      camera.lookAt(0, 0, 0);
      renderer.render(scene, camera);
    };
    renderNowRef.current = renderCnc;
    renderCnc();

    const onDown = (e: PointerEvent) => {
      camRef.current.dragging = true;
      camRef.current.lastX = e.clientX;
      camRef.current.lastY = e.clientY;
    };
    const onMove = (e: PointerEvent) => {
      if (!camRef.current.dragging) return;
      const dx = e.clientX - camRef.current.lastX;
      const dy = e.clientY - camRef.current.lastY;
      camRef.current.lastX = e.clientX;
      camRef.current.lastY = e.clientY;
      camRef.current.yaw -= dx * 0.008;
      camRef.current.pitch = Math.max(-1.46, Math.min(1.46, camRef.current.pitch + dy * 0.008));
      renderCnc();
    };
    const onUp = () => { camRef.current.dragging = false; };
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      camRef.current.userZoomed = true;
      camRef.current.distance = Math.max(200, Math.min(3000, camRef.current.distance + e.deltaY * 0.55));
      renderCnc();
    };
    const dom = renderer.domElement;
    dom.addEventListener("pointerdown", onDown);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    dom.addEventListener("wheel", onWheel, { passive: false });

    const obs = new ResizeObserver(() => {
      if (!mountRef.current) return;
      const w = mountRef.current.clientWidth || 720;
      const h = mountRef.current.clientHeight || 520;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
      renderCnc();
    });
    obs.observe(container);

    return () => {
      renderNowRef.current = null;
      obs.disconnect();
      dom.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      dom.removeEventListener("wheel", onWheel);
      disposables.forEach((d) => d.dispose());
      renderer.dispose();
    };
  }, [
    cad,
    cadEval,
    dfm,
    mode,
    explodePct,
    freqIdx,
    showShellFeature,
    showTunnelFeature,
    showDatumPlanes,
    wireframe,
    clipEnabled,
    clipPos,
    animating,
    heatmapMode,
    showHandles,
  ]);

  return (
    <div className="cad-viewport-stage">
      {/* Top-Right Interactive 3D ViewCube */}
      <ViewCube3D
        onSelectPreset={handlePreset}
        showShell={showShell}
        onToggleShell={() => setShowShell((v) => !v)}
        wireframe={wireframe}
        onToggleWireframe={() => setWireframe((v) => !v)}
        clipEnabled={clipEnabled}
        onToggleClip={() => setClipEnabled((v) => !v)}
        heatmapMode={heatmapMode}
        onChangeHeatmap={setHeatmapMode}
      />

      {/* WebGL Canvas */}
      <div ref={mountRef} style={{ flex: 1, width: "100%", height: "100%", cursor: "grab" }} />

      {/* Live 3D Handle Drag HUD */}
      {dragHud && (
        <div
          style={{
            position: "absolute",
            left: "50%",
            bottom: 58,
            transform: "translateX(-50%)",
            background: dragHud.dragging ? "rgba(37, 99, 235, 0.94)" : "rgba(16, 22, 33, 0.92)",
            border: "1px solid #60a5fa",
            borderRadius: 8,
            padding: "6px 14px",
            fontSize: 12,
            fontFamily: "var(--font-mono)",
            color: "#fff",
            zIndex: 30,
            pointerEvents: "none",
            boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
          }}
        >
          <strong>{dragHud.label}:</strong> {dragHud.value >= 0 ? `+${dragHud.value}` : dragHud.value} {dragHud.unit}
          {dragHud.dragging ? " • Release to Recalculate" : ""}
        </div>
      )}

      {/* Live 3D Sound-Way Intersection & Integrity HUD Pill */}
      {mode === "part_studio" && cadEval?.soundway_check && (
        <div
          style={{
            position: "absolute",
            left: 14,
            top: 52,
            zIndex: 18,
            display: "flex",
            alignItems: "center",
            gap: 8,
            padding: "5px 10px",
            borderRadius: 8,
            fontSize: 11,
            backdropFilter: "blur(8px)",
            background:
              cadEval.soundway_check.status === "FAIL"
                ? "rgba(127, 29, 29, 0.90)"
                : cadEval.soundway_check.status === "WARN"
                ? "rgba(120, 53, 15, 0.88)"
                : "rgba(20, 83, 45, 0.78)",
            border:
              cadEval.soundway_check.status === "FAIL"
                ? "1px solid #f87171"
                : cadEval.soundway_check.status === "WARN"
                ? "1px solid #fbbf24"
                : "1px solid #4ade80",
            color: "#f8fafc",
            maxWidth: 530,
          }}
        >
          {cadEval.soundway_check.status === "PASS" ? (
            <span>
              <strong>✓ Sound-Way Clear:</strong> 0 Self-Intersections • Bend R/r {cadEval.soundway_check.min_bend_ratio}
              {cadEval.soundway_check.min_septum_clearance_mm !== null
                ? ` • Septum ${cadEval.soundway_check.min_septum_clearance_mm}mm`
                : ""}
            </span>
          ) : (
            <>
              <span>
                {cadEval.soundway_check.self_intersection_count > 0 ? (
                  <>
                    <strong>⚠ Tunnel Self-Intersects (-{cadEval.soundway_check.max_penetration_mm} mm):</strong>{" "}
                    Short-circuits duct ({cadEval.soundway_check.nominal_qw_hz.toFixed(0)}→{cadEval.soundway_check.corrupted_qw_hz.toFixed(0)} Hz)
                  </>
                ) : cadEval.soundway_check.bend_kink_count > 0 ? (
                  <>
                    <strong>⚠ Sharp Bend Kink:</strong> Min R/r={cadEval.soundway_check.min_bend_ratio} (foldover risk)
                  </>
                ) : cadEval.soundway_check.magnet_collision_count > 0 ? (
                  <>
                    <strong>⚠ Magnet Collision:</strong> Sound tunnel hits driver motor
                  </>
                ) : (
                  <>
                    <strong>⚠ Thin Septum / Wall Breach:</strong> Reshape tunnel for clean fabrication
                  </>
                )}
              </span>
              {onUnfoldPreserve && (
                <button
                  type="button"
                  className="pill-btn primary"
                  style={{ padding: "3px 8px", fontSize: 10.5, whiteSpace: "nowrap" }}
                  onClick={onUnfoldPreserve}
                >
                  Unfold (Keep Acoustics)
                </button>
              )}
            </>
          )}
        </div>
      )}

      {/* Optional Floating Onshape Feature Dialog */}
      {children}

      {/* Bottom Compact Floating Acoustic Wave / Section Scrubber Pill */}
      {cadEval && mode !== "dfm_cnc" && (
        <div
          style={{
            position: "absolute",
            left: 14,
            bottom: 12,
            background: "rgba(16, 22, 33, 0.88)",
            backdropFilter: "blur(8px)",
            border: "1px solid #263144",
            borderRadius: 8,
            padding: "6px 10px",
            display: "flex",
            alignItems: "center",
            gap: 10,
            fontSize: 11,
            zIndex: 15,
          }}
        >
          <button
            type="button"
            className={`pill-btn ${animating ? "active" : ""}`}
            style={{ padding: "3px 7px", fontSize: 10.5 }}
            onClick={() => setAnimating((a) => !a)}
          >
            {animating ? <Pause size={11} /> : <Play size={11} />}
            Wave
          </button>

          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <span style={{ color: "#8ea0ba" }}>Mode:</span>
            <strong style={{ color: "#38bdf8", fontFamily: "var(--font-mono)", minWidth: 56 }}>
              {activeFreqHz.toFixed(0)} Hz
            </strong>
            <input
              type="range"
              min={0}
              max={Math.max(0, freqs.length - 1)}
              value={freqIdx}
              onChange={(e) => setFreqIdx(Number(e.target.value))}
              style={{ width: 120, accentColor: "#38bdf8" }}
            />
          </div>

          <button
            type="button"
            className={`pill-btn ${clipEnabled ? "active" : ""}`}
            style={{ padding: "3px 7px", fontSize: 10.5 }}
            onClick={() => setClipEnabled((c) => !c)}
          >
            <Scissors size={11} /> Cut
          </button>

          {onToggleHandles && mode === "part_studio" && (
            <button
              type="button"
              className={`pill-btn ${showHandles ? "active" : ""}`}
              style={{ padding: "3px 8px", fontSize: 10.5 }}
              onClick={onToggleHandles}
            >
              <Move size={11} /> 3D Handles
            </button>
          )}

          <button
            type="button"
            className="pill-btn"
            style={{ padding: "3px 7px", fontSize: 10.5 }}
            onClick={() => handlePreset("iso")}
          >
            Fit
          </button>

          {clipEnabled && (
            <input
              type="range"
              min={-150}
              max={150}
              value={clipPos}
              onChange={(e) => setClipPos(Number(e.target.value))}
              style={{ width: 85, accentColor: "#f59e0b" }}
            />
          )}
        </div>
      )}
    </div>
  );
};

# Speaker Studio CAD (`v1.0.0`)

Cross-platform (macOS, Linux, Windows, Docker/Cloud) **Parametric 3D Loudspeaker CAD, Acoustic Physics Engine & Multi-Process DFM Studio** — built with Python 3.12, FastAPI, `manifold3d`, `trimesh`, `shapely`, `ezdxf`, React 18, TypeScript, Three.js, and Plotly.js, plus a portable Antigravity Agent Skill (`.agents/skills/speaker-analyzer/`).

## Core Capabilities

- **Onshape-Style 3D Parametric CAD Kernel (`manifold3d`):** Watertight CSG outer enclosures (9 ordinary & sculpted shapes), interactive 3D direct-drag FFD sculpt handles, rollback feature tree, global `#variables`, 2D parametric sketcher, multi-way (`1–4`) recessed driver cutouts with M4 insert/T-nut bolt circles, and rear Ø52 mm binding-post terminal cutouts.
- **Defined-Length Horn Channel Auto-Fitter & FreeCAD Outer Box Importer:**
  - Import custom outer enclosure hulls from **FreeCAD (`.FCStd`)** or mesh exports (`.STL`, `.OBJ`, `.3MF`, `.PLY`) into watertight `manifold3d` solids (plus 3 built-in sample FreeCAD shells).
  - Create and auto-fit defined-length folded horn channels (`Exponential`, `Hyperbolic / Hypex`, `Tractrix`, `Conical`, `Reverse Taper`) matched to any real manufacturer driver size, with exact horn cutoff ($f_c$), magnet keep-out clearance, carved front/rear-bottom horn mouths, `0` self-intersections, and optional box auto-expansion.
- **Sound-Way Self-Intersection Analyzer & Property-Preserving Unfold:** Detects overlapping duct coils, acoustic short-circuit tuning shifts, sharp bend kinks ($R/r < 1.08$), thin dividing septums, shell breaches, and driver magnet collisions — with 1-click 3D Conch-Helix unfolding preserving exact acoustic length ($L$), volume ($V$), and $F_3$.
- **22 Real-World Speaker Presets by Frequency Range & All 7 Construction Approaches:** Sub-Bass, Bass/Mid-Bass, Midrange, High/Tweeter, Full-Range 2/3-Way, and Organic/Sculptural across Sealed Box, Vented Reflex, Passive Radiator, 4th/6th-Order Bandpass, Planar Folded TL, Horn/Waveguide, Folded Horn, and Organic 3D Sound Tunnel.
- **Real-Life DFM & 17-Printer Asymmetric Build-Space Adaptation:**
  - Featured 3D printers: **Prusa i3-Pro (1.75mm, `200×200×180 mm` FDM)**, **Anycubic Photon Mono 4K (`132×80×165 mm` MSLA)**, **Phrozen Sonic Mighty 16K (`218×123×235 mm` MSLA)** + 13 additional FDM/Resin SLA printers + **Custom `X × Y × Z`**.
  - 6 manufacturing workflows: **3D Print (FDM / Resin SLA)**, **Split Clamshell (2-Half)**, **CNC Stacked Slices (Nested DXF + Dowels)**, **Flat-Pack Wood**, **Mineral/Resin Casting**, and **5-Axis CNC** — including 6 SLA photopolymer resins, exploded multi-part STL export, hardware BOM, damping wool mass, and step-by-step build instructions.
- **Full Electro-Acoustic Simulation:** Real manufacturer T/S driver catalog (SB Acoustics, Scan-Speak, Dayton Audio, SEAS, Peerless, Tang Band, Eminence, Celestion), Baffle Step Diffraction & Edge Roundover, Passive/DSP Multi-Way Crossovers, Room Placement & SBIR, Spinorama/DI, EPDR, Excursion, Port Velocity, and CamillaDSP/MiniDSP/EqAPO exports.

---

## Local Quick Start

### 1. Install Backend Dependencies (`uv`)
```bash
uv sync --extra dev
```

### 2. Build Production Frontend Bundle
```bash
cd frontend && npm ci && npm run build && cd ..
```

### 3. Launch Web Application
```bash
uv run python start.py
```
Opens **`http://127.0.0.1:8765`** automatically. For headless production mode on all interfaces:
```bash
uv run python start.py --prod --port 8765 --workers 2
```

### 4. Headless CLI
```bash
uv run speaker-sim solve --config examples/two_way_bookshelf.json --out out/bookshelf --format svg
```

---

## Production Docker Deployment

Build and run the multi-stage production container (non-root user, GZip compression, immutable asset caching, security headers, healthchecks, persistent FreeCAD/driver volume):

```bash
docker compose up -d --build
```

Check health:
```bash
curl http://127.0.0.1:8765/api/health
```

### Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker/`--prod`) | Bind interface |
| `PORT` | `8765` | HTTP listen port (cloud platforms inject `$PORT`) |
| `WORKERS` | `2` (Docker) / `1` (local) | Uvicorn worker processes |
| `LOG_LEVEL` | `info` | Uvicorn log level |
| `SPEAKER_CORS_ORIGINS` | `*` | Comma-separated allowed CORS origins |

---

## Optional Desktop App Packaging (Tauri 2)

With Rust and `@tauri-apps/cli` installed:
```bash
cd src-tauri && cargo tauri build
```

## Running Tests
```bash
uv run pytest -v
```

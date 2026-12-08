# Speaker Studio CAD (`speaker-maker`)

[![Production CI](https://github.com/ondraspa/speaker-maker/actions/workflows/ci.yml/badge.svg)](https://github.com/ondraspa/speaker-maker/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-1.0.0-38bdf8.svg)](https://github.com/ondraspa/speaker-maker/releases)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![React 18 + Three.js](https://img.shields.io/badge/frontend-React%2018%20%2B%20Three.js-61dafb.svg)](https://react.dev/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Speaker Studio CAD** is a cross-platform (macOS, Linux, Windows, Docker/Cloud) **Parametric 3D Loudspeaker CAD, Electro-Acoustic Simulation & Real-Life Manufacturing (DFM) Studio**. It unites an Onshape-style watertight 3D CAD workspace, a real-physics loudspeaker acoustic simulator, a defined-length folded horn fitter with FreeCAD outer-shell import, an automatic sound-way self-intersection unfolder, and 3D-printer / CNC / woodshop fabrication exports into a single application.

![Speaker Studio CAD — Folded Horn Fitted Inside Imported FreeCAD Outer Box](docs/images/horn-freecad-fit.png)

---

## Table of Contents

1. [What It Does (Feature Highlights)](#what-it-does-feature-highlights)
2. [How It Was Created (Architecture & Engineering)](#how-it-was-created-architecture--engineering)
   - [System Architecture](#system-architecture)
   - [1. Watertight 3D CAD Kernel (`manifold3d`)](#1-watertight-3d-cad-kernel-manifold3d)
   - [2. Electro-Acoustic Physics Engine](#2-electro-acoustic-physics-engine)
   - [3. Defined-Length Folded Horn Fitter & FreeCAD Importer](#3-defined-length-folded-horn-fitter--freecad-importer)
   - [4. Sound-Way Self-Intersection Analyzer & Property-Preserving Unfold](#4-sound-way-self-intersection-analyzer--property-preserving-unfold)
   - [5. Real-Life Manufacturing & 17-Printer Asymmetric Build-Space Engine](#5-real-life-manufacturing--17-printer-asymmetric-build-space-engine)
   - [Technology Stack & Repository Layout](#technology-stack--repository-layout)
3. [How to Use It](#how-to-use-it)
   - [Installation & Quick Start](#installation--quick-start)
   - [Workflow 1: Load Real-World Presets by Frequency Band](#workflow-1-load-real-world-presets-by-frequency-band)
   - [Workflow 2: Create an Outer Box or Import from FreeCAD & Fit a Horn Channel](#workflow-2-create-an-outer-box-or-import-from-freecad--fit-a-horn-channel)
   - [Workflow 3: Direct 3D Sculpting & Unfolding Self-Intersecting Tunnels](#workflow-3-direct-3d-sculpting--unfolding-self-intersecting-tunnels)
   - [Workflow 4: Adapt & Export for Your 3D Printer, CNC Router, or Woodshop](#workflow-4-adapt--export-for-your-3d-printer-cnc-router-or-woodshop)
   - [Workflow 5: Acoustic Dashboard, Room Placement (SBIR), Crossovers & Exports](#workflow-5-acoustic-dashboard-room-placement-sbir-crossovers--exports)
   - [Headless CLI, Docker Production & Antigravity Agent Skill](#headless-cli-docker-production--antigravity-agent-skill)
4. [REST API Reference](#rest-api-reference)
5. [Testing & Development](#testing--development)
6. [License](#license)

---

## What It Does (Feature Highlights)

| Area | Highlights |
| --- | --- |
| **3D Parametric CAD** | Onshape-style Feature Tree with rollback bar, global `#variables`, 2D parametric sketcher, 9 ordinary & organic outer box shapes, interactive 3D direct-drag sculpt handles, multi-way (`1–4`) flush driver cutouts with M4 insert bolt circles, and rear Ø52 mm binding-post terminal cups. |
| **FreeCAD & Horn Fitting** | Load custom outer boxes from **FreeCAD (`.FCStd`)** or `.STL`/`.OBJ`/`.3MF`/`.PLY`, pick any real manufacturer speaker driver, specify a target horn channel length (`0.25–4.50 m`) & flare law (`Exponential`, `Hyperbolic`, `Tractrix`, `Conical`, `Reverse Taper`), and automatically fold a collision-free horn channel inside the box. |
| **22 Real-World Presets** | Separated by frequency range (**Sub-Bass**, **Bass/Mid-Bass**, **Midrange**, **High/Tweeter**, **Full-Range 2/3-Way**, **Organic/Sculptural**) covering both **ordinary non-organic** (Sealed, Vented Reflex, Passive Radiator, 4th/6th Bandpass, Planar Folded TL, Horn/Waveguide) and **organic 3D sound tunnels**. |
| **Intersection Diagnostics** | Detects real 3D duct coil self-intersections, acoustic short-circuit tuning shifts, bend kinks ($R/r < 1.08$), thin dividing septums, shell breaches, and driver magnet collisions — with 1-click **Unfold (Keep Acoustics)** into a manufacturable 3D Conch-Helix preserving exact length $L$, volume $V$, and $F_3$. |
| **17 3D Printers & 6 DFM Modes** | Asymmetric `X × Y × Z` build-space adaptation featuring **Prusa i3-Pro (1.75 mm)**, **Anycubic Photon Mono 4K**, **Phrozen Sonic Mighty 16K**, 13 more FDM & Resin SLA/MSLA printers, and **Custom X×Y×Z**, plus **Split Clamshell**, **CNC Stacked Slices (Nested DXF + Dowels)**, **Flat-Pack Wood**, **Mineral Casting**, **5-Axis CNC**, and **6 Resin SLA materials**. |
| **Electro-Acoustic Physics** | 21+ real manufacturer drivers (SB Acoustics, Scan-Speak, Purifi, SEAS, Dayton Audio, Peerless, Morel, Tang Band, FaitalPRO, Eminence, Celestion), Baffle Step Diffraction, Room Placement / SBIR, Passive & Active DSP Crossovers (E12/E24 snapping), Spinorama/DI, EPDR, Excursion, Port Velocity, and CamillaDSP / MiniDSP / EqAPO exports. |

---

## How It Was Created (Architecture & Engineering)

Speaker Studio CAD was engineered around a **bi-directional CAD ↔ Acoustics ↔ DFM feedback loop**: whenever you drag a 3D sculpt handle, import a FreeCAD shell, fold a horn channel, or switch cabinet material/printer, the backend rebuilds the **exact watertight 3D manifold solid**, measures its true internal air volume, surface area, mass, wall resonance modes, and conformed acoustic path, and feeds those physical quantities straight back into the acoustic SPL/diffraction solver and DFM checklist.

### System Architecture

```mermaid
flowchart LR
    UI["React 18 + TypeScript SPA<br/>Three.js 3D CAD Viewport + Plotly.js Charts"]
    API["FastAPI REST + GZip + Static SPA<br/>src/speaker_sim/api.py"]

    subgraph CAD["Watertight 3D CAD & DFM Kernel (src/speaker_sim/cad/)"]
        K["kernel.py<br/>manifold3d Feature Tree, CSG, FFD Sculpt"]
        FC["freecad_import.py<br/>.FCStd / .STL / .OBJ / .3MF Watertight Importer"]
        HF["horn_fitter.py<br/>Defined-Length Area-Preserving Horn Fitter"]
        IX["intersection.py<br/>Self-Intersection Analyzer & Conch-Helix Unfold"]
        DFM["dfm.py & printers.py & exporters.py<br/>17 3D Printers, CNC Slices DXF, Split STL, BOM"]
    end

    subgraph ACOUSTICS["Electro-Acoustic Physics Engine (src/speaker_sim/)"]
        ENC["enclosure/<br/>Sealed, Vented, PR, 4th/6th Bandpass, TMM TL/Horn"]
        DIFF["diffraction.py & room_placement.py<br/>Baffle Step, Edge Roundover, SBIR & Room Modes"]
        XO["crossover/<br/>Passive RLC + Active DSP Biquads + Optimizer"]
        DIAG["diagnostics.py & materials.py<br/>Plate Modes, Port Chuffing, Xmax, 18 Materials"]
    end

    UI <-->|"JSON + Binary STL/DXF/PDF"| API
    API --> K
    FC --> K
    HF --> K
    K --> IX
    K --> DFM
    K -->|"True Cavity Volume, Horn L/Areas, Baffle Dims"| ENC
    API --> ENC
    ENC --> DIFF --> XO --> DIAG
```

### 1. Watertight 3D CAD Kernel (`manifold3d`)
- Built on **[`manifold3d`](https://github.com/elalish/manifold)** (guaranteed watertight boolean CSG), **`trimesh`**, and **`shapely`** — using pure Python prebuilt wheels with zero native CAD-engine runtime lock-in (no FreeCAD binary or `networkx` required).
- **Feature-Tree Execution ([`src/speaker_sim/cad/kernel.py`](src/speaker_sim/cad/kernel.py)):** Evaluates features chronologically (`Origin` → `Datum Planes` → `2D Sketches` → `Internal Acoustic Architecture` → `Outer Box Loft` → `3D Sculpt FFD` → `Hollow Shell` → `Driver Cutouts` → `Edge Fillet/Chamfer` → `Internal Bracing` → `Rear Terminal Cup`) up to an interactive **rollback index** so you can inspect any step of cabinet construction.
- **Direct-Drag 3D Sculpting (`_apply_sculpt_ffd`):** Subdivides faces with `refine_to_length(24.0)` and applies smooth, watertight vertex warping (`warp_batch`) driven by 8 raycasted 3D viewport handles (top crown, bottom base, width, belly bulge/pinch, rear tail pull, baffle slant, helical twist, driver Y offsets, and tunnel bend).
- **Outward Winding Without Heavy Graph Libraries:** Every swept loft verifies signed mesh volume directly in vectorized NumPy (`sum(v0 · (v1 × v2)) / 6`) and falls back to `Manifold.hull_points` on degenerate inputs so booleans never fail.

### 2. Electro-Acoustic Physics Engine
- **Enclosure Topologies ([`src/speaker_sim/enclosure/`](src/speaker_sim/enclosure/)):**
  - Exact Thiele-Small electro-mechanical impedance models for **Sealed** (Butterworth $Q_{tc}$ solver), **Vented Bass-Reflex** (B4/QB3/SC4 alignments + port air velocity / chuffing warning), **Passive Radiator** (PR excursion tracking), and **4th-Order / 6th-Order Series & Parallel Bandpass**.
  - **Transfer-Matrix Method (TMM)** solver for **Transmission Lines, Reverse-Tapered TLs, MLTLs, and Folded Horns** (`transmission_line.py` & `geometry3d.py`) modeling complex wave propagation across arbitrary area profiles $S(u)$, graded acoustic stuffing density ($\text{kg/m}^3$), and piston radiation impedance.
- **Baffle Diffraction, Room Placement & Crossovers:**
  - Models finite baffle step diffraction with edge roundover/chamfer attenuation ([`diffraction.py`](src/speaker_sim/diffraction.py)), **Speaker Boundary Interference Response (SBIR)** & axial room modes ([`room_placement.py`](src/speaker_sim/room_placement.py)), and multi-way **Passive RLC** (with inductor DCR, capacitor ESR, Zobel, Notch, L-Pad, and E12/E24 snapping) + **Active DSP** crossovers ([`crossover/`](src/speaker_sim/crossover/)).
  - Computes **EPDR** (Equivalent Peak Dissipation Resistance), **Spinorama** (On-Axis, Listening Window, Sound Power, Directivity Index), **Group Delay**, **Step/Impulse Response**, and **Cabinet Wall Plate Modes** across 18 materials (including 6 **SLA Photopolymer Resins**, PA12-CF, Birch Ply, MDF, Mineral Composite, Aluminum, and Carbon Fiber).

### 3. Defined-Length Folded Horn Fitter & FreeCAD Importer
- **FreeCAD Outer Box Importer ([`src/speaker_sim/cad/freecad_import.py`](src/speaker_sim/cad/freecad_import.py)):**
  - `.FCStd` files are standard ZIP archives. The importer uses a 4-tier pure-Python extraction pipeline: (1) embedded mesh files inside `.FCStd`, (2) automatic `freecadcmd` tessellation if FreeCAD is installed locally, (3) direct pure-Python vertex extraction from OpenCASCADE `.brp` BRep `Ve` blocks into a watertight `manifold3d` outer hull, and (4) `Document.xml` parametric bounds fallback.
  - Also loads `.STL`, `.OBJ`, `.3MF`, and `.PLY`, auto-detects meters vs. millimeters, aligns FreeCAD Z-up to CAD Y-up, centers geometry, repairs open edges, and persists hulls via `platformdirs`.
- **Folded Horn Channel Auto-Fitter ([`src/speaker_sim/cad/horn_fitter.py`](src/speaker_sim/cad/horn_fitter.py)):**
  - Computes analytical cross-sectional area laws $S(u)$ and horn cutoff frequency $f_c$ for **Exponential** ($f_c = \frac{c \ln(S_m/S_t)}{4\pi L}$), **Hyperbolic (Hypex $T=0.7$)**, **Tractrix**, **Conical**, and **Reverse Taper** horns.
  - Slices the true 3D inner cavity (parametric OR FreeCAD) into 16 horizontal 2D XZ `shapely` polygons so tapered, faceted, or boat-tail hulls are respected accurately at every $(y, z)$ coordinate.
  - Packs area-preserving elliptical cross-sections (wide across cabinet width $X$, slim in the fold spacing $YZ$) behind the driver magnet cylinder using true 9-point semicircular U-turn arcs ($R_{\text{bend}} \ge 1.25\,r$) and a quarter-circle bottom floor exit, guaranteeing **`0` self-intersections**, **`0` bend kinks**, and a real carved horn mouth opening.

### 4. Sound-Way Self-Intersection Analyzer & Property-Preserving Unfold
- **Geometric Collision Engine ([`src/speaker_sim/cad/intersection.py`](src/speaker_sim/cad/intersection.py)):** Evaluates parallel-transport Frenet frames $(T, N, B)$ and exact elliptical support radii along all non-adjacent duct stations to detect coil self-intersections, estimate acoustic short-circuit quarter-wave frequency corruption, flag sharp bends ($R/r < 1.08$), thin dividing septums ($< 6\text{–}8\text{ mm}$), outer-shell breaches, and driver-magnet collisions — rendering crimson/amber 3D collision target rings directly in Three.js.
- **1-Click Unfold (`unfold_tunnel_preserving_acoustics`):** Unwinds colliding planar spirals (like a tight Nautilus coil) into a smooth 3D **Conch-Helix** with area-preserving elliptical ducts, preserving total acoustic length $L$, internal air volume $V$, and bass cutoff $F_3$ (`ΔL ≈ 0.0%`, `ΔV ≈ 0.0%`) while driving collisions to zero.

<table>
  <tr>
    <td><img src="docs/images/nautilus-intersection-before.png" alt="Before Unfold — Self-Intersection Detected" /><br/><sub><b>Before:</b> Tight Nautilus spiral self-intersects (-79 mm), short-circuiting quarter-wave tuning (49 → 93 Hz).</sub></td>
    <td><img src="docs/images/nautilus-unfolded-after.png" alt="After 1-Click Unfold — Sound-Way Clear" /><br/><sub><b>After 1-Click Unfold:</b> 3D Conch-Helix elliptical duct — 0 intersections, Bend R/r 1.49, same L=1.75 m &amp; F3.</sub></td>
  </tr>
</table>

### 5. Real-Life Manufacturing & 17-Printer Asymmetric Build-Space Engine
- **17-Printer Library ([`src/speaker_sim/cad/printers.py`](src/speaker_sim/cad/printers.py)) & Asymmetric Slicing ([`src/speaker_sim/cad/dfm.py`](src/speaker_sim/cad/dfm.py)):**
  - Correctly maps upright cabinet axes `(Width X, Height Y, Depth Z)` onto printer axes `(Bed X Width, Bed Y Depth, Bed Z Height)` and tests both **0° and 90° build-plate rotations** to minimize block count — critical for rectangular resin MSLA vats like **Anycubic Photon Mono 4K (`132 × 80 × 165 mm`)** and **Phrozen Sonic Mighty 16K (`218 × 123 × 235 mm`)** as well as FDM printers like **Prusa i3-Pro 1.75 mm (`200 × 200 × 180 mm`)**.
  - Automatically switches between **FDM filament rules** (Gyroid infill, 45° teardrop roof arches, heat-set M4 brass inserts) and **405 nm SLA/MSLA Resin rules** (isotropic thin walls ≥ 6 mm, Ø4 mm drain vents, UV resin welding, epoxy-bonded M4 inserts — never heat-set in thermoset resin!).
- **6 Manufacturing Workflows:** `3D Print (FDM / SLA)`, `Split Clamshell (2-Half)`, `CNC Stacked Slices (Nested DXF + Solid-Wall Dowels)`, `Flat-Pack Wood`, `Mineral / Resin Casting`, and `5-Axis CNC` — each with live DFM checklists, exploded multi-part 3D assemblies, hardware BOMs, damping wool mass (grams), and step-by-step fabrication plans.

<table>
  <tr>
    <td><img src="docs/images/dfm-printers-phrozen.png" alt="Phrozen Sonic Mighty 16K — 18 Exploded SLA Resin Blocks" /><br/><sub><b>Phrozen Sonic Mighty 16K (218×123×235 mm MSLA):</b> Auto-split into 18 watertight SLA Rigid-4000 blocks with carved horn channels.</sub></td>
    <td><img src="docs/images/dfm-printers-prusa.png" alt="Prusa i3-Pro 1.75mm — 12 Exploded FDM Blocks" /><br/><sub><b>Prusa i3-Pro 1.75 mm (200×200×180 mm FDM):</b> Auto-matched PLA profile, 12 interlocking blocks (2×3×2) + alignment pins.</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/dfm-cnc-slices.png" alt="CNC Stacked Slices & 2D Nested Sheet DXF" /><br/><sub><b>CNC Stacked Slices:</b> Horizontal plywood/MDF laminations, solid-wall dowel rods &amp; 2D bin-packed DXF sheet nesting.</sub></td>
    <td><img src="docs/images/acoustic-dashboard.png" alt="Acoustic Analysis Dashboard" /><br/><sub><b>Acoustic Dashboard:</b> On-Axis/In-Room SPL, Phase/Inverted Null, Impedance/EPDR, Excursion, Port Velocity &amp; Spinorama.</sub></td>
  </tr>
</table>

### Technology Stack & Repository Layout

- **Backend:** Python 3.12+, FastAPI, Uvicorn, Pydantic v2, NumPy, SciPy, `manifold3d`, `trimesh`, `shapely`, `ezdxf`, `matplotlib`, `typer`, `platformdirs`, managed with [`uv`](https://docs.astral.sh/uv/).
- **Frontend:** React 18, TypeScript, Vite 6 (code-split vendor chunks), Three.js (WebGL CAD viewport + interactive raycasted drag handles + cutaway clipping), Plotly.js, Lucide icons.
- **Packaging:** Multi-stage production `Dockerfile` & `docker-compose.yml`, GitHub Actions CI, optional Tauri 2 desktop wrapper (`src-tauri/`), and portable Agent Skill (`.agents/skills/speaker-analyzer/`).

```text
speaker-maker/
├── src/speaker_sim/
│   ├── api.py                  # Production FastAPI server (GZip, security headers, upload guards, SPA mount)
│   ├── cli.py                  # Typer headless CLI (`speaker-sim`)
│   ├── analysis.py             # Full multi-way electro-acoustic system solver
│   ├── geometry3d.py           # 3D tunnel lofting, TMM spatial pressure field, reverse topology optimizer
│   ├── diffraction.py          # Finite baffle step diffraction & edge roundover
│   ├── room_placement.py       # SBIR boundary reflections & room axial modes
│   ├── materials.py            # 18 cabinet materials (including 6 SLA resins) & plate resonance modes
│   ├── storage.py              # 21+ real manufacturer drivers & 22 frequency-band speaker presets
│   ├── cad/
│   │   ├── kernel.py           # Onshape-style manifold3d CSG kernel & FFD 3D sculpt modifiers
│   │   ├── freecad_import.py   # .FCStd / .STL / .OBJ / .3MF / .PLY watertight outer-box importer
│   │   ├── horn_fitter.py      # Defined-length folded horn auto-fitter (5 flare laws + box auto-expand)
│   │   ├── intersection.py     # Sound-way self-intersection detector & 3D Conch-Helix unfold solver
│   │   ├── printers.py         # 17 3D printer profiles (Prusa i3-Pro, Photon 4K, Mighty 16K + more)
│   │   ├── dfm.py              # 6 manufacturing processes, asymmetric bed splits, CNC slices, build plans
│   │   └── exporters.py        # Watertight / segmented STL & 2D nested CNC DXF exporters
│   ├── enclosure/              # Sealed, Vented, Passive Radiator, 4th/6th Bandpass, TMM TL
│   ├── crossover/              # Passive RLC, Active DSP biquads (CamillaDSP/MiniDSP/EqAPO), optimizer
│   └── exports/                # Baffle DXF, Cut-List CSV/PDF, Crossover BOM CSV, SVG/PNG plots
├── frontend/                   # React 18 + TypeScript + Three.js + Plotly.js CAD Studio UI
├── tests/                      # 17 automated physics, CAD, horn-fit, FreeCAD & production API tests
├── examples/                   # Sample JSON system configs for CLI usage
├── src-tauri/                  # Optional Tauri 2 desktop app wrapper
├── .agents/skills/speaker-analyzer/ # Portable Antigravity Agent Skill
├── Dockerfile & docker-compose.yml  # Multi-stage production container deployment
└── start.py                    # Cross-platform local & production launcher
```

---

## How to Use It

### Download Native Installers (Recommended — Zero Dependencies)

Download the pre-built standalone installer for your OS from [**GitHub Releases**](https://github.com/ondraspa/speaker-maker/releases) (no Python or Node.js required):

| Platform | Package | Install Instructions |
| --- | --- | --- |
| **macOS Apple Silicon (M1–M4)** | `SpeakerStudioCAD-<ver>-macos-arm64.dmg` | Open `.dmg` → drag **Speaker Studio CAD.app** to **Applications** |
| **macOS Intel (`x86_64`)** | `SpeakerStudioCAD-<ver>-macos-x86_64.dmg` | Open `.dmg` → drag **Speaker Studio CAD.app** to **Applications** |
| **Linux — Debian / Ubuntu / Mint** | `speaker-studio-cad_<ver>_amd64.deb` | `sudo apt install ./speaker-studio-cad_<ver>_amd64.deb` |
| **Linux — Fedora / RHEL / openSUSE** | `speaker-studio-cad-<ver>-1.x86_64.rpm` | `sudo dnf install ./speaker-studio-cad-<ver>-1.x86_64.rpm` |
| **Linux — Arch / Manjaro / EndeavourOS** | `speaker-studio-cad-<ver>-1-x86_64.pkg.tar.zst` | `sudo pacman -U ./speaker-studio-cad-<ver>-1-x86_64.pkg.tar.zst` *(or build from [`packaging/archlinux/PKGBUILD`](packaging/archlinux/PKGBUILD) via `makepkg -si`)* |
| **Windows 10 / 11 (`x64`)** | `SpeakerStudioCAD-<ver>-windows-x64-setup.exe` | Run the Setup Wizard → launch from Start Menu or Desktop |

> Every installed binary also includes the headless CLI via `speaker-studio-cad --cli ...` and built-in self-test via `speaker-studio-cad --health-check`.

### Installation & Quick Start (From Source or Docker)

#### Option A — Run Locally (macOS, Linux, Windows)

**Prerequisites:** [Python 3.12+](https://www.python.org/), [`uv`](https://docs.astral.sh/uv/getting-started/installation/), and [Node.js 20+](https://nodejs.org/).

```bash
git clone https://github.com/ondraspa/speaker-maker.git
cd speaker-maker

# 1. Install Python backend & CAD dependencies
uv sync --extra dev

# 2. Build the production React + Three.js UI
cd frontend && npm ci && npm run build && cd ..

# 3. Launch Speaker Studio CAD (opens http://127.0.0.1:8765 automatically)
uv run python start.py
```

For headless production mode (e.g., on a LAN server or VM):

```bash
uv run python start.py --prod --port 8765 --workers 2
```

#### Option B — Production Docker Container (One Command)

```bash
git clone https://github.com/ondraspa/speaker-maker.git
cd speaker-maker
docker compose up -d --build
```

Open **`http://127.0.0.1:8765`** — imported FreeCAD shells and custom drivers persist automatically in the `speaker_studio_data` Docker volume. Verify health at `http://127.0.0.1:8765/api/health`.

---

### Workflow 1: Load Real-World Presets by Frequency Band

![Speaker Preset Gallery — 22 Designs Separated by Frequency Band](docs/images/preset-gallery.png)

1. Click **`Speaker Presets (22)`** in the top bar (or use the **`Quick Load by Band...`** dropdown).
2. Filter by frequency band (**Sub-Bass**, **Bass / Mid-Bass**, **Midrange**, **High / Tweeter**, **Full-Range 2/3-Way**, **Organic / Sculptural**) or toggle **Ordinary Non-Organic** vs. **Organic** construction approaches.
3. Click any card to load real manufacturer drivers, calibrated dimensions, internal baffles/ports/tunnels, and crossover networks immediately into both the 3D CAD viewport and the Acoustic Dashboard.

---

### Workflow 2: Create an Outer Box or Import from FreeCAD & Fit a Horn Channel

1. In **Part Studio 3D**, click **`Horn Channel`** or **`FreeCAD Box`** in the top toolbar to open the **Horn Channel Fitter & FreeCAD Box** panel.
2. **Choose your outer box:**
   - Select any of the **9 parametric outer shapes** (Classic Rectangular, Beveled Studio, Trapezoid PA, Slanted Time-Aligned, Curved Arch, Lute/Boat-Tail, Faceted Polyhedron, Organic Loft, Conformal Pod) and adjust `W × H × D (mm)`, **OR**
   - Click **`Load FreeCAD (.FCStd / .STL / .OBJ / .3MF)`** to import your own custom outer enclosure from FreeCAD (or click **`FC Sculpted`**, **`FC Hex Pod`**, or **`FC Compact`** to try a built-in FreeCAD sample shell).
3. **Select your wanted speaker driver** (e.g., 3"–12" real manufacturer models showing exact flange Ø, cutout Ø, and $S_d\ \text{cm}^2$).
4. Set **Target Horn Length (m)**, **Flare Expansion** (`Exponential`, `Hyperbolic`, `Tractrix`, `Conical`, `Reverse Taper`), **Throat/Mouth Area (`×Sd`)**, and **Mouth Exit** (`Front-Bottom` / `Rear-Bottom`).
   - Check **`Auto-expand outer box if target length exceeds cavity`** if you want the app to scale the box up automatically when a long horn cannot fit inside the initial dimensions.
5. Click **`Fit Horn Channel to Outer Box`**. The live telemetry card reports exact **Achieved L / Target L**, **Horn Cutoff $f_c$ (Hz)**, **Estimated $F_3$**, **Fold Passes**, and **`0` Self-Intersections**, while the 3D viewport updates with the solid horn duct walls and carved mouth opening.

---

### Workflow 3: Direct 3D Sculpting & Unfolding Self-Intersecting Tunnels

- **Drag to Reshape in 3D:** Click **`3D Sculpt`** (or toggle **`3D Handles`** at the bottom of the viewport) and drag the glowing cyan/green/amber/crimson spheres directly on the 3D model to stretch height, pull rear depth, bulge sides, slide woofer/tweeter cutouts, or adjust tunnel curvature — acoustics recalculate automatically.
- **Fit Internal Tunnel to Outer Box:** Click **`Reshape to Box`** to conform any internal tunnel cleanly inside your current sculpted outer hull.
- **Fix Self-Intersections Without Losing Bass Extension:** Whenever the green/red **Sound-Way** badge warns of coil intersections or bend kinks, click **`Unfold Tunnel`** (or **`Unfold & Keep Acoustics`**) to convert the tunnel into a collision-free 3D Conch-Helix keeping the same acoustic length $L$, volume $V$, and $F_3$.

---

### Workflow 4: Adapt & Export for Your 3D Printer, CNC Router, or Woodshop

1. Switch to the **`DFM & Manufacturing`** tab at the bottom.
2. Pick your real-life fabrication method:
   - **`3D Print FDM / SLA`:** Pick your exact **3D Printer Model** (**Prusa i3-Pro 1.75 mm**, **Anycubic Photon Mono 4K**, **Phrozen Sonic Mighty 16K**, or 14 other FDM/SLA/Custom models) or enter custom `Bed X × Bed Y × Bed Z (mm)`. Toggle **Bed-Split Blocks** vs. **Overhang Heatmap** and use the **Explode Assembly** slider to inspect every printable part inside the cyan wireframe build-volume cage.
   - **`Split Clamshell (2-Half)`:** Left/Right symmetry or Removable Front Baffle with Ø6 mm alignment pin bores for zero-support printing or 3-axis milling.
   - **`CNC Stacked Slices`:** Configure plywood/MDF sheet thickness, stock sheet size, endmill Ø, and alignment dowels; inspect both the exploded 3D stack and the 2D nested sheet yield preview.
   - **`Flat-Pack Wood`**, **`Mineral / Resin Cast`**, or **`5-Axis CNC`**.
3. Click **`Auto-Reshape & Fix All Problems`** to turn every DFM check **`PASS`** (automatically matching FDM vs. SLA resin materials, wall thickness, teardrop roofs, terminal cup, and driver clearances).
4. Export production files directly:
   - **`Export Bed-Split Printable STL`** / **`Export Split Clamshell Halves STL`** / **`Export Full Watertight STL`**
   - **`Export Nested CNC DXF Sheets`** (separate CAM layers: `SHEET_BOUNDARY`, `OUTER_PROFILE`, `INNER_POCKET`, `DOWEL_HOLES`, `SLICE_LABELS`)
   - Follow the generated **Real-Life Workshop Build Guide** (estimated cost, damping wool grams, hardware BOM, and step-by-step assembly sequence).

---

### Workflow 5: Acoustic Dashboard, Room Placement (SBIR), Crossovers & Exports

1. Switch to **`Acoustic Analysis`** to inspect the 2×2 Dashboard (`SPL & Inverted Null`, `Room & SBIR`, `Spinorama / DI`, `Diffraction & BSC`, `Impedance & EPDR`, `Phase / Group Delay / Step`, `Excursion & Vent Velocity`).
2. Import your own `.FRD` / `.ZMA` driver measurements under **`Drivers`**, configure room boundaries under **`Room`**, or run **`Auto-Optimize Crossover & BSC`** under **`Xover`** (with E12/E24 real component snapping).
3. Pin up to 4 **Config Overlays** to A/B-compare box designs on the same charts.
4. Open **`Cut-List & Export`** to download **Watertight STL**, **Bed-Split STL**, **Multi-Body OBJ**, **Nested CNC DXF**, **2D Front Baffle DXF**, **Blueprint & Cut-List PDF/CSV**, **Crossover BOM CSV**, and **CamillaDSP / MiniDSP / EqualizerAPO** filter files.

---

### Headless CLI, Docker Production & Antigravity Agent Skill

- **Headless CLI:**
  ```bash
  uv run speaker-sim solve --config examples/two_way_bookshelf.json --out out/bookshelf --format svg
  ```
- **Optional Tauri 2 Desktop App** (requires Rust + `@tauri-apps/cli`):
  ```bash
  cd src-tauri && cargo tauri build
  ```
- **Portable Antigravity Agent Skill:** Installed in [`.agents/skills/speaker-analyzer/SKILL.md`](.agents/skills/speaker-analyzer/SKILL.md) with schema reference in [`.agents/skills/speaker-analyzer/references/design_schema.md`](.agents/skills/speaker-analyzer/references/design_schema.md).

#### Production Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `HOST` | `127.0.0.1` (`0.0.0.0` in Docker / `--prod`) | Network bind interface |
| `PORT` | `8765` | HTTP server port (cloud hosts inject `$PORT`) |
| `WORKERS` | `2` (Docker) / `1` (local) | Uvicorn worker processes |
| `LOG_LEVEL` | `info` | Uvicorn log verbosity |
| `SPEAKER_CORS_ORIGINS` | `*` | Comma-separated allowed CORS origins |

---

## REST API Reference

Interactive OpenAPI/Swagger documentation is available at **`/docs`** when the server is running. Key endpoints:

- `GET /api/health` — Health & version check (`{"status": "ok", "version": "1.0.0"}`)
- `GET /api/templates` · `GET /api/drivers` · `GET /api/materials` · `GET /api/cad/printers` — Built-in presets, manufacturer drivers, materials (including 6 SLA resins), and 17 3D printers
- `POST /api/simulate` — Full electro-acoustic simulation, diffraction, SBIR, BOM, cut-list & diagnostics
- `POST /api/cad/evaluate` — Evaluate parametric Feature Tree into watertight `manifold3d` solids, DFM report, sound-way check & synced SPL
- `POST /api/cad/import-outer-shell` — Upload FreeCAD (`.FCStd`) or `.STL`/`.OBJ`/`.3MF`/`.PLY` outer box shell (25 MB limit)
- `POST /api/cad/fit-horn` — Fit a defined-length folded horn channel + wanted speaker driver inside the outer box
- `POST /api/cad/conform-tunnel` · `POST /api/cad/unfold-preserve` · `POST /api/cad/auto-adapt` — Auto-reshape tunnel to box, unfold intersections preserving acoustics, and 1-click DFM adaptation
- `POST /api/cad/export/stl?segmented=true` · `POST /api/cad/export/cnc-dxf` · `POST /api/export/dsp` · `POST /api/export/cutlist/pdf` — Fabrication & DSP exports

---

## Testing & Development

```bash
# Run all 17 backend physics, CAD, horn-fitter, FreeCAD, printer & production API tests
uv run pytest -v

# Run frontend dev server with live proxy to FastAPI backend (port 8765)
uv run python start.py --no-browser &
cd frontend && npm run dev
```

## License

Released under the [MIT License](LICENSE).

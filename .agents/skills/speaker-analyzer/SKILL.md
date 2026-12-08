---
name: speaker-analyzer
description: Multiplatform acoustic analysis skill for loudspeaker enclosures (Sealed, Bass Reflex, Passive Radiator, 4th/6th-Order Bandpass, Forward & Reverse-Tapered/Inverse Transmission Lines), 2D/3D Baffle Step Diffraction & Edge-Rounding, Passive & Active DSP Baffle-Step Compensation (BSC) and Multi-Way Crossovers (2-way to 4-way), plus CAD (.dxf), Cut-List (CSV/PDF), BOM, and DSP biquad exports.
---

# Speaker Analyzer Skill

Use this skill to run headless loudspeaker acoustic simulations, inverse transmission-line optimization, crossover/BSC synthesis, and CAD/cut-list exports, or to launch the interactive cross-platform web/desktop UI.

## Prerequisites

Ensure `uv` and Python 3.11+ are installed. From the repository root:

```bash
uv sync --extra dev
```

## 1. Headless CLI Mode (Recommended for Agent Workflows)

### Run a Full System Simulation
Evaluates up to 4 drivers (Subwoofer, Woofer, Midrange, Tweeter) across 10 Hz – 20 kHz, writing `metrics.json` and SVG/PNG plots:

```bash
uv run speaker-sim solve --config examples/two_way_bookshelf.json --out out/bookshelf --format svg
```

Key metrics reported in `metrics.json`:
- `f3_hz`, `f6_hz`, `f10_hz`: Low-frequency cutoff points relative to passband reference SPL.
- `min_impedance_ohm`, `min_impedance_hz`, `epdr_min_ohm`, `epdr_min_hz`: Amplifier load severity and Equivalent Peak Dissipation Resistance.
- `max_excursion_mm`, `xmax_exceeded`, `max_port_velocity_ms`, `chuffing_warning`: Mechanical and aerodynamic limits at the configured input power (Watts).
- `crossover_null_depth_db`: Depth of the inverted-polarity null at crossover points (deeper negative dB indicates tighter phase alignment).

### Reverse-Topology Organic 3D Sound Tunnel Generator
Synthesizes a new organic 3D resonance chamber (`nautilus_spiral`, `organic_serpentine`, `teardrop_cavity`, `folded_taper`, or `freeform_spline`) optimizing spline radii, length, and damping under target F3, volume, and weight/material budgets, and exports 3D `.STL`/`.OBJ` + `diagnostics.json`:

```bash
uv run speaker-sim optimize-organic --config examples/two_way_bookshelf.json --shape nautilus_spiral --target-f3 42 --max-weight-kg 12 --max-volume-l 38 --out out/organic
```

### Inverse Transmission Line (TL) Optimization
Runs a vectorized SciPy `differential_evolution` solver to find optimal line length, reverse-taper ratio, driver offset, and fibrous stuffing density gradient given a target SPL and maximum cabinet volume:

```bash
uv run speaker-sim optimize-tl --config examples/tapered_mltl.json --target-f3 38 --max-volume-l 45 --out out/tl_opt.json
```

### Auto-Optimize Crossover & BSC
Tunes passive component values (with optional E12/E24 standard snapping) or active DSP biquads against real `.FRD`/`.ZMA` data and simulated baffle diffraction:

```bash
uv run speaker-sim optimize-xover --config examples/two_way_bookshelf.json --snap e24 --out out/xover_opt.json
```

### Export CAD (`.dxf`), Cut-List (CSV/PDF), BOM & DSP Filters
```bash
uv run speaker-sim export --config examples/two_way_bookshelf.json --out out/exports --dsp camilladsp
```
Supported `--dsp` targets: `minidsp`, `sigmadsp`, `camilladsp`, `eqapo`.

## 2. Interactive Web / Desktop Mode

Launch the local FastAPI backend and open the interactive browser UI at `http://127.0.0.1:8765`:

```bash
uv run python start.py
```

The interactive UI (**Speaker Studio CAD**) follows an Onshape-inspired parametric CAD layout with:
- **Part Studio 3D:** Watertight `manifold3d` solid engine, Feature List with draggable Rollback Bar, Parts list, editable `#Variables`, 8 watertight outer box shapes, **8 interactive 3D direct-drag sculpt handles**, **Automatic Reshape to Box** (cavity-aware 2D slice scanning + driver magnet/flange clearance + acoustic-optimal tunnel folding), translucent Datum Planes, floating Feature Dialog, and live standing-wave pressure heatmap inside the organic sound tunnel
- **2D Sketcher:** Draggable C² organic tunnel spline control points and constrained baffle profile dimensions
- **DFM & Manufacturing Studio:** One-click **"Auto-Reshape & Fix All Problems"** across **6 real-life problem-free manufacturing approaches**: **3D Print FDM/SLS** (auto bed-split interlocking blocks + build-plate preview, 45° teardrop roofs, M4 brass heat-set inserts, rear Ø52mm terminal cup), **Split Clamshell (2-Half)** (exploded Left/Right or Front/Back halves with Ø6mm alignment pins for zero overhangs & open tunnel wool/crossover access), **CNC Stacked Slices** (solid-wall alignment dowels, slice-to-slice glue overlap check, corner auto-fillet, 2D nested `.DXF` sheets), **Flat-Pack Wood** (planarized table-saw panels + straight folded baffles), **Mineral / Resin Cast** (2-part split mold + draft), and **5-Axis CNC** (removable front baffle + CLD ribs) — complete with Hardware BOM, Damping Wool mass (g), and 5-step Workshop Build Guide
- **Acoustic Analysis & Crossover Studio:** Multi-Configuration Overlay (up to 4), VituixCAD 2×2 Dashboard, Spinorama/DI, 2D Baffle Designer, and Passive/DSP Crossover Builder

## 3. Configuration Schema Reference

See [references/design_schema.md](references/design_schema.md) for the complete `SystemDesign` JSON schema and `.FRD`/`.ZMA` file format notes.

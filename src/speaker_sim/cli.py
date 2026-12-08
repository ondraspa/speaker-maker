"""Typer CLI (`speaker-sim`) for headless Antigravity Agent Skill execution and server launch."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
import uvicorn

from speaker_sim.analysis import analyze_system
from speaker_sim.constants import make_frequency_grid
from speaker_sim.crossover import export_dsp_filters, optimize_crossover_and_bsc
from speaker_sim.diagnostics import diagnose_resonances_and_problems
from speaker_sim.enclosure import optimize_inverse_tl
from speaker_sim.exports import (
    bom_to_csv,
    cutlist_to_csv,
    generate_analysis_plots,
    generate_baffle_dxf,
    generate_cutlist_pdf,
)
from speaker_sim.geometry3d import (
    build_3d_speaker_model,
    export_model_obj,
    export_model_stl,
    optimize_organic_shape_reverse_topology,
)
from speaker_sim.models import SystemDesign
from speaker_sim.storage import default_two_way_design

app = typer.Typer(
    name="speaker-sim",
    help="Cross-platform Speaker Enclosure, Baffle Diffraction & Crossover Acoustic Analysis CLI.",
    no_args_is_help=True,
)


def _load_design(config: Optional[Path]) -> SystemDesign:
    if config is None:
        return default_two_way_design()
    data = json.loads(config.read_text(encoding="utf-8"))
    return SystemDesign.model_validate(data)


@app.command()
def solve(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to design.json (uses default 2-way if omitted)"),
    out: Path = typer.Option(Path("out"), "--out", "-o", help="Output directory for metrics.json and plots"),
    fmt: str = typer.Option("svg", "--format", "-f", help="Plot image format: svg or png"),
    no_plots: bool = typer.Option(False, "--no-plots", help="Skip generating plot images"),
) -> None:
    """Run full 10 Hz - 20 kHz acoustic simulation and output JSON metrics + SVG/PNG plots."""
    design = _load_design(config)
    result = analyze_system(design)
    out.mkdir(parents=True, exist_ok=True)

    metrics_path = out / "metrics.json"
    metrics_path.write_text(json.dumps(result["summary"], indent=2), encoding="utf-8")

    full_path = out / "simulation_full.json"
    full_path.write_text(json.dumps(result, indent=2), encoding="utf-8")

    plots: list[Path] = []
    if not no_plots:
        plots = generate_analysis_plots(result, out, fmt=fmt)

    typer.echo(f"Simulated: {design.name}")
    typer.echo(json.dumps(result["summary"], indent=2))
    typer.echo(f"Saved metrics to {metrics_path} and {len(plots)} plot(s) to {out}")


@app.command("optimize-tl")
def optimize_tl(
    config: Path = typer.Option(..., "--config", "-c", help="Path to TL design.json"),
    driver_index: int = typer.Option(0, "--driver", help="Driver index to optimize"),
    target_f3: float = typer.Option(38.0, "--target-f3", help="Target low-frequency F3 (Hz)"),
    max_volume_l: float = typer.Option(50.0, "--max-volume-l", help="Maximum internal line volume (L)"),
    max_length_m: float = typer.Option(2.8, "--max-length-m", help="Maximum acoustic line length (m)"),
    max_iter: int = typer.Option(45, "--max-iter", help="Differential evolution max iterations"),
    out: Path = typer.Option(Path("out/tl_optimized.json"), "--out", "-o", help="Output optimized design JSON"),
) -> None:
    """Run Inverse Transmission Line differential_evolution optimizer."""
    design = _load_design(config)
    drv = design.drivers[driver_index]
    freqs = make_frequency_grid()
    best_enc, summary = optimize_inverse_tl(
        freqs, drv.ts, drv.enclosure, target_f3, max_volume_l, max_length_m, max_iter=max_iter
    )
    design.drivers[driver_index].enclosure = best_enc
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(design.model_dump_json(indent=2), encoding="utf-8")
    typer.echo(json.dumps(summary, indent=2))
    typer.echo(f"Wrote optimized design to {out}")


@app.command("optimize-xover")
def optimize_xover(
    config: Path = typer.Option(..., "--config", "-c", help="Path to multi-way design.json"),
    snap: str = typer.Option("e24", "--snap", help="Standard value snapping: none, e12, e24"),
    out: Path = typer.Option(Path("out/xover_optimized.json"), "--out", "-o", help="Output optimized design JSON"),
) -> None:
    """Auto-optimize passive/DSP crossover and BSC values."""
    design = _load_design(config)
    updated, summary = optimize_crossover_and_bsc(design, snap_series=snap)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(updated.model_dump_json(indent=2), encoding="utf-8")
    typer.echo(json.dumps(summary, indent=2))
    typer.echo(f"Wrote optimized design to {out}")


@app.command("optimize-organic")
def optimize_organic(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to design.json"),
    shape_family: str = typer.Option("nautilus_spiral", "--shape", help="nautilus_spiral, organic_serpentine, teardrop_cavity, folded_taper, freeform_spline"),
    target_f3: float = typer.Option(42.0, "--target-f3", help="Target low-frequency F3 (Hz)"),
    max_weight_kg: float = typer.Option(12.0, "--max-weight-kg", help="Maximum total speaker weight (kg)"),
    max_volume_l: float = typer.Option(38.0, "--max-volume-l", help="Maximum internal tunnel volume (L)"),
    max_iter: int = typer.Option(30, "--max-iter"),
    out: Path = typer.Option(Path("out/organic_optimized"), "--out", "-o", help="Output directory for JSON + 3D STL/OBJ"),
) -> None:
    """Reverse-topology organic sound tunnel generator optimizing shape, weight, and resonance suppression."""
    design = _load_design(config)
    updated, summary = optimize_organic_shape_reverse_topology(
        design,
        target_f3_hz=target_f3,
        max_weight_kg=max_weight_kg,
        max_volume_l=max_volume_l,
        shape_family=shape_family,
        max_iter=max_iter,
    )
    out.mkdir(parents=True, exist_ok=True)
    (out / "design_organic.json").write_text(updated.model_dump_json(indent=2), encoding="utf-8")
    export_model_stl(updated, include_shell=True, out_path=out / "speaker_organic_3d.stl")
    export_model_obj(updated, out_path=out / "speaker_organic_3d.obj")
    sim = analyze_system(updated)
    model3d = build_3d_speaker_model(updated)
    diag = diagnose_resonances_and_problems(updated, sim, model3d)
    (out / "diagnostics.json").write_text(json.dumps(diag, indent=2), encoding="utf-8")
    typer.echo(json.dumps(summary, indent=2))
    typer.echo(f"Exported organic design, 3D STL/OBJ, and resonance diagnostics to {out}")


@app.command()
def export(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Path to design.json"),
    out: Path = typer.Option(Path("out/exports"), "--out", "-o", help="Export output directory"),
    dsp: str = typer.Option("camilladsp", "--dsp", help="DSP format: minidsp, sigmadsp, camilladsp, eqapo"),
) -> None:
    """Export 3D STL/OBJ, DXF CAD outline, Cut-List (CSV + PDF), Passive BOM (CSV), and DSP filters."""
    design = _load_design(config)
    out.mkdir(parents=True, exist_ok=True)

    sim = analyze_system(design)
    (out / "cutlist.csv").write_text(cutlist_to_csv(design), encoding="utf-8")
    generate_cutlist_pdf(design, out / "enclosure_blueprint.pdf")
    generate_baffle_dxf(design, out / "enclosure_baffle.dxf")
    export_model_stl(design, include_shell=True, out_path=out / "speaker_organic_3d.stl")
    export_model_obj(design, out_path=out / "speaker_organic_3d.obj")
    (out / "crossover_bom.csv").write_text(bom_to_csv(sim), encoding="utf-8")

    dsp_ext = "yaml" if dsp.lower() == "camilladsp" else "txt"
    (out / f"dsp_{dsp.lower()}.{dsp_ext}").write_text(export_dsp_filters(design, dsp), encoding="utf-8")
    typer.echo(f"Exported 3D STL/OBJ, cutlist.csv, enclosure_blueprint.pdf, enclosure_baffle.dxf, crossover_bom.csv, and dsp_{dsp.lower()}.{dsp_ext} to {out}")


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8765, "--port"),
) -> None:
    """Start the FastAPI backend + Web UI server."""
    uvicorn.run("speaker_sim.api:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()

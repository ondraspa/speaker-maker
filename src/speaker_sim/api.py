"""FastAPI backend for Speaker Analyzer (REST API + static React frontend hosting)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from speaker_sim import __version__
from speaker_sim.analysis import analyze_system
from speaker_sim.cad import (
    CadDocument,
    auto_adapt_for_manufacturing,
    auto_fit_tunnel_to_outer_box,
    create_sample_freecad_shell,
    default_cad_document,
    evaluate_cad_solids,
    evaluate_dfm_report,
    export_cad_stl,
    export_cnc_nested_dxf,
    fit_horn_channel_to_box,
    import_outer_shell_bytes,
    list_printers,
    serialize_cad_evaluation,
    unfold_tunnel_preserving_acoustics,
)
from speaker_sim.constants import make_frequency_grid
from speaker_sim.crossover import export_dsp_filters, optimize_crossover_and_bsc
from speaker_sim.diagnostics import diagnose_resonances_and_problems
from speaker_sim.enclosure import optimize_inverse_tl, sealed_vb_for_qtc, vented_alignment_params
from speaker_sim.exports import (
    bom_to_csv,
    cutlist_to_csv,
    extract_bom_items,
    generate_baffle_dxf,
    generate_cutlist_pdf,
    generate_cutlist_rows,
)
from speaker_sim.geometry3d import (
    build_3d_speaker_model,
    export_model_obj,
    export_model_stl,
    optimize_organic_shape_reverse_topology,
)
from speaker_sim.io_parsers import parse_frd_zma_text
from speaker_sim.materials import list_materials
from speaker_sim.models import (
    CrossoverOptimizationRequest,
    DriverTS,
    HornFlareType,
    OrganicShapeOptimizationRequest,
    SystemDesign,
    TlOptimizationRequest,
)
from speaker_sim.room_placement import PLACEMENT_PRESETS
from speaker_sim.storage import (
    SPEAKER_TYPE_PROFILES,
    builtin_project_templates,
    default_two_way_design,
    list_drivers,
    save_driver,
)

_MAX_CURVE_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB max for FRD/ZMA text files
_MAX_CAD_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MB max for FreeCAD/STL/OBJ/3MF shells
_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#0f172a"/>'
    '<rect x="14" y="8" width="36" height="48" rx="7" fill="none" stroke="#38bdf8" stroke-width="3.2"/>'
    '<circle cx="32" cy="21" r="5" fill="#38bdf8"/>'
    '<circle cx="32" cy="40" r="10.5" fill="none" stroke="#818cf8" stroke-width="3.2"/>'
    '<circle cx="32" cy="40" r="3.8" fill="#38bdf8"/>'
    "</svg>"
)

app = FastAPI(
    title="Speaker Studio CAD & Acoustic Engine",
    version=__version__,
    description="Cross-platform Speaker Enclosure, 3D CAD/DFM, Horn Fitter, FreeCAD Importer & Acoustic Analysis API",
)

_raw_origins = os.getenv("SPEAKER_CORS_ORIGINS", "*").strip()
_allowed_origins = ["*"] if _raw_origins == "*" else [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=_allowed_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1024)


@app.middleware("http")
async def _production_headers_middleware(request: Request, call_next: Any) -> Response:
    response: Response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    elif request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/favicon.ico", include_in_schema=False)
@app.get("/favicon.svg", include_in_schema=False)
def favicon() -> Response:
    return Response(
        content=_FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/default-design")
def get_default_design() -> dict[str, Any]:
    # Start in Nautilus Organic 3D Monitor mode so users immediately see the organic tunnel & 3D analysis
    return builtin_project_templates()[0]["design"]


@app.get("/api/templates")
def get_templates() -> list[dict[str, Any]]:
    return builtin_project_templates()


@app.get("/api/drivers")
def get_drivers() -> list[dict[str, Any]]:
    return list_drivers()


@app.post("/api/drivers/{driver_id}")
def post_driver(driver_id: str, payload: dict[str, Any]) -> dict[str, str]:
    path = save_driver(driver_id, payload)
    return {"saved": str(path)}


@app.get("/api/materials")
def get_materials() -> list[dict[str, Any]]:
    return list_materials()


@app.get("/api/placement-presets")
def get_placement_presets() -> dict[str, Any]:
    return PLACEMENT_PRESETS


@app.get("/api/speaker-types")
def get_speaker_types() -> dict[str, Any]:
    return SPEAKER_TYPE_PROFILES


@app.post("/api/simulate")
def simulate(design: SystemDesign) -> dict[str, Any]:
    try:
        result = analyze_system(design)
        result["bom"] = extract_bom_items(result)
        result["cutlist"] = generate_cutlist_rows(design)
        model3d = build_3d_speaker_model(design)
        result["model3d"] = model3d
        result["diagnostics"] = diagnose_resonances_and_problems(design, result, model3d)
        return result
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/model3d")
def api_model3d(design: SystemDesign) -> dict[str, Any]:
    try:
        return build_3d_speaker_model(design)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/optimize/organic")
def api_optimize_organic(req: OrganicShapeOptimizationRequest) -> dict[str, Any]:
    if req.driver_index < 0 or req.driver_index >= len(req.design.drivers):
        raise HTTPException(status_code=400, detail="Invalid driver_index.")
    updated_design, summary = optimize_organic_shape_reverse_topology(
        req.design,
        driver_index=req.driver_index,
        target_f3_hz=req.target_f3_hz,
        max_weight_kg=req.max_weight_kg,
        max_volume_l=req.max_volume_l,
        max_length_m=req.max_length_m,
        shape_family=req.shape_family,
        max_iter=req.max_iter,
        seed=req.seed,
    )
    sim = analyze_system(updated_design)
    sim["bom"] = extract_bom_items(sim)
    sim["cutlist"] = generate_cutlist_rows(updated_design)
    model3d = build_3d_speaker_model(updated_design)
    sim["model3d"] = model3d
    sim["diagnostics"] = diagnose_resonances_and_problems(updated_design, sim, model3d)
    return {
        "design": updated_design.model_dump(),
        "optimization": summary,
        "simulation": sim,
    }


@app.post("/api/alignments/sealed")
def calc_sealed_alignment(
    ts: DriverTS,
    target_qtc: float = Query(0.707, ge=0.5, le=1.5),
    fill_factor: float = Query(1.08, ge=1.0, le=1.25),
) -> dict[str, float]:
    try:
        vb = sealed_vb_for_qtc(ts, target_qtc, fill_factor)
        return {"vb_l": round(vb, 2), "target_qtc": target_qtc}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/alignments/vented")
def calc_vented_alignment(
    ts: DriverTS,
    alignment: str = Query("b4"),
) -> dict[str, float]:
    vb, fb = vented_alignment_params(ts, alignment)
    return {"vb_l": round(vb, 2), "fb_hz": round(fb, 2), "alignment": alignment}


@app.post("/api/optimize/tl")
def api_optimize_tl(req: TlOptimizationRequest) -> dict[str, Any]:
    if req.driver_index < 0 or req.driver_index >= len(req.design.drivers):
        raise HTTPException(status_code=400, detail="Invalid driver_index.")
    drv = req.design.drivers[req.driver_index]
    freqs = make_frequency_grid()
    best_enc, summary = optimize_inverse_tl(
        freqs,
        drv.ts,
        drv.enclosure,
        target_f3_hz=req.target_f3_hz,
        max_volume_l=req.max_volume_l,
        max_length_m=req.max_length_m,
        max_iter=req.max_iter,
        seed=req.seed,
    )
    updated_design = req.design.model_copy(deep=True)
    updated_design.drivers[req.driver_index].enclosure = best_enc
    sim = analyze_system(updated_design)
    return {
        "design": updated_design.model_dump(),
        "optimization": summary,
        "simulation": sim,
    }


@app.post("/api/optimize/crossover")
def api_optimize_crossover(req: CrossoverOptimizationRequest) -> dict[str, Any]:
    updated_design, summary = optimize_crossover_and_bsc(
        req.design,
        target_crossover_hz=req.target_crossover_hz,
        optimize_bsc=req.optimize_bsc,
        snap_series=req.snap_series,
        max_iter=req.max_iter,
    )
    sim = analyze_system(updated_design)
    sim["bom"] = extract_bom_items(sim)
    return {
        "design": updated_design.model_dump(),
        "optimization": summary,
        "simulation": sim,
    }


@app.post("/api/import/frd")
async def import_frd(file: UploadFile = File(...)) -> dict[str, Any]:
    raw_bytes = await file.read(_MAX_CURVE_UPLOAD_BYTES + 1)
    if len(raw_bytes) > _MAX_CURVE_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="FRD file exceeds 5 MB maximum upload size.")
    raw = raw_bytes.decode("utf-8", errors="replace")
    try:
        curve = parse_frd_zma_text(raw, source_name=file.filename or "upload.frd", is_zma=False)
        return curve.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/import/zma")
async def import_zma(file: UploadFile = File(...)) -> dict[str, Any]:
    raw_bytes = await file.read(_MAX_CURVE_UPLOAD_BYTES + 1)
    if len(raw_bytes) > _MAX_CURVE_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="ZMA file exceeds 5 MB maximum upload size.")
    raw = raw_bytes.decode("utf-8", errors="replace")
    try:
        curve = parse_frd_zma_text(raw, source_name=file.filename or "upload.zma", is_zma=True)
        return curve.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/export/dsp")
def api_export_dsp(design: SystemDesign, fmt: str = Query("camilladsp")) -> PlainTextResponse:
    text = export_dsp_filters(design, fmt)
    ext = "yaml" if fmt.lower() == "camilladsp" else "txt"
    return PlainTextResponse(
        content=text,
        headers={"Content-Disposition": f'attachment; filename="crossover_{fmt.lower()}.{ext}"'},
    )


@app.post("/api/export/dxf")
def api_export_dxf(design: SystemDesign) -> Response:
    dxf_bytes = generate_baffle_dxf(design)
    return Response(
        content=dxf_bytes,
        media_type="application/dxf",
        headers={"Content-Disposition": 'attachment; filename="enclosure_baffle.dxf"'},
    )


@app.post("/api/export/cutlist/csv")
def api_export_cutlist_csv(design: SystemDesign) -> PlainTextResponse:
    return PlainTextResponse(
        content=cutlist_to_csv(design),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="cutlist.csv"'},
    )


@app.post("/api/export/cutlist/pdf")
def api_export_cutlist_pdf(design: SystemDesign) -> Response:
    pdf_bytes = generate_cutlist_pdf(design)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="enclosure_blueprint.pdf"'},
    )


@app.post("/api/export/bom/csv")
def api_export_bom_csv(design: SystemDesign) -> PlainTextResponse:
    sim = analyze_system(design)
    return PlainTextResponse(
        content=bom_to_csv(sim),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="crossover_bom.csv"'},
    )


@app.post("/api/export/stl")
def api_export_stl(design: SystemDesign, include_shell: bool = Query(True)) -> Response:
    stl_bytes = export_model_stl(design, include_shell=include_shell)
    return Response(
        content=stl_bytes,
        media_type="model/stl",
        headers={"Content-Disposition": 'attachment; filename="speaker_organic_3d.stl"'},
    )


class CadEvaluateRequest(BaseModel):
    design: SystemDesign
    cad: CadDocument


class HornFitRequest(BaseModel):
    design: SystemDesign
    cad: CadDocument
    target_length_m: float = 1.35
    flare_type: HornFlareType = "exponential"
    throat_ratio: float = 0.65
    mouth_ratio: float = 2.8
    mouth_location: str = "front_bottom"
    driver_preset_id: str | None = None
    auto_expand_box: bool = False


@app.get("/api/cad/printers")
def api_cad_printers() -> list[dict[str, Any]]:
    return list_printers()


@app.post("/api/cad/import-outer-shell")
async def api_cad_import_outer_shell(
    file: UploadFile = File(...),
    unit_scale: float = Query(1.0, ge=0.001, le=2000.0),
    z_up_to_y_up: bool = Query(True),
) -> dict[str, Any]:
    raw = await file.read(_MAX_CAD_UPLOAD_BYTES + 1)
    if len(raw) > _MAX_CAD_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="3D outer shell file exceeds 25 MB maximum upload size.")
    try:
        return import_outer_shell_bytes(
            file.filename or "freecad_box.stl",
            raw,
            unit_scale=unit_scale,
            z_up_to_y_up=z_up_to_y_up,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cad/import-sample-shell")
def api_cad_import_sample_shell(kind: str = Query("sculpted_horn_box")) -> dict[str, Any]:
    try:
        return create_sample_freecad_shell(kind=kind)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cad/fit-horn")
def api_cad_fit_horn(req: HornFitRequest) -> dict[str, Any]:
    try:
        next_cad, next_design, fit_report = fit_horn_channel_to_box(
            req.cad,
            req.design,
            target_length_m=req.target_length_m,
            flare_type=req.flare_type,
            throat_ratio=req.throat_ratio,
            mouth_ratio=req.mouth_ratio,
            mouth_location=req.mouth_location,
            driver_preset_id=req.driver_preset_id,
            auto_expand_box=req.auto_expand_box,
        )
        eval_resp = api_cad_evaluate(CadEvaluateRequest(design=next_design, cad=next_cad))
        return {
            "cad": next_cad.model_dump(),
            "design": next_design.model_dump(),
            "horn_fit": fit_report,
            "message": fit_report["message"],
            **eval_resp,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cad/default")
def api_cad_default(design: SystemDesign) -> dict[str, Any]:
    return default_cad_document(design).model_dump()


@app.post("/api/cad/evaluate")
def api_cad_evaluate(req: CadEvaluateRequest) -> dict[str, Any]:
    try:
        solids = evaluate_cad_solids(req.cad, req.design)
        cad_payload = serialize_cad_evaluation(solids)
        dfm_payload = evaluate_dfm_report(req.cad, req.design, solids)

        # Bi-directional CAD -> Acoustics sync: when 3D Sculpt or Box-Conformal Tunnel is active,
        # feed the TRUE deformed baffle dimensions, cavity volume, and conformed tunnel length/areas into SPL!
        eval_design = req.design.model_copy(deep=True)
        ac_sync = solids.acoustic_sync
        if ac_sync.get("conform_active"):
            eval_design.baffle.width_mm = float(ac_sync["baffle_width_mm"])
            eval_design.baffle.height_mm = float(ac_sync["baffle_height_mm"])
            eval_design.baffle.depth_mm = float(ac_sync["baffle_depth_mm"])
            if eval_design.drivers:
                enc0 = eval_design.drivers[0].enclosure
                if enc0.topology in ("transmission_line", "tapered_tl", "mltl"):
                    enc0.tl_length_m = float(ac_sync["adapted_tunnel_length_m"])
                    enc0.tl_throat_area_cm2 = float(ac_sync["adapted_throat_cm2"])
                    enc0.tl_mouth_area_cm2 = float(ac_sync["adapted_mouth_cm2"])
                elif enc0.topology in ("sealed", "vented", "passive_radiator"):
                    enc0.vb_l = float(ac_sync["internal_cavity_l"])

        sim = analyze_system(eval_design)
        sim["bom"] = extract_bom_items(sim)
        sim["cutlist"] = generate_cutlist_rows(eval_design)
        sim["model3d"] = {
            "tunnel_mesh": cad_payload["tunnel_mesh"],
            "shell_mesh": cad_payload["shell_mesh"],
            "bounding_box_mm": cad_payload["bounding_box_mm"],
            "pressure_field": cad_payload["pressure_field"],
            "structure": cad_payload["structure"],
        }
        diag = diagnose_resonances_and_problems(eval_design, sim, sim["model3d"])
        # Couple real 3D sound-way self-intersections, kinks, thin septums & magnet collisions directly into Acoustic Diagnostics!
        sw = solids.soundway_check
        diag_issues = list(diag.get("issues", []))
        penalty = 0
        if sw.get("self_intersection_count", 0) > 0:
            diag_issues.insert(
                0,
                {
                    "severity": "critical",
                    "category": "3D Sound-Way Self-Intersection",
                    "frequency_hz": sw.get("corrupted_qw_hz"),
                    "title": f"Sound Tunnel Self-Intersects by {sw['max_penetration_mm']} mm ({sw['self_intersection_count']} overlapping stations)",
                    "detail": (
                        f"Adjacent loops of the sound tunnel physically pass through each other! "
                        f"This creates an acoustic short-circuit bypassing part of the duct, shifting quarter-wave tuning from "
                        f"{sw['nominal_qw_hz']} Hz to ~{sw['corrupted_qw_hz']} Hz and making the shell unmanufacturable."
                    ),
                    "recommendation": "Click 'Unfold (Keep Acoustics)' to unwind the tunnel into a 3D conch helix with area-preserving elliptical ducts (0 intersections, same L & F3).",
                },
            )
            penalty += 26
        if sw.get("bend_kink_count", 0) > 0:
            diag_issues.insert(
                0,
                {
                    "severity": "critical",
                    "category": "3D Tunnel Bend Kink",
                    "frequency_hz": None,
                    "title": f"Sharp Tunnel Bend Foldover (Min R/r = {sw['min_bend_ratio']} < 1.08)",
                    "detail": f"{sw['bend_kink_count']} axial stations bend tighter than the tube radius, causing inner-wall mesh foldover and turbulent air chuffing.",
                    "recommendation": "Run 'Unfold (Keep Acoustics)' to relax bend curvature to R/r >= 1.35 while preserving total path length.",
                },
            )
            penalty += 14
        if sw.get("magnet_collision_count", 0) > 0:
            diag_issues.insert(
                0,
                {
                    "severity": "critical",
                    "category": "3D Driver Magnet Collision",
                    "frequency_hz": None,
                    "title": f"Sound Tunnel Collides with Driver Magnet ({sw['magnet_collision_count']} pts)",
                    "detail": "An internal pass of the sound tunnel intersects the rear motor/magnet keep-out cylinder behind the front baffle.",
                    "recommendation": "Click 'Reshape to Box' or 'Unfold (Keep Acoustics)' to route lower tunnel passes cleanly behind the driver magnet.",
                },
            )
            penalty += 15
        if sw.get("thin_septum_count", 0) > 0 and sw.get("self_intersection_count", 0) == 0:
            diag_issues.append(
                {
                    "severity": "warning",
                    "category": "Thin Dividing Septum Wall",
                    "frequency_hz": None,
                    "title": f"Paper-Thin Septum Between Tunnel Coils ({sw['min_septum_clearance_mm']} mm)",
                    "detail": "Dividing wall between adjacent duct turns is too thin for CNC milling or rigid 3D printing and will resonate/buzz.",
                    "recommendation": "Click 'Unfold (Keep Acoustics)' to widen dividing wall clearance to >= 8 mm.",
                },
            )
            penalty += 8
        if sw.get("shell_breach_count", 0) > 0:
            diag_issues.append(
                {
                    "severity": "warning",
                    "category": "Outer Shell Wall Breach",
                    "frequency_hz": None,
                    "title": f"Tunnel Breaches Outer Enclosure Wall ({sw['shell_breach_count']} stations)",
                    "detail": "One or more tunnel stations extend past the inner wall boundary of the outer box.",
                    "recommendation": "Click 'Reshape to Box' or 'Unfold (Keep Acoustics)' to fit cleanly with full wall thickness.",
                },
            )
            penalty += 10

        diag["issues"] = diag_issues
        diag["health_score"] = max(0, int(diag.get("health_score", 100)) - penalty)
        diag["critical_count"] = sum(1 for x in diag_issues if x.get("severity") == "critical")
        diag["warning_count"] = sum(1 for x in diag_issues if x.get("severity") == "warning")
        diag["soundway_check"] = sw
        sim["diagnostics"] = diag
        return {
            "cad_eval": cad_payload,
            "dfm": dfm_payload,
            "simulation": sim,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cad/unfold-preserve")
def api_cad_unfold_preserve(req: CadEvaluateRequest) -> dict[str, Any]:
    try:
        min_sep = 8.0 if req.cad.manufacturing.process in ("cnc_slices", "flatpack_wood") else 6.0
        next_cad, next_design, unfold_summary = unfold_tunnel_preserving_acoustics(
            req.cad, req.design, min_septum_mm=min_sep
        )
        eval_resp = api_cad_evaluate(CadEvaluateRequest(design=next_design, cad=next_cad))
        return {
            "cad": next_cad.model_dump(),
            "design": next_design.model_dump(),
            "unfold": unfold_summary,
            "message": unfold_summary["message"],
            **eval_resp,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cad/conform-tunnel")
def api_cad_conform_tunnel(req: CadEvaluateRequest) -> dict[str, Any]:
    try:
        next_cad, next_design, message = auto_fit_tunnel_to_outer_box(req.cad, req.design)
        eval_resp = api_cad_evaluate(CadEvaluateRequest(design=next_design, cad=next_cad))
        return {
            "cad": next_cad.model_dump(),
            "design": next_design.model_dump(),
            "message": message,
            **eval_resp,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cad/auto-adapt")
def api_cad_auto_adapt(req: CadEvaluateRequest) -> dict[str, Any]:
    try:
        next_cad, next_design, notes = auto_adapt_for_manufacturing(req.cad, req.design)
        eval_resp = api_cad_evaluate(CadEvaluateRequest(design=next_design, cad=next_cad))
        return {
            "cad": next_cad.model_dump(),
            "design": next_design.model_dump(),
            "notes": notes,
            **eval_resp,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cad/export/stl")
def api_cad_export_stl(req: CadEvaluateRequest, segmented: bool = Query(False)) -> Response:
    stl_bytes = export_cad_stl(req.cad, req.design, segmented=segmented)
    fname = "speaker_segmented_bed.stl" if segmented else "speaker_cad_solid.stl"
    return Response(
        content=stl_bytes,
        media_type="model/stl",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.post("/api/cad/export/cnc-dxf")
def api_cad_export_cnc_dxf(req: CadEvaluateRequest) -> Response:
    dxf_bytes = export_cnc_nested_dxf(req.cad, req.design)
    return Response(
        content=dxf_bytes,
        media_type="application/dxf",
        headers={"Content-Disposition": 'attachment; filename="cnc_nested_slices.dxf"'},
    )


@app.post("/api/export/obj")
def api_export_obj(design: SystemDesign) -> PlainTextResponse:
    obj_text = export_model_obj(design)
    return PlainTextResponse(
        content=obj_text,
        media_type="text/plain",
        headers={"Content-Disposition": 'attachment; filename="speaker_organic_3d.obj"'},
    )


def _resolve_frontend_dist() -> Path | None:
    """Locate built frontend/dist in source tree, PyInstaller frozen bundle, or installed package."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "frontend" / "dist")
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend(
            [
                exe_dir / "frontend" / "dist",
                exe_dir / "_internal" / "frontend" / "dist",
                exe_dir.parent / "Resources" / "frontend" / "dist",
            ]
        )
    candidates.append(Path(__file__).resolve().parents[2] / "frontend" / "dist")
    candidates.append(Path.cwd() / "frontend" / "dist")
    for cand in candidates:
        if cand.is_dir() and (cand / "index.html").is_file():
            return cand
    return None


# Mount built frontend if present (resolved across source & PyInstaller/native packages)
_FRONTEND_DIST = _resolve_frontend_dist()
if _FRONTEND_DIST is not None:
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIST), html=True), name="frontend")

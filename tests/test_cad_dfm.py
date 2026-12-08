"""Tests for the Onshape-style Parametric CAD Kernel, Rollback Tree, DFM Adaptation, and CAM Exports."""

from __future__ import annotations

from pathlib import Path

import ezdxf
from fastapi.testclient import TestClient

from speaker_sim.api import app
from speaker_sim.cad import (
    auto_adapt_for_manufacturing,
    default_cad_document,
    evaluate_cad_solids,
    evaluate_dfm_report,
    export_cad_stl,
    export_cnc_nested_dxf,
)
from speaker_sim.storage import builtin_project_templates, default_two_way_design


def test_manifold_cad_evaluation_and_rollback():
    design_dict = builtin_project_templates()[0]["design"]
    client = TestClient(app)
    cad_dict = client.post("/api/cad/default", json=design_dict).json()

    resp = client.post("/api/cad/evaluate", json={"design": design_dict, "cad": cad_dict})
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["cad_eval"]["exact_metrics"]["watertight"] is True
    assert payload["cad_eval"]["exact_metrics"]["solid_volume_cm3"] > 100.0
    assert len(payload["cad_eval"]["parts"]) == 3
    assert payload["dfm"]["process"] == "fdm_3d"

    # Rollback to before Shell (solid hull should have larger volume than hollowed shell!)
    vol_full = payload["cad_eval"]["exact_metrics"]["solid_volume_cm3"]
    cad_rolled = {**cad_dict, "rollback_index": 5}  # up to Loft 2, before Shell 1
    resp_rb = client.post("/api/cad/evaluate", json={"design": design_dict, "cad": cad_rolled})
    assert resp_rb.status_code == 200
    vol_unhollowed = resp_rb.json()["cad_eval"]["exact_metrics"]["solid_volume_cm3"]
    assert vol_unhollowed > vol_full


def test_cnc_stacked_slices_nesting_dxf_and_auto_adapt(tmp_path: Path):
    client = TestClient(app)
    design_dict = builtin_project_templates()[0]["design"]
    cad_dict = client.post("/api/cad/default", json=design_dict).json()
    cad_dict["manufacturing"]["process"] = "cnc_slices"
    cad_dict["manufacturing"]["sheet_thickness_mm"] = 18.0

    # Run Auto-Adapt for CNC Stacked Slices
    adapt_resp = client.post("/api/cad/auto-adapt", json={"design": design_dict, "cad": cad_dict})
    assert adapt_resp.status_code == 200
    adapted = adapt_resp.json()
    assert adapted["dfm"]["overall_status"] == "PASS"
    assert adapted["dfm"]["cnc_slices"]["slice_count"] >= 5
    assert adapted["dfm"]["cnc_slices"]["nesting"]["sheets_required"] >= 1

    # Export Nested CNC DXF and verify readability via ezdxf
    dxf_resp = client.post(
        "/api/cad/export/cnc-dxf",
        json={"design": adapted["design"], "cad": adapted["cad"]},
    )
    assert dxf_resp.status_code == 200
    dxf_path = tmp_path / "cnc_slices.dxf"
    dxf_path.write_bytes(dxf_resp.content)
    doc = ezdxf.readfile(str(dxf_path))
    assert len(list(doc.modelspace())) >= 10

    # Export Bed-Split Segmented STL for 3D Printing
    adapted["cad"]["manufacturing"]["process"] = "fdm_3d"
    stl_resp = client.post(
        "/api/cad/export/stl?segmented=true",
        json={"design": adapted["design"], "cad": adapted["cad"]},
    )
    assert stl_resp.status_code == 200
    assert len(stl_resp.content) > 5000


def test_all_eight_outer_box_shapes_watertight():
    client = TestClient(app)
    design_dict = builtin_project_templates()[0]["design"]
    cad_dict = client.post("/api/cad/default", json=design_dict).json()

    shapes = [
        "organic_loft",
        "nautilus_conformal",
        "teardrop_lute",
        "chamfered_monitor",
        "faceted_polyhedron",
        "curved_arch",
        "slanted_time_aligned",
        "rectangular",
    ]
    for sh in shapes:
        for feat in cad_dict["features"]:
            if feat["kind"] == "loft_shell":
                feat["params"]["shell_style"] = sh
        r = client.post("/api/cad/evaluate", json={"design": design_dict, "cad": cad_dict})
        assert r.status_code == 200, f"Shape {sh} failed: {r.text}"
        em = r.json()["cad_eval"]["exact_metrics"]
        assert em["watertight"] is True, f"Shape {sh} not watertight"
        assert em["solid_volume_cm3"] > 50.0


def test_sculpt_ffd_modifiers_and_conform_tunnel_to_box():
    client = TestClient(app)
    design_dict = builtin_project_templates()[0]["design"]
    cad_dict = client.post("/api/cad/default", json=design_dict).json()

    # 1. Baseline evaluation exposes all 8 interactive 3D drag handles
    base = client.post("/api/cad/evaluate", json={"design": design_dict, "cad": cad_dict}).json()
    assert len(base["cad_eval"]["handles_3d"]) == 8

    # 2. Switch to Lute / Boat-Tail outer box and one-click Fit Tunnel to Outer Box
    for f in cad_dict["features"]:
        if f["kind"] == "loft_shell":
            f["params"]["shell_style"] = "teardrop_lute"

    fit_resp = client.post("/api/cad/conform-tunnel", json={"design": design_dict, "cad": cad_dict})
    assert fit_resp.status_code == 200
    fit_data = fit_resp.json()
    fit_cad = fit_data["cad"]
    fit_design = fit_data["design"]
    assert fit_data["cad_eval"]["exact_metrics"]["watertight"] is True
    assert fit_data["cad_eval"]["exact_metrics"]["conform_tunnel_to_box"] is True
    assert fit_data["cad_eval"]["acoustic_sync"]["conform_active"] is True

    lute_h = fit_data["cad_eval"]["bounding_box_mm"]["height_mm"]
    lute_d = fit_data["cad_eval"]["bounding_box_mm"]["depth_mm"]
    lute_w = fit_data["cad_eval"]["bounding_box_mm"]["width_mm"]
    lute_tlen = fit_data["cad_eval"]["exact_metrics"]["adapted_tunnel_length_m"]

    # 3. Apply 3D Direct-Drag FFD Modifiers (stretch top, pull rear tail, bulge belly & widen)
    fit_cad["sculpt"]["top_stretch_mm"] = 55.0
    fit_cad["sculpt"]["rear_pull_mm"] = 65.0
    fit_cad["sculpt"]["belly_bulge_mm"] = 24.0
    fit_cad["sculpt"]["width_stretch_mm"] = 20.0

    drag_resp = client.post("/api/cad/evaluate", json={"design": fit_design, "cad": fit_cad})
    assert drag_resp.status_code == 200
    drag_data = drag_resp.json()
    em = drag_data["cad_eval"]["exact_metrics"]
    assert em["watertight"] is True
    assert em["conform_tunnel_to_box"] is True
    assert drag_data["cad_eval"]["bounding_box_mm"]["height_mm"] > lute_h + 45.0
    assert drag_data["cad_eval"]["bounding_box_mm"]["depth_mm"] > lute_d + 50.0
    assert drag_data["cad_eval"]["bounding_box_mm"]["width_mm"] > lute_w + 35.0
    # Tunnel must physically lengthen & recalculate acoustics to match the stretched outer box!
    assert em["adapted_tunnel_length_m"] > lute_tlen + 0.03
    assert drag_data["cad_eval"]["acoustic_sync"]["conform_active"] is True
    assert drag_data["simulation"]["summary"]["f3_hz"] is not None


def test_all_six_real_life_manufacturing_approaches_zero_problems_and_splits():
    client = TestClient(app)
    design_dict = builtin_project_templates()[0]["design"]
    processes = [
        "fdm_3d",
        "split_clamshell",
        "cnc_slices",
        "flatpack_wood",
        "mineral_cast",
        "cnc_5axis",
    ]
    for proc in processes:
        cad_dict = client.post("/api/cad/default", json=design_dict).json()
        cad_dict["manufacturing"]["process"] = proc
        resp = client.post("/api/cad/auto-adapt", json={"design": design_dict, "cad": cad_dict})
        assert resp.status_code == 200, f"Auto-adapt failed for {proc}: {resp.text}"
        data = resp.json()
        dfm = data["dfm"]
        assert dfm["overall_status"] == "PASS", f"{proc} still had warnings: {dfm['checks']}"
        assert dfm["build_plan"]["damping_wool_g"] > 0
        assert len(dfm["build_plan"]["workshop_steps"]) >= 4
        assert len(dfm["build_plan"]["hardware_bom"]) >= 3
        if proc in ("split_clamshell", "mineral_cast", "cnc_5axis"):
            assert dfm["assembly_parts_3d"]["part_count"] == 2
            assert len(dfm["assembly_parts_3d"]["pins"]) == 4
            stl = client.post(
                "/api/cad/export/stl?segmented=true",
                json={"design": data["design"], "cad": data["cad"]},
            )
            assert stl.status_code == 200 and len(stl.content) > 2000
        elif proc == "fdm_3d":
            assert dfm["assembly_parts_3d"]["part_count"] >= 2
            assert dfm["assembly_parts_3d"]["bed_mm"] is not None
            stl = client.post(
                "/api/cad/export/stl?segmented=true",
                json={"design": data["design"], "cad": data["cad"]},
            )
            assert stl.status_code == 200 and len(stl.content) > 2000


def test_real_speaker_examples_and_soundway_intersection_unfold_preserve():
    client = TestClient(app)
    tmpls = builtin_project_templates()
    assert len(tmpls) == 22
    bands = {t["frequency_band"] for t in tmpls}
    assert bands == {"sub_bass", "bass_midbass", "midrange", "high_tweeter", "full_range", "organic_sculptural"}
    approaches = {t["approach"] for t in tmpls}
    assert len(approaches) >= 7  # Sealed, Vented, PR, Bandpass, Planar Folded TL, Horn/Waveguide, Organic Tunnel

    # 1. Verify B&W Nautilus Spiral detects real 3D self-intersections + acoustic short-circuit!
    naut = tmpls[0]["design"]
    cad0 = client.post("/api/cad/default", json=naut).json()
    ev0 = client.post("/api/cad/evaluate", json={"design": naut, "cad": cad0}).json()
    sw0 = ev0["cad_eval"]["soundway_check"]
    assert sw0["status"] == "FAIL"
    assert sw0["self_intersection_count"] > 20
    assert sw0["max_penetration_mm"] > 30.0
    assert sw0["acoustic_short_circuit"] is True
    assert len(sw0["collision_markers_3d"]) >= 1
    assert any(c["id"] == "soundway_integrity" and c["status"] == "WARN" for c in ev0["dfm"]["checks"])
    assert any("Self-Intersection" in i["category"] for i in ev0["simulation"]["diagnostics"]["issues"])

    # 2. Run 1-click Unfold & Preserve Acoustics -> 0 intersections, 0 kinks, 0 magnet hits, SAME L & V!
    unf = client.post("/api/cad/unfold-preserve", json={"design": naut, "cad": cad0})
    assert unf.status_code == 200
    uj = unf.json()
    sw1 = uj["cad_eval"]["soundway_check"]
    assert sw1["status"] == "PASS"
    assert sw1["self_intersection_count"] == 0
    assert sw1["bend_kink_count"] == 0
    assert sw1["magnet_collision_count"] == 0
    assert uj["cad_eval"]["exact_metrics"]["watertight"] is True
    assert uj["unfold"]["after"]["length_delta_pct"] < 2.0
    assert uj["unfold"]["after"]["volume_delta_pct"] < 2.0

    # 3. Verify all 10 real-world commercial/DIY design examples evaluate cleanly & watertight
    for t in tmpls[1:]:
        d = t["design"]
        c_doc = client.post("/api/cad/default", json=d).json()
        r = client.post("/api/cad/evaluate", json={"design": d, "cad": c_doc})
        assert r.status_code == 200, f"Template {t['id']} failed: {r.text}"
        assert r.json()["cad_eval"]["exact_metrics"]["watertight"] is True


def test_freecad_import_and_defined_length_horn_channel_fitter() -> None:
    """Verify FreeCAD (.FCStd / .STL) outer box import + defined-length horn channel fitting & auto-expand."""
    import io
    import zipfile

    client = TestClient(app)

    # 1. Test 1-click Sample FreeCAD Outer Box load via API
    r_samp = client.post("/api/cad/import-sample-shell?kind=sculpted_horn_box")
    assert r_samp.status_code == 200, r_samp.text
    meta = r_samp.json()
    assert meta["watertight"] is True
    assert meta["width_mm"] > 200.0 and meta["height_mm"] > 400.0

    # 2. Test genuine .FCStd ZIP containing OpenCASCADE .brp BRep vertices (pure Python, no FreeCAD binary required!)
    brp_mock = "\n".join(
        [
            "DBRep_DrawableShape",
            "Vertices 8",
            "Ve", "1e-07", "0 0 0",
            "Ve", "1e-07", "240 0 0",
            "Ve", "1e-07", "240 310 0",
            "Ve", "1e-07", "0 310 0",
            "Ve", "1e-07", "15 10 460",
            "Ve", "1e-07", "225 10 460",
            "Ve", "1e-07", "210 290 460",
            "Ve", "1e-07", "30 290 460",
        ]
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("PartShape.brp", brp_mock)
        zf.writestr("Document.xml", "<Document></Document>")
    r_fc = client.post(
        "/api/cad/import-outer-shell",
        files={"file": ("my_freecad_horn.FCStd", buf.getvalue(), "application/octet-stream")},
    )
    assert r_fc.status_code == 200, r_fc.text
    fc_meta = r_fc.json()
    assert fc_meta["watertight"] is True
    assert fc_meta["height_mm"] >= 450.0  # FreeCAD Z-up (460 mm) auto-aligned to CAD Y-up!

    # 3. Fit a defined-length 1.45m Exponential Horn Channel + real manufacturer 5" driver inside the imported FreeCAD box!
    design = default_two_way_design().model_dump()
    design["baffle"]["width_mm"] = meta["width_mm"]
    design["baffle"]["height_mm"] = meta["height_mm"]
    design["baffle"]["depth_mm"] = meta["depth_mm"]
    cad = client.post("/api/cad/default", json=design).json()
    cad["custom_outer_shell_id"] = meta["shell_id"]
    cad["custom_outer_shell_name"] = meta["name"]

    for flare in ("exponential", "hyperbolic", "tractrix", "conical", "reverse_horn"):
        r_fit = client.post(
            "/api/cad/fit-horn",
            json={
                "design": design,
                "cad": cad,
                "target_length_m": 1.35,
                "flare_type": flare,
                "throat_ratio": 0.65,
                "mouth_ratio": 2.6 if flare != "reverse_horn" else 0.45,
                "mouth_location": "front_bottom",
                "driver_preset_id": "sb17nbac35-8",
                "auto_expand_box": False,
            },
        )
        assert r_fit.status_code == 200, f"Flare {flare} failed: {r_fit.text}"
        fj = r_fit.json()
        hf = fj["horn_fit"]
        assert hf["achieved_length_m"] >= 1.15
        assert hf["horn_cutoff_hz"] > 10.0
        assert hf["self_intersections"] == 0
        assert hf["bend_kinks"] == 0
        assert fj["cad_eval"]["exact_metrics"]["watertight"] is True
        assert fj["cad_eval"]["exact_metrics"]["custom_outer_shell_active"] is True
        assert fj["cad_eval"]["exact_metrics"]["internal_architecture"] == "folded_horn"

    # 4. Verify auto_expand_box grows a tiny box cleanly to fit a long 2.15m horn + 6.5" driver!
    tiny_design = default_two_way_design().model_dump()
    tiny_design["baffle"]["width_mm"] = 165.0
    tiny_design["baffle"]["height_mm"] = 240.0
    tiny_design["baffle"]["depth_mm"] = 180.0
    tiny_cad = client.post("/api/cad/default", json=tiny_design).json()
    r_exp = client.post(
        "/api/cad/fit-horn",
        json={
            "design": tiny_design,
            "cad": tiny_cad,
            "target_length_m": 2.15,
            "flare_type": "exponential",
            "throat_ratio": 0.65,
            "mouth_ratio": 2.8,
            "mouth_location": "front_bottom",
            "driver_preset_id": "sb17nbac35-8",
            "auto_expand_box": True,
        },
    )
    assert r_exp.status_code == 200, r_exp.text
    ej = r_exp.json()
    assert ej["horn_fit"]["fits_target_length"] is True
    assert ej["horn_fit"]["driver_fits_baffle"] is True
    assert ej["horn_fit"]["achieved_length_m"] >= 2.00
    assert ej["horn_fit"]["self_intersections"] == 0
    assert ej["design"]["baffle"]["height_mm"] > 240.0


def test_3d_printer_library_prusa_photon_phrozen_asymmetric_adaptation() -> None:
    """Verify Prusa i3-Pro (1.75mm), Anycubic Photon Mono 4K, Phrozen Sonic Mighty 16K + 14 other printers & asymmetric bed splits."""
    client = TestClient(app)

    r_pr = client.get("/api/cad/printers")
    assert r_pr.status_code == 200
    printers = {p["id"]: p for p in r_pr.json()}
    assert len(printers) >= 16

    # Verify the user's exact 3 printers and exact build-space dimensions!
    assert printers["prusa_i3_pro"]["bed_x_mm"] == 200.0
    assert printers["prusa_i3_pro"]["bed_y_mm"] == 200.0
    assert printers["prusa_i3_pro"]["bed_z_mm"] == 180.0
    assert printers["prusa_i3_pro"]["technology"] == "fdm"

    assert printers["anycubic_photon_4k"]["bed_x_mm"] == 132.0
    assert printers["anycubic_photon_4k"]["bed_y_mm"] == 80.0
    assert printers["anycubic_photon_4k"]["bed_z_mm"] == 165.0
    assert printers["anycubic_photon_4k"]["technology"] == "sla_msla"

    assert printers["phrozen_mighty_16k"]["bed_x_mm"] == 218.0
    assert printers["phrozen_mighty_16k"]["bed_y_mm"] == 123.0
    assert printers["phrozen_mighty_16k"]["bed_z_mm"] == 235.0
    assert printers["phrozen_mighty_16k"]["technology"] == "sla_msla"

    # Test auto-adaptation & exact asymmetric bed splitting on ALL 3 printers!
    base_design = default_two_way_design().model_dump()
    for pid in ("prusa_i3_pro", "anycubic_photon_4k", "phrozen_mighty_16k"):
        p = printers[pid]
        cad = client.post("/api/cad/default", json=base_design).json()
        cad["manufacturing"]["process"] = "fdm_3d"
        cad["manufacturing"]["printer_id"] = pid
        cad["manufacturing"]["printer_technology"] = p["technology"]
        cad["manufacturing"]["printer_bed_x_mm"] = p["bed_x_mm"]
        cad["manufacturing"]["printer_bed_y_mm"] = p["bed_y_mm"]
        cad["manufacturing"]["printer_bed_z_mm"] = p["bed_z_mm"]
        cad["manufacturing"]["auto_adapt_bed"] = True

        r_adapt = client.post("/api/cad/auto-adapt", json={"design": base_design, "cad": cad})
        assert r_adapt.status_code == 200, f"Printer {pid} adapt failed: {r_adapt.text}"
        aj = r_adapt.json()
        dfm = aj["dfm"]
        assert dfm["overall_status"] == "PASS", f"Printer {pid} checks failed: {dfm['checks']}"
        assert dfm["assembly_parts_3d"] is not None
        assert dfm["assembly_parts_3d"]["part_count"] >= 2
        assert p["name"] in dfm["build_plan"]["process_name"]

        # Verify segmented STL export succeeds cleanly for this exact printer!
        r_stl = client.post(
            "/api/cad/export/stl?segmented=true",
            json={"design": aj["design"], "cad": aj["cad"]},
        )
        assert r_stl.status_code == 200
        assert len(r_stl.content) > 5000

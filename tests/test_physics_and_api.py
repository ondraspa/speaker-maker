"""Comprehensive physics, parser, crossover, export, and API verification tests."""

from __future__ import annotations

import io
from pathlib import Path

import ezdxf
import numpy as np
import pytest
from fastapi.testclient import TestClient

from speaker_sim.analysis import analyze_system
from speaker_sim.api import app
from speaker_sim.constants import make_frequency_grid, snap_to_e_series
from speaker_sim.crossover import (
    compute_epdr,
    export_dsp_filters,
    optimize_crossover_and_bsc,
    solve_dsp_crossover,
    solve_passive_crossover,
)
from speaker_sim.diffraction import solve_baffle_diffraction
from speaker_sim.enclosure import (
    optimize_inverse_tl,
    sealed_vb_for_qtc,
    solve_enclosure,
)
from speaker_sim.exports import (
    bom_to_csv,
    cutlist_to_csv,
    generate_analysis_plots,
    generate_baffle_dxf,
    generate_cutlist_pdf,
)
from speaker_sim.io_parsers import hybrid_stitch_response, parse_frd_zma_text
from speaker_sim.models import BaffleConfig, CrossoverConfig, DriverTS, EnclosureConfig
from speaker_sim.storage import default_two_way_design


def test_frd_zma_parser_mixed_crlf_and_hilbert_phase():
    raw_frd = "* Header comment\r\nFreq Mag\r\n20, 75.0\r\n100\t88.0\r\n1000; 88.5\r\n10000 86.0\r\n"
    curve = parse_frd_zma_text(raw_frd, source_name="test.frd", is_zma=False)
    assert len(curve.frequencies_hz) == 4
    assert curve.phase_synthesized is True
    assert curve.frequencies_hz[0] == 20.0
    assert curve.magnitude[-1] == 86.0

    # Test hybrid stitching applies level alignment & Z-offset
    freqs = make_frequency_grid(ppo=24)
    sim = np.ones_like(freqs, dtype=complex) * 1e4
    stitched, offset = hybrid_stitch_response(freqs, sim, curve, 200.0, 400.0, z_offset_mm=15.0)
    assert np.all(np.isfinite(stitched))
    assert isinstance(offset, float)


def test_sealed_butterworth_qtc_0707():
    freqs = make_frequency_grid(ppo=48)
    ts = DriverTS(fs_hz=40.0, qts=0.38, qes=0.42, qms=4.0, vas_l=24.0, sd_cm2=135.0, re_ohm=6.0, le_mh=0.0)
    vb = sealed_vb_for_qtc(ts, 0.7071, fill_factor=1.0)
    enc = EnclosureConfig(topology="sealed", vb_l=vb, fill_factor=1.0, ql=50.0, qa=100.0)
    res = solve_enclosure(freqs, ts, enc)
    assert abs(res.metrics["qtc"] - 0.707) < 0.01

    fc = res.metrics["fc_hz"]
    spl = res.spl_db
    ref = float(spl[np.argmin(np.abs(freqs - 500.0))])
    spl_at_fc = float(np.interp(fc, freqs, spl))
    # Butterworth Qtc=0.707 must be ~ -3.0 dB at Fc
    assert abs((spl_at_fc - ref) - (-3.01)) < 0.35


def test_vented_passive_radiator_and_bandpass():
    freqs = make_frequency_grid(ppo=24)
    ts = DriverTS()

    # Vented: impedance saddle near Fb
    enc_v = EnclosureConfig(topology="vented", vb_l=18.0, fb_hz=42.0, port_diameter_mm=52.0)
    res_v = solve_enclosure(freqs, ts, enc_v)
    z_mag = np.abs(res_v.impedance_ohm)
    saddle_idx = int(np.argmin(z_mag[(freqs >= 30.0) & (freqs <= 55.0)]))
    f_sub = freqs[(freqs >= 30.0) & (freqs <= 55.0)]
    assert abs(f_sub[saddle_idx] - 42.0) < 4.0
    assert float(np.max(res_v.port_velocity_ms)) > 0.5

    # Passive radiator
    enc_pr = EnclosureConfig(topology="passive_radiator", vb_l=18.0, pr_vas_l=30.0, pr_mms_g=50.0)
    res_pr = solve_enclosure(freqs, ts, enc_pr)
    assert res_pr.pr_excursion_mm is not None
    assert res_pr.metrics["pr_parasitic_notch_hz"] < res_pr.metrics["fb_hz"]

    # 4th & 6th order bandpass
    for topo in ("bandpass_4th", "bandpass_6th"):
        enc_bp = EnclosureConfig(topology=topo, vf_l=14.0, vr_l=22.0, fb_front_hz=80.0, fb_rear_hz=35.0)
        res_bp = solve_enclosure(freqs, ts, enc_bp)
        spl = res_bp.spl_db
        # Bandpass must roll off at both 10 Hz and 1000 Hz relative to 60 Hz passband
        assert spl[np.argmin(np.abs(freqs - 60.0))] > spl[0] + 10.0
        assert spl[np.argmin(np.abs(freqs - 60.0))] > spl[np.argmin(np.abs(freqs - 1000.0))] + 10.0


def test_transmission_line_reverse_taper_and_inverse_optimizer():
    freqs = make_frequency_grid(ppo=24)
    ts = DriverTS(fs_hz=38.0, qts=0.39, qes=0.45, qms=2.9, vas_l=27.0, sd_cm2=136.0)

    # Straight vs Reverse-tapered TL
    enc_straight = EnclosureConfig(
        topology="transmission_line", tl_length_m=2.0, tl_throat_area_cm2=200.0, tl_mouth_area_cm2=200.0,
        tl_stuffing_throat_kg_m3=4.0, tl_stuffing_mouth_kg_m3=4.0,
    )
    enc_taper = EnclosureConfig(
        topology="tapered_tl", tl_length_m=2.0, tl_throat_area_cm2=300.0, tl_mouth_area_cm2=100.0,
        tl_driver_offset_ratio=0.2, tl_stuffing_throat_kg_m3=10.0, tl_stuffing_mouth_kg_m3=2.0,
    )
    res_s = solve_enclosure(freqs, ts, enc_straight)
    res_t = solve_enclosure(freqs, ts, enc_taper)
    # Reverse-tapered + offset + graded stuffing should have lower 80-400 Hz ripple than undamped straight pipe
    mid = (freqs >= 80.0) & (freqs <= 400.0)
    ripple_s = float(np.ptp(res_s.spl_db[mid]))
    ripple_t = float(np.ptp(res_t.spl_db[mid]))
    assert ripple_t < ripple_s

    # Inverse DE solver smoke test (fast iterations)
    best_enc, summary = optimize_inverse_tl(
        freqs, ts, enc_taper, target_f3_hz=40.0, max_volume_l=50.0, max_length_m=2.5, max_iter=10
    )
    assert summary["line_volume_l"] <= 55.0
    assert 0.65 <= best_enc.tl_length_m <= 2.5


def test_baffle_diffraction_step_and_roundover():
    freqs = make_frequency_grid(ppo=24)
    baffle_sharp = BaffleConfig(width_mm=220.0, height_mm=380.0, edge_treatment="sharp", edge_radius_mm=0.0)
    baffle_round = BaffleConfig(width_mm=220.0, height_mm=380.0, edge_treatment="roundover", edge_radius_mm=25.0)

    d_sharp = solve_baffle_diffraction(freqs, baffle_sharp, 110.0, 200.0, 165.0)
    d_round = solve_baffle_diffraction(freqs, baffle_round, 110.0, 200.0, 165.0)

    # Low-frequency limit must be ~ -6.02 dB (4pi vs 2pi)
    assert abs(d_sharp.on_axis_db[0] - (-6.02)) < 0.25
    assert abs(d_round.on_axis_db[0] - (-6.02)) < 0.25

    # High-frequency ripple (2 kHz - 15 kHz) must be reduced by 25 mm round-over (kR >= 1)
    hf = (freqs >= 2000.0) & (freqs <= 15000.0)
    assert float(np.ptp(d_round.on_axis_db[hf])) < float(np.ptp(d_sharp.on_axis_db[hf]))


def test_passive_dsp_crossover_epdr_and_exports(tmp_path: Path):
    design = default_two_way_design()
    result = analyze_system(design)
    assert result["summary"]["f3_hz"] is not None
    assert result["summary"]["epdr_min_ohm"] <= result["summary"]["min_impedance_ohm"]

    # EPDR at 45-degree reactive load must be strictly less than |Z|
    z_reactive = np.array([8.0 * np.exp(1j * np.deg2rad(45.0))])
    assert float(compute_epdr(z_reactive)[0]) < 5.0

    # E24 snapping
    assert snap_to_e_series(4.62, "e24") == 4.7

    # DSP export formats
    for fmt in ("minidsp", "sigmadsp", "camilladsp", "eqapo"):
        txt = export_dsp_filters(design, fmt)
        assert len(txt) > 30

    # DXF readability check
    dxf_path = tmp_path / "baffle.dxf"
    generate_baffle_dxf(design, dxf_path)
    doc = ezdxf.readfile(str(dxf_path))
    assert len(list(doc.modelspace())) >= 6

    # Cut-list CSV & PDF + BOM CSV + Headless SVG plots
    assert "Front Baffle" in cutlist_to_csv(design)
    pdf_bytes = generate_cutlist_pdf(design, tmp_path / "blueprint.pdf")
    assert pdf_bytes.startswith(b"%PDF")
    assert "Inductor" in bom_to_csv(result)
    plots = generate_analysis_plots(result, tmp_path / "plots", fmt="svg")
    assert len(plots) == 5

    # Auto-optimizer smoke test
    opt_design, opt_summary = optimize_crossover_and_bsc(design, snap_series="e24", max_iter=20)
    assert opt_summary["optimized"] is True


def test_fastapi_endpoints():
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    design_resp = client.get("/api/default-design")
    assert design_resp.status_code == 200
    design_json = design_resp.json()

    sim_resp = client.post("/api/simulate", json=design_json)
    assert sim_resp.status_code == 200
    data = sim_resp.json()
    assert "system" in data and "summary" in data and "bom" in data

    dxf_resp = client.post("/api/export/dxf", json=design_json)
    assert dxf_resp.status_code == 200
    assert b"SECTION" in dxf_resp.content

    # Materials, 3D model, Resonance Diagnostics, STL/OBJ export, and Reverse-Topology Organic Optimizer
    mats = client.get("/api/materials")
    assert mats.status_code == 200 and len(mats.json()) >= 6

    assert "model3d" in data and "diagnostics" in data
    assert data["model3d"]["structure"]["weight_breakdown_kg"]["total_kg"] > 1.0
    assert len(data["model3d"]["tunnel_mesh"]["vertices_mm"]) > 100
    assert 10 <= data["diagnostics"]["health_score"] <= 100

    stl_resp = client.post("/api/export/stl", json=design_json)
    assert stl_resp.status_code == 200 and len(stl_resp.content) > 5000

    obj_resp = client.post("/api/export/obj", json=design_json)
    assert obj_resp.status_code == 200 and "o sound_tunnel" in obj_resp.text

    org_resp = client.post(
        "/api/optimize/organic",
        json={
            "design": design_json,
            "driver_index": 0,
            "shape_family": "nautilus_spiral",
            "target_f3_hz": 44.0,
            "max_weight_kg": 14.0,
            "max_volume_l": 40.0,
            "max_length_m": 2.2,
            "max_iter": 10,
        },
    )
    assert org_resp.status_code == 200
    org_data = org_resp.json()
    assert len(org_data["optimization"]["optimized_control_radii_mm"]) == 6
    assert org_data["optimization"]["total_weight_kg"] > 0.5


def test_room_placement_sbir_and_real_manufacturer_catalog():
    client = TestClient(app)

    # Real manufacturer driver catalog (>= 20 real models across major brands)
    drivers = client.get("/api/drivers").json()
    assert len(drivers) >= 20
    brands = {d.get("manufacturer") for d in drivers}
    assert {"SB Acoustics", "Scan-Speak", "Purifi", "SEAS", "Dayton Audio", "Peerless", "Morel", "FaitalPRO"}.issubset(brands)

    # Placement presets & speaker types endpoints
    presets = client.get("/api/placement-presets").json()
    assert "corner_loaded" in presets and "in_wall_flush" in presets and "near_wall_desk" in presets
    stypes = client.get("/api/speaker-types").json()
    assert "studio_nearfield" in stypes and "subwoofer" in stypes

    # Corner placement produces stronger LF boundary gain than anechoic free-field
    design = client.get("/api/default-design").json()
    design["placement"]["preset"] = "anechoic_free_field"
    design["placement"]["enabled"] = False
    sim_anechoic = client.post("/api/simulate", json=design).json()

    design["placement"]["preset"] = "corner_loaded"
    design["placement"]["enabled"] = True
    design["placement"]["distance_front_wall_m"] = 0.22
    design["placement"]["distance_side_wall_m"] = 0.25
    sim_corner = client.post("/api/simulate", json=design).json()
    assert sim_corner["room_placement"]["lf_boundary_gain_db"] > 4.0
    assert sim_corner["system"]["in_room_spl_db"][20] > sim_anechoic["system"]["spl_db"][20] + 3.0

    # Rear-port choking diagnostic triggers at < 80 mm wall gap
    design["placement"]["preset"] = "on_shelf_bookshelf"
    design["placement"]["distance_front_wall_m"] = 0.06
    sim_shelf = client.post("/api/simulate", json=design).json()
    issue_ids = {i["id"] for i in sim_shelf["diagnostics"]["issues"]}
    assert "rear_port_choking" in issue_ids


def test_production_headers_gzip_favicon_and_upload_limits():
    client = TestClient(app)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok", "version": "1.0.0"}
    assert h.headers.get("x-content-type-options") == "nosniff"
    assert h.headers.get("x-frame-options") == "SAMEORIGIN"
    assert h.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert h.headers.get("cache-control") == "no-store"

    for fav in ("/favicon.ico", "/favicon.svg"):
        rf = client.get(fav)
        assert rf.status_code == 200
        assert "image/svg+xml" in rf.headers.get("content-type", "")

    # GZip compression active on large JSON payloads
    rt = client.get("/api/templates", headers={"Accept-Encoding": "gzip"})
    assert rt.status_code == 200
    assert rt.headers.get("content-encoding") == "gzip"

    # Upload size limit guard returns clean 413 Payload Too Large
    oversized = b"0" * (5 * 1024 * 1024 + 128)
    r413 = client.post("/api/import/frd", files={"file": ("huge.frd", oversized, "text/plain")})
    assert r413.status_code == 413

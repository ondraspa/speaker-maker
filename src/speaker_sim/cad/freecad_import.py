"""FreeCAD (.FCStd) & 3D Mesh (.STL/.OBJ/.3MF/.PLY) Outer Box Importer into Watertight manifold3d Solids."""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any

import manifold3d as m3d
import numpy as np
import trimesh
from platformdirs import user_data_dir


def _shells_dir() -> Path:
    d = Path(user_data_dir("speaker-analyzer", "SpeakerAnalyzer")) / "imported_shells"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _find_freecad_cli() -> str | None:
    """Locate an installed FreeCAD CLI executable if present on macOS, Linux, or Windows."""
    for cand in ("freecadcmd", "FreeCADCmd", "freecadcmd.exe", "FreeCADCmd.exe"):
        found = shutil.which(cand)
        if found:
            return found
    mac_paths = [
        Path("/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"),
        Path("/Applications/FreeCAD.app/Contents/MacOS/FreeCADCmd"),
    ]
    for p in mac_paths:
        if p.is_file():
            return str(p)
    return None


def _extract_brep_vertices(brp_text: str) -> np.ndarray:
    """Extract 3D vertex coordinates directly from an OpenCASCADE .brp BRep file (pure Python)."""
    lines = brp_text.splitlines()
    pts: list[list[float]] = []
    # OpenCASCADE BRep TShape 'Ve' blocks hold vertex coordinates on the line immediately after 'Ve'
    # Format:
    # Ve
    # <tolerance>
    # <x> <y> <z>
    i = 0
    n = len(lines)
    float_re = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s+([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s+([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*$")
    while i < n:
        if lines[i].strip() == "Ve":
            for offset in (1, 2, 3):
                if i + offset < n:
                    m = float_re.match(lines[i + offset])
                    if m:
                        pts.append([float(m.group(1)), float(m.group(2)), float(m.group(3))])
                        break
        i += 1
    if not pts:
        return np.zeros((0, 3), dtype=float)
    return np.asarray(pts, dtype=float)


def _extract_fcstd_to_trimesh(data: bytes) -> tuple[trimesh.Trimesh, str]:
    """Extract a 3D mesh from a FreeCAD .FCStd ZIP archive (embedded mesh -> FreeCADCmd -> BRep vertices -> Document.xml)."""
    with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
        names = zf.namelist()

        # 1. Check for directly embedded mesh files inside the .FCStd archive (.stl, .obj, .ply, .off)
        for name in names:
            low = name.lower()
            if low.endswith((".stl", ".obj", ".ply", ".off")):
                ext = Path(name).suffix.lstrip(".").lower()
                loaded = trimesh.load(io.BytesIO(zf.read(name)), file_type=ext, force="mesh")
                if isinstance(loaded, trimesh.Scene):
                    loaded = trimesh.util.concatenate(list(loaded.geometry.values()))
                if isinstance(loaded, trimesh.Trimesh) and len(loaded.vertices) >= 4:
                    return loaded, f"Loaded embedded FreeCAD mesh '{name}' directly from .FCStd archive."

        # 2. If FreeCAD CLI is installed locally, tessellate the exact BRep solid cleanly into STL!
        fc_cli = _find_freecad_cli()
        if fc_cli:
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_p = Path(tmp)
                    in_fc = tmp_p / "input.FCStd"
                    out_stl = tmp_p / "export.stl"
                    script = tmp_p / "convert.py"
                    in_fc.write_bytes(data)
                    script.write_text(
                        "import FreeCAD, Mesh\n"
                        f"doc = FreeCAD.openDocument(r'{in_fc}')\n"
                        "objs = [o for o in doc.Objects if hasattr(o, 'Shape') and o.Shape and not o.Shape.isNull() and o.Shape.Volume > 1.0]\n"
                        "if not objs:\n"
                        "    objs = [o for o in doc.Objects if hasattr(o, 'Shape') and o.Shape and not o.Shape.isNull()]\n"
                        f"Mesh.export(objs, r'{out_stl}')\n",
                        encoding="utf-8",
                    )
                    subprocess.run([fc_cli, str(script)], check=True, timeout=25, capture_output=True)
                    if out_stl.is_file() and out_stl.stat().st_size > 84:
                        loaded = trimesh.load(str(out_stl), file_type="stl", force="mesh")
                        if isinstance(loaded, trimesh.Trimesh) and len(loaded.vertices) >= 4:
                            return loaded, "Tessellated exact FreeCAD BRep solid via local FreeCAD CLI."
            except Exception:
                pass

        # 3. Pure-Python OpenCASCADE .brp BRep vertex extraction -> watertight manifold3d outer hull!
        brp_pts: list[np.ndarray] = []
        for name in names:
            if name.lower().endswith(".brp"):
                text = zf.read(name).decode("utf-8", errors="ignore")
                pts = _extract_brep_vertices(text)
                if pts.shape[0] >= 4:
                    brp_pts.append(pts)
        if brp_pts:
            cloud = np.vstack(brp_pts)
            solid = m3d.Manifold.hull_points(cloud.astype(np.float32))
            if not solid.is_empty() and solid.volume() > 10.0:
                mm = solid.to_mesh()
                tm = trimesh.Trimesh(
                    vertices=np.asarray(mm.vert_properties[:, :3], dtype=float),
                    faces=np.asarray(mm.tri_verts, dtype=np.int32),
                    process=False,
                )
                return tm, f"Extracted {len(cloud)} exact OpenCASCADE BRep vertices from .FCStd into watertight outer hull."

        # 4. Fallback: inspect Document.xml for Part::Box / Length / Width / Height parametric dimensions
        if "Document.xml" in names:
            try:
                root = ET.fromstring(zf.read("Document.xml"))
                dims: dict[str, float] = {}
                for prop in root.iter("Property"):
                    pname = prop.attrib.get("name", "")
                    if pname in ("Length", "Width", "Height", "Radius"):
                        fl = prop.find("Float")
                        if fl is not None and "value" in fl.attrib:
                            dims[pname] = float(fl.attrib["value"])
                if "Length" in dims and "Width" in dims and "Height" in dims:
                    lx = max(60.0, dims["Length"])
                    ly = max(60.0, dims["Height"])
                    lz = max(60.0, dims["Width"])
                    box = trimesh.creation.box(extents=[lx, ly, lz])
                    return box, f"Parsed FreeCAD Document.xml box dimensions ({lx:.0f}×{ly:.0f}×{lz:.0f} mm)."
            except Exception:
                pass

    raise ValueError(
        "Could not extract 3D mesh from .FCStd file. In FreeCAD, select your outer enclosure body and export as "
        ".STL, .OBJ, or .3MF (or save a .FCStd containing a Part/Mesh solid)."
    )


def _mesh_to_watertight_manifold(
    tm: trimesh.Trimesh,
    unit_scale: float = 1.0,
) -> tuple[m3d.Manifold, trimesh.Trimesh, list[str]]:
    """Center, normalize units, fix outward winding in pure NumPy, and guarantee watertight manifold3d solid."""
    notes: list[str] = []
    verts = np.asarray(tm.vertices, dtype=float)
    faces = np.asarray(tm.faces, dtype=np.int32)
    if verts.shape[0] < 4 or faces.shape[0] < 4:
        raise ValueError("Uploaded 3D file contains fewer than 4 vertices/triangles.")

    # Auto-detect meters if unit_scale is default 1.0 and mesh is tiny (< 3.5 units max dimension)
    scale = float(unit_scale)
    raw_span = float(np.max(np.max(verts, axis=0) - np.min(verts, axis=0)))
    if abs(scale - 1.0) < 1e-6 and 0.05 < raw_span < 3.5:
        scale = 1000.0
        notes.append(f"Auto-detected meter units (span={raw_span:.2f}m) -> scaled ×1000 to mm.")
    verts = verts * scale

    # Center at origin (0, 0, 0)
    bmin = np.min(verts, axis=0)
    bmax = np.max(verts, axis=0)
    center = 0.5 * (bmin + bmax)
    verts = verts - center[None, :]

    # FreeCAD uses Z-up by default; if the tallest axis is Z and it looks like a standing Z-up box,
    # keep user's orientation OR note axis clearly (we preserve FreeCAD X=width, map FreeCAD Z->Y_up when user opts in;
    # here we keep coordinates cleanly centered and let the user inspect immediately).
    # Ensure outward CCW winding via pure-NumPy signed volume (zero networkx dependency)
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    signed_vol = float(np.sum(np.einsum("ij,ij->i", v0, np.cross(v1, v2))) / 6.0)
    if signed_vol < 0.0:
        faces = faces[:, [0, 2, 1]]

    mesh_m3d = m3d.Mesh(
        vert_properties=np.asarray(verts, dtype=np.float32),
        tri_verts=np.asarray(faces, dtype=np.uint32),
    )
    solid = m3d.Manifold(mesh_m3d)
    if solid.is_empty() or solid.volume() < 500.0:
        # Fallback to watertight convex hull so CSG hollowing & horn booleans never fail on open meshes!
        solid = m3d.Manifold.hull_points(np.asarray(verts, dtype=np.float32))
        notes.append("Input mesh had open/non-manifold edges -> auto-repaired into a watertight outer solid.")

    if solid.is_empty() or solid.volume() < 500.0:
        raise ValueError("Imported geometry has near-zero solid volume after watertight repair.")

    out_m = solid.to_mesh()
    clean_tm = trimesh.Trimesh(
        vertices=np.asarray(out_m.vert_properties[:, :3], dtype=float),
        faces=np.asarray(out_m.tri_verts, dtype=np.int32),
        process=False,
    )
    return solid, clean_tm, notes


def import_outer_shell_bytes(
    filename: str,
    data: bytes,
    unit_scale: float = 1.0,
    z_up_to_y_up: bool = True,
) -> dict[str, Any]:
    """Import a FreeCAD (.FCStd) or mesh (.STL/.OBJ/.3MF/.PLY) outer box shape and persist it for CAD CSG."""
    ext = Path(filename or "shell.stl").suffix.lower().lstrip(".")
    notes: list[str] = []

    if ext == "fcstd":
        tm, fc_note = _extract_fcstd_to_trimesh(data)
        notes.append(fc_note)
    elif ext in ("stl", "obj", "3mf", "ply", "off"):
        loaded = trimesh.load(io.BytesIO(data), file_type=ext, force="mesh")
        if isinstance(loaded, trimesh.Scene):
            geoms = [g for g in loaded.geometry.values() if isinstance(g, trimesh.Trimesh)]
            if not geoms:
                raise ValueError("Uploaded 3D file contains no mesh geometry.")
            tm = trimesh.util.concatenate(geoms)
        elif isinstance(loaded, trimesh.Trimesh):
            tm = loaded
        else:
            raise ValueError(f"Unsupported mesh content inside '{filename}'.")
    else:
        raise ValueError(
            f"Unsupported format '.{ext}'. Please upload FreeCAD (.FCStd) or mesh (.STL, .OBJ, .3MF, .PLY)."
        )

    # FreeCAD exports Z-up by default; rotate -90 deg around X so FreeCAD Z becomes vertical Y in Speaker Studio!
    if z_up_to_y_up and ext in ("fcstd", "stl", "3mf", "obj"):
        verts = np.asarray(tm.vertices, dtype=float)
        span = np.max(verts, axis=0) - np.min(verts, axis=0)
        # Only auto-rotate Z-up -> Y-up if Z is taller than Y (typical FreeCAD standing enclosure)
        if span[2] > span[1] * 1.05:
            rot_verts = np.column_stack([verts[:, 0], verts[:, 2], -verts[:, 1]])
            tm = trimesh.Trimesh(vertices=rot_verts, faces=np.asarray(tm.faces, dtype=np.int32), process=False)
            notes.append("Aligned FreeCAD Z-up vertical axis -> CAD Y-up vertical axis.")

    solid, clean_tm, repair_notes = _mesh_to_watertight_manifold(tm, unit_scale=unit_scale)
    notes.extend(repair_notes)

    bb = solid.bounding_box()
    w_mm = round(float(bb[3] - bb[0]), 1)
    h_mm = round(float(bb[4] - bb[1]), 1)
    d_mm = round(float(bb[5] - bb[2]), 1)
    vol_l = round(float(solid.volume()) * 1e-6, 2)

    shell_id = f"fc_{uuid.uuid4().hex[:10]}"
    out_dir = _shells_dir()
    stl_path = out_dir / f"{shell_id}.stl"
    meta_path = out_dir / f"{shell_id}.json"

    stl_bytes = bytes(clean_tm.export(file_type="stl"))
    stl_path.write_bytes(stl_bytes)

    meta = {
        "shell_id": shell_id,
        "name": Path(filename or "FreeCAD_Outer_Box.stl").stem,
        "filename": filename,
        "width_mm": w_mm,
        "height_mm": h_mm,
        "depth_mm": d_mm,
        "gross_volume_l": vol_l,
        "triangles": int(len(clean_tm.faces)),
        "watertight": bool(clean_tm.is_watertight),
        "notes": notes,
    }
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def load_imported_outer_shell(shell_id: str | None) -> tuple[m3d.Manifold, dict[str, Any]] | None:
    """Load a previously imported FreeCAD/STL outer shell as a watertight manifold3d solid."""
    if not shell_id:
        return None
    # Sanitize shell_id to prevent path traversal
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", shell_id)
    if not safe_id:
        return None
    out_dir = _shells_dir()
    stl_path = out_dir / f"{safe_id}.stl"
    meta_path = out_dir / f"{safe_id}.json"
    if not stl_path.is_file():
        return None
    tm = trimesh.load(str(stl_path), file_type="stl", force="mesh")
    if isinstance(tm, trimesh.Scene):
        tm = trimesh.util.concatenate(list(tm.geometry.values()))
    verts = np.asarray(tm.vertices, dtype=np.float32)
    faces = np.asarray(tm.faces, dtype=np.uint32)
    solid = m3d.Manifold(m3d.Mesh(vert_properties=verts, tri_verts=faces))
    if solid.is_empty() or solid.volume() < 100.0:
        solid = m3d.Manifold.hull_points(verts)
    meta: dict[str, Any] = {"shell_id": safe_id, "name": safe_id}
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return solid, meta


def create_sample_freecad_shell(kind: str = "sculpted_horn_box") -> dict[str, Any]:
    """Generate and persist a realistic built-in FreeCAD-style outer enclosure STL so users can test custom FreeCAD import in 1 click."""
    if kind == "hex_studio_pod":
        # Custom 6-sided faceted FreeCAD studio horn cabinet (260 × 440 × 310 mm)
        ang = np.linspace(np.pi / 6.0, 2.0 * np.pi + np.pi / 6.0, 6, endpoint=False)
        front = np.column_stack([128.0 * np.cos(ang), 215.0 * np.sin(ang), np.full(6, 155.0)])
        mid = np.column_stack([142.0 * np.cos(ang), 225.0 * np.sin(ang), np.full(6, 20.0)])
        rear = np.column_stack([92.0 * np.cos(ang), 185.0 * np.sin(ang), np.full(6, -155.0)])
        pts = np.vstack([front, mid, rear]).astype(np.float32)
        solid = m3d.Manifold.hull_points(pts)
        fname = "FreeCAD_Hex_Horn_Pod.stl"
    elif kind == "compact_photon_pod":
        # Ultra-compact horn speaker shell tailored for tabletop / resin MSLA printing (190 × 320 × 240 mm)
        pts = np.array(
            [
                [-95, -160, 120], [95, -160, 120], [90, 160, 105], [-90, 160, 105],
                [-105, -150, 10], [105, -150, 10], [98, 155, 0], [-98, 155, 0],
                [-68, -145, -120], [68, -145, -120], [62, 130, -120], [-62, 130, -120],
            ],
            dtype=np.float32,
        )
        solid = m3d.Manifold.hull_points(pts)
        fname = "FreeCAD_Compact_Resin_HornBox.stl"
    else:
        # Custom Sculpted FreeCAD Horn Floor/Standmount Cabinet (240 × 480 × 340 mm, slanted crown + boat-tail rear)
        pts = np.array(
            [
                # Crisp flat front baffle (+Z = +170 mm)
                [-120, -240, 170], [120, -240, 170], [116, 220, 152], [-116, 220, 152],
                [-104, 240, 135], [104, 240, 135],
                # Mid-belly wide shoulders (Z = 0 mm)
                [-134, -235, 10], [134, -235, 10], [132, 232, -10], [-132, 232, -10],
                # Tapered boat-tail rear spine (-Z = -170 mm)
                [-82, -230, -170], [82, -230, -170], [74, 195, -170], [-74, 195, -170],
            ],
            dtype=np.float32,
        )
        solid = m3d.Manifold.hull_points(pts)
        fname = "FreeCAD_Sculpted_Horn_Enclosure.stl"

    mm = solid.to_mesh()
    tm = trimesh.Trimesh(
        vertices=np.asarray(mm.vert_properties[:, :3], dtype=float),
        faces=np.asarray(mm.tri_verts, dtype=np.int32),
        process=False,
    )
    stl_bytes = bytes(tm.export(file_type="stl"))
    return import_outer_shell_bytes(fname, stl_bytes, unit_scale=1.0, z_up_to_y_up=False)

"""Onshape-style Parametric Acoustic CAD & Real-Material DFM Engine."""

from speaker_sim.cad.dfm import (
    auto_adapt_for_manufacturing,
    compute_printer_bed_layout,
    evaluate_dfm_report,
    generate_cnc_slices,
)
from speaker_sim.cad.exporters import export_cad_stl, export_cnc_nested_dxf
from speaker_sim.cad.freecad_import import (
    create_sample_freecad_shell,
    import_outer_shell_bytes,
    load_imported_outer_shell,
)
from speaker_sim.cad.horn_fitter import (
    evaluate_horn_profile,
    fit_horn_channel_to_box,
)
from speaker_sim.cad.intersection import (
    analyze_soundway_geometry,
    unfold_tunnel_preserving_acoustics,
)
from speaker_sim.cad.kernel import (
    EvaluatedCadSolids,
    auto_fit_tunnel_to_outer_box,
    default_cad_document,
    evaluate_cad_solids,
    serialize_cad_evaluation,
)
from speaker_sim.cad.models import (
    CadDocument,
    CadFeature,
    CadVariable,
    ManufacturingProfile,
    SculptModifiers,
    Sketch2D,
    SketchEntity,
)
from speaker_sim.cad.printers import PRINTER_LIBRARY, PrinterProfile, get_printer, list_printers

__all__ = [
    "CadDocument",
    "CadFeature",
    "CadVariable",
    "SculptModifiers",
    "Sketch2D",
    "SketchEntity",
    "ManufacturingProfile",
    "EvaluatedCadSolids",
    "default_cad_document",
    "auto_fit_tunnel_to_outer_box",
    "evaluate_cad_solids",
    "serialize_cad_evaluation",
    "compute_printer_bed_layout",
    "evaluate_dfm_report",
    "generate_cnc_slices",
    "auto_adapt_for_manufacturing",
    "export_cad_stl",
    "export_cnc_nested_dxf",
    "analyze_soundway_geometry",
    "unfold_tunnel_preserving_acoustics",
    "import_outer_shell_bytes",
    "load_imported_outer_shell",
    "create_sample_freecad_shell",
    "evaluate_horn_profile",
    "fit_horn_channel_to_box",
    "PrinterProfile",
    "PRINTER_LIBRARY",
    "get_printer",
    "list_printers",
]

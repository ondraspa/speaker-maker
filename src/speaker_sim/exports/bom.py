"""Passive Crossover Bill of Materials (BOM) exporter in CSV, JSON, and Markdown."""

from __future__ import annotations

import csv
import io
from typing import Any


def extract_bom_items(analysis_result: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract passive crossover & BSC components from an analysis_result dictionary."""
    items: list[dict[str, Any]] = []
    for drv in analysis_result.get("drivers", []):
        comp = drv.get("crossover_components", {})
        if comp.get("mode") != "passive":
            continue
        way = drv["id"]

        if "bsc" in comp:
            bsc = comp["bsc"]
            items.append({"way": way, "block": "BSC", "part": "Inductor (L_bsc)", "value": f"{bsc['l_mh']} mH", "spec": f"DCR ≤ {bsc['l_dcr_ohm']} Ω, 16-18 AWG air-core"})
            items.append({"way": way, "block": "BSC", "part": "Resistor (R_bsc)", "value": f"{bsc['r_ohm']} Ω", "spec": "10W non-inductive wirewound"})

        for filt_key in ("filter", "filter_hp", "filter_lp"):
            if filt_key not in comp:
                continue
            fvals = comp[filt_key]
            for k, v in fvals.items():
                if k.endswith("_mh"):
                    items.append({"way": way, "block": filt_key.upper(), "part": f"Inductor ({k.upper()})", "value": f"{v} mH", "spec": "Air-core / laminated, ≥16 AWG"})
                elif k.endswith("_uf"):
                    items.append({"way": way, "block": filt_key.upper(), "part": f"Capacitor ({k.upper()})", "value": f"{v} µF", "spec": "250V Polypropylene Film (MKP)"})

        if "notch" in comp:
            n = comp["notch"]
            items.append({"way": way, "block": "NOTCH", "part": "Inductor (L_notch)", "value": f"{n['l_mh']} mH", "spec": "18-20 AWG air-core"})
            items.append({"way": way, "block": "NOTCH", "part": "Capacitor (C_notch)", "value": f"{n['c_uf']} µF", "spec": "250V Film (MKP)"})
            items.append({"way": way, "block": "NOTCH", "part": "Resistor (R_notch)", "value": f"{n['r_ohm']} Ω", "spec": "5-10W non-inductive"})

        if "lpad" in comp:
            lp = comp["lpad"]
            items.append({"way": way, "block": "L-PAD", "part": "Series Resistor (R1)", "value": f"{lp['r_series_ohm']} Ω", "spec": "10W non-inductive"})
            items.append({"way": way, "block": "L-PAD", "part": "Parallel Resistor (R2)", "value": f"{lp['r_parallel_ohm']} Ω", "spec": "10W non-inductive"})

        if "zobel" in comp:
            zb = comp["zobel"]
            items.append({"way": way, "block": "ZOBEL", "part": "Resistor (R_z)", "value": f"{zb['r_ohm']} Ω", "spec": "10W non-inductive"})
            items.append({"way": way, "block": "ZOBEL", "part": "Capacitor (C_z)", "value": f"{zb['c_uf']} µF", "spec": "100-250V Film / NP Electrolytic"})

    return items


def bom_to_csv(analysis_result: dict[str, Any]) -> str:
    items = extract_bom_items(analysis_result)
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["way", "block", "part", "value", "spec"])
    writer.writeheader()
    writer.writerows(items)
    return buf.getvalue()

#!/usr/bin/env python3
"""TWDB's desalination plants — the municipal desalination capacity Texas has
built, plant by plant → data/water/desal_plants.json.

What. TWDB maps every desalination plant it tracks: 59 on 2026-09-17, with the
plant's name, county, coordinates, the water source it treats (brackish
groundwater or surface water), the treatment process, the total dissolved
solids of the raw water, an operational status, and a production figure.

THE UNIT IS NOT IN THE SERVICE, SO IT WAS CORROBORATED BEFORE BEING USED. The
layer publishes PlantProduction as a bare string with no unit and no field
description. TWDB's own desalination facts page states the unit and the scale:
"Texas currently has a total of 53 municipal desalination facilities that have
total desalination capacity of 157 million gallons per day (176,013 acre-feet
per year)" and "Sixteen of these facilities use brackish surface water as a
source of raw water, which accounts for a design capacity of 65 million gallons
per day". Read against the layer: its 14 surface-water plants sum to 66.2 and
all 59 plants sum to 168.8, against TWDB's 65 and 157 over smaller counts. The
subtotals agree at the scale and in the ordering, and TWDB's own conversion
checks out (157 MGD x 365 / 325,851 gal per acre-foot = 175,863 af/yr against
the 176,013 it prints, 0.09% apart). Million gallons per day is therefore
recorded as a CORROBORATED unit with the evidence, not as an assumption.

CAPACITY OR PRODUCTION — TWDB CALLS IT BOTH, AND THIS STORE REFUSES TO CHOOSE.
The field is named PlantProduction. The prose describing the same figures calls
them "desalination capacity" and "design capacity". Design capacity is what a
plant could treat; production is what it did treat; they are different
quantities and the difference is the whole question for anyone sizing a supply.
The number is carried verbatim under production_mgd_as_published with both of
TWDB's labels recorded, and nothing here calls it actual production or
available headroom.

What it is not. A plant's capacity is the plant's, not a parcel's and not a
project's: it is not spare capacity, not a commitment to serve anyone, and not
water anybody is entitled to. An idle plant is not capacity either.

Sources (read 2026-09-17):
  https://services.twdb.texas.gov/arcgis/rest/services/Operational/DesalinationPlants/MapServer/0
  https://www.twdb.texas.gov/innovativewater/desal/facts.asp   (the unit and the totals)

Usage:
  python3 platform/bulk/build_desal_plants.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402

VERSION = "desal-plants-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "desal_plants.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "twdb_desal")
COUNTY_FILE = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
LAYER = "https://services.twdb.texas.gov/arcgis/rest/services/Operational/DesalinationPlants/MapServer/0"
FACTS = "https://www.twdb.texas.gov/innovativewater/desal/facts.asp"
GAL_PER_AF = 325851.0

# TWDB's own sentences, kept verbatim, because they are what makes the unit
# something other than a guess.
FACTS_QUOTED = {
    "total": ("Texas currently has a total of 53 municipal desalination facilities that have total desalination "
              "capacity of 157 million gallons per day (176,013 acre-feet per year)."),
    "surface": ("Sixteen of these facilities use brackish surface water as a source of raw water, which accounts for "
                "a design capacity of 65 million gallons per day (72,443 acre-feet per year)."),
    "source_url": FACTS,
}


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _num(v):
    t = _s(v).replace(",", "")
    try:
        f = float(t)
    except ValueError:
        return None
    return round(f, 4)


def _tds(v) -> dict:
    """TWDB writes TDS as free text: a number, a range, a number with a comma,
    or 'No Data'. The text is kept, a single number is parsed when the cell is
    one, and a range keeps both ends rather than being averaged into a figure
    the source never stated. The unit is not published in the field and is not
    invented here."""
    t = _s(v)
    if not t or t.lower() in ("no data", "n/a", "na", "unknown"):
        return {"as_published": t or None, "value": None, "low": None, "high": None, "kind": "not reported"}
    c = t.replace(",", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)", c)
    if m:
        return {"as_published": t, "value": None, "low": float(m.group(1)), "high": float(m.group(2)), "kind": "range"}
    n = _num(c)
    if n is not None:
        return {"as_published": t, "value": n, "low": None, "high": None, "kind": "single value"}
    return {"as_published": t, "value": None, "low": None, "high": None, "kind": "text TWDB did not write as a number"}


def canonical_counties(path: str = COUNTY_FILE) -> dict:
    with open(path, encoding="utf-8") as fh:
        fc = json.load(fh)
    return {" ".join(f["properties"]["name"].split()).lower(): f["properties"]["name"] for f in fc["features"]}


def collect(feats: list[dict]) -> tuple[list, dict]:
    canon = canonical_counties()
    out, unmatched, no_point = [], {}, []
    for f in feats:
        a = f.get("attributes") or {}
        name = _s(a.get("PlantName"))
        # the layer gives each plant's geometry to two decimals (about 1 km) and its Latitude and Longitude fields to
        # six: the fields are read, the geometry only where they are missing (round 9, step 80)
        _a = f.get("attributes") or {}
        pt = ((round(float(_a["Latitude"]), 8), round(float(_a["Longitude"]), 8))
              if AP.in_texas(_a.get("Latitude"), _a.get("Longitude")) else AP.point(f))
        raw_county = _s(a.get("County"))
        county = canon.get(raw_county.lower())
        if raw_county and county is None:
            unmatched[raw_county] = unmatched.get(raw_county, 0) + 1
        if pt is None:
            no_point.append(name)
        prod = _num(a.get("PlantProduction"))
        out.append({
            "plant": name,
            "county": county, "county_as_published": raw_county or None,
            "lat": pt[0] if pt else None, "lon": pt[1] if pt else None,
            "production_mgd_as_published": prod,
            "production_mgd_as_published_text": _s(a.get("PlantProduction")) or None,
            "production_af_yr_converted": round(prod * 1e6 * 365 / GAL_PER_AF) if prod else None,
            "what_that_number_is": ("the figure TWDB publishes in its PlantProduction field. TWDB's own prose calls the "
                                    "same figures desalination capacity and design capacity. Capacity and production "
                                    "are different quantities and this store does not choose between TWDB's two labels"),
            "water_source": _s(a.get("WaterSource")) or None,
            "process": _s(a.get("ProcessTypes")) or None,
            "status": _s(a.get("OperationalStatus")) or None,
            "raw_water_tds": _tds(a.get("TotalDissolvedSolids")),
            "object_id": a.get("ObjectId"),
        })
    out.sort(key=lambda p: (-(p["production_mgd_as_published"] or 0), p["plant"]))
    return out, {"county_unmatched": unmatched, "plants_without_coordinates": no_point}


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    feats = AP.pull(LAYER, raw_dir, do_download, page=200, precision=8)
    plants, notes = collect(feats)
    today = _dt.date.today().isoformat()
    by_status, by_source, by_process, by_county = {}, {}, {}, {}
    for p in plants:
        by_status[p["status"] or "(not stated)"] = by_status.get(p["status"] or "(not stated)", 0) + 1
        by_source[p["water_source"] or "(not stated)"] = by_source.get(p["water_source"] or "(not stated)", 0) + 1
        by_process[p["process"] or "(not stated)"] = by_process.get(p["process"] or "(not stated)", 0) + 1
        if p["county"]:
            by_county[p["county"]] = by_county.get(p["county"], 0) + 1
    tot = sum(p["production_mgd_as_published"] or 0 for p in plants)
    surf = sum(p["production_mgd_as_published"] or 0 for p in plants if p["water_source"] == "Surface Water")
    oper = sum(p["production_mgd_as_published"] or 0 for p in plants if p["status"] == "Operating")
    meta = {
        "version": VERSION, "retrieved": today, "source_url": LAYER,
        "source": "Texas Water Development Board — Desalination Plants (Operational map service)",
        "plants": len(plants), "features": len(feats),
        "by_status": dict(sorted(by_status.items(), key=lambda kv: -kv[1])),
        "by_water_source": dict(sorted(by_source.items(), key=lambda kv: -kv[1])),
        "by_process": dict(sorted(by_process.items(), key=lambda kv: -kv[1])),
        "counties_with_a_plant": len(by_county), "counties_total": 254,
        "unit": "million gallons per day (MGD)",
        "unit_is_corroborated_not_assumed": {
            "why_it_needed_checking": ("the map service publishes PlantProduction as a bare string with no unit and no "
                                       "field description, so the unit had to come from somewhere else before any "
                                       "figure could be used"),
            "twdb_states": FACTS_QUOTED,
            "layer_totals_read_against_it": {
                "all_plants": round(tot, 1), "all_plants_count": len(plants),
                "surface_water_plants": round(surf, 1),
                "surface_water_count": sum(1 for p in plants if p["water_source"] == "Surface Water"),
                "operating_plants": round(oper, 1),
                "operating_count": sum(1 for p in plants if p["status"] == "Operating"),
            },
            "how_they_compare": ("TWDB's prose counts 53 municipal facilities at 157 MGD and 16 brackish surface-water "
                                 f"facilities at 65 MGD; the layer holds {len(plants)} plants at {tot:.1f} and "
                                 f"{sum(1 for p in plants if p['water_source'] == 'Surface Water')} surface-water plants at "
                                 f"{surf:.1f}. The layer is the larger set — it carries idle plants too — and the "
                                 "subtotals agree at the scale and in the ordering, which is what corroborates the unit. "
                                 "The two are NOT the same population and neither count is used to correct the other"),
            "twdb_own_conversion_checks_out": (f"157 MGD x 365 / {GAL_PER_AF:,.0f} gal per acre-foot = "
                                               f"{157e6 * 365 / GAL_PER_AF:,.0f} af/yr against the 176,013 TWDB prints, "
                                               "0.09% apart"),
        },
        "limitations": [
            "TWDB names the field PlantProduction and its own prose calls the same figures desalination capacity and "
            "design capacity. Capacity is what a plant could treat and production is what it did treat; they are "
            "different quantities, both of TWDB's labels are recorded, and nothing here calls the number actual "
            "production or available headroom.",
            "A plant's capacity is the plant's. It is not spare capacity, not a commitment to serve any project, and "
            "not water anyone is entitled to.",
            "Seven of these plants are Idle. An idle plant's figure is not capacity in service, and the status is "
            "carried on every record rather than filtered out.",
            "Raw-water total dissolved solids is free text in the source: single values, ranges, and 'No Data'. A "
            "range keeps both ends rather than being averaged into a figure TWDB never stated, and the unit of TDS is "
            "not published in the field and is not invented here.",
            "The acre-feet figure beside each plant is a conversion of TWDB's own MGD number at 365 days and "
            f"{GAL_PER_AF:,.0f} gallons per acre-foot, not a second measurement, and it inherits whichever of TWDB's "
            "two labels the MGD figure really carries.",
            "Counties are TWDB's own County field resolved to the roster's spelling; nothing is placed by name alone.",
        ],
        **notes,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "plants": plants}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    t = m["unit_is_corroborated_not_assumed"]["layer_totals_read_against_it"]
    print(f"{m['plants']} TWDB desalination plants in {m['counties_with_a_plant']} of {m['counties_total']} counties "
          f"({m['by_status']}); {t['all_plants']} MGD published across all, {t['operating_plants']} MGD across the "
          f"{t['operating_count']} operating → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

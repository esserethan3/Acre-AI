#!/usr/bin/env python3
"""
Offline unit tests for the ETL pure transforms — no database, no network, no
100MB county pulls (cad_local/*.json is gitignored). Everything here runs on
synthetic fixtures so it's safe in CI.

    cd platform && python3 etl/test_etl.py

Covers the three transforms the loaders/exporters depend on:
  load_cad_local.record_to_row  — cad_local record -> parcels row
  score_to_db.score_row         — parcels row -> parcel_scores record
  export_scored.feature_from     — joined row -> GeoJSON Feature
"""

from __future__ import annotations
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from load_cad_local import record_to_row, COLUMNS      # noqa: E402
import score_to_db as s2d                               # noqa: E402
import export_scored as ex                              # noqa: E402
from landspec import load                               # noqa: E402

SPEC = load(os.path.join(os.path.dirname(__file__), "..", "..", "county_rules.yaml"))

# A cad_local record as txgio_pull writes it (native StratMap-derived schema).
REC = {
    "_owner": "SMITH FAMILY LP",
    "parcel.gross_acres": 42.5,
    "ownership.owner_is_entity": True,
    "ownership.owner_out_of_state": False,
    "ownership.tenure_years": 31.0,
    "location.lon": -98.37,
    "location.lat": 30.55,
}

_fails = []


def check(cond, msg):
    print(f"  [{'PASS' if cond else 'FAIL'}] {msg}")
    if not cond:
        _fails.append(msg)


def row_from_rec(county, apn, rec):
    return dict(zip(COLUMNS, record_to_row(county, apn, rec)))


# ---- record_to_row ----------------------------------------------------------
print("record_to_row")
row = row_from_rec("Comal", "1234-5", REC)
check(row["apn"] == "1234-5", "apn coerced to str")
check(row["county"] == "Comal", "county set")
check(row["lon"] == -98.37 and row["lat"] == 30.55, "centroid carried")
check(row["gross_acres"] == 42.5, "acreage carried")
check(row["owner_is_entity"] is True and row["tenure_years"] == 31.0, "ownership carried")
check(row["land_value"] is None, "land_value absent -> None (loads as NULL)")

# a record with no centroid still yields a row (NULL geom is valid)
row_nogeo = row_from_rec("Comal", "9", {"parcel.gross_acres": 5})
check(row_nogeo["lon"] is None and row_nogeo["lat"] is None, "missing centroid -> None lon/lat")

# ---- score_row: spec county vs provisional county ---------------------------
print("score_row")
spec_rec = s2d.score_row(SPEC, row, "develop_and_sell_lots")
prov_row = row_from_rec("Llano", "L-1", REC)     # Llano has no verified spec -> provisional
prov_rec = s2d.score_row(SPEC, prov_row, "develop_and_sell_lots")

check(0 <= spec_rec["score"] <= 100, f"spec score in range ({spec_rec['score']})")
check(spec_rec["gates_passed"] is True, "spec parcel with easement passes access gates")
check(spec_rec["band_lo"] <= spec_rec["score"] <= spec_rec["band_hi"], "spec score within band")
check(prov_rec["band_lo"] <= prov_rec["score"] <= prov_rec["band_hi"], "prov score within band")

spec_w = spec_rec["band_hi"] - spec_rec["band_lo"]
prov_w = prov_rec["band_hi"] - prov_rec["band_lo"]
check(prov_w > spec_w, f"provisional band wider than spec band ({prov_w:.0f} > {spec_w:.0f})")
check(spec_rec["conduct"] in ("STANDARD", "SENSITIVE"), "conduct present")
check(all(spec_rec[k] is not None for k in
          ("water", "physical", "entitlement", "financial", "location", "acquisition")),
      "all six sub-scores emitted")

# provisional_county has statutory floors only
prov = s2d.provisional_county("Nowhere")
check(prov["name"] == "Nowhere" and prov["groundwater_districts"] == [], "provisional county is minimal")
check(s2d.county_for(SPEC, "Comal")["name"] == "Comal", "county_for finds spec county")

# ---- feature_from -----------------------------------------------------------
print("feature_from")
joined = {**prov_row, **prov_rec, "geometry": {"type": "Point",
          "coordinates": [prov_row["lon"], prov_row["lat"]]}, "land_value": 250000}
feat = ex.feature_from(joined, rank=1)
check(feat["type"] == "Feature", "is a Feature")
check(feat["geometry"]["type"] == "Point", "geometry passed through")
p = feat["properties"]
check(p["rank"] == 1 and p["score"] == prov_rec["score"], "rank + score in properties")
check(p["owner"] == "SMITH FAMILY LP", "owner surfaced")
check(p["land_val"] == 250000.0, "land value surfaced")
check(isinstance(p["water"], int), "sub-scores rounded to int for the map")

# _passes gate: SENSITIVE and gate-failed and score-less rows are excluded
check(ex._passes({"gates_passed": True, "conduct": "STANDARD", "score": 60}), "clean row passes")
check(not ex._passes({"gates_passed": True, "conduct": "SENSITIVE", "score": 60}), "SENSITIVE excluded")
check(not ex._passes({"gates_passed": False, "conduct": "STANDARD", "score": 60}), "gate-fail excluded")
check(not ex._passes({"gates_passed": True, "conduct": "STANDARD", "score": None}), "no-score excluded")

# ---- collection -------------------------------------------------------------
fc = ex.collection([feat, feat])
check(fc["type"] == "FeatureCollection" and len(fc["features"]) == 2, "collection wraps features")

print()
if _fails:
    print(f"{len(_fails)} FAILED")
    sys.exit(1)
print("all ETL transform tests passed")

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

# county_for: verified spec -> real county; stub or absent -> provisional basis.
# A stub spec must NOT gate out an entire county (SPEC_INCOMPLETE would), because
# that inverts against no-spec counties and hides inventory.
from landspec import recompute_readiness                              # noqa: E402
c_ready, p_ready = s2d.county_for(SPEC, "Comal")
check(c_ready["name"] == "Comal" and p_ready is False, "verified spec -> real county, not provisional")

c_none, p_none = s2d.county_for(SPEC, "Nowhere")
check(p_none is True and c_none["lot_size_rules"] == [], "absent spec -> provisional")

stubs = [c["name"] for c in SPEC["counties"] if not recompute_readiness(c)[0]]
check(bool(stubs), "there is at least one stub county to exercise")

# A stub WITHOUT a moratorium must still produce scored parcels.
def has_moratorium(name):
    entry = next(c for c in SPEC["counties"] if c["name"] == name)
    return any(((g.get("live_feed") or {}).get("new_permit_moratorium") or {}).get("value")
               for g in (entry.get("groundwater_districts") or []))

open_stub = next((s for s in stubs if not has_moratorium(s)), None)
if open_stub:
    c_stub, p_stub = s2d.county_for(SPEC, open_stub)
    check(p_stub is True, f"stub spec ({open_stub}) -> provisional, not a blanket gate-out")
    rec = s2d.score_row(SPEC, row_from_rec(open_stub, "S-1", REC), "develop_and_sell_lots")
    check(rec["gates_passed"] is True and rec["score"] is not None,
          f"stub county ({open_stub}) still yields scored parcels")
    check(rec["provisional"] is True, "stub county record flagged provisional")

# THE important one: degrading a stub must NOT discard a verified real-world
# blocker. A live GCD permit moratorium still gates out well-water parcels.
mor_stub = next((s for s in stubs if has_moratorium(s)), None)
if mor_stub:
    c_mor, _ = s2d.county_for(SPEC, mor_stub)
    check(bool(c_mor.get("groundwater_districts")),
          f"degraded {mor_stub} keeps its groundwater districts")
    rec = s2d.score_row(SPEC, row_from_rec(mor_stub, "M-1", REC), "develop_and_sell_lots")
    check(rec["gates_passed"] is False,
          f"verified moratorium still gates {mor_stub} (not silently cleared)")

check(spec_rec["provisional"] is False, "verified county record not flagged provisional")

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

# ---- manifest round-trip ----------------------------------------------------
print("manifest")
import json, tempfile                                                # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    mpath = os.path.join(tmp, "datasets.json")
    e1 = ex.manifest_entry("Llano", "develop_and_sell_lots", fc, True)
    ex.update_manifest(mpath, e1)
    ex.update_manifest(mpath, ex.manifest_entry("Comal", "develop_and_sell_lots", fc, False))
    items = ex.update_manifest(mpath, e1)          # re-upsert the same key
    check(len(items) == 2, "upsert replaces rather than duplicates a key")
    check(all(i["key"] and i["label"] and "kind" in i for i in items), "entries are complete")
    deep = ex.manifest_entry("Llano", "develop_and_sell_lots", fc, False,
                             kind="deep", key="kingsland", label="K")
    check(deep["kind"] == "deep" and deep["key"] == "kingsland", "deep entries keep their key")

# ---- the map's data contract ------------------------------------------------
# The map fetches datasets.json then scored_<key>.geojson. A manifest entry that
# points at a missing or malformed file breaks the dashboard silently, so pin it.
APP = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "app"))
mf = os.path.join(APP, "datasets.json")
if os.path.exists(mf):
    print("published datasets")
    with open(mf) as fh:
        published = json.load(fh)
    check(bool(published), "manifest is non-empty")
    for item in published:
        path = os.path.join(APP, f"scored_{item['key']}.geojson")
        if not os.path.exists(path):
            check(False, f"{item['key']}: scored_<key>.geojson exists")
            continue
        with open(path) as fh:
            gj = json.load(fh)
        ok = (gj.get("type") == "FeatureCollection"
              and len(gj["features"]) == item["count"]
              and all(f["geometry"] and f["properties"].get("rank") for f in gj["features"]))
        check(ok, f"{item['key']}: {item['count']} features, geometry + rank present")
else:
    print("published datasets — none yet (run etl/export_scored.py)")

print()
if _fails:
    print(f"{len(_fails)} FAILED")
    sys.exit(1)
print("all ETL transform tests passed")

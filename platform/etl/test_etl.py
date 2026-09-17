#!/usr/bin/env python3
"""
Offline unit tests for the ETL pure transforms — no database, no network, no
100MB county pulls (cad_local/*.json is gitignored). Everything here runs on
synthetic fixtures so it's safe in CI.

    cd platform && python3 etl/test_etl.py

Covers the transforms the loaders/exporters depend on:
  load_cad_local.record_to_row  — cad_local record -> parcels row
  score_to_db.score_row         — parcels row -> parcel_scores record
  export_scored.feature_from     — joined row -> GeoJSON Feature

plus the license gating, which is the one section here that is a COMPLIANCE
guard rather than a correctness one: it fails the build if a connector is added
without declaring its terms, or if a live connector ever carries data we are not
allowed to redistribute. See docs/data-licensing.md.
"""

from __future__ import annotations
import os, sys, json

# Every directory tempfile.mkdtemp makes in this process is removed when it
# ends: the suite makes dozens per run and each was left in /tmp, and a
# session that runs the suites often filled the disk with them.
import atexit as _atexit, shutil as _shutil, tempfile as _tempfile_tracked   # noqa: E402
_TMP_DIRS: list = []
_mkdtemp_untracked = _tempfile_tracked.mkdtemp


def _mkdtemp_tracked(*a, **k):
    d = _mkdtemp_untracked(*a, **k)
    _TMP_DIRS.append(d)
    return d


_tempfile_tracked.mkdtemp = _mkdtemp_tracked
_atexit.register(lambda: [_shutil.rmtree(d, ignore_errors=True) for d in _TMP_DIRS])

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

# The INSERT is written by hand in three places that must agree: COLUMNS, the
# column list, and the VALUES template. A mismatch is not a syntax error — it
# raises inside execute_values, i.e. only against a real database, which is how
# three separate bugs reached the DB path before it was ever run. Count instead.
import load_cad_local as lcl                            # noqa: E402
check(lcl._TEMPLATE.count("%s") == len(COLUMNS),
      f"INSERT template has one placeholder per column "
      f"({lcl._TEMPLATE.count('%s')} vs {len(COLUMNS)})")
_ins_cols = lcl._INSERT.split("(", 1)[1].split(")", 1)[0]
_ins_names = [c.strip() for c in _ins_cols.split(",")]
check(_ins_names[:len(COLUMNS) - 2] == [c for c in COLUMNS if c not in ("lon", "lat")][:len(COLUMNS) - 2]
      or "sfha_fraction" in _ins_names,
      "sfha_fraction is in the INSERT column list")

# The twelve intake passes ride the DB path as ONE jsonb document. Pin the
# whole route: record -> row (prefix stripped, JSON string, None when no pass
# has touched the parcel), INSERT template casts it, the scorer turns water_ccn
# into the water strategy the screen and the vet already use, and the exporter
# renders the popup rows from it on both paths.
print("site document (intake passes on the DB path)")
_site_rec = dict(REC, **{"parcel.water_ccn": "AQUA TEXAS INC", "parcel.water_ccn_no": "13203",
                         "parcel.highway_m": 812.0, "parcel.highway_name": "FM 1431",
                         "parcel.in_city": "NONE", "parcel.zoning_read": True})
_site_row = row_from_rec("Comal", "S-1", _site_rec)
check(isinstance(_site_row["site"], str), "site travels as a JSON string (psycopg2-free transform)")
_site = json.loads(_site_row["site"])
check(_site.get("water_ccn") == "AQUA TEXAS INC" and _site.get("highway_m") == 812.0
      and not any(k.startswith("parcel.") for k in _site),
      "site keys drop the parcel. prefix and carry the pass values")
check(row_from_rec("Comal", "S-0", REC)["site"] is None,
      "a record no pass has stamped loads as NULL, not as {}")
check("site" in _ins_names and "%s::jsonb" in lcl._TEMPLATE,
      "site is in the INSERT column list and the template casts it to jsonb")
check(lcl.site_of(_site_row) == _site and lcl.site_of({"site": _site}) == _site
      and lcl.site_of({}) == {},
      "site_of reads the string form, the dict form psycopg2 hands back, and nothing")
check(s2d.build_parcel(_site_row).water_strategy == "public_water_ccn",
      "inside a water CCN the DB scorer scores on a public supply")
check(s2d.build_parcel(row_from_rec("Comal", "S-2", dict(REC, **{"parcel.water_ccn": "NONE"})))
      .water_strategy == "individual_well",
      "checked-and-outside (NONE) scores on a well")
check(s2d.build_parcel(row_from_rec("Comal", "S-3", REC)).water_strategy == "individual_well",
      "an unstamped parcel keeps the engine's well default")
check("site" in s2d._SELECT.split("FROM")[0], "the DB scorer selects the site column")
import export_scored as _es                              # noqa: E402
check("p.site" in _es._SELECT, "the DB exporter selects the site column")
_site_feat = _es.feature_from({**_site_row, "score": 50.0, "geometry": {"type": "Point", "coordinates": [0, 0]}}, 1)
check("AQUA TEXAS" in (_site_feat["properties"].get("utilities") or "")
      and "FM 1431" in (_site_feat["properties"].get("highway") or ""),
      "the exported feature carries the popup rows rendered from the site document")
check("utilities" not in _es.feature_from({**row_from_rec("Comal", "S-4", REC), "score": 50.0,
                                            "geometry": {"type": "Point", "coordinates": [0, 0]}}, 1)["properties"],
      "no site document -> no intake rows, the export is exactly what it was")

# Flood: computed by bulk/terrain_bulk.py, written to the county file, and — the
# part that has bitten this project twice — actually carried into the engine.
# land_value reached the table and the map but never Parcel; the live-feed
# overlay never reached a scored parcel at all. Pin the whole path.
_flood_rec = dict(REC, **{"parcel.sfha_fraction": 0.42})
_flood_row = row_from_rec("Comal", "F-1", _flood_rec)
check(_flood_row["sfha_fraction"] == 0.42, "sfha_fraction carried into the row")
check(s2d.build_parcel(_flood_row).sfha_fraction == 0.42,
      "sfha_fraction reaches Parcel (not silently dropped)")
check(s2d.build_parcel(row_from_rec("Comal", "F-2", REC)).sfha_fraction == 0.0,
      "absent sfha_fraction falls back to the engine default of 0.0")

# The 60% terminal gate has to actually terminate.
_drowned = row_from_rec("Comal", "F-3", dict(REC, **{"parcel.sfha_fraction": 0.85}))
check(s2d.score_row(SPEC, _drowned, "develop_and_sell_lots")["gates_passed"] is False,
      "85% in SFHA fails the terminal flood gate")
_dry = row_from_rec("Comal", "F-4", dict(REC, **{"parcel.sfha_fraction": 0.05}))
_wet = row_from_rec("Comal", "F-5", dict(REC, **{"parcel.sfha_fraction": 0.35}))
check(s2d.score_row(SPEC, _wet, "develop_and_sell_lots")["physical"]
      < s2d.score_row(SPEC, _dry, "develop_and_sell_lots")["physical"],
      "more floodplain scores lower on physical")

# Slope travels the same path but with the OPPOSITE missing-value rule, and the
# asymmetry is the point: absent flood means 0.0 (an assumption), absent slope
# means None (an admission). Pin both so a future tidy-up cannot "consistently"
# default slope to zero and quietly assert flat ground across the Hill Country.
_slope_row = row_from_rec("Comal", "S-1", dict(REC, **{"parcel.avg_slope_pct": 21.0}))
check(_slope_row["avg_slope_pct"] == 21.0, "avg_slope_pct carried into the row")
check(s2d.build_parcel(_slope_row).avg_slope_pct == 21.0,
      "avg_slope_pct reaches Parcel (not silently dropped)")
check(s2d.build_parcel(row_from_rec("Comal", "S-2", REC)).avg_slope_pct is None,
      "absent avg_slope_pct stays None — NOT defaulted to flat ground")
_steep = s2d.score_row(SPEC, _slope_row, "develop_and_sell_lots")
_flat = s2d.score_row(SPEC, row_from_rec("Comal", "S-3",
                                         dict(REC, **{"parcel.avg_slope_pct": 2.0})),
                      "develop_and_sell_lots")
check(_steep["physical"] < _flat["physical"], "steeper ground scores lower on physical")

# ---- the vectorised flood index agrees with the pure-Python reference -------
# terrain_bulk's FloodIndex moved from grid-bucketed ray casting to a shapely
# STRtree; the sample points and the fraction formula are unchanged, so the
# only thing that can differ is the point test. Pin it on polygons with a
# hole, a thin sliver, and points on both sides of every edge.
print("flood index: vectorised == reference")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "bulk")))
import terrain_bulk as _tbx                                             # noqa: E402
import random as _rnd
_rnd.seed(7)
_sq = [[[-98.5, 30.2], [-98.4, 30.2], [-98.4, 30.3], [-98.5, 30.3], [-98.5, 30.2]],
       [[-98.47, 30.23], [-98.43, 30.23], [-98.43, 30.27], [-98.47, 30.27], [-98.47, 30.23]]]   # with a hole
_sliver = [[[-98.30, 30.10], [-98.10, 30.10], [-98.10, 30.101], [-98.30, 30.101], [-98.30, 30.10]]]
_fi = _tbx.FloodIndex([_sq, _sliver])
_probe = [(-98.5 + _rnd.random() * 0.45, 30.05 + _rnd.random() * 0.3) for _ in range(400)]
_probe += [(-98.45, 30.25), (-98.42, 30.22), (-98.2, 30.1005), (-98.2, 30.102), (-98.6, 30.25)]
_fast = _tbx.FloodIndex.inside_many(_fi, [p[0] for p in _probe], [p[1] for p in _probe])
_slow = [_fi._slow_inside(x, y) for x, y in _probe]
_dis = sum(1 for a, b in zip(_fast, _slow) if bool(a) != b)
check(_dis == 0, f"prepared-union point test agrees with even-odd ray casting on {len(_probe)} points "
                 f"(hole, sliver, edges; {_dis} disagree)")
check(_fi.covers(-98.45, 30.25) is False and _fi.covers(-98.42, 30.22) is True,
      "a point in the hole is outside, a point in the ring is inside")
_par = [[[-98.46, 30.24], [-98.44, 30.24], [-98.44, 30.26], [-98.46, 30.26], [-98.46, 30.24]]]   # inside the hole
_pf = _tbx.points_in_parcel_fast(_par)
from landingest import _points_in_parcel as _pip_ref
check(sorted(_pf) == sorted(_pip_ref(_par)),
      "the vectorised parcel sampler returns exactly the reference sampler's points")
_ring_par = [[[-98.49, 30.21], [-98.48, 30.21], [-98.48, 30.22], [-98.49, 30.22], [-98.49, 30.21]]]
check(_fi.fraction(_par, -98.45, 30.25, 40.0) == 0.0
      and _fi.fraction(_ring_par, -98.485, 30.215, 2.0) == 1.0,
      "a parcel inside the hole reads 0% SFHA, one inside the ring reads 100%")
_many = _fi.fractions_many([(_par, -98.45, 30.25, 40.0), (_ring_par, -98.485, 30.215, 2.0),
                            (None, -98.485, 30.215, 2.0), (None, -98.45, 30.25, 1.0)])
check(_many == [0.0, 1.0, 1.0, 0.0]
      and _many[2] == _fi.fraction(None, -98.485, 30.215, 2.0),
      "the batched fractions equal the one-at-a-time ones, with and without rings")

# ---- 3DEP multipoint sampling: the service answers out of order -------------
# The elevation service returns samples sorted by VALUE, not in request order,
# and identifies each one only by `locationId`. Reading the array positionally
# gives every parcel in a batch a slice of the batch's sorted elevations rather
# than its own points -- which produced a 201% slope on a 1.5-acre lot.
#
# This is deliberately tested with a MULTI-parcel batch, because a single-parcel
# batch cannot detect it: min/max of a set is order-invariant, so one parcel at
# a time is exactly right while the bulk path is exactly wrong.
print("3DEP multipoint ordering")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "bulk")))
import terrain_bulk as tb                                # noqa: E402

_PTS = [[-98.0, 30.0], [-98.1, 30.1], [-98.2, 30.2], [-98.3, 30.3]]
_TRUE = {0: 325.0, 1: 394.0, 2: 310.0, 3: 288.0}
_orig_get = tb._http_get_json
# reply value-sorted, exactly as the live service does
tb._http_get_json = lambda *a, **k: {"samples": [
    {"locationId": i, "value": _TRUE[i]}
    for i in sorted(_TRUE, key=lambda j: _TRUE[j])]}
check(tb.sample_batch(_PTS) == [325.0, 394.0, 310.0, 288.0],
      "value-sorted samples are re-indexed to request order by locationId")

# A point over NoData is legitimately absent; a mostly-empty answer is not.
tb._http_get_json = lambda *a, **k: {"samples": [{"locationId": 2, "value": 310.0},
                                                 {"locationId": 0, "value": 325.0}]}
check(tb.sample_batch(_PTS) == [325.0, None, 310.0, None],
      "partial answers fill by locationId and leave the rest None")
tb._http_get_json = lambda *a, **k: {"samples": [{"locationId": 0, "value": 325.0}]}
check(tb.sample_batch(_PTS) is None, "an answer covering under half the batch is rejected")
tb._http_get_json = lambda *a, **k: {"samples": [{"locationId": 99, "value": 325.0}]}
check(tb.sample_batch(_PTS) is None, "an out-of-range locationId is refused, not guessed")
tb._http_get_json = _orig_get

# ---- PUBLICLY_OWNED gate ----------------------------------------------------
# Six government parcels were sitting in the Burnet top 400 -- three U.S. Fish &
# Wildlife tracts, two cities and the county -- all scoring 63-65. A park does
# not become buyable because the numbers work, so the gate is terminal.
print("publicly owned")


def _blocking(owner, **extra):
    rec = dict(REC, _owner=owner, **extra)
    return s2d.score_row(SPEC, row_from_rec("Comal", "P-1", rec),
                         "develop_and_sell_lots")["blocking"]


def _gates(owner):
    # A land value keeps NO_ATTRIBUTE_DATA out of the way, so this isolates the
    # PUBLICLY_OWNED decision instead of testing two gates at once.
    return "PUBLICLY_OWNED" not in _blocking(owner, **{"parcel.land_value": 500_000})


for _name in ("U.S. FISH & WILDLIFE SERVICE", "MARBLE FALLS CITY OF",
              "BURNET COUNTY OF", "CITY OF AUSTIN", "MARBLE FALLS ISD",
              "LOWER COLORADO RIVER AUTHORITY", "STATE OF TEXAS"):
    check(_gates(_name) is False, f"gated out: {_name}")

# Conservative by design: these are private, and a false positive silently
# deletes a real candidate. "US TRINITY SMITHWICK" is the reason bare US/USA is
# not in the pattern.
for _name in ("SMITH FAMILY LP", "US TRINITY SMITHWICK", "COUNTYWIDE RANCH LLC",
              "KINGSLAND PROPERTIES INC"):
    check(_gates(_name) is True, f"not gated: {_name}")

# Asymmetric: a matching name gates out, a MISSING name does not. Gating on
# absence would delete 1,018 Burnet parcels for a blank CAD field.
check(_gates(None) is True, "no owner recorded does not trip the PUBLIC gate")
check(_gates("") is True, "empty owner name does not trip the PUBLIC gate")

# ---- NO_ATTRIBUTE_DATA gate -------------------------------------------------
# A row with neither an owner nor a land value is not a parcel we know little
# about; it is an empty record. Burnet had 1,018 of them at 0.0% land-value
# coverage against 100.0% everywhere else, and they took 33% of the top 400
# because two optimistic defaults compounded: acquisition could not compute, and
# financial fell back to a heuristic starting at 60 while measured parcels
# average 42.
print("stub records")
check("NO_ATTRIBUTE_DATA" in _blocking(None),
      "no owner and no land value is refused, not scored")
check("NO_ATTRIBUTE_DATA" not in _blocking(None, **{"parcel.land_value": 250_000}),
      "a land value alone is enough to score")
check("NO_ATTRIBUTE_DATA" not in _blocking("SMITH FAMILY LP"),
      "an owner alone is enough to score")

# ---- missing sub-scores are imputed, not redistributed ----------------------
# Redistribution divided the weighted mean over only the sub-scores that DID
# compute, so dropping acquisition -- which is low by design, "most land is not
# for sale" -- raised the composite. Unknown must never outrank measured.
print("unscored priors")
from landscore import score as _raw, UNSCORED_PRIOR, ACQUISITION_NO_OWNER  # noqa: E402

_cty, _ = s2d.county_for(SPEC, "Comal")
_known = _raw(SPEC, _cty, s2d.build_parcel(row_from_rec(
    "Comal", "A-1", dict(REC, **{"parcel.land_value": 500_000}))),
    "develop_and_sell_lots")
# Same parcel with every ownership field stripped -> acquisition cannot compute.
_bare = dict(REC, **{"parcel.land_value": 500_000})
for _k in ("ownership.owner_is_entity", "ownership.owner_out_of_state",
           "ownership.tenure_years"):
    _bare.pop(_k, None)
_unknown = _raw(SPEC, _cty, s2d.build_parcel(row_from_rec("Comal", "A-2", _bare)),
                "develop_and_sell_lots")
check("acquisition" in _unknown["missing_subscores"],
      "no ownership data -> acquisition is missing")
check(_unknown["imputed_subscores"] == ["acquisition"],
      "the missing sub-score is imputed, not dropped")
check(_unknown["score"] < _known["score"],
      f"unknown ownership scores BELOW measured ({_unknown['score']} < {_known['score']})")
check(ACQUISITION_NO_OWNER < 17.0,
      "the prior sits below the measured Burnet median of 17.0")
check(UNSCORED_PRIOR.get("acquisition") == ACQUISITION_NO_OWNER,
      "the composite uses the documented prior, not the scorer's start value")
# The band must still widen -- imputing is not knowing.
check((_unknown["band"][1] - _unknown["band"][0])
      > (_known["band"][1] - _known["band"][0]),
      "an imputed sub-score still widens the confidence band")

# ---- financial without a land basis -----------------------------------------
# The pro forma cannot run without an assessed land value, and the yield
# heuristic that stands in for it used to open at 60 and climb. On 1,491 Burnet
# parcels that DID produce a verdict it scored higher than the real economics on
# 100% of them, by a mean of 43.9 points -- while reporting 0.60 confidence
# against the pro forma's own 0.30. The substitute was both better and surer
# than the model it replaced.
print("financial fallback")
from landscore import (score_financial, yield_bound,                  # noqa: E402
                       FINANCIAL_NO_BASIS_BASE)

_fin_row = row_from_rec("Comal", "N-1", dict(REC, **{"parcel.land_value": 900_000,
                                                     "parcel.gross_acres": 60.0}))
_fp = s2d.build_parcel(_fin_row)
_yb = yield_bound(SPEC, _cty, _fp)
_real = score_financial(_cty, _fp, _yb)
_fp.land_value = None                       # same parcel, no land basis
_fallback = score_financial(_cty, _fp, _yb)

check(FINANCIAL_NO_BASIS_BASE < 60.0,
      "the no-basis path opens below the normal path, not at the same place")
check(_fallback.confidence < _real.confidence,
      f"the fallback is LESS confident than the pro forma "
      f"({_fallback.confidence:.2f} < {_real.confidence:.2f})")
check(_fallback.value < 75.0,
      f"the fallback no longer lands at the old 75.0 ({_fallback.value})")
check(any("pro forma cannot run" in p for p in _fallback.penalties),
      "the record says why the economic verdict is missing")
# The heuristic must not collapse to a single value, or financial would stop
# discriminating entirely in any county with thin land-value coverage — the
# failure water had before well evidence.


def _nobasis(acres):
    p = s2d.build_parcel(row_from_rec("Comal", f"N-{acres}",
                                      dict(REC, **{"parcel.gross_acres": float(acres)})))
    p.land_value = None
    return score_financial(_cty, p, yield_bound(SPEC, _cty, p)).value


check(len({_nobasis(a) for a in (2, 5, 12, 40, 400)}) > 1,
      "the no-basis heuristic separates parcels, it is not a constant")
# But be honest about how little it separates. Across 5,000 Burnet parcels this
# path emits TWO distinct values, and that was equally true before the re-anchor
# — shifting the base moves every parcel by the same amount and cannot change
# how many buckets there are. Recorded so nobody reads the re-anchor as having
# fixed the signal: it fixed the BIAS. A county running mostly on this path is
# ranking on a near-constant, and that is a coverage problem to solve with land
# values, not with a better constant here.
check(len({_nobasis(a) for a in (12, 40, 100, 400, 1000)}) == 1,
      "above the lot-count threshold it is flat — a known weak signal, not a fixed one")

# ---- score_row: spec county vs provisional county ---------------------------
print("score_row")
spec_rec = s2d.score_row(SPEC, row, "develop_and_sell_lots")
# Llano GRADUATED on 2026-08-26, Mason on 2026-09-02, and on 2026-09-09 the
# state-floor batch closed the last 109 — every one of the 254 Texas counties
# now carries an entry, so no real county can play the provisional example any
# more. The provisional PATH is still live: it is what score_row falls back to
# for any county the spec does not name, which is now only a county that does
# not exist. "Nowhere" is that county, and it will never graduate.
prov_row = row_from_rec("Nowhere", "D-1", REC)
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

# Every SHIPPED county is spec-ready as of 2026-08-26 — Blanco was the last
# stub and its lot minimums are now verified against the adopted ordinance.
# That is the goal, not a reason to stop testing the degrade path: a stub can
# reappear the moment a rule lapses or a county is added, so the path is
# exercised against a synthetic stub instead of hoping one exists in the spec.
_shipped_stubs = [c["name"] for c in SPEC["counties"] if not recompute_readiness(c)[0]]
check(not _shipped_stubs,
      f"no shipped county is a stub (still incomplete: {_shipped_stubs})")
_synth = {"name": "Stubville", "completeness": {}, "groundwater_districts": [],
          "lot_size_rules": [{"water_source": "individual_well",
                              "sewer_source": "ossf_septic",
                              "min_lot_acres": {"value": None}}],
          "platting": {"x": {"value": 1, "provenance": {
              "status": "UNVERIFIED", "severity": "BLOCKING"}}}}
check(not recompute_readiness(_synth)[0], "the synthetic stub is actually a stub")
SPEC["counties"].append(_synth)
stubs = ["Stubville"]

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

# ---- exact-geometry sampling ------------------------------------------------
# Flood and slope used to be estimated over a square box of the parcel's area
# around its centroid. On a thin lot that box reaches well past the side lines.
# These pin the geometry math the polygon clip depends on; the connectors
# themselves need the network, so the A/B against live layers lives outside CI.
print("exact-geometry sampling")
import landingest as _li                                # noqa: E402

# 40 m x 400 m waterfront-shaped lot near lat 30.6 (~3.95 acres).
THIN = [[[-98.4000, 30.6000], [-98.39958, 30.6000],
         [-98.39958, 30.6036], [-98.4000, 30.6036], [-98.4000, 30.6000]]]
_pts = _li._points_in_parcel(THIN)
check(len(_pts) >= 12, f"thin lot yields interior samples ({len(_pts)})")
check(all(_li._inside_any(x, y, [THIN]) for x, y in _pts),
      "every sample lies inside the parcel — that is the whole point of the clip")

_area = _li._ring_area_m2(THIN, 30.6)
check(abs(_area / 4046.86 - 3.95) < 0.15, f"shoelace area matches the lot ({_area/4046.86:.2f} ac)")
import math as _m                                       # noqa: E402
_box_side = _m.sqrt(3.95 * 4046.86)
check(_box_side > 3 * 40, f"the old box was over 3x the lot's width ({_box_side:.0f} m vs 40 m)")

# A hole must subtract, or a donut parcel reads as solid.
_outer = [[-98.40, 30.60], [-98.39, 30.60], [-98.39, 30.61], [-98.40, 30.61], [-98.40, 30.60]]
_hole = [[-98.398, 30.602], [-98.392, 30.602], [-98.392, 30.608], [-98.398, 30.608], [-98.398, 30.602]]
check(_li._ring_area_m2([_outer, _hole[::-1]], 30.6) < _li._ring_area_m2([_outer], 30.6),
      "a reverse-wound inner ring subtracts as a hole")

# Degenerate input must fall back, never fabricate.
check(_li._points_in_parcel([[[0, 0], [0, 0], [0, 0]]]) == [], "zero-area sliver yields no samples")
check(_li._rings_of(type("R", (), {"rings": None})()) is None, "missing geometry reads as absent")
check(_li._rings_of(type("R", (), {"rings": []})()) is None, "empty geometry reads as absent")

# ---- license gating ---------------------------------------------------------
# An export is what a client actually receives, so it is where a data agreement
# bites. The rule under test: restricted sources lose their raw attribute
# VALUES, never their engine output — the score is our work product.
print("license gating")
import landingest as li                                 # noqa: E402

_feat = lambda: ex.feature_from(
    {"geometry": {"type": "Point", "coordinates": [-98.0, 30.0]}, "apn": "R1",
     "owner_name": "SMITH FAMILY LP", "gross_acres": 40.0, "land_value": 250000,
     "score": 71.2, "band_lo": 60.0, "band_hi": 82.0, "conduct": "STANDARD",
     "water": 55, "physical": 70, "entitlement": 60, "financial": 50,
     "location": 65, "acquisition": 30}, 1)

clean = ex.redact(_feat(), False)
check(clean["properties"]["owner"] == "SMITH FAMILY LP" and "redacted" not in clean["properties"],
      "unrestricted export passes through untouched")

cut = ex.redact(_feat(), True)
p = cut["properties"]
check(all(p[k] is None for k in ex.ATTRIBUTE_PROPERTIES), "restricted export nulls raw attributes")
check(sorted(p["redacted"]) == sorted(ex.ATTRIBUTE_PROPERTIES), "redaction names what it removed")
check(p["score"] == 71.2 and p["water"] == 55 and p["rank"] == 1,
      "engine output survives redaction — the derived score is ours to deliver")

# The deep-scan importer is a second export path and must honour the same gate —
# an export route that skips it is a hole in the whole scheme. Deep scans are
# the likeliest first home for vendor data, since a shortlist is exactly what
# you'd buy ownership data for.
import import_deep_scan as ids                          # noqa: E402

_rec = {"prop_id": "R9", "owner": "DOE RANCH LTD", "acres": 12.0, "land_val": 90000,
        "lon": -98.4, "lat": 30.6, "score": 64.0, "band": [55.0, 73.0],
        "sfha": 0.1, "slope": 8.0, "water": "public_water_ccn"}
open_fc = ids.convert([dict(_rec)], restricted=False)
cut_fc = ids.convert([dict(_rec)], restricted=True)
check(open_fc["features"][0]["properties"]["owner"] == "DOE RANCH LTD",
      "deep scan passes through when unrestricted")
dp = cut_fc["features"][0]["properties"]
check(dp["owner"] is None and dp["apn"] is None, "deep scan redacts attributes when restricted")
check(dp["score"] == 64.0 and dp["sfha"] == 0.1 and dp["slope"] == 8.0,
      "deep-scan evidence and score survive redaction")

# Every connector must name its terms. This is the guard that makes the whole
# scheme hold: add a connector without a license and the suite fails here
# rather than silently treating vendor data as free.
check(all(c.license is not None for c in li.DECLARED), "every declared connector has a license")
unnamed = [c.name for c in li.DECLARED if c.license.code == "unknown"]
check(not unnamed, f"no connector left on the fail-closed default ({unnamed})")
live_restricted = [c.name for c in li.DECLARED
                   if c.available() and not c.license.redistributable]
check(not live_restricted,
      f"no live connector carries restricted data without an agreement ({live_restricted})")

# Fail-closed: absence of a license is read as restriction, not permission.
check(li.license_of(li.FieldValue(1, "s")) is li.UNKNOWN_LICENSE, "untagged value reads as UNKNOWN")
check(not li.license_of(li.FieldValue(1, "s")).redistributable, "untagged value is not redistributable")
check(li.LICENSE_CODES.get("proprietary:nope", li.UNKNOWN_LICENSE) is li.UNKNOWN_LICENSE,
      "an unrecognised license code falls through to restricted, not to free")

# Purge selects one vendor's fields and leaves everything else standing.
prov = {"parcel.gross_acres": li.FieldValue(40.0, "cad", None, 0.9, li.PUBLIC_RECORD),
        "location.drive_min_primary": li.FieldValue(35, "osrm", None, 0.9, li.OPEN_ODBL),
        "ownership.owner_is_entity": li.FieldValue(True, "regrid", None, 0.9, li.REGRID)}
kept = li.purge_licensed(prov, vendor="regrid")
check(set(kept) == {"parcel.gross_acres", "location.drive_min_primary"},
      "purge drops the named vendor's fields only")
check(li.purge_licensed(prov, vendor="other") == prov, "purging a different vendor changes nothing")

asm = li.Assembled(None, prov, [], 1.0)
check(asm.restricted_fields() == ["ownership.owner_is_entity"], "restricted_fields finds the vendor field")
check(asm.purgeable_fields() == ["ownership.owner_is_entity"], "purgeable_fields matches the agreement")
_credits = asm.attributions()
check(len(_credits) == 2 and any("OpenStreetMap" in a for a in _credits),
      "attributions collects every credit the export owes")
# The Data Store license requires a LINK, not a mention: "credit LOVELAND
# Technologies as a Data Source with a link to regrid.com on each public facing
# webpage." Assert the obligation, not the wording.
_rg = next(a for a in _credits if "Regrid" in a)
check('href="https://regrid.com"' in _rg and "Loveland" in _rg,
      "the Regrid credit carries a real link to regrid.com, as the license requires")

# ---- database license column ------------------------------------------------
# The DB path used to be ungated because parcels carried no license. It does
# now, stamped by the loader from each county export's declared terms.
print("database license column")
import purge_licensed as pl                             # noqa: E402
from load_cad_local import file_license, DEFAULT_LICENSE  # noqa: E402

check("license" in COLUMNS, "the loader's row carries a license")
check(record_to_row("Llano", "R1", REC)[COLUMNS.index("license")] == DEFAULT_LICENSE,
      "an undeclared county export defaults to public record")
check(record_to_row("Llano", "R1", REC, "proprietary:regrid")[COLUMNS.index("license")]
      == "proprietary:regrid", "a declared license reaches the row")
check(file_license({}) == DEFAULT_LICENSE, "no _license key -> public record")
check(file_license({"_license": "proprietary:regrid"}) == "proprietary:regrid",
      "a recognised _license passes through")
check(file_license({"_license": "proprietary:nope"}) == "unknown",
      "an unrecognised _license fails closed to restricted, not to free")

# The DB path had never actually been run against a live database, and three
# bugs were waiting in it. All three are shape mismatches between PostgreSQL and
# the engine that cad_local's plain floats hid. Pin each.
from decimal import Decimal                             # noqa: E402

check(s2d._f(Decimal("19.174")) == 19.174, "NUMERIC -> float at the engine boundary")
check(s2d._f(None) is None, "a NULL NUMERIC stays unknown, it does not become 0.0")
_p = s2d.build_parcel({"county": "Real", "apn": "R1", "gross_acres": Decimal("19.174"),
                       "tenure_years": Decimal("7"), "lat": Decimal("30.1"),
                       "lon": Decimal("-99.8")})
check(isinstance(_p.gross_acres, float) and _p.gross_acres / 2.0 == 9.587,
      "a Decimal-backed parcel does float arithmetic — Decimal/float raises TypeError")

import re as _re                                        # noqa: E402
_targets = _re.search(r"INSERT INTO parcel_scores\s*\(([^)]*)\)", s2d._UPSERT).group(1)
_named = [c.strip() for c in _targets.split(",") if c.strip()]
check(_named == list(s2d._COLS),
      f"the scores INSERT names exactly the columns _COLS supplies ({len(_named)} vs {len(s2d._COLS)})")

_dec_feat = ex.feature_from({"geometry": {"type": "Point", "coordinates": [-99.8, 30.1]},
                             "apn": "R1", "score": Decimal("42.9"),
                             "band_lo": Decimal("29.8"), "band_hi": Decimal("56.0")}, 1)
json.dumps(_dec_feat)   # raises TypeError on a raw Decimal
check(_dec_feat["properties"]["score"] == 42.9, "Decimal scores survive as JSON-serialisable floats")

# The purge must execute a termination clause without over-reaching.
_sql = pl.purge_sql()
check("UPDATE parcels" in _sql and "WHERE license = %s" in _sql,
      "purge is scoped to parcels rows matching one license")
check("parcel_scores" not in _sql,
      "purge does NOT touch derived scores — they are our work product, not a copy of the data")
for _keep in ("apn", "geom", "county"):
    check(f"{_keep} = NULL" not in _sql,
          f"purge keeps {_keep} — public-record identity survives so the parcel can be re-loaded")
for _drop in ("owner_name", "land_value", "tenure_years"):
    check(f"{_drop} = NULL" in _sql, f"purge clears the licensed value {_drop}")
check(pl.license_code("regrid") == "proprietary:regrid" ==
      pl.license_code("proprietary:regrid"), "vendor name and full code both resolve")
check(all(c in COLUMNS for c in pl.LICENSED_COLUMNS),
      "every column the purge clears is one the loader actually writes")

# ---- bulk well evidence -----------------------------------------------------
# TwdbWellConnector answers one parcel per network call, which cannot run over a
# county: 50,601 parcels is fifteen-plus hours and a hammering of a public
# service. bulk/twdb_wells_bulk.py pulls the county's wells once and joins
# locally. A fast path that quietly disagrees with the reference implementation
# would be worse than no fast path, so the logic is pinned here. Synthetic
# wells; no network.
print("bulk well evidence")
import importlib.util as _ilu                            # noqa: E402
_twb_path = os.path.join(os.path.dirname(__file__), "..", "bulk", "twdb_wells_bulk.py")
_spec = _ilu.spec_from_file_location("twb", _twb_path)
_twb = _ilu.module_from_spec(_spec); _spec.loader.exec_module(_twb)

_RAW = [
    {"attributes": {"ProposedUse": "Domestic", "BoreholeDepthFt": 200, "LocationError": None},
     "geometry": {"x": -98.4000, "y": 30.6000}},          # on-site
    {"attributes": {"ProposedUse": "Livestock", "BoreholeDepthFt": 400, "LocationError": None},
     "geometry": {"x": -98.4050, "y": 30.6050}},          # nearby
    {"attributes": {"ProposedUse": "Irrigation", "BoreholeDepthFt": 300, "LocationError": None},
     "geometry": {"x": -98.4100, "y": 30.6100}},          # nearby
    {"attributes": {"ProposedUse": "Monitor", "BoreholeDepthFt": 5, "LocationError": None},
     "geometry": {"x": -98.4001, "y": 30.6001}},          # NOT a supply well
    {"attributes": {"ProposedUse": "Injection", "BoreholeDepthFt": 900, "LocationError": None},
     "geometry": {"x": -98.4002, "y": 30.6002}},          # NOT a supply well
    {"attributes": {"ProposedUse": "Domestic", "BoreholeDepthFt": 250, "LocationError": "Y"},
     "geometry": {"x": -98.4003, "y": 30.6003}},          # flagged bad coordinate
    {"attributes": {"ProposedUse": "Domestic", "BoreholeDepthFt": 180, "LocationError": None},
     "geometry": {"x": -97.0000, "y": 31.9000}},          # far away
]
_supply = _twb.supply_wells(_RAW)
check(len(_supply) == 4,
      f"monitor, injection and flagged-coordinate reports are excluded ({len(_supply)} of 7 kept)")

_idx = _twb.WellIndex(_supply)
_ev = _idx.evidence(-98.4000, 30.6000, acres=40.0)
check(_ev["parcel.area_supply_well_count"] == 3,
      f"only wells within ~1 mile count ({_ev['parcel.area_supply_well_count']}), not the one 60 miles off")
check(_ev["parcel.area_well_median_depth_ft"] == 300.0,
      f"median of 200/300/400 is 300 ({_ev.get('parcel.area_well_median_depth_ft')})")
check(_ev.get("parcel.existing_well") is True, "a well inside the footprint sets existing_well")

# Asymmetry: absence is never evidence of absence — the report database starts
# Feb 2001, so a 1980s domestic well simply is not in it.
_far = _idx.evidence(-96.0, 32.5, acres=40.0)
check("parcel.existing_well" not in _far,
      "no nearby well leaves existing_well UNSET, never False")
check(_far["parcel.area_supply_well_count"] == 0, "and reports a zero count honestly")

# A small parcel's footprint must not reach a neighbour's well.
_small = _idx.evidence(-98.4050, 30.6050, acres=0.25)
_big = _idx.evidence(-98.4050, 30.6050, acres=640.0)
check(_big.get("parcel.existing_well") is True and _small.get("parcel.existing_well") is True,
      "on-site radius scales with parcel size")

check("existing_well" in COLUMNS and "area_supply_well_count" in COLUMNS,
      "the loader carries well evidence into the parcels row")
# ---- financial pro forma ----------------------------------------------------
# landcost + landfinance modelled roads, wells, OSSF, soft costs, carry and a
# required-price-vs-evidence test all along, and nothing imported them.
# score_financial graded on lot density plus two county flags, so `financial`
# was 75 for every parcel in Burnet — a third constant beside water and
# entitlement. These pin the wiring.
print("financial pro forma")
from landspec import Parcel as _P, yield_bound as _yb                # noqa: E402
from landscore import score_financial as _sf, _terrain_class          # noqa: E402

check(_P(county="X", gross_acres=1.0).land_value is None,
      "Parcel carries land_value — it reached the DB and the map but never the engine")
check("land_value" in s2d._SELECT and "land_value=_f" in
      open(os.path.join(os.path.dirname(__file__), "score_to_db.py")).read(),
      "the DB path selects land_value and passes it to the engine")

check((_terrain_class(1.0), _terrain_class(5.0), _terrain_class(12.0), _terrain_class(30.0))
      == ("flat", "rolling", "hilly", "steep"), "slope maps to landcost's terrain bands")
check(_terrain_class(None) == "rolling", "unknown slope falls back to landcost's own default")

def _fin(county, **kw):
    c = next(x for x in SPEC["counties"] if x["name"] == county)
    p = _P(county=county, gross_acres=100.0, recorded_access_easement=True,
           road_frontage_ft=60.0, **kw)
    return _sf(c, p, _yb(SPEC, c, p))

flat = _fin("Burnet", land_value=1_800_000, avg_slope_pct=2.0)
steep = _fin("Burnet", land_value=1_800_000, avg_slope_pct=18.0)
check(steep.value < flat.value,
      f"steeper ground costs more to develop and scores worse ({flat.value:.1f} -> {steep.value:.1f})")

cheap = _fin("Burnet", land_value=400_000, avg_slope_pct=2.0)
dear = _fin("Burnet", land_value=4_000_000, avg_slope_pct=2.0)
check(dear.value < cheap.value,
      f"a higher land basis scores worse ({cheap.value:.1f} -> {dear.value:.1f})")

check(flat.confidence < 0.5,
      f"a verdict built on asking-price bands is not confident ({flat.confidence:.2f})")
check(any("$" in d for d in flat.drivers),
      "the verdict names the required price against the evidence band")

# No price band for the county at this lot size: cost is known, market is not.
noev = _fin("Real", land_value=300_000, avg_slope_pct=5.0)
check(noev.confidence < 1.0,
      f"falling back to the heuristic costs confidence ({noev.confidence:.2f}), "
      "it is not a free pass")

# THE important one. Land is the largest line in the stack, so a default basis
# is a wrong number rather than a wide band: at landfinance's flat $7,911/ac the
# model priced Travis land at about a fifth of reality, flipped its verdict from
# DOES NOT PENCIL to PENCILS, and lifted the county's exported scores by ~5
# points. The pro forma must decline instead of inventing the input.
tx_real = _fin("Travis", land_value=4_000_000, avg_slope_pct=4.0)
tx_none = _fin("Travis", avg_slope_pct=4.0)
check(tx_real.value < 20,
      f"Travis at a real $40k/ac basis does not pencil ({tx_real.value:.1f})")
check(not any("pencil" in d.lower() for d in tx_none.drivers),
      "with no land basis the engine emits NO economic verdict, not a cheap-land one")
check(any("land basis" in p or "land value" in p for p in tx_none.penalties),
      "and it says why, rather than falling back silently")
check(tx_none.confidence < 1.0,
      f"a yield heuristic is not as trustworthy as a verdict ({tx_none.confidence:.2f})")

# ---- Regrid export conversion -----------------------------------------------
# Built and tested against the PUBLISHED Regrid standard schema and synthetic
# fixtures, never against purchased data: the Data Store license bars using the
# Data with a third-party AI service, and the field names are public docs while
# the rows are not. Everything below is invented.
print("regrid export conversion")
import regrid_pull as rg                                # noqa: E402

RG_FEATURE = {
    "type": "Feature",
    "geometry": {"type": "Polygon", "coordinates": [[[-98.4, 30.6], [-98.39, 30.6],
                                                     [-98.39, 30.61], [-98.4, 30.61],
                                                     [-98.4, 30.6]]]},
    "properties": {
        "parcelnumb": "R12345", "ll_uuid": "abc-123", "ll_gisacre": 41.2,
        "lat": "30.605", "lon": "-98.395", "owner": "SMITH FAMILY RANCH LLC",
        "mailadd": "12 MAIN ST", "mail_state2": "CO", "address": "900 CR 200",
        "last_ownership_transfer_date": "2011-06-01", "saleprice": None,
    },
}

with tempfile.TemporaryDirectory() as _tmp:
    _gj = os.path.join(_tmp, "tx_burnet.geojson")
    with open(_gj, "w") as _fh:
        json.dump({"type": "FeatureCollection",
                   "features": [RG_FEATURE, {"type": "Feature", "geometry": None,
                                             "properties": {"owner": "NO ID HERE"}}]}, _fh)
    _rows = dict(rg.from_geojson(_gj))
check(list(_rows) == ["R12345"], "the reader skips a feature with no identifier")
_apn, _rec = "R12345", _rows["R12345"]
check(_apn == "R12345", "county parcel number is preferred over Regrid's own uuid")
check(_rec["parcel.gross_acres"] == 41.2, "ll_gisacre maps to gross acres as a float")
check(_rec["ownership.owner_is_entity"] is True, "LLC in the owner name reads as an entity")
check(_rec["ownership.owner_out_of_state"] is True, "a CO mailing state reads as absentee")
check(_rec["ownership.owner_occupied"] is False, "out-of-state owner is not owner-occupied")
check(len(_rec["rings"][0]) == 5, "parcel polygon survives as rings for the deep pass")

# Tenure is the field that replaces a constant, so pin its arithmetic.
check(rg.tenure_years("2011-06-01", today="2026-08-09") == 15.2, "tenure measured from transfer date")
check(rg.tenure_years(None) is None, "no transfer date -> unknown tenure, not zero")
check(rg.tenure_years("2099-01-01", today="2026-08-09") is None,
      "a future transfer date is bad data, not negative tenure")

# Unknown must stay unknown at the front door — the engine's oldest rule.
_bare = rg.convert_record({"parcelnumb": "R2", "owner": "DOE JOHN"})
check("ownership.owner_out_of_state" not in _bare, "no mailing state -> absentee stays unknown")
check("ownership.tenure_years" not in _bare, "no transfer date -> tenure stays unknown")
check(rg.is_entity(None) is None, "no owner name -> entity is unknown, not False")
check(rg.is_entity("DOE JOHN") is False, "a natural person is not an entity")

check(rg.apn_of({"ll_uuid": "u-1"}) == "u-1", "ll_uuid is the fallback when no county number")
check(rg.apn_of({}) is None, "a feature with no identifier is skipped, not invented")
check(rg.rings_of({"type": "Point", "coordinates": [-98, 30]}) is None,
      "a non-polygon geometry yields no rings rather than nonsense")
check(rg.REGRID_LICENSE == "proprietary:regrid" and rg.REGRID_LICENSE in li.LICENSE_CODES,
      "the stamped license is one the rest of the chain recognises")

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

# ---- legal-description enrichment (regex layer only; no API in tests) -------
print()
print("enrich_legal regex layer")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from enrich_legal import regex_parse, _OWNER_AMBIG   # noqa: E402

r = regex_parse("KINGSLAND ESTATES UNIT 2, LOT 14, BLK 3")
check(r and r["kind"] == "platted_lot" and r["subdivision"] == "Kingsland Estates Unit 2"
      and r["lot"] == "14" and r["block"] == "3",
      "a clean platted-lot string parses fully")
r = regex_parse("ABS 401 SURVEY J SMITH, 92.50 ACRES")
check(r and r["kind"] == "survey_tract" and r["abstract"] == "401"
      and r["stated_acres"] == 92.5,
      "a survey/abstract tract parses with acreage")
check(regex_parse("PT OF TR 7-B IRR SHAPE SEE VOL 812 PG 44") is None,
      "an ambiguous string is left for the model, not half-parsed")

# house styles learned from residue sampling (see the regex comments):
r = regex_parse("NATASCOSA COLONY FARMS LOT PT OF 14 & 15 86.07")   # Atascosa
check(r and r["kind"] == "platted_lot" and r["lot"] == "14"
      and r["partial_interest"] and r["stated_acres"] == 86.07,
      "Atascosa: LOT PT OF + trailing bare acreage, no ACRES keyword")
r = regex_parse("ABS AK0572 SURVEY 45 GB & CNG RR CO,ACRES 1.6")    # Blanco
check(r and r["kind"] == "survey_tract" and r["abstract"] == "572",
      "Blanco: two-letter abstract volume (AK0572)")
r = regex_parse("A-577 SUR-594  S A & M G RR, ACRES 35.04")         # Comal
check(r and r["kind"] == "survey_tract" and r["abstract"] == "577"
      and r["survey"] == "594",
      "Comal: dashed abstract id (A-577 SUR-594)")
r = regex_parse("S6072 - Forest Creek Ph 3 Revised")                # Williamson
check(r and r["kind"] == "plat_reference"
      and r["subdivision"] == "Forest Creek Ph 3 Revised" and r["lot"] is None,
      "Williamson: filing-id plat reference claims a subdivision, never a lot")
r = regex_parse("AW0556 - Stubblefield, W. Sur.")
check(r and r["kind"] == "survey_tract" and r["abstract"] == "556",
      "Williamson: filing-id survey reference")
r = regex_parse("A 100 OAKS SUBDIVISION LOT 4, 2.0 ACRES")
check(r and r["kind"] == "platted_lot" and r["subdivision"].startswith("A 100"),
      "a subdivision named like an abstract stays a platted lot")
r = regex_parse("ABC ACRES LOT 12, 1.5 ACRES")
check(r and "lot_range" not in r and r["stated_acres"] == 1.5,
      "the integer half of an acreage never joins a lot range")
r = regex_parse("G E CO 380 2.525")                                 # Gillespie
check(r and r["kind"] == "survey_tract" and r["survey"] == "380"
      and r["stated_acres"] == 2.525,
      "Gillespie: German Emigration Co grant with bare acreage")
r = regex_parse("ABS A0694 S B TURNER 19, -M/H ONLY HOMESITE-")
check(r and r["kind"] == "survey_tract" and r["survey"] == "19",
      "Gillespie: grantee name then bare survey number")
r = regex_parse("HI LINE POINT TR 4  7.800 AC")                     # Llano
check(r and r["kind"] == "platted_lot" and r["lot"] == "4"
      and r["subdivision"] == "Hi Line Point",
      "Llano: subdivision tract (TR) files like a lot")
check(regex_parse("PT OF TR 7-B IRR SHAPE SEE VOL 812 PG 44") is None,
      "an opening PT OF TR still goes to the model, not a fake subdivision")
r = regex_parse("LOT:  213  BLK:  LAKE RIDGE VILLAGE 1  0.5580 AC.")  # Guadalupe
check(r and r["subdivision"] == "Lake Ridge Village 1" and r["block"] is None,
      "Guadalupe no-ADDN: an empty BLK: never eats the subdivision name")
r = regex_parse("LOT:  PT OF 113, PT OF 114, PT OF 115 & PT OF 116   THE FALLS @ MARTINDALE  13.0830 AC.")
check(r and r["lot"] == "113" and r["partial_interest"]
      and r["subdivision"] == "The Falls @ Martindale",
      "Guadalupe no-ADDN: PT OF lots — lot is the number, not the word PT")
r = regex_parse("HILLSIDE ESTATES UNIT 2   LOT17  2.50 ACS")
check(r and r["lot"] == "17", "a glued LOT17 still parses")
r = regex_parse(".1040 AC OF OLT 61 DIVISION B")                    # Travis
check(r and r["lot"] == "OLT 61" and r["subdivision"] == "Division B"
      and r["stated_acres"] == 0.104 and r["partial_interest"],
      "Austin outlot: portion prefix, leading-dot acreage read as 0.104 not 1040")
r = regex_parse("K C OLT 55&56 DIV A SPILLAR & GREENWOOD ADDN")
check(r and r["lot_range"] == "OLT55&56"
      and r["subdivision"] == "Spillar & Greenwood Addn",
      "Austin outlot: range + trailing addition name")
from enrich_legal import _acres_of
check(_acres_of("ACR .522 OF OLT 61 DIVISION B") == 0.522,
      "keyword-first ACR with bare-point fraction")
check(_acres_of("KILGORE ACRES BLOCK 1 LOT 1; LABEL NTA1864810 ACRES 3.96") == 3.96,
      "a mobile-home label glued to digits is not a 1.8-million-acre lot")
check(_acres_of("LOT 1 * LESS N .005AC COLLINS WALTER PLACE") is None,
      "an acreage the deed SUBTRACTS is not the parcel's acreage")
check(_acres_of("LOT 2A-1 LESS .001AC RESUB OF LOT 2A") is None,
      "... including when it trails the lot id")
check(_acres_of("LOT 15 GLENLAKE PHS 1 & ABS 165 SUR 542 COLE J P ACR .004") is None,
      "a composite legal states components, not a total — so it states no acreage")
check(_acres_of("LOT 204A & .009 AC OF LOT 202 & 1.504 ACR OF LOT 203") is None,
      "... and several figures never silently become one")
check(_acres_of("HI LINE POINT TR 4  7.800 AC") == 7.8,
      "a single stated acreage still reads")
r = regex_parse("WHITE ROCK CONDOMINIUMS, UNIT 904, 20% COMMON AREA INTEREST")
check(r and r["kind"] == "condo_unit" and r["unit"] == "904"
      and r["subdivision"] == "White Rock Condominiums" and "partial_interest" not in r,
      "condo unit: complex + unit id; a common-area % is ownership, not a flag")
r = regex_parse("BAYSIDE TH HORSESHOE BAY 15060-1")
check(r and r["kind"] == "condo_unit" and r["unit"] == "15060-1",
      "townhome (TH) with a trailing unit id")
r = regex_parse("UNT 14 OWNERS CLUB AT BARTON CREEK CONDOMINIUM AMENDED")
check(r and r["kind"] == "condo_unit" and r["unit"] == "14",
      "Travis reversed UNT-first condo style")
# Yield must respect the Edwards zone: it CHANGES the lot rule in Hays and
# Medina, and a screen that omitted it reported more lots than the county
# allows — wrong in the flattering direction, on 179 leads.
_hays = next(c for c in SPEC["counties"] if c["name"] == "Hays")
from landspec import county_floor_detail as _cfd, Parcel as _CP
_f_in, _, _ = _cfd(_hays, _CP(county="Hays", gross_acres=40.0, over_edwards_recharge=True))
_f_out, _, _ = _cfd(_hays, _CP(county="Hays", gross_acres=40.0))
check(_f_in > _f_out and int(40 // _f_in) < int(40 // _f_out),
      f"Hays recharge floor ({_f_in}) yields fewer lots than non-recharge ({_f_out})")
# A reservoir band puts the septic permit with a river authority whose lot
# minimum can exceed the county's. Freestone is the state floor county-wide
# (1.0 on a well, 0.5 on public water); inside TRWD's 2,000 ft around
# Richland-Chambers the order says 2.0 and 1.0. The qualifier must fire on the
# band id and on nothing else — a parcel in a DIFFERENT band keeps the county
# figure, and an unqualified county rule still applies inside the band.
_fs = next(c for c in SPEC["counties"] if c["name"] == "Freestone")
_fb, _fb_src, _ = _cfd(_fs, _CP(county="Freestone", gross_acres=40.0, lake_band="TRWD_RICHLAND_CHAMBERS"))
_fo, _, _ = _cfd(_fs, _CP(county="Freestone", gross_acres=40.0))
_fx, _, _ = _cfd(_fs, _CP(county="Freestone", gross_acres=40.0, lake_band="TRWD_CEDAR_CREEK"))
check(_fb == 2.0 and _fo == 1.0 and _fx == 1.0,
      f"Freestone well floor: 2.0 in the Richland-Chambers band, 1.0 outside and in another band ({_fb}/{_fo}/{_fx})")
check("TRWD_RICHLAND_CHAMBERS" in _fb_src, f"the binding rule's label names the band ({_fb_src})")
_fbp, _, _ = _cfd(_fs, _CP(county="Freestone", gross_acres=40.0, water_strategy="public_water_ccn", lake_band="TRWD_RICHLAND_CHAMBERS"))
_fop, _, _ = _cfd(_fs, _CP(county="Freestone", gross_acres=40.0, water_strategy="public_water_ccn"))
check(_fbp == 1.0 and _fop == 0.5, f"Freestone public-water floor: 1.0 in the band, 0.5 outside ({_fbp}/{_fop})")
# Navarro's county-wide acre is NET of easements and water; the band's 2.0 is
# gross and stricter on wells, while the band's public-water 1.0 only ties.
_nv = next(c for c in SPEC["counties"] if c["name"] == "Navarro")
_nb, _, _ = _cfd(_nv, _CP(county="Navarro", gross_acres=40.0, lake_band="TRWD_RICHLAND_CHAMBERS"))
_no, _, _ = _cfd(_nv, _CP(county="Navarro", gross_acres=40.0))
check(_nb == 2.0 and _no == 1.0, f"Navarro well floor doubles inside the TRWD band ({_nb} vs {_no})")
# The overlay itself: a point on Richland-Chambers is in the band, downtown
# Dallas is in none, and every band with a read order carries both figures.
try:
    from landoverlay import Overlays as _LBO
    _lbo = _LBO()
    _rc = [h.get("BAND") for h in _lbo.hits(31.98, -96.12, "lake_bands")]
    _dl = [h.get("BAND") for h in _lbo.hits(32.78, -96.80, "lake_bands")]
    check(_rc == ["TRWD_RICHLAND_CHAMBERS"] and _dl == [],
          f"lake_bands overlay: Richland-Chambers point hits its band, Dallas hits none ({_rc}/{_dl})")
    _read = [f["properties"] for f in _lbo._layer("lake_bands")["features"] if str(f["properties"].get("STATUS")) == "order read"]
    check(len(_read) == 4 and all(p.get("WELL_AC") == 2.0 and p.get("PUBLIC_AC") == 1.0 for p in _read),
          "the four TRWD bands carry 2.0 / 1.0 from the read orders")
except FileNotFoundError:
    check(False, "lake_bands overlay present in data/overlays")

# ---- the intake passes: overlays, index, and the pure helpers ---------------
print("intake passes")
import importlib.util as _ilu
def _mod(name):
    spec = _ilu.spec_from_file_location(name, os.path.join(BULK, name + ".py"))
    m = _ilu.module_from_spec(spec); spec.loader.exec_module(m); return m
BULK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bulk")
from landoverlay import Overlays as _OVX, _in_geom as _ing, _bbox_ok as _bbo
_ovx = _OVX()
for _layer in ("ccn_water", "ccn_sewer", "cities", "lake_bands"):
    check(_layer in _ovx.layer_names(), f"overlay layer {_layer} present with a meta sidecar"
          and os.path.exists(os.path.join(_ovx.directory, _layer + ".meta.json")))
# The grid index must return exactly what the brute-force scan returns — it
# is a speed-up, never a different answer. Sampled on every layer at a spread
# of Texas points, including ones on cell boundaries.
_pts = [(31.98, -96.12), (32.7555, -97.3308), (30.659, -98.440), (29.99, -98.10), (31.7246, -96.1652),
        (33.0, -97.0), (32.0, -96.0), (26.2, -98.2), (35.2, -101.8), (31.85, -102.35)]
_agree = True
for _layer in _ovx.layer_names():
    feats = _ovx._layer(_layer).get("features", [])
    for la, lo in _pts:
        brute = [f.get("properties") or {} for f in feats
                 if f.get("geometry") and _bbo(lo, la, f.get("bbox")) and _ing(lo, la, f["geometry"])]
        if brute != _ovx.hits(la, lo, _layer):
            _agree = False
check(_agree, "overlay grid index agrees with the brute-force scan on every layer and point")
_fw = [h.get("NAME") for h in _ovx.hits(32.7555, -97.3308, "cities")]
check(_fw == ["Fort Worth"], f"cities overlay: downtown Fort Worth is inside Fort Worth ({_fw})")
check(not _ovx.hits(30.659, -98.440, "cities"), "cities overlay: Kingsland (unincorporated) is in no city")
_ff = [h.get("UTILITY") for h in _ovx.hits(31.7246, -96.1652, "ccn_water")]
check("CITY OF FAIRFIELD" in _ff, f"ccn_water overlay: Fairfield square is in the City of Fairfield water CCN ({_ff})")
_fs = [h.get("UTILITY") for h in _ovx.hits(31.7246, -96.1652, "ccn_sewer")]
check("CITY OF FAIRFIELD" in _fs, f"ccn_sewer overlay: and in its sewer CCN ({_fs})")
_hb = _mod("highway_bulk")
check(_hb.pretty("IH0045", "IH") == "IH 45" and _hb.pretty("US0084", "US") == "US 84" and _hb.pretty("SL0007", "SL") == "SL 7",
      "highway_bulk.pretty strips the zero padding TxDOT carries")
check("FM" not in _hb.HIGHWAY and "IH" in _hb.HIGHWAY and "RM" not in _hb.HIGHWAY,
      "highway classes exclude farm and ranch roads")
_cb = _mod("city_bulk")
_MI = 1609.344
check([round(_cb.etj_radius_m(p) / _MI, 3) for p in (0, 4999, 5000, 24999, 25000, 49999, 50000, 99999, 100000)]
      == [0.5, 0.5, 1.0, 1.0, 2.0, 2.0, 3.5, 3.5, 5.0],
      "city_bulk ETJ radius follows LGC 212.001 at every population step")
_sb = _mod("soil_bulk")
_g = _sb.parse_wkt("POLYGON ((-96.1 31.7, -96.0 31.7, -96.0 31.8, -96.1 31.8, -96.1 31.7))")
check(_g and _g["type"] == "Polygon" and _ing(-96.05, 31.75, _g) and not _ing(-96.2, 31.75, _g),
      "soil_bulk.parse_wkt: a POLYGON parses and contains its centre")
_gm = _sb.parse_wkt("MULTIPOLYGON (((0 0, 1 0, 1 1, 0 1, 0 0)), ((2 2, 3 2, 3 3, 2 3, 2 2), (2.2 2.2, 2.8 2.2, 2.8 2.8, 2.2 2.8, 2.2 2.2)))")
check(_gm and _gm["type"] == "MultiPolygon" and len(_gm["coordinates"]) == 2 and _ing(0.5, 0.5, _gm)
      and not _ing(2.5, 2.5, _gm) and _ing(2.1, 2.1, _gm),
      "soil_bulk.parse_wkt: a MULTIPOLYGON with a hole parses, and the hole excludes")
_pb = _mod("projects_bulk")
_lab = _pb.label({"HIGHWAY_NUMBER": "SH 114", "TYPE_OF_WORK": "Widen Non-Freeway", "PT_PHASE": "Construction begins within 4 years",
                  "PROJ_ESTMTD_LET_D": 1890777600000, "EST_CONSTRUCTION_COST": 48200000})
check(_lab.startswith("SH 114 · Widen Non-Freeway · Construction begins within 4 years · let 2029-") and _lab.endswith("$48.2M"),
      f"projects_bulk.label reads highway, work, phase, let month and cost ({_lab})")
_gb = _mod("growth_bulk")
check(_gb.growth_score(None, None) == 0 and _gb.growth_score(12.5, 10000) == 100 and 0 <= _gb.growth_score(3.0, 50) <= 100
      and _gb.growth_score(-5.0, None) == 0,
      "growth_bulk.growth_score is bounded 0-100 and floors negative growth at zero")
r = regex_parse("KINGSLAND ESTATES CONDO PHASE 2, LOT 14, BLK 3")
check(r and r["kind"] == "platted_lot",
      "a lot-anchored parse always beats the condo fallback")
check(bool(_OWNER_AMBIG.search("ESTATE OF R GARCIA, HEIRS UNKNOWN")),
      "estate/heirs names route to classification (feeds SENSITIVE quarantine)")
check(not _OWNER_AMBIG.search("SMITH JOHN"),
      "a plain personal name costs no model call")

# ---- lead exports -----------------------------------------------------------
print()
print("export_leads")
from export_leads import (feature as lead_feature, manifest_entry as lead_manifest,
                          slug as lead_slug)

_t = {"apn": "X-1", "acres": 5.06, "value_ratio": 0.31, "area_value_pct": 0.92,
      "local_comps": 44, "vpa": 4301, "land_value": 21763, "play": "conforming_lot",
      "by_right_lots": 0, "assessed_basis_per_lot": None, "ag_suspect": True,
      "value_basis": "assessed_land", "subdivision": "Oak Hills", "lat": 29.9, "lon": -98.7}
_f = lead_feature(_t, 3)
check(_f["properties"]["score"] == 69.0, "the map score IS the discount")
check(_f["properties"]["play"].startswith("conforming"), "the play is spelled out, not coded")
check("AG-VALUED?" in _f["properties"]["flags"], "honesty flags travel onto the map")
_fz = lead_feature({**_t, "edwards_recharge": True}, 1)
check("Edwards recharge zone" in _fz["properties"]["flags"],
      "the map says WHY a recharge parcel's lot count is lower")
check("owner" not in json.dumps(_f).lower(), "owner names never enter the export")
check(lead_feature({**_t, "lat": None}, 1) is None, "a lead without a point stays off the map")

# WHAT A PUBLIC SUPPLY BUYS — three outcomes, and the difference between them
# is the whole point. Most of Texas runs 30 TAC 285.4, where a main halves the
# floor and doubles the lots. Parker writes ONE number attached to the sewer
# side ("all subdivision lots that are un-sewered shall contain a minimum of
# 1 acre"), so the main buys nothing — and a row repeating the same lot count
# with no explanation reads like a rendering bug instead of a finding.
_pw_gain = lead_feature({**_t, "by_right_lots": 5,
                         "public_water_lots": 10, "public_water_min_ac": 0.5}, 1)
check("10 lots if on a public supply" in _pw_gain["properties"]["if_public_water"],
      "where a public supply doubles the yield, the map says so")
_pw_same = lead_feature({**_t, "by_right_lots": 7,
                         "public_water_lots": 7, "public_water_min_ac": 1.0}, 1)
check("no gain from a public supply" in _pw_same["properties"]["if_public_water"]
      and "regardless of water source" in _pw_same["properties"]["if_public_water"],
      "where the county sets one minimum for both, the row says the main buys "
      "nothing — not the same number twice with no reason")
# Zero is an ANSWER: the county's public-water minimum exceeds the tract. The
# old truthiness test dropped this row, which renders as "no such rule".
_pw_zero = lead_feature({**_t, "by_right_lots": 1,
                         "public_water_lots": 0, "public_water_min_ac": 10.0}, 1)
check(_pw_zero["properties"]["if_public_water"] is not None
      and _pw_zero["properties"]["if_public_water"].startswith("0 lots"),
      "zero lots on a public supply is a measurement, not a missing rule")
# feature() drops None-valued props entirely, so "no such rule" is an ABSENT
# key — which is what the popup renderer treats as "make no claim".
check("if_public_water" not in lead_feature(_t, 1)["properties"],
      "...and a county with no public-water rule at all still says nothing")

# WHERE THE COUNTY'S ACRE IS NOT THE DEED'S ACRE. Three of the counties read so
# far set their floor on net land while this platform divides gross, and the
# overstatement was real and invisible. It is still not modelled — no
# per-parcel road-and-easement area exists to net with — but it is now stated
# on the rows where it applies.
_net = lead_feature({**_t, "floor_measured_on": "net_of_easements"}, 1)["properties"]
check("runs high" in _net["yield_basis"] and "NET of roads" in _net["yield_basis"],
      "a county that measures net of roads and easements says the lot count "
      "runs high — the direction of the error, not just its existence")
_dev = lead_feature({**_t, "floor_measured_on": "net_developable"}, 1)["properties"]
check("steep ground" in _dev["yield_basis"],
      "...and net_developable names what IT excludes, since the exclusions "
      "differ by county and so does how much land they cost")
# THE STATE FLOOR IS AN ANSWER WHERE THE COUNTY IS SILENT. 216 counties had no
# county rule read, and every one of their leads reported "yield unverified"
# while 30 TAC 285.4 bound them the whole time. The bound is real: a county may
# be stricter, never looser. What it must never do is masquerade as the rule.
_ceil = lead_feature({**_t, "by_right_lots": None, "play": "ceiling_only",
                      "ceiling_lots": 8, "state_floor_ac": 1.0}, 1)["properties"]
check("at most 8 lots" in _ceil["ceiling"] and "285.4" in _ceil["ceiling"],
      "an unread county still reports the state-law ceiling and cites it")
check("stricter" in _ceil["ceiling"] and "never looser" in _ceil["ceiling"],
      "...and says which way the number can move, since a ceiling read as an "
      "estimate is worse than no number")
check("lots" not in _ceil,
      "...while 'lots' stays absent — that field means the COUNTY rule's answer, "
      "and filling it with the state bound is how a ceiling gets underwritten")
check(_ceil["play"] == "state-floor ceiling — county unread",
      "...and the play names the gap rather than reading 'subdivide by right'")
_ruled = lead_feature({**_t, "ceiling_lots": 8, "state_floor_ac": 1.0}, 1)["properties"]
check("ceiling" not in _ruled,
      "once the county IS read the ceiling row disappears — two lot counts on "
      "one popup is an invitation to quote the larger one")

_uos = lead_feature({**_t, "floor_measured_on": "net_useable_open_space"}, 1)["properties"]
check("pond" in _uos["yield_basis"] and "runs high" in _uos["yield_basis"],
      "Kaufman's basis names the ponds, because a pond is a physical exclusion "
      "the two easement-shaped bases do not cover")
_eaw = lead_feature({**_t, "floor_measured_on": "net_of_easements_and_water"}, 1)["properties"]
check("water features" in _eaw["yield_basis"] and "roads" in _eaw["yield_basis"]
      and "runs high" in _eaw["yield_basis"],
      "the easements-and-water basis names its exclusion CATEGORIES, not one "
      "county's nouns — it is shared by Navarro ('creek beds and bodies of "
      "water') and Wharton ('ponds, or lakes'), and enumerating either "
      "county's list put the wrong words on the other's leads")
# Denton is the one net county the engine already half-models: yield_bound
# nets the flood share out of the divisor, and Denton nets the SFHA out of its
# acre. Its basis line has to say which half is covered, or a good number reads
# as badly as the ones that are not covered at all.
_efp = lead_feature({**_t, "floor_measured_on": "net_of_easements_and_floodplain"}, 1)["properties"]
check("flood share IS netted out" in _efp["yield_basis"]
      and "slightly high" in _efp["yield_basis"],
      "Denton's basis says the flood half is already modelled and only the "
      "easements are not — 'runs high' alone would undersell a better number")
# A LITERAL SPACE IS NOT A LEGAL URL PATH CHARACTER, and the map fetches
# `${ds.key}.geojson`. export_scored has slugified since it was written; the
# three lead exporters used .lower() alone, so 27 of 253 counties shipped as
# "leads_tom green.geojson" under a manifest key with a space in it. Browsers
# paper over that; static hosts and CDNs are not obliged to.
check(lead_slug("Tom Green") == "tom_green" and lead_slug("Fort Bend") == "fort_bend",
      "a two-word county slugs to one underscore-joined token, matching what "
      "export_scored has always produced")
check(" " not in lead_slug("Deaf Smith") and lead_slug("Llano") == "llano",
      "...and a one-word county is unchanged, so no existing filename moves "
      "that did not have to")
from export_leads import merge_manifest as _mm                          # noqa: E402
_stale = [{"key": "leads_tom green", "county": "Tom Green", "strategy": "leads"},
          {"key": "leads_van zandt", "county": "Van Zandt", "strategy": "leads"}]
_fresh = [{"key": "leads_tom_green", "county": "Tom Green", "strategy": "leads"}]
_keys = {e["key"] for e in _mm(_stale, _fresh)}
check("leads_tom green" not in _keys and "leads_tom_green" in _keys,
      "merging a slugged entry drops its pre-slug twin — leaving both shows "
      "the county twice in the dropdown, once working and once 404ing")
check("leads_van zandt" in _keys,
      "...but a space-keyed county with NO slugged twin yet is kept, so the "
      "cleanup cannot make a county disappear from the product")

check(lead_manifest("Tom Green", {}, 1)["key"] == "leads_tom_green",
      "...and the manifest key the map fetches by is slugged too — renaming "
      "the file alone would just move the broken link")

# EVERY measured_on IN THE SPEC MUST HAVE BASIS TEXT. An unknown key returns
# None from _basis_note, the popup drops a None row, and the lead then renders
# exactly like a gross-measured one — so a county that nets its acre silently
# loses the warning that its lot count runs high. Williamson
# (net_excluding_creeks_and_row) and Llano (net_of_easements_and_roadways) were
# missing for as long as the table existed, and nothing failed.
import yaml as _y                                                     # noqa: E402
from export_leads import _BASIS_TEXT as _BT                           # noqa: E402
_spec_path = os.path.join(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))), "county_rules.yaml")
_used = {}
for _c in _y.safe_load(open(_spec_path, encoding="utf-8"))["counties"]:
    for _r in _c.get("lot_size_rules") or []:
        _b = _r.get("measured_on")
        if _b and _b != "gross":
            _used.setdefault(_b, set()).add(_c["name"])
_orphan = {b: sorted(v) for b, v in _used.items() if b not in _BT}
check(not _orphan,
      f"every measured_on in county_rules.yaml has basis text (orphaned: "
      f"{_orphan}) — a missing key is not a missing row, it is a NET county "
      f"rendering as a gross one")

# A public-water figure the STATE supplies is not one the county has agreed to.
# Hill is the only lot rule in the whole spec sourced to state_rule: its well
# row comes from Prairielands' two-acre minimum tract, but the county publishes
# nothing, so the alternative row is 285.4's half acre — four times the lots of
# the scored row, on nothing the county has written.
_sf = lead_feature({**_t, "public_water_lots": 12, "public_water_min_ac": 0.5,
                    "public_water_from_state_floor": True}, 1)["properties"]
check("STATE floor" in _sf["if_public_water"]
      and "only get stricter" in _sf["if_public_water"],
      "a public-water row resting on the state floor says so, and says which "
      "way it can move once the county's order is read")
_co = lead_feature({**_t, "public_water_lots": 12, "public_water_min_ac": 0.5}, 1)["properties"]
check("STATE floor" not in _co["if_public_water"],
      "...and a row backed by an actual county rule carries no such caveat — "
      "the qualifier has to mean something where it appears")

_dfp = lead_feature({**_t, "floor_measured_on":
                     "net_of_drainage_easements_and_floodplain"}, 1)["properties"]
check("drainage easements and floodplain" in _dfp["yield_basis"]
      and "rights of way" not in _dfp["yield_basis"],
      "Fannin's basis is Denton's minus the rights of way, and says so — "
      "naming an exclusion the county does not make overstates its acre")

# Jefferson's carve-out is a SINGLE category — public right of way — where
# net_of_roadways also takes private roadway and shared-driveway easements.
# Reusing that key would have told the reader Jefferson shrinks its acre more
# than it does, which is the same failure the Wharton/Navarro split avoided in
# the other direction.
_pro = lead_feature({**_t, "floor_measured_on": "net_of_public_row"}, 1)["properties"]
check("public right of way" in _pro["yield_basis"]
      and "every other easement still counts" in _pro["yield_basis"],
      "the public-ROW basis names its one exclusion AND says what still counts "
      "— a net basis that lists only what it drops reads as broader than it is")
_row = lead_feature({**_t, "floor_measured_on": "net_of_roadways"}, 1)["properties"]
check(_pro["yield_basis"] != _row["yield_basis"],
      "...and it is not net_of_roadways: that key covers private roadway and "
      "shared-driveway easements, which Jefferson's clause does not mention")

# Hunt's basis is the first that says NET without saying net of WHAT — the
# county defers the exclusions to its OSSF rules instead of listing them. The
# row has to convey both halves: that the acre shrinks, and that this file
# cannot say by how much. Naming exclusions here would invent them.
_uo = lead_feature({**_t, "floor_measured_on": "net_useable_for_ossf"}, 1)["properties"]
check("USEABLE" in _uo["yield_basis"] and "cross-reference" in _uo["yield_basis"]
      and "runs high" in _uo["yield_basis"],
      "an undefined net basis says it is net, says the exclusions are by "
      "cross-reference, and still warns the count runs high")
check("water features" not in _uo["yield_basis"] and "steep" not in _uo["yield_basis"],
      "...and it does NOT borrow net_developable's water-and-slope exclusions, "
      "which Hunt never mentions")

# Grimes excludes STRUCTURES from the minimum area, which no other county does,
# and floodplain, which Kaufman's otherwise-similar "useable open space" key
# expressly counts. Borrowing either neighbouring key would understate the
# exclusions on the county where they bite hardest.
_gr = lead_feature({**_t, "floor_measured_on":
                    "net_of_easements_water_structures_and_floodplain"}, 1)["properties"]
check("STRUCTURES" in _gr["yield_basis"] and "floodplain" in _gr["yield_basis"]
      and "runs high" in _gr["yield_basis"],
      "the broadest exclusion list names the two exclusions that make it "
      "broadest — structures and floodplain — rather than trailing off")
_ko = lead_feature({**_t, "floor_measured_on": "net_useable_open_space"}, 1)["properties"]
check(_gr["yield_basis"] != _ko["yield_basis"],
      "...and it is not Kaufman's useable-open-space key, which counts "
      "floodplain toward the acre where Grimes excludes it")

# Wood is the pair to Hunt: both say "useable", but Hunt leaves the exclusions to
# cross-reference and Wood enumerates them. The row has to say the definition
# EXISTS, or a reader cannot tell the two situations apart.
_wd = lead_feature({**_t, "floor_measured_on":
                    "net_useable_for_septic_defined"}, 1)["properties"]
check("defines it" in _wd["yield_basis"] and "BUILDING SETBACKS" in _wd["yield_basis"],
      "a DEFINED useable basis says so and names the exclusion no other county "
      "makes — the setback strip runs every lot's whole perimeter")
_hu = lead_feature({**_t, "floor_measured_on": "net_useable_for_ossf"}, 1)["properties"]
check(_wd["yield_basis"] != _hu["yield_basis"],
      "...and it is not Hunt's undefined useable basis: one county listed its "
      "exclusions and the other did not, and the rows must not read alike")

# Titus sits between Grimes and Navarro/Wharton: it excludes water AND flood AND
# easements, but no structures and no flag-pole strips. Both neighbouring keys
# are wrong in opposite directions, so the row has to carry flood and water
# together and say which half is already in the divisor.
_ti = lead_feature({**_t, "floor_measured_on":
                    "net_usable_less_water_flood_and_easements"}, 1)["properties"]
check("flood areas" in _ti["yield_basis"] and "pools" in _ti["yield_basis"]
      and "flood share IS netted out" in _ti["yield_basis"],
      "Titus's usable acre names flood areas and pools, and says the flood "
      "share is already out of the divisor while the rest is not")
check(_ti["yield_basis"] != _gr["yield_basis"],
      "...and it is not Grimes's broadest list, which also takes structures "
      "and flag-pole strips that Titus's order never mentions")
_nw = lead_feature({**_t, "floor_measured_on": "net_of_easements_and_water"}, 1)["properties"]
check(_ti["yield_basis"] != _nw["yield_basis"]
      and "flood" not in _nw["yield_basis"],
      "...nor the easements-and-water key, which stops short of floodplain "
      "where Titus's order excludes it by name")

# Matagorda names the FLOODWAY, which is the channel rather than the wider
# 100-year floodplain every other flood-aware key here names. The row has to
# carry that distinction or a reader will assume the floodplain came out too.
_mg = lead_feature({**_t, "floor_measured_on":
                    "net_useable_less_easements_row_and_floodways"}, 1)["properties"]
check("FLOODWAYS" in _mg["yield_basis"] and "not the wider" in _mg["yield_basis"],
      "Matagorda's useable surface names floodways and says explicitly that "
      "the wider 100-year floodplain is NOT what came out")
check(_mg["yield_basis"] != _ti["yield_basis"],
      "...and it is not Titus's usable acre, which excludes flood areas and "
      "standing water that Matagorda's list never mentions")
_es = lead_feature({**_t, "floor_measured_on": "net_of_easements"}, 1)["properties"]
check(_mg["yield_basis"] != _es["yield_basis"]
      and "flood" not in _es["yield_basis"],
      "...nor the plain easements key, which drops the floodway exclusion "
      "Matagorda actually makes")

# Franklin's 2026 order defines "usable area" by three exclusions — water
# features, easements carrying a 285.91(10) separation distance, and seep
# slopes — and none of them is a floodplain, so the row must say seeps and
# must not be mistaken for the flood-aware usable keys.
_fk = lead_feature({**_t, "floor_measured_on":
                    "usable_less_water_features_setback_easements_and_seeps"}, 1)["properties"]
check("seeps" in _fk["yield_basis"] and "285.91(10)" in _fk["yield_basis"],
      "Franklin's usable acre names seep slopes and the 285.91(10) "
      "separation-distance easements the order actually excludes")
check(_fk["yield_basis"] != _ti["yield_basis"] and "flood" not in _fk["yield_basis"],
      "...and it is not Titus's usable acre: Franklin's order never nets "
      "floodplain, so the row must not claim a flood share came out")
_uo = lead_feature({**_t, "floor_measured_on": "net_useable_for_ossf"}, 1)["properties"]
check(_fk["yield_basis"] != _uo["yield_basis"],
      "...nor the cross-referenced useable-for-OSSF key, whose exclusions "
      "are unlisted where Franklin's are spelled out")

# Rockwall's 2024 amendment excludes right-of-way, drainage easements, utility
# easements AND floodplain area from the 1.5-acre minimum; the row must name
# the utility easement and claim the flood share, and differ from the older
# easements-and-floodplain key that says nothing about utility easements.
_rk = lead_feature({**_t, "floor_measured_on":
                    "net_of_row_easements_and_floodplain"}, 1)["properties"]
check("utility" in _rk["yield_basis"] and "IS netted out" in _rk["yield_basis"],
      "Rockwall's usable acre names utility easements and claims the flood share")
_ef = lead_feature({**_t, "floor_measured_on": "net_of_easements_and_floodplain"}, 1)["properties"]
check(_rk["yield_basis"] != _ef["yield_basis"],
      "...and it is not the older easements-and-floodplain key")
# Edwards excludes the floodway only — the channel, not the 100-year floodplain
# and not easements — so the row must say so and must not read as a flood-
# plain or easement exclusion.
_ew = lead_feature({**_t, "floor_measured_on": "net_of_floodway"}, 1)["properties"]
check("FLOODWAY" in _ew["yield_basis"] and "not the wider" in _ew["yield_basis"]
      and "not easements" in _ew["yield_basis"],
      "Edwards' floodway-only exclusion says channel only, not floodplain, not easements")
check(_ew["yield_basis"] != _mg["yield_basis"],
      "...and it is not Matagorda's useable surface, which also drops easements and ROW")

_drn = lead_feature({**_t, "floor_measured_on": "net_of_drainage_easements"}, 1)["properties"]
check("drainage easements" in _drn["yield_basis"]
      and "roads" not in _drn["yield_basis"],
      "Brazos's basis names drainage easements and NOT roads — it excludes "
      "only the former, and net_of_easements would credit it with more")

_row = lead_feature({**_t, "floor_measured_on": "net_of_roadways"}, 1)["properties"]
check("other easements still count" in _row["yield_basis"],
      "Tom Green's basis says what its acre does NOT exclude — its floor is "
      "the state's, so the narrower netting is the entire county-specific part")
check(len({_row["yield_basis"], _efp["yield_basis"], _eaw["yield_basis"],
           _uos["yield_basis"], _net["yield_basis"], _dev["yield_basis"]}) == 6,
      "...and all six net bases stay distinct")
check(len({_efp["yield_basis"], _eaw["yield_basis"], _uos["yield_basis"],
           _net["yield_basis"], _dev["yield_basis"]}) == 5,
      "...and all five net bases stay distinct")
check(len({_eaw["yield_basis"], _uos["yield_basis"], _net["yield_basis"],
           _dev["yield_basis"]}) == 4,
      "...and all four net bases stay distinct — the popup prints these words, "
      "so a shared string would put one county's term in another's mouth")
check(_uos["yield_basis"] != _net["yield_basis"] != _dev["yield_basis"],
      "...and the three net bases stay distinct — collapsing them would print "
      "the wrong exclusions on the county whose acre shrinks the most")
check("yield_basis" not in lead_feature({**_t, "floor_measured_on": "gross"}, 1)["properties"]
      and "yield_basis" not in lead_feature(_t, 1)["properties"],
      "a gross-measured county gets NO row at all — annotating every parcel "
      "with 'measured normally' teaches people to skip the line that matters")

_scr = {"_spec_verified": False, "_value_basis": "market_total_improvement_blind",
        "_excluded": {"encumbered_by_legal": 100, "token_value": 5}}
_m = lead_manifest("Testville", _scr, 7)
check(_m["provisional"] is True and "not yet verified" in _m["note"], "unverified county says so in the note")
check("improvement" in _m["note"] or "houses" in _m["note"], "improvement-blind basis carries its caveat")
check(_m["excluded"][0]["reason"] == "encumbered_by_legal", "the exclusion ledger rides along")
# the map slider's range is the screen's band, converted — not a constant.
# Hardcoded 45–95 lied the moment anyone ran --ratio-max, hiding real leads.
_mb = lead_manifest("T", {"_params": {"ratio_max": 0.70, "ratio_floor": 0.05}}, 5)
check(_mb["score_min"] == 30.0 and _mb["score_max"] == 95.0,
      "a widened ratio_max widens the slider instead of hiding leads below it")
_md = lead_manifest("T", {"_params": {"ratio_max": 0.55, "ratio_floor": 0.05}}, 5)
check(_md["score_min"] == 45.0 and _md["score_max"] == 95.0,
      "the default band still reads 45–95")
check(lead_manifest("T", {}, 5)["score_min"] == 45.0,
      "a pre-existing screen file with no params falls back, it does not crash")
# and the band must agree with what feature() actually emits
_edge = lead_feature({**_t, "value_ratio": 0.70}, 1)
check(_edge["properties"]["score"] == 30.0,
      "score is the discount, so the manifest bound and the feature agree")

_v = {"verdict": "BLOCKED", "blocked_by": [{"gate": "TRAVIS_AQUIFER_LOT_FLOOR", "why": "needs >= 5.0 ac/lot"}],
      "unknown_gates": ["NO_LEGAL_ACCESS"], "gcd": "BARTON SPRINGS/EDWARDS AQUIFER CONSERVATION DISTRICT"}
_fv = lead_feature(_t, 1, _v)
check(_fv["properties"]["vet"] == "BLOCKED" and "5.0 ac/lot" in _fv["properties"]["vet_why"],
      "a blocked vet rides onto the map with its reason")
check("unchecked" in _fv["properties"]["vet_pending"],
      "CLEAR-so-far is labeled as pending, not silently clear")
_ft = lead_feature(_t, 1, {**_v, "slope_pct": 21.3, "terrain": "steep"})
check(_ft["properties"]["terrain"] == "21% slope — steep (earthwork)",
      "steep ground says so, and flags the earthwork cost")
_ft = lead_feature(_t, 1, {**_v, "slope_pct": 2.1, "terrain": "flat"})
check(_ft["properties"]["terrain"] == "2% slope — flat",
      "flat ground carries no earthwork warning")
check(lead_feature(_t, 1, _v)["properties"].get("terrain") is None,
      "unsampled slope claims nothing")
_ff = lead_feature(_t, 1, {**_v, "sfha_fraction": 0.42})
check(_ff["properties"]["flood"] == "42% in FEMA floodplain",
      "a measured floodplain share reaches the popup")
check(lead_feature(_t, 1, _v)["properties"].get("flood") is None,
      "an unmapped parcel shows no flood figure — absence is not dry")

# Road proximity is a doubt-adder, never a clearance: it can say a parcel is
# probably landlocked, it can never say a parcel has legal access, and the
# popup text has to be readable as exactly that.
_fa = lead_feature(_t, 1, {**_v, "nearest_road_m": 2867.0})
check(_fa["properties"]["access"] == "2.9 km to nearest mapped road — access unverified",
      "a far-from-road lead says how far, in km, and that access is unverified")
check(lead_feature(_t, 1, {**_v, "nearest_road_m": 80.0})["properties"].get("access") is None,
      "a lead on a road claims nothing — being near a road is not access")
check(lead_feature(_t, 1, _v)["properties"].get("access") is None,
      "an unmeasured parcel shows no access row — absence is not landlocked")
check(lead_feature(_t, 1, {**_v, "nearest_road_m": 400.0})["properties"].get("access") is None
      and lead_feature(_t, 1, {**_v, "nearest_road_m": 401.0})["properties"].get("access"),
      "the 400 m threshold is exclusive, and the boundary is exercised")
# Measured frontage outranks proximity in the one access row: a boundary walked
# against the centrelines answers the same question better than a centroid
# distance, and printing both invites averaging two answers.
_fr = lead_feature(_t, 1, {**_v, "road_frontage_ft": 559.7, "nearest_road_m": 2900})
check(_fr["properties"]["access"] == "560 ft on a mapped road — legal access still unverified",
      "measured frontage is what the popup shows, and it still refuses to call access verified")
check(lead_feature(_t, 1, {**_v, "nearest_road_m": 2900})["properties"]["access"]
      .startswith("2.9 km"),
      "with no frontage measured the popup falls back to the distance")

# ---- a subdivision map must not carry parcels that cannot be subdivided -----
# 97% of the published Travis "develop and sell lots" dataset yielded ZERO
# conforming lots: 486 of 500 parcels, median 0.19 acres, against a 1.0-acre
# state floor and a 5.0-acre county floor. The strategy's whole premise is
# creating lots, and this had never been checked.
from landspec import yield_bound as _yb2                             # noqa: E402
_LL = next(c for c in SPEC["counties"] if c["name"] == "Llano")
_TVS = next(c for c in SPEC["counties"] if c["name"] == "Travis")
check(_yb2(SPEC, _TVS, s2d.build_parcel(
    {"county": "Travis", "apn": "T-S", "gross_acres": 0.19}))["underwritable_lots"] == 0,
      "a 0.19-acre Travis parcel yields no conforming lot — a measured zero")
check(_yb2(SPEC, _LL, s2d.build_parcel(
    {"county": "Llano", "apn": "L-1", "gross_acres": 40.0}))["underwritable_lots"] > 0,
      "a 40-acre Llano tract still yields lots — the filter is not indiscriminate")
# UNKNOWN must not be treated as zero: yield_bound returns None wherever the
# county floor is unverified, and excluding those would silently empty a
# provisional county. Absence of a floor is not a finding of no yield.
_unknown = _yb2(SPEC, {"name": "X", "lot_size_rules": [], "completeness": {}},
                s2d.build_parcel({"county": "X", "apn": "X-1", "gross_acres": 40.0}))
check(_unknown["underwritable_lots"] is None,
      "an unverified county floor yields UNKNOWN, not zero — the exporter drops "
      "only a measured zero")

# ---- the bulk scorer must know WHERE the parcel is --------------------------
# build_parcel never set over_trinity_or_edwards, and a defaulted False is not
# neutral: Travis's 5-acre well floor keys on it, so the gate was switched OFF
# for every parcel the bulk path ever scored. It published 500 quarter-acre
# Austin lots as "develop and sell lots" — invisible until the acreage was
# corrected and they stopped looking like 2-acre tracts.
_TRV = next(c for c in SPEC["counties"] if c["name"] == "Travis")
_trow = {"county": "Travis", "apn": "T-AQ", "gross_acres": 0.32,
         "lat": 30.3, "lon": -97.8, "owner_name": "SOMEONE", "land_value": 90000}


from landspec import run_gates as _rg                                 # noqa: E402


def _travis_blocked(**extra):
    _p = s2d.build_parcel({**_trow, **extra})
    return [g.gate_id for g in _rg(SPEC, _TRV, _p) if not g.passed]


check("TRAVIS_AQUIFER_LOT_FLOOR" in _travis_blocked(over_trinity_or_edwards=True),
      "a quarter-acre Travis parcel over the aquifer is blocked by the 5-acre well floor")
check("TRAVIS_AQUIFER_LOT_FLOOR" not in _travis_blocked(over_trinity_or_edwards=False),
      "off the aquifer the floor correctly does not apply")
check(s2d.build_parcel(_trow).over_trinity_or_edwards is False,
      "an unsupplied flag still reads False — the caller, not build_parcel, is "
      "responsible for supplying the real answer from the polygons")
check(s2d.build_parcel({**_trow, "over_edwards_recharge": True}).over_edwards_recharge,
      "the Edwards recharge qualifier reaches the engine too")

# ---- StratMap does not use one coordinate system ----------------------------
# 51 of Texas's 253 counties arrive in Web Mercator metres rather than WGS84
# degrees. Nothing downstream rejects a "latitude" of 3,334,134 — the value
# screen's 0.02-degree neighbourhood grid simply never reaches its 8-comp
# minimum, so those counties returned ZERO leads instead of an error. Karnes and
# DeWitt, both core Eagle Ford, were among them.
from landingest import normalise_lonlat as _nll, looks_projected as _lp
_klon, _klat = _nll(-10929046.202, 3334134.843)      # Karnes, as stored
check(abs(_klon - -98.1773) < 0.01 and abs(_klat - 28.6733) < 0.01,
      f"Web Mercator reprojects to the real Karnes County ({_klon:.4f}, {_klat:.4f})")
check(_nll(-98.1, 28.9) == (-98.1, 28.9),
      "a coordinate already in degrees is returned untouched")
check(_nll(1e12, 1e12) == (None, None),
      "a coordinate that is not degrees even after reprojection is REFUSED, "
      "not passed on as something nothing can use")
check(_nll(None, None) == (None, None), "absent coordinates stay absent")
check(_lp(-10929046.202, 3334134.843) and not _lp(-98.1, 28.9),
      "detection is by range — no Texas parcel has a latitude of three million, "
      "whatever a projection file claims")

# ---- StratMap's Travis acreage was in the wrong unit ------------------------
# Every Travis parcel read 10.76x too large, and the constant names the bug:
# ft2/acre over m2/acre. Verified against the county's own tcad_acres on 1,106
# leads (median ratio 10.7661 vs a constant of 10.7639) and against pulled
# parcel geometry (agrees with tcad_acres to 1.003x).
from landingest import stratmap_acres as _sa, STRATMAP_ACRE_FIX as _SAF
check(abs(_SAF["Travis"] - 43560.0 / 4046.8564224) < 1e-9,
      "the Travis constant IS square-feet-per-acre over square-metres-per-acre")
check(_sa("Travis", 2.570) == 0.239,
      "a Travis parcel stated at 2.570 ac corrects to 0.239 — what TCAD says it is")
check(_sa("Llano", 10.0) == 10.0 and _sa("Williamson", 3.5) == 3.5,
      "no other county is touched — Williamson's stated acreage matched its own "
      "geometry to 0.12% and needs no correction")
check(_sa("Travis", None) is None,
      "absent acreage stays absent — the fix never invents a number")
_tv = os.path.abspath(os.path.join(os.path.dirname(__file__),
                                   "..", "..", "cad_local", "Travis.json"))
if os.path.exists(_tv):
    # Streamed, never loaded whole: Travis is 380,000 records and loading it
    # as one dict took this suite to 10 GB, where the memory cgroup killed
    # it on 2026-09-16 while the intake chain was running beside it.
    _corrected, _acres = False, []
    for _k, _r in lcl._cadio().iter_records(_tv):     # gzipped at rest once its passes finish; cadio sniffs
        if _k == "_area_unit_corrected":
            _corrected = bool(_r)
        elif isinstance(_r, dict) and _r.get("parcel.gross_acres"):
            _acres.append(_r["parcel.gross_acres"])
    check(_corrected,
          "the stored Travis file records that it was corrected, so a re-run cannot double-apply")
    _acres.sort()
    _med = _acres[len(_acres) // 2]
    check(_med < 0.5,
          f"Travis, the most urban county in the set, has a sub-half-acre median "
          f"parcel like its urban peers ({_med} ac; Williamson 0.187, Hays 0.236)")

# Distance alone still does not un-starve the gate — only a walked boundary
# does. NO_LEGAL_ACCESS left the always-starved set on 2026-08-27 and is now
# starved PER PARCEL, exactly like the flood gate.
from platform_vet_shim import INPUT_STARVED as _STARVED_ACCESS   # noqa: E402
from platform_vet_shim import ACCESS_GATE as _AG                 # noqa: E402
check(_AG not in _STARVED_ACCESS,
      "NO_LEGAL_ACCESS is no longer starved globally — measured frontage is a real input")
check("COMAL_ACCESS_FROM_MAINTAINED_ROAD" in _STARVED_ACCESS,
      "county-maintained-road remains starved always — no layer here answers it")
# the label must come from the engine's own bands, or the map and the cost
# model can disagree about the same parcel
from landscore import _terrain_class
check(_terrain_class(2.9) == "flat" and _terrain_class(9.0) == "hilly"
      and _terrain_class(21.3) == "steep",
      "terrain labels are landscore's bands, not a second copy")

# A gate starved because its SOURCE went dark is not the same unchecked as one
# that never had an input, and the difference has to survive to the popup: 188
# Hays leads were blocked on HTGCD's moratorium until its page went behind a
# challenge, and they must not quietly become ordinary clear leads.
_fs = lead_feature(_t, 1, {**_v, "stale_reads": [
    "Hays Trinity Groundwater Conservation District permit status not "
    "confirmed for 36d (was refusing new permits when last seen)"]})
check("36d" in _fs["properties"]["stale"]
      and "refusing new permits" in _fs["properties"]["stale"],
      "a lead whose live source went dark says so, with the last reading and its age")
check(lead_feature(_t, 1, _v)["properties"].get("stale") is None,
      "a lead with no stale reading carries no stale row")

# Oil & gas. A well is a SURFACE fact — a pad, a tank battery, a lease road —
# and says nothing about whether the mineral estate was severed, which lives in
# deed records no map layer reads. The popup must never imply otherwise.
_won = lead_feature(_t, 1, {**_v, "wells_on_site": 2, "wells_live_on_site": 1})
check("2 well(s) on the parcel" in _won["properties"]["wells"]
      and "1 still active" in _won["properties"]["wells"]
      and "not a minerals answer" in _won["properties"]["wells"],
      "a well ON the parcel is reported with how many are still active")
_wnear = lead_feature(_t, 1, {**_v, "nearest_well_m": 196.0,
                              "nearest_well_status": "Plugged Oil Well"})
check("plugged oil well 196 m away" in _wnear["properties"]["wells"],
      "a nearby well keeps its STATUS — plugged is not producing")
check(lead_feature(_t, 1, {**_v, "nearest_well_m": 900.0})["properties"].get("wells") is None,
      "a well 900 m off is the neighbourhood's, not the parcel's — no row")
check(lead_feature(_t, 1, _v)["properties"].get("wells") is None,
      "an unchecked parcel claims nothing about wells")
_worph = lead_feature(_t, 1, {**_v, "orphan_well_near": True})
check("ORPHAN" in _worph["properties"]["wells"]
      and "liability" in _worph["properties"]["wells"],
      "an orphan well is called out as a plugging liability")
# on-parcel outranks nearby: printing both invites averaging two answers
_wboth = lead_feature(_t, 1, {**_v, "wells_on_site": 1, "nearest_well_m": 50.0,
                              "nearest_well_status": "Oil Well"})
check("on the parcel" in _wboth["properties"]["wells"]
      and "m away" not in _wboth["properties"]["wells"],
      "what is ON the land outranks what is near it")

_fp = lead_feature(_t, 1, {**_v, "pgma": "Hill Country"})
check(_fp["properties"]["pgma"].startswith("Hill Country")
      and "groundwater stress" in _fp["properties"]["pgma"],
      "a PGMA lead names the area and what it means")
check(lead_feature(_t, 1, _v)["properties"].get("pgma") is None,
      "no PGMA hit asserts nothing — absent geography is not 'no stress'")
# the engine penalty must be reachable from the parcel, not only the county
from landspec import Parcel as _PP
import landscore as _ls
_cty = next(c for c in SPEC["counties"] if c["name"] == "Bandera")
_w_in = _ls.score_water(_cty, _PP(county="Bandera", gross_acres=20.0, in_pgma=True))
_w_out = _ls.score_water(_cty, _PP(county="Bandera", gross_acres=20.0))
check(_w_in.value < _w_out.value,
      "parcel-level PGMA costs the water sub-score, as the county flag would")
check(any("Priority Groundwater" in x for x in _w_in.penalties),
      "and the penalty says why")

_fw = lead_feature(_t, 1, {**_v, "assumed_water": "individual well + septic — x"})
check("assumes individual well" in _fw["properties"]["vet_why"],
      "a block that hinges on the assumed water strategy says so")
check("assumes" not in _fv["properties"]["vet_why"],
      "a block that does not hinge on it stays silent about water")
check(lead_feature(_t, 1)["properties"].get("vet") is None,
      "no vet file -> no vet claims (absence is not CLEAR)")

# live TCAD refinement (Travis improvement-blind counties) rides the same rule:
# a record makes its claim, an absent/unanswered record makes none
from export_leads import tcad_line
check(lead_feature(_t, 1)["properties"].get("tcad") is None,
      "no refine file -> no TCAD claims (absence is not vacancy)")
check(tcad_line({"status": "no_answer"}) is None,
      "an unanswered TCAD query claims nothing either way")
_ln = tcad_line({"status": "confirmed_vacant_cheap", "land_vpa": 4400,
                 "land_basis_ratio": 0.41})
check("vacant" in _ln and "0.41" in _ln, "a confirmed lead says vacant, with its ratio")
_ln = tcad_line({"status": "demoted_improved", "tcad_imp_val": 286000,
                 "tcad_year_imprv": 1998})
check("improved" in _ln and "286,000" in _ln and "1998" in _ln,
      "an improved parcel is demoted with the structure value and year")
_ln = tcad_line({"status": "demoted_land_basis", "land_basis_ratio": 0.68})
check("doesn't prove" in _ln and "0.68" in _ln,
      "a near-miss stays a lead but says the land basis alone fell short")
check("0.55 bar" in _ln, "... against the default bar when none was recorded")
_lb = tcad_line({"status": "demoted_land_basis", "land_basis_ratio": 0.80, "bar": 0.70})
check("0.70 bar" in _lb,
      "the refinement reports the bar it ACTUALLY applied, not a constant")

# the manifest is shared state: a one-county refresh upserts, never truncates
from export_leads import merge_manifest
_old = [{"key": "leads_a", "count": 1}, {"key": "leads_b", "count": 2}]
_new = [{"key": "leads_b", "count": 9}]
_mg = merge_manifest(_old, _new)
check(len(_mg) == 2 and {e["key"]: e["count"] for e in _mg} == {"leads_a": 1, "leads_b": 9},
      "single-county refresh updates its entry and keeps the others")
check(merge_manifest([], _new) == _new, "first export bootstraps an empty manifest")
# Two products share this dropdown. Sorting on the key alone buried the 109
# energy datasets inside the E's of a 362-entry county list, because
# "leads_energy_ector" falls between "leads_edwards" and "leads_ellis".
_mix = merge_manifest([], [
    {"key": "leads_energy_ector", "strategy": "energy_leads", "county": "Ector"},
    {"key": "leads_ellis", "strategy": "value_leads", "county": "Ellis"},
    {"key": "leads_edwards", "strategy": "value_leads", "county": "Edwards"},
    {"key": "leads_energy_andrews", "strategy": "energy_leads", "county": "Andrews"}])
check([e["key"] for e in _mix] == ["leads_energy_andrews", "leads_energy_ector",
                                   "leads_edwards", "leads_ellis"],
      "the manifest groups by strategy then county, so the two products do not "
      "interleave in the dropdown")

# assemblage: cluster facts ride into the popup; a lone lead makes no claim
_tc = {**_t, "cluster_n": 4, "cluster_acres": 21.5, "cluster_basis": 88000}
_fc = lead_feature(_tc, 1)
check("4 leads" in _fc["properties"]["cluster"] and "21.5 ac" in _fc["properties"]["cluster"]
      and "$88,000" in _fc["properties"]["cluster"],
      "a cluster lead announces the assemblage: count, acres, basis")
check(lead_feature(_t, 1)["properties"].get("cluster") is None,
      "a lone lead claims no assemblage")
_fo = lead_feature({**_tc, "cluster_one_owner": 3}, 1)
check("one owner holds 3" in _fo["properties"]["cluster"]
      and "owner" not in json.dumps(_fo["properties"].get("legal") or "").lower(),
      "owner concentration rides as a count — never a name")
_fd = lead_feature({**_tc, "cluster_n": 25, "cluster_one_owner": None}, 1)
check("many owners" in _fd["properties"]["cluster"],
      "a big diffuse cluster warns it may be assessment practice, not 25 bargains")
_fm = lead_feature({**_t, "tenure_years": 31.0, "out_of_state": True}, 1)
check(_fm["properties"]["held"] == "31 yrs"
      and "out-of-state owner" in _fm["properties"]["flags"],
      "motivation signals (tenure, absentee) reach the popup")
check(lead_feature(_t, 1)["properties"].get("held") is None,
      "unknown tenure claims nothing")

# license guard: lead artifacts are gitignored — a manifest committed while its
# data is ignored would 404 on every fresh clone
import subprocess
# the digest is derived from the same licensed rows — same license line
for probe in ("../cad_local/digest.csv", "../cad_local/digest.md"):
    rc = subprocess.run(["git", "check-ignore", "-q", probe],
                        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).returncode
    check(rc == 0, f"{probe.split('/')[-1]} is gitignored (StratMap-derived — never committed)")

# the digest row transform is pure
from digest_leads import rows_of
_feats = [
    {"geometry": {"coordinates": [-98.1, 29.9]},
     "properties": {"rank": 1, "apn": "A", "vet": "BLOCKED", "score": 90.0, "acres": 5}},
    {"geometry": {"coordinates": [-98.2, 29.8]},
     "properties": {"rank": 2, "apn": "B", "vet": "CLEAR", "score": 88.0, "acres": 3}},
    {"geometry": {"coordinates": [-98.3, 29.7]},
     "properties": {"rank": 3, "apn": "C", "score": 87.0, "acres": 2}},
]
_rw = rows_of("Testville", _feats, 15)
check([r["apn"] for r in _rw] == ["B", "C"],
      "the digest keeps CLEAR and unvetted leads, never BLOCKED ones")
_imp = [{"geometry": {"coordinates": [-98.0, 30.0]},
         "properties": {"rank": 1, "apn": "H", "score": 94.0, "acres": 5,
                        "tcad": "⛔ improved after all — $286,000 of structures (1998)"}},
        {"geometry": {"coordinates": [-98.0, 30.0]},
         "properties": {"rank": 2, "apn": "V", "score": 90.0, "acres": 5,
                        "tcad": "✓ vacant, land basis alone clears the bar"}}]
check([r["apn"] for r in rows_of("T", _imp, 15)] == ["V"],
      "a lead TCAD found improved is off the call sheet — a house is not a land discount")
check(_rw[0]["lat"] == 29.8 and _rw[0]["lon"] == -98.2, "coordinates unpack lat/lon")
from digest_leads import point_of as _pt
check(_pt({"type": "Point", "coordinates": [-97.5, 30.25]}) == (-97.5, 30.25),
      "digest point_of returns a point's own coordinates")
check(_pt({"type": "Polygon", "coordinates": [[[-97.0, 30.0], [-96.0, 30.0], [-96.0, 31.0], [-97.0, 31.0], [-97.0, 30.0]]]}) == (-96.5, 30.5),
      "digest point_of gives a polygon its bounding-box centre — the energy and solar exports are outlines")
check(_pt({"type": "MultiPolygon", "coordinates": [[[[-97.0, 30.0], [-96.0, 30.0], [-96.0, 31.0], [-97.0, 30.0]]]]}) == (-96.5, 30.5)
      and _pt(None) == (None, None) and _pt({"type": "Point"}) == (None, None),
      "digest point_of walks multipolygons and never raises on a missing geometry")
_poly_feat = {"properties": {"apn": "P1", "vet": "CLEAR", "score": 60}, "geometry": {"type": "Polygon", "coordinates": [[[-97.0, 30.0], [-96.0, 30.0], [-96.0, 31.0], [-97.0, 30.0]]]}}
check(rows_of("T", [_poly_feat], 5)[0]["lon"] == -96.5, "rows_of accepts an outline feature")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk"))
import ordinance_requests as _orq
check(_orq.salutation("Lampasas County Clerk or the County Judge at (512) 556-8271 / the courthouse", "Lampasas") == "Lampasas County Clerk"
      and _orq.salutation("Cass County Judge's office or the Commissioners Court", "Cass") == "Cass County Judge's office"
      and _orq.salutation("Brazoria County Clerk (records) and the County Judge's office", "Brazoria") == "Brazoria County Clerk"
      and _orq.salutation("", "Kerr") == "Kerr County Clerk",
      "the request letter addresses the office, shorn of phones, alternatives and browser instructions")
check(_orq.clean_question("ask whether the order sets a minimum above 285.4? If so Kerr encodes as a divisor county.") == "Whether the order sets a minimum above 285.4?"
      and _orq.clean_question("Henderson is an authorized agent, so an order exists").startswith("Does the county's OSSF order"),
      "the letter's question is the ledger's own up to its question mark, or the standard one when the ledger has none")
_m = _orq.message({"county": "Kerr", "office": "Kerr County Clerk", "email": "clerk@example.org", "question": "Q?"}, "A Name", "me@example.org", None)
check(_m["To"] == "clerk@example.org" and "Kerr County" in _m["Subject"] and "Government Code chapter 552" in _m.get_content()
      and "To the Kerr County Clerk," in _m.get_content() and "Q?" in _m.get_content(),
      "a request is a Public Information Act letter to the county's address with its question inside")
_tq = _orq.tceq_message([{"county": "Zavala", "leads": 1}, {"county": "Cass", "leads": 2}], "A Name", "me@example.org", None)
check(_tq["To"] == _orq.TCEQ_TO and "(2 counties)" in _tq["Subject"] and "30 TAC chapter 285" in _tq.get_content()
      and _tq.get_content().index("Cass County") < _tq.get_content().index("Zavala County"),
      "the TCEQ letter goes to the Central File Room, counts the set and lists the counties alphabetically")
from digest_leads import COLS as _DCOLS
check("terrain" in _DCOLS and "flood" in _DCOLS and "access" in _DCOLS,
      "the CSV carries terrain, flood and access — the sheet a buyer sorts, "
      "not just the map")
# the sheet's short form is cut from the map's own string, so the two can
# never disagree about which leads are flagged
from digest_leads import short_access
check(short_access("2.9 km to nearest mapped road — access unverified")
      == "nearest road 2.9 km",
      "the call sheet shortens the map's access line, it does not recompute it")
check(short_access(None) is None,
      "an unmeasured lead gets no access note on the sheet either")
check(_DCOLS.index("tcad") < _DCOLS.index("cluster"),
      "verdict columns stay left of the descriptive ones")
# The confirmed set is drawn from the EXPORT, which joins on current targets,
# so a refinement record for a parcel that is no longer a lead cannot leak in.
_conf_feats = [
    {"geometry": {"coordinates": [-98.0, 30.0]},
     "properties": {"rank": 1, "apn": "OK", "score": 90.0, "acres": 5,
                    "tcad": "✓ vacant, land basis alone clears the bar"}},
    {"geometry": {"coordinates": [-98.0, 30.0]},
     "properties": {"rank": 2, "apn": "NO", "score": 80.0, "acres": 5,
                    "tcad": "~ vacant, but land value alone doesn't prove it"}},
]
_c = [r for r in rows_of("T", _conf_feats, 10 ** 6)
      if (r.get("tcad") or "").startswith("✓")]
check([r["apn"] for r in _c] == ["OK"],
      "only a ✓ verdict counts as live-CAD confirmed, not a near-miss")

# Refining a lead the engine would block spends someone else's server for
# nothing; 511 Travis queries went that way when gates landed after the run.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bulk"))
from refine_cad import vet_is_stale
import tempfile as _tf2, time as _t2
_d = _tf2.mkdtemp()
_scr = os.path.join(_d, "s.json"); _vet = os.path.join(_d, "v.json")
open(_scr, "w").write("{}"); _t2.sleep(0.01); open(_vet, "w").write("{}")
check(not vet_is_stale(_vet, _scr), "a vet written after its screen is fresh")
_t2.sleep(0.01); open(_scr, "w").write("{}")
check(vet_is_stale(_vet, _scr), "a screen rewritten after the vet makes it stale")
check(vet_is_stale(os.path.join(_d, "nope.json"), _scr),
      "a missing vet is stale — absence is not a clean bill")
check(rows_of("T", _feats, 1) and len(rows_of("T", _feats, 1)) == 1, "--top truncates")

# INVARIANT, and the reason the aquifer bug was possible: vet_leads scores every
# lead from local data only, leaving some Parcel fields at their dataclass
# defaults. A gate that READS one of those fields is not a gate that ran — it
# ran on a fabricated input. Such gates must be declared INPUT_STARVED and
# reported UNKNOWN, never passed. Rather than grep for field names, flip each
# unsupplied field and demand that any gate whose verdict moves is declared.
import landspec as _lspec
from platform_vet_shim import INPUT_STARVED as _STARVED   # noqa: E402
# sfha_fraction left this set on 2026-08-26: bulk/terrain_bulk.py --flood
# --leads now measures it and vet_leads passes it through, so FLOODPLAIN_DOMINANT
# has a real input and is allowed to BLOCK. It is starved only per-parcel, where
# the measurement is absent — which this invariant deliberately does not cover,
# because the vet's own code decides that case (tested separately below).
# road_frontage_ft left this set on 2026-08-27 — bulk/frontage_bulk.py walks
# the parcel boundary against TxDOT centrelines, so frontage IS supplied.
# recorded_access_easement did NOT: no layer here reads deed records, and it
# still drives COMAL_ACCESS_FROM_MAINTAINED_ROAD, which is what keeps this
# probe live now that frontage is real.
_UNSUPPLIED = {"recorded_access_easement": True,
               "avg_slope_pct": 30.0, "water_frontage_ft": 300.0}
_reactive = set()
for _cty in SPEC["counties"]:
    _base = {g.gate_id: g.passed for g in
             _lspec.run_gates(SPEC, _cty, _lspec.Parcel(county=_cty["name"],
                                                        gross_acres=20.0))}
    for _f, _v in _UNSUPPLIED.items():
        _p = _lspec.Parcel(county=_cty["name"], gross_acres=20.0, **{_f: _v})
        for _g in _lspec.run_gates(SPEC, _cty, _p):
            if _base.get(_g.gate_id) != _g.passed:
                _reactive.add(_g.gate_id)
# Two gates are starved PER PARCEL by vet_leads rather than by name, so a
# blanket declaration would be wrong for them: FLOODPLAIN_DOMINANT wherever FEMA
# never mapped, NO_LEGAL_ACCESS wherever no frontage could be measured. Both are
# asserted separately below against the vet's own logic. Everything else that
# reacts to an input this pass cannot supply must be declared.
from platform_vet_shim import FLOOD_GATE as _FG0                  # noqa: E402
_PER_PARCEL = {_FG0, _AG}
_undeclared = sorted(_reactive - _STARVED - _PER_PARCEL)
check(not _undeclared,
      f"every gate reacting to an input the vet cannot supply is declared "
      f"INPUT_STARVED (undeclared: {_undeclared})")
check(_reactive, "the probe actually moved some gates (the guard is live)")

# Flood starvation is now a per-parcel fact, not a constant: measured -> the
# gate may block; unmeasured -> it is reported UNKNOWN, never passed.
from platform_vet_shim import FLOOD_GATE as _FG
_drowned = _lspec.Parcel(county="Llano", gross_acres=10.0, sfha_fraction=0.95)
_flood_fails = any(g.gate_id == _FG and not g.passed
                   for g in _lspec.run_gates(SPEC, next(c for c in SPEC["counties"]
                                                        if c["name"] == "Llano"), _drowned))
check(_flood_fails, "a measured 95% SFHA parcel fails the flood gate")
# Lots sit on buildable ground: a measured floodplain takes land out of the
# pool. Unmeasured flood defaults to 0.0, so the arithmetic is unchanged for
# any caller that has not run the terrain pass.
from landspec import yield_bound as _yb
_burnet = next(c for c in SPEC["counties"] if c["name"] == "Burnet")
_dry = _yb(SPEC, _burnet, _lspec.Parcel(county="Burnet", gross_acres=217.8))
_wet = _yb(SPEC, _burnet, _lspec.Parcel(county="Burnet", gross_acres=217.8,
                                        sfha_fraction=0.47))
check(_wet["underwritable_lots"] < _dry["underwritable_lots"],
      f"47% floodplain cuts the lot count ({_dry['underwritable_lots']} -> "
      f"{_wet['underwritable_lots']})")
check(abs(_wet["usable_acres"] - 217.8 * 0.53) < 0.1,
      "usable acreage is gross less the measured floodplain share")
check(_dry["usable_acres"] == 217.8,
      "no flood measurement leaves the arithmetic exactly as it was")
_all_wet = _yb(SPEC, _burnet, _lspec.Parcel(county="Burnet", gross_acres=50.0,
                                            sfha_fraction=1.0))
check(_all_wet["underwritable_lots"] == 0,
      "a parcel entirely inside the floodplain yields no lots")
check(_FG not in _STARVED,
      "FLOODPLAIN_DOMINANT is no longer starved globally — it has a real input")

# Access starvation is per-parcel too, and asymmetric on purpose: a MEASURED
# frontage lets the gate run and pass; an absent one leaves it UNKNOWN, because
# a zero cannot be told apart from a street the roadway inventory does not
# carry. Measured on 954 Williamson boundaries: the gap from a zero-frontage
# boundary to the nearest centreline spreads smoothly from 20 m past 640 m,
# with no cliff where a right-of-way would put one.
_fronted = _lspec.Parcel(county="Llano", gross_acres=10.0, road_frontage_ft=560.0)
check(all(g.passed for g in _lspec.run_gates(SPEC, next(c for c in SPEC["counties"]
                                                        if c["name"] == "Llano"), _fronted)
          if g.gate_id == _AG),
      "a parcel with measured frontage PASSES the access gate — the gate can now run")
_bare = _lspec.Parcel(county="Llano", gross_acres=10.0)
check(any(not g.passed for g in _lspec.run_gates(SPEC, next(c for c in SPEC["counties"]
                                                            if c["name"] == "Llano"), _bare)
          if g.gate_id == _AG),
      "with no frontage the engine still fails it closed — the vet, not the engine, "
      "is what turns that into UNKNOWN")

# The Travis aquifer floor keys on the AQUIFER, not the Edwards recharge zone.
# A Trinity parcel outside that zone used to read False and the gate never
# fired, reporting CLEAR on a parcel the county blocks. Pin the gate itself.
from landspec import run_gates, Parcel as _P
_travis = next(c for c in SPEC["counties"] if c["name"] == "Travis")
def _floor_fires(aq_names, acres):
    p = _P(county="Travis", gross_acres=acres, water_strategy="individual_well",
           sewer_strategy="ossf_septic",
           over_trinity_or_edwards=any("TRINITY" in n or "EDWARDS" in n for n in aq_names))
    return any(g.gate_id == "TRAVIS_AQUIFER_LOT_FLOOR" and not g.passed
               for g in run_gates(SPEC, _travis, p))
check(_floor_fires(["TRINITY"], 3.0),
      "Travis 5-ac well floor fires over the TRINITY aquifer alone")
check(_floor_fires(["EDWARDS", "TRINITY"], 3.0),
      "... and over Edwards+Trinity")
check(not _floor_fires([], 3.0),
      "... and does NOT fire where no aquifer polygon covers the parcel")
check(not _floor_fires(["TRINITY"], 40.0),
      "... and does not fire on acreage that clears the 5-ac floor")

# explain_parcel: the "show your work" tool. Its three paths are the ones a
# user actually hits — a lead, a scored parcel that missed, and one excluded
# before ranking — so all three are exercised against a synthetic county.
import tempfile as _tf, json as _json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bulk"))
import explain_parcel as _ep
_tmp = _tf.mkdtemp()
os.makedirs(os.path.join(_tmp, "cad_local"))
_cad = {
    "LEAD-1": {"parcel.gross_acres": 10.0, "parcel.land_value": 20000,
               "_legal": "OAK HILLS LOT 4", "location.lat": 30.0, "location.lon": -98.0},
    "MISS-1": {"parcel.gross_acres": 10.0, "parcel.land_value": 90000,
               "_legal": "OAK HILLS LOT 5", "location.lat": 30.0, "location.lon": -98.0},
    "CEM-1":  {"parcel.gross_acres": 10.0, "parcel.land_value": 20000,
               "_legal": "T COX ABST 164 AKA TOW CEMETERY",
               "location.lat": 30.0, "location.lon": -98.0},
}
_scr = {"_params": {"ratio_max": 0.55, "area_pct_min": 0.70},
        "parcels": {"LEAD-1": {"value_ratio": 0.20, "area_value_pct": 0.9,
                               "local_comps": 40, "local_band_median_vpa": 10000},
                    "MISS-1": {"value_ratio": 0.90, "area_value_pct": 0.9,
                               "local_comps": 40, "local_band_median_vpa": 10000}},
        "targets": [{"apn": "LEAD-1", "acres": 10.0, "value_ratio": 0.20,
                     "play": "subdivide", "by_right_lots": 5}]}
for _n, _d in ((f"Testville.json", _cad), ("Testville.value_screen.json", _scr)):
    with open(os.path.join(_tmp, "cad_local", _n), "w") as _fh:
        _json.dump(_d, _fh)
_ep_root = _ep.ROOT
_ep.ROOT = _tmp
_r1 = "\n".join(_ep.explain("Testville", "LEAD-1"))
_r2 = "\n".join(_ep.explain("Testville", "MISS-1"))
_r3 = "\n".join(_ep.explain("Testville", "CEM-1"))
_r4 = "\n".join(_ep.explain("Testville", "NOPE"))
_ep.ROOT = _ep_root
check("IT IS A LEAD" in _r1 and "80% under" in _r1 and "5 lots by right" in _r1,
      "explain: a lead reports its discount and play")
check("NOT A LEAD" in _r2 and "0.9 > 0.55" in _r2,
      "explain: a miss names the threshold it failed and by how much")
check("EXCLUDED before ranking" in _r3 and "confesses" in _r3,
      "explain: a confessed parcel says which filter stopped it")
check("NOT IN THE COUNTY FILE" in _r4, "explain: an unknown APN says so plainly")
check("owner" not in _r1.lower(), "explain: owner names are not printed")

# lead_delta: the change report a subscriber actually works from
from lead_delta import diff_leads
_prev = {"A": 80.0, "B": 70.0, "C": 60.0, "D": 55.0}
_cur  = {"A": 80.0, "B": 78.0, "C": 62.0, "E": 91.0, "F": 85.0}
_d = diff_leads(_prev, _cur)
check(_d["new"] == ["E", "F"], "new leads are listed deepest-discount first")
check(_d["gone"] == ["D"], "a lead that left the list is reported gone")
check([m["apn"] for m in _d["moved"]] == ["B"],
      "only a move of >=5 discount points counts; 2 points is assessment noise")
check(_d["moved"][0]["delta"] == 8.0, "the move carries its signed size")
_b = diff_leads({}, {"X": 90.0})
check(_b["new"] == ["X"] and _b["gone"] == [] and _b["moved"] == [],
      "no baseline: everything reads as new to the differ (main() refuses to call it a week's finds)")

for probe in ("../cad_local/delta.md", "../cad_local/lead_history.json"):
    rc = subprocess.run(["git", "check-ignore", "-q", probe],
                        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).returncode
    check(rc == 0, f"{probe.split('/')[-1]} is gitignored (StratMap-derived — never committed)")

for probe in ("app/leads.json", "app/leads_testville.geojson"):
    rc = subprocess.run(["git", "check-ignore", "-q", probe],
                        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).returncode
    check(rc == 0, f"{probe} is gitignored (StratMap-derived — never committed)")

print()
print("energy leads export (product #2)")

import export_energy_leads as eel                                      # noqa: E402

# THE ANGLE TAXONOMY. Most specific claim wins, and the two that need a parcel
# boundary must resolve only when one exists — inferring "wells on the parcel"
# from a centroid distance is the exact mistake this product cannot make.
check(eel.angle({"parcel.orphan_well_near": True, "parcel.wells_checked_m": 400.0})
      == "ORPHAN", "an orphan well outranks every other angle")
# A DEAD WELLBORE IS NOT A LAPSED LEASE IF SOMETHING NEARBY HOLDS THE UNIT.
# Texas horizontals are drilled on 640-1,280 acre pooled units, 1.6-2.3 km
# across, and one producer holds every tract in one. Measured on 654 Karnes
# parcels carrying only plugged wells: 62% have an active well within 800 m and
# 89% within 1,600 m. Calling those lapsed would be wrong nine times in ten.
_dead = {"parcel.wells_on_site": 2, "parcel.wells_live_on_site": 0,
         "parcel.live_well_checked_m": 1600.0}
check(eel.angle(_dead) == "LAPSED?",
      "dead wells on the parcel and NO live well on the unit is the lapse claim")
check(eel.angle({**_dead, "parcel.nearest_live_well_m": 700.0}) == "POOLED?",
      "...but a live well 700 m away most likely holds the lease by production")
check(eel.angle({"parcel.wells_on_site": 2, "parcel.wells_live_on_site": 0}) == "POOLED?",
      "with the live-well pass never run, the WEAKER claim is the one made — "
      "absent evidence must not be read as evidence of a lapse")
check(eel.angle({"parcel.wells_on_site": 2, "parcel.wells_live_on_site": 2}) == "HELD",
      "...and an active one reads as held")
check(eel.angle({"parcel.wells_checked_m": 400.0, "parcel.nearest_well_m": 120.0,
                 "parcel.nearest_well_status": "PLUGGED OIL WELL"}) == "NEAR-DEAD",
      "a plugged well nearby is NEAR-DEAD, which is a weaker claim than LAPSED")
check(eel.angle({"parcel.wells_checked_m": 400.0, "parcel.nearest_well_m": 120.0,
                 "parcel.nearest_well_status": "OIL WELL"}) == "OFFSET",
      "a live well nearby is OFFSET")
check(eel.angle({"parcel.wells_checked_m": 400.0}) == "UNDRILLED",
      "searched with nothing in range is UNDRILLED — a finding, not a blank")
check(eel.angle({}) is None,
      "a parcel nothing has looked at gets NO angle, so it is never exported "
      "as a lead")
check(eel.angle({"parcel.nearest_well_m": 120.0,
                 "parcel.nearest_well_status": "OIL WELL"}) == "OFFSET",
      "a well in range still classifies even before the searched marker existed")

# EVERY ANGLE NEEDS ITS NOTE. LAPSED? and HELD resolved zero times when the
# taxonomy was written — no county had boundaries — so neither got one, and
# both went live carrying a blank "why" the moment rings_bulk ran. An angle
# with no note is a lead on the map with no reason attached.
_produced = set()
for _rec in ({"parcel.orphan_well_near": True},
             {"parcel.wells_on_site": 2, "parcel.wells_live_on_site": 0,
              "parcel.live_well_checked_m": 1600.0},
             {"parcel.wells_on_site": 2, "parcel.wells_live_on_site": 0},
             {"parcel.wells_on_site": 2, "parcel.wells_live_on_site": 2},
             {"parcel.nearest_well_m": 1.0, "parcel.nearest_well_status": "PLUGGED OIL WELL"},
             {"parcel.nearest_well_m": 1.0, "parcel.nearest_well_status": "OIL WELL"},
             {"parcel.wells_checked_m": 400.0}):
    _a = eel.angle(_rec)
    if _a:
        _produced.add(_a)
check(_produced <= set(eel.ANGLE_NOTE),
      f"every angle the taxonomy produces carries a note "
      f"(missing: {sorted(_produced - set(eel.ANGLE_NOTE))})")
check(len(_produced) == 7, f"all seven angles are reachable (got {sorted(_produced)})")
check("1,600 m" in eel.ANGLE_NOTE["LAPSED?"] and "holds the whole unit" in eel.ANGLE_NOTE["POOLED?"],
      "both notes state the pooling radius that separates them")
check("ROYALTY" in eel.ANGLE_NOTE["HELD"],
      "HELD says it is a DIFFERENT purchase, not a worse parcel — an active "
      "well is a royalty stream, and the score ranking it lower must not be "
      "read as ranking the buyer's target lower")

# STRATIFICATION. UNDRILLED is 58.8% of the play inventory and scores highest,
# so a straight top-N returns it almost exclusively and the 9,455 orphan-well
# parcels — the ones with a stranded interest — never reach the map at all.
_rows = ([(90 - i, f"U{i}", {}, {}, "UNDRILLED") for i in range(50)]
         + [(40 - i, f"O{i}", {}, {}, "ORPHAN") for i in range(3)])
_top = eel.stratify(_rows, 10)
_mix = {a for *_, a in _top}
check(_mix == {"UNDRILLED", "ORPHAN"},
      "every angle reaches the export, though one scores higher and is 17x commoner")
check([r[1] for r in _top if r[4] == "ORPHAN"] == ["O0", "O1", "O2"],
      "ranking is preserved INSIDE an angle — only the interleaving is round-robin")
check(len(eel.stratify(_rows, 500)) == len(_rows),
      "asking for more than exists returns everything, without repeating any")
check(len(eel.stratify([], 10)) == 0, "nothing to rank returns nothing")

# RANKED ON THE DEFENSIBLE END. The band is widest where least was measured, so
# ranking on the midpoint floats unexamined parcels up on the strength of what
# nobody checked.
check(eel.rank_key({"score": 70.0, "band": (65.0, 75.0)})
      > eel.rank_key({"score": 75.0, "band": (40.0, 100.0)}),
      "a solid 70 outranks a might-be-90-might-be-40")

# THICKNESS STAYS A BRACKET.
_th = {"parcel.play_thickness_ft": {
    "Spraberry": {"lo": 325.0, "hi": 350.0, "confident": True},
    "Wolfcamp": {"lo": 400.0, "hi": 500.0, "confident": True}}}
check(eel._thickness(_th) == "725–850 ft across 2 bench(es)",
      "stacked pay sums as a bracket, never collapsed to one number")
_open = {"parcel.play_thickness_ft": {
    "Spraberry": {"lo": 325.0, "hi": 350.0, "confident": False}}}
check("at least" in (eel._thickness(_open) or ""),
      "an open-ended bracket says so — one contour in range is a floor, not a range")
check(eel._thickness({}) is None, "no isopach makes no thickness claim at all")

# THE WELLS ROW, most specific fact first, and a measured absence stated.
check("no well within 400 m" in (eel._wells_line({"parcel.wells_checked_m": 400.0}) or ""),
      "searched-and-empty is written out, because blank is what 'never looked' looks like")
check(eel._wells_line({}) is None, "never searched says nothing at all")
check("2 well(s) on the parcel" in
      (eel._wells_line({"parcel.wells_on_site": 2, "parcel.wells_live_on_site": 0,
                        "parcel.nearest_well_m": 50.0}) or ""),
      "a well ON the parcel outranks one merely near it")
check("minerals" in (eel._wells_line({"parcel.wells_checked_m": 400.0}) or ""),
      "the wells row never lets itself be read as a minerals answer")

# THE FEATURE. Severance is disclaimed on EVERY parcel, not once in a legend.
_rec = {"location.lon": -102.1, "location.lat": 32.0, "parcel.gross_acres": 150.6,
        "parcel.plays": ["Spraberry"], "parcel.wells_checked_m": 400.0,
        "parcel.aquifers": ["Pecos Valley"], "parcel.gcd": "NONE"}
import energyscore as _es                                              # noqa: E402
_f = eel.feature("A1", _rec, _es.score(_rec), 1)
_p = _f["properties"]
check("severance" in _p["flags"].lower(), "every feature states severance is unknown")
# The denominator comes from the engine, not a literal. It read "scored on 6 of
# 5" the moment takeaway was added.
check(f"of {len(_es.WEIGHTS)}:" in _p["confidence"],
      f"the confidence line counts the engine's sub-scores, not a stale literal "
      f"({_p['confidence']})")
check(_p["angle"] == "UNDRILLED" and _p["why"], "the feature carries its angle and why")
check("no yield" in _p["aquifer"],
      "an aquifer name never implies a yield or a water right")
check(all(k.startswith("e_") for k in _p if k in
          ("e_resource", "e_proven", "e_availability", "e_water", "e_liability"))
      and not any(k in _p for k in
                  ("resource", "proven", "availability", "liability")),
      "energy sub-scores are prefixed so the map cannot paint them with the "
      "land engine's meanings — `water` is a constraint there and an asset here")
check("water" not in _p or _p.get("water") is None,
      "...and the bare key `water` never appears on an energy feature")
check(eel.feature("A1", {"location.lon": None, "location.lat": None},
                  _es.score(_rec), 1) is None,
      "a parcel with no location is dropped rather than placed at null island")

# THE REAL TRACT WHERE WE HAVE IT. rings_bulk recovered 1,340,301 boundaries and
# index.html already draws Polygon and Point from one source, so a centroid is
# only a placeholder for a boundary — drawing it anyway throws the better answer
# away.
check(_f["geometry"]["type"] == "Point", "no boundary falls back to the centroid")
_sq = [[[-98.5, 30.2], [-98.4, 30.2], [-98.4, 30.3], [-98.5, 30.3], [-98.5, 30.2]]]
_fp = eel.feature("A1", {**_rec, "rings": _sq}, _es.score({**_rec, "rings": _sq}), 1)
check(_fp["geometry"]["type"] == "Polygon" and _fp["geometry"]["coordinates"] == _sq,
      "a parcel WITH a boundary is drawn as the tract, not a dot on it")
check(_fp["properties"]["angle"] == _f["properties"]["angle"],
      "...and the geometry choice changes nothing about what the lead says")

print()
print("solar leads export (product #3)")

import export_solar_leads as esl                                       # noqa: E402
import solarscore as _ss                                               # noqa: E402

check(esl.site_class(900) == "UTILITY" and esl.site_class(300) == "MID"
      and esl.site_class(80) == "COMMUNITY",
      "site class uses the developer's size bands, not arbitrary ones")
check(set(esl.CLASS_NOTE) == {"UTILITY", "MID", "COMMUNITY"},
      "every class carries a note — the energy export shipped two without one")

_srec = {"location.lon": -101.5, "location.lat": 30.7, "parcel.gross_acres": 737.0,
         "parcel.grid_line_m": 1041.0, "parcel.grid_line_kv": 138,
         "parcel.grid_hv_m": 1041.0, "parcel.grid_hv_kv": 138,
         "parcel.substation_m": 1400.0, "parcel.substation_name": "FORT LANCASTER"}
_sf = esl.feature("S1", _srec, _ss.score(_srec), 1)
_sp = _sf["properties"]
check("ERCOT" in _sp["flags"],
      "every solar feature states the queue is unmeasured — proximity is "
      "necessary, never sufficient")
check("not a queue position" in _sp["grid"],
      "...and the grid row says it again where the distance is actually shown")
check(_sp["angle"] == "UTILITY" and "MW" in _sp["mw"],
      "a utility-scale parcel reports its rough capacity, not just its acreage")
check(all(k.startswith("s_") for k in _sp if k in
          ("s_interconnect", "s_assembly", "s_cost", "s_buildable"))
      and not any(k.startswith("e_") for k in _sp),
      "solar sub-scores are s_-prefixed and no energy key rides along — three "
      "engines share one renderer and must not share a key")
_frag = esl.feature("S1", {**_srec, "parcel.cotenant_accounts": 4},
                    _ss.score({**_srec, "parcel.cotenant_accounts": 4}), 1)
check("other way round" in (_frag["properties"].get("cotenancy") or ""),
      "the co-tenancy row says the mineral map reads the same fact in reverse")
check(esl.feature("S1", {**_srec, "location.lon": None},
                  _ss.score(_srec), 1) is None,
      "a parcel with no location is dropped rather than placed at null island")
check(esl.export("Nosuchcounty") is None, "a county with no file exports nothing")

print()
print("industrial sites export (product #4)")

import industrialscore as _is                                          # noqa: E402
import export_industrial_leads as eil                                  # noqa: E402
import sitelines as _sl                                                # noqa: E402

check(_is.site_class(150) == "CAMPUS" and _is.site_class(40) == "SITE"
      and _is.site_class(12) == "FLEX",
      "industrial site class follows the developer's size bands")
check(set(_is.CLASS_NOTE) == {"CAMPUS", "SITE", "FLEX"},
      "every industrial class carries a note")
_irec = {"location.lon": -97.4, "location.lat": 33.27, "parcel.gross_acres": 49.6,
         "parcel.land_value": 668796.0,
         "parcel.highway_m": 187.0, "parcel.highway_class": "SH",
         "parcel.highway_name": "SH 101",
         "parcel.grid_hv_m": 293.0, "parcel.grid_hv_kv": 345, "parcel.grid_line_m": 293.0,
         "parcel.grid_line_kv": 345, "parcel.substation_m": 4100.0,
         "parcel.water_ccn": "CITY OF CHICO", "parcel.sewer_ccn": "CITY OF CHICO"}
_isc = _is.score(_irec)
check(_isc["score"] is not None and _isc["band"][0] < _isc["score"] < _isc["band"][1],
      "a served, highway-front, transmission-adjacent tract scores, with a band around it")
_nohwy = _is.score({k: v for k, v in _irec.items() if not k.startswith("parcel.highway")})
check(_nohwy["score"] is None and "highway" in _nohwy["why_none"],
      "no highway pass -> no score: truck access is the required input, not acreage")
_nogrid = _is.score({k: v for k, v in _irec.items()
                     if not k.startswith(("parcel.grid", "parcel.substation"))})
check(_nogrid["score"] is not None
      and (_nogrid["band"][1] - _nogrid["band"][0]) > (_isc["band"][1] - _isc["band"][0]),
      "an unmeasured grid widens the band rather than scoring zero — 145 counties "
      "have no grid pass")
_none_w = _is.score_utilities({"parcel.water_ccn": "NONE", "parcel.sewer_ccn": "NONE"})
check(_none_w.value is not None
      and any("no certificated water" in p for p in _none_w.penalties),
      "checked-and-absent CCN is a measured penalty, not an unknown")
check(_is.score_utilities({}).value is None, "...and never-checked is an unknown")
_cd = _is.card(_irec, _isc)
check(_cd["development_score"] == _isc["score"]
      and _cd["suitability"].startswith("Industrial — SITE"),
      "the card carries the composite and the size class")
check(_cd["estimated_acquisition"]["value"] == 668796
      and "not asking" in _cd["estimated_acquisition"]["basis"],
      "the acquisition figure is the appraisal roll's land value and says so")
check("ASSUMED" in _cd["potential_entitled_value"]["basis"]
      and "comparable" in _cd["potential_entitled_value"]["basis"],
      "the entitled-value figure is labelled an ASSUMPTION on every rendering")
check(_cd["potential_entitled_value"]["value"]
      == round(49.6 * _is.ENTITLED_PER_ACRE["SITE"] * 1.2, -3),
      "...and is the stated table times the stated multiplier, nothing hidden")
check(_cd["power"].startswith("345-kV transmission")
      and "CITY OF CHICO water CCN" in _cd["water"],
      "power and water rows name the line and the utility")
check("unmeasured" in _is.flood_risk({})
      and _is.flood_risk({"parcel.sfha_fraction": 0.0}).startswith("Low")
      and _is.flood_risk({"parcel.sfha_fraction": 0.4}).startswith("High"),
      "flood risk is Low/Moderate/High on a measurement and 'unmeasured' without one")
_if = eil.feature("I1", _irec, _isc, 1)
_ip = _if["properties"]
check(all(k in _ip for k in ("i_freight", "i_power", "i_utilities", "i_cost"))
      and not any(k.startswith(("s_", "e_")) for k in _ip),
      "industrial sub-scores are i_-prefixed and no other engine's key rides along")
check("ASSUMED" in _ip["entitled_est"] and "rail" in _ip["flags"],
      "the feature carries the labelled entitled value and says rail is unmeasured")
check(_ip["utilities"].startswith("water: CITY OF CHICO CCN") and "SH 101" in _ip["highway"],
      "the feature carries the shared site lines")
check("owner" not in json.dumps(_if).lower(), "owner names never enter the export")
check(eil.feature("I1", {**_irec, "location.lon": None}, _isc, 1) is None,
      "a site with no location is dropped rather than placed at null island")
check(eil.export("Nosuchcounty") is None, "a county with no file exports nothing")
_me = eil.manifest_entry("Wise", 300, 5055, 40.0, 75.0, {"SITE": 200, "FLEX": 100},
                         "Point", {"freight": 1.0, "power": 0.98})
check(_me["strategy"] == "industrial_leads" and _me["key"] == "leads_industrial_wise"
      and "ASSUMPTION" in _me["note"] and "power 98%" in _me["note"],
      "the manifest entry names the product, repeats the entitled-value caveat "
      "and states each sub-score's coverage")

# the shared site lines
check(_sl.utilities_line({}) is None, "unchecked CCNs make no claim")
check("no certificated provider" in _sl.utilities_line({"parcel.water_ccn": "NONE"}),
      "a checked-and-absent CCN is said, because blank is what 'never looked' looks like")
check(_sl.city_line({"parcel.in_city": "NONE", "parcel.etj_of": "Decatur",
                     "parcel.etj_city_m": 1200.0}).startswith("ETJ of Decatur")
      and "no zoning" in _sl.city_line({"parcel.in_city": "NONE", "parcel.etj_of": "Decatur"}),
      "the ETJ line names the city and says zoning does not reach")
check("county platting only" in _sl.city_line({"parcel.in_city": "NONE", "parcel.etj_of": "NONE"}),
      "outside every ETJ says so")
check(_sl.highway_line({"parcel.highway_m": 2438.9, "parcel.highway_name": "US 380",
                        "parcel.interstate_m": 20667.2})
      .startswith("US 380 1.5 mi · interstate 12.8 mi"),
      "the highway line reads in miles with the road's name")
check(set(_sl.site_fields({"parcel.water_ccn": "X", "parcel.play_depth_ft": {"Spraberry": 1}, "parcel.highway_m": None}))
      == {"parcel.water_ccn"},
      "site_fields carries only the intake fields, and only where measured")
# SSURGO's representative slope stands in for 3DEP where the terrain pass has
# not sampled — at lower confidence, and labelled as a map-unit figure.
_sb_meas = _is.score_buildable({"parcel.avg_slope_pct": 1.0})
_sb_proxy = _is.score_buildable({"parcel.soil_slope_pct": 1.0})
check(_sb_proxy.value == _sb_meas.value and _sb_proxy.confidence < _sb_meas.confidence
      and any("SSURGO map-unit slope" in d for d in _sb_proxy.drivers),
      "a map-unit slope scores like a measured one at lower confidence, and says which it is")
check(_is.score_buildable({"parcel.avg_slope_pct": 1.0, "parcel.soil_slope_pct": 12.0}).value
      == _sb_meas.value,
      "...and never overrides a measured slope")
check("map-unit slope 3%" in _sl.soil_line({"parcel.soil_unit": "Tabor", "parcel.soil_slope_pct": 3.0,
                                             "parcel.drainage_class": "Well drained"})
      and "well drained" in _sl.soil_line({"parcel.soil_unit": "Tabor", "parcel.drainage_class": "Well drained"}),
      "the soil line carries the map-unit slope and drainage class")
# school districts and TEA ratings, from build_schools / schools_bulk
_bs = _mod("build_schools")
check(_bs.district_key("Cypress-Fairbanks Independent School District") == _bs.district_key("CYPRESS-FAIRBANKS ISD")
      == "CYPRESSFAIRBANKS"
      and _bs.district_key("Comal Independent School District") == _bs.district_key("COMAL ISD")
      and _bs.district_key("Big Sandy Consolidated Independent School District") == "BIGSANDY",
      "the district key joins Census names to TEA names across ISD/CISD spellings")
_sq = {"type": "Polygon", "coordinates": [[[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]]]}
_e = _bs._esri_to_geojson({"rings": [[[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]],
                                     [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8], [0.2, 0.2]]]})
check(_e["type"] == "Polygon" and len(_e["coordinates"]) == 2,
      "esri rings convert with the anticlockwise ring as a hole of the clockwise outer")
_sb2 = _mod("schools_bulk")
check(_sb2.pick([{"county": "DALLAS", "district_number": "057911"}, {"county": "POTTER", "district_number": "188903"}], "Potter")
      ["district_number"] == "188903"
      and _sb2.pick([{"county": "DALLAS"}, {"county": "POTTER"}], "Travis") is None
      and _sb2.pick([{"county": "X", "district_number": "1"}], "Anywhere")["district_number"] == "1",
      "two districts with one name are told apart by the parcel's county, and never guessed")
check(_sb2.pretty("Llano Independent School District") == "Llano ISD"
      and _sb2.pretty("Big Sandy Consolidated Independent School District") == "Big Sandy CISD",
      "district names read the way Texans write them")
check(_sl.schools_line({}) is None, "no district says nothing")
_scl = _sl.schools_line({"parcel.school_district": "Llano ISD", "parcel.school_rating": "B",
                         "parcel.school_score": 84.0, "parcel.school_campuses": "2 A, 3 B",
                         "parcel.school_year": "2024-25"})
check(_scl.startswith("Llano ISD rated B (84/100) · campuses: 2 A, 3 B") and "not an attendance zone" in _scl,
      "the schools line carries the letter, the score, the campus spread and the caveat")
check("no TEA rating on file" in _sl.schools_line({"parcel.school_district": "Llano ISD"}),
      "a district without a rating says so rather than implying a grade")
# city zoning, from build_zoning / zoning_bulk
_bz = _mod("build_zoning")
check([_bz.classify(c, d) for c, d in (("LI", "Light Industrial"), ("M-1", None), ("BP-288", "Business Park"),
                                        ("GR", "General Retail"), ("O-1", "Professional Office"), ("SF-6", None),
                                        ("R-3", "Apartment District"), ("MH", None), ("AG", None), ("A-O", None),
                                        ("PD", "Planned Development"), ("CBD", None), ("PF", "Public Facilities"),
                                        ("P-EC", "Employment Center"), ("DR", "Development Reserve"))]
      == ["industrial", "industrial", "industrial", "commercial", "commercial", "residential", "multifamily",
          "multifamily", "agricultural", "agricultural", "planned", "planned", "public", "industrial", "other"],
      "the zoning classifier folds the common Texas code tables into the seven classes, and leaves the rest 'other'")
check([_bz.classify(c, d) for c, d in (("Single Family (SF-1)", None), ("NP-8", None), ("IDZ-1", None),
                                        ("IHC", None), ("OCL", "Outside City Limits"), ("UZROW", "Unzoned Right of Way"))]
      == ["residential", "residential", "planned", "commercial", "none", "none"],
      "...reads a district name written in the code field, knows the city-specific codes the first build "
      "left as 'other', and marks 'outside city limits' as not zoning at all")
check(_sl.zoning_line({}) is None, "zoning unmeasured says nothing")
_zl = _sl.zoning_line({"parcel.zoning_city": "Austin", "parcel.zoning_code": "LI", "parcel.zoning_desc": "Limited Industrial",
                       "parcel.zoning_class": "industrial"})
check(_zl.startswith("Austin zoning LI — Limited Industrial (industrial)") and "ordinance governs" in _zl,
      "the zoning line carries the city's code verbatim and says the class is a reading aid")
check("not on file" in _sl.zoning_line({"parcel.in_city": "Fort Worth", "parcel.zoning_read": 44}),
      "a city without a layer is UNREAD, and the line says so rather than 'unzoned'")
check(_sl.zoning_line({"parcel.in_city": "NONE", "parcel.zoning_read": 44}) is None,
      "...and unincorporated ground leaves it to the city/ETJ line")
_zi = _is.score_momentum({"parcel.in_city": "Chico", "parcel.zoning_class": "industrial", "parcel.zoning_code": "I-1"})
_zr = _is.score_momentum({"parcel.in_city": "Chico", "parcel.zoning_class": "residential", "parcel.zoning_code": "SF-1"})
_zu = _is.score_momentum({"parcel.in_city": "Chico", "parcel.zoning_read": 44})
check(_zi.value > _zu.value > _zr.value and any("by right" in d for d in _zi.drivers)
      and any("public hearing" in p for p in _zr.penalties) and any("unread" in p for p in _zu.penalties),
      "industrial zoning lifts momentum, residential costs it, and an unread city says so")
check("zoning" in _is.card(_irec)["not_measured"]
      and "zoning" not in _is.card({**_irec, "parcel.in_city": "NONE"})["not_measured"]
      and "zoning" in _is.card({**_irec, "parcel.in_city": "Chico", "parcel.zoning_read": 44})["not_measured"]
      and "zoning" not in _is.card({**_irec, "parcel.in_city": "Chico", "parcel.zoning_class": "industrial"})["not_measured"],
      "the card's not-measured list drops zoning when it is read or when there is none to read")
# TCEQ registries, from environment_bulk
check(_sl.environment_line({}) is None, "environment unmeasured says nothing")
check(_sl.environment_line({"parcel.env_checked_m": 10000.0}).startswith("no listed remediation")
      and "not a Phase I" in _sl.environment_line({"parcel.env_checked_m": 10000.0}),
      "a checked-and-clear parcel says how far was looked, and that it is not a Phase I")
_el = _sl.environment_line({"parcel.env_checked_m": 10000.0, "parcel.env_site_m": 640.0,
                            "parcel.env_site_kind": "gw_contam", "parcel.env_site_name": "KINGSLAND CLEANERS",
                            "parcel.env_sites_1km": 1, "parcel.outfall_m": 3400.0,
                            "parcel.outfall_permittee": "KINGSLAND MUD"})
check(_el.startswith("open groundwater contamination case (KINGSLAND CLEANERS) 640 m")
      and "1 listed site(s) within 1 km" in _el and "not a sewer tap" in _el,
      "the environment line names the registry, the site, the count and says an outfall is not a tap")
_eb = _is.score_buildable({"parcel.sfha_fraction": 0.0, "parcel.env_checked_m": 10000.0,
                           "parcel.env_site_m": 300.0, "parcel.env_site_kind": "landfill"})
_cb = _is.score_buildable({"parcel.sfha_fraction": 0.0, "parcel.env_checked_m": 10000.0})
check(_eb.value < _cb.value and any("Phase I" in p for p in _eb.penalties),
      "a listed site within 500 m costs buildable points and asks for a Phase I")
check("Phase I environmental assessment" in _is.card({**_irec, "parcel.env_checked_m": 10000.0})["not_measured"]
      and "environmental condition" in _is.card(_irec)["not_measured"],
      "the card's not-measured list says 'Phase I' once the registries were checked, 'condition' before")
# rail and airports, from facilities_bulk
check(_sl.rail_line({}) is None, "rail unmeasured says nothing")
check(_sl.rail_line({"parcel.in_military": "NONE"}) == "no active rail line within 24 mi",
      "the facilities pass having run, an absent rail distance is a measured absence")
# A row reporting an absence claims everything inside a circle, so the circle it
# names must never be wider than the one the pass actually swept. 40,000 m is
# 24.85 mi, and the row said 25 — a line at 24.9 mi was found by nobody and
# denied by the popup. The spoken radius is floored, from the pass's constant.
for _cap in (_sl.RAIL_FAR_M, _sl.AIRPORT_FAR_M):
    _spoken = float(_sl.searched(_cap).split()[0]) * 1609.344
    check(_spoken <= _cap, f"the spoken circle ({_spoken:,.0f} m) is inside the swept one ({_cap:,.0f} m)")
check(_sl.airport_line({}) is None, "airport unmeasured says nothing")
_apt_none = _sl.airport_line({"parcel.in_military": "NONE"})
check(_apt_none.startswith("no public-use airport within 15 mi"),
      "the pass having run, an absent airport distance is a measured absence, not silence: " + str(_apt_none))
check("private strip" in _apt_none, "and it says what the layer would have missed")
_rl = _sl.rail_line({"parcel.rail_m": 950.0, "parcel.rail_owner": "BNSF", "parcel.rail_class": "main line",
                     "parcel.rail_line": "WICHITA FALLS", "parcel.in_military": "NONE"})
check(_rl.startswith("BNSF main line (WICHITA FALLS) 0.6 mi") and "not a distance" in _rl,
      "the rail line names the railroad, the class and the subdivision, and says a spur is not a distance")
_al = _sl.airport_line({"parcel.airport_m": 15800.0, "parcel.airport_name": "Llano Municipal Airport",
                        "parcel.airport_faa": "AQO"})
check(_al.startswith("Llano Municipal Airport (AQO) 9.8 mi") and "runway" in _al,
      "the airport line carries the FAA code and says runway length is not on the layer")
check("INSIDE Fort Hood" in _sl.airport_line({"parcel.airport_m": 3000.0, "parcel.in_military": "Fort Hood"}),
      "a parcel inside an installation says so on the airport/military row")
_rf = _is.score_freight({**_irec, "parcel.rail_m": 600.0, "parcel.rail_owner": "UP",
                         "parcel.rail_class": "industrial lead", "parcel.in_military": "NONE"})
_nf = _is.score_freight({**_irec, "parcel.in_military": "NONE"})
_uf = _is.score_freight(_irec)
check(_rf.value > _nf.value and any("switch agreement" in d for d in _rf.drivers),
      "rail within a kilometre lifts freight and says a spur is a switch agreement")
check(any("no active rail" in p for p in _nf.penalties) and any("unmeasured" in p for p in _uf.penalties)
      and _uf.confidence < _nf.confidence,
      "no rail within 25 mi is a penalty; rail never measured is lower confidence, not a penalty")
check(_is.card({**_irec, "parcel.in_military": "NONE"})["rail"] == "no active rail line within 25 mi"
      and "rail" not in _is.card({**_irec, "parcel.in_military": "NONE"})["not_measured"]
      and "rail" in _is.card(_irec)["not_measured"],
      "the card's rail row and its not-measured list agree about whether rail was looked at")

# value leads carry the same lines from the vet file
_vet = {"verdict": "CLEAR",
        "site": {"parcel.water_ccn": "KINGSLAND WSC", "parcel.sewer_ccn": "NONE",
                 "parcel.highway_m": 1900.0, "parcel.highway_name": "SH 29",
                 "parcel.in_city": "NONE", "parcel.etj_of": "NONE"}}
_vp = lead_feature(_t, 1, _vet)["properties"]
check(_vp["utilities"].startswith("water: KINGSLAND WSC CCN") and "SH 29" in _vp["highway"]
      and "county platting" in _vp["city"],
      "a vetted value lead shows the intake lines the vet carried over")
check("soil" not in _vp and "growth" not in _vp,
      "...and unmeasured passes stay absent, not blank")
_ccn = lead_feature({**_t, "water_strategy": "public_water_ccn",
                     "water_utility": "KINGSLAND WSC", "by_right_lots": 10,
                     "public_water_lots": 5, "public_water_min_ac": 1.0}, 1)["properties"]
check(_ccn["if_public_water"].startswith("scored on a public supply")
      and "KINGSLAND WSC" in _ccn["if_public_water"]
      and "5 lots on a private well" in _ccn["if_public_water"],
      "a lead inside a water CCN says it was scored on a public supply and what "
      "a well would yield instead")
_ccn0 = lead_feature({**_t, "water_strategy": "public_water_ccn",
                      "water_utility": "KINGSLAND WSC"}, 1)["properties"]
check("scored on a public supply" in _ccn0["if_public_water"]
      and "main at the fence" in _ccn0["if_public_water"],
      "...and says so even where the county has no rule for the well side")

for probe in ("app/leads_energy_midland.geojson", "app/leads_solar_crockett.geojson",
              "app/leads_industrial_wise.geojson"):
    rc = subprocess.run(["git", "check-ignore", "-q", probe],
                        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).returncode
    check(rc == 0, f"{probe} is gitignored (StratMap-derived — never committed)")

# The per-parcel live route: the county file's own CCN stamp (ccn_bulk, from
# the PUC layer the live connector queries) answers offline what the live
# connector answers online, with the live connector's asymmetry — a hit sets
# public_water_ccn, the pass's "NONE" fills nothing.
print("stamped CCN -> water strategy on the live route")
import tempfile as _tf3                                  # noqa: E402
from landingest import LocalCadConnector, ParcelRef      # noqa: E402
with _tf3.TemporaryDirectory() as _d:
    json.dump({"A-1": {"parcel.gross_acres": 12.0, "parcel.water_ccn": "AQUA TEXAS INC",
                       "parcel.water_ccn_no": "13203"},
               "A-2": {"parcel.gross_acres": 12.0, "parcel.water_ccn": "NONE"},
               "A-3": {"parcel.gross_acres": 12.0}},
              open(os.path.join(_d, "Testland.json"), "w"))
    _lc = LocalCadConnector(); _lc.DIR = _d
    _hit = _lc.fetch(ParcelRef(county="Testland", apn="A-1"))
    check(_hit.get("parcel.water_strategy") is not None
          and _hit["parcel.water_strategy"].value == "public_water_ccn"
          and "13203" in _hit["parcel.water_strategy"].source,
          "a stamped CCN hit fills public_water_ccn with the certificate in its provenance")
    check("parcel.water_strategy" not in _lc.fetch(ParcelRef(county="Testland", apn="A-2")),
          "the pass's NONE (checked, outside) fills nothing — a miss proves nothing")
    check("parcel.water_strategy" not in _lc.fetch(ParcelRef(county="Testland", apn="A-3")),
          "an unstamped record fills nothing")
    check("parcel.water_ccn" not in _hit, "the raw stamp itself is not an ingest target")

# The Geologic Atlas pass: the sheet's own words -> a lithology class a pad
# budget can use, the first clause that names a rock, one sentence in the
# popup, and single-digit moves in the buildable sub-score at lower confidence.
print("geology: lithology class, description clause, line and sub-score")
_gb = _mod("geology_bulk")
check(_gb.lithology_class("limestone, dolomite, and chert; limestone aphanitic") == "limestone",
      "Edwards: limestone")
check(_gb.lithology_class("shale and limestone. Upper part-shale, compact") == "shale or clay",
      "Eagle Ford: the first-named rock wins — shale before limestone")
check(_gb.lithology_class("Flood-plain deposits, includes indistinct low terrace deposits; gravel, sand") == "alluvium",
      "Qal: flood-plain deposits are alluvium, not the gravel named later")
check(_gb.lithology_class("Gravel, sand, silt, and clay; contiguous terraces") == "sand and gravel",
      "Qt: a terrace leads with gravel")
check(_gb.lithology_class("Sandstone, fine grained, and sandy shale") == "sandstone",
      "'sand' inside 'sandstone' is sandstone, not loose sand")
check(_gb.lithology_class("Gypsum, anhydrite, and red shale") == "evaporite",
      "Permian gypsum beds are evaporite before they are shale")
check(_gb.lithology_class("Granite, coarse grained, pink") == "igneous or metamorphic rock",
      "Town Mountain Granite is hard rock")
check(_gb.lithology_class("body of water", "water") == "water" and _gb.lithology_class("", "Cretaceous") is None,
      "water is water; a description naming no rock classifies as nothing")
check(_gb.lithology_text("Lower part does not crop out within Waco Sheet. Limestone, clay, marl, and sand; limestone, fine grained")
      == "Limestone, clay, marl, and sand",
      "the popup clause is the first one that names a rock, not the sheet's aside")
check(_gb.lithology_text("Flood-plain deposits, includes indistinct low terrace deposits; gravel, sand, silt")
      == "Flood-plain deposits, includes indistinct low terrace deposits",
      "a clause ends at the semicolon")
check(len(_gb.lithology_text("limestone " * 40)) <= 141 and _gb.lithology_text("limestone " * 40).endswith("…"),
      "a long clause is cut at a word boundary and marked")
check(_gb.lithology_text(None) is None and _gb.lithology_text("") is None, "no description, no clause")
check(_gb.lithology_text('The nonstippled areas, are "dominantly clay and mud of low permeability, high water-holding capacity, poor drainage"; stippled areas are sand')
      == "Dominantly clay and mud of low permeability, high water-holding capacity, poor drainage",
      "a sheet's aside before the rock is dropped and the quote reads as the rock")
_geo = {"parcel.rock_formation": "Edwards Limestone", "parcel.rock_period": "Cretaceous",
        "parcel.lithology": "Limestone, dolomite, and chert", "parcel.fault_m": 320.0}
_gl = _sl.geology_line(_geo)
check("Edwards Limestone (Cretaceous)" in _gl and "Limestone, dolomite, and chert" in _gl
      and "mapped fault 320 m" in _gl and "1:250,000" in _gl and "not a boring log" in _gl,
      "geology line: formation, period, lithology, fault, and the scale caveat")
check(_sl.geology_line({"parcel.collapse_structure": "Collapse structure"}) is not None
      and "geotechnical before a pad" in _sl.geology_line({"parcel.collapse_structure": "Collapse structure"}),
      "a collapse structure alone is a line, and it says what to do")
check(_sl.geology_line({"parcel.fault_m": 100.0}) is None, "a fault with no formation is not a geology line")
check(all(f in _sl.SITE_FIELDS for f in _gb.FIELDS), "every geology field the pass stamps travels with the vet file")
check("geology" in _sl.LINES, "the geology line is in the registry the exports and the popup share")
import industrialscore as _isc                            # noqa: E402
_base = {"parcel.sfha_fraction": 0.0, "parcel.avg_slope_pct": 1.0}
_b0 = _isc.score_buildable(_base)
_bclay = _isc.score_buildable({**_base, "parcel.lithology_class": "shale or clay"})
_bsand = _isc.score_buildable({**_base, "parcel.lithology_class": "sand and gravel"})
check(_bclay.value < _b0.value < _bsand.value and _b0.value - _bclay.value <= 10,
      "expansive clay costs single digits, sand and gravel earns a few, against the same flood and slope")
check(_bclay.confidence < _b0.confidence and any("1:250,000" in x for x in _bclay.penalties),
      "a lithology from a 1:250,000 map costs confidence and says its scale")
_bcoll = _isc.score_buildable({**_base, "parcel.collapse_structure": "Collapse structure"})
check(_bcoll.value < _b0.value - 10 and any("geotechnical" in x for x in _bcoll.penalties),
      "a mapped collapse structure is a real deduction and a named next step")
_bfault = _isc.score_buildable({**_base, "parcel.fault_m": 120.0})
check(_bfault.value == _b0.value and any("aseismic" in x for x in _bfault.drivers),
      "a mapped fault is a note, not a deduction")
check(_isc.score_buildable({"parcel.lithology_class": "limestone"}).value is not None,
      "geology alone is enough to score buildable (at low confidence)")

# Opportunity Zones: a designation is a line and a cost-of-equity bonus; the
# pass's NONE (checked, outside) and an unstamped parcel both say nothing.
print("incentives: Opportunity Zone line and cost bonus")
_ib = _mod("designations_bulk")
check(_ib.designation([{"GEOID": "48453001100", "RURAL": "N"}]) == "urban"
      and _ib.designation([{"GEOID": "48019950300", "RURAL": "Y"}]) == "rural"
      and _ib.designation([]) == "NONE",
      "HUD's Rural flag becomes rural/urban; no hit is the checked-and-outside marker")
_ol = _sl.incentives_line({"parcel.opportunity_zone": "rural"})
check(_ol is not None and "Opportunity Zone (rural)" in _ol and "not a grant" in _ol,
      "the line names the designation and says what it is not")
check(_sl.incentives_line({"parcel.opportunity_zone": "NONE"}) is None and _sl.incentives_line({}) is None,
      "NONE and unstamped are both silent — absence of this designation is not 'no incentives'")
check("incentives" in _sl.LINES and "parcel.opportunity_zone" in _sl.SITE_FIELDS,
      "the incentives line is in the registry and its field travels with the vet file")
_c0 = _isc.score_cost({"parcel.land_value": 200000, "parcel.gross_acres": 40})
_coz = _isc.score_cost({"parcel.land_value": 200000, "parcel.gross_acres": 40, "parcel.opportunity_zone": "urban"})
_cno = _isc.score_cost({"parcel.land_value": 200000, "parcel.gross_acres": 40, "parcel.opportunity_zone": "NONE"})
check(_coz.value > _c0.value and _cno.value == _c0.value and any("Opportunity Zone" in d for d in _coz.drivers),
      "a designation lifts the cost sub-score; NONE scores exactly as unstamped")

# Pipelines statewide: the utilities line carries the nearest gas line and a
# measured absence, the chain runs rrc_infra_bulk as a pass, and its paging
# stops on the server's transfer-limit flag rather than on a short page.
print("pipelines: utilities line, chain pass, paging")
_ul = _sl.utilities_line({"parcel.water_ccn": "AQUA TEXAS INC", "parcel.gas_pipeline_m": 1840.0,
                          "parcel.gas_pipeline_commodity": "Natural Gas", "parcel.pipeline_checked_m": 25000.0})
check("natural gas pipeline 1.8 km" in _ul and "tap to negotiate" in _ul,
      "a gas line within reach is named by commodity and called a negotiation")
_ul2 = _sl.utilities_line({"parcel.water_ccn": "NONE", "parcel.pipeline_checked_m": 25000.0})
check("no gas pipeline within 25 km" in _ul2, "searched-and-found-nothing is said, not left blank")
check(_sl.utilities_line({"parcel.pipeline_checked_m": 25000.0}) is not None
      and _sl.utilities_line({}) is None,
      "the pipeline pass alone is a utilities line; an unstamped parcel has none")
_ic = _mod("intake_chain")
check("pipelines" in _ic.PASSES and _ic.ORDER.index("pipelines") > _ic.ORDER.index("geology")
      and _ic.ORDER.index("pipelines") < _ic.ORDER.index("flood"),
      "the chain runs the pipeline pass, network-heavy, after geology and before flood")
_ri = _mod("rrc_infra_bulk")
check(_ri._more({"exceededTransferLimit": True}, [1] * 900) and _ri._more({}, [1] * _ri.PAGE)
      and not _ri._more({}, [1] * 900) and not _ri._more({"exceededTransferLimit": True}, []),
      "paging continues on the transfer-limit flag or a full page, and stops on a short page or none")

# Nonattainment: the worst-classified area over the point, one sentence that
# says what it costs and whom, attainment said out loud, a small momentum move.
print("air quality: nonattainment stamp, line and momentum")
_na = _ib.nonattainment([{"AREA": "Dallas-Fort Worth", "POLLUTANT": "8-hour ozone", "STANDARD": "2015 NAAQS", "CLASS": "Serious"},
                         {"AREA": "Dallas-Fort Worth", "POLLUTANT": "8-hour ozone", "STANDARD": "2008 NAAQS", "CLASS": "Severe"}])
check(_na.startswith("Dallas-Fort Worth — 8-hour ozone (2008 NAAQS), Severe"),
      "several areas over one point: the worst classification is the stamp")
check(_ib.nonattainment([]) == "NONE", "no area is the checked-and-outside marker")
_al = _sl.air_line({"parcel.nonattainment": _na})
check("Severe nonattainment" in _al and "offsets and LAER" in _al and "not a prohibition" in _al,
      "the air line names the area and says offsets are a cost, not a bar")
check("attainment" in _sl.air_line({"parcel.nonattainment": "NONE"}) and _sl.air_line({}) is None,
      "NONE is said as attainment; unstamped is silent")
check("air" in _sl.LINES and "parcel.nonattainment" in _sl.SITE_FIELDS, "the air line is registered and its field travels")
_m0 = _isc.score_momentum({"parcel.growth_score": 50.0})
_ms = _isc.score_momentum({"parcel.growth_score": 50.0, "parcel.nonattainment": _na})
_mm = _isc.score_momentum({"parcel.growth_score": 50.0, "parcel.nonattainment": "El Paso — PM10 (1987 NAAQS), Moderate"})
_mn = _isc.score_momentum({"parcel.growth_score": 50.0, "parcel.nonattainment": "NONE"})
check(_ms.value < _mm.value < _m0.value == _mn.value and _m0.value - _ms.value <= 6,
      "Severe costs more than Moderate, both single digits; NONE scores as unstamped")

# The Green Book county list is the source the map service could not serve;
# pin the parse on the page's own shape, including the partial-county mark.
print("Green Book county list parse")
_baq = _mod("build_air_quality")
_gb = _baq.parse_green_book(
    "<h2>NEW MEXICO</h2><tr><td>Dona Ana County</td><td>8-Hour Ozone (2015)</td><td></td><td></td><td></td>"
    "<td>El Paso-Las Cruces, NM-TX - (Marginal)</td></tr>"
    "<h2>TEXAS</h2>"
    "<tr><td>Rusk County</td><td>Sulfur Dioxide (2010)</td><td></td><td>*</td><td></td>"
    "<td>Rusk and Panola Counties, TX</td></tr>"
    "<tr><td>Tarrant County</td><td>8-Hour Ozone (2008)</td><td></td><td></td><td></td>"
    "<td>Dallas-Fort Worth, TX - (Severe 15)</td><td>8-Hour Ozone (2015)</td><td></td><td></td><td></td>"
    "<td>Dallas-Fort Worth, TX - (Serious)</td></tr>"
    "<tr><td>Harris County</td><td>8-Hour Ozone (2015)</td><td></td><td></td><td></td>"
    "<td>Atlanta, GA - (Marginal)</td></tr><h2>UTAH</h2><tr><td>Davis County</td><td>8-Hour Ozone (2015)</td>"
    "<td></td><td></td><td></td><td>Northern Wasatch Front, UT - (Moderate)</td></tr>")
check([(r["county"], r["pollutant"], r["standard"], r["cls"], r["part"]) for r in _gb] == [
      ("Rusk", "Sulfur Dioxide", "2010 NAAQS", None, True),
      ("Tarrant", "8-Hour Ozone", "2008 NAAQS", "Severe 15", False),
      ("Tarrant", "8-Hour Ozone", "2015 NAAQS", "Serious", False)],
      "county, pollutant, standard, classification and the partial mark parse; the GA area and the "
      "NM county of a NM-TX area (outside the Texas section) are dropped")
check(_ib.nonattainment([{"AREA": "Rusk and Panola Counties", "POLLUTANT": "Sulfur Dioxide", "STANDARD": "2010 NAAQS",
                          "CLASS": None, "PART": True}]).endswith("(part of the county)"),
      "a partial-county designation says so on the stamp")

# Traffic: the station's count, said as the station's; a measured absence;
# the five-year change moves momentum a little either way.
print("traffic: route sign, line, momentum")
_bt = _mod("build_traffic"); _tb = _mod("traffic_bulk")
check(_bt.pretty_road("SH0006") == "SH 6" and _bt.pretty_road("US0287") == "US 287"
      and _bt.pretty_road("FM1431") == "FM 1431" and _bt.pretty_road("IH0035E") == "IH 35E"
      and _bt.pretty_road(None) is None,
      "TxDOT route codes read as signs")
check(_tb.growth_pct(13000, 10793) == 20.4 and _tb.growth_pct(500, 0) is None and _tb.growth_pct(None, 5) is None,
      "five-year change is a percentage of the earlier count, and needs one")
_tl = _sl.traffic_line({"parcel.aadt": 13000, "parcel.aadt_year": 2025, "parcel.aadt_road": "SH 6",
                        "parcel.aadt_m": 640.0, "parcel.aadt_5yr_pct": 20.4, "parcel.aadt_checked_m": 3000.0})
check("SH 6 13,000 vehicles/day (2025)" in _tl and "station 640 m away" in _tl and "+20% over 5 yr" in _tl
      and "not this frontage" in _tl,
      "the traffic line: road, count, year, distance, change, and whose count it is")
check("no TxDOT count station within 3 km" in _sl.traffic_line({"parcel.aadt_checked_m": 3000.0})
      and _sl.traffic_line({}) is None,
      "searched-and-found-nothing is said; unstamped is silent")
check("traffic" in _sl.LINES and all(f in _sl.SITE_FIELDS for f in _tb.FIELDS),
      "the traffic line is registered and every stamped field travels")
_t0 = _isc.score_momentum({"parcel.growth_score": 50.0})
_tup = _isc.score_momentum({"parcel.growth_score": 50.0, "parcel.aadt_5yr_pct": 21.0, "parcel.aadt_road": "US 287"})
_tdn = _isc.score_momentum({"parcel.growth_score": 50.0, "parcel.aadt_5yr_pct": -12.0})
_tfl = _isc.score_momentum({"parcel.growth_score": 50.0, "parcel.aadt_5yr_pct": 4.0})
check(_tup.value > _t0.value == _tfl.value > _tdn.value and _tup.value - _t0.value <= 3
      and any("US 287" in d for d in _tup.drivers),
      "a strong five-year rise earns three points and names the road; flat earns nothing; a fall costs three")

# The electric utility: both certificated names, said before the wires,
# never scored, and HIFLD's gap named where nothing is mapped.
print("electric utility: territory stamp, power line, power driver")
_be = _mod("build_electric")
check(_be.pretty("PEDERNALES ELECTRIC COOP, INC") == "Pedernales Electric Coop, Inc"
      and _be.pretty("TEXAS-NEW MEXICO POWER CO") == "Texas-New Mexico Power Co"
      and _be.pretty("CITY OF SAN ANTONIO - (TX)") == "City Of San Antonio"
      and _be.pretty("ONCOR ELECTRIC DELIVERY COMPANY LLC") == "Oncor Electric Delivery Company LLC"
      and _be.pretty("ENTERGY TEXAS INC.") == "Entergy Texas Inc",
      "utility names read as names: hyphens, the state tag, LLC, a trailing period")
check(_ib.utility([{"NAME": "Oncor Electric Delivery Company LLC", "TYPE": "investor owned"},
                   {"NAME": "Denton County Elec Coop, Inc", "TYPE": "cooperative"}])
      == ("Oncor Electric Delivery Company LLC / Denton County Elec Coop, Inc", "investor owned")
      and _ib.utility([]) == ("NONE", None),
      "dual-certificated ground keeps both names; nothing is the checked marker")
_pl = _sl.power_line({"parcel.electric_utility": "Pedernales Electric Coop, Inc", "parcel.electric_utility_type": "cooperative",
                      "parcel.grid_hv_m": 320.0, "parcel.grid_hv_kv": 138.0})
check(_pl.startswith("utility: Pedernales Electric Coop, Inc (cooperative)") and "138-kV transmission" in _pl
      and "not hosting capacity" in _pl,
      "the power line leads with the utility and keeps the wires sentence")
# HIFLD's transmission layer writes -999999 where the voltage is unrecorded.
# Stamped raw it reached the popup as "distribution only — -999,999 kV" on
# 23,033 parcels in 41 counties (Bexar and Dallas among them), because every
# reader tested the value for truthiness and -999999 is true.
check(_ls.volts(-999999) is None and _ls.volts(0) is None and _ls.volts(-1) is None,
      "a voltage at or below zero is the absence of a voltage, not a small one")
check(_ls.volts(138) == 138.0 and _ls.volts("345") == 345.0, "a real voltage reads through")
_sent = {"parcel.electric_utility": "Oncor", "parcel.grid_line_m": 4012.0, "parcel.grid_line_kv": -999999}
check("voltage unknown" in _sl.power_line(_sent) and "-999" not in _sl.power_line(_sent),
      "the sentinel reads as an unknown voltage, not as a number: " + _sl.power_line(_sent))
check("4,012 m" in _sl.power_line(_sent) or "4012" in _sl.power_line(_sent),
      "...and the distance, which the source did record, still stands")
check("138 kV" in _sl.power_line({**_sent, "parcel.grid_line_kv": 138}),
      "a recorded voltage is unaffected")
check("omits AEP Texas" in _sl.power_line({"parcel.electric_utility": "NONE"})
      and "not a rate" in _sl.power_line({"parcel.electric_utility": "Oncor Electric Delivery Company LLC"})
      and _sl.power_line({}) is None,
      "no territory names the layer's gap; a territory alone is a line that disclaims rate and capacity")
_pw0 = _isc.score_power({"parcel.grid_hv_m": 320.0, "parcel.grid_hv_kv": 138.0})
_pwc = _isc.score_power({"parcel.grid_hv_m": 320.0, "parcel.grid_hv_kv": 138.0,
                         "parcel.electric_utility": "Oncor Electric Delivery Company LLC", "parcel.electric_utility_type": "investor owned"})
_pwk = _isc.score_power({"parcel.grid_hv_m": 320.0, "parcel.grid_hv_kv": 138.0,
                         "parcel.electric_utility": "Pedernales Electric Coop, Inc", "parcel.electric_utility_type": "cooperative"})
check(_pw0.value == _pwc.value == _pwk.value and any("competitive area" in d for d in _pwc.drivers)
      and any("one supplier" in d for d in _pwk.drivers),
      "the utility is named — competitive or single supplier — and never moves the power score")
check("parcel.electric_utility" in _sl.SITE_FIELDS and "parcel.electric_utility_type" in _sl.SITE_FIELDS,
      "both utility fields travel with the vet file")

# Property tax: the known units summed, the special districts named as not
# counted, an ambiguous name left unmatched rather than guessed.
print("property tax: landtax lookup, line, card")
import landtax as _lt                                     # noqa: E402
import tempfile as _tf4                                   # noqa: E402
_tt = {"year": 2025, "units": {"150-000-00": ["Llano", 0.25953], "150-901-02": ["Llano ISD", 0.7843],
                               "150-102-03": ["Llano", 0.5387], "246-283-04": ["7S Ranch MUD", 0.0],
                               "027-000-00": ["Bell", 0.3], "027-903-02": ["Killeen ISD", 1.0],
                               "220-000-00": ["Tarrant", 0.2], "220-115-03": ["Hudson Oaks", 0.3],
                               "003-000-00": ["Angelina", 0.4], "003-105-03": ["Hudson", 0.2], "184-104-03": ["Hudson", 0.25]},
       "county_code": {"Llano": "150", "Bell": "027", "Tarrant": "220", "Angelina": "003"}}
with _tf4.TemporaryDirectory() as _d:
    _tp = os.path.join(_d, "tax_rates.json"); json.dump(_tt, open(_tp, "w"))
    _r = _lt.rates_for("Llano", in_city="Llano", school_district="Llano ISD", path=_tp)
    check(_r and abs(_r["total"] - 1.58253) < 1e-6 and _r["units"][2].startswith("Llano (city)") and not _r["missing"],
          "county + ISD + city sum, per $100, with the units named")
    check(_lt.rates_for("Llano", in_city="NONE", school_district=None, path=_tp)["total"] == 0.25953,
          "outside every city with no district read: the county rate alone")
    _amb = _lt.rates_for("Bell", in_city="Hudson", school_district="Killeen ISD", path=_tp)
    check(_amb["city"] is None and "city" in _amb["missing"] and abs(_amb["total"] - 1.3) < 1e-9,
          "a city name filed under two other counties is left unmatched, not guessed")
    check(_lt.rates_for("Angelina", in_city="Hudson", path=_tp)["city"] == 0.2,
          "the same name is matched when one of them is filed under the parcel's county")
    check(_lt.rates_for(None, path=_tp) is None and _lt.rates_for("Atlantis", path=_tp) is None,
          "no county, or a county the report lacks, is no line")
check(os.path.exists(_lt._TABLE) and (_lt.load() or {}).get("year", 0) >= 2024 and len(_lt.load()["county_code"]) == 254,
      "the committed table is the Comptroller's current report with every county")
_tl2 = _sl.tax_line({"parcel.county": "Llano", "parcel.in_city": "Llano", "parcel.school_district": "Llano ISD",
                     "parcel.land_value": 80000})
check(_tl2 is not None and _tl2.startswith("1.58% — Llano County") and "$1,266/yr" in _tl2
      and "not counted" in _tl2,
      "the tax line: rate, units, dollars on the land value, and what is not counted")
check(_sl.tax_line({"parcel.in_city": "Llano"}) is None, "no county on the record, no tax line")
_ptx = _isc.property_tax({"parcel.county": "Wise", "parcel.school_district": "Decatur ISD", "parcel.land_value": 670000})
check(_ptx and _ptx["rate_pct"] > 1.0 and _ptx["annual_on_land_value"] > 6000 and "not counted" in _ptx["basis"],
      "the industrial card carries the rate and the dollars with their basis")
check("property_tax" in _isc.card({"parcel.gross_acres": 40.0, "parcel.highway_m": 900.0, "parcel.county": "Wise"}),
      "card() includes property_tax")
check(json.loads(lcl.site_document({"parcel.water_ccn": "AQUA TEXAS INC"}, "Comal"))["county"] == "Comal"
      and lcl.site_document({}, "Comal") is None,
      "the DB site document carries the county when a pass has stamped the parcel, and a county alone is not a document")

# The manifest under three exporters at once: every county's entry survives,
# and the file is never half-written.
print("manifest under concurrent exporters")
import subprocess as _sp5, tempfile as _tf5                # noqa: E402
with _tf5.TemporaryDirectory() as _d:
    _mp = os.path.join(_d, "datasets.json")
    _code = ("import sys; sys.path.insert(0, %r); import export_scored as es; "
             "es.update_manifest(%r, {'key': 'k' + sys.argv[1], 'county': 'C' + sys.argv[1], 'strategy': 's'})"
             % (os.path.dirname(os.path.abspath(__file__)), _mp))
    _procs = [_sp5.Popen([sys.executable, "-c", _code, str(i)]) for i in range(8)]
    _rcs = [p.wait() for p in _procs]
    _keys = sorted(i["key"] for i in json.load(open(_mp)))
    check(all(rc == 0 for rc in _rcs) and _keys == sorted(f"k{i}" for i in range(8)),
          "eight concurrent upserts all land, none clobbered")
check("fcntl.flock" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_scored.py")).read()
      and "os.replace(tmp, path)" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_scored.py")).read(),
      "the manifest write is locked and atomic")

print("leads manifest under concurrent exporters")
with _tf5.TemporaryDirectory() as _d:
    _lm = os.path.join(_d, "leads.json")
    _code = ("import sys; sys.path.insert(0, %r); import export_leads as el; "
             "el.write_manifest(%r, [{'key': 'leads_k' + sys.argv[1], 'county': 'C' + sys.argv[1], 'strategy': 'value_leads', 'count': 1}])"
             % (os.path.dirname(os.path.abspath(__file__)), _lm))
    _procs = [_sp5.Popen([sys.executable, "-c", _code, str(i)]) for i in range(8)]
    _rcs = [p.wait() for p in _procs]
    _keys = sorted(i["key"] for i in json.load(open(_lm)))
    check(all(rc == 0 for rc in _rcs) and _keys == sorted(f"leads_k{i}" for i in range(8)),
          "eight concurrent lead exporters all land in leads.json")
for _f in ("export_industrial_leads.py", "export_energy_leads.py", "export_solar_leads.py", "export_leads.py"):
    _src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), _f)).read()
    check("write_manifest(man, entries)" in _src and 'with open(man, "w"' not in _src,
          f"{_f} writes leads.json only through the locked writer")

# The big-county lock is about memory, and a gzipped county's file size is
# a tenth of its memory: the test reads it back up before deciding.
print("big county rule")
import gzip as _gz6, tempfile as _tf6                     # noqa: E402
with _tf6.TemporaryDirectory() as _d:
    _small = os.path.join(_d, "Small.json"); open(_small, "wb").write(b"x" * (10 * 1048576))
    _bigp = os.path.join(_d, "Big.json"); open(_bigp, "wb").write(b"x" * int(_ic.BIG_MB * 1048576) + b"x")
    _gzp = os.path.join(_d, "Gz.json")
    with _gz6.open(_gzp, "wb") as _fh: _fh.write(os.urandom(int(_ic.BIG_MB / _ic.GZ_RATIO * 1048576) + 4096))
    _gzs = os.path.join(_d, "GzSmall.json")
    with _gz6.open(_gzs, "wb") as _fh: _fh.write(os.urandom(2 * 1048576))
    check(not _ic.is_big(_small) and _ic.is_big(_bigp), "a plain file is big past BIG_MB")
    check(_ic.is_big(_gzp) and not _ic.is_big(_gzs),
          "a gzipped file is judged by its size times GZ_RATIO — a finished small county is not big")

# The soil pass's bulk tree lookup answers exactly what the ring walk did:
# a point in a square, a point in a hole, a point in no polygon, a point in
# the second polygon of a multipolygon.
print("soil index: tree equals grid")
_sq = _sb.parse_wkt("POLYGON ((0 0, 1 0, 1 1, 0 1, 0 0))")
_holed = _sb.parse_wkt("MULTIPOLYGON (((2 2, 3 2, 3 3, 2 3, 2 2), (2.2 2.2, 2.8 2.2, 2.8 2.8, 2.2 2.8, 2.2 2.2)), ((5 5, 6 5, 6 6, 5 6, 5 5)))")
_polys = [("A", _sq, _sb._bbox(_sq)), ("B", _holed, _sb._bbox(_holed))]
_qx = [0.5, 2.5, 2.1, 5.5, 9.0]; _qy = [0.5, 2.5, 2.1, 5.5, 9.0]
_g = _sb.Grid(_polys).lookup_many(_qx, _qy); _t = _sb.TreeIndex(_polys).lookup_many(_qx, _qy)
check(_g == ["A", None, "B", "B", None] and _t == _g,
      f"tree and grid agree: inside, in the hole, in the ring, in the second part, outside ({_t})")
check(_sb.TreeIndex([]).lookup_many([1.0], [1.0]) == [None] and _sb.make_index(_polys).lookup_many([0.5], [0.5]) == ["A"],
      "an empty survey answers None; make_index hands back a working index")

# The city pass's tree index answers what the edge search and the ring walk
# did: inside the city, in its ETJ at the boundary distance, beyond it, and
# the nearest reaching city where two overlap.
print("city index: tree equals edge search")
_cb2 = _mod("city_bulk")                                  # _cb is rebound above
_sqA = {"type": "Feature", "properties": {"NAME": "Alpha", "POP2020": 1000},
        "geometry": {"type": "Polygon", "coordinates": [[[-98.00, 30.00], [-97.99, 30.00], [-97.99, 30.01], [-98.00, 30.01], [-98.00, 30.00]]]}}
_sqB = {"type": "Feature", "properties": {"NAME": "Bravo", "POP2020": 30000},
        "geometry": {"type": "Polygon", "coordinates": [[[-97.95, 30.00], [-97.94, 30.00], [-97.94, 30.01], [-97.95, 30.01], [-97.95, 30.00]]]}}
_qx = [-97.995, -97.9885, -97.97, -97.96, -97.90]; _qy = [30.005, 30.005, 30.005, 30.005, 30.03]
_ci = _cb2.CityIndex([_sqA, _sqB], 30.005).classify(_qx, _qy)
_ed = _cb2.Boundaries([_sqA, _sqB], 30.005).etj(_qx, _qy)
check(_ci[0][0] == {"Alpha"} and _ci[0][1] is not None and _ci[1][0] is None and _ci[1][1][0] == "Alpha"
      and 100 < _ci[1][1][1] < 200 and _ci[2][1][0] == "Bravo" and _ci[3][1][0] == "Bravo" and _ci[4][1] is None,
      f"inside Alpha; 145 m outside is Alpha's ETJ; further east only Bravo's 2-mile radius reaches; far away none ({[c[1] for c in _ci]})")
check(all((a is None) == (b is None) and (a is None or (a[0] == b[0] and abs(a[1] - b[1]) < 1.0))
          for (inside, a), b in zip(_ci, _ed) if inside is None),
      "outside city limits — where the pass uses it — the tree's ETJ city and distance match the "
      "edge search within a metre (inside, the tree says 0 and the pass says in_city)")

# polytree: the one bulk lookup zoning, growth and schools now share —
# inside, in a hole, in a second part, outside, dropped by the county box;
# and the ring-walk fallback gives the same answers without shapely.
print("polytree: bulk lookup equals the ring walk")
_pt = _mod("polytree")
_ptf = [{"geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]]}, "bbox": [0, 0, 1, 1], "properties": {"n": "A"}},
        {"geometry": {"type": "MultiPolygon", "coordinates": [[[[2, 2], [3, 2], [3, 3], [2, 3], [2, 2]], [[2.2, 2.2], [2.8, 2.2], [2.8, 2.8], [2.2, 2.8], [2.2, 2.2]]],
                                                              [[[5, 5], [6, 5], [6, 6], [5, 6], [5, 5]]]]}, "bbox": [2, 2, 6, 6], "properties": {"n": "B"}},
        {"geometry": {"type": "Polygon", "coordinates": [[[40, 40], [41, 40], [41, 41], [40, 41], [40, 40]]]}, "bbox": [40, 40, 41, 41], "properties": {"n": "FAR"}}]
_px = [0.5, 2.5, 2.1, 5.5, 9.0, 40.5]; _py = [0.5, 2.5, 2.1, 5.5, 9.0, 40.5]
_want = ["A", None, "B", "B", None, "FAR"]
check([h and h["n"] for h in _pt.PolyTree(_ptf).first_many(_px, _py)] == _want,
      f"tree: inside, hole, ring, second part, outside, far ({[h and h['n'] for h in _pt.PolyTree(_ptf).first_many(_px, _py)]})")
check([h and h["n"] for h in _pt.PolyTree(_ptf, bbox=(0, 0, 10, 10)).first_many(_px, _py)] == _want[:5] + [None],
      "a county box drops the polygon that cannot touch it")
_walk = _pt.PolyTree.__new__(_pt.PolyTree); _walk.props, _walk.geoms, _walk.tree = [], [], None
_walk._fallback = [(f["properties"], f["geometry"], f["bbox"]) for f in _ptf]
check([h and h["n"] for h in _walk.first_many(_px, _py)] == _want, "the ring-walk fallback answers the same")

# The nearest-segment and nearest-site searches: the tree answers what the
# chunked numpy search did, on random segments, sites and points, including
# the far cutoff and the within-radius count.
print("nearest: tree equals numpy")
import random as _rnd7                                     # noqa: E402
_hb = _mod("highway_bulk"); _eb = _mod("environment_bulk")
_rnd7.seed(7)
_segs = [("SH", f"SH{i}", [[-98 + _rnd7.random(), 30 + _rnd7.random()], [-98 + _rnd7.random(), 30 + _rnd7.random()]]) for i in range(60)]
_qx = [-98.5 + 2 * _rnd7.random() for _ in range(300)]; _qy = [29.5 + 2 * _rnd7.random() for _ in range(300)]
_ti = _hb.Index(_segs, 30.5); _tree_hits = _ti.nearest_many(_qx, _qy)
_ti._tree = None; _np_hits = _ti.nearest_many(_qx, _qy)
check(_ti.n == 60 and all((a is None) == (b is None) and (a is None or (a[2] == b[2] and abs(a[0] - b[0]) < 0.5))
                          for a, b in zip(_tree_hits, _np_hits))
      and any(h is None for h in _tree_hits) and any(h is not None for h in _tree_hits),
      "segments: the same nearest highway within half a metre on 300 random points, None past 25 miles")
_sites = [{"geometry": {"type": "Point", "coordinates": [-98 + _rnd7.random(), 30 + _rnd7.random()]}, "properties": {"KIND": f"k{i}"}} for i in range(80)]
_pe = _eb.Points(_sites, 30.5); _tq = _pe.query(_qx, _qy, 20000.0, 5000.0)
_pe._tree = None; _nq = _pe.query(_qx, _qy, 20000.0, 5000.0)
check(all((a[0] is None) == (b[0] is None) and (a[0] is None or (a[1] is b[1] and abs(a[0] - b[0]) < 0.5)) and a[2] == b[2]
          for a, b in zip(_tq, _nq)) and any(a[2] > 0 for a in _tq),
      "sites: the same nearest site, distance and within-5-km count on every point")

# Flood zones: a floodway share is a ban and costs like one; the 0.2% zone is
# insurance and costs a little; checked-and-clear is said; unchecked is silent.
print("flood zones: line, buildable, chain")
_fz = _mod("floodzones_bulk")
check(set(_fz.FIELD.values()) <= set(_sl.SITE_FIELDS) and "parcel.flood_zones_checked" in _sl.SITE_FIELDS
      and "floodzones" in _sl.LINES,
      "every flood-zone field travels with the vet file and the line is registered")
_fl = _sl.floodzones_line({"parcel.flood_zones_checked": True, "parcel.floodway_fraction": 0.12, "parcel.flood_500yr_fraction": 0.4})
check("floodway on 12%" in _fl and "no fill" in _fl and "0.2% annual chance zone on 40%" in _fl and "not a building ban" in _fl,
      "the line separates the ban from the insurance")
check("no floodway" in _sl.floodzones_line({"parcel.flood_zones_checked": True}) and _sl.floodzones_line({}) is None,
      "checked-and-clear is said; unchecked is silent")
_bb0 = _isc.score_buildable({"parcel.sfha_fraction": 0.3, "parcel.avg_slope_pct": 1.0})
_bfw = _isc.score_buildable({"parcel.sfha_fraction": 0.3, "parcel.avg_slope_pct": 1.0, "parcel.floodway_fraction": 0.3})
_bfw2 = _isc.score_buildable({"parcel.sfha_fraction": 0.3, "parcel.avg_slope_pct": 1.0, "parcel.floodway_fraction": 0.7})
_b5 = _isc.score_buildable({"parcel.sfha_fraction": 0.0, "parcel.avg_slope_pct": 1.0, "parcel.flood_500yr_fraction": 0.5})
check(_bfw.value < _bb0.value - 20 and _bfw2.value <= _bfw.value and any("floodway" in x for x in _bfw.penalties),
      "a floodway share is a large deduction on top of the SFHA share, larger past half the tract")
check(0 < _isc.score_buildable({"parcel.sfha_fraction": 0.0, "parcel.avg_slope_pct": 1.0}).value - _b5.value <= 5,
      "the 0.2% zone costs a few points")
check("floodzones" in _ic.PASSES and _ic.ORDER.index("floodzones") == _ic.ORDER.index("flood") + 1,
      "the chain runs flood zones right after the SFHA flood pass")
check(_fz.ZONES["floodway"].startswith("ZONE_SUBTY") and "0.2 PCT" in _fz.ZONES["500yr"],
      "the NFHL selectors name the floodway subtype and the 0.2% label")

# The floodway gate: more than half the tract in a regulatory floodway
# excludes; less passes; unmeasured passes (the vet starves it instead).
print("floodway gate")
def _fw_row(fw, checked=True):
    site = {"water_ccn": "NONE"}
    if checked:
        site["flood_zones_checked"] = True
        if fw is not None:
            site["floodway_fraction"] = fw
    return {**row_from_rec("Comal", f"FW-{fw}", REC), "site": site, "sfha_fraction": 0.3}
check("FLOODWAY_DOMINANT" in s2d.score_row(SPEC, _fw_row(0.7), "develop_and_sell_lots")["blocking"],
      "70% floodway blocks the lot strategy")
check("FLOODWAY_DOMINANT" not in s2d.score_row(SPEC, _fw_row(0.2), "develop_and_sell_lots")["blocking"],
      "20% floodway does not")
check(s2d.build_parcel(_fw_row(None, checked=False)).floodway_fraction is None
      and "FLOODWAY_DOMINANT" not in s2d.score_row(SPEC, _fw_row(None, checked=False), "develop_and_sell_lots")["blocking"],
      "unmeasured is None and passes — the vet reports it starved rather than clear")
check(s2d.build_parcel(_fw_row(None, checked=True)).floodway_fraction is None,
      "checked with no floodway share stays None on the Parcel (the pass writes no zero)")
check("FLOODWAY_DOMINANT" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "county_rules.yaml")).read(),
      "the rules file documents the gate")

print("card flood line")
check(_isc.flood_risk({"parcel.sfha_fraction": 0.3, "parcel.floodway_fraction": 0.12, "parcel.flood_500yr_fraction": 0.4})
      == "High — 30% in the FEMA floodplain · regulatory floodway on 12% (no fill, no structure) · 0.2% annual chance zone on 40%",
      "the card names the floodway and the 0.2% zone after the SFHA share")
check(_isc.flood_risk({"parcel.sfha_fraction": 0.0}) == "Low — outside the FEMA floodplain",
      "no zone shares, no extra clause")

# The live NFHL connector measures the floodway share beside the SFHA share,
# from one query, on the same sample points (the service is stubbed).
print("live NFHL connector: floodway share")
import landingest as _li                                  # noqa: E402
_sq = lambda x0, y0, x1, y1: [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]
_stub = {"features": [{"attributes": {"SFHA_TF": "T", "ZONE_SUBTY": None}, "geometry": {"rings": _sq(-98.01, 30.00, -97.99, 30.02)}},
                      {"attributes": {"SFHA_TF": "T", "ZONE_SUBTY": "FLOODWAY"}, "geometry": {"rings": _sq(-98.01, 30.00, -97.99, 30.01)}}]}
_orig = _li._http_get_json
_li._http_get_json = lambda *a, **k: _stub
try:
    _got = _li.FemaNfhlConnector().fetch(_li.ParcelRef(county="Comal", apn="X", lat=30.01, lon=-98.0, acres=200.0))
finally:
    _li._http_get_json = _orig
check(_got["parcel.sfha_fraction"].value > 0.9 and 0.3 < _got["parcel.floodway_fraction"].value < 0.7
      and "floodway" in _got["parcel.floodway_fraction"].source,
      f"a box in the SFHA whose lower half is floodway: sfha ~1, floodway ~0.5 ({_got['parcel.sfha_fraction'].value}, {_got['parcel.floodway_fraction'].value})")
check("parcel.floodway_fraction" in _li.FemaNfhlConnector.fills and _li._check("parcel.floodway_fraction"),
      "the connector declares the fill and the field is an ingest target")

# The pipeline index: the tree's nearest line and nearest gas line equal the
# ring search's on random lines and points, within the flat-earth tolerance.
print("pipeline index: tree equals ring search")
_ri2 = _mod("rrc_infra_bulk"); _rnd7.seed(11)
_feats = [{"attributes": {"STATUS": "In Service", "COMMODITY_DESCRIPTION": ("Natural Gas" if i % 3 == 0 else "Crude Oil"),
                          "DIAMETER": 6, "OPERATOR": f"OP{i}"},
           "geometry": {"paths": [[[-102 + _rnd7.random() * 0.5, 31 + _rnd7.random() * 0.5], [-102 + _rnd7.random() * 0.5, 31 + _rnd7.random() * 0.5]]]}}
          for i in range(40)]
_cli = _ri2.CommodityLineIndex(_feats)
_qx = [-102.1 + 0.7 * _rnd7.random() for _ in range(200)] + [-104.0, -100.0]
_qy = [30.9 + 0.7 * _rnd7.random() for _ in range(200)] + [33.0, 29.0]        # two points far past 25 km
_bulk = _cli.nearest_many(_qx, _qy); _one = [_cli.nearest(x, y) for x, y in zip(_qx, _qy)]
_segs7 = [(f["geometry"]["paths"][0][0], f["geometry"]["paths"][0][1], f["attributes"]) for f in _feats]
def _brute(x, y, gas_only=False):
    c = [(_ri2._seg_dist_m(x, y, p[0], p[1], q[0], q[1]), a) for p, q, a in _segs7 if not gas_only or _ri2.is_gas(a["COMMODITY_DESCRIPTION"])]
    d, a = min(c, key=lambda t: t[0])
    return None if d > _ri2.FAR_M else (d, a["OPERATOR"])
def _same(a, b):
    if (a is None) != (b is None): return False
    return a is None or (a[1][2] == b[1] and abs(a[0] - b[0]) <= max(2.0, 0.01 * a[0]))
_ref = [(_brute(x, y), _brute(x, y, True)) for x, y in zip(_qx, _qy)]
check(all(_same(t[0], r[0]) and _same(t[1], r[1]) for t, r in zip(_bulk, _ref))
      and any(t[1] is not None for t in _bulk) and any(t[0] is None for t in _bulk),
      "tree: nearest line and nearest gas line equal the brute-force answer on 202 points, None past the cutoff")
check(all(_same(o[0], r[0]) and _same(o[1], r[1]) for o, r in zip(_one, _ref)),
      "ring search (the fallback) equals the brute-force answer too — it used to stop before the gas line")

print("solar floodway")
_sb0 = _ss.score_buildable({"parcel.avg_slope_pct": 1.0, "parcel.sfha_fraction": 0.1})
_sbf = _ss.score_buildable({"parcel.avg_slope_pct": 1.0, "parcel.sfha_fraction": 0.1, "parcel.floodway_fraction": 0.4})
check(_sbf.value < _sb0.value - 20 and any("no racking" in x for x in _sbf.penalties),
      "a floodway share deducts from the solar buildable score and says why")
check(_ss.score_buildable({"parcel.floodway_fraction": 0.3}).value is not None
      and _ss.score_buildable({}).value is None,
      "a floodway share alone is a measurement; nothing is nothing")

print("farmland class")
check(_sb.RATING_FIELDS >= 7 and "m.farmlndcl" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk", "soil_bulk.py")).read(),
      "the soil ratings query carries USDA's farmland class among its fields")
check("USDA prime farmland" in _sl.soil_line({"parcel.soil_unit": "Houston Black clay", "parcel.farmland_class": "Prime farmland"})
      and "USDA" not in _sl.soil_line({"parcel.soil_unit": "Brackett-Rock outcrop complex"}),
      "the soil row names prime farmland and says nothing where the unit is not")
check("parcel.farmland_class" in _sl.SITE_FIELDS, "the farmland class travels with the vet file")

# Protected land: fee over easement over designation where PAD-US overlaps;
# fee is not for sale, an easement is a lead with the restriction said, a
# proclamation says nothing, and the park next door is a distance.
print("protected land")
_ib3 = _mod("designations_bulk")
_ph = [{"CATEGORY": "Proclamation", "NAME": "Sam Houston National Forest", "DESIGNATION": "proclamation boundary"},
       {"CATEGORY": "Fee", "NAME": "Huntsville State Park", "DESIGNATION": "state park"},
       {"CATEGORY": "Easement", "NAME": "Big Thicket easement", "DESIGNATION": "conservation easement"}]
check(_ib3.protected(_ph) == ("Huntsville State Park", "fee", "state park") and _ib3.protected([]) is None,
      "the fee parcel wins over the easement and the proclamation; nothing is None")
check("not for sale" in _sl.protected_line({"parcel.protected_area": "Huntsville State Park", "parcel.protected_area_kind": "fee", "parcel.protected_area_type": "state park"})
      and "development right was sold" in _sl.protected_line({"parcel.protected_area": "X", "parcel.protected_area_kind": "easement"})
      and "says nothing" in _sl.protected_line({"parcel.protected_area": "Sam Houston National Forest", "parcel.protected_area_kind": "proclamation"})
      and "640 m away" in _sl.protected_line({"parcel.protected_area": "Inks Lake State Park", "parcel.protected_area_m": 640.0})
      and _sl.protected_line({}) is None,
      "the line says what each kind means for a buyer; unstamped is silent")
check("protected" in _sl.LINES and all(f in _sl.SITE_FIELDS for f in ("parcel.protected_area", "parcel.protected_area_kind", "parcel.protected_area_m")),
      "the line is registered and the fields travel")
_vsrc = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk", "vet_leads.py")).read()
_isrc = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "export_industrial_leads.py")).read()
check("INSIDE_PROTECTED_AREA" in _vsrc and 'protected_area_kind") == "fee"' in _isrc,
      "the vet gates fee land out and the industrial export skips it; easements pass through")
_nt = _ib3.NearTree([{"geometry": {"type": "Polygon", "coordinates": [[[-98.00, 30.00], [-97.99, 30.00], [-97.99, 30.01], [-98.00, 30.01], [-98.00, 30.00]]]},
                      "properties": {"NAME": "Park", "CATEGORY": "Fee"}}], 30.005)
_nr = _nt.nearest_many([-97.985, -97.90], [30.005, 30.005], 1000.0)
check(_nr[0] is not None and 400 < _nr[0][0] < 600 and _nr[0][1]["NAME"] == "Park" and _nr[1] is None,
      "the park next door is a boundary distance within the cutoff; nothing past it")

# A ring set whose hole lies outside its shell (NFHL, Shelby County) must
# not throw for the whole county: the polygon is repaired and the rest of
# the county still answers.
print("flood index valid")
_tb2 = _mod("terrain_bulk")
_badrings = [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]], [[5, 5], [5.5, 5], [5.5, 5.5], [5, 5.5], [5, 5]]]   # "hole" outside the shell
_good = [[[2, 2], [3, 2], [3, 3], [2, 3], [2, 2]]]
_fi = _tb2.FloodIndex([_badrings, _good])
check(_fi.union is not None and bool(_fi.inside_many([2.5], [2.5])[0]) and not bool(_fi.inside_many([9], [9])[0]),
      "the county's index builds and answers with a broken ring set among the polygons")

# A 504 from FEMA is a dropped request, not an answer: the helper retries
# with backoff as many times as the caller asks, and only then gives up.
print("http retry")
import io as _io8
from urllib.error import HTTPError as _HE
_calls = {"n": 0}
class _FakeResp:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def getcode(self): return 200
    def read(self): return b'{"features": []}'
class _FakeOpener:
    def open(self, req, timeout=None):
        _calls["n"] += 1
        if _calls["n"] < 4:
            raise _HE(req.full_url, 504, "Gateway Time-out", {}, _io8.BytesIO(b""))
        return _FakeResp()
_orig_bo, _orig_sleep = _li.build_opener, _li.time.sleep
_li.build_opener = lambda *a, **k: _FakeOpener(); _li.time.sleep = lambda *_: None
try:
    _r6 = _li._http_get_json("https://example.invalid/q", {"f": "json"}, retries=6)
    _calls["n"] = 0
    _r1 = _li._http_get_json("https://example.invalid/q", {"f": "json"}, retries=1)
finally:
    _li.build_opener, _li.time.sleep = _orig_bo, _orig_sleep
check(_r6 == {"features": []} and _r1 is None,
      "three 504s then an answer: six retries get it, one retry gives up (None, never an empty result)")
check('retries=6' in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk", "floodzones_bulk.py")).read()
      and 'retries=6' in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk", "terrain_bulk.py")).read(),
      "the county-scale FEMA pulls ask for six retries")

print("builder retry")
_bf = _mod("build_facilities"); import time as _time9
_bcalls = {"n": 0}
class _FakeR:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return b'{"features": [1]}'
def _fake_urlopen(req, timeout=None, context=None):
    _bcalls["n"] += 1
    if _bcalls["n"] < 3:
        raise OSError("tunnel closed")
    return _FakeR()
_orig_uo, _orig_sl = _bf.urllib.request.urlopen, _time9.sleep
_bf.urllib.request.urlopen = _fake_urlopen; _time9.sleep = lambda *_: None
try:
    _bg = _bf._get("https://example.invalid/x", {"f": "json"})
    _bcalls["n"] = 0
    try:
        _bf._get("https://example.invalid/x", {"f": "json"}, retries=1); _raised = False
    except OSError:
        _raised = True
finally:
    _bf.urllib.request.urlopen = _orig_uo; _time9.sleep = _orig_sl
check(_bg == {"features": [1]} and _raised, "two dropped requests then an answer: the default retries get it; one retry raises")
check(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk", "twdb_wells_bulk.py")).read().count("retries=6") == 2,
      "both TWDB pulls ask for six retries")

print("amenity")
check(_ib3.is_amenity({"CATEGORY": "Fee", "ACRES": 640}) and not _ib3.is_amenity({"CATEGORY": "Fee", "ACRES": 0.6})
      and not _ib3.is_amenity({"CATEGORY": "Easement", "ACRES": 900}) and not _ib3.is_amenity({"CATEGORY": "Fee"}),
      "the park next door is fee or designation land of twenty acres or more; a playground or an easement is not")

print("groundwater stamp and line")
_gw = _ib3.groundwater([{"SHORTNAM": "Hill Country UWCD"}], [{"AQ_NAME": "TRINITY"}, {"AQ_NAME": "EDWARDS-TRINITY"}],
                       [{"TYPE": "Edwards Aquifer Recharge Zone"}], [{"PGMA_SHORT": "Hill Country PGMA"}])
check(_gw["parcel.gcd"] == "Hill Country UWCD" and _gw["parcel.major_aquifer"] == "Edwards-Trinity / Trinity"
      and _gw["parcel.edwards_zone"].startswith("Edwards") and _gw["parcel.pgma"] == "Hill Country PGMA",
      "district, aquifers (sorted, title case), Edwards zone and PGMA stamp")
check(_ib3.groundwater([], [], [], []) == {"parcel.gcd": "NONE", "parcel.major_aquifer": "NONE"},
      "checked and outside: NONE for the district and the aquifer, nothing for the zones")
check(_ib3.groundwater([], [], [], [], [{"NAME": "LCRA Water Quality Zone"}]).get("parcel.lcra_wqz") is True
      and "LCRA permit" in _sl.groundwater_line({"parcel.gcd": "NONE", "parcel.major_aquifer": "NONE", "parcel.lcra_wqz": True}),
      "the LCRA Water Quality Zone is stamped and said")
_gl2 = _sl.groundwater_line({"parcel.gcd": "NONE", "parcel.major_aquifer": "Ellenburger-San Saba"})
check("rule of capture" in _gl2 and "Ellenburger-San Saba aquifer" in _gl2 and _sl.groundwater_line({}) is None,
      "no district is said as the rule of capture; the aquifer is named; unstamped is silent")
check("groundwater" in _sl.LINES and "parcel.gcd" in _sl.SITE_FIELDS and "parcel.pgma" in _sl.SITE_FIELDS,
      "the groundwater line is registered and its fields travel")

print("card water context")
_cw = _isc.card({"parcel.gross_acres": 40.0, "parcel.highway_m": 900.0, "parcel.water_ccn": "NONE",
                 "parcel.gcd": "Hill Country UWCD", "parcel.major_aquifer": "Trinity"})["water"]
check("well or extension agreement; Hill Country UWCD permits wells · Trinity aquifer" in _cw,
      "outside a CCN the card names the district and the aquifer")
check(_isc.well_context({"parcel.gcd": "NONE", "parcel.major_aquifer": "NONE"}) == "; no groundwater district (rule of capture) · outside every major aquifer"
      and _isc.well_context({}) == "",
      "checked-and-outside is said; unstamped adds nothing")

print("critical habitat")
check(_ib3.habitat([{"SPECIES": "Texas hornshell", "STATUS": "proposed"}, {"SPECIES": "Fountain darter", "STATUS": "final"},
                    {"SPECIES": "Fountain darter", "STATUS": "final"}]) == "Fountain darter (final) / Texas hornshell (proposed)"
      and _ib3.habitat([]) is None,
      "final before proposed, each species once, nothing outside")
check("Section 7" in _sl.habitat_line({"parcel.critical_habitat": "Fountain darter (final)"}) and _sl.habitat_line({}) is None
      and "habitat" in _sl.LINES and "parcel.critical_habitat" in _sl.SITE_FIELDS,
      "the habitat line says what the designation means and is registered")
_hm0 = _isc.score_momentum({"parcel.growth_score": 50.0}); _hm1 = _isc.score_momentum({"parcel.growth_score": 50.0, "parcel.critical_habitat": "Fountain darter (final)"})
check(_hm0.value - 8 <= _hm1.value < _hm0.value and any("ESA" in x for x in _hm1.penalties), "critical habitat costs momentum single digits and names the consultation")

print()
print("roads")
_rb = _mod("roads_bulk")
check(_rb.pretty_street("COUNTY ROAD 131 ") == "County Road 131" and _rb.pretty_street("N WIRTZ DAM RD") == "N Wirtz Dam Rd"
      and _rb.pretty_street("  ") is None, "street names read as a sign would print them")
check(_rb.road_name("FM", "FM1980", None) == "FM 1980" and _rb.road_name("CR", None, "IROQUOIS DR") == "Iroquois Dr"
      and _rb.road_name("LS", None, None) == "local street", "the route where there is one, else the street, else the class")
_rl = _sl.road_line
check(_rl({}) is None, "no roads pass, no road line")
check("very probably landlocked" in _rl({"parcel.road_checked_m": 5000.0}), "nothing within 5 km says landlocked")
_rl1 = _rl({"parcel.road_checked_m": 5000.0, "parcel.nearest_road_m": 37.2, "parcel.nearest_road": "County Road 131",
            "parcel.nearest_road_sys": "CR"})
check(_rl1.startswith("County Road 131 37 m") and "(county road)" not in _rl1 and "not frontage" in _rl1,
      "a county road named as one is not re-labelled: " + _rl1)
_rl2 = _rl({"parcel.road_checked_m": 5000.0, "parcel.nearest_road_m": 2600.0, "parcel.nearest_road": "Iroquois Dr",
            "parcel.nearest_road_sys": "CR"})
check(_rl2.startswith("Iroquois Dr (county road) 1.6 mi"), "a street-named county road carries its class and a mile figure: " + _rl2)
check("road" in _sl.LINES and all(k in _sl.SITE_FIELDS for k in _rb.FIELDS), "the road line and its four fields are registered")
_frb = {"parcel.highway_m": 900.0, "parcel.highway_name": "SH 29", "parcel.interstate_m": 30000.0}
_fr0 = _is.score_freight(_frb)
_fr1 = _is.score_freight({**_frb, "parcel.road_checked_m": 5000.0, "parcel.nearest_road_m": 2600.0, "parcel.nearest_road": "Iroquois Dr"})
_fr2 = _is.score_freight({**_frb, "parcel.road_checked_m": 5000.0, "parcel.nearest_road_m": 40.0, "parcel.nearest_road": "County Road 131"})
check(_fr1.value < _fr0.value == _fr2.value and any("easement" in x for x in _fr1.penalties),
      "a centroid far from any public road costs freight and names the easement to prove")
check(_is.road_access({}).startswith("unmeasured") and "landlocked" in _is.road_access({"parcel.road_checked_m": 5000.0})
      and _is.road_access({"parcel.road_checked_m": 5000.0, "parcel.nearest_road_m": 37.2,
                           "parcel.nearest_road": "County Road 131"}).startswith("County Road 131 37 m"),
      "the card's road_access row says the three states")

print()
print("streams")
_sb = _mod("streams_bulk")
check(_sb.reach(None, "Cold Creek", 46006) == ("perennial", "Cold Creek") and _sb.reach(None, None, 46003) == ("intermittent", "")
      and _sb.reach(None, "Llano River", 55800) == ("perennial", "Llano River") and _sb.reach(None, None, 55800) is None
      and _sb.reach(None, "Ditch", 33600) is None,
      "perennial, intermittent and ephemeral reaches and NAMED paths are measured; an unnamed pond path and a canal are not")
_stl = _sl.streams_line
check(_stl({}) is None and "no mapped stream within 5 km" in _stl({"parcel.stream_checked_m": 5000.0}),
      "no pass, no line; nothing within 5 km is a measured answer")
_st1 = _stl({"parcel.stream_checked_m": 5000.0, "parcel.stream_m": 140.0, "parcel.stream_name": "Sandy Creek",
             "parcel.stream_kind": "intermittent", "parcel.perennial_m": 2900.0, "parcel.perennial_name": "Llano River"})
check(_st1.startswith("Sandy Creek (intermittent) 140 m · nearest perennial water Llano River 1.8 mi") and "not a survey" in _st1
      and "floodplain" in _st1, "a dry creek names the perennial water beyond it: " + _st1)
_st2 = _stl({"parcel.stream_checked_m": 5000.0, "parcel.stream_m": 610.0, "parcel.stream_kind": "ephemeral"})
check(_st2.startswith("unnamed ephemeral stream 610 m · no perennial stream within 5 km · no pond or lake within 2 km"),
      "an unnamed draw with no perennial water in reach: " + _st2)
_st3 = _stl({"parcel.stream_checked_m": 5000.0, "parcel.stream_m": 60.0, "parcel.stream_name": "Llano River", "parcel.stream_kind": "perennial"})
check(_st3.startswith("Llano River (perennial) 60 m · no pond"), "a perennial reach needs no second stream clause: " + _st3)
_st4 = _stl({"parcel.stream_checked_m": 5000.0, "parcel.stream_m": 60.0, "parcel.stream_name": "Llano River", "parcel.stream_kind": "perennial",
             "parcel.waterbody_m": 0.0, "parcel.waterbody_kind": "lake", "parcel.waterbody_name": "Lake Buchanan", "parcel.waterbody_acres": 21983.0})
check("centroid in Lake Buchanan (lake, 21,983 ac) — the parcel is water or shoreline" in _st4, "a centroid in the lake is said so: " + _st4)
_st5 = _stl({"parcel.stream_checked_m": 5000.0, "parcel.waterbody_m": 210.0, "parcel.waterbody_kind": "pond", "parcel.waterbody_acres": 0.4})
check(_st5.startswith("no mapped stream within 5 km · pond 0.4 ac 210 m"), "a stock tank beside a parcel with no stream: " + _st5)
check(_sb.wb_kind(390, 39004, 0.4) == "pond" and _sb.wb_kind(390, 39009, 5940.0) == "lake" and _sb.wb_kind(390, 39001, 3.0) == "intermittent pond"
      and _sb.wb_kind(436, 43600, 800.0) == "reservoir" and _sb.wb_kind(493, 49300, 5.0) is None,
      "a LakePond is a pond under 10 acres and a lake over; the codes that dry say so; an estuary is not measured")
check(_sb._ccw([(0, 0), (1, 0), (1, 1), (0, 1)]) and not _sb._ccw([(0, 0), (0, 1), (1, 1), (1, 0)]), "ring orientation tells a hole from an outer ring")
check("streams" in _sl.LINES and all(k in _sl.SITE_FIELDS for k in _sb.FIELDS), "the streams line and its six fields are registered")
check("streams" in _ic.PASSES and _ic.ORDER.index("streams") > _ic.ORDER.index("pipelines")
      and _ic.ORDER.index("streams") < _ic.ORDER.index("flood") and "roads" in _ic.PASSES
      and _ic.ORDER.index("roads") == _ic.ORDER.index("highway") + 1,
      "streams runs with the network-heavy passes, roads right after highway")

print()
print("market")
_cb2 = _mod("city_bulk")
def _sq(x, y, s, name, pop):
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[(x, y), (x + s, y), (x + s, y + s), (x, y + s), (x, y)]]},
            "properties": {"NAME": name, "POP2022": pop}}
_mk = _cb2.make_market_index([_sq(-98.0, 30.0, 0.05, "Bigtown", 80000), _sq(-98.3, 30.0, 0.02, "Smallville", 6000),
                              _sq(-98.31, 30.2, 0.02, "Hamlet", 900)], 30.0)
_r = _mk.nearest([-98.1, -98.29, -99.9], [30.02, 30.01, 30.0])
check(_r[0][0][0] == "Bigtown" and 9000 < _r[0][0][1] < 10000 and _r[0][1][0] == "Bigtown",
      "10 km west of a big city: it is both the city and the town, by boundary distance")
check(_r[1][0][0] == "Bigtown" and _r[1][1][0] == "Smallville" and _r[1][1][1] < 1500, "beside a small town, the big city is 28 km east")
check(_r[2] == (None, None), "180 km west of everything: nothing within the radii; a hamlet of 900 is never a town")
_cl = _sl.city_line({"parcel.in_city": "NONE", "parcel.etj_of": "NONE", "parcel.city_50k": "Leander", "parcel.city_50k_m": 72773.0,
                     "parcel.town_5k": "Granite Shoals", "parcel.town_5k_m": 31707.0})
check(_cl.endswith("county platting only · nearest 50,000+ city Leander 45 mi · nearest 5,000+ town Granite Shoals 20 mi"), "the city row names the market: " + _cl)
check("no city of 50,000 within 100 mi · nearest 5,000+ town Alpine 19 mi" in
      _sl.city_line({"parcel.in_city": "NONE", "parcel.etj_of": "NONE", "parcel.city_50k": "NONE", "parcel.town_5k": "Alpine", "parcel.town_5k_m": 31108.0}),
      "west of everything the row says so")
check(_sl.city_line({"parcel.in_city": "Round Rock", "parcel.city_50k": "Round Rock", "parcel.city_50k_m": 0.0}) == "inside Round Rock — city zoning and platting apply"
      and _sl.city_line({"parcel.in_city": "NONE", "parcel.etj_of": "NONE"}) == "unincorporated, outside any city's ETJ — county platting only",
      "inside a city the market is the city; an older stamp without the fields reads as before")
check(all(k in _sl.SITE_FIELDS for k in _cb2.MARKET_FIELDS), "the four market fields travel with the site document")
_mmb = {"parcel.growth_score": 50.0, "parcel.in_city": "NONE", "parcel.etj_of": "NONE"}
_mm0 = _is.score_momentum(_mmb); _mm1 = _is.score_momentum({**_mmb, "parcel.city_50k": "Leander", "parcel.city_50k_m": 30000.0})
_mm2 = _is.score_momentum({**_mmb, "parcel.city_50k": "NONE"})
check(_mm1.value > _mm0.value > _mm2.value and any("labour shed" in x for x in _mm2.penalties),
      "a 50,000+ city within 25 mi lifts momentum five points; none within 60 costs five")

print()
print("wetlands")
_wb = _mod("wetlands_bulk")
import shapely as _shp
check(_wb.type_text("Freshwater Forested/Shrub Wetland") == "freshwater forested/shrub wetland" and _wb.type_text("Other") == "other mapped wetland"
      and _wb.type_text(None) == "wetland", "NWI types read as a sentence says them")
check(all(k in _wb.WHERE for k in ("Emergent", "Forested", "Estuarine", "'Other'")) and "Pond" not in _wb.WHERE and "Riverine" not in _wb.WHERE,
      "the vegetated wetlands are kept; ponds, lakes and riverine belong to the streams row")
_wi = _wb.WetlandIndex([_shp.box(-98.0, 30.0, -97.99, 30.01)], [("PEM1C", "Freshwater Emergent Wetland", 3.4)], 30.0)
_wn, _wc = _wi.measure([-97.995, -98.003, -98.05], [30.005, 30.005, 30.005])
check(_wn[0] is not None and _wn[0][0] == 0.0 and _wn[0][1][0] == "PEM1C" and 250 < _wn[1][0] < 320 and _wn[2] is None
      and _wc[0] == 1 and _wc[1] == 1 and _wc[2] == 0, "inside is zero metres, 289 m west is measured, 4 km west is nothing; the count within 500 m")
_wl = _sl.wetlands_line
check(_wl({}) is None and _wl({"parcel.wetland_checked_m": 1000.0}).startswith("no mapped vegetated wetland within 1 km"),
      "no pass, no line; nothing within 1 km is a measured answer")
_w1 = _wl({"parcel.wetland_checked_m": 1000.0, "parcel.wetland_m": 0.0, "parcel.wetland_type": "freshwater emergent wetland",
           "parcel.wetland_code": "PEM1C", "parcel.wetland_acres": 3.4, "parcel.wetlands_500m": 4})
check(_w1.startswith("centroid in a freshwater emergent wetland (PEM1C, 3.4 ac) · 4 mapped within 500 m") and "Section 404" in _w1
      and "not a jurisdictional determination" in _w1, "a centroid in a wetland says the permit and the caveat: " + _w1)
_w2 = _wl({"parcel.wetland_checked_m": 1000.0, "parcel.wetland_m": 289.0, "parcel.wetland_type": "freshwater forested/shrub wetland",
           "parcel.wetland_code": "PFO1A", "parcel.wetland_acres": 12.0, "parcel.wetlands_500m": 1})
check(_w2.startswith("freshwater forested/shrub wetland (PFO1A, 12 ac) 289 m —"), "one wetland near is named without a count: " + _w2)
_bwb = {"parcel.sfha_fraction": 0.0, "parcel.avg_slope_pct": 1.0}
_bw0 = _is.score_buildable(_bwb); _bw1 = _is.score_buildable({**_bwb, "parcel.wetland_checked_m": 1000.0, "parcel.wetland_m": 0.0, "parcel.wetland_type": "freshwater emergent wetland"})
_bw2 = _is.score_buildable({**_bwb, "parcel.wetland_checked_m": 1000.0, "parcel.wetland_m": 60.0})
_bw3 = _is.score_buildable({**_bwb, "parcel.wetland_checked_m": 1000.0, "parcel.wetland_m": 600.0})
check(_bw1.value < _bw2.value < _bw0.value == _bw3.value and any("Section 404" in x for x in _bw1.penalties),
      "a centroid in a wetland costs buildable fifteen, one within 100 m five, one 600 m off nothing")
check("wetlands" in _sl.LINES and all(k in _sl.SITE_FIELDS for k in _wb.FIELDS) and "wetlands" in _ic.PASSES
      and _ic.ORDER.index("wetlands") == _ic.ORDER.index("designations") + 1 and "Section 404" in _is.wetland_row({"parcel.wetland_checked_m": 1000.0, "parcel.wetland_m": 0.0}),
      "the wetlands line, its six fields, the chain pass and the card row are registered")

print()
print("land cover")
_lc = _mod("landcover_bulk")
import numpy as _np
check(_lc.window_radius_px(0.5) == 1 and _lc.window_radius_px(10) == 4 and _lc.window_radius_px(5000) == 17 and _lc.window_radius_px(None) == 1,
      "the window grows with the acreage — one pixel for half an acre, four for ten, seventeen at most")
_ra = _np.full((11, 11), 52, dtype=_np.uint8); _ra[:, :3] = 71; _ra[0, 0] = 22; _ra[10, 10] = 0
_cp = _lc.composition(_ra, 5, 5, 5)
check(_cp["dominant"] == "shrub/scrub" and _cp["dominant_pct"] == 72 and _cp["mix"] == "shrub/scrub 72%, grassland/herbaceous 27%"
      and _cp["developed_pct"] == 1 and _cp["tree_pct"] == 0, f"the mix names the top classes at five percent or more, nodata left out: {_cp}")
check(_lc.composition(_ra, 20, 5, 2) is None and _lc.composition(_np.zeros((5, 5), dtype=_np.uint8), 2, 2, 1) is None,
      "off the raster or all nodata is None, never a made-up class")
check(_lc.composition(_ra, 0, 0, 0)["dominant"] == "developed", "a one-pixel window at a developed pixel is developed")
check(_sl.landcover_line({}) is None and _sl.landcover_line({"parcel.landcover_mix": "cultivated crops 88%, developed 6%", "parcel.landcover": "cultivated crops"})
      == "cultivated crops 88%, developed 6% — NLCD 2021, 30 m pixels over a parcel-sized window at the centroid, not a survey",
      "the land cover row is the mix and its caveat")
_lb = {"parcel.sfha_fraction": 0.0, "parcel.avg_slope_pct": 1.0}
_lb0 = _is.score_buildable(_lb); _lb1 = _is.score_buildable({**_lb, "parcel.developed_pct": 64, "parcel.tree_pct": 2})
_lb2 = _is.score_buildable({**_lb, "parcel.developed_pct": 3, "parcel.tree_pct": 85}); _lb3 = _is.score_buildable({**_lb, "parcel.developed_pct": 20, "parcel.tree_pct": 40})
check(_lb1.value == _lb0.value - 10 and _lb2.value == _lb0.value - 5 and _lb3.value == _lb0.value
      and any("not raw land" in x for x in _lb1.penalties) and any("clearing" in x for x in _lb2.penalties),
      "a half-developed window costs buildable ten, a wooded one five, a mixed one nothing")
check("landcover" in _sl.LINES and all(k in _sl.SITE_FIELDS for k in _lc.FIELDS) and "landcover" in _ic.PASSES
      and _ic.ORDER.index("landcover") == _ic.ORDER.index("wetlands") + 1, "the land cover line, its fields and the chain pass are registered")

print()
print("buildings")
_bb = _mod("buildings_bulk")
check(round(_bb.radius_m(10)) == 113 and _bb.radius_m(None) == 15 and _bb.radius_m(0.01) == 15 and round(_bb.radius_m(640)) == 908,
      "the circle is the parcel's own area — 113 m for ten acres, 908 m for a section, 15 m at least")
_bs = _bb.summarise([0.0, 0.01], [30.0, 30.0], [10, 1], _np.array([0.0, 0.0002, 0.05]), _np.array([30.0, 30.0005, 30.0]),
                    _np.array([120.0, 40.0, 900.0]), ["Microsoft ML Buildings"] * 3, 30.0)
check(_bs[0] == {"parcel.bldg_checked_m": 113, "parcel.bldg_count": 2, "parcel.bldg_footprint_m2": 160, "parcel.bldg_largest_m2": 120,
                 "parcel.bldg_source": "Microsoft ML Buildings", "parcel.bldg_nearest_m": 0}
      and _bs[1] == {"parcel.bldg_checked_m": 36, "parcel.bldg_count": 0, "parcel.bldg_nearest_m": 946},
      f"two footprints in the ten-acre circle, summed and the largest named; the acre lot has none and the nearest 946 m off: {_bs}")
check(_bb.summarise([0.0], [30.0], [10], _np.array([]), _np.array([]), _np.array([]), [], 30.0) == [{"parcel.bldg_checked_m": 113, "parcel.bldg_count": 0}],
      "a box with no footprint at all stamps a measured zero and no nearest")
check(_sl.structures_line({}) is None and _sl.structures_line({"parcel.bldg_checked_m": 113, "parcel.bldg_count": 0, "parcel.bldg_nearest_m": 946}).startswith(
      "no mapped building footprint within 113 m of the centroid · nearest mapped building 946 m — Overture")
      and "2 mapped building footprints within 113 m of the centroid, 1,722 sq ft in all, the largest 1,292 sq ft (OpenStreetMap)" in
      _sl.structures_line({"parcel.bldg_checked_m": 113, "parcel.bldg_count": 2, "parcel.bldg_footprint_m2": 160, "parcel.bldg_largest_m2": 120, "parcel.bldg_source": "OpenStreetMap"}),
      "the structures row counts, sums in square feet, names the source and calls it a detection")
import readiness as _rdn
_bd1 = _rdn.development_readiness({"parcel.bldg_checked_m": 113, "parcel.bldg_count": 2, "parcel.bldg_footprint_m2": 1500, "parcel.bldg_largest_m2": 1200, "parcel.bldg_source": "Microsoft ML Buildings"}, _rdn.TARGETS["data_center"])
_bd0 = _rdn.development_readiness({"parcel.bldg_checked_m": 113, "parcel.bldg_count": 0}, _rdn.TARGETS["data_center"])
check(_bd1["score"] == _bd0["score"] - 6 and any("not raw land" in x for x in _bd1["penalties"]) and any("16,146 sq ft in all" in x for x in _bd1["facts"])
      and any("no mapped building footprint" in x for x in _bd0["facts"]) and not _bd0["penalties"],
      "the development read: a built tract costs six and asks what the structures are; a measured zero is a fact")
import personas as _pbf
check(all(abs(sum(w for *_, w in p["criteria"]) - 1.0) < 1e-9 for p in _pbf.PERSONAS.values())
      and any(f == "parcel.bldg_count" for _, f, *_ in _pbf.PERSONAS["data_center"]["criteria"]) and any(f == "parcel.bldg_count" for _, f, *_ in _pbf.PERSONAS["residential"]["criteria"])
      and not any(f == "parcel.bldg_count" for _, f, *_ in _pbf.PERSONAS["industrial"]["criteria"])
      and _pbf.credit("low", 0, 0.0, 5.0, {}, "parcel.bldg_count") == 1.0 and _pbf.credit("low", 5, 0.0, 5.0, {}, "parcel.bldg_count") == 0.0 and _pbf.credit("low", None, 0.0, 5.0, {}, "parcel.bldg_count") is None,
      "the data-center and residential personas prefer a tract with no mapped footprint (weights still one; an unstamped parcel is unmeasured, not penalised); the industrial one does not mind a building")
_lbf = {"parcel.sfha_fraction": 0.0, "parcel.avg_slope_pct": 1.0}
_lbf0 = _is.score_buildable(_lbf); _lbf1 = _is.score_buildable({**_lbf, "parcel.bldg_footprint_m2": 1500}); _lbf2 = _is.score_buildable({**_lbf, "parcel.bldg_footprint_m2": 1500, "parcel.developed_pct": 64})
check(_lbf1.value == _lbf0.value - 10 and _lbf2.value == _lbf1.value and any("Overture" in x and "not raw land" in x for x in _lbf1.penalties) and not any("NLCD" in x for x in _lbf2.penalties)
      and _is.score_buildable({**_lbf, "parcel.bldg_footprint_m2": 200, "parcel.developed_pct": 64}).value == _lbf0.value - 10,
      "the buildable sub-score reads a built tract from the footprints first and never counts NLCD's developed share on top; a shed leaves NLCD's term to speak")
check("structures" in _sl.LINES and all(k in _sl.SITE_FIELDS for k in _bb.FIELDS) and "buildings" in _ic.PASSES
      and _ic.ORDER.index("buildings") == _ic.ORDER.index("fuels") + 1, "the structures line, its six fields and the chain pass are registered")

print()
print("development costs and the residual")
import costs as _cst
_crec = {"parcel.gross_acres": 400.0, "parcel.land_value": 2_000_000, "parcel.tree_pct": 60, "parcel.dem_slope_pct": 3.0, "parcel.nearest_road_m": 400.0, "parcel.nearest_road": "CR 100",
         "parcel.highway_m": 5000.0, "parcel.grid_hv_m": 3218.0, "parcel.grid_hv_kv": 345.0, "parcel.water_ccn": "NONE", "parcel.sewer_ccn": "NONE", "parcel.wetland_m": 0.0, "parcel.wetland_acres": 3.0,
         "parcel.critical_habitat": "Golden-cheeked warbler", "parcel.rollback_est": 40000, "parcel.special_appraisal": "open-space"}
_ctg = {"use": "data_center", "load_mw": 150.0, "water_afy": 1500.0}
_cb = _cst.budget(_crec, _ctg)
_ck = {x["key"]: x for x in _cb["lines"]}
check(_ck["land"]["low"] == 2_600_000 and _ck["land"]["high"] == 5_000_000 and _ck["rollback"]["low"] == 40000 and "wooded" in _ck["clearing"]["basis"] and "gentle" in _ck["grading"]["basis"]
      and _ck["access"]["low"] == round(400 * 3.28084 * 300) and "345 kV class" in _ck["transmission"]["label"] and _ck["interconnection"]["low"] == 150 * 60000
      and _ck["water"]["label"].startswith("Well field") and _ck["water"]["low"] == 5 * 600000 and _ck["sewer"]["label"].startswith("On-site") and _ck["wetlands"]["low"] == 3 * 60000 and "habitat" in _ck
      and _cb["total"][0] == _cb["land"][0] + _cb["hard"][0] + _cb["soft"][0] and _cb["label"].startswith("Estimated site basis $") and not _cb["notes"],
      f"every line prices from its stamped field with its basis in words: {_cb['label']}")
_cb2 = _cst.budget({"parcel.gross_acres": 400.0, "parcel.water_ccn": "CITY OF X", "parcel.sewer_ccn": "CITY OF X"}, _ctg, {"estimated_acquisition": {"value": 8_000_000}, "provenance": "assessed comparison"})
_ck2 = {x["key"]: x for x in _cb2["lines"]}
check(_ck2["land"]["low"] == 7_200_000 and _ck2["land"]["high"] == 9_600_000 and _ck2["water"]["label"] == "Water main extension" and _ck2["sewer"]["label"] == "Sewer extension"
      and "transmission" not in _ck2 and any("tree cover unmeasured" in n for n in _cb2["notes"]) and any("grade unmeasured" in n for n in _cb2["notes"]) and _ck2["clearing"]["low"] < _ck["clearing"]["low"] and _ck2["clearing"]["high"] >= _ck["clearing"]["high"] * 0.9,
      "the price card's estimate stands first; CCNs price as extensions; an unmeasured input widens its line and is noted; no HV distance means no tap line")
_cb3 = _cst.budget({"parcel.gross_acres": 100.0}, _ctg)
check("site work only" in _cb3["label"] and not any(x["kind"] == "land" for x in _cb3["lines"]) and _cst.budget({}, _ctg).get("why_none") == "no acreage on the roll",
      "no land value prices the site work only and says so; no acreage, no budget")
_cr = _cst.residual(_crec, _ctg, _cb)
check(len(_cr["residual"]) == 3 and _cr["residual"][0] <= _cr["residual"][1] <= _cr["residual"][2] and _cr["label"].startswith("Maximum land basis") and "on cost" in _cr["basis"]
      and abs(_cr["residual"][1] - (150e6 * 1.75 / 1.2 - (_cr["site"][0] + _cr["site"][1]) / 2)) < 2 and _cr["headroom"] is not None and _cr["verdict"],
      f"the residual is value ÷ (1 + return on cost) − site work at the midpoints, with a low and a high case and a verdict against the land estimate: {_cr['label']}")
check(_cst.residual(_crec, {"use": "land"}, _cst.budget(_crec, {"use": "land"})).get("why_none", "").startswith("a land hold") and "sq ft" in _cst.residual(_crec, {"use": "industrial", "load_mw": 30}, _cst.budget(_crec, {"use": "industrial", "load_mw": 30, "water_afy": 300}))["program"]
      and "finished lots" in _cst.residual(_crec, {"use": "residential"}, _cst.budget(_crec, {"use": "residential", "water_afy": 800}))["program"],
      "a land hold has no residual; the industrial and residential programs are stated in square feet and lots")
check(_cst.budget_text(_cb)[0].startswith("Estimated site basis") and any("Interconnection allowance" in t for t in _cst.budget_text(_cb)), "the budget reads as sentences for the memo")

print()
print("parcel assembly")
import assembly as _asm
_pr = _asm.parse_request("Build me a contiguous 400–700 acre site within 5 miles of the Navo substation")
check(_pr["acres_min"] == 400 and _pr["acres_max"] == 700 and _pr["radius_mi"] == 5 and _pr["substation"] == "navo" and "400–700 acres" in _pr["understood"],
      "the ask parses: the acreage window, the radius and the substation's name without the word")
check(_asm.parse_request("300 acres near the line")["acres_max"] == 450 and _asm.parse_request("nothing here")["acres_min"] is None, "a single acreage is the ask plus half; no number, no window")
check(_asm.find_substation("navo substation", {"NAVO": [(-96.9, 33.2, "Denton")]}) == (-96.9, 33.2, "Denton") and _asm.find_substation("nowhere", {}) is None,
      "a substation is found by name with or without the word, and a miss is None")
# six 100-acre squares in two rows; a 30 m road between the rows; owner A holds the top row, B and C split the bottom
import duckdb as _dk
import math as _mth
_side = (100 * 4046.8564224) ** 0.5; _kx = 111320.0 * _mth.cos(_mth.radians(30.0)); _ky = 110540.0
def _sq(i, j):
    x0 = -97.0 + i * (_side + 1.0) / _kx; y0 = 30.0 + j * (_side + 30.0) / _ky
    return [[[x0, y0], [x0 + _side / _kx, y0], [x0 + _side / _kx, y0 + _side / _ky], [x0, y0 + _side / _ky], [x0, y0]]]
_polys = []; _rows = []
for j in range(2):
    for i in range(3):
        sq = _sq(i, j); cx = sum(c[0] for c in sq[0][:4]) / 4; cy = sum(c[1] for c in sq[0][:4]) / 4
        apn = f"R{j}{i}"; owner = "A" if j == 1 else ("B" if i < 2 else "C")
        _polys.append({"county": "TEST", "prop_id": _asm._digits(apn) or str(j * 3 + i), "owner": _asm.owner_key(owner), "gis_acres": 100.0, "rings": sq})
        _rows.append(("Test", apn, cx, cy, 100.0, 0.3 if (i, j) == (2, 0) else 0.0, 20.0 if i == 0 else 500.0, 2000.0 if j == 0 else 200.0, 1.0))
for k, r in enumerate(_rows):
    _polys[k]["prop_id"] = str(k)                      # the service's account for square k
    _rows[k] = (r[0], f"R{k}", *r[2:])
_con = _dk.connect()
_con.execute("create table parcels (county varchar, apn varchar, \"location.lon\" double, \"location.lat\" double, \"parcel.gross_acres\" double, \"parcel.sfha_fraction\" double, \"parcel.nearest_road_m\" double, \"parcel.substation_m\" double, \"parcel.dem_slope_pct\" double)")
_con.executemany("insert into parcels values (?,?,?,?,?,?,?,?,?)", _rows)
_ctr = (-97.0 + 1.5 * _side / _kx, 30.0 + _side / _ky)
_res = _asm.assemble(_con, _ctr[0], _ctr[1], 2.0, 280.0, 420.0, top=5, polygons=_polys)
_a0 = _res["assemblages"][0] if _res["assemblages"] else {}
check(_res["candidates"] == 6 and _res["polygons"] == 6 and _res["assemblages"] and 280 <= _a0["acres"] <= 420 and _a0["tracts"] in (3, 4),
      f"six squares, six outlines; the best assemblage lands in the window with three or four tracts: {_a0.get('acres')} ac, {_a0.get('tracts')} tracts, {_a0.get('owners')} owners, {_a0.get('complexity')}")
check(all(a["road_gaps"] == 0 for a in _res["assemblages"] if a["owners"] == 1) and any(a["owners"] == 1 and a["complexity"] == "low" for a in _res["assemblages"]),
      "the single-owner top row is a low-complexity assemblage with no road gap: " + str([(a["acres"], a["owners"], a["road_gaps"], a["complexity"]) for a in _res["assemblages"]]))
_cc = _asm.candidates(_con, _ctr[0], _ctr[1], 2.0 * 1609.344); _cc, _adj = _asm.build(_cc, _polys, _ctr[0], _ctr[1])
_ix = {c["apn"]: i for i, c in enumerate(_cc)}
_x = _asm.assess(frozenset([_ix["R0"], _ix["R3"]]), _cc, _adj, 150.0, 250.0, _ctr[0], _ctr[1])
check(_adj[_ix["R0"]].get(_ix["R1"]) == "touch" and _adj[_ix["R0"]].get(_ix["R3"]) == "road" and _x["road_gaps"] == 1 and any("road gap" in t for t in _x["issues"]) and _x["owners"] == 2,
      "squares in a row touch, the rows are across a road, and an assemblage that crosses it says so with its two owners: " + str(_x["issues"][:1]))
check(all(a["frontage_tracts"] >= 1 for a in _res["assemblages"] if any(p["apn"] in ("R0", "R3") for p in a["parcels"])) and _a0["geometry"]["type"] in ("Polygon", "MultiPolygon") and len(_a0["parcels"]) == _a0["tracts"],
      "frontage counts the tracts with a road at the line; the answer carries a union outline and its parcels")
_res2 = _asm.assemble(_con, _ctr[0], _ctr[1], 2.0, 280.0, 420.0, top=5, polygons=_polys[:5])
check(_res2["polygons"] == 5 and any(a["approximate"] for a in _res2["assemblages"]) and "stand in as circles" in _res2["note"],
      "a candidate the service has no polygon for stands in as a circle and the answer says which are approximate")
check(_asm.owner_key("SMITH JOHN ET UX") == _asm.owner_key("Smith, John") and _asm.owner_key("") == "" and _asm.owner_key("SMITH JOHN") != _asm.owner_key("JONES MARY"),
      "owner keys normalise spouse and entity suffixes and never carry the name")

print()
print("services")
_svb = _mod("services_bulk")
_svl = _sl.services_line
check(_svl({}) is None, "no services pass, no line")
_sv1 = _svl({"parcel.hospital": "CHRISTUS Mother Frances Hospital", "parcel.hospital_m": 22530.0, "parcel.fire_station": "Station 2",
             "parcel.fire_station_m": 5150.0, "parcel.school": "Packsaddle Elementary", "parcel.school_m": 3380.0})
check(_sv1 == "hospital CHRISTUS Mother Frances Hospital 14 mi · fire/EMS station 3.2 mi · school Packsaddle Elementary 2.1 mi"
      " — USGS structures points, straight-line miles, not drive time", "the services row: " + _sv1)
_sv2 = _svl({"parcel.hospital_m": 22530.0, "parcel.hospital": "X", "parcel.fire_station_m": 5150.0, "parcel.fire_station": "F",
             "parcel.school_m": 3380.0, "parcel.school": "S", "parcel.cemetery": "Oak Grove Cemetery", "parcel.cemetery_m": 120.0})
check("Oak Grove Cemetery 120 m — the public has a right of access to a cemetery across private land (Health & Safety Code 711.041)" in _sv2,
      "a cemetery within 500 m says the access right")
check("no hospital within 100 mi" in _svl({"parcel.fire_station_m": 5150.0, "parcel.school_m": 3380.0}), "a missing hospital is said, not skipped")
_sv3 = _svl({"parcel.hospital_m": 22530.0, "parcel.hospital": "X", "parcel.fire_station_m": 5150.0, "parcel.school_m": 3380.0, "parcel.school": "S",
             "parcel.dam": "Leatherwood Dam", "parcel.dam_m": 980.0, "parcel.dam_hazard": "Significant", "parcel.dam_storage_af": 157.0})
check("Leatherwood Dam (significant hazard, 157 ac-ft) 980 m — NID; the hazard class is about what is downstream, not the dam's condition" in _sv3,
      "a dam within 2 km carries its hazard class and storage: " + _sv3)
_svp = {"hospital": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-98.0, 30.0]}, "properties": {"KIND": "hospital", "NAME": "H"}}],
        "fire": [], "school": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-98.001, 30.0]}, "properties": {"KIND": "school", "NAME": "S"}}],
        "cemetery": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-98.002, 30.0]}, "properties": {"KIND": "cemetery", "NAME": "C"}}],
        "dam": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-98.01, 30.0]}, "properties": {"KIND": "dam", "NAME": "D", "HAZARD": "High", "STORAGE_AF": 2100.0}}],
        "turbine": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-98.02 - 0.001 * i, 30.0]},
                     "properties": {"KIND": "turbine", "NAME": "Amadeus", "PROJECT_MW": 250.1}} for i in range(3)],
        "solar": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-98.05, 30.0]}, "properties": {"KIND": "solar", "NAME": "Roadrunner", "MW_AC": 497.0}}],
        "quake": [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-98.1 - 0.02 * i, 30.0]}, "properties": {"KIND": "quake", "NAME": f"M3.{i} (2023)", "MAG": 3.0 + i / 10}} for i in range(4)]}
import tempfile as _tf3, json as _js3, os as _os3
_d3 = _tf3.mkdtemp(); _p3 = _os3.path.join(_d3, "T.json")
_js3.dump({"A1": {"location.lon": -98.0005, "location.lat": 30.0}, "A2": {"location.lon": -98.1, "location.lat": 30.0}}, open(_p3, "w"))
_r3 = _svb.run(_p3, _svp, dry=False); _t3 = _js3.load(open(_p3))
check(_t3["A1"]["parcel.hospital"] == "H" and 40 < _t3["A1"]["parcel.hospital_m"] < 60 and _t3["A1"]["parcel.school"] == "S"
      and _t3["A1"]["parcel.cemetery"] == "C" and 100 < _t3["A1"]["parcel.cemetery_m"] < 200 and "parcel.fire_station_m" not in _t3["A1"]
      and "parcel.cemetery_m" not in _t3["A2"] and _t3["A2"]["parcel.hospital"] == "H" and _r3["stamped"]["cemetery"] == 1
      and _t3["A1"]["parcel.dam"] == "D" and _t3["A1"]["parcel.dam_hazard"] == "High" and _t3["A1"]["parcel.dam_storage_af"] == 2100.0
      and "parcel.dam" not in _t3["A2"] and _t3["A1"]["parcel.wind_project"] == "Amadeus" and _t3["A1"]["parcel.turbines_5km"] == 3
      and _t3["A1"]["parcel.wind_project_mw"] == 250.1 and "parcel.wind_project" not in _t3["A2"]
      and _t3["A1"]["parcel.solar_project"] == "Roadrunner" and _t3["A1"]["parcel.solar_project_mw"] == 497.0
      and _t3["A1"]["parcel.quakes_25km"] == 4 and _t3["A1"]["parcel.quake"] == "M3.0 (2023)" and _t3["A1"]["parcel.quake_mag"] == 3.0
      and _t3["A2"]["parcel.quakes_25km"] == 4 and _t3["A2"]["parcel.quake"] == "M3.0 (2023)" and "parcel.solar_project" in _t3["A2"],
      "the pass stamps the nearest of each kind, the cemetery only within 500 m, the dam within 2 km with its class, the turbines with their count, nothing for an empty kind")
_pw = _sl.power_line({"parcel.electric_utility": "PEDERNALES ELECTRIC COOP", "parcel.wind_project": "Amadeus", "parcel.wind_project_m": 2090.0,
                      "parcel.wind_project_mw": 250.1, "parcel.turbines_5km": 37})
check("Amadeus (250 MW) 1.3 mi, 37 turbines within 5 km — USWTDB; a neighbour's turbines, not a lease offer" in _pw, "the power row names the wind project: " + _pw)
_ps = _sl.power_line({"parcel.solar_project": "Roadrunner", "parcel.solar_project_m": 4990.0, "parcel.solar_project_mw": 497.0})
check(_ps is not None and "Roadrunner (497 MW ac) 3.1 mi — USPVDB" in _ps, "a solar project alone makes a power row: " + str(_ps))
_gq = _sl.geology_line({"parcel.rock_formation": "Edwards Limestone", "parcel.lithology_class": "limestone", "parcel.quakes_25km": 14,
                        "parcel.quake": "M3.8 (2023)", "parcel.quake_m": 6100.0, "parcel.quake_mag": 3.8})
check(_gq.endswith("· 14 earthquakes M2.5+ within 25 km since 2015, nearest M3.8 (2023) 3.8 mi — USGS catalog; induced seismicity is a disposal-well fact, not a fault under the parcel"),
      "the geology row counts the quakes and names the nearest: " + _gq)
check(_sl.geology_line({"parcel.rock_formation": "Edwards Limestone", "parcel.lithology_class": "limestone"}).count("earthquake") == 0,
      "no quake fields, no quake clause")
check("services" in _sl.LINES and all(k in _sl.SITE_FIELDS for k in _svb.FIELDS) and "services" in _ic.PASSES
      and _ic.ORDER.index("services") == _ic.ORDER.index("facilities") + 1, "the services line, its twenty-three fields and the chain pass are registered")

print()
print("interchanges")
_hb2 = _mod("highway_bulk")
check(_hb2.exit_label({"REF": "250", "NAME": "Wells Branch Pkwy"}) == "exit 250 (Wells Branch Pkwy)" and _hb2.exit_label({"REF": "250"}) == "exit 250"
      and _hb2.exit_label({"NAME": "FM 1431"}) == "FM 1431" and _hb2.exit_label({}) == "freeway exit", "an exit is named by its ref, its name, or plainly")
_hl0 = _sl.highway_line({"parcel.highway_m": 900.0, "parcel.highway_name": "SH 29", "parcel.interstate_m": 61000.0})
_hl1 = _sl.highway_line({"parcel.highway_m": 900.0, "parcel.highway_name": "SH 29", "parcel.interstate_m": 61000.0,
                         "parcel.interchange_m": 3860.0, "parcel.interchange": "exit 250 (Wells Branch Pkwy)"})
check(_hl0.endswith("— centreline distance, not an interchange") and "exit 250 (Wells Branch Pkwy) 2.4 mi" in _hl1
      and "OpenStreetMap" in _hl1 and "not an interchange" not in _hl1, "the highway row names the exit and drops the old caveat: " + _hl1)
_fx0 = _is.score_freight({"parcel.highway_m": 900.0, "parcel.highway_name": "SH 29", "parcel.interstate_m": 3000.0})
_fx1 = _is.score_freight({"parcel.highway_m": 900.0, "parcel.highway_name": "SH 29", "parcel.interstate_m": 3000.0, "parcel.interchange_m": 12000.0, "parcel.interchange": "exit 250"})
_fx2 = _is.score_freight({"parcel.highway_m": 900.0, "parcel.highway_name": "SH 29", "parcel.interstate_m": 3000.0, "parcel.interchange_m": 1500.0, "parcel.interchange": "exit 250"})
check(_fx1.value < _fx0.value < _fx2.value and any("the ramp, not the centreline" in x for x in _fx1.penalties + _fx1.drivers),
      "freight scores the ramp where it is measured: a far exit beside a near centreline costs, a near exit pays")
check(all(k in _sl.SITE_FIELDS for k in ("parcel.interchange_m", "parcel.interchange")) and '--redo "$REDO"' in open(_os3.path.join(BULK, "post_chain.sh")).read(),
      "the exit fields travel with the site document and post_chain re-stamps the passes named in REDO through --redo")

print()
print("lead notes")
_nt = {"apn": "X-1", "acres": 5.06, "value_ratio": 0.31, "area_value_pct": 0.92, "local_comps": 44, "vpa": 4301,
       "land_value": 21763, "play": "conforming_lot", "by_right_lots": 0, "assessed_basis_per_lot": None, "ag_suspect": True,
       "value_basis": "assessed_land", "subdivision": "Oak Hills", "lat": 29.9, "lon": -98.7}
_nvet = {"verdict": "CLEAR", "unknown_gates": ["NO_LEGAL_ACCESS"]}
_nv = {**_nvet, "site": {"parcel.developed_pct": 64, "parcel.landcover_mix": "developed 64%, shrub/scrub 30%", "parcel.wetland_m": 0.0,
                         "parcel.wetland_type": "freshwater emergent wetland", "parcel.road_checked_m": 5000.0}}
_nf = lead_feature(_nt, 1, _nv)["properties"]
check("64% developed cover" in _nf.get("notes", "") and "one image year cannot say" in _nf["notes"] and "Section 404" in _nf["notes"]
      and "very probably landlocked" in _nf["notes"],
      "a built, wet, roadless parcel gets three notes: " + _nf.get("notes", ""))
check(lead_feature(_nt, 1, {**_nvet, "site": {"parcel.developed_pct": 12, "parcel.wetland_m": 300.0, "parcel.road_checked_m": 5000.0,
                                               "parcel.nearest_road_m": 40.0}})["properties"].get("notes") is None,
      "a lightly developed parcel beside a road with a wetland 300 m off has nothing to note")
_nb = lead_feature(_nt, 1, {**_nvet, "site": {"parcel.bldg_checked_m": 113, "parcel.bldg_count": 2, "parcel.bldg_largest_m2": 240, "parcel.bldg_footprint_m2": 300}})["properties"]
check("a mapped 2,583 sq ft building footprint" in _nb.get("notes", "") and "(2 in all, Overture)" in _nb["notes"] and "reaches its neighbours" in _nb["notes"]
      and lead_feature(_nt, 1, {**_nvet, "site": {"parcel.bldg_checked_m": 113, "parcel.bldg_count": 1, "parcel.bldg_largest_m2": 30}})["properties"].get("notes") is None,
      "a footprint of 100 m² or more on a parcel listed as land is a note with its caveat; a shed is not: " + _nb.get("notes", ""))

print()
print("NFIP claims")
_sl._NFIP = {"48201311000": [240, 98, 12400000.0, 146], "48453001100": [3, 0, 41000.0, 0]}
_nc = _sl.nfip_clause({"parcel.tract_geoid": "48201311000"})
check(_nc == "NFIP claims in this census tract since 1978: 240 (98 since 2015, 61% outside the mapped SFHA), $12.4M paid — OpenFEMA; "
      "a tract count over the programme's history, not this parcel's", "the tract's claim history reads as a tract fact: " + _nc)
check(_sl.nfip_clause({"parcel.tract_geoid": "48453001100"}) == "NFIP claims in this census tract since 1978: 3, $41,000 paid — OpenFEMA; "
      "a tract count over the programme's history, not this parcel's" and _sl.nfip_clause({"parcel.tract_geoid": "48999999999"}) is None
      and _sl.nfip_clause({}) is None, "small counts skip the empty brackets; an unknown tract says nothing")
_fzn = _sl.floodzones_line({"parcel.flood_zones_checked": 1, "parcel.floodway_fraction": 0.0, "parcel.tract_geoid": "48201311000"})
check(_fzn is not None and _fzn.endswith("· NFIP claims in this census tract since 1978: 240 (98 since 2015, 61% outside the mapped SFHA), $12.4M paid — OpenFEMA; a tract count over the programme's history, not this parcel's"),
      "the flood zones row carries the tract's claims after the zones: " + _fzn)
check(_sl.floodzones_line({"parcel.tract_geoid": "48201311000"}).startswith("NFIP claims in this census tract")
      and _sl.floodzones_line({}) is None and "parcel.tract_geoid" in _sl.SITE_FIELDS,
      "with no flood zones pass the row is the claims alone; the tract travels with the site document")
_sl._NFIP = None

print()
print("dwellings on slab")
_sb2 = _mod("soil_bulk")
check(_sb2.RATING_FIELDS == 9 and "RATING_FIELDS" in open(_os3.path.join(BULK, "post_chain.sh")).read(),
      "the ratings tuple carries the dwelling rating and limitation, and post_chain re-queues by the same count")
_sd = _sl.soil_line({"parcel.soil_unit": "Houston Black clay, 1 to 3 percent slopes", "parcel.septic_suitability": "Very limited",
                     "parcel.hydrologic_group": "D", "parcel.dwelling_suitability": "Very limited", "parcel.dwelling_limitation": "Shrink-swell"})
check("dwellings on slab: Very limited (shrink-swell)" in _sd, "the soil row says what a slab meets: " + _sd)
check("dwellings" not in _sl.soil_line({"parcel.soil_unit": "Brackett-Rock outcrop complex", "parcel.septic_suitability": "Very limited"}),
      "no dwelling rating, no clause")
_bd = {"parcel.sfha_fraction": 0.0, "parcel.avg_slope_pct": 1.0}
_bd0 = _is.score_buildable(_bd); _bd1 = _is.score_buildable({**_bd, "parcel.dwelling_suitability": "Very limited", "parcel.dwelling_limitation": "Shrink-swell"})
_bd2 = _is.score_buildable({**_bd, "parcel.dwelling_suitability": "Somewhat limited", "parcel.dwelling_limitation": "Depth to soft bedrock"})
_bd3 = _is.score_buildable({**_bd, "parcel.dwelling_suitability": "Not limited"})
check(_bd1.value == _bd0.value - 8 and _bd2.value == _bd0.value - 3 and _bd3.value == _bd0.value
      and any("shrink-swell" in x and "foundation designed to the soil" in x for x in _bd1.penalties),
      "a very limited dwelling rating costs buildable eight and names the limitation; somewhat limited three; not limited nothing")
check(all(k in _sl.SITE_FIELDS for k in ("parcel.dwelling_suitability", "parcel.dwelling_limitation")), "the dwelling fields travel with the site document")

print()
print("memory gate")
_mg = _ic.MemGate(3000.0)
check(_mg.try_acquire(2446.0) and not _mg.try_acquire(1012.0) and _mg.try_acquire(300.0),
      "Tarrant in memory leaves no room for Harris under a 3,000 MB budget, but a 300 MB county fits beside it")
_mg.release(2446.0); _mg.release(300.0)
check(_mg.used == 0.0 and _mg.try_acquire(1012.0) and _mg.try_acquire(1500.0) and not _mg.try_acquire(600.0),
      "Harris and a 1,500 MB county fit together; a 600 MB one then waits")
_mg2 = _ic.MemGate(3000.0)
check(_mg2.try_acquire(5000.0) and not _mg2.try_acquire(1.0), "a county bigger than the whole budget still runs, alone")
_mg2.release(5000.0)
check(_mg2.used == 0.0 and _mg2.try_acquire(1.0), "and releases the whole budget when it is done")
check(_ic.MEM_BUDGET_MB >= 2500 and not hasattr(_ic, "BIG_SLOTS"), "the slot count is gone; the budget is plain megabytes")

print()
print("disaster declarations")
_sl._DISASTERS = {"harris": {"total": 12, "by_type": {"Flood": 4, "Hurricane": 4, "Severe Ice Storm": 2, "Severe Storm": 2}, "last_year": 2024}}
_dc = _sl.disasters_clause({"parcel.county": "Harris"})
check(_dc == "federal disaster declarations for the county since 2015: 12 (flood 4, hurricane 4, severe ice storm 2, severe storm 2, last 2024) — OpenFEMA; "
      "a county count, and the 2021 ice storm reached every county", "the county's declarations read as a county fact: " + _dc)
check(_sl.disasters_clause({"parcel.county": "Loving"}) is None and _sl.disasters_clause({}) is None, "a county without declarations, or no county, says nothing")
_fzd = _sl.floodzones_line({"parcel.county": "Harris"})
check(_fzd is not None and _fzd.startswith("federal disaster declarations for the county since 2015: 12"), "with no flood zones pass and no tract, the row is the county's declarations: " + _fzd)
_sl._DISASTERS = None

print()
print("freight terminals")
_rlf = _sl.rail_line({"parcel.rail_m": 900.0, "parcel.rail_owner": "BNSF", "parcel.rail_class": "main line", "parcel.intermodal": "BNSF Alliance",
                      "parcel.intermodal_m": 14500.0, "parcel.port": "Port of Houston Barbours Cut", "parcel.port_m": 48000.0})
check(_rlf.endswith("· intermodal terminal BNSF Alliance 9 mi · port terminal Port of Houston Barbours Cut 30 mi — NHS intermodal connectors, straight-line"),
      "the rail row names the terminals where freight changes mode: " + _rlf)
check(_sl.rail_line({"parcel.in_military": "NONE", "parcel.intermodal": "X", "parcel.intermodal_m": 60000.0}).startswith("no active rail line within 24 mi · intermodal terminal X 37 mi"),
      "no line nearby still names the terminal")
check(_sl.rail_line({"parcel.rail_m": 900.0}).endswith("not a distance"), "without the terminals the row reads as before")
_ffb = {"parcel.highway_m": 900.0, "parcel.highway_name": "SH 29", "parcel.interstate_m": 3000.0}
_ff0 = _is.score_freight(_ffb); _ff1 = _is.score_freight({**_ffb, "parcel.intermodal_m": 14500.0, "parcel.intermodal": "BNSF Alliance"})
_ff2 = _is.score_freight({**_ffb, "parcel.intermodal_m": 50000.0, "parcel.intermodal": "BNSF Alliance", "parcel.port_m": 40000.0, "parcel.port": "Barbours Cut"})
_ff3 = _is.score_freight({**_ffb, "parcel.intermodal_m": 120000.0, "parcel.port_m": 120000.0})
check(_ff1.value == _ff0.value + 8 and _ff2.value == _ff0.value + 8 and _ff3.value == _ff0.value
      and any("drayage" in x for x in _ff1.drivers), "an intermodal terminal within 15 mi pays eight, a far one and a port pay four each, beyond range nothing")
check(all(k in _sl.SITE_FIELDS for k in ("parcel.intermodal", "parcel.intermodal_m", "parcel.port", "parcel.port_m")), "the terminal fields travel with the site document")

print()
print("posted bridges (FHWA National Bridge Inventory)")
import build_bridges as _bb                                          # noqa: E402
import services_bulk as _sv                                          # noqa: E402

# NBI codes a coordinate as DDMMSSss in a fixed-width integer string. The
# failure that matters is the all-zero one: 56,951 rows go through this and an
# uncoded location parsed as 0/0 puts a Texas bridge in the Gulf of Guinea,
# where it would silently be the nearest structure to nothing at all.
check(_bb.dms("00000000", False) is None and _bb.dms("", True) is None,
      "an uncoded NBI location is None, not a point off West Africa")
check(abs(_bb.dms("29362100", False) - 29.60583) < 1e-4
      and abs(_bb.dms("094272880", True) - 94.45800) < 1e-4,
      "29°36'21.00\" and 094°27'28.80\" parse to decimal degrees")
check(_bb.dms("29992100", False) is None and _bb.dms("29369900", False) is None,
      "60 minutes or 60 seconds is a corrupt code, refused rather than rolled over")

# Item 10/53 code 99.99 m means "no clearance restriction" and a literal 0 is a
# missing code. Treating either as a real height would put a 0-foot headroom on
# a bridge trucks drive over every day.
check(_bb.clearance_m({"MIN_VERT_CLR_010": "99.99", "VERT_CLR_OVER_MT_053": "99.99"}) is None,
      "99.99 m is NBI for 'no restriction', not a 328-foot clearance")
check(_bb.clearance_m({"MIN_VERT_CLR_010": "0", "VERT_CLR_OVER_MT_053": "0"}) is None,
      "a coded zero is missing data, not a bridge with no headroom")
check(_bb.clearance_m({"MIN_VERT_CLR_010": "5.18", "VERT_CLR_OVER_MT_053": "4.42"}) == 4.42,
      "where both are coded the LOWER one binds — a truck meets the worst of them")

# The name match is what lifts a nearby bridge toward a relevant one. It must
# join what two agencies spell differently and must never join two routes that
# merely share a number.
_rk = [("FM 1980", "F M 1980", True), ("CR 220", "COUNTY ROAD 220", True),
       ("FM 611", "FARM TO MARKET ROAD 611", True), ("IH 35", "INTERSTATE 35", True),
       ("Main St", "MAIN STREET", True), ("County Line Rd", "COUNTY LINE ROAD", True),
       ("US 190", "SH 190", False), ("CR 220", "CR 221", False),
       ("CR 3504", "CR 350", False), (None, "CR 1", False), ("", "", False)]
_rkbad = [(a, b, w) for a, b, w in _rk if _sv.same_road(a, b) is not w]
check(not _rkbad,
      f"the road-name key joins what TxDOT and FHWA spell differently and keeps "
      f"US 190 apart from SH 190 (failures: {_rkbad})")

_bl = _sl.bridges_line
check(_bl({}) is None,
      "no bridge fields and no services pass is silence, not a claim of clear roads")
check(_bl({"parcel.hospital_m": 9000.0}) ==
      "no posted, closed or low-clearance structure within 5 mi — FHWA National Bridge Inventory",
      "the pass having RUN and found nothing is a finding, and reads differently "
      "from the pass never having run")
_bon = _bl({"parcel.bridge_posted": "CR 402 over NAVASOTA RIVER", "parcel.bridge_posted_m": 598.0,
            "parcel.bridge_posted_tons_us": 30.0, "parcel.bridge_posted_status": "posted for load",
            "parcel.bridge_posted_carries": "CR 402", "parcel.bridges_posted_5mi": 7,
            "parcel.bridge_on_road": True})
check("POSTED FOR LOAD, rated 30 US tons" in _bon and "598 m" in _bon
      and "7 posted or closed structures within 5 mi" in _bon
      and "it carries CR 402, which is what this parcel's nearest mapped road is called" in _bon,
      "a posted bridge on the parcel's own road names the limit in US tons, the "
      "distance, the count and the name match: " + _bon)
check("not a proven route" in _bon and "not a road network" in _bon,
      "...and still refuses to say the trucks must cross it — NBI is points, not a network")
_bcl = _bl({"parcel.bridge_posted": "CR 220 over COLORADO RIVER", "parcel.bridge_posted_m": 3400.0,
            "parcel.bridge_posted_status": "closed", "parcel.bridges_posted_5mi": 1})
check("CLOSED" in _bcl and "2.1 mi" in _bcl and "within 5 mi" not in _bcl,
      "a closed structure says CLOSED, and a count of one is not restated as a "
      "count beside the structure it already named: " + _bcl)
check("14.5 ft" in _bl({"parcel.bridge_low_clear": "SH 16 over LLANO RIVER",
                        "parcel.bridge_low_clear_m": 4100.0, "parcel.bridge_low_clear_ft": 14.5}),
      "a low-clearance structure reports headroom in feet, which is the unit on the sign")

# The index typing trap, checked BEFORE the statewide run rather than after.
# "_tons_us" and "_5mi" match no suffix the rule knows ("1mi" is listed, "5mi"
# is not), so both would have indexed as TEXT, where "30" sorts below "4" and a
# screen for "posted under 10 tons" returns the wrong tracts in silence.
import build_index as _bi                                            # noqa: E402
_btypes = {"parcel.bridge_posted": "string", "parcel.bridge_posted_m": "double",
           "parcel.bridge_posted_tons_us": "double", "parcel.bridge_posted_status": "string",
           "parcel.bridge_posted_carries": "string", "parcel.bridges_posted_5mi": "double",
           "parcel.bridge_low_clear": "string", "parcel.bridge_low_clear_m": "double",
           "parcel.bridge_low_clear_ft": "double", "parcel.bridge_on_road": "bool"}
_bwrong = {k: _bi.kind(k) for k, v in _btypes.items() if _bi.kind(k) != v}
check(not _bwrong,
      f"every bridge field indexes as the type it is — a tonnage and a count as "
      f"numbers, the name match as a boolean (wrong: {_bwrong})")
check(all(k in _sl.SITE_FIELDS for k in _btypes),
      "and all ten travel with the site document")

# The layer itself, which ships in the repo.
_bpath = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..",
                                      "data", "facilities", "bridges.geojson"))
if os.path.exists(_bpath):
    with open(_bpath, encoding="utf-8") as _fh:
        _bf = json.load(_fh)["features"]
    _boob = [x for x in _bf if not (-107 <= x["geometry"]["coordinates"][0] <= -93
                                    and 25 <= x["geometry"]["coordinates"][1] <= 37)]
    check(not _boob,
          f"every one of the {len(_bf):,} structures lands inside Texas — the DMS "
          f"parse and the west-longitude sign are both right (strays: {len(_boob)})")
    check(all(x["properties"].get("COUNTY") for x in _bf),
          "and every one resolves to a named county, so a county read never "
          "silently drops a bridge it should have counted")
    _bkinds = {x["properties"]["KIND"] for x in _bf}
    check(_bkinds == {"bridge_posted", "bridge_lowclear"},
          f"the two kinds are the only two, and mutually exclusive: {sorted(_bkinds)}")
    check(all(x["properties"].get("RESTRICTED") for x in _bf),
          "every structure in the layer carries a restriction — that is the "
          "layer's whole contract, and Texas's other 53,000 bridges are absent "
          "because 'a bridge exists here' tells a buyer nothing")
    _bposted = [x for x in _bf if x["properties"]["KIND"] == "bridge_posted"]
    check(all(x["properties"].get("STATUS") for x in _bposted),
          "and everything filed under the status fact has a status to print")
    # POSTED and CLOSED are narrower claims than the kind. A handful of Texas
    # structures are coded 'open, temporary structure' or 'not yet open': real
    # constraints carrying no weight limit. Widening POSTED to cover them would
    # invent a posting that does not exist, so they must stay outside it — and
    # must still be in the layer, with their status printed verbatim.
    _bneither = [x["properties"]["STATUS"] for x in _bposted
                 if not (x["properties"]["POSTED"] or x["properties"]["CLOSED"])]
    check(set(_bneither) <= {"open, temporary structure", "not yet open"},
          f"the only structures NOT claimed as posted or closed are the ones NBI "
          f"codes as temporary or not yet open — no posting is invented for them, "
          f"and none is silently dropped ({sorted(set(_bneither))})")

print()
print("rail crossings (FRA Crossing Inventory)")
import build_crossings as _bc                                        # noqa: E402

# The code maps in build_crossings were DERIVED by joining FRA's coded feed to
# its decoded one over all 27,591 Texas records, not recalled. The check that
# matters is the counter-intuitive one: crossing TYPE has no code 1 at all —
# 2 is Private and 3 is PUBLIC — so the natural guess would have labelled every
# public crossing in Texas as something else.
check(_bc.TYPE == {"2": "Private", "3": "Public"},
      "FRA crossing type is 2=Private, 3=Public with no code 1 — the mapping was "
      "read off 27,591 joined records, and guessing it would have been wrong")
check(_bc.AT_GRADE == "1" and _bc.NOT_CLOSED == "2",
      "position 1 is At Grade and crossingclosed 2 means NOT closed — the second "
      "reads backwards and is exactly the kind of code no one should assume")

check(_bc.devices({"gates": "2", "flashpai": "1", "xbuck": "2"}) == "gates"
      and _bc.devices({"gates": "0", "flashpai": "1"}) == "flashing lights"
      and _bc.devices({"gates": "0", "flashpai": "0", "xbuck": "2"}).startswith("passive"),
      "the device reported is the strongest one present — gates outrank lights "
      "outrank crossbucks, because that is what a driver meets")
check(_bc.devices({}).startswith("passive"),
      "and a crossing reporting no device at all is passive, not unknown — the "
      "absence of a device IS the hazard")

_xl = _sl.crossings_line
check(_xl({}) is None,
      "no crossing fields and no services pass is silence")
check(_xl({"parcel.hospital_m": 900.0}) ==
      "no open at-grade rail crossing within 3 mi — FRA Crossing Inventory",
      "the pass having run and found none is a finding of its own")
_xp = _xl({"parcel.rail_xing": "CR 402 \u00d7 UP", "parcel.rail_xing_m": 410.0,
           "parcel.rail_xing_access": "Private", "parcel.rail_xing_devices": "passive \u2014 crossbucks only",
           "parcel.rail_xing_trains_day": 14, "parcel.rail_xings_3mi": 4,
           "parcel.rail_xing_on_road": True})
check("PRIVATE" in _xp and "not by right" in _xp
      and "the kind a development can be asked to upgrade" in _xp
      and "14 trains a day" in _xp
      and "it crosses the road this parcel's nearest mapped road is named" in _xp,
      "a private passive crossing on the parcel's own road says all three things "
      "that matter — it is not a right, it is unsignalled, and it is on the way "
      "out: " + _xp)
_xg = _xl({"parcel.rail_xing": "MAIN ST \u00d7 BNSF", "parcel.rail_xing_m": 3200.0,
           "parcel.rail_xing_access": "Public", "parcel.rail_xing_devices": "gates",
           "parcel.rail_xing_trains_day": 62, "parcel.rail_xings_3mi": 1})
check("public crossing" in _xg and "gates" in _xg
      and "can be asked to upgrade" not in _xg and "within 3 mi" not in _xg,
      "a gated public crossing carries no upgrade warning and no restated count "
      "of one: " + _xg)

_xtypes = {"parcel.rail_xing": "string", "parcel.rail_xing_m": "double",
           "parcel.rail_xing_access": "string", "parcel.rail_xing_devices": "string",
           "parcel.rail_xing_railroad": "string", "parcel.rail_xing_trains_day": "double",
           "parcel.rail_xings_3mi": "double", "parcel.rail_xing_public": "bool",
           "parcel.rail_xing_on_road": "bool"}
_xwrong = {k: _bi.kind(k) for k, v in _xtypes.items() if _bi.kind(k) != v}
check(not _xwrong,
      f"trains-a-day and the three-mile count index as numbers and the two flags "
      f"as booleans — 'day' and '3mi' match no suffix rule (wrong: {_xwrong})")
check(all(k in _sl.SITE_FIELDS for k in _xtypes),
      "and all nine travel with the site document")

# Every field the pass declares must actually be stamped by it. An entry in
# BOOL_NAMES with nothing writing to it is an orphan that reads as a promise.
import services_bulk as _sv2                                         # noqa: E402
_written = (set(f"parcel.{k}{sfx}" for k in _sv2.KEY.values() for sfx in ("", "_m"))
            | {v for ex in _sv2.EXTRA.values() for v in ex.values()}
            | {v[1] for v in _sv2.COUNT.values()}
            | {f for _, f in _sv2.ON_ROAD.values()})
_orphan = [f for f in (set(_xtypes) | set(_btypes)) if f not in _written]
check(not _orphan,
      f"every bridge and crossing field the index types is one the pass actually "
      f"writes — a typed field nothing stamps is a promise with no data behind it "
      f"(orphans: {sorted(_orphan)})")

_xpath = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..",
                                      "data", "facilities", "rail_crossings.geojson"))
if os.path.exists(_xpath):
    with open(_xpath, encoding="utf-8") as _fh:
        _xf = json.load(_fh)["features"]
    _xoob = [x for x in _xf if not (-107 <= x["geometry"]["coordinates"][0] <= -93
                                    and 25 <= x["geometry"]["coordinates"][1] <= 37)]
    check(not _xoob,
          f"every one of the {len(_xf):,} crossings lands inside Texas — FRA's own "
          f"Texas file carries a longitude of -963.55 and crossings filed under "
          f"Harris County that plot in Kansas and California, and the box drops "
          f"them (strays: {len(_xoob)})")
    check(all(x["properties"].get("KIND") == "rail_crossing" for x in _xf),
          "the layer is one kind — open, at grade — because a grade-separated "
          "crossing constrains no truck and a closed one is not there")
    _xpassive = sum(1 for x in _xf if x["properties"]["PASSIVE"])
    _xpriv = sum(1 for x in _xf if not x["properties"]["PUBLIC"])
    check(_xpassive > 0 and _xpriv > 0 and _xpassive < len(_xf) and _xpriv < len(_xf),
          f"and it separates the two facts a buyer acts on: {_xpassive:,} passive "
          f"crossings that a development can be asked to signal, {_xpriv:,} private "
          f"ones that are not a public right")

print()
print("enforcement history (EPA ECHO)")
import build_enforcement as _be                                      # noqa: E402

# The cut is "a regulator DID something", and the quarters floor is measured,
# not picked: 8,177 Texas facilities have at least one quarter out of
# compliance, which is ordinary, against 5,032 with a year or more.
check(_be.MIN_QTRS_NC == 4,
      "a year out of compliance is the floor, because one quarter is ordinary")
check(_be.qualifies({"FAC_FORMAL_ACTION_COUNT": "1"})
      and _be.qualifies({"FAC_PENALTY_COUNT": "2"})
      and _be.qualifies({"FAC_QTRS_WITH_NC": "4"}),
      "a formal action, a penalty or four quarters each qualify on their own")
check(not _be.qualifies({"FAC_QTRS_WITH_NC": "3"})
      and not _be.qualifies({"FAC_FORMAL_ACTION_COUNT": "0", "FAC_PENALTY_COUNT": "0"})
      and not _be.qualifies({}),
      "three quarters, zero counts and an empty row do not — the layer is about "
      "action taken, not about being regulated")
check(_be._num("$1,234,567") == 1234567.0 and _be._num("") == 0.0 and _be._num(None) == 0.0,
      "ECHO writes penalties with a dollar sign and thousands separators, and a "
      "blank is zero rather than a crash")

_el = _sl.enforcement_line
check(_el({}) is None, "no fields and no environment pass is silence")
check(_el({"parcel.enforce_checked_m": 5000.0}).startswith("no facility with a formal action"),
      "the pass having run and found nothing is a finding")
# The marker has to be the enforcement layer's own. Orange County carries
# env_checked_m on all 45,893 parcels from a run that predates the enforcement
# layer and enforce_m on none of them, so gating on env_checked_m printed
# "no facility with a formal action within 5 km" — a measured absence — for a
# query that had never been made, on every parcel in Texas.
check(_el({"parcel.env_checked_m": 10000.0}) is None,
      "...but the ENVIRONMENT pass having run is not the enforcement layer having "
      "been consulted: a county stamped before that layer existed says nothing "
      "here rather than reporting an absence nobody measured")
check(_el({"parcel.env_checked_m": 10000.0, "parcel.enforce_checked_m": 5000.0})
      .startswith("no facility with a formal action"),
      "...and once it has been consulted, the absence is a finding again")
_ep2 = _el({"parcel.enforce_m": 3841.0, "parcel.enforce_name": "CITY OF MART WWTP",
            "parcel.enforce_actions": 2, "parcel.enforce_penalties": 2,
            "parcel.enforce_penalty_usd": 67845, "parcel.enforce_qtrs_nc": 4,
            "parcel.enforce_last": "2023-08-14"})
check("3.8 km" in _ep2 and "2 formal actions" in _ep2
      and "2 penalties totalling $67,845" in _ep2
      and "4 quarters out of compliance" in _ep2,
      "the row names the facility, the distance, the actions, the money and the "
      "time out of compliance: " + _ep2)
check("belongs to the FACILITY, not to this land" in _ep2,
      "...and refuses to turn a facility's compliance record into a finding "
      "about the acre next door")
_e1 = _el({"parcel.enforce_m": 620.0, "parcel.enforce_name": "X",
           "parcel.enforce_penalties": 1, "parcel.enforce_penalty_usd": 5000,
           "parcel.enforce_actions": 1})
check("1 penalty totalling $5,000" in _e1 and "1 formal action" in _e1
      and "penalties" not in _e1 and "actions" not in _e1,
      "one penalty and one action are singular — a row that says '1 penalties' "
      "reads as generated: " + _e1)

_etypes = {"parcel.enforce_m": "double", "parcel.enforce_name": "string",
           "parcel.enforce_actions": "double", "parcel.enforce_penalties": "double",
           "parcel.enforce_penalty_usd": "double", "parcel.enforce_last": "string",
           "parcel.enforce_qtrs_nc": "double", "parcel.enforce_1km": "double"}
_ewrong = {k: _bi.kind(k) for k, v in _etypes.items() if _bi.kind(k) != v}
check(not _ewrong,
      f"a dollar figure and three counts index as numbers — indexed as text, "
      f"'over $100,000' would screen the wrong tracts in silence (wrong: {_ewrong})")
check(all(k in _sl.SITE_FIELDS for k in _etypes),
      "and all eight travel with the site document")

import environment_bulk as _eb                                       # noqa: E402
check(all(k in _eb.FIELDS for k in _etypes),
      "the environment pass declares every one of them, so a re-run clears the "
      "old value instead of leaving a stale penalty beside a new distance")

_epath = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..",
                                      "data", "facilities", "enforcement.geojson"))
if os.path.exists(_epath):
    with open(_epath, encoding="utf-8") as _fh:
        _ef = json.load(_fh)["features"]
    _eoob = [x for x in _ef if not (-107 <= x["geometry"]["coordinates"][0] <= -93
                                    and 25 <= x["geometry"]["coordinates"][1] <= 37)]
    check(not _eoob,
          f"every one of the {len(_ef):,} facilities lands inside Texas — ECHO's "
          f"own TX rows include coordinates in Louisiana and Delaware (strays: "
          f"{len(_eoob)})")
    check(all(_be.qualifies({"FAC_FORMAL_ACTION_COUNT": x["properties"]["FORMAL_ACTIONS"] or 0,
                             "FAC_PENALTY_COUNT": x["properties"]["PENALTY_COUNT"] or 0,
                             "FAC_QTRS_WITH_NC": x["properties"]["QTRS_IN_NC"] or 0})
              for x in _ef),
          "and every one of them earns its place by the same rule the builder "
          "applied — nothing is in the layer that a re-run would exclude")
    check(not any("SNC_FLG" in x["properties"] for x in _ef),
          "EPA's significant-non-compliance flag is absent, because it reads 'N' "
          "on all 170,713 Texas rows and a field that is always false is worse "
          "than no field")

print()
print("tall structures and the FAA notice height")
import build_obstacles as _bo                                        # noqa: E402

check(_bo.MIN_AGL_FT == 200,
      "the cut is 200 ft because that is 14 CFR 77.9(a)'s own notice threshold, "
      "not a round number picked for tidiness")
check(set(_bo.COVERED_ELSEWHERE) == {"WINDMILL", "T-L TWR"},
      "turbines and transmission towers are excluded — 36,860 of Texas's 68,477 "
      "obstacles, both already stamped from sources that carry megawatts and kV")
check(abs(_bo.dms("30 10 45.00N") - 30.179167) < 1e-5
      and abs(_bo.dms("088 04 39.00W") + 88.077500) < 1e-5,
      "DOF coordinates parse, and a WESTERN longitude comes back NEGATIVE — the "
      "sign is the whole difference between Texas and the Indian Ocean")
check(_bo.dms("30 10 45.00") is None and _bo.dms("30 60 45.00N") is None
      and _bo.dms("") is None and _bo.dms("30 10 60.00N") is None,
      "a missing hemisphere, 60 minutes, 60 seconds and an empty field are each "
      "refused rather than silently mis-parsed")

# 14 CFR 77.9 arithmetic. Both limbs reach exactly 200 ft at their outer edge,
# which is what makes the flat rule the right thing beyond 20,000 ft.
_fn = _sl.faa_notice_height_ft
check(_fn(None)[0] == 200 and "no airport in range" in _fn(None)[1],
      "with no airport in range the answer is the flat 200 ft rule")
check(_fn(3048.0)[0] == 100, "10,000 ft from an airport, 100:1 gives 100 ft")
check(_fn(1524.0)[0] == 50, "5,000 ft gives 50 ft — the constraint tightens as you close")
check(_fn(6096.0)[0] == 200 and "beyond the 20,000 ft slope" in _fn(6096.0)[1],
      "at 20,000 ft the slope reaches exactly 200 ft and the flat rule takes over, "
      "so the two limbs meet without a step")
check(_fn(60.0)[0] >= 1,
      "and a parcel on the airport fence gets a positive number, not a zero that "
      "would read as 'nothing may be built'")

_av = _sl.aviation_line
check(_av({}) is None, "no airport, no obstacle and no services pass is silence")
_a1 = _av({"parcel.airport_m": 3200.0, "parcel.airport_name": "Llano Muni",
           "parcel.obstacle": "Tower 1,200 ft, Llano", "parcel.obstacle_m": 2100.0,
           "parcel.obstacle_ft": 1200, "parcel.obstacle_lit": "red",
           "parcel.obstacles_5mi": 3})
check("104 ft above ground" in _a1 and "100:1 slope" in _a1 and "Llano Muni 2.0 mi" in _a1,
      "near an airport the notice height comes off the slope, and the airport is "
      "named: " + _a1[:120])
check("nearest structure of that height" in _a1 and "tallest" not in _a1,
      "...and the structure is called the NEAREST one, because that is what a "
      "nearest-neighbour query returns — calling it the tallest would claim "
      "something about the others in range that nothing checked")
check("not to the end of its nearest runway" in _a1 and "stricter 100:1 limb" in _a1
      and "not a determination, which only the FAA makes" in _a1,
      "the row states all three of its own limits: the airport point stands in "
      "for the runway end, the stricter limb is assumed because no runway length "
      "is carried, and the FAA alone determines")

_otypes = {"parcel.obstacle": "string", "parcel.obstacle_m": "double",
           "parcel.obstacle_ft": "double", "parcel.obstacle_type": "string",
           "parcel.obstacle_lit": "string", "parcel.obstacles_5mi": "double"}
_owrong = {k: _bi.kind(k) for k, v in _otypes.items() if _bi.kind(k) != v}
check(not _owrong, f"every obstacle field indexes as its own type (wrong: {_owrong})")
check(all(k in _sl.SITE_FIELDS for k in _otypes),
      "and all six travel with the site document")
_owritten = (set(f"parcel.{k}{sfx}" for k in _sv2.KEY.values() for sfx in ("", "_m"))
             | {v for ex in _sv2.EXTRA.values() for v in ex.values()}
             | {v[1] for v in _sv2.COUNT.values()})
check(not [f for f in _otypes if f not in _owritten],
      "and every one is a field the pass actually stamps")

_opath = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..",
                                      "data", "facilities", "obstacles.geojson"))
if os.path.exists(_opath):
    with open(_opath, encoding="utf-8") as _fh:
        _of = json.load(_fh)["features"]
    check(all(x["properties"]["AGL_FT"] >= 200 for x in _of),
          f"every one of the {len(_of):,} kept structures stands 200 ft or more")
    check(not [x for x in _of if x["properties"]["TYPE"] in _bo.COVERED_ELSEWHERE],
          "and none is a turbine or a transmission tower")
    _ooob = [x for x in _of if not (-107 <= x["geometry"]["coordinates"][0] <= -93
                                    and 25 <= x["geometry"]["coordinates"][1] <= 37)]
    check(not _ooob, f"every one lands inside Texas (strays: {len(_ooob)})")
    # The extreme heights here are REAL, and the reflex to filter them would
    # have deleted four true facts: two border aerostats and the 2,000 ft
    # broadcast masts. A plausibility cap belongs where the data is wrong, and
    # this is the one source this session where it was not.
    _otall = sorted((x["properties"]["AGL_FT"] for x in _of), reverse=True)
    check(_otall[0] > 9000,
          f"the tallest entries are kept, not capped — Texas really does have "
          f"tethered aerostats on the border at {_otall[0]:,} ft")

print()
print("traffic trend, measured and never projected")
import traffic_bulk as _tb                                           # noqa: E402

check([y for _, _, y in _tb.SPANS] == [5, 10, 19],
      "the spans are five, ten and NINETEEN years — TxDOT's oldest field is 2006 "
      "against a 2025 latest, and calling that twenty would overstate the base "
      "year by one")
check(_tb.growth_pct(13000, 10000) == 30.0 and _tb.growth_pct(900, 1000) == -10.0,
      "growth is a plain change between two counts, and a fall comes back negative")
check(_tb.growth_pct(100, 0) is None and _tb.growth_pct(100, None) is None
      and _tb.growth_pct(None, 100) is None and _tb.growth_pct(100, "n/a") is None,
      "a zero base, a missing base and a non-numeric one are each None — a station "
      "whose older count is absent has no trend, not an infinite one")

# The case that settles why ACRE reports spans instead of a projection: a real
# Limestone station falls 15% over nineteen years and rises 22% over ten. Any
# single fitted rate through that series is wrong in one direction or the other,
# and would carry TxDOT's name while doing it.
_tt = _sl.traffic_line({"parcel.aadt": 5334, "parcel.aadt_year": 2025,
                        "parcel.aadt_road": "SH 164", "parcel.aadt_m": 611.0,
                        "parcel.aadt_5yr_pct": 8.0, "parcel.aadt_10yr_pct": 22.0,
                        "parcel.aadt_19yr_pct": -15.0, "parcel.aadt_trend_yr": 19})
check("-15% over 19 yr" in _tt and "+22% over 10 yr" in _tt and "+8% over 5 yr" in _tt,
      "all three spans are reported, longest first, and they disagree in sign — "
      "which is the whole argument against fitting one rate: " + _tt[:110])
check("NOT a projection" in _tt and "TxDOT publishes no forward AADT" in _tt,
      "...and the row says outright that this is measured, not projected, and why")
_tn = _sl.traffic_line({"parcel.aadt": 900, "parcel.aadt_year": 2025,
                        "parcel.aadt_road": "FM 12", "parcel.aadt_m": 2100.0})
check("over" not in _tn and "NOT a projection" not in _tn,
      "a station with no history carries no trend and no disclaimer about one: " + _tn)

_ttypes = {"parcel.aadt_10yr_pct": "double", "parcel.aadt_19yr_pct": "double",
           "parcel.aadt_trend_yr": "double"}
check(not {k: _bi.kind(k) for k, v in _ttypes.items() if _bi.kind(k) != v},
      "the two new percentages and the span index as numbers")
check(all(k in _sl.SITE_FIELDS for k in _ttypes),
      "and travel with the site document")
check(all(k in _tb.FIELDS for k in _ttypes),
      "and the pass declares them, so a re-run clears a stale trend rather than "
      "leaving a nineteen-year figure beside a fresh five-year one")

print()
print("wildfire hazard potential (USFS WHP 2023)")
import build_wildfire as _bw                                        # noqa: E402
import wildfire_bulk as _wb2                                        # noqa: E402

# The class codes were read off the raster's own value attribute table, not
# recalled. The distinction that matters is 6 and 7: they are the ABSENCE of a
# hazard class, and folding them into the ordinal scale would rank a lake as
# more dangerous than a Very High hillside in any numeric screen.
check(_bw.CLASS == {1: "Very Low", 2: "Low", 3: "Moderate", 4: "High",
                    5: "Very High", 6: "Non-burnable", 7: "Water"},
      "the WHP classes come from the raster's own attribute table")
check(_bw.HAZARD_SCALE == (1, 2, 3, 4, 5) and 6 not in _bw.HAZARD_SCALE
      and 7 not in _bw.HAZARD_SCALE,
      "the hazard SCALE stops at 5 — Non-burnable and Water are off it, so no "
      "numeric screen can rank a lake above a Very High hillside")
check(_bw.HIGH == (4, 5), "High and Very High are the two the window share counts")

check(_wb2.window_radius_px(0) == 1 and _wb2.window_radius_px(None) == 1,
      "a parcel with no acreage still gets one pixel, never zero — a zero-radius "
      "window is an empty array and a silent absence")
check(_wb2.window_radius_px(10) == 1 and _wb2.window_radius_px(100000) == _wb2.MAX_R_PX,
      "a ten-acre tract is under one 270 m pixel, and a vast one is capped so the "
      "window stays about the parcel rather than the county")

_wl = _sl.wildfire_line
check(_wl({}) is None, "no fuel model, no hazard class and no pass is silence")
_w1 = _wl({"parcel.fuel_model": "GR2", "parcel.burnable_pct": 88.0,
           "parcel.high_fuel_pct": 12.0, "parcel.whp_class": "Moderate",
           "parcel.whp_high_pct": 6.0, "parcel.whp_checked": True})
check("GR2" in _w1 and "USFS hazard potential Moderate" in _w1,
      "the fuel model and the hazard class stand BESIDE each other — the first "
      "says what would burn, the second whether a fire would be hard to contain")
check("RANKS places against each other" in _w1
      and "not a probability that this tract burns" in _w1
      and "insurance rating" in _w1,
      "...and the row refuses all three misreadings of a hazard class")
_w2 = _wl({"parcel.whp_class": "Water", "parcel.whp_checked": True})
check("ABSENCE of a hazard class" in _w2 and "neither carries a number" in _w2,
      "water says in words why it has no number")
check("no USFS hazard class coded" in _wl({"parcel.whp_checked": True}),
      "a parcel the pass measured and found uncoded says so, rather than going quiet")

_wtypes = {"parcel.whp_checked": "bool", "parcel.whp_class": "string",
           "parcel.whp_value": "double", "parcel.whp_high_pct": "double",
           "parcel.whp_burnable_pct": "double"}
check(not {k: _bi.kind(k) for k, v in _wtypes.items() if _bi.kind(k) != v},
      "the class number indexes as a number and the measured-absence marker as a bool")
check(all(k in _sl.SITE_FIELDS for k in _wtypes) and all(k in _wb2.FIELDS for k in _wtypes),
      "all five travel with the site document and are declared by the pass")

_wpath = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..",
                                      "data", "wildfire", "whp_texas.tif"))
if os.path.exists(_wpath):
    import rasterio as _rio                                          # noqa: E402
    with _rio.open(_wpath) as _wr:
        check(str(_wr.crs) == "EPSG:5070",
              f"the clip stays in the source's own CONUS Albers ({_wr.crs}) — "
              f"reprojecting a class raster resamples categories into ones that "
              f"were never in it")
        check(_wr.res == (270.0, 270.0), f"at the source's 270 m pixel {_wr.res}")
        _wnd = int(_wr.nodata or 255)
        _wa = _wr.read(1)
    _wbad = set(int(v) for v in _wa.flatten().tolist()) - set(_bw.CLASS) - {_wnd}
    check(not _wbad,
          f"and every pixel is a coded class or nodata — nothing outside the "
          f"attribute table survived the clip (strays: {sorted(_wbad)})")

print()
print("geoai audit: geometry repair, weight sensitivity, discount clusters")
_pt = _mod("polytree")
_bow = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[(0, 0), (2, 2), (2, 0), (0, 2), (0, 0)]]}, "properties": {"NAME": "bow-tie"}}
_ok = {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [[(5, 5), (6, 5), (6, 6), (5, 6), (5, 5)]]}, "properties": {"NAME": "square"}}
_tr = _pt.PolyTree([_bow, _ok])
check(_tr.repaired == 1 and _tr.dropped == 0 and _tr.first_many([0.5, 5.5, 9.0], [1.0, 5.5, 9.0]) == [{"NAME": "bow-tie"}, {"NAME": "square"}, None],
      "an invalid ring is repaired with make_valid, counted, and still answers point-in-polygon")
_sens = _mod2 = None
import importlib.util as _ilu2
_spec = _ilu2.spec_from_file_location("industrial_sensitivity", os.path.join(os.path.dirname(os.path.abspath(__file__)), "industrial_sensitivity.py"))
_sens = _ilu2.module_from_spec(_spec); _spec.loader.exec_module(_sens)
_sa = _sens.analyse(_sens.synthetic(300))
check(_sa["n"] == 300 and len(_sa["rows"]) == 12 and 0.9 <= _sa["min_spearman"] <= 1.0 and 0 <= _sa["stable_pct"] <= 100
      and all(abs(sum(w.values()) - 1.0) < 1e-9 for _, w in _sens.perturbations(_sens.isc.WEIGHTS)),
      "twelve renormalised perturbations, a rank correlation and a stable share come back")
check(abs(_sens.spearman([1, 2, 3, 4], [1, 2, 3, 4]) - 1.0) < 1e-9 and abs(_sens.spearman([1, 2, 3, 4], [4, 3, 2, 1]) + 1.0) < 1e-9
      and _sens.klass(39.9) == 0 and _sens.klass(40) == 1 and _sens.klass(100) == 3, "rank correlation and the fixed classes behave")
check(_sens.composite({"freight": None, "power": 80.0, "utilities": 70.0, "buildable": None, "momentum": None, "cost": None}, _sens.isc.WEIGHTS) is None
      and abs(_sens.composite({"freight": 80.0, "power": 60.0, "utilities": None, "buildable": None, "momentum": None, "cost": None}, _sens.isc.WEIGHTS) - 70.0) < 1e-9,
      "no freight, no composite; the rest renormalises over the resolved sub-scores")
_spec = _ilu2.spec_from_file_location("lead_clusters", os.path.join(os.path.dirname(os.path.abspath(__file__)), "lead_clusters.py"))
_lc2 = _ilu2.module_from_spec(_spec); _spec.loader.exec_module(_lc2)
import random as _rnd2
_r = _rnd2.Random(3)
_lons = [-98.7 + _r.random() * 0.2 for _ in range(200)]; _lats = [30.7 + _r.random() * 0.2 for _ in range(200)]
_clustered = [0.2 + 0.1 * _r.random() if (lo < -98.65 and la < 30.75) else 0.8 + 0.1 * _r.random() for lo, la in zip(_lons, _lats)]
_randv = [_r.random() for _ in range(200)]
_ca, _ra = _lc2.analyse(_lons, _lats, _clustered), _lc2.analyse(_lons, _lats, _randv)
check(_ca["moran"]["I"] > 0.5 and _ca["moran"]["p_sim"] <= 0.01 and _ca["gi_star"]["deep_discount_clusters"] > 0
      and _ra["moran"]["p_sim"] > 0.05 and _ca["moran_alt"]["I"] > 0.4, f"a planted discount cluster is found (I={_ca['moran']['I']:.2f}) and a random field is not (p={_ra['moran']['p_sim']:.2f})")
check(_lc2.analyse([0, 1], [0, 1], [1, 2]).get("note", "").startswith("fewer than 10"), "too few targets means no inference, not a number")
import numpy as _np2
check(_lc2.fdr(_np2.array([0.001, 0.02, 0.3, 0.9])).tolist() == [True, True, False, False] and _lc2.fdr(_np2.array([0.5, 0.6])).tolist() == [False, False],
      "Benjamini-Hochberg keeps the small p-values and rejects none when all are large")

print()
print("well depth surface")
_spec = _ilu2.spec_from_file_location("well_depth_surface", os.path.join(os.path.dirname(os.path.abspath(__file__)), "well_depth_surface.py"))
_wds = _ilu2.module_from_spec(_spec); _spec.loader.exec_module(_wds)
check(_wds.dedupe([(-98.0, 30.0, 100.0), (-98.0, 30.0, 300.0), (-98.1, 30.0, 50.0)]) == [(-98.0, 30.0, 200.0), (-98.1, 30.0, 50.0)],
      "duplicate well coordinates are averaged before weighting")
_r5 = _rnd2.Random(11)
_w5 = [(-98.0 + 0.2 * _r5.random(), 30.0 + 0.2 * _r5.random()) for _ in range(300)]
_w5 = [(x, y, 100.0 + 800.0 * (x + 98.0) / 0.2 + _r5.gauss(0, 10)) for x, y in _w5]     # depth rises east, a smooth field
_idw = _wds.IDW(_w5)
_cv = _idw.loocv()
check(_cv["n"] == 300 and _cv["powers"][str(_cv["best_power"])]["RMSE"] < 0.3 * _cv["baseline_geomean_rmse"],
      f"on a smooth field IDW beats the mean baseline by far (RMSE {_cv['powers'][str(_cv['best_power'])]['RMSE']:.0f} vs {_cv['baseline_geomean_rmse']:.0f} ft)")
_est, _near = _idw.predict([-97.9, -97.0], [30.1, 30.1], _cv["best_power"])
check(400 < _est[0] < 600 and _near[0] < 3000 and _near[1] > 3000, f"a target mid-field reads mid-depth ({_est[0]:.0f} ft) and a target 80 km east is beyond support")

print()
print("driver --redo")
_led = {"Llano": {"roads": "ok", "services": "ok"}, "Wise": {"services": "FAILED: x"}, "Kerr": {"roads": "ok"}}
check(_ic.redo(_led, ["Llano", "Wise", "Kerr", "Nowhere"], ["services"]) == 2 and "services" not in _led["Llano"] and "services" not in _led["Wise"]
      and _led["Llano"]["roads"] == "ok" and _led["Kerr"] == {"roads": "ok"}, "redo drops only the named passes, counts them, and leaves the rest of the ledger alone")

print()
print("price card")
_spec = _ilu2.spec_from_file_location("pricecard", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pricecard.py"))
_pc = _ilu2.module_from_spec(_spec); _spec.loader.exec_module(_pc)
_tgt = {"acres": 630.0, "land_value": 7_182_000.0, "local_band_median_vpa": 18_000.0, "value_ratio": 0.63, "area_value_pct": 0.9, "local_comps": 41}
_c0 = _pc.price_card(_tgt, None, dev_score=91.0)
check(_c0["tier"] == "ASSESSED" and _c0["estimated_acquisition"]["value"] == round(7_182_000 * _pc.ASSESSED_TO_MARKET)
      and _c0["comparable_implied_value"]["value"] == round(18_000 * _pc.ASSESSED_TO_MARKET * 630) and _c0["spread"] > 0
      and _c0["acquisition_score"] is not None and _c0["acquisition_score"] <= 70.0 and "non-disclosure" in _c0["provenance"],
      f"roll-only evidence gives an assessed comparison capped at 70: score {_c0['acquisition_score']}, spread {_c0['spread_pct']:+.0f}%")
_c1 = _pc.price_card(_tgt, {"asking": 8_820_000.0, "asking_source": "listing"}, dev_score=91.0)
check(_c1["tier"] == "ASKING" and _c1["estimated_acquisition"]["value"] == 8_820_000 and _c1["estimated_acquisition"]["source"] == "listing"
      and _c1["acquisition_score"] <= 85.0, "an asking price sets the acquisition figure and lifts the cap to 85")
_c2 = _pc.price_card(_tgt, {"asking": 8_820_000.0, "comps": [{"price_per_acre": 22_500.0, "source": "MLS", "licence": "licensed"},
                                                          {"price_per_acre": 21_000.0, "source": "MLS", "licence": "licensed"},
                                                          {"price_per_acre": 24_000.0, "source": "MLS", "licence": "licensed"}]}, dev_score=91.0)
check(_c2["tier"] == "CLOSED_SALES" and _c2["comparable_implied_value"]["value"] == round(22_500 * 630) and _c2["spread"] == round(22_500 * 630 - 8_820_000)
      and abs(_c2["spread_pct"] - 60.7) < 0.2 and _c2["acquisition_score"] == 91.0 and _c2["label"].startswith("potentially undervalued"),
      f"closed comps: implied {_c2['comparable_implied_value']['value']:,}, spread {_c2['spread']:,} ({_c2['spread_pct']:+.1f}%), score {_c2['acquisition_score']}")
_c3 = _pc.price_card({"acres": 12.0, "land_value": 480_000.0}, None, dev_score=None)
check(_c3["tier"] == "ASSESSED" and _c3["comparable_implied_value"] is None and _c3["spread"] is None and _c3["acquisition_score"] is None,
      "no roll comparison and no development score: an acquisition figure, no spread, no score")
check(_pc.price_card({"land_value": 1000.0}).get("why_none") == "no acreage on record", "no acres, no card")
_pl = _pc.price_line(_c2)
check(_pl.startswith("acquisition $8.82M (listing) · comparable implied $14.18M · spread +$5.36M (+61%) · ACQUISITION SCORE 91/100 — potentially undervalued development land")
      and "evidence: closed comps" in _pl, "the price row reads like the brief's example: " + _pl)
check(_pc.price_line(_c0).endswith("Texas is a non-disclosure state, no sale price is public; a licensed comps feed is what turns this into a bid figure"),
      "roll-only evidence says so in the row")
_fl = _pc.usda_floor()
check(_fl is None or ("Pasture" in _fl and _fl["Pasture"][1] > 1000), "the USDA floor loads when built and is a state average per acre")
check(_pc.load_market("Nowhere") == {}, "no market file, no market facts — nothing invented")

print()
print("road tiles")
_rb3 = _mod("roads_bulk")
_tl = _rb3.tiles((-97.05, 32.5, -96.5, 33.05))
check(len(_tl) == 9 and all(t[2] - t[0] <= 0.25 + 1e-9 and t[3] - t[1] <= 0.25 + 1e-9 for t in _tl)
      and abs(min(t[0] for t in _tl) + 97.05) < 1e-9 and abs(max(t[2] for t in _tl) + 96.5) < 1e-9 and len(_rb3.tiles((-98.7, 30.7, -98.6, 30.8))) == 1,
      "a county box is cut into tiles no wider than a quarter degree that cover it exactly; a small box stays whole")

print()
print("buyer personas")
import personas as _ps
_dc = {"parcel.gross_acres": 630.0, "parcel.land_value": 7_182_000.0, "parcel.grid_hv_m": 640.0, "parcel.substation_m": 2600.0,
       "parcel.water_ccn": "CITY OF X", "parcel.sewer_ccn": "NONE", "parcel.highway_m": 1770.0, "parcel.interchange_m": 4200.0,
       "parcel.sfha_fraction": 0.032, "parcel.in_city": "NONE", "parcel.etj_of": "NONE", "parcel.city_50k_m": 20 * _ps.MI,
       "parcel.growth_score": 78.0, "parcel.school_score": 85.0, "parcel.nearest_road_m": 30.0, "parcel.town_5k_m": 6 * _ps.MI, "parcel.rail_m": 900.0,
       "parcel.dem_slope_pct": 1.2, "parcel.ercot_queue_ia_mw": 5180}
_f = _ps.fits(_dc)
check(_f["data_center"]["fit"] is not None and _f["data_center"]["fit"] >= 85 and any("fiber" in u for u in _f["data_center"]["unmeasured"])
      and _f["data_center"]["fit"] <= 90.0, f"the brief's 630-acre site fits a data-center developer ({_f['data_center']['fit']}) with fiber unstamped, listed as unmeasured and the fit capped for it")
check(_f["industrial"]["fit"] >= 85 and _f["residential"]["fit"] >= 75, "and the industrial and residential buyers")
_small = _ps.fit("data_center", {**_dc, "parcel.gross_acres": 60.0})
check(_small["fit"] is None and "100+ acres" in _small["why_none"], "sixty acres is not a data-center site whatever the power")
_zoned = _ps.fit("industrial", {**_dc, "parcel.in_city": "Fort Worth", "parcel.zoning_class": "residential"})
check(_zoned["fit"] < _f["industrial"]["fit"] and any("entitlement" in x for x in _zoned["penalties"]), "residential zoning inside a city costs the industrial fit")
_bare = _ps.fit("residential", {"parcel.gross_acres": 12.0})
check(_bare["fit"] is None and _bare["why_none"] == "nothing measured", "no passes, no fit — not a made-up number")
check(_ps.fit_line(_small).startswith("data-center developer: not a fit — 100+ acres") and "fit " in _ps.fit_line(_f["industrial"]),
      "the buyers row says the fit or why there is none")
check(all(abs(sum(c[5] for c in p["criteria"]) - 1.0) < 1e-9 for p in _ps.PERSONAS.values()), "every persona's weights sum to one")
_busy = _ps.fit("residential", {**_dc, "parcel.lots_1mi": 400})
_raw = _ps.fit("residential", {**_dc, "parcel.lots_1mi": 0})
check(_busy["fit"] > _raw["fit"] and any("platted lots" in x for x in _raw["penalties"]) and not _ps.PERSONAS["residential"]["unmeasured"],
      "platted lots within a mile are measured for the residential buyer now, and raw land pays for their absence")

print()
print("market import: the licensed-feed door")
import market_import as _mi
_rows = [{"APN": "12345", "Asking": "$1,250,000", "Date": "2026-08-01", "Acres": "630"},
         {"APN": "", "Asking": "900000", "Date": "", "Acres": ""},
         {"APN": "67890", "Asking": "n/a", "Date": "", "Acres": "5"}]
_new, _rej = _mi.parse_rows(_rows, "asking", "Broker export", "licensed:test")
check(_new == {"12345": {"asking": 1250000.0, "asking_source": "Broker export", "asking_licence": "licensed:test",
                         "asking_date": "2026-08-01", "acres": 630.0}} and [r for _, r in _rej] == ["no apn", "asking price is not a number"],
      f"an asking price arrives with its source and licence; a row without an apn or a price is rejected, not guessed ({_rej})")
_c1, _ = _mi.parse_rows([{"apn": "12345", "price_per_acre": "22500", "date": "2026-03-15", "acres": "412", "distance_mi": "3.2"}], "comps", "Title co", "licensed:test")
_m = _mi.merge(_mi.merge({"parcels": _new}, _c1), _c1)
check(len(_m["parcels"]["12345"]["comps"]) == 1 and _m["parcels"]["12345"]["asking"] == 1250000.0
      and _m["parcels"]["12345"]["comps"][0]["licence"] == "licensed:test",
      "re-importing the same comps is idempotent and the asking price survives the merge")
_s, _srej = _mi.parse_rows([{"apn": "1", "price": "500000"}], "sales", "x", "y")
check(not _s and _srej[0][1] == "a closed sale needs its date", "a closed sale without a date is not a comp")
import pricecard as _pcm
_card = _pcm.price_card({"acres": 630.0, "land_value": 7_182_000.0, "local_band_median_vpa": 18000.0, "local_comps": 12},
                        _m["parcels"]["12345"], dev_score=94.0)
check(_card["tier"] == "CLOSED_SALES" and abs(_card["comparable_implied_value"]["value"] - 22500.0 * 630.0) < 1
      and abs(_card["estimated_acquisition"]["value"] - 1_250_000.0) < 1 and _card["estimated_acquisition"]["source"] == "Broker export"
      and _card["acquisition_score"] == 94.0,
      f"the imported asking price and closed comp carry the card to CLOSED_SALES: {_card['tier']}, implied {_card['comparable_implied_value']['value']:,.0f}, score {_card['acquisition_score']}")

print()
print("calibration score: the broker's buckets against the key")
import calibration_score as _cs
check(_cs.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == 1.0 and _cs.spearman([1, 2, 3, 4], [40, 30, 20, 10]) == -1.0
      and _cs.spearman([1, 1, 1], [1, 2, 3]) is None and _cs._rank([5, 1, 5]) == [2.5, 1.0, 2.5],
      "Spearman on ranks with ties averaged; a constant is not rankable")
check(_cs.concordance([90, 80, 20, 10], [3, 2, 1, 0]) == 1.0 and _cs.concordance([10, 20, 80, 90], [3, 2, 1, 0]) == 0.0
      and _cs.concordance([50, 50], [3, 0]) == 0.5, "concordance: every chase/look above every pass/not_touch is 1, reversed is 0, a tie is a coin")
_key = [{"packet_index": i + 1, "apn": f"A{i}", "acres": 40 + 10 * i, "engine_score": s, "band_lo": s - 12, "band_hi": s + 12, "bulk_score": s}
        for i, s in enumerate([82, 75, 66, 61, 55, 48, 41, 33, 24, 15])]
_ans = [{"packet_index": str(i + 1), "bucket": b, "human_score": ""} for i, b in
        enumerate(["chase", "chase", "look", "look", "look", "pass", "pass", "not touch", "pass", "not_touch"])]
_ev = _cs.evaluate(_key, _ans + [{"packet_index": "11", "bucket": "chase", "human_score": ""}, {"packet_index": "3", "bucket": "meh", "human_score": ""}])
check(_ev["n"] == 10 and len(_ev["rejected"]) == 2 and _ev["engine"]["spearman"] > 0.9 and _ev["engine"]["p_perm"] < 0.05
      and _ev["engine"]["auc"] == 1.0 and _ev["class_agreement"]["within_one"] == 1.0 and "acres" in _ev["baselines"],
      f"a broker who sorts like the engine gives rho {_ev['engine']['spearman']:+.2f} (p {_ev['engine']['p_perm']:.3f}); unknown parcels and buckets are rejected, not guessed")
_rev = _cs.evaluate(_key, list(reversed([dict(a, packet_index=str(10 - i)) for i, a in enumerate(_ans)])))
check(_rev["engine"]["spearman"] < -0.9 and "AGAINST" in _rev["verdict"], "a broker who sorts the other way is a directional error, named as one")
check(_cs.bucket_of("Not Touch") == "not_touch" and _cs.bucket_of("buy") == "chase" and _cs.bucket_of("") is None
      and _cs.engine_class(70) == "chase" and _cs.engine_class(29.9) == "not_touch", "bucket spellings and the declared class cuts")
check("Spearman" in _cs.report("Demo", _ev) and "Finding:" in _cs.report("Demo", _ev), "the report has the protocol's shape")

print()
print("slope: 3DEP DEM under every parcel")
import slope_bulk as _sb
import numpy as _np
_plane = _np.fromfunction(lambda i, j: 100.0 + 3.0 * j, (9, 9))        # rises 3 m per 30 m cell to the east: 10%
_s, _z = _sb.horn_slope_pct(_plane.astype("float32"), 30.0)
check(abs(float(_s[4, 4]) - 10.0) < 1e-6 and _np.isnan(_s[0, 0]), f"Horn's slope on a 10% plane is 10%, and an edge cell with no neighbour is NaN ({float(_s[4, 4]):.3f})")
_hole = _plane.copy(); _hole[4, 4] = _sb.NODATA
_s2, _z2 = _sb.horn_slope_pct(_hole.astype("float32"), 30.0)
check(_np.isnan(_s2[4, 4]) and _np.isnan(_z2[4, 4]) and _sb.window_stats(_z2, _s2, 4, 4, 1) is None
      and _sb.window_stats(_z2, _s2, 1, 1, 1)["slope"] == 10.0,
      "nodata is a hole, never an elevation: no stamp at the hole, the plane's slope beside it")
_w = _sb.window_stats(_z, _s, 4, 4, 2)
check(_w == {"elev": 112.0, "slope": 10.0, "p90": 10.0, "relief": 12.0}, f"window stats: centroid elevation, mean and p90 slope, relief ({_w})")
_tl30 = _sb.tiles(0.0, 0.0, 60000.0, 45000.0, 30.0, 6000)
_tl10 = _sb.tiles(0.0, 0.0, 60000.0, 45000.0, 10.0, 2500)
check(len(_tl30) == 1 and _tl30[0][0] == (0.0, 0.0, 60000.0, 45000.0) and len(_tl10) == 3 * 2
      and all(pd[0] <= co[0] and pd[1] <= co[1] and pd[2] >= co[2] and pd[3] >= co[3] for co, pd in _tl10)
      and abs(sum((co[2] - co[0]) * (co[3] - co[1]) for co, _ in _tl10) - 60000.0 * 45000.0) < 1e-3,
      f"a county box is one tile at 30 m and six at 10 m; the cores tile the box exactly and every fetch box pads its core ({len(_tl10)} tiles)")
check(_sb.radius_px(40.0, 30.0) == 8 and _sb.radius_px(40.0, 10.0) == 23 and _sb.radius_px(5000.0, 10.0) == 51 and _sb.radius_px(None, 10.0) == 1,
      "the window radius scales with the resolution and keeps the land-cover pass's cap")
check("slope" in _ic.PASSES and _ic.ORDER.index("slope") == _ic.ORDER.index("landcover") + 1
      and all(f in _sl.SITE_FIELDS for f in _sb.FIELDS) and "terrain" in _sl.LINES,
      "the slope pass is in the chain after land cover, its fields travel, the terrain line is registered")
_tl = _sl.terrain_line({"parcel.dem_slope_pct": 3.2, "parcel.dem_slope_p90_pct": 7.8, "parcel.elev_m": 312.4, "parcel.relief_m": 14.0})
check(_tl.startswith("mean slope 3.2% (workable), 90th pct 7.8% · 312 m elevation · 14 m relief") and "3DEP 30 m" in _tl and "not a survey" in _tl
      and "3DEP 10 m" in _sl.terrain_line({"parcel.dem_slope_pct": 3.2, "parcel.dem_res_m": 10})
      and _sl.terrain_line({}) is None, f"the terrain row reads the DEM window, names its resolution and says what it is ({_tl})")
import industrialscore as _is2
_flat = _is2.score_buildable({"parcel.dem_slope_pct": 1.4, "parcel.sfha_fraction": 0.0})
_steep = _is2.score_buildable({"parcel.dem_slope_pct": 11.0, "parcel.sfha_fraction": 0.0})
_proxy = _is2.score_buildable({"parcel.soil_slope_pct": 1.4, "parcel.sfha_fraction": 0.0})
check(_flat.value > _steep.value and any("3DEP" in d for d in _flat.drivers) and _flat.confidence > _proxy.confidence,
      "the buildable term reads the DEM slope ahead of the SSURGO proxy, at higher confidence")
_ten = _is2.score_buildable({"parcel.dem_slope_pct": 1.4, "parcel.sfha_fraction": 0.0, "parcel.dem_res_m": 10})
check(_is2.dem_res_m({}) == 30 and _is2.dem_res_m({"parcel.dem_res_m": 10}) == 10
      and any("3DEP 10 m" in d for d in _ten.drivers) and any("3DEP 30 m" in d for d in _flat.drivers)
      and "3DEP 10 m" in _is2.card({"parcel.dem_slope_pct": 1.4, "parcel.dem_res_m": 10})["terrain"]
      and "3DEP 30 m" in _is2.card({"parcel.dem_slope_pct": 1.4})["terrain"],
      "the buildable driver and the card's terrain row name the resolution the slope pass read, 30 m unless the county was re-read at 10")

print()
print("cadio streaming: a county one record at a time")
import tempfile as _tf
_cadio = _mod("cadio")
_sd = _tf.mkdtemp()
_cd = {f"A{i}": {"_owner": "X Y", "location.lon": -98.0 - i * 0.001, "location.lat": 30.0, "parcel.gross_acres": float(i), "old": 1} for i in range(300)}
_cd["odd"] = {"location.lon": None}
_cp = _os3.path.join(_sd, "T.json"); _cadio.write(_cp, _cd)
_lite, _cst = _cadio.read_lite(_cp, ("location.lon", "parcel.gross_acres"))
check(len(_lite) == 301 and _lite["A7"] == {"location.lon": -98.007, "parcel.gross_acres": 7.0} and _lite["odd"] == {"location.lon": None},
      "read_lite keeps only the fields asked for, every record")
_n = _cadio.stamp(_cp, {"A7": {"parcel.new": 42}}, _cst, drop=("old",))
_back = _cadio.load(_cp)
check(_n == 301 and _back["A7"]["parcel.new"] == 42 and "old" not in _back["A8"] and _back["A8"]["_owner"] == "X Y" and _back["odd"] == {"location.lon": None},
      "stamp lays the updates over the records, drops what it is told to and leaves everything else")
check(open(_cp).read().startswith('{"A0":{"_owner":"X Y","location.lon":-98.0') and ", " not in open(_cp).read()[:300], "the streamed file has json.dump's compact bytes")
_cadio.compress(_cp)
_l2, _st2 = _cadio.read_lite(_cp, ("parcel.new",))
check(_l2["A7"] == {"parcel.new": 42} and _l2["A8"] == {} and _cadio.stamp(_cp, {}, _st2) == 301 and _cadio.is_gzipped(_cp)
      and _cadio.load(_cp)["A7"]["parcel.new"] == 42,
      "a gzipped county streams the same way and stamps back out gzipped: a pass run by hand leaves the disk as it found it")
_os3.environ[_cadio.PLAIN_ENV] = "1"
try:
    _l2, _st2 = _cadio.read_lite(_cp, ("parcel.new",))
    check(_cadio.stamp(_cp, {"A8": {"parcel.new": 1}}, _st2) == 301 and not _cadio.is_gzipped(_cp) and _cadio.load(_cp)["A8"]["parcel.new"] == 1,
          "under the intake driver (CADIO_PLAIN) a pass writes plain and the driver compresses once at the end of the county's turn")
    _cadio.compress(_cp); _rd_gz, _st_gz = _cadio.read(_cp)
finally:
    del _os3.environ[_cadio.PLAIN_ENV]
_cadio.write(_cp, _rd_gz, _st_gz)
check(_cadio.is_gzipped(_cp) and _cadio.load(_cp)["A8"]["parcel.new"] == 1, "write() keeps a gzipped county gzipped too")
_l2, _st2 = _cadio.read_lite(_cp, ("parcel.new",))
try:
    _cadio.stamp(_cp, {}, (0, 0)); check(False, "a stale stamp is refused")
except _cadio.Clobbered:
    check(True, "a stale stamp is refused — nothing overwritten")
_tricky = {f"B{i}": {"s": "brace } in string , : {", "q": '}{,:"' + '"}', "u": "café — 字", "n": {"a": [1, {"b": None}]}} for i in range(400)}
_tricky["odd"] = 5; _tricky["empty"] = {}
_tp = _os3.path.join(_sd, "U.json"); _cadio.write(_tp, _tricky)
_ref = _json_mod.load(open(_tp)) if "_json_mod" in dir() else __import__("json").load(open(_tp))
_chunk0, _bad = _cadio._CHUNK, []
for _c in (7, 50, 333, 1 << 20):
    _cadio._CHUNK = _c
    if dict(_cadio.iter_records(_tp)) != _ref:
        _bad.append(_c)
_cadio._CHUNK = 11
_cadio.stamp(_tp, {"B5": {"new": 1}}, _cadio.stamp_of(_tp), drop=("s",))
_cadio._CHUNK = _chunk0
_b2 = __import__("json").load(open(_tp))
check(not _bad and _b2["B5"]["new"] == 1 and "s" not in _b2["B6"] and _b2["odd"] == 5 and _b2["empty"] == {} and _b2["B7"]["q"] == _ref["B7"]["q"],
      f"records that straddle a chunk boundary, with braces and quotes inside strings, parse and stamp whole (chunks failing: {_bad})")

print()
print("driver: disk and memory on the log")
_rs = _ic.resources()
check(_rs["disk_gb"] > 0 and (_rs["mem_gb"] is None or _rs["mem_gb"] > 0) and "GB free" in _ic.resources_line(),
      f"the driver can say how much disk and memory are left ({_ic.resources_line()})")
_ic.DISK_WARN_GB = 10 ** 6
check(_ic.resources()["warn"] and "LOW" in _ic.resources_line(), "and shouts when either is under the line")
_ic.DISK_WARN_GB = 3.0
# The host's free disk is not a fixture — on a full container the real number
# sat under the 3 GB margin and failed the rule's test for the disk's sake.
# Pin it at 6 GB so what is tested is the rule.
_svfs0 = _ic.os.statvfs
_ic.os.statvfs = lambda p: type("SV", (), {"f_bavail": 6 * 10 ** 9 // 4096, "f_frsize": 4096})()
try:
    check(_ic.disk_fits(1.0) and not _ic.disk_fits(10 ** 9),
          "a county is admitted only when twice its plain size plus a margin is free on the disk (free disk pinned at 6 GB)")
finally:
    _ic.os.statvfs = _svfs0

print()
print("driver: orphaned temp files are swept")
_td = _tf.mkdtemp()
_orph = _os3.path.join(_td, ".cadio-orphan.tmp"); open(_orph, "w").write("x" * 100)
_live = _os3.path.join(_td, ".cadio-live.tmp"); _lfh = open(_live, "w"); _lfh.write("y")
_sw = _ic.sweep_temps(_td); _lfh.close()
check(_sw[0] == 1 and not _os3.path.exists(_orph) and _os3.path.exists(_live), "a temp no process holds open is removed; one still being written is kept")

print()
print("memory gate: a giant runs alone")
_mg = _ic.MemGate(3000.0)
check(_mg.try_acquire(3200.0) and not _mg.try_acquire(50.0) and not _mg.try_acquire(700.0), "while a county past the whole budget holds the gate, nothing else starts — not even a small one")
_mg.release(3200.0)
check(_mg.try_acquire(700.0) and _mg.try_acquire(50.0) and _mg.try_acquire(2200.0) and not _mg.try_acquire(100.0),
      "under the budget, counties share it by their plain megabytes")
_mg.release(700.0); _mg.release(50.0); _mg.release(2200.0)
check(_mg.used == 0.0 and _mg.try_acquire(0.0), "releases balance to zero and an empty file still takes a token")

print()
print("product evidence: the statewide roll-up")
import product_evidence as _pe
_sens = [{"county": "a", "n": 300, "min_spearman": 0.95, "stable_pct": 97.0, "max_class_changed_pct": 2.0},
         {"county": "b", "n": 100, "min_spearman": 0.82, "stable_pct": 80.0, "max_class_changed_pct": 12.0}]
_clus = [{"county": "A", "n": 400, "I": 0.24, "p": 0.001, "I_alt": 0.2, "p_alt": 0.002, "deep_clusters": 53, "shallow_clusters": 4},
         {"county": "B", "n": 50, "I": 0.01, "p": 0.4, "I_alt": 0.0, "p_alt": 0.6, "deep_clusters": 0, "shallow_clusters": 0},
         {"county": "C", "n": 4, "note": "fewer than 10 targets — no inference"}]
_sm = _pe.summarise(_sens, _clus)
check(_sm["sensitivity"]["counties"] == 2 and _sm["sensitivity"]["worst_min_spearman"] == 0.82 and [x["county"] for x in _sm["sensitivity"]["fragile"]] == ["b"]
      and _sm["clusters"]["counties"] == 2 and _sm["clusters"]["too_few"] == 1 and _sm["clusters"]["share_clustered_both_W"] == 0.5
      and _sm["clusters"]["not_clustered"] == ["B"] and _sm["clusters"]["deep_clusters_total"] == 53,
      "the roll-up names the fragile rankings and the unclustered counties and counts the deep-discount clusters")
_pg = _pe.page(_sens, _clus, _sm)
check("| worst Spearman anywhere | 0.820 |" in _pg and "| b | 100 | 0.820 |" in _pg and "no spatial structure" in _pg and "| A | 300 | 0.950 | 97.0% | 0.240 | 0.001 | 53 |" in _pg,
      "and the page carries the tables per county")

print()
print("site memo: one parcel, every fact")
import site_memo as _sm
_mrec = {**_dc, "location.lat": 30.76, "location.lon": -98.58, "_owner": "JANE Q PUBLIC", "_legal": "ABS 123 SUR 4",
         "parcel.landcover_mix": "shrub/scrub 76%, grassland/herbaceous 23%", "parcel.landcover": "shrub/scrub",
         "parcel.dem_slope_pct": 1.2, "parcel.elev_m": 300.0, "parcel.relief_m": 4.0, "parcel.fuel_model": "GR2 — low-load, dry-climate grass",
         "parcel.fuel_group": "grass", "parcel.burnable_pct": 90, "parcel.high_fuel_pct": 3}
_mtxt = _sm.memo("Llano", "X-1", _mrec, {"asking": 8_820_000.0, "asking_source": "listing", "comps": [{"price_per_acre": 22500.0, "date": "2026-03-01", "acres": 400.0}]},
                 {"local_band_median_vpa": 9000.0, "local_comps": 12}, _sm.gates_for("Llano"))
check(all(h in _mtxt for h in ("## Verdict", "## The site", "## The card", "## The county's gates", "## What this memo does not know"))
      and "Development score" in _mtxt and "data-center developer: fit" in _mtxt and "CLOSED_SALES" in _mtxt and "ACQUISITION SCORE" in _mtxt
      and "- **wildfire**:" in _mtxt and "- **terrain**:" in _mtxt and "- **landcover**:" in _mtxt,
      "the memo carries the verdict, the buyers, the price tier and every stamped row")
check("JANE Q PUBLIC" not in _mtxt and "ABS 123" not in _mtxt, "owner names and legal descriptions never reach the memo")
check("cited rule nodes for Llano" in _mtxt and "Load-bearing ones:" in _mtxt, "the county's gates are cited on the memo")
_mnone = _sm.memo("Nowhere", "Y", {"parcel.gross_acres": 12.0, "location.lat": 30.0, "location.lon": -98.0}, None, None, [])
check("No development score" in _mnone or "not a fit" in _mnone, "a bare parcel gets an honest memo, not a made-up score")

print()
print("wildfire fuels: LANDFIRE FBFM40")
import fuels_bulk as _fb
_grid = _np.full((9, 9), 102, dtype="int16")            # GR2 grass
_grid[0:3, 0:3] = 145                                    # SH5 high-load shrub in a corner
_grid[8, 8] = 98                                         # water
_fc = _fb.composition(_grid, 4, 4, 4)
check(_fc["model"].startswith("GR2") and _fc["group"] == "grass" and _fc["burnable_pct"] == 99 and _fc["high_pct"] == 11,
      f"the window reads the dominant model, the burnable share and the high-load share ({_fc})")
check(_fb.composition(_grid, 1, 1, 1)["model"].startswith("SH5") and _fb.composition(_grid, 1, 1, 1)["high_pct"] == 100
      and _fb.composition(_np.full((3, 3), -9999, dtype="int16"), 1, 1, 1) is None and _fb.composition(_grid, 20, 20, 1) is None,
      "a shrub corner reads SH5 at 100% high-load; nodata and off-raster windows stamp nothing")
check(all(_fb.MODELS[c][2] != "non-burnable" for c in _fb.HIGH) and all(c in _fb.MODELS for c in _fb.HIGH), "every high-load code is a burnable model in the table")
check("fuels" in _ic.PASSES and _ic.ORDER.index("fuels") == _ic.ORDER.index("slope") + 1 and all(f in _sl.SITE_FIELDS for f in _fb.FIELDS)
      and "wildfire" in _sl.LINES, "the fuels pass is in the chain after slope, its fields travel, the wildfire line is registered")
_wl = _sl.wildfire_line({"parcel.fuel_model": "GS2 — moderate-load, dry-climate grass-shrub", "parcel.fuel_group": "grass-shrub", "parcel.burnable_pct": 88, "parcel.high_fuel_pct": 31})
check(_wl.startswith("GS2 — moderate-load, dry-climate grass-shrub · 88% of the window burnable · 31% high-load") and "reads this first" in _wl
      and "not a hazard rating" in _wl and _sl.wildfire_line({}) is None, f"the wildfire row says what would burn and that it is not a hazard rating ({_wl[:60]})")

print()
print("permits: Census BPS per county")
import growth_bulk as _gr
_ent = {"units": {"2022": 263, "2023": 232, "2024": 226}}
check(_gr.permits_per_1k(_ent, 50_000) == 4.5 and _gr.permits_per_1k({"units": {"2023": 100, "2024": None}}, 10_000) == 10.0
      and _gr.permits_per_1k(None, 50_000) is None and _gr.permits_per_1k(_ent, None) is None,
      "permits per 1,000 residents from the latest surveyed year; a county the survey does not cover is None, not zero")
check("parcel.county_permits_per_1k" in _sl.SITE_FIELDS and "4.5 homes permitted per 1,000 people" in _sl.growth_line({"parcel.county_permits_per_1k": 4.5}),
      "the permits field travels and the growth row says it")
_pm = _gr.load_permits()
check(_pm and _pm.get("48201", {}).get("units", {}).get("2024", 0) > 20000 and _pm.get("48201", {}).get("name") == "Harris County",
      f"the permits layer is built: Harris permitted {_pm.get('48201', {}).get('units', {}).get('2024')} units in 2024")

print()
print("momentum: permits and plats")
_mo0 = _is.score_momentum({"parcel.growth_score": 50.0, "parcel.in_city": "NONE"})
_mo1 = _is.score_momentum({"parcel.growth_score": 50.0, "parcel.in_city": "NONE", "parcel.county_permits_per_1k": 9.4, "parcel.lots_1mi": 320})
_mo2 = _is.score_momentum({"parcel.growth_score": 50.0, "parcel.in_city": "NONE", "parcel.county_permits_per_1k": 0.8})
check(_mo1.value > _mo0.value > _mo2.value and any("builders are active" in d for d in _mo1.drivers) and any("platted market" in d for d in _mo1.drivers)
      and any("little building" in p for p in _mo2.penalties),
      f"momentum reads the county's permits and the plats next door ({_mo2.value:.0f} < {_mo0.value:.0f} < {_mo1.value:.0f})")

print()
print("activity: lots within a mile")
import activity_bulk as _ab
import cadio as _cadioq
_lon0, _lat0 = -98.6, 30.7
_dlon = 1.0 / (111320.0 * __import__("math").cos(__import__("math").radians(_lat0)))
_lons = [_lon0, _lon0 + 500 * _dlon, _lon0 + 1200 * _dlon, _lon0 + 5000 * _dlon, _lon0 + 100 * _dlon]
_lats = [_lat0] * 5
_small = [True, True, True, True, False]           # the fifth is a 40-acre tract 100 m away
_all, _new = _ab.counts(_lons, _lats, _small, [True, False, True, True, False], _lat0)
check(_all.tolist() == [2, 2, 2, 0, 3] and _new.tolist() == [1, 2, 1, 0, 2],
      f"lots within a mile exclude the lot itself and the big tract; the 5 km lot stands alone ({_all.tolist()}, {_new.tolist()})")
check(not _ab.tenure_is_real([1.6] * 40, [True] * 40) and _ab.tenure_is_real([0.5, 2.0, 7.0, 12.0, 31.0, 1.6], [True] * 6),
      "a per-county tenure constant is not tenure; a spread of deed dates is")
check(all(f in _sl.SITE_FIELDS for f in _ab.FIELDS) and "activity" in __import__("intake_chain").PASSES,
      "the activity fields travel with the vet file and the pass is in the chain")
# A QUARANTINED SHELL IS NOT SOMEBODY ELSE'S NEIGHBOUR. county_repair marks
# geometry-only records filed under a county that does not contain them; they
# stay in the county file, so every pass still reads them, and the two passes
# that count a record as another parcel's NEIGHBOUR are the ones where that
# matters. Measured statewide: 3,074 of the 5,350 shells are under two acres —
# exactly what this pass calls a platted lot — and they inflated the lot count
# of 17,435 real parcels across 29 counties, worst in Bell, Atascosa and Duval.
# Not a threshold and not a distance: the shells cluster just across a county
# line, which is where the real border parcels are.
import tempfile as _tfq, json as _jq, os as _osq
_qd = _tfq.mkdtemp()
_qp = _osq.path.join(_qd, "Testcounty.json")
_qlon, _qlat = -98.6, 30.7
_qd_lon = 1.0 / (111320.0 * __import__("math").cos(__import__("math").radians(_qlat)))
_qrecs = {
    "real-a": {"location.lon": _qlon, "location.lat": _qlat, "parcel.gross_acres": 1.0,
               "ownership.tenure_years": 4.0},
    "real-b": {"location.lon": _qlon + 400 * _qd_lon, "location.lat": _qlat,
               "parcel.gross_acres": 1.0, "ownership.tenure_years": 11.0},
    "shell":  {"location.lon": _qlon + 100 * _qd_lon, "location.lat": _qlat,
               "parcel.gross_acres": 1.0, "ownership.tenure_years": 2.0,
               "_quarantine": "county_shell", "parcel.county_offset_m": 1800.0,
               "parcel.county_geom": "Elsewhere"},
}
with open(_qp, "w", encoding="utf-8") as _fh:
    _jq.dump(_qrecs, _fh)
_qstat = _ab.run(_qp)
with open(_qp, encoding="utf-8") as _fh:
    _qout = _jq.load(_fh)
check(_qout["real-a"]["parcel.lots_1mi"] == 1 and _qout["real-b"]["parcel.lots_1mi"] == 1,
      f"a real lot's within-a-mile count sees the other real lot and not the "
      f"shell 100 m away (a={_qout['real-a'].get('parcel.lots_1mi')}, "
      f"b={_qout['real-b'].get('parcel.lots_1mi')})")
check("parcel.lots_1mi" not in _qout["shell"],
      "...and nothing is stamped onto the shell either — it is not a parcel "
      "this pass has an answer for")
check(len(_qout) == 3 and _qout["shell"]["_quarantine"] == "county_shell",
      "...and the shell is still in the county file with its reason: excluded "
      "from the arithmetic, never deleted")
check(_qstat["parcels"] == 2,
      f"the pass reports the population it actually counted ({_qstat['parcels']}), "
      f"so a county full of shells cannot read as a county full of lots")
check(_cadioq.quarantined({"_quarantine": "county_shell"})
      and not _cadioq.quarantined({}) and not _cadioq.quarantined(None)
      and not _cadioq.quarantined({"_quarantine": ""}),
      "the predicate lives in cadio, once, so a pass cannot half-remember it")

check("312 lots under 2 ac within a mile" in _sl.growth_line({"parcel.lots_1mi": 312})
      and "sold" not in _sl.growth_line({"parcel.lots_1mi": 312})
      and "(40 sold in the last 3 yrs)" in _sl.growth_line({"parcel.lots_1mi": 312, "parcel.new_lots_1mi": 40}),
      "the growth row counts lots, and sales only where the roll carries real tenure")

# Fiber: Form 477 rows summarised per block, the pass's stamp for a parcel
# inside or near a served block, the popup row's caveats, the data-center
# persona measuring fiber instead of capping on it, and the chain pass.
print("fiber: block summary, stamp, row, persona, chain")
_bf = _mod("build_fiber")
_fs = _bf.summarise([
    {"blockcode": "480010001001001", "techcode": "50", "consumer": "1", "business": "0", "maxaddown": "1000", "maxadup": "1000",
     "providername": "AT&T", "dbaname": "AT&T Southwest", "hocofinal": "AT&T Inc."},
    {"blockcode": "480010001001001", "techcode": "50", "consumer": "0", "business": "1", "maxaddown": "0", "maxadup": "0",
     "providername": "AT&T", "dbaname": "AT&T Business", "hocofinal": "AT&T Inc."},
    {"blockcode": "480010001001001", "techcode": "50", "consumer": "1", "business": "0", "maxaddown": "300", "maxadup": "300",
     "providername": "Vexus", "dbaname": "Vexus", "hocofinal": "NTS, Inc."},
    {"blockcode": "480010001001002", "techcode": "10", "consumer": "1", "business": "0", "maxaddown": "25", "maxadup": "3",
     "providername": "DSL Co", "dbaname": "DSL Co", "hocofinal": "DSL Co"},
])
check(list(_fs) == ["480010001001001"] and _fs["480010001001001"]["N"] == 2 and _fs["480010001001001"]["DOWN"] == 1000
      and _fs["480010001001001"]["BUS"] is True and _fs["480010001001001"]["CONS"] is True
      and _fs["480010001001001"]["PROV"].startswith("AT&T Southwest; Vexus"),
      "a block is summarised per holding company: two providers, the fastest named first, business and consumer flags; DSL is not fiber")
_fb = _mod("fiber_bulk")
_st = _fb.fields_of(_fs["480010001001001"], 0.0)
check(_st["parcel.fiber_m"] == 0.0 and _st["parcel.fiber_provider"] == "AT&T Southwest" and _st["parcel.fiber_providers"] == 2
      and _st["parcel.fiber_down_mbps"] == 1000 and _st["parcel.fiber_business"] is True and _st["parcel.fiber_block"] == "480010001001001",
      "inside a served block the stamp is 0 m with the block's provider, count, speed and business flag")
_st2 = _fb.fields_of({"GEOID": "480010001001009", "N": 1, "PROV": "Frontier", "DOWN": 0, "UP": 0, "BUS": False}, 2340.4)
check(_st2["parcel.fiber_m"] == 2340.4 and "parcel.fiber_down_mbps" not in _st2 and _st2["parcel.fiber_business"] is False,
      "near a served block the stamp carries the distance; a zero advertised speed is not stamped as a speed")
check(_fb.fips_for("Travis") == "48453" and _fb.fips_for("DeWitt") == "48123" and _fb.fips_for("Nowhere") is None,
      "county names resolve to FIPS through the map's county layer")
_fl = _sl.fiber_line({"parcel.fiber_checked_m": 10000.0, "parcel.fiber_m": 0.0, "parcel.fiber_provider": "AT&T Southwest",
                      "parcel.fiber_providers": 2, "parcel.fiber_down_mbps": 1000, "parcel.fiber_up_mbps": 1000, "parcel.fiber_business": True})
check("AT&T Southwest and 1 more report fiber to the premises in this census block" in _fl and "1,000/1,000 Mbps" in _fl
      and "business service reported" in _fl and "June 2021" in _fl and "not a drop at this parcel" in _fl,
      "the fiber row names the providers, the speed, the filing date and says a block is not a drop")
_fn = _sl.fiber_line({"parcel.fiber_checked_m": 10000.0, "parcel.fiber_m": 2340.4, "parcel.fiber_provider": "Frontier", "parcel.fiber_providers": 1})
check("nearest fiber-served block is 2.3 km (Frontier)" in _fn and "construction quote" in _fn,
      "outside a served block the row gives the distance to the nearest one and calls an extension a quote")
check("no fiber-served census block within 10 km" in _sl.fiber_line({"parcel.fiber_checked_m": 10000.0})
      and _sl.fiber_line({}) is None and "fiber" in _sl.LINES and all(f in _sl.SITE_FIELDS for f in _fb.FIELDS),
      "a measured absence says so; unstamped is silent; the row and its fields are registered")
_pz = _ps
_base = {"parcel.gross_acres": 300, "parcel.grid_hv_m": 500, "parcel.substation_m": 2000, "parcel.water_ccn": "CITY", "parcel.highway_m": 800,
         "parcel.interchange_m": 3000, "parcel.dem_slope_pct": 1.0, "parcel.sfha_fraction": 0.0, "parcel.in_city": "NONE",
         "parcel.land_value": 600000, "parcel.city_50k_m": 20000, "parcel.ercot_queue_ia_mw": 1000, "parcel.bldg_count": 0}
_f0 = _pz.fit("data_center", _base)
_f1 = _pz.fit("data_center", dict(_base, **{"parcel.fiber_checked_m": 10000.0, "parcel.fiber_m": 0.0}))
_f2 = _pz.fit("data_center", dict(_base, **{"parcel.fiber_checked_m": 10000.0, "parcel.fiber_m": 4000.0}))
check(any("fiber" in u for u in _f0["unmeasured"]) and not _f1["unmeasured"] and _f1["fit"] > _f0["fit"]
      and _f1["fit"] > _f2["fit"] and _f1["measured_weight"] > _f0["measured_weight"]
      and abs(sum(w for *_, w in _pz.PERSONAS["data_center"]["criteria"]) - 1.0) < 1e-9,
      "fiber is a measured data-center criterion: unstamped stays unmeasured and capped, a provider in the block lifts the fit, a distant one lifts it less; weights still sum to one")
check(not _pz.PERSONAS["data_center"]["unmeasured"], "the flat unmeasured-fiber cap is gone now that fiber is stamped")
_ic2 = __import__("intake_chain")
check("fiber" in _ic2.PASSES and _ic2.ORDER.index("fiber") == _ic2.ORDER.index("designations") - 1,
      "the fiber pass is in the chain, a local layer right before the designations pass")

# Roll diff: two StratMap vintages compared by APN and, where a county
# renumbered its accounts, by place; owner names normalised and compared, never
# stamped; the growth row's clause; the chain pass.
print("roll diff: owner normalisation, key and place matching, neighbours, row, chain")
_rd = _mod("roll_diff")
check(_rd.norm_owner("SMITH, JOHN & MARY ET UX") == _rd.norm_owner("John Smith Trustee Mary") == frozenset({"SMITH", "JOHN", "MARY"}),
      "a roll's decorations (ET UX, TRUSTEE, punctuation, order) are stripped before names are compared")
check(not _rd.owner_changed("SMITH JOHN & MARY", "SMITH JOHN ET UX") and _rd.owner_changed("SMITH JOHN", "JONES ROBERT L")
      and not _rd.owner_changed("", "JONES ROBERT") and not _rd.owner_changed("ACME LAND LLC", "ACME LAND HOLDINGS LLC"),
      "the same people under a different decoration are not a change; a different name is; an empty side is unknown, not a change")
_old = {"A1": (frozenset({"SMITH", "JOHN"}), 10.0, -98.5000, 30.5000), "A2": (frozenset({"ACME", "LLC"}), 40.0, -98.5100, 30.5100),
        "A3": (frozenset({"GONE", "OWNER"}), 5.0, -98.5200, 30.5200), "A4": (frozenset({"OLD", "NUMBER"}), 12.0, -98.5300, 30.5300)}
_cur = {"A1": {"_owner": "JOHN SMITH ET UX", "parcel.gross_acres": 10.0, "location.lon": -98.5000, "location.lat": 30.5000},
        "A2": {"_owner": "NEW BUYER LP", "parcel.gross_acres": 30.0, "location.lon": -98.5100, "location.lat": 30.5100},
        "B9": {"_owner": "OLD NUMBER", "parcel.gross_acres": 12.0, "location.lon": -98.53001, "location.lat": 30.53001},
        "N1": {"_owner": "PLAT LOT 1", "parcel.gross_acres": 1.0, "location.lon": -98.5101, "location.lat": 30.5101},
        "N2": {"_owner": "PLAT LOT 2", "parcel.gross_acres": 1.0, "location.lon": -98.5102, "location.lat": 30.5102}}
_stamped, _sum = _rd.diff(_cur, _old, "2024-02")
check(_stamped["A1"]["parcel.roll_new"] is False and _stamped["A1"]["parcel.roll_owner_changed"] is False and "parcel.roll_acres_prev" not in _stamped["A1"],
      "an unchanged parcel: same key, same people, same acreage")
check(_stamped["A2"]["parcel.roll_owner_changed"] is True and _stamped["A2"]["parcel.roll_acres_prev"] == 40.0,
      "a parcel that changed hands and lost a quarter of its acreage carries both facts")
check(_stamped["B9"]["parcel.roll_new"] is False and _stamped["B9"]["parcel.roll_owner_changed"] is False and _sum["renumbered"] == 1,
      "a renumbered account is matched by place (same centroid, same acreage) and is not new")
check(_stamped["N1"]["parcel.roll_new"] is True and _stamped["N1"]["parcel.roll_new_1mi"] == 1 and _stamped["A2"]["parcel.roll_new_1mi"] == 2,
      "new accounts are counted within a mile of each parcel, the parcel itself excluded")
check(_stamped["A1"]["parcel.roll_turnover_1mi_pct"] is not None and _stamped["A1"]["parcel.roll_turnover_1mi_pct"] > 0
      and _sum["new"] == 2 and _sum["gone"] == 1 and _sum["owner_changed"] == 1 and _sum["parcels_prev"] == 4 and _sum["parcels"] == 5,
      "turnover within a mile is the share of neighbours in both rolls that changed hands; the county summary counts new, gone and changed")
check(all("_owner" not in r or True for r in _stamped.values()) and all(k in _sl.SITE_FIELDS for k in _rd.FIELDS),
      "the roll fields travel with the site document")
# The same exclusion the activity pass needs, for the same reason and at the
# same radius: a quarantined shell — a geometry-only record filed under a
# county that does not contain it — is not a neighbour whose arrival or sale
# says anything about the ground around a real parcel. N3 below sits between
# N1 and N2 and must not raise anyone's count.
_curq = {**_cur, "N3": {"parcel.gross_acres": 1.0, "location.lon": -98.51015,
                        "location.lat": 30.51015, "_quarantine": "county_shell",
                        "parcel.county_offset_m": 1800.0, "parcel.county_geom": "Elsewhere"}}
_stq, _sumq = _rd.diff({k: dict(v) for k, v in _curq.items()}, _old, "2024-02")
check(_stq["N1"]["parcel.roll_new_1mi"] == _stamped["N1"]["parcel.roll_new_1mi"]
      and _stq["A2"]["parcel.roll_new_1mi"] == _stamped["A2"]["parcel.roll_new_1mi"],
      f"a quarantined shell between two new accounts changes nobody's "
      f"within-a-mile count (N1 {_stq['N1']['parcel.roll_new_1mi']}, "
      f"A2 {_stq['A2']['parcel.roll_new_1mi']})")
check("parcel.roll_new_1mi" not in _stq["N3"] and _stq["N3"]["_quarantine"] == "county_shell",
      "...and the shell is neither counted nor given a count of its own, and it "
      "is still there with its reason")
_gl = _sl.growth_line({"parcel.growth_score": 61, "parcel.roll_prev": "2024-02", "parcel.roll_owner_changed": True,
                       "parcel.roll_acres_prev": 40.0, "parcel.roll_new_1mi": 37, "parcel.roll_turnover_1mi_pct": 4.2})
check("since the 2024-02 roll: changed hands on the roll, was 40.0 ac, 37 new accounts within a mile, 4.2% of neighbours changed hands" in _gl
      and "not sales" in _gl, "the growth row says what the roll did, as the roll's fact and not a sale")
check("new account on the roll" in _sl.roll_clause({"parcel.roll_prev": "2024-02", "parcel.roll_new": True})
      and "no change here or within a mile" in _sl.roll_clause({"parcel.roll_prev": "2024-02", "parcel.roll_new": False, "parcel.roll_new_1mi": 0})
      and _sl.roll_clause({}) is None,
      "a new account, a quiet neighbourhood and an unstamped parcel each read right")
_ic3 = __import__("intake_chain")
check("roll" in _ic3.PASSES and _ic3.ORDER[-3:] == ["roll", "taxroll", "delinquency"],
      "the roll pass is in the chain third from last — it downloads a county per run; the tax roll and then the collector's delinquent file read after it")
# Panola's 2024 file pairs a different owner with almost every co-located
# parcel: its attributes do not sit on its geometries. A county matched
# mostly by place whose owners disagree more often than not is incomparable
# and nothing is stamped.
_oldx = {f"O{i}": (frozenset({"OWNER", f"N{i}"}), 10.0, -98.5 + i * 0.01, 30.5) for i in range(10)}
_curx = {f"C{i}": {"_owner": f"SOMEONE ELSE {i}", "parcel.gross_acres": 10.0, "location.lon": -98.5 + i * 0.01, "location.lat": 30.5} for i in range(10)}
_sx, _sumx = _rd.diff(_curx, _oldx, "2024-02")
check(_sumx["status"] == "incomparable" and _sumx["renumbered"] == 10 and "do not sit on its geometries" in _sumx["why"]
      and _sumx["owner_changed"] == 0,
      "a renumbered county whose place matches disagree on the owner is incomparable, not 100% turnover")
_cury = {f"C{i}": {"_owner": f"OWNER N{i}" if i < 8 else "NEW BUYER", "parcel.gross_acres": 10.0, "location.lon": -98.5 + i * 0.01, "location.lat": 30.5} for i in range(10)}
_sy, _sumy = _rd.diff(_cury, _oldx, "2024-02")
check(_sumy["status"] == "ok" and _sumy["owner_changed"] == 2 and _sumy["place_agree_pct"] == 80.0,
      "the same county with most owners agreeing is comparable, and the agreement share is recorded")
# Travis's 2024 file carries a planar acreage 14.4x the ground figure the
# enriched file was corrected to: the place match scales by the county's
# median ratio, and the previous acreage is stamped in today's unit.
_old14 = {k: (v[0], v[1] * 14.4, v[2], v[3]) for k, v in _old.items()}
_cur14 = {k: dict(v) for k, v in _cur.items()}
_cur14["Z1"] = _cur14.pop("A1")
_s14, _sum14 = _rd.diff(_cur14, _old14, "2024-02")
check(_sum14["renumbered"] == 2 and _s14["Z1"]["parcel.roll_new"] is False and _s14["Z1"]["parcel.roll_owner_changed"] is False
      and _s14["A2"]["parcel.roll_owner_changed"] is True and abs(_s14["A2"]["parcel.roll_acres_prev"] - 40.0) < 0.5
      and "parcel.roll_acres_prev" not in _s14["Z1"],
      "a vintage in another acreage unit still matches by place at the county's ratio, and the previous acreage is said in today's unit")

# Roll signals in the scoring: new accounts within a mile and neighbourhood
# turnover lift momentum, a recent owner is flagged on the lead and in the
# digest, and the residential persona reads turnover as a criterion.
print("roll signals: momentum, recent buyer, residential persona")
_m0 = _is.score_momentum({"parcel.growth_score": 50, "parcel.in_city": "NONE"})
_m1 = _is.score_momentum({"parcel.growth_score": 50, "parcel.in_city": "NONE", "parcel.roll_prev": "2024-02", "parcel.roll_new_1mi": 140,
                          "parcel.roll_turnover_1mi_pct": 12.5})
_m2 = _is.score_momentum({"parcel.growth_score": 50, "parcel.in_city": "NONE", "parcel.roll_prev": "2024-02", "parcel.roll_new_1mi": 30})
check(_m1.value > _m2.value > _m0.value and any("plats are being filed" in d for d in _m1.drivers)
      and any("trading market" in d for d in _m1.drivers) and not any("roll" in d for d in _m0.drivers),
      "momentum rises with accounts new within a mile and with neighbours trading, and says the roll's fact")
_prb = {"parcel.growth_score": 70, "parcel.school_score": 90, "parcel.water_ccn": "CITY", "parcel.sewer_ccn": "CITY",
        "parcel.nearest_road_m": 30, "parcel.dem_slope_pct": 2, "parcel.etj_of": "X", "parcel.town_5k_m": 5000,
        "parcel.sfha_fraction": 0.0, "parcel.land_value": 400000, "parcel.gross_acres": 100, "parcel.lots_1mi": 250, "parcel.bldg_count": 0}
_pr = _ps.fit("residential", _prb)
_pr2 = _ps.fit("residential", dict(_prb, **{"parcel.roll_turnover_1mi_pct": 9.0}))
check(any("turnover" in u for u in _pr["unmeasured"]) and not _pr2["unmeasured"] and _pr2["fit"] >= _pr["fit"]
      and _pr2["measured_weight"] > _pr["measured_weight"]
      and abs(sum(w for *_, w in _ps.PERSONAS["residential"]["criteria"]) - 1.0) < 1e-9,
      "turnover is a measured residential criterion: unstamped is unmeasured, a trading neighbourhood lifts the fit; weights still sum to one")
_here = os.path.dirname(os.path.abspath(__file__))
check('props["recent_buyer"] = True' in open(os.path.join(_here, "export_leads.py"), encoding="utf-8").read()
      and '"recent_buyer"' in open(os.path.join(_here, "digest_leads.py"), encoding="utf-8").read(),
      "the lead export flags a recent owner with a note that calls it the roll's fact, and the digest has the column")

# Energy: the county's ERCOT queue and the nearest EIA-860 plant, the power
# row's clauses, the personas' grid-coming criterion, the chain pass.
print("energy: queue summary, plant stamp, power row, personas, chain")
# A ratio is only a growth rate if the denominator is a traffic count. Wilbarger
# read "+164000% over 10 yr" beside 14,769 vehicles a day, off a base of nine;
# Jefferson "+130440% over 19 yr" off a base of ten. Both bounds are measured
# over the 7.8M parcels carrying a ten-year figure: p99 is 480%, and above
# 1,000% the implied base has a median of 99 with 88% under 500 — a station
# record that changed identity. The 300-1,000% band below it sits on a median
# base of 1,380 and is left alone.
_tb = _mod("traffic_bulk")
check(_tb.growth_pct(14769, 9) is None and _tb.growth_pct(13054, 10) is None,
      "a base of nine vehicles a day is not a denominator")
check(_tb.growth_pct(14769, 100) is None and _tb.growth_pct(14769, 1336) is None,
      "...and neither is one that implies the road grew more than tenfold")
check(_tb.growth_pct(8000, 1380) == 479.7, "a real corridor at the 99th percentile still reports")
check(_tb.growth_pct(12000, 14000) == -14.3, "a decline reports; the bound is on the size of the change, not its sign")
check(_tb.growth_pct(14769, 0) is None and _tb.growth_pct(None, 100) is None and _tb.growth_pct(100, "x") is None,
      "a missing or unusable count says nothing")

_bq = _mod("build_power_queue")
check(_bq.fuel_group("OTH", "BA") == "battery" and _bq.fuel_group("SOL", "PV") == "solar" and _bq.fuel_group("GAS", "CC") == "gas"
      and _bq.fuel_group("WIN", "WT") == "wind" and _bq.fuel_group("OTH", "OT") == "other",
      "ERCOT's technology code decides the fuel group — a battery is filed as OTH/BA")
check(_bq.phase_of("SS Completed, FIS Started, IA Not Signed") == "full study" and _bq.phase_of("SS Completed, FIS Complete, IA Signed") == "agreement"
      and _bq.phase_of("SS Started") == "screening", "the study-phase text reads screening / full study / agreement, and 'IA Not Signed' is not an agreement")
_qs = _bq.summarise([{"INR": "25INR0001", "Project Name": "Big Sun", "County": "Pecos", "Fuel": "SOL", "Technology": "PV", "Capacity (MW)": 400,
                      "GIM Study Phase": "SS Completed, FIS Started, IA Not Signed", "IA Signed": None, "Projected COD": __import__("datetime").datetime(2028, 6, 30)},
                     {"INR": "24INR0002", "Project Name": "Pecos Peaker", "County": "Pecos", "Fuel": "GAS", "Technology": "GT", "Capacity (MW)": 900,
                      "GIM Study Phase": "SS Completed, FIS Complete, IA Signed", "IA Signed": __import__("datetime").datetime(2025, 12, 1), "Projected COD": "2027"}], [])[0]
check(_qs["Pecos"]["queue_mw"] == 1300 and _qs["Pecos"]["ia_mw"] == 900 and _qs["Pecos"]["queue_n"] == 2 and _qs["Pecos"]["fuel_mw"]["gas"] == 900
      and _qs["Pecos"]["top"]["name"] == "Pecos Peaker" and _qs["Pecos"]["top"]["phase"] == "agreement" and _qs["Pecos"]["cod_first"] == "2027",
      "a county's queue sums megawatts, counts projects, splits by fuel and agreement, and names the largest")
# 80 of the report's 1,810 rows carry no positive capacity: a wind REPOWER files
# the NET CHANGE in nameplate (Young County's "Trinity Hills Wind repower", -27 MW,
# with a signed agreement), and 65 more are zero-capacity filings. Summed, the
# first kind subtracts — every one of Young's 15,017 parcels read "2,177 MW in
# 8 projects, -27 MW with a signed agreement".
_dt = __import__("datetime")
_qneg, _qdrop = _bq.summarise([{"INR": "25INR0003", "Project Name": "Hill Wind", "County": "Young", "Fuel": "WIN", "Technology": "WT", "Capacity (MW)": 2204,
                                "GIM Study Phase": "SS Completed, FIS Started, IA Not Signed", "IA Signed": None, "Projected COD": "2029"},
                               {"INR": "25INR0004", "Project Name": "Trinity Hills Wind repower", "County": "Young", "Fuel": "WIN", "Technology": "WT",
                                "Capacity (MW)": -27, "GIM Study Phase": "SS Completed, FIS Complete, IA Signed",
                                "IA Signed": _dt.datetime(2026, 1, 1), "Projected COD": "2027"},
                               {"INR": "25INR0005", "Project Name": "Mercury Storage SLF", "County": "Young", "Fuel": "OTH", "Technology": "BA",
                                "Capacity (MW)": 0, "GIM Study Phase": "SS Started", "IA Signed": None, "Projected COD": None}], [])
check(_qneg["Young"]["ia_mw"] == 0 and _qneg["Young"]["queue_mw"] == 2204 and _qneg["Young"]["queue_n"] == 1,
      "a repower's net change and a zero-capacity filing are not queued generation, so neither is counted as any: "
      + str({k: _qneg["Young"][k] for k in ("queue_mw", "queue_n", "ia_mw")}))
check(all(v >= 0 for v in _qneg["Young"]["fuel_mw"].values()) and all(v >= 0 for v in _qneg["Young"]["phase_mw"].values()),
      "...and no split of the county's megawatts can come out below zero")
check(_qdrop == {"Young": 2}, "how many rows were left out is reported, not quietly dropped: " + str(_qdrop))
check("wind" not in _qneg["Young"]["fuel_mw"] or _qneg["Young"]["fuel_mw"]["wind"] == 2204,
      "the real wind project still stands at its own capacity")

_eb = _mod("energy_bulk")
_qf = _eb.queue_fields(_qs["Pecos"], "2026-08")
check(_qf["parcel.ercot_queue_mw"] == 1300 and _qf["parcel.ercot_queue_ia_mw"] == 900 and "Pecos Peaker — gas, 900 MW, agreement signed, COD 2027" == _qf["parcel.ercot_queue_top"]
      and _eb.queue_fields(None, "2026-08")["parcel.ercot_queue_mw"] == 0,
      "the county stamp carries the megawatts, the agreement share and the largest project; a county with nothing queued reads zero, not absent")
_pf = _eb.plant_fields((3200.0, {"NAME": "W A Parish", "TECH": "coal", "MW": 4008.4, "SINCE": 1958, "RETIRE": None}),
                       (12000.0, {"NAME": "Sunny BESS", "PROPOSED_MW": 200.0}))
check(_pf["parcel.plant_m"] == 3200.0 and _pf["parcel.plant_name"] == "W A Parish" and _pf["parcel.plant_tech"] == "coal" and "parcel.plant_retire" not in _pf
      and _pf["parcel.plant_proposed"] == "Sunny BESS" and _pf["parcel.plant_proposed_mw"] == 200.0 and _pf["parcel.plant_checked_m"] == _eb.FAR_M,
      "the plant stamp carries the nearest operating plant and the nearest proposed one; no stated retirement is no field")
_pl = _sl.power_line({"parcel.electric_utility": "Oncor", "parcel.plant_checked_m": 25000.0, "parcel.plant_m": 3200.0, "parcel.plant_name": "W A Parish",
                      "parcel.plant_tech": "coal", "parcel.plant_mw": 4008.4, "parcel.ercot_queue_mw": 8503, "parcel.ercot_queue_ia_mw": 5180,
                      "parcel.ercot_queue_n": 41, "parcel.ercot_queue_top": "EmberGreen — gas, 1,036 MW, agreement signed, COD 2028-01", "parcel.ercot_queue_asof": "2026-08"})
check("W A Parish (coal, 4,008 MW) 2.0 mi" in _pl and "a connection exists there, not room on it" in _pl
      and "ERCOT queue in the county: 8,503 MW in 41 projects, 5,180 MW with a signed agreement — largest EmberGreen" in _pl and "a queue is a request, not a build" in _pl,
      "the power row names the plant with its fuel and size and the county's queue with its agreement share, and says what neither means")
check("no operating power plant within 25 km" in _sl.power_line({"parcel.plant_checked_m": 25000.0}) and "nothing queued with ERCOT" in _sl.power_line({"parcel.ercot_queue_mw": 0, "parcel.ercot_queue_asof": "2026-08"}),
      "a measured absence of plants and an empty county queue are both said")
check(all(abs(sum(w for *_, w in p["criteria"]) - 1.0) < 1e-9 for p in _ps.PERSONAS.values())
      and any(f == "parcel.ercot_queue_ia_mw" for _, f, *_ in _ps.PERSONAS["data_center"]["criteria"])
      and any(f == "parcel.ercot_queue_ia_mw" for _, f, *_ in _ps.PERSONAS["industrial"]["criteria"]),
      "the data-center and industrial personas read the county's agreement megawatts as the grid coming; weights still sum to one")
_ic4 = __import__("intake_chain")
check("energy" in _ic4.PASSES and _ic4.ORDER.index("energy") == _ic4.ORDER.index("grid") + 1 and all(f in _sl.SITE_FIELDS for f in _eb.FIELDS),
      "the energy pass is in the chain after grid, and its fields travel with the site document")

# Drive time: the OSM graph builder's speeds and edges, the routing pass's
# minutes from a super-source, the rows' minute clauses, the chain pass.
print("drive time: graph, routing, rows, chain")
_bo = _mod("build_roads_osm")
check(abs(_bo.speed_mps({"highway": "residential"}) - 30 * 0.44704) < 1e-6 and abs(_bo.speed_mps({"highway": "motorway", "maxspeed": "75 mph"}) - 75 * 0.44704) < 1e-6
      and abs(_bo.speed_mps({"highway": "primary", "maxspeed": "80"}) - 80 / 1.609 * 0.44704) < 1e-3 and abs(_bo.speed_mps({"highway": "primary", "maxspeed": "999"}) - 55 * 0.44704) < 1e-6,
      "a tagged maxspeed in mph or km/h is used, an absurd one falls back to the class default")
_gw = _bo.build_graph([{"id": 1, "tags": {"highway": "residential"}, "nodes": [10, 11, 12],
                        "geometry": [{"lon": -98.0, "lat": 30.0}, {"lon": -98.001, "lat": 30.0}, {"lon": -98.002, "lat": 30.0}]},
                       {"id": 2, "tags": {"highway": "primary", "oneway": "yes"}, "nodes": [12, 13], "geometry": [{"lon": -98.002, "lat": 30.0}, {"lon": -98.003, "lat": 30.0}]},
                       {"id": 3, "tags": {"highway": "service"}, "nodes": [13, 14], "geometry": [{"lon": -98.003, "lat": 30.0}, {"lon": -98.004, "lat": 30.0}]},
                       {"id": 4, "tags": {"highway": "residential", "access": "private"}, "nodes": [14, 15], "geometry": [{"lon": -98.004, "lat": 30.0}, {"lon": -98.005, "lat": 30.0}]}])
check(len(_gw["nodes"]) == 4 and len(_gw["edges"]) == 3 and sum(1 for e in _gw["edges"] if e[4]) == 1 and all(90 < e[2] < 100 for e in _gw["edges"]),
      "ways become edges between consecutive nodes with metres and seconds; a one-way stays directed; service and private ways are left out")
_db = _mod("drivetime_bulk")
import gzip as _gz, tempfile as _tf
_tmp = _tf.mkdtemp(); _db.ROADS = _tmp
_line = {"nodes": {str(100 + i): [-98.0 - i * 0.01, 30.0] for i in range(11)},
         "edges": [[100 + i, 101 + i, 964.0, 60.0, 0] for i in range(10)]}      # ten links of a minute each, two-way
with _gz.open(os.path.join(_tmp, "48999.json.gz"), "wt", encoding="utf-8") as _fh:
    json.dump(_line, _fh)
_lon, _lat, _csr, _n = _db.load_graph("48999")
_sn = _db.Snapper(_lon, _lat, 30.0)
_d = _db.minutes_from(_csr, _n, _sn, [(-98.10, 30.0)])                  # a target at the far end
_node, _sd = _sn.snap([-98.0, -98.05], [30.0, 30.0], 3000.0)
check(_n == 11 and _csr.nnz == 20 and abs(_d[_node[0]] / 60 - 10) < 0.01 and abs(_d[_node[1]] / 60 - 5) < 0.01 and _sd[0] < 1,
      "a chain of one-minute links routes ten minutes from one end and five from the middle, from a super-source at the target")
_dn = _db.minutes_from(_csr, _n, _sn, [(-99.5, 30.0)])
check(_dn is None or not __import__("numpy").isfinite(_dn).any(), "a target too far from any road is no target")
check("freeway exit 2.1 mi, 9 min by road" in _sl.highway_line({"parcel.highway_m": 500.0, "parcel.highway_name": "US 84", "parcel.interstate_m": 3000.0,
                                                                 "parcel.interchange_m": 3400.0, "parcel.drive_exit_min": 9.4})
      and "hospital X 12 mi, 21 min by road" in _sl.services_line({"parcel.hospital_m": 19312.0, "parcel.hospital": "X", "parcel.drive_hospital_min": 21.0, "parcel.drive_checked": "osm 2026-09-05"})
      and "planning drive times" in _sl.services_line({"parcel.hospital_m": 19312.0, "parcel.hospital": "X", "parcel.drive_hospital_min": 21.0, "parcel.drive_checked": "osm 2026-09-05"})
      and "not drive time" in _sl.services_line({"parcel.hospital_m": 19312.0, "parcel.hospital": "X"})
      and "town T 20 mi, 26 min by road" in _sl.market_clause({"parcel.town_5k": "T", "parcel.town_5k_m": 32187.0, "parcel.drive_town_min": 26.0}),
      "the exit, hospital and town read their minutes by road beside the straight-line miles, and the caveat changes with them")
_ic5 = __import__("intake_chain")
check("drivetime" in _ic5.PASSES and _ic5.ORDER.index("drivetime") == _ic5.ORDER.index("services") + 1 and all(f in _sl.SITE_FIELDS for f in _db.FIELDS),
      "the drive-time pass is in the chain after services, and its fields travel with the site document")

print()
# The Site Readiness Engine: five readiness components against a target,
# the verdict and its reasons, the fact / estimate / confirm tiers, and the
# success probability that says it is not calibrated until it is.
print("readiness: components, target scaling, verdict, tiers, calibration placeholder")
import readiness as _rd
_r = _rd.readiness(_rd.DEMO, "data_center")
check(_r["verdict"] == "LIKELY GO" and _r["readiness"] is not None and 60 <= _r["readiness"] <= 90
      and all(_r["components"][k]["score"] is not None for k in ("power", "water", "development", "transportation", "commercial", "land")),
      "the demo record reads LIKELY GO with every component measured")
_big = _rd.readiness(_rd.DEMO, dict(_rd.TARGETS["data_center"], use="data_center", load_mw=150.0))
_small = _rd.readiness(dict(_rd.DEMO, **{"parcel.grid_hv_kv": 138.0}), dict(_rd.TARGETS["data_center"], use="data_center", load_mw=150.0))
_small_ok = _rd.readiness(dict(_rd.DEMO, **{"parcel.grid_hv_kv": 138.0}), dict(_rd.TARGETS["data_center"], use="data_center", load_mw=30.0))
check(_small["components"]["power"]["score"] < _big["components"]["power"]["score"]
      and _small_ok["components"]["power"]["score"] > _small["components"]["power"]["score"]
      and any("complexity high" in e for e in _small["detail"]["power"]["estimates"]),
      "a 150 MW load on a 138 kV line scores lower than on 345 kV, and lower than a 30 MW load on the same line, and the estimate says why")
_fw = _rd.readiness(dict(_rd.DEMO, **{"parcel.floodway_fraction": 0.4, "parcel.sfha_fraction": 0.6}), "data_center")
check(_fw["verdict"] == "LIKELY NO-GO" and any("floodway" in r for r in _fw["reasons"]), "a parcel that is mostly floodway is LIKELY NO-GO, and the floodway is the reason")
_un = _rd.readiness({"parcel.gross_acres": 300.0}, "data_center")
check(_un["components"]["power"]["score"] is None and _un["components"]["water"]["score"] is None and _un["verdict"] == "INVESTIGATE"
      and _un["coverage"] < 0.3, "unmeasured components stay None, the verdict is INVESTIGATE and the coverage says how little was read")
check(all(any(src in f for src in ("(HIFLD", "(TWDB", "(PUC", "(FEMA", "(NWI", "(3DEP", "(Geologic", "(RRC", "(TCEQ", "(TxDOT", "(FRA", "(EIA", "(ERCOT", "(roll", "(StratMap", "(Census", "(NHD", "(NHS", "(OSM", "(SSURGO", "(HIFLD lines", "(HIFLD territories", "PAD-US", "NFHL", "roll", "OSM", "LGC", "airport", "on the roll", "Regional", "USFWS", "EPA", "LANDFIRE", "Opportunity", "Draughon", "TPIT", "Rules", "rules"))
          for f in _r["facts"]) and _r["confirm"] and _r["estimates"],
      "every fact names its source; the estimate and confirm lists are populated")
_sp = _rd.success_probability(_r["detail"], "data_center", model_path="/nonexistent/.outcomes_model.json")
check(_sp["value"] is None and "not yet calibrated" in _sp["note"], "with no outcome model the success probability is None and says so")
import tempfile as _tf2
_mp = os.path.join(_tf2.mkdtemp(), "m.json")
json.dump({"n": 250, "min_n": 200, "fitted": "2026-09-06", "uses": {"data_center": {"intercept": -1.0, "coef": {"power": 2.0, "water": 1.0}}}}, open(_mp, "w"))
_sp2 = _rd.success_probability(_r["detail"], "data_center", model_path=_mp)
check(_sp2["value"] is not None and 0.5 < _sp2["value"] < 1.0 and "250 recorded outcomes" in _sp2["note"], "a fitted outcome model gives a probability and names its sample")
check(all(abs(sum(w.values()) - 1.0) < 1e-9 for w in _rd.WEIGHTS.values()), "readiness weights sum to one for every use")
_land = _rd.readiness(dict(_rd.DEMO, **{"parcel.gross_acres": 60.0}), "data_center")
check(_land["verdict"] == "LIKELY NO-GO" and any("assemblage" in r for r in _land["reasons"]), "sixty acres against a 200-acre floor is a no-go for an assemblage reason")

import criteria as _cr

# ---- resuming an interrupted pass, without skipping the work ----------------
# Three statewide passes died part-way in one session: a pkill took a process
# group, a memory cgroup killed a sweep beside one, and the container was
# reclaimed while the session idled between turns. Files survive all three and
# processes survive none, so --resume asks the DATA which counties are done.
#
# The first version keyed environment_bulk on parcel.env_checked_m alone. Every
# county has carried that since an older run, so it reported "253 of 253
# already stamped, 0 to do" and did none of the enforcement work the run
# existed for — the marker-outliving-its-layer bug, reproduced inside the flag
# written to make interruptions cheap. A pass keys on EVERY marker it writes.
import sys as _sys_ca                                               # noqa: E402
_sys_ca.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "bulk"))
import cadio as _cio                                                # noqa: E402
import tempfile as _tf_ca, json as _json_ca                         # noqa: E402
with _tf_ca.TemporaryDirectory() as _d_ca:
    _pth = os.path.join(_d_ca, "Test.json")
    with open(_pth, "w", encoding="utf-8") as _fh_ca:
        _json_ca.dump({"A1": {"parcel.env_checked_m": 5000.0},
                       "A2": {"parcel.env_checked_m": 5000.0}}, _fh_ca)
    check(_cio.carries(_pth, "parcel.env_checked_m") is True,
          "carries() sees a marker the county already has")
    check(_cio.carries(_pth, "parcel.enforce_checked_m") is False,
          "...and does not see one it does not")
    check(_cio.carries_all(_pth, ("parcel.env_checked_m", "parcel.enforce_checked_m")) is False,
          "carries_all needs EVERY marker — the old one alone must not mark a "
          "county done, or a pass that grew a layer skips the layer it grew")
    check(_cio.carries_all(_pth, ("parcel.env_checked_m",)) is True,
          "...and is satisfied when every marker asked for is there")

# ---- the rows stay readable to the audit that reads them --------------------
# Every siteline is wrapped so its output has runs of whitespace collapsed. The
# first wrapper was an anonymous lambda, and spotcheck --markers reads each
# row's SOURCE to learn which fields it reports — so every row's source became
# one comprehension line with no parcel.* names in it, the audit found ZERO
# marker families, and it printed "every marker is backed by the layer its row
# reports". A clean bill of health over nothing at all, which is worse than a
# red one. __wrapped__ is load-bearing, not decoration.
import inspect as _insp                                             # noqa: E402
import sitelines as _slw                                            # noqa: E402
_opaque = [k for k, fn in _slw.LINES.items()
           if "parcel." not in _insp.getsource(_insp.unwrap(fn))]
check(not _opaque,
      f"every siteline's source is readable through its tidy wrapper — the "
      f"marker audit reads it to pair a marker with its layer ({_opaque[:6]})")
check(_slw.LINES["power"].__name__ == "power_line",
      f"...and each row keeps its own name ({_slw.LINES['power'].__name__})")
# The tidying itself still happens.
check(_slw._tidy("a   b\n\nc") == "a b c",
      "the wrapper still collapses runs of whitespace, which is why it exists")

# THIRTEEN MARKERS ARE WRITTEN; ten are gated on by a site row. The other three
# are read by the ENERGY engine, whose card says "no well within 400 m — no
# offset control": the same measured absence, in a sentence a buyer reads, and
# outside the audit while it looked only at sitelines.
import spotcheck as _spk                                            # noqa: E402
_fams = _spk.marker_families()
check(len(_fams) >= 12,
      f"the marker audit reads its pairings from the site rows AND the engines "
      f"({len(_fams)} families)")
check(any(w.startswith("energyscore.") for w, _ in _fams.values()),
      f"...including the engine-read markers, which no row gates on "
      f"({sorted({w.split('.')[0] for w, _ in _fams.values()})})")

# ---- the redaction audit's own detector, against PLANTED leaks ---------------
# A privacy check is only worth its output if it catches a leak and does not cry
# wolf, and this one did both wrongly on the statewide run of 2026-09-10. Four
# findings, all false, from two separate defects:
#
#   SUBSTRING WHERE A WORD WAS MEANT. Tokens come out of a word regex and were
#   tested with plain `in`, so DESIGN matched inside "designation" (Lubbock) and
#   INCORPORATED inside "unincorporated" (Parker). The module's own docstring
#   warns about this exact shape twice, for "0 acres" inside "5.0 acres".
#
#   THE CONTROL CANCELS ONLY WHAT IT RENDERS. A conditional clause that fires
#   for one parcel and not for the control memo is indistinguishable from a
#   leak: SHALLOW from "shallow rock or hardpan" (Upton) and ACTION from
#   "formal action" (Hopkins) are template vocabulary the renderer emits with
#   no owner input at all.
#
# And the fix for the second nearly opened a hole: a run of adjacent owner WORDS
# outranks the template excuse, but _WORD keeps only words of six letters or
# more, so in "SHALLOW WATER RANCH LLC" it keeps SHALLOW alone and the run could
# never form. A planted leak caught that before it shipped; _phrases now walks
# the raw sequence. These cases are the audit's own regression suite.
_TPL = _spk._template_words()
check(len(_TPL) > 500, f"the template vocabulary is read from real string literals ({len(_TPL)} words)")

def _leaks(owner, memo, county="Wise"):
    _t = [w.upper() for w in _spk._WORD.findall(owner)]
    _x = memo.upper()
    _w = lambda t, h: bool(_re.search(r"\b" + _re.escape(t) + r"\b", h))
    _hit = [T for T in _t if _w(T, _x) and T != county.upper()]
    _run = any(_re.search(r"\b" + r"\s+".join(_re.escape(w) for w in ph) + r"\b", _x)
               for ph in _spk._phrases(owner))
    return [T for T in _hit if _run or T not in _TPL]

for _who, _own, _memo, _want in (
    ("a whole owner name verbatim", "HOLLINGSWORTH FAMILY TRUST",
     "The tract is held by HOLLINGSWORTH FAMILY TRUST and sits north of town.", True),
    ("one distinctive surname alone", "ZBRANEK ENTERPRISES LLC",
     "Contact ZBRANEK about the eastern boundary.", True),
    ("an owner built only from template words", "SHALLOW WATER RANCH LLC",
     "The site has SHALLOW WATER RANCH conditions to the south.", True),
    ("a legal description verbatim", "ABSTRACT 412 HOLLINGSWORTH SURVEY TRACT 3",
     "Lying in the HOLLINGSWORTH SURVEY, abstract 412.", True),
    ("Upton: a template word, not adjacent", "SHALLOW CREEK HOLDINGS",
     "restrictive layer at 41 cm - shallow rock or hardpan", False),
    ("Lubbock: DESIGN inside designation", "DESIGN GROUP LP",
     "Opportunity Zone - 2018 designation of the census tract", False),
    ("Parker: INCORPORATED inside unincorporated", "INCORPORATED VENTURES",
     "unincorporated, outside any city's ETJ - county platting only", False),
):
    _got = bool(_leaks(_own, _memo))
    check(_got == _want,
          f"redaction detector, {_who}: expected {'a finding' if _want else 'silence'}, "
          f"got {_leaks(_own, _memo) or 'silence'}")

# ---- the range a buyer actually types ---------------------------------------
# "between 40 and 80 acres" is the most natural way to ask for a range and the
# parser did not read it as one: the range pattern needed "-" or "to", so the
# single-bound fallback took the SECOND number as a floor. A buyer asking for
# 40 to 80 acres was shown 80 acres and up — everything they excluded and none
# of what they asked for — and the understood line reported it back as
# "80+ acres", so the screen was wrong and said so confidently.
for _txt, _lo, _hi in (("300 to 600 acres", 300.0, 600.0),
                       ("300-600 acres", 300.0, 600.0),
                       ("300–600 acres", 300.0, 600.0),
                       ("between 40 and 80 acres", 40.0, 80.0),
                       ("between 300 and 600 acres", 300.0, 600.0),
                       ("40 acres to 80 acres", 40.0, 80.0),
                       ("from 40 to 80 acres", 40.0, 80.0)):
    _prange = _cr.parse(_txt)
    check((_prange.get("acres_min"), _prange.get("acres_max")) == (_lo, _hi),
          f"{_txt!r} is a range: {_lo:,.0f} to {_hi:,.0f} "
          f"(got {_prange.get('acres_min')}, {_prange.get('acres_max')})")
# "and" is a range separator only after "between" — a sentence joining two
# different criteria with "and" is not a range, and reading it as one would
# invent an acreage ceiling out of a voltage.
_pa = _cr.parse("300 acres and 345 kV within 3 miles")
check((_pa.get("acres_min"), _pa.get("acres_max"), _pa.get("transmission_min_kv")) == (300.0, None, 345.0),
      f"...and 'and' joining two criteria is not a range "
      f"({_pa.get('acres_min')}, {_pa.get('acres_max')}, {_pa.get('transmission_min_kv')})")

# A bound asked for in a shape the parser does not read is said out loud rather
# than silently dropped: this one states its ceiling readably and its floor not.
_pu = _cr.parse("at least 300 and no more than 600 acres")
check(_pu.get("acres_max") == 600.0 and _pu.get("acres_min") is None
      and any("lower acreage bound was asked for and not read" in u for u in _pu["understood"]),
      f"a floor stated in an unread shape is reported as unread, not omitted ({_pu['understood']})")
# And the note must not fire on a sentence that asked for no floor at all —
# "no more than 50 acres" contains "more than".
for _clean in ("no more than 50 acres", "not more than 50 acres", "up to 600 acres",
               "300 acres, under 5% floodplain", "1,000+ acres", "between 40 and 80 acres"):
    # NOT _pc: that name is the pricecard module 800 lines below, and binding a
    # dict to it here made the ledger check raise instead of run. Same shadow
    # that bit _sl earlier in this file.
    _pclean = _cr.parse(_clean)
    check(not any("not read" in u for u in _pclean["understood"]),
          f"{_clean!r} reports no unread bound ({[u for u in _pclean['understood'] if 'not read' in u]})")

# --- district rules, the tenure bracket and the planned grid on the readiness read ---------------------------
_hp = dict(_rd.DEMO, **{"parcel.gcd": "High Plains UWCD No.1", "parcel.gross_acres": 423.0})
_w = _rd.readiness(_hp, "data_center")["detail"]["water"]
check(any("634 acre-ft/yr on this tract's 423 acres" in f and "VERIFIED" in f for f in _w["facts"]), "a district's per-acre cap is stated as a cited fact with the tract's permitted volume")
check(any("district cap short of the target" in p_ for p_ in _w["penalties"]), "a cap below the target volume is a penalty naming the shortfall")
_w2 = _rd.readiness(dict(_hp, **{"parcel.gross_acres": 1200.0}), "data_center")["detail"]["water"]
check(_w2["score"] > _w["score"] and any("supports 1,500 acre-ft/yr on this acreage alone" in e for e in _w2["estimates"]), "enough acreage under the same cap scores higher and says the rule supports the target")
_w3 = _rd.readiness(dict(_rd.DEMO, **{"parcel.gcd": "Brazos Valley GCD"}), "data_center")["detail"]["water"]
check(any("no per-acre production cap" in f for f in _w3["facts"]), "a district read with no cap says so rather than inventing one")
_w4 = _rd.readiness(dict(_rd.DEMO, **{"parcel.gcd": "Hays Trinity GCD"}), "data_center")["detail"]["water"]
check(any("halt on new production permits" in c_ for c_ in _w4["confirm"]) or any("no new production permits" in p_ for p_ in _w4["penalties"]), "a permit moratorium is a penalty while fresh and a confirmation once past its check window")
_w5 = _rd.readiness(dict(_rd.DEMO, **{"parcel.gcd": "Some New GCD"}), "data_center")["detail"]["water"]
check(any("not yet encoded" in c_ for c_ in _w5["confirm"]), "a district without an entry is a confirmation that names the gap")
_t = _rd.readiness(dict(_rd.DEMO, **{"ownership.tenure_min_years": 7.5, "ownership.tenure_basis": "owner unchanged since the 2019-03 roll", "ownership.tenure_checked": "2019,2022"}), "data_center")["detail"]["commercial"]
check(any(f.startswith("held at least 7 years") for f in _t["facts"]), "the tenure bracket reads as 'held at least N years' with its basis — a floor of 7.5 is at least 7, not 8")
_t2 = _rd.readiness(dict(_rd.DEMO, **{"ownership.tenure_max_years": 4.2, "ownership.tenure_basis": "owner changed after the 2022-07 roll"}), "data_center")["detail"]["commercial"]
check(any(f.startswith("held under 5 years") for f in _t2["facts"]), "a changed owner reads as 'held under N years' — a ceiling of 4.2 is under 5")
try:
    _cr.where_sql({"acres_min": "1) or 1=1 --"}); check(False, "a profile term that is not a number is refused before it reaches SQL")
except ValueError as _e:
    check("acres_min" in str(_e), "a profile term that is not a number is refused before it reaches SQL")
check('"parcel.gross_acres" >= 12.0' in _cr.where_sql({"acres_min": "12"}) and "county in ('O''Brien')" in _cr.where_sql({"counties": ["O'Brien"]}),
      "numeric strings are coerced and county names quoted — where_sql trusts no caller")
_pq = _cr.parse("100 to 1,000 acres within 40 miles of Houston held more than 15 years")
check("ownership.tenure_min_years" in _cr.where_sql(_pq) and "reaches 7.5 years" in " ".join(_pq["understood"]), "the screen reads the tenure bracket and says how far back the rolls reach")
_pie = _cr.parse("Industrial site within 10 miles of an interstate exit"); _pfi = _cr.parse("within 5 miles of a freeway interchange")
check(_pie["exit_max_mi"] == 10 and _pie["interstate_max_mi"] is None and sum("within 10 mi" in u for u in _pie["understood"]) == 1 and _pfi["exit_max_mi"] == 5 and _pfi["interstate_max_mi"] is None,
      "\"within 10 miles of an interstate exit\" is one screen on the exit, not two; \"a freeway interchange\" is an exit")
_pw1 = _cr.parse("500 to 800 acres, at least 1,000 acre-feet of water"); _pw2 = _cr.parse("300 acres outside the 100-year floodplain"); _pw3 = _cr.parse("slope under 5%"); _pw4 = _cr.parse("not a homestead"); _pw5 = _cr.parse("homes on 50 acres")
check(_pw1["water_afy"] == 1000 and _pw1["acres_min"] == 500 and _pw1["acres_max"] == 800 and _pw2["flood_max_pct"] == 1.0 and _cr.parse("not in a floodplain")["flood_max_pct"] == 1.0 and _pw3["slope_max_pct"] == 5.0
      and _pw4["use"] == "industrial" and any(u.startswith("use not stated") for u in _pw4["understood"]) and _pw4["homestead"] is False and _pw5["use"] == "residential",
      "\"1,000 acre-feet\" is water and not an acreage; \"outside the 100-year floodplain\" and \"not in a floodplain\" are the 1% cap; \"slope under 5%\" reads either way round; \"homestead\" is the roll's term and \"homes\" a use")
_px = _cr.parse("200 acres, no wetlands, no critical habitat, outside the Edwards recharge zone, no protected land, no pipelines, fiber available, on a state highway, with a rail spur"); _pxs = _cr.where_sql(_px)
check(all(_px[k] for k in ("exclude_wetlands", "exclude_critical_habitat", "exclude_edwards", "exclude_protected", "exclude_pipelines")) and _px["fiber_max_mi"] == 0.5 and _px["highway_max_mi"] == 0.25 and _px["rail_max_mi"] == 0.5
      and all(c in _pxs for c in ('coalesce("parcel.wetland_acres", 0) = 0', '"parcel.critical_habitat" is null', '"parcel.edwards_zone" is null', 'coalesce("parcel.protected_area_m", 1e9) > 0', 'coalesce("parcel.pipeline_m", 1e9) > 400'))
      and sum("unstamped parcels pass" in u for u in _px["understood"]) >= 3,
      "the mapped-layer exclusions (wetlands, critical habitat, the Edwards zones, protected land, pipelines) and the availability phrasings (fiber, highway frontage, a rail spur) are read, written into the screen, and say that an unstamped parcel passes")
_pa1 = _cr.parse("up to 300 acres"); _pa2 = _cr.parse("no more than 300 acres"); _pa3 = _cr.parse("at least 200 acres and no more than 600 acres"); _pcl = _cr.parse("in Travis or Williamson County"); _pcl2 = _cr.parse("Travis, Hays and Williamson counties")
check(_pa1["acres_max"] == 300 and _pa1["acres_min"] is None and _pa2["acres_max"] == 300 and _pa2["acres_min"] is None and _pa3["acres_min"] == 200 and _pa3["acres_max"] == 600
      and _pcl["counties"] == ["Travis", "Williamson"] and sorted(_pcl2["counties"]) == ["Hays", "Travis", "Williamson"] and _cr.parse("less than 2% in the floodplain")["flood_max_pct"] == 2.0,
      "\"up to 300 acres\" is a ceiling and not also a floor; a list of counties before the word is read whole; \"less than 2% in the floodplain\" is the cap")
_py = _cr.parse("in the Hill Country, along I-35, outside the ETJ, in an opportunity zone, no nonattainment, schools rated B, no transmission line crossing, under $5 million, hospital within 10 miles"); _pys = _cr.where_sql(_py)
check(_py["region_label"] == "Hill Country" and _py["interstate_max_mi"] == 5.0 and _py["exclude_etj"] and _py["require_oz"] and _py["exclude_nonattainment"] and _py["min_school_rating"] == "B" and _py["exclude_line"] and _py["max_land_value"] == 5e6 and _py["hospital_max_mi"] == 10
      and all(c in _pys for c in ('"parcel.hospital_m" <= 16093.44', 'upper(coalesce("parcel.etj_of", \'NONE\')) = \'NONE\'', 'upper(coalesce("parcel.opportunity_zone", \'NONE\')) <> \'NONE\'', 'upper(coalesce("parcel.nonattainment", \'NONE\')) = \'NONE\'', '"parcel.school_rating" in (\'A\',\'B\')', 'coalesce("parcel.grid_hv_m", 1e9) > 100', '"parcel.land_value" <= 5000000.0'))
      and _cr.parse("$5M budget")["max_land_value"] == 5e6 and _cr.parse("under $8,000 per acre")["max_land_value"] is None and _cr.parse("in the ETJ of Georgetown")["exclude_etj"] is False,
      "the Hill Country, an interstate by name, the ETJ, the Opportunity Zone, nonattainment, the school rating, the HV line, a total budget and the hospital are read and written into the screen; a per-acre price is not a budget; \"in the ETJ\" is not \"outside\"")
_pt1 = _cr.parse("300 wooded acres"); _pt2 = _cr.parse("200 acres of cleared pasture"); _pt3 = _cr.parse("500 acres on open-space appraisal"); _pi = _cr.parse("200 acres with mineral rights, no HOA, a helipad and owner financing")
check(_pt1["min_tree_pct"] == 50 and '"parcel.tree_pct" >= 50.0' in _cr.where_sql(_pt1) and _pt2["max_tree_pct"] == 20 and _pt3["min_tree_pct"] is None and _pt3["max_tree_pct"] is None
      and set(_pi["ignored"]) >= {"mineral", "hoa", "helipad", "owner financ"} and "elevation" not in _pi["ignored"],
      "\"wooded\" and \"cleared pasture\" screen on the tree share; \"open-space appraisal\" is not open ground; the clauses no layer answers are named as not read")
_ppl = _cr.parse("gas pipeline within 1 mile, no pipelines")
check(_ppl["pipeline_max_mi"] == 1 and not _ppl["exclude_pipelines"] and '"parcel.pipeline_m" <= 1609.344' in _cr.where_sql(_ppl) and _cr.parse("200 acres")["pipeline_max_mi"] is None, "a pipeline distance is a numeric screen on the RRC layer, and it wins over the exclusion when both are said")
_pfw = _cr.parse("300 acres, 345 kV within 5 miles, no floodway"); _pfd = _cr.parse("300 acres, 345 kV within 5 miles"); _pfn = _cr.parse("300 acres, under 5% floodway, under 10% floodplain")
check(_pfw["floodway_max_pct"] == 1.0 and _pfw["flood_max_pct"] is None and any("no regulatory floodway" in u for u in _pfw["understood"]) and 'coalesce("parcel.floodway_fraction", 0) <= 0.01' in _cr.where_sql(_pfw)
      and _pfd["floodway_max_pct"] is None and 'coalesce("parcel.floodway_fraction", 0) < 0.25' in _cr.where_sql(_pfd) and "floodway" not in " ".join(_pfd["understood"])
      and _pfn["floodway_max_pct"] == 5.0 and _pfn["flood_max_pct"] == 10.0 and "under 5% floodway" in _pfn["understood"] and "under 10% floodplain" in _pfn["understood"],
      "\"no floodway\" screens the floodway out under 1% and says so; a sentence that says nothing keeps the quarter default unspoken; \"under 5% floodway\" is the floodway, not the floodplain")
_up = dict(_rd.DEMO, **{"parcel.grid_upgrade_m": 2400.0, "parcel.grid_upgrade": "Oasis 345kV Substation Expansion — CNP, 345 kV, Planned, in service 2027", "parcel.grid_upgrade_kv": 345.0,
                        "parcel.grid_upgrade_status": "Planned", "parcel.grid_upgrades_10mi": 3, "parcel.grid_upgrade_asof": "2026-07-13"})
_p0 = _rd.readiness(_rd.DEMO, "data_center")["detail"]["power"]; _p1 = _rd.readiness(_up, "data_center")["detail"]["power"]
check(_p1["score"] > _p0["score"] and any("planned transmission: Oasis" in f and "TPIT 2026-07-13" in f for f in _p1["facts"]), "a planned project at the nearest substation lifts power and is cited to the TPIT report")
check(any(c_.startswith("whether Oasis 345kV") for c_ in _p1["confirm"]), "the confirmation names the project the TSP must answer for")
_p2 = _rd.readiness(dict(_rd.DEMO, **{"parcel.grid_upgrade_asof": "2026-07-13", "parcel.grid_upgrades_10mi": 0}), "data_center")["detail"]["power"]
check(any("no planned or future ERCOT transmission project" in f for f in _p2["facts"]), "a parcel the layer measured with nothing near says so")
import importlib as _il
_bgu = _il.import_module("build_grid_upgrades")
check(_bgu.norm("W A Parish Switching Station") == "WAPARISH" and _bgu.norm("Rio Medina_x000D_") == "RIOMEDINA" and _bgu.norm("5380") == "5380", "terminal names normalise to the substation key")

# ---- highway: the inventory pull pages by OBJECTID, never by resultOffset
_hb = __import__("highway_bulk")
_calls = []
def _fake_get(params, timeout=90):
    _calls.append(dict(params))
    last = int(params["where"].rsplit(">", 1)[1])
    ids = [i for i in range(1, 4501) if i > last][:params["resultRecordCount"]]
    return {"features": [{"attributes": {"OBJECTID": i, "HSYS": "IH", "HWY": "IH0045"}, "geometry": {"paths": [[[0, 0], [1, 1]]]}} for i in ids]}
_orig_get, _hb._get = _hb._get, _fake_get
try:
    _segs = _hb.pull((-96.0, 30.0, -95.0, 31.0))
finally:
    _hb._get = _orig_get
check(len(_segs) == 4500 and len(_calls) == 3 and all("resultOffset" not in c for c in _calls) and _calls[1]["where"].endswith("OBJECTID > 2000") and _calls[2]["where"].endswith("OBJECTID > 4000"),
      "the roadway pull walks 4,500 segments in three keyset pages by OBJECTID and never asks for a resultOffset")
_hb._get = lambda params, timeout=90: {"error": {"code": 400, "message": "Cannot perform query. Invalid query parameters."}}
try:
    _hb.pull((-96.0, 30.0, -95.0, 31.0)); _aborted = False
except SystemExit as e:
    _aborted = "Invalid query parameters" in str(e)
finally:
    _hb._get = _orig_get
check(_aborted, "a service error aborts the county with the service's own message rather than measuring against half a network")


# ---- stratmap_convert: a conversion leaves no Reader alive (pyshp's instance-keyed caches are cleared)
import gc as _gc, io as _io, zipfile as _zf, tempfile as _tf, shapefile as _shp
_sc = __import__("stratmap_convert")
_tmp = _tf.mkdtemp(); _zp = os.path.join(_tmp, "Fake.zip")
_wshp, _wshx, _wdbf = _io.BytesIO(), _io.BytesIO(), _io.BytesIO()
with _shp.Writer(shp=_wshp, shx=_wshx, dbf=_wdbf, shapeType=_shp.POLYGON) as _w:
    _w.field("GEO_ID", "C", 20); _w.field("OWNER_NAME", "C", 40); _w.field("SITUS_ADDR", "C", 40); _w.field("LEGAL_DESC", "C", 40); _w.field("GIS_AREA", "N", 12, 3)
    for _i in range(3):
        _w.poly([[[-98.0 + _i * 0.01, 30.0], [-98.0 + _i * 0.01, 30.01], [-97.99 + _i * 0.01, 30.01], [-97.99 + _i * 0.01, 30.0], [-98.0 + _i * 0.01, 30.0]]])
        _w.record(f"F{_i}", "SOMEBODY", "1 MAIN", "ABST 1", 2.5)
with _zf.ZipFile(_zp, "w") as _z:
    _z.writestr("fake.shp", _wshp.getvalue()); _z.writestr("fake.shx", _wshx.getvalue()); _z.writestr("fake.dbf", _wdbf.getvalue())
for _i in range(3):
    _sc.convert("Fake", _zp, os.path.join(_tmp, f"Fake{_i}.json"))
_gc.collect()
check(sum(1 for _o in _gc.get_objects() if isinstance(_o, _shp.Reader)) == 0 and os.path.getsize(os.path.join(_tmp, "Fake2.json")) > 50,
      "three conversions leave zero pyshp Readers alive — the instance-keyed caches that held every county's shapefile bytes are cleared")


# ---- stratmap_convert: id fields regardless of case; rows without an id kept only for the roll diff
def _fake_roll_zip(path, id_field, ids):
    ws, wx, wd = _io.BytesIO(), _io.BytesIO(), _io.BytesIO()
    with _shp.Writer(shp=ws, shx=wx, dbf=wd, shapeType=_shp.POLYGON) as w:
        w.field(id_field, "C", 20); w.field("GEO_ID", "C", 20); w.field("OWNER_NAME", "C", 40); w.field("GIS_AREA", "N", 12, 3)
        for i, pid in enumerate(ids):
            w.poly([[[-98.0 + i * 0.01, 30.0], [-98.0 + i * 0.01, 30.01], [-97.99 + i * 0.01, 30.01], [-97.99 + i * 0.01, 30.0], [-98.0 + i * 0.01, 30.0]]])
            w.record(pid, "", f"OWNER N{i}", 2.5)
    with _zf.ZipFile(path, "w") as z:
        z.writestr("shp/fake.shp", ws.getvalue()); z.writestr("shp/fake.shx", wx.getvalue()); z.writestr("shp/fake.dbf", wd.getvalue())
_zp1 = os.path.join(_tmp, "Upper.zip"); _fake_roll_zip(_zp1, "PROP_ID", ["R1", "R2", "R3"])
_sc.convert("Upper", _zp1, os.path.join(_tmp, "Upper.json"))
_up = json.load(open(os.path.join(_tmp, "Upper.json"), encoding="utf-8"))
check(set(_up) == {"R1", "R2", "R3"} and _up["R1"]["_owner"] == "OWNER N0" and _up["R1"].get("location.lon") is not None,
      "a vintage that names its id field PROP_ID converts every record — Hood's 2019 file, 47,758 rows, converted to none before")
_zp2 = os.path.join(_tmp, "Blank.zip"); _fake_roll_zip(_zp2, "Prop_ID", ["", "", ""])
_sc.convert("Blank", _zp2, os.path.join(_tmp, "Blank.json"))
_sc.convert("Blank", _zp2, os.path.join(_tmp, "BlankKept.json"), keep_unkeyed=True)
_bk = json.load(open(os.path.join(_tmp, "BlankKept.json"), encoding="utf-8"))
check(json.load(open(os.path.join(_tmp, "Blank.json"), encoding="utf-8")) == {} and set(_bk) == {"_row:0", "_row:1", "_row:2"}
      and _bk["_row:2"].get("location.lat") is not None and _bk["_row:2"]["parcel.gross_acres"] == 2.5,
      "rows without a GEO_ID or Prop_ID are dropped from a county file and kept as _row:N for the roll diff — Denton's 2022 vintage has no id on any row")
# ---- identity: several rows can share a key, and none of them may vanish
#
# `out[apn] = row` kept whichever row came last and deleted the rest. On
# Comanche's real download that is 3,025 of 17,354 keyed rows, 2,844 of them
# distinct ground, and 15% of the county's land. Nothing below names a parcel:
# each test states a PROPERTY of the identity model, so a future converter that
# reintroduces silent deduplication fails here whatever the data looks like.
def _idzip(path, rows, id_field="GEO_ID"):
    """rows = [(id, owner, legal, acres, (dlon, dlat))] — one square each."""
    ws, wx, wd = _io.BytesIO(), _io.BytesIO(), _io.BytesIO()
    with _shp.Writer(shp=ws, shx=wx, dbf=wd, shapeType=_shp.POLYGON) as w:
        w.field(id_field, "C", 24); w.field("OWNER_NAME", "C", 40)
        w.field("LEGAL_DESC", "C", 40); w.field("GIS_AREA", "N", 14, 6)
        for pid, owner, legal, acres, (dlon, dlat) in rows:
            x, y = -98.0 + dlon, 30.0 + dlat
            w.poly([[[x, y], [x, y + 0.01], [x + 0.01, y + 0.01], [x + 0.01, y], [x, y]]])
            w.record(pid, owner, legal, acres)
    with _zf.ZipFile(path, "w") as z:
        z.writestr("f.shp", ws.getvalue()); z.writestr("f.shx", wx.getvalue()); z.writestr("f.dbf", wd.getvalue())

def _conv(name, rows, **kw):
    zp = os.path.join(_tmp, name + ".zip")
    _idzip(zp, rows, **{k: v for k, v in kw.items() if k == "id_field"})
    _sc.convert(name, zp, os.path.join(_tmp, name + ".json"))
    return json.load(open(os.path.join(_tmp, name + ".json"), encoding="utf-8"))

# 1. Two truly identical rows are one parcel, and the record says so.
_same = _conv("Idsame", [("A1", "SMITH", "LOT 1", 2.5, (0, 0)),
                         ("A1", "SMITH", "LOT 1", 2.5, (0, 0))])
check(len(_same) == 1 and _same["A1"]["parcel.source_row_count"] == 2,
      f"two identical source rows are one parcel carrying the count, not one "
      f"parcel and a deletion ({len(_same)} parcel(s))")

# 2. One key over two pieces of ground keeps both.
_two = _conv("Idtwo", [("A1", "SMITH", "LOT 1", 2.5, (0, 0)),
                       ("A1", "JONES", "LOT 9", 3.5, (0.5, 0.5))])
check(len(_two) == 2 and set(_two) == {"A1", "A1~1"},
      f"one key over two different drawings is two parcels, not one and a "
      f"deletion ({sorted(_two)})")
check(all(v["parcel.source_apn"] == "A1" for v in _two.values()),
      "...and both still carry the county's own number, which is the only "
      "identifier the district ever issued")
check(sum(v["parcel.gross_acres"] for v in _two.values()) == 6.0,
      "...and the land is counted once each, not once in total")

# 3. Same key, same ground, different owners: merged as accounts on one tract,
#    and the fields they disagree about are left unknown rather than picked.
_acc = _conv("Idacc", [("A1", "SMITH", "LOT 1", 2.5, (0, 0)),
                       ("A1", "JONES", "LOT 1", 2.5, (0, 0))])
check(len(_acc) == 1 and _acc["A1"]["parcel.source_row_count"] == 2,
      "the same ground under two accounts is ONE tract — Texas districts open "
      "an account per undivided interest, and two parcels here would count the "
      "same acres twice")
check("_owner" not in _acc["A1"] and "identity_note" in " ".join(_acc["A1"]),
      f"...and the owner is not silently taken from whichever row came last: "
      f"a disputed field is dropped and the record says why "
      f"({_acc['A1'].get('parcel.identity_note')})")
check(_acc["A1"]["parcel.gross_acres"] == 2.5,
      "...while what the rows agree on — the acreage, the tract — survives")

# 4. A parcel drawn in several PARTS is one shapefile record and stays one
#    parcel: multipart geometry must not be mistaken for a duplicate key.
_mp_ws, _mp_wx, _mp_wd = _io.BytesIO(), _io.BytesIO(), _io.BytesIO()
with _shp.Writer(shp=_mp_ws, shx=_mp_wx, dbf=_mp_wd, shapeType=_shp.POLYGON) as _w:
    _w.field("GEO_ID", "C", 24); _w.field("OWNER_NAME", "C", 40)
    _w.field("LEGAL_DESC", "C", 40); _w.field("GIS_AREA", "N", 14, 6)
    _w.poly([[[-98.0, 30.0], [-98.0, 30.01], [-97.99, 30.01], [-97.99, 30.0], [-98.0, 30.0]],
             [[-97.5, 30.5], [-97.5, 30.51], [-97.49, 30.51], [-97.49, 30.5], [-97.5, 30.5]]])
    _w.record("M1", "SMITH", "TRACT 1 AND 2", 5.0)
_mzp = os.path.join(_tmp, "Idmulti.zip")
with _zf.ZipFile(_mzp, "w") as _z:
    _z.writestr("f.shp", _mp_ws.getvalue()); _z.writestr("f.shx", _mp_wx.getvalue()); _z.writestr("f.dbf", _mp_wd.getvalue())
_sc.convert("Idmulti", _mzp, os.path.join(_tmp, "Idmulti.json"))
_mp = json.load(open(os.path.join(_tmp, "Idmulti.json"), encoding="utf-8"))
check(len(_mp) == 1 and set(_mp) == {"M1"} and _mp["M1"]["parcel.gross_acres"] == 5.0,
      f"a tract drawn in two parts is one row and stays one parcel with its "
      f"acreage once ({sorted(_mp)})")

# 5. Rows with no id at all do not collide into one another.
_blank = _conv("Idblank", [("", "SMITH", "LOT 1", 2.5, (0, 0)),
                           ("", "JONES", "LOT 9", 3.5, (0.5, 0.5))])
check(_blank == {}, "a row with no id is dropped from the county file, and counted")
_bzp = os.path.join(_tmp, "Idblank.zip")
_sc.convert("Idblank2", _bzp, os.path.join(_tmp, "Idblank2.json"), keep_unkeyed=True)
_bk2 = json.load(open(os.path.join(_tmp, "Idblank2.json"), encoding="utf-8"))
check(len(_bk2) == 2 and set(_bk2) == {"_row:0", "_row:1"},
      f"...and when they are kept for the roll diff they are kept SEPARATELY — "
      f"an absent id is not an id they share ({sorted(_bk2)})")

# 6. A placeholder key cannot collapse unrelated parcels.
_ph = _conv("Idph", [("0", "", "", 2.5, (0, 0)),
                     ("0", "", "", 3.5, (0.5, 0.5)),
                     ("0", "SMITH", "LOT 1", 1.5, (0.8, 0.8))])
check(len(_ph) == 3,
      f"three parcels numbered '0' are three parcels — Bexar's real file has 99 "
      f"of them, spanning 70 km, and they were one record ({len(_ph)})")
check(all(v.get("parcel.identity_note") == "placeholder source key"
          or "accounts share" in str(v.get("parcel.identity_note")) for v in _ph.values()),
      "...each labelled, because '0' is the absence of a district number and no "
      "search result should imply the district issued one")
_phq = [v for v in _ph.values() if v.get("_quarantine") == "placeholder_key_shell"]
check(len(_phq) == 2 and all(v.get("_owner") for v in _ph.values() if v not in _phq),
      f"...and the two with no owner, no legal and no value are held out of the "
      f"index while the one with an owner is kept as a parcel the district "
      f"failed to number ({len(_phq)} quarantined)")

# 7. The internal id is deterministic between runs and independent of row order.
_d1 = _conv("Iddet1", [("A1", "S", "L1", 2.5, (0, 0)), ("A1", "J", "L9", 3.5, (0.5, 0.5))])
_d2 = _conv("Iddet2", [("A1", "J", "L9", 3.5, (0.5, 0.5)), ("A1", "S", "L1", 2.5, (0, 0))])
check(set(_d1) == set(_d2) == {"A1", "A1~1"},
      f"the suffix comes from the geometry, not the row order, so the same "
      f"source converts to the same keys however it is ordered "
      f"({sorted(_d1)} vs {sorted(_d2)})")
check({v["parcel.gross_acres"] for v in _d1.values()} == {v["parcel.gross_acres"] for v in _d2.values()},
      "...and the same parcels come out either way")

# 8. Nothing is keyed with a character the product cannot carry in a URL.
#    The key travels in an unencoded path segment (/api/site/{county}/{apn}).
check(all("#" not in k and "?" not in k and "/" not in k for k in _two),
      "an internal suffix uses no character that a URL path segment would eat — "
      "`#` would be read as a fragment, and four counties publish real APNs "
      "that already contain one")

# 9. The conversion balances its own books, out loud — beside the file it
#    wrote, so a scratch conversion is never mistaken for a production one.
_ledp = os.path.join(_tmp, "conversion.json")
check(os.path.exists(_ledp) and not any(c.startswith("Id") for c in
      (json.load(open(_sc.LEDGER, encoding="utf-8")).get("counties", {})
       if os.path.exists(_sc.LEDGER) else {})),
      "the ledger lands beside the converted file, and a conversion into a "
      "scratch directory leaves no trace in the production one — the first "
      "version wrote every test fixture into cad_local and the launch gate "
      "counted fourteen conversions where two had happened")
_led = json.load(open(_ledp, encoding="utf-8"))["counties"]["Idtwo"]
check(_led["merged_into_shared_ground"] + _led["parcels"] == _led["keyed_rows"]
      and _led["source_rows"] == _led["keyed_rows"] + _led["unkeyed_dropped"],
      f"every source row is accounted for in writing: merged + parcels = keyed "
      f"rows, and keyed + unkeyed = source rows ({_led})")
check(_led["keys_with_several_grounds"] == 1,
      "...and the ledger says how many keys covered more than one piece of ground")

_zp3 = os.path.join(_tmp, "NoShp.zip")
with _zf.ZipFile(_zp3, "w") as _z:
    _z.writestr("fgdb/x.gdb/a00000001.gdbtable", b"\0")
try:
    _sc.convert("NoShp", _zp3, os.path.join(_tmp, "NoShp.json")); _noshp = False
except ValueError as e:
    _noshp = "no shapefile" in str(e)
check(_noshp, "a zip without a shapefile says so instead of failing on the first name")
# an older roll that holds almost none of today's parcels, by id or by place, is not compared:
# compared, it read as every parcel being a new account
_rd2 = __import__("roll_diff")
_oldz = {f"_row:{i}": (frozenset({"OWNER", f"N{i}"}), 10.0, -97.0 + i * 0.01, 31.0) for i in range(10)}
_sz, _sumz = _rd2.diff(_curx, _oldz, "2022-07")
check(_rd2.overlap(_curx, _oldz, {}) == 0.0 and _sumz["status"] == "incomparable" and "holds 0%" in _sumz["why"] and _sumz["new"] == 0,
      "an older roll whose parcels are elsewhere is incomparable, not 100% new accounts")
_oldp = {f"_row:{i}": (frozenset({"OWNER", f"N{i}"}), 10.0, -98.5 + i * 0.01, 30.5) for i in range(10)}
_sp, _sump = _rd2.diff(_cury, _oldp, "2022-07")
check(_sump["status"] == "ok" and _sump["renumbered"] == 10 and _sump["new"] == 0 and _sump["owner_changed"] == 2
      and _rd2.overlap(_cury, _oldp, {k: f"_row:{i}" for i, k in enumerate(_cury)}) == 1.0,
      "an older roll with no ids at all still compares parcel by parcel on centroid and acreage")

# an older roll that names no owners (Hood's 2019 file) is not compared; one that holds a parcel
# under nobody's name says nothing about it
_oldn = {f"C{i}": (frozenset(), 10.0, -98.5 + i * 0.01, 30.5) for i in range(10)}
_sn, _sumn = _rd2.diff(_cury, _oldn, "2019-03")
check(_sumn["status"] == "incomparable" and "names an owner on 0%" in _sumn["why"], "an older roll with no owner names is incomparable, not 100% unchanged")
_curb = {f"C{i}": {"_owner": f"OWNER N{i}" if i != 2 else "NEW BUYER", "parcel.gross_acres": 10.0, "location.lon": -98.5 + i * 0.01, "location.lat": 30.5} for i in range(5)}
_oldb = {f"_row:{i}": (frozenset({"OWNER", f"N{i}"}) if i != 3 else frozenset(), 10.0, -98.5 + i * 0.01, 30.5) for i in range(4)}
_bp = {f"C{i}": f"_row:{i}" for i in range(4)}
_cb = {k: dict(v) for k, v in _curb.items()}; _nb = _rd2.bracket(_cb, [("2019-03", _oldb, _bp, False)])
check(_nb == {"unchanged": 2, "changed": 1, "new": 0, "unbracketed": 2}
      and _cb["C0"]["ownership.tenure_min_years"] > 7 and _cb["C2"]["ownership.tenure_max_years"] > 7
      and "ownership.tenure_min_years" not in _cb["C3"] and "ownership.tenure_max_years" not in _cb["C3"]
      and "ownership.tenure_max_years" not in _cb["C4"] and _cb["C4"]["ownership.tenure_checked"] == "2019" and "_owner" not in _cb["C4"],
      "matched by place alone: two unchanged, one changed, the parcel the roll holds under no name and the parcel it does not hold get no bracket")
_cb2 = {k: dict(v) for k, v in _curb.items()}; _nb2 = _rd2.bracket(_cb2, [("2019-03", {f"C{i}": v for i, v in enumerate(_oldb.values())}, {}, True)])
check(_nb2 == {"unchanged": 2, "changed": 1, "new": 1, "unbracketed": 1} and "new account since the 2019-03 roll" in _cb2["C4"]["ownership.tenure_basis"],
      "matched by id: the parcel absent from the older roll is a new account since that roll")

# when no older roll compares, the bracket an earlier comparison stamped comes off and the ledger says why
_tmpc = os.path.join(_tmp, "Fakeco.json")
with open(_tmpc, "w", encoding="utf-8") as _fh:
    json.dump({"A1": {"_owner": "OWNER N1", "parcel.gross_acres": 10.0, "location.lon": -98.5, "location.lat": 30.5,
                      "ownership.tenure_max_years": 7.4, "ownership.tenure_basis": "new account since the 2019-03 roll", "ownership.tenure_checked": "2019"}}, _fh)
_orig_older, _orig_ledger = _rd2.older_roll, _rd2.TENURE_LEDGER
_rd2.older_roll = lambda county, v, keep=False: ({"X": (frozenset(), 10.0, -98.5, 30.5)}, "2019-03")
_rd2.TENURE_LEDGER = os.path.join(_tmp, "tenure.json")
try:
    _stc = _rd2.tenure(_tmpc, vintages=(2019,))
finally:
    _rd2.older_roll, _rd2.TENURE_LEDGER = _orig_older, _orig_ledger
_after = json.load(open(_tmpc, encoding="utf-8"))["A1"]
_ledc = json.load(open(os.path.join(_tmp, "tenure.json"), encoding="utf-8"))
check(_stc["status"] == "incomparable" and "ownership.tenure_max_years" not in _after and "ownership.tenure_basis" not in _after
      and "ownership.tenure_checked" not in _after and _after["_owner"] == "OWNER N1" and _ledc["Fakeco"]["status"] == "incomparable",
      "no comparable roll: the stale bracket comes off the county file, the owner stays, and the ledger records why")

# a vintage that will not compare is stood in for by the next year's, up to two years on and short of the next requested one
check(_rd2.candidate_years(2019, (2019, 2022)) == [2019, 2020, 2021] and _rd2.candidate_years(2022, (2019, 2022)) == [2022, 2023, 2024]
      and _rd2.candidate_years(2019, (2019, 2020)) == [2019], "candidate years run from the requested vintage up to two years on, short of the next requested one")
_asked = []
def _fake_older(county, v, keep=False):
    _asked.append(v)
    if v == 2019:
        raise SystemExit(f"{county}: the 2019 file will not convert")
    if v == 2020:
        raise SystemExit(f"{county}: not in the 2020 collection")
    if v == 2022:
        return ({"A1": (frozenset(), 10.0, -98.5, 30.5)}, "2022-07")          # names nobody
    return ({"A1": (frozenset({"OWNER", "N1"}), 10.0, -98.5, 30.5)}, f"{v}-07")
with open(_tmpc, "w", encoding="utf-8") as _fh:
    json.dump({"A1": {"_owner": "OWNER N1", "parcel.gross_acres": 10.0, "location.lon": -98.5, "location.lat": 30.5}}, _fh)
_rd2.older_roll, _rd2.TENURE_LEDGER = _fake_older, os.path.join(_tmp, "tenure.json")
try:
    _stf = _rd2.tenure(_tmpc)
finally:
    _rd2.older_roll, _rd2.TENURE_LEDGER = _orig_older, _orig_ledger
_aft = json.load(open(_tmpc, encoding="utf-8"))["A1"]
check(_asked == [2019, 2020, 2021, 2022, 2023] and _stf["status"] == "ok" and _stf["vintages"] == ["2021-07", "2023-07"]
      and _stf["unchanged"] == 1 and _aft["ownership.tenure_min_years"] > 5 and _aft["ownership.tenure_checked"] == "2021,2023",
      "Harris: 2019 will not convert, 2020 does not exist, 2022 names nobody — 2021 and 2023 stand in and the bracket says which rolls it checked")

# a county bracketed only against a recent roll: a parcel the same owner held on every roll on hand passes a longer
# screen (as an unbracketed parcel does on the 2024 flags); one that changed hands inside the window does not
_wsql = _cr.where_sql(_cr.parse("land held 15+ years"))
check(_cr.tenure_sql(7.5) in _wsql and "oldest comparable roll" in " ".join(_cr.parse("land held 15+ years")["understood"]),
      "held N+ years screens on the tenure clause and says the floor is the county's oldest comparable roll")
_pv, _pi = _cr.parse("vacant land 50 to 200 acres"), _cr.parse("industrial site with an existing building, rail within 2 miles")
check(_pv["structures"] is False and 'coalesce("parcel.bldg_count", 0) = 0' in _cr.where_sql(_pv) and "unstamped parcels pass" in " ".join(_pv["understood"])
      and _pi["structures"] is True and 'coalesce("parcel.bldg_count", 0) > 0' in _cr.where_sql(_pi)
      and _cr.parse("data center 200 acres, no structures on it")["structures"] is False and _cr.parse("200 acres near Austin")["structures"] is None,
      "\"vacant\" screens on a measured zero footprint count and says unstamped parcels pass; \"an existing building\" on one or more; neither word, no clause")
import duckdb as _ddb
_con = _ddb.connect()
_con.execute("""create table parcels as select * from (values
    (1, 2.5, null, false, false, 3.0), (2, 2.5, 2.5, false, false, 3.0), (3, 7.5, null, true, false, 3.0), (4, null, null, false, false, 3.0), (5, null, 7.4, false, false, 3.0), (6, 4.2, 7.5, false, false, 3.0))
    t(id, "ownership.tenure_min_years", "ownership.tenure_max_years", "parcel.roll_owner_changed", "parcel.roll_new", "ownership.tenure_years")""")
_ids = sorted(r[0] for r in _con.execute(f"select id from parcels where {_cr.tenure_sql(7.5)}").fetchall())
check(_ids == [1, 3, 4], "passes: unchanged on the only roll compared (2024), unchanged since 2019, unbracketed and quiet on the 2024 roll; fails: changed inside the window, new since 2019, changed between 2019 and 2022")


# ---- taxroll: the districts' roll exports into one vocabulary; the pass, the row, the funnel, the readiness read
_ti = __import__("taxroll_import"); _tb = __import__("taxroll_bulk")
_td = _tf.mkdtemp()
# Harris: tab files inside two zips, codes space-separated on one row per account, X-class accounts totally exempt
with _zf.ZipFile(os.path.join(_td, "Real_acct_owner.zip"), "w") as _z:
    _z.writestr("real_acct.txt", "acct\tyr\tstate_class\tland_val\tag_val\tassessed_val\ttot_mkt_val\n"
                "0010010000013            \t2025\tX1\t1000000\t0\t1000000\t1000000\n"
                "0010020000001            \t2025\tA1\t200000\t0\t300000\t300000\n"
                "0010030000009            \t2025\tD1\t900000\t12000\t112000\t1000000\n")
with _zf.ZipFile(os.path.join(_td, "Real_jur_exempt.zip"), "w") as _z:
    _z.writestr("jur_exempt_cd.txt", "acct\texempt_cat\n0010010000013\tTOT\n0010020000001\tRES V14 VTX\n0010030000009\t \n")
_h, _hm = _ti.read_hcad(_td)
check(_h["0010010000013"]["tot"] and _h["0010010000013"]["ex"] == ["TOT"] and _h["0010020000001"]["ex"] == ["DV", "DVT", "HS"]
      and _h["0010030000009"]["sa"] == "open-space" and _h["0010030000009"]["agu"] == 12000 and _h["0010030000009"]["agm"] == 900000
      and _h["0010020000001"]["sa"] == "none" and _hm["accounts"] == 3 and _hm["roll_year"] == "2025",
      "Harris: codes read into the vocabulary, an X-class account is totally exempt, ag value makes open-space with the market value bounded by the land value")
# Dallas: CSVs in one zip; the child-care placeholder with nothing applied is not an exemption; ag market from the flagged land segments
with _zf.ZipFile(os.path.join(_td, "dcad.zip"), "w") as _z:
    _z.writestr("ACCOUNT_APPRL_YEAR.CSV", '"ACCOUNT_NUM","APPRAISAL_YR","IMPR_VAL","LAND_VAL","LAND_AG_EXEMPT","AG_USE_VAL","TOT_VAL","DIVISION_CD","SPTD_CODE"\n'
                '"26422000020080000","2025","0","500000","0","4000","500000","RES","D1"\n"26264200050100000","2025","300000","100000","0","0","400000","RES","A11"\n'
                '"99000000000000000","2025","0","0","0","0","5000","BPP","L1"\n')
    _z.writestr("ACCT_EXEMPT_VALUE.CSV", '"ACCOUNT_NUM","APPRAISAL_YR","SORTORDER","EXEMPTION_CD","EXEMPTION","CITY_APPLD_VAL","CNTY_APPLD_VAL","ISD_APPLD_VAL","HOSPITAL_APPLD_VAL","COLLEGE_APPLD_VAL","SPCL_APPLIED_VAL"\n'
                '"26264200050100000","2025","0","18","CHILD CARE FACILITY","0","0","0","0","0","0"\n"26264200050100000","2025","0","1","HOMESTEAD EXEMPTION","0","0","100000","0","0","0"\n'
                '"26264200050100000","2025","0","2","OVER 65 EXEMPTION","0","0","10000","0","0","0"\n"26422000020080000","2025","0","7","AG EXEMPTION","0","0","0","0","0","0"\n')
    _z.writestr("TOTAL_EXEMPTION.CSV", '"ACCOUNT_NUM","APPRAISAL_YR","TE_REASON"\n')
    _z.writestr("LAND.CSV", '"ACCOUNT_NUM","APPRAISAL_YR","SECTION_NUM","SPTD_CD","VAL_AMT","AG_USE_IND","ACCT_AG_VAL_AMT"\n'
                '"26422000020080000","2025","1","D1","450000","Y","4000"\n"26422000020080000","2025","2","A11","50000","N","0"\n')
_d, _dm = _ti.read_dcad(os.path.join(_td, "dcad.zip"))
check(set(_d) == {"26422000020080000", "26264200050100000"} and _d["26264200050100000"]["ex"] == ["HS", "OV65"] and _d["26264200050100000"]["sa"] == "none"
      and _d["26422000020080000"]["sa"] == "open-space" and _d["26422000020080000"]["agm"] == 450000 and _d["26422000020080000"]["agu"] == 4000 and "AG" in _d["26422000020080000"]["ex"],
      "Dallas: personal property left out, the placeholder code with nothing applied ignored, the ag market value summed from the flagged land segments")
# Williamson: three CSVs keyed by PropertyID, the parcel key is the QuickRefID; only active exemptions count
with open(os.path.join(_td, "wcad_property.csv"), "w", encoding="utf-8") as _fh:
    _fh.write("RecordType,PropertyID,QuickRefID,CurrMarketValue,CurrAssessedValue,CurrLandValue,CurrImprovmentValue,CurrAgValue\n"
              "1,64176,R005453,2163602,680224,1542859,620743,43813\n1,64180,R005457,300000,300000,100000,200000,0\n1,64181,R005458,500000,500000,500000,0,0\n")
with open(os.path.join(_td, "wcad_land.csv"), "w", encoding="utf-8") as _fh:
    _fh.write("RecordType,PropertyID,QuickRefID,StateCode,Acres,AgFlag\n3,64176,R005453,D3,98.47,Y\n3,64180,R005457,A1,,\n3,64181,R005458,X,10,\n")
with open(os.path.join(_td, "wcad_exemptions.csv"), "w", encoding="utf-8") as _fh:
    _fh.write("PropertyID,AdHocTaxYear,ExemptionStatusCode,ExemptionTypeDescription,DataDate\n64176,2026,A,Agriculture Use,07/30/2026 05:23:16 PM\n"
              "64180,2026,A,Homestead,07/30/2026 05:23:16 PM\n64180,2026,R,Disabled Veteran,07/30/2026 05:23:16 PM\n64181,2026,A,Exempt Property,07/30/2026 05:23:16 PM\n")
_w, _wm = _ti.read_wcad(_td)
check(_w["R005453"]["sa"] == "open-space" and _w["R005453"]["agu"] == 43813 and _w["R005453"]["agm"] == 1527191 and _w["R005453"]["cls"] == "D3"
      and _w["R005457"]["ex"] == ["HS"] and _w["R005458"]["tot"] and _wm["as_of"] == "2026-07-30",
      "Williamson: keyed by QuickRefID, the ag market value is market less assessed plus productivity, a removed exemption does not count, an exempt property is total")
_out = _ti.write("Fakeco", _w, _wm, _td)
_body = json.load(open(_out, encoding="utf-8"))
check(_body["_meta"]["open_space"] == 1 and _body["_meta"]["total_exempt"] == 1 and _body["_meta"]["homestead"] == 1 and "owner names" in _body["_meta"]["licence"]
      and not any(k for k in _body if k != "_meta" and any(w in json.dumps(_body[k]) for w in ("WADDEL", "OWNER"))),
      "the tax-roll file counts what it holds and names its licence; no owner name travels")
# the pass: stamps from the record at the parcel's rate; no export → left alone and said
_stamps = _tb.stamps_for({}, _w["R005453"], 2.0, "WCAD roll, file of 2026-07-30")
check(_stamps["parcel.special_appraisal"] == "open-space" and _stamps["parcel.exemptions"] == "AG" and _stamps["parcel.homestead"] is False
      and _stamps["parcel.tax_savings_est"] == round((1527191 - 43813) * 0.02) and _stamps["parcel.rollback_est"] == round((1527191 - 43813) * 0.02 * 3.3)
      and abs(_tb.ROLLBACK_FACTOR - 3.3) < 1e-9,
      "the saving is the value difference at the rate, the rollback three years of it with 5%, 10% and 15% interest (Tax Code 23.55)")
_s2 = _tb.stamps_for({}, _w["R005457"], None, "x")
# the roll's land value fills a county file that has none, never one that has; per-acre where both are known
_lr = _ti._rec("A1", 250000, 60000, 250000, 0, [])
check(_lr.get("land") == 60000 and "land" not in _ti._rec("A1", 1000, 0, 1000, 0, []), "the record keeps the export's land value, and nothing where the export prints none")
_ls = _tb.stamps_for({"parcel.gross_acres": 4.0}, _lr, None, "x")
check(_ls["parcel.land_value"] == 60000.0 and _ls["parcel.land_value_per_acre"] == 15000, "a parcel without a land value takes the roll's, and per acre is measured")
_ls2 = _tb.stamps_for({"parcel.land_value": 80000.0, "parcel.gross_acres": 4.0}, _lr, None, "x")
check("parcel.land_value" not in _ls2 and _ls2["parcel.land_value_per_acre"] == 20000, "the converter's land value stands; per acre is measured from it")
_ls3 = _tb.stamps_for({"parcel.land_value": 0, "parcel.gross_acres": 0}, _lr, None, "x")
check(_ls3["parcel.land_value"] == 60000.0 and "parcel.land_value_per_acre" not in _ls3, "a zero land value is none; no acres, no per-acre figure")
check("parcel.land_value" not in _tb.FIELDS, "the land value is not among the fields the pass drops before it stamps, so a re-run never erases the converter's")
check(_s2["parcel.exemptions"] == "HS" and _s2["parcel.homestead"] is True and _s2["parcel.special_appraisal"] == "none" and "parcel.rollback_est" not in _s2,
      "a homestead with no special appraisal: no rollback field, the homestead flag set")
check(_tb.run("Nowhere", cad_dir=_td)["status"] == "no_export", "a county without a district export is left as it is and the pass says so")
with open(os.path.join(_td, "Fakeco.json"), "w", encoding="utf-8") as _fh:
    json.dump({"R005453": {"parcel.in_city": "NONE", "parcel.school_district": "X ISD"}, "R005457": {}, "R999999": {}}, _fh)
_orig_rate = _tb.rate_for; _tb.rate_for = lambda county, city, isd: 2.5
try:
    _sum = _tb.run("Fakeco", cad_dir=_td)
finally:
    _tb.rate_for = _orig_rate
_after = json.load(open(os.path.join(_td, "Fakeco.json"), encoding="utf-8"))
check(_sum["status"] == "ok" and _sum["stamped"] == 2 and _sum["unmatched"] == 1 and _sum["open_space"] == 1 and _sum["homestead"] == 1
      and _after["R005453"]["parcel.rollback_est"] == round((1527191 - 43813) * 0.025 * 3.3) and "parcel.exemptions" not in _after["R999999"]
      and _after["R005457"]["parcel.taxroll_asof"] == "WCAD, file of 2026-07-30",
      "the pass stamps every parcel the export holds at the parcel's own rate and leaves the one it does not hold alone")
check(_tb.source_line({"district": "Ector County Appraisal District (spreadsheet roll)", "roll_year": "2026", "as_of": "2026-07-22"})
      == "spreadsheet roll, 2026 roll, file of 2026-07-22"
      and _tb.source_line({"district": "Harris Central Appraisal District (HCAD)", "roll_year": "2025", "as_of": "2026-09-06"})
      == "HCAD, 2025 roll, file of 2026-09-06"
      and " roll roll" not in _tb.source_line({"district": "X County Appraisal District (PACS export, fixed width)", "roll_year": "2026", "as_of": "2026-01-01"}),
      "the provenance a customer reads names the district's own file and its date, and never doubles a word")
_dl = _ti.district_label
check(_dl("Ector", "the appraisal district's spreadsheet roll") == "Ector County Appraisal District (spreadsheet roll)"
      and _dl("Harris", "Harris Central Appraisal District (HCAD)") == "Harris Central Appraisal District (HCAD)"
      and _dl("Travis", "the appraisal district's PACS export (fixed width)") == "Travis County Appraisal District (PACS export, fixed width)"
      and _dl("Travis", _dl("Travis", "the appraisal district's PACS export (fixed width)")) == _dl("Travis", "the appraisal district's PACS export (fixed width)"),
      "the district label is readable, leaves a district's own name alone, and is idempotent over its own output")
# the tax row
_row = _sl.tax_line({"parcel.county": "Nowhere", "parcel.exemptions": "AG", "parcel.special_appraisal": "open-space", "parcel.ag_use_value": 43813.0, "parcel.ag_market_value": 1527191.0,
                     "parcel.tax_savings_est": 29668, "parcel.rollback_est": 97904, "parcel.taxroll_asof": "WCAD roll, file of 2026-07-30"})
check("no exemptions on the account" in _row and "taxed on $43,813 productivity value against $1,527,191 market" in _row and "≈ $29,668/yr saved" in _row
      and "about $97,904 in rollback taxes" in _row and "Tax Code 23.55" in _row and "(WCAD roll, file of 2026-07-30)" in _row,
      "the tax row says the open-space appraisal, what it saves and what a change of use owes, and names the roll")
check("totally exempt" in _sl.tax_line({"parcel.county": "Nowhere", "parcel.exemptions": "TOT", "parcel.tax_exempt": True, "parcel.special_appraisal": "none"})
      and "residence homestead, over-65" in _sl.tax_line({"parcel.county": "Nowhere", "parcel.exemptions": "HS,OV65", "parcel.special_appraisal": "none"})
      and "no rollback" in _sl.tax_line({"parcel.county": "Nowhere", "parcel.exemptions": "", "parcel.special_appraisal": "none"})
      and _sl.tax_line({"parcel.county": "Nowhere"}) is None and all(f in _sl.SITE_FIELDS for f in _tb.FIELDS),
      "a total exemption, named exemptions and a measured none each read right; an unstamped parcel says nothing; the fields travel with the site document")
# the funnel
_pa = _cr.parse("land 50+ acres ag exempt"); _pn = _cr.parse("industrial site no ag exemption not a homestead"); _pr = _cr.parse("no rollback 20 acres")
check(_pa["special_appraisal"] == "open-space" and _pn["special_appraisal"] == "none" and _pn["homestead"] is False and _pr["special_appraisal"] == "none"
      and _cr.parse("homestead")["homestead"] is True and _cr.parse("40 acres")["special_appraisal"] is None
      and '"parcel.special_appraisal" = \'open-space\'' in _cr.where_sql(_pa) and 'coalesce("parcel.special_appraisal", \'none\') = \'none\'' in _cr.where_sql(_pn)
      and 'coalesce("parcel.homestead", false) = false' in _cr.where_sql(_pn) and any("unstamped parcels pass" in u for u in _pn["understood"]),
      "ag exempt, no ag exemption / no rollback and (not a) homestead are read, screened, and say where the roll is on hand")
# the readiness read
_rc = _rd.readiness(dict(_rd.DEMO, **{"parcel.exemptions": "AG", "parcel.special_appraisal": "open-space", "parcel.ag_use_value": 43813.0, "parcel.ag_market_value": 1527191.0,
                                        "parcel.rollback_est": 97904, "parcel.taxroll_asof": "WCAD roll"}), "industrial")["detail"]["commercial"]
check(any("under open-space (1-d-1) appraisal" in f for f in _rc["facts"]) and any("about $97,904 in rollback taxes" in e for e in _rc["estimates"]),
      "the commercial read states the open-space appraisal as a fact and the rollback as an estimate")
_rh = _rd.readiness(dict(_rd.DEMO, **{"parcel.exemptions": "HS", "parcel.homestead": True, "parcel.special_appraisal": "none", "parcel.taxroll_asof": "DCAD roll 2025"}), "industrial")["detail"]["commercial"]
_rx = _rd.readiness(dict(_rd.DEMO, **{"parcel.exemptions": "TOT", "parcel.tax_exempt": True, "parcel.special_appraisal": "none"}), "industrial")["detail"]["commercial"]
_r0 = _rd.readiness(dict(_rd.DEMO), "industrial")["detail"]["commercial"]
check(any("homestead exemption is on the account" in f for f in _rh["facts"]) and any("occupied home" in p for p in _rh["penalties"]) and _rh["score"] < _r0["score"]
      and any("totally exempt" in f for f in _rx["facts"]) and any("exempt entity" in c for c in _rx["confirm"]),
      "a homestead is a fact and a small penalty; a total exemption is a fact and a confirmation about the owner's power to sell")
_ic4 = __import__("intake_chain")
check("taxroll" in _ic4.PASSES and _ic4.ORDER.index("taxroll") == _ic4.ORDER.index("roll") + 1
      and _ic4.ORDER[-1] == "delinquency" and _ic4.PASSES["delinquency"][0] == "delinquency_bulk.py",
      "the taxroll pass is in the chain after the roll, and the delinquency pass — which reads the collector's file the taxroll pass does not — is last")


# ---- taxroll: the statewide sweep's readers — PACS tab and fixed width, the web export, the Property Data Export bundle,
# a parcel DBF, Tarrant's pipe file — each on a fixture, keyed by trial against the county's own keys
check(_ti.pacs_code("HSLOC") == "HS" and _ti.pacs_code("DVHS") == "DVT" and _ti.pacs_code("DV3") == "DV" and _ti.pacs_code("EX-XV") == "TOT"
      and _ti.pacs_code("EX366") == "TOT" and _ti.pacs_code("ABT-CITY") == "ABT" and _ti.pacs_code("O65LOC") == "OV65" and _ti.pacs_code("POL") == "PC" and _ti.pacs_code("") == "",
      "PACS exemption codes read into the vocabulary by name and by prefix")
_ck = _ti.choose_key([{"geo": "002 1069001", "prop": "000000100000"}, {"geo": "002 1069002", "prop": "000000100001"}], {"1069001", "1069002", "x"})
check(_ck == ("geo", "last", 2) and _ti.choose_key([{"id": "25392"}], {"R25392"}) == ("id", "R", 1) and _ti.choose_key([{"id": "7"}], {"nothing"})[2] == 0,
      "the key column and its form are chosen by hits: Grayson's last geo segment, Bastrop's R-prefixed parcel id")
# the tab flavour
with _zf.ZipFile(os.path.join(_tmp, "tab.zip"), "w") as _z:
    _z.writestr("externalnal.tab", "ACCOUNT\tGEO ACCOUNT NUM\tLAND PTD\tLAND MKT VALUE\tPROD LAND VAL\tLAND ASSESSED VALUE\tMKT VAL\tASSESSED VALUE\n"
                "R000000128\t126.0001.00010\tD1\t360120\t624\t624\t360120\t624\nR000000129\t126.0001.00060\tA1\t50000\t0\t50000\t250000\t250000\n")
    _z.writestr("externalexemptions.tab", "ACCOUNT\tGEO ACCOUNT\tEXEMPT CD\tEXEMPT CD DESC\tJURISDICTION\tTAX DIST EXEMPT VAL\nR000000129\t126.0001.00060\tHSLOC\tHomestead Local Option\t126\t33000\nR000000129\t126.0001.00060\tDVHS\t100% DV\t126\t1\n")
_r, _m = _ti.read_pacs(os.path.join(_tmp, "tab.zip"), {"126.0001.00010", "126.0001.00060"})
check(_m["key_column"] == "GEO ACCOUNT NUM (raw)" and _r["126.0001.00010"]["sa"] == "open-space" and _r["126.0001.00010"]["agu"] == 624 and _r["126.0001.00010"]["agm"] == 360120
      and _r["126.0001.00060"]["ex"] == ["DVT", "HS"] and _r["126.0001.00060"]["sa"] == "none" and _ti.sniff(os.path.join(_tmp, "tab.zip")) == "pacs",
      "the PACS tab export: keyed by the geo account, the productivity value makes open-space, the exemption rows join by account")
# the fixed-width flavour: a record built from the layout itself
_lay = _ti.load_layout(); _sl = _ti._fixed_slices(_lay)
def _fixed_line(vals):
    line = [" "] * _lay["record_length"]
    for f, v in vals.items():
        a, b = _sl[f]; s = str(v).rjust(b - a, "0") if str(v).isdigit() else str(v).ljust(b - a)
        line[a:b] = list(s[:b - a])
    return "".join(line) + "\r\n"
_rec1 = _fixed_line({"prop_id": 12, "prop_type_cd": "R", "prop_val_yr": 2026, "geo_id": "99.0001.0000.0005", "land_non_hstd_val": 0, "ag_use_val": 1674, "ag_market": 365096,
                     "appraised_val": 626167, "assessed_val": 262745, "hs_exempt": "T", "ov65_exempt": "F", "ex_exempt": "F", "land_state_cd": "E1", "market_value": 626167})
_rec2 = _fixed_line({"prop_id": 13, "prop_type_cd": "P", "prop_val_yr": 2026, "geo_id": "BPP-1", "appraised_val": 5000, "assessed_val": 5000, "hs_exempt": "F"})
_rec3 = _fixed_line({"prop_id": 14, "prop_type_cd": "R", "prop_val_yr": 2026, "geo_id": "99.0001.0000.0006", "appraised_val": 100000, "assessed_val": 100000, "hs_exempt": "F", "ex_xv_exempt": "T", "land_state_cd": "X"})
with _zf.ZipFile(os.path.join(_tmp, "fixed.zip"), "w") as _z:
    _z.writestr("2026-07-17_000001_APPRAISAL_INFO.TXT", _rec1 + _rec2 + _rec3)
_r, _m = _ti.read_pacs_fixed(os.path.join(_tmp, "fixed.zip"), {"99.0001.0000.0005", "99.0001.0000.0006"})
check(_m["accounts"] == 2 and _m["roll_year"] == "2026" and _r["99.0001.0000.0005"]["ex"] == ["AG", "HS"] and _r["99.0001.0000.0005"]["agu"] == 1674 and _r["99.0001.0000.0005"]["agm"] == 365096
      and _r["99.0001.0000.0005"]["mkt"] == 626167 and _r["99.0001.0000.0006"]["tot"] and "TOT" in _r["99.0001.0000.0006"]["ex"] and "BPP-1" not in _r
      and _ti.sniff(os.path.join(_tmp, "fixed.zip")) == "pacs_fixed",
      "the fixed-width export: fields cut at the layout's positions, personal property left out, the EX-X? flags a total exemption")
with _zf.ZipFile(os.path.join(_tmp, "notfixed.zip"), "w") as _z:
    _z.writestr("APPRAISAL_INFO.TXT", "x" * 3000 + "\n")
try:
    _ti.read_pacs_fixed(os.path.join(_tmp, "notfixed.zip"), set()); _refused = False
except SystemExit as e:
    _refused = "does not read as layout" in str(e)
check(_refused, "a file that is not in the layout is refused, not cut into nonsense")
# the web export
with _zf.ZipFile(os.path.join(_tmp, "web.zip"), "w") as _z:
    _z.writestr("export_webprop.txt", "webprop_id,webprop_geoid,webprop_exempt,webprop_hscode,webprop_dvcode,webprop_lndmkt,webprop_prd,webprop_prdmkt,webprop_mkt,webprop_ptdlnd\n"
                "R000000026,10800.000.0013.0,,,0,0,1530,266090,297920,D1\nR000000027,10800.000.0014.0,J,S,4,50000,0,0,300000,A1\nP000000028,BPP,,,0,0,0,0,10,L1\n")
_r, _m = _ti.read_webprop(os.path.join(_tmp, "web.zip"), {"10800.000.0013.0", "10800.000.0014.0"})
check(_m["accounts"] == 2 and _r["10800.000.0013.0"]["sa"] == "open-space" and _r["10800.000.0013.0"]["agu"] == 1530 and _r["10800.000.0013.0"]["agm"] == 266090
      and _r["10800.000.0014.0"]["ex"] == ["DV", "HS", "TOT"] and _r["10800.000.0014.0"]["tot"] and _ti.sniff(os.path.join(_tmp, "web.zip")) == "webprop",
      "the web export: productivity and its market value, the homestead code, the veteran band and the total-exemption letter")
# the Property Data Export bundle, split one table per zip, without an exemptions table
_pz = os.path.join(_tmp, "pde_parts.zip")
with _zf.ZipFile(_pz, "w") as _outer:
    for name, body in (("Property Data Export - Property.zip", "RecordType,PropertyID,QuickRefID,PropertyNumber,CurrMarketValue,CurrAssessedValue,CurrLandValue,CurrAgValue\n1,1,R1,7800-02-003-0100-907,500000,120000,400000,20000\n1,2,R2,7800-02-005-0050-907,300000,300000,100000,0\n"),
                       ("Property Data Export - Land.zip", "RecordType,PropertyID,StateCode,AgFlag\n3,1,D1,Y\n3,2,A1,\n")):
        _b = _io.BytesIO()
        with _zf.ZipFile(_b, "w") as _inner:
            _inner.writestr("PropertyDataExport1.txt", body)
        _outer.writestr(name, _b.getvalue())
_p = _ti.unnest(_pz, _tmp)
_r, _m = _ti.read_pde(_p, {"7800-02-003-0100-907", "7800-02-005-0050-907"})
check(_p != _pz and _m["key_column"] == "PropertyNumber (raw)" and _m["exemptions_table"] is False and _r["7800-02-003-0100-907"]["ex"] is None
      and _r["7800-02-003-0100-907"]["sa"] == "open-space" and _r["7800-02-003-0100-907"]["agm"] == 400000 and _r["7800-02-005-0050-907"]["ex"] is None and _r["7800-02-005-0050-907"]["sa"] == "none",
      "a bundle split across zips is combined; without an exemptions table the exemptions are unknown, not none, and the ag value still makes open-space")
_sx = _tb.stamps_for({}, _r["7800-02-003-0100-907"], 2.0, "x")
check("parcel.exemptions" not in _sx and "parcel.homestead" not in _sx and _sx["parcel.special_appraisal"] == "open-space" and _sx["parcel.rollback_est"] == round((400000 - 20000) * 0.02 * 3.3),
      "the pass leaves the exemption fields off a parcel whose export names none, and still estimates the rollback")
# Tarrant's pipe files
_td2 = _tf.mkdtemp()
with _zf.ZipFile(os.path.join(_td2, "PropertyData_2025_Certified_.ZIP"), "w") as _z:
    _z.writestr("PropertyData_2025.txt", "RP|Appraisal_Year|Account_Num|GIS_Link|State_Use_Code|Land_Value|Total_Value|Ag_Acres|Ag_Value\nR|2025|1|14437-2-1|A|100000|400000|0|0\nC|2025|2|14437-2-2|C1|450000|450000|0|0\nR|2025|3|14437-2-3|D1|900000|900000|80|4000\nM|2025|4|14437-2-4|G|0|10|0|0\n")
with _zf.ZipFile(os.path.join(_td2, "PropertyData_Exemptions_2025_Certified_.ZIP"), "w") as _z:
    _z.writestr("PropertyData_Exemptions_2025.txt", "TaxYear|Account_Num|GIS_Link|Exemption|ExemptionPct\n2025|1|14437-2-1|HOMESTEAD GENERAL 11.13(b)|100\n2025|1|14437-2-1|Homestead Application|\n2025|2|14437-2-2|PUBLIC PROPERTY 11.11|100\n2025|3|14437-2-3|AGRICULTURAL 1D1 23.51|100\n")
_r, _m = _ti.read_tad(_td2)
check(_m["accounts"] == 3 and _r["14437-2-1"]["ex"] == ["HS"] and _r["14437-2-2"]["tot"] and _r["14437-2-3"]["sa"] == "open-space" and _r["14437-2-3"]["agu"] == 4000 and _r["14437-2-3"]["agm"] == 900000
      and "14437-2-4" not in _r and _ti.tad_code("Homestead Application") is None,
      "Tarrant: real and commercial accounts keyed by the GIS link, exemptions named as the district names them, bookkeeping rows ignored, minerals left out")


if _fails:
    print(f"{len(_fails)} FAILED")
    sys.exit(1)

# --- the printed certified-roll report (Grimes) and the headerless 262-field CSV (Garza)
import csv as _csv
_gd = _tf.mkdtemp()
_rep = _os3.path.join(_gd, "2025 Certified Roll.txt")
def _blk(pid, geo, sptb, exl, vl):
    """A report block laid out at the real report's columns: the exemptions column at 67, the values column at 83."""
    left = [f"PID: {pid}  (O0000001)        SOME SUBDIVISION, LOT 1,", f"{geo:<31}ACRES 3.00", "LOCAL ID:", "OWNER NAME NEVER READ          SITUS: 1 SOME RD", f"                               LAND SPTB: {sptb}", "", "", ""]
    ex = list(exl) + [""] * (8 - len(exl))
    return "\n".join(l[:67].ljust(67) + e[:16].ljust(16) + v for l, e, v in zip(left, ex, vl)) + "\n" + "-" * 132
_hs = _blk("R1", "4580-007-0840", "A1", ["HS  $         0", "TOT $         0", "", "HS  $   140,000", "TOT $   140,000"],
           ["LANDHS   $    62,460", "LANDNHS  $         0", "IMPHS    $   112,060", "IMPNHS   $         0", "AGUSE    $         0", "AGMKT    $         0", "ASSESSED $   174,520 GGR - GRIMES COUNTY", "TAXABLE  $   174,520"])
_ag = _blk("R2", "407-000-0202", "D1", ["", "", "", "", ""],
           ["LANDHS   $         0", "LANDNHS  $         0", "IMPHS    $         0", "IMPNHS   $         0", "AGUSE    $    27,300", "AGMKT    $ 2,492,670", "ASSESSED $    27,300 GGR - GRIMES COUNTY", "TAXABLE  $    27,300"])
_dv = _blk("R3", "4540-000-0073", "C1", ["DV4 $    12,000", "TOT $    12,000", "", "OA  $    60,000", "CBL $         0"],
           ["LANDNHS  $    34,500", "ASSESSED $    34,500 FDI - GRIMES ESD #1", "TAXABLE  $    22,500", "", "", "", "", ""])
with open(_rep, "w", encoding="latin-1") as _fh:
    _fh.write("-" * 132 + "\nGRIMESCAD\n2025 CERTIFIED APPRAISAL ROLL PUBLIC VERSION\n" + "-" * 132 + "\n\n    OWNER NAME AND ADDRESS            PROPERTY DESCRIPTION         EXEMPTIONS                    VALUES\n\n" + "\n".join([_hs, _ag, _dv]) + "\n")
_rr, _rm = _ti.read_pacs_report(_rep, {"4580-007-0840", "407-000-0202", "4540-000-0073", "1-000-0010"})
check(_rm["accounts"] == 3 and _rm["roll_year"] == "2025" and _rm["key_column"].startswith("geo_id"), "the certified-roll report reads one block per PID and keys on the geo id below it")
check(_rr["4580-007-0840"]["ex"] == ["HS"] and _rr["4580-007-0840"]["mkt"] == 174520 and _rr["4580-007-0840"]["sa"] == "none",
      "a homestead counts where a unit applied an amount (the ISD's $140,000), the county's $0 line and the TOT total are not exemptions")
check(_rr["407-000-0202"]["sa"] == "open-space" and _rr["407-000-0202"]["agu"] == 27300 and _rr["407-000-0202"]["agm"] == 2492670 and _rr["407-000-0202"]["mkt"] == 2492670,
      "D1 land with AGUSE and AGMKT reads as open-space with the productivity and market values")
check(_rr["4540-000-0073"]["ex"] == ["DV", "OV65"] and not _rr["4540-000-0073"]["tot"], "DV4 reads as a veteran exemption, OA as over-65; the cap line is ignored")
check("OWNER NAME NEVER READ" not in json.dumps(_rr), "the report's owner column never reaches the record")
_csvp = _os3.path.join(_gd, "A085.csv")
def _row262(geo, ptype, cls, agmkt, aguse, land, mkt, assessed):
    r = [" "] * 262; r[0] = "20260720135004"; r[1] = "A085"; r[2] = "2026"; r[9] = geo; r[12] = ptype; r[18] = cls
    r[67] = "OWNER NEVER READ"; r[183] = agmkt; r[184] = aguse; r[202] = land; r[205] = mkt; r[211] = assessed
    return r
with open(_csvp, "w", encoding="latin-1", newline="") as _fh:
    _w = _csv.writer(_fh, quoting=_csv.QUOTE_ALL)
    _w.writerow(_row262("001-0279-1269-001-00-00", "REAL", "D1", "38730", "6638", "38730", "38730", "6638"))
    _w.writerow(_row262("001-0308-1267-015-00-00", "REAL", "A1", "0", "0", "825", "45479", "41529"))
    _w.writerow(_row262("001-0279-1269-000-00-00", "REAL", "XV", "0", "0", "23650", "23650", "0"))
    _w.writerow(_row262("001-9999-0000-000-00-00", "MINR", "G1", "0", "0", "0", "5000", "5000"))
    _w.writerow(["short", "row"])
_cr_, _cm = _ti.read_pacs_csv(_csvp, {"001-0279-1269-001-00-00", "001-0308-1267-015-00-00", "001-0279-1269-000-00-00", "002-0000-0000-000-00-00"})
check(_cm["accounts"] == 3 and _cm["exemptions_table"] is False and _cm["roll_year"] == "2026", "the 262-field CSV reads the real accounts, skips minerals and short rows, and says it names no exemptions")
check(_cr_["001-0279-1269-001-00-00"]["sa"] == "open-space" and _cr_["001-0279-1269-001-00-00"]["agu"] == 6638 and _cr_["001-0279-1269-001-00-00"]["agm"] == 38730 and _cr_["001-0279-1269-001-00-00"]["ex"] is None,
      "a D1 row reads as open-space from its productivity values with exemptions unknown, not none")
check(_cr_["001-0279-1269-000-00-00"]["tot"] and _cr_["001-0308-1267-015-00-00"]["mkt"] == 45479 and "OWNER NEVER READ" not in json.dumps(_cr_), "an XV class is totally exempt; market reads from field 205; the owner column is never read")
check("pacs_report" in _ti.KEYED and "pacs_csv" in _ti.KEYED, "both readers take the county's keys in the sweep")

# ---- tax-account identity: the rows of a roll export are not accounts ----------
# Every case below is a SHAPE the districts' real exports contain, written as a
# concept rather than as an account number: nothing here names a parcel that
# must exist, so the suite cannot be satisfied by a hard-coded exception.
_NAL_HDR = ("ACCOUNT\tGEO ACCOUNT NUM\tLAND PTD\tLAND MKT VALUE\tPROD LAND VAL\tLAND ASSESSED VALUE\t"
            "MKT VAL\tASSESSED VALUE\tYEAR_BUILT\tAGENT NAME\n")

def _nal(rows, exrows=(), name="roll.zip"):
    """A PACS tab export holding exactly these rows."""
    path = os.path.join(_tmp, name)
    with _zf.ZipFile(path, "w") as z:
        z.writestr("externalnal.tab", _NAL_HDR + "".join("\t".join(str(c) for c in r) + "\n" for r in rows))
        if exrows:
            z.writestr("externalexemptions.tab",
                       "ACCOUNT\tGEO ACCOUNT\tEXEMPT CD\tEXEMPT CD DESC\tJURISDICTION\tTAX DIST EXEMPT VAL\n"
                       + "".join("\t".join(str(c) for c in r) + "\n" for r in exrows))
    return path

def _row(acct, geo, mkt, cls="A1", land=None, prod=0, landass=None, ass=None, yr="1998", agent="AGENT A"):
    land = mkt if land is None else land
    landass = land if landass is None else landass
    return [acct, geo, cls, land, prod, landass, mkt, mkt if ass is None else ass, yr, agent]

# 1. rows that are truly identical: one account, one record, nothing lost but the repeat
_r, _m = _ti.read_pacs(_nal([_row("R1", "G-1", 100000), _row("R1", "G-1", 100000)], name="dup_exact.zip"), {"G-1"})
_l = _m["ledger"]
check(len(_r) == 1 and _r["G-1"]["mkt"] == 100000 and _r["G-1"].get("note") is None
      and _l["keyed_rows"] == 2 and _l["rows_merged_into_a_record"] == 1 and _l["records"] == 1
      and _l["records_with_disputed_fields"] == 0,
      "two byte-identical source rows are one account said twice: one record, the repeat counted, nothing disputed")

# 2. the join fan-out: one account, several buildings. The money must be counted ONCE.
_r, _m = _ti.read_pacs(_nal([_row("R1", "G-1", 500000, yr="1998"), _row("R1", "G-1", 500000, yr="2011"),
                             _row("R2", "G-2", 250000)], name="dup_bld.zip"), {"G-1", "G-2"})
check(len(_r) == 2 and _r["G-1"]["mkt"] == 500000 and sum(v["mkt"] for v in _r.values()) == 750000
      and _m["ledger"]["rows_merged_into_a_record"] == 1,
      "an account joined to two buildings is ONE account at its own value — summing the rows would price the property twice")

# 3. conflicting money on one account: the winner is nobody, and the record says so
_r, _m = _ti.read_pacs(_nal([_row("R1", "G-1", 209383), _row("R1", "G-1", 78467)], name="dup_money.zip"), {"G-1"})
check("mkt" not in _r["G-1"] and _r["G-1"]["note"] and _m["ledger"]["records_with_disputed_fields"] == 1
      and _r["G-1"]["acct"] == "R1",
      "two rows for one account that disagree about market value leave it unknown, not set to whichever loaded last")

# 4. conflicting exemption/ag facts: unknown, never a union nobody published
_r, _m = _ti.read_pacs(_nal([_row("R1", "G-1", 300000, cls="D1", prod=600, landass=600, ass=600),
                             _row("R1", "G-1", 300000, cls="A1")], name="dup_ag.zip"),
                       {"G-1"})
check(_r["G-1"].get("sa") is None and _r["G-1"].get("cls") is None and _r["G-1"]["note"],
      "rows that disagree whether the land is appraised at productivity value leave the special appraisal UNKNOWN")
_r2, _ = _ti.read_pacs(_nal([_row("R1", "G-1", 100000), _row("R1", "G-1", 100000)],
                            [["R1", "G-1", "HS", "Homestead", "126", "33000"]], name="dup_ex_same.zip"), {"G-1"})
check(_r2["G-1"]["ex"] == ["HS"], "...while rows that agree keep what they agree on")

# 5. several DISTINCT accounts on one parcel key: kept, counted, never summed
_r, _m = _ti.read_pacs(_nal([_row("R1", "G-1", 400000), _row("R2", "G-1", 400000), _row("R3", "G-2", 90000)],
                            name="cotenancy.zip"), {"G-1", "G-2"})
check(_r["G-1"]["accounts"] == 2 and _r["G-1"]["acct"] == ["R1", "R2"] and _r["G-1"]["mkt"] == 400000
      and _m["ledger"]["keys_with_several_accounts"] == 1,
      "two district accounts on one parcel key are both recorded and the value is stated ONCE — co-tenancy is not two properties")
_r, _ = _ti.read_pacs(_nal([_row("R1", "G-1", 400000), _row("R2", "G-1", 111111)], name="cotenancy_diff.zip"), {"G-1"})
check("mkt" not in _r["G-1"] and _r["G-1"]["accounts"] == 2 and "disagree" in _r["G-1"]["note"],
      "...and where those accounts disagree the figure is unknown rather than one of them")

# 6. row order cannot change the answer
_a, _ = _ti.read_pacs(_nal([_row("R1", "G-1", 5), _row("R2", "G-1", 7), _row("R3", "G-2", 9)], name="ord1.zip"), {"G-1", "G-2"})
_b, _ = _ti.read_pacs(_nal([_row("R3", "G-2", 9), _row("R2", "G-1", 7), _row("R1", "G-1", 5)], name="ord2.zip"), {"G-1", "G-2"})
check(_a == _b, "the same export in a different row order produces the same records, byte for byte")

# 7. a row with no id is not keyed, and the ledger says why rather than losing it
_r, _m = _ti.read_pacs(_nal([_row("R1", "G-1", 10), _row("R2", "", 20)], name="blank.zip"), {"G-1"})
_l = _m["ledger"]
check(len(_r) == 1 and _l["rows_not_keyed"] == 1 and _l["why_not_keyed"]
      and _l["source_rows"] == _l["keyed_rows"] + _l["rows_not_keyed"],
      "a row carrying no id is counted as not keyed, with the reason, instead of vanishing")

# 8. the books balance, and the meta reports RECORDS rather than the rows it dropped
_r, _m = _ti.read_pacs(_nal([_row("R1", "G-1", 10), _row("R1", "G-1", 10), _row("R2", "G-2", 20), _row("R3", "", 30)],
                            name="ledger.zip"), {"G-1", "G-2"})
_l = _m["ledger"]
check(_m["accounts"] == len(_r) == 2 and _l["source_rows"] == 4 and _l["keyed_rows"] == 3 and _l["rows_not_keyed"] == 1
      and _l["rows_merged_into_a_record"] + _l["records"] == _l["keyed_rows"],
      "the ledger balances both equations and meta.accounts counts records kept, not source rows seen")

# 9. an unbalanced accumulator must RAISE rather than publish a number it cannot justify
_bad = _ti.Roll(); _bad.add("K", {"mkt": 1}, "R1"); _bad.rows = 99   # a row counted but never grouped
try:
    _bad.finish(); _raised = False
except ValueError:
    _raised = True
check(_raised, "books that do not balance stop the import instead of being written out")

# 10. a scratch import leaves no trace in the production ledger
_scratch = os.path.join(_tmp, "scratchcad"); os.makedirs(_scratch, exist_ok=True)
_before = os.path.exists(os.path.join(_ti.CAD, "taxroll_ledger.json")) and open(os.path.join(_ti.CAD, "taxroll_ledger.json"), encoding="utf-8").read()
_ti.write("Fixtureville", _r, _m, cad_dir=_scratch)
_after_l = os.path.exists(os.path.join(_ti.CAD, "taxroll_ledger.json")) and open(os.path.join(_ti.CAD, "taxroll_ledger.json"), encoding="utf-8").read()
check(os.path.exists(os.path.join(_scratch, "taxroll_ledger.json")) and _before == _after_l
      and "Fixtureville" not in (_after_l or ""),
      "an import into a scratch directory writes its ledger there and never into the production one")

# 11. downstream: an unknown field is not stamped as a measured "no"
import sitelines as _sitelines
_amb = {"sa": "none", "ex": [], "note": "the district's own rows for this account disagree"}
_st = _tb.stamps_for({}, _amb, 2.5, "X roll")
_unknown = _tb.stamps_for({}, {"ex": [], "note": "n"}, 2.5, "X roll")
check(_st["parcel.special_appraisal"] == "none" and "parcel.taxroll_note" in _st
      and "parcel.special_appraisal" not in _unknown and "parcel.tax_exempt" not in _unknown
      and "parcel.taxroll_note" in _unknown,
      "a record that cannot say whether the land is open-space leaves the field unstamped — absent is not 'none'")
check("disagree" in (_sitelines.exemption_clause({"parcel.exemptions": "", "parcel.taxroll_note": "the district's own rows for this account disagree"}) or ""),
      "and the reason reaches the reader on the tax row rather than showing as a silent gap")

# 12. no reader still ends in a bare overwrite
import re as _re
_src = open(_ti.__file__, encoding="utf-8").read()
check(_src.count("roll.finish()") == len(_ti.READERS) and not _re.search(r"^\s+out\[\w+\] = _rec\(", _src, _re.M),
      f"every one of the {len(_ti.READERS)} readers accounts for its rows; none assigns a record straight into a dict")

# 13. the bytes an artifact was built from are identified before they are deleted
import taxroll_sweep as _tsw
_fp_dir = os.path.join(_tmp, "fingerprint"); os.makedirs(_fp_dir, exist_ok=True)
_fp_a = os.path.join(_fp_dir, "roll.txt"); open(_fp_a, "wb").write(b"one roll of bytes")
_fp1 = _tsw.fingerprint(_fp_a)
open(_fp_a, "wb").write(b"one roll of bytes, corrected in place")   # same name, same "as of"
_fp2 = _tsw.fingerprint(_fp_a)
check(_fp1["source_sha256"] != _fp2["source_sha256"] and _fp1["source_bytes"] == 17
      and len(_fp1["source_sha256"]) == 64,
      "a district that corrects a file in place without renaming it changes the digest, which a "
      "filename and a printed roll date could not have told apart")
_fp_m1 = _tsw.fingerprint(_fp_dir)
open(os.path.join(_fp_dir, "exemptions.txt"), "wb").write(b"a second member")
_fp_m2 = _tsw.fingerprint(_fp_dir)
check(_fp_m1["source_sha256"] != _fp_m2["source_sha256"] and _fp_m2["source_name"] == "2 file(s)"
      and len(_fp_m2["source_files"]) == 2 and _tsw.fingerprint(os.path.join(_fp_dir, "nope")) == {},
      "a district delivered as several files is one manifest digest; adding a member changes it")

# 14. the coverage registry never reports an absence as a measurement
import taxroll_audit as _tau
_tau_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "taxroll_audit.py"), encoding="utf-8").read()
check("never attempted" in _tau_src and "no appraisal district site located" in _tau_src
      and _tau_src.count('r["blocker"] = str(sw.get("why") or "the download failed")') == 1,
      "a county whose export was never located is reported as never attempted; only a county that was "
      "actually asked for a file can be reported as a failed download")
check('"district_accounts": (None if bare == len(roll) else len(accts))' in _tau_src
      and "never as zero" in _tau_src,
      "a district whose export carries no account identifier reports 'not carried', never zero — "
      "zero would assert a count nobody made")

# 15. the price card withholds a roll figure out loud rather than dropping it silently
import values as _val
_wh_note = ("the district's own rows for this account disagree; what they disagree on is left unknown "
            "rather than taken from whichever loaded last")
_wh = _val.ledger({"parcel.gross_acres": 100, "parcel.special_appraisal": "open-space",
                   "parcel.taxroll_note": _wh_note}, None, {"acres": 100}, None)
_wh_facts = _val.facts(_wh)
_wh_ok = _val.ledger({"parcel.gross_acres": 100, "parcel.land_value": 250000,
                      "parcel.special_appraisal": "none"}, None, {"acres": 100}, None)
check(len(_wh["withheld"]) == 2 and all("disagree" in w["why"] for w in _wh["withheld"])
      and sum(1 for f in _wh_facts if f.startswith("withheld:")) == 2
      and not any(e["label"].startswith("Assessed land") and e["value"] == 0 for e in _wh["entries"])
      and _wh_ok["withheld"] == [],
      "a roll value the district can no longer state is named as withheld WITH its reason on the price "
      "card, never rendered as zero and never just missing; an unambiguous parcel withholds nothing")

# 16. the multi-account verifier can actually fail, and separates "confirmed
#     withheld" from "cannot be told from the artifact"
_ai_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "taxroll_audit.py"), encoding="utf-8").read()
check("withheld_confirmed" in _ai_src and "inconclusive" in _ai_src and "no_control" in _ai_src
      and "0 < n < 0.99 * total" in _ai_src,
      "a disputed record is checked against undisputed neighbours OF THE SAME CLASS in the SAME county; "
      "one that dropped only a field the district publishes inconsistently is reported as inconclusive, "
      "not as a pass — an unverifiable claim is not a passing one")

# 17. the tax collector's file on the parcel: what may be stamped and what may not
print("delinquency on the parcel")
_sl17 = sys.modules["sitelines"]   # by name: the taxroll block above rebinds _sl to a dict of layout slices
import delinquency_bulk as _dq
_dq_asof = "Somewhere County Tax Assessor-Collector, delinquent tax file, file of 2026-09-08"
_dq_d = _dq.stamps_for({"status": "DELINQUENT", "tax_delinquent": True, "oldest_delinquent_year": 2019,
                        "newest_delinquent_year": 2025, "delinquent_year_count": 7, "total_base_tax_due": "1234.56",
                        "total_amount_due": None, "has_tax_suit": False, "tax_suit_evidence": "UNKNOWN",
                        "match_confidence": "EXACT"}, _dq_asof)
check(_dq_d["parcel.tax_delinquent"] is True and _dq_d["parcel.tax_delinquent_years"] == "2019–2025"
      and _dq_d["parcel.tax_delinquent_base_due"] == 1234.56 and "parcel.tax_delinquent_total_due" not in _dq_d
      and "parcel.tax_suit" not in _dq_d,
      "a delinquent parcel carries the collector's base figure; a total the collector does not publish is absent, not $0")
_dq_f = _dq.stamps_for({"status": "DEFERRED", "tax_delinquent": False, "has_deferred_tax": True,
                        "oldest_delinquent_year": 2021, "newest_delinquent_year": 2021, "delinquent_year_count": 1}, _dq_asof)
check(_dq_f["parcel.tax_deferred"] is True and "parcel.tax_delinquent" not in _dq_f
      and _dq_f["parcel.tax_delinquent_years"] == "2021",
      "a deferred-only parcel is DEFERRED and never carries tax_delinquent=False — the field is only ever True")
check(_dq.stamps_for({"status": "UNKNOWN", "tax_delinquent": False}, _dq_asof) == {}
      and _dq.stamps_for({"status": "PAID"}, _dq_asof) == {}
      and _dq.stamps_for({"status": "NO_DELINQUENCY_FOUND"}, _dq_asof) == {},
      "UNKNOWN, PAID and NO_DELINQUENCY_FOUND stamp nothing: absence is never a measurement")
_dq_dir = os.path.join(_tmp, "dqcad"); os.makedirs(_dq_dir, exist_ok=True)
_cadio.write(os.path.join(_dq_dir, "Somewhere.json"), {"A1": {"parcel.county": "Somewhere"}, "B2": {"parcel.county": "Somewhere"},
                                                        "C3": {"parcel.county": "Somewhere"}})
json.dump({"_meta": {"county": "Somewhere", "source_date": "2026-09-08"},
           "parcels": {"A1": {"status": "DELINQUENT", "tax_delinquent": True, "oldest_delinquent_year": 2024,
                              "newest_delinquent_year": 2025, "delinquent_year_count": 2, "total_base_tax_due": "10.00",
                              "match_confidence": "EXACT"},
                       "Z9": {"status": "DELINQUENT", "tax_delinquent": True, "total_base_tax_due": "5.00"}}},
          open(os.path.join(_dq_dir, "Somewhere.delinquency.json"), "w"))
_dq_s = _dq.run("Somewhere", cad_dir=_dq_dir)
_dq_after, _ = _cadio.read_lite(os.path.join(_dq_dir, "Somewhere.json"), tuple(_dq.FIELDS))
check(_dq_s["delinquent"] == 1 and _dq_s["checked_not_named"] == 2 and _dq_s["named_but_not_in_county_file"] == 1
      and _dq_after["A1"]["parcel.tax_delinquent"] is True and _dq_after["A1"]["parcel.tax_delinquency_checked"]
      and "parcel.tax_delinquent" not in _dq_after["B2"] and _dq_after["B2"]["parcel.tax_delinquency_checked"]
      and "parcel.tax_delinquency_status" not in _dq_after["C3"],
      "the named parcel is stamped in full, the unnamed ones only as checked, and an account the county file lacks is counted")
_dq.checkable = lambda county: {"A1", "B2"}          # a crosswalk that never reached C3
_dq_s2 = _dq.run("Somewhere", cad_dir=_dq_dir)
_dq_after2, _ = _cadio.read_lite(os.path.join(_dq_dir, "Somewhere.json"), tuple(_dq.FIELDS))
check(_dq_s2["checked_not_named"] == 1 and _dq_s2["not_reachable_by_the_source"] == 1
      and "parcel.tax_delinquency_checked" not in _dq_after2["C3"] and _dq_after2["B2"]["parcel.tax_delinquency_checked"],
      "where a crosswalk was the bridge, only the parcels it reaches are stamped as checked — the rest were never looked up")
_dq_line = _sl17.delinquency_clause({"parcel.tax_delinquency_status": "DELINQUENT", "parcel.tax_delinquent_year_count": 7,
                                   "parcel.tax_delinquent_years": "2019–2025", "parcel.tax_delinquent_base_due": 1234.56,
                                   "parcel.tax_delinquency_asof": _dq_asof})
check("delinquent property taxes" in _dq_line and "7 tax years (2019–2025)" in _dq_line and "$1,235 base tax due" in _dq_line
      and "not stated in the file" in _dq_line and _dq_asof in _dq_line,
      "the tax line names the years, the base figure, that fees are not stated, and whose file said so")
_dq_none = _sl17.delinquency_clause({"parcel.tax_delinquency_checked": _dq_asof})
check("no delinquent record on " + _dq_asof in _dq_none and "not a statement that taxes are current" in _dq_none
      and _sl17.delinquency_clause({}) is None,
      "an unnamed parcel says which file did not name it and that this is not 'taxes are current'; an unchecked parcel says nothing")
check("no delinquent record" in _sl17.tax_line({"parcel.county": "Nowhere", "parcel.exemptions": "", "parcel.special_appraisal": "none",
                                               "parcel.tax_delinquency_checked": _dq_asof}),
      "the delinquency clause rides on the tax line beside the exemption clause")
_dq_only = _sl17.tax_line({"parcel.tax_delinquency_status": "DELINQUENT", "parcel.tax_delinquent_year_count": 1,
                           "parcel.tax_delinquent_years": "2025", "parcel.tax_delinquency_asof": _dq_asof})
check(_dq_only is not None and _dq_only.startswith("delinquent property taxes") and _sl17.tax_line({}) is None,
      "a delinquent parcel in a county with no rate table and no roll still gets a tax line — the collector's clause alone; a parcel with nothing gets none")
_bi17 = _mod("build_index")
check(_bi17.kind("parcel.tax_delinquent_years") == "string" and _bi17.kind("parcel.tax_delinquent_year_count") == "double"
      and _bi17.kind("parcel.tax_delinquent") == "bool" and _bi17.kind("parcel.tax_delinquent_base_due") == "double",
      "the index keeps the year RANGE as text — the _years suffix rule was nulling '2024–2025' — and types the count, flag and amount")

# the tax-sale list's artifact, merged over the roll's stamps
_sa = "Linebarger Goggan Blair & Sampson, LLP tax-sale list (taxsales.lgbs.com) for Somewhere County taxing units, read 2026-09-14"
_ms = _dq.merge_sale({}, {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "scheduled for tax sale on 2026-10-06", "has_tax_suit": True,
                          "tax_suit_evidence": "TAX_SUIT_CONFIRMED", "match_confidence": "EXACT"}, _sa)
check(_ms["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SALE" and _ms["parcel.tax_delinquent"] is True and _ms["parcel.tax_delinquency_asof"] == _sa
      and _ms["parcel.tax_sale_stage"] == "scheduled for tax sale on 2026-10-06" and _ms["parcel.tax_sale_asof"] == _sa
      and _ms["parcel.tax_suit"] is True and _ms["parcel.tax_delinquency_match"] == "EXACT"
      and "parcel.tax_delinquency_checked" not in _ms and "parcel.tax_delinquent_base_due" not in _ms,
      "a parcel only the sale list names gets the listing's standing, stage, suit and match with the list as its as-of — never a checked stamp, never a figure")
_mr = _dq.merge_sale({"parcel.tax_delinquency_status": "DELINQUENT", "parcel.tax_delinquent": True, "parcel.tax_delinquent_base_due": 10.0,
                      "parcel.tax_delinquency_asof": _dq_asof, "parcel.tax_suit_evidence": "TAX_SUIT_POSSIBLE"},
                     {"status": "DELINQUENT_TAX_SUIT", "tax_sale_stage": "in the delinquent-tax counsel's inventory for a future tax sale; no sale date set",
                      "has_tax_suit": True, "tax_suit_evidence": "TAX_SUIT_CONFIRMED"}, _sa)
check(_mr["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SUIT" and _mr["parcel.tax_delinquent_base_due"] == 10.0
      and _mr["parcel.tax_delinquency_asof"] == _dq_asof and _mr["parcel.tax_sale_asof"] == _sa and _mr["parcel.tax_suit_evidence"] == "TAX_SUIT_CONFIRMED",
      "over the roll's stamps the status becomes the worse of the two, the roll's money and as-of stand, and the stronger suit evidence wins")
check(_dq.merge_sale({"parcel.tax_delinquency_status": "DELINQUENT_TAX_SALE", "parcel.tax_delinquency_asof": _dq_asof},
                     {"status": "DELINQUENT_TAX_SUIT", "tax_sale_stage": "x"}, _sa)["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SALE"
      and _dq.merge_sale({"parcel.tax_delinquency_status": "DEFERRED", "parcel.tax_deferred": True},
                         {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "x"}, _sa)["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SALE"
      and _dq.merge_sale({"a": 1}, {"status": "PAID", "tax_sale_stage": "x"}, _sa) == {"a": 1},
      "the roll's sale is not downgraded by a listing in suit; a deferral is overtaken by a sale; a non-adverse summary changes nothing")
json.dump({"_meta": {"kind": "sales", "provider": "Linebarger Goggan Blair & Sampson, LLP", "source_date": "2026-09-14", "county": "Somewhere"},
           "parcels": {"A1": {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "scheduled for tax sale on 2026-10-06", "has_tax_suit": True,
                              "tax_suit_evidence": "TAX_SUIT_CONFIRMED", "match_confidence": "EXACT"},
                       "C3": {"status": "DELINQUENT_TAX_SUIT", "tax_sale_stage": "in the delinquent-tax counsel's inventory for a future tax sale; no sale date set",
                              "has_tax_suit": True, "tax_suit_evidence": "TAX_SUIT_CONFIRMED", "match_confidence": "EXACT"},
                       "Y8": {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "x"}}},
          open(os.path.join(_dq_dir, "Somewhere.delinquency.sales.json"), "w"))
_dq.checkable = lambda county: None
_dq_s3 = _dq.run("Somewhere", cad_dir=_dq_dir)
_dq_after3, _ = _cadio.read_lite(os.path.join(_dq_dir, "Somewhere.json"), tuple(_dq.FIELDS))
check(_dq_s3["sale_listed"] == 2 and _dq_s3["named_but_not_in_county_file"] == 2
      and _dq_after3["A1"]["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SALE" and _dq_after3["A1"]["parcel.tax_delinquent_base_due"] == 10.0
      and _dq_after3["A1"]["parcel.tax_sale_stage"] == "scheduled for tax sale on 2026-10-06" and "Somewhere County taxing units" in _dq_after3["A1"]["parcel.tax_sale_asof"]
      and _dq_after3["A1"]["parcel.tax_delinquency_checked"]
      and _dq_after3["C3"]["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SUIT" and _dq_after3["C3"]["parcel.tax_delinquency_checked"]
      and "parcel.tax_sale_stage" not in _dq_after3["B2"] and _dq_after3["B2"]["parcel.tax_delinquency_checked"],
      "with both artifacts: the roll's parcel gains the stage and keeps its money, the sale-only parcel gains the listing's standing, the unnamed parcel is only checked")
os.remove(os.path.join(_dq_dir, "Somewhere.delinquency.json"))
_dq_s4 = _dq.run("Somewhere", cad_dir=_dq_dir)
_dq_after4, _ = _cadio.read_lite(os.path.join(_dq_dir, "Somewhere.json"), tuple(_dq.FIELDS))
check(_dq_s4["status"] == "ok" and _dq_s4["sale_listed"] == 2 and _dq_s4["checked_not_named"] == 0
      and _dq_after4["A1"]["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SALE" and "parcel.tax_delinquent_base_due" not in _dq_after4["A1"]
      and _dq_after4["A1"]["parcel.tax_delinquency_asof"] == _dq_after4["A1"]["parcel.tax_sale_asof"]
      and "parcel.tax_delinquency_checked" not in _dq_after4["A1"] and _dq_after4["B2"] == {} and "no roll" in _dq_s4["coverage"],
      "with the sale list ALONE nothing is ever stamped 'checked' — the named parcels carry the listing, the rest carry nothing")
_dq_sale_line = _sl17.delinquency_clause(dict(_dq_after4["A1"]))
check(_dq_sale_line.startswith("delinquent property taxes — scheduled for tax sale on 2026-10-06") and _dq_sale_line.count("taxsales.lgbs.com") == 1
      and "tax suit confirmed" in _dq_sale_line,
      "the tax line names the sale and its date in the list's own terms, and the list once, as the sentence's as-of")
_dq_both_line = _sl17.delinquency_clause(dict(_dq_after3["A1"]))
check("scheduled for tax sale on 2026-10-06 (" in _dq_both_line and _dq_both_line.count("taxsales.lgbs.com") == 1
      and _dq_both_line.endswith(f"({_dq_after3['A1']['parcel.tax_delinquency_asof']})") and "$10 base tax due" in _dq_both_line,
      "over the roll, the sale clause names the list beside the stage and the sentence still closes on the collector's file")
check("a tax suit is on the account; in the delinquent-tax counsel's inventory" in _sl17.delinquency_clause(dict(_dq_after4["C3"])),
      "a future-sale listing reads as a suit with the listing's stage after it, not as a sale")
check(_bi17.kind("parcel.tax_sale_stage") == "string" and _bi17.kind("parcel.tax_sale_asof") == "string"
      and "parcel.tax_sale_stage" in _sl17.SITE_FIELDS and "parcel.tax_sale_asof" in _sl17.SITE_FIELDS,
      "the stage and its as-of are text in the index and travel with the site fields")

# a second publisher's list beside the first: both stages kept, the same stage said once
_sb = "McCreary, Veselka, Bragg & Allen, P.C. tax-sale list (mvbalaw.com) for Somewhere County taxing units, read 2026-09-14"
_m2 = _dq.merge_sale(_dq.merge_sale({}, {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "scheduled for tax sale on 2026-10-06"}, _sa),
                     {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "scheduled for tax sale on 2026-10-06"}, _sb)
check(_m2["parcel.tax_sale_stage"] == "scheduled for tax sale on 2026-10-06" and _m2["parcel.tax_sale_asof"] == f"{_sa}; {_sb}",
      "a parcel both publishers list with the same stage carries the stage once and both reads")
_m3 = _dq.merge_sale(_dq.merge_sale({}, {"status": "DELINQUENT_TAX_SUIT", "tax_sale_stage": "in the delinquent-tax counsel's inventory for a future tax sale; no sale date set"}, _sa),
                     {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "scheduled for tax sale on 2026-10-06"}, _sb)
check(_m3["parcel.tax_sale_stage"] == "in the delinquent-tax counsel's inventory for a future tax sale; no sale date set; scheduled for tax sale on 2026-10-06"
      and _m3["parcel.tax_delinquency_status"] == "DELINQUENT_TAX_SALE",
      "two different stages are both kept, and the standing is the worse of the two")
check(_dq.sale_source_line("Somewhere", {"provider": "McCreary, Veselka, Bragg & Allen, P.C.", "site": "mvbalaw.com", "source_date": "2026-09-14"}) == _sb
      and "taxsales.lgbs.com" in _dq.sale_source_line("Somewhere", {"provider": "Linebarger Goggan Blair & Sampson, LLP", "source_date": "2026-09-14"}),
      "the source line names each publisher's own site, the first publisher's by default")
json.dump({"_meta": {"kind": "mvba", "provider": "McCreary, Veselka, Bragg & Allen, P.C.", "site": "mvbalaw.com", "source_date": "2026-09-14", "county": "Somewhere"},
           "parcels": {"A1": {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "scheduled for tax sale on 2026-10-06", "has_tax_suit": True,
                              "tax_suit_evidence": "TAX_SUIT_CONFIRMED", "match_confidence": "EXACT"},
                       "B2": {"status": "DELINQUENT_TAX_SALE", "tax_sale_stage": "struck off to the taxing units at a tax sale and held in trust; available for resale",
                              "has_tax_suit": True, "tax_suit_evidence": "TAX_SUIT_CONFIRMED", "match_confidence": "EXACT"}}},
          open(os.path.join(_dq_dir, "Somewhere.delinquency.mvba.json"), "w"))
_dq_s5 = _dq.run("Somewhere", cad_dir=_dq_dir)
_dq_after5, _ = _cadio.read_lite(os.path.join(_dq_dir, "Somewhere.json"), tuple(_dq.FIELDS))
check(_dq_s5["sale_listed"] == 3 and _dq_after5["A1"]["parcel.tax_sale_stage"] == "scheduled for tax sale on 2026-10-06"
      and "mvbalaw.com" in _dq_after5["A1"]["parcel.tax_sale_asof"] and "taxsales.lgbs.com" in _dq_after5["A1"]["parcel.tax_sale_asof"]
      and _dq_after5["B2"]["parcel.tax_sale_stage"].startswith("struck off") and "mvbalaw.com" in _dq_after5["B2"]["parcel.tax_sale_asof"]
      and "taxsales.lgbs.com" not in _dq_after5["B2"]["parcel.tax_sale_asof"] and "; " in _dq_s5["sale_asof"],
      "with both publishers' artifacts a parcel on both carries both reads, one on one list carries that list, and the pass counts parcels not listings")
_dq_two_line = _sl17.delinquency_clause(dict(_dq_after5["A1"]))
check("scheduled for tax sale on 2026-10-06 (" in _dq_two_line and "mvbalaw.com" in _dq_two_line and "taxsales.lgbs.com" in _dq_two_line,
      "the tax line names both publishers' reads beside the one stage")
os.remove(os.path.join(_dq_dir, "Somewhere.delinquency.mvba.json"))
# a crosswalk that resolves a sale list's prop_ids never narrows the roll's reach
import match as _dqm
class _XW(dict):
    pass
_xw_sale = _XW({"138001": "A1"}); _xw_sale.defines_roll_reach = False
_xw_roll = _XW({"x": "A1"}); _xw_roll.defines_roll_reach = True
_lc0 = _dqm.load_crosswalk
_dq.checkable = _dq.__dict__.get("_checkable_orig") or _dq.checkable
import importlib as _il
_dq = _il.reload(_dq)
_dqm.load_crosswalk = lambda county, directory=None: _xw_sale
check(_dq.checkable("Somewhere") is None, "a crosswalk built from the district's export (defines_roll_reach False) leaves every parcel checkable")
_dqm.load_crosswalk = lambda county, directory=None: _xw_roll
check(_dq.checkable("Somewhere") == {"A1"}, "a crosswalk the roll itself runs through still names the parcels it could reach")
_dqm.load_crosswalk = _lc0
_dq.checkable = lambda county: None

print("parcel geometry")
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "portal")))
import geometry as _geo
from shapely.geometry import box as _gbox, Point as _gpt, LineString as _gls
_gl0, _gt0 = -97.45, 31.05
_gfwd, _ginv = _geo._tf(_gl0, _gt0)
_gll = lambda g: _geo._apply(g, _ginv)
_gr = lambda g: [[list(c) for c in g.exterior.coords]]
_gsq = _gr(_gll(_gbox(-500, -500, 500, 500)))                      # a 1 km square: 247.1 acres
_gflood = [("floodway", _gr(_gll(_gbox(-600, -50, 600, 50)))), ("sfha", _gr(_gll(_gbox(-600, -150, 600, 150)))), ("x500", _gr(_gll(_gbox(-600, 150, 600, 200))))]
_gline = [({"VOLTAGE": 138, "OWNER": "ONCOR"}, [list(c) for c in _gll(_gls([(-700, -400), (700, -400)])).coords])]
_groads = [("FM", "FM0969", [list(c) for c in _gll(_gls([(-700, -510), (700, -510)])).coords]), ("OSM", "local road", [list(c) for c in _gll(_gls([(510, -700), (510, 700)])).coords])]
_gg = _geo.analyse(_gsq, _gl0, _gt0, flood=_gflood, wetlands=[("freshwater emergent wetland", _gll(_gpt(300, 300).buffer(100)))], slope=None, lines=_gline, pipes=[], roads=_groads,
                   footprints={"count": 2, "footprint_m2": 1200, "largest_m2": 900}, roll_acres=247.0)
_gk = {x["key"]: x for x in _gg["constraints"]}
check(abs(_gg["gross_acres"] - 247.1) < 0.2, f"a 1 km square measures 247.1 acres in the local projection ({_gg['gross_acres']})")
check(abs(_gk["floodway"]["acres"] - 24.71) < 0.05 and abs(_gk["sfha"]["acres"] - 74.13) < 0.05 and abs(_gk["sfha"]["added_acres"] - 49.42) < 0.05,
      f"the floodway strip is 24.7 acres and the 300 m floodplain 74.1, of which 49.4 beyond the floodway ({_gk['floodway']['acres']}, {_gk['sfha']['acres']}, {_gk['sfha']['added_acres']})")
check(abs(_gk["wetlands"]["acres"] - 7.76) < 0.05 and abs(_gk["transmission"]["acres"] - 7.53) < 0.05 and _gk["x500"]["added_acres"] is None and _gk["pipelines"]["acres"] == 0,
      f"a 100 m wetland circle is 7.8 acres, a 138 kV line at 100 ft across 1 km is 7.5, the 0.2% zone is reported and not subtracted ({_gk['wetlands']['acres']}, {_gk['transmission']['acres']})")
check(abs(_gg["net_developable_acres"] - 157.7) < 0.2 and abs(_gg["excluded_acres"] - 89.4) < 0.2 and _gg["net_pieces"] == 3,
      f"net developable = 247.1 − 74.1 − 7.8 − 7.5 = 157.7, in three pieces (the floodplain and the line cut it) ({_gg['net_developable_acres']}, {_gg['net_pieces']})")
check(_gg["crossings"][0]["crossing_m"] == 1000 and _gg["crossings"][0]["row_m"] == 30.48 and [{k: v for k, v in f.items() if k != "lines"} for f in _gg["frontage"]] == [{"system": "FM", "name": "FM 969", "m": 1020, "ft": 3346}] and len(_gg["frontage"][0]["lines"]) >= 1 and abs(_gg["frontage_share"] - 0.255) < 0.01,
      f"the line crosses for 1,000 m; the FM road 10 m off the south edge is frontage on that edge only, the OSM way 10 m past the east edge is inside the 20 m band too ({_gg['crossings'][0]['crossing_m']}, {_gg['frontage']})")
check(_gg["unmeasured"] == ["slope (the 3DEP elevation service did not answer)"] and any("not measured on this look: slope" in f for f in _geo.facts(_gg)) and any("157.7 of 247.1" in f for f in _geo.facts(_gg)),
      "an unmeasured layer is named on the answer and nothing is subtracted for it")
_gsteep = __import__("numpy").full((160, 160), 2.0); _gsteep[:, 25:45] = 30.0                                # a 20-column band at 30% grade, x ≈ −460 to −270 m: inside the west of the square
_gtr = __import__("rasterio").transform.from_origin(_gll(_gpt(-700, 700)).x, _gll(_gpt(-700, 700)).y, 0.0001, 0.0001)
_gg2 = _geo.analyse(_gsq, _gl0, _gt0, flood=[], wetlands=[], slope=(_gsteep, _gtr, 4326), lines=[], pipes=[], roads=[], footprints=None)
check(_gg2["slope"]["over_15_acres"] > 20 and 0 < _gg2["net_developable_acres"] < _gg2["gross_acres"] - 20 and _gg2["frontage"] == [] and any("no mapped road" in f for f in _geo.facts(_gg2)),
      f"steep cells are vectorised and taken out; no road on the boundary is said ({_gg2['slope']['over_15_acres']}, {_gg2['net_developable_acres']})")
check(_geo._road_name("SH", "SH0130") == "SH 130" and _geo._road_name("IH", "IH0035") == "IH 35" and _geo._row_m(345) == 45.72 and _geo._row_m(69) == 24.38 and _geo._row_m(None) == 18.29, "road names and easement widths")

print("buildable pads")
import pads as _pads
from shapely import affinity as _aff
from shapely.geometry import Polygon as _gpoly
_prings = lambda g: [[[list(c) for c in _gll(g).exterior.coords]]]
_p1 = _pads.generate(_prings(_gbox(-500, -500, 500, 500)), _gl0, _gt0)
check(len(_p1["pads"]) == 1 and abs(_p1["pads"][0]["acres"] - 237.3) < 0.5 and _p1["pads"][0]["long_ft"] == 3215 and _p1["pads"][0]["heading_deg"] == 0.0,
      f"a 1 km square holds one pad: the square 10 m inside its edge, 237.3 acres, 3,215 ft a side ({[(x['acres'], x['long_ft'], x['short_ft'], x['heading_deg']) for x in _p1['pads']]})")
_p2 = _pads.generate(_prings(_aff.rotate(_gbox(-600, -200, 600, 200), 30, origin=(0, 0))), _gl0, _gt0)
check(len(_p2["pads"]) == 1 and abs(_p2["pads"][0]["acres"] - 110.8) < 0.5 and abs(_p2["pads"][0]["heading_deg"] - 30) < 2.6 and _p2["pads"][0]["long_ft"] > 3800,
      f"a rectangle turned 30° is found at 30° and nearly filled ({[(x['acres'], x['long_ft'], x['short_ft'], x['heading_deg']) for x in _p2['pads']]})")
_p3 = _pads.generate(_prings(_gpoly([(0, 0), (1000, 0), (1000, 300), (300, 300), (300, 1000), (0, 1000)])), _gl0, _gt0)
check(len(_p3["pads"]) == 2 and abs(_p3["pads"][0]["acres"] - 67.8) < 0.5 and abs(_p3["pads"][1]["acres"] - 47.4) < 0.5 and _p3["pads"][0]["rank"] == 1 and _p3["pieces"] == [{"piece": 1, "acres": round(510000 / 4046.8564224, 2), "pads": 2}],
      f"an L holds its two arms as two pads, the long arm first, 15 m apart ({[(x['acres'], x['long_ft'], x['short_ft'], x['heading_deg']) for x in _p3['pads']]})")
check(_pads.facts(_p3)[0].startswith("largest buildable pad 67.8 acres, 3,215 × 919 ft; second 47.4 acres (2,247 × 919 ft) — 115.2 acres of pad on 126.0 developable (91%)"), "the pads fact reads largest, second, the share")
_p4 = _pads.generate(_prings(_gbox(-40, -40, 40, 40)), _gl0, _gt0)
check(_p4["pads"] == [] and "no buildable pad of 2 acres" in _pads.facts(_p4)[0], "an 80 m square (1.6 acres) holds no pad and says so")
_p5 = _pads.generate([], _gl0, _gt0)
check(_p5.get("why_none") == "no developable polygon" and _pads.facts(_p5) == [], "no polygon, no pads")

print("the parcel outline, and how it is tied to the account")
import outline as _ol
# Bexar's PROP_ID is a six-digit internal id, so the digit comparison against
# the account is False on all 703,258 of its parcels. The area identity is the
# proof that survives: gross_acres IS this layer's GIS_AREA.
_olb = {"prop_id": "157061", "matched": False, "gis_acres": 26.7790792782, "legal_acres": 26.93, "drawn_acres": 26.79,
        "tax_year": "2025", "source": "Bexar Appraisal District", "vertices": 8,
        "footprints": {"count": 0, "footprint_m2": 0, "largest_m2": 0}}
_olf = _ol.facts(_olb, 26.7790792782)
check(_ol.confirmed(_olb, 26.7790792782) == "area"
      and not any("may be a neighbour" in f for f in _olf)
      and any("the record the parcel's own acreage was read from" in f for f in _olf),
      f"an id in another id space does not raise the neighbour caveat when the areas are the same record ({_olf[-1][:60]})")
check(_ol.confirmed(dict(_olb, matched=True), None) == "id", "a matching id needs no acreage")
check(_ol.confirmed(dict(_olb, gis_acres=26.9), 26.7790792782) is None
      and any("may be a neighbour" in f for f in _ol.facts(dict(_olb, gis_acres=26.9), 26.7790792782)),
      "neither id nor area ties the polygon to the account — the caveat stands")
# THE ACREAGE CROSS-CHECK MUST NOT BE THE ROLL. gross_acres is this polygon's
# own GIS_AREA, so a roll comparison compares the shape to itself and passes
# on every parcel in the state, including one whose deed says something else.
check(any("the deed and the map agree" in f for f in _olf), "26.79 drawn against 26.93 legal is under a percent — they agree")
_ol5 = dict(_olb, gis_acres=5.6382316148, drawn_acres=5.64, legal_acres=5.0)
_ol5f = _ol.facts(_ol5, 5.6382316148)
check(any("11% below the drawn outline" in f and "a survey settles" in f for f in _ol5f),
      f"a deed of 5.0 acres under a 5.64-acre outline is an 11% disagreement OF THE DRAWN OUTLINE (not 13% of the deed — the base is the figure the sentence names), and the roll could never have caught either ({[f for f in _ol5f if 'legal' in f]})")
check(_ol.facts(None, 5.0) == [] and _ol.facts({}, None) == [], "no outline, no facts")

print("site concept")
import concept as _con
from shapely.geometry import LineString as _cls
from shapely.ops import unary_union as _cun
_cfront = [[list(c) for c in _gll(_cls([(-500, -500), (500, -500)])).coords]]
_ccorr = [[list(c) for c in _gll(_cls([(-500, 400), (500, 400)])).coords]]
_cexcl = [[[list(c) for c in _gll(_gbox(-600, 450, 600, 600)).exterior.coords]]]
_c1 = _con.layout("data_center", 150, [_gsq], _gl0, _gt0, frontage_lines=_cfront, corridor_paths=_ccorr, excluded_rings=_cexcl)
_kinds = [e["kind"] for e in _c1["elements"]]
check(_c1["fits"] and _c1["totals"]["buildings"] == 5 and _c1["totals"]["building_sqft_placed"] == 1350000 and _c1["totals"]["building_dims_ft"] == [900, 300] and _kinds.count("building") == 5 and "substation" in _kinds and "detention" in _kinds and "drive" in _kinds and "buffer" in _kinds,
      f"150 MW on a 1 km square: 1.35M sq ft in five 270,000 sq ft halls (900 × 300 ft) with yards, parking, a substation by the corridor, detention by the flood ground, a drive from the frontage, a 100 ft buffer ({_c1['verdict']})")
_sub = next(e for e in _c1["elements"] if e["kind"] == "substation")
check(abs(_sub["acres"] - 4.5) < 0.3 and "transmission corridor" in _sub["label"] and _sub["rings"][0][0][0][1] > _gt0 + 0.002, f"the substation is 3 + 0.03 an MW = 4.5 acres, on the corridor's side of the tract ({_sub['acres']}, {_sub['rings'][0][0][0]})")
_dr = next(e for e in _c1["elements"] if e["kind"] == "drive")
check(_dr["length_ft"] > 50 and _dr["rings"][0][0][0][1] < _gt0, f"the drive comes in from the south frontage ({_dr['length_ft']} ft)")
def _overlap(c):
    els = [_geo._apply(_geo.polygon(r), _gfwd) for e in c["elements"] for r in e["rings"] if e["kind"] != "buffer"]
    return (sum(a.area for a in els) - _cun(els).area) / 4046.8564224
check(_overlap(_c1) < 0.5, f"the elements do not overlap ({_overlap(_c1):.2f} acres of overlap)")
_c2 = _con.layout("distribution", 1200000, [_gsq], _gl0, _gt0, frontage_lines=_cfront)
_yards = [e for e in _c2["elements"] if e["kind"] == "yard"]
check(_c2["fits"] and _c2["totals"]["buildings"] == 1 and _c2["totals"]["building_dims_ft"] == [1732, 693] and len(_yards) == 2 and all("Truck court" in y["label"] for y in _yards) and abs(_yards[0]["acres"] - 1732 * 185 / 43560) < 0.3
      and next(e for e in _c2["elements"] if e["kind"] == "parking")["spaces"] == 1200 and _c2["totals"]["substation_acres"] == 0,
      f"1.2M sq ft cross-dock: one 1,732 × 693 ft building with 185 ft truck courts on both long sides, 1,200 spaces, no substation ({_c2['verdict']}; courts {[y['acres'] for y in _yards]})")
_c3 = _con.layout("distribution", 6000000, [_gsq], _gl0, _gt0, frontage_lines=_cfront)
check(not _c3["fits"] and "does not fit" in _c3["verdict"] and any("the largest pad holds a distribution building of about" in n for n in _c3["notes"]) and _overlap(_c3) < 0.5,
      f"6M sq ft does not fit a 247-acre square, and the note says what the pads hold ({[n for n in _c3['notes'] if 'does not fit' in n]})")
_c4 = _con.layout("manufacturing", 500000, [_gsq], _gl0, _gt0, frontage_lines=_cfront)
check(_c4["fits"] and any(e["kind"] == "expansion" for e in _c4["elements"]) and abs(next(e for e in _c4["elements"] if e["kind"] == "expansion")["acres"] - 0.5 * next(e for e in _c4["elements"] if e["kind"] == "building")["acres"]) < 0.3,
      "a plant keeps an expansion pad half its footprint beside it")
_c5 = _con.layout("solar", None, [_gsq], _gl0, _gt0, corridor_paths=_ccorr)
check(_c5["fits"] and abs(_c5["totals"]["mwac"] - 32.5) < 1.5 and abs(_c5["totals"]["array_acres"] - 211) < 8 and _c5["totals"]["substation_acres"] == 3.0, f"solar on the square: about 32 MWac at 6.5 acres an MWac after the substation, the O&M yard, the roads and a 50 ft buffer ({_c5['totals']})")
_c6 = _con.layout("solar", 10, [_gsq], _gl0, _gt0, corridor_paths=_ccorr)
check(_c6["fits"] and _c6["totals"]["mwac"] == 10.0 and abs(_c6["totals"]["array_acres"] - 65) < 2 and _c6["totals"]["remaining_acres"] > 100, f"a 10 MWac ask keeps 65 acres of arrays nearest the substation and leaves the rest ({_c6['totals']})")
check(_con.layout("solar", 60, [_gsq], _gl0, _gt0)["fits"] is False and "does not fit" in _con.layout("solar", 60, [_gsq], _gl0, _gt0)["verdict"], "a 60 MWac ask on 247 acres does not fit and says the capacity")
check(_con.layout("office", 1, [_gsq], _gl0, _gt0).get("why_none", "").startswith("program must be one of") and _con.layout("solar", None, [], _gl0, _gt0)["why_none"] == "no developable polygon", "an unknown program or an empty net is refused")
check(all(n.startswith("CONCEPTUAL") for n in (_c1["notes"][-2],)) and _con.features(_c1)["features"][0]["geometry"]["type"] == "MultiPolygon", "every concept says it is conceptual and comes as GeoJSON")

print("underwriting")
import underwrite as _uw, copy as _copy
_cm = __import__("costs")
_A = _cm.assumptions()
_urec = dict(_rd.DEMO, **{"parcel.gross_acres": 100.0}); _ut = dict(_rd.TARGETS["industrial"], use="industrial")
_ub = _cm.budget(_urec, _ut, A=_A)
_A2 = _copy.deepcopy(_A); _A2["underwriting"]["land_play"]["entitlement_soft"] = [0, 0]
# a land hold with no program: buy 1,000,000 + 3% closing, hold 24 months, taxes on the offer, sell at the offer +20% less 2.5% — the IRR's NPV is zero on the model's own flows
_um = _uw.model(_urec, {"use": "land_hold"}, dict(_ub, use="land_hold"), {"estimated_acquisition": {"value": 1000000}}, "land", {}, "base", _A2)
_ir = _um["summary"]["unlevered_irr"]
check(_um["offer"] == 1000000 and _um["closing"] == 30000 and _um["exit_value"] == 1200000 and _um["exit_net"] == 1170000 and _um["hold_months"] == 24 and _um["build_cost"] == 0,
      f"a land hold: the offer, 3% closing, the exit at the offer plus 20%, net of 2.5% selling costs ({_um['offer']}, {_um['closing']}, {_um['exit_value']}, {_um['exit_net']})")
check(_ir is not None and 0.03 < _ir < 0.09 and abs(_uw.npv((1 + _ir) ** (1 / 12) - 1, _um["flows"]["unlevered"])) < 100, f"the IRR zeroes the NPV of the model's own (rounded) monthly flows ({_ir})")
check(_um["summary"]["levered_irr"] == _ir and _um["debt"] == 0 and _um["summary"]["equity_multiple"] > 1.0, "all equity: the levered and unlevered IRRs agree")
_ul = _uw.model(_urec, {"use": "land_hold"}, dict(_ub, use="land_hold"), {"estimated_acquisition": {"value": 1000000}}, "land", {"ltc": 0.5, "rate": 0.02}, "base", _A2)
check(_ul["debt"] > 0 and _ul["summary"]["levered_irr"] > _ir and _ul["summary"]["equity_in"] < _um["summary"]["equity_in"], f"debt at 2% under a {_ir * 100:.1f}% unlevered return raises the levered IRR ({_ul['summary']['levered_irr']}) on less equity")
_un = _uw.model(_urec, {"use": "land_hold"}, dict(_ub, use="land_hold"), {"estimated_acquisition": {"value": 1000000}}, "land", {"ltc": 0.5, "rate": 0.08}, "base", _A2)
check(_un["summary"]["levered_irr"] < _ir, f"debt at 8% over a {_ir * 100:.1f}% unlevered return lowers it ({_un['summary']['levered_irr']}) — negative leverage is shown, not hidden")
_uc = _uw.cases(_urec, _ut, _ub, {"estimated_acquisition": {"value": 1000000}}, "land", None, _A)
check(set(_uc["cases"]) == {"low", "base", "high"} and _uc["cases"]["low"]["exit_value"] <= _uc["cases"]["base"]["exit_value"] <= _uc["cases"]["high"]["exit_value"] and "residual land value" in _uc["cases"]["base"]["program"] and "interconnection risk" in _uc["cases"]["base"]["program"]
      and [x["case"] for x in _uc["sensitivity"]] == ["Offer −20%", "Offer +20%", "Exit −20%", "Exit +20%", "Costs +20%", "Hold +12 months", "Rate +200 bps"] and "land play" in _uc["verdict"],
      f"an industrial land play exits at the residual by case, with the seven sensitivities ({_uc['verdict']})")
_ud = _uw.cases(_urec, _ut, _ub, {"estimated_acquisition": {"value": 1000000}}, "develop", None, _A)
_db = _ud["cases"]["base"]
check(_db["hold_months"] == 18 + 6 + 36 and _db["debt"] > 0 and _db["income"] > 0 and _db["exit_value"] > 0 and "sq ft" in _db["program"] and "cap" in _db["program"] and _db["build_cost"] > _db["offer"],
      f"an industrial build-and-hold: construction, lease-up and a three-year hold, a 55% construction loan, NNN income and a cap-rate exit ({_db['program']})")
_ux = _uw.cases(_urec, dict(_rd.TARGETS["data_center"], use="data_center"), _cm.budget(_urec, dict(_rd.TARGETS["data_center"], use="data_center"), A=_A), {"estimated_acquisition": {"value": 1000000}}, "develop", None, _A)
check(_ux["cases"]["base"]["income"] > 0 and "kW-month" in _ux["cases"]["base"]["program"] and _ux["cases"]["base"]["summary"]["levered_irr"] is not None, "a data-center build leases per kW-month and exits at a cap")
check(_uw.model(_urec, _ut, {}, None, "land").get("why_none") and _uw.model(_urec, _ut, _ub, None, "flip").get("why_none", "").startswith("deal must be")
      and _uw.model(_urec, _ut, dict(_ub, lines=[l for l in _ub["lines"] if l["key"] != "land"]), None, "land").get("why_none", "").startswith("no price evidence")
      and "budget's land line" in " ".join(_uw.model(_urec, _ut, _ub, None, "land")["notes"]),
      "no budget, an unknown deal or no price evidence is refused with a reason")
check(_uw.irr([-100.0] + [0.0] * 11 + [110.0]) is not None and abs(_uw.irr([-100.0] + [0.0] * 11 + [110.0]) - 0.10) < 1e-6 and _uw.irr([-1.0, -1.0]) is None, "the IRR: 10% on a year, none without a sign change")
_tr, _tb = _uw.tax_rate(_urec, _A)
check(0.005 < _tr < 0.04 and ("units" in _tb or "default" in _tb), f"the tax rate reads the parcel's known units or says it defaulted ({_tr}, {_tb[:60]})")
check(len(_uw.text(_uc)) == 2 and _uw.text(_uc)[0] == _uc["verdict"] and "all-in cost" in _uw.text(_uc)[1], "the model's words: the verdict and the base case")

print("entitlement timeline")
import timeline as _tl
_trec = dict(_rd.DEMO); _tt = dict(_rd.TARGETS["data_center"], use="data_center")
_t1 = _tl.build(_trec, _tt)
_tk = [x["key"] for x in _t1["steps"]]
check("large_load" in _tk and "substation" in _tk and "plat" in _tk and "floodplain" in _tk and "water_serve" in _tk and "tpdes" in _tk and "air" in _tk and "access" not in _tk and "line" not in _tk,
      f"a 150 MW data center on the demo tract: the large-load process and a substation, the ETJ plat, a floodplain permit, the CCN's will-serve, a TPDES plant, the generators' air authorisation — no TxDOT permit at 900 m from the highway ({_tk})")
check(_t1["totals"]["best"] <= _t1["totals"]["expected"] <= _t1["totals"]["difficult"] and _t1["ends_with"] == "energise" and _t1["critical_path"][0] == "large_load" and _t1["critical_path"][-1] == "energise" and "long pole" in _t1["verdict"],
      f"the cases order, the path ends energised and the long pole is named ({_t1['verdict']})")
_plat = next(x for x in _t1["steps"] if x["key"] == "plat")
check("Temple ETJ" in _plat["label"] and "212.007" in _plat["authority"] and any(x["key"] == "dev_agreement" for x in _t1["steps"]), "in an ETJ the plat goes through the city's agreement with the county, with a development agreement beside it")
_civil = next(x for x in _t1["steps"] if x["key"] == "civil")
check(set(_civil["depends_on"]) >= {"plat", "floodplain", "close"} and _civil["start"] >= max(x["finish"] for x in _t1["steps"] if x["key"] in _civil["depends_on"]), "civil design waits on the plat, the floodplain permit and the closing")
_t2 = _tl.build(_trec, dict(_tt, load_mw=50.0))
check("large_load" not in [x["key"] for x in _t2["steps"]] and "service" in [x["key"] for x in _t2["steps"]] and _t2["totals"]["expected"] < _t1["totals"]["expected"], f"50 MW is a service request, not the large-load process, and finishes sooner ({_t2['totals']})")
_t3 = _tl.build(dict(_trec, **{"parcel.highway_m": 300.0, "parcel.in_city": "Temple", "parcel.zoning_code": "AG", "parcel.floodway_fraction": 0.1, "parcel.wetland_m": 0.0, "parcel.critical_habitat": "Golden-cheeked warbler", "parcel.grid_hv_m": 8000.0}), _tt)
_k3 = [x["key"] for x in _t3["steps"]]
check("access" in _k3 and "zoning" in _k3 and "clomr" in _k3 and "s404" in _k3 and "s7" in _k3 and "line" in _k3 and next(x for x in _t3["steps"] if x["key"] == "zoning")["label"].startswith("Rezoning") and next(x for x in _t3["steps"] if x["key"] == "clomr")["depends_on"] == ["floodplain"],
      f"a highway frontage, a zoned city tract, a floodway, a wetland, critical habitat and a far line each add their step ({_k3})")
_t4 = _tl.build(_trec, {"use": "land_hold"})
check(_t4["ends_with"] == "close" and len(_t4["steps"]) == 4 and _t4["totals"]["expected"] == 5.0, f"a land hold is diligence and a closing ({_t4['totals']})")
_t5 = _tl.build(dict(_trec, **{"parcel.in_city": "NONE", "parcel.etj_of": "NONE"}), _tt, county_rules={"name": "Bell", "platting": {"authority": "commissioners court"}})
check(next(x for x in _t5["steps"] if x["key"] == "plat")["label"] == "County subdivision plat" and not next(x for x in _t5["steps"] if x["key"] == "plat")["default_basis"] and not _t5["defaults"], "unincorporated and outside every ETJ: the county plat on the county's own encoded rules, no default")
_t6 = _tl.build(dict(_trec, **{"parcel.in_city": "NONE", "parcel.etj_of": "NONE"}), _tt)
check(_t6["defaults"] == ["County subdivision plat"] and any("default basis" in n for n in _t6["notes"]), "without encoded rules the county plat says it rests on a default")
_t7 = _tl.build(dict(_trec, **{"confirmed.power": {"mw": 150, "in_service": "2028-Q2"}}), _tt)
check("2028-Q2" in next(x for x in _t7["steps"] if x["key"] == "large_load")["basis"], "a verified utility answer's in-service date is read into the power step")
check(_tl.text(_t1)[0] == _t1["verdict"] and all("months" in x for x in _tl.text(_t1)[1:]) and len(_tl.text(_t1)) == 1 + len(_t1["critical_path"]), "the timeline's words: the verdict and the critical path")
_sched = _tl.schedule([_tl._step("a", "A", "x", 1, 2, 3, ""), _tl._step("b", "B", "x", 1, 2, 3, "", deps=("a",)), _tl._step("c", "C", "x", 5, 5, 5, "")], 1)
check(_sched["total_months"] == 5.0 and _sched["critical_path"] == ["c"] and _sched["steps"]["b"]["start"] == 2.0, "the scheduler: earliest start on the dependency graph, the longest chain is the path")

print("diligence reader")
import diligence as _dg, zipfile as _zf, tempfile as _tf
_title = """COMMITMENT FOR TITLE INSURANCE — SCHEDULE B. 10. Pipeline easement granted to Magellan Crude Oil Pipeline Company, L.P., recorded in Volume 512, Page 33.
11. Easement to Oncor Electric Delivery Company for an electric transmission line, 150 feet wide. 12. Reservation of all oil, gas and other minerals as set out in deed dated 1962, together with a waiver of surface rights.
13. Utility easement to the telephone company. 14. Restrictive covenants recorded in Volume 900, Page 1. 15. Federal tax lien filed against the seller."""
_f = _dg.findings("title", _title)
_keys = {f["key"]: f for f in _f}
check({"pipeline_easement", "transmission_easement", "minerals", "surface_waiver", "easement", "restrictions", "lien"} <= set(_keys) and _keys["lien"]["severity"] == "blocking" and _keys["minerals"]["severity"] == "material" and _keys["surface_waiver"]["severity"] == "good" and _f[0]["severity"] == "blocking",
      f"a Schedule B reads its pipeline and transmission easements, the mineral reservation and its surface waiver, the covenants and the lien, blocking first ({[(f['key'], f['severity']) for f in _f]})")
check(all(len(f["excerpt"]) <= 160 for f in _f) and "Magellan" in _keys["pipeline_easement"]["excerpt"], "each finding carries a short excerpt")
_ph = _dg.findings("phase1", "The assessment revealed no evidence of RECs in connection with the property. A historical REC (HREC) relates to a former underground storage tank removed in 1998.")
check({f["key"] for f in _ph} >= {"clean", "hrec", "ust"} and next(f for f in _ph if f["key"] == "clean")["severity"] == "good", f"a Phase I reads its RECs, HRECs and tanks ({[f['key'] for f in _ph]})")
_ge = _dg.findings("geotech", "The site is underlain by highly plastic clays with a potential vertical rise (PVR) of 4.5 inches; groundwater was encountered at 12 feet; drilled piers are recommended.")
check([f["key"] for f in _ge][:1] == ["expansive"] and {"groundwater", "piers"} <= {f["key"] for f in _ge}, "a geotechnical report reads its expansive clay, the water table and the piers")
_ut = _dg.findings("utility", "Oncor can serve 150 MW at the Navo substation with a new bay; energization is expected in 2028. A system impact study and a deposit are required.")
check({f["key"] for f in _ut} == {"capacity", "in_service", "study"} and not any(f["severity"] == "blocking" for f in _ut) and _dg.findings("utility", "Capacity is not available at this location.")[0]["severity"] == "blocking", "a utility letter reads its megawatts, its date, its study — and a refusal as blocking")
check(_dg.findings("zoning", "The tract is zoned AG; a rezoning is required for the proposed use.")[0]["key"] == "rezoning" and _dg.findings("water", "The district has adopted a moratorium on new permits.")[0]["severity"] == "blocking", "zoning and district letters read their refusals")
check(_dg.findings("title", "") == [] and _dg.findings("other", "a lis pendens was filed")[0]["key"] == "lis_pendens", "no text, no findings; the generic rules fire on any kind")
check(_dg.summary(_f)["blocking"] == 1 and "1 blocking" in _dg.summary(_f)["line"] and "in the buyer's favour" in _dg.summary(_f)["line"] and _dg.summary([])["line"] == "nothing the reader flags", "the summary counts by severity")
_ov = _dg.overlay([{"kind": "title", "findings": _f, "text_chars": len(_title)}, {"kind": "phase1", "findings": _ph, "text_chars": 200}, {"kind": "survey", "findings": [], "text_chars": 0, "name": "scan.pdf"}])
check(_ov["diligence.docs"] == 3 and _ov["diligence.kinds"] == ["phase1", "survey", "title"] and any("lien" in x for x in _ov["diligence.blocking"]) and _ov["diligence.unread"] == ["scan.pdf"], f"the overlay lists the room's findings by severity and names the unread scan ({_ov['diligence.blocking']})")
_dd = _tf.mkdtemp()
with open(os.path.join(_dd, "a.txt"), "w", encoding="utf-8") as _fh: _fh.write("pipeline easement to Kinder Morgan")
with _zf.ZipFile(os.path.join(_dd, "b.docx"), "w") as _z: _z.writestr("word/document.xml", "<w:document><w:p><w:r><w:t>Reservation of all oil, gas and minerals</w:t></w:r></w:p></w:document>")
check(_dg.extract_text(os.path.join(_dd, "a.txt"), "a.txt") == ("pipeline easement to Kinder Morgan", "text") and "oil, gas and minerals" in _dg.extract_text(os.path.join(_dd, "b.docx"), "b.docx")[0] and _dg.extract_text(os.path.join(_dd, "b.docx"), "b.docx")[1] == "docx", "text comes out of a text file and a .docx")
try:
    import pypdf as _pp
    _w = _pp.PdfWriter(); _w.add_blank_page(width=200, height=200)
    with open(os.path.join(_dd, "blank.pdf"), "wb") as _fh: _w.write(_fh)
    _pt = _dg.extract_text(os.path.join(_dd, "blank.pdf"), "blank.pdf")
    check(_pt[0].strip() == "" and _pt[1] == "none", "a PDF with no text layer reads as nothing and says so")
except ImportError:
    print("  (pypdf not installed here — the PDF path is untested on this box)")
check(_dg.guess_kind("Commitment for Title Insurance.pdf", "") == "title" and _dg.guess_kind("x.pdf", "geotechnical borings boring log") == "geotech" and _dg.guess_kind("x.pdf", "") == "other", "the kind is guessed from the name or the text")
_ln = _dg.lines([{"kind": "title", "findings": _f, "text_chars": 500, "uploaded_on": "2026-09-08"}])
check(_ln[0].startswith("Title commitment (2026-09-08): 1 blocking") and "Magellan" not in _ln[0] and "a pipeline easement" in _ln[0], "the memo's lines carry labels and counts, never an excerpt")

print("title and easement layer")
import encumbrances as _en, geometry as _geo
from shapely.geometry import box as _ebox, LineString as _eLS, Point as _ePt
_efwd, _einv = _geo._tf(-97.45, 31.05)
_ell = lambda g: _geo._apply(g, _einv)
_eline = lambda a, b: [list(c) for c in _ell(_eLS([a, b])).coords]
_eout = [[list(c) for c in _ell(_ebox(-500, -500, 500, 500)).exterior.coords]]          # a 1,000 m square, 247.1 acres
_eg = {"complete": True,
       "crossings": [{"kind": "transmission", "kv": 345, "owner": "ONCOR", "row_m": 45.72, "crossing_m": 1000.0, "path": [_eline((-600, 0), (600, 0))]},
                     {"kind": "pipeline", "commodity": "CRUDE OIL", "operator": "MAGELLAN", "diameter_in": 18, "row_m": 15.24, "crossing_m": 1000.0, "path": [_eline((0, -600), (0, 600))]}],
       "constraints": [{"key": "floodway", "rings": _geo._rings_of(_ell(_ebox(-500, 300, 500, 340))), "basis": "FEMA NFHL"}, {"key": "sfha", "rings": _geo._rings_of(_ell(_ebox(-500, 250, 500, 400)))},
                       {"key": "x500", "rings": _geo._rings_of(_ell(_ebox(-500, 400, 500, 450)))}, {"key": "wetlands", "rings": _geo._rings_of(_ell(_ePt(-300, -300).buffer(50))), "basis": "USFWS NWI"}, {"key": "steep", "rings": []}],
       "frontage": [{"name": "FM 436", "ft": 3281, "lines": [_eline((-600, -520), (600, -520))]}]}       # a road centreline 20 m outside the south line
_est = [("intermittent", "", _eline((-600, -200), (600, -200)))]
_ei = _en.items_for(_eg, _eout, _est)
_ek = {i["kind"]: i for i in _ei}
check([i["kind"] for i in _ei] == ["transmission", "pipeline", "floodway", "sfha", "wetlands", "drainage", "setback"], f"every kind is drawn once, in the order the map stacks them ({[i['kind'] for i in _ei]})")
check(abs(_ek["transmission"]["acres"] - 11.3) < 0.15 and _ek["transmission"]["width_ft"] == 150 and _ek["transmission"]["length_ft"] == 3281 and "345 kV" in _ek["transmission"]["detail"] and abs(_ek["pipeline"]["acres"] - 3.77) < 0.1 and "18 in" in _ek["pipeline"]["detail"],
      f"a crossing's easement is its path buffered to the row width and clipped to the tract ({_ek['transmission']['acres']}, {_ek['pipeline']['acres']})")
check(abs(_ek["floodway"]["acres"] - 9.88) < 0.1 and abs(_ek["sfha"]["acres"] - 27.2) < 0.2 and not _ek["sfha"]["excludes"] and abs(_ek["wetlands"]["acres"] - 1.94) < 0.05 and "x500" not in _ek and "steep" not in _ek,
      f"the floodway, the floodplain outside it and the wetland are drawn; the 0.2% zone and the slope are not encumbrances ({_ek['floodway']['acres']}, {_ek['sfha']['acres']}, {_ek['wetlands']['acres']})")
check(abs(_ek["drainage"]["acres"] - 7.53) < 0.1 and _ek["drainage"]["length_ft"] == 3281 and "an unnamed reach" in _ek["drainage"]["detail"] and abs(_ek["setback"]["acres"] - 1.88) < 0.1 and not _ek["setback"]["excludes"] and "FM 436" in _ek["setback"]["detail"],
      f"a mapped reach carries a 50 ft corridor each side; the building line runs 25 ft inside the boundary along the frontage, not off the centreline ({_ek['drainage']['acres']}, {_ek['setback']['acres']})")
check(all(i["rings"] and i["share"] and i["source"] and i["label"] for i in _ei) and all(abs(i["share"] - i["acres"] / 247.1) < 0.002 for i in _ei), "each item carries its rings, its share of the tract, its label and its source")
check(_en.items_for(_eg, _eout, None) and "drainage" not in {i["kind"] for i in _en.items_for(_eg, _eout, None)}, "without a streams read there is no drainage corridor and nothing else changes")
_edocs = [{"kind": "title", "name": "Title Commitment.txt", "findings": [{"key": "pipeline_easement", "severity": "material", "count": 1, "excerpt": "Magellan Crude Oil"}, {"key": "easement", "severity": "minor", "count": 2}, {"key": "minerals", "severity": "material", "count": 1}, {"key": "clean", "severity": "good"}]}]
_erec = {r["key"]: r for r in _en.recorded_for(_edocs, _ei)}
check(_erec["pipeline_easement"]["status"].startswith("recorded and mapped") and _erec["pipeline_easement"]["kind"] == "pipeline" and _erec["easement"]["status"].startswith("recorded — on the whole tract") and _erec["easement"]["count"] == 2 and _erec["minerals"]["status"].startswith("recorded — a condition") and "clean" not in _erec,
      f"the commitment's exceptions are matched to the corridors of their kind or named on the whole tract ({[(k, r['status'][:22]) for k, r in _erec.items()]})")
check(_erec["unrecorded_transmission"]["severity"] == "material" and "no exception read" in _erec["unrecorded_transmission"]["label"] and _erec["unrecorded_transmission"]["document"] == "Title Commitment.txt" and "Magellan" not in json.dumps(_erec),
      "a mapped line with no exception read is a question for the title company; no excerpt is carried")
check(_en.recorded_for([], _ei) == [] and _en.recorded_for([{"kind": "phase1", "findings": [{"key": "rec", "severity": "material"}]}], _ei) == [], "no commitment, no recorded side; a Phase I is not a title document")
_eg2 = dict(_eg, crossings=[]); _erec2 = _en.recorded_for([{"kind": "title", "findings": [{"key": "transmission_easement", "severity": "material"}]}], _en.items_for(_eg2, _eout, None))
check(_erec2[0]["status"].startswith("recorded, not mapped") and len(_erec2) == 1, "an easement of record with no public corridor of its kind is named as recorded and not located")
_edir = _tf.mkdtemp()
_ee = _en.build("Bell", "T-1", _eg, _edocs, _eout, root=_edir, fetch=False)
check(_ee and _ee["streams_read"] is False and "drainage" not in _ee["by_kind"] and _ee["title_read"] and abs(_ee["gross_acres"] - 247.1) < 0.1 and abs(_ee["encumbered_acres"] - 26.5) < 0.4 and abs(_ee["encumbered_share"] - _ee["encumbered_acres"] / 247.1) < 0.002,
      f"build without a fetch reads no streams and unions the excluding corridors once ({_ee and (_ee['encumbered_acres'], _ee['encumbered_share'])})")
_en.streams_in = lambda bb: _est
_ee2 = _en.build("Bell", "T-1", _eg, _edocs, _eout, root=_edir, fetch=True)
check(_ee2["streams_read"] and abs(_ee2["by_kind"]["drainage"] - 7.53) < 0.1 and abs(_ee2["encumbered_acres"] - 34.0) < 0.4 and _ee2["by_kind"]["sfha"] > 0 and _ee2["encumbered_acres"] < sum(v for k, v in _ee2["by_kind"].items() if _en.KINDS[k]["excludes"]),
      f"with the streams read the corridor joins the union, overlaps counted once ({_ee2['encumbered_acres']} of {sum(v for k, v in _ee2['by_kind'].items() if _en.KINDS[k]['excludes'])})")
check(os.path.exists(_geo.paths("Bell", "T-1", _edir)[:-5] + ".streams.json") and _en.build("Bell", "T-1", _eg, [], _eout, root=_edir, fetch=False)["streams_read"], "the streams are cached beside the geometry and read back without a fetch")
_en.streams_in = lambda bb: [("perennial", "Colorado River", _eline((-600, -560), (600, -560)))]
_ee3 = _en.build("Bell", "T-2", _eg, [], _eout, root=_edir, fetch=True)
check(_ee3["nearest_stream"] == {"kind": "perennial", "name": "Colorado River", "ft": 197} and "drainage" not in _ee3["by_kind"] and any("Colorado River (perennial), runs 197 ft off the boundary" in f for f in _en.facts(_ee3)), f"a reach near the boundary that does not cross is named with its distance ({_ee3['nearest_stream']})")
check(_en.build("Bell", "T-1", dict(_eg, complete=False), [], _eout, root=_edir) is None and _en.build("Bell", "T-1", _eg, [], None, root=_edir) is None, "no complete measurement or no outline, no layer")
_ef = _en.facts(_ee2)
check(_ef[0].startswith("encumbered ground 3") and "of 247.1 acres (14%)" in _ef[0] and "transmission-line easement 11.3" in _ef[0] and "overlaps counted once" in _ef[0] and any(f.startswith("27.") and "outside the floodway" in f for f in _ef) and any("building line" in f for f in _ef)
      and any(f.startswith("title: a pipeline easement of record — recorded and mapped") for f in _ef) and any("no exception read" in f for f in _ef) and "Magellan" not in " ".join(_ef), f"the facts: the encumbered ground by kind, the floodplain, the building line, the title side ({_ef[0]})")
_eo = _en.overlay(_ee2)
check(_eo["encumbrance.acres"] == _ee2["encumbered_acres"] and _eo["encumbrance.kinds"] == ["transmission-line easement", "pipeline easement", "regulatory floodway", "mapped wetland", "drainage corridor along a mapped stream"] and _eo["encumbrance.unmatched"] == ["Transmission-line easement mapped, no exception read in the commitment"] and _eo["encumbrance.title_read"],
      f"the overlay carries the acres, the kinds and what is unmatched between the map and the commitment ({_eo['encumbrance.unmatched']})")
check(_en.overlay(None) == {} and _en.facts(None) == [], "no layer, no overlay, no facts")
_esum = _en.summary(_ee2); _eF = _en.features(_ee2)
check("rings" not in json.dumps(_esum["items"]) and len(_esum["items"]) == 7 and len(_eF["features"]) == 7 and all(f["geometry"]["type"] == "MultiPolygon" and f["properties"]["colour"].startswith("#") and "rings" not in f["properties"] for f in _eF["features"]),
      "the summary strips the rings; the GeoJSON carries them with a colour per kind")

print("change detection")
import changes as _ch
import numpy as _np
_crng = _np.random.default_rng(1)
_cpx, _cside = 256, 512.0                                                     # 2 m a pixel
_cfield = _np.zeros((4, _cpx, _cpx), "float32"); _cfield[0] = 60; _cfield[1] = 90; _cfield[2] = 50; _cfield[3] = 170
_cbefore = (_cfield + _crng.normal(0, 3, _cfield.shape)).astype("float32")
_cbefore[:, 20:40, 200:240] = _np.array([40, 60, 30, 20])[:, None, None]      # an existing pond
_cafter = _cbefore.copy()
_cafter[:, 60:100, 60:120] = _np.array([120, 110, 90, 140])[:, None, None]    # cleared to bright bare soil, on the tract
_cafter[:, 150:170, 150:190] = _np.array([230, 230, 230, 200])[:, None, None] # a white roof, off the tract
_cafter[:, 180:210, 30:70] = _np.array([40, 60, 30, 20])[:, None, None]       # a new pond, on the tract
_cafter[:, 120:126, 10:250] = _np.array([140, 130, 110, 120])[:, None, None]  # a road strip across both
_cafter[:, 20:40, 200:240] = _np.array([60, 90, 50, 170])[:, None, None]      # the old pond gone
_cafter[:, 200:240, 200:240] = _np.array([50, 80, 40, 90])[:, None, None]     # thinned brush: NDVI 0.48 → 0.29
_cafter[:, 5:8, 100:103] = _np.array([230, 230, 230, 200])[:, None, None]     # a 3 × 3 px roof — under the minimum mapping unit
_cafter = _np.clip(_cafter * 1.2 + 5, 0, 255).astype("float32")               # a camera's gain and offset
_cafter = _np.roll(_cafter, (3, -2), axis=(1, 2))                              # the orthophotos disagree by three pixels and two
_cb2, _cshift, _cpeak = _ch.coregister(_cbefore, _cafter)
check(_cshift == (-3, 2) and _cpeak > 0 and float(_np.abs(_cb2[:, 40:58, 10:250] - _np.clip(_cbefore * 1.2 + 5, 0, 255)[:, 40:58, 10:250]).max()) < 1e-3, f"phase correlation finds the shift and lays the later window on the earlier ({_cshift})")
_cb3, _cfits = _ch.normalise(_cbefore, _cb2)
check(all(abs(g - 0.833) < 0.01 and abs(o + 4.17) < 0.2 for g, o in _cfits), f"the gain and offset are fitted back over the pixels whose vegetation index did not move ({_cfits})")
_cmask = _np.zeros((_cpx, _cpx), bool); _cmask[:, :128] = True                 # the tract is the west half
_cr = _ch.compare(_cbefore, _cafter, _cside, _cmask)
_ck = {(p["kind"], p["on_tract"]): p for p in _cr["patches"]}
check(("hard", True) in _ck and abs(_ck[("hard", True)]["acres"] - 2.2) < 0.15 and ("water_new", True) in _ck and abs(_ck[("water_new", True)]["acres"] - 1.19) < 0.1 and ("water_gone", False) in _ck and ("cleared", False) in _ck and abs(_ck[("cleared", False)]["acres"] - 1.58) < 0.1,
      f"bright bare soil is a new hard surface, a pond is new water before it is clearing, a drained pond is water gone, thinned brush is cleared ({[(p['kind'], p['acres'], p['on_tract']) for p in _cr['patches']]})")
_croad = [p for p in _cr["patches"] if p["linear"]]
check(len(_croad) == 1 and _croad[0]["kind"] == "hard" and _croad[0]["elongation"] > 20 and _croad[0]["inside_share"] is not None and 0.4 < _croad[0]["inside_share"] < 0.6 and _croad[0]["on_tract"] is False,
      f"the road strip is one linear patch, half on the tract and so placed around it ({_croad and (_croad[0]['elongation'], _croad[0]['inside_share'])})")
check(not any(p["box"][1] <= 8 and p["box"][0] >= 98 and p["box"][2] <= 105 for p in _cr["patches"]), "a three-pixel roof is under the minimum mapping unit and dropped")
check(_cr["totals"]["on_tract"] == {"hard": _ck[("hard", True)]["acres"], "water_new": _ck[("water_new", True)]["acres"]} and _cr["totals"]["around_acres"] > _cr["totals"]["on_tract_acres"] and _cr["thresholds"]["ndvi"] == 0.1 and _cr["thresholds"]["k"] == 2.0,
      f"the totals split the tract from its surroundings; a noiseless pair sits on the threshold floor ({_cr['totals']})")
check(set(_cr["sensitivity"]) == {"1.5", "2.5"} and not _cr["fragile"] and _cr["sensitivity"]["1.5"]["on_tract_acres"] == _cr["sensitivity"]["2.5"]["on_tract_acres"], f"the count is re-run at k ± 0.5 and a count that holds is firm ({_cr['sensitivity']})")
_cr2 = _ch.compare(_cbefore, _cafter, _cside, None)
check(all(p["on_tract"] is None for p in _cr2["patches"]) and _cr2["totals"]["on_tract_acres"] == 0, "without an outline nothing is placed on the tract")
check(_ch.default_pair(["2012", "2014", "2016", "2018", "2020", "2022"]) == ("2012", "2022") and _ch.default_pair(["2008", "2010", "2022"]) == ("2010", "2022") and _ch.default_pair(["2022"]) is None,
      "the default pair is the latest year and the earliest within a decade, else the year before the latest")
check(_ch._months_apart("2012-06-25", "2022-06-10") == 0 and _ch._months_apart("2016-09-28", "2022-06-11") == 3 and _ch._months_apart("2020-01-05", "2018-12-01") == 1 and _ch._months_apart("x", "y") is None, "months apart in the calendar, round the year")
_cpng = _ch.render(_cbefore, _cb3, _cr["code"], _cside, ("2016-09-28", "2022-06-11"), [[(10, 10), (120, 10), (120, 120), (10, 120)]])
check(_cpng[:8] == b"\x89PNG\r\n\x1a\n" and len(_cpng) > 5000, "the three panels render as a PNG")
_cdir = _tf.mkdtemp()
_ch.scenes_by_year = lambda lon, lat, side: {"2016": [{"id": "s16", "date": "2016-09-28", "gsd": 1.0, "href": "x", "under": True}], "2020": [{"id": "s20", "date": "2020-10-28", "gsd": 0.6, "href": "y", "under": True}], "2022": [{"id": "s22", "date": "2022-06-11", "gsd": 0.6, "href": "z", "under": True}]}
_cbounds = (600000.0, 3400000.0, 600000.0 + _cside, 3400000.0 + _cside)
_ch.read4 = lambda scenes, lon, lat, side, px=768, crs=None, bounds=None: ((_cbefore if scenes[0]["id"] == "s16" else _cafter), _cbounds, "EPSG:32614")
_cm = _ch.build("Bell", "T-1", -97.45, 31.05, 16.0, outline=None, root=_cdir)
check(_cm and _cm["from"] == "2016" and _cm["to"] == "2022" and _cm["years"] == ["2016", "2020", "2022"] and _cm["season_months_apart"] == 3 and _cm["season_mismatch"] and _cm["shift_px"] == [-3, 2] and not _cm["outline"] and os.path.exists(_cm["png"]) and os.path.exists(_ch.paths("Bell", "T-1", _cdir)[1]),
      f"build picks the default pair, reads both years on one grid, flags the season and caches the image and its meta ({_cm and (_cm['from'], _cm['to'], _cm['season_months_apart'])})")
check(all("lon" in p and "lat" in p and abs(p["lat"] - 30.7) < 1.0 for p in _cm["patches"]), "each patch carries its centre in lon/lat")
_cf = _ch.facts(_cm)
check(_cf[0].startswith("change since NAIP 2016-09-28 → 2022-06-11") and "no outline held" in _cf[0] and any("3 months apart" in f for f in _cf) and any(f.startswith("sensitivity:") and ("a firm count" in f or "a fragile detection" in f) for f in _cf) and any(f"shifted {_cm['shift_m']:,.1f} m" in f for f in _cf) and abs(_cm["shift_m"] - 3.6056 * _cm["m_per_px"]) < 0.1,
      f"the facts: the change by kind, the season, the sensitivity, the shift ({_cf[0]})")
check(_ch.overlay(_cm) == {} and _ch.build("Bell", "T-1", -97.45, 31.05, 16.0, root=_cdir, fetch=False)["from"] == "2016" and _ch.build("Bell", "T-1", -97.45, 31.05, 16.0, root=_cdir, years=("2016", "2022"))["fetched"] == _cm["fetched"],
      "no outline, no overlay; the cache answers without a fetch and the same pair is not rebuilt")
_cm2 = _ch.build("Bell", "T-1", -97.45, 31.05, 16.0, root=_cdir, years=("2020", "2022"))
check(_cm2["from"] == "2020" and _cm2["to"] == "2022" and _cm2["season_months_apart"] == 4 and _ch.cached("Bell", "T-1", _cdir)["from"] == "2020", "another pair of years re-runs the comparison and replaces the cache")
check(_ch.build("Bell", "T-1", -97.45, 31.05, 16.0, root=_cdir, years=("2019", "2022"))["from"] == "2016", "a pair the archive does not hold falls back to the default")
_cmeta = dict(_cm, outline=True, totals={"on_tract": {"hard": 2.2, "cleared": 3.1}, "around": {"water_new": 1.2}, "on_tract_acres": 5.3, "around_acres": 1.2}, fragile=True, patches=[{"kind": "hard", "label": "New hard surface", "acres": 2.2, "on_tract": True, "linear": True}])
_cf2 = _ch.facts(_cmeta); _co = _ch.overlay(_cmeta)
check(_cf2[0].startswith("change on the tract since NAIP") and "new hard surface 2.2, cleared or graded 3.1 — 5.3 acres in 1 patch" in _cf2[0] and any(f.startswith("around the tract") and "new water 1.2" in f for f in _cf2) and any("1 linear patch on the tract" in f for f in _cf2) and any("a fragile detection" in f for f in _cf2)
      and _co["change.on_tract_acres"] == 5.3 and _co["change.kinds"] == ["new hard surface", "cleared or graded"] and _co["change.hard_acres"] == 2.2 and _co["change.fragile"] and _co["change.from"] == "2016",
      f"with an outline the facts and the overlay split the tract from its surroundings and carry the caveats ({_cf2[0]})")
check("scenes" not in _ch.summary(_cm) and "png" not in _ch.summary(_cm) and _ch.summary(None) is None and _ch.facts(None) == [] and "not a survey" in _ch.alt_text(_cmeta, "Bell", "T-1") and "5.3 acres of change on the tract" in _ch.alt_text(_cmeta, "Bell", "T-1"),
      "the summary strips the scene ids and the path; the alt text says what the panels show")

print("value ledger")
import values as _vl
_vrec = {"parcel.gross_acres": 630.0, "parcel.land_value": 7_182_000.0, "parcel.ag_market_value": 9_450_000.0, "parcel.taxroll_asof": "2025"}
_vres = {"residual": [9_000_000, 12_000_000, 18_000_000], "label": "Maximum land basis about $12.0M"}          # costs.residual's own shape: low, central, high
_L0 = _vl.ledger(_vrec, None, _c0, _vres)
_k0 = [e["kind"] for e in _L0["entries"]]
check(_k0[:2] == ["assessed", "assessed"] and "asking" not in _k0 and "transaction" not in _k0 and _k0.count("modeled") >= 3 and _L0["entries"][0]["value"] == 7_182_000 and _L0["entries"][0]["per_acre"] == 11400 and _L0["entries"][0]["verified"]
      and _L0["entries"][1]["label"].startswith("District market value") and any(e["label"].startswith("Estimated acquisition (assessed") for e in _L0["entries"]) and any(e["label"].startswith("Comparable implied value (roll") for e in _L0["entries"])
      and any(e["label"].startswith("Residual land value") and e["value"] == 12_000_000 and e["low"] == 9_000_000 for e in _L0["entries"]),
      f"on the roll alone the ledger holds the two assessed figures and Acre's modeled ones, each labelled ({[(e['kind'], e['label'][:28]) for e in _L0['entries']]})")
check(_L0["summary"]["tier"] == "ASSESSED" and _L0["summary"]["headline"].startswith("no price on file beyond the roll") and _L0["summary"]["against_residual"].startswith("the comparable implied value ($14.18M) exceeds the central residual ($12.00M)") and "fits inside the high case ($18.00M)" in _L0["summary"]["against_residual"],
      f"the summary names the tier and places the modeled figure against the residual ({_L0['summary']['against_residual']})")
_vf0 = _vl.facts(_L0)
check(_vf0[0].startswith("assessed: assessed land value $7.18M ($11,400/ac)") and "a value for taxation, not a price" in _vf0[0] and any(f.startswith("modeled:") and "residual land value" in f for f in _vf0) and any(f.startswith("no listing, no sale") for f in _vf0),
      f"the facts: one line per kind, and the missing evidence named ({_vf0[0][:80]})")
_vmk = {"asking": 8_820_000.0, "asking_source": "LandWatch listing", "asking_licence": "licensed:landwatch-2026", "asking_date": "2026-08-01", "last_sale": 5_000_000.0, "last_sale_date": "2019-03-01", "last_sale_source": "Bastrop County deed records",
        "comps": [{"price_per_acre": 22_500.0, "date": "2025-02-01", "acres": 400.0, "distance_mi": 4.1, "source": "Title company", "licence": "licensed:title-2026"}, {"price_per_acre": 21_000.0, "date": "2024-11-15", "acres": 250.0, "distance_mi": 2.0, "source": "Title company", "licence": "licensed:title-2026"},
                  {"price_per_acre": 24_000.0, "date": "2025-06-30", "acres": 610.0, "distance_mi": 6.5, "source": "Title company", "licence": "licensed:title-2026"}]}
_L1 = _vl.ledger(_vrec, _vmk, _pc.price_card(_tgt, _vmk, dev_score=91.0), _vres)
_e1 = {e["label"]: e for e in _L1["entries"]}
check(_e1["Asking price"]["value"] == 8_820_000 and _e1["Asking price"]["per_acre"] == 14000 and _e1["Asking price"]["licence"] == "licensed:landwatch-2026" and not _e1["Asking price"]["verified"] and _e1["Asking price"]["date"] == "2026-08-01",
      "the asking price carries its source, licence and date and is never called verified")
check(_e1["Last sale of this parcel"]["verified"] and "recorded instrument" in _e1["Last sale of this parcel"]["basis"] and _e1["Comparable closed sales (3)"]["per_acre"] == 22500 and _e1["Comparable closed sales (3)"]["value"] == round(22_500 * 630) and _e1["Comparable closed sales (3)"]["verified"]
      and _e1["Comparable closed sales (3)"]["date"] == "2024-11 to 2025-06" and "within 6.5 mi" in _e1["Comparable closed sales (3)"]["basis"] and _e1["Comparable closed sales (3)"]["n"] == 3 and _e1["Comparable closed sales (3)"]["low_per_acre"] == 21000,
      "a deed-record sale is verified; the comps carry their median, their span of dates, their reach and their count")
check("Comparable implied value (roll neighbours)" not in _e1 and "Estimated acquisition (assessed × an assumed factor)" not in _e1 and _L1["summary"]["tier"] == "CLOSED_SALES" and _L1["summary"]["headline"].startswith("asking $8.82M · last sale $5.00M (2019-03) · 3 closed comps — evidence tier CLOSED_SALES")
      and _L1["summary"]["against_residual"].startswith("the asking price ($8.82M) sits under the central residual ($12.00M)") and _L1["summary"]["verified_transaction"],
      f"with real evidence the modeled stand-ins drop out, the tier rises and the asking is placed against the residual ({_L1['summary']['headline']})")
_L2 = _vl.ledger(_vrec, dict(_vmk, asking=20_000_000.0, last_sale_source="a broker's recollection", last_sale_licence=None), _pc.price_card(_tgt, dict(_vmk, asking=20_000_000.0), dev_score=91.0), _vres)
check(_L2["summary"]["against_residual"].startswith("the asking price ($20.00M) exceeds the central residual") and "does not carry it" in _L2["summary"]["against_residual"] and not {e["label"]: e for e in _L2["entries"]}["Last sale of this parcel"]["verified"] and not _L2["summary"]["verified_transaction"],
      "an asking above the residual is said to be above it; a sale on a recollection is reported, not verified")
_vf1 = _vl.facts(_L1)
check(any(f.startswith("asking: asking price $8.82M ($14,000/ac) — LandWatch listing, 2026-08-01 (licensed:landwatch-2026)") for f in _vf1) and any(f.startswith("transaction: last sale of this parcel $5.00M") and "; verified" in f and "comparable closed sales (3)" in f for f in _vf1) and not any(f.startswith("no listing") for f in _vf1),
      f"the facts name each figure's source, date and licence ({[f[:60] for f in _vf1]})")
check(_vl.ledger({}, None, {"tier": None, "why_none": "no acreage on record"}, None)["entries"] == [] and _vl.facts(_vl.ledger({}, None, None)) == [] and _vl.verified("County clerk instrument 2024-1234", None) and not _vl.verified("a neighbour said", None) and _vl.verified("MLS", "licensed:mls-2026"),
      "nothing on file, nothing in the ledger; verification is a licence or a recorded instrument")
check(_vl._residual_mid({"residual": {"low": 1.0, "mid": 2.0, "high": 3.0}}) == (2.0, 1.0, 3.0) and _vl._residual_mid({"residual": [1, 2, 3]}) == (2.0, 1.0, 3.0) and _vl._residual_mid({"why_none": "no budget"}) == (None, None, None), "the residual's central figure is read from either shape, and a missing residual is none")

print("incentives engine")
_iroot = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _iroot not in sys.path:
    sys.path.insert(0, _iroot)
import readiness as _rdi, costs as _ci, incentives as _inc
_irec = dict(_rdi.DEMO, **{"parcel.county": "Bell", "parcel.school_district": "Temple ISD", "parcel.county_pop_2024": 400000, "parcel.land_value": 4_000_000.0})
_irates = {"county": 0.3317, "isd": 1.1372, "city": None, "year": 2025}
_it = dict(_rdi.TARGETS["data_center"], use="data_center", load_mw=150.0); _ib = _ci.budget(_irec, _it); _ir = _ci.residual(_irec, _it, _ib)
_I = _inc.build(_irec, _it, _ib, _ir, rates=_irates)
_ik = {p["key"]: p for p in _I["programs"]}
_f10 = _inc.pv_factor(0.08, 10)
check(abs(_f10 - 6.7101) < 0.001 and _inc.pv_factor(0.0, 5) == 5.0, "the present value of a ten-year stream at 8% is 6.71 years' worth; at no discount it is the years")
check(_I["improvements"] == [1_200_000_000, 1_800_000_000] and "a MW" in _I["improvements_basis"] and _I["jobs"] == [45, 75] and _I["investment"][0] == _I["budget_total"][0] + 1_200_000_000,
      f"a data center's improvements come from the rule per MW, its jobs from the load, and the investment adds the site basis ({_I['improvements']}, {_I['jobs']})")
check(_ik["dc_sales_tax"]["status"] == "likely" and _ik["dc_sales_tax"]["value"] == [round(1.2e9 * 0.5 * 0.0625), round(1.8e9 * 0.65 * 0.0625)] and _ik["ch312_county"]["status"] == "likely"
      and _ik["ch312_county"]["value"] == [round(1.2e9 * 0.3317 / 100 * 0.5 * _f10), round(1.8e9 * 0.3317 / 100 * 1.0 * _f10)] and "Bell County's 0.3317 per $100" in _ik["ch312_county"]["valued_how"],
      f"the sales-tax exemption is the state rate on the equipment share; the county abatement is the county's rate on the improvements at 50–100% for ten years, discounted ({_ik['dc_sales_tax']['value']}, {_ik['ch312_county']['value']})")
check(_ik["jeti"]["status"] == "uncertain" and _ik["jeti"]["value"] is None and "not one of the Act's named categories" in _ik["jeti"]["why"] and _ik["ch312_city"]["status"] == "not_eligible" and "Temple's ETJ" in _ik["ch312_city"]["why"]
      and _ik["type_ab_edc"]["status"] == "not_eligible" and _ik["texas_capital_fund"]["status"] == "not_eligible" and _ik["opportunity_zone"]["status"] == "not_eligible" and _ik["ch313"]["status"] == "expired",
      "JETI is uncertain for a data center and not valued; a city's programmes stop at its limits; a big county is not rural; no zone stamped, no zone; Chapter 313 is expired")
check(_ik["ez_refund"]["value"] == [45 * 7500, 75 * 7500] and "triple jumbo" in _ik["ez_refund"]["valued_how"] and _ik["skills_fund"]["value"] == [45_000, 150_000] and _ik["tef"]["status"] == "discretionary" and _ik["tef"]["value"] == [45 * 2000, 75 * 8000] and "tef" not in _I["valued"] and "tef" in _I["discretionary_valued"],
      "the Enterprise Zone refund reads the investment tier and the jobs; the training grant the jobs; the Enterprise Fund is valued but left out of the total as discretionary")
check(_I["pv"] == [round(sum(_ik[k]["value"][0] for k in ("dc_sales_tax", "ch312_county", "ez_refund", "skills_fund"))), round(sum(_ik[k]["value"][1] for k in ("dc_sales_tax", "ch312_county", "ez_refund", "skills_fund")))]
      and _I["net_effective"] == [_I["investment"][0] - _I["pv"][1], _I["investment"][1] - _I["pv"][0]] and _I["net_per_mw"][0] == round(_I["net_effective"][0] / 150) and 0.02 < _I["share_of_investment"][0] < _I["share_of_investment"][1] < 0.12,
      f"the total is the likely programmes' present value; the net is the whole investment less it, the low net pairing the high incentives ({_I['pv']}, {_I['share_of_investment']})")
_if = _inc.facts(_I)
check(_if[0].startswith("incentives in reach (Bell County, Temple's ETJ, Temple ISD): Data center sales and use tax exemption $37.5M–$73.1M") and _if[1].startswith("net effective development cost") and "site basis" in _if[1] and any(f.startswith("uncertain: JETI") for f in _if) and any(f.startswith("to ask for:") and "Chapter 380" in f for f in _if),
      f"the facts: the programmes in reach with their values, the net against the investment, the uncertain, the ones to ask for ({_if[0][:90]})")
_it2 = dict(_rdi.TARGETS["industrial"], use="industrial"); _ib2 = _ci.budget(_irec, _it2); _ir2 = _ci.residual(_irec, _it2, _ib2)
_I2 = _inc.build(_irec, _it2, _ib2, _ir2, rates=_irates); _ik2 = {p["key"]: p for p in _I2["programs"]}
_v = _ir2["vertical"]
check(_I2["improvements"] == [round(_v[0]), round(_v[1])] and _I2["improvements_basis"] == "the residual's vertical cost" and _ik2["jeti"]["status"] == "likely"
      and _ik2["jeti"]["value"] == [round(_v[0] * 1.1372 / 100 * 0.75 * 0.5 * _f10), round(_v[1] * 1.1372 / 100 * 0.75 * 0.5 * _f10)] and _ik2["ez_refund"]["value"] == [2_500_000, 2_500_000] and _ik2["skills_fund"]["value"] == [1_000_000, 1_000_000] and _ik2["dc_sales_tax"]["status"] == "not_eligible" and _ik2["freeport"]["status"] == "discretionary",
      f"an industrial program's improvements are the residual's build; JETI values the district's M&O tax on half the value for ten years; the refund caps at 500 jobs and the training grant at $1M ({_ik2['jeti']['value']})")
_it3 = dict(_rdi.TARGETS["residential"], use="residential"); _ib3 = _ci.budget(_irec, _it3); _ir3 = _ci.residual(_irec, _it3, _ib3)
_I3 = _inc.build(_irec, _it3, _ib3, _ir3, rates=_irates)
check(_I3["pv"] == [0, 0] and _I3["valued"] == [] and _inc.facts(_I3)[0].startswith("no incentive the platform can value in reach") and all(p["status"] in ("not_eligible", "expired", "discretionary") for p in _I3["programs"]),
      "a residential program reaches none of the valued programmes and the facts say so")
_irec2 = dict(_irec, **{"parcel.in_city": "Temple", "parcel.opportunity_zone": "urban", "parcel.county_pop_2024": 60000})
_I4 = _inc.build(_irec2, _it2, _ib2, _ir2, rates=dict(_irates, city=0.6999)); _ik4 = {p["key"]: p for p in _I4["programs"]}
check(_ik4["ch312_city"]["status"] == "likely" and _ik4["ch312_city"]["value"][1] == round(_v[1] * 0.6999 / 100 * 1.0 * _f10) and _ik4["jeti"]["value"][0] == round(_v[0] * 1.1372 / 100 * 0.75 * 0.75 * _f10) and "halved in the opportunity zone" in _ik4["jeti"]["terms"]
      and _ik4["opportunity_zone"]["status"] == "eligible" and _ik4["opportunity_zone"]["value"] is None and _ik4["texas_capital_fund"]["status"] == "likely" and _ik4["texas_capital_fund"]["value"] == [250000.0, 1500000.0] and _ik4["type_ab_edc"]["status"] == "discretionary" and _I4["jurisdiction"]["tier"]["investment"] == 20_000_000,
      "inside a city in an opportunity zone in a small county: the city abates too, JETI limits three quarters at halved thresholds, the zone is eligible and unvalued, the rural infrastructure grant and the EDC open up, the tier is the lowest")
_I5 = _inc.build({"parcel.county": "Nowhere", "parcel.gross_acres": 100.0}, _it2, _ib2, _ir2, rates={})
_ik5 = {p["key"]: p for p in _I5["programs"]}
check(_ik5["ch312_county"]["status"] == "likely" and _ik5["ch312_county"]["value"] is None and "not matched" in _ik5["ch312_county"]["why"] and _ik5["jeti"]["value"] is None and "ch312_county" not in _I5["valued"],
      "a county or district whose rate is not matched leaves its programme likely and unvalued, never guessed")
check(_inc.jobs_for("data_center", {"jobs": 100}, None, _inc.programs()) == ([100.0, 100.0], "the ask's own figure") and _inc.jobs_for("data_center", {"load_mw": 10}, None, _inc.programs())[0] == [20.0, 20.0], "the ask's own jobs win; a small campus keeps the floor")
_cmp = _inc.compare([_I, _I4])
check(len(_cmp) == 2 and _cmp[0]["county"] == "Bell" and _cmp[0]["net_per_mw"] == _I["net_per_mw"] and "Data center sales and use tax exemption" in _cmp[0]["in_reach"] and _cmp[1]["city"] == "Temple" and _cmp[1]["opportunity_zone"] == "urban" and "Texas Enterprise Fund (deal-closing grant)" in _cmp[1]["ask"],
      "the comparison rows carry the jurisdiction, the programmes in reach and to ask for, and the net")
_iln = _inc.lines(_I)
check(len(_iln) == len([p for p in _I["programs"] if p["status"] not in ("not_eligible", "expired")]) and _iln[0].startswith("Data center sales and use tax exemption — Likely eligible:") and "Ask: the Comptroller" in _iln[0], "the memo's lines name each programme in reach with its basis and whom to ask")
check(_inc.facts(None) == [] and _inc.lines(None) == [] and all(p.get("checked") for p in _inc.programs()["programs"]) and all(p.get("authority") for p in _inc.programs()["programs"]), "no block, no lines; every programme in the file carries its authority and the day it was checked")

print("power economics")
import power_econ as _pe
_pz = lambda u, lon, lat=31.0: _pe.zone_for({"parcel.electric_utility": u, "location.lon": lon, "location.lat": lat})
check(_pz("Centerpoint Energy", -95.4)["zone"] == "LZ_HOUSTON" and _pz("Magic Valley Electric Coop Inc", -98.0, 26.2)["zone"] == "LZ_SOUTH" and _pz("Austin Energy / Pedernales Electric Coop, Inc", -97.7)["zone"] == "LZ_AEN" and _pz("City Of San Antonio", -98.5)["zone"] == "LZ_CPS"
      and _pz("Oncor Electric Delivery Company LLC / Pedernales Electric Coop, Inc", -97.45)["zone"] == "LZ_LCRA" and _pz("Oncor Electric Delivery Company LLC / United Electric Coop Service Inc", -97.45)["zone"] == "LZ_NORTH" and _pz("Oncor Electric Delivery Company LLC", -102.1, 31.9)["zone"] == "LZ_WEST" and _pz("Fayette Electric Coop, Inc / Bluebonnet Electric Coop, Inc", -97.3)["zone"] == "LZ_LCRA" and _pz("Trinity Valley Elec Coop Inc", -96.0, 32.6)["zone"] == "LZ_RAYBN",
      "the zone follows the utility that serves the meter — the more specific of a pair first — and Oncor west of the 100th meridian is the West")
check(_pz("Rio Grande Electric Coop, Inc / El Paso Electric Co", -106.3, 31.8)["grid"] == "WECC" and _pz("Southwestern Public Service Co / Rita Blanca Electric Coop, Inc", -102.0, 35.5)["grid"] == "SPP" and _pz("Entergy Texas Inc", -94.4, 30.3)["grid"] == "MISO" and _pz("Entergy Texas Inc", -94.4, 30.3)["zone"] is None and "MISO" in _pz("Entergy Texas Inc", -94.4, 30.3)["note"],
      "El Paso, the Panhandle and Southeast Texas are named as outside ERCOT with no zone")
_pseam = _pz("Centerpoint Energy / Entergy Texas Inc", -95.3, 30.1)
check(_pseam["grid"] == "ERCOT" and _pseam["zone"] == "LZ_HOUSTON" and "near the seam" in _pseam["basis"] and _pz("Centerpoint Energy / Entergy Texas Inc", -94.6, 30.1)["grid"] == "MISO" and "side of the seam" in _pz("Centerpoint Energy / Entergy Texas Inc", -94.6, 30.1)["basis"],
      "a pair across the seam is placed by the location — Houston's side keeps the zone, Beaumont's side is MISO — and both say the utility that answers the capacity request settles it")
check(_pz("", -95.3, 29.8)["zone"] == "LZ_HOUSTON" and _pz("", -103.0, 31.5)["zone"] == "LZ_WEST" and _pz("", -98.2, 27.5)["zone"] == "LZ_SOUTH" and _pz("", -97.0, 32.8)["zone"] == "LZ_NORTH" and "no utility" in _pz("", -97.0, 32.8)["basis"] and _pe.zone_for({})["zone"] == "LZ_NORTH",
      "without a utility the location places the zone, and nothing at all is the North, said so")
_pA = _pe.assumptions()
_hourly = [20.0] * 24; _hourly[14:19] = [60.0] * 5
_pP = {"prices": {"2024": {"LZ_NORTH": {"mean": 30.0, "p50": 22.0, "p95": 80.0, "max": 5000.0, "min": -20.0, "share_neg": 0.05, "share_gt100": 0.02, "share_gt1000": 0.001, "monthly": [30.0] * 12, "summer_hourly": _hourly, "intervals": 35000},
                           "HB_NORTH": {"mean": 31.0, "p50": 22.0, "p95": 81.0, "max": 5000.0, "min": -20.0, "share_neg": 0.05, "share_gt100": 0.02, "share_gt1000": 0.001, "monthly": [31.0] * 12, "summer_hourly": _hourly, "intervals": 35000}},
                  "2025": {"LZ_NORTH": {"mean": 40.0, "p50": 30.0, "p95": 90.0, "max": 4000.0, "min": -10.0, "share_neg": 0.03, "share_gt100": 0.03, "share_gt1000": 0.002, "monthly": [40.0] * 12, "summer_hourly": _hourly, "intervals": 35000}}},
       "mix": {"2025": {"share": {"gas": 0.4, "wind": 0.24, "solar": 0.14, "coal": 0.13, "nuclear": 0.08, "hydro": 0.001}, "renewable_share": 0.381}},
       "retail_tx_industrial": [{"period": "2026-06", "cents_per_kwh": 6.5, "gwh": 14000.0}, {"period": "2026-05", "cents_per_kwh": 6.7, "gwh": 14000.0}], "meta": {"prices": "test", "retrieved": "2026-09-08"}}
_prec = {"parcel.county": "Bell", "parcel.electric_utility": "Oncor Electric Delivery Company LLC", "location.lon": -97.45, "location.lat": 31.05, "parcel.gross_acres": 400.0, "parcel.grid_upgrade": "Temple 345kV — Oncor, 345 kV, Planned, in service 2027", "parcel.grid_upgrade_m": 4200.0, "parcel.grid_upgrades_10mi": 3, "parcel.grid_upgrade_asof": "2026-08"}
_pt = {"use": "industrial", "load_mw": 30.0}
_pb = _pe.build(_prec, _pt, A=_pA, P=_pP, q={"Bell": {"queue_mw": 3098, "ia_mw": 1278, "queue_n": 13, "ia_n": 8, "fuel_mw": {"battery": 1539, "solar": 922, "gas": 637}, "cod_first": "2026-06", "cod_median": "2028-07", "top": {"name": "Riviera Gas"}}})
_ps = {s["kind"] + (s["year"] or ""): s for s in _pb["scenarios"]}
_mwh_lo, _mwh_hi = 30 * 8760 * 0.45, 30 * 8760 * 0.65
_m25 = _ps["market2025"]
check(_pb["zone"] == "LZ_NORTH" and _pb["latest_year"] == "2025" and sorted(_pb["prices_by_year"]) == ["2024", "2025"] and _pb["prices_by_year"]["2024"]["hub_mean"] == 31.0 and _pb["prices_by_year"]["2024"]["summer_peak_mean"] == 60.0 and _pb["prices_by_year"]["2025"]["north_mean"] == 40.0,
      f"the block carries each year's zone statistics, the hub and the North beside them, and the summer afternoon mean ({_pb['prices_by_year']['2024']})")
check(_m25["mwh"] == [round(_mwh_lo), round(_mwh_hi)] and _m25["energy"] == [round(_mwh_lo * 40), round(_mwh_hi * 40)] and _m25["ancillary_and_retail"] == [round(_mwh_lo * 3), round(_mwh_hi * 8)] and _m25["transmission_4cp"] == [round(30000 * 55), round(30000 * 80)] and _m25["delivery"] == [round(30000 * 12), round(30000 * 36)]
      and _m25["total"] == [_m25["energy"][0] + _m25["ancillary_and_retail"][0] + _m25["transmission_4cp"][0] + _m25["delivery"][0], _m25["energy"][1] + _m25["ancillary_and_retail"][1] + _m25["transmission_4cp"][1] + _m25["delivery"][1]] and _m25["per_mwh"] == [round(_m25["total"][0] / _mwh_hi, 2), round(_m25["total"][1] / _mwh_lo, 2)],
      f"a market year prices the load's energy at the zone's mean, the ancillary and retail adders, the 4CP charge on the full load and the delivery, a low and a high ({_m25['total']}, {_m25['per_mwh']})")
_pm = _ps["managed2025"]; _pp = _ps["ppa2025"]
check(_pm["transmission_4cp"] == [round(30000 * 55 * 0.2), round(30000 * 80 * 0.7)] and _pm["total"][0] < _m25["total"][0] and _pm["energy"] == _m25["energy"] and _pp["energy_per_mwh"] == [round(0.7 * 28 + 0.3 * 40 + 5, 2), round(0.7 * 55 + 0.3 * 40 + 12, 2)] and "70%" in _pp["basis"],
      f"the managed scenario avoids 30–80% of the transmission charge for a plant; the PPA prices 70% of the energy at the wind or solar range plus firming ({_pm['transmission_4cp']}, {_pp['energy_per_mwh']})")
check(len(_pb["scenarios"]) == 4 and [s["kind"] for s in _pb["scenarios"]] == ["market", "market", "managed", "ppa"] and _pe.build(_prec, {"use": "land", "load_mw": 0.0}, A=_pA, P=_pP)["scenarios"] == [], "two market years, the managed and the PPA; no load, no scenarios")
_pdc = _pe.build(_prec, {"use": "data_center", "load_mw": 150.0}, A=_pA, P=_pP)
check(_pdc["scenarios"][0]["mwh"] == [round(150 * 8760 * 0.8), round(150 * 8760 * 0.9)] and next(s for s in _pdc["scenarios"] if s["kind"] == "managed")["transmission_4cp"][1] == round(150000 * 80), "a campus runs at 80–90% and avoids at most 30% of the 4CP charge")
_pf = _pe.facts(_pb)
check(_pf[0].startswith("North load zone (LZ_NORTH, Oncor Electric Delivery Company LLC serves the meter") and "2024 $30, 2025 $40 per MWh" in _pf[0] and "95th percentile $90" in _pf[0] and any("summer afternoons" in f and "$60/MWh against the year's $40" in f for f in _pf)
      and any(f.startswith("30 MW at this site on the 2025 market") for f in _pf) and any("4CP-managed" in f and "renewable PPA" in f for f in _pf) and any("6.60 ¢/kWh" in f for f in _pf) and any("queued to connect in Bell County: 3,098 MW" in f for f in _pf) and any(f.startswith("congestion (LZ_NORTH") for f in _pf) and any("Temple 345kV" in f and "2.6 mi" in f for f in _pf),
      f"the facts: the zone's years, the summer shape, the load's cost, the alternatives, the retail check, the queue, the congestion and the nearest project ({_pf[0][:80]})")
check(not any("the zone settled" in f for f in _pf) and any("the zone settled" in f for f in _pe.facts(_pe.build(dict(_prec, **{"parcel.electric_utility": "Centerpoint Energy", "location.lon": -95.4, "location.lat": 29.8}), _pt, A=_pA, P=dict(_pP, prices={"2025": {"LZ_HOUSTON": dict(_pP["prices"]["2025"]["LZ_NORTH"], mean=43.5), "LZ_NORTH": _pP["prices"]["2025"]["LZ_NORTH"]}})))),
      "the North says nothing about itself; another zone is placed against the North")
_pl_syn = [{"lon": -97.4, "lat": 31.1, "name": "A", "mw": 600.0, "tech": "gas", "techs": {"gas": 600.0}, "ba": "ERCO"}, {"lon": -97.6, "lat": 31.3, "name": "B", "mw": 200.0, "tech": "wind", "techs": {"wind": 200.0}, "ba": "ERCO"},
           {"lon": -97.45, "lat": 31.05, "name": "tiny", "mw": 2.0, "tech": "solar", "techs": {"solar": 2.0}, "ba": "ERCO"}, {"lon": -99.0, "lat": 31.0, "name": "far", "mw": 900.0, "tech": "coal", "techs": {"coal": 900.0}, "ba": "ERCO"}]
_pns = _pe.mix_nearby(-97.45, 31.05, 50, pl=_pl_syn)
check(_pns["n"] == 3 and _pns["total_mw"] == 802 and _pns["mw"]["gas"] == 600 and [p["name"] for p in _pns["nearest"]] == ["A", "B"] and _pns["renewables_nearest"][0]["name"] == "B" and _pns["balancing_authorities"] == ["ERCO"] and abs(_pns["renewable_share"] - 202 / 802) < 1e-3,
      f"the plants within the radius are counted by technology, the nearest named at five megawatts or more, the far one left out ({_pns['n']}, {_pns['mw']})")
_pnb = _pb["mix_nearby"]
if _pe.plants():                                                       # the EIA-860 file is derived data kept out of git; the real read is checked where it is on the box
    check(_pnb and _pnb["n"] > 20 and _pnb["total_mw"] > 3000 and all(p["mw"] >= 5 for p in _pnb["nearest"]) and _pnb["balancing_authorities"] == ["ERCO"] and 0 < _pnb["renewable_share"] < 1 and any("within 50 miles" in f and "plants" in f for f in _pf),
          f"the plants within fifty miles are counted by technology from EIA-860, the nearest named at five megawatts or more ({_pnb['n']}, {_pnb['mw']})")
else:
    print("  [SKIP] the EIA-860 plants file is not on this box; the mix within a radius is checked on the synthetic list above")
_pout = _pe.build({"parcel.electric_utility": "Entergy Texas Inc", "location.lon": -94.4, "location.lat": 30.3, "parcel.county": "Jefferson"}, _pt, A=_pA, P=_pP)
check(_pout["grid"] == "MISO" and _pout["zone"] is None and _pout["scenarios"] == [] and _pe.facts(_pout)[0].startswith("outside ERCOT") and _pe.summary(_pout)["zone"] is None, "outside ERCOT there is no zone, no scenario, and the facts say which grid")
check(_pe.facts(_pe.build(_prec, _pt, A=_pA, P={"prices": {}}))[0].startswith("no zone prices on file"), "without the price file the facts say to build it")
_psum = _pe.summary(_pb)
check(_psum["zone"] == "LZ_NORTH" and _psum["latest_year"] == "2025" and _psum["mean"] == 40.0 and _psum["annual_total"] == _m25["total"] and _psum["queue_mw"] == 3098 and _pe.summary(None) is None, "the comparison row carries the zone, the latest mean, the base year's cost and the queue")
_preal = _pe.prices()
check(_preal is not None and set(_preal["prices"]) >= {"2022", "2023", "2024", "2025"} and _preal["prices"]["2024"]["LZ_NORTH"]["mean"] == 26.41 and _preal["prices"]["2024"]["LZ_WEST"]["mean"] > _preal["prices"]["2024"]["LZ_NORTH"]["mean"] and _preal["prices"]["2022"]["LZ_NORTH"]["intervals"] >= 35000 and len(_preal["prices"]["2024"]["LZ_NORTH"]["summer_hourly"]) == 24
      and _preal["mix"]["2024"]["share"]["gas"] > 0.4 and _preal["retail_tx_industrial"][0]["cents_per_kwh"] > 5 and "ERCOT" in _preal["meta"]["prices"],
      f"the committed price file holds ERCOT's own years: the North averaged $26.41 in 2024 and the West sat above it ({_preal and {y: _preal['prices'][y]['LZ_NORTH']['mean'] for y in sorted(_preal['prices'])}})")
check(abs(_pe._mi(-97.0, 31.0, -98.0, 31.0) - 59.3) < 1.0 and _pe._mi(-97.0, 31.0, -97.0, 31.0) == 0.0, "the distance is great-circle miles")


# ---- the acquisition CRM and the offer generator (item 18) -------------------
print("\nacquisition CRM and offer generator")
import offers as _of                                                     # noqa: E402
_osite = {"county": "Bell", "apn": "DEMO-1",
          "overview": {"acres": 400.0, "land_value": 3_000_000.0, "electric_utility": "Oncor", "gcd": "Clearwater UWCD", "in_city": "NONE", "etj_of": "Temple", "highway_m": 120.0, "sfha_fraction": 0.12, "special_appraisal": "open-space"},
          "target": {"use": "data_center", "load_mw": 150.0, "water_afy": 1500.0, "label": "Data center"},
          "price": {"estimated_acquisition": {"value": 8_000_000.0, "basis": "roll × 2.0 (ASSESSED)"}, "comparable_implied_value": {"value": 9_500_000.0}},
          "residual": {"residual": [10_000_000, 14_000_000, 18_000_000], "program": "150 MW campus"}, "verifications": [], "encumbrances": {"encumbered_acres": 11.3}}
_sg = _of.suggest(_osite)
check(_sg["price"] == 7_200_000 and _sg["per_acre"] == 18_000 and _sg["anchor"] == 8e6 and _sg["ceiling"] == 14e6 and not _sg["over_ceiling"] and _sg["walk_away"] == 9_200_000,
      f"the opening sits a tenth under the price card's anchor, under the residual's ceiling, with the walk-away at the lowest of the ceiling, the implied value and 115% of the anchor ({_sg['price']:,.0f}, walk {_sg['walk_away']:,.0f})")
check(_sg["earnest"] == 70_000 and _sg["option_fee"] == 18_000 and _sg["feasibility_days"] == 150 and _sg["closing_days"] == 30 and _sg["expires_days"] == 10 and _sg["extensions"]["count"] == 2,
      f"earnest 1% to the nearest $5,000, the option fee a quarter of a percent, 150 days' feasibility for a campus, closing 30 days after ({_sg['earnest']:,.0f} / {_sg['option_fee']:,.0f})")
_ck = [c["key"] for c in _sg["contingencies"]]
check(_ck[:4] == ["title", "feasibility", "environmental", "minerals"] and {"power", "water", "plat", "access", "rollback", "flood", "easements"} <= set(_ck) and "zoning" not in _ck and "acreage" not in _ck,
      f"the contingencies read the facts: the utility's study, the district's path, the ETJ plat, TxDOT, the rollback, the floodplain and the corridors ({_ck})")
_ck2 = [c["key"] for c in _of.contingencies({**_osite, "verifications": [{"kind": "power", "status": "verified"}, {"kind": "water", "status": "verified"}], "overview": {**_osite["overview"], "in_city": "Temple", "etj_of": "NONE", "highway_m": 900.0}})]
check("power" not in _ck2 and "water" not in _ck2 and "zoning" in _ck2 and "plat" not in _ck2 and "access" not in _ck2, f"a verified answer drops its contingency; inside the city it is zoning, not a plat; no highway, no TxDOT ({_ck2})")
_sg2 = _of.suggest({**_osite, "residual": {"residual": [4_000_000, 5_000_000, 6_000_000], "program": "x"}})
check(_sg2["over_ceiling"] and _sg2["price"] == 4_250_000 and _sg2["walk_away"] == 5_000_000 and "sits under the market's figure" in " ".join(_sg2["lines"]), f"a ceiling under the anchor pulls the opening 15% under the ceiling and says the deal needs the owner at the program's price ({_sg2['price']:,.0f})")
_sg3 = _of.suggest({**_osite, "price": {}, "residual": {}})
check(_sg3["price"] == 2_700_000 and "assessed land value" in _sg3["anchor_basis"] and _sg3["ceiling"] is None, "with no market evidence the roll's land value anchors the opening and says so")
_sg4 = _of.suggest({"overview": {"acres": 10.0}, "target": {}, "price": {}})
check(_sg4["price"] is None and _sg4["why_none"] and _sg4["contingencies"], "no value on the roll: no opening, and the reason")
_L = _of.letter("loi", _osite, _sg, buyer="Acme Data Centers")
check("not binding" in _L and "To: the owner of record" in _L and "$7,200,000 ($18,000 an acre)" in _L and "Earnest money: $70,000" in _L and "150 days" in _L and "Utility capacity" in _L and "Acme Data Centers" in _L and "open for 10 business days" in _L and "Program: Data center, 150 MW" in _L,
      "the LOI carries the price and the per-acre figure, the earnest, the option, the feasibility period, the conditions, the buyer and the expiry, and says it is not binding")
_L2 = _of.letter("offer", _osite, _sg, buyer="Acme", to="J. Seller")
check(_L2.startswith("To: J. Seller") and "Offer to purchase" in _L2 and "TREC" in _L2 and "general warranty deed" in _L2 and "Conditions:" in _L2, "the offer names the TREC form, the deed and the conditions, addressed to the contact")
_L3 = _of.letter("counter", _osite, {"price": 7_800_000, "expires_days": 5, "acres": 400.0}, buyer="Acme", counter_of={"price": 9_000_000, "kind": "loi", "parent_price": 7_200_000})
check("Thank you for your counter of $9,000,000 ($22,500 an acre) against our letter of intent of $7,200,000" in _L3 and "responds at $7,800,000 ($19,500 an acre)" in _L3 and "open for 5 business days" in _L3, "the response to a counter carries their figure, our earlier one and our answer")
_now = 1_800_000_000.0
_offs = [{"id": 1, "kind": "loi", "direction": "out", "price": 7.2e6, "acres": 400.0, "status": "countered", "created": _now - 20 * 86400, "sent_at": _now - 19 * 86400},
         {"id": 2, "kind": "counter", "direction": "in", "price": 9e6, "acres": 400.0, "status": "sent", "created": _now - 12 * 86400, "sent_at": _now - 12 * 86400, "parent_id": 1},
         {"id": 3, "kind": "counter", "direction": "out", "price": 7.8e6, "acres": 400.0, "status": "draft", "created": _now - 2 * 86400},
         {"id": 4, "kind": "loi", "direction": "out", "price": 1.0, "status": "withdrawn", "created": _now - 30 * 86400}]
_tks = [{"id": 1, "title": "Answer the counter", "due_at": _now - 86400, "done_at": None, "kind": "respond"}, {"id": 2, "title": "Survey", "due_at": _now + 5 * 86400, "done_at": None}, {"id": 3, "title": "x", "due_at": _now - 9e5, "done_at": _now - 8e5}]
_h = _of.history(_offs, _tks, [{"at": _now - 15 * 86400}], now=_now)
check(_h["n"] == 3 and [r["round"] for r in _h["rounds"]] == [1, 2, 3] and _h["our_last"]["price"] == 7.2e6 and _h["their_last"]["price"] == 9e6 and _h["gap"] == 1.8e6 and abs(_h["gap_pct"] - 0.25) < 1e-9 and _h["days"] == 19 and _h["open"] == 2,
      f"the history numbers the live rounds, reads our last sent figure and theirs, the gap and the days ({_h['n']} rounds, gap {_h['gap']:,.0f}, {_h['days']} days)")
check(_h["open_tasks"] == 2 and _h["overdue"] == 1 and _h["next_due"]["title"] == "Answer the counter" and _h["stage"] == "loi" and _h["comms"] == 1 and _h["rounds"][0]["per_acre"] == 18_000, "the open and overdue tasks, the next deadline, the stage the deal implies and the per-acre figures")
_f = _of.facts(_h)
check("Letter of intent countered" in _f[0] and "$7,200,000 ($18,000 an acre)" in _f[0] and "$9,000,000" in _f[1] and "+25%" in _f[1] and "3 round(s) over 19 days; 1 communication(s) logged." in _f[-2] and "2 task(s) open, 1 overdue; next: Answer the counter by" in _f[-1],
      "the memo lines carry the figures, the gap, the rounds and the deadlines — no name anywhere")
check(all(k not in " ".join(_f) for k in ("owner@", "Seller")) and "rounds" in _of.summary(_h) and _of.summary(_of.history([], [], [])) is None and _of.history([], [], [{"at": _now}])["stage"] == "contacted", "the summary carries the rounds; an empty deal is None; a call alone implies 'contacted'")
_h2 = _of.history([dict(_offs[0], status="sent"), dict(_offs[1], status="accepted")], [], [], now=_now)
check(_h2["accepted"]["price"] == 9e6 and _h2["stage"] == "diligence" and "Accepted at $9,000,000" in " ".join(_of.facts(_h2)), "an accepted round names the price and moves the stage to diligence")
_tf = _of.tasks_for("offer", {"expires_days": 10, "feasibility_days": 120, "closing_days": 30}, _now)
check([t["kind"] for t in _tf] == ["respond", "earnest", "feasibility", "closing"] and round((_tf[2]["due_at"] - _now) / 86400) == 134 and round((_tf[3]["due_at"] - _now) / 86400) == 164 and len(_of.tasks_for("loi", {}, _now)) == 1,
      "a sent offer sets the response, the earnest, the feasibility and the closing as they would fall; an LOI only the response")
check(_of.validate("loi", "out", 0, None, None) and _of.validate("counter", "in", 5, None, None) and _of.validate("counter", "in", 5, None, {"status": "draft"}) and _of.validate("x", "out", 5, None, None) and _of.validate("loi", "sideways", 5, None, None)
      and _of.validate("loi", "out", -1, None, None) and _of.validate("loi", "out", 5, 0, None) and _of.validate("loi", "out", 5, None, None) is None and _of.validate("counter", "in", 5, 3.0, {"status": "sent"}) is None,
      "the validation refuses a zero price, a counter without a parent or to a draft, an unknown kind or direction, and passes a sound offer")


# ---- the research agent (item 19) --------------------------------------------
print("\nresearch agent")
import research as _rs                                                   # noqa: E402
_rsite = {"county": "Bell", "apn": "DEMO-1",
          "overview": {"electric_utility": "Oncor", "gcd": "Clearwater UWCD", "water_ccn": "Bell County WCID 1", "sewer_ccn": "NONE", "in_city": "NONE", "etj_of": "Temple"},
          "sections": {"power": {"confirm": ["hosting capacity and a spare bay at the nearest substation — the transmission service provider's study", "grid congestion and planned upgrades on this line — ERCOT's regional transmission plan, checked by name"]},
                       "water": {"confirm": ["Clearwater UWCD: the operating permit itself — spacing, tract size and the volume the board grants", "Bell County WCID 1: capacity for 1,500 acre-ft/yr and the connection cost — a will-serve letter", "a hydrogeologist's yield estimate and a test well before any volume is relied on"]},
                       "transportation": {"confirm": ["intermodal and port distance — the freight-terminal layer has not run here", "truck route restrictions, turning radii at the exit and any TxDOT access permit — the district engineer"]},
                       "commercial": {"confirm": ["the owner's intent and a price — a call; comparable transactions from a licensed feed or the title company (the price card lifts with them)", "mortgage and lien position — the county clerk's records", "the owner is an exempt entity: whether it can sell, and by what process (a governing-body vote, a surplus-property procedure) — the owner"]},
                       "development": {"confirm": ["Temple's zoning for this parcel — the city's map (not on file here)"]}},
          "card": {"not_measured": ["fiber"]}, "geometry": {"unmeasured": ["wetlands"]},
          "incentives": {"programs": [{"name": "JETI", "status": "uncertain", "why": "a data center is not a named category", "decides": "the Comptroller", "ask": "the Comptroller's determination"}, {"name": "Ch. 312", "status": "eligible"}]},
          "gates": {"load_bearing": [{"path": "roads.min_width_ft", "value": 60, "status": "unverified"}, {"path": "lots.min_acres", "value": 1, "status": "verified"}]},
          "encumbrance_facts": ["a 345 kV line crosses the tract with no exception read in the commitment — a question for the title company"]}
_qs = _rs.unknowns(_rsite)
_q = lambda pre: next(q for q in _qs if q["question"].startswith(pre))          # noqa: E731
check(_qs[0]["component"] == "power" and _qs[0]["method"] == "ask" and _qs[0]["request_kind"] == "power" and _qs[0]["authority"] == "Oncor", f"the plan opens with the utility's study, a letter to the stamped utility ({_qs[0]['question'][:40]})")
check(_q("grid congestion and planned upgr")["method"] == "lookup" and "ERCOT" in _q("grid congestion and planned upgr")["authority"] and _q("Bell County WCID 1: capacity fo")["request_kind"] == "water_ccn" and _q("Bell County WCID 1: capacity fo")["authority"] == "Bell County WCID 1"
      and _q("Clearwater UWCD: the operating ")["request_kind"] == "water" and _q("a hydrogeologist's yield estima")["method"] == "order", "the RTP is a lookup at ERCOT, the will-serve a letter to the CCN holder, the permit a letter to the district, the test well an order")
check(_q("intermodal and port distance —")["method"] == "measure" and _q("truck route restrictions, turni")["request_kind"] == "access" and _q("the owner's intent and a price ")["method"] == "call" and _q("mortgage and lien position — th")["method"] == "lookup" and "clerk" in _q("mortgage and lien position — th")["authority"],
      "an unrun layer is a pass to run, TxDOT a letter, the owner a call through the CRM, the clerk a lookup — the call rule wins over the title company's mention")
check(_q("the owner is an exempt entity")["method"] == "call" and "governing body" in _q("the owner is an exempt entity")["authority"] and "surplus" in _q("the owner is an exempt entity")["how"], "an exempt owner's line is a call to its governing body, not the generic lookup")
check(_q("Temple's zoning for this parcel")["request_kind"] == "zoning" and _q("Temple's zoning for this parcel")["authority"] == "City of Temple (ETJ) and the county", "the zoning question is a letter to the ETJ city and the county")
check(_q("fiber: not measured — the pass ")["method"] == "measure" and _q("wetlands: the layer did not ans")["component"] == "geometry" and _q("whether JETI reaches this progr")["authority"] == "the Comptroller" and _q("confirm the county's rule roads")["method"] == "lookup" and not any("lots.min_acres" in q["question"] for q in _qs)
      and _q("a 345 kV line crosses the tract")["request_kind"] == "title", "the unmeasured input, the unanswered layer, the uncertain programme, the unverified gate and the map-versus-commitment question are all in; a verified gate is not")
check(any(q["question"].startswith("a title commitment with Schedule B") for q in _qs) and any(q["question"].startswith("a Phase I") for q in _qs) and any("geotechnical" in q["question"] for q in _qs) and len({q["key"] for q in _qs}) == len(_qs)
      and [q["priority"] for q in _qs] == sorted(q["priority"] for q in _qs), "the standard deliverables are in, every key is distinct, and the plan is in priority order")
_reqs = [{"id": 1, "kind": "power", "status": "verified", "authority": "Oncor", "summary": "Utility capacity request — Oncor: verified — 150 MW at Navo by 2028-Q2", "updated": 2.0},
         {"id": 2, "kind": "title", "status": "draft", "authority": "a title company", "updated": 1.0}, {"id": 3, "kind": "access", "status": "withdrawn", "updated": 3.0}]
_ck = _q("mortgage and lien position — th")["key"]
_rows = [{"id": 7, "key": _ck, "status": "received", "answer": "two deeds of trust of record", "source": None, "task_id": 3}]
_pl = _rs.merge(_qs, _reqs, _rows, [{"kind": "phase1"}], {"confirmed.water": {"afy": 1200}})
_pq = lambda pre: next(q for q in _pl if q["question"].startswith(pre))         # noqa: E731
check(_pq("hosting capacity and a spare ba")["status"] == "verified" and _pq("hosting capacity and a spare ba")["answer"] == "150 MW at Navo by 2028-Q2" and _pq("hosting capacity and a spare ba")["request_id"] == 1, "a verified utility answer verifies the power question and carries its figure")
check(_pq("a title commitment with Schedul")["status"] == "unknown" and _pq("a title commitment with Schedul")["basis"] == "letter drafted — a title company" and _pq("a 345 kV line crosses the tract")["request_id"] == 2, "a drafted letter is still unknown, said as drafted, and every title question shares it")
check(_pq("truck route restrictions, turni")["status"] == "unknown" and _pq("truck route restrictions, turni").get("request_id") is None, "a withdrawn request counts for nothing")
check(_pq("mortgage and lien position — th")["status"] == "received" and _pq("mortgage and lien position — th")["research_id"] == 7 and _pq("mortgage and lien position — th")["answer"].startswith("two deeds") and _pq("a Phase I environmental site as")["status"] == "received" and "data room" in _pq("a Phase I environmental site as")["basis"]
      and _pq("Clearwater UWCD: the operating ")["status"] == "verified" and _pq("Bell County WCID 1: capacity fo")["status"] == "verified", "a recorded answer, a document in the room and a district's confirmation on the record each move their questions")
_pg = _rs.progress(_pl)
check(_pg["n"] == len(_pl) and _pg["verified"] == 3 and _pg["received"] == 2 and _pg["unknown"] == _pg["n"] - 5 and _pg["pct"] == round(3 / _pg["n"] * 100) and len(_pg["next"]) == 3 and _pg["next"][0]["method"] == "lookup" and _pg["by_component"]["power"]["verified"] == 1,
      f"the progress counts the states, the share verified, the next three unknowns in priority order and each read's tally ({_pg['verified']}/{_pg['n']})")
_ff = _rs.facts(_pg)
check(_ff[0].startswith("Research plan:") and "3 verified, 2 answered" in _ff[0] and _ff[1].startswith("Next to ask:") and _rs.summary(_pg) == f"3 of {_pg['n']} verified, {_pg['unknown']} unknown" and _rs.facts(None) == [] and _rs.summary({"n": 0}) is None, "the memo lines and the summary")
check(_rs.validate({"request_kind": "power", "status": "unknown"}, "received", "x", None) and _rs.validate({"status": "unknown"}, "verified", "x", "y") and _rs.validate({"status": "unknown"}, "received", None, None) and _rs.validate({"status": "received", "answer": "x"}, "verified", None, None)
      and _rs.validate({"status": "unknown"}, "received", "an answer", None) is None and _rs.validate({"status": "received", "answer": "x"}, "verified", None, "the clerk") is None and _rs.validate({"status": "verified"}, "received", None, None) is None,
      "a letter's state is refused here, a jump to verified is refused, an answer needs its text and verification its source, and a verified answer can be reopened")


# ---- the knowledge network (item 20) -----------------------------------------
print("\nknowledge network")
import knowledge as _kn                                                  # noqa: E402
_T0 = 1_800_000_000.0; _D = 86400.0
_tables = {
    "requests": [{"id": 1, "kind": "power", "status": "verified", "county": "Bell", "apn": "A1", "authority": "Oncor Electric Delivery", "sent_at": _T0, "response_at": _T0 + 30 * _D, "updated": _T0 + 30 * _D, "result_json": '{"mw": 150, "station": "Navo", "in_service": "2028-Q2"}'},
                 {"id": 2, "kind": "power", "status": "verified", "county": "Bell", "apn": "A2", "authority": "Oncor Electric Delivery", "sent_at": _T0, "response_at": _T0 + 40 * _D, "updated": _T0 + 40 * _D, "result_json": '{"mw": 300, "station": "Navo", "in_service": "2029"}'},
                 {"id": 3, "kind": "water", "status": "verified", "county": "Bell", "apn": "A1", "authority": "Clearwater UWCD", "sent_at": _T0, "response_at": _T0 + 20 * _D, "updated": _T0 + 20 * _D, "result_json": '{"afy": 1200, "kind": "operating permit"}'},
                 {"id": 4, "kind": "power", "status": "requested", "county": "Bell", "apn": "A3", "authority": "Oncor Electric Delivery", "sent_at": _T0, "updated": _T0, "result_json": None}],
    "research": [{"id": 1, "status": "verified", "county": "Bell", "apn": "A1", "authority": "the county clerk", "component": "commercial", "question": "liens", "answer": "none", "source": "OPR", "verified_at": _T0 + 5 * _D, "updated": _T0 + 5 * _D}],
    "offers": [{"id": 1, "kind": "loi", "direction": "out", "status": "accepted", "county": "Bell", "apn": "A1", "price": 7_000_000, "acres": 400.0, "sent_at": _T0, "responded_at": _T0 + 12 * _D, "updated": _T0 + 12 * _D, "created": _T0},
               {"id": 2, "kind": "loi", "direction": "out", "status": "rejected", "county": "Bell", "apn": "A2", "price": 5_000_000, "acres": 250.0, "sent_at": _T0, "responded_at": _T0 + 8 * _D, "updated": _T0 + 8 * _D, "created": _T0},
               {"id": 3, "kind": "loi", "direction": "out", "status": "draft", "county": "Bell", "apn": "A3", "price": 1, "acres": 1.0, "created": _T0}],
    "sites": [{"id": 1, "county": "Bell", "apn": "A1", "stage": "closed", "stage_reason": "closed at $17,500/ac", "stage_at": _T0 + 90 * _D, "added": _T0, "readiness": 70, "verdict": "LIKELY GO", "project_use": "data_center"},
              {"id": 2, "county": "Bell", "apn": "A2", "stage": "rejected", "stage_reason": "owner would not sell", "stage_at": _T0 + 30 * _D, "added": _T0, "readiness": 60, "verdict": "INVESTIGATE", "project_use": "data_center"},
              {"id": 3, "county": "Bell", "apn": "A3", "stage": "loi", "stage_reason": None, "stage_at": _T0 + 10 * _D, "added": _T0, "readiness": 65, "verdict": "INVESTIGATE", "project_use": "industrial"}],
    "site_events": {1: [{"at": _T0 + 5 * _D, "text": "identified → contacted: a call"}, {"at": _T0 + 20 * _D, "text": "contacted → loi: LOI sent"}, {"at": _T0 + 40 * _D, "text": "loi → diligence: accepted"}, {"at": _T0 + 90 * _D, "text": "diligence → closed: closed"}],
                    2: [{"at": _T0 + 30 * _D, "text": "viewed → rejected: owner would not sell"}], 3: [{"at": _T0 + 10 * _D, "text": "identified → loi: sent"}]},
    "market_facts": [{"id": 1, "county": "Bell", "apn": "A1", "kind": "comp", "price": 6_000_000, "per_acre": 18_000, "acres": 333, "source": "MLS", "licence": "licensed", "date": "2026-03-01", "created": _T0},
                     {"id": 2, "county": "Bell", "apn": "A2", "kind": "comp", "price": 3_000_000, "per_acre": 16_000, "acres": 187, "source": "MLS", "licence": "licensed", "date": "2026-04-01", "created": _T0}],
    "documents": [{"id": 1, "county": "Bell", "apn": "A1", "kind": "title", "findings_json": '[{"label": "a pipeline easement", "severity": "material"}, {"label": "a lien", "severity": "blocking"}]', "uploaded": _T0 + 3 * _D}],
    "tasks": [{"id": 1, "county": "Bell", "apn": "A1", "kind": "title", "created": _T0, "done_at": _T0 + 14 * _D}, {"id": 2, "county": "Bell", "apn": "A1", "kind": "custom", "created": _T0, "done_at": _T0 + 2 * _D}]}
def _fq(sql, args=()):
    for name in ("requests", "research", "offers", "market_facts", "documents", "tasks"):
        if f"from {name} " in sql:
            rows = _tables[name]
            if "status='verified'" in sql:
                rows = [r for r in rows if r["status"] == "verified"]
            if "status in ('accepted','rejected','expired')" in sql:
                rows = [r for r in rows if r["status"] in ("accepted", "rejected", "expired")]
            if "done_at is not null" in sql:
                rows = [r for r in rows if r.get("done_at") and r["kind"] in ("title", "survey", "feasibility", "closing", "earnest", "send")]
            return [dict(r) for r in rows]
    if "from sites s" in sql:
        return [dict(r) for r in _tables["sites"]]
    if "from site_events" in sql:
        return [dict(r) for r in _tables["site_events"].get(args[0], [])]
    raise AssertionError(sql)
_ents = _kn.entries(_fq, 1)
_kinds = {}
for _e in _ents:
    _kinds[_e["kind"]] = _kinds.get(_e["kind"], 0) + 1
check(_kinds == {"utility_response": 2, "district_response": 1, "research": 1, "offer": 2, "outcome": 2, "duration": 7, "price": 2, "finding": 1},
      f"every table yields its entries — verified requests only, decided offers only, rejected and closed sites, a duration per stage and per finished deliverable, market facts, document findings ({_kinds})")
_u = [e for e in _ents if e["kind"] == "utility_response"]
check(_u[0]["days"] == 30.0 and _u[0]["fields"]["mw"] == 150 and _u[0]["fields"]["station"] == "Navo" and _u[0]["when"] and _u[0]["source"] == "verification request", "a utility's answer carries its days, its megawatts, its station and its date")
_d = {(e["fields"]["from"], e["fields"]["to"]): e["days"] for e in _ents if e["kind"] == "duration"}
check(_d[("identified", "contacted")] == 5.0 and _d[("contacted", "loi")] == 15.0 and _d[("loi", "diligence")] == 20.0 and _d[("diligence", "closed")] == 50.0 and _d[("title", "done")] == 14.0 and _d[("identified", "rejected")] == 30.0 and ("viewed", "rejected") not in _d and ("custom", "done") not in _d,
      f"the stage durations come from the site's own events — 5, 15, 20 and 50 days, and 30 to a rejection — and the title task's 14; a stage the events never entered is not timed, nor a custom task ({_d})")
_agg = _kn.aggregate(_ents)
_on = _agg["by_authority"]["Oncor Electric Delivery"]
check(_on["n"] == 2 and _on["median_days"] == 35.0 and _on["mw"] == [150.0, 300.0] and _on["stations"] == ["Navo"] and _on["in_service"] == ["2028-Q2", "2029"] and _on["counties"] == ["Bell"] and _agg["by_authority"]["Clearwater UWCD"]["afy"] == [1200.0, 1200.0],
      "by authority: Oncor answered twice in a median 35 days at 150–300 MW at Navo; the district at 1,200 AF/yr")
_b = _agg["by_county"]["Bell"]
check(_b["n"] == len(_ents) and _b["parcels"] == 3 and _b["responses"] == 3 and _b["research"] == 1 and _b["offers"]["accepted"] == 1 and _b["offers"]["median_accepted_per_acre"] == 17500.0 and _b["offers"]["refused"] == 1 and _b["offers"]["median_days"] == 10.0
      and _b["prices"]["comp"]["median_per_acre"] == 17000.0 and _b["outcomes"]["closed"] == 1 and _b["outcomes"]["rejected"] == 1 and _b["outcomes"]["reasons"][0][0] in ("closed at $17,500/ac", "owner would not sell") and _b["durations"]["stage loi"]["median_days"] == 20.0 and _b["findings"][0] == ("a pipeline easement", 1),
      "by county: the parcels, the answers, the lookups, the offers accepted and refused with the median price and days, the comps' median, the outcomes with their reasons, the stage durations and the findings")
_pool = _kn.aggregate(_ents, pooled=True)
check(_pool["pooled"] and "Oncor Electric Delivery" not in _pool["by_authority"] and "Bell" in _pool["by_county"] and _pool["by_county"]["Bell"]["parcels"] is None and _pool["by_county"]["Bell"]["outcomes"]["reasons"] == [] and _pool["by_county"]["Bell"]["offers"]["median_accepted_per_acre"] is None and _pool["by_county"]["Bell"]["prices"] == {} and _pool["by_county"]["Bell"]["findings"] == [],
      "the pooled form drops an authority under three answers, the parcel count, every reason's text, one deal's price, a price kind under three and a finding under three")
_pool3 = _kn.aggregate(_ents + [dict(_u[0], apn="A9")], pooled=True)
check(_pool3["by_authority"]["Oncor Electric Delivery"]["n"] == 3 and _pool3["by_authority"]["Oncor Electric Delivery"]["stations"] == [] and _pool3["by_authority"]["Oncor Electric Delivery"]["mw"] == [150.0, 300.0], "at three answers the authority enters the pool with its range and days, without its stations")
_kn1 = _kn.for_site(_agg, {"electric_utility": "Oncor / Bluebonnet", "gcd": "Clearwater UWCD", "water_ccn": "NONE", "in_city": "NONE", "etj_of": "NONE"}, "Bell", _pool3)
check([a["authority"] for a in _kn1["authorities"]] == ["Oncor Electric Delivery", "Clearwater UWCD"] and _kn1["authorities"][0]["role"] == "utility" and not _kn1["authorities"][0]["pooled"] and _kn1["county"]["n"] == len(_ents) and _kn1["county_pooled"]["county"] == "Bell" and _kn1["n"] == 3 + len(_ents) and _kn1["shares"],
      "for a parcel: the utility is matched on either name of the pair, the district by name, the workspace's own answers come first and the pooled county sits beside")
_kn2 = _kn.for_site(_agg, {"electric_utility": "AEP Texas North", "gcd": "NONE"}, "Travis", None)
check(_kn2["n"] == 0 and _kn2["authorities"] == [] and _kn2["county"] is None and not _kn2["shares"] and _kn.summary(_kn2) is None and _kn.facts(_kn2) == [], "a parcel the network knows nothing about says so — no authority, no county, no lines")
_ff = _kn.facts(_kn1)
check(_ff[0].startswith("Oncor Electric Delivery has answered 2 utility capacity responses in a median 35 days, 150–300 MW confirmed, in service 2028-Q2, 2029 — this workspace's own file.") and "Clearwater UWCD has answered 1 groundwater district response" in _ff[1] and "1,200 AF/yr" in _ff[1]
      and _ff[2].startswith("Bell County on this workspace's file:") and "1 offer(s) accepted at a median 17,500 an acre" in _ff[2] and "1 refused" in _ff[2] and "2 comp fact(s) at a median $17,000 an acre" in _ff[2] and "1 site(s) closed and 1 rejected" in _ff[2] and "owner would not sell" in _ff[2] and "a pipeline easement ×1" in _ff[2]
      and _ff[3].startswith("Bell County across the pooled network:") and "1 closed and 1 rejected" in _ff[3] and _kn.summary(_kn1).endswith("2 authorities on file"),
      "the memo lines: the authority's record, the district's, the county's own file with its reasons and the pooled county without them")
_fl = _kn.flat(_ents)
check(len(_fl) == len(_ents) and _fl[0]["kind"] == "utility_response" and _fl[0]["f_mw"] == 150 and _fl[0]["f_station"] == "Navo" and all("apn" in r and "authority" in r and "source" in r for r in _fl) and any(r.get("f_findings") == "a pipeline easement; a lien" for r in _fl),
      "the export flattens every entry's fields into columns, lists joined")

# ---- an ASSUMED floor is not a CHECKED floor ---------------------------------
# THE OPERATOR'S RULE, AND SUTTON IS WHY. Until batch 3, a county nobody had
# read carried 30 TAC 285.4's 0.5/1.0 marked VERIFIED, indistinguishable in the
# data from a county whose instruments were read and found to add nothing.
# Sutton sat in the first group at one acre on a well; its own regulations
# require TEN. The floor is a LOWER bound on the true minimum and therefore an
# UPPER bound on lot yield, and the error always runs in the direction that
# sells. So the two cases are now separate facts.
_floor_rows = [(c["name"], r) for c in SPEC["counties"]
               for r in c.get("lot_size_rules") or []
               if ((r.get("min_lot_acres") or {}).get("provenance") or {}).get(
                   "source_type") == "state_rule"]
_nobasis = [n for n, r in _floor_rows
            if (r["min_lot_acres"]["provenance"].get("floor_basis")
                not in ("assumed", "checked"))]
check(not _nobasis,
      f"every row resting on the state floor says whether that floor was "
      f"CHECKED against the county's instruments or merely ASSUMED "
      f"(unmarked: {sorted(set(_nobasis))[:6]})")
_assumed_verified = [(n, r["water_source"]) for n, r in _floor_rows
                     if r["min_lot_acres"]["provenance"].get("floor_basis") == "assumed"
                     and r["min_lot_acres"]["provenance"].get("status") == "VERIFIED"]
check(not _assumed_verified,
      f"no ASSUMED floor is marked VERIFIED — the statute is verified, that it "
      f"is this county's minimum is not, and one node cannot claim both "
      f"(offenders: {_assumed_verified[:5]})")
_assumed_blocking = [(n, r["water_source"]) for n, r in _floor_rows
                     if r["min_lot_acres"]["provenance"].get("floor_basis") == "assumed"
                     and r["min_lot_acres"]["provenance"].get("severity") == "BLOCKING"]
check(not _assumed_blocking,
      f"...and none is BLOCKING either, which with UNVERIFIED would make every "
      f"one of those counties a stub and drop it from the product entirely "
      f"(offenders: {_assumed_blocking[:5]})")
# The counties that were genuinely read keep their standing. Tyler is not an
# OSSF authorized agent at all; Brown's 2023 order was read and its
# more-stringent section carries no lot size; Kinney's 141 pages do not contain
# the figure. Those are findings, and a finding is not an assumption.
_by = {c["name"]: c for c in SPEC["counties"]}
_checked = [n for n in ("Tyler", "Brown", "Kinney")
            if all(r["min_lot_acres"]["provenance"].get("floor_basis") == "checked"
                   for r in _by[n]["lot_size_rules"])]
check(_checked == ["Tyler", "Brown", "Kinney"],
      f"a county whose instruments WERE read and set nothing above the floor "
      f"keeps its verified standing (checked: {_checked})")
# And every assumed note carries the warning in words, not only in a flag.
_assumed_notes = [n for n, r in _floor_rows
                  if r["min_lot_acres"]["provenance"].get("floor_basis") == "assumed"
                  and "ASSUMED, NOT CHECKED" not in (
                      r["min_lot_acres"]["provenance"].get("note") or "")]
check(not _assumed_notes,
      f"every assumed-floor note opens by saying so, so a reader who never "
      f"sees the flag still cannot mistake it for a reading "
      f"(silent: {sorted(set(_assumed_notes))[:5]})")

# ---- rulesgate: the five checks a document passes before it becomes a rule --
# THE GATE EXISTS BECAUSE THE SPEC HAS BEEN WRONG ABOUT A DOCUMENT'S STATUS
# TWICE. Blanco's figures sat UNVERIFIED over a cover page that said DRAFT
# while the adopted copy said the same thing word for word, and 427 leads were
# gated out for it. Zavala is the other direction and the dangerous one: the
# file the county publishes today is a public hearing draft whose acreage
# table reads exactly like law. These fixtures are TEXT, not PDFs, because CI
# checks out a tree with no county documents in it — the gate has to be
# provable without one.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "bulk"))
import rulesgate as _rg                                              # noqa: E402

# The real cover of Somervell's Rules & Regulations for Subdivisions, and the
# body page carrying the authority clause and the lot chart, AS TWO PAGES.
# The split is not cosmetic: check 3 treats page one as the cover, and the
# character-count fallback below only applies when a caller has no pages. A
# first draft of these fixtures was one flat string, and it failed — "draft
# plat", eight lines into the body, landed inside the 1,200-character window
# and rejected an adopted instrument. That is the exact false rejection the
# cover rule exists to prevent, so the fixtures now feed the gate what
# from_pdf feeds it.
_SOM_COVER = """RULES & REGULATIONS FOR SUBDIVISIONS
SOMERVELL COUNTY, TEXAS
APPROVED AND ACCEPTED 07/14/03
AMENDED AND APPROVED 01/19/09 03/10/14 11/13/17 02/11/19 03/11/19 03/09/20
06/14/21 04/11/22
"""
_SOM_BODY = """Section 1.01 AUTHORITY: These rules are adopted by the Commissioners' Court of
Somervell County, Texas, acting under chapter 232 of the Local Government Code.
h. Lot sizes shall meet the requirements set forth in the following chart:
MINIMUM LOT SIZE
WITH ON-SITE SEWAGE. (Septic)
WITH WELL                     WITH PUBLIC WATER
2 Acre net lot size           1 Acre net lot size
The 1st look plat shall further show the existing topography, and a draft plat
may be submitted to the county engineer for comment before filing.
"""
_SOM_PAGES = [_SOM_COVER, _SOM_BODY]
_SOM = "\n".join(_SOM_PAGES)

_r = _rg.validate(_SOM, county="Somervell", quote="2 Acre net lot size",
                  pages=_SOM_PAGES)
check(_r.ok and _r.status == "VERIFIED" and [c.name for c in _r.checks] ==
      ["county", "body", "adopted", "date", "quote"],
      "the adopted Somervell rules clear all five checks and earn VERIFIED")
check(_r.checks[3].evidence.endswith("04/11/22"),
      "...and the date check reads the LAST amendment off the cover, 04/11/22 "
      "— not the 2003 adoption, which is the version no longer in force")
check(_r.checks[4].page == 2,
      "...and the acreage sentence is cited to the page it sits on, because "
      "'somewhere in the 28-page PDF' is not provenance")
check(_r.checks[2].passed and "draft plat" in _SOM_BODY,
      "...and 'draft plat' in the BODY does not fail the adoption check: "
      "adopted subdivision rules discuss draft plats as ordinary business, and "
      "scanning the whole document for the word would reject nearly every "
      "genuine instrument")

# The same document with no page list, which is what a caller who pasted text
# hands the gate. The 1,200-character window then has to stand in for the
# cover, and on a document this short it swallows the body. The gate is
# CONSERVATIVE when it cannot see pages — it rejects rather than passes — and
# that asymmetry is deliberate and asserted here so nobody 'fixes' it into
# silence by widening the marker list.
_flat = _rg.validate(_SOM, county="Somervell", quote="2 Acre net lot size")
check(not _flat.ok and _flat.blocking[0].name == "adopted",
      "without pages the gate falls back to a character window and REJECTS "
      "this short document over its body text — the failure is toward refusing "
      "a good document, never toward accepting a draft, and the cure is to "
      "pass pages")

# Zavala's label, on an otherwise identical cover. This is the whole point.
_ZAV_PAGES = [_SOM_COVER.replace("SOMERVELL COUNTY, TEXAS",
                                 "ZAVALA COUNTY, TEXAS\nPUBLIC HEARING DRAFT"),
              _SOM_BODY.replace("Somervell County", "Zavala County")]
_z = _rg.validate("\n".join(_ZAV_PAGES), county="Zavala",
                  quote="2 Acre net lot size", pages=_ZAV_PAGES)
check(not _z.ok and _z.status == "REJECTED"
      and _z.blocking[0].name == "adopted"
      and "public hearing draft" in _z.blocking[0].detail,
      "a PUBLIC HEARING DRAFT cover is REJECTED even though its county, body, "
      "dates and acreage sentence all check out — which is exactly the file "
      "Zavala publishes and exactly the ingestion this gate exists to stop")

# The wrong county's document, which is what a mis-served document-centre link
# produces. Every other check still passes, so nothing else would catch it.
_w = _rg.validate(_SOM, county="Hood", quote="2 Acre net lot size",
                  pages=_SOM_PAGES)
check(not _w.ok and _w.blocking[0].name == "county"
      and "does not appear" in _w.blocking[0].detail,
      "a document that never names the county being encoded is REJECTED — the "
      "failure mode of a document-centre link served from the wrong county")

# A figure that is not in the document it is credited to.
_q = _rg.validate(_SOM, county="Somervell", quote="5 Acre net lot size",
                  pages=_SOM_PAGES)
check(not _q.ok and _q.blocking[0].name == "quote",
      "a quote the document does not contain is REJECTED — the check that "
      "catches a figure transcribed from a summary or a memory of the text")

# An image-only scan. Added after the gate's second live case: Zavala's
# published notice extracts to a single newline, and every check reported
# "Zavala does not appear anywhere", which reads like a wrong-county finding.
_s = _rg.validate("\n", county="Zavala", quote="anything")
check(not _s.ok and len(_s.checks) == 1 and _s.checks[0].name == "text"
      and "image-only scan" in _s.checks[0].detail,
      "a scan with no text layer short-circuits with its own remedy (OCR it) "
      "rather than reporting five checks against an empty string")

# An adopted instrument with no date on its face is a provenance gap, not a
# rejection: the county's minutes hold the date and the text is still law.
_ND = ["RULES & REGULATIONS FOR SUBDIVISIONS\nSOMERVELL COUNTY, TEXAS\n"
       "APPROVED AND ACCEPTED\n", _SOM_BODY]
_nd = _rg.validate("\n".join(_ND), county="Somervell",
                   quote="2 Acre net lot size", pages=_ND)
check(_nd.ok and _nd.status == "UNVERIFIED" and _nd.material[0].name == "date",
      "an adopted but undated instrument is encodable and UNVERIFIED — a "
      "MATERIAL gap in as_of, not grounds to throw the text away")

# ---- every field a pass stamps is typed on purpose ---------------------------
# THE INDEX DECIDES A COLUMN'S TYPE FROM ITS NAME, and a field the rule does not
# recognise becomes a STRING. That renders perfectly and silently breaks every
# numeric screen over it, because "10" < "9" as text and a boolean becomes the
# non-empty string "False". Three of the well pass's ten fields and one of the
# districts pass's ten landed that way and were caught only by typing them by
# hand before the statewide index was rebuilt — after the rebuild the damage is
# a 12-million-row column of the wrong kind and a screen that quietly lies.
#
# So a new pass's fields are declared here with the type they are meant to have.
# Adding a pass means adding a line, which is the point: the failure this
# prevents is invisible at every other stage.
import build_index as _bi                                            # noqa: E402
import districts_bulk as _dbulk                                      # noqa: E402
import wellstatus_bulk as _wbulk                                     # noqa: E402
_EXPECT = {
    # the wells pass
    "parcel.well_on_tract": "bool", "parcel.well_status": "string",
    "parcel.wells_reported": "double", "parcel.wells_plugged": "double",
    "parcel.well_depth_ft": "double", "parcel.well_completed": "string",
    "parcel.well_use": "string", "parcel.well_nearest_m": "double",
    "parcel.well_nearest_status": "string", "parcel.wells_1mi": "double",
    # the districts pass
    "parcel.district": "string", "parcel.district_kind": "string",
    "parcel.district_id": "string", "parcel.district_created": "double",
    "parcel.district_acres": "double", "parcel.district_taxing": "bool",
    "parcel.districts_n": "double", "parcel.district_near": "string",
    "parcel.district_near_kind": "string", "parcel.district_near_m": "double",
}
_declared = set(_dbulk.FIELDS) | set(_wbulk.FIELDS)
check(_declared == set(_EXPECT),
      f"every field the wells and districts passes stamp has a declared type "
      f"(undeclared: {sorted(_declared - set(_EXPECT))}; "
      f"stale: {sorted(set(_EXPECT) - _declared)})")
_wrong = {f: (_bi.kind(f), want) for f, want in _EXPECT.items() if _bi.kind(f) != want}
check(not _wrong,
      f"...and the index types each one as intended (got, wanted: {_wrong})")
# The specific bug, named so it cannot come back quietly: a count that indexes
# as text sorts 10 before 9, and a flag that indexes as text is always truthy.
check(_bi.kind("parcel.wells_reported") == "double"
      and _bi.kind("parcel.district_taxing") == "bool",
      "a count is a number and a levy flag is a boolean — the two shapes that "
      "the name-suffix rule cannot guess and that fail silently when wrong")

# ---- the type rule, read against the columns it actually produced ------------
# The block above declares the types two passes' fields should have. It cannot
# catch the failure that ran statewide: a radius the rule had never been told
# about. "1mi", "500m" and "1km" were named; "3mi", "5mi", "10mi", "5km" and
# "25km" were not, so five counts of things-within-a-radius indexed as TEXT.
# Measured on the real Llano index before the fix: a screen for "a road carrying
# 10,000+ vehicles a day" returned all 29,547 parcels instead of 2,067, because
# "9475" sorts above "10000" as a string. Nothing errored.
_RADII = ("parcel.lots_1mi", "parcel.rail_xings_3mi", "parcel.obstacles_5mi",
          "parcel.grid_upgrades_10mi", "parcel.wetlands_500m", "parcel.enforce_1km",
          "parcel.quakes_25km", "parcel.turbines_5km")
_not_num = [f for f in _RADII if _bi.kind(f) != "double"]
check(not _not_num,
      f"a count within ANY radius is a number, not just the three radii that "
      f"happened to be listed (text-typed: {_not_num})")

# The opposite error, and the reason "_year" is deliberately NOT a suffix: TEA's
# accountability year is "2024-25", so the obvious generalisation would have
# emptied the column rather than typed it. Identifiers are the same shape of
# trap — a GEOID parses as a float and has no magnitude worth screening on.
check(_bi.kind("parcel.school_year") == "string",
      'parcel.school_year stays text — TEA writes "2024-25" and a numeric '
      "column would hold NULL on every row of it")
_ids = ("parcel.tract_geoid", "parcel.fiber_block", "parcel.sewer_ccn_no", "apn")
check(all(_bi.kind(f) == "string" for f in _ids),
      f"a census GEOID, a block id, a CCN number and an appraisal account stay "
      f"text however numeric they look ({[(f, _bi.kind(f)) for f in _ids]})")

# A derived figure typed while the figure it derives from is not. The growth
# pass's _per_1k, _sqmi and _pct fields all matched the suffix rule; the county
# population, tract job count and tract median income they are computed from
# matched nothing and indexed as text on every parcel in the state.
_RAW = ("parcel.county_pop_2024", "parcel.tract_jobs", "parcel.area_income")
check(all(_bi.kind(f) == "double" for f in _RAW),
      f"a raw count or dollar figure is a number even when the rate computed "
      f"from it already was ({[(f, _bi.kind(f)) for f in _RAW]})")

# A name in the type rule that names nothing is worse than an absence: it reads
# as though the question had already been asked. Three did — "parcel.traffic_aadt"
# for the real "parcel.aadt" among them — while the real columns stayed text.
_known = set(_bi.field_set())
_dead = sorted(n for n in (set(_bi.NUMERIC_NAMES) | set(_bi.BOOL_NAMES) | set(_bi.STRING_NAMES))
               if n.startswith("parcel.") and n not in _known)
check(not _dead,
      f"every name in the type rule is a field the schema carries — a name that "
      f"matches nothing types nothing (dead: {_dead})")

# And a count listed among the booleans. rrc_wells_bulk stamps len(hits); as a
# boolean, seven wells on the tract and one are the same fact.
check(_bi.kind("parcel.wells_on_site") == "double"
      and _bi.kind("parcel.wells_live_on_site") == "double",
      "wells on the tract is a count, not a flag — a wrong type is not a "
      "smaller mistake than no type")

# ---- and the staleness test can see a type change ---------------------------
# It compared mtimes only, so correcting the rule left every county indexed with
# the types it already had, for good, and the only way to notice was to read the
# parquet. The fingerprint covers the TYPES, not just the field list.
import time as _time                                                 # noqa: E402
_fields_now = _bi.field_set()
_fp = _bi.fingerprint(_fields_now)
_bi.STRING_NAMES.add("parcel.aadt")                  # retype one field, same list
_fp_retyped = _bi.fingerprint(_fields_now)
_bi.STRING_NAMES.discard("parcel.aadt")
check(_fp != _fp_retyped,
      "the schema fingerprint moves when a field's TYPE moves, with the field "
      "list unchanged — that is the case mtimes cannot see")
_future = _time.strftime("%Y-%m-%d %H:%M", _time.localtime(_time.time() + 7200))
_meta_fresh = {"counties": {"Llano": {"indexed": _future, "schema": _fp}}}
_meta_old = {"counties": {"Llano": {"indexed": _future, "schema": "0" * 16}}}
_any_county = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "cad_local", "Llano.json")
if os.path.exists(_any_county):
    check(not _bi.is_stale(_any_county, _meta_fresh, _fp),
          "a county indexed after its file was written, under the current "
          "schema, is not stale")
    check(_bi.is_stale(_any_county, _meta_old, _fp),
          "...and the same county IS stale when the schema it was built with "
          "is not the schema in force")

# ---- one acreage ladder, for every surface that prints one ------------------
# The portal carried its own "{v:,.0f}" formats and had the same defect in three
# places the prose sweep does not reach, because they render in app.py rather
# than in sitelines: a box a user drew on the map reading "about 0 by 0 miles",
# a new-Tier-1 alert reading "0 ac" — from "{r['acres'] or 0:,.0f}", which turns
# an unrecorded acreage into zero AND rounds a sub-acre tract to zero — and an
# assemblage log with the same rounding. These two names are the contract they
# now import instead of copying.
import readiness as _rdn                                            # noqa: E402
check(_rdn.acres_phrase is _rdn._acres,
      "acres_phrase is the engine's own acreage ladder, exported rather than "
      "reimplemented — a fourth copy is how the first three drifted")
check(_rdn.acres_phrase(None) == "no acreage on the roll" and _rdn.acres_phrase(0.014) == "0.01 acres",
      "an unrecorded acreage says so and a 0.014-acre tract is not zero")
check((_rdn.figure(0.26), _rdn.figure(0.3), _rdn.figure(9.4), _rdn.figure(15.4), _rdn.figure(1234))
      == ("0.26", "0.30", "9.4", "15", "1,234"),
      f"figure() keeps a sub-unit quantity visible, one decimal under ten, and "
      f"whole above ({[_rdn.figure(v) for v in (0.26, 0.3, 9.4, 15.4, 1234)]})")
check(_rdn.figure(None) == "an unrecorded number" and _rdn.figure("x") == "an unrecorded number",
      "...and says so rather than printing a zero it was never given")

# ---- the roll's own text must not reach a map product -----------------------
# Three exporters wrote rec["_legal"] into a property the map popup renders as
# the lead's title: the appraisal district's whole legal description, byte for
# byte, on 142,647 features across 471 built files. The popup's own comment says
# what it expects there — "Name the parcel instead: its subdivision, else its
# APN" — so the fix is the parsed plat name, not a blank.
import enrich_legal as _elg                                         # noqa: E402
check(_elg.subdivision_of("LOT: 4 BLK: 2 ADDN: OAK HILLS ESTATES") == "Oak Hills Estates",
      "subdivision_of returns the plat name out of a platted-lot description")
check(_elg.subdivision_of("ABS: 589 SUR: I&GN RY CO 44 AC") is None,
      "...and None for a survey tract, which has no plat name — an unnamed lead "
      "falls back to its APN, which is public")
for _bad in ("", None, "x" * 400, 12345):
    check(_elg.subdivision_of(_bad) is None,
          f"...and None for {str(_bad)[:12]!r}, so nothing unparseable is passed through")
# Stated because assuming otherwise cost 74 plat names. A plat name is not a
# legal description, so parsing one a second time returns None: an in-place
# repair over an artifact must decide from the ROLL, not from the value.
check(_elg.subdivision_of(_elg.subdivision_of("LOT: 4 BLK: 2 ADDN: OAK HILLS ESTATES")) is None,
      "subdivision_of is NOT idempotent — a repair pass keyed on its own output "
      "erases the name it just extracted")

# The rule, stated over the source rather than the output: in a lead exporter,
# the roll's owner, legal and situs fields may be READ, and the only thing that
# may leave is what subdivision_of returns. Anything else is the defect coming
# back.
_EXPORTERS = ("export_leads.py", "export_industrial_leads.py",
              "export_energy_leads.py", "export_solar_leads.py")
_ETL_DIR = os.path.dirname(os.path.abspath(__file__))
_raw = []
for _fn in _EXPORTERS:
    with open(os.path.join(_ETL_DIR, _fn), encoding="utf-8") as _fh:
        for _i, _line in enumerate(_fh, 1):
            _code = _line.split("#", 1)[0]
            for _sf in ("_owner", "_legal", "_situs"):
                if f'"{_sf}"' not in _code:
                    continue
                if f'subdivision_of(rec.get("{_sf}"))' in _code:
                    continue          # the parsed plat name, which is the point
                _raw.append(f"{_fn}:{_i} {_sf}")
check(not _raw,
      f"no lead exporter passes the roll's owner, legal description or situs "
      f"through to a feature — only subdivision_of's plat name leaves ({_raw})")

# ---- and why a half-finished rebuild is worth naming ------------------------
# The reason the fingerprint has to make EVERY county stale, and the reason
# --status lists the ones still behind: DuckDB unions the county files by
# widening. While some carry the new type and some the old, the statewide read
# takes the OLD one, so a corrected type does nothing at all until the last
# county is rebuilt — silently, with the right answer visible in each rebuilt
# file on its own. This pins the behaviour the docs claim.
import tempfile as _tf                                              # noqa: E402
import duckdb as _ddb                                               # noqa: E402
import pyarrow as _pa                                               # noqa: E402
import pyarrow.parquet as _pq                                       # noqa: E402
with _tf.TemporaryDirectory() as _d:
    _pq.write_table(_pa.table({"v": _pa.array([1.0, 2.0], _pa.float64())}),
                    os.path.join(_d, "rebuilt.parquet"))
    _pq.write_table(_pa.table({"v": _pa.array(["9475", "10000"], _pa.string())}),
                    os.path.join(_d, "not_yet.parquet"))
    _both = _ddb.connect().execute(
        f"select distinct typeof(v) from read_parquet('{_d}/*.parquet', union_by_name=true)").fetchall()
    check([r[0] for r in _both] == ["VARCHAR"],
          f"one county left on the old type drags the whole statewide read back "
          f"to text — which is why a schema change makes every county stale and "
          f"--status names the stragglers (got {[r[0] for r in _both]})")

# ---- what each county government owes (Bond Review Board) --------------------
# ONLY TAX-SUPPORTED DEBT IS THE LANDOWNER'S. Revenue-supported debt is repaid
# from a project's own receipts or by a private borrower, and the board rolls a
# county's toll road authority and finance corporations into the same record —
# Harris is six issuer names on one page and its revenue balance is very largely
# the toll road's. Summing the two would tell a buyer they stand behind debts
# nobody will ever bill them for.
_DEBT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "data", "debt", "debt.json")
if os.path.exists(_DEBT_PATH):
    _debt = json.load(open(_DEBT_PATH, encoding="utf-8"))
    _dmeta = json.load(open(_DEBT_PATH.replace("debt.json", "debt.meta.json"),
                            encoding="utf-8"))
    check(len(_debt) == 254 and all(v.get("fiscal_year") == 2025 for v in _debt.values()),
          "all 254 counties carry a debt record from the same fiscal year — a "
          "county owing nothing is a zero, not a gap")
    _bad = [(n, v["tax_supported"], v["revenue_supported"], v["total_outstanding"])
            for n, v in _debt.items()
            if None not in (v["tax_supported"], v["revenue_supported"], v["total_outstanding"])
            and v["tax_supported"] + v["revenue_supported"] != v["total_outstanding"]]
    check(not _bad, f"tax-supported plus revenue-supported equals the total the "
                    f"board prints, in every county (off: {_bad[:3]})")
    # Camp is the whole argument in one county: $1.2m the county owes against
    # $19.2m of conduit debt a private borrower repays. A single "county debt"
    # figure would have said Camp owes 16 times what it does.
    _camp = _debt["Camp"]
    check(_camp["has_conduit_debt"] and _camp["tax_supported"] < _camp["revenue_supported"] / 10,
          f"Camp's conduit debt (${_camp['revenue_supported']:,} revenue-supported) "
          f"dwarfs what the county itself owes (${_camp['tax_supported']:,}) — the "
          f"case a single debt figure would have got sixteenfold wrong")
    # THE DEDUPLICATION HELD. 329 issuer names resolve to 254 pages, one per
    # county. A first pass read each name as its own issuer and double-counted
    # the same page under its "-CONDUIT" alias.
    check(_dmeta["county_issuers_listed"] > _dmeta["distinct_issuer_pages"] == 254
          and _dmeta["issuer_pages_fetched"] == 254
          and max(len(v["included_issuers"]) for v in _debt.values()) > 1,
          f"{_dmeta['county_issuers_listed']} issuer NAMES collapse to "
          f"{_dmeta['distinct_issuer_pages']} pages, each read once — the alias "
          f"that made the first pass count Camp's debt twice")
    check(all(any(n_.strip().endswith(" County") for n_ in v["included_issuers"])
              for v in _debt.values() if v["included_issuers"]),
          "every record includes the county itself among its names, so no "
          "county's figure is really some finance corporation's")
    check("never read as" in _dmeta["aggregation_note"]
          and "no taxpayer there is liable" in _dmeta["conduit_note"]
          and "not a rate" in _dmeta["reading_note"]
          and "school district" in _dmeta["scope_note"].lower(),
          "the meta records all four things a reader has to know: what the "
          "revenue figure contains, that conduit debt is nobody's tax burden, "
          "that a balance is not a rate, and that school and MUD debt — usually "
          "the larger part of the bill — is not here at all")

# ---- public water system performance (SDWIS) --------------------------------
# THE FIELD THAT MATTERS IS THE SPLIT, NOT THE TOTAL. Lubbock records 3,674
# violations since 2020 and 900 of them are health-based; the other 2,774 are a
# system failing to sample or failing to file. Those are different facts about a
# utility — one says the water was outside a limit, the other says the paperwork
# was late — and a product that reported "3,674 violations" beside a county
# would be technically true and materially dishonest. The suite pins the split.
_PWS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "data", "pws", "pws.json")
if os.path.exists(_PWS_PATH):
    _pws = json.load(open(_PWS_PATH, encoding="utf-8"))
    check(len(_pws) == 254 and all(
              {"systems", "community_systems", "population_served", "violations",
               "health_based", "unresolved", "categories"} <= set(v)
              for v in _pws.values()),
          "every one of the 254 counties carries a water-system record, counts "
          "and all — a county with no violations is a county with a zero, not a "
          "county that is missing")
    check(all(v["health_based"] <= v["violations"] for v in _pws.values())
          and all(v["systems_with_health_based"] <= v["systems"] or v["systems"] == 0
                  for v in _pws.values()),
          "health-based violations are a SUBSET of violations and the systems "
          "carrying them a subset of the systems — the containment that makes "
          "the two numbers safe to print side by side")
    _lub = _pws["Lubbock"]
    _paper = sum(c["violations"] for c in _lub["categories"]
                 if c["code"] in ("MR", "MON", "RPT"))
    check(_lub["health_based"] < _paper,
          f"Lubbock's paperwork violations ({_paper}) outnumber its health-based "
          f"ones ({_lub['health_based']}) — the case that shows why a single "
          f"violation count would mislead")
    check(all(any(c["code"] in ("MCL", "MRDL", "TT") for c in v["categories"])
              or v["health_based"] == 0 for v in _pws.values()),
          "a county with health-based violations has a health-based CATEGORY to "
          "show for it — EPA's own flag and EPA's own classification agree")
    # No contaminant name is invented. Envirofacts does not serve the lookup
    # table, so an unidentified code must print AS a code and never as a plausible
    # chemical: "code 5200" is a reader's cue to go and look it up, and a wrong
    # name is a reader's cue to stop looking.
    _named = {c["name"] for v in _pws.values() for c in v["worst_contaminants"]}
    check(all(n.startswith("code ") or n.islower() or "(" in n for n in _named),
          f"every contaminant either carries a real lowercase name or prints as "
          f"its bare code — nothing in between (offenders: "
          f"{[n for n in _named if not (n.startswith('code ') or n.islower() or '(' in n)]})")
    # There is deliberately no join from a parcel's CCN to a PWSID: a PUC
    # certificate holder and an EPA system id share no key, and matching them by
    # name would hang one utility's violations on another utility's parcels.
    _pmeta = json.load(open(_PWS_PATH.replace("pws.json", "pws.meta.json"),
                            encoding="utf-8"))
    check("no join to parcel.water_ccn" in _pmeta["join_note"].lower().replace(
              "deliberately no join", "no join")
          and _pmeta["withheld_columns"] and "email_addr" in _pmeta["withheld_columns"],
          "the meta records that the county roll-up comes from SDWIS's own "
          "geography table rather than name matching, and that the named "
          "administrator's email, phone and street address were never requested")

# EVERY source_type IN THE SPEC IS A DECLARED TERM. This is a closed
# vocabulary that nothing validated until "research_report" was added for the
# 2026-09-09 batch and turned out to be brand new — eleven nodes deep before
# anyone noticed the term had never existed. A typo (primary_ordnance,
# state_rules) would have been just as invisible, and the portal branches on
# this field: platform/portal/app.py reads a county as resting on the STATE
# FLOOR when every lot rule's source_type is state_rule or absent, and as
# having its own rule otherwise. A misspelled state_rule silently promotes a
# floor county to a read one.
_SRC_TYPES = {
    "primary_ordinance",   # the county's or district's own adopted instrument
    "primary_agency",      # an agency's own published material, not an ordinance
    "statute",             # Texas statute or administrative code
    "state_rule",          # the 30 TAC 285.4 floor standing in for an unread county
    "research_report",     # reported by research, no instrument read — never a lot figure
    "news", "secondary", "secondary_summary", "none",
}
_seen = {}
def _walk(node, path):
    if isinstance(node, dict):
        pv = node.get("provenance")
        if isinstance(pv, dict) and pv.get("source_type"):
            _seen.setdefault(pv["source_type"], path)
        for k, v in node.items():
            _walk(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk(v, f"{path}[{i}]")
_walk(SPEC, "spec")
check(set(_seen) <= _SRC_TYPES,
      f"every source_type is a declared term (undeclared: "
      f"{ {k: _seen[k] for k in set(_seen) - _SRC_TYPES} })")

# A RESEARCH REPORT MAY SOURCE A LOT FIGURE ONLY WHERE IT IS STRICTER THAN THE
# STATE FLOOR. The rule started life in batch 2 as a flat ban, and batch 3
# showed the ban was aimed at the wrong thing.
#
# What batch 2 caught was eleven counties whose reported figures EQUALLED
# 30 TAC 285.4 exactly. Encoding those as county rules would have moved each
# from "resting on the state floor" to "county rule read" with no number
# changing — a false standing, unrecoverable afterwards. That is still banned.
#
# What batch 3 brought was Sutton, reported at TEN ACRES on a well against the
# one acre this file had assumed. Refusing that figure because its document
# could not be retrieved would have kept the platform advertising ten times the
# lots the county permits. The two cases differ in the direction of the error,
# and the direction is what the rule should turn on:
#
#   a reported figure EQUAL to the floor adds nothing and costs the standing
#   a reported figure BELOW the floor is not lawful anyway — a county may not
#     go under 285.4 — so it can never be the binding number
#   a reported figure ABOVE the floor restricts, and being wrong about it
#     understates yield, which is the recoverable direction; being wrong the
#     other way recommends tracts that cannot be platted, to a buyer
#
# So: strictly above the applicable floor, and UNVERIFIED, or it does not go in
# a lot row at all.
_FLOOR = {"individual_well": 1.0, "public_water_ccn": 0.5,
          "centralized_groundwater": 1.0, "any": 0.5}
_SOFT = ("research_report", "news", "secondary", "secondary_summary")
_bad, _softstat = [], []
for c in SPEC["counties"]:
    for r in c.get("lot_size_rules") or []:
        mla = r.get("min_lot_acres") or {}
        pv = mla.get("provenance") or {}
        if pv.get("source_type") not in _SOFT:
            continue
        # a public-sewer row is not an OSSF lot, so 285.4 does not reach it and
        # there is no floor to be stricter than
        floor = None if r.get("sewer_source") == "public_sewer" else \
            _FLOOR.get(r.get("water_source"))
        # A THIRD WAY TO EARN THE ROW: change the BASIS rather than the number.
        # Nacogdoches measures its acre NET of road and drainage easements and
        # Jim Wells nets the floodplain. The figure equals 285.4 and the tract
        # it describes does not — a net acre is a bigger piece of ground than a
        # gross one, and on a long roadside parcel the difference decides
        # whether a lot fits. Those rows say something the floor cannot, so they
        # belong in lot_size_rules; Houston and Robertson, whose rules coincide
        # with the state in both number and basis, do not and were moved out.
        if (r.get("measured_on") or "gross") != "gross":
            continue
        if floor is not None and (mla.get("value") or 0) <= floor:
            _bad.append((c["name"], r["water_source"], mla.get("value"), floor))
        if pv.get("status") != "UNVERIFIED":
            _softstat.append((c["name"], r["water_source"], pv.get("status")))
check(not _bad,
      f"a lot figure sourced to a research report is STRICTER than the state "
      f"floor it replaces — a figure equal to the floor would move the standing "
      f"without moving the number (offenders: {_bad})")
# ...AND IT IS MATERIAL, NOT BLOCKING. Severity is not a synonym for
# importance here: recompute_readiness treats any BLOCKING+UNVERIFIED node as a
# spec gap that makes the whole county a STUB, and a stub county is dropped from
# the product. Marking Sutton's ten acres BLOCKING — which is what "this is the
# most important number in the entry" suggests — removed Sutton from the map
# entirely on the first run. That is strictly worse than showing ten acres with
# a caveat: it hides the inventory instead of pricing it. The figure is
# scoreable; what is missing is the document, and a missing document is a
# provenance gap.
_hardsev = [(c["name"], r["water_source"])
            for c in SPEC["counties"] for r in c.get("lot_size_rules") or []
            if ((r.get("min_lot_acres") or {}).get("provenance") or {}).get(
                "source_type") in _SOFT
            and ((r.get("min_lot_acres") or {}).get("provenance") or {}).get(
                "severity") == "BLOCKING"]
check(not _hardsev,
      f"a research-sourced lot figure is MATERIAL, never BLOCKING — BLOCKING "
      f"plus UNVERIFIED makes the county a stub and drops it from the product "
      f"(offenders: {_hardsev})")

check(not _softstat,
      f"...and every such figure is UNVERIFIED, because a report is not a read "
      f"instrument however specific its numbers (offenders: {_softstat})")
# Sutton is the case that forced the refinement, pinned by name.
_sut = {(r["water_source"], r.get("sewer_source")): r["min_lot_acres"]["value"]
        for r in [c for c in SPEC["counties"] if c["name"] == "Sutton"][0]["lot_size_rules"]}
check(_sut[("individual_well", "ossf_septic")] == 10.0,
      f"Sutton carries TEN acres on a well and septic, not the one acre it was "
      f"assumed to have — a tenfold overstatement of lot yield removed")

# The twelve batch-2 counties still rest every OSSF lot figure on the state
# floor, which is the whole point: research told us about their permit
# programmes, their fees and their named officials, and told us nothing that
# raises a lot minimum for a lot on a septic system.
#
# THE TEST IS ABOUT OSSF ROWS SPECIFICALLY, AND IT DID NOT USED TO SAY SO. It
# asserted "every lot figure", which held only because 30 TAC 285.4 covers the
# two OSSF pairings and no county had a row outside them. Aransas now does: a
# quarter acre where public water AND public sewer serve the lot. The statute
# prices lots that use an on-site sewage facility, so it is SILENT on that row
# — there is no floor for a report to be quietly promoted over, which is the
# abuse this check exists to catch. Narrowed to the rows the floor governs,
# rather than relaxed.
_b2 = ["Zavala", "Wichita", "Aransas", "Nueces", "Galveston", "Upshur",
       "Cherokee", "Camp", "Deaf Smith", "Lamar", "Hockley", "Scurry"]
_idx = {c["name"]: c for c in SPEC["counties"]}
_b2bad = [(n, r.get("water_source"), r.get("sewer_source"),
           ((r.get("min_lot_acres") or {}).get("provenance") or {}).get("source_type"))
          for n in _b2 for r in _idx[n].get("lot_size_rules") or []
          if r.get("sewer_source") == "ossf_septic"
          and ((r.get("min_lot_acres") or {}).get("provenance") or {}).get("source_type") != "state_rule"]
check(not _b2bad and all(_idx[n].get("ossf_program") for n in _b2),
      f"the twelve batch-2 counties each carry a research finding AND still rest "
      f"every SEPTIC lot figure on the state floor — a fee, a permit rule or a "
      f"named official is not an acreage (offenders: {_b2bad})")
# ...and the one row that is NOT on the floor is not on the floor because the
# floor has nothing to say about it.
_ar = [r for r in _idx["Aransas"]["lot_size_rules"] if r.get("sewer_source") == "public_sewer"]
check(len(_ar) == 1 and _ar[0]["min_lot_acres"]["value"] == 0.25
      and _ar[0]["min_lot_acres"]["provenance"]["status"] == "UNVERIFIED",
      "Aransas's fully-served row carries a quarter acre from a report and stays "
      "UNVERIFIED — 30 TAC 285.4 prices OSSF lots and cannot supply this figure "
      "at any confidence")

# Zavala specifically: nothing from the draft was ingested.
check(_idx["Zavala"]["ossf_program"]["adopts"] == "unknown"
      and "ADOPTION NOT VERIFIED" in _idx["Zavala"]["ossf_program"]["provenance"]["note"]
      and all(r["min_lot_acres"]["value"] in (0.5, 1.0)
              for r in _idx["Zavala"]["lot_size_rules"]),
      "Zavala's published PUBLIC HEARING DRAFT contributed NO figure — the "
      "entry records that its adoption is unverified and holds both rows at "
      "the state floor")

# Batch 3's other half: eight counties where research established something
# real and established NO NUMBER. The temptation with these is to let the
# finding leak into the figure — a county that runs its own OSSF programme
# "probably" requires an acre, a county with a 2022 plat order "probably"
# matches its neighbours. That is precisely the reasoning that put a one-acre
# figure on Sutton, where the real rule is ten. So the contract is: the finding
# is recorded, the figure does not move, and the floor stays marked assumed.
_b3p = {
    "Hudspeth":  ("subdivision_regulations", "rulemaking_status"),
    "Briscoe":   ("subdivision_regulations", "records_request_required"),
    "Foard":     ("subdivision_regulations", "adoption_status"),
    "Pecos":     ("subdivision_regulations", "exist"),
    "Crane":     ("subdivision_regulations", "exist"),
    "Martin":    ("ossf_program", "county_administered"),
    "Upton":     ("ossf_program", "county_administered"),
    "Culberson": ("ossf_program", "permitting_authority"),
}
_missing = [n for n, (k, f) in _b3p.items()
            if f not in (_idx[n].get(k) or {})]
check(not _missing,
      f"each of the eight partial batch-3 counties records what research DID "
      f"establish — a pending hearing, an existing plat order, a county-run "
      f"OSSF programme, a state permitting authority (missing: {_missing})")

_moved = [n for n in _b3p
          if not all(r["min_lot_acres"]["value"] in (0.5, 1.0)
                     and ((r.get("min_lot_acres") or {}).get("provenance") or {}
                          ).get("floor_basis") == "assumed"
                     for r in _idx[n]["lot_size_rules"])]
check(not _moved,
      f"...and NOT ONE of them moved a lot figure or promoted its floor to "
      f"checked — a programme, a hearing notice or a purpose clause is not an "
      f"acreage, and the county instrument is still unread (offenders: {_moved})")

# Hudspeth is the named case: a proposed 2026 document must never be read as
# adopted, and its short ttl is what will bring the question back.
_hud = _idx["Hudspeth"]["subdivision_regulations"]
check(_hud["adoption_order_found"] is False
      and _hud["rulemaking_status"] == "pending_or_adoption_unverified"
      and _hud["provenance"]["ttl_days"] <= 90,
      "Hudspeth's July 2026 hearing is recorded as PROPOSED with no adoption "
      "order found, on a short clock so the county comes back for a re-read "
      "rather than sitting on a stale answer")

# Culberson is the opposite case and the reason floor_basis is not a proxy for
# confidence: the STATE is the OSSF authority here, which makes 285.4 likelier
# to be the operative rule — and still does not promote the row to checked,
# because chapter 232 is a different instrument and nobody has read it.
_cul = _idx["Culberson"]["ossf_program"]
check(_cul["county_administered"] is False
      and _cul["chapter_232_rules_verified"] is False
      and all(((r.get("min_lot_acres") or {}).get("provenance") or {}).get(
              "floor_basis") == "assumed"
              for r in _idx["Culberson"]["lot_size_rules"]),
      "Culberson's OSSF authority is TCEQ Region 6, evidenced by two issued "
      "permits — and the lot rows stay ASSUMED anyway, because the county's "
      "own subdivision instrument is a separate document and is still unread")

# Somervell's two rows in the spec are the proof that one minimum_lot_size
# field could never have held this county: 2 acres is wrong for a parcel on
# public water and 1 acre is wrong for a parcel on a well, and only the pair
# keyed by water source is right for either.
_som = [c for c in SPEC["counties"] if c["name"] == "Somervell"][0]
_by_ws = {r["water_source"]: r for r in _som["lot_size_rules"]}
check(_by_ws["individual_well"]["min_lot_acres"]["value"] == 2.0
      and _by_ws["public_water_ccn"]["min_lot_acres"]["value"] == 1.0
      and _by_ws["individual_well"]["measured_on"] ==
          _by_ws["public_water_ccn"]["measured_on"] == "net_undefined_by_instrument",
      "Somervell carries 2.0 acres on a well and 1.0 on public water, both "
      "NET — two rows keyed by water source, because a single lot-size figure "
      "would be wrong for one half of the county either way")
check(all(r["min_lot_acres"]["provenance"]["status"] == "VERIFIED"
          and r["min_lot_acres"]["provenance"]["source_type"] == "primary_ordinance"
          for r in _som["lot_size_rules"]),
      "...and both rows rest on the county's own ordinance, not the state floor "
      "they replaced")


print("\nthe citation the memo clips")
import site_memo as _sm2                                         # noqa: E402
check(_sm2._clip("short one") == "short one",
      "a citation that fits is left exactly as it is")
_long = "SB 2440 / LGC 232.0032 applies statewide; no county carve-out found in the 2025 Llano County Subdivision Regulations"
check(_sm2._clip(_long).endswith("…") and len(_sm2._clip(_long)) <= 81,
      "a citation that does not fit says so — it read as a whole sentence "
      "ending on a year: " + _sm2._clip(_long)[-30:])
check("  " not in _sm2._clip(_long),
      "...and the clip does not land on a trailing space, which put two spaces "
      "before the date that follows")
check(_sm2._clip(None) == "" and _sm2._clip("") == "",
      "no citation clips to nothing, not to 'None'")

print("\nwhat 180 real memos were saying")
# The sitelines sweep, run against the flagship artifact instead of the rows.
# Three defects, each in a different file, none reachable from a fixture.
import industrialscore as _ind                                   # noqa: E402
import site_memo as _smem                                        # noqa: E402
import sitelines as _slines                                      # noqa: E402
check(_ind._m(0.2) == "under a metre" and _ind._m(48) == "48 m",
      "the industrial card carries the same metres floor — its 'gas pipeline "
      "0 m away' was the strongest fact on the card reading as missing data")
check(_smem._gate_value({"value": None}) == "—"
      and _smem._gate_value({"value": "0.5 ac"}) == "0.5 ac",
      "a gate node with no value prints an em-dash, not the Python literal None "
      "— the memo said '`ossf_program` = None' on every parcel in such a county")
check(_slines.LINES["growth"]({"parcel.lots_1mi": 1}).startswith("1 lot under 2 ac"),
      "one lot is a lot, not '1 lots'")
check("312 lots under 2 ac" in _slines.LINES["growth"]({"parcel.lots_1mi": 312}),
      "...and 312 of them are still lots")

print("\ndistances that do not round the fact away")
import re as _re2                                                # noqa: E402
# The same sweep that caught the acreage: 800 real parcels x 34 rows, looking
# for a quantity printed as a bare zero. Two survived. A gas pipeline 0.2 m
# from the centroid printed "natural gas pipeline 0 m" — the closest thing on
# the row, reading as missing data instead of as a pipeline crossing the tract.
# And "hospital Saint David's Medical Center 0 mi, 1 min by road", where the
# hospital is fifty metres away. Whole miles are right for a drive and wrong
# for something across the road.
check(_slines._m(0.2) == "under a metre" and _slines._m(0.9) == "under a metre",
      "a sub-metre distance says so instead of printing zero")
check(_slines._m(1) == "1 m" and _slines._m(48) == "48 m" and _slines._m(999) == "999 m",
      "...and a metre or more is unchanged")
check(_slines._miles(50) == "50 m" and _slines._miles(159) == "159 m",
      "under a tenth of a mile drops to metres, where the number means something")
check(_slines._miles(800) == "0.5 mi" and _slines._miles(24000) == "15 mi",
      "...a fraction of a mile keeps its decimal, and a real drive stays in whole miles")
check(_slines._dist(0.2) == "under a metre" and _slines._dist(25000) == "15.5 mi",
      "_dist carries the same floor, since seven rows had inlined a copy of it")
_gas = _slines.LINES["utilities"]({"parcel.gas_pipeline_m": 0.2,
                                   "parcel.gas_pipeline_commodity": "Natural Gas"})
check("under a metre" in _gas and "0 m" not in _gas,
      "the utilities row says a pipeline is on top of the centroid: " + _gas[:70])
_hos = _slines.LINES["services"]({"parcel.hospital": "St David's", "parcel.hospital_m": 50.0})
check("50 m" in _hos and not _re2.search(r"(?<![\d.,])0 mi\b", _hos),
      "and the services row puts a hospital across the road in metres: " + _hos[:60])

print("\nacreage at the precision the roll recorded")
# Found by running the readiness engine over 1,800 real parcels: "%,.0f acres"
# reads fine for a ranch and lies about everything smaller. A parcel the roll
# records as 0.014 acres rendered "0 acres on the roll" — a FACT line stating
# something the roll does not say — and every value from 0.5 to 1.49 rendered
# "1 acres", wrong number and wrong plural at once. 292 of 506 misstated lines
# in a three-county sample were sub-acre parcels reading as zero.
import readiness as _rdy                                         # noqa: E402
check(_rdy._acres(0.014) == "0.01 acres" and _rdy._acres(0.255) == "0.26 acres",
      "a sub-acre tract keeps two decimals instead of rounding out of existence")
check(_rdy._acres(1) == "1 acre" and _rdy._acres(1.4) == "1.4 acres"
      and _rdy._acres(2.6) == "2.6 acres",
      "exactly one acre is singular; 1.4 is not '1 acres'")
check(_rdy._acres(40) == "40 acres" and _rdy._acres(1234.5) == "1,234 acres",
      "...and a ranch still reads in whole acres with a thousands separator")
check(_rdy._acres(None) == "no acreage on the roll",
      "an unrecorded acreage says so rather than reading as zero")
_lf = _rdy.land_fit({"parcel.gross_acres": 0.014}, {"acres": (200.0, 2000.0)})
check(any("0.01 acres" in f for f in _lf["facts"])
      and not any(_re2.search(r"(?<![\d.])0 acres", f) for f in _lf["facts"] + _lf["penalties"]),
      "and the land component's own lines carry it: " + str(_lf["facts"]))
_lf0 = _rdy.land_fit({}, {"acres": (200.0, 2000.0)})
check(_lf0["score"] is None and not _lf0["facts"],
      "a parcel with no acreage on the roll is still unscored, not scored at zero")

print("\nsource text, presented readably")
# ACRE stores what the agency published, character for character. NBI's
# FEATURES_DESC really is "TOWN CR  &  UP RR" (15 of 3,594 Texas structures
# carry runs of spaces), FRA's street field really is "ALLEY  STREET", and
# SSURGO names a map unit "Latch-Mollville,  frequently ponded complex". That
# belongs in the field — a consumer joining on it needs the source's own text —
# and not in a row, where it reads as a formatting bug in ACRE rather than
# padding in a federal inventory. Found by rendering all 34 rows over 720 real
# parcels in six counties: 48 rows in the sample carried a run of spaces
# straight from the source, and none of the 24,480 renders raised.
import sitelines as _slines                                       # noqa: E402
_pad = _slines.LINES["bridges"]({"parcel.bridge_posted": "Hughes Adams St over BNSF RR  SW 1ST  NW 1ST",
                                 "parcel.bridge_posted_m": 6920.0,
                                 "parcel.bridge_posted_status": "POSTED FOR LOAD"})
check("BNSF RR SW 1ST NW 1ST" in _pad and "  " not in _pad,
      "a row collapses runs of spaces the source put in a name, so NBI's own "
      "padding does not read as ACRE's formatting: " + _pad[:80])
check(_slines.LINES["bridges"]({}) is None,
      "...and a row with nothing to say is still silent, not an empty string")
check(all(("  " not in v) for k, fn in _slines.LINES.items()
          for v in [fn(REC)] if isinstance(v, str)),
      "...on every row, not just the one that surfaced it")

print("\nthe generated reference pages")
# platform/docs/site-fields.md is the reference page for every parcel.* field the
# passes stamp, generated from the passes' own docstrings. It had silently lost
# 22 of them — twenty of which travel with the site document — because the parser
# wanted two spaces between a field name and its description, and these blocks
# align descriptions in a column: the longest name in a block leaves one space by
# construction, and a name longer than the column leaves none. The separator is
# now one space; these three checks are what makes that safe, and they are the
# checks the strict rule was standing in for.
import glob as _glob, re as _re                                  # noqa: E402
_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(_REPO, "platform", "bulk"))
import field_dictionary as _fdict                                # noqa: E402

_pass_files = sorted(_glob.glob(os.path.join(_REPO, "platform", "bulk", "*_bulk.py")))
_unparsed = []
for _p in _pass_files:
    _src = open(_p, encoding="utf-8").read()
    _m = _re.match(r'(?s)^(?:#[^\n]*\n)*\s*(?:"""|\'\'\')(.*?)(?:"""|\'\'\')', _src)
    for _n, _line in enumerate(_m.group(1).splitlines(), 1) if _m else []:
        if not _line.lstrip().startswith("parcel."):
            continue
        if _fdict.FIELD_RE.match(_line) or _fdict.CONT_RE.match(_line):
            continue
        _unparsed.append(f"{os.path.basename(_p)}:{_n}")
check(not _unparsed,
      f"every line in a pass docstring that begins parcel. is read as a field line "
      f"or a continuation — a field that looks documented and reaches no reader is "
      f"worse than one nobody wrote down (unparsed: {_unparsed})")

_blank = [(os.path.basename(_p), _f) for _p in _pass_files
          for _f, _d in _fdict.fields_of(_p) if not _d.strip()]
check(not _blank,
      f"...and every field it reads carries a description, so relaxing the separator "
      f"cannot admit a bare name with an empty cell ({_blank})")

_text, _total, _mods, _in_site = _fdict.render()
with open(os.path.join(_REPO, "platform", "docs", "site-fields.md"), encoding="utf-8") as _fh:
    _committed = _fh.read()
check(_committed == _text,
      f"platform/docs/site-fields.md is what field_dictionary.py would write today "
      f"({_total} fields, {_mods} modules, {_in_site} in the site document) — "
      f"re-run it after adding a pass")

# gates.md is the same shape and the more expensive one to let drift: it is the
# citation table for every provenance node in county_rules.yaml, and that file
# was edited a dozen times this week. Its header stamps the day it was written,
# so the comparison normalises that one line — the date floating is correct, the
# 1,008 rows under it drifting is not.
import gate_table as _gtab                                       # noqa: E402
_gate_text, _gate_total = _gtab.render()
with open(os.path.join(_REPO, "platform", "docs", "gates.md"), encoding="utf-8") as _fh:
    _gate_committed = _fh.read()
_undate = lambda _t: _re.sub(r"^Generated \d{4}-\d{2}-\d{2} ", "Generated <date> ", _t, flags=_re.M)
check(_undate(_gate_committed) == _undate(_gate_text),
      f"platform/docs/gates.md is what gate_table.py would write from today's "
      f"county_rules.yaml ({sum(_gate_total.values())} cited nodes: "
      + ", ".join(f"{_k} {_v}" for _k, _v in sorted(_gate_total.items()))
      + ") — re-run it after editing a rule")

# ---- taxroll_discover: a district site's file links are scored, never chosen
import taxroll_discover as _td                                   # noqa: E402
_td_page = ('<a href="/wp-content/uploads/2026/08/2026-Hill-CAD-Data-as-of-082726.zip">2026 Hill CAD Appraisal Data Export</a>'
            '<a href="/wp-content/uploads/2026/07/2026-Hill-CAD-Certified-Mineral-Data.zip">Mineral Data Export</a>'
            '<a href="/wp-content/uploads/2019/02/2019-Certified-Roll.xls">2019 certified roll</a>'
            '<a href="/wp-content/uploads/2026/01/Board-Minutes.pdf">minutes</a>'
            '<a href="mailto:x@y">mail</a><a href="/data-downloads/">Data Downloads</a>')
_td_links = _td.links("https://hillcad.org/", _td_page)
check(len(_td_links) == 5 and not any(u.startswith("mailto:") for u, _ in _td_links) and _td_links[0][0] == "https://hillcad.org/wp-content/uploads/2026/08/2026-Hill-CAD-Data-as-of-082726.zip"
      and _td_links[0][1] == "2026 Hill CAD Appraisal Data Export",
      "links are resolved against the page and mailto links are dropped")
_td_files = [(u, t, _td.score(u, t)) for u, t in _td_links if _td.FILE_RX.search(u)]
_td_best = max(_td_files, key=lambda x: x[2])
check(_td_best[0].endswith("082726.zip") and _td.score(*_td_links[1][:2]) < _td_best[2]
      and _td.score(*_td_links[2][:2]) < _td_best[2],
      "the newest appraisal export outscores the mineral export and a 2019 roll; minutes are not a file candidate")
check(_td.PAGE_RX.search("/data-downloads/ Data Downloads") and not _td.PAGE_RX.search("/about-us/ About"),
      "only download, data, export, report and GIS pages are followed")

# ---- deficit_repair: adds the keys the source yields that the enriched file lacks, touches nothing else
import deficit_repair as _dr                                     # noqa: E402
import tempfile as _drtmp, gzip as _drgz
_dr_dir = _drtmp.mkdtemp()
_dr_cty = os.path.join(_dr_dir, "Fakeville.json")
with open(_dr_cty, "w", encoding="utf-8") as _fh:
    json.dump({"A1": {"parcel.apn": "A1", "parcel.acres": 5.0, "parcel.flood_pct": 12.5},
               "A2": {"parcel.apn": "A2", "parcel.acres": 1.0}}, _fh)
_dr_scr = os.path.join(_dr_dir, "scratch.json")
with open(_dr_scr, "w", encoding="utf-8") as _fh:
    json.dump({"A1": {"parcel.apn": "A1", "parcel.acres": 5.0}, "A1#1": {"parcel.apn": "A1", "parcel.acres": 2.0},
               "A3": {"parcel.apn": "A3", "parcel.acres": 9.0}}, _fh)
_dr_out = _dr.merge("Fakeville", _dr_scr, "fake_48999_lp.zip", _dr_dir)
_dr_after = json.load(open(_dr_cty, encoding="utf-8"))
check(_dr_out["added"] == 2 and _dr_out["on_disk_before"] == 2 and _dr_out["on_disk_after"] == 4 and _dr_out["source_yields"] == 3
      and _dr_out["not_in_source"] == 1,
      "two recovered grounds are added; a parcel on disk that today's source lacks is counted, never removed")
check(_dr_after["A1"] == {"parcel.apn": "A1", "parcel.acres": 5.0, "parcel.flood_pct": 12.5} and "A2" in _dr_after
      and _dr_after["A1#1"]["parcel.acres"] == 2.0 and "deficit_repair" in _dr_after["A1#1"]["parcel.repair_note"]
      and "parcel.flood_pct" not in _dr_after["A3"] and list(_dr_after) == ["A1", "A2", "A1#1", "A3"],
      "the stamped record keeps every field, the recovered ones carry the note and no pass field, and order is stable")
_dr_out2 = _dr.merge("Fakeville", _dr_scr, "fake_48999_lp.zip", _dr_dir)
check(_dr_out2["added"] == 0 and json.load(open(_dr_cty, encoding="utf-8")) == _dr_after,
      "a second repair adds nothing and rewrites nothing")
_dr_gz = os.path.join(_dr_dir, "Gzipville.json")
with _drgz.open(_dr_gz, "wt", encoding="utf-8") as _fh:
    json.dump({"B1": {"parcel.apn": "B1"}}, _fh)
with open(_dr_scr, "w", encoding="utf-8") as _fh:
    json.dump({"B1": {"parcel.apn": "B1"}, "B2": {"parcel.apn": "B2"}}, _fh)
_dr.merge("Gzipville", _dr_scr, "g.zip", _dr_dir)
check(_cio.is_gzipped(_dr_gz) and set(_cio.load(_dr_gz)) == {"B1", "B2"},
      "a county kept compressed stays compressed after a repair")

# ---- taxroll_import: the certified appraisal roll CSV (the "Real-Personal - Excel" export)
import taxroll_import as _tic                                    # noqa: E402
_cc_dir = tempfile.mkdtemp()
_cc_hdr = ["Year", "Jurisdiction", "Parcel_ID", "Account", "Name", "Street", "Primary_Category_Code", "Homestead_Code", "Acres",
           "Land_Hs", "Land_Nhs", "Land_Productivity_Market", "Land_1d1", "Land_1d", "Land_Timber", "Market_Value", "Net_Taxable_Value",
           "State_Homestead", "State_Mandated_Over65", "State_Mandated_Disabled", "Optional65", "Local_Disabled", "Road_Homestead",
           "Disabled_Veteran", "Is_Exempt", "Has_Abatement", "Has_Miscellaneous_Exemption"]
_cc_rows = [
    ["2026", "CAD", "1002", "00001-00030-00027-000000", "SOMEONE", "PO BOX 1", "D1", "", "640.0", "0", "0", "326400", "21120", "0", "0", "326400", "21120", "0", "0", "0", "0", "0", "0", "0", "False", "False", "False"],
    ["2026", "CAD", "1003", "00001-00030-00028-000000", "SOMEONE", "PO BOX 1", "A1", "H", "1.0", "20000", "0", "0", "0", "0", "0", "180000", "60000", "100000", "10000", "0", "0", "0", "0", "12000", "False", "False", "False"],
    ["2026", "CAD", "1003", "00001-00030-00028-000000", "SOMEONE ELSE", "PO BOX 2", "A1", "H", "1.0", "20000", "0", "0", "0", "0", "0", "180000", "60000", "100000", "10000", "0", "0", "0", "0", "12000", "False", "False", "False"],
    ["2026", "CAD", "1004", "00001-00030-00029-000000", "CHURCH", "PO BOX 3", "XV", "", "2.0", "0", "50000", "0", "0", "0", "0", "50000", "0", "0", "0", "0", "0", "0", "0", "0", "True", "False", "False"],
    ["2026", "CAD", "9001", "", "A BUSINESS", "PO BOX 4", "L1", "", "0", "0", "0", "0", "0", "0", "0", "9000", "9000", "0", "0", "0", "0", "0", "0", "0", "False", "False", "False"],
]
_cc_path = os.path.join(_cc_dir, "2026 Fake CAD Certified Appraisal Roll - Real-Personal - Excel - 20260710_191448.csv")
with open(_cc_path, "w", encoding="utf-8", newline="") as _fh:
    import csv as _cc_csv
    _w = _cc_csv.writer(_fh); _w.writerow(_cc_hdr); _w.writerows(_cc_rows)
check(_tic.sniff(_cc_path) == "cert_csv" and _tic.is_cert_csv_header(",".join(_cc_hdr)) and not _tic.is_cert_csv_header("a,b,c"),
      "a bare CSV with the roll's columns is recognised without a zip around it")
_cc_recs, _cc_meta = _tic.read_cert_csv(_cc_path, {"00001-00030-00027-000000", "00001-00030-00028-000000", "00001-00030-00029-000000"})
check(set(_cc_recs) == {"00001-00030-00027-000000", "00001-00030-00028-000000", "00001-00030-00029-000000"}
      and _cc_meta["key_column"] == "Account (raw)" and _cc_meta["roll_year"] == "2026" and _cc_meta["as_of"] == "2026-07-10"
      and _cc_meta["ledger"]["records"] == 3 and _cc_meta["ledger"]["rows_merged_into_a_record"] == 1,
      "keyed on the geo id where the county file is; the personal-property row is skipped; a second ownership row folds into its account; the date is the file's own")
_ag = _cc_recs["00001-00030-00027-000000"]; _hs = _cc_recs["00001-00030-00028-000000"]; _ch = _cc_recs["00001-00030-00029-000000"]
check(_ag["sa"] == "open-space" and _ag["agu"] == 21120 and _ag["agm"] == 326400 and _ag["ex"] == ["AG"] and _ag["acct"] == "1002",
      "a D1 tract carries its productivity and market values and the district's own id")
check(_hs["ex"] == ["DV", "HS", "OV65"] and _hs["sa"] == "none" and _hs["mkt"] == 180000 and not _hs["tot"],
      "exemptions come from the amount columns: homestead, over-65 and veteran amounts above zero, nothing from names or addresses")
check(_ch["tot"] and "TOT" in _ch["ex"] and _ch["cls"] == "XV", "Is_Exempt is a total exemption, and an X class says the same")
check("SOMEONE" not in json.dumps(_cc_recs) and "PO BOX" not in json.dumps(_cc_recs), "no owner name or address reaches a record")

_cc_nav = _tic.choose_key([{"geo": "O0025-00-00000-037-06-0", "pid": "10828"}, {"geo": "S0150-00-00000-090-03-0", "pid": "11121"}],
                          {"O0025.00.00000.037.06.0", "S0150.00.00000.090.03.0"})
check(_cc_nav == ("geo", "dots", 2), "a roll that dashes the id the county file dots is keyed by the dotted form, not left unmatched")

if _fails:                                                      # the blocks after the mid-file gate count too
    print(f"{len(_fails)} FAILED")
    sys.exit(1)
print("all ETL transform tests passed")

# ---------------------------------------------------------------- the sweep reads a pCloud share and a file already on disk
print()
print("taxroll_sweep: a district that keeps its roll on a pCloud share")
import taxroll_sweep as _sw
check(_sw.is_pcloud_share("https://u.pcloud.link/publink/show?code=kZYMUV7ZD6GgiyP3moR0gLKHGc1l5Qd0c9xV") and not _sw.is_pcloud_share("https://brazoriacad.org/x.zip"),
      "a pCloud public link is recognised by its host and code; a plain file url is not")
check(_sw.pcloud_code("https://u.pcloud.link/publink/show?code=abc123") == "abc123" and _sw.pcloud_code("https://u.pcloud.link/publink/show") is None,
      "the share code is read from the link's query")
_tree = {"isfolder": True, "name": "(A) CURRENT CERTIFIED ROLL", "contents": [
    {"isfolder": True, "name": "2025_CERTIFIED_ROLL", "contents": [
        {"fileid": 1, "name": "2025-07-25_2025_BRAZORIA_COUNTY_CERTIFIED.zip", "modified": "Fri, 25 Jul 2025 20:39:01 +0000"}]},
    {"isfolder": True, "name": "2026_CERTIFIED_ROLL", "contents": [
        {"fileid": 2, "name": "2026-07-23_2026_BRAZORIA_COUNTY_CERTIFIED.zip", "modified": "Thu, 23 Jul 2026 16:41:37 +0000"},
        {"fileid": 3, "name": "2026_Certified_Mineral_Roll.zip", "modified": "Thu, 23 Jul 2026 14:48:42 +0000"}]},
    {"fileid": 4, "name": "EXAMPLE OF DATA USAGE FOR GIS.pdf", "modified": "Thu, 13 Jun 2019 19:39:28 +0000"}]}
_files = _sw.pcloud_files(_tree)
check(sorted(f["fileid"] for f in _files) == [1, 2, 3, 4], "every file under the share's folders is listed, folders flattened")
_pick = _sw.pick_newest(_files, r"(?i)_BRAZORIA_COUNTY_CERTIFIED\.zip$")
check(_pick and _pick["fileid"] == 2, "the newest file matching the pattern wins by the share's own modified time — the mineral roll and the pdf do not match")
check(_sw.pick_newest(_files, r"NOTHING") is None, "no match is None, not the newest file of any name")
check(_sw.pick_newest(_files, None)["fileid"] == 2, "without a pattern the default names a CERTIFIED zip")

# a refresh that fails keeps the last good import in the ledger
_TMP = tempfile.mkdtemp()
_led_path = os.path.join(_TMP, "led", ".taxroll.json"); os.makedirs(os.path.dirname(_led_path), exist_ok=True)
_L0, _sw.LEDGER = _sw.LEDGER, _led_path
try:
    _sw.record("Fakeco", {"status": "ok", "stamped": 5, "district": "wcad", "source": "https://x/"})
    _sw.record("Fakeco", {"status": "download_failed", "why": "would not download"})
    _e = _sw.ledger()["Fakeco"]
    check(_e["status"] == "ok" and _e["stamped"] == 5 and _e["refresh_failed"]["status"] == "download_failed" and "would not" in _e["refresh_failed"]["why"],
          "a failed refresh does not unimport the roll: the ok entry stays and the failure is recorded beside it")
    _sw.record("Fakeco", {"status": "ok", "stamped": 6, "district": "wcad", "source": "https://x/"})
    check(_sw.ledger()["Fakeco"]["stamped"] == 6 and "refresh_failed" not in _sw.ledger()["Fakeco"], "a good refresh replaces the entry and clears the failure")
    _sw.record("Never", {"status": "download_failed", "why": "x"})
    check(_sw.ledger()["Never"]["status"] == "download_failed", "a county never imported records its failure as before")
finally:
    _sw.LEDGER = _L0

# ---------------------------------------------------------------- appraisal-roll export requests: written, queued, never sent
print()
print("taxroll_requests: the request to a district whose roll export is not published")
import taxroll_requests as _trq
_led = {"Imported": {"status": "ok"}, "Broken": {"status": "unknown_format", "why": "no export this reads inside"}}
_dis = {"Imported": {"site": "https://a.org/", "vendor": "bis"}, "Broken": {"site": "https://b.org/", "vendor": "bis"},
        "Portal": {"site": "https://c.org/", "vendor": "trueprodigy"}, "Dark": {"site": "https://d.org/", "vendor": "unreachable"},
        "Quiet": {"site": "https://e.org/", "vendor": None}, "Seen": {"site": "https://f.org/", "vendor": None}, "Nowhere": {"site": None, "vendor": None}}
_dsc = {"counties": {"Seen": {"candidates": [{"url": "https://f.org/x.xlsx"}]}, "Dark": {"refused": "HTTP 403"}}}
_q = {c: _trq.classify(c, _led, _dis, _dsc, cad_dir=_TMP)[0] for c in _dis}
check(_q["Imported"] is None and _q["Portal"] == "READY_TO_SEND" and _q["Quiet"] == "READY_TO_SEND"
      and _q["Broken"] == "NEEDS_MORE_RESEARCH" and _q["Dark"] == "NEEDS_MORE_RESEARCH" and _q["Seen"] == "NEEDS_MORE_RESEARCH" and _q["Nowhere"] == "NEEDS_MORE_RESEARCH",
      "an imported roll asks nothing; a script-only portal or a read site with no export is ready; an unread file, a dark site or an unknown office needs research first")
with open(os.path.join(_TMP, "OnDisk.taxroll.json"), "w", encoding="utf-8") as fh:
    fh.write("{}")
check(_trq.classify("OnDisk", {"OnDisk": {"status": "download_failed", "why": "x"}}, {"OnDisk": {"site": "https://g.org/"}}, {}, cad_dir=_TMP)[0] is None,
      "a roll file on disk is imported even where the ledger's last word is a failed refresh")
_rq_dir = os.path.join(_TMP, "rq"); _rq_path = _trq.generate("Portal", "Portal County Appraisal District", contact_page="https://c.org/", why="because", directory=_rq_dir)
_rq = open(_rq_path, encoding="utf-8").read()
_rq = " ".join(_rq.split())                                   # the letter wraps at 78 columns; phrases are checked unwrapped
check("NOT SENT" in _rq and "Portal County Appraisal District" in _rq and "552.2615" in _rq and "Owner names and mailing addresses are not needed" in _rq
      and "existing native electronic format" in _rq and _rq_path.endswith("portal_appraisal_roll_export_request.txt"),
      "the letter asks the district for its existing export in its own format, wants no owner fields, asks for the estimate first, and says it was not sent")
check(_trq.slug("San Augustine") == "san_augustine" and _trq.slug("DeWitt") == "dewitt", "file names are lower-case slugs of the county")

# ---------------------------------------------------------------- text exports: a CSV passes, a challenge page and a zip do not
print()
print("statewide_pull.fetch_text: the Socrata CSV the zip fetcher refused")
_spl = _mod("statewide_pull")
_csv_p = os.path.join(_TMP, "wcad_property.csv")
with open(_csv_p, "w", encoding="utf-8") as fh:
    fh.write("﻿QuickRefID,PropertyID,CurrMarketValue\n" + "".join(f"R{i},{i},{i * 1000}\n" for i in range(400)))
_html_p = os.path.join(_TMP, "challenge.html")
with open(_html_p, "w", encoding="utf-8") as fh:
    fh.write("<html><body>" + "checking your browser " * 200 + "</body></html>")
_got = os.path.join(_TMP, "got.csv")
check(_spl.fetch_text("file://" + _csv_p, _got, tries=1, header_has="PropertyID") and os.path.getsize(_got) == os.path.getsize(_csv_p),
      "a CSV export whose header names the column downloads whole, BOM and all")
check(not _spl.fetch_text("file://" + _html_p, _got, tries=1, header_has="PropertyID"), "a challenge page is not a text export")
check(not _spl.fetch_text("file://" + _csv_p, _got, tries=1, header_has="AccountNo"), "a CSV without the column the reader needs is refused")
check(not _spl.fetch("file://" + _csv_p, _got, tries=1), "the zip fetcher still refuses that same CSV — the two checks are different files' checks")

# ---------------------------------------------------------------- the Southwest Data Solutions collector export (Sabine)
print()
print("taxroll_import.read_swds: the collector export, keyed on the geo id the county file dashes")
import zipfile as _zf
import taxroll_import as _ti
_sw_zip = os.path.join(_TMP, "2025_FAKE_COLLECTORS.zip")
_sw_cols = ["collector_id", "collector_yr", "collector_geoid", "collector_lndhs", "collector_lndnonhs", "collector_imphs", "collector_impnonhs",
            "collector_prd", "collector_prdmkt", "collector_tmb", "collector_tmbmkt", "collector_per", "collector_min", "collector_hscaploss",
            "collector_ptdlnd", "collector_ptdimp", "collector_ptdprd", "collector_ptdper", "collector_ptdmin", "collector_hscode",
            "collector_dvcode", "collector_exempt", "collector_name", "collector_addr1"]
def _sw_row(**kw):
    d = {c: "" for c in _sw_cols}; d.update({"collector_yr": "2025", "collector_dvcode": "0", "collector_name": "NOT READ", "collector_addr1": "NOT READ"}); d.update(kw)
    return "|".join(d[c] for c in _sw_cols)
_sw_rows = [
    _sw_row(collector_id="P1", collector_geoid="10000-00010-00000-000000", collector_lndhs="20000", collector_imphs="80000", collector_ptdlnd="A1", collector_ptdimp="A1", collector_hscode="S", collector_hscaploss="5000"),
    _sw_row(collector_id="P2", collector_geoid="10000-00020-00000-000000", collector_prd="1200", collector_prdmkt="90000", collector_ptdlnd="D1", collector_ptdprd="D1"),
    _sw_row(collector_id="P3", collector_geoid="M1234.567.8901.2", collector_min="50000", collector_ptdmin="G1"),
    _sw_row(collector_id="P4", collector_geoid="10000-00040-00000-000000", collector_per="5000", collector_ptdper="L1"),
    _sw_row(collector_id="P5", collector_geoid="10000-00050-00000-000000", collector_lndnonhs="10000", collector_ptdlnd="XV", collector_exempt="X"),
    _sw_row(collector_id="P6", collector_geoid="10000-00060-00000-000000", collector_lndnonhs="15000", collector_ptdlnd="C1", collector_dvcode="2"),
    _sw_row(collector_id="P7", collector_geoid="", collector_lndnonhs="1", collector_ptdlnd="C1"),
    _sw_row(collector_id="P8", collector_geoid="10000-00080-00000-000000", collector_imphs="30000", collector_ptdimp="M1", collector_hscode="H"),
]
_sw_ent = ["collectore_id|collectore_yr|collectore_code|collectore_amtabt|collectore_amtpol", "P6|2025|01|3548660|0", "P1|2025|01|0|0"]
with _zf.ZipFile(_sw_zip, "w") as _z:
    _z.writestr("2025 FAKE COLLECTORS 7.28.25.txt", "﻿" + "|".join(_sw_cols) + "\n" + "\n".join(_sw_rows) + "\n")
    _z.writestr("2025 FAKE COLLECTORS 7.28.25_Entity.txt", "\n".join(_sw_ent) + "\n")
    _z.writestr("2025 FAKE COLLECTORS 7.28.25_matrix.txt", "Summary Report\nDelimiter = |\n")
check(_ti.sniff(_sw_zip) == "swds", "a zip whose text member opens with the collector header is the Southwest Data Solutions export")
_sw_keys = {"10000-00010-00000-000000", "10000-00020-00000-000000", "10000-00050-00000-000000", "10000-00060-00000-000000", "10000-00080-00000-000000", "10000-99999-00000-000000"}
_sw_out, _sw_meta = _ti.read_swds(_sw_zip, _sw_keys)
check(set(_sw_out) == {"10000-00010-00000-000000", "10000-00020-00000-000000", "10000-00050-00000-000000", "10000-00060-00000-000000", "10000-00080-00000-000000"},
      "the mineral row (geo id M…, class G1), the personal-property row (L1) and the row without a geo id are not parcels; the mobile home (M1) is")
_r1 = _sw_out["10000-00010-00000-000000"]
check(_r1["mkt"] == 100000 and _r1["land"] == 20000 and _r1["ex"] == ["HS", "OV65"] and _r1["sa"] == "none" and not _r1["tot"],
      "homestead land + improvement is the market; homestead code S is the over-65 homestead")
_r2 = _sw_out["10000-00020-00000-000000"]
check(_r2["sa"] == "open-space" and _r2["land"] == 90000 and _r2.get("agu") == 1200 and _r2.get("agm") == 90000 and "AG" in _r2["ex"],
      "productivity value and its market make the open-space record: land at market, the ag use value and ag market kept")
check(_sw_out["10000-00050-00000-000000"]["tot"] and "TOT" in _sw_out["10000-00050-00000-000000"]["ex"], "the PTD X class is the totally exempt property")
_r6 = _sw_out["10000-00060-00000-000000"]
check("DV" in _r6["ex"] and "ABT" in _r6["ex"], "the disabled-veteran category is DV; the entity table's abatement amount adds ABT")
check(_sw_out["10000-00080-00000-000000"]["ex"] == ["HS"] and _sw_out["10000-00080-00000-000000"]["cls"] == "M1", "homestead code H is the plain homestead; the class is the improvement's where the land has none")
check(_sw_meta["as_of"] == "2025-07-28" and _sw_meta["roll_year"] == "2025" and _sw_meta["key_column"] == "collector_geoid (raw)" and _sw_meta["accounts"] == 5
      and _sw_meta["ledger"]["why_not_keyed"] == {"no geo id": 1, "personal, utility or mineral class, not a parcel": 2},
      "the as-of date is the file's own, the year the roll's, the key the geo id as written, and the ledger says what was left out and why")
check(_ti.KEY_FORMS["dashes"]("10000.00010.00000.000000") == "10000-00010-00000-000000", "the dashes form turns a dotted id into the county file's dashed one")
check(all("collector_name" not in r and "name" not in r for r in _sw_out.values()), "no name or address column reaches the record")
check(_trq.classify("Seen", _led, _dis, {"counties": {"Seen": {"candidates": [{"url": "https://f.org/x.xlsx"}], "review": {"at": "2026-09-15", "read": True, "verdict": "a totals workbook"}}}}, cad_dir=_TMP)
      == ("READY_TO_SEND", "the crawl's 1 candidate file(s) were reviewed on 2026-09-15 (read): a totals workbook — no roll export is published on the site"),
      "a reviewed candidate set that holds no export makes the request ready, and says what was read")
check(_trq.classify("Broken", _led, _dis, {"counties": {"Broken": {"review": {"at": "2026-09-15", "read": True, "verdict": "one PDF"}}}}, cad_dir=_TMP)[0] == "READY_TO_SEND",
      "a file the sweep could not read is no longer research once it was opened and found to be a report")
check(_trq.classify("Broken", _led, _dis, {"counties": {"Broken": {"review": {"at": "2026-09-15", "read": False, "verdict": "x"}}}}, cad_dir=_TMP)[1].startswith("the crawl's 0 candidate file(s) were reviewed on 2026-09-15 (judged by file name and size)"),
      "a review by name and size says so")


# ---------------------------------------------------------------- groundwater evidence: TWDB observation wells near a parcel
print()
print("gwdb_bulk: nearby observation-well evidence, kept nearby")
import gwdb_bulk as _gw                                              # noqa: E402
import build_index as _bi2                                           # noqa: E402
_TMPG = tempfile.mkdtemp()
# --- names on both sides land on one key
check(_gw.aquifer_keys("Edwards (Balcones Fault Zone)") == {"edwards_bfz"} and _gw.aquifer_keys("EDWARDS") == {"edwards_bfz"}
      and _gw.aquifer_keys("Edwards-Trinity Plateau") == {"edwards_trinity"} == _gw.aquifer_keys("EDWARDS-TRINITY")
      and _gw.aquifer_keys("Carrizo-Wilcox/Queen City") == {"carrizo_wilcox", "queen_city"} and _gw.aquifer_keys("CARRIZO") == {"carrizo_wilcox"}
      and _gw.aquifer_keys("Hueco-Mesilla Bolson") == {"hueco"} == _gw.aquifer_keys("HUECO_BOLSON") and _gw.aquifer_keys("NONE") == set()
      and _gw.aquifer_keys("Trinity / Edwards") == {"trinity", "edwards_bfz"},
      "the overlay's aquifer names and the GWDB's meet on one key, and Edwards BFZ is never confused with Edwards-Trinity")
# --- the trend rule
check(_gw.trend([2000, 2001, 2002, 2003], [10, 11, 12, 13]) is None, "four years is too few for a trend")
check(_gw.trend([2000, 2002, 2004, 2006, 2008], [10, 11, 12, 13, 14]) is None, "five years spanning eight is too short")
_t = _gw.trend([2000, 2003, 2006, 2009, 2012], [10, 13, 16, 19, 22])
check(_t == {"ft_yr": 1.0, "n": 5, "years": 12, "from": 2000}, f"five annual medians over twelve years fit a slope in ft/yr, positive when the depth grows ({_t})")
check(_gw.trend([2000, 2003, 2006, 2009, 2012], [22, 19, 16, 13, 10])["ft_yr"] == -1.0, "a shrinking depth to water is a negative trend — the water rising")
# --- the store, from tiny tables, through summarize(): units, censoring, reliability, radium, the trend window
import pyarrow as _pa, pyarrow.parquet as _pq
def _tbl(rows, schema):
    return _pa.table({k: [r.get(k) for r in rows] for k, _ in schema}, schema=_pa.schema(schema))
_S, _F, _B = _pa.string(), _pa.float64(), _pa.bool_()
_W = [("well", _S), ("county", _S), ("gma", _S), ("gcd", _S), ("aquifer", _S), ("aquifer_code", _S), ("classification", _S), ("lat", _F), ("lon", _F),
      ("coordinate_source", _S), ("well_depth_ft", _F), ("land_elev_ft", _F), ("land_elev_method", _S), ("well_type", _S), ("well_use", _S),
      ("water_level_obs", _S), ("current_level_well", _B), ("quality_available", _S), ("current_quality_well", _B), ("pws_id", _S), ("usgs_site", _S), ("drilled", _S)]
_L = [("well", _S), ("table", _S), ("aquifer", _S), ("date", _S), ("depth_ft", _F), ("water_elev_ft", _F), ("land_elev_ft", _F), ("land_elev_method", _S),
      ("publishable", _B), ("status", _S), ("method", _S), ("questionable", _B), ("agency", _S)]
_Q = [("well", _S), ("table", _S), ("aquifer", _S), ("sampled_aquifer", _S), ("date", _S), ("sample_no", _S), ("reliability", _S), ("code", _S), ("unit", _S),
      ("flag", _S), ("value", _F), ("plus_minus", _F)]
_T = [("well", _S), ("aquifer", _S), ("date", _S), ("test_type", _S), ("yield_gpm", _F), ("yield_at_least", _B), ("drawdown_ft", _F), ("hours", _F)]
_wells = [{"well": "A", "aquifer": "Trinity", "lat": 32.0, "lon": -98.5, "classification": "Major"},
          {"well": "B", "aquifer": "Cross Timbers", "lat": 32.004, "lon": -98.5, "classification": "Minor"},
          {"well": "C", "aquifer": "Trinity", "lat": 32.02, "lon": -98.5, "classification": "Major"},
          {"well": "D", "aquifer": "Trinity", "lat": 40.0, "lon": -98.5, "classification": "Major"},     # outside Texas: dropped
          {"well": "E", "aquifer": "Trinity", "lat": None, "lon": None}]
_levels = ([{"well": "A", "table": "Major", "date": f"{y}-03-01", "depth_ft": 40 + (y - 2000) * 0.5, "publishable": True, "questionable": False, "method": "Steel Tape"} for y in range(2000, 2026)]
           + [{"well": "A", "table": "Major", "date": "2025-06-01", "depth_ft": 200.0, "publishable": False, "status": "Questionable", "questionable": True}]   # not publishable: never the latest
           + [{"well": "A", "table": "Major", "date": "2025-04-01", "depth_ft": 52.5, "publishable": True, "questionable": True, "method": "Steel Tape"}]      # publishable but annotated: latest yes, trend no
           + [{"well": "B", "table": "Minor", "date": "1959-12-10", "depth_ft": 3.0, "publishable": True, "questionable": False, "method": "Steel Tape"}]
           + [{"well": "C", "table": "Major", "date": "2024-01-01", "depth_ft": 60.0, "publishable": True, "questionable": False, "method": "Transducer"}])
_quality = [{"well": "A", "date": "2003-05-02", "code": "71851", "unit": "MG/L AS NO3", "value": 31.0, "reliability": "Sampled in accordance with the TWDB Field Manual"},   # as NO3 → 7.0 as N
            {"well": "A", "date": "2003-05-02", "code": "01000", "unit": "ug/L", "flag": "<", "value": 2.0, "reliability": "Sampled in accordance with the TWDB Field Manual"},
            {"well": "A", "date": "2003-05-02", "code": "70301", "unit": "mg/L", "value": 861.0, "reliability": "Sampled in accordance with the TWDB Field Manual"},
            {"well": "A", "date": "2010-01-01", "code": "70301", "unit": "mg/L", "value": 9999.0, "reliability": "Sample collected from well not sufficiently purged"},    # ignored
            {"well": "A", "date": "1990-01-01", "code": "01002", "unit": "mg/L", "value": 0.015, "reliability": None},                                               # older; and in mg/L
            {"well": "A", "date": "2003-05-02", "code": "09511", "unit": "PC/L", "value": 1.5, "reliability": None},
            {"well": "A", "date": "2003-05-02", "code": "81366", "unit": "PC/L", "value": 2.0, "reliability": None},
            {"well": "B", "date": "1946-07-01", "code": "70301", "unit": "mg/L", "value": 436.0, "reliability": None},
            {"well": "B", "date": "1946-07-01", "code": "00950", "unit": "mg/L", "flag": "<", "value": 0.1, "reliability": None}]
_tests = [{"well": "C", "date": "1998-05-05", "test_type": "Pump", "yield_gpm": 120.0, "yield_at_least": False, "drawdown_ft": 95.0, "hours": 4.0},
          {"well": "A", "date": None, "test_type": "Bailer", "yield_gpm": 30.0, "yield_at_least": True}]
for _name, _rows, _schema in (("wells", _wells, _W), ("levels", _levels, _L), ("quality", _quality, _Q), ("tests", _tests, _T)):
    _pq.write_table(_tbl(_rows, _schema), os.path.join(_TMPG, _name + ".parquet"))
with open(os.path.join(_TMPG, "gwdb.meta.json"), "w", encoding="utf-8") as fh:
    json.dump({"zip_last_modified": "Tue, 15 Sep 2026 02:03:33 GMT", "transformation_version": "gwdb-1", "zip_sha256": "x"}, fh)
_sum = _gw.summarize(_TMPG, os.path.join(_TMPG, "well_summary.json"))
_A, _B_, _C = _sum["wells"]["A"], _sum["wells"]["B"], _sum["wells"]["C"]
check(set(_sum["wells"]) == {"A", "B", "C"} and _sum["wells_located"] == 3, "a well outside Texas or without coordinates is not in the summary")
check(_A["level"] == {"date": "2025-04-01", "ft": 52.5, "method": "Steel Tape"}, f"the latest PUBLISHABLE measurement is the level, whatever a questionable later one says ({_A['level']})")
check(_A["trend"]["n"] == 26 and _A["trend"]["years"] == 25 and abs(_A["trend"]["ft_yr"] - 0.5) < 0.01, f"the trend is fitted on annual medians of publishable, unannotated readings — 0.5 ft/yr deepening ({_A.get('trend')})")
check("trend" not in _B_ and "trend" not in _C, "one reading is no trend")
_q = _A["q"]
check(abs(_q["nitrate_n"]["v"] - 7.0016) < 0.01 and _q["nitrate_n"]["code"] == "71851", f"nitrate reported as NO3 arrives as nitrogen ({_q['nitrate_n']})")
check(_q["arsenic"] == {"v": 2.0, "date": "2003-05-02", "lt": True, "code": "01000"}, f"the newer censored arsenic result wins and is marked less-than ({_q['arsenic']})")
check(_q["tds"]["v"] == 861.0 and _q["tds"]["date"] == "2003-05-02", "a sample from an insufficiently purged well is never the latest")
check(_q["radium"] == {"v": 3.5, "date": "2003-05-02", "lt": False, "basis": "226+228", "code": "09511+81366"}, f"radium 226 and 228 from one sample combine ({_q['radium']})")
check("radium226" not in _q and "radium228" not in _q, "the isotopes do not linger beside the combined figure")
check(_B_["q"]["fluoride"]["lt"] is True and _B_["q"]["fluoride"]["v"] == 0.1, "a less-than fluoride keeps its limit and its flag")
check(_C["test"]["gpm"] == 120.0 and _A["test"]["at_least"] is True and _A["test"]["gpm"] == 30.0, "a yield written 30+ is 30 gpm at least")
check(_sum["vintage"] == "2026-09-15", f"the summary carries the download's own Last-Modified date as a plain day ({_sum['vintage']})")
# --- choosing the well: same aquifer before other, recent before old, nearest inside each tier
_summary = _gw.load_summary(os.path.join(_TMPG, "well_summary.json"))
_summary["vintage"] = "2026-09-15"
_idx = _gw.WellIndex(_summary["wells"], 32.0)
_cands = _idx.within(-98.5, 32.0005, _gw.RADIUS_M)
check([c[1] for c in _cands] == ["A", "B", "C"], f"candidates come nearest first ({[c[1] for c in _cands]})")
_ev = _gw.evidence_for({"parcel.major_aquifer": "Trinity"}, _cands, "2026-09-15")
check(_ev["parcel.gw_level_well"] == "A" and _ev["parcel.gw_level_same_aquifer"] is True and _ev["parcel.gw_level_ft"] == 52.5
      and _ev["parcel.gw_level_trend_ft_yr"] == 0.5 and _ev["parcel.gw_evidence"] == "levels+quality" and _ev["parcel.gw_checked_m"] == 3219.0,
      "a Trinity parcel reads the nearest recent Trinity well, with its trend")
check(_ev["parcel.gw_quality_censored"] == "arsenic" and _ev["parcel.gw_arsenic_ugl"] == 2.0 and abs(_ev["parcel.gw_nitrate_n_mgl"] - 7.0) < 0.01
      and _ev["parcel.gw_radium_pcil"] == 3.5 and _ev["parcel.gw_radium_basis"] == "226+228" and _ev["parcel.gw_tds_date"] == "2003-05-02",
      "chemistry arrives per analyte with its date, the censored one named")
check(_ev["parcel.gw_yield_gpm"] == 30.0 and _ev["parcel.gw_yield_at_least"] is True and "parcel.gw_yield_date" in _ev and _ev["parcel.gw_yield_date"] is None
      and abs(_ev["parcel.gw_yield_well_m"] - _ev["parcel.gw_level_well_m"]) < 0.01,
      "the yield comes from the nearest tested well in the aquifer — A's undated bailer test, written as 30 gpm at least, its date left empty rather than invented")
_ev2 = _gw.evidence_for({"parcel.major_aquifer": "Cross Timbers"}, _cands, "2026-09-15")
check(_ev2["parcel.gw_level_well"] == "B" and _ev2["parcel.gw_level_same_aquifer"] is True and _ev2["parcel.gw_level_date"] == "1959-12-10"
      and "parcel.gw_level_trend_ft_yr" not in _ev2, "a Cross Timbers parcel takes the Cross Timbers well even though its reading is from 1959 — with the date, and no trend")
_ev3 = _gw.evidence_for({"parcel.major_aquifer": "Ogallala"}, _cands, "2026-09-15")
check(_ev3["parcel.gw_level_well"] == "A" and _ev3["parcel.gw_level_same_aquifer"] is False, "with no well in the parcel's aquifer the nearest recent well serves, flagged as a different aquifer")
_ev4 = _gw.evidence_for({"parcel.major_aquifer": "Trinity"}, [], "2026-09-15")
check(_ev4 == {"parcel.gw_checked_m": 3219.0, "parcel.gw_source_vintage": "2026-09-15", "parcel.gw_evidence": "none"}, f"no well within the radius: the radius, the vintage and 'none' — nothing invented ({_ev4})")
# recent before old: a recent Trinity well two miles out beats an old one next door
_old = {"lat": 32.0001, "lon": -98.5, "aq": "Trinity", "level": {"date": "1965-07-09", "ft": 40.0, "method": "Steel Tape"}}
_new = {"lat": 32.025, "lon": -98.5, "aq": "Trinity", "level": {"date": "2024-01-01", "ft": 60.0, "method": "Transducer"}}
_c2 = [(11.0, "old", _old), (2700.0, "new", _new)]
check(_gw.pick(_c2, "level", {"trinity"}, 2026) == ((2700.0, "new", _new), True), "a well read last year two miles off outranks one read in 1965 next door")
check(_gw.pick(_c2, "level", {"trinity"}, 1975) == ((11.0, "old", _old), True), "…and in 1975 the 1965 reading was recent, so the nearer well wins")
# --- end to end on a county file, twice: idempotent, and every field typed for the index
_cad = os.path.join(_TMPG, "Fakeco.json")
with open(_cad, "w", encoding="utf-8") as fh:
    json.dump({"P1": {"location.lat": 32.0005, "location.lon": -98.5, "parcel.major_aquifer": "Trinity", "parcel.gross_acres": 10},
               "P2": {"location.lat": 33.5, "location.lon": -98.5, "parcel.major_aquifer": "Trinity"},
               "P3": {"parcel.major_aquifer": "Trinity"},
               "_meta": "not a parcel"}, fh)
_r1 = _gw.stamp(_cad, _summary); _r2 = _gw.stamp(_cad, _summary)
_after = json.load(open(_cad, encoding="utf-8"))
check(_r1["parcels"] == 2 and _r1["with_level"] == 1 and _r1["with_quality"] == 1 and _r1 == _r2, f"two parcels with coordinates, one with evidence; the second run repeats the first ({_r1})")
check(_after["P1"]["parcel.gw_level_well"] == "A" and _after["P2"]["parcel.gw_evidence"] == "none" and "parcel.gw_checked_m" not in _after["P3"]
      and _after["_meta"] == "not a parcel" and _after["P1"]["parcel.gross_acres"] == 10,
      "the parcel far from every well says none, the one without coordinates is left alone, and nothing else in the file moves")
_bad = {f: _bi2.kind(f) for f in _gw.FIELDS}
_want = {"parcel.gw_level_same_aquifer": "bool", "parcel.gw_quality_same_aquifer": "bool", "parcel.gw_yield_at_least": "bool",
         "parcel.gw_level_ft": "double", "parcel.gw_level_trend_ft_yr": "double", "parcel.gw_tds_mgl": "double", "parcel.gw_arsenic_ugl": "double",
         "parcel.gw_radium_pcil": "double", "parcel.gw_yield_gpm": "double", "parcel.gw_level_trend_n": "double", "parcel.gw_checked_m": "double",
         "parcel.gw_level_well": "string", "parcel.gw_level_date": "string", "parcel.gw_quality_censored": "string", "parcel.gw_evidence": "string",
         "parcel.gw_level_trend_from": "string", "parcel.gw_source_vintage": "string"}
_wrong = {f: (_bad[f], w) for f, w in _want.items() if _bad[f] != w}
check(not _wrong, f"the index types the evidence fields as intended: units are numbers, flags are booleans, ids and dates are text ({_wrong})")
check(all(f in set(_re.findall(r"`(parcel\.[a-z0-9_]+)`", open(os.path.join(os.path.dirname(BULK), "docs", "site-fields.md"), encoding="utf-8").read())) for f in _gw.FIELDS),
      "every evidence field is in the field dictionary, so the index carries it")
# --- the site line says nearby, dated, matched or not, and compares to EPA without declaring safety
import sitelines as _slg                                             # noqa: E402  (_sl is rebound earlier in the file)
_sl_ev = _slg.LINES["groundwater_evidence"]
_line = _sl_ev(dict(_after["P1"]))
check("52 ft below land surface on 2025-04-01" in _line and "same aquifer (Trinity)" in _line and "falling, 0.5 ft/yr over 2000–2025 (26 annual medians)" in _line
      and "arsenic below the 2 µg/L reporting limit" in _line and "TDS above the EPA secondary standard 500 mg/L" in _line and "nearby wells, not this parcel" in _line
      and "unsafe" not in _line and "safe" not in _line.replace("unsafe", ""), f"the evidence line: {_line}")
check("no TWDB observation well within 2 mi" in _sl_ev(dict(_after["P2"])) and "not evidence about the water" in _sl_ev(dict(_after["P2"])), "no well: the absence is named as an absence of evidence")
check(_sl_ev({}) is None and _sl_ev({"parcel.gw_checked_m": 3219.0, "parcel.gw_evidence": "levels", "parcel.gw_level_ft": 3.0, "parcel.gw_level_same_aquifer": False,
                                    "parcel.gw_level_aquifer": "Cross Timbers", "parcel.gw_level_well_m": 876.0, "parcel.gw_level_date": "1959-12-10"}).count("DIFFERENT aquifer (Cross Timbers)") == 1,
      "an unmeasured parcel has no line; a different-aquifer reading is called weaker evidence")

# ---------------------------------------------------------------- groundwater context: zone, minor aquifer, GMA, brackish extent
print()
print("gwcontext_bulk: the setting from TWDB's boundaries, coded as TWDB codes it")
import gwcontext_bulk as _gc                                          # noqa: E402
from landoverlay import Overlays as _OVC                              # noqa: E402
check(_gc.pretty("EDWARDS-TRINITY") == "Edwards-Trinity" and _gc.pretty("HUECO_BOLSON") == "Hueco Bolson" and _gc.pretty("CROSS TIMBERS") == "Cross Timbers"
      and _gc.pretty(None) == "", "layer names read the way the designations pass writes them")
check(_gc.zones([{"AQ_NAME": "TRINITY", "AQUIFER": 1}], "AQ_NAME") == ("Trinity", "Trinity: outcrop")
      and _gc.zones([{"AQ_NAME": "TRINITY", "AQUIFER": 2}, {"AQ_NAME": "EDWARDS", "AQUIFER": 1}], "AQ_NAME") == ("Edwards / Trinity", "Edwards: outcrop / Trinity: downdip")
      and _gc.zones([{"AQ_NAME": "SEYMOUR", "AQUIFER": 0}], "AQ_NAME") == ("Seymour", "Seymour: unclassified")
      and _gc.zones([{"AQ_NAME": "TRINITY", "AQUIFER": 1}, {"AQ_NAME": "TRINITY", "AQUIFER": 2}], "AQ_NAME") == ("Trinity", "Trinity: downdip and outcrop")
      and _gc.zones([], "AQ_NAME") == ("NONE", "NONE"),
      "AQUIFER 1 is outcrop, 2 downdip, 0 unclassified — never guessed; overlapping aquifers are listed each with its own zone")
_TMPC = tempfile.mkdtemp()
def _sq(x0, y0, x1, y1, props):
    return {"type": "Feature", "properties": props, "bbox": [x0, y0, x1, y1],
            "geometry": {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}}
_layers = {"aquifers": [_sq(-99.0, 31.0, -98.0, 32.0, {"AQ_NAME": "TRINITY", "AQUIFER": 1}), _sq(-98.0, 31.0, -97.0, 32.0, {"AQ_NAME": "TRINITY", "AQUIFER": 2})],
           "minor_aquifers": [_sq(-99.0, 31.0, -98.5, 32.0, {"AQU_NAME": "CROSS TIMBERS", "AQUIFER": 1})],
           "gma": [_sq(-99.0, 31.0, -97.0, 32.0, {"GMAnum": 8})],
           "brackish_aquifers": [_sq(-99.0, 31.0, -98.0, 32.0, {"TWDB_AQ": "TRINITY"})]}
for _n, _fs in _layers.items():
    with open(os.path.join(_TMPC, _n + ".geojson"), "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": _fs}, fh)
    with open(os.path.join(_TMPC, _n + ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"source": "test"}, fh)
_cadc = os.path.join(_TMPC, "Fakeco.json")
with open(_cadc, "w", encoding="utf-8") as fh:
    json.dump({"P1": {"location.lat": 31.5, "location.lon": -98.8, "parcel.gross_acres": 5},
               "P2": {"location.lat": 31.5, "location.lon": -97.5},
               "P3": {"location.lat": 30.0, "location.lon": -98.8},
               "P4": {"parcel.gross_acres": 1}}, fh)
_rc = _gc.run(_cadc, _OVC(_TMPC)); _rc2 = _gc.run(_cadc, _OVC(_TMPC))
_ac = json.load(open(_cadc, encoding="utf-8"))
check(_rc == _rc2 and _rc["parcels"] == 3 and _rc["on_outcrop"] == 1 and _rc["on_downdip"] == 1 and _rc["minor_aquifer"] == 1 and _rc["brackish_extent"] == 1,
      f"three parcels with coordinates counted once each way, and the second run repeats the first ({_rc})")
check(_ac["P1"]["parcel.aquifer_zone"] == "Trinity: outcrop" and _ac["P1"]["parcel.minor_aquifer"] == "Cross Timbers" and _ac["P1"]["parcel.minor_aquifer_zone"] == "Cross Timbers: outcrop"
      and _ac["P1"]["parcel.gma"] == "8" and _ac["P1"]["parcel.brackish_aquifer"] == "Trinity" and _ac["P1"]["parcel.gw_context_vintage"] == _gc.VINTAGE and _ac["P1"]["parcel.gross_acres"] == 5,
      "a parcel on the outcrop over the minor aquifer in GMA 8 under a mapped brackish extent reads all four, and keeps its other fields")
check(_ac["P2"]["parcel.aquifer_zone"] == "Trinity: downdip" and _ac["P2"]["parcel.minor_aquifer"] == "NONE" and _ac["P2"]["parcel.brackish_aquifer"] == "NONE" and _ac["P2"]["parcel.gma"] == "8",
      "the downdip parcel outside the minor aquifer and the brackish extent says NONE for those, not nothing")
check(all(_ac["P3"][f] == "NONE" for f in ("parcel.aquifer_zone", "parcel.minor_aquifer", "parcel.gma", "parcel.brackish_aquifer")) and "parcel.gma" not in _ac["P4"],
      "outside every polygon is NONE on every field; a parcel without coordinates is left alone")
check(all(_bi2.kind(f) == "string" for f in _gc.FIELDS), "every context field indexes as text — a GMA number is a label, not a quantity")
check(all(f in set(_re.findall(r"`(parcel\.[a-z0-9_]+)`", open(os.path.join(os.path.dirname(BULK), "docs", "site-fields.md"), encoding="utf-8").read())) for f in _gc.FIELDS),
      "every context field is in the field dictionary")
_gl3 = _slg.LINES["groundwater"]({"parcel.gcd": "NONE", "parcel.major_aquifer": "Trinity", **_ac["P1"]})
check("on the aquifer's outcrop (Trinity: outcrop)" in _gl3 and "minor aquifer Cross Timbers (Cross Timbers: outcrop)" in _gl3 and "Groundwater Management Area 8" in _gl3
      and "brackish water in the Trinity somewhere within this extent" in _gl3 and "not this" in _gl3, f"the groundwater line carries the setting with its caveats: {_gl3}")
_gl4 = _slg.LINES["groundwater"]({"parcel.gcd": "NONE", "parcel.major_aquifer": "Trinity", **_ac["P2"]})
check("downdip (Trinity: downdip) — buried" in _gl4 and "minor aquifer" not in _gl4 and "brackish" not in _gl4, "a downdip parcel is told what that means, and NONE fields add nothing")


# ---------------------------------------------------------------- MAG: TWDB's planning quantity, read as a county table and said as one
print("build_mag / mag: modeled available groundwater by county and aquifer, never an allocation")
import build_mag as _bm                                              # noqa: E402
import mag as _mg                                                    # noqa: E402
import csv                                                           # noqa: E402
_MAGTXT = """
                                Groundwater Management Area (GMA) 99
                      Modeled Available Groundwater for Relevant Aquifers by County
                                          2021 Joint Planning

                                                  Modeled Available Groundwater (acre-feet per year)
                             Regional
                              Water         River
      Aquifer        County  Planning       Basin        2030      2040      2050      2060      2070      2080
                               Area

      Trinity (Paluxy)          Bell      G     Brazos          275       275       275       275       275       275
      Trinity (Hosston)         Bell      G     Brazos        7,900     7,900     7,900     7,900     7,900     7,900
      Edwards Group of the      Bandera   J     Guadalupe        81        81        81        81        81        81
      Edwards-Trinity (Plateau)
      Trinity (Twin Mountains -
      outcrop)                  Hood      G     Brazos            5         5         5         5         5       n/a
      Ogallala and Edwards-                                  19,391    17,897    16,937    16,260    15,764    15,378
                                Andrews   F     Colorado
      Trinity (High Plains)
      Yegua-Jackson             Fayette*  K     Lavaca        1,613     1,613     1,613     1,613     1,613     1,613
      GMA 99 Totals
                                        Trinity Aquifer      8,180     8,180     8,180     8,180     8,180     8,175
                             GMA 99 Total for All Aquifers  29,260    26,766    25,806    25,129    24,633    24,242
* Note: Fayette County GCD Values are for all of Fayette County.

Values from GAM Run 21-099 MAG: Modeled Available Groundwater for the Aquifers in Groundwater Management Area 99.
                                                                                     Page 1 of 1
"""
_pm = _bm.parse_mag_text(_MAGTXT, 99, "fixture.pdf")
_pr = {(r["aquifer"], r["county"], r["basin"]): r for r in _pm["rows"]}
check(len(_pm["rows"]) == 6 and _pm["decades"] == ["2030", "2040", "2050", "2060", "2070", "2080"] and _pm["gam_run"] == "21-099",
      f"six county rows, six decades and the GAM Run come out of the fixture ({len(_pm['rows'])} rows, {_pm['decades']}, {_pm['gam_run']!r})")
check(("Edwards Group of the Edwards-Trinity (Plateau)", "Bandera", "Guadalupe") in _pr, "a suffix line joins the row above it (GMA 9's shape)")
check(("Trinity (Twin Mountains - outcrop)", "Hood", "Brazos") in _pr, "a prefix line ending in '-' joins the row below it (GMA 8's shape)")
check(("Ogallala and Edwards-Trinity (High Plains)", "Andrews", "Colorado") in _pr and _pr[("Ogallala and Edwards-Trinity (High Plains)", "Andrews", "Colorado")]["y2030"] == 19391,
      "a split row takes its county from the next line and its aquifer's tail from the third, joined across the hyphen (GMA 2's shape)")
check(_pr[("Trinity (Twin Mountains - outcrop)", "Hood", "Brazos")]["y2080"] is None and _pr[("Trinity (Twin Mountains - outcrop)", "Hood", "Brazos")]["y2070"] == 5,
      "n/a is an empty decade, not a zero")
check(_pr[("Yegua-Jackson", "Fayette", "Lavaca")]["note"] == "*" and _pm["notes"] == ["* Note: Fayette County GCD Values are for all of Fayette County."],
      "a starred county keeps the star as a note and the footnote is kept with the file")
check(all(r["aquifer_group"] == "Trinity" for r in _pm["rows"] if r["aquifer"].startswith("Trinity")) and _pr[("Trinity (Paluxy)", "Bell", "Brazos")]["subunit"] == "Paluxy"
      and _pr[("Edwards Group of the Edwards-Trinity (Plateau)", "Bandera", "Guadalupe")]["aquifer_group"] == "Edwards-Trinity (Plateau)",
      "subunits fold into their aquifer; an identity parenthetical (Plateau) stays")
_tc = _bm.totals_check(_pm)
check(_tc["by_aquifer"]["Trinity"]["delta"] == 0 and _tc["delta"] == 5 and not _pm["unparsed"],
      f"the file's own per-aquifer total is reproduced, the grand total's disagreement is recorded, nothing is left unparsed ({_tc}, {_pm['unparsed']})")
check(_bm.aquifer_group("Edwards (BFZ)") == ("Edwards (Balcones Fault Zone)", "") and _bm.aquifer_group("Gulf Coast Aquifer System (Chicot and Evangeline)") == ("Gulf Coast", "Chicot and Evangeline")
      and _bm.aquifer_group("Seymour (Pod 7)") == ("Seymour", "Pod 7") and _bm.aquifer_group("Ellenberger-San Saba") == ("Ellenburger-San Saba", ""),
      "TWDB's abbreviations, systems, pods and the one misspelling normalise")
check(_bm.dfc_dates("adopted 8/26/2021 and 11/4/2021 and again 8/26/2021") == ["2021-08-26", "2021-11-04"], "DFC adoption dates are unique, ISO and sorted")
# the lookup, on a table of its own
_MTMP = tempfile.mkdtemp()
_MCSV, _MMETA = os.path.join(_MTMP, "mag.csv"), os.path.join(_MTMP, "mag.meta.json")
with open(_MCSV, "w", encoding="utf-8", newline="") as fh:
    _w = csv.DictWriter(fh, fieldnames=_bm.COLUMNS); _w.writeheader()
    for r in _pm["rows"]:
        r["gam_run"] = "21-099"
        _w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in _bm.COLUMNS})
    _w.writerow({"gma": 98, "gam_run": "21-098", "aquifer": "Trinity (Glen Rose)", "aquifer_group": "Trinity", "subunit": "Glen Rose", "county": "Bell", "note": "", "rwpa": "G", "basin": "Brazos",
                 "y2030": 100, "y2040": 90, "y2050": 80, "y2060": 70, "y2070": 60, "y2080": 50, "source": "x"})
with open(_MMETA, "w", encoding="utf-8") as fh:
    json.dump({"missing": [5], "gmas": {"99": {"dfc_adopted": ["2021-08-26"], "notes": ["* Note: Fayette County GCD Values are for all of Fayette County."]}, "98": {"dfc_adopted": ["2021-01-01"]}}}, fh)
_mg_paths = (_mg.CSV_PATH, _mg.META_PATH)
_mg.CSV_PATH, _mg.META_PATH = _MCSV, _MMETA; _mg.reload()
_sm = _mg.summary("Bell", "99")
check(_sm and _sm["gmas"] == ["99"] and [a["group"] for a in _sm["aquifers"]] == ["Trinity"] and _sm["aquifers"][0]["first_af"] == 8175 and _sm["aquifers"][0]["constant"]
      and _sm["aquifers"][0]["rows"] == 2 and _sm["dfc_adopted"] == ["2021-08-26"], f"Bell's two Trinity subunits sum to one constant figure in GMA 99 ({_sm})")
_sm2 = _mg.summary("Bell County")
check(_sm2 and _sm2["gmas"] == ["98", "99"] and _sm2["aquifers"][0]["first_af"] == 8275 and not _sm2["aquifers"][0]["constant"] and _sm2["aquifers"][0]["last_af"] == 8225,
      "without a GMA the county's rows in every GMA are summed and a changing figure is not called constant")
_sm3 = _mg.summary("Hood", "42")
check(_sm3 and _sm3["gma_fallback"] and _sm3["gmas"] == ["99"] and _sm3["aquifers"][0]["last_year"] == "2070", "a GMA without a row for the county falls back to the county's rows and says so; n/a decades are not counted")
check(_mg.summary("Nowhere") is None and _mg.county_rows("bell", 99) and not _mg.county_rows("Bell", 97), "no rows is None, and the county key is case-blind")
_pl = _slg.LINES["groundwater_planning"]({"parcel.county": "Bell", "parcel.gma": "99", "parcel.major_aquifer": "TRINITY"})
check("Trinity 8,175 acre-ft/yr (2030–2080)" in _pl and "GAM Run 21-099" in _pl and "not an allocation to this parcel" in _pl and "not a permit ceiling" in _pl and "not a measurement" in _pl
      and "adopted 2021-08-26" in _pl, f"the line names the figure, the run, the adoption and what the figure is not: {_pl}")
_pl2 = _slg.LINES["groundwater_planning"]({"parcel.county": "Hood", "parcel.gma": "99", "parcel.major_aquifer": "NONE", "parcel.minor_aquifer": "Woodbine"})
check("none of the county's planned aquifers is the one mapped under this parcel" in _pl2 and "other aquifers planned in the county: Trinity 5 acre-ft/yr" in _pl2,
      f"an aquifer under the parcel that the table does not plan is said, and the county's planned ones are still listed: {_pl2}")
_pl3 = _slg.LINES["groundwater_planning"]({"parcel.county": "Fayette", "parcel.gma": "99", "parcel.minor_aquifer": "YEGUA JACKSON"})
check("Yegua-Jackson 1,613 acre-ft/yr" in _pl3 and "TWDB's note: Fayette County GCD Values are for all of Fayette County" in _pl3, f"the overlay's spelling meets the table's, and a starred row carries TWDB's note: {_pl3}")
check(_slg.LINES["groundwater_planning"]({"parcel.county": "El Paso", "parcel.gma": "5"}).startswith("modeled available groundwater: TWDB's 2021 summary for Groundwater Management Area 5 is not published as a readable table")
      and "carry no county row for Nowhere County" in _slg.LINES["groundwater_planning"]({"parcel.county": "Nowhere"}) and _slg.LINES["groundwater_planning"]({}) is None,
      "a missing summary is a gap in the source, a county without rows is a statement about the tables, and no county is no line")
check(all(k not in (_pl + _pl2 + _pl3).lower() for k in ("allocated", "entitled", "may pump", "can pump")), "no rendering turns the planning quantity into a right to pump")
_mg.CSV_PATH, _mg.META_PATH = _mg_paths; _mg.reload()
# the committed table itself, reconciled through the line
check(all(_mg.keys(n) == {k.replace("-", "_") for k in _gw.aquifer_keys(n)} for n in ("TRINITY", "EDWARDS", "EDWARDS-TRINITY", "CARRIZO", "GULF_COAST", "HUECO_BOLSON", "OGALLALA", "PECOS VALLEY", "SEYMOUR")),
      "the lookup's keys agree with the evidence pass's for every major-aquifer overlay name")
if os.path.exists(_mg.CSV_PATH):
    _bell = sum(int(r["y2030"]) for r in csv.DictReader(open(_mg.CSV_PATH, encoding="utf-8")) if r["gma"] == "8" and r["county"] == "Bell" and r["aquifer_group"] == "Trinity")
    _plb = _slg.LINES["groundwater_planning"]({"parcel.county": "Bell", "parcel.gma": "8", "parcel.major_aquifer": "TRINITY"})
    check(f"Trinity {_bell:,} acre-ft/yr" in _plb and "GAM Run 21-013" in _plb, f"the committed table's Bell/GMA 8 Trinity rows sum to what the line says ({_bell}): {_plb[:120]}")
    _mm = _mg.meta()
    check(_mm.get("rows", 0) >= 980 and _mm.get("counties", 0) >= 225 and all(not e.get("unparsed") for n, e in _mm["gmas"].items() if n not in ("7", "10")),
          f"the committed build is whole: {_mm.get('rows')} rows, {_mm.get('counties')} counties, only GMA 7's and GMA 10's totals-block fragments unparsed")

# ---------------------------------------------------------------- water rights: the workbook joined by number, the owner never read, a neighbour's right said as one
print("build_water_rights / waterrights: TCEQ's water-rights terms beside the stamped diversion point")
import build_water_rights as _bwr                                    # noqa: E402
import waterrights as _wr                                            # noqa: E402
import openpyxl as _ox                                               # noqa: E402
import datetime as _wdt                                              # noqa: E402
_WTMP = tempfile.mkdtemp()
_wb = _ox.Workbook(); _ws = _wb.active; _ws.title = "WR Active"
_ws.append(["WR No", "WR Typ", "Seq", "App No", "WR Issue Date", "Amend", "Owners", "Divert Amt", "Use", "Prio Dt", "Prio Class", "Consumptive Amt", "Stor Amt", "Basin", "WM Area"])
_ws.append([4288, "WRPERM", "1.0", "4288", _wdt.datetime(1964, 10, 5), None, "SOMEONE, PRIVATE", 300, "MUNICIPAL/DOMESTIC", "10/05/1964", None, None, None, "Trinity", "NOT IN WM AREA"])
_ws.append([4288, "ADJ", "2.0", "4288A", _wdt.datetime(1970, 1, 1), "A", "SOMEONE, PRIVATE", 68.5, "AGRICULTURE - IRRIGATION\nRECREATION", "01/01/1970", None, 40, 12, "Trinity", "NOT IN WM AREA"])
_ws.append([7, "ADJ", "1.0", "7", _wdt.datetime(1971, 9, 7), None, "A FAMILY", 242.5, "AGRICULTURE - IRRIGATION", None, "B", None, None, "Rio Grande", "RIO GRANDE"])
_wb.save(os.path.join(_WTMP, "wractive.xlsx"))
_wb2 = _ox.Workbook(); _ws2 = _wb2.active; _ws2.title = "WR Inactive"
_ws2.append(["WR No", "WR Typ", "Seq", "App No", "WR Issue Dt", "Amend", "Status", "Owners", "Divert Amt", "Use", "Prio Dt", "Prio Class", "Date Cancelled", "Consumptive Amt", "Stor Amt", "Basin", "WM Area"])
_ws2.append([21, "WSC", "1.0", "21", _wdt.datetime(1965, 9, 15), None, "EXPIRED", "A DISTRICT", 2000, "MUNICIPAL/DOMESTIC", None, None, _wdt.datetime(2006, 1, 1), None, None, "Trinity", "NOT IN WM AREA"])
_ws2.append([4288, "WSC", "1.0", "4288", _wdt.datetime(1960, 1, 1), None, "CANCELED", "SOMEONE ELSE", 1, "MINING", None, None, _wdt.datetime(1999, 1, 1), None, None, "Trinity", "NOT IN WM AREA"])
_wb2.save(os.path.join(_WTMP, "wrinactive.xlsx"))
_wout = os.path.join(_WTMP, "water_rights.json")
_wmeta = _bwr.build(raw_dir=_WTMP, out_path=_wout, do_download=False)
_wdoc = json.load(open(_wout, encoding="utf-8")); _wraw = open(_wout, encoding="utf-8").read().lower()
check("owner" not in _wraw and "someone" not in _wraw and "family" not in _wraw, "no owner name and no owner column reaches the file")
_e = _wdoc["rights"]["4288"]
check(_e["status"] == "active" and _e["lines"] == 2 and sorted(_e["types"]) == ["ADJ", "WRPERM"] and _e["issued"] == "1964-10-05" and _e["divert_af"] == 368.5
      and _e["consumptive_af"] == 40 and _e["storage_af"] == 12 and _e["uses"] == ["MUNICIPAL/DOMESTIC", "AGRICULTURE - IRRIGATION", "RECREATION"]
      and _e["priority"] == "1964-10-05" and _e["priority_latest"] == "1970-01-01" and _e["basin"] == "Trinity",
      f"a right's lines sum to its diversion, its uses split on the cell's newlines, its priority text becomes ISO, and the active workbook wins over the inactive one ({_e})")
check(_wdoc["rights"]["7"]["prio_class"] == "B" and "priority" not in _wdoc["rights"]["7"] and _wdoc["rights"]["21"]["status"] == "inactive"
      and _wdoc["rights"]["21"]["sub_status"] == "EXPIRED" and _wdoc["rights"]["21"]["cancelled"] == "2006-01-01" and _wmeta["rights"] == 3,
      "a Rio Grande right carries its class and no date; an inactive right carries its status and cancellation")
_wr_path = _wr.PATH; _wr.PATH = _wout; _wr.reload()
check(_wr.number("P4288") == "4288" and _wr.number("C03795") == "3795" and _wr.number("p13234") == "13234" and _wr.number("4288") == "4288" and _wr.number("") is None and _wr.number("Diversion") is None,
      "the viewer's id joins by its number whatever the letter or the zero padding")
_l1 = _slg.LINES["water_rights"]({"parcel.water_right_m": 1900.0, "parcel.water_right_id": "P4288"})
check("surface-water right P4288 has a mapped point 1.2 mi" in _l1 and "permit and certificate of adjudication issued 1964-10-05" in _l1 and "authorized diversion 368.5 acre-ft/yr over 2 authorization lines" in _l1
      and "consumptive 40 acre-ft/yr" in _l1 and "storage 12 acre-ft" in _l1 and "for municipal/domestic, agriculture - irrigation, recreation" in _l1 and "priority 1964-10-05 to 1970-01-01" in _l1
      and "Trinity basin, not in a watermaster area" in _l1 and "confers nothing on this parcel" in _l1 and "Water Availability Model question" in _l1, f"the line says the right's terms and what they are not: {_l1}")
_l2 = _slg.LINES["water_rights"]({"parcel.water_right_m": 50.0, "parcel.water_right_id": "C7"})
check("priority class B (Rio Grande below Amistad)" in _l2 and "Rio Grande basin, Rio Grande watermaster area" in _l2, f"a Rio Grande right is placed by class: {_l2}")
_l3 = _slg.LINES["water_rights"]({"parcel.water_right_m": 300.0, "parcel.water_right_id": "C21"})
check(_l3.startswith("surface-water right C21 has a mapped point 300 m: listed INACTIVE (EXPIRED, 2006-01-01), water supply contract issued 1965-09-15"), f"an inactive right leads with that: {_l3}")
_l4 = _slg.LINES["water_rights"]({"parcel.water_right_m": 120.0, "parcel.water_right_id": "P99999"})
check("not in TCEQ's active or inactive water-rights workbook" in _l4 and "terms are unread" in _l4 and "not this parcel's" in _l4 and _slg.LINES["water_rights"]({}) is None,
      "an id the workbook lacks is said as unread, and no point is no line")
check(all(k not in (_l1 + _l2 + _l3 + _l4).lower() for k in ("this parcel's right", "entitles", "the parcel may divert", "allocated to")), "no rendering makes the neighbour's right the parcel's")
_wr.PATH = _wr_path; _wr.reload()
if os.path.exists(_wr.PATH):
    _wm = _wr.meta()
    check(_wm.get("rights", 0) >= 6000 and _wm.get("vintage") and "owner" not in open(_wr.PATH, encoding="utf-8").read().lower(),
          f"the committed table holds the state's rights ({_wm.get('rights')}, {_wm.get('vintage')}) and no owner")
    _ids = {str(f["properties"].get("NAME")) for f in json.load(open(os.path.join(os.path.dirname(BULK), "..", "data", "facilities", "tceq_water_rights.geojson"), encoding="utf-8"))["features"]} if os.path.exists(os.path.join(os.path.dirname(BULK), "..", "data", "facilities", "tceq_water_rights.geojson")) else set()
    if _ids:
        _hit = sum(1 for i in _ids if _wr.lookup(i))
        check(_hit / len(_ids) >= 0.99, f"the stamped points' ids join the workbook: {_hit:,} of {len(_ids):,}")

# ---------------------------------------------------------------- CCN release: the statute's tests screened, never an entitlement
print("build_ccn_release / ccnrelease: Water Code §13.254 and §13.2541 as a screening")
import build_ccn_release as _bcr                                     # noqa: E402
import ccnrelease as _cr                                             # noqa: E402
_pop = {"Harris": 4731145, "Montgomery": 620443, "Smith": 233479, "Brazos": 233849, "Medina": 50748, "Bexar": 2009324, "Lubbock": 310639, "Campus": 210000}
_adj = {"Harris": ["Montgomery"], "Montgomery": ["Harris"], "Smith": [], "Brazos": [], "Medina": ["Bexar"], "Bexar": ["Medina"], "Lubbock": [], "Campus": []}
_el = _bcr.eligible_counties(_pop, _adj, campuses={"Campus": "Big University"})
check(_el["Harris"]["streamlined"] and _el["Montgomery"]["streamlined"] and "adjacent to Harris" in _el["Montgomery"]["why"],
      "a 1.2-million county and its neighbour meet §13.2541(b)")
check(_el["Smith"]["streamlined"] and "less than 233,500" in _el["Smith"]["why"] and not _el["Brazos"]["streamlined"] and not _el["Campus"]["streamlined"] and "bracket fails" in _el["Campus"]["why"],
      "the 200,000–233,500 bracket holds Smith, misses Brazos by 349 people, and fails where a 40,000-enrolment campus sits")
check(not _el["Medina"]["streamlined"] and "excludes" in _el["Medina"]["why"] and "adjacent to Bexar" in _el["Medina"]["why"] and not _el["Lubbock"]["streamlined"],
      "Medina is adjacent to Bexar and still excluded by the 50,500–52,000 bracket; Lubbock meets no test")
check(_cr.screen({}) is None and _cr.screen({"parcel.water_ccn": "NONE", "parcel.sewer_ccn": "NONE"})["status"] == "no_ccn",
      "no CCN pass is no screen; NONE on both is nothing to release from")
if _cr.table():
    _t = _cr.table()
    check(set(c for c, e in _t["counties"].items() if e["streamlined"]) >= {"Harris", "Dallas", "Tarrant", "Bexar", "Travis", "Comal", "Hays", "Montgomery", "Fort Bend", "Collin", "Denton", "Smith"}
          and not _t["counties"]["Medina"]["streamlined"] and not _t["counties"]["Lubbock"]["streamlined"] and not _t["counties"]["Brazos"]["streamlined"]
          and set(_t["big_cities"]) == {"Houston", "San Antonio", "Dallas", "Austin", "Fort Worth", "El Paso"},
          "the committed table reaches the five big counties, their neighbours, Smith, and the six 500,000+ cities, and not Medina, Lubbock or Brazos")
    _c1 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "Green Valley SUD", "parcel.sewer_ccn": "NONE", "parcel.gross_acres": 120.0, "parcel.county": "Comal", "parcel.in_city": "NONE", "parcel.etj_of": "NONE"})
    check("water CCN Green Valley SUD" in _c1 and "§13.2541 streamlined expedited release: 120.0 acres meets the 25-acre test and Comal County qualifies (adjacent to Bexar" in _c1
          and "§13.254(a-1) expedited release: 120.0 acres meets the 50-acre test" in _c1 and "unread here: whether the tract is actually receiving water or sewer service" in _c1
          and "not an entitlement" in _c1, f"a 120-acre Comal tract under a CCN screens into both paths with the unread elements named: {_c1}")
    _c2 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "Lubbock Water", "parcel.sewer_ccn": "NONE", "parcel.gross_acres": 30.0, "parcel.county": "Lubbock County"})
    check("§13.2541 does not reach Lubbock County" in _c2 and "30.0 acres is under the 50-acre test of §13.254(a-1)" in _c2, f"30 acres in Lubbock: no streamlined county, under the 50-acre test: {_c2}")
    _c3 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "Some WSC", "parcel.sewer_ccn": "NONE", "parcel.gross_acres": 12.0, "parcel.county": "Comal"})
    check("12.0 acres is under both the 25-acre (§13.2541) and 50-acre (§13.254(a-1)) tests" in _c3 and "holder's consent or by PUC decertification" in _c3, f"12 acres is under both tests: {_c3}")
    _c4 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "City of Houston", "parcel.sewer_ccn": "City of Houston", "parcel.gross_acres": 60.0, "parcel.county": "Harris", "parcel.in_city": "NONE", "parcel.etj_of": "Houston"})
    check("in the ETJ of Houston (population 2,304,580) with the certificate held by the city or its utility — §13.254(a-2) bars a petition" in _c4 and "acreage tests are not reached while that bar stands" in _c4 and "meets the 50-acre test" not in _c4,
          f"Houston's ETJ with Houston's certificate is barred, and the bar controls: {_c4}")
    _c5 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "San Antonio Water System", "parcel.sewer_ccn": "NONE", "parcel.gross_acres": 60.0, "parcel.county": "Bexar", "parcel.in_city": "San Antonio", "parcel.etj_of": "NONE"})
    check("inside San Antonio" in _c5 and "§13.254(a-2) bars" in _c5, "SAWS is the city's utility for the bar")
    _c6 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "Aqua Texas", "parcel.sewer_ccn": "NONE", "parcel.gross_acres": 60.0, "parcel.county": "Harris", "parcel.in_city": "Houston"})
    check("§13.254(a-2)" not in _c6 and "§13.2541 streamlined" in _c6, "inside Houston under another holder's certificate the bar does not apply")
    _c7 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "Some WSC", "parcel.sewer_ccn": "NONE", "parcel.county": "Comal"})
    check("the roll carries no acreage, so the 25- and 50-acre tests are unread" in _c7 and "acres meets" not in _c7, "no acreage is unread, not a pass")
    _c8 = _slg.LINES["ccn_release"]({"parcel.water_ccn": "NONE", "parcel.sewer_ccn": "NONE", "parcel.gross_acres": 500.0, "parcel.county": "Harris"})
    check(_c8.startswith("CCN release: no bounded water or sewer certificate covers the centroid"), "no certificate is nothing to release from, whatever the acreage")
    check(all(k not in (_c1 + _c2 + _c3 + _c4 + _c5 + _c6 + _c7).lower() for k in ("is entitled", "will be released", "guaranteed")), "no rendering promises a release")

# ---------------------------------------------------------------- stream gauges: the nearest station's record, said as the river's and not the parcel's
print("build_gauges / gauges: USGS annual means summarised, nearest gauge at render time")
import build_gauges as _bg                                           # noqa: E402
import gauges as _gg                                                 # noqa: E402
_RDB = """# comment
agency_cd\tsite_no\tparameter_cd\tts_id\tloc_web_ds\tyear_nu\tmean_va\tcount_nu
5s\t15s\t5s\t10n\t15s\t4s\t12n\t8n
USGS\t08114000\t00060\t1\t\t2020\t5000.0\t366
USGS\t08114000\t00060\t1\t\t2021\t9000.0\t365
USGS\t08114000\t00060\t1\t\t2022\t1000.0\t120
USGS\t08114000\t00060\t1\t\t2023\t7000.0\t365
USGS\t08114000\t00065\t2\t\t2023\t3.2\t365
USGS\t08999999\t00060\t3\t\t2023\t12.0\t200
"""
_rows = _bg.parse_rdb(_RDB)
check(len(_rows) == 6 and _rows[0]["site_no"] == "08114000" and _rows[0]["mean_va"] == "5000.0", "the RDB reader skips comments and the format row and keys by the header")
_sa = _bg.summarize_annual(_rows)
check(_sa["08114000"] == {"years": 3, "from": 2020, "to": 2023, "median_cfs": 7000.0, "min_cfs": 5000.0, "max_cfs": 9000.0, "latest_year": 2023, "latest_cfs": 7000.0} and "08999999" not in _sa,
      f"a year under 300 daily values is left out, another parameter is ignored, and a site with no complete year has no summary ({_sa})")
_GTMP = tempfile.mkdtemp(); _gpath = os.path.join(_GTMP, "gauges.json")
with open(_gpath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-15"}, "gauges": [
        {"no": "08114000", "name": "Brazos Rv at Richmond, TX", "lat": 29.5825, "lon": -95.7578, "huc": "12070104", "flow": _sa["08114000"]},
        {"no": "08999999", "name": "Dry Ck nr Nowhere, TX", "lat": 29.60, "lon": -95.70, "huc": "12070104"}]}, fh)
_gg_path = _gg.PATH; _gg.PATH = _gpath; _gg.reload()
_n = _gg.nearest(29.59, -95.75)
check(_n and _n["gauge"]["no"] == "08114000" and 800 < _n["m"] < 1300 and "_lat" not in _n["gauge"], f"the nearest gauge by great-circle distance, without the cached radians ({_n})")
check(_gg.nearest(31.5, -100.0) is None and _gg.nearest(None, 1) is None, "beyond the radius, or without coordinates, is None")
_g1 = _slg.LINES["gauge"]({"location.lat": 29.59, "location.lon": -95.75})
check(_g1.startswith("nearest USGS stream gauge 08114000 Brazos Rv at Richmond, TX") and "median annual mean flow 7,000 cfs over 3 complete water years (2020–2023; lowest 5,000, highest 9,000; 2023: 7,000)" in _g1
      and "may not be the parcel's stream" in _g1 and "not water available to this parcel" in _g1, f"the line reads the record and says whose water it is not: {_g1}")
_g2 = _slg.LINES["gauge"]({"location.lat": 29.601, "location.lon": -95.70})
check("08999999 Dry Ck nr Nowhere, TX" in _g2 and "no complete water year of daily flow" in _g2, f"a station without a complete year says so instead of a number: {_g2}")
check("no active USGS stream gauge within 25 mi" in _slg.LINES["gauge"]({"location.lat": 31.5, "location.lon": -100.0}) and _slg.LINES["gauge"]({}) is None,
      "none within the radius is said as none; no coordinates is no line")
_gg.PATH = _gg_path; _gg.reload()
if os.path.exists(_gg.PATH):
    _gm = _gg.meta()
    check(_gm.get("sites", 0) >= 700 and _gm.get("with_flow", 0) >= 500, f"the committed file holds the state's active gauges with flow records ({_gm.get('sites')}, {_gm.get('with_flow')})")

# ---------------------------------------------------------------- reservoirs: the nearest one's day, said as the reservoir's and not the parcel's
print("build_reservoirs / reservoirs: TWDB conditions normalised, nearest reservoir at render time")
import build_reservoirs as _br                                       # noqa: E402
import reservoirs as _rv                                             # noqa: E402
_RDOC = {"Abilene": {"full_name": "Lake Abilene", "short_name": "Abilene", "timestamp": "2026-09-15", "flood_control_lake": None, "volume": 689.0, "elevation": 1992.11, "area": 144.2,
                     "percent_full": 8.7, "conservation_capacity": 7900.0, "conservation_storage": 689.0, "gauge_location": {"type": "Point", "coordinates": [-99.88897705, 32.23457718]},
                     "tags": ["climate_low_rolling_plains", "monitored", "municipal_abilene", "region_brazos_g", "water_supply", "texas", "major", "basin_brazos"]},
         "Addicks": {"full_name": "Addicks Reservoir", "short_name": "Addicks", "timestamp": "2026-09-15", "flood_control_lake": "Y", "volume": None, "elevation": 76.41,
                     "gauge_location": {"type": "Point", "coordinates": [-95.62355804, 29.79133987]}, "tags": ["monitored", "municipal_houston", "basin_san_jacinto", "flood_control"]},
         "Nowhere": {"full_name": "No Gauge", "gauge_location": {"type": "Point", "coordinates": []}}}
_rn = _br.normalize(_RDOC)
check([e["key"] for e in _rn] == ["Abilene", "Addicks"] and _rn[0]["percent_full"] == 8.7 and _rn[0]["basin"] == "Brazos" and _rn[0]["region"] == "Brazos G" and _rn[0]["water_supply"]
      and _rn[0]["supplies"] == ["Abilene"] and not _rn[0]["flood_control_lake"] and _rn[1]["flood_control_lake"] and _rn[1]["flood_control"] and "percent_full" not in _rn[1],
      f"tags become basin, region, purpose and the supplied city; a reservoir without a gauge point is left out; a flood-control lake is flagged ({_rn})")
_RTMP = tempfile.mkdtemp(); _rpath = os.path.join(_RTMP, "reservoirs.json")
with open(_rpath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-15"}, "reservoirs": _rn}, fh)
_rv_path = _rv.PATH; _rv.PATH = _rpath; _rv.reload()
_h = _rv.nearest(32.30, -99.95)
check(_h and _h["reservoir"]["key"] == "Abilene" and 8000 < _h["m"] < 10000 and "_lat" not in _h["reservoir"] and _rv.nearest(31.0, -104.0) is None, f"nearest by great-circle distance within the radius ({_h})")
_r1 = _slg.LINES["reservoir"]({"location.lat": 32.30, "location.lon": -99.95, "parcel.waterbody_name": "Lake Abilene"})
check(_r1.startswith("nearest monitored reservoir Lake Abilene") and "8.7% of conservation storage on 2026-09-15 (689 of 7,900 acre-ft)" in _r1 and "water supply for Abilene" in _r1 and "Brazos basin" in _r1
      and "the parcel's nearest mapped waterbody is Lake Abilene" in _r1 and "not water available to this parcel" in _r1, f"the line reads the day's condition, the purpose and whose water it is not: {_r1}")
_r2 = _slg.LINES["reservoir"]({"location.lat": 29.80, "location.lon": -95.60})
check("Addicks Reservoir" in _r2 and "a flood-control lake, normally empty" in _r2 and "flood control" in _r2, f"a flood-control lake is said as one: {_r2}")
check("no TWDB-monitored reservoir within 25 mi" in _slg.LINES["reservoir"]({"location.lat": 31.0, "location.lon": -104.0}) and _slg.LINES["reservoir"]({}) is None, "none within the radius is said; no coordinates is no line")
_rv.PATH = _rv_path; _rv.reload()
if os.path.exists(_rv.PATH):
    _rm = _rv.meta()
    check(_rm.get("reservoirs", 0) >= 100 and _rm.get("with_percent_full", 0) >= 80, f"the committed file holds the state's monitored reservoirs ({_rm.get('reservoirs')}, {_rm.get('with_percent_full')} with a reading)")

# ---------------------------------------------------------------- drought: the county's weekly map, said as a map
print("build_drought / drought: Drought Monitor county shares, worst-over-half rule, trend")
import build_drought as _bd                                          # noqa: E402
import drought as _dr                                                # noqa: E402
_DCSV = ("MapDate,FIPS,County,State,None,D0,D1,D2,D3,D4,ValidStart,ValidEnd,StatisticFormatID\n"
         "20260908,48453,Travis County,TX,0.00,100.00,78.31,35.17,0.00,0.00,2026-09-08,2026-09-14,1\n"
         "20260616,48453,Travis County,TX,40.00,60.00,20.00,0.00,0.00,0.00,2026-06-16,2026-06-22,1\n"
         "20260908,48001,Anderson County,TX,100.00,0.00,0.00,0.00,0.00,0.00,2026-09-08,2026-09-14,1\n"
         "20260616,48001,Anderson County,TX,0.00,100.00,100.00,0.00,0.00,0.00,2026-06-16,2026-06-22,1\n")
_drows = _bd.parse(_DCSV)
check(len(_drows) == 4 and _drows[0]["county"] == "Travis" and _drows[0]["D2"] == 35.17, "the CSV parses with the county's suffix dropped and the shares as numbers")
check(_bd.worst_level({"D0": 100, "D1": 78.31, "D2": 35.17, "D3": 0, "D4": 0}) == "D1" and _bd.worst_level({"D0": 49.9}) is None and _bd.worst_level({"D0": 100, "D1": 100, "D2": 50.0}) == "D2",
      "the worst category over at least half the county, and none under half")
_DTMP = tempfile.mkdtemp(); _draw = os.path.join(_DTMP, "raw"); os.makedirs(_draw)
_d0 = _wdt.date(2026, 9, 15); _dstart = _d0 - _wdt.timedelta(days=7 * 13 + 6)
for kind in (1, 2):
    with open(os.path.join(_draw, f"tx_{kind}_{_dstart.isoformat()}_{_d0.isoformat()}.csv"), "w", encoding="utf-8") as fh:
        fh.write(_DCSV.replace(",1\n", f",{kind}\n"))
_dout = os.path.join(_DTMP, "drought.json")
_dm = _bd.build(out_path=_dout, raw_dir=_draw, do_download=False, weeks=13, today=_d0)
check(_dm["counties"] == 2 and _dm["maps"] == ["20260616", "20260908"] and _dm["latest_map"] == "20260908", f"two counties and two weekly maps come out of the cached files ({_dm})")
_dr_path = _dr.PATH; _dr.PATH = _dout; _dr.reload()
_st = _dr.status("Travis County")
check(_st and _st["fips"] == "48453" and _st["worst"] == "D1" and _st["worst_earliest"] == "D0" and _st["weeks"] == 2 and _st["cumulative"]["D2"] == 35.17, f"Travis reads its latest week and its earliest ({_st})")
_d1 = _slg.LINES["drought"]({"parcel.county": "Travis"})
check(_d1.startswith("drought (week of 2026-09-08): D1 moderate drought over at least half of Travis County") and "D0 or worse 100%, D1 or worse 78%, D2 or worse 35%" in _d1
      and "deepened since the map of 2026-06-16 (2 weekly maps)" in _d1 and "not a measurement at this parcel" in _d1, f"the line says the week, the level, the shares, the trend and what it is not: {_d1}")
_d2 = _slg.LINES["drought"]({"parcel.county": "Anderson"})
check("none of Anderson County is in drought or abnormally dry" in _d2 and "eased since" in _d2, f"a county out of drought is said so, with the easing: {_d2}")
check(_slg.LINES["drought"]({"parcel.county": "Nowhere"}) is None and _slg.LINES["drought"]({}) is None, "an unknown county or no county is no line")
_dr.PATH = _dr_path; _dr.reload()
if os.path.exists(_dr.PATH):
    _dmm = _dr.meta()
    check(_dmm.get("counties", 0) == 254 and len(_dmm.get("maps", [])) >= 12, f"the committed file holds every county for a quarter of weekly maps ({_dmm.get('counties')}, {len(_dmm.get('maps', []))})")

# ---------------------------------------------------------------- impaired waters: nearness to a listed segment, said as nearness
print("build_impaired / impaired: TCEQ 303(d) segments simplified, nearest at render time")
import build_impaired as _bi3                                        # noqa: E402
import impaired as _im                                               # noqa: E402
_IFEATS = [{"attributes": {"SEG_ID": "0304", "SEG_NAME": "Days Creek", "BASIN_NAME": "Sulphur River Basin", "IR_YEAR": 2026.0, "RETIRED_IND": "N", "IMPAIRED": "Y", "SIZE_": 5.017, "SIZE_UNIT": "Miles",
                           "IMP_AQUATIC_LIFE": "N", "IMP_CONTACT_REC": "Y", "IMP_GENERAL": "N", "IMP_FISH_CONSUMPTION": "N", "IMP_PWS": "N", "IMP_OYSTER_WATERS": "N", "IMP_REC_BEACHES": "N"},
            "geometry": {"paths": [[[-95.00, 33.00], [-95.001, 33.0005], [-94.99, 33.00]]]}},
           {"attributes": {"SEG_ID": "0000", "SEG_NAME": "Collapsed", "IR_YEAR": "2026"}, "geometry": {"paths": [[[-95.5, 33.5]]]}}]
_IPOLY = [{"attributes": {"SEG_ID": "0102", "SEG_NAME": "Lake Meredith", "BASIN_NAME": "Canadian River Basin", "IR_YEAR": "2026", "RETIRED_IND": "N", "IMPAIRED": "Y", "SIZE_": 16235.89, "SIZE_UNIT": "Acres",
                          "IMP_GENERAL": "Y", "IMP_FISH_CONSUMPTION": "Y"},
           "geometry": {"rings": [[[-101.60, 35.70], [-101.50, 35.70], [-101.50, 35.75], [-101.60, 35.75], [-101.60, 35.70]]]}}]
_isegs = _bi3.normalize(_IFEATS, "stream") + _bi3.normalize(_IPOLY, "reservoir")
check([e["seg_id"] for e in _isegs] == ["0304", "0102"] and _isegs[0]["uses"] == ["contact recreation"] and _isegs[0]["ir_year"] == 2026 and _isegs[1]["ir_year"] == 2026
      and _isegs[1]["uses"] == ["general use", "fish consumption"] and _isegs[0]["geometry"]["type"] == "MultiLineString" and _isegs[1]["geometry"]["type"] == "Polygon",
      f"flags become named uses, the year is an int either way, a one-vertex path is dropped ({[(e['seg_id'], e['uses']) for e in _isegs]})")
_ITMP = tempfile.mkdtemp(); _ipath = os.path.join(_ITMP, "impaired.json")
with open(_ipath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-15", "report_years": [2026]}, "segments": _isegs}, fh)
_im_path = _im.PATH; _im.PATH = _ipath; _im.reload()
_n1 = _im.nearest(33.01, -94.995)
check(_n1 and _n1["segment"]["seg_id"] == "0304" and 1000 < _n1["m"] < 1300 and "geometry" not in _n1["segment"], f"the nearest stream segment by distance to the line ({_n1})")
_n2 = _im.nearest(35.72, -101.55)
check(_n2 and _n2["segment"]["seg_id"] == "0102" and _n2["m"] == 0.0, "a centroid inside a listed reservoir is at distance zero")
check(_im.nearest(31.0, -98.0) is None and _im.nearest(None, None) is None, "beyond the radius or without coordinates is None")
_i1 = _slg.LINES["impaired"]({"location.lat": 33.01, "location.lon": -94.995, "parcel.stream_name": "Days Creek"})
check(_i1.startswith("nearest impaired water: Days Creek (stream segment 0304, Sulphur River Basin, 5 miles)") and "listed for contact recreation (TCEQ Integrated Report 2026, 303(d)" in _i1
      and "the parcel's nearest mapped reach is Days Creek" in _i1 and "not a finding about this parcel's water, well or runoff" in _i1, f"the line names the segment, the use, the year and what nearness is not: {_i1}")
_i2 = _slg.LINES["impaired"]({"location.lat": 35.72, "location.lon": -101.55})
check("Lake Meredith (reservoir 0102" in _i2 and "the centroid is inside it" in _i2 and "listed for general use, fish consumption" in _i2, f"inside a listed reservoir is said as inside: {_i2}")
check("no water body listed as impaired within 6 mi" in _slg.LINES["impaired"]({"location.lat": 31.0, "location.lon": -98.0}) and _slg.LINES["impaired"]({}) is None, "none within the radius is said; no coordinates is no line")
_im.PATH = _im_path; _im.reload()
if os.path.exists(_im.PATH):
    _imm = _im.meta()
    check(_imm.get("streams", 0) >= 450 and _imm.get("reservoirs", 0) >= 100 and 2026 in (_imm.get("report_years") or []), f"the committed file holds the current report's segments ({_imm.get('streams')}, {_imm.get('reservoirs')}, {_imm.get('report_years')})")

# ---------------------------------------------------------------- rainfall normals and planning areas: a band average, said as one
print("rainfall: precipitation normal band and planning area at render time")
import rainfall as _rf                                               # noqa: E402
_RTMP2 = tempfile.mkdtemp()
_sqr = lambda x0, y0, x1, y1: {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
with open(os.path.join(_RTMP2, "precip_normals.geojson"), "w", encoding="utf-8") as fh:
    json.dump({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"PrecipInch": 33.0}, "geometry": _sqr(-98.0, 30.0, -97.5, 30.5), "bbox": [-98.0, 30.0, -97.5, 30.5]},
        {"type": "Feature", "properties": {"PrecipInch": 34.0}, "geometry": _sqr(-97.5, 30.0, -97.0, 30.5), "bbox": [-97.5, 30.0, -97.0, 30.5]}]}, fh)
with open(os.path.join(_RTMP2, "precip_normals.meta.json"), "w", encoding="utf-8") as fh:
    json.dump({"vintage": "test normals"}, fh)
with open(os.path.join(_RTMP2, "rwpa.geojson"), "w", encoding="utf-8") as fh:
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"LETTER": "K", "REG_NAME": "Lower Colorado"}, "geometry": _sqr(-98.0, 30.0, -97.0, 30.5), "bbox": [-98.0, 30.0, -97.0, 30.5]}]}, fh)
import functools as _ft                                              # noqa: E402
_rf_ov = _rf._ov
_rf._ov = _ft.lru_cache(maxsize=1)(lambda: _OVC(_RTMP2))
check(_rf.normal_inches(30.25, -97.75) == {"inches": 33, "meta": {"vintage": "test normals"}} and _rf.normal_inches(30.25, -97.25)["inches"] == 34 and _rf.normal_inches(31.0, -97.75) is None
      and _rf.planning_area(30.25, -97.75) == {"letter": "K", "name": "Lower Colorado"} and _rf.planning_area(31.0, -97.75) is None and _rf.normal_inches(None, None) is None,
      "the band's inches and the planning area come from the point; outside every polygon is None")
_rl = _slg.LINES["rainfall"]({"location.lat": 30.25, "location.lon": -97.75, "parcel.county": "Travis"})
check(_rl.startswith("mean annual precipitation about 33 in — the 1981–2010 normal (NRCS/PRISM, test normals) for the band the centroid falls in in Travis County") and "not a measurement at this parcel" in _rl
      and _slg.LINES["rainfall"]({"location.lat": 31.0, "location.lon": -97.75}) is None and _slg.LINES["rainfall"]({}) is None, f"the line says the band's normal and what it is not; outside the bands is no line: {_rl}")
_plk = _slg.LINES["groundwater_planning"]({"parcel.county": "Bell", "parcel.gma": "8", "parcel.major_aquifer": "TRINITY", "location.lat": 30.25, "location.lon": -97.75})
check(", regional water planning area K (Lower Colorado) (TWDB 2021 joint planning" in _plk or "GMA 8, regional water planning area K (Lower Colorado)" in _plk, f"the planning line carries the planning area when the point has one: {_plk[:160]}")
_rf._ov = _rf_ov
if os.path.exists(os.path.join(os.path.dirname(BULK), "..", "data", "overlays", "precip_normals.geojson")):
    check(_rf.normal_inches(30.27, -97.74)["inches"] in range(30, 37) and _rf.normal_inches(31.76, -106.49)["inches"] < 12 and (_rf.planning_area(30.27, -97.74) or {}).get("letter") == "K",
          "the committed overlays put Austin in the low thirties, El Paso under twelve, and Austin in region K")

# ---------------------------------------------------------------- springs: a registered point, said as one
print("build_springs / springs: NWIS springs parsed, nearest at render time")
import build_springs as _bs                                          # noqa: E402
import springs as _sp                                                # noqa: E402
_SRDB = ("# c\nagency_cd\tsite_no\tstation_nm\tsite_tp_cd\tdec_lat_va\tdec_long_va\tdec_coord_datum_cd\tcounty_cd\thuc_cd\taqfr_cd\talt_va\n"
         "5s\t15s\t50s\t7s\t16s\t16s\t10s\t3s\t16s\t8s\t8s\n"
         "USGS\t08103500\tHanna Spgs at Lampasas, TX\tSP\t31.06888889\t-98.1769444\tNAD83\t281\t12070203\t218GLRSU\t1010\n"
         "USGS\t08103501\tNo Coords Spg\tSP\t\t\tNAD83\t281\t\t\t\n"
         "USGS\t08103502\tSecond Spg nr Lampasas, TX\tSP\t31.08\t-98.18\tNAD83\t281\t\t\t\n")
_ssp = _bs.springs(_SRDB, {"218GLRSU": "Glen Rose (upper)"})
check([e["no"] for e in _ssp] == ["08103500", "08103502"] and _ssp[0]["aquifer_cd"] == "218GLRSU" and _ssp[0]["aquifer"] == "Glen Rose (upper)" and _ssp[0]["alt_ft"] == 1010.0 and "aquifer_cd" not in _ssp[1],
      "springs parse with their aquifer code named when the reference knows it; a site without coordinates is dropped")
check(_bs.aquifer_names("<!DOCTYPE html><html>not rdb</html>") == {}, "an HTML page in place of the code reference names nothing, and nothing breaks")
_STMP = tempfile.mkdtemp(); _spath = os.path.join(_STMP, "springs.json")
with open(_spath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-15"}, "springs": _ssp}, fh)
_sp_path = _sp.PATH; _sp.PATH = _spath; _sp.reload()
_sn = _sp.nearest(31.07, -98.17)
check(_sn and _sn["spring"]["no"] == "08103500" and _sn["within"] == 2 and 500 < _sn["m"] < 800 and _sp.nearest(33.0, -98.0) is None, f"the nearest spring, the count within the radius ({_sn})")
_s1 = _slg.LINES["springs"]({"location.lat": 31.07, "location.lon": -98.17, "parcel.gcd": "Saratoga UWCD"})
check(_s1.startswith("nearest USGS-registered spring: Hanna Spgs at Lampasas, TX (site 08103500)") and "USGS local aquifer Glen Rose (upper) (218GLRSU)" in _s1 and "1 other registered spring within 6 mi" in _s1
      and "the district here is Saratoga UWCD" in _s1 and "whether it flows today is unread" in _s1, f"the line names the spring, its aquifer code, the count and what it is not: {_s1}")
check("no USGS-registered spring within 6 mi" in _slg.LINES["springs"]({"location.lat": 33.0, "location.lon": -98.0}) and _slg.LINES["springs"]({}) is None, "none within the radius is said; no coordinates is no line")
_ssp2 = _bs.springs(_SRDB, {})                                      # the reference named nothing at build time
with open(_spath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-15"}, "springs": _ssp2}, fh)
_sp_codes0 = _sp.CODES_PATH; _sp.CODES_PATH = os.path.join(_STMP, "codes.json")
with open(_sp.CODES_PATH, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"version": "test"}, "names": {"218GLRSU": "Glen Rose Limestone, Upper Member"}}, fh)
_sp.reload()
check("USGS local aquifer Glen Rose Limestone, Upper Member (218GLRSU)" in _slg.LINES["springs"]({"location.lat": 31.07, "location.lon": -98.17}),
      "a code the build left unnamed is named at render time from the USGS aquifer-code store")
_sp.CODES_PATH = _sp_codes0
_sp.PATH = _sp_path; _sp.reload()
if os.path.exists(_sp.PATH) and os.path.exists(_sp.CODES_PATH):
    _snc = _sp.nearest(31.07, -98.17)
    check(_snc and _snc["spring"].get("aquifer") and _sp._codes().get("218EDRDA") == "Edwards and Associated Limestones",
          f"the committed springs store's codes are named through the committed code table ({(_snc or {}).get('spring', {}).get('aquifer')})")
if os.path.exists(_sp.PATH):
    check(_sp.meta().get("springs", 0) >= 2000, f"the committed file holds the state's registered springs ({_sp.meta().get('springs')})")

# ---------------------------------------------------------------- watershed: the subbasin, said as a drainage unit
print("rainfall.subbasin / watershed line")
with open(os.path.join(_RTMP2, "huc8.geojson"), "w", encoding="utf-8") as fh:
    json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"HUC_8": "12090205", "SUBBASIN": "Austin-Travis Lakes", "BASIN": "Middle Colorado-Llano", "REGION": "Texas-Gulf Region"},
                                                          "geometry": _sqr(-98.0, 30.0, -97.0, 30.5), "bbox": [-98.0, 30.0, -97.0, 30.5]}]}, fh)
_rf._ov = _ft.lru_cache(maxsize=1)(lambda: _OVC(_RTMP2))
check(_rf.subbasin(30.25, -97.75) == {"huc8": "12090205", "name": "Austin-Travis Lakes", "basin": "Middle Colorado-Llano", "region": "Texas-Gulf Region"} and _rf.subbasin(31.0, -97.75) is None,
      "the subbasin comes from the point; outside every polygon is None")
_w1 = _slg.LINES["watershed"]({"location.lat": 30.25, "location.lon": -97.75, "parcel.stream_name": "Bull Creek"})
check(_w1.startswith("watershed: Austin-Travis Lakes (HUC8 12090205) in the Middle Colorado-Llano basin; the nearest mapped reach is Bull Creek") and "not a permit or planning boundary" in _w1
      and _slg.LINES["watershed"]({"location.lat": 31.0, "location.lon": -97.75}) is None and _slg.LINES["watershed"]({}) is None, f"the line names the unit and what it is not: {_w1}")
_rf._ov = _rf_ov
if os.path.exists(os.path.join(os.path.dirname(BULK), "..", "data", "overlays", "huc8.geojson")):
    check((_rf.subbasin(29.76, -95.37) or {}).get("name") == "Buffalo-San Jacinto", "the committed layer puts downtown Houston in Buffalo-San Jacinto")

# ---------------------------------------------------------------- design storms: a cell's depths, said as an estimate for the cell
print("designstorm.depths / design-storm line")
import tempfile as _tfds, json as _jds                                  # noqa: E402
if BULK not in sys.path:
    sys.path.insert(0, BULK)
import build_designstorm as _bds                                        # noqa: E402
import designstorm as _ds                                               # noqa: E402
_dh, _da = _bds.parse_asc("ncols 3\nnrows 2\nxllcorner -98.0\nyllcorner 30.0\ncellsize 0.5\nNODATA_value -9\n1000 2500 -9\n3210 -9 17001\n")
check(_dh["ncols"] == 3 and _dh["nodata_value"] == -9 and _da.tolist() == [[1000, 2500, -9], [3210, -9, 17001]] and _bds.pack(_da).tolist() == [[100, 250, -1], [321, -1, 1700]],
      "the ASCII grid parses with its header, and packing keeps hundredths with -1 where NOAA left -9")
_dtmp = _tfds.mkdtemp()
_bds.write_store({100: _bds.pack(_da), 2: _bds.pack(_da // 3)}, _dh, os.path.join(_dtmp, "ds.npz"), os.path.join(_dtmp, "ds.meta.json"))
_ds_path, _ds_meta = _ds.PATH, _ds.META
_ds.PATH, _ds.META = os.path.join(_dtmp, "ds.npz"), os.path.join(_dtmp, "ds.meta.json")
_ds.reload()
_d1 = _ds.depths(30.75, -97.75)                                        # row 0 (north half), column 0
_d2 = _ds.depths(30.25, -97.25)                                        # row 1, column 1: missing in both grids
_d3 = _ds.depths(30.25, -96.75)                                        # row 1, column 2
check(_d1 and _d1["100yr"] == 1.0 and _d1["2yr"] == 0.33 and _d1["duration"] == "24-hour" and _d2 is None and _d3 and _d3["100yr"] == 17.0
      and _ds.depths(29.0, -97.75) is None and _ds.depths(None, -97.75) is None and _ds.depths("x", 1) is None,
      f"the cell's depths come back in inches per return period; a missing cell, a point off the grid and bad input give None: {_d1} {_d3}")
_dl = _slg.LINES["design_storm"]({"location.lat": 30.75, "location.lon": -97.75, "parcel.county": "Travis"})
check(_dl.startswith("design storm: 24-hour rainfall of 2-year 0.3 in, 100-year 1.0 in at the 30-arc-second grid cell the centroid falls in in Travis County (NOAA Atlas 14 Volume 11, 2018)")
      and "not a drainage design and not a flood finding" in _dl and "owner" not in _dl.lower()
      and _slg.LINES["design_storm"]({"location.lat": 30.25, "location.lon": -97.25}) is None and _slg.LINES["design_storm"]({}) is None,
      f"the line lists the periods it has, names the cell and what it is not; a missing cell is no line: {_dl}")
_ds.PATH, _ds.META = _ds_path, _ds_meta
_ds.reload()
if os.path.exists(_ds_path) and os.path.exists(_ds_meta):
    _dh_ = _ds.depths(29.76, -95.37) or {}
    check(16.5 <= _dh_.get("100yr", 0) <= 17.5 and _dh_.get("2yr", 0) < _dh_.get("10yr", 0) < _dh_.get("25yr", 0) < _dh_.get("100yr", 0) < _dh_.get("500yr", 0)
          and _ds.depths(27.0, -94.0) is None, f"the committed grids put downtown Houston's 100-year 24-hour depth near 17 in, ordered by return period, and the Gulf is missing: {_dh_}")
    check(sorted(_ds.meta().get("return_periods_years") or []) == [2, 10, 25, 100, 500] and "partial duration" in _ds.meta().get("series", ""),
          "the committed meta names the five return periods and the series NOAA gridded")

# ---------------------------------------------------------------- flood stages: the same gauge's NWS categories, said beside its flow
print("floodstages.for_usgs / the gauge line's NWS clause")
import tempfile as _tffs, json as _jfs                                  # noqa: E402
import build_floodstages as _bfs                                        # noqa: E402
import floodstages as _fs                                               # noqa: E402
_frec = _bfs.normalize({"lid": "AAIT2", "usgsId": "08114000", "name": "Williamson Creek at Manchaca Road at Austin", "county": "Travis", "latitude": 30.2211, "longitude": -97.7933,
                        "inService": {"enabled": True, "message": ""}, "inundation": {"enabled": False},
                        "flood": {"stageUnits": "ft", "categories": {"major": {"stage": 18, "flow": -9999}, "moderate": {"stage": 14, "flow": -9999}, "minor": {"stage": 13, "flow": -9999}, "action": {"stage": -9999, "flow": -9999}},
                                  "crests": {"historic": [{"occurredTime": "2015-10-30T16:12:00Z", "stage": 16.1, "flow": 11293, "preliminary": "O"},
                                                          {"occurredTime": "2019-05-04T03:10:00Z", "stage": 14.94, "flow": 8402, "preliminary": "O"},
                                                          {"occurredTime": "0001-01-01T00:00:00Z", "stage": 99}]}}})
check(_frec["usgs"] == "08114000" and _frec["categories"] == {"minor": {"stage_ft": 13.0}, "moderate": {"stage_ft": 14.0}, "major": {"stage_ft": 18.0}}
      and _frec["crests"][0] == {"stage_ft": 16.1, "date": "2015-10-30", "flow_cfs": 11293.0} and len(_frec["crests"]) == 2 and _frec["in_service"] is True and "fim" not in _frec,
      f"the API record normalizes: -9999 dropped, the undated crest dropped, crests by stage, the service flag read from its object: {_frec}")
check(_bfs.normalize({"lid": "X", "latitude": None, "longitude": -97.0}) is None, "a record without a location is dropped")
_fstmp = _tffs.mkdtemp()
with open(os.path.join(_fstmp, "flood_stages.json"), "w", encoding="utf-8") as fh:
    _jfs.dump({"meta": {"retrieved": "2026-09-16", "read": 1}, "gauges": [_frec, {"lid": "NOUSGS", "name": "x", "lat": 1.0, "lon": 1.0, "in_service": False, "stage_unit": "ft", "categories": {"minor": {"stage_ft": 5.0}}}]}, fh)
_fs_path = _fs.PATH; _fs.PATH = os.path.join(_fstmp, "flood_stages.json"); _fs.reload()
check(_fs.describe(_fs.for_usgs("08114000")) == "NWS flood stages minor 13, moderate 14, major 18 ft; record crest 16.1 ft on 2015-10-30"
      and _fs.for_usgs("00000000") is None and _fs.for_usgs(None) is None and _fs.describe(None) is None
      and _fs.describe(_fs._load()["by_lid"]["NOUSGS"]) == "NWS flood stages minor 5 ft; gauge listed out of service",
      "the record is found by USGS site number and described in order; out of service is said; no record is None")
if os.path.exists(_gpath):
    _gg.PATH = _gpath; _gg.reload()
    _gf1 = _slg.LINES["gauge"]({"location.lat": 29.59, "location.lon": -95.75})
    check("; NWS flood stages minor 13, moderate 14, major 18 ft; record crest 16.1 ft on 2015-10-30 (NWS National Water Prediction Service, read 2026-09-16) — impact stages the forecast office set for that gauge, in gauge-datum feet, not a finding about this parcel" in _gf1
          and _gf1.startswith("nearest USGS stream gauge 08114000 Brazos Rv at Richmond, TX"), f"the gauge line appends the same station's NWS categories after its own record: {_gf1}")
    _gf2 = _slg.LINES["gauge"]({"location.lat": 29.601, "location.lon": -95.70})
    check("NWS flood stages" not in _gf2 and "08999999" in _gf2, "a gauge with no NWS record gets no clause, and no other gauge's is borrowed")
    _gg.PATH = _gg_path; _gg.reload()
_fs.PATH = _fs_path; _fs.reload()
if os.path.exists(_fs_path):
    _fsm = _fs.meta()
    check(_fsm.get("read", 0) >= 600 and _fsm.get("with_categories", 0) >= 300 and (_fs.for_usgs("08158930") or {}).get("lid") == "AAIT2",
          f"the committed store carries the Texas gauges and finds Williamson Creek at Manchaca Road by its USGS number: {_fsm}")

# ---------------------------------------------------------------- disposal wells: RRC's mapped points, said by API number and distance
print("disposal.nearby / disposal-wells line")
import tempfile as _tfdp, json as _jdp                                  # noqa: E402
import build_disposal as _bd                                            # noqa: E402
import disposal as _dp                                                  # noqa: E402
_drecs = _bd.normalize([{"attributes": {"OBJECTID": 1, "API": "35720148"}, "geometry": {"x": -100.75249, "y": 36.42253}},
                        {"attributes": {"OBJECTID": 2, "API": "35720148"}, "geometry": {"x": -100.75249, "y": 36.42253}},
                        {"attributes": {"OBJECTID": 3, "API": "12345678"}, "geometry": {"x": -80.0, "y": 36.0}},
                        {"attributes": {"OBJECTID": 4, "API": ""}, "geometry": {"x": -100.0, "y": 36.0}}], "injection")
check(_drecs == [{"api": "35720148", "kind": "injection", "lat": 36.42253, "lon": -100.75249}], f"duplicates, out-of-state points and blank API numbers are dropped: {_drecs}")
_dptmp = _tfdp.mkdtemp()
with open(os.path.join(_dptmp, "disposal_wells.json"), "w", encoding="utf-8") as fh:
    _jdp.dump({"meta": {"retrieved": "2026-09-16"}, "wells": [{"api": "35720148", "kind": "injection", "lat": 36.4225, "lon": -100.7525},
                                                             {"api": "35720149", "kind": "injection", "lat": 36.43, "lon": -100.7525},
                                                             {"api": "29500029", "kind": "commercial", "lat": 36.46, "lon": -100.7525}]}, fh)
_dp_path = _dp.PATH; _dp.PATH = os.path.join(_dptmp, "disposal_wells.json"); _dp.reload()
_dh = _dp.nearby(36.42, -100.7525)
check(_dh["nearest"]["well"]["api"] == "35720148" and 250 < _dh["nearest"]["m"] < 310 and _dh["within_1mi"] == 2 and _dh["within_2mi"] == 2
      and _dh["commercial"]["well"]["api"] == "29500029" and 4300 < _dh["commercial"]["m"] < 4600, f"the nearest point, the counts within a mile and two, and the nearest commercial point: {_dh}")
check(_dp.nearby(31.0, -100.0)["nearest"] is None and _dp.nearby(31.0, -100.0)["within_2mi"] == 0 and _dp.nearby(None, 1) is None and _dp.nearby("x", "y") is None,
      "nothing within the radius is counts at zero; no coordinates is None")
check(_dp.api_text("35720148") == "42-357-20148" and _dp.api_text("x") == "x" and _dp.api_text(None) == "", "the API number reads as state-county-unique")
_dl1 = _slg.LINES["disposal_wells"]({"location.lat": 36.42, "location.lon": -100.7525, "parcel.county": "Ochiltree"})
check(_dl1.startswith("disposal wells: nearest RRC-mapped injection/disposal well point ") and "of the centroid in Ochiltree County (API 42-357-20148; 2 within 1 mi, 2 within 2 mi); nearest commercial disposal facility point " in _dl1
      and "not status, interval or volumes" in _dl1 and "not a finding about the parcel's groundwater" in _dl1 and "owner" not in _dl1.lower(), f"the line names the point by API number, the counts, the commercial point and what the map is not: {_dl1}")
_dl2 = _slg.LINES["disposal_wells"]({"location.lat": 31.0, "location.lon": -100.0})
check(_dl2.startswith("disposal wells: no RRC-mapped injection or disposal well point within 5 mi of the centroid (RRC public viewer, read 2026-09-16)") and _slg.LINES["disposal_wells"]({}) is None,
      f"none within the radius is said as none within it; no coordinates is no line: {_dl2}")
_dp.PATH = _dp_path; _dp.reload()
if os.path.exists(_dp_path):
    check(_dp.meta().get("wells", 0) >= 40000 and (_dp.nearby(31.42, -103.49) or {}).get("nearest") and _dp.nearby(31.42, -103.49)["within_2mi"] >= 1,
          "the committed store carries the mapped points and finds them near Pecos")

# ---------------------------------------------------------------- lake evaporation: the quad's balance, said as a quad average
print("evaporation.quad_at / evaporation line")
import tempfile as _tfev, json as _jev                                  # noqa: E402
import build_evaporation as _be                                         # noqa: E402
import evaporation as _ev                                               # noqa: E402
_es = _be.summarize([{"period": "1954-01-01T06:00:00.000", "gross_evaporation": 60.0, "precipitation": 20.0, "net_evaporation": 40.0},
                     {"period": "1955-01-01T06:00:00.000", "gross_evaporation": 70.0, "precipitation": 10.0, "net_evaporation": 60.0},
                     {"period": "1940-01-01T06:00:00.000", "gross_evaporation": None, "precipitation": 13.65, "net_evaporation": None}])
check(_es == {"years": 2, "from": 1954, "to": 1955, "mean": {"gross_evaporation": 65.0, "precipitation": 15.0, "net_evaporation": 50.0},
              "latest": {"year": 1955, "gross_evaporation": 70.0, "precipitation": 10.0, "net_evaporation": 60.0}} and _be.summarize([]) == {},
      f"yearly rows summarize over the complete years the three series share: {_es}")
_evtmp = _tfev.mkdtemp()
with open(os.path.join(_evtmp, "evaporation.json"), "w", encoding="utf-8") as fh:
    _jev.dump({"meta": {"data_through": "December 2025"}, "quads": [{"quad": "104", "geometry": {"type": "Polygon", "coordinates": [[[-104, 36], [-103, 36], [-103, 37], [-104, 37], [-104, 36]]]}, **_es}]}, fh)
_ev_path = _ev.PATH; _ev.PATH = os.path.join(_evtmp, "evaporation.json"); _ev.reload()
check((_ev.quad_at(36.5, -103.5) or {}).get("quad") == "104" and "geometry" not in (_ev.quad_at(36.5, -103.5) or {}) and _ev.quad_at(30.0, -97.0) is None and _ev.quad_at(None, 1) is None,
      "the quad comes from the point; outside every quad or without coordinates is None")
_el = _slg.LINES["evaporation"]({"location.lat": 36.5, "location.lon": -103.5, "parcel.county": "Dallam"})
check(_el.startswith("lake evaporation: TWDB quad 104 (Dallam County) averages 65 in/yr gross lake-surface evaporation against 15 in/yr precipitation, net 50 in/yr (1954–1955, 2 complete years; 1955: gross 70, precipitation 10, net 60; TWDB Water Data for Texas, data through December 2025)")
      and "not a measurement at this parcel or of any pond on it" in _el and "owner" not in _el.lower()
      and _slg.LINES["evaporation"]({"location.lat": 30.0, "location.lon": -97.0}) is None and _slg.LINES["evaporation"]({}) is None, f"the line says the quad's balance and what it is not: {_el}")
_ev.PATH = _ev_path; _ev.reload()
if os.path.exists(_ev_path):
    check(_ev.meta().get("quads_written") == 91 and (_ev.quad_at(30.27, -97.74) or {}).get("quad") == "710", "the committed store carries 91 quads and puts downtown Austin in quad 710")

# ---------------------------------------------------------------- water system: the mapped service area, said as where a utility reports serving
print("pwsarea.areas_at / water-system line")
import tempfile as _tfpa, json as _jpa                                  # noqa: E402
import build_pws_areas as _bpa                                          # noqa: E402
import pwsarea as _pa                                                   # noqa: E402
_pasq = [[-98.0, 30.0], [-98.0, 30.5], [-97.0, 30.5], [-97.0, 30.0], [-98.0, 30.0]]          # clockwise: an Esri outer ring
_pahole = [[-97.6, 30.2], [-97.4, 30.2], [-97.4, 30.3], [-97.6, 30.3], [-97.6, 30.2]]       # counter-clockwise: a hole
_pag = _bpa.rings_to_geometry([_pasq, _pahole])
check(_pag["type"] == "Polygon" and len(_pag["coordinates"]) == 2 and _bpa.rings_to_geometry([]) is None and _bpa.rings_to_geometry([[[0, 0], [0, 1]]]) is None,
      f"Esri rings become a polygon with its hole; nothing or a degenerate ring is None: {_pag['type'] if _pag else _pag}")
_pafeats = _bpa.normalize([{"attributes": {"PWSId": "tx0220001", "PWSName": "CITY OF ALPINE", "Source": "System", "Active": 1, "LUpDateTime": 1755524360000, "SubmitDateTime": 1605798289000}, "geometry": {"rings": [_pasq, _pahole]}},
                           {"attributes": {"PWSId": "", "PWSName": "x"}, "geometry": {"rings": [_pasq]}}])
check(len(_pafeats) == 1 and _pafeats[0]["properties"] == {"PWSID": "TX0220001", "NAME": "CITY OF ALPINE", "ACTIVE": 1, "SOURCE": "System", "UPDATED": "2025-08-18", "SUBMITTED": "2020-11-19"}
      and _pafeats[0]["bbox"] == [-98.0, 30.0, -97.0, 30.5], f"the feature carries the id upper-cased, the flags and the dates, with a bbox; a blank id is dropped: {_pafeats[0]['properties'] if _pafeats else _pafeats}")
_pasys = _bpa.systems([{"pwsid": "TX0220001", "pws_name": "CITY OF ALPINE", "pws_type_code": "CWS", "pws_activity_code": "A", "gw_sw_code": "GW", "owner_type_code": "L",
                        "population_served_count": "6035", "service_connections_count": "2911", "is_wholesaler_ind": "N", "primary_source_code": "GW"}, {"pwsid": ""}])
check(_pasys == {"TX0220001": {"name": "CITY OF ALPINE", "type": "CWS", "activity": "A", "gw_sw": "GW", "owner_type": "L", "population": 6035, "connections": 2911, "wholesaler": False, "primary_source": "GW"}},
      f"SDWIS rows become one fact record per id, counts as integers: {_pasys}")
_patmp = _tfpa.mkdtemp()
with open(os.path.join(_patmp, "pws_areas.geojson"), "w", encoding="utf-8") as fh:
    _jpa.dump({"type": "FeatureCollection", "features": _pafeats}, fh)
with open(os.path.join(_patmp, "pws_areas.meta.json"), "w", encoding="utf-8") as fh:
    _jpa.dump({"retrieved": "2026-09-16", "features": 1}, fh)
with open(os.path.join(_patmp, "systems.json"), "w", encoding="utf-8") as fh:
    _jpa.dump({"meta": {"retrieved": "2026-09-16"}, "systems": _pasys}, fh)
_pa_ov, _pa_sys = _pa._ov, _pa.SYSTEMS
_pa._ov = _ft.lru_cache(maxsize=1)(lambda: _OVC(_patmp)); _pa.SYSTEMS = os.path.join(_patmp, "systems.json"); _pa._systems.cache_clear()
_paa1, _paa3 = _pa.areas_at(30.1, -97.9), _pa.areas_at(31.0, -97.5)
check(_paa1 == [{"pwsid": "TX0220001", "name": "CITY OF ALPINE", "active": True, "source": "System", "updated": "2025-08-18"}] and _paa3 == [] and _pa.areas_at(None, 1) is None,
      f"the area comes from the point; outside every area is an empty list; no coordinates is None: {_paa1}")
check(_pa.describe_system(_pa.system("tx0220001")) == "community system, groundwater, 6,035 served, 2,911 connections" and _pa.system("TX9999999") is None and _pa.describe_system(None) == "",
      "the system's facts read in order by id, case-insensitively; an unknown id is None")
import pwsrestrict as _pwr0                                              # noqa: E402
_pwr0_path = _pwr0.PATH; _pwr0.PATH = os.path.join(os.path.dirname(_pwr0_path), "no-such-restrictions.json"); _pwr0.reload()   # the fixture's system may sit on TCEQ's live list
import waterloss as _wl0                                              # noqa: E402
_wl0_path = _wl0.PATH; _wl0.PATH = os.path.join(os.path.dirname(_wl0_path), "no-such-audits.json"); _wl0.reload()               # and may have filed a water loss audit
import ucmrresults as _uc0                                            # noqa: E402
_uc0_path = _uc0.PATH; _uc0.PATH = os.path.join(os.path.dirname(_uc0_path), "no-such-ucmr.json"); _uc0.reload()                 # and may have monitored under UCMR
_pwl1 = _slg.LINES["water_system"]({"location.lat": 30.1, "location.lon": -97.9, "parcel.water_ccn": "10001"})
_pwr0.PATH = _pwr0_path; _pwr0.reload(); _wl0.PATH = _wl0_path; _wl0.reload(); _uc0.PATH = _uc0_path; _uc0.reload()
check(_pwl1.startswith("water system: the centroid lies inside the mapped service area of TX0220001 CITY OF ALPINE, boundary updated 2025-08-18 — SDWIS: community system, groundwater, 6,035 served, 2,911 connections (TWDB water service boundaries, provisional, read 2026-09-16; SDWIS read 2026-09-16) — where the utility reports serving")
      and "not a will-serve commitment, not an available-capacity figure and not a tap" in _pwl1 and "water CCN (10001) is the right to serve" in _pwl1 and "owner" not in _pwl1.lower(),
      f"the line names the system, its inventory, the dates and what the map is not: {_pwl1}")
_pwl1u = _slg.LINES["water_system"]({"location.lat": 30.1, "location.lon": -97.9, "parcel.water_ccn": "10001"})
if _uc0.system("TX0220001"):
    check("under UCMR" in _pwl1u and "sampled at the system's own points, never at this parcel" in _pwl1u,
          "with the real store in place the system's UCMR monitoring reaches the same line")
_pwl2 = _slg.LINES["water_system"]({"location.lat": 31.0, "location.lon": -97.5})
check(_pwl2.startswith("water system: the centroid lies outside every mapped public water system service area TWDB holds (1 provisional boundary, read 2026-09-16)") and "not evidence that none could" in _pwl2
      and "whether any water CCN covers the centroid" in _pwl2 and _slg.LINES["water_system"]({}) is None, f"outside every area is said as outside, never as unserved: {_pwl2}")
_pa._ov = _pa_ov; _pa.SYSTEMS = _pa_sys; _pa._systems.cache_clear(); _pa._ov.cache_clear() if hasattr(_pa._ov, "cache_clear") else None
if _pa.has_layer() and os.path.exists(_pa_sys):
    _paau = _pa.areas_at(30.27, -97.74) or []
    check(_pa.meta().get("features", 0) >= 4000 and any(a["pwsid"] == "TX2270001" for a in _paau) and (_pa.system("TX2270001") or {}).get("type") == "CWS",
          f"the committed layer puts downtown Austin in TX2270001's area and SDWIS knows it as a community system: {[a['pwsid'] for a in _paau]}")

# ---------------------------------------------------------------- state water plan: the county's projections, said as projections
print("waterplan.county / water-plan line")
import tempfile as _tfwp, json as _jwp                                  # noqa: E402
import build_water_plan as _bwp                                         # noqa: E402
import waterplan as _wp                                                 # noqa: E402
_wprow = lambda name, typ, cty, pre, vals: {"EntityId": "1", "EntityName": name, "WugType": typ, "WugRegion": "K", "WugCounty": cty, "EntityIsSplit": "N", **{f"{pre}{d}": str(v) for d, v in zip(_bwp.DECADES, vals)}}
_wps = _bwp.summarize(needs=[_wprow("AUSTIN", "MUNICIPAL", "TRAVIS", "N", [0, 100, 200, 300, 400, 500]), _wprow("FARM A", "IRRIGATION", "TRAVIS", "N", [0, 0, 0, 0, 0, 0]), _wprow("X", "MUNICIPAL", "LOVING", "N", [0] * 6)],
                      demands=[_wprow("AUSTIN", "MUNICIPAL", "TRAVIS", "D", [1000, 1100, 1200, 1300, 1400, 1500]), _wprow("FARM A", "IRRIGATION", "TRAVIS", "D", [50] * 6), _wprow("X", "MUNICIPAL", "LOVING", "D", [10] * 6)],
                      existing=[{**_wprow("AUSTIN", "MUNICIPAL", "TRAVIS", "WS", [600] * 6), "SourceName": "LAKE"}, {**_wprow("AUSTIN", "MUNICIPAL", "TRAVIS", "WS", [400, 400, 400, 400, 400, 400]), "SourceName": "WELLS"},
                                {**_wprow("FARM A", "IRRIGATION", "TRAVIS", "WS", [50] * 6), "SourceName": "RIVER"}, {**_wprow("X", "MUNICIPAL", "LOVING", "WS", [20] * 6), "SourceName": "WELLS"}],
                      population=[_wprow("AUSTIN", "MUNICIPAL", "TRAVIS", "P", [1000, 1100, 1200, 1300, 1400, 1500]), _wprow("X", "MUNICIPAL", "LOVING", "P", [10] * 6)])
_wpt = _wps["Travis"]
check(set(_wps) == {"Travis", "Loving"} and _wpt["demand"]["TOTAL"]["2030"] == 1150.0 and _wpt["need"]["TOTAL"]["2070"] == 500.0 and _wpt["supply"]["TOTAL"]["2030"] == 1050.0
      and _wpt["population"]["2070"] == 1500 and _wpt["top_needs"]["2070"] == [{"name": "AUSTIN", "type": "MUNICIPAL", "af": 500.0}] and "2030" in _wpt["top_needs"] and _wps["Loving"]["need"]["TOTAL"]["2070"] == 0.0,
      f"rows sum by county and type with supply summed over sources; the largest needs are kept by group: {_wpt['demand']['TOTAL']}")
_wptmp = _tfwp.mkdtemp()
with open(os.path.join(_wptmp, "water_plan.json"), "w", encoding="utf-8") as fh:
    _jwp.dump({"meta": {"plan": "2022 State Water Plan", "retrieved": "2026-09-16"}, "counties": _wps}, fh)
_wp_path = _wp.PATH; _wp.PATH = os.path.join(_wptmp, "water_plan.json"); _wp.reload()
check((_wp.county("travis") or {}).get("population", {}).get("2030") == 1100 and _wp.county("Travis County") is _wp.county("TRAVIS") and _wp.county("Nowhere") is None and _wp.county(None) is None
      and _wp.leading_need_types(_wp.county("Travis"), 2070) == [("municipal", 500.0)], "the county reads by any spelling; the leading need types are positive only")
_wpl1 = _slg.LINES["water_plan"]({"parcel.county": "Travis"})
check(_wpl1.startswith("state water plan: Travis County's water user groups project demand of 1,150 acre-ft/yr in 2030 and 1,550 in 2070 against existing supply of 1,050 in 2030; identified needs — the demand of groups short of their own existing supply — of 100 acre-ft/yr in 2030 (municipal 100) and 500 in 2070 (municipal 500); the largest 2070 needs by group: AUSTIN (municipal, 500) (TWDB 2022 State Water Plan, read 2026-09-16)")
      and "not a permit, not supply available to this parcel and not a finding about it" in _wpl1 and "owner" not in _wpl1.lower(), f"the line says the county's demand, supply, needs and who leads them, and what it is not: {_wpl1}")
_wpl2 = _slg.LINES["water_plan"]({"parcel.county": "Loving"})
check("no identified need in any decade — every group projects its existing supply to meet its demand" in _wpl2 and _slg.LINES["water_plan"]({"parcel.county": "Nowhere"}) is None and _slg.LINES["water_plan"]({}) is None,
      f"no need is said as none under the plan's assumptions; an unknown county or none is no line: {_wpl2}")
_wp.PATH = _wp_path; _wp.reload()
if os.path.exists(_wp_path):
    _wpc = _wp.county("Travis") or {}
    check(_wp.meta().get("counties") == 254 and _wpc.get("population", {}).get("2030", 0) > 1_000_000 and _wpc.get("need", {}).get("TOTAL", {}).get("2070", 0) > 0,
          "the committed plan carries all 254 counties and Travis's projections")

# ---------------------------------------------------------------- watermaster: how diversions are administered, said as administration
print("watermaster.area_at / watermaster line")
import tempfile as _tfwm, json as _jwm                                  # noqa: E402
import watermaster as _wm                                               # noqa: E402
_wmtmp = _tfwm.mkdtemp()
with open(os.path.join(_wmtmp, "watermaster.geojson"), "w", encoding="utf-8") as fh:
    _jwm.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"WM_AREA": "Brazos"}, "geometry": _sqr(-98.0, 30.0, -97.0, 30.5), "bbox": [-98.0, 30.0, -97.0, 30.5]}]}, fh)
with open(os.path.join(_wmtmp, "fd_watersheds.geojson"), "w", encoding="utf-8") as fh:
    _jwm.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"FDWS_LABEL": "Brazos III", "FD_WS": "BRAZOS_III"}, "geometry": _sqr(-99.0, 29.0, -96.0, 31.0), "bbox": [-99.0, 29.0, -96.0, 31.0]}]}, fh)
with open(os.path.join(_wmtmp, "watermaster.meta.json"), "w", encoding="utf-8") as fh:
    _jwm.dump({"retrieved": "2026-09-16", "features": 1}, fh)
_wm_ov = _wm._ov
_wm._ov = _ft.lru_cache(maxsize=1)(lambda: _OVC(_wmtmp))
check(_wm.area_at(30.25, -97.5) == "Brazos" and _wm.area_at(30.75, -97.5) == "" and _wm.fd_watershed_at(30.75, -97.5) == "Brazos III" and _wm.fd_watershed_at(35.0, -97.5) == ""
      and _wm.area_at(None, 1) is None, "inside is the area's name, outside is empty, no coordinates is None")
_wml1 = _slg.LINES["watermaster"]({"location.lat": 30.25, "location.lon": -97.5, "parcel.county": "McLennan"})
check(_wml1.startswith("surface-water administration: the centroid in McLennan County lies in the Brazos Watermaster area, where TCEQ's watermaster allocates, monitors and enforces diversions under the existing rights; adjudication watershed Brazos III (TCEQ Water Rights Viewer, read 2026-09-16)")
      and "not a right, a permit or water attached to this parcel" in _wml1 and "owner" not in _wml1.lower(), f"inside an area the line names it and what it is not: {_wml1}")
_wml2 = _slg.LINES["watermaster"]({"location.lat": 30.75, "location.lon": -97.5})
check(_wml2.startswith("surface-water administration: the centroid lies in none of TCEQ's four watermaster areas (Rio Grande, South Texas, Concho, Brazos); diversions here are administered through TCEQ's water-rights permitting without a watermaster; adjudication watershed Brazos III")
      and "outside every final-determination watershed" in _slg.LINES["watermaster"]({"location.lat": 35.0, "location.lon": -97.5}) and _slg.LINES["watermaster"]({}) is None,
      f"outside the areas is said as administered without a watermaster: {_wml2}")
_wm._ov = _wm_ov
if os.path.exists(os.path.join(os.path.dirname(BULK), "..", "data", "overlays", "watermaster.geojson")):
    check(_wm.area_at(31.55, -97.15) == "Brazos" and _wm.fd_watershed_at(31.55, -97.15) == "Brazos III" and _wm.area_at(30.27, -97.74) == "" and _wm.fd_watershed_at(30.27, -97.74) == "Lower Colorado",
          "the committed layers put Waco in the Brazos area and Brazos III, and Austin in no area and the Lower Colorado")


# ---------------------------------------------------------------- TCEQ water layers: public water sources, wastewater outfalls, groundwater contamination cases, GAM areas
print("pwssources / outfalls / gwcontam lookups and their lines; the GAM overlay line")
import tempfile as _tfw, json as _jw                                    # noqa: E402
import build_pws_sources as _bps                                        # noqa: E402
import build_outfalls as _bof                                           # noqa: E402
import build_gw_contamination as _bgc                                   # noqa: E402
import pwssources as _pws                                               # noqa: E402
import outfalls as _ofl                                                 # noqa: E402
import gwcontam as _gwc                                                 # noqa: E402
_wr = _bps.normalize_wells([{"attributes": {"OBJECTID": 1, "PWS_ID": "TX1010013", "SYS_NAME": "CITY OF FIXTURE", "AQUIFER": "121EVGL", "WELL_DEPTH": 2025, "DRILL_DATE": 0, "OPSTAT": "A", "ST_WELL_NO": "6512345"}, "geometry": {"x": -95.3698, "y": 29.7660}},
                           {"attributes": {"OBJECTID": 2, "PWS_ID": "TX1010013", "SYS_NAME": "CITY OF FIXTURE", "AQUIFER": "121EVGL", "WELL_DEPTH": 2025, "DRILL_DATE": 0, "OPSTAT": "A", "ST_WELL_NO": "6512345"}, "geometry": {"x": -95.3698, "y": 29.7660}},
                           {"attributes": {"OBJECTID": 3, "PWS_ID": "", "SYS_NAME": "NOBODY"}, "geometry": {"x": -95.0, "y": 29.0}},
                           {"attributes": {"OBJECTID": 4, "PWS_ID": "TX0000001", "SYS_NAME": "OUT OF STATE"}, "geometry": {"x": -80.0, "y": 29.0}}])
check(len(_wr) == 1 and _wr[0]["pws_id"] == "TX1010013" and _wr[0]["depth_ft"] == 2025.0 and _wr[0]["drilled"] == "1970-01-01" and _wr[0]["kind"] == "well",
      f"duplicate points, blank system ids and out-of-state points are dropped; the epoch drill date reads as a date: {_wr}")
_ir = _bps.normalize_intakes([{"attributes": {"PWS_ID": "TX1010013", "SYS_NAME": "CITY OF FIXTURE", "WATERBODY": "LAKE FIXTURE", "OPSTAT": "A"}, "geometry": {"x": -95.5, "y": 29.9}}])
check(_ir == [{"pws_id": "TX1010013", "system": "CITY OF FIXTURE", "kind": "intake", "waterbody": "LAKE FIXTURE", "status": "A", "lat": 29.9, "lon": -95.5}], f"an intake keeps its water body and status: {_ir}")
_wtmp = _tfw.mkdtemp()
with open(os.path.join(_wtmp, "pws_sources.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"retrieved": "2026-09-16"}, "wells": _wr, "intakes": _ir}, fh)
_pws_path = _pws.PATH; _pws.PATH = os.path.join(_wtmp, "pws_sources.json"); _pws.reload()
_ph = _pws.nearby(29.7604, -95.3698)
check(_ph["nearest"]["source"]["pws_id"] == "TX1010013" and 600 < _ph["nearest"]["m"] < 650 and _ph["within_1mi"] == 1 and _ph["systems"] == 1 and _ph["within"] == 1,
      f"the nearest source, its distance and the counts: {_ph}")
_pl = _slg.LINES["pws_sources"]({"location.lat": 29.7604, "location.lon": -95.3698, "parcel.county": "Harris"})
check(_pl.startswith("public water sources: nearest TCEQ-mapped source 623 m of the centroid in Harris County is a well of TX1010013 CITY OF FIXTURE (aquifer 121EVGL, 2,025 ft deep, drilled 1970, status A); 1 source of 1 system within 1 mi; 1 of 1 within 5 mi")
      and "not a yield, not spare capacity" in _pl and "not a statement about water under this parcel" in _pl and "owner" not in _pl.lower(), f"the line names the system's well and says what it is not: {_pl}")
check(_slg.LINES["pws_sources"]({"location.lat": 31.0, "location.lon": -100.0}).startswith("public water sources: no TCEQ-mapped public water system well or intake within 5 mi of the centroid (TCEQ SWAP source layer, read 2026-09-16)")
      and _slg.LINES["pws_sources"]({}) is None and _pws.nearby(None, 1) is None, "none within the radius is said so; no coordinates is no line")
_pws.PATH = _pws_path; _pws.reload()
if os.path.exists(_pws_path):
    check(_pws.meta().get("wells", 0) >= 18000 and (_pws.nearby(29.7604, -95.3698) or {}).get("within_1mi", 0) >= 1, "the committed store carries the mapped sources and finds them in Houston")
_or = _bof.normalize([{"attributes": {"PERMIT_NUM": "10495-090", "OUTFALL": "002", "NPDES_NUM": "TX0021", "PERMITTEE": "CITY OF FIXTURE", "STATUS": "C", "DTYPE": "W", "COUNTY": "HARRIS", "SEGMENT": "1007", "BASIN": "10"}, "geometry": {"x": -95.3698, "y": 29.7660}},
                      {"attributes": {"PERMIT_NUM": "10495-090", "OUTFALL": "002", "PERMITTEE": "CITY OF FIXTURE", "STATUS": "C", "DTYPE": "W", "COUNTY": "HARRIS"}, "geometry": {"x": -95.3698, "y": 29.7660}}])
check(len(_or) == 1 and _or[0]["county"] == "Harris" and _or[0]["permit"] == "10495-090", f"an outfall keeps its permit and county; a duplicate point is one: {_or}")
with open(os.path.join(_wtmp, "outfalls.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"retrieved": "2026-09-16", "dtype_names": {"W": "wastewater"}}, "outfalls": _or}, fh)
_ofl_path = _ofl.PATH; _ofl.PATH = os.path.join(_wtmp, "outfalls.json"); _ofl.reload()
_ol = _slg.LINES["outfalls"]({"location.lat": 29.7604, "location.lon": -95.3698, "parcel.county": "Harris"})
check(_ol.startswith("wastewater outfalls: nearest TCEQ-mapped permitted outfall 623 m of the centroid in Harris County is CITY OF FIXTURE's (permit 10495-090 outfall 002; wastewater; status C; to segment 1007); 1 within 1 mi, 1 under 1 permit within 5 mi")
      and "carries no flow" in _ol and "not a sewer connection" in _ol and "the permit (NPDES" not in _ol, f"the outfall line names the permit and says what the layer lacks; an id the permit store lacks adds nothing: {_ol}")
check(_slg.LINES["outfalls"]({"location.lat": 31.0, "location.lon": -100.0}).startswith("wastewater outfalls: no TCEQ-mapped permitted outfall within 5 mi of the centroid") and _ofl.dtype_name("W") == "wastewater" and _ofl.dtype_name("ZZ") == "discharge type code ZZ" and _ofl.dtype_name("") == "discharge type not coded",
      "none within the radius is said so; an unknown code stays the code")
_ofl.PATH = _ofl_path; _ofl.reload()
_cr = _bgc.normalize([{"attributes": {"AGENCY": "TCEQ", "COUNTY": "HARRIS", "FILE_OR_SITE_NAME": "FIXTURE FACILITY", "FILE_NUMBER": "221", "CONTAMINATION_DESCRIPTION": "VOCS", "DATE_": "06/15/1996", "ENFORCEMENT_STATUS": "3", "ACTIVITY_STATUS": "5", "GEO_ACC_CONF_LVL": "High"}, "geometry": {"x": -95.3698, "y": 29.7660}}], True) + \
      _bgc.normalize([{"attributes": {"AGENCY": "RRC", "COUNTY": "HARRIS", "FILE_NAME": "OLD FIXTURE", "FILE_NUMBER": "9", "CONTAMINANTS": "CRUDE", "YEAR_DELETED": "2019"}, "geometry": {"x": -95.40, "y": 29.7660}}], False)
check(len(_cr) == 2 and _cr[0]["active"] is True and _cr[0]["date"] == "1996-06-15" and _cr[1]["active"] is False and _cr[1]["year_deleted"] == "2019" and "operator" not in _cr[0],
      f"active and inactive cases keep agency, file, description and status, a text date reads as a date, and no operator field is carried: {_cr}")
with open(os.path.join(_wtmp, "gw_contamination.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"retrieved": "2026-09-16", "active_as_of": 2023}, "cases": _cr}, fh)
_gwc_path = _gwc.PATH; _gwc.PATH = os.path.join(_wtmp, "gw_contamination.json"); _gwc.reload()
_gl = _slg.LINES["gw_contamination"]({"location.lat": 29.7604, "location.lon": -95.3698, "parcel.county": "Harris"})
check(_gl.startswith("groundwater contamination: nearest active case 623 m of the centroid in Harris County (TCEQ file 221; FIXTURE FACILITY; VOCS; case dated 1996-06-15") and "1 active and 0 inactive within 1 mi, 1 active and 1 inactive within 2 mi" in _gl
      and "not shown clean" in _gl and "not a measurement under this parcel" in _gl, f"the contamination line names the file and says what a case is not: {_gl}")
_gl2 = _slg.LINES["gw_contamination"]({"location.lat": 29.7604, "location.lon": -95.42})
check(_gl2.startswith("groundwater contamination: no active case within 2 mi of the centroid; nearest inactive case ") and "(RRC file 9, CRUDE)" in _gl2, f"with only an inactive case near, the line says so: {_gl2}")
check(_slg.LINES["gw_contamination"]({"location.lat": 31.0, "location.lon": -100.0}).startswith("groundwater contamination: no active or inactive case within 2 mi of the centroid"), "nothing near is said as nothing near")
_gwc.PATH = _gwc_path; _gwc.reload()
_gm = _slg.LINES["groundwater_model"]({"location.lat": 29.7604, "location.lon": -95.3698})
if os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "overlays", "gam_boundaries.geojson")):
    check(_gm is not None and _gm.startswith("groundwater model: the centroid lies in TWDB's Northern Portion of the Gulf Coast Aquifer System groundwater availability model area") and "nothing parcel-scale is read from it" in _gm,
          f"downtown Houston lies in the northern Gulf Coast model area: {_gm}")
    check(_slg.LINES["groundwater_model"]({"location.lat": 31.9, "location.lon": -102.3}) is not None and _slg.LINES["groundwater_model"]({}) is None, "a point is answered; no coordinates is no line")


# ---------------------------------------------------------------- state water plan cycles: the 2027 workbook roll-up beside the 2022 plan, said as a cycle
print("build_swp_workbook.summarize / waterplan.cycle / the 2027 clause of the water-plan line")
import tempfile as _tfsw, json as _jsw                                  # noqa: E402
import build_swp_workbook as _bsw                                       # noqa: E402
import waterplan as _wpl                                                # noqa: E402
_swdata = {"WUGPopulation&Demand": ([], [{"WUG Split County": "Fixture", "WUG Type": "Municipal", "Projected Population 2030": 100, "Projected Water Demand 2030": 50, "Projected Water Demand 2080": 90},
                                         {"WUG Split County": "Fixture", "WUG Type": "Irrigation", "Projected Water Demand 2030": 200, "Projected Water Demand 2080": 180},
                                         {"WUG Split County": "None", "WUG Type": "Municipal", "Projected Water Demand 2030": 999}]),
           "WUGSurplus&Need": ([], [{"WUG Split County": "Fixture", "Existing WUG Supply Total 2030": 40, "Water Supply Need Only 2030": 10, "Water Supply Need Only 2080": 50, "Water Supply Need (-)/Surplus (+) 2030": -10, "WUG has a water supply need in at least one planning decade?": "Yes"},
                                    {"WUG Split County": "Fixture", "Existing WUG Supply Total 2030": 210, "Water Supply Need Only 2030": 0, "Water Supply Need (-)/Surplus (+) 2030": 10, "WUG has a water supply need in at least one planning decade?": "No"}]),
           "WMSSupply": ([], [{"WUG Split County": "Fixture", "WMS Recommendation Type": "Recommended", "State Water Plan WMS Type": "Municipal conservation", "State Water Plan WMS Name": "Conserve", "WMS Sponsor/Seller Name": "City", "Strategy Supply 2030": 5, "Strategy Supply 2080": 30},
                              {"WUG Split County": "Fixture", "WMS Recommendation Type": "Alternative", "State Water Plan WMS Type": "New major reservoir", "State Water Plan WMS Name": "Big Lake", "WMS Sponsor/Seller Name": "Authority", "Strategy Supply 2030": 0, "Strategy Supply 2080": 500}]),
           "WMSInfrastructureProjects": ([], [{"WMS Project Id": "1", "Project Name": "Pipeline", "List of Project Sponsors": " City,", "Capital Cost": 1000, "Online Decade": 2030, "Project Recommendation Type": "Recommended", "Project Sponsor Region": "K"},
                                              {"WMS Project Id": "2", "Project Name": "Alt Dam", "List of Project Sponsors": "Authority", "Capital Cost": 5000, "Online Decade": 2050, "Project Recommendation Type": "Alternative", "Project Sponsor Region": "K"}]),
           "WMSSupply&ProjectRelationships": ([], [{"WMS Project Id": "1", "WUG Split County": "Fixture"}, {"WMS Project Id": "1", "WUG Split County": "Fixture"}, {"WMS Project Id": "2", "WUG Split County": "Fixture"}, {"WMS Project Id": "1", "WUG Split County": "Other"}]),
           "ExistingSourceTotalAvailability": ([], [{"Source County": "Fixture", "Source Name": "Fixture Aquifer", "Source Type": "Groundwater", "Source Subtype": "Groundwater", "Salinity Type": "Fresh", "Source Total Availability 2030": 300, "Methodology Used to Determine Availability Volumes": "MAG"},
                                                   {"Source County": "Reservoir", "Source Name": "Big Lake", "Source Type": "Surface Water", "Salinity Type": "Fresh", "Source Total Availability 2030": 9000}])}
_sw = _bsw.summarize(_swdata)
check(list(_sw) == ["Fixture"] and _sw["Fixture"]["demand"] == {"2030": 250.0, "2080": 270.0} and _sw["Fixture"]["demand_by_type"]["Irrigation"]["2030"] == 200.0 and _sw["Fixture"]["population"] == {"2030": 100.0}
      and _sw["Fixture"]["existing_supply"] == {"2030": 250.0} and _sw["Fixture"]["need"] == {"2030": 10.0, "2080": 50.0} and _sw["Fixture"]["surplus"] == {"2030": 10.0} and _sw["Fixture"]["wugs"] == 2 and _sw["Fixture"]["wugs_with_need"] == 1,
      f"county rows sum; a None county is skipped; need and surplus are kept apart: {_sw}")
check(_sw["Fixture"]["strategy_supply"] == {"2030": 5.0, "2080": 30.0} and _sw["Fixture"]["strategy_supply_alternative"] == {"2030": 0.0, "2080": 500.0} and _sw["Fixture"]["strategies"][0]["strategy"] == "Conserve",
      f"recommended and alternative strategy supply are kept apart: {_sw['Fixture']['strategy_supply']}")
check(_sw["Fixture"]["projects"]["count"] == 1 and _sw["Fixture"]["projects"]["capital_cost"] == 1000.0 and _sw["Fixture"]["projects"]["alternative_count"] == 1 and _sw["Fixture"]["projects"]["largest"][0]["sponsors"] == "City",
      f"a project serving two of the county's groups is counted once; an alternative project is counted apart: {_sw['Fixture']['projects']}")
check(_sw["Fixture"]["sources"][0]["source"] == "Fixture Aquifer" and "Groundwater · Fresh" in _sw["Fixture"]["source_availability"] and "Reservoir" not in _sw,
      f"a source is filed under the county it is sited in; 'Reservoir' is not a county: {list(_sw)}")
_swtmp = _tfsw.mkdtemp()
_swroot = _wpl.ROOT; _wpl.ROOT = _swtmp; _wpl.reload()
os.makedirs(os.path.join(_swtmp, "data", "water"), exist_ok=True)
with open(os.path.join(_swtmp, "data", "water", "swp_2027.json"), "w", encoding="utf-8") as fh:
    _jsw.dump({"meta": {"cycle": "2027", "workbook_version": 1, "workbook_version_statement": "First version; based on the 2026 Board-adopted Regional Water Plans."}, "counties": _sw}, fh)
_wc = _wpl.cycle("Fixture County", "2027")
check(_wc and _wc["demand"]["2080"] == 270.0 and _wpl.cycle("Nowhere", "2027") is None and _wpl.leading_strategy_types(_wc, 2080) == [("Municipal conservation", 30.0)],
      f"the cycle store answers by county name and ranks the strategy types: {_wpl.leading_strategy_types(_wc, 2080)}")
_wcl = _slg._plan_cycle_clause("Fixture", "2027")
check(_wcl.startswith("; 2027 cycle (workbook v1, First version; based on the 2026 Board-adopted Regional Water Plans.): demand 250 acre-ft/yr in 2030 and 270 in 2080, identified need 10 and 50; recommended strategies would supply 5 in 2030 and 30 in 2080, led by Municipal conservation (30 in 2080); 1 recommended project serve groups in the county, capital cost $1,000, largest Pipeline ($1,000, online 2030)")
      and _wcl.endswith("without splitting its cost — the plan's estimates, not commitments") and _slg._plan_cycle_clause("Nowhere", "2027") is None,
      f"the cycle clause names the workbook version and says what the figures are: {_wcl}")
_wpl.ROOT = _swroot; _wpl.reload()
if os.path.exists(os.path.join(_swroot, "data", "water", "swp_2027.json")):
    _wt = _wpl.cycle("Travis", "2027")
    check(_wt and _wt["demand"]["2030"] > 300000 and _wt["projects"]["count"] > 50 and _wpl.cycle_meta("2027").get("workbook_version") == 1
          and "2026 Board-adopted Regional Water Plans" in _wpl.cycle_meta("2027").get("workbook_version_statement", ""),
          "the committed 2027 store carries Travis County's roll-up and the workbook's own version statement")

# ---------------------------------------------------------------- desired future conditions: TWDB's per-GMA summaries read by their gutters, kept verbatim, parsed only where plain
print("build_dfc / dfc: adopted desired future conditions per GMA, county, district and aquifer")
import build_dfc as _bdf                                                # noqa: E402
import dfc as _dfc                                                      # noqa: E402
_tbl = ["          County                       Aquifer                                Desired Future Condition (DFC)                       Date DFC Adopted",
        "",
        "Pecos                        Capitan Reef Complex          Total net drawdown not to exceed 4 feet in Pecos County (Middle Pecos   2/17/2021",
        "                                                           GCD) in 2070 as compared with aquifer levels in 2006",
        "",
        "Ward & Winkler               Capitan Reef Complex          Total net drawdowns in Ward and Winkler Counties not to exceed 2 feet   2/17/2021",
        "                                                           in 2070 as compared with 2006 aquifer levels",
        ""]
_dr, _dfoot, _dprob = _bdf.read_table(3, "Adopted Desired Future Conditions for Relevant Aquifers", _tbl, 1, "GMA3_DFC_2021.pdf")
check(len(_dr) == 2 and not _dprob and _dr[0]["counties"] == ["Pecos"] and _dr[0]["aquifer"] == "Capitan Reef Complex" and _dr[0]["adopted"] == "2021-02-17"
      and _dr[0]["statement"] == "Total net drawdown not to exceed 4 feet in Pecos County (Middle Pecos GCD) in 2070 as compared with aquifer levels in 2006"
      and _dr[0]["parsed"] == {"feet": 4.0, "feet_kind": "drawdown", "qualifier": "not to exceed", "target_year": 2070, "baseline_year": 2006}
      and _dr[1]["counties"] == ["Ward", "Winkler"] and _dr[1]["county_keys"] == ["ward", "winkler"] and _dr[1]["parsed"]["feet"] == 2.0,
      f"columns are cut at the blank runs between cells, not at the centred header labels; a two-line statement is joined; counties split: {_dr}")
_mtx = ["                               Desired Future Condition (DFC)",
        "        County      2013 to 2080 Average Drawdown (ft) by Aquifer        Date DFC Adopted",
        "                       Sparta            Queen City     Carrizo-Wilcox",
        "Anderson                 30                  44                 155      8/11/2021",
        "Bowie                    --                 --                 12       8/11/2021",
        "", "“--\" indicates an aquifer is not present or was declared non-relevant for the purposes of joint planning"]
_mr, _mfoot, _mprob = _bdf.read_table(11, "Adopted Desired Future Conditions for Relevant Aquifers", _mtx, 1, "GMA11_DFC_2021.pdf")
check(len(_mr) == 4 and not _mprob and [(r["aquifer"], r["counties"], r["parsed"]["feet"]) for r in _mr] == [("Sparta", ["Anderson"], 30.0), ("Queen City", ["Anderson"], 44.0), ("Carrizo-Wilcox", ["Anderson"], 155.0), ("Carrizo-Wilcox", ["Bowie"], 12.0)]
      and _mr[0]["statement"] == "30 feet of average drawdown from 2013 through 2080, Sparta, Anderson County" and _mr[0]["derived_from"].startswith("Desired Future Condition (DFC) 2013 to 2080 Average Drawdown")
      and _mr[0]["parsed"]["baseline_year"] == 2013 and _mr[0]["parsed"]["target_year"] == 2080 and _mr[0]["adopted"] == "2021-08-11" and _mfoot[0].startswith("“--"),
      f"a county-by-aquifer matrix yields one derived record per figure, '--' cells none, the period from the heading: {_mr}")
_pn = _bdf.parse_numbers
check(_pn("3-ft drawdown for the period from 2010-2060") == {"feet": 3.0, "feet_kind": "drawdown", "target_year": 2060, "baseline_year": 2010}
      and _pn("4 feet of recovery of the Chicot Aquifer")["feet_kind"] == "recovery" and _pn("At least 40 percent of volume in storage remaining for each 50-year period between 2018 and 2080 in Dallam County") == {"percent_remaining": 40.0, "percent_of": "volume in storage", "target_year": 2080, "baseline_year": 2018}
      and _pn("No net increase in average drawdown in Kendall and Bandera counties through 2080 [no average water level decline in 2080, as compared to 1997 water levels]") == {"feet": 0.0, "feet_kind": "drawdown", "qualifier": "no drawdown", "target_year": 2080, "baseline_year": 1997}
      and _pn("Average drawdown of 49 feet (+/- 5 feet) for all of GMA 13 calculated from the end of 2012 conditions through the year 2080")["tolerance_feet"] == 5.0
      and "feet" not in _pn("For Gonzales County, the average drawdown from the end of 2010 through 2080 is 3 feet (+/- 1 foot). For Karnes County, the average drawdown from the end of 2010 through 2080 is 1 foot (+/- 1 foot).")
      and "feet" not in _pn("Maintain at least 100 acre-feet per month of stream/spring flow in Salado Creek during a repeat of the drought of record", (2010, 2080)) and _pn("Maintain at least 100 acre-feet per month", (2010, 2080))["period_source"] == "table header"
      and "feet" not in _pn("The water level in well 70-38-902 shall not fall below 1,184 ft mean sea level") and "feet" not in _pn("Springflow at Barton Springs shall be no less than 49.7 cubic feet per second (cfs)")
      and _pn("In each county in GMA 14, no less than 70 percent median available drawdown remaining in 2080 or no more than an average of 1.0 additional foot of subsidence between 2009 and 2080.")["percent_remaining"] == 70.0,
      "numbers are parsed only where the wording states one figure: hyphenated feet, recovery, a share remaining, no-net-increase as zero, a tolerance; two figures, acre-feet, cubic feet, an elevation and subsidence stay in words")
check(_bdf.who("Falls County (no district)") == {"counties": ["Falls"], "gcd": None, "marker": None} and _bdf.who("Pecos (Middle Pecos GCD)") == {"counties": ["Pecos"], "gcd": "Middle Pecos GCD", "marker": None}
      and _bdf.who("Brazos Valley GCD *") == {"counties": [], "gcd": "Brazos Valley GCD", "marker": "*"} and _bdf.who("Hudspeth County UWCD No. 1")["gcd"] == "Hudspeth County UWCD No. 1"
      and _bdf.who("Brazos Valley GCD (Brazos and Robertson counties)") == {"counties": ["Brazos", "Robertson"], "gcd": "Brazos Valley GCD", "marker": None} and _bdf.who(["Childress, Foard,", "Hardeman"])["counties"] == ["Childress", "Foard", "Hardeman"]
      and _bdf.county_keys(["Armstrong (partial)", "Childress - N of Red River"]) == ["armstrong", "childress"] and _bdf.statement_counties("In Uvalde County: No (zero) regional well drawdown") == ["Uvalde"]
      and _bdf.statement_counties("No net increase in average drawdown in Kendall and Bandera counties through 2080") == ["Kendall", "Bandera"] and _bdf.statement_counties("In each county in Groundwater Management Area 14, no less than 70 percent") == []
      and _bdf.title_aquifer("Adopted Desired Future Conditions (DFCs) for the Gulf Coast Aquifer System") == "Gulf Coast Aquifer System" and _bdf.title_aquifer("Adopted Desired Future Conditions for Relevant Aquifers (Yegua-Jackson Aquifer)") == "Yegua-Jackson Aquifer"
      and _bdf.statement_aquifer("0 feet of drawdown of the Gulf Coast Aquifer System") == "Gulf Coast Aquifer System" and _bdf.statement_aquifer("shall not exceed an average drawdown of 13 feet for the Gulf Coast Aquifer System at December 2080") == "Gulf Coast Aquifer System",
      "who a row names — county, district, both, a footnote marker — and which counties a statement names in its own words are read as printed")
check(_dfc.aquifer_key("Antlers") == {"antlers", "trinity"} and _dfc.aquifer_key("Simsboro") == {"simsboro", "carrizo_wilcox"} and _dfc.aquifer_key("Chicot and Evangeline Aquifers") == {"chicot", "evangeline", "gulf_coast"}
      and _dfc.aquifer_key("Edwards Group of the Edwards-Trinity (Plateau)") == {"edwards_trinity"} and _dfc.aquifer_key("Freshwater Edwards, Northern Subdivision") == {"freshwater_edwards", "edwards_bfz"}
      and _dfc.aquifer_key("Ellenburger-San Saba Aquifer") == {"ellenburger_san_saba"} and _dfc.norm_county("Kleburg") == "kleberg" and _dfc.norm_county("De Witt County") == "dewitt" and _dfc.norm_gcd("LOST PINES GROUNDWATER CONSERVATION DISTRICT") == _dfc.norm_gcd("Lost Pines GCD")
      and _dfc.gmas_of("8 / 10") == ["8", "10"] and _dfc.gmas_of("NONE") == [] and _dfc.gmas_of(12) == ["12"],
      "a formation carries its aquifer's key; the summaries' county and district spellings meet the parcel's")
_dfc_path = _dfc.PATH
_dfx = {"meta": {"version": "test", "gmas": {"12": {"status": "read", "adopted_dates": ["2021-11-30"]}, "5": {"status": "not applicable", "why": "no groundwater conservation district lies in GMA 5 (El Paso and Hudspeth counties; Hueco–Mesilla Bolson), so there is no joint planning. More."}}},
        "records": [{"gma": 12, "table": "matrix", "title": "t", "aquifer": "Simsboro", "counties": [], "county_keys": [], "gcd": "Lost Pines GCD", "statement": "240 feet of average drawdown from 2011 through 2070, Simsboro, Lost Pines GCD", "derived_from": "d", "adopted": "2021-11-30", "page": 1, "file": "f", "parsed": {"feet": 240.0, "feet_kind": "drawdown", "baseline_year": 2011, "target_year": 2070, "period_source": "table header"}},
                    {"gma": 12, "table": "matrix", "title": "t", "aquifer": "Sparta", "counties": [], "county_keys": [], "gcd": "Lost Pines GCD", "statement": "22 feet of average drawdown from 2011 through 2070, Sparta, Lost Pines GCD", "derived_from": "d", "adopted": "2021-11-30", "page": 1, "file": "f", "parsed": {"feet": 22.0, "feet_kind": "drawdown", "baseline_year": 2011, "target_year": 2070}},
                    {"gma": 12, "table": "matrix", "title": "t", "aquifer": "Carrizo", "counties": [], "county_keys": [], "gcd": "Brazos Valley GCD", "statement": "84 feet …", "derived_from": "d", "adopted": "2021-11-30", "page": 1, "file": "f", "parsed": {"feet": 84.0, "feet_kind": "drawdown"}, "note": "DFCs are average drawdown from 2000 through 2070 for Brazos Valley GCD"},
                    {"gma": 12, "table": "relevant", "title": "t", "aquifer": "Brazos River Alluvium Aquifer", "counties": ["Burleson"], "county_keys": ["burleson"], "gcd": "Post Oak Savannah GCD", "statement": "A decrease of 6 feet in the average saturated thickness from 2010 to 2069", "adopted": "2021-11-30", "page": 2, "file": "f", "parsed": {"feet": 6.0, "feet_kind": "saturated thickness decrease", "target_year": 2069, "baseline_year": 2010}},
                    {"gma": 12, "table": "relevant", "title": "t", "aquifer": "Trinity", "counties": [], "county_keys": ["williamson"], "gcd": None, "statement": "In Williamson County: no drawdown", "statement_counties": ["Williamson"], "adopted": "2021-11-30", "page": 2, "file": "f", "parsed": {"feet": 0.0, "feet_kind": "drawdown", "qualifier": "no drawdown"}},
                    {"gma": 12, "table": "non_relevant", "title": "Non-Relevant Aquifers *", "aquifer": "Yegua-Jackson", "location": "Bastrop and Lee counties (Lost Pines GCD)", "justification": "Very low use", "page": 3, "file": "f"}]}
with open(os.path.join(_wtmp, "dfc_2021.json"), "w", encoding="utf-8") as fh:
    _jw.dump(_dfx, fh, ensure_ascii=False)
_dfc.PATH = os.path.join(_wtmp, "dfc_2021.json"); _dfc.reload()
import dfcreports as _dr0                                            # noqa: E402
_dr0_path = _dr0.PATH; _dr0.PATH = os.path.join(os.path.dirname(_dr0_path), "no-such-reports.json"); _dr0.reload()   # the fixture's GMA has real reports in the committed store
_dl = _slg.LINES["desired_future_conditions"]({"parcel.county": "Bastrop", "parcel.gma": "12", "parcel.gcd": "Lost Pines GCD", "parcel.major_aquifer": "Carrizo / Trinity"})
check(_dl.startswith("desired future conditions, GMA 12 (TWDB 2021 joint planning, adopted 2021-11-30): for the aquifer mapped here — Simsboro: 240 ft of average drawdown from 2011 through 2070 (a figure from the summary's table) · other conditions naming Bastrop County or its district: Sparta (22 ft drawdown by 2070) · declared non-relevant for planning here: Yegua-Jackson — the districts' planning target")
      and "not a measurement at any well, not a permit and not a limit on this parcel's pumping" in _dl and "owner" not in _dl.lower() and "Williamson" not in _dl and "Brazos Valley" not in _dl,
      f"the district's rows for the mapped aquifer lead, the county's others follow, another district's and another county's statements stay out: {_dl}")
_dl2 = _slg.LINES["desired_future_conditions"]({"parcel.county": "Burleson", "parcel.gcd": "Post Oak Savannah GCD", "parcel.major_aquifer": "NONE", "parcel.minor_aquifer": "Brazos River Alluvium"})
check(_dl2.startswith("desired future conditions, GMA 12 (TWDB 2021 joint planning, adopted 2021-11-30 — GMA read from the summaries' rows naming the county, not yet stamped on the parcel): for the aquifer mapped here — Brazos River Alluvium Aquifer: “A decrease of 6 feet in the average saturated thickness from 2010 to 2069”"),
      f"without parcel.gma the GMA comes from the rows naming the county and the line says so; a statement is quoted as printed: {_dl2}")
_dl3 = _slg.LINES["desired_future_conditions"]({"parcel.county": "Williamson", "parcel.gma": "12", "parcel.gcd": "NONE", "parcel.major_aquifer": "Trinity"})
check("for the aquifer mapped here — Trinity: “In Williamson County: no drawdown”" in _dl3 and "Simsboro" not in _dl3, f"a GMA-wide table's statement that names the county in its words reaches that county only: {_dl3}")
_dl4 = _slg.LINES["desired_future_conditions"]({"parcel.county": "Brazos", "parcel.gma": "12", "parcel.gcd": "Brazos Valley GCD", "parcel.major_aquifer": "Carrizo"})
check("Carrizo: 84 ft of average drawdown (a figure from the summary's table) — TWDB's footnote: DFCs are average drawdown from 2000 through 2070 for Brazos Valley GCD" in _dl4, f"a footnote the row points to travels with it: {_dl4}")
check(_slg.LINES["desired_future_conditions"]({"parcel.county": "El Paso", "parcel.gma": "5"}).startswith("desired future conditions: none adopted for GMA 5 — no groundwater conservation district lies in GMA 5 (El Paso and Hudspeth counties; Hueco–Mesilla Bolson), so there is no joint planning — a fact about the planning process for El Paso County, not a statement about water under this parcel")
      and _slg.LINES["desired_future_conditions"]({"parcel.county": "Nowhere", "parcel.gma": "NONE"}) is None and _slg.LINES["desired_future_conditions"]({"parcel.county": "Nowhere"}) is None and _slg.LINES["desired_future_conditions"]({}) is None,
      "GMA 5's absence is said as not applicable; no GMA and no row is no line")
_dfc.PATH = _dfc_path; _dfc.reload()
_dr0.PATH = _dr0_path; _dr0.reload()
if os.path.exists(_dfc_path):
    _dm = _dfc.meta()
    check(_dm.get("records", 0) >= 340 and _dm["gmas"]["5"]["status"] == "not applicable" and _dm["gmas"]["8"]["revised"] == "2022-07-26" and _dm["gmas"]["16"]["revised"] == "2022-06-28" and _dm["gmas"]["11"]["matrix"] == 64
          and _dm["gmas"]["15"]["gma_wide"] == 1 and _dm["gmas"]["10"]["adopted_dates"] == ["2022-10-26"] and not _dm.get("problems"),
          f"the committed store holds every GMA's tables with the counts the PDFs print: {{g: (v.get('records'), v.get('status')) for g, v in _dm['gmas'].items()}}")
    _dlr = _slg.LINES["desired_future_conditions"]({"parcel.county": "Dallas", "parcel.gma": "8", "parcel.gcd": "NONE", "parcel.major_aquifer": "Trinity", "parcel.minor_aquifer": "Woodbine"})
    check("GMA-wide for the aquifer mapped here — Antlers: “Total average drawdown of 193 feet” (2010 through 2080 per the table heading)" in _dlr and "revised 2022-07-26" in _dlr, f"Dallas reads GMA 8's Trinity formations: {_dlr}")


# ---------------------------------------------------------------- source-water capture zones: a delineation around a public supply well, never a restriction
print("build_capture_zones / capturezones: whose well's 2-year, 5-year or half-mile zone holds the centroid")
import build_capture_zones as _bcz                                      # noqa: E402
import capturezones as _czn                                             # noqa: E402
_czf = _bcz.normalize([{"attributes": {"PWS_ID": "1010013", "SOURCE_ID": "G1010013A"}, "geometry": {"rings": [[[-95.372, 29.758], [-95.372, 29.763], [-95.367, 29.763], [-95.367, 29.758], [-95.372, 29.758]]]}},
                       {"attributes": {"PWS_ID": "1010013", "SOURCE_ID": ""}, "geometry": {"rings": []}}], "2-year time of travel")
check(len(_czf) == 1 and _czf[0]["properties"] == {"ZONE": "2-year time of travel", "PWS_ID": "1010013", "SOURCE_ID": "G1010013A"} and _czf[0]["bbox"] == [-95.372, 29.758, -95.367, 29.763]
      and _czf[0]["geometry"]["type"] == "Polygon" and all(len(str(c).split(".")[-1]) <= 4 for ring in _czf[0]["geometry"]["coordinates"] for pt in ring for c in pt),
      f"a zone keeps its system and source ids, a bbox and 4-decimal coordinates; a ringless feature is dropped: {_czf}")
import functools as _fct                                                # noqa: E402
_czdir = _tfw.mkdtemp()
with open(os.path.join(_czdir, "capture_zones.geojson"), "w", encoding="utf-8") as fh:
    _jw.dump({"type": "FeatureCollection", "features": _czf + _bcz.normalize([{"attributes": {"PWS_ID": "1010013", "SOURCE_ID": "G1010013A"}, "geometry": {"rings": [[[-95.38, 29.75], [-95.38, 29.77], [-95.36, 29.77], [-95.36, 29.75], [-95.38, 29.75]]]}}], "5-year time of travel")}, fh)
with open(os.path.join(_czdir, "capture_zones.meta.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"retrieved": "2026-09-16", "simplify_tolerance_m": 50}, fh)
import landoverlay as _lov                                              # noqa: E402
_czn._ov.cache_clear(); _czn._ov = _fct.lru_cache(maxsize=1)(lambda: _lov.Overlays(_czdir))
_z = _czn.zones_at(29.7604, -95.3698)
check([x["zone"] for x in _z] == ["2-year time of travel", "5-year time of travel"] and _z[0]["sdwis_id"] == "TX1010013" and _z[0]["source_id"] == "G1010013A" and _czn.zones_at(29.7604, -95.35) == [] and _czn.zones_at(None, 1) is None,
      f"zones come innermost first with the SDWIS id; outside is an empty list; no coordinates is None: {_z}")
_cl = _slg.LINES["source_water_protection"]({"location.lat": 29.7604, "location.lon": -95.3698, "parcel.county": "Harris"})
check(_cl.startswith("source-water protection: the centroid in Harris County lies in the 2-year time of travel and 5-year time of travel zones of well G1010013A of TX1010013")
      and "(TCEQ Source Water Assessment capture zones, read 2026-09-16; boundaries simplified to about 50 m)" in _cl and "not a restriction on this parcel, not a finding about water under it, not service, and nothing about a private well" in _cl and "owner" not in _cl.lower(),
      f"the line names the well and system and says what a zone is not: {_cl}")
check(_slg.LINES["source_water_protection"]({"location.lat": 29.7604, "location.lon": -95.35}).startswith("source-water protection: no TCEQ-delineated capture zone (2-year or 5-year time of travel to a public supply well, or a half-mile fixed radius) contains the centroid")
      and _slg.LINES["source_water_protection"]({}) is None, "outside every zone is said so, with what the layer maps; no coordinates is no line")
_czn._ov = _fct.lru_cache(maxsize=1)(lambda: _lov.Overlays()); _czn.reload()
if _czn.available():
    _czm = _czn.meta()
    check(_czm.get("features", 0) >= 23000 and _czm["by_zone"]["2-year time of travel"] >= 10900 and _czm["by_zone"]["half-mile fixed radius"] >= 1600 and _czm["simplify_tolerance_m"] == 50,
          f"the committed overlay holds every zone with its counts: {_czm.get('by_zone')}")


# ---------------------------------------------------------------- recoverable storage: TWDB's TERS tables read across their layouts, a volume said as a volume
print("build_ters / ters: total estimated recoverable storage by county and district per aquifer")
import build_ters as _bts                                               # noqa: E402
import ters as _ters                                                    # noqa: E402
_tt = ["TABLE 2. TOTAL ESTIMATED RECOVERABLE STORAGE BY GROUNDWATER CONSERVATION DISTRICT3",
       "          FOR THE HICKORY AQUIFER WITHIN GROUNDWATER MANAGEMENT AREA 9. GROUNDWATER",
       "          CONSERVATION DISTRICT TOTAL ESTIMATES ARE ROUNDED TO TWO SIGNIFICANT FIGURES.",
       "",
       "Groundwater                                     25 percent of         75 percent of Total",
       "Conservation             Total Storage",
       "                                                Total Storage               Storage",
       "District (GCD)            (acre-feet)",
       "                                                 (acre-feet)              (acre-feet)",
       "",
       "    No District                      24,000                  6,000                    18,000",
       "    Blanco-Pedernales             4,700,000              1,175,000                 3,525,000",
       "    GCD",
       "                                  2,100,000                525,000                 1,575,000",
       "    Cow Creek GCD",
       "                                     58,000                 14,500                    43,500",
       "    Hays Trinity GCD",
       "    Headwaters GCD                4,700,000              1,175,000                 3,525,000",
       "                                 11,582,000              2,895,500                 8,686,500",
       "Total", "", "", "3", "  The total estimated recoverable storage values by groundwater conservation district and county for an"]
_ttl, _tj = _bts._title(_tt, 0)
check(_bts.kind_of(_ttl) == "district" and _bts.aquifer_of(_ttl) == "Hickory" and _bts.gma_of(_ttl) == 9 and _bts.rounding_of(_ttl) == "two significant figures", f"the title carries kind, aquifer, GMA and rounding: {_ttl}")
_trows, _ = _bts.read_rows(_tt, _tj)
check([(r["name"], r["total_af"]) for r in _trows] == [("No District", 24000), ("Blanco-Pedernales GCD", 4700000), ("Cow Creek GCD", 2100000), ("Hays Trinity GCD", 58000), ("Headwaters GCD", 4700000), ("Total", 11582000)]
      and _trows[1]["p25_af"] == 1175000 and _trows[1]["p75_af"] == 3525000 and sum(r["total_af"] for r in _trows[:-1]) == _trows[-1]["total_af"],
      f"figures printed above their label meet it, a wrapped 'GCD' rejoins its district, and the rows sum to the Total: {_trows}")
_tc = ["TABLE 1. TOTAL ESTIMATED RECOVERABLE STORAGE BY COUNTY FOR THE NAVASOTA RIVER", "          ALLUVIUM DETERMINED AS RELEVANT WITHIN GROUNDWATER MANAGEMENT AREA 14.", "",
       "                                              25 percent of        75 percent of Total", "County                  Total Storage", "                                              Total Storage              Storage",
       "                         (acre-feet)", "                                               (acre-feet)             (acre-feet)", "   Grimes                            14,500,000                 3,625,000                 10,875,000", "",
       "   Kinney20                        4,400,000                1,100,000                 3,300,000", "20", "  Total storage values for Kinney County are based on the alternative model by Hutchison and others (2011), the",
       "GAM Task 13-030: Total Estimated Recoverable Storage for Aquifers in Groundwater Management Area 7", "October 2, 2013", "Page 36 of 53",
       "County                   Total Storage", "                          (acre-feet)", "   Walker                             5,040,000                 1,260,000                   3,780,000",
       "   Total                             23,940,000                 5,985,000                 17,955,000"]
_ttl2, _tj2 = _bts._title(_tc, 0)
_trows2, _ = _bts.read_rows(_tc, _tj2)
check(_bts.aquifer_of(_ttl2) == "Navasota River Alluvium" and [(r["name"], r["total_af"]) for r in _trows2] == [("Grimes", 14500000), ("Kinney", 4400000), ("Walker", 5040000), ("Total", 23940000)],
      f"a footnote marker, its prose, the page footer and a repeated header inside a table are stepped over; a glued footnote digit leaves the county name: {_trows2}")
check(_bts._clean_name("Jeff Davis Co. UWCD 7") == "Jeff Davis Co. UWCD" and _bts._clean_name("Deep East Texas GCD10") == "Deep East Texas GCD" and _bts._clean_name("High Plains UWCD No.1") == "High Plains UWCD No.1",
      "a footnote digit set off from or glued to a district name goes; a numbered district keeps its number")
check(_ters.aquifer_keys("Capitan") == {"capitan", "capitan_reef_complex"} and _ters.aquifer_keys("Trinty River Alluvium") == {"trinty_river_alluvium", "trinity_river_alluvium"} and _ters.aquifer_keys("Simsboro") == {"simsboro", "carrizo_wilcox"}
      and _ters.fmt_af(1175000) == "1.2 million" and _ters.fmt_af(58000) == "58,000" and _ters.fmt_af(380000000) == "380 million" and _ters.norm_gcd("Barton Springs/Edwards Aquifer Conservation District") == _ters.norm_gcd("Barton Springs/Edwards Aquifer CD"),
      "the reports' aquifer spellings meet the parcel's; figures read in the report's rounding; district spellings meet the overlay's")
_ters_path = _ters.PATH
_tfx = {"meta": {"version": "test", "reports": []}, "records": [
    {"gma": 8, "aquifer": "Trinity", "kind": "county", "name": "Dallas", "county_key": "dallas", "total_af": 77000000, "p25_af": 19250000, "p75_af": 57750000, "rounding": "two significant figures", "report": "GMA08_TERS", "report_date": "2014-01-15", "file": "f", "table": 7, "page": 19},
    {"gma": 8, "aquifer": "Woodbine", "kind": "county", "name": "Dallas", "county_key": "dallas", "total_af": 30000000, "p25_af": 7500000, "p75_af": 22500000, "rounding": None, "report": "GMA08_TERS", "report_date": "2014-01-15", "file": "f", "table": 11, "page": 25},
    {"gma": 8, "aquifer": "Nacatoch", "kind": "county", "name": "Dallas", "county_key": "dallas", "total_af": 12000, "p25_af": 3000, "p75_af": 9000, "rounding": None, "report": "GMA08_TERS", "report_date": "2014-01-15", "file": "f", "table": 13, "page": 27},
    {"gma": 8, "aquifer": "Trinity", "kind": "district", "name": "Northern Trinity GCD", "total_af": 220000000, "p25_af": 55000000, "p75_af": 165000000, "rounding": None, "report": "GMA08_TERS", "report_date": "2014-01-15", "file": "f", "table": 8, "page": 21}]}
with open(os.path.join(_wtmp, "ters.json"), "w", encoding="utf-8") as fh:
    _jw.dump(_tfx, fh)
_ters.PATH = os.path.join(_wtmp, "ters.json"); _ters.reload()
_tl = _slg.LINES["recoverable_storage"]({"parcel.county": "Dallas", "parcel.gma": "8", "parcel.gcd": "NONE", "parcel.major_aquifer": "Trinity", "parcel.minor_aquifer": "NONE"})
check(_tl.startswith("recoverable storage, Dallas County (TWDB total estimated recoverable storage, reports dated 2014-01-15; acre-feet as the tables round them): for the aquifer mapped here — Trinity 77 million acre-ft in the county's part, recoverable range 19.2 million–57.8 million (GMA 8) · other tabled aquifers: Woodbine 30 million acre-ft in the county's part (GMA 8); Nacatoch 12,000 acre-ft in the county's part (GMA 8) — a volume in storage at a point in time")
      and "not an annual supply, not a well yield, not water available to this parcel" in _tl and "owner" not in _tl.lower(), f"the county's aquifers lead with the mapped one, said as a volume in storage: {_tl}")
_tl2 = _slg.LINES["recoverable_storage"]({"parcel.county": "Tarrant", "parcel.gma": "8", "parcel.gcd": "Northern Trinity GCD", "parcel.major_aquifer": "Trinity"})
check(_tl2.startswith("recoverable storage: TWDB's total-estimated-recoverable-storage reports table no row for Tarrant County — a fact about the reports, not about water under this parcel"),
      f"a county without a row is said as the reports' gap: {_tl2}")
_tl3 = _slg.LINES["recoverable_storage"]({"parcel.county": "Dallas", "parcel.gma": "8", "parcel.gcd": "Northern Trinity GCD", "parcel.major_aquifer": "Trinity"})
check("Northern Trinity GCD's part of the Trinity: 220 million acre-ft, recoverable range 55 million–165 million" in _tl3 and _slg.LINES["recoverable_storage"]({}) is None, f"the district's row for the mapped aquifer joins: {_tl3}")
_ters.PATH = _ters_path; _ters.reload()
if os.path.exists(_ters_path):
    _tm = _ters.meta()
    check(_tm.get("county_rows", 0) >= 700 and _tm.get("counties", 0) >= 245 and len(_tm.get("reports", [])) == 17 and all(r["status"] == "read" for r in _tm["reports"])
          and sum(1 for p in _tm.get("problems", []) if "rows sum" in p) <= 1,
          f"the committed store reads every report with county rows for most counties and at most TWDB's own one inconsistent Total: {_tm.get('county_rows')} rows, {_tm.get('counties')} counties")
    check("El Paso" in _slg.LINES["recoverable_storage"]({"parcel.county": "El Paso", "parcel.gma": "5"}) and "GMA 5 has no districts and no report" in _slg.LINES["recoverable_storage"]({"parcel.county": "El Paso", "parcel.gma": "5"}), "GMA 5's absence is said as not applicable")

# ---------------------------------------------------------------- SWQM stations: a place TCEQ samples, never a quality finding
print("build_swqm_stations / swqm: nearest TCEQ monitoring station, said as a sampling place")
import build_swqm_stations as _bsq                                      # noqa: E402
import swqm as _swq                                                     # noqa: E402
_sq = _bsq.normalize([{"attributes": {"STATION_ID": 11348.0, "SHORT_DESC": "BUFFALO BAYOU AT IH 35 ", "EPA_TYPE1": "TDLSTR", "EPA_TYPE2": "AMBNT", "USGS_GAUGE": None, "SEG_ID": "1013", "ON_SEG_FLG": "Y", "BASIN_ID": "10", "CNTY_NME": "Harris", "ACTIVE_IND": "N"}, "geometry": {"x": -95.37223, "y": 29.76112}},
                     {"attributes": {"STATION_ID": 11348.0, "SHORT_DESC": "DUPLICATE"}, "geometry": {"x": -95.37223, "y": 29.76112}},
                     {"attributes": {"STATION_ID": 99, "SHORT_DESC": "NO GEOMETRY"}},
                     {"attributes": {"STATION_ID": 12461, "SHORT_DESC": "COLORADO RI NEAR WATER RD", "EPA_TYPE1": "STREAM", "EPA_TYPE2": "AMBNT", "USGS_GAUGE": "8159200", "SEG_ID": "1434", "ON_SEG_FLG": "Y", "BASIN_ID": "14", "CNTY_NME": "Bastrop", "ACTIVE_IND": "Y"}, "geometry": {"x": -97.31, "y": 30.11}}])
check([e["station"] for e in _sq] == ["11348", "12461"] and _sq[0]["kind_name"] == "tidal stream" and _sq[0]["active"] is False and _sq[0]["desc"] == "Buffalo Bayou At Ih 35" and _sq[1]["usgs_gauge"] == "8159200",
      f"a station keeps its id, words, type and status; a duplicate id and a point without geometry are dropped: {_sq}")
with open(os.path.join(_wtmp, "swqm_stations.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"retrieved": "2026-09-16"}, "stations": _sq}, fh)
_swq_path = _swq.PATH; _swq.PATH = os.path.join(_wtmp, "swqm_stations.json"); _swq.reload()
_ql = _slg.LINES["water_quality_monitoring"]({"location.lat": 29.7604, "location.lon": -95.3698, "parcel.county": "Harris"})
check(_ql.startswith("water quality monitoring: nearest TCEQ SWQM station 248 m from the centroid in Harris County is 11348 Buffalo Bayou At Ih 35 (tidal stream; ambient monitoring; not active; on segment 1013); 1 station within 5 mi, 0 active")
      and "no result is carried here, so this says nothing about the water's quality" in _ql and "nothing about water under this parcel" in _ql, f"the line names the station and says what it is not: {_ql}")
check(_slg.LINES["water_quality_monitoring"]({"location.lat": 31.0, "location.lon": -100.0}).startswith("water quality monitoring: no TCEQ SWQM station within 5 mi of the centroid") and _slg.LINES["water_quality_monitoring"]({}) is None,
      "none within the radius is said so; no coordinates is no line")
_swq.PATH = _swq_path; _swq.reload()
if os.path.exists(_swq_path):
    check(_swq.meta().get("stations", 0) >= 10000 and (_swq.nearby(29.7604, -95.3698) or {}).get("within", 0) >= 50, "the committed store holds the stations and finds them in Houston")


# ---------------------------------------------------------------- restrictions and permitted flows: a system's own report; a permit's design flow, never spare capacity
print("build_pws_restrictions / pwsrestrict · build_npdes_permits / npdes: joins by SDWIS id and NPDES id")
import build_pws_restrictions as _bpr                                    # noqa: E402
import pwsrestrict as _pwr                                               # noqa: E402
import build_npdes_permits as _bnp                                       # noqa: E402
import npdes as _npd                                                     # noqa: E402
_rhtml = ('<table id="tblDocuments"><thead><th>PWS ID</th><th>PWS Name</th><th>County</th><th>Date Notified</th><th>TCEQ Stage</th><th>Priority</th><th>Population</th></thead><tbody>'
          '<tr><td>TX0040002</td><td>City of Rockport</td><td>Aransas</td><td align="right">12/30/2024</td><td>M3</td><td>Greater than 180-day supply</td><td>11186</td></tr>'
          '<tr><td>TX1050075</td><td>Radiance WSC</td><td>Hays</td><td>1/31/2025</td><td>M3</td><td>Outage</td><td>120</td></tr>'
          '<tr><td colspan="7">not a row</td></tr></tbody></table>')
_rcols, _rrows = _bpr.parse(_rhtml)
check(_rcols == ["PWS ID", "PWS Name", "County", "Date Notified", "TCEQ Stage", "Priority", "Population"] and len(_rrows) == 2 and _rrows[0]["sdwis_id"] == "TX0040002"
      and _rrows[0]["notified"] == "2024-12-30" and _rrows[0]["stage"] == "M3" and _rrows[0]["priority"] == "Greater than 180-day supply" and _rrows[0]["population"] == 11186 and _rrows[1]["priority"] == "Outage",
      f"the page's table reads as printed, dated as ISO, a non-row skipped: {_rrows}")
_pwr_path = _pwr.PATH
with open(os.path.join(_wtmp, "pws_restrictions.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"retrieved": "2026-09-16", "since": "self-reported since 2025-01-01"}, "systems": _rrows}, fh)
_pwr.PATH = os.path.join(_wtmp, "pws_restrictions.json"); _pwr.reload()
check(_pwr.clause("TX0040002") == "; reported water-use restrictions: TCEQ stage M3, Greater than 180-day supply, notified 2024-12-30 (TCEQ's list of systems limiting water use, self-reported since 2025-01-01, read 2026-09-16) — the system's own report, not a capacity finding"
      and _pwr.clause("tx0040002") != "" and _pwr.clause("TX9999999") == "" and _pwr.clause(None) == "" and _pwr.restriction("TX1050075")["priority"] == "Outage",
      "a listed system's clause names stage, outlook and date as the system's own report; an unlisted id adds nothing")
_pwr.PATH = _pwr_path; _pwr.reload()
if os.path.exists(_pwr_path):
    check(_pwr.meta().get("systems", 0) >= 100 and "not a capacity finding" in _pwr.clause("TX0040002"), "the committed list holds the systems and names Rockport's report")
_nraw = os.path.join(_wtmp, "ICIS_PERMITS_TX.csv")
with open(_nraw, "w", encoding="utf-8", newline="") as fh:
    fh.write("ACTIVITY_ID,EXTERNAL_PERMIT_NMBR,VERSION_NMBR,FACILITY_TYPE_INDICATOR,PERMIT_TYPE_CODE,MAJOR_MINOR_STATUS_FLAG,PERMIT_STATUS_CODE,TOTAL_DESIGN_FLOW_NMBR,ACTUAL_AVERAGE_FLOW_NMBR,STATE_WATER_BODY,STATE_WATER_BODY_NAME,PERMIT_NAME,AGENCY_TYPE_CODE,ORIGINAL_ISSUE_DATE,ISSUE_DATE,ISSUING_AGENCY,EFFECTIVE_DATE,EXPIRATION_DATE\n"
             "1,TX0027243,4,POTW,NPD,M,EXP,2.0,1.9,1803,Guadalupe River,\"GONZALES, CITY OF\",,,03/18/2015,,04/01/2015,03/18/2020\n"
             "2,TX0027243,5,POTW,NPD,M,ADC,2.25,2.25,1803,Guadalupe River Below San Marcos River,\"GONZALES, CITY OF\",,,03/18/2020,,04/01/2020,03/18/2025\n"
             "3,TX0011111,0,POTW,NPD,N,EFF,1.0,0.8,1803,Some Creek,\"SOME CITY\",,,01/01/2026,,02/01/2026,01/31/2031\n"
             "4,TX0011111,3,POTW,NPD,N,ADC,0.9,0.8,1803,Some Creek,\"SOME CITY\",,,01/01/2021,,02/01/2021,01/31/2026\n"
             "3,TXR150001,1,NON-POTW,GPC,N,EFF,,,,,STORMWATER SITE,,,,,,\n"
             "4,TX0099999,1,NON-POTW,NPD,N,ZZZ,,,,,NO FLOW PLANT,,,,,,\n"
             "5,OK0000001,1,POTW,NPD,M,EFF,1.0,,,,NOT TEXAS,,,,,,\n")
_np = _bnp.read(_nraw)
check(set(_np) == {"TX0027243", "TX0099999", "TX0011111"} and _np["TX0027243"]["version"] == 5 and _np["TX0011111"]["version"] == 0 and _np["TX0011111"]["design_flow_mgd"] == 1.0 and _np["TX0027243"]["design_flow_mgd"] == 2.25 and _np["TX0027243"]["status_name"] == "administratively continued"
      and _np["TX0027243"]["potw"] is True and _np["TX0027243"]["issued"] == "2020-03-18" and _np["TX0027243"]["expires"] == "2025-03-18" and _np["TX0099999"]["status_name"] == "ZZZ" and _np["TX0099999"]["design_flow_mgd"] is None,
      f"the latest version wins, a stormwater coverage and another state's permit are left out, an unknown status stays its code: {_np}")
_npd_path = _npd.PATH
with open(os.path.join(_wtmp, "npdes_permits.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"retrieved": "2026-09-16"}, "permits": _np}, fh)
_npd.PATH = os.path.join(_wtmp, "npdes_permits.json"); _npd.reload()
check(_npd.npdes_id("0027243") == "TX0027243" and _npd.npdes_id("TX0027243") == "TX0027243" and _npd.npdes_id("") == "" and _npd.permit("0027243")["name"] == "GONZALES, CITY OF"
      and _npd.clause("0027243") == "; the permit (NPDES TX0027243, individual NPDES permit, administratively continued, POTW, major): design flow 2.25 MGD; actual average 2.25 MGD as recorded on the permit (issued 2020-03-18, expires 2025-03-18), to Guadalupe River Below San Marcos River (EPA ECHO ICIS-NPDES, read 2026-09-16) — the flow the facility was permitted for, not spare capacity and not a will-serve"
      and "no design flow recorded" in _npd.clause("TX0099999") and _npd.clause("0000001") == "",
      f"the outfall layer's seven digits become the NPDES id; the clause reads the design flow as a permitted figure: {_npd.clause('0027243')}")
_npd.PATH = _npd_path; _npd.reload()
if os.path.exists(_npd_path):
    _nm = _npd.meta()
    check(_nm.get("permits", 0) >= 6000 and _nm.get("with_design_flow", 0) >= 3000 and (_npd.permit("0027243") or {}).get("design_flow_mgd") is not None, f"the committed store holds the Texas permits with their flows: {_nm.get('permits')}")


# ---------------------------------------------------------------- reservoir history: the lake's record, said as a record and not a supply
print("build_reservoir_history / reservoirhist: daily series summarised, history clause on the reservoir line")
import build_reservoir_history as _brh                              # noqa: E402
import reservoirhist as _rh                                          # noqa: E402
check(_brh.match_slugs(["BoisDArc", "BASteinhagen", "Abilene", "Unknown"], ["bois-darc", "b-a-steinhagen", "abilene"]) == {"BoisDArc": "bois-darc", "BASteinhagen": "b-a-steinhagen", "Abilene": "abilene"},
      "a store key finds its slug by letters alone; an unmatched key is left out")
_RHTMP = tempfile.mkdtemp(); _rhcsv = os.path.join(_RHTMP, "x.csv")
with open(_rhcsv, "w", encoding="utf-8") as fh:
    fh.write("# disclaimer\n# more\ndate,water_level,surface_area,reservoir_storage,conservation_storage,percent_full,conservation_capacity,dead_pool_capacity\n"
             "2010-06-01,100,10,1000,1000,100.0,1000,0\n2011-06-01,90,9,300,300,30.0,1000,0\n2014-08-12,80,8,31,31,3.1,1000,0\n"
             "2020-01-01,95,9,450,450,45.0,1000,0\n2026-09-15,96,9,520,520,52.0,1000,0\n2026-09-16,,,,,,1000,0\n")
_rhrows = _brh.read_series(_rhcsv)
_rhs = _brh.summarize(_rhrows)
check(len(_rhrows) == 6 and _rhs["readings"] == 6 and _rhs["readings_with_percent"] == 5 and _rhs["first"] == "2010-06-01" and _rhs["last"] == "2026-09-16"
      and _rhs["record_low"] == {"percent_full": 3.1, "date": "2014-08-12"} and _rhs["record_high"] == {"percent_full": 100.0, "date": "2010-06-01"}
      and _rhs["median_percent_full"] == 45.0 and _rhs["recent"]["readings"] == 2 and _rhs["recent"]["share_below_50"] == 0.5 and _rhs["recent"]["share_below_25"] == 0.0
      and _rhs["recent"]["low"]["date"] == "2020-01-01" and _rhs["years"][0] == [2010, 1, 100.0, 100.0, 100.0] and _rhs["capacity_first"] == 1000 and _brh.summarize([]) is None,
      f"the disclaimer header is skipped, a blank percent counts as a reading without one, extremes carry their dates, the recent window is the last ten years ({_rhs})")
_rhpath = os.path.join(_RHTMP, "hist.json")
with open(_rhpath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-16", "recent_years": 10}, "reservoirs": {"Abilene": dict(_rhs, slug="abilene", capacity_last=1200)}}, fh)
_rh_path0 = _rh.PATH; _rh.PATH = _rhpath; _rh.reload()
_rhc = _rh.clause("Abilene")
check(_rhc.startswith("; over 16 years of record (2010-06-01 to 2026-09-16, 6 readings) its conservation storage ranged from 3.1% full (2014-08-12) to 100% (2010-06-01), median 45%")
      and "in the 10 years to 2026-09-16 it read below half full on 50% of readings and below a quarter on 0%, lowest 45% (2020-01-01)" in _rhc
      and "restated over the record (1,000 to 1,200 acre-ft)" in _rhc and _rhc.endswith("not a supply figure or a forecast") and _rh.clause("Nowhere") == "" and _rh.clause(None) == "",
      f"the clause reads the record, the recent window and the restated capacity, and says what it is not: {_rhc}")
_rv_path1 = _rv.PATH; _rv.PATH = _rpath; _rv.reload()
_r3 = _slg.LINES["reservoir"]({"location.lat": 32.30, "location.lon": -99.95})
check("8.7% of conservation storage on 2026-09-15" in _r3 and "; over 16 years of record" in _r3 and _r3.index("over 16 years") > _r3.index("read 2026-09-15")
      and _r3.endswith("TCEQ's to give"), f"the reservoir line carries the day first, then the history, then whose water it is not: {_r3}")
_rv.PATH = _rv_path1; _rv.reload(); _rh.PATH = _rh_path0; _rh.reload()
if os.path.exists(_rh.PATH):
    _rhm = _rh.meta()
    check(_rhm.get("reservoirs", 0) >= 100 and _rhm.get("with_percent", 0) >= 90 and _rhm.get("readings", 0) > 1_000_000 and not _rhm.get("missing_series"),
          f"the committed store holds every monitored reservoir's series ({_rhm.get('reservoirs')} reservoirs, {_rhm.get('readings')} readings, missing {_rhm.get('missing_series')})")

# ---------------------------------------------------------------- SWAP watersheds: whose surface source a parcel drains toward, said as planning geography
print("build_swap_watersheds / swapwatershed: TCEQ truncated watersheds and areas of primary influence, reservoir names by id")
import build_swap_watersheds as _bsw                                 # noqa: E402
import swapwatershed as _sw                                          # noqa: E402
_SWF = [{"attributes": {"WSHD_ID": 120}, "geometry": {"rings": [[[-98.0, 30.3], [-98.0, 30.5], [-97.8, 30.5], [-97.8, 30.3], [-98.0, 30.3]]]}},   # Esri: outer rings clockwise
        {"attributes": {"WSHD_ID": 0}, "geometry": {"rings": [[[-98.0, 30.3], [-98.0, 30.5], [-97.8, 30.5], [-97.8, 30.3], [-98.0, 30.3]]]}},
        {"attributes": {"WSHD_ID": 7}, "geometry": {}}]
_swn = _bsw.normalize(_SWF, "truncated watershed")
check(len(_swn) == 1 and _swn[0]["properties"] == {"KIND": "truncated watershed", "WSHD_ID": 120} and "bbox" in _swn[0],
      f"a polygon keeps its id and kind; the id-0 bucket and a feature without rings are dropped ({[f['properties'] for f in _swn]})")
_swr = _bsw.reservoir_names([{"attributes": {"WSHD_ID": 120, "WATERBODY": "LAKE AUSTIN"}}, {"attributes": {"WSHD_ID": 120, "WATERBODY": "LAKE AUSTIN"}},
                             {"attributes": {"WSHD_ID": 0, "WATERBODY": "MUD LAKE"}}, {"attributes": {"WSHD_ID": 5, "WATERBODY": "BACHMAN LAKE"}}])
check(_swr == {"5": ["Bachman Lake"], "120": ["Lake Austin"]}, f"reservoir names dedupe by watershed id and skip id 0 ({_swr})")
if _sw.available():
    _sw1 = _sw.watersheds_at(30.39, -97.91)
    check(_sw1 and _sw1[0]["wshd_id"] == 120 and "Lake Austin" in _sw1[0]["reservoirs"] and _sw1[0]["primary_influence"] is True and _sw.watersheds_at(31.0, -104.0) == []
          and _sw.watersheds_at(None, 1) is None, f"a point above Lake Austin finds its watershed, the reservoir name and the influence area; the desert finds none ({_sw1})")
    _sw2 = _slg.LINES["source_water_protection"]({"location.lat": 30.39, "location.lon": -97.91, "parcel.county": "Travis"})
    check("source-water assessment watershed 120 draining to Lake Austin, inside its area of primary influence" in _sw2 and "not a restriction on this parcel, a finding about its runoff" in _sw2,
          f"the protection line names the watershed, its reservoir and what it is not: {_sw2[-300:]}")
    _sw3 = _slg.LINES["source_water_protection"]({"location.lat": 31.0, "location.lon": -104.0})
    check("outside every watershed TCEQ delineated upstream" in _sw3, f"outside every watershed is said as measured: {_sw3[-200:]}")
    _swm = _sw.meta()
    check(_swm.get("by_kind", {}).get("truncated watershed", 0) >= 350 and _swm.get("watersheds_named", 0) >= 200 and "0" not in (_swm.get("reservoir_names") or {}),
          f"the committed overlay holds the state's watersheds with names by id ({_swm.get('by_kind')}, {_swm.get('watersheds_named')} named)")

# ---------------------------------------------------------------- DMR flows: what the permittee reported, said as a report and not a capacity
print("build_dmr_flows / dmrflow: ECHO discharge monitoring reports aggregated per outfall, clause on the outfalls line")
import build_dmr_flows as _bdf                                       # noqa: E402
import dmrflow as _dmf                                               # noqa: E402
_DMR = [dict(EXTERNAL_PERMIT_NMBR="TX0027243", PERM_FEATURE_NMBR="001", PERM_FEATURE_TYPE_CODE="EXO", MONITORING_LOCATION_CODE="1", PARAMETER_CODE="50050",
             STATISTICAL_BASE_CODE="DB", STATISTICAL_BASE_TYPE_CODE="AVG", LIMIT_VALUE_STANDARD_UNITS="2.25", LIMIT_VALUE_QUALIFIER_CODE="<=", STANDARD_UNIT_DESC="MGD",
             MONITORING_PERIOD_END_DATE="10/31/2024", NMBR_OF_REPORT="1", DMR_VALUE_STANDARD_UNITS="1.2", DMR_VALUE_QUALIFIER_CODE="=", NODI_CODE="")]
_DMR.append(dict(_DMR[0], MONITORING_PERIOD_END_DATE="11/30/2024", DMR_VALUE_STANDARD_UNITS="1.6", DMR_VALUE_QUALIFIER_CODE="E"))
_DMR.append(dict(_DMR[0], STATISTICAL_BASE_CODE="DD", STATISTICAL_BASE_TYPE_CODE="MAX", LIMIT_VALUE_STANDARD_UNITS="", LIMIT_VALUE_QUALIFIER_CODE="", DMR_VALUE_STANDARD_UNITS="3.4", MONITORING_PERIOD_END_DATE="01/31/2025"))
_DMR.append(dict(_DMR[0], MONITORING_LOCATION_CODE="G", DMR_VALUE_STANDARD_UNITS="9.9"))            # raw sewage influent: not a discharge
_DMR.append(dict(_DMR[0], PERM_FEATURE_TYPE_CODE="INO", DMR_VALUE_STANDARD_UNITS="9.9"))            # internal outfall
_DMR.append(dict(_DMR[0], DMR_VALUE_STANDARD_UNITS="", NODI_CODE="C"))                              # no discharge reported
_DMR.append(dict(_DMR[0], EXTERNAL_PERMIT_NMBR="TX0099999", STATISTICAL_BASE_CODE="AD", STATISTICAL_BASE_TYPE_CODE="TTL"))   # annual total: neither class
_agg, _drop = _bdf.aggregate(_DMR)
check(list(_agg) == ["TX0027243/001"] and _agg["TX0027243/001"]["avg"] == {"periods": 2, "mean_mgd": 1.4, "low_mgd": 1.2, "high_mgd": 1.6, "first_period_end": "2024-10-31", "last_period_end": "2024-11-30", "bases": ["daily average"], "limit_mgd": 2.25}
      and _agg["TX0027243/001"]["max"] == {"readings": 1, "highest_mgd": 3.4, "period_end": "2025-01-31"} and _agg["TX0027243/001"]["qualified_values"] == 1
      and _drop == {"not_external_outfall": 1, "not_effluent_gross": 1, "no_value": 1, "not_mgd": 0, "other_base": 1},
      f"only effluent-gross flow at an external outfall with a value counts; averages and maxima are kept apart; the limit is kept when single; the estimated value is counted ({_agg}, {_drop})")
_DTMP = tempfile.mkdtemp(); _dpath = os.path.join(_DTMP, "dmr.json")
with open(_dpath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-16", "fiscal_year": 2025, "period": "2024-10-01 to 2025-09-30 (federal fiscal year)"}, "outfalls": _agg}, fh)
_dmf_path0 = _dmf.PATH; _dmf.PATH = _dpath; _dmf.reload()
_dc = _dmf.clause("0027243", "001")
check(_dc == ("; reported discharge at outfall 001 in federal FY2025 (2024-10-01 to 2025-09-30): daily average flow averaged 1.4 MGD over 2 monitoring periods (1.2 MGD to 1.6 MGD, "
              "last period ending 2024-11-30), the permit's limit on that base 2.25 MGD, highest maximum-type reading 3.4 MGD (period ending 2025-01-31), 1 value qualified by the "
              "permittee (estimated or less-than) (EPA ECHO discharge monitoring reports, read 2026-09-16) — what the permittee reported to its regulator, not plant capacity, "
              "not spare capacity and not a will-serve") and _dmf.clause("0027243", "002") == "" and _dmf.clause("", "001") == "" and _dmf.flows("TX0027243", "001")["avg"]["periods"] == 2,
      f"the clause reads the fiscal year, the averages, the limit, the maximum and the qualification, and says what it is not: {_dc}")
_dmf.PATH = _dmf_path0; _dmf.reload()
if os.path.exists(_dmf.PATH):
    _dmm = _dmf.meta()
    check(_dmm.get("outfalls", 0) >= 3000 and _dmm.get("permits", 0) >= 2000 and _dmm.get("fiscal_year") and "not spare capacity" in _dmf.clause("0027243", "001"),
          f"the committed store holds the state's reported flows for FY{_dmm.get('fiscal_year')} ({_dmm.get('outfalls')} outfalls of {_dmm.get('permits')} permits)")

# ---------------------------------------------------------------- BRACS: TWDB's salinity records at wells, said as that well's and not the parcel's
print("build_bracs / bracs: samples, zones by depth, Gulf Coast determinations and log-interpreted TDS; brackish_evidence line")
import build_bracs as _bb                                            # noqa: E402
import bracs as _bc                                                  # noqa: E402
_BTMP = tempfile.mkdtemp()
def _bcsv(name, header, rows):
    with open(os.path.join(_BTMP, name + ".csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh); w.writerow(header); w.writerows(rows)
_bcsv("tblLkTDS_Range", ["TDS_LOW", "TDS_HIGH", "TDS_RNG_NUM", "SALINITY_TERM", "BRACKISH_TERM", "TDS_RANGE"],
      [[0, 999, 1, "Fresh", "Fresh", "0 - 999"], [1000, 2999, 2, "Slightly Saline", "Brackish", "1000 - 2999"], [3000, 9999, 3, "Moderately Saline", "Brackish", ""],
       [10000, 34999, 4, "Very Saline", "Saline", ""], [35000, 100000, 5, "Brine", "Brine", ""], [-99999, -99999, -99999, "Unknown", "Unknown", ""]])
_bcsv("tblLkSourceWellData", ["SOURCE_WELL_DATA", "AGENCY", "DESCRIPTION", "WEB_ADDRESS", "Reference"], [["TWDB Groundwater Database", "TWDB", "", "", ""]])
_bcsv("tblWell_Location", ["WELL_ID", "LATDD", "LONGDD", "STATE_NAME", "COUNTY_NAME", "DEPTH_WELL", "DEPTH_TOTAL", "WELL_TYPE", "WELL_USE", "SOURCE_WELL_DATA", "AGENCY", "DRILL_DATE", "LOCATION_METHOD"],
      [[1, 31.5, -101.5, "Texas", "REAGAN", 600, -99999, "Withdrawal of Water           ", "Irrigation", "TWDB Groundwater Database", "TWDB", "", ""],
       [2, 31.52, -101.52, "TEXAS", "Reagan", -99999, 4200, "Oil or Gas", "Resource production", "RRC GAU Q Paper/Digital Geophysical Logs", "RRC", "", ""],
       [3, 32.55, -103.73, "New Mexico", "Lea", 5200, -99999, "", "Unknown", "DBSA", "DBSA", "", ""],
       [4, 31.6, -101.6, "Texas", "Reagan", 300, -99999, "Withdrawal of Water", "Domestic", "TDLR Digital Water Well Reports", "TDLR", "", ""]])
_bcsv("tblBracsWaterQuality", ["WELL_ID", "yy_date", "mm_date", "dd_date", "sample_number", "STATE_WELL_NUMBER", "top_s_interval", "bottom_s_interval", "q70300_tds", "q00940_chloride_mg", "SOURCE_DATA", "collecting_agency", "reliability_rem"],
      [[1, 1957, 1, 25, 1, 4623602, "", "", 1985, "740.00000", "TWDB Report 125 Table 8", "", ""],
       [1, 2011, 6, "", 2, 4623602, 500, 600, 2310, "", "INTERA NTGAM", "", ""],
       [1, 2011, 6, "", 2, 4623602, 500, 600, 2310, "", "INTERA NTGAM", "", ""],
       [3, 1990, 1, 1, 1, 0, "", "", 5000, "", "x", "", ""], [4, 2000, 1, 1, 1, 0, "", "", -99999, "", "x", "", ""]])
_bcsv("tblWell_Geology", ["WELL_ID", "RECORD_NUMBER", "DEPTH_TOP", "DEPTH_BOTTOM", "GEOLOGIC_PICK", "HYDROCHEMICAL_TDS_ZONE", "GT", "STRATIGRAPHIC_NAME", "HYDROGEOLOGIC_NAME", "SOURCE_GEOLOGIC_DATA"],
      [[2, 1, 0, 300, "Hydrochemical", "Fresh", "", "", "Chicot Aquifer", ""], [2, 2, 300, 800, "Hydrochemical", "Slightly Saline", "", "", "", ""],
       [2, 3, 800, 1200, "Hydrochemical", "Moderately Saline", "", "", "Evangeline Aquifer", ""], [2, 4, 1200, 1500, "Hydrochemical", "Moderately Saline", "", "", "", ""],
       [2, 5, 1500, "", "Hydrochemical", "Very Saline", ">", "", "", ""], [2, 6, 100, 200, "Hydrochemical", "Unknown", "", "", "", ""]])
_bcsv("tblSalinityZoneDetermination_GulfCoast", ["INS_ID", "WELL_ID", "STATE_WELL_NUMBER", "SS_S1_T_D", "SS_S1_B_D", "SS_D_T_D", "SS_D_B_D", "MS_D_T_D", "MS_D_B_D", "VS_D_T_D", "VS_D_B_D", "BR_D_T_D", "LATDD", "LONGDD", "ELEVATION", "DEPTH_WELL", "SALINITY_ZONE"],
      [[5288, 0, 8710901, -99999, -99999, 0, 322, 322, 738, 738, 1969, 1969, 26.78417, -98.77083, 545, 250, "B"]])
_bcsv("tblGeophysicalLog_WQ", ["WELL_ID", "GL_NUMBER", "DF", "TDS_INTERPRETED", "LITHOLOGIC_UNIT_THICKNESS", "CON_TDS_METHOD", "STRATIGRAPHIC_NAME"],
      [[4, 9, 870.0, 1250.0, 40, "SP Method", "Carrizo Sand"]])
with open(os.path.join(_BTMP, "extract.json"), "w", encoding="utf-8") as fh:
    json.dump({"zip": "dbBracs_Public_01272025.zip", "extracted": "2026-09-16"}, fh)
_bpath = os.path.join(_BTMP, "bracs.json")
_bm = _bb.build(_BTMP, _bpath)
_bd = json.load(open(_bpath, encoding="utf-8")); _bw = {w["id"]: w for w in _bd["wells"]}
check(_bm["release"] == "2025-01-27" and _bm["wells"] == 4 and set(_bw) == {1, 2, 4, -1} and 3 not in _bw and _bw[1]["county"] == "Reagan" and _bw[1]["depth_ft"] == 600
      and _bw[2]["depth_ft"] == 4200 and _bw[1]["type"] == "Withdrawal of Water" and _bw[1]["agency"] == "TWDB" and "owner" not in json.dumps(_bd["wells"]).lower(),
      f"Texas wells only; -99999 is no data; the trailing-space type is trimmed; the New Mexico well is left out; no owner field survives ({_bm})")
check(_bw[1]["samples"] == [{"date": "1957-01-25", "tds_mgl": 1985, "class": "Slightly Saline", "source": "TWDB Report 125 Table 8", "chloride_mgl": 740},
                             {"date": "2011-06", "tds_mgl": 2310, "class": "Slightly Saline", "source": "INTERA NTGAM", "interval_ft": [500, 600]}]
      and _bw[1]["state_well"] == "4623602" and "samples" not in _bw[4],
      f"samples keep the date as precise as given, the TDS class from TWDB's table, the interval and the source; duplicates collapse; a -99999 TDS is no sample ({_bw[1].get('samples')})")
check(_bw[2]["zones"] == [[0, 300, "Fresh", "Chicot Aquifer"], [300, 800, "Slightly Saline", None], [800, 1500, "Moderately Saline", "Evangeline Aquifer"], [1500, None, "Very Saline", None]],
      f"hydrochemical picks become depth zones, consecutive same-class intervals merge, an open bottom stays open, Unknown is dropped ({_bw[2].get('zones')})")
check(_bw[-1]["gc_zones"] == [[0, 322, "Slightly Saline"], [322, 738, "Moderately Saline"], [738, 1969, "Very Saline"], [1969, None, "Brine"]] and _bw[-1]["state_well"] == "8710901"
      and _bw[-1]["lat"] == 26.7842 and _bw[-1]["gc_zone_at_screen"] == "B",
      f"a Gulf Coast determination without a BRACS well id becomes its own point with zone tops and bottoms ({_bw[-1]})")
check(_bw[4]["log_tds"] == [{"depth_ft": 870, "thickness_ft": 40, "tds_mgl": 1250, "class": "Slightly Saline", "method": "SP Method", "unit": "Carrizo Sand"}],
      f"a log-interpreted TDS keeps its depth, thickness, method and unit ({_bw[4].get('log_tds')})")
_bc_path0 = _bc.PATH; _bc.PATH = _bpath; _bc.reload()
_bh = _bc.nearby(31.505, -101.505)
check(_bh and [h["well"]["id"] for h in _bh] == [1, 2] and _bh[0]["m"] < 2000 and _bc.nearby(26.78, -98.77)[0]["well"]["id"] == -1 and _bc.nearby(35.0, -101.0) == []
      and _bc.class_bounds("Slightly Saline") == "1,000–2,999 mg/L" and _bc.class_bounds("Brine") == "35,000–100,000 mg/L" and _bc.class_bounds("x") == ""
      and _bc.zones_text([[0, 300, "Fresh", "Chicot Aquifer"], [1500, None, "Very Saline", None]]) == "fresh 0–300 ft (Chicot Aquifer), very saline below 1,500 ft"
      and _bc.zones_text([[0, 100, "Fresh", None], [100, 200, "Slightly Saline", None], [200, 300, "Fresh", None], [300, 400, "Slightly Saline", None], [400, 500, "Moderately Saline", None], [500, 600, "Slightly Saline", None], [600, 700, "Moderately Saline", None]])
      == "fresh 0–100 ft, slightly saline 100–200 ft, fresh 200–300 ft, slightly saline 300–400 ft, then 3 more intervals to 700 ft alternating slightly saline and moderately saline",
      f"nearest first within 5 mi; the class bounds read from the store; zones read as a depth ladder ({[(h['well']['id'], h['m']) for h in (_bh or [])]})")
_bl = _slg.LINES["brackish_evidence"]({"location.lat": 31.505, "location.lon": -101.505, "parcel.county": "Reagan"})
check(_bl.startswith("brackish groundwater evidence: 2 BRACS wells with a salinity record within 5 mi of the centroid in Reagan County; nearest sampled well ")
      and "(well depth 600 ft, irrigation): TDS 2,310 mg/L on 2011-06 — slightly saline (1,000–2,999 mg/L) by TWDB's classes, sampled 500–600 ft, from INTERA NTGAM; 2 samples at the well" in _bl
      and "nearest well with TWDB's salinity zones by depth" in _bl and "fresh 0–300 ft (Chicot Aquifer), slightly saline 300–800 ft, moderately saline 800–1,500 ft (Evangeline Aquifer), very saline below 1,500 ft" in _bl
      and "public release 2025-01-27" in _bl and _bl.endswith("a test well's and a treatment design's question") and "Gulf Coast" not in _bl,
      f"the line reads the latest sample with TWDB's class, the depth ladder, the release, and what it is not: {_bl}")
_bl2 = _slg.LINES["brackish_evidence"]({"location.lat": 26.78, "location.lon": -98.77})
check("Gulf Coast study zone determination at a well" in _bl2 and "slightly saline 0–322 ft, moderately saline 322–738 ft, very saline 738–1,969 ft, brine below 1,969 ft" in _bl2, f"the Gulf Coast ladder reads: {_bl2}")
_bl3 = _slg.LINES["brackish_evidence"]({"location.lat": 35.0, "location.lon": -101.0})
check(_bl3.startswith("brackish groundwater evidence: no BRACS well with a salinity record within 5 mi") and "not a finding about the water" in _bl3 and _slg.LINES["brackish_evidence"]({}) is None,
      f"none within the radius is said as not a finding; no coordinates is no line: {_bl3}")
_bl4 = _slg.LINES["brackish_evidence"]({"location.lat": 31.61, "location.lon": -101.61})
check("log-interpreted TDS at a well" in _bl4 and "1,250 mg/L at 870 ft" in _bl4, f"a log-interpreted figure reads with its depth: {_bl4}")
_bc.PATH = _bc_path0; _bc.reload()
if os.path.exists(_bc.PATH):
    _bcm = _bc.meta()
    check(_bcm.get("wells", 0) >= 5000 and _bcm.get("with_samples", 0) >= 2000 and _bcm.get("with_zones", 0) >= 2500 and _bcm.get("with_gc_zones", 0) >= 2500
          and _bcm.get("release") == "2025-01-27" and "owner" not in json.dumps(json.load(open(_bc.PATH, encoding="utf-8"))["wells"]).lower(),
          f"the committed store holds the state's BRACS salinity records without owner fields ({ {k: _bcm.get(k) for k in ('wells', 'with_samples', 'with_zones', 'with_gc_zones', 'with_log_tds')} })")

# ---------------------------------------------------------------- water coverage by county: counts of records held, said as counts
print("build_water_county_coverage: county keys, point-in-county, the committed matrix")
import build_water_county_coverage as _bwc                           # noqa: E402
check(_bwc.key("De Witt") == "dewitt" and _bwc.key("El Paso ") == "elpaso" and _bwc.key(None) == "", "county keys drop case, spaces and punctuation")
check(_bwc.county_names("Collin/Denton") == ["Collin", "Denton"] and _bwc.county_names("Hays County") == ["Hays"] and _bwc.county_names("Denton, Collin and Grayson") == ["Denton", "Collin", "Grayson"]
      and _bwc.county_names("Montgomery Co") == ["Montgomery"] and _bwc.county_names("") == [], "TCEQ's county spellings split into county names")
if os.path.exists(_bwc.COUNTIES):
    _cs = _bwc.Counties()
    check(len(_cs.names) == 254 and _cs.at(30.2672, -97.7431) == "Travis" and _cs.at(29.7604, -95.3698) == "Harris" and _cs.at(35.0, -110.0) is None and _cs.named("de witt") == "DeWitt"
          and _cs.by_code["453"] == "Travis" and _cs.at(None, 1) is None, "the Census boundaries place Austin in Travis and Houston in Harris, name lookups ignore spelling, a point outside Texas finds nothing")
if os.path.exists(_bwc.OUT_JSON):
    _cc = json.load(open(_bwc.OUT_JSON, encoding="utf-8"))
    _pd = _cc["meta"]["per_dataset"]
    check(len(_cc["counties"]) == 254 and _pd["gwdb_wells"]["counties"] == 254 and _pd["ters"]["counties"] >= 240 and _cc["counties"]["Travis"]["gwdb_wells"] > 0
          and all("datasets_with_records" in v for v in _cc["counties"].values()) and "never a finding" in _cc["meta"]["note"],
          f"the committed matrix covers 254 counties and says a zero is not a finding ({ {k: v['counties'] for k, v in _pd.items()} })")

# ---------------------------------------------------------------- water loss audits: the utility's own balance, said as its own and not a capacity
print("build_water_loss / waterloss: TWDB audits keyed by PWS id, clause on the water-system line")
import build_water_loss as _bwl                                      # noqa: E402
import waterloss as _wl                                              # noqa: E402
_WLH = ["Audit Year", "Included in Historical Reports", "Submitted", "PWS Name", "PWS Code", "Required Type", "Region Letter", "County Name", "Basin Name", "Report Period Start", "Report Period End",
        "Surface Water Percentage Utilization", "Ground Water Percentage Utilization", "Retail Population Served", "Wholesale Population Served", "Length of Main Lines (miles)",
        "Retail Connections Served", "Volume Units of Measure", "Total System Input Volume", "Water Losses", "Total Real Losses", "Infrastructure Leakage Index \n(3000 or more connections)",
        "Real Loss per Connection per Day", "GPCD Input", "Total Assessment Score", "Data Issue (primary)", "Total Treated Wholesale Water Sales"]
_wla = _bwl.row_to_audit(_WLH, (2024, "Yes", "Yes", "City of Palestine", "TX0010001", "Loan and Connection", "I", "ANDERSON", "NECHES", "1/1/2024 12:00:00 AM", "12/31/2024 12:00:00 AM",
                                100, 0, 31272, 1413, 275.56, 6882, "G", 921000000, 205000000, 200000000, 3.1, 79.84, 81, 74, "None", 8000000))
check(_wla and _wla["pwsid"] == "TX0010001" and _wla["year"] == 2024 and _wla["county"] == "Anderson" and _wla["period_start"] == "2024-01-01" and _wla["period_days"] == 366
      and _wla["system_input_mg"] == 921.0 and _wla["system_input_mgd"] == 2.516 and _wla["water_losses_mg"] == 205.0 and _wla["ili_3000"] == 3.1 and _wla["wholesale_sales_mg"] == 8.0
      and _wla["retail_connections"] == 6882 and _wla["assessment_score"] == 74.0,
      f"a workbook row becomes an audit: gallons to million gallons, the period to days, an average daily input, the county in title case ({_wla})")
_wlb = _bwl.row_to_audit(_WLH, (2019, "Yes", "Yes", "X", "TX0010001", "", "I", "ANDERSON", "NECHES", "2019-01-01 00:00:00", "2019-12-31 00:00:00", 0, 100, 100, 0, 1, 10, "AF", 100, "N/A", 0, 0, 0, 0, 50, "None", 0))
check(_wlb["system_input_mg"] == 32.585 and _wlb["water_losses_mg"] is None and _wlb["period_days"] == 365 and _bwl.row_to_audit(_WLH, (2019,) + ("",) * (len(_WLH) - 1)) is None
      and _bwl.row_to_audit(_WLH, (2019, "Yes", "Yes", "X", "NOTAPWS", "", "I", "", "", "", "", 0, 0, 0, 0, 0, 0, "G", 1, 1, 1, 0, 0, 0, 0, "", 0)) is None,
      f"acre-feet convert, N/A is no value, a row without a valid PWS id or year is dropped ({_wlb['system_input_mg']}, {_wlb['water_losses_mg']})")
_WLTMP = tempfile.mkdtemp(); _wlpath = os.path.join(_WLTMP, "wl.json")
with open(_wlpath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-16"}, "systems": {"TX0010001": {"name": "City of Palestine", "county": "Anderson",
               "audits": [{k: v for k, v in _wlb.items() if k not in ("pwsid", "name")}, {k: v for k, v in _wla.items() if k not in ("pwsid", "name")}]}}}, fh)
_wl_path0 = _wl.PATH; _wl.PATH = _wlpath; _wl.reload()
_wlc = _wl.clause("TX0010001")
check(_wlc.startswith("; TWDB water loss audit for 2024: total system input 2.52 MGD on average (921 million gallons over 366 days, 100% surface water); 6,882 retail connections, 31,272 people served, 276 miles of main; 8 million gallons sold wholesale; water losses 22.3% of input, real losses 79.84 gallons per connection per day, 81 gallons per capita per day input; TWDB data-validity score 74 of 100 (2 audits filed 2019–2024; TWDB water loss audit data, read 2026-09-16)")
      and _wlc.endswith("not a capacity, not spare capacity and not a will-serve") and _wl.clause("TX0000000") == "" and _wl.clause(None) == "" and _wl.latest("tx0010001")["year"] == 2024,
      f"the clause reads the latest audit, the balance terms and the filing span, and says what it is not: {_wlc}")
_wl.PATH = _wl_path0; _wl.reload()
if os.path.exists(_wl.PATH):
    _wlm = _wl.meta()
    check(_wlm.get("systems", 0) >= 2000 and _wlm.get("audits", 0) >= 8000 and 2024 in (_wlm.get("years") or []) and "not spare capacity" in _wl.clause("TX1010013"),
          f"the committed store holds the state's audits and Houston's reads ({_wlm.get('systems')} systems, {_wlm.get('audits')} audits, {_wlm.get('years')})")

# ---------------------------------------------------------------- county water use: TWDB's estimates and projections, said as county totals
print("build_water_use / wateruse: region splits summed, history and projections apart, the county line")
import build_water_use as _bwu                                       # noqa: E402
import wateruse as _wu                                               # noqa: E402
_WUR = [("2000", "K", "TRAVIS", "Municipal", "160579", "WUS"), ("2000", "K", "TRAVIS", "Municipal", "219", "WUS"), ("2000", "K", "TRAVIS", "Irrigation", "2000", "WUS"),
        ("2024", "K", "TRAVIS", "Municipal", "209045", "WUS"), ("2024", "K", "TRAVIS", "Manufacturing", "15409", "WUS"), ("2024", "K", "TRAVIS", "Mining", "133", "WUS"),
        ("2030", "K", "TRAVIS", "Municipal", "285882", "2026_RWP_Adopted"), ("2070", "K", "TRAVIS", "Municipal", "470613", "2026_RWP_Adopted"),
        ("2024", "L", "DE WITT", "Mining", "8212", "WUS"), ("2024", "L", "County Name - Oklahoma", "Municipal", "5", "WUS"), ("2024", "L", "TRAVIS", "Unknown", "5", "WUS"), ("x", "K", "TRAVIS", "Municipal", "1", "WUS")]
_wuc, _wun = _bwu.aggregate(_WUR)
check(set(_wuc) == {"Travis", "DeWitt"} and _wuc["Travis"]["history"]["2000"] == {"Municipal": 160798, "Irrigation": 2000, "total": 162798}
      and _wuc["Travis"]["history"]["2024"]["total"] == 224587 and _wuc["Travis"]["projections"] == {"2030": {"Municipal": 285882, "total": 285882}, "2070": {"Municipal": 470613, "total": 470613}}
      and _wuc["Travis"]["regions"] == ["K"] and _wun == {"read": 12, "dropped": 3, "sources": {"WUS": 7, "2026_RWP_Adopted": 2}},
      f"region splits sum, WUS and projections stay apart, out-of-state rows, unknown categories and bad years drop, 'DE WITT' becomes DeWitt ({_wuc.get('Travis')}, {_wun})")
_WUTMP = tempfile.mkdtemp(); _wupath = os.path.join(_WUTMP, "wu.json")
with open(_wupath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-16", "twdb_updated": "2026-09-01"}, "counties": _wuc}, fh)
_wu_path0 = _wu.PATH; _wu.PATH = _wupath; _wu.reload()
_wu_src_path0 = _wu.SOURCES_PATH                                     # the source split has its own committed store; this line's expectation is the fixture's alone
_wu.SOURCES_PATH = os.path.join(_WUTMP, "no-such-sources.json"); _wu.reload_sources()
_wul = _slg.LINES["water_use"]({"parcel.county": "Travis"})
check(_wul.startswith("county water use: 2024 use 224,587 acre-ft — municipal 209,045 acre-ft (93%), manufacturing 15,409 acre-ft (7%), mining 133 acre-ft (0%); 2000 use 162,798 acre-ft (up 38% to 2024); "
                      "adopted 2026 regional plan demand 2030: 285,882 acre-ft, 2070: 470,613 acre-ft (municipal 470,613 acre-ft in 2070) (TWDB water use survey estimates and adopted regional plan projections, TWDB data of 2026-09-01, read 2026-09-16)")
      and _wul.endswith("never a permit, a supply, or this parcel's use") and _wu.county("de witt county")["history"]["2024"]["total"] == 8212
      and _slg.LINES["water_use"]({"parcel.county": "Nowhere"}) is None and _slg.LINES["water_use"]({}) is None,
      f"the county line reads the latest year's split, the change since the first year and the adopted projections; any county spelling finds its row: {_wul}")
_wu.PATH = _wu_path0; _wu.reload(); _wu.SOURCES_PATH = _wu_src_path0; _wu.reload_sources()
if os.path.exists(_wu.PATH):
    _wum = _wu.meta()
    check(_wum.get("counties") == 254 and _wum.get("history_years", [None])[0] == "2000" and "2070" in (_wum.get("projection_years") or []) and _wum.get("twdb_updated")
          and "never a permit" in (_slg.LINES["water_use"]({"parcel.county": "Harris"}) or ""),
          f"the committed store covers the 254 counties from 2000 with the adopted projections ({_wum.get('counties')}, {_wum.get('history_years')}, {_wum.get('twdb_updated')})")

# ---------------------------------------------------------------- DFC explanatory reports: text with pages, structured only where the line is explicit
print("build_dfc_reports / dfcreports: document list, statements, quantified rows, dates, the report clause")
import build_dfc_reports as _bdr                                     # noqa: E402
import build_dfc_reports_parse as _bdp                               # noqa: E402
import dfcreports as _dr                                             # noqa: E402
_DRH = ('<a href="/groundwater/dfc/docs/summary/GMA6_DFC_2021.pdf">Adopted</a> <a href="/groundwater/dfc/docs/2021/GMA6_DFCExpRep_2021.pdf">Explanatory Report</a>'
        '<a href="/groundwater/dfc/docs/2021/GMA6_DFCResolution_2021.pdf">DFC Resolutions</a><a href="/groundwater/dfc/docs/2021/GMA14_DFCExpRep_Appendices_2021.zip">Appendices</a>'
        '<a href="/groundwater/dfc/docs/2021/GMA3_DFCExpRep_Capitan_2021.pdf">Explanatory Report (Capitan)</a><a href="/groundwater/dfc/docs/2021/GMA8_DFCExpRep_TechMemo1_2021.pdf">Memo</a>')
_drd = _bdr.documents(_DRH)
check([(d["file"], d["gma"], d["kind"], d["skipped"]) for d in _drd] == [("GMA6_DFCExpRep_2021.pdf", 6, "explanatory report", False), ("GMA6_DFCResolution_2021.pdf", 6, "resolution", False),
      ("GMA14_DFCExpRep_Appendices_2021.zip", 14, "other", True), ("GMA3_DFCExpRep_Capitan_2021.pdf", 3, "explanatory report", False), ("GMA8_DFCExpRep_TechMemo1_2021.pdf", 8, "technical memo", False)]
      and _bdp.scope_of("GMA3_DFCExpRep_Pecos-ETP_2021.pdf") == "Pecos ETP" and _bdp.scope_of("GMA10_DFCExpRep_FreshEdwardsNorthern_2021.pdf") == "Fresh Edwards Northern" and _bdp.scope_of("GMA6_DFCExpRep_2021.pdf") is None,
      f"the joint-planning page's documents are typed by file name and the summaries are not listed; appendices and zips are marked skipped ({[(d['file'], d['kind'], d['skipped']) for d in _drd]})")
_DRP = ["Section 1\nThe table following shows the Desired Future conditions.\nAQUIFER      POD   COUNTY / COUNTIES        Adopted DFC\nBLAINE             Childress - N of Red River   9 ft decline from 2010 - 2080\n"
        "                   Collingsworth                9 ft decline from 2010 - 2080\n                   Cottle                       2 ft decline from 2010 - 2080\n                   Stonewall                    Not Relevant\nSEYMOUR      1     Childress, Collingsworth     33 ft decline from 2010 - 2080\n\n"
        "The desired future condition was adopted on October 14, 2021 by the districts.\nTable 1. Adopted desired future conditions by county\n",
        "Table 1 ........ 5\nGMA 3 adopted a desired future condition for the Rustler Aquifer on August 9, 2010 as follows:\nTotal net decline at the end of the fifty-year period in 2060 shall not exceed two hundred (200) feet below water levels in 2010.\n\n"
        "The DFC for the High Plains was 50 percent of storage remaining after 50 years."]
_drc = _bdp._county_names(); _drv = _bdp._aquifer_vocab()
_drq = _bdp.quantified(_DRP, _drc, _drv)
check([(q["page"], q["value"], q["kind"], q["counties"], q["aquifers"][:1], q.get("aquifer_inherited", False), q["period"]) for q in _drq]
      == [(1, 9.0, "feet of drawdown", ["Childress"], ["Blaine"], False, [2010, 2080]), (1, 9.0, "feet of drawdown", ["Collingsworth"], ["Blaine"], False, [2010, 2080]),
          (1, 2.0, "feet of drawdown", ["Cottle"], ["Blaine"], True, [2010, 2080]), (1, 33.0, "feet of drawdown", ["Childress", "Collingsworth"], ["Seymour"], False, [2010, 2080]),
          (2, 200.0, "feet below baseline water levels", [], ["Rustler"], False, None), (2, 50.0, "percent of storage remaining", [], [], False, None)],
      f"feet of decline, feet below and percent of storage are read with the counties and aquifers on the line; the aquifer label carries down the table; 'N of Red River' is not Red River County ({[(q['value'], q['counties'], q['aquifers'], q.get('aquifer_inherited')) for q in _drq]})")
_drs = _bdp.statements(_DRP); _drdt = _bdp.dates(_DRP); _drcap = _bdp.captions(_DRP)
check(len(_drs) == 4 and _drs[0]["page"] == 1 and "adopted on October 14, 2021" in _drs[1]["text"] and _drs[3]["page"] == 2 and [(x["date"], x["page"]) for x in _drdt] == [("2021-10-14", 1), ("2010-08-09", 2)]
      and _drcap == [{"table": "Table 1", "caption": "Adopted desired future conditions by county", "page": 1}] and _bdp.horizons(_drq, _drs) == [[2010, 2080]],
      f"statements keep the page, adoption dates read beside adoption words, a TOC line is not a caption, horizons collect ({_drs[0]['text'][:60]} | {_drdt} | {_drcap})")
_DRTMP = tempfile.mkdtemp(); _drpath = os.path.join(_DRTMP, "reports.json")
with open(_drpath, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"retrieved": "2026-09-16"}, "documents": [{"file": "GMA6_DFCExpRep_2021.pdf", "gma": 6, "kind": "explanatory report", "scope": None, "pages": 27, "last_modified": "Mon, 18 Apr 2022 08:39:53 GMT",
               "quantified": _drq[:4], "dates": _drdt[:1], "statements": _drs, "captions": _drcap}, {"file": "GMA6_DFCResolution_2021.pdf", "gma": 6, "kind": "resolution", "pages": 4, "last_modified": None, "quantified": [], "dates": [{"date": "2021-11-18", "page": 1, "text": "adopted"}]}]}, fh)
_dr_path0 = _dr.PATH; _dr.PATH = _drpath; _dr.reload()
_drl = _dr.clause(6, "Collingsworth")
check(_drl == ("; the GMA 6 explanatory report (GMA6_DFCExpRep_2021.pdf; 27 pages; TWDB posting Mon, 18 Apr 2022; adoption dates named 2021-11-18, 2021-10-14) states for Collingsworth County: "
               "Blaine: 9 ft of drawdown 2010–2080 (p. 1); Seymour: 33 ft of drawdown 2010–2080 (p. 1) — the districts' own report of their planning targets and "
               "model results for the management area, read from the page cited; not a measurement at this parcel, not a permit and not a limit on a well")
      and "Blaine (label carried from the table's first row): 2 ft of drawdown 2010–2080 (p. 1)" in _dr.clause(6, "Cottle")
      and _dr.clause(6, "Stonewall").endswith("no line in it states a quantity beside Stonewall County") and _dr.clause(9, "Travis") == "" and [d["kind"] for d in _dr.documents("6")] == ["explanatory report", "resolution"],
      f"the clause names the documents, postings, adoption dates and the rows naming the county with pages, and says what it is not: {_drl}")
_dr.PATH = _dr_path0; _dr.reload()
if os.path.exists(_dr.PATH):
    _drm = _dr.meta()
    check(_drm.get("documents", 0) >= 40 and _drm.get("quantified", 0) >= 150 and _drm.get("statements", 0) >= 1000 and 16 in (_drm.get("gmas") or []) and 5 not in (_drm.get("gmas") or [])
          and "GMA 6 explanatory report" in _dr.clause(6, "Collingsworth") and "(p. 8)" in _dr.clause(6, "Collingsworth"),
          f"the committed store holds the GMAs' documents (no GMA 5, which has no joint planning) and Collingsworth reads its page ({ {k: _drm.get(k) for k in ('documents', 'statements', 'quantified', 'dates')} })")

# ---------------------------------------------------------------- GWDB well construction: screened and open intervals, blank casing, diameter, gravel pack, keyed by state well number
import gwdbwell as _gwc                                               # noqa: E402
_gwc_path = _gwc.PATH
_gwx = {"meta": {"version": "test", "wells": 3},
        "wells": {"0140301": {"county": "Dallam", "aquifer": "Ogallala", "open": [[125, 470, "screen"]], "blank_to": 125, "diameter_in": 16.0, "material": "steel"},
                  "0200101": {"county": "Bexar", "aquifer": "Edwards", "open": [[245, 285, "screen"], [300, 305, "open hole"]], "blank_to": 245, "diameter_in": 6.0, "filter": [[240, 290]]},
                  "0300101": {"county": "Bee", "aquifer": "Gulf Coast", "bore_to": 400}}}
with open(os.path.join(_wtmp, "gwdb_construction.json"), "w", encoding="utf-8") as fh:
    _jw.dump(_gwx, fh)
_gwc.PATH = os.path.join(_wtmp, "gwdb_construction.json"); _gwc.reload()
check(_gwc.construction("140301") == _gwx["wells"]["0140301"] and _gwc.construction(None) is None and _gwc.construction("9999999") is None,
      "construction records are found by state well number, zero-padded when the caller dropped the leading zero")
check(_gwc.clause("0140301") == "; that well is screened 125–470 ft, blank casing to 125 ft, 16-in steel (GWDB construction record) — how the well was built, not the aquifer's thickness or where water stands"
      and _gwc.clause("0200101", "the sampled well") == "; the sampled well is screened or open 245–285 ft, 300–305 ft (open hole), blank casing to 245 ft, 6-in, gravel pack 240–290 ft (GWDB construction record) — how the well was built, not the aquifer's thickness or where water stands"
      and _gwc.clause("0300101") == "; that well is bore to 400 ft (GWDB construction record) — how the well was built, not the aquifer's thickness or where water stands"
      and _gwc.clause("9999999") == "" and _gwc.clause(None) == "",
      "the construction clause reads intervals by kind, names the record and what it is not, and is silent without a record")
_gwl = _slg.LINES["groundwater_evidence"]({"parcel.gw_checked_m": 3218.0, "parcel.gw_evidence": "level", "parcel.gw_source_vintage": "2026-09-15",
                                            "parcel.gw_level_ft": 210.4, "parcel.gw_level_date": "2025-03-04", "parcel.gw_level_well_m": 900.0, "parcel.gw_level_well": "0140301", "parcel.gw_level_aquifer": "Ogallala", "parcel.gw_level_same_aquifer": True,
                                            "parcel.gw_quality_well": "0200101", "parcel.gw_quality_well_m": 1500.0, "parcel.gw_quality_aquifer": "Edwards", "parcel.gw_quality_same_aquifer": False, "parcel.gw_nitrate_n_mgl": 2.1, "parcel.gw_nitrate_date": "2019-06-01"})
check(_gwl is not None and "; that well is screened 125–470 ft, blank casing to 125 ft, 16-in steel (GWDB construction record)" in _gwl
      and "; the sampled well is screened or open 245–285 ft, 300–305 ft (open hole)" in _gwl and _gwl.index("that well is screened") < _gwl.index("a sample from") < _gwl.index("the sampled well is"),
      "the groundwater evidence line appends each cited well's construction after its own clause, the sampled well only when it differs")
_gwl2 = _slg.LINES["groundwater_evidence"]({"parcel.gw_checked_m": 3218.0, "parcel.gw_evidence": "level", "parcel.gw_level_ft": 50.0, "parcel.gw_level_date": "2020-01-01", "parcel.gw_level_well_m": 100.0, "parcel.gw_level_well": "0300101", "parcel.gw_level_aquifer": "Gulf Coast", "parcel.gw_level_same_aquifer": True,
                                             "parcel.gw_quality_well": "0300101", "parcel.gw_quality_well_m": 100.0, "parcel.gw_quality_aquifer": "Gulf Coast", "parcel.gw_quality_same_aquifer": True, "parcel.gw_nitrate_n_mgl": 1.0, "parcel.gw_nitrate_date": "2019-06-01"})
check(_gwl2.count("(GWDB construction record)") == 1 and "bore to 400 ft" in _gwl2, "the same well cited twice gets one construction clause")
_gwc.PATH = _gwc_path; _gwc.reload()
if os.path.exists(_gwc.PATH):
    _gwm = _gwc.meta()
    check(_gwm.get("version") == "gwdb-construction-1" and int(_gwm.get("wells") or 0) >= 40000 and int(_gwm.get("with_open_interval") or 0) >= 30000 and _gwm.get("zip_sha256") and _gwm.get("zip_retrieved"),
          "the committed construction store names its zip, retrieval time and counts")
    _gwd = _gwc.construction("0140301")
    check(_gwd is not None and _gwd.get("open") == [[125, 470, "screen"]] and _gwd.get("blank_to") == 125 and not any(k in _gwd for k in ("owner", "address", "driller")),
          "the committed store carries intervals and no owner or driller fields")
    check(all(all(x[0] <= x[1] for x in w.get("open", [])) for w in list(_gwc._load()["wells"].values())[:5000]), "open intervals are top-before-bottom")

# ---------------------------------------------------------------- groundwater pumpage: TWDB's where-pumped estimates by county, aquifer and category
print("build_gw_pumpage / gwpumpage: CSV parse, county build, the county line with the mapped aquifer's split and history")
import build_gw_pumpage as _bgp                                      # noqa: E402
import gwpumpage as _gp                                               # noqa: E402
_GPC = ("﻿ReportExecutionTime,ReportingYear,County,Aquifer,Municipal,Manufacturing,Mining,SteamElectricPower,Irrigation,Livestock\r\n"
        "9/16/2026 7:01:24 AM,2024,BASTROP,CARRIZO-WILCOX AQUIFER,\"7,454\",\"1,283\",0,0,55,43\r\n"
        "9/16/2026 7:01:24 AM,2024,BASTROP,OTHER AQUIFER,0,0,0,0,0,0\r\n"
        "9/16/2026 7:01:24 AM,2024,BASTROP,SPARTA AQUIFER,52,0,0,0,0,0\r\n"
        "9/16/2026 7:01:24 AM,2024,MCMULLEN,GULF COAST AQUIFER,10,0,\"1,200\",0,0,5\r\n"
        "9/16/2026 7:01:24 AM,2024,DE WITT,GULF COAST AQUIFER,10,0,0,0,0,5\r\n").encode("utf-8")
_gpr = _bgp.parse_csv(_GPC)
check(len(_gpr) == 5 and _gpr[0]["County"] == "BASTROP" and _bgp._num(_gpr[0]["Municipal"]) == 7454 and _bgp._num("-") == 0, "the export's BOM, quoted thousands and dashes parse")
_GPTMP = tempfile.mkdtemp()
_gp_raw0, _gp_man0 = _bgp.RAW, _bgp.MANIFEST
_bgp.RAW = _GPTMP; _bgp.MANIFEST = os.path.join(_GPTMP, "manifest.json")
_GPC2 = _GPC.replace(b"2024", b"2000").replace(b"\"7,454\"", b"\"9,000\"").replace(b"55,43", b"2000,43")
for _y, _b in (("2024", _GPC), ("2000", _GPC2)):
    with open(os.path.join(_GPTMP, f"{_y}.csv"), "wb") as fh:
        fh.write(_b)
_bgp._save_manifest({"report": "r", "page": "p", "years": {"2024": {"sha256": _bgp._sha(_GPC), "fetched": "2026-09-16T12:00Z", "report_executed": "9/16/2026 7:01:24 AM"},
                                                            "2000": {"sha256": _bgp._sha(_GPC2), "fetched": "2026-09-16T12:01Z", "report_executed": "9/16/2026 7:01:24 AM"}}})
_gpout = os.path.join(_GPTMP, "gw_pumpage.json")
_gpm = _bgp.build(_gpout)
with open(_gpout, encoding="utf-8") as fh:
    _gpd = json.load(fh)
check(_gpm["counties"] == 3 and _gpm["years"] == [2000, 2024] and _gpd["counties"]["Bastrop"]["CARRIZO-WILCOX"]["2024"] == [7454, 1283, 0, 0, 55, 43]
      and "OTHER" not in _gpd["counties"]["Bastrop"] and "McMullen" in _gpd["counties"] and "DeWitt" in _gpd["counties"] and _gpm["units"] == "acre-feet per year",
      f"the store keys county → aquifer → year → six categories, drops all-zero rows, and spells McMullen and DeWitt as the boundary file does ({_gpm['counties']}, {list(_gpd['counties'])})")
_bgp.RAW, _bgp.MANIFEST = _gp_raw0, _gp_man0
_gp_path0 = _gp.PATH; _gp.PATH = _gpout; _gp.reload()
check(_gp.aquifer_keys("Carrizo / Trinity") == {"carrizowilcox", "trinity"} and _gp.aquifer_keys("Edwards") == {"edwardsbfz"} and _gp.aquifer_keys("Pecos Valley") == {"pecos"}
      and _gp.aquifer_keys("Edwards-Trinity") == {"edwardstrinityplateau"} and _gp.aquifer_keys("NONE") == set() and _gp.title("EDWARDS-BFZ") == "Edwards-BFZ" and _gp.title("GULF COAST") == "Gulf Coast",
      "the parcel's aquifer spellings meet the report's")
_gpl = _slg.LINES["groundwater_pumpage"]({"parcel.county": "Bastrop", "parcel.major_aquifer": "Carrizo / Trinity"})
check(_gpl == ("groundwater pumpage, Bastrop County: TWDB estimates 2024 pumping at 8,887 acre-ft from 2 aquifers — Carrizo-Wilcox 8,835 acre-ft (municipal 7,454 acre-ft (84%), manufacturing 1,283 acre-ft (15%), the rest 98 acre-ft) [mapped here]; Sparta 52 acre-ft"
              " · the Carrizo-Wilcox row peaked at 12,326 acre-ft in 2000; 2000: 12,326 acre-ft (TWDB water use survey groundwater pumpage estimates 2000–2024, report run 9/16/2026, read " + _gpm["built"] + ")"
              " — TWDB's estimate of where groundwater was pumped in the county that year, refreshed periodically; not where it was used, not a permit, not what remains in the aquifer, and not this parcel's entitlement"),
      f"the county line names the year's total, the aquifers with the mapped one's split, that aquifer's peak and first year, the report run and what it is not: {_gpl}")
_gpl2 = _slg.LINES["groundwater_pumpage"]({"parcel.county": "McMullen County"})
check(_gpl2.startswith("groundwater pumpage, McMullen County: TWDB estimates 2024 pumping at 1,215 acre-ft from 1 aquifer — Gulf Coast 1,215 acre-ft (mining 1,200 acre-ft (99%), the rest 15 acre-ft) (TWDB")
      and "[mapped here]" not in _gpl2,
      f"a county spelled with 'County' is found once and a lone aquifer gets its split without the mapped tag: {_gpl2}")
check(_slg.LINES["groundwater_pumpage"]({"parcel.county": "Nowhere"}) is None and _slg.LINES["groundwater_pumpage"]({}) is None, "no county, no line")
_gp.PATH = _gp_path0; _gp.reload()
if os.path.exists(_gp.PATH):
    _gpmm = _gp.meta()
    check(_gpmm.get("version") == "gw-pumpage-1" and _gpmm.get("counties") == 254 and _gpmm.get("years", [None])[0] == 1980 and _gpmm.get("years", [None])[-1] >= 2024
          and "not this parcel's entitlement" in (_slg.LINES["groundwater_pumpage"]({"parcel.county": "Bastrop", "parcel.major_aquifer": "Carrizo"}) or "")
          and all(all(len(v) == 6 and all(isinstance(x, int) and x >= 0 for x in v) for v in a.values()) for c in list(_gp._load()[0]["counties"].values())[:40] for a in c.values()),
          f"the committed store covers the 254 counties from 1980 with six non-negative integer categories per row ({_gpmm.get('counties')}, {_gpmm.get('years', [None])[:1]}, {_gpmm.get('years', [None])[-1:]})")

# ---------------------------------------------------------------- GWDB lithology: the driller's log at the cited well, verbatim and capped
print("build_gwdb_lithology / gwdbwell.log_clause: intervals in filed order, six shown, the rest counted")
_gwlx = {"meta": {"version": "test"}, "wells": {"0140301": {"county": "Dallam", "aquifer": "Ogallala", "log": [[0, 60, "Top Soil, Caliche and Sand"], [60, 85, "Clay"], [85, 145, "Medium Sand"], [145, 165, "Clay"], [165, 290, "Fine to Medium Hard Sand - Tk"], [290, 300, "Clay"], [300, 400, "Sand"], [400, 470, "Red Bed"]]},
                                                 "0200101": {"county": "Bexar", "aquifer": "Edwards", "log": [[0, 20, "Soil"]]}}}
_gwl_path0 = _gwc.LITHO_PATH
with open(os.path.join(_wtmp, "gwdb_lithology.json"), "w", encoding="utf-8") as fh:
    _jw.dump(_gwlx, fh)
_gwc.LITHO_PATH = os.path.join(_wtmp, "gwdb_lithology.json"); _gwc.reload_litho()
check(_gwc.log("140301") == _gwlx["wells"]["0140301"]["log"] and _gwc.log("9999999") is None and _gwc.log(None) is None, "logs are found by state well number, zero-padded")
check(_gwc.log_clause("0140301") == "; the driller's log at that well: 0–60 ft Top Soil, Caliche and Sand; 60–85 ft Clay; 85–145 ft Medium Sand; 145–165 ft Clay; 165–290 ft Fine to Medium Hard Sand - Tk; 290–300 ft Clay; and 2 more intervals to 470 ft (GWDB lithology record) — one driller's description of one hole, not the aquifer's extent or what lies under this parcel"
      and _gwc.log_clause("0200101", "the well") == "; the driller's log at the well: 0–20 ft Soil (GWDB lithology record) — one driller's description of one hole, not the aquifer's extent or what lies under this parcel"
      and _gwc.log_clause("9999999") == "",
      "the log clause shows six intervals, counts the rest to the log's bottom, and is silent without a record")
_gwc.PATH = os.path.join(_wtmp, "gwdb_construction.json"); _gwc.reload()
_gwll = _slg.LINES["groundwater_evidence"]({"parcel.gw_checked_m": 3218.0, "parcel.gw_evidence": "level", "parcel.gw_level_ft": 210.4, "parcel.gw_level_date": "2025-03-04", "parcel.gw_level_well_m": 900.0, "parcel.gw_level_well": "0140301", "parcel.gw_level_aquifer": "Ogallala", "parcel.gw_level_same_aquifer": True})
check("(GWDB construction record)" in _gwll and "; the driller's log at that well: 0–60 ft Top Soil" in _gwll and _gwll.index("construction record") < _gwll.index("driller's log"),
      "the evidence line puts the driller's log after the construction clause of the measured well")
_gwc.PATH = _gwc_path; _gwc.reload(); _gwc.LITHO_PATH = _gwl_path0; _gwc.reload_litho()
if os.path.exists(_gwc.LITHO_PATH):
    _gwlm = _gwc.litho_meta()
    check(_gwlm.get("version") == "gwdb-lithology-1" and int(_gwlm.get("wells") or 0) >= 7000 and int(_gwlm.get("intervals") or 0) >= 90000 and _gwlm.get("zip_sha256")
          and all(a <= b for w in list(_gwc._load_litho()["wells"].values())[:3000] for a, b, _ in w["log"]) and all(len(d) <= 61 for w in list(_gwc._load_litho()["wells"].values())[:3000] for _, _, d in w["log"]),
          "the committed lithology store names its zip, holds ordered intervals and trimmed descriptions")

# ---------------------------------------------------------------- USGS groundwater levels: USGS-measured sites summarised, TX001 rows left to the GWDB, the nearest-site line
print("build_usgs_gwlevels / usgsgw: state well numbers from names, per-site summaries, the nearest-site line")
import build_usgs_gwlevels as _bug                                   # noqa: E402
import usgsgw as _ug                                                  # noqa: E402
check(_bug.swn_of("YD-58-58-301") == "5858301" and _bug.swn_of("YD-58-50-301 (Lovelady)") == "5850301" and _bug.swn_of("YD-58-58-3011") is None and _bug.swn_of("Well 3") is None and _bug.swn_of(None) is None,
      "a USGS local name carrying a Texas state well number yields the seven digits, with or without a suffix")
_ugs = [{"type": "Feature", "geometry": {"type": "Point", "coordinates": [-97.78, 30.21]}, "properties": {"id": "USGS-301237097464801", "monitoring_location_name": "YD-58-50-301 (Lovelady)", "national_aquifer_code": "S500EDRTRN", "aquifer_code": "218EDRDA", "well_constructed_depth": 388.0}},
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-97.70, 30.30]}, "properties": {"id": "USGS-300000097420001", "monitoring_location_name": "Well 3"}},
        {"type": "Feature", "geometry": None, "properties": {"id": "USGS-nogeom", "monitoring_location_name": "x"}}]
_ugm = [{"properties": {"monitoring_location_id": "USGS-301237097464801", "value": "209.01", "unit_of_measure": "ft", "time": "1949-07-20T12:00:00+00:00", "approval_status": "Approved"}},
        {"properties": {"monitoring_location_id": "USGS-301237097464801", "value": "199.11", "unit_of_measure": "ft", "time": "2026-03-01T12:00:00+00:00", "approval_status": "Approved"}},
        {"properties": {"monitoring_location_id": "USGS-301237097464801", "value": "196.18", "unit_of_measure": "ft", "time": "2026-09-01T12:00:00+00:00", "approval_status": "Provisional"}},
        {"properties": {"monitoring_location_id": "USGS-301237097464801", "value": "n/a", "unit_of_measure": "ft", "time": "2020-01-01T00:00:00+00:00"}},
        {"properties": {"monitoring_location_id": "TX001-301237097464801", "value": "150", "unit_of_measure": "ft", "time": "2020-01-01T00:00:00+00:00"}},
        {"properties": {"monitoring_location_id": "USGS-nogeom", "value": "10", "unit_of_measure": "ft", "time": "2020-01-01T00:00:00+00:00"}}]
_ugsum = _bug.summarise(_ugs, _ugm)
check(len(_ugsum) == 1 and _ugsum[0]["id"] == "USGS-301237097464801" and _ugsum[0]["swn"] == "5850301" and _ugsum[0]["n"] == 3 and _ugsum[0]["first"] == "1949-07-20" and _ugsum[0]["last"] == "2026-09-01"
      and _ugsum[0]["latest_ft"] == 196.18 and _ugsum[0]["approved"] == 2 and _ugsum[0]["medians"] == {"1949": 209.01, "2026": 197.65} and _ugsum[0]["depth_ft"] == 388.0 and _ugsum[0]["aquifer_code"] == "S500EDRTRN",
      f"per-site summaries keep USGS rows with numbers and coordinates, skip TX001 rows, non-numeric values and sites without geometry, and take annual medians: {_ugsum}")
_ug_path0 = _ug.PATH
with open(os.path.join(_wtmp, "usgs_gwlevels.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"version": "test", "latest_reading": "2026-09-01", "built": "2026-09-16"}, "sites": [dict(_ugsum[0], county="Travis", in_gwdb=True),
              {"id": "USGS-2", "name": "Well 3", "swn": None, "lat": 30.215, "lon": -97.79, "aquifer_code": None, "local_aquifer_code": None, "depth_ft": None, "n": 1, "first": "1991-05-17", "last": "1991-05-17", "latest_ft": 42.0, "latest_date": "1991-05-17", "approved": 1, "medians": {"1991": 42.0}, "county": "Travis", "in_gwdb": False}]}, fh)
_ug.PATH = os.path.join(_wtmp, "usgs_gwlevels.json"); _ug.reload()
_ugl = _slg.LINES["usgs_groundwater"]({"location.lat": 30.2105, "location.lon": -97.7812})
_ugl_c = _slg.LINES["usgs_groundwater"]({"location.lat": 30.2105, "location.lon": -97.7812, "parcel.gw_level_well": "5850301"})
check(", the well the groundwater evidence line cites (state well 5850301)," in _ugl_c and "the same hole" not in _ugl_c, "when the GWDB evidence line cites the same state well number, the line says so instead of counting a second witness")
check(_ugl == ("USGS groundwater: the nearest USGS-measured site 128 m away (USGS-301237097464801, the same hole the GWDB store holds as state well 5850301, USGS aquifer code S500EDRTRN, constructed depth 388 ft) has 3 depth-to-water readings 1949–2026, "
               "latest 196 ft below land surface on 2026-09-01; annual medians 1949–2026 (2 years with readings): 209 ft then 198 ft, shallower; 2 such sites within 2 mi (USGS Water Data API, readings through 2026-09-01, read 2026-09-16) — "
               "field readings at a USGS well, not this parcel's water, not today's level, not a yield or a supply"),
      f"the line names the nearest site, its GWDB cross-reference, record, latest reading, median change and the count within 2 mi: {_ugl}")
_ugl2 = _slg.LINES["usgs_groundwater"]({"location.lat": 31.0, "location.lon": -100.0})
check(_ugl2.startswith("USGS groundwater: no USGS-measured groundwater site within 2 mi — the USGS network is sparse and this is not evidence about the water here")
      and _slg.LINES["usgs_groundwater"]({}) is None, "absence is said as absence of a site, never as evidence about the water; no coordinates, no line")
_ug.PATH = _ug_path0; _ug.reload()
if os.path.exists(_ug.PATH):
    _ugmm = _ug.meta()
    check(_ugmm.get("version") == "usgs-gwlevels-1" and _ugmm.get("sites", 0) >= 1 and _ugmm.get("measurements", 0) >= _ugmm.get("sites", 0) and _ugmm.get("latest_reading")
          and all(s.get("lat") is not None and s.get("n", 0) >= 1 and s["first"] <= s["last"] and not s["id"].startswith("TX001") for s in _ug._load()[0]["sites"][:5000]),
          f"the committed store holds USGS-agency sites with coordinates, counts and ordered dates ({_ugmm.get('sites')} sites, {_ugmm.get('counties_fetched')} counties)")

# ---------------------------------------------------------------- Water Quality Portal summaries: what was sampled where and when, never a result
print("build_wqp_stations / wqp: period-of-record CSV summarised per station, the nearest-station clause")
import build_wqp_stations as _bwq                                    # noqa: E402
import wqp as _wq                                                     # noqa: E402
_WQC = ("Provider,MonitoringLocationIdentifier,YearSummarized,CharacteristicType,CharacteristicName,ActivityCount,ResultCount,LastResultSubmittedDate,OrganizationIdentifier,OrganizationFormalName,MonitoringLocationName,MonitoringLocationTypeName,ResolvedMonitoringLocationTypeName,HUCEightDigitCode,MonitoringLocationUrl,CountyName,StateName,MonitoringLocationLatitude,MonitoringLocationLongitude\n"
        "STORET,TCEQMAIN-12302,1973,Physical,\"Temperature, water\",4,4,2025-02-02,TCEQMAIN,Texas Commission on Environmental Quality,LAKE TRAVIS NEAR DAM,Reservoir,\"Lake, Reservoir, Impoundment\",12090205,u,Travis County,Texas,30.392,-97.905\n"
        "STORET,TCEQMAIN-12302,2024,Physical,pH,2,2,2025-02-02,TCEQMAIN,Texas Commission on Environmental Quality,LAKE TRAVIS NEAR DAM,Reservoir,\"Lake, Reservoir, Impoundment\",12090205,u,Travis County,Texas,30.392,-97.905\n"
        "STORET,TCEQMAIN-12302,2019,Nutrient,Nitrate,1,3,2020-01-05,TCEQMAIN,Texas Commission on Environmental Quality,LAKE TRAVIS NEAR DAM,Reservoir,\"Lake, Reservoir, Impoundment\",12090205,u,Travis County,Texas,30.392,-97.905\n"
        "NWIS,USGS-08154700,2001,Physical,Discharge,1,1,2002-03-03,USGS-TX,USGS Texas Water Science Center,Bull Creek at Loop 360,Stream,Stream,12090205,u,Travis County,Texas,30.372,-97.784\n"
        "NWIS,USGS-nocoords,2001,Physical,Discharge,1,1,2002-03-03,USGS-TX,USGS Texas Water Science Center,x,Stream,Stream,12090205,u,Travis County,Texas,,\n")
_wqs = _bwq.summarise(_WQC)
check([x["id"] for x in _wqs] == ["TCEQMAIN-12302", "USGS-08154700"] and _wqs[0]["results"] == 9 and _wqs[0]["first_year"] == 1973 and _wqs[0]["last_year"] == 2024 and _wqs[0]["last_submitted"] == "2025-02-02"
      and _wqs[0]["types"] == {"Physical": {"results": 6, "last_year": 2024, "characteristics": 2}, "Nutrient": {"results": 3, "last_year": 2019, "characteristics": 1}} and _wqs[0]["type"] == "Lake, Reservoir, Impoundment",
      f"per-station summaries sum results, span years, order types by results and drop rows without coordinates: {_wqs}")
_wq_path0 = _wq.PATH
with open(os.path.join(_wtmp, "wqp_stations.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"version": "test", "built": "2026-09-16"}, "stations": [dict(x, county="Travis") for x in _wqs]}, fh)
_wq.PATH = os.path.join(_wtmp, "wqp_stations.json"); _wq.reload()
_wqc = _wq.clause(30.39, -97.90)
check(_wqc == ("; the Water Quality Portal holds 9 results 1973–2024 for the nearest station with results, 0.3 mi away (TCEQMAIN-12302, LAKE TRAVIS NEAR DAM, a lake or reservoir station of TCEQ SWQM): physical 6, nutrients 3 (to 2019); "
               "last result submitted 2025-02-02; 1 such station within 3 mi (Water Quality Portal summaries read 2026-09-16) — what has been sampled there and when, not a result, not a standard and not the water's condition; the rest of the results stay at the portal by station id"),
      f"the clause names the station, its organisation and type, the sampled types with their last years, the submission date and the count within 3 mi: {_wqc}")
check(_wq.clause(31.0, -100.0).startswith("; the Water Quality Portal lists no station with results within 3 mi") and _wq.clause(None, None) == "", "no station is said as no record of sampling; no coordinates, no clause")
_wql = _slg.LINES["water_quality_monitoring"]({"location.lat": 30.39, "location.lon": -97.90, "parcel.county": "Travis"})
check(_wql is not None and "; the Water Quality Portal holds 9 results 1973–2024" in _wql and _wql.startswith("water quality monitoring:"), "the monitoring line carries the portal clause after TCEQ's station inventory")
_wq.PATH = _wq_path0; _wq.reload()
if os.path.exists(_wq.PATH):
    _wqm = _wq.meta()
    check(_wqm.get("version") == "wqp-stations-1" and _wqm.get("stations", 0) >= 1 and _wqm.get("results_on_record", 0) >= _wqm.get("stations", 0) and _wqm.get("latest_submission")
          and all(x.get("lat") is not None and x.get("results", 0) >= 0 and (x.get("first_year") or 0) <= (x.get("last_year") or 0) for x in _wq._load()[0]["stations"][:5000]),
          f"the committed portal store holds stations with coordinates, counts and ordered years ({_wqm.get('stations')} stations, {_wqm.get('counties_fetched')} counties)")

# ---------------------------------------------------------------- flow statistics: USGS day-of-year percentiles, said as a climatology and never as today's flow
print("build_flow_stats / flowstats: rdb parse, per-site summary, the gauge and spring clauses")
import build_flow_stats as _bfs                                      # noqa: E402
import flowstats as _fs                                               # noqa: E402
_FSR = ("# a comment line\nagency_cd\tsite_no\tparameter_cd\tts_id\tloc_web_ds\tmonth_nu\tday_nu\tbegin_yr\tend_yr\tcount_nu\tmax_va_yr\tmax_va\tmin_va_yr\tmin_va\tp05_va\tp10_va\tp50_va\tp90_va\n"
        "5s\t15s\t5s\t10n\t15s\t3n\t3n\t6n\t6n\t8n\t5n\t12s\t5n\t12s\t12s\t12s\t12s\t12s\n"
        "USGS\t08158000\t00060\t1\t\t1\t1\t1899\t2026\t128\t1992\t30200\t1991\t24.0\t68\t106\t357\t900\n"
        "USGS\t08158000\t00060\t1\t\t8\t15\t1899\t2026\t126\t1980\t900\t1956\t0.0\t0\t0\t41\t200\n"
        "USGS\t08158000\t00065\t9\t\t8\t15\t1899\t2026\t126\t1980\t9\t1956\t1\t1\t1\t1\t1\n"
        "USGS\t08168000\t00060\t2\t\t3\t1\t2003\t2026\t24\t2007\t400\t2014\t5.0\t9\t12\t120\t200\n"
        "USGS\t08158000\t00060\t7\t\t5\t1\t1960\t1975\t15\t1965\t50\t1970\t2.0\t3\t4\t9\t20\n")
_fsr = _bfs.rdb(_FSR)
check(len(_fsr) == 5 and _fsr[0]["site_no"] == "08158000" and _fsr[0]["p50_va"] == "357", "the rdb reader drops comments and the format line and keys by the header")
_fss = _bfs.summarise(_fsr)
check(set(_fss) == {"08158000", "08168000"} and _fss["08158000"]["days"] == 2 and _fss["08158000"]["p50_low_cfs"] == 41.0 and _fss["08158000"]["p50_low_when"] == "08-15"
      and _fss["08158000"]["p50_high_cfs"] == 357.0 and _fss["08158000"]["p10_zero_days"] == 1 and _fss["08158000"]["p50_zero_days"] == 0
      and _fss["08158000"]["record_min_cfs"] == 0.0 and _fss["08158000"]["record_min_year"] == 1956 and _fss["08158000"]["from"] == 1899 and _fss["08158000"]["to"] == 2026
      and _fss["08168000"]["years_typical"] == 24 and _fss["08158000"]["series_at_site"] == 2 and _fss["08158000"]["series_kept"] == "1" and _fss["08168000"]["series_at_site"] == 1,
      f"summaries take the lowest and highest day-of-year median with their days, count the zero-percentile days, keep the record minimum with its year, ignore other parameters and keep ONE series per site rather than merging two: {_fss['08158000']}")
_fs_path0 = _fs.PATH
with open(os.path.join(_wtmp, "flow_stats.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"version": "test", "built": "2026-09-16"},
              "sites": {"08158000": dict(_fss["08158000"], kind="stream", name="Colorado Rv at Austin, TX", lat=30.24, lon=-97.69),
                        "08168000": dict(_fss["08168000"], kind="spring", name="Comal Spgs at New Braunfels, TX", lat=29.71, lon=-98.13),
                        "09999999": {"kind": "stream", "name": "no stats", "days": 0, "p50_low_cfs": None}}}, fh)
_fs.PATH = os.path.join(_wtmp, "flow_stats.json"); _fs.reload()
_fsc = _fs.clause("08158000", "the gauge")
check(_fsc == ("; over 1899–2026, 127 years behind a typical day USGS's day-of-year discharge statistics for the gauge say a normal year runs from a median of 41 cfs around August 15 to 357 cfs around January 1; "
               "a dry year's typical day is 53 cfs (the median of the day-by-day tenth percentiles); on 1 day of the year the tenth percentile is zero, so a dry year can leave it dry; "
               "the lowest daily flow on record is no flow (1956) — a climatology over the record, not a forecast, not today's flow and not water available to this parcel"),
      f"the gauge clause reads the normal-year span with its days, the dry-year typical day, the dry days and the record low: {_fsc}")
check(_fs.clause("09999999") == "" and _fs.clause("00000000") == "" and _fs.clause(None) == "", "a site without statistics, or none at all, gets no clause")
_fsg = _slg.LINES["gauge"]({"location.lat": 30.24, "location.lon": -97.69})
check(_fsg is None or "day-of-year discharge statistics" in _fsg or "no active USGS stream gauge" in _fsg, "the gauge line carries the clause when the cited gauge has statistics")
_fs.PATH = _fs_path0; _fs.reload()
if os.path.exists(_fs.PATH):
    _fsm = _fs.meta()
    check(_fsm.get("version") == "flow-stats-1" and _fsm.get("sites", 0) >= 100 and _fsm.get("unit") == "cubic feet per second"
          and all((x.get("p50_low_cfs") is None or x["p50_low_cfs"] <= x["p50_high_cfs"]) and (x.get("p10_zero_days") or 0) <= 366 and (x.get("days") or 0) <= 366 for x in list(_fs._load()["sites"].values())[:2000]),
          f"the committed flow-statistics store holds day-of-year lows at or below highs and sane zero-day counts ({_fsm.get('sites')} sites, {_fsm.get('by_kind')})")

# ---------------------------------------------------------------- Water Quality Portal results: what the samples found, with units on an allowlist and non-detects kept apart
print("build_wqp_results / wqpresults: unit allowlist, non-detects, per-station summary, the results clause")
import build_wqp_results as _bwr                                     # noqa: E402
import wqpresults as _wr                                              # noqa: E402
_WRR = [{"MonitoringLocationIdentifier": "TCEQMAIN-12302", "ActivityStartDate": "1990-05-02", "CharacteristicName": "Chloride", "ResultSampleFractionText": "Dissolved",
         "ResultMeasureValue": "54.0", "ResultMeasure/MeasureUnitCode": "mg/l", "ResultDetectionConditionText": "", "MethodSpecificationName": ""},
        {"MonitoringLocationIdentifier": "TCEQMAIN-12302", "ActivityStartDate": "2019-06-04", "CharacteristicName": "Chloride", "ResultSampleFractionText": "Total",
         "ResultMeasureValue": "62000", "ResultMeasure/MeasureUnitCode": "ug/L", "ResultDetectionConditionText": "", "MethodSpecificationName": ""},
        {"MonitoringLocationIdentifier": "TCEQMAIN-12302", "ActivityStartDate": "2005-01-01", "CharacteristicName": "Chloride", "ResultSampleFractionText": "Total",
         "ResultMeasureValue": "", "ResultMeasure/MeasureUnitCode": "mg/l", "ResultDetectionConditionText": "Not Detected", "MethodSpecificationName": ""},
        {"MonitoringLocationIdentifier": "TCEQMAIN-12302", "ActivityStartDate": "2006-01-01", "CharacteristicName": "Chloride", "ResultSampleFractionText": "Bed Sediment",
         "ResultMeasureValue": "300", "ResultMeasure/MeasureUnitCode": "mg/kg", "ResultDetectionConditionText": "", "MethodSpecificationName": ""},
        {"MonitoringLocationIdentifier": "TCEQMAIN-12302", "ActivityStartDate": "2007-01-01", "CharacteristicName": "Chloride", "ResultSampleFractionText": "Total",
         "ResultMeasureValue": "not a number", "ResultMeasure/MeasureUnitCode": "mg/l", "ResultDetectionConditionText": "", "MethodSpecificationName": ""},
        {"MonitoringLocationIdentifier": "USGS-1", "ActivityStartDate": "2001-01-01", "CharacteristicName": "Chloride", "ResultSampleFractionText": "Dissolved",
         "ResultMeasureValue": "10", "ResultMeasure/MeasureUnitCode": "mg/l", "ResultDetectionConditionText": "", "MethodSpecificationName": ""}]
_wrs, _wrc = _bwr.summarise(_WRR, "Chloride")
check(_wrc == {"rows": 6, "kept": 3, "censored": 1, "dropped_unit": 1, "dropped_basis": 0, "dropped_value": 1, "stations": 2}
      and _wrs["TCEQMAIN-12302"]["n"] == 2 and _wrs["TCEQMAIN-12302"]["censored"] == 1 and _wrs["TCEQMAIN-12302"]["latest"] == 62.0
      and _wrs["TCEQMAIN-12302"]["latest_date"] == "2019-06-04" and _wrs["TCEQMAIN-12302"]["latest_fraction"] == "Total" and _wrs["TCEQMAIN-12302"]["unit"] == "mg/L"
      and _wrs["TCEQMAIN-12302"]["median"] == 58.0 and _wrs["TCEQMAIN-12302"]["first"] == "1990-05-02",
      f"micrograms convert to milligrams, a non-detect is counted and never valued, a per-mass row and an unreadable value are dropped and counted: {_wrc}")
check(_bwr.summarise([dict(_WRR[0], CharacteristicName="Nitrate", **{"ResultMeasure/MeasureUnitCode": "mg/l as NO3"})], "Nitrate")[1]["dropped_unit"] == 1
      and _bwr.summarise([dict(_WRR[0], CharacteristicName="Nitrate", MethodSpecificationName="", **{"ResultMeasure/MeasureUnitCode": "mg/L"})], "Nitrate")[1]["dropped_basis"] == 1
      and _bwr.summarise([dict(_WRR[0], CharacteristicName="Nitrate", MethodSpecificationName="as N", **{"ResultMeasure/MeasureUnitCode": "mg/L"})], "Nitrate")[1]["kept"] == 1
      and _bwr.summarise([dict(_WRR[0], CharacteristicName="Nitrate", MethodSpecificationName="", **{"ResultMeasure/MeasureUnitCode": "mg/l as N"})], "Nitrate")[1]["kept"] == 1,
      "nitrate is kept only where a basis says as nitrogen: the nitrate-ion row and the row with no basis stated are both left out, in the unit and in the method specification alike")
check(_bwr.norm_unit("uS/cm @25C") == "us/cm" and _bwr.norm_unit(" MG/L ") == "mg/l" and _bwr.norm_unit("mg/L as N") == "mg/l as n"
      and _bwr.summarise([dict(_WRR[0], CharacteristicName="Total dissolved solids", **{"ResultMeasureValue": "2", "ResultMeasure/MeasureUnitCode": "tons/ac ft"})], "Total dissolved solids")[0]["TCEQMAIN-12302"]["latest"] == 1471.0
      and _bwr.summarise([dict(_WRR[0], CharacteristicName="Total dissolved solids", **{"ResultMeasureValue": "2", "ResultMeasure/MeasureUnitCode": "tons/day"})], "Total dissolved solids")[1]["dropped_unit"] == 1,
      "a reference temperature is read off the unit, a ton per acre-foot converts to 735.5 mg/L, and a ton per day is a load and is dropped")
_wr_path0 = _wr.PATH
with open(os.path.join(_wtmp, "wqp_results.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"version": "test", "built": "2026-09-16"},
              "stations": {"TCEQMAIN-12302": {"Chloride": _wrs["TCEQMAIN-12302"],
                                              "Total dissolved solids": {"n": 84, "censored": 0, "unit": "mg/L", "first": "1969-03-01", "last": "2019-06-04",
                                                                          "latest": 412.0, "latest_date": "2019-06-04", "latest_fraction": "Dissolved", "median": 388.0, "min": 120.0, "max": 900.0},
                                              "Arsenic": {"n": 0, "censored": 6, "unit": "ug/L"}},
                           "TCEQMAIN-nodata": {"Arsenic": {"n": 0, "censored": 3, "unit": "ug/L"}}}}, fh)
_wr.PATH = os.path.join(_wtmp, "wqp_results.json"); _wr.reload()
_wrl = _wr.clause("TCEQMAIN-12302")
check(_wrl == ("; samples there found TDS 412 mg/L on 2019-06-04 (Dissolved; 84 results 1969–2019, median 388) · chloride 62 mg/L on 2019-06-04 (Total; 2 results 1990–2019, median 58, 1 non-detect) "
               "(Water Quality Portal results, read 2026-09-16) — what one sample found on one day at that station, not the water's condition today, not a standard (no drinking-water limit applies to raw surface water) and not this parcel's water"),
      f"the results clause names the latest value with its fraction and date, the count, span, median and non-detects: {_wrl}")
check(_wr.clause("TCEQMAIN-nodata").startswith("; every result there for arsenic was reported as a non-detect, which is a reporting limit, not a zero")
      and _wr.clause("nope") == "" and _wr.clause(None) == "", "a station with only non-detects says so; an unknown station gets nothing")
_wq_path1 = _wq.PATH
with open(os.path.join(_wtmp, "wqp_stations2.json"), "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"version": "test", "built": "2026-09-16"},
              "stations": [{"id": "TCEQMAIN-12302", "org": "TCEQMAIN", "name": "LAKE TRAVIS NEAR DAM", "type": "Lake, Reservoir, Impoundment", "lat": 30.392, "lon": -97.905,
                            "results": 9, "first_year": 1973, "last_year": 2024, "last_submitted": "2025-02-02", "types": {"Physical": {"results": 6, "last_year": 2024, "characteristics": 2}}, "county": "Travis"}]}, fh)
_wq.PATH = os.path.join(_wtmp, "wqp_stations2.json"); _wq.reload()
_wql2 = _slg.LINES["water_quality_monitoring"]({"location.lat": 30.39, "location.lon": -97.90, "parcel.county": "Travis"})
check("; samples there found TDS 412 mg/L" in _wql2 and "what has been sampled there and when and what the screened characteristics found" in _wql2,
      f"the monitoring line carries the station's sampling record and then what those samples found: {(_wql2 or '')[-260:]}")
_wq.PATH = _wq_path1; _wq.reload(); _wr.PATH = _wr_path0; _wr.reload()
if os.path.exists(_wr.PATH):
    _wrm = _wr.meta()
    check(_wrm.get("version") == "wqp-results-1" and _wrm.get("stations", 0) >= 1000 and _wrm.get("results_kept", 0) >= 1000
          and all(all((v.get("min") is None or v["min"] <= v["median"] <= v["max"]) and v.get("n", 0) >= 0 for v in st.values()) for st in list(_wr._load()["stations"].values())[:3000]),
          f"the committed results store keeps min ≤ median ≤ max at every station ({_wrm.get('stations')} stations, {_wrm.get('results_kept')} results)")

# ---------------------------------------------------------------- water use by source: groundwater, surface water and reuse, reconciled against the report's own state totals
print("build_water_use_sources / wateruse.source_clause: the split parsed, the county line's clause, the state footer used only to reconcile")
import build_water_use_sources as _bws                               # noqa: E402
_WSC = ("RWP27DraftDataTimestamp,Year,CountyName,Population,Municipal,Manufacturing,Mining,Power,Irrigation,LiveStock,"
        "Muni_GW,Muni_SW,Muni_RU,MFG_Gw,MFG_SW,MFG_RU,Mining_GW,Mining_SW,Mining_RU,Power_GW,Power_SW,Power_RU,Irrig_GW,Irrig_SW,Irrig_RU,Livestock_GW,Livestock_SW,Livestock_RU,"
        "Year1,Population1,Municipal1,Manufacturing1,Mining1,Power1,Irrigation1,LiveStock1\r\n"
        "run stamp,2024,BASTROP,\"114,931\",\"10,000\",0,0,\"2,000\",500,100,"
        "\"8,000\",\"2,000\",0,0,0,0,0,0,0,0,\"1,500\",500,400,100,0,100,0,0,"
        "2024,\"31,290,831\",\"10,010\",0,0,\"2,000\",500,110\r\n"
        "run stamp,2024,DE WITT,\"20,000\",10,0,0,0,0,10,"
        "10,0,0,0,0,0,0,0,0,0,0,0,0,0,0,10,0,0,"
        "2024,\"31,290,831\",\"10,010\",0,0,\"2,000\",500,110\r\n").encode("utf-8")
_wsr = _bws.parse_csv(_WSC)
check(len(_wsr) == 2 and _wsr[0]["CountyName"] == "BASTROP" and _bws._num(_wsr[0]["Population"]) == 114931 and _bws._num("") == 0, "the report's quoted thousands and blanks parse")
_WSTMP = tempfile.mkdtemp()
_ws_raw0, _ws_man0, _ws_out0 = _bws.RAW, _bws.MANIFEST, _bws.OUT
_bws.RAW = _WSTMP; _bws.MANIFEST = os.path.join(_WSTMP, "manifest.json")
with open(os.path.join(_WSTMP, "2024.csv"), "wb") as fh:
    fh.write(_WSC)
_bws._save_manifest({"report": "r", "page": "p", "years": {"2024": {"sha256": _bws._sha(_WSC), "fetched": "2026-09-16T14:00Z", "report_stamp": "run stamp"}}})
_wsm = _bws.build(os.path.join(_WSTMP, "water_use_sources.json"))
with open(os.path.join(_WSTMP, "water_use_sources.json"), encoding="utf-8") as fh:
    _wsd = _jw.load(fh)
check(_wsm["counties"] == 2 and "DeWitt" in _wsd["counties"] and _wsd["counties"]["Bastrop"]["2024"]["municipal"] == [10000, 8000, 2000, 0]
      and _wsd["counties"]["Bastrop"]["2024"]["steam-electric"] == [2000, 0, 1500, 500] and _wsd["counties"]["Bastrop"]["2024"]["population"] == 114931
      and "mining" not in _wsd["counties"]["Bastrop"]["2024"] and "manufacturing" not in _wsd["counties"]["Bastrop"]["2024"],
      f"the split is kept per category as [total, groundwater, surface water, reuse], an all-zero category is dropped, and county spellings meet the boundary file's: {_wsd['counties']['Bastrop']['2024']}")
check(_wsm["reconciliation"]["years_off"] == "none — every year and category reconciles exactly" and _wsm["reconciliation"]["population"]["2024"] == 114931 + 20000 - 31290831,
      f"the state footer is read only to reconcile — the counties sum to it exactly, and the population difference is reported rather than hidden: {_wsm['reconciliation']['years_off']}")
_bws.RAW, _bws.MANIFEST, _bws.OUT = _ws_raw0, _ws_man0, _ws_out0
_wu_src0 = _wu.SOURCES_PATH
_wu.SOURCES_PATH = os.path.join(_WSTMP, "water_use_sources.json"); _wu.reload_sources()
_wsc = _wu.source_clause("bastrop county")
check(_wsc == ("; in 2024 that water came 67% groundwater, 29% surface water, 4% reuse (500 acre-ft) — municipal mostly groundwater; steam-electric mostly surface water; "
               "the survey counted 114,931 people in the county (TWDB water use survey county report with reuse) — where the water came from, not a permit, and reuse is water used "
               "again after treatment, not a new supply"),
      f"the clause gives the county's split, names which categories lean where, and says reuse is not a new supply: {_wsc}")
check(_wu.source_clause("Nowhere") == "" and _wu.source_clause(None) == "", "a county with no source record gets no clause")
_wu.SOURCES_PATH = _wu_src0; _wu.reload_sources()
if os.path.exists(_wu.SOURCES_PATH):
    _wsmm = _wu.sources_meta()
    check(_wsmm.get("version") == "water-use-sources-1" and _wsmm.get("counties") == 254 and _wsmm.get("years", [None])[0] == 2000
          and _wsmm.get("reconciliation", {}).get("years_off") == "none — every year and category reconciles exactly"
          and "reuse" in (_wu.source_clause("Lubbock") or "") and "not a new supply" in (_wu.source_clause("Harris") or ""),
          f"the committed source store covers 254 counties from 2000 and reconciles against the state's own totals ({_wsmm.get('counties')}, {_wsmm.get('years', [None])[:1]})")

# ---------------------------------------------------------------- subsidence: the regulatory area is a rule, the monument's rate is a measurement, the area total is neither
print("build_subsidence / subsidence.line: area containment over multi-ring polygons, the nearest monument, the area's reported use, and what the line refuses to say")
import build_subsidence as _bsu                                      # noqa: E402
import subsidence as _sub                                            # noqa: E402

# Two squares that share no ground, the first published in two separate
# parts the way Area 1 is, so even-odd casting over the parts is exercised.
_SUB_FIX = {
    "meta": {"version": "test", "built": "2026-09-16",
             "units": {"rate_cm_yr": "centimetres per year, 2021-2025, referenced to GOM25"},
             "counts": {"areas": 2, "stations": 3}},
    "areas": [
        {"key": "hgsd-1", "district": "Harris-Galveston Subsidence District", "district_short": "HGSD",
         "area": "Area 1", "layer": "t/0", "vertices": 8, "bbox": [-95.0, 29.0, -94.0, 29.6],
         "rings": [[[-95.0, 29.0], [-94.5, 29.0], [-94.5, 29.2], [-95.0, 29.2]],
                   [[-94.4, 29.4], [-94.0, 29.4], [-94.0, 29.6], [-94.4, 29.6]]]},
        {"key": "fbsd-a", "district": "Fort Bend Subsidence District", "district_short": "FBSD",
         "area": "Area A", "layer": "t/1", "vertices": 4, "bbox": [-96.0, 29.0, -95.6, 29.4],
         "rings": [[[-96.0, 29.0], [-95.6, 29.0], [-95.6, 29.4], [-96.0, 29.4]]]},
    ],
    "stations": [
        {"name": "AAAA", "lat": 29.10, "lon": -94.75, "start_year": 2000.0, "end_year": 2026.0, "years": 26.0,
         "total_displacement_cm": -30.0, "rate_cm_yr": 1.20, "rate_class": "C", "operator": "Test District",
         "plot_url": "https://example.invalid/a.png"},
        {"name": "BBBB", "lat": 29.50, "lon": -94.20, "start_year": 2010.0, "end_year": 2026.0, "years": 16.0,
         "total_displacement_cm": 2.0, "rate_cm_yr": -0.30, "rate_class": "E", "operator": "Test University",
         "plot_url": None},
        {"name": "CCCC", "lat": 31.00, "lon": -97.00, "start_year": 2015.0, "end_year": 2026.0, "years": 11.0,
         "total_displacement_cm": -5.0, "rate_cm_yr": 0.40, "rate_class": "E", "operator": "Test DOT",
         "plot_url": None},
    ],
    "groundwater_use_mgd": {"Area 1": {"1976": 155.92, "2024": 30.10, "2025": 27.90}},
}
_SUBTMP = tempfile.mkdtemp()
_sub_path0 = _sub.PATH
_sub.PATH = os.path.join(_SUBTMP, "subsidence.json")
with open(_sub.PATH, "w", encoding="utf-8") as fh:
    _jw.dump(_SUB_FIX, fh)
_sub.reload()

# containment, including the second part of a two-part area
check((_sub.area_at(29.1, -94.75) or {}).get("key") == "hgsd-1" and (_sub.area_at(29.5, -94.2) or {}).get("key") == "hgsd-1"
      and (_sub.area_at(29.2, -95.8) or {}).get("key") == "fbsd-a",
      "a point in either published part of a multi-part area resolves to that area, and the other district's area to its own")
check(_sub.area_at(29.3, -94.7) is None and _sub.area_at(31.0, -97.0) is None and _sub.area_at(None, -94.7) is None,
      "ground between the parts, ground far outside, and a missing coordinate all resolve to no area — the gap is not filled in")

# just outside a mapped edge: the distance is reported, the area is not assigned
_sube = _sub.edge_distance(29.21, -94.75)
check(_sube is not None and _sube[0]["key"] == "hgsd-1" and 1000 < _sube[1] < 1300,
      f"a centroid 0.01 degrees north of the mapped edge is measured against it, not placed inside it: {_sube and round(_sube[1])} m")
check(_sub.edge_distance(29.4, -94.7) is None, "a point well clear of every mapped edge gets no edge reading at all")

# the nearest monument, and the radius holding
_subn = _sub.nearest_station(29.11, -94.75)
check(_subn is not None and _subn[0]["name"] == "AAAA" and _subn[1] < 1500, "the nearest monument is the nearest monument, with its distance")
check(_sub.nearest_station(29.11, -94.75, 100.0) is None, "a monument outside the radius is not reported as if it were inside it")

# the area's own reported withdrawal: the latest year, never a total of years
check(_sub.use_latest("Area 1") == (2025, 27.9) and _sub.use_latest("Area A") is None and _sub.use_latest(None) is None,
      "the latest reported year is used; an area the district publishes no series for gets nothing rather than a zero")

# inside an area: the rule, the area total and the monument, each labelled
_subl = _sub.line(29.1, -94.75)
check("HGSD Area 1" in _subl and "regulates groundwater withdrawal here" in _subl
      and "says nothing about whether this tract is sinking" in _subl,
      f"inside an area the line names the rule and refuses the inference that the tract is sinking: {_subl[:120]}")
check("27.9 MGD" in _subl and "across the whole of Area 1 in 2025" in _subl and "never this tract's supply or entitlement" in _subl,
      "the area's reported withdrawal is given as an area total and explicitly not as the tract's supply")
check("GNSS station AAAA" in _subl and "1.20 cm/yr, moving downward on the reading below" in _subl
      and "30.0 cm of vertical movement across 26.0 years" in _subl
      and "not this parcel's settlement" in _subl and "not a forecast" in _subl,
      f"the monument's rate is given as that monument's movement over a stated window: {_subl[-300:]}")
check("cm/yr" in _subl and "GOM25" in _subl, "the rate carries its unit and its reference frame")

# a rising monument is not reported as sinking
_subl2 = _sub.line(29.5, -94.2)
check("0.30 cm/yr, moving upward on the reading below" in _subl2
      and "does not document its sign convention" in _subl2
      and "read from the field's own name and not from a statement by the district" in _subl2,
      f"a negative rate keeps its magnitude and its direction is attributed to the reading, not to the district: "
      f"{_subl2[-260:]}")

# outside every area but near a mapped edge
_subl3 = _sub.line(29.21, -94.75)
check("falls in no published regulatory area" in _subl3 and "outside the mapped edge of HGSD Area 1" in _subl3
      and "ask the district" in _subl3 and "regulates groundwater withdrawal here" not in _subl3,
      f"just outside the boundary the line reports the distance and sends the question to the district instead of assigning an area: {_subl3[:200]}")

# far outside the districts, but a monument is near
_subl4 = _sub.line(31.0, -97.0)
check("falls in no published regulatory area" in _subl4 and "GNSS station CCCC" in _subl4
      and "no district permit rule on withdrawal follows from this layer" in _subl4,
      f"beyond the districts the monument still speaks, and the line says plainly that no permit rule follows: {_subl4[:150]}")
check(_sub.line(35.0, -101.0) is None, "with neither an area nor a monument near, the line says nothing rather than saying nothing is there")

# the county is context, never an assignment: it can name the district that
# covers the county, and it cannot put the centroid inside an area.
check(_sub.line(29.21, -94.75, "Galveston") == _subl3, "the fixture publishes no county coverage, so a county name adds nothing it cannot back")
_subm_c0 = _sub._load()[0].get("county_coverage")
_sub._load()[0]["county_coverage"] = {"Galveston": {"districts": {"HGSD": "Harris-Galveston Subsidence District"}}}
check(_sub.district_for_county("Galveston") == ("HGSD", "Harris-Galveston Subsidence District")
      and _sub.district_for_county("Galveston County") == ("HGSD", "Harris-Galveston Subsidence District")
      and _sub.district_for_county("Harris") is None and _sub.district_for_county(None) is None,
      "a county is matched to its district only where the build measured that district's areas covering it")
_subl5 = _sub.line(29.21, -94.75, "Galveston")
check("the tract's county (Galveston) is one the Harris-Galveston Subsidence District covers" in _subl5
      and "does not settle which area, if any, governs a well here" in _subl5
      and "regulates groundwater withdrawal here" not in _subl5,
      f"the county names the district without putting the centroid in an area: {_subl5[:220]}")
check((_sub.area_at(29.21, -94.75) or {}) == {}, "and the county has not changed what the polygon says")
if _subm_c0 is None:
    _sub._load()[0].pop("county_coverage", None)
else:
    _sub._load()[0]["county_coverage"] = _subm_c0

# the build's own measured checks, run over the fixture's own stations
_subsign = _bsu.check_sign(_SUB_FIX["stations"])
check(_subsign["documented_by_the_agency"] is False,
      "the store records outright that the agency does not document the sign convention")
check(_subsign["opposite_sign"] == 3 and _subsign["same_sign"] == 0
      and _subsign["reading"].startswith("UNRESOLVED"),
      f"three monuments all disagreeing is still too thin to claim a reading, and the store says UNRESOLVED rather "
      f"than generalising from them: {_subsign['reading'][:110]}")
_subsign_many = _bsu.check_sign([{"total_displacement_cm": -30.0, "rate_cm_yr": 1.0}] * 30)
check("SIGN CONVENTION ITSELF IS NOT DOCUMENTED" in _subsign_many["reading"]
      and "internal evidence only" in _subsign_many["reading"],
      "and with enough monuments the reading is stated as internal evidence, never as the agency's own word")
check(_bsu.check_sign([{"total_displacement_cm": -0.2, "rate_cm_yr": 0.02}])["reading"].startswith("UNRESOLVED"),
      "movement too small to carry a sign leaves the convention unresolved rather than guessed")
_subcls = _bsu.check_classes(_SUB_FIX["stations"])
check(_subcls["documented_by_the_agency"] is False
      and "does not document" in _subcls["reading"],
      f"and the letter classes record that the service does not document them: {_subcls['reading'][:110]}")
# Geometry is decided by geometry, not by a sampled grid: a 210 x 180 m hole
# sits inside Area 1 and a 0.005-degree grid never landed in it.
_subring = _bsu.check_rings(_SUB_FIX["areas"])
check(_subring["hgsd-1"]["rings"] == 2 and not _subring["hgsd-1"]["ring_pairs_whose_edges_cross"]
      and "every nested ring winds against its parent" in _subring["reading"],
      f"two separate parts are proved separate by edge-crossing and containment tests: {_subring['hgsd-1']}")
# a ring nested inside a parent it winds WITH would break even-odd casting
_SUB_BAD = [{"key": "x", "bbox": [0, 0, 10, 10],
             "rings": [[[0, 0], [10, 0], [10, 10], [0, 10]],
                       [[2, 2], [8, 2], [8, 8], [2, 8]]]}]
_bad = _bsu.check_rings(_SUB_BAD)
check(_bad["x"]["rings_nested_in_another"] and "winds against its parent" not in _bad["reading"],
      f"a ring nested inside a parent it winds with is caught and named as breaking the lookup: {_bad['reading'][:110]}")
_SUB_HOLE = [{"key": "y", "bbox": [0, 0, 10, 10],
              "rings": [[[0, 0], [10, 0], [10, 10], [0, 10]],
                        [[2, 2], [2, 8], [8, 8], [8, 2]]]}]
_hole = _bsu.check_rings(_SUB_HOLE)
check(_hole["y"]["holes"] == [[1, 0]] and "are holes" in _hole["reading"],
      f"and a counter-winding nested ring is named as the hole it is: {_hole['y']['holes']}")
_subov = _bsu.check_overlap(_SUB_FIX["areas"])
check(not _subov["overlapping_pairs"] and "do not meet at all" in _subov["reading"].replace("no two regulatory areas meet at all", "do not meet at all"),
      f"areas that do not touch are reported as not touching: {_subov['reading'][:90]}")
check(_bsu._edge_m(0.0, 0.0, {"rings": [[[0.0, 0.0], [0.001, 0.0], [0.001, 0.001], [0.0, 0.001]]]}) == 0.0,
      "a point on an edge is zero metres from it")
_em = _bsu._edge_m(0.0005, 0.0005, {"rings": [[[0.0, 0.0], [0.001, 0.0], [0.001, 0.001], [0.0, 0.001]]]})
check(50 < _em < 60, f"and a point in the middle of a ~111 m square is about 55 m from the nearest edge ({_em:.0f} m)")

_sub.PATH = _sub_path0
_sub.reload()
if os.path.exists(_sub.PATH):
    with open(_sub.PATH, encoding="utf-8") as fh:
        _subd = _jw.load(fh)
    _subm = _subd["meta"]
    check(len(_subd["areas"]) == 5 and {a["key"] for a in _subd["areas"]} == {"hgsd-1", "hgsd-2", "hgsd-3", "fbsd-a", "fbsd-b"},
          f"the committed store holds the five published regulatory areas: {sorted(a['key'] for a in _subd['areas'])}")
    check(not any(v["ring_pairs_whose_edges_cross"] for k, v in _subm["ring_check"].items() if k != "reading")
          and "every nested ring winds against its parent" in _subm["ring_check"]["reading"],
          "the committed store proves by geometry that no rings cross and every nested ring is a hole")
    check(any(v.get("holes") for k, v in _subm["ring_check"].items() if k != "reading"),
          "and it records the hole a sampled grid never found")
    _subov2 = _subm["overlap_check"]
    check(_subov2["deepest_overlap_metres"] <= _subov2["shared_boundary_tolerance_m"]
          and "SHARED BOUNDARY, not an overlapping region" in _subov2["reading"],
          f"the areas' apparent overlaps are measured as shared boundaries, deepest "
          f"{_subov2['deepest_overlap_metres']} m")
    check(_subm["sign_check"]["documented_by_the_agency"] is False
          and _subm["class_check"]["documented_by_the_agency"] is False
          and len(_subm["documentation_gaps"]) >= 3,
          "and the store names what the agency does not document rather than papering over it")
    _subst = _subd["stations"]
    check(all(s.get("lat") is not None and s.get("lon") is not None and s.get("rate_cm_yr") is not None for s in _subst),
          "every kept monument has a coordinate and a rate — rows missing either were dropped, not defaulted")
    check(all(25.0 < s["lat"] < 34.0 and -107.0 < s["lon"] < -93.0 for s in _subst),
          "every monument sits in Texas")
    check(all(abs(s["rate_cm_yr"]) < 20.0 for s in _subst) and all((s.get("years") or 1) > 0 for s in _subst),
          "no monument carries an impossible rate or a non-positive record length")
    check(len({s["name"] for s in _subst}) == len(_subst), "no monument is counted twice")
    _subu = _subd["groundwater_use_mgd"]
    check(len(_subu) == 3 and all(len(v) > 40 for v in _subu.values())
          and all(float(y) > 1900 and v >= 0 for rows in _subu.values() for y, v in rows.items()),
          f"each HGSD area carries a long reported-use series with plausible years and no negative volumes: "
          f"{ {k: len(v) for k, v in _subu.items()} }")
    for _suba in _subd["areas"]:
        check(_suba["vertices"] == sum(len(r) for r in _suba["rings"]) and len(_suba["bbox"]) == 4
              and _suba["bbox"][0] < _suba["bbox"][2] and _suba["bbox"][1] < _suba["bbox"][3],
              f"{_suba['key']}: the stored vertex count and bounding box match the rings they describe")

# ---------------------------------------------------------------- well tests: the number is only as good as the kind of test behind it
print("build_gwdb_welltest / gwdbtest: the test type kept, the reported form kept apart, specific capacity only where it means something")
import build_gwdb_welltest as _bwt                                   # noqa: E402
import gwdbtest as _wt                                              # noqa: E402

# the Yield column is free text; only unambiguous spellings are read
check([_bwt._yield(v) for v in ("500", "7,500", ".5")] == [(500.0, "number", None, None), (7500.0, "number", None, None), (0.5, "number", None, None)],
      "a plain number, a thousands separator and a leading-dot decimal are all read as exact yields")
check(_bwt._yield("30+") == (30.0, "at least", None, None) and _bwt._yield("170+-") == (170.0, "approximate", None, None)
      and _bwt._yield("~10") == (10.0, "approximate", None, None),
      "an at-least and an approximate keep their own form rather than passing as measured values")
check(_bwt._yield("15-20") == (None, "range", 15.0, 20.0),
      "a band is kept as a band — it is never averaged into a midpoint")
check(all(_bwt._yield(v) == (None, "", None, None) for v in ("1/2", "30/50", "CAVE", "?", "N/A", "APP 100", "", "0")),
      "a fraction, a slash, a word, a bare question mark and a zero are refused rather than guessed at")

# a two-digit year is refused rather than given a century
check(_bwt._date({"WellTestDate": "2006-06-13"})[0] == "2006-06-13", "the date column is used when it is a date")
check(_bwt._date({"WellTestYear": "72", "WellTestMonth": "3", "WellTestDay": "1"}) == (None, "year out of range"),
      "a two-digit year is refused — no century is invented for it")
check(_bwt._date({"WellTestYear": "1968", "WellTestMonth": "0", "WellTestDay": "0"})[0] == "1968",
      "a year without a month or day is kept as a year rather than dropped or given a January the first")
check(_bwt._date({"WellTestYear": "1968", "WellTestMonth": "2", "WellTestDay": "31"})[1].startswith("day out of range"),
      "an impossible day is reported and the year kept, not silently rolled into March")

# quartiles over a known series
check(_bwt._quartiles([10, 20, 30, 40, 50]) == {"n": 5, "min": 10.0, "p25": 20.0, "p50": 30.0, "p75": 40.0, "max": 50.0},
      "the county quartiles are the quartiles")

_WT_FIX = {
    "meta": {"version": "test", "built": "2026-09-16", "gwdb_vintage": "2026-09-15",
             "counts": {"tests": 5, "wells": 3}},
    "wells": {
        "AAA": [{"type": "Pump", "date": "2006-06-13", "form": "number", "gpm": 150.0,
                 "drawdown_ft": 41.0, "hours": 24.0, "specific_capacity_gpm_ft": 3.659},
                {"type": "Pump", "date": "2010-01-02", "form": "number", "gpm": 120.0,
                 "drawdown_ft": 40.0, "hours": 24.0, "specific_capacity_gpm_ft": 3.0}],
        "BBB": [{"type": "Bailer", "date": "2010-03-09", "form": "at least", "gpm": 30.0, "hours": 1.5}],
        "CCC": [{"type": "Estimated", "date": "1967-04-20", "form": "range", "gpm_low": 2.0, "gpm_high": 3.0}],
    },
    "well_county": {"AAA": "Collingsworth", "BBB": "Dallam", "CCC": "Hardeman"},
    "counties": {"Anderson": {"Carrizo-Wilcox": {"n": 22, "min": 75.0, "p25": 107.5, "p50": 154.0, "p75": 272.5, "max": 725.0},
                              "Queen City": {"n": 6, "min": 10.0, "p25": 12.0, "p50": 20.0, "p75": 30.0, "max": 44.0}}},
    "fingerprints": {"2010-03-09|30.0||1.5": "Bailer", "2006-06-13|150.0|41.0|24.0": "Pump"},
}
_WTTMP = tempfile.mkdtemp()
_wt_path0 = _wt.PATH
_wt.PATH = os.path.join(_WTTMP, "gwdb_welltest.json")
with open(_wt.PATH, "w", encoding="utf-8") as fh:
    _jw.dump(_WT_FIX, fh)
_wt.reload()

_wtc = _wt.clause("AAA", "that well")
check("that well has 2 recorded tests" in _wtc and "120 gpm (2010)" in _wtc and "150 gpm (2006)" in _wtc
      and _wtc.index("120 gpm") < _wtc.index("150 gpm"),
      f"every test at the well is given, newest first: {_wtc[:160]}")
check("3.00 gpm per foot of drawdown at that one test" in _wtc and "recorded as Pump" in _wtc,
      "a pump test carries its specific capacity, named as a single test's ratio")
check("not a sustained rate and not what a new well would make" in _wtc,
      "and the clause refuses the inference the number invites")

_wtb = _wt.clause("BBB", "that well")
check("at least 30 gpm" in _wtb and "recorded as Bailer, a figure taken by bailing the hole, not a pumping test" in _wtb
      and "gpm per foot" not in _wtb,
      f"a bailed figure is named as one, keeps its at-least, and gets no specific capacity: {_wtb[:170]}")
_wtcc = _wt.clause("CCC", "that well")
check("2–3 gpm (reported as a band)" in _wtcc and "recorded as Estimated, an estimate, not a measurement" in _wtcc,
      f"a band stays a band and an estimate is named as an estimate: {_wtcc[:170]}")
check(_wt.clause("ZZZ") == "" and _wt.clause(None) == "", "a well with no test on record gets no clause at all")
check(_wt.county_of("AAA") == "Collingsworth" and _wt.county_of("ZZZ") is None, "a tested well's county comes from the source")

# matching a stamped yield back to its own row
check(_wt.type_of("2010-03-09", 30.0, None, 1.5) == "Bailer" and _wt.type_of("2006-06-13", 150.0, 41.0, 24.0) == "Pump",
      "the four values another pass stamps pin the test type in the source")
check(_wt.type_of("2010-03-09", 30.0, None, None) is None and _wt.type_of("1999-01-01", 30.0, None, 1.5) is None,
      "a value that differs anywhere does not match — the type is left unsaid rather than approximated")
check(_wt.stamped_clause(None).endswith("the kind of test is left unsaid"),
      "and the line says so outright instead of implying a pump test")
check(_wt.stamped_clause("Pump") == " — recorded as a Pump test"
      and "an estimate, not a measurement" in _wt.stamped_clause("Estimated"),
      "the stamped type is named, and a non-pump type says what it is")

# the county fallback picks by aquifer, then by weight of evidence
check("22 recorded Pump tests in the Carrizo-Wilcox" in _wt.county_clause("Anderson")
      and "6 recorded Pump tests in the Queen City" in _wt.county_clause("Anderson", "Queen City")
      and "22 recorded Pump tests" in _wt.county_clause("Anderson County", "an aquifer with no tests"),
      "the named aquifer is used where the county has it, otherwise the best-evidenced one, and 'County' in the name does not break the match")
check("not a yield this tract would get" in _wt.county_clause("Anderson")
      and "not the aquifer's capacity" in _wt.county_clause("Anderson"),
      "the distribution refuses to be read as this tract's yield")
check(_wt.county_clause("Nowhere") == "" and _wt.county_clause(None) == "", "a county with no distribution gets no clause")

_wt.PATH = _wt_path0
_wt.reload()

# the formatter that renders every groundwater number
import sitelines as _slgw                                            # noqa: E402
check([_slgw._gw_num(v, 0) for v in (30.0, 40.0, 0.0, 70.0, 100.0, 30.5)] == ["30", "40", "0", "70", "100", "30"],
      "a whole number printed at zero digits keeps its trailing zero — stripping it turned 30 ft into 3 ft on one "
      "site line in twelve, and 0 ft into nothing at all")
check([_slgw._gw_num(v) for v in (10.0, 12.5, 0.5)] == ["10", "12.5", "0.5"] and _slgw._gw_num(0.010, 3) == "0.01",
      "and trailing zeros after a decimal point are still trimmed, which is what the trimming was for")

if os.path.exists(_wt.PATH):
    with open(_wt.PATH, encoding="utf-8") as fh:
        _wtd = _jw.load(fh)
    _wtm = _wtd["meta"]
    _all = [t for v in _wtd["wells"].values() for t in v]
    check(len(_all) == _wtm["counts"]["tests"] and len(_wtd["wells"]) == _wtm["counts"]["wells"],
          "the committed store's counts are the store's own contents")
    check(all(t.get("form") in ("number", "at least", "approximate", "range") for t in _all),
          "every kept test carries one of the four reported forms")
    check(all(("gpm" in t) != (t["form"] == "range") for t in _all),
          "a band carries a low and a high and no single value; every other form carries a value")
    check(all(t.get("gpm", 1) > 0 and t.get("gpm_low", 1) > 0 for t in _all), "no kept yield is zero or negative")
    check(all(t["type"] == "Pump" and t["form"] == "number" and t.get("drawdown_ft", 0) > 0
              for t in _all if "specific_capacity_gpm_ft" in t),
          "specific capacity exists only where a Pump test reports an exact yield and a positive drawdown")
    check(all(abs(t["specific_capacity_gpm_ft"] - t["gpm"] / t["drawdown_ft"]) < 0.002
              for t in _all if "specific_capacity_gpm_ft" in t),
          "and it is the ratio of the two numbers beside it")
    check(all(len(str(t["date"])) in (4, 10) for t in _all if t.get("date")),
          "a date is a full day or a bare year, never a partial string")
    check(all(1850 <= int(str(t["date"])[:4]) <= 2100 for t in _all if t.get("date")),
          "and every kept year is a plausible one")
    _dist = [(cty, aq, q) for cty, aqs in _wtd["counties"].items() for aq, q in aqs.items()]
    check(_dist and all(q["n"] >= 5 for _, _, q in _dist),
          f"no county distribution is published on fewer than five tests ({len(_dist)} published)")
    check(all(q["min"] <= q["p25"] <= q["p50"] <= q["p75"] <= q["max"] for _, _, q in _dist),
          "every published distribution is ordered")
    check(len(_wtd["fingerprints"]) <= len(_all),
          "no fingerprint is invented — an ambiguous one is dropped, never duplicated")

# ---------------------------------------------------------------- drillers' reports: the SDR technical tables, and the namespace that would have crossed them
print("build_sdr_tech / sdrwell: free-text quantities parsed per column, a reported zero kept as one, and the join restricted to well reports")
import build_sdr_tech as _bsd                                        # noqa: E402
import sdrwell as _sdr                                               # noqa: E402

# Quantity columns are free text. Each is read with its own column's unit.
check([_bsd._amount(v)[:2] for v in ("500", "7,500", ".5")] == [(500.0, "number"), (7500.0, "number"), (0.5, "number")],
      "a plain number, a thousands separator and a leading-dot decimal are exact yields")
check(_bsd._amount("30+")[:2] == (30.0, "at least")
      and _bsd._amount("170+-")[:2] == (170.0, "approximate")
      and _bsd._amount("+- 40")[:2] == (40.0, "approximate")
      and _bsd._amount("+/- 6")[:2] == (6.0, "approximate")
      and _bsd._amount("~10")[:2] == (10.0, "approximate"),
      "a lower bound and an approximate written either way round keep their own form")
check(_bsd._amount("15-20") == (None, "range", 15.0, 20.0) and _bsd._amount("1/2")[:2] == (0.5, "number"),
      "a band stays a band; a fraction is arithmetic, not a guess")
check(_bsd._amount("0")[:2] == (0.0, "reported zero") and _bsd._amount("0.0")[:2] == (0.0, "reported zero"),
      "a zero is a REPORTED zero with its own form — the source wrote the figure, and it is not a missing value")
check(_bsd._amount("-5") == (None, "", None, None), "a negative quantity is refused")
check(all(_bsd._amount(v) == (None, "", None, None) for v in ("CAVE", "?", "N/A", "-", "---", "+/- 6-7", "")),
      "a word, a dash run and a compound approximation are refused rather than guessed at")

# A unit suffix is only read when it is that column's documented unit.
check(_bsd._amount("1 FT", "drawdown")[:2] == (1.0, "number") and _bsd._amount("1 FT", "hours") == (None, "", None, None),
      "'1 FT' is a drawdown in feet and is NOT read as one hour — the unit must be the column's own")
check(_bsd._amount(".5 hr", "hours")[:2] == (0.5, "number") and _bsd._amount(".5 hr", "yield") == (None, "", None, None),
      "'.5 hr' is half an hour and is not a yield")
check(_bsd._amount("15 gpm", "yield")[:2] == (15.0, "number"), "and a yield may carry its own gpm suffix")

check(_bsd._date("2013-01-22") == "2013-01-22" and _bsd._date("1400-01-01") is None
      and _bsd._date("2013-02-31") is None and _bsd._date("") is None,
      "a date is read only when it is a real date inside a plausible range")

# the namespace that would have crossed two different documents
if os.path.exists(_bsd.WELLS):
    _rep, _plug = _bsd.well_reports()
    _both = set(_plug) & set(_rep)
    check(len(_both) > 0,
          f"the point store really does reuse tracking numbers across well reports and plugging reports ({len(_both):,})")
    check(all(isinstance(v, tuple) and len(v) == 3 for v in list(_rep.values())[:50]),
          "well_reports returns county and coordinates per well report")

_SDR_FIX = {
    "points": [["111", 30.0, -96.0], ["222", 30.02, -96.0], ["333", 30.04, -96.0]],
    "wells": {
        "111": {"levels": [{"ft": 170.0, "artesian_gpm": 15.0, "date": "2006-07-03", "method": "Steel Tape"},
                           {"ft": 160.0, "date": "2001-01-01"}],
                "tests": [{"type": "Bailer", "form": "number", "gpm": 15.0, "drawdown_ft": 20.0, "hours": 1.0},
                          {"type": "Pump", "form": "number", "gpm": 100.0, "drawdown_ft": 50.0,
                           "specific_capacity_gpm_ft": 2.0}],
                "strata": [{"top_ft": 120.0, "bottom_ft": 180.0, "water": "Fresh"},
                           {"water": "Trinity"}]},
        "222": {"tests": [{"type": "Jetted", "form": "reported zero", "gpm": 0.0}],
                "casing": [{"top_ft": 0.0, "bottom_ft": 100.0, "kind": "Blank", "material": "Plastic (PVC)"},
                           {"top_ft": 100.0, "bottom_ft": 140.0, "kind": "Screen"}],
                "screened": [[100.0, 140.0, "Screen"]],
                "lithology": [{"top_ft": 0.0, "bottom_ft": 30.0, "desc": "Sandy clay"},
                              {"top_ft": 30.0, "bottom_ft": 140.0, "desc": "Sand and gravel"}],
                "injurious": [{"top_ft": 40.0, "bottom_ft": 60.0,
                               "man_made": "Hydrocarbon Contamination (gasoline, diesel, etc.)"}]},
        "333": {"casing": [{"top_ft": 0.0, "bottom_ft": 80.0, "material": "Steel"}],
                "lithology": [{"desc": "0-8 light gray sandy clay"}, {"desc": "8-14 sand"},
                              {"desc": "14-30 clay"}, {"desc": "30-57 sand"}, {"desc": "57-90 shale"},
                              {"desc": "90-120 rock"}, {"desc": "120-140 sand"}]},
    },
}
_SDRTMP = tempfile.mkdtemp()
_sdr_path0, _sdr_sh0 = _sdr.PATH, _sdr.SHARDS
_sdr.SHARDS = os.path.join(_SDRTMP, "sdr_tech")
os.makedirs(_sdr.SHARDS, exist_ok=True)
import gzip as _gzsdr                                                  # noqa: E402
with _gzsdr.open(os.path.join(_sdr.SHARDS, "Testland.json.gz"), "wt", encoding="utf-8") as fh:
    _jw.dump(_SDR_FIX, fh)
_sdr.PATH = os.path.join(_SDRTMP, "sdr_tech.json")
with open(_sdr.PATH, "w", encoding="utf-8") as fh:
    _jw.dump({"meta": {"built": "2026-09-16"}, "counties": {"Testland": {"wells": 3, "levels": 2, "tests": 3, "strata": 2}}}, fh)
_sdr.reload()

_sdn = _sdr.nearest(30.0, -96.0, "Testland")
check(_sdn is not None and _sdn[0] == "111" and _sdn[1] < 50, "the nearest reported well in the county is found with its distance")
check(_sdr.nearest(30.0, -96.0, "Nowhere") is None and _sdr.nearest(30.0, -96.0, None) is None,
      "a county with no shard returns nothing rather than reaching into another county's file")
check(_sdr.nearest(35.0, -101.0, "Testland") is None, "and a centroid outside the radius finds nothing")

_sdc = _sdr.clause(30.0, -96.0, "Testland")
check("the report records a water level of 170 ft below land surface and an artesian flow of 15 gpm, dated 2006-07-03" in _sdc,
      f"a level and an artesian flow on one row are reported as two figures the form records, not reconciled: {_sdc[:180]}")
check("taken while the well was being made, not today's level and not the aquifer's" in _sdc,
      "and the level refuses to be read as the level today")
check("1 other level reading on the same report" in _sdc, "older readings on the same report are counted, not hidden")
check("recorded as Bailer, a figure taken by bailing the hole, not a pumping test" in _sdc
      and "2.00 gpm per foot of drawdown at that one test" in _sdc,
      f"every test carries its kind, and only the pump test carries a specific capacity: {_sdc[180:420]}")
check("not a sustained rate and not what a new well would make" in _sdc, "the yield refuses the inference it invites")
check('120–180 ft, the driller wrote "Fresh"' in _sdc and 'the driller wrote "Trinity"' in _sdc
      and "the driller's own words on the form, not a measured concentration and not a formation call" in _sdc,
      f"the water word is quoted, whether it is a judgement or an aquifer name, and claimed as neither: {_sdc[-260:]}")
check("the search covers the parcel's own county" in _sdc,
      "and the clause says the search is county-bounded rather than implying a statewide one")

_sdz = _sdr.clause(30.02, -96.0, "Testland")
check("0 gpm, which is what the report states" in _sdz and "recorded as Jetted" in _sdz,
      f"a reported zero is said to be what the report states, not that the ground is dry: {_sdz[:200]}")

_sdnone = _sdr.clause(35.0, -101.0, "Testland")
check(_sdnone is not None and "no driller's report with a technical record within" in _sdnone
      and "3 reported wells in the county carry one" in _sdnone
      and "a statement about the reports on file, not about water here" in _sdnone,
      f"measured absence names the county's count and refuses to become a finding about the water: {_sdnone}")
check(_sdr.clause(30.0, -96.0, "Nowhere") is None, "a county with no records at all says nothing")

# where water enters, and what the report refuses to say when the type is blank
check("water enters through 100–140 ft (screen)" in _sdz,
      f"the casing runs the report marks as screen are named as where water enters: {_sdz[:240]}")
_sd3 = _sdr.clause(30.04, -96.0, "Testland")
check("states no casing type on any run, so where water enters is not recorded" in _sd3,
      f"a casing run with no stated type is not guessed into screen or blank: {_sd3[:200]}")

check("Hydrocarbon Contamination" in _sdz and "man-made" in _sdz and "between 40 and 60 ft" in _sdz
      and "never a measured concentration and never a finding about this parcel" in _sdz,
      f"an injurious constituent is reported with its depth and its source, and claimed as neither a measurement "
      f"nor a parcel finding: {_sdz[-300:]}")

check("the driller logged 0–30 ft Sandy clay; 30–140 ft Sand and gravel" in _sdz
      and "not the aquifer's extent or what lies under this parcel" in _sdz,
      "the driller's log is quoted interval by interval and refuses to become the aquifer")
check("6 more intervals" not in _sd3 and "1 more interval" in _sd3 and "1 more interval to" not in _sd3,
      f"a log whose depths live inside the description text is counted without inventing a bottom depth: {_sd3[-220:]}")

_sdr.PATH, _sdr.SHARDS = _sdr_path0, _sdr_sh0
_sdr.reload()

if os.path.exists(_sdr.PATH) and os.path.isdir(_sdr.SHARDS):
    _sdm = _sdr.meta()
    _sdcnt = _sdm["counts"]
    check(_sdcnt["tracking_numbers_in_both_namespaces"] > 0
          and "not a gwdb statewellnumber" in _sdm["key"].lower(),
          "the committed store records the namespace overlap and refuses to equate SDR and GWDB identifiers")
    _sdfiles = [f for f in os.listdir(_sdr.SHARDS) if f.endswith(".json.gz")]
    check(_sdm["shards"]["count"] == len(_sdfiles),
          f"every county shard on disk is one the index counts ({_sdm['shards']['count']} vs {len(_sdfiles)} files)")
    check(_sdm["shards"]["largest_bytes"] < 20_000_000,
          f"no single county shard is large enough to make a render-time read expensive "
          f"({_sdm['shards']['largest_bytes'] / 1e6:.1f} MB)")
    # a real county, read the way a site line reads it
    _sdp, _sdg, _sdw = _sdr._shard("Harris")
    check(len(_sdp) > 1000 and all(isinstance(p["tn"], str) for p in _sdp[:20]),
          f"a real shard loads points keyed by tracking number ({len(_sdp):,} in Harris)")
    check(all(-107.0 < p["lon"] < -93.0 and 25.0 < p["lat"] < 37.0 for p in _sdp[:500]),
          "and every point sits in Texas")
    _sdall = [t for rec in list(_sdw.values())[:4000] for t in (rec.get("tests") or [])]
    check(_sdall and all(t.get("form") in ("number", "at least", "approximate", "range", "reported zero") for t in _sdall),
          "every kept test carries one of the five reported forms")
    check(all(t.get("gpm", 1) >= 0 for t in _sdall), "no kept yield is negative")
    check(all(t["type"] == "Pump" and t.get("gpm") for t in _sdall if "specific_capacity_gpm_ft" in t),
          "specific capacity exists only on a pump test with a yield above zero")
    _sdlv = [r for rec in list(_sdw.values())[:4000] for r in (rec.get("levels") or []) if "ft" in r]
    check(_sdlv and all(-500.0 <= r["ft"] <= 20000.0 for r in _sdlv),
          "every kept water level is inside the range the build screens for")
    _sdrecs = list(_sdw.values())[:4000]
    _sdscr = [t for rec in _sdrecs for t in (rec.get("screened") or [])]
    check(_sdscr and all(len(t) == 3 and t[0] is not None and (t[2] or "").lower() in ("screen", "perforated or slotted")
                         for t in _sdscr),
          f"every stored screened run came from a casing row the report typed as screen or perforation ({len(_sdscr):,})")
    _sdlog = [r for rec in _sdrecs for r in (rec.get("lithology") or [])]
    check(_sdlog and all(len(r.get("desc", "")) <= 60 for r in _sdlog),
          "no lithology description exceeds the 60 characters the build records as its trim")
    check(all(r.get("top_ft") is None or 0 <= r["top_ft"] <= 20000.0 for r in _sdlog),
          "and every lithology depth is inside the screened range")
    check(_sdm["counts"]["lithology"] > 4_000_000 and _sdm["counts"]["casing"] > 1_000_000,
          f"the committed store carries the bulk tables, not a sample "
          f"({_sdm['counts']['lithology']:,} lithology, {_sdm['counts']['casing']:,} casing)")

# ---------------------------------------------------------------- UCMR: a non-detect is not a zero, and an untested system is not a clean one
print("build_ucmr / ucmrresults: detections and non-detections counted apart, cycles kept apart, absence kept honest")
import build_ucmr as _buc                                            # noqa: E402
import ucmrresults as _ucm                                           # noqa: E402

check(_buc._date("2/21/2024") == "2024-02-21" and _buc._date("2024-02-21") == "2024-02-21"
      and _buc._date("not a date") is None and _buc._date("") is None,
      "the archive's M/D/YYYY dates are read, and an unreadable one is left out rather than guessed")
check(_buc._f("0.0221") == 0.0221 and _buc._f("") is None and _buc._f("nd") is None,
      "a result value parses or is left out")
check(_buc.DETECT == "=" and _buc.NON_DETECT == "<",
      "the sign column's two meanings are named, not inferred from the value")

_UCM_FIX = {
    "meta": {"built": "2026-09-16", "state": "TX"},
    "cycles": {
        "UCMR5": {
            "TX0000001": {
                "lithium": {"n": 6, "detects": 3, "non_detects": 3, "max": 11.0, "median_detected": 10.0,
                            "mrl_min": 9.0, "mrl_max": 9.0, "units": ["\u00b5g/L"], "last": "2025-10-06"},
                "PFOA": {"n": 6, "detects": 0, "non_detects": 6, "mrl_min": 0.004, "mrl_max": 0.004,
                         "units": ["\u00b5g/L"], "last": "2025-10-06"},
            },
            "TX0000002": {
                "PFOS": {"n": 4, "detects": 0, "non_detects": 4, "mrl_min": 0.004, "mrl_max": 0.004,
                         "units": ["\u00b5g/L"], "last": "2024-05-01"},
            },
        },
        "UCMR3": {
            "TX0000003": {"chromium-6": {"n": 8, "detects": 8, "non_detects": 0, "max": 0.9,
                                         "median_detected": 0.5, "units": ["\u00b5g/L"], "last": "2014-08-01"}},
        },
    },
}
_UCMTMP = tempfile.mkdtemp()
_ucm_path0 = _ucm.PATH
_ucm.PATH = os.path.join(_UCMTMP, "ucmr.json")
with open(_ucm.PATH, "w", encoding="utf-8") as fh:
    _jw.dump(_UCM_FIX, fh)
_ucm.reload()

check(_ucm.system("TX0000001")[0] == "UCMR5" and _ucm.system("TX0000003")[0] == "UCMR3"
      and _ucm.system("TX9999999") is None and _ucm.system(None) is None,
      "a system resolves to its newest cycle, and one in no cycle resolves to nothing at all")
check(_ucm.system("TX0000001", "UCMR3") is None,
      "asking for a cycle the system is not in returns nothing rather than falling back to another cycle")

_uc1 = _ucm.clause("TX0000001")
check("12 results across 2 unregulated analytes" in _uc1 and "through 2025-10-06" in _uc1,
      f"the clause counts the cycle's own results and analytes: {_uc1[:130]}")
check("1 analyte was detected: lithium in 3 of 6, highest 11 µg/L" in _uc1,
      f"a detection names the analyte, how often, and the highest measured value with its unit: {_uc1[:230]}")
check("a detection is not a violation and usually has no standard to compare with" in _uc1
      and "sampled at the system's own points, never at this parcel" in _uc1,
      "and refuses to be read as a violation or as this parcel's water")
check("0" not in _uc1.split("detected:")[1].split("highest")[0],
      "the six non-detects for the other analyte are not averaged into the detected figure")

_uc2 = _ucm.clause("TX0000002")
check("every one below the laboratory's minimum reporting level" in _uc2
      and "not the same as the water being free of them" in _uc2 and "detected" not in _uc2,
      f"an all-non-detect system says what a non-detect means and never reports a zero: {_uc2}")
check(_ucm.clause("TX9999999") == "" and _ucm.clause(None) == "",
      "a system in no cycle gets no clause — silence, not a clean bill of health")
check("UCMR 3" in _ucm.clause("TX0000003"),
      "an older cycle is labelled as that cycle, so counts are never read across cycles")

_ucm.PATH = _ucm_path0
_ucm.reload()

if os.path.exists(_ucm.PATH):
    _ucmm = _ucm.meta()
    _ucmc = _ucmm["cycles"]
    check(set(_ucmc) >= {"UCMR5", "UCMR4", "UCMR3"} and all(v.get("status") == "read" for v in _ucmc.values()),
          f"the committed store carries all three downloaded cycles: { {k: v.get('status') for k, v in _ucmc.items()} }")
    check(_ucmc["UCMR5"]["signs"].get("<", 0) > _ucmc["UCMR5"]["signs"].get("=", 0) * 10,
          f"UCMR 5 is overwhelmingly non-detect, which is why they are counted apart: {_ucmc['UCMR5']['signs']}")
    _, _ucmcy = _ucm._load()
    for name, rows in _ucmcy.items():
        _bad = [(p, a) for p, v in list(rows.items())[:400] for a, r in v.items()
                if r["n"] != r["detects"] + r["non_detects"]]
        check(not _bad, f"{name}: every sample is either a detection or a non-detection, none lost ({_bad[:2]})")
        _neg = [(p, a) for p, v in list(rows.items())[:400] for a, r in v.items()
                if r.get("max") is not None and r["max"] < 0]
        check(not _neg, f"{name}: no detected value is negative")
        _nod = [(p, a) for p, v in list(rows.items())[:400] for a, r in v.items()
                if r["detects"] == 0 and r.get("max") is not None]
        check(not _nod, f"{name}: an analyte with no detection carries no maximum ({_nod[:2]})")
    check(all(p.upper().startswith("TX") for p in list(_ucmcy["UCMR5"])[:200]),
          "and every system in the store is a Texas PWSID")

# ---- the groundwater-district directory and the rules backlog it feeds
#
# Two things go wrong here silently. The directory can start carrying a rule —
# TWDB's pages link management plans, and a plan is not a district's rules — and
# the backlog table can drift from the stores it is generated from, which is how
# a corrected count goes stale again. Both are checked against the committed
# files, and the count itself is asserted: the overlay calls all 101 features
# GCDs and three of them are not.
_gcddir = os.path.join(_REPO, "data", "water", "gcd_directory.json")
if os.path.exists(_gcddir):
    with open(_gcddir, encoding="utf-8") as _fh:
        _gd = json.load(_fh)
    _dm, _ds = _gd["meta"], _gd["districts"]
    check(_dm["districts"] == len(_ds) == 101,
          f"gcd_directory: 101 groundwater authorities ({_dm['districts']})")
    check(_dm["conservation_districts"] == 98 and _dm["other_authorities"] == 3,
          f"and 98 of them are conservation districts, 3 are not "
          f"({_dm['conservation_districts']}/{_dm['other_authorities']})")
    _other = sorted(d["name"] for d in _ds if d["kind"] != "groundwater conservation district")
    check(_other == ["Edwards Aquifer Authority", "Fort Bend Subsidence District",
                     "Harris-Galveston Subsidence District"],
          f"and the three are the aquifer authority and the two subsidence districts ({_other})")
    check(_dm["matched_to_overlay"] == _dm["overlay_features"] == 101 and not _dm["overlay_unmatched"],
          f"every mapped boundary is matched to a TWDB entry ({_dm['matched_to_overlay']}/"
          f"{_dm['overlay_features']}, unmatched {_dm['overlay_unmatched']})")
    _ruleish = {"production_limit_afy_per_acre", "exempt_gpd", "spacing", "min_tract_acres",
                "moratorium", "export", "by_aquifer_afy_per_acre"}
    check(not [d["name"] for d in _ds if _ruleish & set(d)],
          "and the directory states no rule — websites, legislation and plans only")
    _plans = [d for d in _ds if d["management_plans"]]
    check(len(_plans) > 90, f"nearly every authority has a management-plan history ({len(_plans)})")
    check(all(pl["year"] is None or 1990 <= pl["year"] <= 2040 for d in _ds for pl in d["management_plans"]),
          "and every plan year parsed into a plausible year")
    _sites = [d for d in _ds if d["website"]]
    check(all(d["website"].startswith("http") for d in _sites) and len(_sites) >= 90,
          f"{len(_sites)} carry a district website, every one an absolute URL")
    _cov = sorted({c for d in _ds for c in (d["overlay"] or {}).get("counties", [])})
    check(150 < len(_cov) < 254,
          f"the mapped boundaries cover {len(_cov)} counties — neither none nor all of Texas")

    import district_table as _dtab                               # noqa: E402
    _drows, _dmeta = _dtab.rows()
    _dtext = _dtab.render(_drows, _dmeta)
    with open(os.path.join(_REPO, "platform", "docs", "groundwater-districts.md"), encoding="utf-8") as _fh:
        _dcommitted = _fh.read()
    _unday = lambda _t: _re.sub(r"on \d{4}-\d{2}-\d{2} from", "on <date> from", _t)
    check(_unday(_dcommitted) == _unday(_dtext),
          "platform/docs/groundwater-districts.md is what district_table.py would write from today's "
          f"directory and district_rules.yaml ({len(_drows)} authorities) — re-run it after reading a district")
    # a district whose rules were read must say where, and NO_CAP must never
    # read as a number: "the rules set no per-acre ceiling" is not "unlimited".
    _read = [r for r in _drows if r["status"] in ("VERIFIED", "PARTIAL", "NO_CAP")]
    check(all(r["source_url"].startswith("http") for r in _read),
          f"every district whose rules were read cites a source URL ({len(_read)} read)")
    check("never as \"production is unlimited\"" in _dcommitted or "not** \"production is unlimited\"" in _dcommitted,
          "and the table says in words that NO_CAP is not unlimited production")
    check("a rule ceiling is not an approved pumping entitlement" in _dcommitted.lower(),
          "and that a ceiling is not an entitlement")

# ---- storeio: a failed update must not destroy the last good dataset
#
# open(path, "w") empties the file before the first byte of the new content
# arrives. Every store publication goes through a .part file and os.replace so
# that a build which dies halfway leaves yesterday's data where it was.
import storeio as _sio                                            # noqa: E402
import tempfile as _tf5, glob as _glob5, yaml as _yml5            # noqa: E402
_sd = _tf5.mkdtemp()
_sp = os.path.join(_sd, "store.json")
_sio.write_json(_sp, {"a": 1, "b": [2, 3]}, sort_keys=True)
with open(_sp, encoding="utf-8") as _fh:
    check(_fh.read() == '{"a":1,"b":[2,3]}', "storeio writes compact JSON by default")
check(not os.path.exists(_sp + ".part"), "and leaves no .part behind")
try:
    _sio.write_json(_sp, {"bad": object()})
    _raised = False
except TypeError:
    _raised = True
check(_raised, "an object json cannot encode raises")
with open(_sp, encoding="utf-8") as _fh:
    check(_fh.read() == '{"a":1,"b":[2,3]}', "and the previous store is still there, byte for byte")
check(not os.path.exists(_sp + ".part"), "with no half-written .part left in its place")
_sio.write_text(os.path.join(_sd, "deep", "x.md"), "hi\n")
check(open(os.path.join(_sd, "deep", "x.md"), encoding="utf-8").read() == "hi\n",
      "write_text creates the directory it needs")
# the builders that used to truncate their own manifests now go through it
for _b in ("build_entity_pumpage", "build_gw_pumpage", "build_water_use_sources",
           "build_wqp_results", "build_gcd_directory", "build_pws_restrictions", "build_water_rights"):
    _src = open(os.path.join(_REPO, "platform", "bulk", _b + ".py"), encoding="utf-8").read()
    check("import storeio" in _src, f"{_b} imports storeio")
    _direct = _re.findall(r'open\(\s*(MANIFEST|out_path|RAW_PATH|side)\s*,\s*"w"', _src)
    check(not _direct, f"and no longer opens its store or manifest for truncating write ({_direct})")

# ---- water freshness: published, retrieved and refreshed are three dates
#
# The trap this guards is a store that was pulled today but holds data ending
# two years ago being reported as current. The three dates are kept in separate
# columns, and an `as_of` — which is the source's vintage — must never be read
# as a retrieval.
_fresh_decl = os.path.join(_REPO, "data", "water", "freshness.yaml")
if os.path.exists(_fresh_decl):
    import water_freshness as _wf                                 # noqa: E402
    check("as_of" not in _wf.DATE_KEYS and "as_of" in _wf.PUB_KEYS,
          "a source's as_of counts as its publication date, never as our retrieval")
    _frs, _fmeta = _wf.rows()
    _decl = set(_yml5.safe_load(open(_fresh_decl, encoding="utf-8"))["stores"])
    _on_disk = {os.path.basename(_p) for _p in _glob5.glob(os.path.join(_REPO, "data", "water", "*.json"))}
    _on_disk -= {"freshness.json"}
    check(not (_on_disk - _decl),
          f"every water store on disk has a freshness declaration (undeclared: {sorted(_on_disk - _decl)})")
    check(all(r["status"] != "MISSING" or not r["present"] for r in _frs),
          "and a declaration with no file is reported MISSING rather than assumed fresh")
    _oneoff = [r for r in _frs if r["one_off"]]
    check(_oneoff and all(r["status"] == "ONE_OFF" and r["recheck_days"] is None for r in _oneoff),
          f"a closed archive is never stale, only superseded ({len(_oneoff)} of them)")
    check(all(r["superseded_by"] for r in _oneoff),
          "and every one names what would supersede it")
    _undec = [r for r in _frs if r["basis"] == "undeclared"]
    # NO_DATE and MISSING are the more specific findings and win over the
    # cadence label; FRESH is the one an undeclared source must never be.
    check(all(r["status"] in ("UNDECLARED", "NO_DATE", "MISSING") for r in _undec),
          f"a source whose cadence nobody established is never labelled FRESH "
          f"({len(_undec)} undeclared: {sorted({r['status'] for r in _undec})})")
    _doc = os.path.join(_REPO, "platform", "docs", "water-freshness.md")
    if os.path.exists(_doc):
        with open(_doc, encoding="utf-8") as _fh:
            _fcomm = _fh.read()
        _unst = lambda _t: _re.sub(r"on \d{4}-\d{2}-\d{2} from", "on <date> from", _t)
        # Render AT THE DOC'S OWN BUILD DATE, not today.
        #
        # Every row carries age_days, and status is derived from it, so at
        # midnight UTC the whole table shifts by one and a document that was
        # correct when written no longer matches a re-render. That failed CI on
        # a commit whose content had nothing to do with it. Rebuilding the doc
        # daily to chase the clock would be worse: it is the same mistake as
        # comparing against something the checker cannot reproduce, with the
        # date as the irreproducible input.
        #
        # So this check asks the question drift actually means — was this
        # document right about the data it was built from — and the age of the
        # document itself is checked separately below.
        _built = _re.search(r"on (\d{4}-\d{2}-\d{2}) from", _fcomm)
        check(bool(_built), "the freshness doc records the date it was generated")
        _asof = _wdt.date.fromisoformat(_built.group(1)) if _built else _wdt.date.today()
        _frs_asof, _fmeta_asof = _wf.rows(today=_asof)
        check(_unst(_fcomm) == _unst(_wf.render(_frs_asof, _fmeta_asof)),
              f"platform/docs/water-freshness.md is what water_freshness.py would have written on the date it "
              f"says it was generated, {_asof} ({len(_frs_asof)} stores) — re-run it after refreshing a store")
        # The document going stale is a real finding, but it is a slow one, and
        # it must not be a tripwire that fires the morning after every batch.
        _doc_age = (_wdt.date.today() - _asof).days
        check(_doc_age <= 45,
              f"and the doc itself was generated {_doc_age} days ago, inside the 45-day window — "
              f"past that the ages in it are misleading and water_freshness.py should be re-run")
        check("not a promise by the source" in _fcomm,
              "and the doc says a recheck interval is ours, not the source's promise")
        # The doc is checked against a re-render on every push, and CI checks
        # out a tree without data/water/raw/, which is gitignored. The failure
        # section used to be built only from the manifests in there, so the
        # committed doc was unreproducible anywhere but the machine that ran
        # the fetchers: CI rendered the section away and the equality above
        # failed on every commit for reasons that had nothing to do with the
        # commit. Re-render with that directory absent and hold the two
        # outcomes that matter — the doc still matches, and the known gaps are
        # still named.
        _real_raw = _wf.RAW
        try:
            _wf.RAW = os.path.join(_REPO, "data", "water", "raw-absent-on-a-fresh-checkout")
            _rs_ci, _meta_ci = _wf.rows(today=_asof)
            _doc_ci = _wf.render(_rs_ci, _meta_ci)
        finally:
            _wf.RAW = _real_raw
        check(_unst(_doc_ci) == _unst(_fcomm),
              "and it renders the same on a checkout without data/water/raw/, which is gitignored — "
              "CI must be able to reproduce the doc it is asked to verify")
        _bad = [r for r in _frs if r.get("failures")]
        check(not _bad or "## Retrievals that failed" in _doc_ci,
              f"a retrieval that failed is still named there, carried forward from freshness.json "
              f"({len(_bad)} store(s)) — an unreadable manifest must not turn a known gap into none")

# ---- entity pumpage: acquired under the source's own identifier, attached to nothing
#
# The whole point of this store is that it is NOT joined. A SurveyNo is the
# Water Use Survey's identifier, a PWS id is TCEQ's, and no authoritative
# crosswalk between them is in hand — so the two must never end up in the same
# key, and the store must not grow a parcel- or system-facing consumer by
# accident. The unit is the other thing worth pinning: Pumpage is in gallons,
# established by reconciliation against the county pumpage store, not assumed.
_ep = os.path.join(_REPO, "data", "water", "entity_pumpage.json")
if os.path.exists(_ep):
    with open(_ep, encoding="utf-8") as _fh:
        _epd = json.load(_fh)
    _epm, _epc, _epcodes = _epd["meta"], _epd["counties"], _epd["codes"]
    check(_epm["pws_linkage"] == "unresolved",
          f"entity_pumpage records its PWS linkage as unresolved ({_epm['pws_linkage']})")
    check("NOT a TCEQ public water system number" in _epm["identifier"],
          "and says in words that a SurveyNo is not a PWS number")
    check(_epm["units"] == "gallons per year" and "reconciliation" in _epm["units_evidence"],
          f"the unit is gallons, established by reconciliation ({_epm['units']})")
    check(len(_epc) == 254, f"all 254 counties are present ({len(_epc)})")
    _f = _epm["row_fields"]
    _isn, _iy, _iw, _ig = _f.index("survey_no"), _f.index("year"), _f.index("wells"), _f.index("gallons")
    _rows = sum(len(v) for v in _epc.values())
    check(_rows == _epm["rows"] == 185261, f"and every row the exports held is stored ({_rows:,})")
    check(all(len(r) == len(_f) for v in list(_epc.values())[:20] for r in v[:200]),
          "every row has exactly the declared fields")
    _yrs = {r[_iy] for v in list(_epc.values())[:40] for r in v}
    check(_yrs and min(_yrs) >= 2000 and max(_yrs) <= _dt.date.today().year,
          f"years fall in the report's range ({min(_yrs)}-{max(_yrs)})")
    # a blank well count is null, never zero: the source's own zero means something
    _wv = {type(r[_iw]).__name__ for v in list(_epc.values())[:40] for r in v}
    check(_wv <= {"int", "NoneType"}, f"well counts are integers or null, never coerced ({_wv})")
    check("never as zero" in _epm["wells_note"], "and the store says a blank is not a zero")
    # the non-surveyed sentinel is kept and flagged, not dropped and not counted
    _ns = sum(1 for v in _epc.values() for r in v if r[_isn] == "0000000")
    check(_ns == _epm["non_surveyed_rows"] > 0,
          f"the source's NON-SURVEYED ESTIMATE rows are kept and counted separately ({_ns:,})")
    check("0000000" not in _epd["entities"],
          "and the sentinel is never listed as a surveyed entity")
    check(len(_epd["entities"]) == _epm["entities"],
          f"{_epm['entities']:,} surveyed entities, each with the names the source used for it")
    _multi = [k for k, v in list(_epd["entities"].items())[:2000] if len(v["names"]) > 1]
    check(_multi, f"an entity that the source renamed keeps every name it was given ({len(_multi)} of the first 2,000)")
    # no invented unique key, and the grain says so
    check("do not uniquely identify a row" in _epm["grain"] and "No unique key is invented" in _epm["grain"],
          "the store states that the exported columns do not identify a row uniquely")
    # the reconciliation that established the unit
    _rec = _epm.get("reconciliation") or {}
    check(_rec.get("agree", 0) > 50000 and _rec["agree"] / max(1, _rec["cells_compared"]) > 0.99,
          f"entity gallons reproduce the county store's acre-feet on "
          f"{_rec.get('agree', 0):,} of {_rec.get('cells_compared', 0):,} cells")
    check(_rec.get("differ") == len(_rec.get("differences") or []),
          "and every disagreement is listed rather than summarised away")
    check("neither is adjusted here" in _rec.get("reading", ""),
          "and neither report is adjusted to make them agree")
    # nothing renders from it: no site line, no portal section, no lead property
    _consumers = []
    for _d, _pats in ((os.path.join(_REPO, "platform", "etl"), ("sitelines.py", "export_leads.py")),
                      (os.path.join(_REPO, "platform", "portal"), ("app.py",))):
        for _n in _pats:
            _fp = os.path.join(_d, _n)
            if os.path.exists(_fp) and "entity_pumpage" in open(_fp, encoding="utf-8").read():
                _consumers.append(_n)
    check(not _consumers,
          f"and nothing parcel-facing reads it while the linkage is unresolved ({_consumers})")

# ---- the GAM register: published model evidence, and nothing read out of it
#
# The danger with model data is not that it is wrong, it is that a regional
# number becomes a parcel promise. So: the register must hold no model output
# at all, every boundary join must name the documented rule that made it, and
# the site line must carry TWDB's own regional-scale-only words wherever it
# names a model.
_gamp = os.path.join(_REPO, "data", "water", "gam_models.json")
if os.path.exists(_gamp):
    with open(_gamp, encoding="utf-8") as _fh:
        _gam = json.load(_fh)
    _gm, _gmods = _gam["meta"], _gam["models"]
    check(_gm["models"] == len(_gmods) >= 30, f"the GAM register holds every published model ({_gm['models']})")
    _garts = [a for m in _gmods for a in m["artifacts"]]
    check(len(_garts) == _gm["artifacts"] > 150, f"and every artifact TWDB lists ({len(_garts)})")
    check(all(a["url"].startswith("http") for a in _garts), "each with an absolute URL")
    # sizes are the source's, and one missing is null rather than derived
    _both = [a for a in _garts if a["zipped_bytes"] and a["unzipped_bytes"]]
    _ratios = [a["unzipped_bytes"] / a["zipped_bytes"] for a in _both]
    check(len(_both) > 80 and max(_ratios) > 100,
          f"compression ratios across the table span {min(_ratios):.1f}x to {max(_ratios):,.0f}x — which is why a "
          "missing size is never derived from the other")
    check(all((a["zipped_bytes"] is None) or a["size_as_published"] for a in _garts),
          "and every size keeps the source's own wording beside it")
    # TWDB's table states two artifacts uncompressing to less than they
    # compress to, which no archive does. Both figures stay as published and
    # the pair is flagged rather than swapped or dropped.
    _imp = _gm["sizes_that_cannot_both_be_right"]
    _found = [a for a in _garts if a["zipped_bytes"] and a["unzipped_bytes"]
              and a["unzipped_bytes"] < a["zipped_bytes"]]
    check(len(_imp) == len(_found) == 2,
          f"the two self-contradicting sizes in TWDB's table are flagged, not repaired ({len(_imp)})")
    check(all(i["size_as_published"] and i["why"] for i in _imp),
          "each keeping the source's wording and saying what is wrong with it")
    # The page's size and the file's size are different claims. Every artifact
    # was asked (HEAD, Content-Length, nothing downloaded), and where the two
    # disagree the register keeps both — planning a download off the page's
    # numbers would be wrong by gigabytes in both directions.
    _srv = _gm.get("server_sizes") or {}
    if _srv:
        _measured = [a for a in _garts if a.get("server_bytes")]
        check(len(_measured) == _srv["measured"] == len(_garts),
              f"every artifact's served size was measured ({len(_measured)} of {len(_garts)})")
        check("nothing downloaded" in _srv["method"], "by HEAD alone, with nothing downloaded")
        check(all(a.get("server_checked") for a in _measured), "each stamped with the day it was asked")
        _off = _srv["published_size_disagrees_by_more_than_a_tenth"]
        check(_off and all(o["published_zipped_bytes"] and o["server_bytes"] and o["ratio"] for o in _off),
              f"{len(_off)} artifacts whose page size is out by more than a tenth, each with both figures")
        check(max(o["ratio"] for o in _off) > 10 and min(o["ratio"] for o in _off) < 0.5,
              "the page is wrong in both directions — understated and overstated")
        check(_srv["total_server_bytes"] != _gm["total_zipped_bytes"],
              "so the served total and the published total are kept as separate numbers")
    # no model output anywhere in the register
    _outputish = ("head", "drawdown", "hydraulic_conductivity", "storativity", "transmissivity",
                  "recharge", "aquifer_top", "aquifer_bottom", "yield")
    _leak = [k for m in _gmods for k in m if k in _outputish]
    check(not _leak, f"the register states no model output — no head, drawdown or property ({_leak})")
    check("regional scale use only" in _gm["scale_disclaimer"],
          "and carries TWDB's regional-scale-only disclaimer verbatim")
    # every join names the rule that made it; none is a name match
    _joins = [b for m in _gmods for b in (m.get("boundaries") or [])]
    check(_joins and all(b.get("matched_by") for b in _joins),
          f"every boundary join records the documented rule that made it ({len(_joins)} joins)")
    check(all("GAM_CODE" in b["matched_by"] or "TWDB_URL" in b["matched_by"] for b in _joins),
          "and both rules are TWDB's own code or TWDB's own link, never a name")
    check(len(_joins) == _gm["boundary_polygons_joined"] < _gm["boundary_polygons"],
          f"{_gm['boundary_polygons_joined']} of {_gm['boundary_polygons']} polygons join; the rest are listed unjoined")
    check(all(u.get("reason") for u in _gm["boundaries_with_no_download_row"]),
          "and each unjoined boundary says why rather than being quietly dropped")

    import gammodel as _gmod                                      # noqa: E402
    _gmod.reload()
    check(len(_gmod.by_code()) == _gm["boundary_polygons_joined"],
          "the render-time reader is keyed by the boundary codes that joined")
    _unj = [u["boundary_code"] for u in _gm["boundaries_with_no_download_row"]]
    check(all(_gmod.clause(c) == "" for c in _unj),
          f"an unjoined boundary gets no clause rather than a near-enough model's ({_unj})")
    check(_gmod.clause("nonesuch") == "", "and an unknown code gets nothing")
    _gl = _slgw.LINES["groundwater_model"]({"location.lat": 29.7604, "location.lon": -95.3698,
                                            "parcel.county": "Harris"})
    if _gl and "lies in TWDB" in _gl:
        check("regional scale use only" in _gl,
              "the groundwater_model line quotes TWDB's disclaimer wherever it names a model")
        check("nothing parcel-scale is read from it" in _gl,
              "and still says nothing parcel-scale is read from the model")
        check("a model cell is miles across" in _gl, "and that a cell is miles across")

# ---- subsidence rate history: overlapping windows, and a source that
# ---- disagrees with itself about which years one of them covers
#
# Three traps here. The window is in the layer's name, not in StartYr/EndYr,
# which are the monument's period of record. The windows overlap by four years
# so they are not independent readings. And the 2018-2022 layer's rate column
# is called Rate1721 — the source contradicts itself and neither name is
# treated as authoritative.
_subp = os.path.join(_REPO, "data", "water", "subsidence.json")
if os.path.exists(_subp):
    with open(_subp, encoding="utf-8") as _fh:
        _sub = json.load(_fh)
    _sm = _sub["meta"]
    _rh = _sm.get("rate_history") or {}
    if _rh:
        _hist = _sub["rate_history"]
        check(_sm["counts"]["rate_history_monuments"] == len(_hist) > 200,
              f"earlier rate windows for {len(_hist)} monuments")
        _reads = [r for v in _hist.values() for r in v]
        check(len(_reads) == _sm["counts"]["rate_history_readings"] > 1000,
              f"and {len(_reads):,} readings across them")
        check(len({(l['window'], l['district']) for l in _rh['layers']}) >= 6,
              "from six or more published windows")
        check("NOT StartYr/EndYr" in _rh["window_source"],
              "the window comes from the layer's name, never from StartYr/EndYr")
        _spans = [r for r in _reads if r.get("record_years") and r["record_years"] > 6]
        check(_spans, "record_years is the monument's period of record and runs well past five years "
                      f"({len(_spans)} readings over six years), which is why it is not the window")
        check("overlap" in _rh["independence"] and "not independent" in _rh["independence"],
              "and the store says the windows overlap and are not independent")
        _dis = _rh["window_disputes"]
        check(len(_dis) == 1 and _dis[0]["implied_by_layer_name"] != _dis[0]["implied_by_column_name"],
              f"one window where the layer's name and its rate column's name disagree ({len(_dis)})")
        check(_dis[0]["implied_by_layer_name"] == "2018-2022" and _dis[0]["rate_column"] == "Rate1721",
              "the 2018-2022 layer whose rate column is called Rate1721")
        _flagged = {r["window"] for r in _reads if r.get("window_disputed")}
        check(_flagged == {"2018-2022"},
              f"and only that window's readings carry the flag ({sorted(_flagged)})")
        # Rate2025 names an end year, not a 2020-2025 span — the fix for a
        # false disagreement this check itself raised on the first run.
        import build_subsidence as _bs                            # noqa: E402
        check(_bs._years_in("Rate2025") is None and _bs._years_in("Rate2024") is None,
              "a four-digit plausible year names one year, not a two-year span")
        check(_bs._years_in("Rate1721") == "2017-2021" and _bs._years_in("AGOL_SubsRate18_22") == "2018-2022",
              "while 1721 and 18_22 do name spans")
        _sdc = _slgw.LINES["subsidence"]({"location.lat": 29.7604, "location.lon": -95.3698,
                                          "parcel.county": "Harris"}) if "subsidence" in _slgw.LINES else None
        if _sdc and "earlier windows" in _sdc:
            check("not separate measurements" in _sdc,
                  "the line says the earlier windows are not separate measurements")
            check("disagree about which years" in _sdc,
                  "and names the window whose two labels disagree")
    _auth = _sm.get("authorities_check") or {}
    if _auth:
        check(_auth["fee_in_the_layer"] is False and len(_sub["water_authorities"]) == _auth["authorities"],
              f"{_auth['authorities']} regional water authorities, and the layer carries no fee column")
        check("has not been read here" in _auth["note"],
              "so what an authority charges to pump is recorded as unread, not guessed")
    _cum = _sm.get("cumulative_check") or {}
    if _cum:
        check(_cum["unit"] is None and _cum["unit_stated_by_the_source"] is False,
              "the cumulative-subsidence contours carry no unit and none is invented")
        check(_cum["lines"] == len(_sub["cumulative_contours"]) > 0,
              f"{_cum['lines']} contour lines stored")
        check("are not a surface" in _cum["note"] and "nothing parcel-facing" in _cum["note"],
              "and the store says open contours are not a surface and nothing parcel-facing reads them")

# ---- the districts' own rules documents: what the crawler found, and the
# ---- limits of what "found nothing" is allowed to mean
#
# This store locates documents; it does not read them. The distinction that
# matters is between "this district publishes no rules we could see" and "our
# crawler could not see them". The first version of this crawler wanted the
# word "regulation" and so walked past Coastal Plains GCD's "Regulatory Info"
# page, which carries its rules — and recorded the district as having no
# candidate. The tests below pin the vocabulary that mistake cost, and pin the
# store to saying what a silence means.
import build_district_rule_docs as _drd                           # noqa: E402
for _lbl in ("Regulatory Info", "Governing Documents", "Permitting", "Policies",
             "District Rules", "Legal Notices", "Bylaws", "Management Plan"):
    check(bool(_drd.RULES_PAGE.search(_lbl)),
          f"a page a district labels {_lbl!r} is one the crawl follows")
for _lbl in ("Board of Directors", "Contact Us", "Water Levels", "Newsletter"):
    check(not _drd.RULES_PAGE.search(_lbl),
          f"while {_lbl!r} is not")
for _lbl in ("Agenda", "Board Minutes", "2024 Budget", "Permit Application"):
    check(bool(_drd.SKIP_TEXT.search(_lbl)),
          f"and a document called {_lbl!r} is not a rules candidate")
check(not _drd.SKIP_TEXT.search("CPGCD Rules and Bylaws"),
      "while the document that exposed the defect still passes the skip list")
# the few pages a crawl may fetch go to the strongest names first
check(_drd._page_rank("/district-rules/", "District Rules") == 0
      < _drd._page_rank("/regulatory-info/", "Regulatory Info")
      < _drd._page_rank("/documents/", "Documents"),
      "a page that says rules outranks a rules-adjacent one, which outranks a generic one")

_drdp = os.path.join(_REPO, "data", "water", "district_rule_docs.json")
if os.path.exists(_drdp):
    with open(_drdp, encoding="utf-8") as _fh:
        _drds = json.load(_fh)
    _dmeta, _dd = _drds["meta"], _drds["districts"]
    check(_dmeta["authorities_looked_at"] == len(_dd) > 0,
          f"every authority looked at is in the store ({len(_dd)})")
    check("NOTHING IS DOWNLOADED" in _dmeta["method"] and "no rule is extracted" in _dmeta["method"],
          "the store says plainly that it downloaded nothing and extracted no rule")
    check("not that the district publishes no rules" in _dmeta["with_no_candidate_means"],
          "and that finding no candidate is a fact about this crawl, not about the district")
    _docs = [d for r in _dd.values() for d in (r.get("documents") or [])]
    check(_docs and all(d.get("found_on") and d["url"].startswith("http") for d in _docs),
          f"every candidate keeps the page it was found on ({len(_docs)} candidates)")
    check(all("link_text" in d and "names_itself_rules" in d for d in _docs),
          "and the district's own link text beside the claim that it is rules")
    # a district the crawl could not reach is recorded with its reason, never
    # as a district without rules
    _unreach = [r for r in _dd.values() if not r.get("reachable")]
    check(all(r.get("reason") for r in _unreach),
          f"each unreachable site says why ({len(_unreach)} of {len(_dd)})")
    check(len(_unreach) == len(_dmeta["unreachable"]),
          "and the summary counts exactly those")
    # the regression itself, against the district that exposed it
    _cp = _dd.get("Coastal Plains Groundwater Conservation District")
    if _cp and _cp.get("reachable"):
        _named = [d for d in _cp["documents"] if d["names_itself_rules"]]
        check(any("CPGCD-Rules.pdf" in d["url"] for d in _named),
              "Coastal Plains' own rules document is found, from the page its menu calls Regulatory Info")
        check(len({p["url"] for p in _cp["pages"]}) == len(_cp["pages"]),
              "and no page is fetched twice because three menus link to it")

# ---- reported wastewater discharge across fiscal years
#
# Three federal fiscal years are held. The headline is the newest CLOSED one,
# because a year still running holds fewer monitoring periods and its mean is
# a different kind of number. The years are listed and never differenced: in
# this data a year can show a higher mean because the permittee reported two
# periods instead of twelve, which is not a change in discharge.
_dmrp = os.path.join(_REPO, "data", "water", "dmr_flows.json")
if os.path.exists(_dmrp):
    with open(_dmrp, encoding="utf-8") as _fh:
        _dmrs = json.load(_fh)
    _dme, _dmo = _dmrs["meta"], _dmrs["outfalls"]
    import build_dmr_flows as _bdmr                                # noqa: E402
    import datetime as _dtm                                        # noqa: E402
    check(_bdmr.closed(2025, _dtm.date(2026, 9, 16)) and not _bdmr.closed(2026, _dtm.date(2026, 9, 16)),
          "a fiscal year is closed once its last monitoring period has passed, and FY2026 has not on 2026-09-16")
    check(_bdmr.closed(2026, _dtm.date(2026, 10, 1)),
          "and is closed the day after it ends")
    check("not a final one" in _dme["what_closed_means"],
          "the store says a closed year is still not a final one — ECHO refreshes it weekly")
    check(_dme["headline_fiscal_year"] in _dme["closed_fiscal_years"],
          f"the headline year is a closed one (FY{_dme['headline_fiscal_year']})")
    check(_dme["headline_fiscal_year"] == max(_dme["closed_fiscal_years"]),
          "and the newest closed one")
    check(set(_dme["closed_fiscal_years"]) | set(_dme["open_fiscal_years"]) == set(_dme["fiscal_years"]),
          f"every year held is one or the other ({_dme['fiscal_years']})")
    _multi = [s for s in _dmo.values() if len(s.get("years") or {}) > 1]
    check(len(_multi) > 100, f"most outfalls report in more than one year ({len(_multi)} of {len(_dmo)})")
    check(_dme["outfalls_any_year"] == len(_dmo) >= _dme["outfalls"],
          f"the store holds every outfall seen in any year ({_dme['outfalls_any_year']}), "
          f"not only the headline year's ({_dme['outfalls']})")
    # the headline summary is that year's, not a blend of years
    _hy = str(_dme["headline_fiscal_year"])
    _blend = [k for k, s in _dmo.items()
              if _hy in (s.get("years") or {}) and s.get("avg") != s["years"][_hy].get("avg")]
    check(not _blend,
          f"an outfall's headline figures are exactly its headline year's, never averaged across years ({len(_blend)})")
    import dmrflow as _dmf                                         # noqa: E402
    _dmf.reload()
    _k = next((k for k, s in _dmo.items() if len(s.get("years") or {}) > 1 and s.get("avg")), None)
    if _k:
        _pid, _of = _k.split("/")
        _hc = _dmf.history_clause(_pid, _of)
        check("not a trend" in _hc, "the line offers the other years without calling them a trend")
        check(f"FY{_hy}" not in _hc, "and does not repeat the headline year it already said")
        if _dme["open_fiscal_years"]:
            _open = _dme["open_fiscal_years"][0]
            if str(_open) in _dmo[_k]["years"]:
                check("still running" in _hc,
                      f"a fiscal year still running is named as one (FY{_open})")

# ---- the districts' rules, read and encoded
#
# The danger this block guards is one mistake: a per-acre number lifted out of
# a rules PDF and stored as a production cap when the district says it is not
# one. Sterling County's rules state a 3 acre-feet-per-acre figure and then say
# in terms that it "is not intended to be considered an indicator of the amount
# of water to be authorized or permitted" — a regex would have encoded it.
import yaml as _yrul                                               # noqa: E402
_rulp = os.path.join(_REPO, "data", "water", "district_rules.yaml")
with open(_rulp, encoding="utf-8") as _fh:
    _ruls = (_yrul.safe_load(_fh) or {}).get("districts") or {}
check(len(_ruls) >= 20, f"{len(_ruls)} districts have their rules encoded")
_ver = {k: v for k, v in _ruls.items() if v.get("status") == "VERIFIED"}
check(all(v.get("source_title") and (v.get("as_of") or v.get("undated")) for v in _ver.values()),
      f"every VERIFIED value names its document and either that document's date or why it has none ({len(_ver)})")
# One rules document carries no year at all. Saying so beats inventing a date
# or quietly dropping the district.
_und = {k: v for k, v in _ver.items() if not v.get("as_of")}
check(all("re-checked" in (v.get("undated") or "") for v in _und.values()),
      f"an undated document says its vintage is unknown and asks to be re-checked ({len(_und)})")
# A rule number in the basis is the standard for what this pass encodes. It is
# not universal: two earlier entries were read from a rules PDF and from a
# district's own drought page and cite the document without a rule number,
# which the schema's own definition of VERIFIED allows.
_numbered = [k for k, v in _ver.items()
             if _re.search(r"(Rule|Section|Definitions|\u00a7)\s*[\d(]", v.get("basis") or "")]
check(len(_numbered) >= 9, f"{len(_numbered)} of the {len(_ver)} VERIFIED values quote a numbered rule")
for _k in ("Headwaters Groundwater Conservation District", "Cow Creek Groundwater Conservation District",
           "Duval County Groundwater Conservation District", "Trinity Glen Rose Groundwater Conservation District"):
    if _k in _ruls:
        check(_k in _numbered, f"{_k.split(' Groundwater')[0]}'s value quotes the rule number it came from")
# a cap is a ceiling, never a grant
_cap = {k: v for k, v in _ruls.items() if v.get("production_limit_afy_per_acre")}
check(all(v.get("production_limit_afy_per_acre") > 0 for v in _cap.values()),
      f"{len(_cap)} districts state a per-acre ceiling, all positive")
# the figure that is not a cap
_st = _ruls.get("Sterling County Underground Water Conservation District")
if _st:
    check(_st["production_limit_afy_per_acre"] is None and _st["status"] == "NO_CAP",
          "Sterling County's rules set no per-acre cap, so none is recorded")
    check(_st.get("permit_threshold_afy_per_acre") == 3.0,
          "its 3 af/ac figure is kept as a permit threshold instead of being dropped")
    check("not intended to be considered an indicator" in _st["basis"],
          "quoting the district's own sentence that the figure is not what will be permitted")
    check("not a cap" in (_st.get("permit_threshold_means") or ""),
          "and the field says plainly that a threshold is not a cap")
# a gallons-per-acre rule converted to acre-feet keeps its arithmetic honest
_hw = _ruls.get("Headwaters Groundwater Conservation District")
if _hw:
    check(abs(_hw["production_limit_afy_per_acre"] - 80000.0 / 325851.0) < 0.001,
          f"Headwaters' 80,000 gallons per acre per year is {_hw['production_limit_afy_per_acre']} af/ac, "
          "the conversion the basis shows")
    check("80,000 gallons per acre per year" in _hw["basis"],
          "with the district's own figure and unit kept beside the converted one")
    check("do not automatically receive the maximum" in (_hw.get("not_an_entitlement") or ""),
          "and the district's own words that a permit does not automatically get the cap")

# A per-acre figure in a rules document can be four different things, and the
# store keeps them apart by field rather than by hoping the reader notices.
_cc = _ruls.get("Colorado County Groundwater Conservation District")
if _cc:
    check(_cc["production_limit_afy_per_acre"] == 1.0
          and _cc.get("grandfathered_ceiling_afy_per_acre") == 10.5,
          "Colorado County's operating-permit limit is 1.0 af/ac and its grandfathered ceiling 10.5, kept apart")
    check("not a quantity a new applicant may ask for" in _cc["grandfathered_ceiling_means"],
          "and the larger figure says it is not available to a new applicant")
_bw = _ruls.get("Brewster County Groundwater Conservation District")
if _bw:
    check(_bw["production_limit_afy_per_acre"] is None and _bw["status"] == "NO_CAP",
          "Brewster caps production in aggregate against the DFC, so no per-acre value is recorded")
    check("cannot be divided by acreage" in _bw["aggregate_not_per_acre"],
          "and the store says an aggregate ceiling cannot be divided by acreage to size a well")
_bz = _ruls.get("Brazoria County Groundwater Conservation District")
if _bz:
    check("not limited" in _bz["basis"] and _bz["production_limit_afy_per_acre"] is None,
          "Brazoria's own rule says aggregate production is not limited")
    check("not a guarantee of one tomorrow" in _bz["not_unlimited"],
          "and null is stopped from reading as unlimited: the Board reserves the limit for later")
_eaa = _ruls.get("Edwards Aquifer Authority")
if _eaa:
    check(_eaa["production_limit_afy_per_acre"] is None,
          "the EAA's per-acre figures are not recorded as a production cap")
    check("rebuttably presumed to constitute beneficial use" in _eaa["basis"],
          "because one is a beneficial-use presumption")
    check("acquiring existing permitted rights" in _eaa["not_a_district_cap"],
          "and the other distributes rights that already exist in a capped, transferable regime")
_ctx = _ruls.get("Central Texas Groundwater Conservation District")
if _ctx:
    _by = _ctx["production_limit_by_aquifer_afy_per_acre"]
    check(_ctx["production_limit_afy_per_acre"] == _by["any other aquifer"] == 0.5
          and _by["Ellenburger-San Saba"] == 1.0,
          "Central Texas sets a different ceiling per aquifer; the scalar is the one that applies most widely")
    check("LESSER" in _ctx["basis"],
          "and the rule makes it the lesser of two amounts, not the amount granted")

# Five kinds of per-acre figure now, and each district's is the kind its own
# rules make it. Kimble's 2.0 triggers a hydrogeological report; Pecan Valley's
# 0.5 attaches monitoring conditions above which the Board may still authorise
# more. Neither is a ceiling, and neither is recorded as one.
for _k, _f in (("Kimble County Groundwater Conservation District", "permit_threshold_afy_per_acre"),
               ("Pecan Valley Groundwater Conservation District", "conditions_threshold_afy_per_acre")):
    _r = _ruls.get(_k)
    if _r:
        check(_r["production_limit_afy_per_acre"] is None and _r["status"] == "NO_CAP",
              f"{_k.split(' County')[0]}'s per-acre figure is not recorded as a production cap")
        check(_r.get(_f) is not None, f"and is kept in {_f} instead of being dropped")
_pv = _ruls.get("Pecan Valley Groundwater Conservation District")
if _pv:
    check("neither a cap nor a quantity granted" in _pv["conditions_threshold_means"],
          "Pecan Valley's threshold says it is the point at which conditions attach")
_md = _ruls.get("Medina County Groundwater Conservation District")
if _md:
    _mb = _md["production_limit_by_aquifer_afy_per_acre"]
    check(_mb["Carrizo-Wilcox"] == 2.0 and _mb["Trinity"] == 1.0
          and _md["production_limit_afy_per_acre"] == 0.5,
          "Medina's allocation differs by aquifer, and the scalar is the residual case")
    check("no per-acre figure at all" in _md["leona_gravel_note"],
          "and the Leona Gravel case, which sets no per-acre figure, says so rather than borrowing one")
_su = _ruls.get("Sutton County Underground Water Conservation District")
if _su:
    check(_su["production_limit_afy_per_acre"] == 1.0
          and "LOWER of the well's tested capability" in _su["not_an_entitlement"],
          "Sutton's one acre-foot per acre is the upper of two bounds, the other being the well test")
    check("not something a new applicant may ask for" in _su["historical_use_exception"],
          "and its historical-use exception is marked as an existing-use allowance")

# A rate per acre and a volume per acre are different units, and whether they
# say the same thing is arithmetic, not assumption.
_GAL_AF, _MIN_YR = 325851.0, 525600.0
for _k in ("Llano Estacado Underground Water Conservation District",
           "South Plains Underground Water Conservation District"):
    _r = _ruls.get(_k)
    if _r:
        _eq = _r["rate_limit_gpm_per_acre"] * _MIN_YR / _GAL_AF
        _vol = _r["production_limit_afy_per_acre"]
        check(_vol <= _eq + 0.01,
              f"{_k.split(' Underground')[0]}'s volume limit does not exceed its own rate limit run flat out "
              f"({_vol} vs {_eq:.2f} af/ac)")
_le = _ruls.get("Llano Estacado Underground Water Conservation District")
if _le:
    check(abs(_le["production_limit_afy_per_acre"] - 10.0 * _MIN_YR / _GAL_AF) < 0.01,
          "Llano Estacado's 16.13 af/ac is exactly its 10 gpm/ac run continuously — one limit in two units")
    check("neither is a second, looser ceiling" in _le["rate_and_volume_are_one_limit"],
          "and the store says so, so the pair is not read as two separate allowances")
_sp = _ruls.get("South Plains Underground Water Conservation District")
if _sp:
    check(_sp["production_limit_afy_per_acre"] < 5.0 * _MIN_YR / _GAL_AF / 1.5,
          "South Plains' volume limit binds well below its rate limit's annual equivalent")
    check("would double what may actually be produced" in _sp["volume_binds_below_the_rate"],
          "and the store warns that sizing from the rate alone overstates it")
_fa = _ruls.get("Fayette County Groundwater Conservation District")
if _fa:
    check(_fa["status"] == "REPORTED" and "not the adopted rules text" in _fa["why_not_verified"],
          "a figure read from the district's own summary is REPORTED, not VERIFIED, and says why")

import fetch_district_rules as _fdr                                # noqa: E402
check(bool(_fdr.TOC.search("3-4.8. APPLICABILITY ................ 116")),
      "a contents line is recognised as one")
check(not _fdr.TOC.search("the total maximum production limit is 0.7 acre-feet/acre/year"),
      "while a rule is not")
check(bool(_fdr.DEFN.search("“Maximum Production Capacity” - the maximum production capacity")),
      "a defined term is recognised, because a topic word often falls inside the term itself")
check(_fdr._rank("production_limit", "x ....... 12", "")[0]
      > _fdr._rank("production_limit", "shall not exceed 0.7 acre-feet/acre/year", "")[0],
      "so a contents line ranks below a rule that states a figure")
_pasp = os.path.join(_REPO, "data", "water", "district_rule_passages.json")
if os.path.exists(_pasp):
    with open(_pasp, encoding="utf-8") as _fh:
        _pas = json.load(_fh)
    check("No value moves from this file to that one automatically" in _pas["meta"]["nothing_is_encoded_here"],
          "the passage store says no value reaches the rules file automatically")
    check("lead, not a citation" in _pas["meta"]["what_a_passage_is_not"],
          "and that the rule number beside a passage is a lead, not a citation")
    # The per-acre detector, and the four shapes that defeated the first one.
    # It found 6 documents where 20 state a quantity per acre, because a
    # fraction, a spelled-out number, or an adjective between "per" and "acre"
    # all slipped past a pattern that wanted the figure touching the word.
    for _t in ("0.7 acre-feet/acre/year", "1 acre-foot per Contiguous Controlled Acre",
               "1/2 acre-foot per surface acre", "80,000 gallons per acre per year",
               "two acre-feet of water per contiguous acre"):
        check(bool(_fdr.PER_ACRE.search(_t)), f"a district writing {_t!r} is found")
    check(not _fdr.PER_ACRE.search("a well within 100 feet of the acreage"),
          "while ordinary prose about acreage is not a per-acre quantity")
    # A document can call itself rules and be a proposal. The invariant that
    # matters: nothing encoded may rest on one.
    _flagged = set(_pas["meta"]["looks_like_a_draft"])
    check(not (set(_ruls) & _flagged),
          f"no encoded district rests on a document flagged as a draft ({len(_flagged)} flagged)")
    check("a suggestion, not law" in _pas["meta"]["a_draft_is_not_a_rule"],
          "and the store says a proposal carrying an outside commenter's redlines is not law")
    check("not proof of adoption" in _pas["meta"]["a_draft_is_not_a_rule"],
          "while an unflagged document is not thereby proved adopted")
    check(bool(_fdr.DRAFT.search("2026 Proposed Rules of the District")),
          "a title saying Proposed Rules is recognised")
    # the body of an adopted rulebook describes how rules get proposed, so the
    # check reads the title and the link, never the body
    check(not _fdr.draft_marks("\f".join(["RULES OF THE DISTRICT\nAdopted May 2025",
                                          "notice of proposed rules shall be published"]), "District Rules", "/rules.pdf"),
          "while an adopted rulebook whose body explains proposing rules is not flagged")
    check(_pas["meta"]["with_a_per_acre_quantity"] >= 20,
          f"{_pas['meta']['with_a_per_acre_quantity']} of the read documents state a quantity per acre")
    check("not production caps" in _pas["meta"]["a_per_acre_quantity_is_not_a_cap"],
          "and the store says several of those figures are not caps at all")

# ---- the Coastal Bend four: one figure per rule, and the bigger one is not the limit
#
# Victoria, Calhoun, Refugio and Texana share a consultant and share a rulebook
# almost word for word. Two things in it are easy to get wrong and expensive to
# get wrong, so they are held here rather than trusted to a note.
_cb = ["Victoria County Groundwater Conservation District",
       "Calhoun County Groundwater Conservation District",
       "Refugio Groundwater Conservation District",
       "Texana Groundwater Conservation District"]
_have = [n for n in _cb if n in _ruls]
check(len(_have) == 4, f"the four Coastal Bend districts are encoded ({len(_have)} of 4)")
for _n in _have:
    _r = _ruls[_n]
    check(_r.get("production_limit_afy_per_acre") == 0.50,
          f"{_n.split()[0]}'s ceiling is the half acre-foot its Rule 6.1.x(2) sets, not the larger figure")
    # 6.1.3(4) allows 0.75 per WELL against the acreage surrounding that well.
    # It is the larger number and the wrong one to size a project on.
    check(_r.get("per_well_within_a_system_afy_per_acre") == 0.75,
          "and the per-well sub-allocation is kept in its own field")
    check(_r["per_well_within_a_system_afy_per_acre"] > _r["production_limit_afy_per_acre"],
          "which is larger than the system ceiling, which is exactly why it is not the system ceiling")
    check("not a higher entitlement" in _r.get("per_well_figure_is_not_the_system_ceiling", ""),
          "and the store says in terms that the larger figure is not an entitlement")
    check("deep-saline" in _r.get("excluded_from_the_cap", "").lower(),
          "the deep-saline exclusion in the rule's own words is recorded")
    check("not read" in _r.get("excluded_from_the_cap", ""),
          "and nothing is claimed about what a deep-saline permit may produce")
    check(_r.get("status") == "VERIFIED" and _r.get("as_of", "").startswith("2024-10"),
          f"{_n.split()[0]} is VERIFIED against a rulebook adopted in October 2024")
# A rate per foot of separation is not a rate per acre, and must not be
# converted into one: it depends on where the well is placed.
_sep = [n for n in _have if _ruls[n].get("rate_limit_gpm_per_foot_of_separation")]
check(len(_sep) == 4, "each records the one gallon per minute per foot of boundary separation")
check(all("cannot be converted to a per-acre figure" in _ruls[n]["a_setback_rate_is_not_a_per_acre_rate"]
          for n in _sep),
      "and says that a setback-driven rate cannot be turned into a per-acre one")
# The 100 gpm/acre clause is real but never binds; the arithmetic is recomputed
# here rather than taken from the note.
_GAL_AF2, _MIN_YR2 = 325851.0, 525600.0
for _n in _have:
    _eq = _ruls[_n]["rate_limit_gpm_per_acre"] * _MIN_YR2 / _GAL_AF2
    check(_eq > 100 * _ruls[_n]["production_limit_afy_per_acre"],
          f"{_n.split()[0]}'s 100 gpm/acre clause ({_eq:,.0f} af/ac a year run flat out) is orders above "
          f"its {_ruls[_n]['production_limit_afy_per_acre']} af/ac volume cap, so the volume is what binds")
# An adopted rulebook whose footer still says "proposed" is recorded as adopted,
# with the discrepancy named — the cover page and prologue carry the adoption.
check(all("ADOPTED" in _ruls[n].get("footer_says_proposed", "") for n in _have),
      "and each names the footer that still calls the adopted rulebook a proposed revision")

# ---- the directory's rules status agrees with the rules file
#
# gcd_directory.json stores each authority's rules_status, stamped when it was
# built. The build fetches TWDB, so encoding a district's rules does not refresh
# it, and for four districts this file reported NOT_RESEARCHED after their rules
# had been read and quoted. Every document generated from the directory carried
# that number. --restamp fixes it offline; this holds the two in agreement so a
# stale count is a failure rather than a quiet understatement.
with open(os.path.join(_REPO, "data", "water", "gcd_directory.json"), encoding="utf-8") as _fh:
    _dir = json.load(_fh)
_dnorm = lambda _t: _re.sub(r"[^a-z0-9]+", "", (_t or "").lower())
_rule_by_norm = {_dnorm(_k): _k for _k in _ruls}
_stale = []
for _a in _dir["districts"]:
    _k = (_rule_by_norm.get(_dnorm(_a["name"]))
          or _rule_by_norm.get(_dnorm((_a.get("overlay") or {}).get("short_name") or "")))
    _want = _ruls[_k].get("status") if _k else "NOT_RESEARCHED"
    if _a.get("rules_status") != _want:
        _stale.append(f"{_a['name']}: directory says {_a.get('rules_status')}, rules file says {_want}")
check(not _stale,
      f"every authority's rules_status matches data/water/district_rules.yaml "
      f"({len(_stale)} stale: {_stale[:3]}) — re-run build_gcd_directory.py --restamp")
check(not _dir["meta"].get("rules_matching_no_authority"),
      f"and no encoded district matches a name the directory does not carry "
      f"({_dir['meta'].get('rules_matching_no_authority')}) — a rule held by nobody reaches no parcel")
# rules_held counts authorities whose rules were actually got hold of. Both
# NOT_RESEARCHED and SOURCE_INCOMPLETE are open: in the first nobody looked, in
# the second what was found could not answer the question. Neither is coverage.
check(_dir["meta"]["rules_held"] == sum(1 for _a in _dir["districts"]
                                        if _a["rules_status"] not in ("NOT_RESEARCHED", "SOURCE_INCOMPLETE")),
      f"and the headline count is the number of authorities actually held ({_dir['meta']['rules_held']}), "
      f"with a read-but-incomplete source counted as open rather than as coverage")

# ---- Reeves County: a cap bounded by the well, and a larger historic figure with no number
_rv = _ruls.get("Reeves County Groundwater Conservation District") or {}
check(_rv.get("production_limit_afy_per_acre") == 6.00 and _rv.get("status") == "VERIFIED",
      "Reeves County's Rule 11.A cap is six acre-feet per contiguous acre, read from the rules")
check("no greater than the amount the well(s) subject to the permit are capable of producing"
      in _rv.get("bounded_by_the_well", ""),
      "and the rule's own sentence binding it to what the wells can actually yield is quoted")
# The historic-use allowance goes ABOVE the cap but has no stated figure. Inventing
# one, or leaving the cap looking like the ceiling for everyone, are both wrong.
check("not available to a new applicant" in _rv.get("grandfathered_above_the_cap", ""),
      "the historic-use allowance above the cap is marked as unavailable to a new applicant")
check(not any(k.startswith("grandfathered_ceiling") for k in _rv),
      "and carries no invented number, because the rules state none — it is whatever was historically used")
# Threshold and cap coincide here; elsewhere they do not, so the store says so.
check(_rv.get("permit_threshold_afy_per_acre") == _rv.get("production_limit_afy_per_acre")
      and "not true of every district" in _rv.get("permit_threshold_means", ""),
      "its evidence threshold and its cap are the same figure, and the store says that is not the general case")
check("in lieu" in _rv.get("utility_basis_may_not_be_acreage", ""),
      "and a retail public water utility may be permitted on service area instead of acreage")

# ---- a limit per use, and a limit per aquifer layer
_wg = _ruls.get("Wintergarden Groundwater Conservation District") or {}
check(_wg.get("production_limit_afy_per_acre") == 2.50,
      "Wintergarden's cumulative Rule 7.2(f) ceiling is two and a half acre-feet per contiguous acre")
_byuse = _wg.get("production_limit_by_use_afy_per_acre") or {}
check("public_water_system" in _byuse and _byuse["public_water_system"] is None,
      "and a public water system is present with a null, because Rule 7.2(d) permits it on demonstrated "
      "need — a null that says 'not set by acreage', not a missing key")
check("350 gallons per day per connection" in _wg.get("public_water_system_is_not_per_acre", ""),
      "the allocation that replaces acreage for a municipal supply is quoted")
check(all(v == 2.50 for k, v in _byuse.items() if v is not None),
      f"and every use that IS set by acreage carries the same figure ({sorted(_byuse)})")
check("economically necessary" in _wg.get("not_an_entitlement", ""),
      "with the district's words that an industrial permit gets what is economically necessary, up to that maximum")

_mm = _ruls.get("McMullen Groundwater Conservation District") or {}
check(_mm.get("production_limit_afy_per_acre") == 0.50,
      "McMullen's Rule 11(b) limit is half an acre-foot per acre")
check("per AQUIFER LAYER" in _mm.get("per_aquifer_layer", ""),
      "and the store says that figure is counted per aquifer layer, not per tract")
check("understates" in _mm.get("per_aquifer_layer", "") and "overstates" in _mm.get("per_aquifer_layer", ""),
      "naming both ways of getting it wrong, because a stackable limit fails in either direction")
# 10 gpm/acre governs the pump; the year is capped 32x lower. Recomputed, not asserted.
_eq3 = _mm["rate_limit_gpm_per_acre"] * 525600.0 / 325851.0
check(_eq3 > 30 * _mm["production_limit_afy_per_acre"],
      f"its 10 gpm/acre drilling limit ({_eq3:.2f} af/ac run flat out) is far above the annual half acre-foot, "
      f"so the volume binds and the rate sizes the pump")

# ---- Kenedy County: the district's unit is not this file's unit
_kd = _ruls.get("Kenedy County Groundwater Conservation District") or {}
check(abs((_kd.get("production_limit_afy_per_acre") or 0) - 0.6 / 12.0) < 1e-9,
      "Kenedy County's 0.6 acre-INCH per acre is stored as 0.05 acre-feet, the conversion recomputed here")
check("twelvefold" in _kd.get("unit_as_written", "") and "acre-inch" in _kd.get("unit_as_written", "").lower(),
      "and the store keeps the district's own unit beside it, naming the error the conversion prevents")
check(abs((_kd.get("interim_limit_afy_per_acre") or 0) - 0.75 / 12.0) < 1e-9,
      "its superseded interim limit is converted the same way")
check("superseded" in _kd.get("interim_limit_means", ""),
      "and marked superseded rather than offered as an alternative reading")
check("re-checked against the district" in _kd.get("recalculated_from_the_mag", ""),
      "the figure derived from the Modeled Available Groundwater says it has a shelf life")
# Every per-acre value in the file is acre-feet. A district writing another unit
# must convert; this catches a raw figure carried across in the district's unit.
_units = [n for n, r in _ruls.items() if r.get("unit_as_written") and r.get("production_limit_afy_per_acre")]
check(all("acre-feet" in _ruls[n]["unit_as_written"] for n in _units),
      f"every district stating its limit in another unit records the conversion to acre-feet ({len(_units)})")

# ---- a NO_CAP that was read, not inferred
#
# Every district recorded NO_CAP must say what was read and why null is not
# "unlimited". The danger in this tier is silence: a district whose rules were
# never opened looks identical to one whose rules genuinely set no figure.
_nocap = {n: r for n, r in _ruls.items() if r.get("status") == "NO_CAP"}
check(all(r.get("basis") for r in _nocap.values()),
      f"every NO_CAP district says what was read to reach it ({len(_nocap)})")
check(all(r.get("production_limit_afy_per_acre") is None for r in _nocap.values()),
      "and none of them carries a per-acre figure in the field a cap would use")
_kn = _ruls.get("Kinney County Groundwater Conservation District") or {}
check("may amend from time to time the limit on total annual production" in _kn.get("basis", ""),
      "Kinney County's aquifer-based clause is quoted as the enabling power it is, not as a limit")
check("does not mean a permit may produce without limit" in _kn.get("not_unlimited", ""),
      "and its null is stopped from reading as unlimited")
check("neither of which was read here" in _kn.get("where_the_figure_would_live", ""),
      "with the store saying where a current figure would live and that it was not read")

# ---- Hemphill County: per-acre figures that bind an irrigator and nobody else
_hm = _ruls.get("Hemphill County Underground Water Conservation District") or {}
_duty = _hm.get("irrigation_water_duty_afy_per_acre") or {}
check(_hm.get("production_limit_afy_per_acre") is None and len(_duty) >= 9,
      f"Hemphill's crop water duties are held ({len(_duty)}) without any of them becoming a production cap")
check(max(_duty.values()) == 3.0 and min(_duty.values()) == 0.5,
      "the duties span alfalfa's 3 acre-feet per acre down to sunflowers' half")
check("cannot claim any of these figures" in _hm.get("a_water_duty_is_not_a_production_cap", ""),
      "and the store says a non-irrigation user cannot claim them")
check("alfalfa allowance as a general entitlement" in _hm.get("a_water_duty_is_not_a_production_cap", ""),
      "naming the specific error — the largest duty read as the district's limit")
# A permit is the LEAST of five bounds; two of them cannot be expressed per acre
# at all, and one cannot be known from the rules.
check(_hm.get("rate_limit_gpm_per_well") == 2000.0
      and "does not scale with the tract" in _hm.get("rate_is_per_well_not_per_acre", ""),
      "its 2,000 gpm ceiling is recorded as per-well, not per-acre")
check("not knowable from the rules alone" in _hm.get("decline_rate_bound", ""),
      "and the 1%-of-saturated-thickness bound says what a tract may produce cannot be read off the rules")
check(_hm.get("exempt_gpd") == 50000 and "whichever is LESS" in _hm.get("exempt_note", ""),
      "its 50,000 gpd exemption is above the statutory floor and is a ceiling, not an allowance")

# ---- Barton Springs: an aggregate ceiling that is already spent
_bs = _ruls.get("Barton Springs/Edwards Aquifer Conservation District") or {}
check(_bs.get("production_limit_afy_per_acre") is None and "16.0 cfs" in _bs.get("basis", ""),
      "Barton Springs is capped in aggregate against the modelled available groundwater, not per acre")
# The district states 2.0 cfs as 471,778,000 gallons a year. Recompute rather
# than repeat it: a cfs figure carried across as acre-feet would be nonsense.
_gal = 2.0 * 86400 * 365 * 7.4805
check(abs(_gal - 471_778_000) / 471_778_000 < 0.001,
      f"its own 2.0 cfs = 471,778,000 gal/yr checks out against the arithmetic ({_gal:,.0f})")
check("cannot be divided by acreage" in _bs.get("aggregate_not_per_acre", ""),
      "and the store says an aggregate ceiling cannot be divided by acreage to size a well")
check("not headroom available to a new applicant" in _bs.get("aggregate_is_already_allocated", ""),
      "the 14 cfs tier is marked as counting existing permits and exempt use, not spare capacity")
check("Aquifer Storage and Recovery" in _bs.get("aggregate_is_already_allocated", ""),
      "and the 2 cfs reservation says what narrow purpose it is held for")
check("Rules 1-4 only" in _bs.get("read_only_volume_one", ""),
      "the record says it covers one volume of the rules, not the whole set")
# A part must never be presented as the whole: anything scoped that way says so.
_partial_reads = [n for n, r in _ruls.items() if r.get("read_only_volume_one")]
check(all("was not read" in _ruls[n]["read_only_volume_one"] for n in _partial_reads),
      f"every partially-read rule set names what was not read ({len(_partial_reads)})")

# ---- a part of a rule set is not a rule set
#
# Comal Trinity publishes its rules one chapter at a time and only two chapters
# were found, neither carrying a production provision. That is not NO_CAP: no
# document was read that could set a cap. SOURCE_INCOMPLETE says so, and the
# headline coverage count must not absorb it.
_inc = {n: r for n, r in _ruls.items() if r.get("status") == "SOURCE_INCOMPLETE"}
check(_inc, f"the incomplete-source tier exists and is used ({sorted(_inc)})")
for _n, _r in _inc.items():
    check(_r.get("production_limit_afy_per_acre") is None and _r.get("why_not_researched"),
          f"{_n.split()[0]} carries no figure and says why its null is the absence of a document")
    check("not the absence of a rule" in _r.get("why_not_researched", ""),
          "distinguishing a missing document from a missing rule")
    check(_r.get("what_would_close_it"),
          "and says what would close it")
check(all(r.get("status") != "NO_CAP" for r in _inc.values()),
      "and none of them is filed as NO_CAP, which would claim the rules were read and set none")
# Coverage must not count a district whose rules nobody got hold of.
_held = _dir["meta"]["rules_held"]
_si = _dir["meta"].get("rules_source_incomplete", 0)
check(_held == sum(1 for _a in _dir["districts"]
                   if _a["rules_status"] not in ("NOT_RESEARCHED", "SOURCE_INCOMPLETE")),
      f"the directory's rules_held excludes the incomplete sources ({_held} held, {_si} incomplete)")
check(_si == len(_inc), f"and counts them separately ({_si})")

# ---- an exemption restated in another unit is still the statutory floor
_nt = _ruls.get("Northern Trinity Groundwater Conservation District") or {}
check(_nt.get("exempt_gpd") == 25000 and "17.36" in _nt.get("exempt_note", ""),
      "Northern Trinity's 17.36 gpm exemption is recorded as the 25,000 gpd floor it is")
check(abs(25000 / 1440 - 17.361) < 0.001,
      "and the conversion is arithmetic, not assumption: 25,000 gallons a day is 17.361 a minute")
check("as EQUIPPED" in _nt.get("exempt_note", ""),
      "with the district's test — capacity as equipped, not as operated — kept, because a throttled well "
      "is still measured by what its pump could do")

# Middle Pecos: "PRODUCTION LIMITATIONS" is a section heading, not a limit. What binds a new
# applicant here is not a ceiling on the tract but a queue: exempt use, then historic use, then
# existing production permits, and only then anything new. A NO_CAP read that stopped at the
# absent number would sell a residue as an entitlement.
_mp = _ruls.get("Middle Pecos Groundwater Conservation District") or {}
check(_mp.get("status") == "NO_CAP" and _mp.get("production_limit_afy_per_acre") is None,
      "Middle Pecos sets no per-acre production figure in its rules")
check("MAY limit" in _mp.get("basis", "") or "may limit" in _mp.get("basis", ""),
      "and the record says Rule 10.3 grants a power to limit rather than stating a limit")
_q = _mp.get("new_production_is_last_in_the_queue", "")
check(all(w in _q for w in ("exempt use", "Historic and Existing Use Permits", "existing Production Permits")),
      "the allocation queue is recorded in order: exempt use, historic use, existing production")
check("No groundwater shall be authorized for production under Production Permits if there is "
      "insufficient water availability" in _q,
      "quoting the rule that stops new production before it starts when the water is already spoken for")
check("residue" in _q,
      "and naming what is left for a new applicant a residue, not an availability the tract holds")
# 10.4(e) is the only per-acre hook in the rules, and it cuts against a newcomer rather than for one.
_w = _mp.get("where_the_figure_would_live", "")
check("may allocate to each surface acre a designated amount of groundwater" in _w,
      "the one place a per-acre figure could appear is quoted from Rule 10.4(e)")
check("more water to surface acreage recognized under existing Production Permits" in _w,
      "including that the Board may set it higher for an incumbent than for a new applicant on the same acre")
# The benchmarks are drawdown, and the numbers are in an image. Neither may be read as a volume.
check("drawdown" in _mp.get("management_zone_benchmarks", "").lower(),
      "Middle Pecos's management-zone benchmarks are recorded as drawdown thresholds")
check("no text layer" in _mp.get("benchmarks_not_extracted", ""),
      "with the threshold values themselves marked unread because the rules print them as an image")
check("GAM Task Report 10-033" in _mp.get("benchmarks_not_extracted", ""),
      "and the unread note names the report that would close it rather than guessing a figure")
check(not any(_f.startswith("drawdown_") or _f.endswith("_feet_of_drawdown") for _f in _mp),
      "no drawdown number was invented into a field while the table stays unread")
check("cannot be divided by acreage" in _mp.get("a_drawdown_threshold_is_not_a_volume", ""),
      "a drawdown threshold is recorded as not convertible to a per-acre volume")
# Three zones, all inside Pecos County, named from Rule 10.5(a).
_mz = _mp.get("management_zones", "")
check(all(z in _mz for z in ("Leon-Belding", "Bakersfield", "Coyanosa")),
      "all three management zones are named: Leon-Belding, Bakersfield, Coyanosa")
# The export ceiling is a ceiling on a fee the District may set, not a fee it charges.
_ex = _mp.get("export", "")
check("not to exceed 20 (twenty) cents for each thousand gallons" in _ex,
      "the export fee is recorded as the rule's ceiling")
check("A rate ceiling is not a rate in force" in _ex,
      "and explicitly not as the rate the District charges today")
# The 1,000 af/yr and 250 af thresholds are filing triggers. Recompute nothing to trust: assert the
# record says what they are and are not.
check(_mp.get("hydrogeological_report_threshold_afy") == 1000
      and "not entitlements" in _mp.get("report_and_test_thresholds", ""),
      "the 1,000 af/yr hydrogeological-report trigger is recorded as a filing requirement, not an entitlement")
# Rule 11.3(a)(1) restates the statutory floor; check the field matches the quoted text.
check(_mp.get("exempt_gpd") == 25000
      and "incapable of producing more than 25,000 gallons of groundwater a day" in _mp.get("exempt_note", ""),
      "and the 25,000 gpd exemption field matches the rule text quoted beside it")
check("larger than 10 acres" in _mp.get("exempt_note", ""),
      "including the tract-size condition the statutory floor carries here")
# The recharge credit is a percentage of an irrigation history, not of a new ask.
check(_mp.get("eligible_recharge_credit_pct") == 30
      and "previously put to irrigation use" in _mp.get("eligible_recharge_credit_note", ""),
      "the 30 percent Eligible Recharge Credit is tied to prior irrigation use, not to acreage")

# Permian Basin: the one district so far whose rules genuinely contain no production provision at
# all. What it does contain is two numbers that look like limits and are not — a 15%-of-saturated-
# thickness interference test, and a 40 gpm condition attached to a setback reduction.
_pb = _ruls.get("Permian Basin Underground Water Conservation District") or {}
check(_pb.get("status") == "NO_CAP" and _pb.get("production_limit_afy_per_acre") is None,
      "Permian Basin's rules carry no production figure and none was invented")
check("no production limit of any kind" in _pb.get("basis", "")
      and "The rules never test that amount against a standard" in _pb.get("basis", ""),
      "the record says the rules set no standard against which a requested amount is measured")
check("grants a maximum amount of groundwater production that is less than the amount requested"
      in _pb.get("not_unlimited", ""),
      "and quotes Rule 14(a) to show a permitted amount still exists and can be cut")
check("15% of the total saturated thickness" in _pb.get("spacing_exception_standard", ""),
      "the spacing-exception drawdown test is recorded with its own figure")
check("not a ceiling on production" in _pb.get("an_interference_standard_is_not_a_production_limit", "")
      and "cannot be converted to acre-feet" in _pb["an_interference_standard_is_not_a_production_limit"],
      "and is kept apart from a production limit, with the reason it cannot be converted")
# The 40 gpm setback condition sits above the exempt rate, which is why Rule 6(f) says "non-exempt".
_EXEMPT_GPM = 25000 / 1440.0
check(_pb.get("rate_limit_gpm_reduced_setback") == 40 > _EXEMPT_GPM,
      f"40 gpm is above the {_EXEMPT_GPM:.2f} gpm the 25,000 gpd exemption allows, so Rule 6(f) "
      "necessarily describes a permitted well — the rule's own word, recomputed rather than read")
check("cannot be converted to a per-acre figure" in _pb.get("a_setback_rate_is_not_a_per_acre_rate", ""),
      "and the 40 gpm is recorded as the price of a setback concession, not an allocation")
check("ten acres or less" in _pb.get("a_setback_rate_is_not_a_per_acre_rate", "")
      and "not available to a tract over ten acres" in _pb["a_setback_rate_is_not_a_per_acre_rate"],
      "including that it reaches only small tracts and so cannot stand for anything statewide")
# 3B(f) is the provision a residential read would otherwise miss entirely.
check("Chapter 232, Local Government Code" in _pb.get("exemption_does_not_reach_a_subdivision", ""),
      "the exemption's subdivision carve-out is recorded: a well serving a platted subdivision is permitted")
# 3B(b) is stronger than the bare statutory floor and is worth holding verbatim.
check("may not restrict the production of water from any well described by Subsection (a)(l)"
      in _pb.get("exempt_note", ""),
      "and the district's own bar on restricting an exempt domestic or livestock well is quoted")
check("Sections 36.122 and 36.205" in _pb.get("export", "")
      and "was not read here" in _pb["export"],
      "the export record points at the statute the rules point at, and says the district's own fee was not read")

# Lower Trinity: two exemptions rather than one, and an annual figure that is not a second
# constraint. Both are arithmetic, so both are recomputed here rather than taken from the note.
_lt = _ruls.get("Lower Trinity Groundwater Conservation District") or {}
check(_lt.get("status") == "NO_CAP" and _lt.get("production_limit_afy_per_acre") is None,
      "Lower Trinity's rules set no production figure and none was invented")
check("no management zones and no aquifer allocation" in _lt.get("basis", ""),
      "and the record says what is absent, rather than leaving the silence to be read as a cap")
# Rule 3.3(e): 5,000,000 gal/yr. The district prints "(15.34 acre feet)"; check it.
_G_AF = 325851.0
_lt_af = (_lt.get("second_exemption_by_annual_volume_gal") or 0) / _G_AF
check(abs(_lt_af - 15.34) < 0.01,
      f"the district's own parenthetical checks out: 5,000,000 gallons is {_lt_af:.2f} acre-feet a year")
check("bounded by an annual VOLUME rather than a daily capacity"
      in _lt.get("second_exemption_note", ""),
      "and the second exemption is recorded as volume-bounded, not capacity-bounded like the 25,000 gpd floor")
check("agricultural use and not only livestock and poultry" in _lt.get("second_exemption_note", ""),
      "including that it reaches agricultural use, which the statutory floor does not")
check("an exemption from permitting, not a grant" in _lt.get("second_exemption_note", ""),
      "and that it is a ceiling under which a well escapes a permit, never a volume the tract is owed")
# Rule 5.6(a): 250,000 gpd and 91,250,000 gal/yr are the same number, and neither is a cap.
_gpd = _lt.get("general_manager_path_gpd")
_gyr = _lt.get("general_manager_path_gal_per_year")
check(_gpd and _gyr and _gpd * 365 == _gyr,
      f"Lower Trinity's {_gyr:,} gallons a year is exactly {_gpd:,} gallons a day run for 365 days — "
      "the pair is one threshold stated twice, not two")
check("an administrative route, not a production tier" in _lt.get("general_manager_path_note", "")
      and "it goes to the Board" in _lt["general_manager_path_note"],
      "and it is recorded as the line between General Manager and Board issuance, with the permit still available above it")
# The subdivision rule is the one a parcel-assembly read would otherwise miss.
check("voluntary subdivision" in _lt.get("voluntary_subdivision_rule", "")
      and "Splitting a tract does not multiply its wells here" in _lt["voluntary_subdivision_rule"],
      "the voluntary-subdivision bar on spacing exceptions is recorded")
# The filing trigger is a capacity, and it is not an entitlement.
check("750,000 gallons per day, per site in aggregate" in _lt.get("hydrogeological_report_trigger", "")
      and "not an entitlement" in _lt["hydrogeological_report_trigger"],
      "the 750,000 gpd hydrogeological-report trigger is recorded as a filing requirement")
# Two fee rates exist and neither was read; say so rather than implying none is charged.
check("the rate is not in the rules and was not read here" in _lt.get("export", ""),
      "the export fee is recorded as authorised but unread, not as absent")
check("was not read here" in _lt.get("production_fee_note", ""),
      "and so is the production fee, which has been payable since 2007 at a rate held in a separate schedule")

# Hickory: the first district whose production rule is a DENIAL STANDARD rather than a limit, and
# the first whose application form asks for acre-feet per acre while the rules set no such figure.
_hk = _ruls.get("Hickory Underground Water Conservation District No. 1") or {}
check(_hk.get("status") == "NO_CAP" and _hk.get("production_limit_afy_per_acre") is None,
      "Hickory sets no per-acre or absolute production figure")
check("the form takes a per-acre number, the rules never set one" in _hk.get("basis", ""),
      "and the record keeps the application's acre-feet-per-acre field apart from a rule that sets one")
check(_hk.get("drawdown_denial_feet") == 7 and _hk.get("drawdown_denial_years") == 3,
      "the seven-feet-over-three-years denial standard is recorded with both of its numbers")
_dd = _hk.get("a_drawdown_denial_standard_is_not_a_volume", "")
check("cannot be divided by acreage" in _dd and "not an entitlement" in _dd,
      "and is kept as a test an application must survive, not an allocation and not a guarantee")
check("'May deny' is also discretionary" in _dd,
      "including that the District may deny rather than must allow — the verb is recorded")
# 500 af/yr is an obligation, not a permission. That distinction is the whole point of the field.
check(_hk.get("monitoring_well_threshold_afy") == 500
      and "not a ceiling and not a permission" in _hk.get("monitoring_well_note", ""),
      "the 500 af/yr monitoring-well trigger is recorded as a cost attached to a large ask")
check("a permit above 500 af/yr is not thereby available" in _hk.get("monitoring_well_note", ""),
      "and explicitly not as evidence that such a permit can be had")
# "Production allowances" is named in the rules and nowhere defined. Say so; do not infer one.
_pa = _hk.get("production_allowances_referenced_but_never_set", "")
check("No production allowance is defined or quantified anywhere in these rules" in _pa
      and "would be inventing one" in _pa,
      "the rules' reference to production allowances is recorded as a dangling phrase, not as a figure")
# Two exemption oddities: the tract-size condition sits on one limb, and the district adds its own.
check("Recorded as written rather than normalised" in _hk.get("exempt_note", ""),
      "Hickory's exemption is recorded as the rule words it, not as the usual reading of 36.117(b)(1)")
check("no more than four households" in _hk.get("district_added_exemption", "")
      and "second degree by consanguinity or affinity" in _hk["district_added_exemption"],
      "and the district's own extra exemption for a shared domestic well is captured")
check("is a drafting slip in the document" in _hk.get("district_added_exemption", ""),
      "with the rule's internal mislettering flagged so no citation is built on it")
check("Chapter 232, Local Government Code" in _hk.get("exemption_does_not_reach_a_subdivision", ""),
      "and the platted-subdivision carve-out is recorded")
# The spacing rule binds subdividing, not only drilling — easy to miss on an assembly read.
check("binds the act of subdividing, not only the act of drilling" in _hk.get("spacing", ""),
      "Hickory's 50-foot rule on NEW property lines near existing wells is recorded as a constraint on the split")
# The export fee defers to the statute rather than naming a rate; do not read that as free.
check("The rules state no cents figure of their own" in _hk.get("export", "")
      and "was not read here" in _hk["export"],
      "the transport fee is recorded as deferring to the statutory ceiling, with the Board's own rate unread")

# The document picker, tested on the four documents that exposed it. Lipan-Kickapoo posts its
# rulebook, a summary of it, a septic diagram and its 2018-2023 management plan on one page, and
# the ranker chose the management plan — a planning document that cannot carry a production limit,
# and whose own Appendix C headed DISTRICT RULES is a bare URL to the rules page. The rulebook
# ranked LAST, because its title says "Complete with Amendments" and an amendments penalty meant
# for change instruments fired on the only complete rulebook there.
import fetch_district_rules as _fdr                                # noqa: E402
_LK = [("Management Plan 2018-2023",
        "http://lipan-kickapoo.org/Adopted_Management_Plan_Mar_7_2018_with_all_"
        "Appendices_A,B,C-link to Rules,D,E,F.pdf"),
       ("Rules", "http://lipan-kickapoo.org/FILES/Rules-Manual_of_Hearings/"
                 "Rules_Summary_Website_Adopted_090507.pdf"),
       ("Diagram on", "http://lipan-kickapoo.org/FILES/Rules-Manual_of_Hearings/Septic_Rules_Diagram.pdf"),
       ("Rules - Full Text",
        "http://lipan-kickapoo.org/FILES/Rules-Manual_of_Hearings/Final_Rules_Aug-04_Complete_"
        "with_Amendments_Nov-06_Sept-07_-Adopted_40_pgs_-_For_Printing_112007.pdf")]
_lkr = sorted((_fdr.doc_rank({"link_text": _t, "url": _u}), _t) for _t, _u in _LK)
check(_lkr[0][1] == "Rules - Full Text",
      f"the complete rulebook is picked over the plan, the summary and the diagram (order: "
      f"{[t for _, t in _lkr]})")
check(_lkr[-1][1] == "Management Plan 2018-2023",
      "and the management plan ranks last of the four, not first")
# Each penalty asserted on its own, so a future edit that removes one is caught by name.
check(_fdr.doc_rank({"link_text": "Management Plan", "url": "x.pdf"}) > 0,
      "a management plan is penalised on its own: it is a plan about the district, not its rules")
check(_fdr.doc_rank({"link_text": "Rules Summary", "url": "x.pdf"}) > 0,
      "so is a rules summary, which the old pattern missed by only matching 'summary of the rules'")
check(_fdr.doc_rank({"link_text": "Rules Diagram", "url": "x.pdf"}) > 0,
      "and a diagram about the rules")
check(_fdr.doc_rank({"link_text": "Rules Complete with Amendments", "url": "x.pdf"})
      < _fdr.doc_rank({"link_text": "Rule Amendments", "url": "x.pdf"}),
      "a rulebook that says it is complete outranks a bare amendment instrument")
# The earlier fixes this ranker already carries must survive the new penalties.
check(_fdr.doc_rank({"link_text": "Proposed Rules", "url": "x.pdf"})
      > _fdr.doc_rank({"link_text": "Rules as Amended", "url": "x.pdf"}),
      "a proposal still ranks below an adopted rulebook")
check(_fdr.doc_rank({"link_text": "Rules and Bylaws", "url": "x.pdf"})
      < _fdr.doc_rank({"link_text": "Bylaws", "url": "x.pdf"}),
      "and 'Rules and Bylaws' is still not demoted as a bylaws-only document")

# Lipan-Kickapoo regulates well COUNT, not volume — the first district here that does. The whole
# risk is that a per-section well allowance reads like an allocation: it divides by acreage, it
# produces a tidy per-acre number, and it says nothing whatever about how much water anyone gets.
_lk2 = _ruls.get("Lipan-Kickapoo Water Conservation District") or {}
check(_lk2.get("status") == "NO_CAP" and _lk2.get("production_limit_afy_per_acre") is None,
      "Lipan-Kickapoo sets no production volume, and the well-density rule did not become one")
_PER_WELL_AC = _lk2.get("well_density_section_acres", 0) / max(_lk2.get("well_density_wells_per_section", 0), 1)
check(_lk2.get("well_density_wells_per_section") == 16
      and _lk2.get("well_density_section_acres") == 640 and _PER_WELL_AC == 40.0,
      f"16 non-exempt wells per 640-acre survey section is one well per {_PER_WELL_AC:.0f} acres, recomputed")
_wc = _lk2.get("a_well_count_is_not_a_volume", "")
check("cannot be multiplied into acre-feet" in _wc and "cannot be converted into a water quantity" in _wc,
      "and the record says in terms that the density figure is not convertible to volume")
check("Two tracts at the same density can produce entirely different volumes" in _wc,
      "with the reason spelled out rather than left to the reader")
# The district_table topic for "production limit" reads three field names. A density formula stored
# under any of them would light that topic up and claim a limit this district does not have.
_PROD_FIELDS = ("production_limit_afy_per_acre", "by_aquifer_afy_per_acre", "formula")
check(all(_lk2.get(_f) in (None, "", [], {}) for _f in _PROD_FIELDS),
      "and none of it is stored in a field the district table reads as a production limit "
      f"({', '.join(_PROD_FIELDS)})")
# The relief valve is a swap, not a bonus well, and its threshold is the statutory floor again.
_dd2 = _lk2.get("drilled_to_density_relief", "")
check("It is a swap, not an extra well" in _dd2,
      "the drilled-to-density relief is recorded as a swap, with the weak well plugged")
check(abs(25000 / 1440.0 - 17.361) < 0.001 and "17.361" in _dd2,
      "and its 17.4 gpm is recorded as the 25,000 gpd floor rounded up, with the arithmetic shown")
# 25 gpm on a sub-40-acre tract is a permit condition, not an allowance that scales.
check("not an allocation and not a figure that scales with acreage" in _lk2.get("small_tract_permit", ""),
      "the 25 gpm small-tract condition is kept apart from an allocation")
# Two transport rates in different units. Converting them is the only way to see they differ 55-fold.
_G_AF2 = 325851.0
_per_af = 0.17 * _G_AF2 / 1000.0
check(abs(_per_af - 55.39) < 0.02 and abs(_per_af / 1.00 - 55.4) < 0.1,
      f"seventeen cents per thousand gallons is ${_per_af:.2f} an acre-foot, {_per_af:.0f} times the "
      "dollar an acre-foot agriculture pays — recomputed, not repeated")
check("55 times" in _lk2.get("export_fee_is_not_one_rate", "")
      and "was not read here" in _lk2["export_fee_is_not_one_rate"],
      "and the record carries both the multiple and the fact that the rate in force was not read")
check("25 acre-feet a year" in _lk2.get("export", ""),
      "the 25 af/yr transport exception is recorded as the threshold under which no permit is needed")
# The exemption here is narrower than the bare statute, in the district's own words.
check("on 10 acres or less are NOT exempt" in _lk2.get("exempt_note", "")
      and "exempt from PERMITTING only" in _lk2["exempt_note"],
      "Lipan-Kickapoo's exemption is recorded with its 10-acre exclusion and its preregistration duty")

# Rusk County runs the acreage relationship BACKWARDS from every other district here: acres are a
# function of pump capacity, not water a function of acres. Inverting it into a yield is the exact
# error this store exists to prevent, so the formula is recomputed against the district's own
# worked example and kept out of the field that means a per-acre volume.
import math as _math
_rk = _ruls.get("Rusk County Groundwater Conservation District") or {}
check(_rk.get("status") == "NO_CAP" and _rk.get("production_limit_afy_per_acre") is None,
      "Rusk sets no per-acre production volume")
_acres_900 = (900.0 * 1.0) ** 2 * _math.pi / 43560.0
check(abs(_acres_900 - 58.42) < 0.01 and "= 58 acres" in _rk.get("basis", ""),
      f"the district's worked example reproduces: a 900 gpm well needs {_acres_900:.2f} acres, "
      "which it rounds to the 58 it prints")
_cap = _rk.get("a_capacity_rule_is_not_a_volume", "")
check("this is the inverse of a per-acre cap and must not be inverted into one" in _cap,
      "and the record says outright that the relationship runs the other way")
check("is not tied to the pump size" in _cap and "never a quantity" in _cap,
      "quoting the district's own warning that capacity is not an authorisation to pump it")
# The field-placement decision, asserted so a later edit cannot quietly undo it.
_PROD_FIELDS2 = ("production_limit_afy_per_acre", "by_aquifer_afy_per_acre", "formula")
check(all(_rk.get(_f) in (None, "", [], {}) for _f in _PROD_FIELDS2)
      and _rk.get("production_based_acreage_formula"),
      "the acreage formula is stored under its own key, not one the table reads as a production limit")
_ut = _ruls.get("Upper Trinity GCD") or {}
if _ut.get("formula"):
    # It reads "max(500 gal/acre x Trinity thickness in feet, 25,000 gal/acre) per contiguous
    # controlled acre per year" — gallons out per acre in, which is the opposite direction to Rusk's.
    check("gal/acre" in _ut["formula"] and "per contiguous controlled acre" in _ut["formula"],
          "because the one district that does use `formula` yields gallons PER ACRE, "
          "the opposite direction to an acreage requirement")
check("under-report chosen over a misreading" in _rk.get("not_stored_in_the_formula_field", ""),
      "and the cost of that choice — a blank topic on a rule that was read — is written down")
# The platted-tract table is stricter than the formula, and must not be reconciled with it.
_pt = _rk.get("platted_tract_gpm_limits", "")
check(all(_g in _pt for _g in ("15 gpm", "13 gpm", "10 gpm")),
      "the platted-subdivision pump-capability table is recorded at all three acreage bands")
_acres_15 = 15.0 ** 2 * _math.pi / 43560.0
check(_acres_15 < 0.05 and "the two do not reconcile" in _pt,
      f"and is marked as not derived from the formula, which would ask only {_acres_15:.3f} acres for 15 gpm")
# The curtailment ladder: percentages of a DFC, not feet, and mandatory at the top.
check(_rk.get("curtailment_thresholds_pct_of_dfc") == [65, 80, 90],
      "Rusk's three DFC curtailment thresholds are recorded as 65, 80 and 90")
check("percentages of an adopted DFC drawdown, not depths in feet"
      in _rk.get("thresholds_are_relative_not_absolute", "")
      and "None of these figures is a volume" in _rk["thresholds_are_relative_not_absolute"],
      "as percentages of an adopted drawdown rather than absolute depths, and not as volumes")
check("shall curtail" in _rk.get("level_3_curtailment", ""),
      "and Level 3 is recorded as mandatory curtailment, not a discretionary power")
# The asymmetry a new project would otherwise never see.
_nh = _rk.get("new_production_is_cut_harder", "")
check("2(X)%" in _nh and "December 8, 2025" in _nh,
      "new production is recorded as facing the heavier pro rata cut, with the district's own 2X example")
check("not yet an adopted formula" in _nh,
      "and the example is flagged as an illustration the Board has still to set")

# Panola states the statutory exemption twice, in two units, and the two do not agree. Three
# districts now write the same 25,000 gpd floor as 17, 17.36 and 17.4 gpm; only one is exact.
_pn = _ruls.get("Panola County Groundwater Conservation District") or {}
check(_pn.get("status") == "NO_CAP" and _pn.get("production_limit_afy_per_acre") is None,
      "Panola sets no per-acre or absolute production figure")
_GPM_EXACT = 25000 / 1440.0
_PN_GPD_FROM_GPM = 17 * 1440
check(_PN_GPD_FROM_GPM == 24480 and 25000 - _PN_GPD_FROM_GPM == 520,
      f"17 gpm is {_PN_GPD_FROM_GPM:,} gallons a day — {25000 - _PN_GPD_FROM_GPM} short of the 25,000 "
      f"the same sentence allows (exact conversion {_GPM_EXACT:.3f} gpm)")
_dis = _pn.get("the_two_limbs_of_the_exemption_disagree", "")
check("520 gallons a day BELOW" in _dis and "which governs was not resolved here" in _dis,
      "and the record states the gap and declines to pick a limb it cannot resolve")
check(_pn.get("exempt_gpd") == 25000 and "not as a separate threshold" in _dis,
      "with exempt_gpd holding the statutory floor rather than the district's rounded gpm")
# The three roundings, checked against each other now that all three are encoded.
_ROUNDINGS = {"Northern Trinity Groundwater Conservation District": "17.36",
              "Lipan-Kickapoo Water Conservation District": "17.4",
              "Panola County Groundwater Conservation District": "17"}
_seen = [n for n, g in _ROUNDINGS.items() if n in _ruls]
check(len(_seen) == 3 and abs(17.36 - _GPM_EXACT) < abs(17.4 - _GPM_EXACT)
      and abs(17.36 - _GPM_EXACT) < abs(17.0 - _GPM_EXACT),
      "of the three districts writing the 25,000 gpd floor as a rate, 17.36 is nearest the exact "
      f"{_GPM_EXACT:.3f}; 17.4 rounds up and 17 rounds down")
# 10 ft per gpm is a distance, not an allowance, and the district's example checks out.
check(_pn.get("rate_limit_ft_per_gpm_from_wells") == 10 and 60 * 10 == 600
      and "must sit 600 feet" in _pn.get("spacing_scales_with_capacity", ""),
      "Panola's 10 ft per gpm spacing reproduces its own 60 gpm / 600 ft example")
check("never how much it may produce" in _pn.get("spacing_scales_with_capacity", "")
      and "cannot be converted to acre-feet" in _pn["spacing_scales_with_capacity"],
      "and is recorded as a placement rule, not a production allowance")
# The frac-water carve-out is an exemption from permitting, not a statement about volume.
check("an exemption from PERMITTING, not evidence that the water is unlimited"
      in _pn.get("oil_and_gas_carve_out", ""),
      "the hydraulic-fracturing carve-out is recorded as a permitting exemption only")
# "Shall impose" is rarer than "may" and worth holding.
check("SHALL impose" in _pn.get("export", "") and "was not read here" in _pn["export"],
      "Panola's transport fee is recorded as mandatory in principle with its actual rate unread")

# Terrell shares a drafting template with Panola — Rules 7.1 and 7.2 are word for word — which is
# a reason to check where they differ, not to assume they match. They differ on the two things a
# site read turns on: the exemption and the spacing mechanism.
import math as _math2
_tc = _ruls.get("Terrell County Groundwater Conservation District") or {}
_pn2 = _ruls.get("Panola County Groundwater Conservation District") or {}
check(_tc.get("status") == "NO_CAP" and _tc.get("production_limit_afy_per_acre") is None,
      "Terrell sets no per-acre or absolute production figure")
check("word for word Panola County's" in _tc.get("shares_a_template_with_panola", "")
      and "check where they DIFFER" in _tc["shares_a_template_with_panola"],
      "and the shared template is recorded as a reason to compare, not to copy")
# The exemption: same 25,000 figure, attached to different limbs in the two districts.
check(_tc.get("exempt_gpd") == 25000 and _pn2.get("exempt_gpd") == 25000,
      "both districts carry a 25,000 gpd permit threshold")
check(_tc.get("domestic_limb_has_no_capacity_condition") is True
      and not _pn2.get("domestic_limb_has_no_capacity_condition"),
      "but only Terrell's domestic limb is unconditional — Panola's caps domestic use at 17 gpm "
      "or 25,000 gpd, and the flag keeps the two apart")
check("null would have claimed this district has no permit threshold at all, which is false"
      in _tc.get("which_limbs_the_25000_binds", ""),
      "with the reason the field is not simply blanked written down")
check("a commercial or utility use cannot reach this exemption however small the well"
      in _tc.get("what_actually_bounds_the_domestic_exemption", "").lower()
      or "commercial or utility use cannot reach this exemption"
      in _tc.get("what_actually_bounds_the_domestic_exemption", ""),
      "and what really bounds an unconditional exemption — the definition of domestic use — recorded")
# Spacing by casing size, and the cliff between the first two bands.
_sp = _tc.get("spacing_by_casing_size", "")
check(all(_b in _sp for _b in ("150 feet", "1,200 feet", "1,800 feet", "2,400 feet")),
      "all four of Terrell's casing-size spacing bands are recorded")
check(1200 / 150 == 8.0 and "multiplies the well-to-well distance by eight"
      in _tc.get("the_spacing_band_jump_is_eightfold", ""),
      "and the 5-to-6-inch step is recomputed as the eightfold jump it is")
_circle = _math2.pi * 2400 ** 2 / 43560
check(abs(_circle - 415) < 1 and "about 415 acres" in _tc["the_spacing_band_jump_is_eightfold"],
      f"the top band's 2,400 ft separation describes a {_circle:,.0f}-acre exclusion circle, recomputed")
check("a siting constraint rather than a volume one" in _tc["the_spacing_band_jump_is_eightfold"]
      and "not an allocation" in _tc["the_spacing_band_jump_is_eightfold"],
      "kept as a siting constraint, with the acreage named as exclusion geometry and not an allocation")
# The two districts regulate spacing by different quantities entirely.
check("casing" in _sp.lower() and "gallon per minute"
      in (_pn2.get("spacing_scales_with_capacity") or "").lower(),
      "Terrell spaces on casing diameter where Panola spaces on pumping capacity — same template, "
      "different mechanism")

# ---------------------------------------------------------------- the last gate: every block above counts, whatever was appended after the earlier gates
if _fails:
    print(f"{len(_fails)} FAILED")
    sys.exit(1)
print("all ETL transform tests passed, to the end of the file")

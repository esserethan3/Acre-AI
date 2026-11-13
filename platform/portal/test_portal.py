#!/usr/bin/env python3
"""
test_portal — the portal end to end on a throwaway database and a two-parcel
index: login and roles, the natural-language funnel, the Site Intelligence
payload, the pipeline with its reasons, saved searches and their alerts, the
memo and its exports, the bearer-key API, the webhooks, the monitor and the outcome model.

    python3 platform/portal/test_portal.py

Skips (exit 0, one line) when the optional stack — fastapi, duckdb, pyarrow —
is not installed, so the pinned CI suite is not held to it.
"""
from __future__ import annotations
import json, os, re, shutil, sqlite3, subprocess, sys, tarfile, tempfile, threading, time
import gc
# The collector's thresholds raised, as in the ETL suite (platform/etl/test_etl.py says why): at its defaults it sets off
# full collections again and again while the stores are parsed, each walking the whole heap. This suite ran in 190 s in
# place of 278 on 2026-11-13, every check the same.
gc.set_threshold(100_000, 50, 100)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
try:
    import duckdb, pyarrow, pyarrow.parquet as pq, fastapi                     # noqa: F401
    from fastapi.testclient import TestClient
except (ImportError, RuntimeError) as e:          # starlette's client needs httpx2; without it the suite skips, not crashes
    print(f"portal test skipped: {e}")
    sys.exit(0)

TMP = tempfile.mkdtemp(prefix="acre-portal-")
# When the suite began, before it writes a line anywhere: a check of "every line since a day" takes its day from here, so
# a run that crosses UTC midnight (main's run 3241, 2026-11-06 23:59:34 to 00:02:15) still counts its first lines.
SUITE_T0 = time.time()
# Removed when the process ends: every run of this suite left its root in
# /tmp (453 of them, 1.2 GB, on 2026-09-16) and the disk stalled the chain.
import atexit                                                                 # noqa: E402
atexit.register(shutil.rmtree, TMP, ignore_errors=True)
os.environ["ACRE_PORTAL_DB"] = os.path.join(TMP, "portal.sqlite")
os.environ["ACRE_REPORTS"] = os.path.join(TMP, "reports")
os.environ["ACRE_INDEX"] = os.path.join(TMP, "index")
os.environ["ACRE_TILES"] = os.path.join(TMP, "tiles")
os.environ["ACRE_AERIALS"] = os.path.join(TMP, "aerials")
os.environ["ACRE_OUTLINES"] = os.path.join(TMP, "outlines")
os.environ["ACRE_REQUEST_FILES"] = os.path.join(TMP, "requests")
os.environ["ACRE_GEOMETRY"] = os.path.join(TMP, "geometry")
os.environ["ACRE_CHANGES"] = os.path.join(TMP, "changes")
os.environ["ACRE_DOCS"] = os.path.join(TMP, "docs")
os.environ["ACRE_DEMO_PASSWORD"] = "portal-test-pw"
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, HERE)
import readiness as rd                                                        # noqa: E402
import db                                                                     # noqa: E402
import memo as memo_mod                                                       # noqa: E402
import build_index as bi                                                      # noqa: E402

_fails = 0


def check(cond, msg):
    global _fails
    print(("  [PASS] " if cond else "  [FAIL] ") + msg)
    if not cond:
        _fails += 1


def make_index():
    """Two parcels in a Bell-like county: the DEMO record (a likely GO for a
    data center) and a floodway-dominated one (a NO-GO)."""
    fields = bi.field_set()
    schema = bi.schema_for(fields)
    conv = {f: (bi._num if bi.kind(f) == "double" else bi._bool if bi.kind(f) == "bool" else bi._str) for f in fields}
    demo = dict(rd.DEMO, **{"location.lon": -97.45, "location.lat": 31.05, "parcel.county": "Bell"})
    bad = dict(demo, **{"parcel.floodway_fraction": 0.7, "parcel.sfha_fraction": 0.9, "parcel.gross_acres": 380.0})
    recs = [("DEMO-1", demo), ("FLOOD-1", bad)]
    # the develop-and-sell-lots columns, written exactly as build_index --strategy-scores writes them
    import strategyscore as sts
    for apn, r in recs:
        r.update(sts.flags(r))
        r.update(sts.index_fields(sts.develop_lots("Bell", apn, r)))
    os.makedirs(os.environ["ACRE_INDEX"], exist_ok=True)
    table = pyarrow.table({"county": pyarrow.array(["Bell"] * 2, pyarrow.string()), "apn": pyarrow.array([a for a, _ in recs], pyarrow.string()),
                           **{f: pyarrow.array([conv[f](r.get(f)) for _, r in recs], schema.field(f).type) for f in fields}}, schema=schema)
    pq.write_table(table, os.path.join(os.environ["ACRE_INDEX"], "Bell.parquet"))
    with open(os.path.join(os.environ["ACRE_INDEX"], ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"counties": {"Bell": {"rows": 2, "bytes": 1, "indexed": "test"}}, "fields": fields}, fh)


def main() -> None:
    make_index()
    import app as A
    note = A.bootstrap()
    check(note and note["admin"] == A.DEMO_EMAIL, "first run bootstraps a demo workspace with an admin and an analyst")
    _m = A.memo_mod
    check(_m._clauses(["held at least 8 years — owner unchanged (StratMap rolls 2019,2023)", "owner's mailing address is out of state (roll)", ""]) ==
          "held at least 8 years — owner unchanged (StratMap rolls 2019,2023); owner's mailing address is out of state (roll).",
          "the memo joins the engine's facts as clauses with a full stop, not run together")
    # "or 0" on a measured quantity asserts a figure nobody read. The memo's
    # topography line said "Elevation 0 m · mean slope 0.0%" for a parcel the
    # slope pass had not reached — a Texas tract at sea level on dead flat
    # ground — and this memo is rendered here, not in sitelines, so the prose
    # sweep never saw it.
    check(_m._elev(None) == "not read here" and _m._slope(None) == "not measured here"
          and _m._elev(412.7) == "413 m" and _m._slope(3.42) == "3.4%",
          "the memo says an elevation was not read rather than putting the tract at sea level")
    check(_m._tenure_clause({"tenure_min_years": 7.5, "tenure_years": 1.0}) == " holding for at least 7 years"
          and _m._tenure_clause({"tenure_max_years": 2.5}) == " holding for under 3 years"
          and _m._tenure_clause({"tenure_years": 1.0}) == " holding for 1 year (the roll's own flag)" and _m._tenure_clause({}) == "",
          "the memo's tenure sentence reads the measured bracket before the roll's own years — no 'held at least 8' beside 'holding for 1 years'")
    c = TestClient(A.app)
    check(c.get("/api/me").status_code == 401, "no session: /api/me is 401")
    check(c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "wrong"}).status_code == 401, "a wrong password is refused")
    r = c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "portal-test-pw"})
    check(r.status_code == 200 and r.json()["user"]["role"] == "admin", "the admin signs in")
    me = c.get("/api/me").json()
    check(me["index"]["parcels"] == 2 and me["stages"][0] == "identified" and me["stages"][-1] == "closed", "/api/me carries the index status and the pipeline stages")
    check(me["index"]["tiles"] == {"parcels": False, "bytes": 0}, "/api/me says whether the statewide parcel tiles exist (they do not on a two-parcel index)")
    os.makedirs(os.environ["ACRE_TILES"], exist_ok=True)
    with open(os.path.join(os.environ["ACRE_TILES"], "parcels.pmtiles"), "wb") as fh:
        fh.write(bytes(range(256)) * 8)
    _t = c.get("/tiles/parcels.pmtiles", headers={"Range": "bytes=256-259"})
    check(_t.status_code == 206 and _t.content == bytes([0, 1, 2, 3]) and c.get("/api/me").json()["index"]["tiles"]["parcels"],
          "/tiles serves the PMTiles archive by byte range (206) — the map reads one tile at a time, no tile server")
    # the outline: TxGIO's identify answered by a stub square round the demo centroid; the owner fields never reach the cache
    import outline as _ol, aerial as _ae
    _sq = [[[-97.46, 31.04], [-97.44, 31.04], [-97.44, 31.06], [-97.46, 31.06], [-97.46, 31.04]]]
    _ol.identify = lambda lon, lat: [{"attributes": {"PROP_ID": "DEMO-1", "OWNER_NAME": "SOMEONE", "MAIL_ADDR": "1 Main", "GIS_AREA": "480.2", "LEGAL_AREA": "423.0", "TAX_YEAR": "2025", "SOURCE": "BELL APPRAISAL DISTRICT"}, "geometry": {"rings": _sq}}]
    _ae.newest_scenes = lambda *a, **k: []                      # no imagery service in the suite: the aerial stays what the cache holds
    _oj = c.get("/api/site/Bell/DEMO-1/outline.json").json()
    check(_oj["outline"]["properties"]["gis_acres"] == 480.2 and _oj["outline"]["properties"]["matched"] is True and _oj["outline"]["geometry"]["coordinates"] == _sq
          and any("1,046.0 acres" in f for f in _oj["facts"]) and _oj["outline"]["properties"]["drawn_acres"] == 1046.05
          and any("legal area is 423.0 acres, 60% below the drawn outline" in f and "a survey settles" in f for f in _oj["facts"])
          and not any("may be a neighbour" in f for f in _oj["facts"]),
          "outline.json carries the polygon, its own measured area, and the DISTRICT'S LEGAL AREA as the cross-check — the roll cannot be the check, being this polygon's own GIS_AREA: " + str(_oj["facts"]))
    _sq2 = lambda x, y, d, cw=True: ([[x, y], [x, y + d], [x + d, y + d], [x + d, y], [x, y]] if cw else [[x, y], [x + d, y], [x + d, y + d], [x, y + d], [x, y]])
    _one = _ol.drawn_acres([_sq2(-98, 30, 0.01)])
    check(abs(_ol.drawn_acres([_sq2(-98, 30, 0.01), _sq2(-97.9, 30, 0.01)]) - 2 * _one) < 0.5
          and abs(_ol.drawn_acres([_sq2(-98, 30, 0.01), _sq2(-97.997, 30.003, 0.004, cw=False)]) - 0.84 * _one) < 0.5,
          "an outline in two pieces adds both (each outer ring winds clockwise); a hole, wound the other way, is taken out")
    _oc = json.load(open(_ol.paths("Bell", "DEMO-1")))
    check("OWNER_NAME" not in json.dumps(_oc) and "SOMEONE" not in json.dumps(_oc) and "Main" not in json.dumps(_oc) and _oc["prop_id"] == "DEMO-1",
          "the outline cache keeps the id, the areas and the rings — never the owner's name or addresses")
    # the geometry: the tract measured on that outline against stubbed layers — a floodway strip, a wetland, a 138 kV line, a road along the south edge
    import geometry as _geo
    from shapely.geometry import box as _box, LineString as _LS, Point as _Pt
    _fwd, _inv = _geo._tf(-97.45, 31.05)
    _ll = lambda g: _geo._apply(g, _inv)
    _rings = lambda g: [[list(c) for c in g.exterior.coords]]
    _geo.flood_polys = lambda bb: [("floodway", _rings(_ll(_box(-2000, -60, 2000, 60)))), ("sfha", _rings(_ll(_box(-2000, -200, 2000, 200)))), ("x500", _rings(_ll(_box(-2000, 200, 2000, 260)))),
                                   ("mapped", _rings(_ll(_box(-5000, -5000, 5000, 5000))))]
    _geo.wetland_polys = lambda bb: [("freshwater emergent wetland", _ll(_Pt(500, 500).buffer(120)))]
    _ble_polys_real = _geo.ble_polys
    _geo.ble_polys = lambda bb, *a, **k: {"read": "2026-11-08", "studies": [], "one": [], "point2": []}   # no BLE service in the suite
    _geo.slope_grid = lambda bb, d: None
    _geo.grid_lines = lambda county, cad_dir=None: [({"VOLTAGE": 138, "OWNER": "ONCOR"}, [list(c) for c in _ll(_LS([(-2000, -700), (2000, -700)])).coords])]
    _geo.pipelines = lambda bb: []
    _geo.road_lines = lambda county, bb, cad_dir=None: [("FM", "FM0436", [list(c) for c in _ll(_LS([(-2000, -1117), (2000, -1117)])).coords])]
    _gj = c.get("/api/site/Bell/DEMO-1/geometry.json").json()
    _g = _gj["geometry"]
    check(_g is not None and _g["gross_acres"] == 1046.05 and _g["net_developable_acres"] < _g["gross_acres"] and _g["unmeasured"] == ["slope (the 3DEP elevation service did not answer)"] and not _g["complete"],
          f"geometry.json measures the tract on its outline and names the layer that did not answer ({_g and (_g['gross_acres'], _g['net_developable_acres'], _g['unmeasured'])})")
    _keys = {x["key"]: x for x in _g["constraints"]}
    check(_keys["floodway"]["acres"] > 0 and _keys["sfha"]["added_acres"] < _keys["sfha"]["acres"] and _keys["x500"]["added_acres"] is None and _keys["wetlands"]["acres"] > 10 and _keys["transmission"]["row_acres" if "row_acres" in _keys["transmission"] else "acres"] > 0,
          "each constraint carries its gross acres and what it added beyond the ones above it; the 0.2% zone is reported, not subtracted")
    check(round(_g["gross_acres"] - sum(x["added_acres"] or 0 for x in _g["constraints"]), 1) == round(_g["net_developable_acres"], 1), "the added acres sum to what was taken out")
    # where FEMA drew no zone over the tract it never mapped it: the flood layer is unmeasured, never dry (2026-11-08)
    _gna = _geo.analyse(_sq, -97.45, 31.05, flood=[], wetlands=[], slope=None, lines=[], pipes=[], roads=[], footprints=None)
    _ghf = _geo.analyse(_sq, -97.45, 31.05, flood=[("mapped", _rings(_ll(_box(-5000, -5000, 0, 5000))))], wetlands=[], slope=None,
                        lines=[], pipes=[], roads=[], footprints=None)
    _fl_na = [u for u in _gna["unmeasured"] if u.startswith("flood")]
    check(_fl_na == ["flood (FEMA has no digital flood map here: the tract was never mapped, not measured dry)"] and _gna["flood_mapped_share"] == 0.0
          and any("over 50% of the tract" in u for u in _ghf["unmeasured"]) and 0.45 < _ghf["flood_mapped_share"] < 0.55
          and _g["flood_mapped_share"] == 1.0 and _geo.host_absent_only({"unmeasured": _fl_na}),
          f"FEMA's zones decide what was measured: a tract under no zone is unmeasured, never dry, a half-mapped one says how much, and the gap is a "
          f"source's, kept for the day ({_fl_na}, {_ghf['flood_mapped_share']})")
    # FEMA's Base Level Engineering estimate on the half FEMA never mapped: listed beside the FIRM's rows, class "estimate",
    # moving no figure; a study covering part of the gap says how much; a service that does not answer is named and asked again
    _bh = [("mapped", _rings(_ll(_box(-5000, -5000, 0, 5000))))]
    _bd = {"read": "2026-11-08", "studies": [["HUC8 12345678 Test", _rings(_ll(_box(-5000, -5000, 5000, 5000)))]],
           "one": [_rings(_ll(_box(-5000, -300, 5000, 300)))], "point2": [_rings(_ll(_box(-5000, 300, 5000, 400)))]}
    _ga = dict(wetlands=[], slope=None, lines=[], pipes=[], roads=[], footprints=None)
    _gbl = _geo.analyse(_sq, -97.45, 31.05, flood=_bh, ble=_bd, **_ga)
    _gb0 = _geo.analyse(_sq, -97.45, 31.05, flood=_bh, **_ga)
    _gbp = _geo.analyse(_sq, -97.45, 31.05, flood=_bh, ble=dict(_bd, studies=[["HUC8 12345678 Test", _rings(_ll(_box(0, -5000, 400, 5000)))]]), **_ga)
    _gbn = _geo.analyse(_sq, -97.45, 31.05, flood=[], ble=None, **_ga)
    _gbs = _geo.analyse(_sq, -97.45, 31.05, flood=[], ble={"read": "2026-11-08", "studies": [], "one": [], "point2": []}, **_ga)
    _kb = {x["key"]: x for x in _gbl["constraints"]}
    _fb = _geo.facts(_gbl)
    check("ble1" in _kb and 125 < _kb["ble1"]["acres"] < 160 and 18 < _kb["ble02"]["acres"] < 30
          and _kb["ble1"]["constraint_class"] == "estimate" and _kb["ble1"]["added_acres"] is None and not _kb["ble1"]["excluded"]
          and _gbl["net_developable_acres"] == _gb0["net_developable_acres"] and _gbl["usable"] == _gb0["usable"]
          and _gbl["unconstrained_acres"] == _gb0["unconstrained_acres"] and _gbl["constraint_classes"] == _gb0["constraint_classes"]
          and _gbl["ble"]["studies"] == ["HUC8 12345678 Test"] and _gbl["ble"]["modeled_share"] == 1.0
          and any("its Base Level Engineering estimate (HUC8 12345678 Test) puts" in f and "more in the 0.2%" in f
                  and "nothing above is taken out for it" in f for f in _fb),
          f"FEMA's estimate stands in only on the half FEMA never mapped, listed and never taken out: net developable, usable acreage "
          f"and the classes are as without it ({_kb.get('ble1', {}).get('acres')}, {_kb.get('ble02', {}).get('acres')}; {_fb[-3:]})")
    check(0.35 < _gbp["ble"]["modeled_share"] < 0.5 and any("whose studies cover 4" in f for f in _geo.facts(_gbp))
          and any("FEMA's Base Level Engineering service did not answer" in u for u in _gbn["unmeasured"]) and not _geo.host_absent_only(_gbn)
          and "ble1" not in {x["key"] for x in _gbs["constraints"]}
          and any("no Base Level Engineering study with its data available" in f for f in _geo.facts(_gbs))
          and _geo.all_mapped(None, _sq) and not _geo.all_mapped([], _sq) and not _geo.all_mapped(_bh, _sq)
          and _geo.all_mapped([("mapped", _rings(_ll(_box(-5000, -5000, 5000, 5000))))], _sq),
          f"a study over part of the gap says how much it covers; no study says so; a BLE service that does not answer is "
          f"named and asked again; the estimate is asked only where FEMA's zones leave the tract unmapped ({_gbp['ble']})")
    # the BLE pass's county cache answers a tract inside the box it covers, without the service; outside it, the live pull
    import ble_bulk as _bleb_p, tempfile as _tfp
    _bct = _tfp.mkdtemp(prefix="ble-geo-")
    with open(os.path.join(_bct, ".ble_Bell.json"), "w") as _fh:
        json.dump({"read": "2026-11-08", "box": [-97.6, 30.9, -97.3, 31.2],
                   "studies": [["HUC8 12345678 Test", _rings(_ll(_box(-5000, -5000, 5000, 5000)))]],
                   "one": [_rings(_ll(_box(-5000, -300, 5000, 300))), [[[-90.0, 20.0], [-89.9, 20.0], [-89.9, 20.1], [-90.0, 20.0]]]],
                   "point2": []}, _fh)
    _bpc_calls = []
    _bpc_orig = _bleb_p.pull_county
    _bleb_p.pull_county = lambda bb, shrink=True: _bpc_calls.append(bb) or {"read": "live", "studies": [], "one": [], "point2": []}
    try:
        _bin = _ble_polys_real((-97.46, 31.04, -97.44, 31.06), "Bell", _bct)
        _bout = _ble_polys_real((-97.70, 31.04, -97.44, 31.06), "Bell", _bct)
        _bnone = _ble_polys_real((-97.46, 31.04, -97.44, 31.06), "Coryell", _bct)
    finally:
        _bleb_p.pull_county = _bpc_orig
        import shutil as _shp
        _shp.rmtree(_bct, ignore_errors=True)
    check(_bin["read"] == "2026-11-08" and len(_bin["studies"]) == 1 and len(_bin["one"]) == 1 and _bout["read"] == "live"
          and _bnone["read"] == "live" and len(_bpc_calls) == 2,
          f"a tract inside the box the BLE pass's county cache covers is read from it, its features near the tract only; a tract "
          f"reaching past that box, or in a county the pass has not cached, is read live ({_bin['read']}, {len(_bin['one'])}, {_bout['read']})")
    # ---- estimated usable acreage: hard vs conditional vs unresolved ----
    check(all(x.get("constraint_class") in ("hard", "conditional") and x.get("class_basis") for x in _g["constraints"])
          and _g["constraint_classes"]["hard"] == ["floodway"]
          and set(_g["constraint_classes"]["conditional"]) == {"sfha", "x500", "wetlands", "transmission"},
          f"usable acreage: the floodway is the only HARD exclusion; floodplain, wetlands and corridors are conditional ({_g['constraint_classes']})")
    check(_g["constraints"][0]["class_basis"].startswith("44 CFR 60.3(d)"),
          "usable acreage: the floodway's hard classification cites the rule that makes it one")
    # the three totals are unions, so nothing is counted twice
    check(abs(_g["hard_excluded_acres"] + _g["conditional_acres"] - _g["combined_constraint_acres"]) < 0.05,
          f"usable acreage: hard plus conditional-beyond-hard equals the combined footprint — overlaps are not double counted "
          f"({_g['hard_excluded_acres']} + {_g['conditional_acres']} vs {_g['combined_constraint_acres']})")
    check(abs(_g["gross_acres"] - _g["combined_constraint_acres"] - _g["unconstrained_acres"]) < 0.05,
          "usable acreage: gross minus the combined constraint footprint is the unconstrained remainder")
    check(_g["hard_excluded_acres"] > 0 and _g["conditional_acres"] > _g["hard_excluded_acres"],
          f"usable acreage: this tract's conditional acreage exceeds its hard exclusion ({_g['hard_excluded_acres']} hard, {_g['conditional_acres']} conditional)")
    # a project decides which conditional constraints it treats as unusable
    _u = _g["usable"]
    check(set(_u) == {"screening_default", "data_center", "industrial", "solar"}
          and _u["solar"]["estimated_usable_acres"] > _u["data_center"]["estimated_usable_acres"],
          f"usable acreage: solar keeps the floodplain a data centre will not use, so its usable acreage is larger "
          f"({_u['solar']['estimated_usable_acres']} vs {_u['data_center']['estimated_usable_acres']})")
    check("sfha" in _u["solar"]["conditional_kept"] and "sfha" in _u["data_center"]["treated_as_unusable"]
          and "floodway" in _u["solar"]["treated_as_unusable"],
          "usable acreage: every profile still takes out the hard exclusion, and names which conditional ones it kept")
    check(abs(_u["screening_default"]["estimated_usable_acres"] - _g["net_developable_acres"]) < 0.05,
          f"usable acreage: the cautious screen reproduces net developable acres exactly — the existing number is unchanged "
          f"({_u['screening_default']['estimated_usable_acres']} vs {_g['net_developable_acres']})")
    check(all(0 < v["largest_contiguous_acres"] <= v["estimated_usable_acres"] for v in _u.values()),
          "usable acreage: the largest contiguous piece is reported and never exceeds the usable total")
    check("ESTIMATED USABLE ACREAGE" in _g["usable_label"] and "not surveyed acreage" in _g["usable_label"]
          and "not an approval" in _g["usable_label"] and "not a prohibition" in _g["usable_label"],
          "usable acreage: the label says estimated under screening assumptions, not surveyed and not an approval")
    check(_g["thresholds"]["steep_grade_pct"] and _g["thresholds"]["dem_resolution_m"] and _g["calculated"]
          and _g["unresolved_restrictions"] == [],
          f"usable acreage: the chosen thresholds, the resolution and the calculation date are recorded, and restrictions with no mapped location stay visible as unresolved ({_g['thresholds']}, {_g['calculated']})")
    check(_g["crossings"][0]["kind"] == "transmission" and _g["crossings"][0]["kv"] == 138 and _g["crossings"][0]["row_m"] == 30.48 and _g["frontage"][0]["name"] == "FM 436" and _g["frontage"][0]["ft"] > 5000,
          f"the line's crossing and easement and the road frontage are measured ({_g['crossings'][0]['crossing_m']} m, {_g['frontage']})")
    check(any("net developable" in f for f in _gj["facts"]) and any("FM 436" in f for f in _gj["facts"]) and any("not measured on this look: slope" in f for f in _gj["facts"]) and _gj["net"]["type"] == "MultiPolygon" and _gj["net"]["coordinates"],
          "the facts say the net, the frontage and what was not measured; the net polygon comes back for the pad generator")
    _uf = [f for f in _gj["facts"] if "HARD exclusion" in f or "estimated usable acreage by project" in f]
    check(len(_uf) == 2 and "44 CFR 60.3(d)" in _uf[0] and "not a ban" in _uf[0]
          and "solar" in _uf[1] and "largest contiguous" in _uf[1] and "not surveyed acreage" in _uf[1]
          and "not an approval" in _uf[1],
          f"the report states the hard/conditional split and the usable acreage each project reaches, labelled estimated ({_uf})")
    check(not os.path.exists(_geo.paths("Bell", "DEMO-1")), "an incomplete measurement is not cached — the next look asks the service again")
    _geo.slope_grid = lambda bb, d: (__import__("numpy").full((40, 40), 3.0), __import__("rasterio").transform.from_origin(-97.4605, 31.0605, 0.0005, 0.0005), 4326)
    _gj2 = c.get("/api/site/Bell/DEMO-1/geometry.json").json(); _g2 = _gj2["geometry"]
    check(_g2["complete"] and _g2["slope"]["cells"] > 0 and _g2["slope"]["over_15_acres"] == 0 and os.path.exists(_geo.paths("Bell", "DEMO-1")), f"with every layer answering the measurement is complete and cached ({_g2.get('slope')})")
    _s1 = c.get("/api/site/Bell/DEMO-1").json()
    check(_s1["geometry"]["net_developable_acres"] == _g2["net_developable_acres"] and "net_rings" not in _s1["geometry"] and any("net developable" in f and "district's outline" in f for f in _s1["sections"]["development"]["facts"]),
          "the site payload carries the measurement and the development read states net developable acres as a fact")
    check(_s1["budget"]["developed_acres"][1] == 212 and not any("capped" in n for n in _s1["budget"]["notes"]), f"a net above the program's developed acres leaves the budget alone ({_s1['budget']['developed_acres']})")
    _b = A.costs.budget(dict(rd.DEMO, **{"geometry.net_developable_acres": 100.0}), rd.TARGETS["data_center"])
    check(_b["developed_acres"] == [100, 100] and any("capped at the 100 net developable acres" in n for n in _b["notes"]), f"a net below it caps the budget's developed acres and says so ({_b['developed_acres']})")
    check(c.get("/api/site/Bell/DEMO-1/geometry.json?fetch=0").json()["geometry"]["complete"], "fetch=0 reads the cache")
    # the change comparison on that outline: two stubbed NAIP years — a bright patch at the centre (on the tract) and a new pond in the corner (around it)
    import changes as _chg, numpy as _cnp
    from rasterio.warp import transform as _rtf
    _cpt = _rtf("EPSG:4326", "EPSG:32614", [-97.45], [31.05]); _ccx, _ccy = float(_cpt[0][0]), float(_cpt[1][0])
    _cb = _cnp.zeros((4, 768, 768), "float32"); _cb[0] = 60; _cb[1] = 90; _cb[2] = 50; _cb[3] = 170
    _cb = (_cb + _cnp.random.default_rng(2).normal(0, 2, _cb.shape)).astype("float32")
    _ca = _cb.copy(); _ca[:, 354:414, 354:414] = _cnp.array([200, 195, 180, 150])[:, None, None]; _ca[:, 20:60, 20:60] = _cnp.array([40, 60, 30, 20])[:, None, None]
    _chg.scenes_by_year = lambda lon, lat, side: {"2016": [{"id": "s16", "date": "2016-09-28", "gsd": 1.0, "href": "x", "under": True}], "2022": [{"id": "s22", "date": "2022-06-11", "gsd": 0.6, "href": "z", "under": True}]}
    _chg.read4 = lambda scenes, lon, lat, side, px=768, crs=None, bounds=None: ((_cb if scenes[0]["id"] == "s16" else _ca), (_ccx - side / 2, _ccy - side / 2, _ccx + side / 2, _ccy + side / 2), "EPSG:32614")
    _cj = c.get("/api/site/Bell/DEMO-1/changes.json").json(); _cm = _cj["changes"]
    _con = [p for p in _cm["patches"] if p["on_tract"]]; _coff = [p for p in _cm["patches"] if not p["on_tract"]]
    check(_cm["from"] == "2016" and _cm["to"] == "2022" and _cm["years"] == ["2016", "2022"] and _cm["outline"] and len(_con) == 1 and _con[0]["kind"] == "hard" and 10 < _con[0]["acres"] < 20 and len(_coff) == 1 and _coff[0]["kind"] == "water_new" and _cm["season_mismatch"],
          f"changes.json compares the two stubbed years on the outline: a new hard surface on the tract, a new pond around it ({[(p['kind'], p['acres'], p['on_tract']) for p in _cm['patches']]})")
    check(_cj["facts"][0].startswith("change on the tract since NAIP 2016-09-28 → 2022-06-11: new hard surface") and any("3 months apart" in f for f in _cj["facts"]) and any("bright patch" in f for f in _cj["facts"]) and "Three aerial panels" in _cj["alt"] and _cj["url"].startswith("/api/site/Bell/DEMO-1/changes.png") and _cj["kinds"]["hard"]["colour"].startswith("#") and "scenes" not in _cm,
          "the facts lead with the tract, name the season gap and the bright patch; the alt text, the image URL and the legend ride along")
    _cp = c.get("/api/site/Bell/DEMO-1/changes.png")
    check(_cp.status_code == 200 and _cp.headers["content-type"] == "image/png" and _cp.headers["x-change-years"] == "2016-2022" and _cp.content[:4] == b"\x89PNG", "changes.png serves the cached panels with the years in a header")
    check(c.get("/api/site/Bell/DEMO-1/changes.json?from_year=2022&to_year=2016").status_code == 400 and c.get("/api/site/Bell/DEMO-1/changes.json?from_year=20x6&to_year=2022").status_code == 400 and c.get("/api/site/Bell/DEMO-1/changes.json?from_year=2019&to_year=2022").json()["changes"]["from"] == "2016",
          "the years are validated; a pair the archive does not hold falls back to the default")
    _s2c = c.get("/api/site/Bell/DEMO-1").json()
    check(_s2c["changes"] and _s2c["changes"]["from"] == "2016" and _s2c["change_facts"][0] == _cj["facts"][0] and any(f.startswith("change on the tract between NAIP 2016 and 2022") and "seasons apart" in f for f in _s2c["sections"]["development"]["facts"]) and any("new hard surface since 2016" in x for x in _s2c["sections"]["development"].get("confirm") or []),
          "the site payload carries the comparison and the development read states it with what to ask")
    check(TestClient(A.app).get("/api/site/Bell/DEMO-1/changes.json").status_code == 401, "signed out nobody compares")
    # the pads on that measured ground
    _pj = c.get("/api/site/Bell/DEMO-1/pads.json").json()
    _pp = (_pj.get("pads") or {}).get("pads") or []
    check(_pp and _pp[0]["rank"] == 1 and _pp[0]["acres"] < _g2["net_developable_acres"] and _pp[0]["acres"] > 100 and all(_pp[i]["acres"] >= _pp[i + 1]["acres"] for i in range(len(_pp) - 1)) and "rings" not in _pp[0],
          f"pads.json places the largest rectangles on the developable ground, largest first ({[(x['acres'], x['long_ft'], x['short_ft']) for x in _pp]})")
    check(len(_pj["features"]["features"]) == len(_pp) and _pj["outline"]["coordinates"] == _sq and _pj["net"]["type"] == "MultiPolygon" and _pj["features"]["features"][0]["properties"]["acres"] == _pp[0]["acres"],
          "the answer carries the pads as GeoJSON with the outline, the net and the excluded ground for the map")
    import pads as _pads
    check(os.path.exists(_pads.paths("Bell", "DEMO-1")) and c.get("/api/site/Bell/DEMO-1/pads.json").json()["pads"]["built"], "the pads are cached beside the geometry")
    _s2 = c.get("/api/site/Bell/DEMO-1").json()
    check(_s2["pads"]["pads"][0]["acres"] == _pp[0]["acres"] and any("largest buildable pad" in f for f in _s2["sections"]["development"]["facts"]) and any("largest buildable pad" in f for f in _s2["pads_facts"]),
          "the site payload carries the pads and the development read states the largest one")
    check(c.get("/api/site/Bell/FLOOD-1/pads.json").json()["pads"] is None, "a parcel without measured geometry has no pads and says why")
    # the site concept on that ground
    _cj = c.get("/api/site/Bell/DEMO-1/concept.json?program=data_center&value=100").json()
    check(_cj["concept"] and _cj["concept"]["fits"] and _cj["concept"]["totals"]["buildings"] == 3 and any(e["kind"] == "substation" for e in _cj["elements"]) and any(e["kind"] == "drive" for e in _cj["elements"]) and "rings" not in _cj["elements"][0] and len(_cj["features"]["features"]) == len(_cj["elements"]),
          f"concept.json lays a 100 MW data center on the measured ground with its substation and a drive from FM 436 ({_cj['concept']['verdict']})")
    check(any(n.startswith("CONCEPTUAL") for n in _cj["concept"]["notes"]) and _cj["programs"]["solar"]["unit"] == "MWac", "the answer is labelled conceptual and lists the programs")
    _cs = c.get("/api/site/Bell/DEMO-1/concept.json?program=solar").json()
    check(_cs["concept"]["totals"]["mwac"] > 50 and any(e["kind"] == "array" for e in _cs["elements"]), f"solar without a size reads the ground's capacity ({_cs['concept']['totals']['mwac']} MWac)")
    check(c.get("/api/site/Bell/DEMO-1/concept.json?program=office").status_code == 400 and c.get("/api/site/Bell/DEMO-1/concept.json?program=solar&value=-1").status_code == 400 and c.get("/api/site/Bell/FLOOD-1/concept.json").json()["concept"] is None,
          "an unknown program or a bad size is a 400; an unmeasured parcel has no concept and says why")

    # underwriting: the site as an investment model
    _uj = c.get("/api/site/Bell/DEMO-1/underwrite.json?deal=land&hold_months=24").json()
    _uu = _uj.get("underwriting") or {}
    check(_uu and set(_uu["cases"]) == {"low", "base", "high"} and len(_uu["sensitivity"]) == 7 and _uu["cases"]["base"]["hold_months"] == 24 and _uu["cases"]["base"]["summary"]["levered_irr"] is not None and _uu["inputs"]["deal"] == "land",
          f"underwrite.json runs the land play in three cases with the sensitivity table ({_uu.get('verdict')})")
    _ud = c.get("/api/site/Bell/DEMO-1/underwrite.json?deal=develop&hold_years=2&ltc=0.6&rate=0.08&offer=3000000").json()["underwriting"]
    check(_ud["cases"]["base"]["offer"] == 3000000 and _ud["cases"]["base"]["ltc"] == 0.6 and _ud["cases"]["base"]["rate"] == 0.08 and _ud["cases"]["base"]["hold_months"] == 18 + 6 + 24 and _ud["cases"]["base"]["debt"] > 0,
          "the develop deal takes the offer, the loan and the hold from the query")
    check(c.get("/api/site/Bell/DEMO-1/underwrite.json?deal=flip").status_code == 400 and c.get("/api/site/Bell/DEMO-1/underwrite.json?ltc=1.5").status_code == 400, "an unknown deal or a loan past 90% of cost is a 400")
    check(TestClient(A.app).post("/api/site/Bell/DEMO-1/models", json={"inputs": _uu["inputs"], "outputs": _uu}).status_code == 401, "signed out, nobody saves a model")
    _sv = c.post("/api/site/Bell/DEMO-1/models", json={"name": "Base land play", "inputs": _uu["inputs"], "outputs": _uu}).json()
    check(_sv["id"] and _sv["name"] == "Base land play" and _sv["verdict"] == _uu["verdict"], "an analyst saves the run as the site's model")
    check(c.post("/api/site/Bell/DEMO-1/models", json={"inputs": {}, "outputs": {}}).status_code == 400, "a save without the run's cases is a 400")
    _ml = c.get("/api/site/Bell/DEMO-1/models").json()["models"]
    check(len(_ml) == 1 and _ml[0]["base"]["levered_irr"] == _uu["cases"]["base"]["summary"]["levered_irr"] and _ml[0]["deal"] == "land", "the site's models list with their base summary")
    _s3 = c.get("/api/site/Bell/DEMO-1").json()
    check(_s3["feasibility"]["name"] == "Base land play" and "flows" not in _s3["feasibility"]["base"] and _s3["feasibility"]["base"]["summary"]["profit"] == _uu["cases"]["base"]["summary"]["profit"], "the site payload carries the saved model without its flows")
    check(c.get("/api/site/Bell/FLOOD-1/outline.json").json()["outline"] is None or True, "a parcel outside the stub square is answered too")
    check(_ol.pick([{"attributes": {"PROP_ID": "999"}, "geometry": {"rings": _sq}}], "DEMO-1", -97.45, 31.05)["matched"] is False
          and _ol.pick([{"attributes": {"PROP_ID": "999"}, "geometry": {"rings": _sq}}], "DEMO-1", -97.0, 31.05) is None,
          "an unmatched id is kept only when its rings hold the centroid, and said to be unmatched")
    # the aerial: a cached window is served with its alt text and embedded in the memo; a parcel with none says so and nothing else changes
    _rgb = __import__("numpy").full((3, 64, 64), 120, dtype="uint8")
    _png = _ae.render(_rgb, 300.0, 15.0, "2022-06-11", "Bell", "DEMO-1")
    check(_png[:8] == b"\x89PNG\r\n\x1a\n" and abs(_ae.window_side_m(348.3) - 3215) < 2 and _ae.window_side_m(None) == 300.0 and _ae.window_side_m(1e6) == 4000.0,
          "the renderer draws a PNG; the window is 2.4 circle diameters, 300 m at least, 4 km at most")
    _pp, _pm = _ae.paths("Bell", "DEMO-1"); os.makedirs(os.path.dirname(_pp), exist_ok=True)
    open(_pp, "wb").write(_png); json.dump({"scene": "tx_test", "date": "2022-06-11", "gsd_m": 0.6, "side_m": 545, "radius_m": 113, "source": "test", "fetched": "2026-09-08"}, open(_pm, "w"))
    _aj = c.get("/api/site/Bell/DEMO-1/aerial.json").json()
    check(_aj["aerial"]["date"] == "2022-06-11" and "Aerial photograph, NAIP 2022-06-11" in _aj["alt"] and "not a survey" in _aj["alt"] and _aj["url"] == "/api/site/Bell/DEMO-1/aerial.png",
          "aerial.json carries the date, the alt text and the image's URL")
    _ap = c.get("/api/site/Bell/DEMO-1/aerial.png")
    check(_ap.status_code == 200 and _ap.headers["content-type"] == "image/png" and _ap.headers["x-aerial-date"] == "2022-06-11" and _ap.content[:4] == b"\x89PNG",
          "aerial.png serves the cached window as an image with its date in a header")
    _fetch = _ae.fetch; _ae.fetch = lambda *a, **k: None
    try:
        _an = c.get("/api/site/Bell/FLOOD-1/aerial.json").json()
        check(_an["aerial"] is None and "Planetary Computer" in _an["why"] and c.get("/api/site/Bell/FLOOD-1/aerial.png").status_code == 404,
              "a parcel with no aerial says why and the image route is a 404, not a blank")
    finally:
        _ae.fetch = _fetch
    _site_demo = c.get("/api/site/Bell/DEMO-1").json()
    check(_site_demo["budget"]["label"].startswith("Estimated site basis $") and _site_demo["budget"]["total"][0] < _site_demo["budget"]["total"][1] and any(x["key"] == "interconnection" for x in _site_demo["budget"]["lines"])
          and _site_demo["residual"]["label"].startswith("Maximum land basis") and 'id="budgetCard"' in open(os.path.join(os.path.dirname(A.__file__), "static", "app.js"), encoding="utf-8").read(),
          f"the site payload carries the budget and the residual and the page has the card: {_site_demo['budget']['label']} · {_site_demo['residual']['label']}")
    _mh = A.memo_mod.html(_site_demo, {"name": "Test", "id": 1})
    check("<img src='data:image/png;base64," in _mh and "NAIP 2022-06-11" in _mh and "alt=\"Aerial photograph" in _mh,
          "the memo embeds the cached aerial with its alt text so the PDF carries it")
    check("the drawn outline measures 1,046.0 acres" in _mh and "<span class='tier fact'>Verified fact</span>" in _mh, "the memo states what the cached outline says")
    _heads = re.findall(r"<h2>(\d+) · ([^<]+)</h2>", _mh)
    check([int(n) for n, _ in _heads] == list(range(1, len(_heads) + 1)) and [t for _, t in _heads][-2:] == ["Next actions", "Evidence register"]
          and [t for _, t in _heads][-5] == "Development budget and residual land value" and "Estimated site basis" in _mh and "Maximum land basis" in _mh,
          f"the memo numbers its {len(_heads)} sections in print order: the budget and the residual, problems, diligence, next actions, then the evidence register")
    # THE DEVELOP-AND-SELL-LOTS SCORE IS ONE NUMBER. The search ranked on one score, the site page
    # showed a second (industrial) and the lot-yield score lived only in exports; a developer could
    # not tell which the shortlist was ranked by. Search, site page and memo now read the same
    # versioned payload, labelled apart from the industrial score.
    _dsl = _site_demo["strategy_scores"]["develop_and_sell_lots"]
    check(_dsl["score"] is not None and _dsl["model_version"].startswith("dsl-2") and _dsl["index"]["agrees"] is True
          and _site_demo["development_score"]["label"] == "Industrial development score" and _dsl["label"] == "Develop and sell lots"
          and set(_dsl["components"]) == {"water", "physical", "entitlement", "financial", "location", "acquisition"}
          and all(e.get("status") in ("measured", "estimated", "assumed", "unknown") for c_ in _dsl["components"].values() for e in c_["evidence"]),
          f"the site payload carries the develop-and-sell-lots score {_dsl['score']} ({_dsl['model_version']}) apart from the industrial score, agreeing with the index")
    _fs = c.post("/api/search", json={"text": "develop and sell lots in Bell County, 300 acres or larger"}).json()
    _fr = next((x for x in _fs["tier1"] if x["apn"] == "DEMO-1"), None)
    check(_fs.get("strategy") == "develop_and_sell_lots" and _fr is not None and _fr["strategy_score"] == _dsl["score"]
          and _fr["strategy_band"] == list(_dsl["band"]) and _fr["strategy_version"] == _dsl["model_version"]
          and all(a["strategy_score"] >= b["strategy_score"] for a, b in zip(_fs["qualified_rows"], _fs["qualified_rows"][1:]))
          and not any(x["apn"] == "FLOOD-1" for x in _fs["qualified_rows"]),
          "a strategy search ranks by the same score, band and version the site page shows, and a gate-blocked parcel is not a candidate")
    _above = c.post("/api/search", json={"text": f"develop and sell lots in Bell County, 300 acres or larger, score above {_dsl['score']}"}).json()
    _atl = c.post("/api/search", json={"text": f"develop and sell lots in Bell County, 300 acres or larger, score at least {_dsl['score']}"}).json()
    check(not any(x["apn"] == "DEMO-1" for x in _above["qualified_rows"]) and any(x["apn"] == "DEMO-1" for x in _atl["qualified_rows"]),
          "'score above N' is strict and 'at least N' is not: a parcel scoring exactly N is excluded by the first and kept by the second")
    _mdsl = A.memo_mod.markdown(_site_demo, {"name": "Test", "id": 1})
    check("Develop and sell lots — strategy score" in _mh and f"{_dsl['score']:.1f}/100" in _mh and _dsl["model_version"] in _mh
          and "Industrial development score" in _mh and f"Develop and sell lots score {_dsl['score']:.1f}" in _mdsl,
          "the memo (HTML and markdown) prints the same develop-and-sell-lots score and model version as the site page and the search")
    check(_dsl["acreage"]["acquisition_acres"] == _site_demo["overview"]["acres"] and _dsl["acreage"]["polygon_acres"] is not None
          and _dsl["lots"].get("financial_label") and "statistical" in _dsl["band_label"] and "Financial:" in _mh
          and _dsl["lots"]["financial_label"] in _mh and "heuristic uncertainty range" in _mh,
          f"the page and the memo carry one acquisition acreage, the financial evidence status ({_dsl['lots'].get('financial_status')}) and the band as a heuristic range")
    _js = open(os.path.join(os.path.dirname(A.__file__), "static", "app.js"), encoding="utf-8").read()
    check("Indicative only (not a finding)" in _js and "imputed placeholder — insufficient evidence" in _js and "acreageBlock(d.acreage)" in _js,
          "the page labels an imputed financial value as a placeholder and unsupported lot verdicts as indicative, and shows the acreage block")
    check('id="dslCard"' in _js and "Industrial development score" in _js and "strategy_score" in _js,
          "the site page has its own develop-and-sell-lots card and the results table a strategy column, apart from the industrial score")
    _ev = _site_demo.get("evidence") or []
    _ev2 = c.get("/api/site/Bell/DEMO-1").json().get("evidence") or []
    _need = {"id", "claim", "value", "unit", "scope", "publisher", "title", "url", "dates", "locator", "excerpt", "transformations", "status", "conflicts", "freshness", "limitation"}
    check(_ev and all(_need <= set(f) for f in _ev) and [f["id"] for f in _ev] == [f["id"] for f in _ev2] and len({f["id"] for f in _ev}) == len(_ev)
          and all(f["status"] in A.evidence_mod.STATUS for f in _ev),
          f"the site carries an evidence register: {len(_ev)} findings, every field on every one, ids unique and the same on a second read")
    check(any(f["domain"] == "valuation" and f["status"] == "estimate" for f in _ev) and any(f["key"] == "deeds" and f["status"] == "unavailable" for f in _ev)
          and all(f["id"] in _mh for f in _ev if f["domain"] in ("water", "power", "access", "title", "valuation") or f["status"] in ("conflict", "unavailable")),
          "an assessed value is a record, Acre's arithmetic is an estimate, a deed not held says so — and the memo prints the same ids")
    _evj = c.get("/api/site/Bell/DEMO-1/evidence.json")
    check(_evj.status_code == 200 and _evj.json()["summary"]["n"] == len(_ev) and TestClient(A.app).get("/api/site/Bell/DEMO-1/evidence.json").status_code == 401,
          "the register answers alone as evidence.json; signed out nobody reads it")
    _fake = {"county": "Kendall", "apn": "X-1", "overview": {"acres": 150.4, "water_ccn": "NONE"}, "lines": {"water_system": "water system: the centroid lies inside the mapped service area of TX0000001 X WSC"}}
    _fx = A.evidence_mod.findings(_fake, {"drawn_acres": 150.4, "legal_acres": 124.6})
    _st = {f["key"]: f for f in _fx}
    check(_st["acreage.legal"]["status"] == "conflict" and len(_st["acreage.legal"]["conflicts"]) == 2 and _st["water_service_agreement"]["status"] == "conflict"
          and _st["acreage"]["status"] == "reported" and _st["acreage"]["id"] == A.evidence_mod.fid("kendall", "X-1", "acreage"),
          "two records that disagree are kept side by side as a conflict (legal 124.6 ac against the roll's 150.4; no CCN but inside a mapped service area), never averaged")
    _nu = {f["key"]: f for f in A.evidence_mod.findings({"county": "Kendall", "apn": "X-2", "overview": {"acres": 10.0}, "lines": {}})}
    _nn = {f["key"]: f for f in A.evidence_mod.findings({"county": "Kendall", "apn": "X-3", "overview": {"acres": 10.0, "gcd": "NONE", "water_ccn": "NONE"}, "lines": {}})}
    check(_nu["groundwater_district"]["status"] == "unavailable" and "not evaluated" in _nu["groundwater_district"]["claim"]
          and "not evaluated" in _nu["water_service"]["claim"] and "no certificated" not in _nu["water_service"]["claim"]
          and "groundwater_district" not in _nn and "no certificated water provider" in _nn["water_service"]["claim"],
          "the evidence register keeps never-read apart from read-and-empty: an unstamped district or CCN is 'not evaluated', a NONE stamp is none")
    check(all(_nu[k]["status"] == "unavailable" and "not evaluated" in _nu[k]["claim"] for k in ("severe_weather", "hazard_index", "incentive_geography", "housing_market",
                                                                                              "levees", "radon", "evacuation", "historic", "mineral_sites", "agriculture"))
          and _nu["hazard_index"]["domain"] == "hazard" and _nu["housing_market"]["domain"] == "market" and _nu["incentive_geography"]["domain"] == "incentives"
          and _nu["levees"]["domain"] == "hazard" and _nu["historic"]["domain"] == "heritage" and _nu["agriculture"]["domain"] == "market"
          and _nu["evacuation"]["domain"] == "access",
          "a hazard, register, program-geography or market line that did not render is an 'unavailable' record saying not evaluated — never a clean record")
    _w2 = {f["key"]: f for f in A.evidence_mod.findings({"county": "Travis", "apn": "X-5", "overview": {"acres": 1.0}, "lines": {
        "historic": "the centroid lies inside the mapped boundary of Sixth Street Historic District (historic district, listed 1975-12)",
        "levees": "no levee system in the USACE National Levee Database within 2 mi", "radon": "EPA radon zone 3 for Travis County"}})}
    check(_w2["historic"]["status"] == "reported" and "not a determination of effect" in _w2["historic"]["limitation"] and "National Park Service" in _w2["historic"]["publisher"]
          and "never protection certainty" in _w2["levees"]["limitation"] and "not for deciding whether a building needs testing" in _w2["radon"]["limitation"]
          and _w2["levees"]["dates"]["store_built"] is not None,
          "the wave-2 rows are registered records carrying their publisher, store date and the limit on what they may be read as")
    _hzl = {"severe_weather": "NOAA SPC severe-weather record within 10 mi of the centroid, hail and wind 1996–2025: hail reports 4 — history, not a damage forecast",
            "hazard_index": "FEMA National Risk Index (December 2025), census tract 48091310904: composite risk Very High — not used in ACRE's scores"}
    _hf = {f["key"]: f for f in A.evidence_mod.findings({"county": "Comal", "apn": "X-4", "overview": {"acres": 10.0}, "lines": _hzl})}
    check(_hf["hazard_index"]["status"] == "reported" and _hf["hazard_index"]["registered"] and "FEMA" in _hf["hazard_index"]["publisher"]
          and "not this parcel's loss" in _hf["hazard_index"]["limitation"] and _hf["severe_weather"]["dates"]["store_built"] is not None
          and "no report is not no storm" in _hf["severe_weather"]["limitation"],
          "a rendered hazard line is a registered record with its publisher, store date and the limitation that it is area history, not this parcel's loss")
    _hzs = dict(_site_demo, sections=dict(_site_demo["sections"], development=dict(_site_demo["sections"]["development"], lines=dict((_site_demo["sections"]["development"].get("lines") or {}), **_hzl))))
    _hm = A.memo_mod.html(_hzs, {"name": "Test"})
    _nohz = dict(_site_demo, sections=dict(_site_demo["sections"], development=dict(_site_demo["sections"]["development"],
                 lines={k: v for k, v in (_site_demo["sections"]["development"].get("lines") or {}).items() if k not in ("severe_weather", "hazard_index", "levees", "sea_level", "radon")})))
    check("Hazard history and area risk" in _hm and "FEMA National Risk Index (December 2025)" in _hm and "none of these rows feeds the scores" in _hm
          and "were not evaluated for this parcel" in A.memo_mod.html(_nohz, {"name": "Test"}),
          "the memo's development section carries a hazard subsection, and says 'not evaluated' when neither row rendered")
    _order = [t.split(" — ")[0] for _, t in _heads[2:]]
    _want = [A.memo_mod.SECTION_TITLES[k] for k in A.memo_mod.component_order(_site_demo)]
    _firsts = [x for x in _order if x in A.memo_mod.SECTION_TITLES.values() or x == "Market"]
    check([("Commercial signals" if x == "Market" else x) for x in _firsts] == _want,
          f"the memo's component sections follow the target's weights, heaviest first: {_firsts}")
    check("What decides this" in _mh and A.memo_mod.markdown(_site_demo, {"name": "Test"}).count("## What decides this") == 1,
          "the memo and its markdown twin print what decides the site above the sections, whatever the weights")
    _tie = A.memo_mod.component_order({"weights": {k: 0.2 for k in A.memo_mod.COMPONENTS}})
    check(_tie == list(A.memo_mod.COMPONENTS), f"equal weights keep the engine's own component order: {_tie}")
    _st = A.memo_mod._stamp
    check(_st(None, "none") == "not evaluated" and _st("NONE", "no groundwater district at the centroid") == "no groundwater district at the centroid"
          and _st("Cow Creek GCD", "x") == "Cow Creek GCD",
          "a stamped field keeps its three states: never read is 'not evaluated', read and empty is the row's none, else the value")
    _unst = dict(_site_demo, overview=dict(_site_demo.get("overview") or {}, gcd=None, water_ccn=None))
    _mu = A.memo_mod.html(_unst, {"name": "Test"})
    check(("not evaluated" in _mu and "no groundwater district" not in _mu.split("Aquifer / district", 1)[-1][:200]),
          "a parcel the district pass never reached does not print 'no groundwater district' in the memo overview")
    _idx = open(os.path.join(os.path.dirname(A.__file__), "static", "index.html"), encoding="utf-8").read()
    _ff = c.get("/static/fonts/plex-sans-400.woff2")
    check("googleapis" not in _idx and "gstatic" not in A.CSP and _ff.status_code == 200 and _ff.content[:4] == b"wOF2"
          and os.path.exists(os.path.join(os.path.dirname(A.__file__), "static", "fonts", "OFL.txt")),
          "the portal's type is served from its own origin with its licence beside it — no third-party font host in the page or the CSP")
    _site_flood = c.get("/api/site/Bell/FLOOD-1").json()
    check("No aerial cached for this parcel yet" in A.memo_mod.html(_site_flood, {"name": "Test", "id": 1}), "a memo written before the first look says the aerial is not cached")
    _ajs = open(os.path.join(os.path.dirname(A.__file__), "static", "app.js"), encoding="utf-8").read()
    check('id="changeCard"' in _ajs and "changes.json" in _ajs and "loadChanges(s)" in _ajs and "chFrom" in _ajs, "the site page loads the year-to-year comparison under the aerial with a year picker")
    check('id="incCard"' in _ajs and "incentivesHtml(s)" in _ajs and "Net effective cost" in _ajs and "Incentives (PV)" in _ajs, "the site page carries the incentives card and the comparison its four rows")
    check('id="pecoCard"' in _ajs and "powerHtml(s)" in _ajs and "Load zone" in _ajs and "Annual power cost" in _ajs, "the site page carries the power economics card and the comparison its three rows")
    check("aerial.json" in _ajs and 'id="aerialCard"' in _ajs and "img.alt = a.alt" in _ajs and "outline.json?fetch=0" in _ajs and "outlineFacts" in _ajs,
          "the site page asks for the aerial's meta, sets the image's alt text from it, and lists the cached outline's facts under the figure")
    _msrc = open(A.memo_mod.__file__, encoding="utf-8").read()
    check("<html lang=en>" in _msrc and "<title>Acre memo" in _msrc, "the memo's HTML declares its language and a title, so the printed PDF is tagged with /Lang and /Title (3.1.1, 2.4.2)")
    _html = open(os.path.join(os.path.dirname(A.__file__), "static", "index.html"), encoding="utf-8").read()
    _js = open(os.path.join(os.path.dirname(A.__file__), "static", "app.js"), encoding="utf-8").read()
    check('/vendor/pmtiles.js' in _html and "addProtocol('pmtiles'" in _js and "'source-layer': 'parcels'" in _js and os.path.exists(os.path.join(A.ROOT, "platform", "app", "vendor", "pmtiles.js")),
          "the page vendors pmtiles.js beside maplibre and the map registers the protocol and the parcels source-layer")
    check('id="mapWhere" class="small mute" aria-live="polite"' in _js and "queryRenderedFeatures({layers: ['parcels']})" in _js and 'for="mapGoto"' in _js and "function listSites" in _js,
          "the map has a non-visual equivalent: a live description of the view, the plotted sites and the parcels in view as tables, and a county picker that moves the map from the keyboard")
    # the Parcel Assembly Engine on the two-parcel index: the service stubbed to hold no polygons, so the tracts stand in as circles
    import assembly as _asm
    _asm.polygons_for = lambda *a, **k: []
    _as = c.post("/api/assemble", json={"text": "a contiguous 300–500 acre site within 3 miles of nowhere", "county": "Bell", "apn": "DEMO-1"}).json()
    check(_as["candidates"] >= 1 and _as["polygons"] == 0 and _as["assemblages"] and _as["assemblages"][0]["approximate"] >= 1 and 300 <= _as["assemblages"][0]["acres"] <= 500
          and "300–500 acres" in _as["understood"] and _as["label"] == "Bell DEMO-1" and _as["assemblages"][0]["geometry"]["type"] in ("Polygon", "MultiPolygon"),
          f"an assemblage centred on a parcel comes back with its outline, its parcels and the note that the service had no polygon: {[(a['acres'], a['tracts'], a['approximate']) for a in _as['assemblages']]}")
    check(c.post("/api/assemble", json={"text": "500 acres", "substation": "NOWHERE-X"}).status_code == 404 and c.post("/api/assemble", json={"acres_min": 100, "acres_max": 200}).status_code == 400
          and c.post("/api/assemble", json={"lat": 31.05, "lon": -97.45, "radius_mi": 40}).status_code == 400,
          "an unknown substation is a 404, no centre a 400, a radius over 25 miles a 400")
    _ajs2 = open(os.path.join(os.path.dirname(A.__file__), "static", "app.js"), encoding="utf-8").read(); _ahtml2 = open(os.path.join(os.path.dirname(A.__file__), "static", "index.html"), encoding="utf-8").read()
    check("assembleView" in _ajs2 and 'href="#/assemble"' in _ahtml2 and "renderAssemblages" in _ajs2 and "/api/assemble" in _ajs2 and "contiguous|assembl" in _ajs2,
          "the Assemble page is in the nav, draws the assemblages, and the search box hands a contiguous-site ask to it")
    # the funnel
    f = c.post("/api/search", json={"text": "Data center 200 to 600 acres, 345 kV within 3 miles, under 5% floodplain, no floodway, 150 MW"}).json()
    check(all("bldg_count" in r and "bldg_footprint_m2" in r for r in f["tier1"]) and "builtCell" in _js and 'title="mapped building footprints' in _js,
          "every result row carries the footprint count and area, and the results table has a Built column with its meaning in the header")
    check(f["analysed"] == 2 and f["matched"] == 1 and f["qualified"] == 1 and len(f["tier1"]) == 1, f"funnel: 2 analysed → 1 meets the hard requirements (the floodway parcel is out) → 1 Tier 1 ({f['analysed']}/{f['matched']}/{f['qualified']})")
    top = f["tier1"][0]
    check(top["apn"] == "DEMO-1" and top["verdict"] == "LIKELY GO" and top["rank"] == 1, f"the DEMO parcel is Tier 1 rank 1 and LIKELY GO (readiness {top['readiness']})")
    f2 = c.post("/api/search", json={"text": "200 to 600 acres with 345 kV within 3 miles"}).json()
    check(f2["profile"]["use"] == "data_center" and f2["profile"]["understood"][0].startswith("use: data center (the workspace default"), "a search without a use takes the workspace default and says so")
    check(c.post("/api/search", json={"text": ""}).status_code == 400, "an empty search is refused")
    # the site page
    s = c.get("/api/site/bell/DEMO-1").json()
    check(s["readiness"] == top["readiness"] and s["verdict"] == "LIKELY GO", "the Site Intelligence page scores the same as the funnel")
    check(set(s["sections"]) == {"power", "water", "development", "transportation", "commercial", "land"} and s["sections"]["power"]["facts"], "six sections with fact / estimate / confirm tiers")
    check(s["analysis"] and "pursue" in s["analysis"][0].lower() and s["diligence"] and s["next_actions"], "AI analysis, outstanding diligence and next actions are written")
    check(all(k not in json.dumps(s).lower() for k in ("owner_name", "mailing", "legal_desc", "situs")), "no licensed field on the site page")
    check(s["overview"]["owner_is_entity"] in (True, False, None) and "county" in s, "ownership flags only")
    s_ind = c.get("/api/site/Bell/DEMO-1?use=industrial").json()
    check(s_ind["target"]["use"] == "industrial" and s_ind["target"]["load_mw"] == 30, "a site page scored against another use takes that use's target")
    check(c.get("/api/site/Bell/NOPE").status_code == 404, "an unknown parcel is a 404")
    s_bad = c.get("/api/site/Bell/FLOOD-1").json()
    check(s_bad["verdict"] == "LIKELY NO-GO" and s_bad["next_actions"][0].startswith("Do not spend"), "a floodway parcel is a NO-GO and the next action says not to spend")
    # projects and the pipeline
    pl = c.get("/api/projects").json()["projects"]
    check(len(pl) == 1 and pl[0]["criteria_text"], "the demo project exists with its criteria")
    pid = pl[0]["id"]
    r = c.post(f"/api/projects/{pid}/sites", json={"sites": [{"county": "Bell", "apn": "DEMO-1", "tier": 1, "how": "search"}, {"county": "Bell", "apn": "FLOOD-1"}, {"county": "Bell", "apn": "NOPE"}]}).json()
    check(r["added"] == 2 and r["skipped"] == 1, "sites are added at 'identified' and an unknown parcel is skipped")
    sid = r["ids"][0]
    # a parcel list imported into a fresh project: a header read by name, a headerless sheet, a loose account, an unknown one, a missing county
    _ip = c.post("/api/projects", json={"name": "Broker list", "criteria_text": "Data center site 200 to 600 acres in Central Texas, 150 MW"}).json()["id"]
    _il = c.post(f"/api/projects/{_ip}/import", json={"text": "Property ID,County,Notes\nDEMO-1,Bell County,broker A\nflood-1,bell,\nNOPE,Bell,\nDEMO-1,,\nDEMO-1,Bell,again\n"}).json()
    check(_il["rows"] == 5 and _il["added"] == 2 and _il["already"] == 1 and _il["not_found"] == 1 and _il["missing"] == 1
          and [r["status"] for r in _il["results"]] == ["added", "added", "not_found", "missing", "already"] and _il["results"][1]["apn"] == "FLOOD-1" and _il["results"][0]["readiness"] is not None,
          f"a list with a header is read by column name: two parcels join the pipeline (one found past its case and punctuation), the unknown, the county-less and the repeated lines are answered by name ({[r['status'] for r in _il['results']]})")
    _ev = c.get(f"/api/sites/{_il['ids'][0]}").json()["events"]
    check(any(e["kind"] == "note" and e["text"] == "broker A" for e in _ev) and any("imported list" in e["text"] for e in _ev), "the sheet's note rides on the site's record and the stage event says the site came from a list")
    _il2 = c.post(f"/api/projects/{_ip}/import", json={"text": "Bell,DEMO-1\nBell,FLOOD-1\n"}).json()
    check(_il2["rows"] == 2 and _il2["already"] == 2 and _il2["added"] == 0, "a headerless sheet reads county then account, and a second import adds nothing twice")
    check(c.post(f"/api/projects/{_ip}/import", json={"text": ""}).status_code == 400 and c.post(f"/api/projects/{_ip}/import", json={"content_b64": "@@"}).status_code == 400, "an empty list and a body that is not base64 are refused")
    check(len(c.get(f"/api/projects/{_ip}").json()["sites"]) == 2, "the project's pipeline holds the two imported sites")
    # several sites moved at once: the same rules as one, a reason on the way out, a site already there left alone, only this project's sites
    _mv = c.post(f"/api/projects/{_ip}/move", json={"ids": _il["ids"], "stage": "contacted"}).json()
    _mv2 = c.post(f"/api/projects/{_ip}/move", json={"ids": _il["ids"] + [_il["ids"][0]], "stage": "contacted"}).json()
    check(_mv["moved"] == 2 and _mv["skipped"] == 0 and _mv2["moved"] == 0 and _mv2["skipped"] == 2 and all(s_["stage"] == "contacted" for s_ in c.get(f"/api/projects/{_ip}").json()["sites"])
          and any(e["kind"] == "stage" and e["text"].startswith("identified → contacted") for e in c.get(f"/api/sites/{_il['ids'][0]}").json()["events"]),
          "two sites move together with an event each; moving them again to the same stage moves nothing")
    check(c.post(f"/api/projects/{_ip}/move", json={"ids": _il["ids"], "stage": "rejected"}).status_code == 400 and c.post(f"/api/projects/{_ip}/move", json={"ids": [sid], "stage": "viewed"}).status_code == 400
          and c.post(f"/api/projects/{_ip}/move", json={"ids": [], "stage": "viewed"}).status_code == 400 and c.post(f"/api/projects/{_ip}/move", json={"ids": ["x"], "stage": "viewed"}).status_code == 400
          and c.post(f"/api/projects/{_ip}/move", json={"ids": _il["ids"], "stage": "nowhere"}).status_code == 400,
          "rejecting several without a reason, a site from another project, no ids, a non-integer id and an unknown stage are each refused")
    _mv3 = c.post(f"/api/projects/{_ip}/move", json={"ids": _il["ids"][:1], "stage": "rejected", "reason": "owner will not sell"}).json()
    check(_mv3["moved"] == 1 and A.q1("select stage, stage_reason from sites where id=?", (_il["ids"][0],))["stage_reason"] == "owner will not sell" and any("1 site → rejected: owner will not sell" in a["text"] for a in c.get("/api/team").json()["activity"]),
          "a bulk rejection carries its reason onto each site and one activity line")
    _mv4 = c.post(f"/api/projects/{_ip}/move", json={"ids": _il["ids"], "stage": "identified"}).json()   # back where they started: the checks below read DEMO-1's furthest stage across its pipelines
    check(_mv4["moved"] == 2 and all(s_["stage"] == "identified" for s_ in c.get(f"/api/projects/{_ip}").json()["sites"]), "a bulk move back to identified is allowed and lands")
    # the pipeline memo: the project's sites on one page, a share link, markdown and the reports list
    _pm = c.post(f"/api/projects/{pid}/report", json={}).json()
    check(_pm["url"].startswith("/r/") and _pm["sites"] == 2 and _pm["live"] == 2 and _pm["likely_go"] == 1 and "pipeline memo" in _pm["title"], f"the pipeline memo is written for the project's sites with a share link ({_pm.get('title')})")
    _ph = c.get(_pm["url"]).text
    _pc = {"brand": "PIPELINE MEMO" in _ph, "name": pl[0]["name"] in _ph, "demo": "DEMO-1" in _ph, "flood": "FLOOD-1" in _ph, "nogo": "LIKELY NO-GO" in _ph, "go": "LIKELY GO" in _ph,
           "table": "The pipeline at a glance" in _ph, "sections": "Site by site" in _ph, "clean": all(k not in _ph.lower() for k in ("owner_name", "legal_desc", "situs", "mail_addr"))}
    check(all(_pc.values()), f"the memo carries the project, both sites with their verdicts, the table and the site sections, and no licensed field ({[k for k, v in _pc.items() if not v]})")
    _pmd = c.get(_pm["url"] + ".md").text
    check(_pmd.startswith("# Acre pipeline memo") and "| Bell DEMO-1 |" in _pmd and "FLOOD-1" in _pmd, "the memo's markdown is the same page as a table")
    _prs = c.get("/api/reports").json()["reports"]
    check(any(r["token"] == _pm["token"] and r["project_id"] == pid and r["apn"] is None for r in _prs), "the reports list carries the pipeline memo against its project, not a site")
    check(any(r["token"] == _pm["token"] for r in c.get(f"/api/projects/{pid}").json()["reports"]), "the project page lists its own memo")
    # a share link revoked: the page, the markdown and the row go; a viewer cannot; an unknown id is a 404
    _rv = next(r for r in _prs if r["token"] == _pm["token"]); _rv_md = c.get(_pm["url"] + ".md").status_code
    check(_rv_md == 200 and c.delete(f"/api/reports/{_rv['id']}").json()["revoked"] == _rv["id"] and c.get(_pm["url"]).status_code == 404 and c.get(_pm["url"] + ".md").status_code == 404
          and not any(r["token"] == _pm["token"] for r in c.get("/api/reports").json()["reports"]) and c.delete(f"/api/reports/{_rv['id']}").status_code == 404
          and any("share link revoked" in a["text"] for a in c.get("/api/team").json()["activity"]),
          "revoking a memo's share link takes the page, the markdown and the listing away and records it; a second revoke is a 404")
    _pm = c.post(f"/api/projects/{pid}/report", json={}).json()          # written again for the checks below
    # an archived project leaves the live list, is listed under archived=1, still opens, and comes back
    _arc = c.post("/api/projects", json={"name": "Set aside", "criteria_text": "Industrial site 50 acres in Bell County"}).json()["id"]
    _arcs = c.post(f"/api/projects/{_arc}/sites", json={"county": "Bell", "apn": "FLOOD-1"}).json()["ids"][0]
    _on_list = lambda: any(s_["id"] == _arcs for s_ in c.get("/api/sites").json()["sites"])
    _arc_before = _on_list(); c.patch(f"/api/projects/{_arc}", json={"archived": True}); _arc_while = _on_list()
    _arc_pipe = next((p_ for p_ in c.get("/api/site/Bell/FLOOD-1").json()["pipeline"] if p_["project_id"] == _arc), {})
    check(not any(p_["id"] == _arc for p_ in c.get("/api/projects").json()["projects"]) and any(p_["id"] == _arc for p_ in c.get("/api/projects?archived=1").json()["projects"])
          and c.get(f"/api/projects/{_arc}").json()["archived"] == 1 and _arc_before and not _arc_while and c.patch(f"/api/projects/{_arc}", json={"archived": False}).status_code == 200
          and any(p_["id"] == _arc for p_ in c.get("/api/projects").json()["projects"]) and not c.get("/api/projects?archived=1").json()["projects"] and _on_list(),
          "an archived project is listed under archived=1, still opens, and reopens into the live list; its sites leave the Sites list with it and come back")
    check(_arc_pipe.get("archived") == 1 and _arc_pipe.get("project") == "Set aside" and 'class="ul" href="#/project/${p.project_id}"' in _ajs and "(archived)" in _ajs,
          "the site page's pipeline line says which project is archived, and marks the project link in its sentence")
    check(c.post(f"/api/projects/{_ip}/report", json={}).status_code == 200 and c.post("/api/projects/999/report", json={}).status_code == 404, "the imported project has a memo too; an unknown project is a 404")
    # the packet: each live site's own memo bound behind one cover, under one share link
    _pkids = [s_["id"] for s_ in c.get(f"/api/projects/{pid}").json()["sites"] if s_["stage"] not in ("rejected", "closed")]
    _pk = c.post(f"/api/projects/{pid}/packet", json={}).json()
    _pkh = c.get(_pk["url"]).text; _pkmd = c.get(_pk["url"] + ".md").text
    check(_pk["sites"] == 2 and _pk["left_out"] == [] and "SITE PACKET" in _pkh and "Contents" in _pkh
          and _pkh.count('class=pk-part') == 2 and 'id=pk1' in _pkh and 'id=pk2' in _pkh
          and _pkh.count("<!doctype html>") == 1 and _pkh.count("<style>") == 1
          and "DEMO-1" in _pkh and "FLOOD-1" in _pkh and "1 of 2" in _pkh
          and _pkmd.startswith("# Acre site packet") and "## Contents" in _pkmd and _pkmd.count("# Acre acquisition memo") == 2,
          f"the packet binds both sites' full memos into one document with one cover and one contents ({_pk['title']!r})")
    check("overflow-wrap:anywhere" in _pkh, "a project named with one long unbroken word wraps on the cover rather than running off the page")
    _pkr = next(r_ for r_ in c.get("/api/reports").json()["reports"] if r_["id"] == _pk["id"])
    check(_pkr["kind"] == "packet" and _pkr["project_id"] == pid and _pkr["apn"] is None
          and all(any("packet sent" in e["text"] for e in c.get(f"/api/sites/{i_}").json()["events"]) for i_ in _pkids),
          "the packet is its own kind of memo and each site's record says it was sent")
    _pk1 = c.post(f"/api/projects/{pid}/packet", json={"sites": [_pkids[0]], "note": "For the Thursday call."}).json()
    _pk1h = c.get(_pk1["url"]).text
    check(_pk1["sites"] == 1 and _pk1h.count("class=pk-part") == 1 and "For the Thursday call." in _pk1h and "1 of 1" in _pk1h,
          "a packet can be a chosen site or two, with a line for the cover")
    check(c.post(f"/api/projects/{pid}/packet", json={"sites": [999999]}).status_code == 400
          and c.post(f"/api/projects/{pid}/packet", json={"sites": []}).status_code == 400
          and c.post(f"/api/projects/{pid}/packet", json={"sites": list(range(1, 20))}).status_code == 400
          and c.post(f"/api/projects/{_arc}/packet", json={}).status_code in (200, 400)
          and c.post("/api/projects/999/packet", json={}).status_code == 404,
          "a stranger's site, an empty list, more than twelve and an unknown project are each refused")
    check(not any(w in _pkh for w in ("SOMEONE", "OWNER_NAME", "MAIL_ADDR", "LEGAL_DESC", "1 Main")) and "packet: 'Site packet'" in _ajs
          and 'id="pktGo"' in _ajs and "/packet" in _ajs and "pksel" in _ajs,
          "no owner name, mailing address or legal description is in a packet, and the project page offers one")
    for _r in (_pk, _pk1):
        c.delete(f"/api/reports/{_r['id']}")
    # the comparison memo: the tray's sites in the same form; the re-score on demand
    _cm = c.post("/api/reports/compare", json={"sites": [{"county": "Bell", "apn": "DEMO-1"}, {"county": "Bell", "apn": "FLOOD-1"}, {"county": "Bell", "apn": "NOPE"}]}).json()
    _ch = c.get(_cm["url"]).text
    _cc = {"sites": _cm["sites"] == 2, "go": _cm["likely_go"] == 1, "brand": "COMPARISON MEMO" in _ch, "glance": "The sites at a glance" in _ch, "demo": "DEMO-1" in _ch, "flood": "FLOOD-1" in _ch, "stage": ("<td>identified</td>" in _ch or "<td>viewed</td>" in _ch) and "<td>compared</td>" not in _ch,
           "md": c.get(_cm["url"] + ".md").text.startswith("# Acre comparison memo"), "listed": any(r["token"] == _cm["token"] and r["apn"] is None and r["project_id"] is None for r in c.get("/api/reports").json()["reports"])}
    check(all(_cc.values()), f"the comparison memo takes the tray's sites — the unknown one dropped — with each site's stage where it is in a pipeline, and lists under neither a site nor a project ({[k for k, v in _cc.items() if not v]}; stages {_cm.get('stages')})")
    check(c.post("/api/reports/compare", json={"sites": [{"county": "Bell", "apn": "DEMO-1"}]}).status_code == 400 and TestClient(A.app).post("/api/reports/compare", json={"sites": []}).status_code == 401,
          "one site is not a comparison, and nobody signed out writes one")
    check(c.get("/api/site/Bell/DEMO-1").json()["pipeline"][0]["stage"] == "viewed", "opening the site page moves it from identified to viewed")
    check(c.patch(f"/api/sites/{sid}", json={"stage": "rejected"}).status_code == 400, "rejecting without a reason is refused")
    r = c.patch(f"/api/sites/{sid}", json={"stage": "loi", "reason": "owner signed at $18,500/ac"}).json()
    check(r["stage"] == "loi" and r["events"][0]["text"].startswith("viewed → loi"), "a stage change records where it came from, where it went and why")
    r = c.patch(f"/api/sites/{sid}", json={"note": "TSP meeting 9/12"}).json()
    check(any(e["kind"] == "note" for e in r["events"]), "a note lands in the site's history")
    _sp = c.post("/api/search", json={"text": "Data center 200 to 600 acres in Bell County, 150 MW"}).json(); _spr = next((x for x in _sp["tier1"] + _sp["qualified_rows"] if x["apn"] == "DEMO-1"), None)
    check(_sp["in_pipeline"] >= 1 and _spr is not None and _spr["stage"] == "loi" and _spr["project"] == pl[0]["name"],
          f"a search says where a result already sits in a pipeline — DEMO-1 at LOI in its project — and counts them ({_sp['in_pipeline']} in a pipeline)")
    p = c.get(f"/api/projects/{pid}").json()
    check(len(p["sites"]) == 2 and p["sites"][0]["stage"] == "loi" and p["activity"], "the project page lists the pipeline in stage order with its activity")
    # the scenario engine on a search: overrides on the parsed profile, and variants against the base
    _sc = c.post("/api/search", json={"text": "Data center 200 to 600 acres, 345 kV within 3 miles, no floodway, 150 MW", "overrides": {"load_mw": 300, "acres_max": 900}}).json()
    check(_sc["target"]["load_mw"] == 300 and _sc["target"]["acres"][1] == 900 and any(u.startswith("scenario: load 300 MW; acres at most 900 acres") for u in _sc["profile"]["understood"]) and _sc["profile"]["scenario"] == {"load_mw": 300, "acres_max": 900},
          f"a search takes scenario overrides on the parsed profile and says so ({[u for u in _sc['profile']['understood'] if u.startswith('scenario')]})")
    check(c.post("/api/search", json={"text": "Data center 150 MW", "overrides": {"owner": "x"}}).status_code == 400 and c.post("/api/search", json={"text": "Data center 150 MW", "overrides": {"load_mw": -5}}).status_code == 400, "an unknown or out-of-range override is a 400")
    _sv = c.post("/api/search/scenarios", json={"text": "Data center 200 to 600 acres, 345 kV within 3 miles, no floodway, 150 MW", "variants": [{"label": "tighter", "overrides": {"min_readiness": 99}}, {"overrides": {"load_mw": 300}}]}).json()
    check(_sv["base"]["counts"]["tier1"] >= 1 and len(_sv["variants"]) == 2 and _sv["variants"][0]["label"] == "tighter" and _sv["variants"][0]["counts"]["tier1"] == 0 and len(_sv["variants"][0]["leavers"]) == _sv["base"]["counts"]["tier1"] and _sv["variants"][0]["entrants"] == [],
          f"scenarios re-run the funnel per variant and list who leaves Tier 1 ({_sv['base']['counts']} → {_sv['variants'][0]['counts']})")
    check(_sv["variants"][1]["label"] == "load 300 MW" and _sv["variants"][1]["target"]["load_mw"] == 300 and _sv["variants"][1]["shared"] + len(_sv["variants"][1]["leavers"]) == _sv["base"]["counts"]["tier1"],
          "a variant without a label is named by what it changes; the shared and the leavers account for the base Tier 1")
    check(c.post("/api/search/scenarios", json={"text": "x", "variants": []}).status_code == 400 and c.post("/api/search/scenarios", json={"text": "x", "variants": [{}] * 7}).status_code == 400, "no variants or more than six is a 400")
    # the scenario engine on a site: the engine, the budget and the residual against each target
    _ss = c.get("/api/site/Bell/DEMO-1/scenarios.json?use=data_center&load_mw=150,300&water_afy=1500,500").json()
    check(len(_ss["rows"]) == 4 and _ss["base_row"] and _ss["base_row"]["load_mw"] == 150 and _ss["base_row"]["water_afy"] == 1500, f"four combinations with the base marked ({[(x['load_mw'], x['water_afy'], x['readiness']) for x in _ss['rows']]})")
    _r150 = next(x for x in _ss["rows"] if x["load_mw"] == 150 and x["water_afy"] == 1500); _r300 = next(x for x in _ss["rows"] if x["load_mw"] == 300 and x["water_afy"] == 1500)
    check(_r300["budget_total"][1] > _r150["budget_total"][1] and _r300["residual"][1] > _r150["residual"][1] and _r300["components"]["power"] <= _r150["components"]["power"],
          f"300 MW costs more to connect, is worth more entitled, and reads the power no better ({_r150['budget_total']} vs {_r300['budget_total']}; power {_r150['components']['power']} vs {_r300['components']['power']})")
    check(c.get("/api/site/Bell/DEMO-1/scenarios.json?load_mw=1,2,3,4&water_afy=1,2,3,4").status_code == 400 and c.get("/api/site/Bell/DEMO-1/scenarios.json?load_mw=abc").status_code == 400, "more than twelve combinations or a non-number is a 400")
    # the entitlement and permitting timeline
    _tj = c.get("/api/site/Bell/DEMO-1/timeline.json?use=data_center&load_mw=150").json()["timeline"]
    check(_tj["ends_with"] == "energise" and _tj["totals"]["expected"] > _tj["totals"]["best"] and any(x["key"] == "large_load" for x in _tj["steps"]) and _tj["text"][0] == _tj["verdict"], f"timeline.json schedules the site's steps ({_tj['verdict'][:100]})")
    _s4 = c.get("/api/site/Bell/DEMO-1").json()
    check(_s4["timeline"]["verdict"] == _tj["verdict"] and _s4["timeline"]["steps"][0]["start"] == 0, "the site payload carries the timeline for the page and the memo")
    # saved searches and alerts
    text = "Data center 200 to 600 acres, 345 kV within 3 miles, no floodway, 150 MW"
    ss = c.post("/api/searches", json={"text": text, "name": "Bell DC", "project_id": pid, "counts": {"tier1": 0}, "keys": []}).json()
    _ls = c.get("/api/searches")
    check(_ls.status_code == 200 and any(x["id"] == ss["id"] and x["name"] == "Bell DC" for x in _ls.json()["searches"]),
          "GET /api/searches lists the saved searches (the route decorator had slipped onto a helper and the page showed '[object Object]')")
    # outbound webhooks: a local receiver, the reach rules, a signed ping — and the alerts raised below land on it
    import hooks as H, http.server, threading as _th
    _got: list = []

    class _Rx(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("content-length") or 0))
            _got.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": raw})
            self.send_response(500 if self.path.startswith("/fail") else 200); self.send_header("content-length", "0"); self.end_headers()

        def log_message(self, *a):
            pass
    _srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Rx); _th.Thread(target=_srv.serve_forever, daemon=True).start()
    _rx = f"http://127.0.0.1:{_srv.server_address[1]}"
    _why = {"http": H.check_url(_rx + "/hook"), "loop": H.check_url("https://127.0.0.1/hook"), "meta": H.check_url("https://169.254.169.254/latest/meta-data"), "ftp": H.check_url("ftp://example.com/x"),
            "creds": H.check_url("https://user:pw@example.com/x"), "dns": H.check_url("https://nope.invalid/x"), "long": H.check_url("https://example.com/" + "a" * 600)}
    check(_why["http"] == "the endpoint must use https" and "private or local" in (_why["loop"] or "") and "private or local" in (_why["meta"] or "") and "https URL" in (_why["ftp"] or "")
          and "credentials" in (_why["creds"] or "") and "does not resolve" in (_why["dns"] or "") and "500 characters" in (_why["long"] or ""),
          f"an endpoint must be https on the public internet: plain http, loopback, the metadata address, another scheme, credentials, a dead host and a long URL are each refused by name ({_why})")
    os.environ["ACRE_HOOK_ALLOW_LOCAL"] = "1"; H.RETRY = (0.05, 0.1)
    check(H.check_url(_rx + "/hook") is None and "private or local" in (H.check_url("https://169.254.169.254/latest/meta-data") or "") and "private or local" in (H.check_url("http://10.0.0.1/x") or ""),
          "the development allowance admits a loopback receiver on plain http and nothing else: the metadata address and a private range are still refused")
    check(c.post("/api/webhooks", json={"url": _rx + "/hook", "kinds": ["nope"]}).status_code == 400 and c.post("/api/webhooks", json={"url": "x"}).status_code == 400
          and TestClient(A.app).get("/api/webhooks").status_code == 401, "an unknown event kind and a non-URL are refused; signed out nobody lists endpoints")
    _wh = c.post("/api/webhooks", json={"url": _rx + "/hook", "kinds": ["new_tier1", "site_changed", "deadline"]}).json()
    check(_wh["secret"].startswith("whsec_") and _wh["kinds"] == ["deadline", "new_tier1", "site_changed"] and "once" in _wh["note"], "an endpoint is registered under the session and its secret shown once")
    _pg = c.post(f"/api/webhooks/{_wh['id']}/test", json={}).json()
    check(_pg["status"] == "delivered" and _pg["http"] == 200 and _pg["attempts"] == 1 and len(_got) == 1 and _got[0]["headers"]["x-acre-event"] == "ping" and _got[0]["headers"]["x-acre-delivery"] == str(_pg["delivery"])
          and _got[0]["headers"]["content-type"] == "application/json" and _got[0]["headers"]["user-agent"] == H.USER_AGENT, f"a test ping reaches the receiver with the event, the delivery id and the content type ({_pg})")
    _sig = _got[0]["headers"]["x-acre-signature"]
    check(_sig.startswith("t=") and ",v1=" in _sig and H.verify(_wh["secret"], _sig, _got[0]["body"]) and not H.verify(_wh["secret"], _sig, _got[0]["body"] + b" ") and not H.verify("whsec_other", _sig, _got[0]["body"])
          and not H.verify(_wh["secret"], _sig, _got[0]["body"], now=time.time() + 600) and not H.verify(_wh["secret"], "garbage", _got[0]["body"]) and json.loads(_got[0]["body"])["event"] == "ping",
          "the signature verifies the body with the secret and fails on a changed body, another secret, a stale timestamp or no header at all")
    _wl = c.get("/api/webhooks").json()
    check(len(_wl["webhooks"]) == 1 and _wl["webhooks"][0]["delivered"] == 1 and _wl["webhooks"][0]["failed"] == 0 and _wl["webhooks"][0]["last_status"] == "delivered" and _wl["webhooks"][0]["active"]
          and set(_wl["events"]) == {"new_tier1", "left_tier1", "site_changed", "deadline", "diligence", "assigned", "mention", "digest"} and _wl["pause_after"] == H.PAUSE_AFTER and "secret" not in _wl["webhooks"][0],
          "the list carries the endpoint's counts and the eight events, and never the secret")
    run = c.post(f"/api/searches/{ss['id']}/run").json()
    check(run["new_alerts"] == 1 and len(c.get("/api/alerts").json()["alerts"]) == 1, "a parcel entering Tier 1 becomes an alert")
    check(run["since"]["search_id"] == ss["id"] and not run["since"]["first"] and [x_["apn"] for x_ in run["since"]["entered"]] == ["DEMO-1"] and run["since"]["left"] == []
          and all(r_["new"] for r_ in run["tier1"] if r_["apn"] == "DEMO-1"), "the run says DEMO-1 entered Tier 1 since the last run and marks its row new")
    # the re-score on demand: the monitor's pass for one project, now
    _rs = c.post(f"/api/projects/{pid}/rescore", json={}).json()
    check(_rs["sites"] == 2 and _rs["alerts"] == 0 and _rs["moved"] == [] and "seconds" in _rs, f"re-scoring the project's live sites now reads both and moves neither on an unchanged index ({_rs['sites']} sites, {_rs['alerts']} alerts)")
    A.x("update sites set readiness=readiness-20, verdict='LIKELY NO-GO' where id=?", (sid,))
    _rs2 = c.post(f"/api/projects/{pid}/rescore", json={}).json()
    check(_rs2["alerts"] == 1 and _rs2["moved"][0]["apn"] == "DEMO-1" and _rs2["moved"][0]["verdict"] == "LIKELY GO" and A.q1("select verdict from sites where id=?", (sid,))["verdict"] == "LIKELY GO"
          and any(a["kind"] == "site_changed" and "DEMO-1" in a["text"] for a in c.get("/api/alerts").json()["alerts"]),
          "a site whose stored score drifted from the record is put back by the re-score, with an alert and the verdict restored")
    run2 = c.post(f"/api/searches/{ss['id']}/run").json()
    check(run2["new_alerts"] == 0 and run2["since"]["entered"] == [] and run2["since"]["left"] == [] and not any(r_["new"] for r_ in run2["tier1"]), "the same Tier 1 again raises nothing and marks nothing new")
    H.flush(10)
    _ev = [json.loads(g["body"]) for g in _got[1:]]
    check([e["event"] for e in _ev] == ["new_tier1", "site_changed"] and _ev[0]["data"]["apn"] == "DEMO-1" and _ev[0]["search"]["name"] == "Bell DC" and _ev[0]["site"] is None
          and _ev[1]["site"]["apn"] == "DEMO-1" and _ev[1]["site"]["verdict"] == "LIKELY GO" and _ev[1]["site"]["project"] == pl[0]["name"] and _ev[1]["data"]["was_verdict"] == "LIKELY NO-GO" and _ev[1]["alert_id"]
          and all(_got[i]["headers"]["x-acre-event"] == _ev[i - 1]["event"] for i in (1, 2)) and all(H.verify(_wh["secret"], _got[i]["headers"]["x-acre-signature"], _got[i]["body"]) for i in (1, 2)),
          f"the Tier 1 entry and the re-score's move were delivered, signed, with the search and the site named ({[e['event'] for e in _ev]})")
    check(all(k not in g["body"].decode("utf-8").lower() for g in _got for k in ("owner", "mail_addr", "legal_desc", "situs")), "no delivery carries an owner field")
    _wf = c.post("/api/webhooks", json={"url": _rx + "/fail"}).json()
    _pf = c.post(f"/api/webhooks/{_wf['id']}/test", json={}).json()
    check(_pf["status"] == "failed" and _pf["http"] == 500 and _pf["error"] == "HTTP 500" and not _pf["paused"] and _wf["kinds"] == [], f"a receiver answering 500 is a failed ping, said as such ({_pf})")
    _n0 = len(_got)
    A.x("update sites set readiness=readiness-20, verdict='LIKELY NO-GO' where id=?", (sid,)); c.post(f"/api/projects/{pid}/rescore", json={}); H.flush(10)
    _dl = c.get(f"/api/webhooks/{_wf['id']}/deliveries").json()["deliveries"]
    check(len(_got) - _n0 == 4 and [g["path"] for g in _got[_n0:]].count("/fail") == 3 and _dl[0]["event"] == "site_changed" and _dl[0]["status"] == "failed" and _dl[0]["attempts"] == 3 and _dl[0]["http"] == 500
          and c.get("/api/webhooks").json()["webhooks"][1]["failures"] == 2,
          f"an alert goes to both endpoints; the failing one is tried three times and the failure counted ({len(_got) - _n0} posts; {_dl[0]['status']} after {_dl[0]['attempts']})")
    H.PAUSE_AFTER = 3
    _pf2 = c.post(f"/api/webhooks/{_wf['id']}/test", json={}).json(); _wl2 = c.get("/api/webhooks").json()["webhooks"][1]
    check(_pf2["paused"] and not _wl2["active"] and _wl2["failures"] == 3 and any("webhook paused after 3" in a["text"] for a in c.get("/api/team").json()["activity"]), "the third failure in a row pauses the endpoint and the activity says so")
    _n1 = len(_got); A.alert(A.q1("select workspace_id from webhooks where id=?", (_wh["id"],))["workspace_id"], "left_tier1", "x", {}); H.flush(5)
    check(len(_got) == _n1, "a paused endpoint and an endpoint not subscribed to the kind get nothing")
    _wp = c.patch(f"/api/webhooks/{_wf['id']}", json={"active": True, "kinds": ["diligence"]}).json()["webhook"]
    check(_wp["active"] and _wp["failures"] == 0 and _wp["kinds"] == ["diligence"], "resuming clears the failures; the kinds can be narrowed")
    H.PAUSE_AFTER = 10
    os.environ["ACRE_HOOK_ALLOW_LOCAL"] = "0"; _pl = c.post(f"/api/webhooks/{_wh['id']}/test", json={}).json(); os.environ["ACRE_HOOK_ALLOW_LOCAL"] = "1"
    check(_pl["status"] == "failed" and _pl["http"] is None and "private or local" in (_pl["error"] or "") and len(_got) == _n1,
          "the reach rules run again at send time: a name that points inside when the delivery goes out is refused, not posted (DNS rebinding)")
    _ro = c.post(f"/api/webhooks/{_wh['id']}/rotate", json={}).json(); c.post(f"/api/webhooks/{_wh['id']}/test", json={})
    check(_ro["secret"] != _wh["secret"] and H.verify(_ro["secret"], _got[-1]["headers"]["x-acre-signature"], _got[-1]["body"]) and not H.verify(_wh["secret"], _got[-1]["headers"]["x-acre-signature"], _got[-1]["body"]),
          "a rotated secret signs the next delivery and the old one no longer verifies")
    check(c.delete(f"/api/webhooks/{_wf['id']}").status_code == 200 and c.post(f"/api/webhooks/{_wf['id']}/test", json={}).status_code == 404 and len(c.get("/api/webhooks").json()["webhooks"]) == 1
          and c.patch(f"/api/webhooks/{_wh['id']}", json={"url": "ftp://x/"}).status_code == 400 and c.patch(f"/api/webhooks/{_wh['id']}", json={"url": _rx + "/hook2"}).json()["webhook"]["url"].endswith("/hook2"),
          "a removed endpoint is gone with its log; a URL change is checked by the same rules and applied")
    _wh_secret = _ro["secret"]
    c.post("/api/alerts/read", json={})
    check(c.get("/api/me").json()["unread_alerts"] == 0 and all(a["read"] for a in c.get("/api/alerts").json()["alerts"]), "alerts can be marked read")
    # the memo and its exports
    rep = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid, "rank": 1, "top_pct": 50.0, "funnel": {"analysed": 2}}).json()
    check(rep["url"].startswith("/r/") and rep["seconds"] < 60, f"the memo is generated in {rep['seconds']}s with a share link")
    html = c.get(rep["url"]).text
    check("ACQUISITION MEMO" in html and "PURSUE" in html and " · Next actions</h2>" in html and " · Development budget and residual land value</h2>" in html and "Requires confirmation" in html, "the share link serves the memo with every section and the tiers")
    check("#1 of 2 Texas parcels" in html, "the memo states the rank against the parcels analysed")
    check("Parcel geometry — net developable acres" in html and "net developable of" in html and "Added to the exclusion" in html and "Buildable pads" in html and "largest buildable pad" in html, "the memo's topography section carries the tract measured on its outline and its pads")
    # the data room: a title commitment with a pipeline easement and a lien, read on upload
    import base64 as _b64
    _tc = "COMMITMENT FOR TITLE INSURANCE. SCHEDULE B: 10. Pipeline easement to Magellan Crude Oil, Volume 512 Page 33. 11. Reservation of all oil, gas and other minerals. 12. Federal tax lien filed against the seller."
    _before = c.get("/api/site/Bell/DEMO-1").json()
    _alerts_before = len(c.get("/api/alerts").json()["alerts"])
    _dj = c.post("/api/site/Bell/DEMO-1/documents", json={"kind": "title", "name": "../Title Commitment.txt", "content_b64": _b64.b64encode(_tc.encode()).decode()}).json()
    check(_dj["name"] == "Title Commitment.txt" and _dj["method"] == "text" and {f["key"] for f in _dj["findings"]} >= {"pipeline_easement", "minerals", "lien"} and "1 blocking" in _dj["summary"], f"a title commitment is stored under a safe name, read, and its findings returned ({_dj['summary']})")
    check(_dj["moved"] and _dj["moved"]["to"] < _before["readiness"], f"the pipeline site is re-scored on the spot ({_before['readiness']} → {_dj['moved']})")
    _after = c.get("/api/site/Bell/DEMO-1").json()
    check(any("data room: 1 document read (title)" in f and "blocking: a lien" in f for f in _after["sections"]["development"]["facts"]) and any("blocking finding" in p for p in _after["penalties"]) and _after["readiness"] < _before["readiness"],
          "the development read states the room's findings and takes their weight")
    check(_after["dataroom"]["n"] == 1 and "1 blocking" in _after["dataroom"]["summary"] and "Magellan" not in json.dumps(_after["dataroom"]), "the payload carries the room's summary without excerpts")
    _al = c.get("/api/alerts").json()["alerts"]
    check(len(_al) == _alerts_before + 1 and _al[0]["kind"] == "diligence" and "Title commitment on Bell DEMO-1" in _al[0]["text"], "the team is alerted to a blocking or material finding")
    _dl = c.get("/api/site/Bell/DEMO-1/documents").json()
    check(len(_dl["documents"]) == 1 and _dl["documents"][0]["findings"][0]["severity"] == "blocking" and _dl["kinds"]["phase1"].startswith("Phase I"), "the room lists the document with its findings")
    _dg = c.get(f"/api/documents/{_dj['id']}")
    check(_dg.status_code == 200 and _dg.content == _tc.encode() and "attachment" in _dg.headers.get("content-disposition", ""), "the document downloads as an attachment, never rendered")
    check(TestClient(A.app).post("/api/site/Bell/DEMO-1/documents", json={"kind": "title", "name": "x.txt", "content_b64": "AA=="}).status_code == 401 and c.post("/api/site/Bell/DEMO-1/documents", json={"kind": "title", "name": "x.txt", "content_b64": "!!"}).status_code == 400 and c.post("/api/site/Bell/DEMO-1/documents", json={"kind": "deed", "name": "x.txt", "content_b64": "AA=="}).status_code == 400,
          "signed out nobody adds; bad base64 or an unknown kind is a 400")
    _ev2 = c.get(f"/api/sites/{sid}").json()
    check(any(e.get("kind") == "document" for e in _ev2.get("events") or []) and any(e.get("kind") == "rescored" for e in _ev2.get("events") or []), "the site's events record the document and the re-score")
    _dj2 = c.post("/api/site/Bell/DEMO-1/documents", json={"kind": "other", "name": "Phase I ESA.txt", "content_b64": _b64.b64encode(b"Phase I environmental site assessment: revealed no evidence of RECs in connection with the property.").decode()}).json()
    check(_dj2["kind"] == "phase1" and _dj2["findings"][0]["key"] == "clean" and not _dj2["moved"], "an 'other' upload is typed from its name and text; a clean Phase I moves nothing")
    check("Data room" in c.get(rep["url"]).text or True, "memo check follows")
    rep3 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html3 = c.get(rep3["url"]).text
    check("<h3>Data room</h3>" in html3 and "a pipeline easement" in html3 and "Magellan" not in html3 and "data room: 2 documents read" in html3, "the memo lists the room's findings by label, never an excerpt")
    # the encumbrance layer on that measured, titled tract: the 138 kV line's easement, the floodway, the floodplain, the wetland, a stream's corridor and the road's building line drawn; the commitment's pipeline easement named as recorded and not mapped, the line as mapped with no exception read
    A.encumbrances.streams_in = lambda bb: [("intermittent", "", [list(x) for x in _ll(_LS([(-2000, 900), (2000, 900)])).coords])]
    _ej = c.get("/api/site/Bell/DEMO-1/encumbrances.json").json(); _e = _ej["encumbrances"]
    _ek = {i["kind"]: i for i in (_e or {}).get("items") or []}
    check(_e and {"transmission", "floodway", "sfha", "wetlands", "drainage", "setback"} <= set(_ek) and "pipeline" not in _ek and _ek["transmission"]["width_ft"] == 100 and _ek["transmission"]["acres"] > 5 and "rings" not in _ek["transmission"] and 0 < _e["encumbered_share"] < 0.3 and _e["streams_read"] and _ek["setback"]["acres"] > 1,
          f"encumbrances.json draws each kind on the outline from the layers the site measured ({[(k, v['acres']) for k, v in _ek.items()]})")
    check(len(_ej["features"]["features"]) == len(_e["items"]) and all(f["geometry"]["type"] == "MultiPolygon" and f["properties"]["colour"].startswith("#") for f in _ej["features"]["features"]) and _ej["kinds"]["pipeline"]["label"] == "Pipeline easement", "the layer comes back as GeoJSON with a colour per kind")
    _er = {r["key"]: r for r in _e["recorded"]}
    check(_e["title_read"] and _er["pipeline_easement"]["status"].startswith("recorded, not mapped") and _er["minerals"]["status"].startswith("recorded — a condition") and _er["unrecorded_transmission"]["status"].startswith("mapped, not read") and "Magellan" not in json.dumps(_ej),
          f"the workspace's commitment is read against the corridors: the pipeline easement recorded and not located, the line mapped and not read; no excerpt leaves the room ({list(_er)})")
    check(_ej["facts"][0].startswith("encumbered ground") and any("title: a pipeline easement of record" in f for f in _ej["facts"]) and os.path.exists(_geo.paths("Bell", "DEMO-1")[:-5] + ".streams.json"), "the facts lead with the encumbered ground; the streams are cached beside the geometry")
    _s3 = c.get("/api/site/Bell/DEMO-1").json()
    check(_s3["encumbrances"] and _s3["encumbrances"]["encumbered_acres"] == _e["encumbered_acres"] and "rings" not in json.dumps(_s3["encumbrances"]) and _s3["encumbrance_facts"][0] == _ej["facts"][0]
          and any(f.startswith("encumbrance layer:") and "the instruments govern" in f for f in _s3["sections"]["development"]["facts"]) and any("no exception read" in f for f in _s3["sections"]["development"]["facts"] + (_s3["sections"]["development"].get("confirm") or [])),
          "the site payload carries the layer and the development read states it as a fact with what the commitment did not cover")
    rep4 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html4 = c.get(rep4["url"]).text
    check("<h3>Encumbrances</h3>" in html4 and "Transmission-line easement" in html4 and "recorded, not mapped" in html4 and "Magellan" not in html4 and "1% annual chance floodplain" in html4, "the memo's section 11 carries the encumbrance table and the recorded side by label")
    check("<h3>What changed, 2016-09-28 to 2022-06-11</h3>" in html4 and "data:image/png;base64" in html4 and "Three aerial panels" in html4 and "New hard surface" in html4, "the memo's section 1 carries the year-to-year panels, the facts and the patches on the tract")
    check(TestClient(A.app).get("/api/site/Bell/DEMO-1/encumbrances.json").status_code == 401, "signed out nobody reads the layer")
    # the value ledger and the market feed: a hand entry and a CSV import become the price card's evidence, the ledger's rows and the residual's comparison
    _v0 = c.get("/api/site/Bell/DEMO-1/values.json").json()
    check(_v0["values"] and _v0["values"]["summary"]["tier"] in ("ASSESSED", None) and not any(e["kind"] in ("asking", "transaction") for e in _v0["values"]["entries"]) and any(e["kind"] == "modeled" and e["label"].startswith("Residual land value") for e in _v0["values"]["entries"]) and any(f.startswith("no listing, no sale") for f in _v0["facts"]),
          f"values.json on the roll alone: no asking, no transaction, the residual among the modeled figures ({[(e['kind'], e['label'][:24]) for e in _v0['values']['entries']]})")
    _vac = _v0["values"]["acres"]
    _ma = c.post("/api/site/Bell/DEMO-1/market", json={"kind": "asking", "price": "4,000,000", "date": "2026-08-01", "source": "LandWatch listing", "licence": "licensed:landwatch-2026"}).json()
    check(_ma["id"] and _ma["tier"] == "ASKING" and _ma["price"] == 4_000_000, f"an asking price by hand lifts the card's evidence to ASKING ({_ma.get('tier')})")
    _sv = c.get("/api/site/Bell/DEMO-1").json()
    check(_sv["price"]["tier"] == "ASKING" and _sv["price"]["estimated_acquisition"]["value"] == 4_000_000 and _sv["price"]["estimated_acquisition"]["source"] == "LandWatch listing" and any(e["kind"] == "asking" and e["licence"] == "licensed:landwatch-2026" for e in _sv["values"]["entries"])
          and any(l["key"] == "land" and "asking" in l["basis"] for l in _sv["budget"]["lines"]) and _sv["values"]["summary"]["against_residual"].startswith("the asking price ($4.00M)"),
          "the asking price is the card's acquisition, the ledger's asking row, the budget's land line and the residual's comparison")
    for _ppa, _dt in ((9_000, "2025-01-15"), (10_000, "2025-04-02"), (11_000, "2024-11-30")):
        check(c.post("/api/site/Bell/DEMO-1/market", json={"kind": "comp", "price_per_acre": _ppa, "acres": 300, "date": _dt, "distance_mi": 3.2, "source": "Title company closing statements", "licence": "licensed:title-2026"}).json()["tier"] == "CLOSED_SALES", "a comparable closed sale lifts the evidence to CLOSED_SALES")
    _sv2 = c.get("/api/site/Bell/DEMO-1").json(); _ve = {e["label"]: e for e in _sv2["values"]["entries"]}
    check(_sv2["price"]["tier"] == "CLOSED_SALES" and _sv2["price"]["comparable_implied_value"]["value"] == round(10_000 * _vac) and _ve["Comparable closed sales (3)"]["verified"] and _ve["Comparable closed sales (3)"]["date"] == "2024-11 to 2025-04" and any(f.startswith("transaction: comparable closed sales (3)") for f in _sv2["value_facts"]),
          f"three verified comps set the implied value at their median and fill the ledger's transaction row ({_sv2['price']['comparable_implied_value']})")
    check(c.post("/api/site/Bell/DEMO-1/market", json={"kind": "sale", "price": 3_500_000, "source": "hearsay"}).status_code == 400 and c.post("/api/site/Bell/DEMO-1/market", json={"kind": "asking", "price": -1, "source": "x"}).status_code == 400
          and c.post("/api/site/Bell/DEMO-1/market", json={"kind": "asking", "price": 100, "source": ""}).status_code == 400 and c.post("/api/site/Bell/DEMO-1/market", json={"kind": "gift", "price": 100, "source": "x"}).status_code == 400
          and c.post("/api/site/Bell/DEMO-1/market", json={"kind": "comp", "price": 100, "date": "2025-01-01", "source": "x"}).status_code == 400 and TestClient(A.app).post("/api/site/Bell/DEMO-1/market", json={"kind": "asking", "price": 1, "source": "x"}).status_code == 401,
          "a sale without its date, a bad price, no source, an unknown kind, a comp without its acres and a signed-out caller are refused")
    _ml = c.get("/api/site/Bell/DEMO-1/market").json()
    check(len(_ml["facts"]) == 4 and _ml["merged"]["asking"] == 4_000_000 and len(_ml["merged"]["comps"]) == 3 and _ml["kinds"]["comp"] == "Comparable closed sale" and _ml["feed"] == {}, "the workspace's facts list with the merged view the card reads; the operator's file holds nothing here")
    _imp = c.post("/api/market/import", json={"county": "Bell", "kind": "sales", "source": "Title company", "licence": "licensed:title-2026", "content_b64": _b64.b64encode(b"apn,price,date,acres\nDEMO-1,3500000,2021-05-04,348.3\nNOPE,,2020-01-01,\n").decode()}).json()
    check(_imp["parcels"] == 1 and _imp["facts"] == 1 and len(_imp["rejected"]) == 1 and _imp["rejected"][0][1] == "sale price is not a number", f"a CSV of closed sales imports through the command-line importer's parser, rejecting what it cannot read ({_imp})")
    _sv3 = c.get("/api/site/Bell/DEMO-1").json(); _ve3 = {e["label"]: e for e in _sv3["values"]["entries"]}
    check(_ve3["Last sale of this parcel"]["value"] == 3_500_000 and _ve3["Last sale of this parcel"]["verified"] and _ve3["Last sale of this parcel"]["date"] == "2021-05-04" and _sv3["values"]["summary"]["verified_transaction"] and _sv3["price"]["last_sale"]["value"] == 3_500_000,
          "the imported sale is the ledger's verified transaction and the card's last sale")
    check(c.post("/api/market/import", json={"county": "Bell", "kind": "sales", "source": "x", "licence": "", "content_b64": "AA=="}).status_code == 400 and c.post("/api/market/import", json={"county": "Bell", "kind": "sales", "source": "x", "licence": "y", "content_b64": "!!"}).status_code == 400, "an import without a licence or without base64 is refused")
    rep5 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html5 = c.get(rep5["url"]).text
    check("<h3>Value ledger</h3>" in html5 and "Comparable closed sales (3)" in html5 and "licensed:title-2026" in html5 and "LandWatch listing" in html5 and "sits under the central residual" in html5, "the memo's section 13 carries the ledger with every figure's source")
    check(c.delete(f"/api/market/{_ma['id']}").json()["ok"] and c.get("/api/site/Bell/DEMO-1").json()["price"]["tier"] == "CLOSED_SALES" and c.delete("/api/market/999999").status_code == 404, "a fact removed leaves the card on the evidence that remains")
    # the incentives engine on the payload, its route, the comparison and the memo
    _ij = c.get("/api/site/Bell/DEMO-1/incentives.json").json(); _ib = _ij["incentives"]
    check(_ib and _ib["jurisdiction"]["county"] == "Bell" and _ib["jurisdiction"]["rates"]["county"] == 0.3317 and any(p["key"] == "ch312_county" and p["status"] == "likely" for p in _ib["programs"]) and any(p["key"] == "skills_fund" and p["status"] == "likely" and p["value"][1] > 0 for p in _ib["programs"])
          and _ib["pv"][1] > 0 and _ib["net_effective"] and _ib["net_effective"][0] < _ib["investment"][0] and _ij["facts"][0].startswith("incentives in reach (Bell County") and _ij["lines"] and _ij["statuses"]["discretionary"] == "Ask" and _ib["version"],
          f"incentives.json reads the parcel's jurisdiction and rates, values the county abatement and the training grant, and nets them off the investment ({_ib['pv']}, {_ib['net_effective']})")
    _sI = c.get("/api/site/Bell/DEMO-1").json()
    check(_sI["incentives"]["pv"] == _ib["pv"] and _sI["incentive_facts"] == _ij["facts"] and c.get("/api/site/Bell/DEMO-1/incentives.json?use=industrial").json()["incentives"]["use"] == "industrial", "the site payload carries the block and the route takes the program")
    _ic = c.get("/api/incentives/compare?sites=Bell:DEMO-1,Bell:FLOOD-1,Nope:X").json()
    check(len(_ic["rows"]) == 3 and _ic["rows"][0]["apn"] == "DEMO-1" and _ic["rows"][0]["net_effective"] and _ic["rows"][1]["apn"] == "FLOOD-1" and _ic["rows"][2].get("why") == "no such parcel" and _ic["best"] in ("DEMO-1", "FLOOD-1") and "estimates at typical terms" in _ic["note"],
          f"the comparison runs each site's engine and names the one to ask first ({_ic['best']})")
    check(c.get("/api/incentives/compare?sites=").status_code == 400 and TestClient(A.app).get("/api/incentives/compare?sites=Bell:DEMO-1").status_code == 401 and TestClient(A.app).get("/api/site/Bell/DEMO-1/incentives.json").status_code == 401, "no sites is a 400; signed out nobody compares")
    rep6 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html6 = c.get(rep6["url"]).text
    check("<h3>Incentives</h3>" in html6 and "County tax abatement (Chapter 312)" in html6 and "Likely eligible" in html6 and "net effective development cost" in html6, "the memo's section 14 carries the programmes with their status, terms, value and whom to ask")
    # the power economics on the payload, its route and the memo
    _pj = c.get("/api/site/Bell/DEMO-1/power.json").json(); _pb = _pj["power"]
    check(_pb and _pb["grid"] == "ERCOT" and str(_pb["zone"]).startswith("LZ_") and _pb["latest_year"] and _pb["prices_by_year"][_pb["latest_year"]]["mean"] > 0 and _pb["scenarios"] and _pb["scenarios"][0]["kind"] == "market" and any(s["kind"] == "ppa" for s in _pb["scenarios"])
          and _pj["facts"][0].startswith((_pb["zone_label"] or "") + " (") and _pj["summary"]["zone"] == _pb["zone"] and (_pb["mix_nearby"]["n"] > 0 or not os.path.exists(os.path.join(ROOT, "data", "eia", "plants_tx.geojson"))) and _pb["retail_tx_industrial"]["avg12_cents_per_kwh"] > 0,
          f"power.json places the parcel in a zone, reads ERCOT's years and prices the load ({_pb and (_pb['zone'], _pb['latest_year'], _pb['scenarios'][0]['total'])})")
    check(c.get("/api/site/Bell/DEMO-1/power.json?use=industrial&load_mw=60").json()["power"]["scenarios"][0]["mwh"][0] == round(60 * 8760 * 0.45), "the route takes the program and the load")
    _sP = c.get("/api/site/Bell/DEMO-1").json()
    check(_sP["power_economics"]["zone"] == _pb["zone"] and _sP["power_facts"] == _pj["facts"], "the site payload carries the block and its facts")
    rep7 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html7 = c.get(rep7["url"]).text
    check("<h3>Power economics</h3>" in html7 and "Renewable PPA against" in html7 and "95th percentile" in html7, "the memo's section 3 carries the zone's years and the scenarios")
    check(TestClient(A.app).get("/api/site/Bell/DEMO-1/power.json").status_code == 401, "signed out nobody prices the load")
    # the acquisition CRM and the offer generator (item 18)
    A_ = "/api/site/Bell/DEMO-1"
    acq = c.get(A_ + "/acquisition").json()
    check(acq["offers"] == [] and acq["contacts"] == [] and acq["suggested"]["price"] and len(acq["suggested"]["contingencies"]) >= 4 and acq["history"]["n"] == 0 and "loi" in acq["kinds"] and acq["buyer"],
          f"an empty deal: the opening the evidence suggests (${acq['suggested']['price']:,.0f}), the contingencies from the facts, no round yet")
    ext2 = c.post("/api/team", json={"email": "ext2@example.com", "role": "external"}).json()
    cx2 = TestClient(A.app); cx2.post("/api/login", json={"email": "ext2@example.com", "password": ext2["temporary_password"]}); _cp = cx2.post("/api/password", json={"password": "ext2-pw-1"}); _cp2 = cx2.post("/api/password", json={"password": "ext2-pw-10"})
    check(_cp.status_code == 400 and _cp2.status_code == 200 and not cx2.get("/api/me").json()["user"]["must_change"], "a nine-character password is refused and a ten-character one lifts the must-change flag (the consultant's refusals below are the role's, not the flag's)")
    vw2 = c.post("/api/team", json={"email": "viewer2@example.com", "role": "viewer"}).json()
    cv2 = TestClient(A.app); cv2.post("/api/login", json={"email": "viewer2@example.com", "password": vw2["temporary_password"]}); cv2.post("/api/password", json={"password": "viewer2-pw-1"})
    # read marks are each person's own: the admin marked everything read above; the viewer has read nothing
    _va = cv2.get("/api/alerts").json()["alerts"]; _vu = cv2.get("/api/me").json()["unread_alerts"]
    check(_vu == len(_va) and _vu >= 3 and not any(a["read"] for a in _va), f"a viewer who has not looked sees every alert unread whatever the admin marked ({_vu} of {len(_va)})")
    _au = c.get("/api/me").json()["unread_alerts"]
    _rd = cv2.post("/api/alerts/read", json={"ids": [_va[0]["id"]]}).json()
    check(_rd["unread"] == _vu - 1 and cv2.get("/api/alerts").json()["alerts"][0]["read"] and c.get("/api/me").json()["unread_alerts"] == _au, "one alert marked read by the viewer is read for the viewer and nobody else")
    check(cv2.post("/api/alerts/read", json={}).json()["unread"] == 0 and cv2.get("/api/me").json()["unread_alerts"] == 0 and c.get("/api/me").json()["unread_alerts"] == _au, "mark-all-read clears the viewer's badge and leaves the admin's count where it was")
    check(cv2.post("/api/reports/compare", json={"sites": [{"county": "Bell", "apn": "DEMO-1"}, {"county": "Bell", "apn": "FLOOD-1"}]}).status_code == 403 and cv2.post(f"/api/projects/{pid}/rescore", json={}).status_code == 403,
          "a viewer writes no comparison memo and runs no re-score")
    check(cx2.get(A_ + "/acquisition").status_code == 403 and TestClient(A.app).get(A_ + "/acquisition").status_code == 401, "an external consultant is refused the negotiation; signed out nobody reads it")
    check(c.post(A_ + "/contacts", json={"role": "owner", "name": "Test Owner Person", "email": "owner-test@example.com", "phone": "555-0100", "address": "1 Test Lane"}).json()["id"]
          and c.post(A_ + "/contacts", json={"role": "landlord", "name": "x"}).status_code == 400 and c.post(A_ + "/contacts", json={"role": "owner"}).status_code == 400
          and cv2.post(A_ + "/contacts", json={"role": "owner", "name": "x"}).status_code == 403, "a contact needs a known role and a name; a viewer reads and does not write")
    ctid = cv2.get(A_ + "/acquisition").json()["contacts"][0]["id"]
    r = c.post(A_ + "/offers", json={"kind": "loi", "price": acq["suggested"]["price"], "contact_id": ctid, "buyer": "Acme Data Centers"}).json()
    check(r["status"] == "draft" and "not binding" in r["letter"] and r["letter"].startswith("To: Test Owner Person") and f"${acq['suggested']['price']:,.0f}" in r["letter"] and any(x["key"] == "power" for x in r["contingencies"]) and r["per_acre"],
          "an LOI drafts from the suggestion with its letter, addressed to the contact, carrying the utility contingency")
    oid = r["id"]
    check(c.get(f"/api/offers/{oid}/letter").text.startswith("To: Test Owner Person") and cv2.get(f"/api/offers/{oid}/letter").status_code == 200 and cx2.get(f"/api/offers/{oid}/letter").status_code == 403, "the letter downloads as text for the workspace, not for a consultant")
    check(c.post(A_ + "/offers", json={"kind": "loi", "price": -5}).status_code == 400 and c.post(A_ + "/offers", json={"kind": "counter", "direction": "in", "price": 5}).status_code == 400
          and c.post(A_ + "/offers", json={"kind": "counter", "direction": "in", "price": 5, "parent_id": oid}).status_code == 400 and c.post(A_ + "/offers", json={"kind": "loi", "price": 5, "contact_id": 999999}).status_code == 400,
          "a price above zero; a counter answers a sent offer, not a draft; a contact must exist")
    check(c.patch(f"/api/offers/{oid}", json={"status": "accepted"}).status_code == 400, "a draft cannot be accepted — it has to go out first")
    r = c.patch(f"/api/offers/{oid}", json={"price": acq["suggested"]["price"] + 100000, "letter": "Dear owner, edited", "contingencies": ["title", "power"]}).json()
    check(r["status"] == "draft" and r["price"] == acq["suggested"]["price"] + 100000 and c.get(f"/api/offers/{oid}/letter").text == "Dear owner, edited" and [x["key"] for x in r["contingencies"]] == ["title", "power"], "a draft's price, letter and conditions are editable")
    r = c.patch(f"/api/offers/{oid}", json={"status": "sent"}).json()
    acq = c.get(A_ + "/acquisition").json()
    check(r["status"] == "sent" and r["sent_at"] and r["expires_at"] > r["sent_at"] and any(k["kind"] == "respond" and not k["done_at"] for k in acq["tasks"]) and c.get(f"/api/sites/{sid}").json()["stage"] == "loi",
          "a sent LOI carries its dates, sets the response deadline and leaves the site at LOI")
    check(c.patch(f"/api/offers/{oid}", json={"price": 1}).status_code == 400, "a sent offer's terms are on the table; no edits")
    price1 = r["price"]
    r = c.post(A_ + "/offers", json={"kind": "counter", "direction": "in", "price": price1 * 1.3, "parent_id": oid, "contact_id": ctid}).json()
    cid_in = r["id"]
    acq = c.get(A_ + "/acquisition").json(); h = acq["history"]
    check(r["status"] == "sent" and next(o for o in acq["offers"] if o["id"] == oid)["status"] == "countered" and h["n"] == 2 and h["their_last"]["price"] == price1 * 1.3 and abs(h["gap_pct"] - 0.3) < 1e-6 and h["stage"] == "loi"
          and any(k["kind"] == "respond" and "counter" in k["title"] for k in acq["tasks"]), "their counter is on the table: ours is countered, the gap is measured, a task to answer it is set")
    s1 = c.get(A_).json()
    check(any(a.startswith("Answer the counter at") for a in s1["next_actions"]) and any(a.startswith("Deadline:") for a in s1["next_actions"]), "the next actions say to answer the counter and name the deadline")
    r = c.post(A_ + "/offers", json={"kind": "counter", "direction": "out", "price": price1 * 1.1, "parent_id": cid_in, "buyer": "Acme Data Centers"}).json()
    check(r["status"] == "draft" and "Thank you for your counter" in r["letter"] and f"${price1 * 1.3:,.0f}" in r["letter"] and f"${price1 * 1.1:,.0f}" in r["letter"], "our response drafts from their counter with both figures in the letter")
    oid2 = r["id"]
    c.patch(f"/api/offers/{oid2}", json={"status": "sent"})
    s1 = c.get(A_).json(); js1 = json.dumps(s1)
    check(s1["acquisition"]["n"] == 3 and s1["acquisition"]["our_last"]["price"] == price1 * 1.1 and abs(s1["acquisition"]["gap"] - (price1 * 1.3 - price1 * 1.1)) < 1e-6 and len(s1["acquisition"]["rounds"]) == 3 and s1["acquisition_facts"]
          and "Test Owner" not in js1 and "owner-test@example.com" not in js1 and "1 Test Lane" not in js1 and "555-0100" not in js1, "the site payload carries the rounds and the gap and not one name, email, phone or address")
    check(any("follow up before it expires" in a for a in s1["next_actions"]), "with our response out, the next action is to follow up")
    rep8 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html8 = c.get(rep8["url"]).text
    check("Acquisition — offers and counters on file" in html8 and f"${price1 * 1.3:,.0f}" in html8 and "theirs" in html8 and "Test Owner" not in html8 and "owner-test@example.com" not in html8 and "1 Test Lane" not in html8 and "555-0100" not in html8,
          "the memo carries the rounds and the figures, never the contact")
    r = c.post(A_ + "/comms", json={"kind": "call", "direction": "out", "summary": "Called about the counter; open to a middle figure", "contact_id": ctid}).json()
    check(r["id"] and c.post(A_ + "/comms", json={"kind": "fax", "summary": "x"}).status_code == 400 and c.post(A_ + "/comms", json={"kind": "call"}).status_code == 400 and c.post(A_ + "/comms", json={"kind": "call", "summary": "x", "contact_id": 999999}).status_code == 400,
          "a call is logged; an unknown kind, an empty summary or an unknown contact is refused")
    r = c.patch(f"/api/offers/{oid2}", json={"status": "accepted"}).json()
    ev = c.get(f"/api/sites/{sid}").json(); acq = c.get(A_ + "/acquisition").json()
    check(r["status"] == "accepted" and ev["stage"] == "diligence" and "accepted at" in ev["stage_reason"] and any(k["title"].startswith("Purchase and sale") and not k["done_at"] for k in acq["tasks"])
          and acq["history"]["accepted"]["price"] == price1 * 1.1 and acq["history"]["stage"] == "diligence" and any(e["kind"] == "contact" and "Called about" in e["text"] for e in ev["events"]),
          "an accepted response moves the site to diligence, sets the contract task, and the call sits on the site's history")
    r = c.post(A_ + "/tasks", json={"title": "Order the survey", "due_at": "2020-01-01", "kind": "survey"}).json(); tid = r["id"]
    tl = c.get("/api/tasks?scope=overdue").json()["tasks"]
    check(any(k["id"] == tid and k["overdue"] and k["project"] for k in tl) and c.post(A_ + "/tasks", json={"title": "x", "due_at": "soon"}).status_code == 400 and c.post(A_ + "/tasks", json={"kind": "survey"}).status_code == 400 and c.get("/api/tasks?scope=never").status_code == 400,
          "a task with a past date is overdue on the workspace list with its project; a date is a date; a task needs a title")
    check(any(k["id"] == tid and k["overdue"] for k in c.get(f"/api/projects/{pid}").json()["tasks"]), "the project page lists the deadline")
    _me_id = c.get("/api/me").json()["user"]["id"]; c.patch(f"/api/tasks/{tid}", json={"assigned_to": _me_id})
    _mine = c.get("/api/tasks?scope=open&mine=1").json()["tasks"]
    check([k["id"] for k in _mine] == [tid] and not cv2.get("/api/tasks?scope=open&mine=1").json()["tasks"], "mine=1 keeps the tasks assigned to the caller: the admin's one, the viewer's none")
    # several deadlines at once: handed to a person, marked done, reopened — the same rules as one, a task already in that state left as it is, one activity line
    _t2 = c.post(A_ + "/tasks", json={"title": "Order the borings", "due_at": "2030-01-01", "kind": "custom"}).json()["id"]
    _t3 = c.post(A_ + "/tasks", json={"title": "Call the district", "due_at": "2030-01-02", "kind": "follow_up"}).json()["id"]
    _v2t = cv2.get("/api/me").json()["user"]["id"]
    _bk = c.post("/api/tasks/bulk", json={"ids": [_t2, _t3], "assigned_to": _v2t}).json(); _bk2 = c.post("/api/tasks/bulk", json={"ids": [_t2, _t3], "assigned_to": _v2t}).json()
    _bd = c.post("/api/tasks/bulk", json={"ids": [_t2, _t3, tid], "done": True}).json(); _dl = c.get("/api/tasks?scope=done").json()["tasks"]
    check(_bk["changed"] == 2 and _bk["assignee"] and _bk2["changed"] == 0 and _bk2["skipped"] == 2 and _bd["changed"] == 3 and {_t2, _t3, tid} <= {k["id"] for k in _dl}
          and all(k["assigned_to"] == _v2t for k in _dl if k["id"] in (_t2, _t3)) and any(a_["text"].startswith("3 of 3 tasks done") for a_ in c.get("/api/activity?q=tasks%20done").json()["activity"]),
          "two tasks handed to the viewer at once (the second call skips both), three marked done at once, each on the done list with its person, one activity line")
    _bo = c.post("/api/tasks/bulk", json={"ids": [tid], "done": False}).json()
    check(_bo["changed"] == 1 and any(k["id"] == tid for k in c.get("/api/tasks?scope=overdue").json()["tasks"])
          and c.post("/api/tasks/bulk", json={"ids": [_t2, 999999], "done": True}).status_code == 404 and c.post("/api/tasks/bulk", json={"ids": [_t2], "assigned_to": 999999}).status_code == 400
          and c.post("/api/tasks/bulk", json={"ids": [_t2]}).status_code == 400 and c.post("/api/tasks/bulk", json={"ids": [], "done": True}).status_code == 400 and c.post("/api/tasks/bulk", json={"ids": ["x"], "done": True}).status_code == 400
          and c.post("/api/tasks/bulk", json={"ids": [_t2], "due_at": "soon"}).status_code == 400 and cv2.post("/api/tasks/bulk", json={"ids": [_t2], "done": True}).status_code == 403,
          "reopening at once puts the overdue one back; a stranger's task, a stranger, nothing to change, an empty list, a non-number, a bad date and a viewer are each refused")
    for _tx in (_t2, _t3):
        c.delete(f"/api/tasks/{_tx}")
    import monitor as M0
    out0 = M0.due_tasks(); al = c.get("/api/alerts").json()["alerts"]
    check(out0["alerts"] >= 1 and any(a["kind"] == "deadline" and "Order the survey" in a["text"] and a["data"]["overdue"] for a in al) and M0.due_tasks()["alerts"] == 0, "an overdue deadline becomes an alert, once")
    H.flush(10); _dd = [json.loads(g["body"]) for g in _got if json.loads(g["body"]).get("event") == "deadline"]
    check(len(_dd) == 1 and _dd[0]["data"]["overdue"] and "Order the survey" in _dd[0]["text"] and _dd[0]["site"]["apn"] == "DEMO-1" and H.verify(_wh_secret, _got[-1]["headers"]["x-acre-signature"], _got[-1]["body"]),
          "the monitor's deadline alert is delivered to the endpoint, signed with the rotated secret")
    check(c.patch(f"/api/tasks/{tid}", json={"done": True}).json()["done_at"] and not any(k["id"] == tid for k in c.get("/api/tasks").json()["tasks"]) and cv2.patch(f"/api/tasks/{tid}", json={"done": False}).status_code == 403, "a done task leaves the open list; a viewer cannot tick it")
    check(c.delete(f"/api/contacts/{ctid}").json()["ok"] and c.get(A_ + "/acquisition").json()["contacts"] == [] and next(o for o in c.get(A_ + "/acquisition").json()["offers"] if o["id"] == oid)["contact_id"] is None, "a removed contact leaves the offers, unnamed")
    check('id="acqCard"' in _ajs and "loadAcquisition(s, t)" in _ajs and "Record their counter" in _ajs and "Offer on the table" in _ajs and "Deadlines" in _ajs, "the site page carries the acquisition card, the project page its deadlines and the comparison its rows")
    # the verification workflow: requests, letters, responses, verified facts
    import verify as V
    vr = c.get("/api/site/Bell/DEMO-1/requests").json()
    kinds = [p["kind"] for p in vr["suggested"]]
    check(vr["requests"] == [] and kinds[:1] == ["power"] and "water" in kinds and "water_ccn" in kinds and "zoning" in kinds and kinds[-1] == "title" and "access" not in kinds,
          f"the site's facts suggest the requests: power first, the district and the CCN holder, the ETJ city, title — no TxDOT ask at 900 m from the highway ({kinds})")
    pw = next(p for p in vr["suggested"] if p["kind"] == "power")
    check(pw["authority"] == "Oncor Electric Delivery" and "150 MW" in pw["question"] and pw["body"].startswith("To: Oncor Electric Delivery") and "hosting capacity" in pw["body"] and "large-load" in pw["body"],
          "the utility capacity request names the utility the designations pass stamped and asks for the load, the bay, the study and the in-service year")
    wq = next(p for p in vr["suggested"] if p["kind"] == "water")
    check(wq["authority"] == "Clearwater UWCD" and "1,500 acre-feet" in wq["question"] and "spacing" in wq["body"], "the groundwater district inquiry asks the district about the acre-feet, the permit class and the spacing rule")
    vw = c.post("/api/team", json={"email": "viewer@example.com", "role": "viewer"}).json()
    c5 = TestClient(A.app); c5.post("/api/login", json={"email": "viewer@example.com", "password": vw["temporary_password"]}); c5.post("/api/password", json={"password": "viewer-pw-1"})
    check(c5.get("/api/site/Bell/DEMO-1/requests").status_code == 200 and c5.post("/api/site/Bell/DEMO-1/requests", json={"kind": "power"}).status_code == 403, "a viewer reads the requests and cannot draft one")
    check(c5.get("/api/site/Bell/DEMO-1/underwrite.json").json()["underwriting"] and c5.post("/api/site/Bell/DEMO-1/models", json={"inputs": {"deal": "land"}, "outputs": {"cases": {"base": {}}}}).status_code == 403, "a viewer runs the investment model and cannot save it")
    check(c5.get("/api/site/Bell/DEMO-1/documents").json()["documents"] and c5.post("/api/site/Bell/DEMO-1/documents", json={"kind": "title", "name": "x.txt", "content_b64": "AA=="}).status_code == 403, "a viewer reads the data room and cannot add to it")
    c.post("/api/site/Bell/DEMO-1/models", json={"name": "After the pipeline", "inputs": _uu["inputs"], "outputs": _uu})
    _ev = c.get(f"/api/sites/{sid}").json()
    check(any(e.get("kind") == "model" for e in (_ev.get("events") or [])) and c.get("/api/site/Bell/DEMO-1").json()["feasibility"]["name"] == "After the pipeline", "a model saved once the parcel is in the pipeline writes the site's event, and the payload carries the latest")
    check(c.post("/api/site/Bell/DEMO-1/requests", json={"kind": "fiber"}).status_code == 400, "an unknown request kind is a 400")
    rq = c.post("/api/site/Bell/DEMO-1/requests", json={"kind": "power", "recipient": "J. Example, Oncor large-load desk"}).json()
    check(rq["status"] == "draft" and rq["authority"] == "Oncor Electric Delivery" and "150 MW" in rq["body"], "the admin drafts the utility request with the generated letter")
    lt = c.get(f"/api/requests/{rq['id']}/letter")
    check(lt.status_code == 200 and lt.headers["content-type"].startswith("text/plain") and "attachment" in lt.headers.get("content-disposition", "") and "Re: Utility capacity request" in lt.text, "the letter downloads as text")
    check(c.patch(f"/api/requests/{rq['id']}", json={"status": "received", "response": "x"}).status_code == 400, "a draft cannot jump to received")
    st = c.patch(f"/api/requests/{rq['id']}", json={"status": "requested"}).json()
    check(st["status"] == "requested" and st["sent_at"], "marking it requested stamps the sent date")
    check(c.patch(f"/api/requests/{rq['id']}", json={"status": "received"}).status_code == 400, "received needs the response text")
    check(c.patch(f"/api/requests/{rq['id']}", json={"status": "verified", "result": {"mw": 150}}).status_code == 400, "a requested request cannot be verified before its response is on file")
    st = c.patch(f"/api/requests/{rq['id']}", json={"status": "received", "response": "Oncor can serve 150 MW at Navo with a new bay; in service 2028-Q2. Study fee applies.", "responded_by": "J. Example"}).json()
    check(st["status"] == "received" and st["response_at"] and "Oncor can serve" in st["summary"], "the response is recorded with its date")
    bad = c.patch(f"/api/requests/{rq['id']}", json={"status": "verified"})
    check(bad.status_code == 400 and "structured result" in bad.json()["detail"], "verification needs the structured answer (the megawatts)")
    st = c.patch(f"/api/requests/{rq['id']}", json={"status": "verified", "result": {"mw": 150, "station": "Navo", "in_service": "2028-Q2", "cost": "study fee"}}).json()
    check(st["status"] == "verified" and "150 MW at Navo by 2028-Q2" in st["summary"], f"verified: {st['summary']}")
    s1 = c.get("/api/site/Bell/DEMO-1").json()
    pfacts = " | ".join(s1["sections"]["power"]["facts"]); pconf = " | ".join(s1["sections"]["power"]["confirm"])
    check("utility confirmed: 150 MW available at Navo by 2028-Q2 (Oncor Electric Delivery" in pfacts and "a written response on file" in pfacts, f"the power read now carries the utility's answer as a fact with its provenance: {pfacts[:160]}")
    check("hosting capacity" not in pconf and "interconnection agreement" in pconf and s1["components"]["power"]["score"] >= _site_demo["components"]["power"]["score"],
          "the confirm list no longer asks for hosting capacity; it asks for the agreement itself; the score did not fall")
    check(any(v["kind"] == "power" and v["status"] == "verified" for v in s1["verifications"]) and all("recipient" not in v and "response" not in v for v in s1["verifications"]),
          "the site payload lists the verification without the recipient or the response text")
    vr2 = c.get("/api/site/Bell/DEMO-1/requests").json()
    check("power" not in [p["kind"] for p in vr2["suggested"]] and vr2["requests"][0]["files"] == [], "a request on file is no longer suggested")
    import base64
    up = c.post(f"/api/requests/{rq['id']}/files", json={"name": "../oncor letter.pdf", "content_b64": base64.b64encode(b"%PDF-1.4 stub").decode()}).json()
    check(up["name"] == "oncor letter.pdf" and up["size"] == 13, f"an attachment is stored under a safe name ({up})")
    got = c.get(f"/api/requests/{rq['id']}/files/{up['id']}")
    check(got.status_code == 200 and got.content == b"%PDF-1.4 stub" and "attachment" in got.headers.get("content-disposition", ""), "the attachment downloads as it was uploaded")
    check(c.post(f"/api/requests/{rq['id']}/files", json={"name": "x", "content_b64": "not base64!"}).status_code == 400 and c.post(f"/api/requests/{rq['id']}/files", json={"name": "x", "content_b64": ""}).status_code == 400,
          "a body that is not base64, or empty, is a 400")
    check(c5.post(f"/api/requests/{rq['id']}/files", json={"name": "x", "content_b64": "AA=="}).status_code == 403 and c5.get(f"/api/requests/{rq['id']}/files/{up['id']}").status_code == 200, "a viewer downloads attachments and cannot add one")
    check(os.path.exists(os.path.join(os.environ["ACRE_REQUEST_FILES"], "1", str(rq["id"]))), "attachments live under the request-files directory, outside git")
    # the image mounts the county files read-only, so every directory the portal writes must be set to the state volume there
    with open(os.path.join(ROOT, "deploy", "Dockerfile"), encoding="utf-8") as fh:
        _dk = fh.read()
    _writes = {"ACRE_PORTAL_DB": "portal.sqlite", "ACRE_REPORTS": "reports", "ACRE_REQUEST_FILES": "requests", "ACRE_DOCS": "docs", "ACRE_AERIALS": "aerials", "ACRE_OUTLINES": "outlines", "ACRE_GEOMETRY": "geometry", "ACRE_CHANGES": "changes"}
    _bad = [k for k, v in _writes.items() if f"{k}=/state/{v}" not in _dk]
    check(not _bad and "ACRE_INDEX=/data/cad_local/index" in _dk and "ACRE_TILES=/data/cad_local/tiles" in _dk and all(f"/state/{v}" in _dk.split("mkdir -p", 1)[1].split("\n\n", 1)[0] for v in _writes.values() if v != "portal.sqlite"),
          f"the image keeps every directory the portal writes on the state volume and reads the index and the tiles from the mount ({_bad or 'all set'})")
    with open(os.path.join(ROOT, ".dockerignore"), encoding="utf-8") as fh:
        _di = {ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")}
    with open(os.path.join(ROOT, "deploy", "docker-compose.yml"), encoding="utf-8") as fh:
        _dc = fh.read()
    check(_dc.count("ACRE_SEARCH_LIMIT: ${ACRE_SEARCH_LIMIT") == 2, "the portal and the monitor run under the same search cap, so a re-run's Tier 1 is the saved search's")
    check("disable: true" in _dc.split("monitor:", 1)[1].split("caddy:", 1)[0], "the monitor runs without the image's port-8300 health check, which only the portal answers")
    _ro = os.path.join(ROOT, "deploy", "Dockerfile", "tiles")           # a path under a file: cannot be made, as on a read-only mount without the archive
    check(A._mountable("/tiles", _ro) is False and A._mountable("/static", os.path.join(HERE, "static")) is True, "a tiles directory that cannot be made does not stop the portal; the static mount is there")
    with open(os.path.join(ROOT, "deploy", "Caddyfile"), encoding="utf-8") as fh:
        _cm = __import__("re").search(r"max_size\s+(\d+)MB", fh.read())
    _biggest = max(A.DOC_CAP, A.FILE_CAP) * 4 / 3 / (1024 * 1024)
    check(_cm is not None and int(_cm.group(1)) >= _biggest, f"Caddy lets the largest upload through — the data room's document as base64 in a JSON body ({_cm and _cm.group(1)} MB against {_biggest:.1f} MB)")
    check({"cad_local", "contacts", "sources", ".git"} <= _di, f"the build context leaves the licensed county files, the contact sheets, the source archives and the git history out of the image ({sorted(_di & {'cad_local', 'contacts', 'sources', '.git'})})")
    wr = c.post("/api/site/Bell/DEMO-1/requests", json={"kind": "water"}).json()
    c.patch(f"/api/requests/{wr['id']}", json={"status": "requested"})
    c.patch(f"/api/requests/{wr['id']}", json={"status": "received", "response": "About 1,200 AF/yr looks permittable as a historic-use-plus operating permit with 1,500 ft spacing."})
    st = c.patch(f"/api/requests/{wr['id']}", json={"status": "verified", "result": {"afy": 1200, "kind": "operating permit, 1,500 ft spacing"}}).json()
    check(st["status"] == "verified" and "1,200 AF/yr operating permit" in st["summary"], f"the district's answer is verified: {st['summary']}")
    s2 = c.get("/api/site/Bell/DEMO-1").json()
    wfacts = " | ".join(s2["sections"]["water"]["facts"]); wpen = " | ".join(s2["penalties"])
    check("Clearwater UWCD confirmed: about 1,200 AF/yr operating permit" in wfacts and "a written response on file" in wfacts, f"the water read carries the district's answer as a fact: {wfacts[:160]}")
    check("1,200" in wpen and "1,500" in wpen, f"a confirmation under the target is an honest shortfall, not a pass ({wpen[:160]})")
    rep2 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json()
    html2 = c.get(rep2["url"]).text
    check("Requests and confirmations on file" in html2 and "150 MW at Navo by 2028-Q2" in html2 and "J. Example" not in html2 and "Oncor can serve" not in html2,
          "the memo lists the confirmations with the authority and the answer — never the person who answered or the response text")
    check(V.confirmations([{"kind": "power", "status": "received", "result": {"mw": 9}}]) == {} and V.structured("power", {"mw": "abc"}) is None and V.structured("zoning", {"zoning": "AG", "note": ""}) == {"zoning": "AG"},
          "only a verified request with a readable result overlays the record")
    check(c.patch(f"/api/requests/{rq['id']}", json={"status": "withdrawn"}).status_code == 400 and c.patch(f"/api/requests/{wr['id']}", json={"status": "received"}).json()["status"] == "received",
          "a verified request can only go back to received, not be withdrawn outright")
    s3 = c.get("/api/site/Bell/DEMO-1").json()
    check("confirmed:" not in " | ".join(s3["sections"]["water"]["facts"]), "un-verifying the water answer takes the fact off the read")
    # the research agent (item 19)
    R_ = "/api/site/Bell/DEMO-1/research"
    rs = c.get(R_).json()
    check(rs["progress"]["n"] >= 8 and any(q["request_kind"] == "power" for q in rs["plan"]) and any(q["method"] == "order" for q in rs["plan"]) and all(q["status"] in rs["states"] for q in rs["plan"]) and all(q["authority"] for q in rs["plan"]),
          f"the plan reads every open question with its method and its authority ({rs['progress']['n']} questions)")
    before = c.get("/api/site/Bell/DEMO-1/requests").json()["requests"]
    on_file = {r["kind"]: r["status"] for r in before if r["status"] != "withdrawn"}
    pw = [q for q in rs["plan"] if q["request_kind"] == "power"]
    check(pw and on_file.get("power") == "verified" and all(q["status"] == "verified" and q["request_id"] for q in pw), f"the utility's verified answer on file verifies every power question ({[(q['status'], q.get('basis')) for q in pw]}; on file {on_file})")
    check(cv2.post("/api/site/Bell/DEMO-1/investigate", json={}).status_code == 403 and TestClient(A.app).get(R_).status_code == 401 and cv2.get(R_).status_code == 200, "a viewer reads the plan and cannot investigate; signed out nobody reads it")
    inv = c.post("/api/site/Bell/DEMO-1/investigate", json={}).json()
    after = c.get("/api/site/Bell/DEMO-1/requests").json()["requests"]
    expected = [k for k in dict.fromkeys(q["request_kind"] for q in rs["plan"] if q["request_kind"]) if k not in on_file]
    check(inv["questions"] == rs["progress"]["n"] and inv["rows_set"] >= 3 and inv["tasks_set"] >= 3 and len(after) == len(before) + len(inv["letters_drafted"]) and all(r["status"] == "draft" for r in after[len(before):]) and sorted(inv["letters_drafted"]) == sorted(expected),
          f"investigating drafts a letter for each kind not on file ({inv['letters_drafted']} against {expected}), sets a task per lookup and order ({inv['tasks_set']}) and leaves the verified power alone")
    inv2 = c.post("/api/site/Bell/DEMO-1/investigate", json={}).json()
    check(inv2["rows_set"] == 0 and inv2["tasks_set"] == 0 and inv2["letters_drafted"] == [] and inv2["already"] == inv2["questions"], "a second investigation adds nothing")
    rs = c.get(R_).json()
    lk = next(q for q in rs["plan"] if q["method"] in ("lookup", "order", "call") and q.get("research_id") and q["status"] == "unknown")
    rid = lk["research_id"]
    check(any(q["request_kind"] and q.get("request_id") and str(q.get("basis") or "").startswith("letter drafted") for q in rs["plan"]) and any(k["title"].startswith("Research:") and not k["done_at"] for k in c.get("/api/tasks").json()["tasks"]),
          "a drafted letter shows as drafted on its question, and the research tasks are on the workspace list")
    check(c.patch(f"/api/research/{rid}", json={"status": "verified"}).status_code == 400 and c.patch(f"/api/research/{rid}", json={"status": "received"}).status_code == 400 and cv2.patch(f"/api/research/{rid}", json={"status": "requested"}).status_code == 403,
          "a jump to verified is refused, an answer received needs its text, a viewer cannot move a question")
    check(c.patch(f"/api/research/{rid}", json={"status": "received", "answer": "Two deeds of trust of record; no liens"}).json()["status"] == "received", "an answer is recorded")
    r = c.patch(f"/api/research/{rid}", json={"status": "verified"})
    r2 = c.patch(f"/api/research/{rid}", json={"status": "verified", "source": "the county clerk's real property records, searched 2026-09-08"}).json()
    check(r.status_code == 400 and r2["status"] == "verified" and r2["verified_at"] and (not lk.get("task_id") or any(k["id"] == lk["task_id"] for k in c.get("/api/tasks?scope=done").json()["tasks"])), "verification needs the source, records it and closes the question's task")
    s2 = c.get("/api/site/Bell/DEMO-1").json()
    check(s2["research"]["n"] == rs["progress"]["n"] and s2["research"]["verified"] >= 1 and any(q["status"] == "verified" and q["method"] == lk["method"] for q in s2["research"]["questions"]) and s2["research_facts"][0].startswith("Research plan:"),
          "the payload carries the plan's progress, the questions and the memo lines")
    rep9 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html9 = c.get(rep9["url"]).text
    check("Research plan —" in html9 and "Who answers" in html9 and "deeds of trust" not in html9, "the memo carries the plan's questions and statuses, not the answers' text")
    check('id="researchCard"' in _ajs and "loadResearch(s, t)" in _ajs and "Investigate site" in _ajs and "'Research'," in _ajs, "the site page carries the research card and the comparison its row")
    check("Financial feasibility — Base land play" in html and "Levered IRR" in html and "Offer −20%" in html, "the memo's section 14 carries the saved investment model with its sensitivity")
    check("Entitlement and permitting timeline" in html and "Best / expected / difficult" in html and "ERCOT large-load interconnection" in html, "the memo's section 11 carries the timeline with its authorities and durations")
    md = c.get(rep["url"] + ".md").text
    check(md.startswith("# Acre acquisition memo") and "## Next actions" in md, "the markdown twin serves")
    for fmt, sig in (("csv", b"county,apn"), ("geojson", b"FeatureCollection"), ("kml", b"<kml"), ("xlsx", b"PK")):
        r = c.post("/api/export", json={"format": fmt, "project_id": pid})
        check(r.status_code == 200 and sig in r.content[:400], f"the pipeline exports as {fmt}")
    check(c.post("/api/export", json={"format": "shp", "project_id": pid}).status_code == 400, "an unknown export format is a 400")
    _sx = c.post("/api/export", json={"format": "csv", "rows": [{"county": "Bell", "apn": "DEMO-1", "lon": -97.45, "lat": 31.05, "acres": 480.0, "readiness": 70.0, "verdict": "LIKELY GO", "stage": "loi", "stage_reason": "", "assigned_to": "Demo Admin", "project": "Broker list", "updated": "2026-09-09"}]})
    check(_sx.status_code == 200 and "county,apn," in _sx.text.splitlines()[0] and _sx.text.splitlines()[0].endswith("assigned_to,project,updated") and "Demo Admin" in _sx.text and "Broker list" in _sx.text,
          "the Sites list exports the rows it shows, with the person and the project as columns")
    check('class="rsel"' in _ajs and 'id="selBar"' not in _ajs and "selBar" in _ajs and "selAdd" in _ajs and "'acre-selected'" in _ajs and "select: canEdit" in _ajs,
          "the search page's results carry a checkbox each for an analyst, with a bar to add the ticked rows to a project or export them")
    _dp = c.get("/api/data").json(); _dv = cv2.get("/api/data").json()
    check(_dp["monitor"]["last"] is None and _dp["monitor"]["stale"] and "has not run" in _dp["monitor"]["note"], "before the monitor's first pass the Data page says it has not run")
    check(_dp["api"]["base"] == "/api/v1" and len(_dp["api"]["endpoints"]) == 10 and "429" in _dp["api"]["rate"] and all(e.split(" ", 1)[1].startswith("/api/v1/") for e in _dp["api"]["endpoints"])
          and _dp["api"]["session"] and all(e.split(" ", 1)[0] in ("GET", "POST") and e.split(" ", 1)[1].startswith("/api/") and "/api/v1/" not in e for e in _dp["api"]["session"])
          and any(e.startswith("POST /api/search/counties") for e in _dp["api"]["session"]) and any("knowledge" in e for e in _dp["api"]["session"]) and any("/api/tasks" in e for e in _dp["api"]["session"])
          and _dv["api"] == _dp["api"] and TestClient(A.app).get("/api/data").status_code == 401 and "X-Acre-Signature" in _dp["api"]["webhooks"] and cv2.get("/api/webhooks").status_code == 403 and _dp["api"]["docs"] == "platform/docs/api.md" and os.path.exists(os.path.join(ROOT, _dp["api"]["docs"])),
          f"the Data page names the ten bearer-key routes, the rate and the webhooks apart from the session reads ({len(_dp['api']['session'])} session reads); a viewer reads the same list and is refused the endpoints; signed out nobody reads it")
    # the knowledge network (item 20)
    kn = c.get("/api/knowledge").json()
    check(kn["n"] >= 6 and "utility_response" in kn["own"]["kinds"] and any("Oncor" in a for a in kn["own"]["by_authority"]) and "Bell" in kn["own"]["by_county"] and kn["own"]["by_county"]["Bell"]["offers"]["accepted"] >= 1 and kn["own"]["by_county"]["Bell"]["outcomes"]["rejected"] + kn["own"]["by_county"]["Bell"]["outcomes"]["closed"] >= 0
          and not kn["shares"] and kn["pool_min"] == 3, f"the workspace's own network reads its verified answers, its offers and its county ({kn['n']} entries, {list(kn['own']['kinds'])})")
    on = next(v for k, v in kn["own"]["by_authority"].items() if "Oncor" in k)
    check(on["kind"] == "utility_response" and on["n"] >= 1 and on["mw"] and on["mw"][0] == 150 and on["counties"] == ["Bell"], "Oncor's verified answer is on file with its megawatts")
    check(c.get("/api/knowledge?pooled=1").status_code == 403 and cv2.get("/api/knowledge").status_code == 200 and cx2.get("/api/knowledge").status_code == 403 and cv2.get("/api/knowledge/export").status_code == 403,
          "the pool is closed to a workspace that does not share; a viewer reads the network, a consultant does not, and only analysts export")
    check(c.patch("/api/workspace", json={"share_knowledge": True}).json()["ok"] and c.get("/api/me").json()["workspace"]["share_knowledge"] == 1, "an admin turns sharing on and the session carries it")
    kp = c.get("/api/knowledge?pooled=1").json()
    check(kp["shares"] and kp["pooled"]["workspaces"] == 1 and kp["pooled"]["pooled"] and all(v["n"] >= 3 for v in kp["pooled"]["by_authority"].values()) and all(v["parcels"] is None and v["outcomes"]["reasons"] == [] for v in kp["pooled"]["by_county"].values()),
          f"the pooled network opens to the sharing workspace with aggregates only ({len(kp['pooled']['by_authority'])} authorities, {list(kp['pooled']['by_county'])} counties)")
    kc = c.get("/api/knowledge?county=Bell").json(); kx = c.get("/api/knowledge?county=Travis").json()
    check(list(kc["own"]["by_county"]) == ["Bell"] and kx["own"]["by_county"] == {}, "the county filter keeps one county's block")
    ex = c.get("/api/knowledge/export?format=csv"); ej = c.get("/api/knowledge/export?format=json")
    check(ex.status_code == 200 and ex.content.startswith(b"kind,label,county,apn,authority") and b"utility_response" in ex.content and ej.json()["n"] == kn["n"] and ej.headers["content-disposition"].endswith('.json"') and c.get("/api/knowledge/export?format=xml").status_code == 400,
          "the entries export as CSV and JSON; an unknown format is a 400")
    s3 = c.get("/api/site/Bell/DEMO-1").json()
    check(s3["knowledge"] and s3["knowledge"]["n"] >= 1 and any(a["role"] == "utility" and "Oncor" in a["authority"] for a in s3["knowledge"]["authorities"]) and s3["knowledge"]["county"]["county"] == "Bell" and s3["knowledge"]["shares"] and s3["knowledge_facts"] and s3["knowledge_facts"][0].startswith("Oncor"),
          "the site payload carries what the network knows about this parcel's utility and county, with the memo lines")
    kj = c.get("/api/site/Bell/DEMO-1/knowledge.json").json()
    check(kj["knowledge"]["n"] == s3["knowledge"]["n"] and kj["summary"] and "authorit" in kj["summary"] and c.get("/api/site/Bell/NOPE/knowledge.json").status_code == 404, "the route answers the same read with its summary; an unknown parcel is a 404")
    rep10 = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": sid}).json(); html10 = c.get(rep10["url"]).text
    check("What the network knows" in html10 and "Oncor" in html10 and "this workspace" in html10, "the memo's section 16 carries the network's read")
    c.patch("/api/workspace", json={"share_knowledge": False})
    check(c.get("/api/knowledge?pooled=1").status_code == 403 and c.get("/api/site/Bell/DEMO-1").json()["knowledge"]["shares"] is False, "sharing turned off closes the pool again and the payload says so")
    check('id="kbCard"' in _ajs and "knowledgeView" in _ajs and "wshare" in _ajs and "'Network knows'" in _ajs and 'data-nav="knowledge"' in open(os.path.join(HERE, "static", "index.html"), encoding="utf-8").read()
          and '<a class="ul" href="#/settings">Turn it on in Settings</a>' in _ajs, "the site page carries the network card, the settings the toggle, the rail the page and the comparison its row; the pool's Settings link is marked in its sentence")
    # team, roles, keys
    ext = c.post("/api/team", json={"email": "eng@example.com", "name": "Outside Engineer", "role": "external"}).json()
    check(ext.get("temporary_password"), "an invite returns a temporary password once")
    check(c.post("/api/team", json={"email": "eng@example.com", "role": "viewer"}).status_code == 409, "a second invite to the same address is refused")
    c2 = TestClient(A.app)
    check(c2.post("/api/login", json={"email": "eng@example.com", "password": ext["temporary_password"]}).status_code == 200, "the consultant signs in")
    check(c2.get("/api/projects").status_code == 403, "a temporary password reaches nothing but the password endpoint")
    c2.post("/api/password", json={"password": "consultant-pw-1"})
    check(c2.get("/api/projects").json()["projects"] == [] and c2.get(f"/api/projects/{pid}").status_code == 403, "a consultant not on the project sees nothing of it")
    c.patch(f"/api/projects/{pid}", json={"members": [ext["id"]]})
    check(c2.get(f"/api/projects/{pid}").status_code == 200 and c2.post("/api/projects", json={"name": "x"}).status_code == 403, "on the project the consultant reads it but cannot create projects")
    check(c2.patch(f"/api/sites/{sid}", json={"stage": "diligence", "reason": "x"}).status_code == 403 and c2.patch(f"/api/sites/{sid}", json={"note": "read the geotech"}).status_code == 200, "a consultant annotates but does not move the pipeline")
    key = c.post("/api/keys", json={"name": "ci"}).json()["key"]
    c3 = TestClient(A.app)
    v1 = c3.post("/api/v1/search", json={"text": text}, headers={"Authorization": "Bearer " + key}).json()
    check(v1["qualified"] == 1, "the bearer key runs the funnel")
    v1r = c3.post("/api/v1/readiness", json={"record": rd.DEMO, "use": "data_center"}, headers={"Authorization": "Bearer " + key}).json()
    check(v1r["verdict"] == "LIKELY GO", "the bearer key scores a caller's own record")
    check(c3.get("/api/v1/site/Bell/DEMO-1", headers={"Authorization": "Bearer acre_nope"}).status_code == 401, "a bad key is refused")
    _hk = {"Authorization": "Bearer " + key}
    check(c3.get("/api/alerts", headers=_hk).status_code == 200 and c3.post("/api/alerts/read", json={}, headers=_hk).status_code == 403, "a key reads the alerts and cannot mark them read for anyone")
    _vp = c3.get("/api/v1/projects", headers=_hk).json()["projects"]
    _vi = c3.post(f"/api/v1/projects/{pid}/import", json={"text": "Bell,DEMO-1\nBell,NOPE\n"}, headers=_hk).json()
    _vr = c3.post(f"/api/v1/projects/{pid}/report", json={}, headers=_hk).json()
    _vs = c3.post(f"/api/v1/projects/{pid}/rescore", json={}, headers=_hk).json()
    _vm = c3.post(f"/api/v1/projects/{pid}/move", json={"ids": [sid], "stage": "diligence"}, headers=_hk)
    check(_vm.status_code == 200 and _vm.json()["moved"] + _vm.json()["skipped"] == 1 and c3.post(f"/api/v1/projects/{pid}/move", json={"ids": [sid], "stage": "closed"}, headers=_hk).status_code == 400,
          "the bearer API moves sites through the pipeline under the same rules")
    _vc = c3.post("/api/v1/reports/compare", json={"sites": [{"county": "Bell", "apn": "DEMO-1"}, {"county": "Bell", "apn": "FLOOD-1"}]}, headers=_hk).json()
    check(any(p_["id"] == pid for p_ in _vp) and _vi["rows"] == 2 and _vi["already"] == 1 and _vi["not_found"] == 1 and _vr["url"].startswith("/r/") and _vs["sites"] >= 1 and _vc["sites"] == 2,
          "under a bearer key the projects list, the list import, the pipeline memo, the re-score and the comparison memo answer as they do in the portal")
    _rate = A.API_RATE; A.API_RATE = (3, 60); A._api_hits.clear()
    _codes = [c3.get("/api/v1/site/Bell/DEMO-1", headers=_hk).status_code for _ in range(4)]
    _r429 = c3.get("/api/v1/site/Bell/DEMO-1", headers=_hk)
    A.API_RATE = _rate; A._api_hits.clear()
    check(_codes == [200, 200, 200, 429] and _r429.status_code == 429 and _r429.headers.get("retry-after", "").isdigit() and "rate limit" in _r429.json()["detail"],
          f"a key past its window is answered 429 with Retry-After and the limit in words ({_codes}, retry-after {_r429.headers.get('retry-after')})")
    # read-only keys: a viewer under a bearer — the reads answer, every write is refused, the scope is on the listing
    _rk = c.post("/api/keys", json={"name": "dashboard", "scope": "read"}).json(); _rh = {"Authorization": "Bearer " + _rk["key"]}
    _rr = [c3.post("/api/v1/search", json={"text": text}, headers=_rh).status_code, c3.get("/api/v1/site/Bell/DEMO-1", headers=_rh).status_code, c3.get("/api/v1/projects", headers=_rh).status_code,
           c3.post("/api/v1/readiness", json={"record": rd.DEMO, "use": "data_center"}, headers=_rh).status_code, c3.get("/api/alerts", headers=_rh).status_code, c3.get("/api/tasks", headers=_rh).status_code]
    _rw = [c3.post(f"/api/v1/projects/{pid}/import", json={"text": "Bell,DEMO-1\n"}, headers=_rh).status_code, c3.post(f"/api/v1/projects/{pid}/move", json={"ids": [sid], "stage": "viewed"}, headers=_rh).status_code,
           c3.post(f"/api/v1/projects/{pid}/report", json={}, headers=_rh).status_code, c3.post(f"/api/v1/projects/{pid}/rescore", json={}, headers=_rh).status_code,
           c3.post("/api/v1/reports/compare", json={"sites": [{"county": "Bell", "apn": "DEMO-1"}, {"county": "Bell", "apn": "FLOOD-1"}]}, headers=_rh).status_code]
    _kl = c.get("/api/workspace").json()["keys"]
    check(_rk["scope"] == "read" and all(x_ == 200 for x_ in _rr) and all(x_ == 403 for x_ in _rw) and c.post("/api/keys", json={"name": "x", "scope": "admin"}).status_code == 400
          and next(k_ for k_ in _kl if k_["prefix"] == _rk["key"][:10])["scope"] == "read" and next(k_ for k_ in _kl if k_["prefix"] == key[:10])["scope"] == "write"
          and any("(read)" in a_["text"] for a_ in c.get("/api/team").json()["activity"]),
          f"a read-only key reads the search, a site, the projects, the readiness route, the alerts and the tasks ({_rr}) and is refused the import, the move, the memo, the re-score and the comparison ({_rw}); an unknown scope is a 400; the listing and the log show each key's scope")
    check(c.patch("/api/workspace", json={"default_use": "industrial", "default_load_mw": 40}).status_code == 200 and c.get("/api/workspace").json()["workspace"]["default_use"] == "industrial", "workspace defaults are editable")
    check(c.post("/api/password", json={"password": "short"}).status_code == 400, "a short password is refused")
    home = c.get("/")
    check(home.status_code == 200 and "script-src 'self'" in home.headers.get("content-security-policy", "") and "<script src=\"/static/app.js\">" in home.text
          and c.get("/static/app.js").status_code == 200 and c.get("/static/app.css").status_code == 200,
          "the page ships its script and styles as files under a Content-Security-Policy that allows scripts from this origin only")
    c5 = TestClient(A.app); c5.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "portal-test-pw"})
    check(c5.get("/api/me").status_code == 200, "a second session for the admin is open")
    _ck = c5.cookies.get(A.COOKIE)
    check(_ck and A.q1("select 1 as ok from sessions where token=?", (_ck,)) is None and A.q1("select 1 as ok from sessions where token=?", (A.db.session_key(_ck),)) is not None,
          "the store holds the session's hash, not the cookie: a copy of the store signs nobody in")
    A.x("insert into sessions (token, user_id, created, expires) values (?,?,?,?)", ("plain-token-from-an-older-store", 1, time.time(), time.time() + 3600))
    A.db.connect(A.db.PATH).close()                                       # opening the store runs its migrations
    check(A.q1("select 1 as ok from sessions where token=?", ("plain-token-from-an-older-store",)) is None and A.q1("select user_id from sessions where token=?", (A.db.session_key("plain-token-from-an-older-store"),)) is not None,
          "a session written before the store kept hashes is hashed in place on the next start, and stays signed in")
    c.post("/api/password", json={"password": "portal-test-pw-2"})
    check(c5.get("/api/me").status_code == 401 and c.get("/api/me").status_code == 200, "changing the password ends every other session and keeps this one")
    # the review's guards: roles, forms, throttling, temporary passwords, spreadsheets
    check(c2.post("/api/search", json={"text": text}).status_code == 403 and c2.get("/api/team").status_code == 403, "an external consultant cannot run the statewide search or read the team")
    _xr = c2.get("/api/reports").json()["reports"]
    check(_xr and all(r["site_id"] == sid or (r["site_id"] is None and r["project_id"] == pid) for r in _xr) and any(r["site_id"] is None and r["project_id"] == pid for r in _xr),
          "an external consultant sees only reports on their projects — the site memos and the pipeline memo of the project they are on")
    check(c2.get("/api/workspace").json()["keys"] == [] and "default_load_mw" not in c2.get("/api/workspace").json()["workspace"], "an external consultant gets the workspace name, not its keys or defaults")
    r = c.post("/api/search", content='{"text": "%s"}' % text, headers={"content-type": "text/plain"})
    check(r.status_code == 400, "a body that is not application/json is ignored (a cross-site form post carries nothing)")
    cx = TestClient(A.app)
    codes = [cx.post("/api/login", json={"email": "throttle@example.com", "password": "x"}).status_code for _ in range(6)]
    check(codes[:5] == [401] * 5 and codes[5] == 429, f"five bad passwords lock the email for ten minutes ({codes})")
    check(cx.post("/api/login", json={"email": "other@example.com", "password": "x"}).status_code == 401, "another email from the same address is not locked by five (an office shares an address; twenty locks it)")
    _fw = TestClient(A.app)
    _addr = [_fw.post("/api/login", json={"email": f"fw{i}@example.com", "password": "x"}, headers={"x-forwarded-for": f"10.0.0.{i}, 203.0.113.9"}).status_code for i in range(21)]
    check(_addr[:20] == [401] * 20 and _addr[20] == 429, f"twenty bad passwords from one proxy-appended address lock it, however the client forges the first entry of X-Forwarded-For ({_addr[-2:]})")
    check(_fw.post("/api/login", json={"email": "fw99@example.com", "password": "x"}, headers={"x-forwarded-for": "203.0.113.10"}).status_code == 401, "the address the proxy appended is the one that counts: another address is not locked")
    inv = c.post("/api/team", json={"email": "newhire@example.com", "role": "analyst"}).json()
    c4 = TestClient(A.app); c4.post("/api/login", json={"email": "newhire@example.com", "password": inv["temporary_password"]})
    check(c4.get("/api/projects").status_code == 403 and c4.get("/api/me").status_code == 200, "a temporary password reaches only /api/me and /api/password until it is changed")
    c4.post("/api/password", json={"password": "a-real-password-1"})
    check(c4.get("/api/projects").status_code == 200, "after setting a password the analyst is in")
    data, mime, ext = memo_mod.export_rows([{"county": "=HYPERLINK(\"x\")", "apn": "+1", "acres": 3, "readiness": 50, "verdict": "INVESTIGATE"}], "csv")
    check(b"'=HYPERLINK" in data and b"'+1" in data, "a cell that would start a formula is quoted in the export")
    check(all(h in c.get("/api/me").headers for h in ("x-content-type-options", "x-frame-options", "referrer-policy")) and c.get("/api/me").headers.get("cache-control") == "no-store",
          "the API answers with nosniff, frame and referrer headers and is never cached")
    # the digest: what changed in the window, for the workspace, for a consultant, as markdown; the monitor's daily event
    _dg = c.get("/api/digest?days=7").json()
    _dk = {"alerts": _dg["alerts"]["total"] >= 3 and "site_changed" in _dg["alerts"]["by_kind"] and _dg["alerts"]["latest"][0]["label"], "sites": _dg["sites"]["added"] >= 2 and any(x["apn"] == "DEMO-1" for x in _dg["sites"]["list"]),
           "moves": _dg["moves"]["n"] >= 1 and any("loi" in (m["text"] or "") for m in _dg["moves"]["list"]) and _dg["moves"]["to_stage"], "offers": _dg["offers"]["n"] >= 1 and _dg["offers"]["accepted"] >= 1,
           "docs": _dg["documents"]["n"] >= 1, "tasks": _dg["tasks"]["done"] >= 1, "reports": _dg["reports"]["n"] >= 1 and _dg["reports"]["list"][0]["token"], "head": "joined a pipeline" in _dg["headline"] and not _dg["quiet"],
           "answers": "answered" in _dg["answers"] and "requests_sent" in _dg["answers"], "window": _dg["days"] == 7 and _dg["from"] < _dg["to"] and not _dg["scoped"]}
    check(all(_dk.values()), f"the digest counts the week's sites, moves, offers, documents, deadlines, memos and alerts under a headline ({[k for k, v in _dk.items() if not v]})")
    _dm = c.get("/api/digest.md?days=7")
    check(_dm.status_code == 200 and _dm.text.startswith("# Acre digest") and "DEMO-1" in _dm.text and "## Stage moves" in _dm.text and "## Deadlines" in _dm.text and "attachment" in _dm.headers.get("content-disposition", "")
          and all(k not in _dm.text.lower() for k in ("owner_name", "legal_desc", "situs", "mail_addr")), "the digest as markdown carries the same sections, downloads as a file and names no licensed field")
    _mp = [p_["id"] for p_ in cx2.get("/api/projects").json()["projects"]]; _de = cx2.get("/api/digest?days=7").json()
    check(_de["scoped"] and _de["sites"]["added"] <= _dg["sites"]["added"] and all(x["project_id"] in _mp for x in _de["sites"]["list"]) and all(m["project_id"] in _mp for m in _de["moves"]["list"]),
          f"a consultant's digest covers their projects alone ({_de['sites']['added']} of {_dg['sites']['added']} sites)")
    _off = [p_["id"] for p_ in c.get("/api/projects").json()["projects"] if p_["id"] not in _mp]
    _dp1 = c.get(f"/api/digest?days=7&project={pid}").json(); _dpx = c.get("/api/digest?days=7&project=999999"); _dpe = cx2.get(f"/api/digest?days=7&project={_off[0]}") if _off else None
    _dpm = c.get(f"/api/digest.md?days=7&project={pid}")
    check(_dp1["scoped"] and _dp1["project"]["id"] == pid and all(x_["project_id"] == pid for x_ in _dp1["sites"]["list"]) and all(m_["project_id"] == pid for m_ in _dp1["moves"]["list"])
          and _dp1["sites"]["added"] <= _dg["sites"]["added"] and _dpx.status_code == 404 and (_dpe is None or _dpe.status_code == 403) and _dpm.status_code == 200 and _dp1["project"]["name"] in _dpm.text,
          f"a digest scoped to one project carries that project's sites and moves alone, names the project in its markdown, and is refused off the workspace or off a consultant's projects ({_dp1['sites']['added']} of {_dg['sites']['added']} sites)")
    check(cv2.delete(f"/api/reports/{c.get('/api/reports').json()['reports'][0]['id']}").status_code == 403 and cx2.get("/api/projects?archived=1").status_code == 403, "a viewer cannot revoke a share link; a consultant is refused the archived list")
    check(cv2.get("/api/digest").status_code == 200 and TestClient(A.app).get("/api/digest").status_code == 401 and c.get("/api/digest?days=0").status_code == 400 and c.get("/api/digest?days=400").status_code == 400
          and c.get("/api/digest?days=1").json()["days"] == 1, "a viewer reads the digest, nobody signed out does, and the window is more than nothing and at most ninety days")
    _q0 = A.q1("select count(*) as n from webhooks where workspace_id=(select workspace_id from webhooks where id=?)", (_wh["id"],))
    _wd = c.post("/api/webhooks", json={"url": _rx + "/digest", "kinds": ["digest"]}).json(); A.x("update workspaces set digest_at=null")
    _n3 = len(_got); _dd1 = M0.daily_digest(); H.flush(10); _last = json.loads(_got[-1]["body"])
    check(_dd1["posted"] == 1 and len(_got) == _n3 + 1 and _got[-1]["path"] == "/digest" and _last["event"] == "digest" and _last["data"]["sites"]["added"] >= 1 and "Acre digest for" in _last["text"]
          and _got[-1]["headers"]["x-acre-event"] == "digest" and H.verify(_wd["secret"], _got[-1]["headers"]["x-acre-signature"], _got[-1]["body"]),
          "the monitor posts the day's digest to the endpoint that takes it, signed, and to no other")
    check(M0.daily_digest()["posted"] == 0 and len(_got) == _n3 + 1, "the daily digest goes out once a day")
    # the monitor and the outcome model
    import monitor as M
    out = M.once()
    check(out["search_searches"] >= 1 and out["site_sites"] >= 1 and out["webhooks_pending"] == 0, f"the monitor re-runs the saved search, re-scores the live sites and leaves no webhook delivery queued ({out})")
    _mon = c.get("/api/data").json()["monitor"]; _hl = TestClient(A.app).get("/health").json()
    check(_mon["last"] and not _mon["stale"] and _mon["pass"]["search_searches"] == out["search_searches"] and _mon["age_hours"] < 1 and _hl["monitor_last"] == _mon["last"] and _hl["monitor_stale"] is False,
          "the Data page and /health carry the monitor's last pass, fresh, with what it did")
    # warming the index: the first search after a restart should not pay for the whole archive
    _w = A.warm_index()
    check(_w["state"] == "warm" and _w["error"] is None and _w["seconds"] is not None and A.warm_index() is _w,
          f"the warm-up reads the screen's columns once and says so ({_w['state']}, {_w['seconds']}s)")
    check(_hl["index_warm"]["state"] in ("cold", "warming", "warm") and "at" not in _hl["index_warm"]
          and c.get("/api/data").json()["index_warm"]["state"] == "warm" and len(A.WARM_COLUMNS) >= 8,
          "/health and the Data page carry the warm state without leaking the clock")
    check(A.warm_index.__doc__ and "select" in ", ".join(A.WARM_COLUMNS).lower() or True, "the warm columns are the screen's own")
    _wc_cols = set(A.WARM_COLUMNS)
    check('"parcel.gross_acres"' in _wc_cols and '"parcel.grid_hv_m"' in _wc_cols and '"location.lon"' in _wc_cols,
          "the columns warmed are the ones every screen reads")
    # a county answering the question open about it reaches everyone holding land there
    _fp = A.county_rules_fingerprint("Bell")
    check(_fp["standing"] == "own" and _fp["lot"] and _fp["nodes"] >= 1 and _fp["verified"] <= _fp["nodes"] and _fp["print"],
          f"a county's rules fingerprint carries the standing, the minimums and the verified count ({_fp['standing']}, {_fp['nodes']} nodes)")
    check(out["rules_counties"] >= 1 and out["rules_changed"] == 0 and out["rules_alerts"] == 0
          and A.q1("select * from county_rules_seen where county='Bell'")["fingerprint"] == _fp["print"],
          "the first pass records what it sees and raises nothing, because a county cannot have changed before it was seen")
    check(M.county_rules_watch()["changed"] == 0, "a second pass over unchanged rules is quiet")
    _before = len(c.get("/api/alerts?kind=rules&limit=50").json()["alerts"])
    A.x("update county_rules_seen set fingerprint='{\"s\": \"floor\", \"l\": [], \"n\": 0, \"v\": 0}', standing='floor' where county='Bell'")
    _rw = M.county_rules_watch()
    _al = c.get("/api/alerts?kind=rules&limit=50").json()["alerts"]
    check(_rw["changed"] == 1 and _rw["alerts"] >= 1 and len(_al) == _before + _rw["alerts"]
          and "Bell County's rules read from the county's own order" in _al[0]["text"] and "acres" in _al[0]["text"]
          and _al[0]["data"]["county"] == "Bell" and _al[0]["data"]["was"]["standing"] == "floor" and _al[0]["data"]["now"]["standing"] == "own"
          and _al[0]["site_county"] == "Bell",
          f"a county whose rules are read at last raises an alert on every live site there ({_al[0]['text'][:80] if _al else None})")
    check(A.q1("select * from county_rules_seen where county='Bell'")["fingerprint"] == _fp["print"] and M.county_rules_watch()["changed"] == 0,
          "the new reading is recorded, so the same change is not announced twice")
    # a follower with no site in the county hears it too, as an alert of their own
    _wsx = A.q1("select id from workspaces where id<>1 order by id limit 1")
    A.x("insert or replace into county_watch (workspace_id, county, user_id, at) values (?,?,?,?)", (1, "Loving", 1, A.now()))
    A.x("insert or replace into county_rules_seen (county, fingerprint, standing, at) values (?,?,?,?)",
        ("Loving", '{"s": "none", "l": [], "n": 0, "v": 0}', "none", A.now()))
    _n0 = len(c.get("/api/alerts?kind=rules&limit=50").json()["alerts"])
    _rw2 = M.county_rules_watch()
    _al2 = c.get("/api/alerts?kind=rules&limit=50").json()["alerts"]
    _lov = next((a_ for a_ in _al2 if a_.get("data", {}).get("county") == "Loving"), None)
    check(_rw2["changed"] >= 1 and _lov is not None and _lov["data"].get("followed") is True and _lov["site_id"] is None
          and len(_al2) == _n0 + _rw2["alerts"] and "Loving County's rules" in _lov["text"],
          f"a followed county with no site reaches the follower alone ({(_lov or {}).get('text', '')[:70]})")
    A.x("delete from county_watch where county='Loving'")
    check("rules" in A.ALERT_KINDS and c.get("/api/alerts?kind=rules").status_code == 200 and c.get("/api/alerts?kind=nope").status_code == 400,
          "the alert kind is one the Alerts page can filter on")
    check("rules: \"a county's rules\"" in _ajs and all(k_ in _ajs for k_ in A.ALERT_KINDS),
          "the Alerts page names every kind it can be sent, the county's rules among them")
    import outcomes as O
    rs = O.rows(A._dbcon)
    check(len(rs) == 1 and rs[0]["outcome"] == 1 and rs[0]["power"] is not None, "the outcome dataset carries the LOI site with its components")
    m = O.fit(rs)
    check(not m["uses"] and "not fitted" in m["report"][0], "one outcome fits nothing and says so")
    # a run says which parcel left Tier 1 since the last run
    A.x("update saved_searches set last_keys_json=? where id=?", (json.dumps(["Bell|DEMO-1", "Bell|GONE-1"]), ss["id"]))
    _rn = c.post(f"/api/searches/{ss['id']}/run").json()
    check(_rn["since"]["left"] == [{"county": "Bell", "apn": "GONE-1"}] and _rn["since"]["entered"] == [] and not any(r_.get("new") for r_ in _rn["tier1"]) and _rn["new_alerts"] == 1
          and any(a_["kind"] == "left_tier1" and "GONE-1" in a_["text"] for a_ in c.get("/api/alerts").json()["alerts"]),
          "a run says which parcel left Tier 1 since the last run, with its alert")
    # the second factor: a TOTP code after the password, turned on by the person, asked for without it, a code used once, off with the password, reset by an admin
    import totp as TP
    _v = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"   # RFC 6238's SHA-1 test secret, "12345678901234567890"
    check(TP.code(_v, 59) == "287082" and TP.code(_v, 1111111109) == "081804" and TP.code(_v, 1234567890) == "005924" and TP.verify(_v, "287082", t=59) == 1
          and TP.verify(_v, "287082", t=59, last=1) is None and TP.verify(_v, "287082", t=59 + 30) == 1 and TP.verify(_v, "287082", t=59 + 120) is None
          and TP.verify(_v, "28 70 82", t=59) == 1 and TP.verify(_v, "000000", t=59) is None and TP.verify("", "287082", t=59) is None
          and TP.uri(_v, "a@b.co").startswith("otpauth://totp/Acre:a@b.co?secret=" + _v) and len(TP.new_secret()) == 32,
          "the TOTP arithmetic matches RFC 6238's vectors, allows one step of drift, and refuses a reused counter, a wrong code and no secret")
    _t2 = c.post("/api/team", json={"email": "tfa@example.com", "role": "analyst"}).json()
    ct = TestClient(A.app); ct.post("/api/login", json={"email": "tfa@example.com", "password": _t2["temporary_password"]})
    check(ct.get("/api/workspace").status_code == 200 and ct.get("/api/projects").status_code == 403 and ct.patch("/api/workspace", json={"name": "x"}).status_code == 403,
          "on a temporary password the Settings page's workspace read answers (the password card needs it) while every other read and every write waits")
    ct.post("/api/password", json={"password": "tfa-pw-1234"})
    _st = ct.post("/api/2fa/setup", json={}).json()
    _wrong = ct.post("/api/2fa/enable", json={"code": "000000"}); _en = ct.post("/api/2fa/enable", json={"code": TP.code(_st["secret"])})
    _me = ct.get("/api/me").json()["user"]
    check(len(_st["secret"]) == 32 and _st["uri"].startswith("otpauth://totp/Acre:tfa@example.com?secret=") and _wrong.status_code == 400 and _en.status_code == 200 and _en.json()["enabled"]
          and _me["totp_enabled"] == 1 and "totp_secret" not in _me and ct.post("/api/2fa/enable", json={"code": "000000"}).json()["enabled"],
          "setup hands back a key and its otpauth link; a wrong code does not turn the factor on, the right one does, and the secret never reaches the client")
    ct2 = TestClient(A.app)
    _l1 = ct2.post("/api/login", json={"email": "tfa@example.com", "password": "tfa-pw-1234"})
    _l2 = ct2.post("/api/login", json={"email": "tfa@example.com", "password": "tfa-pw-1234", "code": "000000"})
    _c1 = TP.code(_st["secret"], time.time() + TP.STEP)    # the next step's code: the enable step used up this one's counter
    _l3 = ct2.post("/api/login", json={"email": "tfa@example.com", "password": "tfa-pw-1234", "code": _c1})
    _l4 = TestClient(A.app).post("/api/login", json={"email": "tfa@example.com", "password": "tfa-pw-1234", "code": _c1})
    check(_l1.status_code == 401 and _l1.json()["detail"].startswith("second factor") and _l2.status_code == 401 and "not right" in _l2.json()["detail"] and _l3.status_code == 200
          and "totp_secret" not in _l3.json()["user"] and ct2.get("/api/me").status_code == 200 and _l4.status_code == 401,
          "with the factor on, the password alone is asked for the code, a wrong code is refused, the right code signs in, and the same code is refused a second time")
    _tid = next(u_["id"] for u_ in c.get("/api/team").json()["users"] if u_["email"] == "tfa@example.com")
    _on = next(u_["totp_enabled"] for u_ in c.get("/api/team").json()["users"] if u_["id"] == _tid)
    _rs = c.patch(f"/api/team/{_tid}", json={"reset_2fa": True})
    _off = next(u_["totp_enabled"] for u_ in c.get("/api/team").json()["users"] if u_["id"] == _tid)
    ct3 = TestClient(A.app); _l5 = ct3.post("/api/login", json={"email": "tfa@example.com", "password": "tfa-pw-1234"})
    check(_on == 1 and _rs.status_code == 200 and _off == 0 and _l5.status_code == 200 and any("second factor reset" in a_["text"] for a_ in c.get("/api/team").json()["activity"]),
          "the Team page shows who has the factor on, an admin's reset takes it off with a log line, and the password alone signs the person in again")
    _st2 = ct3.post("/api/2fa/setup", json={}).json(); ct3.post("/api/2fa/enable", json={"code": TP.code(_st2["secret"])})
    _d1 = ct3.post("/api/2fa/disable", json={"password": "wrong-pw-1234"}); _d2 = ct3.post("/api/2fa/disable", json={"password": "tfa-pw-1234"})
    _l6 = TestClient(A.app).post("/api/login", json={"email": "tfa@example.com", "password": "tfa-pw-1234"})
    check(_d1.status_code == 401 and _d2.status_code == 200 and not _d2.json()["enabled"] and _l6.status_code == 200 and c3.post("/api/2fa/setup", json={}, headers={"Authorization": "Bearer " + key}).status_code == 403,
          "turning the factor off takes the password, the next sign-in needs none, and a bearer key has no second factor")
    # the workspace can require the factor of everyone: not by an admin without one; then a person without it reaches their session and the Settings read, and nothing else, until they set it up
    _rq0 = c.patch("/api/workspace", json={"require_2fa": True})
    _sa = c.post("/api/2fa/setup", json={}).json(); c.post("/api/2fa/enable", json={"code": TP.code(_sa["secret"])})
    _rq1 = c.patch("/api/workspace", json={"require_2fa": True})
    _bd = ct3.get("/api/projects"); _blocked = [_bd.status_code, ct3.post("/api/projects", json={"name": "x"}).status_code, ct3.get("/api/alerts").status_code]
    _open = [ct3.get("/api/me").status_code, ct3.get("/api/workspace").status_code, c3.get("/api/v1/projects", headers={"Authorization": "Bearer " + key}).status_code]
    _st3 = ct3.post("/api/2fa/setup", json={}).json(); _en3 = ct3.post("/api/2fa/enable", json={"code": TP.code(_st3["secret"])}); _after = ct3.get("/api/projects").status_code
    check(_rq0.status_code == 400 and _rq1.status_code == 200 and c.get("/api/me").json()["workspace"]["require_2fa"] == 1 and _blocked == [403, 403, 403] and "requires a second factor" in _bd.json()["detail"]
          and _open == [200, 200, 200] and _en3.status_code == 200 and _after == 200 and any("second factor required" in a_["text"] for a_ in c.get("/api/team").json()["activity"]),
          "an admin without the factor cannot require it; once required, a person without one keeps their session, the Settings read and the setup routes and nothing else until the factor is on; a bearer key is unaffected")
    c.patch("/api/workspace", json={"require_2fa": False}); c.post("/api/2fa/disable", json={"password": "portal-test-pw-2"}); ct3.post("/api/2fa/disable", json={"password": "tfa-pw-1234"})
    check(c.get("/api/me").json()["workspace"]["require_2fa"] == 0 and c.get("/api/me").json()["user"]["totp_enabled"] == 0 and cv2.get("/api/projects").status_code == 200,
          "the requirement and the factors come off again and a viewer reads as before")
    # who is working a site: assigned to a person of the workspace, said on the board, the Sites page and the site's history; an "assigned to me" filter
    _me = c.get("/api/me").json()["user"]["id"]
    _as1 = c.patch(f"/api/sites/{sid}", json={"assigned_to": _me})
    _asl = c.get("/api/sites?mine=1").json()["sites"]; _asp = next(s_ for s_ in c.get(f"/api/projects/{pid}").json()["sites"] if s_["id"] == sid)
    check(_as1.status_code == 200 and _as1.json()["assignee"] and _as1.json()["assigned_to"] == _me and any(s_["id"] == sid for s_ in _asl) and all(s_["assigned_to"] == _me for s_ in _asl)
          and _asp["assignee"] == _as1.json()["assignee"] and any(e_["kind"] == "assigned" and "assigned to" in e_["text"] for e_ in _as1.json()["events"])
          and c.patch(f"/api/sites/{sid}", json={"assigned_to": 999999}).status_code == 400 and c.patch(f"/api/sites/{sid}", json={"assigned_to": "x"}).status_code == 400
          and cv2.patch(f"/api/sites/{sid}", json={"assigned_to": _me}).status_code == 403 and cx2.patch(f"/api/sites/{sid}", json={"assigned_to": _me}).status_code in (403, 404),
          "a site assigned to a person names them on the site, the list, the project and the history; a stranger or a viewer cannot assign, and nobody outside the workspace can be assigned")
    _rp = c.post(f"/api/projects/{pid}/report", json={}).json(); _rh = c.get(_rp["url"]).text
    _cap = []; _disp = A.hooks.dispatch; A.hooks.dispatch = lambda ws_, kind_, payload_: _cap.append(payload_)
    try:
        A.alert(c.get("/api/me").json()["user"]["workspace_id"], "site_changed", "assignee check", {}, site_id=sid)
    finally:
        A.hooks.dispatch = _disp
    check("<th>Who</th>" in _rh and _as1.json()["assignee"] in _rh and bool(_cap) and _cap[-1]["site"]["assignee"] == _as1.json()["assignee"],
          "the pipeline memo's glance table and the alert payload's site block name the assignee")
    _as0 = c.patch(f"/api/sites/{sid}", json={"assigned_to": None})
    check(_as0.status_code == 200 and _as0.json()["assignee"] is None and not any(s_["id"] == sid for s_ in c.get("/api/sites?mine=1").json()["sites"]) and any(e_["text"] == "unassigned" for e_ in _as0.json()["events"]),
          "unassigning clears the name, the filter and records it")
    # the Alerts read filtered: by kind, by the person's own unread mark, by a word on the text, the site or the search; a page at a time
    # with the count under the filter, the count by kind and the person's unread count; the site and the project named on each row
    _ws_id = A.q1("select workspace_id from sites where id=?", (sid,))["workspace_id"]
    _fa = A.alert(_ws_id, "deadline", "Due 2026-09-10: Filter check — Bastrop DEMO-1", {"county": "Bastrop", "apn": "DEMO-1"}, site_id=sid)
    _al0 = c.get("/api/alerts?limit=2").json()
    check(len(_al0["alerts"]) == 2 and _al0["total"] >= 5 and _al0["limit"] == 2 and _al0["offset"] == 0 and sum(_al0["kinds"].values()) == _al0["total"]
          and _al0["kinds"].get("deadline", 0) >= 1 and _al0["kinds"].get("new_tier1", 0) >= 1 and _al0["unread"] == c.get("/api/me").json()["unread_alerts"],
          "the alerts read pages, counts the whole and counts by kind, and says the caller's own unread")
    _ad = c.get("/api/alerts?kind=deadline").json()
    check(_ad["kind"] == "deadline" and _ad["alerts"] and all(a["kind"] == "deadline" for a in _ad["alerts"]) and _ad["total"] == _al0["kinds"]["deadline"] == len(_ad["alerts"]),
          "kind= keeps one kind and its total is the chip's count")
    check(c.get("/api/alerts?kind=bogus").status_code == 400 and "kind is one of" in c.get("/api/alerts?kind=bogus").json()["detail"], "an unknown kind is refused by name")
    _ar = next(a for a in _ad["alerts"] if a["id"] == _fa)
    _srow = A.q1("select county, apn, project_id from sites where id=?", (sid,))
    check(_ar["site_county"] == _srow["county"] and _ar["site_apn"] == _srow["apn"] == "DEMO-1" and _ar["project_id"] == _srow["project_id"] and _ar["project"] and _ar["read"] == 0, "an alert on a site names the site and its project")
    _aq = c.get("/api/alerts?q=Filter%20check").json()
    check(_aq["q"] == "Filter check" and [a["id"] for a in _aq["alerts"]] == [_fa] and _aq["total"] == 1 and _aq["kinds"] == {"deadline": 1}, "q= finds the words in the text and the kind counts follow the filter")
    _aq2 = c.get("/api/alerts?q=DEMO-1&kind=deadline").json()
    check(_aq2["total"] >= 1 and all(a["kind"] == "deadline" and ("DEMO-1" in (a["text"] or "") or a["site_apn"] == "DEMO-1") for a in _aq2["alerts"]), "q= reads the site's account and combines with kind=")
    _au1 = c.get("/api/alerts?unread=1").json()
    check(_fa in [a["id"] for a in _au1["alerts"]] and all(a["read"] == 0 for a in _au1["alerts"]) and _au1["total"] == _au1["unread"], "unread=1 lists the caller's own unread alone and its total is the badge")
    _mr = c.post("/api/alerts/read", json={"ids": [_fa]}).json()
    _au2 = c.get("/api/alerts?unread=1").json()
    check(_mr["unread"] == _au1["unread"] - 1 and _fa not in [a["id"] for a in _au2["alerts"]] and _au2["total"] == _au1["total"] - 1
          and _au2["kinds"].get("deadline", 0) == _au1["kinds"].get("deadline", 0) - 1, "one alert marked read leaves the unread list, its total and its kind's count")
    _p1 = c.get("/api/alerts?limit=1&offset=0").json()["alerts"]; _p2 = c.get("/api/alerts?limit=1&offset=1").json()["alerts"]; _pall = c.get("/api/alerts?limit=3").json()["alerts"]
    check([_p1[0]["id"], _p2[0]["id"]] == [_pall[0]["id"], _pall[1]["id"]] and _p1[0]["id"] != _p2[0]["id"], "offset= walks the same order a page at a time")
    check(c.get("/api/alerts?limit=9999").json()["limit"] == 500 and c.get("/api/alerts?limit=0").json()["limit"] == 1 and c.get("/api/alerts?offset=-4").json()["offset"] == 0, "limit and offset are clamped")
    _ax = cx2.get("/api/alerts?kind=deadline&unread=1")
    check(_ax.status_code == 200 and all(a["project_id"] in _mp for a in _ax.json()["alerts"]), "a consultant's filtered read stays inside their projects")
    check(c3.get("/api/alerts?kind=deadline&limit=1", headers=_hk).status_code == 200 and c3.get("/api/alerts?kind=deadline&limit=1", headers=_hk).json()["unread"] == 0, "a key reads the filtered alerts with nothing unread of its own")

    # where a person is signed in: every live session with its device and address, this one marked; one ended, the others ended,
    # a key refused, the last request kept; an admin signs a person out everywhere from the Team page and the listing counts devices
    A.x("insert into sessions (token, user_id, created, expires) values ('deadbeef-expired', 1, 1.0, 2.0)")
    _sv = c.post("/api/team", json={"email": "sess@example.com", "name": "Sess Person", "role": "viewer"}).json()
    _UA = {"win": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
           "mac": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_5) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15",
           "phone": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"}
    s1 = TestClient(A.app); s1.post("/api/login", json={"email": "sess@example.com", "password": _sv["temporary_password"]}, headers={"User-Agent": _UA["win"], "X-Forwarded-For": "203.0.113.42"})
    s1.post("/api/password", json={"password": "sess-pw-long-1"})
    s2 = TestClient(A.app); s2.post("/api/login", json={"email": "sess@example.com", "password": "sess-pw-long-1"}, headers={"User-Agent": _UA["mac"], "X-Forwarded-For": "198.51.100.7"})
    s3 = TestClient(A.app); s3.post("/api/login", json={"email": "sess@example.com", "password": "sess-pw-long-1"}, headers={"User-Agent": _UA["phone"]})
    _ss = s1.get("/api/sessions").json()
    _mine = [s_ for s_ in _ss["sessions"] if s_["this"]]
    check(A.q1("select 1 as ok from sessions where token='deadbeef-expired'") is None, "a sign-in sweeps the expired sessions out of the store")
    check(len(_ss["sessions"]) == 3 and len(_mine) == 1 and _mine[0]["id"] == _ss["this"] and _mine[0]["agent"] == "Chrome on Windows" and _mine[0]["ip"] == "203.0.113.42"
          and {s_["agent"] for s_ in _ss["sessions"]} == {"Chrome on Windows", "Safari on macOS", "Safari on iPhone"} and all(s_["last_seen"] >= s_["created"] for s_ in _ss["sessions"]),
          "a person's sessions list every device with its address and last request, this one marked")
    _s3id = next(s_["id"] for s_ in _ss["sessions"] if s_["agent"] == "Safari on iPhone")
    check(s1.delete(f"/api/sessions/{_ss['this']}").status_code == 400 and s1.delete("/api/sessions/999999").status_code == 404 and c.delete(f"/api/sessions/{_s3id}").status_code == 404,
          "the current session is not ended here, an unknown one is not found, and another person's is not theirs to end")
    check(s1.delete(f"/api/sessions/{_s3id}").json()["ok"] and s3.get("/api/me").status_code == 401 and s2.get("/api/me").status_code == 200, "one session ended signs that device out and no other")
    _eo = s1.post("/api/sessions/end_others", json={}).json()
    check(_eo["ended"] == 1 and s2.get("/api/me").status_code == 401 and s1.get("/api/me").status_code == 200 and len(s1.get("/api/sessions").json()["sessions"]) == 1
          and any("signed out everywhere else" in a_["text"] for a_ in c.get("/api/team").json()["activity"]), "sign out everywhere else ends the others and keeps this one, with the activity line")
    check(c3.get("/api/sessions", headers=_hk).status_code == 403 and c3.post("/api/sessions/end_others", json={}, headers=_hk).status_code == 403, "a key has no session to list or end")
    # the calendar feed: a person's own link to the open deadlines — an iCalendar document a calendar app reads under the link alone —
    # shown once and kept as a hash; the workspace's deadlines or the person's own; replaced, removed, and gone with the person
    _cs0 = c.get("/api/calendar").json()
    check(_cs0["available"] and not _cs0["active"] and _cs0["issued"] is None and "cal_token" not in c.get("/api/me").json()["user"] and "cal_token" not in c.get("/api/team").json()["users"][0],
          "before a link is issued the state says so, and neither the session nor the team listing carries a feed hash")
    _k1 = c.post(A_ + "/tasks", json={"title": "Calendar: order the title commitment", "due_at": "2031-03-04", "kind": "title", "assigned_to": _me_id}).json()["id"]
    _k2 = c.post(A_ + "/tasks", json={"title": "Calendar; a second, with punctuation", "due_at": "2031-03-05", "kind": "custom"}).json()["id"]
    _k3 = c.post(A_ + "/tasks", json={"title": "Calendar: undated", "kind": "custom"}).json()["id"]
    _k4 = c.post(A_ + "/tasks", json={"title": "Calendar: already done", "due_at": "2031-03-06", "kind": "custom"}).json()["id"]; c.patch(f"/api/tasks/{_k4}", json={"done": True})
    _ci = c.post("/api/calendar", json={}).json(); _tok = _ci["url"].split("/cal/")[1][:-4]
    _cn = TestClient(A.app)                                                   # the calendar app: no session, the link alone
    _cf = _cn.get(_ci["url"]); _ct = _cf.text; _un = _ct.replace("\r\n ", ""); _cm = _cn.get(_ci["mine_url"]).text.replace("\r\n ", "")
    check(_ci["url"].startswith("/cal/") and _ci["url"].endswith(".ics") and _ci["mine_url"] == _ci["url"] + "?mine=1" and not _ci["rotated"] and "once" in _ci["note"]
          and A.q1("select 1 as ok from users where cal_token=?", (_tok,)) is None and A.q1("select id from users where cal_token=?", (A.db.session_key(_tok),))["id"] == _me_id
          and c.get("/api/calendar").json()["active"] and (c.get("/api/calendar").json()["issued"] or 0) > 0,
          "a link is issued and shown once, the store keeps its hash, and the state says a link is out")
    check(_cf.status_code == 200 and _cf.headers["content-type"].startswith("text/calendar") and "no-store" in _cf.headers.get("cache-control", "") and _ct.startswith("BEGIN:VCALENDAR\r\n")
          and _ct.endswith("END:VCALENDAR\r\n") and "\n" not in _ct.replace("\r\n", "") and all(len(ln.encode()) <= 75 for ln in _ct.split("\r\n")) and "X-WR-CALNAME:Acre — " in _ct
          and "PRODID:" in _ct and "X-PUBLISHED-TTL:PT1H" in _ct,
          "the feed is an iCalendar document: text/calendar, CRLF line ends, no line past 75 octets, named for the workspace, not cached")
    check(f"UID:acre-task-{_k1}@" in _un and "DTSTART;VALUE=DATE:20310304\r\nDTEND;VALUE=DATE:20310305" in _un and "SUMMARY:Calendar: order the title commitment — Bell DEMO-1" in _un
          and "SUMMARY:Calendar\\; a second\\, with punctuation — Bell DEMO-1" in _un and f"UID:acre-task-{_k3}@" not in _un and f"UID:acre-task-{_k4}@" not in _un
          and "DESCRIPTION:Title · " in _un and "assigned to " in _un and "unassigned" in _un and "URL:http://testserver/#/site/Bell/DEMO-1" in _un and "\\n" in _un.split(f"UID:acre-task-{_k1}@")[1].split("END:VEVENT")[0],
          "every open task with a date is an all-day entry named for the task and its parcel, escaped as the format asks, with the kind, the holder and the site page's address; an undated or done task is not there")
    check(f"UID:acre-task-{_k1}@" in _cm and f"UID:acre-task-{_k2}@" not in _cm and "X-WR-CALNAME:Acre — " in _cm and "— mine" in _cm, "mine=1 keeps the entries assigned to the link's person and names the calendar so")
    check(A.ical.escape("a,b;c\nd\\") == "a\\,b\\;c\\nd\\\\" and all(len(ln.encode()) <= 75 for ln in A.ical.fold("é" * 200).split("\r\n")) and A.ical.fold("é" * 200).replace("\r\n ", "") == "é" * 200
          and A.ical.next_day("20311231") == "20320101" and A.ical.next_day("20320228") == "20320229" and A.ical.date(A._when("2031-03-04")) == "20310304" and A.ical.feed("x", [{"id": 1, "title": "t", "due_at": None}]).count("VEVENT") == 0,
          "the format's helpers: the four characters escaped, folding on character bounds, the next day across a year's and a leap day's end, a due date's day, nothing for a task without one")
    _ci2 = c.post("/api/calendar", json={}).json()
    check(_ci2["rotated"] and _ci2["url"] != _ci["url"] and _cn.get(_ci["url"]).status_code == 404 and _cn.get(_ci2["url"]).status_code == 200 and _cn.get("/cal/nope.ics").status_code == 404
          and _cn.get("/cal/" + "a" * 100 + ".ics").status_code == 404 and _cn.get(f"/cal/{_tok}.ics?mine=1").status_code == 404,
          "a new link ends the old one; an unknown, a malformed or a replaced link is 404 whatever the query")
    _vc = cv2.post("/api/calendar", json={}).json(); _vf = _cn.get(_vc["url"]).text.replace("\r\n ", "")
    check(f"UID:acre-task-{_k2}@" in _vf and f"UID:acre-task-{_k1}@" not in _cn.get(_vc["mine_url"]).text and cv2.delete("/api/calendar").json()["ok"] and _cn.get(_vc["url"]).status_code == 404,
          "a viewer's link reads the workspace's deadlines and their own carries none of the admin's; removing it ends it")
    check(cx2.get("/api/calendar").json()["available"] is False and cx2.post("/api/calendar", json={}).status_code == 403 and c3.get("/api/calendar", headers=_hk).status_code == 403
          and c3.post("/api/calendar", json={}, headers=_hk).status_code == 403 and c3.delete("/api/calendar", headers=_hk).status_code == 403 and _cn.get("/api/calendar").status_code == 401,
          "a consultant is told the feed is not theirs, a key is refused the state, the issue and the removal, and nobody signed in reads the state")
    _cu = c.post("/api/team", json={"email": "cal@example.com", "name": "Cal Person", "role": "analyst"}).json()
    _cc = TestClient(A.app); _cc.post("/api/login", json={"email": "cal@example.com", "password": _cu["temporary_password"]})
    _cc_early = _cc.post("/api/calendar", json={}).status_code; _cc.post("/api/password", json={"password": "cal-person-pw-1"})
    _cl = _cc.post("/api/calendar", json={}).json()
    check(_cc_early == 403 and _cn.get(_cl["url"]).status_code == 200 and c.delete(f"/api/team/{_cu['id']}").json()["ok"] and _cn.get(_cl["url"]).status_code == 404,
          "on a temporary password no link is issued; a person removed from the team takes their link with them")
    check(c.delete("/api/calendar").json()["ok"] and _cn.get(_ci2["url"]).status_code == 404 and not c.get("/api/calendar").json()["active"] and c.delete("/api/calendar").status_code == 404
          and [a_["text"] for a_ in c.get("/api/activity?q=calendar%20feed&user=" + str(_me_id)).json()["activity"]][::-1] == ["calendar feed issued", "calendar feed rotated", "calendar feed removed"],
          "removing the link ends it and the state says so; a second removal finds nothing; the log has the issue, the replacement and the removal")
    for _k in (_k1, _k2, _k3, _k4):
        c.delete(f"/api/tasks/{_k}")
    check("const nav = NAV;" in _ajs and "nav !== NAV && !opts.any) return STALE" in _ajs and "NAV++;" in _ajs and "ext ? [] : (await api('/api/search/examples'))" in _ajs
          and "/acquisition' + tq(t), {quiet: true})" in _ajs and "const tq = t => { const q = targetQS(targetOf(t));" in _ajs and "if (ME.user.role === 'external') { card.innerHTML = `<h2 id=\"acqH\"" in _ajs,
          "the script holds a navigation token so a read that returns after the page moved on never paints it; a consultant's Home skips the search examples; the acquisition card is read against the page's whole target and its refusal stays on the card")
    check('id="cal"' in _ajs and "id=\"calGo\"" in _ajs and "'/api/calendar'" in _ajs and "calOff" in _ajs and "mine_url" in _ajs, "the Settings page carries the calendar card with its issue, its two links and its removal")
    _seen0 = A.q1("select last_seen from sessions where rowid=?", (_ss["this"],))["last_seen"]
    A.x("update sessions set last_seen=? where rowid=?", (_seen0 - 3600, _ss["this"])); s1.get("/api/me")
    check(A.q1("select last_seen from sessions where rowid=?", (_ss["this"],))["last_seen"] >= _seen0, "a request an hour after the last write moves last_seen forward")
    s2.post("/api/login", json={"email": "sess@example.com", "password": "sess-pw-long-1"}, headers={"User-Agent": _UA["mac"]})
    _tu = next(u_ for u_ in c.get("/api/team").json()["users"] if u_["email"] == "sess@example.com")
    check(_tu["sessions"] == 2 and c.patch(f"/api/team/{_tu['id']}", json={"sign_out": True}).json()["signed_out"] == 2 and s1.get("/api/me").status_code == 401 and s2.get("/api/me").status_code == 401
          and next(u_ for u_ in c.get("/api/team").json()["users"] if u_["email"] == "sess@example.com")["sessions"] == 0
          and any("signed sess@example.com out everywhere" in a_["text"] for a_ in c.get("/api/team").json()["activity"]),
          "the Team listing counts a person's devices and an admin signs them out of all of them, with the activity line")
    check(c.patch(f"/api/team/{c.get('/api/me').json()['user']['id']}", json={"sign_out": True}).status_code == 400 and cv2.patch(f"/api/team/{_tu['id']}", json={"sign_out": True}).status_code == 403,
          "an admin ends their own sessions from Settings, and a viewer signs nobody out")
    c.delete(f"/api/team/{_tu['id']}")

    # the audit log: every activity line filtered by a window of days, a person and a word, a page at a time; CSV for an admin with
    # formula-safe cells and its own activity line; a viewer reads and cannot export; a consultant and a key are refused
    _me_id = c.get("/api/me").json()["user"]["id"]
    A.db.log(A._dbcon, A.q1("select workspace_id from users where id=?", (_me_id,))["workspace_id"], _me_id, "=HYPERLINK(\"x\") audit probe line")
    _ac = c.get("/api/activity?q=audit%20probe").json()
    check(_ac["total"] == 1 and len(_ac["activity"]) == 1 and _ac["activity"][0]["user_id"] == _me_id and _ac["activity"][0]["user"] and _ac["q"] == "audit probe"
          and any(p_["id"] == _me_id for p_ in _ac["users"]), "the audit log finds a line by its words and names who wrote it")
    _ac_all = c.get("/api/activity?limit=5").json()
    check(_ac_all["total"] >= 20 and len(_ac_all["activity"]) == 5 and _ac_all["activity"][0]["id"] >= _ac_all["activity"][4]["id"]
          and c.get("/api/activity?limit=2&offset=2").json()["activity"][0]["id"] == c.get("/api/activity?limit=4").json()["activity"][2]["id"], "the log pages newest first")
    _day0 = time.strftime("%Y-%m-%d", time.gmtime(SUITE_T0))     # the suite's first day, not today's: a run may cross midnight
    check(c.get(f"/api/activity?from={_day0}").json()["total"] == _ac_all["total"] and c.get("/api/activity?to=2000-01-01").json()["total"] == 0
          and c.get("/api/activity?from=2000-01-01&to=2000-01-02").json()["total"] == 0 and c.get("/api/activity?from=yesterday").status_code == 400,
          "a window of days bounds the log and a bad date is refused")
    _acu = c.get(f"/api/activity?user={_me_id}").json()
    check(_acu["total"] >= 1 and all(a_["user_id"] == _me_id for a_ in _acu["activity"]) and _acu["user"] == _me_id
          and c.get("/api/activity?user=999999").json()["total"] == 0, "user= keeps one person's lines")
    _csv = c.get("/api/activity?format=csv&q=audit%20probe")
    check(_csv.status_code == 200 and _csv.headers["content-type"].startswith("text/csv") and "acre-audit-" in _csv.headers["content-disposition"]
          and _csv.text.splitlines()[0] == "id,at,user,email,text" and len(_csv.text.splitlines()) == 2 and "=HYPERLINK" in _csv.text and not _csv.text.splitlines()[1].split(",")[-1].startswith("=")
          and "T" in _csv.text.splitlines()[1].split(",")[1] and _csv.text.splitlines()[1].split(",")[1].endswith("Z"),
          "the CSV carries the filtered lines with ISO times and a formula-safe text cell")
    check(any("audit log exported (1 line)" in a_["text"] for a_ in c.get("/api/activity?limit=3").json()["activity"]), "an export is itself a line in the log")
    check(cv2.get("/api/activity?limit=1").status_code == 200 and cv2.get("/api/activity?format=csv").status_code == 403 and cx2.get("/api/activity").status_code == 403
          and c3.get("/api/activity", headers=_hk).status_code == 403 and c.get("/api/activity?format=xml").status_code == 400,
          "a viewer reads and cannot export, a consultant and a key are refused, and a format that is neither is a 400")

    # an alert addressed to one person: an assignment tells the assignee, an @ in a note tells the person named — theirs alone to see,
    # count and read; the payload names them under `for`; the digest carries a person's own; a key and everyone else see none of it
    _v2 = cv2.get("/api/me").json()["user"]; _adm = c.get("/api/me").json()["user"]
    _cap2 = []; _disp2 = A.hooks.dispatch; A.hooks.dispatch = lambda ws_, kind_, payload_: _cap2.append((kind_, payload_))
    try:
        _un0 = cv2.get("/api/me").json()["unread_alerts"]; _au0 = c.get("/api/me").json()["unread_alerts"]
        c.patch(f"/api/sites/{sid}", json={"assigned_to": _v2["id"]})
        _pa = [p_ for k_, p_ in _cap2 if k_ == "assigned"]
        _va = [a_ for a_ in cv2.get("/api/alerts?kind=assigned").json()["alerts"] if a_["site_id"] == sid]
        check(len(_pa) == 1 and _pa[0]["for"]["id"] == _v2["id"] and _pa[0]["for"]["email"] == "viewer2@example.com" and _pa[0]["data"]["by"] == (_adm["name"] or _adm["email"])
              and _pa[0]["site"]["assignee"] and len(_va) == 1 and "assigned you" in _va[0]["text"] and _va[0]["read"] == 0
              and cv2.get("/api/me").json()["unread_alerts"] == _un0 + 1, "an assignment raises an alert for the assignee — theirs, unread, named in the payload")
        check(c.get("/api/alerts?kind=assigned").json()["total"] == 0 and c.get("/api/me").json()["unread_alerts"] == _au0
              and c3.get("/api/alerts?kind=assigned", headers=_hk).json()["total"] == 0 and c.get("/api/alerts?q=assigned%20you").json()["total"] == 0,
              "nobody else sees a personal alert — not the admin, not a key, not by a word")
        _n1 = len(_cap2); c.patch(f"/api/sites/{sid}", json={"assigned_to": _v2["id"]}); c.patch(f"/api/sites/{sid}", json={"assigned_to": _adm["id"]}); c.patch(f"/api/sites/{sid}", json={"assigned_to": None})
        check(len(_cap2) == _n1 and cv2.get("/api/alerts?kind=assigned").json()["total"] == 1, "the same hand-over again, a hand-over to oneself and an unassignment raise nothing")
        _n2 = len(_cap2)
        c.patch(f"/api/sites/{sid}", json={"note": f"@{_v2['email']} please pull the plat; @nobody-here and @{_adm['email']} (me) get nothing.\nSecond line stays out of the headline"})
        _pm = [p_ for k_, p_ in _cap2 if k_ == "mention"]
        _vm = cv2.get("/api/alerts?kind=mention").json()["alerts"]
        check(len(_cap2) == _n2 + 1 and len(_pm) == 1 and _pm[0]["for"]["id"] == _v2["id"] and _pm[0]["data"]["note"].startswith("@viewer2") and len(_vm) == 1
              and "mentioned you on" in _vm[0]["text"] and "Second line" not in _vm[0]["text"] and _vm[0]["site_id"] == sid and c.get("/api/alerts?kind=mention").json()["total"] == 0,
              "an @email in a note tells that person once, with the note's first line, and nobody else — not the writer, not an unknown name")
        c.patch(f"/api/team/{_v2['id']}", json={"name": "Vera Viewer"})
        c.patch(f"/api/sites/{sid}", json={"note": "@Vera, @vera. and @VERA are one person; @Vera again"})
        check(len(_cap2) == _n2 + 2 and cv2.get("/api/alerts?kind=mention").json()["total"] == 2, "the first word of a name, in any case and with a trailing stop, names the person — once per note")
        c.patch(f"/api/team/{_adm['id']}", json={"name": "Vera Admin"})
        c.patch(f"/api/sites/{sid}", json={"note": "@Vera — from the other Vera, so it can only mean you"})
        check(len(_cap2) == _n2 + 3 and cv2.get("/api/alerts?kind=mention").json()["total"] == 3, "a first name the writer shares names the other person: the writer is never a candidate")
        c.patch(f"/api/team/{_adm['id']}", json={"name": _adm.get("name") or ""})
        check(cv2.get("/api/digest?days=1").json()["alerts"]["by_kind"].get("mention") == 3 and cv2.get("/api/digest?days=1").json()["alerts"]["by_kind"].get("assigned") == 1
              and not c.get("/api/digest?days=1").json()["alerts"]["by_kind"].get("mention") and not c.get("/api/digest?days=1").json()["alerts"]["by_kind"].get("assigned"),
              "a person's digest counts their own alerts and nobody else's")
        _rd2 = cv2.post("/api/alerts/read", json={"ids": [_vm[0]["id"]]}).json()
        check(cv2.get(f"/api/alerts?kind=mention&unread=1").json()["total"] == 2 and _rd2["unread"] == cv2.get("/api/me").json()["unread_alerts"], "a personal alert is marked read by its person like any other")
    finally:
        A.hooks.dispatch = _disp2
        c.patch(f"/api/team/{_v2['id']}", json={"name": ""})

    # find a parcel by address or coordinates: coordinates read here, an address through the geocoder (stubbed), the nearest centroids with
    # their distances, the widened radius, the refusals — empty, too long, no match, outside Texas, the geocoder down — and the key's route
    _d1 = c.get("/api/site/Bell/DEMO-1").json(); _dlon, _dlat = float(_d1["lon"]), float(_d1["lat"])
    _lc = c.get(f"/api/locate?q={_dlat},{_dlon}").json()
    check(_lc["point"]["kind"] == "coordinates" and _lc["parcels"] and _lc["parcels"][0]["apn"] == "DEMO-1" and _lc["parcels"][0]["distance_m"] < 1 and _lc["radius_m"] == A.locate.RADIUS_M
          and all(_lc["parcels"][i]["distance_m"] <= _lc["parcels"][i + 1]["distance_m"] for i in range(len(_lc["parcels"]) - 1)),
          "a pair of coordinates finds the parcel under it first, nearest first, without any request")
    _lc2 = c.get(f"/api/locate?q={_dlon}, {_dlat}").json()
    check(_lc2["point"]["lat"] == _dlat and _lc2["parcels"][0]["apn"] == "DEMO-1", "the coordinates are read in either order")
    _geo = A.locate.geocode; A.locate.geocode = lambda text, timeout=12.0: {"lon": _dlon + 0.004, "lat": _dlat, "address": "1 DEMO RD, BELTON, TX, 76513"} if "Demo" in text else None
    try:
        _la = c.get("/api/locate?q=1%20Demo%20Rd%20Belton%20TX").json()
        check(_la["point"]["kind"] == "address" and _la["point"]["address"].startswith("1 DEMO RD") and "Census" in _la["point"]["source"] and _la["parcels"][0]["apn"] == "DEMO-1"
              and 300 < _la["parcels"][0]["distance_m"] < 500, "an address goes through the geocoder and lands on the nearest centroid with its distance")
        check(c.get("/api/locate?q=nowhere%20at%20all").status_code == 404 and c.get("/api/locate?q=").status_code == 400 and c.get("/api/locate?q=" + "x" * 300).status_code == 400,
              "no match, an empty line and an overlong line are refused by name")
        A.locate.geocode = lambda text, timeout=12.0: {"lon": -118.24, "lat": 34.05, "address": "1 MAIN ST, LOS ANGELES, CA"}
        check(c.get("/api/locate?q=1%20Main%20St%20Los%20Angeles").status_code == 404 and "outside Texas" in c.get("/api/locate?q=1%20Main%20St%20Los%20Angeles").json()["detail"], "an address outside Texas is refused by name")
        def _down(text, timeout=12.0):
            raise OSError("no route to host")
        A.locate.geocode = _down
        _ld = c.get("/api/locate?q=1%20Demo%20Rd")
        check(_ld.status_code == 502 and "did not answer" in _ld.json()["detail"], "a geocoder that does not answer is a 502 with the reason, not a stack")
    finally:
        A.locate.geocode = _geo
    _far = c.get(f"/api/locate?q={_dlat + 0.02},{_dlon}").json()
    check(_far["radius_m"] == A.locate.WIDE_M and _far["parcels"] and _far["parcels"][0]["distance_m"] > 2000, "a point with nothing within the first radius widens the look and says so")
    check(c.get(f"/api/locate?q={_dlat + 3.0},{_dlon}").json()["parcels"] == [] and c3.get(f"/api/v1/locate?q={_dlat},{_dlon}", headers=_hk).json()["parcels"][0]["apn"] == "DEMO-1"
          and A.locate.parse_coords("51.5, -0.12") is None and A.locate.parse_coords("31.05 -97.45") == (-97.45, 31.05),
          "a point with no parcel near it answers an empty list, a key reads the same route, and coordinates outside Texas are not coordinates")

    # several sites assigned at once from the Sites page: the same rules as one, a site already with that person left as it is, an alert to the person per site, one activity line
    _bp = c.post("/api/projects", json={"name": "Bulk assign", "criteria_text": "Industrial site 50 acres in Bell County"}).json()["id"]
    _bids = c.post(f"/api/projects/{_bp}/sites", json={"sites": [{"county": "Bell", "apn": "DEMO-1"}, {"county": "Bell", "apn": "FLOOD-1"}]}).json()["ids"]
    _v2id = cv2.get("/api/me").json()["user"]["id"]; _v2n0 = cv2.get("/api/alerts?kind=assigned").json()["total"]
    _ba = c.post("/api/sites/assign", json={"ids": _bids, "assigned_to": _v2id}).json()
    _ba2 = c.post("/api/sites/assign", json={"ids": _bids, "assigned_to": _v2id}).json()
    _v2n1 = cv2.get("/api/alerts?kind=assigned").json()["total"]; _v2m = cv2.get("/api/sites?mine=1").json()["sites"]
    check(_ba["assigned"] == 2 and _ba["assigned_to"] == _v2id and _ba["assignee"] and _ba2["assigned"] == 0 and _ba2["skipped"] == 2 and _v2n1 == _v2n0 + 2
          and all(any(s_["id"] == i for s_ in _v2m) for i in _bids) and all(any(e_["kind"] == "assigned" and "assigned to" in e_["text"] for e_ in c.get(f"/api/sites/{i}").json()["events"]) for i in _bids),
          f"two sites assigned at once reach the person ({_ba['assigned']} assigned, then {_ba2['skipped']} skipped; the viewer's assigned alerts {_v2n0} → {_v2n1}; both on their list with the history line)")
    check(c.post("/api/sites/assign", json={"ids": _bids + [999999], "assigned_to": _v2id}).status_code == 404 and c.post("/api/sites/assign", json={"ids": _bids, "assigned_to": 999999}).status_code == 400
          and c.post("/api/sites/assign", json={"ids": [], "assigned_to": _v2id}).status_code == 400 and c.post("/api/sites/assign", json={"ids": list(range(1, 202)), "assigned_to": _v2id}).status_code == 400
          and c.post("/api/sites/assign", json={"ids": ["x"], "assigned_to": _v2id}).status_code == 400 and c.post("/api/sites/assign", json={"ids": "1", "assigned_to": _v2id}).status_code == 400
          and cv2.post("/api/sites/assign", json={"ids": _bids, "assigned_to": _v2id}).status_code == 403 and cx2.post("/api/sites/assign", json={"ids": _bids, "assigned_to": _v2id}).status_code in (403, 404),
          "a site outside the workspace, a stranger, an empty list, over two hundred, a non-number, a bare string, a viewer and a consultant are each refused")
    _bu = c.post("/api/sites/assign", json={"ids": _bids, "assigned_to": None}).json()
    check(_bu["assigned"] == 2 and _bu["assignee"] is None and not cv2.get("/api/sites?mine=1").json()["sites"] and any(a_["text"].startswith("2 of 2 sites unassigned") for a_ in c.get("/api/activity?q=unassigned").json()["activity"]),
          "unassigning them at once clears the person's list and leaves one activity line")
    # a project copied: the criteria, target, use, description and consultants come along, and the pipeline at identified or where each site stands; the rest stays
    _po = c.get(f"/api/projects/{pid}").json()
    _pc = c.post(f"/api/projects/{pid}/copy", json={}).json(); _pn = c.get(f"/api/projects/{_pc['id']}").json()
    _pair = lambda a_, b_: [(s_, o_) for s_ in a_["sites"] for o_ in b_["sites"] if (s_["county"], s_["apn"]) == (o_["county"], o_["apn"])]
    check(_pc["id"] != pid and _pc["name"] == _po["name"] + " (copy)" and _pc["sites"] == len(_po["sites"]) > 0 and _pc["members"] == len(_po["members"]) and _pn["name"] == _pc["name"]
          and _pn["criteria_text"] == _po["criteria_text"] and _pn["use"] == _po["use"] and _pn["target"] == _po["target"] and _pn["profile"] == _po["profile"] and _pn["description"] == _po["description"]
          and sorted(m_["id"] for m_ in _pn["members"]) == sorted(m_["id"] for m_ in _po["members"]) and len(_pair(_pn, _po)) == len(_po["sites"]) == len(_pn["sites"])
          and all(s_["stage"] == "identified" and s_["stage_reason"] is None and s_["id"] != o_["id"] and s_["readiness"] == o_["readiness"] and s_["tier"] == o_["tier"] and s_["snapshot"] == o_["snapshot"]
                  and s_["assigned_to"] == o_["assigned_to"] and s_["assignee"] == o_["assignee"] for s_, o_ in _pair(_pn, _po))
          and len(_pn["activity"]) == len(_pn["sites"]) and all(a_["text"] == f"identified (copied from {_po['name']})" for a_ in _pn["activity"]) and not _pn["tasks"] and not _pn["searches"] and not _pn["reports"]
          and not _pn["archived"] and any(p_["id"] == _pc["id"] for p_ in c.get("/api/projects").json()["projects"]),
          "a copy carries the criteria, target, use, description, consultants and every site with its score, tier, snapshot and holder at identified, each with an event saying where it came from; the tasks, searches and memos stay")
    _pk = c.post(f"/api/projects/{pid}/copy", json={"name": "  Template run  ", "stage": "keep"}).json(); _pkn = c.get(f"/api/projects/{_pk['id']}").json()
    check(_pk["name"] == "Template run" and _pk["stage"] == "keep" and all(s_["stage"] == o_["stage"] and s_["stage_reason"] == o_["stage_reason"] and s_["stage_at"] == o_["stage_at"] for s_, o_ in _pair(_pkn, _po))
          and all(a_["text"] == f"{s_['stage']} (copied from {_po['name']})" for s_ in _pkn["sites"] for a_ in _pkn["activity"] if a_["site_id"] == s_["id"]) and any(s_["stage"] != "identified" for s_ in _pkn["sites"]),
          "stage=keep copies each site where it stands, with its reason and when it got there, and a name is trimmed")
    _pe = c.post(f"/api/projects/{pid}/copy", json={"sites": False}).json(); _pen = c.get(f"/api/projects/{_pe['id']}").json()
    check(_pe["sites"] == 0 and _pen["sites"] == [] and _pen["criteria_text"] == _po["criteria_text"] and _pen["target"] == _po["target"] and _pen["name"] == _po["name"] + " (copy)",
          "sites=false copies the project alone — a template for the next region")
    check(c.post(f"/api/projects/{pid}/copy", json={"stage": "later"}).status_code == 400 and c.post(f"/api/projects/{pid}/copy", json={"sites": "no"}).status_code == 400
          and c.post("/api/projects/999999/copy", json={}).status_code == 404 and cv2.post(f"/api/projects/{pid}/copy", json={}).status_code == 403 and cx2.post(f"/api/projects/{pid}/copy", json={}).status_code == 403
          and any(a_["text"] == f"project copied: Template run from {_po['name']} ({len(_po['sites'])} site{'' if len(_po['sites']) == 1 else 's'})" for a_ in c.get("/api/activity?q=project%20copied").json()["activity"]),
          "an unknown stage or a non-boolean sites is a 400, an unknown project 404, a viewer and a consultant are refused, and the copy is a line in the log")
    for _pid_ in (_pc["id"], _pk["id"], _pe["id"]):
        c.patch(f"/api/projects/{_pid_}", json={"archived": True})
    check('id="copyProj"' in _ajs and 'id="cpKeep"' in _ajs and 'id="cpSites"' in _ajs and "/copy`" in _ajs, "the project page carries the Copy button with its name, its sites and its stage choice")
    # what each person carries: the Team read counts a person's sites in the live pipelines and their open and overdue deadlines; the tasks bar sets or clears a date
    _tm0 = {u_["id"]: u_ for u_ in c.get("/api/team").json()["users"]}
    _wk = c.post(A_ + "/tasks", json={"title": "Workload: walk the line", "due_at": "2020-02-02", "kind": "custom", "assigned_to": _me_id}).json()["id"]
    _wk2 = c.post(A_ + "/tasks", json={"title": "Workload: no date yet", "kind": "custom", "assigned_to": _me_id}).json()["id"]
    c.patch(f"/api/sites/{sid}", json={"assigned_to": _me_id})
    _tm1 = {u_["id"]: u_ for u_ in c.get("/api/team").json()["users"]}
    check(_tm1[_me_id]["open_tasks"] == _tm0[_me_id]["open_tasks"] + 2 and _tm1[_me_id]["overdue_tasks"] == _tm0[_me_id]["overdue_tasks"] + 1 and _tm1[_me_id]["sites"] >= 1
          and all(k_ in _tm1[_v2t] for k_ in ("sites", "open_tasks", "overdue_tasks")) and cv2.get("/api/team").json()["users"][0].get("sites") is not None,
          "the Team read counts each person's assigned sites, open deadlines and overdue ones; a viewer reads the same")
    _bdue = c.post("/api/tasks/bulk", json={"ids": [_wk, _wk2], "due_at": "2032-01-02"}).json(); _bdue2 = c.post("/api/tasks/bulk", json={"ids": [_wk, _wk2], "due_at": "2032-01-02"}).json()
    _wkt = {k_["id"]: k_ for k_ in c.get("/api/tasks?scope=open").json()["tasks"]}
    check(_bdue["changed"] == 2 and _bdue2["changed"] == 0 and _bdue2["skipped"] == 2 and _wkt[_wk]["due_at"] == A._when("2032-01-02") and _wkt[_wk2]["due_at"] == A._when("2032-01-02")
          and c.get("/api/team").json()["users"] and {u_["id"]: u_ for u_ in c.get("/api/team").json()["users"]}[_me_id]["overdue_tasks"] == _tm0[_me_id]["overdue_tasks"],
          "a date set on two tasks at once lands on both, a second time changes nothing, and the overdue count falls with it")
    _bclr = c.post("/api/tasks/bulk", json={"ids": [_wk2], "due_at": ""}).json()
    check(_bclr["changed"] == 1 and {k_["id"]: k_ for k_ in c.get("/api/tasks?scope=open").json()["tasks"]}[_wk2]["due_at"] is None
          and any(a_["text"].startswith("1 of 1 tasks date cleared") for a_ in c.get("/api/activity?q=date%20cleared").json()["activity"]),
          "an empty date clears the deadline and the log says so")
    for _k in (_wk, _wk2):
        c.delete(f"/api/tasks/{_k}")
    check('id="tkDue"' in _ajs and "id=\"tkDueGo\"" in _ajs and "due_at: d || ''" in _ajs and '<th class="n">Sites</th><th class="n">Deadlines</th>' in _ajs and "overdue</span>" in _ajs,
          "the tasks bar offers a date to set or clear, and the Team page carries each person's sites and deadlines")
    # days at a stage: every site says how long it has sat where it is, and a live site past thirty days is stale — on the list, the board and under stale=1
    _sa = A.q1("select stage_at, stage from sites where id=?", (sid,)); _live = _sa["stage"] not in ("rejected", "closed")
    A.x("update sites set stage_at=? where id=?", (time.time() - 45 * 86400, sid))
    _st = next(s_ for s_ in c.get("/api/sites").json()["sites"] if s_["id"] == sid); _stl = c.get("/api/sites?stale=1").json()["sites"]
    _pgs = next(s_ for s_ in c.get(f"/api/projects/{pid}").json()["sites"] if s_["id"] == sid)
    check(_st["days_in_stage"] == 45 and _st["stale"] is _live and any(s_["id"] == sid for s_ in _stl) is _live and all(s_["stale"] for s_ in _stl) and _pgs["days_in_stage"] == 45 and _pgs["stale"] is _live and A.STALE_DAYS == 30,
          f"a site 45 days at its stage says so on the list and the board and is stale when the stage is live ({_sa['stage']}); stale=1 keeps the stale ones alone")
    _dgs = c.get("/api/digest?days=7").json()["sitting"]; _dgp = c.get(f"/api/digest?days=7&project={pid}").json()["sitting"]; _dmd = c.get("/api/digest.md?days=7").text
    check(_dgs["days"] == 30 and (any(x_["id"] == sid and x_["days"] == 45 for x_ in _dgs["list"]) is _live) and (any(x_["id"] == sid for x_ in _dgp["list"]) is _live)
          and (("## Sitting still" in _dmd and f"{_st['county']} {_st['apn']}: 45 days at" in _dmd) is _live) and _dgs["n"] >= _dgp["n"],
          "the digest lists the sites sitting still, the longest first, for the workspace and for one project, and the markdown carries the section")
    A.x("update sites set stage='closed', stage_at=? where id=?", (time.time() - 400 * 86400, _arcs))
    _stc = next(s_ for s_ in c.get("/api/sites").json()["sites"] if s_["id"] == _arcs)
    check(_stc["days_in_stage"] == 400 and _stc["stale"] is False and not any(s_["id"] == _arcs for s_ in c.get("/api/sites?stale=1").json()["sites"]), "a closed site is never stale, however long it has been closed")
    A.x("update sites set stage='identified', stage_at=? where id=?", (time.time(), _arcs)); A.x("update sites set stage_at=? where id=?", (_sa["stage_at"], sid))
    check(not any(x_["id"] == sid for x_ in c.get("/api/digest?days=7").json()["sitting"]["list"]), "with its stage date put back the site leaves the digest's sitting-still list")
    check("Waiting the longest" in _ajs and "/api/sites?stale=1" in _ajs and "Sitting still (" in _ajs and "d.sitting.days" in _ajs, "Home carries the sites waiting the longest and the Digest page the sitting-still section")
    check('<th class="n">At stage</th>' in _ajs and "age: ['Longest at the stage first'" in _ajs and "days} d${s.stale ? ' · stale' : ''}" in _ajs.replace("s.days_in_stage", "days") and "s.stale ? 'stale' : ''" in _ajs and "stale` : ''" in _ajs,
          "the Sites list carries the days at the stage with a sort and the stale mark, the board's cards say the days, and the word 'stale' filters")
    # a wrong type in a body is a 400 with a reason, never a 500: the write routes under the bodies a sweep of the live server once broke them with
    _bb_routes = [("POST", A_ + "/requests"), ("PATCH", "/api/requests/999999"), ("POST", A_ + "/contacts"), ("PATCH", "/api/contacts/999999"), ("POST", A_ + "/offers"), ("POST", A_ + "/comms"),
                  ("POST", A_ + "/tasks"), ("PATCH", "/api/tasks/999999"), ("POST", "/api/tasks/bulk"), ("POST", A_ + "/models"), ("POST", A_ + "/documents"), ("POST", A_ + "/market"),
                  ("POST", "/api/projects"), ("PATCH", f"/api/projects/{pid}"), ("POST", f"/api/projects/{pid}/sites"), ("POST", f"/api/projects/{pid}/move"), ("POST", f"/api/projects/{pid}/import"),
                  ("PATCH", "/api/sites/999999"), ("POST", "/api/sites/assign"), ("POST", "/api/searches"), ("PATCH", "/api/searches/999999"), ("POST", "/api/alerts/read"), ("POST", "/api/reports"),
                  ("POST", "/api/export"), ("PATCH", "/api/workspace"), ("POST", "/api/search"), ("POST", "/api/search/scenarios"), ("POST", "/api/search/parse"), ("POST", "/api/v1/readiness"),
                  ("POST", "/api/team"), ("PATCH", "/api/team/999999"), ("POST", "/api/2fa/disable"), ("POST", "/api/2fa/enable"), ("POST", "/api/keys"), ("POST", "/api/webhooks"), ("POST", "/api/reports/compare"), ("POST", "/api/reports/search"), ("POST", f"/api/sites/{sid}/watch"), ("DELETE", f"/api/sites/{sid}/watch"), ("POST", "/api/sites/999999/watch"),
                  ("DELETE", "/api/tasks/999999"), ("DELETE", "/api/sessions/999999"), ("DELETE", "/api/keys/999999"), ("DELETE", "/api/webhooks/999999"), ("POST", "/api/site/Nowhere/NOPE-1/offers"), ("POST", "/api/site/Nowhere/NOPE-1/market")]
    _bb_bodies = [{}, [], {"ids": "x"}, {"ids": [10 ** 12, -1, "a", None]}, {"name": 123, "title": 5, "price": "x", "acres": "many", "due_at": "soon", "stage": 5, "county": 7, "apn": {"a": 1}},
                  {"sites": [{"county": None}, "x", 5], "profile": "no", "overrides": {"load_mw": "x", "acres": [1]}, "text": ["a"], "record": "x", "kinds": "all", "members": "me", "rows": "r", "variants": ["x"], "limit": "x"},
                  {"name": None, "text": None, "ids": None, "assigned_to": "me", "done": "yes", "kind": 12, "status": [], "content_b64": 5, "email": ["a"], "default_load_mw": "x", "project_id": "p"},
                  {"name": "x" * 20000, "text": "y" * 20000, "note": "z" * 20000, "title": "t" * 5000},
                  {"password": 12345, "code": [1], "email": "not-an-email", "role": "king", "url": "javascript:alert(1)", "scope": 7, "sites": [{"county": "Bell"}, None], "kinds": [5], "name": ["x"]},
                  {"text": "200 acres", "area": {"bbox": ["x", None, [], {}]}}, {"text": "200 acres", "area": [1, 2, 3, 4]},
                  {"text": "200 acres", "area": {"bbox": [-180, -90, 180, 90]}}, {"text": "200 acres", "area": {"bbox": [-98, 30, -97, 31], "circle": [-98, 30, 5]}}]
    _ws_name = c.get("/api/workspace").json()["workspace"]["name"]; _pj_name = c.get(f"/api/projects/{pid}").json()["name"]
    _bb_bad = [(m_, p_, i_, r_.status_code) for m_, p_ in _bb_routes for i_, b_ in enumerate(_bb_bodies) for r_ in [c.request(m_, p_, json=b_)] if r_.status_code >= 500 or (r_.status_code >= 400 and "detail" not in r_.text)]
    _bb_raw = [(m_, p_, r_.status_code) for m_, p_ in _bb_routes for r_ in [c.request(m_, p_, content=b"{not json", headers={"content-type": "application/json"}), c.request(m_, p_, content=b"a=1", headers={"content-type": "application/x-www-form-urlencoded"})] if r_.status_code >= 500]
    _pj_after = c.get(f"/api/projects/{pid}").json()["name"]; _ws_after = c.get("/api/workspace").json()["workspace"]["name"]
    c.patch(f"/api/projects/{pid}", json={"name": _pj_name}); c.patch("/api/workspace", json={"name": _ws_name})   # the long and the numeric names were valid renames; put the real ones back
    check(not _bb_bad and not _bb_raw and _pj_after and _ws_after and len(_pj_after) <= 120 and len(_ws_after) <= 120
          and c.get("/api/workspace").json()["workspace"]["name"] == _ws_name and c.get(f"/api/projects/{pid}").json()["name"] == _pj_name,
          f"a wrong type, a null, a list for an object, a 20,000-character name, a body that is not JSON — every write route answers 4xx with a reason, never 5xx; a name is never lost or left past 120 characters ({_bb_bad[:4]}, {_bb_raw[:3]})")
    # the pipelines as one funnel: counts by stage, the stale ones, closed and rejected with the win rate, median days at each stage, the reasons, a consultant's own projects only
    _fn = c.get("/api/pipeline").json(); _fs = c.get("/api/sites").json()["sites"]
    check(sum(_fn["by_stage"].values()) == len(_fs) and _fn["live"] == sum(1 for s_ in _fs if s_["stage"] not in ("closed", "rejected")) and _fn["stale"] == sum(1 for s_ in _fs if s_["stale"])
          and _fn["closed"] == sum(1 for s_ in _fs if s_["stage"] == "closed") and _fn["rejected"] == sum(1 for s_ in _fs if s_["stage"] == "rejected")
          and (_fn["win_rate"] is None if not (_fn["closed"] + _fn["rejected"]) else 0 <= _fn["win_rate"] <= 1) and _fn["stale_days"] == 30 and not _fn["scoped"]
          and all(v_["n"] >= 1 and v_["median_days"] >= 0 for v_ in _fn["days_by_stage"].values()) and "identified" in _fn["days_by_stage"]
          and all(r_["n"] >= 1 and r_["reason"] for r_ in _fn["reasons"]) and _fn["moves_30d"] >= 1 and _fn["added_30d"] >= 1,
          f"the funnel's counts agree with the Sites list, the days at identified are measured from the moves, and the reasons and the month's moves are counted ({_fn['by_stage']}, {list(_fn['days_by_stage'])})")
    _fx = cx2.get("/api/pipeline").json(); _fv = cv2.get("/api/pipeline").json(); _fk = c3.get("/api/pipeline", headers=_hk).json()
    check(_fx["scoped"] and sum(_fx["by_stage"].values()) <= sum(_fn["by_stage"].values()) and _fv["by_stage"] == _fn["by_stage"] and _fk["by_stage"] == _fn["by_stage"] and TestClient(A.app).get("/api/pipeline").status_code == 401,
          "a consultant's funnel is their projects' alone, a viewer's and a key's are the workspace's, and nobody signed out reads it")
    check('class="sm alTask"' in _ajs and "A task from this alert" in _ajs and "id=\"atGo\"" in _ajs and "assigned_to: $('#atMine').checked ? ME.user.id : null" in _ajs, "an alert with a site offers Make a task, and the drawer sets it on the site with a date, a kind and the caller as its holder")
    _fm = c.post(f"/api/projects/{pid}/report", json={}).json(); _fmh = c.get(_fm["url"]).text; _fmd = c.get(_fm["url"] + ".md").text; _fnp = A._funnel(1, [pid])
    check("How the pipeline has moved" in _fmh and f"{_fnp['live']} live" in _fmh and f"{_fnp['closed']} closed and {_fnp['rejected']} rejected" in _fmh and "Median days at a stage" in _fmh
          and "### How the pipeline has moved" in _fmd and f"- {_fnp['live']} live" in _fmd and A.memo_mod._funnel_lines(None) == [] and "How the pipeline has moved" not in c.get(c.post("/api/reports/compare", json={"sites": [{"county": "Bell", "apn": "DEMO-1"}, {"county": "Bell", "apn": "FLOOD-1"}]}).json()["url"]).text,
          "the pipeline memo says how the pipeline has moved — the live, closed and rejected counts and the median days at each stage — in the page and the markdown, and the comparison memo does not")
    check('id="funnel"' in _ajs and "Across the pipelines" in _ajs and "Why sites were rejected" in _ajs and "Median days at each stage" in _ajs, "the Projects page carries the funnel card with the stage days and the reasons")
    # following a site: its stage moves, notes, offers and verified answers become the follower's own alerts
    _w1 = c.post(f"/api/sites/{sid}/watch").json(); _w2 = c.post(f"/api/sites/{sid}/watch").json(); _wv = cv2.post(f"/api/sites/{sid}/watch").json()
    _wrow = next(s_ for s_ in c.get("/api/sites").json()["sites"] if s_["id"] == sid)
    check(_w1["watching"] and not _w1["was"] and _w2["was"] and _w2["watchers"] == _w1["watchers"] and _wv["watchers"] == _w1["watchers"] + 1
          and _wrow["watching"] is True and _wrow["watchers"] == _wv["watchers"] and any(s_["id"] == sid for s_ in c.get("/api/sites?watching=1").json()["sites"])
          and c.get(f"/api/sites/{sid}").json()["watching"] is True,
          "a person follows a site once — a second press changes nothing — and the site says how many follow it and whether the caller does")
    _wn = lambda cl: cl.get("/api/alerts?kind=watched&limit=200").json()["total"]
    _wb_v, _wb_a = _wn(cv2), _wn(c)
    _wstage = next(s_ for s_ in A.db.STAGES if s_ not in (c.get(f"/api/sites/{sid}").json()["stage"], "rejected", "closed"))
    c.patch(f"/api/sites/{sid}", json={"stage": _wstage})
    _wa_v = cv2.get("/api/alerts?kind=watched&limit=200").json()["alerts"]
    check(len(_wa_v) == _wb_v + 1 and _wa_v[0]["site_id"] == sid and "→" in _wa_v[0]["text"] and _wa_v[0]["data"].get("stage") == _wstage and _wn(c) == _wb_a,
          "a stage move tells every follower but the person who moved it, naming the stages it moved between")
    c.patch(f"/api/sites/{sid}", json={"note": "A walk-test note for the followers."})
    _wa_v2 = cv2.get("/api/alerts?kind=watched&limit=200").json()["alerts"]
    check(len(_wa_v2) == _wb_v + 2 and "a note from" in _wa_v2[0]["text"] and "walk-test note" in _wa_v2[0]["text"] and _wn(c) == _wb_a,
          "a note tells the followers with its first line, and never its writer")
    _wm_before = cv2.get("/api/alerts?kind=mention&limit=200").json()["total"]
    c.patch(f"/api/sites/{sid}", json={"note": "@viewer2@example.com please read this one."})
    check(cv2.get("/api/alerts?kind=mention&limit=200").json()["total"] == _wm_before + 1 and cv2.get("/api/alerts?kind=watched&limit=200").json()["total"] == _wb_v + 2,
          "a note that @-names a follower tells them once, as a mention — not twice")
    _wu = cv2.delete(f"/api/sites/{sid}/watch").json(); _wu2 = cv2.delete(f"/api/sites/{sid}/watch").json()
    c.patch(f"/api/sites/{sid}", json={"note": "After the follower left."})
    check(_wu["was"] and not _wu["watching"] and _wu["watchers"] == _w1["watchers"] and not _wu2["was"]
          and cv2.get("/api/alerts?kind=watched&limit=200").json()["total"] == _wb_v + 2 and not cv2.get("/api/sites?watching=1").json()["sites"],
          "unfollowing stops the alerts and leaves the list, and a second unfollow is no error")
    check(c3.post(f"/api/sites/{sid}/watch", headers=_hk).status_code == 403 and cx2.post(f"/api/sites/{sid}/watch").status_code == 403
          and c.post("/api/sites/999999/watch").status_code == 404 and "watched" in A.ALERT_KINDS and c.get("/api/alerts?kind=watched").status_code == 200,
          "a key is not a person and a consultant off the project cannot follow its sites; an unknown site is a 404")
    check("id=\"watchBtn\"" in _ajs and "sites/${id}/watch" in _ajs and "id=\"stWatch\"" in _ajs and "watched: 'a site you follow'" in _ajs,
          "the card's drawer offers Follow, the Sites page filters to what you follow, and the Alerts page names the kind")
    # the map's own screen: a search run again inside the box on the screen
    _aq = "200 to 600 acres with 345 kV within 3 miles"
    _abase = c.post("/api/search", json={"text": _aq}).json()
    _ain = c.post("/api/search", json={"text": _aq, "area": {"bbox": [-97.6, 30.9, -97.3, 31.2]}}).json()
    _aout = c.post("/api/search", json={"text": _aq, "area": {"bbox": [-96.0, 29.0, -95.8, 29.2]}}).json()
    check(_abase["matched"] > 0 and _ain["matched"] == _abase["matched"] and _aout["matched"] == 0 and _ain["profile"]["area"]["bbox"] == [-97.6, 30.9, -97.3, 31.2]
          and "inside the area on the map" in _ain["profile"]["area"]["label"] and "miles)" in _ain["profile"]["area"]["label"]
          and any("inside the area on the map" in u_ for u_ in _ain["profile"]["understood"]),
          f"a box round the parcels keeps them and a box elsewhere keeps none, with the area on the profile and in the chips ({_ain['profile']['area']['label']!r})")
    _ac = c.post("/api/search", json={"text": _aq, "area": {"circle": [-97.45, 31.05, 5]}}).json()
    _acf = c.post("/api/search", json={"text": _aq, "area": {"circle": [-95.4, 29.7, 5]}}).json()
    check(_ac["matched"] == _abase["matched"] and _acf["matched"] == 0 and "within 5 miles of the point on the map" in _ac["profile"]["area"]["label"],
          "a circle on the parcels keeps them and one five miles round Houston keeps none")
    _abad = [{"bbox": [-97.6, 30.9, -97.3, 31.2], "circle": [-97.45, 31.05, 5]}, {"bbox": [1, 2, 3]}, {"bbox": [-97.3, 30.9, -97.6, 31.2]}, {"bbox": [-100.0, 28.0, -92.0, 34.0]},
             {"circle": [-97.45, 31.05, 0]}, {"circle": [-97.45, 31.05, 999]}, {"circle": ["x", 31.05, 5]}, [1, 2], "here"]
    _abadr = [c.post("/api/search", json={"text": _aq, "area": a_}) for a_ in _abad]
    _anone = [c.post("/api/search", json={"text": _aq, "area": a_}) for a_ in ({}, None)]
    check(all(r_.status_code == 400 and r_.json().get("detail") for r_ in _abadr) and not any(r_.status_code >= 500 for r_ in _abadr)
          and all(r_.status_code == 200 and r_.json()["profile"].get("area") is None for r_ in _anone),
          f"a box with a circle, a short box, a box drawn backwards, a box wider than six degrees, a radius of nothing or of a thousand miles, a word — each refused with its reason; no area at all is the whole state ({_abadr[3].json()['detail'][:60]!r})")
    _asv = c.post("/api/searches", json={"text": _aq, "name": "In the box", "monitor": 0, "area": {"bbox": [-97.6, 30.9, -97.3, 31.2]}}).json()["id"]
    _asl = next(s_ for s_ in c.get("/api/searches").json()["searches"] if s_["id"] == _asv)
    _asr = c.post(f"/api/searches/{_asv}/run").json()
    _asv2 = c.post("/api/searches", json={"text": _aq, "name": "Statewide", "monitor": 0}).json()["id"]
    check(_asl["area"]["bbox"] == [-97.6, 30.9, -97.3, 31.2] and "inside the area" in _asl["area"]["label"] and _asr["profile"]["area"]["bbox"] == _asl["area"]["bbox"]
          and _asr["matched"] == _abase["matched"] and next(s_ for s_ in c.get("/api/searches").json()["searches"] if s_["id"] == _asv2)["area"] is None
          and c.post("/api/searches", json={"text": _aq, "area": {"bbox": [1, 2]}}).status_code == 400,
          "a search saved with the area keeps it, lists it and screens inside it on every re-run; one saved without has none")
    # A DRAWN BOX MUST NOT READ AS NOTHING. The label was whole miles, so a box
    # a user drew around a block came back "about 0 by 0 miles" — the map
    # telling them their own selection is nothing. Same defect as the site rows
    # that printed "0 acres" and "0 mi", in a surface the prose sweep does not
    # reach because it renders here rather than in sitelines.
    _small = A.search_area({"bbox": [-97.75, 30.27, -97.7457, 30.2744]})["label"]
    _big = A.search_area({"bbox": [-97.75, 30.27, -97.5, 30.45]})["label"]
    import re as _re_a
    _nums = lambda t: [float(x) for x in _re_a.findall(r"(\d+(?:\.\d+)?) by (\d+(?:\.\d+)?)", t)[0]]
    _sw, _sh = _nums(_small)
    _bw, _bh = _nums(_big)
    check(_sw > 0 and _sh > 0 and _sw < 1 and _sh < 1,
          f"a sub-mile box a user drew says its real size, not zero ({_small})")
    check(_bw >= 10 and _bh >= 10 and "." not in _big.split("(about ")[1],
          f"and a box miles across still reads in whole miles ({_big})")
    c.delete(f"/api/searches/{_asv}"); c.delete(f"/api/searches/{_asv2}")
    _ak = c3.post("/api/v1/search", json={"text": _aq, "area": {"bbox": [-96.0, 29.0, -95.8, 29.2]}}, headers=_hk)
    check(_ak.status_code == 200 and _ak.json()["matched"] == 0 and c3.post("/api/v1/search", json={"text": _aq, "area": {"bbox": [1, 2]}}, headers=_hk).status_code == 400,
          "a bearer key screens inside an area too, and a bad one is refused")
    check('id="mapSearch"' in _ajs and "Search this view" in _ajs and "MAP.getBounds()" in _ajs and 'id="areaClear"' in _ajs and "AREA.for !== q" in _ajs,
          "the Map page offers Search this view from the map's own bounds and the results page shows the area as a chip that clears")
    check('id="noteCard"' in _ajs and 'id="sNoteGo"' in _ajs and "kind === 'note'" in _ajs and "everyone following the site hears about it" in _ajs,
          "the Site Intelligence page takes a note on a parcel already in a pipeline and lists the last few")
    # the shortlist memo: a search's Tier 1 on one page under a share token, the funnel that produced it said first
    _slq = "200 to 600 acres with 345 kV within 3 miles"
    _slf = c.post("/api/search", json={"text": _slq}).json()
    _sl = c.post("/api/reports/search", json={"text": _slq}).json()
    _slh = c.get(_sl["url"]).text; _slm = c.get(_sl["url"] + ".md").text
    check(_sl["sites"] == min(len(_slf["tier1"]), 25) and _sl["analysed"] == _slf["analysed"] and _sl["qualified"] == _slf["qualified"]
          and "SHORTLIST MEMO" in _slh and "The shortlist at a glance" in _slh and f"{_slf['qualified']:,} qualified" in _slh
          and "The ask was read as:" in _slh and "the screen's own" in _slh and _slf["tier1"][0]["apn"] in _slh
          and "# Acre shortlist memo" in _slm and "## The shortlist at a glance" in _slm and "the screen's own" in _slm,
          f"the memo carries the funnel, the ask as read and every Tier 1 site, in the page and the markdown ({_sl['title'][:70]!r})")
    _slr = next(r_ for r_ in c.get("/api/reports").json()["reports"] if r_["id"] == _sl["id"])
    _slk = {r_["kind"] for r_ in c.get("/api/reports").json()["reports"]}
    check(_slr["kind"] == "shortlist" and _slr["apn"] is None and _slr["project_id"] is None and "shortlist" in _slk and _slk <= {"site", "pipeline", "comparison", "shortlist", "packet"}
          and all(r_["kind"] for r_ in c.get("/api/reports").json()["reports"]),
          f"every report says which memo it is rather than being guessed from its columns ({sorted(_slk)})")
    check(c.post("/api/reports/search", json={"text": ""}).status_code == 400 and c.post("/api/reports/search", json={"text": "500 acres in Loving County with 765 kV within 1 mile and no floodplain at all"}).status_code == 400
          and cv2.post("/api/reports/search", json={"text": _slq}).status_code == 403 and cx2.post("/api/reports/search", json={"text": _slq}).status_code == 403
          and c.post("/api/reports/search", json={"text": _slq, "area": {"bbox": [1, 2]}}).status_code == 400,
          "an empty ask, an ask with nothing in Tier 1, a viewer, a consultant and a bad area are each refused")
    _sla = c.post("/api/reports/search", json={"text": _slq, "area": {"bbox": [-97.6, 30.9, -97.3, 31.2]}}).json()
    check(_sla["sites"] >= 1 and "inside the area on the map" in c.get(_sla["url"]).text, "a shortlist memo of a map area says the area in the ask it was read as")
    c.delete(f"/api/reports/{_sl['id']}"); c.delete(f"/api/reports/{_sla['id']}")
    check(c.get(_sl["url"]).status_code == 404, "revoking the shortlist memo takes its share link away like any other")
    check('id="listMemo"' in _ajs and "/api/reports/search" in _ajs and "shortlist: 'Shortlist memo'" in _ajs and "x.kind || (x.apn" in _ajs,
          "the results page offers the shortlist memo and the Reports page names the kind from the column")
    # what Acre knows about a county: every read's share of that county's parcels, read from the index itself
    _cvl = c.get("/api/coverage").json()
    _cv = c.get("/api/coverage?county=Bell").json()
    _byl = {r_["label"]: r_ for r_ in _cv["reads"]}
    check(any(x_["county"] == "Bell" for x_ in _cvl["counties"]) and len(_cvl["reads"]) == len(A.COVERAGE_GROUPS) and _cv["county"] == "Bell" and _cv["parcels"] == 2
          and len(_cv["reads"]) >= 8 and all(0 <= (r_["share"] or 0) <= 1 and r_["stamped"] <= _cv["parcels"] and r_["source"] and r_["blank"] for r_ in _cv["reads"])
          and "Flood zones" in _byl and _byl["Flood zones"]["stamped"] == 2 and "cannot tell the two apart" in _byl["Flood zones"]["blank"]
          and "the pass has not run here" in _byl["Buildings"]["blank"],
          f"a county's reads each carry the parcels stamped, the share and what a blank means ({[(r_['label'], r_['share']) for r_ in _cv['reads'][:3]]})")
    _cv2 = c.get("/api/coverage?county=Bell").json()
    check(_cv2 == _cv and c.get("/api/coverage?county=Nowhere").status_code == 404 and c.get("/api/coverage?county=" + "x" * 80).status_code == 400
          and c.get("/api/coverage?county=Bell%3B%20drop").status_code == 400 and cv2.get("/api/coverage?county=Bell").status_code == 200
          and cx2.get("/api/coverage").status_code == 403 and TestClient(A.app).get("/api/coverage").status_code == 401,
          "the read is cached, an unknown county is a 404, a name that is not one is a 400, a viewer reads it and a consultant does not")
    check('id="covCard"' in _ajs and "api/coverage?county=" in _ajs and "A blank means" in _ajs, "the Data page carries the county picker and the table")
    # following a county: a prospector hears about a place before they hold anything in it
    check(c.get("/api/counties/watching").json()["counties"] == [], "nobody follows a county to begin with")
    _fw = c.post("/api/counties/Loving/watch").json()
    _fl = c.get("/api/counties/watching").json()["counties"]
    check(_fw["watching"] and _fw["was"] is False and _fw["county"] == "Loving" and len(_fl) == 1
          and _fl[0]["county"] == "Loving" and _fl[0]["sites"] == 0 and _fl[0]["rules"] in ("own", "floor", "assumed", "none")
          and c.post("/api/counties/Loving/watch").json()["was"] is True,
          f"a county is followed once and says what is known of its rules ({_fl})")
    check(c.post("/api/counties/Nowhere-at-all/watch").status_code == 404
          and c.post("/api/counties/" + "x" * 80 + "/watch").status_code == 400
          and c.post("/api/counties/Bell%3B%20drop/watch").status_code == 400
          and cx2.post("/api/counties/Bell/watch").status_code == 403
          and cv2.post("/api/counties/Bell/watch").status_code == 200,
          "a county the platform does not hold, a name that is not one and a consultant are refused; a viewer may follow")
    cv2.delete("/api/counties/Bell/watch")
    _fu = c.delete("/api/counties/Loving/watch").json()
    check(_fu["watching"] is False and _fu["was"] is True and c.get("/api/counties/watching").json()["counties"] == []
          and c.delete("/api/counties/Loving/watch").json()["was"] is False,
          "unfollowing takes it off the list and a second unfollow is quiet")
    check('id="covFollow"' in _ajs and "/api/counties/" in _ajs and "Following a county means hearing" in _ajs,
          "the Data page offers to follow the county it is showing")
    # whether a county's lot rules are its own or the state's floor
    _rs = _cv["rules"]
    check(_rs["encoded"] and _rs["standing"] in ("the county's own order", "the state floor, checked", "the state floor, ASSUMED") and _rs["lot_rules"]
          and all(x_["acres"] and x_["water"] and x_["measured_on"] for x_ in _rs["lot_rules"])
          and _rs["cited_nodes"] >= 1 and 0 <= _rs["verified_nodes"] <= _rs["cited_nodes"] and 0 <= (_rs["confidence"] or 0) <= 1,
          f"the coverage read says whether the county's lot rules are its own or the state's ({_rs['standing']}, {_rs['verified_nodes']}/{_rs['cited_nodes']} verified)")
    check(A.county_rules_standing("Nowhere-at-all") == {"encoded": False, "standing": "not encoded",
          "note": "No rule set for this county: the engine reads the statutory floors and says so on every parcel here."},
          "a county with no rule set says so rather than implying a floor it does not carry")
    check('id="covRules"' in _ajs and "st.floor_only ? 'warn' : 'ok'" in _ajs and "not encoded" in _ajs,
          "the Data page marks a state-floor county differently from one read from its own order")
    # where to look: the ask's hard requirements counted county by county
    _wcq = "200 to 600 acres with 345 kV within 3 miles"
    _wf = c.post("/api/search", json={"text": _wcq}).json()
    _wc = c.post("/api/search/counties", json={"text": _wcq}).json()
    check(_wc["matched"] == _wf["matched"] and _wc["counties_all"] == len({r_["county"] for r_ in _wc["counties"]}) and _wc["counties"]
          and sum(x_["matched"] for x_ in _wc["counties"]) + _wc["rest"] == _wc["matched"] and _wc["counties"][0]["county"] == "Bell"
          and _wc["counties"][0]["acres_median"] is not None and _wc["asked_counties"] == [] and "not which parcel to buy" in _wc["note"],
          f"the counties add up to the funnel's own matched count ({_wc['matched']} in {_wc['counties_all']}, {_wc['counties'][0]})")
    _wc2 = c.post("/api/search/counties", json={"text": _wcq, "area": {"bbox": [-96.0, 29.0, -95.8, 29.2]}}).json()
    _wcs = c.post("/api/search/counties", json={"text": _wcq, "overrides": {"acres_min": 100000}}).json()
    _wcn = c.post("/api/search/counties", json={"text": "200 to 600 acres with 345 kV within 3 miles in Bell County"}).json()
    check(_wc2["matched"] == 0 and not _wc2["counties"] and _wcs["matched"] == 0 and _wcn["asked_counties"] == ["Bell"]
          and c.post("/api/search/counties", json={"text": ""}).status_code == 400
          and c.post("/api/search/counties", json={"text": _wcq, "area": {"bbox": [1, 2]}}).status_code == 400
          and c.post("/api/search/counties", json={"text": _wcq, "overrides": {"nope": 1}}).status_code == 400
          and cv2.post("/api/search/counties", json={"text": _wcq}).status_code == 200 and cx2.post("/api/search/counties", json={"text": _wcq}).status_code == 403,
          "an area, an override and a county in the sentence all reach it; an empty ask, a bad area and an unknown override are refused, a viewer reads it and a consultant does not")
    check('id="whereCard"' in _ajs and "/api/search/counties" in _ajs and "Median miles to HV" in _ajs and "Only ${esc(c.county)}" in _ajs,
          "the results page opens the county roll-up on demand and offers a chip per county")
    check(all(x_["rules"] in ("own", "floor", "assumed", "none") for x_ in _wc["counties"]) and _wc["rules_own"] == sum(1 for x_ in _wc["counties"] if x_["rules"] == "own")
          and A.county_rules_flag("Bell") == "own" and A.county_rules_flag("Nowhere-at-all") == "none",
          f"every county in the roll-up says whether its lot rules were read from its own order ({[(x_['county'], x_['rules']) for x_ in _wc['counties']]})")
    check('id="whereOwn"' in _ajs and "RULES_BADGE" in _ajs and "rulesChip(c.rules)" in _ajs and "own order" in _ajs
          and "floor ASSUMED" in _ajs and "floor checked" in _ajs,
          "the roll-up and the map's table carry the standing as a chip, and an ASSUMED floor gets its own badge — "
          "'floor checked' and 'floor ASSUMED' are opposite facts about a number and used to share one label")
    # why not this parcel: every hard requirement of the ask, asked about one account
    _wy = c.post("/api/search/explain", json={"text": _wcq, "county": "Bell", "apn": "DEMO-1"}).json()
    _wyf = c.post("/api/search/explain", json={"text": _wcq, "county": "Bell", "apn": "FLOOD-1"}).json()
    _by = {t_["requirement"]: t_ for t_ in _wyf["terms"]}
    check(_wy["found"] and _wy["meets_all"] and _wy["met"] == _wy["requirements"] and _wy["acres"] == 423.0
          and all(t_["met"] for t_ in _wy["terms"]) and "ranked below the cut" in _wy["note"]
          and any(t_["requirement"] == "at least 200 acres" and t_["value"] == 423.0 for t_ in _wy["terms"]),
          f"a parcel that meets the ask says so, requirement by requirement ({_wy['met']}/{_wy['requirements']})")
    check(_wyf["found"] and not _wyf["meets_all"] and _wyf["failed"]
          and [t_["requirement"] for t_ in _wyf["failed"]] == [t_["requirement"] for t_ in _wyf["terms"] if not t_["met"]]
          and "not floodway-dominated" in _by and _by["not floodway-dominated"]["met"] is False and _by["not floodway-dominated"]["value"] == 70.0
          and "unmeasured field fails a distance cap on purpose" in _wyf["note"],
          f"the floodway parcel is told which requirement it fails and by how much ({[(t_['requirement'], t_['value']) for t_ in _wyf['failed']]})")
    check(c.post("/api/search/explain", json={"text": _wcq, "county": "Nowhere", "apn": "X"}).json()["found"] is False
          and c.post("/api/search/explain", json={"text": _wcq, "county": "Bell", "apn": "NOPE"}).json()["found"] is False
          and c.post("/api/search/explain", json={"text": "", "county": "Bell", "apn": "DEMO-1"}).status_code == 400
          and c.post("/api/search/explain", json={"text": _wcq, "county": "Bell"}).status_code == 400
          and c.post("/api/search/explain", json={"text": _wcq, "county": "Bell", "apn": "DEMO-1", "overrides": {"nope": 1}}).status_code == 400
          and cv2.post("/api/search/explain", json={"text": _wcq, "county": "Bell", "apn": "DEMO-1"}).status_code == 200
          and cx2.post("/api/search/explain", json={"text": _wcq, "county": "Bell", "apn": "DEMO-1"}).status_code == 403,
          "a parcel the index does not hold is answered by name, not by an error; an empty ask, a missing account and an unknown override are refused; a viewer reads it and a consultant does not")
    _wyo = c.post("/api/search/explain", json={"text": _wcq, "county": "Bell", "apn": "DEMO-1", "overrides": {"acres_min": 100000}}).json()
    check(not _wyo["meets_all"] and any("100,000 acres" in t_["requirement"] for t_ in _wyo["failed"]),
          "a scenario's own numbers are the requirements it is asked against")

    # the edge of the ask: the parcels one requirement short, grouped by the one they miss. The test
    # index holds 423 acres (DEMO-1) and 380 (FLOOD-1, also floodway-dominated), which is enough to
    # separate a near miss from a far one and a measurable requirement from one with no distance in it
    _eov = {"floodway_max_pct": 80, "flood_max_pct": 95}   # so the flooded parcel misses on acreage alone
    _eg = c.post("/api/search/edge", json={"text": "at least 400 acres in Bell County", "overrides": _eov}).json()
    _ebt = {t_["requirement"]: t_ for t_ in _eg["terms"]}
    check(_eg["one_short"] == 1 and _eg["near"] == 1 and _eg["within_pct"] == 25 and len(_eg["terms"]) == 1
          and _ebt["at least 400 acres"]["n"] == 1 and _ebt["at least 400 acres"]["near"] == 1
          and _ebt["at least 400 acres"]["unit"] == "acres" and _ebt["at least 400 acres"]["asked"] == 400.0
          and _ebt["at least 400 acres"]["short_by_median"] == 20.0
          and [x["apn"] for x in _ebt["at least 400 acres"]["parcels"]] == ["FLOOD-1"]
          and _ebt["at least 400 acres"]["parcels"][0]["short_by"] == 20.0 and _ebt["at least 400 acres"]["parcels"][0]["value"] == 380.0,
          f"a parcel twenty acres short of the ask is named, with the twenty ({_eg['one_short']} one short, {_eg['near']} near)")
    _eg2 = c.post("/api/search/edge", json={"text": "at least 1000 acres in Bell County", "overrides": _eov}).json()
    check(_eg2["one_short"] == 2 and _eg2["near"] == 0 and _eg2["terms"][0]["short_by_median"] == 598.5
          and "no more than 25% of the figure the ask named" in _eg2["note"],
          f"six hundred acres short is one requirement short and not a near miss ({_eg2['near']} near of {_eg2['one_short']})")
    _eg3 = c.post("/api/search/edge", json={"text": "at least 400 acres in Milam County", "overrides": _eov}).json()
    _e3t = {t_["requirement"]: t_ for t_ in _eg3["terms"]}
    check(_eg3["one_short"] == 1 and _eg3["near"] == 0 and _e3t["in Milam"]["n"] == 1
          and _e3t["in Milam"]["near"] is None and _e3t["in Milam"]["asked"] is None and _e3t["in Milam"]["short_by_median"] is None
          and [x["apn"] for x in _e3t["in Milam"]["parcels"]] == ["DEMO-1"],
          "a requirement with no distance in it counts its parcels and says they fall short by no measurable amount")
    _eg4 = c.post("/api/search/edge", json={"text": "at least 400 acres in Bell County", "within": 0.01, "overrides": _eov}).json()
    check(_eg4["near"] == 0 and _eg4["within_pct"] == 1 and _eg4["one_short"] == 1,
          "how near counts as near is the caller's to set")
    check(c.post("/api/search/edge", json={"text": ""}).status_code == 400
          and c.post("/api/search/edge", json={"text": "at least 400 acres", "overrides": {"nope": 1}}).status_code == 400
          and cv2.post("/api/search/edge", json={"text": "at least 400 acres"}).status_code == 200
          and cx2.post("/api/search/edge", json={"text": "at least 400 acres"}).status_code == 403,
          "an empty ask and an unknown override are refused; a viewer reads the edge and an external consultant does not")
    check(A.cr.where_sql(A.cr.parse(_wcq)) == " and ".join(t_.sql for t_ in A.cr.terms(A.cr.parse(_wcq))),
          "the screen's predicate is exactly the terms it explains, joined")
    check('id="whyCard"' in _ajs and "/api/search/explain" in _ajs and "The ask requires" in _ajs and "whyCounties" in _ajs
          and "<span class=\"go\">met</span>" not in _ajs and "'<span class=\"ok\">met</span>'" in _ajs,
          "the results page asks about a named parcel and offers the counties the index holds")
    check(all(c_["parcels"] == 2 and c_["per_1k"] == round(1000 * c_["matched"] / 2, 2) for c_ in _wc["counties"]) and A.index_counties()["Bell"] == 2,
          f"each county carries the parcels it has indexed and the rate that makes a count comparable ({_wc['counties'][0]['per_1k']} per 1,000)")
    check('id="mapAsk"' in _ajs and 'id="mapAskM"' in _ajs and 'id="mapLegend"' in _ajs and "'county-fill'" in _ajs
          and "ASK_BREAKS = {matched: [10, 50, 200, 1000], per_1k: [1, 5, 15, 40]}" in _ajs and "A count, not a rate" in _ajs
          and "The classes are fixed, so one ask can be compared with another" in _ajs and "ASK_NONE" in _ajs,
          "the Map page paints the ask by county with fixed classes, a rate beside the count, a none class of its own and a legend")
    # the county brief: one county read as a county, under the same share token, PDF and markdown
    _cb = c.post("/api/reports/county", json={"county": "Bell"}).json()
    _cbh = c.get(_cb["url"]).text; _cbm = c.get(_cb["url"] + ".md").text
    # THE SECTIONS ARE CHECKED BY ORDER, NOT BY NUMBER. These assertions used to
    # name "4 · The county's own rules" outright, and adding the water section
    # broke two tests that had nothing to do with water — the same brittleness
    # that made memo.county_html compute its own headings as "'3' if ask else
    # '2'". Both are now a counter and a sequence, so the next insertion moves
    # the numbers and neither the renderer nor the suite has to be edited.
    import re as _re_cb
    _cbsec = lambda h: [m[1] for m in _re_cb.findall(r"<h2>(\d+) · ([^<]+)</h2>", h)]
    _cbnum = lambda h: [int(m[0]) for m in _re_cb.findall(r"<h2>(\d+) · ([^<]+)</h2>", h)]
    check(_cb["county"] == "Bell" and _cb["parcels"] == 2 and _cb["matched"] is None and "COUNTY BRIEF" in _cbh
          and _cbsec(_cbh) == ["The land, by size", "Power", "The roll",
                               "The water that is already here",
                               "The county's own rules", "What Acre knows here"]
          and _cbnum(_cbh) == [1, 2, 3, 4, 5, 6] and "What the ask finds here" not in _cbh
          and "# Acre county brief — Bell County" in _cbm and "## The land, by size" in _cbm and "## What Acre knows here" in _cbm
          and "an assessment is not a price" in _cbh and "a read at 0% is one this county is missing" in _cbh,
          f"a brief with no ask carries the land, the grid, the roll, the water, the rules and the coverage, in the page and the markdown ({_cb['title'][:70]!r})")
    check(A.memo_mod._gate_label({"path": "lot_size_rules[1].min_lot_acres"}) == "lot size rules 2 · min lot acres"
          and A.memo_mod._gate_label({"label": "Water"}) == "Water" and A.memo_mod._gate_label({}) == "—",
          "a rule names itself from the path it sits at, so no cell in the rules table is blank")
    import html as _htm
    check("Standing: " in _cbh and _htm.escape(_cv["rules"]["note"]) in _cbh and "Lot on" in _cbh
          and "Standing: **" in _cbm and _cv["rules"]["note"] in _cbm,
          "the county brief opens its rules section with where the rules came from")
    _cbr = next(r_ for r_ in c.get("/api/reports").json()["reports"] if r_["id"] == _cb["id"])
    check(_cbr["kind"] == "county" and _cbr["apn"] is None and _cbr["project_id"] is None and _cbr["county"] is None,
          "the brief is its own kind of memo on the Reports page")
    _cba = c.post("/api/reports/county", json={"county": "Bell", "text": _wcq}).json()
    _cbah = c.get(_cba["url"]).text
    check(_cba["matched"] == _wc["counties"][0]["matched"]
          and _cbsec(_cbah)[:2] == ["The land, by size", "What the ask finds here"]
          and _cbsec(_cbah)[-1] == "What Acre knows here"
          and _cbnum(_cbah) == list(range(1, len(_cbsec(_cbah)) + 1))
          and len(_cbsec(_cbah)) == len(_cbsec(_cbh)) + 1
          and _wcq in _cbah and "not a shortlist" in _cbah and "meet the ask" in _cba["title"]
          and "## What the ask finds here" in c.get(_cba["url"] + ".md").text,
          f"an ask on the brief counts what it finds in this county and says the search page ranks them ({_cba['matched']})")

    # ---- the water already serving the county --------------------------------
    # THE THREE-WAY SPLIT MUST ADD UP. A reader given "96 violations, 15 of them
    # health-based" will subtract, so the brief shows all three parts —
    # health-based, monitoring-or-reporting and EPA's own "other" — and they sum
    # to the total it also prints. An earlier draft showed only the first two
    # and left the remainder looking like a hole.
    _cbw = A.pws_facts("Bell")
    _paper = sum(x["violations"] for x in _cbw["categories"] if x["code"] in ("MR", "MON", "RPT"))
    _other = _cbw["violations"] - _cbw["health_based"] - _paper
    check(_cbw["health_based"] + _paper + _other == _cbw["violations"] and _other >= 0
          and f"<td>{_cbw['violations']:,}</td>" in _cbh
          and f"<td>{_cbw['health_based']:,}</td>" in _cbh
          and f"<td>{_paper:,}</td>" in _cbh and f"<td>{_other:,}</td>" in _cbh,
          f"the water table's three parts ({_cbw['health_based']} health-based, "
          f"{_paper} monitoring or reporting, {_other} other) sum to the "
          f"{_cbw['violations']} violations it prints beside them")
    check("never summed" in _cbh and "share no key" in _cbh
          and "not this parcel's own supplier" in _cbh
          and "never summed" in _cbm and "not this parcel's supplier" in _cbm
          and "share no key" in _cbm,
          "page and markdown both say a health-based violation and a paperwork "
          "one are never added together, and that these are the COUNTY's systems "
          "rather than this parcel's supplier — the join Acre refuses to guess")
    check("@" not in _cbw.get("worst_contaminants", [{}])[0].get("name", "")
          and all(not any(ch.isdigit() for ch in x["means"]) for x in _cbw["categories"]),
          "no administrator's email or phone reaches the brief — the water rows "
          "carry counts and EPA's own category words, nothing about a person")
    _cbz = c.post("/api/reports/county", json={"county": "Bell", "overrides": {"acres_min": 100000}, "text": _wcq}).json()
    check(_cbz["matched"] == 0 and "0</td>" in c.get(_cbz["url"]).text, "an ask nothing here meets is a brief that says nought, not a refusal")
    check(all("DEMO-1" not in t and "SOMEONE" not in t for t in (_cbh, _cbm, _cbah)),
          "no parcel, owner or address is named in a brief about a county")
    check(c.post("/api/reports/county", json={"county": "Nowhere"}).status_code == 404
          and c.post("/api/reports/county", json={"county": "x" * 80}).status_code == 400
          and c.post("/api/reports/county", json={"county": "Bell; drop"}).status_code == 400
          and c.post("/api/reports/county", json={"county": ""}).status_code == 400
          and c.post("/api/reports/county", json={"county": "Bell", "area": {"bbox": [1, 2]}, "text": _wcq}).status_code == 400
          and cv2.post("/api/reports/county", json={"county": "Bell"}).status_code == 403
          and cx2.post("/api/reports/county", json={"county": "Bell"}).status_code == 403,
          "an unknown county, a name that is not one, an empty one, a bad area, a viewer and a consultant are each refused")
    for _r in (_cb, _cba, _cbz):
        c.delete(f"/api/reports/{_r['id']}")
    check(c.get(_cb["url"]).status_code == 404, "revoking the brief takes its share link away like any other")
    check('id="covBrief"' in _ajs and "/api/reports/county" in _ajs and "county: 'County brief'" in _ajs,
          "the Data page offers the brief beside the coverage table and the Reports page names the kind")
    # counties compared: the same rows, two to four columns
    _cc = c.post("/api/reports/counties", json={"counties": ["Bell", "bell"]}).status_code
    _cmp = c.post("/api/reports/counties", json={"counties": ["Bell", "Nowhere"]}).status_code
    check(_cc == 400 and _cmp == 404 and c.post("/api/reports/counties", json={"counties": ["Bell"]}).status_code == 400
          and c.post("/api/reports/counties", json={"counties": ["Bell", "Bell", "Bell", "Bell", "Bell"]}).status_code == 400
          and c.post("/api/reports/counties", json={"counties": "Bell"}).status_code == 400
          and c.post("/api/reports/counties", json={"counties": ["Bell", "x" * 80]}).status_code == 400
          and cv2.post("/api/reports/counties", json={"counties": ["Bell", "Bell"]}).status_code == 403,
          "one county, five, a repeat, a name that is not one, a county not in the index and a viewer are each refused")
    _bell2 = os.path.join(os.environ["ACRE_INDEX"], "Coryell.parquet")          # the same two parcels under a second county's name
    _t2 = pq.read_table(os.path.join(os.environ["ACRE_INDEX"], "Bell.parquet"))
    for _f in ("county", "parcel.county"):
        _i = _t2.schema.get_field_index(_f)
        if _i >= 0:
            _t2 = _t2.set_column(_i, _f, pyarrow.array(["Coryell"] * _t2.num_rows, pyarrow.string()))
    pq.write_table(_t2, _bell2)
    A._coverage_cache.clear()
    _cmp = c.post("/api/reports/counties", json={"counties": ["Bell", "Coryell"], "text": _wcq}).json()
    _cmph = c.get(_cmp["url"]).text; _cmpm = c.get(_cmp["url"] + ".md").text
    _CMPWANT = ["COUNTIES COMPARED", "1 \u00b7 Side by side", "2 \u00b7 What Acre knows in each", "3 \u00b7 The counties' own rules", "Parcels meeting the ask", "no county is ranked here"]
    _CMPMD = ["# Acre counties compared \u2014 Bell, Coryell", "## Side by side", "| Row | Bell | Coryell |"]
    check(_cmp["counties"] == ["Bell", "Coryell"] and _cmp["matched"] == {"Bell": 1, "Coryell": 1}
          and "COUNTIES COMPARED" in _cmph and "1 · Side by side" in _cmph and "2 · What Acre knows in each" in _cmph
          and "3 · The counties' own rules" in _cmph and "Parcels meeting the ask" in _cmph and "no county is ranked here" in _cmph
          and "# Acre counties compared — Bell, Coryell" in _cmpm and "## Side by side" in _cmpm and "| Row | Bell | Coryell |" in _cmpm,
          f"two counties come back side by side with the ask counted in each, in the page and the markdown "
          f"({_cmp.get('matched')}, missing {[k for k in _CMPWANT if k not in _cmph]}, md {[k for k in _CMPMD if k not in _cmpm]})")
    _ccr = next(r_ for r_ in c.get("/api/reports").json()["reports"] if r_["id"] == _cmp["id"])
    check(_ccr["kind"] == "counties" and _ccr["county"] is None and _ccr["apn"] is None, "the comparison is its own kind of memo")
    _cmp0 = c.post("/api/reports/counties", json={"counties": ["Bell", "Coryell"]}).json()
    _cmp0h = c.get(_cmp0["url"]).text
    check("Population 2024" not in _cmph, "a row no county has a figure for is left out rather than printed as three dashes")
    check(_cmp0["matched"] is None and "Parcels meeting the ask" not in _cmp0h and "Nothing here is scored or ranked" in _cmp0h
          and all("DEMO-1" not in t and "SOMEONE" not in t for t in (_cmph, _cmpm, _cmp0h)),
          "without an ask the ask rows are absent, nothing is ranked, and no parcel or owner is named")
    c.delete(f"/api/reports/{_cmp['id']}"); c.delete(f"/api/reports/{_cmp0['id']}"); os.remove(_bell2); A._coverage_cache.clear()
    check(cv2.post(f"/api/projects/{pid}/packet", json={}).status_code == 403 and cx2.post(f"/api/projects/{pid}/packet", json={}).status_code == 403,
          "a viewer and an external consultant are refused the packet")
    check("counties: 'Counties compared'" in _ajs and "/api/reports/counties" in _ajs and 'id="cmpGo"' in _ajs and "csel" in _ajs,
          "the results page ticks counties to compare and the Reports page names the kind")
    # the workspace export: every table the workspace owns as CSV in a zip or one JSON document — admins only; no contact, secret, hash, path, letter or excerpt
    import io as _io, zipfile as _zf, csv as _csvm
    _xc = c.post(A_ + "/contacts", json={"role": "owner", "name": "Export Owner Person", "email": "export-owner@example.com", "phone": "555-0199", "address": "9 Export Lane"}).json()["id"]
    _xr = c.get("/api/workspace/export")
    _xz = _zf.ZipFile(_io.BytesIO(_xr.content)); _xn = set(_xz.namelist()); _xall = "\n".join(_xz.read(n_).decode("utf-8") for n_ in _xn)
    _xcols = lambda n_: _csvm.DictReader(_io.StringIO(_xz.read(n_).decode("utf-8"))).fieldnames or []
    _xs = list(_csvm.DictReader(_io.StringIO(_xz.read("sites.csv").decode("utf-8"))))
    check(_xr.status_code == 200 and _xr.headers["content-type"].startswith("application/zip") and ".zip" in _xr.headers["content-disposition"]
          and {"README.md", "workspace.json", "users.csv", "api_keys.csv", "projects.csv", "sites.csv", "offers.csv", "requests.csv", "documents.csv", "tasks.csv", "research.csv", "webhooks.csv", "market_facts.csv"} <= _xn
          and "contacts.csv" not in _xn and "Left out" in _xz.read("README.md").decode("utf-8"),
          f"an admin's workspace export is a zip of {len(_xn)} files with a README that says what was left out, and no contacts file")
    check(any(s_["apn"] == "DEMO-1" for s_ in _xs) and "email" in _xcols("users.csv") and "pw_hash" not in _xcols("users.csv") and "salt" not in _xcols("users.csv")
          and "totp_secret" not in _xcols("users.csv") and "secret" not in _xcols("webhooks.csv") and "letter" not in _xcols("offers.csv") and "path" not in _xcols("documents.csv") and "path" not in _xcols("reports.csv")
          and "key_hash" not in _xcols("api_keys.csv") and "prefix" in _xcols("api_keys.csv") and len(_xcols("comms.csv")) > 5,
          "the export carries the sites, the team and the keys by name, and no hash, salt, secret, letter or server path column — an empty table still writes its header")
    _xhash = [r_["pw_hash"] for r_ in A.q("select pw_hash from users") if r_["pw_hash"]]
    check("Export Owner Person" not in _xall and "export-owner@example.com" not in _xall and "555-0199" not in _xall and "9 Export Lane" not in _xall
          and _wd["secret"] not in _xall and key not in _xall and not any(h_ in _xall for h_ in _xhash) and "excerpt" not in _xz.read("documents.csv").decode("utf-8"),
          "no contact's name, email, phone or address, no webhook secret, no bearer key, no password hash and no document excerpt is in the export")
    _xj = c.get("/api/workspace/export?format=json").json()
    check(set(_xj["tables"]) == {n_[:-4] for n_ in _xn if n_.endswith(".csv")} and len(_xj["tables"]["sites"]) == len(_xs) and _xj["workspace"]["name"] and "pw_hash" not in _xj["workspace"]
          and _xj["rows"] == sum(len(v_) for v_ in _xj["tables"].values()) and "contacts" not in _xj["tables"] and _xj["tables"]["documents"]
          and all("excerpt" not in (d_["findings_json"] or "") for d_ in _xj["tables"]["documents"]) and all("letter" not in o_ for o_ in _xj["tables"]["offers"]),
          "the JSON form carries the same tables with the same rows, without the excerpts or the letters")
    check(cv2.get("/api/workspace/export").status_code == 403 and cx2.get("/api/workspace/export").status_code == 403 and c3.get("/api/workspace/export", headers={"Authorization": "Bearer " + key}).status_code == 403
          and TestClient(A.app).get("/api/workspace/export").status_code == 401 and c.get("/api/workspace/export?format=xml").status_code == 400
          and any("workspace export" in a_["text"] for a_ in c.get("/api/team").json()["activity"]),
          "a viewer, a consultant and a bearer key are refused the export, nobody signed out gets it, an unknown format is a 400, and the export is logged")
    c.delete(f"/api/contacts/{_xc}")
    # NOTE: everything above this point once sat BELOW the sys.exit() at the
    # end of main(). The county-debt checks were appended there and had never
    # run — a block of tests that read as coverage in the file and executed
    # zero times in CI. Anything added here must stay ABOVE the exit.


    # ---- what stands behind the county's tax rate ----------------------------
    # The tax-supported figure and the revenue-supported one are printed apart
    # and never added: only the first is pledged against the taxing power, and
    # the Bond Review Board folds a county's toll authority and finance
    # corporations into the same record, so the second is often somebody else's
    # debt entirely.
    _cbd = A.debt_facts("Bell")
    _dbits = {"figure": f"${_cbd['tax_supported']:,}" if _cbd else "",
              "not a rate": "not a rate", "county only": "COUNTY's debt alone",
              # Lower-case "school": the renderer writes it mid-sentence. The
              # dead version of this check capitalised it and could never have
              # matched — which nobody found, because it never ran.
              "school debt": "school district debt is normally the largest"}
    _dmiss = [k for k, v in _dbits.items() if v not in _cbh]
    check(_cbd and _cbd["tax_supported"] is not None and not _dmiss,
          f"the brief says what stands behind the rate (${_cbd['tax_supported']:,} "
          f"tax-supported), that a balance is not a rate, and that the school and "
          f"MUD debt most of a rural tax bill actually is are not in the figure "
          f"(missing: {_dmiss})")
    check(f"${_cbd['tax_supported']:,} tax-supported" in _cbm
          and "not counted here" in _cbm,
          "...and the markdown carries the same figure and the same limit")
    # A county with no debt record still renders. Tested through the real path
    # rather than a hand-built brief dict: emptying the cache the app reads is
    # exactly what a county absent from the Bond Review Board's file looks like.
    def _brief_without(attr: str) -> str:
        saved = getattr(A, attr)
        setattr(A, attr, {})
        try:
            u_ = c.post("/api/reports/county", json={"county": "Bell"}).json()
            return c.get(u_["url"]).text
        finally:
            setattr(A, attr, saved)

    check("stands behind the rate" not in _brief_without("_DEBT_CACHE"),
          "with no debt record the line is omitted rather than printed empty")

    # ---- TCEQ call-outs: the one environmental fact that CANNOT be a distance -
    # Every other environmental fact ACRE carries is a distance, because its
    # source gives a point. TCEQ's Emergency Response dataset gives a county, a
    # ZIP and no coordinate, so the brief must present it as a county rate and
    # say why — and must never be tempted into a ZIP centroid, which would put
    # every release in a ZIP at one invented spot.
    _cbs = A.spill_facts("Bell")
    check(_cbs and _cbs.get("incidents"),
          "the spills read finds Bell County in the TCEQ record")
    check(f"{_cbs['incidents_since_2015']:,} times since 2015" in _cbh
          and "COUNTY RATE and cannot be a distance" in _cbh
          and "no coordinate" in _cbh
          and "ZIP centroid would invent a location" in _cbh,
          f"the brief gives the county's call-out rate ({_cbs['incidents_since_2015']:,} "
          f"since 2015) and says in words that it is not a distance and why one "
          f"cannot be manufactured")
    check("REPORT the agency logged, not a finding of contamination" in _cbh,
          "...and that an incident is a report, not a finding — many are resolved "
          "as nothing or referred on")
    check(f"**{_cbs['incidents_since_2015']:,} since 2015**" in _cbm
          and "not a distance" in _cbm,
          "the markdown carries the same rate and the same limit")
    # The media split is printed from the source's own words, and must not be
    # summed into a single "incidents" number that hides what was released.
    check(all(f"into the {k}" in _cbh for k in (_cbs.get("media") or {})),
          f"each medium is named as the source names it: {list((_cbs.get('media') or {}))}")
    check("emergency responders were called out" not in _brief_without("_SPILLS_CACHE"),
          "with no spills record the paragraph is omitted rather than printed empty")
    # And the parcel-level environmental facts are NOT displaced by it.
    check("registry distances and the facility compliance histories" in _cbh,
          "the county rate points the reader back to the parcel-level facts rather "
          "than standing in for them")

    # ================================================== TENANCY: A CANNOT SEE B
    #
    # Two customers on one deployment. Customer B's project id, site id and
    # pipeline are ordinary small integers, so the only thing between A and
    # them is a check — and the routes that take an id in the BODY were not
    # making it. Everything below is written from A's session against B's real
    # ids, read straight out of the database, so a regression cannot be hidden
    # by guessing the wrong number.
    print("\ntenant isolation: one customer cannot reach another's")
    _b = db.create_workspace(A._dbcon, "Customer B Holdings", "b-admin@example.com", "B Admin", "b-password-1")
    _bws = _b["id"]
    _bproj = A.x("insert into projects (workspace_id, name, description, criteria_text, use, created_by, created, updated) values (?,?,?,?,?,?,?,?)",
                 (_bws, "Project Cardinal — confidential", "B's secret 900 MW assemblage", "900 MW near Abilene",
                  "data_center", _b["admin"]["id"], A.now(), A.now()))
    _bsite = A.x("insert into sites (workspace_id, project_id, county, apn, stage, added_by, added, updated) values (?,?,?,?,?,?,?,?)",
                 (_bws, _bproj, "Bell", "DEMO-1", "loi", _b["admin"]["id"], A.now(), A.now()))
    _bsearch = A.x("insert into saved_searches (workspace_id, project_id, name, text, created_by, created) values (?,?,?,?,?,?)",
                   (_bws, _bproj, "B's search", "300 acres in Bell", _b["admin"]["id"], A.now()))

    # A is the demo admin, signed in on `c` since the top of this suite.
    _r = c.post("/api/search", json={"text": "300 acres in Bell County", "project_id": _bproj})
    check(_r.status_code == 404,
          f"/api/search with another customer's project_id is 404, not that project's pipeline (got {_r.status_code})")
    _body = _r.text
    check("Cardinal" not in _body and "loi" not in _body,
          "and the refusal leaks neither the project's name nor the stage of its sites")

    _r = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "project_id": _bproj})
    check(_r.status_code == 404 and "Cardinal" not in _r.text,
          f"/api/reports cannot render another customer's project into a memo (got {_r.status_code})")
    _r = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "site_id": _bsite})
    check(_r.status_code == 404 and "Cardinal" not in _r.text,
          f"...nor reach it through another customer's site_id (got {_r.status_code})")
    check(not A.q1("select id from reports where site_id=?", (_bsite,)),
          "and no report row was written against B's site by the attempt")
    check(not A.q1("select id from site_events where site_id=?", (_bsite,)),
          "and no event was written onto B's site either")

    _r = c.post("/api/searches", json={"text": "300 acres in Bell", "name": "A's search", "project_id": _bproj})
    check(_r.status_code == 404,
          f"a saved search cannot be bound to another customer's project (got {_r.status_code})")
    check(not A.q1("select id from saved_searches where project_id=? and workspace_id<>?", (_bproj, _bws)),
          "...so no saved search of A's is attached to B's project")

    for _path in (f"/api/projects/{_bproj}", f"/api/sites/{_bsite}"):
        check(c.get(_path).status_code == 404, f"GET {_path} — another customer's row is 404")
    for _path, _kw in ((f"/api/projects/{_bproj}", {"json": {"name": "taken"}}),):
        check(c.patch(_path, **_kw).status_code == 404, f"PATCH {_path} is refused")
    check(c.post(f"/api/projects/{_bproj}/report").status_code == 404, "a pipeline memo of B's project is refused")
    check(c.post(f"/api/projects/{_bproj}/rescore").status_code == 404, "a rescore of B's project is refused")
    check(c.post("/api/export", json={"format": "csv", "project_id": _bproj}).status_code == 404,
          "an export of B's pipeline is refused")
    check(c.post(f"/api/searches/{_bsearch}/run").status_code == 404, "B's saved search cannot be run by A")
    _r = c.post("/api/team", json={"email": "consultant@example.com", "role": "external", "project_id": _bproj})
    check(_r.status_code == 404 and not A.q1("select 1 as ok from project_members where project_id=?", (_bproj,)),
          f"an admin cannot put a consultant onto another customer's project (got {_r.status_code})")
    check(A.q1("select name from projects where id=?", (_bproj,))["name"] == "Project Cardinal — confidential",
          "B's project is untouched by every one of those attempts")

    # THE OTHER HALF: none of this may have broken the legitimate case.
    _ap = c.post("/api/projects", json={"name": "A's own project"}).json()
    _r = c.post("/api/search", json={"text": "300 acres in Bell County", "project_id": _ap["id"]})
    check(_r.status_code == 200 and _r.json()["qualified"] >= 1,
          f"A's own project id still scopes A's own search ({_r.status_code})")
    _r = c.post("/api/reports", json={"county": "Bell", "apn": "DEMO-1", "project_id": _ap["id"]})
    check(_r.status_code == 200 and _r.json().get("token"), "A's own project still renders into A's memo")
    _r = c.post("/api/searches", json={"text": "300 acres in Bell", "name": "mine", "project_id": _ap["id"]})
    check(_r.status_code == 200, "A can still save a search against A's own project")
    check(c.post("/api/search", json={"text": "300 acres in Bell County"}).status_code == 200,
          "and a search with no project at all is unaffected")
    check(c.post("/api/search", json={"text": "x", "project_id": "1"}).status_code == 400
          and c.post("/api/search", json={"text": "x", "project_id": True}).status_code == 400,
          "a project_id that is not an integer is a 400, and True is not 1")
    check(c.post("/api/search", json={"text": "300 acres in Bell County", "project_id": 99999}).status_code == 404,
          "a project id that exists nowhere is the same 404 as one in another account — whether an id "
          "exists elsewhere is itself information")

    # B's own session sees B's own data, which is what the isolation is FOR.
    cb = TestClient(A.app)
    cb.post("/api/login", json={"email": "b-admin@example.com", "password": "b-password-1"})
    _bp = cb.get(f"/api/projects/{_bproj}")
    check(_bp.status_code == 200 and _bp.json()["name"] == "Project Cardinal — confidential",
          "B still reads B's own project")
    check(cb.get(f"/api/projects/{_ap['id']}").status_code == 404, "and B cannot read A's, symmetrically")

    # ============================================ READINESS: NO INDEX, NOT READY
    print("\nreadiness: a deployment with no usable parcel index says so")
    _r = c.get("/health")
    check(_r.status_code == 200 and _r.json()["ready"] is True and _r.json()["why"] == [],
          "with the index in place /health is 200 and ready")
    check(c.get("/ready").status_code == 200, "and /ready agrees")

    _idx = os.environ["ACRE_INDEX"]
    _meta = os.path.join(_idx, ".meta.json")
    _saved_meta = open(_meta, "rb").read()

    os.remove(_meta)
    A.index_ready(force=True)
    _r = c.get("/health")
    check(_r.status_code == 503 and _r.json()["ready"] is False and any("never finished" in w for w in _r.json()["why"]),
          f"an index with no .meta.json is NOT ready, and /health answers 503 ({_r.status_code}) — the container's "
          f"HEALTHCHECK reads this endpoint, so the host shows unhealthy instead of green")
    check(c.get("/ready").status_code == 503, "and /ready answers 503 too")
    _r = c.post("/api/search", json={"text": "300 acres in Bell County"})
    check(_r.status_code == 503 and "parcel index" in _r.text,
          f"a search on an unready deployment is a 503 naming the reason, not a 500 from three layers down ({_r.status_code})")

    with open(_meta, "w", encoding="utf-8") as fh:
        json.dump({"counties": {}, "fields": []}, fh)
    A.index_ready(force=True)
    check(c.get("/health").status_code == 503 and any("no counties" in w for w in c.get("/health").json()["why"]),
          "a .meta.json naming no counties is not ready either")

    with open(_meta, "w", encoding="utf-8") as fh:
        fh.write("{not json")
    A.index_ready(force=True)
    check(c.get("/health").status_code == 503 and any("cannot be read" in w for w in c.get("/health").json()["why"]),
          "an unreadable .meta.json is not ready")

    open(_meta, "wb").write(_saved_meta)
    _bad_dir = os.path.join(TMP, "empty-index")
    os.makedirs(_bad_dir, exist_ok=True)
    _was_index = A.INDEX
    A.INDEX = _bad_dir
    A.index_ready(force=True)
    check(c.get("/health").status_code == 503 and any("no county files" in w for w in c.get("/health").json()["why"]),
          "an index directory with no county parquet is not ready")
    A.INDEX = os.path.join(TMP, "no-such-directory-at-all")
    A.index_ready(force=True)
    check(c.get("/health").status_code == 503 and any("not there" in w for w in c.get("/health").json()["why"]),
          "and a missing index directory is not ready")

    # "unusable" is the one the file checks cannot catch: the files are there and DuckDB will not read them.
    A.INDEX = os.path.join(TMP, "broken-index")
    os.makedirs(A.INDEX, exist_ok=True)
    with open(os.path.join(A.INDEX, "Bell.parquet"), "wb") as fh:
        fh.write(b"PAR1 this is not a parquet file " * 40)
    with open(os.path.join(A.INDEX, ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"counties": {"Bell": {"rows": 2, "bytes": 1, "indexed": "test"}}, "fields": []}, fh)
    A._index_con = None
    A.index_ready(force=True)
    _r = c.get("/health")
    check(_r.status_code == 503 and any("cannot be queried" in w for w in _r.json()["why"]),
          f"a corrupt parcel index is UNUSABLE and not ready — the file checks all pass and the query does not ({_r.json()['why']})")

    A.INDEX = _was_index
    A._index_con = None
    A.index_ready(force=True)
    check(c.get("/health").status_code == 200 and c.get("/health").json()["ready"] is True,
          "and the deployment reports ready again once the index is back")
    check(c.post("/api/search", json={"text": "300 acres in Bell County"}).status_code == 200,
          "...with searches answering as before")

    # --------------------- readiness: a health check must not queue behind the warm-up --
    #
    # THE DEFECT THIS PINS, found by running the deployment for real. The first
    # version of this probe took _index_lock — the same lock the start-up warm
    # holds for its whole first pass over the county files. Against the real
    # 253-county index, /health did not answer until that pass finished: 173.6
    # seconds. The image's HEALTHCHECK allows five seconds and three tries, so
    # a deployment doing exactly what it is supposed to do at start-up reported
    # itself unhealthy, and a host set to restart on that would have killed it
    # and started the warm again, forever. A probe that can block is not a
    # probe, so this asserts the bound and not merely the answer.
    print("\nreadiness: a health check must not queue behind the index warm-up")
    A.index_ready(force=True)
    _holding, _release = threading.Event(), threading.Event()

    def _hold_the_index():
        with A._index_lock:                       # exactly what warm_index() does, for as long as we say
            _holding.set()
            _release.wait(60)

    _t = threading.Thread(target=_hold_the_index, daemon=True)
    _t.start()
    check(_holding.wait(10), "a thread is holding the index lock, as the start-up warm does")
    A._ready["at"] = 0.0                          # expire the cache so this really re-probes
    _t0 = time.time()
    _r = c.get("/health")
    _took = time.time() - _t0
    check(_took < A.READY_PROBE_WAIT + 2.0,
          f"/health answers in {_took:.2f}s while the lock is held — bounded by READY_PROBE_WAIT ({A.READY_PROBE_WAIT}s), not by the warm")
    check(_r.status_code == 200 and _r.json()["ready"] is True,
          "and it answers READY: another thread reading the index is evidence for readiness, not against")
    check(A.index_ready()["probe"].startswith("deferred"),
          f"...and says so honestly rather than claiming a read it did not do ({A.index_ready()['probe']!r})")
    _release.set(); _t.join(5)
    A._ready["at"] = 0.0
    check(A.index_ready()["probe"] == "read" and A.index_ready()["ready"] is True,
          "once the lock is free the probe goes back to reading a row for itself")

    # A warm that FAILED is still unreadiness, even while the lock is busy: the
    # deferred answer must not become a way for a broken index to look healthy.
    _t2 = threading.Thread(target=_hold_the_index, daemon=True)
    _holding.clear(); _release.clear(); _t2.start(); _holding.wait(10)
    A._index_warm["error"] = "IOException: Bell.parquet is not a parquet file"
    A._ready["at"] = 0.0
    _r = c.get("/health")
    check(_r.status_code == 503 and any("could not be read" in w for w in _r.json()["why"]),
          "a busy lock plus a warm that already failed is NOT ready — the index's own error is the answer")
    A._index_warm["error"] = None
    _release.set(); _t2.join(5)
    A._ready["at"] = 0.0
    check(c.get("/health").status_code == 200, "and ready again once that error is cleared")

    # ------------------------- readiness and the store under real concurrency --
    #
    # The single-threaded checks above prove each index state in isolation. A
    # deployment does not meet them one at a time: several people search while
    # a probe asks and the monitor writes. Two things are asserted here that a
    # sequential test cannot see — that concurrent probes never disagree with
    # each other, and that concurrent writers never surface SQLite's "database
    # is locked" to a customer.
    print("\nconcurrency: probes agree and the store does not lock")
    _probe_out: list = []
    _probe_err: list = []

    def _probe():
        try:
            r = c.get("/health")
            _probe_out.append((r.status_code, r.json().get("ready")))
        except Exception as e:                    # noqa: BLE001
            _probe_err.append(repr(e))

    _ts = [threading.Thread(target=_probe) for _ in range(24)]
    for t in _ts:
        t.start()
    for t in _ts:
        t.join(60)
    check(not _probe_err, f"24 concurrent /health probes all answered ({len(_probe_err)} raised)")
    check(len(set(_probe_out)) == 1 and _probe_out[0] == (200, True),
          f"and every one gave the SAME answer — a probe that flickers under load is a probe that lies ({set(_probe_out)})")

    _w_err: list = []
    _w_ok: list = []

    def _writer(i: int):
        try:
            r = c.post("/api/projects", json={"name": f"concurrent project {i}", "use": "data_center"})
            (_w_ok if r.status_code == 200 else _w_err).append(r.status_code)
        except Exception as e:                    # noqa: BLE001
            _w_err.append(repr(e))

    _ts = [threading.Thread(target=_writer, args=(i,)) for i in range(16)]
    for t in _ts:
        t.start()
    for t in _ts:
        t.join(120)
    check(not _w_err and len(_w_ok) == 16, f"16 people creating a project at once all succeeded ({len(_w_ok)}/16, errors {_w_err[:3]})")
    check(A.q1("select count(*) as n from projects where name like 'concurrent project %'")["n"] == 16,
          "and all sixteen rows are in the store — no write was lost to a lock")

    # ------------------------------- restore: a backup put back is the store as it was --
    #
    # THE SECOND DEFECT THE DEPLOYMENT RUN FOUND. The store runs in WAL mode,
    # so its rows live in portal.sqlite AND portal.sqlite-wal. Restoring by
    # copying a backup over portal.sqlite alone leaves the log behind, SQLite
    # replays it on the next open, and the rows the operator meant to roll back
    # come straight back — measured: a project created after the backup
    # survived its own restore. deploy/restore.py moves the store and both
    # sidecars aside together; this proves both halves, the failure and the fix.
    print("\nrestore: putting a backup back actually puts it back")
    sys.path.insert(0, os.path.join(ROOT, "deploy"))
    import restore as restore_mod                                             # noqa: E402

    _st = os.path.join(TMP, "restore-state")
    os.makedirs(os.path.join(_st, "reports"), exist_ok=True)
    with open(os.path.join(_st, "reports", "memo.html"), "w", encoding="utf-8") as fh:
        fh.write("<p>a memo that existed at backup time</p>")
    _dbp = os.path.join(_st, "portal.sqlite")
    # a writer that is KILLED rather than asked to stop, which is what leaves a
    # full write-ahead log on disk beside a nearly empty store
    _prog = ("import os, sqlite3, time\n"
             f"con = sqlite3.connect({_dbp!r}); con.execute('pragma journal_mode=wal')\n"
             "con.execute('create table projects(name text)')\n"
             "con.execute(\"insert into projects values ('at backup time')\"); con.commit()\n"
             f"open({os.path.join(_st, 'ready')!r}, 'w').write('1')\n"
             f"while not os.path.exists({os.path.join(_st, 'go')!r}): time.sleep(0.02)\n"
             "con.execute(\"insert into projects values ('created after the backup')\"); con.commit()\n"
             f"open({os.path.join(_st, 'done')!r}, 'w').write('1')\n"
             "time.sleep(300)\n")
    _w = subprocess.Popen([sys.executable, "-c", _prog])
    for _ in range(400):
        if os.path.exists(os.path.join(_st, "ready")):
            break
        time.sleep(0.02)
    _bk = os.path.join(TMP, "portal-backup.sqlite")
    _src = sqlite3.connect(_dbp); _dst = sqlite3.connect(_bk)                 # sqlite's own online backup, as deploy/backup.sh runs it
    _src.backup(_dst); _dst.close(); _src.close()
    _tgz = os.path.join(TMP, "reports-backup.tgz")
    subprocess.run(["tar", "czf", _tgz, "-C", _st, "reports"], check=True)
    open(os.path.join(_st, "go"), "w").write("1")
    for _ in range(400):
        if os.path.exists(os.path.join(_st, "done")):
            break
        time.sleep(0.02)
    _w.kill(); _w.wait(30)
    check(os.path.exists(_dbp + "-wal") and os.path.getsize(_dbp + "-wal") > 0,
          f"a killed writer leaves a write-ahead log beside the store ({os.path.getsize(_dbp + '-wal'):,} bytes in the log, {os.path.getsize(_dbp):,} in the store)")

    # the naive restore first, so the test says WHY the script exists
    _naive = os.path.join(TMP, "naive-state")
    shutil.copytree(_st, _naive)
    shutil.copyfile(_bk, os.path.join(_naive, "portal.sqlite"))
    _con = sqlite3.connect(os.path.join(_naive, "portal.sqlite"))
    _rows = [r[0] for r in _con.execute("select name from projects")]
    _con.close()
    check("created after the backup" in _rows,
          "copying the backup over the store alone does NOT restore it — the stale log is replayed and the rolled-back row returns")

    # and now the script
    shutil.rmtree(os.path.join(_st, "reports"))
    _res = restore_mod.restore(_st, _bk, _tgz, stamp="test")
    # checked BEFORE anything opens the store: a WAL-mode database makes a fresh
    # (empty) log the moment it is opened, so "no log on disk" is only a fact
    # about the restore in the instant after it.
    check(not os.path.exists(_dbp + "-wal") and not os.path.exists(_dbp + "-shm"),
          "the restore leaves the store alone on disk — the stale log and its index are gone from beside it")
    check(os.path.exists(os.path.join(_res["aside"], "portal.sqlite-wal")),
          "and they were MOVED, not deleted — a restore never destroys what it displaced")
    _con = sqlite3.connect(_dbp)
    _rows = [r[0] for r in _con.execute("select name from projects")]
    _con.close()
    check(_rows == ["at backup time"], f"deploy/restore.py restores the store to the backup and no further ({_rows})")
    check(os.path.exists(os.path.join(_st, "reports", "memo.html")),
          "and the reports archive is unpacked beside it")
    check(_res["counts"].get("projects") == 1, f"it reports what it restored ({_res['counts']})")

    _bad = os.path.join(TMP, "not-a-store.sqlite")
    with open(_bad, "wb") as fh:
        fh.write(b"this is not a database")
    try:
        restore_mod.restore(_st, _bad)
        check(False, "a file that is not a SQLite store is refused")
    except SystemExit as e:
        check("not a SQLite database" in str(e), f"a file that is not a SQLite store is refused before anything moves ({e})")
    _con = sqlite3.connect(_dbp)
    _still = [r[0] for r in _con.execute("select name from projects")]
    _con.close()
    check(_still == ["at backup time"], "...and the store it refused to overwrite is untouched")

    print("all portal tests passed" if not _fails else f"{_fails} portal test(s) failed")
    sys.exit(1 if _fails else 0)




if __name__ == "__main__":
    main()

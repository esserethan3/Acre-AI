"""Checks for the presentation modes (present.py): what the developer scrub removes, what it keeps, the records desk's
oil and gas views, the evidence checklist and the county test of the regional overview; then the oilfield counterpart,
in this process and in the app.

    python3 platform/portal/test_present.py
"""
import json, os, subprocess, sys
import gc
# The collector's thresholds raised, as in the ETL suite (platform/etl/test_etl.py says why): at its defaults it sets off
# full collections again and again while the stores are parsed, each walking the whole heap. This suite ran in 90 s in
# place of 107 on 2026-11-13, every check the same.
gc.set_threshold(100_000, 50, 100)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(ROOT, "platform", "etl"))
import present  # noqa: E402

FAILS = []


def check(cond, what):
    print(("  [PASS] " if cond else "  [FAIL] ") + what)
    if not cond:
        FAILS.append(what)


def _oilfield_app() -> None:
    """The app in the oilfield presentation (run in a process of its own with ACRE_PRESENTATION=oilfield, since the mode is
    read once, at import) on a throwaway one-parcel index at Orla in Reeves County: what /api/me says, whether the tract
    page carries a key of the scoring model, what it leads with, and what the fact memo opens on. Prints one line,
    OILFIELD-APP {json}; {"skipped": why} without the portal's stack."""
    try:
        import pyarrow
        import pyarrow.parquet as pq
        from fastapi.testclient import TestClient
    except (ImportError, RuntimeError) as e:
        print("OILFIELD-APP " + json.dumps({"skipped": str(e)}))
        return
    import atexit, shutil, tempfile
    tmp = tempfile.mkdtemp(prefix="acre-oilfield-")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    for k, d in (("ACRE_PORTAL_DB", "portal.sqlite"), ("ACRE_REPORTS", "reports"), ("ACRE_INDEX", "index"), ("ACRE_TILES", "tiles"),
                 ("ACRE_AERIALS", "aerials"), ("ACRE_OUTLINES", "outlines"), ("ACRE_REQUEST_FILES", "requests"),
                 ("ACRE_GEOMETRY", "geometry"), ("ACRE_CHANGES", "changes"), ("ACRE_DOCS", "docs")):
        os.environ[k] = os.path.join(tmp, d)
    os.environ["ACRE_DEMO_PASSWORD"] = "oilfield-test-pw"
    for p in (ROOT, os.path.join(ROOT, "platform", "bulk"), os.path.join(ROOT, "platform", "etl")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import build_index as bi
    import readiness as rd
    import strategyscore as sts
    fields = bi.field_set()
    schema = bi.schema_for(fields)
    conv = {f: (bi._num if bi.kind(f) == "double" else bi._bool if bi.kind(f) == "bool" else bi._str) for f in fields}
    rec = dict(rd.DEMO, **{"location.lon": -103.93, "location.lat": 31.82, "parcel.county": "Reeves", "parcel.gcd": "Reeves County GGD"})
    rec.update(sts.flags(rec))
    rec.update(sts.index_fields(sts.develop_lots("Reeves", "ORLA-1", rec)))
    os.makedirs(os.environ["ACRE_INDEX"], exist_ok=True)
    table = pyarrow.table({"county": pyarrow.array(["Reeves"], pyarrow.string()), "apn": pyarrow.array(["ORLA-1"], pyarrow.string()),
                           **{f: pyarrow.array([conv[f](rec.get(f))], schema.field(f).type) for f in fields}}, schema=schema)
    pq.write_table(table, os.path.join(os.environ["ACRE_INDEX"], "Reeves.parquet"))
    with open(os.path.join(os.environ["ACRE_INDEX"], ".meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"counties": {"Reeves": {"rows": 1, "bytes": 1, "indexed": "test"}}, "fields": fields}, fh)
    import app as A
    A.bootstrap()
    c = TestClient(A.app)
    c.post("/api/login", json={"email": A.DEMO_EMAIL, "password": "oilfield-test-pw"})
    me = c.get("/api/me").json()
    s = c.get("/api/site/Reeves/ORLA-1").json()
    keys: set = set()

    def walk(v, parent=None):
        if isinstance(v, dict):
            # the entitlement timeline's summary sentence is its own "verdict", kept in either presentation (KEEP_VERDICT)
            keys.update(k for k in v if not (k == "verdict" and parent in present.KEEP_VERDICT))
            for k, x in v.items():
                walk(x, k)
        elif isinstance(v, list):
            for x in v:
                walk(x, parent)

    walk(s)
    rep = c.post("/api/reports", json={"county": "Reeves", "apn": "ORLA-1"}).json()
    html = c.get(rep["url"]).text if rep.get("url") else ""
    lens_at = html.find("The oilfield lens")
    print("OILFIELD-APP " + json.dumps({
        "me": me.get("presentation"), "score_keys": sorted(keys & present.SCORE_KEYS),
        "lens_parts": [p["part"] for p in (s.get("oilfield_lens") or {}).get("parts") or []],
        "water_first": next(iter(((s.get("sections") or {}).get("water") or {}).get("lines") or {}), None),
        "memo_leads": lens_at >= 0 and lens_at < html.find("The evidence checklist"),
        "memo_says_no_oilgas": "leaves oil, gas and mineral subjects out" in html or "Oil, gas and mineral subjects are outside" in html}))


if "--oilfield-app" in sys.argv:
    _oilfield_app()
    sys.exit(0)


site = {
    "readiness": 71, "verdict": "LIKELY GO", "reasons": ["water"], "components": {"water": {"score": 40}}, "weights": {"water": 0.2},
    "strategy_scores": {"develop_and_sell_lots": {"score": 80, "lots": {"gross_acres": 600, "net_acres": 500, "absorption_months_per_lot": 1.6,
                        "absorption_source": "model constant", "products": [{"product": "5ac", "lot_acres": 5, "lots": 90, "street_row_acres": 50,
                        "row_width_ft": 60, "street_centreline_lf": 40000, "sellout_months": 144, "evidence_low": 200000, "evidence_high": 400000,
                        "evidence_note": "asking prices", "verdict": "DOES NOT PENCIL", "score": 5, "required_price": 900000}]}}},
    "residual": {"verdict": "the land's estimate sits under the central residual"},
    "timeline": {"verdict": "about 14 months in the expected case", "steps": []},
    "facts": ["Trinity aquifer under the parcel (TWDB)", "3 RRC wells within 2 mi", "readiness 71 from the weighted score"],
    "sections": {"water": {"score": 40, "coverage": 0.8, "facts": ["Cow Creek GCD permits wells here"], "penalties": ["no utility water"]}},
    "values": {"entries": [{"kind": "assessed", "label": "Assessed land value", "value": 1}, {"kind": "modeled", "label": "Residual land value — the most the program can pay", "value": -5}]},
    "evidence": [{"claim": "Trinity aquifer", "domain": "water"}, {"claim": "pipeline crossing the tract", "domain": "other"}, {"claim": "readiness of 71", "domain": "other"}],
    "geometry": {"constraints": [{"key": "pipelines", "label": "Pipeline easements", "acres": 0}, {"key": "sfha", "label": "1% annual chance floodplain (SFHA)", "acres": 12.0}]},
    "overview": {"water_ccn": "KEMPNER WSC", "gcd": "Cow Creek GCD", "aquifer": "Trinity"},
}
print("the scrub")
s = present.scrub_dict(site)
for k in ("readiness", "verdict", "reasons", "components", "weights", "strategy_scores", "residual"):
    check(k not in s, f"{k} leaves the response")
check(s["timeline"].get("verdict") == "about 14 months in the expected case", "the timeline keeps its own summary sentence")
check(s["facts"] == ["Trinity aquifer under the parcel (TWDB)"], "fact lines lose oil and gas and score sentences, keep the rest")
check("score" not in s["sections"]["water"] and s["sections"]["water"]["facts"] == ["Cow Creek GCD permits wells here"], "a section keeps its facts and loses its score")
check([e["label"] for e in s["values"]["entries"]] == ["Assessed land value"], "the residual land value row goes")
check([e["claim"] for e in s["evidence"]] == ["Trinity aquifer"], "evidence rows about pipelines or the score go whole, not as blanks")
check([c["label"] for c in s["geometry"]["constraints"]] == ["Pipeline easements", "1% annual chance floodplain (SFHA)"],
      "a pipeline crossing the tract stays in the constraints, as the corridor it is on the ground")
check(present.clean_text("a CRUDE OIL line (WINK TO WEBSTER PIPELINE LLC, 36.0 in) crosses for 13,717 ft; about 15.8 acres at a 50 ft easement") is not None
      and present.clean_text("nearest pipeline 3.8 km (crude oil)") is None and present.clean_text("3 RRC wells within 2 mi") is None,
      "a line crossing the tract on its easement is kept; the nearest line off the tract and the oil and gas wells are not")
check(s["overview"]["water_ccn"] == "KEMPNER WSC", "names and identifiers pass untouched")
check(site["readiness"] == 71 and "strategy_scores" in site, "the payload it was given is not changed")

o = present.scrub_dict({"incentives": {"programs": [{"name": "County tax abatement (Chapter 312)"}]}, "incentive_facts": ["JETI"],
                         "power_economics": {"hub": "HB_SOUTH"}, "values": {"summary": {"against_residual": "under"}},
                         "value_facts": ["assessed $9.79M; residual land value \u2014 the most the program can pay $-87.65M; usda farmland $3,101 an acre"]})
check(not {"incentives", "incentive_facts", "power_economics"} & set(o) and "against_residual" not in o["values"]["summary"],
      "industrial incentives, power-price economics and the residual comparison leave the payload")
check(o["value_facts"] == ["assessed $9.79M; usda farmland $3,101 an acre"], "a residual land value clause leaves the sentence it sits in")
o = present.scrub_dict({"value_facts": ["modeled: residual land value \u2014 the most the program can pay $-21.60M; usda pasture $2.38M",
                                        "modeled: residual land value \u2014 the most the program can pay $-21.60M", "assessed: $9.79M"]})
check(o["value_facts"] == ["modeled: usda pasture $2.38M", "assessed: $9.79M"], "wherever the clause sits, and a sentence left with nothing goes")

print("lot arithmetic")
lot = present.lot_scenarios(site)
check(lot is not None and lot["products"][0]["lots"] == 90, "lots by product are read from the engine's lot test")
check(lot is not None and all(k not in lot["products"][0] for k in ("verdict", "score", "required_price")), "without its verdict, score or required price")
m = present.lot_scenarios(dict(site, county="Kendall", geometry={"gross_acres": 981.7, "net_developable_acres": 826.7}))
check(m is not None and m["net_acres"] == 826.7 and [p["lots"] for p in m["products"]] == [147, 76],
      "on a measured outline the lots are worked on the usable-acreage card's net acres, by the engine's own street rule")
check(m is not None and all(k not in p for p in m["products"] for k in ("verdict", "score", "required_price", "sellout_months", "evidence_low", "evidence_high")),
      "still no verdict, score, required price, pace or asking-price range")
g = present.lot_scenarios({"strategy_scores": {"develop_and_sell_lots": {"lots": {"products": [{"product": "5ac", "skipped": "5-acre lots are below the legal minimum 6 ac"}, {"product": "10ac", "lots": 1}]}}},
                           "geometry": {"gross_acres": 3098.1, "net_developable_acres": 2517.8}})
check(g is not None and [p["product"] for p in g["products"]] == ["10ac"] and g["left_out"] == ["5-acre lots are below the legal minimum 6 ac"],
      "a lot size under the county's minimum is left out, and the card says why")
check(present.clean_text("Electric service request (10 MW) and the distribution or transmission study") == "Electric service request and the distribution or transmission study",
      "the default target's assumed load leaves the timeline")
check(present.clean_text("a 10 MW load ordinarily interconnects at 69 kV or above") is None
      and present.clean_text("Open the load-interconnection conversation with Pedernales Electric Coop, Inc: 10 MW, target energisation year") is None,
      "a line that rests on the assumed load is dropped")
check(present.clean_text("1,500 acre-ft/yr will not come from this aquifer alone — plan on a utility supply or surface water") is None
      and present.clean_text("aquifer cannot be relied on for the target volume") is None
      and present.clean_text("the district's per-acre rule supports 1,500 acre-ft/yr on this acreage alone; the permit is still the board's decision") is None,
      "the default target's water volume is an assumption, not a fact of the tract: its lines go")
check(present.clean_text("KEMPNER WSC: capacity for 1,500 acre-ft/yr and the connection cost — a will-serve letter")
      == "KEMPNER WSC: capacity and the connection cost — a will-serve letter", "a will-serve request is asked unsized")
check(present.clean_text("estimated usable acreage by project: solar 15,312.9 ac (largest contiguous 9,536.1); data center 12,895.1 ac") is None,
      "the usable-acreage comparison of other kinds of project goes")
check(present.clean_text("Central Texas Groundwater Conservation District's rules cap an operating permit at the lesser of the board's own determination and "
                         "1 acre-ft per contiguous controlled acre a year for a well in the Ellenburger-San Saba — a ceiling on a permit, not a grant") is not None,
      "the district's own cap on the tract stays: it is the rule, not the target")
check(present.clean_text("mean grade 3.9% over the parcel window, relief 37 m (3DEP at 30 m)") is None,
      "the index's grade over a window round the centre point leaves the screen; the tract's own grade is on the identity card")
check(present.clean_text("nearest transmission is 138 kV against a 345 kV need") is None
      and present.clean_text("15,401 acres is over the 3,000-acre ceiling — a partial take or a larger plan") is None,
      "the target's voltage need and acreage range are assumptions: their lines go")
check(present.clean_text("Ask Central Texas GCD about permitted production for 1,500 acre-feet a year and the spacing and export rules that apply")
      == "Ask Central Texas GCD about permitted production and the spacing and export rules that apply", "the district is asked about the tract, unsized")
check(present.clean_text("served by Pedernales Electric Coop, Inc / Central Texas Elec Coop, Inc (cooperative) — the interconnection request goes there (HIFLD territories)")
      == "inside the mapped retail service territory of Pedernales Electric Coop, Inc / Central Texas Elec Coop, Inc (cooperative; HIFLD territories) — "
         "the utility's answer to a service request confirms who serves the tract", "a mapped territory is not said to serve the tract")
check(present.lot_rules({"lot_size_rules": [{"water_source": "centralized_groundwater", "sewer_source": "any", "density_formula": "max_lots = min(floor(gross_acres / 3), floor(gross_acres / 4))",
                                             "note": "Rule reads: lots must be at least 3 acres. Confirm with county.",
                                             "min_lot_acres": {"value": 3.0, "provenance": {"source_url": "https://example.gov/rule", "as_of": "2026-07-21"}}}]})[0]["passage"] is None,
      "a reader's paraphrase is never shown as the rule's own words")
_v = present.scrub_dict({"values": {"entries": [{"kind": "assessed", "label": "Assessed land value", "value": 1}, {"kind": "modeled", "label": "Estimated acquisition (assessed × an assumed factor)", "value": 2}],
                                     "by_kind": {"assessed": [1], "modeled": [2]}, "kinds": ["assessed", "modeled"]},
                          "evidence": [{"key": "value.modeled.1", "claim": "Estimated acquisition (assessed × an assumed factor): $2"}, {"key": "value.assessed.0", "claim": "Assessed land value: $1"}],
                          "value_facts": ["modeled: estimated acquisition (assessed × an assumed factor) $2", "assessed: $1"]})
check([e["kind"] for e in _v["values"]["entries"]] == ["assessed"] and "modeled" not in _v["values"]["by_kind"] and _v["values"]["kinds"] == ["assessed"]
      and [e["key"] for e in _v["evidence"]] == ["value.assessed.0"] and _v["value_facts"] == ["assessed: $1"],
      "Acre's own valuations of the tract leave the value ledger, the evidence register and the value lines; the roll's figure stays")
check("budget" not in present.scrub_dict({"budget": {"lines": [{"label": "Land acquisition", "low": 1, "high": 2}]}, "acres": 3000}),
      "the development allowances' dollar ranges leave the property payload")
sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import memo  # noqa: E402
h = memo.facts_html({"county": "Mason", "apn": "1", "overview": {"acres": 2600}, "budget": {"lines": [{"label": "Land acquisition", "low": 1, "high": 2}]}}, {"name": "w"})
check("Planning allowances" not in h and "Land acquisition" not in h, "the fact memo carries no allowances section")

print("the records desk")
check(present.scrub_response({"wells": [1], "laterals": [2], "tract_rings": [[0]]}, "/api/records/tract/Kerr/1/wells") == {"wells": [], "tract_rings": [[0]]},
      "no RRC well, lateral or pipeline around a tract")
h = present.scrub_response({"wells": {"on_tract": 0}, "chips": {"WD": 2, "OIL, GAS AND MINERAL LEASE": 1}, "documents": 3}, "/api/records/tract/Kerr/1")
check("wells" not in h and h["chips"] == {"WD": 2}, "the tract header drops the well counts and the lease kinds")
check(present.scrub_response({"zones": [1]}, "/api/records/tract/Kerr/1/analysis") == {"why": "not part of this presentation"}, "the pay-zone analysis is not served")
_docs = present.scrub_response({"instruments": [{"id": "C1", "type": "ROW", "class": "easement", "chip": "Easements"},
                                                 {"id": "C2", "type": "OGL", "class": "lease", "chip": "Leases"},
                                                 {"id": "C3", "type": "RATIF_POOL", "class": "pooling", "chip": "Pooling"},
                                                 {"id": "C4", "type": "REL_LIEN", "class": "release", "chip": "Releases"}]}, "/api/records/tract/Martin/1/documents")
check([r["id"] for r in _docs["instruments"]] == ["C1", "C4"], "a tract's leases and pooling leave its document list; its easements and releases stay")
check(present.scrub_response({"instrument": {"id": "C2", "class": "lease", "chip": "Leases"}}, "/api/records/tract/Martin/1/doc/C2") == {"why": "not part of this presentation"},
      "an oil and gas lease is not opened in the presentation")
_hd = present.scrub_response({"documents": 6, "chips": {"Easements": 1, "Leases": 1, "Pooling": 1, "Releases": 1}}, "/api/records/tract/Martin/1")
check(_hd["chips"] == {"Easements": 1, "Releases": 1} and _hd["documents"] == 4, "the tract header counts the documents it still shows, chip or not")
check("wells_located" not in present.scrub_response({"counties": 3, "wells_located": 9}, "/api/records/stats"), "the desk's statistics drop the well count")
check(present.scrub_response({"user": {}, "targets": [1]}, "/api/me").get("presentation") == "developer", "the session says the mode is on")

print("the evidence checklist")
c = {i["item"]: i for i in present.checklist({**site, "county": "Kendall", "geometry_facts": ["road frontage 1,200 ft on FM 474"]})}
check(set(i["status"] for i in c.values()) <= {present.DOCUMENTED, present.CONFIRM, present.MISSING, present.NOT_APPLICABLE}, "statuses only, from the four")
check(c["Access"]["status"] == present.CONFIRM, "measured frontage makes access a question for title, not a gap")
check("KEMPNER WSC" in c["Water pathway"]["evidence"] and "not a commitment" in c["Water pathway"]["evidence"], "a water service area is named and not called a commitment")
check(c["Title and survey"]["status"] == present.MISSING, "no title commitment in the room is missing, not documented")

print("the regional overview")
check(present.county_at(-98.94, 31.62)[0] == "Brown", "a point in Brown County is placed in Brown")
check(present.county_at(-98.736, 29.79)[0] == "Kendall", "a point near Boerne is placed in Kendall")
r = present.region([{"county": "Bell", "apn": "x", "lon": -98.736, "lat": 29.79}], {"Bell": 54})
check(len(r["counties"]["features"]) == len(present.REGION) and r["sites"][0]["matches"] is False, "every region county drawn; a site outside its county is flagged")
check("254" in present.RECORDS_PLAN and "plan" in present.RECORDS_PLAN.lower() and "Coverage varies today" in present.RECORDS_PLAN
      and "complete" not in present.RECORDS_PLAN.lower(), "the records statement is a plan, says coverage varies, and promises no completion")
_today = present.records_today()
check("checked by a person" in _today and "quoted" in _today, "today's coverage is read from the tracker and the archive, apart from the plan")

print("preliminary scenario yield")
_rules = [{"water": "individual_well", "sewer": "ossf_septic", "path": "individual wells and on-site septic (OSSF)", "min_lot_acres": 6.0, "density_divisor": 8.0},
          {"water": "public_water_ccn", "sewer": "ossf_septic", "path": "a public water system and on-site septic (OSSF)", "min_lot_acres": 2.0, "density_divisor": 3.0}]
_site = {"overview": {"acres": 3113.5, "legal_acres": 3113.5, "acres_discrepancy_pct": 0.6, "water_ccn": "NONE"},
         "geometry": {"gross_acres": 3098.1, "net_developable_acres": 2517.8}, "lot_rules": _rules,
         "checklist": [{"item": "Access", "status": present.MISSING, "evidence": "no mapped public road measured at the boundary"}]}
_y = present.lot_scenarios(_site)
_w = _y["paths"][0]
check(_w["computed"] and [p["lot_acres"] for p in _w["products"]] == [6.0, 10.0] and _w["below_minimum"],
      "a path's products start at its own minimum lot, and the sizes under it are named")
check(_w["products"][0]["density_cap"] == 389 and not _w["products"][0]["cap_binds"] and _w["products"][0]["lots"] == _w["products"][0]["arithmetic_lots"],
      "the acreage-divided-by-eight cap is carried beside the count; where the area gives fewer lots, the area governs")
_c = present.lot_scenarios(dict(_site, geometry={"gross_acres": 3098.1, "net_developable_acres": 3050.0}))["paths"][0]["products"][0]
check(_c["cap_binds"] and _c["lots"] == 389 and _c["arithmetic_lots"] > 389, "where the area would give more, the cap governs and says so")
check(not _y["paths"][1]["computed"] and "none is certificated" in _y["paths"][1]["why"],
      "a public-water path is not computed where no provider is on record: an alternative is never assumed")
check(_y["conditions"] and _y["conditions"][0]["item"] == "Access" and "Preliminary scenario yield" in _y["caveat"],
      "every count carries the open conditions and the preliminary label")
_h = present.lot_scenarios(dict(_site, overview={"acres": 2359.5, "legal_acres": 2359.5, "acres_discrepancy_pct": 22.0}, geometry={"gross_acres": 3036.7, "net_developable_acres": 2930.1}))
check(_h["held"] and not any(p["products"] for p in _h["paths"]) and "22% apart" in (_h["held_why"] or ""),
      "with the roll and the outline 22% apart no lot count is shown until the acreage is settled")

print("the county's rule items in words")
_g = {"load_bearing": [{"path": "platting", "value": None, "status": "VERIFIED"},
                       {"path": "platting.enforcement_hook", "value": "No septic system permit and no development permit shall be issued by the Burnet County "
                        "Environmental Services Department as to any property in an UNRECORDED SUBDIVISION.\n", "status": "VERIFIED", "as_of": "2026-07-21"},
                       {"path": "platting.groundwater_cert_required", "value": True, "status": "VERIFIED", "as_of": "2026-07-21"},
                       {"path": "lot_size_rules[0].min_lot_acres", "value": 8.0, "status": "VERIFIED"},
                       {"path": "gates[0]", "value": None, "status": "VERIFIED"}]}
_rr = present.rule_rows(_g, _rules)
check([r["rule"] for r in _rr] == ["Permits before the plat is recorded", "Groundwater availability certification for the plat",
                                   "Minimum lot, individual wells and on-site septic (OSSF)", "Minimum lot, a public water system and on-site septic (OSSF)"],
      "rule items are named in words, a heading without a value is left out, and the lot rules come from lot_rules")
check(not any("_" in r["rule"] or "[" in r["rule"] for r in _rr), "no rule-file key reaches a reader")
check(_rr[1]["value"] == "yes" and _rr[2]["value"] == "6 acres; lots no more than the acreage ÷ 8",
      "a yes-or-no rule reads yes, and a lot rule shows its minimum lot and its divisor apart (not the encoded 8 as a minimum)")
check(_rr[0]["value"].endswith("…") and len(_rr[0]["value"]) <= 111, "a long rule text is cut at a word and says it was cut")

import criteria as cr  # noqa: E402
if os.path.isdir(cr.INDEX):                                   # the local index of large tracts, where this host has one
    print("the region's counts")
    _p = dict(cr.parse("residential subdivision of 2,500 acres or more in Mason, Blanco and Bell counties"), acres_basis="either")
    _con = cr.connect()
    _list, _by = cr.facts_list(_p, _con, limit=10000), cr.by_county(_p, _con)
    check(sum(c["matched"] for c in _by["counties"]) == _list["matched"],
          "the county-by-county counts add up to the list, on the same acreage basis (the roll's or the drawn outline's)")

print("the oilfield water rows")
# The three oilfield rows are oil and gas subjects and leave the presentation whole, by key and by sentence; the
# brackish band names no oil or gas subject and stays, so the band a desalination plant draws on is still shown.
check({"oilfield_supply_wells", "oilfield_demand", "oilfield_water_quality"} <= present.OILGAS_KEYS
      and "brackish_band" not in present.OILGAS_KEYS, "the oilfield rows are dropped by key; the brackish band is not")
_ofrow = {"oilfield_supply_wells": "oilfield supply wells: 12 driller's reports filed for oilfield water within 5 mi (rig supply 12)",
          "oilfield_demand": "oilfield demand, Reeves County: TWDB estimates mining pumped 9,680 acre-ft",
          "oilfield_water_quality": "oilfield water quality: 2 groundwater contamination cases the Railroad Commission reported within 2 mi",
          "brackish_band": "brackish band (TWDB's slightly saline 1,000–2,999 mg/L and moderately saline 3,000–9,999 mg/L classes): "
                           "the nearest laboratory analysis in the band 788 m: 2,326 mg/L on 1943-03-01"}
_ofout = present.scrub({"lines": dict(_ofrow)})
check(set((_ofout or {}).get("lines") or {}) == {"brackish_band"} and _ofout["lines"]["brackish_band"] == _ofrow["brackish_band"],
      "a site's lines keep the brackish band word for word and lose the three oilfield rows")
check(all(present.clean_text(v) is None for k, v in _ofrow.items() if k != "brackish_band"),
      "and each oilfield sentence is an oil and gas subject on its own text, wherever it appears")

check("seismic_response_area" in present.OILGAS_KEYS and "seismicity" not in present.OILGAS_KEYS
      and present.clean_text("earthquakes: 657 earthquakes located within 25 km of the centroid; 8 of M3 or more") is not None
      and present.clean_text("seismic response area: the centroid lies inside the Railroad Commission's Gardendale Seismic "
                             "Response Area — where the Commission manages disposal-well injection") is None,
      "the earthquake catalogue is a hazard fact and stays; the Commission's response area is an oil and gas subject and leaves")

# ------------------------------------------------------------------ the oilfield counterpart
# ACRE_PRESENTATION=oilfield (oilfield-water.md, next-steps step 12): the scoring model still leaves every response; the oil
# and gas subjects stay, an oilfield row's own sentence whole (the disposal-site screen's "the review scores a new well's
# daily volume" is the Commission's review, not Acre's model), and the tract page leads with the oilfield lens.
_was = (present.MODE, present.OILFIELD)
present.MODE, present.OILFIELD = "oilfield", True
try:
    _swd = ("disposal-site screen: the centroid lies in Reeves County, RRC District 8; the review scores a new well's daily "
            "volume from the reservoir's pressure")
    _o = present.scrub({"readiness": 71, "verdict": "LIKELY GO", "components": {"water": 50},
                        "sections": {"water": {"score": 55, "facts": ["readiness 71 on the water component", "aquifer: Pecos Valley"],
                                               "lines": {"water_system": "water system: none certificated", "swd_screen": _swd,
                                                         "disposal_wells": "disposal wells: 3 within 5 mi"}}},
                        "oilfield_lens": {"parts": [{"part": "supply", "facts": []}], "is_not": "facts on record"},
                        "facts": ["RRC pipelines cross the tract's county, RRC pipelines in service", "INVESTIGATE before any offer"]})
    check("readiness" not in _o and "verdict" not in _o and "components" not in _o and "score" not in _o["sections"]["water"],
          "the oilfield presentation still takes the scoring model out of every response")
    check(_o["sections"]["water"]["lines"]["swd_screen"] == _swd and _o["sections"]["water"]["lines"]["disposal_wells"] == "disposal wells: 3 within 5 mi"
          and _o["oilfield_lens"] == {"parts": [{"part": "supply", "facts": []}], "is_not": "facts on record"},
          "  but keeps the oilfield rows whole, the Commission's own 'scores' included, and the lens as built")
    check(_o["sections"]["water"]["facts"] == ["aquifer: Pecos Valley"]
          and _o["facts"] == ["RRC pipelines cross the tract's county, RRC pipelines in service"],
          "  an oil and gas sentence stays as written; a sentence of the scoring model still goes")
    check(present.scrub_response({"user": {}, "targets": [1]}, "/api/me").get("presentation") == "oilfield"
          and present.scrub_response({"wells": [1], "tract_rings": 2}, "/api/records/tract/Reeves/1/wells") == {"wells": [1], "tract_rings": 2}
          and present.scrub_response({"zones": [1]}, "/api/records/tract/Reeves/1/analysis") == {"zones": [1]},
          "  the session says the oilfield mode is on, and the records desk's wells and pay-zone pages are served")
    _lo = {"sections": {"water": {"lines": {"water_system": "a", "disposal_wells": "b", "oilfield_supply_wells": "c", "springs": "d",
                                            "frac_activity": "e"}}}}
    present.lead_with_oilfield(_lo)
    check(list(_lo["sections"]["water"]["lines"]) == ["oilfield_supply_wells", "frac_activity", "disposal_wells", "water_system", "springs"],
          "  the water section lists the oilfield rows first, in the lens's order, and the rest after them as they were")
    check("Martin" not in present._REGIONS["oilfield"][0] and present._REGIONS["oilfield"][2] == 640
          and present._REGIONS["developer"][1] == "Central Texas" and present._REGIONS["developer"][2] == 2500,
          "  its default region is the Permian Basin's Texas counties without Martin (until Ethan says it joins), its smallest tract a section")
    # Round 4, step 34.3: the Eagle Ford as a region of its own, so Tilden's tract has an overview.
    _ef = present._REGIONS["eagle-ford"]
    _efn = [c for c in _ef[0].split(",")]
    check(len(_efn) == 27 and "McMullen" in _efn and "Martin" not in _efn and _ef[1:] == ("Eagle Ford", 640)
          and not [c for c in _efn if c not in present._shapes()],
          "  ACRE_PRESENT_BASIN=eagle-ford gives it the Eagle Ford: the 27 counties RRC lists as affected, McMullen among them, "
          f"each a Census county name (unmatched: {[c for c in _efn if c not in present._shapes()]})")
    # A row added to the lens after the page was written (daily injection was) still needs its name on the lens card.
    import re as _re
    import oilfieldlens as _olz
    _js = open(os.path.join(HERE, "static", "present.js"), encoding="utf-8").read()
    _lab = set(_re.findall(r"(\w+): '", _js.split("const LENS_ROW = {", 1)[-1].split("};", 1)[0]))
    _lrows = [k for _p, _t, _a, rows in _olz.PARTS for k, *_r in rows]
    check(_lrows and not [k for k in _lrows if k not in _lab],
          f"  every row the lens carries has its name on the tract page's lens card (missing: {[k for k in _lrows if k not in _lab]})")
finally:
    present.MODE, present.OILFIELD = _was
check(present.scrub_response({"user": {}}, "/api/me").get("presentation") == "developer"
      and present.scrub({"sections": {"water": {"lines": {"swd_screen": "disposal-site screen: x"}}}}) == {"sections": {"water": {"lines": {}}}},
      "and with the flag back, the developer presentation is as it was")
# The app itself in the oilfield mode, in a process of its own (the mode is read once, at import): a one-parcel index at
# Orla, the tract page and the fact memo.
_or = subprocess.run([sys.executable, os.path.abspath(__file__), "--oilfield-app"], capture_output=True, text=True, timeout=1800,
                     env={**os.environ, "ACRE_PRESENTATION": "oilfield"})
_oj = next((json.loads(l[len("OILFIELD-APP "):]) for l in _or.stdout.splitlines() if l.startswith("OILFIELD-APP ")), None)
if _oj and _oj.get("skipped"):
    print(f"  note: the app check in the oilfield mode was skipped ({_oj['skipped']})")
else:
    check(bool(_oj) and _oj["me"] == "oilfield" and not _oj["score_keys"] and _oj["lens_parts"] == ["supply", "demand", "disposal"]
          and _oj["water_first"] == "oilfield_supply_wells",
          "in the app, the oilfield mode's tract page carries no score, leads with the lens and lists the oilfield rows first"
          + ("" if _oj else " — " + (_or.stderr or _or.stdout)[-600:]))
    check(bool(_oj) and _oj["memo_leads"] and not _oj["memo_says_no_oilgas"],
          "  and its fact memo opens on the lens, without saying oil and gas subjects are left out")
# The basin is read once, at import, like the mode: the Eagle Ford in the oilfield presentation, and nowhere else.
_efr = {b: subprocess.run([sys.executable, "-c", "import json, present; print(json.dumps([present.REGION_LABEL, present.REGION]))"],
                          capture_output=True, text=True, timeout=300, cwd=HERE,
                          env={**os.environ, "ACRE_PRESENTATION": mode, "ACRE_PRESENT_BASIN": b})
        for b, mode in (("eagle-ford", "oilfield"), ("", "oilfield"))}
_efd = subprocess.run([sys.executable, "-c", "import json, present; print(json.dumps([present.REGION_LABEL, present.REGION]))"],
                      capture_output=True, text=True, timeout=300, cwd=HERE, env={**os.environ, "ACRE_PRESENT_BASIN": "eagle-ford"})
_efo = {b: json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else None for b, r in _efr.items()}
_efdv = json.loads(_efd.stdout.strip().splitlines()[-1]) if _efd.returncode == 0 and _efd.stdout.strip() else None
check(_efo["eagle-ford"] and _efo["eagle-ford"][0] == "Eagle Ford" and "McMullen" in _efo["eagle-ford"][1]
      and _efo[""] and _efo[""][0] == "Permian Basin" and _efdv and _efdv[0] == "Central Texas",
      "the oilfield mode takes the Eagle Ford when ACRE_PRESENT_BASIN says so, the Permian Basin otherwise, and the developer "
      f"presentation keeps its own region whatever the basin ({_efo}, {(_efdv or [''])[0]})")

print("all presentation checks passed" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)

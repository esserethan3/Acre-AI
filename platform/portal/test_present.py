"""Checks for the developer presentation mode (present.py): what the scrub removes, what it keeps, the records desk's
oil and gas views, the evidence checklist and the county test of the regional overview.

    python3 platform/portal/test_present.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import present  # noqa: E402

FAILS = []


def check(cond, what):
    print(("  [PASS] " if cond else "  [FAIL] ") + what)
    if not cond:
        FAILS.append(what)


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
check([c["label"] for c in s["geometry"]["constraints"]] == ["1% annual chance floodplain (SFHA)"], "the pipeline easement row leaves the constraints")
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
check("254" in present.RECORDS_NOTE and "under way" in present.RECORDS_NOTE, "the records statement says the work is in progress")

import criteria as cr  # noqa: E402
if os.path.isdir(cr.INDEX):                                   # the local index of large tracts, where this host has one
    print("the region's counts")
    _p = dict(cr.parse("residential subdivision of 2,500 acres or more in Mason, Blanco and Bell counties"), acres_basis="either")
    _con = cr.connect()
    _list, _by = cr.facts_list(_p, _con, limit=10000), cr.by_county(_p, _con)
    check(sum(c["matched"] for c in _by["counties"]) == _list["matched"],
          "the county-by-county counts add up to the list, on the same acreage basis (the roll's or the drawn outline's)")

print("all presentation checks passed" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)

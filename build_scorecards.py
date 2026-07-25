#!/usr/bin/env python3
"""
build_scorecards — run a set of real parcels through the live pipeline and dump
clean scorecards (with provenance) for the visual view to render.

Each parcel is scored exactly as score_parcel would: spec + live-feed overlay,
connectors assemble the attributes, landscore emits the 0-100 with a band. What
we additionally capture here is WHERE each attribute came from, so the view can
show the live data sources feeding the number.

    python3 build_scorecards.py            # writes scorecards.json
"""

from __future__ import annotations
import json
from datetime import date

from landspec import load
from landfeeds import apply_overlay, load_state
from landingest import ParcelRef, ManualConnector, DECLARED, assemble
from landscore import score

# label, county, apn, coords, story, and the minimal hand-keyed fields (gates +
# anything no live connector fills yet). Live connectors fill the rest.
PARCELS = [
    ("In-town New Braunfels", "Comal", "NB-DEMO", 29.703, -98.124,
     "TCEQ finds a public-water CCN — unlocks the 1-acre density tier.",
     {"parcel.gross_acres": 10, "parcel.over_edwards_recharge": True,
      "parcel.over_trinity_or_edwards": True, "parcel.road_frontage_ft": 200}),
    ("Guadalupe River tract", "Comal", "GUAD-DEMO", 29.7005, -98.1130,
     "FEMA puts half of it in the floodway — physical score collapses.",
     {"parcel.gross_acres": 40, "parcel.over_edwards_recharge": True,
      "parcel.over_trinity_or_edwards": True, "parcel.road_frontage_ft": 500}),
    ("Wimberley hill tract", "Hays", "WIM-DEMO", 29.9970, -98.0980,
     "OSRM routes real drive times; Hays Trinity is in an emergency moratorium.",
     {"parcel.gross_acres": 40, "parcel.over_trinity_or_edwards": True,
      "parcel.road_frontage_ft": 300}),
    ("West Travis parcel", "Travis", "TCAD-DEMO", 30.308, -97.945,
     "Travis CAD names the owner: out-of-state entity — acquisition signal.",
     {"parcel.over_trinity_or_edwards": True, "parcel.road_frontage_ft": 300}),
]

STRATEGY = "develop_and_sell_lots"


def scorecard(label, county_name, apn, lat, lon, story, fields):
    spec = load("county_rules.yaml")
    apply_overlay(spec, load_state())
    county = next(c for c in spec["counties"] if c["name"] == county_name)
    ref = ParcelRef(county=county_name, apn=apn, lat=lat, lon=lon,
                    acres=fields.get("parcel.gross_acres"))
    asm = assemble(ref, [ManualConnector(fields)] + DECLARED)
    r = score(spec, county, asm.parcel, STRATEGY)

    subs = []
    for k, s in r["subscores"].items():
        subs.append({"name": k, "value": s.value, "confidence": round(s.confidence, 2),
                     "drivers": s.drivers[:2], "penalties": s.penalties[:2]})
    prov = []
    for key, fv in sorted(asm.provenance.items()):
        prov.append({"field": key, "value": fv.value, "source": fv.source,
                     "confidence": round(fv.confidence, 2)})
    acq = r["subscores"]["acquisition"]
    return {
        "label": label, "county": county_name, "apn": apn, "story": story,
        "score": r["score"], "band": r["band"], "strategy": STRATEGY,
        "gates_passed": r["gates_passed"],
        "blocking_gates": [g[0] for g in r["blocking_gates"]],
        "coverage": asm.coverage, "unresolved": asm.unresolved,
        "subscores": subs, "provenance": prov,
        "conduct": getattr(acq, "conduct", "STANDARD"),
        "yield": {"ceiling": r["yield"]["ceiling_lots"],
                  "underwritable": r["yield"]["underwritable_lots"],
                  "note": r["yield"]["note"]},
    }


def main():
    cards = []
    for p in PARCELS:
        print(f"scoring {p[0]} ({p[1]}) ...")
        cards.append(scorecard(*p))
    out = {"generated": date.today().isoformat(), "strategy": STRATEGY, "cards": cards}
    with open("scorecards.json", "w") as fh:
        json.dump(out, fh, indent=2, default=str)
    print(f"wrote scorecards.json — {len(cards)} parcels")


if __name__ == "__main__":
    main()

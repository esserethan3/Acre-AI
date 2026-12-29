#!/usr/bin/env python3
"""
score_parcel — the product's front door.

Point it at ONE real parcel (a JSON file of what you know) and get the full
scorecard: gates, six sub-scores, composite with a confidence band, and the
provenance for every attribute used. This is the difference between a research
sheet and a tool you operate.

    python3 score_parcel.py                      # runs the built-in example
    python3 score_parcel.py my_parcel.json       # score your own
    python3 score_parcel.py my_parcel.json --strategy all
    python3 score_parcel.py my_parcel.json --json # machine-readable out

Parcel file shape:
    {
      "county": "Comal",
      "apn": "12345",
      "strategy": "develop_and_sell_lots",
      "fields": {
        "parcel.gross_acres": 40,
        "parcel.water_strategy": "individual_well",
        "parcel.over_edwards_recharge": true,
        "parcel.road_frontage_ft": 600,
        "parcel.sfha_fraction": 0.08,
        "ownership.tenure_years": 22,
        "ownership.owner_out_of_state": true,
        "location.lat": 29.81, "location.lon": -98.27
      }
    }

Any field you omit stays UNKNOWN and widens the band — by design. As real
connectors come online (see landingest.py), fewer fields need hand-keying.
"""

from __future__ import annotations
import json, argparse

from landspec import load, places_for
from landoverlay import Overlays
from landingest import ParcelRef, ManualConnector, DECLARED, assemble
from landfeeds import apply_overlay, load_state
from landscore import score, render, STRATEGIES


EXAMPLE = {
    "county": "Comal",
    "apn": "EXAMPLE-40AC",
    "strategy": "develop_and_sell_lots",
    "fields": {
        "parcel.gross_acres": 40.0,
        "parcel.water_strategy": "individual_well",
        "parcel.over_trinity_or_edwards": True,
        "parcel.over_edwards_recharge": True,
        "parcel.road_frontage_ft": 600.0,
        "parcel.sfha_fraction": 0.08,
        "ownership.tenure_years": 22,
        "ownership.owner_occupied": False,
        "ownership.owner_out_of_state": True,
        "ownership.listing_expired_unsold": True,
        "location.lat": 29.81,
        "location.lon": -98.27,
        "location.on_growth_corridor": True,
    },
}


def load_parcel(path: str | None) -> dict:
    if path is None:
        return EXAMPLE
    with open(path) as fh:
        return json.load(fh)


def run(doc: dict, strategy: str) -> dict:
    spec = load("county_rules.yaml")
    fed = apply_overlay(spec, load_state())          # merge live drought/CPM feeds
    county = next((c for c in spec["counties"] if c["name"] == doc["county"]), None)
    if county is None:
        raise SystemExit(f"county '{doc['county']}' not in spec")

    f = doc.get("fields", {})
    ref = ParcelRef(county=doc["county"], apn=doc.get("apn"), address=doc.get("address"),
                    lat=f.get("location.lat"), lon=f.get("location.lon"),
                    acres=f.get("parcel.gross_acres"))
    manual = ManualConnector(f)
    asm = assemble(ref, [manual, *DECLARED])     # manual wins ties; rest are backlog
    if "parcel.over_edwards_recharge" not in f:  # a zone keyed by hand stands, as every other field does
        asm.parcel.places = places_for(county, ref.lat, ref.lon, Overlays().hits)

    result = score(spec, county, asm.parcel, strategy)
    result["_assembled"] = asm
    return result


def emit_human(doc: dict, strategy: str) -> None:
    strategies = list(STRATEGIES) if strategy == "all" else [strategy]
    first = run(doc, strategies[0])
    asm = first["_assembled"]

    print("=" * 70)
    print(f"PARCEL  {doc.get('apn','(no apn)')}   {doc['county']} County")
    print("=" * 70)
    print(f"attribute coverage {asm.coverage:.0%}   "
          f"({len(asm.provenance)} resolved, {len(asm.unresolved)} awaiting a connector)")
    if asm.unresolved:
        print("  UNKNOWN (band-widening, not assumed):")
        for f in asm.unresolved:
            print(f"    · {f}")
    print("  SOURCED:")
    for key, fv in sorted(asm.provenance.items()):
        print(f"    · {key:<32} = {fv.value!r:<24} [{fv.source} · conf {fv.confidence:.2f}]")

    for strat in strategies:
        render(run(doc, strat) if strat != strategies[0] else first)

    acq = first["subscores"]["acquisition"]
    conduct = getattr(acq, "conduct", "STANDARD")
    eligible = first["gates_passed"] and conduct != "SENSITIVE"
    print("\n  BUY-LIST ELIGIBLE:", "yes" if eligible else "NO", end="")
    if not first["gates_passed"]:
        print(" — gated", end="")
    if conduct == "SENSITIVE":
        print(" — SENSITIVE conduct queue (owner-approach rules apply, not a ranked buy)", end="")
    print()


def emit_json(doc: dict, strategy: str) -> None:
    strategies = list(STRATEGIES) if strategy == "all" else [strategy]
    out = []
    for strat in strategies:
        r = run(doc, strat)
        asm = r.pop("_assembled")
        acq = r["subscores"]["acquisition"]
        # The conduct quarantine MUST survive serialization: a downstream buy list
        # built from this JSON has to see the SENSITIVE flag, or distress-signal
        # parcels leak into a ranked list — exactly what the conduct rules forbid.
        r["conduct"] = getattr(acq, "conduct", "STANDARD")
        r["sensitive_signals"] = getattr(acq, "sensitive_signals", [])
        r["buy_list_eligible"] = bool(r["gates_passed"]) and r["conduct"] != "SENSITIVE"
        r["subscores"] = {k: {"value": s.value, "confidence": s.confidence,
                              "drivers": s.drivers, "penalties": s.penalties}
                          for k, s in r["subscores"].items()}
        r["coverage"] = asm.coverage
        r["unresolved_fields"] = asm.unresolved
        out.append(r)
    print(json.dumps(out, indent=2, default=str))


def main() -> None:
    ap = argparse.ArgumentParser(description="Score one real parcel.")
    ap.add_argument("parcel", nargs="?", help="parcel JSON file (omit for example)")
    ap.add_argument("--strategy", default=None,
                    help="strategy profile, or 'all' (default: file's, else develop_and_sell_lots)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args()

    doc = load_parcel(args.parcel)
    strategy = args.strategy or doc.get("strategy", "develop_and_sell_lots")
    if strategy != "all" and strategy not in STRATEGIES:
        raise SystemExit(f"unknown strategy '{strategy}'. choose from: {', '.join(STRATEGIES)} | all")

    (emit_json if args.json else emit_human)(doc, strategy)


if __name__ == "__main__":
    main()

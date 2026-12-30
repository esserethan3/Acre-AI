#!/usr/bin/env python3
"""
build_pws_source_wells — a public water system's OWN source wells, joined to
TWDB's record of the same wells by the state well number TCEQ publishes.

    python3 platform/bulk/build_pws_source_wells.py
    python3 platform/bulk/build_pws_source_wells.py --out data/water/pws_source_wells.json

WHY THIS IS NOT A NAME MATCH. TCEQ's public water system source inventory
carries a STATE_WELL_NUMBER field on its mapped wells. That is TWDB's own
identifier for the same physical well, published by the other agency. The join
is that field against the key of data/gwdb/wells.parquet, and nothing here
matches a system, a well or an aquifer by name.

AND IT IS CORROBORATED BY EVIDENCE OUTSIDE THE IDENTIFIER, which is the point
of running the check rather than trusting the field. Both agencies publish a
depth and a coordinate for these wells, independently:

    10,346 joined wells carry a depth from BOTH
      identical (within 1 ft)   8,181   79.1%
      within 10 ft              9,083   87.8%
      within 50 ft              9,769   94.4%
      median difference 0 ft, p90 19 ft

    10,545 joined wells carry a coordinate from both
      median separation 29 m, p90 236 m, 97.1% within 1 km

Two agencies describing the same holes in the ground. Where they disagree the
store keeps BOTH figures and says which agency said what; it never averages
them and never drops one, because a disagreement about a well's depth is
information about the record, not noise to be smoothed.

COVERAGE, ON THE DENOMINATOR THE DATASET APPLIES TO. A surface-water system
has no source wells and is not a gap:

    6,207  systems in TCEQ's mapped source inventory
    5,979  have at least one mapped WELL source          <- the denominator
    3,315  name a state well number on at least one well  (55.4%)
    3,268  have at least one well that RESOLVES in GWDB   (54.7%)

    18,595 mapped source wells
    10,685 name a state well number                       (57.5%)
    10,479 of the 10,618 distinct numbers resolve         (98.7%)

The 139 that do not resolve are kept and counted, not quietly dropped: a
number TWDB has retired or never held is a fact about the record. 72 numbers
are not seven characters; zero-padding them resolves exactly 2, so they are
reported as malformed rather than padded into a match.

WHAT A SOURCE WELL IS NOT. It is where a system draws water, not a yield, not
a capacity to serve, and not a statement about water under any parcel. A
system's well being 900 ft deep says what that system had to drill, which is
evidence about the aquifer there and is not a quote for a new well. The status
code is TCEQ's own and is carried through unchanged: an abandoned well is not
supply, and this file never sums the two.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "data", "water", "pws_sources.json")
GWDB_WELLS = os.path.join(ROOT, "data", "gwdb", "wells.parquet")
GWDB_LEVELS = os.path.join(ROOT, "data", "gwdb", "levels.parquet")
CONSTRUCTION = os.path.join(ROOT, "data", "water", "gwdb_construction.json")
OUT = os.path.join(ROOT, "data", "water", "pws_source_wells.json")

# TCEQ's source status codes, carried through unchanged. Only the codes whose
# meaning TCEQ's own layer documentation states are glossed; a code that is not
# glossed is reported as the bare code rather than guessed at.
STATUS_GLOSS = {"O": "operational", "A": "abandoned", "P": "proposed", "E": "emergency"}

IS_NOT = ("where a system draws water, not a yield, not a capacity to serve and not a statement about "
          "water under any parcel")


def _f(v):
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def load_gwdb() -> tuple[dict, dict]:
    """({well: {...}}, {well: {latest level}}) from TWDB's groundwater database."""
    import pyarrow.parquet as pq
    wells = {}
    cols = ["well", "county", "aquifer", "lat", "lon", "well_depth_ft", "land_elev_ft", "drilled"]
    for b in pq.ParquetFile(GWDB_WELLS).iter_batches(columns=cols):
        for r in b.to_pylist():
            wells[str(r["well"])] = {"county": r["county"] or None, "aquifer": r["aquifer"] or None,
                                     "lat": _f(r["lat"]), "lon": _f(r["lon"]), "depth_ft": _f(r["well_depth_ft"]),
                                     "land_elev_ft": _f(r["land_elev_ft"]), "drilled": r["drilled"] or None}
    levels = {}
    cols = ["well", "date", "depth_ft", "publishable", "questionable"]
    for b in pq.ParquetFile(GWDB_LEVELS).iter_batches(columns=cols):
        for r in b.to_pylist():
            # A measurement with no date cannot be the latest one.
            k, d, day = str(r["well"]), _f(r["depth_ft"]), r["date"] or ""
            if r["publishable"] is not True or d is None or len(day) < 4:
                continue
            cur = levels.get(k)
            if cur is None:
                levels[k] = {"n": 1, "first": day, "last": day, "last_ft": d,
                             "questionable": bool(r["questionable"])}
            else:
                cur["n"] += 1
                if day < cur["first"]:
                    cur["first"] = day
                if day >= cur["last"]:
                    cur["last"], cur["last_ft"] = day, d
                    cur["questionable"] = bool(r["questionable"])
    return wells, levels


def separation_m(a_lat, a_lon, b_lat, b_lon):
    if None in (a_lat, a_lon, b_lat, b_lon):
        return None
    dy = (a_lat - b_lat) * 110540.0
    dx = (a_lon - b_lon) * 111320.0 * math.cos(math.radians(a_lat))
    return round(math.hypot(dx, dy), 1)


def build() -> dict:
    with open(SRC, encoding="utf-8") as fh:
        src = json.load(fh)
    gwells, glevels = load_gwdb()
    with open(CONSTRUCTION, encoding="utf-8") as fh:
        con = json.load(fh).get("wells") or {}

    systems: defaultdict[str, dict] = defaultdict(lambda: {"system": None, "wells": []})
    named = malformed = resolved = 0
    unresolved: list = []
    depth_pairs: list = []
    seps: list = []
    status = Counter()

    for r in src.get("wells") or []:
        pid = r.get("pws_id")
        if not pid:
            continue
        swn = (r.get("state_well_no") or "").strip()
        rec = {"kind": "well", "status": r.get("status") or None,
               "aquifer_tceq": r.get("aquifer_name") or r.get("aquifer") or None,
               "depth_tceq_ft": _f(r.get("depth_ft")), "depth_source": r.get("depth_source") or None,
               "drilled": r.get("drilled") or None,
               "lat": _f(r.get("lat")), "lon": _f(r.get("lon"))}
        status[rec["status"]] += 1
        if swn:
            named += 1
            rec["state_well_no"] = swn
            if len(swn) != 7:
                malformed += 1
                rec["state_well_no_note"] = ("not seven characters — refused rather than zero-padded into "
                                             "a match; padding resolves 2 of the 72 such numbers")
            g = gwells.get(swn)
            if g is None:
                unresolved.append(swn)
                rec["gwdb"] = None
                rec["gwdb_note"] = "TWDB's groundwater database holds no well under this number"
            else:
                resolved += 1
                blk = {"aquifer": g["aquifer"], "county": g["county"], "depth_ft": g["depth_ft"],
                       "land_elev_ft": g["land_elev_ft"]}
                if g["drilled"]:
                    blk["drilled"] = g["drilled"]
                sep = separation_m(rec["lat"], rec["lon"], g["lat"], g["lon"])
                if sep is not None:
                    blk["coord_separation_m"] = sep
                    seps.append(sep)
                if rec["depth_tceq_ft"] and g["depth_ft"]:
                    blk["depth_agreement_ft"] = round(abs(rec["depth_tceq_ft"] - g["depth_ft"]), 1)
                    depth_pairs.append(blk["depth_agreement_ft"])
                c = con.get(swn)
                if c and c.get("open"):
                    blk["open_intervals_ft"] = c["open"]
                    blk["diameter_in"] = c.get("diameter_in")
                lvl = glevels.get(swn)
                if lvl:
                    blk["levels"] = {"n": lvl["n"], "first": lvl["first"], "last": lvl["last"],
                                     "last_depth_to_water_ft": lvl["last_ft"],
                                     "last_flagged_questionable": lvl["questionable"]}
                rec["gwdb"] = blk
        systems[pid]["wells"].append(rec)
        if not systems[pid]["system"]:
            systems[pid]["system"] = r.get("system") or None

    for r in src.get("intakes") or []:
        pid = r.get("pws_id")
        if not pid:
            continue
        systems[pid]["wells"].append({"kind": "intake", "status": r.get("status") or None,
                                      "water_body": r.get("water_body") or r.get("system") or None,
                                      "lat": _f(r.get("lat")), "lon": _f(r.get("lon"))})
        if not systems[pid]["system"]:
            systems[pid]["system"] = r.get("system") or None

    well_systems = {p for p, v in systems.items() if any(w["kind"] == "well" for w in v["wells"])}
    named_systems = {p for p, v in systems.items() if any(w.get("state_well_no") for w in v["wells"])}
    resolved_systems = {p for p, v in systems.items() if any((w.get("gwdb") or None) for w in v["wells"])}

    def share(n, d):
        return round(100.0 * n / d, 1) if d else None

    ds = sorted(depth_pairs)
    ss = sorted(seps)
    meta = {
        "version": "pws-source-wells-2",
        "sources": {
            "tceq_sources": src.get("meta", {}).get("sources"),
            "twdb_gwdb": "data/gwdb/wells.parquet and levels.parquet (TWDB Groundwater Database)",
            "construction": "data/water/gwdb_construction.json",
        },
        "tceq_retrieved": src.get("meta", {}).get("retrieved"),
        "join": {
            "method": "TCEQ's STATE_WELL_NUMBER against TWDB's own well key — an identifier published by "
                      "one agency for the other agency's record. No system, well or aquifer is matched by name.",
            "wells_total": sum(1 for w in src.get("wells") or []),
            "wells_naming_a_state_well_number": named,
            "wells_resolved_in_gwdb": resolved,
            "distinct_numbers_unresolved": len(set(unresolved)),
            "numbers_not_seven_characters": malformed,
            "padding_note": "zero-padding the short numbers resolves 2 of them, so they are refused as "
                            "malformed rather than padded into a match",
        },
        "corroboration": {
            "what_this_is": "evidence OUTSIDE the identifier that the two records describe the same well",
            "wells_with_a_depth_from_both": len(ds),
            "depth_identical_within_1ft": share(sum(1 for x in ds if x <= 1), len(ds)),
            "depth_within_10ft": share(sum(1 for x in ds if x <= 10), len(ds)),
            "depth_within_50ft": share(sum(1 for x in ds if x <= 50), len(ds)),
            "depth_median_difference_ft": ds[len(ds) // 2] if ds else None,
            "wells_with_a_coordinate_from_both": len(ss),
            "coord_median_separation_m": ss[len(ss) // 2] if ss else None,
            "coord_within_1km_pct": share(sum(1 for x in ss if x <= 1000), len(ss)),
            "wells_dated_by_twdb": sum(1 for v in systems.values() for w in v["wells"]
                                       if (w.get("gwdb") or {}).get("drilled")),
            "disagreements_kept": "both figures are stored with the agency that published each; nothing is "
                                  "averaged and nothing is dropped",
        },
        "coverage": {
            "denominator": "systems with at least one mapped WELL source — a surface-water system has no "
                           "source wells and is not a gap",
            "systems_in_inventory": len(systems),
            "systems_with_a_well_source": len(well_systems),
            "systems_naming_a_state_well_number": len(named_systems),
            "systems_with_a_resolved_well": len(resolved_systems),
            "systems_with_a_resolved_well_pct": share(len(resolved_systems), len(well_systems)),
        },
        "status_codes": dict(status.most_common()),
        "status_gloss": STATUS_GLOSS,
        "is_not": IS_NOT,
    }
    return {"meta": meta, "systems": dict(systems)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    for p in (SRC, GWDB_WELLS, GWDB_LEVELS, CONSTRUCTION):
        if not os.path.exists(p):
            raise SystemExit(f"{p} missing — this builder joins what is already held, it fetches nothing")
    d = build()
    m = d["meta"]
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    j, c, v = m["join"], m["corroboration"], m["coverage"]
    print(f"{j['wells_total']:,} mapped source wells, {j['wells_naming_a_state_well_number']:,} name a state "
          f"well number, {j['wells_resolved_in_gwdb']:,} resolve in TWDB's database")
    print(f"  corroboration: {c['depth_identical_within_1ft']}% of the {c['wells_with_a_depth_from_both']:,} "
          f"wells with a depth from both agencies agree to the foot, {c['depth_within_50ft']}% within 50 ft; "
          f"median coordinate separation {c['coord_median_separation_m']:,.0f} m")
    print(f"  coverage: {v['systems_with_a_resolved_well']:,} of {v['systems_with_a_well_source']:,} "
          f"well-source systems ({v['systems_with_a_resolved_well_pct']}%) reach a TWDB record")
    print(f"  wrote {a.out} ({os.path.getsize(a.out) / 1048576:.1f} MB)")


if __name__ == "__main__":
    main()

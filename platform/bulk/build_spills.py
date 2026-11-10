#!/usr/bin/env python3
"""
build_spills — how often TCEQ's emergency responders are called out in each
Texas county, and to what, pulled once:

    python3 platform/bulk/build_spills.py

    data/spills/spills.json   per county: incidents since 2015 and over the
                              whole 2001-present record, split by the medium
                              affected (waste, water, air) and by nature

WHY THIS IS A COUNTY RATE AND NOT A DISTANCE. TCEQ's Emergency Response
dataset publishes 46,378 incidents with a county, a ZIP and a nearest city —
and NO COORDINATE. Every other environmental fact ACRE carries is a distance
because its source gives a point; this one cannot be, and the honest response
is to say so rather than to geocode a ZIP centroid and present a five-mile
smear as if it were a location. A ZIP centroid would put every release in
77879 at the same spot, which is not where any of them happened.

WHAT IT IS GOOD FOR ANYWAY. The rate is real information about a place: how
often something goes wrong badly enough that the state drives out, and whether
it goes into the ground, the water or the air. Harris County has 7,698
incidents on the record; most rural counties have a few dozen. A buyer
comparing two counties learns something true from that, and the county brief
is where it belongs — beside the county's debt and its disaster declarations,
which are county facts for the same reason.

WHAT IT IS NOT. Not a spill on or near any particular tract. Not a finding
about contamination — an incident is a REPORT that TCEQ logged, many are
resolved as nothing, and the dataset's own status codes include referrals to
other agencies. The parcel-level environmental facts stay where they are: the
registry distances from build_tceq, and the compliance histories from
build_enforcement.

TCEQ via data.texas.gov, public domain.
"""
from __future__ import annotations
import argparse, collections, json, os, ssl, sys, urllib.parse, urllib.request
from datetime import date
from typing import Any
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_tx_map import FIPS_NAME                                  # noqa: E402

API = "https://data.texas.gov/resource/xagr-a3x2.json"
COLS = "incid_track_num,rcvd_dt,loc_cnty_name,incident_nature,media_name"
PAGE = 50000
RECENT_FROM = 2015          # the window the disaster and NFIP reads already use
_CA = "/root/.ccr/ca-bundle.crt"

# TCEQ's nature codes carry three retired variants that say so in the value
# itself, plus a placeholder for programmes that do not code a nature. None of
# them describes an incident, and printing "BLANK - USED BY PROGRAMS NOT
# REQUIRING NATURE CODE" in a county brief would be worse than printing nothing.
UNINFORMATIVE = ("BLANK -", "DO NOT USE")

COUNTY_BY_UPPER = {n.upper(): n for n in FIPS_NAME.values()}


def pull() -> list:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    out, offset = [], 0
    while True:
        q = urllib.parse.urlencode({"$limit": PAGE, "$offset": offset, "$select": COLS})
        req = urllib.request.Request(f"{API}?{q}", headers={"User-Agent": "Mozilla/5.0"})
        page = json.loads(urllib.request.urlopen(req, timeout=300, context=ctx).read())
        out.extend(page)
        if len(page) < PAGE:
            return out
        offset += PAGE


def informative(nature: str | None) -> bool:
    n = (nature or "").upper()
    return bool(n) and not any(m in n for m in UNINFORMATIVE)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    print("TCEQ Emergency Response (data.texas.gov) → data/spills/spills.json")
    rows = pull()
    print(f"  {len(rows):,} incidents on the record")

    by: dict[str, dict[str, Any]] = collections.defaultdict(lambda: {
        "incidents": 0, "incidents_since_2015": 0,
        "media": collections.Counter(), "nature": collections.Counter(),
        "first": None, "last": None})
    unknown = collections.Counter()
    for r in rows:
        raw = (r.get("loc_cnty_name") or "").strip().upper()
        name = COUNTY_BY_UPPER.get(raw)
        if not name:
            unknown[raw or "(blank)"] += 1
            continue
        d = (r.get("rcvd_dt") or "")[:10]
        c = by[name]
        c["incidents"] += 1
        if d[:4].isdigit() and int(d[:4]) >= RECENT_FROM:
            c["incidents_since_2015"] += 1
        if r.get("media_name"):
            c["media"][r["media_name"].strip().lower()] += 1
        if informative(r.get("incident_nature")):
            c["nature"][r["incident_nature"].strip().title()] += 1
        if d:
            c["first"] = min(c["first"] or d, d)
            c["last"] = max(c["last"] or d, d)

    out = {}
    for name, c in by.items():
        out[name] = {"incidents": c["incidents"],
                     "incidents_since_2015": c["incidents_since_2015"],
                     "media": dict(c["media"].most_common()),
                     "top_natures": dict(c["nature"].most_common(5)),
                     "first_incident": c["first"], "last_incident": c["last"]}
    kept = sum(v["incidents"] for v in out.values())
    print(f"  {len(out)} counties, {kept:,} incidents placed")
    if unknown:
        print(f"  {sum(unknown.values()):,} not placed in a Texas county: "
              f"{dict(unknown.most_common(4))}")
    busiest = sorted(out.items(), key=lambda kv: -kv[1]["incidents_since_2015"])[:3]
    for n, v in busiest:
        print(f"    {n:<12} {v['incidents_since_2015']:>5,} since {RECENT_FROM}  "
              f"({v['incidents']:,} all time)  {v['media']}")
    if a.dry_run:
        return
    dest = os.path.join(ROOT, "data", "spills")
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, "spills.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    with open(os.path.join(dest, "spills.meta.json"), "w", encoding="utf-8") as fh:
        json.dump({"source": "TCEQ Emergency Response, data.texas.gov resource xagr-a3x2",
                   "url": API, "license": "public domain (State of Texas)",
                   "retrieved": date.today().isoformat(),
                   "incidents": kept, "counties": len(out),
                   "grain": "COUNTY — TCEQ publishes no coordinate for these incidents, "
                            "so this is a rate for the county and never a distance to a tract",
                   "note": "an incident is a report TCEQ logged, not a finding of "
                           "contamination; many are resolved as nothing or referred on"}, fh, indent=1)
    print(f"  wrote data/spills/spills.json ({os.path.getsize(os.path.join(dest, 'spills.json'))/1e3:.0f} kB)")


if __name__ == "__main__":
    main()

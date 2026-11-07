#!/usr/bin/env python3
"""
build_lpst — TCEQ's leaking petroleum storage tank (LPST) sites, open and closed, from TCEQ's own dataset on the Texas
Open Data Portal, each placed where its regulated-entity number matches a site this platform already holds:

    python3 platform/bulk/build_lpst.py

    data/water/lpst_sites.json      one record per release, keyed by TCEQ's LPST id

WHAT. TCEQ's "Leaking Petroleum Storage Tank (LPST) Sites" (data.texas.gov, hedz-nn4q) lists, in its own words, the
"Leaking Petroleum Storage Tank sites in Texas with associated PST Registration ID number(s), location information,
the date each site was reported to the TCEQ, and the closure date (if closed)". Each row is one release: its LPST id,
the regulated entity's number (RN), the PST registration ids, the county, the date it was reported and the date TCEQ
closed it.

WHY. The environment line reports the nearest registered petroleum storage tank, and a registration is not a release:
until now the leaking-tank record was not held, so the line could only say so (envscreen.py, and the Blocked item in
platform/docs/environmental-screen.md). A reported release is the record a buyer of land near a filling station wants.

NO COORDINATES. The dataset carries an address and no position. A release is placed only where its RN matches a site
held with a position inside Texas (TCEQ's tank layer gives 0, 0 for 4,383 of its 19,405 facilities), in this order: a registered tank facility in TCEQ's PST layer (data/facilities/tceq_sites.geojson,
the layer the environment pass measures tanks from), a placed water quality general permit or individual permit
authorization (wq_general_permits.json, wq_permits.json), then an industrial or hazardous waste or a solid waste site
from the same layer as the tanks. The RN names the physical site in every TCEQ program, so a match is the same place.
A placed point then takes the county test (countyplace.py): one more than a mile outside the county the release's own
record names is kept and never measured from. A release no held site carries is counted in its county and never
placed. Nothing is geocoded from an address.

KEPT: the LPST id, the RN, the PST registration ids, the county, the reported and closure dates, the TCEQ region, and
for a placed release its point, the held site it was placed from and its miles outside its own county.
NOT KEPT: the site's name, address, location description, city and ZIP. A site can be a person's property, and no
person's name or address is stored.

The rows read are held to the portal's own count (the portal sends no length); with fewer than 25,000 releases, an
LPST id that is not six digits or an id listed twice, nothing is written. A reported date after the day of the read is
kept as the list gives it and counted in the meta, as is a closure dated before its report. Queries follow the network
rule: a 403 or 407 is refused at once and never retried.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import countyplace                                                 # noqa: E402
import netrule                                                     # noqa: E402
import storeio                                                     # noqa: E402
from build_wq_permits import HOST, soda                            # noqa: E402  the same portal and client

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "lpst_sites.json")
SITES = os.path.join(ROOT, "data", "facilities", "tceq_sites.geojson")
GENERAL = os.path.join(ROOT, "data", "water", "wq_general_permits.json")
INDIVIDUAL = os.path.join(ROOT, "data", "water", "wq_permits.json")
DATASET = "hedz-nn4q"
PAGE_URL = f"{HOST}/d/{DATASET}"
FIELDS = ("lpst_id", "ref_num", "pst_reg", "county", "reported_date", "closure_date", "tceq_region")
MIN_RELEASES = 25000
_ID = re.compile(r"^\d{6}$")
_RN = re.compile(r"^RN\d{9}$")
# Where a release can be placed from, in the order tried, and the words for each.
SOURCES = {"pst": "a registered petroleum storage tank facility",
           "general_permit": "a water quality general permit site",
           "individual_permit": "a water quality individual permit site",
           "ihw": "an industrial or hazardous waste site",
           "msw": "a solid waste facility"}


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def record(row: dict, today: str) -> dict:
    """One portal row as the store keeps it, before it is placed; RuntimeError on an LPST id that is not six digits."""
    lid = _s(row.get("lpst_id"))
    if not _ID.match(lid):
        raise RuntimeError(f"an LPST id that is not six digits: {lid!r}; nothing is written")
    rn = _s(row.get("ref_num")).upper()
    reported = _s(row.get("reported_date"))[:10] or None
    closed = _s(row.get("closure_date"))[:10] or None
    pst = [x.strip().lstrip("0") for x in _s(row.get("pst_reg")).split(";") if x.strip().strip("0")]
    return {"lpst": lid, "rn": rn if _RN.match(rn) else None, "pst_ids": pst,
            "county": _s(row.get("county")).title() or None, "reported": reported, "closed": closed,
            "open": closed is None, "region": _s(row.get("tceq_region")) or None,
            "reported_after_read": bool(reported and reported > today),
            "closed_before_reported": bool(reported and closed and closed < reported),
            "lat": None, "lon": None, "placed_from": None, "off_county_mi": None}


def held_sites() -> dict:
    """{RN: (lat, lon, source)} from the held sites, the first source in SOURCES order winning, and, for a source
    that holds one RN at two points, the first point it lists. A point outside Texas is no position: TCEQ's tank layer
    puts 4,383 of its 19,405 facilities at 0, 0 (its own LAT_D and LONG_D are 0 there too), and such a facility places
    nothing, so a later source may."""
    out: dict[str, tuple] = {}

    def put(rn, lat, lon, src):
        rn = str(rn or "").strip().upper()
        try:
            y, x = float(lat), float(lon)
        except (TypeError, ValueError):
            return
        if _RN.match(rn) and rn not in out and 25.0 < y < 37.0 and -107.0 < x < -93.0:
            out[rn] = (y, x, src)

    with open(SITES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    for f in feats:
        p = f.get("properties") or {}
        if p.get("KIND") == "pst":
            lon, lat = f["geometry"]["coordinates"][:2]
            put(p.get("ID"), lat, lon, "pst")
    for path, src in ((GENERAL, "general_permit"), (INDIVIDUAL, "individual_permit")):
        if os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                for r in json.load(fh).get("permits") or []:
                    if r.get("off_county_mi") is not None and r["off_county_mi"] <= countyplace.CONFLICT_MI:
                        put(r.get("rn"), r.get("lat"), r.get("lon"), src)
    for kind in ("ihw", "msw"):
        for f in feats:
            p = f.get("properties") or {}
            if p.get("KIND") == kind:
                lon, lat = f["geometry"]["coordinates"][:2]
                put(p.get("ID"), lat, lon, kind)
    return out


def _read_dates() -> dict:
    """The read dates of the held sites a release is placed from."""
    out = {}
    try:
        with open(os.path.splitext(SITES)[0] + ".meta.json", encoding="utf-8") as fh:
            out["tceq_sites.geojson"] = json.load(fh).get("retrieved")
    except (OSError, ValueError):
        out["tceq_sites.geojson"] = None
    for path in (GENERAL, INDIVIDUAL):
        try:
            with open(path, encoding="utf-8") as fh:
                out[os.path.basename(path)] = (json.load(fh).get("meta") or {}).get("retrieved")
        except (OSError, ValueError):
            out[os.path.basename(path)] = None
    return out


def build() -> dict:
    today = _dt.date.today().isoformat()
    rows = soda(DATASET, {"$select": ",".join(FIELDS), "$order": "lpst_id", "$limit": 60000})
    netrule.counted(len(rows), netrule.portal_count(soda, DATASET, {}), DATASET)   # the portal sends no length
    if len(rows) < MIN_RELEASES:
        raise RuntimeError(f"the dataset holds {len(rows)} releases, fewer than {MIN_RELEASES}; nothing is written")
    recs = [record(r, today) for r in rows]
    if len({r["lpst"] for r in recs}) != len(recs):
        raise RuntimeError("an LPST id appears twice; nothing is written")
    sites = held_sites()
    off = countyplace.miles_outside()
    for r in recs:
        hit = sites.get(r["rn"]) if r["rn"] else None
        if hit:
            r["lat"], r["lon"], r["placed_from"] = hit
            if r["county"]:
                r["off_county_mi"] = off(r["county"], r["lat"], r["lon"])
    placed = [r for r in recs if r["off_county_mi"] is not None and r["off_county_mi"] <= countyplace.CONFLICT_MI]
    by_source: dict[str, int] = {}
    for r in recs:
        if r["placed_from"]:
            by_source[r["placed_from"]] = by_source.get(r["placed_from"], 0) + 1
    return {
        "meta": {
            "version": "lpst-sites-1",
            "retrieved": today,
            "source": PAGE_URL,
            "source_name": "Texas Commission on Environmental Quality - Leaking Petroleum Storage Tank (LPST) Sites",
            "releases": len(recs),
            "open": sum(1 for r in recs if r["open"]),
            "without_an_rn": sum(1 for r in recs if not r["rn"]),
            "matched_a_held_site": sum(by_source.values()),
            "matched_by_source": dict(sorted(by_source.items(), key=lambda kv: list(SOURCES).index(kv[0]))),
            "outside_own_county_over_1mi": sum(1 for r in recs if r["off_county_mi"] is not None
                                               and r["off_county_mi"] > countyplace.CONFLICT_MI),
            "county_not_held": sum(1 for r in recs if r["placed_from"] and r["off_county_mi"] is None),
            "placed": len(placed),
            "placed_open": sum(1 for r in placed if r["open"]),
            "no_reported_date": sum(1 for r in recs if not r["reported"]),
            "reported_after_read": sum(1 for r in recs if r["reported_after_read"]),
            "closed_before_reported": sum(1 for r in recs if r["closed_before_reported"]),
            "sources": SOURCES,
            "sources_read": _read_dates(),
            "kept": "LPST id, RN, PST registration ids, county, reported and closure dates, TCEQ region; for a placed "
                    "release its point, the held site it was placed from and its miles outside its own county",
            "not_kept": "the site's name, address, location description, city and ZIP: a site can be a person's "
                        "property",
            "note": "a release is a case TCEQ opened on a reported leak, not a measurement under any parcel, and a "
                    "closed case is one TCEQ closed, not a finding that the ground is clean. The list carries no "
                    "position: a release is placed only where its RN matches a held site, and is otherwise counted "
                    "in its county",
        },
        "releases": sorted(recs, key=lambda r: r["lpst"]),
    }


def main() -> int:
    store = build()
    storeio.write_json(OUT_PATH, store)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['releases']:,} releases ({m['open']:,} open), {m['matched_a_held_site']:,} matched a held "
          f"site, {m['placed']:,} placed ({m['placed_open']} open), {m['outside_own_county_over_1mi']} over a mile "
          f"outside their own county; {m['reported_after_read']} reported after the read, "
          f"{m['closed_before_reported']} closed before they were reported")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

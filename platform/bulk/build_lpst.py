#!/usr/bin/env python3
"""
build_lpst — TCEQ's leaking petroleum storage tank (LPST) sites, open and closed, from TCEQ's own dataset on the Texas
Open Data Portal, each placed at the point TCEQ's own LPST map gives it, or else where its regulated-entity number
matches a site this platform already holds:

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

WHERE A RELEASE IS. The dataset carries an address and no position, and nothing here is geocoded from an address.
TCEQ's own map of the cases (gisweb.tceq.texas.gov, Public/LPST, layer 0; in its metadata, "the geographic location of
all 'Active' and 'Inactive' Leaking Petroleum Storage Tank (LPST) cases or sites within the State of Texas") gives a
point for each case it lists, keyed by the same LPST id, with TCEQ's code for how the point was obtained (HORZ_METH,
in the codes of TCEQ's Spatial Data Dictionary (Point), METHODS below): on 2026-11-07 it listed 29,851 of the 29,866
releases, most placed by TCEQ by address matching to a house number and many from digital orthophoto quarter quads.
That point is a release's first. A release the map does not list (the newest cases, which the dataset carries before
the map does) is placed where its RN matches a site held with a position inside Texas, in this order: a registered
tank facility in TCEQ's PST layer (data/facilities/tceq_sites.geojson, the layer the environment pass measures tanks
from; it gives 0, 0 for 4,383 of its 19,405 facilities), a placed water quality general permit or individual permit
authorization (wq_general_permits.json, wq_permits.json), then an industrial or hazardous waste or a solid waste site
from the same layer as the tanks. The RN names the physical site in every TCEQ program, so a match is the same place.
Where the map and an RN match both place a release, the meta says how far apart the two points are: a cross-check of
the two, never a correction of either.

A point the map gives three or more regulated entities at once (to five decimals, SHARED) is kept and marked with how
many: an address matched to a town or a street rather than to a house puts unrelated sites on one point. Every placed
point then takes the county test (countyplace.py): one more than a mile outside the county the release's own record
names is kept and never measured from. So is a map point more than a mile from the registered tank facility TCEQ's
tank layer holds under the same RN (tank_apart_m): the two are TCEQ's points for one site, and they agree within 19 m
at the median, so one that far apart disagrees with itself, and nothing says which of the two is right. A release with
no point is counted in its county and never placed.

KEPT: the LPST id, the RN, the PST registration ids, the county, the reported and closure dates, the TCEQ region, and
for a placed release its point, where the point came from, TCEQ's code for how a map point was obtained, how many
regulated entities share it (three or more), its metres from the site's registered tank facility where both are held,
and its miles outside its own county.
NOT KEPT: the site's name, address, location description, city and ZIP, from the dataset or the map, nor the map's
free-text description of a point (HORZ_DESC). None of them is requested. A site can be a person's property, and no
person's name or address is stored.

The rows read are held to the portal's own count (the portal sends no length), and the map's points to the map's own
count; with fewer than 25,000 releases, an LPST id that is not six digits or an id listed twice, in either, nothing is
written. A reported date after the day of the read is kept as the list gives it and counted in the meta, as is a
closure dated before its report. Queries follow the network rule: a 403 or 407 is refused at once and never retried.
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
from arcgis_pull import query                                      # noqa: E402  the network rule for map services
from positions import Tally, keep                                  # noqa: E402  the map's published precision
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
# TCEQ's own map of the cases, and the only fields asked of it: never its site name, address, address description,
# city, ZIP or free-text description of the point.
MAP_LAYER = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/LPST/MapServer/0"
MAP_FIELDS = ("OBJECTID", "LPST_ID", "RN", "LAT_DD", "LONG_DD", "HORZ_METH", "HORZ_DATE")
MAP_PAGE = 1000
SHARED = 3
# TCEQ's codes for how a point was obtained, in the words of its Spatial Data Dictionary (Point)
# (https://www.tceq.texas.gov/gis/datadict_point.html), for the codes the map uses. The map also spells some codes its
# own way (ADDMT_NUM, ADDMATnUM, ADMAT_INT, ADDNAT) and uses some the dictionary does not define (ADDMAT, LAT/LONG,
# MAP): each is kept as the map gives it, and the reader names an undefined code as the code.
METHODS = {"ADDMAT_NUM": "Address Matching - House Number", "ADDMAT_INT": "Address Matching - Intersection",
           "DOQ": "Digital Orthophoto Quarter Quads", "UNKNOWN": "Method Unknown"}
# Where a release's point comes from, in the order tried, and the words for each.
SOURCES = {"lpst_map": "TCEQ's own point for the release on its leaking petroleum storage tank map",
           "pst": "a registered petroleum storage tank facility",
           "general_permit": "a water quality general permit site",
           "individual_permit": "a water quality individual permit site",
           "ihw": "an industrial or hazardous waste site",
           "msw": "a solid waste facility"}
MILE_M = 1609.344


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _in_texas(y: float, x: float) -> bool:
    return 25.0 < y < 37.0 and -107.0 < x < -93.0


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
            "lat": None, "lon": None, "placed_from": None, "method": None, "shared_by": None, "tank_apart_m": None,
            "off_county_mi": None}


def placed(r: dict) -> bool:
    """A point the readers measure from: inside the county its own record names, to a mile, and, where the site's
    registered tank facility is also held, within a mile of it."""
    return (r["off_county_mi"] is not None and r["off_county_mi"] <= countyplace.CONFLICT_MI
            and (r["tank_apart_m"] is None or r["tank_apart_m"] <= MILE_M))


def map_rows() -> list[dict]:
    """Every point on TCEQ's LPST map, MAP_FIELDS only, held to the layer's own count."""
    n = int(query(MAP_LAYER, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    rows: list[dict] = []
    while len(rows) < n:
        d = query(MAP_LAYER, {"where": "1=1", "outFields": ",".join(MAP_FIELDS), "returnGeometry": "false",
                              "orderByFields": "OBJECTID", "resultOffset": len(rows), "resultRecordCount": MAP_PAGE,
                              "f": "json"})
        got = [f.get("attributes") or {} for f in d.get("features") or []]
        if not got:
            raise RuntimeError(f"TCEQ's LPST map stopped at {len(rows):,} of the {n:,} points it counts; nothing is "
                               "written")
        rows.extend(got)
    if n < 0 or len(rows) != n or len({r.get("OBJECTID") for r in rows}) != n:
        raise RuntimeError(f"{len(rows):,} points read against the {n:,} TCEQ's LPST map counts; nothing is written")
    return rows


def map_points(rows: list[dict]) -> tuple[dict, dict]:
    """({LPST id: {lat, lon, method, rn, shared_by}}, {outside_texas, decimals_published, collected}) from the map's
    rows. The map keeps the id as a number, so it is padded to the list's six digits; an id that is not a number of at
    most six digits, or one listed twice, stops the build. A point outside Texas is no position. A coordinate keeps the
    decimals the map publishes, to eight (positions.keep). shared_by is how many regulated entities the map puts on the
    same point, to five decimals, where that is SHARED or more. collected counts the points by the year TCEQ gives for
    collecting them (HORZ_DATE, YYYYMMDD), which is not kept per release."""
    pts: dict[str, dict] = {}
    seen: set[str] = set()
    outside = 0
    at: dict[tuple, set] = {}
    tally = Tally()
    years: list[int] = []
    undated = 0
    for a in rows:
        lid = _s(a.get("LPST_ID"))
        if not lid.isdigit() or len(lid) > 6:
            raise RuntimeError(f"TCEQ's LPST map lists an id that is not an LPST id: {lid!r}; nothing is written")
        lid = lid.zfill(6)
        if lid in seen:
            raise RuntimeError(f"TCEQ's LPST map lists LPST {lid} twice; nothing is written")
        seen.add(lid)
        try:
            y, x = keep(a.get("LAT_DD")), keep(a.get("LONG_DD"))
        except (TypeError, ValueError):
            y = x = None
        if y is None or x is None or not _in_texas(y, x):
            outside += 1
            continue
        rn = _s(a.get("RN")).upper() or None
        tally.add(a.get("LAT_DD"), a.get("LONG_DD"))
        day = _s(a.get("HORZ_DATE"))
        if re.match(r"^(19|20)\d{6}$", day):
            years.append(int(day[:4]))
        else:
            undated += 1
        pts[lid] = {"lat": y, "lon": x, "method": _s(a.get("HORZ_METH")) or None, "rn": rn}
        at.setdefault((round(y, 5), round(x, 5)), set()).add(rn or f"LPST {lid}")
    for p in pts.values():
        k = len(at[(round(p["lat"], 5), round(p["lon"], 5))])
        p["shared_by"] = k if k >= SHARED else None
    return pts, {"outside_texas": outside, "decimals_published": tally.meta(),
                 "collected": {"before_2000": sum(1 for y in years if y < 2000),
                               "from_2000": sum(1 for y in years if y >= 2000), "undated": undated,
                               "first_year": min(years) if years else None, "last_year": max(years) if years else None}}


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
        if _RN.match(rn) and rn not in out and _in_texas(y, x):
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


def _metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    from pyproj import Geod                       # along the GRS80 ellipsoid, as the readers measure (round 7, step 62)
    return Geod(ellps="GRS80").inv(lon1, lat1, lon2, lat2)[2]


def _spread(ds: list[float]) -> dict | None:
    """How far apart two placements of the same releases are: the median and 90th percentile, and how many agree
    within 100 m or differ by more than a mile."""
    if not ds:
        return None
    ds = sorted(ds)
    q = lambda p: round(ds[int(p * (len(ds) - 1))])  # noqa: E731
    return {"releases": len(ds), "median_m": q(0.5), "p90_m": q(0.9), "within_100_m": sum(1 for d in ds if d <= 100),
            "over_1_mi": sum(1 for d in ds if d > MILE_M)}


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
    mrows = map_rows()
    pts, minfo = map_points(mrows)
    sites = held_sites()
    off = countyplace.miles_outside()
    apart: dict[str, list[float]] = {}
    rn_differs = 0
    for r in recs:
        p = pts.get(r["lpst"])
        hit = sites.get(r["rn"]) if r["rn"] else None
        if p:
            r["lat"], r["lon"], r["placed_from"] = p["lat"], p["lon"], "lpst_map"
            r["method"], r["shared_by"] = p["method"], p["shared_by"]
            rn_differs += bool(p["rn"] and r["rn"] and p["rn"] != r["rn"])
            if hit:
                d_m = _metres(p["lat"], p["lon"], hit[0], hit[1])
                apart.setdefault(hit[2], []).append(d_m)
                if hit[2] == "pst":
                    r["tank_apart_m"] = round(d_m)
        elif hit:
            r["lat"], r["lon"], r["placed_from"] = hit
        if r["placed_from"] and r["county"]:
            r["off_county_mi"] = off(r["county"], r["lat"], r["lon"])
    listed = {r["lpst"] for r in recs}
    kept = [r for r in recs if placed(r)]
    by_source: dict[str, int] = {}
    by_method: dict[str, int] = {}
    for r in recs:
        if r["placed_from"]:
            by_source[r["placed_from"]] = by_source.get(r["placed_from"], 0) + 1
        if r["placed_from"] == "lpst_map":
            k = r["method"] or "none given"
            by_method[k] = by_method.get(k, 0) + 1
    return {
        "meta": {
            "version": "lpst-sites-2",
            "retrieved": today,
            "source": PAGE_URL,
            "source_name": "Texas Commission on Environmental Quality - Leaking Petroleum Storage Tank (LPST) Sites",
            "releases": len(recs),
            "open": sum(1 for r in recs if r["open"]),
            "without_an_rn": sum(1 for r in recs if not r["rn"]),
            "map": {
                "source": MAP_LAYER,
                "source_name": "Texas Commission on Environmental Quality - Leaking Petroleum Storage Tank Cleanups "
                               "(Public/LPST map layer)",
                "points": len(mrows),
                **minfo,
                "ids_not_on_the_list": sum(1 for k in pts if k not in listed),
                "rn_differs_from_the_list": rn_differs,
                "methods": METHODS,
                "shared_threshold": SHARED,
            },
            "on_the_map": by_source.get("lpst_map", 0),
            "not_on_the_map": sum(1 for r in recs if r["placed_from"] != "lpst_map"),
            "on_the_map_by_method": dict(sorted(by_method.items(), key=lambda kv: -kv[1])),
            "on_a_shared_point": sum(1 for r in recs if r["shared_by"]),
            "with_a_point": sum(by_source.values()),
            "points_by_source": dict(sorted(by_source.items(), key=lambda kv: list(SOURCES).index(kv[0]))),
            "map_and_rn_cross_check": {
                "all": _spread([d for ds in apart.values() for d in ds]),
                "by_source": {k: _spread(apart[k]) for k in SOURCES if k in apart},
                "note": "where TCEQ's map and an RN match both place a release, how far apart the two points are; the "
                        "map's point is the one kept",
            },
            "outside_own_county_over_1mi": sum(1 for r in recs if r["off_county_mi"] is not None
                                               and r["off_county_mi"] > countyplace.CONFLICT_MI),
            "apart_from_its_tank_over_1mi": sum(1 for r in recs if r["off_county_mi"] is not None
                                                and r["off_county_mi"] <= countyplace.CONFLICT_MI
                                                and r["tank_apart_m"] is not None and r["tank_apart_m"] > MILE_M),
            "county_not_held": sum(1 for r in recs if r["placed_from"] and r["off_county_mi"] is None),
            "placed": len(kept),
            "placed_open": sum(1 for r in kept if r["open"]),
            "no_reported_date": sum(1 for r in recs if not r["reported"]),
            "reported_after_read": sum(1 for r in recs if r["reported_after_read"]),
            "closed_before_reported": sum(1 for r in recs if r["closed_before_reported"]),
            "sources": SOURCES,
            "sources_read": _read_dates(),
            "kept": "LPST id, RN, PST registration ids, county, reported and closure dates, TCEQ region; for a placed "
                    "release its point, where the point came from, TCEQ's code for how a map point was obtained, how "
                    "many regulated entities share it (three or more), its metres from the site's registered tank "
                    "facility where both are held, and its miles outside its own county",
            "not_kept": "the site's name, address, location description, city and ZIP, from the dataset or the map, and "
                        "the map's free-text description of a point: a site can be a person's property",
            "note": "a release is a case TCEQ opened on a reported leak, not a measurement under any parcel, and a "
                    "closed case is one TCEQ closed, not a finding that the ground is clean. The list carries no "
                    "position: a release is placed at the point TCEQ's own LPST map gives it, most of them obtained by "
                    "TCEQ by address matching, or where the map does not list it, where its RN matches a held site. A "
                    "point more than a mile outside the county the release's own record names, or more than a mile "
                    "from the site's registered tank facility, is kept and never measured from; a release with no "
                    "point is counted in its county",
        },
        "releases": sorted(recs, key=lambda r: r["lpst"]),
    }


def main() -> int:
    store = build()
    storeio.write_json(OUT_PATH, store)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['releases']:,} releases ({m['open']:,} open), {m['on_the_map']:,} on TCEQ's map and "
          f"{m['with_a_point'] - m['on_the_map']:,} more through a held site, {m['placed']:,} placed "
          f"({m['placed_open']} open), {m['outside_own_county_over_1mi']} over a mile outside their own county and "
          f"{m['apart_from_its_tank_over_1mi']} over a mile from their own tank facility, "
          f"{m['on_a_shared_point']} on a point the map gives {SHARED} or more regulated entities; "
          f"{m['reported_after_read']} reported after the read, {m['closed_before_reported']} closed before they "
          f"were reported")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

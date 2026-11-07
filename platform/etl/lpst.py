"""TCEQ's leaking petroleum storage tank (LPST) releases, open and closed, read at render time from
data/water/lpst_sites.json (build_lpst.py, from TCEQ's own dataset on the Texas Open Data Portal), for the
leaking_tanks site line beside the environment line.

The list carries no position. A release is placed only where its regulated-entity number matches a site held with
one (a registered tank facility first), and a point more than a mile outside the county its own record names is not
measured from; the rest are counted in their county. Within the tank radius the environment pass searches (2 km),
this reader names how many releases are placed, how many are still open and the nearest of each, with the dates TCEQ
gives, and says how many of the county's releases no held site places. A release is a case TCEQ opened on a reported
leak, not a measurement under the parcel, and a closed case is one TCEQ closed, not a finding that the ground is
clean. No site is named: the store keeps no name or address. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "water", "lpst_sites.json")
from pointgrid import grid, within  # noqa: E402

RADIUS_M = 2000.0                 # envscreen.RADII["petroleum_tanks_m"]: the radius the tanks are searched at
CONFLICT_MI = 1.0                 # countyplace.CONFLICT_MI


def _placed(r: dict) -> bool:
    return (r.get("lat") is not None and r.get("lon") is not None and r.get("off_county_mi") is not None
            and r["off_county_mi"] <= CONFLICT_MI)


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    recs = list(d.get("releases") or [])
    placed = [r for r in recs if _placed(r)]
    counties: dict[str, dict[str, int]] = {}
    for r in recs:
        c = counties.setdefault(str(r.get("county") or "").lower(), {"releases": 0, "open": 0, "unplaced": 0,
                                                                     "unplaced_open": 0})
        c["releases"] += 1
        c["open"] += bool(r.get("open"))
        if not _placed(r):
            c["unplaced"] += 1
            c["unplaced_open"] += bool(r.get("open"))
    return d.get("meta") or {}, placed, grid(placed), counties


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def county(name) -> dict | None:
    """{releases, open, unplaced, unplaced_open} for a county, or None for one the list does not name."""
    return _load()[3].get(str(name or "").strip().lower())


def near(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(release, metres)] for the placed releases within the radius, nearest first."""
    _m, pts, g, _c = _load()
    if not pts or lat is None or lon is None:
        return []
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    return [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m)]


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def _when(r: dict) -> str:
    rep = r.get("reported")
    if not rep:
        s = "reported on no date the list gives"
    elif r.get("reported_after_read"):
        s = f"reported {rep} as the list gives it, a date after the read"
    else:
        s = f"reported {rep}"
    if r.get("closed"):
        s += f" and closed {r['closed']}"
    return s


def describe(lat, lon, county_name: str | None = None, radius_m: float = RADIUS_M) -> str | None:
    """The leaking_tanks line, or None without a position or a store."""
    m = meta()
    if not m or lat is None or lon is None:
        return None
    hits = near(lat, lon, radius_m)
    km = f"{radius_m / 1000:g} km"
    where = f" of the centroid{' in ' + county_name + ' County' if county_name else ''}"
    read = f"TCEQ's leaking petroleum storage tank list (read {m.get('retrieved') or 'undated'})"
    if hits:
        n = len(hits)
        opened = [(r, d) for r, d in hits if r.get("open")]
        s = f"leaking petroleum storage tanks: {read} places {n} reported release{'s' if n != 1 else ''} within {km}{where}"
        if opened:
            ro, do = opened[0]
            s += (f", {len(opened)} still open, {'the nearest ' if len(opened) > 1 else ''}{_dist(do)} away "
                  f"(LPST {ro['lpst']}, {_when(ro)})")
        else:
            s += ", none still open"
        r0, d0 = hits[0]
        if not opened or r0 is not opened[0][0]:
            s += f"; the nearest, {_dist(d0)} away, is LPST {r0['lpst']}, {_when(r0)}"
    else:
        s = f"leaking petroleum storage tanks: {read} places no reported release within {km}{where}"
    c = county(county_name) if county_name else None
    if c and c["unplaced"]:
        uo = f"{c['unplaced_open']:,} open" if c["unplaced_open"] else "none open"
        s += (f"; {county_name} County has {c['releases']:,} release{'s' if c['releases'] != 1 else ''} on the list "
              f"({c['open']:,} open), {c['unplaced']:,} of them ({uo}) at sites no held layer places, which are "
              "counted, never measured from")
    return (s + " — a release is a case TCEQ opened on a reported leak, not a measurement under this parcel, and a closed "
            "case is one TCEQ closed, not a finding that the ground is clean; the list carries no position, so a release "
            "is placed only where its regulated-entity number matches a registered tank, permitted or waste site held "
            "here, and a point more than a mile outside the county its own record names is not measured from")

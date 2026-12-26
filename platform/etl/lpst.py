"""TCEQ's leaking petroleum storage tank (LPST) releases, open and closed, read at render time from
data/water/lpst_sites.json (build_lpst.py, from TCEQ's own dataset on the Texas Open Data Portal and TCEQ's own LPST
map), for the leaking_tanks site line beside the environment line.

The list carries no position. A release is placed at the point TCEQ's own LPST map gives it, most of them obtained by
TCEQ by address matching, or, where the map does not list it yet, where its regulated-entity number matches a site held
with one (a registered tank facility first). A point more than a mile outside the county its own record names, or more
than a mile from the site's registered tank facility, is not measured from; those, and a release with no point, are
counted in their county. Within the tank radius the environment pass searches (2 km), this reader names how many
releases are placed, how many are still open and the nearest of each, with the dates TCEQ gives and how TCEQ obtained
the point, and says how many of the county's releases are never measured from. A release is a case TCEQ opened on a
reported leak, not a measurement under the parcel, and a closed case is one TCEQ closed, not a finding that the ground
is clean. No site is named: the store keeps no name or address. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "water", "lpst_sites.json")
import packedrows  # noqa: E402
from pointgrid import MILE_M, Points, grid, rows_within  # noqa: E402

RADIUS_M = 2000.0                 # envscreen.RADII["petroleum_tanks_m"]: the radius the tanks are searched at
CONFLICT_MI = 1.0                 # countyplace.CONFLICT_MI
# How TCEQ obtained a point on its map, in plain words for the codes of its Spatial Data Dictionary (Point) and the
# map's own spellings of some of them (build_lpst.METHODS); a code the dictionary does not define is named as the code.
HOW = {"ADDMAT_NUM": "by address matching to a house number", "ADDMT_NUM": "by address matching to a house number",
       "ADDMATnUM": "by address matching to a house number", "ADDMAT_INT": "by address matching to an intersection",
       "ADMAT_INT": "by address matching to an intersection", "DOQ": "from aerial photographs",
       "UNKNOWN": "by a method TCEQ records as unknown"}


def _placed(r: dict) -> bool:
    return (r.get("lat") is not None and r.get("lon") is not None and r.get("off_county_mi") is not None
            and r["off_county_mi"] <= CONFLICT_MI
            and (r.get("tank_apart_m") is None or r["tank_apart_m"] <= MILE_M))


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    placed: list[bool] = []
    counties: dict[str, dict[str, int]] = {}

    def each(block: list) -> None:
        for r in block:
            c = counties.setdefault(str(r.get("county") or "").lower(), {"releases": 0, "open": 0, "unplaced": 0,
                                                                         "unplaced_open": 0})
            c["releases"] += 1
            c["open"] += bool(r.get("open"))
            placed.append(_placed(r))
            if not placed[-1]:
                c["unplaced"] += 1
                c["unplaced_open"] += bool(r.get("open"))

    d = packedrows.load(PATH, "releases", at=("lat", "lon"), each=each)
    pts = Points.of(d.get("releases"), keep=placed)
    return d.get("meta") or {}, pts, grid(pts), counties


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
    return rows_within(pts, g, lat, lon, radius_m)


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


def _how(r: dict) -> str:
    """Where a release's point came from: TCEQ's map, with how TCEQ obtained it and, for a point the map gives three or
    more regulated entities, that it may mark a town or street; or the held site its regulated-entity number matched."""
    src = r.get("placed_from")
    if src == "lpst_map":
        code = r.get("method")
        s = "placed on TCEQ's map " + (HOW.get(code or "") or (f"by the method TCEQ codes {code}" if code
                                                         else "by a method TCEQ does not give"))
        if r.get("shared_by"):
            s += (f", a point it gives {r['shared_by']} regulated entities, which may mark a town or street rather "
                  "than the site")
        return s
    if src:
        site = (meta().get("sources") or {}).get(src) or "a held site"
        return f"placed at {site} with its regulated-entity number, TCEQ's map not listing it"
    return ""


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
                  f"(LPST {ro['lpst']}, {_when(ro)}, {_how(ro)})")
        else:
            s += ", none still open"
        r0, d0 = hits[0]
        if not opened or r0 is not opened[0][0]:
            s += f"; the nearest, {_dist(d0)} away, is LPST {r0['lpst']}, {_when(r0)}, {_how(r0)}"
    else:
        s = f"leaking petroleum storage tanks: {read} places no reported release within {km}{where}"
    c = county(county_name) if county_name else None
    if c and c["unplaced"]:
        uo = f"{c['unplaced_open']:,} open" if c["unplaced_open"] else "none open"
        s += (f"; {county_name} County has {c['releases']:,} release{'s' if c['releases'] != 1 else ''} on the list "
              f"({c['open']:,} open), {c['unplaced']:,} of them ({uo}) counted but never measured from, with no point "
              "or one more than a mile outside the county or from the site's registered tank facility")
    return (s + " — a release is a case TCEQ opened on a reported leak, not a measurement under this parcel, and a closed "
            "case is one TCEQ closed, not a finding that the ground is clean; the list carries no position, so a "
            "release is placed at the point TCEQ's own leaking-tank map gives it, most of them obtained by TCEQ by "
            "matching an address, or, where the map does not list it, at a registered tank, permitted or waste site "
            "held here with its regulated-entity number")

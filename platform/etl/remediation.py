"""TCEQ's remediation program sites, read at render time from data/water/remediation_sites.json
(build_remediation_sites.py, from TCEQ's own map layer for each program), for the cleanup_programs site line beside the
environment and leaking tanks lines: the Voluntary Cleanup Program (VCP), Industrial and Hazardous Waste Corrective
Action (IHWCA) and the Innocent Owner/Operator Program (IOP).

Within 2 km of the centroid (the radius the leaking tanks line and the environment pass's tank search use), the line
counts each program's sites placed there and names the nearest of each, with how TCEQ obtained its point, and says how
many of the county's sites are counted but never measured from, their point more than a mile outside the county the
layer gives them. A site on a program's layer is one TCEQ took into the program. The layers carry no status and no
certificate, so a site may have finished its cleanup, withdrawn or still be in the program: the line never calls a site
clean, or contaminated now, and a site is not a measurement on the parcel. Where a certificate was issued, it says what
the certificate does, after the layers' own descriptions: a VCP certificate of completion protects parties not
responsible for the contamination, later lenders and buyers among them, from liability to the state for the site's
cleanup; an innocent owner/operator certificate does not pass to a later buyer or operator. The line says "owner"
only in the program's own name, which the suite's whole-export checks that no owner name is printed set aside. No
site is named: the store keeps no name or address. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "water", "remediation_sites.json")
from pointgrid import grid, within  # noqa: E402

RADIUS_M = 2000.0                 # lpst.RADIUS_M, envscreen.RADII["petroleum_tanks_m"]
CONFLICT_MI = 1.0                 # countyplace.CONFLICT_MI
ORDER = ("vcp", "ihwca", "iop")
LABEL = {"vcp": "VCP", "ihwca": "IHWCA", "iop": "IOP"}
NAME = {"vcp": "the Voluntary Cleanup Program", "ihwca": "Industrial and Hazardous Waste Corrective Action",
        "iop": "the Innocent Owner/Operator Program"}
# How TCEQ obtained a point, in plain words for the codes its Spatial Data Dictionary (Point) defines; the layers' own
# spelling ADDNAMT_NUM is read as ADDMAT_NUM, and a code the dictionary does not define is named as the code.
HOW = {"ADDMAT_NUM": "by address matching to a house number", "ADDNAMT_NUM": "by address matching to a house number",
       "ADDMAT_INT": "by address matching to an intersection", "ADDMAT_CL": "by address matching to a center line",
       "ADDMAT_MID": "by address matching to the midpoint of a line", "DOQ": "from aerial photographs",
       "GPS_DIFF": "by GPS with differential correction", "UNKNOWN": "by a method TCEQ records as unknown"}


def _placed(r: dict) -> bool:
    return (r.get("lat") is not None and r.get("lon") is not None and r.get("off_county_mi") is not None
            and r["off_county_mi"] <= CONFLICT_MI)


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    recs = list(d.get("sites") or [])
    placed = [r for r in recs if _placed(r)]
    counties: dict[str, dict[str, int]] = {}
    for r in recs:
        c = counties.setdefault(str(r.get("county") or "").lower(), {"sites": 0, "unplaced": 0})
        c["sites"] += 1
        c["unplaced"] += not _placed(r)
    return d.get("meta") or {}, placed, grid(placed), counties


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def county(name) -> dict | None:
    """{sites, unplaced} across the three programs for a county, or None for one no layer names."""
    return _load()[3].get(str(name or "").strip().lower())


def near(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(site, metres)] for the placed sites within the radius, nearest first."""
    _m, pts, g, _c = _load()
    if not pts or lat is None or lon is None:
        return []
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    return [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m)]


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def _how(r: dict) -> str:
    code = r.get("method")
    s = "placed on TCEQ's map " + (HOW.get(code or "") or (f"by the method TCEQ codes {code}" if code
                                                     else "by a method TCEQ does not give"))
    if r.get("shared_by"):
        s += (f", a point TCEQ's maps give {r['shared_by']} regulated entities, which may mark a town or street rather "
              "than the site")
    return s


def describe(lat, lon, county_name: str | None = None, radius_m: float = RADIUS_M) -> str | None:
    """The cleanup_programs line, or None without a position or a store."""
    m = meta()
    if not m or lat is None or lon is None:
        return None
    hits = near(lat, lon, radius_m)
    km = f"{radius_m / 1000:g} km"
    where = f" of the centroid{' in ' + county_name + ' County' if county_name else ''}"
    read = (f"TCEQ's Voluntary Cleanup, Corrective Action and Innocent Owner/Operator program maps (read "
            f"{m.get('retrieved') or 'undated'})")
    c = county(county_name) if county_name else None
    tail_county = ""
    if c and c["unplaced"]:
        tail_county = (f"; {county_name} County has {c['sites']:,} site{'s' if c['sites'] != 1 else ''} on the three "
                       f"maps, {c['unplaced']:,} of them counted but never measured from, their point more than a mile "
                       "outside the county")
    if not hits:
        return (f"cleanup programs: {read} place no site within {km}{where}" + tail_county
                + " — an absence on these maps, not a finding about the parcel")
    n = len(hits)
    parts = []
    for prog in ORDER:
        hs = [(r, d) for r, d in hits if r.get("program") == prog]
        if not hs:
            parts.append(f"none in {NAME[prog]}")
            continue
        r0, d0 = hs[0]
        parts.append(f"{len(hs)} in {NAME[prog]}, {'the nearest ' if len(hs) > 1 else ''}{LABEL[prog]} {r0['id']}, "
                     f"{_dist(d0)} away ({_how(r0)})")
    progs = {r.get("program") for r, _d in hits}
    certs = []
    if "vcp" in progs:
        certs.append("a VCP certificate of completion protects parties not responsible for the contamination, later "
                     "lenders and buyers among them, from liability to the state for the site's cleanup")
    if "iop" in progs:
        certs.append("an innocent owner/operator certificate does not pass to a later buyer or operator")
    return (f"cleanup programs: {read} place {n} site{'s' if n != 1 else ''} within {km}{where}: " + "; ".join(parts)
            + tail_county
            + " — a site on a program's map is one TCEQ took into the program, not a measurement on this parcel: the "
              "maps carry no status and no certificate, so a site may have finished its cleanup, withdrawn or still be "
              "in the program, and none is named here as clean or as contaminated now"
            + (("; where TCEQ issued a certificate, " + ", and ".join(certs)) if certs else ""))

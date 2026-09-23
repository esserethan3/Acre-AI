"""Registers of places read at render time: the National Register of Historic
Places in Texas (data/heritage/nrhp_tx.json.gz, build_nrhp.py, NPS Cultural
Resources GIS) and the USGS Mineral Resources Data System's Texas records
(data/heritage/mrds_tx.json.gz, build_mrds.py).

Both are about the CENTROID and what was recorded near it. An NRHP listing is
a listing: it is not a determination of effect, it places no restriction on a
private owner using private money, and review under Section 106 attaches only
to a federal undertaking. NPS withholds restricted (archaeological) locations
and the Texas Historical Commission's own designations and city landmark
ordinances are separate registers not read here — so an empty search is said
as "none in NPS's public layer", never "no historic resources". An MRDS record
is a historical report of a mineral commodity at a place (USGS stopped
systematic updates in 2011): not an active mine, a permit, a mineral right or
a reserve. Neither feeds a score.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os

from programgeo import BOUNDARY_M, EARTH_M, _edge_m, _inside

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NRHP_PATH = os.path.join(ROOT, "data", "heritage", "nrhp_tx.json.gz")
MRDS_PATH = os.path.join(ROOT, "data", "heritage", "mrds_tx.json.gz")
MILE_M = 1609.344
NRHP_NEAR_M = 1 * MILE_M
MRDS_NEAR_M = 3 * MILE_M
CELL = 0.1
TX_BOX = (-106.7, 25.8, -93.5, 36.6)
TYPE = {"building": "building", "district": "historic district", "site": "site", "structure": "structure", "object": "object"}


def _load(path: str) -> dict | None:
    if not os.path.exists(path):
        return None
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _grid(rows: list) -> dict:
    g: dict = {}
    for i, r in enumerate(rows):
        g.setdefault((math.floor(r[1] / CELL), math.floor(r[0] / CELL)), []).append(i)
    return g


@functools.lru_cache(maxsize=1)
def _nrhp() -> dict | None:
    d = _load(NRHP_PATH)
    if d is not None:
        d["grid"] = _grid(d.get("points") or [])
    return d


@functools.lru_cache(maxsize=1)
def _mrds() -> dict | None:
    d = _load(MRDS_PATH)
    if d is not None:
        d["grid"] = _grid(d.get("sites") or [])
    return d


def reload() -> None:
    _nrhp.cache_clear()
    _mrds.cache_clear()


def _pt(lat, lon) -> tuple[float, float] | None:
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)) or not (TX_BOX[0] <= lo <= TX_BOX[2] and TX_BOX[1] <= la <= TX_BOX[3]):
        return None
    return la, lo


def _within(d: dict, rows: list, la: float, lo: float, radius_m: float) -> list:
    """[(metres, row)] within radius_m of the point, nearest first."""
    kx = math.radians(1) * EARTH_M * math.cos(math.radians(la))
    ky = math.radians(1) * EARTH_M
    span = int(math.ceil(radius_m / (111_000.0 * CELL * max(0.2, math.cos(math.radians(la)))))) + 1
    r0, c0 = math.floor(la / CELL), math.floor(lo / CELL)
    out = []
    for r in range(r0 - span, r0 + span + 1):
        for c in range(c0 - span, c0 + span + 1):
            for i in d["grid"].get((r, c), ()):
                row = rows[i]
                m = math.hypot((row[0] - lo) * kx, (row[1] - la) * ky)
                if m <= radius_m:
                    out.append((m, row))
    out.sort(key=lambda x: x[0])
    return out


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


# ------------------------------------------------------------------ NRHP

def nrhp_near(lat, lon) -> dict | None:
    d, p = _nrhp(), _pt(lat, lon)
    if d is None or p is None:
        return None
    la, lo = p
    inside, edge = [], []
    for a in d.get("areas") or []:
        b = a["bbox"]
        pad = BOUNDARY_M / 111_000.0 * 2
        if not (b[0] - pad <= lo <= b[2] + pad and b[1] - pad <= la <= b[3] + pad):
            continue
        if _inside(lo, la, a["rings"]):
            inside.append(a)
        elif _edge_m(lo, la, a["rings"]) <= BOUNDARY_M:
            edge.append(a)
    near = _within(d, d.get("points") or [], la, lo, NRHP_NEAR_M)
    return {"inside": inside, "edge": edge, "near": near}


def _listing(name, typ, listed, nhl) -> str:
    t = TYPE.get((typ or "").lower(), typ or "property")
    return f"{name} ({t}{', National Historic Landmark' if nhl else ''}{', listed ' + listed if listed else ''})"


def nrhp_clause(lat, lon) -> str | None:
    h = nrhp_near(lat, lon)
    if h is None:
        return None
    tail = (" — a listing on the National Register, not a determination of effect: it restricts no private owner using private money, and "
            "Section 106 review attaches only to a federal undertaking (funding, permit, licence); NPS withholds restricted archaeological "
            "locations, and THC designations and city landmark ordinances are not read here (NPS Cultural Resources GIS)")
    bits = []
    for a in h["inside"][:2]:
        bits.append(f"the centroid lies inside the mapped boundary of {_listing(a['name'], a['type'], a.get('listed'), a.get('nhl'))} — "
                    "NPS's circumscribed polygon, which may enclose more than the resource")
    for a in h["edge"][:1]:
        bits.append(f"the centroid is within {BOUNDARY_M:.0f} m of the mapped boundary of {_listing(a['name'], a['type'], a.get('listed'), a.get('nhl'))}")
    if h["near"]:
        m, r = h["near"][0]
        n = len(h["near"])
        bits.append(f"nearest listed property {_listing(r[3], r[4], r[6], r[7])} {_dist(m)} away (NPS point, ±12 m)"
                    + (f"; {n} listed properties within {NRHP_NEAR_M / MILE_M:.0f} mi" if n > 1 else ""))
    if not bits:
        return (f"no National Register listing in NPS's public layer within {NRHP_NEAR_M / MILE_M:.0f} mi of the centroid, and no mapped "
                "boundary around it — restricted archaeological locations are withheld from that layer, and Texas and city registers are "
                "not read, so this is not a finding of no historic resources")
    return "; ".join(bits) + tail


# ------------------------------------------------------------------ MRDS

def mrds_near(lat, lon) -> list | None:
    d, p = _mrds(), _pt(lat, lon)
    if d is None or p is None:
        return None
    return _within(d, d.get("sites") or [], p[0], p[1], MRDS_NEAR_M)


def _site(r: list) -> str:
    what = (r[4] or "unspecified commodity").lower()
    status = (r[5] or "unknown status").lower()
    op = f", {r[6].lower()}" if r[6] and r[6] != "Unknown" else ""
    return f"{what} — {status}{op}"


def mrds_clause(lat, lon) -> str | None:
    near = mrds_near(lat, lon)
    if near is None:
        return None
    tail = (" — USGS Mineral Resources Data System, a historical inventory (systematic updates ceased in 2011) of reports of a commodity at a "
            "place: not an active mine, a permit, a mineral right or a reserve, and positions vary in quality; oil and gas wells are on the RRC rows")
    if not near:
        return f"no MRDS mineral-site record within {MRDS_NEAR_M / MILE_M:.0f} mi of the centroid" + tail
    m, r = near[0]
    bits = [f"nearest recorded mineral site {_dist(m)} away: {_site(r)} (record grade {r[7] or '?'}, A most complete … E least)"]
    if len(near) > 1:
        kinds = sorted({(x[1][4] or "").split(",")[0].strip().lower() for x in near[1:] if x[1][4]})
        bits.append(f"{len(near)} records within {MRDS_NEAR_M / MILE_M:.0f} mi" + (f" ({', '.join(kinds[:4])})" if kinds else ""))
    return "; ".join(bits) + tail


def summary(lat, lon) -> dict:
    out: dict = {"nrhp": None, "mrds": None}
    h = nrhp_near(lat, lon)
    if h is not None:
        out["nrhp"] = {"inside_boundary": [a["name"] for a in h["inside"]], "near_edge": [a["name"] for a in h["edge"]],
                       "nearest": h["near"][0][1][3] if h["near"] else None, "nearest_m": round(h["near"][0][0]) if h["near"] else None,
                       "within_m": NRHP_NEAR_M, "count": len(h["near"])}
    near = mrds_near(lat, lon)
    if near is not None:
        out["mrds"] = {"count": len(near), "within_m": MRDS_NEAR_M, "nearest": near[0][1][4] if near else None,
                       "nearest_status": near[0][1][5] if near else None, "nearest_m": round(near[0][0]) if near else None}
    return out

"""Flood-protection and evacuation context read at render time: USACE's
National Levee Database leveed areas and system routes for Texas
(data/hazards/levees_tx.json.gz, build_levees.py) and TxDOT's designated
hurricane evacuation routes (data/hazards/evacuation_routes_tx.json.gz,
build_evacuation.py).

Every answer is about the CENTROID. A leveed area is the land a levee system
is meant to reduce flooding for; being inside one is not protection certainty
(a levee can be overtopped or breach, and USACE's overtopping chance is quoted
where the NLD publishes one), and FEMA's accreditation rating is about FEMA's
maps, not a safety grade. The NLD is not an inventory of every levee, so "no
levee in the database" is said as exactly that. An evacuation route is a
designation for moving coastal residents out before a storm, not a capacity
statement, and contraflow or EvacuLanes exist only when the state activates
them. Neither row feeds a score: the flood rows already carry the FEMA zone.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os

from programgeo import BOUNDARY_M, EARTH_M, _edge_m, _inside

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LEVEE_PATH = os.path.join(ROOT, "data", "hazards", "levees_tx.json.gz")
EVAC_PATH = os.path.join(ROOT, "data", "hazards", "evacuation_routes_tx.json.gz")
SLR_PATH = os.path.join(ROOT, "data", "hazards", "slr_tx.json.gz")
SLR_COUNTIES = {   # NOAA's own Texas geographies (build_slr.REGIONS); a parcel elsewhere is outside the mapping, not missing data
    "calhoun", "jackson", "matagorda", "victoria", "hardin", "jasper", "jefferson", "newton", "orange",
    "brazoria", "chambers", "galveston", "harris", "liberty", "aransas", "nueces", "refugio", "sanpatricio",
    "cameron", "kenedy", "kleberg", "willacy"}
MILE_M = 1609.344
LEVEE_NEAR_M = 2 * MILE_M            # "a levee system within 2 mi"
EVAC_NEAR_M = 25 * MILE_M            # beyond this the row says none within 25 mi
TX_BOX = (-106.7, 25.8, -93.5, 36.6)


def _load(path: str) -> dict | None:
    if not os.path.exists(path):
        return None
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def _levees() -> dict | None:
    return _load(LEVEE_PATH)


@functools.lru_cache(maxsize=1)
def _evac() -> dict | None:
    return _load(EVAC_PATH)


@functools.lru_cache(maxsize=1)
def _slr() -> dict | None:
    return _load(SLR_PATH)


@functools.lru_cache(maxsize=256)
def _slr_tile(region: str, key: str) -> bytes | None:
    import base64
    import zlib
    t = (((_slr() or {}).get("regions") or {}).get(region) or {}).get("tiles", {}).get(key)
    return zlib.decompress(base64.b64decode(t)) if t else None


def reload() -> None:
    _levees.cache_clear()
    _evac.cache_clear()
    _slr.cache_clear()
    _slr_tile.cache_clear()


def _pt(lat, lon) -> tuple[float, float] | None:
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)) or not (TX_BOX[0] <= lo <= TX_BOX[2] and TX_BOX[1] <= la <= TX_BOX[3]):
        return None
    return la, lo


def _path_m(lon: float, lat: float, paths: list) -> float:
    """Metres from the point to the nearest segment of any path (local equirectangular plane)."""
    kx = math.radians(1) * EARTH_M * math.cos(math.radians(lat))
    ky = math.radians(1) * EARTH_M
    best = float("inf")
    for p in paths:
        for i in range(len(p) - 1):
            ax, ay = (p[i][0] - lon) * kx, (p[i][1] - lat) * ky
            bx, by = (p[i + 1][0] - lon) * kx, (p[i + 1][1] - lat) * ky
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / L2))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def _near_box(b: list, lon: float, lat: float, m: float) -> bool:
    dlat = m / 111_000.0
    dlon = m / (111_000.0 * max(0.2, math.cos(math.radians(lat))))
    return b[0] - dlon <= lon <= b[2] + dlon and b[1] - dlat <= lat <= b[3] + dlat


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


# ------------------------------------------------------------------ levees

def levee_at(lat, lon) -> dict | None:
    """{"in": area or None, "edge": area whose edge is within BOUNDARY_M or None,
    "nearest": (route, metres) within LEVEE_NEAR_M or None} — None when not evaluated."""
    d, p = _levees(), _pt(lat, lon)
    if d is None or p is None:
        return None
    la, lo = p
    hit = edge = None
    for a in d.get("areas") or []:
        if not _near_box(a["bbox"], lo, la, BOUNDARY_M):
            continue
        if hit is None and _inside(lo, la, a["rings"]):
            hit = a
        if edge is None and _edge_m(lo, la, a["rings"]) <= BOUNDARY_M:
            edge = a
    best = None
    for r in d.get("routes") or []:
        if not _near_box(r["bbox"], lo, la, LEVEE_NEAR_M):
            continue
        m = _path_m(lo, la, r["paths"])
        if m <= LEVEE_NEAR_M and (best is None or m < best[1]):
            best = (r, m)
    return {"in": hit, "edge": edge, "nearest": best}


def _ace(a: dict) -> str:
    v = a.get("ace")
    if v is None:
        return "USACE publishes no overtopping estimate for it"
    return f"USACE's estimated chance of overtopping {v * 100:g}% a year (about 1 in {round(1 / v):,})"


def _about(a: dict) -> str:
    bits = [f"FEMA: {a['fema']}" if a.get("fema") else "no FEMA accreditation rating in the NLD", _ace(a)]
    if a.get("sources"):
        bits.append(f"flood source {a['sources']}")
    if a.get("sponsors"):
        bits.append(f"sponsor {a['sponsors']}")
    return "; ".join(bits)


def levee_clause(lat, lon) -> str | None:
    h = levee_at(lat, lon)
    if h is None:
        return None
    tail = (" — a leveed area is the land a levee system is meant to reduce flooding for, never protection certainty (levees overtop and breach); "
            "FEMA's rating is about its maps, not a safety grade (USACE National Levee Database)")
    if h["in"]:
        a = h["in"]
        where = f"the centroid lies in the leveed area of {a['name']}" + (f" ({a['sq_mi']:,.1f} sq mi, mapped by {a['method'].lower()})" if a.get("sq_mi") and a.get("method") else "")
        edge = f"; it is within {BOUNDARY_M:.0f} m of that area's edge — confirm on the NLD map" if h["edge"] is a else ""
        return f"{where}: {_about(a)}{edge}{tail}"
    if h["edge"]:
        a = h["edge"]
        return (f"the centroid is outside but within {BOUNDARY_M:.0f} m of the leveed area of {a['name']} ({_about(a)}) — "
                f"confirm on the NLD map{tail}")
    if h["nearest"]:
        r, m = h["nearest"]
        return (f"outside every leveed area in the NLD; the {r['name']} levee system runs {_dist(m)} away"
                + (f" (FEMA: {r['fema']})" if r.get("fema") else "") + tail)
    return (f"no levee system in the USACE National Levee Database within {LEVEE_NEAR_M / MILE_M:.0f} mi, and the centroid is in no leveed area it maps "
            "— the NLD holds the levees in USACE programs and those others have shared, not every levee")


# ------------------------------------------------------------------ evacuation routes

def evacuation_near(lat, lon) -> dict | None:
    d, p = _evac(), _pt(lat, lon)
    if d is None or p is None:
        return None
    la, lo = p
    best, special = None, []
    for r in d.get("routes") or []:
        if not _near_box(r["bbox"], lo, la, EVAC_NEAR_M):
            continue
        m = _path_m(lo, la, r["paths"])
        if m > EVAC_NEAR_M:
            continue
        if (r.get("type") or "").startswith("Major") and (best is None or m < best[1]):
            best = (r, m)
        elif not (r.get("type") or "").startswith("Major") and m <= 5 * MILE_M:
            special.append((r, m))
    special.sort(key=lambda x: x[1])
    return {"nearest": best, "special": special[:2]}


def evacuation_clause(lat, lon) -> str | None:
    h = evacuation_near(lat, lon)
    if h is None:
        return None
    tail = (" — TxDOT's designation for moving people out of the coastal evacuation zones before a hurricane: expect heavy evacuation "
            "traffic on it when one is ordered; contraflow and EvacuLanes exist only when the state activates them")
    if not h["nearest"] and not h["special"]:
        return (f"no designated TxDOT hurricane evacuation route within {EVAC_NEAR_M / MILE_M:.0f} mi "
                "(TxDOT designates routes out of the coastal evacuation zones)")
    bits = []
    if h["nearest"]:
        r, m = h["nearest"]
        bits.append(f"nearest designated hurricane evacuation route {r['route']} {_dist(m)} away")
    for r, m in h["special"]:
        bits.append(f"{r['route']} is a {r['type'].replace('Potential ', 'potential ').lower()} segment {_dist(m)} away")
    return "; ".join(bits) + tail


# ------------------------------------------------------------------ NOAA sea-level-rise inundation

def _ckey(name) -> str:
    return "".join(ch for ch in str(name or "").lower() if ch.isalpha())


def slr_in_scope(county) -> bool:
    """True for the 22 coastal counties NOAA's Texas sea-level-rise data cover."""
    return _ckey(county) in SLR_COUNTIES


def _slr_px(reg: dict, name: str, row: int, col: int, tile: int) -> int:
    if row < 0 or col < 0 or row >= reg["h"] or col >= reg["w"]:
        return 0xFF
    t = _slr_tile(name, f"{row // tile}_{col // tile}")
    return 0xFF if t is None else t[(row % tile) * tile + (col % tile)]


def slr_at(lat, lon, county) -> dict | None:
    """{"connected": ft or None, "low": ft or None, "edge": bool, "region"} for the pixel under the centroid;
    None when not evaluated (no store, no centroid, or a county NOAA does not map)."""
    d, p = _slr(), _pt(lat, lon)
    if d is None or p is None or not slr_in_scope(county):
        return None
    la, lo = p
    res, tile = d.get("res_deg") or 1 / 3600, d.get("tile") or 512
    ck = _ckey(county)
    for name, reg in (d.get("regions") or {}).items():
        if ck not in {_ckey(c) for c in reg.get("counties") or []}:
            continue
        row, col = math.floor((reg["origin"][1] - la) / res), math.floor((lo - reg["origin"][0]) / res)
        v = _slr_px(reg, name, row, col, tile)
        conn, low = v & 15, v >> 4
        near = {_slr_px(reg, name, row + dr, col + dc, tile) & 15 for dr in (-1, 0, 1) for dc in (-1, 0, 1)}
        wet = [x for x in near if x <= 10]
        # the 3x3 block around the centroid's pixel (~90 m): mixed levels are the rule on a gentle coast (87% of
        # 982 sampled inundated coastal centroids), so the spread is said as measured rather than as a bare warning
        return {"connected": conn if conn <= 10 else None, "low": low if low <= 10 else None, "edge": len(near) > 1, "region": name,
                "near": {"lowest_ft": min(wet) if wet else None, "highest_ft": max(wet) if wet else None, "some_not_inundated": any(x > 10 for x in near)}}
    return None


def slr_clause(lat, lon, county) -> str | None:
    h = slr_at(lat, lon, county)
    if h is None:
        return None
    c, low = h["connected"], h["low"]
    if c == 0:
        what = ("NOAA's sea-level-rise mapping shows the centroid's pixel already under water at today's highest high tides "
                "(at or below Mean Higher High Water, connected to the ocean)")
    elif c is not None:
        what = (f"NOAA maps the centroid's pixel as inundated, connected to the ocean, with {c} ft of sea-level rise above today's "
                "Mean Higher High Water" + (f" (a low-lying area from {low} ft)" if low is not None and low < c else ""))
    elif low is not None:
        what = (f"not connected to the ocean through 10 ft in NOAA's mapping, but in a low-lying area NOAA marks as below the water "
                f"level from {low} ft of rise (it may flood without an open connection)")
    else:
        what = "not inundated in NOAA's sea-level-rise mapping through 10 ft of rise above today's Mean Higher High Water"
    edge = ""
    if h["edge"]:
        n = h["near"]
        lo = "under water at today's highest high tides" if n["lowest_ft"] == 0 else f"inundated at {n['lowest_ft']} ft"
        hi = "not inundated through 10 ft" if n["some_not_inundated"] else f"inundated at {n['highest_ft']} ft"
        edge = f"; the pixels within ~30 m of it range from {lo} to {hi}, so the parcel may straddle levels"
    return (what + edge + " — NOAA Office for Coastal Management screening data: highest-high-tide inundation with the stated rise, excluding "
            "storm surge and wind-driven tides, erosion, subsidence and future construction; a foot of rise is not a date; not the FEMA flood zone")


def summary(lat, lon, county=None) -> dict:
    out: dict = {"levee": None, "evacuation": None, "sea_level": None}
    s = slr_at(lat, lon, county)
    if s is not None:
        out["sea_level"] = {"connected_ft": s["connected"], "low_lying_ft": s["low"], "edge": s["edge"],
                            "within_30m": s["near"] if s["edge"] else None}
    elif county and not slr_in_scope(county):
        out["sea_level_outside_mapping"] = True     # NOAA maps 22 coastal counties; elsewhere is outside the mapping, not missing
    h = levee_at(lat, lon)
    if h is not None:
        a = h["in"] or h["edge"]
        out["levee"] = {"in_leveed_area": bool(h["in"]), "near_edge": bool(h["edge"]), "system": a["name"] if a else None,
                        "fema": a.get("fema") if a else None, "overtopping_ace": a.get("ace") if a else None,
                        "nearest_system_m": round(h["nearest"][1]) if h["nearest"] else None}
    e = evacuation_near(lat, lon)
    if e is not None:
        out["evacuation"] = {"route": e["nearest"][0]["route"] if e["nearest"] else None,
                             "distance_m": round(e["nearest"][1]) if e["nearest"] else None,
                             "searched_m": EVAC_NEAR_M}
    return out

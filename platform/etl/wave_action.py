"""FEMA's Limit of Moderate Wave Action near the parcel, read at render time from data/water/wave_action.json.gz
(build_wave_action.py). The line gives how far from the centroid the line FEMA draws on the coastal flood map lies, and
which side of it the centroid is on. The seaward side faces the VE zone, where the 1%-annual-chance flood brings
breaking waves of 1.5 ft or more. The side is read from FEMA's zones either side of the line, not surveyed, and is
not a flood zone determination. Nothing is stamped.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402
from coastalbarrier import reach_m                                         # noqa: E402  (the same parcel reach)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "wave_action.json.gz")
NEAREST_M = pointgrid.MILE_M
CELL = 0.02                                 # degrees, about 2 km: the index cell
CHUNK = 64                                  # segments per indexed piece of a line
ON_M = 1.0                                  # a centroid this close is on the line
# Past this distance the side is not said. A check of the reader on 5,686 points inside VE zones, which lie seaward by
# definition, on 2026-11-07: within 250 m of a line with a side, 15 of 2,675 read landward (0.6%); beyond it, 94 of
# 3,011 (3.1%), where another shore or channel can lie between the point and the line.
SIDE_M = 250.0


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, list[dict], list[tuple], dict]:
    """(meta, the lines with their fields, the indexed pieces (line, part, first vertex, vertices), cell → pieces)."""
    if not os.path.exists(PATH):
        return {}, [], [], {}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    import numpy as np
    cols = d.get("columns") or []
    rows = [dict(zip(cols, r["p"]), paths=[np.array(p, dtype=float) for p in r["paths"]]) for r in d.get("lines") or []]
    pieces: list[tuple] = []
    grid: dict = {}
    for i, r in enumerate(rows):
        for pi, path in enumerate(r["paths"]):
            for s in range(0, len(path) - 1, CHUNK):
                part = path[s:s + CHUNK + 1].tolist()
                xs, ys = [q[0] for q in part], [q[1] for q in part]
                k = len(pieces)
                pieces.append((i, pi, s, len(part)))
                for cy in range(math.floor(min(ys) / CELL), math.floor(max(ys) / CELL) + 1):
                    for cx in range(math.floor(min(xs) / CELL), math.floor(max(xs) / CELL) + 1):
                        grid.setdefault((cx, cy), []).append(k)
    return d.get("meta") or {}, rows, pieces, grid


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _left(a, b, lat: float, lon: float, kx: float, ky: float) -> float:
    """Twice the signed area of a, b and the point: above zero when the point lies left of a → b."""
    ax, ay = (a[0] - lon) * kx, (a[1] - lat) * ky
    bx, by = (b[0] - lon) * kx, (b[1] - lat) * ky
    return (bx - ax) * (-ay) - (by - ay) * (-ax)


def side(path: list, j: int, t: float, lat: float, lon: float, kx: float, ky: float) -> str:
    """Which side of the line the point lies on, from its nearest point: at t of segment j. 'L', 'R', or 'end' where the
    nearest point is the line's first or last vertex, so the point lies past where FEMA stops drawing it. At a vertex
    the two segments that meet there decide together: inside a left turn the point is left only when left of both, and
    outside a right turn when left of either."""
    last = len(path) - 2
    if (j == 0 and t <= 0.0) or (j == last and t >= 1.0):
        return "end"
    if 0.0 < t < 1.0:
        return "L" if _left(path[j], path[j + 1], lat, lon, kx, ky) > 0 else "R"
    v = j if t <= 0.0 else j + 1
    a, b, c = path[v - 1], path[v], path[v + 1]
    c1, c2 = _left(a, b, lat, lon, kx, ky) > 0, _left(b, c, lat, lon, kx, ky) > 0
    turn = (b[0] - a[0]) * kx * (c[1] - b[1]) * ky - (b[1] - a[1]) * ky * (c[0] - b[0]) * kx
    return "L" if ((c1 and c2) if turn > 0 else (c1 or c2)) else "R"


def nearest(lat, lon, radius_m: float = NEAREST_M) -> dict | None:
    """The nearest point of any line within radius_m: the line's fields, "m", and "where": 'seaward', 'landward',
    'end' (past the line's end), 'on' (on the line) or None (the line has no side read). None with none so near."""
    _m, rows, pieces, grid = _load()
    lat, lon = float(lat), float(lon)
    kx, ky = pointgrid.local_m_per_deg(lat)
    dlat, dlon = radius_m / pointgrid.M_PER_DEG_LAT_MIN, radius_m / max(kx, 1.0)
    seen: set = set()
    best: tuple | None = None
    for cy in range(math.floor((lat - dlat) / CELL), math.floor((lat + dlat) / CELL) + 1):
        for cx in range(math.floor((lon - dlon) / CELL), math.floor((lon + dlon) / CELL) + 1):
            for k in grid.get((cx, cy), ()):
                if k in seen:
                    continue
                seen.add(k)
                i, pi, s, n = pieces[k]
                part = rows[i]["paths"][pi][s:s + n].tolist()
                for j, (a, b) in enumerate(zip(part, part[1:]), s):
                    ax, ay = (a[0] - lon) * kx, (a[1] - lat) * ky
                    dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
                    ll = dx * dx + dy * dy
                    t = 0.0 if ll == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / ll))
                    dist = math.hypot(ax + t * dx, ay + t * dy)
                    if best is None or dist < best[0]:
                        best = (dist, i, pi, j, t)
    if best is None or best[0] > radius_m:
        return None
    dist, i, pi, j, t = best
    row = rows[i]
    if dist < ON_M:
        where: str | None = "on"
    else:
        sd = side(row["paths"][pi].tolist(), j, t, lat, lon, kx, ky)
        if sd == "end":
            where = "end"
        elif row.get("seaward") in ("L", "R"):
            where = "seaward" if sd == row["seaward"] else "landward"
        else:
            where = None
    return {**{k: v for k, v in row.items() if k != "paths"}, "m": dist, "where": where}


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


WHERE = {
    "seaward": "the centroid lies on its seaward side, toward the VE zone",
    "landward": "the centroid lies on its landward side, away from the VE zone",
    "end": "the centroid lies past the line's end, where FEMA stops drawing it, so neither side is said",
    "far": f"at that distance, over {SIDE_M:,.0f} m, which side the centroid lies on is not said here: another shore or "
           "channel can lie between, so the FIRM panel shows it",
    None: "which side faces the waves is not read here, as FEMA's zones beside this line do not say, so the FIRM panel "
          "shows it",
}


def clause(lat, lon, gross_acres=None) -> str:
    """'FEMA's Limit of Moderate Wave Action near the centroid (FEMA's National Flood Hazard Layer, read …): the line
    FEMA draws on map 48167C runs 240 m from the centroid, within the parcel's reach (1.0 km), so it may cross the
    parcel, and the centroid lies on its seaward side, toward the VE zone — …', or '' without the store, a position or
    a line within a mile."""
    m = meta()
    if not m or lat is None or lon is None:
        return ""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return ""
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return ""
    reach = reach_m(gross_acres)
    h = nearest(lat, lon, max(NEAREST_M, reach + 1))
    if h is None:
        return ""
    near = h["m"] <= reach
    said = "far" if h["where"] in ("seaward", "landward") and h["m"] > SIDE_M else h["where"]
    if said == "on":
        where = f"the line FEMA draws on map {h.get('dfirm')} runs through the centroid, so the parcel lies on both sides of it"
    else:
        where = (f"the line FEMA draws on map {h.get('dfirm')} runs {_dist(h['m'])} from the centroid"
                 + (f", within the parcel's reach ({_dist(reach)}), so it may cross the parcel," if near else ",")
                 + f" and {WHERE[said]}")
    return (f"FEMA's Limit of Moderate Wave Action near the centroid (FEMA's National Flood Hazard Layer, read "
            f"{m.get('retrieved') or 'undated'}): " + where
            + " — the inland limit of breaking waves of 1.5 ft or more in the 1%-annual-chance flood. FEMA calls the AE "
            "ground between it and the VE zone a Coastal A Zone and recommends a V zone's open foundation there; a "
            "community's flood ordinance or building code may require one. "
            + ("The side is read from FEMA's zones either side of the line, not surveyed, and is not a flood zone "
               "determination" if said in ("seaward", "landward") else "This is not a flood zone determination"))

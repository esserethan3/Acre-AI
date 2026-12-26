"""A district's own aquifer atlas around a point — the contour lines it draws
of the water table, the saturated thickness and the base of the aquifer —
and its own field study of a deeper aquifer, from
data/water/district_aquifer_atlas.json (build_district_aquifer_atlas.py),
read at render time on the USGS groundwater line.

High Plains UWCD No. 1 draws 2026 contours of the Ogallala's water-table
elevation, saturated thickness and base-of-aquifer elevation for its atlas,
and ran a Dockum aquifer study of flow tests (GPM) and grab samples (TDS).
Where a parcel sits within a few miles of a contour, the line says which two
of the District's contours the centroid lies between (or the nearest one
and its value), for each kind; and, within 5 miles, the nearest Dockum flow
test and grab sample.

WHAT IT IS NOT. A contour is the District's interpolation between its
measured wells at one date, drawn for its atlas: where the District's line
sits, not a measurement under this parcel, and never a yield. A flow test
is the rate a pump ran at during the District's test; a grab sample is one
sample's TDS. None of it is a supply.
"""
from __future__ import annotations

import functools
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_aquifer_atlas.json")
CONTOUR_KM = 8.0
STUDY_KM = 8.0
ORDER = ("saturated thickness", "water table", "base of aquifer")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """The store; beside its contours, as "drawn", the kind, the level and the paths of each, the x and the y of a path
    as arrays: they are long, and a place near one asks for its every corner."""
    if not os.path.exists(PATH):
        return {}
    drawn: list = []

    def keep(block: list) -> None:
        for c in block:
            drawn.append((c["kind"], c["level"], [(np.array([q[0] for q in p], dtype=np.float64),
                                                   np.array([q[1] for q in p], dtype=np.float64)) for p in c["paths"]]))

    d = packedrows.load(PATH, "contours", corners=packedrows.boxed, each=keep)
    return {**d, "drawn": drawn} if d else d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _km(lat1, lon1, lat2, lon2) -> float:
    return pointgrid.distance_m(lat1, lon1, lat2, lon2) / 1000.0   # along the GRS80 ellipsoid (round 7, step 62)


def _coords(lat, lon):
    if lat is None or lon is None:
        return None
    try:
        return float(lat), float(lon)
    except (TypeError, ValueError):
        return None


def _path_km(y, x, xs, ys) -> float:
    """Distance from a point to a path, in km, on a local flat frame scaled by GRS80's radii of curvature at the point
    (within a fraction of a metre of the geodesic at the few-mile scale used here; round 7, step 62)."""
    ex, ny = pointgrid.local_m_per_deg(y)
    px, py = (xs - x) * (ex / 1000.0), (ys - y) * (ny / 1000.0)
    return pointgrid.nearest_side(px[:-1], py[:-1], px[1:] - px[:-1], py[1:] - py[:-1])


def nearest_contours(lat, lon, radius_km: float = CONTOUR_KM) -> dict[str, list[tuple[float, float]]]:
    """{kind: [(km, level), ...] nearest first, one entry per distinct level} within the radius."""
    c = _coords(lat, lon)
    d = _load()
    if not c or not d:
        return {}
    y, x = c
    box = radius_km / 100.0
    best: dict[str, dict[float, float]] = {}
    for i in packedrows.touching(d.get("contours"), x - box, y - box, x + box, y + box):
        kind, level, paths = d["drawn"][i]
        km = min((_path_km(y, x, xs, ys) for xs, ys in paths), default=math.inf)
        if km > radius_km:
            continue
        k = best.setdefault(kind, {})
        if level not in k or km < k[level]:
            k[level] = km
    return {kind: sorted((km, lv) for lv, km in levels.items()) for kind, levels in best.items()}


def nearest_point(rows: list[dict], lat, lon, radius_km: float):
    c = _coords(lat, lon)
    if not c:
        return None
    y, x = c
    best = None
    for r in rows:
        if r.get("lat") is None or abs(r["lat"] - y) > radius_km / 100.0 or abs(r["lon"] - x) > radius_km / 100.0:
            continue
        km = _km(y, x, r["lat"], r["lon"])
        if km <= radius_km and (best is None or km < best[0]):
            best = (km, r)
    return best


def _fmt(v: float) -> str:
    return f"{v:,.0f}"


def clause(lat, lon) -> str:
    d = _load()
    if not d:
        return ""
    near = nearest_contours(lat, lon)
    study_t = nearest_point(d.get("flow_tests") or [], lat, lon, STUDY_KM)
    study_s = nearest_point(d.get("grab_samples") or [], lat, lon, STUDY_KM)
    if not near and not study_t and not study_s:
        return ""
    m = d["meta"]
    read = m.get("retrieved") or "an undated read"
    src = next(iter((m.get("sources") or {}).values()), {})
    district = (m.get("districts") or ["the District"])[0]
    sh = district.replace("Underground Water Conservation District", "UWCD").replace(" No. 1", "")
    parts = []
    if near:
        year = next(iter(src.get("contours", {}).values()), {}).get("year") or (d.get("contours") or [{}])[0].get("year")
        bits = []
        for kind in ORDER:
            lv = near.get(kind)
            if not lv:
                continue
            (km1, l1) = lv[0]
            unit = "ft" if kind == "saturated thickness" else "ft elevation"
            if len(lv) >= 2:
                (km2, l2) = lv[1]
                lo, hi = sorted((l1, l2))
                bits.append(f"{kind} between the District's {_fmt(lo)} and {_fmt(hi)} {unit} contours (the nearer, {_fmt(l1)}, {km1 * 0.621371:.1f} mi away)")
            else:
                bits.append(f"{kind}: the nearest contour within {CONTOUR_KM * 0.621371:.0f} mi reads {_fmt(l1)} {unit}, {km1 * 0.621371:.1f} mi away")
        parts.append(f"; {sh}'s own {year} aquifer atlas (contours drawn by the District for its map, read {read}) places the centroid at " + "; ".join(bits)
                     + " — where the District's interpolated line sits at one date, not a measurement under this parcel and never a yield")
    if study_t or study_s:
        s = f"; the District's Dockum aquifer study (read {read})"
        if study_t:
            km, t = study_t
            s += f" ran a flow test {km * 0.621371:.1f} mi away at {_fmt(t['rate_gpm'])} gallons per minute — the rate the pump ran at during the District's test, not a capacity, a permit or a supply"
        if study_s:
            km, g = study_s
            s += (" and" if study_t else "") + f" took a grab sample {km * 0.621371:.1f} mi away reading {_fmt(g['tds_mg_l'])} mg/L TDS (the unit implied, not stated; one sample, not a drinking-water finding)"
        parts.append(s)
    return "".join(parts)

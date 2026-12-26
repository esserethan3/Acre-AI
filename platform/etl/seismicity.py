"""Earthquakes near a tract, and the Railroad Commission's Seismic Response Areas — two site lines, read at render time.

    seismicity              the earthquakes ComCat locates within 25 km of the centroid (data/water/seismicity.json.gz,
                            build_seismicity.py): how many, how many since TexNet's dense network began in 2017, the
                            largest and the latest, how many of M3 or more, and the nearest M3+ within 100 km
    seismic_response_area   whether the centroid lies inside one of RRC's three Seismic Response Areas and inside which
                            of its rings (data/overlays/sra.geojson, build_sra.py), or how far outside the nearest one's
                            outermost ring it lies, within 25 km

TWO ROWS, NOT ONE. An earthquake catalogue is a natural-hazard fact a land developer reads; a Seismic Response Area is
the Commission's management of disposal-well injection, an oil and gas subject the developer presentation leaves out
(portal/present.py). Folded together, the presentation would drop the earthquakes with the area.

WHAT NEITHER IS. A catalogue of located events is not a hazard rating, a ground-motion estimate, or an attribution of
any event to a cause; before 2017 it holds mostly the larger events. A ring is where a response plan reaches, not a
finding about the ground under a parcel, and the plans' operating limits are not encoded here. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                                  # noqa: E402
from pointgrid import Points, grid, within                                         # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EVENTS = os.path.join(ROOT, "data", "water", "seismicity.json.gz")
SRA = os.path.join(ROOT, "data", "overlays", "sra.geojson")
SRA_META = os.path.join(ROOT, "data", "overlays", "sra.meta.json")
NEAR_M = 25_000
M3_SEARCH_M = 100_000
DENSE_FROM = "2017"
FIELDS = ("id", "time", "lat", "lon", "depth_km", "mag", "mag_type", "net", "status")


@functools.lru_cache(maxsize=1)
def _events():
    """(meta, the events as Points, their grid, when each was as filed, its magnitude, nan where none is stated);
    ({}, [], {}, [], []) without the store."""
    if not os.path.exists(EVENTS):
        return {}, [], {}, [], []
    import numpy as np
    when: list = []
    d = packedrows.load(EVENTS, "events", at=("lat", "lon", "mag"), fields=FIELDS,
                        each=lambda block: when.extend(e["time"] for e in block))
    rows = d.get("events") or packedrows.Rows()
    ev = Points(rows.at["lat"], rows.at["lon"], rows.__getitem__) if rows else []
    return d.get("meta") or {}, ev, grid(ev), np.array(when, dtype="S"), rows.at["mag"] if rows else []


@functools.lru_cache(maxsize=1)
def _sra():
    """(meta, [(properties, shape in EPSG:3083, prepared)], transformer to EPSG:3083); empty without the overlay."""
    if not os.path.exists(SRA):
        return {}, [], None
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform
    from shapely.prepared import prep
    fwd = Transformer.from_crs("EPSG:4326", "EPSG:3083", always_xy=True)
    with open(SRA, encoding="utf-8") as fh:
        feats = (json.load(fh) or {}).get("features") or []
    rings = []
    for f in feats:
        g = transform(fwd.transform, shape(f["geometry"]))
        rings.append((f.get("properties") or {}, g, prep(g)))
    meta = {}
    if os.path.exists(SRA_META):
        with open(SRA_META, encoding="utf-8") as fh:
            meta = json.load(fh) or {}
    return meta, rings, fwd


def reload() -> None:
    _events.cache_clear()
    _sra.cache_clear()


def meta() -> dict:
    return _events()[0]


def _km(m: float) -> str:
    return f"{m / 1000:,.1f} km"


def _mag(e: dict) -> str:
    return f"M{e['mag']:.1f}" if e.get("mag") is not None else "magnitude not stated"


def nearby(lat, lon, radius_m: float = NEAR_M) -> dict | None:
    """What the catalogue holds near the point; None without the store or a usable point."""
    _m, ev, g, when, mag = _events()
    if not ev:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    wide = within(ev, g, lat, lon, M3_SEARCH_M)                             # hundreds round some places: by the arrays
    near = [(i, d) for i, d in wide if d < radius_m]
    sized = [(i, d) for i, d in near if mag[i] == mag[i]]
    m3 = [(i, d) for i, d in wide if mag[i] >= 3.0]
    largest = max(sized, key=lambda t: (mag[t[0]], when[t[0]])) if sized else None
    latest = max(near, key=lambda t: when[t[0]]) if near else None
    said = {t[0]: ev[t[0]] for t in (largest, latest, m3[0] if m3 else None) if t}      # one event told twice is one

    def told(t):
        return (said[t[0]], t[1]) if t else None

    return {"n": len(near), "dense": sum(1 for i, _d in near if when[i][:4] >= DENSE_FROM.encode()),
            "first": bytes(min(when[i] for i, _d in near)).decode() if near else None,
            "largest": told(largest), "latest": told(latest), "m3_near": sum(1 for _i, d in m3 if d < radius_m),
            "nearest_m3": told(m3[0] if m3 else None), "searched_m": radius_m}


def clause(lat, lon, county=None) -> str | None:
    """The seismicity sentence — said where the catalogue is held and the point is usable, an absence included."""
    if lat is None or lon is None:
        return None
    s = nearby(lat, lon)
    if s is None:
        return None
    m = meta()
    where = f" of the centroid{' in ' + str(county).strip() + ' County' if county and str(county).upper() != 'NONE' else ''}"
    if s["n"]:
        e, d = s["largest"] if s["largest"] else (None, None)
        lt, ld = s["latest"]
        if s["n"] == 1:
            b = (f"one earthquake located within 25 km{where}: {_mag(lt)} on {lt['time'][:10]}, "
                 f"{_km(s['latest'][1])} away")
        else:
            b = (f"{s['n']:,} earthquakes located within 25 km{where}"
                 + (f" ({s['dense']:,} since 2017, when TexNet's dense network began)" if s["dense"] != s["n"] else ", all since 2017")
                 + (f"; the largest {_mag(e)} on {e['time'][:10]}, {_km(d or 0.0)} away" if e else "")
                 + (f"; the latest {_mag(lt)} on {lt['time'][:10]}" if lt is not e else ""))
        b += (f"; {s['m3_near']:,} of M3 or more" if s["m3_near"] else "; none of M3 or more within 25 km")
    else:
        b = f"no earthquake located within 25 km{where}"
    if s["nearest_m3"]:
        e3, d3 = s["nearest_m3"]
        if not (s["m3_near"] and s["largest"] and e3 is s["largest"][0]):
            b += f"; the nearest of M3 or more {_km(d3)} away ({_mag(e3)}, {e3['time'][:10]})"
    else:
        b += "; none of M3 or more within 100 km"
    return ("earthquakes: " + b + f" (USGS ComCat, TexNet among its contributors, read {m.get('retrieved') or 'undated'}) — "
            "a catalogue of located events: not a hazard rating, a ground-motion estimate, or an attribution of any event to a "
            "cause; before 2017 it holds mostly the larger events, so no event is not no earthquake")


def areas_at(lat, lon) -> dict:
    """{area: [ring properties containing the point, innermost first]}; {} outside every ring or without the overlay."""
    _m, rings, fwd = _sra()
    if not rings or fwd is None:
        return {}
    from shapely.geometry import Point
    try:
        p = Point(*fwd.transform(float(lon), float(lat)))
    except (TypeError, ValueError):
        return {}
    out: dict = {}
    for props, _g, pg in rings:
        if pg.contains(p):
            out.setdefault(props.get("area"), []).append(props)
    return {a: sorted(v, key=lambda r: r.get("ring_km") or 0) for a, v in out.items()}


def outside_areas(lat, lon) -> list[tuple[dict, float]]:
    """[(outermost ring's properties, metres to it)] for every area the point lies outside of, nearest first."""
    _m, rings, fwd = _sra()
    if not rings or fwd is None:
        return []
    from shapely.geometry import Point
    try:
        p = Point(*fwd.transform(float(lon), float(lat)))
    except (TypeError, ValueError):
        return []
    outer: dict = {}
    for props, g, pg in rings:
        a = props.get("area")
        if a not in outer or (props.get("ring_km") or 0) > (outer[a][0].get("ring_km") or 0):
            outer[a] = (props, g, pg)
    return sorted(((props, g.distance(p)) for props, g, pg in outer.values() if not pg.contains(p)), key=lambda t: t[1])


def nearest_area(lat, lon) -> tuple[dict, float] | None:
    """(outermost ring's properties, metres to it) for the nearest area the point lies outside of."""
    got = outside_areas(lat, lon)
    return got[0] if got else None


def _outside(near: list[tuple[dict, float]]) -> str:
    """'4.0 km outside the Railroad Commission's Gardendale Seismic Response Area (its outermost, 25 km ring), and 6.6 km
    outside its Stanton ...' — every area within reach, nearest first."""
    said = [f"{_km(d)} outside {'the Railroad Commission' + chr(39) + 's' if i == 0 else 'its'} {props['area']} Seismic "
            f"Response Area (its outermost, {props['ring_km']:g} km ring)" for i, (props, d) in enumerate(near)]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + ", and " + said[-1]


def sra_clause(lat, lon) -> str | None:
    """The seismic_response_area sentence, or None more than 25 km outside every area."""
    if lat is None or lon is None:
        return None
    m, rings, _fwd = _sra()
    if not rings:
        return None
    hit = areas_at(lat, lon)
    src = (f"(RRC Seismicity Response page shapefiles, read {m.get('retrieved') or 'undated'}; Stanton's are of January 2022, "
           "before the 2024 update to its plan) — where the Commission manages disposal-well injection after earthquakes under "
           "each area's response plan; not a hazard rating, not an attribution of any earthquake to injection, and the plans' "
           "operating limits are not encoded here")
    if hit:
        parts = []
        for area, rs in sorted(hit.items()):
            inner = rs[0]
            all_km = sorted({r.get("ring_km") for _p, _g, _pg in rings for r in [_p] if r.get("area") == area})
            parts.append(f"{area} Seismic Response Area, inside its {inner['ring_km']:g} km ring"
                         + (f" (the {inner['kind']})" if inner.get("kind") == "investigation region" else "")
                         + f" — the area's rings are {', '.join(f'{k:g}' for k in all_km)} km")
    near = [(props, d) for props, d in outside_areas(lat, lon) if d <= NEAR_M]
    if hit:
        s = "seismic response area: the centroid lies inside the Railroad Commission's " + "; and ".join(parts)
        if near:
            s += "; it lies " + _outside(near).replace("outside the Railroad Commission's", "outside the", 1)
        return s + " " + src
    if not near:
        return None
    # Every area within reach is named, nearest first: Stanton lies just outside Gardendale's 25 km ring and a few
    # kilometres outside its own area's 9 km ring, and naming only the nearest dropped the area the town is named for.
    return f"seismic response area: the centroid lies {_outside(near)} {src}"

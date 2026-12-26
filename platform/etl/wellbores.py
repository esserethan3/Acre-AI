"""Oil and gas wellbores around a tract — the `oil_gas_wellbores` site line, and the half-mile and two-mile counts the
disposal-site screen (swdscreen.py) reads, at render time.

    wellbores   data/water/rrc_wellbores.json.gz (build_rrc_wellbores.py): every bottom spot on the Railroad Commission's
                GIS map, with whether the well has a W-3 plugging record, casing strings on its G-1/W-2 (and how many with
                a top of cement), its total depth, and whether it was mapped with no API number of its own

Counted within ½ mile and 1 mile of the centroid for the line, and within ½ mile and 2 miles for the screen — the
distances of the Commission's 2025 Permian review, whose half-mile ring reads every penetration's casing, cement and
plugs and whose two-mile ring looks for unknown and orphaned wells.

WHAT A COUNT IS NOT. A bottom spot is where a hole ends: for a horizontal well that can be a mile or more from where it
was drilled, so a count by bottom spot is not a count of pads. A W-3 on file is a plugging report filed, not plugs found
sound; casing on file is strings reported, not cement that isolates; a well with neither may be one whose paper predates
the digital record. Whether any of them penetrates a given formation is not answered here. No operator or lease is read.
Nothing is stamped.
"""
from __future__ import annotations

import functools
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {column: numpy array}); ({}, {}) without the store."""
    if not os.path.exists(PATH):
        return {}, {}
    import numpy as np
    # narrow types keep 1.4 million wellbores near 35 MB in a long-running process. The degrees are float64: the store
    # keeps RRC's eight decimals (round 8, step 73), which float32 would round to about 0.7 m again at a Texas longitude
    width = {"api": np.int32, "w3": np.int16, "csg": np.int16, "toc": np.int16, "td": np.int32}
    d = packedrows.load(PATH, "lat", "lon", *width, numbers=True)
    cols = {k: packedrows.whole(d.get(k, []), t) for k, t in width.items()}
    scale = float((d.get("meta") or {}).get("position_scale") or 100_000)     # degrees × scale; 100,000 before round 8
    cols["lat_deg"] = packedrows.whole(d.get("lat", []), np.int64) / scale
    cols["lon_deg"] = packedrows.whole(d.get("lon", []), np.int64) / scale
    return d.get("meta") or {}, cols


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def within(lat, lon, radius_m: float):
    """(indices, metres) of the wellbores inside the radius, nearest first; None without the store or a point."""
    m, c = _load()
    if not m:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    import numpy as np
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN          # a box that always reaches the ring (round 7, step 62)
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    box = np.nonzero((np.abs(c["lat_deg"] - la) <= dlat) & (np.abs(c["lon_deg"] - lo) <= dlon))[0]
    if not len(box):
        return box, np.asarray([], dtype=float)
    dist = pointgrid.distances_m(la, lo, c["lat_deg"][box], c["lon_deg"][box])   # along the GRS80 ellipsoid
    keep = dist < radius_m
    idx, dist = box[keep], dist[keep]
    order = np.argsort(dist, kind="stable")
    return idx[order], dist[order]


def tally(idx) -> dict:
    """Counts over a set of wellbores: total, mapped with no API number, with a W-3, with casing (and with a top of
    cement), with neither record."""
    _m, c = _load()
    if idx is None or not len(idx):
        return {"n": 0, "no_api": 0, "w3": 0, "casing": 0, "toc": 0, "neither": 0}
    api, w3, csg, toc = c["api"][idx], c["w3"][idx], c["csg"][idx], c["toc"][idx]
    return {"n": int(len(idx)), "no_api": int((api < 0).sum()), "w3": int((w3 > 0).sum()), "casing": int((csg > 0).sum()),
            "toc": int((toc > 0).sum()), "neither": int(((w3 == 0) & (csg == 0)).sum())}


def rings(lat, lon, inner_mi: float = 0.5, outer_mi: float = 1.0) -> dict | None:
    """{inner: tally, outer: tally, nearest: {m, td, api_known, w3, casing}} or None without the store."""
    hit = within(lat, lon, outer_mi * MILE_M)
    if hit is None:
        return None
    idx, dist = hit
    inner = idx[dist < inner_mi * MILE_M]
    out = {"inner_mi": inner_mi, "outer_mi": outer_mi, "inner": tally(inner), "outer": tally(idx), "nearest": None}
    if len(idx):
        _m, c = _load()
        i = idx[0]
        out["nearest"] = {"m": float(dist[0]), "td": int(c["td"][i]), "api_known": bool(c["api"][i] > 0),
                          "w3": int(c["w3"][i]), "casing": int(c["csg"][i])}
    return out


def _mi(v: float) -> str:
    return "½" if v == 0.5 else f"{v:g}"


def _k(n: int) -> str:
    return f"{n:,}" if n else "none"


def records_text(t: dict) -> str:
    """'12 with a W-3 plugging record, 30 with casing on file (24 with a top of cement), 8 with neither'."""
    parts = [f"{_k(t['w3'])} with a W-3 plugging record", f"{_k(t['casing'])} with casing on file"
             + (f" ({_k(t['toc'])} with a top of cement)" if t["casing"] else "")]
    return ", ".join(parts) + (f", {t['neither']:,} with neither" if t["neither"] else ", every one with at least one")


def clause(lat, lon) -> str | None:
    if lat is None or lon is None:
        return None
    r = rings(lat, lon)
    if r is None or not r["outer"]["n"]:
        return None
    i, o, w = r["inner"], r["outer"], r["nearest"]
    noapi = f" ({o['no_api']:,} mapped with no API number)" if o["no_api"] else ""
    s = (f"oil and gas wellbores: {_k(i['n'])} of the Railroad Commission's mapped bottom spots lie within ½ mi of the "
         f"centroid and {o['n']:,} within 1 mi{noapi}; of the 1-mi ones, {records_text(o)}")
    nb = f"the nearest {w['m'] / MILE_M:.2f} mi away"
    if w["td"]:
        nb += f", total depth {w['td']:,} ft"
    nb += ("" if w["api_known"] else ", mapped with no API number") + (", with a W-3" if w["w3"] else "") \
        + (", with casing on file" if w["casing"] else "")
    m0 = meta()
    return (s + "; " + nb
            + f" (RRC well bottom locations, W-3 plugging and G-1/W-2 casing tables on the Texas Open Data Portal, read "
            f"{m0.get('retrieved') or 'undated'}) — a bottom spot is where a hole ends, which for a horizontal well can be a "
            "mile or more from where it was drilled; a W-3 on file is a plugging report filed, not plugs found sound, and "
            "neither record may be paper older than the digital file")

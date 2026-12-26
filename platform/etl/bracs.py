"""The nearest wells where TWDB's BRACS database holds a salinity record,
looked up at render time from data/water/bracs.json (build_bracs.py):
samples with a measured TDS, TWDB's salinity zone by depth interval, the
Gulf Coast study's zone tops and bottoms, and log-interpreted TDS.

A BRACS record is TWDB's evidence and interpretation at that well: not a
measurement of water under another parcel, not a yield, not a supply.
Salinity changes with depth and place. The site line says so.
"""
from __future__ import annotations

import functools
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                           # noqa: E402
from pointgrid import MILE_M, Points, grid, rows_within  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "bracs.json")
RADIUS_M = 5 * MILE_M


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {"meta": {}, "wells": []}, None
    d = packedrows.load(PATH, "wells", at=("lat", "lon"))
    d["wells"] = Points.of(d.get("wells") or [])
    return d, grid(d["wells"])


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def available() -> bool:
    return os.path.exists(PATH)


def nearby(lat, lon, radius_m: float = RADIUS_M) -> list[dict] | None:
    """[{"well": {...}, "m": metres}] nearest first within the radius; [] none; None without the store or coordinates."""
    if not available():
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    d, g = _load()
    if g is None:                               # no store; available() said so already
        return None
    pts = d.get("wells") or []
    return [{"well": w, "m": round(m, 1)} for w, m in rows_within(pts, g, la, lo, radius_m)]


def class_bounds(term: str) -> str:
    """'1,000–2,999 mg/L' for a TWDB class term, or ''."""
    for c in meta().get("tds_classes") or []:
        if c.get("term") == term:
            hi = c.get("high")
            return f"{c['low']:,}–{hi:,} mg/L" if hi is not None else f"{c['low']:,} mg/L and above"
    return ""


SHOW_ZONES = 6      # a ladder longer than this reads its first four rungs, then a summary of the rest


def unit_text(z: list) -> str:
    """' (Chicot Aquifer)' for a zone [top, bottom, class, unit]; for a merged zone whose pieces name more than one unit
    (a fifth item, its bottom piece's unit), only what the pieces say: ' (from the Glen Rose Formation, Upper to the Cow
    Creek Limestone)', ' (its top in the X)' or ' (its base in the Y)'; '' where nothing is named."""
    top = z[3] if len(z) > 3 and z[3] else None
    if len(z) < 5:
        return f" ({top})" if top else ""
    base = z[4] or None
    if top and base:
        return f" ({top} at its top and base)" if top == base else f" (from the {top} to the {base})"
    if top:
        return f" (its top in the {top})"
    return f" (its base in the {base})" if base else ""


def zones_text(zones: list) -> str:
    """'fresh 0–300 ft, slightly saline 300–800 ft, moderately saline below 800 ft' from [[top, bottom, class, unit], ...];
    a long ladder reads its first four intervals, then how many more there are, how deep they go and which classes they hold."""
    bits = []
    rest = ""
    if len(zones) > SHOW_ZONES:
        tail = zones[4:]
        deepest = max((z[1] if z[1] is not None else z[0]) for z in tail)
        classes = sorted({z[2].lower() for z in tail}, key=lambda c: [t.lower() for t in ("Fresh", "Slightly Saline", "Moderately Saline", "Very Saline", "Brine")].index(c) if c in [t.lower() for t in ("Fresh", "Slightly Saline", "Moderately Saline", "Very Saline", "Brine")] else 9)
        rest = f", then {len(tail)} more intervals to {deepest:,} ft alternating {' and '.join(classes)}"
        zones = zones[:4]
    for z in zones:
        top, bottom, term = z[0], z[1], z[2]
        span = f"{top:,}–{bottom:,} ft" if bottom is not None else f"below {top:,} ft"
        bits.append(f"{term.lower()} {span}" + unit_text(z))
    return ", ".join(bits) + rest

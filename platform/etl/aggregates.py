"""TCEQ's register of aggregate production operations, read at render time from data/water/apo_sites.json
(build_apo_sites.py, from TCEQ's own dataset on the Texas Open Data Portal), for the aggregate_sites site line.

A registration is what 30 TAC chapter 342 requires of a quarry or pit that extracts stone, sand, gravel, caliche, dirt
or soil for sale: renewed each year and inspected every three years. This reader counts the active registrations within
five miles of the centroid, the acres disturbed among them and the materials they produce, and names the nearest, and the
largest where that is another; with none within five miles it names the nearest within 25. A point more than a mile
outside the county its own record names is counted in the store and never measured from (countyplace.py). A registration
is not a mining permit, a mineral right or a reserve, the acres are the registrant's own figure, and an operation whose
material is used on site or next door, only in public works, or not for sale need not register, so a lease's own caliche
pit may be missing. No operator is named, since the store keeps none. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "water", "apo_sites.json")
from pointgrid import MILE_M, grid, within  # noqa: E402

RADIUS_M = 5 * MILE_M
FAR_M = 25 * MILE_M
CONFLICT_MI = 1.0                 # countyplace.CONFLICT_MI: a point further out than this disagrees with its record
WORDS = {"other": "other material"}


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    placed = [r for r in d.get("sites") or [] if r.get("status") == "ACTIVE" and r.get("lat") is not None
              and r.get("lon") is not None and r.get("off_county_mi") is not None and r["off_county_mi"] <= CONFLICT_MI]
    return d.get("meta") or {}, placed, grid(placed)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _point(lat, lon) -> tuple[float, float] | None:
    """(lat, lon) as floats, or None when either is missing or not a number."""
    try:
        return float(lat), float(lon)
    except (TypeError, ValueError):
        return None


def near(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(record, metres)] for the active, placed registrations within the radius, nearest first."""
    _m, pts, g = _load()
    at = _point(lat, lon)
    if not pts or at is None:
        return []
    return [(pts[i], d) for i, d in within(pts, g, at[0], at[1], radius_m)]


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _and(items: list) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def _materials(r: dict) -> str:
    return _and([WORDS.get(m, m) for m in r.get("materials") or []] or ["material it does not name"])


def _acres(a) -> str:
    return f"{a:,.0f} acre{'' if round(a) == 1 else 's'}" if a is not None else "an unstated area"


def _site(r: dict, m: float) -> str:
    since = f", registered since {r['registered']}" if r.get("registered") else ""
    return (f"{_dist(m)} away, produces {_materials(r)} on {_acres(r.get('acres_disturbed'))} disturbed "
            f"({r['registration']}{since})")


def clause(lat, lon) -> str | None:
    """The aggregate_sites line, or None without a position or a store."""
    m = meta()
    if not m or _point(lat, lon) is None:
        return None
    read = (f"TCEQ's register of aggregate production operations (its rows updated {m.get('rows_updated') or 'undated'}, "
            f"read {m.get('retrieved') or 'undated'})")
    tail = ("a registration TCEQ requires of a quarry or pit that extracts stone, sand, gravel, caliche, dirt or soil for "
            "sale, renewed each year and inspected every three years (30 TAC chapter 342): not a mining permit, a mineral "
            "right or a reserve, and the acres disturbed are the registrant's own figure; an operation whose material is "
            "used on site or next door, only in public works, or not for sale need not register, nor a plant that only "
            "processes, so a lease's own caliche pit may not be here; no operator is named, and a point more than a mile "
            "outside the county its own record names is not measured from")
    mi = f"{RADIUS_M / MILE_M:,.0f} mi"
    hits = near(lat, lon, RADIUS_M)
    if not hits:
        far = near(lat, lon, FAR_M)
        if not far:
            return f"aggregate operations: {read} has no active registration within {FAR_M / MILE_M:,.0f} mi of the centroid — {tail}"
        r0, d0 = far[0]
        return (f"aggregate operations: {read} has no active registration within {mi} of the centroid; the nearest, "
                f"{_site(r0, d0)} — {tail}")
    n = len(hits)
    r0, d0 = hits[0]
    if n == 1:
        return (f"aggregate operations: {read} has 1 active registration within {mi} of the centroid: "
                f"{_site(r0, d0)} — {tail}")
    acres = sum(r.get("acres_disturbed") or 0.0 for r, _ in hits)
    unstated = sum(1 for r, _ in hits if r.get("acres_disturbed") is None)
    counts: dict[str, int] = {}
    for r, _ in hits:
        for x in r.get("materials") or []:
            counts[x] = counts.get(x, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    mats = _and([f"{WORDS.get(k, k)} ({v}{' of them' if i == 0 else ''})" for i, (k, v) in enumerate(ranked)])
    big_r, big_d = max(hits, key=lambda h: (h[0].get("acres_disturbed") or -1.0, -h[1]))
    largest = ""
    if big_r is not r0 and (big_r.get("acres_disturbed") or 0.0) > (r0.get("acres_disturbed") or 0.0):
        largest = (f"; the largest, {_dist(big_d)} away, {_acres(big_r.get('acres_disturbed'))} disturbed "
                   f"({_materials(big_r)}; {big_r['registration']})")
    return (f"aggregate operations: {read} has {n} active registrations within {mi} of the centroid, producing {mats}, "
            f"with {acres:,.0f} acres disturbed among them{f' ({unstated} with no area stated)' if unstated else ''}; "
            f"the nearest, {_site(r0, d0)}{largest} — {tail}")

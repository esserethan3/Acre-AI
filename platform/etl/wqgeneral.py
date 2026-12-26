"""TCEQ's water quality general permit authorizations, active and pending, read at render time from
data/water/wq_general_permits.json (build_wq_general_permits.py, from TCEQ's own dataset on the Texas Open Data
Portal), for the wq_general_permits site line.

A general permit covers a class of facility: a feeding operation, a concrete plant or an industrial yard operates
under the coverage TCEQ grants the whole class, with no individual permit and, mostly, no mapped outfall, so none of
them reaches the outfalls line. This reader names, within five miles of the centroid, each class's authorizations in
the dataset's words, the nearest of each, and how many TCEQ lists as pending. Phase II MS4 and pesticide coverage is
area-wide and its point nominal, so it is never named as near, and a point more than a mile outside the county its
own record names is counted in the store and never measured from (countyplace.py). Coverage is an authorization, not
a measurement: no discharge, no limit met or missed and no inspection is implied, and no operator is named, since the
store keeps none. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                           # noqa: E402
PATH = os.path.join(ROOT, "data", "water", "wq_general_permits.json")
from pointgrid import MILE_M, Points, grid, rows_within  # noqa: E402

RADIUS_M = 5 * MILE_M
CONFLICT_MI = 1.0                 # countyplace.CONFLICT_MI: a point further out than this disagrees with its record
NOT_NEAR = {"SWM", "WW87"}        # Phase II MS4 and pesticide coverage: area-wide, at a nominal point
# The order the line names the classes in: the ones a buyer asks about first, the industrial stormwater sites last.
ORDER = ("WW92", "WW50", "WW11", "WW31", "WW34", "WW13", "WW64", "SWD")


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}, {}, []
    numbers: list = []
    d = packedrows.load(PATH, "permits", at=("lat", "lon", "off_county_mi"),
                        each=lambda block: numbers.extend(r["permit"] for r in block))
    recs = d.get("permits") or packedrows.Rows()
    placed = Points.of(recs, keep=recs.at["off_county_mi"] <= CONFLICT_MI if recs else None)
    return d.get("meta") or {}, placed, grid(placed), {k: i for i, k in enumerate(numbers)}, recs


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def authorization(number) -> dict | None:
    by, recs = _load()[3:]
    i = by.get(str(number or "").strip().upper())
    return None if i is None else recs[i]


def words(program: str, n: int = 1) -> str:
    """The dataset's words for a program's facilities, singular or plural; a code it does not describe as the code."""
    w = (meta().get("programs") or {}).get(program) or {}
    return (w.get("one") if n == 1 else w.get("many")) or f"authorization{'s' if n != 1 else ''} under program {program}"


def near(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(record, metres)] for the placed authorizations within the radius, nearest first, never an area-wide one."""
    pts, g = _load()[1:3]
    if not pts or lat is None or lon is None:
        return []
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    return [(r, d) for r, d in rows_within(pts, g, lat, lon, radius_m) if r.get("program") not in NOT_NEAR]


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def _cafo_clause(individual: list | None, mi: str) -> str:
    """The feeding operations TCEQ permits individually (wqpermits.py's list), which the general permits list does not
    hold: 50 on 2026-11-07, 34 of them in Erath County."""
    if not individual:
        return ""
    n = len(individual)
    r0, d0 = individual[0]
    pend = sum(1 for r, _ in individual if str(r.get("status") or "").upper() == "PENDING")
    return (f"; TCEQ's individual permits list has {n} concentrated animal feeding operation{'s' if n != 1 else ''} "
            f"under {'an individual permit' if n == 1 else 'individual permits'} within {mi}"
            f"{f' ({pend} pending)' if pend else ''}, "
            f"{'the nearest ' if n > 1 else ''}{_dist(d0)} away ({r0['permit']})")


def describe(lat, lon, county: str | None = None, radius_m: float = RADIUS_M, individual_cafos: list | None = None
             ) -> str | None:
    """The general_permits line, or None without a position or a store. individual_cafos: [(record, metres)] from
    TCEQ's individual permits list (wqpermits.of_type), which holds the feeding operations the general permits list
    does not; they are named after the general permits."""
    m = meta()
    if not m or lat is None or lon is None:
        return None
    hits = near(lat, lon, radius_m)
    mi = f"{radius_m / MILE_M:,.0f} mi"
    where = f" of the centroid{' in ' + county + ' County' if county else ''}"
    read = f"TCEQ's water quality general permits list (read {m.get('retrieved') or 'undated'})"
    tail = ("coverage under a general permit says a facility of that class operates there under terms TCEQ set for the "
            "whole class: it carries no discharge volume, no limit met or missed and no inspection, the operator is not "
            "named here, and the list holds no construction stormwater coverage; a point more than a mile outside the "
            "county its own record names is not measured from")
    extra = _cafo_clause(individual_cafos, mi)
    if not hits:
        return (f"general permits: {read} places no feeding operation, quarry, concrete plant, oil and gas or "
                f"petroleum facility, aquaculture or water treatment plant, and no industrial stormwater site, under a "
                f"general permit within {mi}{where}{extra} — {tail}")
    groups: dict[str, list] = {}
    for r, d in hits:
        groups.setdefault(r.get("program") or "", []).append((r, d))
    keys = [k for k in ORDER if k in groups] + sorted(k for k in groups if k not in ORDER)
    parts = []
    for k in keys:
        g = groups[k]
        n = len(g)
        r0, d0 = g[0]
        bits = []
        if k == "SWD":
            nec = sum(1 for r, _ in g if r.get("kind") == "no exposure certification")
            what = (f"no exposure certification{'s' if nec != 1 else ''}, by which an operator states that no "
                    "industrial material or activity there is exposed to stormwater")
            if nec and nec < n:
                bits.append(f"{n - nec} authorization{'s' if n - nec != 1 else ''} and {nec} {what}")
            elif nec:
                bits.append(what)
        pend = sum(1 for r, _ in g if r.get("status") == "PENDING")
        if pend:
            bits.append(f"{pend} pending")
        label = f"{n} {words(k, n)}" + (f" ({'; '.join(bits)})" if bits else "")
        parts.append(f"{label}, {'the nearest ' if n > 1 else ''}{_dist(d0)} away ({r0['permit']})")
    total = len(hits)
    return (f"general permits: {read} has {total} authorization{'s' if total != 1 else ''} within {mi}{where}: "
            f"{'; '.join(parts)}{extra} — {tail}")

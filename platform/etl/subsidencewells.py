"""The subsidence districts' own well registers around a point — from
data/water/subsidence_wells.json (build_subsidence_wells.py), read at render
time from a centroid on the subsidence line.

The Harris-Galveston and Fort Bend Subsidence Districts publish the wells they
permit as the layers behind their Well Radius Report tools: every well with
the intended use and status the District files it under, the year drilled,
the depth and the first screen. Where a parcel sits within a mile of one the
line says how many the District's register places within that mile, what
they are for, and the nearest one's construction — as filed, not measured
here.

WHAT IT IS NOT. A register of wells, uses and statuses. It carries no
permitted volume and no pumped volume: the area totals on the same line are
the District's reported withdrawals for the whole regulatory area and are not
these wells' share; a count of permitted wells is not an allocation, a
capacity or a yield.
"""
from __future__ import annotations

import functools
import os
from collections import Counter
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "subsidence_wells.json")
MILE_KM = 1.609344


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    return packedrows.load(PATH, "wells", at=("lat", "lon"))


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _km(lat1, lon1, lat2, lon2) -> float:
    return pointgrid.distance_m(lat1, lon1, lat2, lon2) / 1000.0   # along the GRS80 ellipsoid (round 7, step 62)


def within(lat, lon, radius_km: float = MILE_KM) -> list[tuple[float, dict]]:
    """(km, well) for every registered well within the radius, nearest first."""
    d = _load()
    if not d or lat is None or lon is None:
        return []
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    box = radius_km / 100.0
    out = []
    wells = d.get("wells") or []
    for w in (wells[i] for i in packedrows.close(wells, lat, lon, box, box)):
        km = _km(lat, lon, w["lat"], w["lon"])
        if km <= radius_km:
            out.append((km, w))
    out.sort(key=lambda t: t[0])
    return out


def rollup(district: str, scope: str, name: str) -> dict | None:
    for r in _load().get("rollups") or []:
        if r["district"] == district and r["scope"] == scope and r["name"] == name:
            return r
    return None


def _well_words(w: dict) -> str:
    bits = []
    if w.get("intended_use"):
        bits.append(w["intended_use"].lower() if w["intended_use"] not in ("Other",) else "other non-exempt use")
    if w.get("status"):
        bits.append(w["status"].lower())
    if w.get("year_drilled"):
        bits.append(f"drilled {w['year_drilled']}")
    if w.get("total_depth_ft"):
        bits.append(f"{w['total_depth_ft']:,.0f} ft deep" + (f", first screen {w['depth_first_screen_ft']:,.0f} ft" if w.get("depth_first_screen_ft") else ""))
    if w.get("diameter_in"):
        bits.append(f"{w['diameter_in']:.0f}-in")
    return ", ".join(bits) or "no use, status or construction filed"


def clause(lat, lon) -> str:
    """'' where no registered well lies within a mile."""
    near = within(lat, lon)
    if not near:
        return ""
    m = meta()
    km, w = near[0]
    dist = w["district"]
    short = "HGSD" if dist.startswith("Harris") else "FBSD" if dist.startswith("Fort Bend") else dist
    edited = ((m.get("sources") or {}).get(dist) or {}).get("data_last_edited") or "an undated edit"
    ws = [x for _, x in near]
    uses = Counter(x.get("intended_use") or "use not stated" for x in ws)
    oper = sum(1 for x in ws if x.get("status") == "Operable")
    plugged = sum(1 for x in ws if x.get("status") in ("Plugged", "Abandoned", "Capped", "Void", "Not Drilled"))
    def _u(u: str) -> str:
        return "other non-exempt" if u == "Other" else u.lower()
    use_words = ", ".join(f"{n} {_u(u)}" for u, n in uses.most_common(3))
    out = (f"; the {short}'s own well register (its permit-well layer, last edited {edited}) places {len(ws)} "
           f"{'well' if len(ws) == 1 else 'wells'} within 1 mi — {use_words}; {oper} filed operable, {plugged} plugged, capped, abandoned, "
           f"void or never drilled — nearest {km * 0.621371:.2f} mi away ({_well_words(w)}, as filed)")
    area = w.get("regulatory_area")
    r = rollup(dist, "regulatory area", area) if area else None
    if r and r["wells"] >= 10:
        top = list(r["by_intended_use"].items())[:2]
        out += (f"; the register holds {r['wells']:,} wells across the whole of {area}, "
                + " and ".join(f"{n:,} {_u(u)}" for u, n in top) + " among them")
    out += (". The register says which wells and what for, never how much: it carries no permitted volume and no pumping, "
            "the area total above is the district's figure and not these wells' share, and a count of permitted wells is "
            "not a capacity or a yield")
    return out

"""FEMA's letters of map change near a parcel, read at render time from data/water/flood_map_changes.json
(build_flood_map_changes.py, from FEMA's National Flood Hazard Layer) and location.lat, location.lon.

THE LETTERS. FEMA's completed determinations on a structure or lot — Letters of Map Amendment (LOMA) and Letters of Map
Revision based on Fill (LOMR-F, LOMR-FW, LOMR-VZ) — within the parcel's reach: 1 km of the centroid, or half the
diagonal of a square of its gross acreage, as on the coastal barrier line. The line counts them by FEMA's outcome:
- removed: a structure or property, or part of one, taken out of the special flood hazard area by the letter;
- out as shown: found already outside it on the map;
- denied: left in it, some with the floodway named;
- other: several outcomes on one case, unknown, an informational letter, or a case dropped or withdrawn.
It names the nearest with its case number, category, the date the case ended, the kind of lot, FEMA's outcome and
FEMA's revalidation status as FEMA writes it. With none in reach it names the nearest within a mile.

A SUPERSEDED LETTER. In FEMA's words (its fact sheet on the Summary of Map Actions, October 2012), a superseded letter
"is no longer valid and the property or structure is considered to be located within a Special Flood Hazard Area" on
the revised map. The line says so where FEMA's status is Superseded, and gives every other status as written.

THE REVISIONS. A LOMR area that holds the centroid: its case, effective date and FEMA's status.

A letter is FEMA's determination for the structure or lot it names, on the map then effective, never for this parcel;
the effective FIRM and any later letter govern. Nothing is stamped. Silent where no letter is within a mile and no
revision area holds the centroid.
"""
from __future__ import annotations

import collections
import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402
from coastalbarrier import reach_m                                         # noqa: E402  (the same parcel reach)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_map_changes.json")
NEAREST_M = pointgrid.MILE_M
REMOVED = frozenset({"Structure removed-Property partially inundated", "Property removed", "Portion of property removed"})
OUT_AS_SHOWN = frozenset({"Structure out as shown-Property partially inundated", "Property out as shown",
                          "Portion of property out as shown"})
DENIED = frozenset({"Structure denied", "Denied", "Portion of property denied", "Property denied",
                    "Structure denied and in floodway", "Denied-In Floodway", "Portion of property denied and in floodway",
                    "Property denied and in floodway"})
SUPERSEDED = ("FEMA's account: a superseded letter “is no longer valid and the property or structure is considered to "
              "be located within a Special Flood Hazard Area” on the revised map")


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, letters as dicts, their grid, revision areas with a bounding box); empty without the file."""
    if not os.path.exists(PATH):
        return {}, [], {}, []
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    meta = d.get("meta") or {}
    codes = meta.get("codes") or {}
    oc, lc, rc = codes.get("outcomes") or [], codes.get("lots") or [], codes.get("reval") or []
    cols = d.get("loma_columns") or []
    pts = []
    for row in d.get("lomas") or []:
        p = dict(zip(cols, row))
        p["outcome"] = oc[p["outcome"]] if isinstance(p.get("outcome"), int) and p["outcome"] < len(oc) else None
        p["lot"] = lc[p["lot"]] if isinstance(p.get("lot"), int) and p["lot"] < len(lc) else None
        p["reval"] = rc[p["reval"]] if isinstance(p.get("reval"), int) and p["reval"] < len(rc) else None
        if p.get("lat") is not None and p.get("lon") is not None:
            pts.append(p)
    rcols = d.get("lomr_columns") or []
    areas = []
    for a in d.get("lomrs") or []:
        r = dict(zip(rcols, a.get("p") or []))
        r["rings"] = a.get("rings") or []
        xs = [q[0] for ring in r["rings"] for q in ring]
        ys = [q[1] for ring in r["rings"] for q in ring]
        if xs:
            r["bbox"] = (min(xs), min(ys), max(xs), max(ys))
            areas.append(r)
    return meta, pts, pointgrid.grid(pts), areas


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def near(lat, lon, radius_m: float) -> list[dict]:
    """The letters inside the radius, nearest first, each with its distance as m."""
    _, pts, g, _ = _load()
    return [dict(pts[i], m=d) for i, d in pointgrid.within(pts, g, lat, lon, radius_m)]


def _inside(lon: float, lat: float, rings) -> bool:
    """Even-odd over every ring, so a hole in an area is outside it."""
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def revisions_at(lat, lon) -> list[dict]:
    """The LOMR areas that hold the point, the latest effective first."""
    lat, lon = float(lat), float(lon)
    hits = [{k: v for k, v in a.items() if k not in ("rings", "bbox")} for a in _load()[3]
            if a["bbox"][0] <= lon <= a["bbox"][2] and a["bbox"][1] <= lat <= a["bbox"][3]
            and _inside(lon, lat, a["rings"])]
    return sorted(hits, key=lambda a: str(a.get("effective") or ""), reverse=True)


def group(outcome) -> str:
    return ("removed" if outcome in REMOVED else "out as shown" if outcome in OUT_AS_SHOWN
            else "denied" if outcome in DENIED else "other")


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def letter(p: dict) -> str:
    """'LOMA 19-06-2345A, ended 2019-08-12, a single structure, “Structure removed-Property partially inundated”
    (FEMA's revalidation status: Not incorporated)'."""
    lot = {"Single structure": ", a single structure", "Multiple structure": ", several structures",
           "Single lot": ", a single lot", "Multiple lot": ", several lots"}.get(str(p.get("lot") or ""), "")
    when = f", ended {p['ended']}" if p.get("ended") else ", undated"
    out = f", “{p['outcome']}”" if p.get("outcome") else ", its outcome unstated"
    rv = p.get("reval")
    # FEMA writes "None" for 13,783 of the letters: quoted, so it reads as FEMA's word and not as a value missing here
    status = (f" (FEMA's revalidation status: Superseded — {SUPERSEDED})" if rv == "Superseded"
              else " (FEMA's revalidation status: “None”)" if rv == "None"
              else f" (FEMA's revalidation status: {rv})" if rv else "")
    return f"{p.get('category')} {p.get('case')}{when}{lot}{out}{status}"


def _counts(hits: list[dict]) -> str:
    c = collections.Counter(group(h.get("outcome")) for h in hits)
    bits = []
    if c["removed"]:
        bits.append(f"{c['removed']} removing a structure or property, or part of one, from the special flood hazard area")
    if c["out as shown"]:
        bits.append(f"{c['out as shown']} finding it already outside as mapped")
    if c["denied"]:
        bits.append(f"{c['denied']} denied")
    if c["other"]:
        bits.append(f"{c['other']} with another outcome")
    return bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " and " + bits[-1]


def _revision(a: dict) -> str:
    st = a.get("status")
    note = {"Superseded": ", which FEMA marks superseded by a later map", "Incorporated": ", since incorporated into the map",
            "Revalidated": ", revalidated on a later map"}.get(str(st), "")
    return (f"the centroid lies in an area FEMA revised by LOMR {a.get('case')}, effective "
            f"{a.get('effective') or 'on an undated day'}{note}")


def clause(lat, lon, gross_acres=None) -> str:
    """'FEMA letters of map change (FEMA's National Flood Hazard Layer, read …): 6 letters within 1,000 m of the centroid
    — …; the nearest, 140 m away: LOMA …', or '' without the store, a position, a letter within a mile or a revision."""
    m = meta()
    if not m or lat is None or lon is None:
        return ""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return ""
    reach = reach_m(gross_acres)
    parts = [_revision(a) for a in revisions_at(lat, lon)[:1]]
    hits = near(lat, lon, reach)
    if hits:
        n = len(hits)
        parts.append(f"{n} letter{'' if n == 1 else 's'} within {_dist(reach)} of the centroid, the parcel's reach — "
                     f"{_counts(hits)}; the nearest, {_dist(hits[0]['m'])} away: {letter(hits[0])}")
    else:
        far = near(lat, lon, max(NEAREST_M, reach + 1))
        if far:
            parts.append(f"no letter within {_dist(reach)} of the centroid, the parcel's reach; the nearest, "
                         f"{_dist(far[0]['m'])} away: {letter(far[0])}")
    if not parts:
        return ""
    return (f"FEMA letters of map change (FEMA's National Flood Hazard Layer, read {m.get('retrieved') or 'undated'}): "
            + "; ".join(parts) + " — each letter is FEMA's determination for the structure or lot it names, on the map "
            "then effective, not for this parcel; the effective FIRM and any later letter govern")

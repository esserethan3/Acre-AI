"""Where FEMA's flood map stands at a parcel, read at render time from data/water/flood_map_status.json
(build_flood_map_status.py, from FEMA's National Flood Hazard Layer) and location.lat, location.lon and parcel.county.

THE PANEL IN EFFECT. The effective FIRM panel of the parcel's county's map that holds the centroid: its number, the map,
the date it took effect and its age at the read, and FEMA's reason where it did not print the panel. A county's map is
its countywide DFIRM, or, where it has none, a community-based map of a community in it (Live Oak County's own, the City
of El Paso's). FEMA's panels lie on one statewide grid, so a neighbouring county's panel can hold the same point at a
county line: it is not this county's map and is never named for it. Where no panel of the county's maps holds the
centroid, the line says so: the community's flood map may be on paper only, or there may be none. Without a county,
every map whose panel holds the centroid is named.

A NEW MAP COMING. Where a pending map of the county reaches the centroid, the line gives the date its final maps take
effect and the new panel at the centroid, with the panel it takes the place of; where a preliminary map does, the date
FEMA issued it, said as FEMA's proposal, not final and not in effect, and its new panel at the centroid. A map reaches
the centroid where the area FEMA's layer marks for it holds the centroid, or one of its new panels does: a new panel's
rectangle can reach past that area, and the line then says the area does not reach the centroid. A preliminary or
pending map that FEMA's layer still lists after it took effect is not said, nor a preliminary map whose DFIRM has
reached the pending stage, which its pending map speaks for. A pending date that has passed since the read is said as
passed, since the panel named may by then have been replaced.

The panel says which map is in effect and since when, never the flood zone on the parcel; the flood zones line reads
that. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import re
from datetime import date

import packedrows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_map_status.json")
OUTSIDE = re.compile(r"outside", re.I)      # FEMA's reasons for not printing a panel that lies outside its county or study


class _Areas:
    """The areas of one kind that FEMA draws, kept packed: their fields by name, and which of them hold a point."""

    def __init__(self, rows, columns):
        self.rows, self.columns = rows or [], columns or []

    def __iter__(self):
        return (self._named(a) for a in self.rows if any(a.get("rings") or []))

    def _named(self, a: dict) -> dict:
        return dict(zip(self.columns, a.get("p") or []))

    def at(self, lat: float, lon: float) -> list[dict]:
        near = [self.rows[i] for i in packedrows.touching(self.rows, lon, lat, lon, lat)]
        return [self._named(a) for a in near if _inside(lon, lat, a["rings"])]


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, _Areas, _Areas, _Areas, _Areas]:
    """(meta, effective panels, preliminary areas, pending areas, new panels); empty without the file."""
    if not os.path.exists(PATH):
        none = _Areas([], [])
        return {}, none, none, none, none
    d = packedrows.load(PATH, "panels", "preliminary", "pending", "new_panels", corners=packedrows.ringed)
    return (d.get("meta") or {}, _Areas(d.get("panels"), d.get("panel_columns")),
            _Areas(d.get("preliminary"), d.get("preliminary_columns")),
            _Areas(d.get("pending"), d.get("pending_columns")),
            _Areas(d.get("new_panels"), d.get("new_panel_columns")))


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _inside(lon: float, lat: float, rings) -> bool:
    """Even-odd: a point in a hole, or in two overlapping parts, is outside."""
    inside = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
    return inside


def panels_at(lat, lon) -> list[dict]:
    """Every effective panel holding the point, of any map, the latest first."""
    return sorted(_load()[1].at(float(lat), float(lon)), key=lambda p: str(p.get("effective") or ""), reverse=True)


def preliminary_at(lat, lon) -> list[dict]:
    return sorted(_load()[2].at(float(lat), float(lon)), key=lambda p: str(p.get("issued") or ""), reverse=True)


def pending_at(lat, lon) -> list[dict]:
    return sorted(_load()[3].at(float(lat), float(lon)), key=lambda p: str(p.get("effective") or ""), reverse=True)


def new_panels_at(lat, lon) -> list[dict]:
    return _load()[4].at(float(lat), float(lon))


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", " ".join(str(name or "").split()), flags=re.I).lower()


def _map(dfirm) -> dict:
    return (meta().get("map_counties") or {}).get(dfirm) or {}


def _mine(rows: list[dict], county) -> list[dict]:
    """The rows of maps of the parcel's county; every row without a county."""
    if not county_key(county):
        return rows
    return [r for r in rows if county_key(_map(r.get("dfirm")).get("county")) == county_key(county)]


def map_name(dfirm) -> str:
    """'map 48453C (Travis County's countywide map)', 'map 480214 (the City of El Paso's community-based map)'."""
    m = _map(dfirm)
    if m.get("kind") == "countywide" and m.get("county"):
        return f"map {dfirm} ({m['county']} County's countywide map)"
    if m.get("kind") == "community" and m.get("community"):
        who = m["community"]
        return f"map {dfirm} ({'the ' if who.startswith(('City of', 'Town of', 'Village of')) else ''}{who}'s community-based map)"
    return f"map {dfirm}"


def effective_at(lat, lon, county=None) -> list[dict]:
    """The effective panels of the county's maps holding the point, one per map: its countywide map's where one holds it,
    else a community-based map's; every map's without a county. Within a map, a panel FEMA did not print as lying
    outside the county yields to any other, then the latest is named."""
    held = _mine(panels_at(lat, lon), county)
    if county_key(county):
        held = [p for p in held if _map(p.get("dfirm")).get("kind") == "countywide"] or held
    held = sorted(held, key=lambda p: bool(OUTSIDE.search(str(p.get("not_printed_reason") or ""))))
    one: dict = {}
    for p in held:
        one.setdefault(p.get("dfirm"), p)
    return list(one.values())


def years_between(a: str, b: str) -> float:
    return (date.fromisoformat(b) - date.fromisoformat(a)).days / 365.25


def panel_phrase(p: dict, read: str) -> str:
    s = f"{p.get('panel')}, on {map_name(p.get('dfirm'))}"
    if "Not Printed" in str(p.get("type") or ""):
        why = p.get("not_printed_reason")
        s += ", a panel FEMA did not print" + (f" (“{why}”)" if why else "")
    eff = str(p.get("effective") or "")
    if eff and eff <= read:
        s += f", in effect since {eff}, {years_between(eff, read):.1f} years at the read"
    elif eff:
        s += f", taking effect on {eff}, after the read"
    return s


def coming_at(stage: str, lat: float, lon: float, county=None) -> list[tuple[dict, bool, dict | None]]:
    """The county's maps at a stage ("pending" or "preliminary") that reach the point, latest first, as (map row, whether
    its area holds the point, its new panel holding the point or None). A map reaches the point where its area holds it
    or one of its new panels does: a new panel's rectangle can reach past the area FEMA's layer marks. Only maps FEMA's
    layer still lists as coming count: pending or passed-but-not-yet-effective, preliminary open or with no panels."""
    states = ("pending", "date_passed") if stage == "pending" else ("open", "no_panels")
    areas, every = (pending_at(lat, lon), _load()[3]) if stage == "pending" else (preliminary_at(lat, lon), _load()[2])
    found: dict = {}
    for a in _mine(areas, county):
        if a.get("state") in states:
            found.setdefault(a.get("dfirm"), [a, True, None])
    for n in sorted(_mine([n for n in new_panels_at(lat, lon) if n.get("stage") == stage], county),
                    key=lambda n: str(n.get("panel"))):
        d = n.get("dfirm")
        if d not in found:
            row = next((r for r in every if r.get("dfirm") == d and r.get("state") in states), None)
            if row is None:
                continue
            found[d] = [row, False, None]
        found[d][2] = n
    key = "effective" if stage == "pending" else "issued"
    return [(a, inside, n) for a, inside, n in sorted(found.values(), key=lambda f: str(f[0].get(key) or ""), reverse=True)]


def _new_panel(inside: bool, n: dict | None, total, stage: str) -> str:
    if n is not None:
        s = f": new panel {n.get('panel')} holds the centroid" + (f", in place of {n['replaces']}" if n.get("replaces") else "")
        return s + ("" if inside else f", though the area FEMA's {stage} layer marks for the map does not reach it")
    if not total:
        return "; FEMA's layer lists none of its panels as new"
    return f"; the panel at the centroid is not among the {total} new panels it lists"


def clause(lat, lon, county=None, today: str | None = None) -> str:
    """"FEMA's flood map at the centroid (FEMA's National Flood Hazard Layer, read …): the effective FIRM panel at the
    centroid is 48453C0465K, on map 48453C (Travis County's countywide map), in effect since 2020-01-22, 6.8 years at the
    read; … — which map is in effect and since when, not the flood zone on the parcel", or '' without the store or a
    position. today (YYYY-MM-DD, default the date it runs) decides whether a pending date has passed."""
    m = meta()
    if not m or lat is None or lon is None:
        return ""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return ""
    read = str(m.get("retrieved") or date.today().isoformat())
    today = today or date.today().isoformat()
    parts = []
    eff = effective_at(lat, lon, county)
    if len(eff) == 1:
        parts.append("the effective FIRM panel at the centroid is " + panel_phrase(eff[0], read))
    elif eff:
        parts.append(f"panels of {len(eff)} maps meet at the centroid: " + "; ".join(panel_phrase(p, read) for p in eff))
    else:
        name = re.sub(r"\s+county$", "", " ".join(str(county or "").split()), flags=re.I)
        where = f" for {name} County" if name else ""
        parts.append(f"no digital FIRM panel{where} holds the centroid: the community's flood map may be on paper only, "
                     "or there may be none")
    here = {eff[0].get("dfirm")} if len(eff) == 1 else set()       # "this map" only where one map is named
    pend = coming_at("pending", lat, lon, county)
    if pend:
        a, inside, n = pend[0]
        when = str(a.get("effective") or "")
        this = a.get("dfirm") in here
        if a.get("state") == "date_passed":
            head = (f"FEMA's pending layer gives {'this map' if this else map_name(a.get('dfirm'))} final maps effective "
                    f"{when}, a date passed at the read, and its effective layer did not yet hold them")
        elif when <= today:
            head = (f"FEMA's final {'revision of this map was' if this else 'maps for ' + map_name(a.get('dfirm')) + ' were'}"
                    f" to take effect on {when}, after the read, so "
                    + ("the panel named here may since have been replaced" if eff else "they may now be in effect"))
        else:
            head = (f"FEMA's final {'revision of this map is' if this else 'maps for ' + map_name(a.get('dfirm')) + ' are'}"
                    f" pending and take{'s' if this else ''} effect on {when}")
        parts.append(head + _new_panel(inside, n, a.get("new_panels"), "pending"))
    pre = [c for c in coming_at("preliminary", lat, lon, county)
           if not any(p[0].get("dfirm") == c[0].get("dfirm") for p in pend)]
    if pre:
        a, inside, n = pre[0]
        head = (f"FEMA issued {'a preliminary revision of this map' if a.get('dfirm') in here else 'preliminary maps for ' + map_name(a.get('dfirm'))}"
                f" on {a.get('issued')}, a proposal, not final and not in effect")
        if a.get("state") == "no_panels":
            head += "; FEMA's preliminary layer lists none of its panels"
        else:
            head += _new_panel(inside, n, a.get("new_panels"), "preliminary")
        parts.append(head)
    return (f"FEMA's flood map at the centroid (FEMA's National Flood Hazard Layer, read {read}): " + "; ".join(parts)
            + " — which map is in effect and since when, not the flood zone on the parcel")

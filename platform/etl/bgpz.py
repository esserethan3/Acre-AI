"""Whether the State has DESIGNATED the ground under a parcel a Brackish
Groundwater Production Zone, and on what date, read at render time from
data/water/bgpz.json (build_bgpz.py).

A DESIGNATION IS A REGULATORY ACT WITH A DATE. Under House Bill 30 (84th
Legislature, 2015) TWDB identifies and designates brackish groundwater
production zones. That the State designated an area says the State designated
it. It is not a measurement of water, not a yield, not a permit, and not a
statement that this tract can produce anything. The groundwater district still
permits the well, and aquifergeology/bracs carry what the rock and the salinity
records actually say.

THE DATE BELONGS TO THE ZONE, NOT THE FILE. Eight zones were designated
2016-10-20, twenty-three 2019-03-28 and four 2026-09-10. A parcel gets the date
of the zone it is actually in, because a designation ten years old and one made
this month are different regulatory facts.

WHICH ZONE, NOT JUST WHETHER. The zones stack by depth: at one point in the Hill
Country the Upper (Glen Rose), Middle (Glen Rose-Hensell-Cow Creek) and Lower
(Sligo-Hosston) Trinity are three separate designations in three geologic units.
All of them are reported, because "you are in a BGPZ" hides which unit was
designated and the unit is the whole content of the designation.

BRACKISH IS NOT FRESH. A designated zone is designated for BRACKISH production:
water that needs treatment. Nothing here says the water is potable as drawn.

Nothing is stamped from here.
"""
from __future__ import annotations

import functools
import os
from array import array

import packedrows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "bgpz.json")

IS_NOT = ("a designation is not a measurement, not a yield and not a permit — it is brackish water the "
          "State has designated a zone to produce, and the district still permits the well")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, list]:
    """The store's metadata and its zones, each ring of a zone as two arrays, its x and its y: the outlines are nearly
    all of the store, and two lines of a page ask for the zones about the same place."""
    if not os.path.exists(PATH):
        return {}, []
    zones: list = []

    def keep(block: list) -> None:
        zones.extend({**z, "rings": [(array("d", [p[0] for p in r]), array("d", [p[1] for p in r]))
                                     for r in z.get("rings") or []]} for z in block)

    return packedrows.load(PATH, "zones", each=keep, kept=False).get("meta") or {}, zones


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _in_ring(lon: float, lat: float, ring) -> bool:
    """Ray casting on one ring, as its x and its y. Crossings are counted on a
    half-open edge so a vertex is not counted twice."""
    inside = False
    xs, ys = ring
    if not xs:
        return False
    xj, yj = xs[-1], ys[-1]
    for xi, yi in zip(xs, ys):
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        xj, yj = xi, yi
    return inside


def _in_zone(lon: float, lat: float, z: dict) -> bool:
    """Even-odd across every ring of the zone, so a hole punched in a polygon
    reads as outside rather than inside."""
    b = z.get("bbox") or []
    if len(b) == 4 and not (b[0] <= lon <= b[2] and b[1] <= lat <= b[3]):
        return False
    inside = False
    for ring in z.get("rings") or []:
        if _in_ring(lon, lat, ring):
            inside = not inside
    return inside


def zones_at(lat, lon) -> list:
    """Every designated zone containing the point, outermost geologic unit
    first is not meaningful here, so they are ordered by designation date then
    id to keep a stable, readable sequence."""
    try:
        lat = float(lat)
        lon = float(lon)
    except (TypeError, ValueError):
        return []
    _, zs = _load()
    if not zs:
        return []
    hit = [z for z in zs if _in_zone(lon, lat, z)]
    return sorted(hit, key=lambda z: (z.get("designated") or "", z.get("bgpz") or ""))


def line(lat, lon, county=None) -> str | None:
    """What the State has designated under this point, as its own row.

    None where no zone contains the point. A parcel outside every designated
    zone is the ordinary case -- 35 zones do not cover Texas -- and saying
    "not in a BGPZ" on every parcel in the state would be noise, not a finding.

    This is a REGULATORY row and is deliberately kept off the brackish-evidence
    row beside it: that one reports TDS somebody measured or interpreted from a
    log, this one reports an act of the State. Folding a designation into a
    table of measurements is how a legal boundary starts reading as a finding
    about the water.
    """
    zs = zones_at(lat, lon)
    if not zs:
        return None
    m = meta()
    by_date: dict = {}
    for z in zs:
        by_date.setdefault(z.get("designated") or "an undated designation", []).append(z)
    bits = []
    for when, group in sorted(by_date.items()):
        units = []
        for z in group:
            u = z.get("geo_unit") or z.get("bgpz") or "an unnamed unit"
            units.append(f"{u} ({z.get('bgpz')})" if z.get("bgpz") else u)
        aq = sorted({z.get("aquifer") for z in group if z.get("aquifer")})
        head = f"{', '.join(units)} in the {', '.join(aq)}" if aq else ", ".join(units)
        bits.append(f"{head}, designated {when}")
    n = len(zs)
    # The county is locating context a reader needs and not decoration: a
    # designation is a regulatory fact, and the district that will actually
    # permit a well under it is local. A zone spans many counties, so the row
    # names the one the centroid is in.
    where = f"the centroid, in {str(county).strip()} County, lies inside " if county else \
            "the centroid lies inside "
    return ("brackish production zone: " + where
            + (f"{n} designated Brackish Groundwater Production Zones — " if n != 1
               else "a designated Brackish Groundwater Production Zone — ")
            + "; ".join(bits)
            + f" under {m.get('authority') or 'House Bill 30 (2015)'} — " + IS_NOT)

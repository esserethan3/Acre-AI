"""Which of the water districts TCEQ maps hold a parcel, read at render time from data/overlays/water_districts.geojson
(build_water_district_overlay.py: TCEQ's Water Districts layer, the one the registry is built from, with its polygons)
through landoverlay.

Inside one or more districts the line names each: the districts TCEQ records as active first, then the rest, each
group in the order districts_bulk.py names the district it stamps as parcel.district, the tightest taxing body first
(a municipal utility district before the water control and improvement district or river authority around it), then
the smaller. districts_bulk.py does not look at status; the line does, since an inactive district is not a provider.
Each district comes with TCEQ's district number, the type in the words TCEQ's own viewer uses (waterinfra.type_name; a
code it does not name is given as the code), and its status as TCEQ's Water Districts Database records it (the
registry's activity_status): active, inactive, deleted or dissolved, and the rest in the database's words. The layer
carries a STATUS code of its own, but it is not kept in step with the database (on 2026-11-07 it disagreed for 366 of
the 2,793 districts, 278 of them coded I and active in the database), so it is said only where the database's status
is not held, and then as the map's code.
When the first district's mapped edge lies within the parcel's reach (1 km, or half the diagonal of a square of its
gross acreage, as on the coastal barrier line) the line says part of the parcel may lie outside it. An active district
whose boundary does not hold the centroid but lies within that reach is named too when it is of a tighter kind than
every active district that does hold it (a MUD beside a parcel whose centroid only a river authority holds), since the
parcel may extend into it. Outside every district the line names the nearest within the reach; with none, it is
silent. TCEQ's own terms say the layer "represents only the approximate relative location of property boundaries", and
a district's legal boundary is the one in its creating order or act. A district is an authority over the land, not a
service commitment, and nothing here says it will serve the tract or has capacity to. Nothing is stamped.

THE OTHER DISTRICT LAYER. build_districts.py draws the same districts from the viewer's own service
(iwud/WaterDistricts_PRD) into data/overlays/districts.geojson, simplified to 25 m and kept out of git, for
districts_bulk.py, which stamps parcel.district and its fields into the county stores. That layer is not on a fresh
checkout, so no line can read it at render time. This one is committed, at the source's precision, and keyed by the
registry's district numbers; the kind order above is districts_bulk.py's, and the ETL suite checks that the two agree.
"""
from __future__ import annotations

import functools
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import landoverlay  # noqa: E402
import waterinfra  # noqa: E402
from coastalbarrier import M_PER_DEG, edge_m, reach_m  # noqa: E402  (the same plane distance and parcel reach)

LAYER = "water_districts"
SHOWN = 6
TERMS_QUOTE = "represents only the approximate relative location of property boundaries"
# The kinds in districts_bulk.RANK's order, by the name TCEQ's viewer gives each (waterinfra.type_name): the tightest
# taxing body first, the basin-wide authorities last. A type with no name, or one not listed, comes after them all.
ORDER = ("municipal utility district", "water control and improvement district", "fresh water supply district",
         "municipal management district", "water improvement district", "special utility district",
         "levee improvement district", "drainage district", "irrigation district", "storm water control district",
         "navigation district", "regional district", "soil and water conservation district", "river authority")


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def meta() -> dict:
    return _ov().meta(LAYER) if has_layer() else {}


def _bbox_area(f: dict) -> float:
    b = f.get("bbox") or [0, 0, 0, 0]
    return abs((b[2] - b[0]) * (b[3] - b[1]))


def rank(code) -> int:
    """A type code's place in ORDER (districts_bulk.RANK's order), len(ORDER) for a type without a name in it."""
    name = waterinfra.type_name(_group(str(code or "").strip().upper()))
    return ORDER.index(name) if name in ORDER else len(ORDER)


def _key(p: dict, area: float) -> tuple:
    """The line's order: active first (False sorts first), then rank, then the smaller bounding box."""
    return (not _is_active(p), rank(p.get("TYPE")), area)


def where(lat, lon, gross_acres=None) -> dict | None:
    """{"inside": [district props + edge_m: active first, then in ORDER, then smaller first], "nearest": the nearest
    district within the reach that does not hold the centroid (props + distance_m) or None, "tighter": the nearest of
    those that is active and of a kind before every active district holding the centroid, or None, "reach_m"}; None
    without the layer or coordinates. A district split into several features is listed once."""
    if not has_layer():
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    reach = reach_m(gross_acres)
    dlat = (reach + 50) / M_PER_DEG
    dlon = (reach + 50) / (M_PER_DEG * max(0.2, math.cos(math.radians(lat))))
    inside: dict[str, tuple[tuple, dict]] = {}
    outside: dict[str, tuple[tuple, dict]] = {}
    for f in _ov().near(lat, lon, LAYER, dlat, dlon, whole=False):
        g, p = f["geometry"], dict(f.get("properties") or {})
        key = p.get("DISTRICT_ID") or f"{p.get('NAME')}|{p.get('TYPE')}"
        d = edge_m(lat, lon, g)
        if landoverlay._in_geom(lon, lat, g):
            if key not in inside or d < inside[key][1]["edge_m"]:
                inside[key] = (_key(p, _bbox_area(f)), dict(p, edge_m=round(d, 1)))
        elif d <= reach and (key not in outside or d < outside[key][1]["distance_m"]):
            outside[key] = (_key(p, _bbox_area(f)), dict(p, distance_m=round(d, 1)))
    for k in inside:
        outside.pop(k, None)
    held = sorted(inside.values(), key=lambda t: (t[0], t[1]["edge_m"]))
    near = sorted(outside.values(), key=lambda t: t[1]["distance_m"])
    active = [k[1] for k, _ in held if not k[0]]
    bar = active[0] if active else len(ORDER) + 1
    return {"inside": [p for _, p in held], "nearest": near[0][1] if near else None,
            "tighter": next((p for k, p in near if not k[0] and k[1] < bar), None) if held else None,
            "reach_m": round(reach)}


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


# The Water Districts Database's activity statuses (the registry's meta.activity_status.codes), in running text.
STATUS_WORDS = {"ACTIVE": "active", "INACTIVE": "inactive", "DELETED/DISSOLVED": "deleted or dissolved",
                "MERGED/ANNEXED": "merged or annexed", "PROPOSED": "proposed",
                "UNKNOWN-NO ACTIVITY OR NON-RESPONSIVE": "status unknown to TCEQ: no activity, or non-responsive",
                "CCN CANCELLED": "its CCN cancelled", "NON-PUBLIC": "non-public",
                "UTILITY WATER SYS XFER": "its utility water system transferred", "SB 361": "SB 361"}


def _activity(district_id) -> str | None:
    """The district's activity status as TCEQ's Water Districts Database records it (the registry's), or None."""
    if not district_id:
        return None
    rec = ((waterinfra._districts() or {}).get("districts") or {}).get(str(district_id)) or {}
    return rec.get("activity_status")


def _database_read() -> bool:
    return bool((((waterinfra._districts() or {}).get("meta") or {}).get("activity_status") or {}).get("read"))


def _is_active(p: dict) -> bool:
    """Active as TCEQ's Water Districts Database records it. Where the registry read the database, a district it holds
    no status for is not taken to be active; the map's code A counts only where the database was never read."""
    st = _activity(p.get("DISTRICT_ID"))
    if st:
        return st == "ACTIVE"
    return False if _database_read() else str(p.get("STATUS") or "").strip().upper() == "A"


def _status(p: dict) -> str:
    """The database's status in words; the map's own code only where the database's status is not held."""
    st = _activity(p.get("DISTRICT_ID"))
    if st:
        return STATUS_WORDS.get(st, st.lower())
    c = str(p.get("STATUS") or "").strip().upper()
    return f"no status in TCEQ's district database, the map's code {c}" if c else "no status recorded"


def _group(code: str) -> str:
    tc = (waterinfra._districts().get("meta") or {}).get("type_codes") or {}
    return (tc.get(code) or {}).get("render_group") or code


def _kind(code) -> str:
    """'a municipal utility district', 'an irrigation district', "a district TCEQ's viewer lists as Other", or 'a
    district TCEQ codes GCD' for a code the viewer does not name."""
    code = str(code or "").strip().upper()
    name = waterinfra.type_name(_group(code))
    if not name:
        return f"a district TCEQ codes {code}" if code else "a district with no type on TCEQ's layer"
    if name == "other district":
        return "a district TCEQ's viewer lists as Other"
    return f"{'an' if name[0] in 'aeiou' else 'a'} {name}"


def _district(p: dict) -> str:
    """'Fort Bend County MUD 134 (TCEQ district 1234567, a municipal utility district, active)'."""
    num = f"TCEQ district {p['DISTRICT_ID']}, " if p.get("DISTRICT_ID") else "no district number on TCEQ's layer, "
    return f"{p.get('NAME') or 'an unnamed district'} ({num}{_kind(p.get('TYPE'))}, {_status(p)})"


def describe(w: dict) -> str | None:
    """The water district line's text for a where() result, or None when no district holds or nears the parcel."""
    m = meta()
    tail = (f" (TCEQ's Water Districts layer, read {m.get('retrieved') or 'undated'}, which TCEQ says "
            f"\"{TERMS_QUOTE}\"; each status is the one TCEQ's Water Districts Database records; a district's "
            f"legal boundary is the one in its creating order or act) — a district is an authority over the land, "
            f"not a service commitment: whether it will serve this tract, and with what capacity, is the district's "
            f"to say")
    held = w.get("inside") or []
    if held:
        names = [_district(p) for p in held[:SHOWN]]
        more = f", and {len(held) - SHOWN} more" if len(held) > SHOWN else ""
        e = held[0].get("edge_m")
        reach = w.get("reach_m") or 1000
        edge = (f"; the first's mapped boundary is {_dist(e)} from the centroid, within the parcel's reach "
                f"({_dist(reach)}), so part of the parcel may lie outside it" if e is not None and e <= reach else "")
        t = w.get("tighter")
        within = "also within that reach" if edge else f"within the parcel's reach ({_dist(reach)})"
        beside = (f"; {_district(t)}, whose mapped boundary does not hold the centroid, is {_dist(t['distance_m'])} "
                  f"away, {within}, so the parcel may extend into it" if t else "")
        head = ("water district: the centroid lies inside " if len(held) == 1 else
                f"water districts: the centroid lies inside {len(held)}: ")
        return head + "; ".join(names) + more + edge + beside + tail
    n = w.get("nearest")
    if not n:
        return None
    return (f"water district: no TCEQ water district's mapped boundary holds the centroid; the nearest, "
            f"{_district(n)}, is {_dist(n['distance_m'])} away, within the parcel's reach "
            f"({_dist(w.get('reach_m') or 1000)}), so the parcel may extend into it" + tail)

"""TCEQ's water quality individual permits, active and pending, read at render time from data/water/wq_permits.json
(build_wq_permits.py, from TCEQ's own dataset on the Texas Open Data Portal), for the outfalls line.

TCEQ's outfall map shows a permit only through an outfall, where the permit lets a discharge enter a water body. A
plant whose permit has no outfall on the map is invisible there: one that applies its effluent to land, for one, and
an application not yet granted. This reader names the permits near a parcel that no mapped outfall carries, matched to
the outfall map by TCEQ's own permit number (WQ0010027005 here is outfall permit 10027-005 there), with the kind of
authorization in the dataset's words and whether TCEQ lists it as active or pending. A Phase I municipal separate storm
sewer system permit covers a city's whole stormwater system and its point is nominal, so it is never named as near, and
a point more than a mile outside the county its own record names is never measured from (countyplace.py). A
permit is an authorization: no capacity, no flow and no sewer connection for the parcel is implied, and a pending one
is an application TCEQ has not yet acted on, for a new permit, an amendment or a renewal (the dataset does not say
which). No permittee is named: the store keeps none. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "water", "wq_permits.json")
from pointgrid import grid, within  # noqa: E402

NOT_NEAR = {"MS4 PHI"}          # a whole city's stormwater system at a nominal point
CONFLICT_MI = 1.0               # countyplace.CONFLICT_MI: a point further out than this disagrees with its record


def key(number) -> int | None:
    """TCEQ's permit number as a key, from either spelling: 'WQ0010027005' (the dataset) or '10027-005' (the outfall
    map) → 10027005; None for anything without digits."""
    d = re.sub(r"\D", "", str(number or ""))
    return int(d) if d else None


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    recs = list(d.get("permits") or [])
    placed = [r for r in recs if r.get("lat") is not None and r.get("lon") is not None
              and r.get("off_county_mi") is not None and r["off_county_mi"] <= CONFLICT_MI]
    return d.get("meta") or {}, placed, grid(placed), {key(r["permit"]): r for r in recs}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def permit(number) -> dict | None:
    return _load()[3].get(key(number))


def kind(rec: dict) -> str:
    """'an active public domestic wastewater permit' or 'a pending application for a private domestic wastewater
    permit'; a type the dataset does not describe is given as its code."""
    t = str(rec.get("type") or "").strip()
    words = (meta().get("type_words") or {}).get(t) or (f"type {t}" if t else "untyped")
    if str(rec.get("status") or "").upper() == "PENDING":
        return f"a pending application for {'an' if words[0] in 'aeiou' else 'a'} {words} permit"
    st = str(rec.get("status") or "").lower() or "unlisted-status"
    return f"{'an' if st[0] in 'aeiou' else 'a'} {st} {words} permit"


def unmapped_within(lat, lon, radius_m: float, mapped_keys: set | frozenset) -> list:
    """[(permit record, metres)] for the permits inside the radius whose number no mapped outfall carries, nearest
    first; never a Phase I MS4 permit, whose point is nominal."""
    _m, pts, g, _by = _load()
    if not pts or lat is None or lon is None:
        return []
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    return [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m)
            if pts[i].get("type") not in NOT_NEAR and key(pts[i].get("permit")) not in mapped_keys]


def of_type(lat, lon, radius_m: float, types: set) -> list:
    """[(permit record, metres)] for the placed permits of these types inside the radius, nearest first, mapped or
    not: the general permits line names the feeding operations TCEQ permits individually beside its own."""
    _m, pts, g, _by = _load()
    if not pts or lat is None or lon is None:
        return []
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    return [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m) if pts[i].get("type") in types]


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def clause(lat, lon, radius_m: float, mapped_keys: set | frozenset, more: bool = True) -> str:
    """'; TCEQ's water quality individual permits list (read …) has 3 more permits within 5 mi that no mapped outfall
    carries (2 active, 1 pending application): the nearest, 1.2 km away, is an active public domestic wastewater
    permit (WQ0014535001); the nearest pending application, 3.4 km away, is for … — …', or '' when there is none.
    more=False where no mapped outfall is near, so the count is not "more" than anything."""
    near = unmapped_within(lat, lon, radius_m, mapped_keys)
    if not near:
        return ""
    pend = [(r, d) for r, d in near if str(r.get("status") or "").upper() == "PENDING"]
    act = len(near) - len(pend)
    n = len(near)
    parts = []
    if act:
        parts.append(f"{act} active")
    if pend:
        parts.append(f"{len(pend)} pending application{'s' if len(pend) != 1 else ''}")
    r0, d0 = near[0]
    m = meta()
    s = (f"; TCEQ's water quality individual permits list (read {m.get('retrieved') or 'undated'}) has {n} "
         f"{'more ' if more else ''}permit{'s' if n != 1 else ''} within {radius_m / 1609.344:,.0f} mi that no mapped "
         f"outfall carries ({', '.join(parts)}): the nearest, {_dist(d0)} away, is {kind(r0)} ({r0['permit']})")
    if pend and pend[0][0] is not r0:
        rp, dp = pend[0]
        s += (f"; the nearest pending application, {_dist(dp)} away, is "
              f"{kind(rp).replace('a pending application ', '', 1)} ({rp['permit']})")
    s += " — a permit with no mapped outfall may apply its effluent to land or not yet be granted"
    if pend:
        s += (", and a pending one is an application TCEQ has not yet acted on, for a new permit, an amendment or a "
              "renewal")
    return s

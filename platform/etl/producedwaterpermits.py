"""Pending applications to discharge treated produced water — the `produced_water_permits` site line, read at render time.

    applications   data/water/produced_water_permits.json (build_produced_water_permits.py): the TPDES applications on
                   TCEQ's pending list whose own notice packages describe oil and gas produced water, each with its
                   authorization number, county, the dates of its first and second notices and any public meeting, the
                   discharge route in the package's own words (TCEQ's technical summary where there is one, else the
                   notice), and the site or outfall coordinates the package states
    near           the confirmed applications within 50 mi of the centroid, nearest first, measured to the nearest point
                   the application states; one that states none is counted in its county and never measured from

WHAT IT IS NOT. An application is not a permit and a pending permit is not a discharge; none of it is a volume of water
available to this parcel or to anyone. No applicant or facility name is carried. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pointgrid import MILE_M, distance_m                                  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "produced_water_permits.json")
RADIUS_M = 50 * MILE_M


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def permits() -> dict:
    return _load().get("permits") or {}


def _points(p: dict) -> list:
    """[(lat, lon, whose point it is)]: the site the application form gives, then each outfall of the draft permit."""
    return ([(*p["site"], "its site as the application states it")] if p.get("site") else []) + [
        (o[1], o[2], f"its outfall {o[0]} as TCEQ's draft permit states it") for o in p.get("outfalls") or []]


def _ckey(c) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"(?i)\s+county$", "", str(c or "")).lower())


def nearby(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(authorization number, record, metres to its nearest stated point, whose point that is)] within the radius,
    nearest first."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    out = []
    for k, p in permits().items():
        ds = [(distance_m(la, lo, a, b), what) for a, b, what in _points(p)]
        if ds and min(ds)[0] < radius_m:
            out.append((k, p, *min(ds, key=lambda t: t[0])))
    return sorted(out, key=lambda t: t[2])


def unplaced_in(county) -> list:
    """[(authorization number, record)] in the county whose application states no coordinate."""
    k = _ckey(county)
    return [(n, p) for n, p in sorted(permits().items()) if k and _ckey(p.get("county")) == k and not _points(p)]


def _status(p: dict) -> str:
    """How far it has come, and beside it any public meeting TCEQ has noticed: a meeting is noticed before the second
    notice or after it, so it never stands in place of either."""
    if p.get("second_notice"):
        s = f"technically complete {p['second_notice']}"
    elif p.get("first_notice"):
        s = f"administratively complete {p['first_notice']}, not yet technically complete"
    else:
        s = "listed as pending"
    return s + (f", a public meeting noticed {p['public_meeting']}" if p.get("public_meeting") else "")


# Whose words a stored route is in; a store written before 2026-12-29 does not say, and held the notice's alone.
ROUTE_WORDS = {"technical summary": "TCEQ's technical summary's words", "notice": "the notice's words"}


def clause(lat, lon, county=None) -> str | None:
    if not permits():
        return None
    near = nearby(lat, lon) if lat is not None and lon is not None else []
    cty = re.sub(r"(?i)\s+county$", "", str(county or "").strip())
    loose = unplaced_in(cty) if cty and cty.upper() != "NONE" else []
    if not near and not loose:
        return None
    bits = []
    if near:
        k, p, m, what = near[0]
        bits.append(f"{len(near):,} pending application{'s' if len(near) != 1 else ''} to discharge treated produced water "
                    f"within 50 mi of the centroid; the nearest, {k} in {p['county']} County, is {m / MILE_M:.1f} mi away "
                    f"({what}): {_status(p)}"
                    + (f"; discharge route, in {ROUTE_WORDS[p.get('route_from') or 'notice']}: \"{p['route']}\""
                       if p.get("route") else ""))
        if len(near) > 1:
            bits.append("then " + ", ".join(f"{k2} in {p2['county']} County {m2 / MILE_M:.1f} mi ({_status(p2)})"
                                            for k2, p2, m2, _what in near[1:]))
    if loose:
        bits.append(f"{len(loose):,} more in {cty} County ({', '.join(n for n, _p in loose)}) state no coordinate in their "
                    "application and are counted, not measured from")
    m0 = meta()
    return ("produced-water discharge applications: " + "; ".join(bits)
            + f" (TCEQ pending TPDES applications, page modified {m0.get('page_modified') or 'undated'}, read "
            f"{m0.get('retrieved') or 'undated'}; confirmed from each application's own notice package) — an application is "
            "not a permit and a pending permit is not a discharge; never a volume of water available to this parcel")

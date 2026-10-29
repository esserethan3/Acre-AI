"""Pending applications to discharge treated produced water — the `produced_water_permits` site line, read at render time.

    applications   data/water/produced_water_permits.json (build_produced_water_permits.py): the TPDES applications on
                   TCEQ's pending list whose own notice packages describe oil and gas produced water, each with its
                   authorization number, county, the dates of its first and second notices and any public meeting, the
                   discharge route in the notice's own words, and the site or outfall coordinates the package states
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
from pointgrid import MILE_M, haversine_m                                  # noqa: E402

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
    return ([p["site"]] if p.get("site") else []) + [[o[1], o[2]] for o in p.get("outfalls") or []]


def _ckey(c) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"(?i)\s+county$", "", str(c or "")).lower())


def nearby(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(authorization number, record, metres to its nearest stated point)] within the radius, nearest first."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    out = []
    for k, p in permits().items():
        ds = [haversine_m(la, lo, a, b) for a, b in _points(p)]
        if ds and min(ds) < radius_m:
            out.append((k, p, min(ds)))
    return sorted(out, key=lambda t: t[2])


def unplaced_in(county) -> list:
    """[(authorization number, record)] in the county whose application states no coordinate."""
    k = _ckey(county)
    return [(n, p) for n, p in sorted(permits().items()) if k and _ckey(p.get("county")) == k and not _points(p)]


def _status(p: dict) -> str:
    if p.get("public_meeting"):
        return f"a public meeting noticed {p['public_meeting']}"
    if p.get("second_notice"):
        return f"technically complete {p['second_notice']}"
    if p.get("first_notice"):
        return f"administratively complete {p['first_notice']}, not yet technically complete"
    return "listed as pending"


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
        k, p, m = near[0]
        what = "its site" if p.get("site") else "its nearest outfall"
        bits.append(f"{len(near):,} pending application{'s' if len(near) != 1 else ''} to discharge treated produced water "
                    f"within 50 mi of the centroid; the nearest, {k} in {p['county']} County, is {m / MILE_M:.1f} mi away "
                    f"({what} as the application states it): {_status(p)}"
                    + (f"; discharge route, in the notice's words: \"{p['route']}\"" if p.get("route") else ""))
        if len(near) > 1:
            bits.append("then " + ", ".join(f"{k2} in {p2['county']} County {m2 / MILE_M:.1f} mi ({_status(p2)})"
                                            for k2, p2, m2 in near[1:]))
    if loose:
        bits.append(f"{len(loose):,} more in {cty} County ({', '.join(n for n, _p in loose)}) state no coordinate in their "
                    "application and are counted, not measured from")
    m0 = meta()
    return ("produced-water discharge applications: " + "; ".join(bits)
            + f" (TCEQ pending TPDES applications, page modified {m0.get('page_modified') or 'undated'}, read "
            f"{m0.get('retrieved') or 'undated'}; confirmed from each application's own notice package) — an application is "
            "not a permit and a pending permit is not a discharge; never a volume of water available to this parcel")

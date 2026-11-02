"""A district's own ALLOCATION UNIT under a point, and its DRILLING-PERMIT
register around it — from data/water/district_production_units.json and
data/water/district_drilling_permits.json (build_district_production_units.py),
read at render time.

North Plains GCD publishes its Groundwater Production Units (the tracts its
per-acre production allowance attaches to: Rule 8.3, 1.5 acre-feet per acre
per year per unit, a unit being up to 1,600 acres) and its drilling-permit
register (1950 to date, status and dates, the position expected at
application, no volume) on the map service its public dashboard loads.

Two clauses. On the district line: which unit the centroid falls in, its
acreage and type, and the unit's allowable annual production under the rule
as adopted — the UNIT's ceiling before any management-zone reduction, never
a permit, a metered volume or water available to a new project. On the USGS
groundwater line: how many drilling permits the register places within a
mile, their years and statuses, and the nearest one — what was applied for,
never how much may be pumped.
"""
from __future__ import annotations

import functools
import json
import math
import os
from collections import Counter
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
UNITS = os.path.join(ROOT, "data", "water", "district_production_units.json")
PERMITS = os.path.join(ROOT, "data", "water", "district_drilling_permits.json")
MILE_KM = 1.609344


def _read(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh) or {}


@functools.lru_cache(maxsize=1)
def _units() -> dict:
    return _read(UNITS)


@functools.lru_cache(maxsize=1)
def _permits() -> dict:
    return _read(PERMITS)


def reload() -> None:
    _units.cache_clear()
    _permits.cache_clear()


def _short(district: str) -> str:
    return district.replace("Groundwater Conservation District", "GCD").replace("Underground Water Conservation District", "UWCD").strip()


def _km(lat1, lon1, lat2, lon2) -> float:
    return pointgrid.distance_m(lat1, lon1, lat2, lon2) / 1000.0   # along the GRS80 ellipsoid (round 7, step 62)


def _inside(ring: list, x: float, y: float) -> bool:
    """Even-odd ray cast over one ring ([lon, lat] vertices)."""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _coords(lat, lon):
    if lat is None or lon is None:
        return None
    try:
        return float(lat), float(lon)
    except (TypeError, ValueError):
        return None


def unit_at(lat, lon) -> dict | None:
    """The production unit whose outer ring contains the point (holes are not modelled; the layer's units are simple tracts)."""
    c = _coords(lat, lon)
    d = _units()
    if not c or not d:
        return None
    y, x = c
    for u in d.get("units") or []:
        b = u.get("bbox")
        if not b or x < b[0] or x > b[2] or y < b[1] or y > b[3]:
            continue
        if u.get("rings") and _inside(u["rings"][0], x, y):
            return u
    return None


def rollup(store: dict, district: str, name: str | None) -> dict | None:
    if not name:
        return None
    for r in store.get("rollups") or []:
        if r["district"] == district and r["scope"] == "county" and r["name"] == name:
            return r
    return None


def unit_clause(gcd, lat, lon) -> str:
    """'' unless the parcel's district publishes production units; then the unit under the centroid, or that none is placed there."""
    d = _units()
    if not d or not gcd or not _coords(lat, lon):
        return ""
    districts = d.get("meta", {}).get("districts") or []
    mine = [x for x in districts if x.lower().startswith(str(gcd).lower().replace(" gcd", "").replace(" uwcd", "").split(" groundwater")[0][:12])]
    if not mine:
        return ""
    district = mine[0]
    src = next(iter((d["meta"].get("sources") or {}).values()), {})
    rule = src.get("rule") or {}
    read = d["meta"].get("retrieved") or "an undated read"
    n_units = src.get("service_count") or d["meta"].get("units") or 0
    u = unit_at(lat, lon)
    sh = _short(district)
    if not u:
        return (f"; the public layer of {sh}'s {n_units:,} Groundwater Production Units (read {read}) places no unit at the centroid — "
                "the land is not shown in a unit on the District's public map, which is not a finding about its groundwater")
    acres = u.get("acres") or 0
    rate = rule.get("production_limit_afy_per_acre")
    s = (f"; the centroid falls in one of {sh}'s {n_units:,} Groundwater Production Units (the public layer its map page loads, read {read}): "
         f"a {acres:,.0f}-acre unit the District types '{u.get('type', 'not set')}'")
    if rate and acres:
        s += (f", which at the District's own {rate:g} acre-feet per acre per year (Rule 8.3, as encoded from the rules {rule.get('source_title') or ''}"
              f"{', ' + rule['status'].lower() if rule.get('status') else ''}) is an allowable annual production of {rate * acres:,.0f} acre-feet for the unit as a whole, "
              "before any management-zone reduction (Rule 8.4) — the existing unit's ceiling under the rule, not a permit, not a metered or reported volume, and never water available to a new project")
    r = rollup(d, district, u.get("county")) if u.get("county") else None
    if r:
        top = ", ".join(f"{n:,} {t.lower()}" for t, n in list(r["by_type"].items())[:3])
        s += f"; {r['name']} County holds {r['units']:,} units over {r['acres']:,.0f} acres ({top})"
    return s


def permits_within(lat, lon, radius_km: float = MILE_KM) -> list[tuple[float, dict]]:
    c = _coords(lat, lon)
    d = _permits()
    if not c or not d:
        return []
    y, x = c
    box = radius_km / 100.0
    out = []
    for p in d.get("permits") or []:
        if p.get("lat") is None or abs(p["lat"] - y) > box or abs(p["lon"] - x) > box:
            continue
        km = _km(y, x, p["lat"], p["lon"])
        if km <= radius_km:
            out.append((km, p))
    out.sort(key=lambda t: t[0])
    return out


def permit_clause(lat, lon) -> str:
    """'' where no drilling permit is registered within a mile."""
    near = permits_within(lat, lon)
    if not near:
        return ""
    d = _permits()
    read = d.get("meta", {}).get("retrieved") or "an undated read"
    km, p = near[0]
    rows = [x for _, x in near]
    sh = _short(p["district"])
    years = [x["application_year"] for x in rows if x.get("application_year")]
    statuses = Counter(x.get("status") or "not set" for x in rows)
    st = ", ".join(f"{n} {s.lower()}" for s, n in statuses.most_common(3))
    s = (f"; {sh}'s drilling-permit register (the public layer its map page loads, read {read}) places {len(rows)} {'permit' if len(rows) == 1 else 'permits'} within 1 mi"
         + (f", applied for {min(years)}–{max(years)}" if years and min(years) != max(years) else f", applied for in {years[0]}" if years else "")
         + f" — {st} — nearest {km * 0.621371:.2f} mi away ("
         + (f"applied for in {p['application_year']}, " if p.get("application_year") else "") + f"{(p.get('status') or 'not set').lower()}"
         + (f", approved {p['approval_year']}" if p.get("approval_year") else "") + ")")
    r = rollup(d, p["district"], p.get("county")) if p.get("county") else None
    if r and r["permits"] >= 10:
        s += f"; {r['name']} County's register holds {r['permits']:,} permits, {r['first_year']}–{r['last_year']}, {r['since_2020']:,} of them since 2020"
    s += "; a drilling permit says a well was applied for at an expected position, never how much it may pump — the register carries no volume"
    return s

"""The nearest well in a district's own groundwater-quality monitoring
network, and what the District's last sample there found — from
data/water/district_water_quality.json (build_district_water_quality.py),
read at render time from a centroid on the USGS groundwater line.

Panhandle GCD samples 305 wells on a two-year cycle for nitrate, fluoride,
chloride, iron, sulfate and total dissolved solids and publishes the rounds
on its Public Map service. Where a parcel sits within 10 km of one, the line
names the well by state well number, its aquifer and distance, the latest
round's six values, the District's own quality word for the current round,
and the county × aquifer median over the District's wells.

The layer states no unit; mg/L is implied and the line says so. A printed 0
may be a non-detect and is shown as printed. One sample per well per round —
not the water under this parcel, not a drinking-water finding (no standard
is applied here), never a supply.

Evergreen UWCD prints its laboratory samples in its annual reports under the
District's own well ids (2022, 2023 and 2024 tables); only the 2024 table
positions its wells. A positioned sample within 10 km is rendered as the
sample it is — the six constituents above where measured, a value below the
laboratory's reporting limit said to be below it, pH and conductivity, the
rest counted — with the county or aquifer roll-up over the District's
samples. Where no positioned sample is within reach and the parcel's
district (parcel.gcd) is Evergreen, the county's roll-up over the District's
samples is rendered on its own, said to be unpositioned.
"""
from __future__ import annotations

import functools
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_water_quality.json")
RADIUS_KM = 10.0
ORDER = (("tds_mg_l", "TDS"), ("chloride_mg_l", "chloride"), ("sulfate_mg_l", "sulfate"), ("nitrate_mg_l", "nitrate"), ("fluoride_mg_l", "fluoride"), ("iron_mg_l", "iron"))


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


def _km(lat1, lon1, lat2, lon2) -> float:
    return pointgrid.distance_m(lat1, lon1, lat2, lon2) / 1000.0   # along the GRS80 ellipsoid (round 7, step 62)


def nearest(lat, lon, radius_km: float = RADIUS_KM) -> dict | None:
    """The nearest well with at least one sampled round within the radius."""
    d = _load()
    if not d or lat is None or lon is None:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    best = None
    for w in d.get("wells") or []:
        if w.get("lat") is None or w.get("lon") is None or abs(w["lat"] - lat) > 0.12 or abs(w["lon"] - lon) > 0.12 or not w.get("rounds"):
            continue
        km = _km(lat, lon, w["lat"], w["lon"])
        if km <= radius_km and (best is None or km < best[0]):
            best = (km, w)
    if not best:
        return None
    km, w = best
    latest = sorted(w["rounds"])[-1]
    return {"km": round(km, 2), "well": w, "round": latest, "values": w["rounds"][latest], "rounds": len(w["rounds"])}


def rollup(district: str, scope: str, name: str) -> dict | None:
    for r in _load().get("rollups") or []:
        if r["district"] == district and r["scope"] == scope and str(r["name"]).lower() == str(name).lower():
            return r
    return None


def _v(x: float) -> str:
    return f"{x:,.0f}" if x >= 10 else f"{x:g}"


def _short(dist: str) -> str:
    return "Panhandle GCD" if dist.startswith("Panhandle") else "Evergreen UWCD" if dist.startswith("Evergreen") else dist


def _cname(k: str) -> str:
    return k.split("_below_")[0].rsplit("_mg_l", 1)[0].rsplit("_su", 1)[0].rsplit("_umhos_cm", 1)[0]


WORDS = {"tds": "TDS", "ph": "pH", "calcium_hardness": "calcium hardness"}


def _sample_rollup_words(r: dict) -> str:
    where = f"{r['name']} County" if r["scope"] == "county" else f"the {r['name']}"
    out = (f"across the District's {r['samples']} samples in {where} {r['years'][0]}–{r['years'][1]} the median TDS is {r['median_tds_mg_l']:,.0f} mg/L, "
           f"{r['samples_tds_over_1000']} of {r['samples_with_tds']} above 1,000")
    if r.get("median_nitrate_mg_l") is not None:
        out += f", median nitrate {r['median_nitrate_mg_l']:g} mg/L where it was measured ({r['samples_nitrate_below_the_limit']} below the limit)"
    return out


def _sample_clause(n: dict) -> str:
    """A district whose rows are dated laboratory samples (Evergreen): the nearest positioned sample as the table prints it."""
    w, vals, rk = n["well"], n["values"], n["round"]
    dist = w["district"]
    mi = n["km"] * 0.621371
    date = (w.get("sample_dates") or {}).get(rk)
    when = f"on {date}" if date else f"in {rk} (the table prints no sample date)"
    aq = w.get("aquifer")
    found = [f"{name} {_v(vals[k])}" for k, name in ORDER if vals.get(k) is not None]
    below: dict[float, list[str]] = {}
    for k, name in ORDER:
        lim = vals.get(k.replace("_mg_l", "_below_mg_l"))
        if lim is not None:
            below.setdefault(lim, []).append(name)
    parts = []
    if found:
        parts.append(", ".join(found) + " mg/L")
    for lim, names in sorted(below.items(), reverse=True):
        parts.append(f"{' and '.join(names)} below the laboratory's reporting limit of {lim:g} mg/L")
    if vals.get("ph_su") is not None:
        parts.append(f"pH {vals['ph_su']:g}")
    if vals.get("conductivity_umhos_cm") is not None:
        parts.append(f"conductivity {vals['conductivity_umhos_cm']:,.0f} µmhos/cm")
    shown = {_cname(k) for k, _ in ORDER} | {"ph", "conductivity"}
    others = sorted({_cname(k) for k in vals} - shown)
    out = (f"; {_short(dist)}'s own water-quality sample at its well {w.get('district_id') or w.get('state_well_number') or '(unnumbered)'}"
           f"{' (' + aq + ')' if aq else ''}, {mi:.1f} mi away, taken {when}: " + "; ".join(parts)
           + (f"; {len(others)} more constituents on the row ({', '.join(WORDS.get(x, x.replace('_', ' ')) for x in others)})" if others else "")
           + " — as the District's annual report prints them (a printed 0 may be a non-detect)")
    r = rollup(dist, "county", w["county"]) if w.get("county") else None
    if not (r and (r.get("samples") or 0) >= 3):
        r = rollup(dist, "aquifer", aq) if aq else None
    if r and (r.get("samples") or 0) >= 3 and r.get("median_tds_mg_l") is not None:
        out += "; " + _sample_rollup_words(r)
    out += (f" (district reports read {meta().get('retrieved')}). One laboratory sample at the District's well on the day the table names — "
            "not the water under this parcel, not a drinking-water finding (no standard is applied here), and never a supply")
    return out


def county_clause(gcd, county) -> str:
    """Where no positioned sample is within reach: the District's county-wide sampling, for a parcel the designations pass
    placed in that district (parcel.gcd) — the 2022 and 2023 tables print no positions, so their samples reach a parcel
    only this way. A district whose roll-ups are by two-year round (Panhandle) has no such clause."""
    if not gcd or not county:
        return ""
    # each district of a two-district stamp, "Edwards Aquifer Authority / Evergreen UWCD", in turn: the stamp's first
    # word alone reached only the first district (2026-12-20)
    gs = [p.strip().upper() for p in str(gcd).split(" / ") if p.strip()]
    c = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    for dist in meta().get("districts") or []:
        if not any(g.startswith(dist.split()[0].upper()) for g in gs):
            continue
        r = rollup(dist, "county", c)
        if not r or (r.get("samples") or 0) < 2 or r.get("median_tds_mg_l") is None:
            continue
        return (f"; {_short(dist)}'s own water-quality sampling in {r['name']} County — {r['samples']} laboratory samples at {r['wells']} of its wells "
                f"{r['years'][0]}–{r['years'][1]}, from the tables in its annual reports, none positioned within {RADIUS_KM * 0.621371:.0f} mi of this parcel: "
                + _sample_rollup_words(r).replace(f"across the District's {r['samples']} samples in {r['name']} County {r['years'][0]}–{r['years'][1]} the median TDS is", "median TDS")
                + f" (district reports read {meta().get('retrieved')}). The District's samples at its own wells across the county — "
                  "not the water under this parcel, not a drinking-water finding (no standard is applied here), and never a supply")
    return ""


def clause(lat, lon, gcd=None, county=None) -> str:
    n = nearest(lat, lon)
    if not n:
        return county_clause(gcd, county)
    w, vals = n["well"], n["values"]
    if w.get("sample_dates") is not None:
        return _sample_clause(n)
    dist = w["district"]
    short = _short(dist)
    mi = n["km"] * 0.621371
    found = ", ".join(f"{name} {_v(vals[k])}" for k, name in ORDER if vals.get(k) is not None)
    out = (f"; {short}'s own water-quality monitoring well {w.get('state_well_number') or '(unnumbered)'}"
           f"{' (' + w['aquifer'] + ')' if w.get('aquifer') else ''}, {mi:.1f} mi away, sampled by the District in its {n['round'].replace('-', '–')} round: "
           f"{found} mg/L (the unit the layer implies and does not state; a printed 0 may be a non-detect)")
    g = w.get("gwqi_2025_2026")
    if g:
        out += f"; the District's own quality word for that well in 2025–2026 is '{g}'"
    r = rollup(dist, "county", w.get("county")) if w.get("county") else None
    if r and r["wells_sampled_2025_2026"] >= 3 and r.get("median_tds_mg_l_2025_2026") is not None:
        out += (f"; across the {r['wells_sampled_2025_2026']} of the District's {r['wells']} {r['name']} County wells sampled in 2025–2026 the median TDS is "
                f"{r['median_tds_mg_l_2025_2026']:,.0f} mg/L, {r['wells_tds_over_1000_2025_2026']} above 1,000")
        if r.get("median_nitrate_mg_l_2025_2026") is not None:
            out += f", median nitrate {r['median_nitrate_mg_l_2025_2026']:g} mg/L, {r['wells_nitrate_over_10_2025_2026']} above 10"
    out += (f" (district network read {meta().get('retrieved')}). One sample per well per two-year round at the District's well — "
            "not the water under this parcel, not a drinking-water finding, and never a supply")
    return out

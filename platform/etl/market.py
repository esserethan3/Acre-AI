"""Housing-market context read at render time: the Census Bureau's ACS
2020–2024 5-year estimates for the parcel's census tract
(data/market/acs5_2024_tx.json.gz, build_acs_housing.py) and FHFA's annual
house price index for the tract or county (data/market/fhfa_hpi_tx.json.gz,
build_fhfa_hpi.py).

Both are AREA figures. An ACS estimate is a five-year sample estimate with a
90% margin of error; the Summary File's annotation codes (not computable,
open-ended, not available) are said in words and never become numbers, and an
estimate whose coefficient of variation passes 30% is marked low reliability.
FHFA's index is cumulative appreciation of conforming single-family homes in
the area — changes between years within one series are the content, and it is
never a value for this parcel, land or a commercial building. Neither feeds a
score or the price card.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ACS_PATH = os.path.join(ROOT, "data", "market", "acs5_2024_tx.json.gz")
HPI_PATH = os.path.join(ROOT, "data", "market", "fhfa_hpi_tx.json.gz")
Z90 = 1.645
LOW_RELIABILITY_CV = 0.30


@functools.lru_cache(maxsize=1)
def _acs() -> dict | None:
    if not os.path.exists(ACS_PATH):
        return None
    with gzip.open(ACS_PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def _hpi() -> dict | None:
    if not os.path.exists(HPI_PATH):
        return None
    with gzip.open(HPI_PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    return d


def reload() -> None:
    _acs.cache_clear()
    _hpi.cache_clear()
    _county_names.cache_clear()


COUNTIES_PATH = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


@functools.lru_cache(maxsize=1)
def _county_names() -> dict:
    """county name (lower case) -> 5-digit FIPS, from the tracked county boundaries; {} without them."""
    try:
        with open(COUNTIES_PATH, encoding="utf-8") as fh:
            return {str(f["properties"]["name"]).lower(): str(f["properties"]["fips"]).zfill(5) for f in json.load(fh)["features"]}
    except (OSError, ValueError, KeyError):
        return {}


def _county_fips(name) -> str | None:
    return _county_names().get(str(name or "").strip().lower())


# ---------------------------------------------------------------- ACS

def _ok(v) -> bool:
    return isinstance(v, (int, float)) and v >= 0


def _cell(row: dict, key: str, money: bool = False, unit: str = "") -> str | None:
    """'$412,300 ±$38,100' / '$2,000,000 or more' / 'not computable (…)' — None when the cell is absent."""
    c = row.get(key)
    if not c:
        return None
    e, m = c[0], c[1]
    ann = (_acs() or {}).get("meta", {}).get("annotations", {})
    jam = (_acs() or {}).get("meta", {}).get("jam_values", {}).get(key, {})
    if e is None or (isinstance(e, (int, float)) and e < 0):
        return f"not published: {ann.get(str(e), 'no estimate')}"
    if str(e) in jam:
        return jam[str(e)]
    if m == -333333333:
        return f"open-ended (the median lies in the table's top or bottom interval; code {e})"
    f = (lambda v: f"${v:,.0f}") if money else (lambda v: f"{v:,.0f}")
    s = f(e)
    if _ok(m):
        s += f" ±{f(m)}{unit}"
        if e and (m / Z90) / e > LOW_RELIABILITY_CV:
            s += " (low reliability)"
    else:
        s += unit + (" (margin not computable)" if m is not None and m < 0 else "")
    return s


def _rate(num, parts: list) -> tuple[float, float] | None:
    """Proportion num/sum(parts) and its approximate 90% MOE (Census formula for derived proportions); None if any input is annotated."""
    cells = [num] + parts
    if any(not c or not _ok(c[0]) or not _ok(c[1]) for c in cells):
        return None
    den = sum(c[0] for c in parts)
    if den <= 0:
        return None
    p = num[0] / den
    moe_den = math.sqrt(sum(c[1] ** 2 for c in parts))
    rad = num[1] ** 2 - (p ** 2) * (moe_den ** 2)
    if rad < 0:
        rad = num[1] ** 2 + (p ** 2) * (moe_den ** 2)
    return p, math.sqrt(rad) / den


def acs_for(tract, county) -> dict | None:
    d = _acs()
    if d is None:
        return None
    t = str(tract).strip().zfill(11) if tract else ""
    if t and t in (d.get("tracts") or {}):
        return {"level": "tract", "geoid": t, "row": d["tracts"][t]}
    c = _county_fips(county)
    if c and c in (d.get("counties") or {}):
        return {"level": "county", "geoid": c, "row": d["counties"][c], "tract": t or None}
    return None


def acs_clause(tract, county) -> str | None:
    hit = acs_for(tract, county)
    if hit is None:
        return None
    r = hit["row"]
    where = (f"census tract {hit['geoid']}" if hit["level"] == "tract"
             else f"{county} County ({'tract ' + hit['tract'] + ' not in the file' if hit.get('tract') else 'the parcel carries no census tract'}; county figures)")
    bits = []
    v = _cell(r, "B25077_001", money=True)
    if v:
        bits.append(f"median home value {v} (owner-occupied)")
    v = _cell(r, "B25064_001", money=True, unit=" a month")
    if v:
        bits.append(f"median gross rent {v}")
    occ, own = r.get("B25003_001"), r.get("B25003_002")
    if occ and _ok(occ[0]) and occ[0] > 0 and own and _ok(own[0]):
        bits.append(f"{occ[0]:,.0f} occupied homes, {100 * own[0] / occ[0]:.0f}% owner-occupied")
    hv = _rate(r.get("B25004_004"), [r.get("B25003_002"), r.get("B25004_004"), r.get("B25004_005")]) if r.get("B25004_004") else None
    rv = _rate(r.get("B25004_002"), [r.get("B25003_003"), r.get("B25004_002"), r.get("B25004_003")]) if r.get("B25004_002") else None
    vac = []
    for label, x in (("homeowner vacancy", hv), ("rental vacancy", rv)):
        if not x:
            continue
        if x[1] > 0.20:                     # a margin wider than ±20 points says nothing about the rate
            vac.append(f"{label} not reliable at this sample size (±{100 * x[1]:.0f} pts)")
        else:
            vac.append(f"{label} {100 * x[0]:.1f}% ±{100 * x[1]:.1f} pts")
    if vac:
        bits.append(", ".join(vac))
    elif r.get("B25004_001"):
        bits.append("vacancy rates not computable from the published cells")
    v = _cell(r, "B25035_001")
    if v:
        bits.append(f"median year built {v.replace(',', '') if v[:1].isdigit() else v}")
    v = _cell(r, "B19013_001", money=True)
    if v:
        bits.append(f"median household income {v}")
    if not bits:
        return None
    return (f"ACS 2020–2024 5-year, {where}: " + " · ".join(bits)
            + " — Census sample estimates with 90% margins, a five-year period rather than today's market, for the whole area; "
              "not this parcel's value or rent")


# ---------------------------------------------------------------- FHFA HPI

def _series(rows: list) -> dict:
    return {int(y): v for y, v, _ in rows if v is not None}


def hpi_for(tract, county) -> dict | None:
    d = _hpi()
    if d is None:
        return None
    last_year = (d.get("meta") or {}).get("counts", {}).get("tract_years", [None, None])[1]
    t = str(tract).strip().zfill(11) if tract else ""
    tr = (d.get("tracts") or {}).get(t) if t else None
    ts = _series(tr) if tr else {}
    c = _county_fips(county)
    cs = _series(d["counties"][c]["rows"]) if c and c in (d.get("counties") or {}) else {}
    return {"tract": t or None, "tract_series": ts, "county": c, "county_name": county, "county_series": cs, "last_year": last_year}


def _chg(s: dict, y0: int, y1: int) -> float | None:
    return (s[y1] / s[y0] - 1) * 100 if y0 in s and y1 in s and s[y0] else None


def _describe(s: dict) -> str | None:
    if not s:
        return None
    y = max(s)
    bits = []
    for span in (1, 5, 10):
        c = _chg(s, y - span, y)
        if c is not None:
            bits.append(f"{c:+.1f}% over {y - span}–{y}" if span > 1 else f"{c:+.1f}% in {y}")
    return ", ".join(bits) if bits else f"one year of index only ({y})"


def hpi_clause(tract, county) -> str | None:
    h = hpi_for(tract, county)
    if h is None:
        return None
    ts, cs, last = h["tract_series"], h["county_series"], h["last_year"]
    parts = []
    if ts:
        parts.append(f"tract {h['tract']}: {_describe(ts)}" + (f" (the tract series ends {max(ts)})" if last and max(ts) < last else ""))
    elif h["tract"]:
        parts.append(f"no FHFA index for tract {h['tract']}")
    if cs and (not ts or (last and max(ts) < last)):
        parts.append(f"{h['county_name']} County: {_describe(cs)}")
    elif not cs and not ts:
        parts.append(f"no FHFA county index for {h['county_name']}" if h["county_name"] else "the parcel names no county, so no county index was read")
    if not parts:
        return None
    return ("FHFA house price index (annual, all-transactions, developmental, not seasonally adjusted) — " + "; ".join(parts)
            + " — appreciation of conforming single-family homes in the area (repeat sales and refinance appraisals), "
              "an area index and never a value for this parcel, land or a commercial building")


def housing_clause(tract, county) -> str | None:
    parts = [x for x in (acs_clause(tract, county), hpi_clause(tract, county)) if x]
    return " · ".join(parts) or None


def summary(tract, county) -> dict:
    out: dict = {"acs": None, "hpi": None}
    hit = acs_for(tract, county)
    if hit:
        r = hit["row"]
        mv, rent = r.get("B25077_001") or [None, None], r.get("B25064_001") or [None, None]
        out["acs"] = {"level": hit["level"], "geoid": hit["geoid"],
                      "median_value": mv[0] if _ok(mv[0]) else None, "median_value_moe": mv[1] if _ok(mv[1]) else None,
                      "median_rent": rent[0] if _ok(rent[0]) else None, "median_rent_moe": rent[1] if _ok(rent[1]) else None,
                      "top_coded_value": mv[0] == 2000001}
    h = hpi_for(tract, county)
    if h:
        s, lvl = (h["tract_series"], "tract") if h["tract_series"] else (h["county_series"], "county")
        if s:
            y = max(s)
            out["hpi"] = {"level": lvl, "year": y, "chg_1y": _chg(s, y - 1, y), "chg_5y": _chg(s, y - 5, y)}
    return out

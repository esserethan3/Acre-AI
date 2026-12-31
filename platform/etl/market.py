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

import packedrows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ACS_PATH = os.path.join(ROOT, "data", "market", "acs5_2024_tx.json.gz")
HPI_PATH = os.path.join(ROOT, "data", "market", "fhfa_hpi_tx.json.gz")
FMR_PATH = os.path.join(ROOT, "data", "market", "hud_fmr_tx.json.gz")
AG_PATH = os.path.join(ROOT, "data", "market", "ag_county_tx.json.gz")
ZCTA_EDGE_M = 250.0
Z90 = 1.645
LOW_RELIABILITY_CV = 0.30


@functools.lru_cache(maxsize=1)
def _acs() -> dict | None:
    if not os.path.exists(ACS_PATH):
        return None
    return packedrows.load(ACS_PATH, "tracts")


@functools.lru_cache(maxsize=1)
def _hpi() -> dict | None:
    if not os.path.exists(HPI_PATH):
        return None
    return packedrows.load(HPI_PATH, "tracts")


@functools.lru_cache(maxsize=1)
def _fmr() -> dict | None:
    if not os.path.exists(FMR_PATH):
        return None
    return packedrows.load(FMR_PATH, "safmr", {"zcta": {"corners": packedrows.boxed}})


@functools.lru_cache(maxsize=1)
def _ag() -> dict | None:
    if not os.path.exists(AG_PATH):
        return None
    with gzip.open(AG_PATH, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _acs.cache_clear()
    _hpi.cache_clear()
    _fmr.cache_clear()
    _ag.cache_clear()
    _county_names.cache_clear()


COUNTIES_PATH = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


@functools.lru_cache(maxsize=1)
def _county_names() -> dict:
    """county name (lower case) -> 5-digit FIPS, from the tracked county boundaries; {} without them."""
    try:
        return {str(p["name"]).lower(): str(p["fips"]).zfill(5) for p in packedrows.properties(COUNTIES_PATH)}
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


def housing_units(tract) -> tuple[float, float] | None:
    """(estimate, 90% margin) of the tract's housing units, occupied plus vacant (B25003_001 + B25004_001), from the
    2020-2024 ACS; the margin is the Census Bureau's approximation for a sum, an annotated margin counting as none.
    None without the store, the tract, or a published estimate for both."""
    d = _acs()
    t = str(tract or "").strip()
    row = ((d or {}).get("tracts") or {}).get(t) if len(t) == 11 else None
    if not row:
        return None
    occ, vac = row.get("B25003_001"), row.get("B25004_001")
    if not occ or not vac or not _ok(occ[0]) or not _ok(vac[0]):
        return None
    moe = math.sqrt(sum((c[1] if _ok(c[1]) else 0) ** 2 for c in (occ, vac)))
    return float(occ[0] + vac[0]), moe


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


def home_value(tract) -> float | None:
    """What the owner-occupied homes of a census tract are worth, at the median, in dollars; None without a published
    figure for the tract itself, and for one whose margin makes it no more than a guess."""
    hit = acs_for(tract, None) if tract else None
    value, margin = (hit["row"].get("B25077_001") or (0, 0))[:2] if hit else (0, 0)
    if not _ok(value) or not value or (_ok(margin) and float(margin or 0) / Z90 / value > LOW_RELIABILITY_CV):
        return None
    return float(value)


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


# ---------------------------------------------------------------- HUD FMR / SAFMR

BEDROOMS = ("studio", "1BR", "2BR", "3BR", "4BR")


def _zcta_at(lat, lon) -> dict | None:
    """{"zcta", "near_edge"} for the HUD ZCTA polygon under the centroid; {"zcta": None} when it is in none; None when not evaluated."""
    from programgeo import _edge_m, _inside
    d = _fmr()
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if d is None or not (math.isfinite(la) and math.isfinite(lo)):
        return None
    pad = ZCTA_EDGE_M / 111_000.0 * 2
    hit, near = None, False
    zs = d.get("zcta") or []
    for z in (zs[i] for i in packedrows.touching(zs, lo - pad, la - pad, lo + pad, la + pad)):
        if hit is None and _inside(lo, la, z["rings"]):
            hit = z
        if not near and _edge_m(lo, la, z["rings"]) <= ZCTA_EDGE_M:
            near = True
    return {"zcta": hit["zcta"] if hit else None, "near_edge": near}


def fmr_for(county, lat=None, lon=None) -> dict | None:
    d = _fmr()
    if d is None:
        return None
    c = _county_fips(county)
    row = (d.get("counties") or {}).get(c) if c else None
    if row is None:
        return None
    out = {"fips": c, "code": row["code"], "area": row["area"], "rents": row["rents"], "fy": (d.get("meta") or {}).get("fiscal_year"),
           "zcta": None, "safmr": None, "zcta_near_edge": False, "zcta_evaluated": False}
    z = _zcta_at(lat, lon)
    if z is not None:
        out["zcta_evaluated"] = True
        out["zcta"], out["zcta_near_edge"] = z["zcta"], z["near_edge"]
        if z["zcta"]:
            out["safmr"] = ((d.get("safmr") or {}).get(z["zcta"]) or {}).get(row["code"])
    return out


def _rents(r: list) -> str:
    return ", ".join(f"{b} ${v:,.0f}" for b, v in zip(BEDROOMS, r))


def fmr_clause(county, lat=None, lon=None) -> str | None:
    f = fmr_for(county, lat, lon)
    if f is None:
        return None
    fy = f["fy"] or "fiscal year unconfirmed"
    bits = [f"HUD {fy} Fair Market Rents, {f['area']}: {_rents(f['rents'])} a month"]
    if f["code"].startswith("METRO"):
        if not f["zcta_evaluated"]:
            bits.append("Small Area FMR not evaluated (no centroid)")
        elif f["zcta"] is None:
            bits.append("Small Area FMR not evaluated (the centroid is in no ZIP Code Tabulation Area HUD maps)")
        elif f["safmr"]:
            bits.append(f"Small Area FMR for ZIP {f['zcta']}: {_rents(f['safmr'])}"
                        + (f" (the centroid is within {ZCTA_EDGE_M:.0f} m of the ZIP area's edge — confirm the ZIP)" if f["zcta_near_edge"] else ""))
        else:
            bits.append(f"HUD publishes no Small Area FMR for ZIP {f['zcta']} in this FMR area")
    return ("; ".join(bits) + " — HUD payment standards (gross rent with utilities, set near the 40th percentile of recent movers' rents) "
            "for vouchers and other programs, not a market rent or this parcel's achievable rent; where a Small Area FMR is mandatory is "
            "HUD's designation, not read here")


def housing_clause(tract, county, lat=None, lon=None) -> str | None:
    parts = [x for x in (acs_clause(tract, county), hpi_clause(tract, county), fmr_clause(county, lat, lon)) if x]
    return " · ".join(parts) or None


# ---------------------------------------------------------------- NASS agriculture by county

CDL_GROUPS = {range(121, 125): "developed", range(141, 144): "forest", range(190, 196): "wetlands"}


def _cdl_group(code: int, name: str) -> str:
    for rng, label in CDL_GROUPS.items():
        if code in rng:
            return label
    return name.lower()


def ag_for(county) -> dict | None:
    d = _ag()
    if d is None:
        return None
    c = _county_fips(county)
    row = (d.get("counties") or {}).get(c) if c else None
    return {"fips": c, **row} if row else None


def _num(cell):
    return cell[0] if cell and isinstance(cell[0], (int, float)) else None


def _say(cell, money: bool = False, unit: str = "") -> str | None:
    if not cell:
        return None
    v = cell[0]
    if isinstance(v, (int, float)):
        if money and v >= 1e6:
            return f"${v / 1e6:,.1f}M{unit}"
        return (f"${v:,.0f}" if money else f"{v:,.0f}") + unit
    codes = ((_ag() or {}).get("meta") or {}).get("codes") or {}
    return f"not published {v} ({codes.get(v, 'NASS code')})" if v else None


def ag_clause(county) -> str | None:
    a = ag_for(county)
    if a is None:
        return None
    c22 = (a.get("census") or {}).get("2022") or {}
    c17 = (a.get("census") or {}).get("2017") or {}
    bits = []
    farms, acres = _say(c22.get("farms")), _say(c22.get("acres"), unit=" acres")
    if farms:
        size = ", ".join(x for x in (_say(c22.get("avg_size"), unit=" average"), _say(c22.get("median_size"), unit=" median")) if x)
        pct = _num(c22.get("pct_land"))
        bits.append(f"{farms} farms on {acres or 'an unpublished acreage'}" + (f" ({size} acres)" if size else "")
                    + (f", {pct:.0f}% of the county's land" if pct is not None else ""))
    v22, v17 = _num(c22.get("value_acre")), _num(c17.get("value_acre"))
    if v22 is not None:
        s = f"average value of land and buildings ${v22:,.0f} per acre as operators reported it"
        if v17:
            s += f" (2017 census: ${v17:,.0f}; {100 * (v22 / v17 - 1):+.0f}% nominal)"
        bits.append(s)
    elif c22.get("value_acre"):
        bits.append(f"average value of land and buildings per acre {_say(c22.get('value_acre'))}")
    sales = _num(c22.get("sales"))
    if c22.get("sales"):
        cs, an = _num(c22.get("crop_sales")), _num(c22.get("animal_sales"))
        mix = f" (crops {100 * cs / sales:.0f}%, livestock and products {100 * an / sales:.0f}%)" if sales and cs is not None and an is not None else ""
        bits.append(f"products sold {_say(c22.get('sales'), money=True)}{mix}")
    if _num(c22.get("irrigated")) is not None:
        bits.append(_say(c22.get("irrigated"), unit=" irrigated acres"))
    elif c22.get("irrigated"):
        bits.append(f"irrigated acres {_say(c22.get('irrigated'))}")
    cdl = a.get("cdl") or {}
    classes = [r for r in cdl.get("classes") or [] if r[0] != 0]
    total = sum(r[2] for r in classes)
    if total > 0:
        grouped: dict = {}
        for code, name, ac in classes:
            g = _cdl_group(code, name)
            grouped[g] = grouped.get(g, 0.0) + ac
        top = sorted(grouped.items(), key=lambda kv: -kv[1])[:5]
        bits.append(f"Cropland Data Layer {cdl.get('year')} county cover: " + ", ".join(f"{n} {100 * v / total:.0f}%" for n, v in top))
    if not bits:
        return None
    return (f"{a.get('name') or county} County agriculture (USDA NASS Census of Agriculture 2022): " + " · ".join(bits)
            + " — county statistics: the land-and-buildings figure is operators' reported value averaged over every farm, never an appraisal "
              "or comparable for this parcel; the CDL is a 30 m satellite classification, not a field survey; not used in the price card or scores")


def summary(tract, county, lat=None, lon=None) -> dict:
    out = _summary_acs_hpi(tract, county)
    f = fmr_for(county, lat, lon)
    if f:
        out["fmr"] = {"fy": f["fy"], "area": f["area"], "two_br": f["rents"][2], "zcta": f["zcta"],
                      "safmr_two_br": f["safmr"][2] if f["safmr"] else None}
    a = ag_for(county)
    if a:
        c22 = (a.get("census") or {}).get("2022") or {}
        out["agriculture"] = {"county": a.get("name"), "farms": _num(c22.get("farms")), "value_acre": _num(c22.get("value_acre")),
                              "value_acre_code": None if _num(c22.get("value_acre")) is not None else (c22.get("value_acre") or [None])[0],
                              "cdl_year": (a.get("cdl") or {}).get("year")}
    return out


def _summary_acs_hpi(tract, county) -> dict:
    out: dict = {"acs": None, "hpi": None, "fmr": None, "agriculture": None}
    hit = acs_for(tract, county)
    if hit:
        r = hit["row"]
        mv, rent = r.get("B25077_001") or [None, None], r.get("B25064_001") or [None, None]
        jam = (_acs() or {}).get("meta", {}).get("jam_values", {})
        out["acs"] = {"level": hit["level"], "geoid": hit["geoid"],
                      "median_value": mv[0] if _ok(mv[0]) else None, "median_value_moe": mv[1] if _ok(mv[1]) else None,
                      "median_rent": rent[0] if _ok(rent[0]) else None, "median_rent_moe": rent[1] if _ok(rent[1]) else None,
                      "top_coded_value": mv[0] == 2000001,
                      # the Census's own words where it codes a median at the top or bottom of its table, a figure
                      # that is a code and not dollars: $2,000,001 is "$2,000,000 or more" (2026-12-19)
                      "value_coded": (jam.get("B25077_001") or {}).get(str(mv[0])),
                      "rent_coded": (jam.get("B25064_001") or {}).get(str(rent[0]))}
    h = hpi_for(tract, county)
    if h:
        s, lvl = (h["tract_series"], "tract") if h["tract_series"] else (h["county_series"], "county")
        if s:
            y = max(s)
            out["hpi"] = {"level": lvl, "year": y, "chg_1y": _chg(s, y - 1, y), "chg_5y": _chg(s, y - 5, y)}
    return out

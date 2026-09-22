"""NOAA's nClimDiv county series, read at render time from
data/water/nclimdiv_county.json.gz (build_nclimdiv_county.py): the county's
monthly precipitation since 1895 folded to its facts (the last complete
year against the median of complete years, the wettest and driest years,
the current year through its last month against the same months' median,
the wettest month on record) for the rainfall line, and its Palmer Drought
Severity Index since 1895 (the latest month with NCEI's class, the share of
months in drought, the longest spell, the record's low, the 1950s drought
of record's low, 2011's low) for the drought line — followed by the 12-
and 24-month Standardized Precipitation Index of the NCEI climate
division that holds the county (by its centroid, as NCEI's table assigns
it), with McKee's classes named as such.

A county value is NOAA's area-weighted estimate for the county from station
data — never a gauge reading, never rain at a parcel, never a forecast; the
1950s drought of record IS in this record, which the Drought Monitor's
(2000 on) is not, and the clause says so.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
import re

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "nclimdiv_county.json.gz")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": [], "_by": {}}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    d["_by"] = {_key(c["name"]): c for c in d.get("counties", [])}
    d["_div"] = {x["id"]: x for x in d.get("divisions", [])}
    return d


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _key(name) -> str:
    s = re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()
    return re.sub(r"[^a-z]", "", s)


def record(county) -> dict | None:
    return _load()["_by"].get(_key(county)) if county else None


def division(county) -> dict | None:
    """The NCEI climate division holding the county (by centroid), with its SPI facts, or None."""
    r = record(county)
    cd = (r or {}).get("climate_division") or {}
    return _load()["_div"].get(cd.get("id")) if cd else None


def _ym(ym: str) -> str:
    y, m = ym.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def _v(x: float) -> str:
    return f"{x:+.1f}".replace("+", "").replace("-", "−")


def _src() -> str:
    m = meta()
    fd = ((m.get("files") or {}).get("precip") or {}).get("date")
    when = f"files of {fd[:4]}-{fd[4:6]}-{fd[6:]}, " if fd else ""
    return f"(NCEI nClimDiv, {when}read {m.get('retrieved') or 'undated'})"


def clause_rainfall(county) -> str:
    """'; NOAA's county series …' for the rainfall line, '' where the county is not in the store."""
    r = record(county)
    if not r or not r.get("precip"):
        return ""
    p = r["precip"]
    bits = []
    ly, med, span = p.get("last_complete_year"), p.get("median_complete_year_in"), p.get("complete_year_span") or [None, None]
    if ly and med is not None:
        bits.append(f"{ly['year']} totalled {ly['in']:.2f} in against a median of {med:.2f} in over {p['complete_years']} complete years ({span[0]}–{span[1]})")
    w, d = p.get("wettest_year"), p.get("driest_year")
    if w and d:
        bits.append(f"the wettest year {w['year']} ({w['in']:.2f} in) and the driest {d['year']} ({d['in']:.2f} in)")
    ytd = p.get("year_to_date")
    if ytd and ytd.get("median_same_months_in") is not None:
        span_m = "January" if ytd["through"] == 1 else f"January–{MONTHS[ytd['through'] - 1]}"
        bits.append(f"{ytd['year']} through {MONTHS[ytd['through'] - 1]} {ytd['in']:.2f} in against a median of {ytd['median_same_months_in']:.2f} in for {span_m}")
    wm = p.get("wettest_month")
    if wm:
        bits.append(f"the wettest month on record {_ym(wm['ym'])} ({wm['in']:.2f} in)")
    return (f"; NOAA's county series for {r['name']} County (nClimDiv — an area-weighted estimate for the county from station data, monthly since {p['from'][:4]}): "
            + "; ".join(bits) + " — an estimate for the county's area, not a gauge and not rain at this parcel " + _src())


def clause_drought(county) -> str:
    """'; NOAA's Palmer index …' for the drought line, '' where the county is not in the store."""
    r = record(county)
    if not r or not (r.get("pdsi") or {}).get("latest"):
        return ""
    p = r["pdsi"]
    lt = p["latest"]
    head = f"; NOAA's Palmer Drought Severity Index for {r['name']} County (nClimDiv, monthly since {p['from'][:4]}): {_ym(lt['ym'])} {_v(lt['value'])}, {lt['class']} by NCEI's classes"
    cur = p.get("current_spell")
    if cur and cur.get("months", 0) > 1:
        head += f" (at moderate drought or worse since {_ym(cur['from'])}, {cur['months']} months, bottoming at {_v(cur['low'])} in {_ym(cur['low_ym'])})"
    bits = []
    sh = p.get("share_of_months_at_or_below") or {}
    if sh:
        bits.append(f"the county has been at moderate drought or worse (index −2 or below) in {sh.get('-2.0', 0) * 100:.0f}% of months since {p['from'][:4]}, severe or worse in {sh.get('-3.0', 0) * 100:.0f}% and extreme in {sh.get('-4.0', 0) * 100:.0f}%")
    ls = p.get("longest_spell")
    if ls:
        bits.append(f"the longest unbroken spell at moderate or worse ran {ls['months']} months, {_ym(ls['from'])} to {_ym(ls['to'])}, bottoming at {_v(ls['low'])} ({_ym(ls['low_ym'])})")
    lo = p.get("lowest")
    if lo:
        bits.append(f"the lowest month on record {_v(lo['value'])} ({_ym(lo['ym'])})")
    dor, y11 = p.get("low_in_drought_of_record"), p.get("low_in_2011")
    dy = p.get("drought_of_record_years") or [1950, 1957]
    if dor:
        bits.append(f"the {dy[0]}s drought of record's low {_v(dor['value'])} ({_ym(dor['ym'])})" + (f" and 2011's {_v(y11['value'])} ({_ym(y11['ym'])})" if y11 else ""))
    dv = division(county)
    s12, s24 = (dv or {}).get("spi12") or {}, (dv or {}).get("spi24") or {}
    if dv and s12.get("latest") and s24.get("latest"):
        cd = r["climate_division"]
        who = f"NCEI climate division {cd['number']}" + (f" ({cd['name'].title()})" if cd.get("name") else "")
        l12, l24 = s12["latest"], s24["latest"]
        sh = s12.get("share_of_months_at_or_below") or {}
        spi = [f"12-month {_v(l12['value'])} ({l12['class']}) and 24-month {_v(l24['value'])} ({l24['class']}) in {_ym(l12['ym'])} by the McKee classes",
               f"the 12-month index has been moderately dry or worse (−1 or below) in {sh.get('-1.0', 0) * 100:.0f}% of months since {s12['from'][:4]} and extremely dry in {sh.get('-2.0', 0) * 100:.0f}%"]
        lo12 = s12.get("lowest")
        if lo12:
            spi.append(f"its lowest {_v(lo12['value'])} ({_ym(lo12['ym'])})")
        d24, y24 = s24.get("low_in_drought_of_record"), s24.get("low_in_2011")
        if d24 and y24:
            spi.append(f"the 24-month index's {dy[0]}s low {_v(d24['value'])} ({_ym(d24['ym'])}) and 2011's {_v(y24['value'])} ({_ym(y24['ym'])})")
        bits.append(f"the Standardized Precipitation Index for {who}, which holds this county: " + "; ".join(spi) + " — an index for the division's area, not the county's")
    return (head + ": " + "; ".join(bits)
            + " — a monthly index computed for the county's area from station data, with the 1950s in it; not a measurement at this parcel, not a probability, and nothing about a well, a right or a reservoir "
            + _src())

"""A groundwater district's own rainfall table for the parcel's county, read
at render time from data/water/district_rainfall.json
(build_district_rainfall.py) and rendered on the rainfall line after the
normals: the table's period and its sources as the District names them,
the last complete year against the table's median, the driest and wettest
years, the current partial year with how many months it holds, and what
the District's own table leaves out (a year with no record, a blank month,
a trace, a value kept as printed but flagged).

A county's rainfall context from a station's record, a network average or
a volunteer-gauge county average — never rain at this parcel, never a
recharge estimate and never a statement about water under it.
"""
from __future__ import annotations

import functools
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water", "district_rainfall.json")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "tables": []}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _key(s) -> str:
    k = "".join(ch for ch in str(s or "").lower() if ch.isalnum())
    return k[:-6] if k.endswith("county") and len(k) > 6 else k


def for_county(county) -> dict | None:
    k = _key(county)
    if not k:
        return None
    return next((t for t in _load().get("tables", []) if _key(t.get("county")) == k), None)


def _ym(ym: str) -> str:
    y, m = ym.split("-")
    return f"{MONTHS[int(m) - 1]} {y}"


def _short(district: str) -> str:
    d = district.replace("Groundwater Conservation District", "GCD").replace("Underground Water Conservation District", "UWCD")
    return d.replace(" No. 1", "")


def clause(county) -> str:
    """'; the district's own rainfall table …' for a county with one, '' otherwise."""
    t = for_county(county)
    if not t:
        return ""
    s = t["stats"]
    by = t.get("months_by_source") or {}
    parts = []
    for src in t.get("sources") or []:
        b = by.get(src["key"]) or {}
        if b:
            parts.append(f"{src['what']} ({_ym(b['from'])} to {_ym(b['to'])})")
    doc = f"the '{t['page_link_text']}' {'CSV' if t.get('kind') == 'csv' else 'PDF'} its website publishes,"
    title = f" headed '{t['title_as_printed']}'," if t.get("title_as_printed") else ""
    first = t["years"][0]["year"] if t.get("years") else None
    head = (f"; {_short(t['district'])}'s own rainfall table for {t['county']} County ({doc}{title} read {t['retrieved']}) runs {first}–{s.get('latest_year')} from "
            + (" and then ".join(parts) if len(parts) <= 2 else "; ".join(parts)) + " — each month carries which source the District's own document gives it")
    bits = []
    if s.get("latest_complete_year") is not None and s.get("median_annual_in") is not None:
        span = s.get("usable_span") or [None, None]
        across = " across both sources" if len(by) > 1 else ""
        bits.append(f"{s['latest_complete_year']} totalled {s['latest_complete_year_annual_in']:.2f} in against a median of {s['median_annual_in']:.2f} in over {s['usable_years']} usable years ({span[0]}–{span[1]}{across})")
    if s.get("driest_year") and s.get("wettest_year"):
        d, w = s["driest_year"], s["wettest_year"]
        bits.append(f"the driest year on the table {d[0]} ({d[1]:.2f} in) and the wettest {w[0]} ({w[1]:.2f} in)")
    inc = [i for i in (s.get("incomplete_years") or []) if i[0] == s.get("latest_year") and i[1] > 0]
    if inc:
        y = next((yy for yy in t["years"] if yy["year"] == inc[0][0]), None)
        if y:
            bits.append(f"{y['year']} holds {y['months_present']} months so far, {y['annual_from_months']:.2f} in (a partial year, not an annual total)")
    gaps = []
    notes = s.get("years_with_a_note_instead_of_figures") or []
    if notes:
        gaps.append(f"{len(notes)} year{'s' if len(notes) != 1 else ''} printed with a note instead of figures ({notes[0][0]}: '{notes[0][1]}')")
    blank = [i for i in (s.get("incomplete_years") or []) if i[0] != s.get("latest_year") and i[1] > 0]
    if blank:
        gaps.append(f"{len(blank)} year{'s' if len(blank) != 1 else ''} with a blank month, left out of the statistics")
    if s.get("trace_months"):
        gaps.append(f"{s['trace_months']} month{'s' if s['trace_months'] != 1 else ''} printed as a trace (rain too little to measure, counted as 0.00 in)")
    imp = s.get("implausible_values") or []
    if imp:
        gaps.append(f"a printed value kept as printed but left out as implausible ({imp[0][1]} {imp[0][0]}: {imp[0][2]:g} in)")
    twice = s.get("years_printed_twice") or []
    if twice:
        gaps.append(f"{len(twice)} year{'s' if len(twice) != 1 else ''} printed twice, once under each source ({twice[0]}–{twice[-1]})")
    if gaps:
        bits.append("the table's own gaps: " + "; ".join(gaps))
    flagged = s.get("years_whose_printed_annual_differs_from_their_months") or []
    if flagged:
        bits.append(f"the District's printed annual for {', '.join(str(x) for x in flagged)} differs from the sum of its printed months and both are kept")
    return (head + ": " + "; ".join(bits)
            + " — a county's rainfall context, not rain at this parcel, not a recharge estimate and nothing about water under it")

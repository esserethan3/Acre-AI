"""A groundwater district's own rainfall table for the parcel's county, read
at render time from data/water/district_rainfall.json
(build_district_rainfall.py) and rendered on the rainfall line after the
normals: the table's period and sources as the District names them, the
last complete year against the record's median, the driest and wettest
years, and the current partial year with how many months it holds.

A county's rainfall context from a station's record and a volunteer-gauge
county average — never rain at this parcel, never a recharge estimate and
never a statement about water under it.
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


def clause(county) -> str:
    """'; the district's own rainfall table …' for a county with one, '' otherwise."""
    t = for_county(county)
    if not t:
        return ""
    s = t["stats"]
    srcs = t.get("sources") or []
    by = t.get("months_by_source") or {}
    parts = []
    for src in srcs:
        b = by.get(src["key"]) or {}
        if not b:
            continue
        parts.append(f"{src['what']} ({_ym(b['from'])} to {_ym(b['to'])})")
    span = s.get("complete_span") or [None, None]
    head = (f"; {t['district']}'s own rainfall table for {t['county']} County (the '{t['page_link_text']}' CSV its website publishes, read {t['retrieved']}) runs "
            f"{span[0]}–{s.get('latest_year')} from " + " and then ".join(parts) + " — the District's own notes name both, and no statistic here blends them")
    bits = []
    if s.get("latest_complete_year") is not None:
        bits.append(f"{s['latest_complete_year']} totalled {s['latest_complete_year_annual_in']:.2f} in against a median of {s['median_annual_in']:.2f} in over {s['complete_years']} complete years ({span[0]}–{span[1]})")
    if s.get("driest_year") and s.get("wettest_year"):
        d, w = s["driest_year"], s["wettest_year"]
        bits.append(f"the driest year on the table {d[0]} ({d[1]:.2f} in) and the wettest {w[0]} ({w[1]:.2f} in)")
    inc = [i for i in (s.get("incomplete_years") or []) if i[0] == s.get("latest_year")]
    if inc:
        y = next((yy for yy in t["years"] if yy["year"] == inc[0][0]), None)
        if y:
            bits.append(f"{y['year']} holds {y['months_present']} months so far, {y['annual_from_months']:.2f} in (a partial year, not an annual total)")
    flagged = s.get("years_whose_printed_annual_differs_from_their_months") or []
    if flagged:
        bits.append(f"the District's printed annual for {', '.join(str(x) for x in flagged)} differs from the sum of its printed months and both are kept")
    return (head + ": " + "; ".join(bits)
            + " — a county's rainfall context, not rain at this parcel, not a recharge estimate and nothing about water under it")

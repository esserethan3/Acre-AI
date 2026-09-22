"""A district's OWN tracking of its desired future condition — from
data/water/dfc_district_tracking.json (build_dfc_district_tracking.py), read at
render time from parcel.gcd (or the county, where the district is one county)
and appended to the desired_future_conditions line.

The adopted condition (dfc_2021.json) is the management area's planning
target; this is what the district itself publishes about where it stands:
the DFC figure it applies to its monitor wells, those wells' yearly averages
and drawdown from the baseline, the modelled available groundwater it
applies and its own comparison of permitted-plus-exempt demand with that
MAG. Four kinds of figure, each named for what it is.

WHAT IT IS NOT: a measurement at any well near the parcel, a compliance
finding for the parcel, a permit, an entitlement or a share of the MAG for
the tract — the district's own district-wide statement, quoted as such.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "dfc_district_tracking.json")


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


def _key(s) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip().upper()
    s = s.replace("GROUNDWATER CONSERVATION DISTRICT", "GCD").replace("UNDERGROUND WATER CONSERVATION DISTRICT", "UWCD")
    return re.sub(r"[^A-Z0-9 ]", "", s)


def for_parcel(gcd, county=None) -> dict | None:
    """The district's record by its name (parcel.gcd, any of the spellings the stores use), else by the county where the
    district's own boundary lies wholly (share ≥ 0.99) in that county — a county match never reaches a district that only crosses it."""
    ds = _load().get("districts") or []
    if gcd:
        k = _key(gcd)
        for d in ds:
            if k and k in {_key(d["district"]), _key(d.get("linkage", {}).get("district_key_in_gcd_counties"))}:
                return d
    if county:
        c = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I).lower()
        for d in ds:
            share = (d.get("linkage") or {}).get("district_share_in_kerr") if c == "kerr" else None
            if c in [x.lower() for x in d.get("counties") or []] and len(d.get("counties") or []) == 1 and (share or 0) >= 0.99:
                return d
    return None


def _short(name: str) -> str:
    return re.sub(r"\s+Groundwater Conservation District$", " GCD", name)


def clause(gcd, county=None) -> str:
    d = for_parcel(gcd, county)
    if not d:
        return ""
    doc = d.get("document") or {}
    obs = d.get("observed") or []
    mag = d.get("mag_comparison") or []
    if not obs or not mag:
        return ""
    first, last = obs[0], obs[-1]
    y0, y1 = d["years"][0], d["years"][1]
    tg = {t["aquifer"]: t for t in d.get("targets") or []}
    parts = []
    for aq, key in (("Middle Trinity", "middle_trinity"), ("Lower Trinity", "lower_trinity")):
        t = tg.get(aq) or {}
        dd = [o[key]["drawdown_from_2008_ft"] for o in obs]
        cur = last[key]["drawdown_from_2008_ft"]
        word = f"{abs(cur)} ft {'below' if cur < 0 else 'above'} the {t.get('baseline_year', 2008)} average" if cur else f"at the {t.get('baseline_year', 2008)} average"
        tv = t.get("value_ft")
        parts.append(f"its {aq} DFC monitor wells' yearly average stood {word} in {last['year']} (range {min(dd):+d} to {max(dd):+d} ft over {y0}–{y1})"
                     + (f" against the District's DFC figure of {tv:g} ft for the {aq} ({t.get('basis_as_printed', '')})" if tv is not None else ""))
    lt_note = (d.get("notes") or {}).get("lower_trinity_note")
    m0, m1 = mag[0], mag[-1]
    magword = (f"it sets the modelled available groundwater it applies ({m1['mag_af']:,} acre-feet a year, {m1.get('mag_basis') or 'basis as printed'}) "
               f"beside its permitted-plus-exempt demand of {m1['demand_permitted_plus_exempt_af']:,} acre-feet in {m1['year']} "
               f"({m1['left_to_permit_af']:,} acre-feet 'left to permit' by its own arithmetic, from {m0['left_to_permit_af']:,} in {m0['year']}; "
               f"the demand is its permitted volume plus TWDB's exempt-use ESTIMATE, from its annual groundwater report)")
    chk = (d.get("checks") or {}).get("district_mag_vs_twdb_kerr_county_trinity_rows") or {}
    diff = chk.get("difference_2030_af")
    twdb = (chk.get("twdb_2021_summary_kerr_trinity_sum_by_decade_af") or {}).get("2030")
    magcmp = (f"; TWDB's own 2021 MAG summary sums the county's Trinity rows to {twdb:,} acre-feet for 2030, {abs(diff):,} acre-feet {'below' if diff > 0 else 'above'} the District's figure, "
              "the District's figure carrying the update date it prints and TWDB's being the 2021 posting" if diff and twdb else "")
    return (f"{_short(d['district'])}'s own {doc.get('title_as_printed', 'DFC tracking report').title().replace('Hgcd', 'HGCD').replace('Thru', 'thru')} "
            f"(one page on its Water Data page, read {doc.get('retrieved')}) tracks the condition itself: " + "; ".join(parts)
            + (f" — {lt_note.rstrip('.')}, the District notes" if lt_note else "")
            + "; " + magword + magcmp
            + " — the District's own district-wide comparison of modelled-scenario figures, yearly monitor-well averages and a planning quantity: "
              "the averages are the District's, over its DFC wells, not a level at any well near this parcel; the MAG and 'left to permit' are district-wide "
              "planning figures, not an entitlement, a share or a permit for this tract")

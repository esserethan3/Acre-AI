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

North Plains GCD's record is county rows from its annual reports: for a
parcel in one of its eight counties the latest report's row for that county
— average depth to water in the District's select monitor wells, the average
well decline under the label the District prints, the five- and ten-year
averages, the saturated thickness it last calculated, and the year's
production beside the 2020 MAG with the District's own percentage — with the
District's own caveat that its monitor wells overstate a county-wide average.

WHAT IT IS NOT: a measurement at any well near the parcel, a compliance
finding for the parcel, a permit, an entitlement or a share of the MAG for
the tract — the district's own district-wide (or county-wide) statement,
quoted as such.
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


def _ft(v) -> str:
    return f"{v:,.0f}" if v is not None and float(v).is_integer() else f"{v:g}"


def county_rows_clause(d: dict, county) -> str:
    """The latest report's row for the parcel's county (else the District-wide row), from a 'county_rows' record."""
    rows = d.get("county_rows") or []
    c = re.sub(r"\s+county$", "", str(county or "").strip(), flags=re.I).lower()
    mine = [r for r in rows if r.get("county") and r["county"].lower() == c] or [r for r in rows if r.get("row") == "District-wide"]
    if not mine:
        return ""
    where = f"{mine[0]['county']} County" if mine[0].get("county") else "the District as a whole"
    latest = max(mine, key=lambda r: r["report_year"])
    dec = max((r for r in mine if r.get("avg_well_decline_ft") is not None), key=lambda r: r["report_year"], default=None)
    thick = max((r for r in mine if r.get("saturated_thickness_ft") is not None), key=lambda r: r["report_year"], default=None)
    mag = max((r for r in mine if r.get("mag_af")), key=lambda r: r["report_year"], default=None)
    docs = {x["report_year"]: x for x in d.get("documents") or []}
    parts = []
    if dec:
        who = f"{where}'s" if mine[0].get("county") else "District-wide, its"
        parts.append(f"in its {dec['report_year']} report, {who} select monitor wells averaged {_ft(dec['avg_depth_to_water_ft'])} ft to water, "
                     f"with an average well decline of {dec['avg_well_decline_ft']:g} ft under the label {dec['decline_year_as_labelled']} and {dec['previous_year_avg_well_decline_ft']:g} ft under {dec['previous_year_as_labelled']} "
                     f"({dec['current_5yr_avg_decline_ft']:g} ft a year over the current five years, {dec['previous_5yr_avg_decline_ft']:g} the previous {dec.get('previous_window_as_printed', '5-Year').lower().replace('-year', ' years')}; "
                     f"{dec['current_10yr_avg_decline_ft']:g} over the current ten, {dec['previous_10yr_avg_decline_ft']:g} the previous ten)")
    if thick:
        lab = re.search(r"(20\d\d(?:\s*-\s*20\d\d)?)", thick.get("saturated_thickness_table") or "")
        parts.append(f"the District last calculated the Ogallala's average saturated thickness in {where} at {_ft(thick['saturated_thickness_ft'])} ft ({lab.group(1) if lab else thick['report_year']}, every other year from its monitor wells)")
    if dec and dec.get("depth_to_water_table_ft") is not None and dec["depth_to_water_table_ft"] != dec.get("avg_depth_to_water_ft"):
        parts[0] += f" (the same report's depth-to-water table prints {_ft(dec['depth_to_water_table_ft'])} ft for the county)"
    if mag:
        conv = (((d.get("checks") or {}).get("pct_difference_convention") or {}).get("by_report") or {}).get(str(mag["report_year"]), {}).get("convention")
        conv_word = {"as_share_of_production": "a share of production", "as_share_of_mag": "a share of the MAG"}.get(conv, "a percentage the District prints, matching neither reading of the figures")
        parts.append(f"reported production in {where} was {mag['production_af']:,.0f} acre-feet in {mag['production_year']} against the {mag['mag_label']} of {mag['mag_af']:,.0f} acre-feet — "
                     f"the District prints the difference as {mag['pct_difference_as_printed']:+.2f}% ({conv_word}) and its {mag['average_window'][0]}–{mag['average_window'][1]} average "
                     f"{mag['average_production_af']:,.0f} acre-feet as {mag['average_pct_difference_as_printed']:+.2f}%")
    if not parts:
        return ""
    tg = [t for t in d.get("targets") or [] if latest.get("county") in (t.get("counties_named") or [])]
    adopted = f"; GMA 1's adopted condition for the counties it names with {latest['county']} is '{tg[0]['statement']}' (adopted {tg[0].get('adopted')})" if tg and latest.get("county") else ""
    read = (docs.get(latest["report_year"]) or {}).get("retrieved") or meta().get("built")
    return (f"{_short(d['district'])}'s own Annual Management Plan Progress Reports (read {read}) track the condition county by county: " + "; ".join(parts) + adopted
            + " — the District's county-wide figures from its own select monitor wells and production reports, under the labels it prints (the same label is printed with different figures in different reports, and the latest report is quoted); "
              "the District says those wells sit mostly in areas of heavier use and tend to overstate a county-wide average; not a level at any well near this parcel, not a compliance finding, and not a share of the MAG for this tract")


def clause(gcd, county=None) -> str:
    d = for_parcel(gcd, county)
    if not d:
        return ""
    if d.get("kind") == "county_rows":
        return county_rows_clause(d, county)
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

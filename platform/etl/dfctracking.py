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
            lk = d.get("linkage") or {}
            share = lk.get("district_share_in_kerr") if c == "kerr" else None
            if share is None:
                share = next((v for k, v in (lk.get("district_share_by_county") or {}).items() if str(k).lower() == c), None)
            if c in [x.lower() for x in d.get("counties") or []] and len(d.get("counties") or []) == 1 and (share or 0) >= 0.99:
                return d
    return None


def _short(name: str) -> str:
    return re.sub(r"\s+Underground Water Conservation District$", " UWCD", re.sub(r"\s+Groundwater Conservation District$", " GCD", name))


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


def _af(v) -> str:
    return f"{v:,.0f}" if v is not None else "?"


def layer_years_clause(d: dict) -> str:
    """Clearwater UWCD: the latest status report's Trinity layers — the District's DFC figure and trend, the MAG, permits,
    production and what it counts as available — with its own arithmetic checks and the Edwards block where printed."""
    reps = d.get("reports") or []
    if not reps:
        return ""
    r = reps[-1]
    lays = r.get("layers") or {}
    docs = {x["fiscal_year"]: x for x in d.get("documents") or []}
    parts = []
    for lay in ("Glen Rose", "Hensell", "Hosston"):
        row = lays.get(lay)
        if not row:
            continue
        word = {"Glen Rose": "Upper Trinity (Glen Rose)", "Hensell": "Middle Trinity (Hensell)", "Hosston": "Lower Trinity (Hosston)"}[lay]
        dfc = f"{row['adopted_dfc_ft_per_yr']:g} ft a year, {row.get('adopted_dfc_total_ft', 0):g} ft over {row.get('adopted_dfc_over_years')} years" if row.get("adopted_dfc_ft_per_yr") is not None else "no figure printed"
        trend = ""
        if row.get("trend_ft_per_yr") is not None:
            trend = f", its current median trend {row['trend_ft_per_yr']:g} ft a year" if r.get("edition") == "2026" else f", its trend {row['trend_ft_per_yr']:g} ft a year over {row.get('trend_window_as_printed', '')}"
        prod = row.get("production_ytd") if row.get("production_ytd") is not None else row.get("production_prev_year")
        parts.append(f"{word}: the DFC it applies {dfc}{trend}; MAG {_af(row.get('mag_af'))} acre-feet a year, {_af(row.get('total_permitted'))} permitted (HEUP {_af(row.get('heup'))} + OP {_af(row.get('op'))}), "
                     f"{_af(prod)} produced, {_af(row.get('available_for_permitting'))} it counts as available for permitting" + (f", {_af(row['pending'])} pending" if row.get("pending") else ""))
    tot = r.get("totals") or {}
    tprod = tot.get("production_ytd") if tot.get("production_ytd") is not None else tot.get("production_prev_year")
    share = (tot.get("production_share_of_permitted_pct_as_printed") or [None])[-1]
    diff = [x for x in (d.get("checks") or {}).get("columns_where_the_layers_and_the_printed_total_differ") or [] if x.get("fiscal_year") == r["fiscal_year"]]
    ed = r.get("edwards") or {}
    edw = ""
    if ed.get("spring_flow"):
        f0 = ed["spring_flow"][0]
        fg = ed.get("figures") or {}
        edw = (f"; its Edwards (BFZ) block sets Salado Springs' flow against the spring-flow condition — {f0['current_5_day_average']:g} {f0['unit']} as the current 5-day average on {ed.get('current_as_of')} "
               f"against an adopted minimum of {f0['adopted_minimum']:g} {f0['unit']}; MAG {_af(fg.get('mag_af'))} acre-feet a year ({ed.get('mag_run_as_printed') and 'GAM Run ' + ed['mag_run_as_printed']}), {_af(fg.get('total_permitted'))} permitted, {_af(fg.get('available_for_permitting'))} it counts as available")
    read = (docs.get(r["fiscal_year"]) or {}).get("registered") or meta().get("built")
    gma = [t for t in d.get("targets") or [] if t.get("aquifer") in ("Glen Rose", "Hensell", "Hosston")]
    gw = "; ".join(f"{t['aquifer']} {t['statement'].lower()}" for t in gma if t.get("statement"))
    return (f"{_short(d['district'])}'s own Trinity Aquifer Status Report ({r.get('status_as_of')}, in its FY{r['fiscal_year']} annual report, read {read}) tracks the condition layer by layer: "
            + "; ".join(parts)
            + (f"; District total {_af(tot.get('total_permitted'))} acre-feet permitted against a MAG of {_af(tot.get('mag_af'))}, {_af(tprod)} produced" + (f" ({share:g}% of permitted, as printed)" if share else "") if tot else "")
            + (f" — the District's own Total row differs from the sum of its layers in {len(diff)} column{'s' if len(diff) != 1 else ''} ({', '.join(x['column'].replace('_', ' ') for x in diff)}), recorded as printed" if diff else "")
            + edw
            + (f"; GMA 8's adopted conditions for the same layers are area-wide (adopted {gma[0].get('adopted')}): {gw}" if gw else "")
            + " — the District's DFC figures are its own per-layer reading over Bell County and change between editions; the MAG, permits and 'available for permitting' are district-wide planning and permitting figures, "
              "not a level at any well near this parcel, not a compliance finding, and not an entitlement or a share for this tract")


def zone_wells_clause(d: dict) -> str:
    """Wintergarden GCD: the latest report's confined-zone total average drawdown since 2012 against the 49-ft DFC, the year's change, and the outcrop."""
    reps = d.get("reports") or []
    if not reps:
        return ""
    r = reps[-1]
    s = r.get("sentences") or {}
    t7 = r.get("table_since_2012") or {}
    t6 = r.get("table_year_over_year") or {}
    def avg(t, zone):
        return next((x["net_change_ft"] for x in t.get("rows", []) if x.get("zone") == zone and x.get("row") == "Average"), None)
    def n(t, zone):
        return sum(1 for x in t.get("rows", []) if x.get("zone") == zone and x.get("well"))
    conf7, out7, conf6, out6 = avg(t7, "Confined Zone"), avg(t7, "Outcrop"), avg(t6, "Confined Zone"), avg(t6, "Outcrop")
    docs = {x["year"]: x for x in d.get("documents") or []}
    read = (docs.get(r["year"]) or {}).get("registered") or meta().get("built")
    chk = [x for x in (d.get("checks") or {}).get("averages_vs_rows") or [] if x.get("year") == r["year"] and not x.get("agree")]
    tg = next((t for t in d.get("targets") or [] if "49" in str(t.get("statement"))), None)
    parts = []
    if conf7 is not None:
        parts.append(f"the total average drawdown of its {n(t7, 'Confined Zone')} confined-zone Carrizo-Wilcox monitor wells from the end of 2012 to the end of {r['year']} was {abs(conf7):g} ft"
                     + (f" — which the District writes as '{s['district_comparison_as_printed']}'" if s.get("district_comparison_as_printed") else "")
                     + (f" (the DFC of {s['dfc_ft']} ft ± {s['dfc_tolerance_ft']})" if s.get("dfc_ft") else ""))
    if out7 is not None:
        parts.append(f"the {n(t7, 'Outcrop')} outcrop wells with 2012 data averaged {abs(out7):g} ft deeper over the same span")
    if conf6 is not None:
        parts.append(f"over {r['year']} alone the confined-zone level " + (f"rose {conf6:g} ft" if conf6 > 0 else f"fell {abs(conf6):g} ft") + f" and the outcrop {('rose ' + f'{out6:g}') if (out6 or 0) > 0 else ('fell ' + f'{abs(out6 or 0):g}')} ft on average")
    if not parts:
        return ""
    return (f"{_short(d['district'])}'s own {r['year']} annual report (read {read}) tracks the condition: " + "; ".join(parts)
            + (f"; a zone average the District prints differs from the mean of its rows in {len(chk)} table{'s' if len(chk) != 1 else ''} that year, recorded as printed" if chk else "")
            + (f"; GMA 13's adopted condition (TWDB's summary, adopted {tg.get('adopted')}; the District's table dates it {', '.join(r.get('dfc_adoption_date_as_printed') or [])}) is '{tg['statement']}'" if tg and tg.get("statement") else "")
            + " — the District's own averages over its few monitor wells across Dimmit, La Salle and Zavala counties, under the labels it prints (the wells' names are not carried); not a level at any well near this parcel, not a compliance finding, and not a share of the MAG for this tract")


def _decades(m: dict) -> str:
    ks = sorted(m)
    return f"{_af(m[ks[0]])} acre-feet a year in {ks[0]} and {_af(m[ks[-1]])} in {ks[-1]}" if len(ks) > 1 else f"{_af(m[ks[0]])} acre-feet a year in {ks[0]}"


def _years_run(m: dict) -> str:
    items = [(k, v) for k, v in sorted(m.items()) if v is not None]
    if not items:
        return ""
    last = items[-1]
    lo, hi = min(items, key=lambda t: t[1]), max(items, key=lambda t: t[1])
    out = f"{_af(last[1])} acre-feet in {last[0]}"
    if len(items) >= 3:
        out += f" ({items[0][0]}–{items[-1][0]} from {_af(lo[1])} to {_af(hi[1])})"
    return out


def county_aquifer_clause(d: dict, county) -> str:
    """The parcel's county from a 'county_aquifer_tables' record (Panhandle GCD): the District's own DFC statements, the MAG it
    applies and its production by aquifer for the county, its saturated-thickness estimate, and its District-wide level changes."""
    rows = d.get("county_aquifer_rows") or []
    c = re.sub(r"\s+county$", "", str(county or "").strip(), flags=re.I).lower()
    mine = [r for r in rows if r.get("county") and r["county"].lower() == c]
    totals = {r["aquifer"]: r for r in rows if not r.get("county")}
    st = d.get("statements") or {}
    doc = (d.get("documents") or [{}])[0]
    parts = []
    dfcs = [x for x in (st.get("dfc_ogallala_as_printed"), st.get("dfc_dockum_as_printed")) if x]
    if dfcs:
        parts.append("the District states " + " and ".join(
            (f"its Ogallala DFC as '{x.split(' is to have ', 1)[1]}'" if " is to have " in x else f"its Dockum DFC as '{x.split(' states that ', 1)[1]}'" if " states that " in x else f"'{x}'") for x in dfcs))
    where = f"{mine[0]['county']} County" if mine else None
    for r in mine:
        aq = r["aquifer"]
        bits = []
        if r.get("mag_af_per_year_by_decade"):
            bits.append(f"applies a MAG of {_decades(r['mag_af_per_year_by_decade'])} {r.get('mag_attributed_as_printed') or ''}".rstrip())
        printed = {k: v for k, v in (r.get("production_af_by_year") or {}).items() if v is not None}
        if printed:
            bits.append(f"reports production of {_years_run(printed)}")
        elif r.get("production_years_printed_as_dash"):
            bits.append(f"prints no production figure ('-' for {r['production_years_printed_as_dash'][0]}–{r['production_years_printed_as_dash'][-1]}, no figure rather than a zero)")
        if bits:
            parts.append(f"for {where} in the {aq} it " + " and ".join(bits) + (", the District's part of the county" if printed else ""))
        if r.get("saturated_thickness_ft") is not None:
            parts.append(f"its estimated average {r.get('saturated_thickness_year')} Ogallala saturated thickness for {where} is {_ft(r['saturated_thickness_ft'])} ft "
                         f"({(r.get('saturated_thickness_label_as_printed') or 'PGCD Area Only').strip('()')}, from its Observation Network wells)")
    if not mine:
        return ""
    ps = st.get("production_vs_mag_as_printed")
    if ps:
        m = re.search(r"from (20\d\d)-(20\d\d) was ([\d,]+) acre-feet per year which falls below the MAG target of ([\d,]+)", ps)
        if m:
            parts.append(f"District-wide it sets its average total Ogallala production {m.group(1)}–{m.group(2)}, {m.group(3)} acre-feet a year, against the 2020 MAG of {m.group(4)}")
    ds = st.get("dockum_counties_as_printed")
    if ds and any(r["aquifer"] == "Dockum" for r in mine):
        parts.append(f"of the Dockum counties it says '{ds}'")
    lc = d.get("level_changes") or {}
    ba = lc.get("by_aquifer") or {}
    if ba:
        words = []
        for aq, x in ba.items():
            ys = x.get("by_year") or {}
            lo, hi = (min(ys.values()), max(ys.values())) if ys else (None, None)
            words.append(f"{x['average_as_printed']:+.2f} ft a year in the {aq}" + (f" ({lo:+.2f} to {hi:+.2f})" if aq == "Ogallala" and ys else ""))
        win = re.search(r"taken from (\w+) to (\w+)", lc.get("measurement_window_as_printed") or "")
        parts.append(f"District-wide, its Observation Network's average water-level change {lc.get('period_as_printed', '')} was " + ", ".join(words)
                     + (f" (measured {win.group(1)} to {win.group(2)}, {lc.get('wells_as_printed', '').split(' in ', 1)[-1] if lc.get('wells_as_printed') else 'over its network'})" if win else ""))
    tg = [t for t in d.get("targets") or [] if mine[0]["county"] in (t.get("counties_named") or [])]
    adopted = ""
    if tg:
        adopted = "; GMA 1's adopted " + " and ".join(f"{t['aquifer']} condition naming {mine[0]['county']} is '{t['statement']}' (adopted {t.get('adopted')})" for t in tg[:2])
    mc = ((d.get("checks") or {}).get("district_mag_vs_twdb_2021_county_rows") or {})
    cmp_ = ""
    for aq in ("Ogallala", "Dockum"):
        e = (mc.get(aq) or {}).get(mine[0]["county"])
        if e and e.get("twdb_2021_sum_of_basins_by_decade") is not None:
            if e.get("decades_differ"):
                first = sorted(e["decades_differ"])[0]
                dd = e["decades_differ"][first]
                cmp_ += (f"; TWDB's 2021 county rows for the {aq} differ from the District's in every decade ({first}: TWDB {_af(dd['twdb'])}, the District {_af(dd['district'])})"
                         + (", the District covering the county in part" if e.get("district_covers_the_county_in_part") else ""))
            elif e.get("decades_equal"):
                cmp_ += f"; TWDB's 2021 county rows for the {aq} equal the District's decade by decade"
    return (f"{_short(d['district'])}'s own {doc.get('label') or 'District Hydrogeologic Report'} (read {doc.get('retrieved') or meta().get('built')}) tracks the condition county by county and aquifer by aquifer: "
            + "; ".join(parts) + adopted + cmp_
            + " — the District's own county, aquifer and District-wide figures beside the adopted condition (its MAG is the MAG in the District, TWDB's the county's whole, the 2020 column its own); "
              "a county row is the District's part of that county; not a level at any well near this parcel, not a compliance finding, and not a share of the MAG for this tract")


def clause(gcd, county=None) -> str:
    d = for_parcel(gcd, county)
    if not d:
        return ""
    if d.get("kind") == "county_rows":
        return county_rows_clause(d, county)
    if d.get("kind") == "layer_years":
        return layer_years_clause(d)
    if d.get("kind") == "zone_wells":
        return zone_wells_clause(d)
    if d.get("kind") == "county_aquifer_tables":
        return county_aquifer_clause(d, county)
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

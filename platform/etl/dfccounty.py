"""Adopted desired future conditions the per-GMA summaries never printed for a
county, read at render time from data/water/dfc_county_conditions.json
(read_dfc_county_tables.py).

TWDB's summary PDF for each management area prints whatever scale that area
chose to summarise at, and for several areas that is not the county. GMA 8
summarises eight formation-wide figures with no counties at all -- while its own
explanatory report carries a table headed "GMA 8 Adopted DFCs - County Scale"
giving forty-one counties their own numbers. This module renders what that table
and its siblings say, and what the area-wide statements say for the counties
under them.

THREE THINGS THIS SAYS, AND ONE IT REFUSES TO.

  A COUNTY FIGURE is the condition adopted for that county. Bosque's Glen Rose
  is 53 feet; its Travis Peak is 189. Different formations under one county are
  different conditions and the clause names the formation every time.

  AN AREA-WIDE FIGURE is one condition adopted for a whole management area, and
  a county under it is governed by that one figure. The clause says so in those
  words. It never divides it: an area average apportioned across the area's
  counties would be a number this project invented.

  NOT BOUND is a third answer and the most easily missed. Harris, Galveston and
  Fort Bend lie inside GMA 14 and are NOT bound by its adopted condition,
  because the subsidence districts that regulate them were created by statute
  for a different purpose. Reading GMA 14's condition onto a tract there would
  assert a standard that does not apply.

  WHAT IT REFUSES: an em dash in the source is not a zero. A formation with no
  adopted condition in a county is rendered as no condition, never as 0 feet,
  and 0 where the source really printed 0 is rendered as adopted at zero. A
  negative is rendered as a rise, because that is what the districts adopted.

And the standing caveat, on every rendering: a desired future condition is an
average over an area across decades. It is not a measurement at a well, not a
permit, not a yield, and not what one tract will see.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "dfc_county_conditions.json")
MAX_FORMATIONS = 4


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": {}}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d, {_key(k): k for k in d.get("counties") or {}}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def _key(s) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\s+county$", "", str(s or "").strip().lower()))


def county(name) -> dict | None:
    d, keys = _load()
    k = keys.get(_key(name))
    return (d.get("counties") or {}).get(k) if k else None


def _feet(v, how: str) -> str:
    if how == "no_condition_adopted_for_this_formation":
        return "no condition adopted"
    if how == "adopted_at_zero":
        return "0 ft (adopted at zero, which is not the same as no condition)"
    if how == "adopted_as_a_rise_not_a_drawdown":
        return f"{abs(v):g} ft of RISE (the condition is a negative drawdown)"
    return f"{v:g} ft"


def county_scale(name) -> str:
    """'GMA 8 adopted a condition for Bosque County itself: Glen Rose 53 ft …'"""
    c = county(name)
    if not c or not c.get("county_scale"):
        return ""
    # A FLOW IS NOT A DRAWDOWN, so the two never share a list. GMA 8 adopts
    # conditions for Bell, Travis and Williamson in acre-feet per MONTH of
    # spring and stream flow under a repeat of the drought of record; putting
    # "100" beside "189 ft" would leave a reader no way to tell that one is a
    # discharge rate and the other a water level. They render as their own
    # sentence, from flow_conditions() below.
    rows = [r for r in c["county_scale"] if r.get("units") != "acre-feet per month"]
    if not rows:
        return ""
    cty = re.sub(r"\s+county$", "", str(name).strip(), flags=re.I)
    said = [r for r in rows if r["how_the_source_wrote_it"] != "no_condition_adopted_for_this_formation"]
    silent = [r for r in rows if r["how_the_source_wrote_it"] == "no_condition_adopted_for_this_formation"]
    r0 = rows[0]
    where = (f"GMA {r0['gma']}'s explanatory report, {r0['table']} — “{r0['caption'][:90]}"
             f"{'…' if len(r0['caption']) > 90 else ''}”")
    if not said:
        return (f" — and the county-scale table in {where} lists {cty} County with no adopted condition "
                f"on any of its {len(silent)} formations, which is the table saying so rather than the "
                f"county being absent from it")
    def one(r):
        part = f" {r['part']}" if r.get("part") else ""
        return f"{r['formation']}{part} {_feet(r['value'], r['how_the_source_wrote_it'])}"
    shown = "; ".join(one(r) for r in said[:MAX_FORMATIONS])
    more = f" and {len(said) - MAX_FORMATIONS} more" if len(said) > MAX_FORMATIONS else ""
    span = ""
    if r0.get("baseline_year") and r0.get("target_year"):
        span = f" over {r0['baseline_year']}–{r0['target_year']}"
    elif r0.get("target_year"):
        span = f" by {r0['target_year']}"
    rest = (f"; the table leaves {len(silent)} other formation{'s' if len(silent) != 1 else ''} with no "
            f"adopted condition here" if silent else "")
    disputed = ""
    if r0.get("baseline_is_disputed_in_the_report"):
        disputed = (" — and the report disagrees with its own caption about the baseline year, "
                    "so the span is left unstated rather than guessed")
    return (f" — and a condition adopted for {cty} County ITSELF, which TWDB's summary sheet does not "
            f"print: {r0['measure']} of {shown}{more}{span}{rest} ({where}){disputed}")


def area_wide(name) -> str:
    """'…the condition adopted here is area-wide: one figure for the whole of GMA 2 …'"""
    c = county(name)
    if not c or not c.get("area_wide"):
        return ""
    # THE MORE SPECIFIC EXTENT IS SHOWN FIRST. Uvalde carries four conditions
    # whose own report names Uvalde County and two adopted for a whole
    # management area it sits 7% inside; showing the management-area figures
    # first and hiding the county-named ones behind "and 4 more" would bury the
    # ones that actually describe the water under the tract.
    order = {"named_counties": 0, "each_county_in_the_gma": 1, "gma_wide_except": 2}
    rows = sorted(c["area_wide"], key=lambda r: order.get(r.get("extent"), 3))
    cty = re.sub(r"\s+county$", "", str(name).strip(), flags=re.I)
    parts = []
    for r in rows[:2]:
        share = r.get("share_of_county_in_the_gma")
        inpart = ""
        if share is not None and share < 0.995:
            inpart = f" (only {share:.0%} of {cty} County lies in GMA {r['gma']}, so it reaches that part)"
        parts.append(f"{r['aquifer']} — “{r['statement']}”{inpart}")
    more = f"; and {len(rows) - 2} more area-wide condition{'s' if len(rows) - 2 != 1 else ''}" if len(rows) > 2 else ""
    wording = rows[0].get("extent_wording")
    how = {
        "states_each_county_in_the_gma":
            ("stated by the management area as applying to EACH COUNTY in it, so these thresholds are "
             "the adopted condition here"),
        "names_the_counties_it_applies_to":
            ("stated for an area the management area's own report NAMES THIS COUNTY in; TWDB's summary "
             "sheet prints the condition with no geography at all"),
        "states_the_gma_except_named_counties":
            ("stated for the management area with named counties excluded, and this county is not one "
             "of them"),
    }.get(wording, "stated for the whole management area, so it is not broken out by county")
    lead = ("the adopted condition reaching {c} County NAMES IT" if wording == "names_the_counties_it_applies_to"
            else "the adopted condition reaching {c} County is AREA-WIDE").format(c=cty)
    # The no-apportioning caveat belongs only where a figure really is one
    # number for a whole area. A condition whose own report names this county is
    # not at risk of being divided among counties, and saying so there would
    # attach a warning to the case it does not describe.
    spread = any(r.get("extent") not in ("named_counties",) for r in rows)
    caveat = (". It is published as the area's own figure and NOT divided among the area's counties: an "
              "area average apportioned across them would be a number this project invented"
              if spread else "")
    return (f" \u2014 {lead}, {how}: " + " \u00b7 ".join(parts) + more + caveat)


def flow_conditions(name) -> str:
    """'…and a condition on FLOW rather than water level: at least 100 acre-feet …' or ''."""
    c = county(name)
    if not c:
        return ""
    rows = [r for r in (c.get("county_scale") or []) if r.get("units") == "acre-feet per month"]
    if not rows:
        return ""
    cty = re.sub(r"\s+county$", "", str(name).strip(), flags=re.I)
    r = rows[0]
    where = (f"at {r['named_feature']}" if r.get("named_feature")
             else "aggregated across the county rather than at any one spring or reach")
    more = f" and {len(rows) - 1} more like it" if len(rows) > 1 else ""
    return (f" \u2014 and a condition on FLOW rather than on water level, which is a different quantity "
            f"and is not comparable with the drawdown figures above: GMA {r['gma']} adopted, for "
            f"{cty} County on the {r['aquifer']}, \u201c{r['statement']}\u201d \u2014 {r['value']:,} "
            f"{r['units']} {where}{more} ({r['table']} of the management area's explanatory report). It is "
            f"a floor on how much the aquifer keeps discharging under the worst drought on record, which "
            f"constrains pumping upgradient of it; it is not a volume of water available to anyone")


def omitted_from_the_sheet(name) -> str:
    """'…and one half of it TWDB's summary sheet does not print …' or ''."""
    c = county(name)
    if not c:
        return ""
    hit = [r for r in (c.get("area_wide") or []) if r.get("not_in_the_summary_sheet")]
    if not hit:
        return ""
    return (" \u2014 and this is a condition TWDB's own per-GMA summary sheet does not carry: the sheet "
            "prints a shorter version of the same sentence, and the clause that reaches this county is "
            "only in the management area's explanatory report, read here")


def non_relevant(name) -> str:
    """'…the Edwards (BFZ) here is declared NON-RELEVANT for joint planning …' or ''.

    No condition adopted is a different answer from no condition found, and for a
    tract over the Edwards in Bexar County it is the answer that matters: there
    is nothing to comply with under joint planning, because the Authority that
    regulates it is exempt from that process by statute.
    """
    c = county(name)
    if not c or not c.get("non_relevant_via_district"):
        return ""
    rows = c["non_relevant_via_district"]
    cty = re.sub(r"\s+county$", "", str(name).strip(), flags=re.I)
    parts = []
    for r in rows[:2]:
        why = (r.get("justification") or "").split(";")[0].strip()
        parts.append(f"{r['aquifer']} under {r['authority']}"
                     + (f" \u2014 {why}" if why else ""))
    more = f"; and {len(rows) - 2} more" if len(rows) > 2 else ""
    return (f" \u2014 and an aquifer here with NO adopted condition at all, on purpose: GMA "
            f"{rows[0]['gma']} declared it NON-RELEVANT for joint planning, so none was required. "
            + " \u00b7 ".join(parts) + more
            + f". The designation names the authority rather than the county, which is why it reached "
              f"{cty} County only through that authority's own published extent. No adopted condition "
              f"is not the same as no condition found, and it does not mean the water is unregulated \u2014 "
              f"the authority's own rules still govern")


def not_bound(name) -> str:
    """'…GMA 14's adopted condition does not bind Harris County …'"""
    c = county(name)
    if not c or not c.get("not_bound"):
        return ""
    r = c["not_bound"][0]
    cty = re.sub(r"\s+county$", "", str(name).strip(), flags=re.I)
    return (f" — and a limit worth stating outright: {cty} County lies inside GMA {r['gma']} but is NOT "
            f"bound by the condition GMA {r['gma']} adopted, because the {r['not_bound_because']} that "
            f"regulates groundwater here was created by the Legislature to end or prevent subsidence and "
            f"the report says it is not bound by conditions adopted in joint planning. The district's own "
            f"regulatory programme is what applies")


def clause(name) -> str:
    """Everything the explanatory reports add for this county, or ''."""
    return (county_scale(name) + flow_conditions(name) + area_wide(name)
            + omitted_from_the_sheet(name) + not_bound(name) + non_relevant(name))


def line(name) -> str | None:
    """A standalone site line for a county the summary sheet never named.

    The desired-future-conditions line is built from TWDB's summary sheets, and
    for a county those sheets do not name it renders nothing at all. That is the
    case this exists for: the condition is real, adopted and quantified, and it
    is in the explanatory report underneath the summary.
    """
    body = clause(name)
    if not body:
        return None
    cty = re.sub(r"\s+county$", "", str(name).strip(), flags=re.I)
    m = meta()
    return (f"desired future conditions for {cty} County, from the management area's own explanatory report "
            f"(TWDB {m.get('cycle') or '2021 joint planning'}; TWDB's per-GMA summary sheet does not name this "
            f"county, so this comes from the report underneath it){body}"
            " — an adopted condition is the aquifer state the area's districts agreed to manage toward "
            "over decades, expressed as an average over an area: not a measurement at any well, not a permit, "
            "not a yield, and not what one tract will see")

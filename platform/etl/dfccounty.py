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
    rows = c["county_scale"]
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
    rows = c["area_wide"]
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
    how = ("stated by the management area as applying to EACH COUNTY in it, so these thresholds are the "
           "adopted condition here" if wording == "states_each_county_in_the_gma" else
           "stated for the whole management area, so it is not broken out by county")
    return (f" — the adopted condition reaching {cty} County is AREA-WIDE, {how}: "
            + " · ".join(parts) + more
            + ". It is published as the area's own figure and NOT divided among the area's counties: an "
              "area average apportioned across them would be a number this project invented")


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
    return county_scale(name) + area_wide(name) + not_bound(name)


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

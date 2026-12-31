#!/usr/bin/env python3
"""
criteria — an acquisition profile in plain words, screened over the whole
state, funnelled to the sites worth a memo:

    python3 criteria.py "Find 200-600 acre Texas properties within 3 miles of 345 kV, under 5% floodplain, an interstate within 15 miles, flat, outside city limits, for a 150 MW data center"
    python3 criteria.py --json profile.json

    12,147,932 parcels analysed  →  183 meet the hard requirements  →  42 qualified  →  11 Tier 1

Two halves. PARSE turns the sentence into a structured profile (acreage
range, voltage and distance, floodplain cap, interstate and rail distance,
grade, city limits, water and sewer, the target load and water, a region:
counties, "between San Antonio and Austin", "within 40 miles of Dallas",
"DFW", "near Marfa"). What it says with a "no" is read for what it is ("no
rail line within 2 miles", "not in Travis County") or named as not read, never
as asked for: sentence.py, which says how far that goes. What no rule reads is
named in the sentence's own words: leftover.py. It is a rule-based reader of
the vocabulary acquisition teams actually use, so the product works with no key.
The parsed profile is shown back to the user — what the engine understood is
never hidden.

FUNNEL runs the hard requirements as one DuckDB query over the Parquet
index (cad_local/index), then reads the matching parcels against the
readiness engine: QUALIFIED is every match that is not LIKELY NO-GO with a
readiness of 55 or more, TIER 1 is LIKELY GO or readiness 68 and above
(the best ten when fewer than five make it). The
answer carries the counts at each step and the Tier 1 sites with their
readiness, so a line like "this property ranks in the top 0.08% of Texas
parcels meeting Acme's criteria" is arithmetic, not marketing.
"""
from __future__ import annotations
import argparse, copy, functools, json, math, os, sys
from typing import NamedTuple
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import kept_patterns as re                                          # noqa: E402
import leftover                                                     # noqa: E402
import readiness as rd                                              # noqa: E402
import elecprovider                                                 # noqa: E402  (readiness puts its folder there)
from sentence import (LEAST, MOST, NEAR_MI, NUM as _NUM, OR_LESS, REGIONS, THINGS, USES, any_road,  # noqa: E402
                      Sentence,
                      berth_label, called, cities as _cities, county_names as _county_names, in_miles,
                      number as _n, place_at, places as _places, reach_label, side_label)

INDEX = os.path.join(ROOT, "cad_local", "index")
MI = 1609.344
TENURE_MAX = 7.5      # the tenure bracket reaches back to the 2019 StratMap roll; a longer hold is not measurable yet


def _ac(v: float) -> str:
    """Acres as they were said: "300", "2.5"."""
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def parse(text: str) -> dict:
    """The sentence → a profile. Every key the funnel reads, with None where
    the sentence said nothing; `understood` lists what was read, `ignored`
    what was not: requirements that no layer answers, and every part of the
    text that says nothing to the rules (leftover.py)."""
    return copy.deepcopy(_parsed(text))


@functools.lru_cache(maxsize=256)                                   # (a page asks for one text's reading several times)
def _parsed(text: str) -> dict:
    p, s = _read(text)
    leftover.unread(text, p, lambda t: _read(t)[0], s.met(p["counties"]))
    return p


def _read(text: str) -> tuple:
    """(the profile of a sentence by the rules alone, the Sentence that they read)."""
    s = Sentence(text); t, reach, asks, denies, rid = s.t, s.far.reach, s.asks, s.denies, s.rid
    p = {"text": text, "use": None, "load_mw": None, "water_afy": None, "acres_min": None, "acres_max": None,
         "transmission_max_mi": None, "transmission_min_kv": None, "substation_max_mi": None, "flood_max_pct": None, "floodway_max_pct": None, "exclude_floodway": True,
         "interstate_max_mi": None, "highway_max_mi": None, "exit_max_mi": None, "rail_max_mi": None, "airport_max_mi": None,
         "slope_max_pct": None, "min_tree_pct": None, "max_tree_pct": None, "pipeline_max_mi": None, "hospital_max_mi": None, "max_land_value": None, "min_school_rating": None, "exclude_etj": False, "require_oz": False, "exclude_nonattainment": False, "exclude_line": False, "exclude_pipelines": False, "exclude_wetlands": False, "exclude_critical_habitat": False, "exclude_edwards": False, "exclude_protected": False, "exclude_city_limits": False, "require_city_or_etj": False, "water_ccn_required": False, "sewer_ccn_required": False,
         "fiber_max_mi": None, "strong_water": False, "min_readiness": None, "counties": [], "bbox": None, "circle": None, "region_label": None,
         "single_owner": False, "min_tenure_years": None, "exclude_recent_buyers": False, "max_price_per_acre": None,
         "special_appraisal": None, "homestead": None, "structures": None,
         "strategy": None, "min_strategy_score": None, "strategy_strict": True, "understood": [], "ignored": [],
         **{f"{thing}_min_mi": None for thing in THINGS}, "away_from": None, "not_counties": [],
         "near_any": None, "near_or_counties": False, "sides": None}
    # the use
    for key, words in USES.items():                          # (all are asked, so that one said with a "no" is named)
        m = asks(rf"\b(?:{words})(?:\s+(?:is |are )?allowed\b)?")
        if m and not s.beside(m) and not p["use"]:
            p["use"] = key; p["understood"].append(f"use: {rd.TARGETS[key]['label']}")
    m = asks(_NUM + r"\s*\+?\s*mw\b")
    if m:
        p["load_mw"] = _n(m.group(1)); p["understood"].append(f"load {p['load_mw']:,.0f} MW")
    m = re.search(_NUM + r"\s*(?:acre-?\s?f(?:ee)?t|af)\s*(?:/|per|a)?\s*(?:yr|year)?", t)
    if m and "acre-f" in m.group(0) or (m and re.search(r"\baf\b", m.group(0))):
        p["water_afy"] = _n(m.group(1)); p["understood"].append(f"water {p['water_afy']:,.0f} acre-ft/yr")
    m = re.search(_NUM + r"\s*(?:mgd|million gallons)", t)
    if m:
        p["water_afy"] = round(_n(m.group(1)) * 1120.0); p["understood"].append(f"water {m.group(1)} MGD ≈ {p['water_afy']:,.0f} acre-ft/yr")
    # acreage
    # A RANGE IS THE MOST NATURAL WAY TO ASK AND THE EASIEST TO INVERT. This
    # read "40 to 80 acres" and "40-80 acres" and not "between 40 and 80 acres"
    # — where the fallback below then took the SECOND number as a floor, so a
    # buyer asking for 40 to 80 acres was shown 80 acres and up: everything
    # they excluded and none of what they asked for, reported back to them as
    # "80+ acres". "and" is only a range separator after "between", because
    # "300 acres and 345 kV within 3 miles" is not a range. The unit may also
    # appear on both numbers ("40 acres to 80 acres").
    _AC = r"(?:acre(?!-?\s?f(?:ee)?t)s?|ac\b)"
    m = (re.search(r"between\s+" + _NUM + r"\s*" + _AC + r"?\s*and\s*" + _NUM + r"\s*" + _AC, t)
         or re.search(_NUM + r"\s*" + _AC + r"?\s*(?:-|–|—|to)\s*" + _NUM + r"\s*" + _AC, t)
         or re.search(rf"{LEAST}\s*{_NUM}\s*{_AC}?\s*(?:,\s*)?(?:(?:and|but)\s+)?{MOST}\s*{_NUM}\s*{_AC}", t))
    if m:
        p["acres_min"], p["acres_max"] = _n(m.group(1)), _n(m.group(2)); p["understood"].append(f"{_ac(p['acres_min'])}-{_ac(p['acres_max'])} acres")
    else:
        m2 = re.search(rf"{MOST}\s*{_NUM}\s*-?{_AC}", t) or re.search(rf"{_NUM}\s*-?{_AC}{OR_LESS}", t)
        if m2:
            p["acres_max"] = _n(m2.group(1)); p["understood"].append(f"up to {_ac(p['acres_max'])} acres")
        t_min = t[:m2.start()] + " " + t[m2.end():] if m2 else t          # a ceiling's number is not also a floor
        m = re.search(rf"(?:{LEAST}|\bof)?\s*{_NUM}\s*\+?\s*-?{_AC}", t_min)
        if m:
            p["acres_min"] = _n(m.group(1)); p["understood"].append(f"{_ac(p['acres_min'])}+ acres")
    # A BOUND ASKED FOR AND NOT READ IS SAID OUT LOUD. "at least 300 and no
    # more than 600 acres" stated its ceiling in a form the fallback read and
    # its floor in one it did not, so the screen ran from nothing to 600 acres
    # and the understood line simply omitted the floor — a reader has to notice
    # an absence to catch it. The cue must sit in the same clause as the word
    # "acre", or "300 acres, under 5% floodplain" would report a phantom.
    for _clause in re.split(r"[;,]", s.left):
        if "acre" not in _clause and " ac " not in f" {_clause} ":
            continue
        # "no more than 50 acres" contains "more than", so the first version of
        # this line reported a missing FLOOR on a sentence that asked for a
        # ceiling — the same substring trap as "\b0 acres" inside "5.0 acres".
        # (and the cue has to be the acreage's: "300 acres under contract", "300 acres with under 5% floodplain")
        _its = r"\s*(?:-?\s*ac|(?:size|of|is|:)?\s*[\d,.]+\s*(?:-?\s*ac|and\b|to\b|-|$))"
        if p["acres_min"] is None and re.search(rf"(?:{LEAST}){_its}|or more\b", _clause):
            p["understood"].append("a lower acreage bound was asked for and not read — "
                                   "say it as a range (\"300 to 600 acres\")")
        if p["acres_max"] is None and re.search(rf"(?:{MOST}){_its}", _clause):
            p["understood"].append("an upper acreage bound was asked for and not read — "
                                   "say it as a range (\"300 to 600 acres\")")
    # power
    m = asks(_NUM + r"\s*-?\s*kv(?:\s+(?:transmission )?lines?)?")
    if m and (re.search(MOST + r"\s*$", t[:m.start()]) or re.match(OR_LESS, t[m.end():])):
        p["ignored"].append(" ".join(t[max(0, t.rfind(",", 0, m.start()) + 1):m.end()].split()[-4:]))
    elif m:
        p["transmission_min_kv"] = _n(m.group(1)); p["understood"].append(f"{p['transmission_min_kv']:,.0f} kV transmission")
    for thing in ("transmission", "substation"):
        if thing in reach:
            p[f"{thing}_max_mi"] = reach[thing]; p["understood"].append(reach_label(thing, reach[thing]))
    if asks(r"(?:three|3)[- ]?phase(?: power)?"):
        p["understood"].append("three-phase power (any parcel with a line within reach; not a screen)")
    # flood and terrain
    of = r"\s*(?:in the |of the |of |inside the )?"
    m = (re.search(rf"{MOST}\s*{_NUM}\s*%{of}(?:flood(?!way)|sfha)", t)
         or re.search(rf"flood(?!way)\w*(?: \w+)?\s*(?:of |share )?{MOST}\s*{_NUM}\s*%(?!\s*(?:tree|canopy|wooded"
                      r"|slope|grade))", t)
         or re.search(rf"{_NUM}\s*%{OR_LESS}{of}(?:flood(?!way)|sfha)", t))
    dry = re.search(rf"(?:{_NUM}\s*%|\b(?:most(?:ly)?|largely|mainly|(?:the )?majority|half))"
                    r"(?: of (?:it|the (?:tract|land|site|property|acreage)))?\s+"
                    r"(?:is |are |lies )?(?:outside(?: of)?|out of|off|free of|above|not in)\s+(?:the |a |any )?"
                    r"(?:100-?\s?year )?flood(?!way)", s.left)
    out = _n(dry[1] or 50) if dry else 100.0                 # ("90% out of the floodplain" is 10% in it)
    if m or out < 100:
        p["flood_max_pct"] = _n(m.group(1)) if m else 100 - out
        p["understood"].append(f"under {p['flood_max_pct']:g}% floodplain")
    elif rid("flood"):                                       # ("no floodway" is the floodway rule below)
        p["flood_max_pct"] = 1.0; p["understood"].append("no floodplain (under 1%)")
    # the regulatory floodway: every search screens a tract more than a quarter in the floodway out (the
    # default below); a sentence that says "no floodway" means none, and one that names a share takes it
    m = re.search(rf"{MOST}\s*{_NUM}\s*%{of}(?:regulatory )?floodway", t)
    if m:
        p["floodway_max_pct"] = _n(m.group(1)); p["understood"].append(f"under {p['floodway_max_pct']:g}% floodway")
    elif rid("floodway"):
        p["floodway_max_pct"] = 1.0; p["understood"].append("no regulatory floodway (under 1% of the tract)")
    if asks(r"\bflat\b|\bkeep it level\b|\blevel (?:ground|terrain|land|tract|site|lot|parcel|acreage|as a )"
            r"|(?:\b(?:be|is|are|very|fairly|pretty|mostly|nearly|relatively|reasonably|perfectly|completely|nice and)"
            r"|[,;]) level(?=\s*(?:$|[,;.]"
            r"|(?:and|or|but|with|enough|in|near)\b))"):
        p["slope_max_pct"] = 3.0; p["understood"].append("flat (mean grade under 3%)")
    m = (re.search(rf"{MOST}\s*{_NUM}\s*%\s*(?:slope|grade)", t)
         or re.search(rf"(?:slope|grade)s?\s*(?:of |is |are )?{MOST}\s*{_NUM}\s*%", t)
         or re.search(rf"(?:slope|grade)s?\s*(?:of |is |are )?{_NUM}\s*%{OR_LESS}", t)
         or re.search(rf"{_NUM}\s*%{OR_LESS}\s*(?:slope|grade)", t))
    if m:
        p["slope_max_pct"] = _n(m.group(1)); p["understood"].append(f"grade under {p['slope_max_pct']:g}%")
    # roads and rail
    for thing in ("interstate", "exit", "highway", "rail", "airport", "fiber", "pipeline", "hospital"):
        if thing in reach:
            p[f"{thing}_max_mi"] = reach[thing]
            p["understood"].append(reach_label(thing, reach[thing], t)
                                   + " (by drive time where the exit distance is not stamped)" * (thing == "exit"))
    for thing, miles in s.far.berth.items():
        p[f"{thing}_min_mi"] = miles; p["understood"].append(berth_label(thing, miles, "mi"))
    if p["interstate_max_mi"] is None and asks(
            r"interstate access|on the interstate|interstate frontage|(?:along|on|near|off|beside)\s+(?:the )?"
            r"(?:i-\d{1,3}|ih-?\d{1,3}|interstate \d{1,3})[cew]?\b"):
        p["interstate_max_mi"] = 5.0; p["understood"].append("interstate within 5 mi (the index measures the nearest interstate, not which one)")
    spur = asks(r"rail (?:spur|siding)|spur track|on the railroad")
    served = asks(r"rail (?:access|served|service)|rail-served")
    if p["rail_max_mi"] is None and spur:
        p["rail_max_mi"] = 0.5; p["understood"].append("a rail spur (rail within 0.5 mi)")
    elif p["rail_max_mi"] is None and served:
        p["rail_max_mi"] = 2.0; p["understood"].append("rail access (within 2 mi)")
    if p["highway_max_mi"] is None and asks(
            r"\b(?:on|fronting|frontage on|along)\s*(?:a |the )?(?:state |us |u\.s\. |farm[- ]to[- ]market )?highway"
            r"|highway frontage"):
        which = any_road("highway", t); p["highway_max_mi"] = 0.25
        p["understood"].append("highway frontage (within a quarter mile of a state highway"
                               + (which and "; " + which) + ")")
    if p["fiber_max_mi"] is None and asks(
            r"fiber(?:-| )?(?:served|available|service|to the block|on the block|lit)|(?:lit|dark) fiber"):
        p["fiber_max_mi"] = 0.5; p["understood"].append("a fiber-served block within 0.5 mi (FCC Form 477, June 2021)")
    # exclusions on the mapped layers; an unstamped parcel passes each, and the chip says so
    if rid("wetlands"):
        p["exclude_wetlands"] = True; p["understood"].append("no mapped wetland on the parcel or within 500 m of the centroid (NWI; unstamped parcels pass)")
    if rid("habitat"):
        p["exclude_critical_habitat"] = True; p["understood"].append("no designated critical habitat on the parcel (USFWS; unstamped parcels pass)")
    if rid("edwards"):
        p["exclude_edwards"] = True; p["understood"].append("outside the Edwards Aquifer recharge, contributing and transition zones (TCEQ)")
    if rid("protected"):
        p["exclude_protected"] = True; p["understood"].append("not inside a protected area (PAD-US; a park next door passes)")
    if p["pipeline_max_mi"]:
        asks(r"\bpipelines?")                                # (the distance wins, and a "no pipelines" is told)
    elif rid("pipelines"):
        p["exclude_pipelines"] = True; p["understood"].append("no mapped pipeline within a quarter mile of the centroid (RRC; unstamped parcels pass)")
    # entitlement, utilities, water
    if rid("city limits") or asks(r"\bunincorporated|\bnot incorporated"):
        p["exclude_city_limits"] = True; p["understood"].append("outside city limits")
    if asks(r"\b(?:inside|within|in)\s*(?:the )?(?:city limits|an? etj|etj)"):
        p["require_city_or_etj"] = True; p["understood"].append("inside a city or an ETJ")
    if rid("etj"):
        p["exclude_etj"] = True; p["understood"].append("outside every city's ETJ (the statutory ETJ; unstamped parcels pass)")
    if asks(r"\b(?:in|inside|within)\s*(?:an? |the )?(?:qualified )?opportunity zone|\bqoz\b"):
        p["require_oz"] = True; p["understood"].append("inside a Qualified Opportunity Zone (the Treasury designation)")
    if rid("nonattainment") or asks(r"\bin (?:an )?attainment\b"):
        p["exclude_nonattainment"] = True; p["understood"].append("outside every EPA nonattainment area (ozone and PM10)")
    m = asks(r"\b(?:school(?:s| district)?\s*(?:rated|rating|grade[d]?)(?: of)?"
             r"|(?:rated|grade[d]?)\s*(?:school(?: district)?)?)"
             r"\s*(?:at least |no (?:lower|less|worse) than |not (?:below|under|lower than|worse than) )?"
             r"(?:an? |the )?([abcd])\b")
    if m:
        p["min_school_rating"] = m.group(1).upper()
        p["understood"].append(f"school district rated {p['min_school_rating']} or better (TEA accountability; "
                               "unstamped parcels pass)")
    if rid("line"):
        p["exclude_line"] = True; p["understood"].append("no HV transmission line within 100 m of the centroid (HIFLD; a crossing is measured on the outline on the site page; unstamped parcels pass)")
    if asks(r"\bsewer(?!less)|wastewater"):
        p["sewer_ccn_required"] = True; p["understood"].append("sewer service area (CCN)")
    if asks(r"\b(?:public|municipal|utility|city|community)\s*water|\bwater (?:ccn|service)"
            r"|\bwater(?= (?:and|&) (?:sewer|wastewater)\b)|(?<=\bsewer and )water\b|(?<=\bsewer, )water\b"):
        p["water_ccn_required"] = True; p["understood"].append("water service area (CCN)")
    if asks(r"strong (?:ground)?water|good (?:ground)?water|water potential|productive aquifer"):
        p["strong_water"] = True; p["understood"].append("strong water (water readiness 60+)")
    if asks(r"single owner|(?<!than )\bone owner\b(?! or )"):
        p["single_owner"] = True; p["understood"].append("single owner preferred (every index row is one account; assemblage is not screened)")
    held = (r"(?:(?:held|owned)(?: by the same (?:owners?|family|people|folks))? (?:for )?"
            r"|\bowners? (?:of|for) |\bsame (?:owners?|family) (?:for )?)")
    m = asks(rf"{held}(?:{LEAST}\s*)?{_NUM}\s*(?:\+\s*)?years|{_NUM}\s*\+\s*years? (?:of )?(?:ownership|tenure)")
    short = re.search(rf"{held}{MOST}\s*{_NUM}\s*years?", t)
    if short:                                                # ("held less than 5 years": the rolls tell only a floor)
        p["ignored"].append(short[0])
    elif m:
        p["min_tenure_years"] = _n(m.group(1) or m.group(2))
        p["understood"].append(f"held {p['min_tenure_years']:g}+ years" + (f" (the roll history on hand reaches {TENURE_MAX:g} years: screened as the same owner on every StratMap roll on hand, "
                                                                          "back to 2019 in most counties and the county's oldest comparable roll elsewhere)"
                                                                          if p["min_tenure_years"] > TENURE_MAX else " (the same owner on the StratMap rolls that far back)"))
    if re.search(r"no recent (?:buyers|sales|purchases)|not recently sold|exclude recent", t):
        p["exclude_recent_buyers"] = True; p["understood"].append("no recent buyers (the roll's fact)")
    ag = (r"ag(?:ricultural)?[ -](?:exempt(?:ion)?|valuation|appraisal|use)|open[ -]space appraisal|1-d-1"
          r"|productivity (?:value|appraisal)")
    under = asks(ag)
    if rid("ag") or not under and denies(ag):                # ("no ag exemption", and "not under ag valuation")
        p["special_appraisal"] = "none"; p["understood"].append("no open-space (1-d-1) appraisal, so no rollback tax on a change of use (the district's roll where its export is on hand; unstamped parcels pass)")
    elif under:
        p["special_appraisal"] = "open-space"; p["understood"].append("under open-space (1-d-1) appraisal — the \"ag exemption\" (the district's roll where its export is on hand)")
    # (the tax status; "land for a homestead" is a wish to live there)
    homestead = asks(r"homestead(?:ed\b| (?:tax )?exempt)|\bresidence homesteads?\b"
                     r"|(?:^ ?|(?<=[,;.] )|(?<=\bwith )|(?<=\band )|(?<=\bbut )|(?<=\bor ))(?:an? |the )?homesteads?"
                     r"(?=\s*(?:$|[,;.]|(?:and|or|but|on)\b))")
    if rid("homestead") or not homestead and denies(r"homestead"):
        p["homestead"] = False; p["understood"].append("no residence homestead on the account (the district's roll where its export is on hand; unstamped parcels pass)")
    elif homestead:
        p["homestead"] = True; p["understood"].append("a residence homestead on the account (the district's roll where its export is on hand)")
    bare = (r"\bvacant\b|\bunimproved|nothing built|\braw land\b|\bundeveloped\b|\bnot (?:yet )?developed\b"
            r"|\bgreenfield\b|\bempty (?:land|lots?|parcels?|tracts?|ground|acreage|property)\b")
    built = (r"\bimproved\b(?! (?:(?:and|native|coastal|bermuda|hay) ){0,2}(?:pastures?|grass(?:es)?|roads?|access)\b)"
             r"|existing (?:buildings?|structures?|improvements?)"
             r"|with (?:a |an )?(?:building|structure|warehouse|plant|house)|built on")
    vacant, improved = asks(bare), asks(built)
    if vacant and improved:
        s.vague.append(f"{vacant[0]} or {improved[0]}")
    elif vacant or rid("structures") or not improved and denies(built):
        denies(built)                                        # ("vacant, no existing buildings" says it twice)
        p["structures"] = False; p["understood"].append("no mapped building footprint within a parcel-sized circle of the centroid (Overture footprints where the pass has run; unstamped parcels pass)")
    elif improved or denies(rf"(?:{bare})(?!\s+(?:building|house|home|lot|structure|road))"):
        denies(bare)                                         # ("existing buildings, not vacant"; "no vacant buildings")
        p["structures"] = True; p["understood"].append("a mapped building footprint within a parcel-sized circle of the centroid (Overture footprints where the pass has run)")
    each = rf"{_NUM}\s*(?:k|,000)?\s*(?:/|per|an)\s*{_AC}"
    m = re.search(rf"{MOST}\s*\$?{each}", t) or re.search(rf"\${each}{OR_LESS}", t)
    if m:
        v = _n(m.group(1)); v = v * 1000 if "k" in m.group(0) else v
        p["max_price_per_acre"] = v; p["understood"].append(f"assessed land under ${v:,.0f}/acre")
    money = t[:m.start()] + " , " + t[m.end():] if m else t  # (a price in all may stand beside one an acre)
    total = (rf"\${_NUM}\s*(m{{1,2}}\b|mil(?:lion)?\b|k\b|thousand)?"
             r"(?!\s*(?:(?:/|per|an)\s*(?:ac|sq|sf|f)|psf)|[\d,.]*\d|\w)")
    m = (re.search(rf"(?:{MOST}|budget(?: of)?|for)\s*{total}", money)
         or re.search(rf"{total}(?:{OR_LESS}|\s*budget)", money))
    if m:
        p["max_land_value"] = v = _n(m.group(1)) * {"": 1, "k": 1e3, "thousand": 1e3}.get(m.group(2) or "", 1e6)
        p["understood"].append(f"assessed land value under ${v:,.0f} (the roll's figure; the asking price is the "
                               "owner's)")
        money = money[:m.start()] + " , " + money[m.end():]
    for m in re.finditer(rf"(?:{LEAST}\s*)?\${_NUM}(?:\s*(?:-|to)\s*\$?{_NUM})?(?:\s*(?:m{{1,2}}\b|mil(?:lion)?\b|k\b"
                         r"|thousand))?(?:\s*(?:/|per|an)\s*(?:ac(?:re)?|sq\.? ?f\w+|sf|f\w+)\b|\s*psf)?", money):
        p["ignored"].append(m[0].strip())
    # where — a "between A and B" or "within N miles of X" phrase is consumed before
    # the region words are read, so "between San Antonio and Austin" is a band, not
    # also the Austin counties; and so is a place to be kept out of ("not in Travis County")
    cities = _places()
    if s.between:
        a, b = (cities[name] for name in s.between)
        pad = 25 * MI / 111320.0
        p["bbox"] = [min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, max(a[0], b[0]) + pad, max(a[1], b[1]) + pad]
        p["region_label"] = f"between {s.between[0].title()} and {s.between[1].title()} (a 25-mile band)"
        p["understood"].append(p["region_label"])
    near = s.far.near or [(name, NEAR_MI) for name in s.near]
    if near:                                                 # (several: near any of them)
        said = " or ".join(f"within {in_miles(miles)} of {called([name for name, far in near if far == miles])}"
                           for miles in dict.fromkeys(far for _, far in near)) + " (no distance named)" * bool(s.near)
        spots = [[*cities[name][:2], miles] for name, miles in near]
        if p["bbox"]:
            p["ignored"].append(said)
        else:
            said = "or " * s.either + said
            p["circle"], p["near_any"] = (None, spots) if spots[1:] or s.either else (spots[0], None)
            p["near_or_counties"] = s.either; p["region_label"] = said
            p["understood"] += [said][s.either:]             # (told behind the counties that would do as well)
    if s.far.away:
        p["away_from"] = [[*cities[name][:2], miles] for name, miles in s.far.away]
        p["understood"] += [f"at least {in_miles(miles)} from {called([name])}" for name, miles in s.far.away]
    if s.sides:
        p["sides"] = [list(x) for x in s.sides]; p["understood"] += [side_label(*x) for x in s.sides]
    p["counties"] = list(dict.fromkeys([*s.counties, *(c for key in s.regions for c in REGIONS[key])]))
    p["understood"] += [f"{c} County" for c in dict.fromkeys(s.counties)]
    label = [key.upper() if key == "dfw" else key.title() for key in s.regions]
    p["understood"] += [f"region: {name} ({len(REGIONS[key])} counties)" for name, key in zip(label, s.regions)]
    p["understood"] += [p["region_label"]] if p["near_or_counties"] else []
    p["region_label"] = p["region_label"] or " or ".join(label) or None
    for said, names in s.kept_out:
        if p["counties"] and set(p["counties"]) <= set(names):
            p["ignored"].append(said)                        # "in Travis County, not in Austin": it would find nothing
        else:
            p["not_counties"] += [c for c in names if c not in p["not_counties"]]; p["understood"].append(said)
    # tree cover: "wooded" and "cleared" on NLCD's tree share in a parcel-sized window
    wood = r"\bwooded\b|\btimbered\b|\bforested\b|heavily treed|(?<!no )tree cover(?:ed)?\b(?!\s*\d)|\btimberland\b"
    clear = (r"\bcleared\b|\bopen (?:land|ground|pasture|fields?|prairie)\b|\bpasture(?:land)?\b|\bcropland\b"
             r"|\bfarmland\b|\btreeless\b|\bno (?:trees|tree cover)\b(?! needed| required)|\bfew trees\b")
    either = re.search(rf"(?:{wood}) or (?:{clear})|(?:{clear}) or (?:{wood})", t)
    share, cover = rf"\s*{_NUM}\s*%", r"\s*(?:of the land |of it )?(?:tree|canopy|wooded|timber|forest)"
    trees = r"(?:trees?|canopy|wooded)(?: cover)? (?:of |is )?"
    most = re.search(rf"{MOST}{share}{cover}|{trees}{MOST}{share}", t)
    least = re.search(rf"(?:{LEAST})?{share}{cover}|{trees}{LEAST}{share}", t)
    if most:
        p["max_tree_pct"] = _n(most[1] or most[2])
        p["understood"].append(f"no more than {p['max_tree_pct']:g}% tree cover")
    elif least:
        p["min_tree_pct"] = _n(least[1] or least[2])
        p["understood"].append(f"at least {p['min_tree_pct']:g}% tree cover")
    elif either:
        s.vague.append(either[0])
    elif asks(wood):
        p["min_tree_pct"] = 50.0; p["understood"].append("wooded (tree cover 50%+ in a parcel-sized window, NLCD 2021; unstamped parcels pass)")
    elif asks(clear):
        denies(wood)                                         # ("cleared, not wooded" says it twice)
        p["max_tree_pct"] = 20.0; p["understood"].append("open ground (tree cover under 20% in a parcel-sized window, NLCD 2021; unstamped parcels pass)")
    elif denies(wood + r"|\b(?:woods|timber|(?<!national )(?<!state )forests?)\b"):
        p["max_tree_pct"] = 50.0; p["understood"].append("not wooded (tree cover 50% or less in a parcel-sized window, "
                                                         "NLCD 2021; unstamped parcels pass)")
    # (which may be a few acres of them)
    elif few := asks(r"\b(?:woods|timber|(?<!national )(?<!state )forests?|(?:live )?oaks|pines|cedars|hardwoods?"
                     r"|pecans|mesquite)\b"):
        s.vague.append(few[0])
    # the develop-and-sell-lots strategy and its score (strategyscore.py): a land
    # developer's question, ranked on the lot-yield engine's score rather than on
    # readiness. "above 85" is strict — 85.0 does not pass — and "at least" is not.
    if asks(r"develop(?:ing)?\s*(?:and|&)\s*sell(?:ing)?\s*(?:the\s*)?lots|lot development|subdivide and sell"
            r"|sell(?:ing)? lots|develop[- ]and[- ]sell"):
        p["strategy"] = "develop_and_sell_lots"; p["understood"].append("strategy: develop and sell lots (ranked by its score)")
    m = (re.search(r"(?:score[sd]?|scoring|rated)\s*(?:is\s*|of\s*)?(strictly above|above|over|greater than|more than|higher than|>=|>|at least|no less than|minimum(?: of)?)\s*" + _NUM, t)
         or re.search(r"(strictly above|above|over|at least|more than)\s*" + _NUM + r"\s*(?:/\s*100\s*)?(?:on the |for |in the )?(?:develop|lot|strategy)", t))
    if m and (p["strategy"] or re.search(r"develop|lot", t)):
        p["strategy"] = p["strategy"] or "develop_and_sell_lots"
        p["min_strategy_score"] = _n(m.group(2))
        p["strategy_strict"] = m.group(1) not in (">=", "at least", "no less than") and not m.group(1).startswith("minimum")
        p["understood"].append(f"develop-and-sell-lots score {'above' if p['strategy_strict'] else 'at least'} {p['min_strategy_score']:g}")
    if p["strategy"]:
        # The strategy carries its own floodway gate (over half the tract blocks it,
        # landspec FLOODWAY_DOMINANT), so the search's default quarter-floodway
        # pre-screen would drop parcels the score would rank. A stated floodway cap
        # still applies.
        p["exclude_floodway"] = False
    if p["strategy"] and not p["use"]:
        p["use"] = "residential"; p["understood"].append("use: master-planned residential (readiness shown beside the strategy score)")
    # what looked like a requirement and was not read: no stamped layer answers it, or the sentence says it with a "no"
    # that no rule can read, and the chip says so
    p["ignored"] += s.unread()
    p["ignored"] += s.named(p)
    p["ignored"] += s.unknown(p["ignored"] + p["understood"])
    p["ignored"] += s.figures(p)
    power = ("transmission_max_mi", "transmission_min_mi", "transmission_min_kv", "substation_max_mi",
             "substation_min_mi", "load_mw", "exclude_line")
    begun = [m.start() for m in re.finditer(r"\b(?=\w)", t)]    # (one pattern a word would crowd out re's 512)
    for word in ("shape", "contiguous", "easement", "mortgage", "zoned", "zoning", "for sale", "listed", "asking",
                 "mineral", "hoa", "helipad", "airstrip", "elevation", "paved", "gravel", "deed restriction",
                 "covenant", "survey", "title", "view", "fence", "barn", "irrigat", "crop", "hunting", "lease", "rent",
                 "cap rate", "owner financ", "seller financ", "opportunity zone", "restriction", "flood", "wetland",
                 "habitat", "edwards", "attainment", "protected", "school", "score", "recent", "same owner", "years",
                 "wells", "encumbr", "tenant", "annex", "unrestricted", "neighbor", "off market", "off-market",
                 "unsewered", "unzoned", "natural gas", "gas supply", "groundwater", "creek", "river", "lake", "pond",
                 "soil", "road frontage",
                 "utilities", "corner lot", "phase power", "trade zone", "subdivid",
                 *(() if p["homestead"] is not None else ("homestead",)),
                 *(() if p["highway_max_mi"] else ("frontage",)),
                 *(() if p["min_tenure_years"] else ("long held", "long-held", "long time own", "long-time own",
                                                     "longtime own", "long term own", "long-term own", "long owner",
                                                     "held since", "same family")),
                 *(() if p["water_ccn_required"] or p["water_afy"] else ("water",)),
                 *(() if p["require_city_or_etj"] else ("etj", "city limits")),
                 *(() if p["slope_max_pct"] else ("slope", "steep")),
                 *(() if p["slope_max_pct"] or p["min_school_rating"] else ("grade",)),
                 *(() if any(p[k] for k in power) else ("power", "electric")),
                 *(() if p["min_tree_pct"] or p["max_tree_pct"] else ("wooded", "tree")),
                 *(() if p["structures"] is not None else ("house", "building", "structure", "improvement"))):
        if any(t.startswith(word, at) for at in begun) and not any(
                word in u.lower() for u in p["understood"] + p["ignored"]):
            p["ignored"].append(word)
    where = s.nowhere(p)
    p["ignored"] = s.as_typed([x for x in p["ignored"] if not any(x in y for y in where)] + where)
    p["use_stated"] = bool(p["use"])
    if not p["use"]:
        p["use"] = "industrial"; p["understood"].append("use not stated — screened as industrial")
    return p, s


def inside(p: dict, area: dict) -> None:
    """The profile with the map's own area ({"bbox"} or {"circle"}) in place of the one that its sentence drew, chip
    and all. A county list is narrowed by it, and so are its side and the places that would do as well ("Dallas or
    Waco")."""
    p["bbox"], p["circle"] = (list(area[k]) if area.get(k) else None for k in ("bbox", "circle")); gone = []
    if not p.get("near_or_counties"):
        p["near_any"] = None; gone.append(p.get("region_label"))
    if p.get("sides") and not p.get("counties"):
        gone += [side_label(*x) for x in p["sides"]]; p["sides"] = None
    p["understood"] = [x for x in p["understood"] if x not in gone]


def read_otherwise(was: dict | None, now: dict) -> str:
    """Whether a sentence asks for something else by `now` than by `was`, the reading of it that a saved search or a
    project keeps and that an older reader may have made: what it no longer asks for and what it does, in a line."""
    unasked = parse("") if was else {}
    def asked(p):
        return {k: sorted(v) if k in ("counties", "not_counties") else v
                for k in unasked if k not in ("text", "understood", "ignored", "region_label", "use")
                for v in [p.get(k, unasked[k])]} | {"use": p.get("use") if p.get("use_stated") else None}
    if not was or asked(was) == asked(json.loads(json.dumps(now))):
        return ""
    before, after = ([x for x in p.get("understood") or [] if not re.search("not stated|not read|workspace default", x)]
                     for p in (was, now))
    told = (("no longer asked: ", [x for x in before if x not in after]),
            ("asked now: ", [x for x in after if x not in before]))
    return "; ".join(head + ", ".join(said) for head, said in told if said) or _moved(_points(was), _points(now))


def _points(p: dict) -> list:
    """The points (lon, lat) that a profile measures from: of its circles, of the places to keep away from, of a side of
    one, and the corners of the band between two."""
    return [tuple(x[a:a + 2]) for k, at in (("circle", [0]), ("near_any", [0]), ("away_from", [0]), ("sides", [2]),
                                            ("bbox", [0, 2]))
            for x in ([p[k]] if k in ("circle", "bbox") and p.get(k) else p.get(k) or []) for a in at]


def _moved(was: list, now: list) -> str:
    """The line on a search whose words ask for the same and whose places are measured from other points than before."""
    far = max((math.hypot((b[0] - a[0]) * math.cos(math.radians(a[1])), b[1] - a[1]) * 69.05
               for a, b in zip(was, now)), default=0.0)
    if len(was) != len(now) or far < 0.05:                   # (264 feet: the same place, drawn anew)
        return ""
    return ("distances to the places that it names run from the middle of their land now, up to "
            f"{far:.1f} miles from the points used before")


def target_of(p: dict) -> dict:
    t = dict(rd.TARGETS[p["use"]], use=p["use"])
    if p.get("load_mw"):
        t["load_mw"] = p["load_mw"]
    if p.get("water_afy"):
        t["water_afy"] = p["water_afy"]
    lo = p.get("acres_min") or t["acres"][0]; hi = p.get("acres_max") or max(t["acres"][1], lo * 3)
    t["acres"] = (lo, hi)
    return t


NUMERIC_TERMS = ("acres_min", "acres_max", "transmission_max_mi", "transmission_min_kv", "substation_max_mi", "flood_max_pct", "floodway_max_pct",
                 "interstate_max_mi", "highway_max_mi", "rail_max_mi", "airport_max_mi", "fiber_max_mi", "exit_max_mi",
                 "slope_max_pct", "min_tenure_years", "max_price_per_acre", "pipeline_max_mi", "hospital_max_mi", "max_land_value", "min_tree_pct", "max_tree_pct",
                 "min_strategy_score", *(f"{thing}_min_mi" for thing in THINGS))
STRATEGIES = {"develop_and_sell_lots": ("score.dsl", "develop-and-sell-lots score")}
# ONE ACREAGE FOR EVERY SCREEN. The acquisition acreage county_inventory stamps
# (the district's legal acreage where recorded, else the mapped polygon); where
# a county has not been stamped it is the polygon, as before. The search, the
# site page and the memo all read this, and the polygon stays beside it.
ACRES = 'coalesce("parcel.acquisition_acres", "parcel.gross_acres")'
# A profile can ask for the larger of the two instead (acres_basis "either"): a tract counts when the district's legal
# acreage or its drawn outline reaches the floor. The developer presentation uses it, at the developer's request; the
# page still shows both figures and says when they disagree. An outline more than half again the roll's figure is not
# counted: past that it is more often a merged or a neighbour's polygon than the account's own drawing (Gillespie's index
# carries 3,000-5,000-acre polygons for accounts whose own outlines, and rolls, are 500-1,100 acres).
ACRES_EITHER = ('greatest(coalesce("parcel.acquisition_acres", 0), case when "parcel.acquisition_acres" is null '
                'or "parcel.gross_acres" <= 1.5 * "parcel.acquisition_acres" then coalesce("parcel.gross_acres", 0) else 0 end)')


def acres_of(rec: dict):
    """The same acreage for a row in Python: acquisition acres, else the polygon."""
    v = rec.get("parcel.acquisition_acres")
    return v if v is not None else rec.get("parcel.gross_acres")


def _numeric_profile(p: dict) -> dict:
    """The profile's numbers as floats, and nothing else, before they are
    written into SQL. parse() only ever produces numbers, but where_sql is
    the one place the index is queried with text from outside, so a profile
    handed in by any other caller is checked here rather than trusted."""
    out = dict(p)
    for k in NUMERIC_TERMS:
        if out.get(k) is not None:
            try:
                out[k] = float(out[k])
            except (TypeError, ValueError):
                raise ValueError(f"profile term {k} must be a number, not {out[k]!r}") from None
    for k, n in (("bbox", 4), ("circle", 3)):
        if out.get(k):
            vals = list(out[k])
            if len(vals) != n:
                raise ValueError(f"profile term {k} needs {n} numbers")
            out[k] = tuple(float(v) for v in vals)
    for k, n in (("away_from", 3), ("near_any", 3), ("sides", 4)):
        if out.get(k):
            if any(len(c) != n for c in out[k]):
                raise ValueError(f"each place of the profile's {k} needs {n} numbers")
            out[k] = [tuple(float(v) for v in c) for c in out[k]]
    for k in ("counties", "not_counties"):
        if out.get(k):
            out[k] = [str(c) for c in out[k]]
    return out


class Term(NamedTuple):
    """One hard requirement. `label` is the words a person reads, `sql` the predicate that decides
    it, `value` the parcel's own figure to print beside it, `gap` how far the parcel falls short in
    `unit` — positive when the requirement is not met, so the smallest gap is the nearest miss —
    and `scale` the figure the ask named, against which a gap is near or far: ten acres short of 500
    is near, ten acres short of 12 is not. A requirement with no distance in it (on protected land or
    not, in this county or not) has no gap, and a parcel that fails it fails by no measurable
    amount."""
    label: str
    sql: str
    value: str | None = None
    gap: str | None = None
    unit: str = ""
    scale: float = 0.0


def _in_circle(cx: float, cy: float, r: float) -> str:
    """The predicate of a tract within r miles of a point."""
    ky = 110540.0; kx = 111320.0 * math.cos(math.radians(cy))
    return (f'(("location.lon" - {cx}) * {kx}) * (("location.lon" - {cx}) * {kx}) '
            f'+ (("location.lat" - {cy}) * {ky}) * (("location.lat" - {cy}) * {ky}) <= {(r * MI) ** 2}')


def terms(p: dict) -> list:
    """The hard requirements one at a time: a plain-language label, the SQL that decides it, and
    (where there is one) the parcel's own figure to print beside it. `where_sql` joins them; the
    explain route asks each of them about a single parcel, which is how the portal can say why a
    named tract did not come up. NULL is 'unmeasured' and is excluded by a distance cap (a cap must
    be met, not unknown) but kept by a flood cap (no flood layer reads as 0)."""
    either = p.get("acres_basis") == "either"
    A = ACRES_EITHER if either else ACRES
    on = " (the roll's acreage or the drawn outline's)" if either else ""
    p = _numeric_profile(p)
    t: list = [("the parcel has a location in the index", '"location.lon" is not null', None)]
    if p.get("acres_min"):
        t.append((f'at least {_ac(p["acres_min"])} acres{on}', f'{A} >= {p["acres_min"]}', A,
                  f'{p["acres_min"]} - {A}', "acres", p["acres_min"]))
    if p.get("acres_max"):
        t.append((f'no more than {_ac(p["acres_max"])} acres{on}', f'{A} <= {p["acres_max"]}', A,
                  f'{A} - {p["acres_max"]}', "acres", p["acres_max"]))
    if p.get("transmission_max_mi"):
        t.append((f'high-voltage transmission within {p["transmission_max_mi"]:g} miles', f'"parcel.grid_hv_m" <= {p["transmission_max_mi"] * MI}', f'"parcel.grid_hv_m" / {MI}',
                  f'"parcel.grid_hv_m" / {MI} - {p["transmission_max_mi"]}', "miles", p["transmission_max_mi"]))
    if p.get("transmission_min_kv"):
        t.append((f'that line at {p["transmission_min_kv"]:g} kV or above', f'"parcel.grid_hv_kv" >= {p["transmission_min_kv"]}', '"parcel.grid_hv_kv"',
                  f'{p["transmission_min_kv"]} - "parcel.grid_hv_kv"', "kV", p["transmission_min_kv"]))
    if p.get("substation_max_mi"):
        t.append((f'a substation within {p["substation_max_mi"]:g} miles', f'"parcel.substation_m" <= {p["substation_max_mi"] * MI}', f'"parcel.substation_m" / {MI}',
                  f'"parcel.substation_m" / {MI} - {p["substation_max_mi"]}', "miles", p["substation_max_mi"]))
    if p.get("flood_max_pct") is not None:
        t.append((f'no more than {p["flood_max_pct"]:g}% in the 100-year floodplain', f'coalesce("parcel.sfha_fraction", 0) <= {p["flood_max_pct"] / 100.0}', '100 * coalesce("parcel.sfha_fraction", 0)',
                  f'100 * coalesce("parcel.sfha_fraction", 0) - {p["flood_max_pct"]}', "points", p["flood_max_pct"]))
    if p.get("floodway_max_pct") is not None:
        t.append((f'no more than {p["floodway_max_pct"]:g}% in the floodway', f'coalesce("parcel.floodway_fraction", 0) <= {p["floodway_max_pct"] / 100.0}', '100 * coalesce("parcel.floodway_fraction", 0)',
                  f'100 * coalesce("parcel.floodway_fraction", 0) - {p["floodway_max_pct"]}', "points", p["floodway_max_pct"]))
    elif p.get("exclude_floodway"):
        t.append(("not floodway-dominated", 'coalesce("parcel.floodway_fraction", 0) < 0.25', '100 * coalesce("parcel.floodway_fraction", 0)',
                  '100 * coalesce("parcel.floodway_fraction", 0) - 25', "points", 25.0))
    for key, col, word in (("interstate_max_mi", "parcel.interstate_m", "an interstate"), ("highway_max_mi", "parcel.highway_m", "a state highway"),
                           ("rail_max_mi", "parcel.rail_m", "a rail line"), ("airport_max_mi", "parcel.airport_m", "an airport"), ("fiber_max_mi", "parcel.fiber_m", "mapped fiber")):
        if p.get(key):
            t.append((f'{word} within {p[key]:g} miles', f'"{col}" <= {p[key] * MI}', f'"{col}" / {MI}',
                      f'"{col}" / {MI} - {p[key]}', "miles", p[key]))
    if p.get("exit_max_mi"):
        # the exit distance is stamped where the highway pass has run since the
        # interchange layer; elsewhere the drive-time pass's minutes to the
        # nearest exit stand in, at 40 mph (1.5 minutes a mile)
        t.append((f'a freeway exit within {p["exit_max_mi"]:g} miles',
                  f'("parcel.interchange_m" <= {p["exit_max_mi"] * MI} or ("parcel.interchange_m" is null and "parcel.drive_exit_min" <= {p["exit_max_mi"] * 1.5}))',
                  f'coalesce("parcel.interchange_m" / {MI}, "parcel.drive_exit_min" / 1.5)',
                  f'coalesce("parcel.interchange_m" / {MI}, "parcel.drive_exit_min" / 1.5) - {p["exit_max_mi"]}', "miles", p["exit_max_mi"]))
    if p.get("slope_max_pct") is not None:
        t.append((f'slope no steeper than {p["slope_max_pct"]:g}%', f'coalesce("parcel.dem_slope_pct", "parcel.soil_slope_pct", 0) <= {p["slope_max_pct"]}', 'coalesce("parcel.dem_slope_pct", "parcel.soil_slope_pct", 0)',
                  f'coalesce("parcel.dem_slope_pct", "parcel.soil_slope_pct", 0) - {p["slope_max_pct"]}', "points", p["slope_max_pct"]))
    if p.get("hospital_max_mi"):
        t.append((f'a hospital within {p["hospital_max_mi"]:g} miles', f'"parcel.hospital_m" <= {p["hospital_max_mi"] * MI}', f'"parcel.hospital_m" / {MI}',
                  f'"parcel.hospital_m" / {MI} - {p["hospital_max_mi"]}', "miles", p["hospital_max_mi"]))
    if p.get("min_tree_pct") is not None:
        t.append((f'at least {p["min_tree_pct"]:g}% tree cover', f'("parcel.tree_pct" is null or "parcel.tree_pct" >= {p["min_tree_pct"]})', '"parcel.tree_pct"',
                  f'{p["min_tree_pct"]} - "parcel.tree_pct"', "points", p["min_tree_pct"]))
    if p.get("max_tree_pct") is not None:
        t.append((f'no more than {p["max_tree_pct"]:g}% tree cover', f'("parcel.tree_pct" is null or "parcel.tree_pct" <= {p["max_tree_pct"]})', '"parcel.tree_pct"',
                  f'"parcel.tree_pct" - {p["max_tree_pct"]}', "points", p["max_tree_pct"]))
    if p.get("exclude_etj"):
        t.append(("outside every city's extraterritorial jurisdiction", 'upper(coalesce("parcel.etj_of", \'NONE\')) = \'NONE\'', None))
    if p.get("require_oz"):
        t.append(("inside an Opportunity Zone", 'upper(coalesce("parcel.opportunity_zone", \'NONE\')) <> \'NONE\'', None))
    if p.get("exclude_nonattainment"):
        t.append(("outside an EPA nonattainment area", 'upper(coalesce("parcel.nonattainment", \'NONE\')) = \'NONE\'', None))
    if p.get("min_school_rating") in ("A", "B", "C", "D"):
        _ok = "ABCD"[: "ABCD".index(p["min_school_rating"]) + 1]
        t.append((f'a school district rated {p["min_school_rating"]} or better', '("parcel.school_rating" is null or "parcel.school_rating" in (' + ",".join("'" + r + "'" for r in _ok) + '))', None))
    if p.get("exclude_line"):
        t.append(("no transmission line crossing the tract", 'coalesce("parcel.grid_hv_m", 1e9) > 100', f'"parcel.grid_hv_m" / {MI}'))
    if p.get("max_land_value"):
        t.append((f'assessed land value no more than ${p["max_land_value"]:,.0f}', f'("parcel.land_value" is null or "parcel.land_value" <= {p["max_land_value"]})', '"parcel.land_value"',
                  f'"parcel.land_value" - {p["max_land_value"]}', "dollars", p["max_land_value"]))
    if p.get("pipeline_max_mi"):
        t.append((f'a pipeline within {p["pipeline_max_mi"]:g} miles', f'"parcel.pipeline_m" <= {p["pipeline_max_mi"] * MI}', f'"parcel.pipeline_m" / {MI}',
                  f'"parcel.pipeline_m" / {MI} - {p["pipeline_max_mi"]}', "miles", p["pipeline_max_mi"]))
    elif p.get("exclude_pipelines"):
        t.append(("no pipeline crossing the tract", 'coalesce("parcel.pipeline_m", 1e9) > 400', f'"parcel.pipeline_m" / {MI}'))
    if p.get("exclude_wetlands"):
        t.append(("no mapped wetland on or beside the tract", 'coalesce("parcel.wetland_acres", 0) = 0 and coalesce("parcel.wetlands_500m", 0) = 0', '"parcel.wetland_acres"'))
    if p.get("exclude_critical_habitat"):
        t.append(("outside designated critical habitat", '"parcel.critical_habitat" is null', None))
    if p.get("exclude_edwards"):
        t.append(("outside the Edwards Aquifer zone", '"parcel.edwards_zone" is null', None))
    if p.get("exclude_protected"):
        t.append(("not inside protected land", 'coalesce("parcel.protected_area_m", 1e9) > 0', None))
    if p.get("exclude_city_limits"):
        t.append(("outside city limits", '(upper("parcel.in_city") = \'NONE\' or "parcel.in_city" is null)', None))
    if p.get("require_city_or_etj"):
        t.append(("inside a city or its extraterritorial jurisdiction", '(upper(coalesce("parcel.in_city", \'NONE\')) <> \'NONE\' or upper(coalesce("parcel.etj_of", \'NONE\')) <> \'NONE\')', None))
    if p.get("water_ccn_required"):
        t.append(("inside a water CCN", 'upper(coalesce("parcel.water_ccn", \'NONE\')) <> \'NONE\'', None))
    if p.get("sewer_ccn_required"):
        t.append(("inside a sewer CCN", 'upper(coalesce("parcel.sewer_ccn", \'NONE\')) <> \'NONE\'', None))
    if p.get("min_tenure_years"):
        t.append((f'held {min(p["min_tenure_years"], TENURE_MAX):g}+ years by the same owner', tenure_sql(min(p["min_tenure_years"], TENURE_MAX)), '"ownership.tenure_min_years"',
                  f'{min(p["min_tenure_years"], TENURE_MAX)} - "ownership.tenure_min_years"', "years", min(p["min_tenure_years"], TENURE_MAX)))
    if p.get("exclude_recent_buyers"):
        t.append(("not bought or newly opened on the last roll", 'coalesce("parcel.roll_owner_changed", false) = false and coalesce("parcel.roll_new", false) = false', None))
    if p.get("special_appraisal") == "open-space":
        t.append(("an open-space special appraisal", '"parcel.special_appraisal" = \'open-space\'', None))
    elif p.get("special_appraisal") == "none":
        t.append(("no special appraisal", 'coalesce("parcel.special_appraisal", \'none\') = \'none\'', None))
    if p.get("homestead") is True:
        t.append(("a homestead exemption", 'coalesce("parcel.homestead", false) = true', None))
    elif p.get("homestead") is False:
        t.append(("no homestead exemption", 'coalesce("parcel.homestead", false) = false', None))
    if p.get("structures") is True:
        t.append(("a mapped building on the tract", 'coalesce("parcel.bldg_count", 0) > 0', '"parcel.bldg_count"'))
    elif p.get("structures") is False:
        t.append(("no mapped building on the tract", 'coalesce("parcel.bldg_count", 0) = 0', '"parcel.bldg_count"'))
    if p.get("max_price_per_acre"):
        t.append((f'assessed land value no more than ${p["max_price_per_acre"]:,.0f} an acre',
                  f'("parcel.land_value" is null or "parcel.land_value" / nullif({ACRES}, 0) <= {p["max_price_per_acre"]})',
                  f'"parcel.land_value" / nullif({ACRES}, 0)',
                  f'"parcel.land_value" / nullif({ACRES}, 0) - {p["max_price_per_acre"]}', "dollars an acre", p["max_price_per_acre"]))
    if p.get("strategy") in STRATEGIES:
        # a blocked parcel (public owner, floodway-dominated, a county lot floor) keeps its
        # score on the page but is not a candidate, whatever the number
        col, word = STRATEGIES[p["strategy"]]
        t.append((f"passes the {word.replace(' score', '')} gates", f'coalesce("{col}_gates_passed", false) = true', None))
    if p.get("strategy") and p.get("min_strategy_score") is not None:
        col, word = STRATEGIES[p["strategy"]]
        op = ">" if p.get("strategy_strict", True) else ">="
        t.append((f'a {word} {"above" if op == ">" else "of at least"} {p["min_strategy_score"]:g}', f'"{col}" {op} {p["min_strategy_score"]}', f'"{col}"',
                  f'{p["min_strategy_score"]} - coalesce("{col}", 0)', "points", p["min_strategy_score"]))
    into = p.get("counties") or []
    place = [("in " + ", ".join(into[:6]) + (" and others" if len(into) > 6 else ""),
              "county in (" + ",".join("'" + c.replace("'", "''") + "'" for c in into) + ")")] * bool(
                  p.get("counties"))
    if spots := p.get("near_any"):                           # near any of several places, or in a county instead
        place.append((" or ".join(f"within {in_miles(r)} of {place_at(x, y)}" for x, y, r in spots),
                      "(" + " or ".join(_in_circle(*c) for c in spots) + ")"))
    if len(place) > 1 and p.get("near_or_counties"):
        place = [(" or ".join(label for label, _ in place), "(" + " or ".join(sql for _, sql in place) + ")")]
    t += [(label, sql, None) for label, sql in place]
    if p.get("not_counties"):
        outs = ",".join("'" + c.replace("'", "''") + "'" for c in p["not_counties"])
        t.append(("not in " + ", ".join(p["not_counties"][:6]) + (" and others" if len(p["not_counties"]) > 6 else ""),
                  f"county not in ({outs})", None))
    if p.get("bbox"):
        x0, y0, x1, y1 = p["bbox"]
        t.append(("inside the area on the map", f'"location.lon" between {x0} and {x1} and "location.lat" between {y0} and {y1}', None))
    if p.get("circle"):
        cx, cy, r = p["circle"]
        t.append((f"within {in_miles(r)} of {place_at(cx, cy)}", _in_circle(cx, cy, r), None))
    for dx, dy, cx, cy in p.get("sides") or ():
        ways = [f'"location.{axis}" {">" if d > 0 else "<"} {at}' for axis, d, at in (("lon", dx, cx), ("lat", dy, cy))
                if d]
        t.append((side_label(dx, dy, cx, cy), " and ".join(ways), None))
    for thing, (_, column, _, _) in THINGS.items():
        n = p.get(f"{thing}_min_mi")
        if n:
            t.append((berth_label(thing, n, "miles"), f'("{column}" is null or "{column}" >= {n * MI})',
                      f'"{column}" / {MI}', f'{n} - "{column}" / {MI}', "miles", n))
    for cx, cy, r in p.get("away_from") or ():
        t.append((f"at least {in_miles(r)} from the middle of {place_at(cx, cy)}",
                  f"not ({_in_circle(cx, cy, r)})", None))
    # a value screen never rescues a parcel the roll says is public or protected land
    t.append(("not public or protected land held in fee", 'coalesce("parcel.protected_area_kind", \'\') not in (\'fee\')', None))
    return [x if isinstance(x, Term) else Term(*x) for x in t]


def where_sql(p: dict) -> str:
    """The hard requirements as one SQL predicate — every term of `terms(p)`, joined."""
    return " and ".join(t.sql for t in terms(p))


def tenure_sql(n: float) -> str:
    """Held n+ years: the bracket where the tenure pass has run — a floor
    that reaches n, or the same owner on every older roll the county has (a
    floor with no ceiling: the rolls on hand reach less than n and the parcel
    passed every one of them, as an unbracketed parcel passes on the 2024
    flags) — and the 2024 roll's flags where the pass has not run. A parcel
    that changed hands inside the window has a ceiling and fails."""
    return (f'(("ownership.tenure_min_years" >= {n}) or ("ownership.tenure_min_years" is not null and "ownership.tenure_max_years" is null) '
            f'or ("ownership.tenure_min_years" is null and "ownership.tenure_max_years" is null and '
            f'coalesce("parcel.roll_owner_changed", false) = false and coalesce("parcel.roll_new", false) = false and coalesce("ownership.tenure_years", 0) >= {min(n, 2.0)}))')


def decoded(row: dict) -> dict:
    """An index row back into the record the engines read: JSON strings to
    lists and dicts, NULLs dropped."""
    out = {}
    for k, v in row.items():
        if v is None:
            continue
        if isinstance(v, str) and v[:1] in ("[", "{"):
            try:
                v = json.loads(v)
            except ValueError:
                pass
        out[k] = v
    return out


def connect(index_dir: str = INDEX):
    import duckdb
    con = duckdb.connect()
    # Every column but the tracts' outlines: a search reads up to 15,000 rows whole, and measures nothing inside one.
    con.execute("create view parcels as select columns(c -> c <> 'rings') "
                f"from read_parquet('{index_dir}/*.parquet', union_by_name=true)")
    return con


def funnel(p: dict, con=None, limit: int = 15000, index_dir: str = INDEX, tier1_n: int = 25) -> dict:
    """Hard requirements → qualified → Tier 1, with counts at every step."""
    con = con or connect(index_dir)
    total = (con.execute("select count(*) from parcels").fetchone() or (0,))[0]
    where = where_sql(p)
    matched = (con.execute(f"select count(*) from parcels where {where}").fetchone() or (0,))[0]
    target = target_of(p)
    strat = STRATEGIES.get(p.get("strategy") or "")
    if strat:
        return _strategy_funnel(p, con, total, where, matched, target, strat, limit, tier1_n)
    order = (f'"parcel.grid_hv_m" asc nulls last, {ACRES} desc' if target["use"] in ("data_center", "industrial")
             else f'"parcel.growth_score" desc nulls last, {ACRES} desc')
    # (the account last: tracts alike in all else kept no order, and a watched search told of changes that were none)
    cur = con.execute(f"select * from parcels where {where} order by {order}, county, apn limit {limit}")
    cols = [d[0] for d in cur.description]
    rows = []
    for row in cur.fetchall():
        rec = {c: v for c, v in zip(cols, row) if v is not None}
        # the index files a tract's county under `county` alone, and the engine reads it as the site page sets it: until
        # 2026-12-30 a search row was read as a tract of no county, up to 6 points above its own page in Bosque and
        # Coryell, whose water district cuts new wells by the county, and without the zones that turn on it elsewhere
        rec.setdefault("parcel.county", rec["county"])
        r = rd.readiness(rec, target)
        if r["readiness"] is None:
            continue
        if p.get("strong_water") and (r["components"]["water"]["score"] or 0) < 60:
            continue
        rows.append({"county": rec["county"], "apn": rec["apn"], "lon": rec.get("location.lon"), "lat": rec.get("location.lat"),
                     "acres": acres_of(rec), "polygon_acres": rec.get("parcel.gross_acres"), "legal_acres": rec.get("parcel.legal_acres"),
                     "acres_basis": rec.get("parcel.acquisition_acres_basis"), "acres_discrepancy_pct": rec.get("parcel.acres_discrepancy_pct"),
                     "readiness": r["readiness"], "verdict": r["verdict"], "reasons": r["reasons"],
                     "components": r["components"], "coverage": r["coverage"], "highlights": r["facts"][:6], "penalties": r["penalties"][:4],
                     "bldg_count": rec.get("parcel.bldg_count"), "bldg_footprint_m2": rec.get("parcel.bldg_footprint_m2")})
    qualified = [x for x in rows if x["verdict"] != "LIKELY NO-GO" and x["readiness"] >= (p.get("min_readiness") or 55)]
    qualified.sort(key=lambda x: (-x["readiness"], -(x["coverage"] or 0)))
    # Tier 1: LIKELY GO or readiness 68 and above; a thin result still names its
    # best ten so an empty tier never hides the best of a hard profile
    tier1 = [x for x in qualified if x["verdict"] == "LIKELY GO" or x["readiness"] >= 68]
    if len(tier1) < 5:
        tier1 = qualified[:10]
    tier1 = tier1[:tier1_n]
    for i, x in enumerate(tier1):
        x["rank"] = i + 1
        x["top_pct"] = round(100.0 * (i + 1) / max(total, 1), 4)
    return {"profile": p, "target": target, "analysed": total, "matched": matched, "read": len(rows), "qualified": len(qualified),
            "tier1": tier1, "qualified_rows": qualified[:300], "truncated": matched > limit,
            "where": where, "note": (f"the hard requirements matched {matched:,} parcels and {limit:,} were read against the readiness engine "
                                    + ("(the closest to transmission first)" if target["use"] in ("data_center", "industrial") else "(the highest growth first)")
                                    + "; tighten the profile to read them all" if matched > limit else None)}


def _strategy_funnel(p, con, total, where, matched, target, strat, limit, tier1_n) -> dict:
    """The funnel for a strategy search: the hard requirements (county, acreage, the
    strategy score's floor) in SQL, then every match ranked by the strategy score —
    the same number, band and model version the site page and the memo show, read
    from the index columns strategyscore.index_fields wrote. Readiness is computed
    and shown beside it, never used to drop or reorder a row."""
    col, word = strat
    cols = {d[0] for d in con.execute("select * from parcels limit 0").description}
    if col not in cols:
        return {"profile": p, "target": target, "analysed": total, "matched": 0, "read": 0, "qualified": 0, "tier1": [], "qualified_rows": [],
                "truncated": False, "where": where, "strategy": p["strategy"],
                "note": f"this index carries no {word} — rebuild it with build_index.py --strategy-scores"}
    base = where_sql({**p, "min_strategy_score": None, "strategy": None})
    unscored = (con.execute(f'select count(*) from parcels where {base} and "{col}" is null').fetchone() or (0,))[0]
    cur = con.execute(f'select * from parcels where {where} and "{col}" is not null '
                      f'order by "{col}" desc, {ACRES} desc, county, apn limit {limit}')
    names = [d[0] for d in cur.description]
    rows = []
    for row in cur.fetchall():
        rec = {c: v for c, v in zip(names, row) if v is not None}
        rec.setdefault("parcel.county", rec["county"])
        r = rd.readiness(rec, target)
        rows.append({"county": rec["county"], "apn": rec["apn"], "lon": rec.get("location.lon"), "lat": rec.get("location.lat"),
                     "acres": acres_of(rec), "polygon_acres": rec.get("parcel.gross_acres"), "legal_acres": rec.get("parcel.legal_acres"),
                     "acres_basis": rec.get("parcel.acquisition_acres_basis"), "acres_discrepancy_pct": rec.get("parcel.acres_discrepancy_pct"),
                     "strategy_score": rec.get(col),
                     "strategy_band": [rec.get(col + "_lo"), rec.get(col + "_hi")], "strategy_version": rec.get(col + "_version"),
                     "strategy_financial": rec.get(col + "_financial"), "strategy_imputed": rec.get(col + "_imputed"),
                     "strategy_gates_passed": rec.get(col + "_gates_passed"),
                     "readiness": r["readiness"], "verdict": r["verdict"], "reasons": r["reasons"], "components": r["components"],
                     "coverage": r["coverage"], "highlights": r["facts"][:6], "penalties": r["penalties"][:4],
                     "bldg_count": rec.get("parcel.bldg_count"), "bldg_footprint_m2": rec.get("parcel.bldg_footprint_m2")})
    tier1 = rows[:tier1_n]
    for i, x in enumerate(rows):
        x["rank"] = i + 1
        x["top_pct"] = round(100.0 * (i + 1) / max(total, 1), 4)
    versions = sorted({x["strategy_version"] for x in rows if x.get("strategy_version")})
    note = []
    if unscored:
        note.append(f"{unscored:,} parcel(s) meet the other requirements but carry no {word} in the index (indexed without --strategy-scores) and are not ranked")
    if matched > limit:
        note.append(f"{matched:,} matched and the {limit:,} highest-scoring were read")
    return {"profile": p, "target": target, "analysed": total, "matched": matched, "read": len(rows), "qualified": len(rows),
            "tier1": tier1, "qualified_rows": rows[:300], "truncated": matched > limit, "where": where,
            "strategy": p["strategy"], "strategy_label": word, "strategy_versions": versions, "unscored": unscored,
            "note": "; ".join(note) or None}


FACT_COLS = {"water_ccn": "parcel.water_ccn", "water_ccn_share": "parcel.water_ccn_share", "sewer_ccn": "parcel.sewer_ccn",
             "sewer_ccn_share": "parcel.sewer_ccn_share", "in_city": "parcel.in_city", "etj_of": "parcel.etj_of",
             "town_5k": "parcel.town_5k", "town_5k_m": "parcel.town_5k_m",
             "gcd": "parcel.gcd", "aquifer": "parcel.major_aquifer", "sfha_fraction": "parcel.sfha_fraction",
             "slope_pct": "parcel.slope_pct", "nearest_road": "parcel.nearest_road", "nearest_road_m": "parcel.nearest_road_m",
             "highway_name": "parcel.highway_name", "highway_m": "parcel.highway_m", "school_district": "parcel.school_district",
             "bldg_count": "parcel.bldg_count", "bldg_footprint_m2": "parcel.bldg_footprint_m2"}


def facts_list(p: dict, con=None, limit: int = 2000, index_dir: str = INDEX) -> dict:
    """The tracts that meet the ask's stated requirements, listed by county and then acquisition acreage, largest
    first — with their own recorded facts and no readiness, score or rank. What the developer presentation mode
    (platform/portal/present.py) shows for a search: the inventory the requirements leave, not a judgment of it.
    The funnel's keys are kept (tier1 empty, the list under qualified_rows) so the portal's callers read it."""
    con = con or connect(index_dir)
    total = (con.execute("select count(*) from parcels").fetchone() or (0,))[0]
    where = where_sql(p)
    matched = (con.execute(f"select count(*) from parcels where {where}").fetchone() or (0,))[0]
    have = {d[0] for d in con.execute("select * from parcels limit 0").description}
    cols = {k: c for k, c in FACT_COLS.items() if c in have}
    cur = con.execute(f"select * from parcels where {where} order by county, {ACRES} desc, apn limit {int(limit)}")
    names = [d[0] for d in cur.description]
    rows = []
    for row in cur.fetchall():
        rec = {c: v for c, v in zip(names, row) if v is not None}
        x = {"county": rec["county"], "apn": rec["apn"], "lon": rec.get("location.lon"), "lat": rec.get("location.lat"),
             "acres": acres_of(rec), "polygon_acres": rec.get("parcel.gross_acres"), "legal_acres": rec.get("parcel.legal_acres"),
             "acres_basis": rec.get("parcel.acquisition_acres_basis"), "acres_discrepancy_pct": rec.get("parcel.acres_discrepancy_pct")}
        x.update({k: rec.get(c) for k, c in cols.items()})
        x["electric_utility"] = elecprovider.named({**rec, "parcel.county": rec["county"]})
        rows.append(x)
    return {"profile": p, "target": target_of(p), "analysed": total, "matched": matched, "read": len(rows), "listed": len(rows),
            "qualified": matched, "tier1": [], "qualified_rows": rows, "rows": rows, "truncated": matched > limit, "where": where,
            "order": "county, then acquisition acreage, largest first",
            "note": (f"{matched:,} tracts meet the requirements; the first {limit:,} are listed" if matched > limit else None)}


def by_county(p: dict, con=None, index_dir: str = INDEX, top: int = 40) -> dict:
    """Where the parcels that meet the ask's hard requirements are, county by county — one
    group-by over the same screen the funnel counts. Acreage and transmission distance are
    the county's medians among those parcels; no readiness is scored here, so this says where
    to look, not which parcel to buy."""
    con = con or connect(index_dir)
    where = where_sql(p)
    A = ACRES_EITHER if p.get("acres_basis") == "either" else ACRES
    rows = con.execute(
        f'select county, count(*) as n, median({A}) as acres, median("parcel.grid_hv_m") as hv_m, '
        f'max({A}) as acres_max from parcels where {where} group by county order by n desc, county'
    ).fetchall()
    out = [{"county": r[0], "matched": int(r[1]), "acres_median": round(r[2], 1) if r[2] is not None else None,
            "transmission_median_mi": round(r[3] / MI, 1) if r[3] is not None else None,
            "acres_max": round(r[4], 1) if r[4] is not None else None} for r in rows]
    return {"counties": out[:top], "counties_all": len(out), "matched": sum(x["matched"] for x in out),
            "rest": sum(x["matched"] for x in out[top:]), "note": "The parcels that meet the hard requirements, by county. "
            "Readiness is not scored here — this says where the inventory is, not which parcel to buy."}


def explain(p: dict, county: str, apn: str, con=None, index_dir: str = INDEX) -> dict:
    """Why this parcel is not in the answer. Every hard requirement is asked about one parcel —
    the same SQL the screen runs, one term at a time — so a tract a broker names can be told
    which requirement it fails and by how much. Readiness is not scored here: a parcel that meets
    every hard requirement still has to earn its place in Tier 1, and the answer says so."""
    con = con or connect(index_dir)
    ts = terms(p)
    sel = ", ".join(f"({t.sql}) as t{i}" for i, t in enumerate(ts))
    vals = ", ".join(f"({t.value}) as v{i}" for i, t in enumerate(ts) if t.value)
    q = (f'select {sel}' + (", " + vals if vals else "") + f', {ACRES} as acres, county as cty '
         f"from parcels where county = ? and apn = ? limit 1")
    row = con.execute(q, [county, apn]).fetchone()
    if row is None:
        return {"found": False, "county": county, "apn": apn,
                "note": f"{county} County {apn} is not in the index: the county may not be indexed yet, or the account may not be the district's."}
    cols = [d[0] for d in (con.description or [])]
    r = dict(zip(cols, row))
    out = []
    for i, t in enumerate(ts):
        got = r.get(f"v{i}") if t.value else None
        out.append({"requirement": t.label, "met": bool(r.get(f"t{i}")),
                    "value": (round(float(got), 2) if isinstance(got, (int, float)) and not isinstance(got, bool) else got)})
    failed = [x for x in out if not x["met"]]
    return {"found": True, "county": r.get("cty") or county, "apn": apn, "acres": round(float(r["acres"]), 1) if r.get("acres") is not None else None,
            "terms": out, "failed": failed, "met": len(out) - len(failed), "requirements": len(out),
            "meets_all": not failed,
            "note": ("This parcel meets every hard requirement. If it is not in Tier 1 it was ranked below the cut on readiness, "
                     "or the screen read only the first parcels of a very large match."
                     if not failed else
                     "A requirement not met is the screen's own reading of the index, not a judgement about the land: "
                     "an unmeasured field fails a distance cap on purpose, because a cap must be met and not merely unknown.")}


def near_misses(p: dict, con=None, index_dir: str = INDEX, per_term: int = 6, within: float = 0.25) -> dict:
    """The parcels that fail exactly one hard requirement, grouped by which one.

    A screen that answers with nothing, or with four tracts where the buyer wanted forty, leaves the
    obvious question unasked: what would one more mile of transmission, or fifty fewer acres, have
    found? This asks every requirement of every parcel at once and keeps the parcels that fail on
    one and only one — the ask's own edge, measured. Each group carries how many parcels sit there,
    how far the median one falls short in the requirement's own unit, and the nearest few by name.

    A parcel with no location in the index is not a near miss but an unplaceable record, so the
    location term screens rather than counts. A requirement with no distance in it (outside the
    Edwards zone, in this county) still groups its parcels; they simply fail by no amount, and the
    nearest few are then only the first few. Nothing here is scored: a parcel that would meet every
    requirement after one is widened still has to earn its readiness."""
    con = con or connect(index_dir)
    ts = terms(p)
    rest = ts[1:]
    if not rest:
        return {"terms": [], "near": 0, "requirements": 0, "note": "This ask has no requirement to fall short of."}
    e_cols = [f"coalesce(({t.sql}), false) as t{i}" for i, t in enumerate(rest)]
    e_cols += [f"({t.value}) as v{i}" for i, t in enumerate(rest) if t.value]
    e_cols += [f"({t.gap}) as g{i}" for i, t in enumerate(rest) if t.gap]
    # near is measured against the figure the ask named, not in the bare unit: ten acres short of
    # 500 is a near miss and ten acres short of 12 is a different parcel altogether
    e_cols += [f"({t.gap}) / {float(t.scale) or 1.0} as r{i}" for i, t in enumerate(rest) if t.gap]
    misses = " + ".join(f"(case when t{i} then 0 else 1 end)" for i in range(len(rest)))
    fail_i = " ".join(f"when not t{i} then {i}" for i in range(len(rest)))
    fail_g = " ".join(f"when not t{i} then g{i}" for i, t in enumerate(rest) if t.gap)
    fail_v = " ".join(f"when not t{i} then v{i}" for i, t in enumerate(rest) if t.value)
    fail_r = " ".join(f"when not t{i} then r{i}" for i, t in enumerate(rest) if t.gap)
    base = (f'with e as (select county, apn, {ACRES} as ac, "location.lon" as lon, "location.lat" as lat, '
            + ", ".join(e_cols) + f" from parcels where {ts[0].sql}), "
            f"m as (select *, {misses} as misses from e), "
            "f as (select county, apn, ac, lon, lat, (case " + fail_i + " end) as fi, "
            + ("(case " + fail_g + " end) as fg, " if fail_g else "cast(null as double) as fg, ")
            + ("(case " + fail_v + " end) as fv, " if fail_v else "cast(null as double) as fv, ")
            + ("(case " + fail_r + " end) as fr " if fail_r else "cast(null as double) as fr ")
            + "from m where misses = 1) ")
    counts = con.execute(base + f"select fi, count(*), median(fg), count(fg), count(*) filter (where fr <= {within}) from f group by fi").fetchall()
    rows = con.execute(base + f"select fi, county, apn, ac, lon, lat, fg, fv from f "
                              f"qualify row_number() over (partition by fi order by fr nulls last) <= {per_term}").fetchall()
    near: dict = {}
    for r in rows:
        near.setdefault(int(r[0]), []).append({"county": r[1], "apn": r[2], "acres": round(r[3], 1) if r[3] is not None else None,
                                               "lon": r[4], "lat": r[5], "short_by": _r2(r[6]), "value": _r2(r[7])})
    out = []
    for fi, n, gap_med, n_gap, n_near in counts:
        t = rest[int(fi)]
        out.append({"requirement": t.label, "unit": t.unit, "n": int(n), "measured": int(n_gap),
                    "near": int(n_near) if t.gap else None, "asked": (float(t.scale) or None) if t.gap else None,
                    "short_by_median": _r2(gap_med), "parcels": near.get(int(fi), [])})
    # the parcels that could be reached by widening one figure lead; a requirement with nothing to
    # measure falls back to how many parcels fail it, which is still the size of what is being ruled out
    out.sort(key=lambda x: (-(x["near"] or 0), -x["n"]))
    total = sum(x["n"] for x in out)
    close = sum(x["near"] for x in out if x["near"] is not None)
    pct = int(round(100 * within))
    return {"terms": out, "one_short": total, "near": close, "within_pct": pct, "requirements": len(rest),
            "note": ("No parcel in the index falls one requirement short of this ask." if not total else
                     f"{total:,} parcels meet every hard requirement but one, and {close:,} of them fall short by no more than "
                     f"{pct}% of the figure the ask named. A parcel is counted once, under the requirement it fails; nothing here "
                     "is scored, and a requirement with no distance in it is failed by no measurable amount.")}


def _r2(x):
    return round(float(x), 2) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def funnel_text(f: dict) -> str:
    p = f["profile"]
    out = [f"understood: {'; '.join(p['understood'])}" + (f"   (not read: {', '.join(p['ignored'])})" if p["ignored"] else ""),
           f"{f['analysed']:,} parcels analysed  →  {f['matched']:,} meet the hard requirements  →  {f['qualified']:,} qualified  →  {len(f['tier1'])} Tier 1"]
    if f.get("note"):
        out.append("note: " + f["note"])
    for x in f["tier1"]:
        # A tract's acres as the land score says them, where they printed "0 ac" of a tract with none on the roll
        head = f"  {x['rank']:>2}. {x['county']} {x['apn']}  {rd.acres_phrase(x['acres'])}"
        if f.get("strategy"):
            lo, hi = x["strategy_band"]
            rs = "not scored" if x["readiness"] is None else round(x["readiness"])
            out.append(f"{head}  {f['strategy_label']} {x['strategy_score']:.1f} (heuristic range {lo:.1f}–{hi:.1f}, "
                       f"{x['strategy_version']})  financial {x['strategy_financial'] or '—'}  readiness {rs}")
            continue
        top = x["highlights"][0] if x["highlights"] else ""
        out.append(f"{head}  readiness {x['readiness']:,.0f}  {x['verdict']}  top {x['top_pct']:.3f}%  — {top}")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?"); ap.add_argument("--json"); ap.add_argument("--index", default=INDEX); ap.add_argument("--limit", type=int, default=15000)
    ap.add_argument("--parse-only", action="store_true"); ap.add_argument("--out")
    a = ap.parse_args()
    if a.json:
        with open(a.json, encoding="utf-8") as fh:
            p = json.load(fh)
    elif a.text:
        p = parse(a.text)
    else:
        ap.error("a sentence or --json profile.json")
    if a.parse_only:
        print(json.dumps({k: v for k, v in p.items() if v not in (None, [], False)}, indent=1)); return
    f = funnel(p, index_dir=a.index, limit=a.limit)
    print(funnel_text(f))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(f, fh, indent=1)


if __name__ == "__main__":
    main()

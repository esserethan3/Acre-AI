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
"DFW"). It is a rule-based reader of the vocabulary acquisition teams
actually use; an API-backed reader can be plugged in by setting
ACRE_PARSER=api and ANTHROPIC_API_KEY, and the rule reader is always the
fallback so the product works with no key. The parsed profile is shown back
to the user — what the engine understood is never hidden.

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
import argparse, functools, json, math, os, re, sys, types
from typing import NamedTuple
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import readiness as rd                                              # noqa: E402

INDEX = os.path.join(ROOT, "cad_local", "index")
CITIES = os.path.join(ROOT, "data", "overlays", "cities.geojson")
COUNTIES = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
MI = 1609.344
TENURE_MAX = 7.5      # the tenure bracket reaches back to the 2019 StratMap roll; a longer hold is not measurable yet
REGIONS = {
    "dfw": ["Dallas", "Tarrant", "Collin", "Denton", "Rockwall", "Kaufman", "Ellis", "Johnson", "Parker", "Wise", "Hunt"],
    "dallas-fort worth": ["Dallas", "Tarrant", "Collin", "Denton", "Rockwall", "Kaufman", "Ellis", "Johnson", "Parker", "Wise", "Hunt"],
    "houston": ["Harris", "Fort Bend", "Montgomery", "Brazoria", "Galveston", "Liberty", "Waller", "Chambers", "Austin"],
    "central texas": ["Travis", "Williamson", "Hays", "Bell", "Bastrop", "Caldwell", "Burnet", "Comal", "Guadalupe", "McLennan", "Milam", "Lee"],
    "austin": ["Travis", "Williamson", "Hays", "Bastrop", "Caldwell", "Burnet"],
    "san antonio": ["Bexar", "Comal", "Guadalupe", "Kendall", "Medina", "Wilson", "Atascosa"],
    "permian": ["Midland", "Ector", "Martin", "Howard", "Andrews", "Reeves", "Ward", "Pecos", "Loving", "Winkler", "Glasscock", "Upton"],
    "panhandle": ["Potter", "Randall", "Carson", "Moore", "Hutchinson", "Gray", "Deaf Smith", "Hale", "Lubbock"],
    "rio grande valley": ["Hidalgo", "Cameron", "Willacy", "Starr"],
    "east texas": ["Smith", "Gregg", "Harrison", "Rusk", "Cherokee", "Anderson", "Henderson", "Nacogdoches", "Angelina", "Wood", "Upshur"],
    "gulf coast": ["Harris", "Brazoria", "Galveston", "Chambers", "Jefferson", "Matagorda", "Calhoun", "Nueces", "San Patricio", "Victoria"],
    "hill country": ["Bandera", "Blanco", "Burnet", "Comal", "Edwards", "Gillespie", "Hays", "Kendall", "Kerr", "Kimble", "Llano", "Mason", "Medina", "Real", "Travis", "Uvalde"],
    "i-35 corridor": ["Bexar", "Comal", "Hays", "Travis", "Williamson", "Bell", "McLennan", "Hill", "Ellis", "Dallas", "Denton", "Cooke"],
}
_NUM = r"(\d[\d,]*(?:\.\d+)?)"


def _n(s) -> float:
    return float(str(s).replace(",", ""))


@functools.lru_cache(maxsize=1)
def _cities() -> types.MappingProxyType:
    """{name: (lon, lat, population)} of the places of 5,000 or more, read once a process (parse() asks on every sentence,
    and the file is 16 MB), and read-only, since every caller shares it."""
    out = {}
    try:
        with open(CITIES, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                p = f.get("properties") or {}
                try:
                    pop = float(p.get("POP2022") or p.get("POP2020") or 0)
                except (TypeError, ValueError):
                    pop = 0
                if pop < 5000:
                    continue
                g = f["geometry"]; rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
                pts = [q for poly in rings for q in poly[0]]
                name = str(p.get("NAME") or "").strip().lower()
                if name and (name not in out or pop > out[name][2]):
                    out[name] = (sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts), pop)
    except OSError:
        pass
    return types.MappingProxyType(out)


@functools.lru_cache(maxsize=1)
def _county_names() -> tuple:
    """The counties' names, read once a process, as a tuple, since every caller shares it."""
    try:
        with open(COUNTIES, encoding="utf-8") as fh:
            return tuple(f["properties"]["name"] for f in json.load(fh)["features"])
    except OSError:
        return ()


def parse(text: str) -> dict:
    """The sentence → a profile. Every key the funnel reads, with None where
    the sentence said nothing; `understood` lists what was read, `ignored`
    what looked like a requirement but was not understood."""
    t = " " + re.sub(r"\s+", " ", text.lower()).replace("–", "-").replace("—", "-") + " "
    p = {"text": text, "use": None, "load_mw": None, "water_afy": None, "acres_min": None, "acres_max": None,
         "transmission_max_mi": None, "transmission_min_kv": None, "substation_max_mi": None, "flood_max_pct": None, "floodway_max_pct": None, "exclude_floodway": True,
         "interstate_max_mi": None, "highway_max_mi": None, "exit_max_mi": None, "rail_max_mi": None, "airport_max_mi": None,
         "slope_max_pct": None, "min_tree_pct": None, "max_tree_pct": None, "pipeline_max_mi": None, "hospital_max_mi": None, "max_land_value": None, "min_school_rating": None, "exclude_etj": False, "require_oz": False, "exclude_nonattainment": False, "exclude_line": False, "exclude_pipelines": False, "exclude_wetlands": False, "exclude_critical_habitat": False, "exclude_edwards": False, "exclude_protected": False, "exclude_city_limits": False, "require_city_or_etj": False, "water_ccn_required": False, "sewer_ccn_required": False,
         "fiber_max_mi": None, "strong_water": False, "min_readiness": None, "counties": [], "bbox": None, "circle": None, "region_label": None,
         "single_owner": False, "min_tenure_years": None, "exclude_recent_buyers": False, "max_price_per_acre": None,
         "special_appraisal": None, "homestead": None, "structures": None,
         "strategy": None, "min_strategy_score": None, "strategy_strict": True, "understood": [], "ignored": []}
    # the use
    for key, words in (("data_center", ("data center", "datacenter", "data-center", "hyperscale")), ("industrial", ("industrial", "manufacturing", "plant", "warehouse", "distribution", "logistics", "factory")),
                       ("residential", ("residential", "master-planned", "master planned", "subdivision", "homes", "housing", "community")), ("land", ("investment", "land bank", "hold", "appreciation"))):
        if any(w in re.sub(r"homesteads?", " ", t) for w in words):      # "not a homestead" is the roll's term, not a housing use
            p["use"] = key; p["understood"].append(f"use: {rd.TARGETS[key]['label']}"); break
    m = re.search(_NUM + r"\s*\+?\s*mw\b", t)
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
         or re.search(_NUM + r"\s*" + _AC + r"?\s*(?:-|–|—|to)\s*" + _NUM + r"\s*" + _AC, t))
    if m:
        p["acres_min"], p["acres_max"] = _n(m.group(1)), _n(m.group(2)); p["understood"].append(f"{p['acres_min']:,.0f}-{p['acres_max']:,.0f} acres")
    else:
        m2 = re.search(r"(?:under|less than|up to|max(?:imum)?(?: of)?|at most|no more than|below|not (?:over|more than))\s*" + _NUM + r"\s*(?:acre(?!-?\s?f(?:ee)?t)|ac\b)", t)
        if m2:
            p["acres_max"] = _n(m2.group(1)); p["understood"].append(f"up to {p['acres_max']:,.0f} acres")
        t_min = t[:m2.start()] + " " + t[m2.end():] if m2 else t          # a ceiling's number is not also a floor
        m = re.search(r"(?:over|at least|minimum|min\.?|more than|\bof)?\s*" + _NUM + r"\s*\+?\s*(?:acre(?!-?\s?f(?:ee)?t)|ac\b)", t_min)
        if m:
            p["acres_min"] = _n(m.group(1)); p["understood"].append(f"{p['acres_min']:,.0f}+ acres")
    # A BOUND ASKED FOR AND NOT READ IS SAID OUT LOUD. "at least 300 and no
    # more than 600 acres" states its ceiling in a form the fallback reads and
    # its floor in one it does not, so the screen ran from nothing to 600 acres
    # and the understood line simply omitted the floor — a reader has to notice
    # an absence to catch it. The cue must sit in the same clause as the word
    # "acre", or "300 acres, under 5% floodplain" would report a phantom.
    for _clause in re.split(r"[;,]", t):
        if "acre" not in _clause and " ac " not in f" {_clause} ":
            continue
        # "no more than 50 acres" contains "more than", so the first version of
        # this line reported a missing FLOOR on a sentence that asked for a
        # ceiling — the same substring trap as "\b0 acres" inside "5.0 acres".
        if p["acres_min"] is None and re.search(
                r"at least|minimum|\bmin\b|(?<!no )(?<!not )more than|or more|\bover\b", _clause):
            p["understood"].append("a lower acreage bound was asked for and not read — "
                                   "say it as a range (\"300 to 600 acres\")")
        if p["acres_max"] is None and re.search(r"no more than|maximum|\bmax\b|up to|at most|less than|\bunder\b", _clause):
            p["understood"].append("an upper acreage bound was asked for and not read — "
                                   "say it as a range (\"300 to 600 acres\")")
    # power
    m = re.search(_NUM + r"\s*-?\s*kv", t)
    if m:
        p["transmission_min_kv"] = _n(m.group(1)); p["understood"].append(f"{p['transmission_min_kv']:,.0f} kV transmission")
    m = (re.search(r"(?:within|<|under|less than)\s*" + _NUM + r"\s*(?:mi(?:les?)?|mi\.)\s*(?:of|from|to)\s*(?:a |the )?(?:\d+\s*-?\s*kv|transmission|high-voltage|hv line|power line|the grid)", t)
         or re.search(r"(?:kv|transmission|high-voltage|hv line|power line)\s*(?:line |lines )?(?:is |are )?(?:within|<|under|less than|inside)\s*" + _NUM + r"\s*(?:mi(?:les?)?|mi\.)", t))
    if m:
        p["transmission_max_mi"] = _n(m.group(1)); p["understood"].append(f"transmission within {p['transmission_max_mi']:g} mi")
    m = re.search(r"(?:within|<|under|less than)\s*" + _NUM + r"\s*(?:mi(?:les?)?|mi\.)\s*(?:of|from|to)\s*(?:a |the )?substation", t)
    if m:
        p["substation_max_mi"] = _n(m.group(1)); p["understood"].append(f"substation within {p['substation_max_mi']:g} mi")
    if re.search(r"three-?phase|3-?phase", t):
        p["understood"].append("three-phase power (any parcel with a line within reach; not a screen)")
    # flood and terrain
    m = re.search(r"(?:<|under|less than|below|max(?:imum)?|no more than)\s*" + _NUM + r"\s*%\s*(?:in the |of the |of |inside the )?(?:flood(?!way)|sfha|floodplain)", t)
    if m:
        p["flood_max_pct"] = _n(m.group(1)); p["understood"].append(f"under {p['flood_max_pct']:g}% floodplain")
    elif re.search(r"(?:no|zero|not in(?: a| the)?|outside(?: of)?(?: the)?|out of the|free of(?: the)?)\s*(?:100-?\s?year |1% |fema |mapped |special )?flood(?!way)", t):      # "no floodway" is the floodway rule below, not a floodplain cap
        p["flood_max_pct"] = 1.0; p["understood"].append("no floodplain (under 1%)")
    # the regulatory floodway: every search screens a tract more than a quarter in the floodway out (the
    # default below); a sentence that says "no floodway" means none, and one that names a share takes it
    m = re.search(r"(?:<|under|less than|below|max(?:imum)?|no more than)\s*" + _NUM + r"\s*%\s*(?:regulatory )?floodway", t)
    if m:
        p["floodway_max_pct"] = _n(m.group(1)); p["understood"].append(f"under {p['floodway_max_pct']:g}% floodway")
    elif re.search(r"(?:no|zero|without a|not in(?: a| the)?|outside(?: of)?(?: the)?|out of the|free of(?: the)?)\s*(?:regulatory )?floodway", t):
        p["floodway_max_pct"] = 1.0; p["understood"].append("no regulatory floodway (under 1% of the tract)")
    if re.search(r"\bflat\b|level ground|level terrain", t):
        p["slope_max_pct"] = 3.0; p["understood"].append("flat (mean grade under 3%)")
    m = (re.search(r"(?:<|under|less than|max(?:imum)?)\s*" + _NUM + r"\s*%\s*(?:slope|grade)", t)
         or re.search(r"(?:slope|grade)s?\s*(?:of )?(?:under|<|less than|below|at most|max(?:imum)?(?: of)?|no more than)\s*" + _NUM + r"\s*%", t))
    if m:
        p["slope_max_pct"] = _n(m.group(1)); p["understood"].append(f"grade under {p['slope_max_pct']:g}%")
    # roads and rail
    # "an interstate exit" is the exit rule alone, not the interstate rule as well
    for key, pat, label in (("interstate_max_mi", r"(?:interstate|freeway|ih-?\d{1,3}|i-\d{1,3})(?!\s+(?:exit|interchange))", "interstate"), ("exit_max_mi", r"(?:freeway |interstate )?(?:exit|interchange)", "freeway exit"),
                            ("highway_max_mi", r"(?:state |us |u\.s\. )?highway", "highway"), ("rail_max_mi", r"rail(?:road| line| spur)?", "rail"),
                            ("airport_max_mi", r"airport", "airport"), ("fiber_max_mi", r"fiber", "fiber"), ("pipeline_max_mi", r"(?:gas |natural[- ]gas |crude |product |oil )?pipeline", "pipeline"), ("hospital_max_mi", r"hospital", "hospital")):
        m = (re.search(r"(?:within|<|under|less than)\s*" + _NUM + r"\s*(?:mi(?:les?)?|mi\.)\s*(?:of|from|to)\s*(?:a |an |the )?(?:" + pat + r")", t)
             or re.search(r"(?:an? |the )?(?:" + pat + r")\s*(?:is |access )?(?:within|<|under|less than|inside)\s*" + _NUM + r"\s*(?:mi(?:les?)?|mi\.)", t))
        if m:
            p[key] = _n(m.group(1)); p["understood"].append(f"{label} within {p[key]:g} mi"
                                                             + (" (by drive time where the exit distance is not stamped)" if key == "exit_max_mi" else ""))
    if p["interstate_max_mi"] is None and re.search(r"interstate access|on the interstate|interstate frontage|(?:along|on|near|off|beside)\s+(?:the )?(?:i-\d{1,3}|ih-?\d{1,3}|interstate \d{1,3})\b", t):
        p["interstate_max_mi"] = 5.0; p["understood"].append("interstate within 5 mi (the index measures the nearest interstate, not which one)")
    if p["rail_max_mi"] is None and re.search(r"rail (?:spur|siding)|spur track|on the railroad", t):
        p["rail_max_mi"] = 0.5; p["understood"].append("a rail spur (rail within 0.5 mi)")
    elif p["rail_max_mi"] is None and re.search(r"rail (?:access|served|service)|rail-served", t):
        p["rail_max_mi"] = 2.0; p["understood"].append("rail access (within 2 mi)")
    if p["highway_max_mi"] is None and re.search(r"(?:on|fronting|frontage on|along)\s*(?:a |the )?(?:state |us |u\.s\. |farm[- ]to[- ]market )?highway|highway frontage", t):
        p["highway_max_mi"] = 0.25; p["understood"].append("highway frontage (within a quarter mile of a state highway)")
    if p["fiber_max_mi"] is None and re.search(r"fiber(?:-| )?(?:served|available|service|to the block|on the block|lit)|(?:lit|dark) fiber", t):
        p["fiber_max_mi"] = 0.5; p["understood"].append("a fiber-served block within 0.5 mi (FCC Form 477, June 2021)")
    # exclusions on the mapped layers; an unstamped parcel passes each, and the chip says so
    if re.search(r"(?:no|without|free of|not in(?: a| the)?|outside(?: of)?(?: the)?)\s*(?:mapped )?wetlands?", t):
        p["exclude_wetlands"] = True; p["understood"].append("no mapped wetland on the parcel or within 500 m of the centroid (NWI; unstamped parcels pass)")
    if re.search(r"(?:no|outside(?: of)?(?: the)?|not in(?: a| the)?|free of|without)\s*(?:designated |mapped )?critical habitat", t):
        p["exclude_critical_habitat"] = True; p["understood"].append("no designated critical habitat on the parcel (USFWS; unstamped parcels pass)")
    if re.search(r"(?:outside(?: of)?|not (?:in|over|on)|off|no)\s*(?:the )?edwards(?: aquifer)?(?: recharge| contributing| transition)?(?: zone)?", t):
        p["exclude_edwards"] = True; p["understood"].append("outside the Edwards Aquifer recharge, contributing and transition zones (TCEQ)")
    if re.search(r"(?:no|not (?:in|inside|on)|outside(?: of)?|free of)\s*(?:a |the |any )?(?:protected|public|conservation|park)\s*(?:land|area|ground)s?\b|not (?:a |in a )?park\b", t):
        p["exclude_protected"] = True; p["understood"].append("not inside a protected area (PAD-US; a park next door passes)")
    if p["pipeline_max_mi"] is None and re.search(r"(?:no|without|free of|not crossed by|clear of)\s*(?:a |any )?(?:gas |natural[- ]gas |crude |oil )?pipelines?", t):
        p["exclude_pipelines"] = True; p["understood"].append("no mapped pipeline within a quarter mile of the centroid (RRC; unstamped parcels pass)")
    # entitlement, utilities, water
    if re.search(r"(?:exclude|outside|not (?:in|inside)|no)\s*(?:the )?(?:municipal|city)\s*limits|unincorporated", t):
        p["exclude_city_limits"] = True; p["understood"].append("outside city limits")
    if re.search(r"(?<!not )(?<!outside )(?<!exclude )(?<!no )(?:inside|within|in)\s*(?:the )?(?:city limits|an? etj|etj)", t):
        p["require_city_or_etj"] = True; p["understood"].append("inside a city or an ETJ")
    if re.search(r"(?:outside(?: of)?|not in(?: a| the| any)?|no|beyond|free of)\s*(?:a |the |any |a city's |the city's )?etj\b", t):
        p["exclude_etj"] = True; p["understood"].append("outside every city's ETJ (the statutory ETJ; unstamped parcels pass)")
    if re.search(r"(?<!not )(?<!outside )(?<!no )(?:in|inside|within)\s*(?:an? |the )?(?:qualified )?opportunity zone|\bqoz\b", t):
        p["require_oz"] = True; p["understood"].append("inside a Qualified Opportunity Zone (the Treasury designation)")
    if re.search(r"(?:no|not in(?: a| an| the)?|outside(?: of)?(?: a| an| the)?|in attainment|attainment area)\s*(?:epa )?non-?attainment|\bin attainment\b", t):
        p["exclude_nonattainment"] = True; p["understood"].append("outside every EPA nonattainment area (ozone and PM10)")
    m = re.search(r"(?:school(?:s| district)?\s*(?:rated|rating|grade[d]?)(?: of)?|(?:rated|grade[d]?)\s*(?:school(?: district)?)?)\s*(?:an? |the )?([abcd])\b", t)
    if m:
        p["min_school_rating"] = m.group(1).upper(); p["understood"].append(f"school district rated {p['min_school_rating']} or better (TEA 2024-25 accountability; unstamped parcels pass)")
    if re.search(r"(?:no|without|free of|not crossed by|clear of)\s*(?:a |an |any )?(?:transmission|power|hv|high-voltage|overhead)\s*(?:transmission )?lines?(?: crossing)?", t):
        p["exclude_line"] = True; p["understood"].append("no HV transmission line within 100 m of the centroid (HIFLD; a crossing is measured on the outline on the site page; unstamped parcels pass)")
    if re.search(r"sewer|wastewater", t):
        p["sewer_ccn_required"] = True; p["understood"].append("sewer service area (CCN)")
    if re.search(r"(?:public|municipal|utility|city)\s*water|water (?:ccn|service)", t):
        p["water_ccn_required"] = True; p["understood"].append("water service area (CCN)")
    if re.search(r"strong (?:ground)?water|good (?:ground)?water|water potential|productive aquifer", t):
        p["strong_water"] = True; p["understood"].append("strong water (water readiness 60+)")
    if re.search(r"single owner|one owner", t):
        p["single_owner"] = True; p["understood"].append("single owner preferred (every index row is one account; assemblage is not screened)")
    m = re.search(r"held (?:for )?(?:at least |over |more than )?" + _NUM + r"\s*(?:\+\s*)?years|" + _NUM + r"\s*\+\s*years? (?:of )?(?:ownership|tenure)", t)
    if m:
        p["min_tenure_years"] = _n(m.group(1) or m.group(2))
        p["understood"].append(f"held {p['min_tenure_years']:g}+ years" + (f" (the roll history on hand reaches {TENURE_MAX:g} years: screened as the same owner on every StratMap roll on hand, "
                                                                          "back to 2019 in most counties and the county's oldest comparable roll elsewhere)"
                                                                          if p["min_tenure_years"] > TENURE_MAX else " (the same owner on the StratMap rolls that far back)"))
    if re.search(r"no recent (?:buyers|sales|purchases)|not recently sold|exclude recent", t):
        p["exclude_recent_buyers"] = True; p["understood"].append("no recent buyers (the roll's fact)")
    if re.search(r"(?:no|not|without|non-?)\s*(?:an? )?(?:ag(?:ricultural)?[ -](?:exempt(?:ion)?|valuation|appraisal|use)|open[ -]space|1-d-1|rollback)", t):
        p["special_appraisal"] = "none"; p["understood"].append("no open-space (1-d-1) appraisal, so no rollback tax on a change of use (the district's roll where its export is on hand; unstamped parcels pass)")
    elif re.search(r"ag(?:ricultural)?[ -](?:exempt(?:ion)?|valuation|appraisal|use)|open[ -]space appraisal|1-d-1|productivity (?:value|appraisal)", t):
        p["special_appraisal"] = "open-space"; p["understood"].append("under open-space (1-d-1) appraisal — the \"ag exemption\" (the district's roll where its export is on hand)")
    if re.search(r"(?:no|not|without|non-?)\s*(?:an? )?homestead", t):
        p["homestead"] = False; p["understood"].append("no residence homestead on the account (the district's roll where its export is on hand; unstamped parcels pass)")
    elif re.search(r"homestead", t):
        p["homestead"] = True; p["understood"].append("a residence homestead on the account (the district's roll where its export is on hand)")
    if re.search(r"\bvacant\b|unimproved|\bno (?:existing )?(?:buildings?|structures?|improvements?)\b|without (?:a )?(?:building|structure)|nothing built", t):
        p["structures"] = False; p["understood"].append("no mapped building footprint within a parcel-sized circle of the centroid (Overture footprints where the pass has run; unstamped parcels pass)")
    elif re.search(r"\bimproved\b|existing (?:buildings?|structures?|improvements?)|with (?:a |an )?(?:building|structure|warehouse|plant|house)|built on", t):
        p["structures"] = True; p["understood"].append("a mapped building footprint within a parcel-sized circle of the centroid (Overture footprints where the pass has run)")
    m = re.search(r"(?:under|<|less than|max(?:imum)?)\s*\$?" + _NUM + r"\s*(?:k|,000)?\s*(?:/|per)\s*(?:acre(?!-?\s?f(?:ee)?t)|ac\b)", t)
    if m:
        v = _n(m.group(1)); v = v * 1000 if "k" in m.group(0) else v
        p["max_price_per_acre"] = v; p["understood"].append(f"assessed land under ${v:,.0f}/acre")
    else:
        m = (re.search(r"(?:under|below|less than|up to|at most|budget(?: of)?|for)\s*\$" + _NUM + r"\s*(m{1,2}\b|million|k\b)?(?!\s*(?:/|per)\s*ac)", t)
             or re.search(r"\$" + _NUM + r"\s*(m{1,2}\b|million|k\b)?\s*budget", t))
        if m:
            v = _n(m.group(1)); unit = (m.group(2) or "").lower(); v = v * (1e6 if unit in ("m", "mm", "million") else 1e3 if unit == "k" else 1)
            p["max_land_value"] = v; p["understood"].append(f"assessed land value under ${v:,.0f} (the roll's figure; the asking price is the owner's)")
    # where — a "between A and B" or "within N miles of X" phrase is consumed before
    # the region words are read, so "between San Antonio and Austin" is a band, not
    # also the Austin counties
    cities = _cities(); counties = _county_names(); rest = t
    m = re.search(r"between\s+([a-z .'-]+?)\s+and\s+([a-z .'-]+?)(?:[,.]| for| with| that| within| under| in\b|$)", t)
    if m and m.group(1).strip() in cities and m.group(2).strip() in cities:
        a, b = cities[m.group(1).strip()], cities[m.group(2).strip()]
        pad = 25 * MI / 111320.0
        p["bbox"] = [min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, max(a[0], b[0]) + pad, max(a[1], b[1]) + pad]
        p["region_label"] = f"between {m.group(1).strip().title()} and {m.group(2).strip().title()} (a 25-mile band)"; p["understood"].append(p["region_label"])
        rest = rest.replace(m.group(0), " ")
    m = re.search(r"within\s*" + _NUM + r"\s*(?:mi(?:les?)?)\s*of\s+([a-z .'-]+?)(?:[,.]| for| with| that| within| under|$)", t)
    if m and m.group(2).strip() in cities and not p["bbox"]:
        c = cities[m.group(2).strip()]
        p["circle"] = [c[0], c[1], _n(m.group(1))]; p["region_label"] = f"within {_n(m.group(1)):g} miles of {m.group(2).strip().title()}"; p["understood"].append(p["region_label"])
        rest = rest.replace(m.group(0), " ")
    t = rest
    for key, cs in REGIONS.items():
        if re.search(r"\b" + re.escape(key) + r"\b", t) and not p["counties"] and not p["bbox"] and not p["circle"]:
            p["counties"] = list(cs); p["region_label"] = key.upper() if key == "dfw" else key.title(); p["understood"].append(f"region: {p['region_label']} ({len(cs)} counties)")
    for c in counties:
        # "Travis County", and "Travis, Hays or Williamson County" — a name a few words ahead of the word
        if (re.search(r"\b" + re.escape(c.lower()) + r" count(?:y|ies)\b", t) or re.search(r"\b" + re.escape(c.lower()) + r"\b(?=(?:\s*,\s*|\s+(?:or|and)\s+)(?:[a-z.]+\s+){0,6}?count(?:y|ies)\b)", t)) and c not in p["counties"]:
            p["counties"].append(c); p["understood"].append(f"{c} County")
    # a longer list ending in the word ("Erath, Comanche, Hamilton, ... Blanco and Bell counties"): the rule above
    # reaches six words ahead, so only a list's last names were read. Each item of a comma/and/or list that runs
    # up to "counties" is taken when it is, or ends in, a county's name; the list is read in its own order
    names = {c.lower(): c for c in counties}
    for m in re.finditer(r"((?:[a-z][a-z.' -]*?\s*,\s*)+[a-z][a-z.' ,-]*?)\s+counties\b", t):
        for part in re.split(r"\s*,\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+", m.group(1)):
            part = part.strip()
            hit = names.get(part) or next((v for k, v in names.items() if part.endswith(" " + k)), None)
            if hit and hit not in p["counties"]:
                p["counties"].append(hit); p["understood"].append(f"{hit} County")
    # tree cover: "wooded" and "cleared" on NLCD's tree share in a parcel-sized window
    if re.search(r"\bwooded\b|\btimbered\b|\bforested\b|heavily treed|tree cover(?:ed)?\b|\btimberland\b", t):
        p["min_tree_pct"] = 50.0; p["understood"].append("wooded (tree cover 50%+ in a parcel-sized window, NLCD 2021; unstamped parcels pass)")
    elif re.search(r"\bcleared\b|\bopen (?:land|ground|pasture|fields?|prairie)\b|\bpasture(?:land)?\b|\bcropland\b|\bfarmland\b|\btreeless\b|\bno trees\b|\bfew trees\b", t):
        p["max_tree_pct"] = 20.0; p["understood"].append("open ground (tree cover under 20% in a parcel-sized window, NLCD 2021; unstamped parcels pass)")
    # what looked like a requirement and was not read: no stamped layer answers it, and the chip says so
    for word in ("shape", "contiguous", "easement", "mortgage", "zoned", "zoning", "for sale", "listed", "asking", "mineral", "hoa", "helipad", "airstrip", "elevation",
                 "paved", "gravel", "deed restriction", "covenant", "survey", "title", "view", "fence", "barn", "irrigat", "crop", "hunting", "lease", "rent", "cap rate", "owner financ", "seller financ"):
        if re.search(r"\b" + re.escape(word), t) and not any(word in u for u in p["understood"]):
            p["ignored"].append(word)
    # the develop-and-sell-lots strategy and its score (strategyscore.py): a land
    # developer's question, ranked on the lot-yield engine's score rather than on
    # readiness. "above 85" is strict — 85.0 does not pass — and "at least" is not.
    if re.search(r"develop(?:ing)?\s*(?:and|&)\s*sell(?:ing)?\s*(?:the\s*)?lots|lot development|subdivide and sell|sell(?:ing)? lots|develop[- ]and[- ]sell", t):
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
    p["use_stated"] = bool(p["use"])
    if not p["use"]:
        p["use"] = "industrial"; p["understood"].append("use not stated — screened as industrial")
    return p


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
                 "min_strategy_score")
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
    for k in ("counties",):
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
        t.append((f'at least {p["acres_min"]:,.0f} acres{on}', f'{A} >= {p["acres_min"]}', A,
                  f'{p["acres_min"]} - {A}', "acres", p["acres_min"]))
    if p.get("acres_max"):
        t.append((f'no more than {p["acres_max"]:,.0f} acres{on}', f'{A} <= {p["acres_max"]}', A,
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
    if p.get("counties"):
        t.append(("in " + ", ".join(p["counties"][:6]) + (" and others" if len(p["counties"]) > 6 else ""),
                  "county in (" + ",".join("'" + c.replace("'", "''") + "'" for c in p["counties"]) + ")", None))
    if p.get("bbox"):
        x0, y0, x1, y1 = p["bbox"]
        t.append(("inside the area on the map", f'"location.lon" between {x0} and {x1} and "location.lat" between {y0} and {y1}', None))
    if p.get("circle"):
        cx, cy, r = p["circle"]; ky = 110540.0; kx = 111320.0 * math.cos(math.radians(cy))
        t.append((f'within {r:g} miles of the point on the map',
                  f'(("location.lon" - {cx}) * {kx}) * (("location.lon" - {cx}) * {kx}) + (("location.lat" - {cy}) * {ky}) * (("location.lat" - {cy}) * {ky}) <= {(r * MI) ** 2}', None))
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


def connect(index_dir: str = INDEX):
    import duckdb
    con = duckdb.connect()
    con.execute(f"create view parcels as select * from read_parquet('{index_dir}/*.parquet', union_by_name=true)")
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
             "town_5k": "parcel.town_5k", "town_5k_m": "parcel.town_5k_m", "electric_utility": "parcel.electric_utility",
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

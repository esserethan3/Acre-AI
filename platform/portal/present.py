"""
present — the developer presentation mode: the portal's facts without its scoring model, and without oil,
gas or mineral subjects, for a demonstration to land developers.

    ACRE_PRESENTATION=developer python3 platform/portal/app.py --port 8320

ONLY THE RESPONSES CHANGE. Nothing stored is touched: the index, the county files, the workspace database and
the reports already written hold exactly what they held. Unset the variable, restart, and every screen is as
it was. In the mode:

  * the scoring model's fields leave every /api/ JSON response — readiness, verdict and its reasons, the
    components and their weights, the strategy, industrial and acquisition scores, ranks and tiers, the success
    probability, the "what decides this" findings — so no screen, memo or export can show one. The front end
    reads the flag from /api/me and leaves out the cards that held them;
  * oil, gas and mineral subjects leave the fact lists and text lines: Railroad Commission wells, laterals and
    permits, injection and disposal wells, mineral sites, leases and royalties. Their mention is taken out of
    source strings ("..., RRC pipelines, ..."). Groundwater wells, drinking-water systems, aquifers and water
    supply stay in full, as do surface, water, drainage and electric easements. A PIPELINE THAT CROSSES THE
    TRACT STAYS, as the corridor it is on the ground: the mapped crossing, its length, the line's size and
    commodity as the Commission maps it, the typical easement width Acre assumes and the acres that takes.
    Hiding it would hide a constraint of the tract; what stays out is the oil and gas business itself;
  * a search lists the tracts that meet its stated requirements by county and acreage instead of ranking them
    (criteria.facts_list), and the site memo is the fact memo (memo.facts_html).

THE OILFIELD COUNTERPART (ACRE_PRESENTATION=oilfield; platform/docs/oilfield-water.md, next-steps step 12). The same
fact-only screens with the scoring model taken out, but the oil and gas subjects kept and led with: the tract page and
the fact memo open on the oilfield lens (platform/etl/oilfieldlens.py) — supply, demand and disposal, each a set of
dated facts with their reach — and the water section lists the oilfield rows first. An oilfield row's own sentence is
kept whole: its words are its source's (the disposal-site screen's "the review scores a new well's daily volume" is the
Commission's review, not this platform's model). The region defaults to the Permian Basin's Texas counties, without
Martin County until Ethan says it joins, and the smallest tract to a section, 640 acres. No tier, label or line of it
promises water, a permit or a buyer.

A presentation is not a finding: every figure that stays keeps its source, its date and its tier.
"""
from __future__ import annotations
import math
import os
import re
import sys

_ETL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl")
if _ETL not in sys.path:                                  # this module is loaded by itself too, without app.py's path
    sys.path.append(_ETL)
import ccnprovider                                        # noqa: E402

_ASKED = (os.environ.get("ACRE_PRESENTATION") or "").strip().lower()
# Which presentation: the developer one ("developer"; "1", "on" and "true" still mean it) or its oilfield counterpart
# ("oilfield"). Both take the scoring model out; only the developer one takes the oil and gas subjects out.
MODE = "oilfield" if _ASKED == "oilfield" else "developer" if _ASKED in ("developer", "1", "on", "true") else None
ON = MODE is not None
OILFIELD = MODE == "oilfield"

# keys of the scoring model, dropped wherever they appear in a response
SCORE_KEYS = frozenset({
    "readiness", "verdict", "reasons", "components", "weights", "success_probability", "engine_note",
    "decisive", "strategy_scores", "strategy_score", "strategy_band", "strategy_version", "strategy_financial",
    "strategy_imputed", "strategy_gates_passed", "strategy_context", "dsl_score", "development_score", "card", "price",
    "fits", "analysis", "rank", "top_pct", "tier1", "qualified", "qualified_rows", "score", "scores", "band",
    "growth_score", "school_score", "acquisition_score", "score_floor", "min_readiness", "min_strategy_score",
    "strategy_strict", "unscored", "strategy_versions", "strategy_label", "subscores", "industrial",
    "deductions", "band_formula", "model_version", "gates_passed", "blocking", "rescore",
    # the program's residual land value ends in a sentence on whether the land price fits the program — a verdict
    "residual",
})
# where "verdict" is a summary sentence, not the scoring model's: the entitlement timeline's ("about 14 months")
KEEP_VERDICT = frozenset({"timeline"})
# fact-line topics that are oil, gas or mineral subjects
# Blocks built for other kinds of project that the presentation page never draws: industrial tax incentives (abatements,
# JETI), wholesale power-price economics, and the comparison against the residual land value. And the development
# allowances' dollar ranges, which developers read as a verdict on the tract: they stay off the property screens.
OFF_TOPIC_KEYS = frozenset({"incentives", "incentive_facts", "power_economics", "against_residual", "budget",
                            # Acre's own valuations of the tract (an estimated acquisition, the pasture average times its acres,
                            # a comparable-implied value): a price put on the property is read as a verdict on it, so the value
                            # ledger keeps the roll's and the market's figures only
                            "modeled"})
_MODELED = re.compile(r"\bestimated acquisition\b|raw-dirt floor|comparable implied value", re.I)
OILGAS_KEYS = frozenset({"mineral_sites", "disposal_wells", "pipelines", "pipeline", "rrc", "rrc_wells", "oil_gas", "mix_ercot",
                         "pay_zones", "permits", "laterals", "wells_rrc", "mineral", "minerals", "royalty",
                         # the oilfield water rows (oilfieldsupply, oilfielddemand, oilfieldquality, producedwater, producedwaterpermits); the brackish band stays
                         "oilfield_supply_wells", "oilfield_demand", "oilfield_water_quality", "produced_water_chemistry",
                         "produced_water_permits",
                         # the Commission's seismic response areas manage disposal wells; the earthquake catalogue stays
                         "seismic_response_area", "swd_screen",
                         # the Commission's mapped wellbores, plugging and casing records, and the usable-water bound
                         # read from those wells' surface casing
                         "oil_gas_wellbores", "usable_water_bound",
                         # the wells the Commission lists as orphaned (inactive, the operator's P-5 delinquent)
                         "orphan_wells",
                         # the frac jobs operators disclosed to FracFocus, and the daily injection operators report to TexNet
                         "frac_activity", "daily_injection",
                         # and the wells permitted to inject for secondary or tertiary recovery, with their H-10 reports
                         "enhanced_recovery",
                         # and the Class VI carbon storage projects RRC has noticed near it, and its county's applications
                         "carbon_storage",
                         # and the wells RRC permits for underground storage or brine mining near it
                         "storage_brine",
                         # and the drilling permits RRC issued near the parcel, with the wells spudded under them
                         "drilling_permits",
                         # and the frac water the horizontal wells permitted near it would take, at the play's median job
                         "frac_water_ahead",
                         # and the water the oil and gas wells near it reported on their test days (W-10 and G-10)
                         "produced_water_tests",
                         # and the violations RRC's inspectors found at the wells near it
                         "oilfield_violations",
                         # and the wells themselves, well by well, the offset wells' designs, and the H-8 loss reports
                         "oil_wells", "offset_design", "h8_spills",
                         # and USGS's estimate of the water and proppant developing the assessment unit would take
                         "unit_water",
                         # round 6, step 55: RRC's commercial waste disposal sites by type, and the oilfield supply part's
                         # nearest desalination plant (the water-system line keeps its own plant clause)
                         "commercial_waste_sites", "desal_plant",
                         # and what University Lands charges for water on the nearest of its sections
                         "ul_water",
                         # and what University Lands charges an operator on the nearest of its sections
                         "ul_surface",
                         # and the GLO's lease sales of state minerals in the parcel's county
                         "state_lease_bids",
                         # and whether the State owns the parcel's minerals, and what its leases near it drew
                         "state_minerals", "state_lease_terms",
                         # and whether a pooled unit holds the parcel
                         "pooled_units",
                         # and the GLO's schedule for a right-of-way across state land in the parcel's region
                         "state_easement_rates",
                         # and USGS ShakeMap's estimate of the shaking at the centroid
                         "shaking"})
OILGAS = re.compile(
    r"\boil\b|\boilfields?\b|\bgas\b|petroleum|pipe ?lines?\b|\bmineral|royalt|\brrc\b|railroad commission|injection well|disposal well|"
    r"\bfrac(?:k|king)?\b|\brig supply\b|pay zones?|\blaterals?\b|w-1\b|drilling permit|plugged well|\bo&g\b|hydrocarbon|\blease(?:s|d|hold)?\b|"
    r"\bproduced[- ]waters?\b",
    re.I)
SCOREWORDS = re.compile(r"\bscore[ds]?\b|\breadiness\b|\bverdict\b|\btier 1\b|\branked\b|\bweighted\b|\bweak:|"
                        r"\bheuristic range\b|\bimputed placeholder\b", re.I)
VERDICTS = re.compile(r"\bINVESTIGATE\b|\bLIKELY (?:NO-)?GO\b")
# fragments a source string names oil and gas layers with; taken out, the rest of the string kept
_OILGAS_FRAGMENTS = [re.compile(p, re.I) for p in (
    r",\s*RRC pipelines(?: in service)?", r"RRC pipelines(?: in service)?,\s*", r",\s*RRC wells(?:, laterals)?(?: and pipelines)?",
    r",\s*the Railroad Commission's wells(?:, laterals)?(?: and pipelines)?", r",\s*pipelines", r"\s*and RRC pipelines",
    r",\s*pipeline corridors", r"\s*and the (?:transmission and )?pipeline corridors", r"\s*and pipeline", r",\s*a pipeline(?= or)")]
# and the residual land value's and the default target's, taken out in either presentation
_OTHER_FRAGMENTS = [re.compile(p, re.I) for p in (
    r";\s*residual land value[^;]*", r"residual land value[^;]*(?:;\s*|$)",
    r"\s*\(\d+(?:\.\d+)? MW\)")]                                  # the assumed load of the default target, not a fact of the tract
_FRAGMENTS = _OILGAS_FRAGMENTS + _OTHER_FRAGMENTS


_LOAD = re.compile(r"\b\d+(?:\.\d+)? MW\b")       # a load stated in MW is the default target's assumption (10 MW), never a fact of the tract
# the rest of the default target's assumptions measured against the tract — its water volume (the master-planned residential
# profile assumes 1,500 acre-ft/yr) against the aquifer and the district's cap, its voltage need, its acreage range — and the
# usable-acreage line that compares project profiles built for other kinds of project: assumptions, never facts of the tract
_TARGET = re.compile(r"\btarget volume\b|\bshort of the target\b|\bthe target needs\b|\bkV need\b|-acre (?:ceiling|floor)\b|"
                     r"acre-ft/yr (?:will not come from|from groundwater|on this acreage alone)|^estimated usable acreage by project|"
                     # more lines that measure an assumption (2026-12-16). The water read's newer ones: a need held
                     # to a district's figures by zone, by depth, by aquifer or by well, and a threshold line the
                     # rules store could not say as its rule. And two as old as this list: a confirmed volume held
                     # against the volume asked, and the land read's line on the target's acreage range
                     r"acre-ft/yr is (?:within|over) (?:the|what)\b|\bthe district's (?:per-acre )?rule supports\b|"
                     r"\bso an application (?:is over|reaches) the\b|"
                     r"acre-ft/yr(?:, [\d,]+ gallons a year,)? an application (?:is over|reaches) the\b|"
                     r"\bAF/yr asked\b|\bacre target\b|"
                     # questions written for a large electrical or industrial load, and the engine's own working notes
                     r"hosting capacity|spare bay|regional transmission plan|rail spur|the engine reads centroids|the price card lifts|"
                     r"the pass has not run here", re.I)


# A DISTRICT'S APPLICATION THRESHOLD, SAID AS THE RULE (2026-12-16). The water read says which of a district's
# thresholds the target's need reaches: "at 1,500 acre-ft/yr an application is over the 150 acre-ft a year at which
# the rules ask ...", with the assumed volume and what it comes to in the rule's own unit. The assumed volume is not
# a fact of the tract, and the rule is a fact of the district. The line is said again as the rule alone, in the
# readiness engine's own words for it (readiness.threshold_rule), with both ends of a band where the rule has one.
# A line whose item is not found in the rules store stays as it is, and goes with the target's other lines.
_THRESHOLD = re.compile(
    r"(?:^|(?<=: ))(?P<name>[^:\s][^:]*): (?:at (?:under )?[\d,.]+ acre-ft/yr(?:, [\d,]+ gallons a year,)? an "
    r"application|(?:under )?[\d,.]+ acre-ft/yr (?:averages [\d,]+ gallons a day|on [\d,.]+ acres? is [\d,.]+ "
    r"acre-ft an acre), so an application) (?P<reach>(?:is over|reaches) the [\d,.]+ (?:acre-ft a year|"
    r"gallons a year|gallons a day|acre-ft an acre a year) at which the rules ask .+)$", re.S)


def _threshold_rule(m: re.Match[str]) -> str:
    """A threshold line of the water read said as the district's rule (the note above), or the line as it was."""
    try:
        import readiness
    except ImportError:                                    # the engine is not on the path: the line goes whole
        return m.group(0)
    name = m.group("name")
    for th in (readiness.district_rules().get(name) or {}).get("application_thresholds") or []:
        if readiness.threshold_reach(th) == m.group("reach"):
            return readiness.threshold_rule(name, th) or m.group(0)
    return m.group(0)


# EVERY THRESHOLD OF THE DISTRICT, WHATEVER THE TARGET ASSUMES (2026-12-18). The read behind a page says the
# thresholds its target's volume reaches, and the lines above say those as rules. Which ones they were still
# followed the assumed volume: a threshold it did not reach, and one in a band it had passed, went unsaid. The rest
# are added to the water facts, each as its rule, so the page and the fact memo say every threshold of the district
# once. A read with no need, a land investment's, already states them all, and gains nothing here.
def threshold_rules(site: dict) -> list[str]:
    """Every application threshold of the district a site lies in, each as the rule it is (the note above)."""
    try:
        import readiness
    except ImportError:                                    # the engine is not on the path: nothing is added
        return []
    o = site.get("overview") or {}
    # the district the water read follows: the Edwards Aquifer Authority passed over where no Edwards is mapped
    found = readiness.district_rule(o.get("gcd"), {"parcel.major_aquifer": o.get("aquifer")})
    if not found:
        return []
    name, rule = found
    return [said for said in (readiness.threshold_rule(name, th) for th in rule.get("application_thresholds") or [])
            if said]


def all_thresholds(site: dict) -> None:
    """Add to a site's water facts the rules of the thresholds its read did not say (the note above)."""
    water = (site.get("sections") or {}).get("water")
    if not isinstance(water, dict):
        return
    said = {clean_text(str(x)) for part in ("facts", "confirm") for x in water.get(part) or []}
    more = [r for r in threshold_rules(site) if clean_text(r) is not None and clean_text(r) not in said]
    if more:
        water["facts"] = list(water.get("facts") or []) + more
        if isinstance(site.get("facts"), list):
            site["facts"] = site["facts"] + more


# the value ledger's own sentences, as they read once Acre's valuations are out of it (see OFF_TOPIC_KEYS)
_REWRITE = [(re.compile(re.escape(a)), b) for a, b in (
    ("the figures are the roll's and Acre's; a listing or a closed sale is what a bid rests on",
     "the figure is the roll's; a listing or a closed sale is what a price rests on"),
    ("Four kinds of figure, kept apart: the roll's, a listing's, closed sales', and Acre's own — each with its source;",
     "Each kind of figure kept apart: the roll's, a listing's and closed sales' — each with its source;"))] + [
    # a will-serve request sized to the default target's volume asks for capacity, unsized
    # (a volume under one acre-foot is said to two decimals, and one too small to say as "under 0.01")
    (re.compile(r"capacity for (?:under )?[\d,.]+ acre-ft/yr and the connection cost"),
     "capacity and the connection cost"),
    # and a question to the groundwater district asked about the tract, not about the target's volume
    (re.compile(r"about permitted production for (?:under )?[\d,.]+ acre-feet a year and"),
     "about permitted production and"),
    (re.compile(r"whether (?:about|under) [\d,.]+ acre-feet a year is permittable on"),
     "what production is permittable on"),
    # a figure by well depth is asked of the district with what the tract's acres would be permitted at the least
    # of them: the comparison with the assumed volume is left out (2026-12-16)
    (re.compile(r"(would be permitted (?:under )?[\d,.]+ acre-ft/yr) against (?:under )?[\d,.]+ needed"), r"\1"),
    # and a district's application threshold is said as the rule it is, with no volume held to it
    (_THRESHOLD, _threshold_rule),
    # a retail territory on a national map says whose area the tract lies in, not that the utility serves it: territories
    # overlap at county scale, and only the utility's own answer to a service request confirms service
    (re.compile(r"^served by (.+?) \(([^)]*)\) — the interconnection request goes there \(HIFLD territories\)$"),
     r"inside the mapped retail service territory of \1 (\2; HIFLD territories) — the utility's answer to a service request confirms who serves the tract")]


# The index's grade over a window around the centre point (3DEP at 30 m): the tract's own grade, measured on its outline at
# 10 m, is on the identity card, and two slope figures by two methods side by side read as a contradiction.
_WINDOW = re.compile(r"\bover the parcel window\b", re.I)


# A sentence that describes a line crossing the tract on its easement: a corridor on the ground, kept whole (see the note).
_CORRIDOR_FACT = re.compile(r"\bline\b.{0,120}?\bcrosses (?:the tract )?for\b.{0,80}?\beasement\b", re.I)


def _corridor_row(v: dict) -> bool:
    """A geometry or encumbrance row that is a pipeline corridor crossing the tract (kept, as a corridor)."""
    return v.get("key") == "pipelines" or v.get("kind") in ("pipeline", "pipelines")


# WATER SUBJECTS THAT CARRY A WORD OF THE OIL AND GAS VOCABULARY (2026-12-16). A surface-water right "for sale or
# lease" is water supply, and the Drilling Permit a groundwater district's rules ask of an application is a permit
# to drill a water well. Both lines went whole, for "lease" and for "drilling permit". The oil and gas test reads
# past those two phrases and no other: a line that also names an oil or gas subject still goes.
_WATER_RIGHT = re.compile(r"\bsurface-water right is for sale or lease\b", re.I)
_RULE_ASKS = re.compile(r": of an application (?:over|of) [^:]*? the rules ask ")
_WELL_PERMIT = re.compile(r"\bdrilling permit\b", re.I)


def _judged(t: str) -> str:
    """The text the oil and gas test reads (the note above)."""
    t = _WATER_RIGHT.sub(" ", t)
    return _WELL_PERMIT.sub(" ", t) if _RULE_ASKS.search(t) else t


def clean_text(s: str) -> str | None:
    """A string with its oil and gas fragments taken out; None when the subject is the string itself."""
    if _CORRIDOR_FACT.search(s):
        return s
    for rx, b in _REWRITE:
        s = rx.sub(b, s)
    t = s
    for f in (_OTHER_FRAGMENTS if OILFIELD else _FRAGMENTS):
        t = f.sub("", t)
    if ((OILGAS.search(_judged(t)) and not OILFIELD) or SCOREWORDS.search(t) or VERDICTS.search(t)
            or _LOAD.search(t) or _MODELED.search(t) or _TARGET.search(t) or _WINDOW.search(t)
            or (t != s and not re.sub(r"^[\w ]+:\s*", "", t).strip())):
        return None
    return t


def scrub(v, key: str | None = None):
    """The response as the presentation shows it (see the module note). Lists keep their order."""
    if isinstance(v, dict):
        # a row of Acre's own valuation of the tract (the value ledger's "modeled" kind, and its evidence entry)
        if v.get("kind") == "modeled" or str(v.get("key") or "").startswith("value.modeled"):
            return _DROP
        # a pipeline crossing the tract: a corridor on the ground, kept as it is (its rings and numbers are not text to judge)
        if _corridor_row(v):
            return dict(v)
        # a row that is itself an oil or gas measurement (a geometry constraint, an evidence finding), read on its own text
        for name in _ROW_NAMES:
            if isinstance(v.get(name), str) and ((OILGAS.search(v[name]) and not OILFIELD) or _RESIDUAL.match(v[name])):
                return _DROP
        out = {}
        for k, x in v.items():
            if OILFIELD and (k in OILFIELD_WHOLE or (k in OILGAS_KEYS and isinstance(x, str))):
                out[k] = x                     # the lens, or an oilfield row's own sentence: its words are its source's
                continue
            if (k in SCORE_KEYS and not (k == "verdict" and key in KEEP_VERDICT)) or (k in OILGAS_KEYS and not OILFIELD) or k in OFF_TOPIC_KEYS:
                continue
            y = scrub(x, k)
            if y is _DROP:
                continue
            out[k] = y
        # a row whose own sentence was a statement of the scoring model goes whole, not as a row with a blank in it
        for name in _ROW_TEXT:
            if isinstance(v.get(name), str) and out.get(name) is None:
                return _DROP
        return out
    if isinstance(v, list):
        out = []
        for x in v:
            if key == "kinds" and x == "modeled":
                continue
            y = scrub(x, key)
            if y is _DROP or (isinstance(x, str) and y is None):
                continue
            out.append(y)
        return out
    if isinstance(v, str):
        if key in _FREE_TEXT:                 # identifiers, names and codes are never text to judge
            return v
        return clean_text(v)
    return v


class _Drop:
    pass


_ROW_NAMES = ("kind", "label", "item", "title", "domain", "claim", "use")
# what the oilfield presentation passes whole (oilfieldlens.py builds it from the rows' own sentences, with no score in it)
OILFIELD_WHOLE = frozenset({"oilfield_lens"})
_RESIDUAL = re.compile(r"residual land value", re.I)
_ROW_TEXT = ("claim", "label", "title", "item", "head", "question")


_DROP = _Drop()
# string fields that are names or identifiers, not sentences
_FREE_TEXT = frozenset({"county", "apn", "id", "url", "href", "name", "email", "slug", "role", "stage", "status",
                        "created", "updated", "at", "when", "date", "fmt", "format", "token", "text_hash", "page_id",
                        "source_id", "doc_id", "kind_label", "water_ccn", "sewer_ccn", "electric_utility", "gcd",
                        "aquifer", "zoning", "etj_of", "in_city", "highway_name", "nearest_road", "town_5k", "city_50k",
                        "survey", "abstract", "survey_label", "workspace", "user", "project", "author", "label_short"})


def scrub_dict(d: dict) -> dict:
    """scrub for a payload that is a dict and stays one ({} when the whole of it is an excluded subject)."""
    out = scrub(d)
    return out if isinstance(out, dict) else {}


def scrub_response(data, path: str):
    """The JSON a /api/ path returns in the mode. The session and the index status pass whole (they hold no score);
    everything else goes through scrub. The records desk's well, lateral, pay-zone and lease views leave the developer
    presentation only."""
    if path in ("/api/me",):
        if isinstance(data, dict):
            data = dict(data)
            data["presentation"] = MODE or "developer"
            data.pop("targets", None)
        return data
    if not OILFIELD:
        data = _without_oilgas_records(data, path)
        if isinstance(data, _Answer):
            return data.body
    out = scrub(data)
    return None if out is _DROP else out


class _Answer:
    """A response the developer presentation replaces whole."""
    def __init__(self, body):
        self.body = body


def _without_oilgas_records(data, path: str):
    """The records desk without its oil and gas views (the developer presentation): the wells around a tract, the
    pay-zone and lease analysis, leases and their assignments and pooling, and the stats' well counts."""
    if _RECORDS_WELLS.match(path):           # the Railroad Commission's wells, laterals and pipelines around a tract: none shown
        return _Answer({"wells": [], "tract_rings": (data or {}).get("tract_rings") if isinstance(data, dict) else None})
    if _RECORDS_OILGAS.match(path):          # the pay-zone and lease analysis pages are oil and gas subjects whole
        return _Answer({"why": "not part of this presentation"})
    if isinstance(data, dict) and _RECORDS_TRACT.match(path):
        data = {k: v for k, v in data.items() if k not in ("wells",)}
        if isinstance(data.get("chips"), dict):   # instrument-kind counts, keyed by the kind's own name
            gone = sum(n for k, n in data["chips"].items() if OILGAS.search(k) or k in _OILGAS_CHIPS)
            data["chips"] = {k: n for k, n in data["chips"].items() if not (OILGAS.search(k) or k in _OILGAS_CHIPS)}
            if isinstance(data.get("documents"), int):        # the count of what the list will show
                data["documents"] -= gone
    if isinstance(data, dict) and _RECORDS_DOCS.match(path) and isinstance(data.get("instruments"), list):
        # the oil and gas instruments on a tract — leases, their assignments and pooling — leave the list whole
        data = dict(data, instruments=[r for r in data["instruments"] if not _oilgas_instrument(r)])
    if isinstance(data, dict) and _RECORDS_DOC.match(path):
        inst = data.get("instrument")
        if isinstance(inst, dict) and _oilgas_instrument(inst):
            return _Answer({"why": "not part of this presentation"})
    if isinstance(data, dict) and path == "/api/records/stats":
        data = {k: v for k, v in data.items() if not k.startswith("wells")}
    return data


_RECORDS_WELLS = re.compile(r"^/api/records/tract/[^/]+/[^/]+/wells$")
_RECORDS_DOCS = re.compile(r"^/api/records/tract/[^/]+/[^/]+/documents$")
_RECORDS_DOC = re.compile(r"^/api/records/tract/[^/]+/[^/]+/doc/[^/]+$")
_OILGAS_CHIPS = frozenset({"Leases", "Pooling"})


def _oilgas_instrument(r: dict) -> bool:
    """An instrument row that is an oil or gas subject: a lease, an assignment of one, a pooling or unit designation."""
    return (r.get("chip") in _OILGAS_CHIPS or r.get("class") in ("lease", "pooling", "assignment")
            or bool(OILGAS.search(str(r.get("type") or ""))))
_RECORDS_OILGAS = re.compile(r"^/api/records/(?:tract/[^/]+/[^/]+/analysis|well)$")
_RECORDS_TRACT = re.compile(r"^/api/records/tract/[^/]+/[^/]+$")


# ------------------------------------------------------------------ the evidence checklist --
# Development readiness as the presentation shows it: what is documented, what still needs an answer and from
# whom, what is missing. Statuses only — never a count of them, a percentage or a verdict.
DOCUMENTED, CONFIRM, MISSING, NOT_APPLICABLE = "documented", "needs confirmation", "missing", "not applicable"


def _named(v) -> str | None:
    s = str(v or "").strip()
    return None if not s or s.upper() in ("NONE", "NULL", "FALSE", "0") else s


def _areas(v, kind: str) -> str:
    """Whose certificated area the tract is in, or whose, where two overlap (2026-12-25)."""
    xs = ccnprovider.parts(v)
    return (f"{xs[0]}'s certificated {kind} service area" if len(xs) == 1 else
            f"the certificated {kind} service areas of {ccnprovider.said(v)}, which overlap here")


def checklist(site: dict) -> list[dict]:
    """[{item, status, evidence, authority, next}] for one tract, from the site payload's own facts (unscrubbed is
    fine: nothing here reads a score)."""
    o = site.get("overview") or {}
    g = site.get("geometry") or {}
    gates = site.get("gates") or {}
    county = site.get("county") or o.get("county") or ""
    out: list[dict] = []

    def add(item, status, evidence, authority, nxt):
        out.append({"item": item, "status": status, "evidence": evidence, "authority": authority, "next": nxt})

    city, etj = _named(o.get("in_city")), _named(o.get("etj_of"))
    juris = (f"inside the city limits of {city}" if city else f"in the extraterritorial jurisdiction (ETJ) of {etj}" if etj
             else "unincorporated: outside every city's limits and ETJ on the state's boundary layers")
    add("Jurisdiction", DOCUMENTED, f"{juris}; {county} County", f"{county} County" + (f" and the City of {city or etj}" if (city or etj) else ""),
        "Confirm which subdivision rules govern the plat" + (" (city and county may share them in an ETJ)" if etj else ""))
    n, unv = gates.get("n") or 0, gates.get("unverified") or 0
    plat = next((x for x in gates.get("load_bearing") or [] if str(x.get("path", "")).startswith("platting.last_amended")), None)
    add("Subdivision and platting rules researched", DOCUMENTED if n and not unv else CONFIRM if n else MISSING,
        (f"{n} cited rule items on file for {county} County, {unv} not yet verified" + (f"; platting rules last amended {plat['value']}" if plat and plat.get("value") else ""))
        if n else f"no county rule set on file for {county} County", f"{county} County Commissioners Court",
        "Read the current subdivision regulations and confirm lot-size, road and water-availability requirements")
    front = next((f for f in (site.get("geometry_facts") or []) if f.startswith("road frontage")), None)
    road = _named(o.get("nearest_road")) if "nearest_road" in o else None
    add("Access", CONFIRM if front else MISSING,
        (front + "; a mapped road beside the boundary is not proof of legal access") if front else "no mapped public road measured at the boundary",
        "a title company and surveyor; TxDOT or the county road department for a driveway permit",
        "Title commitment and survey to confirm legal access; driveway and sight-distance review")
    w = ccnprovider.said(_named(o.get("water_ccn")), "or")
    add("Water pathway", CONFIRM,
        (f"inside {_areas(o.get('water_ccn'), 'water')} (PUC CCN) — a service area is not a commitment to serve" if w
         else "the water service area layer was not read for this tract (PUC CCN)" if o.get("water_ccn") is None
         else "no certificated water service area at the tract (PUC CCN); groundwater wells under the district's rules are the likely path")
        + (f"; groundwater district: {_named(o.get('gcd'))}" if _named(o.get("gcd")) else "") + (f"; aquifer: {_named(o.get('aquifer'))}" if _named(o.get("aquifer")) else ""),
        w or (_named(o.get("gcd")) or "the groundwater conservation district"),
        "Will-serve or capacity request (supply, main size, pressure, fire flow, fees, timing)" if w
        else "Groundwater district inquiry (spacing, permits, production limits) and a hydrogeologist's supply opinion")
    sw = ccnprovider.said(_named(o.get("sewer_ccn")), "or")
    add("Wastewater pathway", CONFIRM,
        (f"inside {_areas(o.get('sewer_ccn'), 'sewer')} (PUC CCN) — capacity and collection route not confirmed" if sw
         else "no certificated sewer service area at the tract; on-site septic or a permitted package plant would be the path"),
        sw or "the county (on-site sewage facilities) and TCEQ",
        "Capacity and extension request" if sw else "Soils and lot-size check under the county's on-site sewage rules; a TCEQ permit question if a plant is needed")
    e = _named(o.get("electric_utility"))
    add("Electric service", CONFIRM if e else MISSING,
        (f"retail service territory of {e} (HIFLD)" if e else "the electric service territory was not read for this tract") + "; nearby transmission is not distribution service to lots",
        e or "the electric provider", "Line-extension and capacity request with cost and schedule")
    fl = next((c for c in g.get("constraints") or [] if c.get("key") in ("sfha", "floodplain") or "floodplain" in str(c.get("label", "")).lower()), None)
    sf = o.get("sfha_fraction")
    if g.get("gross_acres") is not None or sf is not None:
        ev = (f"{fl['acres']:,.1f} acres in FEMA's 1% annual-chance floodplain on the outline" if fl
              else f"{round((sf or 0) * 100)}% of the tract in FEMA's 1% annual-chance floodplain" if sf is not None else "measured on the outline")
        add("Floodplain and drainage", DOCUMENTED, ev + "; a FEMA map is not a drainage study and unmapped ground can still flood",
            f"{county} County floodplain administrator", "Drainage study and detention plan with the engineer")
    else:
        add("Floodplain and drainage", MISSING, "flood layers not measured on this tract", f"{county} County floodplain administrator", "Measure the tract against FEMA's flood map")
    unmeasured = " ".join(g.get("unmeasured") or [])
    if "wetlands" in unmeasured or not g:
        add("Wetlands", MISSING, "the wetlands inventory was not measured on this tract", "a wetland consultant; the U.S. Army Corps of Engineers", "Measure against the National Wetlands Inventory; delineate if any is mapped")
    else:
        wt = next((c for c in g.get("constraints") or [] if c.get("key") == "wetlands"), None)
        add("Wetlands", DOCUMENTED, (f"{wt['acres']:,.1f} acres of mapped vegetated wetland on the outline" if wt and wt.get("acres") else "no mapped vegetated wetland on the outline (USFWS National Wetlands Inventory)")
            + "; an inventory drawn from imagery, not a delineation", "a wetland consultant; the U.S. Army Corps of Engineers", "Field delineation where the engineer's layout needs it")
    add("Environmental records", CONFIRM, "public registry checks are a screen; an empty registry result is not a clearance",
        "an environmental consultant (ASTM E1527-21)", "Phase I environmental site assessment")
    room = [d for d in (site.get("dataroom") or {}).get("documents") or []]
    kinds = {d.get("kind") for d in room}
    add("Title and survey", DOCUMENTED if {"title", "survey"} <= kinds else MISSING,
        "title commitment and survey in the data room" if {"title", "survey"} <= kinds else "no title commitment or survey in the data room",
        "a title company and a surveyor", "Order the title commitment and a boundary and easement survey")
    rs = site.get("records") or {}
    if rs:
        held = rs.get("documents_held")
        add("County clerk real-property records", CONFIRM if held else MISSING,
            (rs.get("line") or "") + (" A recorded instrument linked to this tract is a lead with its page and its basis, not a title opinion." if held else
             " The vesting deed, easements, plats, restrictions and liens are in those records."),
            f"the {county} County Clerk (Official Public Records); a title company",
            "Order a title commitment; read the vesting deed, easements, plats and restrictions"
            + ("" if held else f" — or acquire {county} County's records"))
    add("Studies still needed", MISSING, "geotechnical, drainage, traffic and utility studies are not on file", "the project's engineers",
        "Scope the studies once the concept plan is set")
    add("Plat approval", CONFIRM, f"a subdivision plat goes to {county} County" + (f" and the City of {etj}" if etj else f" and the City of {city}" if city else ""),
        f"{county} County" + (f" / City of {etj or city}" if (etj or city) else ""), "Pre-application meeting with the county engineer or planning staff")
    return out


# ------------------------------------------------------------------ the region --
# The counties a presentation is about, in the order the overview lists them (ACRE_PRESENT_REGION, comma list).
# Each presentation's defaults (counties, label, smallest tract). The oilfield one is the Permian Basin's Texas counties,
# without Martin County until Ethan says it joins, and a section of 640 acres. ACRE_PRESENT_BASIN=eagle-ford gives the
# oilfield presentation the Eagle Ford instead: the 27 counties the Railroad Commission's Eagle Ford Shale page lists as
# affected (read 2026-10-30; its "De Witt" and "Dimmitt" are the Census boundaries' DeWitt and Dimmit), so a South Texas
# tract such as Tilden's has an overview of its own.
_REGIONS = {"developer": ("Erath,Comanche,Hamilton,Mills,San Saba,Brown,McCulloch,Mason,Menard,Kimble,Kerr,Kendall,Lampasas,Burnet,"
                          "Blanco,Bell,Llano,Gillespie", "Central Texas", 2500),
            "oilfield": ("Reeves,Loving,Ward,Winkler,Culberson,Pecos,Crane,Ector,Andrews,Midland,Upton,Reagan,Glasscock,Howard",
                         "Permian Basin", 640),
            "eagle-ford": ("Atascosa,Bastrop,Bee,Brazos,Burleson,DeWitt,Dimmit,Fayette,Frio,Gonzales,Grimes,Karnes,La Salle,Lavaca,"
                           "Lee,Leon,Live Oak,Madison,Maverick,McMullen,Milam,Robertson,Walker,Washington,Webb,Wilson,Zavala",
                           "Eagle Ford", 640)}
BASIN = (os.environ.get("ACRE_PRESENT_BASIN") or "").strip().lower()
_REGION_DEFAULT = (_REGIONS["eagle-ford"] if OILFIELD and BASIN == "eagle-ford"
                   else _REGIONS["oilfield" if OILFIELD else "developer"])
REGION = [c.strip() for c in (os.environ.get("ACRE_PRESENT_REGION") or _REGION_DEFAULT[0]).split(",") if c.strip()]
# What the region is called on screen (ACRE_PRESENT_LABEL): the overview's heading and the home page's eyebrow.
REGION_LABEL = (os.environ.get("ACRE_PRESENT_LABEL") or _REGION_DEFAULT[1]).strip()
# The smallest tract the presentation is about (ACRE_PRESENT_MIN_ACRES): a tract counts when the district's legal acreage or
# its drawn outline reaches it, as the developer asked; the pages show both figures and say when they disagree.
MIN_ACRES = float(os.environ.get("ACRE_PRESENT_MIN_ACRES") or _REGION_DEFAULT[2])
BOUNDARIES = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "boundaries", "tx_counties.geojson")
_SHAPES: dict | None = None


def _shapes() -> dict:
    """{county name: (shapely geometry, GeoJSON geometry, fips)} for all 254 counties (Census TIGERweb)."""
    global _SHAPES
    if _SHAPES is None:
        import json
        from shapely.geometry import shape
        with open(BOUNDARIES, encoding="utf-8") as fh:
            feats = json.load(fh)["features"]
        _SHAPES = {f["properties"]["name"]: (shape(f["geometry"]), f["geometry"], f["properties"]["fips"]) for f in feats}
    return _SHAPES


def county_at(lon: float, lat: float) -> tuple[str | None, float | None]:
    """(the county whose Census boundary holds the point, metres from the point to that boundary) — or (None, None)."""
    import math
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    p = Point(lon, lat)
    for name, (g, _, _) in _shapes().items():
        if g.contains(p):
            q = nearest_points(g.boundary, p)[0]
            return name, round(math.hypot((q.x - lon) * 111_320 * math.cos(math.radians(lat)), (q.y - lat) * 110_540))
    return None, None


def region(sites: list[dict], inventory: dict) -> dict:
    """The regional overview: each county's boundary and its large-tract count, and each listed site placed by its
    own point against the boundaries (pure apart from reading the boundary file). sites: [{county, apn, lon, lat}]."""
    sh = _shapes()
    feats = []
    for c in REGION:
        if c not in sh:
            continue
        g, gj, fips = sh[c]
        rp = g.representative_point()
        feats.append({"type": "Feature", "geometry": gj, "properties": {"name": c, "fips": fips, "tracts_min": inventory.get(c),
                      "label_lon": round(rp.x, 4), "label_lat": round(rp.y, 4)}})
    placed = []
    for s in sites:
        if s.get("lon") is None or s.get("lat") is None:
            placed.append({**s, "found_in": None, "matches": None, "edge_m": None})
            continue
        found, edge = county_at(float(s["lon"]), float(s["lat"]))
        placed.append({**s, "found_in": found, "matches": found == s.get("county"), "edge_m": edge})
    return {"counties": {"type": "FeatureCollection", "features": feats}, "region": REGION, "min_acres": MIN_ACRES, "sites": placed,
            "source": "US Census TIGERweb county boundaries (data/boundaries/tx_counties.geojson, simplified to 20 m)",
            "note": "Each site's point is tested against the county boundaries; a point within about 20 m of a line is "
                    "inside the simplification band and is checked against the appraisal district's own county."}


def lead_with_oilfield(site: dict) -> dict:
    """The oilfield presentation's tract page: the water section's lines with the lens's rows first, in the lens's order,
    and the rest after them as they were."""
    import oilfieldlens
    order = [k for _part, _title, _about, rows in oilfieldlens.PARTS for k, *_rest in rows]
    w = (site.get("sections") or {}).get("water")
    if isinstance(w, dict) and isinstance(w.get("lines"), dict):
        ls = w["lines"]
        w["lines"] = {**{k: ls[k] for k in order if k in ls}, **{k: v for k, v in ls.items() if k not in order}}
    return site


# what the tract page's surroundings card reads off the index (TEA's letter ratings are left out with the scores)
SURROUNDINGS = ("school_district", "school", "school_m", "hospital", "hospital_m", "fire_station", "fire_station_m", "town_5k", "town_5k_m",
                "city_50k", "city_50k_m", "county_pop_2024", "county_growth_5yr_pct", "fiber_provider", "fiber_m", "fiber_down_mbps")


# The statement the presentation makes about county records. Two things kept apart, on screen and in the film: what is held
# today, read from the request tracker and the archive's own summaries (recordstatus), and the plan, which is a plan — not
# a coverage claim, a purchase commitment or a completion date.
import recordstatus  # noqa: E402

RECORDS_PLAN = recordstatus.PLAN
RECORDS_PLAN_NOTE = recordstatus.PLAN_NOTE


def records_today() -> str:
    """Today's county clerk records coverage in one paragraph, from the tracker and the archive (never a stored figure)."""
    sw = recordstatus.statewide()
    by = sw["by_stage"]
    held = sw["delivered"]
    m = recordstatus.archive(held[0]) if held else None
    out = []
    if m:
        ix = m.get("index") or {}
        out.append(f"Acre AI holds one county's clerk real-property records today: {held[0]} County's records as the clerk's vendor "
                   f"delivered them in October 2026 (described by the county as every document and index from sovereignty through "
                   f"August 2026) — {ix.get('instruments') or 0:,} recorded instruments indexed, the latest filed in August 2026, "
                   f"{m['machine_read']['pages']:,} pages machine-read so far of the {m['delivered']['page_occurrences_counted']:,} counted, "
                   f"and none checked by a person yet.")
    else:
        out.append("Acre AI holds no county's clerk real-property records yet.")
    q = by.get("quoted", 0)
    out.append(f"Across Texas, the request tracker ({sw['as_of'] or 'undated'}) records {q} counties that have quoted a price, "
               f"{by.get('ordered', 0)} order and {by.get('purchased', 0)} purchase; the rest are at earlier stages or offer no bulk copy. "
               "Each tract's page says where its own county stands.")
    return " ".join(out)


# kept for older callers: the plan, never a statement that the records are held
RECORDS_NOTE = RECORDS_PLAN


LOT_SIZES = (("5ac", 5.0), ("10ac", 10.0))   # the products the engine's asking-price bands are about (landfinance.LOT_PRODUCTS)


def _lots_on(net: float, lot_ac: float, row_ft: float) -> dict | None:
    """landfinance.analyse_development's lot arithmetic on a net acreage: lots before the street, the street's centreline
    by landcost.road_geometry's rule (180 ft x the square root of the acres per lot, per lot), its right-of-way at the
    stated width, and the lots left after it. None when no lot fits."""
    n0 = int(net // lot_ac)
    if n0 < 1:
        return None
    lf = 180.0 * math.sqrt(max(net / n0, 0.25)) * n0
    row_ac = lf * row_ft / 43_560.0
    n = int(max(net - row_ac, 0.0) // lot_ac)
    return {"lot_acres": lot_ac, "lots": n, "street_row_acres": round(row_ac, 1), "row_width_ft": row_ft, "street_centreline_lf": round(lf)} if n else None


def lot_scenarios(site: dict) -> dict | None:
    """Lot-yield arithmetic for the tract, without the model's verdict, score or required price: lots by product,
    street right-of-way and length; no prices (asking-price ranges stay off the property screens). The acres are the usable-acreage
    card's own (net developable on the measured outline) wherever that measurement exists, so the page shows one net
    figure; otherwise the engine's lot test is read as it stands. A product the engine set aside (under the county's
    minimum lot size) stays out. None when neither exists."""
    lots = ((site.get("strategy_scores") or {}).get("develop_and_sell_lots") or {}).get("lots") or {}
    prods = lots.get("products") or []
    keep = ("product", "lot_acres", "lots", "street_row_acres", "row_width_ft", "street_centreline_lf")
    note = ("Planning arithmetic on the net developable acres: lots of each size after a street right-of-way. Not a lot "
            "layout, an appraisal or a pro forma; prices and how fast lots sell are left to a market study.")
    g = site.get("geometry") or {}
    net, gross = g.get("net_developable_acres"), g.get("gross_acres")
    if not net:
        made = [p for p in prods if "lots" in p]
        if not made:
            return None
        return {"gross_acres": lots.get("gross_acres"), "net_acres": lots.get("net_acres"), "basis": "the engine's lot test",
                "products": [{k: p.get(k) for k in keep} for p in made], "note": note}
    set_aside = {p.get("product"): str(p["skipped"]) for p in prods if p.get("skipped") and "minimum" in str(p.get("skipped"))}
    row_ft = next((float(p["row_width_ft"]) for p in prods if p.get("row_width_ft")), 60.0)
    out = []
    for key, ac in LOT_SIZES:
        if key in set_aside:
            continue
        r = _lots_on(float(net), ac, row_ft)
        if not r:
            continue
        r.update(product=key)
        out.append(r)
    if not out:
        return None
    res = {"gross_acres": gross, "net_acres": net, "basis": "measured on the outline, as on the usable-acreage card",
           "products": out, "note": note, "left_out": [set_aside[k] for k, _ in LOT_SIZES if k in set_aside]}
    res.update(scenario_yield(site, float(net), row_ft))
    return res


# ------------------------------------------------------------------ preliminary scenario yield --
# The lot arithmetic above, worked again under each water and wastewater path the county's own rules name: the rule's
# minimum lot and, where the rule caps the number of lots by the subdivision's acreage, that cap. A path that needs a
# provider the record does not show is listed with its rule and left uncomputed: an alternative is never assumed to be
# available to fill a table. Every count keeps the conditions still open on the tract.
WATER_LABEL = {"individual_well": "individual wells", "public_water_ccn": "a public water system",
               "centralized_groundwater": "a central groundwater system"}
SEWER_LABEL = {"ossf_septic": "on-site septic (OSSF)", "public_sewer": "public sewer", "any": "any wastewater method"}
SCENARIO_SIZES = (2.0, 5.0, 10.0)
DISCREPANCY_HOLD_PCT = 10.0            # the roll and the drawn outline this far apart: no lot count until the acreage is settled


def _passage(note) -> str | None:
    """The rule as the note quotes it: the citation and the quoted words, without the reader's own commentary after them.
    None where the note quotes nothing: a reader's paraphrase or working note is never shown as the rule's own words."""
    t = " ".join(str(note or "").split())
    if not t:
        return None
    a = t.find('"')
    b = t.find('"', a + 1) if a >= 0 else -1
    if a >= 0 and b > a:
        return t[:b + 1].rstrip(" ,;") + ("." if not t[:b + 1].rstrip().endswith((".", '."')) else "")
    return None


def lot_rules(rules: dict | None) -> list[dict]:
    """The county's encoded lot rules (county_rules.yaml lot_size_rules), one per water and wastewater path: the stated
    minimum lot, the density divisor where the rule caps lots at the subdivision's acreage divided by it, the passage and
    its source as recorded there."""
    out = []
    for r in (rules or {}).get("lot_size_rules") or []:
        m = r.get("min_lot_acres") or {}
        pv = m.get("provenance") or {}
        v = m.get("value")
        if v is None:
            continue
        stated = m.get("stated_min_lot_size")
        minimum = stated if stated is not None else v
        divisor = m.get("max_density_divisor")
        if divisor is None and r.get("density_formula"):            # Travis: a minimum OR a cap, read conservatively as both
            import re as _re
            ds = [int(x) for x in _re.findall(r"gross_acres / (\d+)", str(r["density_formula"])) if float(x) != float(minimum)]
            divisor = max(ds) if ds else None
        out.append({"water": r.get("water_source"), "sewer": r.get("sewer_source"),
                    "path": f"{WATER_LABEL.get(r.get('water_source'), str(r.get('water_source')).replace('_', ' '))} and "
                            f"{SEWER_LABEL.get(r.get('sewer_source'), str(r.get('sewer_source')).replace('_', ' '))}",
                    "min_lot_acres": float(minimum), "density_divisor": float(divisor) if divisor else None,
                    "passage": _passage(pv.get("note") or r.get("note")),
                    "source": pv.get("source_url"), "as_of": pv.get("as_of"), "status": pv.get("status"),
                    "reading_open": bool(r.get("density_formula") and "Confirm" in str(r.get("note") or ""))})
    return out


# The county's cited rule items as a reader would name them. The rule file's keys (platting.enforcement_hook,
# lot_size_rules[1].min_lot_acres) are the program's names, not the county's, and a lot rule's encoded value can be its
# density divisor rather than its minimum lot (Gillespie's 8 is "acreage divided by eight"; its lot minimum is 6 acres),
# so the lot rules are listed from lot_rules, which keeps the two apart.
RULE_NAME = {
    "groundwater_districts": "Groundwater district",
    "platting.last_amended": "Subdivision rules last amended",
    "platting.preliminary_plan_required": "Preliminary plat required",
    "platting.groundwater_cert_required": "Groundwater availability certification for the plat",
    "platting.road_frontage_min_ft": "Road or street frontage per lot, minimum (feet)",
    "platting.enforcement_hook": "Permits before the plat is recorded",
    "platting.version_ambiguity": "Which version of the rules is in force",
    "platting.water_availability_testing_requirement": "Water availability testing",
    "impervious_cover_rules.max_pct": "Impervious cover, maximum (%)",
}


def _rule_value(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    t = " ".join(str(v).split())
    if len(t) <= 110:
        return t
    cut = t[:110].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut + "…"


def rule_label(path) -> str:
    """A rule item's name in words (RULE_NAME, else its last key with the underscores read as spaces)."""
    key = re.sub(r"\[\d+\]", "", str(path or ""))
    return RULE_NAME.get(key) or key.split(".")[-1].replace("_", " ").capitalize()


def rule_rows(gates: dict | None, lots: list | None) -> list[dict]:
    """The load-bearing rule items in words: {rule, value, status, as_of}. Items without a value of their own (a heading
    such as "platting", a screening gate) are left out; the lot rules come from lot_rules, one per water and wastewater path."""
    rows = []
    for g in (gates or {}).get("load_bearing") or []:
        path = str(g.get("path") or "")
        v = g.get("value")
        if v is None or path.startswith("lot_size_rules") or path.startswith("gates"):
            continue
        rows.append({"rule": rule_label(path), "value": _rule_value(v), "status": g.get("status"), "as_of": g.get("as_of")})
    for r in lots or []:
        a = r["min_lot_acres"]
        val = f"{a:g} acre{'' if a == 1 else 's'}" + (f"; lots no more than the acreage ÷ {r['density_divisor']:g}" if r.get("density_divisor") else "")
        rows.append({"rule": f"Minimum lot, {r['path']}", "value": val, "status": r.get("status"), "as_of": r.get("as_of")})
    return rows


def _holds(v, kind: str) -> str:
    return (f"{ccnprovider.said(v)} each hold a {kind} service area here" if len(ccnprovider.parts(v)) > 1
            else f"{ccnprovider.said(v)} holds the {kind} service area")


def _path_open(rule: dict, o: dict) -> tuple[bool, str]:
    """(computed?, why): a path that needs a provider is computed only where the record names one, and then as a
    candidate, never a commitment."""
    w, sw = rule.get("water"), rule.get("sewer")
    notes = []
    if w in ("public_water_ccn", "centralized_groundwater"):
        cc = _named(o.get("water_ccn"))
        if not cc:
            return False, "needs a public water system: none is certificated at the tract (PUC CCN), and none is assumed"
        notes.append(f"{_holds(cc, 'water')} — a candidate, not a commitment to serve")
    if sw == "public_sewer":
        sc = _named(o.get("sewer_ccn"))
        if not sc:
            return False, "needs public sewer: none is certificated at the tract, and none is assumed"
        notes.append(f"{_holds(sc, 'sewer')} — capacity and the route to it unconfirmed")
    if w == "individual_well":
        gcd = _named(o.get("gcd"))
        if gcd:
            # a two-district stamp: each lot's well under the rules of the district that would permit it (2026-12-20)
            try:
                import readiness
                gcd = readiness.stamp_read(gcd, {"parcel.major_aquifer": o.get("aquifer")})
            except ImportError:                            # the engine is not on the path: the stamp as it stands
                pass
            gs = [x.strip() for x in str(gcd).split(" / ") if x.strip()]
            gcd = gs[0] if len(gs) == 1 else ", ".join(f"{g}'s" for g in gs[:-1]) + f" or {gs[-1]}"
        notes.append((f"each lot's well under {gcd}'s rules" if gcd else
                      "each lot's well with no groundwater district at the tract (the rule of capture: no district permit, and no district limit on a neighbour's pumping)")
                     + "; the county must certify groundwater availability for the plat")
    if sw == "ossf_septic":
        notes.append("each lot's septic system sized to its soils under the county's on-site sewage rules")
    return True, "; ".join(notes)


def scenario_yield(site: dict, net: float, row_ft: float) -> dict:
    """The preliminary scenario yield block: the acreage walk, each rule path's lots by product, and the open conditions."""
    o = site.get("overview") or {}
    g = site.get("geometry") or {}
    legal, poly = o.get("legal_acres"), g.get("gross_acres") or o.get("polygon_acres")
    # the difference between the two figures the walk shows, worked from those figures (the index's own percentage is
    # taken against the pull's polygon, which can differ a little from the outline measured here)
    disc = (round(100.0 * abs(float(poly) - float(legal)) / max(float(poly), float(legal)), 1) if legal and poly else o.get("acres_discrepancy_pct"))
    sub_acres = o.get("acres") or legal or poly                            # the subdivision's acreage a density cap divides
    prof = ((g.get("usable") or {}).get("screening_default") or {})
    walk = [
        {"step": "Recorded on the appraisal roll", "acres": legal, "basis": o.get("acres_basis") if legal is not None else "the roll records no legal acreage"},
        {"step": "Mapped outline (StratMap), measured", "acres": poly, "basis": "the district's drawn boundary, measured by Acre AI"},
        {"step": "Difference between the two", "pct": disc, "basis": "a survey settles it"},
        {"step": "Hard exclusion: regulatory floodway", "acres": g.get("hard_excluded_acres"), "basis": "FEMA NFHL; 44 CFR 60.3(d)"},
        # what the cautious screen takes out beyond the floodway, so the walk adds up (mapped less the floodway less this is
        # the screened acreage): the conditional constraints it treats as unusable, each acre counted once; the 0.2% zone,
        # a constraint too, it keeps
        {"step": "Taken out by the cautious screen", "acres": (round(float(poly) - float(net) - float(g.get("hard_excluded_acres") or 0), 1)
                                                               if poly and net is not None else g.get("excluded_acres")),
         "basis": "floodplain, mapped wetland, ground over the grade screen, corridors at typical widths, each acre counted once — permits, costs "
                  "or design, not bans; the 0.2% flood zone stays in"},
        {"step": "Screened acreage", "acres": net, "basis": "what the cautious screen leaves; not surveyed, not engineered, not approved"},
        {"step": "Largest connected piece", "acres": prof.get("largest_contiguous_acres") or g.get("net_largest_piece_acres"),
         "pieces": prof.get("pieces") or g.get("net_pieces"), "basis": "the screened ground in one piece"},
    ]
    held = disc is not None and float(disc) >= DISCREPANCY_HOLD_PCT
    rules = site.get("lot_rules") or []
    paths = []
    for r in rules:
        ok, why = _path_open(r, o)
        row = {**r, "computed": bool(ok and not held), "why": why, "products": []}
        if ok and not held:
            sizes = sorted({sz for sz in SCENARIO_SIZES if sz >= r["min_lot_acres"]}
                           | ({r["min_lot_acres"]} if SCENARIO_SIZES[0] < r["min_lot_acres"] < SCENARIO_SIZES[-1] else set()))
            for sz in sizes:
                lt = _lots_on(net, sz, row_ft)
                if not lt:
                    continue
                cap = int(float(sub_acres) // r["density_divisor"]) if (r.get("density_divisor") and sub_acres) else None
                n = min(lt["lots"], cap) if cap is not None else lt["lots"]
                row["products"].append({"lot_acres": sz, "lots": n, "arithmetic_lots": lt["lots"], "density_cap": cap,
                                        "cap_binds": cap is not None and cap < lt["lots"], "street_row_acres": lt["street_row_acres"],
                                        "street_centreline_lf": lt["street_centreline_lf"]})
            below = [sz for sz in SCENARIO_SIZES if sz < r["min_lot_acres"]]
            if below:
                row["below_minimum"] = [f"{sz:g}-acre lots fall below this path's {r['min_lot_acres']:g}-acre minimum" for sz in below]
        paths.append(row)
    conditions = [{"item": c["item"], "status": c["status"], "evidence": c["evidence"]} for c in (site.get("checklist") or [])
                  if c.get("status") in (CONFIRM, MISSING) and c.get("item") in
                  ("Access", "Water pathway", "Wastewater pathway", "Electric service", "Title and survey", "County clerk real-property records",
                   "Wetlands", "Plat approval")]
    return {"label": "Preliminary scenario yield",
            "walk": walk, "held": held,
            "held_why": (f"the appraisal roll's {legal:,.1f} acres and the drawn outline's {poly:,.1f} acres are {float(disc):.0f}% apart; no lot "
                         "count is shown until a survey or the district settles the acreage") if held and legal and poly and disc is not None else None,
            "paths": paths, "row_width_ft": row_ft,
            "street_rule": "street centreline of 180 ft times the square root of the acres per lot, per lot, at the right-of-way width shown — "
                           "a planning rule of thumb, not a layout",
            "conditions": conditions,
            "caveat": "Preliminary scenario yield: arithmetic on the screened acreage under the county's encoded rule for each path, "
                      "not an approved subdivision capacity, a lot layout, an appraisal or a pro forma. Every count holds only if the "
                      "conditions listed beside it are resolved."}

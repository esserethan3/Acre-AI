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
    Hiding it would hide a constraint of the tract; what stays out is the oil and gas business itself. A line on
    the public records is read by its own key, never by a word in an aside (line);
  * a search lists the tracts that meet its stated requirements by county and acreage instead of ranking them
    (criteria.facts_list), and the site memo is the fact memo (memo.facts_html). The files follow the screens: a
    tract's text and a packet are written from the fact memo, the digest, the knowledge rows and the activity log
    leave out what their pages leave out, and a memo that is nothing without the scores (a pipeline's, a comparison's,
    a shortlist's), and a copy of the whole workspace, are refused with the reason (refusal).

WHAT A PERSON TYPED IS NEVER LOST TO IT (2026-12-26). A letter, an answer, a note or a project's criteria was read by
the same rules as any other line, and so could be shown short, or not at all. The page's forms were filled from what is
shown and sent back every box they held, so a save wrote the shortened text, or a blank, over the one on file. Now a
text a person typed is shown whole or not at all (typed), since a phrase cut out of it can turn it round ("They can
serve 40 acres, pipelines excepted"). A letter that is listed is shown whole, as it will be sent (it is the
workspace's own document); the utility's, which asks for a load in megawatts, is only counted. A row names its texts
that are not shown as they stand (own_words, `left_out`), and the form says so under its box; and a text that comes back
as it was shown is put back whole before it is saved (put_back). A line of a list, an alert's, a deadline's or an
event's, that is not shown keeps its row, its day and its place, and says that it is not shown (marked).

NOT CHANGED BY A PRESENTATION: what a webhook posts to the workspace's own endpoint and what the calendar feed holds,
both as they stand on file; the share link of a memo written with the scores, which still opens; and the scores
themselves, which a re-score keeps up to date behind the pages. A saved search's last run is kept for each portal apart
(app._run_cols): one watches the list of what meets the search, the other its Tier 1.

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
import bisect
import functools
import math
import os
import re
import sys
import unicodedata
from typing import Any, Iterator

_ETL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl")
for _p in (_ETL, os.path.dirname(os.path.dirname(_ETL))):
    if _p not in sys.path:                                # this module is loaded by itself too, without app.py's path
        sys.path.append(_p)
import ccnprovider                                        # noqa: E402
import landspec                                           # noqa: E402

_ASKED = (os.environ.get("ACRE_PRESENTATION") or "").strip().lower()
# Which presentation: the developer one ("developer"; "1", "on" and "true" still mean it) or its oilfield counterpart
# ("oilfield"). Both take the scoring model out; only the developer one takes the oil and gas subjects out.
_MODES: dict[str, str | None] = {**dict.fromkeys(("developer", "1", "on", "true"), "developer"), "oilfield": "oilfield",
                                 **dict.fromkeys(("", "0", "off", "false", "no", "none"))}
if _ASKED not in _MODES:                                  # ("dev" started the portal with its scores, and said nothing)
    raise SystemExit(f"ACRE_PRESENTATION is {_ASKED!r}: it is developer or oilfield; off, or left out, is the portal "
                     "with its scores")
MODE = _MODES[_ASKED]
ON = MODE is not None
OILFIELD = MODE == "oilfield"

# keys of the scoring model, dropped wherever they appear in a response
# (two answers hold the workspace's own reasons for turning sites down under "reasons", with how often: _own_list)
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
    # what a market fact did to the scoring model's price card, in the answer to the one who filed it
    "price_card",
    # the most the program could pay for the land, which the opening of an offer is held under (offers.suggest)
    "ceiling", "ceiling_basis", "over_ceiling",
})
# where "verdict" is a summary sentence, not the scoring model's: the entitlement timeline's ("about 14 months")
KEEP_VERDICT = frozenset({"timeline"})
# fact-line topics that are oil, gas or mineral subjects
# Blocks built for other kinds of project that the presentation page never draws: industrial tax incentives (abatements,
# JETI), wholesale power-price economics, and the comparison against the residual land value. And the development
# allowances' dollar ranges, which developers read as a verdict on the tract: they stay off the property screens.
OFF_TOPIC_KEYS = frozenset({"incentives", "incentive_facts", "power_economics", "power_facts", "against_residual",
                            "budget",
                            # Acre's own valuations of the tract (an estimated acquisition, the pasture average times its acres,
                            # a comparable-implied value): a price put on the property is read as a verdict on it, so the value
                            # ledger keeps the roll's and the market's figures only
                            "modeled"})
# (and the sentence that holds a price on file against the most the program could pay, or is worked out from it: a list
# loses the one entry, by _OTHER_FRAGMENTS, and any other sentence goes whole, since what is left of it says nothing,
# 2026-12-26)
_MODELED = re.compile(r"\bestimated acquisition\b|raw-dirt floor|comparable implied value|\bcentral residual\b|"
                      r"\bresidual land value\b", re.I)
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
                         # and its wells on the tract and at its line (the property_line row beside it stays)
                         "property_line_wells",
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
    # (not the City of Mineral Wells, water that is mineralized, a sewer's lateral, a survey's block W-1, or the permit
    # of a water well)
    r"\boil\b|\boilfields?\b|\bgas\b|petroleum|pipe ?lines?\b|"
    r"\bmineral(?:s|_\w+)?\b(?! (?:wells?|springs?|water|content|soils?)\b)|royalt|\brrc\b|"
    r"railroad commission|injection well|disposal well|\bfrac(?:k|king)?\b|\brig supply\b|pay zones?|"
    r"(?<!sewer )(?<!service )(?<!irrigation )(?<!canal )\blaterals?\b(?! (?:support|sewer|earth)\b)|"
    r"(?<!block )(?<!blk )(?<!lot )(?<!tract )\bw-1\b|(?<!water well )drilling permit|plugged well|\bo&g\b|hydrocarbon|"
    r"\blease(?:s|d|hold)?\b|\bproduced[- ]waters?\b",
    re.I)
SCOREWORDS = re.compile(r"\bscore[ds]?\b|\breadiness\b|\bverdict\b|\btier 1\b|\branked\b|(?<!-)\bweighted\b|\bweak:|"
                        r"\bheuristic range\b|\bimputed placeholder\b", re.I)
VERDICTS = re.compile(r"\bINVESTIGATE\b|\bLIKELY (?:NO-)?GO\b|"
                      # and as the titles of the scored memos count and give them (2026-12-26)
                      r"\b\d+ likely (?:no-)?go\b|\bdevelop and sell lots \d+(?:\.\d+)?/100")
# The alerts, a site's events and the webhook events that are the scoring model's own, left out where the mode is on: a
# parcel that entered or left Tier 1, a site whose score moved. A search of the mode raises its own (list_entered,
# list_left).
SCORE_KINDS = frozenset({"new_tier1", "left_tier1", "site_changed", "rescored"})
# a webhook event's description (hooks.EVENTS) as the page says it: without how a finding was weighed, and without the
# aside for the program that reads the post
EVENT_SAID = {"diligence": "a document in the data room carries a serious finding",
              "assigned": "a site was assigned to a person", "mention": "a person was named with @ in a site note"}
# fragments a source string names oil and gas layers with; taken out, the rest of the string kept
_OILGAS_FRAGMENTS = [re.compile(p, re.I) for p in (
    r",\s*RRC pipelines(?: in service)?", r"RRC pipelines(?: in service)?,\s*", r",\s*RRC wells(?:, laterals)?(?: and pipelines)?",
    r",\s*the Railroad Commission's wells(?:, laterals)?(?: and pipelines)?", r",\s*pipelines", r"\s*and RRC pipelines",
    r",\s*pipeline corridors", r"\s*and the (?:transmission and )?pipeline corridors",
    r"\s*and pipeline(?! easements?\b)",
    r",\s*a pipeline(?= or)", r",\s*RRC(?=\s*[;)])")]
# and the residual land value's and the default target's, taken out in either presentation
_OTHER_FRAGMENTS = [re.compile(p, re.I) for p in (
    r";\s*residual land value[^;]*", r"(?:^|(?<=: ))residual land value[^;]*(?:;\s*|$)",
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
                     # (its note on an input, and not what a blank means in the table of a county's reads); and a
                     # utility's words after the megawatts it confirmed, which go with them: they name nobody
                     r"^the response says: |"
                     r"(?:not measured — |\()the pass has not run here", re.I)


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
    # where the evidence register says a value stands: the card it names is the scoring model's
    (re.compile(r"^the price card$"), "the value ledger"),
    # a will-serve request sized to the default target's volume asks for capacity, unsized
    # (a volume under one acre-foot is said to two decimals, and one too small to say as "under 0.01")
    (re.compile(r"capacity for (?:under )?[\d,.]+ acre-ft/yr and the connection cost"),
     "capacity and the connection cost"),
    # and a question to the groundwater district asked about the tract, not about the target's volume
    (re.compile(r"about permitted production for (?:under )?[\d,.]+ acre-feet a year and"),
     "about permitted production and"),
    (re.compile(r"whether (?:about|under) [\d,.]+ acre-feet a year is permittable on"),
     "what production is permittable on"),
    # nor to the volume of a will-serve, a well's yield or an offer's condition on water
    (re.compile(r"^(a will-serve) for (?:under )?[\d,.]+ acre-feet a year(?: \([^)]*\))? "
                r"(?=and the connection cost)"), r"\1 "),
    (re.compile(r"^(rule-of-capture supply) for (?:under )?[\d,.]+ acre-feet a year(?=: )"), r"\1"),
    (re.compile(r"^(a permit path from .{1,90}?) for about [\d,.]+ acre-feet a year(?=; )"), r"\1"),
    (re.compile(r"^(a supply) of about [\d,.]+ acre-feet a year (?=confirmed by )"), r"\1 "),
    # a figure by well depth is asked of the district with what the tract's acres would be permitted at the least
    # of them: the comparison with the assumed volume is left out (2026-12-16)
    (re.compile(r"(would be permitted (?:under )?[\d,.]+ acre-ft/yr) against (?:under )?[\d,.]+ needed"), r"\1"),
    # and a district's application threshold is said as the rule it is, with no volume held to it
    (_THRESHOLD, _threshold_rule),
    # a retail territory on a national map says whose area the tract lies in, not that the utility serves it: territories
    # overlap at county scale, and only the utility's own answer to a service request confirms service
    (re.compile(r"^served by (.+?) \(([^)]*)\) — the interconnection request goes there \(HIFLD territories\)$"),
     r"inside the mapped retail service territory of \1 (\2; HIFLD territories) — the utility's answer to a "
     r"service request confirms who serves the tract"),
    # an offer without its amount (the note at _BID), in the lines the platform writes of it: the activity log's and a
    # site's history, the deadline and the next step it sets, and what the negotiation and the knowledge pages tell
    (re.compile(r"((?:^|: |\(|— )(?:(?:(?:answer the )?counter|letter of intent|offer to purchase)(?: (?:received|"
                r"out|drafted|sent|countered|accepted|rejected|expired))?(?: [\d-]{10}| on [^$:]{1,90}?)?|(?:offer )?"
                r"accepted)) at \$[\d,]+(?: \(\$[\d,]+ an acre\))?"
                r"(?=[).]?$|: \w+ → \w+$| (?:on|of|since|by) [\d-]{10})", re.I), r"\1"),
    # (and in the alert that such a deadline raises: "Overdue 2026-12-20: Answer the counter at $... — Bell 1234")
    (re.compile(r"^((?:Overdue|Due) [\d-]{10}: (?:(?:answer the )?counter|letter of intent|offer to purchase)"
                r"[^$—]{0,90}?) at \$[\d,]+(?: \(\$[\d,]+ an acre\))?(?= — )", re.I), r"\1"),
    (re.compile(r"^(Answer the counter of [\d-]{10}) \(the gap is [^)]*\)$"), r"\1"),
    (re.compile(r"^(The other side's last figure): \$[\d,]+(?: \(\$[\d,]+ an acre\))? on ([\d-]{10})(?:; the gap is "
                r".*)?\.$"), r"\1 is of \2."),
    (re.compile(r"(\d offer\(s\) accepted) at a median [\d,]+ an acre"), r"\1"),
    (re.compile(r"offers accepted at a median \$[\d,]+ an acre \(n=(\d+)\)"), r"\1 offers accepted"),
    # the other lines of the activity log (2026-12-26): what was done, by whom and when, without the result of the
    # workspace's investment model, or how the scores split a search's finds
    (re.compile(r"^(saved an investment model for [^:]+|Investment model saved): .*$", re.S), r"\1"),
    (re.compile(r"^(searched: .*) → [\d,]+ qualified, \d+ Tier 1$", re.S), r"\1"),
    # what the oilfield lens is not (oilfieldlens.IS_NOT), without its last words: no part of a score
    (re.compile(r", and no part of the Readiness Water score\b"), "")]


# The index's grade over a window around the centre point (3DEP at 30 m): the tract's own grade, measured on its outline at
# 10 m, is on the identity card, and two slope figures by two methods side by side read as a contradiction.
_WINDOW = re.compile(r"\bover the parcel window\b", re.I)


# A sentence that describes a line crossing the tract on its easement: a corridor on the ground, kept whole (see the
# note), with the index's own of a pipeline before the tract is measured. What a text says beside it is read as any
# other (2026-12-26): a person's note that a line crosses, that the lease has ended and that the tract is in Tier 1 was
# shown whole for its first words. The sentence is read from the article before the line, with what the line carries.
_ARTICLE = r"(?:an?|the|one|this|that) "
_CORRIDOR_FACT = re.compile(
    rf"(?:\b{_ARTICLE}(?:(?!{_ARTICLE})[^\s;]+ ){{0,6}}?)?"
    r"(?:\bline\b.{0,120}?\bcrosses (?:the tract )?for\b.{0,80}?\beasement\b|"
    r"\bpipeline \(.{0,120}?\) crosses within \d+ m\b(?: — an easement on the plat(?: \(RRC\))?)?)", re.I)
_HELD_UNDER = re.compile(r"\bleases?\b|\bleased\b|\bminerals?\b|royalt", re.I)


def _corridor_row(v: dict) -> bool:
    """A geometry or encumbrance row that is a pipeline corridor crossing the tract (kept, as a corridor)."""
    return v.get("key") == "pipelines" or v.get("kind") in ("pipeline", "pipelines")


# A LINE ON THE PUBLIC RECORDS IS READ BY ITS KEY (2026-12-26). A tract's lines (`lines`, by their keys, and the rows of
# the evidence register made of them) were read as any text, and one word in an aside took the whole of a line: the
# water and sewer certificates went for "no gas pipeline within 25 km", the drinking-water system for the
# "data-validity score" of its water audit, a county's rainfall for an "area-weighted" series, a leaking tank for being
# a petroleum one, and five sources for saying that no score uses them. At 120 made-up points in 120 counties the
# developer presentation lost 1,220 of 8,575 lines on neither subject that it leaves out, and the oilfield one 520, with
# no word of it. The key says what a line is about. One on oil, gas or minerals (OILGAS_KEYS) leaves the developer
# presentation, and any other is told in its source's words, whatever they are, without what it says of the platform's
# own scores and, in the developer presentation, of the nearest gas pipeline. How many a section leaves out is counted
# (lines_left_out).
#   Two leave both presentations whatever their words, and are not in the two numbers above: the electric line, which
# measures the tract for a large load (hosting capacity, plants, the interconnection queue), and the tax incentives, a
# block neither draws (OFF_TOPIC_KEYS).
_LINES_OUT = frozenset({"power", "incentives"})
_OF_THE_SCORES = [re.compile(p) for p in (
    r"(?:;|,) (?:and )?not used in (?:any score|scores or the price card|the price card or scores|ACRE's scores)\b",
    r"; not on the price card\b", r" · growth \d+/100\b", r"^growth \d+/100(?: · | — )")]
_OF_A_PIPELINE = [re.compile(p) for p in (
    r"(?:^| · )(?:no gas pipeline within [\d,]+ km|[^·—]{0,60}? pipeline [\d,.]+ k?m)(?= · | — )",
    r"; a pipeline is a tap to negotiate, not a service line\b")]


def unscored(text: str) -> str:
    """A line on the public records without what it says of the platform's own scores."""
    for rx in _OF_THE_SCORES:
        text = rx.sub("", text)
    return text.removeprefix(" — ").removeprefix(" · ")


def line(key: str, text: str) -> str | None:
    """A tract's line on the public records as the mode shows it, or None where it leaves the line out (the note
    above)."""
    if key in _LINES_OUT or (key in OILGAS_KEYS and not OILFIELD):
        return None
    text = unscored(text)
    for rx in [] if OILFIELD or key != "utilities" else _OF_A_PIPELINE:
        text = rx.sub("", text)
    return text.removeprefix(" — ").removeprefix(" · ")


def lines_left_out(lines: dict | None) -> int:
    """How many of a section's lines the mode does not show, for the page to say so."""
    return sum(1 for k, t in (lines or {}).items() if t and line(k, str(t)) is None)


def _of_a_line(v: dict) -> bool:
    """A row of the evidence register on one of the tract's lines, or on what the platform itself says beside them (its
    acres, its service area): not one of a value, whose source and basis a person may have typed."""
    return isinstance(v.get("claim"), str) and isinstance(v.get("key"), str) and "locator" in v and "." not in v["key"]


def _line_row(v: dict):
    """Such a row as the mode shows it: its claim is the line, and what the line is not is read with it."""
    claim = line(v["key"], v["claim"])
    if claim is None:
        return _DROP
    return {**v, "claim": claim, "limitation": line(v["key"], v["limitation"]) if v.get("limitation") else None}


# THE DATA ROOM (2026-12-26). The findings of its reader (diligence.read) are rows with a severity and an excerpt. One
# that a line crosses the tract, or has an easement on it, is the corridor again, and stays; one on another oil, gas or
# mineral subject goes from the developer presentation. A document used to go with it whole, out of the memo, its other
# findings too ("no access of record"), and the page said that nothing was flagged in a paper whose only finding was
# not shown. Now a document says how many of its findings are not shown (not_shown), and is never left out for one.
_LINE_FOUND = re.compile(r"^a pipeline (?:easement|or power line crossing shown)$")


# AN OFFER WITHOUT ITS AMOUNT (2026-12-26). What the workspace bids for a tract is no fact of the tract, and what it may
# bid at the most is the scoring model's. An offer, a counter and the rounds between them keep their letters, days,
# states, terms and conditions, and leave out what was bid with all that gives it away: the price of an acre, the money
# put down, the gap between the two sides, and the median of the offers accepted, which of one offer is its price. (The
# price had gone and the price of an acre stayed beside the acres.) Of the opening that the platform works out for an
# offer (offers.suggest) the terms are shown. A letter alone is whole, as it was sent.
_BID = frozenset({"per_acre", "earnest", "option_fee", "gap", "gap_pct", "median_accepted_per_acre", "accepted_range"})
_TERMS = frozenset({"acres", "feasibility_days", "closing_days", "expires_days", "extensions", "contingencies",
                    "not_shown", "why_none"})


def _of_offers(v: dict) -> bool:
    """A row of the workspace's offers, a negotiation's summary, or a county's tally of them (the note above)."""
    return "direction" in v and "price" in v or "our_last" in v or "median_accepted_per_acre" in v


def answered(rows: list[dict]) -> list[dict]:
    """Verification requests with what was answered to them as the mode shows it, for the sentences that the platform
    makes of an answer (a request's line, the engine's, the knowledge page's): each text of it, and the question, whole
    or said to be not shown. A phrase cut out of the sentence turned "the road and pipeline cross" into a road that
    crosses."""
    if not ON:
        return rows
    said = [{**r, "result": marked([dict(r["result"])], *r["result"])[0]} if isinstance(r.get("result"), dict)
            else dict(r) for r in rows]
    return marked(said, "question", "response")


def heard(entries: list[dict]) -> list[dict]:
    """What the workspace has learned (knowledge.entries), for the page and the memo that sum it up: a verified answer
    and the reason of an outcome with their texts as the mode shows them, and of a utility's answer on its megawatts
    only that it came, and in how many days, as the tract's own page counts it."""
    if not ON:
        return entries
    out = []
    for e in entries:
        fields = dict(e.get("fields") or {})
        if e.get("source") == "verification request":
            fields = {} if e["kind"] == "utility_response" else answered([{"result": fields}])[0]["result"]
        out.append({**e, "fields": marked([fields], "reason")[0]})
    return out


def learned(entries: list[dict]) -> list[dict]:
    """The same for its file, each entry as the mode shows it. It is read before the file's rows are made: they give
    each field a name of their own (f_price), which no rule here knows."""
    if not ON:
        return entries
    out = []
    for e in heard(entries):
        fields = marked([dict(e.get("fields") or {})], "answer", "source", "reason", "licence")[0]
        if e["kind"] == "price":                           # a market fact keeps its figure, with its source beside it
            fields["source"] = marked([{"source": e.get("authority")}], "source")[0]["source"]
            e = {**e, "authority": fields["source"]}
        if e["kind"] == "finding":                         # a document's findings, and how grave each is, side by side
            told = [(f, s) for f, s in zip(fields.get("findings") or [], fields.get("severities") or [])
                    if clean_text(str(f)) is not None]
            fields.update(findings=[f for f, _ in told], severities=[s for _, s in told])
        row = scrub({**e, "fields": fields})
        if isinstance(row, dict):
            if e.get("source"):                            # the platform's own word: a deal's "pipeline" is one
                row["source"] = e["source"]
            row["fields"] = {k: x for k, x in (row.get("fields") or {}).items()
                             if k != "source" or e["kind"] != "price"}
            out.append(row)
    return out


def _finding(f: dict):
    """A finding of the data room's reader as the mode shows it: the words it quotes are shown whole or said to be not
    shown."""
    if clean_text(str(f.get("label") or "")) is None:
        return _DROP
    return {**f, "excerpt": (typed(str(f["excerpt"])) or NOT_SHOWN) if f.get("excerpt") else None}


def room(docs: list[dict]) -> list[dict]:
    """The data room's documents as the mode shows them, each with how many of its findings are not shown. What a paper
    names and the reader does not count (`passed`) is not told: it is no finding, and its sentences are the paper's."""
    if not ON:
        return docs
    out = []
    for d in docs:
        had = d.get("findings") or []
        told = [y for y in (_finding(f) for f in had) if y is not _DROP]
        d = {k: v for k, v in d.items() if k != "passed"}
        out.append({**d, "findings": told, **({"not_shown": len(had) - len(told)} if len(told) < len(had) else {})})
    return out


# WATER SUBJECTS THAT CARRY A WORD OF THE OIL AND GAS VOCABULARY (2026-12-16). A surface-water right "for sale or
# lease" is water supply, and the Drilling Permit a groundwater district's rules ask of an application is a permit
# to drill a water well. Both lines went whole, for "lease" and for "drilling permit". The oil and gas test reads
# past those two phrases, past the water desk's list of the uses that its supply wells were drilled for, and past a
# pipeline's easement, which is the corridor on the ground (the module note) and part of what a tract's totals take
# out: without it "net developable 824.6 of 1,046.0 acres" went for each tract that a line crosses. It reads past no
# other: a line that also names an oil or gas subject still goes.
# And past the gas that a house is served with, a gas station, and the Railroad Commission's service where all that is
# said of it is that it did not answer: that sentence names the layers which could not be measured, the floodplain among
# them, and went whole, so that the acreage read as if they had been (2026-12-26).
_SERVED = (r"\b(?:electric\w*|sewer\w*|telephone|telecom\w*|cable|power|light|utilit(?:y|ies)|drainage)"
           r"[ ,/&()]+(?:and |or )?(?:natural )?gas\b(?! (?:pipe|lease|well|plant|field))|"
           r"\bwater[ ,/&()]+(?:and |or )?(?:natural )?gas (?:lines?|mains?|service|utilit\w*|meters?)\b|"
           r"\b(?:natural )?gas[ ,/&()]+(?:and |or )?(?:electric\w*|sewer\w*|telephone|telecom\w*|cable|power|light|"
           r"utilit(?:y|ies)|water(?=[ ,/&()]+(?:and |or )?(?:electric|sewer|telephone|telecom|cable|power|drainage))|"
           r"water (?:lines?|mains?|service|utilit\w*)|service|meters?|tanks?|stations?)\b|\bpropane(?: gas)?\b")
_WATER_RIGHT = re.compile(r"\bsurface-water right is for sale or lease\b|\braw water for sale or lease\b|"
                          r"\bpublic supply, industrial and rig supply\b|\bpipeline easements?\b|"
                          r"\bpipelines \(the Railroad Commission's service did not answer\)|" + _SERVED, re.I)
_RULE_ASKS = re.compile(r": of an application (?:over|of) [^:]*? the rules ask ")
_WELL_PERMIT = re.compile(r"\bdrilling permit\b", re.I)


# HOW A TEXT READS (2026-12-27). Each pattern here has one plain space between two words, and a plain hyphen. A text
# that is pasted from a letter, a slide or a web page holds the end of a line inside a phrase, two spaces, spaces and
# hyphens that do not break, letters printed as one and marks that are not seen, and a page draws them all alike: words
# that were held back when typed were shown when pasted. So a text is judged as it reads, and told as it stands.
_UNSEEN = re.compile("[\u00ad\u200b-\u200d\u2060\ufeff]")
_HYPHEN = re.compile("(?<=\\w)[\u2010-\u2013\u2212](?=\\w)")


def _as_read(s: str) -> str:
    """A text with plain spaces and hyphens, as its reader has it (the note above)."""
    if s.isascii() and s.isprintable() and "  " not in s:
        return s
    return " ".join(_HYPHEN.sub("-", unicodedata.normalize("NFKC", _UNSEEN.sub("", s))).split())


def _judged(t: str) -> str:
    """The text the oil and gas test reads (the note above)."""
    t = _WATER_RIGHT.sub(" ", t)
    return _WELL_PERMIT.sub(" ", t) if _RULE_ASKS.search(t) else t


def _reworded(s: str) -> str:
    """The platform's own sentences, said without what the mode leaves out of them (_REWRITE)."""
    for rx, b in _REWRITE:
        s = rx.sub(b, s)
    return s


def _of_the_model(t: str) -> bool:
    """Whether a text speaks of the scoring model, its verdicts or its target, which either presentation leaves out."""
    return any(rx.search(t) for rx in (SCOREWORDS, VERDICTS, _LOAD, _MODELED, _TARGET, _WINDOW))


def _of_a_corridor(s: str) -> bool:
    """Whether a text says of a line, or of several, that it crosses the tract on its easement, and nothing beside that
    on a subject the mode leaves out (the note at _CORRIDOR_FACT)."""
    if not (lines := _CORRIDOR_FACT.findall(s)):
        return bool(_LINE_FOUND.match(s))
    crossing = re.sub(r"\((?:[^()]|\([^()]*\))*\)", " ", " ".join(lines))     # an operator's name may hold any word
    beside = _CORRIDOR_FACT.sub(" ", s)
    return not (_of_the_model(f"{crossing} {beside}")
                or not OILFIELD and (OILGAS.search(_judged(beside)) or _HELD_UNDER.search(f"{crossing} {beside}")))


# What the engine tells of the data room in a sentence: its documents' findings, by how grave each is (readiness). Each
# is read by itself and those that the mode leaves out are counted, as in the room's own lines (room): one on an oil and
# gas lease took the covenants and the encroachment beside it along (2026-12-26).
_ROOM_SAID = re.compile(r"^(data room: \d+ documents? read(?: \([^)]*\))?|material findings in the data room|"
                        r"the data room holds a blocking finding)((?: — [\w' ]+)?: .+)$", re.S)
_GRAVITY = r" — (?:blocking|material|in the buyer's favour|noted)"
_BY_GRAVITY = re.compile(rf"((?:{_GRAVITY})?: )(.+?)(?={_GRAVITY}: |$)", re.S)
# And a line of the portal's own list of its routes (the Data page): the pipeline it speaks of is a deal's.
_ROUTE = re.compile(r"^(?:GET|POST|PATCH|PUT|DELETE) /api/")


def _of_these(parts: list[str], told: list[str]) -> str:
    """The parts of a sentence that the mode tells, and how many it does not."""
    n = len(parts) - len(told)
    return "; ".join([*told, *([f"{n} {'more ' if told else ''}{NOT_SHOWN}"] if n else [])])


def _room_said(m: re.Match[str]) -> str:
    """What the engine tells of the data room, as the mode shows it (the note above)."""
    def part(p: re.Match[str]) -> str:
        said = p[2].split("; ")                            # "an encroachment (Survey)"
        return p[1] + _of_these(said, [x for x in said if clean_text(x.rsplit(" (", 1)[0]) is not None])
    return m[1] + _BY_GRAVITY.sub(part, m[2])


def clean_text(s: str) -> str | None:
    """A string with its oil and gas fragments taken out; None when the subject is the string itself. It is judged as it
    reads (_as_read), and keeps its lines and spaces, but where the end of a line hid a part that is taken out."""
    read = _as_read(s)
    t = _cleaned(read)
    if t is None or read == s:
        return t
    if t == read:
        return s
    own = _cleaned(s)
    return own if own is not None and _as_read(own) == _as_read(t) else t


def _cleaned(s: str) -> str | None:
    if m := _ROOM_SAID.match(s):
        return _room_said(m)
    if _of_a_corridor(s) or _ROUTE.match(s) and not _of_the_model(s):
        return s
    t = s = _reworded(s)
    for f in (_OTHER_FRAGMENTS if OILFIELD else _FRAGMENTS):
        t = f.sub("", t)
    if ((OILGAS.search(_judged(t)) and not OILFIELD) or _of_the_model(t)
            or (t != s and not re.sub(r"^[\w ]+:\s*", "", t).strip())):
        return None
    return t


def shown(v: str, key: str | None = None) -> str | None:
    """A text as the mode shows it under a key: whole where the key holds a name, an identifier or a code."""
    return v if key in _FREE_TEXT else clean_text(v)


def scrub(v, key: str | None = None) -> Any:
    """The response as the presentation shows it (see the module note). Lists keep their order."""
    if isinstance(v, dict):
        # a row of Acre's own valuation of the tract (the value ledger's "modeled" kind, and its evidence entry)
        if v.get("kind") == "modeled" or str(v.get("key") or "").startswith("value.modeled"):
            return _DROP
        # a pipeline crossing the tract: a corridor on the ground, kept as it is (its rings and numbers are not text to judge)
        if _corridor_row(v):
            return dict(v)
        if "severity" in v and "excerpt" in v:     # a finding of the data room's reader (room)
            return _finding(v)
        if key == "lines":                         # the tract's lines, each read by its key (line)
            return {k: x for k, x in ((k, line(k, x) if isinstance(x, str) else x) for k, x in v.items())
                    if x is not None or v[k] is None}
        if _of_a_line(v):
            return _line_row(v)
        if set(v) == {"key", "head", "text"}:      # one of them on the water desk (waterdesk.availability)
            text = line(v["key"], v["text"])
            return _DROP if text is None else {**v, "head": line(v["key"], v["head"]), "text": text}
        if "report" in v and "yield_gpm" in v:     # a groundwater well as its driller reported it (waterdesk)
            return dict(v)
        # a row that is itself an oil or gas measurement (a geometry constraint, an evidence finding), read on its own
        # text; a task is a person's, and one whose words the mode does not show is listed with its day (marked)
        memo = "token" in v and bool(told_memos([v]))      # its title is a name: a project's, a tract's (told_memos)
        for name in () if "due_at" in v or memo else _ROW_NAMES:
            t = v.get(name)
            if isinstance(t, str) and ((OILGAS.search(_judged(t := _as_read(t))) and not OILFIELD)
                                       or _RESIDUAL.match(t)):
                return _DROP
        out = {}
        # labels, counts or acres by kind (a market fact's is "price", an encumbrance's "pipeline"), not fields of a row
        by_kind = key in ("kinds", "by_kind")
        bid = _BID if _of_offers(v) else ()
        for k, x in v.items():
            if k in bid:                           # an offer without its amount (the note at _BID)
                continue
            if by_kind and k == "modeled":
                continue
            if memo and k == "title":
                out[k] = x
                continue
            if k == "suggested" and isinstance(x, dict):
                x = {n: y for n, y in x.items() if n in _TERMS}
            if _own_list(k, x, v):             # the workspace's own reasons, or the projects a tract is in
                out[k] = scrub(x, k) if k == "pipeline" else _own_reasons(x)
                continue
            if OILFIELD and (k in OILFIELD_WHOLE or (k in OILGAS_KEYS and isinstance(x, str))):
                out[k] = x                     # the lens, or an oilfield row's own sentence: its words are its source's
                continue
            if isinstance(x, str) and (k == "letter" or (k == "body" and "question" in v)):
                # a letter, an offer's or a verification request's: shown as it will be sent
                out[k] = x
                continue
            if k == "text" and isinstance(x, str) and "understood" in v:
                out[k] = typed(x)              # a search's sentence, which a page asks again
                continue
            if k == "ignored" and isinstance(x, list) and "understood" in v:
                out[k] = [t for t in x if typed(t) is not None]    # (its parts that no rule read, each whole: unsaid)
                continue
            if k == "summary" and isinstance(x, str) and "authority" in v and "question" in v:
                # a request's line, made of its answer as told (answered)
                out[k] = None if _of_the_model(_as_read(x)) else x
                continue
            if k in _ANSWERS and "days_range" in v:
                out[k] = x                     # what an authority answered, each text of it read already (heard)
                continue
            if k == "dataroom":
                out[k] = x                     # the room's lines, made of the findings as the mode shows them (room)
                continue
            if k == "text" and isinstance(x, str) and v.get("kind") in (*NAMES_A_SEARCH, "diligence"):
                out[k] = alert_told(v)         # an alert that is read by its parts
                continue
            if (k == "moved" and isinstance(x, (dict, list))) or (k == "tier" and isinstance(x, int)):
                continue                       # a readiness before and after; the search tier a site was added at
            if k == "price" and v.get("source") and "per_acre" in v:
                # a market fact's own figure, with its source: the value ledger gives it too
                out[k] = x
                continue
            if not by_kind and ((k in SCORE_KEYS and not (k == "verdict" and key in KEEP_VERDICT))
                                or (k in OILGAS_KEYS and not OILFIELD) or k in OFF_TOPIC_KEYS):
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
            if key == "kinds" and x in ("modeled", "pipeline"):        # (a corridor's kind is a name in the list)
                if x == "pipeline":
                    out.append(x)
                continue
            y = scrub(x, key)
            if y is _DROP or (isinstance(x, str) and y is None):
                continue
            out.append(y)
        return out
    if isinstance(v, str):
        return shown(v, key)
    return v


class _Drop:
    pass


NOT_SHOWN = "not shown in this presentation"


# an authority's answers on the knowledge page (a permit among them is a district's or a road's, and no well's)
_ANSWERS = frozenset({"stations", "in_service", "processes", "permits"})


def _own_list(k: str, x, row: dict) -> bool:
    """A list that is the workspace's own under a name the rules read otherwise: its reasons for the sites it turned
    down (beside the count of them), what its documents were found to say, in pairs with how often, and a tract's
    projects (under "pipeline", the name of an oil and gas subject)."""
    if not isinstance(x, list):
        return False
    return (k == "reasons" and "rejected" in row
            or k == "findings" and all(isinstance(r, (list, tuple)) and len(r) == 2 for r in x)
            or k == "pipeline" and all(isinstance(r, dict) and "project_id" in r for r in x))


def commonest(rows: list, n: int) -> list:
    """The `n` commonest of the workspace's reasons for the sites it turned down, or of its documents' findings: of
    those that the mode tells, with a last row for the rest. Cut before that, a list of five could hold none that is
    told, with others behind them."""
    return _own_reasons(rows, n) if ON else rows[:n]


def named(rows: list) -> list:
    """Those of such a list that a sentence can name: all but the row that counts what is not shown."""
    return [r for r in rows if r[0] != NOT_SHOWN]


def _own_reasons(rows, most: int | None = None) -> list:
    """Why the workspace turned sites down, in its own words with how often ({reason, n}, or a pair of them), and the
    findings of its documents in the same pairs, `most` of them: each by the rule for a typed text, and those left out
    counted together in a last row (a pair whose text went, and not its count, printed as "1 ×undefined")."""
    out, hidden, pairs = [], 0, True
    for r in rows:
        pairs = not isinstance(r, dict)
        text, n = (r[0], r[1]) if pairs else (r.get("reason"), r.get("n"))
        said = typed(str(text or ""))
        if said and said != NOT_SHOWN:
            out.append([said, n] if pairs else dict(r, reason=said))
        else:
            hidden += int(n or 0)
    out = out[:most]
    if hidden:
        out.append([NOT_SHOWN, hidden] if pairs else {"reason": NOT_SHOWN, "n": hidden})
    return out


# ------------------------------------------------------------------ what a person typed (the module note) --

def _bare(v) -> str:
    """A text without its spacing: a box on a page drops the line breaks, or writes them its own way."""
    return "".join(str("" if v is None else v).split())


def typed(v, key: str | None = None) -> Any:
    """What the mode shows of a text a person typed (under a key, as `shown`): the whole of it, or None. Where a phrase
    would be cut out of it nothing is shown, since the rest can say something else; a sentence of the platform's own
    that is kept among them (an offer's line of the history) is said without what the mode leaves out of it. Of a
    request's structured answer, field by field."""
    if isinstance(v, dict):
        seen = scrub(v)
        seen = seen if isinstance(seen, dict) else {}
        return {k: x for k, x in seen.items() if not isinstance(v[k], str) or x == v[k]}
    t = shown(v, key)
    return t if t in (v, _reworded(v)) else None


def withheld(v, key: str | None = None) -> bool:
    """Whether the mode does not show a stored text, or a request's structured answer, as it stands."""
    if not ON or not isinstance(v, (str, dict)) or not v:
        return False
    return typed(v, key) != v if isinstance(v, dict) else bool(v.strip()) and typed(v, key) != v


def own_words(rows: list[dict], *fields: str) -> list[dict]:
    """The rows as the mode shows the texts a person typed in them, each row naming those that it does not show as they
    stand (`left_out`)."""
    for r in rows if ON else ():
        gone = [k for k in fields if withheld(r.get(k), k)]
        if gone:
            r.update({k: typed(r[k], k) for k in gone}, left_out=gone)
    return rows


def marked(rows: list[dict], *fields: str) -> list[dict]:
    """The rows of a list, each saying of a line the mode does not show that it is not shown: the row keeps its day and
    its place, where a blank would read as nothing on file."""
    for r in rows if ON else ():
        for k in fields:
            if withheld(r.get(k), k) and typed(r[k], k) is None:
                r[k] = NOT_SHOWN
    return rows


_QUOTED = re.compile(r"“.*”", re.S)
NAMES_A_SEARCH = ("list_entered", "list_left", "search_read")            # (or the project of a search_read)


def alert_told(a: dict) -> str:
    """An alert's sentence as the mode shows it: whole, or said to be not shown. Two are read by their parts: the name a
    person gave a saved search (or a project) is a name there, as the list of them shows it, and of a document's
    findings each is told by itself and the rest are counted."""
    t = str(a.get("text") or "")
    if a.get("kind") in NAMES_A_SEARCH and not withheld(_QUOTED.sub("“”", t), "text"):
        return t
    head, dash, said = t.partition(" — ")
    if a.get("kind") == "diligence" and dash and not withheld(head, "text"):
        parts = said.split("; ")
        return head + dash + _of_these(parts, [p for p in parts if not withheld(p)])
    return (typed(t, "text") or NOT_SHOWN) if t.strip() else t


def alerts_told(rows: list[dict]) -> list[dict]:
    """The alerts of a list as the mode shows them, one that is not shown as it stands naming its text (`left_out`: the
    form that makes a task of it tells)."""
    for a in rows if ON else ():
        t = alert_told(a)
        if t != str(a.get("text") or ""):
            a.update(text=t, left_out=["text"])
    return rows


def unsaid(profile: dict) -> dict:
    """How many of the conditions that a search read, and of the parts that it did not, the mode does not name: the page
    says so, where its list would seem to be of all that the sentence asks. (A part stands in the asker's words.)"""
    gone = {k: sum(says(t) is None for t in profile.get(k) or [])
            for k, says in (("understood", clean_text), ("ignored", typed))}
    return {k: n for k, n in gone.items() if n}


def sourced(m: dict) -> dict:
    """A tract's market facts as the mode shows them: a figure is told with where it comes from or not at all, so a
    source or a licence that is not shown is said to be not shown, and the figure stays."""
    out = marked([dict(m)], "asking_source", "asking_licence", "last_sale_source", "last_sale_licence")[0]
    if out.get("comps"):
        out["comps"] = marked([dict(c) for c in out["comps"]], "source", "licence")
    return out


def outstanding(lines: list[str], n: int) -> list[str]:
    """What is still to do on a tract, the first `n` lines of those that the mode tells: cut before that, they gave
    their places to lines that it leaves out."""
    if not ON:
        return lines[:n]
    asked = lines if OILFIELD else [x.replace("(easements, access, minerals, ", "(easements, access, ") for x in lines]
    return [t for t in map(clean_text, asked) if t][:n]


def left_out(rows: list[dict]) -> int:
    """How many rows of a list the mode does not show, for the page to say so."""
    return sum(1 for r in rows if scrub(r) is _DROP) if ON else 0


def listed(rows: list[dict]) -> list[dict]:
    """The rows of a list that the mode shows, so that a count of them is of what is listed (the research plan read "of
    26" over sixteen questions, and the evidence register "93 findings" over seventy-two)."""
    return [r for r in rows if scrub(r) is not _DROP] if ON else rows


def put_back(sent: dict, stored: dict, *fields: str) -> dict:
    """What a form sent, with each text on file put back whole where what came for it is only what the mode showed of
    it. A text that was changed on the page stays as it was sent, and so does a text the mode shows whole, an emptied
    one included."""
    for k in fields:
        if k in sent and withheld(stored.get(k), k):
            if _bare(sent[k]) in (_bare(typed(stored[k], k)), _bare(NOT_SHOWN)):
                sent[k] = stored[k]
    return sent


def asks(letter, question) -> bool:
    """Whether a letter still puts a question in its own words, or none came. A letter is shown whole, so that an amount
    in it can be corrected where the question beside it was shown without one: the question on file is then no longer
    the letter's."""
    return not _bare(letter) or _bare(question) in _bare(letter)


def put_back_answer(sent: dict, stored: dict | None) -> dict:
    """put_back for a request's structured answer, whose form leaves out the boxes that are empty. An answer the mode
    does not show at all (a row that is an oil and gas subject) comes back empty, and is put back whole."""
    if not (ON and stored):
        return sent
    seen = typed(stored)
    for k, v in stored.items():
        if seen.get(k) != v and _bare(sent.get(k)) in (_bare(seen.get(k)), _bare(NOT_SHOWN)):
            sent[k] = v
    return sent


def put_back_rows(sent: list, stored: list[dict], on_file: bool = True) -> list:
    """The conditions of an offer that a form sent, whole or by their keys, as they stand among those on file: one that
    was shown short is whole again, and one that was not shown follows the one it follows there. A condition sent is one
    on file by its key and by the label it was shown under, each once and in order, since every condition of a person's
    own has the same key ("custom"); one whose label was changed is known by a key that only one has. Where `stored` is
    only what the platform suggests (not `on_file`), and nothing that was sent is of it, nothing joins it either: the
    offer goes with a person's own conditions, or with none. One that was not shown and was sent all the same, by a
    program that knows its key, stands there once."""
    if not ON:
        return sent
    rows = [r for r in stored if isinstance(r, dict)]
    seen = [scrub(r) for r in rows]
    left = sorted(range(len(rows)), key=lambda i: seen[i] is _DROP)
    at: dict[int, int] = {}                                # a condition on file -> its place among those sent

    def is_one(r, i: int, labelled: bool) -> bool:
        key = str(rows[i].get("key"))
        if not isinstance(r, dict):
            return isinstance(r, str) and r == key
        labels = [_bare(x.get("label")) for x in (seen[i], rows[i]) if x is not _DROP]
        return str(r.get("key")) == key and (
            _bare(r.get("label")) in labels if labelled
            else key != "custom" and sum(str(x.get("key")) == key for x in rows) == 1)
    for labelled in (True, False):
        for n, r in enumerate(sent):
            i = next((i for i in left if n not in at.values() and is_one(r, i, labelled)), None)
            if i is not None:
                left.remove(i)
                at[i] = n
    on = {n: rows[i] for i, n in at.items()}
    out = [[put_back(dict(r), on[n], *on[n]) if isinstance(r, dict) and n in on else r] for n, r in enumerate(sent)]
    for own in out:                                        # the word that a text is not shown is nobody's text
        own[:] = [{k: "" if x == NOT_SHOWN else x for k, x in r.items()} if isinstance(r, dict) else r for r in own]
    head: list[dict] = []
    for i, r in enumerate(rows if at or on_file else ()):
        if seen[i] is _DROP and i not in at:
            before = next((at[j] for j in range(i - 1, -1, -1) if j in at), None)
            (head if before is None else out[before]).append(r)
    return [*head, *(r for own in out for r in own)]


# What the mode does not write, and why: a memo that is nothing without the scores, and a copy that has to be whole.
_NOT_WRITTEN = {
    "memo": "this memo sets the tracts against the platform's own reading of them, which this presentation leaves "
            "out; write it with the presentation off",
    "workspace": "a copy of the workspace has to be whole, and this presentation leaves things out; make it with the "
                 "presentation off",
    # the developer presentation's alone: the oilfield one leaves nothing of the records desk out
    "package": "a research package and its register have to be whole, and this presentation leaves oil, gas and "
               "mineral instruments out; make them with the presentation off",
    "reviews": "the file of checks has to be whole, for the accuracy report, and this presentation leaves oil, gas and "
               "mineral instruments out; make it with the presentation off"}


def refusal(what: str) -> str | None:
    """Why the mode does not write a file, or None where it does, or where the presentation is off."""
    return _NOT_WRITTEN[what] if ON and not (OILFIELD and what in ("package", "reviews")) else None


# How the titles of the memos a presentation writes end: each presentation's own, since the oilfield one's hold the
# oil and gas subjects that the developer one leaves out. A memo written with the scores ends in neither.
_ENDS = {"developer": ("property fact memo", "property fact packet", "county fact brief", "counties' facts compared"),
         "oilfield": ("oilfield fact memo", "oilfield fact packet", "county oilfield brief",
                      "counties' oilfields compared")}
FACT_MEMO, FACT_PACKET, FACT_BRIEF, FACT_COUNTIES = _ENDS["oilfield" if OILFIELD else "developer"]
FACT_REPORT = "property fact report"                       # the developer presentation's (propertyreport.py)


@functools.lru_cache(maxsize=4096)
def _with_the_lens(path: str) -> bool:
    """Whether a memo's file holds the oilfield lens: until 2026-12-26 the title of such a memo ended as a developer
    presentation's does."""
    try:
        with open(path, encoding="utf-8") as f:
            return "The oilfield lens" in f.read()
    except OSError:
        return False


def told_memos(rows: list[dict]) -> list[dict]:
    """The memos on file as the mode lists them: those that a presentation wrote (known by how their titles end), and in
    the developer one none of the oilfield one's; not one written with the scores, which a click on its title would
    open. Each keeps its title, whatever the words of a project or a tract in it."""
    ends = (*_ENDS["developer"], FACT_REPORT, *(_ENDS["oilfield"] if OILFIELD else ()))
    return [r for r in rows if str(r.get("title") or "").endswith(ends)
            and (OILFIELD or not _with_the_lens(str(r.get("path") or "")))] if ON else rows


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
                        "electric_utilities", "electric_service",
                        # (whom a letter goes to is the holder or the district that the overview names whole)
                        "authority",
                        "aquifer", "zoning", "etj_of", "in_city", "highway_name", "nearest_road", "town_5k", "city_50k",
                        "survey", "abstract", "survey_label", "workspace", "user", "project", "search", "author",
                        "label_short"})
# and of the records desk (desk): an instrument's parties, the scan's own address in the delivery, the disclaimer of a
# research package, an effect on the title, read already (runsheet), and the class that colours a listed row's dot
_AS_FILED = _FREE_TEXT | {"grantors", "grantees", "parties", "plaintiff", "defendant", "page_parties", "path", "series",
                          "not_a_title_opinion", "effect", "chip", "class"}


def scrub_dict(d: dict) -> dict:
    """scrub for a payload that is a dict and stays one ({} when the whole of it is an excluded subject)."""
    out = scrub(d)
    return out if isinstance(out, dict) else {}


def scrub_response(data, path: str) -> Any:
    """The JSON a /api/ path returns in the mode. The session and the index status pass whole (they hold no score);
    everything else goes through scrub. The records desk's well, lateral, pay-zone and lease views leave the developer
    presentation only."""
    if path in ("/api/me",):
        if isinstance(data, dict):
            data = dict(data)
            data["presentation"] = MODE or "developer"
            data.pop("targets", None)
        return data
    if _ASSUMED.match(path):
        return {"why": NOT_PART}
    if path in _READ_ALREADY:
        return data
    # recorded instruments and their readings: they hold no score (the note below)
    if _DESK.match(path):
        return data if OILFIELD else desk(data)
    if not OILFIELD:
        data = _without_oilgas_records(data, path)
        if isinstance(data, _Answer):
            return data.body
    out = scrub(data)
    return None if out is _DROP else out


# what the power for a tract would cost and which incentives it could have, for a load that nobody asked for (they
# answer for the workspace's default, 150 MW): no page of a presentation draws them
_ASSUMED = re.compile(r"^/api/(?:site/[^/]+/[^/]+/(?:power|incentives)\.json|incentives/compare)$")


# the knowledge file, each entry of which has been read (learned), and the saved searches of the records desk
# (desk_searches), whose terms are given back as they were typed: one cut short would ask for something else
_READ_ALREADY = frozenset({"/api/knowledge/export", "/api/records/searches"})


class _Answer:
    """A response the developer presentation replaces whole."""
    def __init__(self, body):
        self.body = body


def _without_oilgas_records(data, path: str):
    """The records desk without its oil and gas views (the developer presentation): the wells around a tract, the
    pay-zone and lease analysis, and the header's and the statistics' counts of them. Its lists of instruments, and the
    instruments themselves, are desk's."""
    if _RECORDS_WELLS.match(path):           # the Railroad Commission's wells, laterals and pipelines around a tract: none shown
        return _Answer({"wells": [], "tract_rings": (data or {}).get("tract_rings") if isinstance(data, dict) else None})
    if _RECORDS_OILGAS.match(path):          # the pay-zone and lease analysis pages are oil and gas subjects whole
        return _Answer({"why": "not part of this presentation"})
    if isinstance(data, dict) and _RECORDS_TRACT.match(path):
        data = {k: v for k, v in data.items() if k not in ("wells",)}
        if isinstance(data.get("chips"), dict):   # instrument-kind counts, keyed by the kind's own name
            stay = {k: n for k, n in data["chips"].items()
                    if k == _OTHER_LEASES or not (OILGAS.search(k) or k in _OILGAS_CHIPS)}
            if isinstance(data.get("documents"), int):        # the count of what the list will show
                data["documents"] -= sum(data["chips"].values()) - sum(stay.values())
            data["chips"] = stay
    if isinstance(data, dict) and path == "/api/records/stats":
        data = {k: v for k, v in data.items() if not k.startswith("wells")}
    return data


_RECORDS_WELLS = re.compile(r"^/api/records/tract/[^/]+/[^/]+/wells$")
_RECORDS_OILGAS = re.compile(r"^/api/records/(?:tract/[^/]+/[^/]+/analysis|well)$")
_RECORDS_TRACT = re.compile(r"^/api/records/tract/[^/]+/[^/]+$")


# RECORDED INSTRUMENTS (2026-12-26). The desk lists what is recorded against a tract, and the developer presentation
# leaves out the instruments on oil, gas and mineral subjects. It did so without a word, and what it said in their
# place was at times wrong: a tract whose instruments were all leases read as one in a county with no records loaded;
# a lease found by a search stood in the table with its kind blank; a deed that reserves the minerals read as one that
# reserves nothing; and the runsheet's page did not open, since it read the analysis this mode does not serve. Now:
#   * an instrument on such a subject leaves the lists, the desk's and the delivered archive's, and each list says how
#     many it leaves out (not_shown, by the list's name); opened by its address, it answers that it is not part of the
#     mode;
#   * an instrument that is shown is shown as recorded. Its parties keep their names, whatever their business, and a
#     passage on such a subject says in its place that it is not shown;
#   * an easement stays, a pipeline's too, and its text with it: it is a corridor on the ground (the module note);
#   * the runsheet, on its page and in its files, lists the same instruments under their numbers in the whole list, and
#     says at its head that it is not the whole record (runsheet).
# The oilfield presentation shows the desk as it is: nothing on it is the scoring model's, and the rules for that took a
# person's check of a reading for the model's verdict (every one of them read as "unsure").
_DESK = re.compile(r"^/api/(?:archive/|records/(?:search$|dossier/|"
                   r"tract/[^/]+/[^/]+/(?:documents|doc/[^/]+|runsheet|copy-request)$))")
_OILGAS_CHIPS = frozenset({"Leases", "Pooling"})
_OTHER_LEASES = "Other leases and assignments"
# WHAT AN INSTRUMENT IS ABOUT is read from its title and the types its county's index gives it. The index writes those
# in the clerks' short forms, which hold none of the words OILGAS looks for (MIN & ROY CONV, MD, REL OGL): of the
# 48,124 instruments of the delivered Martin archive, by the types that index gives them, the mode listed 6,258 such
# mineral deeds, royalty conveyances and releases of leases. And every lease and every assignment was taken for one of
# oil and gas: a surface or a farm lease, the assignment of a lien, of rents or of an easement (132 with the pipelines'
# easements). One whose name does not say of what it is (Lease, ASG & BOS) still is, as the desk's own kinds take it
# (instruments.KIND). The short forms are read in the types alone, since one can be a name in a title (Roy, Pool), and
# a firm's name says nothing of the subject anywhere.
#   A pooled unit is read here and not from the kind, which is given for any name with UNIT in it: the restrictions of
# a subdivision's Unit 2 are none, and neither is a swimming pool.
_NUMBERED = r"(?! (?:owners?|no|number|[a-z]|one|two|three|four|five|six|seven|eight|nine|ten)\b| ?#?\d)"
_UNIT = (r"\b(?:desig?n?|decl?|ratif|dissol|amend|terminat|releas|creat|unitiz)\w*\.?(?: and \w+)?(?: of)?(?: the)?"
         r"(?: (?:pool(?:ed)?|gas|oil|prod(?:uction)?|operating|field))* units?\b" + _NUMBERED +
         r"|(?<!condominium )(?<!condo )\bunit (?:desig|decl|agr|oper|ratif|dissol)")
_SHORT_FORMS = re.compile(
    r"\bO ?[&+,/] ?G|\bO ?G ?[&+ ]*M?[&+ ]*LS?\b|\b\w{0,3}OG(?:M?LS?|MD|A)\b|\bOGM?\b|\bMIN\b|\bMI?NL\b|\bBLANKET MI\b|"
    r"\bROYA?\b|\bRAY D(?:EED)?\b|\b[GM]?M[ /]?D(?:ASG)?\b|\bMWD\b|\bM ?[&+] ?R(?:D|AY)?\b|\bNET PROF|\bAOL\b|\bW?ABOS|"
    r"\bMR(?:C\b|OR)|\bORRI?\b|\bNPRI?\b|\bNON-? ?PART\b|\bTERM RD\b|^(?:(?:C/?C|CORR?) )?RD$|\bP(?:AI)?D[- ]?UP\b|"
    r"\bPOO\b|(?<!swimming )\bPOOLE?D?\b|\bRATIF PD\b|\bWELLBORE|(?<!farm )\bPROD(?:UCTION)?\b(?! CREDIT)|\bNONPROD|"
    r"\b(?:SUPPL|MEMO?|JOINT) OPER\b|\bOPER\w*\.? A(?:G|\b)|\bOPERATOR\W?S? LIEN|\bJOA\b|\bPARTICIPATION AG|"
    r"(?<!property )\bDIV(?:ISION|N|SN)?\.? ORD|\bTRANSFER ORD|"
    r"\bSTIP\w*\.?(?: OF)?(?: \w+)? (?:I(?:NT\w*)?\b|MI\b|OWN)|(?<!EASEMENT )\bRENTAL DIV|"
    r"\bM?SWDA?\b(?= (?:AG|LEASE|LSE|WELL|PERMIT|ETC)|$)|"
    r"(?<!WATER WELL )\bDRILLING\b|\bDRLG\b|\bEXPLORATION\b|\bFARM-? ?IN\b|\bSEISM|\bDPU\b|"
    r"(?<!CONDOMINIUM )(?<!CONDO )\bUNIT (?:DES(?!C)|DE?SG|DEC|AG(?:R|MT)|OPER|RATIF|DISS|CORR|AM(?:E?ND?|D)\b|TERM\b|"
    r"REL\b)|\b(?:DES(?!C)\w*|DE?SG\w*|DEC|AM(?:E?ND?|D)|TERM|REL|CORR|SUPPL?|RATIF\w*|DISS\w*)\.? (?:OF )?UNITS?\b"
    + _NUMBERED, re.I)
# (the special warranty deed has the salt water disposal's letters, and keeps them where they stand alone, or with no
# more than what was done with the deed: corrected, recorded again, given)
_WARRANTY = re.compile(r"^(?:(?:CORR?(?:ECT(?:ED|ION|ING)?)?|C/?C|RE-? ?REC(?:ORD(?:ED|ING)?)?|GIFT|CASH|2ND|AMND|"
                       r"AMEND(?:ED)?)\.?[ &/]+)*(?:SWDA?$|SWD(?= ?(?:&|\+|/|W/|WITH\b)))", re.I)
# the same said in words, as a title says it, where the words alone would also be a firm's or a farm's
_WRITTEN_OUT = re.compile(
    r"\b(?:affidavits?|proof|history|assignments?|sale|conveyance|proceeds?|payment)\b[^,;]{0,40}?\b(?:non-? ?)?"
    r"(?:production|development of (?:the )?lease)\b(?! credit)|\bproduction (?:payment|sharing|unit|histor)|"
    r"(?<!easement and )(?<!easements and )\boperating agreements?\b|(?<!property )\bdivision orders?\b|"
    r"\btransfer orders?\b|\bstipulations?(?: and \w+(?: \w+)?)? of (?:\w+ ){0,3}(?:interests?|ownership)\b|"
    r"\boperator\W?s? liens?\b|\bparticipation agreements?\b|\bexploration (?:agreement|option|permit|licen[cs]e)|"
    r"(?<!water well )\bdrilling (?:agreement|contract|permit|unit|title)", re.I)
# (what is explored and drilled for, where it is not water)
_NO_WATER = (r"(?!\w*(?:,? (?:and|or|for|the|any|all|said|such|its|under\w*|fresh|potable|drill\w*|explor\w*|produc\w*|"
             r"develop\w*|us(?:e|ing)|sav(?:e|ing)|tak(?:e|ing)))*,? (?:ground)?water\b)")
_IN_WORDS = re.compile(
    r"\bpool(?:ed|ing)\b|\b(?:un|commun)itiz|\bworking interests?\b|\boverriding\b|\bwellbores?\b|\bfarm-? ?outs?\b|"
    r"\bfarmins?\b|\bnet (?:revenue|profits?) interests?\b|\bexecutive rights?\b|\bdelay rentals?\b|"
    r"\bpaying quantities\b|\bheld by production\b|\bjoint operating\b|\bgathering agreement|\bdrill-? ?sites?\b|"
    r"\bsalt ?-?water\b|(?<!waste )\bwater disposal\b|\bwater-?flood|\bseismic\b|\bgeophysical\b|\bcondensate\b|"
    r"\bcasing-?head\b|\bbrines?\b|\blithium\b(?!-? ?(?:ion|batter))|\blignite\b|\buranium\b|"
    r"\bcoal\b(?! (?:creek|branch|road|rd|street|st|hollow)\b)|\bpore spaces?\b|"
    r"\bcarbon (?:storage|sequestration|capture|dioxide)\b|\bco2\b|"
    r"\bexplor(?:e|ing) for\b" + _NO_WATER + r"|\bdrill(?:ing)?(?: for)?,?(?: and| or)? (?:explor|produc|"
    r"min(?:e|ing)\b)" + _NO_WATER + r"|\bshut-in\b|"
    r"\bshut in (?:gas|royalt|pay|rent|well)|\bproduced,?(?: and)? saved\b|\bdepths? (?:below|limit)|\b8/8|"
    r"\bstratigraphic\b|" + _UNIT, re.I)
_LEASE_WORD = re.compile(r"\bleases?(?:hold)?\b|\bleased\b|\bLSE(?:S|HLD|HOLD)?\b", re.I)
# what land is leased for, as a lease of it is named, and what else an assignment of the land's is of
_LAND_USES = (r"grazing|pasture|agricultur\w*|farm(?:ing)?|ranch(?:ing)?|hunting|deer|recreation(?:al)?|surf(?:ace)?|"
              r"ground|groundwater|(?<!salt )water|wind|solar|battery|energy storage|building|bldg|office|retail|"
              r"commercial|residential|house|warehouse|tower|antenna|communications?|sign|billboard|airport|hangar|"
              r"gravel|sand|caliche|quarry|rail(?:road|way)?|restaurant|parking|shopping cent(?:er|re)|school|church")
_BESIDE = (r"lease[- ]purchase|D/?T|deed of trust|liens?|notes?|rents?|judg\w*|mortgage|contracts?|row|r/w|"
           r"right[- ]of[- ]way|ease\w*|ucc")
_OF_THE_LAND = re.compile(
    rf"\b(?:{_LAND_USES}|(?:ag|land|store|equipment|lot|site|home)(?= leases?\b| lse)|{_BESIDE})\b", re.I)
# (in a title a use counts beside the word alone: a ranch's name is not what a lease of it is for)
_SAID_OF_THE_LAND = re.compile(
    rf"\b(?:{_LAND_USES}|ag|land|store|equipment)(?: (?:&|\w+)){{0,2}} leases?\b|"
    rf"\bleases?\b[ ,(-]+(?:for |of )?(?:the )?(?:{_LAND_USES})\b|\b(?:{_BESIDE})\b", re.I)
_ASSIGNED = re.compile(r"\b(?:declarant\w*|develop\w*|plans|permits|warrant\w*|purchase|options?|assessments?|"
                       r"insurance|(?<=\bof )financing statements?)\b", re.I)
# a lease in a recorded passage that is one of the land; and the word where it is no lease on record: a restriction on
# letting a house, and the rents and profits a deed of trust assigns
_LAND_LEASE = re.compile(rf"\b(?:{_LAND_USES}|land|store|equipment)(?: (?:energy|storage|site|and [a-z]+))? leases?\b|"
                         r"\b(?:shall|may|must|will|can)(?: not| never)?(?: be)?(?: \w+ or)? leased?\b(?: or \w+)?|"
                         r"\brents?(?:[, ](?:[, ]|and |issues|revenues|income|profits|royalties)*)?(?:and )?leases?\b|"
                         r"\bleases?(?:[, ]+(?:and )?(?:issues|revenues|income|profits))*[, ]+(?:and )?rents?\b|"
                         # and in the usual list of what a deed is subject to, or free of
                         r"\b(?:liens?|encumbrances?|easements?|covenants?|conditions|restrictions?|reservations?|"
                         r"tenanc(?:y|ies)|licenses?|mortgages?|assessments?|taxes|rights[- ]of[- ]way)"
                         r"(?:, (?:and |or )?| and | or )leases?\b|"
                         r"\bleases?(?:, (?:and |or )?| and | or )(?:other )?(?:liens?|encumbrances?|easements?|"
                         r"covenants?|conditions|restrictions?|tenanc(?:y|ies)|licenses?|mortgages?|"
                         r"rights[- ]of[- ]way)\b|\bleases? of record\b", re.I)
# the rents and profits of the land, its royalties among them as a deed of trust lists them (a mineral deed names the
# bonuses first); and a road or a creek whose name holds a word of the subject
_OF_THE_GROUND = re.compile(
    r"(?<!bonus, )(?<!bonuses, )\brents?(?:, (?:and )?| and )"
    r"(?:(?:issues|revenues|income|profits|royalties|bonuses|proceeds|benefits)\b"
    r"(?:, (?:and )?| and |))+|\boil mill\b|(?-i:\b(?:Oil|Gas|Mineral|Royalty|Petroleum|Lease)(?: [A-Z][a-z]+){0,2} "
    r"(?:Road|Rd|Street|St|Lane|Ln|Drive|Dr|Avenue|Ave|Highway|Hwy|Creek|Branch|Addition|Subdivision)\b)", re.I)
# a corridor on the ground (the module note): a pipeline of whatever it carries, and the gas a house is served with
_LINE = re.compile(
    r"\b(?:(?:(?:natural |sour )?gas[ ,/]+(?:and |& )?|oil[ ,/]+(?:and |& )?|crude |petroleum |products? ){0,8}"
    r"pipe ?lines?|"
    r"(?:(?:natural |sour )?gas|oil(?:,| and| &)? (?:and |& )?gas|crude|petroleum|products?)[ -](?:lines?|mains?))\b|"
    + _SERVED, re.I)
# and whatever the line of an easement carries, oil or salt water: it is on the ground. (An easement for a drill site,
# or to put salt water away, is the business itself.)
_EASED = re.compile(r"\beas(?:em?e?n?t?|mn?t)s?\b|\bR\.?O\.?W\b|R/W|\brights?[- ]of[- ]way\b|\bPLE\b", re.I)
_LAID = re.compile(r"\b(?:pipe-? ?lines?|flow-? ?lines?|lines?|mains?|PLE?|gathering)\b|"
                   r"(?<!oil )(?<!oil & )(?<!oil and )\bgas(?=\W*(?:$|eas|esm?t|r\.?/?o?\.?w\b|right))", re.I)
_CARRIED = re.compile(
    r"\b(?:(?:natural |sour |casing-? ?head )?gas|oil|o ?&? ?g|petroleum|crude|products?|condensate|hydrocarbons?|"
    r"(?:salt ?-?|produced )water|brine|co2|carbon dioxide|m?swd|gathering|pipe-? ?lines?)\b", re.I)
_FIRM = re.compile(
    r"\b(?:(?:oil|gas|petroleum|royalt(?:y|ies)|minerals?|pipe ?lines?|drilling|exploration|production|operating|"
    r"energy|resources?|properties|interests?|holdings?|services?|refining|transmission|gathering|marketing|coal|"
    r"land)[ ,.]+(?:(?:&|and) )?){1,8}"
    r"(?:co(?!-)|company|corp|corporation|inc|incorporated|l\.?l\.?c|l\.?l\.?p|l\.?p|ltd|limited(?! to\b)|partners|"
    r"partnership|trust(?! deed))\b", re.I)              # (not minerals limited to a depth, or held with a co-owner)
# a deed of the land that keeps the minerals back, where its name says so: the deed is listed, and the rest of the name
# is not shown
_KEPT_BACK = re.compile(r"^(?P<deed>(?:(?!mineral|royalt|\boil\b|\bgas\b).)*\b(?:deed|S?WD))\b[ ,(\[–—-]*"
                        r"(?:w/|(?:with|less|res|reserv\w+|except\w*|subject to|save and except)\b|"
                        r"(?:(?:all|the|of) )*(?:oil|gas|o ?& ?g|min(?:eral)?s?|roy(?:alt(?:y|ies))?)\b.{0,60}?"
                        r"\b(?:res|reserv\w+|except\w*|excluded|retained)\b).*$", re.I)
# and what the index remarks of the land, in the same short forms: MIN where it is no minute of a bearing and no least
# measure, ROY where it is no name (LESS MIN, 1/2 MIN INT, SAVE & EXCEPT 1/16 ROY)
_REMARKS = re.compile(
    r"(?<!\d )(?<!\d)\bMINS?\b(?!\.? ?(?:\d|LOT|SIZE|SET|WIDTH|HEIGHT|BLDG))|\d/\d+ (?:OF )?MINS?\b(?! [NSEW]\b)|"
    r"(?:\d/\d+|\bLESS|\bEXC\w*|\bRES\w*|&|\bAND|\bNO|\bALL) (?:THE )?ROYS?\b|\bROY (?:INT|ONLY|RES)|"
    r"\b(?:ORRI|NPRI)\b|\bO(?: ?[,/&] ?)?G(?: ?[,/&] ?)?M?L?S?\b", re.I)
# the desk's lists that a row can leave: instruments, lines of the clerk's index, and findings on them
_DESK_ROWS = frozenset({"instruments", "documents", "docs", "rows", "findings", "items", "neighbours", "index_entries"})
NOT_PART = "not part of this presentation"


def _plain(t: str) -> str:
    """A recorded text without its pipelines and the names of firms, which make no oil, gas or mineral subject of it."""
    return _LINE.sub(" ", _FIRM.sub(" ", t))


def _subjects(t: str, leased: bool = False) -> Iterator[tuple[int, int]]:
    """Where a recorded passage, as it reads (_as_read), is on an oil, gas or mineral subject. The word lease is one,
    but not in an instrument that is itself a lease of the land, or an assignment (`leased`)."""
    if not (OILGAS.search(t) or _IN_WORDS.search(t)):
        return
    for rx in (_FIRM, _LINE, _LEASE_WORD if leased else _LAND_LEASE, _OF_THE_GROUND):
        t = rx.sub(lambda m: " " * len(m[0]), t)
    for rx in (OILGAS, _IN_WORDS):
        yield from (m.span() for m in rx.finditer(t))


def _on_subject(t: str, leased: bool = False) -> bool:
    return any(True for _ in _subjects(_as_read(t), leased))


def _names(r: dict) -> tuple[list[str], list[str]]:
    """What an instrument is called: the types that its county's index gives it, a letter of a short form without its
    dot (O.G.L., R.D.), and with them its title. Of a deed that keeps the minerals back, the deed (_KEPT_BACK)."""
    forms = [re.sub(r"(?<=\b[A-Za-z])\.", "", n.replace("_", " ")).strip()
             for k in ("type", "index_types") for n in str(r.get(k) or "").split(";") if n.strip()]
    names = [_as_read(n) for n in (*forms, *([str(r["title"])] if r.get("title") else []))]
    names = [m["deed"] if (m := _KEPT_BACK.match(n)) else n for n in names]
    return names[:len(forms)], names


def _about(r: dict) -> tuple[str | None, bool]:
    """The kind of a recorded instrument (instruments.KIND), and whether it is on an oil, gas or mineral subject."""
    import instruments                                     # the clerks' abbreviations are read there
    forms, names = _names(r)
    kinds = [k for k in (instruments.kind_of(n)[0] for n in names) if k not in ("other", "pooling")]
    kind = r.get("class") if r.get("class") != "pooling" or not names else None
    kind = kind or (kinds[0] if kinds else None)
    # a line's easement is left out for a mineral, a royalty or a pooled unit in its name, and not for what it carries
    eased = [bool((_EASED.search(n) or instruments.kind_of(n)[0] == "easement") and _LAID.search(n)
                  and not _LEASE_WORD.search(n)) for n in names]
    names = [_plain(_CARRIED.sub(" ", n) if own else n) for n, own in zip(names, eased)]
    if (kind == "pooling" or any(_SHORT_FORMS.search(_WARRANTY.sub("", n)) for n in names[:len(forms)])
            or any(_WRITTEN_OUT.search(n) or _IN_WORDS.search(n) or OILGAS.search(_LEASE_WORD.sub(" ", n))
                   for n in names)):
        return kind, True
    bare = (kind in ("lease", "assignment") or r.get("chip") == "Leases" or any(_LEASE_WORD.search(n) for n in names))
    return kind, bare and not any((_OF_THE_LAND if i < len(forms) else _SAID_OF_THE_LAND).search(n)
                                  or kind == "assignment" and _ASSIGNED.search(n) for i, n in enumerate(names))


def _easement(r: dict) -> bool:
    return _about(r) == ("easement", False)


def _how(r: dict) -> str:
    """How the text of an instrument that is listed is read: an easement's comes whole, and in a lease of the land, or
    an assignment, the word lease says nothing of oil and gas."""
    kind = _about(r)[0]
    return "whole" if kind == "easement" else "leased" if kind in ("lease", "assignment") else ""


def _called(t: str) -> str:
    """The name of an instrument that is listed: whole, but for the minerals a deed of the land keeps back."""
    m = _KEPT_BACK.match(t.replace("_", " "))
    kept = t[m.end("deed"):].replace("_", " ") if m else ""
    return f"{t[:m.end('deed')]} (a part {NOT_SHOWN})" if m and (_on_subject(kept) or _SHORT_FORMS.search(kept)) else t


def _oilgas_instrument(r: dict) -> bool:
    """An instrument on an oil, gas or mineral subject (the note above). An easement is none, a pipeline's included."""
    return _about(r)[1]


def _listed(rows: list) -> list:
    """The rows of a list the developer presentation shows. A lease of the land is no longer among the leases, nor the
    restrictions of a subdivision's Unit 2 among the pooled units."""
    return [{**r, "chip": "Other" if r["chip"] == "Pooling" else _OTHER_LEASES}
            if isinstance(r, dict) and r.get("chip") in _OILGAS_CHIPS else r
            for r in rows if not (isinstance(r, dict) and _oilgas_instrument(r))]


def desk_rows(rows: list[dict]) -> list[dict]:
    """The recorded instruments the mode lists."""
    return rows if not ON or OILFIELD else _listed(rows)


def page_told(on: list[dict], text: str | None = None) -> bool:
    """Whether a page of the delivered archive is opened: one that holds an instrument the mode lists is, as recorded;
    one whose instruments are all left out is not; and one in no instrument, or in one without a name, goes by its own
    words."""
    if not ON or OILFIELD:
        return True
    on = [r for r in on if any(r.get(k) for k in ("type", "index_types", "title"))]
    return bool(desk_rows(on)) if on else _recorded(text or "") == (text or "")


def _recorded(t: str, leased: bool = False) -> str:
    """A recorded text line by line, a run of lines on an oil, gas or mineral subject said once to be not shown. It is
    read over the ends of its lines: a phrase that one of them breaks ("the working / interest") is in both, and so is a
    word, with its hyphen or without ("roy- / alty")."""
    lines, held = t.split("\n"), set()
    own = [_as_read(x) for x in lines]
    for hyphen in (True, False) if any(x.endswith("-") for x in own) else (True,):
        read, at = "", []
        for x in own:
            at.append(len(read))
            read += x[:-1] if x.endswith("-") and not hyphen else x and x + " "
        for a, b in _subjects(read, leased):
            held.update(range(bisect.bisect(at, a) - 1, bisect.bisect_left(at, b)))
    out: list[str] = []
    for i, x in enumerate(lines):
        said = NOT_SHOWN if i in held else x
        if said != NOT_SHOWN or out[-1:] != [NOT_SHOWN]:
            out.append(said)
    return "\n".join(out)


def _lane(name: str, deeds: str) -> str:
    """The kind of interest that a listed instrument is filed under, where the archive's own name for it is the subject:
    of the leases those of the land are left, and of the minerals the deeds that keep them back, which are `deeds`."""
    return name if not _on_subject(name) else deeds if re.search(r"mineral|royalt", name, re.I) else _OTHER_LEASES


def _remarked(v) -> Any:
    """The land as a row of the clerk's index gives it (its fields, or the line whole), read by its short forms too."""
    if isinstance(v, dict):
        return {k: _remarked(x) for k, x in v.items()}
    return NOT_SHOWN if isinstance(v, str) and _REMARKS.search(_as_read(v)) else v


def _desk(v, key: str | None = None, how: str = "", named: bool = False) -> Any:
    """A part of a desk answer in the developer presentation (the note above), its text read as `how` says (_how). An
    instrument that is listed (`named`) keeps its own name, and the lane it is listed in is told by the mode's word."""
    if isinstance(v, dict):
        out, gone = {}, {}
        for k, x in v.items():
            if k in ("rrc", "by_lane"):        # a research package's Railroad Commission records, and its own count
                continue
            # not the others named beside it, nor what a reviewer is asked of a page (a title that may be another's)
            own = how if k not in ("neighbours", "cites", "cited_by", "research", "detail") else ""
            if k == "lanes" and isinstance(x, dict):       # a tract's history by kind of interest
                out[k] = {}
                for name, rows in x.items():
                    if kept := [_desk(r, None, _how(r), True) for r in _listed(rows)]:
                        out[k].setdefault(_lane(name, "Conveyances of the land"), []).extend(kept)
                for kept in out[k].values():               # by date, where two of them have become one
                    kept.sort(key=lambda r: (r.get("date_filed") or r.get("date_first") or "9999",
                                             r.get("doc_id") or ""))
                gone[k] = sum(map(len, x.values())) - sum(map(len, out[k].values()))
            elif k in _DESK_ROWS and isinstance(x, list):
                out[k] = [_desk(r, k, own or _how(r), True) if isinstance(r, dict) else _desk(r, k, own)
                          for r in _listed(x)]
                gone[k] = len(x) - len(out[k])
            elif named and isinstance(x, str) and k in ("type", "index_types", "title", "lane"):
                out[k] = _lane(x, "Deeds and conveyances") if k == "lane" else _called(x)
            elif k in ("legal", "legal_raw") and own != "whole":
                out[k] = _remarked(_desk(x, k, own))
            else:
                out[k] = _desk(x, k, own)
        if isinstance(v.get("text"), str) and NOT_SHOWN in out["text"] and NOT_SHOWN not in v["text"]:
            # a passage that is not shown leaves no figure of it: the half of a reservation is what it says
            out = {k: {n: y for n, y in x.items() if n != "fractions_as_written"} if isinstance(x, dict) else x
                   for k, x in out.items() if k != "fractions_as_written"}
        gone = {k: n for k, n in gone.items() if n}
        return {**out, "not_shown": {**(out.get("not_shown") or {}), **gone}} if gone else out
    if isinstance(v, list):
        return [_desk(x, key, how) for x in v]
    return _recorded(v, how == "leased") if isinstance(v, str) and how != "whole" and key not in _AS_FILED else v


# what the desk's search form asks of wells, which the developer mode does not draw
_ASKS_FOR_WELLS = ("rrc_lease", "api", "operator", "field", "completed_from", "completed_to")


def desk_searches(rows: list[dict]) -> list[dict]:
    """The saved searches of the records desk that the mode lists: all, but in the developer mode those that ask for a
    well, for an oil and gas instrument or for words on the subject."""
    def on_wells(p) -> bool:
        return isinstance(p, dict) and (
            any(p.get(k) for k in _ASKS_FOR_WELLS)
            or any(_oilgas_instrument({"type": t}) for t in p.get("doc_types") or [])
            or any(_on_subject(v) for v in p.values() if isinstance(v, str)))
    return [r for r in rows if not on_wells(r["params"])] if ON and not OILFIELD else rows


def desk(data) -> Any:
    """An answer of the records desk or of a delivered archive as the developer presentation shows it (the note
    above)."""
    if not isinstance(data, dict) or set(data) == {"detail"}:                 # the second: why something was refused
        return data
    one = data.get("instrument") if isinstance(data.get("instrument"), dict) else data if "page_info" in data else None
    if one is not None and _oilgas_instrument(one):
        return {"why": NOT_PART}
    out = _desk(data, None, _how(one) if one is not None else "", one is data)
    if one is not None and one is not data:                # the instrument stands in the answer beside its reading
        out["instrument"] = _desk(one, None, _how(one), True)
    # the platform's own words on its list
    out.update({k: data[k] for k in ("note", "not_whole") if isinstance(data.get(k), str)})
    # a research package: no gap of a row that is not listed
    if isinstance(data.get("gaps"), list) and isinstance(data.get("rows"), list):
        left = {r.get("key") for r in data["rows"]} - {r.get("key") for r in out["rows"]}
        out["gaps"] = [g for g in out["gaps"] if g.get("row") not in left]
    # the advanced search: no oil or gas well, and the counts of what is listed
    if isinstance(data.get("wells"), list):
        out.pop("wells")
        out["counts"] = {k: len(out.get(k) or []) for k in data.get("counts") or {} if k != "wells"}
    return out


def desk_csv(text: str, instrument: dict) -> str | None:
    """An instrument's fields and clauses as a file, its passages marked as its page marks them; None for an instrument
    the mode leaves out."""
    if not ON or OILFIELD or _easement(instrument):
        return text
    if _oilgas_instrument(instrument):
        return None
    import csv
    import io
    leased = _how(instrument) == "leased"
    rows = [[_recorded(c, leased) for c in row] for row in csv.reader(io.StringIO(text))]
    head = rows[0] if rows else []
    if "value_as_written" in head and "normalized" in head:    # a passage that is not shown leaves no figure of it
        said, figure = head.index("value_as_written"), head.index("normalized")
        for row in rows[1:]:
            if row[said] == NOT_SHOWN:
                row[figure] = ""
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    return out.getvalue()


def _effect(r: dict) -> str:
    """What an instrument does to the title: the platform's own sentence, read part by part, its parties' names
    passed over."""
    import instruments
    t = str(r.get("effect") or "")
    if _easement(r):
        return t
    names = [f(n) for k in ("grantors", "grantees") for n in r.get(k) or [] for f in (instruments.name_case, str)]
    leased = _how(r) == "leased"

    def on_subject(part: str) -> bool:
        for n in names:
            part = part.replace(n, " ") if n else part
        return _on_subject(part, leased)
    parts = t.split("; ")
    kept = [p for p in parts if not on_subject(p)]
    return t if len(kept) == len(parts) else "; ".join([*kept, "a part " + NOT_SHOWN]) if kept else NOT_SHOWN


def runsheet(an: dict) -> dict:
    """A tract's instruments as the mode's runsheet lists them, on its page and in its files, with how many are not
    listed and the sentence that says so."""
    if not ON or OILFIELD:
        return an
    rows = [{**r, **{k: _called(r[k]) for k in ("type", "index_types", "title") if isinstance(r.get(k), str)},
             "effect": _effect(r)} for r in desk_rows(an["instruments"])]
    n = len(an["instruments"]) - len(rows)
    years = [str(r["filed"])[:4] for r in rows if r.get("filed")]
    out = {**an, "instruments": rows, "counts": {**an["counts"], "documents": len(rows),
                                                 "first_year": min(years, default=None),
                                                 "last_year": max(years, default=None)}}
    more = f"{n} more instrument on file is" if n == 1 else f"{n} more instruments on file are"
    return out if not n else {
        **out, "not_shown": {"instruments": n},
        "not_whole": f"Not the whole record: {more} not listed, as this presentation leaves oil, gas and mineral "
                     "instruments out. The first column numbers the whole list, so a gap is one that is left out."}


def told(text: str | None) -> str | None:
    """A person's text as a file prints it, with the word that it, or a part of it, is not shown."""
    t = typed(text) if ON and text else text
    return t if t == text else f"{t} (a part {NOT_SHOWN})" if t else NOT_SHOWN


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
        sw or f"{o.get('septic_permits') or 'the county'} (on-site sewage facilities) and TCEQ",
        "Capacity and extension request" if sw else f"Soils and lot-size check under {_septic_rules(o)}; a TCEQ permit question if a plant is needed")
    e = _named(o.get("electric_utility"))
    add("Electric service", CONFIRM if e else MISSING,
        (o.get("electric_service") or f"retail service territory of {e} (HIFLD)" if e else
         "the electric service territory was not read for this tract")
        + "; nearby transmission is not distribution service to lots",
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
    # (2026-12-26: read from the kinds of the documents on file. It looked for the documents themselves, which the
    # payload does not carry, and so said "missing" with the papers in the room.)
    room_has = set((site.get("dataroom") or {}).get("kinds") or [])
    phase1 = "phase1" in room_has
    add("Environmental records", CONFIRM,
        "public registry checks are a screen; an empty registry result is not a clearance"
        + ("; a Phase I environmental site assessment is in the data room" if phase1 else ""),
        "an environmental consultant (ASTM E1527-21)",
        "Read its findings, and ask the consultant whether it is recent enough to rely on at closing" if phase1
        else "Phase I environmental site assessment")
    papers = room_has & {"title", "survey"}
    tier, said, order = {
        2: (DOCUMENTED, "a title commitment and a survey are in the data room",
            "Read the commitment's exceptions against the survey"),
        0: (MISSING, "no title commitment or survey in the data room",
            "Order the title commitment and a boundary and easement survey"),
        1: (CONFIRM, "a title commitment is in the data room, no survey", "Order a boundary and easement survey")
        if "title" in papers else
           (CONFIRM, "a survey is in the data room, no title commitment", "Order the title commitment"),
    }[len(papers)]
    # an outside consultant reads a tract that is on none of their projects without the client's file (guest.py)
    kept = "file" in (site.get("kept_back") or {})
    if kept:
        tier, said, order = (CONFIRM, "whether the client has a title commitment or a survey is not shown to you",
                             "Ask the client")
    add("Title and survey", tier, said, "a title company and a surveyor", order)
    rs = site.get("records") or {}
    if rs:
        held = rs.get("documents_held")
        add("County clerk real-property records", CONFIRM if held else MISSING,
            (rs.get("line") or "") + (" A recorded instrument linked to this tract is a lead with its page and its basis, not a title opinion." if held else
             " The vesting deed, easements, plats, restrictions and liens are in those records."),
            f"the {county} County Clerk (Official Public Records); a title company",
            "Order a title commitment; read the vesting deed, easements, plats and restrictions"
            + ("" if held else f" — or acquire {county} County's records"))
    add("Studies still needed", CONFIRM if kept else MISSING,
        "whether the client has geotechnical, drainage, traffic and utility studies is not shown to you" if kept else
        "a geotechnical report is in the data room; drainage, traffic and utility studies are not on file"
        if "geotech" in room_has else "geotechnical, drainage, traffic and utility studies are not on file",
        "the project's engineers", "Scope the studies once the concept plan is set")
    for a in site.get("approvals") or []:                      # LCRA's and TCEQ's, before any ground is broken
        add(a["item"], CONFIRM, a["evidence"], a["authority"], a["next"])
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


def _lots_on(net: float, lot_ac: float, row_ft: float, most: int | None = None) -> dict | None:
    """landfinance.analyse_development's lot arithmetic on a net acreage: lots before the street, the street's centreline
    by landcost.road_geometry's rule (180 ft x the square root of the acres per lot, per lot), its right-of-way at the
    stated width, and the lots left after it. None when no lot fits. `most`: the most lots of this size that the
    county's rule lets a plat have; where more would fit, the count and the street are those of that many."""
    def street(lots: int) -> float:
        return 180.0 * math.sqrt(max(net / lots, 0.25)) * lots
    n0 = int(net // lot_ac)
    if n0 < 1 or (most is not None and most < 1):
        return None
    lf = street(n0)
    n = int(max(net - lf * row_ft / 43_560.0, 0.0) // lot_ac)
    if most is not None and n > most:
        n, lf = most, street(most)
    return {"lot_acres": lot_ac, "lots": n, "street_row_acres": round(lf * row_ft / 43_560.0, 1),
            "row_width_ft": row_ft, "street_centreline_lf": round(lf)} if n else None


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
    set_aside = {p.get("product"): str(p["skipped"]) for p in prods
                 if re.search(r"minimum|rule lets no", str(p.get("skipped") or ""))}
    most = lots.get("most_lots") or {}
    row_ft = next((float(p["row_width_ft"]) for p in prods if p.get("row_width_ft")), 60.0)
    out = []
    for key, ac in LOT_SIZES:
        if key in set_aside:
            continue
        r = _lots_on(float(net), ac, row_ft, most.get(key))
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
# what a rule measures its acre on (`measured_on`), where the record's own word does not read as a phrase
MEASURED = {"net_undefined_by_instrument": "net, which the rule does not define",
            "net_developable": "of net developable land",
            "suitable_ossf_area": "of ground that suits a septic system",
            "net_excluding_creeks_and_row": "net of creeks and right-of-way",
            "net_useable_for_ossf": "net, usable for a septic system",
            "net_useable_for_septic_defined": "net, usable for a septic system",
            "net_of_easements_water_structures_and_floodplain": "net of easements, water, structures and floodplain",
            "net_of_row_easements_and_floodplain": "net of right-of-way, easements and floodplain",
            "net_of_row_utility_drainage_easements_and_floodplain":
                "net of right-of-way, utility and drainage easements and floodplain",
            "net_usable_less_water_flood_and_easements": "net of water, floodplain and easements",
            "net_useable_less_easements_row_and_floodways": "net of easements, right-of-way and floodways",
            "usable_less_water_features_setback_easements_and_seeps":
                "net of water, setbacks, easements and seeps"}


def _where(r: dict) -> str | None:
    """The part of its county that a lot rule is written for, in words; None for one that holds in all of it."""
    if not any(r.get(k) is not None for k in ("edwards_zone", "zone", "pgma", "lake_band", "overlay")):
        return None
    import landspec                                       # (the engine's own words; no other rule here asks for them)
    return landspec.rule_place(r)


def _measured(r: dict) -> str | None:
    """What a rule measures its acre on, in words, where that is not the whole lot."""
    on = str(r.get("measured_on") or "gross")
    return None if on.startswith("gross") else MEASURED.get(on) or on.replace("_", " ").replace(" row", " right-of-way")


def _lot_path(r: dict) -> str:
    """The water and the wastewater that one of a county's lot rules is for, in words, and where it holds."""
    water, sewer, where = str(r.get("water_source")), str(r.get("sewer_source")), _where(r)
    return (f"{WATER_LABEL.get(water, water.replace('_', ' '))} and "
            f"{SEWER_LABEL.get(sewer, sewer.replace('_', ' '))}" + (f", {where}" if where else ""))


def named_lots(gates: list[dict], rules: dict | None) -> list[dict]:
    """A county's rule items, each lot rule named by the water and the wastewater it is for (`rule`): by the last word
    of their keys two of them asked the same question. A groundwater district's minimum tract is named by the
    district."""
    out = []
    for g in gates:
        m = re.match(r"(lot_size_rules|gcd_lot_rules)\[(\d+)\]", str(g.get("path") or ""))
        rows = (rules or {}).get(m[1]) or [] if m else []
        r = rows[int(m[2])] if m and int(m[2]) < len(rows) else None
        out.append(g if r is None else {**g, "rule": (
            f"Minimum tract in acres for a new lot's well, {r['district']}" if r.get("district")
            else f"Minimum lot in acres, {_lot_path(r)}")})
    return out


_ONES = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
         "eighteen nineteen twenty").split()
_PARTS = {0.25: "quarter|fourth|1/4|¼", 0.5: "half|1/2|½", 0.75: "three[- ](?:quarter|fourth)s|3/4|¾"}
_ACRES = r"(?:acres?|acreage|ac|square[- ]f(?:ee|oo)t|sq\.? ?f(?:ee)?t)\b"


def _written(v: float) -> str:
    """How a rule writes a figure, as a pattern: in digits, in words, with its half or quarter, or in square feet."""
    whole, part = int(v), round(v - int(v), 3)
    word = _ONES[whole - 1] if 0 < whole <= len(_ONES) else None
    forms = [re.escape(f"{v:g}") + ("" if part else r"(?:\.0+)?")]
    if v < 1:
        forms.append(re.escape(f"{v:g}"[1:]))
    if word and not part:
        forms.append(word)
    if part in _PARTS:
        forms.append((rf"(?:{word}|{whole})[- ]?(?:and[- ])?" if whole else "")
                     + rf"(?:(?:one|a|1)[- ])?(?:{_PARTS[part]})")
    feet = 43_560 * v
    forms += [f"{n:,.0f}|{n:.0f}" for n in {round(feet), round(feet, -3)} if abs(n - feet) < 0.001 * feet]
    return r"(?<![\w.,/])(?:" + "|".join(forms) + ")"


@functools.lru_cache(maxsize=512)
def _states(figures: tuple) -> tuple[re.Pattern, re.Pattern]:
    """A rule's figures said of acres, or as what an acreage is divided by; and the figures alone, as a table's cell."""
    any_of, ends = "(?:" + "|".join(_written(v) for v in figures) + ")", r"(?![\w/]|[.,]\d)"
    return (re.compile(any_of + r"(?:\s*\([^)]{1,14}\))?[- ]*(?:of an? |or (?:fewer|less|more|larger) )?"
                       r"(?:(?:net|gross|usable|useable|surface)[- ])*" + _ACRES + "|divided by " + any_of + ends,
                       re.I),
            re.compile(any_of + ends, re.I))


# where a sentence of a note ends (not after "Sec." or "p."), a citation, and the note-taker's own talk
_SENTENCE = re.compile(r"(?<!\bSec)(?<!\bArt)(?<!\bNo)(?<!\bMin)(?<!\bMax)(?<!\beff)(?<!\bvs)(?<!\bCh)(?<!\bEx)"
                       r"(?<!\bApp)(?<!\bTex)(?<!\b[A-Za-z])[.!?][\"')]?\s+(?=[\"(§]?[A-Z])")
_CITES = re.compile(r"§|\d|\b(?:Section|Article|Rule|Table|Appendix|Exhibit|Chapter|Part|Order|Regulations|Rules|"
                    r"Manual|Criteria|Standards)\b")
_TALK = re.compile(r"(?:\b[A-Z]{2,}\b[ ,;:—-]+){3}|(?i:\b(?:same|swept|confirm\w*|corroborat\w*|reason|row|encod\w*|"
                   r"equals|beats|note|vet|not|never|rather|arithmetic|divisor|in terms|directly|fees?)\b)")


def _passage(note, figures) -> str | None:
    """The rule in its own words, as the note quotes them: the first quotation that states one of `figures` (the minimum
    or the divisor shown beside it), behind the beginning of its sentence where that only says where the words stand.
    None where the note quotes no such words: the page then names the source, and a reader's paraphrase or working note
    is never shown as the rule's own words.

    Until 2026-12-29 it was the note from its first word to the end of its first quotation, whatever that quoted: of the
    251 rows with one, 148 gave a buyer the note-taker's remarks, the heading of a table or a word that was searched for
    as the county's rule."""
    t, stated = " ".join(str(note or "").split()), tuple(sorted({float(v) for v in figures if v}))
    if not stated:
        return None
    of_acres, alone = _states(stated)
    marks = [i for i, c in enumerate(t) if c == '"']
    for a, b in zip(marks[::2], marks[1::2]):
        words = t[a + 1:b]
        lead = t[max((m.end() for m in _SENTENCE.finditer(t, 0, a)), default=0):a]
        table = bool("(in Acres)" in lead and alone.search(words))
        if not table and (len(words.split()) < 6 or not of_acres.search(words)
                          or re.search(r"^in which\b|\bin excess of\b", words)
                          or re.search(r"\b(?:not|never)\s+(?:(?:say|state|read|mean|ask|require)\s+)?$", lead)):
            continue
        if not table and (len(lead) > 160 or not _CITES.search(lead) or _TALK.search(re.sub(r'"[^"]*"', "", lead))):
            lead = ""
        said = (lead + t[a:b + 1]).rstrip(" ,;")
        return said if said.endswith((".", '."')) else said + "."
    return None


def _acres(a: float) -> str:
    return f"{a:g} acre{'' if a == 1 else 's'}"


def _lot_row(r: dict) -> dict:
    """One of a county's lot rules as a page tells it: the least that a lot by right may be, and the number of acres to
    a lot where the rule caps the lots of a plat besides (`density_divisor`). `says`: what else it asks, in sentences.

    A cap stands in the record under two names, max_density_divisor and max_density_acres_per_lot, and until 2026-12-29
    only the first was read: Kendall's lots on wells were told as three acres without the county's one lot to every ten.
    A smaller lot that the rule allows on conditions only (Collin, Grayson: `stated_min_lot_size` without a cap) is not
    the minimum, and was told as if it were."""
    m = r.get("min_lot_acres") or {}
    pv, v = m.get("provenance") or {}, float(m["value"])
    divisor = m.get("max_density_divisor") or m.get("max_density_acres_per_lot")
    minimum = float(m.get("stated_min_lot_size") or v) if divisor else v
    if divisor is None and r.get("density_formula"):           # a minimum OR a cap, read conservatively as both
        divisor = max((int(x) for x in re.findall(r"gross_acres / (\d+)", str(r["density_formula"]))
                       if float(x) != minimum), default=None)
    divisor = float(divisor) if divisor and divisor > minimum else None
    says = []
    if m.get("basis") == "minimum_average":
        least = (f", and no lot may be under {_acres(round(v * m['absolute_floor_fraction'], 2))}"
                 if m.get("absolute_floor_fraction") else "")
        says.append(f"That minimum is an average over the lots of a plat{least}.")
    return {"water": r.get("water_source"), "sewer": r.get("sewer_source"), "path": _lot_path(r), "place": _where(r),
            "min_lot_acres": minimum, "density_divisor": divisor, "measured": _measured(r),
            "passage": _passage(pv.get("note") or r.get("note"), (minimum, divisor)),
            "source": pv.get("source_url"), "as_of": landspec.read_on(pv), "status": pv.get("status"), "says": says,
            "reading_open": bool(r.get("density_formula") and "Confirm" in str(r.get("note") or "")),
            "spares": r.get("spares_plats_up_to")}


def _one_path(rows: list[dict]) -> dict:
    """The rules that hold at one place for one water and wastewater path, as the one path they make: held to the
    strictest of them, with what the others ask on top (Fayette's two acres, one of them clear of the floodplain) and
    the plat of so few lots that the strictest spares it (Hays)."""
    def counts_by(r: dict) -> float:
        return max(r["min_lot_acres"], r["density_divisor"] or 0.0)
    lead = max(rows, key=counts_by)                       # (of two alike, the first)
    out = {**lead, "min_lot_acres": max(r["min_lot_acres"] for r in rows), "says": list(lead["says"])}
    divisor = max(r["density_divisor"] or 0.0 for r in rows)
    out["density_divisor"] = divisor if divisor > out["min_lot_acres"] else None
    out["says"] += [f"Each lot also needs {_acres(r['min_lot_acres'])} {r['measured']}."
                    for r in rows if r is not lead and r["measured"] and r["measured"] != lead["measured"]]
    others = [r for r in rows if not r["spares"]]
    if lead["spares"] and others:
        small = max(others, key=counts_by)
        out["small_plat"] = {"most": lead["spares"], "min_lot_acres": small["min_lot_acres"]}
        out["says"].append(f"A plat of up to {lead['spares']} lots is held to {_acres(small['min_lot_acres'])} a lot, "
                           f"not {out['min_lot_acres']:g}.")
    return out


def lot_rules(rules: dict | None, wells: list[dict] | None = None, here: list[str] | None = None) -> list[dict]:
    """The county's encoded lot rules (county_rules.yaml lot_size_rules), one per water and wastewater path: the
    minimum lot, the density divisor where the rule caps lots at the subdivision's acreage divided by it, the passage
    and its source as recorded there.

    `here`: the rules that hold at the tract (landspec.rows_here). Rules for another part of the county are left out,
    and several for one path are the one path they make (_one_path). Without it each rule stands by itself, under the
    place it is written for.

    `wells`: the groundwater districts' minimum tracts for a new lot's well at the tract, largest first
    (landspec.well_minimums). A lot on a well of its own is held to both, so the larger figure is the path's minimum;
    the county's own stays beside it (`county_min_lot_acres`) and `says` tells whose rule it is. A county whose record
    lists the district's figure as a row of its own beside its smaller one (Parker) has that path once."""
    rows = [_lot_row(r) for i, r in enumerate((rules or {}).get("lot_size_rules") or [])
            if (r.get("min_lot_acres") or {}).get("value") is not None
            and (here is None or f"lot_size_rules[{i}]" in here)]
    if wells:
        smaller = {r["path"] for r in rows
                   if r["water"] == "individual_well" and r["min_lot_acres"] < wells[0]["acres"]}
        rows = [r for r in rows if not (r["path"] in smaller and r["min_lot_acres"] == wells[0]["acres"])]
    if here is not None:
        paths: dict[tuple, list[dict]] = {}
        for r in rows:
            paths.setdefault((r["water"], r["sewer"]), []).append(r)
        rows = [_one_path(p) for p in paths.values()]
    for r in rows:
        spares = r.pop("spares")
        if spares and not r.get("small_plat"):
            r["says"].append(f"A plat of up to {spares} lots is not held to it.")
        if wells and r["water"] == "individual_well":
            w, own = wells[0], r["min_lot_acres"]
            asks, county = _acres(w["acres"]), _acres(own) + (f" {r['measured']}" if r["measured"] else "")
            r.update(min_lot_acres=max(w["acres"], own), county_min_lot_acres=own, county_measured=r["measured"],
                     district=w["district"], measured=None if w["acres"] > own else r["measured"])
            r["says"].insert(0, (f"As read on {w['as_of']}, the" if w.get("as_of") else "The")
                             + f" groundwater district asks {w['said']}. "
                             + (f"So the minimum here is the district's {asks}, and not the county's {county}."
                                if w["acres"] > own
                                else f"So the minimum here is {asks}." if w["acres"] == own
                                else f"The county's own minimum, {county}, is larger and is the one given here."))
    return rows


# The county's cited rule items as a reader would name them. The rule file's keys (platting.enforcement_hook,
# lot_size_rules[1].min_lot_acres) are the program's names, not the county's, and a lot rule's encoded value can be its
# density divisor rather than its minimum lot (Gillespie's 8 is "acreage divided by eight"; its lot minimum is 6 acres),
# so the lot rules are listed from lot_rules, which keeps the two apart.
RULE_NAME = {
    "groundwater_districts": "Groundwater district",
    "platting.last_amended": "Subdivision rules last amended",
    "platting.preliminary_plan_required": "Preliminary plat required",
    "platting.groundwater_cert_required": "Groundwater availability certification for the plat",
    "platting.groundwater_district_approval": "The groundwater district's approval of the plat",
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


def rule_rows(gates: dict | None, lots: list | None, wells: list[dict] | None = None) -> list[dict]:
    """The load-bearing rule items in words: {rule, value, status, as_of}. Items without a value of their own (a heading
    such as "platting", a screening gate) are left out; the lot rules come from lot_rules, one per water and wastewater
    path with the county's own figure, and the groundwater districts' minimum tracts for a new lot's well from
    `wells`."""
    rows = []
    for g in (gates or {}).get("load_bearing") or []:
        path = str(g.get("path") or "")
        v = g.get("value")
        if v is None or path.startswith(("lot_size_rules", "gcd_lot_rules", "gates")):
            continue
        rows.append({"rule": rule_label(path), "value": _rule_value(v), "status": g.get("status"), "as_of": g.get("as_of")})
    for r in lots or []:
        few, on = r.get("small_plat"), r.get("county_measured", r.get("measured"))
        val = (_acres(r.get("county_min_lot_acres", r["min_lot_acres"])) + (f" {on}" if on else "")
               + (f"; lots no more than the acreage ÷ {r['density_divisor']:g}" if r.get("density_divisor") else "")
               + (f"; in a plat of up to {few['most']} lots, {_acres(few['min_lot_acres'])}" if few else ""))
        rows.append({"rule": f"Minimum lot, {r['path']}", "value": val, "status": r.get("status"), "as_of": r.get("as_of")})
    return rows + [{"rule": "The groundwater district's minimum tract for a new lot's well", "value": w["said"],
                    "status": w.get("status"), "as_of": w.get("as_of")} for w in wells or []]


def _holds(v, kind: str) -> str:
    return (f"{ccnprovider.said(v)} each hold a {kind} service area here" if len(ccnprovider.parts(v)) > 1
            else f"{ccnprovider.said(v)} holds the {kind} service area")


def _septic_rules(o: dict) -> str:
    """Whose on-site sewage rules hold at the tract: the county's, or LCRA's along the Highland Lakes (lcra.septic)."""
    who = o.get("septic_permits")
    return f"the on-site sewage rules of {who}" if who else "the county's on-site sewage rules"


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
        notes.append(f"each lot's septic system sized to its soils under {_septic_rules(o)}")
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
            # a lot under the minimum goes only into a plat so small that the rule spares it (`small_plat`)
            few, whole = r.get("small_plat"), r["min_lot_acres"]
            least = min(few["min_lot_acres"], whole) if few else whole
            sizes = sorted({sz for sz in SCENARIO_SIZES if sz >= least}
                           | {sz for sz in (least, whole) if SCENARIO_SIZES[0] < sz < SCENARIO_SIZES[-1]})
            for sz in sizes:
                fits = _lots_on(net, sz, row_ft)
                cap = (few["most"] if few and sz < whole else
                       int(float(sub_acres) // r["density_divisor"])
                       if (r.get("density_divisor") and sub_acres) else None)
                lt = _lots_on(net, sz, row_ft, cap)
                if not fits or not lt:
                    continue
                row["products"].append({"lot_acres": sz, "lots": lt["lots"], "arithmetic_lots": fits["lots"],
                                        "density_cap": cap, "cap_binds": lt["lots"] < fits["lots"],
                                        "street_row_acres": lt["street_row_acres"],
                                        "street_centreline_lf": lt["street_centreline_lf"]})
            below = [sz for sz in SCENARIO_SIZES if sz < least]
            if below:
                row["below_minimum"] = [f"{sz:g}-acre lots fall below this path's {least:g}-acre minimum"
                                        for sz in below]
        paths.append(row)
    conditions = [{"item": c["item"], "status": c["status"], "evidence": c["evidence"]} for c in (site.get("checklist") or [])
                  if c.get("status") in (CONFIRM, MISSING) and c.get("item") in
                  ("Access", "Water pathway", "Wastewater pathway", "Electric service", "Title and survey", "County clerk real-property records",
                   "Wetlands", "Plat approval", *(a["item"] for a in site.get("approvals") or []))]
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

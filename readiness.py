#!/usr/bin/env python3
"""
readiness — the Site Readiness Engine: "tell Acre what you want to build,
and it says which Texas sites are most likely to actually work" — before
the months and the diligence budget go in.

    python3 readiness.py                          # the demo record against the data-center target
    python3 readiness.py --county Llano --apn X   # one parcel from cad_local

A record (the parcel.* fields the intake passes stamp) is read against a
TARGET — what the buyer means to build: the use, the electric load in MW,
the water in acre-feet a year, the acreage range — and comes back as five
readiness scores (Power, Water, Development, Transportation, Commercial)
plus the land fit, an overall ACRE SITE READINESS 0-100, and a verdict:

    LIKELY GO   /   INVESTIGATE   /   LIKELY NO-GO

with the reasons. Every figure in the answer is filed under one of three
labels, because a buyer will act on them differently:

    fact        a measured public record: "345 kV transmission 0.7 mi (HIFLD)"
    estimate    Acre's reading of the facts against the target: "a 150 MW
                load on a 138 kV line means a new 345 kV tap — complexity high"
    confirm     what no public layer answers and an engineer or the utility
                must: hosting capacity, a spare bay, a district permit, well yield

The engine never promises power or water. It narrows the search and says
what to ask, of whom. The success probability is a placeholder until the
outcome dataset (the portal's project pipeline) has enough recorded
diligence outcomes to fit one; until then it says so rather than inventing
a number.

Weights are stated, not learned — the outcome dataset is what will learn
them. Distances are straight-line unless a drive-time field is present,
and the answer says which.
"""
from __future__ import annotations
import argparse, json, math, os, re, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
from industrialscore import _num, clamp, _named                    # noqa: E402
from landscore import acres_phrase, figure, holders, holders_said, searched, volts        # noqa: E402
import edwardsplan                                                # noqa: E402
import gcdnames                                                   # noqa: E402
import largeload                                                  # noqa: E402
import lcra                                                       # noqa: E402
try:                                                              # noqa: E402
    from facilities_bulk import FAR_M as RAIL_FAR_M, AIRPORT_FAR_M  # noqa: E402
except Exception:                                                 # pragma: no cover
    RAIL_FAR_M, AIRPORT_FAR_M = 40000.0, 25000.0

MI = 1609.344
SQFT_PER_M2 = 10.7639
TARGETS = {
    "data_center": {"label": "data center", "load_mw": 150.0, "water_afy": 1500.0, "acres": (200.0, 600.0)},
    "industrial": {"label": "industrial / manufacturing", "load_mw": 30.0, "water_afy": 300.0, "acres": (50.0, 500.0)},
    "residential": {"label": "master-planned residential", "load_mw": 10.0, "water_afy": 800.0, "acres": (300.0, 3000.0)},
    "land": {"label": "land investment", "load_mw": 0.0, "water_afy": 0.0, "acres": (100.0, 5000.0)},
}
# A target's use with its article, for a sentence. The labels above are headings ("industrial / manufacturing",
# "master-planned residential"), and a sentence built on one asked a city "what a industrial / manufacturing needs"
# and told a utility a tract was under study "for data center" (2026-12-16).
TARGET_NOUNS = {"data_center": "a data center", "industrial": "an industrial or manufacturing site",
                "residential": "a master-planned residential community", "land": "a land investment"}


def as_a(target: dict) -> str:
    """A target's use as a sentence says it: "a data center". A target whose use is none of TARGETS is said by its
    label, and one with neither as a development."""
    label = target.get("label")
    return TARGET_NOUNS.get(str(target.get("use") or "")) or (f"{label} use" if label else "a development")


WEIGHTS = {
    "data_center": {"power": 0.30, "water": 0.20, "development": 0.15, "transportation": 0.10, "land": 0.10, "commercial": 0.15},
    "industrial": {"power": 0.20, "water": 0.15, "development": 0.15, "transportation": 0.25, "land": 0.10, "commercial": 0.15},
    "residential": {"power": 0.08, "water": 0.22, "development": 0.25, "transportation": 0.15, "land": 0.05, "commercial": 0.25},
    "land": {"power": 0.10, "water": 0.10, "development": 0.20, "transportation": 0.15, "land": 0.10, "commercial": 0.35},
}
# What a load needs at the fence, as a planning rule (an estimate, never the utility's answer):
# the lowest voltage class that ordinarily serves it without a rebuild.
def voltage_for(load_mw: float) -> float:
    return 345.0 if load_mw >= 100 else 138.0 if load_mw >= 20 else 69.0 if load_mw >= 5 else 12.0

# Large-yield potential of the major aquifers for a new production well field — Acre's
# reading of TWDB's aquifer descriptions, used as an ESTIMATE against the target volume.
# 1.0 = a thick, productive sand aquifer where large wells are ordinary; 0.2 = thin,
# regulated or depleting. The district's permit and a test well decide, not this table.
AQUIFER_YIELD = {
    "gulf coast": 0.95, "carrizo": 0.95, "carrizo-wilcox": 0.95, "wilcox": 0.90, "ogallala": 0.70,
    "pecos valley": 0.65, "edwards-trinity": 0.55, "edwards trinity": 0.55, "trinity": 0.45, "hueco": 0.55, "hueco-mesilla": 0.55,
    "seymour": 0.40, "edwards": 0.30, "edwards (bfz)": 0.30, "none": 0.15,
}
AQUIFER_NOTE = {
    "gulf coast": "thick coastal sands; large municipal and industrial wells are ordinary; subsidence districts near Houston cap pumping",
    "carrizo": "the state's most productive sand aquifer for new large wells", "carrizo-wilcox": "the state's most productive sand aquifer for new large wells",
    "wilcox": "productive sands; depth and quality vary by county", "ogallala": "high-yield sands but a depleting aquifer under district production rules",
    "pecos valley": "productive alluvium; quality varies", "edwards-trinity": "plateau limestone; yields vary by location, large wells possible",
    "trinity": "Hill Country limestone and sand; yields modest and declining where development is dense",
    "hueco": "El Paso's bolson aquifer; brackish at depth", "seymour": "shallow alluvium; modest yields",
    "edwards": "the Edwards (Balcones Fault Zone): the EAA's permit cap means new large permits are bought, not issued",
    "none": "outside every major aquifer; a minor aquifer or surface water would have to serve",
}


DISTRICT_RULES = os.path.join(ROOT, "data", "water", "district_rules.yaml")
_district_cache: dict = {}


def district_rules() -> dict:
    """data/water/district_rules.yaml: the districts' own production caps,
    with their rule numbers, dates and verification status; {} without it."""
    if "d" not in _district_cache:
        try:
            import yaml
            with open(DISTRICT_RULES, encoding="utf-8") as fh:
                _district_cache["d"] = (yaml.safe_load(fh) or {}).get("districts") or {}
        except Exception:                                       # noqa: BLE001 — no yaml, no file: the read says so
            _district_cache["d"] = {}
    return _district_cache["d"]


GCD_DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")


def rules_keys() -> dict:
    """TWDB's short district name — what the designations pass stamps on
    parcel.gcd — to the district's key in district_rules.yaml, from the
    authority directory's own crosswalk. The rules file keys a district by
    whatever name its rule text uses ("Cow Creek Groundwater Conservation
    District"), so an exact match on the stamped "Cow Creek GCD" missed 59 of
    the 96 encoded districts and printed "not yet encoded" for each."""
    if "k" not in _district_cache:
        keys = {}
        try:
            with open(GCD_DIRECTORY, encoding="utf-8") as fh:
                for row in json.load(fh).get("districts") or []:
                    short = ((row.get("overlay") or {}).get("short_name") or "").strip()
                    if short and row.get("rules_key"):
                        keys[short] = row["rules_key"]
        except (OSError, ValueError):                           # no directory: exact names still resolve
            pass
        _district_cache["k"] = keys
    return _district_cache["k"]


NO_EXPORT_RULE = "the rules have no rule on it"        # how an entry opens its export field to say so
_STORE_NOTE = re.compile(r"[.\s]*\bRead on \d{4}-\d{2}-\d{2} for the oilfield: block below\b[^.]*\.?\s*$")


def export_for_reader(text) -> str:
    """An entry's export field without the store's own closing note of when it was read and for what: "Read on
    2026-11-14 for the oilfield: block below", and whatever follows it in the same sentence. The note is the
    store's, about itself. Anything before it is the district's rule and stays."""
    return _STORE_NOTE.sub("", str(text or "")).strip()


# WHAT A PARCEL'S READER IS TOLD ABOUT MOVING WATER OUT OF THE DISTRICT (2026-12-15). The line printed an entry's
# export field whole. A field is the store's account of a rule and of how it was read, and the accounts grew as
# rulebooks were read again: of 70 lines the median ran to 551 characters and the longest to 1,564, nine carried a
# note of something not read, and some opened on a bare "Rule 14" or a remark on an earlier reading. And 14 entries
# whose oilfield block found a permit or an authorization printed no line at all, their field being absent or
# worded without the word permit. The block's answer is the later reading, held to the rule's own words by its
# quote, so the line is built from it: the answer in the oilfield clause's words, and the rule. The words are
# platform/etl/districtoilfield.py's (QUESTIONS), repeated here and held equal by the suite: the readiness engines
# import nothing of the oilfield lens, and a check holds them to that.
EXPORT_QUESTION = "export_permit_required"
EXPORT_VERBS = {"YES": "needs a permit", "NO": "needs no permit",
                "CONDITIONAL": "needs a permit, outside the cases the rules except",
                "WITHIN_PERMIT": "is set inside the district's ordinary permit, not by a permit of its own",
                "PROHIBITED": "is prohibited by the rules"}
EXPORT_SILENT = "the rules say nothing either way on moving water out of the district"
EXPORT_REVISED = ", by rules the District has since revised"


def export_statement(rule) -> str:
    """What a district's rules say of moving water out of it, for a parcel's list of things to confirm: one short
    statement and its rule, or '' where there is nothing to tell.

    From the entry's oilfield block where it answers export_permit_required: "moving water out of the district
    needs a permit (Rule 21(a))", in the words platform/etl/districtoilfield.py gives each answer. Rules that
    answer nothing get a line too: silence is not an exemption, and the reader would otherwise have to find that
    out. A block read from rules the district has since revised says so. Only an entry with no such answer falls
    back on its export field, without the store's closing note, and only where the field names a permit."""
    rule = rule if isinstance(rule, dict) else {}
    block = rule.get("oilfield")
    answer = block.get(EXPORT_QUESTION) if isinstance(block, dict) else None
    if isinstance(block, dict) and isinstance(answer, dict):
        value = str(answer.get("value") or "").upper()
        said = EXPORT_SILENT if value == "SILENT" else (
            f"moving water out of the district {EXPORT_VERBS[value]}" if value in EXPORT_VERBS else "")
        if said:
            sup = block.get("superseded")
            return (said + (f" ({answer['rule']})" if answer.get("rule") else "")
                    + (EXPORT_REVISED if isinstance(sup, dict) and sup.get("on") else ""))
    export = export_for_reader(rule.get("export"))
    return export if export and not export.startswith(NO_EXPORT_RULE) and "permit" in export.lower() else ""


def _eaa(name) -> bool:
    return " ".join(str(name).lower().split()) == "edwards aquifer authority"


def edwards_absent(rec: dict) -> bool:
    """Whether the record maps aquifers under the parcel and the Edwards (Balcones Fault Zone) is not among them: the
    Edwards Aquifer Authority's rules apply to "the Edwards Aquifer within the Authority's boundaries" (its entry's
    applies_to), and those boundaries take in land where TWDB's maps place no Edwards (2026-12-20)."""
    mapped, _ = aquifers_under([], rec)
    return bool(mapped) and "edwards" not in mapped


def stamp_read(gcd, rec: dict | None = None) -> str:
    """A district stamp as the rules are read from it: with the parcel's record, a stamp that pairs the Edwards Aquifer
    Authority with another district drops the Authority where TWDB's maps place no Edwards aquifer under the parcel."""
    names = [n.strip() for n in str(gcd).split(" / ")]
    if rec is not None and len(names) > 1 and edwards_absent(rec):
        names = [n for n in names if not _eaa(n)] or names
    return " / ".join(names)


def district_rule(gcd, rec: dict | None = None) -> tuple[str, dict] | None:
    """The first district on the parcel ("A / B" where boundaries overlap)
    with an entry in the rules file, by its own name or through the
    directory's crosswalk; the name returned is the rules file's. Given the
    parcel's record, a stamp that pairs the Edwards Aquifer Authority with
    another district passes over the Authority where TWDB's maps place no
    Edwards aquifer under the parcel (2026-12-20)."""
    if not gcd or str(gcd).upper() in ("NONE", "NULL"):
        return None
    rules, keys = district_rules(), rules_keys()
    for name in stamp_read(gcd, rec).split(" / "):
        key = name if name in rules else keys.get(name)
        if key and key in rules:
            return key, rules[key]
    return None


GALLONS_PER_ACRE_FOOT = 325851.0
# The units a district's rules state an application threshold in: the words for each, and what one acre-foot a year
# comes to in it. A daily figure is read against the average day of a year's need, and a figure per acre against
# the need over the tract's acres.
THRESHOLD_UNITS = {"afy": ("acre-ft a year", 1.0),
                   "gal_per_year": ("gallons a year", GALLONS_PER_ACRE_FOOT),
                   "gal_per_day": ("gallons a day", GALLONS_PER_ACRE_FOOT / 365.0),
                   "afy_per_acre": ("acre-ft an acre a year", 1.0)}


def threshold_reach(th) -> str | None:
    """How a threshold's line ends, from its verb: the volume the rule states, in the rule's unit, and what the rules
    ask at it. It is the same for every need, so a line can be traced back to its item by it. None where the
    entry's item cannot be read."""
    if not isinstance(th, dict):
        return None
    unit = THRESHOLD_UNITS.get(str(th.get("unit")))
    vol = _num(th.get("volume"))
    if not unit or not vol or vol <= 0 or not th.get("asks"):
        return None
    also = f", {th['counted']}" if th.get("counted") else ""
    cite = f" ({th['rule']})" if th.get("rule") else ""
    return (f"{'is over' if th.get('reached_when') == 'above' else 'reaches'} the "
            f"{vol:,.{2 if th['unit'] == 'afy_per_acre' else 0}f} {unit[0]} at which the rules ask "
            f"{th['asks']}{also}{cite}")


def threshold_line(name: str, th, need: float, acres: float | None = None) -> str | None:
    """What a district's rules ask of an application once a need reaches a stated volume: one line, or None where
    the need stays under the line, no need is stated, or the entry's item cannot be read.

    An entry's `application_thresholds` is a list of items {volume, unit, reached_when, under, asks, counted, rule}.
    The volume is as the rule prints it, in acre-feet a year (afy), gallons a year, gallons a day, or acre-feet an
    acre a year (afy_per_acre), which is read against the need over the tract's acres and says nothing of a tract
    whose acres are not known. `reached_when`
    is "above" where the rule says more than the figure, and otherwise the figure itself reaches it. `under` closes
    a band from above: the item is silent once the need reaches it, where a larger threshold takes over. `counted`
    says what the rule counts the volume on, where that is not simply the amount asked for.

    A daily figure is held to the need's average day. A need that reaches it on average reaches it for certain, and
    one that does not may still reach it at its peak, of which the read knows nothing: it says nothing then. A
    threshold is a step in an application. It is not a ceiling and not a grant, and it moves no score."""
    if not isinstance(th, dict) or not need or need <= 0:
        return None
    unit = THRESHOLD_UNITS.get(str(th.get("unit")))
    vol, under = _num(th.get("volume")), _num(th.get("under"))
    if not unit or not vol or vol <= 0 or not th.get("asks"):
        return None
    per_afy = unit[1]
    per_acre = th["unit"] == "afy_per_acre"
    if per_acre and not (acres and acres > 0):
        return None
    mine = need / acres if per_acre and acres else need * per_afy
    above = th.get("reached_when") == "above"
    if not (mine > vol if above else mine >= vol) or (under and mine >= under):
        return None
    if per_acre:
        # two decimals, or as many more as it takes to tell the tract's figure from the rule's
        shown = next(m for d in (2, 3, 4, 6) for m in [f"{mine:,.{d}f}"] if m != f"{vol:,.{d}f}" or d == 6)
        # the acres by the acreage ladder: "{acres:,.0f} acres" read "on 1 acres", and 4.2 acres as 4 (2026-12-15)
        lead = f"{_afy(need)} acre-ft/yr on {_acres(acres)} is {shown} acre-ft an acre, so an application"
    elif th["unit"] == "afy":
        lead = f"at {_afy(need)} acre-ft/yr an application"
    elif th["unit"] == "gal_per_year":
        lead = f"at {_afy(need)} acre-ft/yr, {mine:,.0f} gallons a year, an application"
    else:
        lead = f"{_afy(need)} acre-ft/yr averages {mine:,.0f} gallons a day, so an application"
    return f"{name}: {lead} {threshold_reach(th)}"


def threshold_rule(name: str, th) -> str | None:
    """A district's application threshold said as the rule it is, with no need held to it: one line, or None where
    the entry's item cannot be read.

    `threshold_line` says a threshold of the need at hand. A reader who is shown no need has nothing to hold it
    to: the developer presentation (platform/portal/present.py) leaves the target's assumed volume out of every
    line, and says the rule alone (2026-12-16). A band is said whole. An item with `under` is silent from that
    volume up, where a larger threshold takes over, so its line gives both ends: the lower one alone would say of
    every larger application what the rules ask only of one under the next threshold."""
    reach = threshold_reach(th)
    if not reach:
        return None
    words = THRESHOLD_UNITS[str(th["unit"])][0]
    vol, under = _num(th.get("volume")) or 0.0, _num(th.get("under"))
    d = 2 if th["unit"] == "afy_per_acre" else 0
    above = th.get("reached_when") == "above"
    if under:
        size = f"{'over' if above else 'of at least'} {vol:,.{d}f} and under {under:,.{d}f} {words}"
    else:
        size = f"over {vol:,.{d}f} {words}" if above else f"of {vol:,.{d}f} {words} or more"
    return f"{name}: of an application {size} the rules ask {reach.split(' at which the rules ask ', 1)[1]}"


def _component(name: str) -> dict:
    return {"name": name, "score": None, "facts": [], "estimates": [], "confirm": [], "penalties": [], "coverage": 0.0}


def _miles(m) -> str:
    return f"{m / MI:,.1f} mi"


# The ladder itself lives in landscore, where every engine that prints a
# quantity can reach it — the same "0 acres" and "0 m" reached five surfaces
# because each module carried its own copy. These names stay because the
# components below and the portal both call them.
_acres = acres_phrase


def _afy(v: float) -> str:
    """An annual volume in acre-feet, for a sentence that supplies the unit: whole from one acre-foot up, as these
    lines have always said it, and to two decimals below one.

    A whole number made half an acre-foot "0 acre-ft/yr": a one-acre tract under a cap of half an acre-foot an acre
    was told its rules allow it nothing (2026-12-15). The acreage ladder beside this one mends the same for acres."""
    if 0 < v < 0.005:
        return "under 0.01"
    return f"{v:,.2f}" if 0 < v < 1 else f"{v:,.0f}"


# THE AQUIFERS A RULE LISTS, AND THOSE TWDB'S MAPS PLACE UNDER A PARCEL (2026-12-19). Nine districts give a per-acre
# figure aquifer by aquifer, and the read asked which of them lie under the tract. The record carries TWDB's major and
# minor aquifer maps in parcel.major_aquifer and parcel.minor_aquifer, in TWDB's names; a district's rules name an
# aquifer in their own words, a formation or a subdivision of it. The words each mapped aquifer goes by, the longer
# first, so that the Edwards-Trinity is not read as the Edwards or the Trinity. A rule's catch-all ("any other
# aquifer", "any aquifer other than ...") names none, and a formation TWDB does not map (an alluvium, the Reklaw)
# names none either: the maps neither place it nor rule it out.
AQUIFER_WORDS = (
    ("edwards-trinity", ("edwards-trinity", "edwards trinity")),
    ("carrizo-wilcox", ("carrizo", "wilcox", "simsboro", "calvert bluff", "hooper")),
    ("gulf coast", ("gulf coast",)), ("edwards", ("edwards",)), ("trinity", ("trinity",)), ("ogallala", ("ogallala",)),
    ("pecos valley", ("pecos valley",)), ("seymour", ("seymour",)), ("hueco-mesilla bolsons", ("hueco", "mesilla")),
    ("queen city", ("queen city",)), ("sparta", ("sparta",)), ("yegua-jackson", ("yegua-jackson", "yegua jackson")),
    ("hickory", ("hickory",)), ("marble falls", ("marble falls",)), ("ellenburger-san saba", ("ellenburger",)),
    ("igneous", ("igneous",)), ("west texas bolsons", ("west texas bolsons", "redford bolson")),
    ("rustler", ("rustler",)), ("woodbine", ("woodbine",)), ("nacatoch", ("nacatoch",)), ("blossom", ("blossom",)),
    ("brazos river alluvium", ("brazos river alluvium",)), ("dockum", ("dockum",)), ("capitan reef", ("capitan reef",)),
    ("lipan", ("lipan",)), ("blaine", ("blaine",)), ("marathon", ("marathon",)), ("cross timbers", ("cross timbers",)),
    ("rita blanca", ("rita blanca",)), ("bone spring-victorio peak", ("bone spring", "victorio peak")),
)


def aquifers_named(text) -> list[str]:
    """The aquifers of TWDB's maps a name or a rule's words name, by AQUIFER_WORDS, in its order; none for a rule's
    catch-all."""
    s = " ".join(str(text or "").lower().replace("_", " ").split())
    if s.startswith("any "):
        return []
    out: list[str] = []
    for aq, words in AQUIFER_WORDS:
        for w in words:
            if w in s:
                if aq not in out:
                    out.append(aq)
                s = s.replace(w, " ")
    return out


def aquifers_under(listed, rec: dict) -> tuple[list[str], list[str]]:
    """(the aquifers TWDB's maps place under the parcel, as named in AQUIFER_WORDS or else as the record has them;
    the keys of a rule's list that name one of them). Both empty where the record maps none."""
    mapped: list[str] = []
    for f in ("parcel.major_aquifer", "parcel.minor_aquifer"):
        for a in str(rec.get(f) or "").split(" / "):
            a = " ".join(a.split())
            if not a or a.upper() == "NONE":
                continue
            for x in aquifers_named(a) or [a.lower()]:
                if x not in mapped:
                    mapped.append(x)
    hit = [str(k) for k in listed if set(aquifers_named(k)) & set(mapped)] if mapped else []
    return mapped, hit


def _aquifer_title(a: str) -> str:
    """An aquifer's name as a sentence gives it: each word capitalised, hyphenated parts too."""
    return " ".join("-".join(p[:1].upper() + p[1:] for p in w.split("-")) for w in a.split())


def _the_list(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def well_in(k) -> str:
    """"a well in the Trinity", and of a catch-all key "a well in any other aquifer": the read said "in the any
    aquifer other than ..." of Medina County GCD's catch-all, and the like of two more entries' (2026-12-20)."""
    k = str(k)
    return f"a well in {k}" if k.lower().startswith(("any ", "other ", "all ")) else f"a well in the {k}"


def other_district_line(name: str, rule: dict) -> str | None:
    """The production rule of the parcel's other district in one line, where the read follows the first district's
    rules and both may reach a well there (2026-12-20); None where the entry states no rule the line can say."""
    dated = f"as of {rule['as_of']}" if rule.get("as_of") else "undated"
    cite = f"{rule.get('source_title')}, {dated}; {rule.get('status')}"
    cap = _num(rule.get("production_limit_afy_per_acre"))
    by = rule.get("production_limit_by_aquifer_afy_per_acre") or rule.get("by_aquifer_afy_per_acre") or {}
    by = {k: _num(v) for k, v in by.items() if _num(v) is not None} if isinstance(by, dict) else {}
    if by:
        brief = ("caps production by aquifer, in acre-ft per contiguous acre a year: "
                 + ", ".join(f"{v:g} for {well_in(k)}" for k, v in by.items()))
    elif cap:
        brief = f"caps production at {cap:g} acre-ft per contiguous acre a year"
    elif rule.get("production_rule_in_brief"):
        brief = "states its production rule: " + str(rule["production_rule_in_brief"])
    elif rule.get("status") == "NO_CAP":
        brief = "sets no per-acre production cap for a new permit"
    else:
        return None
    return f"{name}, the parcel's other district, {brief} ({cite})"


def names_said(items: list[str], conj: str = "and") -> str:
    """Names as a sentence lists them, "A and B" or, of the districts one of which would permit a well, "A or B"."""
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {conj} " + items[-1] if items else ""


def aquifers_under_line(name: str, listed, rec: dict) -> str | None:
    """The fact of which aquifers a district's rules list TWDB's maps place under the parcel, or None where the record
    maps none."""
    mapped, hit = aquifers_under(listed, rec)
    if not mapped:
        return None
    maps = _the_list([_aquifer_title(a) for a in mapped])
    head = f"TWDB's aquifer maps place the {maps} aquifer{'s' if len(mapped) > 1 else ''} under this parcel"
    if hit:
        return (f"{head}; of the aquifers {name}'s rules list, the {_the_list(hit)} "
                f"{'lies' if len(hit) == 1 else 'lie'} within them")
    return f"{head}; none of the aquifers {name}'s rules list by name lies within them"


def zone_placed(brief: dict, county) -> str | None:
    """Where the record's county settles which of a district's management zones a tract lies in, the sentence that
    says so: the zone whose whole counties hold it (by_county, with otherwise for the district's other counties), or
    that it lies in none where every zone lies in other counties (in_counties). None where the county does not settle
    it, or the record names no county."""
    named = " ".join(str(county or "").split())
    if not named:
        return None
    key = named.lower()
    by_county = brief.get("by_county")
    by_county = by_county if isinstance(by_county, dict) else {}
    for zone, counties in by_county.items():
        if key in {" ".join(str(c).lower().split()) for c in counties or []}:
            return f"the record's county, {named}, places the tract in {zone}"
    if by_county and brief.get("otherwise"):
        return f"the record's county, {named}, places the tract in {brief['otherwise']}"
    inside = [str(c) for c in brief.get("in_counties") or []]
    if inside and key not in {" ".join(c.lower().split()) for c in inside}:
        return (f"the record's county, {named}, is outside every zone the rules draw, all of which lie in "
                + _the_list(inside) + (" County" if len(inside) == 1 else " Counties"))
    return None


def water_shortfall(penalties) -> str | None:
    """Of a water read's penalties, the first that says the target's need is over what the district's rules allow
    the tract, or over what the district or the utility confirmed: the one a what-if table flags as water short.

    The portal's scenario table looked for it by the words "acre-feet" and "AF/yr". The penalties of a cap have said
    "acre-ft/yr" for as long as the table has stood, so a need raised over a district's cap lowered the score and
    went unflagged, and only a confirmed volume was ever told (2026-12-15). A halt on new permits and a closed
    aquifer are penalties of the water read too, and are not a shortfall of volume."""
    return next((str(p) for p in penalties or [] if "short of the target" in str(p) or "AF/yr is under" in str(p)),
                None)


def power_readiness(rec: dict, target: dict) -> dict:
    """Transmission, substation, grid activity, generation next door, the
    utility to call — read against the target load."""
    c = _component("power")
    load = float(target.get("load_mw") or 0.0)
    need_kv = voltage_for(load)
    # ERCOT's lists and its batches say nothing of the other grids
    grid = largeload.grid(rec)
    # A VOLTAGE IS READ THROUGH volts() (2026-12-15), as the site line and the industrial score read it. HIFLD writes
    # -999999 where it records no voltage, and this read printed it: "nearest line is -999,999 kV 0.6 mi away — a
    # distribution feeder". A voltage at or below nought is the absence of one.
    hv_m, hv_kv = _num(rec.get("parcel.grid_hv_m")), volts(rec.get("parcel.grid_hv_kv"))
    any_m, any_kv = _num(rec.get("parcel.grid_line_m")), volts(rec.get("parcel.grid_line_kv"))
    sub_m = _num(rec.get("parcel.substation_m"))
    measured = 0; s = 0.0
    if hv_m is None and any_m is None and sub_m is None:
        c["confirm"].append("no transmission layer read here — the grid pass has not run; the utility's map is the only answer")
        return c
    # transmission against the class the load needs
    if hv_m is not None:
        measured += 1
        kv = hv_kv or 0.0
        prox = 1.0 / (1.0 + (hv_m / MI) / 1.5)                 # 1.0 at the fence, 0.5 at 1.5 mi, 0.14 at 10 mi
        cls = 1.0 if kv >= need_kv else 0.55 if kv >= need_kv / 2 else 0.3
        s += 45.0 * prox * cls
        c["facts"].append(f"{kv:,.0f} kV transmission {_miles(hv_m)} away (HIFLD lines)" if kv else f"transmission line {_miles(hv_m)} away (HIFLD)")
        if load > 0:
            if kv >= need_kv:
                c["estimates"].append(f"a {load:,.0f} MW load ordinarily interconnects at {need_kv:,.0f} kV or above; the nearest line qualifies — complexity: " + ("low" if hv_m <= 1.5 * MI else "moderate (a line extension of " + _miles(hv_m) + ")"))
            elif kv:
                c["estimates"].append(f"a {load:,.0f} MW load wants {need_kv:,.0f} kV; the nearest line is {kv:,.0f} kV — a new tap or substation at transmission voltage is likely: complexity high")
                c["penalties"].append(f"nearest transmission is {kv:,.0f} kV against a {need_kv:,.0f} kV need")
            else:
                # the line's voltage is not on the record: it read "the nearest line is 0 kV" and was penalised as
                # a line of nought. The score is as it was, the lowest class; the words say what is not known.
                c["estimates"].append(f"a {load:,.0f} MW load wants {need_kv:,.0f} kV; the voltage of the nearest "
                                      "transmission line is not on the record — whether it qualifies is the "
                                      "utility's answer")
                c["confirm"].append("the voltage of the nearest transmission line — the record holds none; the "
                                    "transmission service provider's map")
    elif any_m is not None:
        measured += 1
        s += 10.0 / (1.0 + any_m / 1000.0)
        # a feeder under 10 kV is said to a decimal: 7.2 kV read "7 kV", and one under half a kilovolt "0 kV"
        c["facts"].append(f"nearest line is {figure(any_kv)} kV {_miles(any_m)} away — a distribution feeder"
                          if any_kv else f"nearest line {_miles(any_m)} away, voltage unknown")
        c["penalties"].append("no transmission-class line within reach — a large load would be a new build")
    if sub_m is not None:
        measured += 1
        s += 20.0 / (1.0 + (sub_m / MI) / 2.0)
        name = rec.get("parcel.substation_name")
        c["facts"].append(f"substation {_miles(sub_m)} away" + (f" ({name})" if name and not str(name).upper().startswith("UNKNOWN") else "") + " (HIFLD)")   # HIFLD's UNKNOWN304320 is not a name
    else:
        c["penalties"].append("no substation within 25 mi")
    # the grid that is coming and the grid that is here
    ia = _num(rec.get("parcel.ercot_queue_ia_mw")); q = _num(rec.get("parcel.ercot_queue_mw"))
    if ia is not None:
        measured += 1
        s += 10.0 * min(1.0, ia / 2000.0)
        # A SLOT A RECORD LEAVES EMPTY IS LEFT OUT (2026-12-15). A sweep of every field this engine reads, each
        # taken away in turn, found twelve places that printed None, an empty pair of brackets or a doubled space:
        # here, a report with no date printed "(ERCOT GIS report )". Each now says what it has and no more.
        # And a number the record lacks is not printed as nought: "0 MW asking", "relief 0 m", "(0 ac, NWI)".
        q_asof = rec.get("parcel.ercot_queue_asof")
        c["facts"].append(f"{ia:,.0f} MW in the county with a signed ERCOT interconnection agreement"
                          + (f", {q:,.0f} MW asking" if q is not None else "")
                          + " (ERCOT GIS report" + (f" {q_asof}" if q_asof else "") + ")")
        c["estimates"].append("generation with an agreement means transmission upgrades are being planned in this county — a market signal, not capacity for this site")
    pm, pmw, pname = _num(rec.get("parcel.plant_m")), _num(rec.get("parcel.plant_mw")), rec.get("parcel.plant_name")
    if _num(rec.get("parcel.plant_checked_m")) is not None:
        measured += 1
        if pm is not None:
            s += 8.0 / (1.0 + (pm / MI) / 3.0)
            # a plant with no name, technology or capacity on the record printed "None (None, 0 MW)"
            ptech = rec.get("parcel.plant_tech")
            pwhat = ", ".join(x for x in (str(ptech) if ptech else "", f"{pmw:,.0f} MW" if pmw else "") if x)
            c["facts"].append(f"{pname or 'a power plant'}" + (f" ({pwhat})" if pwhat else "")
                              + f" {_miles(pm)} away (EIA-860) — a transmission connection exists there")
        else:
            c["facts"].append("no operating power plant within 15 mi (EIA-860)")
    pp, ppm = rec.get("parcel.plant_proposed"), _num(rec.get("parcel.plant_proposed_m"))
    if pp and ppm is not None:
        s += 3.0
        ppmw = _num(rec.get("parcel.plant_proposed_mw"))
        c["facts"].append(f"{pp} (" + (f"{ppmw:,.0f} MW " if ppmw else "") + f"proposed) {_miles(ppm)} away (EIA-860)")
    util = rec.get("parcel.electric_utility")
    if util and str(util).upper() != "NONE":
        c["facts"].append(f"served by {util} ({rec.get('parcel.electric_utility_type') or 'utility'}) — the interconnection request goes there (HIFLD territories)")
    # the grid that is being built: ERCOT's planned and future projects
    um, ukv, ust, un = _num(rec.get("parcel.grid_upgrade_m")), _num(rec.get("parcel.grid_upgrade_kv")), rec.get("parcel.grid_upgrade_status"), _num(rec.get("parcel.grid_upgrades_10mi"))
    upgrade_named = None
    if rec.get("parcel.grid_upgrade_asof"):
        if um is not None:
            firm = 1.0 if str(ust or "").lower() in ("planned", "under construction", "in-service") else 0.5
            cls = 1.0 if (ukv or 0) >= need_kv else 0.6
            s += 6.0 * firm * cls / (1.0 + (um / MI) / 3.0)
            upgrade_named = rec.get("parcel.grid_upgrade")
            c["facts"].append("planned transmission" + (f": {upgrade_named}" if upgrade_named else "")
                              + f", {_miles(um)} away (ERCOT TPIT {rec['parcel.grid_upgrade_asof']})"
                              + (f"; {un:,.0f} project terminals within 10 mi" if un and un >= 2 else ""))
            c["estimates"].append("a planned project at the nearest substation is where the transmission service provider is already investing — a place to ask, not capacity for this site"
                                  if firm == 1.0 else "a conceptual project is a study, not a commitment; the in-service year moves")
        else:
            c["facts"].append("no planned or future ERCOT transmission project within 15 mi "
                              f"(TPIT {rec['parcel.grid_upgrade_asof']})"
                              + ("" if grid["grid"] == "ERCOT" else
                                 f"; {largeload.stands(grid)}, whose own projects are not in that list"))
    # the utility's own answer, when the workspace holds one (the verification workflow): it outranks every estimate above
    conf = rec.get("confirmed.power") or {}
    mw = _num(conf.get("mw")) if isinstance(conf, dict) else None
    if mw is not None:
        measured += 1
        when = f" by {conf.get('in_service')}" if conf.get("in_service") else ""
        c["facts"].append(f"utility confirmed: {mw:,.0f} MW available at {conf.get('station') or 'the substation named in the response'}{when} "
                          f"({conf.get('authority') or 'the transmission service provider'}, {conf.get('date') or 'undated'}) — a written response on file")
        if load <= 0 or mw >= load:
            s += 40.0
        else:
            s += 40.0 * mw / load
            c["penalties"].append(f"the utility's confirmed {mw:,.0f} MW is under the {load:,.0f} MW asked — the balance is a second request or a later phase")
        if conf.get("note"):
            c["facts"].append(f"the response says: {conf['note']}")
        c["confirm"].append("the interconnection agreement itself and its cost allocation — the confirmation is capacity, not a contract")
    else:
        # what nothing public answers
        c["confirm"].append("hosting capacity and a spare bay at the nearest substation — the transmission service provider's study")
        c["confirm"] += largeload.open_questions(rec, load)
        if upgrade_named:
            c["confirm"].append(f"whether {upgrade_named.split(' — ')[0]} adds a bay or capacity for a new load at that substation — the TSP, by project number")
        else:
            c["confirm"].append("grid congestion and planned upgrades on this line — "
                                + ("ERCOT's regional transmission plan, checked by name" if grid["grid"] == "ERCOT"
                                   else f"{largeload.operator(grid)} transmission plan"))
    # what the State asks before a study is the same for every tract of the grid: it stands behind the tract's own facts
    if asked := largeload.asks(rec, load):
        c["facts"].append(asked)
        c["estimates"].append(largeload.security(rec, load))
    c["score"] = clamp(s + 17.0) if measured else None
    c["coverage"] = round(measured / (6.0 if mw is not None else 5.0), 2)
    return c


def water_readiness(rec: dict, target: dict) -> dict:
    """Aquifer, district regime, wells around, surface water, the utility —
    read against the water the target needs."""
    c = _component("water")
    need = float(target.get("water_afy") or 0.0)
    aq = rec.get("parcel.major_aquifer"); gcd = rec.get("parcel.gcd")
    # THE THINGS TO CONFIRM THAT ONLY SIZE THE VOLUME (2026-12-15) are asked through ask(): which figure applies, on
    # which acres, and what the permit or the utility will grant. A written volume on file, the district's or the
    # utility's, answers those and no others (the step near the end of this read). They were told apart there by
    # their words, "permit", "district" and "will-serve". A district whose name spells out District lost every line
    # that began with its name, its application thresholds among them, and one written GCD kept them.
    sized: list[str] = []

    def ask(line: str) -> None:
        c["confirm"].append(line)
        sized.append(line)

    measured = 0; s = 0.0
    if aq is None and gcd is None and rec.get("parcel.water_ccn") is None:
        c["confirm"].append("no groundwater or CCN layer read here")
        return c
    if aq is not None:
        measured += 1
        key = str(aq).lower().strip()
        y = next((v for k, v in AQUIFER_YIELD.items() if k in key), 0.5)
        nk = next((k for k in AQUIFER_NOTE if k in key), None)
        note = AQUIFER_NOTE[nk] if nk else ""
        s += 35.0 * y
        # TWDB's map can place two aquifers at one point, and the stamp joins them, "Edwards / Trinity": they are said
        # as two, and a description is named by the one aquifer it describes (2026-12-20)
        aqs = [x.strip() for x in str(aq).split(" / ") if x.strip()]
        c["facts"].append((f"{_the_list(aqs)} aquifer{'s' if len(aqs) > 1 else ''} under the parcel"
                           if str(aq).upper() != "NONE" and aqs else "outside every major aquifer") + " (TWDB)")
        if nk and note:
            whose = (next((x for x in aqs if nk in x.lower()), str(aq)) if str(aq).upper() != "NONE"
                     else "no major aquifer")
            c["estimates"].append(f"{whose}: {note} — Acre's reading of TWDB's aquifer descriptions, not a yield")
        if need > 0:
            big = need >= 1000
            if y >= 0.9:
                c["estimates"].append(f"{_afy(need)} acre-ft/yr from groundwater is within what this aquifer "
                                      "ordinarily supports from a well field"
                                      + (" of several large wells" if big else ""))
            elif y >= 0.5:
                c["estimates"].append(f"{_afy(need)} acre-ft/yr from groundwater alone is uncertain here; a test well "
                                      "and the district's permit decide")
            else:
                c["estimates"].append(f"{_afy(need)} acre-ft/yr will not come from this aquifer alone — plan on a "
                                      "utility supply or surface water")
                c["penalties"].append("aquifer cannot be relied on for the target volume")
    if gcd is not None:
        measured += 1
        if _named(gcd):
            s += 10.0
            # a parcel inside two districts is stamped "A / B": both are named, the read says whose rules it follows,
            # and which district permits a well there is a thing to confirm (2026-12-20)
            gds = [x.strip() for x in str(gcd).split(" / ") if x.strip()] or [str(gcd)]
            c["facts"].append(f"{_the_list(gds)} permit{'s' if len(gds) == 1 else ''} wells here (TWDB district "
                              "boundaries)")
            # THE AUTHORITY'S RULES REACH THE EDWARDS ALONE (2026-12-20). A parcel stamped with the Edwards Aquifer
            # Authority and one other district, and no Edwards mapped under it, is read by the other district's rules,
            # and which of them permits a well is no longer a thing to confirm.
            eaa_out = len(gds) > 1 and any(_eaa(x) for x in gds) and edwards_absent(rec)
            if eaa_out:
                c["facts"].append("the Edwards Aquifer Authority's rules apply to the Edwards Aquifer within its "
                                  "boundaries, and TWDB's maps place no Edwards aquifer under the parcel")
            if len(gds) > 1 and not (eaa_out and len([x for x in gds if not _eaa(x)]) == 1):
                c["confirm"].append(f"which of {_the_list(gds)} permits a well here, for the aquifer it would draw "
                                    "from")
            # one argument, the stamp as read, so a lookup stood in for by a caller takes what it always took
            dr = district_rule(stamp_read(gcd, rec) if eaa_out else gcd)
            acres = _num(rec.get("parcel.gross_acres")) or 0.0
            if dr:
                name, rule = dr
                if len(gds) > 1:
                    c["facts"].append(f"of the {({2: 'two', 3: 'three'}).get(len(gds), len(gds))} districts, this read "
                                      f"follows {name}'s rules" + ("" if eaa_out else ", the first of them held here"))
                    # THE OTHER DISTRICT'S RULE, IN ONE LINE (2026-12-20). Where both districts may reach a well, the
                    # read follows the first held here and said nothing of the other's rule, Medina County GCD's figure
                    # for a Trinity well beside the Authority's rules among them. It is said beside, and not scored.
                    for other in gds:
                        odr = None if eaa_out and _eaa(other) else district_rule(other)
                        said = other_district_line(*odr) if odr and odr[0] != name else None
                        if said:
                            c["facts"].append(said)
                cap = _num(rule.get("production_limit_afy_per_acre"))
                # A rulebook that prints no date is cited as undated (2026-12-15): the read said "as of None" of
                # Llano Estacado UWCD's, whose entry says in `undated` that the document carries no year at all.
                dated = f"as of {rule['as_of']}" if rule.get("as_of") else "undated"
                cite = f"{rule.get('source_title')}, {dated}; {rule.get('status')}"
                # A CAP THAT TURNS ON THE COUNTY (2026-12-14). Middle Trinity GCD's rules adopted November 5, 2026 make
                # two management zones, each a whole county, with a lower figure for a well drilled or applied for on or
                # after September 11, 2026: one acre-foot in Bosque County and half of one in Coryell, where the
                # District's general figure is three. The parcel's county settles which, so the zone's figure is the
                # one multiplied out, and the entry's own words say whom the general figure is still for. A record
                # that names no county is read at the general figure, with each zone's figure said beside it. What
                # is added follows the figure for the tract, so the sentence opens as it always has (the narration
                # builder reads the two figures out of it).
                zones = rule.get("production_limit_by_county_afy_per_acre")
                zones = zones if isinstance(zones, dict) else {}
                county = " ".join(str(rec.get("parcel.county") or "").lower().split())
                county = county[:-7] if county.endswith(" county") else county
                at = next((k for k, v in zones.items() if str(k).lower() == county and isinstance(v, dict)), None)
                zone = zones[at] if at else None
                beside = ""
                if cap and zone and _num(zone.get("afy_per_acre")):
                    cap = _num(zone["afy_per_acre"])
                    beside = (", the figure of " + (f"the {zone['zone']}" if zone.get("zone") else f"{at} County")
                              + (f" for {zone['applies_to']}" if zone.get("applies_to") else "")
                              + (f"; {zone['otherwise']}" if zone.get("otherwise") else ""))
                elif cap and zones and not county:
                    beside = ("; the record names no county, and the rules set a lower figure in "
                              + ", ".join(f"{k} County ({_num(v.get('afy_per_acre')):g})" for k, v in zones.items()
                                          if isinstance(v, dict) and _num(v.get("afy_per_acre"))))
                # the ceiling depends on the aquifer a well is completed in, which the parcel record does not settle:
                # each case is stated. Where the entry names the permit the cap is on, or the unit the rule itself
                # states it in, that is said; and where the cap leaves part of the district out, that part is said
                # beside it.
                by_aq = rule.get("production_limit_by_aquifer_afy_per_acre") or {}
                cases = []
                if by_aq:
                    said = (f"; the rule states it as {rule['limit_as_the_rule_states_it']}"
                            if rule.get("limit_as_the_rule_states_it") else "")
                    cases.append(f"{name}'s rules cap {rule.get('capped_permit') or 'an operating permit'} at the "
                                 "lesser of the board's own determination and "
                                 + ", ".join(f"{v:g} acre-ft per contiguous controlled acre a year for {well_in(k)}"
                                             for k, v in by_aq.items())
                                 + f"{said} — a ceiling on a permit, not a grant ({cite})")
                    if rule.get("where_the_cap_does_not_reach"):
                        cases.append(f"{name}: {rule['where_the_cap_does_not_reach']} ({cite})")
                # which of the aquifers listed TWDB's maps place under the parcel, said beside the figures (2026-12-19)
                under_line = aquifers_under_line(name, list(by_aq or rule.get("by_aquifer_afy_per_acre") or {}), rec)
                if by_aq and under_line:
                    cases.append(under_line)
                # A FIGURE COUNTED FOR EACH AQUIFER (2026-12-15). Two districts count their per-acre figure aquifer by
                # aquifer, and their entries say so in `per_aquifer_layer`. McMullen GCD's half acre-foot is 'per
                # aquifer layer' (Rule 11(b)), so a tract drawing from two layers may be permitted it twice: a need
                # over one layer's worth is not short of the rule, where the read used to call the cap short. What
                # stands for the layers is the aquifers the record maps under the parcel, major and minor: a need
                # within that many layers' worth would take wells in more than one and scores nothing either way,
                # and one over all of them is short. A record that maps none, or one, is read as it always was.
                # Lost Pines GCD's Rule 9.1.A gives each of six aquifer units a figure and the tract none (the
                # branch further down).
                layered = bool(rule.get("per_aquifer_layer"))
                mapped = [a for f in ("parcel.major_aquifer", "parcel.minor_aquifer")
                          for a in (" ".join(x.split()) for x in str(rec.get(f) or "").split(" / "))
                          if a and a.upper() != "NONE"] if layered and cap and not by_aq else []
                # A FIGURE THAT TURNS ON A WELL'S DEPTH (2026-12-15). Evergreen UWCD's Rule 7.9(c)(1) permits a new
                # well in the Gulf Coast, the Yegua-Jackson and its other minor aquifers by the depth it is screened
                # at: half an acre-foot an acre a year above 400 feet, one to 600 and two below. The entry's scalar
                # is the most any well gets, and the record does not say how deep a well on the tract would go. An
                # entry holds such a rule in `figure_by_well_depth`: aquifers, says, rule and least_afy_per_acre. It
                # is a thing to confirm (further down), said where the record maps one of those aquifers under the
                # parcel, or maps none at all. And where every aquifer the record maps is one of them, a need over
                # the least figure is not called supported: it turns on the depth of the well.
                by_depth = rule.get("figure_by_well_depth")
                by_depth = by_depth if isinstance(by_depth, dict) and by_depth.get("says") else {}
                depth_under = [a.lower() for f in ("parcel.major_aquifer", "parcel.minor_aquifer")
                               for a in (" ".join(x.split()) for x in str(rec.get(f) or "").split(" / "))
                               if a and a.upper() != "NONE"] if by_depth else []
                depth_here = [str(a) for a in by_depth.get("aquifers") or []
                              if " ".join(str(a).lower().split()) in depth_under]
                depth_least = _num(by_depth.get("least_afy_per_acre")) if by_depth else None
                depth_only = bool(depth_here) and len(depth_here) == len(set(depth_under))
                # A FIGURE THAT TURNS ON A ZONE THE RECORD CANNOT PLACE (2026-12-15). Colorado County GCD's rules as
                # amended March 18, 2026 split the county in two along a line of roads. An operating permit is held
                # to one acre-foot an acre a year north and west of it (Rule 3.4.7(b)), and to 10.5 as an average
                # over three years south and east (Rule 3.4.7(a)). The record gives a parcel its district and its
                # county, and not its side of that line. An entry holds such a rule in `figure_by_management_zone`:
                # its scalar is the lower figure and `scalar_in` names its zone, with the higher figure
                # (`most_afy_per_acre`, `most_in`, and `most_counted` where it is counted another way), `says` and
                # `rule`. Both figures are multiplied out and said. A need within the lower one is supported in
                # either zone, one over the higher is short in either, and one between them is neither: it turns
                # on the zone, which is a thing to confirm (further down).
                by_zone = rule.get("figure_by_management_zone")
                by_zone = by_zone if isinstance(by_zone, dict) and by_zone.get("says") else {}
                zone_most = _num(by_zone.get("most_afy_per_acre")) if by_zone else None
                zone_most = zone_most if zone_most and cap and zone_most > cap and not zones and not by_aq else None
                zone_low = str(by_zone.get("scalar_in") or "one management zone")
                zone_high = str(by_zone.get("most_in") or "the other")
                if cap and acres > 0:
                    permitted = cap * acres
                    # A TOTAL ACROSS FORMATIONS IS NOT WHAT ONE FORMATION ALLOWS (2026-12-15). Post Oak Savannah GCD's
                    # rules as amended November 18, 2025 keep 2 acre-feet an acre as the total for all formations on
                    # a tract and give each formation a figure of its own, 1.5 at most. Where an entry says what one
                    # formation allows at most, its scalar is said as the total it is, and a need within the total
                    # but over that figure is neither supported by the rule nor short of it: it would take wells in
                    # more than one formation, and the read says so and scores nothing on it.
                    one = _num(rule.get("one_formation_at_most_afy_per_acre"))
                    one = one if one and by_aq and 0 < one < cap else None
                    if by_aq:
                        # with a scalar beside them, none of the cases is multiplied out into a figure for the tract
                        c["facts"] += cases
                        if one:
                            note = rule.get("one_formation_at_most_note")
                            c["facts"].append(f"{name}'s rules hold a tract to {cap:g} acre-ft per contiguous acre a "
                                              f"year for all its formations together — {_afy(permitted)} acre-ft/yr "
                                              f"on this tract's {_acres(acres)} — and one formation to at most "
                                              f"{one:g}" + (f" ({note})" if note else "") + f" ({cite})")
                    else:
                        if zone_most:
                            counted = f" {by_zone['most_counted']}" if by_zone.get("most_counted") else ""
                            beside = (f", the figure of {zone_low}; in {zone_high} it is {zone_most:g}{counted}, "
                                      f"{_afy(zone_most * acres)} acre-ft/yr on this tract, and the record does not "
                                      "place the tract in a zone")
                        each = ", for each aquifer layer under the land" if layered else ""
                        c["facts"].append(f"{name}'s rules cap production at {cap:g} acre-ft per contiguous acre a year"
                                          f" — {_afy(permitted)} acre-ft/yr on this tract's {_acres(acres)}{beside}"
                                          f"{each} ({cite})")
                    if need > 0:
                        if permitted >= need and one and one * acres < need:
                            c["estimates"].append(f"{_afy(need)} acre-ft/yr is within the {_afy(permitted)} the rules "
                                                  f"allow this acreage for all formations together, and over the "
                                                  f"{_afy(one * acres)} one formation allows at {one:g} acre-ft an "
                                                  "acre: it would take wells in more than one formation, each within "
                                                  "its own figure")
                        elif permitted >= need and depth_only and depth_least and depth_least * acres < need:
                            c["estimates"].append(f"{_afy(need)} acre-ft/yr is within the {_afy(permitted)} the rules "
                                                  f"allow this acreage at {cap:g} acre-ft an acre, and over the "
                                                  f"{_afy(depth_least * acres)} they allow a shallow well in the "
                                                  "aquifers the record maps under this parcel: it turns on how deep "
                                                  "a well here is screened")
                        elif permitted >= need:
                            s += 8.0
                            c["estimates"].append(f"the district's per-acre rule supports {_afy(need)} acre-ft/yr "
                                                  "on this acreage alone; the permit is still the board's decision")
                        elif zone_most and zone_most * acres >= need:
                            c["estimates"].append(f"{_afy(need)} acre-ft/yr is over the {_afy(permitted)} the rules "
                                                  f"allow this acreage in {zone_low} and within the "
                                                  f"{_afy(zone_most * acres)} they allow it in {zone_high}: it turns "
                                                  "on which zone the tract lies in")
                        elif zone_most:
                            s -= 10.0
                            more = (need - zone_most * acres) / zone_most
                            c["penalties"].append("district cap short of the target in either zone: "
                                                  f"{_afy(zone_most * acres)} acre-ft/yr allowed on {_acres(acres)} "
                                                  f"in {zone_high} and {_afy(permitted)} in {zone_low}, against "
                                                  f"{_afy(need)} needed — at least {more:,.0f} more contiguous acres "
                                                  "of groundwater rights, or a utility supply")
                            c["estimates"].append(f"{name}'s rules mean the target needs roughly "
                                                  f"{need / zone_most:,.0f} contiguous acres of rights in "
                                                  f"{zone_high} and {need / cap:,.0f} in {zone_low}")
                        elif len(mapped) > 1:
                            n_map = len(mapped)
                            n_need = math.ceil(need / permitted - 1e-9)
                            under = ", ".join(mapped[:-1]) + " and " + mapped[-1]
                            if n_need <= n_map:
                                c["estimates"].append(f"{_afy(need)} acre-ft/yr is over the {_afy(permitted)} the "
                                                      "rules allow this acreage in one aquifer layer, and they count "
                                                      "the figure for each layer under the land: it would take "
                                                      f"wells in at least {n_need} of the {n_map} aquifers the "
                                                      f"record maps under this parcel ({under}), each within the "
                                                      f"figure, or roughly {need / cap:,.0f} contiguous acres of "
                                                      "rights in one layer")
                            else:
                                s -= 10.0
                                more = (need - permitted * n_map) / (cap * n_map)
                                c["penalties"].append(f"district cap short of the target: {_afy(permitted)} "
                                                      f"acre-ft/yr allowed on {_acres(acres)} in each aquifer "
                                                      f"layer, {_afy(permitted * n_map)} across the {n_map} aquifers "
                                                      f"the record maps under this parcel, against {_afy(need)} "
                                                      f"needed — about {more:,.0f} more contiguous acres of "
                                                      "groundwater rights, or a utility supply")
                                c["estimates"].append(f"{name}'s {cap:g} af/ac rule, counted for each of {n_map} "
                                                      f"aquifer layers, means the target needs roughly "
                                                      f"{need / (cap * n_map):,.0f} contiguous acres of rights")
                            ask(f"{name}: which aquifer layers under this tract the per-acre figure "
                                f"may be counted on — the record maps the {under}, and the rules "
                                "count the figure for each layer")
                        else:
                            s -= 10.0
                            more = (need - permitted) / cap
                            c["penalties"].append(f"district cap short of the target: {_afy(permitted)} acre-ft/yr "
                                                  f"allowed on {_acres(acres)} against {_afy(need)} needed — about "
                                                  f"{more:,.0f} more contiguous acres of groundwater rights, or a "
                                                  "utility supply")
                            c["estimates"].append(f"{name}'s {cap:g} af/ac rule means the target needs roughly {need / cap:,.0f} contiguous acres of rights")
                elif by_aq and acres > 0:
                    # FIGURES BY AQUIFER AND NONE FOR THE TRACT (2026-12-15). Lost Pines GCD's Rule 9.1.A limits a
                    # permit applied for after June 21, 2023 to a figure for the aquifer unit its well is completed
                    # in, six units from 0.2 to 1.6 acre-feet an acre, and gives the tract as a whole no figure. Each
                    # case is stated, and multiplied out on the tract's acres as the most that unit could allow: the
                    # acres are known, and which units lie under them is not. A need every listed unit covers is
                    # supported as a scalar cap would support it. One that only some cover turns on the unit a well
                    # reaches and scores nothing. One over the best unit is short of the rule, unless the entry says
                    # the acreage is counted unit by unit (`per_aquifer_layer`): then it is held to the units together,
                    # and between the best one and all of them it would take wells in more than one.
                    figs: dict[str, float] = {}
                    for k, v in by_aq.items():
                        fig = _num(v)
                        if fig:
                            figs[str(k)] = fig
                    ranked = sorted(figs.items(), key=lambda kv: -kv[1])
                    c["facts"] += cases
                    if ranked:
                        c["facts"].append(f"on this tract's {_acres(acres)} that is at most "
                                          + ", ".join(f"{_afy(v * acres)} acre-ft/yr from the {k}" for k, v in ranked)
                                          + " — each counted only on the acres that lie over that aquifer")
                        ask(f"{name}: which of these aquifers lie under this tract, and which a well "
                            "here would produce from — the per-acre figure follows the aquifer")
                    if need > 0 and ranked:
                        best_k, best = ranked[0]
                        together = sum(figs.values()) if layered else best
                        fit = [k for k, v in ranked if v * acres >= need]
                        if len(fit) == len(ranked):
                            s += 8.0
                            c["estimates"].append(f"the district's per-acre rule supports {_afy(need)} acre-ft/yr on "
                                                  "this acreage alone in any aquifer it lists; the permit is still "
                                                  "the board's decision")
                        elif fit:
                            these = (f"the figure of the {fit[0]} allows" if len(fit) == 1 else
                                     "the figures of the " + ", ".join(fit[:-1]) + " and " + fit[-1] + " allow")
                            c["estimates"].append(f"{_afy(need)} acre-ft/yr is within what {these} on this acreage "
                                                  "and over what the others allow: it turns on the aquifer a well "
                                                  "here reaches")
                        elif together * acres >= need:
                            c["estimates"].append(f"{_afy(need)} acre-ft/yr is over the {_afy(best * acres)} any one "
                                                  f"aquifer allows on this acreage (the {best_k}) and within the "
                                                  f"{_afy(together * acres)} the listed aquifers allow together: the "
                                                  "rules count acreage aquifer by aquifer, so it would take wells "
                                                  "in more than one, each within its own figure")
                            ask(f"{name}: that one tract may hold a permit in each aquifer beneath "
                                "it, each at its own figure — the rules count acreage aquifer by "
                                "aquifer and do not say so in terms")
                        else:
                            s -= 8.0
                            c["penalties"].append(f"district cap short of the target: at most "
                                                  f"{_afy(together * acres)} acre-ft/yr on {_acres(acres)} from "
                                                  + ("every aquifer the rule lists together" if layered
                                                     else "the best aquifer") + f" against {_afy(need)} needed")
                elif rule.get("by_aquifer_afy_per_acre") and acres > 0:
                    by = rule["by_aquifer_afy_per_acre"]
                    c["facts"].append(f"{name} caps production by aquifer: " + ", ".join(f"{k} {v:g} af/ac" for k, v in by.items()) + f" ({cite})")
                    if under_line:
                        c["facts"].append(under_line)
                    if need > 0:
                        best = max(by.values())
                        if best * acres < need:
                            s -= 8.0
                            c["penalties"].append(f"district cap short of the target: at most {_afy(best * acres)} "
                                                  f"acre-ft/yr on {_acres(acres)} from the best aquifer against "
                                                  f"{_afy(need)} needed")
                elif cap or by_aq or rule.get("by_aquifer_afy_per_acre"):
                    # NO ACREAGE ON THE RECORD (2026-12-15). The three branches above multiply a figure out on the
                    # tract's acres. With none on the record the read said nothing of the district's rule at all,
                    # of forty-three of the forty-four entries that hold a figure. It is now said as the rule states
                    # it, with nothing multiplied out and no need held to it, and the acres are a thing to confirm.
                    if by_aq:
                        c["facts"] += cases
                        at_most = _num(rule.get("one_formation_at_most_afy_per_acre"))
                        if cap and at_most and 0 < at_most < cap:
                            note = rule.get("one_formation_at_most_note")
                            c["facts"].append(f"{name}'s rules hold a tract to {cap:g} acre-ft per contiguous acre a "
                                              "year for all its formations together, and one formation to at most "
                                              f"{at_most:g}" + (f" ({note})" if note else "") + f" ({cite})")
                    elif cap:
                        if zone_most:
                            counted = f" {by_zone['most_counted']}" if by_zone.get("most_counted") else ""
                            beside = f", the figure of {zone_low}; in {zone_high} it is {zone_most:g}{counted}"
                        each = ", for each aquifer layer under the land" if layered else ""
                        c["facts"].append(f"{name}'s rules cap production at {cap:g} acre-ft per contiguous acre a "
                                          f"year{beside}{each} ({cite})")
                    else:
                        listed = ", ".join(f"{k} {v:g} af/ac" for k, v in rule["by_aquifer_afy_per_acre"].items())
                        c["facts"].append(f"{name} caps production by aquifer: {listed} ({cite})")
                        if under_line:
                            c["facts"].append(under_line)
                    ask(f"{name}: the acres of this tract — the record gives none, and the rules "
                        "count the figure on them")
                elif rule.get("production_rule_in_brief"):
                    # A RULE THAT IS NOT ONE FIGURE AN ACRE (2026-12-15). Ten entries hold no scalar: their rules set
                    # production by class of use, from an aquifer's thickness, a water level, a well's depth or a
                    # service area, or from no acreage at all. Of seven of them the read said the district "caps
                    # production per contiguous controlled acre (None)", and of three it said nothing. Such an entry
                    # now says its rule in one sentence, `production_rule_in_brief`, and the read says it as a fact.
                    # Where the rule still bounds what an acre may be allowed, the entry holds the bound in
                    # `figure_range`: `most_afy_per_acre`, or `most_by_tract_acres` where the size of the tract picks
                    # it (pairs of acres-up-to and figure, the last one open), `least_afy_per_acre` where the rule
                    # has a floor a permit can count on, and `turns_on`, the thing the record does not hold. Both
                    # ends are multiplied out on the tract. A need within the least is supported as a cap would
                    # support it, one over the most is short of the rule, and one between them turns on that thing
                    # and scores nothing.
                    c["facts"].append(f"{name}: {rule['production_rule_in_brief']} ({cite})")
                    # WHAT THE RULES DO NOT STATE (2026-12-16). A rule in brief may rest on a figure the rules do not
                    # print: Guadalupe County GCD's Wilcox right has a maximum whose denominator Rule 5.4(f) leaves
                    # out, and its Carrizo right is a share of a cap the Board sets and the rules do not publish. The
                    # entry says what is to be asked of the District in `production_rule_to_confirm`, and the read
                    # asks it. It sizes the volume, so a written volume on file answers it.
                    if rule.get("production_rule_to_confirm"):
                        ask(f"{name}: {rule['production_rule_to_confirm']}")
                    rng = rule.get("figure_range")
                    rng = rng if isinstance(rng, dict) and rng.get("turns_on") else {}
                    most = _num(rng.get("most_afy_per_acre")) if rng else None
                    for step in (rng.get("most_by_tract_acres") or []) if rng else []:
                        if isinstance(step, (list, tuple)) and len(step) == 2:
                            upto = _num(step[0])
                            if upto is None or acres <= upto:
                                most = _num(step[1])
                                break
                    least = _num(rng.get("least_afy_per_acre")) if rng else None
                    if most and acres > 0:
                        low = f", and {_afy(least * acres)} at the least" if least else ""
                        c["facts"].append(f"on this tract's {_acres(acres)} that is at most {_afy(most * acres)} "
                                          f"acre-ft/yr{low} — it turns on {rng['turns_on']}")
                        if need > 0:
                            if least and least * acres >= need:
                                s += 8.0
                                c["estimates"].append(f"the district's rule supports {_afy(need)} acre-ft/yr on this "
                                                      "acreage at its least figure; the permit is still the board's "
                                                      "decision")
                            elif most * acres >= need:
                                over = f" and over the {_afy(least * acres)} they allow at the least" if least else ""
                                c["estimates"].append(f"{_afy(need)} acre-ft/yr is within the {_afy(most * acres)} the "
                                                      f"rules allow this acreage at most{over}: it turns on "
                                                      f"{rng['turns_on']}")
                            else:
                                s -= 10.0
                                c["penalties"].append("district rule short of the target: at most "
                                                      f"{_afy(most * acres)} acre-ft/yr allowed on {_acres(acres)} "
                                                      f"against {_afy(need)} needed")
                    elif most:
                        ask(f"{name}: the acres of this tract — the record gives none, and the rules "
                            "count the figure on them")
                    # A CIRCLE OF ACRES SIZED BY A WELL'S RATE (2026-12-15). Brazos Valley GCD's Rule 7.1(c) limits a
                    # new well by the contiguous acres assigned to its site: a circle whose radius in feet is the
                    # well's average rate times a spacing figure. The acres a permit needs grow with the square of
                    # its volume, so no figure an acre is true, and the read said only that the figure was the
                    # District's to give. An entry holds such a rule in `figure_by_assigned_circle`: gpm_per_afy, the
                    # rule's own conversion of a year's volume to a rate; feet_per_gpm, the spacing figures the
                    # circle may be drawn at, where the rules leave more than one open; turns_on, says and rule; and
                    # well_limit_gpm with well_limit_in where a well is held to a rate besides. The read turns the
                    # circle round: were all of the tract one circle, the most a single well there could be
                    # permitted, at each figure. A need within the least is supported as a cap would support it. One
                    # between the two turns on the figure and scores nothing. One over the most is not short of the
                    # rule, which assigns acres well by well: it would take more than one well, and scores nothing.
                    circ = rule.get("figure_by_assigned_circle")
                    circ = circ if isinstance(circ, dict) and circ.get("turns_on") else {}
                    per_afy = _num(circ.get("gpm_per_afy")) if circ else None
                    feet = sorted({f for f in (_num(x) for x in circ.get("feet_per_gpm") or []) if f and f > 0})
                    if per_afy and per_afy > 0 and feet and acres > 0:
                        radius = math.sqrt(acres * 43560.0 / math.pi)       # feet: a circle that is the whole tract
                        w_most, w_least = radius / (per_afy * feet[0]), radius / (per_afy * feet[-1])
                        drawn = f"{feet[0]:g} {'foot' if feet[0] == 1 else 'feet'} per gallon a minute"
                        low = f", and {_afy(w_least)} at {feet[-1]:g}" if len(feet) > 1 else ""
                        held = _num(circ.get("well_limit_gpm"))
                        besides = ""
                        if held and held > 0 and w_most * per_afy > held:
                            ref = f" ({circ['well_limit_rule']})" if circ.get("well_limit_rule") else ""
                            besides = (f"; a well in {circ.get('well_limit_in') or 'the district'} is held to "
                                       f"{held:,.0f} gallons a minute besides{ref}, {_afy(held / per_afy)} acre-ft/yr "
                                       "by the same conversion")
                        c["facts"].append(f"were this tract's {_acres(acres)} one such circle, a single well there "
                                          f"could be permitted at most {_afy(w_most)} acre-ft/yr with the circle "
                                          f"drawn at {drawn}{low}{besides} — it turns on {circ['turns_on']}")
                        if need > 0:
                            if w_least >= need:
                                s += 8.0
                                which = "either spacing figure" if len(feet) > 1 else "its spacing figure"
                                c["estimates"].append(f"the district's rule supports {_afy(need)} acre-ft/yr from one "
                                                      f"well on this acreage at {which}; the permit is still the "
                                                      "board's decision")
                            elif w_most >= need:
                                c["estimates"].append(f"{_afy(need)} acre-ft/yr is within the {_afy(w_most)} one well "
                                                      f"on this acreage could be assigned at {drawn} and over the "
                                                      f"{_afy(w_least)} at {feet[-1]:g}: it turns on "
                                                      f"{circ['turns_on']}")
                            else:
                                c["estimates"].append(f"{_afy(need)} acre-ft/yr is over the {_afy(w_most)} one well "
                                                      "on this acreage could be assigned at most: the rules assign "
                                                      "acres well by well, so it would take more than one well, "
                                                      "each on a circle of its own, or more acres")
                    elif per_afy and per_afy > 0 and feet:
                        ask(f"{name}: the acres of this tract — the record gives none, and the rules "
                            "size a well's circle on them")
                    if circ.get("says"):
                        ask(f"{name}: {circ['says']} ({circ.get('rule') or cite})")
                elif rule.get("status") == "NO_CAP":
                    c["facts"].append(f"{name}'s rules set no per-acre production cap — permits are by need, spacing and historic use ({cite})")
                elif rule.get("status") == "PARTIAL":
                    # an entry with no basis is said without one, where the read printed "(None)"
                    basis = f" ({rule['basis']})" if rule.get("basis") else ""
                    ask(f"{name} caps production per contiguous controlled acre{basis} — the figure "
                        "for this aquifer, from the district")
                else:
                    # an entry that holds no production rule at all says so, where the read said nothing (Hays
                    # Trinity GCD's entry follows the District's drought stage and holds no rule of production)
                    ask(f"{name}: how its rules set the volume of a permit — this record holds no "
                        "production rule for the district")
                # A halt is a dated finding (moratorium: true with moratorium_as_of). Most entries
                # carry `moratorium` as the reader's description — "no moratorium ... appears in
                # the rules" — and a non-empty string is not a halt.
                if rule.get("moratorium") is True or rule.get("moratorium_as_of"):
                    stale = False
                    try:
                        import datetime as _dt
                        stale = (_dt.date.today() - _dt.date.fromisoformat(rule.get("moratorium_as_of") or "1970-01-01")).days > int(rule.get("moratorium_ttl_days") or 30)
                    except ValueError:
                        stale = True
                    if stale:
                        c["confirm"].append(f"{name} reported a halt on new production permits on {rule.get('moratorium_as_of')} ({rule.get('moratorium_note')}); past its {rule.get('moratorium_ttl_days')}-day check window — confirm with the district before anything else")
                    else:
                        s -= 25.0
                        c["penalties"].append(f"{name}: no new production permits ({rule.get('moratorium_note')}; as of {rule.get('moratorium_as_of')})")
                # AQUIFERS A DISTRICT HAS CLOSED TO NEW PERMITS (2026-12-14). Blanco-Pedernales GCD's Rule 3.1.C: no
                # Operating Permit for a new well in three named aquifers, on any acreage and for any need. The
                # record does not say which aquifer a well on the tract would be completed in, so the closure is
                # stated as a fact of the district and the aquifer is the thing to confirm. One case the record
                # does settle: an aquifer mapped under the parcel, major or minor, is itself one of the closed
                # ones (the Marble Falls is a minor aquifer). That is a penalty, drawn once, and not a hard one,
                # since a well may still reach another aquifer beneath. Both fields name every aquifer under the
                # centroid, joined by " / ".
                closed = [" ".join(str(a).split()) for a in (rule.get("closed_aquifers") or []) if a]
                if closed:
                    listed = closed[0] if len(closed) == 1 else ", ".join(closed[:-1]) + " and " + closed[-1]
                    c["facts"].append(f"{name}'s rules issue no operating permit for a new well in the {listed} "
                                      f"aquifer{'s' if len(closed) > 1 else ''} ({cite})")
                    c["confirm"].append(f"{name}: which aquifer a well on this tract would be completed in — a new "
                                        "well in a closed one gets no operating permit")
                    under = {" ".join(a.lower().split()) for f in ("parcel.major_aquifer", "parcel.minor_aquifer")
                             for a in str(rec.get(f) or "").split(" / ")}
                    hit = [a for a in closed if a.lower() in under]
                    if hit:
                        s -= 10.0
                        these = hit[0] if len(hit) == 1 else ", ".join(hit[:-1]) + " and " + hit[-1]
                        c["penalties"].append(f"the {these} aquifer{'s' if len(hit) > 1 else ''} under this parcel "
                                              f"take{'' if len(hit) > 1 else 's'} no new operating permit in {name} "
                                              "— a well would have to produce from another aquifer")
                if by_depth and (depth_here or not depth_under):
                    tail = ""
                    if depth_here:
                        tail = (" — the record maps the "
                                + (depth_here[0] if len(depth_here) == 1
                                   else ", ".join(depth_here[:-1]) + " and " + depth_here[-1])
                                + " under this parcel")
                    if depth_least and acres > 0 and need > depth_least * acres:
                        tail += ((";" if tail else " —") + " at the least of those figures this tract's "
                                 f"{_acres(acres)} would be permitted {_afy(depth_least * acres)} acre-ft/yr against "
                                 f"{_afy(need)} needed")
                    ask(f"{name}: {by_depth['says']} ({by_depth.get('rule') or cite}){tail}")
                if zone_most:
                    ask(f"{name}: {by_zone['says']} ({by_zone.get('rule') or cite})")
                # A VOLUME AT WHICH THE RULES ASK MORE OF AN APPLICATION (2026-12-14): a hydrogeological test or
                # report, notice to neighbours, monitoring wells, the Board in place of the General Manager. The
                # entry lists them in `application_thresholds`, and each one the target's need reaches is said.
                # WHERE NO NEED IS STATED, EACH IS SAID AS THE RULE IT IS (2026-12-18). A land-investment target
                # states no need, and was told nothing of a district's thresholds, which are what a buyer's
                # application would meet. With no need to hold one to, each is a fact of the district with its
                # citation (threshold_rule). A read with a need is as it was: it says the ones the need reaches.
                for th in rule.get("application_thresholds") or []:
                    # A RULE THAT REACHES A USE AT ANY VOLUME (2026-12-19). Evergreen UWCD's Rule 7.13 asks a well
                    # for monitoring of a permit over 4,000 acre-feet a year, and of any permit for power generation
                    # or a data or computing center. The read held a need to the volume alone, and a data center's
                    # 1,500 acre-feet was told nothing of it. An item names the target uses it reaches whatever their
                    # volume in `at_any_volume_for`, and a target of such a use is told so, in place of the line its
                    # need would bring.
                    uses = th.get("at_any_volume_for") if isinstance(th, dict) else None
                    if isinstance(uses, list) and str(target.get("use") or "") in uses and th.get("asks"):
                        c["confirm"].append(f"{name}: the rules ask {th['asks']} of any permit for {as_a(target)}, "
                                            f"whatever its volume ({th.get('rule') or cite})")
                        continue
                    said = threshold_line(name, th, need, acres)
                    if said:
                        c["confirm"].append(said)
                    elif need <= 0:
                        stated = threshold_rule(name, th)
                        if stated:
                            c["facts"].append(stated)
                # THE MANAGEMENT ZONES A DISTRICT'S RULES DRAW (2026-12-19). Seventeen entries hold, in
                # `management_zones`, the zones their rules draw: lines on a map, groups of whole counties, aquifers,
                # kinds of water. What turns on the zone differs from one district to the next (a figure, a spacing,
                # a cut in drought), and the read said none of it. Such an entry holds `zones_in_brief`: what the
                # zones are and what turns on them, and where the record's county settles the zone, the counties.
                # The zones are said as a fact of the district; the tract's zone is named where its county settles
                # it, and asked of the district where it does not. Nothing is scored: the figures the read
                # multiplies out are as they were, and two districts whose figure turns on a zone (Middle Trinity's
                # counties and Colorado County's line) hold no brief, since the read says their zones already.
                brief = rule.get("zones_in_brief")
                if isinstance(brief, dict) and brief.get("says"):
                    c["facts"].append(f"{name}'s management zones: {brief['says']} ({cite})")
                    placed = zone_placed(brief, rec.get("parcel.county"))
                    if placed:
                        c["facts"].append(placed)
                    elif brief.get("ask"):
                        c["confirm"].append(f"{name}: {brief['ask']}")
                # HOW THE RULES CAN CUT PRODUCTION, OR HALT NEW PERMITS (2026-12-19). A permit's volume is the
                # board's to cut: by threshold levels of drawdown, by proportional adjustment, in a declared
                # depletion area or drought, or permit by permit after a hearing; and a drought stage can halt new
                # permits. The entries hold readings of it in `curtailment` and in `moratorium`, and the read said
                # none of it. Twenty-seven now hold `curtailment_in_brief`, one sentence of how a cut comes (`says`)
                # and, where one could be in force, what to ask the district (`ask`): the rules cannot say whether
                # it is. The Edwards Aquifer Authority's critical-period cuts are said with its pools
                # (zones_in_brief). It is a fact of the district and a question, and it moves no score. The question
                # is not one a written volume answers, so it is not asked through ask().
                cut = rule.get("curtailment_in_brief")
                if isinstance(cut, dict) and cut.get("says"):
                    c["facts"].append(f"{name}'s rules on curtailment: {cut['says']} ({cite})")
                    if cut.get("ask"):
                        c["confirm"].append(f"{name}: {cut['ask']}")
                # A DISTRICT'S SPACING RULES IN BRIEF (2026-12-19). Eighty entries hold, in `spacing`, a reading of
                # how far a new well stands from the property lines and from other wells, and the read said none of
                # it: it asked for the spacing with the rest of the operating permit. Seventy-one now hold
                # `spacing_in_brief`, one sentence of the rule (`says`) and, where the rules leave the figure to the
                # district, what to ask it (`ask`). Where the rules ask one distance from every property line of the
                # well `line_for` names (`line_ft`, the least they set where it grows with a well's size), a tract
                # smaller than a circle of that radius has no point that far from all its lines, whatever its shape:
                # were it one circle, its centre would be nearer the edge. The read then asks whether the district
                # would grant an exception. It is a fact of the district and a question, and it moves no score.
                spaced = rule.get("spacing_in_brief")
                if isinstance(spaced, dict) and spaced.get("says"):
                    c["facts"].append(f"{name}'s rules on spacing: {spaced['says']} ({cite})")
                    line = _num(spaced.get("line_ft")) or 0.0
                    if line > 0 and 0 < acres and acres * 43560.0 < math.pi * line * line:
                        centre = math.floor(math.sqrt(acres * 43560.0 / math.pi))
                        c["confirm"].append(f"{name}: whether it would grant an exception to its spacing rule for a "
                                            f"well on this tract — were its {_acres(acres)} one circle, the centre "
                                            f"would lie {centre:,} feet from the edge, short of the {line:,.0f} feet "
                                            f"the rules ask of {spaced.get('line_for') or 'a well'}")
                    if spaced.get("ask"):
                        c["confirm"].append(f"{name}: {spaced['ask']}")
                # MOVING WATER OUT OF THE DISTRICT: one short statement and its rule (export_statement, above).
                export = export_statement(rule)
                if export:
                    c["confirm"].append(f"{name}: {export} — only if water leaves the district")
                ask(f"{name}: the operating permit itself — spacing, tract size and the volume the board grants")
            else:
                ask(f"{gcd}: production permit, spacing and any tract-size rule for a well of this size — the "
                    "district's rules and its board (not yet encoded in data/water/district_rules.yaml)")
        else:
            s += 18.0
            c["facts"].append("no groundwater district — a well needs no permit (the rule of capture)")
            c["estimates"].append("no permit does not mean no limit: a neighbour's pumping and the well's own yield still bound it")
    if rec.get("parcel.pgma"):
        s -= 8.0
        c["facts"].append(f"{gcdnames.pgma_name(rec['parcel.pgma'])} — a TCEQ priority groundwater management area "
                          "(expected critical groundwater problems)")
        c["penalties"].append("inside a priority groundwater management area")
    if rec.get("parcel.edwards_zone"):
        s -= 5.0
        c["facts"].append(f"{rec['parcel.edwards_zone']} (30 TAC ch. 213) — Edwards Aquifer protection rules on site development")
    depth, n = _num(rec.get("parcel.area_well_median_depth_ft")), _num(rec.get("parcel.area_supply_well_count"))
    if n is not None:
        measured += 1
        s += 6.0 * min(1.0, n / 10.0)
        # A COUNT OF ONE TAKES THE SINGULAR (2026-12-15). The repository's line linter, run over this engine's lines
        # on drawn records, found "1 supply wells", "held 1 years" and "1 accounts new".
        c["facts"].append(f"{n:,.0f} supply well{'' if f'{n:,.0f}' == '1' else 's'} with a recorded depth within about "
                          "a mile of the tract's centre point"
                          + (f", median depth {depth:,.0f} ft" if depth else "") + " (TWDB drillers' reports)")
        if depth and depth > 800:
            c["estimates"].append(f"wells here run {depth:,.0f} ft deep — a production well is a real capital item")
    water = rec.get("parcel.water_ccn")
    if water is not None:
        measured += 1
        if _named(water):
            s += 22.0
            two = len(holders(water)) > 1                 # certificated areas that overlap (2026-12-25)
            c["facts"].append(f"inside the water CCNs of {holders_said(water)}, whose areas overlap here — each "
                              "certificated and obliged to serve (PUC)" if two else
                              f"inside {holders_said(water)}'s water CCN — certificated and obliged to serve (PUC)")
            who = holders_said(water, "or")
            ask(f"{who}: capacity for {_afy(need)} acre-ft/yr and the connection cost — a "
                "will-serve letter" if need else f"{who}: a will-serve letter")
        else:
            c["facts"].append("no certificated water provider here (PUC CCN)")
            c["penalties"].append("no utility water — a well field or an extension agreement")
    wr = _num(rec.get("parcel.water_right_m"))
    if wr is not None:
        measured += 1
        if wr <= 3 * MI:
            s += 5.0
            c["facts"].append(f"a surface-water right diverts {_miles(wr)} away (TCEQ water rights)")
            c["confirm"].append("whether any surface-water right is for sale or lease in this basin — TCEQ's water rights database and the river authority")
    wb, wbk, wba = _num(rec.get("parcel.waterbody_m")), rec.get("parcel.waterbody_kind"), _num(rec.get("parcel.waterbody_acres"))
    if wb is not None and wbk and "lake" in str(wbk).lower() and wba and wba >= 500:
        s += 4.0
        c["facts"].append(f"{rec.get('parcel.waterbody_name') or 'a reservoir'} ({wba:,.0f} ac) {_miles(wb)} away (NHD)")
    sk, sm = rec.get("parcel.stream_kind"), _num(rec.get("parcel.stream_m"))
    if sk == "perennial" and sm is not None and sm <= 800:
        c["facts"].append(f"a perennial stream {sm:,.0f} m away (NHD) — a floodplain question as much as a supply")
    # the district's or the provider's own answer, when the workspace holds one (the verification workflow)
    wconf = rec.get("confirmed.water") or {}
    afy = _num(wconf.get("afy")) if isinstance(wconf, dict) else None
    if afy is not None:
        measured += 1
        need_afy = float(target.get("water_afy") or 0.0)
        kind = wconf.get("kind") or "permittable"
        c["facts"].append(f"{wconf.get('authority') or 'the district'} confirmed: about {_afy(afy)} AF/yr {kind}"
                          f"{' — ' + str(wconf['note']) if wconf.get('note') else ''} ({wconf.get('date') or 'undated'}) — a written response on file")
        # the other utility's answer, where two certificates overlap and each was written to (2026-12-25)
        for a in wconf.get("also") or []:
            v = _num(a.get("afy")) or 0.0
            c["facts"].append(f"{a.get('authority') or 'the other utility'} answered: "
                              f"{'about ' if v else ''}{_afy(v)} AF/yr {a.get('kind') or kind}"
                              f"{' — ' + str(a['note']) if a.get('note') else ''} ({a.get('date') or 'undated'}) — "
                              "a written response on file"
                              + ("; the larger commitment is the one counted" if afy > v else
                                 "; only one of the answers is counted" if v else ""))
        if need_afy <= 0 or afy >= need_afy:
            s += 30.0
        else:
            s += 30.0 * afy / need_afy
            c["penalties"].append(f"the confirmed {_afy(afy)} AF/yr is under the {_afy(need_afy)} AF/yr asked")
        # the questions that only size the volume, and no other: a halt on new permits, a closed aquifer, what an
        # application of this size is asked for and what leaving the district takes are still to be confirmed
        c["confirm"] = [x for x in c["confirm"] if x not in sized]
        if afy < need_afy and wconf.get("waiting"):       # another utility holds a certificate here: still to be asked
            c["confirm"].append(f"{holders_said(' | '.join(wconf['waiting']), 'or')}: capacity for {_afy(need_afy)} "
                                "acre-ft/yr and the connection cost — a will-serve letter")
        c["confirm"].append("the operating permit or the service agreement itself — the confirmation is the authority's read, not its board's act")
    c["confirm"].append("a hydrogeologist's yield estimate and a test well before any volume is relied on")
    c["confirm"].append("projected regional shortage and the planned strategies for this county in the 2027 State Water Plan — a check by name")
    c["score"] = clamp(s + 20.0) if measured else None
    c["coverage"] = round(measured / (6.0 if afy is not None else 5.0), 2)
    return c


def development_readiness(rec: dict, target: dict) -> dict:
    """Flood, wetlands, terrain, soils, entitlement, protected land, pipelines,
    environmental listings — what stands between the plat and the pad."""
    c = _component("development")
    measured = 0; s = 70.0
    data_center = (target.get("use") or "data_center") == "data_center"
    own = largeload.county(rec, _num(rec.get("parcel.gross_acres"))) if data_center else None
    sfha, fw = _num(rec.get("parcel.sfha_fraction")), _num(rec.get("parcel.floodway_fraction"))
    if sfha is not None:
        measured += 1
        s -= 45.0 * min(1.0, sfha / 0.5)
        c["facts"].append(f"{sfha:.0%} of the parcel in the 1% floodplain (FEMA NFHL)")
        if fw:
            s -= 30.0 * min(1.0, fw / 0.3)
            c["facts"].append(f"{fw:.0%} in a regulatory floodway — no fill, no structures")
            if fw >= 0.25:
                c["penalties"].append("a quarter or more of the parcel is floodway")
        elif rec.get("parcel.flood_zones_checked"):
            c["facts"].append("no regulatory floodway on the parcel (NFHL)")
        if sfha >= 0.5:
            c["penalties"].append("half or more of the parcel floods")
    wm, wn = _num(rec.get("parcel.wetland_m")), _num(rec.get("parcel.wetlands_500m"))
    if _num(rec.get("parcel.wetland_checked_m")) is not None:
        measured += 1
        if wm is not None and wm == 0:
            s -= 15.0
            wac = _num(rec.get("parcel.wetland_acres"))
            c["facts"].append(f"centroid inside a mapped {rec.get('parcel.wetland_type') or 'wetland'} ("
                              + (f"{wac:,.0f} ac, " if wac is not None else "") + "NWI)")
            c["penalties"].append("wetland at the centroid — a Section 404 delineation before design")
        elif wn:
            s -= min(8.0, 2.0 * wn)
            c["facts"].append(f"{wn:,.0f} mapped wetland polygon(s) within 500 m (NWI)")
        else:
            c["facts"].append("no mapped wetland within 500 m (NWI)")
    slope = _num(rec.get("parcel.dem_slope_pct"))
    if slope is not None:
        measured += 1
        s -= 30.0 * min(1.0, max(0.0, slope - 2.0) / 13.0)
        rlf, dres = _num(rec.get("parcel.relief_m")), _num(rec.get("parcel.dem_res_m"))
        c["facts"].append(f"mean grade {slope:.1f}% over the parcel window"
                          + (f", relief {rlf:,.0f} m" if rlf is not None else "")
                          + " (3DEP" + (f" at {dres:,.0f} m" if dres else "") + ")")
        if slope > 8:
            c["penalties"].append(f"grade {slope:.0f}% — pads mean cut and fill")
    lith = rec.get("parcel.lithology_class")
    if lith:
        measured += 1
        if lith in ("shale or clay",):
            s -= 6.0
            c["facts"].append(f"{lith} at the surface (Geologic Atlas) — expansive soils; stiffened slabs")
        elif lith in ("evaporite", "water"):
            s -= 10.0
            c["facts"].append(f"{lith} mapped at the surface (Geologic Atlas)")
        else:
            c["facts"].append(f"{lith} at the surface (Geologic Atlas)")
    bn, bchk = _num(rec.get("parcel.bldg_count")), _num(rec.get("parcel.bldg_checked_m"))
    if bchk is not None:
        measured += 1
        if bn:
            fp, big = _num(rec.get("parcel.bldg_footprint_m2")) or 0.0, _num(rec.get("parcel.bldg_largest_m2")) or 0.0
            c["facts"].append(f"{bn:,.0f} mapped building footprint{'s' if bn != 1 else ''} within a parcel-sized circle of the centroid, "
                              f"{fp * SQFT_PER_M2:,.0f} sq ft in all, the largest {big * SQFT_PER_M2:,.0f} sq ft (Overture, {rec.get('parcel.bldg_source') or 'ML footprints'} — a detection on imagery, not a survey)")
            if fp >= 1000.0:
                s -= 6.0
                c["penalties"].append("built structures on the tract — not raw land; demolition or a plan around them")
            c["confirm"].append("what the mapped structures are and whether they stay — the aerial and the roll's improvement value")
        else:
            c["facts"].append("no mapped building footprint within a parcel-sized circle of the centroid (Overture)")
    nda = _num(rec.get("geometry.net_developable_acres"))
    if nda is not None:
        ga = _num(rec.get("geometry.gross_acres")) or 0.0; share = _num(rec.get("geometry.net_share"))
        c["facts"].append(f"net developable {nda:,.1f} of {ga:,.1f} acres measured on the district's outline itself — {rec.get('geometry.taken') or 'nothing mapped'} taken out"
                          + (f"; in {int(rec.get('geometry.net_pieces') or 1)} pieces" if (rec.get("geometry.net_pieces") or 1) > 1 else "") + " (FEMA NFHL, USFWS NWI, 3DEP, HIFLD, RRC; not a survey)")
        if share is not None and share < 0.5:
            s -= 8.0
            c["penalties"].append(f"under half the outline is developable after the mapped constraints ({share:.0%})")
        pad = _num(rec.get("geometry.largest_pad_acres"))
        if pad is not None:
            c["facts"].append(f"largest buildable pad {pad:,.1f} acres ({rec.get('geometry.largest_pad_ft') or '—'}) inside the developable ground, {int(rec.get('geometry.pads') or 1)} pad{'s' if (rec.get('geometry.pads') or 1) != 1 else ''} of two acres or more — rectangles at any heading, not a graded site")
    esh = _num(rec.get("encumbrance.share"))
    if esh is not None:
        kinds = rec.get("encumbrance.kinds") or []
        c["facts"].append(f"encumbrance layer: {esh:.0%} of the outline under a mapped corridor, floodway, wetland or drainage strip" + (f" ({', '.join(kinds)})" if kinds else "") + " — typical widths on public layers; the instruments govern")
        for u in rec.get("encumbrance.unmatched") or []:
            c["confirm"].append(f"{u}: locate it on the survey or ask the title company — the map and the commitment disagree")
        if not rec.get("encumbrance.title_read"):
            c["confirm"].append("the title commitment's Schedule B against the mapped corridors — add the commitment to the data room and the layer reads it")
    cfrom = rec.get("change.from")
    if cfrom:
        on_ch = _num(rec.get("change.on_tract_acres")) or 0.0
        kinds = rec.get("change.kinds") or []
        cto = rec.get("change.to") or "the later photograph"
        if on_ch:
            c["facts"].append(f"change on the tract between NAIP {cfrom} and {cto}: {on_ch:,.1f} acres"
                              + (f" — {', '.join(kinds)}" if kinds else "")
                              + (" — a fragile count; read the photographs" if rec.get("change.fragile") else "")
                              + (" — the photographs are seasons apart, so a vegetation difference may be the season" if rec.get("change.season_mismatch") else ""))
            hard = _num(rec.get("change.hard_acres"))
            if hard:
                c["confirm"].append(f"what the {hard:,.1f} acres of new hard surface since {cfrom} are — a roof, paving or bare earth: the roll's improvement value, the aerial, a visit")
        else:
            c["facts"].append(f"no change on the tract at a tenth of an acre or more between NAIP {cfrom} and {cto} "
                              "— no clearing, no new roof or paving, no new pond the photographs show")
    ndocs = _num(rec.get("diligence.docs"))
    if ndocs:
        blocking = list(rec.get("diligence.blocking") or []); material = list(rec.get("diligence.material") or []); good = list(rec.get("diligence.good") or []); minor = list(rec.get("diligence.minor") or [])
        dkinds = ", ".join(rec.get("diligence.kinds") or [])
        c["facts"].append(f"data room: {int(ndocs)} document{'s' if ndocs != 1 else ''} read"
                          + (f" ({dkinds})" if dkinds else "")
                          + (f" — blocking: {'; '.join(blocking)}" if blocking else "") + (f" — material: {'; '.join(material)}" if material else "")
                          + (f" — in the buyer's favour: {'; '.join(good)}" if good else "") + (f" — noted: {'; '.join(minor)}" if minor else ""))
        if blocking:
            s -= min(24.0, 12.0 * len(blocking))
            c["penalties"].append("the data room holds a blocking finding: " + "; ".join(blocking))
        if material:
            s -= min(16.0, 4.0 * len(material))
            c["penalties"].append("material findings in the data room: " + "; ".join(material[:4]))
        for u in rec.get("diligence.unread") or []:
            c["confirm"].append(f"{u}: no text layer — OCR the scan so the room can read it")
    dw = rec.get("parcel.dwelling_suitability")
    if dw:
        c["facts"].append(f"SSURGO rates dwellings on slab '{dw}'" + (f" — {rec.get('parcel.dwelling_limitation')}" if rec.get("parcel.dwelling_limitation") else ""))
    city, etj, zc = rec.get("parcel.in_city"), rec.get("parcel.etj_of"), rec.get("parcel.zoning_class")
    # the two approvals that stand before any work on the ground about the Highland Lakes and over the Edwards Aquifer
    # (2026-12-30): told and asked, never scored, for the lots score and the cost model hold what they weigh
    first = [x for x in (lcra.read(rec), edwardsplan.read(rec, homes=target.get("use") == "residential")) if x]
    if city is not None:
        measured += 1
        if _named(city):
            zcode = rec.get("parcel.zoning_code")
            c["facts"].append(f"inside the city limits of {city}"
                              + (f", zoned {zcode} ({zc})" if zc and zcode else f", zoned {zc}" if zc else ""))
            if zc and zc not in ("industrial", "planned", "agricultural", "other"):
                s -= 15.0
                c["penalties"].append(f"zoned {zc} — a rezoning case before a plant")
            elif zc == "industrial":
                s += 8.0
            elif not zc:
                c["confirm"].append(f"{city}'s zoning for this parcel — the city's map (not on file here)")
        elif _named(etj):
            s += 4.0
            agent = lcra.septic(rec)
            c["facts"].append(f"unincorporated, inside {etj}'s ETJ — the city plats, "
                              + (f"septic permits come from {agent}" if agent else "the county permits septic")
                              + "; no zoning (TxDOT city limits, LGC 212.001)")
        else:
            s += 8.0
            c["facts"].append("unincorporated and outside every ETJ — "
                              + ("the county's rules, its own on data centers among them" if own
                                 else "the county's subdivision rules" if first else "county subdivision rules only")
                              + ", no zoning (TxDOT city limits, LGC 212.001)")
    for asked in first:
        for k, said in asked.items():
            c[k] += said
    pa, pk = rec.get("parcel.protected_area"), rec.get("parcel.protected_area_kind")
    if pa and pk in ("fee", "easement"):
        s -= 40.0
        c["facts"].append(f"{'inside' if pk == 'fee' else 'under'} {pa} ({pk}) — PAD-US")
        c["penalties"].append("public land or a conservation easement — not developable as private ground" if pk == "fee" else "conservation easement — the development right was sold")
    pm = _num(rec.get("parcel.pipeline_m"))
    if _num(rec.get("parcel.pipeline_checked_m")) is not None:
        measured += 1
        if pm is not None and pm <= 60:
            s -= 6.0
            pcom, pop = rec.get("parcel.pipeline_commodity"), rec.get("parcel.pipeline_operator") or "operator unknown"
            c["facts"].append("a " + (f"{pcom} " if pcom else "") + f"pipeline ({pop}) crosses within 60 m — an "
                              "easement on the plat (RRC)")
        elif pm is not None:
            c["facts"].append(f"nearest pipeline {_miles(pm)} (RRC)")
    em = _num(rec.get("parcel.env_site_m"))
    if _num(rec.get("parcel.env_checked_m")) is not None:
        measured += 1
        if em is not None and em <= 1000:
            s -= 8.0
            ekind, ename = rec.get("parcel.env_site_kind"), rec.get("parcel.env_site_name")
            c["facts"].append(f"{ekind or 'a listed'} site" + (f" {ename}" if ename else "")
                              + f" {em:,.0f} m from the centroid (TCEQ) — a Phase I question")
        else:
            c["facts"].append("no listed remediation, waste or contamination site within 1 km of the centroid (TCEQ)")
    if rec.get("parcel.critical_habitat"):
        s -= 10.0
        c["facts"].append(f"USFWS critical habitat: {rec['parcel.critical_habitat']} — ESA consultation")
    na = rec.get("parcel.nonattainment")
    if na and str(na).upper() != "NONE":
        s -= 4.0
        c["facts"].append(f"EPA nonattainment area: {na} — air permitting is stricter (offsets for major sources)")
    fg = rec.get("parcel.fuel_group")
    fhp = _num(rec.get("parcel.fuel_high_pct"))
    if fg and fg not in ("non-burnable",) and fhp is not None and fhp >= 25:
        c["facts"].append(f"{fg} fuels on a quarter or more of the window (LANDFIRE) — wildfire exposure")
    # what the State and the county ask of a data center by themselves (2026-12-30): the halt that has been announced,
    # and the rules of the counties known to have any. A county's halt costs more than a rezoning and a cap on what may
    # be built less; neither ends the site, and none is a likely go while its county's halt stands (verdict)
    if data_center:
        if own:
            s -= sum(25.0 if largeload.HALTED in p else 10.0 for p in own["penalties"])
            for k in ("facts", "penalties", "confirm"):
                c[k] += own[k]
        elif city is not None and not _named(city):
            c["confirm"].append(largeload.unknown(rec))
        c["confirm"].append(largeload.halt())
    c["confirm"].append("a survey for easements, a title commitment, a Phase I ESA and a wetland delineation — none is a public layer")
    c["score"] = clamp(s) if measured else None
    c["coverage"] = round(measured / 8.0, 2)          # flood, wetlands, slope, lithology, structures, jurisdiction, pipelines, environment
    return c


def transportation_readiness(rec: dict, target: dict) -> dict:
    """Interstate, highway, the exit, rail, airport, intermodal — miles and,
    where the drive-time pass ran, minutes."""
    c = _component("transportation")
    measured = 0; s = 0.0
    im, hm, xm = _num(rec.get("parcel.interstate_m")), _num(rec.get("parcel.highway_m")), _num(rec.get("parcel.interchange_m"))
    dmin = _num(rec.get("parcel.drive_exit_min"))
    if hm is None and im is None and xm is None:
        c["confirm"].append("no highway layer read here")
        return c
    measured += 1
    if xm is not None:
        s += 40.0 / (1.0 + (xm / MI) / 4.0)
        c["facts"].append(f"freeway exit {_miles(xm)}" + (f", {dmin:,.0f} min by road" if dmin is not None else "") + f" ({rec.get('parcel.interchange') or 'junction'}, OSM)")
    if im is not None:
        s += 15.0 / (1.0 + (im / MI) / 5.0)
        c["facts"].append(f"interstate {_miles(im)} (TxDOT)")
    elif hm is not None:
        s += 10.0 / (1.0 + (hm / MI) / 5.0)
        c["facts"].append(f"{rec.get('parcel.highway_name') or 'state highway'} {_miles(hm)} (TxDOT)")
    # facilities_bulk writes in_military on every parcel it reads ("NONE" when
    # the parcel is outside one), so its presence is the proof the pass ran.
    # Without that guard the rail fact below asserted "no active rail within
    # reach" over a parcel nobody had measured; with it, an absent distance is
    # a measured absence and says which circle came up empty.
    _fac_ran = rec.get("parcel.in_military") is not None
    rm = _num(rec.get("parcel.rail_m"))
    if rm is not None:
        measured += 1
        s += 20.0 / (1.0 + (rm / MI) / 2.0)
        rown = rec.get("parcel.rail_owner")
        c["facts"].append(f"{rec.get('parcel.rail_class') or 'rail'}" + (f" ({rown})" if rown else "")
                          + f" {_miles(rm)} (FRA)")
    elif _fac_ran:
        c["facts"].append(f"no active rail within {searched(RAIL_FAR_M)}")
    am = _num(rec.get("parcel.airport_m"))
    if am is not None:
        measured += 1
        s += 8.0 / (1.0 + (am / MI) / 15.0)
        c["facts"].append(f"{rec.get('parcel.airport_name') or 'public-use airport'} {_miles(am)}")
    elif _fac_ran:
        # the pass looked and found none; silence here read as "not checked"
        c["facts"].append(f"no public-use airport within {searched(AIRPORT_FAR_M)}")
    tm = _num(rec.get("parcel.intermodal_m")); ptm = _num(rec.get("parcel.port_m"))
    if tm is not None or ptm is not None:
        measured += 1
        if tm is not None:
            s += 10.0 / (1.0 + (tm / MI) / 20.0)
            tname = rec.get("parcel.intermodal")
            c["facts"].append("intermodal rail terminal" + (f" {tname}" if tname else "")
                              + f" {_miles(tm)} (NHS connectors)")
        if ptm is not None:
            s += 7.0 / (1.0 + (ptm / MI) / 30.0)
            c["facts"].append(f"port terminal {_miles(ptm)} (NHS connectors)")
    elif _num(rec.get("parcel.hospital_m")) is not None:      # the services pass ran and found no terminal in reach: a fact, not a gap
        c["facts"].append("no intermodal rail terminal or port terminal within 100 mi (NHS connectors)")
    else:
        c["confirm"].append("intermodal and port distance — the freight-terminal layer has not run here")
    road_m = _num(rec.get("parcel.nearest_road_m"))
    if road_m is not None and road_m > 800:
        s -= 8.0
        c["penalties"].append(f"nearest mapped public road is {road_m:,.0f} m from the centroid — legal access is a title question")
    if dmin is None:
        c["estimates"].append("miles are straight-line; the drive-time pass has not routed this county")
    c["confirm"].append("truck route restrictions, turning radii at the exit and any TxDOT access permit — the district engineer")
    c["score"] = clamp(s + 10.0) if measured else None
    c["coverage"] = round(measured / 4.0, 2)
    return c


def commercial_readiness(rec: dict, target: dict) -> dict:
    """Ownership, tenure, the roll's own signals, price against the band,
    growth and incentives — will this trade, and at what."""
    c = _component("commercial")
    measured = 0; s = 40.0
    tmin, tmax = _num(rec.get("ownership.tenure_min_years")), _num(rec.get("ownership.tenure_max_years"))
    ten = _num(rec.get("ownership.tenure_years"))
    if tmin is not None or tmax is not None:
        measured += 1
        basis = rec.get("ownership.tenure_basis") or "StratMap vintages"
        if tmin is not None:
            s += 12.0 if tmin >= 7 else 6.0
            tchk = rec.get("ownership.tenure_checked")
            # A FLOOR UNDER ONE YEAR (2026-12-15) read "held at least 0 years", which says nothing: the oldest roll
            # that names this owner is under a year back, and the line now says that much.
            fl = math.floor(tmin)                                          # a floor of 7.5 is "at least 7"
            c["facts"].append((f"held at least {fl:,d} year{'' if fl == 1 else 's'}" if fl >= 1
                               else "the rolls can show under a year of holding")
                              + f" — {basis} (StratMap rolls" + (f" {tchk}" if tchk else "") + ")")
            if tmin >= 7:
                c["estimates"].append("a long-held tract is more often for sale at a price than a recent purchase")
        elif tmax is not None:
            up = max(1, math.ceil(tmax))                                   # a ceiling of nought is still under 1 year
            c["facts"].append(f"held under {up:,d} year{'' if up == 1 else 's'} — {basis} (StratMap rolls)")
    elif ten is not None:
        measured += 1
        yrs = f"{ten:,.0f}"
        held = ("held under a year (roll)" if yrs in ("0", "-0")
                else f"held {yrs} year{'' if yrs == '1' else 's'} (roll)")
        if ten >= 15:
            s += 12.0
            c["facts"].append(held)
            c["estimates"].append("a long-held tract is more often for sale at a price than a recent purchase")
        else:
            c["facts"].append(held)
    if rec.get("parcel.roll_owner_changed") or rec.get("parcel.roll_new"):
        s -= 15.0
        rprev = rec.get("parcel.roll_prev")
        c["facts"].append("changed hands or new on the roll since the "
                          + (f"{rprev} vintage" if rprev else "earlier vintage") + " (StratMap)")
        c["penalties"].append("a recent buyer — an owner of months is rarely a seller")
    if rec.get("ownership.owner_is_entity"):
        s += 5.0
        c["facts"].append("owned by an entity (roll)")
    if rec.get("ownership.owner_out_of_state"):
        s += 3.0
        c["facts"].append("owner's mailing address is out of state (roll)")
    lv, ac = _num(rec.get("parcel.land_value")), _num(rec.get("parcel.gross_acres"))
    if lv and ac:
        measured += 1
        pa = lv / ac
        c["facts"].append(f"assessed land value ${lv:,.0f} — ${pa:,.0f}/acre (appraisal roll; not a price)")
        c["estimates"].append("Texas discloses no sale price: the assessed figure is the floor a seller will not go under, not a comparable")
    if rec.get("parcel.exemptions") is not None:
        asof = rec.get("parcel.taxroll_asof") or "the district's roll"
        if rec.get("parcel.tax_exempt"):
            c["facts"].append(f"totally exempt from property tax — a public, charitable or religious owner, or under the minimum taxable value ({asof})")
            c["confirm"].append("the owner is an exempt entity: whether it can sell, and by what process (a governing-body vote, a surplus-property procedure) — the owner")
        if rec.get("parcel.special_appraisal") == "open-space":
            agu, agm, rb = _num(rec.get("parcel.ag_use_value")), _num(rec.get("parcel.ag_market_value")), _num(rec.get("parcel.rollback_est"))
            c["facts"].append("under open-space (1-d-1) appraisal" + (f": taxed on ${agu:,.0f} productivity value against ${agm:,.0f} market" if agu is not None and agm is not None else "") + f" ({asof})")
            if rb is not None:
                c["estimates"].append(f"a change of use owes about ${rb:,.0f} in rollback taxes — three years' difference plus 5% a year interest (Tax Code 23.55), at today's values and rate; the district bills the actual three years")
            else:
                c["estimates"].append("a change of use owes three years' rollback taxes plus interest (Tax Code 23.55) — the district's figure once the values are known")
        if rec.get("parcel.homestead"):
            s -= 5.0
            c["facts"].append(f"a residence homestead exemption is on the account — the owner lives here ({asof})")
            c["penalties"].append("an occupied home sells as a home more often than as land")
    gs, pk = _num(rec.get("parcel.growth_score")), _num(rec.get("parcel.county_permits_per_1k"))
    if gs is not None:
        measured += 1
        s += 20.0 * gs / 100.0
        c["facts"].append(f"growth score {gs:,.0f}/100 (county growth, tract jobs)" + (f", {pk:,.1f} permitted units per 1,000 people (Census BPS)" if pk is not None else ""))
    n1, turn = _num(rec.get("parcel.roll_new_1mi")), _num(rec.get("parcel.roll_turnover_1mi_pct"))
    if n1 is not None:
        measured += 1
        s += 10.0 * min(1.0, n1 / 100.0)
        c["facts"].append(f"{n1:,.0f} account{'' if f'{n1:,.0f}' == '1' else 's'} new within a mile since the "
                          "earlier roll" + (f", {turn:g}% of neighbours changed hands" if turn is not None else "")
                          + " (StratMap vintages, not sales)")
    oz = rec.get("parcel.opportunity_zone")
    if oz and str(oz).upper() != "NONE":
        s += 6.0
        c["facts"].append(f"Opportunity Zone ({oz}) — capital-gains deferral for a qualified fund")
    c["confirm"].append("the owner's intent and a price — a call; comparable transactions from a licensed feed or the title company (the price card lifts with them)")
    c["confirm"].append("mortgage and lien position — the county clerk's records")
    c["score"] = clamp(s) if measured else None
    c["coverage"] = round(measured / 5.0, 2)
    return c


def land_fit(rec: dict, target: dict) -> dict:
    c = _component("land")
    ac = _num(rec.get("parcel.gross_acres"))
    lo, hi = target.get("acres") or (0.0, 1e9)
    if ac is None:
        return c
    c["coverage"] = 1.0
    c["facts"].append(f"{_acres(ac)} on the roll")
    if lo <= ac <= hi:
        c["score"] = 100.0
        c["estimates"].append(f"within the {lo:,.0f}–{hi:,.0f} acre target")
    elif ac < lo:
        c["score"] = clamp(100.0 * ac / lo)
        c["penalties"].append(f"{_acres(ac)} is under the {lo:,.0f}-acre floor — an assemblage")
        c["confirm"].append("adjoining owners and whether an assemblage is realistic — the roll's neighbours and a call")
    else:
        c["score"] = clamp(100.0 - 20.0 * math.log10(ac / hi + 1.0))
        c["estimates"].append(f"{_acres(ac)} is over the {hi:,.0f}-acre ceiling — a partial take or a larger plan")
    c["confirm"].append("shape efficiency and contiguous ownership — the parcel outline and the roll's neighbours (the engine reads centroids)")
    return c


def _fails(comps: dict, use: str) -> list[str]:
    """The findings that make a parcel LIKELY NO-GO on their own, whatever the weights."""
    fails = []
    dev = comps["development"]; power = comps["power"]; water = comps["water"]; land = comps["land"]
    for p in dev["penalties"]:
        if "floodway" in p or "floods" in p or "public land" in p or "conservation easement" in p:
            fails.append(p)
    if use in ("data_center", "industrial") and power["score"] is not None and power["score"] < 30:
        fails.append("power readiness under 30 for a load that needs transmission")
    if use in ("data_center",) and water["score"] is not None and water["score"] < 25:
        fails.append("water readiness under 25 against the target volume")
    if land["score"] is not None and land["score"] < 40:
        fails.append(land["penalties"][0] if land["penalties"] else "acreage far outside the target")
    return fails


# Hard issues that decide a deal but do not by themselves flip the verdict: named here so every
# view lists them FIRST, above the weighted components. A residential target gives power 8% of
# the score; a transmission gap or a missing water provider must not sink to the bottom of the
# page because its category weighs little. Matched on the engine's own penalty wording.
HARD_MARKERS = ("no utility water", "no new production permits", "district cap short", "moratorium",
                "legal access", "no transmission-class line", "no substation within", "of a data center's tract")


def decisive(comps: dict, use: str) -> list[dict]:
    """[{finding, component, kind}] — kind 'no-go' (the verdict's own triggers) or 'hard' (a named
    blocker the weights would otherwise bury); in a fixed order that does not follow the weights."""
    out, seen = [], set()
    for f in _fails(comps, use):
        comp = next((k for k in ("development", "land", "power", "water") if f in (comps[k].get("penalties") or [])), "land" if "acre" in f else ("power" if "power" in f else "water"))
        out.append({"finding": f, "component": comp, "kind": "no-go"}); seen.add(f)
    for k in ("water", "transportation", "development", "power", "commercial", "land"):
        for p in comps[k].get("penalties") or []:
            if p not in seen and any(m in p for m in HARD_MARKERS):
                out.append({"finding": p, "component": k, "kind": "hard"}); seen.add(p)
    return out


def verdict(comps: dict, use: str) -> tuple[str, list[str]]:
    reasons: list[str] = []
    fails = _fails(comps, use)
    if fails:
        return "LIKELY NO-GO", fails
    measured = [k for k, v in comps.items() if not k.startswith("_") and v["score"] is not None]
    overall = comps["_overall"]
    weak = [k for k in measured if comps[k]["score"] < 45 and k != "land"]
    halted = [p for p in comps["development"]["penalties"] if largeload.HALTED in p]
    if overall is not None and overall >= 70 and not weak and comps["_coverage"] >= 0.7 and not halted:
        reasons.append(f"readiness {overall:,.0f} with every measured component at 45 or better")
        return "LIKELY GO", reasons
    if overall is None:
        return "INVESTIGATE", ["too few components measured to say"] + halted
    reasons.append(f"readiness {overall:,.0f}" + (f"; weak: {', '.join(weak)}" if weak else "") + (f"; only {comps['_coverage']:.0%} of the inputs measured" if comps["_coverage"] < 0.7 else ""))
    return "INVESTIGATE", reasons + halted


def success_probability(comps: dict, use: str, model_path: str | None = None) -> dict:
    """The historical probability that a site with these readiness components
    advances to serious diligence — from the outcome model when one has been
    fitted on enough recorded outcomes, else an honest placeholder."""
    path = model_path or os.path.join(ROOT, "cad_local", ".outcomes_model.json")
    try:
        with open(path, encoding="utf-8") as fh:
            m = json.load(fh)
    except (OSError, json.JSONDecodeError):
        m = None
    if not m or m.get("n", 0) < m.get("min_n", 200) or use not in (m.get("uses") or {}):
        n = (m or {}).get("n", 0)
        return {"value": None, "note": f"not yet calibrated: {n} diligence outcome(s) recorded" + (" (200 needed)" if n < 200 else " for this use")}
    w = m["uses"][use]
    z = w.get("intercept", 0.0)
    for k, coef in (w.get("coef") or {}).items():
        v = comps.get(k, {}).get("score")
        if v is not None:
            z += coef * (v / 100.0)
    p = 1.0 / (1.0 + math.exp(-z))
    return {"value": round(p, 3), "note": f"fitted on {m['n']} recorded outcomes ({m.get('fitted')})"}


def readiness(rec: dict, target: dict | str | None = None) -> dict:
    """The whole answer for one parcel against one target."""
    if isinstance(target, str) or target is None:
        use = target or "data_center"
        target = dict(TARGETS[use], use=use)
    use = target.get("use") or "data_center"
    comps = {"power": power_readiness(rec, target), "water": water_readiness(rec, target),
             "development": development_readiness(rec, target), "transportation": transportation_readiness(rec, target),
             "commercial": commercial_readiness(rec, target), "land": land_fit(rec, target)}
    for c in comps.values():          # a name comes with its source's runs of spaces ("North-Central  - Trinity …")
        for k in ("facts", "estimates", "confirm", "penalties"):
            c[k] = [re.sub("  +", " ", line) for line in c[k]]
    w = WEIGHTS.get(use, WEIGHTS["industrial"])
    live = {k: v for k, v in comps.items() if v["score"] is not None}
    wsum = sum(w[k] for k in live)
    overall = round(sum(comps[k]["score"] * w[k] for k in live) / wsum, 1) if wsum else None
    coverage = round(sum(w[k] * comps[k]["coverage"] for k in comps), 2)
    scored: dict = dict(comps); scored["_overall"] = overall; scored["_coverage"] = coverage
    v, reasons = verdict(scored, use)
    # The combined lists follow the target's weights, so the first highlight a
    # search row or a memo shows is from the component that matters most to THIS
    # use: power leads a data-center read, development and the market lead a
    # residential one. Ties keep the components' own order (power, water, ...).
    order = sorted(comps, key=lambda k: -w.get(k, 0.0))
    facts = [f for k in order for f in comps[k]["facts"]]
    estimates = [f for k in order for f in comps[k]["estimates"]]
    confirm = [f for k in order for f in comps[k]["confirm"]]
    penalties = [f for k in order for f in comps[k]["penalties"]]
    return {"target": target, "readiness": overall, "verdict": v, "reasons": reasons, "coverage": coverage,
            "components": {k: {"score": c["score"], "coverage": c["coverage"]} for k, c in comps.items()},
            "detail": comps, "facts": facts, "estimates": estimates, "confirm": confirm, "penalties": penalties,
            "decisive": decisive(comps, use), "order": order,
            "success_probability": success_probability(comps, use), "weights": w,
            "note": "facts are public records with their source; estimates are Acre's reading against the target; confirm is what an engineer or the utility must answer — the engine promises neither power nor water"}


def readiness_text(r: dict) -> str:
    t = r["target"]
    # a target's load and need as it states them, and nothing of one it does not have, as the memo's head says them:
    # a land investment read "0 MW · 0 acre-ft/yr" (2026-12-19)
    load, need = float(t.get("load_mw") or 0), float(t.get("water_afy") or 0)
    figs = (f" · {load:,.10g} MW" if load > 0 else "") + (f" · {_afy(need)} acre-ft/yr" if need > 0 else "")
    out = [f"ACRE SITE READINESS: {r['readiness'] if r['readiness'] is not None else '—'}/100 — {r['verdict']}",
           f"target: {t.get('label') or t.get('use')}{figs} · {t['acres'][0]:,.0f}–{t['acres'][1]:,.0f} acres",
           "why: " + "; ".join(r["reasons"])]
    for k, c in r["detail"].items():
        sc = c["score"]
        out.append(f"\n{k.upper()}: {'—' if sc is None else round(sc)}/100"
                   + (f"  (inputs measured {c['coverage']:.0%})" if c["coverage"] else "  (unmeasured)"))
        for f in c["facts"]:
            out.append(f"  fact      {f}")
        for f in c["estimates"]:
            out.append(f"  estimate  {f}")
        for f in c["confirm"]:
            out.append(f"  confirm   {f}")
    sp = r["success_probability"]
    out.append(f"\nsuccess probability: {sp['value'] if sp['value'] is not None else '—'} ({sp['note']})")
    return "\n".join(out)


DEMO = {"parcel.gross_acres": 423.0, "parcel.grid_hv_m": 1100.0, "parcel.grid_hv_kv": 345.0, "parcel.substation_m": 2900.0,
        "parcel.substation_name": "Salado", "parcel.ercot_queue_ia_mw": 2450.0, "parcel.ercot_queue_mw": 6100.0, "parcel.ercot_queue_asof": "2026-08",
        "parcel.plant_checked_m": 25000.0, "parcel.plant_m": 9000.0, "parcel.plant_name": "Temple", "parcel.plant_tech": "gas", "parcel.plant_mw": 1020.0,
        "parcel.electric_utility": "Oncor Electric Delivery", "parcel.electric_utility_type": "investor-owned",
        "parcel.major_aquifer": "Trinity", "parcel.gcd": "Clearwater UWCD", "parcel.area_supply_well_count": 14.0, "parcel.area_well_median_depth_ft": 620.0,
        "parcel.water_ccn": "Bell County WCID 1", "parcel.water_right_m": 4200.0, "parcel.stream_kind": "intermittent", "parcel.stream_m": 1400.0,
        "parcel.sfha_fraction": 0.04, "parcel.floodway_fraction": 0.0, "parcel.flood_zones_checked": True, "parcel.wetland_checked_m": 1000.0, "parcel.wetlands_500m": 0,
        "parcel.dem_slope_pct": 1.6, "parcel.relief_m": 14.0, "parcel.dem_res_m": 10.0, "parcel.lithology_class": "limestone", "parcel.in_city": "NONE", "parcel.etj_of": "Temple",
        "parcel.pipeline_checked_m": 25000.0, "parcel.pipeline_m": 3200.0, "parcel.env_checked_m": 10000.0, "parcel.interstate_m": 2100.0, "parcel.highway_m": 900.0,
        "parcel.highway_name": "IH 35", "parcel.interchange_m": 2600.0, "parcel.interchange": "exit 299", "parcel.drive_exit_min": 5.0, "parcel.rail_m": 1800.0,
        "parcel.rail_class": "main line", "parcel.rail_owner": "BNSF", "parcel.airport_m": 21000.0, "parcel.airport_name": "Draughon-Miller Central Texas Regional",
        "parcel.nearest_road_m": 40.0, "ownership.tenure_years": 22.0, "ownership.owner_is_entity": False, "parcel.land_value": 1650000.0,
        "parcel.growth_score": 61.0, "parcel.county_permits_per_1k": 9.4, "parcel.roll_new_1mi": 38.0, "parcel.roll_turnover_1mi_pct": 6.1, "parcel.roll_prev": "2024-02"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--apn"); ap.add_argument("--use", default="data_center", choices=list(TARGETS))
    ap.add_argument("--load-mw", type=float); ap.add_argument("--water-afy", type=float); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    target = dict(TARGETS[a.use], use=a.use)
    if a.load_mw is not None:
        target["load_mw"] = a.load_mw
    if a.water_afy is not None:
        target["water_afy"] = a.water_afy
    rec = DEMO
    if a.county and a.apn:
        import cadio
        rec = next((r for k, r in cadio.iter_records(os.path.join(ROOT, "cad_local", f"{a.county}.json")) if k == a.apn), None)
        if not isinstance(rec, dict):
            raise SystemExit(f"{a.county} {a.apn}: not on the roll")
    r = readiness(dict(rec), target)
    print(json.dumps(r, indent=1) if a.json else readiness_text(r))


if __name__ == "__main__":
    main()

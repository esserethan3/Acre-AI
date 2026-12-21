#!/usr/bin/env python3
"""
district_table — every groundwater authority in Texas, what its rules say
here, and what is still to be read:

    python3 platform/bulk/district_table.py     # writes platform/docs/groundwater-districts.md

Joins TWDB's own district directory (data/water/gcd_directory.json, built by
build_gcd_directory.py) to the rules this platform has actually read
(data/water/district_rules.yaml). Every authority gets a row: the counties its
mapped boundary covers, where its rules live, and which of the seven rule
topics the water read wants are held versus still open.

The seven topics are the ones a volume question turns on — a production
limit, a spacing or tract-size requirement, the threshold above which a well
needs a permit, a drought curtailment or moratorium, what moving water out of
the district costs, whether the district's management zones differ, and when
the rules were adopted or last amended.

A blank topic means nobody here has read that rule. It does not mean the
district has no such rule, and a district with no numeric production cap in
its rules is recorded as NO_CAP — read as "the rules set no per-acre ceiling",
never as "production is unlimited". Nothing in this table is a permit: a
district's board decides every operating permit, and a rule ceiling is not an
approved pumping entitlement.
"""
from __future__ import annotations
import json
import os
import sys
from collections import Counter
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
try:
    import yaml
except ImportError:
    raise SystemExit("PyYAML missing — pip install PyYAML")

DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")
RULES = os.path.join(ROOT, "data", "water", "district_rules.yaml")
DOCS = os.path.join(ROOT, "data", "water", "district_rule_docs.json")
PASSAGES = os.path.join(ROOT, "data", "water", "district_rule_passages.json")
DEST = os.path.join(ROOT, "platform", "docs", "groundwater-districts.md")

# topic → the rule fields that would carry it.
#
# THE PRODUCTION-LIMIT LIST IS CURATED, NOT PATTERN-MATCHED, and it has to be.
# Field names drifted as districts were encoded: an entry may hold its finding
# under by_use (Uvalde), by_aquifer (Upper Trinity),
# production_limit_by_aquifer_afy_per_acre (Central Texas, Medina) or
# production_limit_by_use_afy_per_acre (Wintergarden) instead of the scalar.
# Only three names were listed here, so the three PARTIAL districts — which hold
# the most detailed per-use and per-aquifer allocations in the corpus — were
# published as holding NO production-limit finding at all.
#
# why_no_scalar earns its place because it exists ONLY where a production-limit
# reading was made and deliberately refused a single number.
#
# Matching on "production_limit" in the name instead would be worse than the
# bug: two fields are named like limits and assert the absence of one.
# Permian Basin's an_interference_standard_is_not_a_production_limit says the
# 15% drawdown figure "is a test a spacing exception must pass, not a ceiling on
# production", and Presidio's aquifer_based_production_limits_reserved describes
# a power the district RESERVED rather than one it set. Either would credit a
# limit precisely where the entry denies one, and Irion's spacing_by_aquifer is
# a spacing rule wearing a similar name.
PRODUCTION_LIMIT_FIELDS = ("production_limit_afy_per_acre", "by_aquifer_afy_per_acre",
                           "production_limit_by_aquifer_afy_per_acre",
                           "production_limit_by_use_afy_per_acre",
                           "by_aquifer", "by_use", "formula", "why_no_scalar")
# A PERMIT THRESHOLD READ AND FOUND TO BE NO VOLUME AT ALL IS STILL READ. Kenedy
# County, Mesa and Bluebonnet exempt a well by what its water is for and state no
# gallons a day, so their exempt_gpd is null, and on exempt_gpd alone the table
# showed the topic open: "a rule nobody here has read", of rules read line by
# line. The field that says so in words counts as the topic held. The Edwards
# Aquifer Authority's null stays open, as it should: its exempt_note says its
# exemptions were not read.
PERMIT_THRESHOLD_FIELDS = ("exempt_gpd", "the_exemptions_are_use_based_with_no_volume_threshold")
# SPACING READ AND HELD UNDER A NAME OF ITS OWN IS STILL READ (2026-12-14). On `spacing` and `min_tract_acres` alone
# the table showed the topic open for six districts whose spacing rules were read line by line, each held under the
# name that says what kind of rule it is: Blanco-Pedernales' table by projected pumping, Terrell County's bands by
# casing size, Irion County's by aquifer, Presidio County's printed examples, Santa Rita's 660 feet from a property
# line, and Comal Trinity's chapter of spacing rules. The fields are named one by one. A match on "spacing" or
# "setback" in a name would be worse than the fault: spacing_exception is a way out of a rule and not the rule, and
# Calhoun County's and Refugio's a_setback_rate_is_not_a_per_acre_rate is about production.
SPACING_FIELDS = ("spacing", "min_tract_acres", "spacing_by_projected_pumping", "spacing_by_casing_size",
                  "spacing_by_aquifer", "spacing_examples_as_printed", "property_line_setback_ft",
                  "spacing_is_the_binding_instrument")
# The same for export: Middle Trinity's entry says in export_needs_no_separate_permit that moving water out needs no
# permit of its own, and Irion County's holds its adopted fee and what the rule says in export_note. Both were read.
EXPORT_FIELDS = ("export", "export_note", "export_needs_no_separate_permit")
TOPICS = (("production limit", PRODUCTION_LIMIT_FIELDS),
          ("spacing / tract size", SPACING_FIELDS),
          ("permit threshold", PERMIT_THRESHOLD_FIELDS),
          ("curtailment / moratorium", ("moratorium", "curtailment")),
          ("export", EXPORT_FIELDS),
          ("management zones", ("management_zones",)),
          ("adopted / amended", ("as_of",)))
STATUS_ORDER = ("VERIFIED", "PARTIAL", "NO_CAP", "REPORTED", "SOURCE_INCOMPLETE", "NOT_RESEARCHED")
# what has to happen next for a district in each state
NEXT = {"VERIFIED": "read the remaining topics", "PARTIAL": "extract the figure from the rules table",
        # overridden below where the entry says why no single figure is true
        "PARTIAL_NO_SINGLE_FIGURE": ("read and held by use class or aquifer — no single per-acre figure is true "
                                     "here; see why_no_scalar for what is missing or conditional"),
        "NO_CAP": "read the remaining topics", "REPORTED": "read the district's own rule text",
        "SOURCE_INCOMPLETE": "locate the remaining parts of the district's rules",
        "NOT_RESEARCHED": "locate and read the district's rules"}


def blocked_on(name: str, docs: dict, passages: dict) -> str:
    """Why an unread district is unread, in the words of what actually happened.

    Every NOT_RESEARCHED row used to say "locate and read the district's rules",
    which is wrong for most of them and actively misleading for two. Red River
    and Red Sands publish their rules as scans with no text layer: the document
    is downloaded and sitting on disk, and telling someone to go and locate it
    would send them after a file already in front of them. A district TWDB
    lists no website for needs a different route entirely, and one whose server
    refuses the request needs neither.

    LOCATED IS NOT DOWNLOADED, and conflating them sends someone after the wrong
    thing. Southern Trinity GCD's permits page links its adopted rules plainly,
    and that URL answers HTTP 404 from the district's own server: the link is
    dead at source. Saying "downloaded but unreadable — a scan" of it would be
    false twice over, and "needs OCR" is advice about a file nobody has. The
    fetcher records "downloaded" as the verdict alongside "download" as the note,
    because the note reads the same shape either way ("already on disk", a byte
    count, or an HTTP status) and so cannot be tested as one. This branch tests
    the verdict, so a document that DID arrive and yielded no pages is never
    described as a dead link.

    The five states, in the order they are decided:
      - the document is named but never arrived  (the link is dead at source)
      - the document is held but cannot be read  (OCR, or ask the district)
      - TWDB lists no website                    (TCEQ contact list)
      - the site did not answer                  (blocked at source, with code)
      - the site answered and linked no rules    (look by hand)
    """
    doc = docs.get(name) or {}
    named = [d for d in (doc.get("documents") or []) if d.get("names_itself_rules")]
    if named:
        rec = passages.get(name) or {}
        if not rec.get("pages"):
            failed = (rec.get("download") or "").strip()
            if rec.get("downloaded") is False and failed:
                return ("the district links its rules and the link is dead at its own server — "
                        f"{failed[:60]}; needs the current URL from the district")
            why = (rec.get("about_groundwater_why") or rec.get("note") or "").strip()
            if "no text layer" in why or not rec.get("text_chars"):
                return "the rules are downloaded but unreadable — a scan with no text layer; needs OCR or the district"
            return f"the document is held but was not usable: {why[:80]}"
        return "read the document already located"
    if not doc:
        return NEXT["NOT_RESEARCHED"]
    if not doc.get("website"):
        return "TWDB lists no website — route is the TCEQ contact list"
    if not doc.get("reachable"):
        return f"blocked at source: {(doc.get('reason') or 'the site did not answer')[:70]}"
    return "site answers but links no rules document — needs a look by hand"


# A FIELD THAT SAYS IT WAS NOT READ HOLDS NOTHING (2026-12-15). Eighteen entries carried `export: "not read in this
# pass"` and three the same under exempt_gpd, written when a first reading stopped short of the topic. Any value at
# all counted as held, so the table credited export to eighteen districts and a permit threshold to three whose
# entries say in terms that nobody read them: the opposite of what a blank means on this page. A value that opens
# with "not read" is no finding. One that states a rule and says a part of it was not read ("a groundwater
# exportation permit is required; the fee terms were not read here") still is: the rule is held, and the entry
# says what is missing.
NOT_READ = "not read"


def says_not_read(value) -> bool:
    """Whether a field's value is only a note that the topic was not read."""
    return isinstance(value, str) and value.strip().lower().startswith(NOT_READ)


def _held(rule: dict, fields: tuple) -> bool:
    return any(rule.get(f) not in (None, "", [], {}) and not says_not_read(rule.get(f)) for f in fields)


# READ, AND THE RULES HAVE NONE, IS A THIRD STATE (2026-12-15). A topic was held or it was open, and open was said
# to mean "a rule nobody here has read". Two readings had nowhere to go. NO_CAP means the rules were read and set no
# per-acre cap, and all 39 such districts showed the production-limit topic open: the one question each of those
# readings answered. And a rulebook read in full that draws no management zone showed that topic open for good.
# Neither is held, either: crediting a NO_CAP district with "production limit" would put a limit on the page where
# the entry denies one (Permian Basin's and Irion County's limit-shaped fields, above). So each is said in words of
# its own, and counted in a column of its own.
NONE_WORDS = {"production limit": "no per-acre cap (read)", "management zones": "no management zones drawn (read)",
              "export": "no export rule (read)", "adopted / amended": "no date in the rules (read)"}
NO_ZONES = "none is drawn in the rules"
# THE OILFIELD BLOCK'S ANSWER ON EXPORT IS A READING TOO (2026-12-15). Fifteen of the eighteen entries whose export
# field says "not read in this pass" carry an oilfield block, read later, that answers whether moving water out of
# the district needs a permit, with its rule. Four entries with no export field at all have one too. Reading the
# base fields alone would show export open for districts whose export rule is held a few lines down. So the
# block's answer holds the topic. Where it is SILENT, the rules were read and say nothing of export, and the topic
# is read with none, unless a base field holds a finding of its own.
EXPORT_ANSWER = "export_permit_required"
SILENT = "SILENT"
# And an entry can say so itself. Sandy Land UWCD's rules have no rule on export, by the block and by a reading of
# the whole text, and its export field opens with these words: read with none, as "none is drawn in the rules"
# is for management zones. A block that answers with a rule still holds the topic.
NO_EXPORT = "the rules have no rule on it"


def block_export(rule: dict):
    """What an entry's oilfield block answers on export (YES, NO, CONDITIONAL, WITHIN_PERMIT, PROHIBITED or
    SILENT), or None where the entry has no block or its block does not answer."""
    block = rule.get("oilfield")
    answer = block.get(EXPORT_ANSWER) if isinstance(block, dict) else None
    return answer.get("value") if isinstance(answer, dict) else None


def none_of(rule: dict, status: str) -> list:
    """The topics an entry's rules were read for and have none of, in the table's order: the production limit of a
    NO_CAP entry, management zones where the entry opens its account of them with "none is drawn in the rules", and
    export where the oilfield block found the rules silent and no base field holds a finding, or where the export
    field itself opens with "the rules have no rule on it", and the date where the entry says in `undated` that the
    rules read carry none and holds no `as_of`."""
    none = set()
    if status == "NO_CAP":
        none.add("production limit")
    if str(rule.get("management_zones") or "").lstrip().startswith(NO_ZONES):
        none.add("management zones")
    answer = block_export(rule)
    says_none = str(rule.get("export") or "").lstrip().startswith(NO_EXPORT)
    if (answer == SILENT and not _held(rule, EXPORT_FIELDS)) or (answer in (None, SILENT) and says_none):
        none.add("export")
    # a rulebook read in full that carries no date anywhere, which its entry says in `undated`: the date is read and
    # absent, where it showed open for good (Llano Estacado UWCD's, 2026-12-19)
    if str(rule.get("undated") or "").strip() and not rule.get("as_of"):
        none.add("adopted / amended")
    return [t for t, _ in TOPICS if t in none]


def topics_of(rule: dict, status: str) -> dict:
    """{topic: whether the entry holds a finding of it}. A topic read and found absent (none_of) is not held. An
    answer of the oilfield block on export, other than SILENT, holds that topic whatever the base field says."""
    none = none_of(rule, status)
    held = {t: _held(rule, f) and t not in none for t, f in TOPICS}
    held["export"] = held["export"] or block_export(rule) not in (None, SILENT)
    return held


def next_for(topics: dict, none: list, undated: bool = False) -> str:
    """The next step for an authority whose rules are read: the topics its entry neither holds nor says the rules
    lack, by name, or that none is left. Every such row used to say "read the remaining topics", the rows with
    nothing left among them, and none said which."""
    left = [t for t, held in topics.items() if not held and t not in none]
    if not left:
        if undated:
            return ("every topic is read, but the rules carry no date anywhere: ask the District when they were "
                    "adopted or last amended")
        return "every topic is read — look at the rules page again at the next sweep"
    return f"read the remaining topic{'s' if len(left) > 1 else ''}, or say the rules have none: " + ", ".join(left)


def rows() -> tuple[list[dict], dict]:
    with open(DIRECTORY, encoding="utf-8") as fh:
        d = json.load(fh)
    rules = (yaml.safe_load(open(RULES, encoding="utf-8")) or {}).get("districts") or {}
    docs, passages = {}, {}
    if os.path.exists(DOCS):
        with open(DOCS, encoding="utf-8") as fh:
            docs = json.load(fh).get("districts") or {}
    if os.path.exists(PASSAGES):
        with open(PASSAGES, encoding="utf-8") as fh:
            passages = (json.load(fh).get("districts") or {})
    out = []
    for x in d["districts"]:
        r = rules.get(x["rules_key"]) or {}
        ov = x["overlay"] or {}
        topics, none = topics_of(r, x["rules_status"]), none_of(r, x["rules_status"])
        out.append({"name": x["name"], "kind": x["kind"], "short": ov.get("short_name") or x["name"],
                    "counties": ov.get("counties") or [], "square_miles": ov.get("square_miles"),
                    "website": x["website"], "contact_list": x["contact_list"],
                    "enabling_act": ov.get("enabling_act") or "", "established": (ov.get("established") or "")[:10],
                    "plans": x["management_plans"], "status": x["rules_status"], "rules_key": x["rules_key"],
                    "source_url": r.get("source_url", ""), "source_title": r.get("source_title", ""),
                    "as_of": r.get("as_of", ""),
                    "topics": topics, "none": none,
                    # A generic next step can be a small untruth. "Extract the
                    # figure from the rules table" is right for a district whose
                    # cap sits in a table, and wrong for Guadalupe, whose Wilcox
                    # figure has no stated denominator and whose Carrizo cap the
                    # Board sets outside the rules. Where the encoded entry says
                    # what is actually missing, the entry wins.
                    # And where the entry states WHY no single figure is true,
                    # "extract the figure from the rules table" is wrong in the
                    # same way: there is no figure in a table to extract. Uvalde
                    # caps by three denominators and Upper Trinity by a formula
                    # on aquifer thickness.
                    "next": (blocked_on(x["name"], docs, passages)
                             if x["rules_status"] == "NOT_RESEARCHED"
                             else (r.get("next_step")
                                   or (NEXT["PARTIAL_NO_SINGLE_FIGURE"]
                                       if x["rules_status"] == "PARTIAL" and r.get("why_no_scalar")
                                       else next_for(topics, none, "adopted / amended" in none)
                                       if x["rules_status"] in ("VERIFIED", "NO_CAP")
                                       else NEXT.get(x["rules_status"], ""))))})
    out.sort(key=lambda r: (STATUS_ORDER.index(r["status"]) if r["status"] in STATUS_ORDER else 9, r["name"]))
    return out, d["meta"]


def render(rs: list[dict], meta: dict) -> str:
    by_status = Counter(r["status"] for r in rs)
    by_topic = {t: sum(1 for r in rs if r["topics"][t]) for t, _ in TOPICS}
    by_none = {t: sum(1 for r in rs if t in r["none"]) for t, _ in TOPICS}
    n = len(rs)
    gcds = sum(1 for r in rs if r["kind"] == "groundwater conservation district")
    counties_covered = len({c for r in rs for c in r["counties"]})
    no_site = [r for r in rs if not r["website"]]
    L = []
    A = L.append
    A("# Groundwater districts: what the rules say here, and what is still to be read")
    A("")
    A(f"Generated by `platform/bulk/district_table.py` on {date.today().isoformat()} from "
      "`data/water/gcd_directory.json` (TWDB's own district pages) and `data/water/district_rules.yaml` "
      "(the rules read here). Do not edit by hand.")
    A("")
    A("## The count, corrected")
    A("")
    A(f"Texas has **{n} groundwater authorities** with a mapped boundary in `data/overlays/gcd.geojson`: "
      f"**{gcds} groundwater conservation districts** and **{n - gcds}** that are not — "
      + ", ".join(f"the {r['name']}" for r in rs if r["kind"] != "groundwater conservation district") + ". "
      "The overlay labels all of its features `SITETYPE=GCD`, which is why an earlier count of "
      f"\"{n} groundwater conservation districts\" was wrong; TWDB's own pages separate the three under an "
      "\"Other Districts\" heading and this table follows TWDB.")
    A("")
    A(f"Between them their mapped boundaries cover **{counties_covered} of the 254 counties**. The rest of Texas "
      "has no groundwater district, and a parcel there is not governed by any of these rules — that is a real "
      "answer, not missing data.")
    A("")
    A("## Where the reading stands")
    A("")
    # Three counts that are routinely confused, so all three are stated and
    # the arithmetic tying them together is shown. ENCODED is how many
    # authorities have an entry in district_rules.yaml at all; RULES HELD is
    # how many of those entries actually answer the production question;
    # VERIFIED is how many had their own rule text read. A SOURCE_INCOMPLETE
    # entry is encoded but NOT held: part of its rule set was located and read,
    # and that part cannot say what the district's production limit is.
    _encoded = n - by_status.get("NOT_RESEARCHED", 0)
    _incomplete = by_status.get("SOURCE_INCOMPLETE", 0)
    _held = _encoded - _incomplete
    A(f"**{_encoded} of {n} authorities are encoded** — they have an entry in "
      f"`data/water/district_rules.yaml`. Of those, **{_held} count as rules held**: "
      f"the entry answers whether the district sets a per-acre production limit. "
      + (f"The remaining {_incomplete} "
         + ("is" if _incomplete == 1 else "are")
         + " SOURCE_INCOMPLETE — encoded, read, and still unable to "
           "answer that question, which is not the same as having no limit. "
         if _incomplete else
         "No entry currently sits in SOURCE_INCOMPLETE, the status for an authority whose "
         "rule set was partly located and read and whose located part still cannot say "
         "whether a production limit exists; that status is not the same as having no limit, "
         "and an entry can return to it. ")
      + f"**{by_status.get('VERIFIED', 0)} are VERIFIED**, meaning the district's own rule text was "
      f"read here and the value is quoted with its rule number; the others rest on a "
      f"secondary source, a limit the rules state without one per-acre figure, or a reading "
      f"that found no cap. "
      f"{_held} held + {by_status.get('NOT_RESEARCHED', 0)} not researched + {_incomplete} "
      f"incomplete = {n}.")
    A("")
    A("| Rules status | Authorities | What it means |")
    A("|---|---|---|")
    meanings = {"VERIFIED": "the district's own rule text was read and the value is quoted with its rule",
                # Not "a figure in a table nobody extracted" — that was true of no
                # district still in this status. Uvalde caps by use class on three
                # different denominators, Upper Trinity by a formula on aquifer
                # thickness, and Guadalupe quotes a half acre-foot whose denominator
                # the rules never state. The finding is held; the single number is
                # what does not exist, and each entry says why in why_no_scalar.
                "PARTIAL": "the rules were read and a per-acre limit was found, but no single per-acre "
                           "figure is true for the district — it varies by use class or aquifer, or the "
                           "source states no denominator; each entry says which",
                "NO_CAP": "the rules were read and set no per-acre production cap — **not** \"production is unlimited\"",
                "REPORTED": "a secondary source or the district's summary states it; the rule text has not been read here",
                "SOURCE_INCOMPLETE": "what was located is only part of the rule set — read, but it cannot "
                                     "answer the production question, and that is not the same as no cap",
                "NOT_RESEARCHED": "nobody here has read this district's rules"}
    for s in STATUS_ORDER:
        A(f"| {s} | {by_status.get(s, 0)} | {meanings[s]} |")
    A("")
    A("Topic coverage across all " + str(n) + " authorities — a blank is a rule nobody here has read, never a rule "
      "the district does not have. Where the rules were read and have none, the last column counts it: a district "
      "whose rules set no per-acre cap, draw no management zone, or say nothing of export.")
    A("")
    A("| Rule topic | Held | Open | Read, and the rules have none |")
    A("|---|---:|---:|---:|")
    for t, _ in TOPICS:
        A(f"| {t} | {by_topic[t]} | {n - by_topic[t] - by_none[t]} | {by_none[t]} |")
    A("")
    A("## The backlog, by authority")
    A("")
    A("`Counties` is the set of counties the authority's own mapped boundary covers by polygon intersection, a county "
      "counted where the overlap is at least 0.5% of the authority's area, or 5 km² where its enabling law or TCEQ's own "
      "county count leaves room for the county (gcd_counties.json) — a boundary fact, not a statement about where its "
      "rules apply. `Topics` lists the rule topics held.")
    A("")
    A("| Authority | Counties | Rules status | Topics held | Source read | Next step | Where to read |")
    A("|---|---:|---|---|---|---|---|")
    for r in rs:
        held = ", ".join([t for t, _ in TOPICS if r["topics"][t]] + [NONE_WORDS[t] for t in r["none"]]) or "—"
        src = f"[{r['source_title'][:60]}]({r['source_url']})" if r["source_url"] else "—"
        where = f"[district site]({r['website']})" if r["website"] else f"[TCEQ contact list]({r['contact_list']})"
        A(f"| {r['name']} | {len(r['counties'])} | {r['status']} | {held} | {src} | "
          f"{r['next']} | {where} |")
    A("")
    if no_site:
        A("## Authorities with no website on TWDB's page")
        A("")
        A(f"{len(no_site)} of {n}. For these the rules cannot be reached from a district site, so the route is the "
          "TCEQ groundwater-district contact list TWDB links, and failing that a written request to the district — "
          "prepared for review, not sent.")
        A("")
        for r in no_site:
            A(f"- **{r['name']}** — {', '.join(r['counties']) or 'no mapped counties'}; "
              f"enabling act {r['enabling_act'] or 'unstated'}; [contact list]({r['contact_list']})")
        A("")
    A("## What a row does not say")
    A("")
    A("- A blank topic is unread, not absent. `NO_CAP` means the rules set no per-acre ceiling; production still "
      "needs a permit and the board still sets the amount. A `NO_CAP` row says \"no per-acre cap (read)\" among its "
      "topics and is never credited with a production limit.")
    A("- A topic the rules do not have is closed once the entry says so, and is listed as read. \"No management "
      "zones drawn (read)\" is a reading of the whole rulebook, not a blank.")
    A("- A note that a topic was not read holds nothing: a field that opens with \"not read\" leaves its topic "
      "blank. An export rule read for an entry's oilfield block counts as read, though the entry's own export field "
      "may still carry such a note from a first pass.")
    A("- A rule ceiling is not an approved pumping entitlement. No number here has been granted to anyone.")
    A("- A management plan is not a district's rules. TWDB's directory links plans; the rules live on the "
      "district's own site and are what this table counts as read.")
    A("- The counties column comes from mapped boundaries. Where two published boundaries disagree along a county "
      "line, the sliver is excluded from the count rather than treated as coverage.")
    A("")
    return "\n".join(L) + "\n"


def main() -> int:
    rs, meta = rows()
    text = render(rs, meta)
    with open(DEST, "w", encoding="utf-8") as fh:
        fh.write(text)
    by = Counter(r["status"] for r in rs)
    print(f"→ {DEST}: {len(rs)} authorities, " + ", ".join(f"{by.get(s, 0)} {s}" for s in STATUS_ORDER))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

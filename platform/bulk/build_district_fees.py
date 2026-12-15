#!/usr/bin/env python3
"""What each groundwater district's own rules say about PRODUCTION AND EXPORT
FEES — and, just as often, that the rules do not say the amount
→ data/water/district_fees.json.

Why this store is a classification and not a price list. Reading a dollar
figure out of a rulebook is the easiest way to publish a fee that does not
exist. Texas groundwater districts write about fees in three quite different
ways, and the three look nearly identical to a text search:

  ADOPTED_IN_RULES        the rules state the rate. Cow Creek GCD, Rule 4.4.B
                          "Amount of Production Fees": agricultural $1 per
                          acre-foot per year, all other purposes $10 per
                          acre-foot per year, for wells equipped above
                          17.36 gpm.
  CEILING_ONLY            the rules state only a maximum, and the rate is set
                          elsewhere. Brewster County GCD: fees "shall be
                          calculated and assessed by resolution and order based
                          on the District's adoption of a budget", and "shall
                          not exceed $1 per acre-foot ... and ... $10 per
                          acre-foot annually". The $1 and $10 are the CEILING,
                          not the fee. Kinney County GCD's ceiling is stated
                          "Pursuant to the District Act" — its own enabling
                          legislation, not the general Water Code. Mid-East
                          Texas GCD's ceiling is different again, $0.25 per
                          acre-foot for irrigation and $0.17 per thousand
                          gallons for anything else — a different number AND a
                          different unit for the two use classes.
  DISCRETIONARY_RATE_IN_RULES
                          the rules print the figure and say the district MAY
                          assess it. Lipan-Kickapoo Rule 16.5(b): "fees of one
                          dollar ($1.00) per acre foot for water used in
                          agriculture, and seventeen cents ($0.17) per thousand
                          (1,000) gallons for all other uses, may be assessed
                          by the District". An authorisation at a figure is not
                          a statement that the figure is in force, and reading
                          it as one would publish a fee nobody has adopted.
  FEE_ADDRESSED_NO_AMOUNT the rules provide for a fee and name no figure at
                          all; the Board sets it by order or schedule.
  NOT_ADDRESSED           the rules do not provide for a production fee.

AND WHICH FEE IT IS. A production fee and an export fee are different fees, and
the same rulebook can state one and leave the other to a board order. Bee and
McMullen state a rate that a text search reads as settled — "Each quarterly
report shall be accompanied by a fee payment equal to two and one-half cents
($0.025) per thousand (1000) gallons ACTUALLY TRANSPORTED during that quarter".
That is the price of moving water out of the district, and it says nothing
about the price of producing it. Every figure therefore carries charged_on:
PRODUCTION_OR_WITHDRAWAL, EXPORT_OR_TRANSPORT, BOTH_APPEAR or
NOT_CLEAR_FROM_THE_WORDING, read from the whole passage rather than the words
leading in — the basis is often named a sentence away from the figure, and
widening the lead window is what produced the Rusk defect described below.

Three of those first four examples state a ceiling, one states a rate, and a
regex for "$N per acre-foot" cannot tell them apart. So the classification is
made from the LANGUAGE AROUND the figure — "shall not exceed", "may not
exceed", "Limit on" against "Amount of ... Fees", "the fee is", "shall be" —
every classification keeps the passage it was made from, and the ADOPTED
findings were each read by hand before this store was written.

WHAT THIS STORE IS NOT. For everything that is not ADOPTED_IN_RULES, THE
DISTRICT'S ACTUAL FEE IS NOT HERE. It sits in a board order, a resolution or a
fee schedule this repository does not hold, and no figure in this store should
be quoted as what a district charges unless its finding says the rules
themselves set it. A ceiling is not a fee. A fee is not a tax, not a limit on
how much may be produced, and not a price for water — it is a district charge
on production, and paying it does not entitle anyone to produce.

Source: the rules documents already downloaded by fetch_district_rules.py into
data/water/raw/district_rules/ (gitignored). Nothing is fetched here.

Usage:
  python3 platform/bulk/build_district_fees.py
  python3 platform/bulk/build_district_fees.py --only NAME   # classify again the districts whose name holds NAME
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_district_rule_docs import not_kept  # noqa: E402
from fetch_district_rules import doc_rank, raw_path, says_previous, stated_day  # noqa: E402

VERSION = "district-fees-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "district_fees.json")
DOCS = os.path.join(ROOT, "data", "water", "district_rule_docs.json")
RULES = os.path.join(ROOT, "data", "water", "district_rules.yaml")
DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")
NAMED_BY_BLOCK = ("the district's oilfield block in district_rules.yaml, which a person read it for and names it by "
                  "sha256; the crawl of the district's site did not list it")
TEXT_CACHE = os.path.join(ROOT, "data", "water", "raw", "district_rules_text")

# The words that decide the finding. A ceiling marker beats an amount marker:
# "the fee shall not exceed $10" contains both shapes, and it is a ceiling.
CEILING_MARKERS = ("shall not exceed", "may not exceed", "not to exceed", "limit on water use fee",
                   "limit on fees", "maximum fee", "cannot exceed", "in no event exceed")
AMOUNT_MARKERS = ("amount of production fee", "amount of fees", "amount of the fee",
                  "production fee is", "production fee shall be", "the fee is", "fee shall be $",
                  "fees are as follows", "fee schedule is as follows", "rate of $",
                  "adopts a production fee of", "adopt a production fee of", "assess a production fee of",
                  "assesses a production fee of", "production fee of $", "water use fee of $",
                  "export fee of $", "fee of $")
# WHAT A FIGURE IS CHARGED ON, NOT WHAT THE RULE IS CALLED. FEE_TOPIC below
# still answers "do these rules mention a production or export fee at all",
# which is the NOT_ADDRESSED question. It used to do a second job it was bad at:
# deciding which stretches of text could carry a rate. Guadalupe County heads
# its Rule 10.1 "PERMIT FEES" and assesses, on "the annual authorized withdrawal
# under a permit", one dollar per acre-foot for agricultural use and ten cents
# per thousand gallons for everything else. That is the price of water under a
# label this tuple does not contain, and the district read as stating no figure
# while its rules stated two.
# The test that replaces it is CHARGE_ON_VOLUME: a passage may carry a rate when
# it talks about a charge AND the figure itself is priced by volume. The second
# half is already guaranteed by MONEY, which only matches a figure followed by
# per acre-foot, per thousand gallons, per gallon or af — so a flat application
# fee can never reach here however it is labelled. Guadalupe's own Rule 10.2
# ($500 on application) is the case that proves it.
CHARGE_ON_VOLUME = ("fee", "charge", "surcharge", "assess")
# A PENALTY IS NOT A PRICE. Central Texas GCD's rules carry "$10,000.00 per
# acre-foot" — a "rules violation penalty fee ... a one-time, non-recurring
# charge" on production above half of a grandfathered right. It is charged by
# volume and it uses the word "fee", so every test in this file would admit it,
# and a store about what water costs would then report the highest per-acre-foot
# figure in Texas. Recorded, kept in the passage, and excluded from the figures
# that decide the finding.
PENALTY_MARKERS = ("penalty", "fine of", "violation")
FEE_TOPIC = ("production fee", "water use fee", "export fee", "pumpage fee", "groundwater production fee")
# Who sets the rate when the rules do not.
SET_ELSEWHERE = ("by resolution", "by order of the board", "established by the board", "set by the board",
                 "adopted by the board", "fee schedule", "board of directors may set",
                 "as established by the board", "annual budget")
# Guadalupe writes its adopted rate as "one dollar ($1.00) per acre foot" and "ten
# cents ($0.10) per thousand (1,000) gallons": a closing bracket sits between the
# figure and "per", and a parenthetical sits inside the unit. Requiring them to be
# adjacent read a rule that states a rate as a rule that states none.
MONEY = re.compile(r"\$\s?\d+(?:[.,]\d+)*\s*\)?\s*(?:per|/)\s*"
                   r"(?:acre[-\s]?foot|acre[-\s]?feet|1,?000\s*gallons|"
                   r"thousand\s*(?:\(\s?1,?000\s?\)\s*)?gallons|gallon|af)", re.I)
# How far back from the figure the deciding words must sit. A whole paragraph is
# too wide: Rusk County's fee paragraph contains "not to exceed" 90 characters
# AFTER its figure, qualifying the annual rate of INCREASE and not the fee, and
# a paragraph-wide test read that as a ceiling and suppressed a real adopted
# rate. The words that decide what a figure is are the ones leading into it.
DECIDE_BEFORE = 130

# WHICH FEE THE FIGURE IS. Unlike the ceiling/amount test, this one reads the
# WHOLE passage. Bee's basis is the word "transported" seven words after the
# figure, and Guadalupe's is "the annual authorized withdrawal under a permit"
# eighteen words before it; a lead-only window catches neither. That is safe
# here in a way it is not for the ceiling test, because a ceiling and an amount
# are two readings of the SAME figure and proximity decides between them, while
# a passage that talks only about transporting water is about transporting
# water wherever in the passage it says so. Where both vocabularies appear the
# answer is BOTH_APPEAR, never a guess.
EXPORT_BASIS = ("transport", "transported", "transporting", "export", "exported", "exporting",
                "outside the district", "out of the district")
PRODUCTION_BASIS = ("produced", "production", "withdraw", "withdrawal", "pumped", "pumpage")

# Findings read by hand against the document before this store was written. The
# point of naming them is that the rest are a classification by language and
# these are a reading.
#
# A HAND READING MAY OVERTURN THE CLASSIFICATION, and when it does both are
# kept: finding_from_language records what the words gave, finding records what
# the page said, and the two sit side by side so the override can be checked
# rather than trusted. An override carries the page it was read from. The
# classifier is not edited to produce the answer by language — Lipan-Kickapoo
# is why. Its permissive verb ("may be assessed") trails its figure by more
# than a hundred characters, and the only way to catch it by lead window would
# be to widen the window that the Rusk defect closed.
HAND_READ = {
    "Cow Creek Groundwater Conservation District": {
        "note": "Rule 4.4.B 'Amount of Production Fees' read; it states the rate"},
    "Rusk County Groundwater Conservation District": {
        "note": ("read; Rule 10.7 states an adopted production fee of $0.0425 per 1000 gallons and then caps the "
                 "annual INCREASE — the 'not to exceed' governs the escalation, not the fee"),
        "production": {
            "rule": "Rule 10.7(a)(1)",
            "figures": ["$0.0425 per 1000 gallons"],
            "basis": "charged on all permitted groundwater",
            "quote": ("the Board assess a production fee of $0.0425 per 1000 gallons for all permitted groundwater, "
                      "which may be increased at a cumulative rate not to exceed three percent (3%) per year"),
            "caveat": ("the rule introduces it among the fees the District may adopt and lets it rise at a "
                       "cumulative rate of up to 3% a year, so the rate in force is the District's to state"),
            "read_from": ("the passage this store keeps from the rules as fetched for the build of 2026-09-17, read "
                          "again on 2026-12-15. The document itself was not on the machine that day")}},
    "Neches and Trinity Valleys Groundwater Conservation District": {
        "note": ("read; Rule 4 'the Board adopts a production Fee of $0.03 per 1,000 gallons for all nonexempt "
                 "wells' except domestic and agricultural use, under Special District Local Law Code ch. 8863 and "
                 "Water Code 36.205. It is in the SECOND of two documents held for this district"),
        "production": {
            "rule": "Rule 4",
            "figures": ["$0.03 per 1,000 gallons"],
            "basis": ("charged on nonexempt wells other than domestic or agricultural wells that cannot produce "
                      "more than 100,000 gallons a day, with the fee for agricultural use set at $0.00"),
            "quote": ("the Board adopts a production Fee of $0.03 per 1,000 gallons for all nonexempt wells except "
                      "wells used for Domestic use or Agricultural use, which are not capable of producing more "
                      "than 100,000 gallons per day. The production Fee for Agricultural use is set at $0.00."),
            "read_from": ("the passage this store keeps from the rules as fetched for the build of 2026-09-17, read "
                          "again on 2026-12-15. The document itself was not on the machine that day")}},
    "Brewster County Groundwater Conservation District": {
        "note": "read; states a ceiling and sends the rate to resolution and order on the budget"},
    "Duval County Groundwater Conservation District": {
        "page": 92,
        "charged_on": "EXPORT_OR_TRANSPORT",
        "note": ("read against the rules effective August 3, 2026, which the District's site lists since the look of "
                 "2026-12-14; Rule 14.6.C sets the Transport Fee that the holder of a Transport Permit pays each year: "
                 "'The Transport Fee shall be $0.206 per thousand gallons of water transferred out of the District, "
                 "which fee shall increase by three percent (3%) January 1, 2026, and on each succeeding January 1 "
                 "thereafter.' It is a fee on water moved out of the District and no fee on production. Rule 14.6.B "
                 "lets the District modify the rate at any time, and Rule 1.8 leaves the administrative fees to a fee "
                 "schedule set by the Board. The rules of 2018 read before named no figure")},
    "Kinney County Groundwater Conservation District": {
        "charged_on": "PRODUCTION_OR_WITHDRAWAL",
        "note": ("read; Rule 7.01(E) of the rules adopted December 16, 2025, 'Limit on Water Use Fees', caps the WATER "
                 "USE fee 'Pursuant to the District Act' at $1.00 per acre-foot for agricultural use and $10.00 for any "
                 "other purpose, and Rule 7.01(C) charges the use fee on 'the total annual production authorized in the "
                 "permit whether pumped or not pumped'. The words 'F) Export Fees' after the figures begin the next "
                 "rule, which sends the export fee to Board resolution, and the District's fee schedule says it is 'To "
                 "be negotiated'. Until 2026-11-14 this note read the ceiling as one on export, and the store carried "
                 "the language's basis")},
    "Lost Pines Groundwater Conservation District": {
        "page": 82,
        "finding": "ADOPTED_IN_RULES",
        "charged_on": "PRODUCTION_OR_WITHDRAWAL",
        "note": ("read against page 82, Attachment A of the rules last amended October 15, 2025, the District Fee "
                 "Schedule, amended and effective May 14, 2024: 'Production Fee - $12.54 per acre foot permitted', "
                 "and for agricultural use, by calendar year, '$0.75 per acre foot permitted' in 2026 and '$1.00 per "
                 "acre foot permitted' from 2027. Rule 2.3.B: 'Production Fees shall be paid to the District based on "
                 "the amount of water authorized by permit to be withdrawn from non-exempt wells', on what is "
                 "permitted and not on what is pumped. Rule 2.3 has the schedule 'attached to these Rules and "
                 "incorporated herein as Attachment A', so the rules themselves state the rate. The language found "
                 "the figures in a list with no word beside them, those of the export fee among them, which is "
                 "carried apart (export). The '$3.00 per 1,000 gallons' of Attachment E is an amount for settling a "
                 "violation and no fee. The page is headed 'PROPOSED RULE CHANGES 2025' and 'Last Amended October "
                 "25, 2025', where the pages of the rules themselves print October 15, 2025: drafting marks the "
                 "posted rules carry"),
        "production": {
            "rule": "Attachment A, items 1 and 3, with Rule 2.3.B",
            "figures": ["$12.54 per acre foot permitted",
                        "for agricultural use $0.75 per acre foot permitted in 2026 and $1.00 from 2027"],
            "basis": "charged on the volume a permit authorizes, pumped or not",
            "quote": "Production Fee - $12.54 per acre foot permitted",
            "read_from": "page 82 of the rules last amended October 15, 2025, read on 2026-12-15"},
        "export": {"finding": "ADOPTED_IN_RULES", "rule": "Attachment A, item 2, with Rule 2.3.C",
                   "on_top_of_production": True,
                   "figures": ["$48.87 per acre foot in 2026", "$65.16 per acre foot in 2027"],
                   "quote": "01/01/2026 - 12/31/2026 - $48.87 per acre foot exported",
                   "note": ("by calendar year: $6.27 from May 15, 2024, $32.58 in 2025, $48.87 in 2026 and $65.16 in "
                            "2027, and 'A 3% increase shall apply to the Export Fee each year beginning on January "
                            "1, 2028.' It is charged on the volume exported, in addition to the production fee")}},
    "Mid-East Texas Groundwater Conservation District": {
        "page": 36,
        "finding": "CEILING_ONLY",
        "charged_on": "PRODUCTION_OR_WITHDRAWAL",
        "note": ("read against the rules effective January 29, 2026; Rule 9.1.B states a ceiling in two different "
                 "units for two use classes ($0.25 per acre-foot for irrigating agricultural crops, $0.17 per "
                 "thousand gallons for any other purpose) and Rule 9.1.A sends the rate itself to the Board: 'The "
                 "production fee rate shall be established by the Board.' Rule 9.1.C is NOT a second, adopted rate "
                 "— it offers two methods the District MAY use for an export fee, 'a fee negotiated between the "
                 "District and the exporter' OR 'a maximum production fee of $0.17 per thousand gallons of water "
                 "used and an export fee of $0.212 per thousand gallons of water exported'. A figure offered as one "
                 "of two options a district may choose is not a rate in force, and this finding is pinned here "
                 "because the permissive verb sits about 200 characters ahead of the figure, out of reach of any "
                 "lead window this file can safely use. Until the amendment of January 29, 2026 the second method "
                 "read 'a combined production and export fee of $0.17 per thousand gallons of water used', and this "
                 "store called the basis BOTH_APPEAR. The ceiling is on the production fee. The export figure is "
                 "carried apart (export)"),
        # what the rules say of a fee on water leaving the District, where that is not the record's own finding
        "export": {"finding": "DISCRETIONARY_RATE_IN_RULES", "rule": "Rule 9.1.C(2)",
                   "figures": ["$0.212 per thousand gallons"],
                   "quote": "an export fee of $0.212 per thousand gallons of water exported",
                   "note": ("one of two methods the District may use, the other 'a fee negotiated between the "
                            "District and the exporter'")}},
    # Two more whose current rules the rules reader first picked on 2026-12-13, read against their pages that day:
    # each caps its WATER USE fee, and the language found no word for production beside the figures.
    "Bluebonnet Groundwater Conservation District": {
        "page": 50,
        "charged_on": "PRODUCTION_OR_WITHDRAWAL",
        "note": ("read against page 50 (printed 44), Rule 9.1 of the rules approved September 11, 2025: 'Pursuant to "
                 "the District Act, the initial water use fee may not exceed' $1.00 per acre-foot for agricultural "
                 "use or $0.17 per thousand gallons for any other purpose, the fee being paid 'for water developed "
                 "from non-exempt wells and exempt wells used to transport water outside the District' at a rate "
                 "'established by Board resolution'. The export fee is Rule 9.1.B, which follows the figures: a "
                 "negotiated fee, or 'a rate not to exceed the greater of 20 cents for each thousand gallons or a 50 "
                 "percent surcharge, in addition to the district's production fee', a ceiling in words the figure "
                 "pattern does not read. The language gave the basis as export, for the word in the next sentence")},
    "Brazos Valley Groundwater Conservation District": {
        "page": 43,
        "charged_on": "PRODUCTION_OR_WITHDRAWAL",
        "note": ("read against page 43 (printed 39), Rule 9.1 of the rules last amended July 15, 2026: '(a) Pursuant "
                 "to the District Act, the water use fee may not exceed' $0.25 per acre-foot for irrigating "
                 "agricultural crops or operating existing steam electric stations and $0.0425 per thousand gallons "
                 "for any other purpose, on 'water that may be withdrawn from non-exempt wells', which '(b)' lets "
                 "rise 'at a cumulative rate of up to three percent per year'. The export fee is 9.1(c): a "
                 "negotiated fee, or 'a rate not to exceed 20 cents for each thousand gallons, in addition to the "
                 "District's production fee', in words the figure pattern does not read. '(d) The fees listed herein "
                 "reflect the fees allowed by state law. Actual fees are reflected in the district schedule of "
                 "fees.' The language found no basis beside the figures")},
    # The four the charge-basis test surfaced, read here against their pages.
    # Three of them turned out to be the same fee, and not the one this store
    # is named for.
    "Bee Groundwater Conservation District": {
        "page": 48,
        "finding": "ADOPTED_IN_RULES",
        "charged_on": "EXPORT_OR_TRANSPORT",
        "note": ("read against page 48 (printed 44), the transportation-permit rule: 'Each quarterly report shall "
                 "be accompanied by a fee payment equal to two and one-half cents ($0.025) per thousand (1000) "
                 "gallons actually transported during that quarter.' The rules set that rate themselves and make "
                 "it mandatory — but it is charged on water TRANSPORTED OUT of the district. It is not this "
                 "district's production fee and must never be quoted as one")},
    "McMullen Groundwater Conservation District": {
        "page": 39,
        "finding": "ADOPTED_IN_RULES",
        "charged_on": "EXPORT_OR_TRANSPORT",
        "note": ("read against page 39, Rule 16(l) of the transportation-permit rule — word for word the same "
                 "sentence and the same $0.025 per thousand gallons as Bee, on water actually transported. An "
                 "adopted EXPORT rate; the production fee is not in these rules")},
    "Lipan-Kickapoo Water Conservation District": {
        "page": 36,
        "finding": "DISCRETIONARY_RATE_IN_RULES",
        "charged_on": "EXPORT_OR_TRANSPORT",
        "note": ("read against page 36, Rule 16.5(b), which opens 'The District MAY set and collect fees for the "
                 "transport of water out of the District' and closes '... may be assessed by the District'. Both "
                 "figures are export fees the district is authorised to charge, not fees it states it charges. "
                 "The permissive verb sits after the figure, which is why no lead-window test could reach it")},
    "Edwards Aquifer Authority": {
        "page": 86,
        "charged_on": "PRODUCTION_OR_WITHDRAWAL",
        "rate_covers_only_some_use_classes": ("Block 2 agricultural users only. Block 1 non-agricultural rates are "
                                              "adopted 'by resolution and order' of the Board on an annual budget "
                                              "and are NOT in these rules"),
        "note": ("read against pages 85-86, Rule 709.19(c)(3): 'For Block 2 agricultural users, Authority staff "
                 "shall assess an aquifer management fee of $2.00 per acre-foot of groundwater withdrawn in a "
                 "calendar year from the Aquifer.' Mandatory, charged on water withdrawn, stated by the rules. "
                 "The authority calls it an aquifer management fee, which is why this store said for so long that "
                 "its rules mention no fee at all. THE RATE IS NOT THE AUTHORITY'S WHOLE FEE: 709.19(c)(1) sends "
                 "Block 1 non-agricultural rates to board resolution and order, so $2.00 per acre-foot is the "
                 "agricultural rate and nothing may be inferred from it about any other user")},
    "Guadalupe County Groundwater Conservation District": {
        "page": 63,
        "finding": "ADOPTED_IN_RULES",
        "charged_on": "PRODUCTION_OR_WITHDRAWAL",
        "note": ("read against page 63, Rule 10.1: 'The District SHALL assess fees for the annual authorized "
                 "withdrawal under a permit issued by the District of one dollar ($1.00) per acre foot for water "
                 "permitted for agricultural use, and ten cents ($0.10) per thousand (1,000) gallons for all "
                 "other uses'. Mandatory, charged on authorised withdrawal, and stated by the rules themselves: "
                 "an adopted production fee whose UNIT DIFFERS with the use class. The same reading is encoded "
                 "in district_rules.yaml, and this entry is what makes the two stores agree"),
        "production": {
            "rule": "Rule 10.1",
            "figures": ["$1.00 per acre foot for water permitted for agricultural use",
                        "$0.10 per thousand gallons for all other uses"],
            "basis": "charged on the annual withdrawal a permit authorizes",
            "quote": ("The District shall assess fees for the annual authorized withdrawal under a permit issued by "
                      "the District of one dollar ($1.00) per acre foot for water permitted for agricultural use, "
                      "and ten cents ($0.10) per thousand (1,000) gallons for all other uses for a beneficial "
                      "purpose"),
            "read_from": ("the passage this store keeps from the rules as fetched for the build of 2026-09-17, read "
                          "again on 2026-12-15. The document itself was not on the machine that day")}},
}


# WHICH FIGURES ARE THE PRODUCTION FEE (2026-12-15). A record's passages carry every figure near fee language:
# Lost Pines' schedule prints its export fee and its agricultural rate beside the production fee, and Rusk County's
# rule lets its figure rise each year. So the figures a reader is told as a district's production fee are a person's
# reading, HAND_READ's `production` (figures, what they are charged on, the rule, a quote, and a caveat where the
# rule has one), which the store carries whole in hand_read_findings. It is kept there and not in the record because
# a record is made again only where its document is on disk, and a reading of a passage the store already keeps
# needs no document.


def _flat(t: str) -> str:
    return re.sub(r"\s+", " ", t)


def block_documents() -> dict:
    """{district: {"url", "sha256", "title"}} for each district whose entry in the rules store carries an oilfield
    block that names its document by address and sha256, keyed by the name the rule-docs store files it under.

    WHY (2026-12-15). The record of a district is made from the documents the crawl of its site listed. Two
    districts' rules were read by a person from documents the crawl never listed: Lost Pines GCD's site answered 404
    to the crawl, and Fayette County GCD's rules page lists a summary, a management plan and by-laws and not the
    rules. So one read as holding no rules document, and the other as silent on fees, from its summary. A document a
    person read and named by sha256 is a document of the district, whether or not the crawl found its link.

    A DISSOLVED DISTRICT'S RULES ARE NO DISTRICT'S. The directory keeps such an entry as its successor's predecessor's
    (predecessor_rules_key) and gives it no rules_key, so its document stays here under the entry's own key, which is
    no district of the rule-docs store, and is read for none: Starr County GCD's, on 2026-12-15."""
    try:
        import yaml
        with open(RULES, encoding="utf-8") as fh:
            rules = (yaml.safe_load(fh) or {}).get("districts") or {}
        with open(DIRECTORY, encoding="utf-8") as fh:
            rows = (json.load(fh) or {}).get("districts") or []
    except (ImportError, OSError, ValueError):
        return {}
    rows = rows if isinstance(rows, list) else list(rows.values())
    names = {r.get("rules_key"): r.get("name") for r in rows if isinstance(r, dict) and r.get("rules_key")}
    out = {}
    for key, entry in rules.items():
        block = entry.get("oilfield") if isinstance(entry, dict) else None
        if isinstance(block, dict) and block.get("source_url") and block.get("source_sha256"):
            out[names.get(key) or key] = {"url": block["source_url"], "sha256": block["source_sha256"],
                                          "title": block.get("read_from")}
    return out


def held_as(name: str, named: dict) -> bool:
    """True where the reader's copy of the document a block names is on disk and is that document, by sha256."""
    pdf = raw_path(name, named["url"])
    if not os.path.exists(pdf):
        return False
    with open(pdf, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest() == named["sha256"]


def text_for(name: str, url: str) -> str | None:
    """The document's text, from the cache beside the download or extracted now."""
    pdf = raw_path(name, url)
    if not os.path.exists(pdf):
        return None
    os.makedirs(TEXT_CACHE, exist_ok=True)
    txt = os.path.join(TEXT_CACHE, os.path.basename(pdf)[:-4] + ".txt")
    if not (os.path.exists(txt) and os.path.getsize(txt) > 0):
        try:
            subprocess.run(["pdftotext", "-q", pdf, txt], check=False, timeout=180)
        except (OSError, subprocess.SubprocessError):
            return None
    if not (os.path.exists(txt) and os.path.getsize(txt) > 0):
        return None
    with open(txt, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def passages(flat: str, window: int = 420) -> list[dict]:
    """Every stretch of the document that talks about a production or export
    fee, with the money figures inside it and the markers that decide what the
    figure is. The passage is kept so the finding can be re-read."""
    out, seen = [], set()
    low = flat.lower()
    for m in MONEY.finditer(flat):
        a, b = max(0, m.start() - window), min(len(flat), m.end() + window // 2)
        key = a // 200
        if key in seen:
            continue
        chunk = flat[a:b].strip()
        cl = chunk.lower()
        if not any(w in cl for w in CHARGE_ON_VOLUME):
            continue
        seen.add(key)
        # THE FIGURE IS PART OF ITS OWN LEAD. Six of the AMOUNT_MARKERS end in
        # "$" — "fee of $", "rate of $", "export fee of $" — and the window
        # stopped one character before the dollar sign, so not one of them
        # could ever match. The Edwards Aquifer Authority is the case that
        # exposed it: "an aquifer management fee of $2.00 per acre-foot" is a
        # rate stated in the rules, and "fee of $" is exactly the marker written
        # to catch it. The matched figure is appended so those markers can fire;
        # no ceiling marker can occur inside a figure, so nothing else moves.
        lead = (flat[max(0, m.start() - DECIDE_BEFORE):m.start()] + m.group(0)).lower()
        out.append({"quote": chunk, "money": sorted({_flat(x.group(0)) for x in MONEY.finditer(chunk)}),
                    "penalty_words": [w for w in PENALTY_MARKERS if w in lead],
                    "leads_into_the_figure": _flat(flat[max(0, m.start() - DECIDE_BEFORE):m.start()]).strip(),
                    "ceiling_words": [w for w in CEILING_MARKERS if w in lead],
                    "amount_words": [w for w in AMOUNT_MARKERS if w in lead],
                    "ceiling_words_anywhere_in_passage": [w for w in CEILING_MARKERS if w in cl]})
    if not out:
        for t in FEE_TOPIC:
            i = low.find(t)
            if i >= 0:
                a, b = max(0, i - 200), min(len(flat), i + 600)
                out.append({"quote": flat[a:b].strip(), "money": [], "leads_into_the_figure": None,
                            "penalty_words": [], "ceiling_words": [], "amount_words": [],
                            "ceiling_words_anywhere_in_passage": [w for w in CEILING_MARKERS if w in low[a:b]]})
                break
    return out[:6]


def charged_on(ps: list[dict]) -> str:
    """What the district's figures are charged on, across every passage that
    carries one. A district with no figure gets NO_FIGURE_TO_CHARGE: the
    question does not arise, and answering it anyway would invent a basis."""
    with_money = [p for p in ps if p["money"] and not p["penalty_words"]]
    if not with_money:
        return "NO_FIGURE_TO_CHARGE"
    kinds = set()
    for p in with_money:
        low = p["quote"].lower()
        e = any(w in low for w in EXPORT_BASIS)
        r = any(w in low for w in PRODUCTION_BASIS)
        kinds.add("BOTH_APPEAR" if e and r else
                  "EXPORT_OR_TRANSPORT" if e else
                  "PRODUCTION_OR_WITHDRAWAL" if r else "NOT_CLEAR_FROM_THE_WORDING")
    if len(kinds) == 1:
        return kinds.pop()
    # Passages that disagree are not averaged. Mid-East Texas caps production
    # in one passage and export in another, and both are true of that district.
    return "BOTH_APPEAR"


def classify(flat: str) -> tuple[str, str]:
    """(finding, why). A ceiling beats an amount wherever both appear around
    the same figure — 'shall not exceed $10 per acre-foot' is a ceiling."""
    low = flat.lower()
    ps = passages(flat)
    with_money = [p for p in ps if p["money"] and not p["penalty_words"]]
    # THE SAME QUESTION AT THE DISTRICT LEVEL. Until this line, NOT_ADDRESSED was
    # decided purely by FEE_TOPIC — by what the rule is CALLED — which is the
    # defect this file already fixed one level down, for which passage may carry
    # a rate. It survived here, and the Edwards Aquifer Authority is what it
    # cost: § 709.19(c)(3) reads "Authority staff shall assess an aquifer
    # management fee of $2.00 per acre-foot of groundwater withdrawn in a
    # calendar year", and this store said its rules "never mention a production,
    # pumpage, water use or export fee". A district that charges by the
    # acre-foot HAS addressed the fee, whatever it calls the charge.
    named = any(t in low for t in FEE_TOPIC)
    if not named and not with_money:
        return "NOT_ADDRESSED", "the rules text never mentions a production, pumpage, water use or export fee"
    # Where the words are absent and a figure is present, the figure decides and
    # the why says so, so a reader is never left wondering why a district with
    # no "production fee" in it carries a rate.
    by_figure = ("" if named else
                 "; these rules never use the words production, pumpage, water use or export fee — the finding "
                 "rests on a charge stated by volume under another name")
    if not with_money:
        who = [w for w in SET_ELSEWHERE if w in low]
        return ("FEE_ADDRESSED_NO_AMOUNT",
                "the rules provide for a fee and state no figure"
                + (f"; the rate is set elsewhere ({', '.join(who[:3])})" if who else "") + by_figure)
    adopted = [p for p in with_money if p["amount_words"] and not p["ceiling_words"]]
    if adopted:
        return ("ADOPTED_IN_RULES",
                "a figure appears under wording that states the fee itself ("
                + ", ".join(sorted({w for p in adopted for w in p["amount_words"]})[:3]) + ")" + by_figure)
    ceil = [p for p in with_money if p["ceiling_words"]]
    if ceil:
        who = [w for w in SET_ELSEWHERE if w in low]
        return ("CEILING_ONLY",
                "every figure sits under wording that caps the fee rather than setting it ("
                + ", ".join(sorted({w for p in ceil for w in p["ceiling_words"]})[:3]) + ")"
                + (f"; the rate itself is set elsewhere ({', '.join(who[:3])})" if who else "") + by_figure)
    return ("FEE_ADDRESSED_AMOUNT_UNCLASSIFIED",
            "a figure appears near fee language with neither a ceiling nor an amount marker around it — "
            "it is not classified here and must be read before use" + by_figure)


# A PROPOSAL, A COMPARISON OR A COMMENT IS NOT THE RULES (2026-12-13). Every document held for a district is read, and
# the longer text used to win where two gave the same finding. Beside four districts' adopted rules the longer text
# was a comparison of them with a proposal, and beside a fifth's it was a commenter's revisions of the proposal: each
# record named that document as its source and kept its passages, under the finding the adopted rules also gave. Such
# a document (the rules reader ranks it 50 or more: fetch_district_rules.doc_rank) is now read only where nothing else
# is held, and a tie goes to the document that reader ranks first. A comment on a proposal is not read at all.
NOT_THE_RULES = 50
# The document that says the most about fees wins: one stating the rate over one stating a ceiling over one silent.
FINDING_RANK = {"ADOPTED_IN_RULES": 0, "DISCRETIONARY_RATE_IN_RULES": 1, "CEILING_ONLY": 2,
                "FEE_ADDRESSED_AMOUNT_UNCLASSIFIED": 3, "FEE_ADDRESSED_NO_AMOUNT": 4, "NOT_ADDRESSED": 5}


def in_order(read: list[dict]) -> list[dict]:
    """The documents read for one district, the one its record is made from first: a document that is not the rules,
    that its own title calls a previous version, or whose title states an earlier day than another of its rank
    held, after every one that may be the rules now, then by what the finding says about fees, then as the rules
    reader ranks them, then the longer text.

    The earlier day (2026-12-13): Victoria County and Texana GCDs each list the rules of October 2024 beside the
    rules of December 2026 that superseded them, both "adopted", neither "previous". The two were told apart by the
    longer text alone, which happened to be the later one."""
    latest: dict[int, str] = {}
    for r in read:
        day = stated_day(r["doc"])
        if day:
            rank = doc_rank(r["doc"])
            latest[rank] = max(latest.get(rank, day), day)

    def earlier(r: dict) -> bool:
        day = stated_day(r["doc"])
        return bool(day) and day < latest.get(doc_rank(r["doc"]), day)

    return sorted(read, key=lambda r: (doc_rank(r["doc"]) >= NOT_THE_RULES or says_previous(r["doc"]) or earlier(r),
                                       FINDING_RANK.get(r["finding"], 9), doc_rank(r["doc"]), -len(r["flat"])))


def build(out_path: str = OUT_PATH, only: str | None = None, note: str | None = None) -> dict:
    """Classify each district's rules. `only` classifies again the districts whose name holds it, from the documents
    on disk, and keeps every other record, the day of the last whole pass and whatever else the store's meta holds as
    they were; the store names each such district under read_again_since_the_build, with the day and `note`."""
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["districts"]
    was = None
    if only:
        with open(out_path, encoding="utf-8") as fh:
            was = json.load(fh)
    findings, no_doc, multi = {}, [], []
    # EVERY document held for the district is read, not the first one that
    # happens to be on disk. Neches and Trinity Valleys holds two: the larger
    # one names no figure and the smaller one says "the Board adopts a
    # production Fee of $0.03 per 1,000 gallons". Reading only the first
    # reported that district as naming no amount, which was false.
    named_by_block = block_documents()
    for name, rec in sorted(docs.items()):
        if only and only.lower() not in name.lower():
            continue
        read = []
        listed = list(rec.get("documents") or [])
        named = named_by_block.get(name)
        if named and not any(d.get("url") == named["url"] for d in listed) and held_as(name, named):
            listed.append({"url": named["url"], "link_text": None, "title_as_read": named.get("title"),
                           "bytes": os.path.getsize(raw_path(name, named["url"])), "named_by": NAMED_BY_BLOCK})
        for d in listed:
            if not d.get("url") or not os.path.exists(raw_path(name, d["url"])):
                continue
            if not_kept(d.get("link_text"), d["url"]):
                continue
            t = text_for(name, d["url"])
            if not t or len(t) < 2000:
                continue
            flat = _flat(t)
            f, why = classify(flat)
            read.append({"doc": d, "flat": flat, "finding": f, "why": why})
        if not read:
            no_doc.append(name)
            continue
        read = in_order(read)
        best = read[0]
        if len(read) > 1 and len({r["finding"] for r in read}) > 1:
            multi.append({"district": name, "documents_read": len(read),
                          "findings": {r["doc"]["url"]: r["finding"] for r in read},
                          "kept": best["finding"],
                          "why_kept": ("the document that says the most about fees wins: a rules document that states "
                                       "the rate answers the question, one that states only a ceiling answers less, "
                                       "and one silent on fees answers nothing about a district whose other document "
                                       "is not")})
        chosen, flat, finding, why = best["doc"], best["flat"], best["finding"], best["why"]
        ps = passages(flat)
        # A reading of the page beats a reading of the language, and both are
        # kept. Nothing is silently replaced: where the two differ the record
        # carries finding_from_language beside the finding it was overturned by.
        hand = HAND_READ.get(name) or {}
        from_language, basis_from_language = finding, charged_on(ps)
        if hand.get("finding") and hand["finding"] != finding:
            finding = hand["finding"]
            why = ("read by hand against the document; this finding is the reading, not the classification "
                   "(the language alone gave " + from_language + ")")
        basis = hand.get("charged_on") or basis_from_language
        findings[name] = {
            "district": name, "finding": finding, "why": why,
            "finding_from_language": from_language if from_language != finding else None,
            # WHICH FEE. A district can state an export rate and leave its
            # production rate to a board order — three of the four districts
            # read by hand in this store do exactly that.
            "charged_on": basis,
            "charged_on_from_language": basis_from_language if basis_from_language != basis else None,
            "charged_on_read_by_hand": bool(hand.get("charged_on")),
            # A fee on water leaving the district, read by hand, where the record's own finding answers the
            # production question and the same rule also prints an export figure (Mid-East Texas GCD's Rule 9.1.C
            # as amended January 29, 2026): the export line reads this and not the record's figures.
            "export_read_by_hand": hand.get("export"),
            # A rate that covers one use class does NOT settle the district's
            # production rate, and this field is what stops the fee-document
            # search and the prepared requests dropping such a district. The
            # Edwards Aquifer Authority states its agricultural rate and sends
            # every other user to a board resolution: still a district with an
            # open question.
            "settles_a_production_rate": (finding == "ADOPTED_IN_RULES"
                                          and basis == "PRODUCTION_OR_WITHDRAWAL"
                                          and not hand.get("rate_covers_only_some_use_classes")),
            "counties": rec.get("counties") or [],
            "source_url": chosen["url"],
            "document_sha1_8": hashlib.sha1(chosen["url"].encode()).hexdigest()[:8],
            "document_bytes": chosen.get("bytes"),
            # None where the crawl of the district's site listed the document
            "document_named_by": chosen.get("named_by"),
            "documents_held_and_read": len(read),
            "other_documents_read": [{"url": r["doc"]["url"], "finding": r["finding"]} for r in read[1:]],
            "passages": ps,
            "hand_read": hand.get("note"),
            "hand_read_page": hand.get("page"),
            # A rate that covers one use class is not the district's fee. The
            # Edwards Aquifer Authority states $2.00 per acre-foot for
            # agricultural users and sends every other user to a board
            # resolution; reading the one figure as "the rate" would be wrong
            # about most of the water the authority charges for.
            "rate_covers_only_some_use_classes": hand.get("rate_covers_only_some_use_classes"),
            "what_this_finding_is_not": (
                "the rules' own words about fees, not the district's current fee. Only an ADOPTED_IN_RULES finding "
                "carries a rate the rules themselves set; for every other finding the amount lives in a board order, "
                "resolution or fee schedule not held here. A ceiling is not a fee, and a fee is not a limit on "
                "production and not an entitlement to produce."),
        }
    today = _dt.date.today().isoformat()
    retrieved, wm = today, {}
    if was is not None:
        # one district classified again: the others' records, and the day of the last whole pass, stay as held; so
        # does the record of a district named here with no document on disk now, which is not classified from nothing
        redone = set(findings)
        wm = dict(was.get("meta") or {})
        findings = dict(sorted({**{k: v for k, v in was["districts"].items() if k not in redone}, **findings}.items()))
        no_doc = sorted(n for n in docs if n not in findings)
        multi = [m for m in (wm.get("districts_whose_documents_disagreed") or [])
                 if m["district"] not in redone] + multi
        retrieved = wm.get("retrieved") or today
        said = f"{today}: " + (note or "classified again from the rules documents held on that day")
        wm["read_again_since_the_build"] = {**(wm.get("read_again_since_the_build") or {}),
                                            **{n: said for n in sorted(redone)}}
    by = {}
    for r in findings.values():
        by[r["finding"]] = by.get(r["finding"], 0) + 1
    meta = {
        "version": VERSION, "retrieved": retrieved,
        "source": ("the rules documents already downloaded by fetch_district_rules.py; nothing is fetched here and no "
                   "figure is taken from anywhere but a district's own rules text"),
        "districts_with_a_readable_rules_document": len(findings),
        "districts_without_one": len(no_doc), "districts_without_one_names": sorted(no_doc)[:40],
        "by_finding": dict(sorted(by.items(), key=lambda kv: -kv[1])),
        "finding_meanings": {
            "ADOPTED_IN_RULES": "the rules state the rate themselves",
            "DISCRETIONARY_RATE_IN_RULES": ("the rules print the figure and say the district MAY assess it; whether "
                                            "it is in force is not stated and must not be assumed"),
            "CEILING_ONLY": "the rules state only a maximum; the rate is set by a board order or schedule not held here",
            "FEE_ADDRESSED_NO_AMOUNT": "the rules provide for a fee and name no figure",
            "FEE_ADDRESSED_AMOUNT_UNCLASSIFIED": "a figure sits near fee language under neither kind of wording; unread and unusable as a rate",
            "NOT_ADDRESSED": "the rules do not provide for a production, pumpage, water use or export fee",
        },
        "how_the_finding_is_made": (
            "from the language AROUND the figure, never from the figure. A ceiling marker beats an amount marker, "
            "because 'the fee shall not exceed $10 per acre-foot' contains both shapes and is a ceiling. Every "
            "finding keeps the passage it was made from so it can be re-read and overturned."),
        "hand_read_findings": HAND_READ,
        "by_charged_on": dict(sorted(
            {k: sum(1 for r in findings.values() if r["charged_on"] == k)
             for k in {r["charged_on"] for r in findings.values()}}.items(), key=lambda kv: -kv[1])),
        "districts_settling_a_production_rate": sorted(
            r["district"] for r in findings.values() if r["settles_a_production_rate"]),
        "districts_whose_stated_rate_is_on_export": sorted(
            r["district"] for r in findings.values()
            if r["finding"] in ("ADOPTED_IN_RULES", "DISCRETIONARY_RATE_IN_RULES")
            and r["charged_on"] == "EXPORT_OR_TRANSPORT"),
        "what_charged_on_means": {
            "PRODUCTION_OR_WITHDRAWAL": "the passage carrying the figure is about water produced, withdrawn or pumped",
            "EXPORT_OR_TRANSPORT": ("the passage carrying the figure is about water transported out of the district. "
                                    "Such a rate is NOT a production fee and must never be quoted as one"),
            "BOTH_APPEAR": "production and export language both appear around the figures; which fee is not settled here",
            "NOT_CLEAR_FROM_THE_WORDING": "neither vocabulary appears around the figure",
            "NO_FIGURE_TO_CHARGE": "the rules name no figure, so the question does not arise",
        },
        "findings_overturned_by_a_hand_reading": sorted(
            r["district"] for r in findings.values() if r.get("finding_from_language")),
        "districts_whose_documents_disagreed": multi,
        "how_more_than_one_document_is_handled": (
            "every rules document held for a district is read and classified, and the one that says the most about "
            "fees is kept — a document stating the rate over one stating a ceiling over one silent on fees. Where the "
            "documents disagreed, every finding is recorded in districts_whose_documents_disagreed so the choice is "
            "visible and can be overturned. A proposal, a comparison of the rules with one, or another document "
            "about the rules is read only where nothing else is held, a tie goes to the document the rules reader "
            "ranks first, and a comment on a proposal is not read (from 2026-12-13; read_again_since_the_build "
            "names the districts whose records were made again under it)."),
        "limitations": [
            "This is a classification of what each district's RULES say about fees. It is not a price list and no "
            "district's current fee should be quoted from it unless that district's finding is ADOPTED_IN_RULES.",
            "ADOPTED_IN_RULES ALONE DOES NOT SAY WHICH FEE. Read it with charged_on. Bee and McMullen state a rate "
            "the rules make mandatory, and it is charged on water TRANSPORTED OUT of the district — an adopted "
            "export fee, and no evidence at all about what either district charges for producing water. "
            "settles_a_production_rate is the field that answers the production question, and it is true for "
            f"{sum(1 for r in findings.values() if r.get('settles_a_production_rate'))} of the {len(findings)} "
            "districts read.",
            "A FIGURE THE DISTRICT MAY ASSESS IS NOT A FIGURE IT ASSESSES. Lipan-Kickapoo's rules print $1.00 per "
            "acre-foot and $0.17 per thousand gallons and say they 'may be assessed'. That is DISCRETIONARY_RATE_IN_"
            "RULES: an authorisation at a figure, which is neither an adopted rate nor a ceiling, and which no one "
            "should quote as either.",
            "charged_on is read from the WHOLE passage, not from the words leading into the figure. That is a wider "
            "test than the one deciding ceiling against amount, deliberately: the basis is usually named a sentence "
            "away. It cannot separate a district that charges both fees in one passage, which is why BOTH_APPEAR "
            "exists and is not resolved by guessing.",
            "A CEILING IS NOT A FEE. Three districts read by hand state a maximum and set the actual rate by separate "
            "board action; the others state a rate. They look almost identical to a text search.",
            "Ceilings differ between districts and are not all the Water Code's: Kinney County's is stated 'Pursuant "
            "to the District Act' and Mid-East Texas's is $0.25 per acre-foot for irrigation against $0.17 per "
            "thousand gallons for other use — different figures AND different units for the two use classes.",
            "A production fee is a district charge on water produced. It is not a tax, not a limit on how much may be "
            "produced, not a price for water, and paying it entitles no one to produce anything.",
            "Every figure keeps the unit the district published it in. Where a district publishes its own conversion "
            "between acre-feet and thousands of gallons, that conversion is the district's, not one computed here.",
            "The finding rests on the rules documents this repository HOLDS for a district. A district that publishes "
            "its fee schedule as a separate order will read as CEILING_ONLY or FEE_ADDRESSED_NO_AMOUNT here even "
            "though its adopted fee is public elsewhere; that is a statement about the documents held, not about the "
            "district.",
            "The finding is decided by the words leading into the figure, within a short window, not by the paragraph "
            "around it. Rusk County's own fee paragraph states an adopted rate and then says the rate may be increased "
            "annually 'at a cumulative rate not to exceed' a percentage — a ceiling on the ESCALATION, not on the fee. "
            "A paragraph-wide test read that as a fee ceiling and suppressed a real adopted rate.",
            "Effective dates are not asserted. Where a rules document states its own effective or adoption date that "
            "date belongs to the DOCUMENT, and an adopted fee's own effective date is set by the order that adopted "
            "it, which is not held here.",
        ],
    }
    meta.update({k: v for k, v in wm.items() if k not in meta})     # what a pass on one district does not make again
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "districts": findings}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--only", help="classify again the districts whose name holds this, and no other")
    ap.add_argument("--note", help="with --only: why, kept beside the day under read_again_since_the_build")
    a = ap.parse_args(argv)
    m = build(only=a.only, note=a.note)
    print(f"{m['districts_with_a_readable_rules_document']} districts with a readable rules document "
          f"({m['districts_without_one']} without): {m['by_finding']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

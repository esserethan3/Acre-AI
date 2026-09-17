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
  FEE_ADDRESSED_NO_AMOUNT the rules provide for a fee and name no figure at
                          all; the Board sets it by order or schedule.
  NOT_ADDRESSED           the rules do not provide for a production fee.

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
from fetch_district_rules import raw_path  # noqa: E402

VERSION = "district-fees-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "district_fees.json")
DOCS = os.path.join(ROOT, "data", "water", "district_rule_docs.json")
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

# Findings read by hand against the document before this store was written. The
# point of naming them is that the rest are a classification by language and
# these four are a reading.
HAND_READ = {
    "Cow Creek Groundwater Conservation District": "Rule 4.4.B 'Amount of Production Fees' read; it states the rate",
    "Rusk County Groundwater Conservation District": ("read; Rule 10.7 states an adopted production fee of $0.0425 per "
                                                      "1000 gallons and then caps the annual INCREASE — the 'not to "
                                                      "exceed' governs the escalation, not the fee"),
    "Neches and Trinity Valleys Groundwater Conservation District": ("read; Rule 4 'the Board adopts a production Fee "
                                                                    "of $0.03 per 1,000 gallons for all nonexempt "
                                                                    "wells' except domestic and agricultural use, "
                                                                    "under Special District Local Law Code ch. 8863 "
                                                                    "and Water Code 36.205. It is in the SECOND of two "
                                                                    "documents held for this district"),
    "Brewster County Groundwater Conservation District": "read; states a ceiling and sends the rate to resolution and order on the budget",
    "Kinney County Groundwater Conservation District": "read; states a ceiling 'Pursuant to the District Act'",
    "Mid-East Texas Groundwater Conservation District": "read; states a ceiling in two different units for two use classes",
}


def _flat(t: str) -> str:
    return re.sub(r"\s+", " ", t)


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
        lead = flat[max(0, m.start() - DECIDE_BEFORE):m.start()].lower()
        out.append({"quote": chunk, "money": sorted({_flat(x.group(0)) for x in MONEY.finditer(chunk)}),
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
                            "ceiling_words": [], "amount_words": [],
                            "ceiling_words_anywhere_in_passage": [w for w in CEILING_MARKERS if w in low[a:b]]})
                break
    return out[:6]


def classify(flat: str) -> tuple[str, str]:
    """(finding, why). A ceiling beats an amount wherever both appear around
    the same figure — 'shall not exceed $10 per acre-foot' is a ceiling."""
    low = flat.lower()
    if not any(t in low for t in FEE_TOPIC):
        return "NOT_ADDRESSED", "the rules text never mentions a production, pumpage, water use or export fee"
    ps = passages(flat)
    with_money = [p for p in ps if p["money"]]
    if not with_money:
        who = [w for w in SET_ELSEWHERE if w in low]
        return ("FEE_ADDRESSED_NO_AMOUNT",
                "the rules provide for a fee and state no figure"
                + (f"; the rate is set elsewhere ({', '.join(who[:3])})" if who else ""))
    adopted = [p for p in with_money if p["amount_words"] and not p["ceiling_words"]]
    if adopted:
        return ("ADOPTED_IN_RULES",
                "a figure appears under wording that states the fee itself ("
                + ", ".join(sorted({w for p in adopted for w in p["amount_words"]})[:3]) + ")")
    ceil = [p for p in with_money if p["ceiling_words"]]
    if ceil:
        who = [w for w in SET_ELSEWHERE if w in low]
        return ("CEILING_ONLY",
                "every figure sits under wording that caps the fee rather than setting it ("
                + ", ".join(sorted({w for p in ceil for w in p["ceiling_words"]})[:3]) + ")"
                + (f"; the rate itself is set elsewhere ({', '.join(who[:3])})" if who else ""))
    return ("FEE_ADDRESSED_AMOUNT_UNCLASSIFIED",
            "a figure appears near fee language with neither a ceiling nor an amount marker around it — "
            "it is not classified here and must be read before use")


def build(out_path: str = OUT_PATH) -> dict:
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["districts"]
    findings, no_doc, multi = {}, [], []
    # EVERY document held for the district is read, not the first one that
    # happens to be on disk. Neches and Trinity Valleys holds two: the larger
    # one names no figure and the smaller one says "the Board adopts a
    # production Fee of $0.03 per 1,000 gallons". Reading only the first
    # reported that district as naming no amount, which was false.
    RANK = {"ADOPTED_IN_RULES": 0, "CEILING_ONLY": 1, "FEE_ADDRESSED_AMOUNT_UNCLASSIFIED": 2,
            "FEE_ADDRESSED_NO_AMOUNT": 3, "NOT_ADDRESSED": 4}
    for name, rec in sorted(docs.items()):
        read = []
        for d in (rec.get("documents") or []):
            if not d.get("url") or not os.path.exists(raw_path(name, d["url"])):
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
        read.sort(key=lambda r: (RANK.get(r["finding"], 9), -len(r["flat"])))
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
        findings[name] = {
            "district": name, "finding": finding, "why": why,
            "counties": rec.get("counties") or [],
            "source_url": chosen["url"],
            "document_sha1_8": hashlib.sha1(chosen["url"].encode()).hexdigest()[:8],
            "document_bytes": chosen.get("bytes"),
            "documents_held_and_read": len(read),
            "other_documents_read": [{"url": r["doc"]["url"], "finding": r["finding"]} for r in read[1:]],
            "passages": passages(flat),
            "hand_read": HAND_READ.get(name),
            "what_this_finding_is_not": (
                "the rules' own words about fees, not the district's current fee. Only an ADOPTED_IN_RULES finding "
                "carries a rate the rules themselves set; for every other finding the amount lives in a board order, "
                "resolution or fee schedule not held here. A ceiling is not a fee, and a fee is not a limit on "
                "production and not an entitlement to produce."),
        }
    by = {}
    for r in findings.values():
        by[r["finding"]] = by.get(r["finding"], 0) + 1
    today = _dt.date.today().isoformat()
    meta = {
        "version": VERSION, "retrieved": today,
        "source": ("the rules documents already downloaded by fetch_district_rules.py; nothing is fetched here and no "
                   "figure is taken from anywhere but a district's own rules text"),
        "districts_with_a_readable_rules_document": len(findings),
        "districts_without_one": len(no_doc), "districts_without_one_names": sorted(no_doc)[:40],
        "by_finding": dict(sorted(by.items(), key=lambda kv: -kv[1])),
        "finding_meanings": {
            "ADOPTED_IN_RULES": "the rules state the rate themselves",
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
        "districts_whose_documents_disagreed": multi,
        "how_more_than_one_document_is_handled": (
            "every rules document held for a district is read and classified, and the one that says the most about "
            "fees is kept — a document stating the rate over one stating a ceiling over one silent on fees. Where the "
            "documents disagreed, every finding is recorded in districts_whose_documents_disagreed so the choice is "
            "visible and can be overturned."),
        "limitations": [
            "This is a classification of what each district's RULES say about fees. It is not a price list and no "
            "district's current fee should be quoted from it unless that district's finding is ADOPTED_IN_RULES.",
            "A CEILING IS NOT A FEE. Three of the four districts read by hand state a maximum and set the actual rate "
            "by separate board action; a fourth states the rate. The four look almost identical to a text search.",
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
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "districts": findings}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.parse_args(argv)
    m = build()
    print(f"{m['districts_with_a_readable_rules_document']} districts with a readable rules document "
          f"({m['districts_without_one']} without): {m['by_finding']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

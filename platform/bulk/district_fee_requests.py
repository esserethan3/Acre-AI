#!/usr/bin/env python3
"""What still has to be ASKED about groundwater district production fees, and
the evidence that it has to be asked → data/water/district_fee_requests.json.

NOTHING HERE IS SENT. This module has no mailer, no address book and no
transport of any kind, by design. It prepares the question, the evidence behind
it and the record of what was already checked. Sending is a person's decision
and a person's act.

WHO IS ASKED, AND WHY ONLY THEM. Three passes narrowed the field:

  1. build_district_fees.py read the rules documents already held. Where the
     rules state the rate, there is nothing to ask.
  2. Where the rules name a fee but no figure, or name only a CEILING, the
     actual rate is in a board order, resolution or fee schedule — a document
     this repository does not hold.
  3. fetch_district_fee_docs.py then looked at each of those districts' own
     sites. Where the district publishes such a document itself, asking for it
     would be asking an office for a record it already publishes.

What is left is this file: the districts whose rules leave the rate elsewhere
AND whose own site did not show it. A request is warranted for those and for no
one else.

THE QUESTION PRESERVES THE DISTINCTIONS THAT MAKE THE ANSWER USEFUL. A
production fee and an export fee are different fees. A fee can differ by use
class, and the UNIT can differ with it — Mid-East Texas charges per acre-foot
for irrigation and per thousand gallons for everything else. An adopted rate has
an adopting instrument with an adoption date, and an effective date that is not
the same thing. A ceiling is not a fee. So the question asks for the adopted
amount, its unit as adopted, its use class, the instrument that adopted it, and
both dates — rather than "what is your fee".

NO CONTACT DETAILS ARE STORED. The district's own website is recorded because
it is already held; no recipient, no address, no named officer. Identifying who
receives a request is part of sending it.

A LATER LOOK DOES NOT UNDO AN EARLIER ONE (2026-11-11). A site that turns the
crawler away at a later look, by its robots.txt or by its answer, keeps on its
record what an earlier look saw there. Where that was a fee document, the
district is one that published its schedule on that day and no request is
needed for it; where that was a site read and showing none, the district still
leaves the prepared set, because whether it publishes one now is not known. A
notice of a hearing on a fee is named with the request it bears on: a fee in the
making is a reason to look again after the day the notice names, before anyone
is asked.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VERSION = "district-fee-requests-1"
DOCS = os.path.join(ROOT, "data", "water", "district_fee_docs.json")
FEES = os.path.join(ROOT, "data", "water", "district_fees.json")
OUT = os.path.join(ROOT, "data", "water", "district_fee_requests.json")

ASK = [
    "The production fee the district currently assesses: the amount, the unit exactly as adopted "
    "(per acre-foot, per thousand gallons, or otherwise), and the use class or classes it applies to.",
    "The export fee, if the district assesses one, on the same terms — it is a separate fee from the "
    "production fee and may carry a different unit.",
    "The instrument that adopted each: the board order, resolution or fee schedule, by number or title.",
    "The date that instrument was adopted, and the date the rate took or takes effect, where these differ.",
    "Whether any rate is scheduled to change, and on what date.",
]


def _ask_for(finding: str, f: dict) -> list[str]:
    """The questions for one district, led by what its rules already settle.

    Every one of these leads is a thing the rules THEMSELVES say, so the office
    is asked to confirm or complete rather than to repeat. Where the rules
    settle nothing, the standard questions stand on their own.
    """
    basis = f.get("charged_on")
    partial = f.get("rate_covers_only_some_use_classes")
    if partial:
        return [("The rules state a rate for one class of user only — " + str(partial) + ". Please give the rate "
                 "currently in force for every OTHER class, on the terms below.")] + list(ASK)
    if finding == "ADOPTED_IN_RULES" and basis == "EXPORT_OR_TRANSPORT":
        return [("The rules state a rate charged on water transported out of the district. That is an export fee, "
                 "and it is not the production fee. Please confirm the export rate is still in force, and give the "
                 "PRODUCTION fee separately — or confirm the district assesses none.")] + list(ASK)
    if finding == "DISCRETIONARY_RATE_IN_RULES":
        return [("The rules print a figure the district MAY assess rather than one it states it assesses. Please "
                 "say whether that figure is in force today, at what rate, and from what date.")] + list(ASK)
    if finding == "NOT_ADDRESSED":
        # NEVER PRESUPPOSE THE FEE. These rules say nothing about a production
        # fee, which is not evidence that the district assesses none — the rate
        # may sit in a board order the rules never mention. But asking "what is
        # your rate" of a district that may have none puts words in its mouth,
        # so the question is whether it assesses one, and "we do not" is
        # explicitly a complete answer.
        return [("The district's rules, as held here, do not provide for a production or export fee at all. Please "
                 "confirm whether the district assesses either. If it does not, saying so is a complete answer and "
                 "the questions below do not arise.")] + list(ASK)
    if finding == "FEE_ADDRESSED_AMOUNT_UNCLASSIFIED":
        return [("The rules appear to state a charge by volume that this reading could not classify as an adopted "
                 "rate or a ceiling. Please confirm whether it is the rate currently in force, and say which it "
                 "is.")] + list(ASK)
    return list(ASK)


def _later(d: dict) -> dict:
    """What a look made after the first adds to a request's evidence: a notice the site shows, and a later look
    that did not reach the site. Empty for a district with neither, so its request reads as it always did."""
    out: dict = {}
    notices = [{"url": x["url"], "label": x["label"]} for x in (d.get("notices") or [])]
    if notices:
        out["site_notices"] = notices
        out["what_a_notice_means_here"] = (
            "the district's site shows a notice whose name speaks of a fee. A notice is not a schedule and nothing "
            "in it is read as a fee; it says a fee may be in the making. Look at the site again after the day the "
            "notice names, before this request is made")
    missed = d.get("not_reached_at_a_later_look") or []
    if missed:
        out["not_reached_at_a_later_look"] = [m.get("looked_at") for m in missed]
        out["what_that_means_here"] = (
            "a later look did not reach the site, so the pages named here are as they were read on the day above")
    return out


DO_NOT_ASK = ("the district's rules document — it is already held and read here, and asking for it again "
              "would waste the office's time")


def build(out_path: str = OUT, today: str = "") -> dict:
    """`today` is the day the file says it was prepared: the day's own date unless the caller gives one, as a build
    from a look made on an earlier day does."""
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["districts"]
    with open(FEES, encoding="utf-8") as fh:
        fees = json.load(fh)["districts"]

    prepared, not_needed = {}, {}
    for name, d in sorted(docs.items()):
        f = fees.get(name) or {}
        finding = f.get("finding")
        if d["finding"] == "FEE_DOCUMENT_PUBLISHED":
            not_needed[name] = {
                "reason": "PUBLISHES_A_FEE_DOCUMENT_ITSELF",
                "why": ("the district's own site links a document naming a fee schedule, rate order or "
                        "fee-adopting resolution. Read that before asking anyone for anything"),
                "documents": [{"url": x["url"], "label": x["label"], "matched_in": x["matched_in"],
                               "name_says_proposed": x["name_says_proposed"],
                               "name_says_form": x["name_says_form"]} for x in d["documents"]],
            }
            continue
        if d["finding"] in ("SITE_UNREACHABLE", "SITE_REFUSED"):
            was = d.get("previously") or {}
            if was.get("finding") == "FEE_DOCUMENT_PUBLISHED" and was.get("documents"):
                not_needed[name] = {
                    "reason": "PUBLISHED_A_FEE_DOCUMENT_AT_AN_EARLIER_LOOK",
                    "why": ("at the look of " + str(was.get("looked_at")) + " the district's own site linked a "
                            "document naming a fee schedule, rate order or fee-adopting resolution. At the look of " +
                            str(d.get("looked_at")) + " this crawler did not read the site — " +
                            str(d.get("reason") or d["finding"]) + ". What was seen on the earlier day is kept, "
                            "dated; read that before asking anyone for anything"),
                    "seen_at_the_look_of": was.get("looked_at"),
                    "documents": [{"url": x["url"], "label": x["label"], "matched_in": x["matched_in"],
                                   "name_says_proposed": x["name_says_proposed"],
                                   "name_says_form": x["name_says_form"]} for x in was["documents"]],
                }
                continue
            not_needed[name] = {
                "reason": "NOT_YET_ESTABLISHED_THAT_ASKING_IS_NEEDED",
                "why": ("this crawler did not read the district's site — " + str(d.get("reason") or d["finding"]) +
                        ". A failed or refused fetch is not evidence that the district publishes nothing, and "
                        "must not become a records request on its own"),
            }
            if was.get("finding") == "REACHED_NO_FEE_DOCUMENT":
                not_needed[name]["an_earlier_look"] = {
                    "looked_at": was.get("looked_at"), "finding": "REACHED_NO_FEE_DOCUMENT",
                    "what_this_is": ("on that day the site was read and showed no fee document. Whether it shows "
                                     "one now is not known to this crawler, so the request prepared from that look "
                                     "is withdrawn until a person has looked at the site"),
                }
            continue
        prepared[name] = {
            "district": name,
            "counties": d.get("counties") or [],
            "website": d.get("website"),
            "status": "PREPARED_NOT_SENT",
            "recipient": None,
            "recipient_note": ("not recorded here. Identifying who receives a request is part of sending it, "
                               "which this module does not do"),
            "why_the_rate_is_not_already_known": {
                "rules_finding": finding,
                "figure_in_the_rules_unclassified": finding == "FEE_ADDRESSED_AMOUNT_UNCLASSIFIED",
                # WHAT THE RULES DO SETTLE CHANGES WHAT IS WORTH ASKING. A
                # district whose rules state an EXPORT rate has answered half
                # the question already, and one whose rules state a rate for a
                # single use class has answered it for that class only.
                "rules_charge_figures_on": f.get("charged_on"),
                "rate_covers_only_some_use_classes": f.get("rate_covers_only_some_use_classes"),
                "rules_say": f.get("why"),
                "rules_document": f.get("source_url"),
                "site_finding": d["finding"],
                "site_pages_read": [p.get("url") for p in (d.get("pages") or [])],
                "site_page_budget": d.get("page_budget"),
                "looked_at": d.get("looked_at"),
                **_later(d),
            },
            # A district whose rules DO show a per-volume figure gets a different
            # first question. Asking "what is your rate" when the rulebook
            # already prints one wastes the office's time and invites a
            # contradiction; asking it to confirm what is printed does not. What
            # it is asked to confirm depends on what its rules actually settled,
            # so the four shapes are asked four different things.
            # A district the fee store does not carry has no finding, and gets the standard questions.
            "ask": _ask_for(finding or "", f),
            "do_not_ask_for": DO_NOT_ASK,
            "what_an_answer_would_settle": (
                "it would move this district from 'the rules provide for a fee and the amount is set "
                "elsewhere' to an adopted amount with a unit, a use class, an adopting instrument and a "
                "date — which is the difference between knowing a fee exists and knowing what it is"),
        }

    ceilings = [n for n, r in prepared.items()
                if r["why_the_rate_is_not_already_known"]["rules_finding"] == "CEILING_ONLY"]
    meta = {
        "version": VERSION, "prepared": today or _dt.date.today().isoformat(),
        "districts_prepared": len(prepared),
        "districts_not_needed": len(not_needed),
        "counties_covered": len({c for r in prepared.values() for c in r["counties"]}),
        "by_rules_finding": {k: sum(1 for r in prepared.values()
                                    if r["why_the_rate_is_not_already_known"]["rules_finding"] == k)
                             for k in sorted({r["why_the_rate_is_not_already_known"]["rules_finding"]
                                              for r in prepared.values()})},
        "ceiling_only_districts": ceilings,
        "nothing_is_sent": ("this module has no mailer, no address book and no transport. It prepares "
                            "questions and evidence. Sending is a person's decision and a person's act"),
        "limitations": [
            "NOTHING HERE HAS BEEN SENT, and nothing in this file records a sending. Every entry is "
            "PREPARED_NOT_SENT.",
            "A PREPARED REQUEST IS NOT A FEE. This file contains no rate for any district. It contains the "
            "question that would establish one.",
            "The evidence that asking is warranted is bounded by what was read: the district's rules "
            "document as held, and at most a handful of pages of its own website. A district may publish its "
            "fee schedule somewhere neither pass looked.",
            "A district whose site could not be read, or which declined to serve this crawler, is NOT in the "
            "prepared set. A failed fetch is this crawler's limitation and is not evidence about the "
            "district, so it must not turn into a request.",
            "A SITE THAT TURNS THE CRAWLER AWAY AT A LATER LOOK keeps what an earlier look saw: a fee document "
            "seen then is named with its day (PUBLISHED_A_FEE_DOCUMENT_AT_AN_EARLIER_LOOK), and a site read "
            "then and showing none leaves the prepared set until a person has looked at it.",
            "A NOTICE IS NOT A SCHEDULE. A request whose district's site shows a notice of a hearing on a fee "
            "names the notice, because a fee in the making is a reason to look again before asking.",
            "No recipient, address or named officer is stored for any district. Only the district's own "
            "website, which was already held.",
            "A CEILING IS NOT A FEE: where the rules state only a maximum, the prepared question asks for the "
            "adopted amount and does not treat the ceiling as one.",
            "FOUR DISTRICTS' RULES DO SHOW A CHARGE BY VOLUME that this reading could not classify as an adopted "
            "rate or a ceiling. They are still prepared, because an unclassified figure is not a known rate, but "
            "their first question asks the district to CONFIRM what its rules already print rather than to supply "
            "something it has not withheld.",
        ],
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "prepared": prepared, "not_needed": not_needed}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.parse_args(argv)
    m = build()
    print(f"{m['districts_prepared']} requests prepared and NOT sent across {m['counties_covered']} counties; "
          f"{m['districts_not_needed']} districts need none ({m['by_rules_finding']}) → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

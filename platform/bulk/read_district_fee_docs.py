#!/usr/bin/env python3
"""Read the fee schedules the districts publish → data/water/district_fee_schedules.json.

The stage this closes. fetch_district_fee_docs.py answered the cheap question —
does the district PUBLISH its fee schedule — and found 41 candidate documents
across 25 districts. It deliberately stopped there: "Nothing here is downloaded
or read, so that naming is the only evidence." So the store says a document
named like a fee schedule exists at a URL, and says nothing about the rate. This
downloads those documents and reads them.

WHY THAT MATTERS. build_district_fees.py could settle a production rate from the
rules of only FOUR districts out of 71 with a readable rulebook. Thirty-nine
provide for a fee and name no figure, because the figure lives in a separately
adopted fee schedule or board order — a different document from the rulebook.
That document is where "what would this district charge for the water" is
actually answered, and for 25 districts it is published.

THE RULEBOOK RULE IS KEPT, AND IT IS NOT ENOUGH. build_district_fees.py's
classifier is imported unchanged and its verdict is published on every document,
because a reading that changes with the reader is worthless. But it was written
for RULES, and its amount markers are sentence lead-ins — "the fee shall be",
"adopts a production fee of". A fee schedule is a TABLE. Barton Springs prints
"C. Production Fees $0.17 per 1,000 gallons ... $0.37 per 1,000 gallons ...",
four adopted rates by permit class, under a heading and with no lead-in sentence
anywhere, and the rulebook rule reads that as a figure under neither kind of
wording: unclassified and unusable. So a SECOND reading is made here, for
schedules only, and BOTH are published:

  the schedule reading   every volume-priced figure the document states, with
                         the words leading into it and the clause it applies to.
                         It uses build_district_fees.py's own MONEY pattern, so
                         only a figure priced per acre-foot, per thousand gallons
                         or per gallon can ever be read as a rate — a flat $500
                         application fee cannot reach it however it is labelled.
  the rulebook reading   what the imported classifier said, kept beside it under
                         what_the_rulebook_rule_said, so the two stores stay
                         comparable and a disagreement between them is visible
                         rather than resolved silently.

THE CEILING RULE SURVIVES BOTH. A figure whose lead-in says "shall not exceed"
is a ceiling in the schedule reading exactly as in the rulebook one, and a
document whose every figure is a ceiling is CEILING_ONLY, not a rate.

A DISTRICT USUALLY HAS MORE THAN ONE RATE. Barton Springs charges four different
production rates by permit class. Publishing one number as "the" rate would be
false, so every figure is published with what it applies to, and the store
counts them rather than collapsing them.

WHAT A DOCUMENT'S NAME ALREADY TOLD US IS CARRIED THROUGH, NOT RE-DECIDED:

  name_says_proposed   Kinney County publishes a "Proposed Fee Schedule". A
                       proposal is not an adopted fee, so whatever figure is in
                       it is published under PROPOSED_NOT_ADOPTED and never as
                       this district's rate.
  name_says_form       Brazoria publishes a "Production Fee and Export Billing
                       Form". A form is not a schedule of rates. It is read
                       anyway — a billing form often prints the rate it bills —
                       but the finding says what the document is.

AND WHAT THE READING CANNOT SETTLE IS SAID PLAINLY. A fee schedule with no
effective date printed on it is a rate with no date, not a current rate; a
document that is a scan carries no text to read and is recorded as needing OCR
rather than as a district with no fee — and with --ocr it IS read, into
rates_seen_in_the_ocr_text, which is never this district's rate; a district publishing several schedules
keeps all of them, newest first by the date each one states, because a
superseded schedule is evidence of what changed and when.

Disk and courtesy: one document at a time with a pause, a size ceiling, and the
bytes kept under data/water/raw/district_fee_docs/ (gitignored, never in git).
No form is submitted and no access control is worked around; a refusal is
recorded as a refusal. A document the locator found disallowed is not asked
for, and from 2026-11-12 each host's robots.txt is asked again before its
documents are (robotsrule.py): one it does not allow today is NOT_FETCHED, and
a redirect into one is not followed.

READ BY A PERSON (2026-11-14). What OCR found in a scan points a person at a page and is never a rate. So the person
reads the page: every scanned schedule the store held was rendered and read by eye, and the two Word documents were
read from LibreOffice Writer's text of them. Each reading is in data/water/district_fee_hand_read.yaml, keyed by the
sha256 of the exact bytes read, with every figure's page and the words it was read from. A document whose bytes match
one is given the person's figures, held to this module's own rule as a text reading is (a ceiling is not a rate, a
penalty is not a price, only a figure priced by volume is a rate), and keeps the OCR's figures beside them as they
were. A document whose bytes have changed is not matched, and is read as any other. A district's order that its own
later order replaced (Hemphill County's export fee orders, one a fiscal year) is kept and never stands first.

A TEXT DOCUMENT IS READ BY A PERSON TOO, WHERE THE TEXT READING GETS IT WRONG (2026-12-13). Brazos Valley GCD's fee
schedule comes in a board packet's item: a memorandum, a resolution, the schedule. The text reading took the act's
initial fee, recited in the resolution, as a rate, and passed over every figure the schedule prices "/1000 gals.". A
person's reading replaces its figures as it replaces OCR's, and of the text reading it keeps the figures alone
(figures_the_text_reading_took): the passages around them are the document's running text, and a packet's runs through
signature lines and a table of permit holders. Where a district has adopted a later schedule whose own text is not
posted, the reading says so (adopted_since) and districtfees.py prints it beside the figures.

Usage:
  python3 platform/bulk/read_district_fee_docs.py --build [--limit N]
                          [--pause 1.0] [--only NAME] [--refetch] [--ocr]
  python3 platform/bulk/read_district_fee_docs.py --hand-read     # the readings into the store as it stands
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

import storeio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_district_fees as _fees
import ocr_mgmt_plans as _ocr
import robotsrule                                                          # noqa: E402

import refusalrecord                                                          # noqa: E402
from build_district_rule_docs import PAUSE_S, UA                         # noqa: E402

VERSION = "district-fee-schedules-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS = os.path.join(ROOT, "data", "water", "district_fee_docs.json")
OUT = os.path.join(ROOT, "data", "water", "district_fee_schedules.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "district_fee_docs")
HAND_READ_PATH = os.path.join(ROOT, "data", "water", "district_fee_hand_read.yaml")

MAX_MB = 25.0            # a fee schedule is a few pages; anything larger is not one
FREE_FLOOR_MB = 600.0    # stop rather than fill the disk
MIN_CHARS_PER_PAGE = 100.0   # the same density fetch_district_mgmt_plans.py uses
TIMEOUT_S = 60

# A DATE A DOCUMENT STATES ABOUT ITSELF. Deliberately anchored on a word that
# makes the date the DOCUMENT'S date: a fee schedule is full of dates — payment
# deadlines, reporting periods, fiscal years — and a bare date near the top is
# as likely to be a due date as an effective one. Two more things it must get
# right, Two things it must get right, both
# learned from real schedules:
#
#   The comma may have no space after it. Evergreen prints "Effective August
#   21,2026 to September 30, 2027". A pattern requiring whitespace after the
#   comma skips the first date and takes the SECOND, which turned the end of the
#   schedule's validity into its effective date -- a document published in 2026
#   reading as effective in 2027.
#
#   A range is two dates and they mean different things. The first is when the
#   schedule took effect, the second when it stops, and only the first is the
#   effective date. The second is kept beside it as `until`, not instead of it.
_DAY = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)" \
       r"\s+\d{1,2}(?:\s*,\s*|\s+)(?:19|20)\d{2}|\d{1,2}/\d{1,2}/(?:19|20)\d{2}"
_DATED = re.compile(r"\b(effective|adopted|approved|amended|revised|effective\s+date)\b[^.\n]{0,40}?"
                    r"\b(" + _DAY + r")(?:\s*(?:to|through|[-\u2013\u2014])\s*(" + _DAY + r"))?",
                    re.I)
_FISCAL = re.compile(r"\b(?:FY|fiscal\s+year)\s*[-\s]?((?:19|20)?\d{2})(?:\s*[-/]\s*((?:19|20)?\d{2}))?", re.I)


def _tool_version(argv: list) -> str:
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=30)
    except (subprocess.SubprocessError, OSError):
        return ""
    for line in (r.stdout + "\n" + r.stderr).splitlines():
        if line.strip():
            return line.strip()
    return ""


def _ocr_engine() -> str:
    return _tool_version(["tesseract", "--version"]) if shutil.which("tesseract") else ""


def _free_mb(path: str) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


def looks_like_pdf(body: bytes) -> bool:
    return body[:5] == b"%PDF-"


def kind_of(body: bytes) -> str:
    """What the bytes actually are, from the bytes — never from the extension."""
    if looks_like_pdf(body):
        return "pdf"
    if body[:2] == b"PK":
        return "zip-based office document (docx/xlsx)"
    if body[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        return "legacy office document (doc/xls)"
    head = body[:600].lower()
    if b"<html" in head or b"<!doctype html" in head:
        return "html page"
    return "unrecognised"


def fetch(session, url: str) -> dict:
    """One document's bytes, or why not. Nothing is retried and nothing is forced. A redirect a guarded session did
    not follow (robotsrule.guard) is why not, and its target was never requested."""
    try:
        r = session.get(url, timeout=TIMEOUT_S, stream=True, allow_redirects=True)
    except Exception as e:                                   # noqa: BLE001 - the reason is the record
        return {"ok": False, "why": f"{type(e).__name__}: {e}"[:200], "status": None}
    to = robotsrule.barred_redirect(r)
    if to:
        return {"ok": False, "status": r.status_code,
                "why": f"it redirects to {to}, which its host's robots.txt does not let this reader fetch; that address was not requested"}
    if r.status_code != 200:
        return {"ok": False, "why": f"the host answered HTTP {r.status_code}", "status": r.status_code}
    cap, body = int(MAX_MB * 1e6), b""
    for chunk in r.iter_content(1 << 16):
        body += chunk
        if len(body) > cap:
            return {"ok": False, "status": 200,
                    "why": f"over the {MAX_MB:.0f} MB ceiling this pass keeps for a fee schedule; "
                           "a document that large is not a schedule of rates and was not downloaded whole"}
    return {"ok": True, "status": 200, "body": body, "final_url": r.url}


def describes_itself_as(path: str) -> str:
    """What a document's own property stream says it is, via file(1).

    A Word document carries its title, page count and word count inside it. When
    the converter cannot open it, that is still the document telling us what it
    is, and recording it is better than recording nothing: Fayette's says
    "DEPOSITS AND FEE SCHEDULE", two pages, 378 words.
    """
    if not shutil.which("file"):
        return ""
    try:
        r = subprocess.run(["file", "-b", path], capture_output=True, text=True, timeout=30)
    except (subprocess.SubprocessError, OSError):
        return ""
    # A document's property stream can name the PERSON who last saved it. The
    # district is the author worth recording; an individual's name is not
    # evidence about water and is dropped rather than stored.
    kept = [c for c in " ".join(r.stdout.split()).split(", ")
            if not re.match(r"\s*(Last Saved By|Author)\s*:", c) or "District" in c]
    return ", ".join(kept)[:400]


def office_to_text(path: str, work: str) -> str:
    """Text from a Word or Excel document, through LibreOffice.

    Fayette County publishes its deposit-and-fee schedule as a Word 97 .doc, and
    the first version of this pass stopped at "not a PDF" and recorded it as
    unread. A .doc is a document, not an obstacle. THIS IS NOT OCR — the
    characters come out of the file rather than out of a picture of it — so the
    text carries the same confidence as a PDF's own text layer, and the store
    says which converter produced it either way.

    IT DID NOT WORK WHERE THE STORE WAS BUILT, AND THE REASON WAS RECORDED RATHER
    THAN GUESSED AT. soffice was on the PATH, but LibreOffice was installed without
    its Writer component — /usr/lib/libreoffice/share/registry/ held pdfimport.xcd
    and no writer.xcd — so it answered "source file could not be loaded" for a file
    that file(1) reads as a valid Word 97 document. Nothing here scrapes the binary
    instead: a garbled digit in a fee schedule is a wrong price for water, and a
    document nobody could read is a better record than a number nobody can trust.
    On 2026-11-14 a machine with Writer converted Fayette's and Bluebonnet's Word
    schedules, and a person read the text (district_fee_hand_read.yaml).
    """
    if not shutil.which("soffice"):
        return ""
    out = os.path.join(work, "office")
    os.makedirs(out, exist_ok=True)
    env = dict(os.environ, HOME=work)
    try:
        subprocess.run(["soffice", "--headless", "--norestore", "--convert-to", "txt:Text",
                        "--outdir", out, path],
                       capture_output=True, timeout=240, env=env)
    except (subprocess.SubprocessError, OSError):
        return ""
    stem = os.path.splitext(os.path.basename(path))[0]
    made = os.path.join(out, stem + ".txt")
    if not os.path.exists(made):
        return ""
    with open(made, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def to_text(path: str) -> tuple[str, int]:
    """Text and page count from a PDF. Empty text means no text layer."""
    pages = 0
    if shutil.which("pdfinfo"):
        try:
            info = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=60)
            m = re.search(r"^Pages:\s+(\d+)", info.stdout, re.M)
            pages = int(m.group(1)) if m else 0
        except (subprocess.SubprocessError, OSError, ValueError):
            pages = 0
    if not shutil.which("pdftotext"):
        return "", pages
    txt = path + ".txt"
    try:
        subprocess.run(["pdftotext", "-layout", path, txt], capture_output=True, timeout=300)
    except (subprocess.SubprocessError, OSError):
        return "", pages
    if not os.path.exists(txt):
        return "", pages
    with open(txt, encoding="utf-8", errors="replace") as fh:
        return fh.read(), pages


def dates_in(text: str) -> dict:
    """Dates the document states ABOUT ITSELF, with the word that makes them so."""
    out, seen = [], set()
    for m in _DATED.finditer(text):
        word, when = m.group(1).lower(), " ".join(m.group(2).split())
        if (word, when) in seen:
            continue
        seen.add((word, when))
        rec = {"word": word, "date": when}
        if m.group(3):
            rec["until"] = " ".join(m.group(3).split())
            rec["a_range_is_two_dates"] = ("the document states a period. The date above is when the schedule "
                                           "took effect; `until` is when it stops, and a schedule read after "
                                           "that date may have been replaced")
        out.append(rec)
    fy = [" ".join(m.group(0).split()) for m in _FISCAL.finditer(text)]
    return {"stated_dates": out[:8], "fiscal_years_named": sorted(set(fy))[:6],
            "a_date_in_a_fee_schedule_is_not_automatically_its_effective_date": (
                "these are the dates the document prints beside a word like effective, adopted or amended. "
                "A schedule that prints none has no stated effective date here, and its rate is a rate "
                "without a date rather than a current one")}


# A money figure the PDF's text layer split at its decimal point. Barton Springs'
# FY25 schedule prints one of its four production rates as "$0. 37 per 1,000
# gallons" — the space is an artifact of how the text was laid out, not
# something the district wrote — and the rate pattern, which requires the digits
# to follow the point, does not see it. Mending is deliberately narrow: the
# digits are rejoined ONLY when a "per" or "/" follows, so this cannot invent a
# rate. Whether the unit after that "per" makes the figure a price for WATER is
# still decided by build_district_fees.py's MONEY pattern, untouched.
_SPLIT_CENTS = re.compile(r"(\$\s?\d[\d,]*)\.\s+(\d{1,2})(?=\s*\)?\s*(?:per|/))")
# Any figure priced per SOMETHING. Used only to count what the rate pattern did
# not take, so the pattern's cost is visible rather than assumed. Most of these
# are correct refusals -- a fee per well or per application is a real charge and
# is not the price of water -- and that is exactly why they are listed.
_PRICED_ANYTHING = re.compile(r"\$\s?[\d,. ]{1,12}\)?\s*(?:per|/)\s*[A-Za-z0-9,()\-. ]{0,30}", re.I)


# A FIGURE CHARGED FOR DOING SOMETHING WRONG IS NOT THE PRICE OF WATER. Medina
# County's fee schedule states "$500.00 per acre-foot for each acre-foot of
# groundwater withdrawn in excess of the amount authorized in an operating
# permit". That is an excess-pumpage charge, and reading it as this district's
# production rate would tell a buyer that permitted water costs five hundred
# dollars an acre-foot. It is kept -- overproduction costing $500 an acre-foot
# is worth knowing -- and it is kept APART.
#
# THE WORDS THAT DECIDE ARE THE ONES LEADING INTO THE FIGURE, exactly as
# build_district_fees.py already found for ceilings. The first version of this
# searched the clause AFTER the figure too, and in a compact fee-schedule table
# the NEXT row's label lands inside that window: Bluebonnet's production fee of
# $0.07 per 1,000 gallons is followed immediately by "Excess Pumpage Fee $0.10",
# and Pecan Valley's $1 per acre-foot for domestic-agricultural use is followed
# by "Late Fee". Both real production rates were flagged as penalties and both
# districts lost their rate. Reading only the lead-in gets all of them right,
# including Medina, whose figure is led into by "6. Excess Pumpage Fee."
PENALTY_WORDS = ("excess pumpage", "in excess of", "excess of the amount", "penalty", "penalties",
                 "fine of", "violation", "unauthorized", "unauthorised", "late report",
                 "late fee", "failure to")


# ...AND ONLY THE LABEL ABUTTING THE FIGURE. Reading the whole 130-character
# lead-in was still too wide by one case: Bluebonnet's TRANSPORT fee of $0.206
# is led into by "...the excess pumpage fee is effective for water pumpage after
# December 1, 2010. Transport Fee", so a sentence about a different fee two
# clauses earlier made an export rate read as a penalty. In a fee-schedule table
# the row's own label sits immediately before its figure, and that is the only
# place a penalty word may count.
PENALTY_LABEL_CHARS = 45


def penalty_words_in(words: str) -> list:
    low = str(words or "")[-PENALTY_LABEL_CHARS:].lower()
    return [w for w in PENALTY_WORDS if w in low]


def penalty_words_in_anywhere(words: str) -> list:
    low = str(words or "").lower()
    return [w for w in PENALTY_WORDS if w in low]


def basis_of(words: str) -> str:
    """What a figure is charged on, from the words around it."""
    low = words.lower()
    ex = any(w in low for w in _fees.EXPORT_BASIS)
    pr = any(w in low for w in _fees.PRODUCTION_BASIS)
    if ex and pr:
        return "BOTH_APPEAR"
    if ex:
        return "EXPORT_OR_TRANSPORT"
    if pr:
        return "PRODUCTION_OR_WITHDRAWAL"
    return "UNSTATED_HERE"


def rates_in(flat: str) -> list:
    """Every volume-priced figure the schedule states, with what it applies to.

    The figure alone is not the record. "$0.37 per 1,000 gallons" means nothing
    without "for annual permitted pumpage ... by a new Class D Conditional
    Permit", so the clause after the figure is kept, and so are the words
    leading into it, which are what decide whether the figure is a rate or a
    ceiling.
    """
    flat = _SPLIT_CENTS.sub(r"\1.\2", flat)
    out = []
    for m in _fees.MONEY.finditer(flat):
        a = max(0, m.start() - _fees.DECIDE_BEFORE)
        lead = flat[a:m.start()]
        after = flat[m.end():m.end() + 260]
        ceiling = [w for w in _fees.CEILING_MARKERS if w in lead.lower()]
        pen = penalty_words_in(lead)
        # THE VERDICT COMES FROM THE LEAD-IN; THE NEIGHBOURING WORDS ARE STILL
        # RECORDED. Reading the clause AFTER a figure as a verdict broke tables,
        # where the next row's label lands there. But four Coastal Bend
        # districts state their surcharge as prose -- "$500.00 per acre-foot of
        # groundwater produced in a calendar year IN EXCESS OF the annual
        # production limit" -- and there the qualifier follows the figure. So
        # the rule keeps its scope and the words it could not see are published
        # beside it, for a reader rather than for the classifier.
        after_words = penalty_words_in_anywhere(after)
        out.append({"figure": " ".join(m.group(0).split()),
                    "penalty_words_after_the_figure": after_words,
                    "what_that_means": ("words the clause AFTER this figure uses. They are not the finding: "
                                        "is_a_penalty is decided from the label leading into the figure, "
                                        "because reading past it misreads a table. Where they appear, read "
                                        "the passage before treating the figure as a price for permitted "
                                        "water") if after_words else "",
                    "applies_to": " ".join(after.split())[:220],
                    "lead_in": " ".join(lead.split())[-150:],
                    "basis": basis_of(lead + " " + after),
                    "is_a_ceiling": bool(ceiling),
                    "ceiling_words": ceiling,
                    "is_a_penalty": bool(pen),
                    "penalty_words": pen})
    return out


def finding_of(rates: list) -> tuple[str, str]:
    """The schedule reading's verdict on a document's volume-priced figures, and why: the rule read_one applies to a
    document's text, and the rule a person's figures are held to (with_hand_reading)."""
    priced = [r for r in rates if not r["is_a_ceiling"] and not r["is_a_penalty"]]
    penalties = [r for r in rates if r["is_a_penalty"] and not r["is_a_ceiling"]]
    if rates and priced:
        return "SCHEDULE_STATES_RATES", (
            f"{len(priced)} volume-priced figure(s) stated as a price for water, each kept with the "
            "clause it applies to"
            + (f"; {len(rates) - len(priced) - len(penalties)} are ceilings" if
               len(rates) - len(priced) - len(penalties) else "")
            + (f"; {len(penalties)} charge overproduction or a late filing and are marked as penalties, "
               "not as the price of permitted water" if penalties else ""))
    if penalties and not [r for r in rates if not r["is_a_ceiling"]]:
        return "ONLY_PENALTY_RATES", ("every volume-priced figure here charges overproduction or a late filing. What "
                                      "the district charges for PERMITTED water is not in this document")
    if penalties:
        return "ONLY_PENALTY_RATES", ("the volume-priced figures here are penalties and ceilings. What the district "
                                      "charges for PERMITTED water is not stated in this document")
    if rates:
        return "CEILING_ONLY", ("every volume-priced figure in this document sits behind ceiling wording. A maximum is "
                                "not a rate, and the rate is set somewhere this document does not state")
    return "NO_VOLUME_PRICED_FIGURE", ("the document carries no figure priced per acre-foot, per thousand gallons or per "
                                       "gallon. Flat application and permit fees are not a price for water and are not "
                                       "read as one")


_HAND_READINGS: dict = {}


def hand_readings() -> dict:
    """{sha256 of the bytes read: a person's reading}, from HAND_READ_PATH; {} where it is not held."""
    if "documents" not in _HAND_READINGS:
        got = {}
        if os.path.exists(HAND_READ_PATH):
            import yaml
            with open(HAND_READ_PATH, encoding="utf-8") as fh:
                got = (yaml.safe_load(fh) or {}).get("documents") or {}
        _HAND_READINGS["documents"] = got
    return _HAND_READINGS["documents"]


# What a person's reading replaces in a document's record. Everything else is kept as it was read: the bytes, the
# file, the converter, the OCR and the figures OCR saw.
_HAND_REPLACES = ("rates", "rates_stated", "penalty_rates_stated", "stated_dates", "charged_on", "bases_stated",
                  "finding", "why", "what_the_reading_found", "how_the_finding_is_made", "read_by_hand",
                  "stated_dates_seen_in_the_ocr_text", "passages", "priced_figures_not_read_as_a_volume_rate",
                  "what_that_list_is", "figures_the_text_reading_took", "what_those_figures_are")
# What a person's reading leaves of a text reading it replaces: the figures that reading took and how it marked each,
# bare. Its passages are the document's running text around each figure, and are not kept (the module's head says why).
TEXT_TOOK = ("the volume-priced figures the text reading took from this document before a person read it, and how it "
             "marked each. They are kept bare, so the two readings can be compared; the passages that reading kept "
             "around them are not kept, and a person's reading quotes the words each figure was read from")


def with_hand_reading(rec: dict) -> dict:
    """The document's record with a person's reading of its exact bytes in it, where one is held; else the record as it
    was. Each figure is found in the words the person read it from, or nothing is published from the reading.

    The figures are held to finding_of, as a text reading's are, so a person's surcharge is a penalty and a person's
    ceiling a ceiling. The OCR's figures stay where they were, under rates_seen_in_the_ocr_text, and what the reading
    replaced is kept under read_by_hand. Applying it twice gives the same record."""
    h = hand_readings().get(rec.get("sha256") or "")
    if not h or h.get("url") != rec.get("url"):
        return rec
    had = rec.get("read_by_hand") or {}
    before = had.get("finding_before_this_reading") or rec.get("finding") or ""
    why_before = had.get("why_before_this_reading") or rec.get("why") or ""
    ocr_dates = (rec.get("stated_dates_seen_in_the_ocr_text") if had
                 else rec.get("stated_dates") if before == "SCHEDULE_SCAN_READ_BY_OCR" else None)
    took = (rec.get("figures_the_text_reading_took") if had else
            [{k: r.get(k) for k in ("figure", "basis", "is_a_ceiling", "is_a_penalty")} for r in rec.get("rates") or []]
            if "passages" in rec else None)
    rates = []
    for r in h.get("rates") or []:
        words = " ".join(str(r["as_printed"]).split())
        i = words.find(r["figure"])
        if i < 0:
            raise ValueError(f"{h.get('district')}: {r['figure']!r} is not in the words it was read from")
        rates.append(dict({"figure": r["figure"], "applies_to": words[i + len(r["figure"]):].strip()[:220],
                           "lead_in": words[:i].strip()[-150:], "basis": r["basis"],
                           "is_a_ceiling": bool(r.get("is_a_ceiling")), "ceiling_words": list(r.get("ceiling_words") or []),
                           "is_a_penalty": bool(r.get("is_a_penalty")), "penalty_words": list(r.get("penalty_words") or []),
                           "read_by": "a person"}, **({"page": r["page"]} if r.get("page") else {})))
    finding, why = finding_of(rates)
    priced = [r for r in rates if not r["is_a_ceiling"] and not r["is_a_penalty"]]
    bases = sorted({r["basis"] for r in priced})
    out = {k: v for k, v in rec.items() if k not in _HAND_REPLACES}
    out["rates"] = rates
    out["rates_stated"] = len(rates)
    out["penalty_rates_stated"] = sum(1 for r in rates if r["is_a_penalty"] and not r["is_a_ceiling"])
    out["stated_dates"] = [dict(d) for d in h.get("stated_dates") or []]
    if ocr_dates is not None:
        out["stated_dates_seen_in_the_ocr_text"] = ocr_dates
    if took is not None:
        out["figures_the_text_reading_took"] = took
        out["what_those_figures_are"] = TEXT_TOOK
    out["charged_on"] = (bases[0] if len(bases) == 1 else "BOTH_APPEAR") if priced else "NO_FIGURE_TO_CHARGE"
    if priced:
        out["bases_stated"] = bases
    said = f"read by a person on {h['read_on']}, {h['how']}: "
    if out.get("name_says_proposed"):
        out["finding"] = "PROPOSED_NOT_ADOPTED"
        out["what_the_reading_found"] = finding
        out["why"] = (said + "the document names itself a proposal, so no figure in it is this district's adopted rate. "
                      f"The reading found {finding} and that is kept beside the finding, not published as a rate")
    else:
        out["finding"] = finding
        out["why"] = said + why + (f". Its place was taken by {h['replaced_by']}, and it is kept as what was charged "
                                   "before" if h.get("replaced_by") else "")
    out["how_the_finding_is_made"] = (
        "by a person reading the document (read_by_hand), each figure then held to finding_of, the rule a text reading "
        "is held to: a ceiling is not a rate, a penalty is not a price, and only a figure priced by volume is a rate")
    out["read_by_hand"] = {k: h[k] for k in ("read_on", "how", "pages_read", "what_it_is", "basis_read_from_the_rules",
                                             "statute_recited", "not_a_rate", "replaced_by", "adopted_since")
                           if h.get(k)}
    out["read_by_hand"].update(finding_before_this_reading=before, why_before_this_reading=why_before,
                               kept_in="data/water/district_fee_hand_read.yaml, under this document's sha256")
    return out


def read_one(session, district: str, doc: dict, pause: float, refetch: bool, ocr: bool = False, robots=None) -> dict:
    """One document read as its bytes allow, then a person's reading of those bytes put in it where one is held."""
    return with_hand_reading(_read_one(session, district, doc, pause, refetch, ocr, robots))


def _read_one(session, district: str, doc: dict, pause: float, refetch: bool, ocr: bool = False, robots=None) -> dict:
    url = doc["url"]
    rec = {"url": url, "label": doc.get("label", ""), "found_on": doc.get("found_on", ""),
           "name_says_proposed": bool(doc.get("name_says_proposed")),
           "name_says_form": bool(doc.get("name_says_form")),
           "years_in_name": doc.get("years_in_name") or []}
    if doc.get("disallowed_by_robots"):
        rec.update({"finding": "NOT_FETCHED",
                    "why": "the site's robots.txt disallows this document to crawlers. It is named on a page that may be "
                           "read, and it is not asked for"})
        return rec
    name = hashlib.sha1(url.encode()).hexdigest()[:12]
    path = os.path.join(RAW, f"{re.sub(r'[^a-z0-9]+', '-', district.lower())[:50]}--{name}.pdf")
    if _free_mb(RAW) < FREE_FLOOR_MB:
        rec.update({"finding": "NOT_FETCHED",
                    "why": f"free disk is {_free_mb(RAW):.0f} MB, under the {FREE_FLOOR_MB:.0f} MB floor"})
        return rec
    if refetch or not os.path.exists(path):
        if robots is not None and not robots.allows(url):
            rec.update({"finding": "NOT_FETCHED", "why": robots.why_not(url)})
            return rec
        time.sleep(robots.wait(url, pause) if robots is not None else pause)
        got = fetch(session, url)
        if not got.get("ok"):
            rec.update({"finding": "NOT_FETCHED", "status": got.get("status"), "why": got["why"]})
            return rec
        body = got["body"]
        kind = kind_of(body)
        rec["bytes"] = len(body)
        rec["sha256"] = hashlib.sha256(body).hexdigest()
        rec["final_url"] = got.get("final_url", url)
        # WHAT ARRIVED IS DECIDED BY THE FILE'S OWN MAGIC BYTES, never by the
        # address's extension or by a content-type header. A .pdf link that
        # answers an HTML page is a page, and reading it as a PDF is how a 404
        # becomes a document with no text that then reads as "a scan needing
        # OCR".
        if "office document" in kind:
            path = os.path.splitext(path)[0] + (".doc" if kind.startswith("legacy") else ".docx")
        elif kind != "pdf":
            rec.update({"finding": "NOT_A_DOCUMENT", "what_arrived": kind,
                        "why": f"the bytes at {url.rsplit('/', 1)[-1][:60]} are {kind}, read from the "
                               "file's own magic bytes rather than from a header or the address. There is "
                               "nothing here to read as a fee schedule"})
            return rec
        with open(path, "wb") as fh:
            fh.write(body)
    else:
        rec["bytes"] = os.path.getsize(path)
        with open(path, "rb") as fh:
            rec["sha256"] = hashlib.sha256(fh.read()).hexdigest()
        rec["from_cache"] = True
    rec["file"] = os.path.relpath(path, ROOT)

    if path.lower().endswith((".doc", ".docx", ".xls", ".xlsx")):
        work = os.path.join(RAW, "_convert")
        os.makedirs(work, exist_ok=True)
        text, pages = office_to_text(path, work), 0
        rec["converted_by"] = "LibreOffice headless, txt:Text — the characters come out of the file"
        if not text.strip():
            rec.update({"finding": "NOT_CONVERTED",
                        "the_document_describes_itself_as": describes_itself_as(path),
                        "why": "LibreOffice is the converter for a Word or Excel document and it produced no "
                               "text: it is installed here without its Writer component, so it cannot open "
                               "one. The document itself is valid and is retained; what it says about itself "
                               "is recorded beside this, and a person can read it. Nothing scrapes the binary "
                               "instead — a garbled digit in a fee schedule is a wrong price for water"})
            return rec
    else:
        text, pages = to_text(path)
        rec["converted_by"] = "pdftotext -layout"
    rec["pages"] = pages
    rec["text_chars"] = len(text.strip())
    cpp = round(len(text.strip()) / pages, 1) if pages else None
    rec["text_chars_per_page"] = cpp
    # A CONVERTED WORD DOCUMENT HAS NO PAGE COUNT, so the chars-per-page test
    # that separates a scan from a document cannot be applied to it. There is
    # nothing to separate: a .doc has no scanned body.
    if pages == 0 and rec.get("converted_by", "").startswith("LibreOffice"):
        pass
    elif (not cpp or cpp < MIN_CHARS_PER_PAGE) and ocr and pages:
        # A SCANNED FEE SCHEDULE IS READ, AND WHAT IS READ IS NEVER CALLED A
        # RATE. The same page-at-a-time path ocr_mgmt_plans.py uses recovers the
        # text, and everything found in it is published under
        # rates_seen_in_the_ocr_text with its own finding. It must never become
        # this district's fee: tesseract misreading a decimal point -- and it
        # does misread, turning "Fax:" into "Pax:" in the plans this project
        # OCR'd -- would publish a wrong price for water under a district's
        # name. A person reads the page; this says which page to read.
        work = os.path.join(RAW, "_ocr_work")
        os.makedirs(work, exist_ok=True)
        res = _ocr.ocr_document(path, pages, work, _ocr.DPI)
        otext = res.pop("text")
        rel = os.path.relpath(path, ROOT) + ".ocr.txt"
        storeio.write_text(os.path.join(ROOT, rel), otext)
        rec["ocr"] = dict(res, engine=_ocr_engine(), dpi=_ocr.DPI, text=rel,
                          what_this_is=_ocr.OCR_CAVEAT)
        oflat = _SPLIT_CENTS.sub(r"\1.\2", _fees._flat(otext))
        seen = rates_in(oflat)
        rec["rates_seen_in_the_ocr_text"] = seen[:24]
        rec["rates_seen_count"] = len(seen)
        rec.update(dates_in(otext))
        rec["finding"] = "SCHEDULE_SCAN_READ_BY_OCR"
        rec["why"] = (
            f"the document is a scan: {rec['text_chars']} characters over {pages} pages is {cpp} a page. "
            f"OCR recovered {res['chars']} characters and {len(seen)} volume-priced figure(s), and they are "
            "published as SEEN IN OCR TEXT and never as this district's rate. A figure a machine read off a "
            "picture has not been read; it points a person at the page")
        return rec
    elif not cpp or cpp < MIN_CHARS_PER_PAGE:
        rec.update({"finding": "NEEDS_OCR",
                    "why": f"{rec['text_chars']} characters over {pages} pages is {cpp} a page, under the "
                           f"{MIN_CHARS_PER_PAGE:.0f} this pass requires — a scan, whose body is pixels. "
                           "This is NOT a district without a fee: it is a document that has not been read"})
        return rec

    flat = _fees._flat(text)
    book_finding, book_why = _fees.classify(flat)
    ps = _fees.passages(flat)
    rec["passages"] = ps[:6]
    rec["charged_on"] = _fees.charged_on(ps)
    rec.update(dates_in(text))
    rec["what_the_rulebook_rule_said"] = {"finding": book_finding, "why": book_why}

    rates = rates_in(flat)
    rec["rates"] = rates[:24]
    rec["rates_stated"] = len(rates)
    _mended = _SPLIT_CENTS.sub(r"\1.\2", flat)
    _took = {m.group(0) for m in _fees.MONEY.finditer(_mended)}
    _left = [" ".join(m.group(0).split()) for m in _PRICED_ANYTHING.finditer(_mended)
             if not any(m.group(0).startswith(t[:8]) and t in m.group(0) for t in _took)]
    rec["priced_figures_not_read_as_a_volume_rate"] = sorted(set(_left))[:12]
    rec["what_that_list_is"] = (
        "figures this document prices per something that is not a volume of water — per well, per "
        "application, per acre. They are real charges and they are not the price of water, so they are "
        "counted and not read as rates. The list is here so the pattern's cost is visible")
    priced = [r for r in rates if not r["is_a_ceiling"] and not r["is_a_penalty"]]
    penalties = [r for r in rates if r["is_a_penalty"] and not r["is_a_ceiling"]]
    rec["penalty_rates_stated"] = len(penalties)
    finding, why = finding_of(rates)
    if finding == "SCHEDULE_STATES_RATES":
        rec["charged_on"] = _fees.charged_on(ps) or ""
        rec["bases_stated"] = sorted({r["basis"] for r in priced})
    if rec["name_says_proposed"]:
        rec["finding"] = "PROPOSED_NOT_ADOPTED"
        rec["what_the_reading_found"] = finding
        rec["why"] = ("the document names itself a proposal, so no figure in it is this district's adopted "
                      f"rate. The reading found {finding} and that is kept beside the finding, not published "
                      "as a rate")
    else:
        rec["finding"] = finding
        rec["why"] = why
    rec["how_the_finding_is_made"] = (
        "by the schedule reading described at the top of this module, with build_district_fees.py's own "
        "MONEY pattern deciding what can be a rate at all and its own ceiling markers deciding whether a "
        "figure is one. The rulebook classifier's separate verdict is kept in what_the_rulebook_rule_said, "
        "so a disagreement between the two is visible rather than resolved quietly")
    return rec


# A finding that settles a rate, best first. A proposal and an unread scan never
# win, whatever else the district publishes.
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")


def stated_ordinal(doc: dict) -> int:
    """The day a document says it took effect, was adopted or was approved, as a number to sort by: the first such
    date it states, which is the one districtfees.py prints. 0 where it states none, or states one this cannot read."""
    for d in doc.get("stated_dates") or []:
        if d.get("word") not in ("effective", "adopted", "approved"):
            continue
        s = str(d.get("date") or "")
        try:
            m = re.fullmatch(r"([A-Za-z]+)\s+(\d{1,2})\s*,?\s*(\d{4})", s)
            if m:
                return _dt.date(int(m.group(3)), _MONTHS.index(m.group(1).lower()) + 1, int(m.group(2))).toordinal()
            m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
            if m:
                return _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).toordinal()
        except ValueError:
            pass
        return 0
    return 0


RANK = {"SCHEDULE_STATES_RATES": 0, "CEILING_ONLY": 1, "ONLY_PENALTY_RATES": 2,
        "SCHEDULE_SCAN_READ_BY_OCR": 3, "NO_VOLUME_PRICED_FIGURE": 4, "PROPOSED_NOT_ADOPTED": 5,
        "NEEDS_OCR": 6, "NOT_CONVERTED": 7, "NOT_A_DOCUMENT": 8, "NOT_FETCHED": 9}


def document_order(d: dict) -> tuple:
    """Where a document stands among its district's: one the district's own later order replaced last of all, then by
    finding, then newest first by the date it states. The first is the one a reader is given, and a district that
    replaces its schedule each fiscal year keeps the old one at its old address. The order had followed the site's own,
    which put the newest first only where the district listed it so; and a replaced order that states a rate had stood
    in front of the order that replaced it, as Hemphill County's would have (2026-11-14). Two that tie on all of that
    stand by what they state, the one pricing more kinds of charge first and then the one with more figures
    (2026-12-13): Northern Trinity GCD's rate letter and its fee schedule both take effect January 1, 2026, and the
    schedule states the transport fee the letter does not."""
    priced = [r for r in d.get("rates") or [] if not r.get("is_a_ceiling") and not r.get("is_a_penalty")]
    return (bool((d.get("read_by_hand") or {}).get("replaced_by")), RANK.get(str(d.get("finding") or ""), 9), -stated_ordinal(d),
            -len(d.get("stated_dates") or []), -len({r.get("basis") for r in priced}), -len(priced))


def district_record(counties: list, docs: list) -> dict:
    """A district's entry in the store: its documents in document_order, and the first one's finding as its own. A
    document is counted as read where its text was read or a person read it."""
    docs = sorted(docs, key=document_order)
    best = docs[0] if docs else {}
    return {
        "counties": counties,
        "counties_from": ("data/water/district_fees.json, which keys on the same district names the GCD "
                          "directory prints; absent here means that store does not carry this district"),
        "documents": docs,
        "documents_read": sum(1 for d in docs if d.get("text_chars") or d.get("read_by_hand")),
        "finding": best.get("finding", ""),
        "why": best.get("why", ""),
        "charged_on": best.get("charged_on", ""),
        "from": best.get("url", ""),
        "every_document_is_kept": ("a district that publishes several schedules keeps all of them here. "
                                   "A superseded schedule is evidence of what the rate was and when it "
                                   "changed, and dropping it would leave a rate with no history"),
    }


def _read_by_a_person(districts: dict) -> dict:
    """The meta's account of the readings a person made, as the store holds them."""
    read = sorted((n, d.get("url")) for n, r in districts.items() for d in r.get("documents") or [] if d.get("read_by_hand"))
    return {"file": "data/water/district_fee_hand_read.yaml",
            "documents": len(read),
            "districts": sorted({n for n, _u in read}),
            "matched_by": ("the sha256 of the bytes a person read. A document whose bytes have changed is not matched, "
                           "and is read as any other"),
            "what_it_is": ("each scanned schedule's pages rendered and read by eye, each Word document read from "
                           "LibreOffice Writer's text of it, and a text document the text reading got wrong read page "
                           "by page; every figure is kept with its page and the words it was read from, and held to "
                           "the same rule as a figure read from a text layer")}


def apply_hand_readings() -> int:
    """The held readings into the store as it stands: each district one of whose documents a person read is given the
    reading and put in order again, the counts follow, and nothing is fetched. A document no reading matches, and every
    other district, stays as it was read."""
    with open(OUT, encoding="utf-8") as fh:
        store = json.load(fh)
    meta, districts = store["meta"], store["districts"]
    touched = []
    for name, rec in districts.items():
        docs = rec.get("documents") or []
        new = [with_hand_reading(d) for d in docs]
        if new == docs:
            continue
        touched.append(name)
        extra = {k: v for k, v in rec.items() if k not in district_record([], [])}
        districts[name] = dict(district_record(rec.get("counties") or [], new), **extra)
    by = {}
    for r in districts.values():
        by[r["finding"]] = by.get(r["finding"], 0) + 1
    meta["by_finding"] = by
    meta["districts_whose_published_schedule_settles_a_rate"] = sorted(
        d for d, r in districts.items() if r["finding"] == "SCHEDULE_STATES_RATES")
    meta["read_by_a_person"] = _read_by_a_person(districts)
    storeio.write_json(OUT, store)
    print(f"{len(touched)} district(s) given a person's reading: {', '.join(touched)}")
    print(json.dumps({"by_finding": by, "read_by_a_person": meta["read_by_a_person"]["documents"]}))
    return 0


def build(limit: int, pause: float, only: str, refetch: bool, ocr: bool = False, today: str = "") -> int:
    """`today` dates what this run notes: the day's own date unless the caller gives one, as a run that reads bytes
    fetched on an earlier day does, so that its notes carry the day the documents were had."""
    import requests
    with open(DOCS, encoding="utf-8") as fh:
        found = json.load(fh)["districts"]
    # The counties each district covers, copied from build_district_fees.py so
    # the coverage matrix can count this store by county. Both stores key on the
    # district names the GCD directory prints, so this is equality within ONE
    # namespace, not a match between two spellings of a name.
    counties_of = {}
    fees_path = os.path.join(ROOT, "data", "water", "district_fees.json")
    if os.path.exists(fees_path):
        with open(fees_path, encoding="utf-8") as fh:
            for n, r in (json.load(fh).get("districts") or {}).items():
                counties_of[n] = list(r.get("counties") or [])
    os.makedirs(RAW, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = UA
    # Each host's robots.txt is asked once, before its documents, under this reader's names, and the session's
    # redirects are held to it (robotsrule.py), the record of refusals in front of it (refusalrecord.py).
    robots = refusalrecord.for_session(session, (UA, "python-requests"), "read_district_fee_docs", sleep=time.sleep)

    todo = [(n, r) for n, r in found.items() if r.get("documents")]
    if only:
        todo = [(n, r) for n, r in todo if only.lower() in n.lower()]
    if limit:
        todo = todo[:limit]

    # A RUN NARROWED BY --only OR --limit READS THE DISTRICTS IT NAMES AND KEEPS THE REST. It wrote a store of those
    # districts alone, so one district read again would have left a store of one. Within a district it names, a
    # document already read is not fetched again when its bytes are not held here and the locator's last look saw
    # the same number of bytes at its address (--refetch asks for it anyway): the run is for what is new. A full run
    # reads every document, as it always did. And in either, a reading is kept where its document cannot be fetched
    # today, or where the locator's last look could not read the site at all: a schedule a district has taken down,
    # or whose site now turns crawlers away, is still what it charged on the day it was read.
    prior_meta, prior = {}, {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            _was = json.load(fh)
        prior_meta, prior = _was.get("meta") or {}, _was.get("districts") or {}
    narrowed = bool(only or limit)
    today = today or _dt.date.today().isoformat()
    out = dict(prior) if narrowed else {}
    for district, rec in todo:
        held = {d.get("url"): d for d in (prior.get(district) or {}).get("documents") or []}
        docs = []
        for doc in rec["documents"]:
            was = held.get(doc["url"])
            new: dict
            if (was is not None and was.get("text_chars") and narrowed and not refetch
                    and not os.path.exists(os.path.join(ROOT, was.get("file") or "-")) and doc.get("bytes") in (None, was.get("bytes"))):
                new = dict(was)
            else:
                new = read_one(session, district, doc, pause, refetch, ocr, robots=robots)
                if was is not None and was.get("text_chars") and new.get("finding") in ("NOT_FETCHED", "NOT_A_DOCUMENT"):
                    new = dict(was, kept_from_an_earlier_reading={"tried": today, "why_not_read_now": new.get("why")})
            new = with_hand_reading(new)
            for k in ("not_linked_at_the_look_of", "last_seen_linked"):
                if doc.get(k):
                    new[k] = doc[k]
            docs.append(new)
        out[district] = district_record(counties_of.get(district, []), docs)
        print(f"  {district[:52]:54s} {len(docs)} doc(s)  {out[district]['finding']}", flush=True)

    # A district the locator's last look could not read is not in the list above, having no document linked at that
    # look. What was read from it before is kept, in a narrowed run and a full one alike, and marked with the look
    # that could not read the site; the mark is dated by that look, and goes once a look reads the site again.
    read_now = {d for d, _r in todo}
    for district, was_rec in prior.items():
        now = found.get(district) or {}
        if district in read_now:
            continue
        if now.get("finding") in ("SITE_REFUSED", "SITE_UNREACHABLE"):
            out[district] = dict(was_rec, kept_from_an_earlier_reading={
                "at_the_look_of": now.get("looked_at"),
                "why_not_read_now": f"the locator's look at the district's site ended {now.get('finding')}: "
                                    f"{now.get('reason') or 'no reason recorded'}",
                "what_this_means": "the documents here were read before that look and are kept as read then. None is "
                                   "fetched again while the site turns this crawler away"})
        elif district in out and "kept_from_an_earlier_reading" in out[district]:
            out[district] = {k: v for k, v in out[district].items() if k != "kept_from_an_earlier_reading"}
    by = {}
    for r in out.values():
        by[r["finding"]] = by.get(r["finding"], 0) + 1
    settled = [d for d, r in out.items() if r["finding"] == "SCHEDULE_STATES_RATES"]
    n_docs = sum(len(r["documents"]) for r in out.values())
    again = dict(prior_meta.get("read_again_since_the_build") or {}) if narrowed else {}
    if narrowed:
        again.update({d: f"{today}: read again by a run narrowed to it; the other districts' documents stand as read on the day the "
                         "store was built, or on their own day here" for d, _r in todo})
    meta = {
        "built": prior_meta.get("built", today) if narrowed else today,
        "read_again_since_the_build": again,
        "version": VERSION,
        "source": "the fee schedules and board orders each district publishes on its own site, located by "
                  "fetch_district_fee_docs.py and downloaded and read here",
        "districts_with_a_published_document": len(out),
        "documents_read": n_docs,
        "by_finding": by,
        "districts_whose_published_schedule_settles_a_rate": sorted(settled),
        "two_readings_are_published_for_every_document": (
            "build_district_fees.py's classifier was written for RULES, whose amount markers are sentence "
            "lead-ins, and a fee schedule is a table. It is run unchanged and its verdict is kept under "
            "what_the_rulebook_rule_said; the finding comes from a second reading made for schedules, which "
            "uses that module's own MONEY pattern and its own ceiling markers. Where the two disagree, both "
            "are on the record"),
        "a_district_usually_has_more_than_one_rate": (
            "Barton Springs charges four production rates by permit class. Each figure is published with the "
            "clause it applies to and the words leading into it; there is no single number called the rate"),
        "a_ceiling_is_not_a_rate": (
            "a figure whose lead-in says shall not exceed is marked is_a_ceiling and never counted as a rate; "
            "a document where every figure is one is CEILING_ONLY. Publishing a ceiling as the rate would "
            "overstate what a district charges by however much it chose not to"),
        "a_penalty_is_not_a_price_for_water": (
            "Medina County's schedule states $500.00 per acre-foot withdrawn IN EXCESS of what an operating "
            "permit authorises. That is an excess-pumpage charge, and reading it as the district's "
            "production rate would tell a buyer that permitted water costs $500 an acre-foot. Figures whose "
            "words charge overproduction, an unauthorised withdrawal or a late filing are marked "
            "is_a_penalty, counted separately, and never entered into a district's rate"),
        "a_flat_fee_is_not_a_price_for_water": (
            "only a figure priced per acre-foot, per thousand gallons or per gallon can be read as a rate. A "
            "$500 permit application fee is a real charge and is not the price of water, and the pattern that "
            "finds rates cannot match it"),
        "a_proposal_is_not_an_adopted_fee": (
            "a document that names itself proposed or draft is published as PROPOSED_NOT_ADOPTED with the "
            "classifier's reading kept beside it and never as this district's rate"),
        "nothing_here_is_a_bill": (
            "a district's schedule states what it charges. What a particular well owes depends on the permit, "
            "the exemption and the volume actually produced, none of which is here"),
        "nothing_was_sent": "this reads public documents. No form is submitted and no office is contacted",
        "read_by_a_person": _read_by_a_person(out),
    }
    storeio.write_json(OUT, {"meta": meta, "districts": out})
    print(json.dumps(meta, indent=1)[:1600])
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--only", default="")
    ap.add_argument("--refetch", action="store_true")
    ap.add_argument("--ocr", action="store_true",
                    help="read the scanned schedules too; what OCR finds is never published as a rate")
    ap.add_argument("--hand-read", action="store_true",
                    help="put the readings a person made (district_fee_hand_read.yaml) into the store as it stands, fetching nothing")
    a = ap.parse_args(argv)
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    if a.hand_read:
        return apply_hand_readings()
    if not a.build:
        ap.print_help()
        return 0
    return build(a.limit, a.pause, a.only, a.refetch, a.ocr)


if __name__ == "__main__":
    raise SystemExit(main())

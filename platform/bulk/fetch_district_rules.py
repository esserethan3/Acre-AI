#!/usr/bin/env python3
"""Read the rules documents build_district_rule_docs.py located, and pull out
the passages that would answer each production-rule question →
data/water/district_rule_passages.json.

What. build_district_rule_docs.py finds, for each groundwater authority, the
document its own site calls its rules. This reads them: one download at a
time with a pause, into data/water/raw/district_rules/ (gitignored, never in
git), converted with pdftotext -layout, then scanned for the passages a
production rule lives in — a per-acre production cap, well spacing and tract
size, the exempt-well threshold, export or transport, and any moratorium.

What this is NOT. It does not decide a district's rule. Every passage it
returns is a candidate for a person to read: the same page can carry a
definition, a historical limit, an exception and the operative cap, and a
regex cannot tell them apart. Nothing reaches data/water/district_rules.yaml
from this file automatically — that store takes a quoted rule number, and the
quote has to be chosen by someone who read around it. The rule number beside
each passage is the nearest numbered heading ABOVE it in the text, which is a
good lead and not a citation: a passage inside a table or a two-column page
can sit under the wrong one.

Source: each district's own website, at the URL its own page links. Each
site's robots.txt is asked for first and kept (robotsrule.py, from 2026-11-12;
the reads before that day asked no site): a document it does not allow is not
requested, nor a redirect into one followed, and is passed over for the next
document that names itself rules, with the reason on the record. Where nothing
can be fetched in a pass, a reading made before is kept, marked with the day
it was tried and why it was not read again.

Usage:
  python3 platform/bulk/fetch_district_rules.py --build [--limit N] [--pause 1.0]
  python3 platform/bulk/fetch_district_rules.py --build --only NAME   # read again the districts whose name holds NAME
  python3 platform/bulk/fetch_district_rules.py --repage   # the page counts made before 2026-12-14, restated once
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import html as _html
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse as _urlp

import robotsrule

import refusalrecord
import storeio
from build_district_rule_docs import NOT_KEPT, apart, count_not_kept, file_words, not_kept

VERSION = "district-rule-passages-4"
UA = "Mozilla/5.0 (ACRE AI; reading the district's published rules)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS = os.path.join(ROOT, "data", "water", "district_rule_docs.json")
OUT = os.path.join(ROOT, "data", "water", "district_rule_passages.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "district_rules")
PAUSE_S = 1.0
MAX_MB = 60.0

# What each question looks like in rules prose. These find candidates; they
# never decide one.
# A per-acre quantity is the single most consequential thing in these
# documents, and districts write it four different ways: "0.7
# acre-feet/acre/year", "1 acre-foot per Contiguous Controlled Acre", "1/2
# acre-foot per surface acre", "80,000 gallons per acre per year". A pattern
# that wants the number touching the word "acre" finds a third of them: the
# first scan here reported 6 documents with a per-acre figure where 20 have
# one, because a fraction, a spelled-out number, or an adjective between
# "per" and "acre" all defeated it.
# A third sweep, a third shape the pattern did not have. Wintergarden writes
# "2½ acre feet per contiguous acre" with a typographic fraction, and McMullen
# writes "one/half (1/2) acre foot of water per acre" — a spelled-out fraction
# with a slash in it. Both were invisible to a pattern wanting a digit or one
# of a short list of words, and both are real production caps.
_FRAC = "\u00bc\u00bd\u00be\u2153\u2154\u215b-\u215e"
_WORDS = (r"one|two|three|four|five|six|seven|eight|nine|ten|half|quarter|"
          r"one-half|one/half|one-quarter|three-quarters|three-fourths")
_NUM = (r"(?:\d[\d,]*(?:\.\d+)?(?:\s*[" + _FRAC + r"])?(?:\s*/\s*\d+)?"
        r"|[" + _FRAC + r"]"
        r"|(?:" + _WORDS + r")(?:\s*\(\s*\d+\s*/\s*\d+\s*\))?)")
_UNIT = r"(?:acre[-\s]?(?:feet|foot)|gallons?|af)\b"
PER_ACRE = re.compile(_NUM + r"\s*" + _UNIT + r"(?:[^.\n]{0,25}?(?:per|/|each)\s+(?:\w+[-\s]+){0,3}acre"
                      r"|\s*/\s*acre)", re.I)

TOPICS: dict[str, re.Pattern] = {
    "per_acre_quantity": PER_ACRE,
    "production_limit": re.compile(
        r"(acre[- ]?feet?\s+per\s+(contiguous\s+)?acre|acre[- ]?foot\s*/\s*acre|gallons\s+per\s+"
        r"(surface\s+|contiguous\s+)?acre|allowable\s+production|maximum\s+(annual\s+)?production|"
        r"production\s+limit|annual\s+allowable)", re.I),
    "spacing_and_tract": re.compile(
        r"(spacing|minimum\s+(lot|tract)|contiguous\s+acre(s|age)?\s+required|feet\s+from\s+(the\s+)?"
        r"(property|tract)\s+line|distance\s+between\s+wells)", re.I),
    "exempt_well": re.compile(
        r"(25,?000\s+gallons|17\.5\s+gallons\s+per\s+minute|17\.5\s*gpm|exempt\s+well|"
        r"domestic\s+and\s+livestock)", re.I),
    "export": re.compile(
        r"(export|transport\w*\s+(of\s+)?groundwater|outside\s+the\s+(boundaries\s+of\s+the\s+)?district)", re.I),
    "moratorium": re.compile(r"(moratorium|temporar\w+\s+suspend|cease\s+accepting\s+applications)", re.I),
    "adopted": re.compile(r"(adopted|amended|effective)\s+(on\s+)?\w+\s+\d{1,2},?\s+\d{4}", re.I),
}
RULE_NO = re.compile(r"^\s*(?:RULE|SECTION|Rule|Section)?\s*(\d{1,2}[.\-]\d{1,2}(?:[.\-]\d{1,2})?|\d{1,2})\s*[.:\-\u2014)]?\s+\S",
                     re.M)
WS = re.compile(r"\s+")
# A run of dots is a table-of-contents leader. Those pages match every topic
# and answer none of them.
TOC = re.compile(r"\.{5,}")
# A rules document defines its terms before it uses them, so the first match
# for any topic is usually a definition. A definition can still carry the
# operative cap — Panhandle GCD's per-acre limit lives in one — so these are
# flagged and ranked down, never dropped.
DEFN = re.compile("[\u201c\"][^\u201d\"]{2,60}[\u201d\"]\\s*[-\u2013\u2014]\\s")
NUMBER = re.compile(r"\d")
# A document can call itself rules and still not be the district's rules.
# Calhoun County GCD's site posts "2026 Proposed Rules of the District —
# Suggested Revisions", whose first page is one commenter's redlines on a
# draft. Its per-acre figures are a proposal, not a rule, and encoding one
# would record an outside suggestion as the district's law. Nothing flagged
# here may be encoded.
# About a page of text. Only used where the document carries no form feed to
# split on — a .docx, or any extractor that does not mark page breaks.
FIRST_PAGE_CHARS = 4000
DRAFT = re.compile(r"\b(proposed\s+rules?|draft\s+rules?|redline|suggested\s+revisions?|"
                   r"for\s+discussion|not\s+yet\s+adopted|comments?\s+and\s+recommendations?)\b", re.I)


def draft_marks(text: str, link_text: str, url: str, limit: int = 6) -> list[str]:
    """Distinct phrases saying this document is a draft.

    Only the link that named it, its URL and its first page are searched. An
    adopted set of rules routinely describes the PROCEDURE for proposing rules
    — notice of proposed rules, hearings on them — so scanning the body flags
    almost everything and says nothing: the first version of this check
    flagged 42 of 50 documents. What marked Calhoun County's was its own
    title and the link to it, and that is where the claim lives.

    An empty list is not proof of adoption. It means nothing in the title or
    the link says otherwise.

    "First page" means up to the first form feed, which is how pdftotext marks
    a page break. A .docx has no form feeds, so that split returns the WHOLE
    document and the body scan this function exists to avoid comes back — with
    exactly the result the docstring warns about. Glasscock GCD's adopted rules
    were flagged a draft on the strength of Rule 19, Rulemaking, which
    describes how a proposed rule is noticed and heard. Where no form feed is
    found, a character budget stands in for the page.
    """
    first_page = (text.split("\f")[0] if text else "")[:FIRST_PAGE_CHARS]
    seen: list[str] = []
    for hay in (link_text or "", url or "", first_page):
        for m in DRAFT.finditer(hay):
            v = WS.sub(" ", m.group(0)).strip().lower()
            if v not in seen:
                seen.append(v)
            if len(seen) >= limit:
                return seen
    return seen


# Saying a document is current is not the same as being named rules; both are
# only the title's claim, and the title is all there is to go on before the
# download. These rank candidates, they do not certify one.
# "Approved" is a board's word for adopted (2026-12-13): Clearwater UWCD files its rules of 2026-08-26 as "rules
# approved" and Bluebonnet GCD its rules of 2025-09-11 as "APPROVED", and each lost its place to an older file that
# says "final" or "ADOPTED".
# "Current" and "as of" say it too (2026-12-14): Panhandle GCD lists "Current Rules as of July 9, 2026", which ranked
# level with a specification sheet filed "PER PGCD RULES" and lost to it once the sheet's page was crawled first.
ADOPTED = re.compile(r"\b(adopted|approved|as\s+amended|amended|final|effective|currently\s+in\s+effect|current|"
                     r"in\s+force|as\s+of|stamped)\b", re.I)
# A title that says the document is no longer the rules. Mid-East Texas GCD lists "Previous District Rules (Effective
# 10-24-2023)" above "Current District Rules (Effective 1-29-2026)", both "effective", and the first on the page was
# read (2026-12-13).
PREVIOUS = re.compile(r"\b(previous|prior|superseded|former|old|archived?|repealed|historical|expired|outdated)\b",
                      re.I)
# A document ABOUT the rules is not the rules. Four districts share a
# consultant who posts, beside the rules themselves, a clause-by-clause
# comparison of the adopted set to a proposed one, a question-and-answer
# sheet and a stakeholder slide deck — all of them named "rules", none of
# them the operative text, and the comparison carries both versions in one
# file where no regex can tell which column it is reading.
ABOUT_THE_RULES = re.compile(r"\b(comparison|compared\s+to|q\s*&\s*a|questions?\s+and\s+answers?|"
                             r"presentation|slide|diagram|"
                             r"summary\s+of\s+(the\s+)?(proposed\s+)?(district\s+)?(rules?|changes?)|"
                             r"rules?\s+summary)\b", re.I)
# A district adopts more than one rulebook. Its driller rules, its hearing
# procedure and its bylaws are real and adopted; none of them holds a
# production limit, so they lose to the rules of the district when both exist.
COMPANION = re.compile(r"\b(driller|hearing\s+(rules|procedures?)|investment\s+policy|"
                       r"records?\s+(management|retention)|purchasing|personnel|specifications?)\b", re.I)
# Bylaws only count as a companion when they are the whole document. Coastal
# Plains publishes one file called "Rules and Bylaws", and demoting it for the
# second half of its own title lost the rulebook.
BYLAWS = re.compile(r"\bby[- ]?laws?\b", re.I)
RULES_HEAD = re.compile(r"\b(district\s+rules|rules\s+of\s+the\s+district|rules\s+and\b)", re.I)
# An amendment is a change to the rules, not the rules: it carries the
# sections that moved and not the ones that did not. Kenedy County posts both
# its revised rulebook and the amendments that produced it, and only the
# rulebook can be read for a production limit. "Amended rules" and "rules as
# amended" are the consolidated text and are not demoted here.
AMENDMENTS = re.compile(r"\bamendments?\b", re.I)
# A management plan is a planning document a district files with TWDB. It is
# not the rules, it never carries a production limit, and groundwater-districts.md
# already says so in as many words. Lipan-Kickapoo's plan makes the point for
# itself: its Appendix C, headed DISTRICT RULES, is a bare URL to the rules page.
MGMT_PLAN = re.compile(r"\b(management|mgmt)\s+plan\b", re.I)
# A rulebook that says it is the whole rulebook is not an amendment instrument,
# however many amendments it has absorbed. Lipan-Kickapoo posts
# "Final Rules Aug-04 Complete with Amendments Nov-06 Sept-07 Adopted": the
# amendments penalty was pushing the only complete rulebook to last place.
COMPLETE = re.compile(r"\b(complete|full\s+text|consolidated|compiled|"
                      r"with\s+all\s+amendments)\b", re.I)


# A rulebook in volumes (2026-12-14). Barton Springs/Edwards Aquifer CD posts "Rules and Bylaws Volume 1" and "Volume
# 2", adopted the same day; its page lists the second first, which is the well construction standards. Each volume
# after the first sorts one place later, inside its rank: the ranks above move by fives.
VOLUME = re.compile(r"\bvol(?:ume)?\.?\s*([1-9])\b", re.I)
_SEP = re.compile(r"[^0-9A-Za-z&]+")


def title_words(doc: dict) -> str:
    """The link's text and the file's address as words. The address's percent-escapes are decoded first (2026-12-14):
    a file named "SPECIFICATIONS%20FOR%20NEW%20WELL..." had read as "SPECIFICATIONS 20FOR 20NEW 20WELL", so no pattern
    saw a word after the first. Words the address runs together are set apart too ("2026ProposedRules")."""
    return _SEP.sub(" ", f"{doc.get('link_text') or ''} {apart(_urlp.unquote(doc.get('url') or ''))}")


def says_previous(doc: dict) -> bool:
    """True where the link's text or the file's address says the document is a previous version of the rules."""
    return bool(PREVIOUS.search(title_words(doc)))


def doc_rank(doc: dict) -> int:
    """Lower sorts first. Title and URL only — this runs before the download."""
    # Underscores and plus signs are word characters, so a filename like
    # NTVGCD_Proposed_Rule_Amendments.pdf defeats every \b in the patterns
    # below until the separators are spaces.
    hay = title_words(doc)
    score = 0
    if DRAFT.search(hay):
        score += 100                    # a proposal, however it is named
    if ABOUT_THE_RULES.search(hay):
        score += 50                     # a document about the rules
    if COMPANION.search(hay) or (BYLAWS.search(hay) and not RULES_HEAD.search(hay)):
        score += 20                     # adopted, but not the production rules
    if MGMT_PLAN.search(hay):
        score += 60                     # a plan about the district, not its rules
    if AMENDMENTS.search(hay) and not COMPLETE.search(hay):
        score += 15                     # the sections that changed, not the rulebook
    if ADOPTED.search(hay):
        score -= 5                      # the title says this one is in force
    if PREVIOUS.search(hay):
        score += 25                     # the title says it no longer is
    vol = VOLUME.search(hay)
    if vol:
        score += min(int(vol.group(1)) - 1, 4)   # of a rulebook in volumes the first is tried first
    return score


# THE DAY A TITLE STATES (2026-12-13). A site that keeps every version of its rules lists them together, each under the
# day it was adopted, and the versions rank the same: the first on the page was read, which at four districts was not
# the latest. The day is read from the link's text and the file's name alone, in the forms the districts write.
_MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                       "september", "october", "november", "december"), 1)}
_MONTHS.update({m[:3]: i for m, i in list(_MONTHS.items())})
_MONTHS["sept"] = 9
_MON = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DS = r"[\s._/\-]"
_YY = lambda y: 2000 + y if y < 70 else 1900 + y                                   # noqa: E731
_DAY_FORMS = (
    (re.compile(r"(?<!\d)(20\d\d)(0[1-9]|1[0-2])([0-2]\d|3[01])(?!\d)"),                # 20260129
     lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"(?<!\d)(20\d\d)" + _DS + r"(\d{1,2})" + _DS + r"(\d{1,2})(?!\d)"),    # 2026-01-29
     lambda m: (int(m[1]), int(m[2]), int(m[3]))),
    (re.compile(r"(?<!\d)(\d{1,2})" + _DS + r"(\d{1,2})" + _DS + r"((?:19|20)\d\d)(?!\d)"),   # 1-29-2026
     lambda m: (int(m[3]), int(m[1]), int(m[2]))),
    (re.compile(r"(?<!\d)(\d{1,2})" + _DS + r"(\d{1,2})" + _DS + r"(\d\d)(?!\d)"),       # 8-8-24
     lambda m: (_YY(int(m[3])), int(m[1]), int(m[2]))),
    (re.compile(r"(?<![A-Za-z])(" + _MON + r")[a-z]*\.?" + _DS + r"*(\d{1,2})(?:st|nd|rd|th)?,?" + _DS
                + r"*((?:19|20)\d\d)(?!\d)", re.I),                                 # July 15, 2026
     lambda m: (int(m[3]), _MONTHS[m[1].lower()], int(m[2]))),
    (re.compile(r"(?<!\d)(0[1-9]|1[0-2])([0-2]\d|3[01])(\d\d)(?!\d)"),                  # 011409
     lambda m: (_YY(int(m[3])), int(m[1]), int(m[2]))),
)
_YEAR = re.compile(r"(?<![\d.])((?:19[89]|20[0-2])\d)(?![\d.])")
_FIRST_DAY, _LAST_DAY = _dt.date(1985, 1, 1), _dt.date(2029, 12, 31)


def stated_day(doc: dict) -> str | None:
    """The latest day the link's text or the file's name states, as YYYY-MM-DD, or None. A year alone is its first
    day, the coarsest answer, taken only where no whole day is stated. A day outside 1985 to 2029 is a number."""
    hay = f"{doc.get('link_text') or ''} {file_words(doc.get('url'))}"
    best = None
    for form, parts in _DAY_FORMS:
        for m in form.finditer(hay):
            try:
                day = _dt.date(*parts(m))
            except ValueError:
                continue
            if _FIRST_DAY <= day <= _LAST_DAY and (best is None or day > best):
                best = day
    if best is None:
        years = [int(m.group(1)) for m in _YEAR.finditer(hay)]
        years = [y for y in years if _FIRST_DAY.year <= y <= _LAST_DAY.year]
        best = _dt.date(max(years), 1, 1) if years else None
    return best.isoformat() if best else None


def in_reading_order(named: list[dict]) -> list[dict]:
    """A site's rules-named documents in the order they are tried: by rank, a site's own order kept within a rank,
    but for the documents of a rank that state a day, which take their own places latest first. A document that
    states no day keeps its place: a page that lists its current rules first, undated, above dated older ones is
    read as before."""
    by_rank = sorted(((doc_rank(d), i, d) for i, d in enumerate(named)), key=lambda t: t[:2])
    out: list[dict] = []
    k = 0
    while k < len(by_rank):
        j = k
        while j < len(by_rank) and by_rank[j][0] == by_rank[k][0]:
            j += 1
        group = [t[2] for t in by_rank[k:j]]
        days = {id(d): stated_day(d) for d in group}
        dated = iter(sorted((d for d in group if days[id(d)]), key=lambda d: days[id(d)] or "", reverse=True))
        out += [next(dated) if days[id(d)] else d for d in group]
        k = j
    return out


# A county website files its groundwater district's rules beside the
# commissioners court's rules of decorum, a pet ordinance and the guidelines
# for the county website — all of them named rules, none of them about water.
# A title cannot separate those, so the text is checked once it is read.
GROUNDWATER = re.compile(r"groundwater|ground\s+water", re.I)
# Below this many characters a multi-page PDF has no text layer worth the
# name. Red Sands GCD's 62-page rules extract to 61 characters: it is a scan,
# and the distinction matters — that document may well BE the district's
# rules, and "we cannot read it" is a different finding from "this is not
# about groundwater". Saying the second about the first would send someone
# looking for a document that is already in front of them.
TEXT_FLOOR = 500


# HOW A DOCUMENT'S PAGES ARE COUNTED (2026-12-14). pdftotext ends every page with a form feed, the last one too. The
# readers counted the form feeds and one more, so every PDF's count was one page more than the PDF holds: 102 for a
# rulebook whose own footer says "Page 40 of 101". The form feeds are the pages.
HOW_PAGES_ARE_COUNTED = (
    "a document's pages are the form feeds pdftotext writes, one at the end of every page. Until 2026-12-14 the "
    "readers counted one more than a PDF holds. Every count was restated that day: recounted from the text where "
    "it was on the machine, and one taken off elsewhere, which is what a recount gives for any text pdftotext "
    "wrote. A .docx read as text is not laid out in pages, and its count is null")
_PAGES_SAID = re.compile(r"(characters extracted from )(\d+) pages")


def pages_of(text: str | None) -> int | None:
    """The pages of a text as pdftotext wrote it: its form feeds, and one more only where text follows the last of
    them. A text with no form feed was not laid out in pages (a .docx read as text) and has no count."""
    n = (text or "").count("\f")
    if not n:
        return None
    return n + (1 if (text or "").rsplit("\f", 1)[1].strip() else 0)


def restated_pages(was, text: str | None) -> int | None:
    """A count made before 2026-12-14, restated: recounted from `text` where the document's text is held, else one
    taken off. A count of one was a text with no form feed, which has no pages."""
    if text is not None:
        return pages_of(text)
    return was - 1 if isinstance(was, int) and was > 1 else None


def restated_sentence(said: str) -> tuple[str, int]:
    """A reason that states a scan's pages ("0 characters extracted from 19 pages"), with one page taken off, and how
    many figures were restated in it."""
    done = 0

    def one(m) -> str:
        nonlocal done
        done += 1
        k = int(m.group(2)) - 1
        return f"{m.group(1)}{k} page{'' if k == 1 else 's'}"

    return _PAGES_SAID.sub(one, said), done


def about_groundwater(text: str, pages: int | None = None, floor: int = 5) -> tuple[bool, str]:
    """Whether what was read is a groundwater district's rulebook at all.

    Returns (usable, why). A scan and an off-topic document both fail, and are
    reported differently, because the remedy for each is different: one needs
    OCR or a call to the district, the other needs a different document.
    """
    body = (text or "").strip()
    if len(body) < TEXT_FLOOR and pages:            # laid out in pages, so a PDF: a .docx has no page count
        return False, (f"no text layer: {len(body)} characters extracted from {pages} page{'' if pages == 1 else 's'}"
                       f", so the PDF is a scan — this may still be the rules, but they cannot be read here")
    n = len(GROUNDWATER.findall(body))
    if n < floor:
        return False, f"not about groundwater: says groundwater {n} time{'' if n == 1 else 's'} in {len(body):,} characters"
    return True, f"says groundwater {n:,} times"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:70]


# How many of a site's rules-named documents to open before giving up. Ranking
# puts the likeliest first; this is the allowance for a county site that files
# a pet ordinance and a rules-of-decorum sheet in the same folder.
TRIES = 3


def raw_path(name: str, url: str) -> str:
    """Where this document's download lives — named for the document, not the district.

    The name has to carry the URL. One district has a dozen candidates, the
    download is skipped whenever the file already exists, and the extracted
    text is cached beside it; a name that carried only the district would hand
    the second candidate the first one's bytes. That is not hypothetical — an
    earlier version of this function reused an un-suffixed name whenever the
    store recorded the same URL, and after the ranking changed which document
    was chosen, three districts silently re-read the document they had just
    stopped choosing.
    """
    return os.path.join(RAW_DIR, f"{slug(name)}--{hashlib.sha1(url.encode()).hexdigest()[:8]}.pdf")


# The names a robots.txt group may address this reader by: the one it gives, and the library it is made of
# (robotsrule.py says why both). A note that starts NOT_FETCHED is the rule's, and the document is passed over.
ROBOT_NAMES = (UA, "python-requests")
NOT_FETCHED = "not fetched: "
_RUN: tuple | None = None


def _session_and_rule():
    """The run's one session under this reader's name, its redirects held to the rule, and the rule it asks: each
    site's robots.txt is asked once a run, before any document of it."""
    global _RUN
    if _RUN is None:
        import requests
        s = requests.Session()
        s.headers["User-Agent"] = UA
        # the record of refusals in front of the rule (refusalrecord.py, from 2026-11-16): nothing on it is asked
        _RUN = (s, refusalrecord.for_session(s, ROBOT_NAMES, "fetch_district_rules", sleep=time.sleep))
    return _RUN


def fetch(url: str, path: str, pause: float) -> tuple[bool, str]:
    """Download once. Returns (have_it, note). A refusal is recorded, not retried past. A document the site's
    robots.txt does not allow is not requested, nor a redirect into one followed: the note starts NOT_FETCHED and
    says why."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return True, "already on disk"
    s, rb = _session_and_rule()
    if not rb.allows(url):
        return False, NOT_FETCHED + rb.why_not(url)
    try:
        time.sleep(rb.wait(url, pause))
        r = s.get(url, timeout=180, stream=True)
    except Exception as exc:                                       # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"[:160]
    to = robotsrule.barred_redirect(r)
    if to:
        return False, f"{NOT_FETCHED}it redirects to {to}, and {rb.why_not(to)}"
    if r.status_code != 200:
        return False, f"the site answered HTTP {r.status_code}"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    n = 0
    with open(path + ".part", "wb") as out:
        for chunk in r.iter_content(1 << 18):
            n += len(chunk)
            if n > MAX_MB * 1e6:
                out.close()
                os.remove(path + ".part")
                return False, f"larger than the {MAX_MB:.0f} MB this pass will take"
            out.write(chunk)
    os.replace(path + ".part", path)
    return True, f"{n:,} bytes"


def docx_to_text(path: str) -> tuple[str | None, str]:
    """Text out of a .docx, with no third-party dependency.

    A district that publishes its rulebook as Word rather than PDF was
    previously recorded as "the file downloaded is not a PDF", which is true
    and useless — Glasscock GCD's rules sat unread behind it. A .docx is a zip
    holding word/document.xml, so the text is reachable with the standard
    library alone.

    Structural tags are converted before the rest are stripped: a paragraph end
    becomes a newline and a tab becomes a tab, so headings and the rule numbers
    beside them survive. Stripping every tag first would run the whole document
    into one line and rule_above() would have nothing to find.
    """
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
    except KeyError:
        return None, "the .docx has no word/document.xml"
    except zipfile.BadZipFile:
        return None, "the file is not a readable .docx (bad zip)"
    s = re.sub(r"<w:tab\b[^>]*/>", "\t", xml)
    s = re.sub(r"<w:br\b[^>]*/>", "\n", s)
    s = re.sub(r"</w:p\s*>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    body = _html.unescape(s)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body, "read as .docx"


# What a .docx starts with. Both are zips; the content type on the wire said
# wordprocessingml, and the magic only tells us it is a zip of some kind.
ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")


def to_text(pdf: str) -> tuple[str | None, str]:
    with open(pdf, "rb") as fh:
        magic = fh.read(5)
    if magic[:4] in ZIP_MAGIC:
        # The cached path always ends .pdf — raw_path() names files by URL hash,
        # not by what the server sent — so the extension proves nothing and the
        # magic is what decides.
        txt = pdf.rsplit(".", 1)[0] + ".txt"
        if os.path.exists(txt):
            with open(txt, encoding="utf-8", errors="replace") as fh:
                return fh.read(), "read as .docx (cached)"
        body, note = docx_to_text(pdf)
        if body is None:
            return None, note
        with open(txt, "w", encoding="utf-8") as fh:
            fh.write(body)
        return body, note
    if magic != b"%PDF-":
        return None, "the file downloaded is neither a PDF nor a .docx"
    if not shutil.which("pdftotext"):
        return None, "pdftotext is not installed"
    txt = pdf.rsplit(".", 1)[0] + ".txt"
    if not os.path.exists(txt):
        r = subprocess.run(["pdftotext", "-layout", pdf, txt], capture_output=True, timeout=600)
        if r.returncode != 0:
            return None, f"pdftotext exited {r.returncode}"
    with open(txt, encoding="utf-8", errors="replace") as fh:
        return fh.read(), "read"


def rule_above(text: str, at: int) -> str | None:
    """The nearest numbered heading above this offset — a lead, not a citation."""
    last = None
    for m in RULE_NO.finditer(text, 0, at):
        last = m.group(1)
    return last


def _rank(topic: str, quote: str, around: str) -> tuple[int, bool, bool]:
    """Lower sorts first. Front matter last, and for a cap a figure beats prose.

    `around` spans both sides of the match, not just the text before it: a
    topic word often falls inside the defined term itself — "Maximum
    Production Capacity" - the maximum production capacity of a well — where
    nothing has closed yet at the point the word matched.
    """
    toc = bool(TOC.search(quote))
    defn = bool(DEFN.search(around))
    score = 0
    if toc:
        score += 100                    # a contents line answers nothing
    if defn:
        score += 10                     # a definition might still hold the cap
    if topic == "production_limit" and not NUMBER.search(quote):
        score += 5                      # a cap with no figure in sight
    return score, toc, defn


def passages(text: str, per_topic: int = 4, width: int = 320) -> dict:
    """The best candidate passages per topic, each with its page and the rule
    number above it.

    Best, not first: a rules document opens with a table of contents and a
    definitions section, both of which match every topic and settle none. Those
    rank last rather than being dropped, because a definition is sometimes
    where the district states its cap. Two matches closer together than one
    passage width are the same passage seen twice, and only the first is kept.
    """
    pages = text.split("\f")
    starts, off = [], 0
    for pg in pages:
        starts.append(off)
        off += len(pg) + 1
    out: dict[str, list] = {}
    for topic, pat in TOPICS.items():
        hits, last_at = [], -10 ** 9
        for m in pat.finditer(text):
            if m.start() - last_at < width:
                continue                # the same passage, matched again
            last_at = m.start()
            a = max(0, m.start() - width // 2)
            quote = WS.sub(" ", text[a:m.start() + width // 2]).strip()
            score, toc, defn = _rank(topic, quote, text[max(0, m.start() - 100):m.start() + 100])
            hits.append({"page": sum(1 for st in starts if st <= m.start()),
                         "rule_number_above": rule_above(text, m.start()),
                         "matched": WS.sub(" ", m.group(0)).strip(),
                         "in_contents": toc, "in_definitions": defn,
                         "passage": quote, "_score": score})
        if hits:
            hits.sort(key=lambda h: (h["_score"], h["page"]))
            out[topic] = [{k: v for k, v in h.items() if k != "_score"} for h in hits[:per_topic]]
    return out


NOT_THE_RULEBOOK = 15       # doc_rank from here up: amendments alone, a companion, a document about the rules, a draft


def repick_needed(held_rec: dict | None, ranked: list) -> bool:
    """True when some document now outranks the one this district already holds.

    A ranking fix is inert without this. build() skips any district already in
    the store, so correcting doc_rank changes what a NEW district picks and
    nothing else — the management-plan fix could not have moved Lipan-Kickapoo's
    entry on its own, because Lipan-Kickapoo was already read.

    A candidate the last run downloaded and rejected as off-topic does not count
    as outranking: it was tried on its merits and failed, and re-fetching it
    would only fail again.
    """
    pick = (held_rec or {}).get("document_url")
    if not pick:
        return False
    rejected = {o.get("url") for o in ((held_rec or {}).get("passed_over") or [])}
    # nor does a document the last pass could not fetch, where the earlier reading was kept for that
    rejected |= set(((held_rec or {}).get("kept_from_an_earlier_reading") or {}).get("addresses_tried") or [])
    order = [d["url"] for d in ranked]
    if pick not in order:
        # The site no longer lists what was read. Until 2026-12-14 that was left to the crawler, and a district that
        # posted new rules at a new address was never read again: eleven of the sixty-five looked at that day had. The
        # first document not tried before is read where it ranks as a rulebook does (below an amendment, a companion,
        # a document about the rules, a plan or a proposal), or no worse than the one held did. So a site left with a
        # proposal alone does not put the proposal in place of its rules.
        was = doc_rank({"link_text": (held_rec or {}).get("link_text"), "url": pick})
        untried = [d for d in ranked if d["url"] not in rejected]
        return bool(untried) and (doc_rank(untried[0]) < NOT_THE_RULEBOOK or doc_rank(untried[0]) <= was)
    # `ranked` is the reading order (in_reading_order): anything tried before the pick now outranks it, by its rank
    # or, within the pick's rank, by the later day its title states
    return any(u not in rejected for u in order[:order.index(pick)])


def build(limit: int | None = None, pause: float = PAUSE_S, out_path: str = OUT,
          rescan: bool = False, repick: bool = False, only: str | None = None) -> dict:
    """Read each district's rules document. `only` reads again the districts whose name holds it, held or not, and
    leaves every other record and the day of the store's last whole pass as they were: one district's news is no
    reason to ask seventy other sites again (2026-12-13)."""
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["districts"]
    held, built = {}, None
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            was_doc = json.load(fh)
        held = was_doc.get("districts") or {}
        built = (was_doc.get("meta") or {}).get("built") if only else None

    todo, repicked = [], []
    for name, rec in sorted(docs.items()):
        if only and only.lower() not in name.lower():
            continue
        # A comment on a proposal, or a link that may name a person, is no candidate, whatever the index holds
        # (build_district_rule_docs.not_kept, 2026-12-13): it is neither read nor listed among the others.
        named = [d for d in (rec.get("documents") or [])
                 if d["names_itself_rules"] and not not_kept(d.get("link_text"), d.get("url"))]
        # Stable within a rank but for the day a title states, so a site that posts one rules document is read
        # exactly as before; ranking only decides between several.
        ranked = in_reading_order(named)
        if not ranked:
            continue
        if rescan or only or name not in held:
            todo.append((name, rec, ranked))
        elif repick and repick_needed(held.get(name), ranked):
            todo.append((name, rec, ranked))
            repicked.append(name)
    print(f"{len(todo)} districts with a rules-named document to "
          f"{'re-scan' if rescan else 'read'} ({len(held)} already read)", flush=True)
    for name in repicked:
        print(f"    re-picking {name}: a better-ranked document than the one held", flush=True)

    n = 0
    for name, rec, ranked in todo:
        if limit is not None and n >= limit:
            break
        n += 1
        entry, passed_over, fetched_any, asked = None, [], False, []
        for doc in ranked[:TRIES]:
            path = raw_path(name, doc["url"])
            asked.append(doc["url"])
            got, note = fetch(doc["url"], path, pause)
            fetched_any = fetched_any or bool(got)
            if not got and note.startswith(NOT_FETCHED):
                # A document the site's robots.txt does not let this reader fetch is passed over, as an off-topic
                # one is, and the next one naming itself rules is tried (2026-11-12).
                passed_over.append({"link_text": doc.get("link_text"), "url": doc["url"], "why": note})
                continue
            # "download" is the note either way — "already on disk", a byte
            # count, or why it failed — so it cannot be read as a verdict.
            # "downloaded" is the verdict, and the difference matters
            # downstream: a document that never arrived is not a document that
            # arrived and could not be read, and only the second one needs OCR.
            cand = {"document_url": doc["url"], "link_text": doc.get("link_text"),
                    "found_on": doc.get("found_on"), "counties": rec.get("counties") or [],
                    "read_on": _dt.date.today().isoformat(), "download": note,
                    "downloaded": bool(got)}
            if not got:
                cand.update({"readable": False, "passages": {}})
            else:
                text, why = to_text(path)
                if text is None:
                    cand.update({"readable": False, "reason": why, "passages": {}})
                else:
                    ok, why_water = about_groundwater(text, pages_of(text))
                    if not ok:
                        passed_over.append({"link_text": doc.get("link_text"), "url": doc["url"],
                                            "why": why_water})
                        continue
                    marks = draft_marks(text, doc.get("link_text") or "", doc["url"])
                    cand.update({"readable": True, "characters": len(text),
                                 "pages": pages_of(text), "passages": passages(text),
                                 "about_groundwater": why_water,
                                 "looks_like_a_draft": bool(marks), "draft_marks": marks})
            entry = cand
            break
        if entry is None:                       # every candidate tried was off-topic
            entry = {"counties": rec.get("counties") or [], "readable": False, "passages": {},
                     "reason": "; ".join(f"{o['link_text']}: {o['why']}" for o in passed_over)
                               or "no candidate document on this site could be read as the district's rules",
                     "read_on": _dt.date.today().isoformat()}
        if passed_over:
            entry["passed_over"] = passed_over
        others = [{"link_text": d.get("link_text"), "url": d["url"]}
                  for d in ranked if d["url"] != entry.get("document_url")]
        if others:
            entry["other_documents_named_rules"] = others[:12]
        if rec.get("not_kept"):                 # the index's count of the links it does not keep, so not listed here
            entry["not_kept"] = dict(rec["not_kept"])
        was = held.get(name)
        if not fetched_any and not entry.get("readable") and was and was.get("readable"):
            # A LATER PASS DOES NOT UNDO AN EARLIER READING (2026-11-12). Where nothing could be fetched this pass —
            # a document its host's robots.txt now bars this reader from, or one gone from its address — what was read
            # before is still what the document said, and it is kept, marked with the day it was tried and why not.
            # The addresses tried are kept beside the reason (2026-12-14), each one this pass asked for, whether the
            # rule barred it or its host did not serve it, so that the next pass does not find the district waiting
            # to be read again from a document this one already could not fetch.
            entry = dict(was, kept_from_an_earlier_reading={
                "tried": _dt.date.today().isoformat(),
                "why_not_read_now": entry.get("download") if entry.get("downloaded") is False else entry.get("reason"),
                "addresses_tried": asked})
        held[name] = entry
        p = entry.get("passages") or {}
        print(f"  {name[:50]:52} {'ok ' if entry.get('readable') else 'no '}"
              f"{entry.get('pages', 0):4} pages, topics: {','.join(sorted(p)) or '-'}"
              + ("" if entry.get("readable") else f" — {entry.get('reason') or entry.get('download')}"[:70]),
              flush=True)
        _write(held, out_path, built=built)
    return _write(held, out_path, built=built)


def scrub(held: dict) -> dict:
    """Take out of the held records' lists of other documents what the index would now count and not keep, asking no
    site: {reason: links taken out}. A record gains the count. Running it again takes nothing more out.

    The lists are copies of the index's link texts and addresses, made when the district was read; a filter on the
    index reaches them only when the district is read again, and a district read once is not."""
    took: dict = {}
    for rec in held.values():
        for key in ("other_documents_named_rules", "passed_over"):
            keep = []
            for o in rec.get(key) or []:
                why = not_kept(o.get("link_text"), o.get("url"))
                if why:
                    count_not_kept(rec, why)
                    took[why] = took.get(why, 0) + 1
                else:
                    keep.append(o)
            if key not in rec or len(keep) == len(rec[key]):
                continue
            if keep:
                rec[key] = keep
            else:
                del rec[key]
            if key == "passed_over" and not rec.get("readable") and "reason" in rec:
                # the reason was written from the passed-over links' own texts: say it again from those left
                rec["reason"] = ("; ".join(f"{o['link_text']}: {o['why']}" for o in keep)
                                 or "no candidate document on this site could be read as the district's rules")
    return took


def held_text(name: str, url: str | None) -> str | None:
    """A document's text as it is cached beside its download, or None where it is not on this machine."""
    if not url:
        return None
    txt = raw_path(name, url).rsplit(".", 1)[0] + ".txt"
    if not os.path.exists(txt):
        return None
    with open(txt, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def repage(held: dict) -> dict:
    """Restate the page counts made before 2026-12-14, asking no site: {what was done: how many}. A record's count
    is recounted from its text where that is on this machine, else one is taken off; a reason that states a scan's
    pages has one taken off. It is to run once: a second run would take a second page off, so main() refuses where
    the store's meta already says how pages are counted."""
    did = {"recounted_from_the_text_on_this_machine": 0, "one_taken_off": 0, "no_pages_a_docx": 0,
           "reasons_restated": 0}
    for name, rec in held.items():
        if isinstance(rec.get("pages"), int):
            text = held_text(name, rec.get("document_url"))
            rec["pages"] = restated_pages(rec["pages"], text)
            did["no_pages_a_docx" if rec["pages"] is None else
                "recounted_from_the_text_on_this_machine" if text is not None else "one_taken_off"] += 1
        for o in rec.get("passed_over") or []:
            if isinstance(o.get("why"), str):
                o["why"], n = restated_sentence(o["why"])
                did["reasons_restated"] += n
        if isinstance(rec.get("reason"), str):
            rec["reason"], n = restated_sentence(rec["reason"])
            did["reasons_restated"] += n
    return did


def _write(held: dict, out_path: str, built: str | None = None) -> dict:
    """Write the store. `built` is the day of its last read: today, unless a pass that asked no site gives the day
    the store already carries (a scrub is not a read)."""
    read = [k for k, v in held.items() if v.get("readable")]
    left: dict = {}
    for v in held.values():
        for why, n in (v.get("not_kept") or {}).items():
            left[why] = left.get(why, 0) + n
    withcap = [k for k in read if "production_limit" in (held[k].get("passages") or {})]
    meta = {
        "version": VERSION, "built": built or _dt.date.today().isoformat(),
        "source": "each district's own rules document, at the URL its own site links",
        "index": "data/water/district_rule_docs.json",
        "documents_read": len(read), "districts": len(held),
        "with_a_production_passage": len(withcap),
        "with_a_per_acre_quantity": len([k for k in read
                                         if "per_acre_quantity" in (held[k].get("passages") or {})]),
        "looks_like_a_draft": sorted(k for k in read if held[k].get("looks_like_a_draft")),
        "a_draft_is_not_a_rule": (
            "a document can call itself rules and still be a proposal. One district's site posts a set of "
            "proposed rules carrying an outside commenter's redlines; its per-acre figures are a suggestion, "
            "not law. Any district flagged here is excluded from encoding until an adopted version is read. "
            "An empty flag is not proof of adoption — it means nothing in what was read says otherwise."),
        "how_the_document_is_chosen": (
            "a site can post a dozen documents that all name themselves rules. They are ranked by title and "
            "URL before anything is downloaded: a proposal sorts last, then a document ABOUT the rules (a "
            "clause-by-clause comparison, a question-and-answer sheet, a stakeholder deck), then an "
            "amendment, which carries the sections that changed and not the ones that did not; a title "
            "saying the document is adopted, approved, amended or in effect sorts first, and one saying it is a "
            "previous version sorts after those. Of the documents that tie, those whose titles state a day are "
            "taken latest first, in their own places on the page; the rest keep the order the site listed (the "
            "day and the word approved from 2026-12-13, when four districts' later rules were found unread "
            "beside the ones read). What is read is then checked for the word groundwater, because a county "
            "website files "
            "its district's rules beside a rules-of-decorum sheet and a pet ordinance; a document that fails "
            "that check is recorded under passed_over and the next candidate is opened."),
        "other_documents_named_rules": (
            "the rules-named documents on the same site that were not read, in rank order after the one that "
            "was. A district that later adopts the proposal listed there will need this file re-run. The "
            "public's comments on a proposal are not listed, nor any link that may name a person: a comment is "
            "filed under its writer's name, and no person's name is stored (not_kept counts them, from "
            "2026-12-13)."),
        "not_kept": dict(sorted(left.items())),
        "what_is_not_kept": "; ".join(f"{k}: {NOT_KEPT[k]}" for k in ("comments_on_a_proposal", "may_name_a_person")),
        "a_per_acre_quantity_is_not_a_cap": (
            "the count above is of documents that state some quantity per acre anywhere in the text. Several of "
            "those are not production caps: an application threshold, a historic-use allocation, an irrigation "
            "entitlement attached to existing rights. Which one a district's figure is has to be read."),
        "unreadable": {k: (v.get("reason") or v.get("download")) for k, v in held.items()
                       if not v.get("readable")},
        "how_pages_are_counted": HOW_PAGES_ARE_COUNTED,
        "method": ("one download at a time with a pause, into data/water/raw/district_rules/ which is not in "
                   "git; pdftotext -layout; then a regex per question collects up to four candidate passages "
                   "with the page and the nearest numbered heading above them."),
        "what_a_passage_is_not": (
            "a candidate for a person to read, not a district's rule. One page can carry a definition, a "
            "superseded limit, an exception and the operative cap, and a regex cannot tell them apart. The "
            "rule number beside a passage is the nearest numbered heading above it in the extracted text — a "
            "lead, not a citation, and wrong wherever a table or a two-column page breaks the order."),
        "nothing_is_encoded_here": (
            "data/water/district_rules.yaml takes a value only with its quoted rule number, chosen by someone "
            "who read around it. No value moves from this file to that one automatically."),
    }
    storeio.write_json(out_path, {"meta": meta, "districts": held}, indent=1, sort_keys=True)
    print(f"→ {out_path}: {len(held)} districts, {len(read)} documents read, "
          f"{len(withcap)} with a production passage")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--rescan", action="store_true",
                    help="re-read the documents already on disk and redo their passages; downloads nothing new")
    ap.add_argument("--repick", action="store_true",
                    help="also redo a district already read when a better-ranked document now exists "
                         "— what makes a doc_rank correction reach the store")
    ap.add_argument("--only", help="read again the districts whose name holds this, and no other")
    ap.add_argument("--scrub", action="store_true",
                    help="take out of the held lists of other documents what the index would now count and not "
                         "keep (a comment on a proposal, a link that may name a person); asks no site and keeps "
                         "the store's date")
    ap.add_argument("--repage", action="store_true",
                    help="restate the page counts made before 2026-12-14, which were one more than a PDF holds; "
                         "asks no site, keeps the store's date, and runs once")
    a = ap.parse_args(argv)
    if a.repage:
        with open(OUT, encoding="utf-8") as fh:
            doc = json.load(fh)
        if "how_pages_are_counted" in (doc.get("meta") or {}):
            print("the store's page counts are restated already: nothing done")
            return 0
        held = doc.get("districts") or {}
        did = repage(held)
        _write(held, OUT, built=(doc.get("meta") or {}).get("built"))
        print("restated: " + ", ".join(f"{n} {k}" for k, n in did.items()))
        return 0
    if a.scrub:
        with open(OUT, encoding="utf-8") as fh:
            doc = json.load(fh)
        held = doc.get("districts") or {}
        took = scrub(held)
        _write(held, OUT, built=(doc.get("meta") or {}).get("built"))
        print("taken out: " + (", ".join(f"{n} {k}" for k, n in sorted(took.items())) or "nothing"))
        return 0
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    if not a.build:
        ap.print_help()
        return 0
    build(a.limit, a.pause, rescan=a.rescan, repick=a.repick, only=a.only)
    return 0


if __name__ == "__main__":
    sys.exit(main())

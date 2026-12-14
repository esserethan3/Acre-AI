"""Find, for every groundwater authority, the document its own site publishes
as its rules — so that "86 districts unresearched" becomes 86 named documents
to read, or a recorded reason why there is none to name.

What this does and does not do
------------------------------
It fetches each district's home page and the pages its own navigation labels
as rules, regulations, governing documents or management plan; it collects the
candidate documents linked from those pages; and it asks each candidate's host
how big it is (HTTP HEAD, Content-Length only). It downloads no document and
extracts no rule. Reading a district's rules and quoting a limit with its rule
number is the next step and a different standard of proof; this one only makes
the queue real.

Politeness and access
---------------------
One request at a time with a pause, an identifying user agent, two pages deep
at most, and same-site links only. A site that refuses — a 403, a challenge
page, a login — is recorded as refused with its status and left alone. Nothing
here bypasses an access control, solves a challenge, or retries past a refusal.

Each site's robots.txt is asked for first and kept (robotsrule.py, from
2026-11-12; the crawls before that day asked no site): a page or document it
does not allow is not requested, nor is a redirect into one followed, and the
record says which. A site that refuses the file itself, or bars the home page,
is recorded as not reachable with that reason and refused_by_robots; one whose
robots.txt could not be reached at all is this crawl's failure, as any site
that does not answer. From 2026-11-16 a site or an address on the record of
refusals (refusalrecord.py) is not asked at all, and is recorded
refused_on_record; a refusal this crawl is given goes on that record.

Every candidate keeps the page it was found on and the link text that named
it, because "this PDF is the district's rules" is a claim that has to be
checkable, and the link the district wrote is the evidence for it.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import os
import re
import sys
import time
import urllib.parse as _up

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchguard                                                   # noqa: E402
import robotsrule                                                   # noqa: E402

import refusalrecord                                                   # noqa: E402
import storeio                                                      # noqa: E402

DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")
OUT = os.path.join(ROOT, "data", "water", "district_rule_docs.json")
VERSION = "district-rule-docs-9"
PAUSE_S = 1.0
TIMEOUT = 45
UA = "acre-ai water research (python-requests; groundwater district rules discovery)"
# Link text or href that a district uses for the page holding its rules.
# WHAT A DISTRICT CALLS THE PAGE ITS DOCUMENTS SIT ON. This already admitted
# "documents"; it did not admit the two other names for the same page, and two
# districts were lost to that alone — both link an ordinary .pdf named
# "District Rules", so nothing about the DOCUMENT filter was wrong. Uvalde
# County UWCD keeps its rulebook on a page called "Downloads" and Lone Wolf
# GWCD on one called "District Information", and the crawl never opened either.
# Only names demonstrated to hold a rulebook are added; both rank generic, so
# they are followed after every rules-named and rules-adjacent page and cannot
# crowd one out of the page budget.
# A FOURTH KIND OF PAGE NAME: the district is a DEPARTMENT of a county
# government, and the link to it is named after the district itself. Garza
# County UWCD publishes "Garza County UWCD Rules.pdf" on a page the county calls
# "UWCD/County Programs"; nothing in the vocabulary above names that page, so
# the crawl never opened it. Culberson County GCD sits the same way under
# "Ground Water Conservation". Measured against the 277 page URLs already held
# this adds exactly one match — Culberson's own home page — so it costs the
# six-page budget almost nothing, while "Conservation Tips", "Water Quality
# Analysis" and "Water Level Monitoring" do not match it.
#
# A FIFTH, and the one that hid the last of the four reachable-but-unlinked
# authorities. Real-Edwards CRD links its adopted rulebook — "2023 District
# Rules.pdf" — from a page it calls "District Overview". Nothing above named
# that page either, and the district read as publishing no rules for two
# reasons at once: its site was recorded unreachable before the Brotli decoder
# went in, and once readable, the only page carrying the link was one the
# vocabulary had no word for. Measured the same way against the 278 page URLs
# now held, "overview" adds exactly ZERO matches, so it costs the page budget
# nothing at all on the present corpus.
RULES_PAGE = re.compile(r"\b(rules?|regulat\w*|govern\w*|ordinance\w*|by[- ]?laws?|management[- ]plan|"
                        r"district[- ]rules|permit\w*|polic\w*|legal|documents?|downloads?|"
                        r"district[- ]inform\w*|resources?|overview)\b"
                        r"|(?:under)?ground[- ]?water[- ]?conservation|\buwcd\b|\bgcd\b", re.I)
# A candidate document: the district's own file, not a form or an agenda.
DOC_EXT = re.compile(r"\.(pdf|docx?|rtf)(\?|$)", re.I)
# WHY NOT \b. A filename separates its words with underscores as readily as with
# spaces or hyphens, and "_" is a word character, so \b never fires between "_"
# and the next letter. Southern Trinity GCD publishes its adopted rules as
# .../Southern_Trinity_..._Conservation_District_Rules.doc and read as publishing
# nothing at all: \brules?\b cannot see "_Rules", so the link failed the label
# gate and was never even fetched. The boundary that matters here is a LETTER on
# either side, not a word character — "_Rules", "-Rules" and " Rules" are the
# same word, while "overruled" is not. Both gates get it, because widening only
# the admitting one would let "Board_Minutes" through the gate meant to stop it.
_L, _R = r"(?<![A-Za-z])", r"(?![A-Za-z])"
SKIP_TEXT = re.compile(_L + r"(agenda|minutes|notice|newsletter|budget|audit|application|form|"
                       r"invoice|calendar|map|brochure)" + _R, re.I)
# Strongest signal first: what the link actually calls the document.
STRONG = re.compile(_L + r"(district[ _-])?rules?" + _R + r"|" + _L + r"regulations?" + _R, re.I)
# Pages that RULES_PAGE matches but that never hold a rulebook. The crawl may
# follow only a handful of pages per site, so one of these spends a slot that a
# real rules page needed. Two live examples: "polic\w*" in RULES_PAGE matches
# "privacy policy" and "police", which is how Uvalde's crawl spent its budget on
# /privacy-policy and the Corpus Christi ASR crawl ended up harvesting a police
# academy roster. This vetoes those without narrowing "Policies", which some
# districts do use as the nav name for their rules.
SKIP_PAGE = re.compile(r"(?:\bpolice\b|\bprivacy\b|\bmailing[- ]?list\b|\bsign[- ]?up\b|"
                       r"\bsubscribe\b|\bnewsletter\b|\baccessibility\b|\bsitemap\b|"
                       r"\blog[- ]?in\b|\bemployment\b|\bcareers?\b|\bjob[- ]openings?\b|"
                       r"\bstaff\b|\bboard[- ]members?\b|\bcontact[- ]us\b)", re.I)


def _abs(base: str, href: str) -> str:
    return _up.urljoin(base, html.unescape((href or "").strip()))


# A followed page's link label is kept as its role in a store only where it names a section of a site. A board
# member's page is often linked by the member's name alone, and no person's name is stored (2026-11-13).
_ROLE_WORDS = re.compile(
    r"\b(fees?|rates?|rules?|permits?|permitting|budgets?|audits?|financ\w*|forms?|documents?|docs|reports?|reporting|"
    r"production|orders?|resolutions?|meetings?|minutes|agendas?|notices?|hearings?|polic(?:y|ies)|plans?|data|wells?|"
    r"water|groundwater|board|directors?|district|about|contact|resources|registration|applications?|tax|transparency|"
    r"records|management|maps?|news|programs?|meters?|export|transport|owners?|information|adopted|approved|amended|"
    r"proposed|current|annual|fiscal|governing|rainwater|harvesting|conservation|education|aquifers?|monitoring|levels?|"
    r"quality|drought|rainfall|general|manager|public|home|schedules?|surcharges?|list|holders?|historical|use|calendar|"
    r"events?|deadlines?|moratorium|temporary|available|downloads?|view|elections?|history|privacy|accessibility|faqs?|"
    r"questions?|media|publications?|organizations?|mission|welcome|statements?|worksheets?|calculation|taxpayer|impact|"
    r"instructions|usage|reporting|abandoned|plugging|capping|assistance|educational|office|online|system|count(?:y|ies)|"
    r"jan|feb|mar|apr|may|jun|jul|aug|sept?|oct|nov|dec|january|february|march|april|june|july|august|september|"
    r"october|november|december)\b", re.I)
# every pair of adjacent capitalised words, overlapping, so a word of a section cannot shelter the name beside it
_NAME_PAIR = re.compile(r"(?=\b([A-Z][a-z'\-]+(?:\s+[A-Z]\.)?\s+[A-Z][a-z'\-]+)\b)")
# a title before a capitalised word outside the sections' words is a person's title and name ("Director Smith"),
# and so is the word in parentheses after one ("General Manager (Smith)")
_TITLED = re.compile(r"\b(?:Director|President|Vice|Secretary|Treasurer|Chair\w*|Member|Manager|Mr|Mrs|Ms|Dr|Hon)"
                     r"(?:\.?\s+|\s*\(\s*)([A-Z][a-z'\-]+)")


def page_role(label: str | None) -> str:
    """A followed page's link label as its role in a store, or "linked": kept only where it carries a word for a section
    of a site (fees, rules, permits, meetings, ...) and no run of capitalised words without one, which can be a person's
    name."""
    s = " ".join((label or "").split())[:60]
    if not s or not _ROLE_WORDS.search(s):
        return "linked"
    if any(not _ROLE_WORDS.search(m.group(1)) for m in (*_NAME_PAIR.finditer(s), *_TITLED.finditer(s))):
        return "linked"
    return s


# WHAT IS COUNTED AND NOT KEPT (2026-12-13). A district in rulemaking posts the public's comments on its draft beside
# the draft itself and files each under its writer's name: the name is in the link's text and in the file's address.
# The crawl of 2026-09-16 kept such links for three months. A comment is not the rules and is never read, so a link
# to one is counted on the district's record and neither kept nor followed; so is any other link whose words may be
# a person's name: an initial or a title before a capitalised word, or a common given name before a word that is no
# word for a document or a place (the given-name test, below). No person's name is stored.
_COMMENT = re.compile(_L + r"(comments?|suggestions?|suggested|recommendations)" + _R, re.I)
_ON_A_PROPOSAL = re.compile(_L + r"(propos\w+|drafts?|revisions?|rulemaking|amendments?)" + _R, re.I)
# a lone letter after one of these labels a part of a document ("Appendix B", "Zone A", "Rev C"), not a person
_LETTERED = frozenset(
    "appendix app annex exhibit attachment addendum schedule table figure fig form section sec part chapter subchapter "
    "article art title rule item tab option phase volume vol book zone area unit block tract class type group series "
    "plan rev revision version ver draft amendment no number category well lot".split())
_TOKEN = re.compile(r"[A-Za-z][A-Za-z'’]*\.?")
NOT_KEPT = {
    "comments_on_a_proposal": ("a link whose own words say it is comments, suggestions or recommendations on a "
                               "proposal, a draft, revisions or a rulemaking: the public's comments are filed under "
                               "their writers' names, and a comment is not the rules"),
    "may_name_a_person": ("a link whose text or file name holds an initial, a title or a common given name before a "
                          "word that is no word for a document or a place, as a person's name is written"),
    "a_page_about_one_permit_holder": ("a page that reports on one permit holder, linked by the holder's name and "
                                       "carrying it in its address"),
    "one_permit": ("a link to one permit, to an order issuing one or to a draft of one: a permit is issued to a holder "
                   "and filed under the holder's name, and it is no rule"),
}
# A PERMIT IS FILED UNDER ITS HOLDER'S NAME (2026-12-14). Brewster County GCD's site posts each production permit it
# has issued. The link reads "Production Permit" and the file is named for the permit's number and its holder. A
# link to a document whose text is a permit and nothing else is counted and not kept. Text that ends in another word
# (a permit application, the permit rules, permits) is not one permit.
_ONE_PERMIT = re.compile(
    r"(?:(?:an?|the|order|issuing|signed|filed|recorded|final|draft|proposed|amended|temporary|emergency|production|"
    r"operating|drilling|export|transport|historic|use|well|groundwater)\s+)*permit(?:\s+(?:no\s+)?[a-z]{0,4}\s*\d+)?",
    re.I)


# WORDS RUN TOGETHER (2026-12-14). Duval County GCD files its documents as "2026ProposedRules.pdf" and
# "...PublicHearingPermitApplications.pdf". No separator stands between the words, so no test saw one of them: the
# proposal was no proposal, the notice no notice, and a name written that way would have been no name. A capital
# after a small letter begins a word, and so does a capitalised word after a digit.
_RUN_TOGETHER = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z]{2})(?=[A-Z][a-z])|(?<=\d)(?=[A-Z][a-z])")
_WORD_THEN_DIGIT = re.compile(r"([A-Z][a-z]{2,})(?=\d)")


def apart(text: str | None) -> str:
    """Text with the words it runs together set apart: "2026ProposedRules" as "2026 Proposed Rules", "Rules2024" as
    "Rules 2024", "GCDRules" as "GCD Rules". A word begins at a capital, so a file named by a hash in small letters
    or in capitals stays whole and "15th" keeps its ending. One capital before a capitalised word is left joined:
    "DIstrict" and "FInal" are slips of the shift key, and set apart they would read as an initial and a name."""
    return _WORD_THEN_DIGIT.sub(r"\1 ", _RUN_TOGETHER.sub(" ", text or ""))


def file_words(url: str | None) -> str:
    """The words of the file's name in an address: its separators as spaces, its extension left off, and the words it
    runs together set apart."""
    tail = _up.unquote_plus(_up.urlparse(url or "").path.rsplit("/", 1)[-1])
    return apart(re.sub(r"[_+\-.]+", " ", re.sub(r"\.(pdf|docx?|rtf|xlsx?|csv)$", "", tail, flags=re.I))).strip()


def _initialed(text: str) -> bool:
    """An initial before a capitalised word, as a person signs ("J Smith", "J. Smith", "J. R. Smith"). A letter that
    labels a part of a document is not one ("Appendix B Rules"), nor the S of "U.S.", nor the article A or the pronoun
    I without a full stop, nor a letter before a word for a section of a site ("B Permits")."""
    toks = _TOKEN.findall(text or "")
    for i in range(len(toks) - 1):
        letter, nxt = toks[i].rstrip("."), toks[i + 1].rstrip(".")
        if len(letter) != 1 or not letter.isupper() or (letter in "AI" and not toks[i].endswith(".")):
            continue
        prev = toks[i - 1].rstrip(".") if i else ""
        if prev.lower() in _LETTERED or (prev, letter) == ("U", "S"):
            continue
        if len(nxt) >= 3 and nxt[0].isupper() and not _ROLE_WORDS.fullmatch(nxt):
            return True
    return False


def _titled(text: str) -> bool:
    """A person's title before a capitalised word that is no word for a section of a site ("Director Smith"), the
    word in parentheses too ("General Manager (Smith)") unless it is a word for a version of a document."""
    return any(not _ROLE_WORDS.fullmatch(m.group(1)) and m.group(1).lower() not in _A_VERSION
               for m in _TITLED.finditer(text or ""))


# THE GIVEN-NAME TEST (2026-12-13). The two tests above see a name written with an initial or a title. A look at
# Refugio GCD's rules page that day kept a link to alternate rule revisions filed under a first name and a surname,
# two plain words, which neither sees. A given name alone proves little, half the county names of Texas are one, so
# the test wants the word after it to be no word for a document, a body or a place.
_GIVEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "given_names.txt")
_given_names: frozenset | None = None
# a given name after one of these is a place ("San Antonio", "Santa Rita", "Fort Stockton", "Lake Travis")
_PLACE_BEFORE = frozenset("san santa st saint fort port mount mt lake point camp cape el la las los de del".split())
# places whose first word is a given name
_PLACE_PAIRS = frozenset({("jeff", "davis"), ("jim", "hogg"), ("jim", "wells"), ("tom", "green"), ("george", "west"),
                          ("rita", "blanca"), ("glenn", "heights")})
# the word after a given name that makes it no person: geography, an institution, or a word for a document
_AFTER_A_GIVEN_NAME = frozenset(
    "county counties creek river springs spring lake lakes valley ranch road street avenue park city bend hills hill "
    "mountains mountain peak chalk group formation aquifer sand sands shale limestone basin bay island pass draw "
    "branch fork canyon dam reservoir field unit lease pool school isd college university hospital church cemetery "
    "foundation trust estate estates subdivision addition tract survey up down analysis text summary number status "
    "act law code".split())
# words for a version of a document, which follow a title in parentheses ("General Manager (Version 20261015)")
_A_VERSION = frozenset("version ver rev revised revision revisions draft final alternate recommended updated dated "
                       "signed clean redline marked".split())
_SURNAME_FIRST = re.compile(r"\b([A-Z][A-Za-z'’\-]+),\s+([A-Z][A-Za-z]+)\b")


def given_names() -> frozenset:
    """Common given names, lower-case, from given_names.txt beside this file: a list of words, naming no one."""
    global _given_names
    if _given_names is None:
        with open(_GIVEN_PATH, encoding="utf-8") as fh:
            _given_names = frozenset(ln.strip() for ln in fh if ln.strip() and not ln.startswith("#"))
    return _given_names


def _no_surname(word: str) -> bool:
    """True where the word after a given name is a word for a document, a body or a place, or too short to tell."""
    w = word.lower()
    w = w[:-2] if w.endswith(("'s", "’s")) else w
    return len(w) < 3 or w in _AFTER_A_GIVEN_NAME or bool(_ROLE_WORDS.fullmatch(w))


def _given_named(text: str, lower_too: bool = False) -> bool:
    """A common given name before a word that is no word for a document or a place ("Jane Example Revisions"), or
    after a surname and a comma ("Example, Jane"). `lower_too` reads a name written all in small letters, as a file's
    name often is ("jane-example-revisions"); in a link's own text the two words want capitals."""
    given = given_names()
    cased = lambda w: w[:1].isupper() or (lower_too and w.islower())                    # noqa: E731
    toks = _TOKEN.findall(text or "")
    for i in range(len(toks) - 1):
        name, nxt = toks[i].rstrip("."), toks[i + 1].rstrip(".")
        if name.lower() not in given or not cased(name) or not cased(nxt):
            continue
        prev = toks[i - 1].rstrip(".").lower() if i else ""
        bare = nxt.lower().replace("’", "'")
        bare = bare[:-2] if bare.endswith("'s") else bare                       # "Jeff Davis's" is the county still
        if prev in _PLACE_BEFORE or (name.lower(), bare) in _PLACE_PAIRS or _no_surname(nxt):
            continue
        return True
    return any(m.group(2).lower() in given and not _no_surname(m.group(1))
               for m in _SURNAME_FIRST.finditer(text or ""))


def not_kept(label: str | None, url: str | None) -> str | None:
    """Why a link is counted and neither kept nor followed, a key of NOT_KEPT, or None where it may be kept. Only the
    link's own text and the file's name in its address are read; the test errs toward counting, and what it counts a
    person can still open on the district's site."""
    words = file_words(url)
    both = f"{label or ''} {words}"
    if _COMMENT.search(both) and _ON_A_PROPOSAL.search(both):
        return "comments_on_a_proposal"
    if any(_initialed(t) or _titled(t) for t in (label or "", words)):
        return "may_name_a_person"
    if _given_named(label or "") or _given_named(words, lower_too=True):
        return "may_name_a_person"
    if (DOC_EXT.search(url or "") or "drive.google.com" in (url or "")) and _ONE_PERMIT.fullmatch(
            re.sub(r"[^A-Za-z0-9]+", " ", label or "").strip()):
        return "one_permit"
    return None


def count_not_kept(rec: dict, why: str) -> None:
    """One more link counted on a record under the reason it is not kept."""
    left = rec.setdefault("not_kept", {})
    left[why] = left.get(why, 0) + 1


def _same_site(a: str, b: str) -> bool:
    ha, hb = _up.urlparse(a).netloc.lower(), _up.urlparse(b).netloc.lower()
    ha, hb = ha[4:] if ha.startswith("www.") else ha, hb[4:] if hb.startswith("www.") else hb
    return ha == hb and bool(ha)


def _links(text: str, base: str) -> list[tuple[str, str]]:
    out = []
    for m in re.finditer(r'<a[^>]*href="([^"#][^"]*)"[^>]*>(.*?)</a>', text, re.S | re.I):
        label = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        out.append((_abs(base, m.group(1)), label))
    return out


# A document a district EMBEDS rather than links. Mesa publishes its rulebook as
# a Google Drive viewer on its own rules page and links no file at all, so a
# crawl that reads only <a href> records the district as having published
# nothing — which is not true and is a worse answer than "not found yet".
EMBED = re.compile(r"<(?:iframe|embed|object)\b[^>]*>", re.I)
EMBED_SRC = re.compile(r'\b(?:data-src|src|data)="([^"#][^"]*)"', re.I)
EMBED_LABEL = re.compile(r'\b(?:aria-label|title)="([^"]*)"', re.I)
# Drive serves a file id behind a viewer path; the same id downloads from /uc.
DRIVE_FILE = re.compile(r"drive\.google\.com/file/d/([A-Za-z0-9_-]+)", re.I)
# What _drive_download REWRITES a viewer link into. The admissibility test in
# harvest() runs on the rewritten URL, so it has to match this form and not the
# /file/d/ one — testing the viewer pattern against an already-rewritten URL
# matches nothing, which is how the first version of this silently found zero.
DRIVE_DL = re.compile(r"drive\.google\.com/uc\?export=download", re.I)


def _drive_download(url: str) -> str | None:
    """The download URL for a Drive viewer link, or None if it is not one.

    This is the public share URL Google itself hands out for a file anyone can
    view; it opens nothing that the embed on the district's page does not
    already open, and it carries no credential.
    """
    m = DRIVE_FILE.search(url)
    if not m:
        return None
    out = f"https://drive.google.com/uc?export=download&id={m.group(1)}"
    rk = re.search(r"[?&]resourcekey=([^&\"']+)", url)
    return f"{out}&resourcekey={rk.group(1)}" if rk else out


def _embeds(text: str, base: str) -> list[tuple[str, str]]:
    """(url, label) for each embedded document, Drive links resolved to files."""
    out = []
    for tag in EMBED.findall(text or ""):
        m = EMBED_SRC.search(tag)
        if not m:
            continue
        url = _abs(base, m.group(1))
        lab = EMBED_LABEL.search(tag)
        label = re.sub(r"\s+", " ", html.unescape(lab.group(1))).strip() if lab else ""
        # An embed's aria-label is how the page names the file to a screen
        # reader, and on Drive it is the filename itself — the same evidence a
        # link's text gives, from the same page.
        out.append((_drive_download(url) or url, label))
    return out


def _looks_undecoded(body: str) -> bool:
    """True when a text/html 200 came back as something that is not markup.

    THE HEADER CANNOT ANSWER THIS. urllib3 leaves content-encoding in place
    whether or not it decoded the body, so `content-encoding: br` is present on
    a page that decoded perfectly and on one that did not. The body is the only
    honest witness: real markup has tags, and an undecoded Brotli stream has
    essentially none.

    The live case is Real-Edwards CRD, whose Sucuri proxy answers
    `content-encoding: br` whether or not the client advertises it. With no
    Brotli decoder installed the body is mojibake, the page parses to ZERO
    LINKS, and that reads exactly like a client-rendered site — which is how it
    was recorded. It is neither that nor a refusal. Naming a MISSING DECODER,
    which is this crawler's limitation and fixable here, keeps it apart from a
    district that declines to serve this crawler, which is the district's
    decision and is not ours to defeat.
    """
    head = body[:4000]
    return bool(head) and head.count("<") < 5


def _get(s, url: str) -> tuple[int, str, str]:
    """(status, final url, text). A refusal is a status, never an exception. A redirect a guarded session did not
    follow, the site's robots.txt not allowing its target (robotsrule.guard), comes back as its status, that target and
    no text: the caller asks the rule of the address it ended at, as it does of any other."""
    try:
        r = s.get(url, timeout=TIMEOUT, allow_redirects=True)
        to = robotsrule.barred_redirect(r)
        if to:
            return r.status_code, to, ""
        ct = (r.headers.get("content-type") or "").lower()
        if r.status_code == 200 and "html" in ct and _looks_undecoded(r.text):
            enc = (r.headers.get("content-encoding") or "an unknown coding").strip().lower()
            return r.status_code, r.url, (
                f"__error__the server answered 200 text/html but the body is not markup; it declares "
                f"content-encoding: {enc}, and nothing here decoded it — install that decoder (see "
                "requirements-optional.txt). A missing codec on this side, NOT a refusal by the district")
        body = r.text if "html" in ct and r.status_code == 200 else ""
        # A 200 is not proof of a page. TWDB serves its "404 Page Not Found"
        # under a success status, and a proxy in front of a district may answer
        # with its own error; either would otherwise be crawled as content.
        why = fetchguard.error_page_reason(body, ct) if body else None
        if why:
            return r.status_code, r.url, f"__error__{why}"
        return r.status_code, r.url, body
    except Exception as exc:                                        # noqa: BLE001
        return 0, url, f"__error__{type(exc).__name__}: {str(exc)[:120]}"


def _head(s, url: str) -> dict:
    try:
        r = s.head(url, timeout=TIMEOUT, allow_redirects=True)
        to = robotsrule.barred_redirect(r)
        if to:
            return {"status": r.status_code, "bytes": None, "content_type": None, "last_modified": None,
                    "redirects_to": to, "disallowed_by_robots": True}
        n = r.headers.get("Content-Length")
        return {"status": r.status_code, "bytes": int(n) if n and n.isdigit() else None,
                "content_type": (r.headers.get("content-type") or "").split(";")[0] or None,
                "last_modified": r.headers.get("Last-Modified")}
    except Exception as exc:                                        # noqa: BLE001
        return {"status": 0, "error": f"{type(exc).__name__}: {str(exc)[:100]}"}


NEAR_RULES = re.compile(r"\b(regulat\w*|govern\w*|ordinance\w*|by[- ]?laws?|management[- ]plan)\b", re.I)


def _page_rank(url: str, label: str) -> int:
    """Rank a candidate page: 0 says "rules", 1 is rules-adjacent, 2 is generic.

    The crawl follows only a handful of pages per site, so this decides which
    ones. It orders candidates; it never invents or rejects one.
    """
    if STRONG.search(label) or STRONG.search(url):
        return 0
    if NEAR_RULES.search(label) or NEAR_RULES.search(url):
        return 1
    return 2


DOC_TYPES = ("application/pdf", "application/msword", "application/rtf", "text/rtf",
             "application/vnd.openxmlformats-officedocument.wordprocessingml.document")


def _served_document(s, url: str, pause: float, robots=None) -> str | None:
    """The content type, when the server says this URL is a document.

    A THIRD KIND OF INVISIBLE RULEBOOK. Requiring .pdf in the URL dropped Drive
    links, which the last fix recovered by name. It also drops every district
    on a website builder that serves files from an opaque path: Gateway, Live
    Oak and San Patricio all link "Rules" and "Approved Rules" to
    nebula.wsimg.com/<hash>?AccessKeyId=..., which has no extension and is a
    716 KB, 352 KB and 294 KB application/pdf respectively. Naming the host
    would fix those three and miss the fourth builder, so the question is asked
    of the server instead: what do you serve here?

    ON THAT AccessKeyId. It is part of the public URL the district's own page
    prints, in the HTML, for every anonymous visitor; it is how that page's
    own "Rules" link works. It is not a credential of ours, it opens no
    account, and nothing is authenticated, paid for or bypassed to reach it —
    the same standing as the Drive download URL Google itself hands out. It is
    stored because it IS the document's address and provenance needs one.

    Only called for a link that has already passed the label filters, so a site
    costs a handful of HEAD requests, each after the same pause as a GET. Where
    the host's robots.txt does not allow the address, it is not asked (None).
    """
    if robots is not None and not robots.allows(url):
        return None
    time.sleep(robots.wait(url, pause) if robots is not None else pause)
    h = _head(s, url)
    ct = (h.get("content_type") or "").lower()
    return ct if any(ct.startswith(t) for t in DOC_TYPES) else None


# The names a robots.txt group may address this crawler by: the one it gives, and the library it is made of
# (robotsrule.py says why both). fetch_district_permit_registers.py looks at the same sites the same way.
ROBOT_NAMES = (UA, "python-requests")


def _robots_txt(s, origin: str) -> tuple[int, str]:
    """(status, text) of an origin's robots.txt, asked once; status 0 where no answer came."""
    try:
        r = s.get(origin + "/robots.txt", timeout=TIMEOUT, allow_redirects=True)
        return r.status_code, (r.text if r.status_code == 200 else "")
    except Exception:                                               # noqa: BLE001
        return 0, ""


class Robots(refusalrecord.Held):
    """The rule as this crawler asks it: each robots.txt through the look's own session, for this crawler's names, with
    the record of refusals in front of it (refusalrecord.py, from 2026-11-16). `by` names the crawler a refusal is given
    to: this one, or fetch_district_permit_registers.py, which looks at the same sites through this rule."""

    def __init__(self, s, by: str = "build_district_rule_docs"):
        super().__init__(lambda o: _robots_txt(s, o), ROBOT_NAMES, by)
        refusalrecord.watch(s, self)


def session_and_rule(by: str = "build_district_rule_docs"):
    """A session under this crawler's name, its redirects held to the rule, and the rule it asks."""
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = UA
    rb = Robots(s, by)
    robotsrule.guard(s, rb, time.sleep)
    return s, rb


def _declined(rb, url: str, status) -> dict:
    """The record of a site whose robots.txt does not let its pages be read: not reachable, with the rule's reason, and
    refused_by_robots where that is the site's word rather than this crawl failing to reach it; refused_on_record where
    the site or the address was on the record of refusals when this crawl began, and was not asked."""
    rec = {"reachable": False, "reason": rb.why_not(url), "status": status, "pages": [], "documents": [], "robots": rb.record()}
    on_record = getattr(rb, "on_record", None)
    if on_record is not None and on_record(url) is not None:
        rec["refused_on_record"] = True
    elif rb.reached(url):
        rec["refused_by_robots"] = True
    return rec


def discover(site: str, pause: float = PAUSE_S, max_pages: int = 6, session=None, robots=None) -> dict:
    """Candidate rule documents on one district's site, with where each was found. The site's robots.txt is asked
    first and kept: a page or document it does not allow is not requested."""
    s, rb = (session, robots) if session is not None and robots is not None else session_and_rule()
    if not rb.allows(site):
        return _declined(rb, site, None)
    status, final, text = _get(s, site)
    if final != site and not rb.allows(final):
        return _declined(rb, final, status)
    if text.startswith("__error__"):
        return {"reachable": False, "reason": text[len("__error__"):], "status": status, "pages": [], "documents": [],
                "robots": rb.record()}
    if status != 200 or not text:
        return {"reachable": False, "reason": f"the site answered HTTP {status} without a readable page",
                "status": status, "pages": [], "documents": [], "robots": rb.record()}

    pages = [{"url": final, "status": status, "role": "home"}]
    seen_pages, docs, seen_docs = {final}, [], set()
    left: dict = {"not_kept": {}}                                   # what is counted and not kept, by reason
    seen_left: set = set()

    def counted(label: str, url: str) -> bool:
        """True where a link that passed the label filters is counted and not kept (not_kept), once per address."""
        why = not_kept(label, url)
        if why and url not in seen_left:
            seen_left.add(url)
            count_not_kept(left, why)
        return bool(why)

    def harvest(page_url: str, page_text: str) -> None:
        # Linked files first, then embedded ones. An embed carries no file
        # extension in the page's own markup (a Drive viewer path has none at
        # all), so it is admitted on its label instead, which is the filename
        # the page gives a screen reader.
        for url, label in _links(page_text, page_url):
            # THE CHEAP TESTS RUN FIRST, and that ordering is what makes the
            # expensive one affordable. What the link CALLS the document costs
            # nothing to read; asking the server what it serves costs a request.
            named = apart(_up.unquote(url))                         # the address with its run-together words apart
            if SKIP_TEXT.search(label) or SKIP_TEXT.search(named.rsplit("/", 1)[-1]):
                continue
            if not (STRONG.search(label) or STRONG.search(named) or RULES_PAGE.search(label)):
                continue
            if counted(label, url):                                 # a comment on a proposal, or a person's name
                continue
            # A Drive viewer link carries no file extension, so requiring one
            # here silently dropped a whole class of rulebook: Guadalupe County
            # links "GCGCD Rules" — its adopted 71-page rules — as a plain
            # anchor to drive.google.com/file/d/…/view, and the district read as
            # publishing nothing. The embed branch below already resolved Drive
            # links; a link is the same document reached the same public way.
            served, barred = None, False
            drive = _drive_download(url)
            if drive:
                url = drive
            elif not DOC_EXT.search(url):
                # No extension and not Drive: ask the server rather than assume.
                # A navigation link answers text/html and is dropped here, which
                # is the cost of finding the ones that answer application/pdf.
                # Where the host's robots.txt does not let this crawler ask, a
                # link that names itself rules is kept on its label alone, as
                # not asked, so the record shows a rulebook a person may read;
                # any other is dropped unasked.
                if not rb.allows(url):
                    if not (STRONG.search(label) or STRONG.search(named)):
                        continue
                    barred = True
                else:
                    served = _served_document(s, url, pause, rb)
                    if not served:
                        continue
            if url in seen_docs:
                continue
            seen_docs.add(url)
            docs.append({"url": url, "link_text": label or None, "found_on": page_url,
                         # How this URL earned its place. An extension is the
                         # page's claim; a content type is the server's.
                         "admitted_by": ("its label alone: the host's robots.txt does not let this crawler ask "
                                         "what the URL serves" if barred else
                                         "the file extension in the URL" if not served else
                                         f"the server answering {served} for a URL with no extension"),
                         "served_content_type": served,
                         "names_itself_rules": bool(STRONG.search(label) or STRONG.search(named))})
            if barred:
                docs[-1]["disallowed_by_robots"] = True
        for url, label in _embeds(page_text, page_url):
            if url in seen_docs or not (DOC_EXT.search(url) or DRIVE_DL.search(url)):
                continue
            if SKIP_TEXT.search(label) or SKIP_TEXT.search(url.rsplit("/", 1)[-1]):
                continue
            if not (STRONG.search(label) or STRONG.search(url) or RULES_PAGE.search(label)):
                continue
            if counted(label, url):
                continue
            seen_docs.add(url)
            docs.append({"url": url, "link_text": label or None, "found_on": page_url,
                         "embedded": True,
                         "names_itself_rules": bool(STRONG.search(label) or STRONG.search(url))})

    harvest(final, text)
    # Follow the site's own rules-ish navigation, same site only, shallow.
    cand = [(u, label) for u, label in _links(text, final)
            if _same_site(u, final) and u not in seen_pages and not DOC_EXT.search(u)
            and (RULES_PAGE.search(label) or RULES_PAGE.search(u))
            and not (SKIP_PAGE.search(label) or SKIP_PAGE.search(u))
            and not not_kept(label, u)]                             # nor is a page linked under a person's name
    # The page budget is small and a site's nav is wide, so spend it on the
    # strongest names first: a link that says "rules" outranks one that says
    # "documents". Ties keep the page's own order.
    ranked = sorted(enumerate(cand), key=lambda e: (_page_rank(e[1][0], e[1][1]), e[0]))
    # A site links the same page from its menu, its sidebar and its footer. Left
    # as three candidates they would spend three of the few pages this crawl may
    # fetch on one URL, so the first (best-ranked) mention of a URL is the only
    # one kept.
    todo, seen_todo = [], set()
    for _, (url, _label) in ranked:
        if url in seen_todo:
            continue
        seen_todo.add(url)
        todo.append(url)
    for u in todo[: max_pages - 1]:
        if not rb.allows(u):
            pages.append({"url": u, "status": None, "role": "rules-page", "disallowed_by_robots": True})
            continue
        time.sleep(rb.wait(u, pause))
        st2, fin2, t2 = _get(s, u)
        if fin2 != u and not rb.allows(fin2):
            pages.append({"url": fin2, "status": None, "role": "rules-page", "disallowed_by_robots": True})
            continue
        pages.append({"url": fin2, "status": st2, "role": "rules-page"})
        if t2 and not t2.startswith("__error__"):
            seen_pages.add(fin2)
            harvest(fin2, t2)
    for d in docs:
        if d.get("disallowed_by_robots") or not rb.allows(d["url"]):
            d["disallowed_by_robots"] = True                       # named on a page that may be read; not asked itself
            continue
        time.sleep(rb.wait(d["url"], pause))
        d.update(_head(s, d["url"]))
    docs.sort(key=lambda d: (not d["names_itself_rules"], -(d.get("bytes") or 0)))
    return {"reachable": True, "status": status, "pages": pages, "documents": docs, "robots": rb.record(),
            **({"not_kept": left["not_kept"]} if left["not_kept"] else {})}


def scrub(held: dict) -> dict:
    """Take out of the held records what a crawl would now count and not keep, asking no site: {reason: links taken
    out}. A record gains the count, as a crawl's would carry it. Running it again takes nothing more out.

    A filter in this module reaches a new crawl only, and a district is crawled again when its last crawl found no
    document naming itself rules; the districts whose rulemaking pages listed the public's comments are not those. So
    the store is brought under the rule here, where it stands."""
    took: dict = {}
    for rec in held.values():
        for key, text_of in (("documents", lambda d: d.get("link_text")), ("pages", lambda p: None)):
            keep = []
            for item in rec.get(key) or []:
                why = not_kept(text_of(item), item.get("url"))
                if why:
                    count_not_kept(rec, why)
                    took[why] = took.get(why, 0) + 1
                else:
                    keep.append(item)
            if key in rec:
                rec[key] = keep
    return took


def recrawl_needed(rec: dict | None) -> bool:
    """True when a held record is worth crawling again.

    A ranking or filtering fix in this module is INERT without this, because
    build() skips any district already in the store — the same trap the
    doc_rank correction hit in fetch_district_rules.py, which needed --repick
    for the same reason. The test is per-district and needs no version
    bookkeeping: re-crawl only where the last crawl produced no document that
    names itself rules, which is exactly the population a page-filter fix can
    help. A district whose crawl already found a rules-named document is left
    alone, so a good record is never traded for a fresh one.

    A site that was unreachable stays in scope: a 503 may have been transient.
    An unreachable site with no website listed is not — there is nothing to
    crawl and re-asking changes nothing.

    THE SECOND CLAUSE EXISTS BECAUSE A FILTER FIX CAN ALSO DEMOTE. "Found
    nothing that names itself rules" is the right trigger for a fix that admits
    MORE, and it is useless for one that admits less: a district whose held
    record is wrong in the other direction passes the first test and is left
    alone with its wrong record. Saratoga UWCD is the live case — its rules-named
    document is agenda_rulemaking_notice_09282026.pdf, a notice of a hearing
    ABOUT rules, which the skip gate now catches and did not before. So a held
    document that names itself rules and would no longer survive SKIP_TEXT puts
    the district back in scope. This reads only what is already stored; it costs
    no request to decide.
    """
    if rec is None:
        return True
    if not rec.get("website"):
        return False
    if not any(d.get("names_itself_rules") for d in (rec.get("documents") or [])):
        return True
    return any(d.get("names_itself_rules")
               and (SKIP_TEXT.search(d.get("link_text") or "")
                    or SKIP_TEXT.search((d.get("url") or "").rsplit("/", 1)[-1]))
               for d in (rec.get("documents") or []))


NO_RULES_FOUND_AGAIN = ("the site was reached and no document naming itself rules, other than a proposal, was found on "
                        "the pages read, where the earlier look had found one: the earlier record is kept")
_A_PROPOSAL = re.compile(_L + r"(propos\w+|drafts?|redlines?)" + _R, re.I)


def _names_rules(rec: dict | None) -> bool:
    """True where a record holds a document that names itself rules and is no proposal, draft or redline."""
    return any(d.get("names_itself_rules")
               and not _A_PROPOSAL.search(f"{d.get('link_text') or ''} {file_words(d.get('url'))}")
               for d in (rec or {}).get("documents") or [])


def build(limit: int | None = None, pause: float = PAUSE_S, out_path: str = OUT,
          only_unresearched: bool = True, recrawl: bool = False, only: str | None = None) -> dict:
    """Look at each authority's site. `only` looks again at the authorities whose name holds it, held or not and
    whatever their rules' status, and leaves every other record and the day of the store's last whole crawl as they
    were: a district that adopts new rules posts them between the crawls, and its site alone is asked (2026-12-13)."""
    with open(DIRECTORY, encoding="utf-8") as fh:
        directory = json.load(fh)["districts"]
    held, built = {}, None
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            was_doc = json.load(fh)
        held = was_doc.get("districts") or {}
        built = (was_doc.get("meta") or {}).get("built") if only else None

    want = [d for d in directory
            if (not only_unresearched or d["rules_status"] == "NOT_RESEARCHED")]
    todo = [d for d in want if d["name"] not in held]
    again = []
    if recrawl:
        again = [d for d in want if d["name"] in held and recrawl_needed(held[d["name"]])]
        todo = todo + again
    if only:
        todo, again = [d for d in directory if only.lower() in d["name"].lower()], []
    print(f"{len(want)} authorities in scope, {len(held)} already looked at, {len(todo)} to go"
          + (f" ({len(again)} of them a re-crawl of a record that found no rules-named document)"
             if again else ""), flush=True)
    n = 0
    for d in todo:
        if limit is not None and n >= limit:
            break
        rec: dict = {"kind": d["kind"], "rules_status": d["rules_status"], "website": d["website"],
                     "contact_list": d["contact_list"],
                     "counties": (d.get("overlay") or {}).get("counties") or [],
                     "looked_at": _dt.date.today().isoformat()}
        if not d["website"]:
            rec.update({"reachable": False, "reason": "TWDB's directory lists no website for this authority",
                        "pages": [], "documents": []})
        else:
            rec.update(discover(d["website"], pause))
        was = held.get(d["name"])
        if only and was and was.get("reachable") and not rec.get("reachable"):
            # a look at one district that could not reach its site does not undo what an earlier look found
            rec = dict(was, looked_at_again={"on": rec["looked_at"], "why_not_read": rec.get("reason")})
        elif only and was and _names_rules(was) and not _names_rules(rec):
            # nor does one that reached the site and found no rules there, where the earlier look held some
            # (2026-12-14): Colorado County GCD's regulatory page came back once without its links, and Gonzales
            # County UWCD's with a draft alone, and each look had put that in place of the District's rules. A page
            # that loads another way on the day is not a district that took its rules down; the reader says so
            # itself if the document is gone.
            rec = dict(was, looked_at_again={"on": rec["looked_at"], "why_not_read": NO_RULES_FOUND_AGAIN})
        elif only and was:
            rec["looked_at_before"] = was.get("looked_at")
        held[d["name"]] = rec
        n += 1
        docs = rec.get("documents") or []
        named = sum(1 for x in docs if x.get("names_itself_rules"))
        print(f"  {d['name'][:52]:54} {'ok ' if rec.get('reachable') else 'no '}"
              f"{len(docs):2} candidate(s), {named} calling itself rules"
              + ("" if rec.get("reachable") else f" — {rec.get('reason', '')[:60]}"), flush=True)
        _write(held, out_path, built=built)
        time.sleep(pause)
    return _write(held, out_path, built=built)


def _write(held: dict, out_path: str, built: str | None = None) -> dict:
    """Write the store. `built` is the day of its last crawl: today, unless a pass that asked no site gives the day
    the store already carries (a scrub is not a look)."""
    vals = list(held.values())
    with_named = [k for k, v in held.items() if any(d.get("names_itself_rules") for d in (v.get("documents") or []))]
    with_any = [k for k, v in held.items() if (v.get("documents") or [])]
    unreachable = {k: v.get("reason") for k, v in held.items() if not v.get("reachable")}
    left: dict = {}
    for v in vals:
        for why, n in (v.get("not_kept") or {}).items():
            left[why] = left.get(why, 0) + n
    meta = {
        "version": VERSION, "built": built or _dt.date.today().isoformat(),
        "source": "each groundwater authority's own website, entered from the URL TWDB publishes for it",
        "directory": "data/water/gcd_directory.json",
        "authorities_looked_at": len(held),
        "with_a_document_naming_itself_rules": len(with_named),
        "with_any_candidate": len(with_any),
        "with_no_candidate": len(held) - len(with_any),
        "unreachable": unreachable,
        "documents": sum(len(v.get("documents") or []) for v in vals),
        "method": ("home page plus up to five pages the district's own navigation labels rules, regulations or "
                   "regulatory, governing or government documents, ordinances, bylaws, a management plan, "
                   "permitting, policies, legal or documents; the pages a link calls rules are followed first, "
                   "then the rules-adjacent ones, then the generic; same site only; one request at a time with "
                   "a pause; HTTP HEAD for each candidate's size. NOTHING IS DOWNLOADED and no rule is "
                   "extracted."),
        "with_no_candidate_means": ("no document this crawl could see from those pages, not that the district "
                                    "publishes no rules; a district that posts its rules behind a search form, "
                                    "a viewer or a login is counted here"),
        "access": ("a site that refuses is recorded with its status and left alone. No challenge is solved, no "
                   "login is attempted, no refusal is retried past. From 2026-11-12 each site's robots.txt is asked "
                   "for first and kept: a page or document it does not allow is not requested, nor a redirect into "
                   "one followed; the crawls before that day asked no site."),
        "refused_by_robots": sorted(k for k, v in held.items() if v.get("refused_by_robots")),
        "refused_on_record": sorted(k for k, v in held.items() if v.get("refused_on_record")),
        "not_kept": dict(sorted(left.items())),
        "what_is_not_kept": ("links counted on a district's record and neither kept nor followed, by reason: "
                             + "; ".join(f"{k}: {NOT_KEPT[k]}" for k in ("comments_on_a_proposal", "may_name_a_person"))
                             + ". No person's name is stored. From 2026-12-13; the records of the crawls before that "
                             "day were brought under it the same day without a new crawl (--scrub)."),
        "what_a_candidate_is_not": ("a candidate is a document the district's own page links under a rules-ish "
                                    "label. That is a lead, not a verified rule source: the file may be an old "
                                    "vintage, a summary, or a management plan rather than the adopted rules. "
                                    "Nothing enters data/water/district_rules.yaml until the text is read and the "
                                    "value is quoted with its rule number."),
    }
    storeio.write_json(out_path, {"meta": meta, "districts": held}, indent=1, sort_keys=True)
    print(f"→ {out_path}: {len(held)} authorities, {meta['documents']} candidate documents, "
          f"{len(with_named)} with one that calls itself rules, {len(unreachable)} unreachable")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, help="stop after N authorities this run")
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--all", action="store_true", help="include authorities whose rules are already read")
    ap.add_argument("--recrawl", action="store_true",
                    help="also crawl again any authority already in the store whose last crawl found "
                         "no document naming itself rules — what makes a page-filter fix reach the store")
    ap.add_argument("--only", help="look again at the authorities whose name holds this, and no other")
    ap.add_argument("--scrub", action="store_true",
                    help="take out of the held store what a crawl would now count and not keep (a comment on a "
                         "proposal, a link that may name a person); asks no site and keeps the store's date")
    a = ap.parse_args(argv)
    if a.scrub:
        with open(OUT, encoding="utf-8") as fh:
            doc = json.load(fh)
        held = doc.get("districts") or {}
        took = scrub(held)
        _write(held, OUT, built=(doc.get("meta") or {}).get("built"))
        print("taken out: " + (", ".join(f"{n} {k}" for k, n in sorted(took.items())) or "nothing"))
        return 0
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    if a.build:
        build(a.limit, a.pause, only_unresearched=not a.all, recrawl=a.recrawl, only=a.only)
    else:
        ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

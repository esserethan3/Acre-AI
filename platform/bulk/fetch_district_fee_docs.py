#!/usr/bin/env python3
"""Does the district PUBLISH its fee schedule? — the cheap question, asked
before anybody drafts a records request → data/water/district_fee_docs.json.

Why this runs first. build_district_fees.py established that 38 districts
address a production or export fee in their rules and do not state the rate
there: 3 give only a ceiling and 35 give no figure at all. The tempting next
step is to write 38 Public Information Act requests. That would be the wrong
order. A fee schedule or fee-adopting board order is an ordinary thing for a
district to publish, the crawl that already visited these sites was looking for
RULES and would not have recorded a fee schedule if it saw one, and asking an
office for a record that is already on its website wastes the office's time and
ours. So the site is searched first, and only what is genuinely not published
becomes a request.

NOTHING HERE ASKS ANYONE FOR ANYTHING. It reads public web pages, one at a
time with a pause, exactly as fetch_district_rules.py does. No form is
submitted, no message is sent, no access control is worked around: a refusal is
recorded as a refusal and the district is left alone.

WHAT A FINDING MEANS, and the limit on each:

  FEE_DOCUMENT_PUBLISHED   the site links or embeds a document whose own label
                           or filename names a fee schedule, a rate order, or a
                           resolution adopting fees. This says a CANDIDATE
                           DOCUMENT EXISTS AT A URL. It does not say what the
                           document contains, whether it is current, or what
                           the fee is — nothing here is read or parsed.
  REACHED_NO_FEE_DOCUMENT  the site was read and no such document was seen on
                           the pages this crawl followed. It is bounded by how
                           many pages were followed and by what the district
                           chose to label things, so it is evidence that a
                           request may be needed, not proof that nothing is
                           published.
  SITE_REFUSED             the site answered with a refusal or an error page.
                           Recorded and not worked around.
  NO_WEBSITE               no site is recorded for the district.

Usage:
  python3 platform/bulk/fetch_district_fee_docs.py [--limit N] [--pause 1.0] [--again] [--only NAME]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import robotsrule  # noqa: E402

import refusalrecord  # noqa: E402
from build_district_rule_docs import (  # noqa: E402
    _NAME_PAIR, _ROLE_WORDS, _TITLED,
    PAUSE_S, TIMEOUT, UA, _abs, _embeds, _get, _head, _links, _same_site, page_role,
)

VERSION = "district-fee-docs-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "district_fee_docs.json")
FEES = os.path.join(ROOT, "data", "water", "district_fees.json")
DOCS = os.path.join(ROOT, "data", "water", "district_rule_docs.json")

# A document whose LABEL names a fee. Deliberately narrow: an earlier pass over
# the existing crawl matched "resolution|schedule|order|policy" and returned an
# investment policy, a civil penalty schedule and a border-crisis proclamation —
# none of which is a fee schedule. A word about money or rates must appear.
FEE_DOC = re.compile(r"(fee\s*schedule|schedule\s*of\s*fees|fee\s*order|rate\s*order|production\s*fee|"
                     r"water\s*use\s*fee|export\s*fee|pumpage\s*fee|fees?\s*(?:and|&)\s*(?:rates|charges)|"
                     r"rates?\s*(?:and|&)\s*fees?|resolution[^\n]{0,40}fee|order[^\n]{0,40}fee|"
                     r"fee[^\n]{0,30}resolution|fee[^\n]{0,30}adopt)", re.I)
# A page worth following to look for one.
FEE_PAGE = re.compile(r"(fee|rate|permit|budget|board|financ|resolution|order|document|form)", re.I)
DOC_EXT = re.compile(r"\.(pdf|docx?|xlsx?)(?:$|\?)", re.I)
MAX_PAGES = 6
# A label that says the document is a PROPOSAL is not an adopted fee, and a
# label that says FORM is not a schedule of rates. Kinney County publishes a
# "Proposed Fee Schedule" and Brazoria a "Production Fee and Export Billing
# Form"; neither is evidence of an adopted rate, and both would read as one
# under a bare FEE_DOCUMENT_PUBLISHED.
PROPOSED = re.compile(r"\b(proposed|draft|for\s+consideration|notice\s+of\s+(?:proposed|hearing))\b", re.I)
FORMLIKE = re.compile(r"\b(form|application|worksheet|invoice|billing)\b", re.I)
YEAR = re.compile(r"\b(19|20)\d{2}\b")


# A NOTICE IS NOT A SCHEDULE. Brazos Valley's "District Export Fee Adoption FY 2027 Public Hearing Notice" and Kimble
# County's "Public Notice Water Export Fee" (found 2026-11-11) each name a fee, and each announces a hearing on one: a day,
# a place and no figure. Filed among the fee documents they made a district read as publishing its schedule, which is the
# finding that withdraws a records request. They are kept apart, as notices: a fee in the making is worth a second look
# after the day the notice names, and it is not a fee.
NOTICE = re.compile(r"\b(public\s+hearing|hearing\s+notice|notice\s+of\s+(?:a\s+)?(?:public\s+)?hearing|public\s+notice|"
                    r"rulemaking\s+(?:hearing\s+)?notice)\b", re.I)
NOTICE_IS = ("a notice announces a hearing or a rulemaking. It is not a fee schedule, nothing in it is read as a fee, and it does not "
             "make the district one that publishes its schedule. It is kept because a fee in the making is worth a second look "
             "after the day it names")


def names_someone(label: str | None) -> bool:
    """Whether a link's text may be a person's name: a run of capitalised words, or a title and a word, with none of
    the words for a section of a site, by the test page_role keeps for a followed page's label. A site's page for a
    director or a member of staff is linked by the person's name and carries it in its address (2026-12-13: a look at
    Brazos Valley GCD's site followed one, for "board" in its address). Such a link is not followed: no fee schedule
    is listed there, and a page that is not read leaves no address on the record. The text is read as written and with
    a file name's separators as spaces, so a name joined by hyphens is seen too."""
    for s in dict.fromkeys((" ".join((label or "").split()), " ".join(_spaced(label or "").split()))):
        if any(not _ROLE_WORDS.search(m.group(1)) for m in (*_NAME_PAIR.finditer(s), *_TITLED.finditer(s))):
            return True
    return False


def plain_file_name(label: str | None) -> bool:
    """Whether every word of a file's name is a word for a section of a site or one of FILE_WORDS, numbers apart: the
    test a file's name passes before it is kept as a document's label where the address names no file."""
    words = re.findall(r"[A-Za-z][A-Za-z']*", _spaced(label or ""))
    return bool(words) and all(w.lower() in FILE_WORDS or _ROLE_WORDS.fullmatch(w) for w in words)


def says_notice(doc: dict) -> bool:
    """Whether a document's own label or file name calls it a notice of a hearing or a rulemaking."""
    return bool(NOTICE.search(f"{doc.get('label') or ''} {_spaced(str(doc.get('url') or '').rsplit('/', 1)[-1])}"))


def split_notices(rec: dict) -> dict:
    """A look's record with the notices among its candidates set apart from its fee documents. A district whose only
    candidates are notices has shown no fee document."""
    docs = rec.get("documents") or []
    note = [dict(d, name_says_notice=True, what_a_notice_is=NOTICE_IS) for d in docs if says_notice(d)]
    if not note:
        return rec
    keep = [d for d in docs if not says_notice(d)]
    out: dict = dict(rec, documents=keep, notices=note)
    if out.get("finding") == "FEE_DOCUMENT_PUBLISHED" and not keep:
        out["finding"] = "REACHED_NO_FEE_DOCUMENT"
    return out


def _spaced(name: str) -> str:
    """A file name with the marks it uses for spaces read as spaces. A file is named "fee-schedule_FINAL.pdf" as
    readily as "Fee Schedule.pdf", and FEE_DOC's words are separated by whitespace: Barton Springs' schedule for fiscal
    year 2027, "BSEACD-FY27-fee-schedule_FINAL.pdf" behind a link reading only "View Document", matched nothing, where
    the year before's had matched on the "ADOPTED" that followed (found 2026-11-11). Only the separators change; the
    words still have to be FEE_DOC's."""
    return re.sub(r"(?:[-_+]|%20)+", " ", name)


def _rank(url: str, label: str) -> int:
    t = f"{label} {url}"
    if re.search(r"\bfee|\brate", t, re.I):
        return 0
    if re.search(r"budget|resolution|order|financ", t, re.I):
        return 1
    return 2


# The names a robots.txt group may address this crawler by: the one it gives, and the library it is made of
# (robotsrule.py says why both). The rule itself is robotsrule.Robots, which the other crawlers keep too: it was written
# here on 2026-11-11 and moved there on 2026-11-12, where a file is read as RFC 9309 sets out rather than by Python's
# own parser.
ROBOT_NAMES = (UA, "python-requests")
MAX_DELAY_S = robotsrule.MAX_DELAY_S
_origin = robotsrule.origin


def _robots_txt(s, origin: str) -> tuple[int, str]:
    """(status, text) of an origin's robots.txt, asked once; status 0 where no answer came."""
    try:
        r = s.get(origin + "/robots.txt", timeout=TIMEOUT, allow_redirects=True)
        return r.status_code, (r.text if r.status_code == 200 else "")
    except Exception:                                               # noqa: BLE001
        return 0, ""


class Robots(refusalrecord.Held):
    """The rule as this crawler asks it: each robots.txt through the look's own session, for this crawler's names, with
    the record of refusals in front of it (refusalrecord.py, from 2026-11-16): a site or an address on record is not
    asked, and a refusal the session is given goes on record.

    The looks of September 2026 asked no site this. What the rule is, and why a refusal and a failure to reach a site
    are filed apart, is in robotsrule.py."""

    def __init__(self, s):
        super().__init__(lambda o: _robots_txt(s, o), ROBOT_NAMES, "fetch_district_fee_docs", MAX_DELAY_S)
        self.s = s
        refusalrecord.watch(s, self)


FIRST_PAGES = 3                    # of the pages a document was found on before, how many are read ahead of the crawl
# Pages a person found a district's fee documents listed on, which the crawl from the home page does not reach. They
# are read after the pages a document was found on before, outside the page budget, and what they link is judged by
# FEE_DOC as any other page's is: the person points at a page and admits no document. An entry stays once a document
# is found there: a file's name given as link text is believed only on a page listed here (harvest).
#   Brazos Valley GCD (2026-12-13): its file browser lists each board meeting's packet under the meeting, some
#   hundreds of pages deep. Its fee schedule is adopted by resolution each November: the packet of 13 November 2025
#   holds the resolution adopting the 2026 schedule, with the schedule; that of 12 November 2026 the item on the 2027
#   one. The page of its 2026 export-fee hearing is left out: it lists the public's comments beside the notice.
POINTED = {
    "Brazos Valley Groundwater Conservation District": ("https://brazosvalleygcd.org/files/?catid=386",
                                                        "https://brazosvalleygcd.org/files/?catid=424"),
}
POINTED_ROLE = "where a person found a fee document listed"
# The words a file's name may hold, beside numbers and the words for a section of a site (_ROLE_WORDS), where the name
# is what goes on the record. Any other word may be a person's name: the page of a fee hearing lists the public's
# letters beside the district's own files, each under its writer's name ("…-proposed-2026-Fee-Schedule-11-11-25.pdf").
FILE_WORDS = frozenset("item adoption adopting adopt of the by for and to on a an in fy structure final signed "
                       "executed revised updated effective new copy no number exhibit attachment appendix memo "
                       "staff summary table tier year pdf doc docx xls xlsx".split())
NOT_ADMITTED = ("file names on this page that name a fee document, each at an address that carries no file name, "
                "and are not taken as candidates: the page is not one a person has looked at (POINTED), or the name "
                "holds a word outside the plain ones, which may be a person's name. The names are not kept; a person "
                "who looks at the page can point the locator at it")
FILE_LABEL = "a file's name given as the link text"          # matched_in, beside "link text" and "file name in the URL"
# What a script answers in Last-Modified is the script's to choose. Brazos Valley's file browser dates each answer by
# the request (2026-12-13: a download's Last-Modified was its own Date, to the second, and a cache gave a later HEAD
# the same moment back). So where a document is admitted by its link text, the header is kept with these words.
SCRIPT_DATED = ("the answer of a script that hands the file over, at an address that names no file. A script may "
                "date its answer by the request, this one's or an earlier one a cache kept, so this is not read as "
                "the day the document was made or changed")


def discover(site: str, pause: float = PAUSE_S, max_pages: int = MAX_PAGES, first: tuple = (), session=None,
             robots=None, pointed: tuple = ()) -> dict:
    """Fee-document candidates on one district's site, with where each was found. `first` names pages of the same
    site to read straight after the home page and outside the page budget: the pages an earlier look found a
    document on. A crawl from the home page follows whatever six links rank highest that day, and on 2026-11-11 that
    was six pages of Barton Springs' site and not the one its fee schedule has always been linked from. A caller that
    goes on to ask the site something more (whether a document it no longer links is still served) passes its own
    `session` and `robots`, so the site's robots.txt is asked for once. `pointed` names pages of the same site a person
    found a document listed on (POINTED): they are read after `first`, outside the page budget too."""
    import time

    s = session
    if s is None:
        import requests
        s = requests.Session()
        s.headers["User-Agent"] = UA
    rb = robots if robots is not None else Robots(s)
    if session is None:
        robotsrule.guard(s, rb, time.sleep)                           # a redirect into a disallowed page is not followed
    if not rb.allows(site):
        return {"finding": rb.finding(site), "reason": rb.why_not(site), "status": None, "pages": [], "documents": [], "robots": rb.record()}
    status, final, text = _get(s, site)
    if not text.startswith("__error__") and final != site and not rb.allows(final):
        return {"finding": rb.finding(final), "reason": rb.why_not(final), "status": status, "pages": [], "documents": [], "robots": rb.record()}
    if text.startswith("__error__"):
        why = text[len("__error__"):]
        # A reset, a timeout or a DNS failure is THIS crawler failing to reach
        # the site. An HTTP 403 or 406 is the site declining to serve it. Both
        # leave the question unanswered and only one of them is a refusal, so
        # they are not filed under the same name.
        reached = not re.match(r"(ConnectionError|Timeout|ReadTimeout|ConnectTimeout|SSLError|"
                               r"TooManyRedirects|ChunkedEncodingError)", why)
        return {"finding": "SITE_REFUSED" if reached else "SITE_UNREACHABLE", "reason": why,
                "status": status, "pages": [], "documents": [], "robots": rb.record()}
    if status != 200 or not text:
        return {"finding": "SITE_REFUSED", "reason": f"the site answered HTTP {status} without a readable page",
                "status": status, "pages": [], "documents": [], "robots": rb.record()}

    pages = [{"url": final, "role": "home", "status": status}]
    seen_pages, docs, seen_docs = {final}, [], set()

    def harvest(page_url: str, page_text: str, pointed_at: bool = False) -> int:
        """The page's fee-document candidates into `docs`; returns how many file names it passed over (NOT_ADMITTED)."""
        passed = 0
        for url, label in _links(page_text, page_url) + _embeds(page_text, page_url):
            if url in seen_docs:
                continue
            # A file browser links each file by its own name, from an address that carries none
            # ("?upf=dl&id=30459" behind "Item-4-Adoption-of-2027-Fee-Schedule.pdf", Brazos Valley's, found
            # 2026-12-13). The link's text is then the file's name: it is read with its separators as spaces, as a
            # name in the address is, and its extension says a document is served there. Such a name is believed only
            # on a page a person has looked at, and only where every word of it is a plain one: the name is what goes
            # on the record, and a file browser lists a hearing's letters from the public the same way.
            by_address = bool(DOC_EXT.search(url) or "drive.google.com" in url.lower())
            file_label = not by_address and bool(DOC_EXT.search(label.strip()))
            named = FEE_DOC.search(f"{label} {url} {_spaced(url.rsplit('/', 1)[-1])}"
                                   + (f" {_spaced(label)}" if file_label else ""))
            if not named:
                continue
            # WHERE the naming words sit decides what this record may claim. Some
            # districts hang their fee schedule off a link that reads only
            # "View Document >>", or off an icon with no text at all, and the
            # only words naming it as a fee schedule are in the file name. That
            # is still the district's own wording, but it is not a label, and a
            # record that says "the label is the only evidence" would be false.
            in_label = bool(FEE_DOC.search(label) or (file_label and FEE_DOC.search(_spaced(label))))
            if not by_address:
                if not (file_label and in_label):
                    continue
                if not (pointed_at and plain_file_name(label)):
                    passed += 1
                    continue
            seen_docs.add(url)
            t = f"{label} {url.rsplit('/', 1)[-1]}"
            yrs = sorted({m.group(0) for m in YEAR.finditer(t)})
            docs.append({"url": url, "label": label, "found_on": page_url,
                         **({"admitted_by": "its link text, a file's name with a document's extension: the address "
                                            "itself carries none"} if file_label else {}),
                         "matched_on": named.group(0)[:60],
                         "matched_in": (FILE_LABEL if file_label else
                                        "link text" if in_label else "file name in the URL"),
                         "name_says_proposed": bool(PROPOSED.search(t)),
                         "name_says_form": bool(FORMLIKE.search(t)),
                         "years_in_name": yrs,
                         "what_the_name_establishes": (
                             "that a document named this way is published at this URL, the naming words appearing in "
                             + ("the link's own text, which is the file's name" if file_label else
                                "the link's own text" if in_label else
                                "the file name in the URL and not in the link text, which names it no further") +
                             ". Nothing here is downloaded or read, so that naming is the only evidence: naming a "
                             "document 'Proposed' is not an adopted fee, naming it 'Form' is not a schedule of rates, "
                             "and a year in a name is the name's year, not a verified effective date")})
        return passed

    def noted(page: dict, passed: int) -> dict:
        return dict(page, fee_file_names_not_admitted=passed, why_not_admitted=NOT_ADMITTED) if passed else page

    pages[0] = noted(pages[0], harvest(final, text, final in pointed))
    for url in [u for u in dict.fromkeys(first) if _same_site(final, u)][:FIRST_PAGES]:
        if url in seen_pages:
            continue
        seen_pages.add(url)
        if not rb.allows(url):
            pages.append({"url": url, "role": "where a document was found before", "status": None, "disallowed_by_robots": True})
            continue
        time.sleep(rb.wait(url, pause))
        st, fin, body = _get(s, url)
        seen_pages.add(fin)
        if body.startswith("__error__"):
            pages.append({"url": url, "role": "where a document was found before", "status": st, "refused": body[len("__error__"):]})
            continue
        if fin != url and not rb.allows(fin):
            pages.append({"url": fin, "role": "where a document was found before", "status": None, "disallowed_by_robots": True})
            continue
        pages.append({"url": fin, "role": "where a document was found before", "status": st})
        if st == 200 and body:
            pages[-1] = noted(pages[-1], harvest(fin, body, url in pointed or fin in pointed))
    for url in [u for u in dict.fromkeys(pointed) if _same_site(final, u)]:
        if url in seen_pages:
            continue
        seen_pages.add(url)
        if not rb.allows(url):
            pages.append({"url": url, "role": POINTED_ROLE, "status": None, "disallowed_by_robots": True})
            continue
        time.sleep(rb.wait(url, pause))
        st, fin, body = _get(s, url)
        seen_pages.add(fin)
        if body.startswith("__error__"):
            pages.append({"url": url, "role": POINTED_ROLE, "status": st, "refused": body[len("__error__"):]})
            continue
        if fin != url and not rb.allows(fin):
            pages.append({"url": fin, "role": POINTED_ROLE, "status": None, "disallowed_by_robots": True})
            continue
        pages.append({"url": fin, "role": POINTED_ROLE, "status": st})
        if st == 200 and body:
            pages[-1] = noted(pages[-1], harvest(fin, body, True))
    budget = max_pages + sum(1 for p in pages if p["role"] in ("where a document was found before", POINTED_ROLE))
    # A link whose text is a file's name leads to the file, whatever its address looks like: it is harvest's to judge,
    # and is not followed as a page (a file browser's download links carry no extension in their addresses).
    cands = sorted({(u, l) for u, l in _links(text, final)
                    if _same_site(final, u) and FEE_PAGE.search(f"{l} {u}") and not DOC_EXT.search(u)
                    and not DOC_EXT.search(l.strip())},
                   key=lambda t: _rank(t[0], t[1]))
    for url, label in cands:
        if len(pages) >= budget or url in seen_pages or names_someone(label):
            continue
        seen_pages.add(url)
        if not rb.allows(url):
            pages.append({"url": url, "role": page_role(label), "status": None, "disallowed_by_robots": True})
            continue
        time.sleep(rb.wait(url, pause))
        st, fin, body = _get(s, url)
        if body.startswith("__error__"):
            pages.append({"url": url, "role": page_role(label), "status": st,
                          "refused": body[len("__error__"):]})
            continue
        if fin != url and not rb.allows(fin):
            pages.append({"url": fin, "role": page_role(label), "status": None, "disallowed_by_robots": True})
            continue
        pages.append({"url": fin, "role": page_role(label), "status": st})
        if st == 200 and body:
            pages[-1] = noted(pages[-1], harvest(fin, body))
    for d in docs:
        if not rb.allows(d["url"]):
            d["disallowed_by_robots"] = True                          # named on a page that may be read; not asked for itself
            continue
        time.sleep(rb.wait(d["url"], pause))
        d.update({k: v for k, v in _head(s, d["url"]).items() if k in ("status", "bytes", "last_modified")})
        if d.get("admitted_by") and d.get("last_modified"):
            d["last_modified_is"] = SCRIPT_DATED
    return split_notices({"finding": "FEE_DOCUMENT_PUBLISHED" if docs else "REACHED_NO_FEE_DOCUMENT",
                          "reason": None, "status": status, "pages": pages, "documents": docs,
                          "pages_followed": len(pages), "page_budget": max_pages, "robots": rb.record()})


def targets() -> list[tuple[str, str | None, list]]:
    """(district, website, counties) for every district whose fee amount its
    own rules do not state — the only districts worth this crawl."""
    with open(FEES, encoding="utf-8") as fh:
        fees = json.load(fh)["districts"]
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["districts"]
    out = []
    for n, r in sorted(fees.items()):
        # ASK THE QUESTION THE CRAWL IS FOR. This used to list the findings
        # worth searching, and a list has to be revisited every time the
        # vocabulary grows — it already missed one new finding once. The
        # question is single: do this district's rules settle its PRODUCTION
        # rate? One field answers it, and it is false for every case a list
        # would have had to enumerate: a ceiling, no figure at all, a figure
        # nobody classified, a figure the district merely MAY assess, a rate
        # that turns out to be charged on exported water, and a rate that
        # covers only one use class.
        if r.get("settles_a_production_rate"):
            continue
        out.append((n, (docs.get(n) or {}).get("website"), r.get("counties") or []))
    return out



KEPT_BECAUSE = ("a schedule a district has replaced is evidence of what the rate was and when it changed. A district that adopts "
                "one each fiscal year takes the old link down, and this look not finding the link is not the document ceasing to be")


def merge_look(rec: dict, was: dict | None, when: str, served=None) -> dict:
    """What a look that REACHED a site leaves on record beside the documents an earlier look found there.

    A document the earlier look found and this one did not is kept, marked with the day it was last seen linked and
    the look that did not find it, and never dropped. `served(url)` says what its address answers now ({"status",
    "bytes"}); with a document still served, a look that found no link leaves the district as publishing, and says
    why. The earlier look's pages are kept under looked_at_before. A look that could not reach the site at all is
    _keep_what_was_seen's case, not this one's."""
    if not was or rec.get("finding") in ("SITE_REFUSED", "SITE_UNREACHABLE"):
        return rec
    now = {d["url"] for d in rec.get("documents") or []}
    kept = []
    for d in was.get("documents") or []:
        if d["url"] in now:
            continue
        k = dict(d)
        k.setdefault("last_seen_linked", was.get("looked_at"))
        k["not_linked_at_the_look_of"] = when
        if served is not None:
            h = served(d["url"]) or {}
            k["at_its_address"] = {"looked": when, "status": h.get("status"), "bytes": h.get("bytes")}
            if h.get("disallowed_by_robots"):
                k["at_its_address"]["disallowed_by_robots"] = True
        k["why_it_is_kept"] = KEPT_BECAUSE
        kept.append(k)
    out: dict = dict(rec, documents=list(rec.get("documents") or []) + kept)
    # A notice an earlier look found is kept the same way (2026-12-13): a hearing's notice leaves a site's pages once
    # the hearing is held, and the record that it was posted is how a later look knows a schedule was due.
    seen_now = {n["url"] for n in rec.get("notices") or []} | now
    old_notices = [dict(n, **{"last_seen_linked": n.get("last_seen_linked") or was.get("looked_at"),
                              "not_linked_at_the_look_of": when})
                   for n in was.get("notices") or [] if n["url"] not in seen_now]
    if old_notices:
        out["notices"] = list(rec.get("notices") or []) + old_notices
    if kept and rec.get("finding") == "REACHED_NO_FEE_DOCUMENT" and any((k.get("at_its_address") or {}).get("status") == 200 for k in kept):
        out["finding"] = "FEE_DOCUMENT_PUBLISHED"
        out["finding_note"] = ("no fee document is linked on the pages this look followed; the documents an earlier look found are still "
                               "served at their own addresses, so the district is still publishing them")
    out["looked_at_before"] = {"looked_at": was.get("looked_at"), "finding": was.get("finding"), "pages": was.get("pages") or [],
                               "pages_followed": was.get("pages_followed")}
    return out


def _keep_what_was_seen(rec: dict, was: dict | None) -> dict:
    """Stop a failed connection from reading as 'this district publishes nothing'.

    Southwestern Travis was crawled twice in one morning: the first run fetched
    two adopted fee schedules, HTTP 200, byte counts and all; an hour later the
    connection would not open. Writing the second result plainly would have
    replaced two documents we had actually seen with silence, and silence here
    is what sends someone to file a records request. So when a run cannot reach
    a site, whatever an earlier run saw is carried forward under `previously`,
    stamped with the date it was seen. It is dated evidence from another run,
    never presented as what this run found.
    """
    if rec.get("finding") not in ("SITE_UNREACHABLE", "SITE_REFUSED") or not was:
        return rec
    if was.get("finding") in ("SITE_UNREACHABLE", "SITE_REFUSED"):
        was = was.get("previously") or {}                       # what was last SEEN, however many looks ago
    if was.get("finding") not in ("FEE_DOCUMENT_PUBLISHED", "REACHED_NO_FEE_DOCUMENT"):
        return rec
    rec["previously"] = {
        "finding": was["finding"],
        "looked_at": was.get("looked_at"),
        "documents": was.get("documents") or [],
        "what_this_is": (("what an EARLIER run of this crawler saw, kept because this run could not reach the "
                          "site at all. It is evidence from that date, not from this one, and a district with a "
                          "document here must not be turned into a records request on the strength of our "
                          "failed connection") if rec["finding"] == "SITE_UNREACHABLE" else
                         ("what an EARLIER look saw, kept because at this one the site turned this crawler away, by its "
                          "robots.txt or by its answer. It is evidence from that date. Nothing of the site is read again "
                          "by this crawler while that stands, and what was read before is not unread by it")),
    }
    return rec


def _seen_before(was: dict | None) -> dict | None:
    """The record of the last look that SAW the site: this one, or the one a refused or unreachable look kept."""
    if was and was.get("finding") in ("SITE_UNREACHABLE", "SITE_REFUSED"):
        return was.get("previously")
    return was


def _served(s, rb: Robots, url: str, pause: float) -> dict:
    """What a document's own address answers now, asked only where the site's robots rule lets it be."""
    if not rb.allows(url):
        return {"status": None, "bytes": None, "disallowed_by_robots": True}
    time.sleep(rb.wait(url, pause))
    return _head(s, url)


def settle(was: dict | None, rec: dict, today: str) -> dict:
    """The record to hold after a look. It is the look's own, with one exception: a look that could not REACH a site an
    earlier look had read leaves that sighting standing, with the day it was tried and why it failed. A connection that
    reset on the day of a second look is no news about the district, and must not turn a district with a published
    schedule into one to be asked for it. A site that turned the crawler away is news, and its record changes."""
    if rec.get("finding") == "SITE_UNREACHABLE" and was and was.get("finding") in ("FEE_DOCUMENT_PUBLISHED", "REACHED_NO_FEE_DOCUMENT"):
        tried = list(was.get("not_reached_at_a_later_look") or []) + [{"looked_at": today, "reason": rec.get("reason"), "robots": rec.get("robots")}]
        return dict(was, not_reached_at_a_later_look=tried)
    return rec


def look(name: str, site: str, counties: list, was: dict | None, pause: float = PAUSE_S, today: str | None = None) -> dict:
    """One district's site looked at, and the record that look leaves: its robots.txt asked first, the pages an earlier
    look found a document on read ahead of the crawl, and what that look found kept beside what this one finds."""
    import requests
    today = today or _dt.date.today().isoformat()
    s = requests.Session()
    s.headers["User-Agent"] = UA
    rb = Robots(s)
    robotsrule.guard(s, rb, time.sleep)                               # a redirect into a disallowed page is not followed
    seen = _seen_before(was)
    first = tuple(dict.fromkeys(d["found_on"] for d in (seen or {}).get("documents") or [] if d.get("found_on")))
    rec = discover(site, pause=pause, first=first, session=s, robots=rb, pointed=POINTED.get(name, ()))
    rec.update({"district": name, "counties": counties, "website": site, "looked_at": today})
    if rec["finding"] in ("SITE_UNREACHABLE", "SITE_REFUSED"):
        return _keep_what_was_seen(rec, was)
    return merge_look(rec, seen, today, served=lambda u: _served(s, rb, u, pause))

def meta_of(held: dict, targeted: int, dropped: list, retried: list, today: str) -> dict:
    """The store's account of itself, counted from the records it holds."""
    by = {}
    for r in held.values():
        by[r["finding"]] = by.get(r["finding"], 0) + 1
    meta = {
        "version": VERSION, "retrieved": today,
        "why": ("asked before any records request is drafted: a district that publishes its fee schedule should not be "
                "asked for it. Only what is genuinely not published becomes a request"),
        "districts_targeted": targeted, "districts_looked_at": len(held),
        "dropped_because_their_rules_now_settle_the_rate": dropped,
        "unreachable_retried_once": retried,
        "by_finding": dict(sorted(by.items(), key=lambda kv: -kv[1])),
        "finding_meanings": {
            "FEE_DOCUMENT_PUBLISHED": ("the site links or embeds a document whose own label names a fee schedule, rate "
                                       "order or fee-adopting resolution. A CANDIDATE AT A URL — nothing here is "
                                       "downloaded, read or parsed, and no fee is known from it"),
            "REACHED_NO_FEE_DOCUMENT": ("the site was read and no such document was seen on the pages followed. "
                                        "Bounded by the page budget and by how the district labels things"),
            "SITE_REFUSED": ("the site DECLINED to serve this crawler — its robots.txt disallows the page to crawlers, "
                             "asks them to wait longer between requests than a look waits or was itself refused, or "
                             "the site answered an HTTP refusal or an error page. Recorded and not worked around; the "
                             "reason says which"),
            "SITE_UNREACHABLE": ("this crawler could not reach the site at all: the connection was reset, timed out or "
                                 "failed to resolve. That is a limitation of this crawl, not a decision by the "
                                 "district, and it may well succeed on a later run"),
            "NO_WEBSITE": "no website is recorded for the district",
        },
        "label_matching": ("a document is admitted only when its own label or filename names a FEE — an earlier pass "
                           "matching resolution|schedule|order|policy returned an investment policy, a civil penalty "
                           "schedule and a border-crisis proclamation, none of which is a fee schedule"),
        "method": ("the site's robots.txt is asked for first and followed, for the name this crawler gives and for the "
                   "library it is made of, and its Crawl-delay is kept; then one page at a time with a pause, the same "
                   "session and the same error-page guard fetch_district_rules.py uses, the pages an earlier look found a "
                   "document on read first. No form is submitted and no access control is worked around"),
        "robots": {"origins_asked": sum(len(r.get("robots") or {}) for r in held.values()),
                   "districts_looked_at_since_robots_was_asked": sum(1 for r in held.values() if r.get("robots")),
                   "by_what_it_said": {k: sum(1 for r in held.values() for v in (r.get("robots") or {}).values() if v.get("says") == k)
                                       for k in ("read", "none published", "refused", "not reached")},
                   "the_looks_of_september_2026_asked_no_site": (
                       "a record with no `robots` entry is a look made before 2026-11-11, when no site was asked for its "
                       "robots.txt. What such a look read stays on the record, dated; a look made since follows the rule")},
        "page_budget_per_site": MAX_PAGES,
        "documents_found": sum(len(r.get("documents") or []) for r in held.values()),
        "notices_found": sum(len(r.get("notices") or []) for r in held.values()),
        "a_notice_is_not_a_schedule": NOTICE_IS,
        "documents_labelled_proposed": sum(1 for r in held.values() for d in (r.get("documents") or [])
                                           if d.get("name_says_proposed")),
        "documents_labelled_form": sum(1 for r in held.values() for d in (r.get("documents") or [])
                                       if d.get("name_says_form")),
        "records_requests_this_avoids": sum(1 for r in held.values() if r["finding"] == "FEE_DOCUMENT_PUBLISHED"),
        "limitations": [
            "FEE_DOCUMENT_PUBLISHED means a candidate document exists at a URL. It is not a fee, not a current fee, "
            "and not evidence that the document says what its label says.",
            "Each document records whether the naming words sit in the link text or only in the file name in the "
            "URL. Some districts link a fee schedule from text reading only 'View Document', or from an icon with no "
            "text at all; the file name is still the district's own wording, but a record naming the link text as its "
            "evidence when the link text is empty would be false.",
            "A file browser lists each file by its own name, at an address that names none. Such a link is taken as a "
            "candidate only on a page a person has looked at and listed in the locator (POINTED), and only where "
            "every word of the file's name is a plain one; the document then says it was admitted by its link text. "
            "Anywhere else such names are counted on the page's record (fee_file_names_not_admitted) and not kept: "
            "the page of a hearing lists the public's letters beside the district's own files, each under its "
            "writer's name. A link whose text may be a person's name is not followed as a page.",
            "REACHED_NO_FEE_DOCUMENT is bounded by the page budget and by the district's own labelling. It is a reason "
            "to consider a request, not proof that nothing is published.",
            "A refusal is recorded and the district is left alone. Nothing here retries a refusal differently, changes "
            "identity, or works around any access control.",
            "SITE_REFUSED and SITE_UNREACHABLE are kept apart. A district that declines to serve this crawler has made "
            "a decision; a connection that reset is this crawl failing, and reporting the second as the first would "
            "blame the district for our own network.",
            "The crawl is BOUNDED and its result varies between runs. It follows at most a handful of pages per site "
            "and which ones depends on link order, so a district's document list is what THIS run found, not "
            "everything the district publishes. Two full runs the same morning differed on four districts: Kinney "
            "returned one document then two, Goliad read clean then reset, Brewster was unreachable twice then "
            "served a fee document, and Southwestern Travis served two fee schedules, then nothing, then one. "
            "The number of documents a district publishes did not change in those hours; what this crawler could "
            "see did.",
            "This store ACCUMULATES ACROSS RUNS. Re-running resumes: a settled district is kept and only a site "
            "we failed to reach is tried again, so 'every district reached' can be the union of several passes "
            "rather than one clean sweep. Each district carries the date it was looked at; the store as a whole "
            "is not a single instant.",
            "SITE_UNREACHABLE is transient by nature — a reset on one run and a clean read on the next. A district in "
            "that state should be re-crawled before anyone concludes anything about it, and must not be turned into a "
            "records request on the strength of a failed connection.",
            "Labels and page names are captured VERBATIM from the site, so one of them can itself contain a dollar "
            "figure — a district names one page 'District Rules Effective January 1, 2025 A $200 fee per "
            "application'. That figure is the site's own wording quoted back, not a fee this store asserts: no field "
            "here holds a fee, and every dollar sign in this file sits inside text copied from a district's page.",
            "A document's LABEL is all that is known about it. 'Proposed' in a label is flagged and is not an adopted "
            "fee; 'Form' is flagged and is not a schedule of rates; a year in a label is the label's year and not a "
            "verified effective date. Nothing in this store is downloaded, opened or parsed.",
            "This store says nothing about what any district charges. Fee values live in district_fees.json and only "
            "where a district's own rules state them.",
        ],
    }
    return meta


def build(limit: int | None = None, pause: float = PAUSE_S, out_path: str = OUT,
          refresh: bool = False, again: bool = False, only: str = "") -> dict:
    # Resuming is the default: a settled finding is kept and only a refusal or an
    # unreachable site is tried again, so a re-run costs a handful of requests
    # instead of 38 sites' worth. That thrift has one sharp edge — a record
    # written by an older version of this file keeps ITS fields forever, and a
    # store can end up half one shape and half another. --refresh discards what
    # is held and crawls every district again; it is what any change to the
    # shape of a record requires.
    # `only` looks once more at the districts whose name holds it, and at no other (2026-12-13): a person found a
    # district's schedule on a page the crawl does not reach, and one district's look is no reason to ask every
    # other district's site again. Every other record stays as it is, and the store keeps the day of its last whole
    # run, since each record carries its own.
    prior, prior_meta, prior_day = {}, {}, None
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            _held = json.load(fh)
        prior, prior_meta = _held.get("districts") or {}, _held.get("meta") or {}
        prior_day = prior_meta.get("retrieved")
    if only and refresh:
        raise SystemExit("--only looks at the districts it names and keeps the rest: it cannot be given with --refresh")
    held = {} if refresh else dict(prior)
    todo = targets()
    # A DISTRICT THAT NO LONGER NEEDS SEARCHING LEAVES. Guadalupe was crawled
    # while its rate was unclassified; the rate has since been read out of its
    # own rules, so the question this store answers no longer arises for it.
    # Keeping the record would leave the store describing a search it would not
    # now perform, and the count of districts searched would drift from the
    # rule that produces them.
    wanted = {n for n, _, _ in todo}
    dropped = sorted(n for n in held if n not in wanted)
    for n in dropped:
        del held[n]
    done = 0
    today = _dt.date.today().isoformat()
    missed: list = []                                               # not reached at this run's first attempt
    for name, site, counties in todo:
        # --again looks at every district once more, and not twice in a day: a district replaces its schedule each
        # fiscal year, and a settled finding kept for ever is how Barton Springs' FY25 schedule outlived its successor.
        if only and only.lower() not in name.lower():
            continue
        settled = name in held and held[name].get("finding") not in (None, "SITE_REFUSED", "SITE_UNREACHABLE")
        if settled and not ((again or only) and held[name].get("looked_at") != today):
            continue
        if limit is not None and done >= limit:
            break
        if not site:
            held[name] = {"district": name, "finding": "NO_WEBSITE", "counties": counties,
                          "website": None, "looked_at": today}
            continue
        rec = look(name, site, counties, prior.get(name), pause=pause, today=today)
        held[name] = settle(prior.get(name), rec, today)
        if rec["finding"] == "SITE_UNREACHABLE":
            missed.append(name)
        done += 1
        print(f"  {rec['finding']:<24} {name[:46]:<46} {len(rec.get('documents') or [])} doc(s)", flush=True)
    # ONE SECOND ATTEMPT AT THE SITES WE FAILED TO REACH. Two full runs of this
    # crawler an hour apart disagreed about two districts: Goliad read clean on
    # one and reset on the other, and Southwestern Travis went from publishing
    # two fee schedules — fetched, HTTP 200, byte counts recorded — to
    # unreachable. Settling for the failed connection would have dropped two
    # real documents and pushed a district toward a records request it does not
    # need. Only SITE_UNREACHABLE is retried: that is our connection failing. A
    # SITE_REFUSED district has made a decision and is left alone.
    retried = []
    for name in list(dict.fromkeys(missed + [n for n, r in held.items() if r.get("finding") == "SITE_UNREACHABLE"])):
        if only and only.lower() not in name.lower():
            continue
        site = held[name].get("website")
        if not site:
            continue
        time.sleep(pause)
        # the sighting to carry forward is whatever was last really seen, which the store's own record holds
        rec: dict = dict(look(name, site, held[name].get("counties") or [], prior.get(name) or held[name], pause=pause, today=today), attempts=2)
        retried.append({"district": name, "first": "SITE_UNREACHABLE", "second": rec["finding"]})
        if rec["finding"] != "SITE_UNREACHABLE" or name not in prior or prior[name].get("finding") not in ("FEE_DOCUMENT_PUBLISHED", "REACHED_NO_FEE_DOCUMENT"):
            held[name] = rec                                         # reached at the second attempt, or never seen before
        print(f"  retry {rec['finding']:<24} {name[:46]:<46} {len(rec.get('documents') or [])} doc(s)", flush=True)

    meta = meta_of(held, len(todo), dropped, retried, (prior_day or today) if only else today)
    if only:                                           # the sites the last whole run tried twice stay on its record
        meta["unreachable_retried_once"] = list(prior_meta.get("unreachable_retried_once") or []) + retried
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "districts": held}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--refresh", action="store_true",
                    help="ignore what is held and crawl every district again (required after any change "
                         "to the shape of a record, which resuming would otherwise leave half-applied)")
    ap.add_argument("--again", action="store_true",
                    help="look once more at every district not looked at today, the pages its documents were found on "
                         "first, and keep what an earlier look found beside what this one finds")
    ap.add_argument("--only", default="",
                    help="look once more at the districts whose name holds this, and at no other; every other record, "
                         "and the day of the store's last whole run, stay as they are")
    a = ap.parse_args(argv)
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    m = build(limit=a.limit, pause=a.pause, refresh=a.refresh, again=a.again, only=a.only)
    print(f"{m['districts_looked_at']} of {m['districts_targeted']} districts looked at: {m['by_finding']} → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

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
  python3 platform/bulk/fetch_district_fee_docs.py [--limit N] [--pause 1.0]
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
import urllib.parse as _urlp  # noqa: E402
import urllib.robotparser as _robotparser  # noqa: E402

from build_district_rule_docs import (  # noqa: E402
    PAUSE_S, TIMEOUT, UA, _abs, _embeds, _get, _head, _links, _same_site,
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


# The names a robots.txt group may address this crawler by: the one it gives, and the library it is made of. Python's
# parser matches a group against the part of a client's name before its first "/", so a name that begins "Mozilla/5.0"
# would be held to the "*" group alone, and a site that bars python-requests by name would be read anyway.
ROBOT_NAMES = (UA, "python-requests")
MAX_DELAY_S = 60.0                 # a Crawl-delay is kept up to this; a site asking for longer is left for a person


def _origin(url: str) -> str:
    u = _urlp.urlparse(url)
    return f"{u.scheme}://{u.netloc}".lower()


def _robots_txt(s, origin: str) -> tuple[int, str]:
    """(status, text) of an origin's robots.txt, asked once; status 0 where no answer came."""
    try:
        r = s.get(origin + "/robots.txt", timeout=TIMEOUT, allow_redirects=True)
        return r.status_code, (r.text if r.status_code == 200 else "")
    except Exception:                                               # noqa: BLE001
        return 0, ""


class Robots:
    """What each origin's robots.txt lets this crawler read, asked once an origin and before any page of it.

    The looks of September 2026 asked no site this. A rule that is published is followed: a page it disallows is not
    requested, and its Crawl-delay is kept between requests. No file (404 and the like) is no rule. Where the rule
    cannot be known, nothing of that origin is read at this look, and which kind of unknown it is stays on the record:
    a refusal of the file itself (401, 403, 407) is the site declining, and is not tried another way; a rate limit, a
    server error or no answer at all is this look failing to reach the site, which a later look may not."""

    def __init__(self, s):
        self.s, self.by = s, {}

    def rule(self, url: str) -> dict:
        o = _origin(url)
        if o not in self.by:
            status, text = _robots_txt(self.s, o)
            parser, delay = None, None
            if status == 200:
                parser = _robotparser.RobotFileParser()
                parser.parse(text.splitlines())
                says = "read"
                for name in ROBOT_NAMES:
                    try:
                        d = parser.crawl_delay(name)
                        delay = max(delay or 0.0, float(d)) if d else delay
                    except (TypeError, ValueError):
                        pass
            elif status in (401, 403, 407):
                says = "refused"
            elif status in (0, 429) or status >= 500:
                says = "not reached"
            else:
                says = "none published"
            self.by[o] = {"status": status, "says": says, "parser": parser, "crawl_delay": delay}
        return self.by[o]

    def allows(self, url: str) -> bool:
        r = self.rule(url)
        if r["says"] == "none published":
            return True
        if r["says"] in ("refused", "not reached") or (r["crawl_delay"] or 0) > MAX_DELAY_S:
            return False
        return all(r["parser"].can_fetch(name, url) for name in ROBOT_NAMES)

    def wait(self, url: str, pause: float) -> float:
        return max(pause, self.rule(url)["crawl_delay"] or 0.0)

    def why_not(self, url: str) -> str:
        r = self.rule(url)
        if r["says"] == "refused":
            return f"the site refused its robots.txt (HTTP {r['status']}), so nothing of the site was read at this look"
        if r["says"] == "not reached":
            return (f"the site's robots.txt answered HTTP {r['status']}" if r["status"] else "the site's robots.txt could not be reached") \
                + ", so nothing of the site was read at this look"
        if (r["crawl_delay"] or 0) > MAX_DELAY_S:
            return f"the site's robots.txt asks crawlers to wait {r['crawl_delay']:g} seconds between requests, longer than this look waits"
        return "the site's robots.txt disallows this page to crawlers"

    def finding(self, url: str) -> str:
        """What a page this does not allow is filed under: unreachable is this look's failure, refused is the site's word."""
        return "SITE_UNREACHABLE" if self.rule(url)["says"] == "not reached" else "SITE_REFUSED"

    def record(self) -> dict:
        return {o: {k: r[k] for k in ("status", "says", "crawl_delay")} for o, r in self.by.items()}


FIRST_PAGES = 3                    # of the pages a document was found on before, how many are read ahead of the crawl


def discover(site: str, pause: float = PAUSE_S, max_pages: int = MAX_PAGES, first: tuple = (), session=None, robots=None) -> dict:
    """Fee-document candidates on one district's site, with where each was found. `first` names pages of the same
    site to read straight after the home page and outside the page budget: the pages an earlier look found a
    document on. A crawl from the home page follows whatever six links rank highest that day, and on 2026-11-11 that
    was six pages of Barton Springs' site and not the one its fee schedule has always been linked from. A caller that
    goes on to ask the site something more (whether a document it no longer links is still served) passes its own
    `session` and `robots`, so the site's robots.txt is asked for once."""
    import time

    s = session
    if s is None:
        import requests
        s = requests.Session()
        s.headers["User-Agent"] = UA
    rb = robots if robots is not None else Robots(s)
    if not rb.allows(site):
        return {"finding": rb.finding(site), "reason": rb.why_not(site), "status": None, "pages": [], "documents": [], "robots": rb.record()}
    status, final, text = _get(s, site)
    if not text.startswith("__error__") and _origin(final) != _origin(site) and not rb.allows(final):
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

    def harvest(page_url: str, page_text: str) -> None:
        for url, label in _links(page_text, page_url) + _embeds(page_text, page_url):
            if url in seen_docs:
                continue
            named = FEE_DOC.search(f"{label} {url} {_spaced(url.rsplit('/', 1)[-1])}")
            if not named:
                continue
            # WHERE the naming words sit decides what this record may claim. Some
            # districts hang their fee schedule off a link that reads only
            # "View Document >>", or off an icon with no text at all, and the
            # only words naming it as a fee schedule are in the file name. That
            # is still the district's own wording, but it is not a label, and a
            # record that says "the label is the only evidence" would be false.
            in_label = bool(FEE_DOC.search(label))
            if not (DOC_EXT.search(url) or "drive.google.com" in url.lower()):
                continue
            seen_docs.add(url)
            t = f"{label} {url.rsplit('/', 1)[-1]}"
            yrs = sorted({m.group(0) for m in YEAR.finditer(t)})
            docs.append({"url": url, "label": label, "found_on": page_url,
                         "matched_on": named.group(0)[:60],
                         "matched_in": "link text" if in_label else "file name in the URL",
                         "name_says_proposed": bool(PROPOSED.search(t)),
                         "name_says_form": bool(FORMLIKE.search(t)),
                         "years_in_name": yrs,
                         "what_the_name_establishes": (
                             "that a document named this way is published at this URL, the naming words appearing in "
                             + ("the link's own text" if in_label else
                                "the file name in the URL and not in the link text, which names it no further") +
                             ". Nothing here is downloaded or read, so that naming is the only evidence: naming a "
                             "document 'Proposed' is not an adopted fee, naming it 'Form' is not a schedule of rates, "
                             "and a year in a name is the name's year, not a verified effective date")})

    harvest(final, text)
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
        if _origin(fin) != _origin(url) and not rb.allows(fin):
            pages.append({"url": fin, "role": "where a document was found before", "status": None, "disallowed_by_robots": True})
            continue
        pages.append({"url": fin, "role": "where a document was found before", "status": st})
        if st == 200 and body:
            harvest(fin, body)
    budget = max_pages + sum(1 for p in pages if p["role"] == "where a document was found before")
    cands = sorted({(u, l) for u, l in _links(text, final)
                    if _same_site(final, u) and FEE_PAGE.search(f"{l} {u}") and not DOC_EXT.search(u)},
                   key=lambda t: _rank(t[0], t[1]))
    for url, label in cands:
        if len(pages) >= budget or url in seen_pages:
            continue
        seen_pages.add(url)
        if not rb.allows(url):
            pages.append({"url": url, "role": label[:60] or "linked", "status": None, "disallowed_by_robots": True})
            continue
        time.sleep(rb.wait(url, pause))
        st, fin, body = _get(s, url)
        if body.startswith("__error__"):
            pages.append({"url": url, "role": label[:60] or "linked", "status": st,
                          "refused": body[len("__error__"):]})
            continue
        if _origin(fin) != _origin(url) and not rb.allows(fin):
            pages.append({"url": fin, "role": label[:60] or "linked", "status": None, "disallowed_by_robots": True})
            continue
        pages.append({"url": fin, "role": label[:60] or "linked", "status": st})
        if st == 200 and body:
            harvest(fin, body)
    for d in docs:
        if not rb.allows(d["url"]):
            d["disallowed_by_robots"] = True                          # named on a page that may be read; not asked for itself
            continue
        time.sleep(rb.wait(d["url"], pause))
        d.update({k: v for k, v in _head(s, d["url"]).items() if k in ("status", "bytes", "last_modified")})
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
    seen = _seen_before(was)
    first = tuple(dict.fromkeys(d["found_on"] for d in (seen or {}).get("documents") or [] if d.get("found_on")))
    rec = discover(site, pause=pause, first=first, session=s, robots=rb)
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
          refresh: bool = False, again: bool = False) -> dict:
    # Resuming is the default: a settled finding is kept and only a refusal or an
    # unreachable site is tried again, so a re-run costs a handful of requests
    # instead of 38 sites' worth. That thrift has one sharp edge — a record
    # written by an older version of this file keeps ITS fields forever, and a
    # store can end up half one shape and half another. --refresh discards what
    # is held and crawls every district again; it is what any change to the
    # shape of a record requires.
    prior = {}
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            prior = json.load(fh).get("districts") or {}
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
        settled = name in held and held[name].get("finding") not in (None, "SITE_REFUSED", "SITE_UNREACHABLE")
        if settled and not (again and held[name].get("looked_at") != today):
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

    meta = meta_of(held, len(todo), dropped, retried, today)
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
    a = ap.parse_args(argv)
    m = build(limit=a.limit, pause=a.pause, refresh=a.refresh, again=a.again)
    print(f"{m['districts_looked_at']} of {m['districts_targeted']} districts looked at: {m['by_finding']} → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

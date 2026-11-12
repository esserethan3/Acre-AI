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
from build_district_rule_docs import (  # noqa: E402
    PAUSE_S, UA, _abs, _embeds, _get, _head, _links, _same_site,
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


def discover(site: str, pause: float = PAUSE_S, max_pages: int = MAX_PAGES) -> dict:
    """Fee-document candidates on one district's site, with where each was found."""
    import time

    import requests
    s = requests.Session()
    s.headers["User-Agent"] = UA
    status, final, text = _get(s, site)
    if text.startswith("__error__"):
        why = text[len("__error__"):]
        # A reset, a timeout or a DNS failure is THIS crawler failing to reach
        # the site. An HTTP 403 or 406 is the site declining to serve it. Both
        # leave the question unanswered and only one of them is a refusal, so
        # they are not filed under the same name.
        reached = not re.match(r"(ConnectionError|Timeout|ReadTimeout|ConnectTimeout|SSLError|"
                               r"TooManyRedirects|ChunkedEncodingError)", why)
        return {"finding": "SITE_REFUSED" if reached else "SITE_UNREACHABLE", "reason": why,
                "status": status, "pages": [], "documents": []}
    if status != 200 or not text:
        return {"finding": "SITE_REFUSED", "reason": f"the site answered HTTP {status} without a readable page",
                "status": status, "pages": [], "documents": []}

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
    cands = sorted({(u, l) for u, l in _links(text, final)
                    if _same_site(final, u) and FEE_PAGE.search(f"{l} {u}") and not DOC_EXT.search(u)},
                   key=lambda t: _rank(t[0], t[1]))
    for url, label in cands:
        if len(pages) >= max_pages or url in seen_pages:
            continue
        time.sleep(pause)
        st, fin, body = _get(s, url)
        seen_pages.add(url)
        if body.startswith("__error__"):
            pages.append({"url": url, "role": label[:60] or "linked", "status": st,
                          "refused": body[len("__error__"):]})
            continue
        pages.append({"url": fin, "role": label[:60] or "linked", "status": st})
        if st == 200 and body:
            harvest(fin, body)
    for d in docs:
        time.sleep(pause)
        d.update({k: v for k, v in _head(s, d["url"]).items() if k in ("status", "bytes", "last_modified")})
    return {"finding": "FEE_DOCUMENT_PUBLISHED" if docs else "REACHED_NO_FEE_DOCUMENT",
            "reason": None, "status": status, "pages": pages, "documents": docs,
            "pages_followed": len(pages), "page_budget": max_pages}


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
    if rec.get("finding") != "SITE_UNREACHABLE" or not was:
        return rec
    if was.get("finding") not in ("FEE_DOCUMENT_PUBLISHED", "REACHED_NO_FEE_DOCUMENT"):
        return rec
    rec["previously"] = {
        "finding": was["finding"],
        "looked_at": was.get("looked_at"),
        "documents": was.get("documents") or [],
        "what_this_is": ("what an EARLIER run of this crawler saw, kept because this run could not reach the "
                         "site at all. It is evidence from that date, not from this one, and a district with a "
                         "document here must not be turned into a records request on the strength of our "
                         "failed connection"),
    }
    return rec

def build(limit: int | None = None, pause: float = PAUSE_S, out_path: str = OUT,
          refresh: bool = False) -> dict:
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
    for name, site, counties in todo:
        if name in held and held[name].get("finding") not in (None, "SITE_REFUSED", "SITE_UNREACHABLE"):
            continue
        if limit is not None and done >= limit:
            break
        if not site:
            held[name] = {"district": name, "finding": "NO_WEBSITE", "counties": counties,
                          "website": None, "looked_at": _dt.date.today().isoformat()}
            continue
        rec = discover(site, pause=pause)
        rec.update({"district": name, "counties": counties, "website": site,
                    "looked_at": _dt.date.today().isoformat()})
        held[name] = _keep_what_was_seen(rec, prior.get(name))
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
    for name in [n for n, r in held.items() if r.get("finding") == "SITE_UNREACHABLE"]:
        site = held[name].get("website")
        if not site:
            continue
        time.sleep(pause)
        rec = discover(site, pause=pause)
        rec.update({"district": name, "counties": held[name].get("counties"), "website": site,
                    "looked_at": _dt.date.today().isoformat(), "attempts": 2})
        retried.append({"district": name, "first": "SITE_UNREACHABLE", "second": rec["finding"]})
        # the sighting to carry forward is whatever is oldest-but-real: this run's
        # own earlier record if it has one, else the store's
        held[name] = _keep_what_was_seen(rec, held[name].get("previously") or prior.get(name))
        print(f"  retry {rec['finding']:<24} {name[:46]:<46} {len(rec.get('documents') or [])} doc(s)", flush=True)

    by = {}
    for r in held.values():
        by[r["finding"]] = by.get(r["finding"], 0) + 1
    meta = {
        "version": VERSION, "retrieved": _dt.date.today().isoformat(),
        "why": ("asked before any records request is drafted: a district that publishes its fee schedule should not be "
                "asked for it. Only what is genuinely not published becomes a request"),
        "districts_targeted": len(todo), "districts_looked_at": len(held),
        "dropped_because_their_rules_now_settle_the_rate": dropped,
        "unreachable_retried_once": retried,
        "by_finding": dict(sorted(by.items(), key=lambda kv: -kv[1])),
        "finding_meanings": {
            "FEE_DOCUMENT_PUBLISHED": ("the site links or embeds a document whose own label names a fee schedule, rate "
                                       "order or fee-adopting resolution. A CANDIDATE AT A URL — nothing here is "
                                       "downloaded, read or parsed, and no fee is known from it"),
            "REACHED_NO_FEE_DOCUMENT": ("the site was read and no such document was seen on the pages followed. "
                                        "Bounded by the page budget and by how the district labels things"),
            "SITE_REFUSED": ("the site DECLINED to serve this crawler — an HTTP refusal or an error page. Recorded "
                             "and not worked around"),
            "SITE_UNREACHABLE": ("this crawler could not reach the site at all: the connection was reset, timed out or "
                                 "failed to resolve. That is a limitation of this crawl, not a decision by the "
                                 "district, and it may well succeed on a later run"),
            "NO_WEBSITE": "no website is recorded for the district",
        },
        "label_matching": ("a document is admitted only when its own label or filename names a FEE — an earlier pass "
                           "matching resolution|schedule|order|policy returned an investment policy, a civil penalty "
                           "schedule and a border-crisis proclamation, none of which is a fee schedule"),
        "method": ("one page at a time with a pause, the same session and the same error-page guard "
                   "fetch_district_rules.py uses. No form is submitted and no access control is worked around"),
        "page_budget_per_site": MAX_PAGES,
        "documents_found": sum(len(r.get("documents") or []) for r in held.values()),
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
    a = ap.parse_args(argv)
    m = build(limit=a.limit, pause=a.pause, refresh=a.refresh)
    print(f"{m['districts_looked_at']} of {m['districts_targeted']} districts looked at: {m['by_finding']} → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

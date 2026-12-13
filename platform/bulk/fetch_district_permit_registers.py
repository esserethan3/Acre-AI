#!/usr/bin/env python3
"""Does the district PUBLISH its permit register or its production reports? —
asked of every groundwater authority's own site before any of it is requested
→ data/water/district_permit_registers.json.

WHY THIS RUNS FIRST. Priority 5 of the water programme asks for individual
groundwater permits and the actual pumping reported against them. Exactly one
authority's register is held (the Edwards Aquifer Authority's, as aggregates),
and the question for the other hundred is not "what do they permit" — the rules
answer that — but "do they PUBLISH who holds what, and what was pumped". A
district that posts a permit list or an annual production report has answered
in public; a district that does not has to be asked, and the ask is a Public
Information Act request that costs an office its time. The site is searched
first, the way fetch_district_fee_docs.py searched for fee schedules, so that
only what is genuinely unpublished becomes a request.

NOTHING HERE ASKS ANYONE FOR ANYTHING. Public pages are read one at a time with
a pause, no form is submitted, no login is attempted, and a refusal is recorded
as a refusal. Each site's robots.txt is asked for first and kept (robotsrule.py,
from 2026-11-12; the looks before that day asked no site): a page or document
it does not allow is not requested, nor a redirect into one followed, and is on
the record as disallowed_by_robots.

WHAT A FINDING MEANS, and the limit on each:

  PERMIT_LIST_PUBLISHED        a link or document whose own label or file name
                               names a permit list, permit holders, permittees,
                               a permit register or permits issued.
  PRODUCTION_REPORT_PUBLISHED  a link or document named as a production,
                               pumpage, groundwater-use or water-use report.
  BOTH_PUBLISHED               both of the above on the same site.
  DATABASE_APP_ONLY            the only candidate is an application — a well or
                               permit database, a map viewer — which this crawl
                               cannot read and does not try to.
  REACHED_NO_PERMIT_RECORD     the site was read within the page budget and
                               nothing named this way was seen. Bounded by the
                               budget and by the district's own labels; it is
                               evidence that a request may be needed, not proof
                               that nothing is published.
  SITE_REFUSED / SITE_UNREACHABLE / NO_WEBSITE  as fetch_district_fee_docs.py.

A CANDIDATE AT A URL, NOT A RECORD. Nothing is downloaded, opened or parsed:
a document named "Permit Holders" is evidence that such a document is published
there, not evidence of what it lists, and a page named "Annual Report" may hold
production figures or may not. What can be RETAINED from any of it is settled
separately (platform/docs/groundwater-permits.md): holder names, permit numbers
and per-permit volumes are never carried; a register is imported as counts,
sums and a size distribution per district, use and county, the way the EAA's is.

Usage:
  python3 platform/bulk/fetch_district_permit_registers.py [--limit N] [--pause 1.0] [--only NAME]
  python3 platform/bulk/fetch_district_permit_registers.py --reclassify   # re-judge held candidates, no fetch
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
    NOT_KEPT, PAUSE_S, UA, _embeds, _get, _head, _links, _same_site, count_not_kept, not_kept, page_role,
    session_and_rule,
)
import refusalrecord  # noqa: E402

VERSION = "district-permit-registers-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "district_permit_registers.json")
DOCS = os.path.join(ROOT, "data", "water", "district_rule_docs.json")

# A label that names a PERMIT RECORD. "Permit application" and "permit form"
# are how a district asks for one and are not a list of those granted, so the
# permit words must sit beside list/holder/register/issued words.
PERMIT_REC = re.compile(
    r"(permit\s*(?:holders?|list|listing|register|registry|summary|summaries|roster|inventory|database|report)|"
    r"permittees?\b|list\s+of\s+(?:permits|permittees|permit\s*holders)|permits\s+(?:issued|granted|approved)|"
    r"(?:active|current|existing|issued|approved|operating|historic(?:al)?\s*use|production)\s+permits\b|"
    r"permitted\s+(?:wells|amounts?|volumes?|production|users)|registered\s+wells\s*(?:list|report)?)", re.I)
# A label that names a PRODUCTION RECORD — what was pumped, not what may be.
PRODUCTION_REC = re.compile(
    r"((?:groundwater|water|annual|monthly|reported|metered|total)\s+(?:production|pumpage|pumping|use|usage|"
    r"withdrawals?)\s*(?:report|summary|data|totals?|by\s+\w+)?|production\s+(?:report|summary|data|totals?)|"
    r"pumpage\s*(?:report|summary|data|totals?)?|(?:annual|yearly)\s+(?:groundwater\s+)?report|"
    r"water\s+use\s+(?:report|summary|survey\s+results?))", re.I)
# The same words in the district's own asking-for-it forms and rules pages, which
# are not records of what was granted or pumped.
NOT_A_RECORD = re.compile(r"(application|instructions?|form\b|how\s+to|checklist|fee\b|rules?\b|guidelines?|"
                          r"requirements?|renewal\s+form|report\s+form|submit|blank|template|sample|example|"
                          r"fillable|worksheet)", re.I)
# An application rather than a document: a well or permit database, a map.
APP = re.compile(r"(well\s*(?:data)?base|permit\s*database|well\s*(?:registry|registration)\s*(?:map|search|lookup)|"
                 r"gis\s*(?:map|viewer|portal)|map\s*viewer|interactive\s+map|data\s*portal|arcgis|"
                 r"halff\.com/Map|welldata\.|/Map/Public|dashboard)", re.I)
# A page worth following to look for one.
REC_PAGE = re.compile(r"(permit|well|production|pumpage|report|data|document|record|resource|library|"
                      r"transparency|public\s*info|download)", re.I)
DOC_EXT = re.compile(r"\.(pdf|docx?|xlsx?|csv)(?:$|\?)", re.I)
YEAR = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
MAX_PAGES = 8
# A PAGE ABOUT ONE PERMIT HOLDER (2026-12-13). Four districts built by one consultant link, from the home page, a page
# of one holder's reporting: "Permit Reporting - " and the holder's name, which the page's address carries too. The
# look of 2026-09-22 took two such links for a published permit record, kept the holder's name in the label and the
# address, and called the district's finding BOTH_PUBLISHED on that alone. A holder's name is never carried (the
# store's own retention), and one holder's page is no list of permits: the link is counted on the district's record
# and neither kept nor followed. So is a link that may name a person (build_district_rule_docs.not_kept).
ONE_HOLDER = re.compile(r"\bpermit\s+report(?:ing|s)?\s*[-\u2013\u2014:]\s*\S", re.I)


def left_out(label: str | None, url: str | None) -> str | None:
    """Why a link is counted and neither kept nor followed, a key of NOT_KEPT, or None where it may be kept."""
    if ONE_HOLDER.search(label or ""):
        return "a_page_about_one_permit_holder"
    return not_kept(label, url)


def _rank(url: str, label: str) -> int:
    t = f"{label} {url}"
    if re.search(r"permit|production|pumpage", t, re.I):
        return 0
    if re.search(r"report|data|well|record|document", t, re.I):
        return 1
    return 2


def classify(label: str, url: str) -> dict | None:
    """What a link's own words claim it is, or None when they claim nothing
    this crawl is looking for."""
    t = f"{label} {url.rsplit('/', 1)[-1]}"
    is_app = bool(APP.search(f"{label} {url}"))
    p, q = PERMIT_REC.search(t), PRODUCTION_REC.search(t)
    if not (p or q or is_app):
        return None
    if (p or q) and NOT_A_RECORD.search(label) and not is_app:
        # "Permit Application", "Production Report Form": the district asking,
        # not the district telling.
        return None
    kind = "application" if is_app and not (p or q) else ("document" if DOC_EXT.search(url) else "page")
    says = "both" if (p and q) else ("permits" if p else ("production" if q else "unknown"))
    hit = p or q or APP.search(f"{label} {url}")
    return {"kind": kind, "says": says,
            "matched_on": hit.group(0)[:60] if hit else "",
            "matched_in": "link text" if (PERMIT_REC.search(label) or PRODUCTION_REC.search(label) or APP.search(label))
            else "file name or address",
            "years_in_name": sorted({m.group(0) for m in YEAR.finditer(t)})}


def discover(site: str, pause: float = PAUSE_S, max_pages: int = MAX_PAGES, session=None, robots=None) -> dict:
    """Permit-record and production-record candidates on one district's site. The site's robots.txt is asked first and
    kept: a page or document it does not allow is not requested."""
    s, rb = (session, robots) if session is not None and robots is not None else session_and_rule(
        "fetch_district_permit_registers")                          # the record of refusals in front (refusalrecord.py)
    if not rb.allows(site):
        return {"finding": rb.finding(site), "reason": rb.why_not(site), "status": None, "pages": [], "candidates": [],
                "robots": rb.record()}
    status, final, text = _get(s, site)
    if final != site and not rb.allows(final):
        return {"finding": rb.finding(final), "reason": rb.why_not(final), "status": status, "pages": [], "candidates": [],
                "robots": rb.record()}
    if text.startswith("__error__"):
        why = text[len("__error__"):]
        reached = not re.match(r"(ConnectionError|Timeout|ReadTimeout|ConnectTimeout|SSLError|"
                               r"TooManyRedirects|ChunkedEncodingError)", why)
        return {"finding": "SITE_REFUSED" if reached else "SITE_UNREACHABLE", "reason": why,
                "status": status, "pages": [], "candidates": [], "robots": rb.record()}
    if status != 200 or not text:
        return {"finding": "SITE_REFUSED", "reason": f"the site answered HTTP {status} without a readable page",
                "status": status, "pages": [], "candidates": [], "robots": rb.record()}
    pages = [{"url": final, "role": "home", "status": status}]
    seen_pages, cands, seen = {final}, [], set()
    left: dict = {}                                                 # what is counted and not kept, by reason

    def harvest(page_url: str, page_text: str) -> None:
        for url, label in _links(page_text, page_url) + _embeds(page_text, page_url):
            if url in seen:
                continue
            c = classify(label or "", url)
            if not c:
                continue
            seen.add(url)
            why = left_out(label, url)
            if why:                                                 # one holder's page, or a person's name: counted
                count_not_kept(left, why)
                continue
            c.update({"url": url, "label": (label or "")[:120], "found_on": page_url,
                      "what_the_name_establishes": (
                          "that something named this way is published at this URL, in the district's own words. "
                          "Nothing here is downloaded or read: a permit list may or may not carry volumes, an annual "
                          "report may or may not carry production, and an application is a thing to be operated, "
                          "not a record this crawl has seen")})
            cands.append(c)

    harvest(final, text)
    follow = sorted({(u, l) for u, l in _links(text, final)
                     if _same_site(final, u) and REC_PAGE.search(f"{l} {u}") and not DOC_EXT.search(u)
                     and not left_out(l, u)},
                    key=lambda t: _rank(t[0], t[1]))
    for url, label in follow:
        if len(pages) >= max_pages or url in seen_pages:
            continue
        seen_pages.add(url)
        if not rb.allows(url):
            pages.append({"url": url, "role": page_role(label), "status": None, "disallowed_by_robots": True})
            continue
        time.sleep(rb.wait(url, pause))
        st, fin, body = _get(s, url)
        if fin != url and not rb.allows(fin):
            pages.append({"url": fin, "role": page_role(label), "status": None, "disallowed_by_robots": True})
            continue
        if body.startswith("__error__"):
            pages.append({"url": url, "role": page_role(label), "status": st,
                          "refused": body[len("__error__"):]})
            continue
        pages.append({"url": fin, "role": page_role(label), "status": st})
        if st == 200 and body:
            harvest(fin, body)
    for c in cands:
        if c["kind"] == "document":
            if not rb.allows(c["url"]):
                c["disallowed_by_robots"] = True                   # named on a page that may be read; not asked itself
                continue
            time.sleep(rb.wait(c["url"], pause))
            c.update({k: v for k, v in _head(s, c["url"]).items()
                      if k in ("status", "bytes", "last_modified", "redirects_to", "disallowed_by_robots")})
    return {"finding": _finding(cands), "reason": None, "status": status, "pages": pages, "candidates": cands,
            "applications": sum(1 for c in cands if c["kind"] == "application"),
            "pages_followed": len(pages), "page_budget": max_pages, "robots": rb.record(), **left}


def _finding(cands: list) -> str:
    has_p = any(c["says"] in ("permits", "both") and c["kind"] != "application" for c in cands)
    has_q = any(c["says"] in ("production", "both") and c["kind"] != "application" for c in cands)
    apps = [c for c in cands if c["kind"] == "application"]
    return ("BOTH_PUBLISHED" if has_p and has_q else "PERMIT_LIST_PUBLISHED" if has_p else
            "PRODUCTION_REPORT_PUBLISHED" if has_q else "DATABASE_APP_ONLY" if apps else
            "REACHED_NO_PERMIT_RECORD")


def reclassify(out_path: str = OUT) -> dict:
    """Re-run classify() over the candidates already held, without fetching.
    The vocabulary moves — "Blank Groundwater Production Report" is a form the
    first pass took for a record — and a held candidate is re-read under the
    current words rather than the site being crawled again. A district whose
    site was refused or unreachable keeps that finding; only reached sites are
    re-judged."""
    with open(out_path, encoding="utf-8") as fh:
        doc = json.load(fh) or {}
    held = doc.get("districts") or {}
    changed, took = 0, 0
    for name, rec in held.items():
        if rec["finding"] in ("SITE_REFUSED", "SITE_UNREACHABLE", "NO_WEBSITE"):
            continue
        kept, gone = [], set()
        for c in rec.get("candidates") or []:
            why = left_out(c.get("label"), c["url"])
            if why:                               # counted, and its address taken off the pages followed as well
                count_not_kept(rec, why)
                gone.add(c["url"])
                took += 1
                continue
            c2 = classify(c.get("label") or "", c["url"])
            if not c2:
                changed += 1
                continue
            c.update({k: c2[k] for k in ("kind", "says", "matched_on", "matched_in", "years_in_name")})
            kept.append(c)
        rec["candidates"] = kept
        if gone:
            rec["pages"] = [p for p in rec.get("pages") or [] if p.get("url") not in gone]
        rec["applications"] = sum(1 for c in kept if c["kind"] == "application")
        new = _finding(kept)
        if new != rec["finding"]:
            rec["finding_before_reclassify"] = rec["finding"]
            rec["finding"] = new
        rec["reclassified_on"] = _dt.date.today().isoformat()
    print(f"reclassified: {changed} candidates dropped as forms/templates under the current vocabulary, {took} counted "
          "and not kept (one holder's page, or a link that may name a person)")
    return _write(held, out_path, built=(doc.get("meta") or {}).get("built"))      # a re-judging is not a new look


def targets() -> list[tuple[str, str | None, list]]:
    """(district, website, counties) for every authority in the rules crawl."""
    with open(DOCS, encoding="utf-8") as fh:
        docs = json.load(fh)["districts"]
    return [(n, r.get("website"), r.get("counties") or []) for n, r in sorted(docs.items())]


def build(limit: int | None = None, pause: float = PAUSE_S, out_path: str = OUT,
          only: str | None = None) -> dict:
    held = {}
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as fh:
            held = (json.load(fh) or {}).get("districts") or {}
    today = _dt.date.today().isoformat()
    todo = [t for t in targets() if not only or only.lower() in t[0].lower()]
    if limit:
        todo = todo[:limit]
    n = 0
    for name, site, counties in todo:
        n += 1
        if not site:
            held[name] = {"website": None, "counties": counties, "finding": "NO_WEBSITE", "read_on": today,
                          "pages": [], "candidates": []}
            print(f"[{n}/{len(todo)}] {name}: NO_WEBSITE", flush=True)
            continue
        try:
            rec = discover(site, pause=pause)
        except Exception as e:  # noqa: BLE001 — one site's failure must not end the sweep
            rec = {"finding": "SITE_UNREACHABLE", "reason": f"{type(e).__name__}: {e}"[:200],
                   "status": None, "pages": [], "candidates": []}
        rec.update({"website": site, "counties": counties, "read_on": today})
        held[name] = rec
        print(f"[{n}/{len(todo)}] {name}: {rec['finding']} ({len(rec.get('candidates') or [])} candidates, "
              f"{rec.get('pages_followed', 0)} pages)", flush=True)
        _write(held, out_path)
    return _write(held, out_path)


def _write(held: dict, out_path: str, built: str | None = None) -> dict:
    """Write the store. `built` is the day of its last look: today, unless a pass that asked no site gives the day the
    store already carries."""
    from collections import Counter
    findings = Counter(r["finding"] for r in held.values())
    counties: dict[str, set] = {}
    left: dict = {}
    for r in held.values():
        for c in r.get("counties") or []:
            counties.setdefault(r["finding"], set()).add(c)
        for why, n in (r.get("not_kept") or {}).items():
            left[why] = left.get(why, 0) + n
    doc = {"meta": {
        "version": VERSION, "built": built or _dt.date.today().isoformat(),
        "question": "does the authority PUBLISH a permit list or a production report on its own site",
        "method": "each district's site read from its home page, following up to MAX_PAGES same-site pages whose "
                  "link text names permits, wells, production, reports or documents; every link and embed on those "
                  "pages classified by its OWN words; nothing downloaded, opened or parsed",
        "page_budget_per_site": MAX_PAGES,
        "districts": len(held), "findings": dict(sorted(findings.items())),
        "counties_by_finding": {k: len(v) for k, v in sorted(counties.items())},
        "what_a_finding_is_not": "a candidate named at a URL is not a record read: a permit list may carry no "
                                 "volumes, an annual report may carry no production, and REACHED_NO_PERMIT_RECORD "
                                 "is bounded by the page budget and the district's labels",
        "retention": "holder names, permit numbers and per-permit volumes are never carried into any store; "
                     "an imported register becomes counts, sums and a size distribution per district, use and "
                     "county (platform/docs/groundwater-permits.md)",
        "nothing_was_asked": "no form submitted, no message sent, no access control worked around",
        "not_kept": dict(sorted(left.items())),
        "what_is_not_kept": ("links counted on a district's record and neither kept nor followed, by reason: "
                             + "; ".join(f"{k}: {v}" for k, v in sorted(NOT_KEPT.items()))
                             + ". From 2026-12-13; the records of the look of 2026-09-22 were brought under it the "
                             "same day without a new look (--reclassify)."),
    }, "districts": dict(sorted(held.items()))}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
    os.replace(tmp, out_path)
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--only", help="substring of one district's name")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--reclassify", action="store_true", help="re-judge held candidates under the current vocabulary; no fetch")
    a = ap.parse_args(argv)
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    d = reclassify(a.out) if a.reclassify else build(limit=a.limit, pause=a.pause, out_path=a.out, only=a.only)
    m = d["meta"]
    print(f"{m['districts']} districts: {m['findings']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

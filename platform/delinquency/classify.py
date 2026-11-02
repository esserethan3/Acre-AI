#!/usr/bin/env python3
"""
classify — turn a discovery probe into a county's registry entry, or refuse.

THE TARGET IS 254 RESEARCHED, NOT 254 CONFIRMED. Every county has to end in a
state somebody can defend — including "we read this county's official tax
pages and they publish nothing in bulk", which is a real finding and the most
common one. What must never happen is 223 hollow rows that say "researched"
because a script touched a URL.

So this module is deliberately unable to produce most statuses:

  BLOCKED                   the host refused us. Directly evidenced by the
                            HTTP status, and nothing is claimed about the
                            county itself.
  RECORDS_REQUEST_REQUIRED  we read N pages of the collector's OWN site (and
                            the appraisal district's, where the collector was
                            silent) and found no bulk delinquency file. The
                            evidence names every page fetched.
  NOT_RESEARCHED            the probe was too thin to support any claim — it
                            stays untouched and lands in the review queue.

  CONFIRMED_DOWNLOAD / _API / _PORTAL / PARTIAL are NOT auto-assignable.
  CONFIRMED_* asserts that a source exposes DELINQUENCY, and the only thing
  that establishes that is a person reading what the county says. A probe that
  found a promising file says "look here", which is `needs_review`.

MIN_PAGES is where the honesty of the whole sweep lives. One reachable page is
not a search of a county's website; it is a home page. Below the floor the
county is left NOT_RESEARCHED and put in the queue for a human read, which is
the outcome that costs us coverage and buys us the right to the word.
"""
from __future__ import annotations
import os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import filekind as FK

# WHAT COUNTS AS HAVING SEARCHED A COUNTY.
#
# A raw page count is the wrong gate: a collector's home page plus an appraisal
# district's home page is two pages and no search at all. What matters is
# whether anything ABOUT PROPERTY TAX was reached — a page whose URL or text
# concerns tax, assessment, collection or delinquency. So absence of a bulk
# file only means something when both hold.
#
# Counties that fail this are left NOT_RESEARCHED and queued for a person.
# That is the outcome that costs coverage and buys the right to the word:
# JavaScript-rendered county sites (Brazos serves one shell for every path)
# cannot be read by a link-following probe at all, and pretending otherwise
# would put 223 hollow rows in the registry.
MIN_PAGES = 2
MIN_TAX_PAGES = 1
# A county whose collector site is missing from the Comptroller directory has
# not been searched at all, whatever the probe returned.
REVIEW = "needs_review"


def proposal(lead: dict, directory_row: dict | None = None) -> dict:
    """{status, why, evidence[], quality{}, vendor{}, next_action} — or a
    REVIEW verdict. Never mutates the registry; the caller decides."""
    d = directory_row or {}
    county = lead.get("county")
    pages, fetched = lead.get("pages_read", 0), lead.get("fetched") or []
    blocked = lead.get("blocked") or []
    cls = lead.get("classification")
    hints = lead.get("vendor_hints") or []
    site = lead.get("site") or d.get("collector_website") or ""

    # --- a promising file, an endpoint, or a portal: a person reads it -------
    #
    # Not every candidate file needs a person. The sweep flagged 127 counties
    # DISCOVERY_MEDIUM, and most of what it found is an appraisal district's
    # value roll — which the district itself titled "certified appraisal roll".
    # An appraisal roll says what property is worth, never what is owed and
    # unpaid, so a county whose every published file is identified BY ITS OWN
    # PUBLISHED NAME as something other than delinquency has been searched, and
    # the answer is the same "nothing published in bulk" that a county with no
    # files at all gets. filekind refuses to place anything ambiguous, so the
    # counties that come back `review` here are the genuinely unread ones.
    files = lead.get("files") or []
    resolution, why_files = FK.verdict(files)
    if cls in ("DISCOVERY_HIGH", "DISCOVERY_MEDIUM"):
        endpoints = (lead.get("arcgis") or []) + (lead.get("ftp") or [])
        # A foreclosure sale notice settles a county as surely as an appraisal
        # roll does, in the other direction: it IS delinquency, and it is the
        # one shape of delinquency that is never countywide, so finding one
        # does not mean a roll is published. The records-request branch below
        # names it in the evidence rather than claiming coverage from it.
        if resolution not in ("no_delinquency_file", "sale_list_only") or endpoints:
            # An endpoint is a query surface, not a filename, so filekind has
            # nothing to say about it and a person has to look regardless.
            reason = (f"{len(endpoints)} live endpoint(s) which no filename test can characterise"
                      if endpoints and resolution == "no_delinquency_file" else why_files)
            return _review(county, f"{cls}: {len(files)} candidate file(s), "
                                   f"{len(endpoints)} endpoint(s) — {reason}", lead)
        # falls through to the records-request branch, which still has to clear
        # the page floor before it may say anything about the county.

    # --- refused at the door ------------------------------------------------
    if cls == "BLOCKED" or (blocked and pages == 0):
        codes = sorted({b["status"] for b in blocked})
        return {
            "status": "BLOCKED",
            "why": "the collector's own pages refuse this environment",
            "quality": {"access_status": "BLOCKED", "automation_status": "UNKNOWN",
                        "semantic_confidence": "UNKNOWN", "financial_reconciliation": "NOT_ATTEMPTED",
                        "current_year_policy": "UNKNOWN", "tax_suit_confidence": "UNKNOWN"},
            "vendor": _vendor(hints),
            "records_request_required": False,
            "next_action": ("Re-run this county from a different network. No records request is "
                            "prepared: we have not established that anything is unpublished, only "
                            "that we cannot look."),
            "evidence": [{"url": b["url"], "checked": lead["checked"],
                          "saw": f"HTTP {b['status']} to this environment. Not bypassed."}
                         for b in blocked[:4]] or
                        [{"url": site, "checked": lead["checked"],
                          "saw": f"refused this environment (HTTP {codes}). Not bypassed."}],
        }

    # --- nothing published, and enough of the site read to say so -----------
    #
    # There are two ways to have searched a county, and the link crawl is only
    # one of them. A crawl that reached two pages and never found the tax
    # section has not searched anything — that floor is deliberate. But asking
    # the county's own servers for its bulk-data pages BY NAME is a search in
    # its own right, and on the thin counties it is the better one: Eastland's
    # two official hosts answered 404 to all 73 named paths, Nacogdoches' three
    # to 104 of 111. A live server saying "no such page" 73 times is a finding.
    #
    # It is only a finding when the server is alive. A host that answers
    # nothing at all — Haskell returned no response to any of 37 requests — has
    # told us about the network, not about the county.
    hunt = _hunt(county)
    tax_pages = lead.get("tax_pages", 0)
    searched_by_crawl = pages >= MIN_PAGES and tax_pages >= MIN_TAX_PAGES
    searched_by_name = bool(hunt) and _answered(hunt) >= MIN_ANSWERED
    if searched_by_crawl or searched_by_name:
        portals = lead.get("portals") or []
        sale = lead.get("sale_only") or []
        access = "PORTAL" if portals else "NONE_FOUND"
        # Three different findings share this status and must not share a
        # sentence. A county with no files published nothing. A county with
        # files published something that is not delinquency, and the evidence
        # has to name them so the reader can disagree. And a county the crawl
        # never really reached was settled by asking its servers by name, which
        # has to say so rather than dress up one page as a search.
        if not searched_by_crawl:
            saw = (f"the link crawl reached only {pages} page(s) of this county and "
                   f"{tax_pages} about property tax, which settles nothing on its own. What "
                   f"settles it is the request log below: the county's own servers were asked "
                   f"for their bulk-data pages by name, and none of those pages exists.")
        else:
            saw = (f"{pages} pages of the county's official web presence fetched and read, "
                   f"{tax_pages} of them about property tax. ")
            if files:
                saw += (f"{len(files)} downloadable file(s) were linked and every one of them is "
                        f"named by the county as something other than a delinquent tax roll. No "
                        f"delinquent tax roll, unpaid-account file or bulk delinquency export was "
                        f"linked from any page.")
            else:
                saw += (f"No downloadable tax roll, delinquent tax roll, bulk data file or "
                        f"open-data export was linked from any of them.")
        if portals:
            saw += (f" Account lookup runs on a hosted portal ({portals[0]['url'][:90]}), which shows "
                    f"one account at a time and offers no bulk route.")
        sale = sale + [{"url": u} for u in (FK.summarise(files).get("SALE") or [])]
        if sale:
            saw += (f" Tax-SALE material is published ({sale[0]['url'][:80]}); a sale list is the tail "
                    f"of delinquency that has reached foreclosure and is not countywide coverage.")
        if blocked:
            saw += f" {len(blocked)} further path(s) refused this environment and were not retried."
        return {
            "status": "RECORDS_REQUEST_REQUIRED",
            "why": "the collector's own site publishes no bulk delinquency data",
            "quality": {"access_status": access,
                        "automation_status": "NOT_POSSIBLE" if portals else "NOT_BUILT",
                        "semantic_confidence": "UNKNOWN", "financial_reconciliation": "NOT_ATTEMPTED",
                        "current_year_policy": "UNKNOWN", "tax_suit_confidence": "UNKNOWN"},
            "vendor": _vendor(hints),
            "records_request_required": True,
            "next_action": ("PIA request to the tax assessor-collector for the existing electronic "
                            "delinquent tax roll." + (" The vendor question covers this county and its "
                            "siblings at once — ask the vendor, not seven counties." if hints else "")),
            "evidence": [{"url": site, "checked": lead["checked"], "saw": saw},
                         {"url": "; ".join(fetched[:6]), "checked": lead["checked"],
                          "saw": f"the pages actually read ({len(fetched)} of them, first six listed)"}]
                        + _file_evidence(files, lead["checked"])
                        + _hunt_evidence(hunt),
        }

    # --- too thin to claim anything -----------------------------------------
    if not site:
        return _review(county, "the Comptroller directory carries no collector website for this "
                               "county, so nothing has been searched", lead)
    if pages < MIN_PAGES:
        return _review(county, f"only {pages} page(s) of the county's site could be read — a home "
                               f"page is not a search. Often a JavaScript-rendered site, which a "
                               f"link-following probe cannot read at all", lead)
    return _review(county, f"{pages} page(s) read but none of them about property tax — the tax "
                           f"office's own section was never reached", lead)


# How many named-path requests must reach a live server before asking by name
# counts as having searched a county. Thirty is two-fifths of one host's path
# list; below that the hunt did not really run.
MIN_ANSWERED = 30
_HUNTS = {}


def _hunt(county: str) -> dict:
    if not _HUNTS:
        import acthunt as AH
        _HUNTS.update(AH.load_hunts() or {"__loaded__": {}})
    return _HUNTS.get(county) or {}


def _answered(hunt: dict) -> int:
    """Requests that reached a live server. A status of 0 means the request
    never landed, and a host that never answers has told us about the network
    rather than about the county."""
    return sum(1 for t in (hunt.get("tried") or []) if t.get("status"))


def _hunt_evidence(hunt: dict) -> list:
    if not hunt:
        return []
    import acthunt as AH
    return AH.evidence(hunt, hunt.get("checked") or "")


def _file_evidence(files: list, checked: str) -> list:
    """One evidence row per kind of file the county publishes, naming actual
    files. Somebody auditing this county must be able to see exactly what we
    looked at and what we decided it was, and to overrule us from the URL."""
    if not files:
        return []
    out = []
    for k, urls in sorted(FK.summarise(files).items()):
        out.append({"url": "; ".join(u for u in urls[:4] if u),
                    "checked": checked,
                    "saw": f"{len(urls)} file(s) identified from the county's own published name as "
                           f"{FK.MEANS[k]} (first four listed)"})
    return out


def _review(county: str, why: str, lead: dict) -> dict:
    return {"status": REVIEW, "county": county, "why": why,
            "classification": lead.get("classification"), "pages_read": lead.get("pages_read", 0),
            "site": lead.get("site"), "files": lead.get("files") or [],
            "arcgis": lead.get("arcgis") or [], "vendor_hints": lead.get("vendor_hints") or []}


# Which fingerprints are worth carrying onto a county, and at what proof. A
# hint is a URL match, never a layout read, so nothing here exceeds SUSPECTED
# except where the vendor's own host is unambiguous.
_STRONG_HINTS = {"act", "go2gov", "propertytaxpayments", "govease", "truth_in_taxation",
                 "certified_payments"}


def _vendor(hints: list) -> dict:
    usable = [h for h in hints if h not in ("custom_arcgis",)]
    if not usable:
        return {"key": None, "name": None, "version": None, "proof": "UNKNOWN"}
    key = next((h for h in usable if h in _STRONG_HINTS), usable[0])
    import vendors as V
    fam = V.load().get(key) or {}
    return {"key": key, "name": fam.get("name") or key,
            "version": None,
            "proof": "CONFIRMED" if key in _STRONG_HINTS else "SUSPECTED"}


def apply(counties: dict, leads: dict, dirs: dict, *, only=None) -> tuple:
    """Write every proposal that is not a REVIEW. Returns (applied, review)."""
    import registry as R
    applied, review = [], []
    for name, lead in sorted(leads.items()):
        if only and name not in only:
            continue
        c = counties.get(name)
        if c is None or c.get("research_status") != "NOT_RESEARCHED":
            continue                                   # never overwrite a human's work
        p = proposal(lead, dirs.get(name))
        if p["status"] == REVIEW:
            review.append(p)
            continue
        d = dirs.get(name) or {}
        c["research_status"] = p["status"]
        c["primary_collector"] = {"name": d.get("collector_name") or None,
                                  "type": "county_tax_office",
                                  "official_url": d.get("collector_website") or None}
        c["appraisal_district"] = {"name": None, "official_url": d.get("cad_website") or None}
        if d.get("units_served_count"):
            c["taxing_units_collected"] = [
                f"{d['units_served_count']} units listed by the Texas Comptroller's county directory "
                f"as served by this collector"]
        c["delinquency_source"] = dict(c["delinquency_source"],
                                       landing_page_url=d.get("collector_website") or None,
                                       bulk_download_available=False if p["status"] != "BLOCKED" else None,
                                       account_lookup_available=True if (lead.get("portals")) else None,
                                       source_type=("account_portal" if lead.get("portals") else None))
        c["automation_feasibility"] = "RECORDS_REQUEST" if p["records_request_required"] else "UNKNOWN"
        c["confidence"] = "MEDIUM" if p["status"] == "RECORDS_REQUEST_REQUIRED" else "UNKNOWN"
        c["public_access"] = p["why"]
        c["automation_notes"] = p["next_action"]
        c["records_request_required"] = p["records_request_required"]
        c["quality"] = dict(R.blank_quality(), **p["quality"])
        c["vendor"] = p["vendor"]
        c["discovery"] = {"classification": lead.get("classification"), "checked": lead.get("checked"),
                          "note": (lead.get("notes") or [None])[0]}
        c["evidence"] = p["evidence"]
        c["last_verified"] = lead.get("checked")
        applied.append((name, p["status"]))
    return applied, review


if __name__ == "__main__":
    import directory as DIR, discover as DSC, registry as R
    counties, leads, dirs = R.load(), DSC.load(), DIR.load()
    dry = "--dry-run" in sys.argv
    applied, review = apply(counties, leads, dirs)
    by = {}
    for _, st in applied:
        by[st] = by.get(st, 0) + 1
    print(f"{len(applied)} counties classified from the probe: " +
          ", ".join(f"{k}={v}" for k, v in sorted(by.items())))
    print(f"{len(review)} need a person to read them:")
    for r in review[:60]:
        print(f"  {r['county']:<14} {r['classification'] or '—':<17} pages={r['pages_read']}  {r['why'][:95]}")
    if not dry:
        R.save(counties)
        problems = R.validate(counties)
        print("registry:", problems[:5] or "clean")

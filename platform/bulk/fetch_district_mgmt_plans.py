#!/usr/bin/env python3
"""Read every groundwater authority's TWDB-approved groundwater management
plan → data/water/district_mgmt_plans.json.

What. Texas Water Code 36.1071 makes every groundwater conservation district
adopt a management plan and submit it to the Texas Water Development Board,
which reviews and approves it. TWDB then publishes the approved plan itself,
under its own per-district path (/groundwater/docs/GCD/<slug>/). That is an
official state-agency copy of a document the district wrote, and it does not
depend on the district having a working website — which is why this exists.

Why it matters for rules. A management plan is NOT a rules document, and this
file never treats one as a substitute. But districts routinely attach their
adopted rules to the plan they file, and where they do, TWDB is publishing the
rules too. Corpus Christi ASR is the case that prompted this: TWDB lists a
City of Corpus Christi parks URL as that district's website, so crawling it
returned city documents and no rules, while TWDB's own copy of the district's
2019 plan carries the full "Rules and Regulations of the Corpus Christi
Aquifer Storage and Recovery Conservation District" as Appendix C.

So this reads each plan and reports, per district, whether the plan carries an
embedded rules document, with the evidence for saying so: the appendix or
cover line that names it, and how many numbered "Rule N.N" headings follow.
It decides nothing else. Nothing reaches data/water/district_rules.yaml from
here automatically; that store takes a quoted rule number chosen by someone
who read around it.

Read the counts honestly. Four stages are kept apart and reported apart:
LISTED (TWDB names a plan), FETCHED (its bytes arrived), READ (a text layer
came out) and RULES_EMBEDDED (the text carries the district's own rules). A
plan that is listed and never fetched is not a plan we hold.

Disk. Plans run from a few hundred kilobytes to tens of megabytes and the full
set is over a gigabyte, which does not fit here. Every PDF is fetched to
data/water/raw/mgmt_plans/ (gitignored, never in git) and converted; the PDF is
KEPT while the budget allows and otherwise released after its text is safely
written, with `pdf_retained: false` and the reason recorded so the store never
implies a file is on disk when it is not. The text extract is kept either way,
and the plan itself stays retrievable at the TWDB URL recorded beside it.

Source: TWDB, Groundwater Management Plans, as listed in
data/water/gcd_directory.json (built by build_gcd_directory.py).

Each host's robots.txt is asked for first and kept (robotsrule.py, from
2026-11-12; the passes before that day asked no host): a plan it does not
allow is not requested, nor a redirect into one followed. It is recorded as an
attempt that was not fetched, and the next plan listed is tried.

Usage:
  python3 platform/bulk/fetch_district_mgmt_plans.py --build [--limit N]
                                   [--pause 1.0] [--refetch] [--only NAME]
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
from urllib.parse import urljoin as _urljoin, urlparse as _urlparse

import robotsrule

import refusalrecord
import storeio

VERSION = "district-mgmt-plans-2"
# The same honest identity the rules crawler uses. It says who is asking and
# what for, and it is not a browser string. A district or agency that declines
# to serve it has declined, and that answer is recorded, not worked around.
UA = "acre-ai water research (python-requests; groundwater district management plans)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIRECTORY = os.path.join(ROOT, "data", "water", "gcd_directory.json")
OUT = os.path.join(ROOT, "data", "water", "district_mgmt_plans.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "mgmt_plans")

PAUSE_S = 1.0
MIN_CHARS_PER_PAGE = 100.0
# A TEXT LAYER THIS THIN IS A COVER SHEET ON A SCAN, NOT A DOCUMENT THAT WAS
# READ. Measured across the 93 plans this pass called read, the density splits
# cleanly: three sit at 6.9, 23.2 and 30.4 characters a page (Coastal Plains at
# 153 pages and 1,058 characters, Starr at 112 and 2,593, Clear Fork at 149 and
# 4,528) and the next thinnest is 246, with a median of 2,011. `read` used to
# mean text.strip() was non-empty, so a 149-page scan whose only text is its
# cover passed as read and its contents were never looked for. The threshold is
# set inside that order-of-magnitude gap rather than at a figure chosen to move
# any particular plan.
MAX_MB = 60.0                 # default ceiling for one plan; --max-mb raises it
MAX_ATTEMPTS = 4              # plans tried per district, newest first, before giving up
KEEP_PDF_BUDGET_MB = 400.0    # total PDF bytes this pass will leave on disk
FREE_FLOOR_MB = 900.0         # below this much free space, no PDF is retained
STOP_FLOOR_MB = 500.0         # below this much free space, the pass stops

# A rules document announcing itself inside a plan, and the corroboration.
#
# The first attempt keyed on the title alone and took the LAST occurrence as the
# document. That failed on the case this file was written for: a rulebook prints
# its own name in a running footer on every page, so the last occurrence sat at
# the END of the rules with nothing numbered after it, and the detector reported
# "a contents entry, not the rulebook" about 77 rules it had just read past.
#
# So the title and the corroboration are measured separately and over the WHOLE
# plan. A title must be a line that is ONLY the title — "in accordance with
# District Rules and Regulations" is prose in nearly every plan and is not a
# document announcing itself, and a full-line anchor is what tells them apart.
# The corroboration is the count of DISTINCT numbered rule headings: one is a
# cross-reference, a dozen is a rulebook. Both numbers are reported next to the
# verdict, and the threshold is named in the store, so the judgment can be
# argued with instead of being taken on faith.
MIN_DISTINCT_RULES = 12
_TITLE_LINE = re.compile(
    r"^(?:appendix\s+[A-Z][\.\-\u2013\u2014:]?\s*)?"
    r"(?:rules?\s+and\s+regulations\s+of\s+the\s+.{0,90}"
    r"|.{0,60}\bdistrict\s+rules\b"
    r"|.{0,90}\brules\s+and\s+regulations\b)$", re.I)
# A line can end at the words "District Rules and Regulations" and still be the
# middle of a sentence — "Objective: Each year, the District will review and
# evaluate District Rules and Regulations" wrapped exactly there in one plan.
# A document's own title does not conjugate a verb.
_PROSE = re.compile(r"\b(will|shall|must|may|including|pursuant|accordance|these|outlined|"
                    r"enforce|evaluate|adopted by)\b", re.I)
# THIS PATTERN IS DELIBERATELY NARROW and stays narrow. It requires the word
# RULE before the number, which means a rulebook numbered as SECTIONS reads as
# zero rules here: Menard County UWD files its complete adopted rulebook as
# Appendix D to its plan, numbered 1.01 through 17.x, and this counted none of
# them. Widening it to bare decimal headings was measured across all 92 plans
# whose text is held and REJECTED: it flips 28 districts, and among them
# Southern Trinity, whose "twenty rules" turn out to be its own appendix
# contents list (10.1 Geological Cross Section, 10.2 TWDB GAM Run 19-016 ...
# 10.12 Rules). That is precisely how a district with no reachable rulebook
# would come to look as though it had one. A section-numbered rulebook inside a
# plan is found by a person reading it, not by loosening this.
_RULE_HEADING = re.compile(r"(?:^|\n)[ \t]*(?:RULE|Rule)\s+(\d+\.\d+)\b")
_ADOPTED = re.compile(r"\b(?:original(?:ly)?|adopted|effective|amended|revised)\s*[:\-]?\s*"
                      r"([A-Z][a-z]+ \d{1,2},? \d{4})", re.I)


def _free_mb(path: str) -> float:
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:70]


def plans_newest_first(rec: dict) -> list[dict]:
    """Every plan TWDB publishes a file for, newest first.

    A plan row with state "due" carries no URL: TWDB is recording that the
    district owes one, not offering it. Those rows are skipped, and a district
    whose only listed plan is overdue yields nothing to fetch.

    The list is returned rather than just its head because the newest listed
    plan is often NOT a TWDB copy. TWDB links a district's own site for the
    most recent cycle in several cases, and those links are the ones that fail:
    Rolling Plains' newest is on rollingplainsgcd.gov, which answers this
    crawler 406, and Southwestern Travis's is a page rather than a file. When
    the newest cannot be fetched, the state's own older copy still answers the
    question this pass is asking — so the reader walks down the list and says
    which one it read and what it could not get.
    """
    have = [p for p in (rec.get("management_plans") or []) if p.get("url")]
    return sorted(have, key=lambda p: (p.get("year") or 0,
                                       "twdb.texas.gov" in (p.get("url") or "")), reverse=True)


def latest_plan(rec: dict) -> dict | None:
    """The newest plan TWDB actually publishes a file for."""
    got = plans_newest_first(rec)
    return got[0] if got else None


def who_answered(url: str) -> str:
    """The host that answered, for a failure message that blames the right one.

    Saying "TWDB answered 404" about a link on the district's own domain is
    wrong twice: it accuses the wrong party, and it hides that the district is
    the one whose file is missing.
    """
    host = _urlparse(url).netloc.lower()
    if host.endswith("twdb.texas.gov"):
        return "TWDB"
    return host or "the server"


_PDF_LINK = re.compile(r"""href\s*=\s*["']([^"']+?\.pdf[^"']*)["']""", re.I)
_PLAN_WORDS = ("management", "mgmt", "plan")


def looks_like_pdf(body: bytes) -> bool:
    """Whether these bytes are a PDF, by the file's own magic rather than a header.

    A content-type is what a server SAYS; %PDF is what the file IS. This matters
    because TWDB sometimes lists a district's landing PAGE where the other rows
    list a file, and a page saved under a .pdf name reads as a PDF with zero
    pages — which the reader then explained as "a scan that needs OCR", sending
    an OCR job after a document that was never an image. Santa Rita and
    Southwestern Travis sat in that state until the bytes were looked at.
    """
    return body[:1024].lstrip()[:5].startswith(b"%PDF")


def plan_pdf_on_page(body: bytes, base_url: str) -> str:
    """The plan PDF a landing page links, or "" when the page links none.

    Only ONE hop is taken and only to a .pdf on that page, so this follows a
    link the publisher put there rather than searching a site. A link whose text
    or filename names a management plan wins; otherwise, when the page offers
    exactly one PDF, that one is taken. Where a page offers several and none
    names a plan, nothing is taken and the row says so — guessing between a
    district's rules, its fee schedule and its plan would be worse than stopping.
    """
    try:
        html = body.decode("utf-8", errors="replace")
    except (UnicodeDecodeError, AttributeError):
        return ""
    hrefs = [h for h in _PLAN_LINKS(html)]
    if not hrefs:
        return ""
    named = [h for h in hrefs if all_words_in(h, _PLAN_WORDS[:1]) or all_words_in(h, ("plan",))]
    pick = named[0] if named else (hrefs[0] if len(hrefs) == 1 else "")
    return _urljoin(base_url, pick) if pick else ""


def _PLAN_LINKS(html: str) -> list:
    seen, out = set(), []
    for m in _PDF_LINK.finditer(html):
        h = m.group(1).strip()
        if h and h not in seen:
            seen.add(h)
            out.append(h)
    return out


def all_words_in(href: str, words) -> bool:
    low = href.lower()
    return all(w in low for w in words)


def read_pdf(path: str) -> tuple[str, int]:
    """Text and page count from a PDF. Empty text means no text layer."""
    pages = 0
    if shutil.which("pdfinfo"):
        try:
            info = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=120)
            m = re.search(r"^Pages:\s+(\d+)", info.stdout, re.M)
            pages = int(m.group(1)) if m else 0
        except (subprocess.SubprocessError, OSError, ValueError):
            pages = 0
    if not shutil.which("pdftotext"):
        return "", pages
    txt = path + ".txt"
    try:
        subprocess.run(["pdftotext", "-layout", path, txt], capture_output=True, timeout=600)
    except (subprocess.SubprocessError, OSError):
        return "", pages
    if not os.path.exists(txt):
        return "", pages
    with open(txt, encoding="utf-8", errors="replace") as fh:
        return fh.read(), pages


def find_embedded_rules(text: str) -> dict:
    """Does this plan carry the district's own rules, and on what evidence?

    Reports the title lines that name a rules document, how many distinct
    numbered rules the plan carries, and the adoption dates printed near the
    first title. A title with almost no numbered rules behind it is reported as
    a title and not as a rulebook; numbered rules with no title are reported as
    unnamed rule text, because a plan that cites its own rules by number is not
    the same as a plan that attaches them.
    """
    titles, first_at = [], -1
    pos = 0
    for line in text.split("\n"):
        stripped = " ".join(line.split())
        if (6 <= len(stripped) <= 140 and _TITLE_LINE.match(stripped)
                and not _PROSE.search(stripped)):
            titles.append(stripped)
            if first_at < 0:
                first_at = pos
        pos += len(line) + 1
    headings = _RULE_HEADING.findall(text)
    uniq = sorted(set(headings), key=lambda s: [int(x) for x in s.split(".")])
    seen, named = [], []
    for t in titles:
        if t.lower() not in seen:
            seen.append(t.lower())
            named.append(t)
    dates = []
    if first_at >= 0:
        dates = [" ".join(d.split()) for d in _ADOPTED.findall(text[first_at:first_at + 4000])]
    enough = len(uniq) >= MIN_DISTINCT_RULES
    if named and enough:
        why = (f"the plan names a rules document and carries {len(uniq)} distinct numbered rules "
               f"({uniq[0]} through {uniq[-1]})")
    elif named:
        why = (f"a line names a rules document but only {len(uniq)} distinct numbered rules follow "
               f"anywhere in the plan, under the {MIN_DISTINCT_RULES} this pass calls a rulebook — "
               "a contents entry or a reference, not the document")
    elif enough:
        why = (f"{len(uniq)} distinct numbered rules appear but no line names a rules document — "
               "unnamed rule text, which needs a person before it is called this district's rules")
    else:
        why = "no line names a rules document and no body of numbered rules follows"
    return {"rules_embedded": bool(named and enough),
            "title": named[0] if named else "",
            "titles": named[:6],
            "rule_headings": len(headings),
            "distinct_rule_numbers": len(uniq),
            "min_distinct_rules": MIN_DISTINCT_RULES,
            "first_rule": uniq[0] if uniq else "",
            "last_rule": uniq[-1] if uniq else "",
            "dates_near_the_first_title": dates[:6],
            "title_starts_at_char": first_at,
            "why": why}


def keep_this_pdf(mb: float, kept_mb: float, free_mb: float,
                  budget_mb: float = KEEP_PDF_BUDGET_MB,
                  floor_mb: float = FREE_FLOOR_MB) -> tuple[bool, str]:
    """Keep this archive, or release it once its text is written?

    Pulled out of the fetch loop so the decision can be TESTED rather than
    inferred. The on-disk consequence of this choice cannot be checked on a
    clean checkout — data/water/raw/ is gitignored, so the files are absent
    there by design — and a check that skips itself proves nothing about the
    rule. This function is the rule, it takes three numbers, and fixtures pin
    every branch of it.

    Two conditions, and BOTH must hold to keep: the pass's retention budget has
    room for this archive, and taking it would leave more than the free-space
    floor. The reason returned on a release says which one refused, because
    "budget spent" and "disk nearly full" call for different answers from
    whoever reads the store.
    """
    over_budget = kept_mb + mb > budget_mb
    under_floor = free_mb - mb <= floor_mb
    if not over_budget and not under_floor:
        return True, ""
    if over_budget and under_floor:
        why = (f"this pass's {budget_mb:.0f} MB retention budget was spent AND keeping it would "
               f"leave under {floor_mb:.0f} MB free")
    elif over_budget:
        why = f"this pass's {budget_mb:.0f} MB retention budget was spent"
    else:
        why = f"keeping it would have left under {floor_mb:.0f} MB of free disk"
    return False, (why + "; the text extract is kept and the plan is still at the url recorded here")


# The names a robots.txt group may address this reader by: the one it gives, and the library it is made of
# (robotsrule.py says why both).
ROBOT_NAMES = (UA, "python-requests")


def build(limit: int, pause: float, refetch: bool, only: str,
          max_mb: float = MAX_MB, session=None) -> dict:
    import time
    import requests

    # One session for the pass, under this reader's name, its redirects held to the rule; each host's robots.txt is
    # asked once, before any plan of it, and the record of refusals stands in front of the rule (refusalrecord.py,
    # from 2026-11-16): a host or an address on it is not asked. A caller may hand its own session in.
    s = session
    if s is None:
        s = requests.Session()
        s.headers["User-Agent"] = UA
    rb = refusalrecord.for_session(s, ROBOT_NAMES, "fetch_district_mgmt_plans", sleep=time.sleep)

    with open(DIRECTORY, encoding="utf-8") as fh:
        directory = json.load(fh)
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            old = (json.load(fh).get("districts") or {})

    os.makedirs(RAW_DIR, exist_ok=True)
    out, kept_mb, n = {}, 0.0, 0
    stopped = ""
    for rec in directory["districts"]:
        name = rec["name"]
        if only and only.lower() not in name.lower():
            continue
        plan = latest_plan(rec)
        if not plan:
            due = [p for p in (rec.get("management_plans") or []) if not p.get("url")]
            out[name] = {"listed": False,
                         "why": ("TWDB lists a plan as DUE and publishes no file for it"
                                 if due else "TWDB lists no management plan for this authority"),
                         "plans_listed": len(rec.get("management_plans") or []),
                         "checked_on": _dt.date.today().isoformat()}
            continue
        prev = old.get(name) or {}
        # Resumable, and it has to account for the fallback. A district whose
        # newest listed plan could not be fetched holds an OLDER one, so
        # comparing the held url to the newest would refetch it every run and
        # spend the budget re-asking a host that already said no. The run is
        # skipped when the held plan IS the newest, or when the last run
        # already tried the newest and recorded what it answered. --refetch
        # overrides, which is how a newly-published plan gets picked up.
        _tried = {a.get("url") for a in (prev.get("attempts") or [])}
        if (prev.get("text_chars") and not refetch
                and (prev.get("plan_url") == plan["url"] or plan["url"] in _tried)):
            out[name] = prev
            continue
        if limit and n >= limit:
            out[name] = prev or {"listed": True, "plan_url": plan["url"],
                                 "why": "not reached in this pass"}
            continue
        if _free_mb(ROOT) < STOP_FLOOR_MB:
            stopped = (f"stopped with {_free_mb(ROOT):.0f} MB free, below the {STOP_FLOOR_MB:.0f} MB "
                       "floor — the remaining districts are untouched, not empty")
            out[name] = prev or {"listed": True, "plan_url": plan["url"], "why": stopped}
            break

        # Walk the candidates newest first. A plan that cannot be fetched is
        # recorded as an attempt and the next one is tried, up to MAX_ATTEMPTS,
        # so a district whose newest plan lives on its own unreachable site
        # still yields the state's copy of the one before it. What was read and
        # what could not be got are both in the row.
        cands = plans_newest_first(rec)[:MAX_ATTEMPTS]
        row = {"listed": True, "checked_on": _dt.date.today().isoformat(),
               "plans_listed": len(rec.get("management_plans") or []), "attempts": []}
        got = None
        n += 1
        for cand in cands:
            if not rb.allows(cand["url"]):
                row["attempts"].append({"url": cand["url"], "year": cand.get("year"), "disallowed_by_robots": True,
                                        "why": f"not fetched: {rb.why_not(cand['url'])}"})
                continue
            try:
                time.sleep(rb.wait(cand["url"], 0.0))
                r = s.get(cand["url"], timeout=180)
            except requests.RequestException as e:
                row["attempts"].append({"url": cand["url"], "year": cand.get("year"),
                                        "why": f"the request to {who_answered(cand['url'])} did not "
                                               f"complete: {type(e).__name__}"})
                time.sleep(pause)
                continue
            to = robotsrule.barred_redirect(r)
            if to:
                row["attempts"].append({"url": cand["url"], "year": cand.get("year"), "disallowed_by_robots": True,
                                        "why": f"not fetched: it redirects to {to}, and {rb.why_not(to)}"})
                time.sleep(pause)
                continue
            if r.status_code != 200 or not r.content:
                row["attempts"].append({"url": cand["url"], "year": cand.get("year"),
                                        "why": f"{who_answered(cand['url'])} answered HTTP "
                                               f"{r.status_code} for the plan TWDB lists"})
                time.sleep(pause)
                continue
            got = (cand, r)
            break
        if got is None:
            row["fetched"] = False
            row["why"] = ("none of the " + str(len(cands)) + " newest plans TWDB lists could be "
                          "fetched; see attempts for what each host said")
            out[name] = row
            continue
        plan, r = got
        row.update({"plan_url": plan["url"], "plan_year": plan.get("year"),
                    "plan_state": plan.get("state", ""), "plan_approved": plan.get("date", "")})
        newest = cands[0]
        if newest["url"] != plan["url"]:
            row["not_the_newest_listed"] = (
                f"TWDB lists a {newest.get('year')} plan at {newest['url']} that could not be "
                f"fetched; what was read here is the {plan.get('year')} plan. The newer one exists "
                "and is not held")
        body = r.content
        # WHAT ARRIVED IS NOT ALWAYS A PDF. TWDB lists some districts' landing
        # PAGE where it lists others' file. One hop is taken to the plan PDF
        # that page links; if the page links none, the row says the body was
        # HTML rather than inventing a scan that needs OCR.
        if not looks_like_pdf(body):
            row["the_url_returned_html_not_a_pdf"] = plan["url"]
            nxt = plan_pdf_on_page(body, plan["url"])
            if nxt and not rb.allows(nxt):
                row["following_that_link_not_fetched"] = f"{nxt}: {rb.why_not(nxt)}"
            elif nxt:
                try:
                    time.sleep(rb.wait(nxt, 0.0))
                    r2 = s.get(nxt, timeout=300)
                    to2 = robotsrule.barred_redirect(r2)
                    if to2:
                        row["following_that_link_not_fetched"] = f"{nxt} redirects to {to2}, and {rb.why_not(to2)}"
                    elif r2.status_code == 200 and looks_like_pdf(r2.content):
                        row["followed_one_link_from_that_page_to"] = nxt
                        r, body = r2, r2.content
                    else:
                        row["following_that_link_did_not_yield_a_pdf"] = (
                            f"{nxt} answered HTTP {r2.status_code}")
                except requests.RequestException as e:                # noqa: BLE001 - recorded
                    row["following_that_link_failed"] = f"{type(e).__name__}: {e}"[:200]
            else:
                row["that_page_links_no_plan_pdf_this_reader_could_identify"] = True
        mb = len(body) / 1e6
        row.update({"fetched": True, "bytes": len(body),
                    "sha256": hashlib.sha256(body).hexdigest(),
                    "content_type": (r.headers.get("content-type") or "").split(";")[0]})
        if mb > max_mb:
            row["read"] = False
            row["why"] = (f"the plan is {mb:.0f} MB, above this pass's {max_mb:.0f} MB ceiling — "
                          "raise --max-mb once there is room for it")
            out[name] = row
            time.sleep(pause)
            continue

        pdf = os.path.join(RAW_DIR, f"{_slug(name)}--{row['sha256'][:8]}.pdf")
        with open(pdf, "wb") as fh:
            fh.write(body)
        text, pages = read_pdf(pdf)
        row["pages"] = pages
        row["text_chars"] = len(text)
        dens = (len(text) / pages) if pages else None
        if dens is not None:
            row["text_chars_per_page"] = round(dens, 1)
        row["read"] = bool(text.strip()) and (dens is None or dens >= MIN_CHARS_PER_PAGE)
        if text.strip() and dens is not None and dens < MIN_CHARS_PER_PAGE:
            row["a_thin_text_layer_is_not_a_read_document"] = (
                f"{len(text):,} characters over {pages} pages is {dens:.1f} a page, under the "
                f"{MIN_CHARS_PER_PAGE:.0f} this pass requires. That is a cover sheet on a scan: "
                "the body is pixels, so nothing in it has been searched for rules and calling it "
                "read would overstate what is held")
        if row["read"]:
            row["text"] = os.path.relpath(pdf + ".txt", ROOT)
        if not row["read"]:
            # A SCAN AND A NON-PDF ARE DIFFERENT OUTCOMES. Saying "scan, needs
            # OCR" about an HTML page sends an OCR job after a document that is
            # not an image, and it did — twice.
            row["why"] = ((row["a_thin_text_layer_is_not_a_read_document"]
                           + " — it needs OCR like any other scan")
                          if row.get("a_thin_text_layer_is_not_a_read_document") else
                          ("what the url returned is not a PDF at all — the first bytes are not "
                           "%PDF — so there is nothing to OCR and nothing to extract; the row "
                           "records the address and whether a plan PDF could be followed from it")
                          if not looks_like_pdf(body) else
                          ("the plan arrived and yielded no text layer — a scan; it needs OCR "
                           "before anything can be read out of it"))
        else:
            row.update(find_embedded_rules(text))
        # Keep the PDF while the budget and the free floor both allow it. The
        # text is already written beside it either way.
        keep, why = keep_this_pdf(mb, kept_mb, _free_mb(ROOT))
        if keep:
            kept_mb += mb
            row["pdf_retained"] = True
            row["pdf"] = os.path.relpath(pdf, ROOT)
        else:
            os.remove(pdf)
            row["pdf_retained"] = False
            row["pdf_released_because"] = why
        out[name] = row
        time.sleep(pause)

    # NO PASS MAY SHRINK THE STORE. --only narrows what is FETCHED, and the
    # free-disk floor stops the pass part way; neither is a statement that the
    # districts they skipped have no plan. Before this, a `--only Medina` run
    # rewrote 101 authorities down to the one it had been asked for and the
    # other hundred rows — every recorded refusal, every read plan — were gone
    # from the file. Every authority in the directory keeps its row.
    for _rec in directory["districts"]:
        _nm = _rec["name"]
        if _nm in out:
            continue
        out[_nm] = old.get(_nm) or {
            "listed": bool(latest_plan(_rec)),
            "why": stopped or "not reached in this pass",
            "checked_on": _dt.date.today().isoformat()}

    listed = sum(1 for r in out.values() if r.get("listed"))
    fetched = sum(1 for r in out.values() if r.get("fetched"))
    read = sum(1 for r in out.values() if r.get("read"))
    embedded = sum(1 for r in out.values() if r.get("rules_embedded"))
    meta = {"built": _dt.date.today().isoformat(), "version": VERSION,
            "source": "TWDB, approved groundwater management plans, as listed per district in "
                      "data/water/gcd_directory.json",
            "authorities": len(out), "plan_listed": listed, "plan_fetched": fetched,
            "plan_read": read, "rules_embedded": embedded,
            "note": "LISTED, FETCHED, READ and RULES_EMBEDDED are four different things and are "
                    "counted separately. A management plan is not a rules document; where one "
                    "carries the district's adopted rules as an attachment, TWDB is publishing "
                    "those rules too, and that is what rules_embedded records. Nothing here "
                    "encodes a rule: data/water/district_rules.yaml takes a quoted rule number "
                    "read by a person.",
            "pdfs_retained": sum(1 for r in out.values() if r.get("pdf_retained")),
            "pdf_budget_mb": KEEP_PDF_BUDGET_MB, "free_mb_at_end": round(_free_mb(ROOT))}
    if stopped:
        meta["stopped"] = stopped
    doc = {"meta": meta, "districts": out}
    storeio.write_json(OUT, doc)
    print(f"→ {OUT}: {listed} plans listed, {fetched} fetched, {read} read, "
          f"{embedded} carry the district's own rules ({meta['pdfs_retained']} PDFs kept, "
          f"{meta['free_mb_at_end']} MB free)")
    if stopped:
        print(f"  {stopped}")
    return doc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="fetch at most N plans this pass")
    ap.add_argument("--pause", type=float, default=PAUSE_S)
    ap.add_argument("--refetch", action="store_true", help="re-read plans already held")
    ap.add_argument("--only", default="", help="substring of one authority's name")
    ap.add_argument("--max-mb", type=float, default=MAX_MB,
                    help=f"ceiling for one plan in megabytes (default {MAX_MB:.0f}); the two "
                         "scanned plans above it are Lower Trinity's and Medina's")
    a = ap.parse_args(argv)
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    if not a.build:
        ap.print_help()
        return 2
    build(a.limit, a.pause, a.refetch, a.only, a.max_mb)
    return 0


if __name__ == "__main__":
    sys.exit(main())

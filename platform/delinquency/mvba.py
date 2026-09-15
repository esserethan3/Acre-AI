#!/usr/bin/env python3
"""
mvba — the monthly tax-sale bid sheets and in-trust lists that McCreary,
Veselka, Bragg & Allen, P.C. (MVBA) publishes for the taxing units it
represents, read as a SECOND sale-list provider beside Linebarger's
(salelist.py), under its own artifact kind.

    python3 platform/delinquency/mvba.py [--county Hill ...] [--dry-run] [--from-manifest PATH]
    python3 platform/delinquency/cli.py sales --provider mvba          # the same, through the CLI

WHAT THE FIRM PUBLISHES. Two pages at mvbalaw.com/tax-sales/: "Monthly Tax
Sales" lists, under a heading that names the sale date ("October Tax Sales
(Tuesday, October 6, 2026)"), one PDF bid sheet per county sold in person
that month; "Trust Properties for Sale" lists one PDF per county of property
struck off to the taxing units at an earlier sale and held in trust. A bid
sheet is a court-ordered sale notice: each tract carries the suit (cause)
number, the taxing unit and defendant, the legal description, the
collector's account number(s), the judgment's last tax year, an approximate
address and a MINIMUM BID. Counties the firm sells through an online-auction
site (mvbataxsales.com, realauction, GovEase) have no PDF here and are not
read by this module.

WHAT IS TAKEN FROM A SHEET, AND WHAT IS NOT. Only the tract number, the
suit number, the account number(s), the judgment year and the sale date
reach a record. The style (the defendant's name), the legal description and
the address are owner identity and location text under this repository's
wall (schema.py): they are never written to a record, an artifact, a QA
report or a log — the raw PDF is retained under cad_local/raw/ and nothing
else keeps them. The minimum bid is NEVER an asserted tax balance: it is
the judgment plus costs as of the judgment date, "may not include tax years
subsequent to the judgment year" (the sheet's own words), and is a floor for
bidding, not a debt; no money field is set from it. The judgment year is
counted in the QA report and not written as a tax year on the record: the
sheet says the judgment runs THROUGH that year, not which years it covers.

WHAT A LISTING ESTABLISHES. A tract on a bid sheet is scheduled for a tax
sale on the sheet's date under a named suit: DELINQUENT_TAX_SALE with the
suit CONFIRMED. A tract on an in-trust list was struck off at an earlier
sale and is held by the taxing units: the same status, with the stage
saying so and the struck-off date where the list states one. Rows on a
trust list whose suit column says "Gift" or "N/A" are land the county
acquired otherwise; they are excluded, not evidence of delinquency.

REMOVAL IS NOT RESOLUTION. Next month's sheet is a new sale; a tract no
longer listed may have sold, been redeemed before the sale, been cancelled,
been postponed or been paid — the firm's pages do not say which. So a county
that leaves the pages is withdrawn (its stage clears from the parcels) with
that reason written down, and nothing is ever written as paid or current.

THE READ IS VERIFIED BEFORE IT IS BELIEVED. Both pages must fetch; every
county PDF the pages link must fetch, convert and parse; a parsed sheet must
number its tracts 1..N without a gap and name at least one account on every
tract; the sale date must be read from the sheet itself. A county whose
document fails any of that is NOT ACCEPTED — nothing is published for it,
nothing withdrawn, no date refreshed — and the failure is on the manifest.
Withdrawal of a county absent from the pages needs both pages fetched
complete on a fresh read. A replay from a manifest keeps the original read's
date and never withdraws.

MATCHING. The account on the sheet is the district's PACS prop_id in every
county measured on 2026-09-14 (Hill 58 of 58, Bandera 10 of 10, Brown 24
of 24, Midland 17 of 19 named in the district's own roll export) and never
ACRE's geo_id apn, so the match runs through the crosswalk crosswalk.py
builds from the district's export (EXACT: the district prints both in one
row). A county without that crosswalk has no identifier basis here — the
sheets carry no point, so proximity cannot corroborate a verbatim match —
and the gate in salelist.run_county refuses it, saying so.

The site's terms: "Copyright by McCreary, Veselka, Bragg & Allen, P.C.
Attorneys at Law. All Rights Reserved." (page footer); robots.txt allows the
pages and states Crawl-delay: 10, which collect.HOST_INTERVAL_S honours. The
sheets are public notices of court-ordered sales (Tax Code 34.01) read for
the facts they state; see platform/docs/data-rights.md.
"""
from __future__ import annotations
import argparse, hashlib, html as _html, json, os, re, subprocess, sys
from collections import Counter
from datetime import date, datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aggregate as AG                                             # noqa: E402
import collect as C                                                # noqa: E402
import normalize as N                                              # noqa: E402
import registry as R                                               # noqa: E402
import salelist as SL                                              # noqa: E402
import schema as S                                                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = "mvbalaw.com"
PAGES = {"month": "https://mvbalaw.com/tax-sales/month-sales/",
         "trust": "https://mvbalaw.com/tax-sales/trust-properties-for-sale/"}
PROVIDER_NAME = "McCreary, Veselka, Bragg & Allen, P.C."
SOURCE_NAME = "monthly tax-sale bid sheets and in-trust property lists published for the taxing units by their delinquent-tax counsel (mvbalaw.com)"
PARSER = "tx_mvba_bid_sheets_v1"
KIND = "mvba"
RAW_KEY = "mvba"
LEDGER_KEY = "MVBA:TX"
MAX_AGE_DAYS = 45                 # the sheets turn over on the first-Tuesday sale cycle
TAG = "mvba"

_MONTHS = {m: i + 1 for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july",
                                            "august", "september", "october", "november", "december"))}
_HREF = re.compile(r"""<a\s[^>]*href\s*=\s*["']([^"']+)["'][^>]*>(.*?)</a>""", re.I | re.S)
_H2 = re.compile(r"<h[1-4][^>]*>(.*?)</h[1-4]>", re.I | re.S)
# A tract line: a small integer in the first columns, then the suit number,
# or — where the sheet sets the suit on its own lines (Bandera) — nothing but
# the minimum bid. A money token is never a suit.
_TRACT = re.compile(r"^\s{0,8}(\d{1,3})(?:\s+(\S{2,24}))?(?:\s|$)")
# "Account #170010", "Acct. #12", and the word Account at a line's end with
# its "#…" two lines later, after the bid and the style (Freestone, Brown):
# the number is the first "#" token after the word, within a short reach.
_ACCOUNT_WORD = re.compile(r"(?:Account|Acct\.?|Tax Account)\b", re.I)
_HASH_ID = re.compile(r"#\s*([A-Z0-9][A-Z0-9\-/.]*)", re.I)
_ACCOUNT_REACH = 90
_JUDGMENT = re.compile(r"Judgment\s+Through\s+Tax\s+Year:?\s*(\d{4})", re.I)
_MONEY = re.compile(r"\$\s?[\d,]+(?:\.\d{2})?")
_SALE_DATE = re.compile(r"PROPERTIES\s+TO\s+BE\s+SOLD\s+ON\s+([A-Z]+)\s+(\d{1,2}),\s*(\d{4})", re.I)
_DATE_LINE = re.compile(r"DATE:\s*([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})")
_TRUST_DATE = re.compile(r"Bid\s+in\s+Trust\s+(\d{1,2})/(\d{1,2})/(\d{4})", re.I)
_MDY_SHORT = re.compile(r"(\d{1,2})-([A-Za-z]{3})-(\d{2})")


def log(county: str, msg: str) -> None:
    SL.log(county, msg, TAG)


def _date(month, day, year):
    """An ISO date from a month written as a name ('October', 'Apr') or a
    number ('10'); None where the three do not make a date."""
    ms = str(month).strip().lower()
    m = int(ms) if ms.isdigit() else (_MONTHS.get(ms) or _MONTHS.get({k[:3]: k for k in _MONTHS}.get(ms[:3], "")))
    try:
        return date(int(year) + (2000 if int(year) < 100 else 0), int(m), int(day)).isoformat() if m else None
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ pages

def page_links(html: str, page: str) -> tuple[list, str | None]:
    """The county PDFs a page links, with the county name the page prints,
    and — for the monthly page — the sale date its heading states.
    Links to auction sites, information sheets and registration are not
    county lists and are skipped. Returns (links, sale_date)."""
    links, sale_date = [], None
    for h in _H2.findall(html):
        t = _html.unescape(re.sub(r"<[^>]+>", "", h)).strip()
        m = re.search(r"\(\s*(?:[A-Za-z]+,\s*)?([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})\s*\)", t)
        if m and "tax sale" in t.lower():
            sale_date = _date(m.group(1), m.group(2), m.group(3))
    for href, text in _HREF.findall(html):
        text = _html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        if not re.search(r"/TaxUploads/.*\.pdf$", href, re.I):
            continue
        low = text.lower()
        if "information" in low or "registration" in low or "auction" in low:
            continue
        m = re.match(r"^(.*?)\s+County\b", text, re.I)
        if not m:
            continue
        links.append({"county_text": m.group(1).strip(), "url": href.replace("&amp;", "&"), "page": page, "text": text})
    return links, sale_date


# ------------------------------------------------------------------ sheets

def _split_accounts(raw: str) -> list:
    """'000565-001000/18953' -> both; '22487, Account #111114' handled by the
    caller; a trailing period or comma is punctuation, not the number."""
    out = []
    for part in re.split(r"[/,]|\s+and\s+", raw, flags=re.I):
        p = part.strip().strip(".,;:").strip()
        p = re.sub(r"^(?:Account|Acct\.?)\s*#\s*", "", p, flags=re.I).strip()
        if p and re.match(r"^[A-Z]?\d[\dA-Z\-./]*$", p, re.I):
            out.append(p.upper())
    return out


def account_numbers(joined: str) -> list:
    """Every account number a tract block names, in order, once each."""
    joined = _MONEY.sub(" ", joined)
    out = []
    for w in _ACCOUNT_WORD.finditer(joined):
        m = _HASH_ID.search(joined, w.end(), min(len(joined), w.end() + _ACCOUNT_REACH))
        if not m:
            continue
        val = m.group(1)
        # "#00583-" at a line's end, "00039-04000-000000" on the next: one number.
        tail = joined[m.end():m.end() + 40]
        while val.endswith("-"):
            nm = re.match(r"\s*([0-9A-Z][0-9A-Z\-./]*)", tail)
            if not nm:
                break
            val += nm.group(1)
            tail = tail[nm.end():]
        for a in _split_accounts(val):
            if a not in out:
                out.append(a)
    return out


def parse_bid_sheet(text: str) -> tuple[list, list, dict]:
    """A monthly bid sheet or a Brown-style in-trust sheet (TRACT / SUIT # /
    STYLE / description with Account # / MIN BID) into listings. Returns
    (listings, problems, header). Each listing: tract, suit, accounts,
    judgment_year, min_bid_stated, struck_off (trust sheets), stage kind.
    The style, description and address are read past and never kept."""
    lines = text.splitlines()
    header = {"sale_date": None, "in_trust": bool(re.search(r"IN[\s-]TRUST\s+PROPERT", text, re.I))}
    m = _SALE_DATE.search(text) or None
    if m:
        header["sale_date"] = _date(m.group(1), m.group(2), m.group(3))
    else:
        m = _DATE_LINE.search(text)
        if m:
            header["sale_date"] = _date(m.group(1), m.group(2), m.group(3))
    # The table starts at the FIRST column header; everything before it is
    # the information sheet and the bidder form. The header and the page
    # title repeat at the top of every later page and are skipped there.
    start = 0
    for i, ln in enumerate(lines):
        if re.search(r"^\s*TRACT\s+SUIT\s*#", ln):
            start = i + 1
            break
    body = [ln for ln in (lines[start:] if start else lines) if ln.strip()
            and not re.search(r"^\s*TRACT\s+SUIT\s*#|PROPERTIES\s+TO\s+BE\s+SOLD|^\s*(?:PROPERTY DESCRIPTION|ADDRESS, ACCT|ORIG\. MIN|BID)\s*$", ln, re.I)]
    # THE TRACT NUMBER SITS IN THE MIDDLE OF ITS BLOCK. The sheet centres the
    # number vertically, so the description lines above it belong to it as
    # much as those below. A block ends at its "Judgment Through Tax Year"
    # line where the sheet prints one (the stacked layouts), else halfway to
    # the next tract number (the wide layouts, where a tract is two or three
    # lines). The first block starts at the column header.
    tracts = []
    for i, ln in enumerate(body):
        m = _TRACT.match(ln)
        if m and not re.match(r"^\s*\d{1,3}\s+(?:Acres?|Acre\b)", ln, re.I) and not _JUDGMENT.search(ln[:40]):
            tracts.append((i, int(m.group(1)), (m.group(2) or "").strip()))
    # Between two tract numbers: where a judgment line is printed, the block
    # ends there; where none is, each line belongs to the NEARER number, a tie
    # going to the earlier one (text flows downward from the number).
    owner = [0] * len(body)
    for n, (i, num, suit) in enumerate(tracts):
        if n == 0:
            for j in range(0, i + 1):
                owner[j] = n
        if n + 1 < len(tracts):
            nxt = tracts[n + 1][0]
            cut = None
            for j in range(i + 1, nxt):
                if _JUDGMENT.search(body[j]) or re.search(r"Judgment\s+Through\s+Tax\s*$", body[j], re.I):
                    cut = j + 1
                    if re.search(r"Year:?\s*$", body[j], re.I) or re.search(r"Tax\s*$", body[j], re.I):
                        cut = min(j + 2, nxt)            # the year wrapped to the next line
                    break
            for j in range(i + 1, nxt + 1):
                if cut is not None:
                    owner[j] = n if j < cut else n + 1
                else:
                    owner[j] = n if (j - i) <= (nxt - j) else n + 1
        else:
            for j in range(i + 1, len(body)):
                owner[j] = n
    blocks = [{"tract": num, "suit": suit, "lines": [body[j] for j in range(len(body)) if owner[j] == n]}
              for n, (i, num, suit) in enumerate(tracts)]
    listings, problems = [], []
    for b in blocks:
        joined = " ".join(x.strip() for x in b["lines"])
        accts = account_numbers(joined)
        jm = _JUDGMENT.search(joined)
        tm = _TRUST_DATE.search(joined)
        suit = b["suit"] or None
        # A suit number carries a digit; a word from the description that
        # happened to sit beside the tract number (Bandera's layout, where the
        # suit is printed on its own lines) is not one.
        if suit and (_MONEY.match(suit) or suit.startswith("$") or not re.search(r"\d", suit)):
            suit = None
        listings.append({"tract": b["tract"], "suit": suit, "accounts": accts,
                         "judgment_year": int(jm.group(1)) if jm else None,
                         "min_bid_stated": bool(_MONEY.search(joined)),
                         "struck_off": _date(tm.group(1), tm.group(2), tm.group(3)) if tm else None,
                         "in_trust": header["in_trust"]})
    nums = [x["tract"] for x in listings]
    if not listings:
        problems.append("no tract rows were found under a TRACT / SUIT # header")
    else:
        expected = list(range(1, max(nums) + 1))
        if sorted(nums) != expected:
            missing = sorted(set(expected) - set(nums))
            dup = sorted({n for n in nums if nums.count(n) > 1})
            problems.append(f"tracts are not numbered 1..{max(nums)} without a gap"
                            + (f" (missing {missing[:8]})" if missing else "") + (f" (repeated {dup[:8]})" if dup else ""))
        for x in listings:
            if not x["accounts"]:
                problems.append(f"tract {x['tract']} names no account number")
    if not header["sale_date"] and not header["in_trust"]:
        problems.append("the sheet states no sale date (no 'PROPERTIES TO BE SOLD ON <date>' or 'DATE:' line)")
    return listings, problems, header


def parse_trust_table(text: str) -> tuple[list, list, dict]:
    """Runnels-style one-line table (Cause # / Styling / Tax Account / Legal /
    Market Value / Struck off Date) and Bandera-style land-held-in-trust table
    (Subdivision / Section / Blk / Lots / PID# / Value / Court Cost / Suit #).
    A row whose suit says Gift or N/A is excluded — the county holds it, but
    not from a tax sale."""
    listings, problems, excluded = [], [], Counter()
    header = {"sale_date": None, "in_trust": True}
    if re.search(r"Struck\s+off\s+Date", text, re.I):
        for ln in text.splitlines():
            m = re.match(r"^\s*(\S+)\s+(.+?)\s+(R?\d{3,})\s+(.+?)\s+\$[\d,]+\.\d{2}\s+(\d{1,2}-[A-Za-z]{3}-\d{2})", ln)
            if not m:
                continue
            d = _MDY_SHORT.match(m.group(5))
            listings.append({"tract": len(listings) + 1, "suit": m.group(1), "accounts": [m.group(3).upper()],
                             "judgment_year": None, "min_bid_stated": False, "in_trust": True,
                             "struck_off": _date(d.group(2), d.group(1), d.group(3)) if d else None})
        if not listings:
            problems.append("no row of the in-trust table could be read (Cause / Tax Account / Struck off Date)")
        return listings, problems, dict(header, excluded=dict(excluded))
    if re.search(r"PID\s*#", text) and re.search(r"Suit\s*#", text, re.I):
        for ln in text.splitlines():
            # PID#, Value, an optional Court Cost, Suit # — the cost column is
            # blank on some rows.
            m = re.search(r"\s(\d{5,7})\s+\$\s*[\d,]+\.\d{2}\s+(?:(?:\$\s*[\d,]+\.\d{2}|N/A)\s+)?(\S+)\s*$", ln)
            if not m:
                continue
            pid, suit = m.group(1), m.group(2)
            if suit.upper() in ("GIFT", "N/A", "#") or not re.search(r"\d", suit):
                excluded[f"suit:{suit}"] += 1
                continue
            listings.append({"tract": len(listings) + 1, "suit": suit, "accounts": [pid], "judgment_year": None,
                             "min_bid_stated": False, "in_trust": True, "struck_off": None})
        if not listings and not excluded:
            problems.append("no row of the land-held-in-trust table could be read (PID# / Value / Suit #)")
        return listings, problems, dict(header, excluded=dict(excluded))
    problems.append("the document is neither a bid sheet nor a recognised in-trust table")
    return listings, problems, dict(header, excluded=dict(excluded))


def parse_document(text: str) -> tuple[list, list, dict]:
    if re.search(r"PROPERTIES\s+TO\s+BE\s+SOLD|^\s*TRACT\s+SUIT\s*#", text, re.I | re.M):
        return parse_bid_sheet(text)
    return parse_trust_table(text)


def pdf_text(path: str) -> str:
    """pdftotext -layout; the layout keeps the tract number in its column."""
    r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext exited {r.returncode}: {r.stderr.decode('utf-8', 'replace')[:200]}")
    return r.stdout.decode("utf-8", "replace")


# ------------------------------------------------------------------ fetch

def _manifest(meta: dict, directory: str | None = None) -> str:
    d = directory or C.raw_dir(RAW_KEY)
    os.makedirs(d, exist_ok=True)
    stamp = meta["retrieved_at"].replace(":", "").replace("-", "")[:15]
    path = C._unique(os.path.join(d, f"manifest.{stamp}.json"))
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)
    return path


def fetch_statewide(*, from_manifest: str | None = None, fetch=None, text_of=None, registry: dict | None = None) -> dict:
    """Both pages, every county PDF they link, each converted and parsed and
    VERIFIED, described by a manifest beside the files. Returns {ok, complete,
    fresh, docs: {county: {...listings...}}, problems, ...}. `complete` means
    both pages fetched and every linked document was accepted; a county whose
    document failed is in `docs` with `accepted` False and its problems.

    `from_manifest` replays a read already on disk with the ORIGINAL dates.
    `fetch` and `text_of` are the page/PDF fetcher and the PDF-to-text
    converter (C.fetch and pdf_text by default) — a test hands in its own."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    registry = registry or R.load()
    lookup = SL.county_lookup(registry)
    if from_manifest:
        with open(from_manifest, encoding="utf-8") as fh:
            man = json.load(fh)
        docs = {}
        for county, d in (man.get("docs") or {}).items():
            docs[county] = dict(d)
            if d.get("accepted") and d.get("path") and os.path.exists(d["path"]):
                text = (text_of or pdf_text)(d["path"])
                listings, problems, header = parse_document(text)
                docs[county]["listings"] = listings
                docs[county]["accepted"] = not problems
                docs[county]["problems"] = problems
                docs[county]["excluded"] = header.get("excluded") or {}
            else:
                docs[county]["listings"] = []
        return {"ok": True, "complete": bool(man.get("complete")), "fresh": False, "docs": docs,
                "retrieved_at": man.get("retrieved_at"), "source_date": man.get("source_date"), "replayed_at": now,
                "manifest": from_manifest, "problems": man.get("problems") or [], "sha256": man.get("sha256"),
                "pages": man.get("pages") or {}}
    fetch = fetch or C.fetch
    text_of = text_of or pdf_text
    pages, links, problems = {}, [], []
    for key, url in PAGES.items():
        snap = fetch(url, RAW_KEY, filename=f"{key}.html", expect="html")      # a page, and it must be one
        if not snap.get("ok"):
            problems.append(f"the {key} page did not fetch: {snap.get('error')}")
            pages[key] = {"url": url, "ok": False, "error": snap.get("error")}
            continue
        with open(snap["path"], encoding="utf-8", errors="replace") as fh:
            html = fh.read()
        got, sale_date = page_links(html, key)
        pages[key] = {"url": url, "ok": True, "path": snap["path"], "sha256": snap["sha256"], "links": len(got),
                      "sale_date": sale_date}
        for lk in got:
            lk["page_sale_date"] = sale_date
        links.extend(got)
    docs = {}
    for lk in links:
        county = SL.canon_county(lk["county_text"], lookup)
        if county is None:
            problems.append(f"the {lk['page']} page links '{lk['text']}', which is not a Texas county this registry knows")
            continue
        fname = os.path.basename(lk["url"].split("?")[0])
        snap = fetch(lk["url"], RAW_KEY, filename=fname, expect="pdf")
        entry = {"county": county, "page": lk["page"], "url": lk["url"], "accepted": False, "problems": [],
                 "page_sale_date": lk.get("page_sale_date"), "listings": []}
        if not snap.get("ok"):
            entry["problems"].append(f"the document did not fetch: {snap.get('error')}")
        else:
            entry.update({"path": snap["path"], "sha256": snap["sha256"], "bytes": snap.get("bytes")})
            try:
                text = text_of(snap["path"])
                listings, doc_problems, header = parse_document(text)
                entry.update({"listings": listings, "problems": doc_problems, "sale_date": header.get("sale_date"),
                              "in_trust": header.get("in_trust"), "excluded": header.get("excluded") or {},
                              "tracts": len(listings)})
                if lk["page"] == "month" and header.get("sale_date") and lk.get("page_sale_date") \
                        and header["sale_date"] != lk["page_sale_date"]:
                    entry["problems"].append(f"the sheet's sale date {header['sale_date']} is not the page's {lk['page_sale_date']}")
                entry["accepted"] = not entry["problems"]
            except Exception as e:                                   # noqa: BLE001 — a document that cannot be read is a documented failure
                entry["problems"].append(f"the document could not be converted or parsed: {type(e).__name__}: {e}")
        if county in docs:
            # A county on both pages (a sale this month AND trust land) keeps both documents.
            docs[f"{county}|{lk['page']}"] = entry
        else:
            docs[county] = entry
    complete = all(p.get("ok") for p in pages.values()) and bool(pages) and all(d["accepted"] for d in docs.values()) and not problems
    digest = hashlib.sha256("\n".join(sorted(d.get("sha256") or "" for d in docs.values())).encode()).hexdigest() if docs else None
    meta = {"source_url": PAGES["month"], "pages": pages, "retrieved_at": now, "source_date": now[:10], "parser": PARSER,
            "docs": {k: {kk: vv for kk, vv in v.items() if kk != "listings"} for k, v in docs.items()},
            "complete": complete, "problems": problems, "sha256": digest}
    manifest = _manifest(meta)
    return {"ok": bool(pages) and any(p.get("ok") for p in pages.values()), "complete": complete, "fresh": True, "docs": docs,
            "retrieved_at": now, "source_date": now[:10], "manifest": manifest, "problems": problems, "sha256": digest,
            "pages": pages, "error": None if complete else ("; ".join(problems) or "a county document was not accepted")}


# ------------------------------------------------------------------ records

def stage_text(listing: dict, sale_date: str | None) -> str:
    when = listing.get("struck_off")
    if listing.get("in_trust"):
        return ("struck off to the taxing units at a tax sale and held in trust; available for resale"
                + (f" (struck off {when})" if when else ""))
    if when and sale_date:
        # A monthly sheet's tract marked "Bid in Trust <date>" is county-held
        # land being resold, not a first sale.
        return f"struck off at an earlier tax sale ({when}); scheduled for resale on {sale_date}"
    return f"scheduled for tax sale on {sale_date}" if sale_date else "scheduled for a tax sale (date not read)"


def rows_for(county: str, docs: dict) -> list:
    """The county's listings from every document that names it, as rows the
    county pipeline reads: one row per (tract, account)."""
    rows = []
    for key, d in docs.items():
        if key.split("|")[0] != county or not d.get("accepted"):
            continue
        sale_date = d.get("sale_date") or d.get("page_sale_date")
        for x in d.get("listings") or []:
            for acct in x["accounts"]:
                rows.append({"county": county, "state": "TX", "uid": f"mvba:{county}:{d.get('page')}:{sale_date or 'trust'}:t{x['tract']}:{acct}",
                             "account_nbr": acct, "suit": x["suit"], "tract": x["tract"], "judgment_year": x.get("judgment_year"),
                             "min_bid_stated": x.get("min_bid_stated"), "in_trust": x.get("in_trust"), "struck_off": x.get("struck_off"),
                             "sale_date": sale_date, "document": d.get("url"), "sha256": d.get("sha256"), "path": d.get("path"),
                             "sale_type": "STRUCK OFF" if x.get("in_trust") else ("RESALE" if x.get("struck_off") else "SALE"),
                             "status": "Held in trust" if x.get("in_trust") else "Scheduled for Auction"})
    return rows


def account_form(cfg: dict) -> tuple:
    """What the registry says about how this county's MVBA sheet writes its
    account, where a measurement established it: (rule text, digits) for a
    sheet that writes the district prop_id followed by a fixed number of
    digits (Freestone: 46729000001 for prop_id 46729, measured 23 of 23 on
    the 2026-10-06 sheet); (None, 0) where the registry says nothing. A
    number is never cut without that statement."""
    form = ((cfg or {}).get("sale_list") or {}).get("mvba_account_form") or {}
    try:
        digits = int(form.get("prop_id_then_digits") or 0)
    except (TypeError, ValueError):
        digits = 0
    if digits <= 0:
        return None, 0
    return (f"the district prop_id followed by {digits} digits — registry sale_list.mvba_account_form"
            + (f" (measured: {form['measured']})" if form.get("measured") else "")), digits


def records_for(county: str, fips: str, rows: list, source: dict) -> tuple[list, list, Counter, dict]:
    """DelinquentRecords for one county's listings. No point: the sheets are
    text, so `points` is empty and proximity cannot corroborate here."""
    records, rejects, excluded = [], [], Counter()
    form, digits = account_form(source.get("registry_cfg") or {})
    for row in rows:
        acct = str(row.get("account_nbr") or "").strip()
        if not acct:
            rejects.append({"reason": "no account number on the listing", "uid": row.get("uid")})
            continue
        rid = row["uid"]
        pid = rule = None
        if digits and acct.isdigit() and len(acct) > digits:
            pid, rule = acct[:-digits], form
        records.append(S.DelinquentRecord(
            county=county, county_fips=fips,
            source_account_number=acct, normalized_account_number=N.normalize_account(acct, county),
            source_property_id=pid, property_id_rule=rule,
            tax_year=None, taxing_unit_name=None, taxing_unit_type="unknown",
            delinquent_status=S.STATUS_SALE, tax_suit_status=True, tax_suit_evidence=S.SUIT_CONFIRMED,
            foreclosure_status=True, tax_sale_status=True, tax_sale_stage=stage_text(row, row.get("sale_date")),
            source_name=SOURCE_NAME, source_url=row.get("document") or source.get("source_url"),
            source_file=row.get("path") or source.get("path"), source_record_id=rid,
            source_date=source.get("source_date"), retrieved_at=source.get("retrieved_at"),
            parser=PARSER, source_confidence=S.CONF_MEDIUM,
            raw_record_reference=f"{row.get('path') or ''}#{rid}"))
    return records, rejects, excluded, {}


MVBA = SL.Provider(key=RAW_KEY, kind=KIND, name=PROVIDER_NAME, site=SITE, source_name=SOURCE_NAME, parser=PARSER,
                   ledger_key=LEDGER_KEY, max_age_days=MAX_AGE_DAYS, records_for=records_for, tag=TAG)


# ------------------------------------------------------------------ run

def run_all(counties: list | None = None, *, dry: bool = False, from_manifest: str | None = None,
            registry: dict | None = None, index_dir: str = SL.M.INDEX_DIR, cad_dir: str = AG.CAD,
            reports_dir: str = AG.REPORTS, ledger: bool = True, fetch=None, text_of=None) -> dict:
    registry = registry or R.load()
    snap = fetch_statewide(from_manifest=from_manifest, fetch=fetch, text_of=text_of, registry=registry)
    if not snap.get("ok"):
        print(f"[{TAG}] FETCH NOT ACCEPTED: {snap.get('error')} — no county touched, nothing withdrawn, no date refreshed"
              + (f"; manifest {os.path.relpath(snap['manifest'], ROOT)}" if snap.get("manifest") else ""), flush=True)
        if ledger and not dry and snap.get("fresh"):
            C.record_run(LEDGER_KEY, {"ok": False, "error": snap.get("error"), "retrieved_at": snap.get("retrieved_at")})
        return {"ok": False, "error": snap.get("error"), "problems": snap.get("problems"), "manifest": snap.get("manifest")}
    docs = snap["docs"]
    named = sorted({k.split("|")[0] for k in docs})
    accepted = sorted({k.split("|")[0] for k, d in docs.items() if d.get("accepted")})
    failed = {k.split("|")[0]: d.get("problems") for k, d in docs.items() if not d.get("accepted")}
    print(f"[{TAG}] {len(docs)} county documents {'replayed from ' + os.path.relpath(snap['manifest'], ROOT) + ' (read ' + str(snap['source_date']) + ')' if not snap.get('fresh') else 'fetched'}: "
          f"{len(accepted)} accepted, {len(failed)} not accepted"
          + (f" ({', '.join(sorted(failed))})" if failed else "")
          + ("" if snap.get("complete") else " — the read is NOT complete: no county is withdrawn on it")
          + (f"; page problems: {'; '.join(snap['problems'])}" if snap.get("problems") else ""), flush=True)
    if ledger and not dry and snap.get("fresh"):
        C.record_run(LEDGER_KEY, {"ok": bool(snap.get("complete")), "retrieved_at": snap["retrieved_at"], "source_url": PAGES["month"],
                                  "source_date": snap["source_date"], "sha256": snap.get("sha256"), "parser": PARSER,
                                  "path": os.path.dirname(snap["manifest"]) if snap.get("manifest") else None,
                                  "records_ingested": sum(len(d.get("listings") or []) for d in docs.values()),
                                  "error": None if snap.get("complete") else snap.get("error")})
    source = {"source_name": SOURCE_NAME, "source_url": PAGES["month"], "source_date": snap["source_date"],
              "retrieved_at": snap["retrieved_at"], "replayed_at": snap.get("replayed_at"), "manifest": snap.get("manifest"),
              "sha256": snap.get("sha256"), "path": os.path.dirname(snap["manifest"]) if snap.get("manifest") else None,
              "parser": PARSER}
    may_withdraw = bool(snap.get("fresh")) and snap.get("complete") is True
    wanted = set(counties) if counties else None
    out = {"ok": True, "retrieved_at": snap["retrieved_at"], "documents": len(docs), "counties": {}, "not_accepted": failed}
    names = named if wanted is None else sorted(wanted)
    for name in names:
        cfg = registry.get(name)
        if not cfg:
            print(f"[{TAG}] {name}: not in the registry", flush=True)
            continue
        if name in failed:
            log(name, f"NOT ACCEPTED — {'; '.join(failed[name] or [])}; nothing published, nothing withdrawn, the artifact stands")
            out["counties"][name] = {"county": name, "accepted": False, "problems": failed[name], "publishable": False}
            continue
        rows = rows_for(name, docs)
        if not rows:
            art = AG.parcel_file(name, cad_dir, KIND)
            if not os.path.exists(art):
                log(name, "the pages name no property here and no artifact exists — nothing to do")
            elif may_withdraw:
                out["counties"][name] = SL.withdraw(name, cfg, source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger,
                                                    provider=MVBA, reason=("the firm's pages no longer list this county; the pages do "
                                                                           "not say whether the tracts sold, were redeemed, cancelled, "
                                                                           "postponed or paid"))
            else:
                log(name, "the pages name no property here, but this is a replay or an incomplete read — the artifact stands")
            continue
        res = SL.run_county(name, cfg, rows, dict(source, source_url=rows[0].get("document") or source["source_url"],
                                                  path=rows[0].get("path") or source["path"], sha256=rows[0].get("sha256") or source["sha256"]),
                            dry=dry, index_dir=index_dir, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger, provider=MVBA)
        res["judgment_years_stated"] = sum(1 for r in rows if r.get("judgment_year"))
        res["min_bids_stated"] = sum(1 for r in rows if r.get("min_bid_stated"))
        out["counties"][name] = res
        art = AG.parcel_file(name, cad_dir, KIND)
        if res.get("basis_failed") and may_withdraw and not dry and os.path.exists(art):
            with open(art, encoding="utf-8") as fh:
                already = bool(((json.load(fh) or {}).get("_meta") or {}).get("withdrawn"))
            if not already:
                w = SL.withdraw(name, cfg, source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger, provider=MVBA,
                                reason="the county's identifier basis failed the gate on this read")
                res["withdrawn"], res["withdrawn_because"] = True, w["withdrawn_because"]
    if wanted is None and may_withdraw:
        for name in sorted(registry):
            if name not in named and os.path.exists(AG.parcel_file(name, cad_dir, KIND)):
                with open(AG.parcel_file(name, cad_dir, KIND), encoding="utf-8") as fh:
                    if ((json.load(fh) or {}).get("_meta") or {}).get("withdrawn"):
                        continue
                out["counties"][name] = SL.withdraw(name, registry[name], source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir,
                                                    ledger=ledger, provider=MVBA,
                                                    reason=("the firm's pages no longer list this county; the pages do not say whether "
                                                            "the tracts sold, were redeemed, cancelled, postponed or paid"))
    pub = [n for n, s in out["counties"].items() if s.get("publishable") and not s.get("withdrawn")]
    out["published"] = len(pub)
    out["parcels"] = sum(s.get("parcels", 0) for s in out["counties"].values() if s.get("publishable") and not s.get("withdrawn"))
    out["fresh"], out["complete"], out["manifest"], out["source_date"] = snap.get("fresh"), snap.get("complete"), snap.get("manifest"), snap["source_date"]
    print(f"[{TAG}] {len(pub)} counties published, {len(out['counties']) - len(pub)} not, {out['parcels']:,} parcels named"
          + (" (DRY RUN)" if dry else ""), flush=True)
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county", action="append", help="one county (repeatable); default every county the pages name")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from-manifest", help="replay a read from its manifest, keeping the original read's date; never withdraws")
    a = ap.parse_args(argv)
    res = run_all(a.county, dry=a.dry_run, from_manifest=a.from_manifest)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

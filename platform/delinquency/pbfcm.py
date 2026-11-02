#!/usr/bin/env python3
"""
pbfcm — the county tax-sale sheets Perdue, Brandon, Fielder, Collins & Mott,
L.L.P. (PBFCM) posts for the taxing units it represents, read as a THIRD
sale-list provider beside Linebarger's (salelist.py) and MVBA's (mvba.py),
under its own artifact kind.

    python3 platform/delinquency/pbfcm.py [--county Harris ...] [--dry-run] [--from-manifest PATH]
    python3 platform/delinquency/cli.py sales --provider pbfcm          # the same, through the CLI

WHAT THE FIRM PUBLISHES. One page, pbfcm.com/taxsale.html, linking one PDF
per county sale named docs/taxdocs/sales/MM-YYYY<county>taxsale.pdf (Harris
is one PDF per constable precinct; Kirbyville is Jasper County's sale,
Whitney ISD is Hill County's). Each PDF is the sale notice — the terms of
the sale — followed by the list: for every tract the cause number and
court, the style of the suit, the legal description, the adjudged value,
the estimated minimum bid and the collector's or district's account, laid
out differently by the office that prepared it (a labelled table in the
Houston and Rio Grande Valley sheets, a tract-numbered table in Brazoria's
and Waller's, an unnumbered list elsewhere, and a notice with no list at
all for some counties). The page keeps naming past sales whose files no
longer answer; only sales dated within the read's window are read.

WHAT IS TAKEN FROM A SHEET, AND WHAT IS NOT. Only the account tokens the
county's MEASURED rule recognises, the sale date from the sheet's title and
the count of minimum-bid amounts reach a record. The style (the
defendant's name), the legal description and the address are owner
identity and location text under this repository's wall (schema.py): they
are never written to a record, an artifact, a QA report or a log — the raw
PDF is retained under cad_local/raw/ and nothing else keeps them. The
minimum bid is NEVER an asserted tax balance: it is the judgment plus
costs as of the judgment, a floor for bidding and not a debt; no money
field is set from it. The adjudged value is the court's figure for the
sale, not a market value, and is not kept either.

THE ACCOUNT IS READ BY A RULE MEASURED COUNTY BY COUNTY. Each office
writes a different identifier, so a county's sheet is read only where the
registry carries sale_list.pbfcm_account_form with the token pattern, how
it reaches the parcel key, and the measurement that established it
(Harris: the 13-digit HCAD account, which is ACRE's apn; Hidalgo: the
district geo id without its dashes, restored at the fifth, seventh, tenth
and fourteenth characters; Brazoria: the district property id as ACRE
holds it; Bandera: the district prop_id, joined through the county's
crosswalk). A county without a measured rule is NOT ACCEPTED — its sheet
is fetched and retained, nothing is published for it, and the reason is
on the manifest — because a number cut, padded or reshaped without a
measurement is a guess.

WHAT A LISTING ESTABLISHES. A tract on a sale sheet is scheduled for a
tax sale on the sheet's date under a named suit: DELINQUENT_TAX_SALE with
the suit CONFIRMED. The tract's own cause number is not carried: the
offices print it in a column the text extraction does not keep beside its
account, and a suit number attached to the wrong tract is worse than none.

REMOVAL IS NOT RESOLUTION. Next month's sheet is a new sale; a tract no
longer listed may have sold, been redeemed before the sale, been cancelled,
been postponed or been paid — the page does not say which. A county that
leaves the page is withdrawn (its stage clears from the parcels) with that
reason written down, and nothing is ever written as paid or current.

THE READ IS VERIFIED BEFORE IT IS BELIEVED. The page must fetch; every
in-window sheet it links must fetch and convert; a sheet must state its
sale date in its title and that date must fall in the month its file name
carries; the county must have a measured rule; the rule must find at least
one account; and the sheet must print minimum-bid amounts (a notice with
none is not a list). A county whose document fails any of that is not
accepted — nothing published, nothing withdrawn, no date refreshed — and
the failure is on the manifest. Withdrawal of a county absent from the
page needs a complete fresh read. A replay from a manifest keeps the
original read's date and never withdraws.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, subprocess, sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import aggregate as AG                                             # noqa: E402
import collect as C                                                # noqa: E402
import normalize as N                                              # noqa: E402
import registry as R                                               # noqa: E402
import salelist as SL                                              # noqa: E402
import schema as S                                                 # noqa: E402

SITE = "pbfcm.com"
PAGE = "https://www.pbfcm.com/taxsale.html"
PAGES = {"sales": PAGE}
PROVIDER_NAME = "Perdue, Brandon, Fielder, Collins & Mott, L.L.P."
SOURCE_NAME = "county tax-sale notices and lists published for the taxing units by their delinquent-tax counsel (pbfcm.com/taxsale.html)"
PARSER = "tx_pbfcm_sale_sheets_v1"
KIND = "pbfcm"
RAW_KEY = "pbfcm"
LEDGER_KEY = "PBFCM:TX"
MAX_AGE_DAYS = 45                 # a sale sheet is current for the first-Tuesday cycle it names
AHEAD_DAYS = 120                  # the page posts a sale up to a few months before it
TAG = "pbfcm"
C.HOST_INTERVAL_S[SITE] = 10.0    # the same courtesy the other firms get; the site states no crawl delay

# File names that are not the county's own name.
NAME_MAP = {"kirbyville": "Jasper", "whitneyisd": "Hill", "levelland": "Hockley", "kerrville": "Kerr", "castrocounty": "Castro",
            "ftbend": "Fort Bend", "lulingmanufacturedhome": None}
_HREF = re.compile(r"""href\s*=\s*["']([^"']*docs/taxdocs/sales/(\d{2})-(\d{4})([a-z0-9]+?)(taxsale|manufacturedhomesale|resale|trustsale)\.pdf)["']""", re.I)
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_TITLE_DATE = re.compile(r"\b(" + "|".join(_MONTHS) + r")\s+(\d{1,2})(?:ST|ND|RD|TH)?\s*,?\s*(\d{4})\b", re.I)
_TABLE_START = re.compile(r"(?i)\b(cause\s*no|account|acct|minimum)\b")
_MONEY = re.compile(r"\$\s?[\d,]+\.\d{2}")


def log(county: str, msg: str) -> None:
    SL.log(county, msg, TAG)


def county_for(name: str, registry: dict) -> str | None:
    """The county a file name stands for: the map above first, then the
    registry's names with spaces and punctuation removed (fortbend, sanjacinto)."""
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    key = re.sub(r"pct\d+$", "", key)                       # harrispct1..8
    if key in NAME_MAP:
        return NAME_MAP[key]
    plain = {re.sub(r"[^a-z]", "", c.lower()): c for c in registry}
    if key.endswith("county") and key[:-6] in plain:
        return plain[key[:-6]]
    return plain.get(key)


def page_links(html: str, registry: dict, today: date | None = None) -> tuple[list, list]:
    """Every tax-sale PDF the page links whose file name's month is this
    month or one of the next AHEAD_DAYS' worth: [{name, county, month, year,
    url}] and the problems (names no county resolves). Past months stay on
    the page long after their files are gone; they are not this read's."""
    today = today or date.today()
    lo, hi = today.replace(day=1), today + timedelta(days=AHEAD_DAYS)     # this month's sales and the ones posted ahead
    links, problems, seen = [], [], set()
    for href, mm, yyyy, name, kind in _HREF.findall(html):
        if kind.lower() != "taxsale":
            continue
        try:
            first = date(int(yyyy), int(mm), 1)
        except ValueError:
            continue
        if first < date(lo.year, lo.month, 1) or first > date(hi.year, hi.month, 1):
            continue
        url = href if href.lower().startswith("http") else "https://www.pbfcm.com/" + href.lstrip("/")
        if url in seen:
            continue
        seen.add(url)
        county = county_for(name, registry)
        if county is None:
            if re.sub(r"[^a-z0-9]", "", name.lower()) not in NAME_MAP:
                problems.append(f"the page links '{name}' for {mm}-{yyyy}, which is not a Texas county this registry knows")
            continue
        links.append({"name": name.lower(), "county": county, "month": int(mm), "year": int(yyyy), "url": url})
    links.sort(key=lambda l: (l["county"], l["name"]))
    return links, problems


def pdf_text(path: str) -> str:
    """pdftotext -layout; the layout keeps each office's columns apart."""
    r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext exited {r.returncode}: {r.stderr.decode('utf-8', 'replace')[:200]}")
    return r.stdout.decode("utf-8", "replace")


def sheet_rule(cfg: dict) -> dict | None:
    """The registry's measured rule for this county's sheet, or None. A rule
    needs the token pattern and the measurement that established it."""
    form = ((cfg or {}).get("sale_list") or {}).get("pbfcm_account_form") or {}
    if not form.get("regex") or not form.get("measured"):
        return None
    try:
        re.compile(form["regex"])
    except re.error:
        return None
    return form


def restore_dashes(token: str, positions) -> str:
    """'L100000002001700' with (5, 7, 10, 14) → 'L1000-00-002-0017-00'."""
    cuts = sorted(int(x) for x in positions or ())
    if not cuts:
        return token
    pieces, last = [], 0
    for c in cuts:
        pieces.append(token[last:c]); last = c
    pieces.append(token[last:])
    return "-".join(p for p in pieces if p != "")


def parse_document(text: str, rule: dict | None) -> tuple[list, list, dict]:
    """One sheet into listings under the county's rule. Returns (listings,
    problems, header). Each listing: n (reading order), accounts. The style,
    description and address are read past and never kept."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    header = {"sale_date": None, "accounts": 0, "min_bids": 0}
    for ln in lines[:12]:
        m = _TITLE_DATE.search(ln)
        if m:
            try:
                header["sale_date"] = date(int(m.group(3)), _MONTHS.index(m.group(1).lower()) + 1, int(m.group(2))).isoformat()
            except ValueError:
                header["sale_date"] = None
            break
    start = 0
    for i, ln in enumerate(lines):
        if _TABLE_START.search(ln):
            start = i
            break
    body = "\n".join(lines[start:])
    problems = []
    if not header["sale_date"]:
        problems.append("the sheet states no sale date in its title")
    money = _MONEY.findall(body)
    header["min_bids"] = len(money)
    if not rule:
        problems.append("no measured account rule for this county's sheet in the registry (sale_list.pbfcm_account_form)")
        return [], problems, header
    pat = re.compile(rule["regex"], re.M)
    found, seen = [], set()
    for m in pat.finditer(body):
        # A rule with groups yields their concatenation: an office that breaks
        # the geo id over two lines (Mitchell: "00326-00010-" then
        # "00090-000000" in the same column) is read back as one key.
        # `join_with` puts the county's own separator between the groups
        # (Johnson prints 126-2800-11140 for the district's 126.2800.11140).
        tok = (str(rule.get("join_with", "")).join(g for g in m.groups() if g) if m.groups() else m.group(0)).strip()
        if tok and tok not in seen:
            seen.add(tok); found.append(tok)
    header["accounts"] = len(found)
    if not found:
        problems.append(f"no account token under the county's rule ({rule.get('form', 'rule')}) on the sheet")
    if not money:
        problems.append("the sheet prints no minimum-bid amounts: a notice without a list")
    listings = [{"n": i + 1, "accounts": [tok]} for i, tok in enumerate(found)]
    return listings, problems, header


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


def fetch_statewide(*, from_manifest: str | None = None, fetch=None, text_of=None, registry: dict | None = None,
                    today: date | None = None) -> dict:
    """The page and every in-window sheet it links, each converted and parsed
    under its county's rule and VERIFIED, described by a manifest beside the
    files. Returns {ok, complete, fresh, docs: {'County|name': {...}},
    problems, ...}. `from_manifest` replays a read already on disk with the
    ORIGINAL dates. `fetch` and `text_of` are the fetcher and the PDF-to-text
    converter (C.fetch and pdf_text by default) — a test hands in its own."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    registry = registry or R.load()
    if from_manifest:
        with open(from_manifest, encoding="utf-8") as fh:
            man = json.load(fh)
        docs = {}
        for key, d in (man.get("docs") or {}).items():
            docs[key] = dict(d)
            county = key.split("|")[0]
            # Every retained sheet is parsed again under the county's rule as
            # it stands now, not as it stood when the sheet was fetched: a
            # county that gained a measured rule after a read is served by
            # the retained file, and a sheet rejected then for having no rule
            # is not rejected again for it.
            if d.get("path") and os.path.exists(d["path"]):
                text = (text_of or pdf_text)(d["path"])
                listings, problems, header = parse_document(text, sheet_rule(registry.get(county) or {}))
                docs[key].update({"listings": listings, "accepted": not problems, "problems": problems})
            else:
                docs[key]["listings"] = []
        return {"ok": True, "complete": bool(man.get("complete")), "fresh": False, "docs": docs,
                "retrieved_at": man.get("retrieved_at"), "source_date": man.get("source_date"), "replayed_at": now,
                "manifest": from_manifest, "problems": man.get("problems") or [], "sha256": man.get("sha256"),
                "pages": man.get("pages") or {}}
    fetch = fetch or C.fetch
    text_of = text_of or pdf_text
    pages, problems = {}, []
    snap = fetch(PAGE, RAW_KEY, filename="taxsale.html", expect="html")
    if not snap.get("ok"):
        problems.append(f"the sales page did not fetch: {snap.get('error')}")
        pages["sales"] = {"url": PAGE, "ok": False, "error": snap.get("error")}
        meta = {"source_url": PAGE, "pages": pages, "retrieved_at": now, "source_date": now[:10], "parser": PARSER, "docs": {},
                "complete": False, "problems": problems, "sha256": None}
        return {"ok": False, "complete": False, "fresh": True, "docs": {}, "retrieved_at": now, "source_date": now[:10],
                "manifest": _manifest(meta), "problems": problems, "sha256": None, "pages": pages, "error": "; ".join(problems)}
    with open(snap["path"], encoding="utf-8", errors="replace") as fh:
        html = fh.read()
    links, link_problems = page_links(html, registry, today)
    problems.extend(link_problems)
    pages["sales"] = {"url": PAGE, "ok": True, "path": snap["path"], "sha256": snap["sha256"], "links": len(links)}
    docs = {}
    for lk in links:
        county = lk["county"]
        key = f"{county}|{lk['name']}"
        fname = os.path.basename(lk["url"].split("?")[0])
        dsnap = fetch(lk["url"], RAW_KEY, filename=fname, expect="pdf")
        entry = {"county": county, "page": "sales", "name": lk["name"], "url": lk["url"], "file_month": f"{lk['year']:04d}-{lk['month']:02d}",
                 "accepted": False, "problems": [], "listings": []}
        if not dsnap.get("ok"):
            entry["problems"].append(f"the document did not fetch: {dsnap.get('error')}")
        else:
            entry.update({"path": dsnap["path"], "sha256": dsnap["sha256"], "bytes": dsnap.get("bytes")})
            try:
                text = text_of(dsnap["path"])
                rule = sheet_rule(registry.get(county) or {})
                listings, doc_problems, header = parse_document(text, rule)
                entry.update({"listings": listings, "problems": doc_problems, "sale_date": header.get("sale_date"),
                              "accounts": header.get("accounts"), "min_bids": header.get("min_bids"), "rule": (rule or {}).get("form")})
                if header.get("sale_date") and header["sale_date"][:7] != entry["file_month"]:
                    entry["problems"].append(f"the sheet's sale date {header['sale_date']} is not in the month its file name carries ({entry['file_month']})")
                entry["accepted"] = not entry["problems"]
            except Exception as e:                                   # noqa: BLE001 — a document that cannot be read is a documented failure
                entry["problems"].append(f"the document could not be converted or parsed: {type(e).__name__}: {e}")
        docs[key] = entry
    complete = all(p.get("ok") for p in pages.values()) and bool(pages) and all(d["accepted"] for d in docs.values()) and not problems
    digest = hashlib.sha256("\n".join(sorted(d.get("sha256") or "" for d in docs.values())).encode()).hexdigest() if docs else None
    meta = {"source_url": PAGE, "pages": pages, "retrieved_at": now, "source_date": now[:10], "parser": PARSER,
            "docs": {k: {kk: vv for kk, vv in v.items() if kk != "listings"} for k, v in docs.items()},
            "complete": complete, "problems": problems, "sha256": digest}
    manifest = _manifest(meta)
    return {"ok": True, "complete": complete, "fresh": True, "docs": docs, "retrieved_at": now, "source_date": now[:10],
            "manifest": manifest, "problems": problems, "sha256": digest, "pages": pages,
            "error": None if complete else ("; ".join(problems) or "a county document was not accepted")}


# ------------------------------------------------------------------ records

def stage_text(sale_date: str | None) -> str:
    return f"scheduled for tax sale on {sale_date}" if sale_date else "scheduled for a tax sale (date not read)"


def rows_for(county: str, docs: dict) -> list:
    """The county's listings from every accepted document that names it, as
    rows the county pipeline reads: one row per (document, account)."""
    rows = []
    for key, d in docs.items():
        if key.split("|")[0] != county or not d.get("accepted"):
            continue
        sale_date = d.get("sale_date")
        for x in d.get("listings") or []:
            for acct in x["accounts"]:
                rows.append({"county": county, "state": "TX", "uid": f"pbfcm:{county}:{d.get('name')}:{sale_date or 'undated'}:n{x['n']}:{acct}",
                             "account_nbr": acct, "n": x["n"], "sale_date": sale_date, "document": d.get("url"), "sha256": d.get("sha256"),
                             "path": d.get("path"), "min_bids_stated": d.get("min_bids"), "sale_type": "SALE", "status": "Scheduled for Auction"})
    return rows


def records_for(county: str, fips: str, rows: list, source: dict) -> tuple[list, list, Counter, dict]:
    """DelinquentRecords for one county's listings under its measured rule.
    No point: the sheets are text, so `points` is empty."""
    records, rejects, excluded = [], [], Counter()
    rule = sheet_rule(source.get("registry_cfg") or {})
    if not rule:
        for row in rows:
            rejects.append({"reason": "no measured PBFCM account rule for this county in the registry", "uid": row.get("uid")})
        return records, rejects, excluded, {}
    rule_text = (f"registry sale_list.pbfcm_account_form: {rule.get('form', 'rule')}"
                 + (f" (measured: {rule['measured']})" if rule.get("measured") else ""))
    for row in rows:
        acct = str(row.get("account_nbr") or "").strip()
        if not acct:
            rejects.append({"reason": "no account number on the listing", "uid": row.get("uid")})
            continue
        pid = prule = None
        if rule.get("dashes"):
            pid, prule = restore_dashes(acct, rule["dashes"]), rule_text
        records.append(S.DelinquentRecord(
            county=county, county_fips=fips,
            source_account_number=acct, normalized_account_number=N.normalize_account(acct, county),
            source_property_id=pid, property_id_rule=prule,
            tax_year=None, taxing_unit_name=None, taxing_unit_type="unknown",
            delinquent_status=S.STATUS_SALE, tax_suit_status=True, tax_suit_evidence=S.SUIT_CONFIRMED,
            foreclosure_status=True, tax_sale_status=True, tax_sale_stage=stage_text(row.get("sale_date")),
            source_name=SOURCE_NAME, source_url=row.get("document") or source.get("source_url"),
            source_file=row.get("path") or source.get("path"), source_record_id=row["uid"],
            source_date=source.get("source_date"), retrieved_at=source.get("retrieved_at"),
            parser=PARSER, source_confidence=S.CONF_MEDIUM,
            raw_record_reference=f"{row.get('path') or ''}#{row['uid']}"))
    return records, rejects, excluded, {}


PBFCM = SL.Provider(key=RAW_KEY, kind=KIND, name=PROVIDER_NAME, site=SITE, source_name=SOURCE_NAME, parser=PARSER,
                    ledger_key=LEDGER_KEY, max_age_days=MAX_AGE_DAYS, records_for=records_for, tag=TAG)


# ------------------------------------------------------------------ run

_GONE = ("the firm's page no longer lists a current sale for this county; the page does not say whether "
         "the tracts sold, were redeemed, cancelled, postponed or paid")


def run_all(counties: list | None = None, *, dry: bool = False, from_manifest: str | None = None,
            registry: dict | None = None, index_dir: str = SL.M.INDEX_DIR, cad_dir: str = AG.CAD,
            reports_dir: str = AG.REPORTS, ledger: bool = True, fetch=None, text_of=None, today: date | None = None) -> dict:
    registry = registry or R.load()
    snap = fetch_statewide(from_manifest=from_manifest, fetch=fetch, text_of=text_of, registry=registry, today=today)
    if not snap.get("ok"):
        print(f"[{TAG}] FETCH NOT ACCEPTED: {snap.get('error')} — no county touched, nothing withdrawn, no date refreshed"
              + (f"; manifest {os.path.relpath(snap['manifest'], ROOT)}" if snap.get("manifest") else ""), flush=True)
        if ledger and not dry and snap.get("fresh"):
            C.record_run(LEDGER_KEY, {"ok": False, "error": snap.get("error"), "retrieved_at": snap.get("retrieved_at")})
        return {"ok": False, "error": snap.get("error"), "problems": snap.get("problems"), "manifest": snap.get("manifest")}
    docs = snap["docs"]
    named = sorted({k.split("|")[0] for k in docs})
    accepted = sorted({k.split("|")[0] for k, d in docs.items() if d.get("accepted")})
    failed = {}
    for k, d in docs.items():
        if not d.get("accepted"):
            failed.setdefault(k.split("|")[0], []).extend(d.get("problems") or [])
    print(f"[{TAG}] {len(docs)} county documents {'replayed from ' + os.path.relpath(snap['manifest'], ROOT) + ' (read ' + str(snap['source_date']) + ')' if not snap.get('fresh') else 'read'}: "
          f"{len(accepted)} counties with an accepted sheet, {len(failed)} with one not accepted"
          + (f" ({', '.join(sorted(failed))})" if failed else "")
          + ("" if snap.get("complete") else " — the read is NOT complete: no county is withdrawn on it")
          + (f"; page problems: {'; '.join(snap['problems'])}" if snap.get("problems") else ""), flush=True)
    if ledger and not dry and snap.get("fresh"):
        C.record_run(LEDGER_KEY, {"ok": bool(snap.get("complete")), "retrieved_at": snap["retrieved_at"], "source_url": PAGE,
                                  "source_date": snap["source_date"], "sha256": snap.get("sha256"), "parser": PARSER,
                                  "path": os.path.dirname(snap["manifest"]) if snap.get("manifest") else None,
                                  "records_ingested": sum(len(d.get("listings") or []) for d in docs.values()),
                                  "error": None if snap.get("complete") else snap.get("error")})
    source = {"source_name": SOURCE_NAME, "source_url": PAGE, "source_date": snap["source_date"],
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
        if name in failed and name not in accepted:
            log(name, f"NOT ACCEPTED — {'; '.join(failed[name] or [])}; nothing published, nothing withdrawn, the artifact stands")
            out["counties"][name] = {"county": name, "accepted": False, "problems": failed[name], "publishable": False}
            continue
        rows = rows_for(name, docs)
        if not rows:
            art = AG.parcel_file(name, cad_dir, KIND)
            if not os.path.exists(art):
                log(name, "the page names no current sale here and no artifact exists — nothing to do")
            elif may_withdraw:
                out["counties"][name] = SL.withdraw(name, cfg, source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger,
                                                    provider=PBFCM, reason=_GONE)
            else:
                log(name, "the page names no current sale here, but this is a replay or an incomplete read — the artifact stands")
            continue
        res = SL.run_county(name, cfg, rows, dict(source, source_url=rows[0].get("document") or source["source_url"],
                                                  path=rows[0].get("path") or source["path"], sha256=rows[0].get("sha256") or source["sha256"]),
                            dry=dry, index_dir=index_dir, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger, provider=PBFCM)
        res["documents"] = sorted({r["document"] for r in rows if r.get("document")})
        if name in failed:
            res["documents_not_accepted"] = failed[name]
        out["counties"][name] = res
        art = AG.parcel_file(name, cad_dir, KIND)
        if res.get("basis_failed") and may_withdraw and not dry and os.path.exists(art):
            with open(art, encoding="utf-8") as fh:
                already = bool(((json.load(fh) or {}).get("_meta") or {}).get("withdrawn"))
            if not already:
                w = SL.withdraw(name, cfg, source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger, provider=PBFCM,
                                reason="the county's identifier basis failed the gate on this read")
                res["withdrawn"], res["withdrawn_because"] = True, w["withdrawn_because"]
    if wanted is None and may_withdraw:
        for name in sorted(registry):
            if name not in named and os.path.exists(AG.parcel_file(name, cad_dir, KIND)):
                with open(AG.parcel_file(name, cad_dir, KIND), encoding="utf-8") as fh:
                    if ((json.load(fh) or {}).get("_meta") or {}).get("withdrawn"):
                        continue
                out["counties"][name] = SL.withdraw(name, registry[name], source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir,
                                                    ledger=ledger, provider=PBFCM, reason=_GONE)
    pub = [n for n, s in out["counties"].items() if s.get("publishable") and not s.get("withdrawn")]
    out["published"] = len(pub)
    out["parcels"] = sum(s.get("parcels", 0) for s in out["counties"].values() if s.get("publishable") and not s.get("withdrawn"))
    out["fresh"], out["complete"], out["manifest"], out["source_date"] = snap.get("fresh"), snap.get("complete"), snap.get("manifest"), snap["source_date"]
    print(f"[{TAG}] {len(pub)} counties published, {len(out['counties']) - len(pub)} not, {out['parcels']:,} parcels named"
          + (" (DRY RUN)" if dry else ""), flush=True)
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county", action="append", help="one county (repeatable); default every county the page names in the window")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from-manifest", help="replay a read from its manifest, keeping the original read's date; never withdraws")
    a = ap.parse_args(argv)
    res = run_all(a.county, dry=a.dry_run, from_manifest=a.from_manifest)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
salelist — the tax-sale list the taxing units' delinquent-tax counsel publishes,
read as a PARTIAL signal for every county it names.

    python3 platform/delinquency/salelist.py [--county Dallas ...] [--dry-run] [--from-file PATH]
    python3 platform/delinquency/cli.py sales                       # the same, through the CLI

WHAT THIS IS, AND IS NOT. Linebarger Goggan Blair & Sampson collects delinquent
taxes for taxing units across a large share of Texas counties and publishes at
taxsales.lgbs.com the properties it has in the foreclosure process: scheduled
for a tax sale or a resale, struck off to the taxing units at a sale that drew
no bidder, or listed for a future sale. Every listing carries the collector's
account number, the cause number of the suit, and a point.

That is the TAIL of delinquency. A parcel can owe for years without reaching a
suit, and most delinquent parcels never do, so a county whose only source is
this list has a signal about a few hundred parcels and nothing about the rest.
Therefore:

  - a listing establishes DELINQUENT_TAX_SALE (scheduled, or struck off) or
    DELINQUENT_TAX_SUIT (listed for a future sale, no date set) on the parcel
    it names, with the suit CONFIRMED: the list is published by the firm that
    files the suits, and each row names the cause;
  - absence from the list establishes NOTHING. This module never writes
    parcel.tax_delinquency_checked, its artifact is a separate file
    (cad_local/<County>.delinquency.sales.json), and its count is kept apart
    from the seven (registry.SALE_STAGE), never folded into "ingested" or
    "available";
  - it carries NO money. The site's own FAQ calls the posted minimum bid an
    estimate of the judgment plus costs, and the "value" is not a balance;
    neither is a debt the collector states, so neither reaches a parcel;
  - it carries no tax year: the list does not say which years the judgment
    covers.

WHAT EACH LISTING KIND ESTABLISHES, in the source's own words (its FAQ):
    "Future Sales: Properties that have not been scheduled for sale, may be
     set for sale in the future."                  -> in suit; no sale stated
    "Struck-Off Properties: Property that is not sold at tax sales and is
     struck off to the taxing jurisdictions in trust may be purchased for the
     minimum bid amount due in the original tax sale at any time."
                                                   -> a tax sale happened
    SALE / RESALE with a sale date                 -> a sale is scheduled
    "Cancelled", "Sold"                            -> not a live listing; skipped

MATCHING IS THE RISK. The account number is whatever the county's collector
uses, which in most counties IS the appraisal district's number ACRE keys on
and in some is not (Bell's PACS prop_id, Tarrant's eleven-digit tax account).
A coincidence of digits attaches a struck-off lot to a stranger's tract with
the strongest label this layer prints. So a match is made ONLY on an
identifier — the county's crosswalk, a measured account rule in normalize.py,
the registry's research statement of the collector's account, or, failing
those, verbatim equality of the listing's account and ACRE's apn — and the
basis is written into the county's QA report (identifier_basis). Then two
things guard the identifier:

  - PROXIMITY CORROBORATION. Each listing carries a geocoded point. A match
    whose parcel centroid lies more than GEO_TOLERANCE_M from that point is
    detached as a probable coincidence, and a county whose matches mostly
    fail the test is not published. This corroborates a match; it does not
    prove the point sits on the parcel (the site's own terms call its
    geocoding "not reliable"), and it never MAKES a match. A wrong point
    detaches a true match — a miss, the safe direction — and can never
    attach a false one.
  - MINIMUMS. Under the verbatim-equality basis the namespace is established
    only by the listings themselves, so at least MIN_CORROBORATED_DEFAULT_BASIS
    matches must be corroborated before the county publishes; with no point
    to check at all, MIN_ATTACHED_UNVERIFIED matches; and the roll's 50%
    match-rate floor is waived only where MIN_CORROBORATED_FOR_FLOOR_WAIVER
    corroborated matches say the low rate is ACRE's coverage, not the
    identifier.

THE STATEWIDE READ IS ALL OR NOTHING. A list read page by page can be cut
short (a page limit, a failed page), can move under the reader (a listing
that shifts between pages is read twice or missed), and can come back short
of the total the API itself reports. fetch_statewide verifies the read —
terminal pagination, the reported total, contiguous offsets, no repeated
page, no empty page before the last, unique listing ids — and writes a
manifest beside the pages. An incomplete or malformed read publishes
nothing, withdraws nothing and refreshes no date; the last complete snapshot
stands with its own dates, and the failure is recorded in the ledger and
shown by `cli.py status`. A replay from a manifest (--from-manifest) keeps
the snapshot's original retrieval date as the evidence date and records the
replay separately; a replay never withdraws a county.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aggregate as AG                                             # noqa: E402
import collect as C                                                # noqa: E402
import match as M                                                  # noqa: E402
import normalize as N                                              # noqa: E402
import registry as R                                               # noqa: E402
import schema as S                                                 # noqa: E402
import validate as V                                               # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
SITE = "https://taxsales.lgbs.com/"
API = "https://taxsales.lgbs.com/api/property_sales/"
PROVIDER = "Linebarger Goggan Blair & Sampson, LLP"
SOURCE_NAME = "tax-sale list published for the taxing units by their delinquent-tax counsel (taxsales.lgbs.com)"
PARSER = "tx_lgbs_tax_sales_v1"
KIND = "sales"                    # the artifact and QA suffix: <County>.delinquency.sales.json, <fips>_sales_qa.json
RAW_KEY = "lgbs"                  # cad_local/raw/tax_delinquency/lgbs/<date>/ — the list is statewide, not one county's
LEDGER_KEY = "Linebarger:TX"      # the statewide fetch in cad_local/.delinquency.json; per county it is "<County>:sales"
PAGE = 1000
MAX_PAGES = 200                   # a read that still has a next page here is INCOMPLETE, never accepted
MAX_AGE_DAYS = 45                 # the list turns over on the first-Tuesday sale cycle; older than this is stale
# PROXIMITY CORROBORATION: the listing's geocoded point against the matched
# parcel's centroid. A section is 1.6 km on a side, so its centroid is within
# ~1.2 km of any point on it; 2 km leaves room for a geocoder that lands on
# the road rather than the tract, and still catches a coincidental account
# in another part of the county. Within tolerance CORROBORATES the match; it
# does not place the point on the parcel.
GEO_TOLERANCE_M = 2000.0
# Below this share of corroborated matches among those with a point to check,
# the county's identifier is not its apn and nothing is published.
MIN_GEO_AGREEMENT = 0.80
# A county with no verifiable point at all publishes only if this many
# listings attached: at a ~2% coincidence rate (Bell's measured 144 of 8,307)
# the chance that three or more of five attach by accident is under 0.01%.
MIN_ATTACHED_UNVERIFIED = 5
# With at least this many attached listings corroborated by proximity, a low
# match rate is read as ACRE's coverage rather than a wrong identifier, and
# the roll's 50% floor becomes a warning: Harris attaches 184 of 386 listings
# under its registry-stated HCAD account, 182 of them within 2 km of their
# parcel's centroid — the other 200 are accounts the ACRE index does not
# carry, not accidents.
MIN_CORROBORATED_FOR_FLOOR_WAIVER = 20
# Under the verbatim-equality basis nothing but the listings themselves says
# the collector's account is the apn, so this many corroborated matches are
# needed before the county publishes. At Bell's measured coincidence rate
# (144 of 8,307 accounts, 1.7%) and a ~1% chance that a coincidental parcel
# also lies within 2 km, five corroborated matches by accident is ~1e-19;
# one or two is a namespace nobody has established.
MIN_CORROBORATED_DEFAULT_BASIS = 5

# The source's own vocabulary, mapped to what this layer may say.
KINDS = {
    "SALE":        {"status": S.STATUS_SALE, "sale": True, "foreclosure": True,
                    "stage": "scheduled for tax sale"},
    "RESALE":      {"status": S.STATUS_SALE, "sale": True, "foreclosure": True,
                    "stage": "struck off at an earlier tax sale; scheduled for resale"},
    "STRUCK OFF":  {"status": S.STATUS_SALE, "sale": True, "foreclosure": True,
                    "stage": "struck off to the taxing units at a tax sale and held in trust; available for resale"},
    "FUTURE SALE": {"status": S.STATUS_SUIT, "sale": None, "foreclosure": None,
                    "stage": "in the delinquent-tax counsel's inventory for a future tax sale; no sale date set"},
}
LIVE_STATUSES = {"Available for Future Sale", "Scheduled for Auction", "Scheduled for Online Auction"}
NOT_LIVE = {"Cancelled", "Sold"}


@dataclass(frozen=True)
class Provider:
    """One publisher of a tax-sale list. The county pipeline (records ->
    match -> corroboration -> gate -> artifact) is the same for every
    provider; what differs is who publishes, how the rows are read into
    records, and the artifact kind the result is written under, so two
    providers naming the same county never overwrite each other and the
    stamping pass merges them knowing which is which."""
    key: str                  # raw snapshot directory under cad_local/raw/tax_delinquency/
    kind: str                 # artifact and QA suffix: <County>.delinquency.<kind>.json, <fips>_<kind>_qa.json
    name: str                 # the firm, as the QA report and the tax line name it
    site: str                 # the host the tax line cites
    source_name: str
    parser: str
    ledger_key: str           # the statewide read in cad_local/.delinquency.json
    max_age_days: int
    records_for: object       # (county, fips, rows, source) -> (records, rejects, excluded, points)
    tag: str = "sales"        # the log prefix


def log(county: str, msg: str, tag: str = "sales") -> None:
    print(f"[{tag}] {county:<14} {msg}", flush=True)


# --------------------------------------------------------------------- fetch

def verify_pages(pages: list, total, *, max_pages: int = MAX_PAGES) -> list:
    """Every way a paged read can be short or malformed, as a list of problems;
    [] means the read is complete and well-formed. Each page is
    {"offset", "n", "sha256", "uids", "next"} in the order read."""
    problems = []
    if not pages:
        return ["no page was read"]
    if pages[-1].get("next"):
        problems.append(f"the last page read still points to a next page — the read stopped early "
                        f"(page limit {max_pages}) and the list is not all here")
    rows = sum(p["n"] for p in pages)
    if total is None:
        problems.append("the API reported no total count to check the read against")
    elif rows != total:
        problems.append(f"{rows:,} listings read against a total of {total:,} the API reports")
    shas = [p["sha256"] for p in pages]
    if len(set(shas)) != len(shas):
        problems.append("a page came back byte-identical to an earlier page of the same read")
    for p in pages:
        if p["n"] == 0 and (p is not pages[-1] or p.get("next")):
            problems.append(f"an empty page at offset {p['offset']:,} in the middle of the list")
    off = 0
    for p in pages:
        if p["offset"] != off:
            problems.append(f"the page at offset {p['offset']:,} does not follow the {off:,} listings before it")
        off += p["n"]
    uids = [u for p in pages for u in p["uids"]]
    if any(u is None for u in uids):
        problems.append("a listing carries no id")
    dup = len(uids) - len(set(uids))
    if dup:
        problems.append(f"{dup} listing id(s) appear on more than one page — the list moved while it was read")
    return problems


def _page_meta(offset: int, results: list, snap: dict, doc: dict) -> dict:
    return {"offset": offset, "n": len(results), "sha256": snap["sha256"], "path": snap["path"],
            "bytes": snap.get("bytes"), "reused": bool(snap.get("reused")), "next": bool(doc.get("next")),
            "uids": [r.get("uid") for r in results]}


def write_manifest(meta: dict, directory: str | None = None) -> str:
    """The read, as a file beside its pages: what was fetched, when, whether it
    is complete, and why not. Written for complete and incomplete reads alike,
    so a failure is on disk and not only in a log."""
    d = directory or C.raw_dir(RAW_KEY)
    os.makedirs(d, exist_ok=True)
    stamp = meta["retrieved_at"].replace(":", "").replace("-", "")[:15]
    path = C._unique(os.path.join(d, f"manifest.{stamp}.json"))
    slim = dict(meta, pages=[{k: v for k, v in p.items() if k != "uids"} for p in meta["pages"]])
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(slim, fh, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)
    return path


def fetch_statewide(*, from_file: str | None = None, from_manifest: str | None = None,
                    max_pages: int = MAX_PAGES, fetch=None) -> dict:
    """Every page of the list, each retained as its own immutable snapshot
    under cad_local/raw/tax_delinquency/lgbs/<date>/, VERIFIED complete
    (verify_pages) and described by a manifest beside the pages. Returns a
    record with the rows, the pages, one digest over the pages' checksums,
    and `ok`/`complete` — a read with problems is ok=False and nothing
    downstream runs on it.

    `from_manifest` replays a snapshot already on disk: the rows come from the
    manifest's pages, `retrieved_at` and `source_date` are the ORIGINAL read's
    (the evidence was observed then, not now), `replayed_at` is now, and
    `fresh` is False so the caller withdraws nothing. `from_file` reads a
    saved response (a flat list, or a {"results": [...]} page) the same way,
    dated by the file's own modification time. `fetch` is the page fetcher,
    C.fetch by default — a test hands in its own."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if from_manifest:
        with open(from_manifest, encoding="utf-8") as fh:
            man = json.load(fh)
        rows = []
        for pg in man.get("pages") or []:
            with open(pg["path"], encoding="utf-8") as fh:
                doc = json.load(fh)
            rows.extend(doc.get("results") or [])
        complete = bool(man.get("complete"))
        return {"ok": complete, "complete": complete, "fresh": False, "rows": rows,
                "pages": [pg["path"] for pg in man.get("pages") or []], "sha256": man.get("sha256"),
                "retrieved_at": man.get("retrieved_at"), "source_date": man.get("source_date"),
                "replayed_at": now, "source_url": man.get("source_url"), "count": man.get("count"),
                "manifest": from_manifest, "problems": man.get("problems") or ([] if complete else ["the manifest is not complete"]),
                "error": None if complete else "the manifest describes an incomplete read; nothing is published from it"}
    if from_file:
        with open(from_file, encoding="utf-8") as fh:
            doc = json.load(fh)
        rows = doc if isinstance(doc, list) else list(doc.get("results") or [])
        with open(from_file, "rb") as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        observed = datetime.fromtimestamp(os.path.getmtime(from_file), timezone.utc)
        return {"ok": True, "complete": None, "fresh": False, "rows": rows, "pages": [from_file], "sha256": sha,
                "retrieved_at": observed.isoformat(timespec="seconds"), "source_date": observed.date().isoformat(),
                "replayed_at": now, "source_url": from_file, "count": len(rows), "from_file": True, "problems": []}
    fetch = fetch or C.fetch
    rows, pages, offset, total, error = [], [], 0, None, None
    for _ in range(max_pages):
        url = f"{API}?area=TX&limit={PAGE}&offset={offset}"
        snap = fetch(url, RAW_KEY, filename=f"property_sales_TX_{offset:06d}.json", expect="text")
        if not snap.get("ok"):
            error = f"page at offset {offset:,}: {snap.get('error')}"
            break
        try:
            with open(snap["path"], encoding="utf-8") as fh:
                doc = json.load(fh)
        except ValueError as e:
            error = f"page at offset {offset:,} is not JSON: {e}"
            break
        results = doc.get("results") if isinstance(doc, dict) else None
        if not isinstance(results, list):
            error = f"page at offset {offset:,} carries no results envelope"
            break
        pages.append(_page_meta(offset, results, snap, doc))
        if doc.get("count") is not None:
            total = doc.get("count")
        rows.extend(results)
        offset += len(results)
        if not doc.get("next") or not results:
            break
    problems = ([error] if error else []) + verify_pages(pages, total, max_pages=max_pages)
    complete = not problems
    digest = hashlib.sha256("\n".join(p["sha256"] for p in pages).encode()).hexdigest() if pages else None
    meta = {"source_url": f"{API}?area=TX", "retrieved_at": now, "source_date": now[:10], "count": total,
            "rows": len(rows), "unique_ids": len({u for p in pages for u in p["uids"]}), "pages": pages,
            "sha256": digest, "complete": complete, "problems": problems, "parser": PARSER}
    manifest = write_manifest(meta)
    out = {"ok": complete, "complete": complete, "fresh": True, "rows": rows, "pages": [p["path"] for p in pages],
           "sha256": digest, "retrieved_at": now, "source_date": now[:10], "source_url": meta["source_url"],
           "count": total, "bytes": sum(p.get("bytes") or 0 for p in pages), "manifest": manifest, "problems": problems,
           "path": os.path.dirname(pages[0]["path"]) if pages else None}
    if not complete:
        out["error"] = "incomplete or malformed read: " + "; ".join(problems)
    return out


# ------------------------------------------------------------------- records

def county_lookup(registry: dict) -> dict:
    """'HARDIN COUNTY' -> 'Hardin'; 'DE WITT COUNTY' -> 'DeWitt'. Built once."""
    by = {}
    for n in registry:
        by[n.upper()] = n
        by[n.upper().replace(" ", "")] = n
    return by


def canon_county(name: str, lookup: dict) -> str | None:
    s = (name or "").upper().strip()
    if s.endswith(" COUNTY"):
        s = s[: -len(" COUNTY")].strip()
    return lookup.get(s) or lookup.get(s.replace(" ", ""))


def split_by_county(rows: list, registry: dict) -> tuple[dict, list]:
    """Texas rows grouped by registry county name; rows this cannot place are
    returned separately and counted, never guessed."""
    lookup = county_lookup(registry)
    by, unplaced = {}, []
    for r in rows:
        if str(r.get("state") or "").upper() != "TX":
            continue
        c = canon_county(str(r.get("county") or ""), lookup)
        if c is None:
            unplaced.append(r)
            continue
        by.setdefault(c, []).append(r)
    return by, unplaced


def stage_text(row: dict) -> str:
    kind = KINDS[str(row.get("sale_type") or "").upper()]
    stage = kind["stage"]
    when = str(row.get("sale_date_only") or row.get("sale_date") or "")[:10]
    if kind["sale"] and when:
        online = "online " if "online" in str(row.get("status") or "").lower() else ""
        stage = (f"scheduled for {online}tax sale on {when}" if row.get("sale_type") == "SALE"
                 else f"struck off at an earlier tax sale; scheduled for {online}resale on {when}")
    return stage


def records_for(county: str, fips: str, rows: list, source: dict) -> tuple[list, list, Counter, dict]:
    """DelinquentRecords for one county's live listings. Returns (records,
    rejects, excluded-by-reason, points-by-record-id). A listing whose status
    is Cancelled or Sold is excluded, not rejected: the source characterised
    it, and it is simply not a live listing."""
    records, rejects, excluded, points = [], [], Counter(), {}
    for row in rows:
        status = str(row.get("status") or "").strip()
        kind = str(row.get("sale_type") or "").strip().upper()
        if status in NOT_LIVE:
            excluded[f"status:{status}"] += 1
            continue
        if kind not in KINDS:
            excluded[f"sale_type:{kind or 'blank'}"] += 1
            continue
        if status not in LIVE_STATUSES:
            excluded[f"status:{status or 'blank'}"] += 1
            continue
        acct = str(row.get("account_nbr") or "").strip()
        if not acct:
            rejects.append({"reason": "no account number on the listing", "uid": row.get("uid")})
            continue
        k = KINDS[kind]
        rid = f"uid:{row.get('uid')}"
        rec = S.DelinquentRecord(
            county=county, county_fips=fips,
            source_account_number=acct,
            normalized_account_number=N.normalize_account(acct, county),
            tax_year=None, taxing_unit_name=None, taxing_unit_type="unknown",
            delinquent_status=k["status"],
            tax_suit_status=True, tax_suit_evidence=S.SUIT_CONFIRMED,
            foreclosure_status=k["foreclosure"], tax_sale_status=k["sale"],
            tax_sale_stage=stage_text(row),
            source_name=SOURCE_NAME, source_url=source.get("source_url"),
            source_file=source.get("path"), source_record_id=rid,
            source_date=source.get("source_date"), retrieved_at=source.get("retrieved_at"),
            parser=PARSER, source_confidence=S.CONF_MEDIUM,
            raw_record_reference=f"{source.get('path') or ''}#{rid}")
        records.append(rec)
        g = row.get("geometry") or {}
        try:
            lon, lat = (g.get("coordinates") or [None, None])[:2]
            if lat is not None and lon is not None and (abs(float(lat)) > 0.001 or abs(float(lon)) > 0.001):
                points[rid] = (float(lat), float(lon))
        except (TypeError, ValueError):
            pass
    return records, rejects, excluded, points


LINEBARGER = Provider(key=RAW_KEY, kind=KIND, name=PROVIDER, site="taxsales.lgbs.com", source_name=SOURCE_NAME,
                      parser=PARSER, ledger_key=LEDGER_KEY, max_age_days=MAX_AGE_DAYS, records_for=records_for)


# ---------------------------------------------------------------- geometry

def identifier_basis(county: str, cfg: dict, crosswalk, kind: str | None = None) -> tuple[str, str]:
    """What says the listing's account number names an ACRE parcel at all.
    In order of strength: a rule measured for this provider's sheet in the
    registry (sale_list.pbfcm_account_form for the PBFCM sheets, which each
    office writes differently; sale_list.mvba_account_form otherwise); the
    county's crosswalk; a measured account rule in normalize.py; the
    registry's research statement of the collector's account; and, failing
    all of those, verbatim equality of the two strings — a basis the listings
    themselves must establish (MIN_CORROBORATED_DEFAULT_BASIS)."""
    if kind == "pbfcm":
        pform = ((cfg or {}).get("sale_list") or {}).get("pbfcm_account_form") or {}
        if pform.get("regex") and pform.get("measured"):
            return "rule", (f"a measured rule in the registry (sale_list.pbfcm_account_form, {pform.get('form', 'rule')}): "
                            f"{pform['measured']}"
                            + (f"; a crosswalk of {len(crosswalk):,} keys answers the rest" if crosswalk else ""))
    form = ((cfg or {}).get("sale_list") or {}).get("mvba_account_form") or {}
    if form.get("prop_id_then_digits"):
        return "rule", (f"a measured rule in the registry (sale_list.mvba_account_form): the sheet's account is the district "
                        f"prop_id followed by {form['prop_id_then_digits']} digits"
                        + (f" — {form['measured']}" if form.get("measured") else "")
                        + (f"; a crosswalk of {len(crosswalk):,} keys answers the rest" if crosswalk else ""))
    if crosswalk:
        how = f": {crosswalk.method}" if getattr(crosswalk, "method", None) else ""
        return "crosswalk", (f"a crosswalk from the collector's account to the parcel ({crosswalk.confidence}, "
                             f"{len(crosswalk):,} keys{how}) — data/tax_delinquency/crosswalks or cad_local/crosswalks")
    rule = N.COUNTY_ACCOUNT_RULES.get(county)
    if rule:
        how = ", ".join(k for k in ("strip_separators", "upper") if rule.get(k)) + (f", zero_pad {rule['zero_pad']}" if rule.get("zero_pad") else "")
        return "rule", f"a measured account rule in normalize.py ({how}), written from a count against this county's index"
    said = str((cfg or {}).get("account_identifier") or "").strip()
    if said and not said.lower().startswith("not established"):
        return "registry", f"the registry's research statement of the collector's account: {said[:200]}"
    return "default", ("verbatim equality of the listing's account and ACRE's apn — no county rule, crosswalk or registry "
                       "statement; the namespace is established only by the listings corroborated here")


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6_371_000.0 * math.asin(math.sqrt(a))


def centroids(county: str, apns: list, index_dir: str = M.INDEX_DIR) -> dict:
    """{apn: (lat, lon)} for the parcels named, from the county's index."""
    if not apns:
        return {}
    path = os.path.join(index_dir, f"{county}.parquet")
    if not os.path.exists(path):
        return {}
    import duckdb
    con = duckdb.connect()
    cols = {r[0] for r in con.execute("select name from parquet_schema(?)", [path]).fetchall()}
    if "location.lat" not in cols or "location.lon" not in cols:
        return {}
    rows = con.execute('select apn, "location.lat", "location.lon" from read_parquet(?) '
                       'where apn in (select unnest(?::varchar[])) and "location.lat" is not null',
                       [path, list(apns)]).fetchall()
    return {a: (float(la), float(lo)) for a, la, lo in rows}


def geo_check(records: list, points: dict, cent: dict, report: dict, *, tolerance_m: float = GEO_TOLERANCE_M) -> dict:
    """PROXIMITY CORROBORATION. Detach every attached record whose listing
    point lies more than `tolerance_m` from the matched parcel's centroid,
    and rewrite the match report to say so. Returns the geo block for the QA
    record: `agrees` is the count corroborated (within tolerance), never a
    claim that the point sits on the parcel. This only ever removes a match;
    the match itself was made on the identifier."""
    agrees = conflicts = unverifiable = 0
    for r in records:
        if not r.parcel_id:
            continue
        pt, ce = points.get(r.source_record_id), cent.get(r.parcel_id)
        if pt is None or ce is None:
            unverifiable += 1
            continue
        if haversine_m(pt[0], pt[1], ce[0], ce[1]) <= tolerance_m:
            agrees += 1
            continue
        conflicts += 1
        report["by_confidence"][r.match_confidence] = report["by_confidence"].get(r.match_confidence, 1) - 1
        report["by_confidence"][S.MATCH_UNMATCHED] = report["by_confidence"].get(S.MATCH_UNMATCHED, 0) + 1
        r.match_method = f"{r.match_method}:geo_conflict"
        r.match_confidence, r.parcel_id = S.MATCH_UNMATCHED, None
    if conflicts:
        report["attached"] -= conflicts
        report["unmatched"] += conflicts
        report["match_rate"] = round(report["attached"] / report["records"], 4) if report["records"] else 0.0
    verifiable = agrees + conflicts
    return {"tolerance_m": tolerance_m, "agrees": agrees, "conflicts": conflicts, "unverifiable": unverifiable,
            "agreement": round(agrees / verifiable, 4) if verifiable else None,
            "means": (f"proximity corroboration: `agrees` counts matched listings whose geocoded point lies within "
                      f"{int(tolerance_m):,} m of the matched parcel's centroid; it corroborates a match made on the "
                      f"identifier and never makes one, and it does not place the point on the parcel")}


# ------------------------------------------------------------------ one county

def run_county(county: str, cfg: dict, rows: list, source: dict, *, dry: bool = False,
               index_dir: str = M.INDEX_DIR, cad_dir: str = AG.CAD, reports_dir: str = AG.REPORTS,
               ledger: bool = True, provider: Provider = LINEBARGER) -> dict:
    """One county's listings through records, matching, the geometry check,
    the gate, and — only if it passes — the sales artifact and QA report.
    `provider` says whose list this is and under which artifact kind the
    result is written; the gate is the same for every provider."""
    fips = str(cfg["county_fips"])
    ing = cfg.get("ingestion") or {}
    kind, tag = provider.kind, provider.tag
    records, rejects, excluded, points = provider.records_for(county, fips, rows, dict(source, registry_cfg=cfg))
    records, dupes = M.dedupe(records)
    keys = M.ParcelKeys.from_index(county, index_dir)
    crosswalk = M.load_crosswalk(county)
    basis, basis_text = identifier_basis(county, cfg, crosswalk, kind=provider.kind)
    records, not_real = M.split_by_master(records, crosswalk, county)
    report = M.match_records(records, keys, crosswalk=crosswalk, crosswalk_only=bool(ing.get("crosswalk_only")))
    report["duplicates"] = dupes
    report["excluded_not_real_by_master"] = len(not_real)
    cent = centroids(county, sorted({r.parcel_id for r in records if r.parcel_id}), index_dir)
    geo = geo_check(records, points, cent, report)

    log(county, f"{len(rows):,} listings, {len(records):,} live records, {len(rejects)} rejected, "
                f"{sum(excluded.values())} not live, {len(not_real)} not real property; "
                f"{report['attached']:,} attached ({report['match_rate']:.1%}) on {basis}; proximity: {geo['agrees']} within "
                f"{int(GEO_TOLERANCE_M):,} m, {geo['conflicts']} beyond, {geo['unverifiable']} without a point", tag)
    qa = V.check_run(county, records, rejects, report, previous=AG.previous_qa(fips, reports_dir, kind),
                     source=source, max_age_days=provider.max_age_days, require_year=False, require_money=False,
                     kind="sale_list", min_match_rate=None)
    qa.update({"partial_signal": True, "provider": provider.name, "provider_key": provider.key, "geo": geo,
               "identifier_basis": basis, "identifier_basis_text": basis_text,
               "snapshot": {"retrieved_at": source.get("retrieved_at"), "replayed_at": source.get("replayed_at"),
                            "manifest": os.path.relpath(source["manifest"], ROOT) if source.get("manifest") else None},
               "listings": len(rows), "live_listings": len(records) + len(not_real),
               "excluded": dict(excluded), "excluded_not_real_by_master": len(not_real),
               "by_sale_type": dict(Counter(str(r.get("sale_type") or "").upper() for r in rows)),
               "by_status": dict(Counter(str(r.get("status") or "") for r in rows)),
               "parcels_named": len({r.parcel_id for r in records if r.parcel_id}),
               "means": "a tax-sale list names properties in the foreclosure process; a parcel absent from it is "
                        "not thereby current, and this county's count is kept apart from the seven"})
    # THE IDENTIFIER GATE. The match is made on the identifier basis; the
    # proximity corroboration and the minimums decide whether the basis holds
    # for this county; where no point can be checked, the roll's floor and a
    # minimum count stand in.
    if records:
        verified, mr = geo["agrees"], report["match_rate"]
        if keys.parcel_count == 0:
            # No index means nothing could attach; that is not a finding
            # about the identifier, and saying so keeps a measured rule from
            # reading as a wrong one until build_index reaches the county.
            qa["findings"].append({"severity": "FAIL", "message":
                f"this county has no parcel index yet (platform/bulk/build_index.py --county {county}), so none of the "
                f"{len(records)} live listings could attach; the identifier is not measured here; nothing is published"})
        elif report["attached"] == 0:
            qa["findings"].append({"severity": "FAIL", "message":
                f"none of the {len(records)} live listings matched a parcel — the account identifier does not line up with "
                f"this county's apn (or the crosswalk does not reach it); nothing is published"})
        elif geo["agreement"] is not None and geo["agreement"] < MIN_GEO_AGREEMENT:
            qa["findings"].append({"severity": "FAIL", "message":
                f"only {geo['agreement']:.0%} of the attached listings are corroborated by proximity (point within "
                f"{int(GEO_TOLERANCE_M):,} m of the matched parcel's centroid) — the account identifier is not this "
                f"county's apn; nothing is published"})
        elif basis == "default" and verified < MIN_CORROBORATED_DEFAULT_BASIS:
            qa["findings"].append({"severity": "FAIL", "message":
                f"this county has no account rule, crosswalk or registry statement of its identifier, and {verified} "
                f"proximity-corroborated match(es) are too few to establish that the collector's account is the apn "
                f"(the floor is {MIN_CORROBORATED_DEFAULT_BASIS}); nothing is published"})
        elif geo["agreement"] is None and mr < V.MIN_MATCH_RATE:
            qa["findings"].append({"severity": "FAIL", "message":
                f"only {mr:.1%} of records matched a parcel and no listing carries a point to check the matches against — "
                f"the identifier is not established; nothing is published"})
        elif geo["agreement"] is None and report["attached"] < MIN_ATTACHED_UNVERIFIED:
            qa["findings"].append({"severity": "FAIL", "message":
                f"{report['attached']} listing(s) attached and none carries a point that can be checked against the parcel — "
                f"too few to tell a coincidence of digits from an identifier; nothing is published"})
        elif mr < V.MIN_MATCH_RATE and verified < MIN_CORROBORATED_FOR_FLOOR_WAIVER:
            qa["findings"].append({"severity": "FAIL", "message":
                f"only {mr:.1%} of records matched a parcel, and {verified} proximity-corroborated match(es) are too few to "
                f"read the low rate as ACRE's coverage rather than a wrong identifier (the floor is "
                f"{MIN_CORROBORATED_FOR_FLOOR_WAIVER}); nothing is published"})
        elif mr < V.MIN_MATCH_RATE:
            qa["findings"].append({"severity": "WARN", "message":
                f"only {mr:.1%} of records matched a parcel; {verified} of the matches are corroborated by proximity, so the "
                f"low rate is read as coverage — the {report['unmatched']} unmatched listings are accounts the ACRE index "
                f"does not carry — and nothing is inferred about them"})
        if geo["conflicts"]:
            qa["findings"].append({"severity": "WARN", "message":
                f"{geo['conflicts']} listing(s) matched an account whose parcel centroid lies more than {int(GEO_TOLERANCE_M):,} m "
                f"from the listing's geocoded point and were detached as probable coincidences"})
    qa["publishable"] = not any(f["severity"] == "FAIL" for f in qa["findings"])
    # A failure on the identifier itself — nothing matched, proximity refuted
    # the matches, or the basis is not established — is a finding about the
    # county, not about this read; an artifact written under a weaker rule
    # must not stand on it (run_all withdraws it on a fresh, complete read).
    basis_failed = any(f["severity"] == "FAIL" and ("identifier" in f["message"] or "nothing is published" in f["message"])
                       for f in qa["findings"])
    for line in V.format_findings(qa).splitlines():
        log(county, line, tag)

    summary = {"county": county, "fips": fips, "listings": len(rows), "records": len(records), "rejected": len(rejects),
               "attached": report["attached"], "unmatched": report["unmatched"], "match_rate": report["match_rate"],
               "parcels": qa["parcels_named"], "geo": geo, "publishable": qa["publishable"], "excluded": dict(excluded),
               "identifier_basis": basis, "basis_failed": basis_failed, "provider": provider.key}
    if not qa["publishable"]:
        log(county, f"NOT PUBLISHED — no {kind} artifact written for this county", tag)
        if not dry:
            AG.write_qa(fips, qa, reports_dir=reports_dir, kind=kind)
            if ledger:
                C.record_run(f"{county}:{kind}", {"ok": False, "error": "qa failed",
                                                  "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        return summary
    payload = AG.build(county, fips, records, meta={"kind": kind, "partial_signal": True, "provider": provider.name,
                                                    "provider_key": provider.key, "site": provider.site,
                                                    "source_name": provider.source_name, "source_url": source.get("source_url"),
                                                    "source_date": source.get("source_date"),
                                                    "retrieved_at": source.get("retrieved_at"), "replayed_at": source.get("replayed_at"),
                                                    "manifest": source.get("manifest"), "sha256": source.get("sha256"),
                                                    "identifier_basis": basis})
    if dry:
        log(county, f"DRY RUN — would write {payload['_meta']['parcels']:,} parcel summaries", tag)
        return summary
    p, _r = AG.write(county, payload, records, cad_dir=cad_dir, kind=kind)
    AG.write_qa(fips, qa, reports_dir=reports_dir, kind=kind)
    if ledger:
        C.record_run(f"{county}:{kind}", {"ok": True, "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                          "source_url": source.get("source_url"), "source_date": source.get("source_date"),
                                          "sha256": source.get("sha256"), "parser": provider.parser, "path": source.get("path"),
                                          "records_ingested": len(records), "records_rejected": len(rejects),
                                          "records_matched": report["attached"], "records_unmatched": report["unmatched"]})
    log(county, f"wrote {payload['_meta']['parcels']:,} parcel summaries -> {os.path.relpath(p, ROOT)}", tag)
    summary["path"] = p
    return summary


def withdraw(county: str, cfg: dict, source: dict, *, dry: bool = False, cad_dir: str = AG.CAD,
             reports_dir: str = AG.REPORTS, ledger: bool = True,
             reason: str = "the list names no property in this county now", provider: Provider = LINEBARGER) -> dict:
    """A county with a sales artifact that a FRESH, COMPLETE read of the list
    no longer supports — the list no longer names it, or the county's
    identifier basis failed the gate: the artifact is rewritten EMPTY, so the
    stamping pass clears the stage from its parcels, and the QA report says
    why. Leaving the old artifact would keep telling a buyer a sale is
    scheduled after the list stopped saying so. Never called on a replay or an
    unverified read (run_all's may_withdraw)."""
    fips = str(cfg["county_fips"])
    kind = provider.kind
    prev = AG.previous_qa(fips, reports_dir, kind) or {}
    qa = {"kind": "sale_list", "county": county, "county_fips": fips, "checked_at": date.today().isoformat(),
          "source_url": source.get("source_url"), "source_date": source.get("source_date"), "sha256": source.get("sha256"),
          "parser": provider.parser, "partial_signal": True, "provider": provider.name, "provider_key": provider.key,
          "listings": 0, "live_listings": 0,
          "source_record_count": 0, "parsed_record_count": 0, "invalid_record_count": 0, "attached": 0, "unmatched": 0,
          "match_rate": None, "parcels_named": 0, "publishable": True,
          "withdrawn_because": reason,
          "findings": [{"severity": "WARN", "message":
                        f"{reason}; the previous run's {prev.get('parcels_named') or 0} "
                        f"parcel(s) are withdrawn and the artifact is empty"}]}
    if not dry:
        AG.write(county, {"_meta": {"kind": kind, "partial_signal": True, "provider": provider.name, "provider_key": provider.key,
                                    "site": provider.site, "county": county,
                                    "county_fips": fips, "parcels": 0, "records": 0, "withdrawn": True, "withdrawn_because": reason,
                                    "source_url": source.get("source_url"), "source_date": source.get("source_date"),
                                    "retrieved_at": source.get("retrieved_at"), "manifest": source.get("manifest"),
                                    "built": date.today().isoformat()},
                          "parcels": {}}, [], cad_dir=cad_dir, kind=kind)
        AG.write_qa(fips, qa, reports_dir=reports_dir, kind=kind)
        if ledger:
            C.record_run(f"{county}:{kind}", {"ok": True, "retrieved_at": source.get("retrieved_at"), "records_ingested": 0,
                                              "records_matched": 0, "records_unmatched": 0, "source_date": source.get("source_date")})
    log(county, f"withdrawn — {reason}; artifact emptied, previous stamps will clear", provider.tag)
    return {"county": county, "fips": fips, "listings": 0, "records": 0, "attached": 0, "parcels": 0,
            "publishable": True, "withdrawn": True, "withdrawn_because": reason}


# ------------------------------------------------------------- the whole list

def run_all(counties: list | None = None, *, dry: bool = False, from_file: str | None = None,
            from_manifest: str | None = None, registry: dict | None = None, index_dir: str = M.INDEX_DIR,
            cad_dir: str = AG.CAD, reports_dir: str = AG.REPORTS, ledger: bool = True, fetch=None) -> dict:
    registry = registry or R.load()
    snap = fetch_statewide(from_file=from_file, from_manifest=from_manifest, fetch=fetch)
    if not snap.get("ok"):
        print(f"[sales] FETCH NOT ACCEPTED: {snap.get('error')} — no county touched, nothing withdrawn, no date refreshed"
              + (f"; manifest {os.path.relpath(snap['manifest'], ROOT)}" if snap.get("manifest") else ""), flush=True)
        if ledger and not dry and snap.get("fresh"):
            C.record_run(LEDGER_KEY, {"ok": False, "error": snap.get("error"), "retrieved_at": snap.get("retrieved_at")})
        return {"ok": False, "error": snap.get("error"), "problems": snap.get("problems"), "manifest": snap.get("manifest")}
    # The evidence date is the day the list was READ, which for a replay is
    # the original read, never today.
    source = {"source_name": SOURCE_NAME, "source_url": snap["source_url"], "source_date": snap["source_date"],
              "retrieved_at": snap["retrieved_at"], "replayed_at": snap.get("replayed_at"), "manifest": snap.get("manifest"),
              "sha256": snap["sha256"], "path": snap.get("path"), "parser": PARSER}
    by, unplaced = split_by_county(snap["rows"], registry)
    tx = sum(len(v) for v in by.values())
    print(f"[sales] {len(snap['rows']):,} listings {'replayed from ' + str(snap.get('manifest') or snap.get('source_url')) + ' (read ' + str(snap['source_date']) + ')' if not snap.get('fresh') else 'fetched'}, "
          f"{tx:,} in Texas across {len(by)} counties, {len(unplaced)} not placed in a county, "
          f"{len(snap['rows']) - tx - len(unplaced):,} outside Texas", flush=True)
    if ledger and not dry and snap.get("fresh"):
        C.record_run(LEDGER_KEY, {"ok": True, "retrieved_at": snap["retrieved_at"], "source_url": snap["source_url"],
                                  "source_date": snap["source_date"], "sha256": snap["sha256"], "bytes": snap.get("bytes"),
                                  "path": snap.get("path"), "parser": PARSER, "records_ingested": tx})
    # A county drops off the list only on a FRESH, COMPLETE read. A replay or
    # a partial read can never withdraw a signal.
    may_withdraw = bool(snap.get("fresh")) and snap.get("complete") is True
    wanted = set(counties) if counties else None
    out = {"ok": True, "retrieved_at": snap["retrieved_at"], "listings": len(snap["rows"]), "texas": tx,
           "counties": {}, "unplaced": len(unplaced)}
    names = sorted(by) if wanted is None else sorted(n for n in wanted)
    for name in names:
        cfg = registry.get(name)
        if not cfg:
            print(f"[sales] {name}: not in the registry", flush=True)
            continue
        rows = by.get(name) or []
        if not rows:
            if not os.path.exists(AG.parcel_file(name, cad_dir, KIND)):
                log(name, "the list names no property here and no artifact exists — nothing to do")
            elif may_withdraw:
                out["counties"][name] = withdraw(name, cfg, source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger)
            else:
                log(name, "the list names no property here, but this is a replay or an unverified read — the artifact stands")
            continue
        res = run_county(name, cfg, rows, source, dry=dry, index_dir=index_dir,
                         cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger, provider=LINEBARGER)
        out["counties"][name] = res
        # An artifact written under an earlier rule, now failing on the
        # identifier itself: withdrawn, on a fresh complete read only.
        art = AG.parcel_file(name, cad_dir, KIND)
        if res.get("basis_failed") and may_withdraw and not dry and os.path.exists(art):
            with open(art, encoding="utf-8") as fh:
                already = bool(((json.load(fh) or {}).get("_meta") or {}).get("withdrawn"))
            if not already:
                w = withdraw(name, cfg, source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger,
                             reason="the county's identifier basis failed the gate on this read")
                res["withdrawn"], res["withdrawn_because"] = True, w["withdrawn_because"]
    # Counties that had an artifact and are not on the list at all any more —
    # only ever on a fresh, complete read of the whole list.
    if wanted is None and may_withdraw:
        for name in sorted(registry):
            if name not in by and os.path.exists(AG.parcel_file(name, cad_dir, KIND)):
                doc = json.load(open(AG.parcel_file(name, cad_dir, KIND), encoding="utf-8"))
                if (doc.get("_meta") or {}).get("withdrawn"):
                    continue
                out["counties"][name] = withdraw(name, registry[name], source, dry=dry, cad_dir=cad_dir,
                                                 reports_dir=reports_dir, ledger=ledger)
    pub = [n for n, s in out["counties"].items() if s.get("publishable") and not s.get("withdrawn")]
    out["published"] = len(pub)
    out["fresh"], out["complete"], out["manifest"], out["source_date"] = snap.get("fresh"), snap.get("complete"), snap.get("manifest"), snap["source_date"]
    out["parcels"] = sum(s.get("parcels", 0) for s in out["counties"].values() if s.get("publishable") and not s.get("withdrawn"))
    print(f"[sales] {len(pub)} counties published, {len(out['counties']) - len(pub)} not, "
          f"{out['parcels']:,} parcels named" + (" (DRY RUN)" if dry else ""), flush=True)
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county", action="append", help="one county (repeatable); default every county the list names")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from-file", help="a saved response instead of the network (dated by the file's mtime; never withdraws)")
    ap.add_argument("--from-manifest", help="replay a snapshot from its manifest, keeping the original read's date; never withdraws")
    a = ap.parse_args(argv)
    res = run_all(a.county, dry=a.dry_run, from_file=a.from_file, from_manifest=a.from_manifest)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

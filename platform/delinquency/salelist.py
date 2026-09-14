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
the strongest label this layer prints, so every county goes through the gate a
roll goes through — the match-rate floor — AND a check a roll cannot offer:
each listing carries a point, and a match whose point lies more than
GEO_TOLERANCE_M from the matched parcel's centroid is detached as a
coincidence. A county whose attached listings mostly fail that check is not
published at all, because its identifier is not the apn; a county with too few
verifiable points to tell coincidence from identity is not published either.

The site's own Terms of Use say its "street addresses and geocoding
information, in particular, are not reliable". That is why the point is used
only to CHECK a match made on the account number and never to make one: a
wrong point detaches a true match (a miss, which is the safe direction) and
can never attach a false one. The first statewide read had 99% of matched
points within 2 km of their parcel.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, sys
from collections import Counter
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
MAX_PAGES = 200                   # a runaway pager stops here: 200,000 listings is not a plausible Texas
MAX_AGE_DAYS = 45                 # the list turns over on the first-Tuesday sale cycle; older than this is stale
# A listing's point against the matched parcel's centroid. A section is 1.6 km
# on a side, so its centroid is within ~1.2 km of any point on it; 2 km leaves
# room for a geocoder that lands on the road rather than the tract, and still
# catches a coincidental account in another part of the county.
GEO_TOLERANCE_M = 2000.0
# Below this share of agreeing points among the verifiable attached listings,
# the county's identifier is not its apn and nothing is published.
MIN_GEO_AGREEMENT = 0.80
# A county with no verifiable point at all publishes only if this many
# listings attached: at a ~2% coincidence rate (Bell's measured 144 of 8,307)
# the chance that three or more of five attach by accident is under 0.01%.
MIN_ATTACHED_UNVERIFIED = 5
# With at least this many attached listings checked against their points and
# agreeing, the identifier is established by the points themselves, and the
# roll's match-rate floor becomes a warning about ACRE's coverage rather than
# a verdict on the identifier: Harris attaches 184 of 386 listings and every
# one of the 184 but two sits on its parcel — the other 200 are accounts the
# ACRE index does not carry, not accidents.
MIN_GEO_VERIFIED_FOR_IDENTITY = 20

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


def log(county: str, msg: str) -> None:
    print(f"[sales] {county:<14} {msg}", flush=True)


# --------------------------------------------------------------------- fetch

def fetch_statewide(*, from_file: str | None = None) -> dict:
    """Every page of the list, each retained as its own immutable snapshot
    under cad_local/raw/tax_delinquency/lgbs/<date>/. Returns a record with
    the rows, the page paths, and one digest over the pages' checksums so a
    later run can tell an unchanged list from a republished one.

    `from_file` reads a saved response (a list, or a {"results": [...]} page)
    instead of the network — for a dry run over a snapshot already on disk."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if from_file:
        with open(from_file, encoding="utf-8") as fh:
            doc = json.load(fh)
        rows = doc if isinstance(doc, list) else list(doc.get("results") or [])
        with open(from_file, "rb") as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        return {"ok": True, "rows": rows, "pages": [from_file], "sha256": sha, "retrieved_at": now,
                "source_url": from_file, "count": len(rows), "from_file": True}
    rows, pages, shas, offset, total = [], [], [], 0, None
    for _ in range(MAX_PAGES):
        url = f"{API}?area=TX&limit={PAGE}&offset={offset}"
        snap = C.fetch(url, RAW_KEY, filename=f"property_sales_TX_{offset:06d}.json", expect="text")
        if not snap.get("ok"):
            return {"ok": False, "error": snap.get("error"), "retrieved_at": now, "source_url": url,
                    "rows": rows, "pages": pages, "http_status": snap.get("http_status")}
        try:
            with open(snap["path"], encoding="utf-8") as fh:
                doc = json.load(fh)
        except ValueError as e:
            return {"ok": False, "error": f"page at offset {offset} is not JSON: {e}", "retrieved_at": now,
                    "source_url": url, "rows": rows, "pages": pages}
        results = doc.get("results") if isinstance(doc, dict) else None
        if results is None:
            return {"ok": False, "error": f"page at offset {offset} carries no results envelope", "retrieved_at": now,
                    "source_url": url, "rows": rows, "pages": pages}
        pages.append(snap["path"]); shas.append(snap["sha256"])
        total = doc.get("count", total)
        rows.extend(results)
        offset += len(results)
        if not doc.get("next") or not results:
            break
    digest = hashlib.sha256("\n".join(shas).encode()).hexdigest()
    return {"ok": True, "rows": rows, "pages": pages, "sha256": digest, "retrieved_at": now,
            "source_url": f"{API}?area=TX", "count": total, "bytes": sum(os.path.getsize(p) for p in pages),
            "path": os.path.dirname(pages[0]) if pages else None}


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


# ---------------------------------------------------------------- geometry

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
    """Detach every attached record whose listing point lies more than
    `tolerance_m` from the matched parcel's centroid, and rewrite the match
    report to say so. Returns the geo block for the QA record."""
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
            "agreement": round(agrees / verifiable, 4) if verifiable else None}


# ------------------------------------------------------------------ one county

def run_county(county: str, cfg: dict, rows: list, source: dict, *, dry: bool = False,
               index_dir: str = M.INDEX_DIR, cad_dir: str = AG.CAD, reports_dir: str = AG.REPORTS,
               ledger: bool = True) -> dict:
    """One county's listings through records, matching, the geometry check,
    the gate, and — only if it passes — the sales artifact and QA report."""
    fips = str(cfg["county_fips"])
    ing = cfg.get("ingestion") or {}
    records, rejects, excluded, points = records_for(county, fips, rows, source)
    records, dupes = M.dedupe(records)
    keys = M.ParcelKeys.from_index(county, index_dir)
    crosswalk = M.load_crosswalk(county)
    records, not_real = M.split_by_master(records, crosswalk, county)
    report = M.match_records(records, keys, crosswalk=crosswalk, crosswalk_only=bool(ing.get("crosswalk_only")))
    report["duplicates"] = dupes
    report["excluded_not_real_by_master"] = len(not_real)
    cent = centroids(county, sorted({r.parcel_id for r in records if r.parcel_id}), index_dir)
    geo = geo_check(records, points, cent, report)

    log(county, f"{len(rows):,} listings, {len(records):,} live records, {len(rejects)} rejected, "
                f"{sum(excluded.values())} not live, {len(not_real)} not real property; "
                f"{report['attached']:,} attached ({report['match_rate']:.1%}), points: {geo['agrees']} agree, "
                f"{geo['conflicts']} conflict, {geo['unverifiable']} unverifiable")
    qa = V.check_run(county, records, rejects, report, previous=AG.previous_qa(fips, reports_dir, KIND),
                     source=source, max_age_days=MAX_AGE_DAYS, require_year=False, require_money=False,
                     kind="sale_list", min_match_rate=None)
    qa.update({"partial_signal": True, "provider": PROVIDER, "geo": geo,
               "listings": len(rows), "live_listings": len(records) + len(not_real),
               "excluded": dict(excluded), "excluded_not_real_by_master": len(not_real),
               "by_sale_type": dict(Counter(str(r.get("sale_type") or "").upper() for r in rows)),
               "by_status": dict(Counter(str(r.get("status") or "") for r in rows)),
               "parcels_named": len({r.parcel_id for r in records if r.parcel_id}),
               "means": "a tax-sale list names properties in the foreclosure process; a parcel absent from it is "
                        "not thereby current, and this county's count is kept apart from the seven"})
    # THE IDENTIFIER GATE, in three cases. The points decide where they can;
    # where they cannot, the roll's floor and a minimum count stand in.
    if records:
        verified, mr = geo["agrees"], report["match_rate"]
        if report["attached"] == 0:
            qa["findings"].append({"severity": "FAIL", "message":
                f"none of the {len(records)} live listings matched a parcel — the account identifier does not line up with "
                f"this county's apn (or the crosswalk does not reach it); nothing is published"})
        elif geo["agreement"] is not None and geo["agreement"] < MIN_GEO_AGREEMENT:
            qa["findings"].append({"severity": "FAIL", "message":
                f"only {geo['agreement']:.0%} of the attached listings' points fall within {int(GEO_TOLERANCE_M):,} m of "
                f"the matched parcel — the account identifier is not this county's apn; nothing is published"})
        elif geo["agreement"] is None and mr < V.MIN_MATCH_RATE:
            qa["findings"].append({"severity": "FAIL", "message":
                f"only {mr:.1%} of records matched a parcel and no listing carries a point to check the matches against — "
                f"the identifier is not established; nothing is published"})
        elif geo["agreement"] is None and report["attached"] < MIN_ATTACHED_UNVERIFIED:
            qa["findings"].append({"severity": "FAIL", "message":
                f"{report['attached']} listing(s) attached and none carries a point that can be checked against the parcel — "
                f"too few to tell a coincidence of digits from an identifier; nothing is published"})
        elif mr < V.MIN_MATCH_RATE and verified < MIN_GEO_VERIFIED_FOR_IDENTITY:
            qa["findings"].append({"severity": "FAIL", "message":
                f"only {mr:.1%} of records matched a parcel, and {verified} verified point(s) are too few to establish the "
                f"identifier on their own (the floor is {MIN_GEO_VERIFIED_FOR_IDENTITY}); nothing is published"})
        elif mr < V.MIN_MATCH_RATE:
            qa["findings"].append({"severity": "WARN", "message":
                f"only {mr:.1%} of records matched a parcel; the {verified} that did sit on their parcels, so the identifier "
                f"is the apn and the {report['unmatched']} unmatched listings are accounts the ACRE index does not carry — "
                f"nothing is inferred about them"})
        if geo["conflicts"]:
            qa["findings"].append({"severity": "WARN", "message":
                f"{geo['conflicts']} listing(s) matched an account whose parcel lies more than {int(GEO_TOLERANCE_M):,} m "
                f"from the listing's point and were detached as coincidences"})
    qa["publishable"] = not any(f["severity"] == "FAIL" for f in qa["findings"])
    for line in V.format_findings(qa).splitlines():
        log(county, line)

    summary = {"county": county, "fips": fips, "listings": len(rows), "records": len(records), "rejected": len(rejects),
               "attached": report["attached"], "unmatched": report["unmatched"], "match_rate": report["match_rate"],
               "parcels": qa["parcels_named"], "geo": geo, "publishable": qa["publishable"], "excluded": dict(excluded)}
    if not qa["publishable"]:
        log(county, "NOT PUBLISHED — no sales artifact written for this county")
        if not dry:
            AG.write_qa(fips, qa, reports_dir=reports_dir, kind=KIND)
            if ledger:
                C.record_run(f"{county}:sales", {"ok": False, "error": "qa failed", "retrieved_at": source.get("retrieved_at")})
        return summary
    payload = AG.build(county, fips, records, meta={"kind": KIND, "partial_signal": True, "provider": PROVIDER,
                                                    "source_name": SOURCE_NAME, "source_url": source.get("source_url"),
                                                    "source_date": source.get("source_date"),
                                                    "retrieved_at": source.get("retrieved_at"), "sha256": source.get("sha256")})
    if dry:
        log(county, f"DRY RUN — would write {payload['_meta']['parcels']:,} parcel summaries")
        return summary
    p, _r = AG.write(county, payload, records, cad_dir=cad_dir, kind=KIND)
    AG.write_qa(fips, qa, reports_dir=reports_dir, kind=KIND)
    if ledger:
        C.record_run(f"{county}:sales", {"ok": True, "retrieved_at": source.get("retrieved_at"),
                                         "source_url": source.get("source_url"), "source_date": source.get("source_date"),
                                         "sha256": source.get("sha256"), "parser": PARSER, "path": source.get("path"),
                                         "records_ingested": len(records), "records_rejected": len(rejects),
                                         "records_matched": report["attached"], "records_unmatched": report["unmatched"]})
    log(county, f"wrote {payload['_meta']['parcels']:,} parcel summaries -> {os.path.relpath(p, ROOT)}")
    summary["path"] = p
    return summary


def withdraw(county: str, cfg: dict, source: dict, *, dry: bool = False, cad_dir: str = AG.CAD,
             reports_dir: str = AG.REPORTS, ledger: bool = True) -> dict:
    """A county with a sales artifact that the fresh list no longer names at
    all: the artifact is rewritten EMPTY, so the stamping pass clears the
    stage from its parcels, and the QA report says the listings were
    withdrawn. Leaving the old artifact would keep telling a buyer a sale is
    scheduled after the list stopped saying so."""
    fips = str(cfg["county_fips"])
    prev = AG.previous_qa(fips, reports_dir, KIND) or {}
    qa = {"kind": "sale_list", "county": county, "county_fips": fips, "checked_at": date.today().isoformat(),
          "source_url": source.get("source_url"), "source_date": source.get("source_date"), "sha256": source.get("sha256"),
          "parser": PARSER, "partial_signal": True, "provider": PROVIDER, "listings": 0, "live_listings": 0,
          "source_record_count": 0, "parsed_record_count": 0, "invalid_record_count": 0, "attached": 0, "unmatched": 0,
          "match_rate": None, "parcels_named": 0, "publishable": True,
          "findings": [{"severity": "WARN", "message":
                        f"the list names no property in this county now; the previous run's {prev.get('parcels_named') or 0} "
                        f"parcel(s) are withdrawn and the artifact is empty"}]}
    if not dry:
        AG.write(county, {"_meta": {"kind": KIND, "partial_signal": True, "provider": PROVIDER, "county": county,
                                    "county_fips": fips, "parcels": 0, "records": 0, "withdrawn": True,
                                    "source_url": source.get("source_url"), "source_date": source.get("source_date"),
                                    "retrieved_at": source.get("retrieved_at"), "built": date.today().isoformat()},
                          "parcels": {}}, [], cad_dir=cad_dir, kind=KIND)
        AG.write_qa(fips, qa, reports_dir=reports_dir, kind=KIND)
        if ledger:
            C.record_run(f"{county}:sales", {"ok": True, "retrieved_at": source.get("retrieved_at"), "records_ingested": 0,
                                             "records_matched": 0, "records_unmatched": 0, "source_date": source.get("source_date")})
    log(county, "the list no longer names this county — artifact emptied, previous stamps will clear")
    return {"county": county, "fips": fips, "listings": 0, "records": 0, "attached": 0, "parcels": 0,
            "publishable": True, "withdrawn": True}


# ------------------------------------------------------------- the whole list

def run_all(counties: list | None = None, *, dry: bool = False, from_file: str | None = None,
            registry: dict | None = None, index_dir: str = M.INDEX_DIR, cad_dir: str = AG.CAD,
            reports_dir: str = AG.REPORTS, ledger: bool = True) -> dict:
    registry = registry or R.load()
    snap = fetch_statewide(from_file=from_file)
    if not snap.get("ok"):
        print(f"[sales] FETCH FAILED: {snap.get('error')} — no county touched", flush=True)
        if ledger and not dry:
            C.record_run(LEDGER_KEY, dict(snap, ok=False))
        return {"ok": False, "error": snap.get("error")}
    today = date.today().isoformat()
    source = {"source_name": SOURCE_NAME, "source_url": snap["source_url"], "source_date": today,
              "retrieved_at": snap["retrieved_at"], "sha256": snap["sha256"], "path": snap.get("path"), "parser": PARSER}
    by, unplaced = split_by_county(snap["rows"], registry)
    tx = sum(len(v) for v in by.values())
    print(f"[sales] {len(snap['rows']):,} listings fetched, {tx:,} in Texas across {len(by)} counties, "
          f"{len(unplaced)} not placed in a county, {len(snap['rows']) - tx - len(unplaced):,} outside Texas", flush=True)
    if ledger and not dry:
        C.record_run(LEDGER_KEY, {"ok": True, "retrieved_at": snap["retrieved_at"], "source_url": snap["source_url"],
                                  "source_date": today, "sha256": snap["sha256"], "bytes": snap.get("bytes"),
                                  "path": snap.get("path"), "parser": PARSER, "records_ingested": tx})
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
            if os.path.exists(AG.parcel_file(name, cad_dir, KIND)):
                out["counties"][name] = withdraw(name, cfg, source, dry=dry, cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger)
            else:
                log(name, "the list names no property here and no artifact exists — nothing to do")
            continue
        out["counties"][name] = run_county(name, cfg, rows, source, dry=dry, index_dir=index_dir,
                                           cad_dir=cad_dir, reports_dir=reports_dir, ledger=ledger)
    # Counties that had an artifact and are not on the list at all any more.
    if wanted is None and not from_file:
        for name in sorted(registry):
            if name not in by and os.path.exists(AG.parcel_file(name, cad_dir, KIND)):
                doc = json.load(open(AG.parcel_file(name, cad_dir, KIND), encoding="utf-8"))
                if (doc.get("_meta") or {}).get("withdrawn"):
                    continue
                out["counties"][name] = withdraw(name, registry[name], source, dry=dry, cad_dir=cad_dir,
                                                 reports_dir=reports_dir, ledger=ledger)
    pub = [n for n, s in out["counties"].items() if s.get("publishable") and not s.get("withdrawn")]
    out["published"] = len(pub)
    out["parcels"] = sum(s.get("parcels", 0) for s in out["counties"].values())
    print(f"[sales] {len(pub)} counties published, {len(out['counties']) - len(pub)} not, "
          f"{out['parcels']:,} parcels named" + (" (DRY RUN)" if dry else ""), flush=True)
    return out


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county", action="append", help="one county (repeatable); default every county the list names")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--from-file", help="a saved response instead of the network")
    a = ap.parse_args(argv)
    res = run_all(a.county, dry=a.dry_run, from_file=a.from_file)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())

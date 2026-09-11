#!/usr/bin/env python3
"""
cli — the tax-delinquency pipeline's one entry point.

    python3 platform/delinquency/cli.py status
    python3 platform/delinquency/cli.py status --json
    python3 platform/delinquency/cli.py next --n 20
    python3 platform/delinquency/cli.py validate-registry
    python3 platform/delinquency/cli.py coverage            # rewrite the coverage doc
    python3 platform/delinquency/cli.py requests            # PIA templates for the counties needing one
    python3 platform/delinquency/cli.py update --county Bexar [--dry-run]
    python3 platform/delinquency/cli.py update --all
    python3 platform/delinquency/cli.py import --county Kerr    # adopt incoming/tax_delinquency/Kerr/

`update` is fetch -> parse -> dedupe -> match -> validate -> aggregate, and it
STOPS AT VALIDATE when the run is not publishable: the previous snapshot's
parcel file stays exactly as it was and the ledger records the failure.
"""
from __future__ import annotations
import argparse, json, os, sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(os.path.dirname(HERE))

import adapters as A            # noqa: E402
import aggregate as AG          # noqa: E402
import collect as C             # noqa: E402
import match as M               # noqa: E402
import registry as R            # noqa: E402
import requests_gen as RQ       # noqa: E402
import validate as V            # noqa: E402


def log(county_fips: str, county: str, msg: str) -> None:
    """One line per step, in the shape the rest of the repo's passes use.
    Never the payload — a log that prints rows is a log nobody reads."""
    print(f"[TX-{county_fips} {county.upper()}] {msg}", flush=True)


def cmd_status(args) -> int:
    counties = R.load()
    counts = R.counts(counties)
    led = C.read_ledger()
    healthy = sum(1 for c in led.values() if c.get("latest_attempt_status") == "ok")
    attention = sum(1 for c in led.values() if c.get("latest_attempt_status") == "failed")
    payload = {"total_counties": len(counties), "status_counts": counts,
               "acre_counties_with_parcels": len(R.acre_counties()),
               "pipelines_healthy": healthy, "pipelines_needing_attention": attention,
               "records_requests_generated": _request_count(),
               "next_counties": R.next_counties(counties, 10)}
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0
    print(f"Texas Tax Delinquency Coverage — {len(counties)} counties\n")
    for k in ("CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API", "CONFIRMED_PORTAL",
              "PARTIAL", "RECORDS_REQUEST_REQUIRED", "BLOCKED", "NOT_RESEARCHED"):
        print(f"  {k:<26} {counts.get(k, 0):>4}")
    print(f"\n  pipelines healthy          {healthy:>4}")
    print(f"  pipelines needing attention{attention:>4}")
    print(f"  records requests generated {_request_count():>4}")
    print(f"\n  next: {', '.join(payload['next_counties'])}")
    return 0


def _request_count() -> int:
    d = RQ.REQUESTS
    return len([f for f in os.listdir(d)]) if os.path.isdir(d) else 0


def cmd_next(args) -> int:
    for n in R.next_counties(R.load(), args.n):
        print(n)
    return 0


def cmd_validate_registry(args) -> int:
    problems = R.validate(R.load())
    if not problems:
        print("registry clean")
        return 0
    for p in problems:
        print(f"  {p}")
    print(f"\n{len(problems)} problems")
    return 1


def cmd_coverage(args) -> int:
    import coverage_doc
    path = coverage_doc.write(R.load())
    print(f"wrote {path}")
    return 0


def cmd_requests(args) -> int:
    counties = R.load()
    made = 0
    for name, c in sorted(counties.items()):
        if c.get("research_status") != "RECORDS_REQUEST_REQUIRED" and not c.get("records_request_required"):
            continue
        office = (c.get("primary_collector") or {}).get("name")
        contact = (c.get("primary_collector") or {}).get("official_url")
        p = RQ.generate(name, c["county_fips"], office=office, contact_page=contact,
                        notes=c.get("notes") and f"- {c['notes']}")
        RQ.track(name, c["county_fips"], office=office, contact_page=contact, request_file=p)
        made += 1
    print(f"generated {made} request templates in {RQ.REQUESTS} (NOT SENT — a person sends these)")
    return 0


def cmd_update(args) -> int:
    counties = R.load()
    names = [args.county] if args.county else sorted(
        n for n, c in counties.items() if c.get("research_status") in R.CONFIRMED)
    if not names:
        print("no county has a confirmed source with an ingestion config yet — run `status` and `next`")
        return 0
    rc = 0
    for name in names:
        c = counties.get(name)
        if not c:
            print(f"{name}: not in the registry")
            rc = 1
            continue
        rc |= run_county(name, c, dry=args.dry_run)
    return rc


def run_county(county: str, cfg: dict, *, dry: bool = False) -> int:
    """One county end to end. Returns 0 when the run published or was a
    deliberate no-op, 1 when it failed."""
    fips = cfg["county_fips"]
    ing = cfg.get("ingestion") or {}
    src = (cfg.get("delinquency_source") or {})
    url = src.get("source_url")
    if not ing or not url:
        log(fips, county, "confirmed source but no ingestion config — nothing to run")
        return 0

    log(fips, county, f"fetching {url}")
    snap = C.fetch(url, fips, expect=ing.get("expect"))
    if not snap.get("ok"):
        log(fips, county, f"FETCH FAILED: {snap.get('error')} — keeping the last good snapshot")
        C.record_run(county, snap)
        return 1
    log(fips, county, f"{snap['bytes']:,} bytes, sha256 {snap['sha256'][:12]}, saved to {os.path.relpath(snap['path'], ROOT)}")

    source = {"source_name": src.get("source_type") or "county delinquent roll", "source_url": url,
              "source_date": ing.get("source_date"), "retrieved_at": snap["retrieved_at"],
              "sha256": snap["sha256"], "path": snap["path"],
              "source_confidence": cfg.get("confidence", "UNKNOWN")}
    if ing.get("stream"):
        return _run_streaming(county, fips, cfg, ing, source, snap, dry=dry)

    try:
        records, rejects, excluded = A.parse(snap["path"], ing, county=county, county_fips=fips, source=source)
    except Exception as e:                                  # noqa: BLE001 — any parse fault is this county's failure, not the sweep's
        log(fips, county, f"PARSE FAILED: {type(e).__name__}: {e}")
        C.record_run(county, dict(snap, ok=False, error=f"parse: {e}"))
        return 1
    log(fips, county, f"{len(records):,} records parsed, {len(rejects):,} rejected"
                      + (f", {len(excluded):,} excluded as not real property" if excluded else ""))

    records, dupes = M.dedupe(records)
    if dupes:
        log(fips, county, f"{dupes:,} duplicate rows collapsed on county+account+year+unit+bill")

    keys = M.ParcelKeys.from_index(county)
    report = M.match_records(records, keys, crosswalk=M.load_crosswalk(county),
                             attach_below_high=bool(ing.get("attach_below_high")))
    report["duplicates"] = dupes
    log(fips, county, f"{report['attached']:,} parcel matches, {report['unmatched']:,} unmatched "
                      f"({report['match_rate']:.2%} of {report['records']:,})")

    qa = V.check_run(county, records, rejects, report,
                     previous=AG.previous_qa(fips), source=source)
    for line in V.format_findings(qa).splitlines():
        log(fips, county, line)
    if not qa["publishable"]:
        log(fips, county, "NOT PUBLISHED — the previous parcel file stands unchanged")
        if not dry:
            AG.write_qa(fips, qa)
            C.record_run(county, dict(snap, ok=False, error="qa failed"))
        return 1

    payload = AG.build(county, fips, records, meta={"source_url": url, "source_date": source["source_date"],
                                                    "retrieved_at": snap["retrieved_at"], "sha256": snap["sha256"]})
    if dry:
        log(fips, county, f"DRY RUN — would write {payload['_meta']['parcels']:,} parcel summaries")
        return 0
    p, r = AG.write(county, payload, records)
    AG.write_qa(fips, qa)
    C.record_run(county, dict(snap, source_date=source["source_date"], parser=qa.get("parser"),
                              records_ingested=len(records), records_rejected=len(rejects),
                              records_matched=report["attached"], records_unmatched=report["unmatched"]))
    log(fips, county, f"wrote {payload['_meta']['parcels']:,} parcel summaries -> {os.path.relpath(p, ROOT)}")
    return 0


def _run_streaming(county: str, fips: str, cfg: dict, ing: dict, source: dict, snap: dict, *, dry: bool) -> int:
    """The large-county path. Same steps, same gates, folded instead of held —
    a county whose file does not fit in memory gets the identical QA and the
    identical refusal to publish, not a relaxed version of them."""
    import stream as ST
    from decimal import Decimal
    keys = M.ParcelKeys.from_index(county)
    source = dict(source, parser=A.parser_name(ing.get("adapter", "fixed_width"), county))
    out_path = AG.records_file(county) + ".jsonl.tmp"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        acc, report, counters = ST.fold(
            snap["path"], ing, county=county, county_fips=fips, source=source, keys=keys,
            crosswalk=M.load_crosswalk(county), member=ing.get("zip_member"),
            records_out=fh, progress=lambda n: log(fips, county, f"  {n:,} rows read"))
    log(fips, county, f"{report['records']:,} records parsed, {counters['rejects']:,} rejected, "
                      f"{counters['bad_length']:,} wrong-length lines"
                      + (f", {counters['excluded']:,} excluded as not real property" if counters.get("excluded") else ""))
    log(fips, county, f"{report['attached']:,} rows matched a parcel ({report['match_rate']:.2%} of rows), "
                      f"{report['unmatched']:,} unmatched")
    log(fips, county, f"{len(acc.parcels):,} parcels carry a delinquency or a deferral")

    years = sorted(counters["years"])
    qa = {"county": county, "county_fips": fips, "checked_at": date.today().isoformat(),
          "source_url": source.get("source_url"), "source_date": source.get("source_date"),
          "sha256": snap.get("sha256"), "parser": source["parser"],
          "source_record_count": counters["lines"], "parsed_record_count": report["records"],
          "invalid_record_count": counters["rejects"] + counters["bad_length"],
          "excluded_not_real_property": counters.get("excluded", 0),
          "reject_reasons": [{"reason": k, "count": v} for k, v in sorted(counters["reject_reasons"].items(), key=lambda x: -x[1])[:5]],
          "duplicate_count": 0, "match_rate": report["match_rate"], "attached": report["attached"],
          "unmatched": report["unmatched"], "ambiguous": report["ambiguous"],
          "by_match_confidence": report["by_confidence"],
          "min_tax_year": years[0] if years else None, "max_tax_year": years[-1] if years else None,
          "sum_base_tax": str(counters["sum_base"]), "sum_total_due": str(counters["sum_total"]),
          "delinquent_records": counters["delinquent"], "deferred_records": counters["deferred"],
          "unknown_status_records": counters["unknown"], "parcels_with_delinquency_or_deferral": len(acc.parcels),
          "findings": [], "publishable": True}
    prev = AG.previous_qa(fips)
    # The same structural gates the in-memory path applies, on the folded counts.
    f = qa["findings"]
    total = qa["parsed_record_count"] + qa["invalid_record_count"]
    if qa["parsed_record_count"] == 0:
        f.append({"severity": "FAIL", "message": "zero records parsed"})
    if total and qa["invalid_record_count"] / total > V.MAX_REJECT_RATE:
        f.append({"severity": "FAIL", "message": f"{qa['invalid_record_count'] / total:.0%} of rows rejected — the parser is reading the wrong file"})
    # A `prior_year_with_balance` county draws the delinquent/current line at a
    # year declared in its config. When the county's roll advances past that
    # year the declaration goes stale IN THE DIRECTION OF SILENCE: the newly
    # prior year stops qualifying and a whole year of debt disappears without
    # anything failing. So the file having moved on is a hard stop.
    if ing.get("delinquent_rule") == "prior_year_with_balance" and qa["max_tax_year"] is not None \
            and qa["max_tax_year"] > int(ing.get("current_tax_year", 0)):
        f.append({"severity": "FAIL", "message":
                  f"the file now carries tax year {qa['max_tax_year']} but `current_tax_year` is "
                  f"{ing.get('current_tax_year')} — bump it, or a year of delinquency goes silently missing"})
    if counters["unknown"] and counters["delinquent"] == 0:
        f.append({"severity": "FAIL", "message": "no record could be established as delinquent — publishing would infer debt from an unpaid balance"})
    if prev and (prev.get("parsed_record_count") or 0) and qa["parsed_record_count"] < prev["parsed_record_count"] * V.COLLAPSE_RATIO:
        f.append({"severity": "FAIL", "message": f"record count collapsed from {prev['parsed_record_count']:,} to {qa['parsed_record_count']:,}"})
    if prev and prev.get("sum_total_due") not in (None, "0"):
        try:
            pt, ct = Decimal(prev["sum_total_due"]), counters["sum_total"]
            if pt > 0 and (ct > pt * Decimal(V.BALANCE_JUMP) or ct * Decimal(V.BALANCE_JUMP) < pt):
                f.append({"severity": "FAIL", "message": f"total balance moved from {pt:,.2f} to {ct:,.2f} — a units or column change"})
        except Exception:                                   # noqa: BLE001
            pass
    qa["publishable"] = not any(x["severity"] == "FAIL" for x in f)
    for line in V.format_findings(qa).splitlines():
        log(fips, county, line)
    if not qa["publishable"]:
        log(fips, county, "NOT PUBLISHED — the previous parcel file stands unchanged")
        os.remove(out_path)
        if not dry:
            AG.write_qa(fips, qa)
            C.record_run(county, dict(snap, ok=False, error="qa failed"))
        return 1
    if dry:
        log(fips, county, f"DRY RUN — would write {len(acc.parcels):,} parcel summaries")
        os.remove(out_path)
        return 0
    payload = {"_meta": {"county": county, "county_fips": fips, "source_url": source.get("source_url"),
                         "source_date": source.get("source_date"), "retrieved_at": snap["retrieved_at"],
                         "sha256": snap["sha256"], "parcels": len(acc.parcels),
                         "records": report["records"], "built": date.today().isoformat()},
               "parcels": acc.summaries(county, fips, source)}
    import json as _json
    for apn, row in payload["parcels"].items():
        bad = __import__("schema").carries_pii(row)
        if bad:
            log(fips, county, f"REFUSING TO WRITE: {apn} carries owner identity {sorted(bad)}")
            return 1
    pf = AG.parcel_file(county)
    with open(pf + ".tmp", "w", encoding="utf-8") as fh:
        _json.dump(payload, fh, indent=1, sort_keys=True)
    os.replace(pf + ".tmp", pf)
    os.replace(out_path, AG.records_file(county) + "l")      # .jsonl beside the parcel file
    AG.write_qa(fips, qa)
    C.record_run(county, dict(snap, source_date=source.get("source_date"), parser=source["parser"],
                              records_ingested=report["records"], records_rejected=qa["invalid_record_count"],
                              records_matched=report["attached"], records_unmatched=report["unmatched"]))
    log(fips, county, f"wrote {len(acc.parcels):,} parcel summaries -> {os.path.relpath(pf, ROOT)}")
    return 0


def cmd_import(args) -> int:
    counties = R.load()
    c = counties.get(args.county)
    if not c:
        print(f"{args.county}: not in the registry")
        return 1
    snaps = C.adopt_incoming(args.county, c["county_fips"])
    if not snaps:
        print(f"nothing in {os.path.join(C.INCOMING, args.county)} — drop the county's response file there first")
        return 0
    for s in snaps:
        log(c["county_fips"], args.county, f"adopted {os.path.basename(s['path'])} ({s['bytes']:,} bytes, {s['detected']})")
    print("now add an `ingestion:` block for this county in data/tax_delinquency/sources.yaml "
          "describing the file's columns, then run `update --county " + args.county + "`")
    return 0


def main() -> int:
    # `cli.py status | head` closes stdout early; without this the CLI dies with
    # a BrokenPipeError traceback instead of simply stopping.
    import signal
    try:
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    except (AttributeError, ValueError):                    # not POSIX, or not the main thread
        pass
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status"); s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("next"); s.add_argument("--n", type=int, default=10); s.set_defaults(fn=cmd_next)
    sub.add_parser("validate-registry").set_defaults(fn=cmd_validate_registry)
    sub.add_parser("coverage").set_defaults(fn=cmd_coverage)
    sub.add_parser("requests").set_defaults(fn=cmd_requests)
    s = sub.add_parser("update"); s.add_argument("--county"); s.add_argument("--all", action="store_true")
    s.add_argument("--dry-run", action="store_true"); s.set_defaults(fn=cmd_update)
    s = sub.add_parser("import"); s.add_argument("--county", required=True); s.set_defaults(fn=cmd_import)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

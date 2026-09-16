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
    python3 platform/delinquency/cli.py directory               # refresh the statewide collector seed
    python3 platform/delinquency/cli.py discover --n 10         # rank the next counties by lead strength
    python3 platform/delinquency/cli.py vendors                 # the software families and their proof
    python3 platform/delinquency/cli.py regress                 # golden fixtures against stored snapshots

`update` is fetch -> parse -> dedupe -> match -> validate -> aggregate, and it
STOPS AT VALIDATE when the run is not publishable: the previous snapshot's
parcel file stays exactly as it was and the ledger records the failure.
"""
from __future__ import annotations
import argparse, json, os, re, sys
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
import reconcile as RC       # noqa: E402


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
    payload = {"milestone": R.milestone(counties),
               "pipeline": {k: v for k, v in R.pipeline_counts(counties).items() if k != "by_county"},
               "total_counties": len(counties), "status_counts": counts,
               "acre_counties_with_parcels": len(R.acre_counties()),
               "pipelines_healthy": healthy, "pipelines_needing_attention": attention,
               "records_requests_generated": _request_count(),
               "next_counties": R.next_counties(counties, 10)}
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0
    m = R.milestone(counties)
    print("TEXAS DELINQUENCY COVERAGE\n")
    print(f"  Counties researched:        {m['researched']} / {m['counties']}"
          f"   ({m['research_complete_pct']:.1%})")
    print(f"  NOT_RESEARCHED:             {m['not_researched']}"
          + ("   <- the milestone is zero" if m["not_researched"] else "   <- MILESTONE MET"))
    print()
    for k in ("CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API", "CONFIRMED_PORTAL",
              "PARTIAL", "RECORDS_REQUEST_REQUIRED", "BLOCKED", "NOT_RESEARCHED"):
        print(f"  {k:<26} {counts.get(k, 0):>4}")
    print(f"\n  Machine-readable counties:  {m['machine_readable_counties']} / {m['counties']}"
          f"   ({m['machine_readable_pct']:.1%})   automated + download + API")
    print(f"  Of those, ingesting here:   {m['ingesting_counties']}")
    print(f"\n  ACRE parcels researched:    {m['parcels_researched']:,} / {m['acre_parcels']:,}"
          f"   ({m['parcels_researched_pct']:.1%})")
    print(f"  ACRE parcels machine-read:  {m['parcels_machine_readable']:,}"
          f"   ({m['parcels_machine_readable_pct']:.1%})")
    print(f"  ACRE parcels ingesting:     {m['parcels_ingesting']:,}"
          f"   ({m['parcels_ingesting_pct']:.1%})")
    pc = R.pipeline_counts(counties)
    print("\n  SEVEN COUNTS, KEPT APART (a county may sit in several)")
    for k in R.STAGES:
        unmeasured = k in pc["measured"] and not pc["measured"][k]
        print(f"  {k:<26} {'not measured here' if unmeasured else pc['counts'][k]:>4}")
    sl = pc["sale_list"]
    print("\n  SALE-LIST SIGNAL, KEPT APART (the tail of delinquency; not coverage, not one of the seven)")
    print(f"  {'counties named':<26} {sl['counties']:>4}   {sl['parcels_named']:,} parcels named by the list")
    print(f"  {'in ACRE':<26} {'not measured here' if not sl['measured_in_acre'] else sl['in_acre']:>4}")
    for k, pv in (sl.get("providers") or {}).items():
        lf = pv.get("last_fetch")
        line = (f"  {pv['provider'] + ' read':<26} last complete {str(lf['succeeded_at'] or '—')[:10]}"
                + (f"   LAST ATTEMPT FAILED {str(lf['last_attempt_at'] or '')[:10]}: {str(lf['error'] or '')[:90]}"
                   if lf["last_attempt"] == "failed" else "")) if lf else f"  {pv['provider'] + ' read':<26} never"
        print(line + f"   ({pv['counties']} counties, {pv['parcels_named']:,} parcels)")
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


def request_queue(c: dict) -> str:
    """Which of the three queues a county belongs in.

    The distinction that matters is between "we established there is no public
    bulk source" and "we could not look". A BLOCKED county is the second, and
    sending its office a request would be spending a public servant's time on
    our own network problem.
    """
    q = (c.get("quality") or {})
    if c.get("research_status") == "BLOCKED" or q.get("access_status") == "BLOCKED":
        return "DO_NOT_REQUEST_YET"
    if q.get("access_status") in ("BULK_DOWNLOAD", "API"):
        return "DO_NOT_REQUEST_YET"          # it is already published; go and read it
    # Established, from the county's own pages, that no bulk route exists.
    if c.get("research_status") in ("RECORDS_REQUEST_REQUIRED", "CONFIRMED_PORTAL") \
            and q.get("access_status") in ("RECORDS_REQUEST", "PORTAL", "NONE_FOUND"):
        return "READY_TO_SEND"
    return "NEEDS_MORE_RESEARCH"


# A FEE IS A FEE ONLY WHEN THE COUNTY CALLS IT ONE.
#
# This took the first dollar amount in any evidence row, which put three
# counties' TAX LEVIES in the records-request tracker as what a public
# information request would cost: Callahan $33,211,951.38, Montague
# $21,174,070.86, Morris $16,949,212.20. Whoever works that queue would be
# reading a county's annual levy as a price. It also missed the real ones that
# are whole dollars — Comal's page says the roll "is available for $40".
#
# So the amount has to sit next to a word that makes it a price, and not next
# to one that makes it a tax total. El Paso's "the DTR file costs $73.20",
# Ellis' "The fee is $40.00" and Bexar's "$10 statutory fee" still read.
# Grouped, and ending on a digit: "[$]40, paid to Comal County" must yield $40
# and not "$40," — the comma belongs to the sentence.
_MONEY = re.compile(r"\$\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?")
_A_PRICE = re.compile(r"fee|charge|cost|payable|available for|price|per page|deposit", re.I)
# Not the bare word "tax": every one of these sentences is ABOUT the delinquent
# tax roll, so "tax" is always nearby and excluding on it rejected El Paso's
# real "the DTR file costs $73.20" and Comal's "available for $40". What marks
# a tax TOTAL is the arithmetic around it.
_A_TAX_TOTAL = re.compile(r"levy|levied|outstanding|owed|balance|taxable|total", re.I)


def _fee_the_county_states(county: dict) -> str:
    for e in county.get("evidence") or []:
        saw = str(e.get("saw") or "")
        for m in _MONEY.finditer(saw):
            near = saw[max(0, m.start() - 80):m.end() + 40]
            if _A_PRICE.search(near) and not _A_TAX_TOTAL.search(near):
                return m.group(0)
    return ""


def cmd_requests(args) -> int:
    counties = R.load()
    if getattr(args, "manifest", False):
        import requests_manifest as RM
        out = RM.build(counties, R.parcel_counts(), AG.REPORTS)
        print(f"wrote {os.path.relpath(out, ROOT)} (NOT SENT — a person reads this before deciding to send)")
        return 0
    made, by_queue = 0, {}
    for name, c in sorted(counties.items()):
        if c.get("research_status") != "RECORDS_REQUEST_REQUIRED" and not c.get("records_request_required"):
            continue
        queue = request_queue(c)
        by_queue[queue] = by_queue.get(queue, 0) + 1
        office = (c.get("primary_collector") or {}).get("name")
        contact = (c.get("primary_collector") or {}).get("official_url")
        p = RQ.generate(name, c["county_fips"], office=office, contact_page=contact,
                        notes=c.get("notes") and f"- {c['notes']}")
        fee = _fee_the_county_states(c)
        RQ.track(name, c["county_fips"], office=office, contact_page=contact, request_file=p,
                 queue=queue, fee_estimate=fee)
        made += 1
    print(f"generated {made} request templates in {RQ.REQUESTS} (NOT SENT — a person sends these)")
    for q in RQ.QUEUES:
        print(f"  {q:<22} {by_queue.get(q, 0)}")
    return 0


def cmd_directory(args) -> int:
    """Refresh the statewide collector seed from the Comptroller's directory."""
    import directory as DIR
    counties = R.load()
    names = args.counties or sorted(counties)
    got = DIR.harvest(names)
    have = sum(1 for n in names if got.get(n, {}).get("collector_name"))
    print(f"{have}/{len(names)} counties have a collector on file")
    return 0


def cmd_discover(args) -> int:
    """Rank counties by how strong a data lead their tax office shows.

    LEADS ONLY. Nothing here promotes a county's status — the classification
    says where a person should look first, and a person reads the page.
    """
    import directory as DIR
    import discover as DSC
    counties = R.load()
    dirs, leads = DIR.load(), DSC.load()
    if args.counties:
        names = args.counties
    elif args.all:
        # THE STATEWIDE SWEEP. Every county nobody has looked at, worked in the
        # same priority order as the manual queue — ACRE's own parcel counts
        # first — so a sweep that is interrupted has still done the counties
        # that matter most.
        names = [n for n in R.next_counties(counties, 254)
                 if counties[n]["research_status"] == "NOT_RESEARCHED"]
        if args.skip_probed:
            names = [n for n in names if n not in leads]
    else:
        names = R.next_counties(counties, args.n)
    print(f"probing {len(names)} counties, {DSC.WORKERS} at a time", flush=True)
    def _sites(n):
        d = dirs.get(n) or {}
        collector, cad = d.get("collector_website", ""), d.get("cad_website", "")
        # Where the Comptroller lists no collector site, the appraisal district
        # becomes the starting point rather than the county being skipped — a
        # small county's tax office very often lives on the CAD's site.
        return (collector or cad, [cad] if collector else [])
    jobs = [(n, *_sites(n)) for n in names]
    done = [0]

    def record(rec):
        done[0] += 1
        leads[rec["county"]] = rec
        print(f"  [{done[0]}/{len(names)}] " + DSC.summarise(rec), flush=True)
        DSC.save(leads)              # written as they land: an interrupted sweep keeps its work

    DSC.probe_many(jobs, on_done=record)
    # Carry each lead onto its county so the registry shows where to start.
    # This is a POINTER, not a status: classify.py is what turns a lead into a
    # research state, and only where the probe read enough to support one.
    #
    # RE-READ FIRST. A statewide sweep runs for hours, and writing back the
    # registry it loaded at the start would silently undo every county
    # classified by hand while it ran. Only the discovery pointer is written.
    counties = R.load()
    for n in names:
        rec = leads.get(n)
        if rec and n in counties:
            counties[n]["discovery"] = {"classification": rec["classification"],
                                        "checked": rec["checked"],
                                        "note": (rec["notes"] or [None])[0]}
    R.save(counties)
    tally = {}
    for r in leads.values():
        tally[r["classification"]] = tally.get(r["classification"], 0) + 1
    print("\n  " + "  ".join(f"{k}={tally.get(k, 0)}" for k in DSC.ORDER))
    return 0


def cmd_vendors(args) -> int:
    import vendors as VEN
    vs = VEN.load()
    problems = VEN.validate(vs)
    c = VEN.counts(vs)
    print(f"{c['families']} families — {c['verified_counties']} counties verified on real bytes, "
          f"{c['document_confirmed_counties']} on a layout document, {c['assumed_counties']} on a "
          f"fingerprint alone")
    for k, v in sorted(vs.items()):
        src = "delinquency source" if v.get("is_a_delinquency_source") else (
            "NOT a delinquency source" if v.get("is_a_delinquency_source") is False else "unverified")
        print(f"\n  {k:<22} {v['confidence']:<10} {src}")
        for tier in ("verified_on", "document_confirmed_for", "assumed_for"):
            if v.get(tier):
                print(f"      {tier:<24} {', '.join(v[tier])}")
    for p in problems:
        print("  PROBLEM:", p)
    return 1 if problems else 0


def cmd_regress(args) -> int:
    import regress as REG
    return REG.run(args.counties or None, require=args.require)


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

    # A COUNTY WHOSE FILE NAME CARRIES ITS OWN DATE. Resolving the newest link
    # off the landing page is what makes "fetches repeatably" true for a weekly
    # publisher; without it the pinned URL keeps succeeding on an ageing file
    # and nothing ever fails. A resolution failure is logged and falls back to
    # the pinned URL — a reachable old file beats no run — but it is never
    # silent, and the source_date then stays the config's.
    source_date = ing.get("source_date")
    latest = ing.get("latest") or {}
    if latest.get("page") and latest.get("match"):
        got = C.latest_link(latest["page"], latest["match"])
        if got["ok"]:
            if got["url"] != url:
                log(fips, county, f"latest on {latest['page']}: {got['url']} (as of {got['source_date']})")
            url, source_date = got["url"], got["source_date"]
        else:
            log(fips, county, f"could not resolve the latest link ({got['error']}) — falling back to the pinned URL")

    log(fips, county, f"fetching {url}")
    snap = C.fetch(url, fips, expect=ing.get("expect"))
    if not snap.get("ok"):
        log(fips, county, f"FETCH FAILED: {snap.get('error')} — keeping the last good snapshot")
        C.record_run(county, snap)
        return 1
    log(fips, county, f"{snap['bytes']:,} bytes, sha256 {snap['sha256'][:12]}, saved to {os.path.relpath(snap['path'], ROOT)}")

    # A COUNTY THAT DATES THE MEMBER, NOT THE FILE. When the link carries no
    # date (a running number, or nothing), the date the county wrote inside
    # the archive is the run's source_date. Read, never assumed: a member
    # that carries none leaves source_date as it was and the freshness
    # check says so.
    if ing.get("source_date_member"):
        md = C.member_date(snap["path"], ing["source_date_member"])
        if md["ok"]:
            if md["source_date"] != source_date:
                log(fips, county, f"source date {md['source_date']} read from member {md['member']}")
            source_date = md["source_date"]
        else:
            log(fips, county, f"could not read the source date from the archive ({md['error']}) — source_date stays {source_date!r}")

    source = {"source_name": src.get("source_type") or "county delinquent roll", "source_url": url,
              "source_date": source_date, "retrieved_at": snap["retrieved_at"],
              "sha256": snap["sha256"], "path": snap["path"],
              "source_confidence": cfg.get("confidence", "UNKNOWN")}
    # THE COUNTY'S OWN ANSWER KEY, read before anything else is believed. Both
    # paths get the identical check because both read the identical bytes.
    try:
        recon = RC.check(snap["path"], ing)
    except Exception as e:                                  # noqa: BLE001 — a broken reconciler is this county's failure
        log(fips, county, f"RECONCILIATION FAILED TO RUN: {type(e).__name__}: {e}")
        C.record_run(county, dict(snap, ok=False, error=f"reconcile: {e}"))
        return 1
    if recon:
        if not recon.get("available"):
            said = f"unavailable — {recon.get('note')}"
        elif recon.get("note"):
            said = ("PASS — " if recon.get("ok") else "FAIL — ") + recon["note"]
        elif recon.get("ok"):
            said = f"PASS — the county's own control totals agree on all {recon['keys']:,} groups"
        else:
            said = f"FAIL — {recon['mismatched']:,} of {recon['keys']:,} groups disagree"
        log(fips, county, f"reconciliation ({recon['kind']}): {said}")

    if ing.get("stream"):
        return _run_streaming(county, fips, cfg, ing, source, snap, dry=dry, recon=recon)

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
    crosswalk = M.load_crosswalk(county)
    records, not_real = M.split_by_master(records, crosswalk, county)
    if not_real:
        log(fips, county, f"{len(not_real):,} rows on accounts the master roll does not call real property excluded before matching")
    report = M.match_records(records, keys, crosswalk=crosswalk,
                             attach_below_high=bool(ing.get("attach_below_high")),
                             crosswalk_only=bool(ing.get("crosswalk_only")))
    report["duplicates"] = dupes
    report["excluded_not_real_by_master"] = len(not_real)
    log(fips, county, f"{report['attached']:,} parcel matches, {report['unmatched']:,} unmatched "
                      f"({report['match_rate']:.2%} of {report['records']:,})")

    qa = V.check_run(county, records, rejects, report,
                     previous=AG.previous_qa(fips), source=source,
                     reconciliation=recon, max_age_days=ing.get("max_age_days"))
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


def _run_streaming(county: str, fips: str, cfg: dict, ing: dict, source: dict, snap: dict, *,
                   dry: bool, recon: dict | None = None) -> int:
    """The large-county path. Same steps, same gates, folded instead of held —
    a county whose file does not fit in memory gets the identical QA and the
    identical refusal to publish, not a relaxed version of them."""
    import stream as ST
    from decimal import Decimal
    keys = M.ParcelKeys.from_index(county)
    source = dict(source, parser=A.parser_name(ing.get("adapter", "fixed_width"), county))
    # PROCESS-UNIQUE. A fixed temp name means two runs of the same county race
    # on it: the first to finish renames it away and the second dies on a
    # rename of a file that is no longer there, after doing all the work. Runs
    # of one county should not normally overlap, but the cost of making that
    # safe is one pid in a filename.
    out_path = f"{AG.records_file(county)}.jsonl.{os.getpid()}.tmp"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    try:
        with open(out_path, "w", encoding="utf-8") as fh:
            acc, report, counters = ST.fold(
                snap["path"], ing, county=county, county_fips=fips, source=source, keys=keys,
                crosswalk=M.load_crosswalk(county), member=ing.get("zip_member"),
                member_pattern=ing.get("zip_member_pattern"),
                records_out=fh, progress=lambda n: log(fips, county, f"  {n:,} rows read"))
    except ValueError as e:
        # The archive does not hold the member the config names. A run on the
        # wrong member is worse than no run, so this is a failure, not a fallback.
        log(fips, county, f"PARSE FAILED: {e}")
        try:
            os.remove(out_path)
        except OSError:
            pass
        C.record_run(county, dict(snap, ok=False, error=f"parse: {e}"))
        return 1
    log(fips, county, f"{report['records']:,} records parsed, {counters['rejects']:,} rejected, "
                      f"{counters['bad_length']:,} wrong-length lines"
                      + (f", {counters['excluded']:,} excluded as not real property" if counters.get("excluded") else ""))
    log(fips, county, f"{report['attached']:,} rows matched a parcel ({report['match_rate']:.2%} of rows), "
                      f"{report['unmatched']:,} unmatched")
    log(fips, county, f"{len(acc.parcels):,} parcels carry a delinquency or a deferral")
    if counters.get("current_balance") or counters.get("paid"):
        log(fips, county, f"{counters.get('current_balance', 0):,} rows owe on a year the county does NOT "
                          f"call delinquent and are held out; {counters.get('paid', 0):,} are settled")

    years = sorted(counters["years"])
    qa = {"county": county, "county_fips": fips, "checked_at": date.today().isoformat(),
          "source_url": source.get("source_url"), "source_date": source.get("source_date"),
          "sha256": snap.get("sha256"), "parser": source["parser"],
          "source_record_count": counters["lines"], "parsed_record_count": report["records"],
          "invalid_record_count": counters["rejects"] + counters["bad_length"],
          "excluded_not_real_property": counters.get("excluded", 0),
          "excluded_not_real_by_master": counters.get("excluded_not_real_by_master", 0),
          "reject_reasons": [{"reason": k, "count": v} for k, v in sorted(counters["reject_reasons"].items(), key=lambda x: -x[1])[:5]],
          "duplicate_count": 0, "match_rate": report["match_rate"], "attached": report["attached"],
          "unmatched": report["unmatched"], "ambiguous": report["ambiguous"],
          "by_match_confidence": report["by_confidence"],
          "min_tax_year": years[0] if years else None, "max_tax_year": years[-1] if years else None,
          "sum_base_tax": str(counters["sum_base"]), "sum_total_due": str(counters["sum_total"]),
          "delinquent_records": counters["delinquent"], "deferred_records": counters["deferred"],
          "paid_records": counters.get("paid", 0),
          "current_balance_records": counters.get("current_balance", 0),
          "unknown_status_records": counters["unknown"], "parcels_with_delinquency_or_deferral": len(acc.parcels),
          "findings": [], "publishable": True}
    prev = AG.previous_qa(fips)
    # The same structural gates the in-memory path applies, on the folded counts.
    f = qa["findings"]
    qa["reconciliation"] = recon
    f.extend(V.reconciliation_findings(recon))
    f.extend(V.freshness_findings(source.get("source_date"), ing.get("max_age_days")))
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
    # THE MATCH-RATE FLOOR, WHICH THIS PATH DID NOT HAVE. validate.check_run
    # has enforced it since the beginning, and the streaming path never calls
    # check_run — it re-implements a subset of the findings inline, and this
    # one was not in the subset. Every streaming county has been running
    # without it. It went unnoticed because Dallas, Cameron, Angelina and
    # Tarrant all match well; Ector matched ZERO rows on an otherwise perfect
    # parse of 1,425,946 records and the run reported QA PASS.
    if report["match_rate"] is not None and report["match_rate"] < V.MIN_MATCH_RATE:
        f.append({"severity": "FAIL", "message":
                  f"only {report['match_rate']:.1%} of records matched a parcel — the account "
                  f"identifier does not line up with this county's apn; publishing would attach a "
                  f"few accidental matches and silently drop the rest"})
    # A truncated download is fewer rows READ, so the collapse test compares
    # the rows read (source_record_count) where both runs recorded them, and
    # falls back to parsed rows for a previous run that did not. Comparing
    # parsed rows would fail the run in which a county's non-parcel accounts
    # are first excluded by its master roll — the same bytes, honestly counted.
    if prev and (prev.get("parsed_record_count") or 0):
        n_prev = prev.get("source_record_count") or prev["parsed_record_count"]
        n_now = qa.get("source_record_count") or qa["parsed_record_count"]
        if n_now < n_prev * V.COLLAPSE_RATIO:
            f.append({"severity": "FAIL", "message": f"record count collapsed from {n_prev:,} to {n_now:,} rows read"})
    if prev and prev.get("sum_total_due") not in (None, "0") and qa["excluded_not_real_by_master"] \
            and not prev.get("excluded_not_real_by_master"):
        f.append({"severity": "WARN", "message":
                  f"{qa['excluded_not_real_by_master']:,} rows on accounts the master roll does not call real property are "
                  f"excluded for the first time; the last run counted them, so its balance ({Decimal(prev['sum_total_due']):,.2f}) "
                  f"is not comparable to today's ({counters['sum_total']:,.2f}) — compared again next run"})
    elif prev and prev.get("sum_total_due") not in (None, "0") and "total_due" not in (ing.get("fields") or {}):
        f.append({"severity": "WARN", "message":
                  f"this config maps no total_due ({(ing.get('unmapped_because') or {}).get('total_due') or 'unmapped'}); the previous run's "
                  f"total ({Decimal(prev['sum_total_due']):,.2f}) was read under an earlier mapping and is not compared — the base is"})
    elif prev and prev.get("sum_total_due") not in (None, "0"):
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


def cmd_sales(args) -> int:
    """A tax-sale list, statewide, as a partial signal per county it names.
    Never a records request, never a roll: see salelist.py's docstring.
    --provider mvba reads the second publisher's monthly bid sheets and
    in-trust lists (mvba.py) under their own artifact kind; --provider pbfcm
    reads the third publisher's county sale sheets (pbfcm.py) under theirs."""
    if getattr(args, "provider", "lgbs") == "mvba":
        import mvba as MV
        res = MV.run_all(args.county or None, dry=args.dry_run, from_manifest=args.from_manifest)
        return 0 if res.get("ok") else 1
    if getattr(args, "provider", "lgbs") == "pbfcm":
        import pbfcm as PB
        res = PB.run_all(args.county or None, dry=args.dry_run, from_manifest=args.from_manifest)
        return 0 if res.get("ok") else 1
    import salelist as SL
    res = SL.run_all(args.county or None, dry=args.dry_run, from_file=args.from_file, from_manifest=args.from_manifest)
    return 0 if res.get("ok") else 1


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
    s = sub.add_parser("requests"); s.add_argument("--manifest", action="store_true", help="write records_requests/DISPATCH_MANIFEST.md"); s.set_defaults(fn=cmd_requests)
    s = sub.add_parser("update"); s.add_argument("--county"); s.add_argument("--all", action="store_true")
    s.add_argument("--dry-run", action="store_true"); s.set_defaults(fn=cmd_update)
    s = sub.add_parser("import"); s.add_argument("--county", required=True); s.set_defaults(fn=cmd_import)
    s = sub.add_parser("sales", help="the delinquent-tax counsel's tax-sale list, as a partial signal per county")
    s.add_argument("--county", action="append"); s.add_argument("--dry-run", action="store_true")
    s.add_argument("--from-file"); s.add_argument("--from-manifest")
    s.add_argument("--provider", default="lgbs", choices=["lgbs", "mvba", "pbfcm"], help="which publisher's list: lgbs (taxsales.lgbs.com), mvba (mvbalaw.com) or pbfcm (pbfcm.com)")
    s.set_defaults(fn=cmd_sales)
    s = sub.add_parser("directory"); s.add_argument("counties", nargs="*"); s.set_defaults(fn=cmd_directory)
    s = sub.add_parser("discover"); s.add_argument("counties", nargs="*")
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--all", action="store_true", help="every NOT_RESEARCHED county, in priority order")
    s.add_argument("--skip-probed", action="store_true", help="skip counties already in discovery.json")
    s.set_defaults(fn=cmd_discover)
    sub.add_parser("vendors").set_defaults(fn=cmd_vendors)
    s = sub.add_parser("regress"); s.add_argument("counties", nargs="*")
    s.add_argument("--require", action="store_true"); s.set_defaults(fn=cmd_regress)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())

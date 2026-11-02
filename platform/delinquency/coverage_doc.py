#!/usr/bin/env python3
"""
coverage_doc — the human-readable statewide tracker, generated from the
registry so the two cannot disagree.

    python3 platform/delinquency/cli.py coverage
"""
from __future__ import annotations
import os
from datetime import date

import registry as R

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "platform", "docs", "TEXAS_TAX_DELINQUENCY_COVERAGE.md")
ORDER = ["CONFIRMED_AUTOMATED", "CONFIRMED_DOWNLOAD", "CONFIRMED_API", "CONFIRMED_PORTAL",
         "PARTIAL", "RECORDS_REQUEST_REQUIRED", "BLOCKED", "NOT_RESEARCHED"]


def _yn(v) -> str:
    return "yes" if v is True else ("no" if v is False else "—")


def write(counties: dict, path: str = OUT) -> str:
    counts = R.counts(counties)
    mine = R.acre_counties()
    done = sum(counts[k] for k in ORDER if k != "NOT_RESEARCHED")
    L = []
    L.append("# Texas property-tax delinquency: statewide coverage\n")
    L.append(f"Generated {date.today().isoformat()} from `data/tax_delinquency/sources.yaml` "
             f"by `platform/delinquency/cli.py coverage`. Do not edit by hand.\n")
    m = R.milestone(counties)
    L.append("## The milestone\n")
    L.append("Two measurements, and they are not the same measurement. A county that is "
             "portal-only is fully RESEARCHED and not yet MACHINE-READABLE; quoting one figure as "
             "the other is the mistake this split exists to prevent.\n")
    L.append("| | Counties | Share | ACRE parcels | Share |")
    L.append("|---|---:|---:|---:|---:|")
    L.append(f"| **Researched** | {m['researched']} / {m['counties']} | "
             f"{m['research_complete_pct']:.1%} | {m['parcels_researched']:,} | "
             f"{m['parcels_researched_pct']:.1%} |")
    L.append(f"| Machine-readable (download/API) | {m['machine_readable_counties']} | "
             f"{m['machine_readable_pct']:.1%} | {m['parcels_machine_readable']:,} | "
             f"{m['parcels_machine_readable_pct']:.1%} |")
    L.append(f"| Ingesting here today | {m['ingesting_counties']} | "
             f"{m['ingesting_counties'] / m['counties']:.1%} | {m['parcels_ingesting']:,} | "
             f"{m['parcels_ingesting_pct']:.1%} |")
    L.append("")
    L.append(f"**NOT_RESEARCHED: {m['not_researched']}** — the target is zero. "
             + ("Every Texas county is now in a defensible state.\n"
                if not m["not_researched"] else
                f"{m['not_researched']} counties remain unexamined.\n"))
    L.append(f"ACRE holds parcels in {len(mine)} counties.\n")
    # SEVEN COUNTS, KEPT APART. Research completion does not establish
    # ingestion completion, and a passing suite does not establish statewide
    # data completeness; each row is measured from its own artifact.
    pc = R.pipeline_counts(counties)
    L.append("## Seven counts, kept apart\n")
    L.append("Each row is measured from a different artifact, and a county may sit in several rows at once: "
             "Williamson is in the first six, and a county whose file has aged past its `max_age_days` is "
             "both ingested and *needing refresh*. No row is inferred from the row above it. The two rows that "
             "read licensed, gitignored artifacts (retained bytes, the search index) are marked when they could "
             "not be measured where this page was generated.\n")
    L.append("| Stage | Counties | ACRE parcels | Means |")
    L.append("|---|---:|---:|---|")
    labels = {"researched": "Researched", "acquisition_verified": "Acquisition method verified",
              "acquired": "Data acquired", "ingested": "Ingested", "reconciled": "Reconciled to the county's own total",
              "linkage_verified": "Parcel linkage verified", "available_in_acre": "Results available in ACRE",
              "waiting": "Awaiting records, blocked or needing refresh"}
    for k in R.STAGES:
        unmeasured = k in pc["measured"] and not pc["measured"][k]
        n = "not measured here" if unmeasured else f"{pc['counts'][k]}"
        par = "—" if unmeasured or not pc["parcels_measured"] else f"{pc['parcels'][k]:,}"
        L.append(f"| {labels[k]} | {n} | {par} | {pc['means'][k]} |")
    L.append("")
    L.append(f"All {pc['counties']} counties are accounted for: every county is in *Researched*, and the "
             f"{pc['counties'] - pc['counts']['acquisition_verified']} that are not in *Acquisition method verified* are "
             f"PARTIAL, RECORDS_REQUEST_REQUIRED or BLOCKED — the last two are the bulk of *Awaiting records*.\n")
    # THE SALE-LIST SIGNAL, ON ITS OWN LINE. It is deliberately not a row of
    # the table above: a county the sale list reaches is not thereby ingested,
    # and its parcels are not thereby checked.
    sl = pc["sale_list"]
    L.append("### The sale-list signal, kept apart from the seven\n")
    L.append("Three delinquent-tax counsel firms publish the properties they have in the foreclosure process. Linebarger "
             "Goggan Blair & Sampson lists statewide at taxsales.lgbs.com (scheduled for a tax sale or resale, struck off "
             "and held for resale, or listed for a future sale); `cli.py sales` reads it and, for each county it names, "
             "matches the listings to parcels and checks every match against the listing's own point. McCreary, Veselka, "
             "Bragg & Allen (MVBA) posts a PDF bid sheet per county sold in person each month and an in-trust list per "
             "county holding struck-off land at mvbalaw.com; `cli.py sales --provider mvba` reads those, matching on the "
             "district's own prop_id crosswalk (the sheets carry no point). Perdue, Brandon, Fielder, Collins & Mott (PBFCM) "
             "posts a PDF sale sheet per county sale at pbfcm.com/taxsale.html, each office in its own layout; `cli.py sales "
             "--provider pbfcm` reads a county's sheet only under the account rule measured for it in the registry, and a "
             "county without one is fetched and not accepted. Each is the *tail* of delinquency: a parcel absent from a "
             "list is not thereby current, no county is counted as ingested or checked because of it, a minimum bid is "
             "never a balance, and none carries a tax year. A parcel on more than one list is one parcel here.\n")
    L.append("| Signal | Counties | Parcels named | Means |")
    L.append("|---|---:|---:|---|")
    L.append(f"| Sale list names parcels, gate passed | {sl['counties']} | {sl['parcels_named']:,} | {sl['means'][R.SALE_STAGE]} |")
    L.append(f"| …and the stage is in the ACRE index | {'not measured here' if not sl['measured_in_acre'] else sl['in_acre']} "
             f"| — | {sl['means'][R.SALE_IN_ACRE]} |")
    L.append("")
    reads = []
    for k, pv in (sl.get("providers") or {}).items():
        lf = pv.get("last_fetch")
        if not lf:
            reads.append(f"{pv['provider']}: never read")
            continue
        reads.append(f"{pv['provider']}: last complete read {str(lf['succeeded_at'] or '—')[:10]}, {pv['counties']} counties, "
                     f"{pv['parcels_named']:,} parcels"
                     + (f" — **the last attempt ({str(lf['last_attempt_at'] or '')[:10]}) failed and published nothing:** "
                        f"{lf['error']}; every county's signal stands on its previous read" if lf["last_attempt"] == "failed" else ""))
    if reads:
        L.append("; ".join(reads) + ". A match is made on the county's identifier basis (crosswalk, measured rule, registry "
                 "statement, or verbatim equality); the *Within 2 km* column is proximity corroboration — the listing's geocoded "
                 "point against the matched parcel's centroid — which can only detach a match, never make one, and is blank "
                 "where a publisher's list carries no point.\n")
    srows = [(n, s) for n, s in sorted(pc["by_county"].items()) if s.get("sale_list")]
    if srows:
        L.append("| County | Source | Listings | Attached | Parcels named | Basis | Within 2 km | Gate | In ACRE | Read |")
        L.append("|---|---|---:|---:|---:|---|---:|---|---|---|")
        for n, s in srows:
            q = s["sale_list"]
            agree = "—" if q.get("geo_agreement") is None else f"{float(q['geo_agreement']):.0%}"
            in_acre = "yes" if s[R.SALE_IN_ACRE] else f"no: {s['sale_list_why']}"
            gate = "passed" if q.get("signal") else ("withdrawn" if any(p.get("withdrawn") for p in q["providers"].values()) else "not published")
            src = q.get("sources") or ", ".join(p["provider"] for p in q["providers"].values())
            L.append(f"| {n} | {src} | {q.get('listings') if q.get('listings') is not None else '—'} | {q.get('attached') if q.get('attached') is not None else '—'} "
                     f"| {q.get('parcels') if q.get('parcels') is not None else '—'} | {q.get('basis') or '—'} | {agree} | {gate} "
                     f"| {in_acre} | {q.get('source_date') or '—'} |")
        L.append("")
    # WHERE EACH COUNTY WITH BYTES ON HAND STANDS, WITH FRESHNESS BESIDE STATUS.
    rows = [(n, s) for n, s in sorted(pc["by_county"].items()) if s["acquired"] or s["ingested"]]
    if rows:
        L.append("### Where each county with data on hand stands\n")
        L.append("Freshness is a separate column from status: a county can be fully published and stale.\n")
        L.append("| County | Acquired | Ingested | Reconciled | Linkage | In ACRE | Source date | Days old | Limit | Fresh | Last fetch | Waiting because |")
        L.append("|---|---|---|---|---|---|---|---:|---:|---|---|---|")
        for n, s in rows:
            f = s["freshness"]
            fresh = "—" if f["stale"] is None else ("no" if f["stale"] else "yes")
            in_acre = "yes" if s["available_in_acre"] else f"no: {s['available_why']}"
            L.append(f"| {n} | {_yn(s['acquired'])} | {_yn(s['ingested'])} | {_yn(s['reconciled'])} | {_yn(s['linkage_verified'])} "
                     f"| {in_acre} | {f['source_date'] or '—'} | {f['days_old'] if f['days_old'] is not None else '—'} "
                     f"| {f['max_age_days'] or '—'} | {fresh} | {(f['last_fetch'] or '—')[:10]} | {s['waiting_why'] or '—'} |")
        L.append("")
    L.append("| Status | Counties | Means |")
    L.append("|---|---:|---|")
    for k in ORDER:
        L.append(f"| {k} | {counts[k]} | {R.STATUSES[k]} |")
    L.append("")
    L.append("A county is only above NOT_RESEARCHED when a URL was actually fetched and what was seen "
             "in it is recorded in the registry's `evidence`. Finding a tax website is not a status; "
             "establishing that a source exposes DELINQUENCY is.\n")
    # THE TABLE THAT SEPARATES "CAN WE GET IT" FROM "WHAT DOES IT MEAN".
    # A single status word made Cameron and Dallas look equally certain; they
    # are not, and this is where a reader sees why.
    L.append("## What each county's data is worth\n")
    L.append("Availability and usefulness are different questions. `Access` and `Automation` answer the "
             "first; `Semantic`, `Match`, `Reconciled`, `Current year` and `Tax suit` answer the second, "
             "and any of them may be UNKNOWN on a county whose file we ingest daily.\n")
    L.append("| County | Access | Automation | Semantic | Match | Reconciled | Current year | Tax suit | Vendor |")
    L.append("|---|---|---|---|---:|---|---|---|---|")
    ranked = sorted(((n, c) for n, c in counties.items() if c.get("research_status") != "NOT_RESEARCHED"),
                    key=lambda x: (ORDER.index(x[1]["research_status"]), x[0]))
    for n, c in ranked:
        q = c.get("quality") or {}
        v = c.get("vendor") or {}
        rate = q.get("parcel_match_rate")
        L.append(f"| {n} | {q.get('access_status') or '—'} | {q.get('automation_status') or '—'} "
                 f"| {q.get('semantic_confidence') or '—'} "
                 f"| {f'{float(rate):.1%}' if rate is not None else '—'} "
                 f"| {q.get('financial_reconciliation') or '—'} | {q.get('current_year_policy') or '—'} "
                 f"| {q.get('tax_suit_confidence') or '—'} "
                 f"| {(v.get('name') or '—')}{(' ' + v['version']) if v.get('version') else ''} "
                 f"({v.get('proof') or 'UNKNOWN'}) |")
    L.append("")
    L.append("`NO_AGGREGATE_PUBLISHED` is not a pass — it means the county publishes nothing to check our "
             "total against. `EXCLUDED_NOT_ASSERTED` means the source carries a current-year balance that "
             "the county does not call delinquent, and we hold it out rather than claim it. A tax suit is "
             "`POSSIBLE` where the only signal is a cause number.\n")
    L.append("## Researched counties\n")
    L.append("| County | FIPS | Collector | Source type | Bulk | API | Delinquency confirmed | Status | Confidence | Update | Notes |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    rows = [(n, c) for n, c in sorted(counties.items()) if c.get("research_status") != "NOT_RESEARCHED"]
    for n, c in rows:
        d = c.get("delinquency_source") or {}
        st = c["research_status"]
        confirmed = "yes" if st in R.CONFIRMED else ("partial" if st == "PARTIAL" else "no")
        note = (c.get("notes") or "").split(".")[0]
        L.append(f"| {n} | {c['county_fips']} | {(c.get('primary_collector') or {}).get('name') or '—'} "
                 f"| {d.get('source_type') or '—'} | {_yn(d.get('bulk_download_available'))} "
                 f"| {'yes' if d.get('source_type') == 'api' else 'no'} | {confirmed} | {st} "
                 f"| {c.get('confidence')} | {c.get('update_frequency')} | {note[:140]} |")
    L.append("")
    L.append(f"## Not yet researched ({counts['NOT_RESEARCHED']})\n")
    todo = [n for n, c in sorted(counties.items()) if c.get("research_status") == "NOT_RESEARCHED"]
    acre_todo = [n for n in todo if n in mine]
    L.append(f"{len(acre_todo)} of them hold ACRE parcels and are worked first. "
             f"`cli.py next` gives the queue; the registry is the checkpoint, so a run resumes rather than restarting.\n")
    L.append("Next twenty: " + ", ".join(R.next_counties(counties, 20)) + "\n")
    L.append("<details><summary>All unresearched counties</summary>\n")
    L.append(", ".join(todo) + "\n")
    L.append("</details>\n")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    return path

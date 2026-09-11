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

#!/usr/bin/env python3
"""
validate — the checks a county's run must survive before anything it produced
is allowed to reach a parcel.

THE PRINCIPLE: SUSPICIOUS DATA IS NOT PUBLISHED. A parser reading the wrong
column, a county serving a login page under a data URL, a spreadsheet that
turned every account into a float — each of these produces a file that parses
without raising and is entirely wrong. The only defence is to compare this run
against what the source looked like last time and refuse the ones that moved
in ways a real roll does not move.

Severities:
    FAIL  the run is rejected; the previous snapshot's stamps stay in place
    WARN  the run publishes and the warning travels with it into the QA file
"""
from __future__ import annotations
from datetime import date
from decimal import Decimal

import schema as S

# A roll that loses this much of its record count against the previous run is
# a truncated download or a changed export, not a county whose taxpayers all
# paid at once. 60% is deliberately loose — a real cumulative roll shrinks
# sharply after a big collection month — and it still catches 42,000 -> 17.
COLLAPSE_RATIO = 0.4
# Reject rate above which the parser is reading the wrong file, not meeting a
# few bad rows.
MAX_REJECT_RATE = 0.10
# A match rate below this means the identifier is wrong for this county, and
# publishing it would attach a handful of accidental matches and miss the rest.
MIN_MATCH_RATE = 0.50
# Balances that jump this much against the last run are a units or column
# error far more often than a real change.
BALANCE_JUMP = 10.0


def _sum(records, attr) -> Decimal:
    t = Decimal(0)
    for r in records:
        v = getattr(r, attr, None)
        if v is not None:
            t += v
    return t


def check_run(county: str, records: list, rejects: list, match_report: dict, *,
              previous: dict | None = None, source: dict | None = None,
              this_year: int | None = None, reconciliation: dict | None = None,
              max_age_days: int | None = None, require_year: bool = True,
              require_money: bool = True, kind: str = "delinquent_roll",
              min_match_rate: float | None = MIN_MATCH_RATE) -> dict:
    """Every check, as a QA record with findings. `previous` is the last
    successful run's QA record for this county, or None on a first run.

    `require_year` and `require_money` are on for a roll: a delinquent roll
    that names no tax year or no amount was misread. A tax-sale list (kind
    "sale_list") states neither — it names properties in the foreclosure
    process, not what they owe for which years — so its caller turns both
    off; every other check and the wall run the same for it. `min_match_rate`
    is the floor below which the identifier is judged wrong for the county;
    None leaves that judgement to a caller with better evidence (the sale
    list checks each match against the listing's own point)."""
    this_year = this_year or date.today().year
    source = source or {}
    findings = []
    def fail(msg): findings.append({"severity": "FAIL", "message": msg})
    def warn(msg): findings.append({"severity": "WARN", "message": msg})

    n = len(records)
    # Rows READ: kept, rejected, and those the master roll excluded before
    # matching (which the caller counted on the match report).
    parsed_total = n + len(rejects) + int(match_report.get("excluded_not_real_by_master") or 0)
    qa = {
        "kind": kind,
        "county": county,
        "county_fips": records[0].county_fips if records else None,
        "checked_at": date.today().isoformat(),
        "source_url": source.get("source_url"),
        "source_date": source.get("source_date"),
        "sha256": source.get("sha256"),
        "parser": records[0].parser if records else source.get("parser"),
        "source_record_count": parsed_total,
        "parsed_record_count": n,
        "invalid_record_count": len(rejects),
        "reject_reasons": _top_reasons(rejects),
        "duplicate_count": match_report.get("duplicates", 0),
        "match_rate": match_report.get("match_rate"),
        "attached": match_report.get("attached"),
        "unmatched": match_report.get("unmatched"),
        "ambiguous": match_report.get("ambiguous"),
        "by_match_confidence": match_report.get("by_confidence"),
        "excluded_not_real_by_master": match_report.get("excluded_not_real_by_master", 0),
        "reconciliation": reconciliation,
        "min_tax_year": None, "max_tax_year": None,
        "sum_base_tax": None, "sum_total_due": None,
        "delinquent_records": 0, "deferred_records": 0, "unknown_status_records": 0,
        "findings": findings, "publishable": True,
    }

    findings.extend(reconciliation_findings(reconciliation))
    findings.extend(freshness_findings(source.get("source_date"), max_age_days))

    if n == 0:
        fail("the run produced zero records — a delinquent roll with no accounts is a broken fetch, not an empty county")
        qa["publishable"] = False
        return qa

    years = [r.tax_year for r in records if r.tax_year is not None]
    qa["min_tax_year"], qa["max_tax_year"] = (min(years), max(years)) if years else (None, None)
    qa["sum_base_tax"] = str(_sum(records, "base_tax_due"))
    qa["sum_total_due"] = str(_sum(records, "total_due"))
    qa["delinquent_records"] = sum(1 for r in records if r.is_delinquent())
    qa["deferred_records"] = sum(1 for r in records if r.delinquent_status == S.STATUS_DEFERRED)
    qa["unknown_status_records"] = sum(1 for r in records if r.delinquent_status == S.STATUS_UNKNOWN)

    # -- structural checks -------------------------------------------------
    rate = len(rejects) / parsed_total if parsed_total else 0
    if rate > MAX_REJECT_RATE:
        fail(f"{rate:.0%} of rows were rejected ({len(rejects)} of {parsed_total}) — the parser is reading the wrong columns or the wrong file")
    elif rejects:
        warn(f"{len(rejects)} rows rejected ({rate:.1%})")

    if not years:
        if require_year:
            fail("not one record carries a tax year — the year column is unmapped or unparseable")
    elif len(years) < n * 0.9:
        warn(f"{n - len(years)} of {n} records carry no tax year ({(n - len(years)) / n:.0%})")
    if years and qa["max_tax_year"] > this_year + 1:
        fail(f"a tax year of {qa['max_tax_year']} is in the future — the column is not a tax year")

    if require_money and all(r.total_due is None for r in records) and all(r.base_tax_due is None for r in records):
        fail("no record carries either a base tax or a total due — no money column was mapped")

    neg = sum(1 for r in records if r.total_due is not None and r.total_due < 0)
    if neg > n * 0.05:
        warn(f"{neg} records carry a negative total due — legitimate as credits, but {neg / n:.0%} of the file is a lot")

    # Delinquency must be ASSERTED by the source, not inferred. A run whose
    # records are mostly UNKNOWN parsed fine and established nothing.
    if qa["unknown_status_records"] == n:
        fail("no record could be established as delinquent — the source states no delinquency and the config "
             "does not declare the file to be a delinquent roll; publishing this would infer debt from an unpaid balance")
    elif qa["unknown_status_records"] > n * 0.5:
        warn(f"{qa['unknown_status_records']} of {n} records have no established delinquency and will not reach a parcel")

    # -- matching ----------------------------------------------------------
    mr = match_report.get("match_rate")
    if mr is not None and min_match_rate is not None and mr < min_match_rate:
        fail(f"only {mr:.1%} of records matched a parcel — the account identifier does not line up with this county's apn; "
             f"publishing would attach a few accidental matches and silently drop the rest")
    if match_report.get("ambiguous"):
        warn(f"{match_report['ambiguous']} records matched a key that resolves to more than one parcel and were left unattached")

    # -- against the previous run -----------------------------------------
    if previous:
        # A truncated download is fewer rows READ. Compare rows read where both
        # runs recorded them; a previous run that did not falls back to parsed.
        pn = previous.get("source_record_count") or previous.get("parsed_record_count") or 0
        n_read = qa["source_record_count"] if previous.get("source_record_count") else n
        if pn and n_read < pn * COLLAPSE_RATIO:
            fail(f"record count collapsed from {pn:,} to {n_read:,} ({n_read / pn:.0%} of the last run) — a truncated download or a changed export")
        elif pn and n_read > pn * 5:
            warn(f"record count grew from {pn:,} to {n:,} — check the file is not a multi-year cumulative where a single year was expected")
        pt = previous.get("sum_total_due")
        if pt not in (None, "0") and records and all(r.total_due is None for r in records):
            warn(f"no record carries a total_due under this config; the previous run's total ({Decimal(pt):,.2f}) was read under "
                 f"an earlier mapping and is not compared — the base is")
        elif pt not in (None, "0"):
            try:
                prev_total, cur_total = Decimal(pt), Decimal(qa["sum_total_due"])
                if prev_total > 0 and (cur_total > prev_total * Decimal(BALANCE_JUMP) or cur_total * Decimal(BALANCE_JUMP) < prev_total):
                    fail(f"total balance moved from {prev_total:,.2f} to {cur_total:,.2f} — a factor of "
                         f"{max(cur_total, prev_total) / max(min(cur_total, prev_total), Decimal(1)):,.0f}; that is a units or column change, not collections")
            except Exception:                              # noqa: BLE001 — a previous QA file we cannot read is not a reason to fail today's run
                warn("the previous run's totals could not be compared")
        if previous.get("sha256") and previous["sha256"] == source.get("sha256"):
            warn("the source file is byte-identical to the last run — the county has not republished")

    # -- the wall ----------------------------------------------------------
    leaked = set()
    for r in records[:200]:
        leaked |= S.carries_pii(S.summarise(r.parcel_id or "x", county, r.county_fips, [r]))
    if leaked:
        fail(f"owner identity reached the parcel-level summary: {sorted(leaked)}")

    qa["publishable"] = not any(f["severity"] == "FAIL" for f in findings)
    return qa


def reconciliation_findings(rec: dict | None) -> list:
    """What the county's own control totals say about our reading of its file.

    A MISMATCH IS A FAIL, NOT A WARNING. The reconciler compares the data file
    against the totals record shipped inside the same file, at the byte offsets
    this parser uses. When they disagree, the offsets are wrong — every amount
    in the run is wrong with them — and there is no reading under which
    publishing is the right answer.

    A county that ships no totals gets no finding at all. A county whose config
    DECLARES a reconciler that then finds nothing to reconcile gets a warning,
    because that is either a changed export or a wrong declaration, and both
    want a human.
    """
    if rec is None:
        return []
    if not rec.get("available"):
        return [{"severity": "WARN", "message":
                 f"reconciliation ({rec.get('kind')}) was declared but could not run: {rec.get('note')}"}]
    if rec.get("ok"):
        return []
    if rec.get("partial"):
        # The count reconciled and the money did not, and the reconciler said
        # why that is not a wrong offset. Published, with the discrepancy on
        # the record; never counted as reconciled.
        return [{"severity": "WARN", "message": f"the county's control totals reconcile only in part — {rec.get('note')}"}]
    lines = ", ".join(f"{d['key']} {d['field']} control={d['control']} file={d['data']}"
                      for d in (rec.get("detail") or [])[:3])
    return [{"severity": "FAIL", "message":
             f"the county's own control totals do not reconcile: {rec.get('mismatched')} of "
             f"{rec.get('keys')} groups disagree ({lines}) — the field offsets are wrong, "
             f"and every amount in this run is wrong with them"}]


def freshness_findings(source_date, max_age_days, *, today=None) -> list:
    """Whether the county has published recently enough to be worth believing.

    A source that has stopped moving is the quiet failure this catches: the
    fetch keeps succeeding, the parse keeps passing, and the product keeps
    presenting a year-old snapshot as the county's position. It is a WARNING
    and not a failure because the old file is still true as of its own date,
    which travels with it — but a run that cannot say how old its source is
    gets a warning too, since an unknown age cannot be checked at all.
    """
    if not max_age_days:
        return []
    if not source_date:
        return [{"severity": "WARN", "message":
                 "the run carries no source_date, so its freshness cannot be checked — "
                 "give the county a `latest` block so the date is read from the file the "
                 "county published"}]
    today = today or date.today()
    try:
        y, m, d = (int(x) for x in str(source_date)[:10].split("-"))
        age = (today - date(y, m, d)).days
    except Exception:                                       # noqa: BLE001 — an unreadable date is itself the finding
        return [{"severity": "WARN", "message": f"source_date {source_date!r} is not a date this layer can read"}]
    if age > int(max_age_days):
        return [{"severity": "WARN", "message":
                 f"the source is {age} days old against an expected {max_age_days}-day cadence "
                 f"— the county may have stopped publishing"}]
    return []


def _top_reasons(rejects: list, n: int = 5) -> list:
    from collections import Counter
    c = Counter(str(r.get("reason", "")).split("(")[0].strip() for r in rejects)
    return [{"reason": k, "count": v} for k, v in c.most_common(n)]


def format_findings(qa: dict) -> str:
    if not qa["findings"]:
        return "QA PASS"
    lines = [f"QA {'PASS with warnings' if qa['publishable'] else 'FAIL'}"]
    lines += [f"  [{f['severity']}] {f['message']}" for f in qa["findings"]]
    return "\n".join(lines)

#!/usr/bin/env python3
"""
taxroll_audit — where every source row went, county by county, and what share
of the rows that COULD have become a parcel actually did.
    python3 platform/etl/taxroll_audit.py                  # the statewide table
    python3 platform/etl/taxroll_audit.py --county Bell    # one county
    python3 platform/etl/taxroll_audit.py --queue          # what is worth recovering
    python3 platform/etl/taxroll_audit.py --md platform/docs/taxroll-audit.md

WHY THE HEADLINE NUMBER IS MISLEADING. 2,623,263 of 9,696,934 source rows —
27.1% — never became a record, and stated that way it sounds like a quarter of
the tax roll is being thrown away. It is not. An appraisal roll is not a list
of parcels: it lists every ACCOUNT the district bills, and most of those are
not land. Business personal property, minerals, mobile homes billed
separately from their lot, vehicles — all of them are rows in the same file,
and none of them is a parcel ACRE could show anyone.

So the rate that means anything is measured against an ELIGIBLE denominator:
the rows that are real property and could therefore have become a parcel. By
that measure the loss is small, and what remains is a specific, listable set
of records with missing or unusable identifiers — which is the population
worth working on.

Every row lands in exactly one bucket, because the importer's ledger records
one reason per row it declined and counts every row it kept. The buckets here
are groupings of those reasons, not a re-derivation, so the totals reconcile
to the ledger by construction and any drift is a bug this prints.
"""
from __future__ import annotations
import argparse, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAD = os.path.join(ROOT, "cad_local")
LEDGER = os.path.join(CAD, "taxroll_ledger.json")

# Every reason the importer records, grouped. NOT_A_PARCEL rows are excluded
# from the eligible denominator: the district bills them, ACRE cannot map them.
NOT_A_PARCEL = {
    "not a real or commercial account": "the district bills it, but it is not real property",
    "personal, mineral or auto account, not a parcel": "personal property, minerals or a vehicle",
    "not a real or mobile-home account": "not real property or a mobile home",
    "business personal property, not a parcel": "business personal property",
    "not a real or mobile-home property": "not real property or a mobile home",
    "personal, utility or mineral class, not a parcel": "a personal, utility or mineral state class",
    "a separately-billed mobile home with no geo id":
        "a mobile home the district bills apart from any land, with no geo id to attach it to",
}
NO_IDENTIFIER = {
    "no id in the export's key column": "the row carries no account or geo id at all",
    "no GIS link": "no GIS link on a row that should have one",
    "no account number": "no account number",
    "no QuickRefID": "no QuickRefID",
    "no geo id": "no geo id",
    "the block carries no id": "a report block with no id line",
    "a real or mobile-home account with no geo id": "real property, but the export carries no geo id for it",
}
UNMATCHED = {
    "no legal description of its own in the county file":
        "the export carries no geo id and the legal description matches no single parcel",
}
MALFORMED = {"short line": "the record is shorter than the layout allows"}

GROUPS = (("not a parcel", NOT_A_PARCEL), ("no identifier", NO_IDENTIFIER),
          ("unmatched to a parcel", UNMATCHED), ("malformed", MALFORMED))


def group_of(reason: str) -> str:
    for name, table in GROUPS:
        if reason in table:
            return name
    return "unexplained"


def ledger() -> dict:
    try:
        with open(LEDGER, encoding="utf-8") as fh:
            return (json.load(fh) or {}).get("counties") or {}
    except (OSError, ValueError):
        return {}


def rows(led: dict) -> list:
    """One row per county, with every measurement kept separate.

    Five counts, deliberately not collapsed into one another:
      source_rows        lines in the district's export
      not_a_parcel       rows the district bills that are not land
      eligible           source_rows - not_a_parcel: could have become a parcel
      lost               eligible rows that did not, with the reason
      records            parcel keys emitted (NOT a count of accounts)
      district_accounts  distinct district account ids behind those records
      matched            records that land on a parcel in ACRE's county file
    """
    out = []
    for county, e in sorted(led.items()):
        why = e.get("why_not_keyed") or {}
        buckets = {}
        for reason, n in why.items():
            buckets.setdefault(group_of(reason), {})[reason] = n
        nap = sum(buckets.get("not a parcel", {}).values())
        eligible = e["source_rows"] - nap
        lost = e["rows_not_keyed"] - nap
        out.append({
            "county": county, "source_rows": e["source_rows"], "not_a_parcel": nap,
            "eligible": eligible, "lost": lost,
            "merged": e["rows_merged_into_a_record"], "records": e["records"],
            "multi_account_keys": e.get("keys_with_several_accounts", 0),
            "disputed": e.get("records_with_disputed_fields", 0),
            "buckets": buckets,
            "kept_pct": (100.0 * (eligible - lost) / eligible) if eligible else 0.0,
        })
    return out


def accounts_and_matches(county: str) -> tuple:
    """Read the artifact itself for the two counts the ledger cannot hold:
    distinct district accounts, and records that reach a real parcel."""
    try:
        with open(os.path.join(CAD, f"{county}.taxroll.json"), encoding="utf-8") as fh:
            roll = json.load(fh)
    except (OSError, ValueError):
        return None, None, None
    roll.pop("_meta", None)
    accts = set()
    for r in roll.values():
        a = r.get("acct") if isinstance(r, dict) else None
        if isinstance(a, list):
            accts.update(a)
        elif a:
            accts.add(a)
    sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
    import cadio                                                     # noqa: E402
    p = os.path.join(CAD, f"{county}.json")
    if not os.path.exists(p) and not os.path.exists(p + ".gz"):
        return len(roll), len(accts), None
    keys = {str(k) for k, _ in cadio.iter_records(p)}
    return len(roll), len(accts), sum(1 for k in roll if k in keys)


def table(led: dict, md: bool = False) -> str:
    rs = rows(led)
    tot = {k: sum(r[k] for r in rs) for k in
           ("source_rows", "not_a_parcel", "eligible", "lost", "merged", "records",
            "multi_account_keys", "disputed")}
    lines = []
    head = ("| county | source rows | not a parcel | eligible | lost | kept | records | keys w/ >1 account |"
            if md else f"{'county':<14}{'source':>10}{'not parcel':>12}{'eligible':>10}{'lost':>8}{'kept':>8}{'records':>10}{'multi':>7}")
    lines.append(head)
    if md:
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for r in sorted(rs, key=lambda x: -x["lost"]):
        if md:
            lines.append(f"| {r['county']} | {r['source_rows']:,} | {r['not_a_parcel']:,} | {r['eligible']:,} | "
                         f"{r['lost']:,} | {r['kept_pct']:.2f}% | {r['records']:,} | {r['multi_account_keys']:,} |")
        else:
            lines.append(f"{r['county']:<14}{r['source_rows']:>10,}{r['not_a_parcel']:>12,}{r['eligible']:>10,}"
                         f"{r['lost']:>8,}{r['kept_pct']:>7.2f}%{r['records']:>10,}{r['multi_account_keys']:>7,}")
    kept = 100.0 * (tot["eligible"] - tot["lost"]) / tot["eligible"] if tot["eligible"] else 0
    if md:
        lines.append(f"| **{len(rs)} counties** | **{tot['source_rows']:,}** | **{tot['not_a_parcel']:,}** | "
                     f"**{tot['eligible']:,}** | **{tot['lost']:,}** | **{kept:.2f}%** | **{tot['records']:,}** | "
                     f"**{tot['multi_account_keys']:,}** |")
    else:
        lines.append(f"{'TOTAL ' + str(len(rs)):<14}{tot['source_rows']:>10,}{tot['not_a_parcel']:>12,}"
                     f"{tot['eligible']:>10,}{tot['lost']:>8,}{kept:>7.2f}%{tot['records']:>10,}{tot['multi_account_keys']:>7,}")
    return "\n".join(lines), tot, kept


def reasons(led: dict) -> dict:
    agg = {}
    for e in led.values():
        for reason, n in (e.get("why_not_keyed") or {}).items():
            g = group_of(reason)
            agg.setdefault(g, {}).setdefault(reason, 0)
            agg[g][reason] += n
    return agg


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county")
    ap.add_argument("--queue", action="store_true", help="the recoverable population, biggest first")
    ap.add_argument("--md", help="write the table as markdown to this path")
    a = ap.parse_args()
    led = ledger()
    if not led:
        raise SystemExit("no tax-roll ledger yet — run taxroll_recheck --all --apply")

    if a.county:
        e = led.get(a.county)
        if not e:
            raise SystemExit(f"{a.county} has no ledger entry")
        r = next(x for x in rows({a.county: e}))
        recs, accts, matched = accounts_and_matches(a.county)
        print(f"{a.county}")
        print(f"  source rows                {r['source_rows']:>10,}")
        print(f"  not a parcel (excluded)    {r['not_a_parcel']:>10,}")
        print(f"  ELIGIBLE (real property)   {r['eligible']:>10,}")
        print(f"  lost from eligible         {r['lost']:>10,}   {100 - r['kept_pct']:.2f}%")
        print(f"  merged into a record       {r['merged']:>10,}")
        print(f"  parcel records emitted     {r['records']:>10,}")
        print(f"  distinct district accounts {accts if accts is None else f'{accts:,}':>10}")
        print(f"  records matching a parcel  {matched if matched is None else f'{matched:,}':>10}")
        print(f"  keys with >1 account       {r['multi_account_keys']:>10,}")
        for g, table_ in sorted(r["buckets"].items()):
            print(f"  {g}:")
            for reason, n in sorted(table_.items(), key=lambda kv: -kv[1]):
                print(f"      {n:>9,}  {reason}")
        return

    txt, tot, kept = table(led, md=bool(a.md))
    agg = reasons(led)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write("# Where every tax-roll source row went\n\n")
            fh.write(f"Generated by `platform/etl/taxroll_audit.py --md`. {len(led)} of 59 counties with a "
                     f"roll on disk keep an import ledger; the two that do not are named in the launch gate.\n\n")
            fh.write(f"**{tot['source_rows']:,} source rows.** {tot['not_a_parcel']:,} of them are accounts the "
                     f"district bills that are not land — business personal property, minerals, vehicles, "
                     f"separately-billed mobile homes — so they were never candidates to become a parcel and are "
                     f"excluded from the denominator. Of the **{tot['eligible']:,} eligible** rows, "
                     f"**{tot['lost']:,} ({100 - kept:.2f}%) did not become a record**.\n\n")
            fh.write(txt + "\n\n## Why an eligible row was lost\n\n| reason | rows | group |\n|---|---:|---|\n")
            for g, t in sorted(agg.items()):
                if g == "not a parcel":
                    continue
                for reason, n in sorted(t.items(), key=lambda kv: -kv[1]):
                    fh.write(f"| {reason} | {n:,} | {g} |\n")
            fh.write("\n## Excluded as not a parcel\n\n| reason | rows |\n|---|---:|\n")
            for reason, n in sorted(agg.get("not a parcel", {}).items(), key=lambda kv: -kv[1]):
                fh.write(f"| {reason} | {n:,} |\n")
        print(f"{a.md}: {len(led)} counties, {tot['source_rows']:,} source rows")
        return

    print(txt)
    print(f"\n{tot['source_rows']:,} source rows = {tot['not_a_parcel']:,} not a parcel "
          f"+ {tot['lost']:,} lost from eligible + {tot['merged']:,} merged + {tot['records']:,} records")
    check = tot["not_a_parcel"] + tot["lost"] + tot["merged"] + tot["records"]
    print(f"reconciles: {check:,} == {tot['source_rows']:,}  {'YES' if check == tot['source_rows'] else 'NO'}")
    print(f"\nkept {kept:.2f}% of the {tot['eligible']:,} rows that could have become a parcel")
    for g, t in sorted(agg.items()):
        print(f"\n  {g}: {sum(t.values()):,}")
        for reason, n in sorted(t.items(), key=lambda kv: -kv[1]):
            print(f"      {n:>9,}  {reason}")

    if a.queue:
        print("\nRECOVERY QUEUE — eligible rows that did not become a record, by county")
        q = [r for r in rows(led) if r["lost"]]
        for r in sorted(q, key=lambda x: -x["lost"]):
            worst = max(((n, why) for t in r["buckets"].values() for why, n in t.items()
                         if group_of(why) != "not a parcel"), default=(0, "—"))
            print(f"  {r['county']:<14}{r['lost']:>8,} lost  ({100 - r['kept_pct']:.2f}% of eligible)   {worst[1]}")


if __name__ == "__main__":
    main()

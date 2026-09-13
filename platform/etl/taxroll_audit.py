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


def read_artifact(county: str) -> dict | None:
    """Everything the artifact itself can say about accounts versus parcels.

    The ledger holds neither of the two counts that matter here. It cannot
    hold `district_accounts` for a county imported before that field existed,
    and it can never hold `matched`, which is a fact about ACRE's parcel file
    rather than about the district's export. Both are read back off disk.

    `no_acct_id` is the honest name for a district whose export carries no
    account identifier at all. Reporting that county as "0 district accounts"
    would assert a measurement nobody made: the accounts exist, the file just
    never names them, and the two must not read the same.
    """
    try:
        with open(os.path.join(CAD, f"{county}.taxroll.json"), encoding="utf-8") as fh:
            roll = json.load(fh)
    except (OSError, ValueError):
        return None
    roll.pop("_meta", None)
    accts, several, widest, widest_key, bare = set(), 0, 0, None, 0
    for key, r in roll.items():
        a = r.get("acct") if isinstance(r, dict) else None
        if isinstance(a, list):
            accts.update(a)
            several += 1
            if len(a) > widest:
                widest, widest_key = len(a), key
        elif a:
            accts.add(a)
        else:
            bare += 1
    out = {"records": len(roll), "keys_with_several": several, "widest": widest,
           "widest_key": widest_key, "records_without_acct": bare,
           "district_accounts": (None if bare == len(roll) else len(accts)),
           "no_acct_id": bare == len(roll), "matched": None}
    sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
    import cadio                                                     # noqa: E402
    p = os.path.join(CAD, f"{county}.json")
    if os.path.exists(p) or os.path.exists(p + ".gz"):
        keys = {str(k) for k, _ in cadio.iter_records(p)}
        out["matched"] = sum(1 for k in roll if k in keys)
    return out


def accounts_and_matches(county: str) -> tuple:
    """Back-compatible view of read_artifact: (records, accounts, matched)."""
    a = read_artifact(county)
    return (None, None, None) if a is None else (a["records"], a["district_accounts"], a["matched"])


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


STAGES = ("discovered", "retrieved", "parsed", "reconciled", "matched", "fields", "fresh")


def registry() -> list:
    """Every Texas county and how far this ONE dataset got with it.

    Seven stages, kept apart because they fail for different reasons and a
    single "covered / not covered" hides which: a district whose site we
    cannot even find is a different problem from one whose export downloads
    and then parses into nothing, and both differ again from a county whose
    roll parses cleanly but keys to none of its parcels.

    This is the tax-roll dataset ONLY. ACRE's other layers — parcels, flood,
    slope, roads — have their own coverage and are not mixed in here; a county
    can be complete in every other dataset and absent from this one.
    """
    import yaml
    sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
    import taxroll_sweep as ts                                       # noqa: E402
    with open(os.path.join(ROOT, "data", "taxroll", "sources.yaml"), encoding="utf-8") as fh:
        srcs = (yaml.safe_load(fh) or {}).get("counties") or {}
    try:
        with open(os.path.join(ROOT, "data", "taxroll", "districts.json"), encoding="utf-8") as fh:
            districts = json.load(fh)
    except (OSError, ValueError):
        districts = {}
    sweep = ts.ledger()
    led = ledger()
    shapes = None
    try:
        sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
        import county_shapes                                          # noqa: E402
        shapes = sorted(county_shapes.shapes())
    except Exception:                                                 # noqa: BLE001
        shapes = sorted(set(list(srcs) + list(led)))
    out = []
    for county in shapes:
        e = led.get(county) or {}
        sw = sweep.get(county) or {}
        has_roll = os.path.exists(os.path.join(CAD, f"{county}.taxroll.json"))
        art = read_artifact(county) if has_roll else None
        r = {"county": county,
             "discovered": bool(districts.get(county, {}).get("site") or srcs.get(county)),
             "listed": county in srcs,
             "attempted": county in sweep,
             "retrieved": bool(srcs.get(county)) and sw.get("status") not in (None, "download_failed"),
             "parsed": has_roll,
             "reconciled": county in led,
             "matched": (art or {}).get("matched"),
             "records": (art or {}).get("records"),
             "district_accounts": (art or {}).get("district_accounts"),
             "no_acct_id": bool((art or {}).get("no_acct_id")),
             "widest": (art or {}).get("widest"), "widest_key": (art or {}).get("widest_key"),
             "fields": None, "fresh": None, "blocker": None}
        if has_roll:
            try:
                with open(os.path.join(CAD, f"{county}.taxroll.json"), encoding="utf-8") as fh:
                    meta = (json.load(fh) or {}).get("_meta") or {}
                r["fresh"] = meta.get("as_of")
                known = meta.get("exemptions_known")
                r["fields"] = ("values + exemptions" if known else "values only") if known is not None else None
            except (OSError, ValueError):
                pass
        # A blocker has to name what actually happened. "download failed" on a
        # county nobody ever asked for a file from is a measured-sounding
        # sentence about an event that never occurred, and it hides the real
        # state of 193 counties: no export has been located for them yet.
        if not r["discovered"]:
            r["blocker"] = "no appraisal district site located"
        elif not r["listed"]:
            r["blocker"] = "district site known; no downloadable roll export located yet — never attempted"
        elif not r["attempted"]:
            r["blocker"] = "in the source list; not yet attempted from here"
        elif not r["retrieved"]:
            r["blocker"] = str(sw.get("why") or "the download failed")[:140]
        elif not r["parsed"]:
            r["blocker"] = str(sw.get("why") or "downloaded, then parsed to nothing")[:140]
        elif not r["reconciled"]:
            r["blocker"] = ("the artifact predates the balancing ledger and the district's file no longer "
                            "downloads, so what that import dropped stays unmeasured")
        elif r["no_acct_id"]:
            r["blocker"] = "the export carries no account identifier, so accounts cannot be told from parcels here"
        out.append(r)
    return out


def write_registry(path: str) -> tuple:
    rs = registry()
    n = len(rs)
    got = lambda k: sum(1 for r in rs if r[k])
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# Tax-roll coverage, county by county\n\n")
        fh.write("Generated by `platform/etl/taxroll_audit.py --registry`. **This table is the tax-roll "
                 "dataset only.** ACRE's other layers — the parcel base, flood, slope, roads, soils — have "
                 "their own coverage; a county complete everywhere else can be absent here, and the two must "
                 "not be read as one number.\n\n")
        fh.write("Eight stages, kept apart because they fail for different reasons. A single "
                 "covered/not-covered column would hide which: a district whose export we have never located "
                 "is a different problem from one whose file downloads and parses into nothing, and both "
                 "differ again from a roll that parses cleanly and keys to none of its parcels.\n\n"
                 "| stage | what it means |\n|---|---|\n"
                 "| discovered | an appraisal district site for the county has been located |\n"
                 "| listed | a specific downloadable roll export has been identified and recorded |\n"
                 "| retrieved | that file downloads from here |\n"
                 "| parsed | a reader understands it and wrote an artifact |\n"
                 "| reconciled | the import kept books that balance (source rows = kept + dropped, with reasons) |\n"
                 "| matched | records that land on a parcel in ACRE's own county file |\n"
                 "| fields | what the export actually carries |\n"
                 "| fresh | the date on the district's file |\n\n")
        fh.write(f"**{got('discovered')} of {n} counties discovered · {got('listed')} with an export located · "
                 f"{got('retrieved')} retrieved · {got('parsed')} parsed · {got('reconciled')} reconciled.**\n\n")
        fh.write("The gap between *discovered* and *listed* is the honest shape of this dataset: for most "
                 "Texas counties we know the district exists and have not yet found a bulk export to ask for. "
                 "Those counties are not failures — nothing was attempted for them, and the blocker column "
                 "says so rather than claiming a download that never ran.\n\n")
        acct = [r for r in rs if r["district_accounts"] is not None]
        wider = [r for r in acct if r["district_accounts"] > r["records"]]
        none = [r for r in rs if r["records"] is not None and r["district_accounts"] is None]
        fh.write(f"**Accounts are not parcels.** Of the {len(acct) + len(none)} counties with an "
                 f"artifact, {len(wider)} publish more district accounts than there are parcel records "
                 f"behind them — that surplus is real co-tenancy and undivided interest, and no value of "
                 f"theirs is ever summed. {len(none)} carry no account identifier at all; they are shown as "
                 f"*not carried*, never as zero.\n\n")
        fh.write("| county | discovered | listed | retrieved | parsed | reconciled | records | district accounts | "
                 "matched | widest key | fields | fresh | blocker |"
                 "\n|---|:-:|:-:|:-:|:-:|:-:|---:|---:|---:|---:|---|---|---|\n")
        y = lambda b: "yes" if b else "—"
        num = lambda v: f"{v:,}" if isinstance(v, int) else "—"
        for r in rs:
            flags = f"| {r['county']} | {y(r['discovered'])} | {y(r['listed'])} | {y(r['retrieved'])} | " \
                    f"{y(r['parsed'])} | {y(r['reconciled'])} |"
            if r["records"] is None:
                fh.write(flags + f" — | — | — | — | — | — | {r['blocker'] or ''} |\n")
                continue
            accts = "not carried" if r["district_accounts"] is None else f"{r['district_accounts']:,}"
            widest = f"{r['widest']:,}" if r.get("widest") else "1"
            fh.write(flags + f" {num(r['records'])} | {accts} | {num(r['matched'])} | {widest} | "
                             f"{r['fields'] or '—'} | {r['fresh'] or '—'} | {r['blocker'] or ''} |\n")
        fh.write("\n*widest key* is the most district accounts found behind any one parcel key in that "
                 "county. A large number is not an error in the import — every account is kept and nothing "
                 "is summed — but it does mean the district's own key is coarser than a parcel there, and "
                 "those counties head the remediation queue.\n")
    return n, {k: got(k) for k in ("discovered", "listed", "retrieved", "parsed", "reconciled")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--county")
    ap.add_argument("--queue", action="store_true", help="the recoverable population, biggest first")
    ap.add_argument("--md", help="write the table as markdown to this path")
    ap.add_argument("--registry", help="write the 254-county coverage registry to this path")
    a = ap.parse_args()
    if a.registry:
        n, got = write_registry(a.registry)
        print(f"{a.registry}: {n} counties — " + ", ".join(f"{k} {v}" for k, v in got.items()))
        return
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

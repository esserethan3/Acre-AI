#!/usr/bin/env python3
"""taxroll_evidence — the durable record of what was repaired, from which bytes,
through which index, and what a customer can now see.

    python3 platform/etl/taxroll_evidence.py --write platform/docs/taxroll-evidence.md

WHY THIS FILE EXISTS. "The books balance" is a weaker claim than it sounds. The
import's own reconciliation is computed by the same accumulator that produced
the numbers: it catches an accounting slip inside the import and nothing else.
It cannot notice that a reader took the wrong column, that an artifact never
reached the index, or that a customer is still being shown last week's figure.
Those need a check that does not share a code path with the thing it is
checking, and this file keeps the two kinds visibly apart — every check below
is labelled CONSISTENCY or SOURCE-GROUNDED, and a page of green consistency
checks is not evidence that the repair reached anyone.

Nothing here names an owner, an address, a situs or a legal description; the
evidence is counts, digests and dates.
"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAD = os.path.join(ROOT, "cad_local")
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))

CONSISTENCY = "consistency"          # derived from the same accumulator as the numbers it checks
GROUNDED = "source-grounded"         # read back independently, or against something the import never touched


def git(*args: str) -> str:
    try:
        return subprocess.run(("git",) + args, cwd=ROOT, capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def revision() -> dict:
    dirty = [ln[3:] for ln in git("status", "--porcelain").splitlines()]
    return {"commit": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
            "subject": git("log", "-1", "--pretty=%s"), "dirty": dirty}


def inputs() -> list:
    """Every county's roll and how firmly its source bytes can be identified."""
    try:
        with open(os.path.join(CAD, "taxroll_ledger.json"), encoding="utf-8") as fh:
            led = (json.load(fh) or {}).get("counties") or {}
    except (OSError, ValueError):
        led = {}
    out = []
    for county, e in sorted(led.items()):
        art = os.path.join(CAD, f"{county}.taxroll.json")
        meta = {}
        try:
            with open(art, encoding="utf-8") as fh:
                meta = (json.load(fh) or {}).get("_meta") or {}
        except (OSError, ValueError):
            pass
        out.append({"county": county, "source": e.get("source"), "as_of": meta.get("as_of"),
                    "district": meta.get("district"), "imported": e.get("imported"),
                    "sha256": e.get("source_sha256"), "bytes": e.get("source_bytes"),
                    "source_rows": e.get("source_rows"), "records": e.get("records")})
    return out


def index_state() -> dict:
    """The index a customer's search actually reads, and whether it is behind the rolls."""
    meta_path = os.path.join(CAD, "index", ".meta.json")
    try:
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh) or {}
    except (OSError, ValueError):
        meta = {}
    counties = meta.get("counties") if isinstance(meta.get("counties"), dict) else meta
    rows = sum((v or {}).get("rows", 0) for v in counties.values() if isinstance(v, dict))
    behind = []
    for name in sorted(os.listdir(CAD)):
        if not name.endswith(".taxroll.json"):
            continue
        county = name[: -len(".taxroll.json")]
        cf = os.path.join(CAD, f"{county}.json")
        cf = cf if os.path.exists(cf) else cf + ".gz"
        ix = os.path.join(CAD, "index", f"{county}.parquet")
        if not os.path.exists(cf) or not os.path.exists(ix):
            continue
        if os.path.getmtime(cf) > os.path.getmtime(ix):
            behind.append(county)
    return {"counties": sum(1 for v in counties.values() if isinstance(v, dict)), "rows": rows,
            "built": time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(meta_path)))
            if os.path.exists(meta_path) else None,
            "counties_behind_their_roll": behind}


def checks() -> list:
    """Every check that was run, what it can prove, and what it cannot."""
    out = []

    def add(name, kind, ok, detail):
        out.append({"check": name, "kind": kind, "pass": bool(ok), "detail": detail})

    try:
        with open(os.path.join(CAD, "taxroll_ledger.json"), encoding="utf-8") as fh:
            led = (json.load(fh) or {}).get("counties") or {}
    except (OSError, ValueError):
        led = {}

    bad = [c for c, e in led.items()
           if e["rows_merged_into_a_record"] + e["records"] != e["keyed_rows"]
           or e["keyed_rows"] + e["rows_not_keyed"] != e["source_rows"]]
    add("the import's books balance in every county", CONSISTENCY, not bad,
        f"{len(led)} county ledger(s); {len(bad) or 'none'} out of balance. Computed by the same "
        f"accumulator that produced the records, so it catches an accounting slip in the import and "
        f"nothing about whether the import read the district's file correctly.")

    disk_bad, recs_on_disk = [], 0
    for county, e in sorted(led.items()):
        try:
            with open(os.path.join(CAD, f"{county}.taxroll.json"), encoding="utf-8") as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            disk_bad.append(f"{county}: unreadable"); continue
        meta = d.pop("_meta", {})
        recs_on_disk += len(d)
        if len(d) != e["records"]:
            disk_bad.append(f"{county}: {e['records']:,} claimed, {len(d):,} on disk")
        if meta.get("parcel_records") not in (None, len(d)):
            disk_bad.append(f"{county}: meta.parcel_records {meta.get('parcel_records'):,} != {len(d):,}")
    add("every record the ledger claims is on disk", GROUNDED, not disk_bad,
        f"{recs_on_disk:,} records counted by re-reading all {len(led)} artifacts with a different code "
        f"path than the one that wrote them; {len(disk_bad) or 'no'} disagreement(s).")

    ident = [c for c, e in sorted(led.items()) if e.get("source_sha256")]
    weak = [c for c, e in sorted(led.items())
            if not e.get("source_sha256") and (e.get("source_bytes") or e.get("source_name"))]
    # The check that can actually be gated is not "everything is proven" — a
    # statewide re-download cannot be conjured — but "nothing claims proof it
    # does not have". A filename and a printed roll date are not an identity:
    # two downloads a fortnight apart share both, and a district may correct a
    # file in place without renaming it. So a county either carries a digest of
    # the bytes it read or is marked unprovable, and the count of unprovable
    # ones is the open gap, stated rather than papered over.
    add("provenance is either proven by digest or marked unprovable — never inferred from a filename",
        GROUNDED, not weak,
        f"{len(ident)} of {len(led)} counties carry a sha256 of the bytes they were built from; "
        f"{len(led) - len(ident)} predate digest recording and are shown as *not retained*. "
        f"{len(weak) or 'No'} county asserts a partial identifier in place of a digest. "
        f"The sweep deletes a district's export after reading it, so for those imports the bytes are "
        f"gone and attribution to a code change CANNOT be proven; the gap closes one county at a time "
        f"as each is re-imported.")

    ix = index_state()
    add("the corrected rolls have reached the index customers read", GROUNDED,
        not ix["counties_behind_their_roll"],
        f"{ix['counties']} counties, {ix['rows']:,} rows, built {ix['built']}. "
        + ("Every county file is at or ahead of its index."
           if not ix["counties_behind_their_roll"] else
           f"{len(ix['counties_behind_their_roll'])} county file(s) are NEWER than their index — the "
           f"repair has not reached a customer's search for: "
           f"{', '.join(ix['counties_behind_their_roll'][:8])}."))
    return out


def render(path: str) -> dict:
    rev, ins, ix, ch = revision(), inputs(), index_state(), checks()
    with_digest = [i for i in ins if i["sha256"]]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("# Tax-roll repair: the evidence\n\n")
        fh.write("Generated by `platform/etl/taxroll_evidence.py --write`. Counts, digests and dates "
                 "only — no owner, address, situs or legal description appears here.\n\n")
        fh.write("## The revision this was measured on\n\n")
        fh.write(f"- commit `{rev['commit'][:12]}` on `{rev['branch']}` — {rev['subject']}\n")
        tree = "clean" if not rev["dirty"] else f"{len(rev['dirty'])} uncommitted path(s)"
        fh.write(f"- working tree: {tree}\n\n")
        fh.write("## What a check can and cannot prove\n\n")
        fh.write("Two kinds of check appear below and they are not interchangeable.\n\n"
                 "**Consistency** checks are computed from the same accumulator that produced the "
                 "numbers. They catch an accounting slip inside the import — a row counted twice, a "
                 "record dropped without a reason — and they are worth having: one of them is what "
                 "caught the first reconciliation error in this work. But they share a code path with "
                 "the thing they check, so they can be green while a reader takes the wrong column, "
                 "while an artifact never reaches the index, or while a customer is still shown a "
                 "figure the district has withdrawn.\n\n"
                 "**Source-grounded** checks read something the import did not write: the artifact "
                 "re-read off disk by a different path, the county's own parcel file, the index a "
                 "search actually queries, the sentence rendered on the page. Only these can say the "
                 "repair reached anyone.\n\n")
        fh.write("| check | kind | result | what it means |\n|---|---|:-:|---|\n")
        for c in ch:
            fh.write(f"| {c['check']} | {c['kind']} | {'pass' if c['pass'] else 'FAIL'} | {c['detail']} |\n")
        fh.write("\n## The index customers read\n\n")
        fh.write(f"- {ix['counties']} counties, {ix['rows']:,} rows, built {ix['built']}\n")
        fh.write(f"- counties whose roll is newer than their index: "
                 f"{len(ix['counties_behind_their_roll']) or 'none'}\n\n")
        fh.write("## Source inputs\n\n")
        fh.write(f"{len(ins)} counties carry a balancing ledger. {len(with_digest)} of them record a "
                 f"sha256 of the bytes they were built from.\n\n")
        if len(with_digest) < len(ins):
            fh.write("> **Attribution that cannot be proven.** The sweep deletes a district's export "
                     "once it has been read, and digests were not recorded before this change. For the "
                     f"{len(ins) - len(with_digest)} counties without one, no later run can establish "
                     "which bytes the artifact came from. A matching filename and a matching printed "
                     "roll date are not sufficient: two downloads a fortnight apart share both, and a "
                     "district may correct a file in place without renaming it. Those counties are "
                     "listed below with their digest column empty, and that emptiness is the finding — "
                     "it is not filled in with a weaker identifier.\n\n")
        fh.write("| county | district file | roll as of | imported | source rows | records | sha256 |\n"
                 "|---|---|---|---|---:|---:|---|\n")
        for i in ins:
            sha = f"`{i['sha256'][:16]}…`" if i["sha256"] else "*not retained*"
            src = (i["source"] or "—")
            fh.write(f"| {i['county']} | {src[:60]} | {i['as_of'] or '—'} | {i['imported'] or '—'} | "
                     f"{i['source_rows']:,} | {i['records']:,} | {sha} |\n"
                     if isinstance(i["source_rows"], int) else
                     f"| {i['county']} | {src[:60]} | {i['as_of'] or '—'} | {i['imported'] or '—'} | — | — | {sha} |\n")
    return {"checks": ch, "index": ix, "counties": len(ins), "with_digest": len(with_digest)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write", default=os.path.join(ROOT, "platform", "docs", "taxroll-evidence.md"))
    a = ap.parse_args()
    r = render(a.write)
    failed = [c for c in r["checks"] if not c["pass"]]
    print(f"{a.write}: {r['counties']} counties, {r['with_digest']} with a source digest; "
          f"{len(r['checks']) - len(failed)}/{len(r['checks'])} checks pass")
    for c in r["checks"]:
        print(f"   [{'PASS' if c['pass'] else 'FAIL'}] ({c['kind']}) {c['check']}")
        if not c["pass"]:
            print(f"          {c['detail']}")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()

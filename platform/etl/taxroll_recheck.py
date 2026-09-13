#!/usr/bin/env python3
"""
taxroll_recheck — re-import every county's roll from the district's own
published export and say what the old import lost.
    python3 platform/etl/taxroll_recheck.py --all [--only Johnson,Bell] [--apply]
    python3 platform/etl/taxroll_recheck.py --report

WHY THIS EXISTS. The roll files on disk were written by an importer that
ended `out[key] = _rec(...)` and then reported `accounts = n` where n counted
the rows it had just overwritten. Four counties' artifacts disagree with
their own metadata by 2,764 accounts, which is how the defect was found — but
six of the thirteen readers were silently keep-first instead, and THEIR books
balanced by construction while they dropped rows just the same. Those counties
cannot be measured by reading the artifact: the only way to know what an
import dropped is to run it again and count.

So this downloads each district's export afresh, reads it with the repaired
importer, and compares record by record against what is on disk. Without
--apply it writes nothing to production: it is a measurement, and a
measurement that changes the thing it measures is not one. The scratch import
keeps its own ledger beside its own output, so production's ledger stays a
record of production.

With --apply a county whose records actually changed is promoted — the new
artifact written, taxroll_bulk re-run over it — and a county whose records
come out identical is left alone, because re-stamping 7.3M parcels to write
the same values would be a statewide rebuild bought with nothing.

The download is deleted after each county. One at a time: the largest exports
unpack to gigabytes and the disk is not large.
"""
from __future__ import annotations
import argparse, json, os, shutil, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl")); sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import taxroll_import as ti                                        # noqa: E402
import taxroll_sweep as ts                                         # noqa: E402
import taxroll_bulk as tb                                          # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
REPORT = os.path.join(CAD, "taxroll_recheck.json")
PROVENANCE = ("acct", "accounts", "note")      # fields the repair adds; not a change in what the roll says


def body(rec: dict) -> dict:
    """A record's claims, without the provenance the repair added — so a county
    that comes out saying exactly what it said before reads as unchanged."""
    return {k: v for k, v in rec.items() if k not in PROVENANCE}


def compare(new: dict, county: str, meta: dict, cad_dir: str = CAD) -> dict:
    """What the repaired import says that the artifact on disk does not.

    `source` and `as_of` travel with the answer because a district that has
    republished its roll since the artifact was written will show added and
    removed records that have nothing to do with this repair. Attributing a
    new roll vintage to a code change would be exactly the kind of tidy,
    wrong story this work exists to avoid.
    """
    path = os.path.join(cad_dir, f"{county}.taxroll.json")
    try:
        with open(path, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        return {"old": None}
    oldmeta = old.pop("_meta", {})
    added = [k for k in new if k not in old]
    gone = [k for k in old if k not in new]
    changed = [k for k in new if k in old and body(new[k]) != body(old[k])]
    lost_money = sum(1 for k in changed if "mkt" in old[k] and "mkt" not in new[k])
    return {"old_records": len(old), "old_meta_accounts": oldmeta.get("accounts"),
            "old_as_of": oldmeta.get("as_of"), "new_as_of": meta.get("as_of"),
            "old_source": oldmeta.get("source"), "new_source": meta.get("source"),
            "same_vintage": (oldmeta.get("as_of") == meta.get("as_of")
                             and oldmeta.get("source") == meta.get("source")),
            "new_records": len(new), "added": len(added), "removed": len(gone), "changed": len(changed),
            "now_unknown_market_value": lost_money,
            "example_changed": [{"key": k, "old": old[k], "new": new[k]} for k in changed[:2]]}


def one(county: str, src: dict, apply: bool, workroot: str) -> dict:
    """Download, re-read, compare. Promotes only with --apply, only if changed."""
    t0 = time.time()
    scratch = os.path.join(workroot, county.replace(" ", "_"))
    os.makedirs(scratch, exist_ok=True)
    try:
        # taxroll_sweep.one does the download-and-read; point its output at the
        # scratch directory so nothing here can touch a production artifact.
        res = ts.one(county, src, cad_dir=scratch, keep=False, keys_dir=CAD, stamp=False)
        if res.get("status") not in ("ok", "keys_do_not_match"):
            return dict(res, secs=round(time.time() - t0))
        made = os.path.join(scratch, f"{county}.taxroll.json")
        if not os.path.exists(made):
            return {"status": res.get("status", "not_written"), "why": res.get("why", "no artifact written"),
                    "secs": round(time.time() - t0)}
        with open(made, encoding="utf-8") as fh:
            new = json.load(fh)
        meta = new.pop("_meta", {})
        led = meta.get("ledger") or {}
        out = {"status": "ok", "district": res.get("district"), "ledger": led,
               "compare": compare(new, county, meta), "secs": round(time.time() - t0)}
        cp = out["compare"]
        moved = bool(cp.get("added") or cp.get("removed") or cp.get("changed"))
        # A county whose records come out identical can still be carrying an
        # artifact that cannot prove its own books: Bastrop, Bell and Smith are
        # byte-identical in every record and their metadata still reports the
        # SOURCE ROW count, which is the original discrepancy. Rewriting the
        # artifact fixes that and writes the ledger; re-stamping 7.3M parcels
        # with values identical to the ones already there would not.
        unprovable = (cp.get("old_meta_accounts") is not None
                      and cp.get("old_meta_accounts") != cp.get("old_records")) or not _ledgered(county)
        if apply and cp.get("old_records") is not None and (moved or unprovable):
            ti.write(county, new, meta)
            out["applied"] = True
            if moved:
                out["stamped"] = tb.run(county)
            else:
                out["stamped"] = {"status": "skipped",
                                  "why": "every record is identical; the artifact and its ledger were "
                                         "rewritten, the parcels were not re-stamped"}
        return out
    except Exception as e:                                          # noqa: BLE001 — one county must not stop the sweep
        return {"status": "failed", "why": f"{type(e).__name__}: {str(e)[:240]}", "secs": round(time.time() - t0)}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _ledgered(county: str) -> bool:
    """Does this county's import already keep books the gate can read?"""
    try:
        with open(os.path.join(CAD, "taxroll_ledger.json"), encoding="utf-8") as fh:
            return county in ((json.load(fh) or {}).get("counties") or {})
    except (OSError, ValueError):
        return False


def load() -> dict:
    try:
        with open(REPORT, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save(rep: dict) -> None:
    tmp = REPORT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1, sort_keys=True)
    os.replace(tmp, REPORT)


def summarise(rep: dict) -> None:
    ok = {c: e for c, e in rep.items() if e.get("status") == "ok" and e.get("ledger")}
    rows = sum(e["ledger"]["source_rows"] for e in ok.values())
    recs = sum(e["ledger"]["records"] for e in ok.values())
    merged = sum(e["ledger"]["rows_merged_into_a_record"] for e in ok.values())
    notkeyed = sum(e["ledger"]["rows_not_keyed"] for e in ok.values())
    multi = sum(e["ledger"]["keys_with_several_accounts"] for e in ok.values())
    disp = sum(e["ledger"]["records_with_disputed_fields"] for e in ok.values())
    print(f"\n{len(ok)} county roll(s) re-read from the district's own export")
    print(f"  {rows:,} source rows = {notkeyed:,} not keyed + {merged:,} merged into a record + {recs:,} records")
    print(f"  {multi:,} parcel key(s) carry several district accounts; {disp:,} record(s) left a disputed field unknown")
    moved = {c: e for c, e in ok.items() if e.get("compare", {}).get("changed") or e.get("compare", {}).get("added")
             or e.get("compare", {}).get("removed")}
    fresh = {c for c, e in moved.items() if e["compare"].get("same_vintage") is False}
    print(f"  {len(moved)} county artifact(s) actually change; {len(ok) - len(moved)} come out identical")
    if fresh:
        print(f"  of those, {len(fresh)} read a NEWER roll than the artifact on disk, so their differences "
              f"are the district's republication as well as this repair: {', '.join(sorted(fresh))}")
    for c, e in sorted(moved.items(), key=lambda kv: -(kv[1]["compare"]["changed"] + kv[1]["compare"]["added"])):
        cp = e["compare"]
        print(f"    {c:<14} +{cp['added']:,} -{cp['removed']:,} ~{cp['changed']:,}"
              f"  (market value now unknown on {cp['now_unknown_market_value']:,})"
              + ("" if cp.get("same_vintage") else f"  [roll {cp.get('old_as_of')} -> {cp.get('new_as_of')}]")
              + ("  APPLIED" if e.get("applied") else ""))
    bad = {c: e for c, e in rep.items() if e.get("status") not in ("ok",)}
    if bad:
        print(f"  {len(bad)} county roll(s) could not be re-read: "
              + ", ".join(f"{c} ({e.get('status')})" for c, e in sorted(bad.items())[:8]))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--only", help="comma-separated county names")
    ap.add_argument("--apply", action="store_true", help="promote a county whose records actually changed")
    ap.add_argument("--report", action="store_true", help="summarise what has been measured so far")
    ap.add_argument("--redo", action="store_true", help="re-measure counties already in the report")
    ap.add_argument("--workdir", default=os.path.join(CAD, "src", "recheck"))
    a = ap.parse_args()
    rep = load()
    if a.report:
        summarise(rep); return
    srcs = ts.sources()
    want = [c.strip() for c in a.only.split(",")] if a.only else (
        sorted(c for c in srcs if os.path.exists(os.path.join(CAD, f"{c}.taxroll.json"))) if a.all else [])
    if not want:
        ap.error("--all or --only")
    os.makedirs(a.workdir, exist_ok=True)
    for i, county in enumerate(want, 1):
        if county in rep and not a.redo and rep[county].get("status") == "ok":
            continue
        print(f"[{i}/{len(want)}] {county} …", flush=True)
        rep[county] = one(county, srcs[county], a.apply, a.workdir)
        e = rep[county]
        if e.get("status") == "ok":
            led, cp = e["ledger"], e["compare"]
            print(f"    {led['source_rows']:,} rows -> {led['records']:,} records "
                  f"({led['rows_merged_into_a_record']:,} merged, {led['rows_not_keyed']:,} not keyed); "
                  f"vs disk: +{cp.get('added', 0):,} -{cp.get('removed', 0):,} ~{cp.get('changed', 0):,}"
                  + ("  APPLIED" if e.get("applied") else "") + f"  ({e['secs']}s)", flush=True)
        else:
            print(f"    {e.get('status')}: {str(e.get('why'))[:120]}  ({e.get('secs')}s)", flush=True)
        save(rep)
    summarise(rep)


if __name__ == "__main__":
    main()

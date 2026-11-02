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
import jobrun                                                      # noqa: E402

CAD = os.path.join(ROOT, "cad_local")
REPORT = os.path.join(CAD, "taxroll_recheck.json")
PROVENANCE = ("acct", "accounts", "note")      # fields the repair adds; not a change in what the roll says
MAX_TRIES = 3                                  # bounded: a district that refuses three times is blocked, not retried forever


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
    """Download, re-read, compare. Promotes only with --apply, only if changed.

    The county is held for the duration. Two runs rewriting one county's roll,
    its ledger and its parcel file at the same time would interleave two
    correct answers into one wrong one, and neither would know."""
    t0 = time.time()
    scratch = os.path.join(workroot, county.replace(" ", "_"))
    os.makedirs(scratch, exist_ok=True)
    try:
        with jobrun.lock_unit(f"taxroll-{county}"):
            return _read_and_maybe_apply(county, src, apply, scratch, t0)
    except jobrun.Held as e:
        return {"status": "blocked", "why": f"another writer holds this county ({e})",
                "secs": round(time.time() - t0)}
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _read_and_maybe_apply(county: str, src: dict, apply: bool, scratch: str, t0: float) -> dict:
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
        # A third reason to promote, and the one the reader-order fix needed:
        # the records can come out identical while the ACCOUNTING of what was
        # dropped changes. Midland's 14,879 rows "with no id in the export's key
        # column" were really 8,923 personal-property accounts and 5,946 mobile
        # homes — the same records either way, a different and truthful reason.
        # If the ledger is not rewritten, the audit keeps quoting the old reason
        # and the queue keeps listing recoverable rows that are not recoverable.
        accounting = _accounting_differs(county, led)
        if apply and cp.get("old_records") is not None and (moved or unprovable or accounting):
            ti.write(county, new, meta)
            out["applied"] = True
            if moved:
                out["stamped"] = tb.run(county)
            else:
                out["stamped"] = {"status": "skipped",
                                  "why": "every record is identical; the artifact and its ledger were "
                                         "rewritten, the parcels were not re-stamped"}
            if accounting and not moved:
                out["reaccounted"] = True
        return out
    except Exception as e:                                          # noqa: BLE001 — one county must not stop the sweep
        return {"status": "failed", "why": f"{type(e).__name__}: {str(e)[:240]}", "secs": round(time.time() - t0)}


def _accounting_differs(county: str, led: dict) -> bool:
    """Has this import changed WHY rows were dropped, or how many, or what bytes
    it read — even though every record came out the same?"""
    try:
        with open(os.path.join(CAD, "taxroll_ledger.json"), encoding="utf-8") as fh:
            old = ((json.load(fh) or {}).get("counties") or {}).get(county)
    except (OSError, ValueError):
        return True
    if not old:
        return True
    for k in ("source_rows", "keyed_rows", "rows_not_keyed", "rows_merged_into_a_record",
              "district_accounts", "keys_with_several_accounts", "records_with_disputed_fields"):
        if old.get(k) != led.get(k):
            return True
    return (old.get("why_not_keyed") or {}) != (led.get("why_not_keyed") or {})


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
    ap.add_argument("--run-id", dest="run_id", help="resume a previous run: its completed counties are not redone")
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
    todo = [c for c in want if a.redo or rep.get(c, {}).get("status") != "ok"]
    run = jobrun.Run("taxroll_recheck" + ("-apply" if a.apply else ""), run_id=a.run_id,
                     total=len(todo), outputs=(REPORT, os.path.join(CAD, "taxroll_ledger.json")))
    done_already = set(run.done_units())
    print(f"run {run.id}  ({len(todo)} county/counties"
          + (f", resuming past {len(done_already)} already finished" if done_already else "") + ")", flush=True)
    failed = []
    for i, county in enumerate(want, 1):
        if county in rep and not a.redo and rep[county].get("status") == "ok":
            continue
        if county in done_already:
            continue                       # a completed checkpoint is never redone on resume
        run.stage(f"reading {county}")
        print(f"[{i}/{len(want)}] {county} …", flush=True)
        for attempt in range(1, MAX_TRIES + 1):
            rep[county] = one(county, srcs[county], a.apply, a.workdir)
            # Retry what might be different next time, not what will not be.
            # The downloader already retries three times inside itself, so a
            # district that has said no three times gets nothing by being asked
            # three more; Williamson cost six minutes of a bounded retry budget
            # producing the same answer. A format we cannot read and keys that
            # do not match are settled facts about the file too.
            if attempt == MAX_TRIES or rep[county].get("status") in (
                    "ok", "blocked", "download_failed", "unknown_format", "keys_do_not_match"):
                break
            n = run.retry(county)
            print(f"    attempt {attempt} failed ({str(rep[county].get('why'))[:60]}); "
                  f"retrying ({n}/{MAX_TRIES})", flush=True)
            time.sleep(min(30 * attempt, 120))
        e = rep[county]
        if e.get("status") == "ok":
            run.completed(county, checkpoint=os.path.join(CAD, f"{county}.taxroll.json"))
        elif e.get("status") in ("blocked", "download_failed", "unknown_format", "keys_do_not_match"):
            run.blocked(county, f"{e.get('status')}: {str(e.get('why'))[:200]}")
        else:
            failed.append(county); run.beat()
        if e.get("status") == "ok":
            led, cp = e["ledger"], e["compare"]
            print(f"    {led['source_rows']:,} rows -> {led['records']:,} records "
                  f"({led['rows_merged_into_a_record']:,} merged, {led['rows_not_keyed']:,} not keyed); "
                  f"vs disk: +{cp.get('added', 0):,} -{cp.get('removed', 0):,} ~{cp.get('changed', 0):,}"
                  + ("  APPLIED" if e.get("applied") else "") + f"  ({e['secs']}s)", flush=True)
        else:
            print(f"    {e.get('status')}: {str(e.get('why'))[:120]}  ({e.get('secs')}s)", flush=True)
        save(rep)

    def outputs_are_usable() -> tuple:
        """Terminal success has to mean the artifacts are good, not that the
        loop reached its end: a run that wrote an unbalanced ledger has failed
        however cleanly it exited."""
        try:
            with open(os.path.join(CAD, "taxroll_ledger.json"), encoding="utf-8") as fh:
                led = (json.load(fh) or {}).get("counties") or {}
        except (OSError, ValueError) as err:
            return False, f"the ledger is unreadable: {err}"
        bad = [c for c, x in led.items()
               if x.get("rows_merged_into_a_record", 0) + x.get("records", 0) != x.get("keyed_rows")
               or x.get("keyed_rows", 0) + x.get("rows_not_keyed", 0) != x.get("source_rows")]
        if bad:
            return False, f"{len(bad)} county ledger(s) do not balance: {', '.join(bad[:3])}"
        return True, f"{len(led)} county ledger(s) balance"

    state = run.finish(ok=not failed, exit_code=1 if failed else 0,
                       why=f"{len(failed)} county/counties failed: {', '.join(failed[:4])}" if failed else None,
                       validate=outputs_are_usable)
    print(f"\nrun {run.id}: {state.upper()}")
    summarise(rep)
    raise SystemExit(0 if state == jobrun.SUCCEEDED else 1)


if __name__ == "__main__":
    main()

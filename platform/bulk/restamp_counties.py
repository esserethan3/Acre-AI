#!/usr/bin/env python3
"""
restamp_counties — re-run chosen stamping passes over chosen counties and
rebuild each county's index entry, resumably, never leaving a county half
written.

    python3 platform/bulk/restamp_counties.py --passes designations ccn [--counties C ...] [--run ID]
    python3 platform/bulk/restamp_counties.py --status --run ID

Used when an overlay changes under stamps already written — the full-precision
rebuild of the Edwards, PGMA, aquifer and CCN layers on 2026-09-23 — so the
county files and the criteria index say what the corrected layers say.

PER COUNTY: count the records; run each pass; count again (a pass that loses a
record fails the county); rebuild the county's index parquet from the file now
on disk; update the index build record. A county whose file fits beside itself
on the repository disk (with a margin) is stamped in place — every pass writes
through cadio, temp file beside the target and rename, so a reader sees the old
file or the new, never a torn one. A county too large for that is worked in RAM
scratch (/dev/shm): copied, stamped, verified, then swapped in — the old file
removed and the verified one copied under a temp name and renamed, its checksum
compared — the method the ten-county district re-stamp used. A county that
fails keeps its original file and index entry and is listed.

RESUMABLE: the ledger (cad_local/restamp_ledger.json) records each finished
county under the run id; a rerun with the same id skips them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CAD = os.path.join(ROOT, "cad_local")
LEDGER = os.path.join(CAD, "restamp_ledger.json")
SCRATCH = os.environ.get("ACRE_SCRATCH") or "/dev/shm/acre_restamp"
MARGIN = 150 * 2 ** 20


def _sha(p: str) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _count(p: str) -> int:
    import cadio
    return sum(1 for _, r in cadio.iter_records(p) if isinstance(r, dict))


def _swap_in(new: str, dest: str) -> str:
    """Replace dest with the verified file `new` when the two cannot sit side by side."""
    want = _sha(new)
    old = os.path.getsize(dest) if os.path.exists(dest) else 0
    if os.path.getsize(new) - old + MARGIN > shutil.disk_usage(os.path.dirname(dest)).free:
        raise RuntimeError("no room to swap the verified file in")
    os.remove(dest)
    tmp = dest + ".swap.tmp"
    shutil.copyfile(new, tmp)
    with open(tmp, "rb") as fh:
        os.fsync(fh.fileno())
    os.replace(tmp, dest)
    if _sha(dest) != want:
        raise RuntimeError("checksum differs after the swap")
    return want


def _load(path: str) -> dict:
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}


def _save(path: str, obj: dict) -> None:
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=1)
    os.replace(path + ".tmp", path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passes", nargs="+", choices=("designations", "ccn", "city"), default=["designations", "ccn"])
    ap.add_argument("--counties", nargs="*")
    ap.add_argument("--run", default="restamp-2026-09-23")
    ap.add_argument("--largest-first", action="store_true",
                    help="work the counties that need RAM scratch first (while nothing else is reading them)")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    led = _load(LEDGER)
    run = led.setdefault(a.run, {"passes": a.passes, "started": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "counties": {}})
    if a.status:
        rows = run["counties"]
        done = [c for c, r in rows.items() if r.get("status") == "done"]
        failed = {c: r.get("error") for c, r in rows.items() if r.get("status") == "failed"}
        print(f"run {a.run} ({', '.join(run.get('passes', []))}): {len(done)} done, {len(failed)} failed")
        for c, e in failed.items():
            print(f"  failed {c}: {e}")
        return 0

    import cadio
    import counties as cty
    import build_index as bi
    import designations_bulk as db
    import ccn_bulk
    import city_bulk
    from landoverlay import Overlays

    roster = a.counties or cty.report(CAD, ".json", "parcel data")
    size = lambda c: os.path.getsize(os.path.join(CAD, f"{c}.json")) if os.path.exists(os.path.join(CAD, f"{c}.json")) else 0
    roster = sorted(roster, key=size, reverse=a.largest_first)
    todo = [c for c in roster if run["counties"].get(c, {}).get("status") != "done"]
    print(f"run {a.run}: passes {a.passes}; {len(roster)} counties, {len(roster) - len(todo)} done, {len(todo)} to go", flush=True)
    ov = Overlays()
    idx: dict = {}
    fields = bi.field_set()
    schema = bi.fingerprint(fields)
    os.makedirs(SCRATCH, exist_ok=True)

    for c in todo:
        src = os.path.join(CAD, f"{c}.json")
        t = time.time()
        rec: dict = {"status": "failed"}
        mode = "in place" if size(c) + MARGIN < shutil.disk_usage(CAD).free else "ram scratch"
        work = src if mode == "in place" else os.path.join(SCRATCH, f"{c}.json")
        try:
            h0 = _sha(src)
            if mode == "ram scratch":
                shutil.copyfile(src, work)
                if _sha(work) != h0:
                    raise RuntimeError("scratch copy differs from the original")
            n0 = _count(work)
            stats = {}
            for p in a.passes:
                if p == "designations":
                    stats[p] = {k: v for k, v in db.run(work, ov, False, idx).items() if isinstance(v, (int, float, str))}
                elif p == "ccn":
                    stats[p] = ccn_bulk.stamp(work, ov)
                elif p == "city":
                    stats[p] = {k: v for k, v in city_bulk.run(work, ov).items() if isinstance(v, (int, float, str))}
            n1 = _count(work)
            if n1 != n0:
                raise RuntimeError(f"record count changed {n0} -> {n1}")
            h1 = _sha(work) if mode == "in place" else _swap_in(work, src)
            if mode == "ram scratch":
                os.remove(work)
            ir = bi.build_county(src, fields)            # the parquet is written beside itself and renamed
            if ir.get("rows", 0) <= 0:
                raise RuntimeError("index built with no rows")
            meta = bi.load_meta()
            meta.setdefault("counties", {})[c] = ir
            meta["fields"] = fields; meta["schema"] = schema
            bi.save_meta(meta)
            rec = {"status": "done", "mode": mode, "records": n1, "index_rows": ir["rows"], "passes": stats,
                   "sha_before": h0[:16], "sha_after": h1[:16]}
        except Exception as e:
            if mode == "ram scratch" and not os.path.exists(src):
                raise SystemExit(f"{c}: the original is gone and the swap failed — restore it before anything else ({e})")
            if mode == "ram scratch" and os.path.exists(work):
                os.remove(work)
            rec["error"] = f"{type(e).__name__}: {e}"
            traceback.print_exc()
        rec.update(seconds=round(time.time() - t, 1), finished=time.strftime("%Y-%m-%d %H:%M", time.gmtime()),
                   free_mb=shutil.disk_usage(CAD).free // 2 ** 20)
        run["counties"][c] = rec
        led[a.run] = run
        _save(LEDGER, led)
        if rec["status"] == "done":
            print(f"DONE {c}: {rec['records']:,} records, index {rec['index_rows']:,} rows, {rec['mode']}, "
                  f"{rec['seconds']}s, free {rec['free_mb']} MB", flush=True)
        else:
            print(f"FAIL {c}: {rec['error']}", flush=True)
    done = sum(1 for r in run["counties"].values() if r.get("status") == "done")
    print(f"RUN_COMPLETE {a.run}: {done} done, {sum(1 for r in run['counties'].values() if r.get('status') == 'failed')} failed", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

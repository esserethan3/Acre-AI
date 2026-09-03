#!/usr/bin/env python3
"""
priority_memos — a buy memo for the top leads of the counties that matter.
    python3 platform/etl/priority_memos.py [--counties 10] [--top 10] [--kind industrial|value] [--dry-run]
The counties adding the most people since 2020 (priority_counties.ranked),
in that order, each with an export on disk: site_memo writes one memo per
lead into contacts/memos/<County>_<apn>.md from a single streamed read of
the county file. A county without the export is named and skipped — run
the export, do not guess.
"""
from __future__ import annotations
import argparse, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def targets(n_counties: int, kind: str) -> tuple[list[str], list[str]]:
    """(counties with the export, counties without) among the top N on disk."""
    import priority_counties as pc
    from site_memo import lead_apns
    have, missing = [], []
    for r in [r for r in pc.ranked() if r["on_disk"]][:n_counties]:
        (have if lead_apns(r["county"], kind, 1) else missing).append(r["county"])
    return have, missing


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--counties", type=int, default=10)
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--kind", choices=("industrial", "value"), default="industrial")
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "contacts", "memos"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    have, missing = targets(a.counties, a.kind)
    if missing:
        print(f"no {a.kind} export yet for: {', '.join(missing)} — run the export first")
    for c in have:
        t0 = time.time()
        cmd = [sys.executable, os.path.join(ROOT, "platform", "etl", "site_memo.py"), "--county", c,
               "--from-leads", a.kind, "--top", str(a.top), "--out-dir", a.out_dir]
        if a.dry_run:
            print("would run:", " ".join(cmd)); continue
        r = subprocess.run(cmd, capture_output=True, text=True)
        wrote = sum(1 for ln in (r.stdout or "").splitlines() if ln.startswith("wrote "))
        print(f"{c:14s} {wrote:3d} memo(s) ({time.time()-t0:.0f}s)" + ("" if r.returncode == 0 else f"  FAILED: {(r.stderr or r.stdout).strip()[-160:]}"), flush=True)
    print(f"{len(have)} counties memoed, {len(missing)} without an export; memos in {a.out_dir}")


if __name__ == "__main__":
    main()

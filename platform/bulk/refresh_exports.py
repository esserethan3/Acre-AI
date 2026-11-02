#!/usr/bin/env python3
"""
refresh_exports — the standalone map's value and industrial exports, county by
county, resumable.

    python3 platform/bulk/refresh_exports.py                    # every county with a parcel file
    python3 platform/bulk/refresh_exports.py --skip Comal Kendall
    python3 platform/bulk/refresh_exports.py --export-only --counties Kendall
    python3 platform/bulk/refresh_exports.py --status           # the ledger, summarised
    python3 platform/bulk/refresh_exports.py --reconcile OUT.json [--deep]   # per-county freshness

Per county, the same steps as refresh_leads.sh plus the industrial export:
value screen -> vet -> value export -> industrial export. They run in ONE
process, so the layers and water stores the popups read load once. Launching
the four scripts per county costs about 1.5 minutes of loading before any work
(measured on Comal and Hidalgo, 2026-09-23).

RESUMABLE. Each finished county is recorded in cad_local/export_refresh.json
under the run id, and a rerun with the same run id skips it. An interruption
costs at most the county in flight; that county's files are never half
written. The screen and vet are replaced by temp-and-rename, the exports by
leadfile.write (read back and compared before they replace anything), and the
map's manifest is merged after every county, so leads.json names only files
that exist.

GUARDED. Before each county it checks free disk (enough for the county's
largest rewrite, the value screen, plus a margin) and available memory, and
stops cleanly (exit 3) when either is short. After each county it exits 75
when its own resident memory passes --max-rss-mb; a wrapper loop restarts it,
and the ledger skips what is done.

A county whose screen or vet fails keeps its previous exports and is listed as
failed with the step and the error. Nothing is retried silently.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))

CAD = os.path.join(ROOT, "cad_local")
APP = os.path.join(ROOT, "platform", "app")
LEDGER = os.path.join(CAD, "export_refresh.json")
MARGIN_MB = 150


def _rss_mb() -> int:
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 0


def _mem_available_mb() -> int:
    try:
        with open("/proc/meminfo") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except OSError:
        pass
    return 10 ** 6


def _load_ledger() -> dict:
    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def _save_ledger(led: dict) -> None:
    with open(LEDGER + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(led, fh, indent=1)
    os.replace(LEDGER + ".tmp", LEDGER)


def need_mb(county: str) -> int:
    """Free disk a county's refresh needs: its largest rewrite is the value
    screen, written beside the old one before the rename (grown by a fifth
    for a screen that finds more), plus a margin for everything else."""
    p = os.path.join(CAD, f"{county}.value_screen.json")
    old = os.path.getsize(p) / 2 ** 20 if os.path.exists(p) else 0
    return int(old * 1.2) + MARGIN_MB


def _by_status(run: str) -> dict:
    by: dict = {}
    for c, r in _load_ledger().get(run, {}).get("counties", {}).items():
        by.setdefault(r.get("status"), []).append(c)
    return by


def status(run: str) -> None:
    rows = _load_ledger().get(run, {}).get("counties", {})
    by = _by_status(run)
    print(f"run {run}: " + ", ".join(f"{k} {len(v)}" for k, v in sorted(by.items())))
    for c in sorted(by.get("failed", [])):
        print(f"  failed {c}: {rows[c].get('step')}: {rows[c].get('error')}")


def _minute(p: str) -> str | None:
    if not os.path.exists(p):
        return None
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(os.path.getmtime(p)))


def reconcile(counties: list[str], manifest: list[dict], app: str = APP, deep: bool = False) -> dict:
    """Per county, is each map export (value, industrial) built from the files
    now on disk? An export is CURRENT when its file exists and it was built no
    earlier than the county's parcel file, value screen and vet were last
    written; STALE when one of those was rewritten after it was built; MISSING
    when the manifest has no entry or the entry's file is absent. deep=True
    also reads every file back and compares its feature count with the
    manifest's. Write times are compared at the manifest's UTC-minute grain."""
    import leadfile
    by_key = {e.get("key"): e for e in manifest}
    out: dict = {"counties": {}, "totals": {}}
    for c in sorted(counties):
        slug = c.lower().replace(" ", "_")
        files = {"parcel_file": _minute(os.path.join(CAD, f"{c}.json")),
                 "value_screen": _minute(os.path.join(CAD, f"{c}.value_screen.json")),
                 "vet": _minute(os.path.join(CAD, f"{c}.vet.json"))}
        row = {}
        for kind, key in (("value", f"leads_{slug}"), ("industrial", f"leads_industrial_{slug}")):
            e = by_key.get(key)
            # an entry written before the compact format names no file; the plain one is then the export
            p = (os.path.join(app, e["file"]) if e.get("file") else leadfile.path_for(app, key)) if e else None
            if not e or not p or not os.path.exists(p):
                row[kind] = {"state": "missing"}
                continue
            built = e.get("built") or ""
            newer = sorted(k for k, t in files.items() if t and t > built)
            r = {"state": "stale" if newer else "current", "built": built or None, "count": e.get("count"),
                 "format": e.get("format") or "plain GeoJSON"}
            if newer:
                r["rewritten_after_build"] = newer if built else ["no build time recorded"]
            if deep:
                n = len(leadfile.load(p).get("features") or [])
                if n != e.get("count"):
                    r["state"], r["read_back"] = "count_mismatch", n
            row[kind] = r
        out["counties"][c] = row
        for kind, r in row.items():
            t = out["totals"].setdefault(kind, {})
            t[r["state"]] = t.get(r["state"], 0) + 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--counties", nargs="*")
    ap.add_argument("--skip", nargs="*", default=[])
    ap.add_argument("--export-only", action="store_true",
                    help="re-export from the county's current screen and vet, without re-screening")
    ap.add_argument("--run", default="export-refresh-2026-09-23")
    ap.add_argument("--max-rss-mb", type=int, default=9000)
    ap.add_argument("--min-mem-mb", type=int, default=2500)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--reconcile", metavar="OUT.json",
                    help="write each county's export freshness (current / stale / missing) and exit")
    ap.add_argument("--deep", action="store_true", help="with --reconcile: read every file back and compare counts")
    a = ap.parse_args()
    if a.status:
        status(a.run)
        return 0
    if a.reconcile:
        import counties as cty
        with open(os.path.join(APP, "leads.json"), encoding="utf-8") as fh:
            man = json.load(fh)
        res = reconcile(a.counties or cty.report(CAD, ".json", "parcel data"), man, deep=a.deep)
        res["run"] = {"id": a.run, "ledger": {k: len(v) for k, v in _by_status(a.run).items()}}
        res["_generated"] = time.strftime("%Y-%m-%d %H:%M", time.gmtime())
        with open(a.reconcile, "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
        print(json.dumps({"totals": res["totals"], "run": res["run"]}))
        return 0

    import counties as cty
    from landspec import load
    from landfeeds import apply_overlay, load_state
    from landoverlay import Overlays
    import value_screen as vs
    import vet_leads as vl
    import export_leads as el
    import export_industrial_leads as eil

    roster = a.counties or cty.report(CAD, ".json", "parcel data")
    # smallest county file first: most of the state is refreshed early, and the
    # few large rewrites run last, when the rest is safely done
    roster = sorted((c for c in roster if c not in set(a.skip)),
                    key=lambda c: os.path.getsize(os.path.join(CAD, f"{c}.json"))
                    if os.path.exists(os.path.join(CAD, f"{c}.json")) else 0)
    led = _load_ledger()
    run = led.setdefault(a.run, {"started": time.strftime("%Y-%m-%d %H:%M", time.gmtime()), "counties": {}})
    todo = [c for c in roster if run["counties"].get(c, {}).get("status") != "done"]
    print(f"run {a.run}: {len(roster)} counties, {len(roster) - len(todo)} already done, {len(todo)} to go", flush=True)
    if not todo:
        return 0

    spec_screen = load(os.path.join(ROOT, "county_rules.yaml"))
    spec_vet = load(os.path.join(ROOT, "county_rules.yaml"))
    try:                                         # the vet reads today's district readings, as vet_leads.main does
        apply_overlay(spec_vet, load_state())
    except Exception:
        pass
    ov = Overlays()
    man = os.path.join(APP, "leads.json")

    for c in todo:
        free = shutil.disk_usage(ROOT).free // 2 ** 20
        if free < need_mb(c):
            print(f"STOP disk: {c} needs {need_mb(c)} MB free, {free} MB available", flush=True)
            return 3
        if _mem_available_mb() < a.min_mem_mb:
            print(f"STOP memory: {_mem_available_mb()} MB available, {a.min_mem_mb} MB required", flush=True)
            return 3
        t = time.time()
        rec: dict = {"status": "failed"}
        step = "screen"
        try:
            if not a.export_only:
                vs.screen_county(c, spec_screen, 2.0, 0.55, 0.70)     # value_screen.main's defaults
                step = "vet"
                vl.vet_county(c, spec_vet, ov)
            entries = []
            step = "value export"
            e1 = el.export(c)
            if e1:
                entries.append(e1)
                rec["value"] = {"count": e1["count"], "file": e1.get("file"), "built": e1.get("built")}
            step = "industrial export"
            e2 = eil.export(c, eil.TOP_N)
            if e2:
                entries.append(e2)
                rec["industrial"] = {"count": e2["count"], "file": e2.get("file"), "built": e2.get("built")}
            step = "manifest"
            if entries:
                el.write_manifest(man, entries)
            rec["status"] = "done"
        except Exception as e:
            rec.update(step=step, error=f"{type(e).__name__}: {e}")
            traceback.print_exc()
        rec.update(seconds=round(time.time() - t, 1), rss_mb=_rss_mb(),
                   free_mb=shutil.disk_usage(ROOT).free // 2 ** 20,
                   finished=time.strftime("%Y-%m-%d %H:%M", time.gmtime()))
        run["counties"][c] = rec
        _save_ledger(led)
        if rec["status"] == "done":
            v, i = rec.get("value") or {}, rec.get("industrial") or {}
            print(f"DONE {c}: value {v.get('count', '-')} industrial {i.get('count', '-')} "
                  f"{rec['seconds']}s rss {rec['rss_mb']} MB free {rec['free_mb']} MB", flush=True)
        else:
            print(f"FAIL {c}: {rec['step']}: {rec['error']}", flush=True)
        if rec["rss_mb"] > a.max_rss_mb:
            print(f"RESTART rss {rec['rss_mb']} MB > {a.max_rss_mb} MB", flush=True)
            return 75
    done = sum(1 for r in run["counties"].values() if r.get("status") == "done")
    print(f"RUN_COMPLETE {a.run}: {done} done, "
          f"{sum(1 for r in run['counties'].values() if r.get('status') == 'failed')} failed", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

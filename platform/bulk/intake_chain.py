#!/usr/bin/env python3
"""
intake_chain — run every intake pass on every county, three counties at a time.

    python3 platform/bulk/intake_chain.py --workers 3
    python3 platform/bulk/intake_chain.py --counties Wise,Llano --passes soil,flood
    python3 platform/bulk/intake_chain.py --mark highway --counties Anderson,Andrews
    python3 platform/bulk/intake_chain.py --workers 3 --redo services      # forget 'ok' and run again, everywhere
    python3 platform/bulk/intake_chain.py --status

PARTITIONED BY COUNTY, NOT BY PASS. The first statewide run chained the passes
(highway on all 254, then city on all 254, ...) in one process, which is both
serial and the only arrangement under which two passes can touch one county
file at the same time. cadio refuses a write when the file changed underneath,
so a collision costs a rerun rather than data — but a county owned by one
worker, running its passes back to back, never collides at all, and three
workers use three of the four cores.

THE LEDGER (cad_local/.intake_done.json) records each county's passes as ok
or FAILED with the last line the pass printed. A pass marked ok is skipped, so
the driver can be killed and restarted, and a failed pass is retried on the
next run. Everything derived from parcel rows stays under cad_local, gitignored.

MEMORY. Tarrant's file is a gigabyte on disk and several in memory; two of
those at once on a 15 GB box is an OOM kill that takes the other workers with
it. Files past BIG_MB share a memory budget (MEM_BUDGET_MB of plain file at
once) so the two largest counties never load together, and
the queue runs largest first so the big ones do not land as the tail.

PASSES, in the order they run per county — fast and local first so partial
value lands early, network-heavy last:
    highway   TxDOT roadway inventory (cached per county) and the nearest freeway exit (OSM nodes, local)
    roads     nearest mapped public road of any class, same inventory (cached per county)
    traffic   nearest TxDOT annual count station (local layer)
    city      city limits, statutory ETJ, nearest 50,000+ city and 5,000+ town (local overlay)
    fiber     a fiber provider in the census block, or the nearest block with one (FCC Form 477, local layer)
    designations Opportunity Zone and EPA nonattainment area (local overlays)
    wetlands  USFWS National Wetlands Inventory — nearest vegetated wetland (local geodatabase)
    landcover NLCD 2021 class mix over a parcel-sized window (one WCS request per county)
    buildings Overture building footprints inside a parcel-sized circle (local parquet from build_buildings)
    zoning    city zoning district, where the city publishes one (local overlay)
    schools   school district and its TEA A-F rating (local overlay + table)
    projects  nearest funded TxDOT project (statewide cache)
    growth    Census PEP, LODES, TIGERweb tracts
    grid      HIFLD transmission and substations — only where grid_bulk has
              not already run (the 109 play counties carry it)
    energy    the county's ERCOT interconnection queue and the nearest EIA-860 power plant (local layers)
    drivetime minutes by road to the nearest freeway exit, hospital and 5,000+ town on the OpenStreetMap graph (local, build_roads_osm)
    facilities rail, airport and military distance/membership (local layers)
    services  nearest hospital, fire/EMS station, school; a cemetery within 500 m, a dam within 2 km,
              a wind turbine within 5 km, a solar project within 10 km, earthquakes within 25 km (local layers)
    environment TCEQ registries — nearest listed remediation/waste/contamination
              site, petroleum tanks, wastewater outfall, water-right point
    wells     TWDB drillers' reports — supply-well count, median depth, on-site
              well — the only thing that makes the water sub-score vary
              parcel to parcel (twdb_wells_bulk, previously leads-only)
    soil      USDA Soil Data Access polygons and ratings (septic, hydrologic group, slope, farmland, dwellings)
    floodzones FEMA floodway, 0.2% and velocity-zone shares (floodzones_bulk), after flood
    ble       FEMA's Base Level Engineering estimate of the 1% and 0.2% floodplains, only where
              FEMA's digital map has no zone (ble_bulk), after floodzones
    geology   Geologic Atlas of Texas rock unit, lithology, faults (TxGIO, per county)
    pipelines RRC pipelines and disposal wells — nearest line, nearest GAS line
              (rrc_infra_bulk, previously the play counties only)
    streams   USGS NHD flowlines and waterbodies — nearest reach, nearest perennial
              water, the pond or lake within 2 km (per county)
    flood     FEMA NFHL SFHA polygons (terrain_bulk --flood)
"""

from __future__ import annotations
import argparse, json, os, queue, re, subprocess, sys, threading, time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BULK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BULK)
import cadio                                                       # noqa: E402
CAD = os.path.join(ROOT, "cad_local")
LEDGER = os.path.join(CAD, ".intake_done.json")
GRID_LEDGER = os.path.join(CAD, ".grid_play.json")
BIG_MB = 250.0
GZ_RATIO = 17.0             # plain bytes per gzipped byte: Dallas 2,920 MB -> 175 MB, Bexar 3,153 -> 192; 12 let Dallas share the budget and soil was OOM-killed at 8.9 GB

PASSES = {
    "highway": ["highway_bulk.py", "--county"],
    "city": ["city_bulk.py", "--county"],
    "projects": ["projects_bulk.py", "--county"],
    "growth": ["growth_bulk.py", "--county"],
    "activity": ["activity_bulk.py", "--county"],
    "grid": ["grid_bulk.py", "--county"],
    "energy": ["energy_bulk.py", "--county"],
    "soil": ["soil_bulk.py", "--county"],
    "flood": ["terrain_bulk.py", "--flood", "--county"],
    "facilities": ["facilities_bulk.py", "--county"],
    "wells": ["twdb_wells_bulk.py", "--county"],
    "environment": ["environment_bulk.py", "--county"],
    "zoning": ["zoning_bulk.py", "--county"],
    "schools": ["schools_bulk.py", "--county"],
    "geology": ["geology_bulk.py", "--county"],
    "designations": ["designations_bulk.py", "--county"],
    "fiber": ["fiber_bulk.py", "--county"],
    "pipelines": ["rrc_infra_bulk.py", "--county"],
    "traffic": ["traffic_bulk.py", "--county"],
    "floodzones": ["floodzones_bulk.py", "--county"],
    "ble": ["ble_bulk.py", "--county"],
    "roads": ["roads_bulk.py", "--county"],
    "streams": ["streams_bulk.py", "--county"],
    "wetlands": ["wetlands_bulk.py", "--county"],
    "landcover": ["landcover_bulk.py", "--county"],
    "buildings": ["buildings_bulk.py", "--county"],
    "slope": ["slope_bulk.py", "--county"],
    "fuels": ["fuels_bulk.py", "--county"],
    "services": ["services_bulk.py", "--county"],
    "drivetime": ["drivetime_bulk.py", "--county"],
    "roll": ["roll_diff.py", "--county"],
    "taxroll": ["taxroll_bulk.py", "--county"],
    "deeds": ["deeds_bulk.py", "--county"],
    "delinquency": ["delinquency_bulk.py", "--county"],
    "gwcontext": ["gwcontext_bulk.py", "--county"],
    "gwdb": ["gwdb_bulk.py", "--county"],
}
ORDER = ["highway", "roads", "traffic", "city", "fiber", "designations", "wetlands", "landcover", "slope", "fuels", "buildings", "zoning", "schools", "projects", "growth", "activity", "facilities", "services", "drivetime",
         "environment", "wells", "grid", "energy", "soil", "geology", "pipelines", "streams", "flood", "floodzones", "ble", "gwcontext", "gwdb", "roll", "taxroll", "deeds", "delinquency"]
# A pass that gives up prints "<County>: <reason>" from its SystemExit handler
# and exits 0, so the reasons are matched as well as the FAILED tag — a
# county with no SSURGO survey named for it was being recorded as ok.
FAIL_RE = re.compile(r"^\S.*: FAILED\b|Traceback|MemoryError|Killed|unreachable|stopped answering"
                     r"|no SSURGO survey area|no coordinates|missing — run|no PEP county", re.M)

_lock = threading.Lock()
# Big counties share a budget of plain-file megabytes in memory at once, not a
# count of slots: Collin measured 2 GB resident per 1 GB of file, Tarrant's
# 2,446 MB ran 8.3 GB resident in the roads pass, and two of that size beside
# a third worker is more than the box's 16 GB — the OOM killer took Tarrant's
# roads, wetlands and land cover in one minute under a two-slot rule. A county
# bigger than the whole budget still runs, and runs ALONE: every county, small
# ones included, takes its plain megabytes from the gate, so while Bexar or
# Dallas holds the whole budget nothing else starts — Bexar's soil pass was
# OOM-killed at 7.6 GB resident with two small counties beside it.
MEM_BUDGET_MB = 3000.0
# Every pass streams its county now (cadio.read_lite / stamp): a pass on
# Bexar runs near a gigabyte resident instead of eight, so a county weighs a
# third of its plain megabytes at the gate and three giants can run at once.
STREAM_FACTOR = 3.0


class MemGate:
    def __init__(self, budget_mb: float):
        self.budget, self.used, self._lk = budget_mb, 0.0, threading.Lock()

    def try_acquire(self, mb: float) -> bool:
        with self._lk:
            need = min(max(mb, 1.0), self.budget)
            if self.used and self.used + need > self.budget:
                return False
            self.used += need
            return True

    def release(self, mb: float) -> None:
        with self._lk:
            self.used = max(0.0, self.used - min(mb, self.budget))


_gate = MemGate(MEM_BUDGET_MB)


def _load(path: str) -> dict:
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            try:
                return json.load(fh)
            except json.JSONDecodeError:
                return {}
    return {}


def _save(path: str, data: dict) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)


def counties_on_disk() -> list[str]:
    sys.path.insert(0, BULK)
    import counties as _cty
    found = _cty.report(CAD, ".json", "parcel file")
    return sorted(found, key=lambda c: -os.path.getsize(os.path.join(CAD, f"{c}.json")))


def wanted(county: str, passes: list[str], ledger: dict, grid_led: dict) -> list[str]:
    done = ledger.get(county, {})
    out = []
    for p in passes:
        if done.get(p) == "ok":
            continue
        if p == "grid" and grid_led.get(county) == "ok":
            continue
        out.append(p)
    return out


def run_pass(county: str, p: str, log) -> tuple[bool, str]:
    cmd = [sys.executable, os.path.join(BULK, PASSES[p][0]), *PASSES[p][1:], county]
    t0 = time.time()
    try:
        # CADIO_PLAIN: the passes of one turn write plain and compress_county pays for the gzip once
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=6 * 3600, env={**os.environ, cadio.PLAIN_ENV: "1"})
        text = (r.stdout or "") + (r.stderr or "")
        ok = r.returncode == 0 and not FAIL_RE.search(text)
    except subprocess.TimeoutExpired:
        text, ok = "timeout after 6 h", False
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    last = (lines[-1] if lines else "").strip()[:200]
    if not ok:
        bad = [ln for ln in lines if FAIL_RE.search(ln)]
        # A traceback's matching line is just "Traceback (most recent call
        # last):"; the exception itself is the last line printed.
        if any("Traceback" in b for b in bad) and lines:
            bad.append(lines[-1].strip())
        last = ("; ".join(bad[-2:]) or last)[:300]
    dt = time.time() - t0
    stamp = datetime.now().strftime("%H:%M")
    print(f"[{stamp}] {county:<14} {p:<9} {'ok     ' if ok else 'FAILED '} {dt:6.0f}s  {last}",
          file=log, flush=True)
    return ok, last


def worker(q: "queue.Queue[str]", passes: list[str], log, stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            county = q.get_nowait()
        except queue.Empty:
            return
        cpath = os.path.join(CAD, f"{county}.json")
        # A compressed county is a done county being retried, and gzip takes
        # a county file to a tenth or a twentieth of its size (Collin 1,006 MB
        # -> 101 MB), so its on-disk size is read back up by GZ_RATIO before
        # the big test — otherwise every finished county counts as big and
        # the four passes added later run one county at a time behind Dallas.
        mb = plain_mb(cpath)
        big = mb > BIG_MB
        with _lock:
            ledger, grid_led = _load(LEDGER), _load(GRID_LEDGER)
        todo = wanted(county, passes, ledger, grid_led)
        if not todo:
            q.task_done()
            continue
        # NON-BLOCKING on the memory gate: the queue runs largest first, so a
        # blocking acquire here parks two of three workers behind Tarrant
        # for its whole pass list. A county whose turn is not yet goes to
        # the back of the queue and the worker tries the next one; while a
        # giant holds the whole budget every worker waits, by design.
        # DISK, not just memory: a county's turn holds its plain file plus a
        # temp copy while a pass stamps it, so a giant needs twice its plain
        # size free — three giants at once took the disk from 14 GB to 1 GB
        # in nine minutes. A county whose turn would not fit waits its turn.
        if not disk_fits(mb) or not _gate.try_acquire(mb / STREAM_FACTOR):
            q.put(county)
            q.task_done()
            time.sleep(5)
            continue
        try:
            for p in todo:
                if stop.is_set():
                    break
                ok, last = run_pass(county, p, log)
                with _lock:
                    ledger = _load(LEDGER)
                    ledger.setdefault(county, {})[p] = "ok" if ok else f"FAILED: {last}"
                    _save(LEDGER, ledger)
            # The county's turn is over: compress it in place so the disk stays
            # flat — failed passes included. A county left plain because one
            # pass failed on an outage is how five big counties sat at 8 GB
            # until the disk filled and the outage spread; cadio sniffs on
            # read, so the retry round reads the gzip and costs a decompress.
            if not stop.is_set():
                compress_county(county, log)
        finally:
            _gate.release(mb / STREAM_FACTOR)
            q.task_done()


def plain_mb(cpath: str) -> float:
    """The county file's size as plain JSON: gzipped ones read back up through
    GZ_RATIO, because gzip takes a county to a tenth or a twentieth of itself
    and the gate is about memory."""
    mb = os.path.getsize(cpath) / 1048576
    return mb * GZ_RATIO if cadio.is_gzipped(cpath) else mb


DISK_WARN_GB, MEM_WARN_GB = 3.0, 2.0


DISK_MARGIN_MB = 3000.0


def disk_fits(plain_mb: float) -> bool:
    """Is there room for this county's turn: its plain file, a temp copy of
    it while a pass stamps, and a margin for everyone else's?"""
    try:
        st = os.statvfs(CAD)
    except OSError:
        return True
    free_mb = st.f_bavail * st.f_frsize / 1e6
    return free_mb >= 2.0 * plain_mb + DISK_MARGIN_MB


def resources() -> dict:
    """Disk free under cad_local and memory available, in GB — the two numbers
    that killed passes before anyone saw them coming (a full disk at 22:57,
    the OOM killer at 8 GB)."""
    st = os.statvfs(CAD)
    disk = st.f_bavail * st.f_frsize / 1e9
    mem = None
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for ln in fh:
                if ln.startswith("MemAvailable:"):
                    mem = int(ln.split()[1]) / 1e6
                    break
    except OSError:
        pass
    return {"disk_gb": disk, "mem_gb": mem,
            "warn": (disk < DISK_WARN_GB) or (mem is not None and mem < MEM_WARN_GB)}


def resources_line() -> str:
    r = resources()
    mem = f"{r['mem_gb']:.1f} GB memory available" if r["mem_gb"] is not None else "memory unknown"
    return (f"disk {r['disk_gb']:.1f} GB free · {mem}"
            + ("  !! LOW — a pass will die here; compress or free space" if r["warn"] else ""))


def heartbeat(log, stop: threading.Event, every: float = 300.0) -> None:
    """A resources line every few minutes while the workers run, so the log
    shows the disk and the memory closing in before the killer arrives."""
    while not stop.wait(every):
        print(f"[{datetime.now().strftime('%H:%M')}] resources  {resources_line()}", file=log, flush=True)


def is_big(cpath: str) -> bool:
    """Does this county file go through the memory gate?"""
    return plain_mb(cpath) > BIG_MB


def compress_county(county: str, log) -> None:
    p = os.path.join(CAD, f"{county}.json")
    if cadio.is_gzipped(p):
        return
    t0 = time.time()
    try:
        before, after = cadio.compress(p)
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M')}] {county:<14} {'compress':<9} FAILED  {e}", file=log, flush=True)
        return
    print(f"[{datetime.now().strftime('%H:%M')}] {county:<14} {'compress':<9} ok      {time.time()-t0:6.0f}s  "
          f"{before/1e6:,.0f} MB -> {after/1e6:,.0f} MB  ({resources_line()})", file=log, flush=True)


def compress_done(passes: list[str], log) -> None:
    """Compress every county whose passes are all ok. Safe beside a running
    driver: a done county is never dequeued for work again."""
    ledger, grid_led = _load(LEDGER), _load(GRID_LEDGER)
    for c in counties_on_disk():
        if not wanted(c, passes, ledger, grid_led):
            compress_county(c, log)


def sweep_temps(cad_dir: str = CAD) -> tuple[int, int]:
    """Delete cadio temp files no process holds open. A pass killed mid-write
    (the OOM killer, a container restart) leaves its .cadio-*.tmp behind —
    seven gigabytes of them had gathered under cad_local — and nothing else
    ever removes them. Returns (files removed, megabytes freed)."""
    import glob as _glob
    open_targets = set()
    for fd in _glob.glob("/proc/[0-9]*/fd/*"):
        try:
            open_targets.add(os.path.realpath(fd))
        except OSError:
            continue
    n = mb = 0
    for t in _glob.glob(os.path.join(cad_dir, ".cadio-*.tmp")):
        if os.path.realpath(t) in open_targets:
            continue
        try:
            mb += os.path.getsize(t) / 1e6
            os.unlink(t)
            n += 1
        except OSError:
            continue
    return n, int(mb)


def redo(ledger: dict, counties: list[str], passes: list[str]) -> int:
    """Forget that these passes ran on these counties, so wanted() runs them
    again: the way a pass whose code changed mid-run is re-stamped without
    editing the ledger by hand. Returns the number of entries dropped."""
    n = 0
    for c in counties:
        d = ledger.get(c)
        if not d:
            continue
        for p in passes:
            if p in d:
                d.pop(p); n += 1
    return n


def status(passes: list[str]) -> None:
    try:
        _status(passes)
    except BrokenPipeError:            # `--status | head` closes the pipe early; that is not an error
        pass


def _status(passes: list[str]) -> None:
    ledger, grid_led = _load(LEDGER), _load(GRID_LEDGER)
    all_c = counties_on_disk()
    print(f"{'pass':<9} {'ok':>5} {'failed':>7} {'todo':>5}")
    for p in passes:
        ok = sum(1 for c in all_c if ledger.get(c, {}).get(p) == "ok"
                 or (p == "grid" and grid_led.get(c) == "ok"))
        bad = sum(1 for c in all_c if str(ledger.get(c, {}).get(p, "")).startswith("FAILED"))
        print(f"{p:<9} {ok:>5} {bad:>7} {len(all_c) - ok - bad:>5}")
    fails = [(c, p, v) for c, d in ledger.items() for p, v in d.items() if str(v).startswith("FAILED")]
    for c, p, v in sorted(fails)[:40]:
        print(f"  {c:<14} {p:<9} {v[:110]}")


def main() -> None:
    global DISK_MARGIN_MB
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--disk-margin-mb", type=float, default=DISK_MARGIN_MB,
                    help="free disk kept clear beyond twice the county's plain size before a county is admitted "
                         f"(default {DISK_MARGIN_MB:.0f}); lower it only with one worker on a box whose whole allowance is smaller")
    ap.add_argument("--passes", default=",".join(ORDER))
    ap.add_argument("--counties", help="comma-separated; default every county on disk")
    ap.add_argument("--mark", metavar="PASS", help="record PASS as ok for --counties without running")
    ap.add_argument("--redo", metavar="PASSES", help="drop these passes' ledger entries (all counties, or --counties) "
                                                 "and run them again; implies --passes PASSES unless given")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--compress", action="store_true",
                    help="gzip in place every county whose passes are all ok, then exit")
    ap.add_argument("--log", default="-")
    args = ap.parse_args()
    swept, swept_mb = sweep_temps()
    if swept:
        print(f"  swept {swept} orphaned cadio temp file(s), {swept_mb:,} MB")
    if args.redo and args.passes == ",".join(ORDER):
        args.passes = args.redo
    passes = [p for p in ORDER if p in set(args.passes.split(","))]
    if args.status:
        status(passes)
        return
    if args.compress:
        compress_done(passes, sys.stdout)
        return
    if args.mark:
        ledger = _load(LEDGER)
        for c in (args.counties or "").split(","):
            if c:
                ledger.setdefault(c, {})[args.mark] = "ok"
        _save(LEDGER, ledger)
        print(f"marked {args.mark} ok on {len([c for c in (args.counties or '').split(',') if c])} counties")
        return
    counties = counties_on_disk()
    DISK_MARGIN_MB = float(args.disk_margin_mb)
    if args.redo:
        with _lock:
            ledger = _load(LEDGER)
            n = redo(ledger, [c for c in (args.counties or "").split(",") if c] or counties,
                     [p for p in args.redo.split(",") if p])
            _save(LEDGER, ledger)
        print(f"redo: dropped {n} ledger entries for {args.redo}", flush=True)
    if args.counties:
        want = set(args.counties.split(","))
        counties = [c for c in counties if c in want]
    log = sys.stdout if args.log == "-" else open(args.log, "a", encoding="utf-8")
    print(f"[{datetime.now().strftime('%H:%M')}] intake chain: {len(counties)} counties, "
          f"passes {','.join(passes)}, {args.workers} workers", file=log, flush=True)
    q: "queue.Queue[str]" = queue.Queue()
    for c in counties:
        q.put(c)
    stop = threading.Event()
    # A driver launched as a background job from a non-interactive shell
    # inherits SIGINT as IGNORED, and Python leaves an ignored signal alone —
    # so `kill -INT` did nothing to the second launch of this driver. Restore
    # the default, and make SIGTERM the same graceful stop: finish the passes
    # in flight, record them, exit.
    import signal
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
    threads = [threading.Thread(target=worker, args=(q, passes, log, stop), daemon=True)
               for _ in range(args.workers)]
    for t in threads:
        t.start()
    hb = threading.Thread(target=heartbeat, args=(log, stop), daemon=True)
    hb.start()
    print(f"[{datetime.now().strftime('%H:%M')}] resources  {resources_line()}", file=log, flush=True)
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(5)
    except KeyboardInterrupt:
        stop.set()
        print("stopping after the passes in flight", file=log, flush=True)
        for t in threads:
            t.join()
    ledger = _load(LEDGER)
    fails = sum(1 for d in ledger.values() for v in d.values() if str(v).startswith("FAILED"))
    print(f"[{datetime.now().strftime('%H:%M')}] CHAIN DONE — {fails} failed pass(es); "
          f"rerun the same command to retry them", file=log, flush=True)


if __name__ == "__main__":
    main()

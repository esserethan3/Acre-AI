#!/usr/bin/env python3
"""
statewide_screen — rank every Texas tract of 500+ acres for "develop and sell lots".

    python3 platform/bulk/statewide_screen.py local --all [--workers 3]
    python3 platform/bulk/statewide_screen.py prescore --out <csv>
    python3 platform/bulk/statewide_screen.py shortlist --prescore <csv> --cut 65 --out <dir>
    python3 platform/bulk/statewide_screen.py slow --cad-dir <dir>
    python3 platform/bulk/statewide_screen.py score --cad-dir <dir> --out <jsonl>
    python3 platform/bulk/statewide_screen.py merge --cad-dir <dir>

The tracts come from large_tracts.py (one file per county, only 500+ acre tracts,
each with its boundary; platform/docs/large-tracts.md). Scoring is
strategyscore.develop_lots, unchanged: the same function the portal, the memo and
Burnet's durable record use.

A FUNNEL, BECAUSE THE SLOW INPUTS ARE PER-TRACT NETWORK WORK. Flood (FEMA NFHL),
floodway, zonal slope (3DEP), soils (SSURGO) and road frontage take seconds to
minutes a tract; tens of thousands of tracts would take days. The fast inputs
are local layers and run everywhere:

  local     PUC water and sewer CCN share of each boundary (ccn_bulk --share)
            and city limits / ETJ (city_bulk). Location needs only the point.
            A county is done once, and again when its tracts are pulled anew.
  prescore  every tract scored twice:
              now   — on what it has (flood and slope unmeasured)
              best  — the same tract with the slow inputs set to their best
                      case (no floodplain or floodway, flat ground, frontage,
                      a strong well field where no CCN serves it)
            `best` is an upper bound on what the slow inputs could give it.
  shortlist every tract whose best case reaches the cut, copied to a working
            directory where the slow passes run (and only there).
  slow      those passes, on the shortlist.
  score     the shortlisted tracts on their measured inputs.
  merge     what the slow passes measured, back onto the county files. The roll's
            part of a record is left as it stands there: a county may have been
            pulled anew since the cut.

A tract left out of the shortlist could not have reached the cut even with a
perfect flood, slope and frontage reading, so the funnel loses nothing above
the cut. The cut is reported with the result.
"""

from __future__ import annotations
import argparse, csv, json, os, subprocess, sys, time
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BULK = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, BULK)

CAD = os.path.join(ROOT, "cad_local")
LARGE_LEDGER = os.path.join(CAD, ".large_tracts.json")
LOCAL_LEDGER = os.path.join(CAD, ".statewide_local.json")
MIN_ACRES = 500.0
SLOW_PASSES = [
    ("flood", ["terrain_bulk.py", "--flood"]),
    ("floodzones", ["floodzones_bulk.py"]),
    ("slope", ["zonal_slope_bulk.py"]),
    ("soil", ["soil_bulk.py"]),
    ("wells", ["twdb_wells_bulk.py"]),
    ("roads", ["roads_bulk.py"]),
    ("highway", ["highway_bulk.py"]),
]

# The best case for each slow input, used ONLY for the upper bound.
BEST = {"parcel.sfha_fraction": 0.0, "parcel.flood_zones_checked": True, "parcel.floodway_fraction": 0.0,
        "parcel.slope_pct": 0.0, "parcel.slope_over15_share": 0.0, "parcel.slope_method": "best case (upper bound only)",
        "parcel.road_frontage_ft": 5000.0, "parcel.existing_well": True, "parcel.area_supply_well_count": 60,
        "parcel.area_well_median_depth_ft": 150.0}


def counties() -> list[str]:
    led = json.load(open(LARGE_LEDGER))
    return sorted(c for c, v in led.items() if (v.get("tracts") or 0) > 0)


def _run(args: list[str], cad_dir: str | None = None) -> tuple[int, str]:
    cmd = [sys.executable, os.path.join(BULK, args[0])] + args[1:] + (["--cad-dir", cad_dir] if cad_dir else [])
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    tail = (p.stdout + p.stderr).strip().splitlines()
    return p.returncode, (tail[-1] if tail else "")


def undone(names: list[str]) -> list[str]:
    """Of these counties, those whose tracts the local passes have not stamped: never, not whole, or not since the
    tracts were pulled anew, which writes a file without their stamps."""
    led, pulled = ({}, {})
    for kept, path in ((led, LOCAL_LEDGER), (pulled, LARGE_LEDGER)):
        try:
            with open(path) as fh:
                kept.update(json.load(fh))
        except (OSError, ValueError):
            pass
    ok = {c for c, v in led.items() if v.get("ccn") == v.get("city") == "ok"
          and v.get("at", "") >= (pulled.get(c) or {}).get("at", "")}
    return [c for c in names if c not in ok]


def local_county(county: str) -> dict:
    out = {"county": county, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    for name, args in (("ccn", ["ccn_bulk.py", "--county", county, "--share"]), ("city", ["city_bulk.py", "--county", county])):
        rc, last = _run(args)
        out[name] = "ok" if rc == 0 else f"FAILED: {last[:160]}"
    return out


def _as_cut(path: str) -> str:
    """Where a shortlist keeps a county's tracts as they were cut, beside the file that the slow passes stamp."""
    return os.path.join(os.path.dirname(path), ".cut", os.path.basename(path))


def _acres(rec: dict) -> float:
    v = rec.get("parcel.acquisition_acres")
    return float(v if v is not None else rec.get("parcel.gross_acres") or 0.0)


def prescore_county(county: str, cad_dir: str = CAD) -> list[dict]:
    import io, contextlib
    import strategyscore as sts
    import cadio
    rows = []
    path = os.path.join(cad_dir, f"{county}.json")
    for apn, rec in cadio.iter_records(path):
        if not isinstance(rec, dict) or _acres(rec) < MIN_ACRES:
            continue
        with contextlib.redirect_stdout(io.StringIO()):
            now = sts.develop_lots(county, apn, rec)
            best = sts.develop_lots(county, apn, {**rec, **{k: v for k, v in BEST.items() if rec.get(k) is None}})
        c = now["components"]
        rows.append({"county": county, "apn": str(apn), "acres": round(_acres(rec), 1),
                     "legal_acres": rec.get("parcel.legal_acres"), "polygon_acres": rec.get("parcel.gross_acres"),
                     "discrepancy_pct": rec.get("parcel.acres_discrepancy_pct"),
                     "lat": rec.get("location.lat"), "lon": rec.get("location.lon"),
                     "score_now": now["score"], "gates_now": now["gates_passed"],
                     "score_best": best["score"], "gates_best": best["gates_passed"],
                     "blocking_best": ";".join(b["gate"] for b in best["blocking"]),
                     "location": c["location"]["used"], "water": c["water"]["used"], "entitlement": c["entitlement"]["used"],
                     "acquisition": c["acquisition"]["used"], "water_ccn": now["inputs"]["water_ccn"],
                     "water_ccn_share": now["inputs"]["water_ccn_share"], "provisional_county": now["provisional_county"]})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("local"); p.add_argument("--all", action="store_true"); p.add_argument("--counties"); p.add_argument("--workers", type=int, default=3)
    p = sub.add_parser("prescore"); p.add_argument("--out", required=True); p.add_argument("--counties"); p.add_argument("--workers", type=int, default=3)
    p = sub.add_parser("shortlist"); p.add_argument("--prescore", required=True); p.add_argument("--cut", type=float, required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("slow"); p.add_argument("--cad-dir", required=True); p.add_argument("--counties"); p.add_argument("--passes"); p.add_argument("--workers", type=int, default=3)
    p = sub.add_parser("score"); p.add_argument("--cad-dir", required=True); p.add_argument("--out", required=True)
    p = sub.add_parser("merge"); p.add_argument("--cad-dir", required=True)
    a = ap.parse_args()

    if a.cmd == "merge":
        # the slow passes' fields go back onto the county file, so the portal's index scores
        # the shortlisted tracts on their measurements; every other tract is left as it was
        import glob
        import cadio
        files = sorted(glob.glob(os.path.join(a.cad_dir, "*.json")))
        if bare := [f for f in files if not os.path.exists(_as_cut(f))]:
            sys.exit(f"{a.cad_dir} does not hold {len(bare)} of its {len(files)} counties as they were cut, so what "
                     "the slow passes measured cannot be told from the roll: shortlist them again")
        for f in files:
            c = os.path.splitext(os.path.basename(f))[0]
            main_path = os.path.join(CAD, f"{c}.json")
            short = {k: v for k, v in cadio.iter_records(f) if isinstance(v, dict)}
            cut = {k: v for k, v in cadio.iter_records(_as_cut(f)) if isinstance(v, dict)}
            base, stamp = cadio.read(main_path)
            upd, other = {}, 0
            for apn, rec in short.items():
                cur = base.get(apn) or {}
                if any(cur.get(k) != rec.get(k) for k in ("rings", "parcel.gross_acres", "parcel.legal_acres")):
                    other += 1                            # pulled anew since, or gone: these are another outline's
                    continue
                had = cut.get(apn) or {}
                diff = {k: v for k, v in rec.items() if had.get(k) != v and cur.get(k) != v}
                if diff:
                    upd[apn] = diff
            cadio.stamp(main_path, upd, stamp)
            print(f"  {c}: {len(upd)} of {len(short)} tracts updated" + (
                f"; {other} passed over: the county file has another outline or other acres for them, or none"
                if other else ""), flush=True)
        return

    if a.cmd == "local":
        todo = undone(counties() if a.all else [c.strip() for c in a.counties.split(",")])
        try:
            led = json.load(open(LOCAL_LEDGER))
        except (OSError, ValueError):
            led = {}
        print(f"{len(todo)} counties", flush=True)
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            for r in ex.map(local_county, todo):
                led[r["county"]] = r
                json.dump(led, open(LOCAL_LEDGER, "w"), indent=1, sort_keys=True)
                bad = {k: v for k, v in r.items() if k not in ("county", "at") and v != "ok"}
                print(f"  {r['county']}: {'ok' if not bad else bad}", flush=True)
        return

    if a.cmd == "prescore":
        todo = [c.strip() for c in a.counties.split(",")] if a.counties else counties()
        rows = []
        t0 = time.time()
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            for c, rs in zip(todo, ex.map(prescore_county, todo)):
                rows += rs
                print(f"  {c}: {len(rs)} tracts scored ({time.time() - t0:.0f}s)", flush=True)
        if rows:
            with open(a.out, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader(); w.writerows(rows)
        print(f"{len(rows):,} tracts -> {a.out}")
        return

    if a.cmd == "shortlist":
        rows = list(csv.DictReader(open(a.prescore)))
        keep = [r for r in rows if r["gates_best"] == "True" and float(r["score_best"]) >= a.cut]
        if os.path.isdir(a.out) and os.listdir(a.out):
            # another cut's tracts, and its ledger of the slow passes done on them
            sys.exit(f"{a.out} holds another cut: give a folder of its own")
        os.makedirs(os.path.dirname(_as_cut(os.path.join(a.out, "x"))), exist_ok=True)
        import cadio
        by = {}
        for r in keep:
            by.setdefault(r["county"], set()).add(r["apn"])
        for c, apns in sorted(by.items()):
            data = {k: v for k, v in cadio.iter_records(os.path.join(CAD, f"{c}.json")) if k in apns}
            for path in (os.path.join(a.out, f"{c}.json"), _as_cut(os.path.join(a.out, f"{c}.json"))):
                cadio.write(path, data)
        print(f"cut {a.cut}: {len(keep):,} of {len(rows):,} tracts in {len(by)} counties -> {a.out}")
        return

    if a.cmd == "slow":
        import glob, threading
        from concurrent.futures import ThreadPoolExecutor
        todo = ([c.strip() for c in a.counties.split(",")] if a.counties else
                sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(a.cad_dir, "*.json"))))
        passes = [p for p in SLOW_PASSES if not a.passes or p[0] in a.passes.split(",")]
        led_path = os.path.join(a.cad_dir, ".slow.json")
        try:
            led = json.load(open(led_path))
        except (OSError, ValueError):
            led = {}
        lock = threading.Lock()

        def one(c):
            # one county's passes run in order (they write the same file); counties run side by side
            for name, args in passes:
                if led.get(c, {}).get(name) == "ok":
                    continue
                t0 = time.time()
                rc, last = _run(args + ["--county", c], a.cad_dir)
                with lock:
                    led.setdefault(c, {})[name] = "ok" if rc == 0 else f"FAILED: {last[:200]}"
                    json.dump(led, open(led_path, "w"), indent=1, sort_keys=True)
                    print(f"  {c} {name}: {led[c][name][:120]} ({time.time() - t0:.0f}s)", flush=True)
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            list(ex.map(one, todo))
        return

    if a.cmd == "score":
        import glob, io, contextlib
        import strategyscore as sts
        import cadio
        n = 0
        with open(a.out, "w") as fh:
            for f in sorted(glob.glob(os.path.join(a.cad_dir, "*.json"))):
                c = os.path.splitext(os.path.basename(f))[0]
                for apn, rec in cadio.iter_records(f):
                    if not isinstance(rec, dict) or _acres(rec) < MIN_ACRES:
                        continue
                    with contextlib.redirect_stdout(io.StringIO()):
                        p = sts.develop_lots(c, apn, rec)
                    fh.write(json.dumps(p) + "\n"); n += 1
        print(f"{n:,} tracts scored -> {a.out}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
roll_map — where the roll is moving: the roll diff's stamps aggregated for a
map nobody can read a parcel off.
    python3 platform/bulk/roll_map.py            # every county the roll pass has stamped
    python3 platform/bulk/roll_map.py --cell 0.02
Writes cad_local/.roll_map.json (gitignored):
    counties   per county: parcels, new accounts, gone, changed hands on the
               roll, the earlier vintage, the status — from cad_local/.roll_diff.json
    cells      a grid of CELL degrees (about 2 km): parcels, new accounts and
               owner changes in the cell, for every cell with 5+ parcels —
               counts only, no account, owner or acreage, so the page carries
               nothing licensed
The page (scratchpad → Artifact) reads this file. A cell's new-account count
is plats being filed; its turnover share is deeds moving; both are the roll's
fact between two StratMap vintages, not sales.
"""
from __future__ import annotations
import argparse, collections, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

LEDGER = os.path.join(ROOT, "cad_local", ".roll_diff.json")
OUT = os.path.join(ROOT, "cad_local", ".roll_map.json")
MIN_CELL = 5


def county_cells(path: str, cell: float) -> dict:
    data, _ = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.roll_new", "parcel.roll_owner_changed", "parcel.roll_prev"))
    cells: dict = collections.defaultdict(lambda: [0, 0, 0])
    n = 0
    for r in data.values():
        if not isinstance(r, dict) or r.get("parcel.roll_prev") is None or r.get("location.lon") is None:
            continue
        n += 1
        k = (round(r["location.lon"] // cell * cell, 4), round(r["location.lat"] // cell * cell, 4))
        c = cells[k]; c[0] += 1; c[1] += bool(r.get("parcel.roll_new")); c[2] += bool(r.get("parcel.roll_owner_changed"))
    return {"stamped": n, "cells": {f"{k[0]},{k[1]}": v for k, v in cells.items() if v[0] >= MIN_CELL}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cell", type=float, default=0.02)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    with open(LEDGER, encoding="utf-8") as fh:
        led = json.load(fh)
    out = {"cell_deg": a.cell, "counties": {}, "cells": []}
    t0 = time.time()
    for county in sorted(led):
        e = led[county]
        out["counties"][county] = {k: e.get(k) for k in ("parcels", "parcels_prev", "new", "gone", "owner_changed", "prev", "status", "stamped", "why")}
        if e.get("status") != "ok":
            continue
        path = os.path.join(a.cad_dir, f"{county}.json")
        if not os.path.exists(path):
            continue
        t1 = time.time()
        cc = county_cells(path, a.cell)
        out["counties"][county]["stamped_parcels"] = cc["stamped"]
        for k, v in cc["cells"].items():
            lon, lat = k.split(",")
            out["cells"].append([float(lon), float(lat), v[0], v[1], v[2], county])
        print(f"{county:<14} {cc['stamped']:>8,} stamped  {len(cc['cells']):>6,} cells  {time.time() - t1:.0f}s", flush=True)
    out["generated"] = time.strftime("%Y-%m-%d")
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    print(f"{len(out['counties'])} counties, {len(out['cells']):,} cells -> {os.path.relpath(OUT, ROOT)}  {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()

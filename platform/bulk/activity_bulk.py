#!/usr/bin/env python3
"""
activity_bulk — nearby subdivision density, from the roll itself.
    python3 platform/bulk/activity_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/activity_bulk.py --all
Plats are county records nobody serves as a layer; what the appraisal roll
does carry is every parcel's acreage, and a cloud of lots under two acres is
what a platted subdivision looks like in the roll. For every parcel:
    parcel.lots_1mi        parcels of 2 acres or less within a mile, the parcel
                           itself excluded; a zero is a fact
    parcel.new_lots_1mi    of those, lots whose owner's tenure is 3 years or less —
                           stamped ONLY where the county file carries real tenure
                           (the free StratMap pull has none; the field appears
                           once a pull carries deed dates)
Both counts are stamped on every parcel (a zero is a fact), so the growth
row can say "84 lots under 2 acres within a mile". Pure local computation:
no network, one tree per county.
TENURE GUARD. A county file made from the State's roll before 2026-12-28 can hold
an `ownership.tenure_years` that is the roll's own age, not an owner's — one
constant per county (1.6 years for every Llano parcel), so "sold in the last three
years" would be true of every lot. (acres_repair.py --apply takes it out.) The
pass stamps new_lots_1mi only when the county's small lots carry at least
TENURE_DISTINCT distinct tenure values; otherwise the field is left off and the
sentence says lots, not sales. A Regrid pull with last_ownership_transfer_date
turns the second count on by itself.
"""
from __future__ import annotations
import argparse, math, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

SMALL_AC, RECENT_YRS, RADIUS_M = 2.0, 3.0, 1609.344
TENURE_DISTINCT = 5                 # fewer distinct values than this on the small lots = a roll constant
FIELDS = ("parcel.lots_1mi", "parcel.new_lots_1mi")


CELL_M = 50.0                       # counting grid; a lot lands in its cell, so the mile is ±35 m at the edge


def counts(lons, lats, small_mask, recent_mask, lat0: float, radius: float = RADIUS_M, cell: float = CELL_M):
    """(lots within radius, recent lots within radius) per point — the point
    itself excluded — counted on a grid of `cell` metres with a summed-area
    table, so the cost is O(cells × kernel rows) and never O(pairs). Harris
    has a million small lots with thousands within a mile of each other;
    materialising those pairs is a 100 GB array, the grid is 50 MB."""
    import numpy as np
    kx, ky = 111320.0 * math.cos(math.radians(lat0)), 110540.0
    lons = np.asarray(lons, float); lats = np.asarray(lats, float)
    small = np.asarray(small_mask, bool); recent = np.asarray(recent_mask, bool) & small
    n = len(lons)
    if not small.any():
        return np.zeros(n, dtype=int), np.zeros(n, dtype=int)
    px, py = lons * kx, lats * ky
    ix = np.floor((px - px.min()) / cell).astype(np.int64)
    iy = np.floor((py - py.min()) / cell).astype(np.int64)
    k = int(math.ceil(radius / cell))
    nx, ny = int(ix.max()) + 1, int(iy.max()) + 1
    out = []
    for mask in (small, recent):
        hist = np.zeros((ny + 2 * k, nx + 2 * k), dtype=np.int32)
        np.add.at(hist, (iy[mask] + k, ix[mask] + k), 1)
        csum = np.zeros((hist.shape[0], hist.shape[1] + 1), dtype=np.int32)
        np.cumsum(hist, axis=1, out=csum[:, 1:])
        acc = np.zeros((ny, nx), dtype=np.int32)
        for dy in range(-k, k + 1):
            span = radius * radius - (dy * cell) ** 2
            if span < 0:
                continue
            w = int(math.floor(math.sqrt(span) / cell))
            rows = csum[k + dy: k + dy + ny]
            # cells ix-w .. ix+w of row iy+dy, for every ix in 0..nx-1 (padded by k ≥ w)
            acc += rows[:, k + w + 1: k + w + 1 + nx] - rows[:, k - w: k - w + nx]
        out.append(acc[iy, ix] - mask.astype(np.int32))    # a lot is not its own neighbour
    return out[0].astype(int), out[1].astype(int)


def tenure_is_real(tenures, small_mask) -> bool:
    """True when the small lots carry a spread of tenure values rather than
    the roll's per-county constant."""
    vals = {round(t, 1) for t, s in zip(tenures, small_mask) if s and isinstance(t, (int, float))}
    return len(vals) >= TENURE_DISTINCT


def run(path: str, dry: bool = False) -> dict:
    lite, st = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.gross_acres",
                                      "ownership.tenure_years", cadio.QUARANTINE))   # streamed
    # A quarantined shell is not somebody else's neighbour. These are
    # geometry-only records filed under a county that does not contain them
    # (county_repair), so they sit across the county line in a cluster, and
    # under two acres they are exactly what this pass counts as a platted lot.
    # Measured: 3,074 of them are under two acres and they inflated the lot
    # count of 17,435 real parcels across 29 counties. Out of the population
    # AND out of the results — nothing is stamped onto a shell either.
    apns = [apn for apn, r in lite.items()
            if r.get("location.lon") is not None and not cadio.quarantined(r)]
    recs = [lite[a] for a in apns]
    if not recs:
        raise SystemExit("no coordinates")
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    acres = [r.get("parcel.gross_acres") for r in recs]
    ten = [r.get("ownership.tenure_years") for r in recs]
    small = [isinstance(a, (int, float)) and 0 < a <= SMALL_AC for a in acres]
    real = tenure_is_real(ten, small)
    recent = [real and isinstance(t, (int, float)) and t <= RECENT_YRS for t in ten]
    all_c, new_c = counts(lons, lats, small, recent, sum(lats) / len(lats))
    updates = {}
    for apn, a, b in zip(apns, all_c.tolist(), new_c.tolist()):
        updates[apn] = {"parcel.lots_1mi": a, **({"parcel.new_lots_1mi": b} if real else {})}
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)        # new_lots_1mi dropped everywhere the roll's tenure is a constant
    dense = sum(1 for a in all_c.tolist() if a >= 50)
    return {"parcels": len(recs), "small": sum(small), "tenure_real": real,
            "recent_small": sum(1 for s, r in zip(small, recent) if s and r),
            "dense_50plus": dense, "median_lots": sorted(all_c.tolist())[len(recs) // 2]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = cadio.county_paths(a.cad_dir, a.county)
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        sold = (f"recently sold {r['recent_small']:7,d}" if r["tenure_real"] else "tenure is a roll constant — sales not counted")
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  small lots {r['small']:8,d}  {sold}  "
              f"parcels with 50+ lots within a mile {r['dense_50plus']:8,d}  "
              f"median lots within a mile {r['median_lots']:5,d}  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

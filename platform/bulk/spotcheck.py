#!/usr/bin/env python3
"""
spotcheck — read a handful of random parcels the way a buyer would.
    python3 platform/bulk/spotcheck.py                # 5 parcels from 5 finished counties
    python3 platform/bulk/spotcheck.py --n 8 --seed 3
    python3 platform/bulk/spotcheck.py --county Wise --n 3
Picks counties whose intake ledger is complete, one random parcel with a
centroid from each, and prints explain_parcel's report — every gate, every
site line, the screen verdict — so a run's output can be eyeballed end to
end before it is called done. Reads only; writes nothing.
"""
from __future__ import annotations
import argparse, os, random, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
import intake_chain as ic                                          # noqa: E402
from explain_parcel import explain                                 # noqa: E402


def finished_counties() -> list[str]:
    ledger, grid_led = ic._load(ic.LEDGER), ic._load(ic.GRID_LEDGER)
    return [c for c in ic.counties_on_disk() if not ic.wanted(c, ic.ORDER, ledger, grid_led)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--county")
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    if a.county:
        counties = [a.county] * a.n
    else:
        done = finished_counties()
        if not done:
            raise SystemExit("no county has every pass yet")
        counties = [rnd.choice(done) for _ in range(a.n)]
        print(f"{len(done)} counties have every pass; sampling {a.n}")
    for c in counties:
        # Streamed: centroids and acreage are all the pick needs; a giant loaded whole is eight gigabytes.
        data, _ = cadio.read_lite(os.path.join(ic.CAD, f"{c}.json"), ("location.lon", "parcel.gross_acres"))
        apns = [k for k, v in data.items() if isinstance(v, dict) and v.get("location.lon") is not None
                and (v.get("parcel.gross_acres") or 0) >= 2.0]
        if not apns:
            print(f"\n{c}: no parcel with a centroid and 2+ acres"); continue
        apn = rnd.choice(apns)
        print("\n" + "=" * 100)
        print("\n".join(explain(c, apn)))


if __name__ == "__main__":
    main()

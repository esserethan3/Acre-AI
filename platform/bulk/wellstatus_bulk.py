#!/usr/bin/env python3
"""
wellstatus_bulk — which parcels have a well on them, and whether it is plugged.

    python3 platform/bulk/wellstatus_bulk.py --county Brazos
    python3 platform/bulk/wellstatus_bulk.py --all

Reads data/wells/wells.json (build_wells.py) and writes into
cad_local/<County>.json, per parcel:

    parcel.well_on_tract        true where a well report's coordinate falls
                                inside the parcel-sized circle at the centroid
    parcel.well_status          working / plugged / mixed / none  — see below
    parcel.wells_reported       reports on the tract with no plugging report
    parcel.wells_plugged        reports on the tract that have been plugged
    parcel.well_depth_ft        deepest unplugged well on the tract
    parcel.well_completed       most recent completion date on the tract
    parcel.well_use             the deepest unplugged well's stated use
    parcel.well_nearest_m       metres to the nearest well of any status
    parcel.well_nearest_status
    parcel.wells_1mi            reports within a mile, any status — the density
                                that says whether the neighbours found water

WHAT "working" MEANS HERE, WHICH IS LESS THAN IT SOUNDS. It means a driller
filed a report for a well on this tract and nobody has filed a plugging report
for it. It does NOT mean the well was inspected, still produces, or has a pump
on it. A well can silt up, go dry, be abandoned without paperwork or be
replaced, and none of that appears in this record. The honest reading of
"working" is "not known to be plugged".

THE DATE FLOOR IS THE BIG ONE. The digitised driller's-report record
effectively begins in 2000: statewide, 229 of 680,431 dated reports predate it,
three hundredths of one per cent. A well drilled in 1978 — which is most of
rural Texas — is simply absent, so `well_status: none` overwhelmingly means "no
report since 2000", not "no well". This field is evidence when it is positive
and nearly silent when it is negative, and the pass says so rather than letting
a blank read as a finding. data/wells/wells.meta.json carries the decade
histogram so the claim can be checked.

THE USE FIELD IS NOT DECORATION. In Brazos the reported uses run Domestic 669,
Monitor 272, Rig Supply 113, Irrigation 95, Industrial 94. A MONITOR well is a
piezometer — it exists to measure a water level, not to produce; a RIG SUPPLY
well served a drilling rig and is often temporary. Both are perfectly real
wells and both stamp as `working`, because nobody has plugged them, and neither
is a water supply a buyer can use. Anything that reads `well_status: working`
as "this tract has water" must read `well_use` in the same breath.

A tract is tested with the same parcel-sized circle the other point passes use:
the radius of a circle with the parcel's acreage, floored at 60 m for a tiny
lot, because the roll gives a centroid and an acreage, not an outline.
"""
from __future__ import annotations
import argparse, glob, json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

WELLS = os.path.join(ROOT, "data", "wells", "wells.json")
FIELDS = ("parcel.well_on_tract", "parcel.well_status", "parcel.wells_reported", "parcel.wells_plugged",
          "parcel.well_depth_ft", "parcel.well_completed", "parcel.well_use",
          "parcel.well_nearest_m", "parcel.well_nearest_status", "parcel.wells_1mi")
MI = 1609.344
MIN_R = 60.0            # a quarter-acre lot still gets a sane circle
ACRE_M2 = 4046.8564224


def load(path: str = WELLS) -> list:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def radius_m(acres) -> float:
    try:
        a = float(acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    return max(MIN_R, math.sqrt(a * ACRE_M2 / math.pi)) if a > 0 else MIN_R


class WellIndex:
    """Every well in one county on a KD-tree, so a parcel is a radius query."""

    def __init__(self, recs: list, lat0: float = 31.0):
        import numpy as np
        from scipy.spatial import cKDTree
        self.np = np
        self.kx = 111320.0 * math.cos(math.radians(lat0))
        self.ky = 110540.0
        self.recs = recs
        if recs:
            xy = np.array([[r["lon"] * self.kx, r["lat"] * self.ky] for r in recs], dtype=float)
            self.tree = cKDTree(xy)
        else:
            self.tree = None

    def within(self, lon: float, lat: float, r: float) -> list:
        if self.tree is None:
            return []
        return [self.recs[i] for i in self.tree.query_ball_point([lon * self.kx, lat * self.ky], r)]

    def nearest(self, lon: float, lat: float, far: float):
        if self.tree is None:
            return None
        d, i = self.tree.query([lon * self.kx, lat * self.ky], distance_upper_bound=far)
        return (float(d), self.recs[int(i)]) if i < len(self.recs) else None


def _newest(a, b):
    return a if (b is None or (a is not None and a > b)) else b


def stamp(path: str, idx: WellIndex) -> dict:
    data, st = cadio.read_lite(path, ("location.lat", "location.lon", "parcel.gross_acres") + FIELDS)
    n = on = plugged_any = 0
    for rec in data.values():
        if not isinstance(rec, dict):
            continue
        la, lo = rec.get("location.lat"), rec.get("location.lon")
        if la is None or lo is None:
            continue
        n += 1
        r = radius_m(rec.get("parcel.gross_acres"))
        hits = idx.within(lo, la, r)
        live = [h for h in hits if h["status"] == "reported"]
        dead = [h for h in hits if h["status"] != "reported"]
        rec["parcel.wells_reported"] = len(live)
        rec["parcel.wells_plugged"] = len(dead)
        rec["parcel.well_on_tract"] = bool(hits)
        rec["parcel.well_status"] = ("mixed" if live and dead else
                                     "working" if live else "plugged" if dead else "none")
        if live:
            on += 1
            deep = max(live, key=lambda h: (h.get("depth_ft") or -1))
            rec["parcel.well_depth_ft"] = deep.get("depth_ft")
            rec["parcel.well_use"] = deep.get("use")
            best = None
            for h in live:
                best = _newest(h.get("completed"), best)
            rec["parcel.well_completed"] = best
        else:
            for f in ("parcel.well_depth_ft", "parcel.well_use", "parcel.well_completed"):
                rec.pop(f, None)
        if dead:
            plugged_any += 1
        near = idx.nearest(lo, la, MI)
        if near:
            d, w = near
            rec["parcel.well_nearest_m"] = round(d, 1)
            rec["parcel.well_nearest_status"] = w["status"]
        else:
            rec.pop("parcel.well_nearest_m", None)
            rec.pop("parcel.well_nearest_status", None)
        rec["parcel.wells_1mi"] = len(idx.within(lo, la, MI))
    cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": n, "with_working": on, "with_plugged": plugged_any}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--wells", default=WELLS)
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    if not os.path.exists(a.wells):
        raise SystemExit(f"{a.wells} missing — run build_wells.py first")
    allrecs = load(a.wells)
    by_county: dict = {}
    for r in allrecs:
        by_county.setdefault(r["county"], []).append(r)
    print(f"  {len(allrecs):,} well records across {len(by_county)} counties")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    tot = {"parcels": 0, "with_working": 0, "with_plugged": 0}
    for p in paths:
        county = os.path.basename(p)[:-5]
        t0 = time.time()
        try:
            idx = WellIndex(by_county.get(county, []))
            r = stamp(p, idx)
        except Exception as e:                     # one bad county must not stop the sweep
            print(f"{county}: FAILED {e}")
            continue
        for k in tot:
            tot[k] += r[k]
        print(f"{county:16s} {r['parcels']:9,d} parcels  a working well on {r['with_working']:8,d}  "
              f"a plugged one on {r['with_plugged']:7,d}  ({len(by_county.get(county, [])):,} wells, {time.time()-t0:.0f}s)",
              flush=True)
    if len(paths) > 1:
        print(f"TOTAL {tot['parcels']:,} parcels: a well not known to be plugged on {tot['with_working']:,} "
              f"({tot['with_working']*100/max(tot['parcels'],1):.1f}%); a plugged well on {tot['with_plugged']:,}. "
              "A blank is 'no driller's report since 2000', not 'no well'.")


if __name__ == "__main__":
    main()

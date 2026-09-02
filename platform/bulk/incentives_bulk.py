#!/usr/bin/env python3
"""
incentives_bulk — place-based incentive designations per parcel.
    python3 platform/bulk/incentives_bulk.py --county Wise
    python3 platform/bulk/incentives_bulk.py --all
Reads the overlays build_incentives.py wrote and stamps, per parcel:
    parcel.opportunity_zone   "rural" or "urban" inside a designated Opportunity
                              Zone tract (HUD's Rural flag), "NONE" once checked
                              and outside — so an unstamped parcel reads as
                              "not checked", never as "not designated"
A point-in-polygon test against the designated tract boundary, not a tract-id
join: the designation is on 2010 tracts, the growth pass stamps 2020 tracts,
and a split tract has a new number. A designation is a capital-gains deferral
for a qualified opportunity fund that invests here — an equity-cost fact, not
a grant, and the popup says so.
"""
from __future__ import annotations
import argparse, glob, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402

LAYER = "opportunity_zones"
FIELDS = ("parcel.opportunity_zone",)


def designation(hits: list) -> str:
    """HUD's Rural flag -> the label the popup and the engine use."""
    for h in hits:
        if h.get("GEOID"):
            return "rural" if str(h.get("RURAL") or "").upper().startswith("Y") else "urban"
    return "NONE"


def run(path: str, ov: Overlays, dry: bool = False) -> dict:
    data, st = cadio.read(path)
    n = inside = rural = 0
    for rec in data.values():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        d = designation(ov.hits(rec["location.lat"], rec["location.lon"], LAYER))
        rec["parcel.opportunity_zone"] = d
        if d != "NONE":
            inside += 1
            rural += d == "rural"
    if not dry:
        cadio.write(path, data, st)
    return {"parcels": n, "opportunity_zone": inside, "rural": rural}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    ov = Overlays()
    if LAYER not in ov.layer_names():
        raise SystemExit(f"data/overlays/{LAYER}.geojson missing — run build_incentives.py first")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, ov, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  opportunity zone {r['opportunity_zone']:8,d} "
              f"({r['rural']:,d} rural)  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

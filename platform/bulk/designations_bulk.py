#!/usr/bin/env python3
"""
designations_bulk — federal designations drawn over the parcel: what a
place-based incentive or a permitting regime says about this ground.
    python3 platform/bulk/designations_bulk.py --county Wise
    python3 platform/bulk/designations_bulk.py --all
Reads the overlays build_incentives.py and build_air_quality.py wrote and
stamps, per parcel:
    parcel.opportunity_zone   "rural" or "urban" inside a designated Opportunity
                              Zone tract (HUD's Rural flag), "NONE" once checked
                              and outside — so an unstamped parcel reads as
                              "not checked", never as "not designated"
    parcel.nonattainment      "Dallas-Fort Worth — 8-hour ozone (2015 NAAQS), Serious"
                              inside an EPA nonattainment area (the worst
                              classification where several overlap), "NONE"
                              once checked and outside
Point-in-polygon tests against the designated boundaries, not a tract-id or
county-name join: the Opportunity Zone designation is on 2010 tracts, the
growth pass stamps 2020 tracts, and a split tract has a new number. An
Opportunity Zone is a capital-gains deferral for a qualified fund — an
equity-cost fact, not a grant. Nonattainment is offsets and LAER for a NEW
MAJOR SOURCE under nonattainment NSR — a permitting cost that depends on the
project's own emissions, not a prohibition. The popup says both.
"""
from __future__ import annotations
import argparse, glob, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402

LAYER = "opportunity_zones"
AIR = "nonattainment"
FIELDS = ("parcel.opportunity_zone", "parcel.nonattainment")
SEVERITY = {"marginal": 1, "moderate": 2, "serious": 3, "severe": 4, "extreme": 5}


def designation(hits: list) -> str:
    """HUD's Rural flag -> the label the popup and the engine use."""
    for h in hits:
        if h.get("GEOID"):
            return "rural" if str(h.get("RURAL") or "").upper().startswith("Y") else "urban"
    return "NONE"


def nonattainment(hits: list) -> str:
    """The worst-classified area over the point, as one sentence fragment."""
    best = None
    for h in hits:
        if not h.get("AREA"):
            continue
        c = str(h.get("CLASS") or "").strip().lower()
        sev = max((v for k, v in SEVERITY.items() if c.startswith(k)), default=0)
        if best is None or sev > best[0]:
            best = (sev, h)
    if best is None:
        return "NONE"
    h = best[1]
    cls = f", {h['CLASS']}" if h.get("CLASS") else ""
    part = " (part of the county)" if h.get("PART") else ""
    return f"{h['AREA']} — {h.get('POLLUTANT') or 'nonattainment'} ({h.get('STANDARD') or 'NAAQS'}){cls}{part}"


def run(path: str, ov: Overlays, dry: bool = False) -> dict:
    data, st = cadio.read(path)
    layers = set(ov.layer_names())
    n = inside = rural = air = 0
    for rec in data.values():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        lat, lon = rec["location.lat"], rec["location.lon"]
        d = designation(ov.hits(lat, lon, LAYER))
        rec["parcel.opportunity_zone"] = d
        if d != "NONE":
            inside += 1
            rural += d == "rural"
        if AIR in layers:
            a = nonattainment(ov.hits(lat, lon, AIR))
            rec["parcel.nonattainment"] = a
            air += a != "NONE"
    if not dry:
        cadio.write(path, data, st)
    return {"parcels": n, "opportunity_zone": inside, "rural": rural,
            "nonattainment": air if AIR in layers else None}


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
    if AIR not in ov.layer_names():
        print(f"  !! data/overlays/{AIR}.geojson missing — run build_air_quality.py; "
              f"nonattainment stays UNSTAMPED (not 'NONE') on this run", flush=True)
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
        air = f"nonattainment {r['nonattainment']:8,d}" if r["nonattainment"] is not None else "nonattainment unread"
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  opportunity zone {r['opportunity_zone']:8,d} "
              f"({r['rural']:,d} rural)  {air}  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
zoning_bulk — city zoning district per parcel, where a city publishes one.

    python3 platform/bulk/zoning_bulk.py --county Travis
    python3 platform/bulk/zoning_bulk.py --all

Reads data/overlays/zoning.geojson (build_zoning.py) and stamps:

    parcel.zoning_city     the city whose district the centroid falls in
    parcel.zoning_code     the city's own code, verbatim ("LI", "SF-6", "PD-42")
    parcel.zoning_desc     the city's description where its layer carries one
    parcel.zoning_class    industrial | commercial | multifamily | residential |
                           agricultural | planned | public | other
    parcel.zoning_read     the list of cities on file, as a marker that the
                           pass ran — so a parcel inside a city with no
                           zoning stamped reads "city unread", not "unzoned"

Only parcels whose centroid falls in a district polygon get a district; the
rest keep parcel.in_city (city_bulk) and the popup says the city's zoning is
not on file. The class is a reading aid across forty code tables; the code is
what the ordinance actually says.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402
from polytree import PolyTree                                     # noqa: E402

FIELDS = ("parcel.zoning_city", "parcel.zoning_code", "parcel.zoning_desc", "parcel.zoning_class")


def cities_on_file(ov: Overlays) -> list[str]:
    feats = ov._layer("zoning").get("features", []) if "zoning" in ov.layer_names() else []
    return sorted({(f.get("properties") or {}).get("CITY") for f in feats} - {None})


def stamp(path: str, ov: Overlays, cities: list[str], dry: bool = False) -> dict:
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    lower_cities = {c.lower() for c in cities}
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    # One bulk tree query for the parcels that can have zoning (inside a city
    # on file, or where the city pass has not said), instead of a ring walk
    # per parcel over the state's 134,000 zoning parts.
    tested = [r for r in recs if r.get("parcel.in_city") is None
              or (r["parcel.in_city"] != "NONE" and r["parcel.in_city"].lower() in lower_cities)]
    found: dict = {}
    if cities and tested:
        lons = [r["location.lon"] for r in tested]; lats = [r["location.lat"] for r in tested]
        bb = (min(lons) - 0.01, min(lats) - 0.01, max(lons) + 0.01, max(lats) + 0.01)
        tree = PolyTree(ov._layer("zoning")["features"], bb)
        for r, h in zip(tested, tree.first_many(lons, lats)):
            if h:
                found[id(r)] = h
    n = hit = 0
    mix: dict = {}
    for rec in recs:
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        # The "pass ran" marker only matters inside a city — outside one there
        # is no zoning to have missed — and a marker on 12M records is 300 MB.
        rec.pop("parcel.zoning_read", None)
        in_city = rec.get("parcel.in_city")
        if in_city not in (None, "NONE"):
            rec["parcel.zoning_read"] = len(cities)
        # Only parcels inside a city on file are tested: a point-in-polygon
        # against the state's zoning for every rural parcel is wasted work,
        # and a parcel the city pass put outside every city has no zoning.
        # Where the city pass has not run (in_city absent) every parcel is
        # tested, so nothing is skipped on a guess.
        if in_city is not None and (in_city == "NONE" or in_city.lower() not in lower_cities):
            continue
        h = found.get(id(rec))
        if not h:
            continue
        rec["parcel.zoning_city"] = h.get("CITY")
        if h.get("CODE"):
            rec["parcel.zoning_code"] = h["CODE"]
        if h.get("DESC"):
            rec["parcel.zoning_desc"] = h["DESC"]
        rec["parcel.zoning_class"] = h.get("CLASS") or "other"
        hit += 1
        mix[rec["parcel.zoning_class"]] = mix.get(rec["parcel.zoning_class"], 0) + 1
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    return {"parcels": n, "zoned": hit, "mix": mix}


_OWN_FIELDS = ('parcel.zoning_city', 'parcel.zoning_class', 'parcel.zoning_code', 'parcel.zoning_desc', 'parcel.zoning_read')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.in_city', 'parcel.zoning_city', 'parcel.zoning_class', 'parcel.zoning_code', 'parcel.zoning_desc', 'parcel.zoning_read')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    ov = Overlays()
    cities = cities_on_file(ov)
    if not cities:
        raise SystemExit("zoning overlay missing — run build_zoning.py first")
    for p in paths:
        t0 = time.time()
        try:
            r = stamp(p, ov, cities, dry=a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}")
            continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}")
            continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  in a zoning district {r['zoned']:9,d}  "
              + " ".join(f"{k}:{v:,}" for k, v in sorted(r['mix'].items())) + f"  ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()

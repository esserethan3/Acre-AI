#!/usr/bin/env python3
"""
districts_bulk — the special-purpose district over each parcel, and the nearest
one when the parcel sits outside them all.

    python3 platform/bulk/districts_bulk.py --county Montgomery
    python3 platform/bulk/districts_bulk.py --all

Writes into cad_local/<County>.json, per parcel (centroid against
data/overlays/districts.geojson, built by build_districts.py):

    parcel.district         the district's name, or "NONE" once checked and
                            outside every district in the layer
    parcel.district_kind    mud / wcid / fwsd / sud / mmd / drainage / levee /
                            irrigation / navigation / river_authority / regional /
                            soil_water / storm_water / wid / other
    parcel.district_id      the TCEQ district number
    parcel.district_created the year the district was created
    parcel.district_acres   the district's own acreage
    parcel.district_taxing  true where the kind levies on the property inside it
    parcel.districts_n      how many districts cover the parcel (they overlap:
                            a MUD inside a WCID inside a river authority is
                            ordinary, and each one taxes or regulates separately)
    parcel.district_near    the nearest district within ten miles when the parcel
                            is in none — name
    parcel.district_near_kind
    parcel.district_near_m  metres to its edge

WHY THIS MATTERS TWICE OVER. To a buyer, a district inside the fence is a cost:
a MUD levies on top of the county and the school district, often near a dollar
per hundred of value, for as long as the bonds run. Underwriting a lot yield
without it overstates what the lots clear.

To a prospector, a district drawn around land that is still pasture is the
loudest forward signal in the public record. Somebody petitioned TCEQ, got a
district created, and intends to put rooftops inside it. A tract next door to a
young MUD is in front of a subdivision that has already been financed. That is
what `district_near` is for, and why the creation year is stamped: a district
created two years ago and still empty is a different fact from one created in
1974.

WHAT "NONE" MEANS. Outside every district TCEQ supervises. A Public Improvement
District is created by a city or county under Local Government Code 372, is not
filed with TCEQ, and has no statewide layer — so NONE is "no water or utility
district", never "no special assessment on this land".

The layer carries no tax rate and no debt: those are filed per district per year
with the Comptroller and the Bond Review Board, and are a separate read.
"""
from __future__ import annotations
import argparse, glob, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402
from designations_bulk import NearTree                             # noqa: E402
from polytree import PolyTree                                      # noqa: E402

FIELDS = ("parcel.district", "parcel.district_kind", "parcel.district_id", "parcel.district_created",
          "parcel.district_acres", "parcel.district_taxing", "parcel.districts_n",
          "parcel.district_near", "parcel.district_near_kind", "parcel.district_near_m")
NEAR_M = 16093.4          # ten miles: past that a district is not this parcel's story
# when several districts cover one parcel, the one to name first is the one that
# taxes the rooftops; a river authority covering a third of the state is last
# a river authority or a soil and water district covers whole counties: real, but
# not "this parcel's district" in the sense a buyer means, so it is counted apart
BASIN = {"river_authority", "regional", "soil_water"}
RANK = {"mud": 0, "wcid": 1, "fwsd": 2, "mmd": 3, "wid": 4, "sud": 5, "levee": 6, "drainage": 7,
        "irrigation": 8, "storm_water": 9, "navigation": 10, "regional": 11, "soil_water": 12,
        "river_authority": 13, "other": 14}


def _pick(hits: list) -> dict | None:
    """The district to name out of the ones covering a parcel: the tightest
    taxing body first, then the largest-numbered rank, then the smallest by
    acreage — a MUD inside a river authority is the MUD."""
    if not hits:
        return None
    def key(h):
        try:
            acres = float(h.get("ACRES") or 0) or 1e12
        except (TypeError, ValueError):
            acres = 1e12
        return (RANK.get(str(h.get("KIND") or "other"), 14), acres)
    return sorted(hits, key=key)[0]


def stamp(path: str, tree: PolyTree, near: NearTree | None) -> dict:
    data, st = cadio.read_lite(path, ("location.lat", "location.lon") + FIELDS)
    n = inside = basin = taxing = nearby = 0
    out_lons, out_lats, out_keys = [], [], []
    # every parcel's districts in one bulk tree query, not a ring walk per parcel
    # over 2,800 polygons: the same lesson the soil and zoning passes learned
    keys = [k for k, r in data.items()
            if isinstance(r, dict) and r.get("location.lon") is not None and r.get("location.lat") is not None]
    covers = tree.all_many([data[k]["location.lon"] for k in keys], [data[k]["location.lat"] for k in keys])
    for apn, hits in zip(keys, covers):
        rec = data[apn]
        la, lo = rec["location.lat"], rec["location.lon"]
        n += 1
        best = _pick(hits)
        if best is None:
            rec["parcel.district"] = "NONE"
            for f in FIELDS[1:6]:
                rec.pop(f, None)
            rec["parcel.districts_n"] = 0
            out_lons.append(lo); out_lats.append(la); out_keys.append(apn)
            continue
        if str(best.get("KIND")) in BASIN:
            basin += 1
        else:
            inside += 1
        rec["parcel.district"] = best.get("NAME") or best.get("LABEL") or "unnamed district"
        rec["parcel.district_kind"] = best.get("KIND")
        rec["parcel.districts_n"] = len(hits)
        for src, dst in (("DISTRICT_ID", "parcel.district_id"), ("CREATED", "parcel.district_created"),
                         ("ACRES", "parcel.district_acres")):
            if best.get(src) not in (None, ""):
                rec[dst] = best[src]
            else:
                rec.pop(dst, None)
        # taxing is true if ANY district over the parcel levies, not only the named one
        levy = any(bool(h.get("TAXING")) for h in hits)
        rec["parcel.district_taxing"] = levy
        if levy:
            taxing += 1
        for f in FIELDS[7:]:
            rec.pop(f, None)
    if near is not None and out_lons:
        for key, got in zip(out_keys, near.nearest_many(out_lons, out_lats, NEAR_M)):
            rec = data[key]
            if got is None:
                for f in FIELDS[7:]:
                    rec.pop(f, None)
                continue
            d, props = got
            rec["parcel.district_near"] = props.get("NAME") or props.get("LABEL") or "unnamed district"
            rec["parcel.district_near_kind"] = props.get("KIND")
            rec["parcel.district_near_m"] = round(d, 1)
            nearby += 1
    cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": n, "inside": inside, "basin": basin, "taxing": taxing, "near": nearby}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    ov = Overlays()
    if "districts" not in ov.layer_names():
        raise SystemExit("districts overlay missing — run build_districts.py first")
    feats = ov._layer("districts").get("features") or []
    tree = PolyTree(feats)
    try:
        near = NearTree(feats, 31.0)
    except ImportError as e:                       # shapely absent: the inside stamp still runs
        print(f"  nearest district not measured ({e}) — inside/outside only")
        near = None
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    tot = {"parcels": 0, "inside": 0, "basin": 0, "taxing": 0, "near": 0}
    for p in paths:
        t0 = time.time()
        try:
            r = stamp(p, tree, near)
        except Exception as e:                     # one bad county must not stop the sweep
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}")
            continue
        for k in tot:
            tot[k] += r[k]
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  in a local district {r['inside']:8,d}  "
              f"taxing {r['taxing']:8,d}  basin body only {r['basin']:8,d}  one within 10 mi {r['near']:8,d}  "
              f"({time.time()-t0:.0f}s)", flush=True)
    if len(paths) > 1:
        print(f"TOTAL {tot['parcels']:,} parcels: inside a local district {tot['inside']:,} "
              f"({tot['inside']*100/max(tot['parcels'],1):.1f}%), of which taxing {tot['taxing']:,}; "
              f"under a basin-wide body alone {tot['basin']:,}; "
              f"a district within ten miles of {tot['near']:,} of the rest")


if __name__ == "__main__":
    main()

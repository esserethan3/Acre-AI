#!/usr/bin/env python3
"""
buildings_bulk — what is built on the land, from mapped building footprints.
    python3 platform/bulk/buildings_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/buildings_bulk.py --all
Reads the Overture Maps building footprints build_buildings.py pulled (ML
footprints from Microsoft and Google, Esri community footprints and
OpenStreetMap, conflated; ODbL) and stamps, per parcel, what stands inside a
circle of the parcel's own area drawn on its centroid — the engine reads
centroids and acreage, not outlines, so the circle is the parcel-sized
window the land-cover and slope passes use:
    parcel.bldg_checked_m   the circle's radius in metres — the radius of a
                            circle of the parcel's acreage, 15 m at least
    parcel.bldg_count       mapped footprints of 10 m² or more whose centroid
                            falls in the circle; a zero is a fact
    parcel.bldg_footprint_m2  their footprint area summed, square metres
    parcel.bldg_largest_m2  the largest footprint in the circle
    parcel.bldg_nearest_m   metres from the parcel centroid to the nearest mapped
                            footprint of 10 m² or more within 5 km, left off beyond
    parcel.bldg_source      the dataset the largest footprint came from
                            (Microsoft ML Buildings, Google Open Buildings,
                            OpenStreetMap, Esri Community)
A footprint is where a model saw a roof on imagery of some date: a
detection, not a survey, a permit or a visit; a small parcel's circle
reaches its neighbours' houses. The sentence says both.
"""
from __future__ import annotations
import argparse, glob, json, math, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

PARTS = os.path.join(ROOT, "data", "buildings", "parts")
LEDGER = os.path.join(ROOT, "data", "buildings", "pull.json")
MIN_M2, MIN_RADIUS_M, NEAR_M, PAD_DEG = 10.0, 15.0, 5000.0, 0.06
SQM_PER_ACRE = 4046.8564224
FIELDS = ("parcel.bldg_checked_m", "parcel.bldg_count", "parcel.bldg_footprint_m2", "parcel.bldg_largest_m2",
          "parcel.bldg_nearest_m", "parcel.bldg_source")
SOURCE = {"Microsoft ML Buildings": "Microsoft ML Buildings", "Google Open Buildings": "Google Open Buildings",
          "OpenStreetMap": "OpenStreetMap", "Esri Community Maps": "Esri Community"}


def radius_m(acres) -> float:
    """The radius of a circle of the parcel's area, 15 m at least."""
    if not isinstance(acres, (int, float)) or not math.isfinite(acres) or acres <= 0:
        return MIN_RADIUS_M
    return max(MIN_RADIUS_M, math.sqrt(acres * SQM_PER_ACRE / math.pi))


def cells_cover(bbox: tuple) -> bool:
    """True when every 1° cell the county box touches has been pulled."""
    if not os.path.exists(LEDGER):
        return False
    led = json.load(open(LEDGER, encoding="utf-8"))["cells"]
    x = math.floor((bbox[0] + 106.65) ) - 106.65
    while x < bbox[2]:
        y = math.floor(bbox[1] - 25.83) + 25.83
        while y < bbox[3]:
            if f"{round(x, 3)}_{round(y, 3)}" not in led:
                return False
            y += 1.0
        x += 1.0
    return True


def load(bbox: tuple):
    """(lon, lat, area_m2, source) arrays of the footprints in the padded box."""
    import duckdb, numpy as np
    x0, y0, x1, y1 = bbox[0] - PAD_DEG, bbox[1] - PAD_DEG, bbox[2] + PAD_DEG, bbox[3] + PAD_DEG
    q = duckdb.sql(f"SELECT lon, lat, area_m2, source FROM read_parquet('{PARTS}/*.parquet') "
                   f"WHERE lon BETWEEN {x0} AND {x1} AND lat BETWEEN {y0} AND {y1} AND area_m2 >= {MIN_M2} AND isfinite(area_m2)")
    lon, lat, area, src = q.fetchnumpy().values()
    return np.asarray(lon, float), np.asarray(lat, float), np.asarray(area, float), list(src)


def summarise(plon, plat, pacres, blon, blat, barea, bsrc, lat0: float) -> list[dict]:
    """One dict of the six fields per parcel, flat-earth metres, one tree."""
    import numpy as np
    from scipy.spatial import cKDTree
    kx, ky = 111320.0 * math.cos(math.radians(lat0)), 110540.0
    px, py = np.asarray(plon, float) * kx, np.asarray(plat, float) * ky
    rads = np.array([radius_m(a) for a in pacres])
    out = []
    if len(blon) == 0:
        for r in rads.tolist():
            out.append({"parcel.bldg_checked_m": round(r), "parcel.bldg_count": 0})
        return out
    bx, by = np.asarray(blon, float) * kx, np.asarray(blat, float) * ky
    tree = cKDTree(np.c_[bx, by])
    pts = np.c_[px, py]
    inside = tree.query_ball_point(pts, rads)
    dist, _ = tree.query(pts, k=1, distance_upper_bound=NEAR_M)
    for i, hits in enumerate(inside):
        rec = {"parcel.bldg_checked_m": round(float(rads[i]))}
        if hits:
            a = barea[hits]
            j = hits[int(np.argmax(a))]
            rec.update({"parcel.bldg_count": len(hits), "parcel.bldg_footprint_m2": round(float(a.sum())),
                        "parcel.bldg_largest_m2": round(float(a.max())), "parcel.bldg_source": SOURCE.get(bsrc[j], bsrc[j])})
        else:
            rec["parcel.bldg_count"] = 0
        if math.isfinite(dist[i]):
            rec["parcel.bldg_nearest_m"] = round(float(dist[i]))
        out.append(rec)
    return out


def run(path: str, dry: bool = False) -> dict:
    lite, st = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.gross_acres"))   # streamed
    apns = [apn for apn, r in lite.items() if r.get("location.lon") is not None]
    if not apns:
        raise SystemExit("no coordinates")
    lons = [lite[a]["location.lon"] for a in apns]; lats = [lite[a]["location.lat"] for a in apns]
    bbox = (min(lons), min(lats), max(lons), max(lats))
    if not cells_cover(bbox):
        raise SystemExit("buildings parts missing — run build_buildings.py for this county's cells first")
    blon, blat, barea, bsrc = load(bbox)
    recs = summarise(lons, lats, [lite[a].get("parcel.gross_acres") for a in apns], blon, blat, barea, bsrc, sum(lats) / len(lats))
    updates = dict(zip(apns, recs))
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)
    built = sum(1 for r in recs if r.get("parcel.bldg_count"))
    return {"parcels": len(apns), "footprints": int(len(blon)), "built": built,
            "vacant_10ac": sum(1 for a, r in zip(apns, recs) if not r.get("parcel.bldg_count") and (lite[a].get("parcel.gross_acres") or 0) >= 10)}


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
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  footprints in the box {r['footprints']:9,d}  "
              f"parcels with a footprint in their circle {r['built']:9,d}  10+ ac with none {r['vacant_10ac']:8,d}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

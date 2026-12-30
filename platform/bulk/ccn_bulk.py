#!/usr/bin/env python3
"""
ccn_bulk — which retail water and sewer utility holds the CCN over each parcel.

    python3 platform/bulk/ccn_bulk.py --county Freestone
    python3 platform/bulk/ccn_bulk.py --all            # every county file

Writes into cad_local/<County>.json, per parcel (centroid test against
data/overlays/ccn_water and ccn_sewer, built by build_ccn.py):

    parcel.water_ccn      utility name, or "NONE" once checked and outside every
                          bounded water service area
    parcel.water_ccn_no   the PUC certificate number (joins to the docket)
    parcel.sewer_ccn      same for sewer
    parcel.sewer_ccn_no   its certificate number

WHAT A HIT MEANS. Inside a water CCN the certificate holder must serve on
request (Water Code 13.250), so a subdivision there can plat on public water
— the engine's public_water_ccn rules and the state half-acre — subject to a
service agreement and the utility's capacity. Inside a sewer CCN the OSSF
rules stop governing lot area once the lots connect. Neither is a promise of
capacity or of a tap fee a deal can bear; both are the difference between
"septic county floor" and "utility conversation".

WHAT "NONE" MEANS. Outside every BOUNDED service area. The facilities-only
CCNs are lines, not polygons, and are not in the layer (see the meta file), so
NONE is "no bounded CCN", never "no utility could serve this".

Overlapping CCNs (a WSC and a city, or a pending transfer) are joined with
" | " so nothing is silently dropped, the names in one order and the numbers in
another. ccnprovider.parts takes a stamp apart, and its reads say which holder a
number is of where a record does.
"""
from __future__ import annotations
import argparse, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landingest import outline_pieces, outline_rings               # noqa: E402
from landoverlay import Overlays                                   # noqa: E402
from polytree import PolyTree                                     # noqa: E402


CCN_FIELDS = ("parcel.water_ccn", "parcel.water_ccn_no", "parcel.sewer_ccn", "parcel.sewer_ccn_no")


def stamp(path: str, ov: Overlays) -> dict:
    data, st = cadio.read_lite(path, ("location.lat", "location.lon") + CCN_FIELDS)   # streamed: a giant stays under a gigabyte
    recs = [r for r in data.values() if isinstance(r, dict)
            and r.get("location.lat") is not None and r.get("location.lon") is not None]
    # The shared bulk tree (polytree.py), as the designations pass uses: the CCN layers are
    # held at the PUC's own precision (build_ccn.py), and the per-point ring walk this pass
    # used to do grows with every vertex. Every CCN covering the point, as before.
    trees, hits_all = {}, {}
    if recs:
        lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
        bb = (min(lons), min(lats), max(lons), max(lats))
        for kind in ("water", "sewer"):
            trees[kind] = PolyTree(ov._layer(f"ccn_{kind}").get("features", []), bbox=bb)
            hits_all[kind] = trees[kind].all_many(lons, lats)
    n = w = s = 0
    for i, rec in enumerate(recs):
        n += 1
        for kind in ("water", "sewer"):
            hits = hits_all[kind][i]
            names = sorted({str(h.get("UTILITY") or "").strip() for h in hits if h.get("UTILITY")})
            nos = sorted({str(h.get("CCN_NO") or "").strip() for h in hits if h.get("CCN_NO")})
            rec[f"parcel.{kind}_ccn"] = " | ".join(names) if names else "NONE"
            if nos:
                rec[f"parcel.{kind}_ccn_no"] = " | ".join(nos)
            else:
                rec.pop(f"parcel.{kind}_ccn_no", None)
            if names:
                if kind == "water":
                    w += 1
                else:
                    s += 1
    cadio.stamp(path, data, st, drop=CCN_FIELDS)
    return {"parcels": n, "water": w, "sewer": s}



SHARE_FIELDS = ("parcel.water_ccn_share", "parcel.sewer_ccn_share")


def share(path: str, ov: Overlays, min_acres: float = 0.0) -> dict:
    """Share of each parcel's POLYGON (every piece) inside a bounded water and
    sewer CCN. The centroid test above answers "which certificate covers the
    middle of the tract"; on a 2,000-acre ranch that can be a sliver along one
    side. The engine uses the share to decide whether the tract plats on public
    water (dsl-2): inside for at least half its area, or not.

        parcel.water_ccn_share  0..1, areal (EPSG:5070), every bounded water CCN
        parcel.sewer_ccn_share  0..1, the same for sewer

    Written only where the parcel has rings and at least `min_acres`."""
    import pyproj
    from shapely.geometry import shape, Polygon
    from shapely.ops import unary_union, transform as sh_transform
    from shapely.strtree import STRtree
    from shapely import make_valid
    data = cadio.load(path)
    recs = {apn: r for apn, r in data.items() if isinstance(r, dict) and r.get("rings")
            and (r.get("parcel.gross_acres") or 0) >= min_acres}
    st = cadio.read_lite(path, ("location.lon",))[1]
    if not recs:
        return {"parcels": 0}
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True).transform
    lons = [p[0] for r in recs.values() for ring in outline_rings(r) for p in ring]
    lats = [p[1] for r in recs.values() for ring in outline_rings(r) for p in ring]
    bb = (min(lons) - 0.05, min(lats) - 0.05, max(lons) + 0.05, max(lats) + 0.05)
    layers = {}
    for kind in ("water", "sewer"):
        geoms = []
        for f in ov._layer(f"ccn_{kind}").get("features", []):
            try:
                g = shape(f["geometry"])
            except Exception:
                continue
            x0, y0, x1, y1 = g.bounds
            if x1 < bb[0] or x0 > bb[2] or y1 < bb[1] or y0 > bb[3]:
                continue
            g = g if g.is_valid else make_valid(g)
            g = sh_transform(to_alb, g)
            # projection can turn a valid ring into a self-touching one; repair after it too
            geoms.append(g if g.is_valid else make_valid(g))
        layers[kind] = (STRtree(geoms), geoms)
    updates = {}
    for apn, r in recs.items():
        polys = []
        for rings in outline_pieces(r):
            try:
                p = Polygon(rings[0], rings[1:])
                p = sh_transform(to_alb, p if p.is_valid else make_valid(p))
                polys.append(p if p.is_valid else make_valid(p))
            except Exception:
                continue
        if not polys:
            continue
        try:
            parcel = unary_union(polys)
        except Exception:                        # a topology conflict that make_valid left behind
            parcel = unary_union([q.buffer(0) for q in polys])
        if parcel.area <= 0:
            continue
        u = {}
        for kind, (tree, geoms) in layers.items():
            idx = tree.query(parcel)
            if len(idx) == 0:
                u[f"parcel.{kind}_ccn_share"] = 0.0
                continue
            try:
                inter = unary_union([geoms[i] for i in idx]).intersection(parcel).area
            except Exception:
                inter = unary_union([geoms[i].buffer(0) for i in idx]).intersection(parcel.buffer(0)).area
            u[f"parcel.{kind}_ccn_share"] = round(min(1.0, inter / parcel.area), 3)
        updates[apn] = u
    cadio.stamp(path, updates, st, drop=SHARE_FIELDS if not min_acres else ())
    w = sum(1 for u in updates.values() if u.get("parcel.water_ccn_share", 0) > 0)
    return {"parcels": len(updates), "water_any": w,
            "water_half": sum(1 for u in updates.values() if u.get("parcel.water_ccn_share", 0) >= 0.5)}

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    ap.add_argument("--share", action="store_true", help="also stamp the share of each polygon inside a water / sewer CCN")
    ap.add_argument("--share-min-acres", type=float, default=0.0)
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    ov = Overlays()
    for layer in ("ccn_water", "ccn_sewer"):
        if layer not in ov.layer_names():
            raise SystemExit(f"{layer} overlay missing — run build_ccn.py first")
    paths = cadio.county_paths(a.cad_dir, a.county)
    tot = {"parcels": 0, "water": 0, "sewer": 0}
    for p in paths:
        t0 = time.time()
        try:
            r = stamp(p, ov)
        except Exception as e:                     # one bad county must not stop the sweep
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}")
            continue
        for k in tot:
            tot[k] += r[k]
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  water CCN {r['water']:8,d}  "
              f"sewer CCN {r['sewer']:8,d}  ({time.time()-t0:.0f}s)", flush=True)
        if a.share:
            t1 = time.time()
            sh = share(p, ov, a.share_min_acres)
            print(f"{'':16s} polygon share: {sh.get('parcels', 0):,} parcels  any water CCN {sh.get('water_any', 0):,}  "
                  f"half or more inside {sh.get('water_half', 0):,}  ({time.time()-t1:.0f}s)", flush=True)
    if len(paths) > 1:
        print(f"TOTAL {tot['parcels']:,} parcels: water CCN {tot['water']:,} ({tot['water']*100/max(tot['parcels'],1):.1f}%), "
              f"sewer CCN {tot['sewer']:,} ({tot['sewer']*100/max(tot['parcels'],1):.1f}%)")


if __name__ == "__main__":
    main()

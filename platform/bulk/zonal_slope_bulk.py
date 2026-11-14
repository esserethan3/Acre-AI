#!/usr/bin/env python3
"""
zonal_slope_bulk — the slope of the ground INSIDE each parcel's polygon.

    python3 platform/bulk/zonal_slope_bulk.py --county Burnet [--res 30] [--dry-run]

Replaces, as the engine's slope input, `parcel.avg_slope_pct` from
terrain_bulk --slope, which is (highest - lowest of five sampled elevations) /
sqrt(parcel area). That is an average GRADE across the tract, not a slope: on
a 3,868-acre Burnet ranch it read 0.8% while the 3DEP surface inside the same
polygon averages 16.5% and the SSURGO map unit says "10 to 30 percent slopes".
The error grows with parcel size, so it flattered exactly the large tracts a
land screen is looking for. The old field is left on the record as the
baseline; nothing in the develop-and-sell-lots engine reads it any more.

METHOD. The county's 3DEP DEM is fetched in tiles at `res` metres (EPSG:5070,
the same exportImage service and Horn 3x3 kernel slope_bulk uses), mosaicked
into one grid, and slope is computed once in per cent (rise over run x 100;
metres both ways, so no z-factor). Every polygon of a parcel — `rings` and
every piece in `parcel.part_rings` — is rasterized on that grid (a cell
counts when its centre falls inside) and the parcel's cells are summarised:

    parcel.slope_pct           mean slope over the parcel's cells, per cent
    parcel.slope_p90_pct       90th percentile — the steep ground a mean hides
    parcel.slope_over8_share   share of the parcel's cells steeper than 8%
    parcel.slope_over15_share  share steeper than 15% (the grade the portal's
                               geometry takes out of net developable acres)
    parcel.slope_cells         cells summarised
    parcel.slope_coverage      cells summarised / cells the polygon's area implies
                               (below 0.9 means the raster did not cover it)
    parcel.slope_res_m         the pixel size
    parcel.slope_method        a sentence saying all of the above

A parcel smaller than one cell is read from the cell under its centroid and
says so. 3DEP is USGS, public domain. The raster is not kept.
"""
from __future__ import annotations
import argparse, glob, math, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
import slope_bulk as S                                             # noqa: E402
from access_bulk import county_bbox                                # noqa: E402

FIELDS = ("parcel.slope_pct", "parcel.slope_p90_pct", "parcel.slope_over8_share", "parcel.slope_over15_share",
          "parcel.slope_cells", "parcel.slope_coverage", "parcel.slope_res_m", "parcel.slope_method")
SQM_PER_ACRE = 4046.8564224


def polygons(rec: dict) -> list:
    """Every polygon of a record as ring lists: the main `rings` and any parts."""
    out = []
    if rec.get("rings"):
        out.append(rec["rings"])
    out.extend(p for p in (rec.get("parcel.part_rings") or []) if p)
    return out


def zonal(slope, transform, polys_albers: list, area_m2: float, res: float) -> dict | None:
    """Summarise the slope cells whose centres fall inside the polygons."""
    import numpy as np
    from rasterio import features, windows
    from shapely.geometry import mapping
    from shapely.ops import unary_union
    geom = unary_union(polys_albers)
    if geom.is_empty:
        return None
    x0, y0, x1, y1 = geom.bounds
    win = windows.from_bounds(x0 - res, y0 - res, x1 + res, y1 + res, transform).round_offsets().round_lengths()
    r0, c0 = max(0, int(win.row_off)), max(0, int(win.col_off))
    r1, c1 = min(slope.shape[0], int(win.row_off + win.height)), min(slope.shape[1], int(win.col_off + win.width))
    if r1 <= r0 or c1 <= c0:
        return None
    sub = slope[r0:r1, c0:c1]
    wtr = windows.transform(windows.Window(c0, r0, c1 - c0, r1 - r0), transform)  # pyright: ignore[reportCallIssue]
    inside = features.geometry_mask([mapping(geom)], out_shape=sub.shape, transform=wtr, invert=True, all_touched=False)
    vals = sub[inside]
    vals = vals[np.isfinite(vals)]
    expect = max(area_m2 / (res * res), 1.0)
    method = f"3DEP {res:g} m, Horn slope, zonal over the parcel polygon"
    if not vals.size:
        # Smaller than a cell: the cell under the polygon's centre.
        cx, cy = geom.representative_point().coords[0]
        col, row = int((cx - transform.c) / transform.a), int((cy - transform.f) / transform.e)
        if 0 <= row < slope.shape[0] and 0 <= col < slope.shape[1] and np.isfinite(slope[row, col]):
            v = float(slope[row, col])
            return {"slope_pct": round(v, 1), "slope_p90_pct": round(v, 1), "slope_over8_share": float(v > 8),
                    "slope_over15_share": float(v > 15), "slope_cells": 1, "slope_coverage": round(min(1.0, 1.0 / expect), 3),
                    "slope_method": f"3DEP {res:g} m, Horn slope, the one cell under a parcel smaller than a cell"}
        return None
    return {"slope_pct": round(float(vals.mean()), 1), "slope_p90_pct": round(float(np.percentile(vals, 90)), 1),
            "slope_over8_share": round(float((vals > 8).mean()), 3), "slope_over15_share": round(float((vals > 15).mean()), 3),
            "slope_cells": int(vals.size), "slope_coverage": round(min(1.5, vals.size / expect), 3), "slope_method": method}


def run(path: str, cad_dir: str, res: float = S.PX_M, dry: bool = False, only: set | None = None) -> dict:
    import numpy as np, pyproj, rasterio
    from rasterio.merge import merge
    from shapely.geometry import Polygon
    from shapely import make_valid
    county = os.path.basename(path)[:-5]
    data = cadio.load(path)
    recs = {apn: r for apn, r in data.items() if isinstance(r, dict) and (only is None or apn in only)}
    lite = {apn: {"location.lon": r.get("location.lon"), "location.lat": r.get("location.lat")}
            for apn, r in recs.items() if r.get("location.lon") is not None}
    if not lite:
        raise SystemExit("no coordinates")
    # the box covers every polygon, not only every centroid
    lons = [p[0] for r in recs.values() for poly in polygons(r) for p in poly[0]] or [v["location.lon"] for v in lite.values()]
    lats = [p[1] for r in recs.values() for poly in polygons(r) for p in poly[0]] or [v["location.lat"] for v in lite.values()]
    bb = (min(lons), min(lats), max(lons), max(lats))
    bx0, by0, bx1, by1 = S.albers_box(bb)
    plan = S.tiles(bx0, by0, bx1, by1, res, S.TILE_PX, pad_px=3)
    tifs = []
    for ti, (_core, padded) in enumerate(plan):
        tif = os.path.join(cad_dir, f".zdem_{county}_{ti}.tif")
        if not os.path.exists(tif):
            S.fetch(None, tif, res=res, albers=padded, retries=4)
        tifs.append(tif)
    srcs = [rasterio.open(t) for t in tifs]
    try:
        mosaic, transform = merge(srcs, nodata=S.NODATA)
    finally:
        for s in srcs:
            s.close()
    for t in tifs:
        try:
            os.remove(t)
        except OSError:
            pass
    slope, _z = S.horn_slope_pct(mosaic[0], res)
    del mosaic, _z
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    updates, means, low_cov, none = {}, [], 0, 0
    for apn, r in recs.items():
        polys = []
        for rings in polygons(r):
            try:
                ext = [to_alb.transform(x, y) for x, y in rings[0]]
                holes = [[to_alb.transform(x, y) for x, y in h] for h in rings[1:] if len(h) >= 4]
                p = Polygon(ext, holes or None)
                polys.append(p if p.is_valid else make_valid(p))
            except Exception:
                continue
        if not polys:
            none += 1
            continue
        area = sum(p.area for p in polys)
        z = zonal(slope, transform, polys, area, res)
        if z is None:
            none += 1
            continue
        z["slope_res_m"] = int(round(res))
        updates[apn] = {f"parcel.{k}": v for k, v in z.items()}
        means.append(z["slope_pct"])
        if z["slope_coverage"] < 0.9:
            low_cov += 1
    if not dry:
        st = cadio.read_lite(path, ("location.lon",))[1]
        cadio.stamp(path, updates, st, drop=FIELDS if only is None else ())
    means.sort()
    return {"parcels": len(recs), "stamped": len(updates), "no_polygon_or_cells": none, "coverage_below_0_9": low_cov,
            "raster": slope.shape, "tiles": len(plan), "res": res,
            "median_slope": means[len(means) // 2] if means else None,
            "over_8": sum(1 for v in means if v > 8), "over_15": sum(1 for v in means if v > 15)}


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--county", required=True)
    ap.add_argument("--res", type=float, default=S.PX_M)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    for p in cadio.county_paths(a.cad_dir, a.county):
        t0 = time.time()
        r = run(p, a.cad_dir, a.res, a.dry_run)
        print(f"{os.path.basename(p)[:-5]:<22} {r['parcels']:>7,} parcels  stamped {r['stamped']:>7,}  "
              f"no cells {r['no_polygon_or_cells']:,}  coverage<0.9 {r['coverage_below_0_9']:,}  "
              f"{r['res']:g} m mosaic {r['raster'][1]}x{r['raster'][0]} in {r['tiles']} tile(s)  "
              f"median {r['median_slope']}%  over 8% {r['over_8']:,}  over 15% {r['over_15']:,}  ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()

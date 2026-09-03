#!/usr/bin/env python3
"""
slope_bulk — terrain under every parcel from the USGS 3DEP elevation service.
    python3 platform/bulk/slope_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/slope_bulk.py --all
One exportImage request per county pulls the 3DEP DEM over the county box at
30 m in EPSG:5070 (metres both ways, so rise over run needs no z-factor),
slope is Horn's 3×3 on that grid, and every parcel reads the square window
sized to its acreage at the centroid — the radius of a circle of its area,
one to MAX_R_PX pixels — the same window the land-cover pass uses:
    parcel.elev_m            elevation at the centroid, metres (NAVD88)
    parcel.dem_slope_pct     mean slope over the window, per cent
    parcel.dem_slope_p90_pct the window's 90th-percentile slope — the steep
                             pockets a mean hides
    parcel.relief_m          highest minus lowest elevation in the window
Thirty-metre pixels resampled from 3DEP's best available product (1 m lidar
over most of Texas, 10 m elsewhere) are a smoothed surface: a 30 m mean
slope understates a bluff and misses a drainage ditch. The number is the
grade of the ground around the centroid, not a survey of the tract; the
engine takes a sampled-inside-the-parcel slope (terrain_bulk --slope)
first, this second, SSURGO's map-unit slope last. 3DEP is USGS, public
domain. The raster is not kept (Harris is 150 MB).
"""
from __future__ import annotations
import argparse, glob, math, os, ssl, sys, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402
from landcover_bulk import window_radius_px                        # noqa: E402

SERVICE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
PX_M = 30.0
MAX_PX = 8000               # the service's maxImageWidth/Height; a county box at 30 m is under 6,500
NODATA = -9999.0
FIELDS = ("parcel.elev_m", "parcel.dem_slope_pct", "parcel.dem_slope_p90_pct", "parcel.relief_m")
_CA = "/root/.ccr/ca-bundle.crt"


def fetch(bb: tuple, dest: str, retries: int = 5) -> str:
    """The county box of the DEM as a float32 GeoTIFF on disk (EPSG:5070, 30 m)."""
    import pyproj
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    xs, ys = to_alb.transform([bb[0], bb[2], bb[0], bb[2]], [bb[1], bb[1], bb[3], bb[3]])
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = int((x1 - x0) / PX_M) + 1, int((y1 - y0) / PX_M) + 1
    if w > MAX_PX or h > MAX_PX:
        raise SystemExit(f"county box is {w}x{h} px at 30 m, past the service's {MAX_PX} — tile it")
    q = urllib.parse.urlencode({"bbox": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}", "bboxSR": 5070, "imageSR": 5070,
                                "size": f"{w},{h}", "format": "tiff", "pixelType": "F32", "noData": int(NODATA),
                                "interpolation": "RSP_BilinearInterpolation", "f": "image"})
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = ""
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(SERVICE + "?" + q, headers={"User-Agent": "Mozilla/5.0 (acre-slope)"}),
                                        timeout=600, context=ctx) as r:
                b = r.read()
            if b[:4] in (b"II*\x00", b"MM\x00*"):
                tmp = dest + ".part"
                with open(tmp, "wb") as fh:
                    fh.write(b)
                os.replace(tmp, dest)
                return dest
            last = b[:160].decode("utf-8", "replace")
        except Exception as e:
            last = str(e)[:160]
        time.sleep(min(60, 5 * 2 ** attempt))
    raise SystemExit(f"3DEP image service unreachable for the county box ({last}) — aborting rather than stamping nothing")


def horn_slope_pct(a, res: float):
    """Slope in per cent by Horn's 3×3 method on a metre grid; NaN where any
    of the nine cells is nodata (edges included)."""
    import numpy as np
    z = np.where(a <= NODATA + 1, np.nan, a).astype("float64")
    p = np.pad(z, 1, mode="constant", constant_values=np.nan)    # an edge cell has no neighbour: NaN, not a replicated one
    dzdx = ((p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])) / (8 * res)
    dzdy = ((p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])) / (8 * res)
    slope = np.hypot(dzdx, dzdy) * 100.0
    slope[np.isnan(z)] = np.nan                                  # the kernel skips its centre; a hole is still a hole
    return slope, z


def window_stats(z, s, row: int, col: int, r: int) -> dict | None:
    """Elevation at (row, col) and the slope and relief of the (2r+1)-pixel
    window around it; None off the raster or where the centre is nodata."""
    import numpy as np
    if row < 0 or col < 0 or row >= z.shape[0] or col >= z.shape[1] or np.isnan(z[row, col]):
        return None
    zw = z[max(0, row - r):row + r + 1, max(0, col - r):col + r + 1]
    sw = s[max(0, row - r):row + r + 1, max(0, col - r):col + r + 1]
    sw = sw[np.isfinite(sw)]
    if not sw.size:
        return None
    return {"elev": round(float(z[row, col]), 1), "slope": round(float(sw.mean()), 1),
            "p90": round(float(np.percentile(sw, 90)), 1),
            "relief": round(float(np.nanmax(zw) - np.nanmin(zw)), 1)}


def run(path: str, cad_dir: str, dry: bool = False) -> dict:
    import numpy as np, pyproj, rasterio
    county = os.path.basename(path)[:-5]
    # Streamed, not loaded: the pass needs centroids and acreage, and a giant
    # county loaded whole is eight gigabytes the box does not have.
    lite, st = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.gross_acres"))
    recs = [(apn, r) for apn, r in lite.items() if r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    tif = os.path.join(cad_dir, f".dem_{county}.tif")
    if not os.path.exists(tif):
        fetch(county_bbox(lite), tif)
    with rasterio.open(tif) as ds:
        a = ds.read(1)
        tr = ds.transform
        res = float(ds.res[0])
    try:
        os.remove(tif)
    except OSError:
        pass
    s, z = horn_slope_pct(a, res)
    del a
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    xs, ys = to_alb.transform(np.array([r["location.lon"] for _, r in recs], dtype=float),
                              np.array([r["location.lat"] for _, r in recs], dtype=float))
    cols = np.floor((xs - tr.c) / tr.a).astype(int)
    rows = np.floor((ys - tr.f) / tr.e).astype(int)          # tr.e is negative: rows count down from the top
    stamped, slopes, updates = 0, [], {}
    for (apn, rec), row, col in zip(recs, rows.tolist(), cols.tolist()):
        w = window_stats(z, s, row, col, window_radius_px(rec.get("parcel.gross_acres")))
        if w is None:
            continue
        updates[apn] = {"parcel.elev_m": w["elev"], "parcel.dem_slope_pct": w["slope"],
                        "parcel.dem_slope_p90_pct": w["p90"], "parcel.relief_m": w["relief"]}
        slopes.append(w["slope"]); stamped += 1
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)       # every record loses the old fields, the stamped ones get new
    slopes.sort()
    return {"parcels": len(recs), "stamped": stamped, "raster": z.shape,
            "median_slope": slopes[len(slopes) // 2] if slopes else None,
            "over_8": sum(1 for v in slopes if v > 8.0), "over_15": sum(1 for v in slopes if v > 15.0)}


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
            r = run(p, a.cad_dir, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  stamped {r['stamped']:9,d}  raster {r['raster'][0]}x{r['raster'][1]}  "
              f"median slope {r['median_slope']}%  over 8% {r['over_8']:,d}  over 15% {r['over_15']:,d}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
slope_bulk — terrain under every parcel from the USGS 3DEP elevation service.
    python3 platform/bulk/slope_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/slope_bulk.py --all
    python3 platform/bulk/slope_bulk.py --county Collin --res 10       # the priority counties, tiled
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
    parcel.dem_res_m         the pixel size the window was read at (30 statewide;
                             10 where --res 10 was run — the priority counties)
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
from landcover_bulk import MAX_R_PX                                 # noqa: E402


def radius_px(acres, res: float) -> int:
    """Half-width in pixels of a parcel's window at `res` metres: the radius
    of a circle of its area, one pixel at least, and the same 1.05 km cap
    the land-cover pass uses (MAX_R_PX at 30 m) whatever the resolution."""
    try:
        a = float(acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    r = math.sqrt(a * 4046.86 / math.pi) / res if a > 0 else 1.0
    cap = max(1, int(round(MAX_R_PX * 30.0 / res)))
    return int(min(cap, max(1, round(r))))

SERVICE = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
PX_M = 30.0
MAX_PX = 8000               # the service's maxImageWidth/Height; a county box at 30 m is under 6,500
TILE_PX = 1500              # the gateway in front of the service rejects a 2,700 px box outright on a slow
                            # night (502 in four seconds) and answers a 1,400 px one in nine; a county box is
                            # read in tiles of this many pixels at every resolution, halved again on failure
FETCH_SLOTS = 2             # concurrent requests to the service across every worker on this box (a file lock)
NODATA = -9999.0
FIELDS = ("parcel.elev_m", "parcel.dem_slope_pct", "parcel.dem_slope_p90_pct", "parcel.relief_m", "parcel.dem_res_m")
_CA = "/root/.ccr/ca-bundle.crt"


class _slot:
    """One of FETCH_SLOTS file locks under cad_local, so four workers do not
    put four county-sized requests on the service at once — that is when
    the gateway starts answering 504."""
    def __init__(self, d: str):
        self.d, self.fh = d, None

    def __enter__(self):
        import fcntl
        while True:
            for i in range(FETCH_SLOTS):
                fh = open(os.path.join(self.d, f".3dep-slot-{i}.lock"), "w")
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    self.fh = fh
                    return self
                except OSError:
                    fh.close()
            time.sleep(1.0)

    def __exit__(self, *exc):
        import fcntl
        if self.fh:
            fcntl.flock(self.fh, fcntl.LOCK_UN); self.fh.close()


def albers_box(bb: tuple) -> tuple:
    import pyproj
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    xs, ys = to_alb.transform([bb[0], bb[2], bb[0], bb[2]], [bb[1], bb[1], bb[3], bb[3]])
    return min(xs), min(ys), max(xs), max(ys)


def tiles(x0: float, y0: float, x1: float, y1: float, res: float, tile_px: int = TILE_PX, pad_px: int = MAX_R_PX + 2):
    """Metre-grid tiles covering the box: (core box, padded box) pairs. The
    padded box is what is fetched, so every window and every Horn kernel at
    a core edge has its neighbours; the core box is who each tile answers
    for, so a parcel is stamped by exactly one tile."""
    cores = []
    nx, ny = max(1, int(math.ceil((x1 - x0) / (res * tile_px)))), max(1, int(math.ceil((y1 - y0) / (res * tile_px))))
    cw, ch = (x1 - x0) / nx, (y1 - y0) / ny
    pad = pad_px * res
    for j in range(ny):
        for i in range(nx):
            cx0, cy0 = x0 + i * cw, y0 + j * ch
            cx1, cy1 = (x1 if i == nx - 1 else cx0 + cw), (y1 if j == ny - 1 else cy0 + ch)
            cores.append(((cx0, cy0, cx1, cy1), (cx0 - pad, cy0 - pad, cx1 + pad, cy1 + pad)))
    return cores


def fetch(bb: tuple, dest: str, retries: int = 8, res: float = PX_M, albers: tuple | None = None) -> str:
    """A box of the DEM as a float32 GeoTIFF on disk (EPSG:5070, `res` metres):
    the county box in degrees, or a tile already in Albers metres."""
    x0, y0, x1, y1 = albers if albers else albers_box(bb)
    w, h = int((x1 - x0) / res) + 1, int((y1 - y0) / res) + 1
    if w > MAX_PX or h > MAX_PX:
        raise SystemExit(f"box is {w}x{h} px at {res:g} m, past the service's {MAX_PX} — tile it")
    q = urllib.parse.urlencode({"bbox": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}", "bboxSR": 5070, "imageSR": 5070,
                                "size": f"{w},{h}", "format": "tiff", "pixelType": "F32", "noData": int(NODATA),
                                "interpolation": "RSP_BilinearInterpolation", "f": "image"})
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = ""
    for attempt in range(retries):
        try:
            with _slot(os.path.dirname(dest)), urllib.request.urlopen(
                    urllib.request.Request(SERVICE + "?" + q, headers={"User-Agent": "Mozilla/5.0 (acre-slope)"}),
                    timeout=300, context=ctx) as r:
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
        time.sleep(min(120, 5 * 2 ** attempt))       # the service answers 500/504 in bursts of a few minutes; wait them out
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


def run(path: str, cad_dir: str, dry: bool = False, res: float = PX_M, tile_px: int = TILE_PX) -> dict:
    """Stamp the county; when the service will not answer a tile at this
    size (the gateway times out at about a minute, and a 2,700 px tile
    took longer than that on a slow night while a 1,400 px one answered in
    nine seconds), halve the tile and try again, down to a quarter."""
    last = None
    for tp in (tile_px, tile_px // 2, tile_px // 4):
        try:
            return _run(path, cad_dir, dry, res, tp, retries=3)
        except SystemExit as e:
            last = e
            county = os.path.basename(path)[:-5]
            for f in glob.glob(os.path.join(cad_dir, f".dem_{county}_*.tif")):
                try:
                    os.remove(f)
                except OSError:
                    pass
            if "unreachable" not in str(e):
                raise
    raise SystemExit(str(last))


def _run(path: str, cad_dir: str, dry: bool, res: float, tile_px: int, retries: int) -> dict:
    import numpy as np, pyproj, rasterio
    county = os.path.basename(path)[:-5]
    # Streamed, not loaded: the pass needs centroids and acreage, and a giant
    # county loaded whole is eight gigabytes the box does not have.
    lite, st = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.gross_acres"))
    recs = [(apn, r) for apn, r in lite.items() if r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    xs, ys = to_alb.transform(np.array([r["location.lon"] for _, r in recs], dtype=float),
                              np.array([r["location.lat"] for _, r in recs], dtype=float))
    bx0, by0, bx1, by1 = albers_box(county_bbox(lite))
    # One tile at 30 m (a county box is under 6,500 px); at 10 m the box is
    # cut into tiles of tile_px, each fetched with a padded margin so windows
    # and kernels at a core edge see their neighbours, each answering only
    # for the parcels inside its core.
    plan = tiles(bx0, by0, bx1, by1, res, tile_px)
    stamped, slopes, updates, shape = 0, [], {}, None
    wanted = {}
    for ti, (core, padded) in enumerate(plan):
        inside = np.nonzero((xs >= core[0]) & (xs < core[2] + (res if ti == len(plan) - 1 else 0)) &
                            (ys >= core[1]) & (ys < core[3] + (res if ti == len(plan) - 1 else 0)))[0]
        if len(inside):
            wanted[ti] = inside
    # The service resamples 10 m from its 1 m lidar and answers a tile in about
    # a minute; the tiles a county needs are fetched three at a time, then
    # read one at a time so only one is ever in memory.
    if len(wanted) > 1:
        from concurrent.futures import ThreadPoolExecutor
        def _get(ti):
            tif = os.path.join(cad_dir, f".dem_{county}_{ti}.tif")
            if not os.path.exists(tif):
                fetch(None, tif, res=res, albers=plan[ti][1], retries=retries)
        with ThreadPoolExecutor(max_workers=3) as ex:
            list(ex.map(_get, sorted(wanted)))
    for ti, (core, padded) in enumerate(plan):
        inside = wanted.get(ti)
        if inside is None:
            continue
        tif = os.path.join(cad_dir, f".dem_{county}_{ti}.tif")
        if not os.path.exists(tif):
            fetch(None, tif, res=res, albers=padded, retries=retries)
        with rasterio.open(tif) as ds:
            a = ds.read(1)
            tr = ds.transform
            rres = float(ds.res[0])
        try:
            os.remove(tif)
        except OSError:
            pass
        s, z = horn_slope_pct(a, rres)
        del a
        shape = z.shape
        cols = np.floor((xs[inside] - tr.c) / tr.a).astype(int)
        rows = np.floor((ys[inside] - tr.f) / tr.e).astype(int)          # tr.e is negative: rows count down from the top
        for k, row, col in zip(inside.tolist(), rows.tolist(), cols.tolist()):
            apn, rec = recs[k]
            w = window_stats(z, s, row, col, radius_px(rec.get("parcel.gross_acres"), rres))
            if w is None:
                continue
            updates[apn] = {"parcel.elev_m": w["elev"], "parcel.dem_slope_pct": w["slope"],
                            "parcel.dem_slope_p90_pct": w["p90"], "parcel.relief_m": w["relief"],
                            "parcel.dem_res_m": int(round(rres))}
            slopes.append(w["slope"]); stamped += 1
        del s, z
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)       # every record loses the old fields, the stamped ones get new
    slopes.sort()
    return {"parcels": len(recs), "stamped": stamped, "raster": shape or (0, 0), "tiles": len(plan), "res": res,
            "median_slope": slopes[len(slopes) // 2] if slopes else None,
            "over_8": sum(1 for v in slopes if v > 8.0), "over_15": sum(1 for v in slopes if v > 15.0)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--res", type=float, default=PX_M, help="pixel size in metres: 30 statewide, 10 for the priority counties")
    ap.add_argument("--tile-px", type=int, default=TILE_PX)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    failed = 0
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.cad_dir, a.dry_run, a.res, a.tile_px)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}", flush=True); failed += 1; continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}", flush=True); failed += 1; continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  stamped {r['stamped']:9,d}  {r['res']:g} m in {r['tiles']} tile(s), last {r['raster'][0]}x{r['raster'][1]}  "
              f"median slope {r['median_slope']}%  over 8% {r['over_8']:,d}  over 15% {r['over_15']:,d}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)
    if failed:
        # A county that could not be read or reached prints its reason and the
        # run goes on to the next one, but the process must not exit 0: a batch
        # driver reading the status would otherwise record an unstamped county
        # as done (thirteen priority counties were, on a refused connection).
        raise SystemExit(f"{failed} of {len(paths)} county(ies) not stamped")


if __name__ == "__main__":
    main()

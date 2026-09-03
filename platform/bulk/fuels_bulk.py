#!/usr/bin/env python3
"""
fuels_bulk — wildfire fuel under every parcel, from LANDFIRE's fuel models.
    python3 platform/bulk/fuels_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/fuels_bulk.py --all
One exportImage request per county pulls the LANDFIRE LF2024 Scott & Burgan
40 fire-behaviour fuel model raster (FBFM40, 30 m, EPSG:5070) over the
county box from the USGS image service, and every parcel reads the square
window sized to its acreage at the centroid — the land-cover pass's window:
    parcel.fuel_model      the dominant fuel model in the window, e.g. "GR2 —
                           low-load, dry-climate grass"
    parcel.fuel_group      grass / grass-shrub / shrub / timber / slash /
                           non-burnable — the dominant model's family
    parcel.burnable_pct    share of the window with a burnable fuel model
                           (not urban, agriculture, water, barren, snow)
    parcel.high_fuel_pct   share carrying a high-load model: GR5-9, GS3-4,
                           SH5-9, TU4-5, TL6-9, SB2-4 — the fuels that carry a
                           crown or a fast head fire, the ones a wildfire
                           assessment reads first
A fuel model is what would burn, not whether it will: no weather, no
ignition history, no wind. It is the layer every wildfire hazard product is
built on, and the hazard products themselves (USFS Wildfire Hazard
Potential, wildfirerisk.org) are not reachable from here. LF2025 is a
partial release (no data over the Hill Country in September 2026), so the
pass reads LF2024. LANDFIRE is a USGS/USFS product, public domain. The
raster is not kept.
"""
from __future__ import annotations
import argparse, glob, os, ssl, sys, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402
from landcover_bulk import window_radius_px                        # noqa: E402
from slope_bulk import tiles, albers_box, _slot, TILE_PX            # noqa: E402  (the same 3,000 px tiles and two request slots)

SERVICE = "https://lfps.usgs.gov/arcgis/rest/services/Landfire_LF2024/LF2024_FBFM40_CONUS/ImageServer/exportImage"
VERSION = "LANDFIRE LF2024"
PX_M = 30.0
MAX_PX = 8000
NODATA = -9999
FIELDS = ("parcel.fuel_model", "parcel.fuel_group", "parcel.burnable_pct", "parcel.high_fuel_pct")
# Scott & Burgan (2005) fuel model codes as LANDFIRE encodes them.
MODELS = {
    91: ("NB1", "urban or developed", "non-burnable"), 92: ("NB2", "snow or ice", "non-burnable"),
    93: ("NB3", "agriculture", "non-burnable"), 98: ("NB8", "open water", "non-burnable"), 99: ("NB9", "barren", "non-burnable"),
    101: ("GR1", "short, sparse, dry-climate grass", "grass"), 102: ("GR2", "low-load, dry-climate grass", "grass"),
    103: ("GR3", "low-load, very coarse, humid-climate grass", "grass"), 104: ("GR4", "moderate-load, dry-climate grass", "grass"),
    105: ("GR5", "low-load, humid-climate grass", "grass"), 106: ("GR6", "moderate-load, humid-climate grass", "grass"),
    107: ("GR7", "high-load, dry-climate grass", "grass"), 108: ("GR8", "high-load, very coarse, humid-climate grass", "grass"),
    109: ("GR9", "very high-load, humid-climate grass", "grass"),
    121: ("GS1", "low-load, dry-climate grass-shrub", "grass-shrub"), 122: ("GS2", "moderate-load, dry-climate grass-shrub", "grass-shrub"),
    123: ("GS3", "moderate-load, humid-climate grass-shrub", "grass-shrub"), 124: ("GS4", "high-load, humid-climate grass-shrub", "grass-shrub"),
    141: ("SH1", "low-load, dry-climate shrub", "shrub"), 142: ("SH2", "moderate-load, dry-climate shrub", "shrub"),
    143: ("SH3", "moderate-load, humid-climate shrub", "shrub"), 144: ("SH4", "low-load, humid-climate timber-shrub", "shrub"),
    145: ("SH5", "high-load, dry-climate shrub", "shrub"), 146: ("SH6", "low-load, humid-climate shrub", "shrub"),
    147: ("SH7", "very high-load, dry-climate shrub", "shrub"), 148: ("SH8", "high-load, humid-climate shrub", "shrub"),
    149: ("SH9", "very high-load, humid-climate shrub", "shrub"),
    161: ("TU1", "low-load, dry-climate timber-grass-shrub", "timber"), 162: ("TU2", "moderate-load, humid-climate timber-shrub", "timber"),
    163: ("TU3", "moderate-load, humid-climate timber-grass-shrub", "timber"), 164: ("TU4", "dwarf conifer with understory", "timber"),
    165: ("TU5", "very high-load, dry-climate timber-shrub", "timber"),
    181: ("TL1", "low-load, compact conifer litter", "timber"), 182: ("TL2", "low-load broadleaf litter", "timber"),
    183: ("TL3", "moderate-load conifer litter", "timber"), 184: ("TL4", "small downed logs", "timber"),
    185: ("TL5", "high-load conifer litter", "timber"), 186: ("TL6", "moderate-load broadleaf litter", "timber"),
    187: ("TL7", "large downed logs", "timber"), 188: ("TL8", "long-needle litter", "timber"), 189: ("TL9", "very high-load broadleaf litter", "timber"),
    201: ("SB1", "low-load activity fuel", "slash"), 202: ("SB2", "moderate-load activity or low-load blowdown", "slash"),
    203: ("SB3", "high-load activity or moderate-load blowdown", "slash"), 204: ("SB4", "high-load blowdown", "slash"),
}
HIGH = {105, 106, 107, 108, 109, 123, 124, 145, 146, 147, 148, 149, 164, 165, 186, 187, 188, 189, 202, 203, 204}
_CA = "/root/.ccr/ca-bundle.crt"


def fetch(bb: tuple, dest: str, retries: int = 8, albers: tuple | None = None) -> str:
    """A box of the fuel-model raster as an int16 GeoTIFF (EPSG:5070, 30 m):
    the county box in degrees, or a tile already in Albers metres. The
    service answers 500 on a West Texas county box (Pecos is 6,700 px
    across), so counties are read in tiles."""
    x0, y0, x1, y1 = albers if albers else albers_box(bb)
    w, h = int((x1 - x0) / PX_M) + 1, int((y1 - y0) / PX_M) + 1
    if w > MAX_PX or h > MAX_PX:
        raise SystemExit(f"county box is {w}x{h} px at 30 m, past {MAX_PX} — tile it")
    q = urllib.parse.urlencode({"bbox": f"{x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f}", "bboxSR": 5070, "imageSR": 5070,
                                "size": f"{w},{h}", "format": "tiff", "pixelType": "S16", "noData": NODATA,
                                "interpolation": "RSP_NearestNeighbor", "f": "image"})
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = ""
    for attempt in range(retries):
        try:
            with _slot(os.path.dirname(dest)), urllib.request.urlopen(
                    urllib.request.Request(SERVICE + "?" + q, headers={"User-Agent": "Mozilla/5.0 (acre-fuels)"}),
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
        time.sleep(min(120, 5 * 2 ** attempt))
    raise SystemExit(f"LANDFIRE image service unreachable for the county box ({last}) — aborting rather than stamping nothing")


def composition(a, row: int, col: int, r: int) -> dict | None:
    """The fuel mix of the (2r+1)-pixel window centred on (row, col), or None
    off the raster or where the window carries no coded pixel."""
    import numpy as np
    if row < 0 or col < 0 or row >= a.shape[0] or col >= a.shape[1]:
        return None
    win = a[max(0, row - r):row + r + 1, max(0, col - r):col + r + 1].ravel()
    win = win[(win > 0) & (win < 300)]
    if not win.size:
        return None
    vals, cnt = np.unique(win, return_counts=True)
    total = int(cnt.sum())
    known = [(int(v), int(c)) for v, c in zip(vals, cnt) if int(v) in MODELS]
    if not known:
        return None
    code, n = max(known, key=lambda vc: vc[1])
    abbr, name, group = MODELS[code]
    burn = sum(c for v, c in known if MODELS[v][2] != "non-burnable")
    high = sum(c for v, c in known if v in HIGH)
    return {"model": f"{abbr} — {name}", "group": group, "dominant_pct": round(100 * n / total),
            "burnable_pct": round(100 * burn / total), "high_pct": round(100 * high / total)}


def run(path: str, cad_dir: str, dry: bool = False, tile_px: int = TILE_PX) -> dict:
    """Stamp the county; halve the tile size when the service will not
    answer at this one (the same fallback the slope pass uses)."""
    last = None
    for tp in (tile_px, tile_px // 2, tile_px // 4):
        try:
            return _run(path, cad_dir, dry, tp, retries=3)
        except SystemExit as e:
            last = e
            county = os.path.basename(path)[:-5]
            for f in glob.glob(os.path.join(cad_dir, f".fbfm_{county}_*.tif")):
                try:
                    os.remove(f)
                except OSError:
                    pass
            if "unreachable" not in str(e):
                raise
    raise SystemExit(str(last))


def _run(path: str, cad_dir: str, dry: bool, tile_px: int, retries: int) -> dict:
    import numpy as np, pyproj, rasterio
    county = os.path.basename(path)[:-5]
    lite, st = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.gross_acres"))   # streamed: giants stay under a gigabyte
    recs = [(apn, r) for apn, r in lite.items() if r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    xs, ys = to_alb.transform(np.array([r["location.lon"] for _, r in recs], dtype=float),
                              np.array([r["location.lat"] for _, r in recs], dtype=float))
    bx0, by0, bx1, by1 = albers_box(county_bbox(lite))
    plan = tiles(bx0, by0, bx1, by1, PX_M, tile_px)
    wanted = {}
    for ti, (core, padded) in enumerate(plan):
        inside = np.nonzero((xs >= core[0]) & (xs < core[2] + (PX_M if ti == len(plan) - 1 else 0)) &
                            (ys >= core[1]) & (ys < core[3] + (PX_M if ti == len(plan) - 1 else 0)))[0]
        if len(inside):
            wanted[ti] = inside
    if len(wanted) > 1:
        from concurrent.futures import ThreadPoolExecutor
        def _get(ti):
            tif = os.path.join(cad_dir, f".fbfm_{county}_{ti}.tif")
            if not os.path.exists(tif):
                fetch(None, tif, albers=plan[ti][1], retries=retries)
        with ThreadPoolExecutor(max_workers=3) as ex:
            list(ex.map(_get, sorted(wanted)))
    stamped, groups, high, updates, shape, coded, total = 0, {}, 0, {}, None, 0, 0
    for ti, (core, padded) in enumerate(plan):
        inside = wanted.get(ti)
        if inside is None:
            continue
        tif = os.path.join(cad_dir, f".fbfm_{county}_{ti}.tif")
        if not os.path.exists(tif):
            fetch(None, tif, albers=padded, retries=retries)
        with rasterio.open(tif) as ds:
            a = ds.read(1)
            tr = ds.transform
        try:
            os.remove(tif)
        except OSError:
            pass
        shape = a.shape
        coded += int(((a > 0) & (a < 300)).sum()); total += a.size
        cols = np.floor((xs[inside] - tr.c) / tr.a).astype(int)
        rows = np.floor((ys[inside] - tr.f) / tr.e).astype(int)
        for k, row, col in zip(inside.tolist(), rows.tolist(), cols.tolist()):
            apn, rec = recs[k]
            comp = composition(a, row, col, window_radius_px(rec.get("parcel.gross_acres")))
            if comp is None:
                continue
            updates[apn] = {"parcel.fuel_model": comp["model"], "parcel.fuel_group": comp["group"],
                            "parcel.burnable_pct": comp["burnable_pct"], "parcel.high_fuel_pct": comp["high_pct"]}
            groups[comp["group"]] = groups.get(comp["group"], 0) + 1
            high += comp["high_pct"] >= 25
            stamped += 1
        del a
    if total and coded < 0.2 * total:
        raise SystemExit(f"only {coded:,} of {total:,} pixels carry a fuel model — the service answered nodata; not stamping")
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)
    return {"parcels": len(recs), "stamped": stamped, "raster": shape or (0, 0), "tiles": len(plan), "high_25": high,
            "groups": dict(sorted(groups.items(), key=lambda kv: -kv[1]))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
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
            r = run(p, a.cad_dir, a.dry_run, a.tile_px)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}", flush=True); failed += 1; continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}", flush=True); failed += 1; continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  stamped {r['stamped']:9,d}  {r['tiles']} tile(s), last {r['raster'][0]}x{r['raster'][1]}  "
              f"high-load fuel on 25%+ of the window {r['high_25']:8,d}  {r['groups']}  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)
    if failed:
        # A county that could not be read or reached prints its reason and the
        # run goes on to the next one, but the process must not exit 0: a batch
        # driver reading the status would otherwise record an unstamped county
        # as done (thirteen priority counties were, on a refused connection).
        raise SystemExit(f"{failed} of {len(paths)} county(ies) not stamped")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
landcover_bulk — what is on the land now, from the National Land Cover Database.
    python3 platform/bulk/landcover_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/landcover_bulk.py --all
One WCS request per county pulls the NLCD 2021 land-cover raster over the
county box (30 m pixels, MRLC's geoserver; Harris is 11 MB in three seconds)
(fetched to cad_local/.nlcd_<County>.tif and dropped once read), and every
parcel gets the class mix over a
square window sized to its acreage at the centroid — the radius of a circle
of the parcel's area, one to MAX_R_PX pixels. Stamps:
    parcel.landcover       the dominant class in the window — "shrub/scrub",
                           "cultivated crops", "evergreen forest", "developed"
    parcel.landcover_mix   the top three classes with their shares, e.g.
                           "shrub/scrub 62%, grassland/herbaceous 30%, developed 5%"
    parcel.developed_pct   the developed share (NLCD 21-24) of the window
    parcel.tree_pct        the tree-canopy share (forest and woody wetlands)
Thirty-metre pixels over a window at the centroid are not the parcel's
boundary, and 2021 imagery is not this year's: the sentence says both. NLCD
is a USGS/MRLC product, public domain.
"""
from __future__ import annotations
import argparse, glob, math, os, ssl, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402

YEAR = 2021
COVERAGE = "mrlc_download__NLCD_2021_Land_Cover_L48"
WCS = ("https://www.mrlc.gov/geoserver/mrlc_download/ows?service=WCS&version=2.0.1&request=GetCoverage"
       f"&coverageId={COVERAGE}&format=image/geotiff")
PX_M = 30.0
MAX_R_PX = 17               # a 35-pixel window is 1.05 km across — 200 acres; bigger tracts get a sample
FIELDS = ("parcel.landcover", "parcel.landcover_mix", "parcel.developed_pct", "parcel.tree_pct")
NLCD = {11: "open water", 12: "perennial ice/snow", 21: "developed, open space", 22: "developed, low intensity",
        23: "developed, medium intensity", 24: "developed, high intensity", 31: "barren land",
        41: "deciduous forest", 42: "evergreen forest", 43: "mixed forest", 52: "shrub/scrub",
        71: "grassland/herbaceous", 81: "pasture/hay", 82: "cultivated crops", 90: "woody wetlands",
        95: "emergent herbaceous wetlands"}
DEVELOPED = (21, 22, 23, 24)
TREES = (41, 42, 43, 90)
NODATA = (0, 250)
_CA = "/root/.ccr/ca-bundle.crt"


def window_radius_px(acres) -> int:
    """Half-width in pixels of the square window a parcel of this size gets:
    the radius of a circle of its area (an acre is 4,047 m², a pixel 900),
    never under one pixel nor over MAX_R_PX."""
    try:
        a = float(acres or 0)
    except (TypeError, ValueError):
        a = 0.0
    r = math.sqrt(a * 4046.86 / math.pi) / PX_M if a > 0 else 1.0
    return int(min(MAX_R_PX, max(1, round(r))))


def composition(a, row: int, col: int, r: int) -> dict | None:
    """The class mix of the (2r+1)-pixel window centred on (row, col), or None
    when the window is off the raster or all nodata."""
    import numpy as np
    if row < 0 or col < 0 or row >= a.shape[0] or col >= a.shape[1]:
        return None
    win = a[max(0, row - r):row + r + 1, max(0, col - r):col + r + 1]
    cnt = np.bincount(win.ravel(), minlength=256)
    for nd in NODATA:
        cnt[nd] = 0
    total = int(cnt.sum())
    if not total:
        return None
    dev = int(sum(cnt[c] for c in DEVELOPED))
    trees = int(sum(cnt[c] for c in TREES))
    groups: dict = {}
    for code, n in enumerate(cnt):
        if n and code in NLCD:
            key = "developed" if code in DEVELOPED else NLCD[code]
            groups[key] = groups.get(key, 0) + int(n)
    top = sorted(groups.items(), key=lambda kv: -kv[1])
    dominant = top[0][0]
    mix = ", ".join(f"{k} {round(100 * n / total)}%" for k, n in top[:3] if 100 * n / total >= 5)
    return {"dominant": dominant, "dominant_pct": round(100 * top[0][1] / total), "mix": mix or dominant,
            "developed_pct": round(100 * dev / total), "tree_pct": round(100 * trees / total)}


def fetch(bb: tuple, dest: str, retries: int = 4) -> str:
    """The county box of the coverage as a GeoTIFF on disk (EPSG:5070)."""
    import pyproj
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    xs, ys = to_alb.transform([bb[0], bb[2], bb[0], bb[2]], [bb[1], bb[1], bb[3], bb[3]])
    url = WCS + f"&subset=X({min(xs):.1f},{max(xs):.1f})&subset=Y({min(ys):.1f},{max(ys):.1f})"
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = ""
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-landcover)"}),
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
        time.sleep(min(30, 3 * 2 ** attempt))
    raise SystemExit(f"MRLC WCS unreachable for the county box ({last}) — aborting rather than stamping nothing")


def run(path: str, cad_dir: str, dry: bool = False) -> dict:
    import numpy as np, pyproj, rasterio
    county = os.path.basename(path)[:-5]
    lite, st = cadio.read_lite(path, ("location.lon", "location.lat", "parcel.gross_acres"))   # streamed: giants stay under a gigabyte
    recs = [(apn, r) for apn, r in lite.items() if r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    tif = os.path.join(cad_dir, f".nlcd_{county}.tif")
    if not os.path.exists(tif):
        fetch(county_bbox(lite), tif)
    with rasterio.open(tif) as ds:
        a = ds.read(1)
        tr = ds.transform
    # The raster is not kept: the WCS answers a county in three seconds and
    # 253 uncompressed county rasters are two gigabytes the disk does not have.
    try:
        os.remove(tif)
    except OSError:
        pass
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:5070", always_xy=True)
    xs, ys = to_alb.transform(np.array([r["location.lon"] for _, r in recs], dtype=float),
                              np.array([r["location.lat"] for _, r in recs], dtype=float))
    cols = np.floor((xs - tr.c) / tr.a).astype(int)
    rows = np.floor((ys - tr.f) / tr.e).astype(int)          # tr.e is negative: rows count down from the top
    stamped = 0
    counts: dict = {}
    updates: dict = {}
    for (apn, rec), row, col in zip(recs, rows.tolist(), cols.tolist()):
        comp = composition(a, row, col, window_radius_px(rec.get("parcel.gross_acres")))
        if comp is None:
            continue
        updates[apn] = {"parcel.landcover": comp["dominant"], "parcel.landcover_mix": comp["mix"],
                        "parcel.developed_pct": comp["developed_pct"], "parcel.tree_pct": comp["tree_pct"]}
        counts[comp["dominant"]] = counts.get(comp["dominant"], 0) + 1
        stamped += 1
    if not dry:
        cadio.stamp(path, updates, st, drop=FIELDS)
    return {"parcels": len(recs), "stamped": stamped, "raster": a.shape,
            "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1])[:5])}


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
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  stamped {r['stamped']:9,d}  "
              f"raster {r['raster'][0]}x{r['raster'][1]}  {r['counts']}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

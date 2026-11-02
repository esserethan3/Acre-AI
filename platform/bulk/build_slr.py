#!/usr/bin/env python3
"""
build_slr — NOAA Office for Coastal Management's sea-level-rise inundation for
the Texas coast, from NOAA's own bulk vector downloads (coast.noaa.gov/slrdata
→ Sea_Level_Rise_Vectors/TX; one file geodatabase per coastal region, 0–10 ft
in whole feet), rasterised once here to a compact per-pixel grid:

    python3 platform/bulk/build_slr.py [--raw DIR] [--workers N]   (DIR defaults to /dev/shm/acre_raw/slr)

    data/hazards/slr_tx.json.gz
        {"meta": …, "res_deg": 1/3600, "tile": 512,
         "regions": {NAME: {"counties": [...], "origin": [x0, y1], "w", "h",
                            "tiles": {"row_col": base64(zlib(uint8 tile))}}}}

WHAT A PIXEL SAYS. One byte per 1-arc-second pixel (~31 m north-south, ~27 m
east-west on the Texas coast): the low four bits are the lowest whole foot of
sea-level rise above today's Mean Higher High Water at which NOAA maps the
pixel as inundated and CONNECTED to the ocean ("_slr_" layers, 0–10; 15 = not
through 10 ft); the high four bits the lowest foot at which NOAA maps it as a
LOW-LYING area that may flood but is not hydrologically connected ("_low_"
layers; 15 = none). 0xFF = neither through 10 ft. Tiles that are 0xFF
throughout are not stored.

WHAT IT IS NOT. NOAA calls the viewer and these data a screening-level tool:
inundation as it would appear at the highest high tides with the stated rise,
excluding wind-driven tides and storm surge, not accounting for erosion,
subsidence or future construction, from a DEM of stated vertical accuracy. A
foot of rise is not a date — no scenario or year is attached here. It is not
the FEMA flood zone, not storm surge and not this parcel's elevation.

WHERE IT APPLIES. The 22 counties of NOAA's five Texas geographies
(TX_Central, TX_North1, TX_North2, TX_South1, TX_South2, listed on NOAA's
download page). A parcel elsewhere is not evaluated; a parcel in one of those
counties outside every mapped polygon through 10 ft reads as not inundated
through 10 ft in NOAA's mapping.

Rasterising: every polygon is clipped to each 512-pixel tile before it is
burned (one connected-water polygon holds ~1.5 million vertices; burning it
whole costs minutes a level), with GDAL's OGR_ORGANIZE_POLYGONS=ONLY_CCW (the
geodatabase's ESRI ring order: holes counter-clockwise). A pixel is burned
when its centre falls inside a polygon.

Terms: NOAA Office for Coastal Management; U.S. government work.
"""
from __future__ import annotations
import argparse, base64, hashlib, json, os, sys, time, zipfile, zlib
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "hazards", "slr_tx.json.gz")
BASE = "https://chs.coast.noaa.gov/htdata/Inundation/SLR/BulkDownload/Sea_Level_Rise_Vectors/TX/{region}_slr_data_dist.zip"
PAGE = "https://coast.noaa.gov/slrdata/Sea_Level_Rise_Vectors/TX/index.html"
REGIONS = {   # NOAA's own geography lookups on the download page
    "TX_Central": ["Calhoun", "Jackson", "Matagorda", "Victoria"],
    "TX_North1": ["Hardin", "Jasper", "Jefferson", "Newton", "Orange"],
    "TX_North2": ["Brazoria", "Chambers", "Galveston", "Harris", "Liberty"],
    "TX_South1": ["Aransas", "Nueces", "Refugio", "San Patricio"],
    "TX_South2": ["Cameron", "Kenedy", "Kleberg", "Willacy"],
}
RES = 1 / 3600
TILE = 512
LEVELS = range(0, 11)
NONE = 15


def _download(url: str, path: str) -> tuple[str, int]:
    if os.path.exists(path):
        with open(path, "rb") as fh:
            b = fh.read()
        return hashlib.sha256(b).hexdigest(), len(b)
    b = restpull.fetch(url, timeout=1800, tries=4)
    with open(path + ".part", "wb") as fh:
        fh.write(b)
    os.replace(path + ".part", path)
    return hashlib.sha256(b).hexdigest(), len(b)


def _region(name: str, raw: str) -> tuple[dict, dict]:
    import numpy as np
    import pyogrio
    import pyogrio.raw
    import rasterio.features
    import rasterio.transform
    import shapely
    pyogrio.set_gdal_config_options({"OGR_ORGANIZE_POLYGONS": "ONLY_CCW"})
    zpath = os.path.join(raw, f"{name}.zip")
    sha, nbytes = _download(BASE.format(region=name), zpath)
    gdb = os.path.join(raw, f"{name}_slr_final_dist.gdb")
    if not os.path.isdir(gdb):
        with zipfile.ZipFile(zpath) as z:
            z.extractall(raw)
    layers = {n for n, _ in pyogrio.list_layers(gdb)}
    want = [(k, L) for k in ("slr", "low") for L in LEVELS]
    # most regions name a layer TX_<region>_<kind>_<n>ft; TX_Central's carry a "_Levee" suffix. The suffix is
    # recorded in the meta as published; neither NOAA's region metadata XML nor the layers' own metadata says
    # what it changes, so nothing here claims how levees were treated (checked 2026-09-23)
    lname = {}
    for k, L in want:
        for cand in (f"{name}_{k}_{L}ft", f"{name}_{k}_{L}ft_Levee"):
            if cand in layers:
                lname[(k, L)] = cand
                break
    missing = [f"{name}_{k}_{L}ft" for k, L in want if (k, L) not in lname]
    if missing:
        raise SystemExit(f"{name}: layers missing {missing}; nothing written")
    b = np.array([pyogrio.read_info(gdb, layer=lname[(k, L)])["total_bounds"] for k, L in want])
    x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
    x0 = np.floor(x0 / RES) * RES
    y1 = np.ceil(y1 / RES) * RES
    w, h = int(np.ceil((x1 - x0) / RES)), int(np.ceil((y1 - y0) / RES))
    nty, ntx = (h + TILE - 1) // TILE, (w + TILE - 1) // TILE
    conn = np.full((h, w), NONE, np.uint8)
    low = np.full((h, w), NONE, np.uint8)
    counts: dict = {}
    for kind, grid in (("slr", conn), ("low", low)):
        for L in sorted(LEVELS, reverse=True):          # lower levels overwrite higher: the lowest foot wins
            _, _, geom, _ = pyogrio.raw.read(gdb, layer=lname[(kind, L)], columns=[])
            gs = [g for g in shapely.from_wkb(geom) if g is not None and not g.is_empty]
            counts[f"{kind}_{L}ft"] = {"features": len(gs), "vertices": int(sum(shapely.get_num_coordinates(g) for g in gs))}
            tree = shapely.STRtree(gs)
            for ty in range(nty):
                for tx in range(ntx):
                    r0, c0 = ty * TILE, tx * TILE
                    th, tw = min(TILE, h - r0), min(TILE, w - c0)
                    bx0, by1 = x0 + c0 * RES, y1 - r0 * RES
                    bx1, by0 = bx0 + tw * RES, by1 - th * RES
                    hits = tree.query(shapely.box(bx0, by0, bx1, by1))
                    if len(hits) == 0:
                        continue
                    parts = [shapely.clip_by_rect(gs[i], bx0 - RES, by0 - RES, bx1 + RES, by1 + RES) for i in hits]
                    parts = [p for p in parts if not p.is_empty]
                    if not parts:
                        continue
                    tr = rasterio.transform.from_origin(bx0, by1, RES, RES)
                    m = rasterio.features.rasterize(((p, 1) for p in parts), out_shape=(th, tw), transform=tr, fill=0, dtype="uint8")
                    grid[r0:r0 + th, c0:c0 + tw][m == 1] = L
            print(f"  {name} {kind} {L} ft: {counts[f'{kind}_{L}ft']['features']} features", flush=True)
    packed = (low << 4) | conn
    tiles = {}
    for ty in range(nty):
        for tx in range(ntx):
            t = packed[ty * TILE:(ty + 1) * TILE, tx * TILE:(tx + 1) * TILE]
            if (t == 0xFF).all():
                continue
            full = np.full((TILE, TILE), 0xFF, np.uint8)
            full[:t.shape[0], :t.shape[1]] = t
            tiles[f"{ty}_{tx}"] = base64.b64encode(zlib.compress(full.tobytes(), 9)).decode("ascii")
    px = {f"connected_{L}ft_or_lower": int((conn <= L).sum()) for L in (1, 3, 6, 10)}
    return ({"counties": REGIONS[name], "origin": [float(x0), float(y1)], "w": w, "h": h, "tiles": tiles},
            {"zip": BASE.format(region=name), "sha256": sha, "bytes": nbytes, "grid": [w, h], "tiles_stored": len(tiles),
             "layer_suffix": "_Levee" if any(v.endswith("_Levee") for v in lname.values()) else None,
             "layer_suffix_note": ("NOAA publishes this region's layers with a _Levee suffix; its metadata does not say what "
                                   "that changes") if any(v.endswith("_Levee") for v in lname.values()) else None,
             "tiles_total": nty * ntx, "layers": counts, "pixels": px})


def _part(args: tuple) -> str:
    """Build one region into RAW/part_<region>.json (a finished part is reused, so an
    interrupted build resumes); returns the region name."""
    name, raw = args
    path = os.path.join(raw, f"part_{name}.json")
    if not os.path.exists(path):
        t0 = time.time()
        reg, prov = _region(name, raw)
        prov["seconds"] = round(time.time() - t0, 1)
        with open(path + ".part", "w", encoding="utf-8") as fh:
            json.dump({"region": reg, "provenance": prov}, fh)
        os.replace(path + ".part", path)
        print(f"{name}: {prov['tiles_stored']} of {prov['tiles_total']} tiles, {prov['seconds']} s", flush=True)
    return name


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=os.path.join(os.environ.get("ACRE_RAW", "/dev/shm/acre_raw"), "slr"),
                    help="scratch directory for NOAA's zips, geodatabases and per-region parts (not the repository disk)")
    ap.add_argument("--workers", type=int, default=3, help="regions built at once (each holds its region's grids and polygons in memory)")
    a = ap.parse_args()
    os.makedirs(a.raw, exist_ok=True)
    names = list(REGIONS)
    if a.workers > 1:
        from multiprocessing import Pool
        with Pool(min(a.workers, len(names))) as pool:
            done = pool.map(_part, [(n, a.raw) for n in names])
    else:
        done = [_part((n, a.raw)) for n in names]
    regions, provenance = {}, {}
    for name in done:
        with open(os.path.join(a.raw, f"part_{name}.json"), encoding="utf-8") as fh:
            d = json.load(fh)
        regions[name], provenance[name] = d["region"], d["provenance"]
        with zipfile.ZipFile(os.path.join(a.raw, f"{name}.zip")) as z:   # the vintage inside, not the server's file date
            ds = sorted(date(*i.date_time[:3]).isoformat() for i in z.infolist())
        provenance[name]["zip_contents_dated"] = [ds[0], ds[-1]]
    if set(regions) != set(REGIONS):
        raise SystemExit("not every region was built; nothing written")
    meta = {"source": "NOAA Office for Coastal Management — Sea Level Rise Viewer data, vectors for Texas (0–10 ft, whole feet), rasterised here",
            "page": PAGE, "retrieved": date.today().isoformat(), "res_deg": RES, "tile": TILE,
            "encoding": "byte = (lowest low-lying level << 4) | lowest ocean-connected level; 15 in a nibble = none through 10 ft; 0xFF tiles omitted",
            "datum": "feet above current Mean Higher High Water (MHHW)", "regions": provenance,
            "meaning": "screening-level: highest-high-tide inundation with the stated rise; excludes wind-driven tides and storm surge; "
                       "no erosion, subsidence or future construction; a foot of rise is not a date; not the FEMA flood zone",
            "terms": "NOAA Office for Coastal Management; U.S. government work"}
    mb = restpull.write(OUT, {"meta": meta, "res_deg": RES, "tile": TILE, "regions": regions})
    print(f"NOAA SLR Texas → {os.path.relpath(OUT, ROOT)} ({mb:.2f} MB): {len(regions)} regions")


if __name__ == "__main__":
    main()

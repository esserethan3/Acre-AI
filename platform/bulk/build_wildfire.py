#!/usr/bin/env python3
"""
build_wildfire — the USFS Wildfire Hazard Potential class for Texas, clipped
from the national raster once:

    python3 platform/bulk/build_wildfire.py

    data/wildfire/whp_texas.tif   WHP 2023, classified, 270 m, clipped to the
                                  Texas box and kept in the source's own CONUS
                                  Albers (EPSG:5070) so no pixel is resampled

WHAT WHP IS, AND WHAT IT IS NOT. Wildfire Hazard Potential is the Forest
Service's index of the RELATIVE potential for a fire that would be difficult
to contain — built from LANDFIRE fuels, historical ignition density and
large-fire simulation. It is not a probability that this tract burns, not an
insurance rating, and not a forecast for any year. It ranks places against
each other. The row says all of that, because "Very High wildfire hazard" is
exactly the phrase a reader will otherwise hear as a percentage.

WHY IT PAIRS WITH THE FUELS PASS RATHER THAN REPLACING IT. fuels_bulk reads
LANDFIRE's Scott & Burgan fuel model — what would burn on this ground. WHP
answers the harder question of whether a fire here would be hard to fight,
which folds in ignition history and terrain the fuel model alone cannot see.
Two tracts on identical grass can sit in different WHP classes.

THE CLASS CODES ARE READ, NOT ASSUMED. They come from the raster's own value
attribute table shipped beside it in the archive: 1 Very Low, 2 Low,
3 Moderate, 4 High, 5 Very High, 6 Non-burnable, 7 Water. Six and seven are
NOT a sixth and seventh level of hazard — they are the absence of one, and
collapsing them into an ordinal scale would rank a lake as more dangerous
than a High-hazard hillside.

The national archive is 368 MB and unpacks to a 143 MB continuous raster and
a 23 MB classified one; only the classified CONUS band is extracted, only the
Texas window is kept, and the result is 4 MB.

USFS Rocky Mountain Research Station, public domain
(www.fs.usda.gov/rds/archive/catalog/RDS-2015-0047-4).
"""
from __future__ import annotations
import argparse, os, shutil, ssl, sys, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEST = os.path.join(ROOT, "data", "wildfire")
ARCHIVE = ("https://www.fs.usda.gov/rds/archive/products/"
           "RDS-2015-0047-4/RDS-2015-0047-4_Data.zip")
MEMBER = "Data/whp2023_GeoTIF/whp2023_cls_conus.tif"
_CA = "/root/.ccr/ca-bundle.crt"

# Generously boxed Texas, in degrees; transformed to the raster's own CRS.
TX_BOX = (-107.0, 25.0, -93.0, 37.0)

# Read from whp2023_cls_conus.tif.vat.dbf, not recalled. 6 and 7 are the
# ABSENCE of hazard, not more of it, and are kept apart from the 1-5 scale.
CLASS = {1: "Very Low", 2: "Low", 3: "Moderate", 4: "High", 5: "Very High",
         6: "Non-burnable", 7: "Water"}
HAZARD_SCALE = (1, 2, 3, 4, 5)
HIGH = (4, 5)


def download(dest: str) -> str:
    if os.path.exists(dest):
        print(f"  using cached {os.path.basename(dest)} "
              f"({os.path.getsize(dest) / 1e6:.0f} MB)")
        return dest
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(ARCHIVE, headers={"User-Agent": "Mozilla/5.0"})
    print("  downloading the WHP 2023 archive (~368 MB) …")
    with urllib.request.urlopen(req, timeout=2400, context=ctx) as fh, open(dest, "wb") as out:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
    return dest


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default=os.path.join(DEST, ".whp2023.zip"))
    ap.add_argument("--keep-conus", action="store_true",
                    help="leave the extracted national raster on disk")
    a = ap.parse_args()

    import numpy as np
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds

    print("USFS Wildfire Hazard Potential 2023 → data/wildfire/whp_texas.tif")
    os.makedirs(DEST, exist_ok=True)
    download(a.zip)

    conus = os.path.join(DEST, ".whp2023_cls_conus.tif")
    if not os.path.exists(conus):
        with zipfile.ZipFile(a.zip) as z, z.open(MEMBER) as src, open(conus, "wb") as dst:
            shutil.copyfileobj(src, dst)
    print(f"  extracted the classified CONUS band ({os.path.getsize(conus) / 1e6:.0f} MB)")

    out = os.path.join(DEST, "whp_texas.tif")
    with rasterio.open(conus) as r:
        bounds = transform_bounds("EPSG:4326", r.crs, *TX_BOX)
        win = from_bounds(*bounds, transform=r.transform).round_offsets().round_lengths()
        band = r.read(1, window=win)
        prof = r.profile.copy()
        prof.update(height=band.shape[0], width=band.shape[1],
                    transform=r.window_transform(win),
                    # Deflate with a horizontal predictor on a class raster of
                    # large uniform runs: 23 MB of CONUS becomes 4 MB of Texas.
                    compress="deflate", predictor=2, tiled=True,
                    blockxsize=512, blockysize=512)
        crs, nodata = r.crs, r.nodata
    with rasterio.open(out, "w", **prof) as dst:
        dst.write(band, 1)

    vals, counts = np.unique(band, return_counts=True)
    mix = {int(v): int(c) for v, c in zip(vals, counts)}
    inside = sum(c for v, c in mix.items() if v != (nodata or 255))
    print(f"  {band.shape[1]} x {band.shape[0]} px at 270 m in {crs}; "
          f"{os.path.getsize(out) / 1e6:.1f} MB")
    for v in sorted(CLASS):
        if mix.get(v):
            print(f"    {CLASS[v]:<14} {mix[v]:>10,}  {mix[v] / inside * 100:5.1f}% of Texas pixels")
    high = sum(mix.get(v, 0) for v in HIGH)
    print(f"    High or Very High: {high:,} ({high / inside * 100:.1f}%)")

    if not a.keep_conus:
        os.remove(conus)
        print("  removed the national raster; the archive stays cached and gitignored")


if __name__ == "__main__":
    main()

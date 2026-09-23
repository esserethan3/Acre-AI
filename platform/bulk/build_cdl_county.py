#!/usr/bin/env python3
"""
build_cdl_county — the USDA NASS Cropland Data Layer clipped to a county, so a
parcel can be read against it: data/agriculture/cdl/CDL_<year>_<fips>.tif and
the sidecar data/agriculture/cdl/cdl.meta.json.

    python3 platform/bulk/build_cdl_county.py --counties Comal Kendall [--year 2025]

ACCESS. CropScape (George Mason University's CSISS host for NASS) documents a
county clip: GetCDLFile?year=Y&fips=F answers with the address of a GeoTIFF of
that county's CDL, 30 m pixels in EPSG:5070 (CONUS Albers), one byte per pixel.
Measured 2026-09-23: Comal 3.4 MB, Kendall 2.6 MB, about 5 s each. A statewide
raster would be the whole Texas CDL; this reads only the counties asked for.

WHAT A PIXEL IS. A 30 m satellite classification of one growing season, with
NASS's published per-class accuracy. Value 0 is the clip's background, outside
the county: NO DATA, kept apart from every real class, including the non-crop
ones (forest, shrubland, developed, water). It is never proof of what is
planted now, of a yield, or of an agricultural-use appraisal.

CLASS NAMES come from NASS's own county statistics already held in
data/market/ag_county_tx.json.gz (GetCDLStat, every class present in any Texas
county), so a code is named as NASS names it; a code that appears in a raster
but in no county's statistics is kept with no name and reported.

Terms: USDA NASS; U.S. government work.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull                                                                # noqa: E402

OUT = os.path.join(ROOT, "data", "agriculture", "cdl")
AG = os.path.join(ROOT, "data", "market", "ag_county_tx.json.gz")
SERVICE = "https://nassgeodata.gmu.edu/axis2/services/CDLService/GetCDLFile?year={year}&fips={fips}"


def class_names() -> tuple[dict, dict]:
    """({code: name} from NASS's county statistics, {county name: fips})."""
    with gzip.open(AG, "rt", encoding="utf-8") as fh:
        ag = json.load(fh)
    names, fips = {}, {}
    for f, c in ag["counties"].items():
        fips[c["name"]] = f
        for code, name, _acres in (c.get("cdl") or {}).get("classes") or []:
            names.setdefault(int(code), name)
    return names, fips


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--counties", nargs="+", required=True)
    ap.add_argument("--year", type=int)
    a = ap.parse_args()
    import numpy as np
    import rasterio
    with gzip.open(AG, "rt", encoding="utf-8") as fh:
        years = json.load(fh)["meta"].get("cdl_years") or []
    year = a.year or max(years)
    names, fips_of = class_names()
    os.makedirs(OUT, exist_ok=True)
    mpath = os.path.join(OUT, "cdl.meta.json")
    meta = json.load(open(mpath, encoding="utf-8")) if os.path.exists(mpath) else {}
    meta.update({
        "source": "USDA NASS Cropland Data Layer, county clips from CropScape (GetCDLFile)",
        "service": SERVICE.split("?")[0],
        "resolution_m": 30, "crs": "EPSG:5070",
        "nodata": {"0": "background: outside the county clip — no data, not a land-cover class"},
        "method_note": ("A satellite classification of one growing season at 30 m. A centroid read is the class of the ONE "
                        "pixel under the point; an outline read counts the pixels whose centres fall inside the drawn "
                        "outline. Neither is proof of current planting, yield or agricultural-use appraisal."),
        "class_names": {str(k): v for k, v in sorted(names.items())},
    })
    counties = meta.setdefault("counties", {})
    for name in a.counties:
        fips = fips_of.get(name)
        if not fips:
            print(f"  {name}: not a Texas county in the NASS store — skipped")
            continue
        xml = restpull.fetch(SERVICE.format(year=year, fips=fips), timeout=120, tries=4).decode("utf-8", "replace")
        m = re.search(r"<returnURL>([^<]+)</returnURL>", xml)
        if not m:
            print(f"  {name}: CropScape returned no file address — {xml[:160]!r}")
            continue
        raw = restpull.fetch(m.group(1), timeout=300, tries=4)
        dest = os.path.join(OUT, f"CDL_{year}_{fips}.tif")
        with open(dest + ".tmp", "wb") as fh:
            fh.write(raw)
        with rasterio.open(dest + ".tmp") as ds:
            if ds.crs.to_epsg() != 5070 or round(ds.res[0]) != 30 or ds.count != 1:
                os.remove(dest + ".tmp")
                raise SystemExit(f"{name}: unexpected raster ({ds.crs}, {ds.res}, {ds.count} bands) — nothing written")
            band = ds.read(1)
            codes, counts = np.unique(band, return_counts=True)
            shape = list(ds.shape)
        os.replace(dest + ".tmp", dest)
        present = {int(c): int(n) for c, n in zip(codes, counts)}
        unnamed = sorted(c for c in present if c and c not in names)
        counties[fips] = {"name": name, "year": year, "file": os.path.basename(dest),
                          "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "shape": shape,
                          "retrieved": date.today().isoformat(), "source_url": m.group(1),
                          "pixels_by_class": {str(k): v for k, v in sorted(present.items())},
                          "unnamed_classes": unnamed}
        print(f"  {name} ({fips}): CDL {year} {shape[0]}x{shape[1]} px, {len(raw) / 1e6:.1f} MB, "
              f"{len(present) - (1 if 0 in present else 0)} classes, background {present.get(0, 0):,} px"
              + (f", unnamed codes {unnamed}" if unnamed else ""))
    with open(mpath + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(mpath + ".tmp", mpath)
    return 0


if __name__ == "__main__":
    sys.exit(main())

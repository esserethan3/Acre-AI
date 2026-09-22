#!/usr/bin/env python3
"""
build_prism_normals — PRISM's 1991–2020 precipitation normals over Texas, the
annual grid and the twelve monthly grids, at 4 km.

    python3 platform/bulk/build_prism_normals.py            # reads data/water/raw/prism/*.zip
    python3 platform/bulk/build_prism_normals.py --fetch    # downloads the thirteen zips first

WHAT THIS ADDS TO WHAT IS HELD. The rainfall line already reads a 1981–2010
normal from TWDB's NRCS/PRISM shapefile: one-inch BANDS, a 2014 file, and an
annual figure only. This is the current normal period (1991–2020), the grid
itself rather than bands drawn from it, and the twelve months beside the year,
so a parcel can be told not just how much falls but WHEN — the share that falls
in the warm season, the wettest and driest months — which is what an irrigation
or storage question actually turns on.

THE SOURCE, EXACTLY.

    https://data.prism.oregonstate.edu/normals/us/4km/ppt/monthly/
        prism_ppt_us_25m_2020_avg_30y.zip        annual
        prism_ppt_us_25m_2020MM_avg_30y.zip      months 01..12

"25m" is PRISM's code for 2.5 arc-minutes (~4 km); "2020_avg_30y" is the
1991–2020 normal, dataset version M4, created 2022-11-29 per the info file in
each zip. The grids are GeoTIFF, EPSG:4269, 0.041667-degree cells, millimetres,
nodata -9999. PRISM's own note: the 4 km grid is a resampling of the 800 m
modelled grid, and the 800 m annual (63 MB) is the finer product this box has
not pulled for want of disk.

A NORMAL IS A 30-YEAR MEAN AT A 4 KM CELL. It is not a measurement at any parcel,
not a forecast, and not this year. The cell a centroid falls in is reported with
the cell size so the resolution is never mistaken for precision.

THE STORE IS COMPACT ON PURPOSE. The Texas window is 263 rows by 330 columns,
about 87,000 cells, and thirteen layers of float32 JSON would be 15 MB of
digits. Each layer is stored as int16 tenths of a millimetre, little-endian,
base64 — 2.9 MB for all thirteen — with the window's affine transform so a
reader indexes a cell from a coordinate without a raster library.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import os
import struct
import urllib.request
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "prism")
OUT = os.path.join(ROOT, "data", "water", "prism_normals.json")

BASE = "https://data.prism.oregonstate.edu/normals/us/4km/ppt/monthly"
STEM = "prism_ppt_us_25m_2020{m}_avg_30y"
MONTHS = ["", "01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"]   # "" = annual

# The Texas window, with a cell of margin: lon -107.0..-93.4, lat 25.8..36.6.
WEST, EAST, SOUTH, NORTH = -107.05, -93.35, 25.75, 36.65
NODATA = -9999.0


def fetch() -> None:
    os.makedirs(RAW, exist_ok=True)
    for m in MONTHS:
        name = STEM.format(m=m) + ".zip"
        dest = os.path.join(RAW, name)
        if os.path.exists(dest):
            continue
        print(f"  fetching {name}")
        req = urllib.request.Request(f"{BASE}/{name}", headers={"User-Agent": "acre-ai/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as fh:
            fh.write(r.read())


def _read(m: str):
    """(array in mm, transform, info text) for one layer, via rasterio."""
    import rasterio
    from rasterio.io import MemoryFile
    stem = STEM.format(m=m)
    z = zipfile.ZipFile(os.path.join(RAW, stem + ".zip"))
    info = z.read(stem + ".info.txt").decode("utf-8", "replace")
    with MemoryFile(z.read(stem + ".tif")) as mf, mf.open() as ds:
        if str(ds.crs) != "EPSG:4269":
            raise SystemExit(f"{stem}: expected EPSG:4269, got {ds.crs}")
        arr = ds.read(1)
        return arr, ds.transform, ds.nodata, info


def _window(transform, shape):
    """Row/col bounds of the Texas window inside the CONUS grid."""
    import rasterio.transform as rt
    r0, c0 = rt.rowcol(transform, WEST, NORTH)
    r1, c1 = rt.rowcol(transform, EAST, SOUTH)
    r0, r1 = max(0, min(r0, r1)), min(shape[0], max(r0, r1) + 1)
    c0, c1 = max(0, min(c0, c1)), min(shape[1], max(c0, c1) + 1)
    # rowcol() hands back numpy ints, which json refuses; the window is plain ints.
    return int(r0), int(r1), int(c0), int(c1)


def _pack(arr, nodata) -> str:
    """int16 tenths of a millimetre, little-endian, base64; nodata → -32768."""
    import numpy as np
    a = arr.astype("float64")
    bad = (a == nodata) | ~np.isfinite(a)
    v = np.rint(a * 10.0).clip(-32767, 32767).astype("<i2")
    v[bad] = -32768
    return base64.b64encode(v.tobytes()).decode("ascii")


def build() -> dict:
    import numpy as np
    layers, meta_info = {}, None
    r0 = r1 = c0 = c1 = None
    tf = None
    for m in MONTHS:
        arr, transform, nodata, info = _read(m)
        if tf is None:
            tf = transform
            r0, r1, c0, c1 = _window(transform, arr.shape)
            meta_info = info
        elif transform != tf:
            raise SystemExit(f"month {m or 'annual'}: grid transform differs from the annual grid")
        win = arr[r0:r1, c0:c1]
        layers["annual" if m == "" else f"m{m}"] = _pack(win, nodata if nodata is not None else NODATA)
    assert tf is not None and r0 is not None and c0 is not None and r1 is not None and c1 is not None
    # The window's own affine: origin at its top-left corner, same cell size.
    west, north = tf.c + c0 * tf.a, tf.f + r0 * tf.e
    rows, cols = r1 - r0, c1 - c0
    # A check the store must pass: the annual normal is the sum of the months
    # to within rounding, because that is what a normal IS.
    a = np.frombuffer(base64.b64decode(layers["annual"]), dtype="<i2").astype("float64")
    s = np.zeros_like(a)
    for m in MONTHS[1:]:
        s = s + np.frombuffer(base64.b64decode(layers[f"m{m}"]), dtype="<i2").astype("float64")
    ok = (a > -32768)
    diff = np.abs(a[ok] - s[ok]) / 10.0
    version = next((ln.split(":", 1)[1].strip() for ln in (meta_info or "").splitlines()
                    if ln.startswith("PRISM_DATASET_VERSION")), None)
    created = next((ln.split(":", 1)[1].strip() for ln in (meta_info or "").splitlines()
                    if ln.startswith("PRISM_DATASET_CREATE_DATE")), None)
    meta = {
        "version": "prism-normals-1",
        "source": "PRISM Climate Group, Oregon State University — 30-year precipitation normals 1991–2020, 4 km "
                  "(2.5 arc-minute), annual and monthly",
        "source_url": BASE,
        "period": "1991-2020",
        "published": f"{created[:4]}-{created[4:6]}-{created[6:8]}" if created and len(created) >= 8 else None,
        "prism_dataset_version": version,
        "retrieved": "2026-09-21",
        "crs": "EPSG:4269",
        "units": "millimetres; stored as int16 tenths of a millimetre, little-endian, base64; -32768 = no data",
        "cell_deg": abs(tf.a),
        "cell_km_approx": 4,
        "window": {"west": west, "north": north, "rows": rows, "cols": cols,
                   "note": "cell (r, c) covers lon [west + c*cell, west + (c+1)*cell), lat (north - (r+1)*cell, north - r*cell]"},
        "layers": ["annual"] + [f"m{m}" for m in MONTHS[1:]],
        "check_annual_equals_sum_of_months": {"cells": int(ok.sum()), "max_abs_diff_mm": round(float(diff.max()), 2),
                                              "p99_abs_diff_mm": round(float(np.percentile(diff, 99)), 2)},
        "is_not": "a 30-year mean at a 4 km cell — not a measurement at any parcel, not a forecast, not this year, "
                  "and not recharge: precipitation minus evapotranspiration is not recharge without a validated method",
        "finer_product_not_pulled": "the 800 m annual grid (prism_ppt_us_30s_2020_avg_30y.zip, 63 MB) — this box "
                                    "had no disk for it; the 4 km grid is PRISM's own resampling of it",
        "terms": "PRISM data are free for use with attribution to the PRISM Climate Group, Oregon State University",
    }
    return {"meta": meta, "layers": layers}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    if a.fetch:
        fetch()
    for m in MONTHS:
        p = os.path.join(RAW, STEM.format(m=m) + ".zip")
        if not os.path.exists(p):
            raise SystemExit(f"{p} missing — run with --fetch")
    d = build()
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    m = d["meta"]
    w = m["window"]
    print(f"PRISM {m['period']} ppt normals, {len(m['layers'])} layers over a {w['rows']}x{w['cols']} Texas window "
          f"at {m['cell_deg']:.5f} deg")
    c = m["check_annual_equals_sum_of_months"]
    print(f"  annual = sum of months on {c['cells']:,} cells to {c['max_abs_diff_mm']} mm (p99 {c['p99_abs_diff_mm']} mm)")
    print(f"  wrote {a.out} ({os.path.getsize(a.out) / 1048576:.2f} MB)")


if __name__ == "__main__":
    main()

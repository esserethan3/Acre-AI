#!/usr/bin/env python3
"""NOAA Atlas 14 design-storm rainfall for Texas → data/water/designstorm.npz.

What. NOAA's Hydrometeorological Design Studies Center publishes the Texas
precipitation-frequency atlas (Atlas 14 Volume 11, 2018) as 30-arc-second
grids, one per return period and duration, in thousandths of an inch on a
NAD83 geographic grid (1,579 × 1,282 cells, -9 where missing). This builder
pulls the 24-hour grids for the 2-, 10-, 25-, 100- and 500-year return
periods, checks that every grid shares one header, and packs them as
hundredths of an inch (int16, -1 where missing) with the header beside
them, about 1.8 MB for the five. The partial-duration-series estimates are
the grid's own; NOAA's 90% confidence limits ship as separate grids ("l"
and "u" files) and are not carried.

What it is not. A precipitation-frequency estimate is a depth for a grid
cell about 800 m across, not a drainage design, not a flood finding and
not a measurement at a parcel; county and city drainage criteria name the
storm a plan must carry. The site line (designstorm.py) says so.

Source (read 2026-09-15):
  https://hdsc.nws.noaa.gov/pub/hdsc/data/tx/tx{ari}yr24ha.zip   (ari in 2, 10, 25, 100, 500)
  metadata inside each zip: "Precipitation Frequency for Texas, USA - NOAA Atlas 14 Volume 11",
  published 2018-09-26; use constraint: acknowledge NOAA/NWS Office of Water Prediction, HDSC.

Usage:
  python3 platform/bulk/build_designstorm.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import io
import json
import os
import sys
import urllib.request
import zipfile

VERSION = "designstorm-1"
UA = "Mozilla/5.0 (ACRE AI; design storms)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "designstorm.npz")
META_PATH = os.path.join(ROOT, "data", "water", "designstorm.meta.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "atlas14")
URL = "https://hdsc.nws.noaa.gov/pub/hdsc/data/tx/tx{ari}yr24ha.zip"
ARIS = (2, 10, 25, 100, 500)
DURATION = "24-hour"
NODATA_IN = -9          # NOAA's sentinel, thousandths of an inch
NODATA = -1             # ours, hundredths of an inch
HEADER_KEYS = ("ncols", "nrows", "xllcorner", "yllcorner", "cellsize")


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return resp.read()


def _cached_zip(path: str, url: str, do_download: bool) -> bytes | None:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as fh:
            return fh.read()
    if not do_download:
        return None
    try:
        data = _get(url)
    except (OSError, ValueError) as exc:
        print(f"  {url}: download failed ({exc})", file=sys.stderr)
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh:
        fh.write(data)
    os.replace(path + ".part", path)
    return data


def parse_asc(text: str):
    """(header, int32 array rows×cols) from an ESRI ASCII grid; the header
    keys are lower-cased and NODATA_value is kept as the source wrote it."""
    import numpy as np
    lines = text.splitlines()
    hdr: dict = {}
    i = 0
    while i < len(lines) and lines[i].split() and lines[i].split()[0][0].isalpha():
        k, v = lines[i].split()[:2]
        hdr[k.lower()] = float(v)
        i += 1
    body = "\n".join(lines[i:])
    arr = np.loadtxt(io.StringIO(body), dtype=np.int32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return hdr, arr


def asc_from_zip(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".asc")]
        if not names:
            raise ValueError("no .asc grid in the archive")
        return z.read(names[0]).decode("ascii", "replace")


def pack(arr, nodata_in: int = NODATA_IN):
    """Thousandths of an inch (int32) → hundredths (int16), missing → NODATA."""
    import numpy as np
    out = np.rint(arr / 10.0).astype(np.int16)
    out[(arr == nodata_in) | (arr < 0)] = NODATA         # NOAA's -9, or any negative: no depth is below zero
    return out


def write_store(grids: dict, header: dict, out_path: str = OUT_PATH, meta_path: str = META_PATH, extra: dict | None = None) -> dict:
    """grids: {ari: int16 hundredths array}. Writes the npz and its meta."""
    import numpy as np
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    arrays = {f"y{ari}": g for ari, g in sorted(grids.items())}
    with open(out_path + ".tmp", "wb") as fh:
        np.savez_compressed(fh, **arrays)
    os.replace(out_path + ".tmp", out_path)
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "atlas": "NOAA Atlas 14 Volume 11 (Texas), published 2018-09-26",
            "series": "partial duration series estimates (per NOAA's grid metadata); 90% confidence limits not carried",
            "duration": DURATION, "return_periods_years": sorted(grids), "units": "hundredths of an inch (NOAA's thousandths rounded); -1 where NOAA's grid is missing",
            "crs": "NAD83 geographic (EPSG:4269), cells 30 arc-seconds, row 0 at the north edge",
            "header": {k: header[k] for k in HEADER_KEYS if k in header}, "nodata": NODATA,
            "acknowledgement": "NOAA/National Weather Service, Office of Water Prediction, Hydrometeorological Design Studies Center (HDSC)",
            "source": URL, "note": "a depth for a grid cell about 800 m across, not a drainage design and not a flood finding"}
    meta.update(extra or {})
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1, sort_keys=True)
    os.replace(meta_path + ".tmp", meta_path)
    return meta


def build(out_path: str = OUT_PATH, meta_path: str = META_PATH, raw_dir: str = RAW_DIR, do_download: bool = True, aris=ARIS) -> dict:
    grids: dict = {}
    header = None
    for ari in aris:
        data = _cached_zip(os.path.join(raw_dir, f"tx{ari}yr24ha.zip"), URL.format(ari=ari), do_download)
        if data is None:
            print(f"  {ari}-year grid unavailable; skipped", file=sys.stderr)
            continue
        hdr, arr = parse_asc(asc_from_zip(data))
        if int(hdr.get("nodata_value", NODATA_IN)) != NODATA_IN:
            raise ValueError(f"{ari}-year grid: unexpected NODATA {hdr.get('nodata_value')}")
        key = tuple(hdr.get(k) for k in HEADER_KEYS)
        if header is None:
            header = hdr
        elif tuple(header.get(k) for k in HEADER_KEYS) != key:
            raise ValueError(f"{ari}-year grid header differs from the first grid's: {key}")
        grids[ari] = pack(arr)
    if not grids:
        raise SystemExit("no grid could be read; nothing written")
    extra = {"cells_with_values": {str(a): int((g != NODATA).sum()) for a, g in grids.items()}}
    assert header is not None                                   # set by the first grid read
    return write_store(grids, header, out_path, meta_path, extra)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"Atlas 14 {DURATION} grids for {m['return_periods_years']}-year return periods, "
          f"{m['header'].get('ncols'):.0f}×{m['header'].get('nrows'):.0f} cells → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

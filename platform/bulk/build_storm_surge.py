#!/usr/bin/env python3
"""NOAA's storm surge risk maps for the Texas coast (National Hurricane Center, SLOSH MOMs, version 4)
→ data/water/storm_surge.json.gz.

WHAT IT IS. NHC's Storm Surge Unit runs the SLOSH model over tens of thousands of hypothetical hurricanes in each of its
basins, varying the category, forward speed, radius of maximum winds, landfall and direction, and keeps for each model
cell the highest water any of them raised: the Maximum of MEOWs (MOM), one per hurricane category, here from a high tide
initial water level. NHC merges the basins into one seamless water surface, subtracts the ground (NOAA OCM's coastal
DEMs, else USGS 3DEP, resampled to about 10 m) and bins the water's depth above the ground in whole feet: class 1 is 0
to 1 ft, class 20 is 19 to 20 ft, class 21 is more than 20 ft, and 99 marks the levee systems NHC does not assess. Water
bodies (masked with NHD) and dry ground are no data. Version 4 (Texas to Maine, reprocessed in June 2026) uses the SLOSH
grids completed in mid-2025.

WHAT IT IS NOT. NHC's own words: the maps "illustrate the scale of potential flooding, not the exact location", "should
only be used as a tool for general education/awareness of the storm surge hazard at a city/community level (not for a
parcel level or grid cell assessment)", and do not account for erosion, subsidence, sea-level change or future
construction. Surge can reach beyond the SLOSH grids; the maps are not the evacuation zones, and they are not for
permitting or legal purposes. A MOM is the near worst case for its category, not one storm and not a probability.

WHAT IS KEPT. The Texas window (98.0° W to 93.4° W, 25.75° N to 30.6° N) is summed into cells of 7.5 arc-seconds (about
230 m north to south and 200 m east to west on the Texas coast), each 10 m pixel to the cell holding its centre. For
each cell and category: the share of its pixels mapped as flooded ground, and as flooded more than 3, 6 and 9 ft deep
(the depths NHC's Potential Storm Surge Flooding Map steps at, beside 1 ft), in half-percent steps with at least one
step wherever any pixel is; and the share inside a levee system NHC marks, which is the same in every category
(checked). Cells within about 5 km of a Texas county are kept, in tiles of 128 by 128 cells; a tile with nothing
flooded or leveed is not stored. The reader sums the cells within the parcel's reach of the centroid, never one pixel:
NHC's maps show the scale of an area's flooding, not a spot's.

The GeoTIFFs are inflated to RAM scratch (up to 0.9 GB each) and deleted once summed, unless --keep.

On 2026-11-07, of the cells whose centre lies in a Texas county, 145,840 hold flooded ground at Category 1 and 428,727
at Category 5, in 23 counties; 8,748 hold leveed ground, in Brazoria (Freeport), Galveston (Texas City), Jefferson (Port
Arthur) and Matagorda counties.

Source: https://www.nhc.noaa.gov/nationalsurge/ (US_SLOSH_MOM_Inundation_v4.zip, 1.65 GB). Only the five category
GeoTIFFs and their metadata are read, by byte range, each checked against the archive's size and CRC-32. U.S.
government work, public domain. Reads under netrule.py: a 403 or 407 stops the build, never retried.

Usage:
  python3 platform/bulk/build_storm_surge.py [--raw DIR] [--keep]   (DIR defaults to /dev/shm/acre_raw/surge)
"""
from __future__ import annotations

import argparse
import base64
import gzip
import io
import json
import os
import re
import struct
import sys
import time
import urllib.request
import zipfile
import zlib
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import retry                                          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "storm_surge.json.gz")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
RAW = "/dev/shm/acre_raw/surge"
PAGE = "https://www.nhc.noaa.gov/nationalsurge/"
ZIP = "https://www.nhc.noaa.gov/gis/hazardmaps/US_SLOSH_MOM_Inundation_v4.zip"
MEMBER = "us_Category{k}_MOM_Inundation_HIGH.tif"
UA = "Mozilla/5.0 (ACRE AI; storm surge risk maps)"
CATEGORIES = (1, 2, 3, 4, 5)
WEST, EAST, SOUTH, NORTH = -98.0, -93.4, 25.75, 30.6
CELL_AS = 7.5                                  # arc-seconds a side
CELL = CELL_AS / 3600.0
TILE = 128                                     # cells a side
SHARE_STEPS = 200                              # a share is kept in half-percent steps
NEAR_TX_DEG = 0.05                             # cells within about 5 km of a Texas county are kept
FLOODED_MAX, LEVEED, NODATA = 21, 99, 255
PIXEL_DEG = 8.983152841195154e-05              # NHC's grid: 10 m at the equator, in degrees of NAD83
BANDS = ((0, "flooded"), (3, "over3"), (6, "over6"), (9, "over9"))   # ft above the ground; NHC's own map uses 1, 3, 6 and 9
PLANES = [f"{b}_{k}" for k in CATEGORIES for _ft, b in BANDS] + ["leveed"]


class Ranged(io.RawIOBase):
    """The archive read by byte range under the network rule: zipfile reads its directory through this."""

    def __init__(self, url: str):
        self.url, self.pos, self.reads = url, 0, 0

        def head():
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return int(r.headers["Content-Length"]), r.headers.get("Last-Modified")
        self.size, self.modified = retry(head, url)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else (self.pos + off if whence == 1 else self.size + off)
        return self.pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.size - self.pos
        n = min(n, self.size - self.pos)
        if n <= 0:
            return b""
        b = _range(self.url, self.pos, n)
        self.reads += 1
        self.pos += len(b)
        return b

    def readinto(self, buf):
        b = self.read(len(buf))
        buf[:len(b)] = b
        return len(b)


def _range(url: str, start: int, n: int) -> bytes:
    def get():
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Range": f"bytes={start}-{start + n - 1}"})
        with urllib.request.urlopen(req, timeout=120) as r:
            if r.status != 206:
                raise RuntimeError(f"{url}: answered {r.status} to a byte range, not 206; nothing is written")
            b = r.read()
        if len(b) != n:
            raise OSError(f"{len(b):,} of {n:,} bytes at {start:,}")
        return b
    return retry(get, f"{url} bytes {start:,}+{n:,}")


def member_start(url: str, info: zipfile.ZipInfo) -> int:
    """Where a member's compressed bytes begin: after its local header, whose name and extra fields have their own lengths."""
    h = _range(url, info.header_offset, 30)
    sig, *_x, nlen, xlen = struct.unpack("<IHHHHHIIIHH", h)
    if sig != 0x04034B50:
        raise RuntimeError(f"{info.filename}: no local header at {info.header_offset:,}; nothing is written")
    return info.header_offset + 30 + nlen + xlen


def fetch_member(url: str, info: zipfile.ZipInfo, path: str) -> None:
    """One deflated member, read in one ranged stream and inflated to path, held to the archive's size and CRC-32."""
    if info.compress_type != zipfile.ZIP_DEFLATED:
        raise RuntimeError(f"{info.filename}: compression {info.compress_type}, not deflate; nothing is written")
    start = member_start(url, info)

    def get():
        req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                   "Range": f"bytes={start}-{start + info.compress_size - 1}"})
        d, got, crc, size = zlib.decompressobj(-15), 0, 0, 0
        with urllib.request.urlopen(req, timeout=300) as r, open(path + ".part", "wb") as fh:
            if r.status != 206:
                raise RuntimeError(f"{url}: answered {r.status} to a byte range, not 206; nothing is written")
            while True:
                b = r.read(1 << 22)
                if not b:
                    break
                got += len(b)
                x = d.decompress(b)
                fh.write(x)
                crc, size = zlib.crc32(x, crc), size + len(x)
            x = d.flush()
            fh.write(x)
            crc, size = zlib.crc32(x, crc), size + len(x)
        if got != info.compress_size or size != info.file_size or crc != info.CRC:
            raise OSError(f"{info.filename}: {got:,} of {info.compress_size:,} bytes, {size:,} of {info.file_size:,} "
                          f"inflated, CRC {crc:08x} against {info.CRC:08x}")
        os.replace(path + ".part", path)
    retry(get, f"{url} → {info.filename}")


def _crc_of(path: str) -> int:
    crc = 0
    with open(path, "rb") as fh:
        while True:
            b = fh.read(1 << 24)
            if not b:
                return crc
            crc = zlib.crc32(b, crc)


def raster(url: str, info: zipfile.ZipInfo, raw: str) -> str:
    """The category's GeoTIFF on RAM scratch: kept when it matches the archive's size and CRC-32, else read again."""
    os.makedirs(raw, exist_ok=True)
    p = os.path.join(raw, os.path.basename(info.filename))
    if not (os.path.exists(p) and os.path.getsize(p) == info.file_size and _crc_of(p) == info.CRC):
        fetch_member(url, info, p)
    return p


def processed(xml: bytes) -> str | None:
    """The FGDC metadata's publication date (YYYYMMDD → YYYY-MM-DD)."""
    m = re.search(rb"<pubdate>\s*(\d{8})\s*</pubdate>", xml)
    if not m:
        return None
    d = m.group(1).decode()
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def grid() -> tuple[int, int]:
    return round((EAST - WEST) / CELL), round((NORTH - SOUTH) / CELL)


def summed(path: str) -> dict:
    """Per cell of the Texas window, from one category: its pixels flooded, flooded more than 3, 6 and 9 ft deep, and
    leveed, and all its pixels."""
    import numpy as np
    import rasterio
    from rasterio.windows import Window
    nx, ny = grid()
    with rasterio.open(path) as ds:
        T = ds.transform
        if ds.dtypes[0] != "uint8" or ds.nodata != NODATA or ds.crs.to_epsg() != 4269 \
                or abs(T.a - PIXEL_DEG) > 1e-12 or abs(T.e + PIXEL_DEG) > 1e-12 or T.b or T.d:
            raise RuntimeError(f"{path}: {ds.dtypes[0]}, nodata {ds.nodata}, {ds.crs}, pixel {T.a!r} × {T.e!r} — not the "
                               "grid read on 2026-11-07; nothing is written")
        c0, c1 = int((WEST - T.c) // T.a), int(-((T.c - EAST) // T.a))
        r0, r1 = int((T.f - NORTH) // -T.e), int(-((SOUTH - T.f) // -T.e))
        if c0 < 0 or r0 < 0 or c1 > ds.width or r1 > ds.height:
            raise RuntimeError(f"{path}: the Texas window reaches past the raster; nothing is written")
        cols, rows = np.arange(c0, c1), np.arange(r0, r1)
        cx = np.floor((T.c + (cols + 0.5) * T.a - WEST) / CELL).astype(np.int64)
        cy = np.floor((NORTH - (T.f + (rows + 0.5) * T.e)) / CELL).astype(np.int64)
        okx, oky = (cx >= 0) & (cx < nx), (cy >= 0) & (cy < ny)
        total = np.outer(np.bincount(cy[oky], minlength=ny), np.bincount(cx[okx], minlength=nx)).ravel()
        bands = {b: np.zeros(nx * ny, np.int64) for _ft, b in BANDS}
        leveed = np.zeros(nx * ny, np.int64)
        hist = np.zeros(256, np.int64)
        STEP = 2048
        for r in range(r0, r1, STEP):
            h = min(STEP, r1 - r)
            a = ds.read(1, window=Window(c0, r, c1 - c0, h))  # pyright: ignore[reportCallIssue]
            ri, ci = np.nonzero(a != NODATA)
            if not len(ri):
                continue
            v = a[ri, ci].astype(np.int64)
            hist += np.bincount(v, minlength=256)
            keep = oky[ri + (r - r0)] & okx[ci]
            ri, ci, v = ri[keep], ci[keep], v[keep]
            ids = cy[ri + (r - r0)] * nx + cx[ci]
            f = v <= FLOODED_MAX
            for ft, b in BANDS:                          # class c is c - 1 to c ft, so more than ft is class ft + 1 up
                bands[b] += np.bincount(ids[f & (v > ft)], minlength=nx * ny)
            leveed += np.bincount(ids[v == LEVEED], minlength=nx * ny)
        odd = [i for i in range(256) if hist[i] and not (1 <= i <= FLOODED_MAX or i == LEVEED)]
        if odd:
            raise RuntimeError(f"{path}: classes {odd} are none of 1–{FLOODED_MAX} or {LEVEED}; nothing is written")
    # mapped ground in the window's west column of cells, or its north or south row, would mean the window cuts the
    # Texas coast short (its east edge lies in Louisiana on purpose)
    mapped = (bands["flooded"] + leveed).reshape(ny, nx)
    edge = int(mapped[:, 0].sum() + mapped[0, :].sum() + mapped[-1, :].sum())
    if edge:
        raise RuntimeError(f"{path}: {edge:,} mapped pixels in the window's west, north or south cells; nothing is written")
    return {**bands, "leveed": leveed, "total": total, "classes": {int(i): int(hist[i]) for i in range(256) if hist[i]}}


def near_texas(nx: int, ny: int):
    """The county holding each cell's centre (-1 for none), and which cells lie within NEAR_TX_DEG of a Texas county:
    the counties burned on the cell grid at the cells' centres, then widened by the cells NEAR_TX_DEG spans."""
    import numpy as np
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    from scipy.ndimage import binary_dilation
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    names = [f["properties"]["name"] for f in feats]
    burned = rasterize(((f["geometry"], i + 1) for i, f in enumerate(feats)), out_shape=(ny, nx),
                       transform=Affine(CELL, 0, WEST, 0, -CELL, NORTH), fill=0, dtype="int32")
    assert burned is not None                       # an array, given out_shape and no file to write
    r = int(np.ceil(NEAR_TX_DEG / CELL))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    near = np.asarray(binary_dilation(burned > 0, structure=(xx ** 2 + yy ** 2) <= r * r), dtype=bool)
    return near.ravel(), (burned.astype(np.int64) - 1).ravel(), names


def encode(planes: dict, nx: int, ny: int, keep) -> dict:
    """{"row_col": base64(zlib(the planes of one tile, one after another, each TILE × TILE bytes))} for tiles with
    anything flooded or leveed."""
    import numpy as np
    stack = np.stack([planes[p].reshape(ny, nx) for p in PLANES])
    k = keep.reshape(ny, nx)
    tiles = {}
    for tr in range(0, ny, TILE):
        for tc in range(0, nx, TILE):
            blk = np.zeros((len(PLANES), TILE, TILE), np.uint8)
            sub = stack[:, tr:tr + TILE, tc:tc + TILE] * k[tr:tr + TILE, tc:tc + TILE]
            blk[:, :sub.shape[1], :sub.shape[2]] = sub
            if blk.any():
                tiles[f"{tr // TILE}_{tc // TILE}"] = base64.b64encode(zlib.compress(blk.tobytes(), 9)).decode("ascii")
    return tiles


def build(out_path: str = OUT, raw: str = RAW, keep_rasters: bool = False) -> dict:
    import numpy as np
    read = datetime.now(timezone.utc)
    src = Ranged(ZIP)
    z = zipfile.ZipFile(src)
    by = {os.path.basename(i.filename): i for i in z.infolist()}
    nx, ny = grid()
    planes, cats, leveed_ref = {}, {}, None
    xml_dates = {}
    for k in CATEGORIES:
        name = MEMBER.format(k=k)
        if name not in by:
            raise RuntimeError(f"{name} is not in {ZIP}; nothing is written")
        xml_dates[k] = processed(z.read(by[name + ".xml"].filename)) if name + ".xml" in by else None
        t0 = time.time()
        p = raster(ZIP, by[name], raw)
        s = summed(p)
        if not keep_rasters:
            os.remove(p)
        tot = np.maximum(s["total"], 1)

        def steps(x):
            return np.where(x > 0, np.maximum(1, np.rint(x * SHARE_STEPS / tot)), 0).astype(np.uint8)
        for _ft, b in BANDS:
            planes[f"{b}_{k}"] = steps(s[b])
        lv = steps(s["leveed"])
        if leveed_ref is None:
            leveed_ref = lv
        elif not np.array_equal(leveed_ref, lv):
            raise RuntimeError(f"Category {k}: the leveed cells differ from Category 1's; nothing is written")
        cats[k] = {"member": by[name].filename, "bytes": by[name].file_size, "crc32": f"{by[name].CRC:08x}",
                   "flooded_cells": int((s["flooded"] > 0).sum()), "flooded_pixels": int(s["flooded"].sum()),
                   "pixels_over_ft": {str(ft): int(s[b].sum()) for ft, b in BANDS[1:]},
                   "deepest_class": max(c for c in s["classes"] if c <= FLOODED_MAX), "classes": s["classes"],
                   "processed": xml_dates[k],
                   "seconds": round(time.time() - t0, 1)}
        print(f"Category {k}: {cats[k]['flooded_cells']:,} cells flooded, deepest class {cats[k]['deepest_class']} "
              f"({cats[k]['seconds']} s)", flush=True)
    assert leveed_ref is not None                   # every category was read, the first of them set it
    planes["leveed"] = leveed_ref
    near, county, names = near_texas(nx, ny)
    tiles = encode(planes, nx, ny, near)
    by_county = {}
    for k in CATEGORIES:
        hit = (planes[f"flooded_{k}"] > 0) & near & (county >= 0)
        for gi, n in zip(*np.unique(county[hit], return_counts=True)):
            by_county.setdefault(names[gi], {})[str(k)] = int(n)
    hit = np.zeros(nx * ny, bool)
    for k in CATEGORIES:
        hit |= planes[f"flooded_{k}"] > 0
    for gi, n in zip(*np.unique(county[hit & near & (county >= 0)], return_counts=True)):
        by_county.setdefault(names[gi], {})["any"] = int(n)
    hit = (planes["leveed"] > 0) & near & (county >= 0)
    for gi, n in zip(*np.unique(county[hit], return_counts=True)):
        by_county.setdefault(names[gi], {})["leveed"] = int(n)
    meta = {"source": "NOAA National Hurricane Center, National Storm Surge Risk Maps, version 4 (SLOSH MOMs, high tide "
                      "initial water level), Texas to Maine",
            "page": PAGE, "zip": ZIP, "zip_bytes": src.size, "zip_modified": src.modified,
            "processed": next((d for d in xml_dates.values() if d), None),
            "retrieved": read.date().isoformat(), "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "window": {"west": WEST, "east": EAST, "south": SOUTH, "north": NORTH}, "cell_arcsec": CELL_AS,
            "grid": [nx, ny], "tile": TILE, "planes": PLANES, "share_steps": SHARE_STEPS,
            "encoding": ("per tile, base64(zlib) of the planes in order, each tile × tile bytes, rows north to south: "
                         "flooded_k, over3_k, over6_k, over9_k = the share of the cell's pixels NHC maps as flooded ground "
                         "at Category k, and flooded more than 3, 6 and 9 ft deep, in 1/200 steps (at least 1 where any); "
                         "leveed = the share inside a levee system NHC marks (99), the same at every category"),
            "kept": f"cells whose centre lies within {NEAR_TX_DEG}° of a Texas county; tiles with nothing flooded or leveed omitted",
            "tiles_stored": len(tiles), "categories": cats, "counties": dict(sorted(by_county.items())),
            "meaning": ("the near worst case for each hurricane category at high tide, the highest water of thousands of "
                        "modeled storms, as feet of water above the ground; NHC: the scale of potential flooding, not the "
                        "exact location, for awareness at a city or community level, not a parcel or grid cell "
                        "assessment; no erosion, subsidence, sea-level change or future construction; surge can reach "
                        "beyond the SLOSH grids; not the evacuation zones"),
            "terms": "NOAA National Hurricane Center; U.S. government work, public domain"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with gzip.open(out_path + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump({"meta": meta, "tiles": tiles}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", default=RAW, help="RAM scratch for the inflated GeoTIFFs (default %(default)s)")
    ap.add_argument("--keep", action="store_true", help="keep the inflated GeoTIFFs after summing them")
    a = ap.parse_args(argv)
    m = build(raw=a.raw, keep_rasters=a.keep)
    print(f"{m['tiles_stored']} tiles, {len(m['counties'])} counties, processed {m['processed']} → {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

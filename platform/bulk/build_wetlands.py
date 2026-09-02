#!/usr/bin/env python3
"""
build_wetlands — fetch the USFWS National Wetlands Inventory for Texas, once:

    python3 platform/bulk/build_wetlands.py

    data/nwi/TX_geodatabase_wetlands.gdb    the state file geodatabase (2.2 GB
                                            zipped, 2.4 GB on disk, 2,233,914
                                            polygons; gitignored — public domain)

wetlands_bulk reads it per county with pyogrio (pip install pyogrio). The
download is resumed by byte range and verified against the server's length:
a first attempt through the proxy came back 13 MB short and unzip refused it.
The map service at fwspublicservices.wim.usgs.gov serves the same polygons
but a coastal county's box takes an hour of paging; the file takes a minute.
"""
from __future__ import annotations
import os, ssl, subprocess, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
NWI_DIR = os.path.join(ROOT, "data", "nwi")
URL = "https://documentst.ecosphere.fws.gov/wetlands/data/State-Downloads/TX_geodatabase_wetlands.zip"
ZIP = os.path.join(NWI_DIR, "TX_geodatabase_wetlands.zip")
GDB = os.path.join(NWI_DIR, "TX_geodatabase_wetlands.gdb")
LAYER = "TX_Wetlands"
_CA = "/root/.ccr/ca-bundle.crt"


def _ctx():
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def download(url: str = URL, dest: str = ZIP, retries: int = 8) -> str:
    """Resumable, verified download: appends by Range until the size matches."""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    head = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(head, timeout=60, context=_ctx()) as r:
        total = int(r.headers.get("Content-Length") or 0)
    if not total:
        raise SystemExit(f"{url}: no Content-Length — cannot verify a download")
    if os.path.exists(dest) and os.path.getsize(dest) == total:
        print(f"  {os.path.basename(dest)} already complete ({total / 1e9:.2f} GB)")
        return dest
    for attempt in range(retries):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have >= total:
            break
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={have}-"})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=120, context=_ctx()) as r, open(part, "ab") as fh:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    fh.write(b)
        except Exception as e:
            print(f"  attempt {attempt + 1}: {str(e)[:80]}")
            time.sleep(min(30, 2 ** attempt))
        print(f"  {os.path.getsize(part) / 1e9:.2f} of {total / 1e9:.2f} GB ({time.time() - t0:.0f}s)")
    size = os.path.getsize(part) if os.path.exists(part) else 0
    if size != total:
        raise SystemExit(f"download incomplete: {size:,} of {total:,} bytes — re-run to resume")
    os.replace(part, dest)
    return dest


def unzip(zip_path: str = ZIP, dest_dir: str = NWI_DIR) -> str:
    if os.path.isdir(GDB):
        print(f"  {os.path.basename(GDB)} already unpacked")
        return GDB
    subprocess.run(["unzip", "-q", "-o", zip_path, "-d", dest_dir], check=True)
    if not os.path.isdir(GDB):
        raise SystemExit(f"{GDB} not found after unzip")
    return GDB


def describe(gdb: str = GDB) -> None:
    try:
        import pyogrio
    except ImportError:
        raise SystemExit("pyogrio missing — pip install pyogrio (it carries GDAL's OpenFileGDB driver)")
    info = pyogrio.read_info(gdb, layer=LAYER)
    print(f"  {LAYER}: {info.get('features'):,} polygons, fields {list(info.get('fields', []))}, "
          f"CRS {str(info.get('crs'))[:30]}…")


def main() -> None:
    print("USFWS National Wetlands Inventory, Texas → data/nwi/")
    download()
    unzip()
    describe()
    print("  the zip can be deleted once the .gdb is on disk (2.2 GB)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""USGS's assessment units for the Midland and Delaware Basins → data/overlays/permian_aus.geojson (+ .meta.json).

    python3 platform/bulk/build_permian_aus.py [--no-download]

WHAT. The USGS National Oil and Gas Assessment draws an assessment unit (AU) round the extent where it assessed one
formation's undiscovered, technically recoverable oil or gas. It published two sets for the Permian Basin Province's
shale plays as ScienceBase data releases, each with its shapefile:

    Midland Basin   Wolfcamp Shale, 2016 (Gaswirth, doi:10.5066/F72B8W5Q): six AUs, Wolfcamp A to D and the Northern
                    Wolfcamp, all continuous oil
    Delaware Basin  Wolfcamp Shale and Bone Spring, 2018 (Gaswirth, doi:10.5066/P9WOUJD3): eleven AUs, the Wolfcamp A to
                    D and the Avalon and Bone Spring intervals, continuous oil and gas

Each AU is kept with the basin its release names, its USGS code and name exactly as the file gives them (stray line
breaks trimmed), and the release it came from. The files are NAD83 degrees; they are written as such, NAD83 and WGS84
standing within about a metre in Texas.

WHAT IT IS NOT. An AU outlines formations USGS assessed, not the structural basin: a point outside every AU can still lie
in the basin, and the outlines of different formations differ. So the basin label the oilfield lens gives (oilfieldlens.py)
says which release's outlines hold the point and that they are assessment units, never that the parcel is "in the
Delaware Basin" as a geological finding, and it says nothing of resources at the parcel. EIA's structural boundary file
(PermianBasin_Boundary_Structure_EIA.zip) answered 404 on 2026-10-30.

Source: https://www.sciencebase.gov/catalog/item/5d1d0895e4b0941bde64cecb and .../5bd7650be4b0b3fc5ce77920 (read
2026-10-30). The files are kept as served under data/water/raw/usgs_au/ (gitignored).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "overlays", "permian_aus.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "permian_aus.meta.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "usgs_au")
UA = "ACRE AI (oilfield water: USGS assessment units)"
ITEM = "https://www.sciencebase.gov/catalog/item/{}?format=json"
# (basin, ScienceBase item, the shapefile's stem, what was assessed, year, citation)
RELEASES = (
    ("Midland Basin", "5d1d0895e4b0941bde64cecb", "MidlandBasinWolfcampAUs", "Wolfcamp Shale", 2016,
     "Gaswirth, S.B., 2016, USGS National and Global Oil and Gas Assessment Project-Permian Basin Province, Midland Basin, "
     "Wolfcamp Shale Assessment Units: U.S. Geological Survey data release, https://doi.org/10.5066/F72B8W5Q"),
    ("Delaware Basin", "5bd7650be4b0b3fc5ce77920", "DelawareBasinAUs", "Wolfcamp Shale and Bone Spring", 2018,
     "Gaswirth, S.B., 2018, USGS National and Global Oil and Gas Assessment Project-Permian Basin Province, Delaware Basin, "
     "Wolfcamp Shale and Bone Spring Assessment Units and Input Data: U.S. Geological Survey data release, "
     "https://doi.org/10.5066/P9WOUJD3"),
)
PARTS = (".shp", ".shx", ".dbf", ".prj")


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as r:
        return r.read()


def fetch(item: str, stem: str, raw_dir: str) -> dict:
    """{part: path} for one release's shapefile, each file written as served."""
    d = json.loads(_get(ITEM.format(item)).decode("utf-8"))
    files = [f for fc in d.get("facets") or [] for f in fc.get("files") or []] + list(d.get("files") or [])
    os.makedirs(raw_dir, exist_ok=True)
    out = {}
    for ext in PARTS:
        f = next((f for f in files if f.get("name") == stem + ext), None)
        if f is None:
            raise SystemExit(f"ScienceBase item {item} no longer lists {stem}{ext}; nothing is written")
        path = os.path.join(raw_dir, stem + ext)
        body = _get(f["url"])
        with open(path + ".part", "wb") as fh:
            fh.write(body)
        os.replace(path + ".part", path)
        out[ext] = path
    return out


def read(stem_path: str, basin: str, assessed: str, year: int, citation: str) -> list[dict]:
    import shapefile
    from pyproj import CRS
    from shapely.geometry import mapping, shape
    crs = CRS.from_wkt(open(stem_path + ".prj", encoding="latin-1").read())
    if not (crs.is_geographic and "1983" in (crs.datum.name if crs.datum else "")):
        raise SystemExit(f"{os.path.basename(stem_path)}: expected NAD83 degrees, found {crs.name}; nothing is written")
    r = shapefile.Reader(stem_path, encoding="latin-1")
    names = [f[0].upper() for f in r.fields[1:]]
    out = []
    for sr in r.shapeRecords():
        rec = dict(zip(names, sr.record))
        g = shape(sr.shape.__geo_interface__)
        g = g if g.is_valid else g.buffer(0)
        geo = json.loads(json.dumps(mapping(g)), parse_float=lambda s: round(float(s), 6))
        out.append({"type": "Feature", "bbox": [round(x, 5) for x in g.bounds],
                    "properties": {"basin": basin, "au_code": str(rec.get("ASSESSCODE") or "").strip(),
                                   "au_name": " ".join(str(rec.get("ASSESSNAME") or "").split()),
                                   "assessed": assessed, "year": year, "citation": citation},
                    "geometry": geo})
    if not out:
        raise SystemExit(f"{os.path.basename(stem_path)}: no assessment unit read; nothing is written")
    return out


def _sha(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def build(raw_dir: str = RAW_DIR, do_download: bool = True, out_path: str = OUT_PATH, meta_path: str = META_PATH) -> dict:
    feats, files = [], {}
    for basin, item, stem, assessed, year, citation in RELEASES:
        if do_download:
            fetch(item, stem, raw_dir)
        stem_path = os.path.join(raw_dir, stem)
        if not all(os.path.exists(stem_path + ext) for ext in PARTS):
            raise SystemExit(f"{stem} is not held under {os.path.relpath(raw_dir, ROOT)}; run without --no-download")
        feats += read(stem_path, basin, assessed, year, citation)
        files[stem] = {ext: {"bytes": os.path.getsize(stem_path + ext), "sha256": _sha(stem_path + ext)[:16]} for ext in PARTS}
    feats.sort(key=lambda f: (f["properties"]["basin"], f["properties"]["au_code"]))
    meta = {"version": "permian-aus-1", "retrieved": _dt.date.today().isoformat(),
            "source": "USGS National Oil and Gas Assessment, Permian Basin Province assessment units (ScienceBase data releases)",
            "releases": [{"basin": b, "item": f"https://www.sciencebase.gov/catalog/item/{i}", "assessed": a, "year": y,
                          "citation": c, "units": sum(1 for f in feats if f["properties"]["basin"] == b)}
                         for b, i, _s, a, y, c in RELEASES],
            "files": files, "units": len(feats), "datum": "NAD83 degrees as published, written unchanged",
            "is_not": ("assessment units outline the formations USGS assessed for undiscovered oil and gas, not the structural "
                       "basins; a point outside every unit can lie in the basin, and nothing here says what resources lie "
                       "under a parcel")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
        fh.write("\n")
    os.replace(meta_path + ".tmp", meta_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true", help="build from the files already held")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    per = ", ".join(f"{r['basin']} {r['units']}" for r in m["releases"])
    print(f"{m['units']} assessment units ({per}) → {os.path.relpath(OUT_PATH, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

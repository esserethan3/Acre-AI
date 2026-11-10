#!/usr/bin/env python3
"""USGS-listed springs in Texas → data/water/springs.json.

What. USGS's site file lists every Texas site of type SP (spring) the USGS
has ever registered — 2,149 on 2026-09-15 — with its site number, name,
coordinates, the county code, the hydrologic unit, and the local aquifer
code where one was assigned (218EDRDA for the Edwards, 121OGLL for the
Ogallala, …). The codes are kept as codes; the springs line names them at
render time from usgs_aquifer_codes.json (build_usgs_aquifer_codes.py).

What it is not. A listed spring is a point the USGS registered, at the
coordinates it recorded; the list says nothing about whether the spring
flows today, how much, or about water under a parcel near it. Springs also
mark where groundwater rules bite hardest (the Edwards Aquifer Authority's
springflow protection, for one), which is context for a well question and
not an answer to it. The site line (springs.py) says so.

Source (round 6, step 52; the legacy site service, which USGS retires in
2027, and the NWISWeb aquifer-code page are no longer read): the USGS Water
Data OGC API's monitoring-locations collection, Texas, site type SP,
USGS's own sites. Its coordinates are USGS's NAD83 decimal coordinates.

Usage:
  python3 platform/bulk/build_springs.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usgs_waterdata as uw  # noqa: E402  (platform/bulk)

VERSION = "springs-2"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "springs.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "usgs")
SITES_URL = f"{uw.OGC}/monitoring-locations/items?state_code=48&site_type_code=SP"
FIELDS = "monitoring_location_name,county_code,hydrologic_unit_code,aquifer_code,altitude,vertical_datum"
REUSE_DAYS = 3             # a cached answer is reused within three days only (round 5, step 42)


def fetch(raw_dir: str = RAW_DIR, do_download: bool = True) -> list[dict]:
    """Texas spring sites from monitoring-locations, cached whole; a failed fetch raises, and the store on disk is kept."""
    path = os.path.join(raw_dir, "springs.json")
    if os.path.exists(path) and (not do_download or time.time() - os.path.getmtime(path) < REUSE_DAYS * 86400):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    if not do_download:
        raise FileNotFoundError(path)
    feats = uw.ogc_items("monitoring-locations", [("state_code", "48"), ("site_type_code", "SP"), ("limit", "10000"), ("properties", FIELDS)])
    os.makedirs(raw_dir, exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(feats, fh, separators=(",", ":"))
    os.replace(path + ".part", path)
    return feats


def springs(feats: list[dict]) -> list[dict]:
    out = []
    for f in feats:
        if not str(f.get("id") or "").startswith("USGS-") or not (f.get("geometry") or {}).get("coordinates"):
            continue
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        huc = (p.get("hydrologic_unit_code") or "").strip()
        e = {"no": uw.site_no(f["id"]), "name": (p.get("monitoring_location_name") or "").strip(), "lat": lat, "lon": lon,
             "datum": "NAD83", "county_cd": (p.get("county_code") or "").strip(), "huc": huc[:8]}
        if len(huc) == 12:
            e["huc12"] = huc
        code = (p.get("aquifer_code") or "").strip()
        if code:
            e["aquifer_cd"] = code
        if p.get("altitude") is not None:
            try:
                e["alt_ft"] = float(p["altitude"])
            except (TypeError, ValueError):
                pass
        out.append(e)
    out.sort(key=lambda e: e["no"])
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    sp = springs(fetch(raw_dir, do_download))
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sites_url": SITES_URL, "fields": FIELDS,
            "springs": len(sp), "with_aquifer_code": sum(1 for e in sp if e.get("aquifer_cd")), "codes_named": 0,
            "codes": "kept as USGS's codes; the springs line names them at render time from usgs_aquifer_codes.json",
            "note": "a registered site at its recorded coordinates; nothing here says whether it flows today"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "springs": sp}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['springs']} USGS-listed springs, {m['with_aquifer_code']} with an aquifer code ({m['codes_named']} named) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

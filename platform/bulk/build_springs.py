#!/usr/bin/env python3
"""USGS-listed springs in Texas → data/water/springs.json.

What. The NWIS site service lists every Texas site of type SP (spring) the
USGS has ever registered — 2,149 on 2026-09-15 — with its site number, name,
coordinates and their datum, the county code, the hydrologic unit, and the
local aquifer code where one was assigned (218EDRDA for the Edwards, 121OGLL
for the Ogallala, …). USGS's aquifer-code reference names the codes; where
it cannot be read the code is kept as the code.

What it is not. A listed spring is a point the USGS registered, at the
coordinates it recorded; the list says nothing about whether the spring
flows today, how much, or about water under a parcel near it. Springs also
mark where groundwater rules bite hardest (the Edwards Aquifer Authority's
springflow protection, for one), which is context for a well question and
not an answer to it. The site line (springs.py) says so.

Sources (read 2026-09-15):
  https://waterservices.usgs.gov/nwis/site/?format=rdb&stateCd=tx&siteType=SP&siteOutput=expanded
  https://help.waterdata.usgs.gov/code/aqfr_cd_query?fmt=rdb  (aquifer code names)

Usage:
  python3 platform/bulk/build_springs.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import urllib.request

VERSION = "springs-1"
UA = "Mozilla/5.0 (ACRE AI; springs)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "springs.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "usgs")
SITES_URL = "https://waterservices.usgs.gov/nwis/site/?format=rdb&stateCd=tx&siteType=SP&siteOutput=expanded"
CODES_URL = "https://help.waterdata.usgs.gov/code/aqfr_cd_query?fmt=rdb"


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8", "replace")


def _cached(path: str, url: str, do_download: bool) -> str:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    if not do_download:
        return ""
    try:
        text = _get(url)
    except (OSError, ValueError) as exc:
        print(f"  {url[:60]}…: download failed ({exc})", file=sys.stderr)
        return ""
    if text.lstrip().startswith("<"):
        # USGS answered with a web page, not the RDB table (the aquifer-code
        # query did so on 2026-09-16): not cached, and the codes stay codes.
        print(f"  {url[:60]}…: answered HTML, not RDB; not cached", file=sys.stderr)
        return ""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)
    return text


def parse_rdb(text: str) -> list[dict]:
    rows, hdr = [], None
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if hdr is None:
            hdr = parts
            continue
        if all(p[-1:] in ("s", "n", "d") and p[:-1].isdigit() for p in parts if p):
            continue
        rows.append(dict(zip(hdr, parts)))
    return rows


def aquifer_names(text: str) -> dict[str, str]:
    """{aqfr_cd: name} from USGS's reference table, whatever its column names."""
    out = {}
    for r in parse_rdb(text):
        code = r.get("aqfr_cd") or r.get("Aqfr_cd") or r.get("code")
        name = r.get("aqfr_nm") or r.get("Aqfr_nm") or r.get("name")
        if code and name:
            out[code.strip()] = name.strip()
    return out


def springs(text: str, names: dict[str, str]) -> list[dict]:
    out = []
    for r in parse_rdb(text):
        try:
            lat, lon = float(r["dec_lat_va"]), float(r["dec_long_va"])
        except (KeyError, ValueError):
            continue
        code = (r.get("aqfr_cd") or "").strip()
        e = {"no": r.get("site_no", "").strip(), "name": r.get("station_nm", "").strip(), "lat": lat, "lon": lon,
             "datum": r.get("dec_coord_datum_cd", "").strip(), "county_cd": r.get("county_cd", "").strip(), "huc": r.get("huc_cd", "").strip()}
        if code:
            e["aquifer_cd"] = code
            if code in names:
                e["aquifer"] = names[code]
        alt = r.get("alt_va", "").strip()
        if alt:
            try:
                e["alt_ft"] = float(alt)
            except ValueError:
                pass
        out.append(e)
    out.sort(key=lambda e: e["no"])
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    names = aquifer_names(_cached(os.path.join(raw_dir, "aqfr_codes.rdb"), CODES_URL, do_download))
    sp = springs(_cached(os.path.join(raw_dir, "springs.rdb"), SITES_URL, do_download), names)
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sites_url": SITES_URL, "codes_url": CODES_URL,
            "springs": len(sp), "with_aquifer_code": sum(1 for e in sp if e.get("aquifer_cd")), "codes_named": sum(1 for e in sp if e.get("aquifer")),
            "note": "a registered site at its recorded coordinates; nothing here says whether it flows today"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "springs": sp}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['springs']} USGS-listed springs, {m['with_aquifer_code']} with an aquifer code ({m['codes_named']} named) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

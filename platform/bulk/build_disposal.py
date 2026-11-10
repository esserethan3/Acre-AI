#!/usr/bin/env python3
"""RRC injection and disposal well points → data/water/disposal_wells.json.

What. The Railroad Commission's public GIS viewer carries two point
layers: "Injection/Disposal" (every well with an injection or disposal
permit the Commission maps, 47,075 points on 2026-09-16) and "Commercial
Disposal" (1,920 points). Each point carries only the well's API number
and its location; the layers say nothing about status, the injection
interval, permitted volumes or whether the well has ever injected. This
builder pages both layers (1,000 features a page, each page cached) and
writes one compact record per point.

What it is not. A mapped point is a well the Commission lists under an
injection or disposal permit, at the coordinates it maps; the UIC permit
record (by API number) says the rest. Nearness to one is nearness,
nothing more: not a finding about the parcel's groundwater. The site line
(disposal.py) says so.

Source (read 2026-09-16):
  https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/4  (Injection/Disposal)
  https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/3  (Commercial Disposal)

Usage:
  python3 platform/bulk/build_disposal.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from positions import SCALE, Tally, keep  # noqa: E402  (round 9, step 80: the source's published precision)

VERSION = "disposal-2"
UA = "Mozilla/5.0 (ACRE AI; disposal wells)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "disposal_wells.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "rrc_disposal")
BASE = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{layer}/query"
LAYERS = ((4, "injection"), (3, "commercial"))
PAGE = 1000
REUSE_DAYS = 3   # a page fetched within three days is reused, so a stopped run resumes; an older one is fetched again


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def pull(layer: int, raw_dir: str, do_download: bool) -> list[dict]:
    """Every feature of one layer, paged by OBJECTID order, cached per page."""
    feats: list[dict] = []
    offset = 0
    while True:
        path = os.path.join(raw_dir, f"layer{layer}_{offset}.json")
        if os.path.exists(path) and os.path.getsize(path) > 0 and (not do_download or time.time() - os.path.getmtime(path) < REUSE_DAYS * 86400):
            with open(path, encoding="utf-8") as fh:              # a page from an earlier refresh is fetched again (round 5, step 42)
                d = json.load(fh)
        elif do_download:
            q = {"where": "1=1", "outFields": "OBJECTID,API", "returnGeometry": "true", "outSR": "4326", "orderByFields": "OBJECTID",
                 "resultOffset": str(offset), "resultRecordCount": str(PAGE), "geometryPrecision": "8", "f": "json"}   # eight decimals since round 9, step 80 (five before)
            d = None
            for attempt in range(4):                     # three retries at most (round 6's network rule)
                try:
                    d = _get(BASE.format(layer=layer) + "?" + urllib.parse.urlencode(q))
                    break
                except (OSError, ValueError) as exc:
                    if getattr(exc, "code", None) in (403, 407):           # a refusal is never retried
                        raise RuntimeError(f"layer {layer}: refused ({getattr(exc, 'code', None)}), not retried") from exc
                    print(f"  layer {layer} offset {offset}: {exc}; retry {attempt + 1}", file=sys.stderr)
                    time.sleep(3.0 * (attempt + 1))
            if d is None or "error" in d:
                raise RuntimeError(f"layer {layer} offset {offset}: {d.get('error') if d else 'unreachable'}")
            os.makedirs(raw_dir, exist_ok=True)
            with open(path + ".part", "w", encoding="utf-8") as fh:
                json.dump(d, fh)
            os.replace(path + ".part", path)
        else:
            break
        page = d.get("features") or []
        feats.extend(page)
        if not d.get("exceededTransferLimit") or not page:
            break
        offset += len(page)
    return feats


def normalize(feats: list[dict], kind: str) -> list[dict]:
    out, seen = [], set()
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        api = str(a.get("API") or "").strip()
        try:
            lon, lat = float(g["x"]), float(g["y"])
        except (KeyError, TypeError, ValueError):
            continue
        if not api or not (-107 <= lon <= -93 and 25 <= lat <= 37):
            continue
        key = (api, round(lat, 5), round(lon, 5))
        if key in seen:
            continue
        seen.add(key)
        out.append({"api": api, "kind": kind, "lat": keep(lat), "lon": keep(lon)})   # the key above, at 5 decimals, only finds repeats
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    wells: list[dict] = []
    per_layer = {}
    for layer, kind in LAYERS:
        recs = normalize(pull(layer, raw_dir, do_download), kind)
        per_layer[kind] = len(recs)
        wells.extend(recs)
    wells.sort(key=lambda w: (w["kind"], w["api"], w["lat"], w["lon"]))
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sources": {kind: BASE.format(layer=layer).rsplit("/query", 1)[0] for layer, kind in LAYERS},
            "wells": len(wells), "per_layer": per_layer, "fields": "API number and mapped location only; no status, interval or volumes",
            "positions": "the map service's geometry, to eight decimals at most (round 9, step 80; five before)",
            "note": "a well the Commission lists under an injection or disposal permit, at the coordinates it maps; the UIC permit record says the rest"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "wells": wells}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['wells']:,} RRC injection/disposal well points ({m['per_layer']}) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

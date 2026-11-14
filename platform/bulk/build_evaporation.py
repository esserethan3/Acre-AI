#!/usr/bin/env python3
"""TWDB lake evaporation and precipitation by one-degree quadrangle
→ data/water/evaporation.json.

What. TWDB publishes, through its Water Data for Texas application, gross
lake-surface evaporation, precipitation and net evaporation for each of
the 91 one-degree quadrangles that cover Texas, monthly from 1954 (gross
evaporation) and 1940 (precipitation) to the month the data run through
(December 2025 on the 2026-04-23 update). This builder reads the quad
list, the quad polygons and each quad's yearly series, and writes per
quad the polygon, the period of record, the mean annual gross
evaporation, precipitation and net evaporation over the complete years
both series share, and the most recent complete year's values.

What it is not. A quad mean is a one-degree average for lake surfaces,
not a measurement at a parcel or of a pond on it; it says what an open
water surface in that quad has tended to lose and receive. The site line
(evaporation.py) says so.

Source (read 2026-09-16; the application's own routes, no key):
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/constants
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/quad-list
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/quad_polygons
  https://waterdatafortexas.org/lake-evaporation-rainfall/api/quads/{quad}/yearly

Usage:
  python3 platform/bulk/build_evaporation.py [--no-download] [--pause 0.3]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time
import urllib.request

VERSION = "evaporation-1"
UA = "Mozilla/5.0 (ACRE AI; lake evaporation)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "evaporation.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "twdb_evap")
API = "https://waterdatafortexas.org/lake-evaporation-rainfall/api"
SERIES = ("gross_evaporation", "precipitation", "net_evaporation")


def _get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _cached(path: str, url: str, do_download: bool, pause: float = 0.0):
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    if not do_download:
        return None
    d = None
    for attempt in range(4):
        try:
            d = _get(url)
            break
        except (OSError, ValueError) as exc:
            if attempt == 3:
                print(f"  {url}: failed ({exc})", file=sys.stderr)
                return None
            time.sleep(2.0 * (attempt + 1))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(path + ".part", path)
    if pause:
        time.sleep(pause)
    return d


def summarize(yearly: list[dict]) -> dict:
    """Mean annual values over the complete years all three series share,
    and the latest such year, from the /yearly rows (inches, annual sums)."""
    rows = []
    for r in yearly or []:
        yr = str(r.get("period") or "")[:4]
        vals = {k: r.get(k) for k in SERIES}
        if not yr.isdigit() or any(v is None for v in vals.values()):
            continue
        try:
            rows.append((int(yr), {k: float(v) for k, v in vals.items() if v is not None}))
        except (TypeError, ValueError):
            continue
    rows.sort()
    if not rows:
        return {}
    n = len(rows)
    out = {"years": n, "from": rows[0][0], "to": rows[-1][0],
           "mean": {k: round(sum(v[k] for _, v in rows) / n, 1) for k in SERIES},
           "latest": {"year": rows[-1][0], **{k: round(rows[-1][1][k], 1) for k in SERIES}}}
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True, pause: float = 0.3) -> dict:
    const = _cached(os.path.join(raw_dir, "constants.json"), API + "/constants", do_download) or {}
    quads = _cached(os.path.join(raw_dir, "quad-list.json"), API + "/quad-list", do_download) or []
    polys = _cached(os.path.join(raw_dir, "quad_polygons.json"), API + "/quad_polygons", do_download) or {}
    geom = {}
    for f in polys.get("features") or []:
        q = str((f.get("properties") or {}).get("TX_QUAD_ID") or "").strip()
        g = f.get("geometry") or {}
        if q and g.get("type") == "Polygon":
            rings = [[[round(x, 4), round(y, 4)] for x, y in ring] for ring in g.get("coordinates") or []]
            geom[q] = {"type": "Polygon", "coordinates": rings}
    recs = []
    for q in sorted(str(q) for q in quads):
        yearly = _cached(os.path.join(raw_dir, f"quad_{q}_yearly.json"), f"{API}/quads/{q}/yearly", do_download, pause)
        s = summarize(yearly or [])
        if q not in geom or not s:
            continue
        recs.append({"quad": q, "geometry": geom[q], **s})
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "api": API,
            "data_through": const.get("data_through_date"), "data_updated": const.get("data_update_on"),
            "quads_listed": len(quads), "quads_written": len(recs), "units": "inches per year; quad means over the complete years the three series share",
            "note": "a one-degree quadrangle average for lake surfaces, not a measurement at a parcel or of a pond on it"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "quads": recs}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--pause", type=float, default=0.3)
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, pause=a.pause)
    print(f"{m['quads_written']} of {m['quads_listed']} TWDB evaporation quads, data through {m['data_through']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

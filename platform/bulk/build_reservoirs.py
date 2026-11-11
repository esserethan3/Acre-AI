#!/usr/bin/env python3
"""TWDB's monitored reservoirs and their condition today → data/water/reservoirs.json.

What. Water Data for Texas (TWDB) publishes the monitored reservoirs as one
JSON document: each reservoir's name, gauge location, conservation
capacity, the conservation storage held on the stated day and the share
that is of capacity, the pool and dead-pool elevations, the surface area,
and tags naming the basin, the planning region, whether it is a
water-supply or a flood-control lake and which municipality it supplies.
This builder keeps those fields — no owner or operator names beyond the
municipal tag TWDB itself publishes — and the day they were read.

What it is not. A reservoir's fullness on a day is the reservoir's
condition, not water available to a parcel near it: the water is the
owner's under its own rights, and a supply contract is a question for the
owner and TCEQ. The site line (reservoirs.py) says so.

Source (read 2026-09-15):
  https://www.waterdatafortexas.org/reservoirs/recent-conditions.json

Usage:
  python3 platform/bulk/build_reservoirs.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402

VERSION = "reservoirs-1"
UA = "Mozilla/5.0 (ACRE AI; reservoir conditions)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "reservoirs.json")
RAW_PATH = os.path.join(ROOT, "data", "water", "raw", "twdb_recent-conditions.json")
URL = "https://www.waterdatafortexas.org/reservoirs/recent-conditions.json"
KEEP = ("full_name", "short_name", "timestamp", "flood_control_lake", "volume", "elevation", "area", "percent_full",
        "conservation_capacity", "conservation_storage", "conservation_pool_elevation", "dead_pool_elevation")


def fetch(raw_path: str = RAW_PATH, do_download: bool = True) -> dict:
    if do_download:
        try:
            data = netrule.get(URL, "TWDB's reservoir conditions", headers={"User-Agent": UA}, timeout=120)
            json.loads(data)                                   # a JSON document, not an HTML error page
            os.makedirs(os.path.dirname(raw_path), exist_ok=True)
            with open(raw_path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(raw_path + ".part", raw_path)
        except (OSError, ValueError, RuntimeError) as exc:     # RuntimeError: the network rule's refusal, or its last retry
            # Never the copy on disk instead: it would be rebuilt under today's date (round 5, step 42).
            raise SystemExit(f"TWDB's reservoir conditions did not download ({exc}); the store on disk is kept. "
                             "Build from the copy on disk with --no-download.")
    with open(raw_path, encoding="utf-8") as fh:
        return json.load(fh)


def _tag_words(tags: list | None) -> dict:
    """The tags TWDB publishes, read into words: the basin, the planning
    region, the purpose, and the municipality named as the supplied city."""
    out = {"basin": None, "region": None, "water_supply": False, "flood_control": False, "supplies": []}
    for t in tags or []:
        t = str(t)
        if t.startswith("basin_"):
            out["basin"] = t[6:].replace("_", " ").title()
        elif t.startswith("region_"):
            out["region"] = t[7:].replace("_", " ").title()
        elif t == "water_supply":
            out["water_supply"] = True
        elif t == "flood_control":
            out["flood_control"] = True
        elif t.startswith("municipal_"):
            out["supplies"].append(t[10:].replace("_", " ").title())
    return out


def normalize(doc: dict) -> list[dict]:
    out = []
    for key, r in doc.items():
        if not isinstance(r, dict):
            continue
        loc = (r.get("gauge_location") or {}).get("coordinates") or []
        if len(loc) != 2:
            continue
        e = {"key": key, "lon": float(loc[0]), "lat": float(loc[1])}
        for k in KEEP:
            v = r.get(k)
            if v not in (None, ""):
                e[k] = v
        e["flood_control_lake"] = str(r.get("flood_control_lake") or "").upper() == "Y"
        e.update(_tag_words(r.get("tags")))
        out.append(e)
    out.sort(key=lambda e: e["key"])
    return out


def build(out_path: str = OUT_PATH, do_download: bool = True) -> dict:
    doc = fetch(do_download=do_download)
    res = normalize(doc)
    days = sorted({e["timestamp"] for e in res if e.get("timestamp")})
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "source": URL, "reservoirs": len(res),
            "with_percent_full": sum(1 for e in res if e.get("percent_full") is not None),
            "condition_days": (days[0], days[-1]) if days else None,
            "units": "volumes in acre-feet, elevations in feet, area in acres, percent_full is conservation storage over conservation capacity"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "reservoirs": res}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['reservoirs']} monitored reservoirs, {m['with_percent_full']} with a percent-full reading, conditions of {m['condition_days']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

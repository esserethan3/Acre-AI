#!/usr/bin/env python3
"""TCEQ's surface water quality monitoring (SWQM) stations
→ data/water/swqm_stations.json.

What. The stations TCEQ and its partners sample under the Surface Water
Quality Monitoring program (10,293 on 2026-09-16): the station id used
in TCEQ's SWQM data, the water body and place in words, the water-body
type, whether it is ambient monitoring, the USGS gauge co-located where
one is, the classified segment and whether the station sits on it, the
basin and county, and whether the station is active.

What it is not. A station is a place where samples are taken: the layer
carries no results, so nothing here says the water is clean or impaired
(the impaired-waters line reads TCEQ's assessment), and a station near a
parcel says nothing about water under it. The site line says so.

Source (read 2026-09-16):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/Surface_Water/MapServer/0

Usage:
  python3 platform/bulk/build_swqm_stations.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402
from positions import keep  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

VERSION = "swqm-stations-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "swqm_stations.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_swqm_stations")
LAYER = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/Surface_Water/MapServer/0"
# EPA station-type codes as the layer prints them; a code not listed stays a code
TYPE_WORDS = {"STREAM": "stream", "RESERV": "reservoir", "ESTURY": "estuary", "TDLSTR": "tidal stream", "CANAL": "canal", "PIPE": "pipe or outfall",
              "SPRING": "spring", "POND": "pond", "OCEAN": "ocean", "LAKE": "lake", "FWTLND": "freshwater wetland"}


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def normalize(feats: list[dict]) -> list[dict]:
    out, seen = [], set()
    for f in feats:
        a = f.get("attributes") or {}
        pt = AP.point(f)
        if pt is None:
            continue
        lat, lon = pt
        sid = _s(a.get("STATION_ID")).replace(".0", "")
        if not sid or sid in seen:
            continue
        seen.add(sid)
        e = {"station": sid, "desc": _s(a.get("SHORT_DESC")).title(), "kind": _s(a.get("EPA_TYPE1")), "ambient": _s(a.get("EPA_TYPE2")) == "AMBNT",
             "usgs_gauge": _s(a.get("USGS_GAUGE")) or None, "segment": _s(a.get("SEG_ID")) or None, "on_segment": _s(a.get("ON_SEG_FLG")) == "Y",
             "basin": _s(a.get("BASIN_ID")), "county": _s(a.get("CNTY_NME")).title(), "active": _s(a.get("ACTIVE_IND")) == "Y", "lat": keep(lat), "lon": keep(lon)}
        e["kind_name"] = TYPE_WORDS.get(e["kind"], e["kind"].lower() if e["kind"] else "")
        out.append(e)
    out.sort(key=lambda e: e["station"])
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    st = normalize(AP.pull(LAYER, raw_dir, do_download, page=1000, precision=8))
    today = _dt.date.today().isoformat()
    meta = {"version": VERSION, "retrieved": today, "source_url": LAYER, "stations": len(st), "active": sum(1 for e in st if e["active"]),
            "ambient": sum(1 for e in st if e["ambient"]), "with_usgs_gauge": sum(1 for e in st if e["usgs_gauge"]), "on_segment": sum(1 for e in st if e["on_segment"]),
            "kinds": {k: sum(1 for e in st if e["kind"] == k) for k in sorted({e["kind"] for e in st})},
            "note": "a place TCEQ samples, with the station id its SWQM data is keyed by; no results are carried, so nothing here says the water is clean or impaired"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "stations": st}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['stations']} SWQM stations ({m['active']} active, {m['with_usgs_gauge']} with a USGS gauge) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

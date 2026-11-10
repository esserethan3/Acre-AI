#!/usr/bin/env python3
"""TCEQ's source-water capture zones around public water supply wells
→ data/overlays/capture_zones.geojson (+ .meta.json).

What. Under the Source Water Assessment and Protection program TCEQ
delineates, for each public water system well, the area from which
groundwater reaches the well within a travel time — a 2-year zone, a
5-year zone and, where no time-of-travel delineation exists, a half-mile
fixed-radius circle (10,915 + 10,914 + 1,622 polygons on 2026-09-16; the
10-year layer is published empty). Each polygon carries the system's
PWS id and the source id TCEQ assigns the well (G + PWS id + a letter).

What it is not. A capture zone is a planning delineation TCEQ uses to
assess and protect a system's source: it is not a restriction on the
parcel, not a finding about the water under it, not service and not a
statement about any private well. The site line says so.

Source (read 2026-09-16):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/SWAPV/SourceWaterAssessment_PRD/MapServer  layers 11 (2-year), 12 (5-year), 17 (half-mile fixed radius); 13 (10-year) answers 0 features

Usage:
  python3 platform/bulk/build_capture_zones.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402
from build_gam_boundaries import rings_to_geometry  # noqa: E402

VERSION = "capture-zones-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "overlays", "capture_zones.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "capture_zones.meta.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "swapv")
SERVICE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/SWAPV/SourceWaterAssessment_PRD/MapServer"
LAYERS = (("capture_2yr", 11, "2-year time of travel"), ("capture_5yr", 12, "5-year time of travel"), ("capture_halfmile", 17, "half-mile fixed radius"))
SIMPLIFY_DEG = 0.0005          # about 50 m, coordinates to 4 decimals (11 m): the zones are hundreds of metres across and the
                               # layer is a screening point test; finer keeps 23,450 polygons above 25 MB


def _round(c):
    return [_round(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 4), round(c[1], 4)]


def normalize(feats: list[dict], zone: str) -> list[dict]:
    from shapely.geometry import mapping
    out = []
    for f in feats:
        a = f.get("attributes") or {}
        rings = (f.get("geometry") or {}).get("rings")
        if not rings:
            continue
        g = rings_to_geometry(rings)
        if g is None:
            continue
        g = g.simplify(SIMPLIFY_DEG, preserve_topology=True)
        if g.is_empty:
            continue
        b = g.bounds
        pws = str(a.get("PWS_ID") or "").strip()
        m = mapping(g)
        out.append({"type": "Feature", "bbox": [round(x, 4) for x in b],
                    "properties": {"ZONE": zone, "PWS_ID": pws, "SOURCE_ID": str(a.get("SOURCE_ID") or "").strip()},
                    "geometry": {"type": m["type"], "coordinates": _round(m["coordinates"])}})
    return out


def build(out_path: str = OUT_PATH, meta_path: str = META_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    feats, counts = [], {}
    for name, lyr, zone in LAYERS:
        got = normalize(AP.pull(f"{SERVICE}/{lyr}", os.path.join(raw_dir, name), do_download, page=500, precision=5), zone)
        counts[zone] = len(got)
        feats.extend(got)
    feats.sort(key=lambda x: (x["properties"]["ZONE"], x["properties"]["PWS_ID"], x["properties"]["SOURCE_ID"]))
    today = _dt.date.today().isoformat()
    meta = {"source": "Texas Commission on Environmental Quality — Source Water Assessment viewer, capture zones", "source_url": SERVICE,
            "layers": {zone: f"{SERVICE}/{lyr}" for _, lyr, zone in LAYERS}, "vintage": f"TCEQ map service as read {today}", "retrieved": today,
            "features": len(feats), "by_zone": counts, "systems": len({f["properties"]["PWS_ID"] for f in feats}),
            "sources": len({f["properties"]["SOURCE_ID"] for f in feats}), "simplify_tolerance_m": 50, "coordinate_decimals": 4,
            "note": ("ZONE names the delineation (2-year or 5-year time of travel to the well, or a half-mile fixed radius where no travel-time zone is "
                     "delineated); PWS_ID is TCEQ's seven-digit system id (SDWIS TX + id); SOURCE_ID is the well's id in TCEQ's source list. The 10-year "
                     "layer is published with no features. A zone is TCEQ's protection-planning delineation, not a restriction on a parcel, a finding "
                     "about its water, or service. Boundaries are simplified to about 50 m, so a centroid within that of an edge may read either way. Read at render time by the source_water_protection line.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(meta_path + ".tmp", meta_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['features']} capture zones ({m['by_zone']}) of {m['systems']} systems → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

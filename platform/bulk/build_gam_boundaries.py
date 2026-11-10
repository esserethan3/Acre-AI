#!/usr/bin/env python3
"""TWDB's major groundwater availability model (GAM) boundaries
→ data/overlays/gam_boundaries.geojson (+ .meta.json).

What. TWDB builds and maintains numerical groundwater availability models
for the major aquifers; this layer is the outline of each model's active
area (15 polygons on 2026-09-16) with the model's name, code and the pages
where its reports and files live. Where a parcel lies inside a model area,
TWDB has a calibrated model of that aquifer that the districts' desired
future conditions and modeled available groundwater come from.

What it is not. Being inside a model area says a model exists, not what it
predicts at a point; a model cell is miles across and no parcel-scale
number is read from it here. The groundwater planning line says so.

Source (read 2026-09-16):
  https://services.twdb.texas.gov/arcgis/rest/services/GAMs/MajorGAMSBoundaries/MapServer/0

Usage:
  python3 platform/bulk/build_gam_boundaries.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402

VERSION = "gam-boundaries-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "overlays", "gam_boundaries.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "gam_boundaries.meta.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "twdb_gam_boundaries")
LAYER = "https://services.twdb.texas.gov/arcgis/rest/services/GAMs/MajorGAMSBoundaries/MapServer/0"
SIMPLIFY_DEG = 0.001


def rings_to_geometry(rings: list):
    """Esri rings (clockwise outer, counter-clockwise holes) → a shapely
    (Multi)Polygon, repaired with buffer(0) where a ring self-touches."""
    from shapely.geometry import Polygon, MultiPolygon
    from shapely.ops import unary_union
    outers, holes = [], []
    for ring in rings:
        if len(ring) < 4:
            continue
        p = Polygon(ring)
        if not p.is_valid:
            p = p.buffer(0)
        if p.is_empty:
            continue
        # Esri: clockwise = outer; shapely's exterior_ccw test says which
        (outers if not Polygon(ring).exterior.is_ccw else holes).append(p)
    if not outers:
        return None
    geom = unary_union(outers)
    for h in holes:
        geom = geom.difference(h)
    return geom if not geom.is_empty else None


def normalize(feats: list[dict]) -> list[dict]:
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
        b = g.bounds
        out.append({"type": "Feature", "bbox": [round(x, 5) for x in b],
                    "properties": {"GAM_NAME": str(a.get("GAM_name") or "").strip(), "GAM_CODE": str(a.get("GAM_code") or "").strip(),
                                   "GAM_URL": str(a.get("GAM_url") or "").strip(), "TWDB_URL": str(a.get("TWDB_url") or "").strip(),
                                   "INFO": str(a.get("Info") or "").strip()[:300]},
                    "geometry": json.loads(json.dumps(mapping(g)))})
    out.sort(key=lambda x: x["properties"]["GAM_CODE"])
    return out


def build(out_path: str = OUT_PATH, meta_path: str = META_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    feats = normalize(AP.pull(LAYER, raw_dir, do_download, page=100, precision=5))
    today = _dt.date.today().isoformat()
    meta = {"source": "Texas Water Development Board — Major Groundwater Availability Model boundaries", "source_url": LAYER,
            "vintage": f"TWDB map service as read {today}", "retrieved": today, "features": len(feats), "simplify_tolerance_m": 100,
            "models": [f["properties"]["GAM_NAME"] for f in feats],
            "note": "GAM_NAME and GAM_CODE name the model; GAM_URL and TWDB_URL are its report and download pages. Inside a polygon a TWDB model of that aquifer exists; nothing parcel-scale is read from it. Read at render time by the groundwater planning line."}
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
    print(f"{m['features']} GAM boundaries → {OUT_PATH}: {', '.join(m['models'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
build_edwards_zones — TCEQ's regulatory Edwards Aquifer map (30 TAC ch. 213:
recharge, transition, contributing, and contributing-within-transition zones)
as data/overlays/edwards_zones.geojson, at the source's own precision.

    python3 platform/bulk/build_edwards_zones.py [--from saved.geojson]

Source: TCEQ EdwardsViewer_PRD MapServer layer 9, queried whole (24 polygons,
about 69,000 vertices) with no generalisation, outSR 4326.

FULL PRECISION (tolerance 0; coordinates rounded to 5 decimals, about 1 m,
identically on both sides of a shared edge). The layer used to be simplified
at 60 m. Measured against the source on 2026-09-23 (precision_audit.py, every
indexed centroid): 2,174 of 12,459,998 parcels in 13 counties took a
different zone, all within 60 m of a source edge, and 186 fell in TWO zones
at once, which the source never does — the zones tile. A zone decides the
30 TAC 213 rules a site plan answers to and the lot sizes Medina and Hays
price, so a 60 m shortcut at the edge is not a display nicety here.

Point membership only: the designations pass reads the zone at the parcel's
centroid. A parcel that straddles two zones is not detected here.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox                                    # noqa: E402
import restpull                                                                # noqa: E402

LAYER = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Edwards/EdwardsViewer_PRD/MapServer/9"
OUT = os.path.join(ROOT, "data", "overlays")


def fetch() -> dict:
    q = {"where": "1=1", "outFields": "*", "returnGeometry": "true", "outSR": "4326", "f": "geojson"}
    return json.loads(restpull.fetch(f"{LAYER}/query?{urllib.parse.urlencode(q)}", timeout=300, tries=4))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", help="a saved copy of the layer's GeoJSON query instead of fetching")
    a = ap.parse_args()
    if a.src:
        with open(a.src, encoding="utf-8") as fh:
            fc = json.load(fh)
    else:
        fc = fetch()
    feats, verts = [], 0
    for f in fc.get("features") or []:
        g = simplify_geometry(f.get("geometry"), 0, nd=5)
        if g is None:
            continue
        props = {k: v for k, v in (f.get("properties") or {}).items() if k in ("CODE", "TYPE")}
        out = {"type": "Feature", "properties": props, "geometry": g}
        bb = bbox(g)
        if bb:
            out["bbox"] = [round(v, 5) for v in bb]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        verts += sum(len(r) for p in polys for r in p)
        feats.append(out)
    if len(feats) != len(fc.get("features") or []):
        raise SystemExit(f"{len(fc.get('features') or [])} source polygons, {len(feats)} converted — nothing written")
    dest = os.path.join(OUT, "edwards_zones.geojson")
    with open(dest + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(dest + ".tmp", dest)
    meta = {
        "source": "TCEQ Edwards Aquifer Official Maps (EdwardsViewer_PRD layer 9)",
        "source_url": LAYER,
        "vintage": f"live service, retrieved {date.today().isoformat()}",
        "retrieved": date.today().isoformat(),
        "features": len(feats), "vertices": verts,
        "simplify_tolerance_m": 0,
        "precision": ("source vertices, coordinates rounded to 5 decimals (~1 m). Replaces a 60 m simplification that "
                      "moved 2,174 parcel centroids across a zone edge and put 186 in two zones at once "
                      "(precision_audit.py, 2026-09-23)."),
        "note": ("The regulatory Edwards map under 30 TAC ch. 213 — the same zones Medina sec. 9.5 and Hays Table 10-1 price "
                 "lots by. TYPE values: Recharge Zone, Transition Zone, Contributing Zone, and Contributing-within-Transition. "
                 "For lot-size purposes Medina/Hays treat recharge+contributing as the stricter tier. Read at the parcel "
                 "centroid: a parcel straddling two zones is not detected."),
    }
    with open(os.path.join(OUT, "edwards_zones.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  edwards_zones: {len(feats)} polygons, {verts:,} vertices -> {dest} ({os.path.getsize(dest) / 1e6:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

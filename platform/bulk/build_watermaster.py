#!/usr/bin/env python3
"""TCEQ watermaster areas and final-determination watersheds
→ data/overlays/watermaster.geojson and data/overlays/fd_watersheds.geojson.

What. TCEQ's Water Rights Viewer carries the four watermaster areas (Rio
Grande, South Texas, Concho and Brazos), where a TCEQ watermaster
allocates, monitors and enforces diversions under the rights, and the 56
final-determination watersheds of the adjudication that settled surface
water rights under the 1967 Act. This builder reads both layers with
geometry simplified at the service (about 100 m) into overlays for
landoverlay's point-in-polygon lookup; the water-rights site line reads
them at render time.

What it is not. Being inside a watermaster area says how diversions
there are administered, not whether any right, permit or water attaches
to a parcel; the adjudication watershed is the name of the proceeding
that settled the basin's rights. The site line (sitelines.py) says so.

Source (read 2026-09-16):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/WaterRights/WaterRightsViewer/MapServer/9  (Watermaster Area)
  https://gisweb.tceq.texas.gov/arcgis/rest/services/WaterRights/WaterRightsViewer/MapServer/5  (Final Determination Watershed)

Usage:
  python3 platform/bulk/build_watermaster.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (ACRE AI; watermaster areas)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OVERLAYS = os.path.join(ROOT, "data", "overlays")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_wr")
BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/WaterRights/WaterRightsViewer/MapServer/{layer}/query"
LAYERS = {"watermaster": (9, ("WM_AREA",), "TCEQ watermaster areas (Rio Grande, South Texas, Concho, Brazos): where a watermaster allocates, monitors and enforces surface-water diversions. WM_AREA is the area's name. Says how diversions are administered, never that any right attaches to a parcel. Read at render time by the water-rights line."),
          "fd_watersheds": (5, ("FDWS_LABEL", "FD_WS"), "TCEQ final-determination watersheds of the surface-water rights adjudication. FDWS_LABEL is the watershed's name. The proceeding that settled the basin's rights, never a right or water for a parcel. Read at render time by the water-rights line.")}
TOLERANCE_DEG = 0.001

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_pws_areas import rings_to_geometry  # noqa: E402


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def pull(layer: int, fields, raw_dir: str, do_download: bool) -> list[dict]:
    path = os.path.join(raw_dir, f"layer{layer}.json")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("features") or []
    if not do_download:
        return []
    q = {"where": "1=1", "outFields": ",".join(fields), "returnGeometry": "true", "outSR": "4326", "maxAllowableOffset": str(TOLERANCE_DEG),
         "geometryPrecision": "4", "f": "json"}
    d = _get(BASE.format(layer=layer) + "?" + urllib.parse.urlencode(q))
    if "error" in d:
        raise RuntimeError(f"layer {layer}: {d['error']}")
    os.makedirs(raw_dir, exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(path + ".part", path)
    return d.get("features") or []


def normalize(feats: list[dict], fields) -> list[dict]:
    out = []
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        geom = rings_to_geometry(g.get("rings"))
        if geom is None:
            continue
        rings = geom["coordinates"] if geom["type"] == "Polygon" else [r for poly in geom["coordinates"] for r in poly]
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        props = {k: (str(a.get(k) or "").strip()) for k in fields}
        if not any(props.values()):
            continue
        out.append({"type": "Feature", "properties": props, "geometry": geom, "bbox": [min(xs), min(ys), max(xs), max(ys)]})
    out.sort(key=lambda f: (tuple(f["properties"].values()), f["bbox"]))
    return out


def build(overlays: str = OVERLAYS, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    today = _dt.date.today().isoformat()
    written = {}
    os.makedirs(overlays, exist_ok=True)
    for name, (layer, fields, note) in LAYERS.items():
        feats = normalize(pull(layer, fields, raw_dir, do_download), fields)
        if not feats:
            print(f"  {name}: no features read; not written", file=sys.stderr)
            continue
        with open(os.path.join(overlays, name + ".geojson.tmp"), "w", encoding="utf-8") as fh:
            json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
        os.replace(os.path.join(overlays, name + ".geojson.tmp"), os.path.join(overlays, name + ".geojson"))
        meta = {"source": "Texas Commission on Environmental Quality — Water Rights Viewer", "source_url": BASE.format(layer=layer).rsplit("/query", 1)[0],
                "vintage": f"TCEQ map service as read {today}", "retrieved": today, "features": len(feats), "simplify_tolerance_m": 100, "note": note}
        with open(os.path.join(overlays, name + ".meta.json.tmp"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=1)
        os.replace(os.path.join(overlays, name + ".meta.json.tmp"), os.path.join(overlays, name + ".meta.json"))
        written[name] = len(feats)
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    w = build(do_download=not a.no_download)
    print(", ".join(f"{n} features → data/overlays/{k}.geojson" for k, n in w.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())

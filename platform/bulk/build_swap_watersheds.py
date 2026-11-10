#!/usr/bin/env python3
"""TCEQ's source-water assessment watersheds for public surface-water
intakes → data/overlays/swap_watersheds.geojson (+ .meta.json).

What. Under the Source Water Assessment and Protection program TCEQ
delineates, for each surface-water source a public water system draws
from, a "truncated watershed" (the drainage area upstream of the intake or
reservoir, cut to the reach TCEQ assesses) and inside it an "area of
primary influence" (the part nearest the water it treats as most
sensitive). Both carry a watershed id, and the PWS Reservoir layer names
the reservoir(s) each watershed drains to under the same id. This builder
keeps the two polygon layers (374 watersheds, 370 influence areas on
2026-09-16) with their id and kind, and, in the metadata, the reservoir
names TCEQ publishes by watershed id, so the site line can say whose
source water a parcel's runoff joins.

What it is not. A watershed here is TCEQ's protection-planning geography:
lying inside it is not a restriction on the parcel, not a finding about
runoff from it, not service and not a statement about the reservoir's
supply. Field values TCEQ publishes without stating their units (drainage
areas, storage figures) are left out rather than guessed at. The site line
says so.

Source (read 2026-09-16):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/SWAPV/SourceWaterAssessment_PRD/MapServer  layers 18 (Truncated Watersheds), 3 (Area of Primary Influence), 2 (PWS Reservoir: names by watershed id)

Usage:
  python3 platform/bulk/build_swap_watersheds.py [--no-download]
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

VERSION = "swap-watersheds-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "overlays", "swap_watersheds.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "swap_watersheds.meta.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "swapv")
SERVICE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/SWAPV/SourceWaterAssessment_PRD/MapServer"
LAYERS = (("swap_watersheds", 18, "truncated watershed", 50), ("swap_influence", 3, "area of primary influence", 100))
RESERVOIRS = ("swap_reservoirs", 2, 100)
SIMPLIFY_DEG = 0.001           # about 100 m, coordinates to 4 decimals: the watersheds are tens of miles across and the layer is a point test


def _round(c):
    return [_round(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 4), round(c[1], 4)]


def normalize(feats: list[dict], kind: str) -> list[dict]:
    from shapely.geometry import mapping
    out = []
    for f in feats:
        a = f.get("attributes") or {}
        rings = (f.get("geometry") or {}).get("rings")
        if not rings or a.get("WSHD_ID") in (None, "", 0):          # id 0 is the service's "no watershed" bucket
            continue
        g = rings_to_geometry(rings)
        if g is None:
            continue
        g = g.simplify(SIMPLIFY_DEG, preserve_topology=True)
        if g.is_empty:
            continue
        m = mapping(g)
        out.append({"type": "Feature", "bbox": [round(x, 4) for x in g.bounds],
                    "properties": {"KIND": kind, "WSHD_ID": int(a["WSHD_ID"])},
                    "geometry": {"type": m["type"], "coordinates": _round(m["coordinates"])}})
    return out


def reservoir_names(feats: list[dict]) -> dict[str, list[str]]:
    """{watershed id: [reservoir names]} from the PWS Reservoir layer's WSHD_ID and WATERBODY."""
    out: dict[str, set] = {}
    for f in feats:
        a = f.get("attributes") or {}
        wid, name = a.get("WSHD_ID"), str(a.get("WATERBODY") or "").strip()
        if wid in (None, "", 0) or not name:                        # id 0 gathers reservoirs assigned to no watershed
            continue
        out.setdefault(str(int(wid)), set()).add(name.title())
    return {k: sorted(v) for k, v in sorted(out.items(), key=lambda kv: int(kv[0]))}


def build(out_path: str = OUT_PATH, meta_path: str = META_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    feats, counts = [], {}
    for name, lyr, kind, page in LAYERS:
        got = normalize(AP.pull(f"{SERVICE}/{lyr}", os.path.join(raw_dir, name), do_download, page=page, precision=5), kind)
        counts[kind] = len(got)
        feats.extend(got)
    feats.sort(key=lambda x: (x["properties"]["KIND"], x["properties"]["WSHD_ID"]))
    rname, rlyr, rpage = RESERVOIRS
    names = reservoir_names(AP.pull(f"{SERVICE}/{rlyr}", os.path.join(raw_dir, rname), do_download, page=rpage, precision=5, geometry=False))
    today = _dt.date.today().isoformat()
    ws_ids = {f["properties"]["WSHD_ID"] for f in feats if f["properties"]["KIND"] == "truncated watershed"}
    meta = {"source": "Texas Commission on Environmental Quality — Source Water Assessment viewer, surface-water watersheds", "source_url": SERVICE,
            "layers": {kind: f"{SERVICE}/{lyr}" for _, lyr, kind, _ in LAYERS}, "reservoir_names_from": f"{SERVICE}/{rlyr}",
            "vintage": f"TCEQ map service as read {today}", "retrieved": today, "features": len(feats), "by_kind": counts,
            "watersheds_named": sum(1 for w in ws_ids if str(w) in names), "reservoir_names": names,
            "simplify_tolerance_m": 100, "coordinate_decimals": 4,
            "note": ("KIND is 'truncated watershed' (the drainage area upstream of a public water system's surface-water source, cut to the reach TCEQ "
                     "assesses) or 'area of primary influence' (the part of it TCEQ treats as most sensitive); WSHD_ID is TCEQ's watershed id, shared "
                     "with the PWS Reservoir layer whose names are kept here by id. Drainage-area and storage figures the service publishes without "
                     "units are left out. A watershed is TCEQ's protection-planning geography, not a restriction on a parcel, a finding about its "
                     "runoff, service, or a statement about a reservoir's supply. Boundaries are simplified to about 100 m. Reservoirs the service files under watershed id 0 (none) are left out. Read at render time by the "
                     "source_water_protection line.")}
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
    print(f"{m['features']} polygons ({m['by_kind']}), {m['watersheds_named']} watersheds with a reservoir name → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

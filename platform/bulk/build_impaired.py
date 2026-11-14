#!/usr/bin/env python3
"""TCEQ's impaired water bodies (the Integrated Report's 303(d) segments)
→ data/water/impaired.json.

What. TCEQ publishes the stream segments and reservoirs its current Texas
Integrated Report lists as impaired — not meeting a designated use — as
two map services: Segments/SegmentsLineImpaired (streams, polylines) and
Segments/SegmentsPolyImpaired (reservoirs, polygons). Each carries the
segment id and name, the basin, the report year, the segment's size and a
flag per use: aquatic life, contact recreation, general use, fish
consumption, public water supply, oyster waters, recreational beaches.
This builder pulls both with geometry simplified at the service
(maxAllowableOffset 0.0005°, about 50 m) and rounded to four decimals, and
keeps the fields as the service names them.

What it is not. An impaired segment is a water body TCEQ lists against a
use on a report date; a parcel near it is near a listed segment, nothing
more — not a finding about the parcel's water, its well or its runoff. The
site line (impaired.py) says so.

Source (read 2026-09-15; the 2026 Integrated Report):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Segments/SegmentsLineImpaired/MapServer/0
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Segments/SegmentsPolyImpaired/MapServer/0

Usage:
  python3 platform/bulk/build_impaired.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import urllib.parse
import urllib.request

VERSION = "impaired-1"
UA = "Mozilla/5.0 (ACRE AI; impaired waters)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "impaired.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_impaired")
BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Segments/{svc}/MapServer/0/query"
SERVICES = (("SegmentsLineImpaired", "stream"), ("SegmentsPolyImpaired", "reservoir"))
FIELDS = ("SEG_ID", "SEG_NAME", "BASIN_NAME", "IR_YEAR", "RETIRED_IND", "IMPAIRED", "SIZE_", "SIZE_UNIT",
          "IMP_AQUATIC_LIFE", "IMP_CONTACT_REC", "IMP_GENERAL", "IMP_FISH_CONSUMPTION", "IMP_PWS", "IMP_OYSTER_WATERS", "IMP_REC_BEACHES")
USES = (("IMP_AQUATIC_LIFE", "aquatic life"), ("IMP_CONTACT_REC", "contact recreation"), ("IMP_GENERAL", "general use"),
        ("IMP_FISH_CONSUMPTION", "fish consumption"), ("IMP_PWS", "public water supply"), ("IMP_OYSTER_WATERS", "oyster waters"),
        ("IMP_REC_BEACHES", "recreational beaches"))
PAGE = 1000


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def pull(svc: str, raw_dir: str, do_download: bool) -> list[dict]:
    """Every feature of one service, paged, cached per page."""
    feats: list[dict] = []
    offset = 0
    while True:
        path = os.path.join(raw_dir, f"{svc}_{offset}.json")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        elif do_download:
            q = {"where": "1=1", "outFields": ",".join(FIELDS), "returnGeometry": "true", "outSR": "4326",
                 "maxAllowableOffset": "0.0005", "geometryPrecision": "4", "resultOffset": str(offset),
                 "resultRecordCount": str(PAGE), "f": "pjson"}
            d = _get(BASE.format(svc=svc) + "?" + urllib.parse.urlencode(q))
            if "error" in d:
                raise RuntimeError(f"{svc}: {d['error']}")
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
    out = []
    for f in feats:
        a = f.get("attributes") or {}
        g = f.get("geometry") or {}
        coords = g.get("paths") if kind == "stream" else g.get("rings")
        if not coords:
            continue
        year = a.get("IR_YEAR")
        try:
            year = int(float(year)) if year not in (None, "") else None
        except (TypeError, ValueError):
            year = None
        coords = _simplify(coords, kind)
        if not coords:
            continue
        out.append({"kind": kind, "seg_id": str(a.get("SEG_ID") or "").strip(), "name": str(a.get("SEG_NAME") or "").strip(),
                    "basin": str(a.get("BASIN_NAME") or "").strip(), "ir_year": year,
                    "retired": str(a.get("RETIRED_IND") or "").upper() == "Y",
                    "size": a.get("SIZE_"), "size_unit": str(a.get("SIZE_UNIT") or "").strip(),
                    "uses": [name for col, name in USES if str(a.get(col) or "").upper() == "Y"],
                    "geometry": {"type": "MultiLineString" if kind == "stream" else "Polygon", "coordinates": coords}})
    out.sort(key=lambda e: (e["kind"], e["seg_id"]))
    return out


SIMPLIFY_DEG = 0.001        # ~100 m: enough to say "how far to the listed segment", a tenth of the file otherwise


def _simplify(coords, kind: str):
    """Douglas-Peucker at SIMPLIFY_DEG with topology kept, coordinates to four
    decimals; a part that collapses is dropped, a feature whose parts all
    collapse returns None."""
    from shapely.geometry import MultiLineString, MultiPolygon, Polygon
    try:
        if kind == "stream":
            g = MultiLineString([p for p in coords if len(p) >= 2]).simplify(SIMPLIFY_DEG, preserve_topology=True)
            parts = [list(ls.coords) for ls in getattr(g, "geoms", [g]) if not ls.is_empty]
            return [[[round(x, 4), round(y, 4)] for x, y in ls] for ls in parts if len(ls) >= 2] or None
        g = Polygon(coords[0], [r for r in coords[1:] if len(r) >= 4]).buffer(0).simplify(SIMPLIFY_DEG, preserve_topology=True)
        if g.is_empty:
            return None
        if isinstance(g, MultiPolygon):
            g = max(g.geoms, key=lambda q: q.area)
        assert isinstance(g, Polygon)
        rings = [list(g.exterior.coords)] + [list(i.coords) for i in g.interiors]
        return [[[round(x, 4), round(y, 4)] for x, y in r] for r in rings if len(r) >= 4] or None
    except (ValueError, TypeError):
        return None


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    segs: list[dict] = []
    for svc, kind in SERVICES:
        segs.extend(normalize(pull(svc, raw_dir, do_download), kind))
    years = sorted({e["ir_year"] for e in segs if e["ir_year"]})
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sources": [BASE.format(svc=s) for s, _ in SERVICES],
            "streams": sum(1 for e in segs if e["kind"] == "stream"), "reservoirs": sum(1 for e in segs if e["kind"] == "reservoir"),
            "report_years": years, "simplification": "maxAllowableOffset 0.0005 degrees at the service, coordinates to 4 decimals",
            "uses": [n for _, n in USES]}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "segments": segs}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['streams']} impaired stream segments, {m['reservoirs']} impaired reservoirs, Integrated Report {m['report_years']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

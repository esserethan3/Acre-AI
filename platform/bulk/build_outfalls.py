#!/usr/bin/env python3
"""TCEQ's mapped wastewater outfalls → data/water/outfalls.json.

What. TCEQ maps the outfalls of the wastewater discharges it permits under
the Texas Pollutant Discharge Elimination System: 4,626 points, each with
the TCEQ permit number, the outfall number, the NPDES number, the
permittee, the permit status, a discharge type code, the county, the
receiving stream segment and basin, and how the point was located.

What it is not. An outfall is where a permit allows a discharge to enter a
water body; the point carries no permitted flow, no reported discharge and
no plant capacity — those are in the permit and the discharge monitoring
reports, which this layer does not carry. Nearness to an outfall is a
neighbourhood fact and says nothing about a parcel's ability to connect to
a sewer. The site line (outfalls.py) says so.

Source (read 2026-09-16):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Outfalls/OutfallsViewer_PRD/MapServer/0

Usage:
  python3 platform/bulk/build_outfalls.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402

VERSION = "outfalls-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "outfalls.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_outfalls")
LAYER = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Outfalls/OutfallsViewer_PRD/MapServer/0"
# STATUS and DTYPE are TCEQ's own codes (C/P; D/W/S/M/G/C/R on 2026-09-16). The service publishes no coded
# domain and no legend labels for them, so they are carried as codes and said as codes.
DTYPE: dict = {}


def _s(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def normalize(feats: list[dict]) -> list[dict]:
    out, seen = [], set()
    for f in feats:
        a = f.get("attributes") or {}
        pt = AP.point(f)
        if pt is None:
            continue
        permit = _s(a.get("PERMIT_NUM"))
        key = (permit, _s(a.get("OUTFALL")), pt)
        if key in seen:
            continue
        seen.add(key)
        out.append({"permit": permit, "outfall": _s(a.get("OUTFALL")), "npdes": _s(a.get("NPDES_NUM")), "permittee": _s(a.get("PERMITTEE")),
                    "status": _s(a.get("STATUS")), "dtype": _s(a.get("DTYPE")), "county": _s(a.get("COUNTY")).title(),
                    "segment": _s(a.get("SEGMENT")), "basin": _s(a.get("BASIN")), "lat": pt[0], "lon": pt[1]})
    out.sort(key=lambda o: (o["permit"], o["outfall"], o["lat"], o["lon"]))
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    from collections import Counter
    pts = normalize(AP.pull(LAYER, raw_dir, do_download, page=1000, precision=8))
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "source": LAYER, "outfalls": len(pts),
            "permits": len({p["permit"] for p in pts if p["permit"]}), "status_codes": dict(Counter(p["status"] for p in pts).most_common(8)),
            "dtype_codes": dict(Counter(p["dtype"] for p in pts).most_common(10)), "dtype_names": DTYPE,
            "codes_note": "STATUS and DTYPE are carried as TCEQ codes; the service publishes no domain or legend for them",
            "note": "TCEQ's mapped TPDES outfalls: permit, outfall and NPDES numbers, permittee, status, discharge type, receiving segment. No permitted flow, no reported discharge, no plant capacity — the permit and DMRs carry those. Read at render time by outfalls.py."}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "outfalls": pts}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['outfalls']:,} mapped wastewater outfalls under {m['permits']:,} permits → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The wells store, read for an area: data/oil/wells/<county code>.json.gz (platform/bulk/build_oil_wells.py).

One file a county, keyed by the API number's county digits. An area that crosses a county line reads every county
whose box (wells.meta.json, county_boxes) meets it. A file is read once and kept while the process runs.
"""

from __future__ import annotations

import gzip
import json
import os
from functools import lru_cache

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WELLS = os.path.join(ROOT, "data", "oil", "wells")
META = os.path.join(ROOT, "data", "oil", "wells.meta.json")


@lru_cache(maxsize=1)
def meta() -> dict:
    try:
        with open(META, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=24)
def county(code: str) -> dict:
    """{api8: record} for a county code ("317"); empty where no file is held."""
    p = os.path.join(WELLS, f"{code}.json.gz")
    try:
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {r["api"]: r for r in d.get("wells") or [] if r.get("api")}


def well(api8: str) -> dict | None:
    return county(api8[:3]).get(api8) if api8 and len(api8) == 8 else None


def counties_for_box(lon0: float, lat0: float, lon1: float, lat1: float) -> list[str]:
    out = []
    for code, b in (meta().get("county_boxes") or {}).items():
        if not isinstance(b, list) or len(b) < 4:
            continue
        mnlat, mnlon, mxlat, mxlon = b[:4]
        if mnlon <= lon1 and mxlon >= lon0 and mnlat <= lat1 and mxlat >= lat0:
            out.append(code)
    return sorted(out)


def in_box(lon0: float, lat0: float, lon1: float, lat1: float, codes: list[str] | None = None) -> list[dict]:
    """Every well bore whose surface location or bottom-hole spot lies in the box."""
    out = []
    for code in codes if codes is not None else counties_for_box(lon0, lat0, lon1, lat1):
        for r in county(code).values():
            pts = [(r.get("lon"), r.get("lat")), (r.get("blon"), r.get("blat"))]
            if any(x is not None and y is not None and lon0 <= x <= lon1 and lat0 <= y <= lat1 for x, y in pts):
                out.append(r)
    return out


def as_of() -> dict:
    m = meta()
    return {
        "store": m.get("version"),
        "built": m.get("built"),
        "retrieved": m.get("retrieved"),
        "published": m.get("published"),
        "production_latest_month": (m.get("production") or {}).get("latest_month"),
    }

"""Two point lookups at render time over the committed overlays
(data/overlays, landoverlay.Overlays): the 1981–2010 annual precipitation
normal band the centroid falls in (TWDB's NRCS/PRISM shapefile, one-inch
bands) and the regional water planning area (TWDB RWPA letter and name).

A 30-year normal for a band is climate context for the band, never a
measurement at a parcel; the site line says so. Nothing here is stamped.
"""
from __future__ import annotations

import functools
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402

PRECIP = "precip_normals"
RWPA = "rwpa"
HUC8 = "huc8"


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def _has(layer: str) -> bool:
    return os.path.exists(os.path.join(_ov().directory, layer + ".geojson"))


def normal_inches(lat, lon) -> dict | None:
    """{"inches": int, "meta": {...}} for the band containing the point, or
    None outside every band or without the layer."""
    if not _has(PRECIP):
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), PRECIP)
    except (TypeError, ValueError):
        return None
    vals = []
    for h in hits:
        v = h.get("PrecipInch")
        if v is None:
            continue
        try:
            vals.append(float(v))
        except (TypeError, ValueError):
            continue
    if not vals:
        return None
    return {"inches": int(round(min(vals))), "meta": _ov().meta(PRECIP)}


def planning_area(lat, lon) -> dict | None:
    """{"letter": "K", "name": "Lower Colorado"} or None."""
    if not _has(RWPA):
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), RWPA)
    except (TypeError, ValueError):
        return None
    for h in hits:
        if h.get("LETTER"):
            return {"letter": str(h["LETTER"]).strip(), "name": str(h.get("REG_NAME") or "").strip()}
    return None


def subbasin(lat, lon) -> dict | None:
    """{"huc8": "12090205", "name": "Austin-Travis Lakes", "basin": "Middle Colorado-Llano", "region": "..."} or None."""
    if not _has(HUC8):
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), HUC8)
    except (TypeError, ValueError):
        return None
    for h in hits:
        if h.get("HUC_8"):
            return {"huc8": str(h["HUC_8"]).strip(), "name": str(h.get("SUBBASIN") or "").strip(),
                    "basin": str(h.get("BASIN") or "").strip(), "region": str(h.get("REGION") or "").strip()}
    return None

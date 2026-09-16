"""Whether a parcel's centroid lies in one of TCEQ's four watermaster
areas, and which final-determination (adjudication) watershed holds it,
looked up at render time from data/overlays/watermaster.geojson and
data/overlays/fd_watersheds.geojson (build_watermaster.py) through
landoverlay.

A watermaster area says how diversions there are administered — never
that a right, permit or water attaches to a parcel; the adjudication
watershed names the proceeding that settled the basin's rights. The site
line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402

WM = "watermaster"
FD = "fd_watersheds"


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def _has(layer: str) -> bool:
    return os.path.exists(os.path.join(_ov().directory, layer + ".geojson"))


def meta(layer: str = WM) -> dict:
    return _ov().meta(layer) if _has(layer) else {}


def area_at(lat, lon) -> str | None:
    """The watermaster area's name, "" when the layer holds the point in
    none, None without the layer or coordinates."""
    if not _has(WM):
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), WM)
    except (TypeError, ValueError):
        return None
    names = sorted({str(h.get("WM_AREA") or "").strip() for h in hits if h.get("WM_AREA")})
    return names[0] if names else ""


def fd_watershed_at(lat, lon) -> str | None:
    """The final-determination watershed's label, "" when none, None without the layer."""
    if not _has(FD):
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), FD)
    except (TypeError, ValueError):
        return None
    names = sorted({str(h.get("FDWS_LABEL") or "").strip() for h in hits if h.get("FDWS_LABEL")})
    return names[0] if names else ""

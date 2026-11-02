"""TCEQ's source-water capture zones containing a point, looked up at
render time over data/overlays/capture_zones.geojson (build_capture_zones.py)
with the system named from SDWIS (pwsarea.system).

A capture zone is the area from which groundwater reaches a public supply
well within a travel time (2 years, 5 years) or a half-mile circle where
no travel-time zone is delineated: TCEQ's protection-planning delineation,
not a restriction on the parcel, not a finding about its water and not
service. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402
import pwsarea  # noqa: E402

LAYER = "capture_zones"
ORDER = {"2-year time of travel": 0, "5-year time of travel": 1, "half-mile fixed radius": 2}


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def reload() -> None:
    _ov.cache_clear()


def meta() -> dict:
    try:
        return _ov().meta(LAYER) or {}
    except (KeyError, OSError, AttributeError):
        return {}


def available() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def zones_at(lat, lon) -> list[dict] | None:
    """[{"zone", "pws_id", "sdwis_id", "source_id", "system": name or None}] innermost first,
    [] outside every zone, None without the layer or coordinates."""
    if not available():
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), LAYER)
    except (TypeError, ValueError):
        return None
    out = []
    for h in hits:
        pws = str(h.get("PWS_ID") or "").strip()
        s = pwsarea.system("TX" + pws) if pws else None
        out.append({"zone": str(h.get("ZONE") or ""), "pws_id": pws, "sdwis_id": ("TX" + pws) if pws else "", "source_id": str(h.get("SOURCE_ID") or "").strip(),
                    "system": (s or {}).get("name")})
    out.sort(key=lambda z: (ORDER.get(z["zone"], 9), z["pws_id"], z["source_id"]))
    return out

"""TCEQ's source-water assessment watersheds containing a point, looked up
at render time over data/overlays/swap_watersheds.geojson
(build_swap_watersheds.py), with the reservoir names TCEQ publishes for
each watershed id.

A watershed here is the drainage area TCEQ delineated upstream of a public
water system's surface-water source, and the area of primary influence
the part of it TCEQ treats as most sensitive: protection-planning
geography, not a restriction on the parcel, not a finding about its
runoff, not service. The site line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402

LAYER = "swap_watersheds"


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


def watersheds_at(lat, lon) -> list[dict] | None:
    """[{"wshd_id", "reservoirs": [names], "primary_influence": bool}] one per
    watershed id containing the point, [] outside every one, None without
    the layer or coordinates."""
    if not available():
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), LAYER)
    except (TypeError, ValueError):
        return None
    names = meta().get("reservoir_names") or {}
    by: dict[int, dict] = {}
    for h in hits:
        v = h.get("WSHD_ID")
        if v is None:
            continue
        try:
            wid = int(v)
        except (TypeError, ValueError):
            continue
        e = by.setdefault(wid, {"wshd_id": wid, "reservoirs": list(names.get(str(wid)) or []), "primary_influence": False})
        if str(h.get("KIND") or "") == "area of primary influence":
            e["primary_influence"] = True
    return [by[k] for k in sorted(by)]

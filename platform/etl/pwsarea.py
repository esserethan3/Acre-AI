"""The public water system service area(s) a parcel's centroid lies in,
looked up at render time from data/overlays/pws_areas.geojson (TWDB's
provisional water service boundaries, build_pws_areas.py) through
landoverlay, with the system's own SDWIS facts from data/pws/systems.json.

A service-area polygon is where a utility reports serving on the date it
drew it — not a will-serve commitment, not an available-capacity figure
and not a tap; the CCN holds the right to serve. The site line says so.
Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402

LAYER = "pws_areas"
SYSTEMS = os.path.join(ROOT, "data", "pws", "systems.json")
TYPE_WORDS = {"CWS": "community system", "NTNCWS": "non-transient non-community system", "TNCWS": "transient non-community system"}
SOURCE_WORDS = {"GW": "groundwater", "SW": "surface water", "GWP": "purchased groundwater", "SWP": "purchased surface water",
                "GU": "groundwater under surface-water influence", "GUP": "purchased groundwater under surface-water influence"}


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


@functools.lru_cache(maxsize=1)
def _systems() -> dict:
    if not os.path.exists(SYSTEMS):
        return {"meta": {}, "systems": {}}
    with open(SYSTEMS, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _ov.cache_clear()
    _systems.cache_clear()
    _COVERAGE.clear()


def has_layer() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def meta() -> dict:
    return _ov().meta(LAYER) if has_layer() else {}


def systems_meta() -> dict:
    return _systems().get("meta") or {}


def areas_at(lat, lon) -> list[dict] | None:
    """[{"pwsid", "name", "active", "source", "updated"}] for every mapped
    area containing the point (active first), [] when none, None without
    the layer or coordinates."""
    if not has_layer():
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), LAYER)
    except (TypeError, ValueError):
        return None
    out = []
    for h in hits:
        if not h.get("PWSID"):
            continue
        out.append({"pwsid": str(h["PWSID"]), "name": str(h.get("NAME") or "").strip(), "active": bool(h.get("ACTIVE")),
                    "source": str(h.get("SOURCE") or "").strip(), "updated": h.get("UPDATED")})
    out.sort(key=lambda a: (not a["active"], a["pwsid"]))
    return out


# (systems, layer, result) for the stores last counted: holding the two objects keeps their ids from being reused, so a
# store swapped in (a test's fixture, a reload) is counted afresh rather than read from a stale entry.
_COVERAGE: dict = {}


def community_coverage() -> dict:
    """How many of the systems SDWIS lists as active community water systems have a service area on TWDB's layer:
    {"active_community", "mapped", "unmapped"}, or {} without either store or with no such system. A community system
    with no polygon has not submitted one; it is not a system that serves nobody, and a parcel outside every boundary
    may still lie in an unmapped system's area."""
    if not has_layer():
        return {}
    systems = _systems().get("systems") or {}
    layer = _ov()._layer(LAYER)
    key = (id(systems), id(layer))
    if key not in _COVERAGE:
        ids = {str((f.get("properties") or {}).get("PWSID") or "").strip().upper() for f in layer.get("features") or []}
        act = [k for k, v in systems.items() if isinstance(v, dict) and v.get("type") == "CWS" and v.get("activity") == "A"]
        mapped = sum(1 for k in act if str(k).strip().upper() in ids)
        _COVERAGE.clear()
        _COVERAGE[key] = (systems, layer, {"active_community": len(act), "mapped": mapped, "unmapped": len(act) - mapped}
                          if act else {})
    return _COVERAGE[key][2]


def system(pwsid) -> dict | None:
    """The SDWIS facts for a PWS id, or None."""
    if not pwsid:
        return None
    return (_systems().get("systems") or {}).get(str(pwsid).strip().upper())


def describe_system(s: dict | None) -> str:
    """'community system, groundwater, 6,035 served, 2,911 connections' from SDWIS facts."""
    if not s:
        return ""
    bits = []
    if s.get("type"):
        bits.append(TYPE_WORDS.get(s["type"], s["type"]))
    if s.get("activity") and s["activity"] != "A":
        bits.append(f"SDWIS activity code {s['activity']} (not listed as active)")
    if s.get("primary_source"):
        bits.append(SOURCE_WORDS.get(s["primary_source"], f"source code {s['primary_source']}"))
    if s.get("population") is not None:
        bits.append(f"{s['population']:,} served")
    if s.get("connections") is not None:
        bits.append(f"{s['connections']:,} connections")
    if s.get("wholesaler"):
        bits.append("a wholesaler")
    return ", ".join(bits)

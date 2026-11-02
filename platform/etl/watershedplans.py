"""TCEQ's watershed protection plans containing a point, looked up at render
time over data/overlays/watershed_plans.geojson (build_watershed_plans.py),
with the plan's sponsor, local lead, EPA acceptance date and website read
from data/water/watershed_plans.json by TCEQ's VISION_ID.

A watershed protection plan is a locally written, stakeholder-led Clean
Water Act §319 plan for reducing nonpoint source pollution in a named
watershed. It is VOLUNTARY and NONREGULATORY: inside a plan's area means a
plan exists over the land, not that the land is restricted, not that its
water is impaired, and not that anyone is entitled to water. EPA acceptance
is a status with a date; a plan without one is in development. The site
line says all of this. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import landoverlay  # noqa: E402

LAYER = "watershed_plans"
STORE = os.path.join(ROOT, "data", "water", "watershed_plans.json")


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


@functools.lru_cache(maxsize=1)
def _store() -> dict:
    try:
        with open(STORE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def reload() -> None:
    _ov.cache_clear()
    _store.cache_clear()


def meta() -> dict:
    try:
        return _ov().meta(LAYER) or {}
    except (KeyError, OSError, AttributeError):
        return {}


def store_meta() -> dict:
    return (_store().get("meta") or {})


def available() -> bool:
    return os.path.exists(os.path.join(_ov().directory, LAYER + ".geojson"))


def plans_at(lat, lon) -> list[dict] | None:
    """[{"vision_id", "watershed", "sponsor", "local_lead", "website",
    "epa_accepted", "plan_stage", "boundary_source", "acreage_reported"}],
    [] outside every plan area, None without the layer or coordinates.

    The overlay carries only the four properties needed to identify the plan;
    everything else is read from the attribute store by VISION_ID, so the two
    cannot drift into two different answers."""
    if not available():
        return None
    try:
        hits = _ov().hits(float(lat), float(lon), LAYER)
    except (TypeError, ValueError):
        return None
    plans = (_store().get("plans") or {})
    out = []
    for h in hits:
        vid = str(h.get("VISION_ID") or "").strip()
        rec = plans.get(vid) or {}
        out.append({"vision_id": vid,
                    "watershed": rec.get("watershed") or str(h.get("WATERSHED") or ""),
                    "sponsor": rec.get("sponsor") or str(h.get("SPONSOR") or ""),
                    "local_lead": rec.get("local_lead") or "",
                    "website": rec.get("website") or "",
                    "boundary_source": rec.get("boundary_source"),
                    "acreage_reported": rec.get("acreage_reported"),
                    "epa_accepted": rec.get("epa_accepted") or (str(h.get("EPA_ACCEPTED") or "").strip() or None),
                    "plan_stage": rec.get("plan_stage") or ""})
    out.sort(key=lambda p: (p["epa_accepted"] or "9999", p["vision_id"]))
    return out

"""NWS flood categories and record crests for the gauge the gauge line
names, looked up at render time from data/water/flood_stages.json
(build_floodstages.py) by USGS site number. A category is the stage at
which the forecast office expects impacts near the gauge; a crest is one
day at that gauge. Neither is a finding about a parcel. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_stages.json")
ORDER = ("action", "minor", "moderate", "major")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """{"meta": {...}, "by_usgs": {site_no: record}, "by_lid": {lid: record}}."""
    if not os.path.exists(PATH):
        return {"meta": {}, "by_usgs": {}, "by_lid": {}}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    by_usgs, by_lid = {}, {}
    for g in d.get("gauges", []):
        by_lid[g["lid"]] = g
        if g.get("usgs"):
            by_usgs.setdefault(g["usgs"], g)
    return {"meta": d.get("meta") or {}, "by_usgs": by_usgs, "by_lid": by_lid}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()["meta"]


def for_usgs(site_no) -> dict | None:
    """The NWS gauge record at this USGS site number, or None."""
    if site_no is None:
        return None
    return _load()["by_usgs"].get(str(site_no).strip())


def describe(g: dict) -> str | None:
    """'NWS flood stages minor 13, moderate 14, major 18 ft; record crest 16.1 ft on 2015-10-30'
    for a record with categories or crests, else None."""
    if not g:
        return None
    unit = g.get("stage_unit") or "ft"
    parts = []
    cats = g.get("categories") or {}
    steps = [f"{name} {cats[name]['stage_ft']:g}" for name in ORDER if name in cats and cats[name].get("stage_ft") is not None]
    if steps:
        parts.append(f"NWS flood stages {', '.join(steps)} {unit}")
    crests = g.get("crests") or []
    if crests:
        c = crests[0]
        parts.append(f"record crest {c['stage_ft']:g} {unit} on {c['date']}{' (preliminary)' if c.get('preliminary') else ''}")
    if not parts:
        return None
    if not g.get("in_service", True):
        parts.append("gauge listed out of service")
    return "; ".join(parts)

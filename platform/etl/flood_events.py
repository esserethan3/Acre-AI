"""Flood history around a parcel and in its county: the flood, flash flood, coastal flood and storm surge events NOAA's
Storm Events Database holds for Texas from 1996, read at render time from data/water/flood_events.json
(build_flood_events.py).

A Storm Events row is a REPORT: where an NWS office says flooding was observed, with the deaths, injuries and damage it
entered. It is not the flood's extent. A report near the centroid says floods were reported nearby, never that the parcel
flooded or lies in a flood zone; the county's count says what the county's record holds. The site line says both.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_events.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
RADIUS_M = 2 * pointgrid.MILE_M
MARKS = os.path.join(ROOT, "data", "water", "high_water_marks.json")
MARK_RADIUS_M = 1 * pointgrid.MILE_M
MULTI = os.path.join(ROOT, "data", "water", "nfip_multiple_loss.json")
LABEL = {"flash_flood": "flash flood", "flood": "flood", "coastal_flood": "coastal flood", "storm_surge": "storm surge"}


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, positioned rows, their grid, rows by county key); empty without the file."""
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    cols = d.get("columns") or []
    rows = [dict(zip(cols, e)) for e in d.get("events", [])]
    pts = [r for r in rows if r.get("lat") is not None and r.get("lon") is not None]
    by_county: dict[str, list] = {}
    for r in rows:
        for f in r.get("counties") or []:
            if f in names:
                by_county.setdefault(county_key(names[f]), []).append(r)
    return d.get("meta") or {}, pts, pointgrid.grid(pts), by_county


def reload() -> None:
    _load.cache_clear()
    _marks.cache_clear()
    _multi.cache_clear()


def meta() -> dict:
    return _load()[0]


def near(lat, lon, radius_m: float = RADIUS_M) -> list[dict]:
    """Every report whose begin position lies inside the radius, nearest first, each with its distance as m."""
    _, pts, g, _ = _load()
    return [dict(pts[i], m=d) for i, d in pointgrid.within(pts, g, lat, lon, radius_m)]


def in_county(name) -> list[dict]:
    return list(_load()[3].get(county_key(name), []))


def summary(rows: list[dict]) -> dict:
    """Counts by type, episodes, deaths and injuries (direct and indirect together), and the latest report."""
    by = {}
    for r in rows:
        by[r["type"]] = by.get(r["type"], 0) + 1
    latest = max(rows, key=lambda r: (r["begin"], r["event_id"])) if rows else None
    return {"events": len(rows), "episodes": len({r["episode_id"] for r in rows}), "by_type": by,
            "deaths": sum((r.get("deaths_direct") or 0) + (r.get("deaths_indirect") or 0) for r in rows),
            "injuries": sum((r.get("injuries_direct") or 0) + (r.get("injuries_indirect") or 0) for r in rows),
            "latest": latest}


@functools.lru_cache(maxsize=1)
def _marks():
    """(meta, events by id, positioned marks, their grid) from build_high_water_marks.py; empty without the file."""
    if not os.path.exists(MARKS):
        return {}, {}, [], {}
    with open(MARKS, encoding="utf-8") as fh:
        d = json.load(fh)
    cols = d.get("columns") or []
    rows = [dict(zip(cols, m)) for m in d.get("marks", [])]
    pts = [r for r in rows if r.get("lat") is not None and r.get("lon") is not None]
    return d.get("meta") or {}, d.get("events") or {}, pts, pointgrid.grid(pts)


def marks_meta() -> dict:
    return _marks()[0]


def marks_near(lat, lon, radius_m: float = MARK_RADIUS_M) -> list[dict]:
    """USGS high-water marks inside the radius, nearest first, each with its distance as m and its event's name."""
    _, evs, pts, g = _marks()
    return [dict(pts[i], m=d, event=(evs.get(str(pts[i]["event_id"])) or {}).get("name")) for i, d in pointgrid.within(pts, g, lat, lon, radius_m)]


@functools.lru_cache(maxsize=1)
def _multi():
    """(meta, tract GEOID -> counts, county key -> counts) from build_nfip_multiple_loss.py; empty without the file."""
    if not os.path.exists(MULTI):
        return {}, {}, {}
    with open(MULTI, encoding="utf-8") as fh:
        d = json.load(fh)
    cols = d.get("columns") or []
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    tracts = {t: dict(zip(cols, row)) for t, row in (d.get("tracts") or {}).items()}
    counties = {county_key(names[f]): dict(zip(cols, row)) for f, row in (d.get("counties") or {}).items() if f in names}
    return d.get("meta") or {}, tracts, counties


def multiple_loss_meta() -> dict:
    return _multi()[0]


def multiple_loss(tract) -> dict | None:
    """FEMA's counts of structures with repeated NFIP claims placed in a 2020 tract; None for a tract with none."""
    return _multi()[1].get(str(tract)) if tract else None


def multiple_loss_county(name) -> dict | None:
    return _multi()[2].get(county_key(name)) if name else None


def kinds(by: dict) -> str:
    order = ("flash_flood", "flood", "coastal_flood", "storm_surge")
    return ", ".join(f"{by[k]:,} {LABEL[k]}{'s' if by[k] != 1 else ''}" for k in order if by.get(k))

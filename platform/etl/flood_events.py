"""Flood history around a parcel and in its county: the flood, flash flood, coastal flood and storm surge events NOAA's
Storm Events Database holds for Texas from 1996, read at render time from data/water/flood_events.json
(build_flood_events.py).

A Storm Events row is a REPORT: where an NWS office says flooding was observed, with the deaths, injuries and damage it
entered. It is not the flood's extent. A report near the centroid says floods were reported nearby, never that the parcel
flooded or lies in a flood zone; the county's count says what the county's record holds. The site line says both.

The same module reads the line's other flood records: USGS high-water marks (high_water_marks.json), FEMA's structures
with repeated NFIP claims (nfip_multiple_loss.json) and FEMA's disaster assistance registrations with flood damage, per
census tract and disaster (flood_assistance.json).
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_events.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
RADIUS_M = 2 * pointgrid.MILE_M
MARKS = os.path.join(ROOT, "data", "water", "high_water_marks.json")
MARK_RADIUS_M = 1 * pointgrid.MILE_M
MULTI = os.path.join(ROOT, "data", "water", "nfip_multiple_loss.json")
MULTI_MIN_SHARE = 0.05       # a 2010-only tract holding less of the parcel's 2020 tract's land than this is not read
ASSIST = os.path.join(ROOT, "data", "water", "flood_assistance.json")
ASSIST_MIN_SHARE = 0.05      # a 2010 tract holding less of a 2020 tract's land than this is left out of its sum
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
LABEL = {"flash_flood": "flash flood", "flood": "flood", "coastal_flood": "coastal flood", "storm_surge": "storm surge"}


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, the positioned reports as Points, their grid, every report, the places in it of each county's by its key);
    empty without the file."""
    if not os.path.exists(PATH):
        return {}, [], {}, [], {}
    fips: list = []
    d = packedrows.load(PATH, "events", at=("lat", "lon"), fields="columns",
                        each=lambda block: fips.extend(r.get("counties") or [] for r in block))
    names = {}
    if os.path.exists(COUNTIES):
        names = {p["fips"]: p["name"] for p in packedrows.properties(COUNTIES)}
    pts = pointgrid.Points.of(d.get("events") or [])
    by_county: dict[str, list] = {}
    for i, fs in enumerate(fips):
        for f in fs:
            if f in names:
                by_county.setdefault(county_key(names[f]), []).append(i)
    return d.get("meta") or {}, pts, pointgrid.grid(pts), d.get("events") or [], by_county


def reload() -> None:
    _load.cache_clear()
    _county.cache_clear()
    _marks.cache_clear()
    _multi.cache_clear()
    _assist.cache_clear()


def meta() -> dict:
    return _load()[0]


def near(lat, lon, radius_m: float = RADIUS_M) -> list[dict]:
    """Every report whose begin position lies inside the radius, nearest first, each with its distance as m."""
    pts, g = _load()[1:3]
    return [dict(r, m=d) for r, d in pointgrid.rows_within(pts, g, lat, lon, radius_m)]


def in_county(name) -> list[dict]:
    rows, by_county = _load()[3:]
    return [rows[i] for i in by_county.get(county_key(name), [])]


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


@functools.lru_cache(maxsize=None)
def _county(key: str) -> dict | None:
    rows = in_county(key)
    return summary(rows) if rows else None


def county_summary(name) -> dict | None:
    """summary of a county's reports; None where it has none. Kept once worked, for they lie all over the store and
    every page in the county asks for it: not to be written into."""
    return _county(county_key(name))


@functools.lru_cache(maxsize=1)
def _marks():
    """(meta, events by id, positioned marks, their grid) from build_high_water_marks.py; empty without the file."""
    if not os.path.exists(MARKS):
        return {}, {}, [], {}
    d = packedrows.load(MARKS, "marks", at=("lat", "lon"), fields="columns")
    pts = pointgrid.Points.of(d.get("marks") or [])
    return d.get("meta") or {}, d.get("events") or {}, pts, pointgrid.grid(pts)


def marks_meta() -> dict:
    return _marks()[0]


def marks_near(lat, lon, radius_m: float = MARK_RADIUS_M) -> list[dict]:
    """USGS high-water marks inside the radius, nearest first, each with its distance as m and its event's name."""
    _, evs, pts, g = _marks()
    return [dict(r, m=d, event=(evs.get(str(r["event_id"])) or {}).get("name"))
            for r, d in pointgrid.rows_within(pts, g, lat, lon, radius_m)]


@functools.lru_cache(maxsize=1)
def _multi():
    """(meta, tract GEOID -> counts, county key -> counts, 2020 tract -> [[2010-only tract, land share], ...]) from
    build_nfip_multiple_loss.py; empty without the file."""
    if not os.path.exists(MULTI):
        return {}, {}, {}, {}
    with open(MULTI, encoding="utf-8") as fh:
        d = json.load(fh)
    cols = d.get("columns") or []
    names = {}
    if os.path.exists(COUNTIES):
        names = {p["fips"]: p["name"] for p in packedrows.properties(COUNTIES)}
    tracts = {t: dict(zip(cols, row)) for t, row in (d.get("tracts") or {}).items()}
    counties = {county_key(names[f]): dict(zip(cols, row)) for f, row in (d.get("counties") or {}).items() if f in names}
    return d.get("meta") or {}, tracts, counties, d.get("tract20_to_10only") or {}


def multiple_loss_meta() -> dict:
    return _multi()[0]


def multiple_loss(tract) -> dict | None:
    """FEMA's counts of structures with repeated NFIP claims placed in a 2020 tract; None for a tract with none."""
    return _multi()[1].get(str(tract)) if tract else None


def multiple_loss_2010(tract) -> dict | None:
    """FEMA's structures filed under the 2010-only tracts holding 5% or more of a 2020 tract's land, summed, with how
    many such tracts: the old tracts' whole counts. None where there are none."""
    _m, tracts, _c, cw = _multi()
    rows = [tracts[x] for x, s in cw.get(str(tract), []) if s >= MULTI_MIN_SHARE and x in tracts] if tract else []
    if not rows:
        return None
    out: dict = {k: sum(r.get(k) or 0 for r in rows) for k in rows[0] if k != "latest_loss"}
    out["latest_loss"] = max((r["latest_loss"] for r in rows if r.get("latest_loss")), default=None)
    out["tracts"] = len(rows)
    return out


def multiple_loss_county(name) -> dict | None:
    return _multi()[2].get(county_key(name)) if name else None


@functools.lru_cache(maxsize=1)
def _assist() -> dict:
    """build_flood_assistance.py's store; empty without the file."""
    if not os.path.exists(ASSIST):
        return {}
    with open(ASSIST, encoding="utf-8") as fh:
        return json.load(fh)


def assistance_meta() -> dict:
    return _assist().get("meta") or {}


def disaster_name(info: dict) -> str:
    """'Hurricane Harvey (2017)' for a named storm, else 'the April 2016 floods' from the incident's first day."""
    title = " ".join(str(info.get("title") or "").split())
    day = str(info.get("began") or info.get("declared") or "")
    if title.upper().startswith(("HURRICANE ", "TROPICAL STORM ")):
        return f"{title.title()} ({day[:4]})"
    month = MONTHS[int(day[5:7]) - 1] + " " if day[5:7].isdigit() and 1 <= int(day[5:7]) <= 12 else ""
    return f"the {month}{day[:4]} floods"


def assistance(tract) -> dict | None:
    """FEMA's registrations with flood damage in a 2020 census tract, by flood disaster, oldest first:
    {"counted": [{"number", "name", "counts": {column: n}, "basis": "tract", "2010 tract" or "2010 tracts"}],
     "none": [names], "pending": [names]}.
    "counted" holds the disasters with registrations there. One FEMA filed on 2020 geography is read on the tract
    itself; one filed on 2010 geography on the 2010 tracts holding at least 5% of its land, from the Census
    relationship file, so a 2010 tract later split counts whole. "none" holds the other disasters that opened individual
    assistance in the tract's county; "pending" those that did, but whose registrations record no flood damage yet.
    None without the store or a tract."""
    d = _assist()
    if not d or not tract:
        return None
    t = str(tract)
    cols = (d.get("meta") or {}).get("columns") or []
    tracts = d.get("tracts") or {}
    cw = (d.get("tract20_to_10") or {}).get(t) or [[t, 1.0]]
    old = [x[0] for x in cw if x[1] >= ASSIST_MIN_SHARE] or [cw[0][0]]
    out: dict = {"counted": [], "none": [], "pending": []}
    for n, info in sorted((d.get("disasters") or {}).items(),
                          key=lambda kv: (kv[1].get("began") or kv[1].get("declared") or "", kv[0])):
        keys = old if info.get("census_year") == 2010 else [t]
        rows = [r for r in ((tracts.get(k) or {}).get(n) for k in keys) if r]
        c = [sum(x) for x in zip(*rows)] if rows else []
        if c and c[0] > 0:
            basis = "tract" if info.get("census_year") != 2010 else "2010 tract" if len(keys) == 1 else "2010 tracts"
            out["counted"].append({"number": n, "name": disaster_name(info), "counts": dict(zip(cols, c)),
                                   "basis": basis})
        elif t[:5] in (info.get("counties") or []):
            out["pending" if info.get("pending") else "none"].append(disaster_name(info))
    return out


def kinds(by: dict) -> str:
    order = ("flash_flood", "flood", "coastal_flood", "storm_surge")
    return ", ".join(f"{by[k]:,} {LABEL[k]}{'s' if by[k] != 1 else ''}" for k in order if by.get(k))

"""A county's US Drought Monitor status, looked up at render time from
data/water/drought.json (build_drought.py) by county name through the
county layer's FIPS. County-scale, weekly, a map — never a measurement at a
parcel, and the site line says so.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "drought.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def _fips() -> dict:
    """county name (lower) → FIPS, from the county boundary layer; the
    drought file's own county names are the fallback."""
    out = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            for f in json.load(fh).get("features", []):
                p = f.get("properties") or {}
                if p.get("name") and p.get("fips"):
                    out[str(p["name"]).strip().lower()] = str(p["fips"])
    for fips, e in (_load().get("counties") or {}).items():
        out.setdefault(str(e.get("county", "")).strip().lower(), fips)
    return out


def reload() -> None:
    _load.cache_clear()
    _fips.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _norm(c) -> str:
    return re.sub(r"\s+county$", "", str(c or "").strip(), flags=re.I).lower()


def status(county) -> dict | None:
    """The county's entry with its latest week pulled out, or None."""
    fips = _fips().get(_norm(county))
    if not fips:
        return None
    e = (_load().get("counties") or {}).get(fips)
    if not e or not e.get("latest"):
        return None
    wk = e["weeks"][e["latest"]]
    first = e["weeks"][sorted(e["weeks"])[0]]
    return {"fips": fips, "county": e["county"], "map": e["latest"], "valid_start": wk.get("valid_start"), "valid_end": wk.get("valid_end"),
            "cumulative": wk.get("cumulative") or {}, "categorical": wk.get("categorical") or {},
            "worst": e.get("worst_latest"), "worst_earliest": e.get("worst_earliest"), "earliest_map": sorted(e["weeks"])[0],
            "weeks": len(e["weeks"]), "first_cumulative": first.get("cumulative") or {}}

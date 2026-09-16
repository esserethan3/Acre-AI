"""A county's State Water Plan projections, looked up at render time: the
2022 plan's demand, supply and need by water-use type from
data/water/water_plan.json (build_water_plan.py), and each cycle's data
summary workbook roll-up — population, demand, existing supply, need,
recommended strategy supply by type, the largest strategies, the projects
serving the county's groups and their capital cost, the sources sited in
the county — from data/water/swp_<cycle>.json (build_swp_workbook.py).

Planning projections for water user groups, summed by county — never a
permit, a supply available to a parcel, or a finding about it. The site
line says so. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_plan.json")
TYPE_WORDS = {"MUNICIPAL": "municipal", "IRRIGATION": "irrigation", "MANUFACTURING": "manufacturing", "MINING": "mining",
              "STEAM ELECTRIC POWER": "steam-electric power", "LIVESTOCK": "livestock", "COUNTY-OTHER": "county-other"}


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()
    _cycle_store.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _key(name) -> str:
    return " ".join(w.capitalize() for w in str(name or "").strip().lower().replace(" county", "").split())


def county(name) -> dict | None:
    if not name:
        return None
    return (_load().get("counties") or {}).get(_key(name))


@functools.lru_cache(maxsize=4)
def _cycle_store(cycle: str) -> dict:
    p = os.path.join(ROOT, "data", "water", f"swp_{cycle}.json")
    if not os.path.exists(p):
        return {"meta": {}, "counties": {}}
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def cycle_meta(cycle: str) -> dict:
    return _cycle_store(cycle).get("meta") or {}


def cycle(name, cycle: str = "2027") -> dict | None:
    """The workbook roll-up for a county in one plan cycle, or None."""
    if not name:
        return None
    return (_cycle_store(cycle).get("counties") or {}).get(_key(name))


def leading_strategy_types(c: dict, decade: int, n: int = 2) -> list[tuple[str, float]]:
    """[(strategy type, af)] for the largest recommended strategy types in a decade."""
    pairs = [(t, v.get(str(decade), 0.0)) for t, v in (c.get("strategy_by_type") or {}).items() if v.get(str(decade), 0.0) > 0]
    pairs.sort(key=lambda p: (-p[1], p[0]))
    return pairs[:n]


def type_word(t: str) -> str:
    return TYPE_WORDS.get(str(t or "").upper(), str(t or "").lower())


def leading_need_types(c: dict, decade: int, n: int = 2) -> list[tuple[str, float]]:
    """[(type word, af)] for the largest need types in a decade, positive only."""
    need = c.get("need") or {}
    pairs = [(type_word(t), v.get(str(decade), 0.0)) for t, v in need.items() if t != "TOTAL" and v.get(str(decade), 0.0) > 0]
    pairs.sort(key=lambda p: (-p[1], p[0]))
    return pairs[:n]

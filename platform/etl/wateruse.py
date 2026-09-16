"""A county's TWDB water use estimates and adopted demand projections,
looked up at render time from data/water/water_use.json
(build_water_use.py): the latest year's total and category split, the
change since the first year, and the adopted regional-plan projections.

An estimate is TWDB's figure for what a category used in the county that
year; a projection is planning demand. Never a permit, a supply, or this
parcel's use. The site line says so.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_use.json")
ORDER = ("Municipal", "Manufacturing", "Mining", "Steam-Electric", "Irrigation", "Livestock")


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": {}}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d, {re.sub(r"[^a-z0-9]", "", k.lower()): k for k in d.get("counties") or {}}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def county(name) -> dict | None:
    """{"history", "projections", "regions"} for a county name in any spelling, or None."""
    d, keys = _load()
    k = re.sub(r"[^a-z0-9]", "", str(name or "").lower().replace("county", ""))
    n = keys.get(k)
    return (d.get("counties") or {}).get(n) if n else None


def af(v) -> str:
    return f"{v:,.0f} acre-ft"


def line(name) -> str | None:
    """The county's water use line, or None without a store or county."""
    c = county(name)
    if not c or not c.get("history"):
        return None
    m = meta()
    hist = c["history"]
    years = sorted(hist)
    y1, y0 = years[-1], years[0]
    latest, first = hist[y1], hist[y0]
    total = latest.get("total") or 0
    parts = []
    if total:
        split = [(cat, latest.get(cat, 0)) for cat in ORDER if latest.get(cat)]
        split.sort(key=lambda kv: -kv[1])
        parts.append(f"{y1} use {af(total)} — " + ", ".join(f"{cat.lower()} {af(v)} ({v / total * 100:.0f}%)" for cat, v in split[:4])
                     + (f", the rest {af(sum(v for _, v in split[4:]))}" if len(split) > 4 else ""))
    else:
        parts.append(f"{y1} use recorded as 0 acre-ft")
    if first.get("total") and total:
        ch = (total - first["total"]) / first["total"] * 100
        parts.append(f"{y0} use {af(first['total'])} ({'up' if ch >= 0 else 'down'} {abs(ch):.0f}% to {y1})")
    proj = c.get("projections") or {}
    if proj:
        py = sorted(proj)
        picks = [y for y in py if y in ("2030", "2050", "2070")] or py[:1]
        parts.append("adopted 2026 regional plan demand " + ", ".join(f"{y}: {af(proj[y].get('total') or 0)}" for y in picks)
                     + (f" (municipal {af(proj[picks[-1]].get('Municipal') or 0)} in {picks[-1]})" if proj[picks[-1]].get("Municipal") else ""))
    upd = m.get("twdb_updated") or "undated"
    return (f"county water use: {'; '.join(parts)} (TWDB water use survey estimates and adopted regional plan projections, TWDB data of {upd}, "
            f"read {m.get('retrieved') or 'undated'}) — county totals of what TWDB estimates each category used, survey responses and TWDB's estimates for "
            "non-respondents together, and planning demand for the decades ahead; never a permit, a supply, or this parcel's use")

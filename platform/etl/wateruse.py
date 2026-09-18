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
            "non-respondents together, and planning demand for the decades ahead; never a permit, a supply, or this parcel's use") + source_clause(name)


# ---- where that water came from (build_water_use_sources.py) ---------------
SOURCES_PATH = os.path.join(ROOT, "data", "water", "water_use_sources.json")
SRC_ORDER = ("municipal", "manufacturing", "mining", "steam-electric", "irrigation", "livestock")


@functools.lru_cache(maxsize=1)
def _sources() -> tuple[dict, dict]:
    if not os.path.exists(SOURCES_PATH):
        return {"meta": {}, "counties": {}}, {}
    with open(SOURCES_PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d, {re.sub(r"[^a-z0-9]", "", k.lower()): k for k in d.get("counties") or {}}


def reload_sources() -> None:
    _sources.cache_clear()


def sources_meta() -> dict:
    return _sources()[0].get("meta") or {}


def sources(name) -> dict | None:
    """{year: {"population": n, category: [total, groundwater, surface water, reuse]}} for a county, or None."""
    d, keys = _sources()
    k = re.sub(r"[^a-z0-9]", "", str(name or "").lower().replace("county", ""))
    n = keys.get(k)
    return (d.get("counties") or {}).get(n) if n else None


def source_clause(name) -> str:
    """'; in 2024 that water came 62% from groundwater, 38% from surface water …' or ''."""
    c = sources(name)
    if not c:
        return ""
    year = max(c)
    rec = c[year]
    gw = sum(v[1] for k, v in rec.items() if k != "population")
    sw = sum(v[2] for k, v in rec.items() if k != "population")
    ru = sum(v[3] for k, v in rec.items() if k != "population")
    tot = gw + sw + ru
    if tot <= 0:
        return ""
    bits = [f"{gw / tot:.0%} groundwater", f"{sw / tot:.0%} surface water"]
    if ru:
        bits.append(f"{ru / tot:.0%} reuse ({af(ru)})")
    lead = [f"{k} {'mostly groundwater' if v[1] > v[2] and v[1] > v[3] else 'mostly surface water' if v[2] > v[1] and v[2] > v[3] else 'mostly reuse' if v[3] > v[1] and v[3] > v[2] else 'split evenly'}"
            for k, v in sorted(((k, v) for k, v in rec.items() if k != "population" and sum(v[1:]) > 0), key=lambda kv: -kv[1][0])[:2]]
    pop = rec.get("population")
    return (f"; in {year} that water came {', '.join(bits)}" + (f" — {'; '.join(lead)}" if lead else "")
            + (f"; the survey counted {pop:,} people in the county" if pop else "")
            + " (TWDB water use survey county report with reuse) — where the water came from, not a permit, and reuse is water used again after treatment, not a new supply")


def reclaimed_clause(name) -> str:
    """What a nearby permitted discharge does and does not say about reclaimed water.

    A site beside a treatment plant with a stated design flow invites an
    obvious inference — that the effluent could be a supply — and the
    inference does not hold on its own. In Texas, using reclaimed water
    requires an authorisation under 30 TAC Chapter 210 held by the PROVIDER,
    separate from the discharge permit entirely: a permit says where treated
    effluent may enter a water body, not that anyone may take it. NO REGISTER
    OF CHAPTER 210 AUTHORISATIONS IS HELD HERE, and none was found published
    in bulk, so this clause never asserts that a reclaimed supply is or is not
    available at a given plant.

    What IS known is the county's own reported reuse, from the TWDB water use
    survey already read for the water-use line: whether anybody in this county
    reported using reclaimed water at all, and how much. A county reporting
    none is not proof that none is possible, and a county reporting a lot is
    not proof that any of it could be contracted here — it is somebody else's
    arrangement, already counted.
    """
    c = sources(name)
    if not c:
        return ""
    year = max(c)
    ru = sum(v[3] for k, v in c[year].items() if k != "population")
    ever = sorted({y for y, rec in c.items()
                   if any(v[3] for k, v in rec.items() if k != "population")})
    if ru:
        seen = (f"{name} County reported {af(ru)} of reuse in {year}"
                + (f", and has reported some in {len(ever)} of the survey's years" if len(ever) > 1 else ""))
    elif ever:
        seen = (f"{name} County reported no reuse in {year}, though it did in "
                f"{', '.join(str(y) for y in ever[-3:])}")
    else:
        seen = f"{name} County has reported no reuse in any year of the survey"
    return (f" — on reclaimed water: {seen}. A discharge permit is not a reclaimed-water supply: taking "
            "reclaimed water in Texas needs a 30 TAC Chapter 210 authorisation held by the provider, which "
            "is a separate instrument, and no register of those authorisations is held here, so nothing "
            "above says whether this plant's effluent could be contracted. Reported reuse is water somebody "
            "already used again, not water available to this parcel")

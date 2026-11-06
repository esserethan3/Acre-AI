"""The flood mitigation projects, evaluations and strategies the amended 2023 regional flood plans list for a county, read
at render time from data/water/flood_plan_projects.json (build_flood_plan_projects.py, from TWDB's compiled list).

A project is a regional flood planning group's recommendation with its estimated cost, not a funded or a built work. The
county's list is the plans', never a finding about the parcel.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_plan_projects.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
TYPE_LABEL = {"lwc upgrade": "low-water crossing upgrade"}


def county_key(name) -> str:
    return re.sub(r"\s+county$", "", str(name or "").strip(), flags=re.I).lower()


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, county key -> {"name", "fmp": [dicts], "fme": [n, cost], "fms": [n, cost]}); empty without the file."""
    if not os.path.exists(PATH):
        return {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    names = {}
    if os.path.exists(COUNTIES):
        with open(COUNTIES, encoding="utf-8") as fh:
            names = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    cols = d.get("fmp_columns") or []
    out = {}
    for f, v in (d.get("counties") or {}).items():
        if f in names:
            out[county_key(names[f])] = {"name": f"{names[f]} County", "fmp": [dict(zip(cols, p)) for p in v.get("fmp") or []],
                                         "fme": v.get("fme") or [0, 0.0], "fms": v.get("fms") or [0, 0.0]}
    return d.get("meta") or {}, out


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def county(name) -> dict | None:
    return _load()[1].get(county_key(name)) if name else None


def money(x) -> str:
    x = float(x or 0)
    if x >= 1e9:
        return f"${x / 1e9:,.2f}B"
    if x >= 1e6:
        return f"${x / 1e6:,.1f}M"
    return f"${x:,.0f}"


def kinds(fmp: list[dict]) -> str:
    """'types: low-water crossing upgrade 2, preparedness 2, detention pond 1' — the plans' own type names, lower-cased."""
    by: dict[str, int] = {}
    for p in fmp:
        t = str(p.get("type") or "other").strip().lower()
        t = TYPE_LABEL.get(t, t)
        by[t] = by.get(t, 0) + 1
    return "types: " + ", ".join(f"{t} {n}" for t, n in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])))


def summary(c: dict) -> str:
    """What the plans list for the county: projects with cost, types, the largest and funding; evaluations; strategies."""
    fmp = c.get("fmp") or []
    bits = []
    if fmp:
        cost = sum(p.get("cost") or 0 for p in fmp)
        big = fmp[0]
        shared = f", shared with {big['counties_named'] - 1} other count{'y' if big['counties_named'] == 2 else 'ies'}" \
            if (big.get("counties_named") or 1) > 1 else ""
        funded = sum(1 for p in fmp if p.get("funded"))
        if len(fmp) == 1:
            fund = f"the plans' funding field reads {'yes' if funded else 'no'} for it"
        else:
            fund = ("the plans' funding field reads yes for none of them" if not funded else
                    f"the plans' funding field reads yes for {funded}" if funded < len(fmp) else
                    "the plans' funding field reads yes for all of them")
        if len(fmp) == 1:
            kind = str(big.get("type") or "other").strip().lower()
            bits.append(f"1 flood mitigation project, {big.get('name') or 'unnamed'} ({money(big.get('cost'))}{shared}; "
                        f"type: {TYPE_LABEL.get(kind, kind)}); {fund}")
        else:
            bits.append(f"{len(fmp)} flood mitigation projects ({money(cost)} in all; {kinds(fmp)}), the largest "
                        f"{big.get('name') or 'unnamed'} ({money(big.get('cost'))}{shared}); {fund}")
    else:
        bits.append("no flood mitigation project")
    for key, one, many in (("fme", "flood management evaluation", "flood management evaluations"),
                           ("fms", "flood management strategy", "flood management strategies")):
        n, cost = (c.get(key) or [0, 0.0])[:2]
        bits.append(f"no {one}" if not n else f"{n} {one if n == 1 else many} ({money(cost)})")
    return f"{c['name']}: " + "; ".join(bits)

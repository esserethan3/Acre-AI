"""RRC's county view of production, read at render time from data/oil/counties/ (build_oil_counties.py).

    import oilcounties
    oilcounties.counties_of("O-10-012345")        # the county or counties RRC puts the lease's wells in
    oilcounties.shares("O-10-012345", "oil")      # each county's part of its oil, as RRC estimates it, or None
    oilcounties.entities_in("317")                # every lease and gas well RRC puts in the county, wholly or partly
    oilcounties.county_months("317")              # the county's months, from RRC's own table by county

WHAT IT GUARDS. A lease's total is the lease's, reported whole, and lives in the production store; nothing here changes
it. A split between counties is RRC's estimate "based on allowables and potentials", and every answer that rests on
it says so (`estimate`). An entity in one county has no split, and `shares` gives it the whole. A county's months are
RRC's own aggregation and include those estimates for the leases that cross its line.

WHAT IT IS NOT. A report by county: operators do not file one. Not a tax roll's county, a sale, a price or a revenue.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
from typing import Any

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DIR = os.path.join(ROOT, "data", "oil", "counties")
STREAMS = ("oil", "gas", "cnd", "csg")


def _read(name: str) -> Any:
    p = os.path.join(DIR, name)
    if not os.path.exists(p):
        return {}
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def meta() -> dict:
    p = os.path.join(DIR, "meta.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


@functools.lru_cache(maxsize=1)
def _entities() -> dict:
    return _read("entities.json.gz").get("entities") or {}


@functools.lru_cache(maxsize=1)
def _split() -> dict:
    return _read("split.json.gz").get("entities") or {}


@functools.lru_cache(maxsize=1)
def _months() -> dict:
    return _read("months.json.gz")


@functools.lru_cache(maxsize=1)
def _by_county() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for k, v in _entities().items():
        for c in ([v] if isinstance(v, str) else v):
            out.setdefault(c, []).append(k)
    return out


def reload() -> None:
    for f in (meta, _entities, _split, _months, _by_county):
        f.cache_clear()


def counties_of(key: str) -> list[str]:
    """RRC's county numbers for the entity, the one holding most of its production first; [] for an entity the county
    table does not hold."""
    v = _entities().get(key)
    return [] if v is None else [v] if isinstance(v, str) else list(v)


def split(key: str) -> dict[str, dict[int, dict[str, int]]]:
    """{county: {year: {stream: volume}}} for an entity in more than one county, as RRC's county table has it: an
    estimate, not a report. {} for an entity in one county or none."""
    out: dict[str, dict[int, dict[str, int]]] = {}
    for cty, rec in (_split().get(key) or {}).items():
        years: dict[int, dict[str, int]] = {}
        for s in STREAMS:
            for i, x in enumerate(rec.get(s) or ()):
                if x:
                    years.setdefault(rec["y"] + i, {})[s] = x
        out[cty] = {y: years[y] for y in sorted(years)}
    return out


def shares(key: str, stream: str, since: int | None = None) -> dict[str, Any] | None:
    """Each county's part of the entity's volume of a stream (from the calendar year `since`, or its whole record):
    {"counties": {county: fraction}, "volume": the total they are parts of, "estimate": whether the parts rest on RRC's
    estimate (False for an entity in one county, which has the whole)}. None for an entity the table does not hold,
    or one in several counties with no volume of the stream in those years."""
    ctys = counties_of(key)
    if not ctys:
        return None
    if len(ctys) == 1:
        return {"counties": {ctys[0]: 1.0}, "volume": None, "estimate": False}
    sp = split(key)
    vol = {c: sum(v.get(stream, 0) for y, v in sp.get(c, {}).items() if since is None or y >= since) for c in ctys}
    tot = sum(vol.values())
    if not tot:
        return None
    return {"counties": {c: vol[c] / tot for c in ctys}, "volume": tot, "estimate": True}


def entities_in(county: str) -> list[str]:
    """Every entity RRC puts in the county, wholly or partly, by key."""
    return sorted(_by_county().get(str(county).zfill(3), ()))


def county_months(county: str) -> list[dict]:
    """The county's months from RRC's own table by county, oldest first: {"month", "oil", "gas", "cnd", "csg"}, the
    months after the last with any volume left off. A lease in several counties is in it by RRC's estimate."""
    m = _months()
    rec = (m.get("counties") or {}).get(str(county).zfill(3))
    if not rec:
        return []
    y, mo = int(m["from"][:4]), int(m["from"][5:7])
    out = []
    for i in range(len(rec["oil"])):
        out.append({"month": f"{y:04d}-{mo:02d}", **{s: rec[s][i] for s in STREAMS}})
        y, mo = y + (mo == 12), mo % 12 + 1
    while out and not any(out[-1][s] for s in STREAMS):
        out.pop()
    return out


def county_name(county: str) -> str | None:
    """RRC's name for a county number (a county, or an offshore area it numbers), as the dump's own county list prints
    it."""
    return ((meta().get("counties") or {}).get(str(county).zfill(3)) or {}).get("name")

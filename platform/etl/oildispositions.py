"""RRC's dispositions by reporting entity, read at render time from data/oil/dispositions/
(build_oil_dispositions.py): where each oil lease's and gas well's production went, by RRC's disposition codes.

    import oildispositions
    oildispositions.by_year("O-10-012345")            # {year: {code: volume}}: oil00 by pipeline, csg04 vented or flared ...
    oildispositions.monthly("O-10-012345", "csg04")   # the months of a code kept by month
    oildispositions.flared("O-10-012345")             # gas vented or flared by month, beside the gas produced that month

WHAT IT GUARDS. A code's meaning is RRC's, from its manual for the dump, and comes from the store's meta (`what`), never
from this module. A year or month with no figure is none reported; whether the month's report was filed at all is the
production store's to say, and `flared` carries its state. A later dump's change to a closed year or month is in
revisions.json and applied here, the figure marked revised.

WHAT IT IS NOT. A sale, a price or a revenue. Gas vented or flared is what the operator reported under that code, not a
measurement, and not a finding that any of it was unauthorised.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
from typing import Any

import oilproduction

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DIR = os.path.join(ROOT, "data", "oil", "dispositions")
FLARED = {"O": "csg04", "G": "gas04"}          # an oil lease's casinghead gas, a gas well's gas
PRODUCED = {"csg04": "csg", "gas04": "gas"}


def _read(path: str) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def meta() -> dict:
    p = os.path.join(DIR, "meta.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


@functools.lru_cache(maxsize=24)
def _closed(cc: str) -> dict:
    p = os.path.join(DIR, "closed", f"{cc}.json.gz")
    return _read(p)["entities"] if os.path.exists(p) else {}


@functools.lru_cache(maxsize=1)
def _recent() -> dict:
    p = os.path.join(DIR, "recent.json.gz")
    return _read(p)["entities"] if os.path.exists(p) else {}


@functools.lru_cache(maxsize=1)
def _revised() -> dict[str, dict[tuple, int]]:
    """{entity: {(code, year or 'YYYY-MM'): the volume as the latest refresh found it}} for the closed figures changed."""
    p = os.path.join(DIR, "revisions.json")
    if not os.path.exists(p):
        return {}
    out: dict[str, dict[tuple, int]] = {}
    for r in json.load(open(p, encoding="utf-8")).get("refreshes") or []:
        if r.get("reclosed_through"):
            out = {}                                        # the rewrite took them in
        for k, c, when, _was, now in r.get("changes") or []:
            out.setdefault(k, {})[(c, when)] = now
    return out


def reload() -> None:
    for f in (meta, _closed, _recent, _revised):
        f.cache_clear()


def _next(m: str) -> str:
    y, mo = int(m[:4]), int(m[5:7])
    return f"{y + (mo == 12):04d}-{mo % 12 + 1:02d}"


def _parts(key: str) -> list[dict]:
    v = oilproduction._index().get(key)
    cc = v["cc"] if v else "000"
    return [p for p in (_closed(cc).get(key), _recent().get(key)) if p]


def by_year(key: str) -> dict[int, dict[str, int]]:
    """{year: {code: volume}} for the entity, zeros left out, revisions applied. {} for an entity with no disposition."""
    out: dict[int, dict[str, int]] = {}
    for p in _parts(key):
        for c, arr in p.items():
            if c in ("y", "m"):
                continue
            for i, x in enumerate(arr):
                if x:
                    out.setdefault(p["y"] + i, {})[c] = x
    for (c, when), now in (_revised().get(key) or {}).items():
        if isinstance(when, int):
            if now:
                out.setdefault(when, {})[c] = now
            else:
                out.get(when, {}).pop(c, None)
    return {y: out[y] for y in sorted(out) if out[y]}


def monthly(key: str, code: str) -> list[dict]:
    """[{"month", "volume", "revised" where a later dump changed a closed month}] for a code the store keeps by month,
    the months with a figure only."""
    got: dict[str, dict] = {}
    for p in _parts(key):
        s = (p.get("m") or {}).get(code)
        if not s:
            continue
        m = s["s"]
        for x in s["v"]:
            if x:
                got[m] = {"month": m, "volume": x}
            m = _next(m)
    for (c, when), now in (_revised().get(key) or {}).items():
        if c == code and isinstance(when, str):
            if now:
                got[when] = {"month": when, "volume": now, "revised": True}
            else:
                got.pop(when, None)
    return [got[m] for m in sorted(got)]


def flared(key: str) -> list[dict]:
    """Gas the entity reported vented or flared, month by month: {"month", "mcf", "produced_mcf" (the gas it reported
    producing that month, None where the production store has no filed month), "state" (the production store's)}."""
    code = FLARED.get(key[:1])
    if not code:
        return []
    prod = {r["month"]: r for r in oilproduction.series(key)}
    out = []
    for r in monthly(key, code):
        p = prod.get(r["month"])
        row = {"month": r["month"], "mcf": r["volume"], "produced_mcf": p[PRODUCED[code]] if p else None,
               "state": p["state"] if p else None}
        if r.get("revised"):
            row["revised"] = True
        out.append(row)
    return out


def what(code: str) -> str | None:
    """RRC's words for a code, from the store's meta."""
    return ((meta().get("codes") or {}).get(code) or {}).get("what")

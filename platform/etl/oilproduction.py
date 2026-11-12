"""RRC's monthly production by reporting entity, read at render time from data/oil/production/
(build_oil_production.py).

    import oilproduction
    oilproduction.series("O-08-012345")          # the entity's months: state, the four volumes, the operator number
    oilproduction.entities_of(["32943977"])      # {entity key: its wells} for the entities those wells report on
    oilproduction.alone_on("32943977")           # the entities whose months on file are that well bore's alone
    oilproduction.total(["32943977", ...], 12)   # the last 12 months reported, each entity counted once

WHAT IT GUARDS. An oil lease reports its wells together, so a total over wells counts each entity once, and a well on a
lease of several is never given the lease's figure as its own: `total` says how many entities it summed and how many
wells they hold. A month whose report was not filed is not a zero, so a sum says how many such months it passed over and
never adds them in. The closed history holds RRC's figures as the store first took them; a later dump's correction to a
closed month is in revisions.json and is applied here on read, the month marked revised, so a reader sees RRC's current
figure and can tell it was corrected.

WHAT IT IS NOT. What operators reported to RRC, as RRC holds it: not sales, revenue, an allocation to wells, a reserve or
a forecast. No lease, operator, field or well name is in the store; an operator is its RRC (P-5) number.
"""
from __future__ import annotations

import functools
import gzip
import json
import os
from typing import Any, Iterable

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DIR = os.path.join(ROOT, "data", "oil", "production")
STREAMS = ("oil", "gas", "cnd", "csg")


def _read(path: str) -> Any:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


@functools.lru_cache(maxsize=1)
def meta() -> dict:
    p = os.path.join(DIR, "meta.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


@functools.lru_cache(maxsize=1)
def _index() -> dict:
    p = os.path.join(DIR, "index.json.gz")
    return _read(p)["entities"] if os.path.exists(p) else {}


@functools.lru_cache(maxsize=1)
def _by_api() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for k, v in _index().items():
        for a in v.get("wells") or ():
            out.setdefault(a, []).append(k)
    return out


@functools.lru_cache(maxsize=24)
def _closed(cc: str) -> dict:
    p = os.path.join(DIR, "closed", f"{cc}.json.gz")
    return _read(p)["entities"] if os.path.exists(p) else {}


@functools.lru_cache(maxsize=1)
def _recent() -> dict:
    p = os.path.join(DIR, "recent.json.gz")
    return _read(p)["entities"] if os.path.exists(p) else {}


@functools.lru_cache(maxsize=1)
def _revised() -> dict[str, dict[str, list]]:
    """{entity: {month: [flag, oil, gas, cnd, csg]}} as the latest refresh found them, for the closed months it changed,
    a month the closed history did not hold among them."""
    p = os.path.join(DIR, "revisions.json")
    if not os.path.exists(p):
        return {}
    out: dict[str, dict[str, list]] = {}
    for r in json.load(open(p, encoding="utf-8")).get("refreshes") or []:
        if r.get("reclosed_through"):                                        # the rewrite took them in
            out = {k: kept for k, ms in out.items() if (kept := {m: v for m, v in ms.items() if m > r["reclosed_through"]})}
        for k, m, _was, now in r.get("changes") or []:
            out.setdefault(k, {})[m] = now
    return out


def reload() -> None:
    for f in (meta, _index, _by_api, _closed, _recent, _revised):
        f.cache_clear()


def _next(m: str) -> str:
    y, mo = int(m[:4]), int(m[5:7])
    return f"{y + (mo == 12):04d}-{mo % 12 + 1:02d}"


def _months(rec: dict) -> list[dict]:
    out, m = [], rec["s"]
    ops = rec.get("op") or []
    j, op = 0, None
    for i, fl in enumerate(rec["f"]):
        while j < len(ops) and ops[j][0] <= m:
            op = ops[j][1]
            j += 1
        if fl != "-":
            row: dict[str, Any] = {"month": m, "state": "filed" if fl == "Y" else "not_filed" if fl == "N" else fl,
                                   "operator": op}
            for s in STREAMS:
                v = (rec.get(s) or [None] * len(rec["f"]))[i]
                row[s] = v
            out.append(row)
        m = _next(m)
    return out


def series(key: str) -> list[dict]:
    """Every month of the entity's reporting cycle, oldest first: {"month", "state" (filed or not_filed), "oil", "gas",
    "cnd", "csg" (bbl, mcf, bbl, mcf; None when not filed), "operator" (RRC number), "revised" where a later dump
    corrected a closed month}. [] for an entity the store does not hold."""
    v = _index().get(key)
    if not v:
        return []
    rows: list[dict] = []
    c = _closed(v["cc"]).get(key)
    if c:
        rows += _months(c)
    r = _recent().get(key)
    if r:
        rows += _months(r)
    rev = _revised().get(key)
    if rev:
        have = {row["month"]: row for row in rows}
        for m, now in rev.items():
            row = have.get(m)
            if row is None:                   # a month the closed history did not hold: its operator is not logged
                row = have[m] = {"month": m, "operator": None}
                rows.append(row)
            row["state"] = "filed" if now[0] == "Y" else "not_filed" if now[0] == "N" else "outside"
            for s, x in zip(STREAMS, now[1:]):
                row[s] = x
            row["revised"] = True
        rows.sort(key=lambda r: r["month"])
    return [r for r in rows if r["state"] != "outside"]


def entities_of(apis: Iterable[str]) -> dict[str, list[str]]:
    """{entity key: all of its wells} for the entities the given wells (API numbers, eight digits) report on."""
    out: dict[str, list[str]] = {}
    ix = _index()
    for a in apis:
        for k in _by_api().get(str(a)[-8:], ()):
            out.setdefault(k, list((ix.get(k) or {}).get("wells") or []))
    return out


def entity(key: str) -> dict | None:
    """The entity's record in the index, or None for a key the store does not hold: {"wells": the well bores on file
    for it (API numbers, eight digits), "cc": the county code most of them carry, the lowest on a tie ("000" with no
    well on file), "first" and "last": the first and last months of its reporting cycle, "filed" and "not_filed": how
    many of its months are of each state, and, where every other bore on file was plugged before its first month on
    file with production, "sole_producer" and "first_produced": the one bore left and that month; or, where they were
    plugged by a later month, "sole_from": {"api", "from"}: its months from then are that bore's alone. Neither names a
    bore itself plugged before the entity's last month on file with production}. A copy: changing it changes nothing
    here."""
    v = _index().get(key)
    return None if v is None else {**v, "wells": list(v.get("wells") or [])}


def alone_on(api: str) -> list[str]:
    """The entities whose months on file are the well bore's alone (API number, eight digits): each it is the only bore
    on file for, and each whose index names it as the sole_producer, every other bore on file for it plugged before the
    entity's first month on file with production by their own records (build_oil_production.sole_producer)."""
    ix, a = _index(), str(api)[-8:]
    return [k for k in _by_api().get(a, ()) if (ix.get(k) or {}).get("wells") == [a]
            or (ix.get(k) or {}).get("sole_producer") == a]


def total(apis: Iterable[str], last: int | None = 12) -> dict:
    """The production of the entities the wells report on, each entity once, over each entity's own last `last`
    months reported (None: its whole cycle). Months not filed are counted, never added. {"entities", "wells_on_them",
    "oil", "gas", "cnd", "csg", "months_summed", "months_not_filed", "through"}."""
    ents = entities_of(apis)
    sums = {s: 0 for s in STREAMS}
    summed = not_filed = 0
    through = None
    for k in ents:
        rows = series(k)
        rows = rows[-last:] if last else rows
        for r in rows:
            if r["state"] != "filed":
                not_filed += 1
                continue
            summed += 1
            for s in STREAMS:
                sums[s] += r[s] or 0
            if through is None or r["month"] > through:
                through = r["month"]
    return {"entities": len(ents), "wells_on_them": len({w for ws in ents.values() for w in ws}), **sums,
            "months_summed": summed, "months_not_filed": not_filed, "through": through}


def operators(key: str) -> list[list[str]]:
    """[[month it took over, RRC operator number], ...] for the entity, oldest first."""
    out: list[list[str]] = []
    for r in series(key):
        if r["operator"] and (not out or out[-1][1] != r["operator"]):
            out.append([r["month"], r["operator"]])
    return out

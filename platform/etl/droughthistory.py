"""How much of the Drought Monitor's whole record a county has spent in
drought, read at render time from data/water/drought_history.json.

The drought line says whether the county is dry THIS WEEK. That is the wrong
time-scale for someone deciding whether to hold a tract for twenty years. This
says how often it is dry here and how bad it gets — a weekly map per county
from 2000 to the store's build (1,406 of them on 2026-12-12).

THREE THINGS THIS CLAUSE HAS TO KEEP SAYING, because each is a way a reader
would otherwise take more from it than it holds.

THE RECORD BEGINS IN 2000. Texas water planning is built on the drought of
record, which for most of the state is the 1950s, and no 1950s week is in this
store. A county whose worst week here is 2011 has had its worst drought SINCE
2000 characterised, not its worst drought. Every county in Texas reached D4 at
some point in this record, so "has it ever been in exceptional drought" does
not discriminate between counties at all — the share of weeks does, and that is
what the clause leads with.

A SHARE OF PAST WEEKS IS NOT A PROBABILITY. 34% of weeks at severe drought or
worse is exposure over a fixed past period. It is not the chance of drought
next year and it is not a climate projection.

THE DROUGHT MONITOR IS AN ASSESSMENT, NOT AN INSTRUMENT. It synthesises
precipitation, soil moisture, streamflow, reservoir and impact indicators into
one category for a county-sized area on a date. It is not a reading at a
parcel, and it says nothing about a particular well, right or reservoir.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "drought_history.json")
LEVELS = ("D0", "D1", "D2", "D3", "D4")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


@functools.lru_cache(maxsize=1)
def _by_name() -> dict:
    out = {}
    for fips, r in (_load().get("counties") or {}).items():
        out[_norm(r.get("county"))] = dict(r, fips=fips)
    return out


def reload() -> None:
    _load.cache_clear()
    _by_name.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _norm(c) -> str:
    return re.sub(r"\s+county$", "", str(c or "").strip().lower())


def record(county) -> dict | None:
    return _by_name().get(_norm(county))


def _ymd(d) -> str:
    s = str(d or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) >= 8 else s


def clause(county) -> str:
    """The county's exposure over the whole record, as a clause appended to the
    current-status drought line. '' where the county is not in the store."""
    r = record(county)
    if not r:
        return ""
    m = meta()
    f = r["full"]
    n = f["weeks"]
    if not n:
        return ""
    sh = f["share_at_or_worse"]
    rec_key = next((k for k in r if k.startswith("last_") and k.endswith("_years")), None)
    rec = r.get(rec_key) or {}
    bits = [f"over the whole Drought Monitor record ({_ymd(r['first_map'])} to {_ymd(r['last_map'])}, "
            f"{n:,} weekly maps), at least half this county has been in moderate drought or worse in "
            f"{sh['D1'] * 100:.0f}% of weeks, severe or worse in {sh['D2'] * 100:.0f}%, and extreme or worse "
            f"in {sh['D3'] * 100:.0f}%"]
    ry = m.get("recent_window_years")
    if rec.get("weeks") and ry:
        rs = rec["share_at_or_worse"]
        bits.append(f"in the last {ry} years alone those run {rs['D1'] * 100:.0f}% / {rs['D2'] * 100:.0f}% / "
                    f"{rs['D3'] * 100:.0f}% — two shares side by side, not a trend, and no significance is "
                    f"claimed for the difference")
    run = r.get("longest_run_D2_plus")
    if run and run.get("weeks"):
        bits.append(f"the longest unbroken spell at severe drought or worse ran {run['weeks']} weeks, "
                    f"{_ymd(run['from'])} to {_ymd(run['to'])}")
    if r.get("worst_level"):
        bits.append(f"the deepest category reached was {r['worst_level']} {r['worst_level_name']}, first on "
                    f"{_ymd(r['worst_level_first_reached'])}")
    tail = ("; THE RECORD BEGINS IN 2000, so the 1950s drought of record that Texas water planning is built on "
            "is not in it — and every Texas county has touched D4 in this period, so the share of weeks is the "
            "part that distinguishes one county from another. A share of past weeks is exposure, not the "
            "probability of drought in any future year")
    return "; " + "; ".join(bits) + tail

"""A monitored reservoir's storage history, looked up at render time from
data/water/reservoir_history.json (build_reservoir_history.py, TWDB Water
Data for Texas daily series): the period of record, the record low and
high share full and their dates, the long-term median, and the last ten
years' share of readings below half and a quarter full.

The history is the reservoir's, TWDB's estimate from measured elevation
against the capacity in effect on each date; it is never water available
to a parcel and never a forecast. The clause says so.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "reservoir_history.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "reservoirs": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def history(key) -> dict | None:
    """The compact history for a reservoir key from reservoirs.json, or None."""
    if not key:
        return None
    return (_load().get("reservoirs") or {}).get(str(key))


def _pct(p) -> str:
    return f"{p:g}%"


def clause(key) -> str:
    """'; over 27 years of record (1999-03-05 to 2026-09-15, 9,597 readings)
    its conservation storage ranged from 3.1% full (2014-08-12) to 100%
    (2007-07-01), median 41.2%; in the ten years to 2026-09-15 it read below
    half full on 62% of readings and below a quarter on 18%, lowest 5.2%
    (2022-09-30) (TWDB daily series, read 2026-09-16) — TWDB's estimates
    from measured elevation against the capacity in effect on each date,
    the lake's own record and not a supply figure or a forecast', or ''."""
    h = history(key)
    if not h or not h.get("record_low"):
        return ""
    years = max(1, int(h["last"][:4]) - int(h["first"][:4]))
    lo, hi = h["record_low"], h["record_high"]
    parts = [f"over {years} years of record ({h['first']} to {h['last']}, {h['readings']:,} readings) its conservation storage "
             f"ranged from {_pct(lo['percent_full'])} full ({lo['date']}) to {_pct(hi['percent_full'])} ({hi['date']}), "
             f"median {_pct(h['median_percent_full'])}"]
    rc = h.get("recent")
    if rc and rc.get("readings"):
        n = meta().get("recent_years") or 10
        parts.append(f"in the {n} years to {rc['to']} it read below half full on {rc['share_below_50'] * 100:.0f}% of readings "
                     f"and below a quarter on {rc['share_below_25'] * 100:.0f}%, lowest {_pct(rc['low']['percent_full'])} ({rc['low']['date']})")
    cf, cl = h.get("capacity_first"), h.get("capacity_last")
    survey = ""
    if cf and cl and abs(cf - cl) / cl > 0.005:
        survey = f"; the conservation capacity was restated over the record ({cf:,.0f} to {cl:,.0f} acre-ft), so early and late shares rest on different surveys"
    return ("; " + "; ".join(parts) + f" (TWDB daily series, read {meta().get('retrieved') or 'undated'}){survey} — "
            "TWDB's estimates from measured elevation against the capacity in effect on each date, the lake's own record and not a supply figure or a forecast")

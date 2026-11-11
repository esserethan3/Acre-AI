"""EIA's oil and gas prices by month, read at render time from data/oil/benchmark_prices.json (build_eia_prices.py).

    import oilprices
    oilprices.price("texas_first_purchase", "2026-08")   # dollars per barrel paid at Texas leases, on average, or None
    oilprices.price("wti", "2026-08")                    # dollars per barrel at Cushing in that month, or None
    oilprices.at("2026-08")                              # the three series for the month, each with its unit and title
    oilprices.latest("henry_hub")                        # (month, price): the latest month EIA has published

WHAT IT GUARDS. A month EIA has not published is None, never the nearest month's price carried over; the first
purchase price is published later than the hub prices (on 2026-11-11 it reached August and they October), so the
latest months can have it missing, and say so. A price
always comes with its unit: oil by the barrel, gas by the million Btu, which is not the mcf RRC reports gas in, and
this module converts neither. `at` carries EIA's release date, so a reader can say as of when.

WHAT IT IS NOT. What any lease's oil or gas sold for. The hub prices are spot prices at Cushing in Oklahoma and the
Henry Hub in Louisiana, with no differential, quality adjustment, transport, tax or royalty in them; the first
purchase price is a statewide average over every grade and lease. Production times any of them is a context figure
and never revenue.
"""
from __future__ import annotations

import functools
import json
import os
from typing import Any

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PATH = os.path.join(ROOT, "data", "oil", "benchmark_prices.json")
SERIES = ("texas_first_purchase", "wti", "henry_hub")


@functools.lru_cache(maxsize=1)
def _store() -> dict:
    return json.load(open(PATH, encoding="utf-8")) if os.path.exists(PATH) else {}


def meta() -> dict:
    return _store().get("meta") or {}


def reload() -> None:
    _store.cache_clear()


def series(key: str) -> dict[str, Any]:
    """A series as the store holds it: EIA's title, unit, page, release dates, first and latest month, EIA's words for
    it (`what`), where EIA says its figures come from (`figures_from`), and `months`."""
    return (_store().get("series") or {}).get(key) or {}


def price(key: str, month: str) -> float | None:
    """The series' price in the month (YYYY-MM), in its own unit; None for a month EIA has not published."""
    return (series(key).get("months") or {}).get(month)


def latest(key: str) -> tuple[str, float] | None:
    """(the latest month EIA has published, its price), or None with no store."""
    s = series(key)
    return (s["latest"], s["months"][s["latest"]]) if s.get("months") else None


def at(month: str) -> dict[str, Any]:
    """The three series for a month: {"month", and for each of texas_first_purchase, wti and henry_hub {"price", "unit",
    "title"} or None where EIA has not published the month, "released": EIA's latest release date in the store,
    "acknowledgement": the line EIA asks for, "is_not": the store's own limit}."""
    out: dict[str, Any] = {"month": month, "released": meta().get("published"),
                           "acknowledgement": meta().get("acknowledgement"), "is_not": meta().get("is_not")}
    for key in SERIES:
        s = series(key)
        p = (s.get("months") or {}).get(month)
        out[key] = None if p is None else {"price": p, "unit": s["unit"], "title": s["title"]}
    return out

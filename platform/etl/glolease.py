"""The General Land Office's sealed-bid lease sales of state minerals in the parcel's county — the `state_lease_bids` site
line, at render time.

    data/oil/glo_lease_bids.json (build_glo_lease_bids.py): every tract the GLO's Tabulations of Bids list, with its sale,
    county, acres, bids and high bid, from 2019 to the latest sale its Past Bid Sales page links

The line speaks where a state tract in the parcel's county drew a bid in one of those sales: how many did, the high bid an
acre (the median and the range, over the tracts whose acres the tabulation prints), how many lie under a river, a bay or
a lake, and how many were limited to depths below a well already drilled; then the latest sale with a tract there. A tract
in two counties counts in each.

WHAT IT IS NOT. Preliminary high bids for state-owned minerals: not awards, not a royalty, and not what this parcel's
minerals would lease for. Silent in a county where no state tract drew a bid in those sales, or before the store is built.
"""
from __future__ import annotations

import datetime as _dt
import functools
import json
import os
import statistics

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PATH = os.path.join(ROOT, "data", "oil", "glo_lease_bids.json")
IS_NOT = ("preliminary high bids for state-owned minerals: not awards, not a royalty, and not what this parcel's minerals "
          "would lease for")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    """The store, or {} without it."""
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _usd(x: float) -> str:
    return f"${x:,.0f}"


def _day(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _n(k: int, one: str, many: str) -> str:
    return f"{k} {one if k == 1 else many}"


def clause(county: str | None) -> str | None:
    d = _load()
    sales, tracts = d.get("sales") or [], d.get("tracts") or []
    if not county or not tracts:
        return None
    ts = [t for t in tracts if county in t["counties"]]
    if not ts:
        return None
    per = sorted(t["usd_per_acre"] for t in ts if t.get("usd_per_acre") is not None)
    first, last = sales[0]["date"], sales[-1]["date"]
    head = (f"The General Land Office's sealed-bid lease sales of state minerals, {len(sales)} from "
            f"{_dt.date.fromisoformat(first):%B %Y} to {_day(last)} (its Tabulations of Bids): in {county} County ")
    if len(ts) == 1:
        t = ts[0]
        body = (f"one tract drew a bid, on {_day(t['sale'])}: {t['acres']:,g} acres, the high bid "
                f"{_usd(t['usd_per_acre'])} an acre" if t.get("usd_per_acre") is not None
                else f"one tract drew a bid, on {_day(t['sale'])}, its acres not printed")
        notes = [x for x in ("under a river, a bay or a lake" if t.get("water") else None,
                             "limited to depths below a well already drilled" if t.get("depth_limited") else None) if x]
        if notes:
            body += ", " + " and ".join(notes)
        return f"{head}{body} — {IS_NOT}"
    body = f"{len(ts)} tracts drew bids"
    if per:
        over = f" (over the {len(per)} whose acres the tabulation prints)" if len(per) < len(ts) else ""
        rng = f", from {_usd(per[0])} to {_usd(per[-1])}" if len(per) > 1 else ""
        body += f", the high bid a median {_usd(statistics.median(per))} an acre{over}{rng}"
    else:
        body += ", their acres not printed"
    water = sum(1 for t in ts if t.get("water"))
    depth = sum(1 for t in ts if t.get("depth_limited"))
    if water:
        body += f"; {water} of them under a river, a bay or a lake"
    if depth:
        body += f"; {depth} limited to depths below a well already drilled"
    latest = max(t["sale"] for t in ts)
    lt = [t for t in ts if t["sale"] == latest]
    lp = sorted(t["usd_per_acre"] for t in lt if t.get("usd_per_acre") is not None)
    if len(lt) == 1:
        tail = (f"one tract, the high bid {_usd(lp[0])} an acre" if lp else "one tract, its acres not printed")
    else:
        tail = (f"{len(lt)} tracts, the high bid a median {_usd(statistics.median(lp))} an acre" if lp
                else f"{len(lt)} tracts, their acres not printed")
    return f"{head}{body}; the latest here, on {_day(latest)}: {tail} — {IS_NOT}"

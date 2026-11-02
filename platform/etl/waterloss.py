"""A public water system's TWDB water loss audits, looked up at render
time from data/water/water_loss.json (build_water_loss.py): the latest
audit's year, total system input as an average daily volume, connections
and population served, real losses per connection per day, the share of
input lost, gallons per capita per day and TWDB's data-validity score.

An audit is the utility's own water balance for one year, accepted by
TWDB: not a capacity, not spare capacity, not a will-serve. The clause
says so.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_loss.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "systems": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def audits(pwsid) -> list[dict]:
    """The system's audits, oldest first; [] when none."""
    s = (_load().get("systems") or {}).get(str(pwsid or "").strip().upper())
    return list((s or {}).get("audits") or [])


def latest(pwsid) -> dict | None:
    a = audits(pwsid)
    return a[-1] if a else None


def _mgd(v) -> str:
    return f"{v:,.3g} MGD" if v < 10 else f"{v:,.1f} MGD"


def clause(pwsid) -> str:
    """'; TWDB water loss audit for 2024: total system input 316.2 MGD on
    average (115,718 million gallons over 366 days, 86.5% surface water),
    1,052,949 retail connections and 2,230,617 people served, 7,221 miles
    of main; water losses 19.7% of input, real losses 59.2 gallons per
    connection per day, 142 gallons per capita per day input; TWDB
    data-validity score 77 of 100 (10 audits filed 2015–2024; TWDB water
    loss audit data, read 2026-09-16) — the utility's own water balance
    for that year, not a capacity, not spare capacity and not a
    will-serve', or '' when no audit is held."""
    a = latest(pwsid)
    if not a:
        return ""
    m = meta()
    bits = []
    si, sid = a.get("system_input_mg"), a.get("system_input_mgd")
    if sid is not None:
        src = ""
        sw, gw = a.get("surface_water_pct"), a.get("groundwater_pct")
        if sw is not None and gw is not None and (sw or gw):
            src = f", {sw:g}% surface water" if sw >= gw else f", {gw:g}% groundwater"
        bits.append(f"total system input {_mgd(sid)} on average ({si:,.0f} million gallons over {a.get('period_days')} days{src})")
    served = []
    if a.get("retail_connections"):
        served.append(f"{a['retail_connections']:,} retail connections")
    if a.get("retail_population"):
        served.append(f"{a['retail_population']:,} people served")
    if a.get("main_miles"):
        served.append(f"{a['main_miles']:,.0f} miles of main")
    if served:
        bits.append(", ".join(served))
    if a.get("wholesale_sales_mg"):
        bits.append(f"{a['wholesale_sales_mg']:,.0f} million gallons sold wholesale")
    loss = []
    if a.get("water_losses_mg") is not None and si:
        loss.append(f"water losses {a['water_losses_mg'] / si * 100:.1f}% of input")
    if a.get("real_loss_gal_per_conn_day") is not None:
        loss.append(f"real losses {a['real_loss_gal_per_conn_day']:g} gallons per connection per day")
    if a.get("gpcd_input") is not None:
        loss.append(f"{a['gpcd_input']:g} gallons per capita per day input")
    if loss:
        bits.append(", ".join(loss))
    if a.get("assessment_score") is not None:
        bits.append(f"TWDB data-validity score {a['assessment_score']:g} of 100")
    n = len(audits(pwsid))
    yrs = [x["year"] for x in audits(pwsid)]
    filed = f"{n} audit{'s' if n != 1 else ''} filed {yrs[0]}–{yrs[-1]}" if n > 1 else "one audit filed"
    return (f"; TWDB water loss audit for {a['year']}: " + "; ".join(bits) + f" ({filed}; TWDB water loss audit data, read {m.get('retrieved') or 'undated'}) — "
            "the utility's own water balance for that year, not a capacity, not spare capacity and not a will-serve")

"""Daily injection near a tract — the `daily_injection` site line: the disposal wells that report daily volume and
pressure to the Railroad Commission through TexNet, read at render time.

    wells    data/water/texnet_injection.json.gz (build_texnet_injection.py): every well in TexNet's reporting tool, with its
             last twelve full months summarized on TexNet's server — how many within 5 mi, how many reported in the
             window and with a volume, the barrels in all; then the nearest: its days reported and with a volume, the
             barrels, the median and largest daily volume, the median and largest daily maximum pressure, how that median
             moved from the first half of the window to the second, and its last day reported

WHERE A WELL IS. Only a well whose point lies inside, or within a mile of, the county TexNet gives it is measured from.

WHAT A REPORT IS NOT. What the operator reported injecting on those days — TexNet "is unable to verify the accuracy" of
it: not a capacity, not a permit and not a finding about the parcel's groundwater. Since RRC's notice of December 19,
2023 the reporters are new and amended Permian disposal permits and existing Permian wells permitted at 5,000 bbl/day or
more, so a well that does not report here is not a well that does not inject. Nothing is stamped and nothing feeds a
score.
"""
from __future__ import annotations

import datetime as _dt
import functools
from decimal import ROUND_HALF_UP, Decimal
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pointgrid import MILE_M, grid, within                                 # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "texnet_injection.json.gz")
RADIUS_M = 5 * MILE_M
CONFLICT_MI = 1.0
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, every well as a dict, the measurable wells, their grid); ({}, [], [], {}) without the store."""
    if not os.path.exists(PATH):
        return {}, [], [], {}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh) or {}
    m = d.get("meta") or {}
    fields = m.get("fields") or []
    rows = [dict(zip(fields, w)) for w in d.get("wells") or []]
    placed = [w for w in rows if w.get("lat") is not None and w.get("lon") is not None
              and w.get("off_county_mi") is not None and w["off_county_mi"] <= CONFLICT_MI]
    return m, rows, placed, grid(placed)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def nearby(lat, lon) -> dict | None:
    """The measurable TexNet wells within 5 mi: how many, how many reported and injected in the window, the barrels, and
    the nearest one; None without the store."""
    m, _rows, placed, g = _load()
    if not m:
        return None
    hits = within(placed, g, lat, lon, RADIUS_M)
    ws = [placed[i] for i, _d in hits]
    return {"n": len(ws), "reported": sum(1 for w in ws if w.get("days")),
            "injected": sum(1 for w in ws if w.get("days_with_volume")),
            "bbl": sum(w.get("bbl") or 0 for w in ws),
            "nearest": ({**placed[hits[0][0]], "m": hits[0][1]} if hits else None)}


def _n(v) -> str:
    """A whole number, halves rounded up (a median of 24,624.5 bbl reads 24,625)."""
    return f"{int(Decimal(str(v)).quantize(Decimal(1), rounding=ROUND_HALF_UP)):,}"


def _dist(m) -> str:
    mi = m / MILE_M
    return f"{mi:.1f} mi away" if mi >= 0.1 else "under 0.1 mi away"


def _month(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]} {d.year}"


def _api(a) -> str:
    a = str(a or "")
    return f"42-{a[2:5]}-{a[5:10]}" if len(a) == 10 else a


def _halves(m: dict) -> tuple[str, str] | None:
    """The window's two halves as month spans: ("October 2025 to March 2026", "April to September 2026")."""
    try:
        a, mid, b = (_dt.date.fromisoformat(x) for x in (m["window"][0], m["half_split"], m["window"][1]))
    except (KeyError, TypeError, ValueError):
        return None
    last1 = mid - _dt.timedelta(days=1)

    def span(x, y):
        return (f"{MONTHS[x.month - 1]} to {MONTHS[y.month - 1]} {y.year}" if x.year == y.year
                else f"{_month(x.isoformat())} to {_month(y.isoformat())}")
    return span(a, last1), span(mid, b)


def clause(lat, lon) -> str | None:
    m = meta()
    if not m or lat is None or lon is None:
        return None
    s = nearby(lat, lon)
    if not (s and s["n"]):
        return None
    win = f"{_month(m['window'][0])} to {_month(m['window'][1])}"
    bits = [f"{s['n']:,} disposal well{'s' if s['n'] != 1 else ''} within 5 mi of the centroid report{'s' if s['n'] == 1 else ''} "
            "daily volume and pressure to the Railroad Commission through TexNet"
            + (f"; for {win}, {s['reported']:,} reported, {s['injected']:,} with a volume, {_n(s['bbl'])} bbl in all"
               if s["reported"] else f"; none reported for {win}")]
    w = s["nearest"]
    nb = f"the nearest, UIC {w['uic']}" + (f" (API {_api(w['api10'])})" if w.get("api10") else "") + f", {_dist(w['m'])}"
    if not w.get("days"):
        nb += f", reported nothing for {win}" + (f" (its last report {w['last_day']})" if w.get("last_day") else "")
    else:
        nb += f", reported {w['days']:,} day{'s' if w['days'] != 1 else ''}"
        if w.get("window_last_day") and w["window_last_day"] < m["window"][1]:
            nb += f" to {w['window_last_day']}"
        if not w.get("days_with_volume"):
            nb += ", every one a zero volume"
        else:
            nb += (f", {w['days_with_volume']:,} with a volume: {_n(w['bbl'])} bbl in all, a median {_n(w['bbl_median'])} bbl a day "
                   f"on those days and at most {_n(w['bbl_max'])}")
        if w.get("psi_median") is not None:
            nb += (f"; its daily maximum pressure {_n(w['psi_median'])} psig at the median and {_n(w['psi_max'])} at most"
                   if _n(w["psi_max"]) != _n(w["psi_median"]) else f"; its daily maximum pressure {_n(w['psi_max'])} psig on every day it gave one")
            h, p1, p2 = _halves(m), w.get("psi_median_first_half"), w.get("psi_median_last_half")
            if h and p1 is not None and p2 is not None and _n(p1) != _n(p2):
                nb += f", its median moving from {_n(p1)} psig ({h[0]}) to {_n(p2)} ({h[1]})"
    bits.append(nb)
    return ("daily injection (TexNet): " + "; ".join(bits)
            + f" (TexNet Injection Volume Reporting Tool, summarized on TexNet's server, read {m.get('retrieved') or 'undated'})"
            " — what the operators reported, which TexNet does not verify: not a capacity or a permit; only the wells RRC's "
            "December 2023 notice brings in report here, so a well missing from TexNet is not a well that does not inject; and "
            "nearness is not a finding about the parcel's groundwater")

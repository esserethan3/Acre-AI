"""The Railroad Commission's injection-well permits and Form H-10 reports near a tract, read at render time from
data/water/uic_wells.json.gz (build_uic.py) — the clause the disposal-wells line closes with.

The Commission's map (disposal.py) gives each injection and disposal well an API number and a point and nothing
else. Its UIC records give the rest: what kind of injection the permit allows, whether it is active, the permitted
maximum daily volume and pressure, the permitted interval, and what the well reported injecting month by month.
For the disposal wells within 5 mi — types 1 (W-14, into a nonproductive zone) and 2 (H-1, into a productive zone) —
this says how many there are and how many are active and reporting, what they reported in all over the store's
twelve-month window, and, for the nearest active one, its permit beside its reports. Where any of them has filed a
bottom-hole pressure or step-rate test (data/water/uic_tests.json, build_uic_tests.py), the latest of each well's
measured gradients are given as a range with the years they were measured — pressures at those wells on those dates.

WHAT IT IS NOT. Permitted is not injected. A reported volume set against a permitted one is a ratio of a report to a
permit, never spare capacity: what a formation will still take depends on its pressure, the operator and the
Commission. A month reported as zero is a zero; a month not reported is not counted. Nothing is stamped.
"""
from __future__ import annotations

import datetime as _dt
import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
from pointgrid import MILE_M, Points, grid, rows_within                    # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "uic_wells.json.gz")
TESTS = os.path.join(ROOT, "data", "water", "uic_tests.json")
FRESH_PSI_FT = 0.433                    # the pressure gradient of a column of fresh water, for scale
RADIUS_M = 5 * MILE_M
DISPOSAL = (1, 2)
KEYS = ("uic", "api", "type", "active", "w14", "h1", "plugged", "canceled", "permit_bbl_day", "permit_psi", "top_ft",
        "bottom_ft", "lat", "lon", "commercial", "months", "bbl", "psi", "latest")
DAYS_PER_MONTH = 365.25 / 12          # the average month, for a well that reported only some of the window's months


@functools.lru_cache(maxsize=1)
def _rows():
    """(meta, every UIC record as a dict, located or not); ({}, []) without the store."""
    if not os.path.exists(PATH):
        return {}, []
    d = packedrows.load(PATH, "wells", at=("lat", "lon"), plain=True, fields=KEYS)
    return d.get("meta") or {}, d.get("wells") or []


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, located wells as dicts, grid); ({}, [], {}) without the store."""
    m, rows = _rows()
    if not m and not rows:
        return {}, [], {}
    located = Points.of(rows)
    return m, located, grid(located)


@functools.lru_cache(maxsize=1)
def _numbers():
    """Which record a UIC number is, and which an API number is where exactly one record carries it."""
    _m, rows = _rows()
    by_uic, by_api = {}, {}
    for i, r in enumerate(rows):
        by_uic[r["uic"]] = i
        if r["api"]:
            by_api.setdefault(r["api"], []).append(i)
    return by_uic, {a: at[0] for a, at in by_api.items() if len(at) == 1}


def reload() -> None:
    _rows.cache_clear()
    _load.cache_clear()
    _numbers.cache_clear()


def permit(uic_no=None, api10=None) -> tuple[dict, str] | None:
    """A disposal well's record in the Commission's UIC tables, with how it was found: by its UIC number exactly as given,
    else by its ten-digit API number when exactly one record carries it. Never padded: TexNet gives one well's number a
    digit short, and the zero-padded number is a different well in another county."""
    by_uic, by_api = _numbers()
    if uic_no and uic_no in by_uic:
        return _rows()[1][by_uic[uic_no]], "uic"
    a = str(api10 or "")
    if len(a) == 10 and a[2:] in by_api:
        return _rows()[1][by_api[a[2:]]], "api"
    return None


def meta() -> dict:
    return _load()[0]


def _api(api) -> str:
    s = str(api or "").strip()
    if len(s) == 8 and s.isdigit():
        # RRC writes a permit not yet tied to a drilled well with the county's code and 00000, not an API number
        return "not given" if s[3:] == "00000" else f"42-{s[:3]}-{s[3:]}"
    return s or "not given"


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def _month(ym) -> str:
    try:
        return _dt.date(int(ym[:4]), int(ym[5:7]), 1).strftime("%B %Y")
    except (TypeError, ValueError):
        return str(ym)


def _days(months: int) -> float:
    """The days a well's reported months stand for: the window's own days when it reported a month for each month of the
    window (400,283 bbl over August 2024 to July 2025 is 1,097 a day over its 365 days, not 1,096 over twelve average
    months), else the average month's for each."""
    w = meta().get("h10_window") or {}
    try:
        a, b = (_dt.date.fromisoformat(f"{w[k]}-01") for k in ("first", "last"))
    except (KeyError, TypeError, ValueError):
        return months * DAYS_PER_MONTH
    if months != (b.year - a.year) * 12 + b.month - a.month + 1:
        return months * DAYS_PER_MONTH
    return ((b.replace(day=28) + _dt.timedelta(days=4)).replace(day=1) - a).days


def window_text() -> str:
    w = meta().get("h10_window") or {}
    return f"{_month(w.get('first'))} to {_month(w.get('last'))}" if w.get("first") else "the store's window"


def nearby(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    m, rows, g = _load()
    if not rows:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    near = rows_within(rows, g, lat, lon, radius_m)
    disp = [(w, d) for w, d in near if w["type"] in DISPOSAL]
    live = [(w, d) for w, d in disp if w["active"] and not w["plugged"]]
    rep = [(w, d) for w, d in disp if w["months"]]
    return {"n": len(disp), "w14": sum(1 for w, _d in disp if w["type"] == 1), "h1": sum(1 for w, _d in disp if w["type"] == 2),
            "active": len(live), "reporting": len(rep), "bbl": sum(w["bbl"] or 0 for w, _d in rep),
            "commercial": sum(1 for w, _d in disp if w["commercial"]), "other": len(near) - len(disp),
            "nearest": live[0] if live else (disp[0] if disp else None), "searched_m": radius_m}


def describe(w: dict, m: float) -> str:
    """The nearest disposal well's permit beside its reports."""
    kind = "a W-14 disposal well (into a nonproductive zone)" if w["type"] == 1 else "an H-1 disposal well (into a productive zone)"
    s = f"UIC {w['uic']} (API {_api(w['api'])}) {_dist(m)} away, {kind}"
    if not w["active"] or w["plugged"]:
        s += ", its permit not active" + (f" (plugging report {w['plugged']})" if w["plugged"] else "")
    permit = []
    if w["permit_bbl_day"]:
        permit.append(f"{w['permit_bbl_day']:,.0f} bbl/day")
    if w["permit_psi"]:
        permit.append(f"up to {w['permit_psi']:,.0f} psi")
    if w["top_ft"] and w["bottom_ft"]:
        permit.append(f"into {w['top_ft']:,.0f}–{w['bottom_ft']:,.0f} ft")
    if permit:
        s += ", permitted " + " at ".join(permit[:2]) + (" " + permit[2] if len(permit) > 2 else "")
    months = f"{w['months']} month{'s' if w['months'] != 1 else ''}"
    if w["months"] and not w["bbl"]:
        s += f"; it reported zero barrels in each of the {months} it filed for {window_text()} — reported zeros, not missing months"
    elif w["months"]:
        avg = w["bbl"] / _days(w["months"])
        s += (f"; it reported {w['bbl']:,.0f} bbl in the {months} it filed for {window_text()}, an average {avg:,.0f} bbl a day "
              "over those months")
        if w["permit_bbl_day"]:
            s += (f" ({avg / w['permit_bbl_day']:.0%} of its permitted daily volume — a reported figure against a permit figure, "
                  "not spare capacity)")
        if w["psi"]:
            s += f", at up to {w['psi']:,.0f} psi"
    else:
        s += f"; no H-10 month reported for {window_text()}" + (f" (latest report {_month(w['latest'])})" if w.get("latest") else "")
    if w["commercial"]:
        s += "; a commercial disposal well on its H-10 reports"
    return s


@functools.lru_cache(maxsize=1)
def _tests() -> dict:
    if not os.path.exists(TESTS):
        return {}
    with open(TESTS, encoding="utf-8") as fh:
        return (json.load(fh) or {}).get("wells") or {}


def tests_near(lat, lon, radius_m: float = RADIUS_M) -> dict | None:
    """The pressure tests the disposal wells within the radius have filed, each well's latest:
    {bhp_wells, bhp: [(gradient psi/ft, date)], srt_wells, srt: [(fracture gradient psi/ft, date)]}; None without either store."""
    m, rows, g = _load()
    tests = _tests()
    if not rows or not tests:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    bhp, srt = [], []
    for w, _d in rows_within(rows, g, lat, lon, radius_m):
        t = tests.get(w["uic"]) if w["type"] in DISPOSAL else None
        if not t:
            continue
        b = [x for x in t.get("bhp") or [] if x[3]]
        if b:
            bhp.append((b[-1][3], b[-1][0]))
        sr = [x for x in t.get("srt") or [] if x[7]]
        if sr:
            srt.append((sr[-1][7], sr[-1][0]))
    return {"bhp_wells": len(bhp), "bhp": bhp, "srt_wells": len(srt), "srt": srt}


def _span(vals) -> str:
    lo, hi = min(vals), max(vals)
    return f"{lo:.2f} psi/ft" if round(lo, 2) == round(hi, 2) else f"{lo:.2f}–{hi:.2f} psi/ft"


def _years(dates) -> str:
    ys = sorted({d[:4] for d in dates if d})
    return "" if not ys else (f"measured {ys[0]}" if ys[0] == ys[-1] else f"measured {ys[0]}–{ys[-1]}")


def tests_text(t: dict | None) -> str:
    """'3 have filed a bottom-hole pressure test, the latest of each at ... ; 1 has filed a step-rate test, ...' or ''."""
    if not t or not (t["bhp_wells"] or t["srt_wells"]):
        return ""
    bits = []
    for key, test, what in (("bhp", "a bottom-hole pressure test", "pressure gradient"),
                            ("srt", "a step-rate test", "fracture gradient")):
        n = t[f"{key}_wells"]
        if not n:
            continue
        g = [x[0] for x in t[key]]
        yrs = _years([x[1] for x in t[key]])
        latest = f"its latest {what} {_span(g)}" if n == 1 else f"the latest {what} of each {_span(g)}"
        bits.append(f"{n:,} {'has' if n == 1 else 'have'} filed {test}, {latest}" + (f" ({yrs})" if yrs else "")
                    + (f", against {FRESH_PSI_FT} psi/ft for a column of fresh water" if key == "bhp" else ""))
    return "; ".join(bits)


def clause(lat, lon) -> str:
    """'; the Commission's UIC records ...' for the disposal-wells line, or '' without the store or a usable point."""
    s = nearby(lat, lon)
    if not s:
        return ""
    if not s["n"]:
        if s["other"]:
            return (f"; the Commission's UIC records within 5 mi are {s['other']:,} injection well{'s' if s['other'] != 1 else ''} for "
                    "recovery, storage or other purposes, none permitted for disposal")
        return ""
    kinds = ", ".join(x for x in (f"{s['w14']:,} W-14 into a nonproductive zone" if s["w14"] else "",
                                  f"{s['h1']:,} H-1 into a productive zone" if s["h1"] else "") if x)
    # The commercial count is the disposal wells' own (any H-10 a well has filed marks it), so it stands with the wells and
    # not with the window's reporters: four of Reagan's 31 are marked, two of the fourteen that reported in the window.
    b = (f"; the Commission's UIC records hold {s['n']:,} disposal well{'s' if s['n'] != 1 else ''} within 5 mi ({kinds}), "
         f"{s['active']:,} with an active permit"
         + (f", {s['commercial']:,} marked commercial on at least one H-10 report" if s["commercial"] else "")
         + f"; {s['reporting']:,} reported on Form H-10 for {window_text()}, {s['bbl']:,.0f} bbl in all")
    w, m = s["nearest"]
    b += f"; the nearest{' active' if w['active'] and not w['plugged'] else ''} is {describe(w, m)}"
    tt = tests_text(tests_near(lat, lon))
    if tt:
        b += f"; of these disposal wells, {tt} — pressures measured at those wells on those dates"
    meta_ = meta()
    return b + (f" (RRC-UIC well location and H-10 monitoring, Texas Open Data Portal, read {meta_.get('retrieved') or 'undated'}) — "
                "permitted is not injected, and a month not reported is not a zero")

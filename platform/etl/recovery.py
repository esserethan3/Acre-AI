"""The wells the Railroad Commission's UIC records permit to inject for secondary or tertiary recovery near a tract,
read at render time from data/water/uic_wells.json.gz through uic.py's own load (build_uic.py) — the enhanced
recovery line.

A waterflood, or the water of a CO2 or other flood, is injected into the formation a field produces from to recover
more oil: type 3 in the Commission's UIC codes, secondary or tertiary recovery. The flood wells' Form H-10 reports are
in the same store as the disposal wells' (the liquid barrels only: the store keeps no gas volume). Within 5 and 10 mi
this says how many there are, how many have an active permit, how many reported in the store's twelve-month window and
the barrels they reported, a day's average over the window, the median permitted top of the intervals of those that
reported a volume, the disposal wells' barrels over the same months and rings (the disposal-wells line's own count),
and the nearest active well's permit beside its reports: where a field's water goes besides disposal.

WHAT IT IS NOT. Liquid barrels as operators reported them. A waterflood's liquid is water, its reservoir's own produced
water returned or water brought in, fresh, brackish or produced elsewhere, and the H-10 does not say which. Permitted
is not injected, and a month not reported is not a zero. Nothing is stamped.
"""
from __future__ import annotations

import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uic                                                                 # noqa: E402
from pointgrid import MILE_M, within                                       # noqa: E402

RECOVERY = 3                            # UIC-TYPE-INJ 3, secondary or tertiary recovery
RINGS_MI = (5, 10)


def reload() -> None:
    uic.reload()


def window_days() -> float | None:
    """The days of the store's H-10 window, its first month's first day to its last month's last; None where the store
    does not say (August 2024 to July 2025 is 365 days)."""
    w = uic.meta().get("h10_window") or {}
    try:
        a, b = (_dt.date.fromisoformat(f"{w[k]}-01") for k in ("first", "last"))
    except (KeyError, TypeError, ValueError):
        return None
    return float(((b.replace(day=28) + _dt.timedelta(days=4)).replace(day=1) - a).days)


def _median(vals: list) -> float | None:
    s = sorted(vals)
    if not s:
        return None
    k = len(s) // 2
    return float(s[k]) if len(s) % 2 else (s[k - 1] + s[k]) / 2.0


def near(lat, lon) -> dict | None:
    """The wells permitted to inject for secondary or tertiary recovery within 5 and 10 mi:
    {"rings": {5: ring, 10: ring}, "nearest": (well, metres), "disposal_bbl": {5: bbl, 10: bbl}}. A ring is
    {"n", "active", "reporting", "bbl", "zero", "top_ft"}: how many, how many with an active permit and no plugging
    report, how many reported on Form H-10 in the store's window, the liquid barrels those reported, how many of them
    reported only zeros, and the median permitted top of the intervals of those that reported a volume. The nearest is
    the nearest with an active permit, else the nearest. The disposal wells' barrels are those the disposal-wells line
    counts, over the same months and rings. None without the store or a usable point, or where none lies within 10 mi."""
    _m, rows, g = uic._load()
    if not rows:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    close = [(rows[i], d) for i, d in within(rows, g, lat, lon, RINGS_MI[-1] * MILE_M)]
    rec = [(w, d) for w, d in close if w["type"] == RECOVERY]
    if not rec:
        return None
    rings: dict = {}
    disp: dict = {}
    for r in RINGS_MI:
        inn = [w for w, d in rec if d < r * MILE_M]
        rep = [w for w in inn if w["months"]]
        rings[r] = {"n": len(inn), "active": sum(1 for w in inn if w["active"] and not w["plugged"]),
                    "reporting": len(rep), "bbl": sum(w["bbl"] or 0 for w in rep),
                    "zero": sum(1 for w in rep if not w["bbl"]),
                    "top_ft": _median([w["top_ft"] for w in rep if w["top_ft"] and w["bbl"]])}
        disp[r] = sum(w["bbl"] or 0 for w, d in close if w["type"] in uic.DISPOSAL and w["months"] and d < r * MILE_M)
    live = [(w, d) for w, d in rec if w["active"] and not w["plugged"]]
    return {"rings": rings, "nearest": live[0] if live else rec[0], "disposal_bbl": disp}


def describe(w: dict, m: float) -> str:
    """The nearest recovery well's permit beside its reports, as uic.describe gives a disposal well's."""
    s = f"UIC {w['uic']} (API {uic._api(w['api'])}) {uic._dist(m)} away"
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
        s += f"; it reported zero barrels in each of the {months} it filed for {uic.window_text()} — reported zeros, not missing months"
    elif w["months"]:
        avg = w["bbl"] / uic._days(w["months"])
        s += (f"; it reported {w['bbl']:,.0f} bbl in the {months} it filed for {uic.window_text()}, an average {avg:,.0f} "
              "bbl a day over those months")
        if w["permit_bbl_day"]:
            s += (f" ({avg / w['permit_bbl_day']:.0%} of its permitted daily volume — a reported figure against a permit "
                  "figure, not spare capacity)")
        if w["psi"]:
            s += f", at up to {w['psi']:,.0f} psi"
    else:
        s += (f"; no H-10 month reported for {uic.window_text()}"
              + (f" (latest report {uic._month(w['latest'])})" if w.get("latest") else ""))
    return s


def _per_day(bbl: float, days: float | None, first: bool) -> str:
    if not (days and bbl):
        return ""
    return f", {bbl / days:,.0f} a day over the window's {days:,.0f} days" if first else f", {bbl / days:,.0f} a day"


def _active(n: int) -> str:
    return f"{n:,} with an active permit" if n else "none with an active permit"


def clause(lat, lon) -> str | None:
    """The enhanced recovery line: the wells permitted to inject for secondary or tertiary recovery within 5 and 10 mi,
    what they reported on Form H-10 over the store's window, the disposal wells' barrels over the same months for scale,
    and the nearest active one's permit beside its reports. None where none lies within 10 mi, or without the store."""
    s = near(lat, lon)
    if not s:
        return None
    a, b = s["rings"][RINGS_MI[0]], s["rings"][RINGS_MI[1]]
    days = window_days()
    what = "wells permitted to inject for secondary or tertiary recovery"
    if a["n"]:
        held = (f"{a['n']:,} {what if a['n'] != 1 else 'well permitted to inject for secondary or tertiary recovery'} "
                f"within 5 mi of the centroid, {_active(a['active'])}, and {b['n']:,} within 10 mi, {_active(b['active'])}")
    else:
        held = (f"no well permitted to inject for secondary or tertiary recovery within 5 mi of the centroid and "
                f"{b['n']:,} within 10 mi, {_active(b['active'])}")

    def reported(x: dict, ring: int, first: bool) -> str:
        if not x["n"]:
            return ""
        if not x["reporting"]:
            return f"none of those within {ring} mi reported"
        zeros = (f" ({x['zero']:,} of the {x['reporting']:,} reported only zeros)" if x["zero"] and x["zero"] < x["reporting"]
                 else (" (each of them only zeros)" if x["zero"] else ""))
        if first:
            top = (f", into permitted intervals with a median top of {x['top_ft']:,.0f} ft" if x["top_ft"] else "")
            return (f"{x['reporting']:,} of those within {ring} mi reported {x['bbl']:,.0f} bbl of liquid in all"
                    f"{_per_day(x['bbl'], days, True)}{top}{zeros}")
        return (f"{x['reporting']:,} of those within {ring} mi reported {x['bbl']:,.0f} bbl"
                f"{_per_day(x['bbl'], days, False)}{zeros}")

    if not b["reporting"]:
        body = f"; none of them reported on Form H-10 for {uic.window_text()}"
    else:
        parts = [p for p in (reported(a, 5, True), reported(b, 10, not a["reporting"])) if p]
        body = f"; on Form H-10 for {uic.window_text()}, " + "; ".join(parts)
    d5, d10 = s["disposal_bbl"][RINGS_MI[0]], s["disposal_bbl"][RINGS_MI[1]]
    body += (f"; over the same months the disposal wells within 5 mi reported {d5:,.0f} bbl and those within 10 mi "
             f"{d10:,.0f}")
    w, m = s["nearest"]
    body += f"; the nearest{' active' if w['active'] and not w['plugged'] else ''} is {describe(w, m)}"
    return (f"enhanced recovery injection: the Commission's UIC records hold {held}{body} (RRC-UIC well location and H-10 "
            f"monitoring, Texas Open Data Portal, read {uic.meta().get('retrieved') or 'undated'}) — what operators reported "
            "injecting into the formations they produce from to recover more oil, in liquid barrels (the store keeps no "
            "gas volume, so a CO2 flood's gas is not counted): a waterflood's liquid is water, its reservoir's own "
            "produced water returned or water brought in, fresh, brackish or produced elsewhere, and the H-10 does not "
            "say which; permitted is not injected, a month not reported is not a zero, and nearness is not a finding "
            "about the parcel's groundwater")

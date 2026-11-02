"""Daily injection near a tract — the `daily_injection` site line: the disposal wells that report daily volume and
pressure to the Railroad Commission through TexNet, read at render time.

    wells    data/water/texnet_injection.json.gz (build_texnet_injection.py): every well in TexNet's reporting tool, with its
             last twelve full months summarized on TexNet's server — how many within 5 mi, how many reported in the
             window and with a volume, the barrels in all; then the nearest: its days reported and with a volume, the
             barrels, the median and largest daily volume, the median and largest daily maximum pressure, how that median
             moved from the first half of the window to the second, and its last day reported
    permit   the nearest well's UIC permit in the Railroad Commission's records, joined at build time (uic.permit over
             data/water/uic_wells.json.gz): the median and largest daily volume against the daily volume it allows, the
             median and largest daily maximum pressure against the surface pressure it allows, and where the largest went
             above a limit, the days that did, counted on TexNet's server

WHERE A WELL IS. Only a well whose point lies inside, or within a mile of, the county TexNet gives it is measured from.

AGAINST THE PERMIT. At build time TexNet's wells join the Commission's UIC records by UIC number as TexNet gives it,
else by API number (read 2026-10-30: 1,096 of the 1,097 by number, every one agreeing on its API; the last one by API,
its number a digit short in TexNet). A ratio is a reported figure set against a permitted limit, never spare capacity.

POSSIBLE CAPPED VALUES. A day reported at 32,767, 32,768 or 65,535 bbl, at the edge of a 16-bit field's range, may be a capped or
overflowed entry rather than a day's injection (one Yoakum County well's only day over its permit is exactly 32,768 bbl).
The build counts such days apart; the line names them, leaves them out of the largest day and never counts them as days
over the permit.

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
    k = len((m.get("after_window") or {}).get("months") or [])
    return {"so_far": [sum((w.get("so_far_bbl") or [0.0] * k)[j] or 0.0 for w in ws) for j in range(k)],
            "n": len(ws), "reported": sum(1 for w in ws if w.get("days")),
            "injected": sum(1 for w in ws if w.get("days_with_volume")),
            "bbl": sum(w.get("bbl") or 0 for w in ws),
            "nearest": ({**placed[hits[0][0]], "m": hits[0][1]} if hits else None)}


def _n(v) -> str:
    """A whole number, halves rounded up (a median of 24,624.5 bbl reads 24,625)."""
    return f"{int(Decimal(str(v)).quantize(Decimal(1), rounding=ROUND_HALF_UP)):,}"


def _share_pct(x) -> str:
    """A share as the reader gives it (platform/qa/daily_injection_check.py): whole percent, halves up, and one decimal
    where a whole 100% would overstate it."""
    v = int(Decimal(str(x * 100)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return f"{x * 100:.1f}%" if v == 100 and abs(x - 1) > 1e-9 else f"{v}%"


def so_far_clause(m: dict, sums: list) -> str:
    """The months after the window, as TexNet holds them so far (round 9, step 81): each month, the barrels the wells
    within 5 mi have reported for it, and the share of TexNet's wells in. '' when the store holds none."""
    by = (m.get("after_window") or {}).get("by_month") or []
    if not by or len(sums) != len(by):
        return ""
    parts = [f"{_month(x['month'] + '-01')} {_n(v)} bbl ({_share_pct(x['share'])} of TexNet's wells in)" for x, v in zip(by, sums)
             if x.get("share") is not None]
    return ("; for the months since, reported so far, not complete and in no total: " + ", ".join(parts)) if parts else ""


def _dist(m) -> str:
    mi = m / MILE_M
    return f"{mi:.1f} mi away" if mi >= 0.1 else "under 0.1 mi away"


def _month(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{MONTHS[d.month - 1]} {d.year}"


_WORDS = {6: "six", 12: "twelve", 24: "twenty-four"}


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


def _pct(x, of) -> str:
    """x as a share of a permitted limit, whole percent with halves up; a tenth more where the whole percent would read
    as exactly the limit or nothing without being either (29,948 of 30,000 bbl is 99.8%, not 100%)."""
    p = Decimal(str(x)) * 100 / Decimal(str(of))
    if p == 100:
        return "100%"
    if 0 < p < Decimal("0.05"):
        return "under 0.1%"
    q = p.quantize(Decimal(1), rounding=ROUND_HALF_UP)
    if q in (0, 100):
        return f"{p.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}%"
    return f"{int(q):,}%"


def _capped(w: dict) -> str:
    """' (leaving out 1 day at 32,767, 32,768 or 65,535 bbl, …)' for a well with days at a possible capped value, else ''."""
    n = w.get("days_at_capped_values") or 0
    if not n:
        return ""
    seen = [f"{int(v):,}" for v, _d in (w.get("capped_values_seen") or [])] or ["32,767", "32,768", "65,535"]
    at = seen[0] if len(seen) == 1 else ", ".join(seen[:-1]) + " or " + seen[-1]
    return (f" (leaving out {n:,} day{'s' if n != 1 else ''} reported at {at} bbl, at the edge of a 16-bit field's range: "
            f"{'a possible capped entry, counted apart and never as a day' if n == 1 else 'possible capped entries, counted apart and never as days'} "
            "over the permit)")


def _largest(w: dict):
    """The largest daily volume to state: the largest leaving out the days at a possible capped value, where there are any."""
    return w.get("bbl_max_uncapped") if w.get("days_at_capped_values") else w.get("bbl_max")


def _over(n, of) -> str:
    """', the only day of 295 above it' / ', on 40 of 295 days above it' / ''."""
    if not n:
        return ""
    return f", the only day of {of:,} above it" if n == 1 else f", on {n:,} of {of:,} days above it"


def against_permit(w: dict) -> str | None:
    """The nearest well's reported figures set against its UIC permit, as the build joined them (build_texnet_injection
    .permits over uic.permit): the median and largest daily volume against the daily volume it allows, the median and
    largest daily maximum pressure against the surface pressure it allows, and where the largest went above a limit, on how
    many days. None where no permit was found or the well gave neither figure."""
    pb, pp = w.get("permit_bbl_day"), w.get("permit_psi")
    vol = bool(pb and w.get("days_with_volume") and w.get("bbl_median") is not None)
    psi = bool(pp and w.get("psi_max") is not None)
    if not w.get("permit_match") or not (vol or psi):
        return None
    limits = ([f"{_n(pb)} bbl a day"] if pb else []) + ([f"{_n(pp)} psi at the surface"] if pp else [])
    said = []
    if vol:
        big = _largest(w)
        said.append(f"the median day's volume is {_pct(w['bbl_median'], pb)} of the permitted volume"
                    + (f" and the largest day's {_pct(big, pb)}" if big else "")
                    + _over(w.get("days_over_permit_bbl"), w.get("days_with_volume") or 0)
                    + (f", leaving out the {w['days_at_capped_values']:,} day{'s' if w['days_at_capped_values'] != 1 else ''} "
                       "at a possible capped value" if w.get("days_at_capped_values") else ""))
    if psi and (w.get("psi_median") is None or _n(w["psi_median"]) == _n(w["psi_max"])):
        said.append(f"the daily maximum pressure is {_pct(w['psi_max'], pp)} of the permitted pressure"
                    + (" on every day it gave one" if w.get("psi_median") is not None else ""))
    elif psi:
        # the median beside the largest, and the days above: one day's spike is not the well's working pressure
        said.append(f"the median daily maximum pressure is {_pct(w['psi_median'], pp)} of the permitted pressure and the "
                    f"largest {_pct(w['psi_max'], pp)}" + _over(w.get("days_over_permit_psi"), w.get("psi_days") or 0))
    return ("set against its UIC permit in the Commission's records" + (" (matched by its API number)" if w["permit_match"] == "api" else "")
            + (", a permit the records mark not active" if w.get("permit_active") == 0 else "")
            + f" — {', '.join(limits)} — " + ", and ".join(said))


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
               if s["reported"] else f"; none reported for {win}") + so_far_clause(m, s["so_far"])]
    w = s["nearest"]
    nb = f"the nearest, UIC {w['uic']}" + (f" (API {_api(w['api10'])})" if w.get("api10") else "") + f", {_dist(w['m'])}"
    if not w.get("days"):
        nb += f", reported nothing for {win}" + (f" (its last report {w['last_day']})" if w.get("last_day") else "")
    else:
        nb += f", reported {w['days']:,} day{'s' if w['days'] != 1 else ''}"
        # A well that began reporting inside the window says from when, as one that stopped says to when (round 8,
        # step 72): read 2026-11-02, 97 of the 841 reporting wells began inside the window and 101 stopped before its end.
        if w.get("first_day") and w["first_day"] > m["window"][0]:
            nb += f" from {w['first_day']}"
        if w.get("window_last_day") and w["window_last_day"] < m["window"][1]:
            nb += f" to {w['window_last_day']}"
        if not w.get("days_with_volume"):
            nb += ", every one a zero volume"
        else:
            big = _largest(w)
            nb += (f", {w['days_with_volume']:,} with a volume: {_n(w['bbl'])} bbl in all, a median {_n(w['bbl_median'])} bbl a day "
                   f"on those days" + (f" and at most {_n(big)}" if big else "") + _capped(w))
        if w.get("psi_median") is not None:
            nb += (f"; its daily maximum pressure {_n(w['psi_median'])} psig at the median and {_n(w['psi_max'])} at most"
                   if _n(w["psi_max"]) != _n(w["psi_median"]) else f"; its daily maximum pressure {_n(w['psi_max'])} psig on every day it gave one")
            h, p1, p2 = _halves(m), w.get("psi_median_first_half"), w.get("psi_median_last_half")
            if h and p1 is not None and p2 is not None and _n(p1) != _n(p2):
                nb += f", its median moving from {_n(p1)} psig ({h[0]}) to {_n(p2)} ({h[1]})"
    lim = against_permit(w) if w.get("days") else None
    if lim:
        nb += "; " + lim
    bits.append(nb)
    src = f"TexNet Injection Volume Reporting Tool, summarized on TexNet's server, read {m.get('retrieved') or 'undated'}"
    if m.get("window_rule"):                  # the window ends at the last month complete by the store's rule (round 8, step 72)
        n, share = m.get("window_months") or 12, (m["window_rule"].get("share") or 0.95)
        src += (f", the {_WORDS.get(n, str(n))} months to the last that holds {share:.0%} of the month before's wells, "
                "though later reports can still add to them")
        if (m.get("after_window") or {}).get("by_month"):
            src += ", and the months since as reported so far, kept out of every total and the comparison with the permit"
    if lim:
        src += f"; the permit from the Railroad Commission's UIC records, read {(m.get('permits') or {}).get('uic_read') or 'undated'}"
    return ("daily injection (TexNet): " + "; ".join(bits) + f" ({src})"
            " — what the operators reported, which TexNet does not verify: not a capacity or a permit"
            + ("; set against the permit, a reported figure against a permitted limit, never spare capacity" if lim else "")
            + "; only the wells RRC's December 2023 notice brings in report here, so a well missing from TexNet is not a well "
            "that does not inject; and nearness is not a finding about the parcel's groundwater")

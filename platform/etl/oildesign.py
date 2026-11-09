"""The offset wells' completion designs around a parcel and what came of them — the `offset_design` site line, read at
render time from data/oil/wells/ (oilwells.py) and data/oil/design_read.json (build_oil_design.py).

The offsets are the horizontals within 3 mi of the centroid on their own lease (production basis "well"), with a
lateral, a FracFocus design whose job ended no more than six months before the well's first producing month (and no
later than the month after it), and twelve months of production since 2016. The line says how many; their lateral length,
proppant per foot and base water per foot (median and range); their first twelve months' output per 1,000 ft of lateral
(median and range); how the best quarter of them by that output was completed against the rest; and, where the
statewide model finds that design explains output beyond place, depth, vintage and parent/child status, how the
play's output answers proppant and fluid per foot inside the range its own wells used, with the model's cross-validated
skill.

WHAT IT IS NOT. An engineering design, a forecast or a recommendation: a pattern in what offset wells did and what came
of it. The landing zone within a field and the rock beyond depth and place are not in the model, and neither is the
operator: a test on 2026-11-09 that gave the model the operator of each well's first month (read in memory, never kept)
found no skill on held-out blocks (R² 0.429 without it, 0.410 with it). Production is RRC's lease report for a lease with
that one well on it.
"""
from __future__ import annotations

import functools
import json
import os
import statistics as st
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import oilwells                                                            # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "oil", "design_read.json")
RADIUS_MI = 3.0
FIRST_MIN = "2016-01"
MIN_OFFSETS = 4
PLATEAU_NOTE = 0.9


def play_of(field, lat, lon) -> str:
    """The play a horizontal sits in, by its RRC field name, else by place: the rule the design read was fit with."""
    f = (field or "").upper()
    if "HAYNESVILLE" in f or (lon > -95.2 and lat > 31.0):
        return "Haynesville"
    if "EAGLE" in f or (27.5 <= lat <= 30.2 and -100.6 <= lon <= -96.0):
        return "Eagle Ford"
    if "BARNETT" in f and lat > 32.0:
        return "Barnett"
    if lon < -100.4 and lat > 30.6:
        return "Permian (Delaware)" if lon < -102.75 else "Permian (Midland)"
    return "other"


@functools.lru_cache(maxsize=1)
def read() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    read.cache_clear()


def _boe_per_kft(w: dict) -> float | None:
    p = w.get("production") or {}
    if p.get("basis") != "well" or not p.get("m12") or not w.get("lateral_ft"):
        return None
    o, g, c, h = p["m12"]
    boe = o + c + (g + h) / 6.0
    return boe / w["lateral_ft"] * 1000 if boe > 0 else None


def _bounds(cfg: dict) -> tuple:
    """The model's own ranges (build_oil_design.CFG as the read was fit with), so the offsets are the wells it reads."""
    return ((cfg.get("lateral_min", 3000.0), cfg.get("lateral_max", 20000.0)), tuple(cfg.get("prop_ft_bounds", (100, 6000))),
            tuple(cfg.get("fluid_ft_bounds", (3, 200))))


def _window(cfg: dict) -> tuple:
    """The months from the FracFocus job's end to the first producing month that the read was fit with: a first year
    begun long after the job (a well moved to a new lease, a recompletion) or before it (a refrac) is not that design's."""
    return tuple(cfg.get("frac_to_first_months", (-1, 6)))


def months_after_job(w: dict) -> int | None:
    """The first producing month minus the month the well's FracFocus job ended, or None without either."""
    first, end = (w.get("production") or {}).get("first") or "", str((w.get("frac") or {}).get("end") or "")
    try:
        return (int(first[:4]) * 12 + int(first[5:7])) - (int(end[:4]) * 12 + int(end[5:7]))
    except ValueError:
        return None


def offsets(lat, lon, first_max: str | None = None, cfg: dict | None = None) -> list | None:
    """[(metres, well, BOE per 1,000 ft), ...] for the qualifying horizontals within 3 mi, inside the model's ranges of
    lateral, proppant and water per foot; None without the store."""
    near = oilwells.within(lat, lon, RADIUS_MI * oilwells.MILE_M)
    if near is None:
        return None
    (l0, l1), (p0, p1), (f0, f1) = _bounds(cfg or {})
    w0, w1 = _window(cfg or {})
    out = []
    for d, w in near:
        first = (w.get("production") or {}).get("first") or ""
        if not w.get("horizontal") or first < FIRST_MIN or (first_max and first > first_max):
            continue
        pft, fft, L = w.get("proppant_lb_per_ft"), w.get("fluid_bbl_per_ft"), w.get("lateral_ft")
        if not (pft and fft and L and l0 <= L <= l1 and p0 <= pft <= p1 and f0 <= fft <= f1):
            continue
        gap = months_after_job(w)
        if gap is None or not (w0 <= gap <= w1):
            continue
        b = _boe_per_kft(w)
        if b:
            out.append((d, w, b))
    return out


def _rng(vals, fmt) -> str:
    vals = sorted(vals)
    return f"median {fmt(st.median(vals))} ({fmt(vals[0])}–{fmt(vals[-1])})"


def _curve(var: str, c: dict, unit: str) -> str | None:
    """How output per foot answers one design variable, said only inside the range the play's own wells used."""
    q = c.get("observed_p10_p50_p90") or []
    if len(q) != 3:
        return None
    inside = [(g, v) for g, v in zip(c.get("grid") or [], c.get("change_vs_lowest") or []) if q[0] <= g <= q[2]]
    if len(inside) < 2:
        return None
    (g0, v0), (g1, v1) = inside[0], inside[-1]
    pct = (1 + v1) / (1 + v0) - 1
    step = f"output per foot {pct:+.0%} from {g0:,} to {g1:,} {unit}"
    rng = f"the {q[0]:,.0f}–{q[2]:,.0f} {unit} its wells used"
    if abs(pct) < 0.03:
        return f"no clear change in output with {var} across {rng} ({step})"
    if c.get("still_rising_at_p90"):
        return f"output still rises with {var} at the top of {rng} ({step})"
    at = c.get("reaches_90pct_of_gain_inside_range_at")
    if at:
        return f"output gains little from {var} beyond about {at:,} {unit}, inside {rng} ({step})"
    return f"output changes with {var} across {rng} ({step})"


def clause(lat, lon) -> str | None:
    """The offset_design line, or None without the stores, a point or MIN_OFFSETS qualifying offsets."""
    dr = read()
    first_max = ((dr.get("meta") or {}).get("first_months") or [None, None])[1]
    offs = offsets(lat, lon, first_max, (dr.get("meta") or {}).get("config"))
    if not offs or len(offs) < MIN_OFFSETS:
        return None
    ws = [w for _d, w, _b in offs]
    out = [b for _d, _w, b in offs]
    n = len(offs)
    w1 = _window((dr.get("meta") or {}).get("config") or {})[1]
    head = (f"offset completions (the {n} horizontals within {RADIUS_MI:g} mi on their own lease with a FracFocus design "
            f"in the model's ranges, first producing within {w1} months of that job, and twelve months of production "
            f"since {FIRST_MIN[:4]}): lateral "
            f"{_rng([w['lateral_ft'] for w in ws], lambda v: f'{v:,.0f} ft')}, proppant "
            f"{_rng([w['proppant_lb_per_ft'] for w in ws], lambda v: f'{v:,.0f} lb/ft')}, base water "
            f"{_rng([w['fluid_bbl_per_ft'] for w in ws], lambda v: f'{v:,.0f} bbl/ft')}; first 12 months "
            f"{_rng(out, lambda v: f'{v:,.0f} BOE')} per 1,000 ft of lateral")
    parts = [head]
    if n >= 8:
        # The top quarter, to the nearest well: 10 of 39, 7 of 29, 5 of 19. (Cutting at sorted(out)[int(0.75 * (n - 1))]
        # and keeping every well at or above it took 11 of 39 and 6 of 19, up to a third.)
        k = int(n / 4 + 0.5)
        ranked = sorted(offs, key=lambda t: (-t[2], t[0], t[1].get("api") or ""))
        top, rest = [w for _d, w, _b in ranked[:k]], [w for _d, w, _b in ranked[k:]]
        if top and rest:
            parts.append(f"the best quarter by that output ({len(top)} wells) used a median "
                         f"{st.median(w['proppant_lb_per_ft'] for w in top):,.0f} lb/ft of proppant and "
                         f"{st.median(w['fluid_bbl_per_ft'] for w in top):,.0f} bbl/ft of water, the rest "
                         f"{st.median(w['proppant_lb_per_ft'] for w in rest):,.0f} and "
                         f"{st.median(w['fluid_bbl_per_ft'] for w in rest):,.0f}")
    play = ws[0].get("play") or play_of(None, ws[0]["lat"], ws[0]["lon"])
    pr = (dr.get("plays") or {}).get(play) or {}
    cv = dr.get("cv") or {}
    if dr and dr.get("design_adds_skill") and pr.get("prop_ft"):
        curves = [c for c in (_curve("proppant", pr["prop_ft"], "lb/ft"), _curve("water", pr.get("fluid_ft") or {}, "bbl/ft")) if c]
        skill = (f"the statewide model explains {cv['r2_context_design'][0]:.0%} of the variation in output per foot "
                 f"with design and {cv['r2_context'][0]:.0%} without it, on wells it was not fit to (25 km blocks, "
                 f"{dr['meta']['config']['folds']} folds)") if cv.get("r2_context_design") else ""
        if curves:
            parts.append(f"across the {play} play's {pr['n']:,} such wells, " + "; ".join(curves) + (f" — {skill}" if skill else ""))
    elif dr and not dr.get("design_adds_skill"):
        parts.append("the statewide model finds no output that design explains beyond place, depth and vintage, so no "
                     "response to design is said")
    return (" — ".join(parts) + " — a pattern in what offset wells did and what came of it, not an engineering design or "
            "a forecast: the landing zone and the rock beyond depth and place are not in it, nor is the operator")

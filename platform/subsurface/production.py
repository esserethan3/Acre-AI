"""Production analytics for the subsurface module: a bore's months, the figures read from them, decline curves fitted
to them, comparable groups and type curves.

What a figure is, always said beside it:
  - "well": the months of a lease or gas well id with this one bore on it, the bore's own production as reported;
  - "lease": the months of a lease with more bores on it, reported together. They are the lease's, shown once and
    never split among its bores here, and never summed once a bore into a group total (a group sums its leases);
  - "modelled": a decline curve's forecast, a research estimate from the fitted curve and stated assumptions. It is
    never reserves and never a verified figure;
  - "unavailable": no month on file. A month the Commission holds no filed report for is unknown, not nought; a
    filed report of nought (a shut-in month) is a reported nought and counts as one.

The reports are monthly. A daily rate here is a month's volume over the days of the calendar month, an average and
not a measured rate; "first 90 days" is said as the first three calendar months from the first month with
production, whose first month may be partial (monthly reports cannot say how many days it held).
"""

from __future__ import annotations

import calendar
import math
import statistics
from typing import Callable, Iterable

import numpy as np

from . import prodmonthly

BOE_MCF = 6.0  # 6 thousand cubic feet of gas to one barrel of oil equivalent, an energy convention
FIRST_WINDOWS = {1: "about 30 days", 2: "about 60 days", 3: "about 90 days", 6: "about 180 days", 12: "about 365 days",
                 24: "about two years"}
MIN_FIT_MONTHS = 12
D_MIN = 0.08  # modified hyperbolic: the terminal nominal decline a year, an assumption stated with every result
Q_LIMIT_BPD = 5.0  # the rate a forecast stops at, barrels a day of oil and condensate: an assumption
HORIZON_YEARS = 30  # a forecast stops this many years after first production at the latest: an assumption
LATERAL_BANDS = [(0, 5000), (5000, 7500), (7500, 10000), (10000, 12500), (12500, 15000), (15000, 99999)]
MODELS = ("exponential", "harmonic", "hyperbolic", "modified_hyperbolic")


# --- months ---------------------------------------------------------------------------------------------------------
def ym_add(ym: int, n: int) -> int:
    y, m = divmod(ym, 100)
    k = y * 12 + (m - 1) + n
    return (k // 12) * 100 + (k % 12) + 1


def ym_diff(a: int, b: int) -> int:
    """Months from a to b."""
    return (b // 100 - a // 100) * 12 + (b % 100 - a % 100)


def days_in(ym: int) -> int:
    return calendar.monthrange(ym // 100, ym % 100)[1]


def ym_str(ym: int | None) -> str | None:
    return None if ym is None else f"{ym // 100:04d}-{ym % 100:02d}"


# --- a bore's months ------------------------------------------------------------------------------------------------
def _lease_view(k: str, L: dict) -> dict:
    on = L.get("wells") or []
    ops = L.get("operators") or []
    flds = L.get("fields") or []
    ms = L.get("months") or []
    prod = [m for m in ms if any(m[1:5])]
    return {
        "lease": k,
        "kind": "gas well" if k.startswith("G-") else "oil lease",
        "bores_on_it": len(on),
        "first_month": ym_str(prod[0][0]) if prod else None,
        "last_month": ym_str(prod[-1][0]) if prod else None,
        "liquids_bbl": sum(m[1] + m[3] for m in ms),
        "gas_mcf": sum(m[2] + m[4] for m in ms),
        "operator_no": ops[-1][2] if ops else None,
        "operator_history": [[ym_str(a), ym_str(b), v] for a, b, v in ops],
        "field_no": flds[-1][2] if flds else None,
    }


def _sum_months(leases: list[dict]) -> list[list[int]]:
    by: dict = {}
    for L in leases:
        for m in L.get("months") or []:
            cur = by.setdefault(m[0], [0, 0, 0, 0])
            for i in range(4):
                cur[i] += m[i + 1]
    return [[ym, *v] for ym, v in sorted(by.items())]


def series(api8: str) -> dict | None:
    """The bore's months as held in an extract, with their basis; None when no extract holds the bore.

    A bore the completion table puts on a lease of its own reports its own months ("well"); on two or more leases of
    its own (an oil lease and, later, a gas well id), their months together. A lease it shares is the lease's: where
    the bore has a lease of its own as well, the shared one is listed under "also_on" and never added to it; where
    every lease it is on is shared, the months are those leases' ("lease")."""
    hit = prodmonthly.for_well(api8)
    if hit is None:
        return None
    ex, w = hit
    raw = [(k, ex["leases"].get(k) or {}) for k in (w.get("leases") or [])]
    own = [L for k, L in raw if len(L.get("wells") or []) == 1]
    shared = [(k, L) for k, L in raw if len(L.get("wells") or []) > 1]
    basis = "well" if own else "lease"
    use = own if own else [L for _k, L in shared]
    unfiled: set = set()
    for L in use:
        unfiled.update(L.get("unfiled_with_a_figure") or [])
    meta = ex["meta"]
    views = [_lease_view(k, L) | {"counted": (len(L.get("wells") or []) == 1) == bool(own)} for k, L in raw]
    later = None
    if own and shared:
        own_first = min((v["first_month"] for v in views if v["counted"] and v["first_month"]), default=None)
        sh_first = min((v["first_month"] for v in views if not v["counted"] and v["first_month"]), default=None)
        if own_first and sh_first and sh_first < own_first:
            later = {"own_from": own_first, "before_on": [v["lease"] for v in views if not v["counted"]],
                     "said_as": f"this bore's own lease reports from {own_first}; its months before are a shared "
                     "lease's, so its first months are not its own lease's first"}
    note = (
        "this bore's own production as reported: its lease or gas well id has no other bore"
        if basis == "well"
        else "the months of a lease with more bores on it: the lease's production, never split among them here"
        if len(shared) == 1
        else f"the months of the {len(shared)} leases this bore shares, together: theirs, not this bore's alone"
    )
    months = _sum_months(use)
    before = None
    oldest = _ym_int(meta["dump"].get("oldest_month"))
    prod_first = next((m[0] for m in months if any(m[1:5])), None)
    from . import store

    rec = store.well(api8) or {}
    comp = _month_of(rec.get("orig_compl")) or _month_of(rec.get("compl"))
    if oldest and prod_first and (prod_first <= oldest or (comp and comp < oldest)):
        before = {"dump_begins": ym_str(oldest), "completed": ym_str(comp) if comp else None,
                  "said_as": f"on production before the dump's first month ({ym_str(oldest)}): its first months are "
                  "not in it, and its months here are a later part of its life"}
    return {
        "api8": api8,
        "basis": basis,
        "note": note,
        "before_the_dump": before,
        "leases": views,
        "also_on": [v for v in views if not v["counted"]],
        "own_months_start_late": later,
        "months": months,
        "unfiled_with_a_figure": [ym_str(v) for v in sorted(unfiled)],
        "newest_month": ym_str(int(meta["dump"]["newest_month"])) if meta["dump"].get("newest_month") else None,
        "status": w.get("status"),
        "source": meta["source"],
        "extract": meta["name"],
        "dump": {k: meta["dump"].get(k) for k in ("extract_date", "newest_month")},
        "units": meta["units"],
        "water": "not reported: Texas production reports carry no water volume",
    }


# --- allocation, modelled ---------------------------------------------------------------------------------------------
ALLOC_METHODS = ("test", "equal", "length")
ALLOC_SAID = {
    "test": "in proportion to each bore's latest filed well test (oil, or gas for a gas well); in equal shares in "
    "a month where a bore on production has no test above nought",
    "equal": "in equal shares among the bores on production that month",
    "length": "in proportion to each bore's completed length (gross perforated interval, else lateral on file); "
    "the median of the others where a bore has none",
}


def _month_of(d) -> int | None:
    if isinstance(d, str) and len(d) >= 7 and d[:4].isdigit() and d[5:7].isdigit():
        return int(d[:4]) * 100 + int(d[5:7])
    return None


def _later_lease_start(api8: str, lease: str) -> int | None:
    """The first month a bore reports on another of its leases, where that is later than its start: its share of
    this lease ends the month before."""
    hit = prodmonthly.for_well(api8)
    if hit is None:
        return None
    ex, w = hit
    firsts = []
    for k in w.get("leases") or []:
        if k == lease:
            continue
        ms = [m[0] for m in (ex["leases"].get(k) or {}).get("months") or [] if any(m[1:5])]
        if ms:
            firsts.append(ms[0])
    return min(firsts) if firsts else None


def _bore_facts(api8: str, lease: str | None = None) -> dict:
    from . import store

    r = store.well(api8) or {}
    start = _month_of(r.get("orig_compl")) or _month_of(r.get("compl")) or _month_of(r.get("drl_compl"))
    plugs = [_month_of(p[0]) for p in r.get("plugs") or [] if isinstance(p, list) and p and p[0]]
    plugs = [p for p in plugs if p]
    t = r.get("test")
    test: dict = t if isinstance(t, dict) else {}
    top, bot = r.get("perf_top"), r.get("perf_bottom")
    length = (bot - top) if isinstance(top, (int, float)) and isinstance(bot, (int, float)) and bot - top > 100 \
        else (r.get("lateral_ft") if isinstance(r.get("lateral_ft"), (int, float)) else None)
    end = min(plugs) if plugs else None
    moved = _later_lease_start(api8, lease) if lease else None
    if moved and (start is None or moved > start):
        end = min(end, ym_add(moved, -1)) if end else ym_add(moved, -1)
    return {
        "api8": api8,
        "start": start,
        "end": end,
        "moved_to_own_lease": ym_str(moved) if moved and (start is None or moved > start) else None,
        "test_oil_bpd": test.get("oil_bpd"),
        "test_gas_mcfd": test.get("gas_mcfd"),
        "test_date": test.get("date"),
        "length_ft": length,
        "horizontal": bool(r.get("horizontal")),
    }


def allocate(lease: str) -> dict:
    """A shared lease's months given out among its bores by each method (ALLOC_SAID): a model, its totals the
    lease's to the barrel. A month no bore of the lease is on record as producing in stays unallocated and is
    counted. Returns {"bores": facts, "methods": {method: {api8: [[yyyymm, oil, gas, cond, csgd]]}}, ...}."""
    L = None
    for ex in prodmonthly.load_all():
        L = ex["leases"].get(lease)
        if L is not None:
            break
    if not L:
        return {"lease": lease, "state": "unavailable", "why": "no extract holds this lease"}
    bores = [_bore_facts(a, lease) for a in L.get("wells") or []]
    undated = [b["api8"] for b in bores if b["start"] is None]
    lens = sorted(b["length_ft"] for b in bores if b["length_ft"])
    med_len = lens[len(lens) // 2] if lens else None
    out: dict = {m: {b["api8"]: [] for b in bores} for m in ALLOC_METHODS}
    unalloc = []
    for m in L.get("months") or []:
        ym = m[0]
        active = [
            b for b in bores if b["start"] is not None and b["start"] <= ym and (b["end"] is None or ym <= b["end"])
        ]
        if not active:
            if any(m[1:5]):
                unalloc.append(ym)
            continue
        gasw = lease.startswith("G-")
        for meth in ALLOC_METHODS:
            if meth == "equal":
                wts = [1.0] * len(active)
            elif meth == "test":
                key = "test_gas_mcfd" if gasw else "test_oil_bpd"
                vals = [b[key] for b in active]
                wts = [float(v) for v in vals] if all(isinstance(v, (int, float)) and v > 0 for v in vals) else \
                    [1.0] * len(active)
            else:
                wts = [float(b["length_ft"] or med_len or 1.0) for b in active]
            tot = sum(wts)
            for b, wt in zip(active, wts):
                f = wt / tot
                out[meth][b["api8"]].append([ym] + [v * f for v in m[1:5]])
    lease_tot = [sum(mm[i] for mm in L.get("months") or [] if mm[0] not in unalloc) for i in (1, 2, 3, 4)]
    check = {}
    for meth in ALLOC_METHODS:
        given = [sum(r[i] for rows in out[meth].values() for r in rows) for i in (1, 2, 3, 4)]
        check[meth] = max(abs(a - b) for a, b in zip(given, lease_tot))
    return {
        "lease": lease,
        "state": "modelled",
        "bores": bores,
        "methods": out,
        "said": ALLOC_SAID,
        "undated_bores": undated,
        "months_unallocated": [ym_str(v) for v in unalloc],
        "reconciled": {"largest_miss": max(check.values()) if check else 0.0,
                       "said_as": "each method's months add up to the lease's, to rounding"},
        "is_not": "a reported figure: the Commission takes oil by lease, and this splits the lease's by a rule; "
        "the operator's own allocation is not public here",
    }


def allocated_series(api8: str, s: dict | None = None) -> dict | None:
    """For a bore on one shared lease: its months under each allocation method, as series metrics() can read, with
    the basis "allocated". None where the bore is not on exactly one shared lease."""
    s = s or series(api8)
    if s is None:
        return None
    shared = [L for L in s["leases"] if L["counted"]] if s["basis"] == "lease" else []
    if s["basis"] == "well" and s.get("own_months_start_late"):
        shared = [L for L in s["leases"] if not L["counted"]]
    if len(shared) != 1:
        return None
    a = allocate(shared[0]["lease"])
    if a.get("state") != "modelled":
        return None
    out = {}
    own_rows = s["months"] if s["basis"] == "well" else []
    for meth in ALLOC_METHODS:
        rows = a["methods"][meth].get(api8) or []
        months = [[r[0]] + [int(round(v)) for v in r[1:5]] for r in rows]
        if own_rows:   # the bore's shared months modelled, then its own lease's months as reported
            last = months[-1][0] if months else 0
            months = months + [m for m in own_rows if m[0] > last]
        out[meth] = {**s, "basis": "allocated", "method": meth, "months": months,
                     "note": "modelled: the lease's months given out " + ALLOC_SAID[meth]}
    sharing = sum(1 for rows in a["methods"]["test"].values() if any(any(r[1:5]) for r in rows))
    return {"lease": shared[0]["lease"], "series": out, "allocation": {k: a[k] for k in (
        "said", "undated_bores", "months_unallocated", "reconciled", "is_not")},
            "bores": a["bores"], "bores_with_months": sharing}


def _ym_int(v) -> int | None:
    s = str(v or "").replace("-", "")
    return int(s) if len(s) == 6 and s.isdigit() else None


def _liquids(m) -> int:
    return m[1] + m[3]


def _gas(m) -> int:
    return m[2] + m[4]


def gor(s: dict, which: str = "last", months: int = 12) -> dict | None:
    """The bore's gas-oil ratio, standard cubic feet a barrel, over its first or last `months` reported months with
    oil or condensate: all its gas (gas-well gas and casinghead) over its liquids. None with no such month."""
    ms = [m for m in s["months"] if _liquids(m) > 0]
    if not ms:
        return None
    use = ms[:months] if which == "first" else ms[-months:]
    oil = sum(_liquids(m) for m in use)
    return {"scf_per_bbl": round(sum(_gas(m) for m in use) * 1000.0 / oil), "months": len(use),
            "from": ym_str(use[0][0]), "to": ym_str(use[-1][0]), "which": which}


def metrics(s: dict, *, completed_ft: float | None = None, completed_basis: str | None = None,
            test: dict | None = None) -> dict:
    """The figures read from a bore's months. Per-foot figures only on a "well" basis and a known completed length."""
    ms = s["months"]
    prod = [m for m in ms if _liquids(m) or _gas(m)]
    out: dict = {"basis": s["basis"], "months_on_file": len(ms)}
    if not prod:
        out["state"] = "unavailable"
        out["note"] = f"no production on file through {s.get('newest_month')}"
        return out
    first, last = prod[0][0], prod[-1][0]
    span = [m for m in ms if m[0] >= first]
    cum = [sum(m[i] for m in span) for i in (1, 2, 3, 4)]
    liquids, gas = cum[0] + cum[2], cum[1] + cum[3]
    out.update(
        state="reported",
        first_month=ym_str(first),
        last_month=ym_str(last),
        producing_months=len(prod),
        cumulative={"oil_bbl": cum[0], "gas_mcf": cum[1], "condensate_bbl": cum[2], "casinghead_mcf": cum[3],
                    "liquids_bbl": liquids, "gas_all_mcf": gas, "boe": round(liquids + gas / BOE_MCF)},
    )
    windows = {}
    newest = prod[-1][0] if not s.get("newest_month") else int(s["newest_month"].replace("-", ""))
    filed = {m[0]: m for m in ms}
    for n, label in FIRST_WINDOWS.items():
        end = ym_add(first, n - 1)
        if end > newest:
            windows[str(n)] = None
            continue
        rows = [filed[ym_add(first, i)] for i in range(n) if ym_add(first, i) in filed]
        windows[str(n)] = {
            "months": n,
            "said_as": label,
            "months_filed": len(rows),
            "liquids_bbl": sum(_liquids(m) for m in rows),
            "gas_mcf": sum(_gas(m) for m in rows),
        }
    late = s.get("own_months_start_late") or s.get("before_the_dump")
    if late:
        windows = {k: None for k in windows}
        out["first_months_note"] = late["said_as"]
    out["first_months"] = windows
    pk = max(prod[:12], key=_liquids)
    out["peak"] = None if late else {
        "month": ym_str(pk[0]),
        "liquids_bbl": _liquids(pk),
        "liquids_bpd": round(_liquids(pk) / days_in(pk[0]), 1),
        "said_as": "the best month of the first twelve with production; a day's rate is the month over its days",
    }
    l12 = [m for m in span if ym_diff(m[0], newest) < 12]
    out["last_12_months"] = {"liquids_bbl": sum(_liquids(m) for m in l12), "gas_mcf": sum(_gas(m) for m in l12),
                             "months_filed": len(l12)}
    out["gor_scf_per_bbl"] = round(gas * 1000 / liquids) if liquids else None
    gl = out["last_12_months"]
    out["gor_last_12_scf_per_bbl"] = round(gl["gas_mcf"] * 1000 / gl["liquids_bbl"]) if gl["liquids_bbl"] else None
    if any(L["kind"] == "gas well" for L in s["leases"]) and gas:
        out["yield_bbl_per_mmcf"] = round(liquids / (gas / 1000), 1)
    out["shut_in"] = shut_ins(ms, first, last, newest)
    if test and test.get("oil_bpd") is not None and test.get("water_bpd") is not None:
        tot = (test.get("oil_bpd") or 0) + (test.get("water_bpd") or 0)
        out["water_cut_from_test"] = {
            "value": round(test["water_bpd"] / tot, 3) if tot else None,
            "date": test.get("date"),
            "form": test.get("form"),
            "said_as": "from the well test filed on that date, not from production volumes",
        }
    else:
        out["water_cut_from_test"] = None
    if s["basis"] in ("well", "allocated") and completed_ft and completed_ft > 0:
        k = 1000.0 / completed_ft
        f12 = windows.get("12")
        out["per_1000_ft"] = {
            "length_ft": round(completed_ft),
            "length_basis": completed_basis,
            "cumulative_liquids_bbl": round(liquids * k),
            "cumulative_boe": round((liquids + gas / BOE_MCF) * k),
            "first_12_liquids_bbl": round(f12["liquids_bbl"] * k) if f12 else None,
        }
    else:
        out["per_1000_ft"] = None
    return out


def shut_ins(ms: list, first: int, last: int, newest: int) -> dict:
    """Runs of filed months of nought between the first and last months with production, the months with no filed
    report in that span, and a run of nought months at the end (not producing since)."""
    filed = {m[0]: (_liquids(m) or _gas(m)) for m in ms}
    runs, missing = [], []
    cur = None
    ym = first
    while ym <= last:
        if ym not in filed:
            missing.append(ym)
        elif not filed[ym]:
            if cur and ym_diff(cur[1], ym) == 1:
                cur[1] = ym
            else:
                cur = [ym, ym]
                runs.append(cur)
        ym = ym_add(ym, 1)
    tail = [ym for ym in sorted(filed) if ym > last and not filed[ym]]
    return {
        "runs": [[ym_str(a), ym_str(b), ym_diff(a, b) + 1] for a, b in runs],
        "months_shut_in": sum(ym_diff(a, b) + 1 for a, b in runs),
        "months_without_a_report": len(missing),
        "nought_since": ym_str(tail[0]) if tail and ym_diff(last, newest) > 0 else None,
    }


# --- decline curves -------------------------------------------------------------------------------------------------
def rate(model: str, t, qi: float, di: float, b: float, dmin: float = D_MIN):
    """Barrels a day at t years from the fit's start: Arps' curves, di nominal a year."""
    t = np.asarray(t, dtype=float)
    if model == "exponential":
        return qi * np.exp(-di * t)
    if model == "harmonic":
        return qi / (1.0 + di * t)
    if model == "hyperbolic":
        return qi / np.power(1.0 + b * di * t, 1.0 / b)
    if model == "modified_hyperbolic":
        ts = 0.0 if di <= dmin else (di / dmin - 1.0) / (b * di)
        qh = qi / np.power(1.0 + b * di * np.minimum(t, ts), 1.0 / b)
        return np.where(t <= ts, qh, qh * np.exp(-dmin * (t - ts)))
    raise KeyError(model)


def _fit_points(s: dict) -> tuple[np.ndarray, np.ndarray, int, int] | None:
    ms = [m for m in s["months"] if _liquids(m) > 0]
    if not ms:
        return None
    head = ms[:12]
    pk = max(head, key=lambda m: _liquids(m) / days_in(m[0]))
    pts = [m for m in ms if m[0] >= pk[0]]
    t = np.array([ym_diff(pk[0], m[0]) / 12.0 for m in pts])
    q = np.array([_liquids(m) / days_in(m[0]) for m in pts])
    return t, q, pk[0], len(pts)


def fit_curve(t: np.ndarray, q: np.ndarray, model: str,
              dmin: float = D_MIN) -> tuple[dict, tuple[float, float, float] | None]:
    """One of Arps' curves fitted to rates q (barrels a day) at t (years from the first), on the logarithm of the rate:
    its parameters, their standard errors and the fit's quality; and the unrounded (qi, di, b), or None on failure."""
    from scipy.optimize import least_squares

    n = len(q)
    lq = np.log(q)
    sst = float(np.sum((lq - lq.mean()) ** 2))
    q0 = float(q[0])
    nb = model in ("hyperbolic", "modified_hyperbolic")

    def resid(p):
        qi, di = math.exp(p[0]), p[1]
        b = p[2] if nb else (1.0 if model == "harmonic" else 0.0)
        return np.log(np.maximum(rate(model, t, qi, di, b, dmin), 1e-9)) - lq

    x0 = [math.log(q0), 1.0] + ([1.0] if nb else [])
    lo = [math.log(q0) - 3, 1e-4] + ([0.01] if nb else [])
    hi = [math.log(q0) + 3, 50.0] + ([2.0] if nb else [])
    try:
        r = least_squares(resid, x0, bounds=(lo, hi), method="trf")
    except (ValueError, FloatingPointError) as e:
        return {"state": "failed", "reason": str(e)}, None
    k = len(x0)
    sse = float(np.sum(r.fun ** 2))
    p = r.x
    qi, di = math.exp(p[0]), float(p[1])
    b = float(p[2]) if nb else (1.0 if model == "harmonic" else 0.0)
    se = None
    try:
        jtj = r.jac.T @ r.jac
        cov = np.linalg.inv(jtj) * (sse / max(1, n - k))
        se = [float(math.sqrt(max(0.0, c))) for c in np.diag(cov)]
    except np.linalg.LinAlgError:
        se = None
    rec = {
        "state": "fitted",
        "qi_bpd": round(qi, 1),
        "di_nominal_a_year": round(di, 4),
        "b": round(b, 3),
        "first_year_decline": round(effective_decline(model, di, b, dmin), 3),
        "r2_log": round(1 - sse / sst, 4) if sst > 0 else None,
        "rmse_log": round(math.sqrt(sse / n), 4),
        "typical_miss": f"{(math.exp(math.sqrt(sse / n)) - 1) * 100:.0f}% of a month's rate",
        "quality": None,
        "aic": round(n * math.log(max(sse, 1e-12) / n) + 2 * k, 2),
        "standard_errors": None if se is None else {
            "ln_qi": round(se[0], 4), "di": round(se[1], 4), **({"b": round(se[2], 4)} if nb else {})},
        "at_bound": [name for name, v, a, z in zip(("qi", "di", "b"), p, lo, hi) if abs(v - a) < 1e-6
                     or abs(v - z) < 1e-6],
    }
    rec["quality"] = fit_quality(rec)
    return rec, (qi, di, b)


def fit(s: dict, models: Iterable[str] = MODELS, dmin: float = D_MIN) -> dict:
    """Arps' four curves fitted to the bore's oil and condensate from its peak month, on the logarithm of the monthly
    average daily rate (a month's error is a share of it). Only a "well" basis is fitted: a lease's months mix its
    bores' declines."""
    out: dict = {
        "assumptions": {
            "fitted_to": "oil and condensate, the month's volume over its days, from the best of the first twelve "
            "months with production; months of nought (shut in) are left out of the fit",
            "terminal_decline_a_year": dmin,
            "stops_at_bpd": Q_LIMIT_BPD,
            "horizon_years_from_first_production": HORIZON_YEARS,
        },
        "is_not": "a reserves estimate or a verified figure: a curve fitted to reported months, for research",
    }
    if s["basis"] != "well":
        out["state"] = "not fitted"
        out["reason"] = "a lease's months mix its bores' declines; no curve is fitted to them"
        return out
    late = s.get("own_months_start_late") or s.get("before_the_dump")
    if late:
        out["state"] = "not fitted"
        out["reason"] = late["said_as"] + "; no curve is fitted to a part of a decline"
        return out
    pts = _fit_points(s)
    if pts is None or pts[3] < MIN_FIT_MONTHS:
        out["state"] = "not fitted"
        out["reason"] = f"too few months with production from the peak ({0 if pts is None else pts[3]}; at least "
        out["reason"] += f"{MIN_FIT_MONTHS} are needed)"
        return out
    t, q, start, n = pts
    res: dict = {}
    for model in models:
        rec, params = fit_curve(t, q, model, dmin)
        if params is not None:
            rec["forecast"] = forecast(s, model, *params, start, dmin)
        res[model] = rec
    fitted = {m: v for m, v in res.items() if v.get("state") == "fitted"}
    out.update(
        state="fitted" if fitted else "not fitted",
        start_month=ym_str(start),
        months_fitted=n,
        models=res,
        best_by_aic=min(fitted, key=lambda m: fitted[m]["aic"]) if fitted else None,
        note="a lower AIC fits the months better for the parameters used; the modified hyperbolic is the usual "
        "choice for a forecast, its terminal decline being an assumption",
    )
    return out


def fit_quality(m: dict) -> str:
    """"weak" where the curve misses most of the months' spread (R² on the logarithm under 0.5) or a parameter sits at
    a bound other than b's floor (b at 0.01 is an exponential, a fair answer; b at 2 or qi or Di at a bound is the
    fit running out of room); "fair" under 0.75; else "good". A weak fit is shown, said to be weak, and left out of
    colours and group figures."""
    r2 = m.get("r2_log")
    bounds = [b for b in m.get("at_bound") or [] if b != "b" or (m.get("b") or 0) > 1.99]
    if r2 is None or r2 < 0.5 or bounds:
        return "weak"
    return "fair" if r2 < 0.75 else "good"


def effective_decline(model: str, di: float, b: float, dmin: float = D_MIN) -> float:
    """The share of the rate lost over the curve's first year."""
    return float(1.0 - rate(model, np.array([1.0]), 1.0, di, b, dmin)[0])


def forecast_months(s: dict, model: str, qi: float, di: float, b: float, start: int,
                    dmin: float = D_MIN) -> tuple[list, str]:
    """The curve's months from the month after the last on file, [[yyyymm, barrels]], until the rate falls to the
    limit or the horizon from first production ends; and which of the two stopped it."""
    ms = s["months"]
    prod = [m for m in ms if _liquids(m) or _gas(m)]
    last = ms[-1][0] if ms else start
    end = ym_add(prod[0][0], HORIZON_YEARS * 12) if prod else ym_add(start, HORIZON_YEARS * 12)
    ym = ym_add(last, 1)
    out: list = []
    while ym <= end:
        tm = (ym_diff(start, ym)) / 12.0
        qv = float(rate(model, np.array([tm]), qi, di, b, dmin)[0])
        if qv < Q_LIMIT_BPD:
            return out, "rate limit"
        out.append([ym, qv * days_in(ym)])
        ym = ym_add(ym, 1)
    return out, "horizon"


def forecast(s: dict, model: str, qi: float, di: float, b: float, start: int, dmin: float = D_MIN) -> dict:
    """Reported to date plus the curve's months from the month after the last on file, until the rate falls to the
    limit or the horizon ends: the modelled recovery, a research estimate."""
    ms = s["months"]
    prod = [m for m in ms if _liquids(m) or _gas(m)]
    to_date = sum(_liquids(m) for m in ms if m[0] >= prod[0][0]) if prod else 0
    months, stop = forecast_months(s, model, qi, di, b, start, dmin)
    rem = 0.0
    for _ym, v in months:
        rem += v
    return {
        "reported_to_date_bbl": to_date,
        "modelled_remaining_bbl": round(rem),
        "modelled_recovery_bbl": round(to_date + rem),
        "months_forecast": len(months),
        "stopped_by": stop,
        "said_as": "modelled: reported months plus the fitted curve, a research estimate and not reserves",
    }


def bootstrap(s: dict, model: str = "modified_hyperbolic", draws: int = 200, seed: int = 7) -> dict | None:
    """The fitted curve's recovery under resampled monthly misses: P90, P50 and P10 of the modelled recovery
    (P90 the low case, exceeded nine times in ten)."""
    from scipy.optimize import least_squares

    if s["basis"] != "well":
        return None
    pts = _fit_points(s)
    if pts is None or pts[3] < MIN_FIT_MONTHS:
        return None
    t, q, start, n = pts
    base = fit(s, models=[model])
    m = (base.get("models") or {}).get(model) or {}
    if m.get("state") != "fitted":
        return None
    qi, di, b = m["qi_bpd"], m["di_nominal_a_year"], m["b"]
    nb = model in ("hyperbolic", "modified_hyperbolic")
    fitted = np.log(np.maximum(rate(model, t, qi, di, b), 1e-9))
    miss = np.log(q) - fitted
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(draws):
        lq = fitted + rng.choice(miss, size=len(miss), replace=True)

        def resid(p, lq=lq):
            bb = p[2] if nb else (1.0 if model == "harmonic" else 0.0)
            return np.log(np.maximum(rate(model, t, math.exp(p[0]), p[1], bb), 1e-9)) - lq

        x0 = [math.log(qi), di] + ([b] if nb else [])
        lo = [math.log(q[0]) - 3, 1e-4] + ([0.01] if nb else [])
        hi = [math.log(q[0]) + 3, 50.0] + ([2.0] if nb else [])
        x0 = [min(max(v, a + 1e-9), z - 1e-9) for v, a, z in zip(x0, lo, hi)]
        r = least_squares(resid, x0, bounds=(lo, hi), method="trf")
        bb = float(r.x[2]) if nb else (1.0 if model == "harmonic" else 0.0)
        out.append(forecast(s, model, math.exp(r.x[0]), float(r.x[1]), bb, start)["modelled_recovery_bbl"])
    p90, p50, p10 = (float(np.percentile(out, v)) for v in (10, 50, 90))
    return {
        "model": model,
        "draws": draws,
        "p90_bbl": round(p90),
        "p50_bbl": round(p50),
        "p10_bbl": round(p10),
        "said_as": "the spread of the modelled recovery when the fit's monthly misses are resampled; it measures the "
        "fit, not the rock, and is not a reserves range",
    }


def curve_points(s: dict, model_fit: dict, model: str, months_ahead: int = 60) -> list:
    """[[yyyy-mm, bpd]] of a fitted curve over the fitted months and some months past the last on file."""
    m = (model_fit.get("models") or {}).get(model) or {}
    if m.get("state") != "fitted":
        return []
    start = int(model_fit["start_month"].replace("-", ""))
    last = s["months"][-1][0]
    out = []
    ym = start
    end = ym_add(last, months_ahead)
    while ym <= end:
        tm = ym_diff(start, ym) / 12.0
        out.append([ym_str(ym), round(float(rate(model, np.array([tm]), m["qi_bpd"], m["di_nominal_a_year"],
                                                      m["b"])[0]), 2)])
        ym = ym_add(ym, 1)
    return out


# --- groups ---------------------------------------------------------------------------------------------------------
def lateral_band(ft: float | None) -> str | None:
    if not ft:
        return None
    for a, b in LATERAL_BANDS:
        if a <= ft < b:
            return f"{a:,}-{b:,} ft" if b < 99999 else f"{a:,} ft and over"
    return None


def _pct(vals: list, p: float) -> float | None:
    vals = sorted(v for v in vals if v is not None)
    if not vals:
        return None
    return float(np.percentile(vals, p))


def summary(vals: list) -> dict:
    v = [x for x in vals if x is not None]
    if not v:
        return {"n": 0}
    return {"n": len(v), "p90": round(_pct(v, 10) or 0), "p50": round(statistics.median(v)), "p10": round(_pct(v, 90)
                                                                                                         or 0)}


def type_curve(items: list[tuple[dict, float | None]], months: int = 36, per_1000_ft: bool = True) -> dict:
    """[(series, completed length)] -> by calendar month since first production, the P90, P50 and P10 of the month's
    oil and condensate (a thousand feet's, where asked) and how many bores report that month. A month without a filed
    report is left out of that month; a filed nought (shut in) counts as nought."""
    rows: dict = {i: [] for i in range(months)}
    used = 0
    for s, ft in items:
        if s["basis"] != "well":
            continue
        if per_1000_ft and not ft:
            continue
        prod = [m for m in s["months"] if _liquids(m) or _gas(m)]
        if not prod:
            continue
        used += 1
        first = prod[0][0]
        k = (1000.0 / ft) if (per_1000_ft and ft) else 1.0
        for m in s["months"]:
            i = ym_diff(first, m[0])
            if 0 <= i < months:
                rows[i].append(_liquids(m) * k)
    curve = []
    for i in range(months):
        v = rows[i]
        curve.append({"month": i + 1, "n": len(v), "p90": None if not v else round(_pct(v, 10) or 0),
                      "p50": None if not v else round(statistics.median(v)),
                      "p10": None if not v else round(_pct(v, 90) or 0)})
    return {
        "bores": used,
        "per_1000_ft": per_1000_ft,
        "curve": curve,
        "said_as": "Monthly oil and condensate by calendar month from each bore's first month with production; "
        "P90 is the low case (nine in ten bores report more), P10 the high",
    }


def group_by(rows: list[dict], key: Callable[[dict], str | None]) -> dict:
    out: dict = {}
    for r in rows:
        k = key(r)
        if k is None:
            continue
        out.setdefault(k, []).append(r)
    return out


# --- a scene's wells ------------------------------------------------------------------------------------------------
def _year(d: str | None) -> str | None:
    return d[:4] if isinstance(d, str) and len(d) >= 4 and d[:4].isdigit() else None


def _mon(w: dict) -> dict:
    return ((w.get("production") or {}).get("monthly") or {}) if isinstance(w.get("production"), dict) else {}


def lease_total(key: str) -> list[int] | None:
    """A lease's months summed from the newest extract that holds it: [oil, gas, condensate, casinghead]."""
    for ex in prodmonthly.load_all():
        L = ex["leases"].get(key)
        if L is not None:
            ms = L.get("months") or []
            return [sum(m[i] for m in ms) for i in (1, 2, 3, 4)]
    return None


GROUPS = {
    "landing": lambda w: (w.get("landing") or {}).get("unit"),
    "vintage": lambda w: _year((w.get("dates") or {}).get("completed")),
    "lateral": lambda w: lateral_band((w.get("depths") or {}).get("lateral_ft")),
    "operator": lambda w: _mon(w).get("operator_no"),
    "county": lambda w: (w.get("api8") or "")[:3] or None,
}


def compare(wells: list[dict], by: str = "landing", horizontal_only: bool = True) -> dict:
    """The scene's wells in groups (GROUPS), each group's per-foot figures over its well-basis bores: P90, P50, P10
    and how many. A bore on a lease of several is counted, never given the lease's production."""
    if by not in GROUPS:
        raise KeyError(f"by is one of {', '.join(sorted(GROUPS))}")
    sel = [w for w in wells if (w.get("horizontal") or not horizontal_only) and w.get("class") in ("A", "B")]
    out = {}
    for k, ws in sorted(group_by(sel, GROUPS[by]).items(), key=lambda kv: str(kv[0])):
        own = [w for w in ws if _mon(w).get("basis") == "well"]
        mets = [_mon(w).get("metrics") or {} for w in own]
        per = [m.get("per_1000_ft") or {} for m in mets]
        dec = [d if d.get("quality") != "weak" else {} for d in (_mon(w).get("decline") or {} for w in own)]
        ft = [(w.get("depths") or {}).get("lateral_ft") for w in ws]
        out[str(k)] = {
            "bores": len(ws),
            "well_basis": len(own),
            "lease_basis": sum(1 for w in ws if _mon(w).get("basis") == "lease"),
            "without_months": sum(1 for w in ws if not _mon(w).get("held")),
            "first_12_liquids_per_1000_ft": summary([p.get("first_12_liquids_bbl") for p in per]),
            "cumulative_liquids_per_1000_ft": summary([p.get("cumulative_liquids_bbl") for p in per]),
            "gor_scf_per_bbl": summary([m.get("gor_scf_per_bbl") for m in mets]),
            "first_year_decline_pct": summary([None if d.get("first_year_decline") is None
                                               else d["first_year_decline"] * 100 for d in dec]),
            "modelled_recovery_bbl": summary([d.get("modelled_recovery_bbl") for d in dec]),
            "lateral_ft": summary(ft),
        }
    return {
        "by": by,
        "groups": out,
        "said_as": "P90 is the low case (nine in ten bores do better), P10 the high; n is how many bores each figure "
        "has. Per-foot figures are a well-basis bore's own production over its completed length; a lease's "
        "production is never given to one of its bores. Modelled recovery is a research estimate, not reserves; "
        "a weak fit is left out of the decline and recovery figures.",
    }


def operators(wells: list[dict]) -> dict:
    """The scene's wells by the operator number (P-5) their lease reports under now: counts, completion years,
    landing units, and the oil and condensate of their leases, each lease summed once. Numbers only, never a name."""
    by: dict = {}
    for w in wells:
        mon = _mon(w)
        nos = mon.get("operators_now") or []
        for no in nos:
            g = by.setdefault(no, {"wells": [], "leases": set()})
            g["wells"].append(w)
            for L in mon.get("leases") or []:
                if L.get("operator_no") == no:
                    g["leases"].add(L["lease"])
    out = {}
    for no, g in by.items():
        ws = g["wells"]
        tot = [0, 0, 0, 0]
        for k in sorted(g["leases"]):
            t = lease_total(k)
            if t:
                tot = [a + b for a, b in zip(tot, t)]
        own = [w for w in ws if _mon(w).get("basis") == "well" and w.get("horizontal")]
        per = [((_mon(w).get("metrics") or {}).get("per_1000_ft") or {}).get("first_12_liquids_bbl") for w in own]
        years: dict = {}
        units: dict = {}
        for w in ws:
            y = _year((w.get("dates") or {}).get("completed"))
            if y:
                years[y] = years.get(y, 0) + 1
            u = (w.get("landing") or {}).get("unit")
            if u:
                units[u] = units.get(u, 0) + 1
        out[no] = {
            "operator_no": no,
            "wells": len(ws),
            "horizontal": sum(1 for w in ws if w.get("horizontal")),
            "under_property": sum(1 for w in ws if ((w.get("relation") or {}).get("path_under_property_plan_ft")
                                                    or 0) > 0),
            "leases": len(g["leases"]),
            "leases_liquids_bbl": tot[0] + tot[2],
            "leases_gas_mcf": tot[1] + tot[3],
            "completed_by_year": dict(sorted(years.items())),
            "landing_units": dict(sorted(units.items(), key=lambda kv: -kv[1])),
            "first_12_liquids_per_1000_ft": summary(per),
        }
    rows = sorted(out.values(), key=lambda r: (-r["wells"], r["operator_no"]))
    return {
        "operators": rows,
        "said_as": "The operator number is the one the lease reports under in the newest month held; the well may "
        "have been drilled under another. Lease volumes are each lease's months summed once, never once a well.",
        "is_not": "a name: the Commission's organization report (P-5) lookup gives the name to a person who asks",
        "lookup": "https://webapps2.rrc.texas.gov/EWA/organizationQueryAction.do",
    }


def area_months(wells: list[dict]) -> dict:
    """Each well's monthly oil and condensate and gas, compactly, for colouring by a month: {api: {basis, months:
    [[yyyymm, liquids, gas]]}}. A lease's months are given once, under the first of its bores in the scene, and its
    other bores point to that one."""
    out: dict = {}
    seen: dict = {}
    newest = None
    for w in wells:
        mon = _mon(w)
        if not mon.get("held"):
            continue
        keys = tuple(sorted(L["lease"] for L in mon.get("leases") or []))
        if mon.get("basis") == "lease" and keys in seen:
            out[w["api"]] = {"basis": "lease", "same_as": seen[keys]}
            continue
        s = series(w["api8"])
        if s is None:
            continue
        newest = max(newest or "", s.get("newest_month") or "")
        out[w["api"]] = {"basis": s["basis"], "months": [[m[0], _liquids(m), _gas(m)] for m in s["months"]
                                                          if _liquids(m) or _gas(m)]}
        seen[keys] = w["api"]
    return {"newest_month": newest or None, "wells": out,
            "said_as": "a lease's months are the lease's; its bores share them and are coloured as the lease"}

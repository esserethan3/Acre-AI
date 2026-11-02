"""A county's TWDB groundwater pumpage estimates, looked up at render
time from data/water/gw_pumpage.json (build_gw_pumpage.py): the latest
year's pumping by aquifer and category, and the history of the aquifer
mapped under the parcel.

Pumpage is TWDB's estimate of where groundwater was pumped from an
aquifer in a county in a year. It is not the place of use, not a permit,
not what remains in the aquifer and never a parcel's entitlement. The
site line says so.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "gw_pumpage.json")
LABELS = ("municipal", "manufacturing", "mining", "steam-electric", "irrigation", "livestock")
# the parcel's aquifer names (designations_bulk / gwcontext_bulk spellings) → the report's
ALIASES = {"carrizo": "carrizowilcox", "edwards": "edwardsbfz", "edwardstrinity": "edwardstrinityplateau",
           "huecobolson": "huecomesillabolson", "pecosvalley": "pecos", "edwardstrinityhighplains": "edwardstrinityhighplains"}


@functools.lru_cache(maxsize=1)
def _load() -> tuple[dict, dict]:
    if not os.path.exists(PATH):
        return {"meta": {}, "counties": {}}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    return d, {_k(k): k for k in d.get("counties") or {}}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def _k(name) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def _find(name) -> tuple[str | None, dict | None]:
    d, keys = _load()
    n = keys.get(_k(re.sub(r"(?i)\s+county$", "", str(name or "").strip())))
    return (n, (d.get("counties") or {}).get(n)) if n else (None, None)


def county(name) -> dict | None:
    """{aquifer: {year: [six categories]}} for a county in any spelling, or None."""
    return _find(name)[1]


def aquifer_keys(names) -> set[str]:
    """Report-side keys for the parcel's aquifer names ('Carrizo / Trinity' → {'carrizowilcox', 'trinity'})."""
    out = set()
    for part in re.split(r"\s*/\s*", str(names or "")):
        k = _k(part)
        if k and k != "none":
            out.add(ALIASES.get(k, k))
    return out


def title(aq: str) -> str:
    """'CARRIZO-WILCOX' → 'Carrizo-Wilcox'; 'EDWARDS-BFZ' → 'Edwards-BFZ'; 'OTHER' → 'other aquifers'."""
    if aq == "OTHER":
        return "other aquifers"
    if aq == "UNKNOWN":
        return "aquifer not stated"
    return "-".join(("BFZ" if w == "BFZ" else " ".join(p.capitalize() for p in w.split())) for w in aq.split("-"))


def af(v) -> str:
    return f"{v:,.0f} acre-ft"


def _split(vals: list) -> str:
    tot = sum(vals)
    parts = sorted(((v, l) for v, l in zip(vals, LABELS) if v), reverse=True)
    bits, rest = [], 0
    for v, l in parts:
        if len(bits) < 3 and v >= 0.05 * tot:
            bits.append(f"{l} {af(v)} ({v / tot:.0%})")
        else:
            rest += v
    if rest:
        bits.append(f"the rest {af(rest)}")
    return ", ".join(bits)


def summary(name, aquifers=None) -> dict | None:
    """{"year", "total", "rows": [(aquifer, total, vals, mine)], "mine": [(aquifer, history)]} for the county's latest year."""
    c = county(name)
    if not c:
        return None
    years = sorted({y for a in c.values() for y in a})
    if not years:
        return None
    latest = years[-1]
    mine = aquifer_keys(aquifers)
    rows = []
    for a, hist in c.items():
        v = hist.get(latest)
        if v:
            rows.append((a, sum(v), v, _k(a) in mine))
    rows.sort(key=lambda t: (-t[1], t[0]))
    mine_rows = [(a, {int(y): sum(v) for y, v in hist.items()}) for a, hist in c.items() if _k(a) in mine]
    return {"year": int(latest), "total": sum(t for _, t, _, _ in rows), "rows": rows, "mine": mine_rows, "years": [int(years[0]), int(years[-1])]}


def line(name, aquifers=None) -> str | None:
    s = summary(name, aquifers)
    if not s:
        return None
    m = meta()
    y = s["year"]
    head = f"groundwater pumpage, {_find(name)[0]} County: TWDB estimates {y} pumping at {af(s['total'])}"
    if not s["rows"]:
        head += " — no aquifer row with pumping that year"
    else:
        head += f" from {len(s['rows'])} aquifer{'s' if len(s['rows']) != 1 else ''} — "
        bits = []
        for a, tot, v, is_mine in s["rows"][:4]:
            b = f"{title(a)} {af(tot)}"
            if is_mine or len(s["rows"]) == 1:
                b += f" ({_split(v)})"
            if is_mine:
                b += " [mapped here]"
            bits.append(b)
        if len(s["rows"]) > 4:
            bits.append(f"{len(s['rows']) - 4} more")
        head += "; ".join(bits)
    hist_bits = []
    for a, hist in s["mine"]:
        ys = sorted(hist)
        if len(ys) < 2:
            continue
        peak_y = max(ys, key=lambda k: (hist[k], -k))
        first = ys[0]
        part = f"the {title(a)} row peaked at {af(hist[peak_y])} in {peak_y}" if peak_y != ys[-1] else f"the {title(a)} row's {ys[-1]} figure is its highest"
        part += f"; {first}: {af(hist[first])}"
        if 2000 in hist and first != 2000 and ys[-1] != 2000:
            part += f", 2000: {af(hist[2000])}"
        hist_bits.append(part)
    if hist_bits:
        head += " · " + " · ".join(hist_bits)
    ran = (m.get("report_executed") or {}).get(str(y)) or ""
    ran = ran.split(" ")[0] if ran else ""
    src = f" (TWDB water use survey groundwater pumpage estimates {s['years'][0]}–{s['years'][1]}" + (f", report run {ran}" if ran else "") + (f", read {m['built']}" if m.get("built") else "") + ")"
    return (head + src + " — TWDB's estimate of where groundwater was pumped in the county that year, refreshed periodically; "
            "not where it was used, not a permit, not what remains in the aquifer, and not this parcel's entitlement")

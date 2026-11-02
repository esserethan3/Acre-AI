"""What the samples at a Water Quality Portal station found, looked up at
render time from data/water/wqp_results.json (build_wqp_results.py) by
the station id the monitoring line already cites.

Per characteristic: how many results, how many were non-detects, the
span of sample dates, the latest value with its date and sample
fraction, and the median. A result is what one sample at one station
found on one day — not the water's condition today, not a standard (no
drinking-water limit applies to raw surface water) and never this
parcel's water. The clause says so.
"""
from __future__ import annotations

import functools
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "wqp_results.json")
ORDER = ("Total dissolved solids", "Chloride", "Sulfate", "Nitrate", "Specific conductance", "Arsenic")
SHORT = {"Total dissolved solids": "TDS", "Specific conductance": "specific conductance"}
SHOWN = 4


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "stations": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def station(sid) -> dict | None:
    s = str(sid or "").strip()
    return (_load().get("stations") or {}).get(s) if s else None


def _num(v) -> str:
    v = float(v)
    if v >= 100:
        return f"{v:,.0f}"
    if v >= 1:
        return f"{v:,.1f}".rstrip("0").rstrip(".")
    return f"{v:,.3f}".rstrip("0").rstrip(".")


def clause(sid) -> str:
    """'; samples there found TDS 412 mg/L (2019-06-04, Dissolved; 84 results 1969–2019, median 388) · …' or ''."""
    st = station(sid)
    if not st:
        return ""
    bits = []
    for char in ORDER:
        s = st.get(char)
        if not s or not s.get("n"):
            continue
        name = SHORT.get(char, char.lower())
        span = f"{s['first'][:4]}–{s['last'][:4]}" if s.get("first") and s.get("last") and s["first"][:4] != s["last"][:4] else (s.get("last") or "")[:4]
        det = f", {s['censored']} non-detect{'s' if s['censored'] != 1 else ''}" if s.get("censored") else ""
        bits.append(f"{name} {_num(s['latest'])} {s['unit']} on {s['latest_date']} ({s.get('latest_fraction') or 'fraction unstated'}; "
                    f"{s['n']:,} result{'s' if s['n'] != 1 else ''} {span}, median {_num(s['median'])}{det})")
        if len(bits) >= SHOWN:
            break
    if not bits:
        censored = [c for c in ORDER if (st.get(c) or {}).get("censored")]
        if censored:
            return ("; every result there for " + ", ".join(SHORT.get(c, c.lower()) for c in censored[:3])
                    + " was reported as a non-detect, which is a reporting limit, not a zero"
                    + f" (Water Quality Portal, read {meta().get('built') or '—'})")
        return ""
    more = sum(1 for c in ORDER if (st.get(c) or {}).get("n")) - len(bits)
    return ("; samples there found " + " · ".join(bits) + (f" · {more} more of the screened characteristics" if more > 0 else "")
            + f" (Water Quality Portal results, read {meta().get('built') or '—'})"
            + " — what one sample found on one day at that station, not the water's condition today, not a standard (no drinking-water limit applies to raw surface water) and not this parcel's water")

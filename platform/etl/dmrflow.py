"""Reported discharge at a permitted outfall, looked up at render time from
data/water/dmr_flows.json (build_dmr_flows.py, EPA ECHO discharge
monitoring reports for one federal fiscal year): the mean, range and
count of the permittee's reported average-type flows, the highest
maximum-type reading, and the stated limit on the average base.

A reported flow is what the permittee told its regulator for that period:
not plant capacity, not spare capacity, not a will-serve and not a stream
measurement. The clause says so.
"""
from __future__ import annotations

import functools
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from npdes import npdes_id  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "dmr_flows.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "outfalls": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def flows(number, outfall) -> dict | None:
    """The fiscal year's summary for a permit (seven digits or TX-prefixed) and outfall number, or None."""
    pid = npdes_id(number)
    of = str(outfall or "").strip()
    if not pid or not of:
        return None
    return (_load().get("outfalls") or {}).get(f"{pid}/{of}")


def _mgd(v) -> str:
    return f"{v:,.3g} MGD" if v < 10 else f"{v:,.1f} MGD"


def clause(number, outfall) -> str:
    """'; reported discharge at outfall 001 in federal FY2025 (2024-10-01 to
    2025-09-30): daily-average flow averaged 1.62 MGD over 12 monitoring
    periods (1.31 to 1.95, last period ending 2025-08-31), the permit's limit
    on that base 2.25 MGD, highest daily maximum 3.4 MGD (EPA ECHO discharge
    monitoring reports, read 2026-09-16) — what the permittee reported to
    its regulator, not plant capacity, not spare capacity and not a
    will-serve', or '' when no report is held."""
    s = flows(number, outfall)
    if not s:
        return ""
    m = meta()
    bits = []
    a = s.get("avg")
    if a:
        base = " and ".join(a.get("bases") or ["average"])
        b = (f"{base} flow averaged {_mgd(a['mean_mgd'])} over {a['periods']} monitoring period{'s' if a['periods'] != 1 else ''} "
             f"({_mgd(a['low_mgd'])} to {_mgd(a['high_mgd'])}" + (f", last period ending {a['last_period_end']}" if a.get("last_period_end") else "") + ")")
        if a.get("limit_mgd") is not None:
            b += f", the permit's limit on that base {_mgd(a['limit_mgd'])}"
        bits.append(b)
    x = s.get("max")
    if x:
        bits.append(f"highest maximum-type reading {_mgd(x['highest_mgd'])}" + (f" (period ending {x['period_end']})" if x.get("period_end") else ""))
    if s.get("qualified_values"):
        bits.append(f"{s['qualified_values']} value{'s' if s['qualified_values'] != 1 else ''} qualified by the permittee (estimated or less-than)")
    period = m.get("period") or ""
    when = f"federal FY{m['fiscal_year']}" + (f" ({period.split(' (')[0]})" if period else "") if m.get("fiscal_year") else "the fiscal year read"
    return (f"; reported discharge at outfall {str(outfall).strip()} in {when}: " + ", ".join(bits)
            + f" (EPA ECHO discharge monitoring reports, read {m.get('retrieved') or 'undated'}) — what the permittee reported to its regulator, "
              "not plant capacity, not spare capacity and not a will-serve")

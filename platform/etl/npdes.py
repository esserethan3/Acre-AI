"""Texas NPDES permits with their design flows, looked up at render time by
NPDES id from data/water/npdes_permits.json (build_npdes_permits.py, from
EPA ECHO's ICIS-NPDES tables); joined to TCEQ's outfall layer by the NPDES
number the layer prints (TX + the seven digits).

A design flow is what the facility was permitted for: not spare capacity,
not a will-serve, not a measurement; the actual average flow is the figure
on the permit when it was written. The outfalls line says so. Nothing is
stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "npdes_permits.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {"meta": {}, "permits": {}}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def npdes_id(number) -> str:
    """'0027243' or 'TX0027243' → 'TX0027243'; '' for nothing."""
    s = re.sub(r"[^0-9A-Za-z]", "", str(number or "")).upper()
    if not s:
        return ""
    return s if s.startswith("TX") else "TX" + s.zfill(7)


def permit(number) -> dict | None:
    k = npdes_id(number)
    return (_load().get("permits") or {}).get(k) if k else None


def clause(number) -> str:
    """'; the permit (NPDES TX0027243 …): design flow 2.25 MGD …' or '' when the id is not in the store."""
    p = permit(number)
    if not p:
        return ""
    k = npdes_id(number)
    kind = ", ".join(x for x in (p.get("type_name"), p.get("status_name") or p.get("status"), "POTW" if p.get("potw") else None, "major" if p.get("major") else None) if x)
    flow = []
    if p.get("design_flow_mgd") is not None:
        flow.append(f"design flow {p['design_flow_mgd']:g} MGD")
    if p.get("actual_avg_flow_mgd") is not None:
        flow.append(f"actual average {p['actual_avg_flow_mgd']:g} MGD as recorded on the permit")
    dates = []
    if p.get("issued"):
        dates.append(f"issued {p['issued']}")
    if p.get("expires"):
        dates.append(f"expires {p['expires']}")
    to = f", to {p['receiving_water']}" if p.get("receiving_water") else ""
    body = ("; ".join(flow) if flow else "no design flow recorded") + (f" ({', '.join(dates)})" if dates else "") + to
    return (f"; the permit (NPDES {k}, {kind}): {body} (EPA ECHO ICIS-NPDES, read {meta().get('retrieved') or 'undated'}) — the flow the facility was "
            "permitted for, not spare capacity and not a will-serve")

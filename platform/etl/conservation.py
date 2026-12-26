"""A public water system's TWDB conservation reporting, looked up at render
time from data/water/water_conservation.json (build_water_conservation.py):
the total GPCD the system last reported in its Water Conservation Plan
Annual Report, the five- and ten-year GPCD goals the system set for itself
in its own plan, how many conservation practices it reported implementing,
and which of the four TWDB reports it is required to file.

FOUR QUANTITIES, NEVER MIXED. Reported total GPCD is what the utility said
it used. A five- or ten-year goal is what that utility set for itself. A
regional goal is what a planning group set for it. Planning GPCD is TWDB's
own calculation on a different numerator and a different population. This
clause reports the first two, by system id, and says which is which.

NONE OF THEM IS A LIMIT. A goal is not a cap on production, not a permit
condition and not an entitlement, and a system above its goal is in
violation of nothing. GPCD is municipal per-capita use and says nothing
about what a new industrial load could be served. The clause says so.
Nothing is stamped.
"""
from __future__ import annotations

import functools
import os

import packedrows

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "water_conservation.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    try:
        return packedrows.load(PATH, "requirements", "total_gpcd_reported", "current_goals", "planning_gpcd",
                               "bmps_implemented", "regional_goals", "recommended_projects")
    except (OSError, ValueError):
        return {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _key(pwsid) -> str:
    return str(pwsid or "").strip().upper().replace(" ", "")


def reported(pwsid) -> dict | None:
    """The system's reported-GPCD record, or None."""
    return (_load().get("total_gpcd_reported") or {}).get(_key(pwsid))


def goals(pwsid) -> list:
    """The system's current five- and ten-year goals, or []."""
    return list((_load().get("current_goals") or {}).get(_key(pwsid)) or [])


def requirement(pwsid) -> dict | None:
    return (_load().get("requirements") or {}).get(_key(pwsid))


def bmps(pwsid) -> dict | None:
    return (_load().get("bmps_implemented") or {}).get(_key(pwsid))


def clause(pwsid) -> str:
    """One clause for the water-system line, or "" when nothing is held."""
    d = _load()
    if not d:
        return ""
    rep, gl, req, bm = reported(pwsid), goals(pwsid), requirement(pwsid), bmps(pwsid)
    if not (rep or gl or req):
        return ""
    when = meta().get("retrieved") or "undated"
    bits = []
    if rep and rep.get("years"):
        last = [y for y in rep["years"] if y.get("total_gpcd_reported") is not None]
        if last:
            y = last[-1]
            bits.append(f"reported {y['total_gpcd_reported']} total GPCD for {y['reporting_year']} in its own water "
                        f"conservation plan annual report (self-reported, system input over permanent population over 365)")
            if len(last) > 1:
                f = last[0]
                bits.append(f"{f['reporting_year']}-{y['reporting_year']} reported range "
                            f"{min(x['total_gpcd_reported'] for x in last)}-{max(x['total_gpcd_reported'] for x in last)} GPCD "
                            f"over {len(last)} annual reports")
    if gl:
        gtxt = "; ".join(f"{g['goal_gpcd']} GPCD by {g['goal_year']}" for g in gl if g.get("goal_gpcd") and g.get("goal_year"))
        if gtxt:
            wy = next((g.get("wcp_year") for g in gl if g.get("wcp_year")), None)
            bits.append(f"goals the utility set for ITSELF in its own water conservation plan"
                        + (f" ({wy})" if wy else "") + f": {gtxt} — goals, not limits: no permit, no cap, no entitlement, "
                        "and exceeding one breaches nothing recorded here")
    if bm and bm.get("reports"):
        yrs = sorted({r["reporting_year"] for r in bm["reports"] if r.get("reporting_year")})
        names = sorted({r["bmp"] for r in bm["reports"] if r.get("bmp")})
        if yrs and names:
            bits.append(f"reported {len(names)} distinct conservation practices implemented across annual reports "
                        f"{yrs[0]}-{yrs[-1]} (the workbook holds implemented practices only, so a practice missing from "
                        "the list is unreported, not reported as not done)")
    if req:
        due = req.get("due") or {}
        need = [k for k in ("wcp", "wcp_annual_report", "wla", "wus") if (due.get(k) or {}).get("required")]
        notn = [k for k in ("wcp", "wcp_annual_report", "wla", "wus") if (due.get(k) or {}).get("as_published") and not (due.get(k) or {}).get("required")]
        lbl = {"wcp": "water conservation plan", "wcp_annual_report": "conservation plan annual report",
               "wla": "water loss audit", "wus": "water use survey"}
        if need:
            nxt = "; ".join(f"{lbl[k]} due {due[k]['due']}" for k in need)
            bits.append(f"required to file: {nxt}")
        if notn:
            bits.append("TWDB records " + " and ".join(lbl[k] for k in notn) + " as Not Required for this system, which "
                        "is an answer TWDB published and not a missing date")
    if not bits:
        return ""
    return (f" — conservation reporting: {'; '.join(bits)} (TWDB conservation dashboard workbooks, read {when}) — "
            "municipal per-capita use and the utility's own goals: not a supply, not spare capacity, and nothing about "
            "what a new industrial load could be served")

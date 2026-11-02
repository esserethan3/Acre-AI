"""What was actually pumped from the Edwards Aquifer in a county, read beside
what is authorised there (data/water/eaa_withdrawals.json, built by
build_eaa_withdrawals.py from the Authority's own Hydrologic Data Report).

The register clause (eaaprogram.register_clause) says the pool is issued and
how much of it a county holds. This says how much of that was PUMPED in the
report's data year, by class, and how the county's pumping has run since 1934
— so "issued, not waiting" is read against "and used", which is a different
fact: a county can hold rights it does not draw in a wet year and draw them
all in a dry one.

KEPT APART, EVERY TIME: an authorised volume (the register, read in 2026) and
a discharge (the report's calendar year); measured well discharge and the
classes the Authority ESTIMATES because they need not report; pumping and
springflow, which is the aquifer's own discharge and never a withdrawal.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "eaa_withdrawals.json")


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh) or {}


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _key(s) -> str:
    return re.sub(r"[^a-z]", "", str(s or "").lower().replace("county", ""))


def county(name) -> dict | None:
    """The data year's discharge row for a county, or None where the report
    has no row for it (the Authority's Caldwell County has none)."""
    d = _load()
    rows = d.get("data_year_by_county") or {}
    k = _key(name)
    hit = next((c for c in rows if _key(c) == k), None)
    return dict(rows[hit], county=hit) if hit else None


def history(name) -> dict | None:
    """Table 1's series for a county (thousands of acre-feet, wells+springs),
    for the five counties Table 1 breaks out."""
    d = _load()
    series = d.get("by_county_year_k_af") or {}
    k = _key(name)
    col = next((c for c in ("Uvalde", "Medina", "Bexar", "Comal", "Hays") if _key(c) == k), None)
    if not col or not series:
        return None
    ys = sorted(series)
    vals = {y: series[y][col] for y in ys if col in series[y]}
    if not vals:
        return None
    last = ys[-1]
    recent = [vals[y] for y in ys[-10:]]
    return {"county": col, "first_year": int(ys[0]), "last_year": int(last), "last_k_af": vals[last],
            "ten_year_median_k_af": sorted(recent)[len(recent) // 2],
            "max_k_af": max(vals.values()), "max_year": int(max(vals.items(), key=lambda kv: kv[1])[0])}


def clause(county_name, authorised_af: float | None = None) -> str:
    """The pumped figure beside the authorised one; '' where nothing is held."""
    c = county(county_name)
    m = meta()
    if not c or not m:
        return ""
    y = m.get("data_year")
    measured = c["irrigation"] + c["municipal"] + c["industrial"]
    est = c["domestic_livestock_limited_est"] + c["federal_facilities_est"]
    out = (f". What was PUMPED here in {y}, by the Authority's own Hydrologic Data Report: "
           f"{c['total_wells']:,.0f} acre-feet from wells — measured irrigation {c['irrigation']:,.0f}, "
           f"municipal {c['municipal']:,.0f}, industrial {c['industrial']:,.0f}, and {est:,.0f} the Authority "
           f"ESTIMATES for domestic, livestock, limited-pumping and federal wells that need not report")
    if authorised_af:
        share = c["total_wells"] / authorised_af
        out += (f" — {share:.0%} of the {authorised_af:,.0f} acre-feet the register authorises in this county today, "
                f"a {y} discharge against a register read in {(m.get('retrieved') or '')[:4]}, not one year's "
                f"permitted-versus-pumped")
    if c.get("total_springs"):
        out += (f". Springs discharged a further {c['total_springs']:,.0f} acre-feet here — the aquifer's own "
                f"outflow, not pumping, and never counted as a withdrawal")
    h = history(county_name)
    if h:
        out += (f". Since {h['first_year']} the county's total discharge (wells and springs) peaked at "
                f"{h['max_k_af']:,.1f} thousand acre-feet in {h['max_year']}; {h['last_year']} was "
                f"{h['last_k_af']:,.1f} thousand against a ten-year median of {h['ten_year_median_k_af']:,.1f}")
    out += (f" (EAA Appendix C Hydrologic Data Reports, published {m.get('published')}, read {m.get('retrieved')}). "
            f"A discharge is not a permit, not what remains, and not this parcel's share")
    return out

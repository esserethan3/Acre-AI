"""What a groundwater district itself reports was pumped, beside what it
permits — from data/water/district_production.json (build_district_production.py),
read at render time from parcel.gcd on the groundwater line.

The district's rules say how much a tract MAY produce; the register (where one
is held) says how much is issued; this says how much the district's own annual
report states was actually produced, year by year, and how that sits against
the permitted total the same report prints. Three figures, three words —
permitted, reported, estimated — and the line uses the source's own word for
each.

WHAT IT IS NOT. A district total, over the district's whole area and every
permittee, in the district's own reporting year. Not this parcel's share, not
water available to a buyer, not a sustainable yield, and a permitted total
that exceeds a reported one is a fact about permits and reports, not a stock
of unused water. Exempt wells are outside the reported figure and appear only
where the district publishes its own estimate of them, as an estimate.
"""
from __future__ import annotations

import functools
import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "district_production.json")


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
    s = str(s or "").lower()
    s = re.sub(r"\b(groundwater|underground|water|conservation|district|county|no\.?\s*\d+|the)\b", " ", s)
    return re.sub(r"[^a-z]", "", s)


def district(name) -> str | None:
    """The store's district name for a parcel's gcd spelling, or None."""
    d = _load()
    k = _key(name)
    if not k:
        return None
    for n in (d.get("districts") or {}):
        nk = _key(n)
        if nk == k or (len(k) >= 6 and (k in nk or nk in k)):
            return n
    return None


def series(name) -> dict | None:
    n = district(name)
    if not n:
        return None
    # A row that carries an aquifer (Panhandle's Ogallala and Dockum totals) is that aquifer's, not the District's whole: aquifer_totals().
    obs = [o for o in (_load().get("observations") or []) if o["district"] == n and o["scope"] == "district" and o["category"] == "TOTAL" and not o.get("aquifer")]
    by: dict[int, dict] = {}
    for o in obs:
        by.setdefault(o["year"], {})[o["measure"]] = o
    if not by:
        return None
    return {"district": n, "years": sorted(by), "by_year": by, "info": (_load().get("districts") or {}).get(n) or {}}


def aquifer_totals(name) -> dict | None:
    """The reported-production totals a district prints PER AQUIFER (scope 'district', category 'TOTAL', an aquifer on the row;
    Panhandle's Ogallala and Dockum), each aquifer's years — never summed across aquifers."""
    n = district(name)
    if not n:
        return None
    out: dict[str, dict] = {}
    for o in (_load().get("observations") or []):
        if o["district"] == n and o["scope"] == "district" and o["category"] == "TOTAL" and o.get("aquifer") and o["measure"] == "reported_production_af":
            out.setdefault(o["aquifer"], {})[o["year"]] = o
    return {"district": n, "by_aquifer": {aq: {"years": sorted(by), "by_year": by} for aq, by in out.items()}} if out else None


def _run(rs: list[tuple[int, float]]) -> str:
    vals = sorted(v for _, v in rs)
    hi, lo = max(rs, key=lambda t: t[1]), min(rs, key=lambda t: t[1])
    return f"from {_af(lo[1])} ({lo[0]}) to {_af(hi[1])} ({hi[0]}) acre-feet, median {_af(vals[len(vals) // 2])}"


def aquifer_clause(name) -> str:
    at = aquifer_totals(name)
    if not at:
        return ""
    aqs = at["by_aquifer"]
    last = max(y for a in aqs.values() for y in a["years"])
    latest = [(aq, a["by_year"][last]) for aq, a in aqs.items() if last in a["by_year"]]
    if not latest:
        return ""
    src = latest[0][1].get("source") or {}
    words = " and ".join(f"{_af(o['value_af'])} acre-feet from the {aq}" for aq, o in latest)
    out = f"; by aquifer, the District's own {src.get('title') or 'report'} states {words} produced in {last}"
    runs = [f"{aq} {_run([(y, a['by_year'][y]['value_af']) for y in a['years']])}" for aq, a in aqs.items() if len(a["years"]) >= 3]
    if runs:
        y0 = min(y for a in aqs.values() for y in a["years"])
        out += f" ({y0}–{last}: " + "; ".join(runs) + ")"
    out += " — each an aquifer's District Total as the report prints it, not summed into a whole the report does not print"
    return out


def _af(v) -> str:
    return f"{v:,.0f}" if v is not None else "—"


def county_series(name, county) -> dict | None:
    """The reported production rows the district prints BY COUNTY (scope 'county'; North Plains), for the parcel's county."""
    n = district(name)
    if not n or not county:
        return None
    c = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I).lower()
    obs = [o for o in (_load().get("observations") or []) if o["district"] == n and o["scope"] == "county" and o["measure"] == "reported_production_af" and str(o["category"]).lower() == c]
    if not obs:
        return None
    # Rows without an aquifer (North Plains) are the county's district-regulated production; rows with one (Panhandle) are
    # that aquifer's — grouped by aquifer, never summed across aquifers.
    by = {o["year"]: o for o in obs if not o.get("aquifer")}
    byaq: dict[str, dict[int, dict]] = {}
    for o in obs:
        if o.get("aquifer"):
            byaq.setdefault(o["aquifer"], {})[o["year"]] = o
    return {"district": n, "county": obs[0]["category"], "years": sorted(by), "by_year": by,
            "by_aquifer": {aq: {"years": sorted(b), "by_year": b} for aq, b in byaq.items()} or None}


def county_clause(name, county) -> str:
    cs = county_series(name, county)
    if not cs:
        return ""
    ys, by = cs["years"], cs["by_year"]
    if not ys and cs.get("by_aquifer"):
        aqs = cs["by_aquifer"]
        last = max(y for a in aqs.values() for y in a["years"])
        latest = [(aq, a["by_year"][last]) for aq, a in aqs.items() if last in a["by_year"]]
        o = latest[0][1]
        src = o.get("source") or {}
        words = " and ".join(f"{_af(oo['value_af'])} acre-feet from the {aq}" for aq, oo in latest)
        out = (f"; by county and aquifer, the District's own {src.get('title') or 'report'} states {words} reported produced in {cs['county']} County in {last} "
               f"(the District's part of the county; {o.get('method', 'as reported').split(' (')[0]})")
        runs = [f"{aq} {_run([(y, a['by_year'][y]['value_af']) for y in a['years']])}" for aq, a in aqs.items() if len(a["years"]) >= 3]
        if runs:
            y0 = min(y for a in aqs.values() for y in a["years"])
            out += f"; {y0}–{last}: " + "; ".join(runs)
        return out
    if not ys:
        return ""
    last = ys[-1]
    o = by[last]
    src = o.get("source") or {}
    out = (f"; by county, the District's own {src.get('title') or 'annual report'} states {_af(o['value_af'])} acre-feet reported produced in {cs['county']} County in {last} "
           f"(the District's part of the county; {o.get('method', 'as reported').split(' (')[0]})")
    if len(ys) >= 3:
        rs = [(y, by[y]["value_af"]) for y in ys]
        vals = sorted(v for _, v in rs)
        hi, lo = max(rs, key=lambda t: t[1]), min(rs, key=lambda t: t[1])
        out += f"; {ys[0]}–{ys[-1]} ran from {_af(lo[1])} ({lo[0]}) to {_af(hi[1])} ({hi[0]}) acre-feet, median {_af(vals[len(vals) // 2])}"
    rest = [(y, by[y]) for y in ys[-3:] if by[y].get("restatements")]
    if rest:
        y, r = rest[-1]
        out += f"; {y}'s county figure was printed differently in an earlier report ({_af(r['restatements'][0]['value_af'])})"
    return out


def clause(name, county=None) -> str:
    """'' where nothing is held for this district; with the parcel's county, the county's own rows where the district prints them."""
    s = series(name)
    if not s:
        return ""
    by, ys = s["by_year"], s["years"]
    last = ys[-1]
    # A year still receiving reports (the dashboard's current year) is not the headline; the last complete year is.
    partial = (by[last].get("reported_production_af") or {}).get("partial_year")
    if partial and len(ys) >= 2:
        sofar = by[last]["reported_production_af"]
        last = ys[-2]
    else:
        sofar = None
    rep = (by[last].get("reported_production_af") or {})
    perm = (by[last].get("permitted_af") or {})
    m = meta()
    if not rep:
        # A district whose report prints only the year's permit approvals (Reeves): the allotted volumes are an
        # allocation made that year, said to be one, and never read as production or as water available.
        ap = by[last].get("permits_approved_af")
        if not ap:
            return ""
        src = ap.get("source") or {}
        cats = [o for o in _load().get("observations") or []
                if o["district"] == s["district"] and o["year"] == last and o["measure"] == "permits_approved_af" and o["category"] != "TOTAL"]
        words = "; ".join(f"{o['category'].split(' (')[0]}: {o.get('permits')} approved, {_af(o['value_af'])} acre-feet allotted" for o in cats)
        out = (f"; the district's own {src.get('title') or 'annual report'} states that in {last} it approved {ap.get('permits')} permits allotting "
               f"{_af(ap['value_af'])} acre-feet ({words})")
        if ap.get("drilling_permits_approved"):
            out += f", and {ap['drilling_permits_approved']} drilling permits"
        wr = ap.get("wells_registered")
        if wr:
            out += f"; {wr['total']} wells were registered in {wr['year']} ({wr['exempt']} exempt, {wr['non_exempt']} non-exempt)"
        out += (f" (district report read {m.get('retrieved')}). Volumes allotted under a year's approvals are an allocation made that year — not the register's "
                f"permitted total, not what was pumped, and not water available to a buyer; the report prints no production figure")
        return out
    src = rep.get("source") or {}
    title = src.get("title") or "its annual report"
    period = rep.get("period") or "calendar year"
    out = (f"; the district's own {title} states {_af(rep['value_af'])} acre-feet produced in {last} "
           f"({rep.get('method') or 'as reported'}, {period}, district-wide)")
    if sofar:
        out += f"; {ys[-1]} stands at {_af(sofar['value_af'])} acre-feet so far, with reports still arriving"
    if perm and perm.get("value_af"):
        out += (f" against {_af(perm['value_af'])} acre-feet permitted the same year — {rep['value_af'] / perm['value_af']:.0%} of the "
                f"permitted total, which is a fact about permits and reports, not unused water")
    elif ys and any(by[y].get("permitted_af") for y in ys):
        py = max(y for y in ys if by[y].get("permitted_af"))
        out += f" (the latest permitted total the district prints is {py}'s, {_af(by[py]['permitted_af']['value_af'])} acre-feet)"
    # The run of years, as the district printed them.
    rs = [(y, by[y]["reported_production_af"]["value_af"]) for y in ys if by[y].get("reported_production_af") and not by[y]["reported_production_af"].get("partial_year")]
    if len(rs) >= 3:
        vals = [v for _, v in rs]
        hi = max(rs, key=lambda t: t[1])
        lo = min(rs, key=lambda t: t[1])
        out += (f"; reported production {rs[0][0]}–{rs[-1][0]} ran from {_af(lo[1])} ({lo[0]}) to {_af(hi[1])} ({hi[0]}) acre-feet, "
                f"median {_af(sorted(vals)[len(vals) // 2])}")
    # Exempt-use estimate, where the district publishes one for the latest year.
    est = by[last].get("estimated_exempt_use_af")
    if est:
        out += (f"; exempt wells the district does not meter it ESTIMATES at {_af(est['value_af'])} acre-feet "
                f"({est.get('exempt_wells') or '?'} registered exempt wells, a per-capita factor, not a measurement)")
    # Restatements the store carries for the latest years.
    rest = [(y, by[y]["reported_production_af"]) for y in ys[-3:] if (by[y].get("reported_production_af") or {}).get("restatements")]
    if rest:
        y, o = rest[-1]
        prev = o["restatements"][0]["value_af"]
        out += f"; {y}'s figure was restated (an earlier report printed {_af(prev)})"
    out += aquifer_clause(name)
    out += county_clause(name, county)
    out += (f" (district report read {m.get('retrieved')}). A district total is not this parcel's share, not water available "
            f"to a buyer and not a sustainable yield; exempt wells sit outside the reported figure"
            + ("; a county row is the District's part of that county, not the county's whole" if county_series(name, county) else ""))
    return out

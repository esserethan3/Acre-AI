"""Oilfield water quality around a tract — the `oilfield_water_quality` site line, read at render time.

    cases     the groundwater contamination cases the Railroad Commission reported to the Texas Groundwater Protection
              Committee (gwcontam.within_radius over data/water/gw_contamination.json, agency RRC) within 1 and 2 mi:
              how many, how many active, the nearest with its file number, what was found and its status, and how many
              name a brine constituent (chloride, sodium chloride, salt, TDS) or a hydrocarbon (TPH, BTEX, benzene,
              crude, condensate, PSH) among what was found — counted from the case's own words, never a finding
    permits   TCEQ-mapped wastewater outfalls within 5 mi (outfalls.within_radius) whose ICIS-NPDES record carries one of
              the four oil and gas SIC codes EPA named for its review of produced-water discharges — 1311, 1381, 1382,
              1389 (data/water/npdes_sics.json, build_npdes_sics.py) — joined on the NPDES id alone

WHY A ROW OF ITS OWN AND NOT A CLAUSE ON THE CONTAMINATION AND OUTFALL ROWS. The plan put both there. The developer
presentation (portal/present.py) leaves any sentence naming an oil or gas subject out whole, so a Railroad Commission
clause on the contamination row would take the TCEQ cases out of the presentation with it, and an oil and gas flag on
the outfall row would take the outfall. Here the oilfield reading stands apart and the presentation drops only it.

WHAT IT IS NOT. A case is an agency file about a site on a date, not a measurement under this parcel; an inactive case
is closed or no longer reported, not shown clean. A SIC code is the permit record's class of facility, not a finding
that it discharges produced water, and says nothing of volume or quality. The operator is never carried, and the
permittee is left to the outfall row. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwcontam                                                            # noqa: E402
import npdes                                                               # noqa: E402
import outfalls                                                            # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SICS = os.path.join(ROOT, "data", "water", "npdes_sics.json")
CASE_RADIUS_M = 2 * MILE_M
PERMIT_RADIUS_M = 5 * MILE_M
AGENCY = "RRC"
# what a case's own description names; counted, never read as a finding
BRINE = re.compile(r"chlorid|\bnacl\b|\bsalt|\bbrine\b|\btds\b|\bcl\b|produced water", re.I)
HYDROCARBON = re.compile(r"\btph\b|\bbtex\b|\bpsh\b|benzen|\bcrude\b|condensate|hydrocarbon|natural gas|\blnapl\b|\bpah\b|"
                         r"tou?lu?ene|xylene", re.I)


@functools.lru_cache(maxsize=1)
def _sics():
    """(meta, {npdes id: [[sic, description, primary]] carrying an oil and gas code}); ({}, {}) without the store."""
    if not os.path.exists(SICS):
        return {}, {}
    with open(SICS, encoding="utf-8") as fh:
        d = json.load(fh) or {}
    m = d.get("meta") or {}
    codes = m.get("oil_and_gas_codes") or {}
    og = {pid: [c for c in v if c[0] in codes] for pid, v in (d.get("permits") or {}).items()}
    return m, {k: v for k, v in og.items() if v}


@functools.lru_cache(maxsize=1)
def _counties():
    """({county: RRC-reported cases}, {county: TCEQ-mapped outfalls under an oil and gas code}) — where an absence is
    worth saying."""
    _m, pts, _g = gwcontam._load()
    cases: dict = {}
    for c in pts:
        if c.get("agency") == AGENCY and c.get("county"):
            cases[c["county"]] = cases.get(c["county"], 0) + 1
    og = _sics()[1]
    perms: dict = {}
    for o in outfalls._load()[1]:
        if npdes.npdes_id(o.get("npdes")) in og and o.get("county"):
            k = str(o["county"]).title()
            perms[k] = perms.get(k, 0) + 1
    return cases, perms


def reload() -> None:
    _sics.cache_clear()
    _counties.cache_clear()


def meta() -> dict:
    return _sics()[0]


def _county(c) -> str | None:
    s = re.sub(r"(?i)\s+county$", "", str(c or "").strip())
    return s if s and s.upper() != "NONE" else None


def _key(name) -> str:
    """A county on its letters alone: the stores keep "Dewitt", "Mcmullen" and "Mclennan", a parcel the county
    boundaries' "DeWitt", "McMullen" and "McLennan" (2026-11-16)."""
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def _count(n: int) -> str:
    return f"{n:,}" if n else "none"


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / MILE_M:,.1f} mi"


def rrc_cases(lat, lon, radius_m: float = CASE_RADIUS_M) -> dict | None:
    near = gwcontam.within_radius(lat, lon, radius_m)
    if near is None:
        return None
    near = [(c, d) for c, d in near if c.get("agency") == AGENCY]
    what = [str(c.get("contamination") or "") for c, _d in near]
    return {"n": len(near), "within_1mi": sum(1 for _c, d in near if d < MILE_M),
            "active": sum(1 for c, _d in near if c.get("active")),
            "brine": sum(1 for w in what if BRINE.search(w)), "hydrocarbon": sum(1 for w in what if HYDROCARBON.search(w)),
            "nearest": {"case": near[0][0], "m": round(near[0][1], 1)} if near else None, "searched_m": radius_m}


def og_permits(lat, lon, radius_m: float = PERMIT_RADIUS_M) -> dict | None:
    """The TCEQ-mapped outfalls within the radius whose permit's ICIS-NPDES record carries an oil and gas code, one entry
    per permit at its nearest outfall; None without either store or a usable point."""
    m, og = _sics()
    if not m:
        return None
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not outfalls._load()[1]:
        return None
    seen: dict = {}
    for o, d in outfalls.within_radius(lat, lon, radius_m):
        k = npdes.npdes_id(o.get("npdes"))
        if k in og and k not in seen:
            seen[k] = {"outfall": o, "npdes_id": k, "codes": og[k], "m": round(d, 1)}
    hits = sorted(seen.values(), key=lambda h: h["m"])
    return {"n": len(hits), "nearest": hits[0] if hits else None, "searched_m": radius_m}


def clause(lat, lon, county=None) -> str | None:
    """The oilfield_water_quality sentence, or None: without either store, without a point, or where neither a case nor
    a permit is near and the county holds none of either (an absence is said only where the county has the subject)."""
    if lat is None or lon is None:
        return None
    cases, perms = rrc_cases(lat, lon), og_permits(lat, lon)
    if cases is None and perms is None:
        return None
    cty = _county(county)
    where = f" of the centroid{' in ' + cty + ' County' if cty else ''}"
    in_cases, in_perms = _counties()
    k = _key(cty)
    c_cty = sum(n for c, n in in_cases.items() if k and _key(c) == k)
    p_cty = sum(n for c, n in in_perms.items() if k and _key(c) == k)
    bits = []
    if cases and cases["n"]:
        c, m = cases["nearest"]["case"], cases["nearest"]["m"]
        found = str(c.get("contamination") or "").strip()
        b = (f"{cases['n']:,} groundwater contamination case{'s' if cases['n'] != 1 else ''} the Railroad Commission reported within "
             f"2 mi{where} ({_count(cases['within_1mi'])} within 1 mi, {_count(cases['active'])} active); nearest {_dist(m)}, "
             + (f"file {c['file_no']}, " if c.get("file_no") else "")
             + (f"{found}, " if found else "what was found not stated, ")
             + ("active" if c.get("active") else "inactive"))
        tags = []
        if cases["brine"]:
            tags.append(f"{cases['brine']:,} name{'s' if cases['brine'] == 1 else ''} a brine constituent (chloride, salt or TDS)")
        if cases["hydrocarbon"]:
            n = cases["hydrocarbon"]
            verb = "" if tags else f" name{'s' if n == 1 else ''}"
            tags.append(f"{n:,}{verb} a hydrocarbon (TPH, BTEX, benzene, crude or condensate)")
        if tags:
            b += "; " + " and ".join(tags) + " among what was found — the file's own words, counted, not a finding"
        bits.append(b)
    elif cases is not None and (c_cty or p_cty):
        bits.append(f"no groundwater contamination case the Railroad Commission reported within 2 mi{where}"
                    + (f" (the county holds {c_cty:,})" if c_cty else ""))
    if perms and perms["n"]:
        h = perms["nearest"]
        o = h["outfall"]
        codes = ", ".join(f"SIC {s} {desc.lower()}" for s, desc, _p in h["codes"])
        detail = [f"NPDES {h['npdes_id']}", codes, outfalls.dtype_name(o.get("dtype"))]
        if o.get("status"):
            detail.append(f"status {o['status']}")
        bits.append(f"{perms['n']:,} TCEQ-mapped discharge permit{'s' if perms['n'] != 1 else ''} within 5 mi whose ICIS-NPDES record "
                    f"carries an oil and gas industry code; nearest {_dist(h['m'])} ({'; '.join(detail)}) — the record's class of "
                    "facility, not a finding that it discharges produced water")
    elif perms is not None and (c_cty or p_cty):
        bits.append("no TCEQ-mapped discharge permit within 5 mi whose ICIS-NPDES record carries an oil and gas industry code"
                    + (f" (the county holds {p_cty:,} such outfall{'s' if p_cty != 1 else ''})" if p_cty else ""))
    if not bits:
        return None
    gm = gwcontam.meta()
    sm = meta()
    return ("oilfield water quality: " + "; ".join(bits)
            + f" (Texas Groundwater Protection Committee cases as of {gm.get('active_as_of') or 'the latest report'}, TCEQ viewer read "
            f"{gm.get('retrieved') or 'undated'}; EPA ICIS-NPDES SIC table read {sm.get('retrieved') or 'undated'}, the four codes EPA named "
            "for its review of produced-water discharges) — a case is an agency file about a site on a date, not a measurement under "
            "this parcel, and an inactive case is closed or no longer reported, not shown clean")

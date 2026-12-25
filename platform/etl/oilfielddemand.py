"""Oilfield water demand in a county — the `oilfield_demand` site line, read at render time from stores already held.

    pumpage    TWDB's mining pumpage estimate by aquifer and year (gwpumpage.py over data/water/gw_pumpage.json,
               category index 2, 1980 onward): the latest year and the aquifers it came from, ten years earlier, and
               the peak year
    sources    the water use survey's mining total for the latest year and its split into groundwater, surface water
               and reuse (wateruse.sources over data/water/water_use_sources.json), and mining's share of the county's
               use — reuse in an oil county is largely produced water recycled for fracs. The split of the oil and gas
               part is TWDB's one ratio for each play (wateruse.SPLIT_BY_PLAY), so the line says it was not measured in
               the county, and in how many others it stands the same
    plan       the 2027 State Water Plan workbook's mining water user groups in the county: demand and identified need,
               2030 and 2080 (waterplan.type_in_county over data/water/swp_2027.json)
    mag        the modeled available groundwater of the aquifers mining drew from that year, as a planning quantity
               (mag.summary over data/mag/mag_2021.csv)

WHAT IT IS NOT. TWDB's mining category is an estimate and covers more than oil and gas: sand, gravel, frac sand,
quarrying and other mining sit in it with drilling and completions. Pumpage is where groundwater was pumped, not where
it was used. The plan's demand is a projection and its need a planning gap, not a shortage. The MAG is the amount the
joint planning process says can be produced while meeting the desired future condition — not an allocation, a permit or
water available to this parcel. Nothing is stamped and nothing feeds the Readiness Water score: that score is about
supplying development, and this line is about who else draws on the same water.
"""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwpumpage                                                           # noqa: E402
import mag                                                                 # noqa: E402
import oilfieldsupply                                                      # noqa: E402
import waterplan                                                           # noqa: E402
import wateruse                                                            # noqa: E402

MINING = gwpumpage.LABELS.index("mining")
# the pumpage report's aquifer names that MAG's vocabulary spells another way (mag.keys reads the rest)
MAG_NAME = {"PECOS": "Pecos Valley", "EDWARDS-TRINITY-HIGH PLAINS": "Edwards-Trinity (High Plains)"}
NOT_AN_AQUIFER = ("OTHER", "UNKNOWN")


def _county(c) -> str | None:
    s = re.sub(r"(?i)\s+county$", "", str(c or "").strip())
    return s if s and s.upper() != "NONE" else None


def _af(v: float) -> str:
    return f"{v:,.0f} acre-ft"


def pumpage(county) -> dict | None:
    """{"by_year": {year: af}, "latest", "peak", "earlier", "aquifers": [(aquifer, af)] for the latest year} of mining
    pumpage, or None where TWDB reports none in any year."""
    c = gwpumpage.county(county)
    if not c:
        return None
    by_year: dict = {}
    for _aq, hist in c.items():
        for y, v in hist.items():
            by_year[int(y)] = by_year.get(int(y), 0) + (v[MINING] if len(v) > MINING else 0)
    if not any(by_year.values()):
        return None
    latest = max(by_year)
    peak = max(by_year.items(), key=lambda kv: (kv[1], kv[0]))
    earlier = latest - 10 if latest - 10 in by_year else None
    aqs = sorted(((a, h.get(str(latest), [0] * 6)[MINING]) for a, h in c.items()), key=lambda t: (-t[1], t[0]))
    return {"by_year": by_year, "latest": (latest, by_year[latest]), "peak": peak,
            "earlier": (earlier, by_year[earlier]) if earlier else None, "aquifers": [t for t in aqs if t[1] > 0]}


def sources(county) -> dict | None:
    """The latest survey year's mining use [total, groundwater, surface water, reuse] and the county's total use."""
    s = wateruse.sources(county)
    if not s:
        return None
    year = max(s)
    rec = s[year]
    mine = rec.get("mining")
    if not mine or not mine[0]:
        return None
    total = sum(v[0] for k, v in rec.items() if k != "population")
    return {"year": year, "mining": mine, "county_total": total}


def plan(county) -> dict | None:
    return waterplan.type_in_county(county, "Mining", "2027")


def mag_for(county, aquifers) -> list:
    """[(MAG group, first decade, af, constant)] for the aquifer groups mining drew from, by the MAG table's own keys."""
    s = mag.summary(county)
    if not s:
        return []
    want = set()
    for a, _v in aquifers:
        if a not in NOT_AN_AQUIFER:
            want |= mag.keys(MAG_NAME.get(a, a))
    out = []
    for g in s.get("aquifers") or []:
        if want & set(g.get("keys") or ()):
            out.append((g["group"], g["first_year"], g["first_af"], g.get("constant")))
    return out


def clause(county) -> str | None:
    """The oilfield_demand sentence for a county, or None: where TWDB holds no driller's report filed for rig or
    fracking supply naming the county (the store's own evidence that oilfield water was sought there — in the Hill
    Country TWDB's mining category is quarrying, and a line headed "oilfield" would misname it), or where TWDB reports
    no mining water in any of the three series."""
    cty = _county(county)
    if not cty or not oilfieldsupply.county_total(cty):
        return None
    p, s, pl = pumpage(cty), sources(cty), plan(cty)
    if not p and not s and not (pl and any(pl["demand"].values())):
        return None
    bits = []
    if p:
        y, v = p["latest"]
        b = f"TWDB estimates mining pumped {_af(v)} of groundwater in {y}"
        if p["aquifers"]:
            b += " (" + ", ".join(f"{MAG_NAME.get(a) or gwpumpage.title(a)} {_af(x)}" for a, x in p["aquifers"][:3]) + ")"
        if p["earlier"]:
            b += f", against {_af(p['earlier'][1])} in {p['earlier'][0]}"
        if p["peak"][0] != y and p["peak"][1] > 0:
            b += f"; the peak was {_af(p['peak'][1])} in {p['peak'][0]}"
        bits.append(b)
    if s:
        tot, gw, sw, ru = s["mining"][:4]
        share = f", {tot / s['county_total']:.0%} of the county's water use that year" if s["county_total"] else ""
        b = (f"the water use survey puts mining's {s['year']} use at {_af(tot)}{share}: {gw / tot:.0%} groundwater, "
             f"{sw / tot:.0%} surface water, {ru / tot:.0%} reuse")
        if ru:
            b += f" ({_af(ru)}; reuse is water used again after treatment, not a new supply, and the survey does not say whose water it was)"
        if wateruse.split(s["mining"]):
            n = wateruse.alike(cty)
            b += ("; TWDB splits the oil and gas part by one ratio for each play, not by a measurement in the county"
                  + (f", and {n} other counties carry this same split" if n >= wateruse.ALIKE else ""))
        bits.append(b)
    if pl and any(pl["demand"].values()):
        d, n = pl["demand"], pl["need"]
        b = (f"the 2027 plan's mining water user group{'s' if len(pl['groups']) != 1 else ''} ({', '.join(pl['groups'])}) "
             f"project{'s' if len(pl['groups']) == 1 else ''} demand of {_af(d.get('2030', 0.0))}/yr in 2030 and {_af(d.get('2080', 0.0))}/yr in 2080")
        b += (f", with an identified need of {_af(n.get('2030', 0.0))} and {_af(n.get('2080', 0.0))}"
              if n.get("2030") or n.get("2080") else ", with no identified need — existing supply meets it in every decade under the plan's drought assumptions")
        bits.append(b)
    mg = mag_for(cty, p["aquifers"] if p else [])
    if mg:
        bits.append("modeled available groundwater (2021 joint planning) for the aquifers mining drew from: "
                    + ", ".join(f"{g} {_af(v)}/yr from {yr}" + ("" if const else ", changing by decade") for g, yr, v, const in mg))
    pm, um = gwpumpage.meta(), wateruse.sources_meta()
    n = sum(oilfieldsupply.county_total(cty).values())
    return (f"oilfield demand, {cty} County ({n:,} driller's report{'s' if n != 1 else ''} filed for rig or fracking supply name the county; "
            "the figures below are TWDB's mining category): " + "; ".join(bits)
            + f" (TWDB historical groundwater pumpage, built {pm.get('built') or 'undated'}; water use survey county report with reuse, "
            f"built {um.get('built') or 'undated'}; 2027 State Water Plan workbook; MAG 2021) — TWDB's mining category is an estimate "
            "that covers frac sand, sand, gravel and quarrying as well as oil and gas; pumpage is where water was pumped, not where it "
            "was used; the plan's demand is a projection and the MAG a planning quantity, not an allocation or water available to "
            "this parcel")

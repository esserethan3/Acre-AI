#!/usr/bin/env python3
"""
costs — the Development Cost Estimator and the Residual Land Value calculator.

    Estimated site basis: $34.2M–$48.7M
    Maximum land basis (residual): $61M–$118M, $150k–$290k an acre

Every site gets a preliminary development budget from the fields the passes
stamped — acreage, tree cover, grade, the nearest road and highway, the
nearest HV line and its class, the water and sewer CCNs, wetlands, critical
habitat, the open-space rollback — priced with the planning allowances in
data/costs/assumptions.yaml, each a low and a high. The residual works the
other way: the finished program's value less the vertical build, the site
work and the developer's margin is the most the land can cost.

Every line names its basis; an input the passes did not measure widens the
range instead of picking a number, and the totals say what they leave out.
Nothing here is a bid: the memo prints the assumptions file's version beside
the figures.
"""
from __future__ import annotations
import math, os
import ccnprovider
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASSUMPTIONS = os.path.join(ROOT, "data", "costs", "assumptions.yaml")
MI, FT_PER_M = 1609.344, 3.28084
_cache: dict = {}


def assumptions(path: str | None = None) -> dict:
    p = path or ASSUMPTIONS
    if p not in _cache:
        import yaml
        with open(p, encoding="utf-8") as fh:
            _cache[p] = yaml.safe_load(fh)
    return _cache[p]


def _num(v):
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None


def _named(v) -> bool:
    return bool(v) and str(v).strip().upper() not in ("NONE", "NULL", "")


def _holds(v, what: str) -> str:
    """Who holds the certificate, or each of those that overlap there."""
    xs = ccnprovider.parts(v)
    return f"{ccnprovider.said(v)} {f'each hold a {what} here' if len(xs) > 1 else f'holds the {what}'}"


def _line(key: str, label: str, lo: float, hi: float, basis: str, kind: str = "hard") -> dict:
    return {"key": key, "label": label, "low": round(lo), "high": round(hi), "basis": basis, "kind": kind}


def _money(v: float) -> str:
    if v >= 1e9:
        return f"${v / 1e9:,.2f}B"
    if v >= 1e6:
        return f"${v / 1e6:,.1f}M"
    if v >= 1e3:
        return f"${v / 1e3:,.0f}k"
    return f"${v:,.0f}"


def budget(rec: dict, target: dict, price: dict | None = None, A: dict | None = None) -> dict:
    """The preliminary development budget for `rec` against `target`."""
    A = A or assumptions()
    use = target.get("use") or "data_center"
    if use not in A["developed_share"]:
        use = "industrial"
    acres = _num(rec.get("parcel.gross_acres"))
    if not acres:
        return {"lines": [], "why_none": "no acreage on the roll", "version": A.get("version")}
    load_mw = _num(target.get("load_mw")) or 0.0
    water_afy = _num(target.get("water_afy")) or 0.0
    lines: list[dict] = []; notes: list[str] = []
    ds_lo, ds_hi = A["developed_share"][use]
    dev_lo, dev_hi = acres * ds_lo, acres * ds_hi
    nda = _num(rec.get("geometry.net_developable_acres"))
    if nda is not None and nda < dev_hi:                       # the outline's net developable acres cap the program where they are measured
        dev_hi = nda; dev_lo = min(dev_lo, nda)
        notes.append(f"developed acres capped at the {nda:,.0f} net developable acres measured on the district's outline (floodway, floodplain, wetlands, steep ground and corridors out)")
    # land
    ea = (price or {}).get("estimated_acquisition")
    est = _num(ea.get("value") if isinstance(ea, dict) else ea)
    lv = _num(rec.get("parcel.land_value"))
    floor = float(A["land"].get("min_market_per_acre", 300))
    odd = next((v for v in (est, lv) if v), None)
    if odd and odd / acres < floor:                             # not a market figure: a productivity (ag-use) value, a partial interest or a roll error
        notes.append(f"the land figure on file (${odd:,.0f}, ${odd / acres:,.2f} an acre) is far under any market price for rural Texas land: "
                     "likely a productivity (agricultural-use) value, a partial interest or a roll error, so the budget leaves the land out; "
                     "the total is site work only")
        est = lv = None
    if est:
        lines.append(_line("land", "Land acquisition", est * 0.9, est * 1.2, f"the price card's estimate ({(price or {}).get('provenance') or (price or {}).get('label') or 'assessed comparison'}), ±10–20%", "land"))
    elif lv:
        m_lo, m_hi = A["land"]["assessed_to_market"]
        lines.append(_line("land", "Land acquisition", lv * m_lo, lv * m_hi, f"assessed land value {_money(lv)} × {m_lo}–{m_hi} (a non-disclosure state; no listing or comp on hand)", "land"))
    elif not odd:
        notes.append("no assessed land value on the roll — the budget excludes the land; the total is site work only")
    if lines:
        c_lo, c_hi = A["land"]["closing_pct"]
        lines.append(_line("closing", "Closing, title, survey and legal", lines[0]["low"] * c_lo, lines[0]["high"] * c_hi, f"{c_lo:.0%}–{c_hi:.0%} of the land", "land"))
    rb = _num(rec.get("parcel.rollback_est"))
    if rb and str(rec.get("parcel.special_appraisal") or "").lower() == "open-space":
        lines.append(_line("rollback", "Open-space rollback tax", rb, rb, "three years' difference plus interest, estimated at today's values (Tax Code 23.55); the district bills the actual", "land"))
    if dev_hi > 0:
        # clearing
        trees = _num(rec.get("parcel.tree_pct"))
        if trees is None:
            cl = A["clearing_per_acre"]; lo, hi = cl["open"][0], cl["wooded"][1]; basis = "tree cover unmeasured — open to wooded"
            notes.append("tree cover unmeasured (no land-cover pass here) — clearing spans open to wooded")
        else:
            k = "wooded" if trees >= 50 else "mixed" if trees >= 20 else "open"; lo, hi = A["clearing_per_acre"][k]; basis = f"{trees:.0f}% tree cover (NLCD) — {k}"
        lines.append(_line("clearing", "Clearing and grubbing", dev_lo * lo, dev_hi * hi, f"{basis}, on {dev_lo:,.0f}–{dev_hi:,.0f} developed acres"))
        # grading
        slope = _num(rec.get("parcel.dem_slope_pct"))
        if slope is None:
            slope = _num(rec.get("parcel.avg_slope_pct"))
        if slope is None:
            g = A["grading_per_acre"]; lo, hi = g["gentle"][0], g["moderate"][1]; basis = "grade unmeasured — gentle to moderate"
            notes.append("grade unmeasured (no terrain pass here) — grading spans gentle to moderate")
        else:
            k = "flat" if slope < 2 else "gentle" if slope < 5 else "moderate" if slope < 8 else "steep"; lo, hi = A["grading_per_acre"][k]; basis = f"mean grade {slope:.1f}% (3DEP) — {k}"
        lines.append(_line("grading", "Grading, cut and fill", dev_lo * lo, dev_hi * hi, f"{basis}, on the developed acres"))
        # drainage
        d_lo, d_hi = A["drainage_per_developed_acre"]
        lines.append(_line("drainage", "Drainage and detention", dev_lo * d_lo, dev_hi * d_hi, "detention and conveyance per developed acre"))
    # access
    road_m = _num(rec.get("parcel.nearest_road_m"))
    r_lo, r_hi = A["access_road_per_lf"]
    if road_m is None:
        notes.append("nearest public road unmeasured — no access road in the budget")
    elif road_m > 30:
        lf = road_m * FT_PER_M
        lines.append(_line("access", "Access road to the nearest public road", lf * r_lo, lf * r_hi, f"{road_m:,.0f} m ({lf:,.0f} lf) from the centroid to {rec.get('parcel.nearest_road') or 'the nearest mapped road'} — centroid distance, not frontage"))
    hw = _num(rec.get("parcel.highway_m"))
    dw_lo, dw_hi = A["driveway_and_turn_lanes"]
    if hw is not None and hw <= 400:
        lines.append(_line("driveway", "Driveway permit and turn lanes", dw_lo, dw_hi, f"state highway {hw:,.0f} m off — a TxDOT access permit"))
    elif road_m is not None:
        lines.append(_line("driveway", "Driveway and county road improvements", dw_lo * 0.3, dw_hi * 0.5, "county road frontage — culverts, apron, sight distance"))
    # power
    if load_mw >= 5:
        hv_m = _num(rec.get("parcel.grid_hv_m")); kv = _num(rec.get("parcel.grid_hv_kv")) or 0.0
        cls = "345" if (load_mw >= 150 or kv >= 300) else "138" if (load_mw >= 20 or kv >= 100) else "69"
        t_lo, t_hi = A["transmission_line_per_mile"][cls]
        if hv_m is None:
            notes.append("no HV line distance on record — the transmission line is not in the budget")
        else:
            miles = max(0.1, hv_m / MI)
            lines.append(_line("transmission", f"Transmission tap, {cls} kV class", miles * t_lo, miles * t_hi, f"{miles:.1f} mi to the nearest HV line ({kv:,.0f} kV mapped); a new line at {cls} kV class, straight-line"))
        i_lo, i_hi = A["interconnection_per_mw"]
        lines.append(_line("interconnection", "Interconnection allowance", load_mw * i_lo, load_mw * i_hi, f"{load_mw:,.0f} MW × the customer share of a bay or transformer; the TSP's study sets the real figure"))
    # water
    W = A["water"]
    if water_afy > 0:
        if _named(rec.get("parcel.water_ccn")):
            low, high = W["ccn_extension_allowance"]
            lines.append(_line("water", "Water main extension", low, high,
                               f"{_holds(rec.get('parcel.water_ccn'), 'CCN')} — an extension and capacity allowance; "
                               + ("the providers' will-serves set it"
                                  if len(ccnprovider.parts(rec.get("parcel.water_ccn"))) > 1 else
                                  "the provider's will-serve sets it")))
        else:
            wells = max(1, math.ceil(water_afy / 300.0))
            lines.append(_line("water", "Well field, pumps and storage", wells * W["well_per_300_afy"][0], wells * W["well_per_300_afy"][1], f"no water CCN at the parcel — {wells} well{'s' if wells != 1 else ''} for {water_afy:,.0f} AF/yr, subject to the district"))
        if use in ("data_center", "industrial"):
            lines.append(_line("water_treatment", "On-site water treatment and storage", water_afy * W["treatment_per_afy"][0], water_afy * W["treatment_per_afy"][1], f"{water_afy:,.0f} AF/yr"))
    # wastewater
    WW = A["wastewater"]
    if use != "land":
        if _named(rec.get("parcel.sewer_ccn")):
            low, high = WW["ccn_extension_allowance"]
            lines.append(_line("sewer", "Sewer extension", low, high,
                               f"{_holds(rec.get('parcel.sewer_ccn'), 'sewer CCN')} — an extension allowance"))
        else:
            o_lo, o_hi = WW["onsite_treatment"][use]
            lines.append(_line("sewer", "On-site wastewater treatment", o_lo, o_hi, "no sewer CCN at the parcel — a TPDES-permitted plant or a TLAP"))
    # environmental
    E = A["environmental"]
    wl_m = _num(rec.get("parcel.wetland_m"))
    if wl_m is not None and wl_m == 0:
        wl_ac = min(_num(rec.get("parcel.wetland_acres")) or 5.0, acres * 0.2)
        lines.append(_line("wetlands", "Wetland mitigation", wl_ac * E["wetland_mitigation_per_acre"][0], wl_ac * E["wetland_mitigation_per_acre"][1], f"centroid in a mapped {rec.get('parcel.wetland_type') or 'wetland'} (NWI) — {wl_ac:,.0f} acres at mitigation-bank prices, before a delineation"))
    if _named(rec.get("parcel.critical_habitat")):
        lines.append(_line("habitat", "Section 7 consultation and surveys", E["habitat_consultation"][0], E["habitat_consultation"][1], f"critical habitat for {rec.get('parcel.critical_habitat')}"))
    lines.append(_line("surveys", "Phase I ESA, survey, geotechnical", E["phase_i_and_surveys"][0], E["phase_i_and_surveys"][1], "the diligence every site buys"))
    # soft and contingency on the hard costs
    hard_lo = sum(x["low"] for x in lines if x["kind"] == "hard"); hard_hi = sum(x["high"] for x in lines if x["kind"] == "hard")
    s_lo, s_hi = A["soft_and_contingency_pct"]
    lines.append(_line("soft", "Engineering, permits and contingency", hard_lo * s_lo, hard_hi * s_hi, f"{s_lo:.0%}–{s_hi:.0%} of the hard costs", "soft"))
    land_lo = sum(x["low"] for x in lines if x["kind"] == "land"); land_hi = sum(x["high"] for x in lines if x["kind"] == "land")
    soft_lo = sum(x["low"] for x in lines if x["kind"] == "soft"); soft_hi = sum(x["high"] for x in lines if x["kind"] == "soft")
    tot_lo, tot_hi = land_lo + hard_lo + soft_lo, land_hi + hard_hi + soft_hi
    has_land = any(x["key"] == "land" for x in lines)
    return {"use": use, "acres": acres, "developed_acres": [round(dev_lo), round(dev_hi)], "lines": lines,
            "land": [round(land_lo), round(land_hi)], "hard": [round(hard_lo), round(hard_hi)], "soft": [round(soft_lo), round(soft_hi)],
            "total": [round(tot_lo), round(tot_hi)], "per_acre": [round(tot_lo / acres), round(tot_hi / acres)],
            "label": f"Estimated site basis {_money(tot_lo)}–{_money(tot_hi)}" + ("" if has_land else " (site work only; the land is not priced)"),
            "notes": notes, "version": A.get("version"), "basis": "planning allowances in data/costs/assumptions.yaml — a range, never a bid"}


def residual(rec: dict, target: dict, b: dict, A: dict | None = None) -> dict:
    """The most the land can cost: the finished program's value, less the
    vertical build, the site work and the developer's margin."""
    A = A or assumptions()
    use = b.get("use") or target.get("use") or "data_center"
    acres = _num(rec.get("parcel.gross_acres"))
    if not acres or not b.get("lines"):
        return {"why_none": "no acreage on the roll"}
    R = A["residual"].get(use)
    if not R:
        return {"why_none": "a land hold has no development program to work back from — pick a use"}
    load_mw = _num(target.get("load_mw")) or 0.0
    dev_lo, dev_hi = b["developed_acres"]
    site_lo = b["hard"][0] + b["soft"][0] + sum(x["low"] for x in b["lines"] if x["key"] in ("rollback", "closing"))
    site_hi = b["hard"][1] + b["soft"][1] + sum(x["high"] for x in b["lines"] if x["key"] in ("rollback", "closing"))
    m_lo, m_hi = R["margin_pct"]
    if use == "data_center":
        if load_mw <= 0:
            return {"why_none": "no load in the target — a data center residual needs the megawatts"}
        v_lo, v_hi = load_mw * R["value_per_mw"][0], load_mw * R["value_per_mw"][1]
        c_lo, c_hi = load_mw * R["vertical_per_mw"][0], load_mw * R["vertical_per_mw"][1]
        program = f"{load_mw:,.0f} MW at {_money(R['value_per_mw'][0])}–{_money(R['value_per_mw'][1])} per MW complete" + (
            f", {_money(R['vertical_per_mw'][0])}–{_money(R['vertical_per_mw'][1])} per MW to build" if R["vertical_per_mw"][1] else " as a served site — the land developer's program builds nothing vertical")
    elif use == "industrial":
        sf_lo, sf_hi = dev_lo * 43560 * R["coverage"], dev_hi * 43560 * R["coverage"]
        v_lo, v_hi = sf_lo * R["value_per_sf"][0], sf_hi * R["value_per_sf"][1]
        c_lo, c_hi = sf_lo * R["vertical_per_sf"][0], sf_hi * R["vertical_per_sf"][1]
        program = f"{sf_lo / 1e6:,.2f}–{sf_hi / 1e6:,.2f}M sq ft at {R['coverage']:.0%} coverage of the developed acres, ${R['value_per_sf'][0]}–${R['value_per_sf'][1]}/sf complete, ${R['vertical_per_sf'][0]}–${R['vertical_per_sf'][1]}/sf to build"
    else:
        lots_lo, lots_hi = dev_lo * R["lots_per_acre"][0], dev_hi * R["lots_per_acre"][1]
        v_lo, v_hi = lots_lo * R["finished_lot_value"][0], lots_hi * R["finished_lot_value"][1]
        c_lo, c_hi = lots_lo * R["lot_dev_cost"][0], lots_hi * R["lot_dev_cost"][1]
        program = f"{lots_lo:,.0f}–{lots_hi:,.0f} finished lots at {_money(R['finished_lot_value'][0])}–{_money(R['finished_lot_value'][1])}, {_money(R['lot_dev_cost'][0])}–{_money(R['lot_dev_cost'][1])} each to finish"
    # required return on cost: value = (1 + margin) × (vertical + site + land), so land = value / (1 + margin) − vertical − site.
    # Value and vertical cost move with the market together, so the low case pairs low value with low vertical (and the
    # high site work and margin), the high case the reverse; the central case takes the midpoints.
    v_mid, c_mid, s_mid, m_mid = (v_lo + v_hi) / 2, (c_lo + c_hi) / 2, (site_lo + site_hi) / 2, (m_lo + m_hi) / 2
    r_lo = v_lo / (1 + m_hi) - c_lo - site_hi
    r_mid = v_mid / (1 + m_mid) - c_mid - s_mid
    r_hi = v_hi / (1 + m_lo) - c_hi - site_lo
    land = next((x for x in b["lines"] if x["key"] == "land"), None)
    head = None
    if land:
        head = [round(r_lo - land["high"]), round(r_mid - (land["low"] + land["high"]) / 2), round(r_hi - land["low"])]
    verdict = ("the land's estimate sits inside the residual in every case" if land and land["high"] <= r_lo else
               "the land's estimate sits under the central residual — the program carries it at the price card's figure" if land and (land["low"] + land["high"]) / 2 <= r_mid else
               "the land's estimate exceeds the central residual — the program carries it only in the high case" if land and land["low"] <= r_hi else
               "the land's estimate exceeds the residual in every case — the program does not carry the price" if land else "no land estimate to compare")
    clamp = lambda x: max(0.0, x)
    return {"use": use, "value": [round(v_lo), round(v_hi)], "vertical": [round(c_lo), round(c_hi)], "site": [round(site_lo), round(site_hi)],
            "margin_pct": [m_lo, m_hi], "residual": [round(r_lo), round(r_mid), round(r_hi)], "per_acre": [round(r_lo / acres), round(r_mid / acres), round(r_hi / acres)],
            "headroom": head, "verdict": verdict, "program": program,
            "label": (f"Maximum land basis about {_money(clamp(r_mid))} ({_money(clamp(r_mid / acres))} an acre; {_money(clamp(r_lo))}–{_money(clamp(r_hi))} across the cases)"
                      if r_mid > 0 else f"Maximum land basis: the central case carries no land price ({_money(clamp(r_hi))} in the high case)"),
            "basis": "project value ÷ (1 + required return on cost) − vertical build − site work; the low case pairs the low value with the high site work and margin, the central case the midpoints"}


def budget_text(b: dict) -> list[str]:
    """The budget as sentences for the memo and the text page."""
    if not b.get("lines"):
        return [b.get("why_none") or "no budget"]
    out = [f"{b['label']} on {b['acres']:,.0f} acres ({b['developed_acres'][0]:,}–{b['developed_acres'][1]:,} developed) — {_money(b['per_acre'][0])}–{_money(b['per_acre'][1])} an acre; assumptions {b['version']}."]
    for x in b["lines"]:
        out.append(f"{x['label']}: {_money(x['low'])}–{_money(x['high'])} — {x['basis']}.")
    out.extend(f"Note: {n}." for n in b.get("notes") or [])
    return out

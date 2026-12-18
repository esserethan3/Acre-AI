"""A preliminary feasibility model for a property: the user's own assumptions, worked through stated formulas.

Nothing here supplies a price, a cost, a rate or a revenue. Every money figure is the user's, entered for up to
three scenarios (low, base, high). The property supplies only what its records measure: its acreage by each
measure (the mapped outline's and the appraisal roll's, kept apart, so a price per acre gives two land costs) and
the water demand the user stated (from water_demand.py). A figure whose inputs are missing is not computed, and
the answer says which input it needs. Every result is an estimate of the user's own model: never a valuation, an
appraisal, or a statement that water can be produced or the project built. The formulas come back with it.
"""
from __future__ import annotations

import math

SCENARIOS = ("low", "base", "high")
INPUTS = {   # key: (label, unit)
    "purchase_price": ("Purchase price", "$"),
    "price_per_acre": ("Price per acre", "$/ac"),
    "acquisition_expenses": ("Acquisition expenses", "$"),
    "survey_expenses": ("Survey expenses", "$"),
    "title_expenses": ("Title expenses", "$"),
    "well_drilling": ("Well drilling", "$"),
    "pumping_equipment": ("Pumping equipment", "$"),
    "water_storage": ("Water storage", "$"),
    "pipeline": ("Pipeline construction", "$"),
    "electrical": ("Electrical infrastructure", "$"),
    "roads": ("Road construction", "$"),
    "site_preparation": ("Site preparation", "$"),
    "clearing": ("Clearing", "$"),
    "grading": ("Grading", "$"),
    "permitting": ("Permitting", "$"),
    "contingency_pct": ("Contingency", "% of development"),
    "financing_rate_pct": ("Financing rate", "% a year"),
    "operating_per_year": ("Operating expenses", "$ a year"),
    "revenue_per_year": ("Project revenue", "$ a year"),
    "hold_years": ("Holding period", "years"),
    "discount_rate_pct": ("Discount rate", "% a year"),
    "usable_acres": ("Usable acres", "ac"),
}
ACQUISITION = ("acquisition_expenses", "survey_expenses", "title_expenses")
WATER = ("well_drilling", "pumping_equipment", "water_storage", "pipeline")
SITE = ("electrical", "roads", "site_preparation", "clearing", "grading", "permitting")
LIMITS = {"contingency_pct": 200.0, "financing_rate_pct": 100.0, "discount_rate_pct": 100.0, "hold_years": 50.0}
FORMULAS = [
    "land cost = purchase price, or price per acre × the measure's acres",
    "acquisition total = land cost + acquisition, survey and title expenses",
    "water development = well drilling + pumping equipment + water storage + pipeline, plus their contingency",
    "development total = (water items + electrical, roads, site preparation, clearing, grading, permitting) × "
    "(1 + contingency %)",
    "financing = (acquisition total + development total) × financing rate × holding years (simple interest on the "
    "whole cost for the whole hold: an upper bound)",
    "total project cost = acquisition total + development total + financing",
    "cost per gross acre = total project cost ÷ the measure's acres; per usable acre ÷ the usable acres entered",
    "cost per acre-foot = water development ÷ (demand in acre-feet a year × holding years)",
    "operating total = operating expenses a year × holding years",
    "net cash a year = project revenue − operating expenses",
    "break-even revenue a year = total project cost ÷ holding years + operating expenses",
    "years to recover = total project cost ÷ net cash a year",
    "return on investment = (net cash a year × holding years − total project cost) ÷ total project cost",
    "net present value = − total project cost + Σ net cash a year ÷ (1 + discount rate)^t, t = 1 … holding years",
    "internal rate of return = the rate at which that net present value is nought (found by bisection)",
]
NEVER = ("an estimate of the user's own assumptions: not a valuation, an appraisal, a cost quotation, or a "
         "statement that water can be produced or the project built")


def parse(query: dict) -> tuple[dict, list[str]]:
    """Scenario inputs from query keys like 'base.price_per_acre'; the problems found, said plainly."""
    out: dict = {}
    problems = []
    for key, raw in query.items():
        if "." not in key:
            continue
        sc, name = key.split(".", 1)
        if sc not in SCENARIOS or name not in INPUTS or str(raw).strip() == "":
            continue
        try:
            v = float(str(raw).replace(",", "").replace("$", "").strip())
        except ValueError:
            problems.append(f"{sc} {INPUTS[name][0].lower()} is not a number")
            continue
        if not math.isfinite(v) or v < 0 or v > 1e12 or v > LIMITS.get(name, 1e12):
            problems.append(f"{sc} {INPUTS[name][0].lower()} is out of range")
            continue
        if name == "hold_years" and (v < 1 or v != int(v)):
            problems.append(f"{sc} holding period is a whole number of years, at least one")
            continue
        out.setdefault(sc, {})[name] = v
    return out, problems


def _npv(rate: float, cost: float, cash: float, years: int) -> float:
    return -cost + sum(cash / (1.0 + rate) ** t for t in range(1, years + 1))


def irr(cost: float, cash: float, years: int) -> float | None:
    """The rate at which the net present value is nought, between -99% and 1,000% a year; None when there is none."""
    lo, hi = -0.99, 10.0
    f_lo, f_hi = _npv(lo, cost, cash, years), _npv(hi, cost, cash, years)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2.0
        f_mid = _npv(mid, cost, cash, years)
        if abs(f_mid) < 1e-6:
            break
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return round((lo + hi) / 2.0, 6)


def compute(inp: dict, acres: float | None, water_afy: float | None) -> dict:
    """One scenario on one acreage measure: each figure the inputs permit, and what each missing one needs."""
    g = inp.get
    out: dict = {}
    needs: dict = {}
    land = g("purchase_price")
    ppa = g("price_per_acre")
    if land is None and ppa is not None:
        land = ppa * acres if acres else None
        if land is None:
            needs["land cost"] = "the measure's acres"
    if land is None and "land cost" not in needs:
        needs["land cost"] = "a purchase price or a price per acre"
    out["land_cost"] = land
    out["acquisition_total"] = None if land is None else land + sum(g(k) or 0.0 for k in ACQUISITION)
    cont = (g("contingency_pct") or 0.0) / 100.0
    water = sum(g(k) or 0.0 for k in WATER) * (1.0 + cont)
    site = sum(g(k) or 0.0 for k in SITE) * (1.0 + cont)
    entered = [k for k in WATER + SITE if g(k) is not None]
    out["water_development"] = water if any(g(k) is not None for k in WATER) else None
    out["development_total"] = water + site if entered else None
    if not entered:
        needs["development total"] = "at least one development cost"
    hy = g("hold_years")
    years = int(hy) if hy else None
    cost_base = (out["acquisition_total"] or 0.0) + (out["development_total"] or 0.0)
    if out["acquisition_total"] is None:
        out["financing"] = None
        out["total_project_cost"] = None
        needs["total project cost"] = needs.get("land cost", "a land cost")
    else:
        rate = g("financing_rate_pct")
        out["financing"] = cost_base * rate / 100.0 * years if (rate is not None and years) else None
        if rate is not None and not years:
            needs["financing"] = "a holding period"
        out["total_project_cost"] = cost_base + (out["financing"] or 0.0)
    tot = out["total_project_cost"]
    out["cost_per_gross_acre"] = tot / acres if (tot is not None and acres) else None
    ua = g("usable_acres")
    out["cost_per_usable_acre"] = tot / ua if (tot is not None and ua) else None
    if out["water_development"] is not None and water_afy and years:
        out["water_cost_per_acre_foot"] = out["water_development"] / (water_afy * years)
        out["water_cost_per_thousand_gallons"] = out["water_cost_per_acre_foot"] / 325.85142857
    else:
        out["water_cost_per_acre_foot"] = out["water_cost_per_thousand_gallons"] = None
        if out["water_development"] is not None:
            needs["cost per unit of water"] = "a water demand and a holding period"
    opex, rev = g("operating_per_year"), g("revenue_per_year")
    out["operating_total"] = opex * years if (opex is not None and years) else None
    net = (rev or 0.0) - (opex or 0.0) if rev is not None else None
    out["net_cash_per_year"] = net
    out["break_even_revenue_per_year"] = (tot / years + (opex or 0.0)) if (tot is not None and years) else None
    out["years_to_recover"] = (tot / net) if (tot is not None and net and net > 0) else None
    if tot is not None and net is not None and years:
        out["return_on_investment"] = (net * years - tot) / tot if tot else None
        d = g("discount_rate_pct")
        out["net_present_value"] = _npv(d / 100.0, tot, net, years) if d is not None else None
        if d is None:
            needs["net present value"] = "a discount rate"
        out["internal_rate_of_return"] = irr(tot, net, years) if tot else None
    else:
        out["return_on_investment"] = out["net_present_value"] = out["internal_rate_of_return"] = None
        needs["returns"] = "a project revenue, a holding period and a land cost"
    return {"figures": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out.items()}, "needs": needs}


def sensitivity(inp: dict, acres: float | None, water_afy: float | None) -> list[dict]:
    """Each money input of one scenario moved by ten per cent either way, and what that does to the net present
    value (or, without one, to the total project cost), largest effect first."""
    base = compute(inp, acres, water_afy)["figures"]
    target = "net_present_value" if base.get("net_present_value") is not None else "total_project_cost"
    if base.get(target) is None:
        return []
    rows = []
    for k, v in inp.items():
        if k in ("hold_years", "usable_acres") or not v:
            continue
        lo = compute({**inp, k: v * 0.9}, acres, water_afy)["figures"].get(target)
        hi = compute({**inp, k: v * 1.1}, acres, water_afy)["figures"].get(target)
        if lo is None or hi is None:
            continue
        rows.append({"input": INPUTS[k][0], "key": k, "measure": target, "at_minus_10_pct": round(lo, 2),
                     "at_plus_10_pct": round(hi, 2), "swing": round(abs(hi - lo), 2)})
    return sorted(rows, key=lambda r: -r["swing"])


def model(scenarios: dict, acreage: dict, water_afy: float | None) -> dict:
    """Every scenario entered, on each acreage measure held, with the base scenario's sensitivity."""
    measures = {k: v for k, v in (("mapped", acreage.get("mapped_acres")),
                                  ("appraisal", acreage.get("appraisal_acres"))) if v}
    out = []
    for sc in SCENARIOS:
        if sc not in scenarios:
            continue
        inp = scenarios[sc]
        by = {m: compute(inp, a, water_afy) for m, a in measures.items()} or {"no measure": compute(inp, None,
                                                                                                    water_afy)}
        out.append({"scenario": sc, "inputs": {k: {"value": v, "label": INPUTS[k][0], "unit": INPUTS[k][1],
                                                   "basis": "the user's"} for k, v in inp.items()},
                    "by_measure": by})
    first = "base" if "base" in scenarios else next(iter(scenarios), None)
    m0 = next(iter(measures), None)
    return {"acreage": {"mapped": measures.get("mapped"), "appraisal": measures.get("appraisal"),
                        "basis": "measured (the outline) and reported (the roll)"},
            "water_demand_afy": round(water_afy, 2) if water_afy else None,
            "scenarios": out,
            "sensitivity": {"scenario": first, "measure": m0,
                            "rows": sensitivity(scenarios[first], measures.get(m0) if m0 else None, water_afy)}
            if first else None,
            "formulas": FORMULAS, "inputs": {k: {"label": v[0], "unit": v[1]} for k, v in INPUTS.items()},
            "basis": "estimated", "never": NEVER}

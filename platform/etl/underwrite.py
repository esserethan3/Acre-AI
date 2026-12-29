"""
underwrite — Full Deal Underwriting: every site an investment model.

Two deals, from the site's own record, the Development Cost Estimator's
budget, the price card and the assumptions file (data/costs/assumptions.yaml,
`underwriting:`):

  land play  — buy at the offer, pay closing and the rollback, carry the
               taxes, spend the entitlement soft costs (zoning or platting,
               studies, the interconnection request and its deposits),
               secure power and water, sell the entitled, served site at
               the hold's end.
  develop    — buy, do the site work, build the program over the
               construction months, lease it up, hold it stabilised, sell
               at the exit cap rate.

Both are month-by-month cash flows: land and closing at month zero, the
site work and the build spread over their months, the taxes every month,
the loan drawn pro rata with the spend at the loan-to-cost and paid
interest-only from equity, the exit less selling costs and the payoff. From
them: the unlevered and levered IRR, the equity multiple, the NPV at the
discount rate, the peak equity, the profit — in a low, base and high case
(the low case pairs the high costs with the low values) — and a
sensitivity table: the offer ±20%, the exit ±20%, the costs +20%, the hold
+12 months, the rate +200 bps.

An assumption, not a quote: every number is a planning range in the
assumptions file with its basis; the notes name what was estimated.
"""
from __future__ import annotations
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import costs                                                       # noqa: E402

DEALS = ("land", "develop")
TAX_KEYS = ("parcel.tax_rate_pct", "parcel.tax_rate", "parcel.property_tax_rate_pct", "parcel.total_tax_rate")


def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _mid(pair) -> float:
    return (float(pair[0]) + float(pair[1])) / 2.0


def _pick(pair, case: str, high_is_good: bool) -> float:
    """low case → the worse end, high case → the better end, base → the middle."""
    lo, hi = float(pair[0]), float(pair[1])
    if case == "base":
        return (lo + hi) / 2.0
    if case == "high":
        return hi if high_is_good else lo
    return lo if high_is_good else hi


def tax_rate(rec: dict, A: dict) -> tuple[float, str]:
    """The parcel's known taxing units' total rate (landtax, per $100 → a share), else the default."""
    for k in TAX_KEYS:
        v = _num(rec.get(k))
        if v is not None and v > 0:
            return (v / 100.0 if v > 1 else v), "the parcel's stamped total rate"
    try:
        import landtax
        t = landtax.rates_for(rec.get("parcel.county"), rec.get("parcel.in_city"), rec.get("parcel.school_district"))
    except Exception:
        t = None
    if t and t.get("total"):
        return float(t["total"]) / 100.0, f"the known units' {t['total']:.2f}% ({', '.join(t['units'])}; {t['not_counted']} not counted)"
    return float(A["underwriting"]["property_tax_rate_default"]), "a 2.0% default — the parcel's units are not matched"


# ---------------------------------------------------------------- finance --

def npv(rate_monthly: float, flows: list[float]) -> float:
    return sum(cf / (1 + rate_monthly) ** t for t, cf in enumerate(flows))


def irr(flows: list[float]) -> float | None:
    """Annualised IRR of monthly flows by bisection; None without a sign change or a root."""
    if not flows or not any(cf < 0 for cf in flows) or not any(cf > 0 for cf in flows):
        return None
    lo, hi = -0.99, 5.0
    f_lo, f_hi = npv(lo, flows), npv(hi, flows)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = npv(mid, flows)
        if abs(f_mid) < 1e-6:
            break
        if f_lo * f_mid < 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    r = (lo + hi) / 2
    return (1 + r) ** 12 - 1


def summarise(unlev: list[float], lev: list[float], discount: float) -> dict:
    equity_in = -sum(cf for cf in lev if cf < 0)
    dist = sum(cf for cf in lev if cf > 0)
    running, peak = 0.0, 0.0
    for cf in lev:
        running += cf
        peak = min(peak, running)
    return {"unlevered_irr": irr(unlev), "levered_irr": irr(lev), "equity_multiple": round(dist / equity_in, 2) if equity_in else None,
            "npv": round(npv((1 + discount) ** (1 / 12) - 1, lev)), "equity_in": round(equity_in), "distributions": round(dist),
            "profit": round(sum(lev)), "peak_equity": round(-peak), "months": len(lev) - 1}


# ------------------------------------------------------------------ model --

def model(rec: dict, target: dict, budget: dict, price: dict | None, deal: str = "land", overrides: dict | None = None,
          case: str = "base", A: dict | None = None) -> dict:
    """One case of one deal: the monthly flows and the summary."""
    A = A or costs.assumptions()
    U = A["underwriting"]; ov = overrides or {}
    if deal not in DEALS:
        return {"why_none": f"deal must be one of {', '.join(DEALS)}"}
    acres = _num(rec.get("parcel.gross_acres"))
    if not acres or not budget or not budget.get("lines"):
        return {"why_none": "no acreage on the roll — nothing to underwrite"}
    use = budget.get("use") or target.get("use") or "data_center"
    load_mw = _num(target.get("load_mw")) or 0.0
    notes: list[str] = []
    # the offer
    offer = _num(ov.get("offer"))
    if offer is None:
        ea = (price or {}).get("estimated_acquisition")
        est = _num(ea.get("value") if isinstance(ea, dict) else ea)
        land_line = next((l for l in budget["lines"] if l.get("key") == "land"), None)
        if est:
            offer = est; notes.append("the offer is the price card's estimate")
        elif land_line:
            offer = _mid([land_line["low"], land_line["high"]]); notes.append("the offer is the budget's land line midpoint")
        else:
            return {"why_none": "no price evidence for an offer — enter one"}
    closing = offer * float(U["closing_costs_pct"])
    rate_tax, tax_basis = tax_rate(rec, A)
    rollback = next((_mid([l["low"], l["high"]]) for l in budget["lines"] if l.get("key") == "rollback"), 0.0)
    site_lo = float(budget["hard"][0]) + float(budget["soft"][0]); site_hi = float(budget["hard"][1]) + float(budget["soft"][1])
    cost_mult = 1.0 + float(ov.get("cost_pct") or 0.0)
    exit_mult = 1.0 + float(ov.get("exit_pct") or 0.0)
    disc = float(ov.get("discount_rate") or U["discount_rate"])
    sell = float(U["selling_costs_pct"])
    dev_lo, dev_hi = budget["developed_acres"]
    dev_acres = _pick([dev_lo, dev_hi], case, True)
    if deal == "land":
        L = U["land_play"]
        hold = int(ov.get("hold_months") or L["hold_months"])
        ltc = float(ov["ltc"]) if ov.get("ltc") is not None else float(L["ltc"]); rate = float(ov.get("rate") or L["rate"])
        soft = _pick(L["entitlement_soft"], case, False) * cost_mult
        # what the entitled, served site sells for: the residual land value — what a developer can pay for the
        # land with the site work still to do and its margin kept — by case; a land hold exits at the offer plus appreciation
        res = costs.residual(rec, target, budget, A) if use != "land_hold" else {}
        rv = res.get("residual") if isinstance(res, dict) else None
        if rv:
            # an answer counts where it covers the program: a refusal ("0 MW") or a part of the load serves no such site
            asked = [("power", "mw", load_mw)]
            if use == "data_center":
                asked.append(("water", "afy", _num(target.get("water_afy")) or 0.0))
            said = [(_num((rec.get(f"confirmed.{k}") or {}).get(unit)), need) for k, unit, need in asked]
            confirmed = all(v and v >= need for v, need in said)
            answered = ("the utility's and the district's answers verified on file" if confirmed and len(said) > 1
                        else "the utility's answer verified on file" if confirmed
                        else "no utility or district answer verified yet" if all(v is None for v, _ in said)
                        else "what is verified on file does not cover the program")
            share = _pick(L["served_site_share_confirmed"] if confirmed else L["served_site_share"], case, True)
            exit_value = max(0.0, float(rv[{"low": 0, "base": 1, "high": 2}[case]])) * share
            exit_basis = (f"{share:.0%} of the {case} residual land value of the {use.replace('_', ' ')} program — "
                          + answered + "; the buyer carries the interconnection risk" * (not confirmed))
            if not confirmed:
                notes.append("a verified answer that covers the program (the Verification card) lifts the served-site share the exit is taken at")
        else:
            exit_value = offer * (1 + _pick(L["land_hold_uplift_pct"], case, True)); exit_basis = "the offer plus market appreciation over the hold"
        exit_value *= exit_mult
        # the flows: nothing of the site work is built in a land play
        cost_flows = [0.0] * (hold + 1)
        cost_flows[0] = offer + closing
        for m in range(1, hold + 1):
            cost_flows[m] += soft / hold
        build_cost = soft
        exit_month = hold
        program = f"buy at {costs._money(offer)}, entitle and secure service over {hold} months, sell the entitled site for {costs._money(exit_value)} ({exit_basis})"
    else:
        D = U["develop"]
        cm = int(ov.get("construction_months") or D["construction_months"]); lu = int(D["lease_up_months"]); hy = int(ov.get("hold_years") or D["hold_years_after_stabilisation"])
        hold = cm + lu + hy * 12
        ltc = float(ov["ltc"]) if ov.get("ltc") is not None else float(D["ltc"]); rate = float(ov.get("rate") or D["rate"])
        site_work = _pick([site_lo, site_hi], case, False) * cost_mult
        P = D["programs"].get(use if use in D["programs"] else "industrial")
        if use == "data_center":
            if load_mw <= 0:
                return {"why_none": "a data center build needs the megawatts in the target"}
            vertical = load_mw * _pick(P["vertical_per_mw"], case, False) * cost_mult
            noi = load_mw * 1000.0 * _pick(P["lease_per_kw_month"], case, True) * 12.0 * (1 - float(P["opex_ratio"]))
            cap = _pick(D["exit_cap_rate"]["data_center"], case, False)
            program = f"build {load_mw:,.0f} MW turnkey at {costs._money(vertical)}, lease at ${_pick(P['lease_per_kw_month'], case, True):,.0f}/kW-month, sell at a {cap:.2%} cap"
        elif use == "residential":
            R = A["residual"]["residential"]
            lots = dev_acres * _pick(R["lots_per_acre"], case, True)
            vertical = lots * _pick(R["lot_dev_cost"], case, False) * cost_mult
            noi = 0.0; cap = None
            lot_rev = lots * _pick(R["finished_lot_value"], case, True) * exit_mult
            program = f"finish {lots:,.0f} lots at {costs._money(vertical)} and sell them over {int(P['absorption_months'])} months for {costs._money(lot_rev)}"
        else:
            sf = dev_acres * 43560.0 * float(P["coverage"])
            vertical = sf * _pick(P["vertical_per_sf"], case, False) * cost_mult
            noi = sf * _pick(P["rent_psf"], case, True) * (1 - float(P["opex_ratio"]))
            cap = _pick(D["exit_cap_rate"]["industrial"], case, False)
            program = f"build {sf / 1e6:,.2f}M sq ft at {costs._money(vertical)}, lease at ${_pick(P['rent_psf'], case, True):,.2f}/sf NNN, sell at a {cap:.2%} cap"
        cost_flows = [0.0] * (hold + 1)
        cost_flows[0] = offer + closing + rollback
        for m in range(1, cm + 1):
            cost_flows[m] += (site_work + vertical) / cm
        build_cost = site_work + vertical
        if use == "residential":
            exit_value = 0.0; exit_month = hold
            ab = int(P["absorption_months"]); start = cm + 1
            income = [0.0] * (hold + 1)
            for m in range(start, min(hold, start + ab - 1) + 1):
                income[m] += lot_rev / ab
            hold = min(hold, start + ab - 1); cost_flows = cost_flows[:hold + 1]; income = income[:hold + 1]; exit_month = hold
        else:
            exit_value = (noi / cap) * exit_mult if cap else 0.0
            income = [0.0] * (hold + 1)
            for m in range(cm + 1, hold + 1):
                ramp = min(1.0, (m - cm) / lu) if lu else 1.0
                income[m] += noi / 12.0 * ramp
            exit_month = hold
    # taxes on the land through the hold, and on the improvements once built
    taxes = [0.0] * (hold + 1)
    for m in range(1, hold + 1):
        basis = offer + (build_cost if deal == "develop" and m > (int(ov.get("construction_months") or U["develop"]["construction_months"])) else 0.0)
        taxes[m] = basis * rate_tax / 12.0
    if deal == "land":
        income = [0.0] * (hold + 1)
    # unlevered
    total_cost = sum(cost_flows)
    unlev = [-(cost_flows[m] + taxes[m]) + income[m] for m in range(hold + 1)]
    exit_net = exit_value * (1 - sell)
    unlev[exit_month] += exit_net
    # levered: the loan drawn pro rata with cost at ltc, interest-only, repaid at exit
    lev = list(unlev)
    debt = 0.0
    if ltc > 0:
        for m in range(hold + 1):
            draw = cost_flows[m] * ltc
            lev[m] += draw
            debt += draw
            if m > 0:
                lev[m] -= debt * rate / 12.0
        lev[exit_month] -= debt
    s = summarise(unlev, lev, disc)
    interest = sum(cost_flows) * ltc * rate / 12.0 * hold / 2.0 if ltc > 0 else 0.0
    out = {"deal": deal, "case": case, "use": use, "program": program, "offer": round(offer), "closing": round(closing), "rollback": round(rollback),
           "build_cost": round(build_cost), "taxes": round(sum(taxes)), "tax_rate": rate_tax, "tax_basis": tax_basis, "interest_est": round(interest),
           "total_cost": round(total_cost + sum(taxes)), "exit_value": round(exit_value), "exit_net": round(exit_net), "hold_months": hold,
           "ltc": ltc, "rate": rate, "discount_rate": disc, "debt": round(debt), "income": round(sum(income)),
           "summary": s, "flows": {"unlevered": [round(v) for v in unlev], "levered": [round(v) for v in lev]}, "notes": notes,
           "per_acre": {"cost": round((total_cost + sum(taxes)) / acres), "exit": round(exit_value / acres)}}
    return out


def cases(rec: dict, target: dict, budget: dict, price: dict | None, deal: str = "land", overrides: dict | None = None, A: dict | None = None) -> dict:
    """Low, base and high, the sensitivity on the base, and the words."""
    A = A or costs.assumptions()
    out = {"deal": deal, "cases": {}, "sensitivity": [], "version": A.get("version")}
    for c in ("low", "base", "high"):
        m = model(rec, target, budget, price, deal, overrides, c, A)
        if m.get("why_none"):
            return {"why_none": m["why_none"], "deal": deal}
        out["cases"][c] = m
    base = out["cases"]["base"]
    ov = dict(overrides or {})
    ov.setdefault("offer", base["offer"])
    for label, delta in (("Offer −20%", {"offer": base["offer"] * 0.8}), ("Offer +20%", {"offer": base["offer"] * 1.2}),
                         ("Exit −20%", {"exit_pct": -0.2}), ("Exit +20%", {"exit_pct": 0.2}), ("Costs +20%", {"cost_pct": 0.2}),
                         ("Hold +12 months", {"hold_months": base["hold_months"] + 12} if deal == "land" else {"hold_years": int((ov.get("hold_years") or A["underwriting"]["develop"]["hold_years_after_stabilisation"])) + 1}),
                         ("Rate +200 bps", {"rate": base["rate"] + 0.02})):
        m = model(rec, target, budget, price, deal, {**ov, **delta}, "base", A)
        if not m.get("why_none"):
            out["sensitivity"].append({"case": label, "levered_irr": m["summary"]["levered_irr"], "unlevered_irr": m["summary"]["unlevered_irr"],
                                       "equity_multiple": m["summary"]["equity_multiple"], "npv": m["summary"]["npv"], "profit": m["summary"]["profit"]})
    out["verdict"] = verdict(out)
    out["notes"] = base["notes"] + [
        "Planning assumptions from data/costs/assumptions.yaml (underwriting), a range never a quote: the offer is an estimate until a seller answers, the exit values and cap rates are today's ranges, "
        "the loan terms are typical, the taxes are the stamped rate on the offer and the cost basis, and nothing here is a lender's or an appraiser's number.",
        "The low case pairs the high costs with the low values and the high case the reverse; the base takes the midpoints. IRRs are on monthly flows, annualised."]
    return out


def verdict(c: dict) -> str:
    b = c["cases"]["base"]["summary"]; lo = c["cases"]["low"]["summary"]; hi = c["cases"]["high"]["summary"]
    def pct(v):
        return "—" if v is None else f"{v * 100:,.1f}%"
    deal = "land play" if c["deal"] == "land" else "develop and hold"
    worst = min((x["levered_irr"] for x in c["sensitivity"] if x["levered_irr"] is not None), default=None)
    line = (f"{deal}: base levered IRR {pct(b['levered_irr'])}, {b['equity_multiple'] or '—'}× equity, NPV {costs._money(b['npv'])} at {c['cases']['base']['discount_rate']:.0%} "
            f"on {costs._money(b['equity_in'])} of equity over {b['months']} months; low {pct(lo['levered_irr'])}, high {pct(hi['levered_irr'])}")
    if worst is not None:
        line += f"; the weakest sensitivity is {pct(worst)}"
    return line


def text(c: dict) -> list[str]:
    if not c or c.get("why_none"):
        return []
    b = c["cases"]["base"]
    return [c["verdict"], f"base case: {b['program']}; all-in cost {costs._money(b['total_cost'])} ({costs._money(b['per_acre']['cost'])} an acre) against a net exit of {costs._money(b['exit_net'])}; taxes {costs._money(b['taxes'])} at {b['tax_rate']:.2%} ({b['tax_basis']})"
            + (f"; debt {costs._money(b['debt'])} at {b['ltc']:.0%} of cost, {b['rate']:.2%}" if b["ltc"] else "; all equity")]

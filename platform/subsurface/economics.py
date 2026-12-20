"""Economics on stated assumptions, for research: a well's modelled production priced, burdened and costed month by
month, and a water-supply scenario's preliminary revenue and costs.

Nothing here is a valuation, a reserves report, a fairness opinion, an offer or engineering-certified economics. No
figure is a market quote, a contract's term or anyone's interest. Every price, differential, cost, interest and rate
is an input the person states; where one is not stated, a labelled example stands in and the result lists it as an
example to replace. The exceptions say what they rest on: Texas's two production-tax rates (statute, cited) and the
defaults drawn from the records (a bore's own gas-oil ratio, the drillers' reports' water levels). The volumes are a
fitted decline curve's (production.py), a research estimate and not reserves. Hypothetical revenue is not income.

THE WELL, month by month, from the month after the last on file (a well on production) or from the first month (a
new well on a type curve). With WI the working interest and B the royalty and override burden:

    oil, gas            the curve's oil and condensate times the volume multiplier; gas is that oil times a gas-oil
                        ratio held flat (the bore's own over its last twelve reported months, or a stated one)
    gross revenue       oil x (oil price + differential) + gas x (gas price + differential): the 8/8ths
    net revenue         gross x the interest's net revenue interest: WI x (1 - B) for a working interest, the
                        owner's stated decimal for a royalty
    production taxes    the oil and gas rates on the net revenue (no exemption or reduced rate applied)
    ad valorem          a stated share of the net revenue
    operating costs     the working interest's share of the stated costs (a month's, a barrel of oil equivalent's at
                        6 Mcf to the barrel, oil transport, gas gathering); a royalty bears none
    outlay              the working interest's share of a stated development cost, and a stated price paid, at month 0
    plugging            the working interest's share of a stated cost, with the last month

The months end at the economic limit, the first month whose 8/8ths operating cash flow, (1 - B) x (gross revenue -
taxes - ad valorem) less the full operating costs, is below nought: the operator's limit, which ends a royalty's
income too; or where the curve stops (its rate limit or horizon). Money is discounted at the stated annual rate,
compounded monthly, at mid-month; month 0 is not discounted.

THE WATER SCENARIO. A demand estimate (water.py: the comparables' reported intensity times planned laterals, or a
stated figure) times the share the source would serve, limited by the source's stated deliverable rate over the
delivery window; priced and costed with stated inputs, energy from the lift and the pump's efficiency. Preliminary
gross revenue and net cash flow, undiscounted, and the break-even price and volume. Never a contract, a quote, a
supply commitment, or evidence that the water exists or may lawfully be produced and sold.
"""

from __future__ import annotations

import math
import statistics

import numpy as np

from . import production as PR

BOE_MCF = PR.BOE_MCF
DAYS_MONTH = 365.25 / 12
BBL_M3 = 0.158987294928
GRAVITY = 9.80665
J_PER_KWH = 3.6e6
SWING = 0.20  # the sensitivity's swing either side of each input: an assumption stated with the result
PV_RATES = (0.0, 0.05, 0.10, 0.15, 0.20, 0.25)

IS_NOT = (
    "a research scenario on stated assumptions: not a valuation, a reserves report, an offer, a fairness opinion "
    "or engineering-certified economics; hypothetical revenue is not income"
)

# name: (unit, lowest, highest, default, source of the default, what it is)
WELL_INPUTS: dict[str, tuple] = {
    "oil_price_usd_bbl": ("$/bbl", 0, 500, 70.0, "example", "oil price before its differential"),
    "oil_diff_usd_bbl": ("$/bbl", -100, 100, -2.0, "example", "added to the oil price: quality, location, marketing"),
    "gas_price_usd_mcf": ("$/Mcf", 0, 100, 2.5, "example",
                          "gas price before its differential, with any gas liquids' value folded in"),
    "gas_diff_usd_mcf": ("$/Mcf", -50, 50, -1.0, "example", "added to the gas price"),
    "gor_scf_bbl": ("scf/bbl", 0, 1_000_000, None, "records",
                    "gas-oil ratio, held flat; unstated, the bore's own over its last twelve reported months (a type "
                    "curve's: its comparables' median over their first twelve)"),
    "volume_multiplier": ("times", 0.1, 5, 1.0, "example", "times the curve's volumes"),
    "royalty": ("share", 0, 0.95, 0.25, "example", "the lease royalty burden; not a reading of any lease"),
    "override": ("share", 0, 0.95, 0.0, "example", "an overriding royalty burden"),
    "working_interest": ("share", 0, 1, 1.0, "example", "1 is the whole working interest (8/8ths), not anyone's share"),
    "decimal": ("share", 0, 1, None, "required for a royalty",
                "the royalty owner's decimal interest in the well, from their own records; never assumed"),
    "oil_tax": ("share", 0, 0.2, 0.046, "statute", "Texas oil production tax: 4.6% of market value (Tax Code 202.052)"),
    "gas_tax": ("share", 0, 0.2, 0.075, "statute", "Texas gas production tax: 7.5% of market value (Tax Code 201.052)"),
    "ad_valorem": ("share", 0, 0.2, 0.025, "example", "property tax, as a share of the net revenue"),
    "opex_usd_month": ("$/month", 0, 1_000_000, 6000.0, "example", "fixed operating cost a well-month, 8/8ths"),
    "opex_usd_boe": ("$/boe", 0, 200, 4.0, "example", "variable operating cost a barrel of oil equivalent, 8/8ths"),
    "oil_transport_usd_bbl": ("$/bbl", 0, 50, 0.0, "example", "oil trucking or pipeline tariff, 8/8ths"),
    "gas_gathering_usd_mcf": ("$/Mcf", 0, 20, 0.4, "example", "gas gathering and processing, 8/8ths"),
    "capex_usd": ("$", 0, 1e9, 0.0, "example",
                  "development cost, 8/8ths, at month 0; the working interest bears its share"),
    "price_paid_usd": ("$", 0, 1e9, 0.0, "example", "what the interest's buyer pays for it, at month 0"),
    "plugging_usd": ("$", 0, 1e8, 0.0, "example", "plugging and abandonment, 8/8ths, with the last month"),
    "discount_rate": ("a year", 0, 1, 0.10, "example", "annual, compounded monthly, at mid-month"),
}

WATER_INPUTS: dict[str, tuple] = {
    "price_usd_bbl": ("$/bbl", 0, 20, 0.50, "example", "the price a barrel delivered; not a contract or a quote"),
    "share_supplied": ("share", 0, 1, 0.25, "example", "the share of the estimated demand this source would serve"),
    "supply_bpd": ("bbl/day", 0, 10_000_000, None, "not stated",
                   "the source's deliverable rate, from its owner's own tests; never assumed"),
    "delivery_days": ("days", 1, 3650, 365, "example", "the window over which the demand is served"),
    "lift_ft": ("ft", 0, 5000, None, "records",
                "pumping lift; unstated, the area's drillers' reports' median water level plus their median test "
                "drawdown"),
    "pump_efficiency": ("share", 0.1, 1, 0.6, "example", "wire to water"),
    "electricity_usd_kwh": ("$/kWh", 0, 2, 0.10, "example", "power cost"),
    "transfer_usd_bbl": ("$/bbl", 0, 10, 0.10, "example", "temporary transfer: pumps, lay-flat line, labour"),
    "trucking_usd_bbl": ("$/bbl", 0, 20, 0.0, "example", "where trucked; nought where piped"),
    "pipeline_miles": ("miles", 0, 200, 0.0, "example", "new pipe to the point of delivery"),
    "pipeline_usd_mile": ("$/mile", 0, 10_000_000, 250_000.0, "example", "pipe built, a mile"),
    "storage_usd": ("$", 0, 1e8, 0.0, "example", "pits or tanks built"),
    "opex_usd_month": ("$/month", 0, 1e7, 0.0, "example", "other operating expense a month"),
}

SENSITIVE = ("oil_price_usd_bbl", "gas_price_usd_mcf", "volume_multiplier", "opex_usd_month", "opex_usd_boe",
             "capex_usd", "price_paid_usd", "royalty", "discount_rate")


def spec_rows(spec: dict) -> list[dict]:
    return [{"input": k, "unit": u, "lowest": lo, "highest": hi, "default": d, "source": s, "said_as": say}
            for k, (u, lo, hi, d, s, say) in spec.items()]


def resolve(spec: dict, given: dict | None) -> tuple[dict, list]:
    """The inputs as numbers within their ranges, each said with its source: stated by the person, or the default's
    (an example, statute, or the records, filled in later), or not stated. An unknown name is refused."""
    given = dict(given or {})
    unknown = sorted(set(given) - set(spec))
    if unknown:
        raise ValueError(f"unknown inputs: {', '.join(unknown)}")
    vals: dict = {}
    said: list = []
    for k, (unit, lo, hi, dflt, src, say) in spec.items():
        v = given.get(k)
        if v is None or v == "":
            vals[k] = dflt
            source = src if dflt is not None or src in ("records", "not stated") else "not stated"
        else:
            if isinstance(v, bool):
                raise ValueError(f"{k} is a number")
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise ValueError(f"{k} is a number") from None
            if not math.isfinite(v) or not lo <= v <= hi:
                raise ValueError(f"{k} is from {lo:g} to {hi:g} ({unit})")
            vals[k] = v
            source = "stated"
        said.append({"input": k, "value": vals[k], "unit": unit, "source": source, "said_as": say})
    return vals, said


def _set_said(said: list, k: str, value, source: str, said_as: str | None = None) -> None:
    for r in said:
        if r["input"] == k:
            r["value"], r["source"] = value, source
            if said_as:
                r["said_as"] = said_as


# ------------------------------------------------------------------------------------------------- the well --
def months(vols: list, v: dict, interest: str) -> tuple[list, str]:
    """[(label, oil bbl)] and resolved inputs -> the interest's monthly rows to the economic limit, and what ended
    them ("economic limit" or "the curve's end")."""
    burden = v["royalty"] + v["override"]
    if burden >= 1:
        raise ValueError("the royalty and override together are under 1")
    if interest == "working":
        nri, share = v["working_interest"] * (1.0 - burden), v["working_interest"]
    elif interest == "royalty":
        if v["decimal"] is None:
            raise ValueError("a royalty's decimal interest is stated (decimal), never assumed")
        nri, share = v["decimal"], 0.0
    else:
        raise ValueError("interest is working or royalty")
    po = v["oil_price_usd_bbl"] + v["oil_diff_usd_bbl"]
    pg = v["gas_price_usd_mcf"] + v["gas_diff_usd_mcf"]
    gor = v["gor_scf_bbl"]
    rows: list = []
    for i, (label, oil0) in enumerate(vols, start=1):
        oil = oil0 * v["volume_multiplier"]
        gas = oil * gor / 1000.0
        rev_o, rev_g = oil * po, gas * pg
        gross = rev_o + rev_g
        tax8 = rev_o * v["oil_tax"] + rev_g * v["gas_tax"]
        adv8 = gross * v["ad_valorem"]
        opex8 = (v["opex_usd_month"] + v["opex_usd_boe"] * (oil + gas / BOE_MCF) + v["oil_transport_usd_bbl"] * oil
                 + v["gas_gathering_usd_mcf"] * gas)
        if (1.0 - burden) * (gross - tax8 - adv8) - opex8 < 0:
            return rows, "economic limit"
        net = gross * nri
        taxes = tax8 * nri
        adv = net * v["ad_valorem"]
        opex = opex8 * share
        rows.append({"t": i, "month": label, "oil_bbl": oil, "gas_mcf": gas, "gross_revenue": gross,
                     "net_oil_bbl": oil * nri, "net_gas_mcf": gas * nri, "net_revenue": net, "taxes": taxes,
                     "ad_valorem": adv, "operating_costs": opex, "net_cash_flow": net - taxes - adv - opex})
    return rows, "the curve's end"


def _outlay(v: dict, interest: str) -> float:
    share = v["working_interest"] if interest == "working" else 0.0
    return v["capex_usd"] * share + v["price_paid_usd"]


def _plugging(v: dict, interest: str) -> float:
    return v["plugging_usd"] * (v["working_interest"] if interest == "working" else 0.0)


def _flows(rows: list, outlay: float, plug: float) -> list[tuple[float, float]]:
    """(months from month 0, cash) with month 0 the outlay and each month's cash at its middle."""
    out = [(0.0, -outlay)] if outlay else []
    for r in rows:
        out.append((r["t"] - 0.5, r["net_cash_flow"]))
    if rows and plug:
        out.append((rows[-1]["t"] - 0.5, -plug))
    return out


def npv(flows: list[tuple[float, float]], rate: float) -> float:
    return float(sum(c * (1.0 + rate) ** (-t / 12.0) for t, c in flows))


def irr(flows: list[tuple[float, float]]) -> float | None:
    """The annual rate at which the flows' present value is nought, by bisection; None without a sign change."""
    lo, hi = -0.95, 50.0
    f_lo, f_hi = npv(flows, lo), npv(flows, hi)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f = npv(flows, mid)
        if abs(f) < 1e-6:
            break
        if (f > 0) == (f_lo > 0):
            lo, f_lo = mid, f
        else:
            hi = mid
    return (lo + hi) / 2


def evaluate(vols: list, v: dict, interest: str, *, with_rows: bool = False) -> dict:
    rows, ended = months(vols, v, interest)
    outlay, plug = _outlay(v, interest), _plugging(v, interest)
    flows = _flows(rows, outlay, plug)
    r = v["discount_rate"]
    tot = {k: float(sum(x[k] for x in rows)) for k in ("oil_bbl", "gas_mcf", "net_oil_bbl", "net_gas_mcf",
                                                     "gross_revenue", "net_revenue", "taxes", "ad_valorem",
                                                     "operating_costs", "net_cash_flow")}
    cum, payout = -outlay, None
    if outlay:
        for x in rows:
            cum += x["net_cash_flow"]
            if cum >= 0:
                payout = x["t"]
                break
    out = {
        "months": len(rows),
        "first_month": rows[0]["month"] if rows else None,
        "last_month": rows[-1]["month"] if rows else None,
        "ended_by": ended if rows else "no month covers its operating costs",
        "totals": {k: round(x) for k, x in tot.items()},
        "outlay": round(outlay),
        "plugging": round(plug),
        "undiscounted": round(tot["net_cash_flow"] - outlay - (plug if rows else 0)),
        "pv": round(npv(flows, r)),
        "pv_rate": r,
        "pv_profile": {f"{int(round(k * 100))}%": round(npv(flows, k)) for k in PV_RATES},
        "irr": None,
        "payout_months": payout,
    }
    if outlay:
        i = irr(flows)
        out["irr"] = None if i is None else round(i, 4)
        out["irr_said_as"] = ("the annual rate at which the outlay's present value is repaid" if i is not None else
                              "none: the months never repay the outlay")
        if payout is None:
            out["payout_said_as"] = "not repaid within the months forecast"
    if with_rows:
        out["monthly"] = [{k: (round(x[k], 2) if isinstance(x[k], float) else x[k]) for k in x} for x in rows]
        out["annual"] = annual(rows, outlay, plug)
    return out


def annual(rows: list, outlay: float = 0.0, plug: float = 0.0) -> list[dict]:
    """The months by year: a calendar year where months are dated, else the well's year (months 1 to 12 its first)."""
    out: dict = {}
    for x in rows:
        lab = str(x["month"])
        key = lab[:4] if lab[:4].isdigit() else f"year {(x['t'] - 1) // 12 + 1}"
        y = out.setdefault(key, {"year": key, "months": 0, "oil_bbl": 0.0, "gas_mcf": 0.0, "net_revenue": 0.0,
                                 "taxes": 0.0, "ad_valorem": 0.0, "operating_costs": 0.0, "net_cash_flow": 0.0})
        y["months"] += 1
        for k in ("oil_bbl", "gas_mcf", "net_revenue", "taxes", "ad_valorem", "operating_costs", "net_cash_flow"):
            y[k] += x[k]
    ys = list(out.values())
    if ys and outlay:
        ys[0]["net_cash_flow"] -= outlay
        ys[0]["outlay"] = outlay
    if ys and plug:
        ys[-1]["net_cash_flow"] -= plug
        ys[-1]["plugging"] = plug
    cum = 0.0
    for y in ys:
        cum += y["net_cash_flow"]
        y["cumulative_net_cash_flow"] = cum
    return [{k: (round(x) if isinstance(x, float) else x) for k, x in y.items()} for y in ys]


def break_even_oil_price(vols: list, v: dict, interest: str) -> dict:
    """The oil price (its differential and the gas price held) at which the present value at the stated rate is
    nought, where there is an outlay; and the operating break-even of the first month either way."""
    out: dict = {}
    burden = v["royalty"] + v["override"]
    if vols:
        oil = vols[0][1] * v["volume_multiplier"]
        gas = oil * v["gor_scf_bbl"] / 1000.0
        pg = v["gas_price_usd_mcf"] + v["gas_diff_usd_mcf"]
        opex8 = (v["opex_usd_month"] + v["opex_usd_boe"] * (oil + gas / BOE_MCF) + v["oil_transport_usd_bbl"] * oil
                 + v["gas_gathering_usd_mcf"] * gas)
        keep_o = 1.0 - v["oil_tax"] - v["ad_valorem"]
        keep_g = 1.0 - v["gas_tax"] - v["ad_valorem"]
        if oil > 0 and keep_o > 0 and burden < 1:
            p = (opex8 / (1.0 - burden) - gas * pg * keep_g) / (oil * keep_o) - v["oil_diff_usd_bbl"]
            out["operating_usd_bbl"] = round(max(p, 0.0), 2)
            out["operating_said_as"] = ("the oil price below which the first forecast month would not cover its "
                                        "operating costs, 8/8ths")
    if _outlay(v, interest) > 0:
        def pv_at(price: float) -> float:
            w = dict(v, oil_price_usd_bbl=price)
            rows, _e = months(vols, w, interest)
            return npv(_flows(rows, _outlay(w, interest), _plugging(w, interest)), w["discount_rate"])

        lo, hi = 0.0, 1000.0
        if pv_at(hi) < 0:
            out["for_outlay_usd_bbl"] = None
            out["for_outlay_said_as"] = "not reached below $1,000 a barrel"
        elif pv_at(lo) >= 0:
            out["for_outlay_usd_bbl"] = 0.0
            out["for_outlay_said_as"] = "the gas alone repays the outlay at the stated rate"
        else:
            for _ in range(60):
                mid = (lo + hi) / 2
                if pv_at(mid) >= 0:
                    hi = mid
                else:
                    lo = mid
            out["for_outlay_usd_bbl"] = round(hi, 2)
            out["for_outlay_said_as"] = (f"the oil price at which the present value at {v['discount_rate']:.0%} "
                                         "repays the outlay")
    return out


def sensitivity(vols: list, v: dict, interest: str, swing: float = SWING) -> dict:
    """Each input moved by the swing either side, the others held: the present value at the stated rate."""
    base = evaluate(vols, v, interest)["pv"]
    rows = []
    for k in SENSITIVE:
        x = v.get(k)
        if not x:
            continue
        lo_v, hi_v = x * (1 - swing), x * (1 + swing)
        if k == "royalty":
            hi_v = min(hi_v, 0.95 - v["override"])
        if interest == "royalty" and k in ("capex_usd",):
            continue
        a = evaluate(vols, dict(v, **{k: lo_v}), interest)["pv"]
        b = evaluate(vols, dict(v, **{k: hi_v}), interest)["pv"]
        rows.append({"input": k, "low_value": round(lo_v, 4), "high_value": round(hi_v, 4), "pv_at_low": a,
                     "pv_at_high": b, "spread": abs(b - a)})
    rows.sort(key=lambda r: -r["spread"])
    return {"base_pv": base, "swing": swing, "rows": rows,
            "said_as": f"each input {swing:.0%} below and above its value, the others held; an input of nought "
            "has no swing and is left out"}


DECKS = {"low": 0.75, "high": 1.25}


def scenarios(vols: list, base: dict, interest: str, low: dict | None = None, high: dict | None = None,
              monthly: bool = False) -> dict:
    """Low, base and high: the base inputs, and the low and high cases' stated changes to them (unstated, the oil
    and gas prices a quarter below and above the base's)."""
    decks: dict = {}
    for name, given in (("low", low), ("base", None), ("high", high)):
        if name == "base":
            v, how = base, "the inputs as listed"
        elif given:
            vals, _s = resolve(WELL_INPUTS, {k: x for k, x in given.items()})
            stated = {k: vals[k] for k in given if given.get(k) not in (None, "")}
            v, how = dict(base, **stated), "the base with these stated: " + ", ".join(f"{k} {x:g}" for k, x in
                                                                                     stated.items())
        else:
            f = DECKS[name]
            v = dict(base, oil_price_usd_bbl=base["oil_price_usd_bbl"] * f,
                     gas_price_usd_mcf=base["gas_price_usd_mcf"] * f)
            how = f"the base with the oil and gas prices {abs(1 - f):.0%} {'below' if f < 1 else 'above'} its own"
        r = evaluate(vols, v, interest, with_rows=(monthly or name == "base"))
        r["break_even"] = break_even_oil_price(vols, v, interest)
        r["deck"] = {"oil_price_usd_bbl": round(v["oil_price_usd_bbl"], 2),
                     "gas_price_usd_mcf": round(v["gas_price_usd_mcf"], 2), "how": how}
        if name != "base" and not monthly:
            r.pop("monthly", None)
        decks[name] = r
    return decks


def _volumes_said(kind: str) -> str:
    if kind == "well":
        return ("the bore's fitted curve from the month after its last on file: a research estimate of its "
                "remaining oil and condensate, not reserves")
    return ("the type curve's median bore at each age (P50 by month from first production, a 1,000 completed ft "
            "times the stated lateral), fitted from its peak and run to the rate limit or horizon: a research "
            "estimate for a new well, not a forecast of any permit")


def _assemble(kind: str, vols: list, v: dict, said: list, interest: str, low, high, monthly: bool, extra: dict) -> dict:
    out = {
        "kind": kind,
        "interest": interest,
        "is_not": IS_NOT,
        "volumes": {"said_as": _volumes_said(kind), "months": len(vols),
                    "oil_bbl": round(sum(x for _l, x in vols)), **extra},
        "inputs": said,
        "examples_in_use": [r["input"] for r in said if r["source"] == "example"],
        "scenarios": scenarios(vols, v, interest, low, high, monthly),
        "sensitivity": sensitivity(vols, v, interest),
        "method": {
            "net_revenue_interest": ("WI x (1 - royalty - override)" if interest == "working" else
                                     "the owner's stated decimal"),
            "costs_borne": "the working interest's share" if interest == "working" else "none: a royalty is cost-free",
            "economic_limit": "the first month whose 8/8ths operating cash flow is below nought",
            "discounting": "the stated annual rate, compounded monthly, at mid-month; month 0 undiscounted",
            "gas": "oil times the gas-oil ratio, held flat",
            "not_included": "income tax, depreciation, depletion, hedges, the Commission's regulatory fees, "
            "severance exemptions, workovers, and price or cost escalation",
        },
    }
    return out


def well(s: dict | None, *, interest: str = "working", inputs: dict | None = None, low: dict | None = None,
         high: dict | None = None, model: str = "modified_hyperbolic", monthly: bool = False) -> dict:
    """A well on production: its fitted curve's remaining months priced and costed."""
    if s is None:
        raise LookupError("no extract of the production dump holds this well's months")
    if model not in PR.MODELS:
        raise ValueError(f"model is one of {', '.join(PR.MODELS)}")
    f = PR.fit(s, models=[model])
    m = (f.get("models") or {}).get(model) or {}
    if f.get("state") != "fitted" or m.get("state") != "fitted":
        raise ValueError("no curve is fitted to this well, so there are no months to price: "
                         + (f.get("reason") or m.get("reason") or "the fit failed"))
    if m.get("quality") == "weak":
        raise ValueError("this well's fitted curve is weak (it misses most of the months' spread or runs to a "
                         "bound); economics on it would mislead")
    pts = PR._fit_points(s)  # the points fit() used
    if pts is None:
        raise ValueError("no month with oil or condensate to fit")
    t, q, start, _n = pts
    _rec, params = PR.fit_curve(t, q, model)
    if params is None:
        raise ValueError("the curve could not be fitted: " + str(_rec.get("reason")))
    fm, stop = PR.forecast_months(s, model, *params, start)
    if not fm:
        raise ValueError("the fitted curve is below its rate limit already: no months to price")
    vols = [(PR.ym_str(ym), bbl) for ym, bbl in fm]
    v, said = resolve(WELL_INPUTS, inputs)
    if v["gor_scf_bbl"] is None:
        g = PR.gor(s, "last", 12)
        if g is None:
            raise ValueError("state gor_scf_bbl: the bore reports no oil to take its gas-oil ratio from")
        v["gor_scf_bbl"] = float(g["scf_per_bbl"])
        _set_said(said, "gor_scf_bbl", v["gor_scf_bbl"], "records",
                  f"the bore's own gas-oil ratio over {g['months']} reported months, {g['from']} to {g['to']}, "
                  "held flat")
    extra = {"model": model, "fit_quality": m.get("quality"), "curve_ended_by": stop,
             "reported_to_date_bbl": (m.get("forecast") or {}).get("reported_to_date_bbl"), "as_of": vols[0][0]}
    return _assemble("well", vols, v, said, interest, low, high, monthly, extra)


def typecurve_volumes(tc: dict, lateral_ft: float, min_bores: int = 5,
                      model: str = "modified_hyperbolic") -> dict:
    """A new well's months from a type curve's P50: the months before its peak as the curve gives them, then the
    fitted curve from the peak to the rate limit or the horizon."""
    if not tc.get("per_1000_ft"):
        raise ValueError("the type curve must be a 1,000 completed ft's, to be scaled to a lateral")
    pts = []
    for c in tc.get("curve") or []:
        if c["n"] < min_bores or not c["p50"]:
            break
        pts.append((c["month"], c["p50"] * lateral_ft / 1000.0))
    if len(pts) < PR.MIN_FIT_MONTHS:
        raise ValueError(f"the type curve has {len(pts)} months with {min_bores} or more bores reporting; at least "
                         f"{PR.MIN_FIT_MONTHS} are needed to fit it")
    head = pts[:12]
    pk = max(head, key=lambda p: p[1])[0]
    fit_pts = [(mo, vol) for mo, vol in pts if mo >= pk]
    t = np.array([(mo - pk) / 12.0 for mo, _v in fit_pts])
    q = np.array([vol / DAYS_MONTH for _m, vol in fit_pts])
    rec, params = PR.fit_curve(t, q, model)
    if params is None:
        raise ValueError("the type curve could not be fitted: " + str(rec.get("reason")))
    vols = [(f"month {mo}", vol) for mo, vol in pts if mo < pk]
    mo = pk
    stop = "horizon"
    while mo <= PR.HORIZON_YEARS * 12:
        rate = float(PR.rate(model, np.array([(mo - pk) / 12.0]), *params)[0])
        if rate < PR.Q_LIMIT_BPD:
            stop = "rate limit"
            break
        vols.append((f"month {mo}", rate * DAYS_MONTH))
        mo += 1
    return {"volumes": vols, "fit": rec, "peak_month": pk, "months_from_data": len(pts), "curve_ended_by": stop,
            "min_bores": min_bores}


def typecurve(tc: dict, lateral_ft: float, *, gor_evidence: dict | None = None, interest: str = "working",
              inputs: dict | None = None, low: dict | None = None, high: dict | None = None,
              monthly: bool = False) -> dict:
    """A new well from the area's type curve, scaled to a stated lateral, with a stated development cost."""
    if not 1000 <= lateral_ft <= 30000:
        raise ValueError("lateral_ft is from 1,000 to 30,000")
    tv = typecurve_volumes(tc, lateral_ft)
    v, said = resolve(WELL_INPUTS, inputs)
    if v["gor_scf_bbl"] is None:
        if not gor_evidence or gor_evidence.get("scf_per_bbl") is None:
            raise ValueError("state gor_scf_bbl: no comparable bore reports a gas-oil ratio")
        v["gor_scf_bbl"] = float(gor_evidence["scf_per_bbl"])
        _set_said(said, "gor_scf_bbl", v["gor_scf_bbl"], "records",
                  f"the comparables' median gas-oil ratio over their first twelve months ({gor_evidence['bores']} "
                  "bores), held flat")
    if interest == "working" and not v["capex_usd"]:
        said.append({"input": "note", "value": None, "unit": "", "source": "not stated",
                     "said_as": "no development cost is stated: a new well's figures without one leave out what "
                     "it costs to drill and complete"})
    extra = {"lateral_ft": lateral_ft, "bores": tc.get("bores"), "fit_quality": tv["fit"].get("quality"),
             "peak_month": tv["peak_month"], "months_from_data": tv["months_from_data"],
             "curve_ended_by": tv["curve_ended_by"], "min_bores_a_month": tv["min_bores"]}
    return _assemble("typecurve", tv["volumes"], v, said, interest, low, high, monthly, extra)


# ------------------------------------------------------------------------------------------------ the water --
def lift_evidence(water_wells: list[dict]) -> dict | None:
    """The drillers' reports' median water level (each report's latest) and median test drawdown, in feet."""
    levels, draws = [], []
    for w in water_wells or []:
        lv = [x for x in w.get("levels") or [] if isinstance(x.get("ft_below_surface"), (int, float))]
        if lv:
            lv.sort(key=lambda x: str(x.get("date") or ""))
            levels.append(float(lv[-1]["ft_below_surface"]))
        for t in w.get("tests") or []:
            if isinstance(t.get("drawdown_ft"), (int, float)) and t["drawdown_ft"] >= 0:
                draws.append(float(t["drawdown_ft"]))
    if not levels:
        return None
    lvl = statistics.median(levels)
    dd = statistics.median(draws) if draws else None
    return {"level_ft": round(lvl, 1), "levels": len(levels), "drawdown_ft": None if dd is None else round(dd, 1),
            "drawdowns": len(draws), "lift_ft": round(lvl + (dd or 0.0), 1),
            "said_as": (f"the median latest water level of {len(levels)} drillers' reports"
                        + (f" plus the median drawdown of {len(draws)} of their tests" if draws else
                           "; no test reports a drawdown, so the lift is the level alone and too low")
                        + ": a reference, not any source's pumping level")}


def kwh_per_bbl(lift_ft: float, efficiency: float) -> float:
    return BBL_M3 * 1000.0 * GRAVITY * (lift_ft * 0.3048) / efficiency / J_PER_KWH


def water_case(demand_bbl: float, v: dict) -> dict:
    served = demand_bbl * v["share_supplied"]
    cap = v["supply_bpd"] * v["delivery_days"] if v["supply_bpd"] is not None else None
    volume = min(served, cap) if cap is not None else served
    limited = "the source's stated rate" if cap is not None and cap < served else "the share of the demand"
    e = kwh_per_bbl(v["lift_ft"], v["pump_efficiency"])
    var_bbl = e * v["electricity_usd_kwh"] + v["transfer_usd_bbl"] + v["trucking_usd_bbl"]
    opex = v["opex_usd_month"] * v["delivery_days"] / DAYS_MONTH
    capex = v["pipeline_miles"] * v["pipeline_usd_mile"] + v["storage_usd"]
    revenue = volume * v["price_usd_bbl"]
    costs = volume * var_bbl + opex
    margin = v["price_usd_bbl"] - var_bbl
    out = {
        "demand_bbl": round(demand_bbl),
        "served_bbl": round(volume),
        "limited_by": limited,
        "capacity_checked": cap is not None,
        "gross_revenue": round(revenue),
        "energy_kwh_per_bbl": round(e, 4),
        "energy_cost": round(volume * e * v["electricity_usd_kwh"]),
        "transfer_cost": round(volume * v["transfer_usd_bbl"]),
        "trucking_cost": round(volume * v["trucking_usd_bbl"]),
        "operating_expense": round(opex),
        "capital": round(capex),
        "net_cash_flow": round(revenue - costs - capex),
        "variable_cost_per_bbl": round(var_bbl, 4),
        "break_even_price_usd_bbl": round((costs + capex) / volume, 4) if volume > 0 else None,
        "break_even_volume_bbl": (round((capex + opex) / margin) if margin > 0 and capex + opex > 0 else None),
    }
    if margin <= 0:
        out["break_even_volume_said_as"] = "none: the price does not cover the variable cost of a barrel"
    elif capex + opex <= 0:
        out["break_even_volume_said_as"] = ("none needed: no capital or fixed expense is stated, so any volume covers "
                                            "its costs")
    if cap is None:
        out["capacity_said_as"] = ("the source's deliverable rate is not stated: the volume is the share of the "
                                   "demand, checked against no supply")
    return out


def water(demand: dict, *, inputs: dict | None = None, low: dict | None = None, high: dict | None = None,
          lift: dict | None = None) -> dict:
    """Low, median and high demand, each with the inputs (the low and high cases may state their own changes)."""
    v, said = resolve(WATER_INPUTS, inputs)
    if v["lift_ft"] is None:
        if not lift:
            raise ValueError("state lift_ft: no driller's report here gives a water level")
        v["lift_ft"] = lift["lift_ft"]
        _set_said(said, "lift_ft", v["lift_ft"], "records", lift["said_as"])
    cases = {}
    for name, key, given in (("low", "low", low), ("base", "median", None), ("high", "high", high)):
        d = demand.get(key)
        if d is None:
            raise ValueError(f"the demand has no {key} figure")
        w = v
        how = "the inputs as listed"
        if given:
            vals, _s = resolve(WATER_INPUTS, given)
            stated = {k: vals[k] for k in given if given.get(k) not in (None, "")}
            w, how = dict(v, **stated), "these stated: " + ", ".join(f"{k} {x:g}" for k, x in stated.items())
        c = water_case(float(d), w)
        c["demand_case"] = key
        c["how"] = how
        cases[name] = c
    return {
        "kind": "water",
        "is_not": ("a preliminary research scenario: not a contract, a quote, a supply commitment, or evidence that "
                   "the water exists, may lawfully be produced, or would be bought; the share of a completion's "
                   "water bought as fresh is unknown"),
        "demand": demand,
        "inputs": said,
        "examples_in_use": [r["input"] for r in said if r["source"] == "example"],
        "cases": cases,
        "method": {
            "volume": "the demand times the share served, no more than the stated rate over the delivery window",
            "energy": "barrel x 1,000 kg/m3 x g x lift / efficiency, in kWh, times the power cost",
            "net_cash_flow": "revenue less energy, transfer, trucking, operating expense and capital, undiscounted",
            "break_even_price": "all costs and capital over the volume served",
            "break_even_volume": "capital and operating expense over the margin a barrel (price less variable cost)",
        },
    }

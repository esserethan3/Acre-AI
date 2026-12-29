#!/usr/bin/env python3
"""
landfinance — the financial sub-score, built for a NON-DISCLOSURE state.

THE PROBLEM
-----------
Texas does not publish sale prices. We have a defensible COST model
(landcost.py, built from actual county road standards, fee schedules and
testing requirements) and almost no reliable finished-lot REVENUE data. A
conventional pro forma multiplies a guessed sale price by a lot count and
produces a confident, wrong answer.

THE INVERSION
-------------
Do not guess revenue. Compute the price a lot MUST achieve to hit a target
margin, then ask a narrower and far more answerable question:

    "Is that number plausible in this submarket?"

A broker, a builder, or twenty minutes on land listings can answer that even
where no comp database exists. It converts an unknowable into a checkable.

This also fails safe. If required price lands above anything the submarket has
ever supported, the deal is dead regardless of what a comp model would have
claimed — and you learn it before spending money.

EVIDENCE BANDS below are DELIBERATELY WIDE and are asking-price observations,
not closed sales. They are the weakest input in the whole system. Every one is
flagged, and narrowing them with broker intel is the highest-value data
acquisition task in this project.
"""

from __future__ import annotations
import math
from collections.abc import Callable
from dataclasses import dataclass

from landcost import SiteConditions, cost_stack


# Finished-lot asking-price evidence, $ per lot, by county and lot size band.
# (low, high, confidence 0-1, note)
# Sources: listing observations and regional reporting captured during research.
# NOT closed sales. Texas is non-disclosure. Treat as a sanity envelope only.
LOT_PRICE_EVIDENCE: dict[str, dict[str, tuple[float, float, float, str]]] = {
    "Travis":     {"5ac": (325_000, 600_000, 0.45, "Lakeway/Dripping Springs asking $300-500k/ac for small tracts"),
                   "10ac": (450_000, 850_000, 0.35, "thin evidence")},
    "Comal":      {"5ac": (240_000, 420_000, 0.40, "Bulverde/Spring Branch corridor"),
                   "10ac": (350_000, 600_000, 0.30, "thin evidence")},
    "Hays":       {"5ac": (250_000, 450_000, 0.40, "Wimberley/Driftwood premium for views"),
                   "10ac": (380_000, 700_000, 0.30, "thin evidence")},
    "Kendall":    {"5ac": (230_000, 425_000, 0.35, "Boerne/Comfort"),
                   "10ac": (340_000, 620_000, 0.25, "thin evidence")},
    "Blanco":     {"5ac": (150_000, 300_000, 0.35, "county avg reported $8.5-14k/ac for view/water land"),
                   "10ac": (200_000, 400_000, 0.30, "thin evidence")},
    "Williamson": {"5ac": (260_000, 480_000, 0.35, "Liberty Hill/Georgetown fringe"),
                   "10ac": (380_000, 650_000, 0.25, "thin evidence")},
    "Guadalupe":  {"5ac": (170_000, 320_000, 0.30, "Seguin/Marion, flatter and cheaper"),
                   "10ac": (240_000, 450_000, 0.25, "thin evidence")},
    "Burnet":     {"5ac": (180_000, 400_000, 0.30, "wide — lake frontage distorts badly"),
                   "10ac": (260_000, 600_000, 0.25, "thin evidence")},
    "Gillespie":  {"5ac": (200_000, 420_000, 0.30, "Fredericksburg tourism premium"),
                   "10ac": (300_000, 600_000, 0.25, "thin evidence")},
    "Bandera":    {"5ac": (120_000, 260_000, 0.30, "recreational, steep terrain"),
                   "10ac": (170_000, 380_000, 0.25, "thin evidence")},
    "Medina":     {"5ac": (110_000, 240_000, 0.25, "thin evidence")},
    "Atascosa":   {"5ac": (85_000, 190_000, 0.25, "Eagle Ford area, weak lifestyle demand")},
    "Real":       {"5ac": (75_000, 180_000, 0.20, "very thin market, recreational only")},
}

SELLING_COST_PCT = 0.085          # brokerage, closing, marketing
ABSORPTION_MONTHS_PER_LOT = 1.6   # rural large-lot; slow


@dataclass
class DealTerms:
    target_margin: float = 0.25       # developer profit on revenue
    land_price_per_acre: float = 7_911.0    # Region 7, spring 2026, for the tables below; a score uses the tract's own
    hold_months: int = 18


def band_key(acres_per_lot: float) -> str:
    return "10ac" if acres_per_lot >= 7.5 else "5ac"


def analyse(county: dict, site: SiteConditions, terms: DealTerms) -> dict:
    land_basis = site.gross_acres * terms.land_price_per_acre
    cs = cost_stack(county, site, land_basis)
    cost_per_lot = cs["cost_per_lot"]

    # Required gross sale price per lot to clear target margin after selling cost
    required = cost_per_lot / (1.0 - terms.target_margin - SELLING_COST_PCT)

    apl = site.gross_acres / max(site.lot_count, 1)
    ev = LOT_PRICE_EVIDENCE.get(county["name"], {}).get(band_key(apl))
    if ev is None:
        return {"cost": cs, "required_price": required, "verdict": "NO_EVIDENCE",
                "score": None, "confidence": 0.0,
                "notes": [f"no lot price evidence for {county['name']} at {apl:.1f} ac/lot"]}

    lo, hi, ev_conf, ev_note = ev
    mid = (lo + hi) / 2.0
    notes = [f"evidence band ${lo:,.0f}-${hi:,.0f} ({ev_note})"]

    # Headroom: how far below the top of the evidenced band does required sit?
    # >0 means the required price is achievable within observed asking prices.
    headroom = (hi - required) / hi

    if required > hi:
        verdict = "DOES NOT PENCIL"
        score = 5.0
        notes.append(f"required ${required:,.0f}/lot EXCEEDS the top of the evidence band "
                     f"by {((required/hi)-1):.0%} — no observed price supports this")
    elif required > mid:
        verdict = "TOP OF MARKET REQUIRED"
        score = 25.0 + 25.0 * (hi - required) / max(hi - mid, 1.0)
        notes.append(f"required ${required:,.0f}/lot sits in the UPPER half of the band — "
                     f"needs best-in-submarket execution")
    else:
        verdict = "PENCILS"
        score = 55.0 + 45.0 * min(1.0, (mid - required) / max(mid - lo, 1.0))
        notes.append(f"required ${required:,.0f}/lot is below the band midpoint")

    absorption = site.lot_count * ABSORPTION_MONTHS_PER_LOT
    if absorption > terms.hold_months:
        score *= 0.85
        notes.append(f"absorption ~{absorption:.0f} mo exceeds {terms.hold_months} mo "
                     f"hold assumption — carry understated")

    # Confidence is capped by the WEAKEST input, which is always the price band.
    conf = min(ev_conf, 0.75)

    return {
        "cost": cs,
        "cost_per_lot": cost_per_lot,
        "required_price": required,
        "evidence_low": lo, "evidence_high": hi, "evidence_mid": mid,
        "headroom": headroom,
        "absorption_months": absorption,
        "verdict": verdict,
        "score": max(0.0, min(100.0, score)),
        "confidence": conf,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# dsl-2: the development test, on the land that can be developed, in the lot
# product the price evidence describes, over the time it would take to sell.
#
# What analyse() above got wrong for a large tract, measured on Burnet:
#   * lots = gross acres / the legal minimum lot. A 3,868-acre ranch became
#     3,868 one-acre lots, with no floodplain, steep ground or streets taken out.
#   * the price test compared that ONE-acre lot's required price with Burnet's
#     FIVE-acre-lot asking prices (band_key sends everything under 7.5 ac/lot
#     to the "5ac" band).
#   * carry was costed over an 18-month hold while its own absorption estimate
#     said 6,189 months — and the 0.85 haircut that "corrected" it was a guess.
#
# analyse_development fixes the arithmetic it can support and refuses the
# verdict it cannot:
#   1. net developable acres = gross less the MEASURED floodplain and ground
#      over 15%; a constraint that was not measured is not subtracted and is
#      named as such.
#   2. the lot product is the one the price evidence is about (5 ac, 10 ac),
#      and never below the county's legal minimum; streets come out at the
#      county's right-of-way width over the cost model's own centreline length.
#   3. the sell-out is lots x ABSORPTION_MONTHS_PER_LOT, and the capital and the
#      taxes on the land are costed over it (landcost.carry_costs reads
#      months_to_buildout); the bond for the roads is one year's.
#   4. ABSORPTION_MONTHS_PER_LOT has no cited source. Where the sell-out it
#      implies is longer than the 18-month hold the price evidence and the
#      margin test describe, the verdict rests on that unsourced number more
#      than on anything measured, so it is returned as INSUFFICIENTLY
#      SUPPORTED: every figure is still shown, the score is None, and the
#      engine imputes its no-evidence prior and widens the band.
# ---------------------------------------------------------------------------

SUPPORTED_SELLOUT_MONTHS = 18          # the hold the margin test and the asking-price bands describe
LOT_PRODUCTS = {"5ac": 5.0, "10ac": 10.0}   # the lot size each evidence band is about
SQFT_PER_ACRE = 43_560.0


def analyse_development(county: dict, *, gross_acres: float, land_value: float | None,
                        net_acres: float, min_lot_ac: float, terrain: str, aquifer: str,
                        water_source: str, over_edwards_recharge: bool = False,
                        max_lots: Callable[[float], int | None] | None = None) -> dict:
    """The dsl-2 development test. Returns a dict with `verdict`, `score`
    (None unless supported), `supported`, the chosen product's figures and
    every product tried, each with its assumptions.

    `max_lots(lot_acres)`: the most lots of a size the county's rule lets one plat of the tract have
    (landspec.most_lots; None = no cap known). A cap on their number can lie under what fits by area: Kendall lets a
    lot on a well be three acres and a plat have one to every ten, and until 2026-12-29 the test sold 35 five-acre lots
    on 200 acres there where 20 can be platted, with the land's price spread over all 35."""
    from landcost import road_geometry
    bands = LOT_PRICE_EVIDENCE.get(county["name"], {})
    out = {"net_acres": net_acres, "gross_acres": gross_acres, "products": [],
           "absorption_months_per_lot": ABSORPTION_MONTHS_PER_LOT,
           "absorption_source": "model constant, no cited source (rural large-lot estimate)",
           "supported_sellout_months": SUPPORTED_SELLOUT_MONTHS}
    if not land_value or gross_acres <= 0:
        out.update(verdict="NO_LAND_BASIS", score=None, supported=False,
                   why="no assessed land value — the cost stack has no land basis")
        return out
    if not bands:
        out.update(verdict="NO_PRICE_EVIDENCE", score=None, supported=False,
                   why=f"no finished-lot price evidence for {county['name']}")
        return out
    per_acre = land_value / gross_acres
    for key, lot_ac in LOT_PRODUCTS.items():
        if key not in bands:
            continue
        if lot_ac < min_lot_ac:
            out["products"].append({"product": key, "skipped": f"{lot_ac:g}-acre lots are below the legal minimum {min_lot_ac:g} ac"})
            continue
        lots0 = int(net_acres // lot_ac)
        if lots0 < 1:
            # THE ACRES AS THEY ARE, AND ONE IN THE SINGULAR (2026-12-15). Rounded to a whole number, 4.9 net acres
            # read "5 net acres hold no 5-acre lot" and 1.3 read "1 net acres". The figure is said to a tenth, and
            # where a tenth rounds it up to the lot it is said to be just under it.
            tenth = round(net_acres, 1)
            shown = f"{tenth:g}" if tenth < lot_ac else f"just under {lot_ac:g}"
            one = shown == "1"
            out["products"].append({"product": key, "skipped": f"{shown} net acre{'' if one else 's'} "
                                                               f"hold{'s' if one else ''} no {lot_ac:g}-acre lot"})
            continue

        def laid_out(n: int) -> tuple[float, float, float, int]:
            """The street of n lots: its feet, its right-of-way in feet and in acres, the lots that fit beside it."""
            site = SiteConditions(gross_acres=net_acres, lot_count=n, terrain=terrain, aquifer=aquifer,
                                  water_source=water_source, over_edwards_recharge=over_edwards_recharge)
            lf, std = road_geometry(county, site)
            row_ft = float(std.get("min_row_ft", 60))
            row_ac = lf * row_ft / SQFT_PER_ACRE
            return lf, row_ft, row_ac, int(max(net_acres - row_ac, 0.0) // lot_ac)

        lf, row_ft, row_ac, by_area = laid_out(lots0)
        cap = max_lots(lot_ac) if max_lots else None
        if cap is not None and cap < 1:
            out["products"].append({"product": key, "skipped":
                                    f"the county's rule lets no {lot_ac:g}-acre lot be platted here"})
            continue
        lots = by_area
        if cap is not None and cap < by_area:         # the street of the lots that may be platted, not of all that fit
            lf, row_ft, row_ac, _ = laid_out(cap)
            lots = cap
        if lots < 1:
            out["products"].append({"product": key, "skipped": "no lot remains after the street right-of-way"})
            continue
        sellout = lots * ABSORPTION_MONTHS_PER_LOT
        site = SiteConditions(gross_acres=net_acres, lot_count=lots, terrain=terrain, aquifer=aquifer,
                              water_source=water_source, over_edwards_recharge=over_edwards_recharge,
                              months_to_buildout=int(max(SUPPORTED_SELLOUT_MONTHS, round(sellout))))
        # Land basis is the WHOLE tract's assessed value: the buyer pays for the
        # floodplain and the hillside too.
        cs = cost_stack(county, site, per_acre * gross_acres)
        required = cs["cost_per_lot"] / (1.0 - DealTerms.target_margin - SELLING_COST_PCT)
        lo, hi, ev_conf, ev_note = bands[key]
        mid = (lo + hi) / 2.0
        if required > hi:
            verdict, score = "DOES NOT PENCIL", 5.0
        elif required > mid:
            verdict, score = "TOP OF MARKET REQUIRED", 25.0 + 25.0 * (hi - required) / max(hi - mid, 1.0)
        else:
            verdict, score = "PENCILS", 55.0 + 45.0 * min(1.0, (mid - required) / max(mid - lo, 1.0))
        supported = sellout <= SUPPORTED_SELLOUT_MONTHS
        out["products"].append({
            "product": key, "lot_acres": lot_ac, "lots": lots, "capped": lots < by_area,
            "street_row_acres": round(row_ac, 1),
            "row_width_ft": row_ft, "street_centreline_lf": round(lf),
            "sellout_months": round(sellout), "phases_of_18_months": int(math.ceil(sellout / 18.0)),
            "cost_per_lot": round(cs["cost_per_lot"]), "carry_total": round(cs["carry"]),
            "required_price": round(required), "evidence_low": lo, "evidence_high": hi,
            "evidence_confidence": ev_conf, "evidence_note": ev_note + " — asking prices, not closed sales",
            "verdict": verdict, "score": round(max(0.0, min(100.0, score)), 1), "supported": supported})
    tried = [p for p in out["products"] if "lots" in p]
    if not tried:
        out.update(verdict="NO_PRODUCT", score=None, supported=False,
                   why="no lot product with price evidence fits this tract")
        return out
    ok = [p for p in tried if p["supported"]]
    best = max(ok or tried, key=lambda p: p["score"])
    out["chosen"] = best
    if ok:
        out.update(verdict=best["verdict"], score=best["score"], supported=True,
                   confidence=min(bands[best["product"]][2], 0.75))
    else:
        out.update(verdict="INSUFFICIENTLY SUPPORTED", score=None, supported=False,
                   why=(f"selling {best['lots']:,} {best['lot_acres']:g}-acre lots takes ~{best['sellout_months']:,} months "
                        f"at the model's unsourced {ABSORPTION_MONTHS_PER_LOT} months per lot — past the "
                        f"{SUPPORTED_SELLOUT_MONTHS}-month hold the price evidence describes; a market absorption "
                        f"study is needed before this tract's economics can be scored"))
    return out


def render(r: dict, county_name: str) -> None:
    print(f"\n{county_name}")
    print("-" * 62)
    if r["score"] is None:
        print(f"  {r['verdict']}")
        for n in r["notes"]:
            print(f"    {n}")
        return
    print(f"  cost per finished lot     ${r['cost_per_lot']:>11,.0f}")
    print(f"  required sale price       ${r['required_price']:>11,.0f}"
          f"   (25% margin + 8.5% selling)")
    print(f"  evidence band             ${r['evidence_low']:>11,.0f}"
          f" - ${r['evidence_high']:,.0f}")
    print(f"  VERDICT                    {r['verdict']}")
    print(f"  financial sub-score        {r['score']:.1f}   confidence {r['confidence']:.2f}")
    for n in r["notes"]:
        print(f"    - {n}")


if __name__ == "__main__":
    import yaml
    spec = yaml.safe_load(open("county_rules.yaml"))
    terms = DealTerms()

    print("=" * 62)
    print("BREAKEVEN ANALYSIS — 40 ac, hilly, Trinity wells, aerobic OSSF")
    print("=" * 62)

    for name, lots, edw in (("Comal", 7, True), ("Travis", 8, False),
                            ("Hays", 8, False), ("Blanco", 8, False),
                            ("Bandera", 8, False), ("Atascosa", 8, False)):
        c = next(x for x in spec["counties"] if x["name"] == name)
        site = SiteConditions(gross_acres=40, lot_count=lots, terrain="hilly",
                              over_edwards_recharge=edw)
        render(analyse(c, site, terms), name)

    print("\n" + "=" * 62)
    print("WHAT WOULD MAKE COMAL WORK? — sensitivity on the deal")
    print("=" * 62)
    c = next(x for x in spec["counties"] if x["name"] == "Comal")
    base_site = SiteConditions(gross_acres=40, lot_count=7, terrain="hilly",
                               over_edwards_recharge=True)
    b = analyse(c, base_site, terms)
    print(f"  baseline required ${b['required_price']:,.0f}  [{b['verdict']}]")

    variants = [
        ("flat terrain instead of hilly",
         SiteConditions(gross_acres=40, lot_count=7, terrain="flat", over_edwards_recharge=True), terms),
        ("public water instead of wells",
         SiteConditions(gross_acres=40, lot_count=7, terrain="hilly",
                        water_source="public_water_ccn", distance_to_waterline_ft=2500,
                        over_edwards_recharge=True), terms),
        ("not over Edwards recharge",
         SiteConditions(gross_acres=40, lot_count=7, terrain="hilly",
                        over_edwards_recharge=False), terms),
        ("land at $5,000/ac instead of $7,911",
         base_site, DealTerms(land_price_per_acre=5_000)),
        ("accept 15% margin instead of 25%",
         base_site, DealTerms(target_margin=0.15)),
        ("120 ac / 21 lots (scale)",
         SiteConditions(gross_acres=120, lot_count=21, terrain="hilly",
                        over_edwards_recharge=True), terms),
    ]
    for label, s2, t2 in variants:
        r = analyse(c, s2, t2)
        delta = r["required_price"] - b["required_price"]
        print(f"  {label:<38} ${r['required_price']:>9,.0f}  {delta:>+9,.0f}  [{r['verdict']}]")

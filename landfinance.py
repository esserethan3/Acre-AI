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
    land_price_per_acre: float = 7_911.0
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

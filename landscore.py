#!/usr/bin/env python3
"""
landscore — the 0-100 layer.

Sits on top of landspec.py. Gates decide whether a parcel is scoreable at all;
this decides how good it is, and under WHICH STRATEGY.

Three principles carried from the spec:

  1. A single number is what you SHOW. Six sub-scores are what you REASON with.
  2. The same parcel scores differently under different exit strategies. A score
     without a strategy attached is meaningless.
  3. Incomplete data produces a BAND, not a point. The width of the band is the
     honest expression of what we don't know. Never collapse it silently.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from landlocation import score_location_full
from landspec import (Parcel, Ownership, load, run_gates, yield_bound, walk_provenance,
                      is_stale, attenuate)


# ------------------------------------------------------------- strategies ----
# Weights sum to 1.0 within each profile. These are EXPERT PRIORS, not fitted
# values. Do not tune them by intuition once real deal outcomes exist — refit
# them against realized IRR.

STRATEGIES: dict[str, dict[str, float]] = {
    "develop_and_sell_lots": {
        "location": 0.22, "physical": 0.18, "water": 0.20,
        "entitlement": 0.20, "financial": 0.15, "acquisition": 0.05,
    },
    "hold_and_entitle": {
        "location": 0.28, "physical": 0.12, "water": 0.22,
        "entitlement": 0.13, "financial": 0.10, "acquisition": 0.15,
    },
    "recreational_hold": {
        "location": 0.12, "physical": 0.30, "water": 0.25,
        "entitlement": 0.03, "financial": 0.20, "acquisition": 0.10,
    },
    "ag_exempt_split": {
        "location": 0.18, "physical": 0.20, "water": 0.15,
        "entitlement": 0.27, "financial": 0.15, "acquisition": 0.05,
    },
}


@dataclass
class SubScore:
    name: str
    value: float | None          # 0-100, or None when undeterminable
    drivers: list[str] = field(default_factory=list)
    penalties: list[str] = field(default_factory=list)
    confidence: float = 1.0      # 0-1


def clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


# ---- one ladder for every engine that prints a quantity ----------------------
# The same defect reached five surfaces because each carried its own format
# string: "0 acres on the roll" in the readiness engine, "gas pipeline 0 m" on
# the industrial card, "0 acres — a small interest whatever is under it" on the
# energy card, "about 0 by 0 miles" on the map and "Elevation 0 m" in the memo.
# Every engine already imports this module, so this is where the ladder lives.

def num(v) -> float | None:
    """A float, or None for anything that is not one — never a zero."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f == f else None


def metres(v) -> str:
    """Metres, where rounding to a whole number would round the fact away.

    A gas pipeline 0.2 m from the centroid printed "0 m", which reads as
    missing data rather than as a line crossing the tract — and it is the
    closest thing on the row, so it is the one that most needed saying."""
    n = num(v)
    return "an unrecorded distance" if n is None else "under a metre" if n < 1 else f"{n:,.0f} m"


def acres_phrase(v) -> str:
    """A tract's acreage at the precision the roll recorded, with its noun.

    "%,.0f acres" reads fine for a ranch and lies about everything smaller: a
    parcel the roll records as 0.014 acres rendered "0 acres", and every value
    from 0.5 to 1.49 rendered "1 acres" — wrong number and wrong plural at
    once."""
    a = num(v)
    if a is None:
        return "no acreage on the roll"
    if a == 1:
        return "1 acre"
    if a < 1:
        return f"{a:,.2f} acres"
    if a < 10:
        return f"{a:,.1f} acres"
    return f"{a:,.0f} acres"


def figure(v) -> str:
    """A quantity with no unit, for a sentence that supplies its own — two
    decimals below one, one below ten, whole above."""
    n = num(v)
    if n is None:
        return "an unrecorded number"
    if abs(n) < 1:
        return f"{n:,.2f}"
    if abs(n) < 10:
        return f"{n:,.1f}"
    return f"{n:,.0f}"


def volts(v) -> float | None:
    """A line voltage in kV, or None when the source did not know one.

    HIFLD's transmission layer writes -999999 where the voltage is unrecorded,
    and grid_bulk stamped that straight through: 23,033 parcels across 41
    counties — Bexar and Dallas among them — carried it, and the popup read
    "distribution only — -999,999 kV 4,012 m" because every reader tested the
    value for truthiness and -999999 is true. A voltage at or below zero is
    not a voltage; it is the absence of one, and it must read that way.
    """
    n = num(v)
    return n if n is not None and n > 0 else None


def searched(cap_m: float) -> str:
    """A pass's search radius as whole miles, ALWAYS ROUNDED DOWN.

    A sentence that reports an absence makes a claim about everything inside a
    circle, so the circle it names must never be wider than the one the pass
    actually swept. facilities_bulk stops at 40,000 m; "no rail within 25 mi"
    overstated that by 0.15 mi, and a line sitting at 24.9 mi fell in the gap —
    found by nobody, denied by the popup. Flooring gives away a little reach
    and keeps the sentence true. Callers pass the pass's own constant so the
    two can never drift apart.
    """
    return f"{int(float(cap_m) / 1609.344)} mi"


# ------------------------------------------------------------- sub-scores ----

def _apply_well_evidence(parcel: Parcel, s: float, conf: float,
                         drivers: list, pens: list, no_district: bool) -> tuple[float, float]:
    """Fold drillers'-report evidence into the water sub-score.

    This is physical evidence — wells people actually drilled and completed —
    so it is the right thing to move a score that otherwise rests on regulatory
    posture. Deliberately modest: neighbours' wells tell you groundwater is
    reachable, not that YOUR well will produce, and never that a permit will
    issue. A moratorium still gates regardless of how many wells surround you.
    """
    n = parcel.area_supply_well_count
    depth = parcel.area_well_median_depth_ft

    if parcel.existing_well:
        s += 12
        drivers.append("existing water well of record on the parcel — proven supply, "
                       "and a drilling cost already paid")
    if n is None:
        # No evidence either way. In a no-GCD county that ignorance is the whole
        # problem, so leave the low confidence exactly where it is.
        return s, conf

    if n == 0:
        s -= 6
        pens.append("no completed supply wells on record within ~1 mile "
                    "(reports begin 2001, so this is weak evidence, not proof)")
    elif n >= 25:
        s += 8
        drivers.append(f"{n} completed supply wells within ~1 mile — groundwater "
                       "demonstrably reachable here")
    elif n >= 5:
        s += 4
        drivers.append(f"{n} completed supply wells within ~1 mile")

    if depth is not None:
        if depth >= 600:
            s -= 10
            pens.append(f"neighbouring wells median ~{depth:.0f} ft — deep, expensive, "
                        "and typical of a stressed formation")
        elif depth >= 350:
            s -= 5
            pens.append(f"neighbouring wells median ~{depth:.0f} ft")
        elif depth <= 150:
            s += 5
            drivers.append(f"neighbouring wells median only ~{depth:.0f} ft — shallow "
                           "and cheap to drill")
        # Evidence raises confidence, but a county with no district still cannot
        # tell you whether that water is MANAGED — cap accordingly.
        conf = min(0.75, conf + 0.20) if no_district else min(1.0, conf + 0.10)
    return s, conf


def score_water(county: dict, parcel: Parcel) -> SubScore:
    """
    The one that must not be naive.

    A county with NO groundwater district scores on PHYSICAL evidence only.
    Absence of regulation is absence of management, never a passing grade.
    """
    s, drivers, pens, conf = 60.0, [], [], 1.0
    gcds = county.get("groundwater_districts", []) or []
    has_district = any(g.get("district_type") not in (None, "none") for g in gcds)

    if parcel.water_strategy == "public_water_ccn":
        s = 85.0
        drivers.append("public water CCN — insulated from GCD drought regime")
        return SubScore("water", s, drivers, pens, conf)

    if not has_district:
        # Williamson case. Do NOT reward the absence of a drought stage.
        s = 45.0
        pens.append("NO GCD — unmanaged and unmeasured, not abundant")
        conf = 0.45
        stress = county.get("aquifer_stress_indicators")
        if stress:
            s -= 15.0
            pens.append("documented aquifer stress indicators present")
        if county.get("engine_warning", {}).get("id") == "NO_GCD_IS_NOT_WATER_AVAILABILITY":
            pens.append("explicit engine warning: do not score regulatory silence as availability")
        # Physical evidence is the ONLY thing that should move this case, and it is
        # exactly what drillers' reports provide. Regulatory silence still earns
        # nothing; actual completed supply wells nearby earn a little.
        s, conf = _apply_well_evidence(parcel, s, conf, drivers, pens, no_district=True)
        return SubScore("water", clamp(s), drivers, pens, conf)

    # BUGFIX 2026-07-21. Previously only feeds explicitly flagged
    # `runtime_required` cut confidence when unpolled. Every other district with a
    # null stage fell through to the neutral default at FULL confidence — the
    # exact silent-default failure this sub-score exists to prevent. Comal was
    # scoring 60.0/conf 1.00 on two unpolled districts. Now: ANY district whose
    # stage cannot be resolved reduces confidence, flag or no flag.
    unpolled: list[str] = []

    for g in gcds:
        if g.get("district_type") in (None, "none"):
            continue
        feed = g.get("live_feed") or {}
        stage = (feed.get("current_stage") or {}).get("value")
        # How well the source was READ is part of what the reading says. A stage
        # lifted from an undated district announcement (Central Texas GCD, 0.7)
        # must not produce the same confidence as the EAA's live widget (0.9),
        # and neither should reach 1.00 — before this, both did. Attenuate
        # rather than floor, so two shaky feeds compound instead of the second
        # one being free.
        fc = ((feed.get("current_stage") or {}).get("provenance") or {}).get("feed_confidence")
        if stage is not None and isinstance(fc, (int, float)) and 0 < fc < 1:
            conf = attenuate(conf, float(fc))
        moratorium = (feed.get("new_permit_moratorium") or {}).get("value")
        curtail = (feed.get("curtailment_pct") or {}).get("value")
        resolved = False

        if moratorium:
            s = 5.0; resolved = True
            pens.append(f"{g['district_name']}: NEW PERMIT MORATORIUM")
        elif isinstance(stage, str):
            resolved = True
            st = stage.upper()
            if "EMERGENCY" in st:
                s = min(s, 15.0); pens.append(f"{g['district_name']}: emergency stage")
            elif "STAGE 5" in st or "STAGE 4" in st:
                s = min(s, 30.0); pens.append(f"{g['district_name']}: {stage}")
            elif "STAGE 3" in st:
                s = min(s, 45.0); pens.append(f"{g['district_name']}: {stage}")
            else:
                drivers.append(f"{g['district_name']}: {stage}")

        if isinstance(curtail, dict) and curtail:
            # A district that ORDERS a 20% cut and one that RECOMMENDS a 20% cut
            # have not done the same thing to a future permit holder, and this
            # priced them identically. Hill Country UWCD "recommends a 20%
            # reduction... encourages all permit holders to comply" — real, worth
            # scoring, but not enforceable against a permit the way the EAA's
            # critical-period reduction is. Parsers key a recommendation under
            # `voluntary_*`; here it carries half the weight and says which it is,
            # because a popup line reading "curtailment up to 20%" on a voluntary
            # measure is the map asserting a restriction nobody imposed.
            vol = {k: v for k, v in curtail.items() if str(k).startswith("voluntary")}
            req = {k: v for k, v in curtail.items() if not str(k).startswith("voluntary")}
            if req:
                worst = max(req.values())
                s -= worst * 0.25
                pens.append(f"curtailment up to {worst}%")
            if vol:
                worst_v = max(vol.values())
                s -= worst_v * 0.125
                pens.append(f"{worst_v}% reduction requested (voluntary)")
            resolved = True

        if not resolved:
            unpolled.append(g["district_name"])

    if unpolled:
        # Confidence falls with the SHARE of governing districts we cannot see,
        # and the neutral default is pulled downward — an unseen Hill Country
        # district in 2026 is more likely to be restricted than unrestricted.
        share = len(unpolled) / max(1, len([g for g in gcds
                                            if g.get("district_type") not in (None, "none")]))
        conf = min(conf, 1.0 - 0.55 * share)
        s -= 10.0 * share
        for name in unpolled:
            pens.append(f"{name}: STAGE NOT POLLED — provisional")

    # Either the county-wide flag or this parcel's own point-in-PGMA answer;
    # the penalty applies once, whichever said so.
    if county.get("pgma_status") or parcel.in_pgma:
        s -= 12.0
        pens.append("inside a designated Priority Groundwater Management Area")

    # Drillers'-report evidence applies here too, but a moratorium has already
    # driven s to 5.0 and must stay dominant: no number of neighbouring wells
    # makes a permit issue. Skip the uplift when a district is refusing permits.
    if s > 10.0:
        s, conf = _apply_well_evidence(parcel, s, conf, drivers, pens, no_district=False)

    return SubScore("water", clamp(s), drivers, pens, conf)


def score_physical(county: dict, parcel: Parcel) -> SubScore:
    s, conf, drivers, pens = 70.0, 1.0, [], []
    usable = parcel.gross_acres * (1.0 - parcel.sfha_fraction)
    if parcel.sfha_fraction > 0.30:
        s -= 25; pens.append(f"{parcel.sfha_fraction:.0%} floodplain")
    elif parcel.sfha_fraction > 0.10:
        s -= 10; pens.append(f"{parcel.sfha_fraction:.0%} floodplain")
    else:
        drivers.append("minimal floodplain")

    # UNMEASURED IS NOT ZERO. road_frontage_ft defaulted to 0.0, so every parcel
    # the frontage pass had not reached took this 20-point penalty as though it
    # had been measured and found landlocked — on a field frontage_bulk
    # deliberately leaves ABSENT because it cannot tell a landlocked tract from
    # a street TxDOT does not carry.
    if parcel.road_frontage_ft is None:
        conf = attenuate(conf, 0.85)
        pens.append("road frontage not measured — no platting-trigger deduction "
                    "applied either way")
    elif parcel.road_frontage_ft >= 500:
        s += 8; drivers.append(f"{parcel.road_frontage_ft:.0f} ft road frontage")
    elif parcel.road_frontage_ft < 50:
        # The trigger is a county rule, so name the county rather than the one
        # this line was first written for.
        s -= 20
        pens.append(f"measured under 50 ft frontage — platting trigger in "
                    f"{county.get('name', 'this county')}")

    # Terrain. In the Hill Country this is the deduction that separates a buildable
    # tract from a scenic one you cannot cost-effectively develop.
    sl = parcel.avg_slope_pct
    if sl is None:
        conf = attenuate(conf, 0.80)
        pens.append("slope not measured — terrain deduction not applied")
    elif sl > 25:
        s -= 22; usable *= 0.55
        pens.append(f"severe slope ~{sl:.0f}% — heavy cut/fill, low net-developable")
    elif sl > 15:
        s -= 12; usable *= 0.72
        pens.append(f"steep slope ~{sl:.0f}%")
    elif sl > 8:
        s -= 5; usable *= 0.88
        pens.append(f"rolling terrain ~{sl:.0f}%")
    else:
        s += 3; drivers.append(f"gentle terrain ~{sl:.0f}%")

    # Water frontage. On the Highland Lakes this is the dominant value driver, and
    # the spec flags it (Burnet, Blanco) — model it as an explicit premium.
    wf = parcel.water_frontage_ft
    if wf is not None and wf > 0:
        if wf >= 200:
            s += 16; drivers.append(f"~{wf:.0f} ft water frontage — prime lakefront")
        elif wf >= 75:
            s += 10; drivers.append(f"~{wf:.0f} ft water frontage")
        else:
            s += 5; drivers.append(f"~{wf:.0f} ft water frontage (limited)")

    if usable >= 50:
        s += 5; drivers.append(f"{usable:.0f} usable acres")

    # Severed minerals. In Texas the mineral estate is dominant: an active lease
    # lets the lessee occupy the surface as reasonably necessary to produce, and
    # the surface owner cannot say no. That is a live constraint on a subdivision
    # plan, not a title footnote. Unknown lowers confidence rather than scoring.
    ml = parcel.mineral_lease_active
    if ml is None:
        conf = attenuate(conf, 0.85)
        pens.append("mineral lease status not checked")
    elif ml:
        s -= 14
        pens.append("active mineral lease — dominant estate may occupy the surface")
    else:
        drivers.append("no active mineral lease of record")

    return SubScore("physical", clamp(s), drivers, pens, conf)


def score_entitlement(county: dict, parcel: Parcel) -> SubScore:
    """Friction. High score = LOW friction."""
    s, drivers, pens = 65.0, [], []
    plat = county.get("platting", {}) or {}

    if (plat.get("amendment_in_progress") or {}).get("value"):
        s -= 18; pens.append("rules actively being rewritten")
    if plat.get("preliminary_plan_required", {}).get("value") is False:
        s += 8; drivers.append("no preliminary plan prerequisite")
    if plat.get("vesting"):
        s += 6; drivers.append("ch. 245 vesting expressly honored")

    exemptions = plat.get("exemptions_available") or []
    ten_ac = [e for e in exemptions if "10" in str(e.get("exemption_id", ""))
              or "TEN" in str(e.get("exemption_id", "")).upper()]
    if ten_ac:
        s += 12; drivers.append("10-acre platting exemption available")
    if len(exemptions) >= 6:
        s += 6; drivers.append(f"{len(exemptions)} platting exemptions catalogued")

    pp = county.get("public_process") or {}
    if pp.get("applicant_sponsored_public_meeting_required_if"):
        s -= 10; pens.append("mandatory applicant public meeting over threshold")
    if pp.get("precinct_commissioner_contact"):
        s -= 5; pens.append("pre-filing commissioner contact required")

    if parcel.over_edwards_recharge:
        s -= 12; pens.append("Edwards recharge zone — WPAP gate")

    fiscal = county.get("fiscal_surety") or {}
    if fiscal.get("construction_deadline"):
        s -= 8; pens.append("12-month construction clock on surety")

    return SubScore("entitlement", clamp(s), drivers, pens)


def _terrain_class(slope_pct: float | None) -> str:
    """landcost prices earthwork per terrain band; the DEM gives a percentage."""
    if slope_pct is None:
        return "rolling"                 # landcost's own default
    if slope_pct < 3.0:
        return "flat"
    if slope_pct < 8.0:
        return "rolling"
    if slope_pct < 15.0:
        return "hilly"
    return "steep"


def _pro_forma(county: dict, parcel: Parcel, lots: int) -> dict | None:
    """Run the real cost stack and lot-price test. None when it cannot answer.

    landcost and landfinance have modelled roads, wells, OSSF, soft costs, carry
    and a required-price-vs-evidence test all along — 629 lines of it — and
    nothing imported them. score_financial graded on lot density plus two county
    flags, which in Burnet is identical for every parcel, so `financial` was 75
    across the whole county: a third constant beside water and entitlement.
    """
    try:
        from landcost import SiteConditions
        from landfinance import analyse, DealTerms
    except ImportError:
        return None

    acres = parcel.gross_acres or 0.0
    if acres <= 0 or lots <= 0:
        return None

    # A REAL land basis is required. Land is the single largest line in the
    # stack, so substituting landfinance's flat corridor default is not a
    # widened band, it is a wrong number: at $7,911/ac the model priced Travis
    # land at roughly a fifth of reality and flipped its verdict from DOES NOT
    # PENCIL to PENCILS, lifting the county's exported scores 61.3-64.1 ->
    # 66.1-67.7. A pro forma whose biggest input is invented is not a pro forma.
    # Only Burnet carries assessed land values today; everywhere else this
    # correctly declines and score_financial falls back to the heuristic.
    if not parcel.land_value or acres <= 0:
        return None
    per_acre = parcel.land_value / acres
    if not (500.0 <= per_acre <= 250_000.0):    # obvious junk in either direction
        return None
    terms = DealTerms(land_price_per_acre=per_acre)

    site = SiteConditions(
        gross_acres=acres,
        lot_count=lots,
        terrain=_terrain_class(parcel.avg_slope_pct),
        aquifer=(county.get("primary_aquifers") or ["Trinity"])[0].split()[0],
        water_source=parcel.water_strategy,
        over_edwards_recharge=parcel.over_edwards_recharge,
    )
    try:
        return analyse(county, site, terms)
    except Exception:
        return None                              # never let the pro forma break scoring


# Where the financial sub-score starts when the pro forma CANNOT run for want of
# an assessed land value, replacing the 60.0 the normal path opens at.
#
# Anchored on the measured distribution rather than picked: across 2,257 Burnet
# parcels where the pro forma did produce a verdict, financial ran a median of
# 37.6 and a mean of 31.0 -- only 363 of 1,491 PENCIL, 599 need top of market and
# 529 do not pencil at all. The heuristic on those same parcels sat at 75.0.
#
# 25.0 plus the heuristic's own density credit lands a typical parcel near 40,
# just above the measured median, which is the right side of the line to err on:
# close enough to rank sensibly, low enough that "we could not test the
# economics" never outscores "we tested them and they work". Deliberately round
# rather than back-solved to Burnet's exact median, because this constant has to
# survive counties whose land is not priced like Burnet's.
FINANCIAL_NO_BASIS_BASE = 25.0


def score_financial(county: dict, parcel: Parcel, yb: dict) -> SubScore:
    s, drivers, pens, conf = 60.0, [], [], 1.0
    ul = yb.get("underwritable_lots")

    # The real economics first: cost stack -> required lot price -> does that
    # price exist in this submarket? A verdict beats a density heuristic.
    if ul:
        pf = _pro_forma(county, parcel, int(ul))
        if pf and pf.get("score") is not None:
            drivers.append(f"{pf['verdict'].lower()}: needs "
                           f"${pf['required_price']:,.0f}/lot vs evidence "
                           f"${pf['evidence_low']:,.0f}-${pf['evidence_high']:,.0f}")
            drivers.append(f"all-in ${pf['cost']['cost_per_lot']:,.0f}/lot "
                           f"({pf['cost']['accuracy'].split('—')[0].strip()})")
            for n in pf["notes"][1:]:
                (pens if pf["verdict"] != "PENCILS" else drivers).append(n)
            # The price band is asking-price evidence, not closed comps, and its
            # own confidence is 0.20-0.45. Carry that through honestly: a
            # pro-forma verdict built on thin price evidence must not read as
            # more certain than the heuristic it replaces.
            return SubScore("financial", clamp(pf["score"]), drivers, pens,
                            attenuate(conf, max(pf["confidence"], 0.15)))
        if pf:
            # The cost stack ran but no price band covers this county at this lot
            # size, so we know what it costs and nothing about what it sells for.
            # Falling back to the density heuristic is right; doing so at full
            # confidence is not — that is the silent-default failure this engine
            # exists to avoid.
            conf = attenuate(conf, 0.5)
            pens.append(f"no lot-price evidence for {county['name']} at this lot size — "
                        f"cost model ran, market test could not")
        elif not parcel.land_value:
            # No land basis -> no economic verdict, only a yield heuristic. Two
            # things have to give way, and the old code moved neither far enough.
            #
            # The ANCHOR. Starting at 60 and climbing for density put this path
            # at a median of 75.0 on the very parcels whose real pro forma scored
            # 37.6 -- higher than the measured path on 100% of 1,491 Burnet
            # parcels, by a mean of 43.9 points. The heuristic answers an easier
            # question (can lots fit) than the verdict it stands in for (do the
            # economics work), so it must not score as though it had passed the
            # harder test. Re-anchored to FINANCIAL_NO_BASIS_BASE.
            #
            # The CONFIDENCE. The fallback was reporting 0.60 against the pro
            # forma's own 0.30 -- the substitute was twice as sure as the model
            # it replaced. A path that knows strictly less must be strictly less
            # confident, so it now lands below the pro forma's floor.
            s = FINANCIAL_NO_BASIS_BASE
            conf = attenuate(conf, 0.25)
            pens.append("no assessed land value — the pro forma cannot run without a "
                        "land basis, so this is a yield heuristic, not an economic verdict")

    if ul is None:
        conf = 0.3
        pens.append("no underwritable lot count — county minimum unknown")
    else:
        density = ul / parcel.gross_acres if parcel.gross_acres else 0
        if density >= 0.5:
            s += 15; drivers.append(f"{density:.2f} lots/acre achievable")
        elif density >= 0.2:
            s += 5; drivers.append(f"{density:.2f} lots/acre")
        else:
            s -= 12; pens.append(f"only {density:.2f} lots/acre — large-lot economics")

    fees = county.get("fee_incentive_structure") or {}
    if fees.get("reduced_fees_if_covenants_qualify"):
        s += 8; drivers.append("fee reduction available for covenant package")

    if (county.get("platting", {}).get("water_availability_testing_requirement")):
        s -= 15; pens.append("test/monitor well program required pre-plat")

    return SubScore("financial", clamp(s), drivers, pens, conf)


def score_location(county: dict, parcel: Parcel) -> SubScore:
    """Gravity accessibility over real job centers. See landlocation.py."""
    loc = getattr(parcel, "location", None)
    if loc is None:
        etj = county.get("etj_cities") or []
        s = 55.0 + (12 if len(etj) >= 8 else (-12 if len(etj) <= 2 else 0))
        return SubScore("location", clamp(s), [],
                        ["no coordinates supplied — falling back to municipality proxy"],
                        confidence=0.25)
    v, d, p, c = score_location_full(county, loc)
    return SubScore("location", v, d, p, c)


# ---------------------------------------------------------------------------
# ACQUISITION — the column that turns a filter into a pipeline.
#
# This scores LIKELIHOOD THE PARCEL BECOMES AVAILABLE, which is what separates
# this from a listing site with a filter. Most valuable land is not for sale;
# the question is which owners are closest to a transaction.
#
# CONDUCT NOTE, and it is load-bearing rather than decorative:
# several of the strongest signals here — probate, fractional heir ownership,
# tax delinquency — are markers of bereavement, family dislocation, or
# financial distress. They are real and they are public record, and ignoring
# them would be pretending. But a high score on those signals is NOT a green
# light to move fast. Texas heir property under Prop. Code ch. 23A is often
# held by families who do not know what they own or that they own it, and the
# industry's worst behaviour lives exactly here.
#
# So the sub-score returns a `conduct` band alongside the number. Parcels in
# the SENSITIVE band are routed to a separate queue that requires a named human
# owner, written approach standards, and a bar against unsolicited pressure
# tactics. The engine will not silently blend them into a ranked buy list.
# ---------------------------------------------------------------------------

SENSITIVE_SIGNALS = {"probate_filed", "heir_property_fractional",
                     "deceased_owner_of_record", "tax_delinquent_years"}


# What score_acquisition starts from before any evidence moves it: most land is
# not for sale. Named because two places need the same number -- the scorer, and
# the composite's prior for a parcel with no ownership data at all.
ACQUISITION_BASE = 25.0

# What acquisition is worth when the CAD has no owner of record at all.
#
# NOT the same as ACQUISITION_BASE, and the gap is the whole point. The base is
# where a parcel starts before evidence moves it; the typical parcel then loses
# ground from there (owner-occupied -8, ag exemption -6, recent purchase -12),
# so measured acquisition across Burnet runs a median of 17.0 and a mean of
# 20.3. Impute the base of 25 and a parcel we know nothing about still outscores
# the typical parcel we do know -- ignorance beats measurement, just by less.
#
# 15.0 sits below the measured distribution, and it is defensible on the merits
# rather than as curve-fitting: acquisition asks how GETTABLE a parcel is, and
# you cannot approach an owner whose name is not on record. Unclear title is
# already treated as friction here (heir_property_fractional,
# fractional_owner_count); no owner at all is the limiting case of that, not a
# neutral one.
ACQUISITION_NO_OWNER = 15.0

# A sub-score that cannot be computed is imputed at its no-evidence prior rather
# than having its weight redistributed across the sub-scores that DID compute.
#
# Redistribution silently rewards missing data. In Burnet, parcels with no owner
# name are 1.8% of the parcels that pass gates but were 33% of the top 400:
# dropping acquisition and re-weighting the remaining five over a mean in the
# 60s lifted exactly the parcels we know least about to the top of the list a
# buyer would be shown.
#
# The band still widens for a missing sub-score; imputing is not the same as
# knowing. What changes is that ignorance no longer outranks a measured
# disadvantage.
#
# Only acquisition can currently return None, so it is the only entry. A
# sub-score with no prior here still redistributes, which is correct for a
# dimension that is genuinely INAPPLICABLE rather than merely unmeasured -- but
# add the prior deliberately, do not let a new None fall through by accident.
UNSCORED_PRIOR = {"acquisition": ACQUISITION_NO_OWNER}


def score_acquisition(county: dict, parcel: Parcel) -> SubScore:
    o = parcel.ownership
    drivers: list[str] = []
    pens: list[str] = []
    sensitive: list[str] = []

    fields = ["tenure_years", "owner_occupied", "owner_out_of_state",
              "owner_is_entity", "tax_delinquent_years", "lien_count",
              "probate_filed", "heir_property_fractional", "ag_exempt",
              "listed_last_24mo", "listing_expired_unsold",
              "deceased_owner_of_record"]
    known = [f for f in fields if getattr(o, f) is not None]
    coverage = len(known) / len(fields)

    if coverage == 0:
        return SubScore("acquisition", None, [],
                        ["no ownership data wired for this parcel"], confidence=0.0)

    # Base: most land is not for sale. Start pessimistic and earn upward.
    s = ACQUISITION_BASE

    if o.tenure_years is not None:
        if o.tenure_years >= 30:
            s += 14; drivers.append(f"held {o.tenure_years:.0f}y — generational transition likely")
        elif o.tenure_years >= 15:
            s += 8;  drivers.append(f"held {o.tenure_years:.0f}y")
        elif o.tenure_years < 3:
            s -= 12; pens.append(f"acquired {o.tenure_years:.0f}y ago — unlikely to re-trade")

    if o.owner_occupied is False:
        s += 10; drivers.append("absentee owner")
    elif o.owner_occupied is True:
        s -= 8;  pens.append("owner-occupied — homestead attachment")

    if o.owner_out_of_state:
        s += 9; drivers.append("out-of-state owner")

    if o.owner_is_entity:
        s += 5; drivers.append("entity owner — transacts on economics, not sentiment")

    if o.listing_expired_unsold:
        s += 16; drivers.append("expired unsold listing — proven intent to sell, no buyer")
    elif o.listed_last_24mo:
        s += 12; drivers.append("listed within 24 months")

    if o.lien_count:
        if o.lien_count >= 3:
            s += 6; pens.append(f"{o.lien_count} liens — check payoff clears at target price")
        else:
            drivers.append(f"{o.lien_count} lien(s)")

    if o.ag_exempt:
        s -= 6
        yrs = o.rollback_years_exposure
        pens.append("1-d-1 ag exemption — rollback tax deters conversion"
                    + (f" ({yrs}y exposure)" if yrs else ""))

    # --- sensitive signals ---------------------------------------------------
    if o.probate_filed:
        s += 15; sensitive.append("probate_filed")
        drivers.append("estate in administration")
    if o.deceased_owner_of_record:
        s += 10; sensitive.append("deceased_owner_of_record")
        drivers.append("deceased owner still of record")
    if o.heir_property_fractional:
        s += 12; sensitive.append("heir_property_fractional")
        n = o.fractional_owner_count
        drivers.append("fractional heir property"
                       + (f" — {n} co-owners" if n else ""))
        if n and n >= 5:
            pens.append(f"{n} co-owners — assembly risk, UPHPA ch. 23A applies")
    if o.tax_delinquent_years:
        s += min(14, 5 * o.tax_delinquent_years)
        sensitive.append("tax_delinquent_years")
        drivers.append(f"tax delinquent {o.tax_delinquent_years}y")

    conf = 0.25 + 0.75 * coverage
    if coverage < 0.5:
        pens.append(f"only {coverage:.0%} of ownership fields known — provisional")

    sub = SubScore("acquisition", clamp(s), drivers, pens, conf)
    sub.conduct = "SENSITIVE" if sensitive else "STANDARD"      # type: ignore[attr-defined]
    sub.sensitive_signals = sensitive                            # type: ignore[attr-defined]
    return sub


CONDUCT_RULES = """\
SENSITIVE-band parcels are routed OUT of the ranked buy list and into a
separate queue. Requirements before any contact:
  - a named human owns the approach; no automated or templated outreach
  - written confirmation the owner understands what they hold and its value
  - no unsolicited pressure, no deadline manufacturing, no doorstep offers
  - heir property: confirm UPHPA ch. 23A rights are explained before any
    purchase of a fractional interest
  - tax delinquency: disclose redemption rights rather than relying on the
    owner's ignorance of them
This is not legal advice and does not substitute for counsel review."""


# ---------------------------------------------------------------- compose ----

def spec_confidence(county: dict) -> float:
    """Fraction of this county's provenance that is VERIFIED and fresh."""
    tot = ok = 0
    for _, prov in walk_provenance(county):
        tot += 1
        if prov.get("status") == "VERIFIED" and not is_stale(prov):
            ok += 1
    return (ok / tot) if tot else 0.0


def score(spec: dict, county: dict, parcel: Parcel, strategy: str) -> dict:
    weights = STRATEGIES[strategy]
    yb = yield_bound(spec, county, parcel)

    subs = {
        "water":       score_water(county, parcel),
        "physical":    score_physical(county, parcel),
        "entitlement": score_entitlement(county, parcel),
        "financial":   score_financial(county, parcel, yb),
        "location":    score_location(county, parcel),
        "acquisition": score_acquisition(county, parcel),
    }

    # Weighted mean. A sub-score that could not be computed is imputed at its
    # no-evidence prior (see UNSCORED_PRIOR) and keeps its weight; only a
    # sub-score with no prior redistributes. Either way it stays in `missing`,
    # so the band widens and the record still says what was not known.
    num = den = 0.0
    missing = []
    imputed = []
    for k, sub in subs.items():
        v = sub.value
        if v is None:
            missing.append(k)
            v = UNSCORED_PRIOR.get(k)
            if v is None:
                continue                      # inapplicable -> redistribute
            imputed.append(k)
        num += v * weights[k]
        den += weights[k]
    point = (num / den) if den else None

    # Band width reflects both missing sub-scores and weak spec confidence.
    sc = spec_confidence(county)
    conf_pen = sum(weights[k] * (1 - s.confidence) for k, s in subs.items() if s.value is not None)
    missing_w = sum(weights[k] for k in missing)
    half_band = 0.0
    if point is not None:
        half_band = 100 * (0.5 * missing_w + 0.4 * conf_pen + 0.25 * (1 - sc))

    gates = run_gates(spec, county, parcel)
    blocked = [g for g in gates if not g.passed]

    return {
        "county": county["name"],
        "strategy": strategy,
        "gates_passed": not blocked,
        "blocking_gates": [(g.gate_id, g.reason, g.curable) for g in blocked],
        "score": None if point is None else round(point, 1),
        "band": None if point is None else (round(clamp(point - half_band), 1),
                                            round(clamp(point + half_band), 1)),
        "spec_confidence": round(sc, 2),
        "missing_subscores": missing,
        # Which of those were scored at a prior rather than dropped. A reader
        # comparing two parcels deserves to know that one of these numbers was
        # assumed, not measured.
        "imputed_subscores": imputed,
        "subscores": subs,
        "yield": yb,
    }


def render(r: dict) -> None:
    head = f"{r['county']}  /  {r['strategy']}"
    print("\n" + head)
    print("-" * len(head))
    if not r["gates_passed"]:
        print("  GATED — not scoreable")
        for gid, reason, curable in r["blocking_gates"]:
            tag = "curable" if curable else "terminal"
            print(f"    XX {gid} ({tag}){' — ' + reason if reason else ''}")
        if r["score"] is None:
            return
        print("  provisional score shown for triage only:")
    band = r["band"]
    print(f"  SCORE {r['score']}   band [{band[0]} – {band[1]}]   "
          f"spec confidence {r['spec_confidence']}")
    for k, s in r["subscores"].items():
        v = "  n/a" if s.value is None else f"{s.value:5.1f}"
        print(f"    {k:<12}{v}   conf {s.confidence:.2f}")
        for d in s.drivers:
            print(f"        + {d}")
        for p in s.penalties:
            print(f"        - {p}")
    acq = r["subscores"]["acquisition"]
    conduct = getattr(acq, "conduct", None)
    if conduct == "SENSITIVE":
        sig = ", ".join(getattr(acq, "sensitive_signals", []))
        print(f"  ** CONDUCT: SENSITIVE ({sig}) — routed out of ranked buy list")
    y = r["yield"]
    print(f"  yield: ceiling {y['ceiling_lots']}  underwritable {y['underwritable_lots']}"
          f"  ({y['note']})")


def main(path="county_rules.yaml"):
    spec = load(path)
    parcel = Parcel(county="", gross_acres=40.0, water_strategy="individual_well",
                    over_trinity_or_edwards=True, road_frontage_ft=600.0,
                    sfha_fraction=0.08)

    print("=" * 70)
    print("SAME PARCEL, FOUR COUNTIES — 40 ac, individual well, over Trinity")
    print("=" * 70)
    for name in ("Comal", "Travis", "Hays", "Williamson"):
        c = next(x for x in spec["counties"] if x["name"] == name)
        p = Parcel(**{**parcel.__dict__, "county": name,
                      "over_edwards_recharge": name == "Comal"})
        render(score(spec, c, p, "develop_and_sell_lots"))

    print("\n" + "=" * 70)
    print("ACQUISITION SIGNAL — four owner profiles, same Comal parcel")
    print("=" * 70)
    c = next(x for x in spec["counties"] if x["name"] == "Comal")
    profiles = {
        "no data": Ownership(),
        "recent buyer, occupied": Ownership(tenure_years=2, owner_occupied=True,
            owner_out_of_state=False, owner_is_entity=False, tax_delinquent_years=0,
            lien_count=1, probate_filed=False, heir_property_fractional=False,
            ag_exempt=True, listed_last_24mo=False, listing_expired_unsold=False,
            deceased_owner_of_record=False),
        "absentee, expired listing": Ownership(tenure_years=22, owner_occupied=False,
            owner_out_of_state=True, owner_is_entity=False, tax_delinquent_years=0,
            lien_count=0, probate_filed=False, heir_property_fractional=False,
            ag_exempt=False, listed_last_24mo=True, listing_expired_unsold=True,
            deceased_owner_of_record=False),
        "heir property, delinquent": Ownership(tenure_years=41, owner_occupied=False,
            owner_out_of_state=True, owner_is_entity=False, tax_delinquent_years=3,
            lien_count=2, probate_filed=True, heir_property_fractional=True,
            fractional_owner_count=7, ag_exempt=False, listed_last_24mo=False,
            listing_expired_unsold=False, deceased_owner_of_record=True),
    }
    for label, own in profiles.items():
        p2 = Parcel(**{**parcel.__dict__, "county": "Comal",
                       "over_edwards_recharge": True, "ownership": own})
        r = score(spec, c, p2, "develop_and_sell_lots")
        a = r["subscores"]["acquisition"]
        av = "n/a" if a.value is None else f"{a.value:5.1f}"
        cond = getattr(a, "conduct", "-")
        b = r["band"]
        print(f"  {label:<28} acq {av}  conf {a.confidence:.2f}  "
              f"[{cond}]   overall {r['score']} [{b[0]}-{b[1]}]")

    print()
    print(CONDUCT_RULES)

    print("\n" + "=" * 70)
    print("SAME PARCEL, SAME COUNTY, FOUR STRATEGIES — Comal")
    print("=" * 70)
    c = next(x for x in spec["counties"] if x["name"] == "Comal")
    p = Parcel(**{**parcel.__dict__, "county": "Comal", "over_edwards_recharge": True})
    for strat in STRATEGIES:
        r = score(spec, c, p, strat)
        b = r["band"]
        print(f"  {strat:<24} {r['score']:>5}   band [{b[0]} – {b[1]}]")


if __name__ == "__main__":
    main()

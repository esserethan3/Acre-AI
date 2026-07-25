#!/usr/bin/env python3
"""
landcost — horizontal development cost stack, driven by the county spec.

This closes the loop. We extracted Comal's road cross-sections, Atascosa's fee
schedule, Blanco's test-well program and the 12-month surety clock into
county_rules.yaml, and none of it was reaching the score. This module consumes
those fields and returns cost per finished lot.

UNIT COSTS: these are 2026 Hill Country planning-level estimates, NOT bids.
They exist so the model produces a defensible number today and so every
assumption is visible in one place. Replace each one with your own bid history
as it accumulates — that is the single highest-value calibration you can do,
and it is the thing a competitor cannot copy.

Accuracy expectation: planning-level, roughly -20%/+35%. Good enough to rank
parcels and kill bad ones. NOT good enough to bid. The engine says so.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field


# ------------------------------------------------------------- unit costs ----

UNIT = {
    # Earthwork
    "clear_grub_per_acre":        3_200.0,
    "cut_fill_per_cy":               14.0,
    # Roadway, per linear foot of centreline, by pavement width and base depth
    "subgrade_prep_per_sy":           3.10,
    "base_per_cy_inplace":           62.0,
    "hmac_per_ton":                 148.0,
    "two_course_surface_per_sy":      9.40,
    "ditch_per_lf":                   7.50,
    "culvert_allowance_per_lf_road":  4.25,
    # Utilities
    "electric_extension_per_lf":     28.0,
    "waterline_per_lf":              46.0,
    # Wells — Hill Country Trinity is deep and hard
    "well_per_ft_trinity":          105.0,
    "well_depth_ft_trinity":        650.0,
    "well_per_ft_edwards":           78.0,
    "well_depth_ft_edwards":        420.0,
    "well_per_ft_carrizo":           58.0,
    "well_depth_ft_carrizo":        380.0,
    "well_equip_pump_storage":     18_500.0,
    "test_monitor_well_pair":      62_000.0,   # Blanco: 1 pair per 100 acres
    # OSSF
    "ossf_conventional":           14_500.0,
    "ossf_aerobic":                24_000.0,
    # Soft costs
    "survey_per_lot":               1_250.0,
    "survey_base":                 12_000.0,
    "engineering_pct_of_hard":         0.085,
    "geotech_base":                 9_500.0,
    "drainage_study_base":         18_000.0,   # 100-yr inundation + downstream impact
    "wpap_edwards":                42_000.0,   # TCEQ Edwards Aquifer Protection Plan
    "gw_availability_cert":        16_000.0,   # 30 TAC ch.230, PE or PG sealed
    "aquifer_test":                28_000.0,   # Kendall/Bandera style pump test
    "entrance_improvement":        55_000.0,
    "legal_entity_platting":       22_000.0,
    # Carry
    "surety_rate_annual":              0.028,  # bond premium on improvement value
    "capital_rate_annual":             0.115,
    "property_tax_rate":               0.0185,
}

# Terrain difficulty -> cut/fill cubic yards per linear foot of road.
TERRAIN_CY_PER_LF = {"flat": 1.6, "rolling": 4.2, "hilly": 9.5, "steep": 18.0}

def aquifer_well(aquifer: str) -> tuple[float, float]:
    """
    Aquifer -> (cost per ft, typical depth), read LIVE from UNIT.

    BUGFIX 2026-07-21. This was a module-level dict snapshotted at import, so
    perturbing UNIT["well_per_ft_trinity"] had no effect and the sensitivity
    analysis reported ZERO impact for well drilling — while wells were the
    single largest line in the stack at $607k of $1.49m hard cost. A sensitivity
    report that is silently blind to the biggest driver is worse than none,
    because it directs calibration effort at the wrong parameters.
    """
    key = aquifer if aquifer in ("Trinity", "Edwards", "Carrizo") else "Trinity"
    return (UNIT[f"well_per_ft_{key.lower()}"], UNIT[f"well_depth_ft_{key.lower()}"])


@dataclass
class SiteConditions:
    gross_acres: float
    lot_count: int
    terrain: str = "rolling"              # flat | rolling | hilly | steep
    aquifer: str = "Trinity"
    water_source: str = "individual_well"  # individual_well | public_water_ccn | centralized
    ossf_type: str = "aerobic"
    road_class: str = "secondary"          # secondary | collector | arterial
    distance_to_power_ft: float = 1_200.0
    distance_to_waterline_ft: float = 0.0
    over_edwards_recharge: bool = False
    months_to_buildout: int = 18


@dataclass
class CostLine:
    category: str
    item: str
    amount: float
    basis: str = ""


# ------------------------------------------------------------------ roads ----

def road_geometry(county: dict, site: SiteConditions) -> tuple[float, dict]:
    """
    Estimate road centreline length and pull the county cross-section.

    Length heuristic: for large-lot rural subdivisions, centreline feet scale
    roughly with sqrt(area) x lot count factor. Calibrated against the Cordillera
    Ranch benchmark in the spec (~1 lot per 4.3 ac in Kendall).
    """
    std = None
    for c in (county.get("road_standards", {}) or {}).get("classes", []) or []:
        if c.get("class") == site.road_class:
            std = c
            break
    if std is None:
        std = {"min_row_ft": 60, "min_pavement_width_ft": 22,
               "min_base_depth_in": 6, "min_roadbed_ft": 28}

    acres_per_lot = site.gross_acres / max(site.lot_count, 1)
    # more acres per lot -> more road per lot
    lf_per_lot = 180.0 * math.sqrt(max(acres_per_lot, 0.25))
    centreline_lf = lf_per_lot * site.lot_count
    return centreline_lf, std


def road_costs(county: dict, site: SiteConditions) -> list[CostLine]:
    lf, std = road_geometry(county, site)
    pave_w = float(std.get("min_pavement_width_ft", 22))
    roadbed_w = float(std.get("min_roadbed_ft", 28))
    base_in = float(std.get("min_base_depth_in", 6))

    out: list[CostLine] = []
    sy = lf * roadbed_w / 9.0
    out.append(CostLine("road", "subgrade preparation",
                        sy * UNIT["subgrade_prep_per_sy"],
                        f"{lf:,.0f} lf x {roadbed_w:.0f} ft roadbed"))

    base_cy = lf * roadbed_w * (base_in / 12.0) / 27.0
    out.append(CostLine("road", f"flexible base {base_in:.0f} in",
                        base_cy * UNIT["base_per_cy_inplace"],
                        f"{base_cy:,.0f} cy, county minimum depth"))

    pave_sy = lf * pave_w / 9.0
    out.append(CostLine("road", "two-course surface treatment",
                        pave_sy * UNIT["two_course_surface_per_sy"],
                        f"{pave_w:.0f} ft pavement, county minimum"))

    cy_lf = TERRAIN_CY_PER_LF.get(site.terrain, 4.2)
    out.append(CostLine("road", "cut and fill",
                        lf * cy_lf * UNIT["cut_fill_per_cy"],
                        f"{site.terrain} terrain @ {cy_lf} cy/lf"))

    out.append(CostLine("road", "roadside ditch",
                        lf * UNIT["ditch_per_lf"], "county ditch depth minimum"))
    out.append(CostLine("road", "culverts and crossings allowance",
                        lf * UNIT["culvert_allowance_per_lf_road"]))
    out.append(CostLine("road", "subdivision entrance",
                        UNIT["entrance_improvement"]))
    return out


# ------------------------------------------------------------- utilities ----

def utility_costs(county: dict, site: SiteConditions) -> list[CostLine]:
    out: list[CostLine] = []
    lf, _ = road_geometry(county, site)

    out.append(CostLine("utility", "electric extension",
                        site.distance_to_power_ft * UNIT["electric_extension_per_lf"],
                        f"{site.distance_to_power_ft:,.0f} ft to existing service"))

    if site.water_source == "individual_well":
        per_ft, depth = aquifer_well(site.aquifer)
        per_well = per_ft * depth + UNIT["well_equip_pump_storage"]
        out.append(CostLine("utility", "individual wells",
                            per_well * site.lot_count,
                            f"{site.lot_count} x {depth:.0f} ft {site.aquifer} @ "
                            f"${per_ft}/ft + equipment"))
    elif site.water_source == "public_water_ccn":
        run = site.distance_to_waterline_ft + lf
        out.append(CostLine("utility", "waterline extension and distribution",
                            run * UNIT["waterline_per_lf"],
                            f"{run:,.0f} lf"))

    ossf_unit = UNIT["ossf_aerobic"] if site.ossf_type == "aerobic" else UNIT["ossf_conventional"]
    out.append(CostLine("utility", f"OSSF ({site.ossf_type})",
                        ossf_unit * site.lot_count,
                        f"{site.lot_count} systems"))
    return out


# ------------------------------------------------------- county-driven soft --

def soft_costs(county: dict, site: SiteConditions, hard: float) -> list[CostLine]:
    out: list[CostLine] = []
    name = county["name"]

    out.append(CostLine("soft", "boundary and subdivision survey",
                        UNIT["survey_base"] + UNIT["survey_per_lot"] * site.lot_count))
    out.append(CostLine("soft", "civil engineering",
                        hard * UNIT["engineering_pct_of_hard"],
                        f"{UNIT['engineering_pct_of_hard']:.1%} of hard cost"))
    out.append(CostLine("soft", "geotechnical", UNIT["geotech_base"]))

    if county.get("engineering_deliverables"):
        out.append(CostLine("soft", "drainage studies (100-yr inundation + downstream impact)",
                            UNIT["drainage_study_base"],
                            "required by county engineering deliverables"))

    if site.over_edwards_recharge:
        out.append(CostLine("soft", "Edwards WPAP",
                            UNIT["wpap_edwards"],
                            "TCEQ approval; final plat contingent on it"))

    if site.water_source in ("individual_well", "centralized"):
        out.append(CostLine("soft", "groundwater availability certification",
                            UNIT["gw_availability_cert"],
                            "30 TAC ch.230, PE or PG sealed — mandatory since 1/1/2024"))

    # Kendall / Bandera style pump-test requirement
    plat = county.get("platting", {}) or {}
    reqs = " ".join(str(x) for x in (plat.get("additional_requirements") or []))
    if "aquifer test" in reqs.lower():
        out.append(CostLine("soft", "aquifer pump test",
                            UNIT["aquifer_test"],
                            "county requires an actual aquifer test, not a desk study"))

    # Blanco: one test/monitor well PAIR per 100 acres. This one is brutal.
    twr = plat.get("water_availability_testing_requirement")
    if twr and site.water_source != "public_water_ccn":
        pairs = max(1, math.ceil(site.gross_acres / 100.0))
        out.append(CostLine("soft", "test/monitor well program",
                            pairs * UNIT["test_monitor_well_pair"],
                            f"{pairs} pair(s) @ 1 per 100 ac — county requirement, "
                            f"spent BEFORE preliminary plat approval"))

    # Plat fees, read from the spec where present
    fees = county.get("fees") or {}
    fee_struct = county.get("fee_incentive_structure") or {}
    if fee_struct:
        std_lot, red_lot = 300.0, 100.0
        out.append(CostLine("soft", "plat fees (standard)",
                            std_lot * 2 * site.lot_count + 6_000.0,
                            "prelim + final @ $300/lot + $6,000 infrastructure review"))
        savings = (std_lot - red_lot) * 2 * site.lot_count + 3_000.0
        out.append(CostLine("soft", "  [available: covenant-qualified fee reduction]",
                            -savings,
                            "no manufactured homes, 1 home/lot, no commercial, HOA enforces"))
    elif fees:
        out.append(CostLine("soft", "plat fees",
                            100.0 * site.lot_count + 3_000.0,
                            f"{name} schedule"))
    else:
        out.append(CostLine("soft", "plat fees (allowance)", 85.0 * site.lot_count))

    out.append(CostLine("soft", "legal, entity, plat preparation",
                        UNIT["legal_entity_platting"]))
    return out


def carry_costs(county: dict, site: SiteConditions, hard: float,
                land_basis: float) -> list[CostLine]:
    out: list[CostLine] = []
    yrs = site.months_to_buildout / 12.0

    fiscal = county.get("fiscal_surety") or {}
    if fiscal:
        out.append(CostLine("carry", "improvement surety premium",
                            hard * UNIT["surety_rate_annual"] * max(yrs, 1.0),
                            "county requires bond/LOC; 12-month construction clock"))
        if site.months_to_buildout > 12:
            out.append(CostLine("carry", "surety extension risk provision",
                                hard * 0.012,
                                "buildout exceeds the 12-month clock — extension must be "
                                "requested in writing and may be refused"))

    out.append(CostLine("carry", "capital cost on land basis",
                        land_basis * UNIT["capital_rate_annual"] * yrs,
                        f"{UNIT['capital_rate_annual']:.1%} for {yrs:.1f} yr"))
    out.append(CostLine("carry", "property tax during hold",
                        land_basis * UNIT["property_tax_rate"] * yrs,
                        "assumes ag valuation LOST on subdivision — check rollback"))
    return out


# ------------------------------------------------------------------ model ----

def cost_stack(county: dict, site: SiteConditions,
               land_basis: float) -> dict:
    road = road_costs(county, site)
    util = utility_costs(county, site)
    hard = sum(l.amount for l in road + util)
    soft = soft_costs(county, site, hard)
    soft_total = sum(l.amount for l in soft)
    carry = carry_costs(county, site, hard, land_basis)
    carry_total = sum(l.amount for l in carry)

    total_dev = hard + soft_total + carry_total
    all_in = total_dev + land_basis
    per_lot = all_in / max(site.lot_count, 1)
    lf, _ = road_geometry(county, site)

    return {
        "county": county["name"],
        "lines": road + util + soft + carry,
        "road_centreline_lf": lf,
        "hard": hard, "soft": soft_total, "carry": carry_total,
        "development_total": total_dev,
        "land_basis": land_basis,
        "all_in": all_in,
        "cost_per_lot": per_lot,
        "cost_per_acre": all_in / max(site.gross_acres, 1e-9),
        "accuracy": "planning-level, -20%/+35% — rank and reject with this, do NOT bid",
    }


def render(cs: dict, show_lines: bool = True) -> None:
    print(f"\n{cs['county']}  —  {cs['road_centreline_lf']:,.0f} lf road centreline")
    print("-" * 68)
    if show_lines:
        cat = None
        for l in cs["lines"]:
            if l.category != cat:
                cat = l.category
                print(f"  [{cat}]")
            amt = f"{l.amount:>12,.0f}"
            print(f"    {l.item:<44}{amt}")
            if l.basis:
                print(f"        {l.basis}")
    print(f"  {'hard':<44}{cs['hard']:>12,.0f}")
    print(f"  {'soft':<44}{cs['soft']:>12,.0f}")
    print(f"  {'carry':<44}{cs['carry']:>12,.0f}")
    print(f"  {'development subtotal':<44}{cs['development_total']:>12,.0f}")
    print(f"  {'land basis':<44}{cs['land_basis']:>12,.0f}")
    print(f"  {'ALL-IN':<44}{cs['all_in']:>12,.0f}")
    print(f"  {'COST PER FINISHED LOT':<44}{cs['cost_per_lot']:>12,.0f}")
    print(f"  ({cs['accuracy']})")


# ------------------------------------------------------------ sensitivity ----

def sensitivity(county: dict, site: SiteConditions, land_basis: float,
                swing: float = 0.30) -> list[tuple[str, float, float]]:
    """
    One-at-a-time sensitivity on every unit cost. Returns the drivers ranked by
    how much a +/-swing moves cost per lot.

    This is the honest counterweight to hand-set unit costs: it tells you WHICH
    assumptions actually matter, so calibration effort goes where it pays. If a
    parameter barely moves the answer, a rough estimate is fine forever.
    """
    base = cost_stack(county, site, land_basis)["cost_per_lot"]
    out = []
    for k, v in list(UNIT.items()):
        if not isinstance(v, (int, float)) or v == 0:
            continue
        UNIT[k] = v * (1 + swing)
        hi = cost_stack(county, site, land_basis)["cost_per_lot"]
        UNIT[k] = v * (1 - swing)
        lo = cost_stack(county, site, land_basis)["cost_per_lot"]
        UNIT[k] = v
        out.append((k, hi - base, base - lo))
    out.sort(key=lambda r: -abs(r[1]))
    return out


def render_sensitivity(rows, base_per_lot, top=8):
    print(f"\n  sensitivity at +/-30% on each unit cost (base ${base_per_lot:,.0f}/lot)")
    print(f"  {'parameter':<34}{'+30%':>12}{'-30%':>12}{'swing':>10}")
    for k, up, dn in rows[:top]:
        print(f"  {k:<34}{up:>+12,.0f}{-dn:>+12,.0f}{abs(up)+abs(dn):>10,.0f}")


if __name__ == "__main__":
    import yaml
    spec = yaml.safe_load(open("county_rules.yaml"))

    print("=" * 68)
    print("COST STACK — 40 ac, Trinity wells, aerobic OSSF, hilly")
    print("=" * 68)

    # Comal: 5.01 ac minimum -> 7 lots
    comal = next(c for c in spec["counties"] if c["name"] == "Comal")
    site = SiteConditions(gross_acres=40, lot_count=7, terrain="hilly",
                          over_edwards_recharge=True)
    render(cost_stack(comal, site, land_basis=40 * 7_911))

    rows = sensitivity(comal, site, land_basis=40 * 7_911)
    render_sensitivity(rows, cost_stack(comal, site, 40 * 7_911)["cost_per_lot"])

    print("\n" + "=" * 68)
    print("COUNTY COMPARISON — same 40 ac, land @ $7,911/ac (TRERC Region 7)")
    print("=" * 68)
    print(f"  {'county':<12}{'lots':>5}{'$/lot':>12}{'$/acre':>11}   note")
    for name, lots in (("Comal", 7), ("Travis", 8), ("Blanco", 8), ("Atascosa", 8)):
        c = next(x for x in spec["counties"] if x["name"] == name)
        s = SiteConditions(gross_acres=40, lot_count=lots, terrain="hilly",
                           over_edwards_recharge=(name == "Comal"))
        cs = cost_stack(c, s, land_basis=40 * 7_911)
        note = ""
        if name == "Blanco":
            note = "includes test/monitor well program"
        if name == "Atascosa":
            note = "fee reduction applied"
        print(f"  {name:<12}{lots:>5}{cs['cost_per_lot']:>12,.0f}"
              f"{cs['cost_per_acre']:>11,.0f}   {note}")

#!/usr/bin/env python3
"""
personas — how well a parcel fits the three buyers who actually write cheques
for Texas land, scored over the fields the passes stamp.

    from personas import fit, PERSONAS
    fit("data_center", rec) -> {"fit": 0-100 or None, "missing": [...], "unmeasured": [...], "drivers": [...], "penalties": [...]}

A persona is a list of criteria, each a (field, direction, good, bad) with a
weight, plus MUST-HAVES that gate the fit to None with the reason named:
a data-center developer does not look at 60 acres however good the power
is. A criterion whose field a pass has not stamped is listed as unmeasured
and the fit is capped by the weight it could not claim — the brief's ask is
"tell me whether I should buy", and "fiber unknown" is part of that answer.
Fiber is measured since fiber_bulk: the distance to a census block where a
provider reports fiber to the premises (FCC Form 477, June 2021) — a
provider in the block, not a drop at the fence and not a long-haul route,
which the label says.

Directions: "low" means less is better (a distance), "high" means more is
better (a count, a score), "in" means the field must name something (a CCN,
a zoning district). good/bad are the values that earn full and zero credit;
between them the credit is linear. Every persona's weights sum to one.
"""
from __future__ import annotations

MI = 1609.344


def _num(v):
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _named(v) -> bool:
    return v is not None and str(v).strip() != "" and str(v).upper() != "NONE"


# (label, field, direction, good, bad, weight)
PERSONAS = {
    "data_center": {
        "label": "data-center developer",
        "must": [("100+ acres", "parcel.gross_acres", "high", 100.0)],
        "criteria": [
            ("transmission within a mile", "parcel.grid_hv_m", "low", 800.0, 8000.0, 0.14),
            ("substation nearby", "parcel.substation_m", "low", 3000.0, 16000.0, 0.08),
            # energy_bulk (ERCOT GIS report): megawatts with a signed interconnection
            # agreement in the county — substations and lines about to be built
            ("grid coming: county MW with an interconnection agreement", "parcel.ercot_queue_ia_mw", "high", 2000.0, 0.0, 0.06),
            # fiber_bulk: a fiber provider in this census block (0 m) or one within a
            # few kilometres — Form 477's unit is the block, so this is "a carrier is
            # already here", never a lit building
            ("fiber provider in the block or within reach (Form 477)", "parcel.fiber_m", "low", 0.0, 5000.0, 0.10),
            ("water certificated or a productive aquifer", "parcel.water_ccn", "in", None, None, 0.12),
            ("highway access", "parcel.highway_m", "low", 1500.0, 12000.0, 0.06),
            ("freeway exit", "parcel.interchange_m", "low", 5000.0, 30000.0, 0.02),
            # slope_bulk: a hall pad wants a flat site; 3DEP's mean slope over a parcel-sized window
            ("grade under 2%", "parcel.dem_slope_pct", "low", 2.0, 8.0, 0.08),
            ("flood share", "parcel.sfha_fraction", "low", 0.02, 0.30, 0.10),
            ("entitlement: unzoned or industrial-zoned", "parcel.in_city", "unincorporated", None, None, 0.08),
            ("land price per acre", "parcel.land_value_per_acre", "low", 8000.0, 60000.0, 0.06),
            ("labour shed: 50,000+ city", "parcel.city_50k_m", "low", 30 * MI, 90 * MI, 0.06),
            # buildings_bulk (Overture footprints): a hall wants raw land — no mapped
            # footprint in the parcel-sized circle is full credit, five or more none
            ("no mapped building footprint on the tract", "parcel.bldg_count", "low", 0.0, 5.0, 0.04),
        ],
        "unmeasured": [],
    },
    "residential": {
        "label": "residential developer",
        "must": [],
        "criteria": [
            ("growth corridor", "parcel.growth_score", "high", 70.0, 20.0, 0.10),
            ("school district rating", "parcel.school_score", "high", 90.0, 60.0, 0.04),
            ("water CCN", "parcel.water_ccn", "in", None, None, 0.10),
            ("sewer CCN", "parcel.sewer_ccn", "in", None, None, 0.10),
            ("public road at the line", "parcel.nearest_road_m", "low", 60.0, 800.0, 0.10),
            ("grade under 8%", "parcel.dem_slope_pct", "low", 8.0, 20.0, 0.06),
            ("entitlement: city or ETJ known", "parcel.etj_of", "known", None, None, 0.08),
            ("town of 5,000+ within reach", "parcel.town_5k_m", "low", 8 * MI, 30 * MI, 0.08),
            ("flood share", "parcel.sfha_fraction", "low", 0.02, 0.30, 0.10),
            ("land price per acre", "parcel.land_value_per_acre", "low", 6000.0, 80000.0, 0.04),
            # buildings_bulk: a subdivision starts on land with nothing to clear or buy out
            ("no mapped building footprint on the tract", "parcel.bldg_count", "low", 0.0, 5.0, 0.04),
            # activity_bulk: a cloud of lots under two acres is what a platted
            # subdivision looks like in the roll — the residential market next door
            ("platted lots within a mile", "parcel.lots_1mi", "high", 200.0, 10.0, 0.10),
            # roll_diff: neighbours changing hands since the earlier vintage is
            # the market trading — the one observed velocity a non-disclosure
            # state gives up (a death or a trust deed moves it too; said as such)
            ("neighbourhood turnover since the earlier roll", "parcel.roll_turnover_1mi_pct", "high", 8.0, 1.0, 0.06),
        ],
        "unmeasured": [],
    },
    "industrial": {
        "label": "industrial developer",
        "must": [("20+ acres", "parcel.gross_acres", "high", 20.0)],
        "criteria": [
            ("interstate or freeway exit", "parcel.interchange_m", "low", 5000.0, 30000.0, 0.14),
            ("rail line", "parcel.rail_m", "low", 1500.0, 12000.0, 0.10),
            ("transmission", "parcel.grid_hv_m", "low", 1500.0, 12000.0, 0.10),
            ("grid coming: county MW with an interconnection agreement", "parcel.ercot_queue_ia_mw", "high", 2000.0, 0.0, 0.02),
            ("labour: 50,000+ city", "parcel.city_50k_m", "low", 25 * MI, 60 * MI, 0.10),
            ("grade under 2%", "parcel.dem_slope_pct", "low", 2.0, 8.0, 0.08),
            ("water CCN", "parcel.water_ccn", "in", None, None, 0.08),
            ("sewer CCN", "parcel.sewer_ccn", "in", None, None, 0.08),
            ("entitlement: unincorporated or industrial-zoned", "parcel.in_city", "unincorporated", None, None, 0.10),
            ("flood share", "parcel.sfha_fraction", "low", 0.02, 0.30, 0.10),
            ("acreage", "parcel.gross_acres", "high", 100.0, 20.0, 0.10),
        ],
        "unmeasured": [],
    },
}


def credit(direction: str, value, good, bad, rec: dict, field: str) -> float | None:
    """0..1 credit for one criterion, None when the field is unmeasured."""
    if direction in ("low", "high"):
        v = _num(value)
        if v is None:
            return None
        if direction == "low":
            if v <= good:
                return 1.0
            if v >= bad:
                return 0.0
            return 1.0 - (v - good) / (bad - good)
        if v >= good:
            return 1.0
        if v <= bad:
            return 0.0
        return (v - bad) / (good - bad)
    if direction == "in":
        if value is None:
            return None
        return 1.0 if _named(value) else 0.0
    if direction == "known":
        if value is None:
            return None
        return 1.0
    if direction == "unincorporated":
        if value is None:
            return None
        if not _named(value):
            return 1.0                          # county platting only: no zoning to fight
        z = str(rec.get("parcel.zoning_class") or "").lower()
        return 1.0 if z.startswith("industrial") else (0.5 if z.startswith(("commercial", "mixed")) else 0.0)
    return None


def fit(persona: str, rec: dict) -> dict:
    p = PERSONAS[persona]
    r = dict(rec)
    ac, lv = _num(r.get("parcel.gross_acres")), _num(r.get("parcel.land_value")) or _num(r.get("_mkt_value"))
    if ac and lv and "parcel.land_value_per_acre" not in r:
        r["parcel.land_value_per_acre"] = lv / ac
    missing = []
    for label, field, direction, threshold in p["must"]:
        v = _num(r.get(field))
        if v is None or (direction == "high" and v < threshold) or (direction == "low" and v > threshold):
            missing.append(label if v is not None else f"{label} (unmeasured)")
    drivers, pens, unmeasured = [], [], [d for d, _ in p["unmeasured"]]
    score = wsum = 0.0
    for label, field, direction, good, bad, w in p["criteria"]:
        c = credit(direction, r.get(field), good, bad, r, field)
        if c is None:
            unmeasured.append(label)
            continue
        score += w * c; wsum += w
        (drivers if c >= 0.75 else pens if c <= 0.25 else drivers).append(f"{label}: {c:.0%}")
    if missing:
        return {"persona": p["label"], "fit": None, "why_none": "; ".join(missing), "missing": missing,
                "unmeasured": unmeasured, "drivers": drivers, "penalties": pens}
    if wsum <= 0:
        return {"persona": p["label"], "fit": None, "why_none": "nothing measured", "missing": [], "unmeasured": unmeasured,
                "drivers": [], "penalties": []}
    raw = 100.0 * score / wsum
    # Unmeasured criteria cap the fit: the missing share of the weight (and the
    # unmeasurable ones at a flat 10 points each) cannot be claimed.
    cap = 100.0 * wsum - 10.0 * len(p["unmeasured"])
    return {"persona": p["label"], "fit": round(min(raw, max(cap, 0.0)), 1), "measured_weight": round(wsum, 2),
            "missing": [], "unmeasured": unmeasured, "drivers": drivers, "penalties": pens}


def fits(rec: dict) -> dict:
    return {k: fit(k, rec) for k in PERSONAS}


def fit_line(f: dict) -> str | None:
    if f.get("fit") is None:
        return f"{f['persona']}: not a fit — {f.get('why_none')}" if f.get("why_none") else None
    un = f" · unmeasured: {', '.join(f['unmeasured'])}" if f.get("unmeasured") else ""
    return f"{f['persona']} fit {f['fit']:.0f}/100 on {f['measured_weight']:.0%} of the criteria{un}"


if __name__ == "__main__":
    demo = {"parcel.gross_acres": 630.0, "parcel.land_value": 7_182_000.0, "parcel.grid_hv_m": 640.0, "parcel.substation_m": 2600.0,
            "parcel.water_ccn": "CITY OF X", "parcel.sewer_ccn": "NONE", "parcel.highway_m": 1770.0, "parcel.interchange_m": 4200.0,
            "parcel.sfha_fraction": 0.032, "parcel.in_city": "NONE", "parcel.etj_of": "NONE", "parcel.city_50k_m": 20 * MI,
            "parcel.growth_score": 78.0, "parcel.school_score": 85.0, "parcel.nearest_road_m": 30.0, "parcel.town_5k_m": 6 * MI,
            "parcel.rail_m": 900.0}
    for k, v in fits(demo).items():
        print(k, fit_line(v))

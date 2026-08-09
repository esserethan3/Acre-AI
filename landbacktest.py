#!/usr/bin/env python3
"""
landbacktest — does the score mean anything?

Two jobs, and only one of them needs a broker:

  1. SELF-CONSISTENCY (runs today, no ground truth). Perturb one attribute in a
     direction that should only help, and assert the score never moves the wrong
     way. These are unit tests for the scoring LOGIC: they catch the day a refactor
     silently makes public water score worse than a dry well. Deterministic and
     offline — they build Parcels directly and never touch the live connectors.

  2. CALIBRATION (needs the two phone calls). Compare the engine's score/band on
     real reference parcels against a human who knows the ground. Metrics: does the
     expert verdict land inside the confidence band (is the band honest?), mean
     absolute error, and rank agreement. The reference list below is seeded with
     PLACEHOLDERS marked unverified — they are ignored until a real verdict is
     entered, so nothing fake ever enters the calibration.

    python3 landbacktest.py
"""

from __future__ import annotations
from dataclasses import dataclass, field

from landspec import load, Parcel, Ownership
from landscore import score, score_water
from landlocation import LocationInputs

SPEC = load("county_rules.yaml")
STRAT = "develop_and_sell_lots"


def _county(name):
    return next(c for c in SPEC["counties"] if c["name"] == name)


def _score(county, **kw):
    return score(SPEC, _county(county), Parcel(county=county, **kw), STRAT)


def _sub(r, name):
    v = r["subscores"][name].value
    return -1.0 if v is None else v


# ------------------------------------------------------- self-consistency ----
# Each check returns (name, passed, detail). A better input must never score worse.

def consistency_checks() -> list[tuple[str, bool, str]]:
    out = []
    near = LocationInputs(isochrone_minutes={"Austin CBD": 20, "San Antonio CBD": 45})
    far = LocationInputs(isochrone_minutes={"Austin CBD": 95, "San Antonio CBD": 110})
    base = dict(gross_acres=40.0, over_edwards_recharge=True,
                over_trinity_or_edwards=True, road_frontage_ft=500.0)

    def chk(name, better, worse, detail):
        out.append((name, better >= worse, f"{detail}: {better:.1f} vs {worse:.1f}"))

    # water: public CCN must not score below an individual well
    pub = _sub(_score("Comal", water_strategy="public_water_ccn", **base), "water")
    well = _sub(_score("Comal", water_strategy="individual_well", **base), "water")
    chk("water: public >= well", pub, well, "water sub-score")

    # physical: less floodplain must not score below more
    lo = _sub(_score("Comal", sfha_fraction=0.03, **{k: v for k, v in base.items() if k != "gross_acres"}, gross_acres=40.0), "physical")
    hi = _sub(_score("Comal", sfha_fraction=0.45, **{k: v for k, v in base.items() if k != "gross_acres"}, gross_acres=40.0), "physical")
    chk("physical: dry >= flooded", lo, hi, "physical sub-score")

    # physical: real road frontage must not score below near-landlocked
    good = _sub(_score("Comal", road_frontage_ft=600.0, gross_acres=40.0, over_edwards_recharge=True), "physical")
    bad = _sub(_score("Comal", road_frontage_ft=30.0, gross_acres=40.0, over_edwards_recharge=True), "physical")
    chk("physical: frontage >= landlocked-ish", good, bad, "physical sub-score")

    # physical: gentle terrain must not score below steep
    flat = _sub(_score("Comal", avg_slope_pct=3.0, road_frontage_ft=500.0, gross_acres=40.0, over_edwards_recharge=True), "physical")
    steep = _sub(_score("Comal", avg_slope_pct=28.0, road_frontage_ft=500.0, gross_acres=40.0, over_edwards_recharge=True), "physical")
    chk("physical: flat >= steep", flat, steep, "physical sub-score")

    # location: closer drive times must not score below far
    n = _sub(_score("Comal", location=near, gross_acres=40.0, over_edwards_recharge=True), "location")
    f = _sub(_score("Comal", location=far, gross_acres=40.0, over_edwards_recharge=True), "location")
    chk("location: near >= far", n, f, "location sub-score")

    # location: an A-rated school district must not score below an F
    la = _sub(_score("Comal", location=LocationInputs(isochrone_minutes=near.isochrone_minutes, school_rating="A"),
                     gross_acres=40.0, over_edwards_recharge=True), "location")
    lf = _sub(_score("Comal", location=LocationInputs(isochrone_minutes=near.isochrone_minutes, school_rating="F"),
                     gross_acres=40.0, over_edwards_recharge=True), "location")
    chk("location: A-school >= F-school", la, lf, "location sub-score")

    # location: broadband available must not score below no broadband
    bb = _sub(_score("Comal", location=LocationInputs(isochrone_minutes=near.isochrone_minutes, broadband_100_20_available=True),
                     gross_acres=40.0, over_edwards_recharge=True), "location")
    nb = _sub(_score("Comal", location=LocationInputs(isochrone_minutes=near.isochrone_minutes, broadband_100_20_available=False),
                     gross_acres=40.0, over_edwards_recharge=True), "location")
    chk("location: broadband >= none", bb, nb, "location sub-score")

    # end-to-end: a good parcel must not score below a bad one
    g = _score("Comal", water_strategy="public_water_ccn", sfha_fraction=0.02,
               road_frontage_ft=600.0, location=near, gross_acres=40.0, over_edwards_recharge=True)
    b = _score("Comal", water_strategy="individual_well", sfha_fraction=0.45,
               road_frontage_ft=40.0, location=far, gross_acres=40.0, over_edwards_recharge=True)
    chk("composite: good >= bad", g["score"] or 0, b["score"] or 0, "composite")

    # gate discipline: a landlocked parcel must raise NO_LEGAL_ACCESS
    r = _score("Comal", road_frontage_ft=0.0, recorded_access_easement=False,
               gross_acres=40.0, over_edwards_recharge=True)
    gated = any(g[0] == "NO_LEGAL_ACCESS" for g in r["blocking_gates"])
    out.append(("gate: landlocked -> NO_LEGAL_ACCESS", gated,
                "gate raised" if gated else "GATE MISSING"))

    # gate discipline: floodplain-dominant parcel must raise FLOODPLAIN_DOMINANT
    r = _score("Comal", sfha_fraction=0.75, road_frontage_ft=500.0,
               gross_acres=40.0, over_edwards_recharge=True)
    gated = any(g[0] == "FLOODPLAIN_DOMINANT" for g in r["blocking_gates"])
    out.append(("gate: 75% SFHA -> FLOODPLAIN_DOMINANT", gated,
                "gate raised" if gated else "GATE MISSING"))

    # band honesty: the point estimate must lie inside its own band
    r = _score("Comal", water_strategy="individual_well", gross_acres=40.0, over_edwards_recharge=True)
    lo_b, hi_b = r["band"]
    inside = lo_b <= r["score"] <= hi_b and hi_b > lo_b
    out.append(("band: score within band", inside, f"{r['score']} in [{lo_b}, {hi_b}]"))

    # conduct quarantine: a distress signal must route to SENSITIVE, not a buy list
    rp = score(SPEC, _county("Comal"),
               Parcel(county="Comal", gross_acres=40.0, over_edwards_recharge=True,
                      road_frontage_ft=500.0,
                      ownership=Ownership(tenure_years=41, probate_filed=True,
                                          heir_property_fractional=True, fractional_owner_count=6)),
               STRAT)
    conduct = getattr(rp["subscores"]["acquisition"], "conduct", "STANDARD")
    eligible = rp["gates_passed"] and conduct != "SENSITIVE"
    out.append(("conduct: probate/heir -> SENSITIVE, not buy-list", conduct == "SENSITIVE" and not eligible,
                f"conduct={conduct} eligible={eligible}"))

    # An ACTIVE mineral lease must cost the parcel something. Texas mineral estate
    # is dominant — the lessee may occupy the surface and the owner cannot refuse.
    clear = _sub(_score("Comal", mineral_lease_active=False, avg_slope_pct=5.0, **base), "physical")
    leased = _sub(_score("Comal", mineral_lease_active=True, avg_slope_pct=5.0, **base), "physical")
    chk("physical: unleased >= active mineral lease", clear, leased, "physical sub-score")

    # Confidence must COMPOUND across independent unknowns. This is a regression
    # guard: these were once min() floors, which made every unknown after the
    # first one free — two gaps scored exactly as confidently as one, so adding a
    # new input to the model changed nothing and the band never widened.
    def _pconf(**kw):
        return _score("Comal", **{**base, **kw})["subscores"]["physical"].confidence
    both_known = _pconf(avg_slope_pct=5.0, mineral_lease_active=False)
    one_gap    = _pconf(avg_slope_pct=None, mineral_lease_active=False)
    two_gaps   = _pconf(avg_slope_pct=None, mineral_lease_active=None)
    out.append(("confidence: two unknowns < one unknown", two_gaps < one_gap < both_known,
                f"{both_known:.2f} -> {one_gap:.2f} -> {two_gaps:.2f}"))

    # Drillers'-report evidence: shallow+abundant must beat deep+scarce, and an
    # existing well must beat none. This is the ONLY thing that should move a
    # no-GCD county, whose score otherwise rests on regulatory silence.
    wil = next(c for c in SPEC["counties"] if c["name"] == "Williamson")   # no GCD
    def _w(**kw):
        return score_water(wil, Parcel(county="Williamson", gross_acres=40.0, **kw))
    shallow = _w(area_supply_well_count=40, area_well_median_depth_ft=120.0)
    deep    = _w(area_supply_well_count=40, area_well_median_depth_ft=650.0)
    chk("water: shallow wells >= deep wells", shallow.value, deep.value, "water sub-score")
    withwell = _w(area_supply_well_count=40, area_well_median_depth_ft=120.0, existing_well=True)
    chk("water: existing well >= none", withwell.value, shallow.value, "water sub-score")
    out.append(("water: well evidence raises confidence", shallow.confidence > _w().confidence,
                f"{_w().confidence:.2f} -> {shallow.confidence:.2f}"))

    # A permit moratorium must stay dominant. No quantity of neighbouring wells
    # makes a district issue a permit, so evidence must NOT lift a moratorium score.
    hays = next(c for c in SPEC["counties"] if c["name"] == "Hays")
    mor_bare = score_water(hays, Parcel(county="Hays", gross_acres=40.0))
    mor_eviq = score_water(hays, Parcel(county="Hays", gross_acres=40.0, existing_well=True,
                                        area_supply_well_count=200,
                                        area_well_median_depth_ft=100.0))
    out.append(("water: moratorium beats well evidence", mor_eviq.value <= mor_bare.value,
                f"{mor_bare.value:.1f} vs {mor_eviq.value:.1f} with 200 wells"))

    # How well a feed was READ must reach the sub-score. A stage lifted from an
    # undated district announcement cannot carry the same confidence as a live
    # widget, and neither may reach 1.00 — before feed_confidence propagated,
    # both did, and a polled district looked certain regardless of source.
    import copy
    def _wconf(feed_conf):
        c = copy.deepcopy([x for x in SPEC["counties"] if x["name"] == "Burnet"][0])
        gcd = c["groundwater_districts"][0]
        gcd["live_feed"]["current_stage"] = {
            "value": "Stage 2 (Moderate)",
            "provenance": {"status": "VERIFIED", "feed_confidence": feed_conf}}
        return score_water(c, Parcel(county="Burnet", gross_acres=40.0)).confidence

    shaky, solid = _wconf(0.7), _wconf(0.95)
    out.append(("water: a weakly-read feed lowers confidence", shaky < solid,
                f"conf {shaky:.2f} (feed 0.70) vs {solid:.2f} (feed 0.95)"))
    out.append(("water: no feed reading yields certainty", solid < 1.0,
                f"best-read feed still {solid:.2f}, not 1.00"))

    # ...and a wider band must follow from it, not just a lower number.
    def _bandw(**kw):
        r = _score("Comal", **{**base, **kw})
        return (r["band"][1] - r["band"][0]) if r["band"] else 0.0
    out.append(("band: more unknowns -> wider band",
                _bandw(avg_slope_pct=None, mineral_lease_active=None)
                > _bandw(avg_slope_pct=None, mineral_lease_active=False),
                f"{_bandw(avg_slope_pct=None, mineral_lease_active=False):.1f}"
                f" -> {_bandw(avg_slope_pct=None, mineral_lease_active=None):.1f}"))

    return out


# ------------------------------------------------------------ calibration ----

@dataclass
class Reference:
    label: str
    county: str
    fields: dict
    human_score: float | None = None      # expert 0-100, filled after a broker call
    verified: bool = False                # gate: unverified refs are ignored
    note: str = ""


# Seed list. These are PLACEHOLDERS — verified=False — so they never enter the
# metrics. After the broker/driller calls, set human_score and verified=True.
REFERENCES: list[Reference] = [
    Reference("PLACEHOLDER — Comal 40ac well tract", "Comal",
              dict(gross_acres=40.0, water_strategy="individual_well",
                   over_edwards_recharge=True, road_frontage_ft=500.0, sfha_fraction=0.05),
              note="replace human_score with a broker's 0-100 read, then verified=True"),
    Reference("PLACEHOLDER — Travis 10ac near-in", "Travis",
              dict(gross_acres=10.0, water_strategy="public_water_ccn",
                   over_trinity_or_edwards=True, road_frontage_ft=300.0, sfha_fraction=0.02),
              note="replace after a Hill Country broker call"),
]


def calibrate() -> dict:
    verified = [r for r in REFERENCES if r.verified and r.human_score is not None]
    rows = []
    for r in verified:
        res = _score(r.county, **r.fields)
        lo, hi = res["band"]
        rows.append({"label": r.label, "engine": res["score"], "band": (lo, hi),
                     "human": r.human_score,
                     "in_band": lo <= r.human_score <= hi,
                     "abs_err": abs((res["score"] or 0) - r.human_score)})
    n = len(rows)
    if n == 0:
        return {"verified": 0, "pending": len(REFERENCES)}
    mae = sum(x["abs_err"] for x in rows) / n
    coverage = sum(x["in_band"] for x in rows) / n
    return {"verified": n, "pending": len(REFERENCES) - n, "mae": mae,
            "band_coverage": coverage, "rows": rows}


# -------------------------------------------------------------------- main ---

def main():
    print("=" * 66)
    print("SELF-CONSISTENCY  (scoring logic — runs today)")
    print("=" * 66)
    checks = consistency_checks()
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:<40} {detail}")
    passed = sum(1 for _, ok, _ in checks if ok)
    print(f"\n  {passed}/{len(checks)} checks passed"
          + ("" if passed == len(checks) else "  <-- INVESTIGATE FAILURES"))

    print("\n" + "=" * 66)
    print("CALIBRATION  (vs broker-verified reality)")
    print("=" * 66)
    c = calibrate()
    if not c.get("verified"):
        print(f"  {c['pending']} reference parcel(s) awaiting verification.")
        print("  Add a broker/expert 0-100 read to a Reference and set verified=True,")
        print("  then this reports band coverage (is the band honest?) and mean error.")
    else:
        print(f"  verified {c['verified']} · pending {c['pending']}")
        print(f"  band coverage {c['band_coverage']:.0%}  (target: high — the band should")
        print(f"                 contain the expert's read most of the time)")
        print(f"  mean abs error {c['mae']:.1f} points")
        for x in c["rows"]:
            mark = "in-band" if x["in_band"] else "OUT OF BAND"
            print(f"    {x['label']:<38} engine {x['engine']} {x['band']} vs human {x['human']}  [{mark}]")

    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())

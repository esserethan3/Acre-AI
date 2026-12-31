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
import json, os, glob
from dataclasses import dataclass

from landspec import load, Parcel, Ownership
from landscore import score, score_water
from landlocation import JOB_CENTERS, LocationInputs

SPEC = load("county_rules.yaml")
STRAT = "develop_and_sell_lots"


def _set(v: float | None) -> float:
    """A score a check below compares: each case here sets it, so None is a fault, as it always was."""
    assert v is not None
    return v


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
    austin, san_antonio = (next(n for n in JOB_CENTERS if n.startswith(f"{c} (")) for c in ("Austin", "San Antonio"))
    near = LocationInputs(isochrone_minutes={austin: 20, san_antonio: 45})
    far = LocationInputs(isochrone_minutes={austin: 95, san_antonio: 110})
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
    out.append(("water: moratorium beats well evidence", _set(mor_eviq.value) <= _set(mor_bare.value),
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


# ------------------------------------------------------------- freshness ----
# The engine's stated discipline is "re-verify on TTL" and "unknown lowers
# confidence". Both are enforced by exactly one date and one write. When
# landspec.TODAY was a hardcoded literal every fact reported age 0, is_stale
# could never return True, and recompute_readiness could never emit a STALE
# reason -- the discipline was documented, tested nowhere, and switched off. The
# checks below exist so it cannot silently switch off again.

def freshness_checks() -> list[tuple[str, bool, str]]:
    import tempfile, json as _json
    from datetime import date as _date, timedelta as _td
    import landspec as ls
    import landfeeds as lf
    out = []

    # 1. TODAY must track the real date, not a literal frozen at authoring time.
    real = _date.today()
    out.append(("freshness: TODAY is the real date", ls._today() == real,
                f"{ls._today()} vs {real}"))

    # 2. ...but must stay pinnable, so a past run can be reproduced deliberately.
    os.environ["ACRE_TODAY"] = "2020-01-02"
    pinned = ls._today()
    del os.environ["ACRE_TODAY"]
    out.append(("freshness: ACRE_TODAY pins the date", pinned == _date(2020, 1, 2),
                str(pinned)))

    # 3. TTL arithmetic either side of the boundary. A fact one day inside its
    #    TTL is fresh; one day past is stale. Off-by-one here silently keeps a
    #    lapsed BLOCKING fact gating parcels.
    def prov(age, ttl):
        return {"as_of": (ls.TODAY - _td(days=age)).isoformat(), "ttl_days": ttl,
                "severity": "BLOCKING", "status": "VERIFIED"}
    out.append(("freshness: inside TTL is not stale",
                not ls.is_stale(prov(29, 30)) and ls.days_left(prov(29, 30)) == 1,
                f"29d/30d -> {ls.days_left(prov(29, 30))}d left"))
    out.append(("freshness: past TTL is stale",
                ls.is_stale(prov(31, 30)) and ls.days_left(prov(31, 30)) == -1,
                f"31d/30d -> {ls.days_left(prov(31, 30))}d left"))
    out.append(("freshness: no as_of is not stale",
                not ls.is_stale({"ttl_days": 30}), "undated facts age nowhere"))

    # 4. A BLOCKING fact nearing expiry must appear BEFORE it lapses -- the whole
    #    point is to see it coming, not to read the obituary.
    spec = {"counties": [{"name": "T", "x": {"value": 1, "provenance": prov(29, 30)}}]}
    h = ls.audit(spec)
    out.append(("freshness: audit warns before expiry", len(h.expiring) == 1 and not h.stale,
                f"expiring={len(h.expiring)} stale={len(h.stale)}"))
    spec2 = {"counties": [{"name": "T", "x": {"value": 1, "provenance": prov(31, 30)}}]}
    h2 = ls.audit(spec2)
    out.append(("freshness: a lapsed fact blocks readiness",
                not ls.recompute_readiness(spec2["counties"][0])[0] and len(h2.stale) == 1,
                f"stale={len(h2.stale)}"))

    # 5. A blocked feed must leave a RECORD. write_state used to filter on rd.ok
    #    and discard it, so a district behind a bot challenge became
    #    indistinguishable from one never configured -- which is how the Hays
    #    Trinity moratorium sat unrefreshed for four weeks while gating 115,534
    #    parcels.
    good = lf.FeedReading("good_v1", True, "https://x", ls.TODAY.isoformat(),
                          current_stage="Stage 2", confidence=0.9)
    bad = lf.FeedReading("bad_v1", False, "https://y", ls.TODAY.isoformat(),
                         note="fetch blocked (HTTP 202) — keeping verified spec value")
    with tempfile.NamedTemporaryFile("r+", suffix=".json", delete=False) as fh:
        tmp = fh.name
    lf.write_state({"good_v1": good, "bad_v1": bad}, tmp)
    with open(tmp) as fh:
        written = _json.load(fh)["readings"]
    os.unlink(tmp)
    out.append(("freshness: blocked feeds are recorded, not dropped",
                set(written) == {"good_v1", "bad_v1"} and written["bad_v1"]["ok"] is False,
                f"persisted {sorted(written)}"))

    # 6. ...and recording it must never let it reach a score.
    spec3 = {"counties": [{"name": "T", "groundwater_districts": [
        {"district_name": "D", "live_feed": {"url": "https://y", "parser_id": "bad_v1"}}]}]}
    applied = lf.apply_overlay(spec3, {"readings": written})
    out.append(("freshness: a failed reading is never applied", applied == 0,
                f"{applied} district(s) touched"))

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


# A broker sorts; they do not emit a 0-100. Each bucket is the score range the
# engine ought to land in for a parcel a knowledgeable person put there. The
# ranges overlap on purpose — the boundary between "look" and "pass" is a
# judgement call, and pretending otherwise would manufacture failures.
BUCKET_RANGE = {
    "CHASE": (62.0, 100.0),
    "LOOK":  (52.0, 74.0),
    "PASS":  (38.0, 60.0),
    "NO":    (0.0, 46.0),
}
BUCKET_ORDER = ["NO", "PASS", "LOOK", "CHASE"]


def energy_checks() -> list[tuple[str, bool, str]]:
    """energyscore is a SEPARATE engine — what is under the land, not what can
    be built on it — and it inherits the discipline that was expensive to learn
    in landscore. These pin the parts that would silently degrade first."""
    import energyscore as es
    out = []

    MID = {"parcel.plays": ["Spraberry", "Wolfcamp - Midland"],
           "parcel.play_thickness_ft": {
               "Spraberry": {"lo": 325.0, "hi": 350.0, "nearest": 325.0, "confident": True},
               "Wolfcamp - Midland": {"lo": 400.0, "hi": 500.0, "nearest": 400.0, "confident": True}},
           "parcel.play_depth_ft": {
               "Spraberry": {"lo": -4800.0, "hi": -4600.0, "nearest": -4600.0, "confident": True},
               "Wolfcamp - Midland": {"lo": -6250.0, "hi": -6000.0, "nearest": -6000.0, "confident": True}}}

    # NOTHING MEASURED IS NOT AVERAGE. The first cut returned 57.1 for a parcel
    # with no data at all, because liability started at 75 ("no visible
    # liability") and availability at 50, so an unlooked-at tract ranked beside
    # a checked one.
    bare = es.score({"parcel.plays": []})
    out.append(("energy: a parcel with nothing measured scores None, not a middling number",
                bare["score"] is None, str(bare["score"])))
    out.append(("energy: ...and every sub-score says so individually",
                all(v.value is None for v in bare["subscores"].values()), ""))

    # STACKING IS THE THESIS: two benches beat one.
    one = es.score({"parcel.plays": ["Spraberry"],
                    "parcel.play_thickness_ft": {k: v for k, v in
                                                 MID["parcel.play_thickness_ft"].items()
                                                 if k == "Spraberry"},
                    "parcel.play_depth_ft": {k: v for k, v in
                                             MID["parcel.play_depth_ft"].items()
                                             if k == "Spraberry"}})
    two = es.score(MID)
    out.append(("energy: stacked pay outscores a single bench",
                two["subscores"]["resource"].value > one["subscores"]["resource"].value,
                f"{one['subscores']['resource'].value} -> {two['subscores']['resource'].value}"))

    # AN UNCONTOURED PLAY IS A PUBLISHING GAP, NOT THIN ROCK.
    barnett = es.score({"parcel.plays": ["Barnett"]})
    r = barnett["subscores"]["resource"]
    out.append(("energy: an uncontoured play reduces confidence and says WHY, "
                "rather than scoring as thin",
                r.confidence < 1.0 and any("no isopach" in p for p in r.penalties),
                f"conf {r.confidence:.2f}"))

    # LIABILITY IS SCORED, NOT IGNORED.
    clean = es.score({**MID, "parcel.wells_on_site": 0, "parcel.nearest_well_m": 900.0})
    orph = es.score({**MID, "parcel.wells_on_site": 0, "parcel.nearest_well_m": 900.0,
                     "parcel.orphan_well_near": True})
    out.append(("energy: an orphan well cuts the liability score",
                orph["subscores"]["liability"].value < clean["subscores"]["liability"].value,
                f"{clean['subscores']['liability'].value} -> {orph['subscores']['liability'].value}"))

    # AN ACTIVE WELL MEANS SOMEONE ALREADY HOLDS IT.
    leased = es.score({**MID, "parcel.wells_on_site": 2, "parcel.wells_live_on_site": 2,
                       "parcel.nearest_well_m": 100.0})
    lapsed = es.score({**MID, "parcel.wells_on_site": 2, "parcel.wells_live_on_site": 0,
                       "parcel.nearest_well_m": 100.0})
    out.append(("energy: active wells score LOWER on availability than dead ones",
                leased["subscores"]["availability"].value
                < lapsed["subscores"]["availability"].value,
                f"{leased['subscores']['availability'].value} vs "
                f"{lapsed['subscores']['availability'].value}"))

    # THE WATER INVERSION, which is the whole reason this is a separate engine.
    # In landscore a groundwater district is a constraint; here it is a
    # regulator standing between you and revenue, so NO district scores higher.
    nod = es.score({**MID, "parcel.gcd": "NONE", "parcel.over_trinity_or_edwards": True})
    withd = es.score({**MID, "parcel.gcd": "SOME DISTRICT",
                      "parcel.over_trinity_or_edwards": True})
    out.append(("energy: water is an ASSET here — no district outscores a regulated one",
                nod["subscores"]["water"].value > withd["subscores"]["water"].value,
                f"{withd['subscores']['water'].value} -> {nod['subscores']['water'].value}"))

    # SEVERANCE IS NEVER CLAIMED.
    out.append(("energy: availability always states that severance is unknown",
                any("severance" in p.lower()
                    for p in leased["subscores"]["availability"].penalties), ""))

    # CONFIDENCE MUST MOVE THE BAND.
    thin = es.score(MID)
    full = es.score({**MID, "parcel.wells_on_site": 1, "parcel.wells_live_on_site": 0,
                     "parcel.nearest_well_m": 180.0, "parcel.gcd": "NONE",
                     "parcel.over_trinity_or_edwards": True})
    tw = thin["band"][1] - thin["band"][0]
    fw = full["band"][1] - full["band"][0]
    out.append(("energy: more measured inputs narrow the band",
                fw < tw and full["confidence"] > thin["confidence"],
                f"width {tw:.1f} -> {fw:.1f}, conf {thin['confidence']} -> {full['confidence']}"))

    # A MEASURED ABSENCE IS A FINDING. The wells pass pops its distance fields
    # when nothing is in range, so "checked, no well within 400 m" was byte for
    # byte identical to "this pass never ran" — and proven, availability and
    # liability all declined to score, which is most of open West Texas.
    unlooked = es.score(MID)
    looked = es.score({**MID, "parcel.wells_checked_m": 400.0})
    n_un = sum(1 for v in unlooked["subscores"].values() if v.value is not None)
    n_lk = sum(1 for v in looked["subscores"].values() if v.value is not None)
    out.append(("energy: a searched parcel with no well nearby is SCORED, not skipped",
                n_lk > n_un and looked["subscores"]["proven"].value is not None,
                f"{n_un}/5 sub-scores -> {n_lk}/5"))
    out.append(("energy: ...and it says how far it looked, rather than implying nothing exists",
                any("400" in p for p in looked["subscores"]["proven"].penalties), ""))
    out.append(("energy: no offset control still scores BELOW a live well next door",
                looked["subscores"]["proven"].value
                < es.score({**MID, "parcel.wells_checked_m": 400.0,
                            "parcel.nearest_well_m": 120.0,
                            "parcel.nearest_well_status": "OIL WELL"}
                           )["subscores"]["proven"].value, ""))

    # MEASURING MORE MUST NOT LOOK LIKE KNOWING LESS. The composite chained
    # attenuate() across the five sub-scores — a conjunction operator applied
    # to a weighted MEAN — so each sub-score that resolved dragged confidence
    # down. A Reeves tract went from 2/5 at 0.21 to 5/5 at 0.15, which under a
    # lower-bound ranking sorts unexamined parcels above examined ones.
    out.append(("energy: resolving a sub-score RAISES confidence, never lowers it",
                looked["confidence"] > unlooked["confidence"],
                f"{unlooked['confidence']} -> {looked['confidence']}"))
    out.append(("energy: ...and narrows the band with it",
                (looked["band"][1] - looked["band"][0])
                < (unlooked["band"][1] - unlooked["band"][0]),
                f"{unlooked['band'][1]-unlooked['band'][0]:.1f} -> "
                f"{looked['band'][1]-looked['band'][0]:.1f}"))
    allmeas = es.score({**MID, "parcel.wells_checked_m": 400.0, "parcel.wells_on_site": 0,
                        "parcel.wells_live_on_site": 0, "parcel.aquifers": ["Ogallala"],
                        "parcel.gcd": "NONE"})
    out.append(("energy: five of five resolved outranks two of five on confidence",
                allmeas["confidence"] > unlooked["confidence"]
                and allmeas["confidence"] > 0.5,
                f"{unlooked['confidence']} -> {allmeas['confidence']}"))

    # THE NAMED-AQUIFER PASS. over_trinity_or_edwards answers landscore's
    # question and reads False over Ogallala, Pecos Valley, Carrizo and Gulf
    # Coast — most of the Permian, the Eagle Ford and the Haynesville. Product
    # #2 must not read that False as "no water here".
    permian = es.score({**MID, "parcel.aquifers": ["Pecos Valley"], "parcel.gcd": "NONE"})
    narrowly_false = es.score({**MID, "parcel.over_trinity_or_edwards": False,
                               "parcel.gcd": "NONE"})
    out.append(("energy: a Permian aquifer counts as frac supply, "
                "though the Trinity/Edwards predicate says False",
                permian["subscores"]["water"].value
                > narrowly_false["subscores"]["water"].value,
                f"{narrowly_false['subscores']['water'].value} -> "
                f"{permian['subscores']['water'].value}"))
    out.append(("energy: ...and names the aquifer rather than asserting a yield",
                any("Pecos Valley" in d for d in permian["subscores"]["water"].drivers)
                and any("no yield" in p for p in permian["subscores"]["water"].penalties), ""))
    stacked_w = es.score({**MID, "parcel.aquifers": ["Ogallala", "Edwards-Trinity"],
                          "parcel.gcd": "NONE"})
    out.append(("energy: two aquifers beat one, same argument as stacked pay",
                stacked_w["subscores"]["water"].value
                > permian["subscores"]["water"].value, ""))
    dry = es.score({**MID, "parcel.aquifers": [], "parcel.gcd": "NONE"})
    out.append(("energy: a MEASURED absence of aquifer scores below an unmeasured one",
                dry["subscores"]["water"].value < permian["subscores"]["water"].value
                and dry["subscores"]["water"].value is not None, ""))
    out.append(("energy: water never claims the disposal side it has not pulled",
                any("disposal" in p.lower()
                    for p in permian["subscores"]["water"].penalties), ""))

    # DISPOSAL IS THE OTHER HALF OF WATER. A Permian well makes several barrels
    # of water per barrel of oil and trucking it far turns a good well marginal.
    _INF = {"parcel.pipeline_checked_m": 25000.0}
    wet = es.score({**MID, "parcel.aquifers": ["Pecos Valley"], "parcel.gcd": "NONE",
                    **_INF, "parcel.disposal_well_m": 900.0})
    dry = es.score({**MID, "parcel.aquifers": ["Pecos Valley"], "parcel.gcd": "NONE", **_INF})
    out.append(("energy: a disposal well in reach outscores having to truck the water",
                wet["subscores"]["water"].value > dry["subscores"]["water"].value,
                f"{dry['subscores']['water'].value} -> {wet['subscores']['water'].value}"))
    out.append(("energy: ...and never claims capacity, which no free layer publishes",
                any("capacity" in p for p in wet["subscores"]["water"].penalties), ""))
    out.append(("energy: no disposal in reach is a MEASURED finding, not a blank",
                any("trucked" in p for p in dry["subscores"]["water"].penalties), ""))

    # TAKEAWAY. Stranded gas is discounted gas, and the binding commodity is
    # gas: crude moves by truck at a price, gas essentially does not.
    out.append(("energy: with no pipeline pass, takeaway declines to score",
                es.score(MID)["subscores"]["takeaway"].value is None, ""))
    gas_close = es.score({**MID, **_INF, "parcel.pipeline_m": 800.0,
                          "parcel.gas_pipeline_m": 800.0,
                          "parcel.gas_pipeline_commodity": "NATURAL GAS"})
    gas_far = es.score({**MID, **_INF, "parcel.pipeline_m": 800.0,
                        "parcel.gas_pipeline_m": 12000.0,
                        "parcel.gas_pipeline_commodity": "NATURAL GAS"})
    crude_only = es.score({**MID, **_INF, "parcel.pipeline_m": 800.0,
                           "parcel.pipeline_commodity": "CRUDE OIL"})
    stranded = es.score({**MID, **_INF})
    out.append(("energy: a gas line next door beats one 12 km away",
                gas_close["subscores"]["takeaway"].value
                > gas_far["subscores"]["takeaway"].value,
                f"{gas_far['subscores']['takeaway'].value} -> "
                f"{gas_close['subscores']['takeaway'].value}"))
    out.append(("energy: a crude line is NOT a gas outlet, and says so",
                crude_only["subscores"]["takeaway"].value
                < gas_close["subscores"]["takeaway"].value
                and any("GAS line" in p for p in crude_only["subscores"]["takeaway"].penalties),
                f"{crude_only['subscores']['takeaway'].value} vs "
                f"{gas_close['subscores']['takeaway'].value}"))
    out.append(("energy: searched and no pipeline at all scores LOWEST, at full "
                "confidence — stranded is a finding",
                stranded["subscores"]["takeaway"].value
                < crude_only["subscores"]["takeaway"].value,
                f"{stranded['subscores']['takeaway'].value}"))
    out.append(("energy: takeaway never reads proximity as contracted capacity",
                any("capacity is contracted" in p
                    for p in gas_close["subscores"]["takeaway"].penalties), ""))
    # FRAGMENTED OWNERSHIP, found because Motley claimed 15.4x its own area
    # even after the projection and broken-polygon defects were removed: 14
    # accounts on one survey abstract carrying the identical acreage
    # 821.3201532 under five owner names.
    _co = {**MID, "parcel.wells_checked_m": 400.0, "parcel.wells_on_site": 0}
    plain = es.score(_co)["subscores"]["availability"]
    frag = es.score({**_co, "parcel.cotenant_accounts": 12,
                     "parcel.cotenant_owners": 9})["subscores"]["availability"]
    out.append(("energy: a tract split across many accounts is EASIER to buy into",
                frag.value > plain.value,
                f"{plain.value} -> {frag.value}"))
    out.append(("energy: ...and says the acreage is the whole tract, not this "
                "account's share",
                any("WHOLE tract" in p for p in frag.penalties), ""))
    out.append(("energy: co-tenancy is never presented as proof of severance",
                any("severance UNKNOWN" in p for p in frag.penalties)
                and not any("severed" in d.lower() for d in frag.drivers), ""))
    one = es.score({**_co, "parcel.cotenant_accounts": 1})["subscores"]["availability"]
    out.append(("energy: a single-account tract gets no fragmentation credit",
                one.value == plain.value, f"{one.value} vs {plain.value}"))

    # CONTAMINATION, which an orphan well is only one route to. The RRC keeps
    # three registers — 3,432 operator cleanups, 186 voluntary, 42 brownfield —
    # and liability knew about none of them.
    _cl = {**MID, "parcel.wells_checked_m": 400.0, "parcel.wells_on_site": 0,
           "parcel.cleanup_checked_m": 1000.0}
    clean = es.score(_cl)["subscores"]["liability"]
    closed = es.score({**_cl, "parcel.cleanup_closed_m": 800.0})["subscores"]["liability"]
    openfar = es.score({**_cl, "parcel.cleanup_open_m": 800.0,
                        "parcel.cleanup_open_kind": "operator cleanup"})["subscores"]["liability"]
    opennear = es.score({**_cl, "parcel.cleanup_open_m": 150.0,
                         "parcel.cleanup_open_kind": "operator cleanup"})["subscores"]["liability"]
    out.append(("energy: an OPEN cleanup site cuts liability harder than a closed one",
                openfar.value < closed.value < clean.value,
                f"{clean.value} / {closed.value} / {openfar.value}"))
    out.append(("energy: ...and a closed one still counts — it happened here",
                closed.value < clean.value, f"{closed.value} vs {clean.value}"))
    out.append(("energy: an open site next door is worse than one 800 m off",
                opennear.value < openfar.value,
                f"{openfar.value} -> {opennear.value}"))
    out.append(("energy: a register is never read as an assessment — absence "
                "means none REPORTED",
                any("not a site assessment" in p for p in clean.penalties), ""))
    out.append(("energy: with no cleanup pass at all, nothing is claimed either way",
                not any("cleanup" in p.lower() for p in
                        es.score({**MID, "parcel.wells_checked_m": 400.0,
                                  "parcel.wells_on_site": 0}
                                 )["subscores"]["liability"].penalties), ""))

    # QUANTITY, KEPT APART FROM QUALITY. A mineral buyer pays for net mineral
    # acres, and until `scale` existed the engine scored a five-acre town lot
    # and a 640-acre section over the identical Wolfcamp the same — which also
    # tied 221 of Midland's top 400 leads on one number.
    _sc = [_set(es.score_scale({"parcel.gross_acres": a}).value)
           for a in (5.0, 40.0, 160.0, 640.0, 2000.0)]
    out.append(("energy: a section outscores a town lot over the identical rock",
                all(a < b for a, b in zip(_sc, _sc[1:])),
                " < ".join(f"{x:.0f}" for x in _sc)))
    out.append(("energy: ...and the curve is log-shaped — 10 to 100 acres matters "
                "more than 900 to 990",
                (_sc[1] - _sc[0]) > (_sc[4] - _sc[3]), ""))
    out.append(("energy: scale never claims to be NET mineral acres",
                any("not net mineral" in p.lower()
                    for p in es.score_scale({"parcel.gross_acres": 640.0}).penalties), ""))
    out.append(("energy: ...and on a shared tract it says the acreage is the "
                "whole tract's",
                any("WHOLE tract" in p for p in es.score_scale(
                    {"parcel.gross_acres": 640.0,
                     "parcel.cotenant_accounts": 12}).penalties), ""))
    out.append(("energy: no acreage means scale declines to score, not zero",
                es.score_scale({}).value is None, ""))
    # Continuity: distance terms must not band, or the export ranks on a coin flip.
    _pv = [es.score({**MID, "parcel.wells_checked_m": 400.0,
                     "parcel.nearest_well_m": m, "parcel.nearest_well_status": "OIL WELL"}
                    )["subscores"]["proven"].value for m in (20.0, 120.0, 250.0, 390.0)]
    out.append(("energy: proven falls with every extra metre inside the radius, "
                "not in steps",
                all(a > b for a, b in zip(_pv, _pv[1:])),
                " > ".join(f"{x:.1f}" for x in _pv)))

    out.append(("energy: the seven weights still sum to one",
                abs(sum(es.WEIGHTS.values()) - 1.0) < 1e-9,
                f"{sum(es.WEIGHTS.values())}"))
    out.append(("energy: every weight has a sub-score and every sub-score a weight",
                set(es.WEIGHTS) == set(es.score(MID)["subscores"]), ""))
    return out


def water_assumption_checks() -> list[tuple[str, bool, str]]:
    """The water strategy is an ASSUMPTION and it moves yield by 2x.

    Every bulk-scored parcel in Texas is built with individual_well, because
    nothing in the parcel data says which lots are on a public supply. That is
    conservative — 30 TAC 285.4 wants 1.0 ac on a well against 0.5 on a public
    supply — but conservative is not the same as stated, and it cost Hidalgo
    every one of its 3,478 leads: the county's verified public-water rule never
    fired once, and the yield shown was the well figure with nothing saying so.
    """
    import landspec as ls
    SPEC = ls.load(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "county_rules.yaml"))
    out = []
    def yb(county_name, ws="individual_well", acres=40.0):
        c = next(x for x in SPEC["counties"] if x["name"] == county_name)
        p = ls.Parcel(county=county_name, gross_acres=acres, water_strategy=ws,
                      sewer_strategy="ossf_septic", recorded_access_easement=True)
        return ls.yield_bound(SPEC, c, p)

    m = yb("Montgomery")
    out.append(("water: a county with rules for BOTH regimes reports the other one",
                m["alt_water_lots"] == 53 and m["alt_water_floor_ac"] == 0.75,
                f"{m['alt_water_lots']} @ {m['alt_water_floor_ac']}"))
    out.append(("water: ...and it is the OTHER strategy, not a restatement",
                m["alt_water_strategy"] == "public_water_ccn"
                and m["alt_water_lots"] != m["underwritable_lots"], ""))
    # Hidalgo is the case that motivated this: its only rule is the public-water
    # one, so under the well assumption it has NO underwritable yield at all —
    # and the alternative is the whole of what is known about it.
    h = yb("Hidalgo")
    out.append(("water: Hidalgo has no well rule, so its yield is None and the "
                "public-water figure is all there is",
                h["underwritable_lots"] is None and h["alt_water_lots"] == 80,
                f"{h['underwritable_lots']} / {h['alt_water_lots']}"))
    # Asked from the public-water side, Hidalgo must report NO alternative —
    # it has no well rule, and None here means "the county has no such rule",
    # never "the alternative is impossible". Inventing 1.0 ac from state law
    # would be the guess the county entry deliberately refuses to make.
    hp = yb("Hidalgo", ws="public_water_ccn")
    out.append(("water: no rule for the other strategy claims no alternative, "
                "rather than borrowing the state floor",
                hp["alt_water_lots"] is None and hp["alt_water_strategy"] is None
                and hp["underwritable_lots"] == 80,
                f"alt={hp['alt_water_lots']} own={hp['underwritable_lots']}"))
    # A county with only ONE rule covering both must not invent a second answer.
    g = yb("Guadalupe")
    out.append(("water: a single `any`-scoped rule yields the same number either "
                "way, so no alternative is claimed",
                g["alt_water_lots"] in (None, g["underwritable_lots"]),
                f"{g['underwritable_lots']} / {g['alt_water_lots']}"))
    out.append(("water: the alternative respects the floodplain the same way",
                yb("Montgomery", acres=40.0)["alt_water_lots"] == 53, ""))
    return out


def state_floor_checks() -> list[tuple[str, bool, str]]:
    """The one rule that governs all 254 counties, pinned against the primary
    text rather than against memory of it.

    30 TAC 285.4(a)(1), quoted verbatim from TCEQ RG-472 (Revised May 2017):

      (A) "Subdivisions of single family dwellings platted or created after the
          effective date of this section, served by a public water supply and
          using individual OSSFs for sewage disposal, shall have lots of at
          least 1/2 acre."
      (B) "Subdivisions of single family dwellings platted or created after the
          effective date of this section, not served by a public water supply
          and using individual OSSFs, shall have lots of at least one acre."

    This is the floor every provisional county scores against, so getting it
    wrong would be wrong 240 times over. A county may only go STRICTER.
    """
    import landspec as ls
    out = []

    def p(**kw):
        return ls.Parcel(county="X", gross_acres=40.0, **kw)

    out.append(("state floor: 1/2 acre on a public water supply — 285.4(a)(1)(A)",
                ls.state_floor(p(water_strategy="public_water_ccn",
                                 sewer_strategy="ossf_septic")) == 0.5, ""))
    out.append(("state floor: ONE acre on an individual well — 285.4(a)(1)(B)",
                ls.state_floor(p(water_strategy="individual_well",
                                 sewer_strategy="ossf_septic")) == 1.0, ""))
    out.append(("state floor: the rule is about the WATER source, so shared "
                "groundwater is not a public supply",
                ls.state_floor(p(water_strategy="centralized_groundwater",
                                 sewer_strategy="ossf_septic")) == 1.0, ""))
    out.append(("state floor: no OSSF, no lot-size floor — 285.4 governs "
                "on-site sewage, not land division",
                ls.state_floor(p(water_strategy="individual_well",
                                 sewer_strategy="public_sewer")) == 0.0, ""))
    # The floor is a CEILING on yield optimism, and the county rule is what makes
    # a number underwritable. Without one the engine must refuse to state a yield.
    bare = {"name": "Nowhere", "lot_size_rules": [], "groundwater_districts": [],
            "gates": [], "platting": {}, "completeness": {"ready_to_score": False}}
    yb = ls.yield_bound({}, bare, p(water_strategy="individual_well",
                                    sewer_strategy="ossf_septic",
                                    recorded_access_easement=True))
    out.append(("state floor: a county with no researched ordinance still gets a "
                "CEILING from state law",
                yb["ceiling_lots"] == 40 and yb["state_floor_ac"] == 1.0,
                f"{yb['ceiling_lots']} lots @ {yb['state_floor_ac']} ac"))
    out.append(("state floor: ...but NOT an underwritable number, and it says "
                "DO NOT BID",
                yb["underwritable_lots"] is None and "DO NOT BID" in yb["note"], ""))

    # 30 TAC 285.40(c)(1), the OTHER state floor, quoted verbatim:
    #   "Each lot or tract of land on the recharge zone on which OSSFs are to be
    #    located shall have an area of at least one acre (43,560 square feet)
    #    per single family dwelling."
    # No water-source qualifier, so the 285.4 half-acre does not exist there.
    # 245,351 parcels across ten counties carry the recharge flag — Williamson
    # 102,054, Bexar 71,806, Travis 33,055, Comal 21,389, Hays 10,499, and on
    # down to one parcel in Kendall.
    out.append(("state floor: an acre on the Edwards RECHARGE zone even on a "
                "public supply — 285.40(c)(1) has no water qualifier",
                ls.state_floor(p(water_strategy="public_water_ccn",
                                 sewer_strategy="ossf_septic",
                                 over_edwards_recharge=True)) == 1.0, ""))
    out.append(("state floor: 285.40 raises the floor, never lowers it — a well "
                "on the recharge zone is still one acre, not more",
                ls.state_floor(p(water_strategy="individual_well",
                                 sewer_strategy="ossf_septic",
                                 over_edwards_recharge=True)) == 1.0, ""))
    out.append(("state floor: 285.40(a) says it applies to no other area of "
                "Texas, so an unflagged parcel keeps the 285.4 half-acre",
                ls.state_floor(p(water_strategy="public_water_ccn",
                                 sewer_strategy="ossf_septic")) == 0.5, ""))
    out.append(("state floor: no OSSF means no floor even on the recharge zone "
                "— 285.40 governs on-site sewage, not land division",
                ls.state_floor(p(water_strategy="public_water_ccn",
                                 sewer_strategy="public_sewer",
                                 over_edwards_recharge=True)) == 0.0, ""))

    # And the MAX the spec's engine_directive has always called for. A county
    # whose public-water rule reads 0.5 has not written a lower floor on the
    # recharge zone, it has written an inapplicable one.
    lax = {"name": "Laxville", "groundwater_districts": [], "gates": [],
           "platting": {}, "completeness": {"ready_to_score": True},
           "lot_size_rules": [
               {"water_source": "public_water_ccn", "sewer_source": "ossf_septic",
                "min_lot_acres": {"value": 0.5, "unit": "acres"}},
               {"water_source": "individual_well", "sewer_source": "ossf_septic",
                "min_lot_acres": {"value": 1.0, "unit": "acres"}}]}
    on = ls.yield_bound({}, lax, p(water_strategy="public_water_ccn",
                                   sewer_strategy="ossf_septic",
                                   over_edwards_recharge=True,
                                   recorded_access_easement=True))
    off = ls.yield_bound({}, lax, p(water_strategy="public_water_ccn",
                                    sewer_strategy="ossf_septic",
                                    recorded_access_easement=True))
    out.append(("yield: a 0.5 ac county rule is overridden by 285.40 on the "
                "recharge zone — 40 lots on 40 acres, not 80",
                on["underwritable_lots"] == 40 and off["underwritable_lots"] == 80,
                f"on={on['underwritable_lots']} off={off['underwritable_lots']}"))
    out.append(("yield: ...and the source line says the state floor won, so "
                "nobody hunts the county document for a number it does not hold",
                "state floor" in (on["county_floor_source"] or "").lower(),
                on["county_floor_source"]))
    # The row that actually reaches the map: every bulk parcel is scored as a
    # well, so the public supply is the ALTERNATIVE, and that is the figure a
    # reader compares against.
    alt = ls.yield_bound({}, lax, p(water_strategy="individual_well",
                                    sewer_strategy="ossf_septic",
                                    over_edwards_recharge=True,
                                    recorded_access_easement=True))
    out.append(("yield: the 'if on a public supply' figure obeys 285.40 too — "
                "it is the number that reaches the popup",
                alt["alt_water_floor_ac"] == 1.0 and alt["alt_water_lots"] == 40,
                f"{alt['alt_water_lots']} lots @ {alt['alt_water_floor_ac']} ac"))
    return out


def frontage_checks() -> list[tuple[str, bool, str]]:
    """road_frontage_ft defaulted to 0.0, and score_physical read that as a
    MEASUREMENT of under 50 ft — a 20-point deduction on every parcel the
    frontage pass had never reached. frontage_bulk leaves zero absent on
    purpose, because it cannot tell a landlocked tract from a street TxDOT does
    not carry; the engine was contradicting its own supplier."""
    import landspec as ls
    from landscore import score_physical
    out = []
    county = {"name": "Burnet", "completeness": {}}

    def phys(**kw):
        p = ls.Parcel(county="Burnet", gross_acres=100.0, sfha_fraction=0.0,
                      water_strategy="individual_well", **kw)
        return score_physical(county, p)

    unmeasured = phys()
    landlocked = phys(road_frontage_ft=10.0)
    fronted = phys(road_frontage_ft=600.0)
    out.append(("frontage: an unmeasured parcel takes NO platting deduction",
                _set(unmeasured.value) > _set(landlocked.value),
                f"{landlocked.value} -> {unmeasured.value}"))
    out.append(("frontage: ...and says so, rather than staying silent about a "
                "deduction it did not apply",
                any("not measured" in p for p in unmeasured.penalties), ""))
    out.append(("frontage: ...and pays for the missing input in CONFIDENCE",
                unmeasured.confidence < fronted.confidence,
                f"{unmeasured.confidence:.2f} vs {fronted.confidence:.2f}"))
    out.append(("frontage: a MEASURED 10 ft still takes the deduction",
                _set(landlocked.value) < _set(unmeasured.value)
                and any("measured under 50 ft" in p for p in landlocked.penalties), ""))
    out.append(("frontage: the deduction names the parcel's own county, not the "
                "one the line was written for",
                any("Burnet" in p for p in landlocked.penalties)
                and not any("Hays" in p for p in landlocked.penalties), ""))
    out.append(("frontage: measured frontage still earns its credit",
                _set(fronted.value) > _set(unmeasured.value), ""))
    # The access GATE must keep working with None, since it reads the same field.
    p = ls.Parcel(county="Burnet", gross_acres=100.0, water_strategy="individual_well",
                  recorded_access_easement=True)
    rs = ls.run_gates({}, {"name": "Burnet", "completeness": {}}, p)
    out.append(("frontage: the access gate still passes on a recorded easement "
                "with frontage unmeasured",
                next(r.passed for r in rs if r.gate_id == "NO_LEGAL_ACCESS"), ""))
    return out


def solar_checks() -> list[tuple[str, bool, str]]:
    """solarscore is a THIRD engine, and the clearest argument that it belongs
    on its own is that it reads one of the other engine's findings backwards."""
    import solarscore as ss
    import energyscore as es
    out = []

    SITE = {"parcel.gross_acres": 900.0, "parcel.grid_line_m": 800.0,
            "parcel.grid_line_kv": 138, "parcel.grid_hv_m": 800.0,
            "parcel.grid_hv_kv": 138, "parcel.substation_m": 3000.0,
            "parcel.land_value": 450000.0}

    # INTERCONNECTION DECIDES IT. A parcel is not a solar site because it is big
    # and cheap; without the dominant variable there is nothing worth ranking.
    bare = ss.score({"parcel.gross_acres": 900.0, "parcel.land_value": 450000.0})
    out.append(("solar: with no grid pass the parcel scores None, not a number "
                "built from acreage",
                bare["score"] is None and "interconnection decides" in
                (bare.get("why_none") or ""), str(bare["score"])))

    # THE INVERSION. Same field, opposite sign in the two engines.
    frag = {**SITE, "parcel.cotenant_accounts": 12, "parcel.cotenant_owners": 9}
    out.append(("solar: undivided interests HURT assembly — every holder is "
                "another signature",
                ss.score(frag)["subscores"]["assembly"].value
                < ss.score(SITE)["subscores"]["assembly"].value,
                f"{ss.score(SITE)['subscores']['assembly'].value} -> "
                f"{ss.score(frag)['subscores']['assembly'].value}"))
    _emin = {"parcel.plays": ["Wolfcamp"], "parcel.wells_checked_m": 400.0,
             "parcel.wells_on_site": 0}
    out.append(("solar: ...and the SAME fact HELPS the mineral engine — one field, "
                "two engines, opposite readings",
                es.score({**_emin, "parcel.cotenant_accounts": 12,
                          "parcel.cotenant_owners": 9})["subscores"]["availability"].value
                > es.score(_emin)["subscores"]["availability"].value, ""))

    # VOLTAGE, not proximity. A 69 kV tap next door is not an interconnection.
    tap = {**SITE, "parcel.grid_line_kv": 69}
    tap.pop("parcel.grid_hv_m"); tap.pop("parcel.grid_hv_kv")
    out.append(("solar: a 69 kV tap next door scores BELOW a 138 kV line the "
                "same distance away",
                ss.score(tap)["subscores"]["interconnect"].value
                < ss.score(SITE)["subscores"]["interconnect"].value,
                f"{ss.score(tap)['subscores']['interconnect'].value} vs "
                f"{ss.score(SITE)['subscores']['interconnect'].value}"))
    far = {**SITE, "parcel.grid_hv_m": 22000.0}
    out.append(("solar: a line 22 km away is worth far less than one at 800 m",
                ss.score(far)["subscores"]["interconnect"].value
                < ss.score(SITE)["subscores"]["interconnect"].value, ""))

    # SIZE BANDS ARE THE DEVELOPER'S, not arbitrary.
    small = ss.score({**SITE, "parcel.gross_acres": 20.0})
    out.append(("solar: 20 acres scores below 900 on assembly",
                small["subscores"]["assembly"].value
                < ss.score(SITE)["subscores"]["assembly"].value, ""))
    out.append(("solar: a utility-scale parcel states its rough MW rather than "
                "leaving acres to be converted",
                any("MW" in d for d in ss.score(SITE)["subscores"]["assembly"].drivers), ""))

    # WHAT IS NOT KNOWN, said on every parcel rather than once in a legend.
    ic = ss.score(SITE)["subscores"]["interconnect"]
    out.append(("solar: proximity is never presented as a queue position",
                any("ERCOT" in p for p in ic.penalties), ""))
    out.append(("solar: slope declines to score where terrain has not run, and "
                "says which input it wanted",
                ss.score(SITE)["subscores"]["buildable"].value is None
                and any("elevation service" in p
                        for p in ss.score(SITE)["subscores"]["buildable"].penalties), ""))
    # CONTINUOUS IN DISTANCE, because the cost is. Banding this tied 65 Frio
    # parcels at exactly 73.0 and made the top-300 cut arbitrary among equals.
    _d = [ss.score({**SITE, "parcel.grid_hv_m": m})["subscores"]["interconnect"].value
          for m in (500.0, 900.0, 1400.0, 2200.0, 4000.0)]
    out.append(("solar: interconnect falls with EVERY extra metre, not in steps",
                all(a > b for a, b in zip(_d, _d[1:])),
                " > ".join(f"{x:.1f}" for x in _d)))
    _a = [ss.score({**SITE, "parcel.gross_acres": a})["subscores"]["assembly"].value
          for a in (710.0, 900.0, 1400.0)]
    out.append(("solar: 900 acres outranks 710 instead of tying inside the band",
                _a[0] < _a[1] < _a[2], " < ".join(f"{x:.1f}" for x in _a)))
    out.append(("solar: ...and the band itself still bites — 690 acres is a "
                "different conversation from 710",
                ss.score({**SITE, "parcel.gross_acres": 690.0})["subscores"]["assembly"].value
                < _a[0] - 5, ""))

    out.append(("solar: the four weights sum to one",
                abs(sum(ss.WEIGHTS.values()) - 1.0) < 1e-9, ""))
    out.append(("solar: every weight has a sub-score and every sub-score a weight",
                set(ss.WEIGHTS) == set(ss.score(SITE)["subscores"]), ""))
    # Measuring more must raise confidence here too.
    thin = ss.score({k: v for k, v in SITE.items() if k != "parcel.land_value"})
    out.append(("solar: resolving another sub-score raises confidence",
                ss.score(SITE)["confidence"] > thin["confidence"],
                f"{thin['confidence']} -> {ss.score(SITE)['confidence']}"))
    return out


def overlay_checks() -> list[tuple[str, bool, str]]:
    """The jurisdiction overlays and the gate refinement they enable."""
    import landspec as ls
    out = []

    # district-name matching across the three spellings that actually occur
    out.append(("overlay: spec name matches TWDB layer name",
                ls._same_district("Hays Trinity Groundwater Conservation District",
                                  "HAYS TRINITY GROUNDWATER CONSERVATION DISTRICT"), ""))
    out.append(("overlay: initialism matches full name",
                ls._same_district("Hays Trinity Groundwater Conservation District", "HTGCD"), ""))
    out.append(("overlay: NONE matches no district",
                not ls._same_district("Hays Trinity Groundwater Conservation District", "NONE"), ""))

    # a moratorium is district-scoped once the parcel's district is known
    county = {"name": "T", "groundwater_districts": [{
        "district_name": "Hays Trinity Groundwater Conservation District",
        "live_feed": {"new_permit_moratorium": {"value": True}}}],
        "completeness": {}}
    def gate(gcd_val):
        p = ls.Parcel(county="T", gross_acres=40, water_strategy="individual_well", gcd=gcd_val)
        rs = ls.run_gates({}, county, p)
        return next(r.passed for r in rs if r.gate_id == "GCD_PERMIT_MORATORIUM")
    out.append(("overlay: moratorium blocks a parcel IN the district",
                not gate("HAYS TRINITY GROUNDWATER CONSERVATION DISTRICT"), ""))
    out.append(("overlay: moratorium does NOT reach a parcel in a DIFFERENT district",
                gate("BARTON SPRINGS/EDWARDS AQUIFER CONSERVATION DISTRICT"), ""))
    out.append(("overlay: unknown district fails closed (county-wide, as before)",
                not gate(None), ""))

    # ---- a live reading that has aged out ----------------------------------
    # HTGCD put its drought page behind a bot challenge; the moratorium reading
    # aged past its 30-day TTL; every one of Hays's 741 value leads came back
    # BLOCKED with the reason "4 blocking issue(s)". Two separate wrongs: a
    # stale CONDITION was counted as an incomplete SPEC, and the gate went on
    # asserting a moratorium value nobody had confirmed in five weeks.
    from datetime import timedelta as _td

    def _prov(age_days, ttl, kind=None):
        pr = {"as_of": (ls.TODAY - _td(days=age_days)).isoformat(), "ttl_days": ttl,
              "severity": "BLOCKING", "status": "VERIFIED"}
        if kind:
            pr["kind"] = kind
        return pr

    def _county(age, value=True):
        # carries a lot-size rule so this isolates the STALE-READING question;
        # an empty spec is independently not-ready, which is a different test
        return {"name": "T", "completeness": {},
                "lot_size_rules": [{"water_source": "any",
                                    "min_lot_acres": {"value": 1.0}}],
                "groundwater_districts": [{
            "district_name": "Hays Trinity Groundwater Conservation District",
            "live_feed": {"new_permit_moratorium":
                          {"value": value, "provenance": _prov(age, 30)}}}]}

    def _mor(county, gcd_val="HTGCD"):
        p = ls.Parcel(county="T", gross_acres=40, water_strategy="individual_well",
                      gcd=gcd_val)
        rs = ls.run_gates({}, county, p)
        return next(r for r in rs if r.gate_id == "GCD_PERMIT_MORATORIUM")

    fresh, stale = _mor(_county(5)), _mor(_county(36))
    out.append(("stale feed: a FRESH moratorium still blocks, and is not starved",
                not fresh.passed and not fresh.starved, fresh.reason))
    out.append(("stale feed: a reading past its TTL starves the gate instead",
                not stale.passed and stale.starved, stale.reason))
    out.append(("stale feed: a starved gate still fails closed for callers that "
                "do not know the flag",
                stale.passed is False, "passed stays False"))
    out.append(("stale feed: the reason carries the age and the last reading",
                "36d" in stale.reason and "refusing" in stale.reason, stale.reason))
    was_open = _mor(_county(36, value=False))
    out.append(("stale feed: 'was issuing permits' is a different unknown from "
                "'was refusing'",
                was_open.starved and "issuing" in was_open.reason, was_open.reason))
    out.append(("stale feed: a stale district still does not reach a parcel "
                "outside it",
                _mor(_county(36), "BARTON SPRINGS/EDWARDS AQUIFER CONSERVATION "
                     "DISTRICT").passed, ""))

    # readiness: a stale CONDITION is not an incomplete SPEC; a stale RULE is
    live_c = _county(36)
    out.append(("stale feed: a stale live reading leaves the spec READY",
                ls.recompute_readiness(live_c)[0], str(ls.recompute_readiness(live_c)[1])))
    out.append(("stale feed: ...but is reported, not swallowed",
                len(ls.stale_live_conditions(live_c)) == 1,
                str(ls.stale_live_conditions(live_c))))
    rule_c = {"name": "T", "completeness": {},
              "platting": {"x": {"value": 1, "provenance": _prov(36, 30)}}}
    out.append(("stale feed: a stale RULE still blocks readiness — the carve-out "
                "is for conditions only",
                not ls.recompute_readiness(rule_c)[0], ""))
    unver = {"name": "T", "completeness": {}, "groundwater_districts": [{
        "district_name": "D", "live_feed": {"current_stage": {
            "value": None, "provenance": {"status": "UNVERIFIED",
                                          "severity": "BLOCKING"}}}}]}
    out.append(("stale feed: an UNVERIFIED live reading still blocks — never "
                "confirmed is a spec gap whatever it describes",
                not ls.recompute_readiness(unver)[0], ""))

    # the polygons themselves answer the load-bearing absence claims
    try:
        from landoverlay import Overlays
        ov = Overlays()
        if "gcd" in ov.layer_names():
            out.append(("overlay: Kingsland sits in NO district (polygon, not a list)",
                        not ov.hits(30.659, -98.440, "gcd"), ""))
            out.append(("overlay: Wimberley sits in HTGCD",
                        any("HAYS TRINITY" in str(p.get("DISTNAME", "")) for p in
                            ov.hits(29.99, -98.10, "gcd")), ""))
        if "lake_bands" in ov.layer_names():
            out.append(("overlay: a point on Richland-Chambers is in TRWD's band",
                        [h.get("BAND") for h in ov.hits(31.98, -96.12, "lake_bands")]
                        == ["TRWD_RICHLAND_CHAMBERS"], ""))
            out.append(("overlay: Kingsland is in no reservoir band",
                        not ov.hits(30.659, -98.440, "lake_bands"), ""))
    except Exception as e:
        out.append(("overlay: layers loadable", False, str(e)))
    return out


def stale_water_checks() -> list[tuple[str, bool, str]]:
    """A live reading past its TTL in the water score: no higher than as last read, nor than as never read."""
    import copy
    from datetime import date, timedelta
    import landspec as ls
    import landfeeds as lf
    out: list[tuple[str, bool, str]] = []

    def water(age: int, **live):
        # Hays Trinity GCD's reading, aged; a second district never read, as Hays and Medina each have one
        prov = {"as_of": (ls.TODAY - timedelta(days=age)).isoformat(), "ttl_days": 30,
                "severity": "BLOCKING", "status": "VERIFIED"}
        county = {"name": "T", "groundwater_districts": [
            {"district_name": "Hays Trinity Groundwater Conservation District", "district_type": "gcd",
             "live_feed": {k: {"value": v, "provenance": dict(prov)} for k, v in live.items()}},
            {"district_name": "Edwards Aquifer Authority", "district_type": "gcd", "live_feed": {}}]}
        return score_water(county, Parcel(county="T", gross_acres=40, water_strategy="individual_well"))

    cases = [{"new_permit_moratorium": True}, {"new_permit_moratorium": False}, {"current_stage": "EMERGENCY"},
             {"current_stage": "Stage 3"}, {"current_stage": "Stage 1"}, {"curtailment_pct": {"district_wide": 20}},
             {"curtailment_pct": {"district_wide": 40}}, {"curtailment_pct": {"voluntary_daily_demand": 20}}]
    unread = water(45)
    bad = []
    for c in cases:
        fresh, stale = water(5, **c), water(45, **c)
        if (stale.value != min(fresh.value or 0, unread.value or 0)
                or stale.confidence != min(fresh.confidence, unread.confidence)):
            bad.append(f"{c}: {stale.value}/{stale.confidence:.2f}")
    out.append(("stale water: a reading past its TTL scores as the lower of as last read and as never read",
                not bad, "; ".join(bad) or f"{len(cases)} readings, at the lower confidence"))
    mor = water(45, new_permit_moratorium=True)
    out.append(("stale water: a moratorium past its TTL still binds, and says when it was last read",
                mor.value == water(5, new_permit_moratorium=True).value
                and any("NEW PERMIT MORATORIUM (last read" in p and "past its 30-day TTL" in p for p in mor.penalties)
                and any("scored as last read" in p for p in mor.penalties), "; ".join(mor.penalties)[:160]))
    one = water(45, current_stage="Stage 1")
    out.append(("stale water: a stage past its TTL that restricts nothing is scored as never read",
                one.value == unread.value
                and any("reading past its TTL — missing-data prior" in p for p in one.penalties),
                "; ".join(one.penalties)[:160]))
    fresh3 = water(5, current_stage="Stage 3")
    out.append(("stale water: a fresh reading is scored as read, with no TTL line",
                not any("TTL" in x for x in fresh3.penalties + fresh3.drivers + [str(e) for e in fresh3.evidence]),
                "; ".join(fresh3.penalties)[:160]))

    spec = {"counties": [{"name": "T", "groundwater_districts": [
        {"district_name": "D", "live_feed": {"parser_id": "x"}}]}]}

    def applied(age: int) -> tuple[int, dict]:
        sp = copy.deepcopy(spec)
        as_of = (date.today() - timedelta(days=age)).isoformat()
        state = {"readings": {"x": {"ok": True, "parser_id": "x", "as_of": as_of,
                                    "current_stage": "Stage 2", "source_url": "u", "confidence": 0.9}}}
        n = lf.apply_overlay(sp, state)
        node = sp["counties"][0]["groundwater_districts"][0]["live_feed"].get("current_stage") or {}
        return n, node.get("provenance") or {}
    n14, p14 = applied(14)
    n15, _ = applied(15)
    out.append(("stale water: a reading the overlay applies is inside its TTL for the overlay's whole window",
                n14 == 1 and p14.get("ttl_days") == 14 and n15 == 0, f"ttl_days {p14.get('ttl_days')}"))
    return out


def layer_district_checks() -> list[tuple[str, bool, str]]:
    """A county whose record names no district: the districts TCEQ's district layer puts there are scored as
    districts not read, and as no district only where the layer puts none."""
    import landscore as lsc
    out: list[tuple[str, bool, str]] = []

    def water(name: str, gcds: list):
        return score_water({"name": name, "groundwater_districts": gcds},
                           Parcel(county=name, gross_acres=40, water_strategy="individual_well"))
    on = lsc._layer_districts("Bexar")
    bexar = water("Bexar", [])
    out.append(("layer districts: a record that names none takes the districts TCEQ's layer puts in the county",
                on == ["EDWARDS AQUIFER AUTHORITY", "TRINITY GLEN ROSE GCD"] and bexar.value == 50.0
                and any(p.startswith("EDWARDS AQUIFER AUTHORITY, TRINITY GLEN ROSE GCD: on TCEQ's district layer")
                        for p in bexar.penalties)
                and not any(p.startswith("NO GCD") for p in bexar.penalties), "; ".join(bexar.penalties)[:120]))
    mid = water("Midland", [])
    out.append(("layer districts: where the layer puts none, the no-district path stands and cites the layer",
                lsc._layer_districts("Midland") == [] and mid.value == 45.0
                and any(p.startswith("NO GCD") for p in mid.penalties)
                and any("TCEQ's district layer" in str(e.get("source")) for e in mid.evidence or []),
                "; ".join(mid.penalties)[:120]))
    said = water("Bexar", [{"district_name": "none", "district_type": "none"}])
    named = water("Bexar", [{"district_name": "Edwards Aquifer Authority", "district_type": "special_act_authority",
                             "live_feed": {}}])
    out.append(("layer districts: a record that says none, or names its districts, is read as it says",
                said.value == 45.0 and not any("TCEQ's district layer" in p for p in said.penalties + named.penalties)
                and any(e.get("source") == "county spec" for e in said.evidence or [])
                and not any("TRINITY GLEN ROSE" in p for p in named.penalties), "; ".join(named.penalties)[:120]))
    return out


def reach_checks() -> list[tuple[str, bool, str]]:
    """The parcel's own districts (parcel.gcds) scope the water score and the moratorium gate."""
    import landspec as ls
    out: list[tuple[str, bool, str]] = []
    ht, bs = "Hays Trinity Groundwater Conservation District", "Barton Springs/Edwards Aquifer Conservation District"
    hays = {"name": "Hays", "groundwater_districts": [
        {"district_name": ht, "district_type": "gcd_ch36", "live_feed": {"new_permit_moratorium": {"value": True}}},
        {"district_name": bs, "district_type": "gcd_ch36", "live_feed": {"current_stage": {"value": "Stage 3"}}}]}

    def water(gcds):
        return score_water(hays, Parcel(county="Hays", gross_acres=40, water_strategy="individual_well", gcds=gcds))
    inside, every = water(["BARTON SPRINGS/EDWARDS AQUIFER CONSERVATION DISTRICT"]), water(None)
    out.append(("district reach: a parcel inside Barton Springs alone is not scored on Hays Trinity's moratorium",
                not any("MORATORIUM" in p for p in inside.penalties) and any("Stage 3" in p for p in inside.penalties)
                and any("MORATORIUM" in p for p in every.penalties), "; ".join(inside.penalties)[:120]))
    pc = water(["PLUM CREEK CONSERVATION DISTRICT"])
    out.append(("district reach: a district at the parcel that the record does not name is scored as not read",
                pc.value == 50.0 and any(p.startswith("PLUM CREEK CONSERVATION DISTRICT: at the parcel on TCEQ's")
                                         for p in pc.penalties), "; ".join(pc.penalties)[:120]))
    outside = water([])
    out.append(("district reach: a parcel outside every district takes the no-district path, at the parcel",
                outside.value == 45.0 and any(p.startswith("NO GCD") for p in outside.penalties)
                and any(e.get("source") == "TCEQ's district layer at the parcel's centre: none"
                        for e in outside.evidence or []),
                "; ".join(outside.penalties)[:120]))
    comal = {"name": "Comal", "completeness": {}, "groundwater_districts": [
        {"district_name": "Comal Trinity Groundwater Conservation District", "district_type": "gcd_ch36",
         "live_feed": {}},
        {"district_name": "Edwards Aquifer Authority", "district_type": "special_act_authority",
         "live_feed": {"new_permit_moratorium": {"value": True}}}]}

    def gate(**kw):
        p = ls.Parcel(county="Comal", gross_acres=40, water_strategy="individual_well", **kw)
        return next(r for r in ls.run_gates({}, comal, p) if r.gate_id == "GCD_PERMIT_MORATORIUM")
    both = gate(gcd="Comal Trinity Groundwater Conservation District",
                gcds=["COMAL TRINITY GROUNDWATER CONSERVATION DISTRICT", "EDWARDS AQUIFER AUTHORITY"])
    one = gate(gcd="Comal Trinity Groundwater Conservation District")
    out.append(("district reach: the EAA's moratorium reaches a parcel inside it and a Chapter 36 district",
                not both.passed, f"{both.reason}; by parcel.gcd alone: {'passes' if one.passed else one.reason}"))
    import landscore as lsc
    with open(lsc.LAYER_PATH, encoding="utf-8") as fh:
        layer = json.load(fh)["districts"]
    there: dict[str, list[str]] = {}
    for d in layer.values():
        for c in d.get("counties") or []:
            there.setdefault(str(c), []).append(str(d.get("name") or ""))
    pairs, astray, recs = 0, [], set()
    for c in SPEC["counties"]:
        for g in c.get("groundwater_districts") or []:
            if g.get("district_type") in (None, "none") or not g.get("district_name"):
                continue
            pairs += 1
            recs.add(c["name"])
            hits = [x for x in there.get(c["name"], []) if ls._same_district(g["district_name"], x)]
            if len(hits) != 1:
                astray.append((c["name"], g["district_name"], hits))
    out.append(("district reach: each district a county record names matches its own name on TCEQ's layer there and no "
                "other, under the matcher the gate and the water score use", pairs >= 28 and not astray,
                f"{pairs} districts named in {len(recs)} county records; astray: {astray[:2]}"))
    return out


def area_share_checks() -> list[tuple[str, bool, str]]:
    """Where the parcel's own districts are not known, the missing-data share weighs each district the county record
    names by its area in the county on TCEQ's district layer (the crosswalk), not one vote each."""
    import landscore as lsc
    out: list[tuple[str, bool, str]] = []
    evg, eaa = "Evergreen Underground Water Conservation District", "Edwards Aquifer Authority"

    def county(first: str) -> dict:
        return {"name": "Atascosa", "groundwater_districts": [
            {"district_name": first, "district_type": "gcd_ch36", "live_feed": {}},
            {"district_name": eaa, "district_type": "special_act_authority",
             "live_feed": {"current_stage": {"value": "Stage 1"}}}]}

    def water(c: dict, gcds=None):
        return score_water(c, Parcel(county="Atascosa", gross_acres=40, water_strategy="individual_well", gcds=gcds))
    atascosa = county(evg)
    w = lsc._area_weights("Atascosa", atascosa["groundwater_districts"]) or {}
    share = w.get(evg, 0.0) / max(1e-9, sum(w.values()))
    wide = water(atascosa)
    item = "districts not read, share of the record's districts by area"
    row = [e for e in wide.evidence or [] if e.get("item") == item]
    out.append(("area share: on a county-wide read the EAA's 18 km² of Atascosa does not vouch for Evergreen's 3,158",
                len(w) == 2 and share > 0.99 and len(row) == 1 and row[0].get("value") == round(share, 3)
                and f"{evg}: drought stage not polled — missing-data prior −10 applied" in wide.penalties,
                f"share {share:.3f}, water {wide.value:.1f}, confidence {wide.confidence:.3f}"))
    own = water(atascosa, ["EVERGREEN UNDERGROUND WATER CONSERVATION DISTRICT", "EDWARDS AQUIFER AUTHORITY"])
    out.append(("area share: where the parcel's own districts are known, each covers it and keeps one vote",
                f"{evg}: drought stage not polled — missing-data prior −5 applied" in own.penalties
                and not any(e.get("item", "").startswith("districts not read, share") for e in own.evidence or [])
                and own.confidence > wide.confidence,
                f"water {own.value:.1f}, confidence {own.confidence:.3f}"))
    odd = water(county("Nowhere Groundwater Conservation District"))
    out.append(("area share: a named district with no area on the crosswalk there leaves the share one vote each",
                lsc._area_weights("Atascosa", county("Nowhere Groundwater Conservation District")
                                  ["groundwater_districts"]) is None
                and any(p.endswith("missing-data prior −5 applied") for p in odd.penalties),
                "; ".join(odd.penalties)[:120]))
    multi, missing = 0, []
    for c in SPEC["counties"]:
        named = [g for g in c.get("groundwater_districts") or [] if g.get("district_type") not in (None, "none")]
        if len(named) < 2:
            continue
        multi += 1
        if lsc._area_weights(c["name"], named) is None:
            missing.append(c["name"])
    out.append(("area share: every county record naming two districts or more has each one's area there",
                multi >= 6 and not missing, f"{multi} county records; without an area: {missing}"))
    return out


def coverage_checks() -> list[tuple[str, bool, str]]:
    """A district a county record calls countywide (or full) covers nearly all of the county on TCEQ's district layer:
    its km² there on the crosswalk over the county's own area on the ellipsoid. Guadalupe County GCD, so called until
    2026-11-15, covers about three-fifths of Guadalupe; a partial entry can be all but a strip its law leaves out."""
    import landscore as lsc
    from pyproj import Geod
    from shapely.geometry import shape
    geod = Geod(ellps="WGS84")
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "boundaries", "tx_counties.geojson")
    with open(path, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    area: dict[str, float] = {}
    for f in feats:
        g = shape(f["geometry"])
        g = g if g.is_valid else g.buffer(0)
        area[str(f["properties"]["name"])] = abs(geod.geometry_area_perimeter(g)[0]) / 1e6
    rows: list[tuple[float, str, str]] = []
    short: list[tuple[str, str, float]] = []
    for c in SPEC["counties"]:
        for g in c.get("groundwater_districts") or []:
            cov = str(g.get("coverage") or "")
            if g.get("district_type") in (None, "none") or not (cov.startswith("countywide") or cov == "full"):
                continue
            w = lsc._area_weights(c["name"], [g]) or {}
            share = w.get(str(g.get("district_name") or ""), 0.0) / area[c["name"]]
            rows.append((share, c["name"], str(g.get("district_name"))))
            if share < 0.95:
                short.append((c["name"], str(g.get("district_name")), round(share, 3)))
    rows.sort()
    least = f"the least {rows[0][0]:.1%} ({rows[0][2]} in {rows[0][1]})" if rows else "none"
    name = "coverage: each district a county record calls countywide covers 95% or more of the county on TCEQ's layer"
    return [(name, len(rows) >= 15 and not short, f"{len(rows)} entries, {least}; short: {short[:2]}")]


def yield_mechanics_checks() -> list[tuple[str, bool, str]]:
    """Divisors, averages and stated minimums are DIFFERENT numbers, and the
    engine must consume each where it belongs."""
    import landspec as ls
    spec = ls.load("county_rules.yaml")
    by = {c["name"]: c for c in spec["counties"]}
    out = []

    def parcel(county, acres, water="individual_well", recharge=False):
        return ls.Parcel(county=county, gross_acres=acres, water_strategy=water,
                         sewer_strategy="ossf_septic", over_edwards_recharge=recharge)

    # Kendall: 40 ac on a well yields 4 lots (density 10), not 13 (stated 3) —
    # and the smallest single approvable lot is still 3 ac.
    yb = ls.yield_bound(spec, by["Kendall"], parcel("Kendall", 40))
    out.append(("yield: Kendall density governs lots (40 ac -> 4)",
                yb["underwritable_lots"] == 4, str(yb["underwritable_lots"])))
    out.append(("yield: Kendall smallest single lot is the stated 3 ac",
                yb["min_buildable_lot_ac"] == 3.0, str(yb["min_buildable_lot_ac"])))

    # Gillespie: divide-by-8 yield, 6-ac stated minimum (Exhibit 1 raised BOTH).
    yb = ls.yield_bound(spec, by["Gillespie"], parcel("Gillespie", 80))
    out.append(("yield: Gillespie 80 ac on wells -> 10 lots",
                yb["underwritable_lots"] == 10, str(yb["underwritable_lots"])))
    out.append(("yield: Gillespie smallest single lot is 6 ac (amended, not the base text's 3)",
                yb["min_buildable_lot_ac"] == 6.0, str(yb["min_buildable_lot_ac"])))

    # Medina: 3-ac AVERAGE outside the Edwards zones; individual lots may sit at
    # 80% of it. Inside the zones the 5-ac average governs instead.
    yb = ls.yield_bound(spec, by["Medina"], parcel("Medina", 30))
    out.append(("yield: Medina outside Edwards -> 10 lots on 30 ac",
                yb["underwritable_lots"] == 10, str(yb["underwritable_lots"])))
    out.append(("yield: Medina smallest lot is 80% of the average (2.4)",
                yb["min_buildable_lot_ac"] == 2.4, str(yb["min_buildable_lot_ac"])))
    yb = ls.yield_bound(spec, by["Medina"], parcel("Medina", 30, recharge=True))
    out.append(("yield: Medina recharge-zone average 5.0 governs (30 ac -> 6)",
                yb["underwritable_lots"] == 6, str(yb["underwritable_lots"])))

    # Hays: three-way zone rules resolve — recharge parcel takes 5.0; a
    # non-recharge parcel takes the stricter of contributing/other (3.0).
    cf, src, _ = ls.county_floor_detail(by["Hays"], parcel("Hays", 40, recharge=True))
    out.append(("yield: Hays recharge parcel floors at 5.0", cf == 5.0, f"{cf} ({src})"))
    cf, src, _ = ls.county_floor_detail(by["Hays"], parcel("Hays", 40, recharge=False))
    out.append(("yield: Hays non-recharge floors at 3.0 (contributing, conservatively)",
                cf == 3.0, f"{cf} ({src})"))

    # Bandera has no divisor: yield and smallest lot are the same number.
    yb = ls.yield_bound(spec, by["Bandera"], parcel("Bandera", 40))
    out.append(("yield: a plain minimum keeps yield == smallest lot (Bandera 10)",
                yb["underwritable_lots"] == 4 and yb["min_buildable_lot_ac"] == 10.0,
                f"{yb['underwritable_lots']} lots, min {yb['min_buildable_lot_ac']}"))
    return out


def parser_fixture_checks() -> list[tuple[str, bool, str]]:
    """Each feed parser against a captured snippet of its real page — the
    contract is the SENTENCE SHAPE, so a site redesign that changes wording
    fails here before it silently misreads a stage in production."""
    import landfeeds as lf
    out = []

    cow = ("Contact Stage 2 Drought Restrictions At their July 13th Board Meeting, "
           "the Cow Creek GCD's Board of Directors cautiously moved from Drought "
           "Stage 3 to Drought Stage 2. District Staff made the recommendation "
           "based on improving groundwater levels, recent rainfall and increased "
           "streamflow in local creeks and rivers.")
    r = lf.parse_cowcreek(cow, "fixture://ccgcd")
    out.append(("feeds: cowcreek reads the transition DESTINATION",
                r.ok and r.current_stage == "Drought Stage 2", str(r.current_stage)))
    r2 = lf.parse_cowcreek("nothing about water here at all", "fixture://ccgcd")
    out.append(("feeds: cowcreek returns not-ok on an unrecognizable page",
                not r2.ok, r2.note))

    bp = ("PRESS RELEASE - Drought Update 20260416 Drought Stage 2 Information "
          "For Permit & Well Registration Applicants ... Stages of Drought "
          "Conservation Goals Stage 1 Stage 2 Stage 3 Stage 4 Mild Drought "
          "Moderate Drought Severe Drought Critical Drought 20% reduction in "
          "groundwater use 30% reduction in groundwater use")
    from datetime import date as _bd
    r = lf.parse_bpgcd(bp, "fixture://bpgcd")
    out.append(("feeds: bpgcd anchors on the dated press release, not the stage table",
                r.ok and r.current_stage == "Stage 2 (Moderate Drought)" and r.declared_on == "2026-04-16"
                and r.as_of == _bd.today().isoformat(), f"{r.current_stage} declared {r.declared_on}, read {r.as_of}"))
    out.append(("feeds: bpgcd confidence reflects a dated source",
                r.confidence == lf.age_confidence(0.85, _bd(2026, 4, 16)), str(r.confidence)))
    bp2 = ("Press Release Drought Stage 3 (Severe).pdf DROUGHT STAGE 3-Handout 20260504.pdf TWDB Guide to Reservoir "
           "Data 20260720.pdf Stages of Drought Conservation Goals Stage 1 Stage 2 Stage 3 Stage 4 Mild Drought "
           "Moderate Drought Severe Drought Critical Drought 5-10% reduction in groundwater use 20% reduction in "
           "groundwater use 20-50% reduction in groundwater use 50% + reduction in groundwater use")
    r = lf.parse_bpgcd(bp2, "fixture://bpgcd")
    out.append(("feeds: bpgcd reads its press release and dated handout, and the stage's own goal",
                r.ok and r.current_stage == "Stage 3 (Severe Drought)" and r.declared_on == "2026-05-04"
                and r.curtailment_pct == {"district_goal": 20}
                and r.confidence == lf.age_confidence(0.7, _bd(2026, 5, 4)),
                f"{r.current_stage} declared {r.declared_on}, goal {r.curtailment_pct}"))
    two = bp2.replace("Press Release Drought Stage 3 (Severe).pdf",
                      "Press Release Drought Stage 2 (Moderate).pdf Press Release Drought Stage 3 (Severe).pdf")
    r = lf.parse_bpgcd(two, "fixture://bpgcd")
    out.append(("feeds: bpgcd reads no stage where its press releases name two", not r.ok, r.note[:60]))

    eaa = ("Aquifer Conditions ... San Antonio Pool J-17 Index Well 10-day "
           "average 632.7 ft 35% CURRENT REDUCTION Uvalde Pool J-27 Index "
           "Well 20% CURRENT REDUCTION")
    r = lf.parse_eaa(eaa, "fixture://eaa")
    out.append(("feeds: eaa maps 35% SA-pool reduction to Stage 3",
                r.ok and r.current_stage == "Stage 3 CPM (San Antonio Pool)"
                and r.curtailment_pct == {"san_antonio_pool": 35}
                and r.confidence == 0.9, str(r.current_stage)))
    r = lf.parse_eaa("San Antonio Pool 33% CURRENT REDUCTION", "fixture://eaa")
    out.append(("feeds: eaa maps an off-schedule % provisionally, at reduced confidence",
                r.ok and r.confidence == 0.55 and "provisionally" in (r.note or ""),
                f"{r.current_stage} conf {r.confidence}"))
    r = lf.parse_eaa("Uvalde Pool 20% CURRENT REDUCTION only", "fixture://eaa")
    out.append(("feeds: eaa never reads the Uvalde pool as San Antonio",
                not r.ok, r.note))
    # ---- the Authority's Uvalde pool, and Trinity Glen Rose GCD (both pages as they read on 2026-11-15) ----
    uv = ("CURRENT AQUIFER CONDITIONS San Antonio Pool 30% CURRENT REDUCTION Uvalde Pool 0% CURRENT "
          "REDUCTION Critical Period/Drought Management San Antonio (J17WL) 643.7 10 DAY AVERAGE 645.5 TODAY "
          "645.2 YESTERDAY Uvalde (J27WL) 855.5 10 DAY AVERAGE 855.8 TODAY 855.8 YESTERDAY ... Uvalde Pool is "
          "in No Stage: 0% reduction San Antonio Pool is in Stage 2: 30% reduction Understanding the levels")
    r = lf.parse_eaa_uvalde(uv, "fixture://eaa")
    out.append(("feeds: eaa_uvalde reads the Uvalde pool's own sentence, No Stage at 0%, and claims no cut",
                r.ok and r.current_stage == "No Stage (Uvalde Pool)" and r.curtailment_pct is None
                and r.confidence == 0.9 and "855.5" in r.evidence, f"{r.current_stage} {r.curtailment_pct}"))
    r = lf.parse_eaa(uv, "fixture://eaa")
    out.append(("feeds: ...and parse_eaa reads the San Antonio pool from the same page, not the Uvalde pool",
                r.ok and r.current_stage == "Stage 2 CPM (San Antonio Pool)"
                and r.curtailment_pct == {"san_antonio_pool": 30}, str(r.current_stage)))
    s3 = (uv.replace("Uvalde Pool is in No Stage: 0% reduction", "Uvalde Pool is in Stage 3: 20% reduction")
          .replace("Uvalde Pool 0% CURRENT", "Uvalde Pool 20% CURRENT"))
    r = lf.parse_eaa_uvalde(s3, "fixture://eaa")
    out.append(("feeds: eaa_uvalde reads a stage on the Authority's Uvalde schedule (Stage 3 at 20%), at 0.9",
                r.ok and r.current_stage == "Stage 3 CPM (Uvalde Pool)" and r.curtailment_pct == {"uvalde_pool": 20}
                and r.confidence == 0.9, f"{r.current_stage} conf {r.confidence}"))
    r = lf.parse_eaa_uvalde(s3.replace("Stage 3: 20%", "Stage 3: 25%").replace("Pool 20% CURRENT", "Pool 25% CURRENT"),
                            "fixture://eaa")
    out.append(("feeds: eaa_uvalde reads a cut off the Uvalde schedule provisionally, at 0.55",
                r.ok and r.confidence == 0.55 and "provisionally" in r.note, f"conf {r.confidence}"))
    r = lf.parse_eaa_uvalde(uv.replace("Uvalde Pool 0% CURRENT", "Uvalde Pool 5% CURRENT"), "fixture://eaa")
    out.append(("feeds: eaa_uvalde reads nothing where the widget and the sentence disagree", not r.ok, r.note))
    r = lf.parse_eaa_uvalde("San Antonio Pool is in Stage 2: 30% reduction", "fixture://eaa")
    out.append(("feeds: eaa_uvalde never reads the San Antonio pool as Uvalde", not r.ok, r.note))
    tg = ("Drought Dashboard \u200b South Texas Drought Conditions With the severity of the current drought "
          "condition continuing into 2026, the TGR District will be providing up to date information ... t he "
          "Trinity Glen Rose District is still in Stage 2 of its Drought Management Plan. Local Rainfall Amounts - "
          "October Bexar County ... 2025 PRODUCTION 5 DISTRICT PRECINCTS 2 (Drought Stage 2 ) DROUGHT STAGE")
    r = lf.parse_tgrgcd(tg, "fixture://tgrgcd")
    out.append(("feeds: tgrgcd reads the homepage's stage sentence and its dashboard together, undated at 0.7",
                r.ok and r.current_stage == "Drought Stage 2" and r.confidence == 0.7 and r.curtailment_pct is None
                and r.new_permit_moratorium is None, f"{r.current_stage} conf {r.confidence}"))
    r = lf.parse_tgrgcd(tg.replace("(Drought Stage 2 )", "(Drought Stage 3 )"), "fixture://tgrgcd")
    out.append(("feeds: tgrgcd reads nothing where the sentence and the dashboard name two stages", not r.ok, r.note))
    r = lf.parse_tgrgcd("Drought Dashboard (Drought Stage 2 ) DROUGHT STAGE", "fixture://tgrgcd")
    out.append(("feeds: tgrgcd reads no stage from the dashboard tile alone", not r.ok, r.note))

    ht = ("Hays Trinity GCD Drought Status: EMERGENCY. The District will "
          "not accept new well permit applications during this stage. "
          "30% District-wide curtailment in effect.")
    r = lf.parse_htgcd(ht, "fixture://htgcd")
    out.append(("feeds: htgcd reads stage, moratorium AND curtailment together",
                r.ok and r.current_stage == "EMERGENCY" and r.new_permit_moratorium
                and r.curtailment_pct == {"district_wide": 30},
                f"{r.current_stage} moratorium={r.new_permit_moratorium}"))

    bs = ("The District is in Stage 3 Exceptional Drought, which took effect "
          "August 10, 2025 based on drought triggers.")
    r = lf.parse_bseacd(bs, "fixture://bseacd")
    out.append(("feeds: bseacd reads the definitive stage sentence with its date",
                r.ok and "Stage 3" in (r.current_stage or "")
                and r.declared_on == "2025-08-10" and "2025-08-10" in r.evidence,
                f"{r.current_stage} declared {r.declared_on}"))
    out.append(("feeds: a stage in force for a year is not discounted — that is "
                "ordinary for a drought stage, not a neglected page",
                r.confidence == 0.9, str(r.confidence)))

    ct = "NEWS District Decreases Drought Stage from 3 to 2 effective immediately"
    r = lf.parse_ctgcd(ct, "fixture://ctgcd")
    out.append(("feeds: ctgcd transition headline yields the DESTINATION at 0.7",
                r.ok and r.current_stage == "Stage 2 (Moderate)" and r.confidence == 0.7,
                f"{r.current_stage} conf {r.confidence}"))
    r = lf.parse_ctgcd("The District is currently in Stage 4 conditions", "fixture://ctgcd")
    out.append(("feeds: ctgcd direct declaration outranks and reads Stage 4",
                r.ok and r.current_stage == "Stage 4 (Critical)", str(r.current_stage)))

    # ---- Hill Country UWCD: the district that had moved ---------------------
    hc = ("Contact US Public Notices Stage 4 Drought - Critical The Board of "
          "Directors of the Hill Country Underground Water Conservation District "
          "(\u201cDistrict\u201d) at their August 8, 2023 board meeting declared a "
          "Stage 4 Drought, which is Critical. The District recommends a 20% "
          "reduction in daily water demands, a 40% in maximum daily demands.")
    r = lf.parse_hcuwcd(hc, "fixture://hcuwcd")
    out.append(("feeds: hcuwcd reads the stage and its NAME, not just a number",
                r.ok and r.current_stage == "Stage 4 Drought - Critical",
                str(r.current_stage)))
    out.append(("feeds: hcuwcd dates the reading to the BOARD MEETING, not the fetch",
                r.declared_on == "2023-08-08", str(r.declared_on)))
    out.append(("feeds: a recommended cut is not a mandated one, and is keyed apart",
                r.curtailment_pct == {"voluntary_daily_demand": 20}
                and "RECOMMENDED, not ordered" in r.evidence,
                str(r.curtailment_pct)))
    out.append(("feeds: no moratorium language means no moratorium claim",
                r.new_permit_moratorium is False, str(r.new_permit_moratorium)))
    r_none = lf.parse_hcuwcd("Office hours are 8 to 4:30. Contact us.", "fixture://x")
    out.append(("feeds: hcuwcd with no declaration on the page reads NOTHING",
                not r_none.ok and r_none.current_stage is None, r_none.note))

    # ---- Headwaters GCD (Kerr) and Real-Edwards C&RD (Real, Edwards) ---------
    # Both pages as they read on 2026-11-15. Headwaters' homepage carries
    # zero-width spaces between its headings, kept here because the page has them.
    hg = ("Meeting Info' Webpage \u200b Special Announcement Kerr County is Currently in Stage 3 Drought "
          "Conditions STAGE 3 Goal: 30% reduction in water use \u200b \u200b Required Practices for Stage 3 "
          "Drought A.  Limit the irrigation of landscaped areas including lawns, parks,")
    r = lf.parse_hgcd(hg, "fixture://hgcd")
    out.append(("feeds: hgcd reads the homepage's current-stage sentence, and the stage's own goal as a required cut",
                r.ok and r.current_stage == "Stage 3 Drought" and r.curtailment_pct == {"district_goal": 30}
                and r.confidence == 0.7 and r.declared_on is None,
                f"{r.current_stage} {r.curtailment_pct} conf {r.confidence}"))
    out.append(("feeds: hgcd claims no moratorium, and no absence of one, where the page says nothing of permits",
                r.new_permit_moratorium is None, str(r.new_permit_moratorium)))
    r = lf.parse_hgcd(hg.replace("STAGE 3 Goal: 30%", "STAGE 4 Goal: 40%"), "fixture://hgcd")
    out.append(("feeds: hgcd keeps no goal whose heading names another stage",
                r.ok and r.current_stage == "Stage 3 Drought" and r.curtailment_pct is None
                and "Stage 4 at 40%" in r.note, r.note[:90]))
    r = lf.parse_hgcd(hg + " Exempt Well Owners are not restricted in terms of percentage reduction but are "
                      "encouraged", "fixture://hgcd")
    out.append(("feeds: hgcd says where the page holds exempt wells to no percentage",
                r.curtailment_pct == {"district_goal": 30} and "exempt wells held to no percentage" in r.evidence,
                r.evidence[-90:]))
    r = lf.parse_hgcd(hg + " Kerr County is Currently in Stage 4 Drought Conditions", "fixture://hgcd")
    out.append(("feeds: hgcd reads no stage where the page's sentences name two", not r.ok, r.note))
    rx = ("Skip to content Real-Edwards Conservation & Reclamation District Current Drought Stage: Stage 4 Home "
          "Directors and Staff District Overview Well Applications / Registration")
    r = lf.parse_recrd(rx, "fixture://recrd")
    out.append(("feeds: recrd reads the stage in the site's header, and no cut or moratorium it does not state",
                r.ok and r.current_stage == "Drought Stage 4" and r.confidence == 0.7
                and r.curtailment_pct is None and r.new_permit_moratorium is None,
                f"{r.current_stage} conf {r.confidence}"))
    r = lf.parse_recrd(rx + " Current Drought Stage: Stage 3", "fixture://recrd")
    out.append(("feeds: recrd reads none where its headers name two stages", not r.ok, r.note))
    r = lf.parse_recrd("Real-Edwards Conservation & Reclamation District Home", "fixture://recrd")
    out.append(("feeds: recrd with no header on the page reads nothing", not r.ok and r.current_stage is None, r.note))

    # ---- Clearwater UWCD (Bell) ---------------------------------------------
    # The homepage's Current Drought Status panel as it read on 2026-11-15: each aquifer's status after its own
    # label, over the District's table of its stages, and the date its figures are as of.
    cw = ("Current Drought Status Edwards Aquifer Trinity Aquifer Salado Creek Drought Edwards BFZ Aquifer: "
          "NO DROUGHT 1093.69 Ac-ft per month 18.38 cfs 2,000 901 No Drought 100% 80% 900 701 Stage 1: "
          "Awareness Recommend 10% Usage Reduction 79% 70% 700 401 Stage 2: Concern Recommend 20% Usage "
          "Reduction 69% 60% 400 201 Stage 3: Serious Recommend 30% Usage Reduction 59% 50% 200 0 Stage 4: "
          "Critical Recommend 40% Usage Reduction 49% 0% 34.036 PDI 103.14% Salado Creek Spring Discharge As "
          "of 11/6/2026 Precipitation Deficit Index (PDI) Trinity Aquifer: No Drought No Drought 100% 80% "
          "Stage 1: Awareness Recommend 10% Usage Reduction 79% 70% Stage 2: Concern Recommend 20% Usage "
          "Reduction 69% 60% Stage 3: Serious Recommend 30% Usage Reduction 59% 50% Stage 4: Critical "
          "Recommend 40% Usage Reduction 49% 0% 36.236 PDI 109.81% As of 11/6/2026 Precipitation Deficit "
          "Index (PDI) Salado Creek: Discharge & Gage Height Bell County Drought Status")
    from datetime import date as _cd
    r = lf.parse_cuwcd(cw, "fixture://cuwcd")
    out.append(("feeds: cuwcd reads each aquifer's own status, dated, and claims no cut the panel does not state",
                r.ok and r.current_stage == "No Drought (Edwards BFZ and Trinity aquifers)"
                and r.curtailment_pct is None and r.declared_on == "2026-11-06"
                and r.confidence == lf.age_confidence(0.9, _cd(2026, 11, 6)),
                f"{r.current_stage} {r.curtailment_pct} declared {r.declared_on} conf {r.confidence}"))
    r = lf.parse_cuwcd("A moratorium on new permits was lifted. " + cw, "fixture://cuwcd")
    out.append(("feeds: cuwcd claims no moratorium, and no absence of one, from a panel that says nothing of permits",
                r.ok and r.new_permit_moratorium is None, str(r.new_permit_moratorium)))
    t2 = cw.replace("Trinity Aquifer: No Drought", "Trinity Aquifer: Stage 2: Concern")
    r = lf.parse_cuwcd(t2, "fixture://cuwcd")
    out.append(("feeds: cuwcd reads a stage and the cut the District's table recommends for it, as voluntary",
                r.ok and r.current_stage == "Stage 2: Concern (Trinity Aquifer); No Drought (Edwards BFZ Aquifer)"
                and r.curtailment_pct == {"voluntary_trinity": 20}, f"{r.current_stage} {r.curtailment_pct}"))
    t3 = (cw.replace("Aquifer: NO DROUGHT", "Aquifer: Stage 3: Serious")
          .replace("Trinity Aquifer: No Drought", "Trinity Aquifer: Stage 1: Awareness"))
    r = lf.parse_cuwcd(t3, "fixture://cuwcd")
    out.append(("feeds: cuwcd names the worse aquifer's stage first, each with its own cut",
                r.ok and r.current_stage == ("Stage 3: Serious (Edwards BFZ Aquifer); "
                                             "Stage 1: Awareness (Trinity Aquifer)")
                and r.curtailment_pct == {"voluntary_edwards_bfz": 30, "voluntary_trinity": 10},
                str(r.current_stage)))
    r = lf.parse_cuwcd(t2.replace("Stage 2: Concern Recommend 20%", "Stage 2: Concern Require 20%"), "fixture://cuwcd")
    out.append(("feeds: cuwcd keys a cut the table says the District requires as required",
                r.ok and r.curtailment_pct == {"trinity": 20}, str(r.curtailment_pct)))
    r = lf.parse_cuwcd(cw.replace("Trinity Aquifer: No Drought", "Trinity Aquifer No Drought"), "fixture://cuwcd")
    out.append(("feeds: cuwcd reads nothing where an aquifer states no status of its own",
                not r.ok and "no 'Trinity Aquifer:' status" in r.note, r.note))
    two = cw.replace("Salado Creek: Discharge", "Trinity Aquifer: Stage 1: Awareness Salado Creek: Discharge")
    r = lf.parse_cuwcd(two, "fixture://cuwcd")
    out.append(("feeds: cuwcd reads nothing where an aquifer states two statuses",
                not r.ok and "2 statuses" in r.note, r.note))
    bad = cw.replace("Trinity Aquifer: No Drought", "Trinity Aquifer: Stage 2: Serious")
    r = lf.parse_cuwcd(bad, "fixture://cuwcd")
    out.append(("feeds: cuwcd reads nothing where a status names a stage as the table does not",
                not r.ok and "which the panel's table does not" in r.note, r.note))

    # age: one threshold, set where the PAGE's currency is in doubt — not where
    # the declaration merely stops being recent. A stage held for a year is
    # ordinary; three years without a revisit is not.
    from datetime import date as _d
    out.append(("feeds: a 3-year-old declaration is halved",
                lf.age_confidence(0.8, _d(2023, 8, 8), _d(2026, 8, 27)) == 0.4, ""))
    out.append(("feeds: a 1-year-old declaration is left alone",
                lf.age_confidence(0.9, _d(2025, 8, 10), _d(2026, 8, 27)) == 0.9, ""))
    out.append(("feeds: an undated reading is NOT penalised — no date is not "
                "evidence of age", lf.age_confidence(0.9, None) == 0.9, ""))

    # ---- a failed poll must not DELETE the last good reading ----------------
    import tempfile as _tf, json as _j, os as _os
    _fd, _sp = _tf.mkstemp(suffix=".json"); _os.close(_fd)
    good = lf.FeedReading("t_v1", True, "https://x", "2026-08-20",
                          current_stage="Stage 2", confidence=0.9, note="ok")
    lf.write_state({"t_v1": good}, _sp)
    bad = lf.FeedReading("t_v1", False, "https://x", "2026-08-27",
                         note="fetch blocked (HTTP 403)")
    lf.write_state({"t_v1": bad}, _sp)
    kept = _j.load(open(_sp))["readings"]["t_v1"]
    out.append(("feeds: a blocked poll keeps the last good stage",
                kept["ok"] and kept["current_stage"] == "Stage 2", str(kept.get("current_stage"))))
    out.append(("feeds: ...at its ORIGINAL as_of, so it still ages out",
                kept["as_of"] == "2026-08-20", kept["as_of"]))
    out.append(("feeds: ...and says the refresh failed, so it is not read as fresh",
                "403" in (kept.get("last_poll_failed") or "")
                and "NOT REFRESHED" in kept["note"], str(kept.get("last_poll_failed"))))
    _os.unlink(_sp)
    _fd, _sp = _tf.mkstemp(suffix=".json"); _os.close(_fd)
    lf.write_state({"t_v1": bad}, _sp)
    only = _j.load(open(_sp))["readings"]["t_v1"]
    out.append(("feeds: a failure with NO prior success stays a failure",
                only["ok"] is False and only["current_stage"] is None, str(only["ok"])))
    _os.unlink(_sp)

    # ---- Blanco: two numbers, two bases, in one rule ------------------------
    # Table 300.240 heads the lot-size column "(outside of Flood Plain)" and the
    # density column "Ratio of Total Acres to number of lots". Netting the
    # floodplain out of the DIVISOR — the general proxy for "lots cannot sit in
    # a floodplain" — then double-counts it.
    import landspec as _ls
    _spec = _ls.load("county_rules.yaml")
    _bl = next(c for c in _spec["counties"] if c["name"] == "Blanco")

    def _lots(f, ac=60.0, water="individual_well"):
        return _ls.yield_bound(_spec, _bl, _ls.Parcel(
            county="Blanco", gross_acres=ac, water_strategy=water,
            sewer_strategy="ossf_septic", sfha_fraction=f))["underwritable_lots"]

    out.append(("blanco: verified against the ADOPTED ordinance, so it yields a "
                "number at all", _lots(0.0) is not None, str(_lots(0.0))))
    out.append(("blanco: dry, the density cap binds — 60 ac / 6", _lots(0.0) == 10,
                str(_lots(0.0))))
    out.append(("blanco: half in the floodplain, 5 ac/lot outside it binds — 6 "
                "lots, not the 5 a netted divisor gave", _lots(0.5) == 6,
                str(_lots(0.5))))
    out.append(("blanco: entirely in the floodplain yields nothing",
                _lots(1.0) == 0, str(_lots(1.0))))
    out.append(("blanco: the ccn tier splits the same way — 60 ac / 4",
                _lots(0.0, water="public_water_ccn") == 15,
                str(_lots(0.0, water="public_water_ccn"))))
    _yb = _ls.yield_bound(_spec, _bl, _ls.Parcel(
        county="Blanco", gross_acres=60.0, water_strategy="individual_well",
        sewer_strategy="ossf_septic", sfha_fraction=0.5))
    out.append(("blanco: the popup can say WHICH of the two bounds bound",
                "total acres" in (_yb.get("basis_split") or ""), str(_yb.get("basis_split"))))

    # containment: a county that does NOT declare the split keeps the old
    # arithmetic exactly, flood or no flood. 31 rules carry a `measured_on` that
    # no code has ever read, and switching them all on to fix one county is the
    # mistake the reverted overlay-qualifier change already made.
    _ke = next(c for c in _spec["counties"] if c["name"] == "Kendall")
    _kp = _ls.Parcel(county="Kendall", gross_acres=100.0, water_strategy="individual_well",
                     sewer_strategy="ossf_septic", sfha_fraction=0.2)
    _ky = _ls.yield_bound(_spec, _ke, _kp)
    out.append(("blanco: a county without the declared split is untouched — "
                "still floor(usable / divisor)",
                _ky["underwritable_lots"] == 8 and "basis_split" not in _ky,
                f"{_ky['underwritable_lots']} lots"))
    return out


def _spearman(a: list[float], b: list[float]) -> float | None:
    """Rank correlation without scipy. Ties averaged."""
    n = len(a)
    if n < 3:
        return None

    def ranks(v):
        order = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r

    ra, rb = ranks(a), ranks(b)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    da = sum((x - ma) ** 2 for x in ra) ** 0.5
    db = sum((y - mb) ** 2 for y in rb) ** 0.5
    return None if da == 0 or db == 0 else num / (da * db)


def calibrate_packet(key_path: str, responses_path: str) -> dict:
    """Score a returned broker packet against the engine's own answers.

    Reads the key written by platform/etl/calibration_packet.py and a responses
    file keyed by packet index: {"1": {"bucket": "LOOK", "per_acre": 9000,
    "note": "..."}, ...}

    Reports the two things that matter, which are not the same thing:

      BUCKET COVERAGE — does the engine's score land inside the range implied by
        where a knowledgeable person put the parcel? This tests the BAND. Low
        coverage means the engine is confidently wrong, which is the failure
        that gets money lost.
      RANK CORRELATION — does the engine order parcels the way the broker does?
        This tests the RANKING, which is what a shortlist actually is. An engine
        can be badly calibrated in absolute terms and still rank perfectly, and
        that engine is still useful. The reverse is not.
    """
    with open(key_path) as fh:
        key = json.load(fh)
    with open(responses_path) as fh:
        resp = json.load(fh)

    rows = []
    for p in key["parcels"]:
        r = resp.get(str(p["packet_index"])) or resp.get(p["packet_index"])
        if not r or not r.get("bucket"):
            continue
        b = str(r["bucket"]).strip().upper()
        if b not in BUCKET_RANGE:
            continue
        lo, hi = BUCKET_RANGE[b]
        es = p["engine_score"]
        rows.append({"idx": p["packet_index"], "acres": p["acres"], "bucket": b,
                     "engine": es, "in_bucket": es is not None and lo <= es <= hi,
                     "band": (p["band_lo"], p["band_hi"]),
                     "bucket_rank": BUCKET_ORDER.index(b),
                     "per_acre": r.get("per_acre"), "note": r.get("note", "")})
    if not rows:
        return {"answered": 0, "total": len(key["parcels"])}
    rho = _spearman([r["engine"] or 0 for r in rows], [float(r["bucket_rank"]) for r in rows])
    cov = sum(r["in_bucket"] for r in rows) / len(rows)
    scores = [r["engine"] for r in rows if r["engine"] is not None]
    spread = (max(scores) - min(scores)) if scores else 0.0

    # The two metrics fail in different ways and the difference is the whole
    # diagnosis. A synthetic broker agreeing PERFECTLY with the engine still
    # scored 60% coverage on the first Burnet packet, because every gate-passing
    # parcel in that county lands between 55 and 71 — there is no score in
    # Burnet that reads "wouldn't touch it". That is scale compression, not
    # disagreement, and rescaling is a far smaller problem than mis-ranking.
    if rho is not None and rho >= 0.7 and cov < 0.7:
        verdict = ("RANKS WELL, SCALE COMPRESSED — the ordering matches the broker but the "
                   f"absolute numbers cluster in {spread:.0f} points. Trust the shortlist, "
                   "not the number. Widen the scale before quoting scores to anyone.")
    elif rho is not None and rho < 0.3:
        verdict = ("RANKING DISAGREES — this is the serious one. The engine is ordering "
                   "parcels differently from someone who knows the ground; check which "
                   "sub-score is driving the parcels you disagree on.")
    elif cov >= 0.7 and (rho or 0) >= 0.7:
        verdict = "AGREES on both ordering and level."
    else:
        verdict = "MIXED — read the per-parcel rows below."

    return {"answered": len(rows), "total": len(key["parcels"]),
            "bucket_coverage": cov, "rank_correlation": rho,
            "score_spread": spread, "verdict": verdict, "rows": rows}


def calibrate() -> dict:
    verified = [r for r in REFERENCES if r.verified and r.human_score is not None]
    rows = []
    for r in verified:
        res = _score(r.county, **r.fields)
        lo, hi = res["band"]
        rows.append({"label": r.label, "engine": res["score"], "band": (lo, hi),
                     "human": r.human_score,
                     "in_band": lo <= r.human_score <= hi,
                     "abs_err": abs((res["score"] or 0) - _set(r.human_score))})
    n = len(rows)
    if n == 0:
        return {"verified": 0, "pending": len(REFERENCES)}
    mae = sum(x["abs_err"] for x in rows) / n
    coverage = sum(x["in_band"] for x in rows) / n
    return {"verified": n, "pending": len(REFERENCES) - n, "mae": mae,
            "band_coverage": coverage, "rows": rows}


# -------------------------------------------------------------------- main ---

def feed_network_checks() -> list[tuple[str, bool, str]]:
    """The live-feed poll under the crawlers' network rule (landfeeds.py, THE NETWORK RULE), on a connection that
    answers from a table and records what it was asked: nothing here reaches a site."""
    import json as _j, os as _os, tempfile as _tf
    from datetime import date as _d
    from typing import Any
    from urllib.request import Request as _Req
    import landfeeds as lf
    rr = lf._robotsrule()
    today = _d.today().isoformat()
    out = []

    class _Table(lf.Net):
        def __init__(self, robots: dict, pages: dict) -> None:
            self.answers, self.pages, self.asked, self.waits = robots, pages, [], []
            self.robots = rr.Robots(self._robots_txt, lf.ROBOT_NAMES)
            self.sleep = self.waits.append

        def _robots_txt(self, origin: str) -> tuple[int, str]:
            self.asked.append(origin + "/robots.txt")
            return self.answers.get(origin, (404, ""))

        def get(self, url: str) -> tuple[int, bytes, str | None]:
            self.asked.append(url)
            code, body = self.pages[url]
            return code, body, None

    eaa_url, bse_url = "https://a.example/", lf.PARSER_URLS["bseacd_drought_v1"]
    eaa_page = b"<p>San Antonio Pool Stage 2 30% CURRENT REDUCTION, J-17 10-day avg 641.2 ft</p>" + b" " * 2100
    bse_page = b"<p>The District is in Stage 2 Alarm Drought, effective October 1, 2026.</p>" + b" " * 2100
    spec = {"counties": [{"name": "T", "groundwater_districts": [
        {"district_name": "A", "live_feed": {"url": eaa_url, "parser_id": "eaa_cpm_v1"}},
        {"district_name": "B", "live_feed": {"url": "https://b.example/", "parser_id": "bseacd_drought_v1"}}]}]}
    eaa, rob = {"eaa_cpm_v1"}, "https://a.example/robots.txt"

    def _state(readings: dict, prior: dict | None = None) -> dict:
        fd, path = _tf.mkstemp(suffix=".json")
        _os.close(fd)
        if prior is not None:
            with open(path, "w") as fh:
                _j.dump({"readings": prior}, fh)
        lf.write_state(readings, path, keep={"eaa_cpm_v1", "bseacd_drought_v1"})
        with open(path) as fh:
            st = _j.load(fh)
        _os.unlink(path)
        return st

    t = _Table({"https://a.example": (200, "User-agent: *\nDisallow: /\n")}, {})
    r = lf.poll_spec(spec, None, eaa, net=t)["eaa_cpm_v1"]
    out.append(("feeds: robots.txt first, and a page it disallows is not asked",
                not r.ok and "disallows" in r.note and r.refused is None and t.asked == [rob],
                f"asked {t.asked}"))
    t = _Table({"https://a.example": (200, "User-agent: *\nCrawl-delay: 7\n")}, {eaa_url: (200, eaa_page)})
    r = lf.poll_spec(spec, None, eaa, net=t)["eaa_cpm_v1"]
    out.append(("feeds: a site's Crawl-delay is kept before its page",
                r.ok and r.current_stage == "Stage 2 CPM (San Antonio Pool)" and t.waits == [7.0]
                and t.asked == [rob, eaa_url], f"waited {t.waits}"))
    t = _Table({}, {eaa_url: (403, b"")})
    r = lf.poll_spec(spec, None, eaa, net=t)["eaa_cpm_v1"]
    st = _state({"eaa_cpm_v1": r})
    t2, t3 = _Table({}, {eaa_url: (200, eaa_page)}), _Table({}, {eaa_url: (200, eaa_page)})
    left, asked = lf.poll_spec(spec, st, eaa, net=t2), lf.poll_spec(spec, st, eaa, again=True, net=t3)
    out.append(("feeds: a 403 is kept as the site's refusal, and not asked again",
                r.refused == {"on": today, "answer": "HTTP 403"}
                and st["readings"]["eaa_cpm_v1"]["refused"] == r.refused
                and left == {} and t2.asked == [] and asked["eaa_cpm_v1"].ok and eaa_url in t3.asked,
                f"refused {r.refused}; then asked {t2.asked}, with --again {t3.asked}"))
    t = _Table({}, {eaa_url: (202, b"<html>a challenge</html>")})
    r = lf.poll_spec(spec, None, eaa, net=t)["eaa_cpm_v1"]
    t2 = _Table({"https://a.example": (403, "")}, {})
    r2 = lf.poll_spec(spec, None, eaa, net=t2)["eaa_cpm_v1"]
    out.append(("feeds: a challenge's 202 and a refused robots.txt are refusals too",
                (r.refused or {}).get("answer") == "HTTP 202 (a challenge)"
                and (r2.refused or {}).get("answer") == "robots.txt HTTP 403" and t2.asked == [rob],
                f"{(r.refused or {}).get('answer')}; {(r2.refused or {}).get('answer')}"))
    t = _Table({"https://a.example": (0, "")}, {})
    r = lf.poll_spec(spec, None, eaa, net=t)["eaa_cpm_v1"]
    out.append(("feeds: a robots.txt that does not answer is no refusal, and no page is asked",
                not r.ok and r.refused is None and "could not be reached" in r.note
                and t.asked == [rob], r.note[:60]))
    was = {"eaa_cpm_v1": {"parser_id": "eaa_cpm_v1", "ok": True, "source_url": eaa_url, "as_of": "2026-11-01",
                          "current_stage": "Stage 3 CPM (San Antonio Pool)", "note": "w", "refused": None},
           "bseacd_drought_v1": {"parser_id": "bseacd_drought_v1", "ok": True, "source_url": bse_url,
                                 "as_of": "2026-11-01", "current_stage": "Stage 1 Drought", "note": "w"}}
    t = _Table({}, {bse_url: (200, bse_page)})
    st = _state(lf.poll_spec(spec, {"readings": was}, {"bseacd_drought_v1"}, net=t), was)
    sr = st["readings"]
    out.append(("feeds: a poll of some feeds keeps the others' readings as they were",
                sr["eaa_cpm_v1"] == was["eaa_cpm_v1"] and sr["bseacd_drought_v1"]["as_of"] == today
                and sr["bseacd_drought_v1"]["current_stage"] == "Stage 2 Alarm Drought" and t.asked[-1] == bse_url,
                str(sorted(sr))))
    t = _Table({}, {eaa_url: (403, b"")})
    st = _state(lf.poll_spec(spec, {"readings": was}, eaa, net=t), was)
    kept = st["readings"]["eaa_cpm_v1"]
    out.append(("feeds: a refusal keeps the last good reading at its own date, and says so",
                kept["ok"] and kept["as_of"] == "2026-11-01" and kept["refused"] == {"on": today, "answer": "HTTP 403"}
                and "refused (HTTP 403)" in kept["last_poll_failed"], str(kept.get("last_poll_failed"))[:60]))
    held = lf._HeldRedirects()
    held.robots = rr.Robots(lambda o: (200, "User-agent: *\nDisallow: /private\n"), lf.ROBOT_NAMES)
    follow: Any = held.redirect_request
    barred = follow(_Req("https://a.example/x"), None, 302, "Found", {}, "https://a.example/private/p")
    went = follow(_Req("https://a.example/x"), None, 302, "Found", {}, "https://a.example/open")
    out.append(("feeds: a redirect the site's robots.txt disallows is not followed",
                barred is None and held.barred == "https://a.example/private/p"
                and went is not None and went.full_url == "https://a.example/open", str(held.barred)))

    class _Moved(_Table):
        def get(self, url: str) -> tuple[int, bytes, str | None]:
            self.asked.append(url)
            return 302, b"", "https://c.example/p"
    _, moved, moved_refused = lf.fetch_text("https://a.example/x", _Moved({"https://c.example": (0, "")}, {}))
    out.append(("feeds: a redirect not followed is put down to the target's own robots.txt",
                "where the site's robots.txt could not be reached" in moved and "disallows" not in moved
                and moved_refused is None, moved[:90]))
    return out


def main():
    print("=" * 66)
    print("SELF-CONSISTENCY  (scoring logic — runs today)")
    print("=" * 66)
    checks = (consistency_checks() + freshness_checks() + overlay_checks() + stale_water_checks()
              + parser_fixture_checks() + feed_network_checks() + yield_mechanics_checks() + energy_checks()
              + solar_checks() + frontage_checks() + state_floor_checks() + layer_district_checks() + reach_checks()
              + area_share_checks() + coverage_checks()
              + water_assumption_checks())
    for name, ok, detail in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:<40} {detail}")
    passed = sum(1 for _, ok, _ in checks if ok)
    print(f"\n  {passed}/{len(checks)} checks passed"
          + ("" if passed == len(checks) else "  <-- INVESTIGATE FAILURES"))

    print("\n" + "=" * 66)
    print("CALIBRATION  (vs broker-verified reality)")
    print("=" * 66)
    # A returned broker packet is the real calibration; the hand-keyed
    # References below remain as a second, optional path.
    for kp in sorted(glob.glob(os.path.join("contacts", "*_calibration_key.json"))):
        rp = kp.replace("_calibration_key.json", "_calibration_responses.json")
        county = os.path.basename(kp).split("_")[0]
        if not os.path.exists(rp):
            print(f"  {county}: packet built, awaiting the broker's answers")
            print(f"    give them  contacts/{county}_calibration_packet.md")
            print(f"    save reply {os.path.basename(rp)}  ->  "
                  '{"1": {"bucket": "LOOK", "per_acre": 9000, "note": "..."}, ...}')
            continue
        pk = calibrate_packet(kp, rp)
        if not pk.get("answered"):
            print(f"  {county}: responses file has no usable buckets")
            continue
        print(f"  {county}: {pk['answered']}/{pk['total']} answered")
        print(f"    bucket coverage  {pk['bucket_coverage']:.0%}   "
              "(does the engine land where a knowledgeable person put it?)")
        rho = pk["rank_correlation"]
        print(f"    rank correlation {('n/a' if rho is None else f'{rho:+.2f}')}   "
              "(does it ORDER them the same way?)")
        print(f"    {pk['verdict']}")
        for r in sorted(pk["rows"], key=lambda x: -(x["engine"] or 0)):
            flag = "" if r["in_bucket"] else "   <-- outside the bucket"
            print(f"      #{r['idx']:<2} {r['acres']:>7,.0f} ac  engine {r['engine']:>5}  "
                  f"broker {r['bucket']:<6}{flag}")
    c = calibrate()
    if not c.get("verified"):
        print(f"\n  {c['pending']} hand-keyed reference parcel(s) still unverified.")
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

#!/usr/bin/env python3
"""
solarscore — what a parcel is worth for a SOLAR lease. A third engine.

landscore asks "can I subdivide this and sell lots". energyscore asks "what is
under it and can I get the product out". This asks a question neither of them
touches: can a developer put a utility-scale array here and physically connect
it to the grid. The three share the parcel inventory and almost nothing else.

THE SAME DATA, THE OPPOSITE SIGN — which is the clearest argument that this
belongs in its own engine rather than as a mode of another. A tract split across
a dozen undivided interests is a FIND for a mineral buyer: interests scattered
across heirs, each too small for anyone to be watching, and no single owner
positioned to say no. For a solar developer the identical fact is close to
fatal, because a 100 MW array needs 700-1,000 contiguous acres and every
additional signature is another chance for the site to die. cotenancy_bulk
writes one field and the two engines read it in opposite directions.

Water inverts too, twice over: a constraint in landscore, an asset in
energyscore, and here mostly an irrelevance — panels do not need groundwater and
a district that will not issue a permit does not stop an array.

FOUR SUB-SCORES:

    interconnect  distance to a line you can land on, and to a substation
    assembly      contiguous acreage under ONE owner
    cost          land basis, because solar competes on $/acre against nothing
    buildable     slope and floodplain

WHAT DOMINATES. Interconnection cost scales with distance to usable voltage and
swamps everything else: a perfect 1,000-acre site 30 km from a 138 kV line is
not a site. So `interconnect` carries half the weight, and a parcel with no grid
pass scores nothing at all rather than being ranked on its acreage.

WHAT IS NOT HERE, and must not be inferred from a high score:

  * THE ERCOT QUEUE. Whether a substation has a spare bay, what the hosting
    capacity is, how long the interconnection queue is at that node, and what
    curtailment history the area carries are the questions that actually decide
    a project, and none of them is in any layer here. Proximity is a NECESSARY
    condition and never a sufficient one.
  * SLOPE, on most parcels. terrain_bulk measures it per parcel against an
    elevation service and has run on 4 of the 109 play counties; running it on
    5.1M parcels is not a thing to do to someone else's API. So `buildable`
    returns None nearly everywhere and says which input it wanted.
  * Title, easements, existing leases, and whether the owner will talk.
"""

from __future__ import annotations

from landscore import SubScore, clamp, attenuate, acres_phrase, metres

# A utility-scale array needs roughly 5-10 acres per MW. These are the sizes at
# which a developer's economics change, not arbitrary bands.
MW_ACRES = 7.5                  # mid of the usual range, for stating a size
SMALL_AC = 50.0                 # below this, community solar at best
UTILITY_AC = 700.0              # ~100 MW, the size most developers are hunting

# Voltage a project can actually land on. A 69 kV distribution tap will not take
# a utility-scale array however close it sits — the same fact grid_bulk records.
USABLE_KV = 100.0


def _kv(v) -> float | None:
    try:
        kv = float(v)
    except (TypeError, ValueError):
        return None
    return kv if kv > 0 else None


def score_interconnect(rec: dict) -> SubScore:
    """Distance to a line worth landing on, and to a substation.

    Two answers, not one. grid_bulk keeps the nearest line and the nearest
    TRANSMISSION-class line apart precisely because a 69 kV tap next door does
    not substitute for the 138 kV line 6 km away, and collapsing them would
    make a distribution stub look like an interconnection.
    """
    any_m = rec.get("parcel.grid_line_m")
    hv_m = rec.get("parcel.grid_hv_m")
    hv_kv = _kv(rec.get("parcel.grid_hv_kv"))
    sub_m = rec.get("parcel.substation_m")
    if any_m is None and hv_m is None and sub_m is None:
        return SubScore("interconnect", None,
                        penalties=["no grid pass run — the dominant variable is "
                                   "unmeasured, so nothing else is worth ranking"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 30.0, 1.0
    if hv_m is not None:
        drivers.append(f"{hv_kv:,.0f} kV line {metres(hv_m)} away"
                       if hv_kv else f"transmission line {metres(hv_m)} away")
        # CONTINUOUS IN DISTANCE, because the cost is. Banding this into
        # near/mid/far tied 65 Frio parcels at exactly 73.0 and made the
        # top-300 cut arbitrary among equals — a step function throws away
        # information the measurement actually has. Gentle decay: full credit
        # at the fence line, half of it at ~3 km, and still something at 20 km.
        s += 40.0 / (1.0 + (hv_m / 3000.0))
        if hv_kv and hv_kv >= 345:
            s += 6.0
            drivers.append("EHV — takes a large project without a rebuild")
    elif any_m is not None:
        kv = _kv(rec.get("parcel.grid_line_kv"))
        pens.append(f"nearest line is {kv:,.0f} kV" if kv else "nearest line voltage unknown")
        pens.append(f"no line above {USABLE_KV:,.0f} kV within reach — a "
                    f"distribution tap will not take a utility-scale array")
        s -= 12.0
    if sub_m is not None:
        drivers.append(f"substation {sub_m/1000:,.1f} km away")
        s += 15.0 / (1.0 + (sub_m / 6000.0))
    else:
        conf = attenuate(conf, 0.8)
        pens.append("no substation within reach — a line is not a connection point")
    # The part nothing free can answer, said on every parcel rather than once.
    pens.append("proximity only — queue position, hosting capacity and spare bay "
                "are ERCOT questions no layer here answers")
    conf = attenuate(conf, 0.6)
    return SubScore("interconnect", clamp(s), drivers, pens, conf)


def score_assembly(rec: dict) -> SubScore:
    """Contiguous acreage under ONE owner.

    This is where the mineral engine's find becomes this engine's problem. A
    tract carrying several undivided interests needs every holder to sign, and a
    developer with a queue position and a deadline will walk rather than chase
    the twelfth heir.
    """
    ac = rec.get("parcel.gross_acres")
    if not isinstance(ac, (int, float)) or ac <= 0:
        return SubScore("assembly", None, penalties=["no acreage"], confidence=0.5)
    drivers, pens = [], []
    s, conf = 25.0, 1.0
    mw = ac / MW_ACRES
    # The BANDS stay, because they are real discontinuities in a developer's
    # economics rather than a convenience: 100 MW on one parcel is a different
    # conversation from a community array. But a continuous term rides on top,
    # so 900 acres outranks 710 instead of tying with it.
    if ac >= UTILITY_AC:
        s += 50.0
        drivers.append(f"{acres_phrase(ac)} — about {mw:,.0f} MW on one parcel")
    elif ac >= 200:
        s += 32.0
        drivers.append(f"{acres_phrase(ac)} — about {mw:,.0f} MW, or a piece of a "
                       f"larger assembly")
    elif ac >= SMALL_AC:
        s += 12.0
        drivers.append(f"{acres_phrase(ac)} — community scale, not utility")
    else:
        pens.append(f"{acres_phrase(ac)} — too small to matter on its own")
    s += min(8.0, 8.0 * (ac / (UTILITY_AC * 3)))     # size within the band
    co = rec.get("parcel.cotenant_accounts")
    ow = rec.get("parcel.cotenant_owners")
    if isinstance(co, int) and co > 1:
        # The inversion. Same field, opposite reading from energyscore.
        s -= min(35.0, 8.0 * (co - 1))
        pens.append(f"{co} accounts share this tract"
                    + (f" under {ow} owners" if ow else "")
                    + " — every undivided interest is another signature, and a "
                      "developer on a queue deadline will walk instead")
    elif rec.get("parcel.cotenant_accounts") is None:
        # Absence is county filing practice, not evidence of a single owner.
        conf = attenuate(conf, 0.85)
        pens.append("undivided interests not published by this county — one owner "
                    "is not established")
    pens.append("acreage is the appraisal roll's, and contiguity across adjacent "
                "parcels is not measured here")
    conf = attenuate(conf, 0.8)
    return SubScore("assembly", clamp(s), drivers, pens, conf)


def score_cost(rec: dict) -> SubScore:
    """Land basis. Solar rent competes against whatever the land already earns,
    which in West Texas is often very little — that is the whole business."""
    lv = rec.get("parcel.land_value")
    ac = rec.get("parcel.gross_acres")
    if not isinstance(lv, (int, float)) or lv <= 0 \
            or not isinstance(ac, (int, float)) or ac <= 0:
        return SubScore("cost", None,
                        penalties=["no land value published for this county"],
                        confidence=0.5)
    vpa = lv / ac
    drivers, pens = [f"${vpa:,.0f}/acre assessed"], []
    s = 85.0 if vpa < 1000 else 65.0 if vpa < 3000 else 40.0 if vpa < 8000 else 15.0
    if vpa >= 8000:
        pens.append("expensive ground — rent has to beat a higher alternative use")
    pens.append("assessed value is not market and not a rent comparable")
    return SubScore("cost", clamp(s), drivers, pens, attenuate(1.0, 0.7))


def score_buildable(rec: dict) -> SubScore:
    """Slope and floodplain. Returns None on most parcels, and says why."""
    slope = rec.get("parcel.avg_slope_pct")
    sfha = rec.get("parcel.sfha_fraction")
    fw = rec.get("parcel.floodway_fraction")
    f5 = rec.get("parcel.flood_500yr_fraction")
    if slope is None and sfha is None and fw is None:
        return SubScore("buildable", None,
                        penalties=["no terrain pass here — slope is measured per "
                                   "parcel against an elevation service and has "
                                   "run on 4 of 109 counties"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 60.0, 1.0
    if slope is not None:
        # Fixed-tilt wants under ~5%; past ~10% grading dominates the budget.
        if slope <= 3:
            s += 25.0
            drivers.append(f"{slope:.1f}% slope — flat enough for fixed-tilt")
        elif slope <= 6:
            s += 10.0
            drivers.append(f"{slope:.1f}% slope — workable")
        else:
            s -= 25.0
            pens.append(f"{slope:.1f}% slope — grading dominates the budget")
    else:
        conf = attenuate(conf, 0.7)
    if sfha is not None:
        if sfha > 0.25:
            s -= 20.0
            pens.append(f"{sfha*100:.0f}% in FEMA floodplain")
        else:
            drivers.append(f"{sfha*100:.0f}% in FEMA floodplain")
    else:
        conf = attenuate(conf, 0.85)
    # The regulatory floodway (floodzones_bulk): no fill and no structure,
    # and racking is a structure. The 0.2% zone is where arrays get built
    # with elevated equipment pads — said, not scored.
    if fw and fw > 0.02:
        s -= 30.0 if fw > 0.25 else 15.0
        pens.append(f"regulatory floodway on {fw*100:.0f}% — no racking, no fill there")
    if f5 and f5 > 0.25:
        drivers.append(f"0.2% annual chance zone on {f5*100:.0f}% — elevate the pads, insurable")
    return SubScore("buildable", clamp(s), drivers, pens, conf)


# Interconnection cost swamps everything else, so it carries half.
WEIGHTS = {"interconnect": 0.50, "assembly": 0.25, "cost": 0.15, "buildable": 0.10}


def score(rec: dict) -> dict:
    """All four sub-scores, and a composite over the ones that resolved.

    Same shape as energyscore, and for the same reason: two losses added rather
    than a chain of multiplications, because the composite is a weighted MEAN
    and averaging independent estimates reduces spread instead of compounding
    it. See the note in energyscore.score.
    """
    subs = {"interconnect": score_interconnect(rec), "assembly": score_assembly(rec),
            "cost": score_cost(rec), "buildable": score_buildable(rec)}
    live = {k: v for k, v in subs.items() if v.value is not None}
    # Without the dominant variable there is nothing worth ranking. A parcel is
    # not a solar site because it is big and cheap.
    if "interconnect" not in live:
        return {"score": None, "band": None, "subscores": subs, "confidence": 0.0,
                "why_none": "no grid pass — interconnection decides this and is "
                            "unmeasured here"}
    wsum = sum(WEIGHTS[k] for k in live)
    val = sum((subs[k].value or 0.0) * WEIGHTS[k] for k in live) / wsum   # live: every value is set
    missing_w = 1.0 - wsum
    conf_pen = sum(WEIGHTS[k] * (1.0 - subs[k].confidence) for k in live)
    conf = max(0.0, min(1.0, 1.0 - missing_w - conf_pen))
    half = 100.0 * (0.5 * missing_w + 0.4 * conf_pen)
    return {"score": round(val, 1),
            "band": (round(clamp(val - half), 1), round(clamp(val + half), 1)),
            "subscores": subs, "confidence": round(conf, 3)}

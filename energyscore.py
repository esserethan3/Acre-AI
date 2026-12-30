#!/usr/bin/env python3
"""
energyscore — what is a parcel worth for its ENERGY, not its buildability.

A separate engine from landscore. That one asks "can I subdivide this and sell
lots"; this one asks "what is under it, does anyone already own it, and can I
get the product out". They share the parcel inventory and nothing else — the
subdivision ordinance work that is landscore's moat prices nothing here.

Five sub-scores, deliberately not collapsed into one number until the caller
asks, because they answer different questions and a buyer trades between them:

    resource      plays present, thickness, depth        what is down there
    proven        wells nearby and their status          has it been shown to work
    availability  leased? producing? orphaned?           can it be acquired
    water         aquifer, district, disposal            frac supply and disposal
    liability     orphan wells, cleanup sites            what comes with it

THE DISCIPLINE IS INHERITED, because it is the part that was expensive to learn:

  * An unmeasured input REDUCES CONFIDENCE. It never scores as zero. Absent
    thickness means EIA published no contours for that play, not thin rock.
  * Independent unknowns MULTIPLY (landscore.attenuate), so the second missing
    input is not free.
  * A bound, not a point, wherever the source is a bound. Thickness arrives as
    a bracketing interval because isopachs are contour lines, and squeezing
    that to a midpoint would launder a contour map into a measurement.

WHAT IS NOT HERE, and must not be faked: private mineral SEVERANCE. Whether an
owner severed the estate under a parcel, and to whom, is a deed-records question
— measured on 23,501 Reeves CAD records, the free layers contain zero mineral
accounts. What the State owns, by the General Land Office's map of its leases,
the state_minerals line tells (platform/etl/stateleases.py), not this score.
`availability` therefore scores what CAN be seen (wells, status, orphan) and
reports severance as unknown. A high availability score means "no visible
encumbrance", never "the minerals are yours to buy".
"""

from __future__ import annotations
import math

from landscore import SubScore, clamp, attenuate, acres_phrase, metres

# Plays EIA does not contour. Absent thickness in these is a PUBLISHING gap.
UNCONTOURED = {"Barnett", "Haynesville-Bossier", "Bone Spring", "Delaware",
               "Abo-Yeso", "Glorieta-Yeso", "Bend"}

# A well that can still produce vs one that is finished with. Both leave a pad;
# only the first carries an operator, a lease and a royalty stream.
_LIVE = ("OIL WELL", "GAS WELL", "OIL/GAS WELL", "SHUT-IN", "INJECTION",
         "DISPOSAL", "WATER SUPPLY")


def _live_well(desc: str | None) -> bool:
    d = (desc or "").upper()
    if d.startswith("PLUGGED") or "CANCELED" in d or "DRY HOLE" in d:
        return False
    return any(k in d for k in _LIVE)


def _mid(bound: dict | None) -> float | None:
    """Midpoint of a bracketing interval, ONLY for scoring — never reported as
    a measurement. Open-ended brackets (confident=False) return the single
    contour they touched, which the caller must treat as a floor."""
    if not bound:
        return None
    return (bound["lo"] + bound["hi"]) / 2.0


def score_resource(rec: dict) -> SubScore:
    """What is under it: stacked pay, thickness, depth.

    Stacking is the Permian thesis — a section over Spraberry AND Wolfcamp is
    worth more than either alone — so plays add rather than max.
    """
    plays = rec.get("parcel.plays") or []
    if not plays:
        return SubScore("resource", None, penalties=["no named play"], confidence=0.6)
    drivers, pens = [f"{len(plays)} play(s): {', '.join(plays)}"], []
    s, conf = 40.0, 1.0
    s += min(20.0, 8.0 * (len(plays) - 1))          # stacked pay
    thick = rec.get("parcel.play_thickness_ft") or {}
    depth = rec.get("parcel.play_depth_ft") or {}
    total_ft = 0.0
    for p in plays:
        t = _mid(thick.get(p))
        if t is None:
            if p in UNCONTOURED:
                pens.append(f"{p}: EIA publishes no isopach — thickness UNKNOWN")
            conf = attenuate(conf, 0.85)
            continue
        total_ft += t
        if not thick[p].get("confident"):
            conf = attenuate(conf, 0.9)             # open-ended bracket: a floor
    if total_ft:
        drivers.append(f"{total_ft:,.0f} ft combined pay")
        s += min(25.0, total_ft / 40.0)
    # Depth is a cost, not a virtue: deeper is dearer to drill.
    ds = [_mid(depth.get(p)) for p in plays if depth.get(p)]
    ds = [d for d in ds if d is not None]
    if ds:
        deepest = min(ds)                            # elevation: more negative = deeper
        drivers.append(f"top of pay {deepest:,.0f} ft elevation")
        if deepest < -10000:
            s -= 8.0
            pens.append("deep target — higher drilling cost")
    else:
        conf = attenuate(conf, 0.8)
    return SubScore("resource", clamp(s), drivers, pens, conf)


def score_proven(rec: dict) -> SubScore:
    """Has production been demonstrated here? Offset wells are the cheapest
    evidence available without licensing production data."""
    on = rec.get("parcel.wells_on_site")
    live_on = rec.get("parcel.wells_live_on_site")
    near_m = rec.get("parcel.nearest_well_m")
    status = rec.get("parcel.nearest_well_status")
    checked = rec.get("parcel.wells_checked_m")
    if on is None and near_m is None and checked is None:
        return SubScore("proven", None, penalties=["no well data pulled"], confidence=0.5)
    drivers, pens = [], []
    s, conf = 35.0, 1.0
    if on:
        drivers.append(f"{on} well(s) on the parcel")
        s += 25.0
        if live_on:
            drivers.append(f"{live_on} still active")
            s += 10.0
    elif on == 0:
        # a MEASURED zero, only possible with a boundary
        drivers.append("no well on the parcel (boundary checked)")
    if near_m is not None:
        if near_m <= 400:
            drivers.append(f"{status or 'well'} {metres(near_m)} away")
            # CONTINUOUS INSIDE THE RADIUS. Banding this made 221 of Midland's
            # top 400 leads tie on the same number, so which ones reached the
            # map was a coin flip reported as a rank. A well at the fence line
            # is better offset control than one at 390 m, and the data says so.
            near = 1.0 - (near_m / 400.0)
            s += (15.0 if _live_well(status) else 6.0) * (0.55 + 0.45 * near)
        else:
            pens.append(f"nearest well {near_m/1000:,.1f} km")
    elif checked:
        # Searched and found nothing. That is a real answer about undrilled
        # acreage, not a missing one — no offset control, at full confidence.
        s -= 12.0
        pens.append(f"no well within {metres(checked)} — no offset control")
    else:
        conf = attenuate(conf, 0.85)
    # Never confuse offset control with title.
    pens.append("offset evidence only — production history not licensed")
    conf = attenuate(conf, 0.75)
    return SubScore("proven", clamp(s), drivers, pens, conf)


def score_availability(rec: dict) -> SubScore:
    """Can it be acquired? Scores what is VISIBLE. Severance is unknown and is
    reported as such — a high score here means no visible encumbrance, never
    that the minerals are for sale."""
    # Same rule: with no well evidence at all there is nothing to say about
    # availability beyond the severance gap, and the severance gap alone is not
    # a score. Only the well signals make this answerable.
    if (rec.get("parcel.wells_on_site") is None
            and rec.get("parcel.nearest_well_m") is None
            and rec.get("parcel.wells_checked_m") is None
            and not rec.get("parcel.orphan_well_near")):
        return SubScore("availability", None,
                        penalties=["severance unknown AND no well pass — nothing to score"],
                        confidence=0.3)
    drivers, pens = [], ["private mineral severance UNKNOWN — not in any free layer"]
    s, conf = 50.0, 1.0
    conf = attenuate(conf, 0.6)                      # the severance gap dominates
    live_on = rec.get("parcel.wells_live_on_site")
    on = rec.get("parcel.wells_on_site")
    if live_on:
        s -= 25.0
        pens.append(f"{live_on} active well(s) — almost certainly under lease")
    elif on:
        s += 10.0
        drivers.append("wells present but none active — lease may have lapsed")
    if rec.get("parcel.orphan_well_near"):
        s += 5.0
        drivers.append("orphan well nearby — operator gone, interest often stranded")
    # FRAGMENTED OWNERSHIP. Several accounts carrying one tract's whole acreage
    # means undivided interests split among owners — inherited land never
    # partitioned, dense in the oil counties. It cuts both ways and the score
    # says which way: assembling the WHOLE tract now needs every holder to
    # agree, while acquiring a PIECE is easier than anywhere else, because each
    # interest is small enough that nobody is watching it.
    #
    # It is not severance. Fractional mineral interests and undivided surface
    # co-tenancy are indistinguishable in this data.
    co = rec.get("parcel.cotenant_accounts")
    ow = rec.get("parcel.cotenant_owners")
    if isinstance(co, int) and co > 1:
        s += 6.0 if (ow or 0) > 1 else 2.0
        drivers.append(f"{co} accounts share this tract"
                       + (f" under {ow} owners" if ow else "")
                       + " — undivided interests, easier to buy INTO than to assemble")
        pens.append("acreage shown is the WHOLE tract, not this account's share — "
                    "the fraction is in the deed")
        conf = attenuate(conf, 0.85)
    if (rec.get("parcel.wells_checked_m") and not on
            and rec.get("parcel.nearest_well_m") is None):
        # Nothing drilled anywhere near it. No visible operator, no visible
        # unit — which is the cleanest acquisition picture the free layers can
        # paint, and still says nothing about who owns the minerals.
        s += 8.0
        drivers.append("no well within reach — no visible operator or unit")
    return SubScore("availability", clamp(s), drivers, pens, conf)


def score_water(rec: dict) -> SubScore:
    """Water as an ASSET, which is the inversion from landscore.

    There, a groundwater district that will not issue a permit blocks a
    subdivision. Here, water is frac supply and produced-water disposal — both
    revenue — and a district is the regulator you negotiate with, not a wall.
    """
    aqs = rec.get("parcel.aquifers")
    gcd = rec.get("parcel.gcd")
    pgma = rec.get("parcel.in_pgma") or rec.get("parcel.pgma")   # overlay_bulk's flag, or designations_bulk's name
    # over_trinity_or_edwards is landscore's question — Travis's well floor —
    # and reads False over Ogallala, Pecos Valley, Carrizo and Gulf Coast,
    # which is most of the Permian, the Eagle Ford and the Haynesville. It is
    # a fallback for counties the named-aquifer pass has not reached, never
    # the primary signal, because a False from it is not an absence of water.
    narrow = rec.get("parcel.over_trinity_or_edwards")
    if aqs is None and gcd is None and narrow is None:
        return SubScore("water", None, penalties=["no jurisdiction pass run"],
                        confidence=0.5)
    drivers, pens = [], []
    s, conf = 50.0, 1.0
    if aqs:
        # Stacked aquifers are the same argument as stacked pay: two sources
        # is a supply option, not a bigger number for the same water.
        drivers.append(f"over {' + '.join(aqs)} — frac supply on site")
        s += 15.0 + min(8.0, 4.0 * (len(aqs) - 1))
    elif aqs == []:
        drivers.append("no major aquifer mapped here — supply must be trucked")
        s -= 10.0
    elif narrow:
        drivers.append("over the Trinity or Edwards — frac supply on site")
        s += 15.0
    else:
        conf = attenuate(conf, 0.75)         # only the narrow layer has looked
        pens.append("aquifer not named here — supply unknown, not absent")
    if gcd and gcd != "NONE":
        s -= 5.0
        # a two-district stamp, "A / B", is two regulators (2026-12-20)
        gs = [x.strip() for x in str(gcd).split(" / ") if x.strip()] or [str(gcd)]
        pens.append((gs[0] + " regulates" if len(gs) == 1 else ", ".join(gs[:-1]) + f" and {gs[-1]} regulate")
                    + " production — permit required")
    elif gcd == "NONE":
        s += 10.0
        drivers.append("outside every groundwater district — pumping unregulated")
    else:
        conf = attenuate(conf, 0.8)
        pens.append("groundwater district not checked")
    if pgma:
        s -= 15.0
        pens.append("PGMA — designated groundwater stress, sourcing contested")
    # An aquifer polygon says the formation is PRESENT, not that the water is
    # fresh, plentiful or permitted at rate. In the Permian much of it is
    # brackish — which suits frac and avoids competing for fresh supply, but
    # is not the same asset. Say so rather than let a name imply a yield.
    pens.append("aquifer extent only — no yield, quality or water-right claim")
    conf = attenuate(conf, 0.8)
    # The other half of the water business is where produced water GOES. A
    # Permian well makes several barrels of water per barrel of oil, and
    # trucking it far enough turns a good well marginal.
    dw = rec.get("parcel.disposal_well_m")
    if dw is not None:
        drivers.append(f"disposal well {metres(dw)} away")
        s += 12.0 / (1.0 + (dw / 4000.0))     # trucking cost is continuous too
        # DISTANCE IS NOT CAPACITY, and the layers cannot tell them apart: RRC
        # publishes OBJECTID, API and a location for disposal wells and nothing
        # about permitted volume or remaining headroom. A disposal well next
        # door that is full is worth nothing.
        pens.append("disposal distance only — no capacity or headroom published")
        conf = attenuate(conf, 0.85)
    elif rec.get("parcel.pipeline_checked_m"):
        # pipeline_checked_m is written unconditionally by rrc_infra_bulk, which
        # pulls pipelines and disposal wells in the same pass — so it marks that
        # the pass RAN here, disposal included. Its presence with no disposal
        # distance is therefore a measured absence rather than a gap.
        s -= 10.0
        pens.append("no disposal well within reach — produced water must be trucked")
    else:
        pens.append("disposal not pulled — supply side only")
        conf = attenuate(conf, 0.85)
    return SubScore("water", clamp(s), drivers, pens, conf)


def score_scale(rec: dict) -> SubScore:
    """How much land the interest covers. Quantity, kept apart from quality.

    A mineral buyer pays for NET MINERAL ACRES. Two parcels over the identical
    Wolfcamp section are not the same lead if one is 640 acres and the other is
    a five-acre town lot, and until this existed the engine scored them the
    same — which also meant that in a county where every parcel sits over the
    same rock, 221 of Midland's top 400 leads tied on one number and which ones
    reached the map was a coin flip reported as a rank.

    ITS OWN SUB-SCORE RATHER THAN A MULTIPLIER ON `resource`, because quality
    and quantity are different questions and a buyer trades between them: a
    small tract over stacked pay and a section over one thin bench are both
    real propositions, and folding size into the rock would hide which is
    which behind a single number.

    NOT NET MINERAL ACRES, which is what actually gets bought. That needs the
    fraction of the mineral estate this account holds, and the fraction is in
    the deed — so this is GROSS surface acreage and says so. Where the tract is
    shared across undivided interests the figure is the whole tract's, not this
    account's share, which is the same warning cotenancy_bulk attaches.
    """
    ac = rec.get("parcel.gross_acres")
    if not isinstance(ac, (int, float)) or ac <= 0:
        return SubScore("scale", None, penalties=["no acreage published"],
                        confidence=0.5)
    drivers, pens = [], []
    # A Texas section is 640 acres and is the unit the business is written in;
    # a quarter-section is a real position. Log-shaped because the step from 10
    # to 100 acres matters far more than 900 to 990.
    s = clamp(18.0 * math.log10(max(ac, 1.0)) + 14.0)
    if ac >= 640:
        drivers.append(f"{acres_phrase(ac)} — a section or more")
    elif ac >= 160:
        drivers.append(f"{acres_phrase(ac)} — a quarter-section or better")
    elif ac >= 20:
        drivers.append(f"{acres_phrase(ac)}")
    else:
        pens.append(f"{acres_phrase(ac)} — a small interest whatever is under it")
    pens.append("GROSS surface acres, not net mineral acres — the fraction of "
                "the estate this account holds is in the deed")
    conf = attenuate(1.0, 0.8)
    if (rec.get("parcel.cotenant_accounts") or 0) > 1:
        pens.append(f"shared across {rec['parcel.cotenant_accounts']} accounts — "
                    f"this is the WHOLE tract's acreage, not this account's")
        conf = attenuate(conf, 0.7)
    return SubScore("scale", s, drivers, pens, conf)


def score_takeaway(rec: dict) -> SubScore:
    """Can the product physically leave? Stranded gas is discounted gas.

    The Permian has repeatedly flared and paid NEGATIVE Waha prices when
    takeaway filled up, so distance to a gathering system is a real term in
    what minerals are worth — and the binding commodity is gas. Crude moves by
    truck at a price; gas essentially does not.

    PROXIMITY IS NOT ACCESS. A pipeline crossing a parcel is not a right to put
    molecules in it: capacity is contracted and gathering systems are dedicated
    to acreage. Short distance is necessary, never sufficient — the same
    asymmetry as road frontage and grid proximity.
    """
    checked = rec.get("parcel.pipeline_checked_m")
    any_m = rec.get("parcel.pipeline_m")
    gas_m = rec.get("parcel.gas_pipeline_m")
    if any_m is None and checked is None:
        return SubScore("takeaway", None, penalties=["no pipeline pass run"],
                        confidence=0.5)
    drivers, pens = [], []
    s, conf = 45.0, 1.0
    if gas_m is not None:
        com = rec.get("parcel.gas_pipeline_commodity") or "gas"
        drivers.append(f"{com.lower()} line {metres(gas_m)} away")
        # A gathering line next door and one 10 km away are different projects,
        # and so are one at 900 m and one at 1,100 m — the tie-in cost does not
        # jump at a round number.
        s += 30.0 / (1.0 + (gas_m / 2500.0))
    elif any_m is not None:
        com = (rec.get("parcel.pipeline_commodity") or "pipeline").lower()
        drivers.append(f"{com} line {metres(any_m)} away")
        s += 8.0
        pens.append("no GAS line within reach — gas would need a new gathering tie")
    else:
        # Searched and found nothing: a real finding about stranded acreage.
        assert checked is not None              # the guard above returned when both were missing
        s -= 20.0
        pens.append(f"no pipeline within {checked/1000:,.0f} km — takeaway would "
                    f"have to be built")
    d = rec.get("parcel.pipeline_diameter_in")
    if isinstance(d, (int, float)) and d > 0:
        # Diameter is a rough proxy for whether a line is a gathering stub or a
        # trunk with room in it. Rough, and stated as such.
        drivers.append(f"{d:g}\" nearest line")
        if d < 6:
            pens.append("small-diameter line — a gathering stub, not a trunk")
            conf = attenuate(conf, 0.9)
    pens.append("proximity only — capacity is contracted and not published here")
    conf = attenuate(conf, 0.7)
    return SubScore("takeaway", clamp(s), drivers, pens, conf)


def score_liability(rec: dict) -> SubScore:
    """What comes WITH it. Scored, never ignored: an orphan well is a plugging
    obligation and a P-5 operator that no longer exists."""
    # Nothing examined is not "nothing wrong". With no well pass and no
    # boundary this started at 75 and stayed there, which reads as a clean
    # parcel and ranked an unlooked-at tract alongside a checked one. A
    # liability score is only meaningful once something has actually looked.
    if (rec.get("parcel.wells_on_site") is None
            and rec.get("parcel.nearest_well_m") is None
            and rec.get("parcel.wells_checked_m") is None
            and rec.get("parcel.cleanup_checked_m") is None
            and not rec.get("parcel.orphan_well_near")):
        return SubScore("liability", None,
                        penalties=["nothing examined — no well or cleanup pass "
                                   "has run here"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 75.0, 1.0
    if rec.get("parcel.orphan_well_near"):
        s -= 30.0
        pens.append("ORPHAN well nearby — plugging liability, no solvent operator")
    on = rec.get("parcel.wells_on_site")
    if on and not rec.get("parcel.wells_live_on_site"):
        s -= 10.0
        pens.append(f"{on} inactive well(s) on the parcel — pad and road remain")
    # CONTAMINATION, which an orphan well is only one route to. OPEN and CLOSED
    # are different facts and must not collapse into "a cleanup site nearby":
    # an open case is a live obligation someone is still working, while a closed
    # one is neither clean ground nor never-contaminated — it is contamination
    # found, addressed and signed off, which counsel will want to see and which
    # is a far weaker signal.
    op = rec.get("parcel.cleanup_open_m")
    cl = rec.get("parcel.cleanup_closed_m")
    if op is not None:
        # Nearer is worse, smoothly: a plume does not stop at 300 m.
        s -= 15.0 + 10.0 / (1.0 + (op / 300.0))
        pens.append(f"OPEN {rec.get('parcel.cleanup_open_kind') or 'cleanup'} site "
                    f"{metres(op)} away — a live remediation obligation")
    if cl is not None:
        s -= 6.0
        pens.append(f"closed cleanup site {metres(cl)} away — remediated and signed "
                    f"off, but it happened here")
    if rec.get("parcel.cleanup_checked_m") and op is None and cl is None:
        # A register is not an assessment: nobody has REPORTED one. It adds
        # doubt when present and cannot clear a parcel when absent.
        drivers.append(f"no cleanup site listed within "
                       f"{metres(rec['parcel.cleanup_checked_m'])}")
        pens.append("a site register is not a site assessment — absence means "
                    "none reported, not clean ground")
        conf = attenuate(conf, 0.9)
    if on is None:
        conf = attenuate(conf, 0.7)
        pens.append("no boundary — cannot tell what is ON the parcel")
    if not pens:
        r = rec.get("parcel.wells_checked_m")
        drivers.append(f"no well within {metres(r)} — no visible surface liability"
                       if r else "no visible surface liability")
    return SubScore("liability", clamp(s), drivers, pens, conf)


# Takeaway takes its 0.10 proportionally from the three that dominate, rather
# than from water or liability, which were already the smallest voices.
# `scale` takes its 0.15 proportionally from the rest. A mineral buyer pays per
# acre, so size is not a tiebreaker bolted on the end — it is a first-class term.
WEIGHTS = {"resource": 0.26, "proven": 0.15, "availability": 0.19, "scale": 0.15,
           "water": 0.09, "takeaway": 0.08, "liability": 0.08}


def score(rec: dict) -> dict:
    """All five sub-scores, and a composite ONLY over the ones that resolved.

    A sub-score of None is dropped from the weighting rather than treated as
    zero, and its weight is redistributed — but the overall confidence carries
    the loss, so a parcel scored on two of five reads as uncertain rather than
    as average.
    """
    subs = {"resource": score_resource(rec), "proven": score_proven(rec),
            "availability": score_availability(rec), "scale": score_scale(rec),
            "water": score_water(rec), "takeaway": score_takeaway(rec),
            "liability": score_liability(rec)}
    live = {k: v for k, v in subs.items() if v.value is not None}
    if not live:
        return {"score": None, "band": None, "subscores": subs, "confidence": 0.0}
    wsum = sum(WEIGHTS[k] for k in live)
    val = sum((subs[k].value or 0.0) * WEIGHTS[k] for k in live) / wsum   # live: every value is set

    # TWO SEPARATE LOSSES, ADDED — not one chain of multiplications.
    #
    # This used to attenuate() the sub-score confidences together, and that is
    # the wrong operator for them. attenuate composes independent unknowns
    # INSIDE one claim, where they genuinely compound; its own docstring says
    # so. The composite is a weighted MEAN of five separate claims, and
    # averaging independent estimates reduces spread rather than multiplying
    # it. Chaining them meant every sub-score that resolved made the parcel
    # look LESS certain: measuring wells on a Reeves tract took it from two of
    # five sub-scores at 0.21 confidence to five of five at 0.15. Under a
    # lower-bound ranking that sorts the leads backwards, putting the parcels
    # nobody has examined above the ones we know most about.
    #
    # landscore already had this right and this is its shape: how much of the
    # picture is missing, plus how shaky the parts we do have are, weighted by
    # what each part is worth.
    missing_w = 1.0 - wsum                           # weight of what never resolved
    conf_pen = sum(WEIGHTS[k] * (1.0 - subs[k].confidence) for k in live)
    conf = max(0.0, min(1.0, 1.0 - missing_w - conf_pen))
    half = 100.0 * (0.5 * missing_w + 0.4 * conf_pen)
    return {"score": round(val, 1),
            "band": (round(clamp(val - half), 1), round(clamp(val + half), 1)),
            "subscores": subs, "confidence": round(conf, 3)}

"""Oil and gas under and around a parcel: what the RRC passes measured, read at
render time, and what none of it answers.

THE DEFECT THIS FIXES. Two bulk passes have been stamping twelve fields on
every parcel they reach — rrc_wells_bulk stamps eight, rrc_cleanup_bulk stamps
four — and NOT ONE of them reaches a site line or a popup row. They feed
energyscore's liability sub-score and the energy-lead export, and nowhere else.
So a person opening an ordinary parcel saw nothing about oil and gas: no well,
no orphan well, no cleanup site, on a tract where all three had been measured.
The one place a well surfaced outside the energy export was the value-lead
popup, and only within 400 m.

This is the read. It fetches nothing; every number here was already on the
record.

THE THREE RADII, declared rather than implied, because they are three different
questions and the pass deliberately chose a different distance for each:

    wells, any status            400 m   rrc_wells_bulk.NEAR_M
                                         beyond it a well is the neighbourhood's
    the nearest PRODUCING well 1,600 m   rrc_wells_bulk.POOL_M
                                         pooled-unit scale: Texas pools leases
                                         at about this width, so a live well
                                         this far out can still be holding the
                                         unit under this tract
    RRC cleanup sites          1,000 m   rrc_cleanup_bulk.NEAR_M
                                         the reach of soil and shallow
                                         groundwater, not a drilling unit

The suite asserts each against the pass's own constant, so the sentence a
reader sees cannot drift away from the search that produced it.

NEVER SEARCHED IS NOT SEARCHED-AND-EMPTY, and the difference is enormous here.
Measured on the held county files: Burnet has 49,242 of its 49,988 parcels
carrying parcel.wells_checked_m, and Llano has 0 of 37,564 — the wells pass has
never run there. Rendering both as a blank row would tell a reader that a Llano
tract has no wells near it, which is a claim nobody has made. An unsearched
parcel says so and names the pass that would answer it.

WHAT A WELL LOCATION IS NOT. It is not a minerals answer. Whether the mineral
estate under this tract was severed from the surface, and to whom, is a deed
records question that no RRC layer answers: Texas splits the two estates and
the split lives in the county clerk's books. A well point can say "there is a
producing well on it", which is real and worth knowing before a drive out, and
it can never say the minerals are intact. The same asymmetry runs through the
whole line: it adds doubt, it does not clear title.

ON THE PARCEL NEEDS A BOUNDARY. parcel.wells_on_site is a count of wells inside
the parcel polygon and is stamped only where a polygon is held. Absent, it means
no boundary was available — NOT zero wells. A centroid cannot answer "on this
parcel", and reading a missing count as a clean tract is the exact error the
field was shaped to avoid.

OPEN AND CLOSED CLEANUPS ARE DIFFERENT FACTS. An open case is a live remediation
obligation with someone still working it. A closed one is neither clean ground
nor never-contaminated: it is contamination that was found, addressed and signed
off, which counsel will want to see and which is a far weaker signal. They are
never collapsed into "a cleanup site nearby".
"""
from __future__ import annotations

# The radii the RRC passes actually searched, in metres. Asserted against
# rrc_wells_bulk and rrc_cleanup_bulk's own constants by the suite.
RADII = {
    "wells_m": 400.0,
    "live_well_m": 1600.0,
    "cleanup_m": 1000.0,
}

NOT_A_MINERALS_ANSWER = (
    "a well location is not a minerals answer: whether a private owner severed the mineral estate "
    "under this tract from the surface, and to whom, is a county deed-records question that no "
    "Railroad Commission layer answers"
)

NO_BOUNDARY = (
    "no parcel boundary is held here, so what is ON the tract cannot be told from what is near it "
    "— a missing on-parcel count is an unanswered question, not a count of zero"
)

NOT_AN_ASSESSMENT = (
    "a site register is not a site assessment: an absent listing means none was reported, not that "
    "the ground is clean"
)

NEVER_SEARCHED = (
    "no Railroad Commission well pass has run on this parcel (platform/bulk/rrc_wells_bulk.py), so "
    "this is unsearched rather than empty"
)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def searched(rec: dict) -> dict:
    """Which of the three searches ran on this parcel. Each is independent: the
    cleanup pass and the wells pass are separate runs and one can be absent."""
    return {
        "wells": _f(rec.get("parcel.wells_checked_m")) is not None,
        "live_well": _f(rec.get("parcel.live_well_checked_m")) is not None,
        "cleanup": _f(rec.get("parcel.cleanup_checked_m")) is not None,
    }


def wells(rec: dict) -> dict:
    """The well reads, each at the radius it was searched at."""
    ran = searched(rec)
    m = _f(rec.get("parcel.nearest_well_m"))
    live = _f(rec.get("parcel.nearest_live_well_m"))
    on = rec.get("parcel.wells_on_site")
    return {
        "searched": ran["wells"],
        "searched_m": _f(rec.get("parcel.wells_checked_m")) or RADII["wells_m"],
        "nearest_m": m,
        "status": (rec.get("parcel.nearest_well_status") or "").strip() or None,
        "live_searched": ran["live_well"],
        "live_searched_m": _f(rec.get("parcel.live_well_checked_m")) or RADII["live_well_m"],
        "nearest_live_m": live,
        # None is "no boundary", not zero. The two must never render the same.
        "on_site": on,
        "on_site_known": on is not None,
        "live_on_site": rec.get("parcel.wells_live_on_site"),
        "orphan_near": bool(rec.get("parcel.orphan_well_near")),
    }


def cleanup(rec: dict) -> dict:
    """RRC cleanup sites, open and closed kept apart."""
    ran = searched(rec)["cleanup"]
    return {
        "searched": ran,
        "searched_m": _f(rec.get("parcel.cleanup_checked_m")) or RADII["cleanup_m"],
        "open_m": _f(rec.get("parcel.cleanup_open_m")),
        "open_kind": (rec.get("parcel.cleanup_open_kind") or "").strip() or None,
        "closed_m": _f(rec.get("parcel.cleanup_closed_m")),
        "is_not": NOT_AN_ASSESSMENT,
    }


def clause(rec: dict) -> str:
    """The qualifications: what none of these measurements answers. Empty when
    nothing has searched, because the line then says so on its own."""
    ran = searched(rec)
    if not any(ran.values()):
        return ""
    bits = [NOT_A_MINERALS_ANSWER]
    if ran["wells"] and rec.get("parcel.wells_on_site") is None:
        bits.append(NO_BOUNDARY)
    if ran["cleanup"]:
        bits.append(NOT_AN_ASSESSMENT)
    return ". ".join(bits) + "."

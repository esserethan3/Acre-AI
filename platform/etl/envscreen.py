"""The environmental screen: what was searched, how far, what was found, and
what each registry is not.

Read at render time beside the environment site line. The environment pass
(platform/bulk/environment_bulk.py) already measures every distance this uses;
nothing new is fetched here. What was missing was honesty about the search.

THE DEFECT THIS FIXES. The line reported a petroleum storage tank only when it
was within 500 m:

    pst = _num(r.get("parcel.pst_m"))
    if pst is not None and pst <= 500:
        bits.append(f"petroleum storage tanks {pst:,.0f} m")

The pass searches tanks to 2 km and stores whatever it finds. Measured on the
held county files for Llano and Burnet: 34,421 parcels carry a tank distance and
26,736 of them — 77.7% — sat beyond 500 m and were never rendered at all. A
reader saw nothing and could not tell whether the search had found nothing or
found something past a threshold nobody had declared. Distances ran from 2 m to
2,000 m with a median of 946 m, so most of what was dropped was inside the
half-mile band a Phase I database search actually uses.

Every finding is now reported at the distance it was found, and an absence is
reported as an absence within a NAMED radius.

THE RADII, declared rather than implied. The pass does not use one radius:

    listed remediation / waste / contamination sites   10,000 m
    petroleum storage tanks                             2,000 m
    permitted wastewater outfalls                      10,000 m
    enforcement records                                 5,000 m
    the "within 1 km" counts                            1,000 m

parcel.env_checked_m carries 10,000 and is the LISTED-SITE radius only. Reading
it as the radius everything was searched at would overstate the tank search by
five times. The suite asserts these numbers against environment_bulk's own
constants, so the two cannot drift apart.

WHAT A REGISTRY IS NOT. Presence in a registry is not contamination and absence
is not a clean site. Two entries need more than that:

  A PETROLEUM STORAGE TANK RECORD IS A REGISTRATION, NOT A RELEASE. All 19,405
  tank records in the held layer carry STATUS "ACTIVE" and nothing else — this
  is TCEQ's register of active tanks. The leaking-tank record (LPST) is a
  different TCEQ dataset. Until 2026-11-07 it was not held; it now is
  (build_lpst.py, lpst.py), placed where a release's regulated-entity number
  matches a held site, and the leaking_tanks line reads it. So the tank on this
  line says a tank is registered there, and that line says where a release was
  reported.

  4,383 OF THE 19,405 TANK FACILITIES HAVE NO POSITION. TCEQ's layer puts them
  at 0, 0, and its own LAT_D and LONG_D are 0 there too (read 2026-11-07). No
  distance can find them, so the nearest tank here is the nearest of the 15,022
  the layer places, and an absence within 2 km is an absence among those. The
  line says so (TANK_LAYER), and the suite counts the held layer against it.

  POSITIONS MAY BE ADDRESSES. The layer carries a horizontal-accuracy field,
  ACC_M, and it is empty on every one of the 19,405 tank records. A tank's point
  may be a geocoded address rather than a surveyed location.

GEOTECHNICAL EVIDENCE IS NOT HELD, and the soil ratings are not a substitute:
SSURGO is a soil survey interpreted at map-unit scale, and a foundation design
needs borings on the tract. The field stays None and names what carries it.
"""
from __future__ import annotations

# The radii the environment pass actually searched, in metres. Asserted against
# environment_bulk's own constants by the suite.
RADII = {
    "listed_sites_m": 10000.0,
    "petroleum_tanks_m": 2000.0,
    "outfalls_m": 10000.0,
    "enforcement_m": 5000.0,
    "count_within_m": 1000.0,
}

# The held tank layer, counted: its facilities, and those TCEQ gives no position (0, 0).
TANK_LAYER = {"facilities": 19405, "without_a_position": 4383}
TANK_LAYER_NOTE = (f"TCEQ's tank layer gives no position for {TANK_LAYER['without_a_position']:,} of its "
                   f"{TANK_LAYER['facilities']:,} registered facilities, which no distance here can find")

REGISTRY_IS_NOT = {
    "pst": "an ACTIVE REGISTERED tank, not a release — whether a release was reported is TCEQ's separate "
           "leaking petroleum storage tank (LPST) list, which the leaking tanks line reads",
    "superfund": "a listed site, not a measurement on this parcel",
    "brownfield": "a site enrolled for assessment, not a finding about this parcel",
    "ihw": "a permitted industrial or hazardous waste facility, not a release",
    "msw": "a permitted solid waste facility, not a release",
    "landfill": "a mapped landfill, not a boundary survey of one",
    "drycleaner": "a site in the dry-cleaner remediation programme, not a measurement here",
    "gw_contam": "an open case in an agency file, not a measurement under this parcel",
}

POSITION_CAVEAT = (
    "several of these layers locate a facility at its address or a map digitisation; the tank layer "
    "carries no horizontal accuracy on any of its 19,405 records, so a point may be a geocoded "
    "address rather than a surveyed position"
)

NOT_A_PHASE_I = (
    "a registry distance is not a Phase I Environmental Site Assessment: presence in a registry is "
    "not contamination, absence is not a clean site, and no record here has been checked against "
    "the site itself"
)

GEOTECHNICAL = (
    "no geotechnical evidence is held for any parcel. Bearing capacity, expansive-soil behaviour at "
    "depth, groundwater at foundation level and fill history come from borings on the tract — a "
    "geotechnical investigation with boring logs. The SSURGO ratings this platform carries are a "
    "soil survey interpreted at map-unit scale and are not a substitute for one"
)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def tanks(rec: dict) -> dict:
    """The tank finding, at whatever distance it was found, or a measured absence."""
    m = _f(rec.get("parcel.pst_m"))
    r = RADII["petroleum_tanks_m"]
    if m is None:
        return {"found": False, "m": None, "searched_m": r,
                "what": f"no registered petroleum storage tank within {r / 1000:g} km",
                "is_not": REGISTRY_IS_NOT["pst"], "layer": TANK_LAYER_NOTE}
    return {"found": True, "m": m, "searched_m": r,
            "what": (f"nearest registered petroleum storage tank {m:,.0f} m"
                     if m < 1000 else f"nearest registered petroleum storage tank {m / 1000:,.1f} km"),
            "is_not": REGISTRY_IS_NOT["pst"], "layer": TANK_LAYER_NOTE}


def listed(rec: dict) -> dict:
    """The nearest listed remediation, waste or contamination site, or a measured
    absence within the radius the pass actually used."""
    m = _f(rec.get("parcel.env_site_m"))
    checked = _f(rec.get("parcel.env_checked_m")) or RADII["listed_sites_m"]
    kind = rec.get("parcel.env_site_kind") or ""
    return {
        "found": m is not None,
        "m": m,
        "searched_m": checked,
        "kind": kind or None,
        "is_not": REGISTRY_IS_NOT.get(kind, "a listing, not a measurement on this parcel"),
        "within_1km": rec.get("parcel.env_sites_1km"),
        "count_radius_m": RADII["count_within_m"],
    }


def geotechnical(_rec: dict | None = None) -> dict:
    """Always None. The field exists so the absence is visible and sourced."""
    return {"held": None, "why": GEOTECHNICAL}


def radii_sentence() -> str:
    """The radii, spelled out. parcel.env_checked_m is only one of them."""
    return ("searched to: listed remediation, waste and contamination sites "
            f"{RADII['listed_sites_m'] / 1000:g} km, petroleum storage tanks "
            f"{RADII['petroleum_tanks_m'] / 1000:g} km, permitted outfalls "
            f"{RADII['outfalls_m'] / 1000:g} km, enforcement records "
            f"{RADII['enforcement_m'] / 1000:g} km, and the within-count "
            f"{RADII['count_within_m'] / 1000:g} km — parcel.env_checked_m carries the listed-site "
            "radius only and is not the radius the tanks were searched at")


def clause(rec: dict) -> str:
    """What the environment line cannot say by reporting distances: how far each
    search ran, how well the found things are located, and what is not held.

    It deliberately repeats nothing the line already prints. The findings and
    the measured absences are the line's; the radii and the limits are this.
    """
    if rec.get("parcel.env_checked_m") is None and rec.get("parcel.pst_m") is None:
        return ""
    return f"{radii_sentence()}. {POSITION_CAVEAT}. {NOT_A_PHASE_I}. {GEOTECHNICAL}."

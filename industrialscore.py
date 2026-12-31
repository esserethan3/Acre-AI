#!/usr/bin/env python3
"""
industrialscore — what a parcel is worth as an INDUSTRIAL SITE. A fourth engine.

landscore asks "can I subdivide this and sell lots". energyscore asks "what is
under it". solarscore asks "can I land an array on the grid here". This asks
the question a site selector asks: can a truck get in, can a plant get power
and water, is the pad buildable, and is anyone else moving to the area.

THE SAME INPUTS, A THIRD READING. A 345 kV line is an interconnection point to
the solar engine and a large-load feed to this one; a water CCN halves a lot
floor in landscore and is a service obligation here; a floodplain fraction that
nets lots out of a subdivision nets pad out of a site. Six intake passes put
these on every parcel (highway, CCN, city/ETJ, SSURGO, TxDOT projects, growth)
and this engine is the first consumer that needs all of them at once.

SIX SUB-SCORES:

    freight     distance to a state highway, its class, and to an interstate
    power       transmission voltage and distance, substation distance
    utilities   water and sewer CCN service areas, gas pipeline distance
    buildable   floodplain share, slope, soil drainage and restrictive depth
    momentum    county growth, tract jobs, a funded TxDOT project, city/ETJ
    cost        assessed land basis per acre

WHAT DOMINATES. A site the trucks cannot reach is not a site, and the highway
pass is the one input measured on every parcel in the state, so `freight` is
the required sub-score: with no highway pass the composite is None rather than
a ranking on acreage. Power is measured only where grid_bulk has run (the 109
play counties); elsewhere it is missing weight, which widens the band and lowers
confidence — the honest shape of "unmeasured", not a zero.

THE CARD. `card()` renders the site-selector view — suitability, water, power,
highway access, flood risk, an acquisition figure and an ENTITLED-VALUE figure.
The acquisition figure is the appraisal roll's land value and says so; it is
not an asking price. The entitled-value figure is an ASSUMPTION TABLE
(ENTITLED_PER_ACRE × a location multiplier) and every rendering of it carries
the word ASSUMED, because no free layer carries industrial comps and the number
exists to be replaced by them, not quoted.

WHAT IS NOT HERE, and must not be inferred from a high score:

  * A rail SPUR. facilities_bulk measures the distance to the nearest active
    line and names the railroad; a switch, a siding agreement and the Class
    I's industrial-development office decide whether a car ever arrives.
  * Hosting capacity, spare bay, queue position — the ERCOT questions.
  * Whether the CCN holder has a main at the fence or capacity for a plant.
    A CCN is an obligation to serve, not a pipe.
  * Zoning outside the cities whose layer build_zoning has read. Unincorporated
    Texas has none; inside a city it applies, and where the city publishes a
    district layer zoning_bulk stamps the code and momentum reads it.
  * Title, easements, environmental condition, and whether the owner will talk.
"""

from __future__ import annotations

import os
import sys

from landscore import SubScore, clamp, attenuate, acres_phrase, figure, holders, holders_said, metres, num, volts
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "platform", "etl"))
import elecprovider                                                # noqa: E402

MIN_ACRES = 10.0            # below this it is a lot, not a site
SITE_AC = 25.0              # single-user plant, mid-box
CAMPUS_AC = 100.0           # a park, or one large-load campus

# Transmission a plant can take a large load from. Below this it is a
# distribution feeder — fine for flex space, not for a data hall or a mill.
TRANSMISSION_KV = 100.0

# EXPERT PRIORS, not fitted: $/acre of ENTITLED, served industrial ground by
# size class. Smaller tracts trade higher per acre. These exist so the card can
# show the shape of the upside; the moment comparable transactions are loaded
# they should be replaced, and until then every figure derived from them says
# ASSUMED.
ENTITLED_PER_ACRE = {"CAMPUS": 60_000.0, "SITE": 75_000.0, "FLEX": 90_000.0}

MI = 1609.344


# The card's metres, the readiness engine's acreage and the map's bare figure
# are one ladder now, in landscore, because every engine already imports it and
# each private copy is how the same "0 m" reached five surfaces. These names
# stay so the eleven call sites below and readiness's import do not move.
_m = metres


def site_class(ac: float) -> str:
    if ac >= CAMPUS_AC:
        return "CAMPUS"
    if ac >= SITE_AC:
        return "SITE"
    return "FLEX"


CLASS_NOTE = {
    "CAMPUS": "100+ acres — a logistics park, a manufacturing campus, or one "
              "large-load user on a single tract",
    "SITE": "25–100 acres — a single-user plant, a mid-box distribution "
            "building, or the anchor of a small park",
    "FLEX": "10–25 acres — flex, light industrial, contractor and outdoor "
            "storage yards",
}


def dem_res_m(rec: dict) -> int:
    """The pixel size the slope pass read the DEM at: 30 statewide, 10 where the
    priority counties were re-read (parcel.dem_res_m); 30 when unstamped."""
    v = _num(rec.get("parcel.dem_res_m"))
    return int(round(v)) if v else 30


_num = num


def _named(v) -> bool:
    """A CCN field that names a utility. None = unchecked; 'NONE' = checked, absent."""
    return bool(v) and str(v).upper() != "NONE"


def _ccns(v, kind: str) -> str:
    """Whose certificate covers the tract, or whose, where two areas overlap there (2026-12-25)."""
    two = len(holders(v)) > 1
    return f"the {holders_said(v)} {kind} CCNs, whose areas overlap here" if two else f"{holders_said(v)} {kind} CCN"


def wetland_row(rec: dict) -> str:
    """The nearest mapped wetland (wetlands_bulk), for the card."""
    m = _num(rec.get("parcel.wetland_m"))
    checked = _num(rec.get("parcel.wetland_checked_m"))
    if m is None and checked is None:
        return "unmeasured — wetlands pass not run here"
    if m is None:
        assert checked is not None              # the guard above returned when both were missing
        return f"no mapped vegetated wetland within {checked / 1000:,.0f} km — NWI, not a delineation"
    t = rec.get("parcel.wetland_type") or "wetland"
    return (f"centroid in a mapped {t} — Section 404 before a pad; NWI, not a delineation" if m <= 0
            else f"mapped {t} {_m(m)} off — NWI, not a delineation")


def road_access(rec: dict) -> str:
    """The nearest mapped public road (roads_bulk): a centroid distance the
    card refuses to call frontage or legal access."""
    m = _num(rec.get("parcel.nearest_road_m"))
    checked = _num(rec.get("parcel.road_checked_m"))
    if m is None and checked is None:
        return "unmeasured — roads pass not run here"
    if m is None:
        assert checked is not None              # the guard above returned when both were missing
        return f"no mapped public road within {checked / 1000:,.0f} km — very probably landlocked"
    name = rec.get("parcel.nearest_road") or "mapped road"
    dist = _m(m) if m < 1000 else f"{m / MI:,.1f} mi"
    return f"{name} {dist} — centroid to centreline, not frontage; legal access unverified"


def score_freight(rec: dict) -> SubScore:
    """Distance to a state highway and to an interstate, from highway_bulk.

    Centreline distance, not interchange distance — a parcel beside a limited-
    access freeway with the nearest ramp 6 km away scores as if it were on it.
    Said in the penalties on every parcel rather than once in a docstring.
    """
    hwy = _num(rec.get("parcel.highway_m"))
    ih = _num(rec.get("parcel.interstate_m"))
    if hwy is None and ih is None:
        return SubScore("freight", None,
                        penalties=["no highway pass run — truck access decides "
                                   "this and is unmeasured"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 20.0, 1.0
    name = rec.get("parcel.highway_name") or rec.get("parcel.highway_class") or "state highway"
    cls = rec.get("parcel.highway_class") or (name.split()[0] if name and name[:2].isalpha() else "")
    if hwy is not None:
        s += 45.0 / (1.0 + hwy / 1500.0)
        if hwy <= 1500:
            drivers.append(f"{name} {_m(hwy)} away")
        elif hwy <= 8000:
            drivers.append(f"{name} {hwy / MI:,.1f} mi away")
        else:
            pens.append(f"nearest state highway ({name}) is {hwy / MI:,.1f} mi "
                        f"— a county road is not a truck route")
        if cls in ("IH", "US"):
            s += 5.0
    # The nearest freeway exit (highway_bulk, from OpenStreetMap's junction
    # nodes) is the distance a truck drives; where it is measured it replaces
    # the interstate centreline term and the caveat that went with it.
    ix = _num(rec.get("parcel.interchange_m"))
    if ix is not None:
        s += 30.0 / (1.0 + ix / 5000.0)
        label = rec.get("parcel.interchange") or "freeway exit"
        (drivers if ix <= 8000 else pens).append(f"{label} {ix / MI:,.1f} mi — the ramp, not the centreline")
    elif ih is not None:
        s += 30.0 / (1.0 + ih / 5000.0)
        if ih <= 5000:
            drivers.append(f"interstate {ih / MI:,.1f} mi away")
        elif ih <= 25000:
            drivers.append(f"interstate {ih / MI:,.0f} mi away")
        else:
            pens.append(f"interstate {ih / MI:,.0f} mi away — regional, not "
                        f"interstate, logistics")
    else:
        pens.append("no interstate within 25 mi")
    # Where freight changes mode (services_bulk, NHS intermodal connectors): an
    # intermodal rail terminal within 15 miles is a drayage, not a line haul;
    # a port terminal within 30 is the export market at the door.
    im = _num(rec.get("parcel.intermodal_m"))
    if im is not None and im <= 40 * MI:
        s += 8.0 if im <= 15 * MI else 4.0
        drivers.append(f"intermodal terminal {rec.get('parcel.intermodal') or 'unnamed'} {im / MI:,.0f} mi straight-line — drayage range")
    pm = _num(rec.get("parcel.port_m"))
    if pm is not None and pm <= 30 * MI:
        s += 4.0
        drivers.append(f"port terminal {rec.get('parcel.port') or 'unnamed'} {pm / MI:,.0f} mi")
    # The nearest mapped public road of any class, from roads_bulk. A centroid
    # more than 800 m from any road is not a truck site until an easement is
    # proved — said as a penalty, never as a frontage claim.
    road = _num(rec.get("parcel.nearest_road_m"))
    if _num(rec.get("parcel.road_checked_m")) is not None and (road is None or road > 800):
        s -= 8.0
        pens.append((f"nearest mapped public road ({rec.get('parcel.nearest_road') or 'unnamed'}) is "
                     f"{road / MI:,.1f} mi off" if road is not None else "no mapped public road within 5 km")
                    + " — an access easement to prove before anything else")
    # Rail, from facilities_bulk. The pass always writes parcel.in_military,
    # so its presence says the pass ran and an absent rail_m means "no active
    # line within 25 mi" rather than "nobody looked".
    rail = _num(rec.get("parcel.rail_m"))
    if rail is not None:
        who = rec.get("parcel.rail_owner") or "railroad"
        cls = rec.get("parcel.rail_class") or "rail"
        if rail <= 1000:
            s += 15.0
            drivers.append(f"{who} {cls} {_m(rail)} away — a spur is a switch "
                           f"agreement, not a distance")
        elif rail <= 5000:
            s += 6.0
            drivers.append(f"{who} {cls} {rail / MI:,.1f} mi away")
        else:
            drivers.append(f"nearest active rail {rail / MI:,.0f} mi away")
    elif rec.get("parcel.in_military") is not None:
        pens.append("no active rail line within 25 mi")
    else:
        pens.append("rail unmeasured — facilities pass not run here")
        conf = attenuate(conf, 0.9)
    pens.append("centreline distance, not interchange distance")
    conf = attenuate(conf, 0.8)
    return SubScore("freight", clamp(s), drivers, pens, conf)


def score_power(rec: dict) -> SubScore:
    """Transmission voltage and distance, substation distance, from grid_bulk.

    Same fields solarscore reads, opposite purpose: an array wants to PUT power
    on the line, a plant wants to take it off. The physics of proximity is the
    same and the queue question is the same, so the caveat rides along.
    """
    any_m = _num(rec.get("parcel.grid_line_m"))
    hv_m = _num(rec.get("parcel.grid_hv_m"))
    hv_kv = volts(rec.get("parcel.grid_hv_kv"))
    sub_m = _num(rec.get("parcel.substation_m"))
    if any_m is None and hv_m is None and sub_m is None:
        return SubScore("power", None,
                        penalties=["no grid pass here — grid_bulk has run on the "
                                   "109 play counties only"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 25.0, 1.0
    if hv_m is not None and (hv_kv or 0) >= TRANSMISSION_KV:
        s += 40.0 / (1.0 + hv_m / 2000.0)
        drivers.append(f"{hv_kv:,.0f} kV transmission {_m(hv_m)} away"
                       if hv_kv else f"transmission line {_m(hv_m)} away")
        if hv_kv and hv_kv >= 345:
            s += 5.0
            drivers.append("EHV — a large-load campus without a line rebuild")
    elif any_m is not None:
        kv = volts(rec.get("parcel.grid_line_kv"))
        s += 8.0 / (1.0 + any_m / 1000.0)
        pens.append((f"nearest line is {kv:,.0f} kV" if kv else
                     "nearest line voltage unknown")
                    + " — a distribution feeder serves flex space, not a large load")
    if sub_m is not None:
        s += 20.0 / (1.0 + sub_m / 4000.0)
        drivers.append(f"substation {sub_m / 1000:,.1f} km away")
    else:
        conf = attenuate(conf, 0.8)
        pens.append("no substation within reach")
    pens.append("proximity only — hosting capacity and spare bay are utility "
                "questions no layer here answers")
    conf = attenuate(conf, 0.6)
    # Who may serve the meter (elecprovider.who). Not scored: a co-op's rate can
    # beat a competitive area's and the reverse, and nothing free says which.
    # Said, because the interconnection request goes to this name.
    w = elecprovider.who(rec)
    if w.names:
        names = w.likely or w.names
        shop, kind = [n for n in names if elecprovider.shopped(n)], elecprovider.kind(names[0])
        drivers.append(f"{'probably ' if w.likely and not w.holder else ''}served by {elecprovider.said(names)}" + (
            " — competitive area: the wires company delivers, retail supply is shopped" if len(shop) == len(names)
            else (f" — retail supply is shopped where it is {elecprovider.said(shop)}, else one supplier, "
                  "its own rates") if shop
            else f" ({kind}) — one supplier, its own rates" if kind and len(names) == 1
            else " — one supplier, its own rates" if len(names) > 1 else ""))
    return SubScore("power", clamp(s), drivers, pens, conf)


def score_utilities(rec: dict) -> SubScore:
    """Water and sewer CCN service areas, and gas pipeline distance.

    A CCN is the PUC's grant of an exclusive service area and, with it, an
    obligation to serve (Water Code 13.250). It is not a main at the fence and
    it is not capacity for a plant — both are a letter to the utility away.
    """
    water = rec.get("parcel.water_ccn")
    sewer = rec.get("parcel.sewer_ccn")
    gas = _num(rec.get("parcel.gas_pipeline_m"))
    if water is None and sewer is None and gas is None:
        return SubScore("utilities", None,
                        penalties=["no CCN pass run — water and sewer service "
                                   "areas unmeasured"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 15.0, 1.0
    if _named(water):
        s += 35.0
        drivers.append(f"inside {_ccns(water, 'water')} — certificated to serve, "
                       f"capacity unverified")
    elif water is not None:
        pens.append("no certificated water provider — a well, or an extension "
                    "agreement with the nearest CCN holder")
    else:
        conf = attenuate(conf, 0.7)
    if _named(sewer):
        s += 30.0
        drivers.append(f"inside {_ccns(sewer, 'sewer')}")
    elif sewer is not None:
        s -= 5.0
        pens.append("no certificated sewer — on-site treatment, or an extension")
    else:
        conf = attenuate(conf, 0.7)
    if gas is not None:
        if gas <= 2000:
            s += 15.0
            drivers.append(f"gas pipeline {_m(gas)} away — process gas is a tap, not a build")
        elif gas <= 10000:
            s += 5.0
            drivers.append(f"gas pipeline {gas / 1000:,.1f} km away")
    else:
        conf = attenuate(conf, 0.9)
    pens.append("a CCN is an obligation to serve, not a main at the fence")
    conf = attenuate(conf, 0.7)
    return SubScore("utilities", clamp(s), drivers, pens, conf)


# lithology_class -> (score adjustment, what it means for a pad, is it a penalty)
LITHOLOGY_EFFECT = {
    "limestone": (-3.0, "limestone at the surface — sound bearing, rock excavation for utilities and footings", False),
    "shale or clay": (-8.0, "shale or clay at the surface — expansive soils; moisture-conditioned pad and stiffened slabs", True),
    "alluvium": (-5.0, "young alluvium — variable bearing; borings before design", True),
    "sand and gravel": (4.0, "sand and gravel — drains, bears, cheap to excavate", False),
    "sandstone": (2.0, "sandstone — sound bearing", False),
    "igneous or metamorphic rock": (-6.0, "hard rock at the surface — blasting for utilities", True),
    "evaporite": (-10.0, "gypsum or salt beds — dissolution and sinkhole risk", True),
    "water": (-10.0, "centroid mapped as water", True),
}


def score_buildable(rec: dict) -> SubScore:
    """Floodplain share, slope, and what SSURGO says the ground does with water."""
    sfha = _num(rec.get("parcel.sfha_fraction"))
    slope = _num(rec.get("parcel.avg_slope_pct"))
    hyd = rec.get("parcel.hydrologic_group")
    depth = _num(rec.get("parcel.restrictive_depth_cm"))
    # SSURGO's representative slope for the map unit is a proxy where 3DEP
    # has not sampled the parcel: statewide, free, and the resolution of a
    # soil survey polygon rather than the tract. Used at lower confidence.
    soil_slope = _num(rec.get("parcel.soil_slope_pct"))
    # slope_bulk: the 3DEP 30 m DEM's mean slope over a parcel-sized window at
    # the centroid — statewide, the ground itself rather than a soil polygon,
    # but a smoothed surface around a point rather than a survey of the tract.
    dem_slope = _num(rec.get("parcel.dem_slope_pct"))
    lith = rec.get("parcel.lithology_class")
    if (sfha is None and slope is None and hyd is None and depth is None and soil_slope is None
            and dem_slope is None and lith is None):
        return SubScore("buildable", None,
                        penalties=["no terrain, flood, soil or geology pass here"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 55.0, 1.0
    proxy = ""
    if slope is None and dem_slope is not None:
        slope, proxy = dem_slope, f" (3DEP {dem_res_m(rec)} m at the centroid, not a survey)"
        conf = attenuate(conf, 0.95)
    elif slope is None and soil_slope is not None:
        slope, proxy = soil_slope, " (SSURGO map-unit slope, not a survey)"
        conf = attenuate(conf, 0.85)
    if sfha is not None:
        if sfha <= 0.02:
            s += 15.0
            drivers.append("outside the FEMA floodplain")
        else:
            s -= 60.0 * min(sfha, 1.0)
            (pens if sfha > 0.25 else drivers).append(
                f"{sfha * 100:.0f}% in FEMA floodplain"
                + (" — fill, a LOMR and detention before a pad" if sfha > 0.25 else ""))
    else:
        conf = attenuate(conf, 0.75)
        pens.append("flood share unmeasured — FEMA pass not run here")
    # The floodway and the 0.2% zone (floodzones_bulk). A floodway share is
    # ground that cannot be filled or built on at all; the SFHA share above
    # already paid for the flooding, this pays for the ban. The 0.2% zone is
    # outside the SFHA: insurance and freeboard, a small move.
    fw = _num(rec.get("parcel.floodway_fraction"))
    if fw and fw > 0.02:
        s -= 45.0 if fw > 0.5 else 25.0
        pens.append(f"regulatory floodway on {fw * 100:.0f}% — no fill, no structure there")
    f5 = _num(rec.get("parcel.flood_500yr_fraction"))
    if f5 and f5 > 0.25:
        s -= 5.0
        pens.append(f"0.2% annual chance zone on {f5 * 100:.0f}% — lender insurance and freeboard")
    # A mapped wetland (wetlands_bulk, USFWS NWI). A centroid inside one is a
    # Section 404 permit and mitigation before a pad; one within 100 m is a
    # buffer the site plan must draw. An inventory, not a delineation — said.
    wm = _num(rec.get("parcel.wetland_m"))
    if wm is not None:
        if wm <= 0:
            s -= 15.0
            pens.append(f"centroid in a mapped {rec.get('parcel.wetland_type') or 'wetland'} — a Section 404 "
                        f"permit and mitigation before a pad (NWI, not a delineation)")
        elif wm <= 100:
            s -= 5.0
            pens.append(f"mapped wetland {_m(wm)} off — a buffer the site plan must draw")
    # The foundation (soil_bulk, SSURGO's dwellings interpretation): a slab on
    # Blackland clay is a post-tension slab or piers, and the survey says so.
    dw = str(rec.get("parcel.dwelling_suitability") or "").lower()
    lim = rec.get("parcel.dwelling_limitation")
    if dw.startswith("very limited"):
        s -= 8.0
        pens.append(f"SSURGO rates dwellings on this soil very limited" + (f" — {str(lim).lower()}" if lim else "")
                    + ": a foundation designed to the soil, not a standard slab")
    elif dw.startswith("somewhat limited"):
        s -= 3.0
        pens.append(f"SSURGO rates dwellings on this soil somewhat limited" + (f" — {str(lim).lower()}" if lim else ""))
    # What is on the land (landcover_bulk, NLCD 2021): a built site is not raw
    # land, and a wooded one is cleared before it is graded.
    dev = _num(rec.get("parcel.developed_pct"))
    trees = _num(rec.get("parcel.tree_pct"))
    # buildings_bulk (Overture footprints) reads the same thing at the scale of
    # a roof rather than a 30 m pixel, so it speaks first and NLCD's developed
    # share is not counted twice on a tract the footprints already call built.
    bfp = _num(rec.get("parcel.bldg_footprint_m2"))
    if bfp is not None and bfp >= 1000.0:
        s -= 10.0
        pens.append(f"{bfp * 10.7639:,.0f} sq ft of mapped building footprint in a parcel-sized circle — a built site, not raw land (Overture; the aerial settles it)")
    elif dev is not None and dev >= 50:
        s -= 10.0
        pens.append(f"{dev:.0f}% developed cover — an occupied or built site, not raw land (NLCD 2021)")
    if trees is not None and trees >= 70:
        s -= 5.0
        pens.append(f"{trees:.0f}% tree cover — clearing before a pad (NLCD 2021)")
    if slope is not None:
        if slope <= 2:
            s += 25.0
            drivers.append(f"{slope:.1f}% slope — pad-ready grade{proxy}")
        elif slope <= 5:
            s += 12.0
            drivers.append(f"{slope:.1f}% slope — workable{proxy}")
        elif slope <= 8:
            drivers.append(f"{slope:.1f}% slope — terracing{proxy}")
        else:
            s -= 25.0
            pens.append(f"{slope:.1f}% slope — earthwork dominates the pad budget{proxy}")
    else:
        conf = attenuate(conf, 0.8)
    if hyd:
        h = str(hyd).upper()
        if h.startswith("D"):
            s -= 8.0
            pens.append(f"hydrologic group {h} — slow-draining clay; detention "
                        f"and pad prep cost more")
        elif h[:1] in ("A", "B"):
            s += 5.0
            drivers.append(f"hydrologic group {h} — well-drained")
        else:
            drivers.append(f"hydrologic group {h}")
    if depth is not None and depth < 50:
        s -= 8.0
        pens.append(f"restrictive layer at {depth:,.0f} cm — shallow rock or hardpan")
    # The Geologic Atlas (geology_bulk): what a pad and a utility trench will
    # meet. A 1:250,000 map, so it moves the score by single digits and costs
    # confidence; it is a formation, not a boring log.
    if lith is not None:
        adj, note, bad = LITHOLOGY_EFFECT.get(lith, (0.0, f"{lith} at the surface", False))
        s += adj
        (pens if bad else drivers).append(note + " (Geologic Atlas, 1:250,000)")
        conf = attenuate(conf, 0.9)
    coll = rec.get("parcel.collapse_structure")
    if coll:
        s -= 12.0
        pens.append(f"mapped {str(coll).lower()} — geotechnical investigation before any pad")
    fault_m = _num(rec.get("parcel.fault_m"))
    if fault_m is not None and fault_m <= 300:
        drivers.append(f"mapped fault {_m(fault_m)} — aseismic in Texas; a grading and "
                       f"groundwater fact, not a shaking hazard")
    # TCEQ registries, from environment_bulk. A listed site next door is a
    # Phase I before a pad, not a verdict; absence is not a clean site.
    env_m = _num(rec.get("parcel.env_site_m"))
    if env_m is not None and env_m <= 500:
        s -= 15.0
        pens.append(f"listed {rec.get('parcel.env_site_kind') or 'TCEQ'} site {_m(env_m)} away "
                    f"— Phase I before a pad")
    elif env_m is not None and rec.get("parcel.env_site_kind") == "superfund" and env_m <= 2000:
        s -= 5.0
        pens.append(f"Superfund site {env_m / 1000:,.1f} km away")
    elif rec.get("parcel.env_checked_m") is None:
        conf = attenuate(conf, 0.9)
    conf = attenuate(conf, 0.85)
    return SubScore("buildable", clamp(s), drivers, pens, conf)


def score_momentum(rec: dict) -> SubScore:
    """Is anyone else coming: county growth, tract jobs, a funded TxDOT project,
    and whether the parcel sits in a city or its ETJ."""
    growth = _num(rec.get("parcel.growth_score"))
    proj_m = _num(rec.get("parcel.txdot_project_m"))
    city = rec.get("parcel.in_city")
    if growth is None and proj_m is None and city is None:
        return SubScore("momentum", None,
                        penalties=["no growth, project or city pass here"],
                        confidence=0.4)
    drivers, pens = [], []
    s, conf = 5.0, 1.0
    if growth is not None:
        s += 0.6 * growth
        g5 = _num(rec.get("parcel.county_growth_5yr_pct"))
        jobs = _num(rec.get("parcel.tract_jobs_per_sqmi"))
        bits = []
        if g5 is not None:
            bits.append(f"county {g5:+.1f}% 2020–24")
        if jobs is not None:
            bits.append(f"{jobs:,.0f} jobs/sq mi in the tract")
        (drivers if growth >= 40 else pens).append(
            f"growth {growth:.0f}/100" + (" — " + ", ".join(bits) if bits else ""))
    else:
        conf = attenuate(conf, 0.75)
    if proj_m is not None:
        label = rec.get("parcel.txdot_project") or "a TxDOT project"
        if proj_m <= 3000:
            s += 25.0
            drivers.append(f"{label} — {proj_m / 1000:,.1f} km away")
        elif proj_m <= 8000:
            s += 12.0
            drivers.append(f"{label} — {proj_m / 1000:,.1f} km away")
    else:
        conf = attenuate(conf, 0.9)
    # The labour shed (city_bulk's market fields): a city of 50,000 within
    # 25 miles is a workforce; none within 60 is a commute nobody makes twice.
    big, big_m = rec.get("parcel.city_50k"), _num(rec.get("parcel.city_50k_m"))
    if big_m is not None and big_m <= 25 * MI:
        s += 5.0
        far = f"{big_m / MI:,.0f} mi" if big_m >= MI / 2 else "less than a mile away"
        drivers.append(f"{big} {far} — a labour shed")
    elif big is not None and (big_m is None or big_m > 60 * MI):
        s -= 5.0
        pens.append("no city of 50,000 within 60 mi — a thin labour shed")
    # Builders' own vote (growth_bulk's Census BPS permits): a county
    # permitting eight homes per thousand residents a year is being built;
    # one permitting under two is not. Absent where no place issues permits.
    permits = _num(rec.get("parcel.county_permits_per_1k"))
    if permits is not None:
        if permits >= 8.0:
            s += 5.0
            drivers.append(f"{permits:g} homes permitted per 1,000 people a year — builders are active in the county")
        elif permits <= 1.5:
            s -= 4.0
            pens.append(f"{permits:g} homes permitted per 1,000 people a year — little building in the county")
    # And the plats next door (activity_bulk): two hundred lots under two
    # acres within a mile is a subdivided market, whatever the county says.
    lots = _num(rec.get("parcel.lots_1mi"))
    if lots is not None and lots >= 200:
        s += 3.0
        drivers.append(f"{lots:,.0f} lots under 2 ac within a mile — a platted market next door")
    # The roll's own motion (roll_diff): accounts new since the earlier
    # StratMap vintage within a mile are plats being filed, before any house
    # shows in an image; neighbours changing hands is the market trading.
    new1 = _num(rec.get("parcel.roll_new_1mi"))
    prev = rec.get("parcel.roll_prev")
    if new1 is not None and new1 >= 100:
        s += 6.0
        drivers.append(f"{new1:,.0f} accounts new within a mile since the {prev} roll — plats are being filed")
    elif new1 is not None and new1 >= 25:
        s += 3.0
        drivers.append(f"{new1:,.0f} accounts new within a mile since the {prev} roll")
    turn = _num(rec.get("parcel.roll_turnover_1mi_pct"))
    if turn is not None and turn >= 10.0:
        s += 2.0
        drivers.append(f"{turn:g}% of neighbours changed hands since the {prev} roll — a trading market (the roll's fact, not sales)")
    if city is not None:
        etj = rec.get("parcel.etj_of")
        if _named(city):
            s += 10.0
            drivers.append(f"inside {city} — city water, sewer and zoning apply, "
                           f"which cuts both ways")
            # The zoning itself, where the city publishes a layer. Entitled
            # for the use is the whole difference between a site and a
            # rezoning case with a public hearing.
            zc = rec.get("parcel.zoning_class")
            code = rec.get("parcel.zoning_code") or zc or ""
            if zc == "industrial":
                s += 15.0
                drivers.append(f"zoned {code} — industrial by right")
            elif zc in ("commercial", "planned"):
                s += 6.0
                drivers.append(f"zoned {code} ({zc}) — a use permit or PD amendment, not a rezoning")
            elif zc in ("residential", "multifamily"):
                s -= 15.0
                pens.append(f"zoned {code} ({zc}) — rezoning is a public hearing")
            elif zc == "public":
                s -= 25.0
                pens.append(f"zoned {code} (public) — not a private site")
            elif zc in ("agricultural", "other"):
                pens.append(f"zoned {code} ({zc}) — rezoning needed")
            elif rec.get("parcel.zoning_read") is not None:
                pens.append(f"{city}'s zoning layer is not on file — zoning unread")
        elif _named(etj):
            s += 5.0
            drivers.append(f"in the ETJ of {etj} — city platting, no zoning")
        else:
            drivers.append("unincorporated and outside any ETJ — county platting only")
    else:
        conf = attenuate(conf, 0.9)
    pens.append("momentum is a county and tract signal, not a buyer at the gate")
    conf = attenuate(conf, 0.8)
    # TxDOT's count at the nearest station (traffic_bulk), five years apart:
    # more trucks and cars on the road past the site is momentum a Census
    # estimate lags. Small, because it is the road's count, not the site's.
    tg = _num(rec.get("parcel.aadt_5yr_pct"))
    if tg is not None and tg >= 15:
        s += 3.0
        drivers.append(f"traffic {tg:+.0f}% over 5 yr on {rec.get('parcel.aadt_road') or 'the road'} "
                       f"— TxDOT count station")
    elif tg is not None and tg <= -10:
        s -= 3.0
        pens.append(f"traffic {tg:+.0f}% over 5 yr on {rec.get('parcel.aadt_road') or 'the road'} "
                    f"— TxDOT count station")
    # USFWS critical habitat (designations_bulk): a Section 7 consultation on
    # the federal nexus most industrial pads have (a 404 permit), and a
    # species survey either way. Time and cost, so a momentum item.
    hb = rec.get("parcel.critical_habitat")
    if hb:
        s -= 8.0
        pens.append(f"critical habitat: {hb} — ESA consultation and surveys before a pad")
    # EPA nonattainment (designations_bulk): offsets and LAER for a new major
    # source, thresholds falling with the classification. A permitting cost
    # for the emitting projects only, so a small move; "NONE" says attainment
    # and scores nothing — as does an unstamped parcel.
    air = rec.get("parcel.nonattainment")
    if air and str(air).upper() != "NONE":
        serious = any(w in str(air).lower() for w in ("serious", "severe", "extreme"))
        s -= 6.0 if serious else 3.0
        pens.append(f"{air} nonattainment — offsets and LAER for a new major source")
    return SubScore("momentum", clamp(s), drivers, pens, conf)


def score_cost(rec: dict) -> SubScore:
    """Assessed land basis per acre. Industrial ground is bought on the acre and
    sold on the square foot, so the basis is most of the margin."""
    lv = _num(rec.get("parcel.land_value"))
    ac = _num(rec.get("parcel.gross_acres"))
    if not lv or lv <= 0 or not ac or ac <= 0:
        return SubScore("cost", None,
                        penalties=["no land value published for this county"],
                        confidence=0.5)
    vpa = lv / ac
    drivers, pens = [f"${vpa:,.0f}/acre assessed"], []
    s = (90.0 if vpa < 5000 else 70.0 if vpa < 15000 else 45.0 if vpa < 40000
         else 25.0 if vpa < 100000 else 10.0)
    if vpa >= 40000:
        pens.append("priced as developed ground already — the entitlement lift is spent")
    # A designated Opportunity Zone (incentives_bulk) lowers the cost of the
    # equity that buys the dirt — deferral and step-up for a qualified fund —
    # which is a cost fact, not a demand fact. "NONE" and unstamped both
    # score nothing: absence of a designation is not a penalty.
    oz = rec.get("parcel.opportunity_zone")
    if oz and str(oz).upper() != "NONE":
        s += 8.0
        drivers.append(f"Opportunity Zone ({oz}) — capital-gains deferral for a qualified "
                       f"opportunity fund; a designation, not a grant")
    pens.append("assessed value is not asking and not a comparable")
    return SubScore("cost", clamp(s), drivers, pens, attenuate(1.0, 0.7))


WEIGHTS = {"freight": 0.25, "power": 0.25, "utilities": 0.20,
           "buildable": 0.10, "momentum": 0.10, "cost": 0.10}


def score(rec: dict) -> dict:
    """All six sub-scores and a composite over the ones that resolved.

    Same shape as solarscore.score: the band is widened by the missing weight
    and the confidence penalty added, not multiplied — see energyscore.score.
    """
    subs = {"freight": score_freight(rec), "power": score_power(rec),
            "utilities": score_utilities(rec), "buildable": score_buildable(rec),
            "momentum": score_momentum(rec), "cost": score_cost(rec)}
    live = {k: v for k, v in subs.items() if v.value is not None}
    if "freight" not in live:
        return {"score": None, "band": None, "subscores": subs, "confidence": 0.0,
                "why_none": "no highway pass — truck access decides this and is "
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


# ------------------------------------------------------------------ the card --

def location_multiplier(rec: dict) -> tuple[float, str]:
    """The part of ENTITLED_PER_ACRE that depends on where the tract is.
    Stated as a factor and a reason so the card can print both."""
    hwy = _num(rec.get("parcel.highway_m"))
    ih = _num(rec.get("parcel.interstate_m"))
    m, why = 1.0, "state highway within 2 km"
    if ih is not None and ih <= 3000:
        m, why = 1.4, "interstate within 3 km"
    elif hwy is None or hwy > 8000:
        m, why = 0.4, "no state highway within 8 km"
    elif hwy > 2000:
        m, why = 0.7, "state highway 2–8 km away"
    if _named(rec.get("parcel.water_ccn")) and _named(rec.get("parcel.sewer_ccn")):
        m *= 1.2
        why += ", water and sewer CCN"
    elif rec.get("parcel.water_ccn") is not None and not _named(rec.get("parcel.water_ccn")):
        m *= 0.7
        why += ", no certificated water"
    return round(m, 2), why


def flood_risk(rec: dict) -> str:
    """The card's flood line: the SFHA share, then the floodway and 0.2% zone
    where floodzones_bulk has measured them — a floodway is named first
    because it is the part that cannot be built on at all."""
    sfha = _num(rec.get("parcel.sfha_fraction"))
    if sfha is None:
        return "unmeasured — FEMA pass not run on this parcel"
    if sfha <= 0.02:
        s = "Low — outside the FEMA floodplain"
    elif sfha <= 0.25:
        s = f"Moderate — {sfha * 100:.0f}% in the FEMA floodplain"
    else:
        s = f"High — {sfha * 100:.0f}% in the FEMA floodplain"
    fw = _num(rec.get("parcel.floodway_fraction"))
    f5 = _num(rec.get("parcel.flood_500yr_fraction"))
    if fw:
        s += f" · regulatory floodway on {fw * 100:.0f}% (no fill, no structure)"
    if f5:
        s += f" · 0.2% annual chance zone on {f5 * 100:.0f}%"
    return s


def property_tax(rec: dict) -> dict | None:
    """The known units' rate and what it comes to on the assessed land value
    (landtax). Not a project's tax bill: taxable value after construction is
    a different number, and the special districts are not counted."""
    import landtax
    t = landtax.rates_for(rec.get("parcel.county"), rec.get("parcel.in_city"), rec.get("parcel.school_district"))
    if not t:
        return None
    lv = _num(rec.get("parcel.land_value"))
    return {"rate_pct": t["total"], "year": t["year"], "units": t["units"],
            "annual_on_land_value": (round(lv * t["total"] / 100.0) if lv else None),
            "basis": f"{t['year']} county + school district + city rates per $100 of assessed land value; "
                     f"{t['not_counted']} not counted"}


def well_context(rec: dict) -> str:
    """Who permits a well here and what it draws from (designations_bulk)."""
    gcd, aq = rec.get("parcel.gcd"), rec.get("parcel.major_aquifer")
    bits = []
    # two districts or two aquifers at one point are stamped "A / B", and are said as two (2026-12-20)
    gds = [x.strip() for x in str(gcd or "").split(" / ") if x.strip()]
    aqs = [x.strip() for x in str(aq or "").split(" / ") if x.strip()]
    said = lambda xs: ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else xs[0]
    if gcd and str(gcd).upper() != "NONE" and gds:
        bits.append(f"{said(gds)} permit{'s' if len(gds) == 1 else ''} wells")
    elif gcd:
        bits.append("no groundwater district (rule of capture)")
    if aq and str(aq).upper() != "NONE" and aqs:
        bits.append(f"{said(aqs)} aquifer" + ("s" if len(aqs) > 1 else ""))
    elif aq:
        bits.append("outside every major aquifer")
    return ("; " + " · ".join(bits)) if bits else ""


def card(rec: dict, sc: dict | None = None) -> dict:
    """The site-selector card: what the screenshot showed, with the provenance
    each figure actually has. Pure; unit-tested."""
    sc = sc or score(rec)
    ac = _num(rec.get("parcel.gross_acres")) or 0.0
    cls = site_class(ac)
    lv = _num(rec.get("parcel.land_value"))
    mkt = _num(rec.get("_mkt_value"))
    water = rec.get("parcel.water_ccn")
    hv_kv = _num(rec.get("parcel.grid_hv_kv"))
    hv_m = _num(rec.get("parcel.grid_hv_m"))
    any_m = _num(rec.get("parcel.grid_line_m"))
    any_kv = volts(rec.get("parcel.grid_line_kv"))
    hwy = _num(rec.get("parcel.highway_m"))
    ih = _num(rec.get("parcel.interstate_m"))
    mult, why = location_multiplier(rec)
    entitled = ac * ENTITLED_PER_ACRE[cls] * mult if ac >= MIN_ACRES else None
    rail = _num(rec.get("parcel.rail_m"))
    rail_row = (f"{rec.get('parcel.rail_owner') or 'railroad'} {rec.get('parcel.rail_class') or 'rail'} "
                f"{rail / MI:,.1f} mi — distance to a line, not a spur"
                if rail is not None else
                "no active rail line within 25 mi" if rec.get("parcel.in_military") is not None
                else "unmeasured — facilities pass not run here")
    not_measured = (["rail"] if rail is None and rec.get("parcel.in_military") is None
                    else ["rail spur and switch agreement"])
    zc = rec.get("parcel.zoning_class")
    in_city = rec.get("parcel.in_city")
    zoning_row = (f"{rec.get('parcel.zoning_city') or in_city} {rec.get('parcel.zoning_code') or zc}"
                  + (f" — {rec['parcel.zoning_desc']}" if rec.get("parcel.zoning_desc") else "")
                  + f" ({zc})" if zc else
                  "unincorporated — no zoning; county platting only" if in_city is not None and not _named(in_city) else
                  f"inside {in_city} — zoning applies; layer not on file" if _named(in_city) and rec.get("parcel.zoning_read") is not None else
                  "unmeasured — city and zoning passes not run here")
    zoning_measured = bool(zc) or (in_city is not None and not _named(in_city))
    not_measured += ["hosting capacity / spare bay", "utility capacity at the fence"]
    if not zoning_measured:
        not_measured.append("zoning")
    not_measured += ["title, easements",
                     ("Phase I environmental assessment" if rec.get("parcel.env_checked_m") is not None
                      else "environmental condition")]
    env_m = _num(rec.get("parcel.env_site_m"))
    env_row = (f"{rec.get('parcel.env_site_kind') or 'listed'} site {env_m / MI:,.1f} mi from the centroid — TCEQ "
               f"registry, not a Phase I" if env_m is not None else
               "no listed remediation, waste or contamination site within 10 km of the centroid — not a Phase I"
               if rec.get("parcel.env_checked_m") is not None else "unmeasured — environment pass not run here")
    return {
        "development_score": sc.get("score"),
        "band": sc.get("band"),
        "suitability": f"Industrial — {cls}: {CLASS_NOTE[cls]}",
        "acres": round(ac, 1),
        "water": (f"inside {_ccns(water, 'water')} — certificated to serve, capacity unverified"
                  if _named(water) else
                  "no certificated water provider — well or extension agreement" + well_context(rec)
                  if water is not None else "unmeasured — CCN pass not run"),
        "power": (f"{hv_kv:,.0f}-kV transmission {hv_m / MI:,.1f} mi away"
                  if hv_m is not None and (hv_kv or 0) >= TRANSMISSION_KV else
                  (f"distribution only — {any_kv:,.0f} kV line {_m(any_m)} away"
                   if any_kv else f"line {_m(any_m)} away, voltage unknown")
                  if any_m is not None else "unmeasured — grid pass not run here"),
        "highway_access": ((f"{rec.get('parcel.highway_name') or 'state highway'} "
                            f"{hwy / MI:,.1f} mi" if hwy is not None else "no highway pass")
                           + (f" · interstate {ih / MI:,.1f} mi" if ih is not None else "")),
        "road_access": road_access(rec),
        "wetlands": wetland_row(rec),
        "land_cover": (f"{rec['parcel.landcover_mix']} — NLCD 2021 at the centroid" if rec.get("parcel.landcover_mix")
                       else "unmeasured — land cover pass not run here"),
        "terrain": (f"mean slope {rec['parcel.dem_slope_pct']:g}%, 90th pct {rec.get('parcel.dem_slope_p90_pct', 0):g}%, "
                    f"relief {rec.get('parcel.relief_m', 0):g} m — 3DEP {dem_res_m(rec)} m at the centroid"
                    if rec.get("parcel.dem_slope_pct") is not None else "unmeasured — slope pass not run here"),
        "flood_risk": flood_risk(rec),
        "rail": rail_row,
        "environment": env_row,
        "zoning": zoning_row,
        "estimated_acquisition": (
            {"value": round(lv), "basis": "CAD assessed land value — not asking, not market"}
            if lv else {"value": round(mkt), "basis": "CAD market value — not asking"}
            if mkt else None),
        "potential_entitled_value": (
            {"value": round(entitled, -3),
             "basis": (f"ASSUMED: {ac:,.0f} ac × ${ENTITLED_PER_ACRE[cls]:,.0f}/ac "
                       f"({cls}) × {mult:g} ({why}). An expert prior, not a comp — "
                       f"replace with comparable transactions before quoting")}
            if entitled else None),
        "property_tax": property_tax(rec),
        "not_measured": not_measured,
    }

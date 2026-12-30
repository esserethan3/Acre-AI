#!/usr/bin/env python3
"""
sitelines — one sentence per intake field, shared by every lead exporter.

The six intake passes (highway_bulk, ccn_bulk, city_bulk, soil_bulk,
projects_bulk, growth_bulk) write raw fields onto cad_local records. Two
products read them — the value-lead popup through vet_leads, and the industrial
export directly — and both want the same sentence for the same fact. One
renderer, so the two maps cannot drift into saying different things about the
same parcel.

Every function takes a dict of `parcel.*` fields and returns a string or None.
None means UNMEASURED and the popup makes no claim; a measured absence is a
sentence ("no certificated water provider"), because blank is what "never
looked" looks like and that is a different fact.
"""

from __future__ import annotations
import json, os, re, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
import landtax                                                             # noqa: E402
import mag                                                                 # noqa: E402
import waterrights                                                         # noqa: E402
import waterrightsuse                                                      # noqa: E402
import ccnrelease                                                          # noqa: E402
import gauges                                                              # noqa: E402
import reservoirs                                                          # noqa: E402
import reservoirhist                                                       # noqa: E402
import nidams                                                              # noqa: E402
import drought                                                             # noqa: E402
import droughthistory                                                      # noqa: E402
import impaired                                                            # noqa: E402
import flood_events                                                        # noqa: E402
import nfip_communities                                                    # noqa: E402
import flood_plan                                                          # noqa: E402
import flood_funding                                                       # noqa: E402
import flood_fma                                                           # noqa: E402
import hma_mitigation                                                      # noqa: E402
import floodplain_practices                                               # noqa: E402
import flashflood                                                          # noqa: E402
import low_water_crossings                                                 # noqa: E402
import unique_sites                                                        # noqa: E402
import flood_map_changes                                                   # noqa: E402
import flood_map_status                                                    # noqa: E402
import flood_elevations                                                    # noqa: E402
import wave_action                                                         # noqa: E402
import coastalbarrier                                                      # noqa: E402
import solesource                                                         # noqa: E402
import msdmap                                                             # noqa: E402
import aquiferexempt                                                      # noqa: E402
import waterdistrictmap                                                   # noqa: E402
import wqpermits                                                          # noqa: E402
import wqgeneral                                                          # noqa: E402
import trireleases                                                        # noqa: E402
import lpst                                                               # noqa: E402
import propertyline                                                       # noqa: E402
import remediation                                                        # noqa: E402
import superfundmap                                                       # noqa: E402
import tmdlmap                                                            # noqa: E402
import rainfall                                                            # noqa: E402
import springs                                                             # noqa: E402
import designstorm                                                          # noqa: E402
import floodstages                                                          # noqa: E402
import tidestations                                                         # noqa: E402
import stormsurge                                                           # noqa: E402
import disposal                                                             # noqa: E402
import capturezones
import watershedplans
import bracs
import swapwatershed                                                        # noqa: E402
import ters                                                                # noqa: E402
import swqm                                                                # noqa: E402
import dfc                                                                 # noqa: E402
import dfcreports                                                          # noqa: E402
import dfccounty                                                           # noqa: E402
import dfctracking                                                         # noqa: E402
import gwdbwell                                                            # noqa: E402
import gwdbchem                                                            # noqa: E402
import waterinfra                                                          # noqa: E402
import soilwater                                                           # noqa: E402
import districtorders                                                      # noqa: E402
import gcdnames                                                            # noqa: E402
import districtfees                                                        # noqa: E402
import districtlaws                                                        # noqa: E402
import eaaprogram                                                          # noqa: E402
import edwardsplan                                                         # noqa: E402
import lcra                                                                # noqa: E402
import pwsfacilities                                                       # noqa: E402
import pwsconnections                                                      # noqa: E402
import municipalintake                                                     # noqa: E402
import pwslcr                                                              # noqa: E402
import pwssitevisits                                                       # noqa: E402
import pwscompliance                                                       # noqa: E402
import pwsenforcement                                                      # noqa: E402
import aquifercondition                                                     # noqa: E402
import gwcontam
import outfalls
import oilfieldsupply                                                     # noqa: E402
import oilfielddemand                                                     # noqa: E402
import fracfocus                                                          # noqa: E402
import drillingpermits                                                    # noqa: E402
import fracahead                                                          # noqa: E402
import welltests                                                          # noqa: E402
import rrcviolations                                                      # noqa: E402
import oilwells                                                           # noqa: E402
import oildesign                                                          # noqa: E402
import h8spills                                                           # noqa: E402
import salinitytrends                                                     # noqa: E402
import oilfieldquality                                                    # noqa: E402
import brackishband                                                       # noqa: E402
import producedwater                                                      # noqa: E402
import producedwaterpermits                                               # noqa: E402
import texnetinjection                                                    # noqa: E402
import seismicity                                                         # noqa: E402
import uic                                                                # noqa: E402
import recovery                                                           # noqa: E402
import classvi                                                            # noqa: E402
import storagewells                                                       # noqa: E402
import wellbores                                                          # noqa: E402
import orphanwells                                                        # noqa: E402
import wastesites                                                         # noqa: E402
import desalsupply                                                        # noqa: E402
import surfacecasing                                                      # noqa: E402
import protectiondepths                                                   # noqa: E402
import swdscreen                                                          # noqa: E402
import sso as _sso
import npdes                                                               # noqa: E402
import dmrflow                                                             # noqa: E402
import wwcapacity                                                          # noqa: E402
import ccnprovider                                                         # noqa: E402
import zoningauthority                                                     # noqa: E402
import elecprovider                                                        # noqa: E402
import envscreen                                                           # noqa: E402
import oilgas                                                              # noqa: E402
import aquifergeology                                                      # noqa: E402
import bgpz                                                                # noqa: E402
import reclaimedauth                                                       # noqa: E402
import prismnormals                                                        # noqa: E402
import districtproduction                                                  # noqa: E402
import permitregisters                                                     # noqa: E402
import replyproduction                                                     # noqa: E402
import districtlevels                                                      # noqa: E402
import eaawells                                                            # noqa: E402
import twdbrecorders                                                       # noqa: E402
import districtregisters                                                   # noqa: E402
import districtquality                                                     # noqa: E402
import districtunits                                                      # noqa: E402
import districtatlas                                                      # noqa: E402
import pwssources
import pwswells                                                              # noqa: E402
import evaporation                                                          # noqa: E402
import pwsarea                                                              # noqa: E402
import pwsrestrict                                                          # noqa: E402
import waterloss                                                            # noqa: E402
import conservation                                                         # noqa: E402
import wateruse                                                           # noqa: E402
import gwpumpage                                                          # noqa: E402
import entitypumpage                                                      # noqa: E402
import usgsgw                                                             # noqa: E402
import wqp                                                                # noqa: E402
import flowstats                                                          # noqa: E402
import gaugeconditions                                                    # noqa: E402
import springflow                                                         # noqa: E402
import springmeasure                                                      # noqa: E402
import districtrainfall                                                   # noqa: E402
import ghcnprecip                                                         # noqa: E402
import nclimdiv                                                           # noqa: E402
import wqpresults                                                         # noqa: E402
import subsidence                                                         # noqa: E402
import subsidencewells                                                    # noqa: E402
import gwdbtest                                                          # noqa: E402
import sdrwell                                                           # noqa: E402
import ucmrresults                                                       # noqa: E402
import gammodel                                                           # noqa: E402
import waterplan                                                            # noqa: E402
import providerlinks                                                        # noqa: E402
import providercosts                                                        # noqa: E402
import planreviews                                                         # noqa: E402
import watermaster                                                          # noqa: E402
import hazards                                                             # noqa: E402
import programgeo                                                           # noqa: E402
import market as housingmarket                                             # noqa: E402
import levees                                                              # noqa: E402
import heritage                                                            # noqa: E402
import aggregates                                                          # noqa: E402
import cropland                                                            # noqa: E402
import unitwater                                                           # noqa: E402
import ulwater                                                             # noqa: E402
import ulsurface                                                           # noqa: E402
import glolease                                                            # noqa: E402
import gloeasement                                                         # noqa: E402
import stateleases                                                         # noqa: E402
import pooledunits                                                         # noqa: E402
import shaking                                                             # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "bulk"))
try:
    from roads_bulk import ROAD_SYS                                        # noqa: E402
except Exception:                                                          # pragma: no cover
    ROAD_SYS = {}
try:                                                                       # noqa: E402
    from facilities_bulk import FAR_M as RAIL_FAR_M, AIRPORT_FAR_M         # noqa: E402
except Exception:                                                          # pragma: no cover
    RAIL_FAR_M, AIRPORT_FAR_M = 40000.0, 25000.0

from landscore import searched, volts                                       # noqa: E402

MI = 1609.344


def _named(v) -> bool:
    return bool(v) and str(v).upper() != "NONE"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def utilities_line(r: dict) -> str | None:
    """Water and sewer CCN service areas — an obligation to serve, not a main —
    and the nearest gas pipeline (rrc_infra_bulk), which is a tap to negotiate,
    not a service line."""
    w, s = r.get("parcel.water_ccn"), r.get("parcel.sewer_ccn")
    gas = _num(r.get("parcel.gas_pipeline_m"))
    checked = _num(r.get("parcel.pipeline_checked_m"))
    if w is None and s is None and gas is None and checked is None:
        return None
    # two certificated areas that overlap are two holders, each with a number of its own (2026-12-25)
    held = lambda v: f"{ccnprovider.said(v)} CCN" + ("s, whose areas overlap here" if len(ccnprovider.parts(v)) > 1
                                                     else "")
    bits = []
    if w is not None:
        bits.append(f"water: {held(w)}" if ccnprovider.parts(w) else "water: no certificated provider")
    if s is not None:
        bits.append(f"sewer: {held(s)}" if ccnprovider.parts(s) else "sewer: none certificated")
    if gas is not None:
        what = r.get("parcel.gas_pipeline_commodity") or "gas"
        bits.append(f"{str(what).lower()} pipeline {gas / 1000:,.1f} km" if gas >= 1000
                    else f"{str(what).lower()} pipeline {_m(gas)}")
    elif checked is not None:
        bits.append(f"no gas pipeline within {checked / 1000:,.0f} km")
    # Who the holder IS, on the CCN number the overlay already stamped. The line
    # named the holder and said nothing about them; the register says who sets
    # their rates, which is the first thing a developer needs and the last thing
    # a boundary can tell them.
    who = ccnprovider.clause(r, terse=True)
    tail = " — a CCN is an obligation to serve, not a main at the fence"
    if gas is not None:
        tail += "; a pipeline is a tap to negotiate, not a service line"
    # The collection system's own record, at the only resolution it exists at.
    # TCEQ's overflow reports carry a county and an operator and no coordinates,
    # so this is said as county context or not at all.
    spills = _sso.clause(r.get("parcel.county"))
    if spills:
        tail += f". {spills[0].upper()}{spills[1:]}"
    # The systems whose reported service area overlaps the certificated area,
    # as candidates in those words (providerlinks.py): the CCN reaches no PWS
    # id, so this is the evidence there is, said as evidence.
    w_nos = ccnprovider.parts(r.get("parcel.water_ccn_no")) if _named(w) else []
    s_nos = ccnprovider.parts(r.get("parcel.sewer_ccn_no")) if _named(s) else []
    line = " · ".join(bits) + tail + (f". {who}" if who else "")
    for no in w_nos:
        links = providerlinks.ccn_pws_clause(no)
        if links:
            line = line.rstrip(".") + f". Water CCN {no}{links}"
    # The district TCEQ's registry names as holding each certificate — a
    # registry record of who holds what, said as that.
    line += "".join(providerlinks.district_clause("ccn_water", no) for no in w_nos)
    line += "".join(providerlinks.district_clause("ccn_sewer", no) for no in s_nos)
    costs = "".join(providercosts.ccn_clause(no) for no in w_nos)
    # Wastewater charges that belong to a provider's sewer certificate, not to
    # its water identity (a plant-specific CIAC is not a water charge).
    costs += "".join(providercosts.sewer_ccn_clause(no) for no in s_nos)
    return line + costs


def _m(v: float) -> str:
    """Metres, where rounding to a whole number would round the fact away.

    A gas pipeline 0.2 m from the centroid printed "0 m", which reads as
    missing data rather than as a pipeline crossing the tract — and it is the
    closest thing on the row, so it is the one that most needed saying. Under a
    metre the distance is not the point; being on top of it is.
    """
    return "under a metre" if v < 1 else f"{v:,.0f} m"


def _miles(m: float) -> str:
    """Miles, dropping to metres where a whole mile would round to zero.

    "hospital Saint David's Medical Center 0 mi, 1 min by road" — the hospital
    is 50 m away and the row said zero. Whole miles are right for anything a
    drive away and wrong for anything across the road.
    """
    if m < 160.0:                       # under a tenth of a mile; metres read truer
        return _m(m)
    v = m / MI
    return f"{v:,.1f} mi" if v < 1 else f"{v:,.0f} mi"


def _dist(m: float) -> str:
    return _m(m) if m < 1000 else f"{m / MI:,.1f} mi"


def streams_line(r: dict) -> str | None:
    """The nearest NHD reach (streams_bulk): an amenity, a floodplain and a
    drainage setback in one sentence, from a 1:24,000 centreline."""
    m, checked = _num(r.get("parcel.stream_m")), _num(r.get("parcel.stream_checked_m"))
    if m is None and checked is None:
        return None
    if m is None:
        assert checked is not None  # the guard above returned when both were missing
        bits = [f"no mapped stream within {checked / 1000:,.0f} km"]
    else:
        kind = r.get("parcel.stream_kind")
        name = r.get("parcel.stream_name")
        # a stream the record gives no kind is a stream, said once: it read "unnamed stream stream" (2026-12-19)
        bits = [(f"{name} ({kind}) {_dist(m)}" if kind else f"{name} {_dist(m)}") if name
                else f"unnamed {kind + ' ' if kind else ''}stream {_dist(m)}"]
        pm = _num(r.get("parcel.perennial_m"))
        if pm is not None:
            bits.append(f"nearest perennial water {r.get('parcel.perennial_name') or 'unnamed'} {_dist(pm)}")
        elif kind != "perennial" and checked is not None:
            bits.append(f"no perennial stream within {checked / 1000:,.0f} km")
    # The pond, lake or reservoir (streams_bulk's waterbodies, within 2 km):
    # a stock tank is a pond, and a centroid in the water is said so.
    wm = _num(r.get("parcel.waterbody_m"))
    if wm is not None:
        wkind = r.get("parcel.waterbody_kind") or "pond"
        wname = r.get("parcel.waterbody_name")
        ac = _num(r.get("parcel.waterbody_acres"))
        size = "" if not ac else f"{ac:,.0f} ac" if ac >= 10 else f"{ac:,.1f} ac"
        label = (f"{wname} ({wkind}{', ' + size if size else ''})" if wname
                 else f"{wkind}{' ' + size if size else ''}")
        bits.append(f"centroid in {label} — the parcel is water or shoreline" if wm <= 0
                    else f"{label} {_dist(wm)}")
    elif checked is not None:
        bits.append("no pond or lake within 2 km")
    return (" · ".join(bits) + " — NHD centreline, not a survey; a creek is a floodplain and a "
            "drainage setback as much as an amenity")


def services_line(r: dict) -> str | None:
    """The nearest hospital, fire/EMS station and school (services_bulk, USGS
    structures points), straight-line; and a cemetery within 500 m, which is a
    right of access across the land (Health & Safety Code 711.041). A dam within 2 km (the parcel.dam fields, from
    the map's NID layer, which names every dam) only where the NID store is absent: with it, the dams line speaks for
    the dams and names none with a private owner."""
    hm, fm, sm = (_num(r.get("parcel.hospital_m")), _num(r.get("parcel.fire_station_m")),
                  _num(r.get("parcel.school_m")))
    if hm is None and fm is None and sm is None:
        return None
    bits = []
    bits.append(f"hospital {r.get('parcel.hospital') or 'unnamed'} {_miles(hm)}" + drive_clause(r, "parcel.drive_hospital_min") if hm is not None
                else "no hospital within 100 mi")
    bits.append(f"fire/EMS station {fm / MI:,.1f} mi" if fm is not None else "no fire station within 50 mi")
    bits.append(f"school {r.get('parcel.school') or 'unnamed'} {sm / MI:,.1f} mi" if sm is not None
                else "no school within 50 mi")
    cm = _num(r.get("parcel.cemetery_m"))
    if cm is not None:
        bits.append(f"{r.get('parcel.cemetery') or 'a cemetery'} {_m(cm)} — the public has a right of "
                    "access to a cemetery across private land (Health & Safety Code 711.041)")
    dm = _num(r.get("parcel.dam_m"))
    if dm is not None and not nidams.meta():
        haz = r.get("parcel.dam_hazard")
        af = _num(r.get("parcel.dam_storage_af"))
        inner = ", ".join(x for x in ((f"{haz.lower()} hazard" if haz else ""), (f"{af:,.0f} ac-ft" if af else "")) if x)
        bits.append(f"{r.get('parcel.dam') or 'a dam'}" + (f" ({inner})" if inner else "") + f" {_dist(dm)} — NID; "
                    "the hazard class is about what is downstream, not the dam's condition")
    return " · ".join(bits) + (" — USGS structures points, straight-line miles; the minutes are planning drive times on OpenStreetMap"
                               if r.get("parcel.drive_checked") else " — USGS structures points, straight-line miles, not drive time")


def terrain_line(r: dict) -> str | None:
    """Ground under the centroid (slope_bulk): elevation, the mean and the
    90th-percentile slope over a parcel-sized window of the 3DEP 30 m DEM,
    and its relief. A sampled-inside-the-parcel slope (terrain_bulk --slope)
    is quoted first when it exists."""
    dem, p90 = _num(r.get("parcel.dem_slope_pct")), _num(r.get("parcel.dem_slope_p90_pct"))
    elev, relief = _num(r.get("parcel.elev_m")), _num(r.get("parcel.relief_m"))
    sampled = _num(r.get("parcel.avg_slope_pct"))
    if dem is None and sampled is None:
        return None
    bits = []
    if sampled is not None:
        bits.append(f"{sampled:g}% slope sampled inside the parcel")
    if dem is not None:
        grade = ("pad-ready" if dem <= 2 else "workable" if dem <= 5 else "terracing" if dem <= 8
                 else "steep — earthwork dominates")
        bits.append(f"mean slope {dem:g}% ({grade})" + (f", 90th pct {p90:g}%" if p90 is not None else ""))
    if elev is not None:
        bits.append(f"{elev:,.0f} m elevation")
    if relief is not None:
        bits.append(f"{relief:g} m relief across the window")
    res = _num(r.get("parcel.dem_res_m")) or 30
    return " · ".join(bits) + f" — 3DEP {res:g} m at the centroid, not a survey"


def wildfire_line(r: dict) -> str | None:
    """Fuel under the centroid (fuels_bulk): the dominant LANDFIRE fuel model,
    the burnable share of the window and the share carrying a high-load
    model. What would burn, not whether it will — no hazard rating here."""
    model, group = r.get("parcel.fuel_model"), r.get("parcel.fuel_group")
    burn, high = _num(r.get("parcel.burnable_pct")), _num(r.get("parcel.high_fuel_pct"))
    whp = r.get("parcel.whp_class")
    if not model and not whp and not r.get("parcel.whp_checked"):
        return None
    bits = []
    if model:
        bits.append(f"{model}" + (f" ({group})" if group and group not in str(model) else ""))
    if burn is not None:
        bits.append(f"{burn:g}% of the window burnable")
    if high is not None:
        bits.append(f"{high:g}% high-load shrub, timber or grass fuel" + (" — a wildfire assessment reads this first" if high >= 25 else ""))
    tail = "LANDFIRE 2024 fuel models at the centroid: what would burn, not a hazard rating"
    # The Forest Service's hazard class sits BESIDE the fuel model, not over it:
    # the fuel model says what would burn, WHP says whether a fire here would be
    # hard to contain, which folds in ignition history and terrain the fuel model
    # cannot see. Two tracts on identical grass can land in different classes.
    if whp:
        near = _num(r.get("parcel.whp_high_pct"))
        bits.append(f"USFS hazard potential {whp}"
                    + (f", {near:g}% of the window High or Very High" if near else ""))
        tail += ("; USFS Wildfire Hazard Potential 2023 RANKS places against each other "
                 "and is not a probability that this tract burns, an insurance rating or "
                 "a forecast for any year")
        if whp in ("Non-burnable", "Water"):
            tail += (" — and Non-burnable and Water are the ABSENCE of a hazard class, "
                     "which is why neither carries a number")
    elif r.get("parcel.whp_checked"):
        bits.append("no USFS hazard class coded at the centroid")
    return " · ".join(bits) + " — " + tail


def landcover_line(r: dict) -> str | None:
    """What is on the land (landcover_bulk): the NLCD 2021 class mix over a
    parcel-sized window at the centroid — pixels, not a boundary or a visit."""
    mix, dom = r.get("parcel.landcover_mix"), r.get("parcel.landcover")
    if not mix and not dom:
        return None
    return f"{mix or dom} — NLCD 2021, 30 m pixels over a parcel-sized window at the centroid, not a survey"


def structures_line(r: dict) -> str | None:
    """What is built (buildings_bulk, Overture footprints): footprints inside
    a circle of the parcel's own area on its centroid — ML detections on
    imagery, which the sentence never calls a survey or a visit."""
    n, chk = _num(r.get("parcel.bldg_count")), _num(r.get("parcel.bldg_checked_m"))
    if chk is None:
        return None
    tail = (" — Overture Maps building footprints (ODbL): detections on imagery of various dates inside a circle of the "
            "parcel's own area on its centroid, not a survey or a visit; a small parcel's circle reaches its neighbours")
    near = _num(r.get("parcel.bldg_nearest_m"))
    if not n:
        head = f"no mapped building footprint within {chk:,.0f} m of the centroid"
        if near is not None:
            head += f" · nearest mapped building {_m(near)}"
        return head + tail
    fp, big = _num(r.get("parcel.bldg_footprint_m2")) or 0.0, _num(r.get("parcel.bldg_largest_m2")) or 0.0
    src = r.get("parcel.bldg_source")
    return (f"{n:,.0f} mapped building footprint{'s' if n != 1 else ''} within {chk:,.0f} m of the centroid, "
            f"{fp * 10.7639:,.0f} sq ft in all, the largest {big * 10.7639:,.0f} sq ft" + (f" ({src})" if src else "") + tail)


def wetlands_line(r: dict) -> str | None:
    """The nearest mapped vegetated wetland (wetlands_bulk, USFWS NWI): an
    inventory drawn from imagery, which the sentence never calls a
    jurisdictional determination."""
    m, checked = _num(r.get("parcel.wetland_m")), _num(r.get("parcel.wetland_checked_m"))
    if m is None and checked is None:
        return None
    tail = (" — USFWS NWI, an inventory drawn from imagery, not a jurisdictional determination; "
            "fill in a water of the US needs a Section 404 permit")
    if m is None:
        assert checked is not None  # the guard above returned when both were missing
        return (f"no mapped vegetated wetland within {checked / 1000:,.0f} km; ponds and streams are on "
                "their own row" + tail)
    t = r.get("parcel.wetland_type") or "wetland"
    code, ac = r.get("parcel.wetland_code"), _num(r.get("parcel.wetland_acres"))
    size = "" if not ac else f"{ac:,.0f} ac" if ac >= 10 else f"{ac:,.1f} ac"
    inner = ", ".join(x for x in (code, size) if x)
    label = f"{t} ({inner})" if inner else t
    head = f"centroid in a {label}" if m <= 0 else f"{label} {_dist(m)}"
    n = _num(r.get("parcel.wetlands_500m"))
    more = f" · {n:,.0f} mapped within 500 m" if n and n > 1 else ""
    return head + more + tail


def road_line(r: dict) -> str | None:
    """The nearest mapped public road (roads_bulk): a centroid-to-centreline
    distance the sentence refuses to call frontage or legal access."""
    m, checked = _num(r.get("parcel.nearest_road_m")), _num(r.get("parcel.road_checked_m"))
    if m is None and checked is None:
        return None
    if m is None:
        assert checked is not None  # the guard above returned when both were missing
        return (f"no mapped public road within {checked / 1000:,.0f} km — very probably landlocked; "
                "TxDOT inventory, centroid distance")
    name = r.get("parcel.nearest_road")
    cls = ROAD_SYS.get(r.get("parcel.nearest_road_sys") or "")
    what = (f"{name} ({cls})" if name and cls and cls.lower() not in name.lower()
            else name or cls or "mapped road")
    dist = _dist(m)
    return f"{what} {dist} — centroid to centreline, not frontage; legal access unverified"


def highway_line(r: dict) -> str | None:
    """The nearest state highway and interstate by centreline distance, and
    the nearest freeway exit with its drive time where one is mapped
    (highway_bulk: parcel.highway_m, parcel.highway_name, parcel.interstate_m,
    parcel.interchange_m, parcel.interchange). A centreline distance is not
    access. Silent where the pass has not run. At a bare point pointsite.py
    stamps the reach it searched (parcel.highway_checked_m), and with no
    highway in that reach the line says so."""
    hwy, ih = _num(r.get("parcel.highway_m")), _num(r.get("parcel.interstate_m"))
    if hwy is None and ih is None and r.get("parcel.highway_checked_m") is None:
        return None
    bits = []
    if hwy is not None:
        name = r.get("parcel.highway_name") or r.get("parcel.highway_class") or "state highway"
        bits.append(f"{name} {hwy / MI:,.1f} mi" if hwy >= 400 else f"{name} {_m(hwy)}")
    else:
        bits.append("no state highway within 25 mi")
    if ih is not None:
        bits.append(f"interstate {ih / MI:,.1f} mi")
    else:
        bits.append("no interstate within 25 mi")
    ix = _num(r.get("parcel.interchange_m"))
    if ix is not None:
        bits.append(f"{r.get('parcel.interchange') or 'freeway exit'} {ix / MI:,.1f} mi" + drive_clause(r, "parcel.drive_exit_min"))
        return " · ".join(bits) + " — highway figures are centreline distances; the exit is the ramp (© OpenStreetMap contributors)"
    return " · ".join(bits) + " — centreline distance, not an interchange"


def drive_clause(r: dict, field: str) -> str:
    """", 9 min by road" from drivetime_bulk, or nothing where the parcel was
    not routed. Planning minutes on OpenStreetMap at tagged or class speeds."""
    m = _num(r.get(field))
    return f", {m:,.0f} min by road" if m is not None else ""


def traffic_line(r: dict) -> str | None:
    """The nearest TxDOT annual count station (traffic_bulk): a count on the
    road at the station, which the sentence says is not this frontage."""
    aadt = _num(r.get("parcel.aadt"))
    checked = _num(r.get("parcel.aadt_checked_m"))
    if aadt is None and checked is None:
        return None
    if aadt is None:
        assert checked is not None  # the guard above returned when both were missing
        return f"no TxDOT count station within {checked / 1000:,.0f} km of the centroid — traffic unmeasured here"
    year = _num(r.get("parcel.aadt_year"))
    bits = [f"{r.get('parcel.aadt_road') or 'road'} {aadt:,.0f} vehicles/day"
            + (f" ({year:.0f})" if year else "")]
    d = _num(r.get("parcel.aadt_m"))
    if d is not None:
        bits.append(f"station {_m(d)} away")
    # Longest span first: a decade of counts says more than five years, and
    # five says more than nothing. Each is a MEASURED change between two of
    # TxDOT's own counts, never a fitted rate.
    for field, years in (("parcel.aadt_19yr_pct", 19), ("parcel.aadt_10yr_pct", 10),
                         ("parcel.aadt_5yr_pct", 5)):
        g = _num(r.get(field))
        if g is not None:
            bits.append(f"{g:+.0f}% over {years} yr")
    tail = " — TxDOT annual count at the nearest station, not this frontage"
    if _num(r.get("parcel.aadt_trend_yr")):
        tail += ("; the change is measured between two of TxDOT's counts and is NOT a "
                 "projection — TxDOT publishes no forward AADT, and a line fitted through "
                 "a series that fell in 2020 and recovered unevenly would be ACRE's model "
                 "under TxDOT's name")
    return " · ".join(bits) + tail


def tax_line(r: dict) -> str | None:
    """The rate the parcel's KNOWN taxing units charge (landtax, from the
    Comptroller's statewide report): county, school district, city. Special
    districts are not counted and the sentence says so; the dollar figure is
    on the assessed land value, which is not the taxable value of a project."""
    t = landtax.rates_for(r.get("parcel.county"), r.get("parcel.in_city"), r.get("parcel.school_district"))
    roll = exemption_clause(r)
    dq = delinquency_clause(r)
    if not t:
        # No rate table for this county: the roll's and the collector's
        # clauses still speak. A delinquent parcel in a county whose rates
        # were never matched was losing its whole tax line here.
        return " · ".join(x for x in (roll, dq) if x) or None
    bits = [f"{t['total']:.2f}% — " + " + ".join(t["units"]) + f" ({t['year']}, per $100)"]
    lv = _num(r.get("parcel.land_value"))
    if lv:
        bits.append(f"≈ ${lv * t['total'] / 100:,.0f}/yr on the assessed land value")
    tail = f" — {t['not_counted']} not counted"
    if t["missing"]:
        tail += f"; {', '.join(t['missing'])} rate not matched"
    return " · ".join(bits) + tail + (f" · {roll}" if roll else "") + (f" · {dq}" if dq else "")


DELINQUENCY_WORDS = {"DELINQUENT": "delinquent property taxes on the collector's file",
                     "DELINQUENT_TAX_SUIT": "delinquent property taxes — a tax suit is on the account",
                     "DELINQUENT_FORECLOSURE": "delinquent property taxes — in tax foreclosure",
                     "DELINQUENT_TAX_SALE": "delinquent property taxes — the collector's file shows a tax sale",
                     "DEFERRED": "property taxes under a deferral (Tax Code 33.06/33.065: collection is suspended and interest accrues)"}


def delinquency_clause(r: dict) -> str | None:
    """delinquency_bulk's stamps: what the tax collector's own file says is
    owed and unpaid on this parcel, or that the file did not name it.

    THE SECOND SENTENCE IS THE CAREFUL ONE. A delinquent file lists accounts
    that owe; a parcel absent from it may be paid, or billed by a collector the
    file does not cover, and the file cannot tell those apart. So absence is
    reported as absence from a named file on a named date — never as "taxes
    are current" — and only on parcels the file could have named at all: a
    parcel the crosswalk never reached carries no checked stamp and gets no
    sentence here."""
    status = r.get("parcel.tax_delinquency_status")
    asof = r.get("parcel.tax_delinquency_asof") or r.get("parcel.tax_delinquency_checked")
    if status:
        bits = [DELINQUENCY_WORDS.get(str(status), str(status).lower().replace("_", " "))]
        # The tax-sale list (delinquency_bulk merging salelist's artifact):
        # the stage in the list's own terms, and which list said so where it
        # is not already the sentence's as-of. A sale the list states replaces
        # the roll's generic "shows a tax sale".
        stage, sale_asof = r.get("parcel.tax_sale_stage"), r.get("parcel.tax_sale_asof")
        if stage:
            said = f"{stage} ({sale_asof})" if sale_asof and sale_asof != asof else str(stage)
            if status == "DELINQUENT_TAX_SALE":
                bits = [f"delinquent property taxes — {said}"]
            else:
                bits.append(said)
        n, yrs = _num(r.get("parcel.tax_delinquent_year_count")), r.get("parcel.tax_delinquent_years")
        if n:
            bits.append(f"{int(n)} tax year{'s' if n != 1 else ''}" + (f" ({yrs})" if yrs else ""))
        base, total = _num(r.get("parcel.tax_delinquent_base_due")), _num(r.get("parcel.tax_delinquent_total_due"))
        if base is not None:
            money = f"${base:,.0f} base tax due"
            money += (f", ${total:,.0f} with penalty, interest and fees" if total is not None
                      else " — penalty, interest and fees not stated in the file")
            bits.append(money)
        ev = r.get("parcel.tax_suit_evidence")
        if ev == "TAX_SUIT_CONFIRMED" and status != "DELINQUENT_TAX_SUIT":
            bits.append("tax suit confirmed")
        elif ev == "TAX_SUIT_POSSIBLE":
            bits.append("a cause number is on the account — a suit is possible, not confirmed")
        if r.get("parcel.tax_delinquency_match") == "HIGH":
            bits.append("matched to this parcel by its legal description, not by an account the county states")
        return "; ".join(bits) + (f" ({asof})" if asof else "")
    if r.get("parcel.tax_delinquency_checked"):
        return (f"no delinquent record on {asof} — a parcel absent from a collector's file may be paid, or billed by a "
                f"collector that file does not cover; this is not a statement that taxes are current")
    return None


EXEMPTION_WORDS = {"HS": "residence homestead", "OV65": "over-65", "DP": "disabled person", "DV": "disabled veteran (partial)",
                   "DVT": "disabled veteran (total)", "SS": "surviving spouse", "TOT": "total exemption", "ABT": "tax abatement",
                   "FP": "freeport", "PC": "pollution control", "SOL": "solar", "HIS": "historic site", "CHAR": "charitable / low-income housing",
                   "CBL": "circuit-breaker limitation", "BI": "builders' inventory", "AG": "open-space appraisal", "WSA": "waiver of special appraisal",
                   "TIF": "tax increment financing", "OTH": "other"}


def exemption_clause(r: dict) -> str | None:
    """taxroll_bulk's stamps: the exemptions on the account and the open-space
    (1-d-1) appraisal with what it saves and what a change of use owes —
    from the appraisal district's own roll, so the sentence names it."""
    ex = r.get("parcel.exemptions")
    if ex is None:
        return None
    codes = [c for c in str(ex).split(",") if c]
    named = [EXEMPTION_WORDS.get(c, c) for c in codes if c != "AG"]
    bits = []
    if r.get("parcel.tax_exempt"):
        bits.append("totally exempt from property tax on the roll — a public, charitable or religious owner, or under the minimum taxable value; a sale ends the exemption")
    elif named:
        bits.append("exemptions on the account: " + ", ".join(named))
    else:
        bits.append("no exemptions on the account")
    if r.get("parcel.special_appraisal") == "open-space":
        agu, agm = _num(r.get("parcel.ag_use_value")), _num(r.get("parcel.ag_market_value"))
        s = "open-space (1-d-1) appraisal"
        if agu is not None and agm is not None:
            s += f": taxed on ${agu:,.0f} productivity value against ${agm:,.0f} market"
        sav, rb = _num(r.get("parcel.tax_savings_est")), _num(r.get("parcel.rollback_est"))
        if sav is not None:
            s += f" — ≈ ${sav:,.0f}/yr saved"
        if rb is not None:
            s += f"; a change of use owes about ${rb:,.0f} in rollback taxes (three years' difference plus 5% a year, Tax Code 23.55 — an estimate at today's rate)"
        else:
            s += " — a change of use owes three years' rollback taxes plus interest (Tax Code 23.55)"
        bits.append(s)
    elif r.get("parcel.special_appraisal") == "none" and not r.get("parcel.tax_exempt"):
        bits.append("no special appraisal — no rollback on a change of use")
    note = r.get("parcel.taxroll_note")
    if note:
        # the roll could not settle something about this account, and a reader
        # who is not told that would read the gaps above as measured noes
        bits.append(str(note))
    asof = r.get("parcel.taxroll_asof")
    return " · ".join(bits) + (f" ({asof})" if asof else "")


def city_line(r: dict) -> str | None:
    """Whether the parcel lies inside a city, in a city's ETJ (and how far from
    its limits) or in neither, and what that means for platting and zoning
    (parcel.in_city, parcel.etj_of, parcel.etj_city_m), with the market
    clause. Silent where the pass has not run."""
    city, etj = r.get("parcel.in_city"), r.get("parcel.etj_of")
    if city is None and etj is None:
        return None
    if _named(city):
        return f"inside {city} — city zoning and platting apply"
    if _named(etj):
        d = _num(r.get("parcel.etj_city_m"))
        base = (f"ETJ of {etj}" + (f" ({d / MI:,.1f} mi from its limits)" if d else "")
                + " — city platting, no zoning (LGC 212)")
    else:
        base = "unincorporated, outside any city's ETJ — county platting only"
    return base + market_clause(r)


def market_clause(r: dict) -> str:
    """city_bulk's market fields: the nearest city of 50,000+ within 100 mi
    and town of 5,000+ within 50 mi, by boundary distance, not drive time."""
    big, town = r.get("parcel.city_50k"), r.get("parcel.town_5k")
    if big is None and town is None:
        return ""
    bm, tm = _num(r.get("parcel.city_50k_m")), _num(r.get("parcel.town_5k_m"))
    bits = []
    if _named(big) and bm is not None:
        bits.append(f"nearest 50,000+ city {big} {_miles(bm)}")
    elif big is not None:
        bits.append("no city of 50,000 within 100 mi")
    if _named(town) and tm is not None:
        bits.append(f"nearest 5,000+ town {town} {_miles(tm)}" + drive_clause(r, "parcel.drive_town_min"))
    elif town is not None:
        bits.append("no town of 5,000 within 50 mi")
    return (" · " + " · ".join(bits)) if bits else ""


def soil_line(r: dict) -> str | None:
    """The SSURGO dominant component at the centroid: map unit, septic
    absorption-field rating, hydrologic group, drainage class, map-unit slope,
    restrictive depth, slab-dwelling rating and farmland class, with the
    seasonal water table from soilwater.py. Not a site evaluation. Silent
    where no soil was stamped."""
    sept = r.get("parcel.septic_suitability")
    hyd = r.get("parcel.hydrologic_group")
    unit = r.get("parcel.soil_unit")
    depth = _num(r.get("parcel.restrictive_depth_cm"))
    slope = _num(r.get("parcel.soil_slope_pct"))
    drain = r.get("parcel.drainage_class")
    if sept is None and hyd is None and unit is None:
        return None
    bits = []
    if unit:
        bits.append(str(unit))
    if sept:
        bits.append(f"septic absorption field: {sept}")
    if hyd:
        bits.append(f"hydrologic group {hyd}")
    if drain:
        bits.append(str(drain).lower())
    if slope is not None:
        bits.append(f"map-unit slope {slope:g}%")
    if depth is not None:
        bits.append(f"restrictive layer {depth:,.0f} cm")
    dw = r.get("parcel.dwelling_suitability")
    if dw:
        lim = r.get("parcel.dwelling_limitation")
        bits.append(f"dwellings on slab: {dw}" + (f" ({str(lim).lower()})" if lim else ""))
    fc = r.get("parcel.farmland_class")
    if fc:
        bits.append(f"USDA {str(fc).lower()}")
    # THE SEASONAL WATER TABLE, AND WHY IT SITS HERE RATHER THAN IN THE WATER
    # SECTION. A shallow seasonal table is a drainage, foundation and septic
    # fact about the mapped soil. Putting it beside the aquifer lines would
    # invite exactly the misreading the clause spends a sentence refusing —
    # that water near the surface means a well would produce.
    tail = soilwater.clause(r.get("parcel.county"), unit, r.get("parcel.soil_mukey"))
    return (" · ".join(bits) + " — SSURGO dominant component, not a site evaluation") + tail


def geology_line(r: dict) -> str | None:
    """What the Geologic Atlas maps under the parcel (geology_bulk). A
    formation and its lithology, the nearest mapped fault, a collapse
    structure — at 1:250,000, which the sentence says every time."""
    fm = r.get("parcel.rock_formation")
    period = r.get("parcel.rock_period")
    lith = r.get("parcel.lithology")
    fault = _num(r.get("parcel.fault_m"))
    coll = r.get("parcel.collapse_structure")
    if fm is None and lith is None and coll is None:
        return None
    bits = []
    if fm:
        bits.append(f"{fm} ({period})" if period and str(period).lower() != "water" else str(fm))
    if lith:
        bits.append(str(lith))
    if fault is not None:
        bits.append(f"mapped fault {_m(fault)} — aseismic; a grading and groundwater fact")
    if coll:
        bits.append(f"mapped {str(coll).lower()} — geotechnical before a pad")
    # Induced seismicity (services_bulk, USGS catalog): a count within 25 km
    # since 2015 is the neighbourhood's disposal wells, not a fault here.
    qn = _num(r.get("parcel.quakes_25km"))
    quake = ""
    if qn:
        qm, qmag = _num(r.get("parcel.quake_m")), _num(r.get("parcel.quake_mag"))
        quake = (f" · {qn:,.0f} earthquake{'s' if qn != 1 else ''} M2.5+ within 25 km since 2015"
                 + (f", nearest {r.get('parcel.quake') or f'M{qmag:.1f}'} {_dist(qm)}" if qm is not None else "")
                 + " — USGS catalog; induced seismicity is a disposal-well fact, not a fault under the parcel")
    return (" · ".join(bits) + " — Geologic Atlas of Texas 1:250,000, not a boring log") + quake

_NFIP: dict | None = None
NFIP_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "facilities", "nfip_claims.json")


NFIP_MIN_SHARE = 0.05       # a 2010 tract holding less of the parcel's 2020 tract's land than this is not read for it
NFIP_HU_FLOOR = 50          # a tract with fewer housing units than this has its policies said without the share


def _nfip() -> dict:
    """build_nfip.py's store: {"tracts": tract code -> [claims, since 2015, dollars paid, rated outside the SFHA], as
    FEMA files them, "tract20_to_10only": 2020 tract -> [[2010-only tract, land share], ...]}; {} when not built."""
    global _NFIP
    table = _NFIP
    if table is None:
        try:
            with open(NFIP_TABLE, encoding="utf-8") as fh:
                table = json.load(fh)
        except (OSError, ValueError):
            table = {}
        _NFIP = table
    return table


def _paid(v) -> str:
    return f"${v / 1e6:,.1f}M paid" if v >= 1e6 else f"${v:,.0f} paid"


_DISASTERS: dict | None = None
DISASTERS_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "facilities", "disasters.json")


def _disasters() -> dict:
    """county -> {total, by_type, last_year} from build_disasters.py; {} unbuilt."""
    global _DISASTERS
    if _DISASTERS is None:
        try:
            with open(DISASTERS_TABLE, encoding="utf-8") as fh:
                _DISASTERS = {k.lower(): v for k, v in (json.load(fh).get("counties") or {}).items()}
        except (OSError, ValueError):
            _DISASTERS = {}
    return _DISASTERS


def disasters_clause(r: dict) -> str | None:
    """The county's federal disaster declarations since 2015 (OpenFEMA): what
    Washington declared for the county, said as a county count."""
    c = r.get("parcel.county")
    d = _disasters().get(str(c).lower()) if c else None
    if not d or not d.get("total"):
        return None
    kinds = ", ".join(f"{k.lower()} {n}" for k, n in sorted(d["by_type"].items(), key=lambda kv: -kv[1]))
    last = f", last {d['last_year']}" if d.get("last_year") else ""
    return (f"federal disaster declarations for the county since 2015: {d['total']} ({kinds}{last}) — OpenFEMA; "
            "a county count, and the 2021 ice storm reached every county")


def _loss_years(n: int, nyears: int, top: int, peak: list, storm: str | None = None) -> str:
    """The years of loss a tract's own claims came from: 'from floods in N
    different years, the most in Y (k, Hurricane X)', with the plainer forms
    for one year, one claim a year and a tie at the top; the storm is the one
    FEMA names for half or more of that year's claims, said only where one
    year holds the most. '' for a row without years (an older store, or no
    year on the claims)."""
    peak = [y for y in (peak or []) if y]
    if not nyears or not peak:
        return ""
    named = storm if len(peak) == 1 and storm else ""
    if nyears == 1:
        tag = f" ({named})" if named else ""
        if top >= n:
            return (f"from a flood in {peak[0]}" if n == 1 else f"all from floods in {peak[0]}") + tag
        return f"{top:,} of them from floods in {peak[0]}{tag}"
    head = f"from floods in {nyears:,} different years"
    if top < 2:
        return head
    if len(peak) == 1:
        return f"{head}, the most in {peak[0]} ({top:,}{', ' + named if named else ''})"
    if len(peak) <= 3:
        return f"{head}, the most in {', '.join(str(y) for y in peak[:-1])} and {peak[-1]} ({top:,} each)"
    return f"{head}, the most, {top:,} each, in {len(peak)} of them"


def nfip_clause(r: dict) -> str | None:
    """The tract's NFIP claim history (OpenFEMA): the empirical complement to
    the flood map, said as a tract count and never as this parcel's, with the
    years of loss its own claims came from (how many different years, and the
    year with the most), so one storm reads apart from a tract that floods
    again and again. FEMA files a claim under the tract code of its own
    geocoding, 2010 or 2020, so after the claims under the parcel's 2020 tract
    come, apart, those filed under the 2010-only tracts holding 5% or more of
    its land: a split 2010 tract's claims are the whole old tract's, and said
    so."""
    t = r.get("parcel.tract_geoid")
    st = _nfip()
    tracts = st.get("tracts") or {}
    if not t:
        return None
    row = tracts.get(str(t))
    old = [tracts[x] for x, s in (st.get("tract20_to_10only") or {}).get(str(t), [])
           if s >= NFIP_MIN_SHARE and (tracts.get(x) or [0])[0]]
    if not (row and row[0]) and not old:
        return None
    if row and row[0]:
        v = list(row) + [0] * (8 - len(row))
        n, recent, paid, xzone, nyears, top, peak, named = v[:8]
        bits = [f"NFIP claims in this census tract since 1978: {n:,}"]
        inner = []
        if recent:
            inner.append(f"{recent:,} since 2015")
        if n and xzone:
            inner.append(f"{100 * xzone / n:.0f}% outside the mapped SFHA")
        if inner:
            bits[0] += " (" + ", ".join(inner) + ")"
        if paid:
            bits.append(_paid(paid))
        when = _loss_years(n, nyears or 0, top or 0, peak if isinstance(peak, list) else [],
                           named if isinstance(named, str) else None)
        if when:
            bits.append(when)
        head = ", ".join(bits)
    else:
        head = "NFIP claims in this census tract since 1978: none filed under its 2020 code"
    if not old:
        return head + " — OpenFEMA; a tract count over the programme's history, not this parcel's"
    m, mpaid = sum(x[0] for x in old), sum(x[2] for x in old)
    many = "s" if len(old) != 1 else ""
    more = (f"; and {m:,} filed under the 2010 census tract{many} that covered it" + (f", {_paid(mpaid)}" if mpaid else "")
            + (", counted over that whole older tract" if len(old) == 1 else ", counted over those whole older tracts"))
    return head + more + " — OpenFEMA; tract counts over the programme's history, not this parcel's"


_NFIP_POLICIES: dict | None = None
NFIP_POLICIES_TABLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "facilities",
                                   "nfip_policies.json")


def _nfip_policies() -> dict:
    """build_nfip_policies.py's store: {"meta": {"in_force_on": day, ...}, "tracts": 2020 tract -> [policies, insured
    units, rated in the SFHA]}; {} when not built."""
    global _NFIP_POLICIES
    if _NFIP_POLICIES is None:
        try:
            with open(NFIP_POLICIES_TABLE, encoding="utf-8") as fh:
                _NFIP_POLICIES = json.load(fh)
        except (OSError, ValueError):
            _NFIP_POLICIES = {}
    return _NFIP_POLICIES or {}


def _insured_share(units: int, tract: str) -> str:
    """', about 18 insured units for every 100 of the tract's 2,350 housing units (ACS 2020–2024 5-year)': the tract's
    insured units set against its housing units, occupied and vacant; '' without the ACS store or the tract, under
    NFIP_HU_FLOOR housing units, or where the estimate is of low reliability."""
    hu = housingmarket.housing_units(tract)
    if not hu or hu[0] < NFIP_HU_FLOOR or (hu[1] / housingmarket.Z90) / hu[0] > housingmarket.LOW_RELIABILITY_CV:
        return ""
    est = f"{hu[0]:,.0f}"
    src = " (ACS 2020–2024 5-year)"
    r = 100 * units / hu[0]
    if r >= 100:
        return f", insured units outnumbering the tract's {est} housing units{src}"
    if r < 1:
        return f", fewer than 1 insured unit for every 100 of the tract's {est} housing units{src}"
    k = round(r)
    return f", about {k} insured unit{'s' if k != 1 else ''} for every 100 of the tract's {est} housing units{src}"


def nfip_policies_clause(r: dict) -> str | None:
    """The NFIP policies in force in the parcel's tract on the day OpenFEMA last refreshed its policies file
    (OpenFEMA): the tract's insured buildings, beside its claims, said as a tract count and never as this parcel's
    insurance, and set against the tract's housing units (ACS 2020–2024 5-year) as insured units for every 100 of
    them. Every policy in force sits under a 2020 tract code, so the parcel's tract reads its own; a tract with none
    says so."""
    t = str(r.get("parcel.tract_geoid") or "")
    st = _nfip_policies()
    tracts = st.get("tracts")
    if not tracts or len(t) != 11 or not t.isdigit() or not t.startswith("48"):
        return None
    day = (st.get("meta") or {}).get("in_force_on") or "an undated day"
    head = f"NFIP policies in force in this census tract on {day}"
    tail = " — OpenFEMA; the tract's insured buildings, not this parcel's insurance"
    row = tracts.get(t)
    if not row or not row[0]:
        return f"{head}: none{tail}"
    n, units, sfha = (list(row) + [0, 0, 0])[:3]
    covering = f" covering {units:,} insured units" if units and units != n else ""
    if n == 1:
        rated = ", rated in the Special Flood Hazard Area" if sfha else ", rated outside the Special Flood Hazard Area"
    else:
        rated = (f", {sfha:,} of them rated in the Special Flood Hazard Area" if sfha
                 else ", none of them rated in the Special Flood Hazard Area")
    return f"{head}: {n:,}{covering}{rated}{_insured_share(units or n, t)}{tail}"


def ble_clause(r: dict) -> str | None:
    """FEMA's Base Level Engineering estimate (ble_bulk), on ground where FEMA's
    digital flood map has no zone: the shares of the parcel in the estimated 1%
    and 0.2% annual chance floodplains and the study they come from, said as
    an approximate study and not a regulatory map. None where the pass did not
    run."""
    if not r.get("parcel.ble_checked"):
        return None
    f1 = _num(r.get("parcel.ble_1pct_fraction")) or 0.0
    f2 = _num(r.get("parcel.ble_02pct_fraction")) or 0.0

    def pct(x: float) -> str:
        return "under 1%" if x < 0.005 else f"{x * 100:.0f}%"
    if f1 <= 0 and f2 <= 0:
        share = "none of the parcel in its estimated 1% or 0.2% annual chance floodplain"
    elif f2 <= 0:
        share = f"{pct(f1)} of the parcel in its estimated 1% annual chance floodplain"
    elif f1 <= 0:
        share = f"{pct(f2)} of the parcel in its estimated 0.2% annual chance floodplain and none in the 1%"
    else:
        share = f"{pct(f1)} of the parcel in its estimated 1% annual chance floodplain and {pct(f2)} more in the 0.2%"
    study = " ".join(str(r.get("parcel.ble_study") or "").split())
    return (f"FEMA has no digital flood map here; its Base Level Engineering estimate{f' ({study})' if study else ''} puts "
            f"{share} — an approximate study, not a regulatory map: no insurance requirement, floodway or permit follows "
            "from it, and a draw its models do not carry reads as outside it")


def floodzones_line(r: dict) -> str | None:
    """The floodway and the 0.2% zone (floodzones_bulk), beside the SFHA
    share the flood row already carries. A floodway share is ground that
    cannot be filled; a 0.2% share is where a lender asks for insurance.
    After the zones come the tract's NFIP claims with the years of loss they
    came from, the policies in force there set against its housing units, and
    the county's disaster declarations. Where FEMA's digital map has no zone,
    FEMA's Base Level Engineering estimate (ble_bulk) comes first in place of
    the zones, said as an approximate study and not a regulatory map."""
    extra = " · ".join(x for x in (ble_clause(r), nfip_clause(r), nfip_policies_clause(r), disasters_clause(r)) if x)
    if r.get("parcel.flood_zones_checked") is None:
        return extra or None
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if (lat is not None and lon is not None and flood_map_status.meta()
            and not flood_map_status.effective_at(lat, lon, r.get("parcel.county"))):
        # Stamped by the pass that read a neighbouring county's panel rectangle
        # as this county's map (fixed 2026-11-08, terrain_bulk.pull_mapped_area):
        # no panel of the county's own maps holds the centroid, so the zones
        # were never measured, and the flood map status line says why.
        return extra or None
    fw = _num(r.get("parcel.floodway_fraction")) or 0.0
    f5 = _num(r.get("parcel.flood_500yr_fraction")) or 0.0
    ve = _num(r.get("parcel.flood_ve_fraction")) or 0.0
    bits = []
    if fw > 0:
        bits.append(f"regulatory floodway on {fw * 100:.0f}% — no fill, no structure there (44 CFR 60.3(d))")
    if ve > 0:
        bits.append(f"coastal velocity zone on {ve * 100:.0f}%")
    if f5 > 0:
        bits.append(f"0.2% annual chance zone on {f5 * 100:.0f}% — insurance and freeboard, not a building ban")
    if not bits:
        bits.append("no floodway, velocity or 0.2% zone on the parcel")
    return (" · ".join(bits) + " — FEMA NFHL, inside FEMA's mapped area") + (f" · {extra}" if extra else "")


def flood_map_status_line(r: dict) -> str | None:
    """Where FEMA's flood map stands at the parcel (flood_map_status.py over data/water/flood_map_status.json, from
    FEMA's National Flood Hazard Layer; read at render time from location.lat, location.lon and parcel.county): the
    effective FIRM panel of the county's map holding the centroid, with its date and age at the read and FEMA's reason
    where it did not print the panel, or that no digital panel holds it; and a pending or preliminary map of the county
    reaching the centroid, with its date and its new panel there. Which map is in effect and since when, never the flood
    zone on the parcel. Silent without a position or the store."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return flood_map_status.clause(lat, lon, r.get("parcel.county")) or None


def flood_elevations_line(r: dict) -> str | None:
    """FEMA's base flood elevations near the parcel (flood_elevations.py over data/water/flood_elevations.json.gz, from
    FEMA's National Flood Hazard Layer; read at render time from location.lat, location.lon and parcel.gross_acres): the
    base flood elevation lines within the parcel's reach (1 km, or half the diagonal of a square of its gross acreage)
    with their range and the nearest, else the nearest within a mile, and the nearest cross-section carrying a regulatory
    water surface elevation, each with its unit and vertical datum. The flood's water surface where FEMA draws it, never
    the parcel's ground. Silent with neither within a mile."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return flood_elevations.clause(lat, lon, r.get("parcel.gross_acres")) or None


def wave_action_line(r: dict) -> str | None:
    """FEMA's Limit of Moderate Wave Action near the parcel (wave_action.py over data/water/wave_action.json.gz, from
    FEMA's National Flood Hazard Layer; read at render time from location.lat, location.lon and parcel.gross_acres): how
    far the line FEMA draws on a coastal flood map runs from the centroid, whether it lies within the parcel's reach,
    and, within 250 m, which side the centroid is on. The seaward side faces the VE zone, and the AE ground between the
    line and the VE zone is a Coastal A Zone. The side is read from FEMA's zones either side of the line, not surveyed.
    Silent with no line within a mile."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return wave_action.clause(lat, lon, r.get("parcel.gross_acres")) or None


def flood_map_changes_line(r: dict) -> str | None:
    """FEMA's letters of map change near the parcel (flood_map_changes.py over data/water/flood_map_changes.json, from
    FEMA's National Flood Hazard Layer; read at render time from location.lat, location.lon and parcel.gross_acres):
    the letters of map amendment and of map revision based on fill within the parcel's reach (1 km, or half the diagonal
    of a square of its gross acreage) counted by FEMA's outcome, the nearest named with its revalidation status, and a
    LOMR area holding the centroid. Each letter is FEMA's determination for the structure or lot it names, never for
    this parcel. Silent with no letter within a mile and no revision area."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return flood_map_changes.clause(lat, lon, r.get("parcel.gross_acres")) or None


def project_line(r: dict) -> str | None:
    """The nearest TxDOT project and how far away it lies
    (parcel.txdot_project, parcel.txdot_project_m). Silent where none was
    stamped."""
    m = _num(r.get("parcel.txdot_project_m"))
    if m is None:
        return None
    label = r.get("parcel.txdot_project") or "TxDOT project"
    return f"{label} — {m / MI:,.1f} mi away"


def growth_line(r: dict) -> str | None:
    """Growth around the parcel: homes permitted per 1,000 people in the
    county, lots under 2 ac within a mile and how many sold lately, the
    county's population change 2020–24, jobs per square mile in the tract,
    area income, the growth score and the roll clause. Census PEP and LODES,
    not a demand forecast. Silent where none was stamped."""
    g = _num(r.get("parcel.growth_score"))
    g5 = _num(r.get("parcel.county_growth_5yr_pct"))
    jobs = _num(r.get("parcel.tract_jobs_per_sqmi"))
    pop = _num(r.get("parcel.county_pop_2024"))
    inc = _num(r.get("parcel.area_income"))
    lots, new_lots = _num(r.get("parcel.lots_1mi")), _num(r.get("parcel.new_lots_1mi"))
    permits = _num(r.get("parcel.county_permits_per_1k"))
    if g is None and g5 is None and jobs is None and lots is None and permits is None:
        return None
    bits = []
    if permits is not None:
        # build_permits: Census BPS units permitted in the county's latest
        # surveyed year per 1,000 residents; absent where no place issues permits
        bits.append(f"{permits:g} homes permitted per 1,000 people (county, latest year)")
    if lots is not None:
        # activity_bulk: lots under two acres within a mile, from the roll's
        # own acreage; sales counted only where the roll carries real tenure
        bits.append(f"{lots:,.0f} lot{'' if lots == 1 else 's'} under 2 ac within a mile" +
                    (f" ({new_lots:,.0f} sold in the last 3 yrs)" if new_lots is not None else ""))
    if g5 is not None:
        bits.append(f"county {g5:+.1f}% 2020–24" + (f" ({pop:,.0f} people)" if pop else ""))
    # (county_pop_2024 is no longer stamped — a county constant on 12M records
    # is 400 MB of disk — so the population shows only on older stamps)
    if jobs is not None:
        bits.append(f"{jobs:,.0f} jobs/sq mi in the tract")
    if inc is not None:
        # growth_bulk: the census tract's ACS 5-year median household income (B19013), where the line said it with no
        # owner beside the tract's jobs, and would have said the Census's top code, 250,001, as dollars; the housing
        # line gives the later survey's with its margin (2026-12-19)
        bits.append("the tract's median household income "
                    + ("$250,000 or more" if inc >= 250001 else f"${inc:,.0f}") + " (ACS 5-year)")
    if g is not None:
        bits.append(f"growth {g:.0f}/100")
    roll = roll_clause(r)
    if roll:
        bits.append(roll)
    return " · ".join(bits) + " — Census PEP and LODES, not a demand forecast"


def roll_clause(r: dict) -> str | None:
    """What the appraisal roll did between two StratMap vintages (roll_diff):
    this account new or changed hands, new accounts within a mile, the share
    of neighbours that changed hands. A roll change is a sale, a death, a deed
    into a trust or a corrected spelling, so it is said as the roll's fact."""
    prev = r.get("parcel.roll_prev")
    if not prev:
        return None
    bits = []
    if r.get("parcel.roll_new"):
        bits.append("new account on the roll")
    elif r.get("parcel.roll_owner_changed"):
        bits.append("changed hands on the roll")
    ap = _num(r.get("parcel.roll_acres_prev"))
    if ap is not None:
        bits.append(f"was {ap:,.1f} ac")
    n1 = _num(r.get("parcel.roll_new_1mi"))
    if n1 is not None and n1 > 0:
        bits.append(f"{n1:,.0f} new accounts within a mile")
    tp = _num(r.get("parcel.roll_turnover_1mi_pct"))
    if tp is not None:
        bits.append(f"{tp:g}% of neighbours changed hands")
    return f"since the {prev} roll: " + (", ".join(bits) if bits else "no change here or within a mile") + " (StratMap vintages, not sales)"


def incentives_line(r: dict) -> str | None:
    """Place-based designations (incentives_bulk). Only a designation is a
    line; "NONE" (checked, outside) says nothing rather than "no incentives",
    because the state and local programs this pass does not read still exist."""
    oz = r.get("parcel.opportunity_zone")
    if not oz or str(oz).upper() == "NONE":
        return None
    return (f"Opportunity Zone ({oz}) — 2018 designation of the census tract; capital-gains "
            f"deferral for a qualified opportunity fund investing here, not a grant")


def habitat_line(r: dict) -> str | None:
    """USFWS critical habitat over the parcel (designations_bulk): a Section 7
    consultation where there is a federal nexus, Section 9 take rules where
    there is not — permitting time, not a bar on ownership."""
    hb = r.get("parcel.critical_habitat")
    if not hb:
        return None
    return (f"designated critical habitat: {hb} — ESA Section 7 consultation with a federal nexus "
            f"(a 404 permit, federal money), Section 9 take rules without one; time and survey cost, not a bar — USFWS")


def _district_part(gcd: str, r: dict) -> list[str]:
    """One district's part of the groundwater line: that it permits wells, and its clauses. TCEQ's layer stamps a
    parcel inside two districts "Edwards Aquifer Authority / Medina County GCD", and each clause took the pair for
    one name: it matched the first district alone, and the other's orders, fees, law, production, permits and
    replies went unsaid (2026-12-20). Each district now gets its own part."""
    bits = []
    # A DISTRICT AN ENABLING ACT REPLACED (gcdnames: SUCCEEDS on TCEQ's layer). A parcel stamped before the change
    # names the dissolved district, whose rules are not its successor's; the successor's line says what it took over
    # from and that whatever was read under the earlier name is not read as its own.
    _gone = gcdnames.succeeded_by(gcd)
    if _gone:
        bits.append(f"{gcd} was dissolved under {_gone.get('successor_act') or 'a later act'} "
                    f"({_gone.get('successor_established') or 'undated'}), and {_gone.get('successor')} succeeded it and "
                    f"permits wells (TCEQ's district layer) — the parcel's district was stamped before the change, and "
                    f"the dissolved district's rules are not read as its successor's")
    else:
        bits.append(f"{gcd} permits wells")
        _suc = gcdnames.succeeds(gcd)
        if _suc:
            _old = (_suc.get("names") or ["an earlier district"])[0]
            bits.append(f"it succeeded {_old} ({_suc.get('enabling_act') or 'its act unrecorded'}, "
                        f"{_suc.get('established') or 'undated'}) under {_suc.get('successor_act') or 'a later act'} "
                        f"({_suc.get('successor_established') or 'undated'}), as TCEQ's district layer records; rules read "
                        f"under {_old}'s name are not read as {gcd}'s, whose own rules have not been read here")
        # WHETHER YOU CAN APPLY AT ALL, before any question of how much. A
        # district's per-acre rules answer "how much"; a temporary board order
        # can close the application window entirely while those rules still
        # read open, and that is the more urgent fact for a buyer.
        _ord = districtorders.clause(gcd)
        if _ord:
            bits.append(_ord)
        # AND WHAT THE WATER COSTS once you may apply. The rulebook usually says
        # only that a production fee exists and that the board sets it; the
        # figure lives in a separately adopted fee schedule, and where the
        # district publishes one it has been read. A rate is not a bill and a
        # penalty for overproduction is not the price of permitted water; the
        # clause keeps both distinctions.
        _fee = providercosts.district_clause(gcd) or districtfees.clause(gcd)
        if _fee:
            bits.append(_fee)
        # AND THE PRODUCTION FEE THE DISTRICT'S OWN RULES STATE, as a person read it (oilfieldsupply.production_clause),
        # wherever nothing above spoke of production: no schedule of the district's is held (Lost Pines, Neches and
        # Trinity Valleys, Rusk County), or what is held prices only an application (Guadalupe County).
        _rfee = oilfieldsupply.production_clause(gcd)
        if _rfee and "production" not in (_fee or ""):
            bits.append(_rfee)
        # AND WHAT THE LEGISLATURE LETS IT DO AT ALL (districtlaws.py): the limits its enabling law, a chapter of the
        # Special District Local Laws Code, sets on its tax and its fees, whether it may sell or supply water or take
        # land, and what the chapter says of the Railroad Commission — limits, never what the district charges.
        _law = districtlaws.clause(gcd)
        if _law:
            bits.append(_law)
        # AND WHAT THE DISTRICT ITSELF SAYS WAS PUMPED, where it publishes it
        # (districtproduction.py): the reported total beside the permitted
        # total in the district's own report, year by year — a district-wide
        # figure, never this parcel's share.
        _prod = districtproduction.clause(gcd, r.get("parcel.county"))
        if _prod:
            bits.append(_prod.lstrip("; "))
        # AND WHAT THE DISTRICT HAS ALREADY PERMITTED, where it answered a records request with its permit register
        # (permitregisters.py over data/water/district_permit_registers/): the permits with a volume and what they
        # allow, by aquifer and by use where the store states those sums, and only sums it states — what may be
        # produced, never what was pumped and never this parcel's water; no holder is named.
        _reg = permitregisters.clause(gcd)
        if _reg:
            bits.append(_reg)
        # AND WHAT THE DISTRICT'S OWN OFFICE SAYS ITS PERMITTED WELLS USED, where it answered a records request with a
        # printed report (replyproduction.py over data/water/district_reply_production.yaml, read by a person): the
        # latest year's non-exempt total and its aquifers as printed, and the run of totals — never this parcel's water.
        _rep = replyproduction.clause(gcd, r.get("parcel.county"))
        if _rep:
            bits.append(_rep)
        # AND THE UNIT THE ALLOWANCE ATTACHES TO, where the district publishes
        # its production units (districtunits.py: North Plains GCD's GPUs) —
        # the unit under the centroid, its acreage, and the unit's own ceiling
        # under the rule as adopted; never a permit, a volume pumped, or water
        # available to a new project.
        _unit = districtunits.unit_clause(gcd, r.get("location.lat"), r.get("location.lon"))
        if _unit:
            bits.append(_unit.lstrip("; "))
    return bits


def _parts(v) -> list[str]:
    """The names a stamp joins: TCEQ's and TWDB's layers can place two districts or two aquifers at one point, and
    the stamp joins them with a spaced slash, "Edwards / Trinity", where one name read as one (2026-12-20)."""
    return [x.strip() for x in str(v or "").split(" / ") if x.strip()]


def _names_said(xs: list[str]) -> str:
    return ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else (xs[0] if xs else "")


def groundwater_line(r: dict) -> str | None:
    """The water under the parcel (designations_bulk): the district that
    permits wells, the major aquifer, the TCEQ Edwards zone, the PGMA. After the
    district's fee schedule, its enabling law where the Special District Local
    Laws Code holds one (districtlaws.py over data/water/district_enabling_laws.json):
    the chapter, then each limit it sets with its section — the most the
    district may tax per $100 of valuation, or that it may levy no tax; the most
    a production or export fee may be; that it may appear before the Railroad
    Commission on an injection well application, or that wells the Commission
    permits are outside its rules; that it may not sell or supply water; that it
    has no power of eminent domain — the Legislature's limits, not what the
    district charges or levies. Silent for a district with no chapter in the
    code and on anything the chapter does not state."""
    gcd, aq = r.get("parcel.gcd"), r.get("parcel.major_aquifer")
    if gcd is None and aq is None:
        return None
    bits = []
    ds = _parts(gcd) if gcd and str(gcd).upper() != "NONE" else []
    if len(ds) > 1:
        bits.append(f"TCEQ's district layer places the parcel inside {({2: 'two', 3: 'three'}).get(len(ds), len(ds))} "
                    f"districts, {_names_said(ds)}, each with its own rules")
    for _d in ds:
        bits += _district_part(_d, r)
    if gcd and not ds:
        bits.append("no groundwater district at the parcel's centroid — wells under the rule of capture, no permit")
    if aq and str(aq).upper() != "NONE":
        bits.append(f"{_names_said(_parts(aq))} aquifer" + ("s" if len(_parts(aq)) > 1 else ""))
    elif aq:
        bits.append("outside every major aquifer")
    if r.get("parcel.edwards_zone"):
        bits.append(f"{r['parcel.edwards_zone']} (30 TAC ch. 213)" + edwardsplan.clause(r))
    if r.get("parcel.pgma"):
        bits.append(f"{gcdnames.pgma_name(r['parcel.pgma'])} — TCEQ priority groundwater management area")
    # the setting, from gwcontext_bulk: at the surface or buried, the minor
    # aquifer beside it, who plans for it, and whether TWDB maps brackish
    # water in the aquifer somewhere beneath
    zone = r.get("parcel.aquifer_zone")
    if zone and str(zone).upper() != "NONE":
        z = str(zone)
        if "downdip" in z and "outcrop" not in z:
            bits.append(f"on the aquifer's downdip ({z}) — buried under younger rock, confined and deeper to reach")
        elif "outcrop" in z and "downdip" not in z:
            bits.append(f"on the aquifer's outcrop ({z}) — the aquifer at the surface, recharging where it rains")
        else:
            bits.append(f"aquifer zone {z}")
    minor = r.get("parcel.minor_aquifer")
    if minor and str(minor).upper() != "NONE":
        mz = r.get("parcel.minor_aquifer_zone")
        mzs = "; ".join(_parts(mz)) if mz and str(mz).upper() != "NONE" else ""
        bits.append(f"minor aquifer{'s' if len(_parts(minor)) > 1 else ''} {_names_said(_parts(minor))}"
                    + (f" ({mzs})" if mzs else ""))
    gma = r.get("parcel.gma")
    if gma and str(gma).upper() != "NONE":
        bits.append(f"Groundwater Management Area {gma} plans the desired future conditions here")
    brack = r.get("parcel.brackish_aquifer")
    if brack and str(brack).upper() != "NONE":
        bits.append(f"TWDB maps brackish water in the {brack} somewhere within this extent (BRACS) — the nearest measured TDS is the evidence line's, not this")
    # AND WHERE THERE IS NO ADOPTED CONDITION BECAUSE AN AUTHORITY IS EXEMT from
    # joint planning, what governs instead. The Edwards Aquifer Authority's eight
    # counties have no desired future condition for the Edwards at all; they have
    # a statutory pool of rights and a critical-period programme that cuts an
    # authorised volume in drought, which is the part a permit figure alone hides.
    _eaa = eaaprogram.clause(r.get("parcel.county"), gcd)
    return (" · ".join(bits) + " — TWDB and TCEQ boundaries; yield is a driller's question"
            + _eaa)


# EPA drinking-water standards the evidence line compares against, read from
# epa.gov (NPDWR and the secondary standards page) on 2026-09-15; Texas adopts
# them at 30 TAC §290.104–.105 and §290.118. A primary MCL is enforceable for
# public systems; a secondary standard is a taste, odour or staining guide.
# Neither applies to a private well by law, which is why the line says
# "above" and never "unsafe".
GW_STANDARDS = {
    "parcel.gw_arsenic_ugl": (10.0, "EPA MCL 10 µg/L"), "parcel.gw_nitrate_n_mgl": (10.0, "EPA MCL 10 mg/L as N"),
    "parcel.gw_fluoride_mgl": (4.0, "EPA MCL 4.0 mg/L"), "parcel.gw_uranium_ugl": (30.0, "EPA MCL 30 µg/L"),
    "parcel.gw_radium_pcil": (5.0, "EPA MCL 5 pCi/L"),
    "parcel.gw_tds_mgl": (500.0, "EPA secondary standard 500 mg/L"), "parcel.gw_chloride_mgl": (250.0, "EPA secondary standard 250 mg/L"),
}
GW_ANALYTES = (("parcel.gw_tds_mgl", "parcel.gw_tds_date", "TDS", "mg/L", "tds"),
               ("parcel.gw_chloride_mgl", "parcel.gw_chloride_date", "chloride", "mg/L", "chloride"),
               ("parcel.gw_nitrate_n_mgl", "parcel.gw_nitrate_date", "nitrate", "mg/L as N", "nitrate_n"),
               ("parcel.gw_arsenic_ugl", "parcel.gw_arsenic_date", "arsenic", "µg/L", "arsenic"),
               ("parcel.gw_fluoride_mgl", "parcel.gw_fluoride_date", "fluoride", "mg/L", "fluoride"),
               ("parcel.gw_uranium_ugl", "parcel.gw_uranium_date", "uranium", "µg/L", "uranium"),
               ("parcel.gw_radium_pcil", "parcel.gw_radium_date", "radium", "pCi/L", "radium"))


def _gw_num(v, digits=1) -> str:
    """A groundwater number with its trailing zeros trimmed — but only the
    ones after a decimal point. Stripping "0" off a whole number printed at
    zero digits turned 30 ft into 3 ft and 0 ft into nothing at all, and
    7.9% of the GWDB's stored water levels round to a multiple of ten, so
    that was one site line in twelve stating a depth ten times too shallow."""
    v = float(v)
    s = f"{v:,.0f}" if v >= 100 else f"{v:,.{digits}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def groundwater_evidence_line(r: dict) -> str | None:
    """What the nearest TWDB observation wells measured (gwdb_bulk): depth to
    water and its trend, one sample's chemistry against EPA's standards, a
    pump test's yield, how each cited well was built (screened or open
    intervals, blank casing, diameter — gwdbwell.py) and the driller's log
    at the measured well. Every clause names the
    distance, the aquifer match and the date, because the evidence is nearby,
    dated and not this parcel's."""
    if r.get("parcel.gw_checked_m") is None:
        return None
    vintage = r.get("parcel.gw_source_vintage") or ""
    if r.get("parcel.gw_evidence") in (None, "none") and r.get("parcel.gw_yield_gpm") is None:
        # measured from the centroid: on a large tract an observation well can sit inside the outline and still be farther
        # than this from its centre, so the line says where it measured from
        return ("no TWDB observation well within 2 mi of the tract's centre point — no public water-level or chemistry evidence there, "
                f"which is not evidence about the water (TWDB GWDB{' ' + vintage if vintage else ''})")
    bits = []
    lv = r.get("parcel.gw_level_ft")
    if lv is not None:
        same = r.get("parcel.gw_level_same_aquifer")
        aq = r.get("parcel.gw_level_aquifer") or "aquifer not assigned"
        where = f"{_dist(float(r.get('parcel.gw_level_well_m') or 0))} away, " + (f"same aquifer ({aq})" if same else f"a DIFFERENT aquifer ({aq}) — weaker evidence")
        s = f"water stood {_gw_num(lv, 0)} ft below land surface on {r.get('parcel.gw_level_date') or 'an unstated date'}"
        if r.get("parcel.gw_level_method"):
            s += f" ({str(r['parcel.gw_level_method']).lower()})"
        s += f" in the nearest measured well {where}"
        tr = r.get("parcel.gw_level_trend_ft_yr")
        if tr is not None:
            n, yrs, frm = r.get("parcel.gw_level_trend_n"), r.get("parcel.gw_level_trend_years"), r.get("parcel.gw_level_trend_from")
            way = "falling" if float(tr) > 0.05 else "rising" if float(tr) < -0.05 else "about level"
            s += f"; there the water level has been {way}, {abs(float(tr)):.1f} ft/yr"
            if n is not None and yrs is not None and frm is not None:
                s += f" over {int(frm)}–{int(frm) + int(yrs)} ({int(n)} annual medians)"
        else:
            s += "; too few years of readings there for a trend"
        s += gwdbwell.clause(r.get("parcel.gw_level_well"), "that well")
        s += gwdbwell.log_clause(r.get("parcel.gw_level_well"), "that well")
        s += gwdbtest.clause(r.get("parcel.gw_level_well"), "that well")
        bits.append(s)
    if r.get("parcel.gw_quality_well") is not None:
        same = r.get("parcel.gw_quality_same_aquifer")
        aq = r.get("parcel.gw_quality_aquifer") or "aquifer not assigned"
        censored = set((r.get("parcel.gw_quality_censored") or "").split(","))
        parts, dates, flags = [], set(), []
        for fv, fd, name, unit, key in GW_ANALYTES:
            v = r.get(fv)
            if v is None:
                continue
            dates.add(str(r.get(fd) or "")[:4])
            if key in censored:
                parts.append(f"{name} below the {_gw_num(v, 3)} {unit} reporting limit")
                continue
            parts.append(f"{name} {_gw_num(v)} {unit}" + (f" ({r['parcel.gw_radium_basis']})" if key == "radium" and r.get("parcel.gw_radium_basis") not in (None, "226+228") else ""))
            lim = GW_STANDARDS.get(fv)
            if lim and float(v) > lim[0]:
                flags.append(f"{name} above the {lim[1]}")
        if parts:
            when = ", ".join(sorted(d for d in dates if d))
            s = (f"a sample from the nearest sampled well {_dist(float(r.get('parcel.gw_quality_well_m') or 0))} away, "
                 + (f"same aquifer ({aq})" if same else f"a DIFFERENT aquifer ({aq})") + f" held {'; '.join(parts)} (sampled {when})")
            if flags:
                s += " — " + "; ".join(flags)
            if r.get("parcel.gw_quality_well") != r.get("parcel.gw_level_well"):
                s += gwdbwell.clause(r.get("parcel.gw_quality_well"), "the sampled well")
            # HARDNESS AND SULFATE ARE THE TWO TWDB MEASURES MOST, and neither
            # had a parcel field. They and the rest of the panel come from the
            # store at render time (gwdbchem.py), off the well number already
            # stamped, so no county file had to be rewritten to say them.
            s += gwdbchem.clause(r.get("parcel.gw_quality_well"), "the sampled well")
            bits.append(s)
    y = r.get("parcel.gw_yield_gpm")
    if y is not None:
        # Not every GWDB well test is a pumping test: most are jetted, bailed
        # or estimated figures, and calling them all pump tests overstates
        # each one. The stamped values are matched back to their own row for
        # the recorded type (gwdbtest.py); where they do not pin one type the
        # line says so instead of picking one.
        dd, hrs = r.get("parcel.gw_yield_drawdown_ft"), r.get("parcel.gw_yield_hours")
        s = (f"a well test {_dist(float(r.get('parcel.gw_yield_well_m') or 0))} away reported "
             f"{'at least ' if r.get('parcel.gw_yield_at_least') else ''}{_gw_num(y, 0)} gpm")
        if r.get("parcel.gw_yield_date"):
            s += f" ({str(r['parcel.gw_yield_date'])[:4]})"
        if dd is not None:
            s += f", {_gw_num(dd, 0)} ft drawdown"
        if hrs is not None:
            s += f" over {_gw_num(hrs, 1)} h"
        s += gwdbtest.stamped_clause(gwdbtest.type_of(r.get("parcel.gw_yield_date"), y, dd, hrs))
        bits.append(s)
    elif bits:
        cc = gwdbtest.county_clause(r.get("parcel.county"), r.get("parcel.gw_level_aquifer") or r.get("parcel.major_aquifer"))
        if cc:
            bits.append(cc.lstrip("; "))
    if not bits:
        return None
    # a vintage the record lacks is left out, as the line above does, where it read "TWDB GWDB , well" (2026-12-19)
    gwdb = f"TWDB GWDB {vintage}" if vintage else "TWDB GWDB"
    return " · ".join(bits) + (f" — nearby wells, not this parcel; {gwdb}, well locations unverified by TWDB; "
                               "standards are EPA's for public systems, none applies to a private well by law")


def aquifer_condition_line(r: dict) -> str | None:
    """What every fitted TWDB observation well in the county has measured the
    water level doing (aquifercondition.py over data/water/gw_levels_county.json,
    read at render time from parcel.county and the parcel's aquifer names).

    A DIFFERENT SCALE FROM THE LINE ABOVE, which is why it is a separate line.
    The evidence line reports the single nearest well within two miles. This one
    reports the county's whole fitted population, in the aquifer mapped under
    this parcel where one matches, and it still speaks where no well is within
    two miles at all — the case where the evidence line has nothing to say and a
    buyer still needs to know whether the aquifer here is going down.

    The quantity is depth below land surface, so a growing number is a FALLING
    level, and the line says the direction in words rather than leaving a reader
    to infer it from a sign. Measured wells only: never a permitted amount, a
    desired future condition, a modelled yield or a forecast for a new well."""
    cty = r.get("parcel.county")
    if not cty:
        return None
    aqs = " / ".join(str(r.get(k) or "") for k in ("parcel.major_aquifer", "parcel.minor_aquifer") if r.get(k))
    return aquifercondition.line(str(cty), aqs)


def protected_line(r: dict) -> str | None:
    """PAD-US over the parcel (designations_bulk): inside public land, under a
    conservation easement, inside a proclamation boundary, or next to a park."""
    name, kind = r.get("parcel.protected_area"), r.get("parcel.protected_area_kind")
    typ, dist = r.get("parcel.protected_area_type"), _num(r.get("parcel.protected_area_m"))
    if not name:
        return None
    what = f"{name}" + (f" ({typ})" if typ else "")
    if kind == "fee":
        return f"inside {what} — public land, not for sale — PAD-US"
    if kind == "easement":
        return f"under {what} — private ground whose development right was sold; the buyer inherits the restriction — PAD-US"
    if kind == "designation":
        return f"inside {what} — a management designation, usually on public land — PAD-US"
    if kind == "proclamation":
        return f"inside the {what} — a proclamation boundary that holds private inholdings; says nothing about this parcel's title — PAD-US"
    if kind:
        return f"inside {what} — PAD-US"
    if dist is not None:
        return f"{what} {_m(dist)} away — public land next door — PAD-US"
    return None


def air_line(r: dict) -> str | None:
    """EPA nonattainment (designations_bulk). Inside one, a new MAJOR source
    needs offsets and LAER under nonattainment NSR; whether that applies is
    the project's own emissions, which nothing here knows. Checked-and-outside
    ("NONE") is said, because attainment is the fact a permit engineer wants."""
    a = r.get("parcel.nonattainment")
    if a is None:
        return None
    if str(a).upper() == "NONE":
        return "in attainment for every NAAQS — EPA Green Book; no nonattainment NSR offsets here"
    return (f"{a} nonattainment — a new major source needs emission offsets and LAER; "
            f"a permitting cost set by the project's own emissions, not a prohibition")


def power_line(r: dict) -> str | None:
    """Who serves the meter (designations_bulk, HIFLD territories) and how close
    the wires are (grid_bulk). Proximity is not hosting capacity, and a
    territory is not a rate — the sentence says both."""
    hv_m, hv_kv = _num(r.get("parcel.grid_hv_m")), volts(r.get("parcel.grid_hv_kv"))
    any_m, any_kv = _num(r.get("parcel.grid_line_m")), volts(r.get("parcel.grid_line_kv"))
    sub = _num(r.get("parcel.substation_m"))
    util, kind = r.get("parcel.electric_utility"), r.get("parcel.electric_utility_type")
    grid = not (hv_m is None and any_m is None and sub is None)
    wm = _num(r.get("parcel.wind_project_m"))
    if (not grid and util is None and wm is None and r.get("parcel.solar_project_m") is None
            and r.get("parcel.plant_checked_m") is None and r.get("parcel.ercot_queue_mw") is None):
        return None
    bits = []
    if util is not None:
        if str(util).upper() == "NONE":
            bits.append("no retail electric territory mapped here — HIFLD's layer omits AEP Texas")
        else:
            # EIA-861 writes "not available" where it has no value, and that
            # string used to render as though it were a utility type.
            k = elecprovider._null(kind)
            bits.append(f"utility: {util}" + (f" ({k})" if k else ""))
    if grid:
        if hv_m is not None and (hv_kv or 0) >= 100:
            s = f"{hv_kv:,.0f}-kV transmission {hv_m / MI:,.1f} mi"
        elif any_m is not None:
            s = (f"distribution only — {any_kv:,.0f} kV {_m(any_m)}" if any_kv
                 else f"line {_m(any_m)}, voltage unknown")
        else:
            s = "no line within reach"
        if sub is not None:
            s += f" · substation {sub / MI:,.1f} mi"
        bits.append(s)
    tail = " — proximity, not hosting capacity" if grid else " — a service territory, not a rate or a capacity"
    pm = _num(r.get("parcel.plant_m"))
    if pm is not None:
        # energy_bulk (EIA-860): the nearest operating plant — where a
        # transmission connection already exists, which says nothing about room
        tech = r.get("parcel.plant_tech") or "power"
        pmw = _num(r.get("parcel.plant_mw"))
        ret = _num(r.get("parcel.plant_retire"))
        bits.append(f"{r.get('parcel.plant_name') or 'a plant'} ({tech}" + (f", {pmw:,.0f} MW" if pmw else "") + ")"
                    + f" {pm / MI:,.1f} mi" + (f", retiring {ret:.0f}" if ret else "") + " — EIA-860; a connection exists there, not room on it")
    elif r.get("parcel.plant_checked_m") is not None:
        bits.append("no operating power plant within 25 km (EIA-860)")
    ppm = _num(r.get("parcel.plant_proposed_m"))
    if ppm is not None:
        ppmw = _num(r.get("parcel.plant_proposed_mw"))
        bits.append(f"{r.get('parcel.plant_proposed') or 'a plant'}" + (f" ({ppmw:,.0f} MW)" if ppmw else "")
                    + f" proposed {ppm / MI:,.1f} mi — told to EIA, not built")
    qmw = _num(r.get("parcel.ercot_queue_mw"))
    if qmw is not None:
        # energy_bulk (ERCOT GIS report): the county's interconnection queue,
        # by county because ERCOT locates a project by its substation, not a coordinate
        qia = _num(r.get("parcel.ercot_queue_ia_mw"))
        qn = _num(r.get("parcel.ercot_queue_n"))
        if qmw > 0:
            # one project is one, and a count or a figure the record lacks is left out, where they read "1 projects",
            # "0 projects" and "0 MW with a signed agreement" (2026-12-19)
            n_said = "" if qn is None else f" in {qn:,.0f} project{'' if qn == 1 else 's'}"
            ia_said = "" if qia is None else f", {qia:,.0f} MW with a signed agreement"
            bits.append(f"ERCOT queue in the county: {qmw:,.0f} MW{n_said}{ia_said}"
                        + (f" — largest {r['parcel.ercot_queue_top']}" if r.get("parcel.ercot_queue_top") else "")
                        + f" ({r.get('parcel.ercot_queue_asof') or 'ERCOT'}; a queue is a request, not a build)")
        else:
            bits.append(f"nothing queued with ERCOT in the county ({r.get('parcel.ercot_queue_asof') or 'ERCOT'})")
    if wm is not None:
        mw = _num(r.get("parcel.wind_project_mw"))
        n = _num(r.get("parcel.turbines_5km"))
        bits.append(f"{r.get('parcel.wind_project') or 'a wind project'}" + (f" ({mw:,.0f} MW)" if mw else "")
                    + f" {wm / MI:,.1f} mi" + (f", {n:,.0f} turbines within 5 km" if n and n > 1 else "")
                    + " — USWTDB; a neighbour's turbines, not a lease offer")
    sm = _num(r.get("parcel.solar_project_m"))
    if sm is not None:
        smw = _num(r.get("parcel.solar_project_mw"))
        bits.append(f"{r.get('parcel.solar_project') or 'a solar project'}" + (f" ({smw:,.0f} MW ac)" if smw else "")
                    + f" {sm / MI:,.1f} mi — USPVDB; an interconnection that exists, not this site's resource")
    up = upgrade_clause(r)
    if up:
        bits.append(up)
    # Who the utility IS, and the four things no territory map carries.
    who = elecprovider.clause(r, terse=True)
    return " · ".join(bits) + tail + (f". {who}" if who else "")


def upgrade_clause(r: dict) -> str | None:
    """The planned transmission project nearest the parcel (ERCOT TPIT)."""
    asof = r.get("parcel.grid_upgrade_asof")
    if not asof:
        return None
    m = _num(r.get("parcel.grid_upgrade_m"))
    if m is None:
        return f"no planned ERCOT transmission project within 15 mi (TPIT {asof})"
    n = _num(r.get("parcel.grid_upgrades_10mi"))
    # a project the plan gives no name is said so, where it read "planned: None" (2026-12-19)
    what = r.get("parcel.grid_upgrade") or "an unnamed project"
    return (f"planned: {what} {_dist(m)} away" + (f"; {n:,.0f} project terminals within 10 mi" if n and n >= 2 else "")
            + f" (ERCOT TPIT {asof})")


def fiber_line(r: dict) -> str | None:
    """A fiber provider in the parcel's census block, or the nearest block
    with one (fiber_bulk, FCC Form 477 June 2021). A block is served when one
    location in it is, so the sentence says "in this block" and never "at this
    parcel", and says the filing's date."""
    chk = _num(r.get("parcel.fiber_checked_m"))
    d = _num(r.get("parcel.fiber_m"))
    if chk is None and d is None:
        return None
    src = "FCC Form 477, June 2021 (the last block-level filing)"
    if d is None:
        assert chk is not None  # the guard above returned when both were missing
        return f"no fiber-served census block within {chk / 1000:,.0f} km — {src}; a long-haul route would not show here"
    prov, n = r.get("parcel.fiber_provider"), _num(r.get("parcel.fiber_providers"))
    who = (prov or "a provider") + (f" and {n - 1:,.0f} more" if n and n > 1 else "")
    down, up = _num(r.get("parcel.fiber_down_mbps")), _num(r.get("parcel.fiber_up_mbps"))
    speed = f" (up to {down:,.0f}/{up:,.0f} Mbps advertised)" if down and up else (f" (up to {down:,.0f} Mbps advertised)" if down else "")
    biz = ", business service reported" if r.get("parcel.fiber_business") else ""
    if d <= 0:
        return (f"{who} report{'s' if not (n and n > 1) else ''} fiber to the premises in this census block{speed}{biz} — {src}; "
                "a block counts as served if one location in it is: a carrier in the block, not a drop at this parcel")
    return (f"no fiber reported in this block; the nearest fiber-served block is {d / 1000:,.1f} km ({who}{speed}) — {src}; "
            "an extension is a construction quote, not a fact")


def freight_clause(r: dict) -> str:
    """The nearest intermodal rail terminal and port terminal (services_bulk,
    NHS intermodal connectors): where freight changes mode, straight-line."""
    bits = []
    im, pm = _num(r.get("parcel.intermodal_m")), _num(r.get("parcel.port_m"))
    if im is not None:
        bits.append(f"intermodal terminal {r.get('parcel.intermodal') or 'unnamed'} {_miles(im)}")
    if pm is not None:
        bits.append(f"port terminal {r.get('parcel.port') or 'unnamed'} {_miles(pm)}")
    return (" · " + " · ".join(bits) + " — NHS intermodal connectors, straight-line") if bits else ""


def bridges_line(r: dict) -> str | None:
    """Posted, closed and low-clearance structures near the way out (NBI via
    services_bulk).

    The honest shape of this fact matters more than the fact. NBI publishes a
    POINT for each structure, not a network, so ACRE can say a posted bridge is
    1.2 km away and can never say a truck must cross it. What lifts it toward
    evidence is the name: when the structure carries a road named the same as
    this parcel's own nearest mapped road, the two records are probably about
    the same asphalt — and the sentence still calls that a name match.
    """
    m = _num(r.get("parcel.bridge_posted_m"))
    lc = _num(r.get("parcel.bridge_low_clear_m"))
    if m is None and lc is None:
        # services_bulk always writes hospital_m (its radius is 100 miles, and
        # every Texas parcel has a hospital inside it), so hospital_m present
        # with no bridge fields means the pass RAN and found nothing — which is
        # a finding, and different from the pass never having run. At a bare
        # point pointsite.py stamps the reach it searched, which says the same.
        return ("no posted, closed or low-clearance structure within 5 mi of the centroid — FHWA National Bridge "
                "Inventory"
                if r.get("parcel.hospital_m") is not None or r.get("parcel.bridge_checked_m") is not None else None)
    bits = []
    if m is not None:
        name = r.get("parcel.bridge_posted") or "unnamed structure"
        status = (r.get("parcel.bridge_posted_status") or "posted").upper()
        tons = _num(r.get("parcel.bridge_posted_tons_us"))
        limit = f", rated {tons:,.0f} US tons" if tons else ""
        dist = _dist(m)
        bits.append(f"{name} {dist} — {status}{limit}")
        n = _num(r.get("parcel.bridges_posted_5mi"))
        if n and n > 1:
            bits.append(f"{n:,.0f} posted or closed structures within 5 mi")
        if r.get("parcel.bridge_on_road"):
            carries = r.get("parcel.bridge_posted_carries") or "the same road"
            bits.append(f"it carries {carries}, which is what this parcel's nearest mapped road is called")
    if lc is not None:
        ft = _num(r.get("parcel.bridge_low_clear_ft"))
        head = f"{ft:,.1f} ft" if ft else "a coded restriction"
        bits.append(f"lowest headroom nearby {head} ({r.get('parcel.bridge_low_clear') or 'unnamed structure'})")
    tail = ("a point near this tract, not a proven route: NBI gives structures, not a "
            "road network, so neither a posted bridge nor its absence says what a truck "
            "must cross")
    return " · ".join(bits) + " — " + tail


def crossings_line(r: dict) -> str | None:
    """The nearest OPEN AT-GRADE highway-rail crossing (FRA Form 71 via
    services_bulk).

    Three facts live in one crossing and they are not interchangeable. A
    PRIVATE crossing is not a public right — it exists by agreement with the
    railroad, and a tract that reaches the road network only across one has an
    access question a buyer wants before a title company raises it. A PASSIVE
    crossing, crossbucks and nothing else, is the one a development can be made
    to upgrade, and signals are not cheap. Trains per day is simply how long the
    road is shut. Grade-separated crossings are absent from the layer because
    they constrain nothing; closed ones are absent because they are not there.
    """
    m = _num(r.get("parcel.rail_xing_m"))
    if m is None:
        # services_bulk always writes hospital_m, so its presence with no
        # crossing means the pass RAN and found none within three miles.
        return ("no open at-grade rail crossing within 3 mi of the centroid — FRA Crossing Inventory"
                if r.get("parcel.hospital_m") is not None else None)
    name = r.get("parcel.rail_xing") or "unnamed crossing"
    dist = _dist(m)
    bits = [f"{name} {dist}"]
    access = r.get("parcel.rail_xing_access")
    if access == "Private":
        bits.append("PRIVATE — a crossing by agreement with the railroad, not by right")
    elif access:
        bits.append("public crossing")
    dev = r.get("parcel.rail_xing_devices")
    if dev:
        bits.append(dev + (" — the kind a development can be asked to upgrade"
                           if dev.startswith("passive") else ""))
    tpd = _num(r.get("parcel.rail_xing_trains_day"))
    if tpd:
        bits.append(f"{tpd:,.0f} trains a day")
    n = _num(r.get("parcel.rail_xings_3mi"))
    if n and n > 1:
        bits.append(f"{n:,.0f} within 3 mi")
    if r.get("parcel.rail_xing_on_road"):
        bits.append("it crosses the road this parcel's nearest mapped road is named")
    return (" · ".join(bits) + " — FRA Crossing Inventory; a point near this tract, "
            "not a proven route, and the inventory's own last revision can be old")


def enforcement_line(r: dict) -> str | None:
    """The nearest facility a regulator has ACTED on (EPA ECHO via
    environment_bulk).

    Deliberately separate from the environment row. That one reports a REGISTRY
    entry — a fact about paperwork, where presence is not contamination. This
    one reports something an agency DID: a formal action, a penalty paid, a run
    of quarters out of compliance. It is the sharper signal and still not a
    finding about this land: EPA places a facility at the coordinate it reports,
    often its mailing address, and a compliance history belongs to the facility,
    not to the acre next door.
    """
    m = _num(r.get("parcel.enforce_m"))
    if m is None:
        # enforce_checked_m — not env_checked_m — is the marker that says this
        # layer was consulted here. They are not the same fact: every county in
        # Texas carries env_checked_m from a run that predates the enforcement
        # layer, and gating on it made "no facility within 5 km" a claim nobody
        # had measured. A parcel whose county has not been re-stamped says
        # nothing at all, which is the honest answer.
        return ("no facility with a formal action, a penalty or a year out of "
                "compliance within 5 km — EPA ECHO"
                if r.get("parcel.enforce_checked_m") is not None else None)
    who = r.get("parcel.enforce_name") or "a facility"
    dist = _m(m) if m < 1000 else f"{m / 1000:,.1f} km"
    bits = [f"{who} {dist}"]
    acts, pens = _num(r.get("parcel.enforce_actions")), _num(r.get("parcel.enforce_penalties"))
    usd, qtrs = _num(r.get("parcel.enforce_penalty_usd")), _num(r.get("parcel.enforce_qtrs_nc"))
    if acts:
        bits.append(f"{acts:,.0f} formal action{'s' if acts != 1 else ''}")
    if pens:
        amount = f" totalling ${usd:,.0f}" if usd else ""
        bits.append(f"{pens:,.0f} penalt{'ies' if pens != 1 else 'y'}{amount}")
    if qtrs:                        # one quarter is one, where it read "1 quarters" (2026-12-19)
        bits.append(f"{qtrs:,.0f} quarter{'' if round(qtrs) == 1 else 's'} out of compliance")
    if r.get("parcel.enforce_last"):
        bits.append(f"last action {r['parcel.enforce_last']}")
    n = _num(r.get("parcel.enforce_1km"))
    if n and n > 1:
        bits.append(f"{n:,.0f} such facilities within 1 km")
    return (" · ".join(bits) + " — EPA ECHO; a compliance record belongs to the "
            "FACILITY, not to this land, and EPA's coordinate is often its address")


# 14 CFR 77.9. Notice to the FAA is required for construction that exceeds
# 200 ft above ground ANYWHERE (77.9(a)), and — nearer an airport — for
# anything that pierces an imaginary slope rising from the runway end
# (77.9(b)). The slope depends on the runway: 100:1 out to 20,000 ft for a
# public runway longer than 3,200 ft, 50:1 out to 10,000 ft for a shorter one.
# Both reach exactly 200 ft at their outer edge, which is why the flat rule
# takes over there.
FAA_NOTICE_FT = 200
FAA_SLOPE_LONG, FAA_SLOPE_LONG_REACH_FT = 100.0, 20000.0
FT_PER_M = 3.28084


def faa_notice_height_ft(airport_m: float | None) -> tuple[int, str]:
    """The height above ground at which 14 CFR 77.9 notice becomes required
    here, and which limb of the rule produced it.

    The airports layer carries no runway length, so the 100:1 limb — the one
    for a public runway over 3,200 ft — is applied wherever an airport is in
    range. That is the STRICTER of the two, so the error runs toward telling a
    developer to file when they might not have had to, which is the safe
    direction for a screening figure and is said in the sentence. It is also
    measured to the airport's point rather than to the near end of the nearest
    runway, which the rule actually uses.
    """
    if airport_m is None:
        return FAA_NOTICE_FT, "the flat 200 ft rule, with no airport in range"
    ft = airport_m * FT_PER_M
    if ft >= FAA_SLOPE_LONG_REACH_FT:
        return FAA_NOTICE_FT, "the flat 200 ft rule — beyond the 20,000 ft slope"
    return max(1, int(ft / FAA_SLOPE_LONG)), "the 100:1 slope from the nearest airport"


def aviation_line(r: dict) -> str | None:
    """How tall this tract can be built before the FAA has to be told, and what
    is already tall nearby (14 CFR 77.9; FAA Digital Obstacle File).

    Two facts a data centre or a plant needs and nothing else in the stack
    carried: the height that triggers a Form 7460-1, and whether there is a
    guyed mast on the skyline.
    """
    airport_m = _num(r.get("parcel.airport_m"))
    om = _num(r.get("parcel.obstacle_m"))
    if airport_m is None and om is None and r.get("parcel.hospital_m") is None:
        return None
    ft, why = faa_notice_height_ft(airport_m)
    bits = [f"FAA notice above about {ft:,} ft above ground ({why})"]
    if airport_m is not None:
        bits.append(f"{r.get('parcel.airport_name') or 'an airport'} {airport_m / MI:,.1f} mi")
    if om is not None:
        # The NEAREST such structure, not the tallest — the pass queries a
        # nearest-neighbour tree, and calling it the tallest would be a claim
        # about the other structures in range that nothing here checked.
        lit = r.get("parcel.obstacle_lit")
        dist = _dist(om)
        bits.append(f"nearest structure of that height {r.get('parcel.obstacle') or 'unnamed'} at {dist}"
                    + (f", {lit}" if lit and lit != "unknown" else ""))
        n = _num(r.get("parcel.obstacles_5mi"))
        if n and n > 1:
            bits.append(f"{n:,.0f} structures of 200 ft or more within 5 mi")
    else:
        bits.append("no structure of 200 ft or more within 5 mi")
    return (" · ".join(bits) + " — 14 CFR 77.9 applied to the distance to the nearest "
            "airport POINT, not to the end of its nearest runway, and on the stricter "
            "100:1 limb because the airports layer carries no runway length; a screening "
            "figure, not a determination, which only the FAA makes")


def rail_line(r: dict) -> str | None:
    """Distance to the nearest active line and whose it is — never a spur."""
    m = _num(r.get("parcel.rail_m"))
    if m is None:
        # facilities_bulk always writes in_military, so its presence means the
        # pass ran and found no active line within 25 mi.
        return ((f"no active rail line within {searched(RAIL_FAR_M)}" + freight_clause(r))
                if r.get("parcel.in_military") is not None else None)
    who = r.get("parcel.rail_owner") or "railroad"
    cls = r.get("parcel.rail_class") or "rail"
    line = f" ({r['parcel.rail_line']})" if r.get("parcel.rail_line") else ""
    dist = _m(m) if m < 400 else f"{m / MI:,.1f} mi"
    return f"{who} {cls}{line} {dist} — a spur is a switch agreement, not a distance" + freight_clause(r)


def airport_line(r: dict) -> str | None:
    """The nearest public-use airport TxDOT carries, with its FAA id, a
    customs port, whether the parcel is on airport property or inside a
    military installation; past the search distance, a measured absence where
    the facilities pass ran. No runway length. Silent where it has not run."""
    m = _num(r.get("parcel.airport_m"))
    if m is None:
        # facilities_bulk drops the field past AIRPORT_FAR_M, so a missing
        # distance is a MEASURED absence, not an unread one — the same shape
        # rail_line has always spoken, and in_military is the same proof the
        # pass ran. Left as None it read as silence on 852,125 parcels (7.0%
        # of the state), where the honest answer was already known.
        return (f"no public-use airport within {searched(AIRPORT_FAR_M)} — TxDOT carries "
                "public-use fields only, so a private strip would not appear"
                if r.get("parcel.in_military") is not None else None)
    name = r.get("parcel.airport_name") or "airport"
    faa = f" ({r['parcel.airport_faa']})" if r.get("parcel.airport_faa") else ""
    cust = ", customs port of entry" if r.get("parcel.airport_customs") else ""
    on = f" · ON airport property ({r['parcel.in_airport']})" if r.get("parcel.in_airport") else ""
    mil = (f" · INSIDE {r['parcel.in_military']}"
           if r.get("parcel.in_military") not in (None, "NONE") else "")
    return f"{name}{faa} {m / MI:,.1f} mi{cust}{on}{mil} — no runway length on this layer"


KIND_LABEL = {"superfund": "Superfund site", "brownfield": "brownfield assessment site",
              "ihw": "industrial/hazardous waste facility", "msw": "solid waste facility",
              "landfill": "landfill", "drycleaner": "dry-cleaner remediation site",
              "gw_contam": "open groundwater contamination case"}


def property_line_line(r: dict) -> str | None:
    """What the public registers place on the tract and beside it, measured
    from its own line and not from its centroid (propertyline.py, read at
    render time from location.lat, location.lon, parcel.gross_acres and the
    outline where one is held): Superfund sites and hazardous waste
    corrective action within a mile; cleanup programs, leaking and
    registered fuel tanks, open groundwater contamination cases, landfills
    and waste facilities, cemeteries, public supply wells, springs, dams,
    wastewater outfalls, quarries and tall structures within half a mile.
    First what stands on the tract, then what stands beside it and how near
    the nearest is, then what was looked for and not found, and whether the
    line is the tract's own outline or a circle of its acres. The distances
    are those the federal rule on a buyer's environmental review searches
    from the boundary (40 CFR 312.26). Counts and distances only, no site's
    or holder's name, and not a Phase I."""
    return propertyline.line(r)


def property_line_wells_line(r: dict) -> str | None:
    """The Railroad Commission's oil and gas wellbores on the tract and
    within half a mile of its own line, with how many have a plugging report
    and how many have neither that nor casing on file, its injection and
    disposal wells without a plugging report, the wells on its orphan list
    and its commercial oil and gas waste sites, measured as the property_line
    line measures (propertyline.py, read at render time from location.lat,
    location.lon, parcel.gross_acres and the outline where one is held). A
    wellbore is placed where it ends, and a plugging report is a report
    filed, not plugs found sound. No operator or lease is named."""
    return propertyline.wells(r)


def environment_line(r: dict) -> str | None:
    """TCEQ registry distances. A registry is not a Phase I, and the line says so."""
    checked = _num(r.get("parcel.env_checked_m"))
    if checked is None and r.get("parcel.outfall_m") is None:
        return None
    bits = []
    m = _num(r.get("parcel.env_site_m"))
    if m is not None:
        kind = KIND_LABEL.get(r.get("parcel.env_site_kind") or "", "listed site")
        name = f" ({r['parcel.env_site_name']})" if r.get("parcel.env_site_name") else ""
        dist = _m(m) if m < 1600 else f"{m / MI:,.1f} mi"
        # What that particular registry is: a listing, an enrolment, a permit or
        # an open case. None of them is a measurement taken on this parcel.
        bits.append(f"{kind}{name} {dist} — {envscreen.listed(r)['is_not']}")
    elif checked is not None:
        bits.append(f"no listed remediation, waste or contamination site within {checked / 1000:g} km")
    n = r.get("parcel.env_sites_1km")
    if n:
        bits.append(f"{n} listed site(s) within 1 km")
    # Every tank the pass found, at the distance it was found, and a measured
    # absence when it found none. The 500 m cut that stood here dropped 77.7% of
    # the tanks measured in the held counties — 26,736 of 34,421 in Llano and
    # Burnet — and told the reader nothing had been found.
    t = envscreen.tanks(r)
    if t["found"]:
        pst = t["m"]
        pd = _m(pst) if pst < 1600 else f"{pst / MI:,.1f} mi"
        bits.append(f"registered petroleum storage tank {pd} — {t['is_not']}; {t['layer']}")
    elif checked is not None:
        bits.append(f"{t['what']}; {t['layer']}")
    o = _num(r.get("parcel.outfall_m"))
    if o is not None:
        who = r.get("parcel.outfall_permittee") or "permitted"
        bits.append(f"wastewater outfall ({who}) {o / MI:,.1f} mi — a plant, not a sewer tap")
    more = envscreen.clause(r)
    return (" · ".join(bits) + " — TCEQ registries, not a Phase I"
            + (f". {more}" if more else "."))


def leaking_tanks_line(r: dict) -> str | None:
    """TCEQ's leaking petroleum storage tank releases within the 2 km the
    environment pass searches tanks at (lpst.py over TCEQ's LPST list, read at
    render time from location.lat, location.lon; the county named from
    parcel.county): how many releases are placed, how many are still open and
    the nearest of each, with the dates TCEQ gives and how TCEQ obtained the
    point, and how many of the county's releases are never measured from. The
    list carries no position: a release is placed at the point TCEQ's own LPST
    map gives it, or, where the map does not list it, where its regulated-entity
    number matches a held registered tank, permitted or waste site. A release is
    a case TCEQ opened, not a measurement under the parcel, and a closed case is
    not a clean site."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    cty = r.get("parcel.county")
    return lpst.describe(lat, lon, str(cty) if _named(cty) else None)


def cleanup_programs_line(r: dict) -> str | None:
    """The sites of three TCEQ Remediation Division programs within the 2 km
    the leaking tanks line uses (remediation.py over TCEQ's Voluntary Cleanup
    Program, Industrial and Hazardous Waste Corrective Action and Innocent
    Owner/Operator Program layers, read at render time from location.lat,
    location.lon; the county named from parcel.county): how many sites of each
    program are placed and the nearest of each, with how TCEQ obtained its
    point, and how many of the county's sites are never measured from. The
    layers carry no status and no certificate: a site is one TCEQ took into
    the program, never named as clean or as contaminated now, and not a
    measurement on the parcel. Where TCEQ issued a certificate, the line says
    what it does: a VCP certificate of completion protects parties not
    responsible for the contamination from liability to the state, and an
    innocent owner/operator certificate does not pass to a later buyer or
    operator."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    cty = r.get("parcel.county")
    return remediation.describe(lat, lon, str(cty) if _named(cty) else None)


def superfund_site_line(r: dict) -> str | None:
    """Whether the parcel lies inside, or near, the boundary EPA draws for a Superfund site on the National
    Priorities List (superfundmap.py over data/overlays/npl_sites.geojson: EPA's National NPL Superfund Site
    Boundaries layer, Texas sites, read at render time from location.lat, location.lon and parcel.gross_acres).
    Inside a boundary: the site's name, EPA id and NPL status in EPA's words, a federal facility as one, the kind of
    boundary, its acreage and the date EPA last changed it. Outside every boundary: the nearest within 1 km, the
    environment screen's count radius, or the parcel's reach where that is larger. A boundary is EPA's footprint of
    the site, not a measurement on the parcel; a site deleted from the final NPL is one where no further response
    is appropriate, in the National Contingency Plan's words. Silent elsewhere and without the layer."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    w = superfundmap.where(lat, lon, r.get("parcel.gross_acres"))
    return superfundmap.describe(w) if w else None


def oil_gas_line(r: dict) -> str | None:
    """Wells, orphan wells and RRC cleanup sites — the twelve fields two bulk
    passes have been stamping that no row has ever shown.

    Each of the three searches has its own radius and its own meaning, and an
    unsearched parcel says so rather than rendering as an empty neighbourhood.
    """
    # The twelve fields this row reports, named here and not only inside oilgas:
    # spotcheck --markers reads this function's SOURCE to pair a marker family
    # with the row that renders it, and a row whose source names no parcel.*
    # field makes the audit report a clean bill of health over nothing at all.
    # rrc_wells_bulk writes orphan_well_near only as True or not at all, so
    # "is not None" is the right test for every one of them.
    fields = ("parcel.wells_checked_m", "parcel.nearest_well_m",
              "parcel.nearest_well_status", "parcel.wells_on_site",
              "parcel.wells_live_on_site", "parcel.nearest_live_well_m",
              "parcel.live_well_checked_m", "parcel.orphan_well_near",
              "parcel.cleanup_checked_m", "parcel.cleanup_open_m",
              "parcel.cleanup_open_kind", "parcel.cleanup_closed_m")
    if not any(r.get(k) is not None for k in fields):
        return None
    w, c = oilgas.wells(r), oilgas.cleanup(r)
    bits = []
    # ON the parcel, which needs a boundary. A missing count is not a zero and
    # is reported further down as an unanswered question, never as "none".
    if w["on_site_known"] and w["on_site"]:
        live = w["live_on_site"]
        bits.append(f"{w['on_site']} well(s) ON the parcel"
                    + (f", {live} producing" if live else ", none producing"))
    elif w["on_site_known"]:
        bits.append("no well inside the parcel boundary")
    # The nearest well of any status, at the distance it was found.
    if w["nearest_m"] is not None:
        st = f" ({w['status'].lower()})" if w["status"] else ""
        bits.append(f"nearest well {oilgas._dist(w['nearest_m'])}{st}")
    elif w["searched"]:
        bits.append(f"no well within {oilgas._dist(w['searched_m'])}")
    # A PRODUCING well at pooled-unit scale is a different question from a well
    # next door: it is what holds a lease over this tract.
    if w["nearest_live_m"] is not None:
        # The pooling note earns its place only when the live well is further
        # out than the well search itself; inside 400 m it is the same well the
        # previous bit just named, and "this far out" would read as nonsense.
        far = w["nearest_live_m"] > oilgas.RADII["wells_m"]
        why = (" — pooled-unit scale: a producing well this far out can still be holding "
               "the lease over this tract") if far else ""
        bits.append(f"nearest producing well {oilgas._dist(w['nearest_live_m'])}{why}")
    elif w["live_searched"]:
        bits.append(f"no producing well within {oilgas._dist(w['live_searched_m'])}")
    if w["orphan_near"]:
        bits.append(f"ORPHAN well within {oilgas._dist(oilgas.RADII['wells_m'])} "
                    f"— a plugging liability with no solvent operator")
    # Cleanups: open and closed are different facts and never collapse.
    if c["open_m"] is not None:
        bits.append(f"OPEN {c['open_kind'] or 'cleanup'} site {oilgas._dist(c['open_m'])} "
                    f"— a live remediation obligation")
    if c["closed_m"] is not None:
        bits.append(f"closed cleanup site {oilgas._dist(c['closed_m'])} — remediated and "
                    f"signed off, not never-contaminated")
    if c["searched"] and c["open_m"] is None and c["closed_m"] is None:
        bits.append(f"no RRC cleanup site listed within {oilgas._dist(c['searched_m'])}")
    if not w["searched"] and not w["live_searched"]:
        bits.append(oilgas.NEVER_SEARCHED)
    more = oilgas.clause(r)
    return " · ".join(bits) + (f" — {more}" if more else "")


def zoning_line(r: dict) -> str | None:
    """The city's own code, verbatim, with the class as a reading aid. A city
    without a layer on file is UNREAD, not unzoned, and the line says so."""
    code, cls = r.get("parcel.zoning_code"), r.get("parcel.zoning_class")
    if code or cls:
        city = r.get("parcel.zoning_city") or r.get("parcel.in_city") or "city"
        desc = f" — {r['parcel.zoning_desc']}" if r.get("parcel.zoning_desc") else ""
        # How old the layer is, and what the code does NOT say. A district code
        # read without either reads like an answer; it is a pointer.
        more = zoningauthority.clause(r)
        return (f"{city} zoning {code or '?'}{desc} ({cls or 'other'}) — the ordinance governs; "
                f"the class is a reading aid" + (f". {more}" if more else ""))
    if r.get("parcel.zoning_read") is not None and _named(r.get("parcel.in_city")):
        return (f"inside {r['parcel.in_city']} — zoning applies, but this city's zoning layer is "
                f"not on file ({r['parcel.zoning_read']} cities are)")
    return None


def schools_line(r: dict) -> str | None:
    """District and its TEA letter for the rated year — a boundary, not an
    attendance zone, and one year's grade."""
    d = r.get("parcel.school_district")
    if not d:
        return None
    rating = r.get("parcel.school_rating")
    if not rating:
        return f"{d} — no TEA rating on file for this district"
    score = _num(r.get("parcel.school_score"))
    s = f"{d} rated {rating}" + (f" ({score:g}/100)" if score is not None else "")
    if r.get("parcel.school_campuses"):
        s += f" · campuses: {r['parcel.school_campuses']}"
    s += f" — TEA {r.get('parcel.school_year') or TEA_YEAR} accountability; district line, not an attendance zone"
    return s


# The rated year the schools pass carries. Kept here rather than on every
# record because a constant on 12 million records is 300 MB of disk.
TEA_YEAR = "2024-25"


# Every intake field the value-lead vet carries over, so export_leads can
# render the same lines from the vet file without re-reading cad_local.
SITE_FIELDS = (
    "parcel.county",                      # injected by the callers that know it; the tax line keys on it
    # The county-geometry verdict (county_repair). Carried because a parcel
    # whose stored coordinate lies kilometres outside the county it is filed
    # under is a fact a buyer should be able to see, and because the launch
    # gate reads the offset back out of the index. Absent on the 12.1M parcels
    # inside their own county, which is the normal case.
    "parcel.county_offset_m", "parcel.county_geom",
    # The identity fields (stratmap_convert). source_apn is the district's own
    # number and must reach a buyer whatever ACRE keyed the record by;
    # source_row_count and identity_note say when a record is one tract under
    # several accounts, or carries a key the district never issued.
    "parcel.source_apn", "parcel.source_row_count", "parcel.identity_note",
    "parcel.exemptions", "parcel.homestead", "parcel.tax_exempt", "parcel.special_appraisal", "parcel.ag_use_value",
    "parcel.ag_market_value", "parcel.tax_savings_est", "parcel.rollback_est", "parcel.taxroll_asof", "parcel.taxroll_note",
    # What the tax collector's own file says is owed and unpaid (delinquency_bulk).
    # The deed record (deeds_bulk): the district's references, what the clerk's index supports, and the note that says so
    "parcel.deed_refs", "parcel.deed_ref_latest", "parcel.deed_ref_latest_kind", "parcel.deed_ref_latest_id", "parcel.deed_ref_latest_id_kind",
    "parcel.deed_ref_source", "parcel.deed_index_rows", "parcel.deed_transfers", "parcel.deed_latest_transfer", "parcel.deed_asof",
    "parcel.deed_history_note",
    "parcel.tax_delinquent", "parcel.tax_delinquency_status", "parcel.tax_delinquent_years", "parcel.tax_delinquent_year_count",
    "parcel.tax_delinquent_base_due", "parcel.tax_delinquent_total_due", "parcel.tax_deferred", "parcel.tax_suit",
    "parcel.tax_suit_evidence", "parcel.tax_delinquency_match", "parcel.tax_delinquency_asof", "parcel.tax_delinquency_checked",
    "parcel.tax_sale_stage", "parcel.tax_sale_asof",
    "parcel.water_ccn", "parcel.water_ccn_no", "parcel.sewer_ccn", "parcel.sewer_ccn_no",
    "parcel.water_ccn_share", "parcel.sewer_ccn_share",   # share of the polygon inside the service area (ccn_bulk --share)
    "parcel.highway_m", "parcel.highway_class", "parcel.highway_name", "parcel.interstate_m",
    "parcel.interchange_m", "parcel.interchange",
    "parcel.road_checked_m", "parcel.nearest_road_m", "parcel.nearest_road", "parcel.nearest_road_sys",
    "parcel.stream_checked_m", "parcel.stream_m", "parcel.stream_name", "parcel.stream_kind",
    "parcel.perennial_m", "parcel.perennial_name",
    "parcel.waterbody_m", "parcel.waterbody_kind", "parcel.waterbody_name", "parcel.waterbody_acres",
    "parcel.wetland_checked_m", "parcel.wetland_m", "parcel.wetland_type", "parcel.wetland_code",
    "parcel.wetland_acres", "parcel.wetlands_500m",
    "parcel.landcover", "parcel.landcover_mix", "parcel.developed_pct", "parcel.tree_pct",
    "parcel.bldg_checked_m", "parcel.bldg_count", "parcel.bldg_footprint_m2", "parcel.bldg_largest_m2",
    "parcel.bldg_nearest_m", "parcel.bldg_source",
    "parcel.elev_m", "parcel.dem_slope_pct", "parcel.dem_slope_p90_pct", "parcel.relief_m", "parcel.dem_res_m", "parcel.avg_slope_pct",
    # zonal_slope_bulk: the slope summarised over the parcel's own polygon — the engine's slope input since dsl-2
    "parcel.slope_pct", "parcel.slope_p90_pct", "parcel.slope_over8_share", "parcel.slope_over15_share",
    "parcel.slope_cells", "parcel.slope_coverage", "parcel.slope_res_m", "parcel.slope_method",
    "parcel.fuel_model", "parcel.fuel_group", "parcel.burnable_pct", "parcel.high_fuel_pct",
    "parcel.hospital", "parcel.hospital_m", "parcel.fire_station", "parcel.fire_station_m",
    "parcel.school", "parcel.school_m", "parcel.cemetery", "parcel.cemetery_m",
    "parcel.dam", "parcel.dam_m", "parcel.dam_hazard", "parcel.dam_storage_af",
    "parcel.wind_project", "parcel.wind_project_m", "parcel.wind_project_mw", "parcel.turbines_5km",
    "parcel.solar_project", "parcel.solar_project_m", "parcel.solar_project_mw",
    "parcel.quake", "parcel.quake_m", "parcel.quake_mag", "parcel.quakes_25km",
    "parcel.intermodal", "parcel.intermodal_m", "parcel.port", "parcel.port_m",
    "parcel.bridge_posted", "parcel.bridge_posted_m", "parcel.bridge_posted_tons_us",
    "parcel.bridge_posted_status", "parcel.bridge_posted_carries", "parcel.bridges_posted_5mi",
    "parcel.bridge_low_clear", "parcel.bridge_low_clear_m", "parcel.bridge_low_clear_ft",
    "parcel.bridge_on_road",
    "parcel.rail_xing", "parcel.rail_xing_m", "parcel.rail_xing_access", "parcel.rail_xing_public",
    "parcel.rail_xing_devices", "parcel.rail_xing_railroad",
    "parcel.rail_xing_trains_day", "parcel.rail_xings_3mi", "parcel.rail_xing_on_road",
    "parcel.enforce_m", "parcel.enforce_name", "parcel.enforce_actions",
    "parcel.enforce_penalties", "parcel.enforce_penalty_usd", "parcel.enforce_last",
    "parcel.enforce_qtrs_nc", "parcel.enforce_1km",
    "parcel.obstacle", "parcel.obstacle_m", "parcel.obstacle_ft",
    "parcel.obstacle_type", "parcel.obstacle_lit", "parcel.obstacles_5mi",
    "parcel.aadt_10yr_pct", "parcel.aadt_19yr_pct", "parcel.aadt_trend_yr",
    "parcel.whp_checked", "parcel.whp_class", "parcel.whp_value",
    "parcel.whp_high_pct", "parcel.whp_burnable_pct",
    "parcel.in_city", "parcel.etj_of", "parcel.etj_city_m",
    "parcel.city_50k", "parcel.city_50k_m", "parcel.town_5k", "parcel.town_5k_m",
    "parcel.soil_unit", "parcel.septic_suitability", "parcel.hydrologic_group",
    "parcel.restrictive_depth_cm", "parcel.soil_slope_pct", "parcel.drainage_class", "parcel.farmland_class",
    "parcel.dwelling_suitability", "parcel.dwelling_limitation",
    "parcel.txdot_project_m", "parcel.txdot_project", "parcel.txdot_project_phase",
    "parcel.growth_score", "parcel.county_growth_5yr_pct", "parcel.county_pop_2024",
    "parcel.tract_jobs_per_sqmi", "parcel.area_income", "parcel.tract_geoid",
    "parcel.lots_1mi", "parcel.new_lots_1mi", "parcel.county_permits_per_1k",
    "parcel.grid_hv_m", "parcel.grid_hv_kv", "parcel.grid_line_m", "parcel.grid_line_kv",
    "parcel.substation_m",
    "parcel.rail_m", "parcel.rail_class", "parcel.rail_owner", "parcel.rail_line",
    "parcel.airport_m", "parcel.airport_name", "parcel.airport_faa", "parcel.airport_customs",
    "parcel.in_military", "parcel.in_airport",
    "parcel.env_checked_m", "parcel.enforce_checked_m",
    "parcel.env_site_m", "parcel.env_site_kind", "parcel.env_site_name",
    "parcel.env_sites_1km", "parcel.pst_m", "parcel.outfall_m", "parcel.outfall_permittee",
    "parcel.water_right_m", "parcel.water_right_id",
    "parcel.zoning_city", "parcel.zoning_code", "parcel.zoning_desc", "parcel.zoning_class",
    "parcel.zoning_read",
    "parcel.school_district", "parcel.school_district_no", "parcel.school_rating", "parcel.school_score",
    "parcel.school_campuses", "parcel.school_year",
    "parcel.rock_formation", "parcel.rock_unit_cd", "parcel.rock_period", "parcel.lithology",
    "parcel.lithology_class", "parcel.fault_m", "parcel.collapse_structure",
    "parcel.flood_zones_checked", "parcel.floodway_fraction", "parcel.flood_500yr_fraction",
    "parcel.flood_ve_fraction", "parcel.sfha_source",
    # ble_bulk: FEMA's Base Level Engineering estimate, only where FEMA's digital map has no zone
    "parcel.ble_checked", "parcel.ble_1pct_fraction", "parcel.ble_02pct_fraction", "parcel.ble_study",
    # outline_bulk: measured on the parcel's own outline. Frontage is written only
    # when positive (a zero is a road-layer gap, see frontage_bulk); it is the
    # engine's road_frontage_ft input through the site document.
    "parcel.legal_acres", "parcel.acquisition_acres", "parcel.acquisition_acres_basis", "parcel.acres_discrepancy_pct",
    "parcel.road_frontage_ft", "parcel.outline_gross_acres", "parcel.outline_net_developable_acres",
    "parcel.outline_slope_mean_pct", "parcel.outline_frontage_m", "parcel.outline_measured",
    "parcel.opportunity_zone", "parcel.nonattainment", "parcel.electric_utility",
    "parcel.electric_utility_type", "parcel.protected_area", "parcel.protected_area_kind",
    "parcel.protected_area_type", "parcel.protected_area_m",
    "parcel.gcd", "parcel.gcds", "parcel.major_aquifer", "parcel.edwards_zone", "parcel.pgma", "parcel.lcra_wqz",
    "parcel.critical_habitat",
    "parcel.aadt_checked_m", "parcel.aadt", "parcel.aadt_year", "parcel.aadt_road", "parcel.aadt_m",
    "parcel.aadt_5yr_pct",
    "parcel.pipeline_checked_m", "parcel.pipeline_m", "parcel.pipeline_commodity",
    "parcel.pipeline_operator", "parcel.gas_pipeline_m", "parcel.gas_pipeline_commodity",
    "parcel.fiber_checked_m", "parcel.fiber_m", "parcel.fiber_block", "parcel.fiber_provider",
    "parcel.fiber_providers", "parcel.fiber_down_mbps", "parcel.fiber_up_mbps", "parcel.fiber_business",
    "parcel.roll_prev", "parcel.roll_new", "parcel.roll_owner_changed", "parcel.roll_acres_prev",
    "parcel.roll_new_1mi", "parcel.roll_turnover_1mi_pct",
    "parcel.ercot_queue_mw", "parcel.ercot_queue_ia_mw", "parcel.ercot_queue_n", "parcel.ercot_queue_top", "parcel.ercot_queue_asof",
    "parcel.plant_checked_m", "parcel.plant_m", "parcel.plant_name", "parcel.plant_tech", "parcel.plant_mw", "parcel.plant_since",
    "parcel.plant_retire", "parcel.plant_proposed_m", "parcel.plant_proposed", "parcel.plant_proposed_mw", "parcel.grid_upgrade_m", "parcel.grid_upgrade", "parcel.grid_upgrade_kv", "parcel.grid_upgrade_year",
    "parcel.grid_upgrade_status", "parcel.grid_upgrades_10mi", "parcel.grid_upgrade_asof",
    "parcel.drive_checked", "parcel.drive_exit_min", "parcel.drive_hospital_min", "parcel.drive_town_min", "parcel.drive_snap_m",
)


def site_fields(rec: dict) -> dict:
    return {k: rec[k] for k in SITE_FIELDS if rec.get(k) is not None}


def groundwater_planning_line(r: dict) -> str | None:
    """The modeled available groundwater for this county and the aquifers
    mapped under the parcel (TWDB's 2021 joint-planning summaries, read at
    render time from data/mag by platform/etl/mag.py): the pumping, in
    acre-feet a year by decade, that the Groundwater Management Area's
    districts planned for the county-aquifer so the adopted desired future
    condition holds. Every rendering says what it is not — an allocation to
    the parcel, a permit ceiling for a well, a measurement — because a
    county planning figure beside a tract reads like one if it does not."""
    county = r.get("parcel.county")
    if not county:
        return None
    gma = r.get("parcel.gma")
    gma = None if gma in (None, "") or str(gma).upper() == "NONE" else str(gma)
    s = mag.summary(county, gma)
    cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    if s is None:
        if gma and gma in [str(x) for x in (mag.meta().get("missing") or [])]:
            return (f"modeled available groundwater: TWDB's 2021 summary for Groundwater Management Area {gma} is not published as a readable table, "
                    f"so no planning quantity is read for {cty} County — a gap in the source, not a statement about water here")
        return (f"modeled available groundwater: TWDB's 2021 joint-planning summaries carry no county row for {cty} County — "
                "no aquifer there was planned as a relevant aquifer with a desired future condition, or the county lies in a GMA whose "
                "summary is unavailable — a statement about the planning tables, not evidence about water under this parcel")
    mine = mag.keys(r.get("parcel.major_aquifer")) | mag.keys(r.get("parcel.minor_aquifer"))
    matched = [a for a in s["aquifers"] if a["keys"] & mine]
    others = [a for a in s["aquifers"] if not (a["keys"] & mine)]

    def fmt(a):
        # every figure with its years, the county's other aquifers too, where they were said as the first decade's
        # figure alone: Bailey County's Ogallala and Edwards-Trinity (High Plains), 65,138 acre-ft/yr in 2030 and
        # 32,675 in 2080, read "65,138 acre-ft/yr" (2026-12-19)
        first = f"{a['first_af']:,.0f}"
        if a["constant"]:
            return f"{a['group']} {first} acre-ft/yr ({a['first_year']}–{a['last_year']})"
        return f"{a['group']} {first} acre-ft/yr in {a['first_year']} → {a['last_af']:,.0f} in {a['last_year']}"

    pa = rainfall.planning_area(r.get("location.lat"), r.get("location.lon")) if r.get("location.lat") is not None else None
    region = f", regional water planning area {pa['letter']} ({pa['name']})" if pa else ""
    head = f"modeled available groundwater, {cty} County, GMA {'/'.join(s['gmas'])}{region} (TWDB 2021 joint planning, GAM Run {', '.join(s['gam_runs']) or 'n/a'})"
    bits = []
    if s["gma_fallback"]:
        bits.append(f"GMA {gma}'s table has no row for {cty} County; its rows sit in GMA {'/'.join(s['gmas'])}")
    if matched:
        bits.append("for the aquifer mapped here — " + "; ".join(fmt(a) for a in matched))
    elif mine:
        bits.append("none of the county's planned aquifers is the one mapped under this parcel")
    if others:
        shown = ", ".join(fmt(a) for a in others[:5])
        more = f" and {len(others) - 5} more" if len(others) > 5 else ""
        bits.append(("other aquifers planned in the county: " if matched or mine else "planned aquifers in the county: ") + shown + more)
    noted = sorted({g for a in matched for g in a["noted_gmas"]}, key=int)
    if noted and s["notes"]:
        bits.append("TWDB's note: " + " ".join(n.lstrip("* ").replace("Note: ", "").rstrip(".") for n in s["notes"]))
    adopted = f", adopted {', '.join(s['dfc_adopted'])}" if s["dfc_adopted"] else ""
    tail = (f" — the districts' planning quantity for the county-aquifer under the desired future conditions{adopted}: "
            "not an allocation to this parcel, not a permit ceiling for a well here, and not a measurement; the next planning cycle can change it")
    return head + ": " + " · ".join(bits) + tail


def desired_future_conditions_line(r: dict) -> str | None:
    """The adopted condition (see _dfc_adopted_line), then — where the district
    under the parcel publishes its own tracking of that condition (Headwaters
    GCD's DFC tracking report; dfctracking.py) — the district's own statement
    of where it stands, quoted as the district's and never as a finding about
    this parcel."""
    line = _dfc_adopted_line(r)
    if not line:
        return line
    track = dfctracking.clause(r.get("parcel.gcd"), r.get("parcel.county"))
    return line + ("; " + track if track else "")


def _dfc_adopted_line(r: dict) -> str | None:
    """The adopted desired future conditions (TWDB's 2021 joint-planning
    summaries, read at render time from data/water/dfc_2021.json by
    platform/etl/dfc.py) that name the county from parcel.county, the
    district from parcel.gcd or the whole area from parcel.gma — the
    condition for the aquifer mapped under the parcel first, each statement
    as the summary prints it. Every rendering says what a DFC is not: the
    districts' planning target for an aquifer across a county or district,
    not a measurement at a well, not a permit and not a limit on this
    parcel's pumping."""
    county = r.get("parcel.county")
    if not county:
        return None
    gma = r.get("parcel.gma")
    cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    gmas, inferred = dfc.gmas_of(gma), False
    if not gmas and gma in (None, ""):                         # not yet stamped: the GMAs whose rows name the county or its district
        gmas, inferred = dfc.gmas_for_county(county, r.get("parcel.gcd")), True
        gma = " / ".join(gmas)
    if not gmas:
        # NO GMA AND NO SUMMARY ROW NAMING THE COUNTY still leaves the
        # explanatory reports, which reach this county under a management area's
        # own published boundary. Returning None here is how a county whose
        # parcel is not yet stamped stayed silent about a condition that exists.
        return dfccounty.line(cty)
    d = dfc.for_parcel(county, gma, r.get("parcel.gcd"))
    tail = (" — the districts' planning target for the aquifer across the county or district, not a measurement at any well, "
            "not a permit and not a limit on this parcel's pumping; the explanatory report and the district's rules govern")
    if d is None:
        info = dfc.meta().get("gmas", {}).get(gmas[0]) or {}
        if info.get("status") == "not applicable":
            return (f"desired future conditions: none adopted for GMA {gmas[0]} — {info['why'].split('.')[0]} — "
                    f"a fact about the planning process for {cty} County, not a statement about water under this parcel")
        # THE SUMMARY SHEET IS NOT THE ONLY PLACE THE CONDITION IS PRINTED. For
        # 73 district-covered counties nothing above fires, because TWDB's
        # per-GMA summary names neither the county nor its district -- and for
        # most of them the management area's own explanatory report carries the
        # condition, either county by county or as one figure for the whole
        # area. Returning None here published silence where an adopted
        # regulatory condition exists.
        return dfccounty.line(cty)
    mine = mag.keys(r.get("parcel.major_aquifer")) | mag.keys(r.get("parcel.minor_aquifer"))

    def matches(rec):
        return bool(dfc.aquifer_key(rec.get("aquifer")) & mine)

    def short(rec):
        p = rec.get("parsed") or {}
        if p.get("feet") is not None and p.get("feet_kind"):
            span = f" by {p['target_year']}" if p.get("target_year") else ""
            return f"{rec['aquifer']} ({p['feet']:g} ft {p['feet_kind']}{span})"
        if p.get("percent_remaining") is not None:
            return f"{rec['aquifer']} ({p['percent_remaining']:g}% of {p['percent_of']} remaining)"
        return f"{rec['aquifer']} (statement kept whole)"

    scoped = d["county"] + d["district"]
    first = [x for x in scoped if matches(x)]
    first_wide = [x for x in d["gma_wide"] if matches(x)]
    adopted = ", ".join(d["adopted"]) or "date not read"
    revised = f", revised {', '.join(d['revised'])}" if d["revised"] else ""
    src = " — GMA read from the summaries' rows naming the county, not yet stamped on the parcel" if inferred else ""
    head = f"desired future conditions, GMA {'/'.join(gmas)} (TWDB 2021 joint planning, adopted {adopted}{revised}{src})"
    tag = (lambda x: f"GMA {x['gma']} ") if len(gmas) > 1 else (lambda x: "")
    bits = []
    if first:
        more = f" and {len(first) - 3} more" if len(first) > 3 else ""
        bits.append("for the aquifer mapped here — " + " · ".join(tag(x) + dfc.phrase(x) for x in first[:3]) + more)
    if first_wide:
        more = f" and {len(first_wide) - 3} more" if len(first_wide) > 3 else ""
        bits.append("GMA-wide for the aquifer mapped here — " + " · ".join(tag(x) + dfc.phrase(x) for x in first_wide[:3]) + more)
    if mine and not first and not first_wide and (scoped or d["gma_wide"]):
        bits.append(f"none of the adopted conditions reaching {cty} County is for the aquifer mapped under this parcel")
    rest = [x for x in scoped if x not in first]
    if rest:
        more = f" and {len(rest) - 4} more" if len(rest) > 4 else ""
        bits.append(f"other conditions naming {cty} County or its district: " + "; ".join(tag(x) + short(x) for x in rest[:4]) + more)
    wide = [x for x in d["gma_wide"] if x not in first_wide]
    if wide:
        names = []
        for x in wide:
            if x.get("aquifer") and x["aquifer"] not in names:
                names.append(x["aquifer"])
        more = f" and {len(names) - 4} more" if len(names) > 4 else ""
        bits.append(f"{len(wide)} other GMA-wide condition{'s' if len(wide) != 1 else ''} for " + "; ".join(names[:4]) + more)
    nonrel = [x for x in d["non_relevant"] if re.search(re.escape(cty), x.get("location") or "", re.I) or str(x.get("location") or "").startswith("All counties")]
    if nonrel:
        bits.append("declared non-relevant for planning here: " + ", ".join(dict.fromkeys(x["aquifer"] for x in nonrel)))
    if not bits:
        bits.append(f"no adopted condition names {cty} County or its district")
    # ...and what the explanatory report adds for this county on top of the
    # summary: a county-scale figure the summary sheet does not print, an
    # area-wide condition, or the fact that the area's condition does not bind
    # this county at all.
    return (head + ": " + " · ".join(bits) + dfcreports.clause(gmas[0], cty)
            + dfccounty.clause(cty) + tail)


def recoverable_storage_line(r: dict) -> str | None:
    """TWDB's total estimated recoverable storage for the county named from
    parcel.county (ters.py, read at render time from data/water/ters.json;
    the parcel's GMA from parcel.gma orders the rows, its district from
    parcel.gcd adds the district's row): the storage volume in the county's
    part of each aquifer TWDB tabled and the 25–75 percent recoverable range
    the rule defines, the aquifer mapped under the parcel first. A volume
    in storage at a point in time — not an annual supply, not a well yield,
    not water available to this parcel; TWDB's own reports say the estimate
    ignores water levels dropping below wells, quality, subsidence and
    streams."""
    county = r.get("parcel.county")
    if not county:
        return None
    rows = ters.for_county(county, r.get("parcel.gma"))
    cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    if not rows:
        if not ters.meta():
            return None
        gmas = dfc.gmas_of(r.get("parcel.gma"))
        why = " (GMA 5 has no districts and no report)" if "5" in gmas else ""
        return (f"recoverable storage: TWDB's total-estimated-recoverable-storage reports table no row for {cty} County{why} — a fact about the reports, "
                "not about water under this parcel (TWDB GAM Tasks 13-025 to 13-038, 2013–2016)")
    mine = mag.keys(r.get("parcel.major_aquifer")) | mag.keys(r.get("parcel.minor_aquifer"))

    def phrase(x, full=True):
        core = f"{x['aquifer']} {ters.fmt_af(x['total_af'])} acre-ft in the county's part"
        if full:
            core += f", recoverable range {ters.fmt_af(x['p25_af'])}–{ters.fmt_af(x['p75_af'])}"
        return core + (f" (GMA {x['gma']})" if x.get("gma") else "")

    first = [x for x in rows if ters.aquifer_keys(x["aquifer"]) & mine]
    rest = [x for x in rows if x not in first]
    dates = sorted({x["report_date"] for x in rows})
    head = f"recoverable storage, {cty} County (TWDB total estimated recoverable storage, reports dated {', '.join(dates)}; acre-feet as the tables round them)"
    bits = []
    if first:
        more = f" and {len(first) - 3} more" if len(first) > 3 else ""
        bits.append("for the aquifer mapped here — " + "; ".join(phrase(x) for x in first[:3]) + more)
    elif mine:
        bits.append("no tabled aquifer is the one mapped under this parcel")
    if rest:
        more = f" and {len(rest) - 4} more" if len(rest) > 4 else ""
        bits.append("other tabled aquifers: " + "; ".join(phrase(x, full=False) for x in rest[:4]) + more)
    d = [x for x in ters.for_district(r.get("parcel.gcd")) if ters.aquifer_keys(x["aquifer"]) & mine] if mine else []
    if d and first:                                              # the district's row for the aquifer that led
        lead = ters.aquifer_keys(first[0]["aquifer"])
        d.sort(key=lambda x: 0 if ters.aquifer_keys(x["aquifer"]) & lead else 1)
    if d:
        x = d[0]
        bits.append(f"{x['name']}'s part of the {x['aquifer']}: {ters.fmt_af(x['total_af'])} acre-ft, recoverable range {ters.fmt_af(x['p25_af'])}–{ters.fmt_af(x['p75_af'])}")
    tail = (" — a volume in storage at a point in time from aquifer geometry and specific yield: not an annual supply, not a well yield, not water "
            "available to this parcel; TWDB's reports say the estimate ignores water levels falling below wells, water quality, subsidence and stream effects; "
            "the modeled available groundwater line carries the planning quantity")
    return head + ": " + " · ".join(bits) + tail


def water_quality_monitoring_line(r: dict) -> str | None:
    """TCEQ surface water quality monitoring stations near the centroid
    (swqm.py, read at render time from location.lat, location.lon; the
    county named from parcel.county): the nearest station with its id,
    water body, type and status, and the count within five miles. A place
    where samples are taken; no result is carried, so nothing here says
    the water is clean or impaired — the impaired-waters line reads
    TCEQ's assessment — and nothing about water under this parcel. The
    Water Quality Portal's record for the nearest station with results
    (wqp.py: what has been sampled there, by type and years, and when the
    last result was submitted) follows as a clause, and with it what those
    samples found for the screened characteristics (wqpresults.py)."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = swqm.nearby(lat, lon)
    if hit is None:
        return None
    vint = swqm.meta().get("retrieved") or "undated"
    cty = r.get("parcel.county")
    where = f"the centroid{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    tail = (f" (TCEQ SWQM stations, read {vint}) — a place TCEQ samples, keyed by the station id its results are published under; no result is "
            "carried here, so this says nothing about the water's quality — the impaired-waters line reads TCEQ's assessment — and nothing about water under this parcel")
    if not hit["nearest"]:
        return (f"water quality monitoring: no TCEQ SWQM station within {hit['searched_m'] / 1609.344:,.0f} mi of {where} (TCEQ SWQM stations, read {vint}) — "
                "the layer maps where TCEQ samples; its absence says nothing about the water's quality or about water under this parcel" + wqp.clause(lat, lon, wqpresults.clause))
    st, m = hit["nearest"]["station"], hit["nearest"]["m"]
    bits = [st.get("kind_name") or "water body not typed", "ambient monitoring" if st.get("ambient") else "not ambient monitoring", "active" if st.get("active") else "not active"]
    if st.get("segment"):
        bits.append(f"{'on' if st.get('on_segment') else 'near'} segment {st['segment']}")
    if st.get("usgs_gauge"):
        bits.append(f"co-located USGS gauge {st['usgs_gauge']}")
    return (f"water quality monitoring: nearest TCEQ SWQM station {_dist(m)} from {where} is {st['station']} {st.get('desc') or ''} ({'; '.join(bits)}); "
            f"{hit['within']} station{'s' if hit['within'] != 1 else ''} within 5 mi, {hit['active_within']} active" + tail + wqp.clause(lat, lon, wqpresults.clause))


def surface_rights_line(r: dict) -> str | None:
    """The nearest mapped point of a surface-water right (environment_bulk,
    from TCEQ's Water Rights Viewer) and the right's terms from TCEQ's
    water-rights workbook, read at render time (waterrights.py) by the
    right's instrument and number (P5452 and C5452 are two rights):
    issue date, the authorized diversion as the sum of its authorization
    lines, uses, priority date or Rio Grande class, basin, watermaster area.
    A neighbour's right: it confers nothing on this parcel, and the line
    says so every time. After the terms, what the holder REPORTED diverting
    under the right (waterrightsuse.py over data/water/water_rights_use.json:
    TCEQ's water use data files, the annual self-reported return, published
    through 2014 — reported use beside authorized use, never a measurement,
    and a year with no report never read as a year of no use)."""
    m, rid = _num(r.get("parcel.water_right_m")), r.get("parcel.water_right_id")
    if m is None:
        return None
    head = f"surface-water right {rid} has a mapped point {_dist(m)}" if rid else f"a surface-water right's mapped point {_dist(m)}"
    d = waterrights.describe(rid) if rid else {"found": False, "vintage": waterrights.meta().get("vintage")}
    if not d["found"]:
        vint = f" of {d['vintage']}" if d.get("vintage") else ""
        return head + f" (TCEQ Water Rights Viewer) — not in TCEQ's active or inactive water-rights workbook{vint}, so its terms are unread; a diversion permitted nearby, not this parcel's"
    e = d["entry"]
    bits = [waterrights.type_words(e.get("type")) + (f" issued {e['issued']}" if e.get("issued") else "")]
    if e.get("status") == "inactive":
        bits.insert(0, f"listed INACTIVE ({e.get('sub_status') or 'inactive'}" + (f", {e['cancelled']}" if e.get("cancelled") else "") + ")")
    af = lambda v: f"{v:,.0f}" if float(v) == int(float(v)) else f"{v:,.1f}"     # 368.5 stays 368.5, never a rounded 368
    if e.get("divert_af") is not None:
        bits.append(f"authorized diversion {af(e['divert_af'])} acre-ft/yr" + (f" over {e['lines']} authorization lines" if (e.get("lines") or 0) > 1 else ""))
    else:
        bits.append("no diversion amount on its lines")
    if e.get("consumptive_af") is not None:
        bits.append(f"consumptive {af(e['consumptive_af'])} acre-ft/yr")
    if e.get("storage_af") is not None:
        bits.append(f"storage {af(e['storage_af'])} acre-ft")
    if e.get("uses"):
        bits.append("for " + ", ".join(u.lower() for u in e["uses"][:4]) + (" and more" if len(e["uses"]) > 4 else ""))
    if e.get("priority"):
        bits.append(f"priority {e['priority']}" + (f" to {e['priority_latest']}" if e.get("priority_latest") and e["priority_latest"] != e["priority"] else ""))
    elif e.get("prio_class"):
        bits.append(waterrights.PRIO_CLASS.get(e["prio_class"], f"priority class {e['prio_class']}"))
    if e.get("basin"):
        bits.append(f"{e['basin']} basin")
    if e.get("wm_area"):
        bits.append("not in a watermaster area" if "NOT IN" in str(e["wm_area"]).upper() else f"{str(e['wm_area']).title()} watermaster area")
    return (head + ": " + ", ".join(bits) + f" (TCEQ water-rights database, {d.get('vintage') or 'undated'}) — a right held by its holder at its own point; "
            "it confers nothing on this parcel, and whether water is available to appropriate or a right is for sale is a TCEQ and Water Availability Model question"
            + waterrightsuse.clause(d.get("key")))


def watermaster_line(r: dict) -> str | None:
    """Whether the centroid lies in one of TCEQ's four watermaster areas and
    which adjudication watershed holds it (watermaster.py, read at render
    time from location.lat, location.lon; the county named from
    parcel.county). How surface-water diversions are administered here —
    never a right, a permit or water attached to this parcel."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    wm = watermaster.area_at(lat, lon)
    if wm is None:
        return None
    fd = watermaster.fd_watershed_at(lat, lon)
    vint = watermaster.meta().get("retrieved") or "undated"
    cty = r.get("parcel.county")
    where = f" in {cty} County" if _named(cty) else ""
    if wm:
        head = (f"surface-water administration: the centroid{where} lies in the {wm} Watermaster area, where TCEQ's watermaster allocates, "
                "monitors and enforces diversions under the existing rights")
    else:
        head = (f"surface-water administration: the centroid{where} lies in none of TCEQ's four watermaster areas (Rio Grande, South Texas, Concho, Brazos); "
                "diversions here are administered through TCEQ's water-rights permitting without a watermaster")
    fdp = f"; adjudication watershed {fd}" if fd else ("; outside every final-determination watershed TCEQ maps" if fd == "" else "")
    return (head + fdp + f" (TCEQ Water Rights Viewer, read {vint}) — how diversions are administered, not a right, a permit or water attached to this parcel; "
            "the water-rights line names the nearest mapped right and the rights line's terms are that holder's")


def ccn_release_line(r: dict) -> str | None:
    """CCN-release screening (ccnrelease.py, read at render time): whether a
    bounded water or sewer certificate covers the centroid, which acreage
    test the tract meets — 50 acres under Water Code §13.254(a-1), 25 acres
    under §13.2541 in the counties its 2020-census tests reach — and whether
    the big-city bar of §13.254(a-2) applies. It cannot see whether the tract
    is receiving service or sits in a platted subdivision that is, and says
    so: a screening of the statute's tests, never an entitlement."""
    # the fields the screen reads, named here so the marker audit can pair the row with its layers
    fields = ("parcel.water_ccn", "parcel.sewer_ccn", "parcel.gross_acres", "parcel.county", "parcel.in_city", "parcel.etj_of")
    sc = ccnrelease.screen({f: r.get(f) for f in fields if f in r})
    if sc is None or sc.get("status") == "no_table":
        return None
    if sc["status"] == "no_ccn":
        return ("CCN release: no bounded water or sewer certificate covers the centroid (PUC CCN layers), so there is nothing to petition release from — "
                "a provider would be found, not released; a facilities-only certificate would not show here")
    named = []
    for k in ("water", "sewer"):
        two = len(ccnprovider.parts(sc[k])) > 1           # two areas that overlap: a petition for each (2026-12-25)
        if sc[k]:
            named.append(f"{k} CCN{'s' if two else ''} {ccnprovider.said(sc[k])}"
                         + ("" if not two else " (the same)" if any("overlap" in x for x in named) else
                            " (their areas overlap here, and each would take a petition of its own)"))
    head = "CCN release screening (Water Code §13.254, §13.2541, as amended through 2023): " + " and ".join(named)
    # a standing bar controls: the acreage tests are not reached while it does
    paths = list(sc["paths"])                       # none where the roll carries no acreage, which "unread" says
    if sc["bars"] and not sc["open"]:
        paths = ["the acreage tests are not reached while that bar stands"]
    elif sc["bars"] and paths:
        several = sum(h in sc["open"] for h in sc["ccns"]) > 1
        paths = [f"for the certificate{'s' if several else ''} of {' and of '.join(sc['open'])}: " + "; ".join(paths)]
    bits = [*sc["bars"], *paths]
    tail = (" — unread here: " + "; ".join(sc["unread"]) +
            " — a screening of the statute's tests against the roll and the maps, not an entitlement; the petition, its clock and any compensation are the PUC's")
    return " · ".join([head, *bits]) + tail


def gauge_line(r: dict) -> str | None:
    """The nearest active USGS stream gauge (gauges.py, read at render time
    from the centroid: location.lat, location.lon) and its own flow record —
    the median, lowest and highest annual mean discharge over its complete
    water years (USGS's Water Data APIs, counted from USGS's statistics period
    as build_usgs_statistics_periods.py kept it from the retired statistics
    service), day-of-year statistics of USGS's approved daily flows for normal
    and dry years (flowstats.py), and the latest daily mean set against them with the last
    thirty days and the water year so far (gaugeconditions.py): USGS WaterWatch's
    five classes, the top one above the 90th percentile since round 8, step 74,
    every percentile computed from USGS's daily values over USGS's statistics
    period, but WaterServices' own 90th, as read, at the two gauges
    usgs_waterservices_p90.json holds. The river's
    measured flow at the gauge, which may not be
    the parcel's stream and is already appropriated to the rights TCEQ
    lists; never water available to this parcel."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = gauges.nearest(lat, lon)
    vint = gauges.meta().get("retrieved") or "undated"
    if hit is None:
        if not gauges.meta():
            return None
        return f"no active USGS stream gauge within {gauges.RADIUS_M / 1609.344:,.0f} mi of the centroid (USGS Water Data, list read {vint}) — the nearest stream is the streams line's; no measured flow nearby"
    g, m = hit["gauge"], hit["m"]
    head = f"nearest USGS stream gauge {g['no']} {g['name']} {_dist(m)}"
    fl = g.get("flow")
    if fl:
        span = f"{fl['from']}–{fl['to']}" if fl["from"] != fl["to"] else str(fl["from"])
        body = (f": median annual mean flow {fl['median_cfs']:,.0f} cfs over {fl['years']} complete water year{'s' if fl['years'] != 1 else ''} ({span}; "
                f"lowest {fl['min_cfs']:,.0f}, highest {fl['max_cfs']:,.0f}; {fl['latest_year']}: {fl['latest_cfs']:,.0f})")
        gap = fl.get("api_intervals_incomplete")             # USGS's Statistics API missing the daily mean's years here (build_gauges.py)
        if gap:
            body = (f": no annual mean flow figure — USGS's Statistics API holds daily-mean statistics for {gap['mean_years']} complete water "
                    f"year{'s' if gap['mean_years'] != 1 else ''} here against {gap['max_min_years']} of the gauge's own daily maximum and minimum, "
                    "so the annual means it serves are incomplete, not the river's record")
        # WHAT THE RECORD HAS BEEN, THEN WHETHER IT IS CHANGING, THEN THE DRY
        # YEARS — three different questions in that order. The trend clause sits
        # before the day-of-year statistics because it says so in its own words.
        body += gauges.trend_clause(g)
        body += flowstats.clause(g.get("no"), "the gauge")
        body += gaugeconditions.clause(g.get("no"))            # WHAT IT IS DOING NOW: the latest day against the climatology just stated (gaugeconditions.py)
    else:
        body = ": active, but no complete water year of daily flow in its record, so no flow figure"
    near = r.get("parcel.stream_name")                      # the streams line's reach, so the reader can see whether the gauge sits on it
    whose = f"which may not be the parcel's stream ({near} is the nearest mapped reach)" if _named(near) else "which may not be the parcel's stream (the streams line names that)"
    out = (head + body + f" (USGS Water Data, read {vint}) — the river's measured flow at the gauge, {whose} "
           "and is already appropriated to the rights TCEQ lists; not water available to this parcel, and not a right to divert")
    rec = floodstages.for_usgs(g.get("no"))
    nws = floodstages.describe(rec)
    if nws:
        fv = floodstages.meta().get("retrieved") or "undated"
        words = ", and the office's words for what floods near it" if floodstages.first_flooding(rec) else ""
        out += (f"; {nws} (NWS National Water Prediction Service, read {fv}) — impact stages the forecast office set for that gauge, "
                f"in gauge-datum feet{words}, not a finding about this parcel")
    return out


def reservoir_line(r: dict) -> str | None:
    """The nearest monitored reservoir (reservoirs.py, read at render time
    from location.lat, location.lon; TWDB Water Data for Texas) and its
    condition on the day TWDB reported: conservation storage against
    capacity, the share full, its purpose and the city it supplies, then
    the lake's storage history (reservoirhist.py: period of record, record
    low and high, the last ten years' share of readings below half). Beside
    it, the parcel's own nearest waterbody (parcel.waterbody_name) so the
    reader can see whether they are the same water. The reservoir's
    condition, never water available to this parcel."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = reservoirs.nearest(lat, lon)
    if hit is None:
        if not reservoirs.meta():
            return None
        return f"no TWDB-monitored reservoir within {reservoirs.RADIUS_M / 1609.344:,.0f} mi of the centroid (Water Data for Texas, read {reservoirs.meta().get('retrieved') or 'undated'})"
    v, m = hit["reservoir"], hit["m"]
    head = f"nearest monitored reservoir {v.get('full_name') or v.get('short_name') or v['key']} {_dist(m)}"
    bits = []
    pf, cs, cc, day = v.get("percent_full"), v.get("conservation_storage"), v.get("conservation_capacity"), v.get("timestamp")
    if pf is not None and cc:
        bits.append(f"{pf:g}% of conservation storage on {day or 'an undated day'} ({cs:,.0f} of {cc:,.0f} acre-ft)")
    elif v.get("flood_control_lake"):
        vol = v.get("volume")                # none read is said so, where it printed 0 acre-ft (2026-12-19)
        held = f"{vol:,.0f} acre-ft held" if isinstance(vol, (int, float)) else "no volume reading"
        bits.append(f"a flood-control lake, normally empty — {held} on {day or 'an undated day'}")
    else:
        bits.append(f"no percent-full reading on {day or 'an undated day'}")
    purpose = []
    if v.get("water_supply"):
        purpose.append("water supply" + (f" for {', '.join(v['supplies'])}" if v.get("supplies") else ""))
    if v.get("flood_control_lake") or v.get("flood_control"):
        purpose.append("flood control")
    if purpose:
        bits.append(" and ".join(purpose))
    if v.get("basin"):
        bits.append(f"{v['basin']} basin")
    near = r.get("parcel.waterbody_name")
    same = f"; the parcel's nearest mapped waterbody is {near}" if _named(near) else ""
    hist = reservoirhist.clause(v.get("key"))
    return (head + ": " + ", ".join(bits) + f" (TWDB Water Data for Texas, read {reservoirs.meta().get('retrieved') or 'undated'}){hist}{same} — "
            "the reservoir's condition on that day, held under the operating authority's own rights; not water available to this parcel, and a supply contract is that authority's and TCEQ's to give")


def dams_line(r: dict) -> str | None:
    """The dams of USACE's National Inventory of Dams within five miles of the centroid (nidams.py over
    data/water/nid_dams.json: the NID's Texas rows as Esri's federal data team publishes them, read at render time from
    location.lat and location.lon; the county named from parcel.county): how many by hazard potential and within a
    mile; the nearest and, where it is another, the nearest of high hazard potential, each with its NID id, its name
    where every owner is public, the distance, river, height, storage and year, the hazard potential, the condition
    assessment, the last inspection, an Emergency Action Plan the record shows, an operational status other than
    normal, the regulator and an NRCS authority. Hazard potential is the consequence downstream of a failure, not the
    dam's condition; a dam's distance does not say whether the parcel lies below it. Silent without a position or the
    store."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    cty = r.get("parcel.county")
    return nidams.describe(lat, lon, str(cty) if _named(cty) else None)


def unique_sites_line(r: dict) -> str | None:
    """The nearest site the Legislature designated as of unique value for a reservoir, or the 2027 State Water Plan
    recommends it designate, within 15 mi of the centroid, and the nearest river or stream segment of unique ecological
    value, designated or recommended, within 3 mi (unique_sites.py over data/water/unique_sites.json, TWDB's file of
    them with its stream statuses set from S.B. 3, H.B. 1016 and the plans; read at render time from location.lat and
    location.lon). A site's point, never its pool: the line does not say whether the parcel lies in a future lake. A
    site S.B. 3 designated carries § 16.051(g-1)'s end of 2015-09-01 unless a sponsor voted to spend, which the file
    does not record. Silent where neither lies within reach."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return unique_sites.clause(lat, lon) or None


def drought_line(r: dict) -> str | None:
    """The county's US Drought Monitor status on the latest weekly map
    (drought.py, read at render time by parcel.county): the deepest category
    covering at least half the county, the share of the county at each
    level, and whether it deepened or eased against the map thirteen weeks
    earlier. County-scale and weekly — a map, not a measurement at this
    parcel, and nothing about a well, a right or a reservoir."""
    county = r.get("parcel.county")
    if not county:
        return None
    st = drought.status(county)
    if st is None:
        if not drought.meta():
            return None
        return None
    names = drought.meta().get("levels") or {}
    cum = st["cumulative"]
    cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    week = f"week of {st['valid_start']}" if st.get("valid_start") else f"map {st['map']}"
    if st["worst"]:
        head = f"drought ({week}): {st['worst']} {names.get(st['worst'], '')} over at least half of {cty} County"
    elif cum.get("D0", 0) > 0:
        head = f"drought ({week}): dry conditions on part of {cty} County"
    else:
        head = f"drought ({week}): none of {cty} County is in drought or abnormally dry"
    shares = ", ".join(f"{lv} or worse {cum[lv]:.0f}%" for lv in ("D0", "D1", "D2", "D3", "D4") if cum.get(lv, 0) > 0)
    order = ["", "D0", "D1", "D2", "D3", "D4"]
    a, b = order.index(st.get("worst_earliest") or ""), order.index(st.get("worst") or "")
    if st["weeks"] > 1:
        trend = ("deepened" if b > a else "eased" if b < a else "held") + f" since the map of {st['earliest_map'][:4]}-{st['earliest_map'][4:6]}-{st['earliest_map'][6:]} ({st['weeks']} weekly maps)"
    else:
        trend = "one weekly map held, no trend"
    # THE WEEK, THEN THE QUARTER-CENTURY. Everything above is this week's map and
    # the quarter behind it, which is the wrong time-scale for someone deciding
    # whether to hold a tract for twenty years. droughthistory adds how often it
    # is dry here across the whole Drought Monitor record.
    return (head + (f" — shares of the county's area: {shares}" if shares else "") + f" — {trend}"
            f" (US Drought Monitor county statistics, read {drought.meta().get('retrieved') or 'undated'}) — a county-scale weekly map, not a measurement at this parcel; "
            "it says nothing about a well, a right or a reservoir here"
            + droughthistory.clause(county)
            # THE CENTURY BEHIND THE QUARTER-CENTURY. NOAA's Palmer index for the county (nclimdiv.py) runs from 1895 and holds the
            # 1950s drought of record the Drought Monitor cannot: the latest month with NCEI's class, the share of months in drought,
            # the longest spell, the record's low beside the 1950s' and 2011's — a county-scale monthly index, not a measurement here.
            + nclimdiv.clause_drought(county))


def _deaths(n: int) -> str:
    return f"{n:,} death{'s' if n != 1 else ''}"


def flood_history_line(r: dict) -> str | None:
    """Flood history from NOAA's Storm Events Database (flood_events.py,
    read at render time from location.lat, location.lon and parcel.county):
    the flood, flash flood, coastal flood and storm surge reports whose
    position lies within 2 mi of the centroid, the latest of them, and the
    county's whole record since 1996 — events, storms, deaths and the latest;
    then the USGS high-water marks surveyed within 1 mi (high_water_marks.json:
    Harvey, July 2025 and the March 2016 Sabine flood), the nearest with its
    flood, waterbody, water elevation and height above the ground where the
    crew measured it. Then FEMA's multiple-loss file (nfip_multiple_loss.json):
    the structures with repeated NFIP flood claims FEMA places in the parcel's
    census tract (parcel.tract_geoid) by geocoded address, how many are
    flagged severe repetitive loss, mitigated or rated outside the Special
    Flood Hazard Area, the latest loss, and the county's count. Then FEMA's
    disaster assistance registrations with flood damage in that tract
    (flood_assistance.json), for each Texas flood disaster since 2015 that
    opened individual assistance: how many, how many of them FEMA recorded
    with water 2 ft deep or more and how many destroyed, and the county's
    disasters with none there or none counted yet; one FEMA filed on 2010
    census tracts is read on the 2010 tracts covering the parcel's. A report
    is where an NWS office says flooding was observed, a mark where water
    once reached, a count where claims were paid and a registration where a
    household asked for help, not the flood's extent: not a flood zone
    determination, and not a finding that this parcel flooded."""
    m_ = flood_events.meta()
    if not m_:
        return None
    lat, lon = r.get("location.lat"), r.get("location.lon")
    county = r.get("parcel.county")
    if (lat is None or lon is None) and not county:
        return None
    per = m_.get("period") or ["1996", "?"]
    src = f"NOAA Storm Events, {str(per[0])[:4]} to {str(per[1])[:7]}, read {m_.get('retrieved') or 'undated'}"
    parts = []
    if lat is not None and lon is not None:
        near = flood_events.near(lat, lon)
        if near:
            s_ = flood_events.summary(near)
            la = s_["latest"]
            place = f" near {str(la['place']).title()}" if la.get("place") else ""
            dead = f", {_deaths(s_['deaths'])} recorded with them" if s_["deaths"] else ""
            parts.append(f"{s_['events']:,} flood report{'s' if s_['events'] != 1 else ''} within 2 mi of the centroid "
                         f"({flood_events.kinds(s_['by_type'])}{dead}), the latest a {flood_events.LABEL[la['type']]} on "
                         f"{la['begin']}{place}, {_dist(la['m'])} away")
        else:
            parts.append("no flood report within 2 mi of the centroid")
    if county:
        cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
        s_ = flood_events.county_summary(county)
        if s_:
            la = s_["latest"]
            parts.append(f"{cty} County's record: {s_['events']:,} events in {s_['episodes']:,} storms "
                         f"({flood_events.kinds(s_['by_type'])}), {_deaths(s_['deaths']) if s_['deaths'] else 'no deaths'}, the latest a "
                         f"{flood_events.LABEL[la['type']]} on {la['begin']}")
        else:
            parts.append(f"{cty} County's record holds no flood event")
    if lat is not None and lon is not None and flood_events.marks_meta():
        mk = flood_events.marks_near(lat, lon)
        if mk:
            k = mk[0]
            evs = sorted({x["event"] for x in mk if x.get("event")})
            hgt = f", {k['height_above_ground_ft']:,.1f} ft above the ground" if k.get("height_above_ground_ft") is not None else ""
            elev = (f": water reached {k['elev_ft']:,.1f} ft {k.get('datum') or 'on the filed datum'}{hgt}"
                    if k.get("elev_ft") is not None else "")
            on = f" on {k['waterbody']}" if k.get("waterbody") else ""
            src_ev = f"from {evs[0]}" if len(evs) == 1 else f"from {', '.join(evs)}"
            which = "" if len(evs) == 1 else f" ({k.get('event') or 'event unnamed'})"
            parts.append(f"{len(mk):,} USGS high-water mark{'s' if len(mk) != 1 else ''} within 1 mi, {src_ev}; the nearest "
                         f"{_dist(k['m'])} away{on}{which}{elev}")
    ml_part = _multiple_loss_part(r.get("parcel.tract_geoid"), county)
    if ml_part:
        parts.append(ml_part)
    fa_part = _assistance_part(r.get("parcel.tract_geoid"), county)
    if fa_part:
        parts.append(fa_part)
    return (f"flood history ({src}): " + "; ".join(parts) + " — reported positions and counts, not flood extents: "
            "not a flood zone determination and not a finding that this parcel flooded")


ASSIST_SHOWN = 5             # the disasters the flood history line names; any more are counted together


def _names(xs) -> str:
    xs = [str(x) for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def _assistance_part(tract, county) -> str | None:
    """FEMA's disaster assistance registrations with flood damage in the parcel's census tract, by flood disaster."""
    am = flood_events.assistance_meta()
    a = flood_events.assistance(tract) if am else None
    if a is None:
        return None
    cty = re.sub(r"\s+county$", "", str(county or "").strip(), flags=re.I)
    where = f"{cty} County" if cty else "the parcel's county"
    head = (f"FEMA disaster assistance registrations with flood damage recorded (OpenFEMA, read "
            f"{am.get('retrieved') or 'undated'}; households that applied for help, not every flooded home)")
    since = am.get("since_fy") or 2015
    tail = []
    if a["pending"]:
        it = "it" if len(a["pending"]) == 1 else "them"
        tail.append(f"{_names(a['pending'])} not yet counted, FEMA's file recording no flood damage for {it} so far")
    rows = a["counted"]
    if not rows:
        k, total = len(a["none"]), int(am.get("disasters") or 0)
        if k == 1:
            body = f"none in the parcel's census tract after {a['none'][0]}, which opened individual assistance in {where}"
        elif k:
            body = (f"none in the parcel's census tract after the {k} flood disasters since {since} that opened "
                    f"individual assistance in {where}")
        else:
            other = total - len(a["pending"])
            body = (f"none of the {'other ' if a['pending'] else ''}{other} Texas flood disaster{'s' if other != 1 else ''} "
                    f"since {since} with individual assistance opened it in {where}")
        return f"{head}: " + "; ".join([body] + tail)
    top = {x["number"] for x in sorted(rows, key=lambda x: -x["counts"]["flooded"])[:ASSIST_SHOWN]}
    bits = []
    for x in rows:
        if x["number"] not in top:
            continue
        c = x["counts"]
        two, gone = c.get("depth_2ft") or 0, c.get("destroyed") or 0
        of = (f", {two:,} of them with water 2 ft deep or more" + (f" and {gone:,} destroyed" if gone else "") if two
              else f", {gone:,} of them destroyed" if gone else "")
        bits.append(f"{c['flooded']:,} after {x['name']}{of}")
    rest = [x for x in rows if x["number"] not in top]
    if rest:
        bits.append(f"{sum(x['counts']['flooded'] for x in rest):,} more after {len(rest)} other "
                    f"disaster{'s' if len(rest) != 1 else ''}")
    if len(a["none"]) == 1:
        bits.append(f"none after {a['none'][0]}, another flood disaster that opened individual assistance in {where}")
    elif a["none"]:
        bits.append(f"none after {len(a['none'])} other flood disasters that opened individual assistance in {where}")
    old = {x["basis"] for x in rows} - {"tract"}
    if old:
        bits.append("the disasters FEMA filed on 2010 census tracts counted on the 2010 "
                    f"tract{'s' if '2010 tracts' in old else ''} covering the parcel's tract")
    return f"{head} in the parcel's census tract: " + "; ".join(bits + tail)


def _multiple_loss_part(tract, county) -> str | None:
    """FEMA's structures with repeated NFIP flood claims in the parcel's tract, and the county's count."""
    mm = flood_events.multiple_loss_meta()
    if not mm:
        return None
    ml = flood_events.multiple_loss(tract) if tract else None
    mc = flood_events.multiple_loss_county(county) if county else None
    cty = re.sub(r"\s+county$", "", str(county or "").strip(), flags=re.I)
    head = f"FEMA's multiple-loss file (as of {mm.get('source_as_of') or 'undated'})"
    in_cty = f"{mc['structures']:,} in {cty} County" if mc else ""
    old = flood_events.multiple_loss_2010(tract) if tract else None
    old_part = (f"; and {old['structures']:,} structure{'s' if old['structures'] != 1 else ''} filed under the 2010 census "
                f"tract{'s' if old['tracts'] != 1 else ''} that "
                f"covered it, counted over {'that whole older tract' if old['tracts'] == 1 else 'those whole older tracts'}"
                if old else "")
    if ml:
        n = ml["structures"]
        bits = [f"{ml[k]:,} {label}" for k, label in (("nfip_srl", "flagged severe repetitive loss"),
                                                     ("mitigated", "mitigated"),
                                                     ("outside_sfha", "rated outside the Special Flood Hazard Area"))
                if ml.get(k)]
        inner = f" ({', '.join(bits)})" if bits else ""
        last = f", the latest loss {ml['latest_loss']}" if ml.get("latest_loss") else ""
        return (f"{head} places {n:,} structure{'s' if n != 1 else ''} with repeated NFIP flood claims in the parcel's "
                f"census tract by geocoded address{inner}{last}" + old_part + (f"; {in_cty}" if in_cty else ""))
    if tract and old:
        return (f"{head} places none under the parcel's 2020 census tract{old_part.replace('; and ', ', and ', 1)}"
                + (f"; {in_cty}" if in_cty else ""))
    if tract:
        return f"{head} places none in the parcel's census tract" + (f" and {in_cty}" if in_cty else
                                                                     f" and none in {cty} County" if cty else "")
    if mc:
        return (f"{head} holds {mc['structures']:,} structure{'s' if mc['structures'] != 1 else ''} with repeated "
                f"NFIP flood claims in {cty} County")
    return None


def nfip_community_line(r: dict) -> str | None:
    """The NFIP standing of the community the parcel lies in (nfip_communities.py, read at render time from FEMA's NFIP
    Community Status Book): the city whose limits hold the centroid (parcel.in_city), else the county's community —
    whether it participates and in which program, its flood map's date, its Community Rating System class and the
    premium discounts that class gives, or its sanction. The community's standing, never the parcel's flood zone.
    Silent without the store or a county."""
    county = r.get("parcel.county")
    m_ = nfip_communities.meta()
    if not county or not m_:
        return None
    parts = nfip_communities.parcel_parts(county, r.get("parcel.in_city"))
    if not parts:
        return None
    take = nfip_communities.takeup_clause(county)
    if take:
        parts.append(take)
    return (" · ".join(parts) + " — FEMA's NFIP Community Status Book, hazard mitigation plans and residential take-up "
            f"(OpenFEMA), read {m_.get('retrieved') or 'undated'}: the community's standing in the program, not the parcel's "
            "flood zone")


def coastal_barrier_line(r: dict) -> str | None:
    """Where the parcel stands to the John H. Chafee Coastal Barrier Resources System (coastalbarrier.py over
    data/overlays/cbrs.geojson, USFWS's prohibition-date polygons, read at render time from location.lat, location.lon and
    parcel.gross_acres): inside a unit, its number, name and type, the date federal flood insurance stopped covering new
    construction there and, for a System Unit, the date the other federal spending prohibitions began, in FWS's words,
    with the centroid's distance to the unit's mapped boundary (within 20 feet, FWS's buffer zone, its data are not for an
    in/out determination); outside every unit, the nearest within the parcel's reach. The official CBRS maps control and
    FWS makes the official determination; not a flood zone. Silent inland and without the layer."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    w = coastalbarrier.where(lat, lon, r.get("parcel.gross_acres"))
    return coastalbarrier.describe(w) if w else None


def flood_plan_line(r: dict) -> str | None:
    """What the amended 2023 regional flood plans list for the parcel's county (flood_plan.py, read at render time from
    TWDB's compiled list, keyed by parcel.county): the flood mitigation projects with their estimated cost, types, the
    largest and the plans' funding field; the flood management evaluations and strategies with their cost. A plan's
    recommendations, not funded or built works, and the county's list, never a finding about the parcel. Then what
    TWDB's Flood Infrastructure Fund has committed in the county (flood_funding.py, read at render time from the data
    behind TWDB's FIF Project Reporting Dashboard): the total by grant and loan, the projects, the largest and how many
    commitments have not yet closed, said as money committed to an authority's project, not a finished work. Then the
    FEMA Flood Mitigation Assistance projects TWDB maps in the county (flood_fma.py, its 2015-2022 applications), said
    as grants a community applies for, where there are any. Then the flood work FEMA's Hazard Mitigation Assistance has
    funded naming the county (hma_mitigation.py, OpenFEMA's subapplications across its mitigation programs): buyouts,
    elevations, floodproofing and flood control projects, said as grants a community applied for, with a buyout's land
    kept as open space for good, where there are any. Then the floodplain management practices the plans' planning
    group recorded for the parcel's community, the city whose limits hold the centroid (parcel.in_city) else the county
    (floodplain_practices.py, from TWDB's State Flood Plan viewer): regulations, the minimum regulations Water Code
    § 16.3145 asks for, NFIP participation set beside FEMA's Community Status Book, higher standards, the levels of
    enforcement and of practices, and a stormwater or drainage fee, said as the group's entry, not a review of the
    ordinance. Silent without the plans' store or a county."""
    county = r.get("parcel.county")
    m_ = flood_plan.meta()
    if not county or not m_:
        return None
    c = flood_plan.county(county)
    cty = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    body = flood_plan.summary(c) if c else f"{cty} County: no project, evaluation or strategy in the plans' list"
    ff = flood_funding.clause(county)
    fm = flood_fma.clause(county)
    hm = hma_mitigation.clause(county)
    fp = floodplain_practices.clause(county, r.get("parcel.in_city"))
    return (f"regional flood plans (TWDB's compiled list from the amended 2023 plans, read {m_.get('retrieved') or 'undated'}): "
            f"{body} — the plans' recommendations and estimated costs, not funded or built works" + (f"; {ff}" if ff else "")
            + (f"; {fm}" if fm else "") + (f"; {hm}" if hm else "") + (f"; {fp}" if fp else ""))


def flash_flood_risk_line(r: dict) -> str | None:
    """TWDB's Senate Bill 3 flash flood screening at the parcel's 1 km cell (flashflood.py over
    data/water/flash_flood_risk.json, read at render time from location.lat and location.lon): the cell's Flash Flood
    Hazard Index and TWDB's class for it, whether the cell holds part of TWDB's provisional Flash Flood Risk Area and of
    which kinds (buildings at moderate to high hazard, a park, a camp, campground or RV park, in the 0.2 percent annual
    chance floodplain), and the buildings and population TWDB counts in the cell's 500-year floodplain. A provisional
    1 km screening of where outdoor warning sirens may be warranted in the 30 counties of the July 2025 disaster
    declaration: TWDB says not for site-specific or parcel-level determinations, and absence is not absence of risk; a
    required siren is the city's or the county's to install. Silent outside the grid and without the store."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    c = flashflood.cell(lat, lon)
    return flashflood.describe(c) if c else None


def low_water_crossings_line(r: dict) -> str | None:
    """The low water crossings the 2023 regional flood plans map near the parcel (low_water_crossings.py over
    data/water/low_water_crossings.json, TWDB's State Flood Plan viewer, read at render time from location.lat and
    location.lon): how many lie within 3 mi of the centroid and the nearest, its kind (a roadway stream crossing, a
    roadway segment or other, with the planning group's description where it gave one), the annual chance of the flood
    the plans put it in and the flood risk types recorded; with none inside 3 mi, the nearest within 10. A planning
    group's inventory of the crossings its existing-condition flood hazard reaches, not a closure record, and a road it
    misses is not shown to stay dry. Silent without the store or a position."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return low_water_crossings.clause(lat, lon) or None


def impaired_line(r: dict) -> str | None:
    """The nearest water body TCEQ's current Integrated Report lists as
    impaired (impaired.py, read at render time from location.lat,
    location.lon): the segment, its basin, the uses it fails, the report
    year and the distance — with the parcel's own nearest mapped reach
    (parcel.stream_name) beside it. Nearness to a listed segment, nothing
    more: not a finding about this parcel's water, well or runoff."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = impaired.nearest(lat, lon)
    m_ = impaired.meta()
    if hit is None:
        if not m_:
            return None
        yrs = "/".join(str(y) for y in (m_.get("report_years") or [])) or "current"
        return f"no water body listed as impaired within {impaired.RADIUS_M / 1609.344:,.0f} mi of the centroid (TCEQ Integrated Report {yrs}, read {m_.get('retrieved') or 'undated'}) — a statement about TCEQ's list, not about water here"
    sg, m = hit["segment"], hit["m"]
    kind = "reservoir" if sg.get("kind") == "reservoir" else "stream segment"
    where = "the centroid is inside it" if m == 0 else _dist(m)
    size = f", {sg['size']:,.0f} {sg['size_unit'].lower()}" if sg.get("size") and sg.get("size_unit") else ""
    uses = ", ".join(sg.get("uses") or []) or "a use the list does not name"
    near = r.get("parcel.stream_name")
    reach = f"; the parcel's nearest mapped reach is {near}" if _named(near) else ""
    return (f"nearest impaired water: {sg.get('name') or 'unnamed'} ({kind} {sg.get('seg_id')}, {sg.get('basin') or 'basin unstated'}{size}) {where}, "
            f"listed for {uses} (TCEQ Integrated Report {sg.get('ir_year') or 'current'}, 303(d), read {m_.get('retrieved') or 'undated'}){reach} — "
            "a segment TCEQ lists as not meeting a use; nearness to it is not a finding about this parcel's water, well or runoff")


def tmdl_watershed_line(r: dict) -> str | None:
    """Whether the centroid lies in the watershed of one of TCEQ's total maximum daily loads (tmdlmap.py over
    data/overlays/tmdl_watersheds.geojson: TCEQ's TMDL map service with the dates of TCEQ's summary of completed
    TMDLs, read at render time from location.lat and location.lon): each TMDL project watershed holding it, with
    TCEQ's TMDL id, the pollutant, the fiscal year of adoption and the I-Plan; each assessment unit watershed, with
    its segment and the dates TCEQ adopted and EPA approved its TMDL and approved its I-Plan; each I-Plan area. What
    a TMDL and an I-Plan are in TCEQ's words, and its allocations in EPA's; a watershed is TCEQ's drawing of the land
    that drains to the water body, not a finding about this parcel's water. Silent outside every watershed, without a
    position or the layer."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return tmdlmap.describe(lat, lon)


def rainfall_line(r: dict) -> str | None:
    """The 1981–2010 annual precipitation normal for the one-inch band the
    centroid falls in (rainfall.py over TWDB's NRCS/PRISM shapefile, read at
    render time from location.lat, location.lon), beside the county's
    drought week (parcel.county through the drought line) for the reader
    who wants both. A 30-year normal for a band, never a measurement at
    this parcel."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    n = rainfall.normal_inches(lat, lon)
    if n is None:
        return None
    vint = (n.get("meta") or {}).get("vintage") or "TWDB shapefile"
    cty = r.get("parcel.county")
    where = f" for the band the centroid falls in{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    return (f"mean annual precipitation about {n['inches']} in — the 1981–2010 normal (NRCS/PRISM, {vint}){where}; a 30-year average for a "
            "one-inch band, not a measurement at this parcel and not this year's rain (the drought line says this week)"
            # The current normal period, the grid rather than bands, and the months
            # beside the year (prismnormals.py). Both periods are reported; a normal
            # that moved between them is information, not an error to reconcile.
            + prismnormals.clause(lat, lon, band_in=n.get("inches"))
            # A groundwater district's OWN rainfall table for the county (districtrainfall.py): a station's record and a
            # volunteer-gauge county average as the District names them — context for the county, never rain at the parcel.
            + districtrainfall.clause(cty)
            # The nearest NOAA GHCN-Daily station within 25 mi with five complete years (ghcnprecip.py): its last complete
            # year against its median, its extremes, NOAA's flags — a station's observed totals as the county's context, never rain at the parcel.
            + ghcnprecip.clause(lat, lon)
            # NOAA's county series (nclimdiv.py): the county's monthly precipitation since 1895 as NCEI estimates it for the county's
            # area — the last complete year against the median, the extremes, the year to date — an estimate for the county, never rain at the parcel.
            + nclimdiv.clause_rainfall(cty))


def springs_line(r: dict) -> str | None:
    """The nearest spring the USGS has registered (springs.py, read at render
    time from location.lat, location.lon) — its name, site number, distance,
    the USGS local aquifer code where one was assigned, and how many listed
    springs lie within 6 mi — beside the parcel's own groundwater district
    (parcel.gcd), because springs are where district rules bite hardest. A
    registered point at its recorded coordinates: not a statement that it
    flows today, and nothing about water under this parcel. USGS's own field
    measurements at the spring (springmeasure.py) follow the day-of-year
    record, then the nearest gauged spring's daily record (springflow.py)."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = springs.nearest(lat, lon)
    m_ = springs.meta()
    if hit is None:
        if not m_:
            return None
        return f"no USGS-registered spring within {springs.RADIUS_M / 1609.344:,.0f} mi of the centroid (USGS site list, read {m_.get('retrieved') or 'undated'}) — a statement about the register, not about water here" + springmeasure.clause(lat, lon) + springflow.clause(lat, lon)
    sp, m, n = hit["spring"], hit["m"], hit["within"]
    aq = f", USGS local aquifer {sp['aquifer']} ({sp['aquifer_cd']})" if sp.get("aquifer") else (f", USGS local aquifer code {sp['aquifer_cd']}" if sp.get("aquifer_cd") else "")
    more = f"; {n - 1} other registered spring{'s' if n - 1 != 1 else ''} within {springs.RADIUS_M / 1609.344:,.0f} mi" if n > 1 else ""
    gcd = r.get("parcel.gcd")
    who = ((f" — the district here is {_parts(gcd)[0]}" if len(_parts(gcd)) == 1 else
            f" — the districts here are {_names_said(_parts(gcd))}") if _named(gcd) else "")
    flow = flowstats.clause(sp.get("no"), "this spring")
    visits = springmeasure.clause(lat, lon, sp.get("no"))   # USGS's field measurements at this spring, else the nearest measured spring within 10 mi (springmeasure.py)
    daily = springflow.clause(lat, lon, sp.get("no"))       # the nearest GAUGED spring's daily record (springflow.py), which may be another spring
    return (f"nearest USGS-registered spring: {sp.get('name') or 'unnamed'} (site {sp.get('no')}) {_dist(m)}{aq}{more} (USGS site list, read {m_.get('retrieved') or 'undated'}){who}"
            + flow + visits + " — a registered point at its recorded coordinates; whether it flows today is unread"
            + (", though the record above says what it has done" if flow else (", though the visits above say what USGS found when it came" if visits else "")) + ", and it says nothing about water under this parcel" + daily)


def design_storm_line(r: dict) -> str | None:
    """NOAA Atlas 14's 24-hour rainfall depths for the 2-, 10-, 25-, 100- and
    500-year return periods at the 30-arc-second cell the centroid falls in
    (designstorm.py, read at render time from location.lat, location.lon),
    named beside the county (parcel.county). A precipitation-frequency
    estimate for a grid cell, never a drainage design or a flood finding:
    the county's or city's drainage criteria name the storm a plan carries."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    d = designstorm.depths(lat, lon)
    if d is None:
        return None
    parts = [f"{ari}-year {d[f'{ari}yr']:.1f} in" for ari in (2, 10, 25, 100, 500) if d.get(f"{ari}yr") is not None]
    if not parts:
        return None
    cty = r.get("parcel.county")
    where = f" at the 30-arc-second grid cell the centroid falls in{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    return (f"design storm: {d.get('duration', '24-hour')} rainfall of {', '.join(parts)}{where} (NOAA Atlas 14 Volume 11, 2018) — "
            "precipitation-frequency estimates for a cell about 800 m across, with NOAA's 90% confidence limits published separately; "
            "not a drainage design and not a flood finding: the county's or city's drainage criteria name the storm a plan must carry")


def water_system_line(r: dict) -> str | None:
    """The public water system whose mapped service area holds the centroid
    (pwsarea.py over TWDB's provisional water service boundaries, read at
    render time from location.lat, location.lon), with that system's own
    SDWIS inventory, said beside the CCN the utilities line carries
    (parcel.water_ccn), then that system's drought restrictions, TWDB water
    loss audit, TWDB conservation reporting (conservation.py: the total GPCD
    the system reported, the goals it set for itself, the practices it
    reported implementing and which TWDB reports it must file) and UCMR
    results, and what that system OPERATES (pwsfacilities.py over
    data/pws/facilities.json: active wells, intakes, plants and storage from
    EPA SDWIS, and whether the system produces any water at all or buys
    every drop from a named seller). A facility count is an inventory and
    never a capacity — SDWIS carries no design flow, and who it already
    serves (pwsconnections.py over data/water/pws_connections.json: metered
    connections and volume by customer class from TWDB's categorical
    report, so a utility that already meters industrial customers is
    distinguished from one that has only served houses), and how peaked its
    year is (municipalintake.py over data/water/municipal_intake.json:
    the heaviest month against the average reporting month, from TWDB's
    monthly intake report — intake, never capacity, and never described
    from a filing more than two years old), and what its taps showed (pwslcr.py
    over data/water/pws_lcr.json: the 90th-percentile lead, and copper where
    the state reports it, across the homes sampled in each round of SDWIS's
    lead-and-copper record — a statistic over the sampled homes' plumbing,
    never a measurement at any property, a recorded zero read as a nondetect
    and never as a measured zero), and how its plant was FOUND on inspection
    (pwssitevisits.py over data/water/pws_site_visits.json: each sanitary
    survey's grade for the source, treatment, storage, pumps, distribution,
    management, compliance, data, security and finances from SDWIS's site
    visits — the inspector's finding about the plant on the day, never a
    measurement of the water or a statement about supply), and what it was CITED
    for and told to fix (pwscompliance.py over data/water/pws_compliance.json:
    every SDWIS violation with its category, health-based flag, contaminant,
    period and return-to-compliance date, and the milestones reached — the
    corrective action after a survey's significant deficiency, corrosion
    control, lead service line replacement — a record of what the system
    failed to do or exceeded, never a measurement of today's water), and what the
    state DID about it (pwsenforcement.py over data/water/pws_enforcement.json:
    formal notices, administrative orders, boil-water orders, hook-up bans,
    court actions and the recorded outcomes — the state's dated responses,
    never a measurement of the water). A mapped area is where
    a utility reports serving — never a will-serve, an available-capacity
    figure or a tap; a reported GPCD is municipal per-capita use and a GPCD
    goal is not a limit."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    areas = pwsarea.areas_at(lat, lon)
    if areas is None:
        return None
    m = pwsarea.meta()
    vint = m.get("retrieved") or "undated"
    ccn = r.get("parcel.water_ccn")
    ccn_note = ((f"; the utilities line's water CCN ({ccnprovider.said(ccn)}) is the right to serve, which this map "
                 "does not settle"
                 if len(ccnprovider.parts(ccn)) == 1 else
                 f"; the utilities line's water CCNs ({ccnprovider.said(ccn)}) are each a right to serve, which this "
                 "map does not settle") if _named(ccn)
                else "; the utilities line says whether any water CCN covers the centroid, which this map does not settle")
    # WHO ELSE COULD BUILD OR PRICE A SUPPLY HERE. Districts, rate-regulated
    # utilities and desalination plants are COUNTY facts, so they belong on this
    # line whether or not the centroid falls inside a mapped service area — a
    # tract outside every boundary is exactly the one whose reader needs to know
    # a municipal utility district already operates in the county. Each store was
    # acquired, counted in the coverage matrix and read by nothing until the gap
    # inventory measured it (platform/docs/water-gaps.md).
    # Each of these opens with a capital and ends with a full stop, so they chain
    # cleanly with each other but NOT with the caller's text, which does not end
    # in one. Without the stop the line read "...which this map does not settle
    # Loving County holds 1 state-registered water district", two sentences run
    # together at the join.
    _infra = (waterinfra.districts_clause(r.get("parcel.county"))
              + waterinfra.puc_clause(r.get("parcel.county"))
              + waterinfra.desal_clause(r.get("parcel.county"), lat, lon))
    _infra = ("." + _infra) if _infra else ""
    if not areas:
        # HOW MANY SYSTEMS HAVE NO BOUNDARY AT ALL (gap pws_areas). A boundary is the system's own submission, and some
        # active community systems have made none, so an outside here can be an unmapped system's area.
        cov = pwsarea.community_coverage()
        unm = (f"; {cov['unmapped']:,} of the {cov['active_community']:,} systems SDWIS lists as active community water "
               f"systems {'has' if cov['unmapped'] == 1 else 'have'} none on it" if cov.get("unmapped") else "")
        return (f"water system: the centroid lies outside every mapped public water system service area TWDB holds "
                f"({m.get('features', 0):,} provisional boundar{'y' if m.get('features', 0) == 1 else 'ies'}, read {vint}{unm}) — no utility reports serving here on its own map; "
                f"not evidence that none could{ccn_note}"
                + pwsfacilities.county_clause(r.get("parcel.county")) + pwslcr.county_clause(r.get("parcel.county")) + pwssitevisits.county_clause(r.get("parcel.county")) + pwscompliance.county_clause(r.get("parcel.county")) + pwsenforcement.county_clause(r.get("parcel.county")) + _infra)
    parts = []
    for a in areas[:2]:
        s = pwsarea.system(a["pwsid"])
        facts = pwsarea.describe_system(s)
        when = f", boundary updated {a['updated']}" if a.get("updated") else ""
        flag = "" if a["active"] else " (TWDB flags the boundary inactive)"
        parts.append(f"{a['pwsid']} {a['name']}{flag}{when}" + (f" — SDWIS: {facts}" if facts else " — no SDWIS inventory record read") + pwsfacilities.clause(a["pwsid"]) + pwswells.clause(a["pwsid"]) + pwsconnections.clause(a["pwsid"]) + municipalintake.clause(a["pwsid"]) + pwslcr.clause(a["pwsid"]) + pwssitevisits.clause(a["pwsid"]) + pwscompliance.clause(a["pwsid"]) + pwsenforcement.clause(a["pwsid"]) + pwsrestrict.clause(a["pwsid"]) + waterloss.clause(a["pwsid"]) + conservation.clause(a["pwsid"]) + ucmrresults.clause(a["pwsid"]) + planreviews.clause(a["pwsid"]))
    more = f"; {len(areas) - 2} more overlapping area{'s' if len(areas) > 3 else ''} not listed" if len(areas) > 2 else ""
    sv = pwsarea.systems_meta().get("retrieved")
    return (f"water system: the centroid lies inside the mapped service area of {'; and of '.join(parts)}{more} "
            f"(TWDB water service boundaries, provisional, read {vint}{'; SDWIS read ' + sv if sv else ''}) — where the utility reports serving on the date it drew "
            f"the boundary: not a will-serve commitment, not an available-capacity figure and not a tap; the system's own capacity statement is the record to request{ccn_note}"
            + ("" if any(pwsrestrict.restriction(a["pwsid"]) for a in areas[:2]) else
               ("; the system is not on TCEQ's list of systems reporting water-use restrictions — a list systems report themselves onto, so not a finding that none is in force" if pwsrestrict.meta() else ""))
            + _infra
            # The certificates whose area overlaps each system's, as candidates
            # in those words (providerlinks.py) — after everything the line
            # states, because a candidate is not a fact about the system.
            + "".join(f"; for {a['pwsid']}, " + c[2:] for a in areas[:2] for c in [providerlinks.pws_ccn_clause(a["pwsid"])] if c.startswith("; "))
            + "".join(providerlinks.district_clause("pws", a["pwsid"]) for a in areas[:2])
            + "".join(providercosts.pws_clause(a["pwsid"]) for a in areas[:2]))


def water_use_line(r: dict) -> str | None:
    """The county's TWDB water use estimates (wateruse.py over
    data/water/water_use.json, read at render time from parcel.county):
    the latest year's total by category, the change since 2000, and the
    adopted 2026 regional plan's demand projections. County totals of
    surveyed and estimated use — never a permit, a supply available to this
    parcel, or a finding about it."""
    cty = r.get("parcel.county")
    if not _named(cty):
        return None
    return wateruse.line(str(cty))


def usgs_groundwater_line(r: dict) -> str | None:
    """The nearest USGS-measured groundwater site (usgsgw.py over
    data/water/usgs_gwlevels.json, read at render time from location.lat,
    location.lon): its depth-to-water record, latest reading and annual
    medians, and whether it is the hole the GWDB evidence line cites
    (parcel.gw_level_well) or one the GWDB also holds. Field readings
    at a USGS well — not this parcel's water, not today's level, not a
    yield or a supply."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    base = usgsgw.line(lat, lon, cited=r.get("parcel.gw_level_well"))
    # And the nearest well in a DISTRICT's own published network, where one
    # exists (districtlevels.py: High Plains and South Plains UWCDs) — a
    # measured winter series at a named public well, never the parcel's own
    # water table.
    extra = districtlevels.clause(lat, lon)
    # A district that publishes its measurements WITHOUT positions (Brazos
    # Valley GCD's workbook and dashboard screenshots): the county's roll-up
    # over the District's own network, never a well near the parcel.
    extra += districtlevels.county_clause(r.get("parcel.gcd"), r.get("parcel.county"), r.get("parcel.major_aquifer") or r.get("parcel.minor_aquifer"))
    # The Edwards Aquifer Authority's own monitoring well within 10 mi and its
    # daily-high record (eaawells.py): the Authority's reading at its well,
    # provisional unless approved, and the stage levels at an index well —
    # never the water table under the parcel.
    extra += eaawells.clause(lat, lon)
    # TWDB's automated recorder well within 15 mi (twdbrecorders.py: Water
    # Data for Texas's hourly network folded to days): the latest daily high,
    # the change between the first and last complete water years, the
    # record's extremes — a reading at that well, never the parcel's water.
    extra += twdbrecorders.clause(lat, lon)
    # The district's own aquifer atlas — the contours it draws of the water
    # table, saturated thickness and base of aquifer — and its own field
    # study nearby (districtatlas.py: High Plains UWCD): where the District's
    # interpolated line sits, never a measurement under the parcel.
    extra += districtatlas.clause(lat, lon)
    # The district's own well register or monitoring network within a mile
    # (districtregisters.py: which wells and what for, never how much), and
    # the district's own quality-monitoring well within 10 km with what its
    # last sample found (districtquality.py) — or, where the district prints
    # its samples without positions, the county's roll-up for a parcel in it.
    extra += districtregisters.clause(lat, lon)
    # The district's own drilling-permit register within a mile, where it
    # publishes one (districtunits.py: what was applied for, never how much).
    extra += districtunits.permit_clause(lat, lon)
    extra += districtquality.clause(lat, lon, r.get("parcel.gcd"), r.get("parcel.county"))
    if not extra:
        return base
    return (base or "") + extra


def groundwater_pumpage_line(r: dict) -> str | None:
    """The county's TWDB groundwater pumpage estimates (gwpumpage.py over
    data/water/gw_pumpage.json, read at render time from parcel.county and
    the parcel's aquifer names): the latest year's pumping by aquifer and
    category, the mapped aquifer's category split and history. Where TWDB
    estimates groundwater was pumped — not where it was used, not a permit,
    not what remains, not this parcel's entitlement."""
    cty = r.get("parcel.county")
    if not _named(cty):
        return None
    aqs = " / ".join(str(r.get(k) or "") for k in ("parcel.major_aquifer", "parcel.minor_aquifer") if r.get(k))
    return gwpumpage.line(str(cty), aqs)


def entity_pumpage_line(r: dict) -> str | None:
    """Who reported pumping the county's groundwater (entitypumpage.py over
    data/water/entity_pumpage.json, read at render time from parcel.county and
    the parcel's aquifer names): how many surveyed entities reported, the
    volume they reported, the largest single reporter and its share, and the
    part of the county's total that is TWDB's own non-surveyed estimate rather
    than anybody's filing.

    The pumpage line above says HOW MUCH came out of the aquifer. This says WHO
    reported taking it and how concentrated they are — a different question for
    a buyer, because it is who else already draws on the same water. A report of
    withdrawal, never a permit, a right, modelled demand or available capacity.
    A reporter is called a public water system only through TWDB's own
    survey-number-to-PWS pairing (pws_connections.json), never by name."""
    cty = r.get("parcel.county")
    if not _named(cty):
        return None
    aqs = " / ".join(str(r.get(k) or "") for k in ("parcel.major_aquifer", "parcel.minor_aquifer") if r.get(k))
    return entitypumpage.line(str(cty), aqs)


def water_plan_line(r: dict) -> str | None:
    """The county's 2022 State Water Plan projections (waterplan.py, read at
    render time from parcel.county): total demand and identified need in
    2030 and 2070, the need types that lead, and the largest water user
    group needs. Planning projections summed by county — never a permit,
    a supply available to this parcel, or a finding about it."""
    cty = r.get("parcel.county")
    if not _named(cty):
        return None
    c = waterplan.county(cty)
    if not c:
        return None
    m = waterplan.meta()
    plan, vint = m.get("plan") or "State Water Plan", m.get("retrieved") or "undated"
    dem, need, sup = (c.get("demand") or {}).get("TOTAL") or {}, (c.get("need") or {}).get("TOTAL") or {}, (c.get("supply") or {}).get("TOTAL") or {}
    d30, d70 = dem.get("2030", 0.0), dem.get("2070", 0.0)
    n30, n70 = need.get("2030", 0.0), need.get("2070", 0.0)
    s30 = sup.get("2030", 0.0)
    lead30 = waterplan.leading_need_types(c, 2030)
    lead70 = waterplan.leading_need_types(c, 2070)
    top = (c.get("top_needs") or {}).get("2070") or []
    head = (f"state water plan: {cty} County's water user groups project demand of {d30:,.0f} acre-ft/yr in 2030 and {d70:,.0f} in 2070 "
            f"against existing supply of {s30:,.0f} in 2030")
    if n30 > 0 or n70 > 0:
        who30 = f" ({', '.join(f'{t} {v:,.0f}' for t, v in lead30)})" if lead30 else ""
        who70 = f" ({', '.join(f'{t} {v:,.0f}' for t, v in lead70)})" if lead70 else ""
        body = f"; identified needs — the demand of groups short of their own existing supply — of {n30:,.0f} acre-ft/yr in 2030{who30} and {n70:,.0f} in 2070{who70}"
        if top:
            body += "; the largest 2070 needs by group: " + ", ".join(f"{e['name']} ({waterplan.type_word(e['type'])}, {e['af']:,.0f})" for e in top)   # the plan's own spelling
    else:
        body = "; no identified need in any decade — every group projects its existing supply to meet its demand under the plan's drought-of-record assumptions"
    line = (head + body + f" (TWDB {plan}, read {vint}) — regional planning projections for water user groups summed by county, "
            "not a permit, not supply available to this parcel and not a finding about it; the water-system and CCN lines say who serves here")
    return line + (_plan_cycle_clause(cty, "2027") or "")


def water_planning_area_line(r: dict) -> str | None:
    """The 2027 State Water Plan water user group whose boundary holds the
    centroid (waterplan.planning_area_at over data/overlays/wug_2027.geojson,
    read at render time from location.lat, location.lon, with parcel.county
    for the county-other case and parcel.gross_acres for the parcel's
    extent), with that group's own plan figures from the entity level of
    swp_2027.json: population, demand, existing supply and its sources,
    need and unmet need, the recommended strategies and the projects that
    serve it. A centroid outside every utility boundary is counted under
    the county's County-Other group, named from the county and said so.
    Every boundary within the parcel's own extent about the centroid is
    named as the centroid-and-radius approximation it is. A planning
    boundary is where the plan counts demand — never the CCN, the reported
    service area, a supply entitlement or connection capacity."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    cty = r.get("parcel.county")
    if not waterplan.has_layer():
        return None
    if lat is None or lon is None:
        if not _named(cty):
            return None
        return (f"planning area: not evaluated for a water user group — the record carries no centroid to place in TWDB's 2027 plan boundaries; "
                f"{cty} County's plan roll-up is on the water-plan line")
    pa = waterplan.planning_area_at(lat, lon, county=cty if _named(cty) else None, acres=r.get("parcel.gross_acres"))
    if pa is None:
        return None
    lm, wm = pa["layer"], waterplan.cycle_meta("2027")
    tol = lm.get("tolerance_m")
    if pa["inside"]:
        parts = []
        for a in pa["inside"]:
            g = a.get("group") or {}
            im = a.get("inside_m")
            edge = (f", {im:,.0f} m inside its boundary" + (" — a boundary case at this layer's precision" if tol is not None and im <= tol + 5 else "")
                    if im is not None else "")
            parts.append(f"{a['name']} ({a.get('subtype') or 'group'}, planning region {a.get('region') or '?'}; plan database entity {a.get('id') or 'unjoined'}){edge}"
                         + (f": {waterplan.describe_group(g)}" if g else ": no entity record joined to this boundary")
                         + providerlinks.wug_clause(a.get("id")))
        head = "planning area: the centroid lies inside the 2027 State Water Plan boundary of " + "; and of ".join(parts)
    else:
        co = pa.get("county_other")
        head = "planning area: the centroid lies outside every utility boundary TWDB drew for the 2027 State Water Plan"
        if co:
            head += (f", so its municipal demand is counted under {co['name']} (plan database entity {co['id']}) — named from the county, not from a "
                     f"drawn polygon; the layer's county-other areas are the county less its utilities and the overlay's meta records the sample that showed it: "
                     f"{waterplan.describe_group(co)}")
        elif pa.get("county_named"):
            head += f"; the workbook carries no County-Other group for {cty} County under that name, so none is named"
        else:
            head += "; the county is not named on the record, so its County-Other group cannot be named"
    near = pa.get("near") or []
    if near:
        r_m = pa.get("radius_m") or 0
        acres = r.get("parcel.gross_acres")
        ext = f"{float(acres):,.1f} acres, " if acres is not None else ""
        head += (f"; within the parcel's own extent ({ext}about {r_m:,.0f} m about the centroid — a circle standing in for the outline, "
                 f"not an intersection with it) the boundary of " + "; and of ".join(f"{n['name']} ({n.get('subtype') or 'group'}) lies {n['boundary_m']:,.0f} m away" for n in near[:3])
                 + (f"; {len(near) - 3} more not listed" if len(near) > 3 else "") + " — the parcel may straddle a planning boundary")
    return (head + f" (TWDB WUG_2027 boundaries, read {lm.get('retrieved') or 'undated'}, {lm.get('matched') or '?'} of {lm.get('served') or '?'} joined to the "
            f"plan workbook by name and twelve decade figures{', simplified to about ' + str(tol) + ' m' if tol else ''}; workbook v{wm.get('workbook_version') or '?'}, "
            f"{wm.get('workbook_version_statement') or 'version unstated'}) — a planning boundary is where the plan counts demand: not the utility's CCN, "
            "not its reported service area, not a supply entitlement and not connection capacity; the utilities and water-system lines say who serves here, "
            "and the plan's figures are its estimates in acre-feet a year, not commitments")


def _project_text(p: dict) -> str:
    return f"{p.get('name')} (${float(p.get('capital_cost') or 0):,.0f}, online {p.get('online') or 'undated'})"


def _plan_cycle_clause(cty, cyc: str) -> str | None:
    """The next cycle's workbook roll-up for the county — demand and need,
    what the recommended strategies would supply and which types lead, the
    projects serving groups in the county and their capital cost — said
    with the workbook's own version statement so the cycle is never
    mistaken for the adopted plan it precedes."""
    c = waterplan.cycle(cty, cyc)
    if not c:
        return None
    m = waterplan.cycle_meta(cyc)
    dem, need, ss = c.get("demand") or {}, c.get("need") or {}, c.get("strategy_supply") or {}
    d30, d80, n30, n80 = dem.get("2030", 0.0), dem.get("2080", 0.0), need.get("2030", 0.0), need.get("2080", 0.0)
    lead = waterplan.leading_strategy_types(c, 2080)
    pj = c.get("projects") or {}
    big = (pj.get("largest") or [])[:2]
    parts = [f"{cyc} cycle (workbook v{m.get('workbook_version') or '?'}, {m.get('workbook_version_statement') or 'version unstated'}): "
             f"demand {d30:,.0f} acre-ft/yr in 2030 and {d80:,.0f} in 2080, identified need {n30:,.0f} and {n80:,.0f}"]
    if ss:
        parts.append(f"recommended strategies would supply {ss.get('2030', 0.0):,.0f} in 2030 and {ss.get('2080', 0.0):,.0f} in 2080"
                     + (f", led by {', '.join(f'{t} ({v:,.0f} in 2080)' for t, v in lead)}" if lead else ""))
    if pj.get("count"):
        parts.append(f"{pj['count']} recommended project{'s' if pj['count'] != 1 else ''} serve groups in the county, capital cost ${pj.get('capital_cost', 0.0):,.0f}"
                     + (", largest " + "; ".join(_project_text(p) for p in big) if big else "")
                     + " — a project serving several counties is counted in each without splitting its cost")
    return "; " + "; ".join(parts) + " — the plan's estimates, not commitments"


def disposal_wells_line(r: dict) -> str | None:
    """RRC-mapped injection and disposal well points near the centroid
    (disposal.py, read at render time from location.lat, location.lon; the
    county named from parcel.county): the nearest point and its API number,
    how many wells lie within a mile and two (counted by API number: the
    Commission maps a commercial facility on both of its layers, and some
    wells at two spots), and the nearest commercial disposal point; then what
    the Commission's UIC records say of the disposal wells
    within 5 mi (uic.py over data/water/uic_wells.json.gz and uic_tests.json):
    how many are permitted and active, what they reported on Form H-10, the
    nearest active well's permit beside its reports, and the pressure tests
    filed. A report against a permit, never spare capacity; nearness is never
    a finding about the parcel's groundwater."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = disposal.nearby(lat, lon)
    if hit is None:
        return None
    vint = disposal.meta().get("retrieved") or "undated"
    cty = r.get("parcel.county")
    where = f" of the centroid{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    if not hit["nearest"]:
        return (f"disposal wells: no RRC-mapped injection or disposal well point within {hit['searched_m'] / 1609.344:,.0f} mi{where} "
                f"(RRC public viewer, read {vint}) — the Commission's map of permitted injection and disposal wells, by API number and location only")
    w, m = hit["nearest"]["well"], hit["nearest"]["m"]
    kind = "commercial disposal facility" if w.get("kind") == "commercial" else "injection/disposal well"
    n1, n2 = hit["within_1mi"], hit["within_2mi"]
    counts = (f"{n1} well{'s' if n1 != 1 else ''} within 1 mi, {n2} within 2 mi" if n1
              else (f"{n2} well{'s' if n2 != 1 else ''} within 2 mi, none within 1 mi" if n2 else "none within 2 mi"))
    com = hit.get("commercial")
    extra = ""
    if com and com["well"] is not w:
        extra = f"; nearest commercial disposal facility point {_dist(com['m'])}"
    # And what the Commission's UIC records say about the disposal wells among them (uic.py: permit type, permitted
    # volume, pressure and interval, and what each reported on Form H-10) — the record the map leaves out.
    rec = uic.clause(lat, lon)
    return (f"disposal wells: nearest RRC-mapped {kind} point {_dist(m)}{where} (API {disposal.api_text(w.get('api'))}; {counts}){extra} "
            f"(RRC public viewer, read {vint}) — the Commission's map carries the API number and location only, not status, interval or volumes"
            + (rec if rec else "; the UIC permit record says those")
            + "; nearness is not a finding about the parcel's groundwater")


def enhanced_recovery_line(r: dict) -> str | None:
    """The wells the Railroad Commission's UIC records permit to inject for
    secondary or tertiary recovery near the centroid (recovery.py over
    data/water/uic_wells.json.gz, read at render time from location.lat,
    location.lon): within 5 and 10 mi, how many and how many with an active
    permit, how many reported on Form H-10 in the store's twelve-month window
    and the liquid barrels they reported, a day's average over the window, the
    median permitted top of the intervals of those that reported a volume, the
    disposal wells' barrels over the same months and rings for scale, and the
    nearest active well's permit beside its reports. Liquid barrels as
    reported: a waterflood's water is its reservoir's own produced water
    returned or water brought in, and the H-10 does not say which; the store
    keeps no gas volume. Silent where no such well lies within 10 mi, or
    before the store is built."""
    return recovery.clause(r.get("location.lat"), r.get("location.lon"))


def carbon_storage_line(r: dict) -> str | None:
    """The Railroad Commission's Class VI carbon storage projects and
    applications near the centroid (classvi.py over data/water/class_vi.json,
    read at render time from location.lat, location.lon; the county from
    parcel.county): the nearest injection well of a project RRC has noticed
    or approved within 50 mi, with the project's standing, its wells,
    formation and interval, the CO2 planned and its area of review, the
    others within the reach, and the applications RRC's Class VI tracker
    lists in the county and the counties that touch it, which no notice
    places yet. An application is not a permit, a permit is not injection,
    and an area of review is not a plume boundary or an easement. Silent where
    no noticed project lies within 50 mi and no application but a withdrawn
    one names the county or a neighbouring county, or before the store is
    built."""
    return classvi.clause(r.get("location.lat"), r.get("location.lon"), r.get("parcel.county"))


def storage_brine_line(r: dict) -> str | None:
    """The wells the Railroad Commission's UIC records permit for
    underground storage or brine mining near the centroid (storagewells.py
    over data/water/uic_wells.json.gz, read at render time from location.lat,
    location.lon): within 1 and 5 mi, the liquid hydrocarbon storage wells
    in a salt formation (Statewide Rule 95), the gas storage wells in a
    reservoir (Rule 96) and in a salt formation (Rule 97), and the brine
    mining wells (Rule 81), each kind by its active permits, and the nearest
    active well's permit. A permit is not a cavern: the store holds no
    cavern's size or product. Silent where none lies within 5 mi, or before
    the store is built."""
    return storagewells.clause(r.get("location.lat"), r.get("location.lon"))


def daily_injection_line(r: dict) -> str | None:
    """The disposal wells near the centroid that report daily volume and
    pressure to the Railroad Commission through TexNet (texnetinjection.py
    over data/water/texnet_injection.json.gz, read at render time from
    location.lat, location.lon): how many lie within 5 mi, how many reported
    in the last twelve full months and with a volume, the barrels in all; the
    nearest one's days, barrels, median and largest daily volume, daily
    maximum pressure and how its median moved from the first half of the
    window to the second, summarized on TexNet's server; then those figures
    set against the well's UIC permit in the Commission's records, joined
    when the store is built (uic.permit over data/water/uic_wells.json.gz, by
    UIC number, else API number): the median and largest daily volume against
    the daily volume it allows, the median and largest daily maximum pressure
    against the surface pressure it allows, and where the largest went above
    a limit, on how many days; a day reported at 32,767, 32,768 or 65,535 bbl,
    at the edge of a 16-bit field's range, is named apart as a possible capped
    entry, left out of the largest day and never counted over the permit.
    What operators reported, which TexNet does not
    verify — not a capacity or a permit, a ratio to a permitted limit and
    never spare capacity, and only the wells RRC's December 2023 notice
    brings in report there. Silent where none lies within 5 mi."""
    return texnetinjection.clause(r.get("location.lat"), r.get("location.lon"))


def pws_sources_line(r: dict) -> str | None:
    """TCEQ-mapped public water system sources near the centroid
    (pwssources.py, read at render time from location.lat, location.lon;
    the county named from parcel.county): the nearest source — a well with
    its system, aquifer, depth, year drilled (TCEQ's, or that of TWDB's
    record of the well) and status, or a surface intake with its water
    body — and how many sources and systems lie within a mile and
    within five. Where a system draws water, as TCEQ recorded it; never a
    yield, never spare capacity, never water under this parcel."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = pwssources.nearby(lat, lon)
    if hit is None:
        return None
    vint = pwssources.meta().get("retrieved") or "undated"
    cty = r.get("parcel.county")
    where = f" of the centroid{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    tail = (f"(TCEQ SWAP source layer, read {vint}) — where a system draws water as TCEQ recorded it; not a yield, not spare capacity "
            "to serve anyone, and not a statement about water under this parcel")
    if not hit["nearest"]:
        return (f"public water sources: no TCEQ-mapped public water system well or intake within {hit['searched_m'] / 1609.344:,.0f} mi{where} "
                f"{tail}; a system may still serve the area from sources farther away")
    src, m = hit["nearest"]["source"], hit["nearest"]["m"]
    sysname = f"{src.get('pws_id')} {src.get('system')}".strip()
    if src.get("kind") == "intake":
        what = f"surface intake of {sysname}" + (f" on {src['waterbody']}" if src.get("waterbody") else "") + (f", status {src['status']}" if src.get("status") else "")
    else:
        bits = []
        if src.get("aquifer"):
            bits.append(f"aquifer {src['aquifer']}" + (f" ({src['aquifer_name']})" if src.get("aquifer_name") else ""))
        if src.get("depth_ft"):
            bits.append(f"{src['depth_ft']:,.0f} ft deep")
        if src.get("drilled"):
            bits.append(f"drilled {src['drilled'][:4]}")
        elif src.get("drilled_twdb"):
            bits.append(f"drilled {src['drilled_twdb'][:4]} by TWDB's record of it")
        if src.get("status"):
            bits.append(f"status {src['status']}")
        what = f"well of {sysname}" + (f" ({', '.join(bits)})" if bits else "")
    counts = (f"{hit['within_1mi']} source{'s' if hit['within_1mi'] != 1 else ''} of {hit['systems_1mi']} system{'s' if hit['systems_1mi'] != 1 else ''} within 1 mi; "
              f"{hit['within']} of {hit['systems']} within {hit['searched_m'] / 1609.344:,.0f} mi")
    return f"public water sources: nearest TCEQ-mapped source {_dist(m)}{where} is a {what}; {counts} {tail}"


def source_water_protection_line(r: dict) -> str | None:
    """TCEQ's source-water capture zones containing the centroid
    (capturezones.py over data/overlays/capture_zones.geojson, read at
    render time from location.lat, location.lon; the county named from
    parcel.county): which public supply well's 2-year, 5-year or half-mile
    zone the point lies in, the system named from SDWIS; then the TCEQ
    surface-water assessment watershed (swapwatershed.py over
    data/overlays/swap_watersheds.geojson) the centroid drains within, the
    reservoir it drains to and whether it sits in the area of primary
    influence; then any Clean Water Act §319 watershed protection plan whose
    project area contains the centroid (watershedplans.py over
    data/overlays/watershed_plans.geojson), with its sponsor, local lead and
    EPA acceptance date. Delineations TCEQ uses to plan protection of a
    system's source, and a voluntary plan local partners wrote — never a
    restriction on the parcel, a finding about its water or runoff, service,
    or anything about a private well."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    zones = capturezones.zones_at(lat, lon)
    if zones is None:
        return None
    vint = capturezones.meta().get("retrieved") or "undated"
    cty = r.get("parcel.county")
    where = f"the centroid{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    tail = (f" (TCEQ Source Water Assessment capture zones, read {vint}; boundaries simplified to about 50 m) — TCEQ's delineation for planning "
            "protection of a system's source: not a restriction on this parcel, not a finding about water under it, not service, and nothing "
            "about a private well")
    ws = swapwatershed.watersheds_at(lat, lon)
    wtail = ""
    if ws is not None:
        wv = swapwatershed.meta().get("retrieved") or "undated"
        if not ws:
            wtail = (f"; the centroid is outside every watershed TCEQ delineated upstream of a public system's surface-water source (TCEQ SWAP truncated "
                     f"watersheds, read {wv})")
        else:
            wbits = []
            for w in ws[:3]:
                lakes = ", ".join(w["reservoirs"][:3]) + (f" and {len(w['reservoirs']) - 3} more" if len(w["reservoirs"]) > 3 else "")
                wbits.append(f"watershed {w['wshd_id']}" + (f" draining to {lakes}" if lakes else " (no reservoir named)")
                            + (", inside its area of primary influence" if w["primary_influence"] else ""))
            wtail = (f"; the centroid lies in TCEQ's source-water assessment {'; '.join(wbits)} (TCEQ SWAP truncated watersheds, read {wv}) — the "
                     "drainage area TCEQ delineated upstream of a public system's surface-water source for protection planning, not a restriction on "
                     "this parcel, a finding about its runoff, or a statement about that reservoir's supply")
    ptail = ""
    plans = watershedplans.plans_at(lat, lon)
    if plans is not None:
        pv = watershedplans.meta().get("retrieved") or "undated"
        if not plans:
            ptail = (f"; no Clean Water Act §319 watershed protection plan covers the centroid (TCEQ watershed protection plans, read {pv}) — a plan "
                     "is voluntary, so its absence is not a finding about this water either way")
        else:
            pbits = []
            for pl in plans[:3]:
                when = (f"EPA-accepted {pl['epa_accepted']}" if pl["epa_accepted"]
                        else "in development or with no acceptance date published")
                lead = f", written by {pl['local_lead']}" if pl.get("local_lead") else ""
                spon = f", sponsored by {pl['sponsor']}" if pl.get("sponsor") else ""
                pbits.append(f"the {pl['watershed']} watershed protection plan ({when}{spon}{lead})")
            ptail = ("; the centroid lies in " + "; ".join(pbits)
                     + (f" and {len(plans) - 3} more" if len(plans) > 3 else "")
                     + f" (TCEQ watershed protection plans, read {pv}) — a locally written, VOLUNTARY and NONREGULATORY plan for reducing nonpoint "
                       "source pollution in that watershed: it does not restrict this parcel, does not say the water is impaired, does not entitle "
                       "anyone to water, and the measures in it bind no landowner")
    if not zones:
        return (f"source-water protection: no TCEQ-delineated capture zone (2-year or 5-year time of travel to a public supply well, or a half-mile "
                f"fixed radius) contains {where}{tail}; the layer maps zones around public water system wells only{wtail}{ptail}")
    by_src: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    for z in zones:
        key = f"{z['source_id'] or 'a source'} of {z['sdwis_id'] or 'an unnamed system'}"
        by_src.setdefault(key, []).append(z["zone"])
        if z.get("system"):
            names[key] = z["system"]
    parts = []
    for key, zs in list(by_src.items())[:4]:
        label = key + (f" ({names[key]})" if key in names else "")
        parts.append(f"the {' and '.join(zs)} zone{'s' if len(zs) > 1 else ''} of well {label}")
    more = f" and {len(by_src) - 4} more sources" if len(by_src) > 4 else ""
    return f"source-water protection: {where} lies in " + "; ".join(parts) + more + tail + wtail + ptail


def water_district_line(r: dict) -> str | None:
    """Which of the water districts TCEQ maps hold the parcel (waterdistrictmap.py over
    data/overlays/water_districts.geojson, TCEQ's Water Districts layer with its polygons, read at render time from
    location.lat, location.lon and parcel.gross_acres): each district whose mapped boundary holds the centroid, the
    active first and each group in districts_bulk.py's order (the tightest taxing body first), with TCEQ's district
    number, its type in the words TCEQ's own viewer uses and its status; when the first one's edge lies within the
    parcel's reach, that part of the parcel may lie outside it; an active district of a tighter kind within that
    reach that the centroid misses, since the parcel may extend into it; outside every district, the nearest within
    the reach. TCEQ's layer gives "only the approximate relative location of property boundaries", and a district is
    an authority over the land, never a service commitment. Silent elsewhere and without the layer."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    w = waterdistrictmap.where(lat, lon, r.get("parcel.gross_acres"))
    return waterdistrictmap.describe(w) if w else None


def sole_source_aquifer_line(r: dict) -> str | None:
    """Whether the parcel lies in a sole source aquifer area EPA has designated (solesource.py over
    data/overlays/sole_source_aquifers.geojson, EPA's national layer for the two Texas designations of the Edwards, read
    at render time from location.lat, location.lon and parcel.gross_acres): the designation, the mapped zone and the
    Federal Register notice, and what the designation does in EPA's words — a project in the area that receives federal
    financial assistance is subject to EPA review and the funding can be denied, while one funded entirely by state,
    local or private money is not reviewed; in the San Antonio designation 40 CFR 149 adds that a loan from a lender
    whose own federal assistance is not tied to the project is not federal financial assistance. The area's mapped edge
    is named when it lies within the parcel's reach; outside every area, the nearest within that reach. A federal review
    area, not TCEQ's Edwards rules, not a permit and nothing about the water. Silent elsewhere and without the layer."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    w = solesource.where(lat, lon, r.get("parcel.gross_acres"))
    return solesource.describe(w) if w else None


def municipal_setting_line(r: dict) -> str | None:
    """Whether the parcel lies in, or near, one of TCEQ's municipal setting designations (msdmap.py over
    data/overlays/msd.geojson: TCEQ's MSD map, each boundary with the status TCEQ's certificate list gives it, read at
    render time from location.lat, location.lon and parcel.gross_acres). Inside a boundary: the MSD's number, its
    status and certification date, the boundary's acreage and the centroid's depth inside it. Outside every boundary:
    how many lie within half a mile, or the parcel's reach where that is larger, how many of them are certified, and
    the nearest. A certified MSD bars the designated groundwater from potable use by city ordinance or a restrictive
    covenant the city enforces; an application under review is no designation yet, a denied or withdrawn one none.
    The certificate and the ordinance, not TCEQ's approximate boundary, define the designated groundwater, and an MSD
    removes its drinking-water use only. Silent elsewhere and without the layer."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    w = msdmap.where(lat, lon, r.get("parcel.gross_acres"))
    return msdmap.describe(w) if w else None


def aquifer_exemption_line(r: dict) -> str | None:
    """Whether the parcel lies in, or near, an aquifer exemption EPA approved under the Safe Drinking Water Act's
    underground injection control program (aquiferexempt.py over data/overlays/aquifer_exemptions.geojson: EPA's
    aquifer exemption geodatabase with the attributes of EPA's spreadsheet, read at render time from location.lat,
    location.lon and parcel.gross_acres). Inside a boundary: each exemption holding the centroid, up to three, with
    EPA's id and name, the activity and well class, the formation, the depth to its top or its elevation, the
    approval date and EPA's data quality where it rates the location less precise. Outside every boundary: the
    nearest within a quarter mile, the radius EPA draws around a single disposal or recovery well, or the parcel's
    reach where that is larger. An exempted aquifer is not an underground source of drinking water; an exemption
    covers the named formation only, and the approval, not EPA's drawing, defines it. Silent elsewhere and without
    the layer."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    w = aquiferexempt.where(lat, lon, r.get("parcel.gross_acres"))
    return aquiferexempt.describe(w) if w else None


def aquifer_geology_line(r: dict) -> str | None:
    """What rock lies under the area and what the water in it was measured or
    interpreted to be, from TWDB's BRACS GIS point release read at render time
    (aquifergeology.py over data/water/bracs_geology.json).

    The salinity line beside this one reports TWDB's salinity CLASS at wells;
    this one reports the formation column, the lithologic intervals and the TDS
    figures themselves, keeping a laboratory measurement and a log-derived
    interpretation apart by name. Reads location.lat and location.lon.
    """
    # The fields this row reads, named here because spotcheck --markers pairs a
    # marker family with the row that renders it by reading this source.
    if r.get("location.lat") is None or r.get("location.lon") is None:
        return None
    return aquifergeology.clause(r, county=r.get("parcel.county"))


def brackish_production_zone_line(r: dict) -> str | None:
    """Whether the State has DESIGNATED the ground under the centroid a Brackish
    Groundwater Production Zone, and on what date (bgpz.py over
    data/water/bgpz.json, read at render time from location.lat/location.lon).

    A REGULATORY row, kept off the brackish-evidence row beside it on purpose.
    That row carries TDS somebody measured in a sample or interpreted from a
    geophysical log; this one carries an act of the State under House Bill 30
    (2015). A designation is not evidence that water is there and not a permit
    to produce it, and folding the two together is how a legal boundary starts
    reading as a finding about the water.

    Silent outside every zone: 35 designated zones do not cover Texas, and
    "not in a BGPZ" on every parcel in the state is noise, not a finding.
    """
    if r.get("location.lat") is None or r.get("location.lon") is None:
        return None
    return bgpz.line(r.get("location.lat"), r.get("location.lon"),
                     county=r.get("parcel.county"))


def brackish_evidence_line(r: dict) -> str | None:
    """TWDB's BRACS salinity records near the centroid (bracs.py over
    data/water/bracs.json, read at render time from location.lat,
    location.lon; the county named from parcel.county): the nearest sampled
    well's measured TDS and TWDB's class for it, the nearest well with TWDB's
    salinity zones by depth, the nearest Gulf Coast zone determination, and
    a log-interpreted TDS where one exists. Evidence and interpretation at
    those wells — never water under this parcel, never a yield or a supply;
    salinity changes with depth and place."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hits = bracs.nearby(lat, lon)
    if hits is None:
        return None
    m = bracs.meta()
    src = f"TWDB BRACS database, public release {m.get('release') or 'undated'}, read {m.get('retrieved') or 'undated'}"
    cty = r.get("parcel.county")
    where = f"the centroid{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    if not hits:
        return (f"brackish groundwater evidence: no BRACS well with a salinity record within {bracs.RADIUS_M / 1609.344:,.0f} mi of {where} ({src}) — "
                "BRACS studies the mapped brackish aquifers, so no record here is not a finding about the water")
    kinds = {"samples": 0, "zones": 0, "gc_zones": 0, "log_tds": 0}
    for h in hits:
        for k in kinds:
            if h["well"].get(k):
                kinds[k] += 1
    parts = [f"{len(hits)} BRACS well{'s' if len(hits) != 1 else ''} with a salinity record within {bracs.RADIUS_M / 1609.344:,.0f} mi of {where}"]
    hs = next((h for h in hits if h["well"].get("samples")), None)
    if hs:
        w = hs["well"]; s = w["samples"][-1]
        cls = f" — {s['class'].lower()} ({bracs.class_bounds(s['class'])}) by TWDB's classes" if s.get("class") else ""
        use = (w.get("use") or "").strip().lower()
        desc = ", ".join(x for x in [f"well depth {w['depth_ft']:,} ft" if w.get("depth_ft") else None, use if use and use != "unknown" else None] if x)
        parts.append(f"nearest sampled well {_dist(hs['m'])}" + (f" ({desc})" if desc else "") + f": TDS {s['tds_mgl']:,} mg/L"
                     + (f" on {s['date']}" if s.get("date") else " (undated)") + cls
                     + (f", sampled {s['interval_ft'][0]:,}–{s['interval_ft'][1]:,} ft" if s.get("interval_ft") and None not in s["interval_ft"] else "")
                     + (f", from {s['source']}" if s.get("source") else "")
                     + (f"; {len(w['samples'])} samples at the well" if len(w["samples"]) > 1 else "")
                     + ("; the well is also in TWDB's Groundwater Database" if w.get("in_gwdb") else ""))
    hz = next((h for h in hits if h["well"].get("zones")), None)
    if hz:
        parts.append(f"nearest well with TWDB's salinity zones by depth {_dist(hz['m'])}: {bracs.zones_text(hz['well']['zones'])}")
    hg = next((h for h in hits if h["well"].get("gc_zones")), None)
    if hg:
        parts.append(f"Gulf Coast study zone determination at a well {_dist(hg['m'])}: {bracs.zones_text(hg['well']['gc_zones'])}")
    hl = next((h for h in hits if h["well"].get("log_tds")), None)
    if hl:
        t = hl["well"]["log_tds"][0]
        parts.append(f"log-interpreted TDS at a well {_dist(hl['m'])}: {t['tds_mgl']:,} mg/L at {t['depth_ft']:,} ft" if t.get("depth_ft") is not None
                     else f"log-interpreted TDS at a well {_dist(hl['m'])}: {t['tds_mgl']:,} mg/L" + (f" ({t['method']})" if t.get("method") else ""))
    return ("brackish groundwater evidence: " + "; ".join(parts) + f" ({src}) — TWDB's records and interpretations at those wells, not water under this "
            "parcel; salinity changes with depth and place, and a brackish supply is a test well's and a treatment design's question")


def wastewater_capacity_line(r: dict) -> str | None:
    """Permitted wastewater treatment capacity within reach of the centroid
    (wwcapacity.py, read at render time from location.lat, location.lon and
    parcel.county), with the five capacity concepts in five separate fields.

    The outfalls line says where a discharge enters a water body. This one
    answers the question a developer actually asks — is there treatment
    capacity near this site, and how much of it is in use — by joining the
    outfall's NPDES id to the permit's design flow (EPA ICIS-NPDES) and to what
    the permittee reported for the newest closed federal fiscal year (EPA
    discharge monitoring reports). The join runs on the identifier alone; no
    permittee is matched to a CCN holder by name.

    Design capacity, the permitted limit and the reported flow are facts with
    sources and dates. Committed demand and confirmed available capacity are
    always unknown here and the line says which document carries each. The
    difference between design and reported is published as a SCREENING
    headroom with the four reasons it is not available capacity, and the county
    total is published whether or not the parcel resolves to a provider."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    cty = r.get("parcel.county")
    point = lat is not None and lon is not None
    # A county with no coordinates still has a county finding, and a point with
    # no county still has a nearby-works finding. Only having neither is silence.
    if not point and not _named(cty):
        return None
    return wwcapacity.clause(lat if point else None, lon if point else None,
                             cty if _named(cty) else None)


def outfalls_line(r: dict) -> str | None:
    """TCEQ-mapped wastewater outfalls near the centroid (outfalls.py, read
    at render time from location.lat, location.lon; the county named from
    parcel.county): the nearest permitted outfall with its permit,
    permittee, status and discharge type, and how many lie within a mile
    and within five; then the permit's design flow (npdes.py) and the
    outfall's reported discharge for the newest closed fiscal year, and what
    each other year held reported (dmrflow.py).
    Where a permit lets a discharge enter a water body; no plant capacity,
    no spare capacity and no sewer connection for this parcel is implied.
    Nor a reclaimed-water supply: the line closes by saying what the county
    has actually REPORTED as reuse and that taking reclaimed water needs a
    Chapter 210 authorisation held by the provider, which is not held here.
    Last, the permits within the same radius that no mapped outfall carries
    (wqpermits.py over TCEQ's water quality individual permits list, matched
    by TCEQ's permit number): how many, active and pending, and the nearest,
    by the kind of permit in TCEQ's words; a plant that applies its effluent
    to land has no outfall to map, and an application has none yet."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = outfalls.nearby(lat, lon)
    if hit is None:
        return None
    vint = outfalls.meta().get("retrieved") or "undated"
    cty = r.get("parcel.county")
    where = f" of the centroid{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    tail = (f"(TCEQ outfalls viewer, read {vint}) — where a permit lets a discharge enter a water body; the layer itself carries no flow, "
            "reported discharge or plant capacity (the permit's design flow joins from EPA's ICIS-NPDES and the outfall's reported discharge from "
            "EPA's discharge monitoring reports where the ids match), and nearness is not a sewer connection"
            # A plant with a stated design flow next door invites the inference that its
            # effluent could be a supply. It is a separate instrument and a separate
            # question, so the line answers it rather than leaving it to be assumed.
            + wateruse.reclaimed_clause(cty)
            # And where TCEQ's list of GRANTED authorisations is held -- it is not,
            # until the records request in docs/reclaimed-water-request.md is answered
            # and imported -- the documented authorisations that reach this point, by
            # the provider's permit or its PWS id, never by name.
            + reclaimedauth.clause(lat, lon, pwsids=[a.get("pwsid") for a in (pwsarea.areas_at(lat, lon) or [])]))
    if not hit["nearest"]:
        return (f"wastewater outfalls: no TCEQ-mapped permitted outfall within {hit['searched_m'] / 1609.344:,.0f} mi{where} {tail}"
                + wqpermits.clause(lat, lon, hit["searched_m"], outfalls.permit_keys(), more=False))
    o, m = hit["nearest"]["outfall"], hit["nearest"]["m"]
    who = o.get("permittee") or "permittee not named"
    bits = [f"permit {o['permit']}" + (f" outfall {o['outfall']}" if o.get("outfall") else "")] if o.get("permit") else []
    bits.append(outfalls.dtype_name(o.get("dtype")))
    if o.get("status"):
        bits.append(f"status {o['status']}")
    if o.get("segment"):
        bits.append(f"to segment {o['segment']}")
    return (f"wastewater outfalls: nearest TCEQ-mapped permitted outfall {_dist(m)}{where} is {who}'s ({'; '.join(bits)}){npdes.clause(o.get('npdes'))}{dmrflow.clause(o.get('npdes'), o.get('outfall'))}{dmrflow.history_clause(o.get('npdes'), o.get('outfall'))}; "
            f"{hit['within_1mi']} within 1 mi, {hit['within']} under {hit['permits']} permit{'s' if hit['permits'] != 1 else ''} within {hit['searched_m'] / 1609.344:,.0f} mi {tail}"
            + wqpermits.clause(lat, lon, hit["searched_m"], outfalls.permit_keys()))


def general_permits_line(r: dict) -> str | None:
    """TCEQ water quality general permit authorizations within five miles of
    the centroid (wqgeneral.py over TCEQ's general permits list, read at
    render time from location.lat, location.lon; the county named from
    parcel.county): each class in the dataset's words -- concentrated animal
    feeding operations, quarries in a water quality protection area, concrete
    production facilities, oil and gas extraction facilities, petroleum bulk
    stations or terminals, aquaculture, water treatment plants and industrial
    sites under the multi-sector stormwater general permit -- with its count,
    how many are pending and the nearest; then the feeding operations TCEQ
    permits individually (wqpermits.py), which that list does not hold.
    Coverage under a general permit is an authorization: no discharge, no
    limit and no inspection is implied, and Phase II MS4 and pesticide
    coverage is area-wide, never named as near."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    cty = r.get("parcel.county")
    return wqgeneral.describe(lat, lon, str(cty) if _named(cty) else None,
                              individual_cafos=wqpermits.of_type(lat, lon, wqgeneral.RADIUS_M, {"CAFO IP"}))


def tri_releases_line(r: dict) -> str | None:
    """The facilities that reported to EPA's Toxics Release Inventory a release to water or an underground
    injection within five miles of the centroid (trireleases.py over data/water/tri_releases.json: EPA's TRI basic
    data files for Texas, every reporting year EPA publishes, read at render time from location.lat and
    location.lon; the county named from parcel.county): how many, by kind, and within 1 km; the nearest and the
    newest year's largest, each with its TRI facility id, name, sector and distance and, for each kind, the newest
    year's pounds, the chemical with the largest part of them, the water bodies its forms name and the years with
    one. TRI's quantities are the facilities' own annual estimates, not a measurement on the parcel; a release to
    water moves down the water body it enters; an absence is an absence in TRI. Silent without a position or the
    store."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    cty = r.get("parcel.county")
    return trireleases.describe(lat, lon, str(cty) if _named(cty) else None)


def gw_contamination_line(r: dict) -> str | None:
    """Groundwater contamination cases near the centroid (gwcontam.py, read
    at render time from location.lat, location.lon; the county named from
    parcel.county): the nearest active case in the Texas Groundwater
    Protection Committee's report as TCEQ maps it — agency, site, what was
    found, status, date — and the counts of active and inactive cases
    within a mile and within two. A case is an agency file about a site on
    a date, not a measurement under this parcel; inactive is closed or no
    longer reported, not shown clean."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    hit = gwcontam.nearby(lat, lon)
    if hit is None:
        return None
    m0 = gwcontam.meta()
    asof = m0.get("active_as_of") or "the latest report"
    vint = m0.get("retrieved") or "undated"
    cty = r.get("parcel.county")
    where = f" of the centroid{' in ' + str(cty) + ' County' if _named(cty) else ''}"
    tail = (f"(Texas Groundwater Protection Committee cases as of {asof}, TCEQ viewer read {vint}) — an agency file about a site on a date, "
            "not a measurement under this parcel; an inactive case is closed or no longer reported, not shown clean")
    radius = hit["searched_m"] / 1609.344
    if not hit["nearest_active"]:
        ina = hit["nearest_inactive"]
        if ina:
            c = ina["case"]
            return (f"groundwater contamination: no active case within {radius:,.0f} mi{where}; nearest inactive case {_dist(ina['m'])} "
                    f"({c.get('agency') or 'agency not named'} file{' ' + c['file_no'] if c.get('file_no') else ''}"
                    f"{', ' + c['contamination'] if c.get('contamination') else ''}); {hit['inactive']} inactive within {radius:,.0f} mi {tail}")
        return f"groundwater contamination: no active or inactive case within {radius:,.0f} mi{where} {tail}"
    c, m = hit["nearest_active"]["case"], hit["nearest_active"]["m"]
    bits = [c.get("agency") or "agency not named"]
    if c.get("file_no"):
        bits[-1] += f" file {c['file_no']}"
    if c.get("site"):
        bits.append(c["site"])
    if c.get("contamination"):
        bits.append(c["contamination"])
    if c.get("date"):
        bits.append(f"case dated {c['date']}")
    if c.get("activity"):
        bits.append(c["activity"])
    return (f"groundwater contamination: nearest active case {_dist(m)}{where} ({'; '.join(bits)}); "
            f"{hit['active_1mi']} active and {hit['inactive_1mi']} inactive within 1 mi, {hit['active']} active and {hit['inactive']} inactive within {radius:,.0f} mi {tail}")


def oilfield_supply_wells_line(r: dict) -> str | None:
    """Drillers' reports filed for oilfield water — TWDB's ProposedUse Rig
    Supply and Fracking Supply — near the centroid (oilfieldsupply.py over
    data/water/oilfield_supply_wells.json.gz, read at render time from
    location.lat, location.lon): how many within 1, 2 and 5 mi, of which use,
    in which years, how deep, and the depth to water and yield figures the SDR
    technical tables hold for them; the county's total and the wells the
    districts' own registers list under an oilfield use (parcel.county); and
    what the district charges on water taken out of it (parcel.gcd).

    Rig and frac supply sit inside the pooled supply uses everywhere else, so
    no other row says "oilfield". A report says someone drilled for that use on
    that date — not a well producing today, a sale, a contract or water
    available to the parcel."""
    return oilfieldsupply.clause(r.get("location.lat"), r.get("location.lon"),
                                 county=r.get("parcel.county"), district=r.get("parcel.gcd"))


def oilfield_demand_line(r: dict) -> str | None:
    """The county's mining water — TWDB's category for oil and gas, frac sand
    and quarrying — read at render time from parcel.county (oilfielddemand.py):
    mining pumpage by aquifer and its trend, mining use split into
    groundwater, surface water and reuse, the 2027 plan's mining demand and
    need, and the MAG of the aquifers mining drew from. Silent where TWDB holds
    no driller's report filed for oilfield supply in the county. Estimates and
    projections — never an allocation or water available to the parcel."""
    return oilfielddemand.clause(r.get("parcel.county"))


def unit_water_line(r: dict) -> str | None:
    """USGS's estimate of what developing the rest of the assessment unit
    holding the centroid would take (unitwater.py over
    data/water/usgs_water_proppant.json and the unit outlines, read at render
    time from location.lat, location.lon): the water for hydraulic fracturing
    (the mean, in gallons and acre-feet, with its F95 and F5), for drilling and
    cement, the proppant and the formation water, the per-well inputs USGS
    used, and for scale the water withdrawn and produced with oil and gas in
    the unit's map area. For the units USGS has assessed for water and
    proppant: the Eagle Ford Group's four and the Haynesville Sabine Uplift.
    An estimate for all of the unit's undiscovered oil and gas, at a rate USGS
    does not forecast: not the parcel's water or a filed demand. Silent
    outside every such unit (USGS has assessed none in the Permian), or before
    the store is built."""
    return unitwater.clause(r.get("location.lat"), r.get("location.lon"))


def frac_activity_line(r: dict) -> str | None:
    """Hydraulic fracturing jobs disclosed to FracFocus near the centroid
    (fracfocus.py over data/water/fracfocus_tx.json.gz, read at render time
    from location.lat, location.lon; the county from parcel.county): jobs
    within 5 and 10 mi, by year of the job's end, the base water they
    disclosed in acre-feet and the median a job, how many state no volume
    (so the acre-feet are a floor), the jobs whose copies disagree on the
    volume, where the water came from as the jobs filed on
    FracFocus's 4.0 form state it (each category's share by volume, in
    FracFocus's own categories), and the latest job, from Texas jobs built
    out of FracFocus's download (kept unaltered as the source of record) and
    credited to FracFocus, a job disclosed more than once counted once, and
    measured from where its point lies within a mile of the county filed with
    it or the county its API number codes, else from the Railroad Commission's
    location for its API number where that does, set when the store is built
    from the casing store (data/water/surface_casing.json.gz), else RRC's GIS
    viewer (build_rrc_api_locations.py); the line says how many. A
    disclosure is what an operator reported pumping into one well, and a
    water source the category it chose — not water available, not a measured
    quality. Silent where no job lies within 10 mi, or before the download is
    placed."""
    return fracfocus.clause(r.get("location.lat"), r.get("location.lon"), county=r.get("parcel.county"))


def drilling_permits_line(r: dict) -> str | None:
    """The Railroad Commission's drilling permits near the centroid
    (drillingpermits.py over data/water/drilling_permits.json.gz, read at
    render time from location.lat, location.lon): within 5 and 10 mi, the
    permits to drill or re-enter a well issued in the 12 and 36 months to
    the file's own date (how many horizontal) and the wells spudded in them,
    each by its own date, with the permits to recomplete beside them; the
    permits of the last 24 months that carry no spud date and have not
    expired; the nearest permit of the last 12 months; and the busiest full
    year of the ten within 10 mi. From RRC's Drilling Permit Master (daf804,
    every permit filing), each permit at its surface location: a horizontal
    or directional well's from layer 9 of the RRC GIS viewer, any other's
    from the casing store, layer 1's permitted locations or its bottom spot.
    A permit is leave to drill, not a well drilled, a frac job or water
    used. Silent where no permit of the ten years lies within 10 mi, or
    before the store is built."""
    return drillingpermits.clause(r.get("location.lat"), r.get("location.lon"))


def frac_water_ahead_line(r: dict) -> str | None:
    """The frac water the horizontal wells permitted near the centroid would
    take (fracahead.py over data/water/drilling_permits.json.gz,
    data/water/fracfocus_tx.json.gz and data/oil/wells/, read at render time
    from location.lat, location.lon): within 5 and 10 mi, the horizontal
    wells the Railroad Commission permitted in the 24 months to its permit
    file's date, not expired, that no frac job has reached (none disclosed
    to FracFocus since the permit, no completion in the Full Wellbore file
    since it), how many of them spudded, and what they would take at the
    play's median job: the base water of its horizontal jobs disclosed with
    a volume that ended in the 24 months to FracFocus's file, the middle half
    beside it. An estimate from a median job, as if each were drilled and
    fracked: not a plan, a forecast of drilling or water bought. Silent
    where no horizontal well permitted in those months lies within 10 mi, or
    before the stores are built."""
    return fracahead.clause(r.get("location.lat"), r.get("location.lon"))


def oilfield_violations_line(r: dict) -> str | None:
    """The violations RRC's inspectors found at oil and gas wells near the
    centroid since August 2015 (rrcviolations.py over
    data/water/rrc_violations.json.gz, read at render time from location.lat,
    location.lon): within 2 and 5 mi, the violations and the wells they were
    found at, how many in the five years to the file's date, how many under
    each group of rules (waste and pits, spill cleanup, plugging, casing and
    well control, disposal and injection wells, the rest), and how many a
    backcheck found not corrected, were classed major or went to the state's
    plugging or cleanup programs. From RRC's Oil/ICE violations file, each
    violation at its well. An inspector's finding, not contamination found in
    water; a lease's or facility's with no well named is not counted. Silent
    where none lies within 5 mi, or before the store is built."""
    return rrcviolations.clause(r.get("location.lat"), r.get("location.lon"))


def oil_wells_line(r: dict) -> str | None:
    """The oil and gas well bores within 2 mi of the centroid, well by well
    (oilwells.py over data/oil/wells/, read at render time from location.lat,
    location.lon): how many, how many horizontal, on a lease or gas well
    reporting production in the last twelve months reported, and plugged; of
    those not plugged, how many carry RRC's H-15 reports (its test filing for
    an inactive well bore 25 years old or more) and the status each one's most
    current report gives, in the guide's words, with the nearest delinquent;
    the formations their filings top most often, at the median depth; the parent
    and child classes of the horizontals; and the nearest well bore with a
    completion on file and the nearest horizontal, each with its API number,
    distance, total depth, play, completion, production (the well's own where
    its lease holds it alone, else the lease's, said so), casing, FracFocus
    design and latest W-10/G-10 test. From RRC's Full Wellbore file, its
    Production Data Query dump, its W-10/G-10 files and FracFocus. Not a
    title, lease or royalty record, a reserve estimate or a forecast. Silent
    where no well bore lies within 2 mi, or before the store is built."""
    return oilwells.clause(r.get("location.lat"), r.get("location.lon"))


def offset_design_line(r: dict) -> str | None:
    """The completion designs of the horizontals within 3 mi of the centroid
    and what came of them (oildesign.py over data/oil/wells/ and
    data/oil/design_read.json): their lateral, proppant and base water per
    foot and their first twelve months' output per 1,000 ft of lateral; how
    the best quarter of them was completed against the rest; and, where the
    statewide model finds that design explains output beyond place, depth,
    vintage and parent/child status, how the play's output answers proppant
    and water per foot inside the range its own wells used, with the model's
    cross-validated skill. A pattern in what offset wells did, not an
    engineering design or a forecast. Silent with fewer than four such wells
    within 3 mi, or before the stores are built."""
    return oildesign.clause(r.get("location.lat"), r.get("location.lon"))


def ul_surface_line(r: dict) -> str | None:
    """University Lands' published surface rates, beside the nearest of its
    sections (ulsurface.py over data/oil/university_lands_surface.json and
    data/overlays/university_lands.geojson, read at render time from
    location.lat, location.lon): the section that holds the centroid, or the
    nearest within 25 mi, and how far; then what its Rate and Damage Schedule
    charges an operator for a new well location by measured depth, a new
    pipeline easement by pipe size, a road easement, caliche and a frac pit.
    University Lands' charges for its own land: not a market rate, nor what an
    operator would pay for this parcel's surface. Silent beyond 25 mi of every
    section."""
    return ulsurface.clause(r.get("location.lat"), r.get("location.lon"))


def state_lease_bids_line(r: dict) -> str | None:
    """The General Land Office's sealed-bid lease sales of state minerals in
    the parcel's county (glolease.py over data/oil/glo_lease_bids.json, read
    at render time from parcel.county): how many state tracts there drew bids
    in the sales its Past Bid Sales page links (2019 on), the high bid an acre
    (median and range), how many lie under water or are limited to depths
    below a well already drilled, and the latest sale's. Preliminary high bids
    for state-owned minerals: not awards, not a royalty, and not what this
    parcel's minerals would lease for. Silent where no state tract in the
    county drew a bid."""
    return glolease.clause(r.get("parcel.county"))


def state_minerals_line(r: dict) -> str | None:
    """Whether the State owns the oil and gas under the parcel's center, or a
    part of them, or keeps a royalty in them, by the General Land Office's map
    of its leases and its legend to the land types (stateleases.py over
    data/oil/glo_state_leases.json.gz, read at render time from location.lat,
    location.lon): Relinquishment Act land, which the surface owner leases as
    the State's agent for half of the bonus, rental and royalty, sharing with
    it what a lessee pays beyond the lease form's own terms; land the State
    sold keeping a royalty (free royalty land); land the State leases itself,
    and whether the surface is its too, unless sold since; a State agency's
    land; or land where a court's judgment gave the State the oil and gas or a
    part. Then how many leases hold it now, how many of them are filed as
    producing or in a unit, and the date, acres, status, royalty, bonus an
    acre and depths of the one that holds the most, or that none does and how
    and when the last one ended; a lease of Relinquishment Act land that the
    State made itself, with no part for the surface owner; an agreement in
    force that gives the State a share of production, and how it is held; and
    an undivided share filed as unleased. "May lie" where each lease drawn
    there is filed for far fewer acres than are drawn. The strips under roads
    are passed over. The office's own drawing, which it says does not establish
    boundaries between private and public land: not a title opinion. Silent
    where no lease the office keeps is drawn, or where the one drawn is under
    a river, a lake, a bay or a road or on a land type not read here; neither
    is a sign that the State owns nothing there: few that ended before 2000
    are kept, and none of University Lands."""
    return stateleases.minerals(r.get("location.lat"), r.get("location.lon"))


def state_lease_terms_line(r: dict) -> str | None:
    """What the State's oil and gas leases within 10 mi of the centroid drew
    in the five years to the day the General Land Office's map was read
    (stateleases.py over data/oil/glo_state_leases.json.gz, read at render
    time from location.lat, location.lon): how many, by kind (under roads,
    by law on terms no less than the best lease's on the land beside each,
    where that is leased; on Relinquishment Act land, the State's half and the
    surface owner's together, or made by the State itself; on land the State
    leases itself; on its agencies' land; under rivers), with the royalties
    and the range and median of the bonuses an acre, and the newest lease's
    date, its distance to the nearest of the land drawn for it, its terms and
    length. What these leases drew, not what this parcel's minerals would.
    Silent where the State made none there in that time."""
    return stateleases.terms(r.get("location.lat"), r.get("location.lon"))


def pooled_units_line(r: dict) -> str | None:
    """The pooled oil and gas unit the parcel's center lies in, and those about
    it, by the General Land Office's map of the units the State has a part in
    (pooledunits.py over data/oil/glo_units.json.gz, read at render time from
    location.lat, location.lon): how large the unit is, its number, the day it
    took effect, whether it is filed as producing, its minerals and depths and
    in how many of its acres the State has a part; of several, how many are
    filed as producing, and the newest. Where none stands there now, how the
    last one ended. Then how many others lie within 3 mi, how far the nearest
    is, and how many took effect in the five years to the day the map was read.
    A well anywhere in a unit counts as one on each tract committed to it, so
    it can hold the lease of a tract with no well of its own; which tracts are
    committed the unit's recorded designation says, not the map. The office's
    own drawing: not a title opinion. Silent where none lies over the center,
    none within a mile and no new one within three, which is no sign that the
    tract is in none: a unit with no State land, river or road in it is not on
    the map."""
    return pooledunits.line(r.get("location.lat"), r.get("location.lon"))


def state_easement_rates_line(r: dict) -> str | None:
    """The General Land Office's fee schedule for a right-of-way across state
    land in the parcel's region (gloeasement.py over
    data/market/glo_easement_rates.json, read at render time from
    parcel.county): the region (Region 2, the bays and nineteen coastal
    counties, or Region 3, the rest of the state, as the schedule's map draws
    them), then what an oil or gas pipeline pays a rod there by size and term,
    what a power line pays by capacity, the damages on a new easement and the
    least a contract may cost, for the fiscal year the GLO's application
    prints. What the state charges to cross its own land: not what a private
    easement fetches. Silent where the parcel's county is not known."""
    return gloeasement.clause(r.get("parcel.county"))


def shaking_line(r: dict) -> str | None:
    """USGS ShakeMap estimates of the shaking at the centroid (shaking.py over
    data/water/shakemaps.json.gz, read at render time): of the earthquakes of
    M4 or more since 2000 whose ShakeMap reaches Texas, the strongest
    Modified Mercalli Intensity estimated at the centroid, the event it came
    from and how far away, and how many reached MMI IV or more there. A
    model's estimate, not a measurement here, a forecast or a judgment of
    damage. Silent where no ShakeMap estimates MMI IV at the centroid."""
    return shaking.clause(r.get("location.lat"), r.get("location.lon"))


def h8_spills_line(r: dict) -> str | None:
    """The Railroad Commission's Form H-8 loss reports near the centroid
    (h8spills.py over data/water/h8_spills.json.gz, read at render time from
    location.lat, location.lon; the county from parcel.county): those placed
    closely enough to count within 2 mi (by their own GPS, or at the centre of
    a lease's wells that lie within a mile of it), the barrels lost and
    recovered as reported and the nearest with its date, liquid, facility and
    cause; then the county's whole count since 2009, however placed. A loss
    the operator reported, as reported: not a spill's footprint, its cleanup
    or a finding of contamination. Silent where none lies near and the county
    has none, or before the store is built."""
    return h8spills.clause(r.get("location.lat"), r.get("location.lon"), r.get("parcel.county"))


def salinity_trend_line(r: dict) -> str | None:
    """Chloride and dissolved solids over time in the water wells within 3 mi
    of the centroid (salinitytrends.py over data/water/salinity_trends.json,
    from TWDB's groundwater database): the wells sampled on dates at least
    three years apart, how many of them rising (the latest result at least
    half again the first and 100 mg/L above it), and the nearest rising well
    with its state well number, aquifer, depth and both results. Not a cause
    or a finding about any site. Silent where no such well lies within 3 mi,
    or before the store is built."""
    return salinitytrends.clause(r.get("location.lat"), r.get("location.lon"))


def oilfield_water_quality_line(r: dict) -> str | None:
    """The oilfield reading of the contamination and discharge stores near the
    centroid (oilfieldquality.py, read at render time from location.lat,
    location.lon; the county from parcel.county): groundwater contamination
    cases the Railroad Commission reported within 2 mi, counted by the brine
    and hydrocarbon words in what was found, and TCEQ-mapped outfalls within
    5 mi whose ICIS-NPDES record carries an oil and gas SIC code. Its own row so
    the developer presentation can leave it out without the contamination and
    outfall rows beside it. A case is a file about a site; a SIC code is a
    class of facility, not a finding that it discharges produced water."""
    return oilfieldquality.clause(r.get("location.lat"), r.get("location.lon"), county=r.get("parcel.county"))


def brackish_band_line(r: dict) -> str | None:
    """Where TWDB's slightly and moderately saline classes (1,000–9,999 mg/L)
    sit near the centroid (brackishband.py over bracs.json and
    bracs_geology.json, read at render time from location.lat, location.lon;
    the county named from parcel.county): the band in the zone ladders within
    5 mi, the nearest laboratory analysis and log-interpreted TDS in it, and
    whether the centroid lies in a designated BGPZ. Evidence and
    interpretation at those wells — never water under the parcel, a yield or a
    supply. Silent where BRACS holds nothing within 5 mi."""
    return brackishband.clause(r.get("location.lat"), r.get("location.lon"), county=r.get("parcel.county"))


def produced_water_tests_line(r: dict) -> str | None:
    """The water the oil and gas wells near the centroid reported on their
    test days (welltests.py over data/water/well_tests.json.gz, read at render
    time from location.lat, location.lon): within 5 and 10 mi, the
    completions whose latest Form W-10 or G-10 of the 24 months to the files'
    date reported production, the barrels of water a day they reported between
    them (the oil wells' and gas wells' each), the median a well and the
    largest, the water's share of the liquids, and the completions reported
    shut in. From RRC's Oil Well Status and Gas Well Status files, each test
    joined to its API number through the Full Wellbore file and placed at its
    well. A test-day rate is one day's production as the operator reported it:
    never an annual volume or water for sale, and an oil lease's only well or
    a gas well at or under 100 MCF a day may file none. Silent where no
    completion of the 24 months lies within 10 mi, or before the store is
    built."""
    return welltests.clause(r.get("location.lat"), r.get("location.lon"))


def produced_water_chemistry_line(r: dict) -> str | None:
    """The chemistry of water produced with oil or gas near the centroid —
    the USGS National Produced Waters Geochemical Database v3.0
    (producedwater.py over data/water/produced_water_chem.json.gz, read at
    render time from location.lat, location.lon; the county from
    parcel.county): samples within 10 mi by formation, each formation's median
    TDS and chloride as published and its sampled interval, the years sampled,
    the nearest sample, and the county's samples USGS placed only at its
    centroid, counted and never measured from. One sample from one well and
    formation on one date, mostly decades old — never this parcel's produced
    water or a treatment design. Silent where nothing is held near or in the
    county."""
    return producedwater.clause(r.get("location.lat"), r.get("location.lon"), county=r.get("parcel.county"))


def oil_gas_wellbores_line(r: dict) -> str | None:
    """Oil and gas wellbores near the centroid — every bottom spot on the
    Railroad Commission's GIS map within ½ and 1 mi (wellbores.py over
    data/water/rrc_wellbores.json.gz, read at render time from location.lat,
    location.lon), with how many carry a W-3 plugging record, casing on file
    and neither, and how many were mapped with no API number; the nearest one's
    total depth. A bottom spot is where a hole ends; a record on file is a
    report filed, not plugs or cement found sound. Silent where none lies
    within 1 mi."""
    return wellbores.clause(r.get("location.lat"), r.get("location.lon"))


def orphan_wells_line(r: dict) -> str | None:
    """Wells on the Railroad Commission's monthly orphan list near the
    centroid (orphanwells.py over data/water/orphan_wells.json.gz, read at
    render time from location.lat, location.lon; the county from
    parcel.county): the nearest one with its API number and the months RRC
    counts its operator's P-5 inactive, whether the Commission's tables hold
    a W-3 plugging report for it (data/water/rrc_wellbores.json.gz), how many
    lie within 1, 2 and 5 mi, and how many the list places in the county.
    A well the list gives no position is placed, when the store is built, at
    RRC's map position for its API number (build_rrc_api_locations.py)
    where that lies within a mile of the county the list names or its API
    number codes; the line says how many are so placed, in the county's count
    and when the nearest is one. The list's own definition is said; a listed
    well is not one found leaking or scheduled for plugging, and nearness is
    not a finding about the parcel's groundwater. Says an absence within 5 mi
    as one; silent only without a point or the store."""
    return orphanwells.clause(r.get("location.lat"), r.get("location.lon"), r.get("parcel.county"))


def commercial_waste_sites_line(r: dict) -> str | None:
    """The Railroad Commission's commercial waste disposal sites near the
    centroid, by permit type only (wastesites.py over
    data/water/rrc_waste_sites.json, read at render time from location.lat,
    location.lon; the county named from parcel.county): the nearest site on
    RRC's map, however far, with RRC's permit type for it (a reclamation plant,
    or a stationary treatment facility), how many lie within 5 and 10 mi by
    type, and the map's statewide count. Each site is worded as RRC's type and
    nothing more: the map gives no name here, and says nothing of what a site
    takes, treats or holds, its capacity or whether it is operating, so no
    site is called a recycling site, an outlet or a buyer. Silent only without
    a point or the store."""
    return wastesites.clause(r.get("location.lat"), r.get("location.lon"), r.get("parcel.county"))


def desal_plant_line(r: dict) -> str | None:
    """The public water supply desalination plant TWDB tracks nearest the
    centroid, without its name (desalsupply.py over data/water/desal_supply.json,
    read at render time from location.lat, location.lon; the county named from
    parcel.county): how far, its county, its status, the water it treats and
    by what process, its raw water's TDS as TWDB publishes it, and TWDB's
    PlantProduction figure in MGD with its acre-feet a year — a figure TWDB
    calls both the plant's production and its design capacity, said so. A
    plant serves its own system: not water available to the parcel, spare
    capacity or a buyer. Silent only without a point or the store."""
    return desalsupply.clause(r.get("location.lat"), r.get("location.lon"), r.get("parcel.county"))


def ul_water_line(r: dict) -> str | None:
    """University Lands' published charges for water on its land, beside the
    nearest of its sections (ulwater.py over data/water/university_lands_water.json
    and data/overlays/university_lands.geojson, read at render time from
    location.lat, location.lon): the section that holds the centroid, or the
    nearest within 25 mi, how far, and how many of its sections lie within
    25 mi; and what its Rate and Damage Schedule charges — a fee a barrel for
    water produced from its land for oil or gas well development, said as an
    acre-foot and per 1,000 gallons; its minimums for water piped onto or off
    its land; and its charge for a disposal well on a University lease.
    University Lands' charges for its own land: not a market price, nor what
    water from the parcel would fetch. Silent beyond 25 mi of every section."""
    return ulwater.clause(r.get("location.lat"), r.get("location.lon"))


def usable_water_bound_line(r: dict) -> str | None:
    """A bound on the protection depth near the centroid from the surface
    casing of the oil and gas wells completed since 2014 within 2 mi
    (surfacecasing.py over data/water/surface_casing.json.gz, read at render
    time from location.lat, location.lon): how many and when, their median
    shoe and spread, the nearest, and what Statewide Rule 13 makes of a shoe —
    the protection depth between shoe − 200 ft and the shoe where the well
    stands. A bound from the rule, not a Groundwater Advisory Unit
    determination. Where RRC's Full Wellbore file has been read
    (protectiondepths.py over data/water/protection_depths.json.gz), the
    Commission's own protection depths for the wells within 2 mi come first:
    how many, the depth to which usable-quality water must be protected there
    and the letters' dates; and the bound is then tested well by well against
    them — where each cased well's protection depth on file lies against its
    shoe. Last, from the same file's plugging records (protectiondepths.py's
    plugged table, protection-depths-4), the plugged well bores within 2 mi —
    each one its own records say is gone: marked plugged, a date plugged on
    file and no filing of its after that date (build_oil_production.gone_from)
    — whose latest W-3 gives the depth of usable water within the bore: how many
    report a plug across it, how many have none across it (plugs above and
    below it, all above or all below), how many a plug with a depth not given,
    or given out of order, that could lie across it, and the nearest with none
    across it; a depth the W-3 gives below the bore's own total depth is counted
    apart; and of all of them, how many were plugged with state funds (a
    state-funded plugging number on the W-3) and how many report non-drillable
    material left in the hole (protection-depths-5); and the same counts and
    nearest against the protection depth the letters give the plugged bores
    that carry one (the WBFRESH table's own, each its latest dated letter's),
    whatever depth their W-3 gives; and the usable-water zones the plugged
    bores' latest W-3s list (protection-depths-7: up to four, a top and a
    bottom each), whatever depth they give or none: how many zones a plug lies
    across the base of, how many none does, the nearest bore with such a zone,
    and how many of those W-3s give no usable-water depth beside them. And
    from the store's H-15 table (protection-depths-8), the well bores within
    2 mi whose most current H-15 that gives one gives the base of usable water:
    how many, the median base and its range, how many carry no protection
    letter, the nearest with its test, and of those whose report gives the top
    of fluid how many found it above the base. Silent where none of the four
    has a well within 2 mi."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    held, bound = protectiondepths.clause(lat, lon), surfacecasing.clause(lat, lon)
    plugs = protectiondepths.plugs_clause(lat, lon)
    h15 = protectiondepths.h15_clause(lat, lon)
    if held and bound:
        hit = surfacecasing.within(lat, lon, surfacecasing.RADIUS_MI * surfacecasing.MILE_M)
        c = surfacecasing._load()[1]
        test = protectiondepths.against_casing(c["api"][hit[0]], c["shoe"][hit[0]]) if hit is not None else None
        line = f"{held}; {bound}{protectiondepths.casing_clause(test)}"
    else:
        line = held or bound
    rest = "; ".join(x for x in (h15, plugs) if x)
    return f"{line}; {rest}" if line and rest else line or rest or None


def produced_water_permits_line(r: dict) -> str | None:
    """Pending applications to discharge treated produced water near the
    centroid (producedwaterpermits.py over data/water/produced_water_permits.json,
    read at render time from location.lat, location.lon; the county from
    parcel.county): the TPDES applications on TCEQ's pending list whose own
    notice packages describe oil and gas produced water, within 50 mi, nearest
    first, with each one's status dates, any public meeting noticed, and the
    discharge route in the words of TCEQ's technical summary where there is one,
    else of the notice; an application stating no coordinate is counted in its
    county. An application is not a permit and never a volume of water available.
    Silent where none is near or in the county."""
    return producedwaterpermits.clause(r.get("location.lat"), r.get("location.lon"), county=r.get("parcel.county"))


def seismicity_line(r: dict) -> str | None:
    """Earthquakes USGS ComCat locates near the centroid — TexNet's catalogue
    among its contributors (seismicity.py over data/water/seismicity.json.gz,
    read at render time from location.lat, location.lon; the county named
    from parcel.county): how many within 25 km, the largest and the latest,
    how many of M3 or more, and the nearest M3+ within 100 km. A measured
    absence is said too. A catalogue of located events — not a hazard
    rating, a ground-motion estimate or an attribution of any event to a
    cause; before 2017 it holds mostly the larger events."""
    return seismicity.clause(r.get("location.lat"), r.get("location.lon"), county=r.get("parcel.county"))


def seismic_response_area_line(r: dict) -> str | None:
    """Whether the centroid lies inside one of the Railroad Commission's
    three Seismic Response Areas, and inside which of its rings
    (seismicity.sra_clause over data/overlays/sra.geojson, read at render time
    from location.lat, location.lon), or how far outside the nearest one's
    outermost ring it lies, within 25 km. Where the Commission manages
    disposal-well injection after earthquakes; silent farther away."""
    return seismicity.sra_clause(r.get("location.lat"), r.get("location.lon"))


def swd_screen_line(r: dict) -> str | None:
    """The disposal-site screen (swdscreen.py, read at render time from
    location.lat, location.lon and parcel.county): what review a new
    saltwater disposal well here would meet under the Railroad Commission's
    2025 Permian guidelines (rrc_swd_rules.yaml) — the county's RRC district,
    a Seismic Response Area and the earthquakes within 25 km, what the
    disposal wells within 5 mi reported, and the half-mile wellbore review it
    cannot yet answer. Silent outside Districts 7C, 8 and 8A; never whether a
    permit would be granted."""
    return swdscreen.clause(r.get("location.lat"), r.get("location.lon"), county=r.get("parcel.county"))


def gam_line(r: dict) -> str | None:
    """TWDB's groundwater availability model area holding the centroid
    (data/overlays/gam_boundaries, read at render time from location.lat,
    location.lon; the county named from parcel.county): which calibrated
    model, if any, TWDB maintains for the aquifer here. That a model
    exists says nothing parcel-scale — a model cell is miles across — and
    inside no model area the aquifers may still be covered by a
    minor-aquifer or older model."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    cty = r.get("parcel.county")
    where = f" in {cty} County" if _named(cty) else ""
    try:
        hits = rainfall._ov().hits(float(lat), float(lon), "gam_boundaries")
    except (TypeError, ValueError, FileNotFoundError, OSError):
        return None
    if not rainfall._has("gam_boundaries"):
        return None
    m0 = rainfall._ov().meta("gam_boundaries") or {}
    vint = m0.get("retrieved") or "undated"
    names = sorted({str(h.get("GAM_NAME") or "").strip() for h in hits if h.get("GAM_NAME")})
    if not names:
        return (f"groundwater model: the centroid{where} lies in no major-aquifer groundwater availability model area TWDB maps (read {vint}) — "
                "TWDB models the major aquifers; a minor aquifer here may have its own model or none, and no parcel-scale number follows either way"
                + waterinfra.modelled_clause(cty))
    # What TWDB actually publishes for the model, named from the register and
    # keyed on the boundary's own code. Only the first area that resolves is
    # described: two overlapping areas would need two sets of files listed and
    # the line would stop being readable long before it stopped being true.
    pub = ""
    for h in hits:
        pub = gammodel.clause(h.get("GAM_CODE") or "")
        if pub:
            break
    return (f"groundwater model: the centroid{where} lies in TWDB's {' and '.join(names)} groundwater availability model area{'s' if len(names) > 1 else ''} "
            f"(TWDB GAM boundaries, read {vint}) — a calibrated regional model of that aquifer exists, which the desired future conditions and modeled "
            f"available groundwater come from; a model cell is miles across and nothing parcel-scale is read from it{pub}"
            # ...and what the model was actually told the rock does. Until the
            # gap inventory measured it, this line said a calibrated model
            # EXISTS and never quoted a number out of one.
            + waterinfra.modelled_clause(cty))


def evaporation_line(r: dict) -> str | None:
    """TWDB's one-degree evaporation quadrangle containing the centroid
    (evaporation.py, read at render time from location.lat, location.lon;
    named beside parcel.county): the quad's mean annual gross lake-surface
    evaporation, precipitation and net evaporation, and the latest complete
    year. A quad average for open water, never a measurement at this parcel
    or of a pond on it."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    q = evaporation.quad_at(lat, lon)
    if not q:
        return None
    mean, latest = q.get("mean") or {}, q.get("latest") or {}
    cty = r.get("parcel.county")
    where = f"{' (' + str(cty) + ' County)' if _named(cty) else ''}"
    through = evaporation.meta().get("data_through") or f"{q.get('to')}"
    return (f"lake evaporation: TWDB quad {q['quad']}{where} averages {mean.get('gross_evaporation', 0):.0f} in/yr gross lake-surface evaporation "
            f"against {mean.get('precipitation', 0):.0f} in/yr precipitation, net {mean.get('net_evaporation', 0):.0f} in/yr "
            f"({q.get('from')}–{q.get('to')}, {q.get('years')} complete years; {latest.get('year')}: gross {latest.get('gross_evaporation', 0):.0f}, "
            f"precipitation {latest.get('precipitation', 0):.0f}, net {latest.get('net_evaporation', 0):.0f}; TWDB Water Data for Texas, data through {through}) — "
            "a one-degree quad average for open water surfaces: what a lake there tends to lose to the air beyond what rain returns, "
            "not a measurement at this parcel or of any pond on it")


def drillers_report_line(r: dict) -> str | None:
    """The nearest driller's report in the parcel's county that carries a
    technical record (sdrwell.py, read at render time from location.lat,
    location.lon and parcel.county): the depth to water taken while the
    well was being made, the yield and the kind of test behind it, and the
    water-bearing strata in the driller's own words.

    This is the SDR, keyed by report tracking number — a different
    identifier system from the GWDB state well numbers the groundwater
    evidence line cites, and never equated with them. Silent where the
    county has no reported well within the radius and no record at all."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    body = sdrwell.clause(lat, lon, r.get("parcel.county"))
    return f"drillers' reports: {body}" if body else None


def subsidence_line(r: dict) -> str | None:
    """Land subsidence on the upper Texas coast (subsidence.py, read at
    render time from location.lat, location.lon): the Harris-Galveston or
    Fort Bend regulatory area the centroid falls in, that area's own
    reported groundwater withdrawal, and the nearest GNSS monument's
    measured movement. A regulatory area is a rule about pumping, an area
    total is not a tract's supply, and a monument's rate is that
    monument's, not this parcel's settlement. Silent where no district and
    no monument is near."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    body = subsidence.line(lat, lon, r.get("parcel.county"))
    # The District's own well register around the point (subsidencewells.py): which wells and what for, never how much.
    reg = subsidencewells.clause(lat, lon)
    if not body and not reg:
        return None
    if reg and (not body or body.rstrip().endswith(".")):
        reg = reg.lstrip("; ")
        reg = (" " if body else "") + reg[:1].upper() + reg[1:]
    return f"subsidence: {(body or '') + reg}"


def watershed_line(r: dict) -> str | None:
    """The 8-digit hydrologic unit (USGS Watershed Boundary Dataset as TWDB
    serves it; rainfall.py, read at render time from location.lat,
    location.lon) the centroid drains within — its name, code and the basin
    above it — beside the parcel's own nearest mapped reach
    (parcel.stream_name). A drainage unit, never a permit boundary."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    sb = rainfall.subbasin(lat, lon)
    if sb is None:
        return None
    near = r.get("parcel.stream_name")
    reach = f"; the nearest mapped reach is {near}" if _named(near) else ""
    up = f" in the {sb['basin']} basin" if sb.get("basin") else ""
    return (f"watershed: {sb['name'] or 'unnamed subbasin'} (HUC8 {sb['huc8']}){up}{reach} (USGS Watershed Boundary Dataset via TWDB) — "
            "the drainage unit the centroid lies in, a hydrologic boundary and not a permit or planning boundary")


def highland_lakes_line(r: dict) -> str | None:
    """What the Lower Colorado River Authority asks about the Highland Lakes (lcra.py, looked up at render time from
    parcel.county, location.lat, location.lon and the tract's acres, parcel.gross_acres or parcel.acquisition_acres):
    its development permit where the Highland Lakes Watershed Ordinance holds, by the lake whose watershed the land
    drains to, with what the permit asks, how long it takes and what it costs; and that LCRA and not the county permits
    septic systems in its Water Quality Zone along the lakes (parcel.lcra_wqz). Inside a city (parcel.in_city) the line
    sends the reader to the city first, and in Llano County to LCRA's own map. Silent in every other county, and where
    neither rule reaches the tract."""
    return lcra.line(r)


DEED_DATE_WORDS = {"cad_sale_date": "the district's date of sale", "cad_deed_date": "the district's deed date",
                   "cad_recorded_date": "the district's recorded date",
                   "cad_transfer_date": "the district's deed-transfer date"}


def deeds_line(r: dict) -> str | None:
    """deeds_bulk's stamps: the deed references the appraisal district
    printed for the parcel, and what the county clerk's index has been read to
    support. THE DISTRICT'S REFERENCE IS NOT A RECORDED INSTRUMENT: it is what
    a clerk typed beside the account, so the line calls it that, names the
    district's own word for the date, and asserts a conveyance only where a
    clerk index row matched by instrument number carries a conveyance-class
    type code. A deed of trust never reads as a transfer. Nothing here is a
    title opinion or a statement of who owns the parcel today."""
    n = _num(r.get("parcel.deed_refs"))
    if not n:
        return None
    n = int(n)
    bits = [f"{n} deed reference{'s' if n != 1 else ''} on the appraisal district's record"]
    latest = r.get("parcel.deed_ref_latest")
    if latest:
        kind = DEED_DATE_WORDS.get(str(r.get("parcel.deed_ref_latest_kind") or ""), "the district's date")
        rid = r.get("parcel.deed_ref_latest_id")
        idk = str(r.get("parcel.deed_ref_latest_id_kind") or "")
        idw = ""
        if rid:
            idw = {"instrument_number": f", the clerk's file number {rid}", "film_code": f", film code {rid}", "book_page": f", {rid}",
                   "deed_number": f", the district's deed number {rid}"}.get(idk, f", identifier {rid} (form not verified against the clerk)")
        bits[0] += f" — latest {latest} ({kind}{idw})"
    rows = _num(r.get("parcel.deed_index_rows")) or 0
    tr = _num(r.get("parcel.deed_transfers")) or 0
    if rows:
        clause = f"{int(rows)} matched to the county clerk's index by instrument number"
        if tr:
            lt = r.get("parcel.deed_latest_transfer")
            clause += f"; {int(tr)} recorded conveyance{'s' if tr != 1 else ''} supported" + (f", the latest filed {lt}" if lt else "")
        else:
            clause += "; no conveyance among them — a deed of trust or other instrument is not a transfer"
        bits.append(clause)
    else:
        bits.append("none checked against the county clerk's index")
    asof = r.get("parcel.deed_asof")
    return (" · ".join(bits) + (f" ({asof})" if asof else "")
            + " — a district's reference, not a recorded instrument; no document read; not a title opinion or a statement of current ownership")


def severe_weather_line(r: dict) -> str | None:
    """NOAA SPC's severe-weather record near the centroid (hazards.py over
    data/hazards/spc_severe.json.gz, read at render time from location.lat,
    location.lon): hail and damaging-wind reports within 10 mi since 1996 and
    tornado tracks within 10 mi since 1950, with the largest hail, the highest
    measured gust and the nearest track. Reports at their filed positions, not
    footprints; no report is not no storm; history, not a damage forecast.
    Not used in any score."""
    return hazards.severe_clause(r.get("location.lat"), r.get("location.lon"))


def hazard_index_line(r: dict) -> str | None:
    """FEMA's National Risk Index for the parcel's 2020 census tract
    (parcel.tract_geoid; hazards.py over data/hazards/nri_tx.json.gz), or the
    county's where the tract is missing, labelled as the county's: composite
    risk and expected annual loss for the whole area, social vulnerability and
    resilience, and the hazards FEMA rates Relatively High or above. An area
    model for planning, not this parcel's loss, and not used in any score —
    the flood and wildfire reads already carry those hazards."""
    return hazards.nri_clause(r.get("parcel.tract_geoid"), r.get("parcel.county"))


def incentive_geography_line(r: dict) -> str | None:
    """The federal program geographies at the centroid (programgeo.py, read
    at render time): HUD's 2026 LIHTC Qualified Census Tract list by the
    parcel's own 2020 tract (parcel.tract_geoid), HUD's 2026 Difficult
    Development Areas by point-in-polygon at location.lat, location.lon (a
    centroid near an edge is said to be near it), the CDFI Fund's NMTC
    Low-Income Community answer for the tract, and USDA Rural Development's
    housing-ineligible areas at the centroid. Eligible ground, never an award
    or an amount; a missing tract is "not evaluated", never "not eligible"."""
    parts = [x for x in (programgeo.lihtc_clause(r.get("parcel.tract_geoid"), r.get("location.lat"), r.get("location.lon")),
                         programgeo.nmtc_clause(r.get("parcel.tract_geoid")),
                         programgeo.usda_clause(r.get("location.lat"), r.get("location.lon"))) if x]
    return " · ".join(parts) or None


def housing_market_line(r: dict) -> str | None:
    """The housing market around the parcel (market.py, read at render time):
    ACS 2020-2024 5-year estimates for the parcel's 2020 tract
    (parcel.tract_geoid) or, labelled, its county (parcel.county) — median
    value and rent with their margins, tenure, vacancy, age of stock, income —
    and FHFA's annual house price index for the tract or county. Area figures
    with their sampling error; never this parcel's value, and not used in any
    score or on the price card."""
    return housingmarket.housing_clause(r.get("parcel.tract_geoid"), r.get("parcel.county"), r.get("location.lat"), r.get("location.lon"))


def levees_line(r: dict) -> str | None:
    """USACE National Levee Database at the centroid (levees.py over
    data/hazards/levees_tx.json.gz, read at render time from location.lat,
    location.lon): inside a leveed area (with FEMA's accreditation rating and
    USACE's overtopping chance where published), near one's edge, or the
    nearest levee system within 2 mi. A leveed area is never protection
    certainty, and a levee absent from the NLD may still exist. Not used in
    any score — the flood rows carry the FEMA zone."""
    return levees.levee_clause(r.get("location.lat"), r.get("location.lon"))


def sea_level_line(r: dict) -> str | None:
    """NOAA's sea-level-rise inundation at the centroid (levees.py over
    data/hazards/slr_tx.json.gz, rasterised from NOAA OCM's Texas vectors at
    1 arc-second, read at location.lat, location.lon) for the 22 coastal
    counties NOAA maps (parcel.county): the lowest whole foot of rise above
    today's high tide at which the pixel is inundated and connected to the
    ocean, or a low-lying unconnected area. Screening data, no dates, no
    surge; a county NOAA does not map has no row (outside the mapping)."""
    return levees.slr_clause(r.get("location.lat"), r.get("location.lon"), r.get("parcel.county"))


def tide_station_line(r: dict) -> str | None:
    """NOAA's nearest Texas tide station (tidestations.py over data/water/tide_stations.json, from NOAA CO-OPS's Derived
    Product API; read at render time from location.lat, location.lon and parcel.county): its relative sea level trend,
    the 2022 interagency sea level rise scenarios at the nearest site NOAA projects, its annual-chance extreme water
    levels and its high tide flooding days, with NOAA's projections of them. Said only where NOAA's sea level rise
    mapping (the sea level line's) puts the centroid's pixel, or one beside it, under water at some rise through 10 ft,
    and a station lies within 50 km. The water at the station, never a finding about the parcel's ground."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    h = levees.slr_at(lat, lon, r.get("parcel.county"))
    if not h or (h.get("connected") is None and h.get("low") is None and (h.get("near") or {}).get("lowest_ft") is None):
        return None
    return tidestations.clause(lat, lon) or None


def storm_surge_line(r: dict) -> str | None:
    """NOAA's storm surge risk maps around the parcel (stormsurge.py over data/water/storm_surge.json.gz, from the
    National Hurricane Center's SLOSH MOMs, version 4; read at render time from location.lat, location.lon and
    parcel.gross_acres): for each hurricane category, the share of the area within the parcel's reach of the centroid
    (1 km at least) that NHC maps as flooded ground, and as flooded more than 3, 6 and 9 ft deep, and the share inside a
    levee system NHC does not assess; with nothing flooded within the reach, the nearest flooded ground within 10 km.
    An area's reading, never a pixel's: NHC gives the maps for awareness at a community level, not a parcel's
    assessment, and they are not the evacuation zones. Silent farther than 10 km from any flooded ground."""
    lat, lon = r.get("location.lat"), r.get("location.lon")
    if lat is None or lon is None:
        return None
    return stormsurge.clause(lat, lon, r.get("parcel.gross_acres")) or None


def evacuation_line(r: dict) -> str | None:
    """TxDOT's designated hurricane evacuation routes near the centroid
    (levees.py over data/hazards/evacuation_routes_tx.json.gz, from
    location.lat, location.lon): the nearest major route within 25 mi and any
    contraflow or EvacuLane segment within 5 mi. A designation, not a capacity
    statement."""
    return levees.evacuation_clause(r.get("location.lat"), r.get("location.lon"))


def radon_line(r: dict) -> str | None:
    """EPA's Map of Radon Zones for the parcel's county (hazards.py over
    data/hazards/radon_zones_tx.json.gz, by parcel.county): county-level
    screening from 1993, never a reading for a building on the parcel."""
    return hazards.radon_clause(r.get("parcel.county"))


def historic_line(r: dict) -> str | None:
    """The National Register of Historic Places near the centroid
    (heritage.py over data/heritage/nrhp_tx.json.gz, NPS Cultural Resources
    GIS, from location.lat, location.lon): a mapped boundary around the
    centroid, and the nearest listed property within 1 mi. A listing, not a
    determination of effect; restricted locations and state or city
    registers are not read."""
    return heritage.nrhp_clause(r.get("location.lat"), r.get("location.lon"))


def mineral_sites_line(r: dict) -> str | None:
    """USGS Mineral Resources Data System records within 3 mi of the centroid
    (heritage.py over data/heritage/mrds_tx.json.gz, from location.lat,
    location.lon): a historical inventory of reported commodities at places,
    not active mines, rights or reserves."""
    return heritage.mrds_clause(r.get("location.lat"), r.get("location.lon"))


def aggregate_sites_line(r: dict) -> str | None:
    """TCEQ's register of aggregate production operations near the centroid
    (aggregates.py over data/water/apo_sites.json, from location.lat,
    location.lon): the active registrations within 5 mi with their materials
    and the acres disturbed among them, the nearest and the largest, or with
    none within 5 mi the nearest within 25. A registration TCEQ requires of a
    quarry or pit that extracts stone, sand, gravel, caliche, dirt or soil for
    sale, not a mining permit, a mineral right or a reserve; a pit whose
    material is used on site or not sold need not register."""
    return aggregates.clause(r.get("location.lat"), r.get("location.lon"))


def agriculture_line(r: dict) -> str | None:
    """The parcel's county in USDA NASS's Census of Agriculture (2022, with
    2017 for change) and the Cropland Data Layer's county statistics
    (market.py over data/market/ag_county_tx.json.gz, by parcel.county):
    farms, land in farms, reported value of land and buildings per acre,
    sales, irrigation and county land cover. County statistics, never this
    parcel's value; not on the price card."""
    return housingmarket.ag_clause(r.get("parcel.county"))


def cropland_line(r: dict) -> str | None:
    """The USDA NASS Cropland Data Layer at the parcel (cropland.py over
    data/agriculture/cdl/, county clips held for Comal and Kendall): the class
    mix of the 30 m pixels inside the drawn outline when the portal has cached
    one (cad_local/outlines, keyed by apn), else the class of the one pixel
    under location.lat, location.lon, said to be one pixel. No clip for the
    county, no line. A one-season classification — never proof of current
    planting, yield or agricultural-use appraisal; not used in any score."""
    return cropland.clause(r)


LINES = {
    "utilities": utilities_line,
    "road": road_line,
    "bridges": bridges_line,
    "crossings": crossings_line,
    "highway": highway_line,
    "evacuation": evacuation_line,
    "traffic": traffic_line,
    "city": city_line,
    "tax": tax_line,
    "deeds": deeds_line,
    "soil": soil_line,
    "landcover": landcover_line,
    "structures": structures_line,
    "terrain": terrain_line,
    "wildfire": wildfire_line,
    "severe_weather": severe_weather_line,
    "hazard_index": hazard_index_line,
    "levees": levees_line,
    "sea_level": sea_level_line,
    "tide_station": tide_station_line,
    "storm_surge": storm_surge_line,
    "radon": radon_line,
    "geology": geology_line,
    "floodzones": floodzones_line,
    "flood_map_status": flood_map_status_line,
    "flood_elevations": flood_elevations_line,
    "wave_action": wave_action_line,
    "flood_map_changes": flood_map_changes_line,
    "wetlands": wetlands_line,
    "project": project_line,
    "growth": growth_line,
    "incentives": incentives_line,
    "incentive_geography": incentive_geography_line,
    "housing_market": housing_market_line,
    "agriculture": agriculture_line,
    "cropland": cropland_line,
    "air": air_line,
    "protected": protected_line,
    "historic": historic_line,
    "mineral_sites": mineral_sites_line,
    "aggregate_sites": aggregate_sites_line,
    "groundwater": groundwater_line,
    "groundwater_evidence": groundwater_evidence_line,
    "aquifer_condition": aquifer_condition_line,
    "groundwater_planning": groundwater_planning_line,
    "brackish_evidence": brackish_evidence_line,
    "aquifer_geology": aquifer_geology_line,
    "brackish_production_zone": brackish_production_zone_line,
    "desired_future_conditions": desired_future_conditions_line,
    "recoverable_storage": recoverable_storage_line,
    "water_rights": surface_rights_line,
    "watermaster": watermaster_line,
    "ccn_release": ccn_release_line,
    "water_system": water_system_line,
    "water_district": water_district_line,
    "water_use": water_use_line,
    "groundwater_pumpage": groundwater_pumpage_line,
    "entity_pumpage": entity_pumpage_line,
    "usgs_groundwater": usgs_groundwater_line,
    "water_plan": water_plan_line,
    "water_planning_area": water_planning_area_line,
    "gauge": gauge_line,
    "reservoir": reservoir_line,
    "dams": dams_line,
    "unique_sites": unique_sites_line,
    "drought": drought_line,
    "impaired": impaired_line,
    "tmdl_watershed": tmdl_watershed_line,
    "flood_history": flood_history_line,
    "nfip_community": nfip_community_line,
    "coastal_barrier": coastal_barrier_line,
    "flood_plan": flood_plan_line,
    "flash_flood_risk": flash_flood_risk_line,
    "low_water_crossings": low_water_crossings_line,
    "rainfall": rainfall_line,
    "springs": springs_line,
    "watershed": watershed_line,
    "highland_lakes": highland_lakes_line,
    "subsidence": subsidence_line,
    "drillers_reports": drillers_report_line,
    "design_storm": design_storm_line,
    "evaporation": evaporation_line,
    "disposal_wells": disposal_wells_line,
    "enhanced_recovery": enhanced_recovery_line,
    "carbon_storage": carbon_storage_line,
    "storage_brine": storage_brine_line,
    "daily_injection": daily_injection_line,
    "pws_sources": pws_sources_line,
    "source_water_protection": source_water_protection_line,
    "sole_source_aquifer": sole_source_aquifer_line,
    "municipal_setting": municipal_setting_line,
    "aquifer_exemption": aquifer_exemption_line,
    "water_quality_monitoring": water_quality_monitoring_line,
    "wastewater_capacity": wastewater_capacity_line,
    "outfalls": outfalls_line,
    "general_permits": general_permits_line,
    "tri_releases": tri_releases_line,
    "gw_contamination": gw_contamination_line,
    "oilfield_supply_wells": oilfield_supply_wells_line,
    "oilfield_demand": oilfield_demand_line,
    "unit_water": unit_water_line,
    "frac_activity": frac_activity_line,
    "drilling_permits": drilling_permits_line,
    "frac_water_ahead": frac_water_ahead_line,
    "oilfield_violations": oilfield_violations_line,
    "h8_spills": h8_spills_line,
    "oilfield_water_quality": oilfield_water_quality_line,
    "salinity_trend": salinity_trend_line,
    "brackish_band": brackish_band_line,
    "desal_plant": desal_plant_line,
    "ul_water": ul_water_line,
    "produced_water_tests": produced_water_tests_line,
    "produced_water_chemistry": produced_water_chemistry_line,
    "produced_water_permits": produced_water_permits_line,
    "seismicity": seismicity_line,
    "seismic_response_area": seismic_response_area_line,
    "swd_screen": swd_screen_line,
    "oil_gas_wellbores": oil_gas_wellbores_line,
    "oil_wells": oil_wells_line,
    "offset_design": offset_design_line,
    "ul_surface": ul_surface_line,
    "state_lease_bids": state_lease_bids_line,
    "state_minerals": state_minerals_line,
    "state_lease_terms": state_lease_terms_line,
    "pooled_units": pooled_units_line,
    "state_easement_rates": state_easement_rates_line,
    "shaking": shaking_line,
    "orphan_wells": orphan_wells_line,
    "commercial_waste_sites": commercial_waste_sites_line,
    "usable_water_bound": usable_water_bound_line,
    "groundwater_model": gam_line,
    "streams": streams_line,
    "habitat": habitat_line,
    "power": power_line,
    "fiber": fiber_line,
    "rail": rail_line,
    "airport": airport_line,
    "aviation": aviation_line,
    "oil_gas": oil_gas_line,
    "property_line": property_line_line,
    "property_line_wells": property_line_wells_line,
    "environment": environment_line,
    "leaking_tanks": leaking_tanks_line,
    "cleanup_programs": cleanup_programs_line,
    "superfund_site": superfund_site_line,
    "enforcement": enforcement_line,
    "zoning": zoning_line,
    "schools": schools_line,
    "services": services_line,
}


def _tidy(s: str | None) -> str | None:
    """Collapse runs of spaces in a rendered row.

    ACRE stores what the agency published, character for character — NBI's
    FEATURES_DESC really is "TOWN CR  &  UP RR", FRA's street field really is
    "ALLEY  STREET", and SSURGO really names a map unit "Latch-Mollville,
    frequently ponded complex" with two spaces after the comma. That is the
    right thing to keep in the field, because it is what the source says and a
    consumer joining on it needs the source's own text. It is the wrong thing
    to print: a row reading "BNSF RR  SW 1ST  NW 1ST" looks like a formatting
    bug in ACRE rather than padding in a federal inventory, and the difference
    is invisible to the person reading it. So the field keeps the source's
    text and the row presents it readably. Tabs and newlines collapse too;
    nothing else about the string changes.
    """
    return re.sub(r"[ \t\r\n]{2,}", " ", s).strip() if isinstance(s, str) else s


def _tidied(fn):
    """fn with its output tidied, and its original still reachable.

    __wrapped__ is not decoration: inspect.getsource follows it, and
    spotcheck --markers reads each row's SOURCE to learn which fields the row
    reports, so it can tell a marker backed by a layer from one left over from
    an older run. Without it every row's source is this one line, the audit
    found zero markers, and it printed "every marker is backed by the layer its
    row reports" — a clean bill of health over nothing at all.
    """
    def row(r):
        return _tidy(fn(r))
    row.__wrapped__ = fn
    row.__name__ = getattr(fn, "__name__", "row")
    row.__doc__ = getattr(fn, "__doc__", None)
    return row


LINES = {k: _tidied(v) for k, v in LINES.items()}

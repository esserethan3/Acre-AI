#!/usr/bin/env python3
"""
vet_leads — run every value-screen target through the engine's gates, locally.

    python3 platform/bulk/vet_leads.py --all
    python3 platform/bulk/vet_leads.py --county Llano

A lead survived the mispricing screen; this pass asks whether the ENGINE
would let it near a buy list. Everything here is local — the jurisdiction
overlays, the county spec, the live-feed overlay already on disk — so 18k
parcels vet in seconds and the result can regenerate with every screen run.

What is actually decided per target:
  * which groundwater district / Edwards zone / LCRA septic zone the point sits in
    (landoverlay, the same polygons the connectors use)
  * the county gates: SPEC_INCOMPLETE, the district-scoped permit moratorium
    (with today's feed overlay applied), floodplain dominance, public owner,
    attribute stubs, county specials (Travis aquifer floor, Comal access)

HONESTY ABOUT UNKNOWNS. The screen carries no road frontage and no flood
fraction, and a gate fed a default is not a gate that ran. Gates whose inputs
were absent are reported as UNKNOWN, never as passed: NO_LEGAL_ACCESS always
(frontage is never in CAD attributes), FLOODPLAIN_DOMINANT always (sfha needs
the FEMA connector). The vet verdict is therefore three-valued —
  CLEAR    every gate that could run, passed
  BLOCKED  a decisive gate failed on real data (the reason rides along)
  and every CLEAR still lists its unknowns, because "clear so far" and
  "clear" are different claims.

Output: cad_local/<County>.vet.json keyed by APN; export_leads merges it onto
the map (verdict + reasons in the popup).
"""

from __future__ import annotations
import argparse, glob, json, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from landspec import load, places_for, run_gates, Parcel, Ownership, GateResult   # noqa: E402
from landscore import _terrain_class, holders, holders_said     # noqa: E402
from landfeeds import apply_overlay, load_state                  # noqa: E402
from landingest import outline_rings                             # noqa: E402
from landoverlay import Overlays                                 # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "platform", "etl"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sitelines import site_fields                                # noqa: E402
import cadio                                                     # noqa: E402
import gcdnames                                                  # noqa: E402

# Gates whose inputs this pass cannot supply. Reported UNKNOWN, never passed.
# COMAL_ACCESS_FROM_MAINTAINED_ROAD asks whether the access road is COUNTY
# MAINTAINED, which no layer here answers, so it is starved always.
INPUT_STARVED = {"COMAL_ACCESS_FROM_MAINTAINED_ROAD"}

# NO_LEGAL_ACCESS left the always-starved set on 2026-08-27, and only halfway:
# bulk/frontage_bulk.py walks the parcel boundary against TxDOT centrelines, so
# where frontage is MEASURED the gate has a real input and runs. Where it is
# absent the gate stays starved — deliberately, because a zero cannot be told
# apart from a street the roadway inventory does not carry (measured: the gap
# from a zero-frontage boundary to the nearest centreline spreads smoothly from
# 20 m past 640 m, with no cliff where a right-of-way would put one).
ACCESS_GATE = "NO_LEGAL_ACCESS"

# Two more ways a gate can be starved, neither of them a fixed name:
# FLOODPLAIN_DOMINANT below (per parcel, where FEMA never mapped), and any
# gate the ENGINE marks starved because its own live input aged out — the
# permit moratorium when a district's page has gone unreadable for longer
# than the reading's TTL. Those arrive on the GateResult, not from a set here.
#
# FLOODPLAIN_DOMINANT is starved only where the flood pass has not run. Once
# bulk/terrain_bulk.py --flood --leads writes parcel.sfha_fraction, the gate has
# a real input and must be allowed to BLOCK — which is the whole point of
# measuring it. Starvation is therefore a per-parcel fact here, not a constant.
FLOOD_GATE = "FLOODPLAIN_DOMINANT"

# A parcel is vetted on a public supply where ccn_bulk has put it inside a
# PUC-certificated water service area, and as individual well + septic
# everywhere else. Either is still an assumption for these gates — a CCN is an
# obligation to serve, not a main at the fence, and a well outside one may
# still be on a private system — and for these gates it is the assumption that
# decides the verdict. Blocked leads say which was assumed instead of implying
# the county settled it.
WATER_ASSUMED = {"TRAVIS_AQUIFER_LOT_FLOOR", "HAYS_HTGCD_MORATORIUM",
                 "KENDALL_AQUIFER_TEST_REQUIRED", "EAA_CPM_STAGE",
                 "WILCO_UNMANAGED_AQUIFER"}


def vet_county(county: str, spec: dict, ov: Overlays) -> dict | None:
    src = os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")
    if not os.path.exists(src):
        return None
    with open(src, encoding="utf-8") as fh:
        screen = json.load(fh)
    # Only the screen's targets are vetted, so only their records are kept:
    # the county streams past (cadio.iter_records) instead of loading whole.
    wanted = {t["apn"] for t in screen.get("targets", []) if t.get("apn")}
    cad = {apn: rec for apn, rec in cadio.iter_records(os.path.join(ROOT, "cad_local", f"{county}.json")) if apn in wanted}
    cty = next((c for c in spec["counties"] if c["name"] == county), None)
    if cty is None:
        return None
    layers = set(ov.layer_names())

    out, verdicts = {}, {"CLEAR": 0, "BLOCKED": 0}
    for t in screen.get("targets", []):
        apn, lat, lon = t["apn"], t.get("lat"), t.get("lon")
        r = cad.get(apn, {})
        assert isinstance(r, dict), f"{county} {apn}: the county file's record is not an object"
        # jurisdiction, from the polygons
        gcd = None
        gcds = None
        if lat is not None and "gcd" in layers:
            hits = ov.hits(lat, lon, "gcd")
            names = [str(h.get("DISTNAME") or "").strip() for h in hits if h.get("DISTNAME")]
            gcds = names
            ch36 = [n for n in names if "AUTHORITY" not in n.upper()]
            gcd = (ch36 or names or ["NONE"])[0] if (names or True) else None
            if not names:
                gcd = "NONE"
        recharge = bool(lat is not None and "edwards_zones" in layers and any(
            "Recharge" in str(h.get("TYPE") or "") for h in ov.hits(lat, lon, "edwards_zones")))
        # The aquifer itself, not the Edwards recharge zone standing in for it.
        # Travis's 5-ac well floor keys on "over Trinity OR Edwards", and a
        # parcel over the TRINITY outside the Edwards recharge zone is exactly
        # the case the stand-in got wrong — it read False and the gate never
        # fired, reporting CLEAR on a parcel the county floor blocks.
        aquifer = None
        if lat is not None and "aquifers" in layers:
            aq_names = {str(h.get("AQ_NAME") or "").upper()
                        for h in ov.hits(lat, lon, "aquifers")}
            aq_names.discard("")
            aquifer = sorted(aq_names) or None
        lcra = bool(lat is not None and "lcra_wqz" in layers
                    and ov.hits(lat, lon, "lcra_wqz"))
        # TCEQ Priority Groundwater Management Area — a designated
        # groundwater-stress area, and a signal independent of any district's
        # drought stage. This pass runs gates and scores nothing; the lots score
        # takes 12 points of the water score for it (landscore). For a lead whose
        # whole play is "drill a well and split it", the buyer should see it on
        # the map, by the name TCEQ gives the area.
        pgma = None
        if lat is not None and "pgma" in layers:
            names = [str(h.get("PGMA_NAME") or h.get("NAME") or "").strip()
                     for h in ov.hits(lat, lon, "pgma")]
            pgma = next((gcdnames.pgma_name(n) for n in names if n), None) or ("designated PGMA"
                                                                               if names else None)

        own = Ownership(owner_name=r.get("_owner"),
                        tenure_years=r.get("ownership.tenure_years"),
                        owner_out_of_state=r.get("ownership.owner_out_of_state"),
                        owner_is_entity=r.get("ownership.owner_is_entity"))
        sfha = r.get("parcel.sfha_fraction")
        # A slope sampled inside the parcel (terrain_bulk --slope) first; the
        # 3DEP DEM window at the centroid (slope_bulk, statewide) otherwise.
        slope = r.get("parcel.avg_slope_pct")
        slope_src = "sampled inside the parcel" if slope is not None else None
        if slope is None and r.get("parcel.dem_slope_pct") is not None:
            slope, slope_src = r.get("parcel.dem_slope_pct"), f"3DEP {int(r.get('parcel.dem_res_m') or 30)} m at the centroid"
        # Distance to the nearest mapped road. This is PROXIMITY, not frontage,
        # so it never touches road_frontage_ft and NO_LEGAL_ACCESS stays
        # starved: a parcel on a road may still lack a recorded easement. It
        # can only add doubt about access, never remove it.
        road_m = r.get("parcel.nearest_road_m")
        # Measured boundary-on-road frontage. Present only where it is real;
        # absent means unmeasured, never "no frontage".
        frontage = r.get("parcel.road_frontage_ft")
        # Oil & gas. A well is a fact about the SURFACE — a pad, a tank
        # battery, a lease road — and says nothing about whether the mineral
        # estate was severed, which is a deed-records question. Recorded, never
        # gated on.
        well_m = r.get("parcel.nearest_well_m")
        well_status = r.get("parcel.nearest_well_status")
        wells_on = r.get("parcel.wells_on_site")
        # Reservoir OSSF band (TRWD's 2,000 ft around four lakes, SRA's around
        # Lake Fork, ...): the authority, not the county, permits the septic
        # there, and its lot minimum can exceed the county's. The band id keys
        # the lake_band-qualified rules in county_rules.yaml.
        lake_band = None
        if lat is not None and "lake_bands" in layers:
            for h in ov.hits(lat, lon, "lake_bands"):
                lake_band = str(h.get("BAND") or "") or None
                if lake_band:
                    break
        # The water strategy is a measurement where ccn_bulk has run, and the
        # same one value_screen scored the lead on.
        ccn = r.get("parcel.water_ccn")
        on_ccn = bool(ccn) and str(ccn).upper() != "NONE"
        ws = "public_water_ccn" if on_ccn else "individual_well"
        p = Parcel(county=county,
                   gross_acres=t["acres"],
                   sfha_fraction=sfha if sfha is not None else 0.0,
                   floodway_fraction=r.get("parcel.floodway_fraction") if r.get("parcel.flood_zones_checked") else None,
                   avg_slope_pct=slope,
                   water_strategy=ws, sewer_strategy="ossf_septic",
                   over_edwards_recharge=recharge,
                   over_trinity_or_edwards=(any("TRINITY" in n or "EDWARDS" in n
                                                for n in (aquifer or []))
                                            if aquifer is not None else recharge or None),
                   gcd=gcd, gcds=gcds,
                   within_lcra_water_quality_zone=lcra,
                   in_pgma=bool(pgma),
                   lake_band=lake_band, places=places_for(cty, lat, lon, ov.hits),
                   road_frontage_ft=frontage or 0.0,
                   land_value=r.get("parcel.land_value") or r.get("_mkt_value"),
                   ownership=own)
        results = run_gates(spec, cty, p)
        starved = set(INPUT_STARVED)
        if sfha is None:                      # no measurement -> no verdict
            starved.add(FLOOD_GATE)
        if r.get("parcel.flood_zones_checked") is None:   # floodway unmeasured -> no verdict
            starved.add("FLOODWAY_DOMINANT")
        if not frontage:                      # unmeasured != landlocked
            starved.add(ACCESS_GATE)
        # The engine can also declare a gate starved on the spot — a live
        # reading past its TTL is the case: the gate knows its own input aged
        # out, and that is not something this pass could infer from a name.
        starved |= {g.gate_id for g in results if g.starved}
        failed = [g for g in results if not g.passed and g.gate_id not in starved]
        # Land that is not for sale. A parcel inside a military installation or
        # on airport property (facilities_bulk) is federal or municipal ground
        # whatever the appraisal roll says, and the PUBLICLY_OWNED gate only
        # sees the owner name.
        for fld, gate, why in (("parcel.in_military", "INSIDE_MILITARY_INSTALLATION", "inside {v}"),
                               ("parcel.in_airport", "AIRPORT_PROPERTY", "on airport property ({v})")):
            v = r.get(fld)
            if v and str(v).upper() != "NONE":
                failed.append(GateResult(gate, False, why.format(v=v), curable=False))
        # PAD-US fee land — a state park, a WMA, a city park — is public ground
        # and not for sale. An easement is private and stays a lead (the
        # popup says the development right was sold); a proclamation boundary
        # says nothing about title.
        if r.get("parcel.protected_area_kind") == "fee" and not r.get("parcel.protected_area_m"):
            failed.append(GateResult("INSIDE_PROTECTED_AREA", False,
                                     f"inside {r.get('parcel.protected_area')} — public land", curable=False))
        unknown = sorted({g.gate_id for g in results if g.gate_id in starved})
        # A gate starved by a name in INPUT_STARVED has nothing to say beyond
        # its name. One starved by an input that AGED OUT does: what the
        # reading was when it was last seen, and how long ago. Dropping that
        # turns a stale block into a silent clearance.
        stale_reads = [g.reason for g in results if g.starved and g.reason]
        verdict = "BLOCKED" if failed else "CLEAR"
        verdicts[verdict] += 1
        out[apn] = {
            "verdict": verdict,
            "blocked_by": [{"gate": g.gate_id, "why": g.reason} for g in failed] or None,
            "unknown_gates": unknown,
            "stale_reads": stale_reads or None,
            "assumed_water": ((f"public supply — inside the {holders_said(ccn)} CCN"
                               f"{'s' if len(holders(ccn)) > 1 else ''}, certificated "
                               f"to serve; a main at the fence is not established"
                               if on_ccn else
                               "individual well + septic — a parcel on a water "
                               "CCN would face a different floor")
                              if any(g.gate_id in WATER_ASSUMED for g in failed)
                              else None),
            "water_strategy": ws,
            # The intake passes' raw fields (CCNs, highway, city/ETJ, SSURGO,
            # TxDOT project, growth, grid), carried so export_leads can render
            # the shared site lines without re-reading cad_local.
            "site": ({**site_fields(r), "parcel.county": county} if site_fields(r) else None),
            "outline": outline_rings(r) or None,               # its own line, for the rows that measure from it
            "gcd": gcd,
            "edwards_recharge": recharge or None,
            "sfha_fraction": sfha,
            # the band comes from landscore, not restated here: it is what
            # landcost prices earthwork on, and two copies would drift
            "slope_pct": slope,
            "slope_source": slope_src,
            "nearest_road_m": road_m,
            "road_frontage_ft": frontage,
            "nearest_well_m": well_m,
            "nearest_well_status": well_status,
            "wells_on_site": wells_on or None,
            "orphan_well_near": r.get("parcel.orphan_well_near"),
            "terrain": _terrain_class(slope) if slope is not None else None,
            "aquifer": aquifer,
            "lcra_zone": lcra or None,
            "pgma": pgma,
        }
        out[apn] = {k: v for k, v in out[apn].items() if v is not None}

    dest = os.path.join(ROOT, "cad_local", f"{county}.vet.json")
    with open(dest + ".tmp", "w", encoding="utf-8") as fh:        # temp and rename: never a half-written vet
        json.dump({"_generated": date.today().isoformat(),
                   "_note": ("Local-only gate vet. CLEAR means every gate that could run "
                             "passed; unknown_gates lists the ones starved of input "
                             "(frontage, FEMA flood) — 'clear so far', not 'clear'."),
                   "parcels": out}, fh)
    os.replace(dest + ".tmp", dest)
    return {"county": county, **verdicts, "total": len(out)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    spec = load(os.path.join(ROOT, "county_rules.yaml"))
    # today's live readings decide the moratorium gate, exactly as in scoring
    try:
        n = apply_overlay(spec, load_state())
    except Exception:
        n = 0
    ov = Overlays()
    if args.all:
        counties = sorted(os.path.basename(p).split(".")[0] for p in
                          glob.glob(os.path.join(ROOT, "cad_local", "*.value_screen.json")))
    elif args.county:
        counties = [args.county]
    else:
        sys.exit("--county <name> or --all")
    print(f"feed overlay: {n} district reading(s) applied")
    tot = {"CLEAR": 0, "BLOCKED": 0, "total": 0}
    for c in counties:
        r = vet_county(c, spec, ov)
        if not r:
            continue
        for k in tot:
            tot[k] += r[k]
        print(f"  {c:<11} {r['total']:>6,} leads   {r['CLEAR']:>6,} clear   {r['BLOCKED']:>5,} blocked")
    print(f"  {'TOTAL':<11} {tot['total']:>6,}         {tot['CLEAR']:>6,}         {tot['BLOCKED']:>5,}")


if __name__ == "__main__":
    main()

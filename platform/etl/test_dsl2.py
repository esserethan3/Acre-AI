#!/usr/bin/env python3
"""
Regression checks for the develop-and-sell-lots model's dsl-2 corrections —
one check per error the Burnet audit demonstrated, so none of them can come
back quietly. Run: python3 platform/etl/test_dsl2.py  (no network, no county file).

  terrain      the relief / sqrt(area) proxy is never an engine input; the zonal
               slope over the polygon is
  flood        a parcel FEMA has not mapped stays unknown, not "no floodplain"
  water        a CCN covering under half the polygon is a well parcel, and a CCN
               is scored as service-area overlap, not confirmed service
  financial    a large tract is not one-acre lots sold in 18 months: the test runs
               on net acres in the evidenced lot products and is NOT SCORED when the
               sell-out rests on the unsourced absorption rate
  acquisition  an address match is an occupancy proxy (not a homestead) and an
               entity mailed at its own parcel takes no deduction
  drought      an unpolled drought stage is a labelled missing-data prior
  location     one job-centre rule from LODES, with the dsl-1 list preserved, and a
               "major" centre defined by size for the proximity modifier
  versioning   every result carries the model version, the weights (unchanged) and
               its missing data
  portal       the index copy of a parcel scores exactly as the county record does
               (strategyscore), and "above N" is strict
  inventory    the acreage parser's three demonstrated mistakes
  outline      a measured zero frontage is not written; FEMA from the outline only
               fills a gap
"""
from __future__ import annotations
import copy, os, sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "platform", "etl"), os.path.join(ROOT, "platform", "bulk")):
    sys.path.insert(0, _p)

FAILS: list = []


def check(cond, msg):
    print(("  [PASS] " if cond else "  [FAIL] ") + msg)
    if not cond:
        FAILS.append(msg)


import landscore as LS                                              # noqa: E402
import landlocation as LL                                           # noqa: E402
from landspec import Parcel, Ownership, load, recompute_readiness  # noqa: E402
from landlocation import LocationInputs                             # noqa: E402
from landfeeds import apply_overlay, load_live                      # noqa: E402
import score_to_db as s2d                                           # noqa: E402
from load_cad_local import record_to_row, COLUMNS, water_strategy_for   # noqa: E402

SPEC = load_live(os.path.join(ROOT, "county_rules.yaml"))
BURNET, _ = s2d.county_for(SPEC, "Burnet")
LAT, LON = 30.70, -98.25


def burnet(**kw) -> Parcel:
    base: dict = dict(county="Burnet", gross_acres=2000.0, land_value=4_000_000.0, avg_slope_pct=5.0, slope_over15_share=0.02,
                sfha_fraction=0.0, flood_measured=True, water_strategy="individual_well",
                ownership=Ownership(owner_name="EXAMPLE RANCH LLC", owner_is_entity=True, owner_occupied=False, tenure_years=30.0),
                location=LocationInputs(lat=LAT, lon=LON))
    base.update(kw)
    return Parcel(**base)


def run(p: Parcel) -> dict:
    return LS.score(SPEC, BURNET, p, "develop_and_sell_lots")


def items(sub) -> dict:
    return {e["item"]: e for e in sub.evidence}


print("terrain")
rec = {"location.lon": LON, "location.lat": LAT, "parcel.gross_acres": 3868.0, "parcel.avg_slope_pct": 0.8, "parcel.slope_pct": 16.5,
       "parcel.slope_over15_share": 0.4, "parcel.slope_method": "3DEP 30 m, Horn slope, zonal over the parcel polygon"}
row = dict(zip(COLUMNS, record_to_row("Burnet", "T1", rec)))
p = s2d.build_parcel(row)
check(p.avg_slope_pct == 16.5 and p.slope_over15_share == 0.4 and "zonal" in (p.slope_method or ""),
      "the engine reads the zonal slope (16.5%) and its share over 15%, not the 0.8% relief/width proxy on the same record")
row2 = dict(zip(COLUMNS, record_to_row("Burnet", "T2", {k: v for k, v in rec.items() if k not in ("parcel.slope_pct", "parcel.slope_over15_share", "parcel.slope_method")})))
check(s2d.build_parcel(row2).avg_slope_pct is None, "a record carrying only the proxy is unmeasured (None), never flat")
r = run(burnet(avg_slope_pct=16.5, slope_method="3DEP 30 m, Horn slope, zonal over the parcel polygon"))
check(any("zonal" in str(e.get("source", "")) or "zonal" in str(e.get("item", "")) for e in r["subscores"]["physical"].evidence),
      "the physical sub-score's slope evidence names the zonal method")

print("flood")
row3 = dict(zip(COLUMNS, record_to_row("Burnet", "F1", {"location.lon": LON, "location.lat": LAT, "parcel.gross_acres": 900.0})))
p3 = s2d.build_parcel(row3)
check(p3.flood_measured is False and p3.sfha_fraction == 0.0, "no FEMA reading -> flood_measured False (the 0.0 is arithmetic, not a finding)")
r_unm, r_mea = run(burnet(flood_measured=False)), run(burnet(flood_measured=True))
fl = [e for e in r_unm["subscores"]["physical"].evidence if "floodplain" in e["item"]]
check(fl and fl[0]["status"] == "unknown" and r_unm["subscores"]["physical"].confidence < r_mea["subscores"]["physical"].confidence
      and any("not mapped by FEMA" in x for x in r_unm["subscores"]["physical"].penalties),
      "an unmapped parcel's floodplain is UNKNOWN in the evidence, lowers confidence, and is said in words")
fin = items(r_unm["subscores"]["financial"])
check(fin.get("less 1% floodplain", {}).get("status") == "unknown", "the financial net-acre arithmetic does not subtract an unmapped floodplain and says so")

print("water")
check(water_strategy_for({"water_ccn": "CITY OF X", "water_ccn_share": 0.2}) == "individual_well"
      and water_strategy_for({"water_ccn": "CITY OF X", "water_ccn_share": 0.8}) == "public_water_ccn"
      and water_strategy_for({"water_ccn": "CITY OF X"}) == "public_water_ccn" and water_strategy_for({"water_ccn": "NONE"}) == "individual_well",
      "a CCN covering under half the polygon plats on wells; at half or more, on the CCN; unmeasured share keeps the centroid call")
rw = run(burnet(water_strategy="public_water_ccn", water_ccn_name="EXAMPLE WSC", water_ccn_share=1.0))
w = rw["subscores"]["water"]
check(w.confidence <= 0.6 and any("service-area overlap" in x for x in w.penalties)
      and any(e["status"] == "unknown" and "will-serve" in e["item"] for e in w.evidence),
      "a CCN is scored as service-area overlap: confirmed service (will-serve) and capacity stay unknown, confidence ≤ 0.6")

print("financial")
rf = run(burnet())
f = rf["subscores"]["financial"]
prods = [x.get("product") for x in (f.detail or {}).get("products", [])]
check(f.value is None and "financial" in rf["imputed_subscores"] and (f.detail or {}).get("verdict") == "INSUFFICIENTLY SUPPORTED",
      "a 2,000-acre tract's financial test is NOT SCORED (sell-out rests on the unsourced absorption rate) and the composite imputes it")
check(set(prods) <= {"5ac", "10ac"} and prods and "1ac" not in prods,
      f"the lot products are the ones the price evidence is about ({prods}), never one-acre lots against a five-acre band")
pr = next(x for x in f.detail["products"] if "lots" in x)
check(pr["lots"] < 2000 / pr["lot_acres"] and pr["street_row_acres"] > 0 and pr["sellout_months"] > 18 and pr["phases_of_18_months"] > 1,
      f"lots are counted on net acres less street right-of-way ({pr['lots']} {pr['lot_acres']:g}-ac lots, {pr['street_row_acres']} ac ROW) with phasing shown")
check(any(e["status"] == "assumed" and "sell-out" in e["item"] for e in f.evidence), "the sell-out is labelled ASSUMED with its source")
check(LS.UNSCORED_PRIOR["financial"] == LS.FINANCIAL_NO_BASIS_BASE == 25.0, "the unscored financial prior is 25 (the no-basis anchor), not a flattering default")

print("acquisition")
ra_ent = run(burnet(ownership=Ownership(owner_name="X RANCH LLC", owner_is_entity=True, owner_occupied=True, tenure_years=30.0)))
ra_per = run(burnet(ownership=Ownership(owner_name="JANE DOE", owner_is_entity=False, owner_occupied=True, tenure_years=30.0)))
ra_abs = run(burnet(ownership=Ownership(owner_name="JANE DOE", owner_is_entity=False, owner_occupied=False, tenure_years=30.0)))
check(ra_ent["subscores"]["acquisition"].value > ra_per["subscores"]["acquisition"].value
      and any("address match" in x for x in ra_per["subscores"]["acquisition"].penalties),
      "a person mailed at the parcel takes the occupancy deduction, worded as an address match; an entity mailed there does not")
check(any("homestead" in e["item"] and e["status"] == "unknown" for e in ra_abs["subscores"]["acquisition"].evidence),
      "the homestead exemption is listed as unknown — the address match is not presented as one")

print("drought")
# SPEC carries the live overlay, whose readings count for 14 days after a poll: what it holds for Burnet's district
# depends on the day the feeds were last polled. So the unpolled stage is made from the file alone, as county_for
# makes a county, and a fresh reading is applied to a copy of it.
RAW = load(os.path.join(ROOT, "county_rules.yaml"))


def county_of(spec: dict, name: str) -> dict:
    entry = next(c for c in spec["counties"] if c["name"] == name)
    return entry if recompute_readiness(entry)[0] else s2d.degrade_county(entry)


def drought(spec: dict) -> list:
    sub = LS.score(spec, county_of(spec, "Burnet"), burnet(), "develop_and_sell_lots")["subscores"]["water"]
    return [e for e in sub.evidence if "drought" in e["item"]]


dr = drought(RAW)
check(dr and all(e["status"] == "unknown" and "missing-data prior" in e["treatment"] for e in dr),
      "an unpolled drought stage is evidence 'unknown' with the −10 missing-data prior named, not 'no deduction'")
FED = copy.deepcopy(RAW)
fed_n = apply_overlay(FED, {"readings": {"ctgcd_drought_v1": {
    "parser_id": "ctgcd_drought_v1", "ok": True, "source_url": "fixture://ctgcd", "as_of": date.today().isoformat(),
    "current_stage": "Stage 2 (Moderate)", "new_permit_moratorium": False, "curtailment_pct": None,
    "confidence": 0.7, "evidence": "a fixture reading"}}})
check(fed_n == 1 and not drought(FED) and drought(RAW) == dr,
      "a fresh reading of the district's stage is scored as read, with no missing-data prior, and the file is "
      "untouched")

print("location")
names = set(LL.JOB_CENTERS)
check(any(n.startswith("Killeen") for n in names) and any(n.startswith("Temple") for n in names) and any(n.startswith("Marble Falls") for n in names),
      "the LODES rule includes Killeen, Temple and Marble Falls (every place of 5,000+ jobs within 100 mi)")
check(not any(n.startswith("Marble Falls") for n in LL.MAJOR_CENTERS) and any(n.startswith("Killeen") for n in LL.MAJOR_CENTERS),
      "a 'major employment center' for the proximity modifier is 15,000+ jobs: Marble Falls counts in the gravity sum, not as major")
check(len(LL.JOB_CENTERS_DSL1) == 15 and LL.JOB_CENTERS_DSL1["Austin CBD"][2] == 100.0, "the dsl-1 hand list is preserved as the baseline")
loc = run(burnet())["subscores"]["location"]
check(any("ESTIMATED" in x and "not routed" in x for x in loc.penalties), "drive times are labelled estimated, not routed")

print("versioning")
rv = run(burnet())
check(rv["model_version"].startswith("dsl-2") and rv["weights"] == {"location": 0.22, "physical": 0.18, "water": 0.20,
                                                                    "entitlement": 0.20, "financial": 0.15, "acquisition": 0.05},
      "the result carries model dsl-2 and the develop-and-sell-lots weights are unchanged")
check(isinstance(rv["missing_data"], list) and any(e["item"] == "financial sub-score" for e in rv["missing_data"]) and "heuristic uncertainty range" in rv["band_formula"] and "not a statistically calibrated" in rv["band_formula"],
      "missing data is listed (the imputed financial sub-score among it) and the band is described as a heuristic range, not a calibrated interval")

print("portal")
import strategyscore as ss                                          # noqa: E402
full = {"_owner": "CITY OF EXAMPLE", "location.lon": LON, "location.lat": LAT, "parcel.gross_acres": 800.0, "parcel.land_value": 2_000_000.0,
        "parcel.slope_pct": 6.0, "parcel.sfha_fraction": 0.01, "ownership.owner_is_entity": True}
pf = ss.develop_lots("Burnet", "P1", full)
idx_row = {k: v for k, v in {**full, **ss.flags(full)}.items() if k != "_owner"}          # what the index keeps: no name
pi = ss.develop_lots("Burnet", "P1", idx_row)
check(pf["score"] == pi["score"] and pf["gates_passed"] is False and pi["gates_passed"] is False
      and any(g["gate"] == "PUBLICLY_OWNED" for g in pi["blocking"]),
      "an index row without the owner name scores and gates exactly as the full record (the public-owner flag travels, the name does not)")
f_ = ss.index_fields(pf)
check(f_["score.dsl"] == pf["score"] and f_["score.dsl_version"] == pf["model_version"] and f_["score.dsl_gates_passed"] is False,
      "the index columns are the payload's own score, version and gate result")
import criteria                                                      # noqa: E402
q = criteria.parse("Burnet County, 500 acres or larger, develop and sell lots score strictly above 85")
check(q["strategy"] == "develop_and_sell_lots" and q["min_strategy_score"] == 85 and q["strategy_strict"] and q["acres_min"] == 500
      and q["counties"] == ["Burnet"] and '"score.dsl" > 85' in criteria.where_sql(q) and "dsl_gates_passed" in criteria.where_sql(q)
      and not q["exclude_floodway"],
      "the developer's sentence reads as county + acreage + a STRICT strategy-score floor + the strategy's gates, without the default floodway pre-screen")
check('"score.dsl" >= 70' in criteria.where_sql(criteria.parse("develop and sell lots, score at least 70")), "'at least' is inclusive")

print("inventory")
import county_inventory as ci                                        # noqa: E402
check(ci.legal_desc_acres("ABS 123 SUR 4 .542 AC") == 0.542, "'.542 AC' is 0.542 acres, not 542")
check(ci.legal_desc_acres("PT OF 640 AC, TRACT 2, 12.5 AC") == 12.5, "a parent tract's acreage ('PT OF 640 AC') is not the parcel's")
check("0" in ci.PLACEHOLDER_IDS and "" in ci.PLACEHOLDER_IDS, "a placeholder PROP_ID ('0', '') is not an identity that groups unrelated polygons")

print("outline")
import outline_bulk as ob                                            # noqa: E402
summ = {"measured": "2026-10-07", "pieces": [{"gross_acres": 1000.0, "net_developable_acres": 950.0, "frontage_m": 0, "flood_panels": 1,
                                              "slope": {"cells": 10, "mean_pct": 5.0},
                                              "constraints": [{"key": "sfha", "acres": 40.0}, {"key": "floodway", "acres": 5.0}]}]}
u0 = ob.fields_from(summ, {})
check("parcel.road_frontage_ft" not in u0 and u0["parcel.outline_frontage_m"] == 0, "a measured zero frontage is not written as frontage (a road-layer gap, not landlocked)")
check(u0["parcel.sfha_fraction"] == 0.04 and u0["parcel.flood_zones_checked"] and "outline" in u0["parcel.sfha_source"],
      "an outline that finds FEMA panels fills a parcel the county pass left unmapped, and says where the figure came from")
u1 = ob.fields_from({**summ, "pieces": [dict(summ["pieces"][0], frontage_m=100)]}, {"parcel.sfha_fraction": 0.1})
check(u1["parcel.road_frontage_ft"] == 328 and "parcel.sfha_fraction" not in u1, "positive frontage is written in feet; a county-pass flood figure is not overwritten")

print("reconciliation and acreage")
import county_reconcile as cr_                                       # noqa: E402
check(cr_.classify(100.0, 98.0, 98.0, 100.0) == "same_parcel_other_id" and cr_.classify(100.0, 40.0, 97.0, 45.0) == "split_or_merged"
      and cr_.classify(100.0, 95.0, 95.0, 400.0) == "split_or_merged" and cr_.classify(100.0, 5.0, 5.0, 50.0) == "no_counterpart"
      and cr_.classify(100.0, 50.0, 60.0, 80.0) == "boundary_revision" and cr_.classify(0.0, 0, 0, 0) == "invalid",
      "a one-sided key is classified by its polygon: same parcel under another id, split/merged, redrawn, no counterpart, invalid")
af = ci.acreage_fields(457.02, 915.94)
check(af["parcel.acquisition_acres"] == 457.02 and "legal" in af["parcel.acquisition_acres_basis"] and af["parcel.acres_discrepancy_pct"] == 50.1,
      "the acquisition acreage is the district's legal figure where recorded, with the polygon discrepancy beside it")
af2 = ci.acreage_fields(None, 12.5)
check(af2["parcel.acquisition_acres"] == 12.5 and "polygon" in af2["parcel.acquisition_acres_basis"] and "parcel.acres_discrepancy_pct" not in af2,
      "no legal acreage -> the mapped polygon, said so, and no discrepancy invented")
w = criteria.where_sql(criteria.parse("Burnet County, 500 acres or larger, develop and sell lots"))
check('coalesce("parcel.acquisition_acres", "parcel.gross_acres") >= 500' in w and '"parcel.gross_acres" >= 500' not in w,
      "the search's acreage term reads the same acquisition acreage the inventory decided eligibility on")
check(criteria.acres_of({"parcel.acquisition_acres": 457.0, "parcel.gross_acres": 916.0}) == 457.0 and criteria.acres_of({"parcel.gross_acres": 9.0}) == 9.0,
      "a result row shows the acquisition acreage, the polygon where none is stamped")
a_ = ss.acreage({"parcel.acquisition_acres": 457.02, "parcel.gross_acres": 915.94, "parcel.legal_acres": 457.02,
                 "parcel.acquisition_acres_basis": "district legal", "parcel.acres_discrepancy_pct": 50.1}, 870.0)
check(a_["acquisition_acres"] == 457.0 and a_["polygon_acres"] == 915.9 and a_["net_developable_acres"] == 870.0 and a_["material_discrepancy"],
      "the payload keeps acquisition, polygon and net developable acreage apart and flags a material discrepancy")
import candidate_dispositions as cd_                                 # noqa: E402
check(cd_.disposition(457.0, True, True, 58.6, False, 500) == "excluded: acquisition acreage under 500"
      and cd_.disposition(642.0, True, False, 52.9, False, 500) == "excluded: blocked by a strategy gate"
      and cd_.disposition(1372.0, True, True, 60.6, True, 500) == "in search"
      and cd_.disposition(1372.0, True, True, 60.6, False, 500).startswith("ERROR"),
      "each candidate gets one disposition, and a parcel that meets every term but is missing from the search is an error")

print("financial status and the band")
fs = ss.financial_status({"imputed": True, "used": 25.0}, {"supported": False, "verdict": "INSUFFICIENTLY SUPPORTED"})
fs2 = ss.financial_status({"imputed": False, "used": 5.0}, {"supported": True, "verdict": "DOES NOT PENCIL"})
check(fs["financial_status"] == "insufficient_evidence" and "placeholder" in fs["financial_label"] and "not a finding" in fs["financial_label"]
      and fs2["financial_status"] == "supported" and "SUPPORTED FINDING: DOES NOT PENCIL" == fs2["financial_label"],
      "an imputed 25 reads as insufficient evidence, never as a finding that the project fails; a supported 'does not pencil' reads as a finding")
pl = ss.develop_lots("Burnet", "P2", {**full, "_owner": "EXAMPLE RANCH LLC", "parcel.gross_acres": 2000.0, "parcel.land_value": 4_000_000.0})
check(pl["lots"]["financial_status"] == "insufficient_evidence" and all("not a finding" in x["verdict_label"] for x in pl["lots"]["products"] if "verdict" in x)
      and "statistical" in pl["band_label"],
      "an unsupported lot test's product verdicts are labelled indicative, and the band is labelled a heuristic range")

print("statewide coverage (2026-10-08)")
check(LL.job_centers_for("Burnet") is LL.JOB_CENTERS and LL.job_centers_for("Travis") is LL.JOB_CENTERS,
      "the 13 counties the model was built for keep exactly the job centres they had, so no published score moves")
den = LL.job_centers_for("Denton")
check(any(n.startswith("Dallas") for n in den) and any(n.startswith("Fort Worth") for n in den) and set(LL.JOB_CENTERS) <= set(den),
      "a county outside the 13 adds the places within 100 miles of its own centre (Denton sees Dallas and Fort Worth)")
v_den = LL.score_location_full({"name": "Denton"}, LocationInputs(lat=33.2, lon=-97.3))[0] or 0.0
check(v_den > 50, f"a Denton tract 30 miles from Dallas is no longer scored as remote (location {v_den:.0f})")
from landspec import PUBLIC_OWNER                                   # noqa: E402
pub = ["U S A", "U S ARMY CORP OF ENGINEERS", "U S GOVERNMENT", "TRAVIS COUNTY", "TRAVIS COUNTY TRUSTEE", "PORT OF HOUSTON AUTHORITY",
       "HARRIS COUNTY FLOOD CONTROL DISTRICT", "DART", "DALLAS & FT WORTH CITIES", "MARBLE FALLS CITY OF"]
private = ["USA REAL ESTATE LLC", "COUNTY LINE RANCH LLC", "HILL COUNTY RANCH LLC", "DARTMOUTH HOLDINGS", "CITIES SERVICE OIL CO", "SMITH JOHN"]
check(all(PUBLIC_OWNER.search(n) for n in pub) and not any(PUBLIC_OWNER.search(n) for n in private),
      "the public-owner gate reads the statewide spellings (U S A, a county without 'of', port and transit authorities) and no private name")
hc = ss.holding_class
check(hc({"_owner": "BNSF RAILWAY"}) and hc({"_owner": "EXXON MOBIL CORPORATION"}) and hc({"_owner": "CAPITOL AGGREGATES INC"})
      and hc({"_owner": "NATURE CONSERVANCY THE"}) and hc({"_owner": "TEXAS DISPOSAL SYSTEMS"}),
      "railroads, refineries, quarries, conservation land and landfills are not development holdings")
check(not hc({"_owner": "RAILROAD CREEK RANCH LLC"}) and not hc({"_owner": "LIMESTONE RANCH LP"}) and not hc({"_owner": "HANSON JOHN"})
      and not hc({"_owner": "CONCRETE ISLAND LLC"}),
      "a ranch named for a creek, a rock or a family is not gated by its name")
check(hc({"parcel.state_land_use": "F2"}) and hc({"parcel.state_land_use": "J5"}) and hc({"parcel.state_land_use": "X"})
      and not hc({"parcel.state_land_use": "E1,F1"}) and not hc({"parcel.state_land_use": "D1"}) and not hc({}),
      "an all-industrial, utility or exempt appraisal class gates; a ranch with one commercial improvement, open-space land, or no code does not")
ph = ss.develop_lots("Burnet", "P3", {**full, "_owner": "CAPITOL AGGREGATES INC", "parcel.gross_acres": 2000.0, "parcel.land_value": 4_000_000.0})
check(not ph["gates_passed"] and any(b["gate"] == "NOT_A_DEVELOPMENT_HOLDING" and not b["curable"] for b in ph["blocking"])
      and ss.flags({"_owner": "CAPITOL AGGREGATES INC"})["ownership.holding_class"],
      "a quarry holding fails the develop-and-sell-lots gates, and the flag travels to the index (no owner name needed there)")

trav, _ = s2d.county_for(SPEC, "Travis")
fin_nomin = LS.score_financial(trav, burnet(county="Travis", water_strategy="public_water_ccn"), {"underwritable_lots": None})
check(fin_nomin.value == LS.FINANCIAL_NO_BASIS_BASE and any("county minimum unknown" in x for x in fin_nomin.penalties),
      "with no county minimum on file the financial line opens at the no-basis anchor (25), not the 60 a tested tract starts from")

print()
if FAILS:
    print(f"{len(FAILS)} dsl-2 check(s) FAILED")
    sys.exit(1)
print("all dsl-2 regression checks passed")

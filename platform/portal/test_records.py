#!/usr/bin/env python3
"""
test_records — the land desk's rules, offline: what a legal description names,
what reservoir an RRC field points at, how a W-1 detail page parses, how an
instrument is matched to a tract and labelled, what a runsheet row says, and
that a sample set is always labelled as one.

    python3 platform/portal/test_records.py

Nothing here touches the network. The OCR check runs only where tesseract is
installed, and says so when it is skipped.
"""
from __future__ import annotations
import os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault("ACRE_RECORDS", tempfile.mkdtemp(prefix="acre-records-"))
import landrecords as L                                             # noqa: E402
import instruments as I                                             # noqa: E402
import records_sample as RS                                         # noqa: E402
import waterdesk as WD                                              # noqa: E402

FAILS = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  — {detail}"))
    if not cond:
        FAILS.append(name)


# ---- legal descriptions: the district's text names the survey unit
t = L.legal_terms("ABS 218 SUR 536 DOWNMANN H M 1012.1710 AC (1-D-1W)")
check("Travis legal: abstract 218, survey 536", t.get("abstract") == "218" and t.get("survey_no") == "536", t)
t = L.legal_terms("ALL, SEC: 13, BLK: 41-T1S")
check("Midland legal: section 13, block 41 T1S", t.get("section") == "13" and t.get("block") == "41 T1S", t)
t = L.legal_terms("508.2 AC OUT OF SEC: 46, BLK: 40-T1S")
check("part of a section still names the section", t.get("section") == "46" and t.get("block") == "40 T1S", t)
check("a lot-and-block legal names no abstract", "abstract" not in L.legal_terms("BLK: 001, LOT: 002, ADDN: MIDLAND COUNTRY CLUB EST"))

# ---- RRC field names -> the reservoir
for field, want in (("SPRABERRY (TREND AREA)", "Spraberry"), ("LOWE, WEST (STRAWN)", "Strawn"), ("GARDEN CITY, S. (WOLFCAMP)", "Wolfcamp"),
                    ("SPRABERRY (TREND AREA) Primary Field", "Spraberry"), ("BRYANT G. (ATOKA)", "Atoka"), ("PHANTOM (WOLFCAMP)", "Wolfcamp"),
                    ("EAGLEVILLE (EAGLE FORD-2)", "Eagle Ford"), ("FUSSELMAN", "Fusselman")):
    check(f"formation: {field} -> {want}", L.formation(field) == want, L.formation(field))

# ---- W-1 detail page: the tables the RRC prints
HTML = """<table><tr><td>Status #: 729930 - 99</td></tr><tr><td>API #: 329-37813</td></tr></table>
<table><tr><td>Operator: 263696 - EXAMPLE OIL CO.</td></tr><tr><td>Issued: 12/16/2011, Filed: Online</td></tr></table>
<table><tr><td>Lease Name: FEE 'AZ'</td></tr><tr><td>Well #: 1312, District: 08, County: MIDLAND</td></tr></table>
<table><tr><td>Filing Purpose: New Drill</td></tr><tr><td>Wellbore Profiles: Vertical</td></tr></table>
<table><tr><td>Status: Approved</td><td>View Current W-1</td></tr></table>
<table><tr><td>Well Status Code</td><td>Spud Date</td><td>Drilling Completed</td><td>Surface Casing Date</td></tr>
<tr><td>W - Final Completion</td><td>01/11/2012</td><td>01/22/2012</td><td>01/12/2012</td></tr></table>
<table><tr><td>Field Name</td><td>Completed Well Type</td><td>Completed Date</td><td>Validated Date</td></tr>
<tr><td>SPRABERRY (TREND AREA)</td><td>Oil Well</td><td>01/22/2012</td><td>04/29/2013</td></tr>
<tr><td>LOWE, WEST (STRAWN)</td><td>Oil Well</td><td>01/22/2012</td><td>04/29/2013</td></tr></table>
<table><tr><td>Filing Purpose</td><td>Wellbore Profiles</td><td>Lease Name</td><td>Well #</td><td>SWR</td><td>Total Depth</td><td>Horizontal Wellbore</td></tr>
<tr><td>New Drill</td><td>Vertical</td><td>FEE 'AZ'</td><td>1312</td><td>SWR 38</td><td>11400</td><td></td></tr></table>
<table><tr><td>Section</td><td>Block</td><td>Survey</td><td>Abstract #</td><td>County</td></tr><tr><td>13</td><td>41 T1S</td><td>T&amp;P RR CO</td><td>334</td><td>MIDLAND</td></tr></table>
<table><tr><td>District</td><td>Field Name</td><td>Field #</td><td>Completion Depth</td><td>Lease Name</td><td>Well #</td><td>Well Type</td><td>Acres</td></tr>
<tr><td>08</td><td>SPRABERRY (TREND AREA) Primary Field</td><td>85280300</td><td>8000</td><td>FEE 'AZ'</td><td>1312</td><td>Oil Well</td><td>640.0</td></tr>
<tr><td>District</td><td>Field Name</td><td>Field #</td><td>Completion Depth</td><td>Lease Name</td><td>Well #</td><td>Well Type</td><td>Acres</td></tr>
<tr><td>08</td><td>LOWE, WEST (STRAWN)</td><td>55262500</td><td>10633</td><td>FEE 'AZ'</td><td>1312</td><td>Oil Well</td><td>640.0</td></tr></table>"""
p = L.parse_permit(HTML)
check("permit: operator and number", p.get("operator") == "EXAMPLE OIL CO." and p.get("operator_no") == "263696", p.get("operator"))
check("permit: lease, well, district, county", p.get("lease") == "FEE 'AZ'" and p.get("well_no") == "1312" and p.get("district") == "08" and p.get("county") == "Midland", p)
check("permit: spud and completion dates", p.get("spud") == "2012-01-11" and p.get("drilled") == "2012-01-22", (p.get("spud"), p.get("drilled")))
check("permit: two completed fields", [f["field"] for f in p["completed_fields"]] == ["SPRABERRY (TREND AREA)", "LOWE, WEST (STRAWN)"], p["completed_fields"])
check("permit: completion depths from the fields table", [f["completion_depth_ft"] for f in p["fields"]] == [8000.0, 10633.0] and p["fields"][0]["primary"], p["fields"])
check("permit: survey", p["survey"] == {"section": "13", "block": "41 T1S", "survey": "T&P RR CO", "abstract": "334", "county": "Midland"}, p["survey"])
s = L.well_summary({"permits": [p]})
check("well summary: year and depth per reservoir", [(f["field"], f["year"], f["depth_ft"]) for f in s["fields"]] ==
      [("SPRABERRY (TREND AREA)", 2012, 8000.0), ("LOWE, WEST (STRAWN)", 2012, 10633.0)], s["fields"])
check("api10", L.api10("32937813") == "42-329-37813")

# ---- pay zones: aggregation over wells, offline
_wa, _pm = L.wells_around, L.permit
try:
    L.wells_around = lambda c, a, r=2.0: {"wells": [{"api": "32937813", "api10": "42-329-37813", "on_tract": True, "state": "active", "dist_m": 0},
                                                    {"api": "32900001", "api10": "42-329-00001", "on_tract": False, "state": "active", "dist_m": 900},
                                                    {"api": None, "api10": "no API number", "on_tract": False, "state": "plugged or dry", "dist_m": 50}],
                                          "counts": {"on_tract": 1}, "laterals": [], "pipelines": []}
    L.permit = lambda api, refresh=False, fetch=True: {"permits": [p]} if api else None
    z = L.pay_zones("Midland", "x", 2.0)
    zs = {r["zone"]: r for r in z["zones"]}
    check("pay zones: two reservoirs, shallow first", [r["zone"] for r in z["zones"]] == ["Spraberry", "Strawn"], list(zs))
    check("pay zones: on-tract and offset counts", zs["Spraberry"]["on_tract"] == 1 and zs["Spraberry"]["offset"] == 1, zs["Spraberry"])
    check("pay zones: a hole with no API is counted apart, not as detail to fetch", z["wells_without_api"] == 1 and z["wells_without_permit_data"] == 0, (z["wells_without_api"], z["wells_without_permit_data"]))
    check("pay zones: completion year", zs["Strawn"]["years"] == {2012: 2}, zs["Strawn"]["years"])
finally:
    L.wells_around, L.permit = _wa, _pm

# ---- matching an instrument to the tract's survey unit
SURV = [{"abstract": "A-334", "abstract_no": "334", "survey": "T&P RR CO", "block": "41 T1S", "section": "13"}]
m = I.match({"legal": {"Sec": "13", "Block": "41 T1S", "Survey": "T&P RR CO", "Abst": "334"}}, SURV, set())
check("EXACT: abstract and section named", m["label"] == "EXACT", m)
m = I.match({"legal": {"Survey": "T&P RR CO", "Abst": "334"}}, SURV, set())
check("ABSTRACT: abstract named, no section", m["label"] == "ABSTRACT", m)
m = I.match({"legal": {"Sec": "12", "Block": "41 T1S", "Abst": "999"}}, SURV, set())
check("a different section and abstract: no match", m["label"] is None, m)
m = I.match({"legal": {}, "grantors": ["PAT EXAMPLE"], "grantees": ["A BANK"]}, SURV, {"PAT EXAMPLE"})
check("NAME ONLY: a party in the chain, no legal", m["label"] == "NAME ONLY", m)
m = I.match({"legal": {}, "grantors": ["ESTATE OF PAT EXAMPLE, DECEASED"], "grantees": []}, SURV, {"PAT EXAMPLE"})
check("an estate is the decedent's party", m["label"] == "NAME ONLY", m)
m = I.match({"legal": {"Sec": "13", "Block": "41 T2S", "Survey": "T&P RR CO"}}, SURV, set())
check("the same section and block in another township: no match", m["label"] is None, m)
m = I.match({"legal": {"Sec": "13", "Block": "4", "Survey": "T&P RR CO"}}, SURV, set())
check("block 4 is not block 41", m["label"] is None, m)
m = I.match({"legal": {"Sec": "12", "Secs": "12 13", "Block": "41 T1", "Survey": "T&P RR CO"}}, SURV, set())
check("EXACT: one of several sections, a township without N or S", m["label"] == "EXACT", m)
m = I.match({"legal": {"Sec": "13"}, "legal_raw": "Sec 13", "grantors": ["PAT EXAMPLE"], "grantees": []}, SURV, {"PAT EXAMPLE"})
check("NAME ONLY: the tract's section with no survey, a party in the chain", m["label"] == "NAME ONLY" and "section 13" in m["why"], m)
m = I.match({"legal": {"Sec": "9"}, "legal_raw": "Sec 9", "grantors": ["PAT EXAMPLE"], "grantees": []}, SURV, {"PAT EXAMPLE"})
check("another section with no survey is another tract's", m["label"] is None, m)
m = I.match({"legal": {"Survey": "T&P RR CO"}}, SURV, set())
check("the T&P named with no block or section places no land", m["label"] is None, m)
m = I.match({"legal": {"Survey": "T&P RR CO", "Block": "41 T1S"}}, SURV, set())
check("ABSTRACT: the T&P block and township, no section", m["label"] == "ABSTRACT", m)

# ---- the index books' land descriptions, in the ledgers' shorthand
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "etl"))
from lgs_returnlog import ledger_legal  # noqa: E402
lg, raw = ledger_legal("NW1/4 11-37-1S")
check("ledger: section-block-township in one", lg.get("Sec") == "11" and lg.get("Block") == "37 T1S" and lg.get("Survey") == "T&P RR CO", lg)
lg, raw = ledger_legal("SE/4 Sec 62 & SW/4 Sec 63 Blk \"A\" B+C Sur.")
check("ledger: two sections in Bauer & Cockrell block A", lg.get("Secs") == "62 63" and lg.get("Block") == "A" and lg.get("Survey") == "BAUER & COCKRELL", lg)
lg, raw = ledger_legal("EAST 1/2 SECT. 4, BLK NO 35, TAP 1 NORTH, T&P SURVEY")
check("ledger: 'Sect.', 'Blk No' and a township spelled out", lg.get("Sec") == "4" and lg.get("Block") == "35 T1N", lg)
lg, raw = ledger_legal("S/2 SUR 25 BLK 37 T&P 1-S")
check("ledger: a T&P section written as a survey number", lg.get("Sec") == "25" and lg.get("Block") == "37 T1S", lg)
lg, raw = ledger_legal("Labor 22, League 260, Borden Co. Sch. Land")
check("ledger: a labor in a league of county school land", lg.get("Survey") == "BORDEN CSL" and lg.get("Sec") == "260" and lg.get("Labor") == "22", lg)
check("ledger: 'See Rec.', a ditto mark and acreage alone name no land",
      all(ledger_legal(t) == ({}, "SEE RECORD") for t in ("See Rec.", '"', "120 acres", "See Vol. 54, Page 12")))
check("ledger: a town addition names land, though not a survey", ledger_legal("Brownlee Lots") == ({}, "Brownlee Lots"))
from lgs_returnlog import parse_legal  # noqa: E402
check("index: several sections in one block", parse_legal("SEC 25, 26 BLK 36 T-1-N").get("Secs") == "25 26", parse_legal("SEC 25, 26 BLK 36 T-1-N"))
check("index: sections in two blocks are not paired by guess", "Secs" not in parse_legal("E/2 SEC 46, SW/4 SEC 25 BLK 35 T-1-N, SEC 47 BLK 34 T-3-N"))

# ---- the sample set is a sample, everywhere it appears
check("every sample party reads as fictitious", all(any(w in n for w in ("SAMPLE", "EXAMPLE", "DEMO", "SPECIMEN", "PLACEHOLDER"))
                                                    for d in RS.SET for n in d["grantors"] + d["grantees"]),
      [n for d in RS.SET for n in d["grantors"] + d["grantees"] if not any(w in n for w in ("SAMPLE", "EXAMPLE", "DEMO", "SPECIMEN", "PLACEHOLDER"))])
rows = I.sample_rows(RS.COUNTY, RS.APN)
check("sample rows are flagged", rows and all(r["sample"] and r["source"] == "sample" for r in rows))
check("no sample on any other tract", I.sample_rows("Travis", "0456180304") == [] and not I.sample_available("Travis", "0456180304"))
check("names keep their entity suffixes", I.name_case("SPECIMEN ENERGY LLC") == "Specimen Energy LLC" and I.name_case("EXAMPLE FAMILY PARTNERS, LTD.") == "Example Family Partners, Ltd.")

# ---- effects on title, from a read
rd = {"fields": [{"key": "term", "value": "3 years"}, {"key": "royalty", "value": "1/4"}, {"key": "land", "value": "The South one-half (S/2) of Section 13 ..."}]}
e = I.effect({"class": "lease", "type": "Oil and gas lease", "grantees": ["SPECIMEN ENERGY LLC"]}, rd)
check("lease effect names term, royalty and the part leased", e == "Leases the minerals to Specimen Energy LLC: 3 years primary term, 1/4 royalty — the S/2 of the section only", e)
e = I.effect({"class": "release", "type": "Release of lien", "grantees": ["X"]}, {"fields": [{"key": "refers_to", "value": "Vol 1012 Pg 77"}]})
check("release effect names what it releases", e == "Releases the lien at Vol 1012 Pg 77", e)
e = I.effect({"class": "easement", "type": "Right-of-way easement", "grantees": ["SAMPLE PIPELINE CO."], "index_only": True}, None)
check("an index-only row says the copy is not in hand", "copy not in hand" in e, e)

# ---- copy request: priced at the page rate, never sent
cr = I.copy_request([{"id": "a", "no": 1, "type": "Deed", "pages": 3}, {"id": "b", "no": 2, "type": "Lease", "pages": 2}, {"id": "c", "no": 3, "type": "Plat"}], ["a", "c"])
check("copy request: pages and fee", cr["pages"] == 4 and cr["fee_estimate"] == 4.0, cr)
check("copy request: a draft", cr["status"].startswith("draft"), cr["status"])

# ---- a note that would start a formula is quoted in every export
an = {"instruments": [{"no": 1, "id": "S01", "type": "Warranty deed", "dated": "1974-03-12", "filed": "1974-03-20", "volume": "612", "page": "233",
                       "grantors": ["SAMPLE RANCH CO."], "grantees": ["PAT EXAMPLE"], "effect": "Conveys the tract", "match": "EXACT"}],
      "counts": {"documents": 1, "first_year": "1974", "last_year": "1974"}, "surveys": [], "source": "sample"}
csvt = I.runsheet_csv("Midland", "x", an, {"S01": "=HYPERLINK(\"http://x\")"})
check("runsheet CSV: a formula in a note is quoted", "'=HYPERLINK" in csvt and "SAMPLE INSTRUMENTS" in csvt, csvt[-200:])

# ---- the water desk: what a driller's report says, and what it does not
check("water: the latest level on a report", WD._level({"levels": [{"ft": 120.0, "date": "2006-01-01"}, {"ft": 141.0, "date": "2008-02-20"}]}) == (141.0, "2008-02-20"))
check("water: a banded yield is its midpoint, and never a pumping test", WD._yield({"tests": [{"type": "Pump", "form": "range", "gpm_low": 10.0, "gpm_high": 20.0}]}) == (15.0, "Pump", False))
check("water: an exact pumping test is marked as one", WD._yield({"tests": [{"type": "Pump", "form": "number", "gpm": 40.0}]}) == (40.0, "Pump", True))
check("water: strata keep the driller's own word", WD._strata({"strata": [{"top_ft": 843.0, "bottom_ft": 943.0, "water": "Trinity"}]}) == '843–943 ft "Trinity"')
_q, _d = WD._query, WD._detail
_t = L.tract
try:
    L.tract = lambda c, a: {"county": c, "apn": a, "lon": -98.0, "lat": 30.0, "acres": 640.0, "_legal": "",
                            "rings": [[[-98.005, 29.995], [-97.995, 29.995], [-97.995, 30.005], [-98.005, 30.005], [-98.005, 29.995]]]}
    WD._query = lambda bbox: [
        {"WellReportTrackingNumber": "1", "ProposedUse": "Domestic", "LatitudeDD": 30.0, "LongitudeDD": -98.0, "BoreholeDepthFt": 800.0, "DateOfWellCompletion": 1199145600000},
        {"WellReportTrackingNumber": "2", "ProposedUse": "Irrigation", "LatitudeDD": 30.01, "LongitudeDD": -98.0, "BoreholeDepthFt": 900.0, "PluggingReportTrackingNumber": "P9"},
        {"WellReportTrackingNumber": "3", "ProposedUse": "Environmental Soil Boring", "LatitudeDD": 30.0, "LongitudeDD": -98.001, "BoreholeDepthFt": 20.0},
        {"WellReportTrackingNumber": "4", "ProposedUse": "Domestic", "LatitudeDD": 30.2, "LongitudeDD": -98.0, "BoreholeDepthFt": 500.0}]
    WD._detail = lambda tn, lat, lon, county: {"1": {"levels": [{"ft": 370.0, "date": "2008-01-01"}], "tests": [{"type": "Estimated", "form": "number", "gpm": 12.0}]}}.get(tn)
    ww = WD.water_wells("Comal", "x", 2.0)
    sm = ww["summary"]
    check("water: supply wells only, a soil boring counted apart", sm["supply_wells"] == 2 and sm["other_holes"] == {"Environmental Soil Boring": 1}, sm)
    check("water: a well beyond the radius is left out", all(w["report"] != "4" for w in ww["wells"]))
    check("water: on the tract, plugged, level and yield carried", [(w["report"], w["on_tract"], w["plugged"]) for w in ww["wells"]] == [("1", True, False), ("2", False, True)]
          and sm["median_level_ft"] == 370.0 and sm["median_yield_gpm"] == 12.0, (ww["wells"], sm))
    check("water: the basis says a blank is silence", "silence" in ww["basis"])
finally:
    WD._query, WD._detail, L.tract = _q, _d, _t
av = WD.availability({"water_system": "water system: inside X — a mapped area, not a will-serve letter", "drought": "drought (week of 2026-09-08): D1 over half the county",
                      "groundwater_planning": "modeled available groundwater: Trinity 43,088 acre-ft/yr — not an allocation"}, {"parcel.water_ccn": "SJWTX INC", "parcel.water_ccn_share": 1.0})
check("water availability: grouped in the buyer's order", [g["key"] for g in av["groups"]] == ["service", "groundwater", "now"], [g["key"] for g in av["groups"]])
check("water availability: a card heads with the claim and keeps the caveat whole", av["groups"][0]["items"][0]["head"] == "water system: inside X"
      and "not a will-serve letter" in av["groups"][0]["items"][0]["text"], av["groups"][0]["items"][0])
check("water availability: the provider comes from the parcel's CCN", av["provider"]["water_ccn"] == "SJWTX INC")

# ---- the reader, where tesseract is installed
if shutil.which("tesseract"):
    inst = {**next(r for r in I.sample_rows(RS.COUNTY, RS.APN) if r["id"] == "S08"), "class": "lease"}
    rd = I.read(inst, I.render_sample("S08"))
    f = {x["key"]: x["value"] for x in rd["fields"] if x["key"] != "refers_to"}
    check("OCR: lessor and lessee", f.get("lessor", "").startswith("EXAMPLE FAMILY PARTNERS") and f.get("lessee") == "SPECIMEN ENERGY LLC", f)
    check("OCR: date, term and royalty", f.get("dated") == "April 6, 2010" and f.get("term") == "3 years" and f.get("royalty") == "1/4", f)
    check("OCR: the land names the section", "Section 13, Block 41" in f.get("land", ""), f.get("land"))
    refs = [x["value"] for x in rd["fields"] if x["key"] == "refers_to"]
    check("OCR: references found, its own stamp left out", "Vol 2950 Pg 210" in refs and "Vol 3301 Pg 12" not in refs, refs)
    check("OCR: the margin note needs a human look", any("handwriting" in x["what"] for x in rd["needs_look"]), rd["needs_look"])
else:
    print("skip OCR checks: tesseract is not installed here")

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)

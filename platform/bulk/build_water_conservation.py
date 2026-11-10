#!/usr/bin/env python3
"""TWDB's water conservation reporting — what utilities reported using, what
they set as goals, which practices they implemented, and who is required to
report at all → data/water/water_conservation.json.

What. TWDB publishes the six workbooks behind its Conservation Information
Dashboard. Together they carry, keyed by public water system id:

  - TOTAL GPCD AS REPORTED, 2016-2024, from each entity's own Water
    Conservation Plan Annual Report. TWDB's definition: "total system input
    volume (water produced plus wholesale water imported minus wholesale
    water exported and adjusted by meter accuracy estimates) divided by the
    total permanent population of the system divided by 365."
  - THE ENTITY'S OWN FIVE- AND TEN-YEAR GPCD GOALS, with the year of the
    Water Conservation Plan that set them and the year each falls due.
  - PLANNING GPCD, 2016-2023, a DIFFERENT calculation on a DIFFERENT basis:
    "total net use (total intake minus total wholesales) by the permanent
    population of the municipal WUG divided by 365", from Water Use Survey
    records, with retail volumes sold to large industrial facilities
    excluded. Keyed by planning water user group, not by system.
  - THE REGIONAL PLANNING GROUPS' MUNICIPAL GPCD GOALS by decade to 2080
    from the 2026 regional water plans — a third party's goal for an entity,
    not the entity's own.
  - BEST MANAGEMENT PRACTICES REPORTED AS IMPLEMENTED, 2016-2023, with the
    year implemented and the year reported kept apart.
  - RECOMMENDED CONSERVATION WATER MANAGEMENT STRATEGIES and their projects
    from the 2026 regional water plans.
  - WHO MUST REPORT WHAT AND WHEN: Water Use Survey, Water Loss Audit, Water
    Conservation Plan and WCP Annual Report due dates per system, with the
    statute behind each, and "Not Required" recorded as the answer it is.

FOUR DIFFERENT QUANTITIES THAT MUST NOT BE COLLAPSED. Reported total GPCD is
what an entity said it used. A five- or ten-year goal is what that entity set
for itself in its own plan. A regional GPCD goal is what a planning group set
for that entity. Planning GPCD is TWDB's own calculation on a different
numerator and a different population. They are stored under four different
names and never averaged together.

NONE OF THEM IS A LIMIT. A GPCD goal is not a cap on production, not a permit
condition, not an entitlement, and not a statement that water is available. A
utility missing its goal is not in violation of anything here. And GPCD is
municipal per-capita use: it says nothing about what a new industrial or
commercial load could be served, because retail volumes to large industrial
facilities are excluded from planning GPCD outright and a single large user
moves total GPCD without changing what anyone else can get.

Sources (read 2026-09-17), all six from
https://www.twdb.texas.gov/waterplanning/data/dashboard/sources/ :
  Total-GPCD-and-Targets-2016-2024.xlsx            (updated January 2025)
  WUG-Planning-GPCD-2016-2023.xlsx                 (updated March 2026)
  WCP-AnnualReport-BMPs-Implemented-2016-2023.xlsx (updated April 2026)
  2026-RWP-Municipal-GPCD-Goals.xlsx
  2026RWP-Recommended-Municipal-Conservation-Projects.xlsx
  Water-Use-Loss-Conservation-Reporting-Requirements.xlsx  (updated March 2026)

Usage:
  python3 platform/bulk/build_water_conservation.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import urllib.request

VERSION = "water-conservation-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "water_conservation.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "twdb_conservation")
BASE = "https://www.twdb.texas.gov/waterplanning/data/dashboard/sources/"
UA = "Mozilla/5.0 (ACRE AI; water conservation reporting)"

BOOKS = {
    "total_gpcd": "Total-GPCD-and-Targets-2016-2024.xlsx",
    "planning_gpcd": "WUG-Planning-GPCD-2016-2023.xlsx",
    "bmps": "WCP-AnnualReport-BMPs-Implemented-2016-2023.xlsx",
    "regional_goals": "2026-RWP-Municipal-GPCD-Goals.xlsx",
    "projects": "2026RWP-Recommended-Municipal-Conservation-Projects.xlsx",
    "requirements": "Water-Use-Loss-Conservation-Reporting-Requirements.xlsx",
}

# TWDB's own words, kept verbatim so the difference between the quantities is
# the agency's statement and not a paraphrase of it.
DEFINITIONS = {
    "total_gpcd_reported": ("Self-reported total GPCD reported in an entity's water conservation plan annual report. "
                            "Total GPCD is calculated as the total system input volume (water produced plus wholesale "
                            "water imported minus wholesale water exported and adjusted by meter accuracy estimates) "
                            "divided by the total permanent population of the system divided by 365."),
    "planning_gpcd": ("Planning GPCD is calculated by dividing the total net use (total intake minus total wholesales) "
                      "by the permanent population of the municipal WUG divided by 365. Retail volumes sold to large "
                      "industrial facilities are not included in planning GPCD. Net use is obtained from Water Use "
                      "Survey records."),
    "entity_goal": ("Total GPCD Five Year Goal / Ten Year Goal set by utility in their Water Conservation Plan, due "
                    "five and ten years from the plan's submittal date."),
    "regional_goal": ("Municipal gallons per capita per day (GPCD) goals as determined by the regional water planning "
                      "groups in the 2026 regional water plans. GPCD goals for select municipal water users are not "
                      "presented if a goal was not clearly specified in a regional water plan."),
}

# The statute behind each report, in TWDB's own words from the requirements workbook.
REPORT_RULES = {
    "wcp": {"name": "Water Conservation Plan", "rule": "31 TAC §363.15",
            "who": "Entities with 3,300 connections or more, loans greater than $500,000 from the TWDB, or a TCEQ surface water right.",
            "when": "Due every 5 years on May 1."},
    "wcp_annual_report": {"name": "Water Conservation Plan Annual Report", "rule": "31 TAC §363.15(g)",
                          "who": "All entities with a Water Conservation Plan.", "when": "Annually on May 1."},
    "wla": {"name": "Water Loss Audit", "rule": "TWC 16.0121 / 31 TAC §358.6",
            "who": ("Utilities with more than 3,300 connections or a financial obligation to the TWDB are required to "
                    "annually submit a WLA. All other retail public water suppliers must submit a WLA every five years."),
            "when": "Annual audits are due annually on May 1. The next audit for the five year cycle is due on May 1, 2026."},
    "wus": {"name": "Water Use Survey", "rule": "TWC 16.012(m) / 31 TAC §358.5",
            "who": "Public water systems, manufacturers, mining facilities, and electric power generating plants.",
            "when": "Annually on March 1."},
}


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _null(v) -> str | None:
    """TWDB writes absent cells as the four characters NULL. That is a null,
    not the string NULL, and it is not a zero."""
    t = _s(v)
    return None if t.upper() in ("", "NULL", "N/A", "NA") else t


def _num(v):
    """A number, or None. A blank is not a zero and 'Unknown' is not a year."""
    t = _null(v)
    if t is None:
        return None
    try:
        f = float(t.replace(",", ""))
    except ValueError:
        return None
    return int(f) if f == int(f) else round(f, 3)


def _year(v) -> int | None:
    n = _num(v)
    return n if isinstance(n, int) and 1900 <= n <= 2100 else None


def _due(v) -> tuple[str | None, str | None]:
    """(ISO due date, the exact text TWDB wrote). 'Not Required' is an answer
    and is returned as text with no date, never as a missing value."""
    if isinstance(v, _dt.datetime):
        return v.date().isoformat(), v.date().isoformat()
    t = _null(v)
    if t is None:
        return None, None
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", t)
    if m:
        return f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}", t
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return t[:10], t
    return None, t


def _pws(v) -> str:
    """TWDB's system id, normalized to the TX-prefixed seven-digit form the
    other water stores key on. A value that is not one is returned empty
    rather than coerced into a shape it does not have."""
    t = _s(v).upper().replace(" ", "")
    if re.fullmatch(r"TX\d{7}", t):
        return t
    if re.fullmatch(r"\d{7}", t):
        return "TX" + t
    return ""


def download(raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    """{key: path}. A workbook already on disk is not re-fetched."""
    os.makedirs(raw_dir, exist_ok=True)
    got = {}
    for key, name in BOOKS.items():
        path = os.path.join(raw_dir, name)
        if not (os.path.exists(path) and os.path.getsize(path) > 10000) and do_download:
            req = urllib.request.Request(BASE + name, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as resp:
                body = resp.read()
            if len(body) < 10000 or body[:2] != b"PK":
                raise RuntimeError(f"{name}: {len(body)} bytes and not a workbook — refusing to parse it")
            with open(path + ".part", "wb") as fh:
                fh.write(body)
            os.replace(path + ".part", path)
        if os.path.exists(path):
            got[key] = path
    return got


def _rows(path: str, sheet: str, header_starts: str | None = None):
    """Header row + every row after it, as dicts keyed by the header text.

    header_starts names the text the header's first cell must hold. Two of
    these sheets open with a title line above the header, and taking the title
    as the header silently yields zero rows — which is how the regional goals
    came back empty the first time this was run."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb[sheet]
        it = ws.iter_rows(values_only=True)
        hdr = None
        for r in it:
            if not (r and any(_s(c) for c in r)):
                continue
            if header_starts is not None and _s(r[0]).lower() != header_starts.lower():
                continue
            hdr = [_s(c) for c in r]
            break
        if hdr is None:
            return
        for r in it:
            if r and any(c is not None and _s(c) for c in r):
                yield dict(zip(hdr, r))
    finally:
        wb.close()


COUNTY_FILE = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


def canonical_counties(path: str = COUNTY_FILE) -> dict:
    """{casefolded county name: the roster's spelling}. TWDB writes the county
    in two cases on the same sheet — 'Anderson' on one row and 'HARRIS' on the
    next — so a raw distinct count reads 318 counties in a state with 254. The
    roster's spelling is used and the published one kept beside it; a value
    the roster does not know is kept and reported, never dropped."""
    with open(path, encoding="utf-8") as fh:
        fc = json.load(fh)
    return {" ".join(f["properties"]["name"].split()).lower(): f["properties"]["name"] for f in fc["features"]}


def read_requirements(path: str) -> tuple[dict, dict, dict]:
    """{pws id: record}, the counts of what each report's requirement says, and
    what happened to the county spellings."""
    out, kinds = {}, {}
    canon = canonical_counties()
    spelling = {"resolved_by_case": 0, "exact": 0, "unmatched": {}}
    cols = (("wus", "WUS Due Date"), ("wla", "WLA Due Date"), ("wcp", "WCP Due Date"),
            ("wcp_annual_report", "WCP Annual Report Due Date"))
    for r in _rows(path, "Reporting_Requirements_2026"):
        pid = _pws(r.get("PWS ID"))
        if not pid:
            continue
        due = {}
        for key, col in cols:
            iso, txt = _due(r.get(col))
            due[key] = {"due": iso, "as_published": txt,
                        "required": bool(iso) if txt else None}
            k = (key, (txt or "").strip() if not iso else "a date")
            kinds[f"{key}: {k[1]}"] = kinds.get(f"{key}: {k[1]}", 0) + 1
        raw_county = _null(r.get("County"))
        county = None
        if raw_county:
            county = canon.get(raw_county.lower())
            if county is None:
                spelling["unmatched"][raw_county] = spelling["unmatched"].get(raw_county, 0) + 1
            elif county == raw_county:
                spelling["exact"] += 1
            else:
                spelling["resolved_by_case"] += 1
        out[pid] = {"pws_id": pid, "name": _null(r.get("PWS/Entity Name")), "county": county,
                    "county_as_published": raw_county, "region": _null(r.get("Region")),
                    "wug_name": _null(r.get("WUG Name")), "due": due}
    return out, dict(sorted(kinds.items(), key=lambda kv: -kv[1])), spelling


def read_total_gpcd(path: str) -> tuple[dict, dict]:
    """({pws id: [reported year rows]}, {pws id: [goal rows]}). The reported
    value and the goals the same plan set are kept in separate lists: one is
    what happened, the other is what was intended."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    years = [s for s in wb.sheetnames if re.fullmatch(r"\d{4}", s)]
    wb.close()
    reported: dict = {}
    for y in years:
        for r in _rows(path, y):
            pid = _pws(r.get("PWS Code"))
            if not pid:
                continue
            rec = reported.setdefault(pid, {"pws_id": pid, "pws_name": _null(r.get("PWS Name")),
                                            "wug_id": _null(r.get("WUG ID")), "wug_name": _null(r.get("WUG Name")),
                                            "region": _null(r.get("Region")),
                                            "utility_type": _null(r.get("Utility Type")), "years": []})
            rec["years"].append({
                "reporting_year": _year(r.get("WCP Annual Report Reporting Year")) or int(y),
                "total_gpcd_reported": _num(r.get("Total GPCD")),
                "wcp_year": _year(r.get("WCP Year")),
                "wcp_year_as_published": _null(r.get("WCP Year")),
                "five_year_goal_due": _year(r.get("Five Year Target Date")),
                "five_year_goal_gpcd": _num(r.get("Total GPCD Five Year Goal")),
                "ten_year_goal_due": _year(r.get("Ten Year Target Date")),
                "ten_year_goal_gpcd": _num(r.get("Total GPCD \nTen Year Goal") or r.get("Total GPCD Ten Year Goal")),
            })
    for v in reported.values():
        v["years"].sort(key=lambda x: x["reporting_year"])
    goals: dict = {}
    for r in _rows(path, "Current_5yr_and_10yr_targets"):
        pid = _pws(r.get("PWS Code"))
        if not pid:
            continue
        goals.setdefault(pid, []).append({
            "goal_year": _year(r.get("Target Year")), "goal_gpcd": _num(r.get("GPCD Target")),
            "goal_type": _null(r.get("GPCD Target Type")), "wcp_year": _year(r.get("WCP Year")),
            "set_by": "the utility, in its own Water Conservation Plan"})
    for v in goals.values():
        v.sort(key=lambda x: (x["goal_year"] or 0))
    return reported, goals


def read_planning_gpcd(path: str) -> dict:
    """{WUG id: [rows]}. Keyed by planning water user group — this series has
    no PWS id, and inventing one would join two different populations."""
    out: dict = {}
    for r in _rows(path, "Water Use Survey GPCD"):
        wid = _null(r.get("WUG ID"))
        if not wid:
            continue
        rec = out.setdefault(str(wid), {"wug_id": str(wid), "wug_name": _null(r.get("WUG Name")),
                                        "region": _null(r.get("Region")), "years": []})
        rec["years"].append({
            "year": _year(r.get("Year")), "planning_gpcd": _num(r.get("GPCD")),
            "population": _num(r.get("Population")), "utility_size": _null(r.get("Utility Size")),
            "data_source": _null(r.get("Data Source"))})
    for v in out.values():
        v["years"].sort(key=lambda x: (x["year"] or 0))
    return out


def read_bmps(path: str) -> tuple[dict, list, dict, dict]:
    """({pws id: record}, the category key TWDB publishes, the counts of the
    Implemented? values, and the row count per reporting year.

    That last one exists because the workbook's file name and its own Read_Me
    both say 2016-2023 and its data runs to 2024. The data's years are used and
    the disagreement is reported rather than either label being trusted."""
    out: dict = {}
    counts: dict = {}
    for r in _rows(path, "BMPs_Implemented"):
        pid = _pws(r.get("PWS ID"))
        if not pid:
            continue
        impl = _null(r.get("Implemented?"))
        counts[str(impl)] = counts.get(str(impl), 0) + 1
        rec = out.setdefault(pid, {"pws_id": pid, "pws_name": _null(r.get("PWS Name")),
                                   "wug_id": _null(r.get("WUG ID")), "wug_name": _null(r.get("WUG Name")),
                                   "region": _null(r.get("Region")), "reports": []})
        rec["reports"].append({
            "reporting_year": _year(r.get("Reporting Year")),
            "implementation_year": _year(r.get("Implementation Year")),
            "category": _null(r.get("RWPG_Category")), "category_name": _null(r.get("categoryname")),
            "bmp": _null(r.get("BMP Name")), "implemented": impl,
            "days_water_use_restrictions": _num(r.get("dayswateruserestrictions")),
            "drought_plan_implemented": _null(r.get("DCPImplemented")),
            "estimated_gallons_saved": _num(r.get("estimatedgallonssaved")),
            "estimated_gallons_reused": _num(r.get("estimatedgallonsreused"))})
    for v in out.values():
        v["reports"].sort(key=lambda x: ((x["reporting_year"] or 0), x["bmp"] or ""))
    key = [{"category": _null(r.get("RWPG_Category")), "category_name": _null(r.get("CategoryName")),
            "bmp": _null(r.get("BMP NAME"))} for r in _rows(path, "Category_Key")]
    by_year: dict = {}
    for v in out.values():
        for row in v["reports"]:
            if row["reporting_year"]:
                by_year[row["reporting_year"]] = by_year.get(row["reporting_year"], 0) + 1
    return out, key, dict(sorted(counts.items(), key=lambda kv: -kv[1])), dict(sorted(by_year.items()))


def read_regional_goals(path: str) -> list:
    """The planning groups' decade goals. No PWS id is published here, so
    these are held under the entity name TWDB prints and are NOT joined to a
    system: a name is not an identifier."""
    out = []
    for r in _rows(path, "Regional GPCD Goals", header_starts="Entity"):
        ent = _null(r.get("Entity"))
        if not ent:
            continue
        goals = {d: _num(r.get(d)) for d in ("2030", "2040", "2050", "2060", "2070", "2080")}
        if not any(v is not None for v in goals.values()):
            continue
        out.append({"entity_name": ent, "region": _null(r.get("Region")), "goal_gpcd_by_decade": goals,
                    "set_by": "the regional water planning group, in the 2026 regional water plan"})
    out.sort(key=lambda x: (x["region"] or "", x["entity_name"]))
    return out


def read_projects(path: str) -> list:
    """Recommended conservation strategies and their projects. A recommended
    strategy is a plan, not a built thing and not a funded one."""
    out = []
    for r in _rows(path, "WMS_WMSPFrom2026RWPs"):
        name = _null(r.get("WMS Project Name"))
        wug = _null(r.get("Benefiting Municipal WUG"))
        if not (name or wug):
            continue
        out.append({"entity_id": _null(r.get("EntityID")), "region": _null(r.get("Benefiting\nRegion") or r.get("Benefiting Region")),
                    "benefiting_wug": wug, "strategy_type": _null(r.get("Water Management Strategy (WMS) Type")),
                    "project_name": name, "components": _null(r.get("WMS Project Components")),
                    "status": "recommended in the 2026 regional water plan — not funded, not permitted, not built"})
    out.sort(key=lambda x: ((x["region"] or ""), (x["benefiting_wug"] or ""), (x["project_name"] or "")))
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    paths = download(raw_dir, do_download)
    missing = [k for k in BOOKS if k not in paths]
    if missing:
        raise RuntimeError(f"workbooks not on disk and not downloaded: {missing}")
    req, req_kinds, county_spelling = read_requirements(paths["requirements"])
    reported, goals = read_total_gpcd(paths["total_gpcd"])
    planning = read_planning_gpcd(paths["planning_gpcd"])
    bmps, bmp_key, bmp_counts, bmp_years = read_bmps(paths["bmps"])
    regional = read_regional_goals(paths["regional_goals"])
    projects = read_projects(paths["projects"])

    # Counties come from TWDB's own County field on the requirements sheet, and
    # only from there. Nothing is attached by name.
    by_county: dict = {}
    for r in req.values():
        if r["county"]:
            by_county[r["county"]] = by_county.get(r["county"], 0) + 1
    known = set(req)
    today = _dt.date.today().isoformat()
    years = sorted({row["reporting_year"] for v in reported.values() for row in v["years"] if row["reporting_year"]})
    pyears = sorted({row["year"] for v in planning.values() for row in v["years"] if row["year"]})
    meta = {
        "version": VERSION, "retrieved": today, "source_base": BASE,
        "source": "Texas Water Development Board — Conservation Information Dashboard for Water Supply Planning, its own source workbooks",
        "workbooks": {k: BASE + v for k, v in BOOKS.items()},
        "workbook_updated": {"total_gpcd": "January 2025", "planning_gpcd": "March 2026",
                             "bmps": "April 2026", "requirements": "March 2026"},
        "definitions": DEFINITIONS, "report_rules": REPORT_RULES,
        "systems_with_a_reporting_requirement": len(req),
        "systems_with_reported_gpcd": len(reported), "reported_years": [years[0], years[-1]] if years else [],
        "reported_rows": sum(len(v["years"]) for v in reported.values()),
        "systems_with_current_goals": len(goals), "goal_rows": sum(len(v) for v in goals.values()),
        "wugs_with_planning_gpcd": len(planning), "planning_years": [pyears[0], pyears[-1]] if pyears else [],
        "planning_rows": sum(len(v["years"]) for v in planning.values()),
        "systems_with_bmp_reports": len(bmps), "bmp_rows": sum(len(v["reports"]) for v in bmps.values()),
        "bmp_implemented_values": bmp_counts, "bmp_rows_by_reporting_year": bmp_years,
        "bmp_label_disagreement": ("the workbook is named WCP-AnnualReport-BMPs-Implemented-2016-2023.xlsx and its "
                                   "Read_Me says the 2016-2023 annual reports, but its rows run to "
                                   f"{max(bmp_years) if bmp_years else 'n/a'}. The years in the data are used; TWDB's "
                                   "two labels are recorded here rather than one of them being believed"),
        "regional_goal_entities": len(regional), "recommended_projects": len(projects),
        "counties_named": len(by_county), "counties_total": 254,
        "requirement_values": req_kinds, "county_spelling": county_spelling,
        "reported_systems_not_in_the_requirements_sheet": sorted(set(reported) - known)[:20],
        "reported_systems_not_in_the_requirements_sheet_count": len(set(reported) - known),
        "reported_systems_with_a_required_annual_report": sum(
            1 for p in reported if p in known and (req[p]["due"]["wcp_annual_report"]["required"] is True)),
        "reported_systems_without_a_current_annual_report_requirement": sum(
            1 for p in reported if p in known and (req[p]["due"]["wcp_annual_report"]["required"] is not True)),
        "limitations": [
            "Four different quantities are kept under four different names and are never averaged together: total GPCD "
            "AS REPORTED by the entity, the entity's own five- and ten-year GPCD goals, the regional planning group's "
            "decade GPCD goals, and TWDB's planning GPCD — which uses a different numerator (net use) and a different "
            "population (the planning water user group's) and excludes retail volumes sold to large industrial facilities.",
            "A GPCD goal is not a limit. It is not a cap on production, not a permit condition, not an entitlement, and "
            "not a statement that water is available. An entity above its goal is not in violation of anything recorded here.",
            "GPCD is municipal per-capita use and says nothing about what a new industrial or commercial load could be "
            "served: one large user moves the number without changing what anyone else can get.",
            "Total GPCD is SELF-REPORTED by the utility in its own annual report. It is what the entity said, not an "
            "audited figure.",
            "'Not Required' on a report is an answer TWDB published, recorded as such, and is not a missing due date.",
            "A recommended conservation strategy or project in a regional water plan is a recommendation: not funded, "
            "not permitted, not built, and carrying no date here beyond the plan cycle that recommended it.",
            "The regional goals workbook publishes no system id, so those goals are held under the entity NAME TWDB "
            "prints and are deliberately not joined to a public water system — a name is not an identifier. TWDB also "
            "states that a goal is omitted where a plan did not clearly specify one, so a missing goal is not a zero.",
            "Planning GPCD is keyed by planning water user group, not by system, because that is the population it was "
            "divided by. Joining it to a PWS id would divide one entity's use by another's people.",
            "The BMP workbook's name and Read_Me both say 2016-2023 and its data runs a year further. The reporting "
            "years present in the data are what this store carries, and the disagreement is stated in "
            "bmp_label_disagreement rather than resolved by preferring a label.",
            "The BMP workbook holds only practices reported AS IMPLEMENTED — every row's Implemented? value is 'Yes'. "
            "The absence of a practice from an entity's list therefore does NOT mean the entity reported not doing it; "
            "it means no implemented-row exists, which covers not reporting, not implementing, and a practice outside "
            "the reported categories alike.",
            "A system reporting total GPCD is not necessarily one currently required to file: of the systems with a "
            "reported figure that also appear on the requirements sheet, most have a WCP Annual Report due date and "
            "some do not, and a few reporting systems are not on that sheet at all. Both counts are in the metadata "
            "rather than reconciled away — a report filed under a plan that has since lapsed is still a report.",
            "Counties come from TWDB's own County field on the reporting-requirements sheet and from nowhere else. "
            "That field is written in two cases on the same sheet, so its raw distinct values number more than Texas "
            "has counties; each is resolved to the roster's spelling by case alone, the published spelling is kept "
            "beside it, and anything the roster does not know is reported in county_spelling rather than dropped.",
        ],
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "requirements": req, "total_gpcd_reported": reported, "current_goals": goals,
                   "planning_gpcd": planning, "bmps_implemented": bmps, "bmp_category_key": bmp_key,
                   "regional_goals": regional, "recommended_projects": projects}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['systems_with_a_reporting_requirement']:,} systems with a reporting requirement in "
          f"{m['counties_named']} of {m['counties_total']} counties; "
          f"{m['systems_with_reported_gpcd']:,} with reported total GPCD {m['reported_years']} "
          f"({m['reported_rows']:,} rows); {m['systems_with_current_goals']:,} with current goals; "
          f"{m['wugs_with_planning_gpcd']:,} WUGs with planning GPCD {m['planning_years']}; "
          f"{m['systems_with_bmp_reports']:,} with BMP reports ({m['bmp_rows']:,} rows); "
          f"{m['regional_goal_entities']:,} regional goal entities; {m['recommended_projects']:,} recommended projects "
          f"→ {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

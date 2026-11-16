"""A groundwater district's OWN tracking of its desired future condition —
Headwaters GCD's 'DFC and MAG Tracking Report' (one page, 2008 thru 2025),
linked from the District's Water Data page (hgcd.org/water-data, link text
'Download the DFC monitoring well tracking report here.') → data/water/dfc_district_tracking.json.

The table prints, year by year, FOUR DIFFERENT KINDS OF FIGURE and this store
keeps them apart:
  * ADOPTED / MODELLED TARGETS: the DFC figure the District applies to its
    Middle Trinity (-56.8 ft) and Lower Trinity (-58.2 ft) monitor wells,
    which the table attributes to 'Gam Task 10-005 Scenario 6' — the model
    scenario behind GMA 9's adopted Trinity condition (approximately 30 feet
    of average drawdown through 2060 from 2008 levels, throughout GMA 9).
    The District's two figures are its own, district-scale reading of that
    scenario; TWDB's summary sheet and the GMA 9 explanatory report's
    summary rows print the GMA-wide 30 feet, not these.
  * OBSERVED: the yearly average of the District's Middle Trinity and Lower
    Trinity DFC monitor wells ('drilled by HGCD') and each year's difference
    from the 2008 average ('drawdown compared to 2008'; negative = lower).
    The table labels no unit on the averages; the District's monitor-well
    history sheets (batch 16) print static levels in feet above sea level
    and the averages fall in that range, so they are stored AS PRINTED with
    that reading recorded beside them, not asserted as a fact of the table.
  * MODELLED AVAILABLE GROUNDWATER: the MAG the District applies each year
    (15,952 / 16,435 / 14,918 acre-feet across the span; the column's
    footnote names GAM Run 21-014, updated 12/8/2022, for the current figure
    and attributes the earlier ones to nothing).
  * THE DISTRICT'S OWN COMPARISON: 'Total Current Demand — Permitted plus
    Exempt' (its permitted volume plus TWDB's exempt-use estimate, from its
    Annual Groundwater Report) and 'Acre Feet left to Permit' (MAG minus
    that demand) — the District's interpretation of its position against
    the MAG, kept as its statement.

Checks recorded on the document: every row's drawdown equals its average
minus 2008's; every row's 'left to permit' equals its MAG minus its demand;
the 2025 demand equals the District's 2025 permitted volume plus TWDB's
exempt estimate as the production store carries them; the District's MAG is
set beside the sum of Kerr County's Trinity rows in TWDB's own 2021 MAG
summary (data/mag) and the difference is recorded, not explained away.

NORTH PLAINS GCD (eight Panhandle counties) — a second record, of a different
shape ('county_rows'): its Annual Management Plan Progress Reports print,
county by county, the average depth to water in its select monitor wells, the
average well decline for the labelled year and the year before, the current
and previous five- and ten-year average declines, the estimated average
saturated thickness (every other year) and the report year's reported
production beside the 2020 modeled available groundwater with the District's
own percentage. Read through npgcd_reports (2017, 2018, 2019, 2021, 2022 and
2023 print the tables in their text layers; 2014–2016, 2020 and 2024 print
them as pictures and are refused). Every figure is carried with the report
that printed it and under the label it printed: the District labels a
decline column by a year, and the same label is printed with different
figures in different reports (listed under checks), so the latest report's
row is what a parcel's line renders. The District says its monitor wells sit
mostly in areas of heavier use and tend to overstate a county-wide average,
and the store repeats it. The percentage against the MAG is checked against
both readings (a share of production, a share of the MAG) and the one the
printed figures agree with is recorded as a reading, never asserted.

WHAT IT IS NOT: a measurement at any well, a parcel's compliance with
anything, a permit, an entitlement or a statement of water under a parcel —
a district-wide (or county-wide) planning comparison the District itself
publishes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
import robotsrule  # noqa: E402

import refusalrecord  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "dfc_district_tracking.json")
UA = "AcreAI water-data builder (contact: data@acreai.example)"

HW = "Headwaters Groundwater Conservation District"
HW_PAGE = "https://www.hgcd.org/water-data"
HW_PDF = "https://www.hgcd.org/_files/ugd/dadc16_cce1db963bed4ecdbae76a7030941c74.pdf"
HW_LINK_TEXT = "Download the DFC monitoring well tracking report here."

ROW = re.compile(r"^\s*(20\d\d)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+\.\d+)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+\.\d+)\s+(20\d\d)\s+(\d+)\s+(-\d+)\s+(-?\d+)\s*$")


# BOTH RULES, FROM 2026-11-12. The host's robots.txt is asked first (robotsrule.py) and a document it does not allow is
# not requested; the fetch itself is the network rule's (netrule.py), a 403 or 407 never tried again. Until that day this
# builder asked no robots.txt and tried every failure, a refusal among them, again. A redirect is followed as urllib
# follows it, the rule asked of the address this builder names. From 2026-11-16 the record of refusals stands in front
# of the rule (refusalrecord.py): a host or a document that refused a district crawler is not asked, and one this
# builder is refused goes on record.
ROBOT_NAMES = (UA, "Python-urllib")
_RULE: "refusalrecord.Held | None" = None


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run under the network rule; status 0 where none came."""
    try:
        return 200, netrule.get(origin + "/robots.txt", "a robots.txt", headers={"User-Agent": UA}, timeout=60).decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        return (c.code if isinstance(c, urllib.error.HTTPError) else 0), ""


def _rule() -> "refusalrecord.Held":
    global _RULE
    if _RULE is None:
        _RULE = refusalrecord.Held(_robots_txt, ROBOT_NAMES, "build_dfc_district_tracking")
    return _RULE


def _get(url: str) -> tuple[bytes, dict]:
    """A local file as it is; else one document under both rules, with the server's Last-Modified. A failure, the
    rule's no among them, stops the build with the address."""
    if url.startswith("file://") or os.path.exists(url):
        p = url[7:] if url.startswith("file://") else url
        with open(p, "rb") as fh:
            return fh.read(), {}
    rb = _rule()
    if not rb.allows(url):
        raise SystemExit(f"{url[:120]}: not fetched: {rb.why_not(url)}")
    time.sleep(rb.wait(url, 0.0))
    with tempfile.TemporaryDirectory() as td:
        dest = os.path.join(td, "body")
        try:
            got = netrule.download(url, dest, url[:120], headers={"User-Agent": UA}, timeout=120)
        except Exception as e:  # noqa: BLE001
            c = e.__cause__
            rb.answered(url, c.code if isinstance(c, urllib.error.HTTPError) else None)   # a refusal goes on record
            raise SystemExit(f"{url[:120]}: {e}")
        with open(dest, "rb") as fh:
            body = fh.read()
    return body, {k.lower(): v for k, v in got.items() if isinstance(v, str)}


def pdf_text(blob: bytes) -> str:
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "doc.pdf")
        with open(p, "wb") as fh:
            fh.write(blob)
        return subprocess.run(["pdftotext", "-layout", p, "-"], check=True, capture_output=True, text=True, errors="replace").stdout


def pdf_pages(blob: bytes) -> int | None:
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "doc.pdf")
        with open(p, "wb") as fh:
            fh.write(blob)
        try:
            out = subprocess.run(["pdfinfo", p], check=True, capture_output=True, text=True, errors="replace").stdout
        except Exception:  # noqa: BLE001
            return None
    m = re.search(r"Pages:\s+(\d+)", out)
    return int(m.group(1)) if m else None


def parse_rows(text: str) -> list[dict]:
    """The year rows of the tracking table, each column as printed (the demand keeps its printed minus sign in `as_printed`)."""
    rows = []
    for line in text.splitlines():
        m = ROW.match(line)
        if not m:
            continue
        y1, mt_avg, mt_dd, mt_dfc, lt_avg, lt_dd, lt_dfc, y2, mag, demand, left = m.groups()
        rows.append({"year": int(y1), "year_in_mag_block": int(y2),
                     "mt_average_as_printed": int(mt_avg), "mt_drawdown_from_2008_ft": int(mt_dd), "mt_dfc_ft": float(mt_dfc),
                     "lt_average_as_printed": int(lt_avg), "lt_drawdown_from_2008_ft": int(lt_dd), "lt_dfc_ft": float(lt_dfc),
                     "mag_af": int(mag), "demand_permitted_plus_exempt_af": -int(demand), "demand_as_printed": demand, "left_to_permit_af": int(left)})
    return rows


def parse_notes(text: str) -> dict:
    notes = {}
    m = re.search(r"\*\s*(GAM Run [0-9-]+ MAG - Updated [0-9/]+)", text)
    notes["mag_footnote"] = m.group(1) if m else None
    m = re.search(r"(Lower Trinity Levels are influenced by[^\n]*\.)", text)
    notes["lower_trinity_note"] = m.group(1).strip() if m else None
    m = re.search(r"\*\*\s*(Totals Provided from[^\n]*)", text)
    notes["demand_footnote"] = m.group(1).strip() if m else None
    m = re.search(r"(The District will evaluate annually[^\n]*\n[^\n]*)", text)
    notes["district_statement"] = re.sub(r"\s+", " ", m.group(1)).strip() if m else None
    m = re.search(r"(HGCD DESIRED FUTURE CONDITIONS TRACKING REPORT \d{4} THRU \d{4})", text)
    notes["title_as_printed"] = m.group(1).strip() if m else None
    notes["monitor_wells_caption"] = "Middle and Lower Trinity Monitor Wells Drilled by HGCD" if "Monitor Wells Drilled by HGCD" in text else None
    notes["target_basis_as_printed"] = "Gam Task 10-005 Scenario 6 DFC for MT / DFC for LT" if "10-005" in text else None
    return notes


def _load_json(rel: str) -> dict:
    p = os.path.join(ROOT, rel)
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as fh:
        return json.load(fh) or {}


def cross_checks(rows: list[dict]) -> dict:
    """The table against itself and against the stores already held (each a recorded difference, never a correction)."""
    checks: dict[str, object] = {}
    base = next((r for r in rows if r["year"] == 2008), None)
    if base:
        checks["mt_drawdown_minus_average_difference"] = [r["year"] for r in rows if r["mt_drawdown_from_2008_ft"] != r["mt_average_as_printed"] - base["mt_average_as_printed"]]
        checks["lt_drawdown_minus_average_difference"] = [r["year"] for r in rows if r["lt_drawdown_from_2008_ft"] != r["lt_average_as_printed"] - base["lt_average_as_printed"]]
    checks["left_to_permit_is_not_mag_minus_demand"] = [r["year"] for r in rows if r["left_to_permit_af"] != r["mag_af"] - r["demand_permitted_plus_exempt_af"]]
    checks["year_columns_disagree"] = [r["year"] for r in rows if r["year"] != r["year_in_mag_block"]]
    checks["dfc_figures_vary_across_years"] = sorted({(r["mt_dfc_ft"], r["lt_dfc_ft"]) for r in rows}) if len({(r["mt_dfc_ft"], r["lt_dfc_ft"]) for r in rows}) > 1 else []
    # the District's own production store: 2025 permitted + TWDB's exempt estimate = the table's 2025 demand
    prod = _load_json("data/water/district_production.json")
    obs = [o for o in prod.get("observations") or [] if o.get("district") == HW]
    perm = {o["year"]: o["value_af"] for o in obs if o.get("scope") == "district" and o.get("category") == "TOTAL" and o.get("measure") == "permitted_af"}
    exempt = {o["year"]: o["value_af"] for o in obs if o.get("scope") == "district" and o.get("category") == "TOTAL" and o.get("measure") == "estimated_exempt_use_af"}
    demand = {r["year"]: r["demand_permitted_plus_exempt_af"] for r in rows}
    checks["demand_vs_production_store"] = {str(y): {"table_demand_af": demand[y], "permitted_af": perm.get(y), "exempt_estimate_af": exempt.get(y),
                                                     "difference_af": (demand[y] - perm[y] - exempt[y]) if y in perm and y in exempt else None}
                                            for y in sorted(demand) if y in perm and y in exempt}
    checks["years_where_the_production_store_holds_only_the_permitted_volume"] = [y for y in sorted(demand) if y in perm and y not in exempt]
    # DERIVED, not printed: the District says its demand is its permitted volume plus TWDB's exempt estimate, so demand minus the
    # chart's permitted volume is the exempt estimate the District applied that year — recorded as a derivation, never as a figure of the table
    checks["demand_minus_chart_permitted_af_derived"] = {str(y): int(round(demand[y] - perm[y])) for y in sorted(demand) if y in perm}
    # TWDB's own 2021 MAG summary for Kerr County (data/mag): the sum of the county's Trinity rows per decade
    mag_csv = os.path.join(ROOT, "data", "mag", "mag_2021.csv")
    twdb = {}
    if os.path.exists(mag_csv):
        import csv
        with open(mag_csv, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("county") == "Kerr" and r.get("gma") == "9":
                    for dec in ("y2030", "y2040", "y2050", "y2060"):
                        if r.get(dec):
                            twdb[dec[1:]] = twdb.get(dec[1:], 0) + int(r[dec])
                    twdb.setdefault("gam_runs", set()).add(r.get("gam_run"))
                    twdb.setdefault("basins", []).append(r.get("basin"))
    if twdb:
        twdb["gam_runs"] = sorted(twdb["gam_runs"])
        latest = rows[-1]["mag_af"] if rows else None
        checks["district_mag_vs_twdb_kerr_county_trinity_rows"] = {"table_latest_mag_af": latest, "twdb_2021_summary_kerr_trinity_sum_by_decade_af": {k: v for k, v in twdb.items() if k.startswith("20")},
                                                                    "twdb_gam_runs": twdb["gam_runs"], "twdb_basins": twdb["basins"],
                                                                    "difference_2030_af": (latest - twdb["2030"]) if latest is not None and "2030" in twdb else None,
                                                                    "reading": "the District's figure is its own, from the table's footnoted 'GAM Run 21-014 MAG - Updated 12/8/2022'; TWDB's summary read here is the 2021 posting, and the county's rows are the county's, not the District's (99.9% of the District lies in Kerr County by its own boundary) — the two are recorded side by side, not reconciled"}
    return checks


def linkage() -> dict:
    """The records already held that this table sits beside, by evidenced identifiers."""
    d = _load_json("data/water/dfc_2021.json")
    trin = next((r for r in d.get("records", []) if r.get("gma") == 9 and r.get("table") == "relevant" and r.get("aquifer") == "Trinity"), None)
    gc = (_load_json("data/water/gcd_counties.json").get("districts") or {}).get("HEADWATERS GCD") or {}
    return {"gma": 9, "district": HW, "district_key_in_gcd_counties": "HEADWATERS GCD", "counties": gc.get("counties") or ["Kerr"],
            "district_share_in_kerr": (gc.get("overlap") or [{}])[0].get("share_of_district"),
            "dfc_2021_record": {"aquifer": trin.get("aquifer"), "statement": trin.get("statement"), "adopted": trin.get("adopted"), "file": trin.get("file"),
                                "parsed": trin.get("parsed")} if trin else None,
            "dfc_area_wide_key": "gma_9_trinity",
            "mag_store": "data/mag/mag_2021.csv (GMA 9, Kerr County, Trinity, GAM Run 21-014, four river-basin rows)",
            "production_store": "data/water/district_production.json (Headwaters Groundwater Conservation District: permitted_af by year, estimated_exempt_use_af 2025)",
            "levels_store": "data/water/district_water_levels.json.gz (source hgcd_monitor_wells: the Edwards and Middle Trinity history sheets and the monthly table; the DFC monitor-well averages here are the District's own yearly averages, not recomputed from those sheets)"}


# ---------------------------------------------------------------- North Plains GCD: county rows from its Annual Management Plan Progress Reports
NP = "North Plains Groundwater Conservation District"
NP_COUNTIES = ["Dallam", "Hansford", "Hartley", "Hutchinson", "Lipscomb", "Moore", "Ochiltree", "Sherman"]
NP_ROW_WORD = {"Total": "District-wide", "West": "West Management Area", "East": "East Management Area"}
PCT_TOLERANCE = 0.06


def _np_checks(rows: list[dict]) -> dict:
    """The tables against themselves and against the stores already held — each a recorded difference, never a correction."""
    conv: dict = {"by_report": {}, "neither": []}
    for r in rows:
        if r.get("mag_af") and r.get("production_af") and r.get("pct_difference_as_printed") is not None:
            p, m, printed = r["production_af"], r["mag_af"], r["pct_difference_as_printed"]
            of_prod, of_mag = (p - m) / p * 100.0, (p - m) / m * 100.0
            by = conv["by_report"].setdefault(str(r["report_year"]), {"as_share_of_production": 0, "as_share_of_mag": 0, "neither": 0})
            if abs(printed - of_prod) <= PCT_TOLERANCE:
                by["as_share_of_production"] += 1
            elif abs(printed - of_mag) <= PCT_TOLERANCE:
                by["as_share_of_mag"] += 1
            else:
                by["neither"] += 1
                conv["neither"].append({"report_year": r["report_year"], "row": r["row"], "printed": printed, "as_share_of_production": round(of_prod, 2), "as_share_of_mag": round(of_mag, 2)})
    words = []
    for y, by in sorted(conv["by_report"].items()):
        best = max(by, key=lambda k: by[k])
        words.append(f"the {y} report {'as a share of the MAG' if best == 'as_share_of_mag' else 'as a share of production' if best == 'as_share_of_production' else 'matching neither reading'} on {by[best]} of {sum(by.values())} rows")
    conv["reading"] = "the District's printed percentage is the difference between production and the MAG, but its convention changes from report to report: " + "; ".join(words) + " — carried as printed, never recomputed"
    conv["by_report"] = {y: {**by, "convention": max(by, key=lambda k: by[k])} for y, by in conv["by_report"].items()}
    depth = {"agree": 0, "disagree": []}
    for r in rows:
        if r.get("depth_to_water_table_ft") is not None and r.get("avg_depth_to_water_ft") is not None:
            if r["depth_to_water_table_ft"] == r["avg_depth_to_water_ft"]:
                depth["agree"] += 1
            else:
                depth["disagree"].append({"report_year": r["report_year"], "row": r["row"], "depth_table_ft": r["depth_to_water_table_ft"], "declines_table_ft": r["avg_depth_to_water_ft"]})
    prints: dict[tuple, list] = {}
    for r in rows:
        for lab, val in ((r.get("decline_year_as_labelled"), r.get("avg_well_decline_ft")), (r.get("previous_year_as_labelled"), r.get("previous_year_avg_well_decline_ft"))):
            if lab and val is not None:
                prints.setdefault((r["row"], lab), []).append({"report_year": r["report_year"], "value_ft": val})
    agree, differ = 0, []
    for (row, lab), ps in sorted(prints.items()):
        vals = {p["value_ft"] for p in ps}
        if len(ps) >= 2 and len(vals) == 1:
            agree += 1
        elif len(vals) > 1:
            differ.append({"row": row, "label": lab, "prints": ps})
    mag_cmp = {}
    mag_csv = os.path.join(ROOT, "data", "mag", "mag_2021.csv")
    if os.path.exists(mag_csv):
        import csv  # noqa: PLC0415
        twdb: dict[str, float] = {}
        runs: set[str] = set()
        with open(mag_csv, encoding="utf-8", newline="") as fh:
            for rec in csv.DictReader(fh):
                if rec.get("gma") == "1" and rec.get("county") in NP_COUNTIES and rec.get("y2020"):
                    twdb[rec["county"]] = twdb.get(rec["county"], 0.0) + float(rec["y2020"])
                    runs.add(rec.get("gam_run") or "")
        latest = {r["row"]: r for r in rows if r.get("mag_af") and r["row"] in NP_COUNTIES}
        mag_cmp = {"district_mag_label": next((r["mag_label"] for r in rows if r.get("mag_label")), None), "district_mag_basis_as_printed": "GAM Run 16-029 MAG (the 2018 and 2022 reports' wording)",
                   "twdb_2021_summary_gam_runs": sorted(runs), "by_county": {c: {"district_2020_mag_af": latest[c]["mag_af"], "twdb_2021_summary_2020_af_all_aquifers_in_the_county": twdb.get(c),
                                                                                "difference_af": (latest[c]["mag_af"] - twdb[c]) if c in twdb else None} for c in NP_COUNTIES if c in latest},
                   "reading": "the District's figure is the MAG it applies, from the run it names; TWDB's 2021 summary sums every aquifer's row for the whole county, and the District covers only part of Hartley, Hutchinson and Moore — recorded side by side, not reconciled"}
    return {"pct_difference_convention": conv, "depth_table_vs_declines_column": depth, "labelled_declines_reprinted": {"agree": agree, "printed_differently": differ},
            "district_mag_vs_twdb_2021_summary": mag_cmp}


def north_plains_record() -> dict:
    """The District's county rows, one per (report, county / management area / District-wide), each table's figures under
    the report that printed them."""
    import npgcd_reports  # noqa: PLC0415
    reps = npgcd_reports.read_all()
    rows, docs = [], []
    for rep in reps:
        t, yr = rep["tables"], rep["report_year"]
        docs.append({"report_year": yr, "url": rep["url"], "linked_from": rep["linked_from"], "linked_as": rep["linked_as"], "sha256": rep["sha256"], "bytes": rep["bytes"], "pages": rep["pages"],
                     "tables_read": [k for k, v in t.items() if v], "refused": rep["notes"], "read_with": rep["read_with"], "retrieved": dt.date.today().isoformat()})
        keys: set[str] = set()
        for k in ("declines", "depth", "thickness", "mag"):
            if t[k]:
                keys |= set((t[k].get("rows") or t[k].get("values") or {}).keys())
        for key in sorted(keys, key=lambda k: (k not in NP_COUNTIES, NP_COUNTIES.index(k) if k in NP_COUNTIES else k)):
            r: dict = {"report_year": yr, "county": key if key in NP_COUNTIES else None, "row": key if key in NP_COUNTIES else NP_ROW_WORD.get(key, key)}
            d = (t["declines"] or {}).get("rows", {}).get(key)
            if d:
                labs = list(t["declines"].get("column_years_as_labelled") or []) + [None, None]
                r.update({"declines_table": t["declines"]["title"], "declines_page": t["declines"]["page"], "avg_depth_to_water_ft": d["avg_depth_to_water_ft"],
                          "decline_year_as_labelled": labs[0], "avg_well_decline_ft": d["decline_ft"], "previous_year_as_labelled": labs[1], "previous_year_avg_well_decline_ft": d["previous_year_decline_ft"],
                          "current_5yr_avg_decline_ft": d["current_5yr_avg_decline_ft"], "previous_5yr_avg_decline_ft": d["previous_5yr_avg_decline_ft"], "previous_window_as_printed": t["declines"]["previous_window"],
                          "current_10yr_avg_decline_ft": d["current_10yr_avg_decline_ft"], "previous_10yr_avg_decline_ft": d["previous_10yr_avg_decline_ft"]})
            dep = (t["depth"] or {}).get("values", {}).get(key)
            if dep is not None:
                r.update({"depth_to_water_table_ft": dep, "depth_table": t["depth"]["title"], "depth_page": t["depth"]["page"]})
            th = (t["thickness"] or {}).get("values", {}).get(key)
            if th is not None:
                r.update({"saturated_thickness_ft": th, "saturated_thickness_table": t["thickness"]["title"], "saturated_thickness_page": t["thickness"]["page"]})
            m = (t["mag"] or {}).get("rows", {}).get(key)
            if m:
                r.update({"mag_table": t["mag"]["title"], "mag_page": t["mag"]["page"], "mag_label": t["mag"]["mag_label"], "mag_af": m["mag_af"], "production_year": t["mag"]["production_year"],
                          "production_af": m["production_af"], "pct_difference_as_printed": m["pct_difference_as_printed"], "average_window": t["mag"]["average_window"],
                          "average_production_af": m["average_production_af"], "average_pct_difference_as_printed": m["average_pct_difference_as_printed"]})
            rows.append(r)
    checks = _np_checks(rows)
    d21 = _load_json("data/water/dfc_2021.json")
    targets = []
    for rec in d21.get("records", []):
        if rec.get("gma") == 1 and rec.get("table") == "relevant" and any(c in (rec.get("statement") or "") for c in NP_COUNTIES):
            targets.append({"aquifer": rec.get("aquifer"), "statement": rec.get("statement"), "adopted": rec.get("adopted"), "file": rec.get("file"), "parsed": rec.get("parsed"),
                            "counties_named": [c for c in NP_COUNTIES if c in (rec.get("statement") or "")],
                            "kind": "GMA 1's adopted condition (TWDB's summary), quoted for the counties it names — not the District's own tracking figure"})
    gc = (_load_json("data/water/gcd_counties.json").get("districts") or {}).get("NORTH PLAINS GCD") or {}
    years_read = sorted({r["report_year"] for r in rows})
    return {"district": NP, "gma": 1, "counties": NP_COUNTIES, "kind": "county_rows", "documents": docs, "years": [years_read[0], years_read[-1]] if years_read else None,
            "reports_read": years_read, "rows": len(rows), "county_rows": rows, "targets": targets, "checks": checks,
            "notes": {"measurement": "water levels are measured in District monitor wells each winter, January to mid-March, before the production season; the declines table gives the average depth to water and average well decline in 'select District water level monitor wells'",
                      "district_caveat_as_printed": "Because monitor wells sit mostly in areas of heavier use, they tend to overstate a true county-wide average; the numbers here should be read as the leading edge of change, not the typical field (the District's 2025-2026 Hydrology Report)",
                      "labels": "the decline columns are carried under the year the District prints on them; the same label is printed with different figures in different reports (checks.labelled_declines_reprinted), so every figure is kept with its report and the latest report is rendered",
                      "thickness": "the District recalculates saturated thickness every other year from monitor-well data; a report without the table is a year without a recalculation",
                      "mag": "the 2020 MAG is the figure the District applies (GAM Run 16-029 by its own titles); the percentage is the District's own, and its convention changes from report to report (checks.pct_difference_convention: a share of the MAG in the 2019 and 2021 reports, a share of production in the 2022 and 2023 reports, two 2023 rows matching neither) — carried as printed, never recomputed",
                      "production": "the same county production figures are in district_production.json under scope 'county', where a year printed in two reports is compared"},
            "linkage": {"gma": 1, "district": NP, "district_key_in_gcd_counties": "NORTH PLAINS GCD", "counties": gc.get("counties") or NP_COUNTIES,
                        "district_share_by_county": {o.get("county"): o.get("share_of_district") for o in (gc.get("overlap") or [])},
                        "dfc_2021_records": [t["statement"] for t in targets], "mag_store": "data/mag/mag_2021.csv (GMA 1 rows for the eight counties, summed for 2020 in checks)",
                        "production_store": "data/water/district_production.json (North Plains Groundwater Conservation District: reported_production_af by county 2013–2023)",
                        "units_store": "data/water/district_production_units.json and district_drilling_permits.json (the District's GPUs and permits, batch 11)"}}


# ---------------------------------------------------------------- Clearwater UWCD: its Trinity (and Edwards) Aquifer Status Reports, layer by layer, FY2015–FY2025
CW = "Clearwater Underground Water Conservation District"
CW_LAYER_STORE = {"Glen Rose": "Glen Rose (Upper Trinity)", "Hensell": "Hensell (Middle Trinity)", "Hosston": "Hosston (Lower Trinity)"}
CW_GMA8_LAYER = {"Glen Rose": "Glen Rose", "Hensell": "Hensell", "Hosston": "Hosston", "Paluxy": "Paluxy"}


def _cw_cross_checks(reports: list[dict]) -> dict:
    """The status report's per-layer permitted total (HEUP + OP) and its production against the production store's own
    rows for the same layer and year (both from the District's reports, read in different batches; the status report's
    production is the calendar year's Jan–Dec, the store's the same calendar year as the FY report prints it)."""
    prod = _load_json("data/water/district_production.json")
    obs = [o for o in prod.get("observations") or [] if o.get("district") == CW and o.get("scope") == "aquifer"]
    by = {(o["year"], o["category"], o["measure"]): o["value_af"] for o in obs}
    out = {"permitted": [], "production": [], "reading": "the status report's 'Total Permitted' (HEUP + OP) per layer against the production store's permitted_af for the "
                                                         "same layer and year, and its year-to-date production against reported_production_af — the same District's figures "
                                                         "from two documents; a difference is recorded, not resolved"}
    for r in reports:
        st = r
        yr = r["fiscal_year"]
        for lay, srow in (st.get("layers") or {}).items():
            cat = CW_LAYER_STORE.get(lay)
            if not cat:
                continue
            pv = by.get((yr, cat, "permitted_af"))
            if pv is not None and srow.get("total_permitted") is not None:
                out["permitted"].append({"fiscal_year": yr, "layer": lay, "status_report_af": srow["total_permitted"], "production_store_af": pv, "difference_af": round(srow["total_permitted"] - pv, 2)})
            # the January 2016 edition prints the prior calendar year's actual production; the later editions the report year's
            py = yr - 1 if st.get("edition") == "2016" else yr
            rv = by.get((py, cat, "reported_production_af"))
            sp = srow.get("production_ytd") if srow.get("production_ytd") is not None else (srow.get("production_prev_year") if st.get("edition") in ("2016", "2026") else None)
            if rv is not None and sp is not None:
                out["production"].append({"fiscal_year": yr, "production_year": py, "layer": lay, "status_report_af": sp, "production_store_af": rv, "difference_af": round(sp - rv, 2)})
    out["permitted_agree"] = sum(1 for x in out["permitted"] if abs(x["difference_af"]) <= 0.05)
    out["production_agree"] = sum(1 for x in out["production"] if abs(x["difference_af"]) <= 0.05)
    return out


def clearwater_record() -> dict:
    import cuwcd_status  # noqa: PLC0415
    docs = cuwcd_status.read_all()
    read = [d for d in docs if not d.get("refused")]
    refused = [d for d in docs if d.get("refused")]
    reports = []
    for d in read:
        st = d["status"]
        reports.append({"fiscal_year": d["fiscal_year"], "label": d["label"], "doc_id": d["doc_id"], "url": d["url"], "sha256": d["sha256"], "pages": d["pages"], "page": d["page"],
                        "edition": st["edition"], "title_as_printed": st["title_as_printed"], "status_as_of": st["status_as_of"], "status_date_as_printed": st["status_date_as_printed"],
                        "dfc_horizon_years_as_printed": st["dfc_horizon_years_as_printed"], "layers": st["layers"], "totals": st["totals"], "header_production_af": st["header_ytd_production_af"],
                        "header_share_pct": st["header_share_pct"], "checks": st["checks"], "notes": st["notes"], "edwards": d.get("edwards")})
    d21 = _load_json("data/water/dfc_2021.json").get("records", [])
    targets = []
    for rec in d21:
        if rec.get("gma") == 8 and rec.get("table") == "relevant" and rec.get("aquifer") in CW_GMA8_LAYER.values():
            targets.append({"aquifer": rec["aquifer"], "statement": rec.get("statement"), "adopted": rec.get("adopted"), "file": rec.get("file"), "parsed": rec.get("parsed"),
                            "kind": "GMA 8's adopted condition for the layer (TWDB's summary, area-wide: the average drawdown over the whole management area) — not the District's own per-layer figure"})
        if rec.get("gma") == 8 and rec.get("table") == "relevant" and "Edwards" in str(rec.get("aquifer")) and "Bell" in (rec.get("counties") or []):
            targets.append({"aquifer": rec["aquifer"], "statement": rec.get("statement"), "adopted": rec.get("adopted"), "file": rec.get("file"), "parsed": rec.get("parsed"), "counties_named": rec.get("counties"),
                            "kind": "GMA 8's adopted condition for the Edwards (BFZ) in Bell County (TWDB's summary): the spring-flow condition the District's own Edwards block tracks"})
    # the District's own per-layer DFC figures, by the edition that printed them
    figs = {}
    for r in reports:
        for lay, row in r["layers"].items():
            if row.get("adopted_dfc_ft_per_yr") is None:
                continue
            key = (lay, row["adopted_dfc_ft_per_yr"], row.get("adopted_dfc_total_ft"), row.get("adopted_dfc_over_years"))
            figs.setdefault(key, []).append(r["fiscal_year"])
    district_figures = [{"layer": k[0], "ft_per_yr_as_printed": k[1], "total_ft_as_printed": k[2], "over_years_as_printed": k[3], "fiscal_years": v} for k, v in sorted(figs.items(), key=lambda kv: (kv[1][0], kv[0][0]))]
    checks = {"layers_vs_printed_totals": {str(r["fiscal_year"]): r["checks"] for r in reports},
              "columns_where_the_layers_and_the_printed_total_differ": [{"fiscal_year": r["fiscal_year"], **x} for r in reports for x in r["checks"].get("differ", [])],
              "district_figures_vs_gma8_area_wide": [{"layer": f["layer"], "district_total_ft_as_printed": f["total_ft_as_printed"], "district_over_years": f["over_years_as_printed"], "fiscal_years": f["fiscal_years"],
                                                       "gma8_area_wide_statement": next((t["statement"] for t in targets if t["aquifer"] == CW_GMA8_LAYER.get(f["layer"])), None)} for f in district_figures],
              "production_store": _cw_cross_checks(reports),
              "reading": "the District's own per-layer DFC figures (feet a year and feet over its horizon, in Bell County) are printed by it and change between editions; GMA 8's adopted "
                         "conditions are one average drawdown per layer over the whole management area (no county figure) — the two are set side by side, never equated; the layers' sums "
                         "are checked against the District's own Total row and every difference is the District's printed arithmetic, recorded as such"}
    gc = (_load_json("data/water/gcd_counties.json").get("districts") or {}).get("CLEARWATER UWCD") or {}
    return {"district": CW, "gma": 8, "counties": ["Bell"], "kind": "layer_years", "documents": [{k: d.get(k) for k in ("label", "doc_id", "url", "sha256", "pages", "page", "fiscal_year")} | ({"refused": d["refused"]} if d.get("refused") else {"tables_read": ["trinity status"] + (["edwards status"] if d.get("edwards") else [])}) for d in docs if d.get("fiscal_year", 0) >= 2013],
            "years": [reports[0]["fiscal_year"], reports[-1]["fiscal_year"]] if reports else None, "reports_read": [r["fiscal_year"] for r in reports], "rows": sum(len(r["layers"]) for r in reports),
            "reports": reports, "district_dfc_figures_by_edition": district_figures, "targets": targets, "checks": checks,
            "notes": {"what_the_table_is": "the District's own one-page status of the Trinity Aquifer by layer (Glen Rose / Upper, Hensell / Middle, Hosston / Lower; Paluxy where printed): the DFC it applies "
                                          "as feet a year and feet over its horizon, its own estimate of the current trend (2016: feet a year over 2000–15; 2026: the current median trend as of a date), the MAG, "
                                          "its HEUP and OP permit totals, the year's production, what it counts as available for permitting, pending applications and the exempt-well reserve where printed",
                      "editions": "four layouts across FY2015–FY2025 (January 2016; January 2019 with current and proposed MAG columns; January 2020 to December 2024; January 2026 with exempt reservation, "
                                  "exempt use, available exempt use and a median trend); every value assigned to its column by its position under the header's words, the layers summed against the Total row",
                      "signs": "the 2016 edition prints the DFC and trend without a sign; the later editions print them negative (drawdown); carried as printed",
                      "not_read": "the '***Pending applications' lines (applicant names and permit numbers) and the FY2013, FY2014, FY2016 and FY2017 reports, which name the appendix but print no table in their text layers",
                      "edwards": "the January 2026 edition adds an Edwards (BFZ) block under the District's spring-flow condition (Salado Springs): the adopted minimum and the current 5-day average as of a date, "
                                 "the MAG (GAM Run 21-013 by the block's own text) and the exempt and permit figures — kept as its own record",
                      "production": "the same District's per-layer permitted and produced figures are in district_production.json from its FY reports' own tables; the status report's are checked against them"},
            "linkage": {"gma": 8, "district": CW, "district_key_in_gcd_counties": "CLEARWATER UWCD", "counties": gc.get("counties") or ["Bell"],
                        "district_share_by_county": {o.get("county"): o.get("share_of_district") for o in (gc.get("overlap") or [])},
                        "dfc_2021_records": [t["statement"] for t in targets], "production_store": "data/water/district_production.json (Clearwater Underground Water Conservation District: permitted_af and reported_production_af by Trinity layer 2013–2025)",
                        "levels_store": "data/water/district_water_levels.json (source cuwcd_appendix_o: the District's monitor wells by Trinity layer, batches 34–35)"}}


# ---------------------------------------------------------------- Wintergarden GCD: its Carrizo-Wilcox drawdown tables against the 49-foot DFC
WG = "Wintergarden Groundwater Conservation District"
WG_COUNTIES = ["Dimmit", "La Salle", "Zavala"]


def wintergarden_record() -> dict:
    import wgcd_tables  # noqa: PLC0415
    docs = wgcd_tables.read_all()
    read = [d for d in docs if not d.get("refused")]
    reports = []
    for d in read:
        rep = d["report"]
        reports.append({"year": d["year"], "label": d["label"], "doc_id": d["doc_id"], "url": d["url"], "sha256": d["sha256"], "pages": d["pages"],
                        "table_year_over_year": rep["table_year_over_year"], "table_since_2012": rep["table_since_2012"], "sentences": rep["sentences"],
                        "dfc_adoption_date_as_printed": sorted({a["date_dfc_adopted_as_printed"] for a in rep["adopted_as_printed"]}), "checks": d["checks"]})
    d21 = _load_json("data/water/dfc_2021.json").get("records", [])
    targets = [{"aquifer": rec["aquifer"], "statement": rec.get("statement"), "adopted": rec.get("adopted"), "file": rec.get("file"), "parsed": rec.get("parsed"),
                "kind": "GMA 13's adopted condition (TWDB's summary), area-wide over the whole management area — the figure the District compares its confined-zone drawdown to"}
               for rec in d21 if rec.get("gma") == 13 and rec.get("table") == "relevant" and str(rec.get("aquifer", "")).startswith("Carrizo-Wilcox")]
    gc = (_load_json("data/water/gcd_counties.json").get("districts") or {}).get("WINTERGARDEN GCD") or {}
    wells = {}
    for r in reports:
        for key in ("table_year_over_year", "table_since_2012"):
            for row in (r[key] or {}).get("rows", []):
                if row.get("well"):
                    wells.setdefault(row["well"], {"zone": row["zone"], "tables": []})["tables"].append(f"{r['year']}:{key.split('_', 1)[1]}")
    dates_printed = sorted({x for r in reports for x in r["dfc_adoption_date_as_printed"]} | {x for d in docs for x in {a["date_dfc_adopted_as_printed"] for a in d["report"]["adopted_as_printed"]}})
    checks = {"averages_vs_rows": [{"year": r["year"], **a} for r in reports for a in r["checks"]["averages"]],
              "net_changes_off_by_more_than_a_cent": [{"year": r["year"], **x} for r in reports for x in r["checks"]["net_changes_off"]],
              "sentence_vs_table": [{"year": r["year"], **x} for r in reports for x in r["checks"]["sentence_vs_table"]],
              "adoption_date": {"district_prints": dates_printed, "twdb_summary": sorted({t["adopted"] for t in targets if t.get("adopted")}),
                                "reading": "the District's Table 5 dates GMA 13's adoption 4/15/2022; TWDB's summary records 2021-11-19 — both kept, neither corrected"},
              "reading": "each zone average is checked against the mean of its rows and each net change against end minus start (a difference is the District's printed arithmetic, recorded); "
                         "the District's sentence figures are checked against the tables"}
    return {"district": WG, "gma": 13, "counties": WG_COUNTIES, "kind": "zone_wells", "documents": [{k: d.get(k) for k in ("label", "doc_id", "url", "sha256", "pages", "year")} | ({"refused": d["refused"]} if d.get("refused") else {"tables_read": [k for k in ("table_year_over_year", "table_since_2012") if d["report"].get(k)]}) for d in docs],
            "years": [reports[0]["year"], reports[-1]["year"]] if reports else None, "reports_read": [r["year"] for r in reports],
            "rows": sum(len((r[k] or {}).get("rows", [])) for r in reports for k in ("table_year_over_year", "table_since_2012")), "reports": reports,
            "wells": wells, "targets": targets, "checks": checks,
            "notes": {"what_the_tables_are": "Table 6: each monitor well's depth to water at the end of the previous year and the report year, outcrop and confined zone of the Carrizo-Wilcox, with the zone "
                                            "averages (a negative net change is a deeper water level); Table 7: the same wells from the end of 2012 — the confined-zone average is the total average drawdown the "
                                            "District sets against the DFC of 49 feet (+/- 5) calculated from the end of 2012 through 2080",
                      "wells": "five confined-zone wells with data from 2012 are the District's DFC-status wells, three outcrop wells (two with 2012 data); the District labels them with names that read as family "
                               "or ranch names, so each is keyed here by a hash of its label — stable across the tables and years, never the label itself",
                      "sign": "the District's sentences quote drawdown as a positive number of feet; its tables print the net change negative for a deeper level — both carried as printed",
                      "not_read": "the 2021, 2022 and 2023 reports print no drawdown table in their text layers (2022 and 2023 the adopted-DFC table only)"},
            "linkage": {"gma": 13, "district": WG, "district_key_in_gcd_counties": "WINTERGARDEN GCD", "counties": gc.get("counties") or WG_COUNTIES,
                        "district_share_by_county": {o.get("county"): o.get("share_of_district") for o in (gc.get("overlap") or [])},
                        "dfc_2021_records": [t["statement"] for t in targets]}}


# ---------------------------------------------------------------- Panhandle GCD: its District Hydrogeologic Report, county by county and aquifer by aquifer
PG = "Panhandle Groundwater Conservation District"
PG_COUNTIES = ["Armstrong", "Carson", "Donley", "Gray", "Hutchinson", "Potter", "Roberts", "Wheeler"]
PG_PARTIAL = ["Armstrong", "Potter", "Hutchinson"]


def _pg_twdb_mag() -> dict:
    """TWDB's 2021 MAG summary rows for GMA 1 (data/mag/mag_2021.csv, GAM Run 21-007): the county's rows summed across river
    basins per decade, per aquifer — the county's whole, with no 2020 column in that posting."""
    import csv  # noqa: PLC0415
    path = os.path.join(ROOT, "data", "mag", "mag_2021.csv")
    out: dict[str, dict[str, dict]] = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("gma") != "1" or r.get("county") not in PG_COUNTIES or r.get("aquifer") not in ("Ogallala", "Dockum"):
                continue
            e = out.setdefault(r["aquifer"], {}).setdefault(r["county"], {"by_decade": {}, "basins": [], "gam_run": r.get("gam_run"), "columns_empty": []})
            e["basins"].append(r.get("basin"))
            for dec in ("y2020", "y2030", "y2040", "y2050", "y2060", "y2070", "y2080"):
                if r.get(dec):
                    e["by_decade"][dec[1:]] = e["by_decade"].get(dec[1:], 0) + int(r[dec])
                elif dec[1:] not in e["columns_empty"]:
                    e["columns_empty"].append(dec[1:])
    return out


def panhandle_record() -> dict:
    import pgcd_hydro  # noqa: PLC0415
    docs = pgcd_hydro.read_all()
    d = docs[0]
    r = d["report"]
    t = r["tables"]
    thick = t.get("saturated_thickness") or {}
    rows: list[dict] = []
    for aq, mk, pk in (("Ogallala", "mag_ogallala", "production_ogallala"), ("Dockum", "mag_dockum", "production_dockum")):
        mag, prod = t.get(mk), t.get(pk)
        counties = sorted(set((mag or {}).get("rows", {})) | set((prod or {}).get("rows", {})), key=PG_COUNTIES.index)
        for c in counties + [None]:
            row: dict = {"aquifer": aq, "county": c, "row": c or "District Total"}
            if mag:
                src = mag["rows"].get(c) if c else mag.get("district_total")
                if src:
                    row.update({"mag_af_per_year_by_decade": {str(y): v for y, v in src.items()}, "mag_table": mag["title_as_printed"], "mag_page": mag["page"],
                                "mag_attributed_as_printed": mag.get("attributed_as_printed"), "mag_scope_as_printed": "in the District"})
            if prod:
                src = prod["rows"].get(c) if c else prod.get("district_total")
                if src:
                    row.update({"production_af_by_year": {str(y): v for y, v in src.items() if v is not None} or None, "production_table": prod["title_as_printed"], "production_page": prod["page"],
                                "production_years_printed_as_dash": [str(y) for y in (prod.get("dashes") or {}).get(c, [])] if c else []})
            if aq == "Ogallala" and c and c in (thick.get("values_ft") or {}):
                row.update({"saturated_thickness_ft": thick["values_ft"][c], "saturated_thickness_year": thick["year"], "saturated_thickness_label_as_printed": thick.get("label_as_printed"),
                            "saturated_thickness_table": thick["title_as_printed"], "saturated_thickness_page": thick["page"]})
            if len(row) > 3:
                rows.append(row)
    lc = t.get("level_changes") or {}
    level_changes = {"table": lc.get("title_as_printed"), "page": lc.get("page"), "period_as_printed": lc.get("period_as_printed"), "unit": "feet, negative = a deeper water level",
                     "years": lc.get("years"), "by_aquifer": {aq: {"by_year": {str(y): v for y, v in x["by_year"].items()}, "average_as_printed": x["average_as_printed"]} for aq, x in (lc.get("rows") or {}).items()},
                     "measurement_window_as_printed": r["statements"].get("measurement_window_as_printed"), "wells_as_printed": r["statements"].get("wells_measured_as_printed"),
                     "scope": "District-wide averages over the District's Observation Network, one figure per aquifer per year"} if lc else None
    # checks: the tables against themselves, the sentences against the tables, the District's MAG against TWDB's 2021 county rows
    differ = []
    for key, label in (("mag_ogallala_sums", "Table 2 (Ogallala MAG)"), ("production_ogallala_sums", "Table 3 (Ogallala production)"), ("mag_dockum_sums", "Table 4 (Dockum MAG)"), ("production_dockum_sums", "Table 5 (Dockum production)")):
        for col, v in (r["checks"].get(key) or {}).items():
            if not v["agree"]:
                differ.append({"table": label, "column": col, "sum_of_counties": v["sum_of_counties"], "printed_total": v["printed_total"], "difference": v["difference"]})
    twdb = _pg_twdb_mag()
    magcmp: dict = {}
    for aq in ("Ogallala", "Dockum"):
        for row in rows:
            if row["aquifer"] != aq or not row["county"] or "mag_af_per_year_by_decade" not in row:
                continue
            tw = (twdb.get(aq) or {}).get(row["county"])
            if not tw:
                magcmp.setdefault(aq, {})[row["county"]] = {"district_by_decade": row["mag_af_per_year_by_decade"], "twdb_2021_rows": None}
                continue
            dist = row["mag_af_per_year_by_decade"]
            eq = [dec for dec, v in tw["by_decade"].items() if dec in dist and dist[dec] == v]
            ne = {dec: {"district": dist[dec], "twdb": v, "difference": dist[dec] - v} for dec, v in tw["by_decade"].items() if dec in dist and dist[dec] != v}
            magcmp.setdefault(aq, {})[row["county"]] = {"district_by_decade": dist, "twdb_2021_sum_of_basins_by_decade": tw["by_decade"], "twdb_basins": tw["basins"], "twdb_gam_run": tw["gam_run"],
                                                         "twdb_columns_empty": tw["columns_empty"], "decades_equal": eq, "decades_differ": ne, "district_covers_the_county_in_part": row["county"] in PG_PARTIAL}
    magcmp["reading"] = ("TWDB's 2021 posting is by county and river basin (GAM Run 21-007), the county's whole, and prints no 2020 column for GMA 1; the District's table is the MAG 'in the District' "
                         "attributed to Anaya (2023), the same run's MAG report — equal decade by decade for the counties the District covers whole, different for the counties it covers in part; "
                         "the District's 2020 column has no counterpart in the posting read here; recorded side by side, never reconciled")
    prod_store = _load_json("data/water/district_production.json")
    pobs = {(o["year"], o["scope"], o["category"], o.get("aquifer")): o["value_af"] for o in prod_store.get("observations") or [] if o.get("district") == PG and o.get("measure") == "reported_production_af"}
    agree = disagree = 0
    for row in rows:
        for y, v in (row.get("production_af_by_year") or {}).items():
            if v is None:
                continue
            k = (int(y), "county" if row["county"] else "district", row["county"] or "TOTAL", row["aquifer"])
            if k in pobs:
                if pobs[k] == v:
                    agree += 1
                else:
                    disagree += 1
    checks = {"columns_where_the_counties_and_the_printed_total_differ": differ, "sums": {k: v for k, v in r["checks"].items() if k.endswith("_sums")},
              "level_change_averages": r["checks"].get("level_change_averages"), "production_sentence_vs_table": r["checks"].get("production_sentence_vs_table"),
              "dockum_sentence_vs_tables": r["checks"].get("dockum_sentence_vs_tables"), "dockum_decline_sentence_vs_table_7": r["checks"].get("dockum_decline_sentence_vs_table_7"),
              "district_mag_vs_twdb_2021_county_rows": magcmp,
              "production_store": {"figures_equal": agree, "figures_differ": disagree, "reading": "the same tables feed district_production.json's Panhandle county and aquifer rows; every figure here is checked against that store"},
              "reading": "each county column is summed against the District Total the report prints (a difference is the District's arithmetic, recorded); Table 7's average against the mean of its years; "
                         "the District's sentences against its tables; its MAG against TWDB's county rows"}
    d21 = _load_json("data/water/dfc_2021.json")
    targets = []
    for rec in d21.get("records", []):
        if rec.get("gma") == 1 and rec.get("table") == "relevant" and any(c in (rec.get("statement") or "") for c in PG_COUNTIES):
            targets.append({"aquifer": rec.get("aquifer"), "statement": rec.get("statement"), "adopted": rec.get("adopted"), "file": rec.get("file"), "parsed": rec.get("parsed"),
                            "counties_named": [c for c in PG_COUNTIES if c in (rec.get("statement") or "")],
                            "kind": "GMA 1's adopted condition (TWDB's summary), quoted for the counties it names — not the District's own statement of its DFC, which is in statements"})
    gc = (_load_json("data/water/gcd_counties.json").get("districts") or {}).get("PANHANDLE GCD") or {}
    docrec = {"report_year": d["report_year"], "label": d["label"], "url": d["url"], "linked_from": d["linked_from"], "linked_as": d["linked_as"], "sha256": d["sha256"], "bytes": d["bytes"], "pages": d["pages"],
              "read_with": d["read_with"], "retrieved": d["retrieved"], "tables_read": [f"Table {x['table_number']} (page {x['page']})" for x in t.values()], "refused": r["notes"]}
    return {"district": PG, "gma": 1, "counties": PG_COUNTIES, "kind": "county_aquifer_tables", "documents": [docrec], "years": [2020, 2025], "reports_read": [d["report_year"]],
            "data_years": {"mag_decades": "2020–2080", "production": "2020–2024", "saturated_thickness": str(thick.get("year")), "level_changes": lc.get("period_as_printed")},
            "rows": len(rows), "county_aquifer_rows": rows, "level_changes": level_changes, "statements": r["statements"], "targets": targets, "checks": checks,
            "notes": {"what_the_tables_are": "the District's 2025 District Hydrogeologic Report, 'Groundwater Production & DFC Tracking': the modeled available groundwater IN THE DISTRICT by county for each decade 2020–2080 "
                                            "(Ogallala, Dockum; attributed by the District to Anaya 2023, TWDB's GAM Run 21-007 MAG report), the District's production by county and aquifer 2020–2024, "
                                            "the estimated average 2025 Ogallala saturated thickness by county (PGCD area only, from its Observation Network wells), and the average water-level change by aquifer 2021–2025",
                      "dfc": "the District states its Ogallala DFC as the 50/50 DFC (at least 50 percent of the volume in storage remaining in 50 years) and its Dockum DFC as an average decline of no more than "
                             "thirty feet in the next 50 years — its own statements, carried as printed beside GMA 1's adopted conditions in targets",
                      "county_rows": "a county row is the District's part of that county: the District covers Carson, Donley, Gray, Roberts and Wheeler whole and Armstrong, Potter and Hutchinson in part by its own boundary; "
                                     "Hutchinson's Ogallala production is printed '-' (no figure, not a zero) and it has no saturated-thickness cell",
                      "mag": "the District's percentage of the MAG is not printed by county; its one sentence compares the District's average total production 2020–2024 with the 2020 MAG, and its Dockum sentence "
                             "says which counties sit above or below their MAG — both checked against the tables",
                      "level_changes": "Table 7 is District-wide by aquifer, not by county; the Dockum sentence's -0.05 ft is Figure 6's 2020–2025 line, Table 7's -0.12 ft its 2021–2025 average — both kept",
                      "not_read": "the report's Table 1 is TWDB's 2019 water-use survey (held elsewhere); its water-quality section is figures; the July newsletter's per-well table was checked and every well is already in the levels store"},
            "linkage": {"gma": 1, "district": PG, "district_key_in_gcd_counties": "PANHANDLE GCD", "counties": gc.get("counties") or PG_COUNTIES,
                        "district_share_by_county": {o.get("county"): o.get("share_of_district") for o in (gc.get("overlap") or [])},
                        "dfc_2021_records": [x["statement"] for x in targets], "mag_store": "data/mag/mag_2021.csv (GMA 1 rows for the eight counties, summed across basins per decade in checks)",
                        "production_store": "data/water/district_production.json (Panhandle Groundwater Conservation District: reported_production_af by county and aquifer 2020–2024, the aquifer totals apart)",
                        "levels_store": "data/water/district_water_levels.json (Panhandle Groundwater Conservation District: 765 observation wells, yearly depths 2015–2026)"}}


def build(pdf_url: str = HW_PDF) -> dict:
    blob, headers = _get(pdf_url)
    text = pdf_text(blob)
    rows = parse_rows(text)
    if not rows:
        raise SystemExit("no year rows parsed from the tracking table")
    notes = parse_notes(text)
    years = [r["year"] for r in rows]
    if years != sorted(set(years)):
        raise SystemExit(f"years not unique and ascending: {years}")
    mt_dfc = sorted({r["mt_dfc_ft"] for r in rows})
    lt_dfc = sorted({r["lt_dfc_ft"] for r in rows})
    targets = [
        {"aquifer": "Middle Trinity", "metric": "drawdown from the 2008 baseline, the District's DFC figure for its Middle Trinity monitor wells", "units": "ft",
         "value_ft": mt_dfc[0] if len(mt_dfc) == 1 else None, "values_printed": mt_dfc, "sign": "negative = below the 2008 average",
         "baseline_year": 2008, "scope": "the District's Middle Trinity DFC monitor wells (drilled by HGCD), Headwaters GCD (Kerr County)",
         "basis_as_printed": "Gam Task 10-005 Scenario 6 DFC for MT", "kind": "modelled-scenario figure the District applies as its target",
         "horizon": "not printed on the table; GMA 9's adopted Trinity condition runs through 2060",
         "relation_to_the_adopted_condition": "GMA 9 adopted, on 2021-11-15, approximately 30 feet of average drawdown through 2060 from 2008 levels THROUGHOUT GMA 9, consistent with Scenario 6 of TWDB GAM Task 10-005; this figure is the District's own, district-scale reading of the same scenario for its Middle Trinity wells and is printed by the District, not by TWDB's summary or the explanatory report's summary rows"},
        {"aquifer": "Lower Trinity", "metric": "drawdown from the 2008 baseline, the District's DFC figure for its Lower Trinity monitor wells", "units": "ft",
         "value_ft": lt_dfc[0] if len(lt_dfc) == 1 else None, "values_printed": lt_dfc, "sign": "negative = below the 2008 average",
         "baseline_year": 2008, "scope": "the District's Lower Trinity DFC monitor wells (drilled by HGCD), Headwaters GCD (Kerr County)",
         "basis_as_printed": "Gam Task 10-005 Scenario 6 DFC for LT", "kind": "modelled-scenario figure the District applies as its target",
         "horizon": "not printed on the table; GMA 9's adopted Trinity condition runs through 2060",
         "relation_to_the_adopted_condition": "as for the Middle Trinity: the District's own district-scale reading of Scenario 6 for its Lower Trinity wells",
         "note_as_printed": notes.get("lower_trinity_note")},
    ]
    observed = [{"year": r["year"],
                 "middle_trinity": {"average_as_printed": r["mt_average_as_printed"], "drawdown_from_2008_ft": r["mt_drawdown_from_2008_ft"]},
                 "lower_trinity": {"average_as_printed": r["lt_average_as_printed"], "drawdown_from_2008_ft": r["lt_drawdown_from_2008_ft"]}} for r in rows]
    mag_blocks = []
    for r in rows:
        mag_blocks.append({"year": r["year"], "mag_af": r["mag_af"],
                           "mag_basis": (notes.get("mag_footnote") or "the column's footnote") if r["mag_af"] == rows[-1]["mag_af"] else "not stated by the table (the column's footnote names the current figure's run only)",
                           "demand_permitted_plus_exempt_af": r["demand_permitted_plus_exempt_af"], "demand_as_printed": r["demand_as_printed"],
                           "left_to_permit_af": r["left_to_permit_af"]})
    checks = cross_checks(rows)
    lm = headers.get("last-modified")
    doc = {"title_as_printed": notes.get("title_as_printed"), "pdf_title_field": "DFC and MAG Tracking Report FY 2025.xlsx", "url": pdf_url, "linked_from": HW_PAGE,
           "link_text": HW_LINK_TEXT, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest(), "pages": pdf_pages(blob),
           "last_modified": lm, "retrieved": dt.date.today().isoformat(), "read_with": "pdftotext -layout"}
    district = {"district": HW, "gma": 9, "counties": ["Kerr"], "kind": "district_years", "document": doc, "years": [years[0], years[-1]], "rows": len(rows),
                "targets": targets, "observed": observed, "mag_comparison": mag_blocks, "notes": notes, "checks": checks, "linkage": linkage()}
    north_plains = north_plains_record()
    clearwater = clearwater_record()
    wintergarden = wintergarden_record()
    panhandle = panhandle_record()
    meta = {"version": "dfc-district-tracking-1", "built": dt.date.today().isoformat(), "publisher": "the groundwater conservation districts themselves (Headwaters GCD; North Plains GCD; Clearwater UWCD; Wintergarden GCD; Panhandle GCD)",
            "public_evidence": "Headwaters: a PDF linked from the District's own Water Data page (hgcd.org/water-data) under the text 'Download the DFC monitoring well tracking report here.'; North Plains: the Annual Management Plan Progress Reports linked from its Annual Report page (northplainsgcd.org), the 2023 and 2024 editions from Google Drive links on that page; Clearwater: the Trinity Aquifer Status Report appendix of its FY annual reports (cuwcd.org), read from the text layers the production-report fetcher cached; Wintergarden: the drawdown tables of its 2024 and 2025 annual reports (wintergardengcd.org), from the same cache; Panhandle: its 2025 District Hydrogeologic Report linked from its Scientific Publications & Reports page (pgcd.us), fetched once and read from its text layer",
            "what_this_is": "a district's own year-by-year tracking of its desired future condition — Headwaters: the DFC figure it applies to its monitor wells, the wells' yearly averages and drawdown from the baseline, the modelled available groundwater it applies, and its own comparison of permitted-plus-exempt demand with that MAG; North Plains: county by county, the average depth to water in its select monitor wells, the average well decline under the label it prints, the five- and ten-year average declines, the estimated saturated thickness and the year's production beside the 2020 MAG with its own percentage; Clearwater: layer by layer of the Trinity, the DFC it applies as feet a year and feet over its horizon, its own trend estimate, the MAG, its permit totals, the year's production and what it counts as available for permitting, from its Trinity Aquifer Status Reports FY2015–FY2025 (and an Edwards spring-flow block in the latest); Wintergarden: its monitor wells' depths year over year and since the end of 2012, outcrop and confined zone of the Carrizo-Wilcox, with the confined-zone total average drawdown it sets against the 49-foot DFC; Panhandle: county by county and aquifer by aquifer, the MAG it applies for each decade 2020–2080, its production 2020–2024, its estimated 2025 Ogallala saturated thickness, and District-wide the average water-level change by aquifer 2021–2025, with its own statements of its 50/50 and Dockum DFCs",
            "kinds_kept_apart": ["targets (the District's DFC figures, attributed by it to a GAM model scenario; for North Plains, GMA 1's adopted condition quoted for the counties it names)", "observed (yearly monitor-well averages and drawdown from 2008, as printed; for North Plains, county averages under the labels printed, each with its report)",
                                 "mag_comparison (the MAG the District applies, its permitted-plus-exempt demand, and 'left to permit' — the District's interpretation; for North Plains, production against the 2020 MAG with the District's own percentage)"],
            "units": {"drawdown": "feet, negative = below the 2008 average (Headwaters); feet of average well decline for the labelled year, positive = falling (North Plains)", "averages": "as printed, no unit labelled on the table; the District's monitor-well sheets print static levels in feet above sea level and these averages fall in that range (Headwaters); average depth to water in feet and saturated thickness in feet (North Plains)",
                      "mag, demand, left to permit": "acre-feet a year"},
            "is_not": ["a measurement at any well", "a compliance determination for a parcel", "a permit, an entitlement or a share of the MAG for a tract",
                       "the adopted condition itself — GMA 9's adopted Trinity condition, GMA 1's Ogallala conditions, GMA 8's Trinity-layer and Edwards conditions, GMA 13's Carrizo-Wilcox conditions and GMA 1's Ogallala, Dockum and Blaine conditions are in dfc_2021.json; these are the Districts' own figures beside them"],
            "retention": "district-wide, county-wide, layer and zone figures only; no holder or person appears on any document read — Clearwater's pending-application lines (applicants) are never read, and Wintergarden's monitor-well labels (names) are replaced by hashes; Panhandle's tables are county, aquifer and District figures", "districts": 5}
    return {"meta": meta, "districts": [district, north_plains, clearwater, wintergarden, panhandle]}


def write(store: dict, path: str = OUT) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(store, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--pdf", default=HW_PDF, help="the tracking report (URL, file:// or a local path)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    refusalrecord.keep()                  # what this run is refused goes on record as it ends
    store = build(a.pdf)
    write(store, a.out)
    d = store["districts"][0]
    print(f"{d['district']}: {d['rows']} year rows {d['years'][0]}–{d['years'][1]}; targets {[t['value_ft'] for t in d['targets']]}; "
          f"checks {json.dumps({k: v for k, v in d['checks'].items() if isinstance(v, list)})}; sha256 {d['document']['sha256'][:12]} → {a.out}")
    for x in store["districts"][2:]:
        print(f"{x['district']}: kind {x['kind']}, {x['rows']} rows from the {x['reports_read']} reports; {len(x['documents'])} documents; targets {len(x['targets'])}")
    n = store["districts"][1]
    print(f"{n['district']}: {n['rows']} county rows from the {n['reports_read']} reports; {len(n['documents'])} documents; "
          f"checks {json.dumps({k: (v if isinstance(v, (int, str)) else {kk: vv for kk, vv in v.items() if not isinstance(vv, dict)}) for k, v in n['checks'].items()})[:400]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

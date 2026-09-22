#!/usr/bin/env python3
"""District production, as the districts themselves publish it — permitted
beside pumped, year by year, from the text of their own reports
→ data/water/district_production.json.

    python3 platform/bulk/build_district_production.py [--district NAME]

WHAT THIS IS. fetch_production_reports.py opened every production-report
candidate the locator named and cached its text layer. This reads, district
by district, the documents that were shown to carry figures, with a reader
written against each district's own layout, and writes ONE store of
observations in one shape:

    district · year · period (calendar/fiscal, as the source says) · scope
    (district | aquifer | use) · category · measure · value_af · method
    (reported | estimated | permitted | ...) · source (url, title, doc_id,
    page, table) · retrieved

Every figure carries the page it came from and the words the source used for
it. A subtotal is stored as a subtotal (scope=aquifer/use) and never added
into the district total by this code — the district's own total row is the
total, and the builder CHECKS that the parts sum to it, recording the
difference rather than fixing it.

KEPT APART. Permitted is not pumped. A reported (metered) volume is not the
district's estimate of exempt use. A district total is not a county total —
Clearwater is Bell County and Coastal Plains is Matagorda County, and the
store says so per district, but a district that spans counties is never
split by county here. A calendar year is not a fiscal year: Clearwater's
"FY 2024 Annual Report" states calendar-2024 production and the store says
calendar. A later report that restates an earlier year is recorded as a
restatement, beside the earlier figure, never silently over it.

WHAT IS NEVER CARRIED. Clearwater's Appendix D lists wells with file
numbers, state numbers and names against permits and monthly production;
Coastal Plains' 2023 workbook lists permits by use with acres and volume.
Neither is read below the district's own subtotals: no holder, permit or
well identifier, and no per-permit volume, enters this store.

READERS (each names its layout and the years it can read):
  clearwater      Clearwater UWCD (Bell County): the "Permitted / Actual Use /
                  % Usage" table by aquifer, FY2013–FY2025 annual reports;
                  the "Exempt Well Production" estimate by aquifer (2019+
                  layout); groundwater transported out of the District.
  coastal_plains  Coastal Plains GCD (Matagorda County): the one-page Water
                  Usage Report — permitted amounts and reported actual use by
                  year (each report restates prior years), and actual vs
                  permitted by use class for the report year; 2006–2021 text,
                  2018 by OCR, 2022 and 2023 from the district's workbooks.
  panola          Panola County GCD: the annual 'reported total production for
                  all permitted water wells' sentence (gallons, with the
                  printed acre-feet beside the conversion), 2013–2024 where the
                  text layer carries it; the permitted-out total where printed.
  prairielands    Prairielands GCD (Ellis, Hill, Johnson, Somervell): reported
                  non-exempt use in gallons 2021–2025; the permitted total from
                  the chart legend only where its second figure equals the
                  sentence's.
  evergreen       Evergreen UWCD (Atascosa, Frio, Karnes, Wilson): reported
                  production with the share of permits that reported (partial
                  reporting stated); the district-wide permitted total and its
                  exempt estimate; the public-supply subset as a use figure.
  panhandle       Panhandle GCD (8 counties): performance standard 1.1 A's
                  metered volume — printed in one report of ten.
  north_plains    North Plains GCD (8 Panhandle counties): the county
                  production table in its Annual Management Plan Progress
                  Reports (Table 1, a five-year window in each) and the report
                  year's county production in 'Production compared to MAG',
                  read through npgcd_reports; 2013–2023 from the 2017, 2019,
                  2021, 2022 and 2023 reports, the others printing the table as
                  a picture — the one district read BY COUNTY (scope 'county'),
                  each row the District's part of that county.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS = os.path.join(ROOT, "data", "water", "production_report_docs.json")
OUT = os.path.join(ROOT, "data", "water", "district_production.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "production_reports")
TODAY = _dt.date.today().isoformat()
NUM = r"-?[\d,]+(?:\.\d+)?"


def _f(s) -> float | None:
    try:
        return float(str(s).replace(",", "").replace("%", ""))
    except (TypeError, ValueError):
        return None


def _fx(s) -> float:
    """A number the source must have printed; a missing one is a reader defect."""
    v = _f(s)
    if v is None:
        raise SystemExit(f"expected a number, read {s!r}")
    return v


def _docs(district_prefix: str) -> list[dict]:
    with open(DOCS, encoding="utf-8") as fh:
        d = json.load(fh)
    return sorted([r for r in d["documents"] if r["district"].startswith(district_prefix)], key=lambda r: r.get("label") or "")


def _pages(rec: dict) -> list[str]:
    p = os.path.join(ROOT, rec["text_path"])
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8", errors="replace") as fh:
        return fh.read().split("\f")


def _src(rec: dict, page: int | None, table: str) -> dict:
    return {"url": rec["url"], "title": rec.get("label"), "doc_id": rec.get("doc_id"), "sha256": rec.get("sha256"),
            "pdf_created": rec.get("creationdate"), "page": page, "table": table, "retrieved": rec.get("retrieved")}


def obs(district, year, scope, category, measure, value, method, unit, src, period="calendar year", **extra) -> dict:
    o = {"district": district, "year": int(year), "period": period, "scope": scope, "category": category,
         "measure": measure, "value_af": value, "unit_as_printed": unit, "method": method, "source": src}
    o.update(extra)
    return o


# ---------------------------------------------------------------- Clearwater UWCD (Bell County)
CW = "Clearwater Underground Water Conservation District"
CW_ROWS = [("Edwards (BFZ)", "Edwards (BFZ)", "major"), ("Trinity (total)", "Trinity", "major"),
           ("Glen Rose", "Glen Rose (Upper Trinity)", "sub"), ("Hensell", "Hensell (Middle Trinity)", "sub"),
           ("Hosston", "Hosston (Lower Trinity)", "sub"), ("Other Aquifers", "Other aquifers", "major"), ("Total", "TOTAL", "total")]


def _clearwater_early(rec: dict, year: int, pages: list[str]) -> tuple[list[dict], dict] | None:
    """The layout before the FY2013 table: labelled lines under "Volume Permitted
    for Non-Exempt Wells in YYYY" and "YYYY Annual Production (Non-Exempt
    Wells)" (FY2004–2007, text layers; FY2006 and FY2010 by OCR), and a
    "Production Summary for All Wells" table whose TOTAL row carries
    non-exempt, estimated-exempt and all-wells figures (FY2004–2012). A year
    that prints only the summary gets its reported production from the
    summary's non-exempt column, named as such, and no permitted figure.
    Every figure is checked against the report's own printed totals; an OCR'd
    document's method names the OCR."""
    ocr = (rec.get("ocr") or {}).get("method")
    how = " — read by OCR from a scan" if ocr else ""
    labels = [(r"Edwards(?:\s*\(BFZ\)|\s+BFZ)", "Edwards (BFZ)"), (r"Trinity", "Trinity"), (r"Other(?:\s+Aquifers)?", "Other aquifers"), (r"TOTAL", "TOTAL")]
    out, checks, pg = [], {}, None
    perm: dict = {}
    prod: dict = {}
    # The two blocks can straddle a page break (FY2004 prints the permitted block at the foot of page 11 and the
    # production block at the head of page 12), so the search runs over the whole text and the page is counted back.
    whole = "\f".join(pages)
    pm = re.search(rf"(?:Volume Permitted for Non-Exempt Wells in {year}|{year} Permitted Volume for Non-Exempt Wells)\s*\n(.*?)"
                   rf"\n\s*{year} Annual Production (?:\(Non-Exempt Wells\)|from Non-Exempt Wells)\s*\n(.*?)(?:\n\s*\n|\n\s*The (?:following|chart)|\f)", whole, re.S)
    if pm and pm.end() - pm.start() < 2500:
        pg = whole[:pm.start()].count("\f") + 1

        def _rows(block: str) -> dict:
            rows = {}
            for lab, cat in labels:
                rm = re.search(rf"^\s*{lab}\s*:\s*({NUM})\s*(?:ac-?ft)?\s*(?:\((\d+)\s*wells?\))?", block, re.M | re.I)
                if rm:
                    rows[cat] = (_f(rm.group(1)), int(rm.group(2)) if rm.group(2) else None)
            return rows
        perm, prod = _rows(pm.group(1)), _rows(pm.group(2))
    majors = ["Edwards (BFZ)", "Trinity", "Other aquifers"]
    if "TOTAL" in perm and "TOTAL" in prod:
        checks = {"majors_sum_to_total_permitted_af": round(sum(perm[c][0] for c in majors if c in perm) - perm["TOTAL"][0], 2),
                  "majors_sum_to_total_actual_af": round(sum(prod[c][0] for c in majors if c in prod) - prod["TOTAL"][0], 2)}
        src = _src(rec, pg, f"Volume Permitted / {year} Annual Production (Non-Exempt Wells)")
        for cat in perm:
            out.append(obs(CW, year, "district" if cat == "TOTAL" else "aquifer", cat, "permitted_af", perm[cat][0],
                           "permitted (district permits in force)" + how, "ac-ft", src, wells=perm[cat][1], row_kind="total" if cat == "TOTAL" else "major"))
        for cat in prod:
            out.append(obs(CW, year, "district" if cat == "TOTAL" else "aquifer", cat, "reported_production_af", prod[cat][0],
                           "reported by permittees (metered non-exempt wells)" + how, "ac-ft", src, active_wells=prod[cat][1],
                           row_kind="total" if cat == "TOTAL" else "major"))
    # The all-wells summary: TOTAL non-exempt / (%) / estimated exempt / (%) / all wells.
    for pi, p in enumerate(pages):
        sm = re.search(r"Production Summary for All Wells(?!\s*\.{3})(.*?)^\s*TOTAL\s+(N)\s+(?:\d+%\s+)?(N)\s+(?:\d+%\s+)?(N)".replace("(N)", f"({NUM})"), p, re.S | re.M)
        if sm:
            ne, ex, al = _f(sm.group(2)), _f(sm.group(3)), _f(sm.group(4))
            checks["summary_rows_sum_to_all_wells_af"] = round((ne or 0) + (ex or 0) - (al or 0), 1)
            esrc = _src(rec, pi + 1, "Production Summary for All Wells")
            if "TOTAL" in prod:
                checks["summary_non_exempt_matches_production_af"] = round((ne or 0) - prod["TOTAL"][0], 1)
                ok = abs(checks["summary_non_exempt_matches_production_af"]) <= 1.0
            else:
                ok = True
                pg = pg or pi + 1
                out.append(obs(CW, year, "district", "TOTAL", "reported_production_af", ne,
                               "reported by permittees (metered non-exempt wells), as the all-wells summary prints it" + how, "Ac-Ft/Year", esrc))
            if ok and abs(checks["summary_rows_sum_to_all_wells_af"]) <= 1.0:
                out.append(obs(CW, year, "district", "TOTAL", "estimated_exempt_use_af", ex,
                               "estimated by the District's consultant (registered exempt wells)" + how, "Ac-Ft/Year", esrc))
            break
    if not out:
        return None
    return out, {"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "table_page": pg, "checks": checks,
                 "narrative": None, "ocr": ocr}


def read_clearwater() -> tuple[list[dict], list[dict], list[str]]:
    out, docs_used, notes = [], [], []
    for rec in _docs(CW):
        m = re.search(r"FY (\d{4})", rec.get("label") or "")
        if not m:
            continue
        year = int(m.group(1))
        pages = _pages(rec)
        if not pages:
            continue
        # Table A: permitted vs actual by aquifer. Rows read by their own labels.
        tbl = None
        for pi, p in enumerate(pages):
            if re.search(r"^\s*Total\s+[\d,]+\.\d+\s+\d+\s+[\d,]+\.\d+\s+\d+", p, re.M) and "Permitted" in p and "Actual Use" in p:
                tbl = (pi + 1, p)
                break
        if not tbl:
            early = _clearwater_early(rec, year, pages)
            if early:
                out.extend(early[0])
                docs_used.append(early[1])
            else:
                notes.append(f"{rec['label']}: no permitted/actual table in the text layer (reports before FY2013 state no annual total)")
            continue
        pg, p = tbl
        rows = {}
        for label, cat, kind in CW_ROWS:
            rm = re.search(rf"^\s*{re.escape(label)}\s+({NUM})\s+(\d+)\s+({NUM})\s+(\d+)(?:\s+({NUM})\s*%?)?", p, re.M)
            if rm:
                rows[cat] = {"kind": kind, "permitted": _f(rm.group(1)), "permitted_wells": int(rm.group(2)),
                             "actual": _f(rm.group(3)), "active_wells": int(rm.group(4)), "pct": _f(rm.group(5)) if rm.group(5) else None}
        if "TOTAL" not in rows:
            notes.append(f"{rec['label']}: table found on page {pg} but the Total row did not parse")
            continue
        src = _src(rec, pg, "Permitted / Actual Use / % Usage by formation")
        tot = rows["TOTAL"]
        majors = [c for c, r in rows.items() if r["kind"] == "major"]
        subs = [c for c, r in rows.items() if r["kind"] == "sub"]
        checks = {
            "majors_sum_to_total_permitted_af": round(sum(rows[c]["permitted"] for c in majors) - tot["permitted"], 2),
            "majors_sum_to_total_actual_af": round(sum(rows[c]["actual"] for c in majors) - tot["actual"], 2),
            "trinity_subs_sum_to_trinity_actual_af": round(sum(rows[c]["actual"] for c in subs) - rows["Trinity"]["actual"], 2) if "Trinity" in rows and subs else None,
        }
        # The narrative sentence, where it names THIS year, must agree with the table.
        narr = re.search(r"Overall production in (\d{4}) was ([\d,]+\.?\d*)\s*ac-?ft", "\n".join(pages))
        narrative = None
        if narr:
            ny, nv = int(narr.group(1)), _f(narr.group(2))
            narrative = {"year_named": ny, "value_af": nv,
                         "agrees_with_table": (abs((nv or 0) - tot["actual"]) < 0.6) if ny == year else None,
                         "note": None if ny == year else f"the narrative names {ny}, not {year}: stale text carried forward; the table is the record"}
        for cat, r in rows.items():
            scope = "district" if r["kind"] == "total" else "aquifer"
            out.append(obs(CW, year, scope, cat, "permitted_af", r["permitted"], "permitted (district permits in force)", "Ac-Ft", src,
                           wells=r["permitted_wells"], row_kind=r["kind"]))
            out.append(obs(CW, year, scope, cat, "reported_production_af", r["actual"], "reported by permittees (metered non-exempt wells)", "Ac-Ft", src,
                           active_wells=r["active_wells"], pct_of_permitted_as_printed=r["pct"], row_kind=r["kind"]))
        # Exempt-well estimate, 2019+ layout.
        for pi, p in enumerate(pages):
            # The block ends at the footnote ("* Domestic use estimate…") or the
            # appendix pointer; the header's own asterisk ("Estimated Use*") is not an end.
            em = re.search(rf"(\d{{4}}) Exempt Well Production\s*\n(.*?)(?:\n\s*\*\s*Domestic|See Appendix)", p, re.S)
            if em and int(em.group(1)) == year:
                block = em.group(2)
                for lab in ("Edwards (BFZ)", "Trinity", "Other Aquifers", "Total"):
                    rm = re.search(rf"^\s*{re.escape(lab)}\s+({NUM}|N/A)\s*(?:ac-ft)?\s+({NUM})\s*ac-ft\s+({NUM})", block, re.M)
                    if rm:
                        esrc = _src(rec, pi + 1, f"{year} Exempt Well Production")
                        cat = "TOTAL" if lab == "Total" else ("Other aquifers" if lab == "Other Aquifers" else lab)
                        out.append(obs(CW, year, "district" if lab == "Total" else "aquifer", cat, "estimated_exempt_use_af", _f(rm.group(2)),
                                       "estimated by the District (per-capita domestic factor × registered exempt wells)", "ac-ft", esrc,
                                       exempt_wells=int(_f(rm.group(3)) or 0),
                                       reserved_af=_f(rm.group(1)) if rm.group(1) != "N/A" else None))
                break
        # Transport out of the District.
        for pi, p in enumerate(pages):
            tm = re.search(r"total\s+transport of ([\d,]+\.?\d*)\s*ac-ft\.? occurred from the Edwards BFZ aquifer and ([\d,]+\.?\d*)\s*ac-ft\.? from the\s+Trinity", p)
            if tm and f"During {year}" in p:
                tsrc = _src(rec, pi + 1, "Groundwater Transport")
                out.append(obs(CW, year, "aquifer", "Edwards (BFZ)", "transported_out_of_district_af", _f(tm.group(1)), "reported (transport permits)", "ac-ft", tsrc))
                out.append(obs(CW, year, "aquifer", "Trinity", "transported_out_of_district_af", _f(tm.group(2)), "reported (transport permits)", "ac-ft", tsrc))
                break
        docs_used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "table_page": pg,
                          "checks": checks, "narrative": narrative})
    return out, docs_used, notes


# ---------------------------------------------------------------- Coastal Plains GCD (Matagorda County)
CP = "Coastal Plains Groundwater Conservation District"
CP_USES = {"aquaculture": "Aquaculture", "commercial/indust.": "Commercial / industrial", "comm/ind.": "Commercial / industrial",
           "comm./ind.": "Commercial / industrial", "rice": "Rice", "row crop": "Row crop", "municipal": "Municipal",
           "trees": "Trees", "tree": "Trees", "tree farm": "Trees", "livestock": "Livestock", "waterfowl": "Waterfowl",
           "pasture/hay": "Pasture / hay", "turfgrass": "Turfgrass", "sugarcane": "Sugarcane", "nursery": "Nursery",
           "recreational": "Recreational", "1st crop rice": "Rice (1st crop)", "2nd crop rice": "Rice (2nd crop)"}


def _cp_text_doc(rec: dict) -> tuple[list[dict], dict | None]:
    pages = _pages(rec)
    if not pages:
        return [], None
    text = "\n".join(pages)
    lines = text.splitlines()
    ym = re.search(r"(\d{4}) (?:Water Usage|WATER USAGE)", text) or re.search(r"(\d{4})", rec.get("label") or "")
    ryear = int(ym.group(1)) if ym else None
    ocr = "ocr" in json.load(open(os.path.join(ROOT, rec["text_path"]).replace(".txt", ".meta.json"))) if os.path.exists(os.path.join(ROOT, rec["text_path"]).replace(".txt", ".meta.json")) else False
    method_note = "OCR of a landscape scan, rotated" if ocr else "text layer"
    out = []
    # The year header row and the two series rows.
    hdr = next((ln for ln in lines if len(re.findall(r"\b(19|20)\d{2}\b", ln)) >= 2 and not re.search(r"[A-Za-z]{4}", ln)), None)
    years = [int(y) for y in re.findall(r"\b((?:19|20)\d{2})\b", hdr)] if hdr else []
    perm = next((ln for ln in lines if ln.strip().lower().startswith("permitted water amount")), None)
    act = next((ln for ln in lines if re.match(r"^\s*wate?r?\s*use\s*report", ln, re.I) and "lcra" not in ln.lower()), None)
    src = _src(rec, 1, "Water Usage Report — permitted vs actual by year")
    series = {}
    if years and perm and act:
        pv = [_f(x) for x in re.findall(NUM, perm.split(":", 1)[-1])]
        av = [_f(x) for x in re.findall(NUM, re.sub(r'^.*?"[^"]*"\s*(?:water\s+)?(?:usage|use)?', "", act, flags=re.I))]
        # The columns are left-aligned under the year header; a side table
        # ("Total Permits 270") can add numbers to the RIGHT of the series, so
        # the first len(years) numbers are the series and the rest are not.
        pv, av = pv[:len(years)], av[:len(years)]
        for i, y in enumerate(years):
            if i < len(pv) and pv[i] is not None:
                out.append(obs(CP, y, "district", "TOTAL", "permitted_af", pv[i], "permitted (district permits in force)", "acre-feet", src,
                               stated_in_report_year=ryear, extraction=method_note))
            if i < len(av) and av[i] is not None:
                out.append(obs(CP, y, "district", "TOTAL", "reported_production_af", av[i], "reported by permittees (water use reports)", "acre-feet", src,
                               stated_in_report_year=ryear, extraction=method_note))
            series[y] = (pv[i] if i < len(pv) else None, av[i] if i < len(av) else None)
    # Actual vs permitted by use for the report year (two-table layout, 2009 onward).
    uses = []
    for ln in lines:
        um = re.match(rf"^\s*([A-Za-z][A-Za-z ./1-2]*?)\s+({NUM})\s+({NUM})%\s+([A-Za-z][A-Za-z ./1-2]*?)\s+({NUM})\s+({NUM})\s+({NUM})%", ln)
        if um:
            name = um.group(1).strip().lower()
            cat = CP_USES.get(name, um.group(1).strip())
            uses.append((cat, _f(um.group(2)), _f(um.group(6))))
    usrc = _src(rec, 1, "Comparison of Actual vs Permitted, by use")
    for cat, actual, permitted in uses:
        out.append(obs(CP, ryear, "use", cat, "reported_production_af", actual, "reported by permittees (water use reports)", "acre-feet", usrc, extraction=method_note))
        if permitted is not None:
            out.append(obs(CP, ryear, "use", cat, "permitted_af", permitted, "permitted (district permits in force)", "acre-feet", usrc, extraction=method_note))
    mag = re.search(r"MAG\s+([\d,]+)", text)
    used = {"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "report_year": ryear, "years_restated": years,
            "uses_read": len(uses), "extraction": method_note,
            "mag_af_as_printed": _f(mag.group(1)) if mag else None,
            "checks": {}}
    if uses and ryear in series and series[ryear][1] is not None:
        used["checks"]["uses_sum_to_actual_af"] = round(sum(a for _, a, _ in uses) - series[ryear][1], 2)
        ps = [p for _, _, p in uses if p is not None]
        if ps and series[ryear][0] is not None:
            used["checks"]["use_permits_sum_to_permitted_af"] = round(sum(ps) - series[ryear][0], 2)
    return out, used


def _cp_xlsx_2022(rec: dict, path: str) -> tuple[list[dict], dict]:
    import openpyxl
    ws = openpyxl.load_workbook(path, data_only=True)["Sheet1"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    src = dict(_src(rec, None, "Sheet1 — permitted vs actual by year"), file="2022-Water-usage-report.xlsx")
    out, years = [], []
    for r in rows[:6]:
        if r and any(isinstance(v, (int, float)) and 2000 <= v <= 2030 for v in r):
            years = [int(v) for v in r if isinstance(v, (int, float)) and 2000 <= v <= 2030]
            break
    perm = next((r for r in rows if r and str(r[0] or "").lower().startswith("permitted")), None)
    act = next((r for r in rows if r and str(r[0] or "").lower().startswith("wate")), None)
    if years and perm and act:
        pv = [v for v in perm[3:3 + len(years)]]
        av = [v for v in act[3:3 + len(years)]]
        for y, p, a in zip(years, pv, av):
            if isinstance(p, (int, float)):
                out.append(obs(CP, y, "district", "TOTAL", "permitted_af", float(p), "permitted (district permits in force)", "acre-feet", src, stated_in_report_year=2022, extraction="workbook"))
            if isinstance(a, (int, float)):
                out.append(obs(CP, y, "district", "TOTAL", "reported_production_af", float(a), "reported by permittees (water use reports)", "acre-feet", src, stated_in_report_year=2022, extraction="workbook"))
    usrc = dict(_src(rec, None, "Sheet1 — Comparison of Actual Vs Permitted, by use"), file="2022-Water-usage-report.xlsx")
    n = 0
    for r in rows:
        if r and isinstance(r[0], str) and r[0].strip().lower() in CP_USES and isinstance(r[2], (int, float)) and len(r) > 8 and isinstance(r[7], (int, float)):
            cat = CP_USES[r[0].strip().lower()]
            out.append(obs(CP, 2022, "use", cat, "reported_production_af", float(r[7]), "reported by permittees (water use reports)", "acre-feet", usrc, extraction="workbook"))
            if isinstance(r[8], (int, float)):
                out.append(obs(CP, 2022, "use", cat, "permitted_af", float(r[8]), "permitted (district permits in force)", "acre-feet", usrc, extraction="workbook"))
            n += 1
    mag = next((r[8] for r in rows if r and str(r[7] or "").strip() == "MAG"), None)
    tp23 = next((r[12] for r in rows if r and len(r) > 12 and str(r[11] or "").strip().startswith("Amount 2023")), None)
    return out, {"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "report_year": 2022, "years_restated": years, "uses_read": n,
                 "extraction": "workbook", "mag_af_as_printed": mag, "total_permit_amount_2023_as_printed": tp23, "checks": {}}


CP23_CODES = {"aqua": "Aquaculture", "comm": "Commercial / industrial", "hay": "Pasture / hay", "mun": "Municipal", "rice": "Rice",
              "rice 2": "Rice (2nd crop)", "row": "Row crop", "tree": "Trees", "turf": "Turfgrass", "waterfowl": "Waterfowl"}


def _cp_xlsx_2023(rec: dict, path: str) -> tuple[list[dict], dict]:
    """The 2023 workbook lists permits by use code with acres and acre-feet.
    Only the use SUBTOTALS the sheet itself carries (a blank-code row after
    each block) and its grand total are read; no per-permit row is kept."""
    import openpyxl
    ws = openpyxl.load_workbook(path, data_only=True)["Sheet1"]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    src = dict(_src(rec, None, "Sheet1 — permits by use code; the sheet's own subtotals"), file="2023-water-usage.xlsx")
    out, block, subtotals = [], None, {}
    per_permit_rows = 0
    for r in rows:
        code = (str(r[0]).strip().lower() if r and r[0] is not None else "")
        vol = r[2] if r and len(r) > 2 else None
        if code:
            block = CP23_CODES.get(code, code)
            per_permit_rows += 1
        elif block and isinstance(vol, (int, float)):
            subtotals[block] = subtotals.get(block, 0.0) + float(vol)
            block = None
    # The sheet's own summary column (F): eight unlabelled use totals and, below
    # them, the grand total. The block subtotals in column C match five of the
    # eight to the acre-foot; three do not (the blocks this reader sees are
    # shorter than the sheet's own reckoning), so those three uses are NOT
    # stored per use — the sheet's cell is unlabelled and a guess would be a
    # label the source never wrote.
    fcol = [float(r[5]) for r in rows if r and len(r) > 5 and isinstance(r[5], (int, float))]
    grand = max(fcol) if fcol else None
    summary_cells = [v for v in fcol if v != grand]
    matched, unmatched = {}, {}
    for cat, v in subtotals.items():
        if any(abs(v - c) < 0.01 for c in summary_cells):
            matched[cat] = round(v, 3)
        else:
            unmatched[cat] = round(v, 3)
    for cat, v in matched.items():
        out.append(obs(CP, 2023, "use", cat, "reported_production_af", v, "reported by permittees (water use reports)", "acre-feet", src,
                       extraction="workbook subtotal row, equal to one of the sheet's own summary cells"))
    if grand is not None:
        out.append(obs(CP, 2023, "district", "TOTAL", "reported_production_af", float(grand), "reported by permittees (water use reports)", "acre-feet", src,
                       extraction="workbook grand total cell (the sum of the sheet's summary column)"))
    used = {"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "report_year": 2023, "years_restated": [2023],
            "uses_read": len(matched), "extraction": "workbook", "per_permit_rows_seen_and_not_kept": per_permit_rows,
            "uses_not_stored_because_the_block_subtotal_differs_from_the_sheets_summary": unmatched,
            "checks": {"summary_cells_sum_to_grand_total_af": round(sum(summary_cells) - grand, 2) if grand else None,
                       "matched_use_subtotals_af": round(sum(matched.values()), 3)}}
    return out, used


def read_coastal_plains() -> tuple[list[dict], list[dict], list[str]]:
    out, used, notes = [], [], []
    d = os.path.join(RAW, "coastal_plains_groundwater_conservation_district")
    for rec in _docs(CP):
        if rec["url"].lower().endswith(".xlsx"):
            path = os.path.join(d, "2022_water_usage.xlsx" if "2022" in rec["url"] else "2023_water_usage.xlsx")
            if not os.path.exists(path):
                notes.append(f"{rec['label']}: workbook not on disk")
                continue
            o, u = (_cp_xlsx_2022 if "2022" in rec["url"] else _cp_xlsx_2023)(rec, path)
        else:
            o, u = _cp_text_doc(rec)
            if not u:
                notes.append(f"{rec['label']}: no text")
                continue
            if not o:
                notes.append(f"{rec['label']}: layout not read ({u.get('extraction')})")
        out.extend(o)
        if u:
            used.append(u)
    return out, used, notes



# ---------------------------------------------------------------- Panola County GCD
PAN = "Panola County Groundwater Conservation District"
GAL_PER_AF = 325851.0


def read_panola() -> tuple[list[dict], list[dict], list[str]]:
    """One sentence a year: 'The reported total production for all permitted
    water wells in YEAR was G gallons or A acre-feet' (wording drifts by
    year); and, where printed, the total the District has permitted out."""
    out, used, notes = [], [], []
    for rec in _docs(PAN):
        pages = _pages(rec)
        if not pages:
            notes.append(f"{rec['label']}: no text ({rec.get('finding')})")
            continue
        text = " ".join(" ".join(pages).split())
        m = (re.search(r"(?:reported )?total (?:actual )?(?:reported )?(?:production|use)(?: for all permitted water wells)?(?: (?:in|by|for))? (\d{4}) was ([\d,]{7,}) gallons(?:\s*(?:or|\()\s*([\d,]+)\s*(?:acre[- ]?feet|feet)?)?", text, re.I)
             or re.search(r"total actual reported use was ([\d,]{7,}) gallons \(([\d,]+) feet\) for (\d{4})", text, re.I))
        if not m:
            notes.append(f"{rec['label']}: no annual-production sentence in the text layer")
            continue
        if m.re.pattern.startswith("total actual"):
            gal, af_printed, year = _fx(m.group(1)), _f(m.group(2)), int(m.group(3))
        else:
            year, gal, af_printed = int(m.group(1)), _fx(m.group(2)), _f(m.group(3)) if m.group(3) else None
        pg = next((pi + 1 for pi, pp in enumerate(pages) if m.group(0)[:40] in " ".join(pp.split())), None)
        src = _src(rec, pg, "Summary of Actions — reported total production sentence")
        af = round(gal / GAL_PER_AF, 1)
        # "in 2014" and "by 2014" are not the same claim; the sentence's own
        # preposition is kept so a cumulative reading is not passed off as a year.
        prep = re.search(r"\b(in|by|for)\s+" + str(year), m.group(0))
        how = " — read by OCR from a scan" if rec.get("ocr") else ""
        out.append(obs(PAN, year, "district", "TOTAL", "reported_production_af", af, "reported by permittees (production reports)" + how, "gallons, converted", src,
                       gallons_as_printed=gal, acre_feet_as_printed=af_printed, sentence_preposition=prep.group(1) if prep else None,
                       wording_note=("the sentence reads 'by " + str(year) + "', not 'in'; the figure is several times its neighbours and may be cumulative or "
                                     "mis-stated — kept as printed, flagged") if prep and prep.group(1) == "by" else None))
        pm = re.search(r"permitted out a total of ([\d,]{7,}) gallons or ([\d,]+) acre[- ]?feet", text, re.I) or \
             re.search(r"total actual permitted use was ([\d,]{7,}) gallons \(([\d,]+) acre[- ]?feet\) for (\d{4})", text, re.I)
        if pm:
            out.append(obs(PAN, year, "district", "TOTAL", "permitted_af", round(_fx(pm.group(1)) / GAL_PER_AF, 1), "permitted (district permits in force)" + how, "gallons, converted", src,
                           gallons_as_printed=_fx(pm.group(1)), acre_feet_as_printed=_f(pm.group(2))))
        used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "page": pg,
                     "checks": {"printed_af_vs_converted_af": round((af_printed or af) - af, 1) if af_printed else None}})
    return out, used, notes


# ---------------------------------------------------------------- Prairielands GCD
PRA = "Prairielands Groundwater Conservation District"


def read_prairielands() -> tuple[list[dict], list[dict], list[str]]:
    """'In YEAR, non-exempt wells in the District reported groundwater use of
    G gallons', and from 2023 a chart legend 'YEAR Non-Exempt Permitted
    Production: Production: P gallons R' whose second figure must equal the
    sentence's — the check that the first is the permitted total."""
    out, used, notes = [], [], []
    for rec in _docs(PRA):
        pages = _pages(rec)
        if not pages:
            continue
        text = " ".join(" ".join(pages).split())
        m = re.search(r"In (\d{4}), non-exempt wells in the District reported groundwater use of ([\d,]{9,}) gallons", text)
        if not m:
            notes.append(f"{rec['label']}: no reported-use sentence")
            continue
        year, gal = int(m.group(1)), _fx(m.group(2))
        pg = next((pi + 1 for pi, pp in enumerate(pages) if f"In {year}, non-exempt wells" in " ".join(pp.split())), None)
        src = _src(rec, pg, "reported groundwater use sentence (non-exempt wells)")
        out.append(obs(PRA, year, "district", "TOTAL", "reported_production_af", round(gal / GAL_PER_AF, 1), "reported by permittees (non-exempt wells)", "gallons, converted", src, gallons_as_printed=gal))
        checks = {}
        pm = re.search(rf"{year} Non-Exempt Permitted Production:?\s*Production:?\s*([\d,]{{9,}}) gallons\s*([\d,]{{9,}})", text)
        if pm:
            checks["legend_second_figure_equals_reported_gallons"] = (_f(pm.group(2)) == gal)
            if checks["legend_second_figure_equals_reported_gallons"]:
                out.append(obs(PRA, year, "district", "TOTAL", "permitted_af", round(_fx(pm.group(1)) / GAL_PER_AF, 1), "permitted (non-exempt permits in force)", "gallons, converted",
                               _src(rec, pg, "Non-Exempt Permitted Production vs Production (chart legend)"), gallons_as_printed=_fx(pm.group(1))))
        used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "page": pg, "checks": checks})
    return out, used, notes


# ---------------------------------------------------------------- Evergreen UWCD
EVG = "Evergreen Underground Water Conservation District"


def read_evergreen() -> tuple[list[dict], list[dict], list[str]]:
    """'A total of X ac-ft of groundwater production was reported' for the
    reporting period, with the share of permits that reported (partial
    reporting, stated); the district-wide permitted total and its exempt-well
    estimate where the report prints them; and the public-supply subset
    (permitted / produced) as a USE-scope figure, never the district total."""
    out, used, notes = [], [], []
    for rec in _docs(EVG):
        pages = _pages(rec)
        if not pages:
            continue
        ym = re.search(r"(\d{4})", rec.get("label") or "")
        year = int(ym.group(1)) if ym else None
        text = " ".join(" ".join(pages).split())
        got = False
        m = re.search(r"For the (\d{4}) reporting period, ([\d.]+)% of annual reporting permits submitted reports(?:, with ([\d.]+)% submitting water flow meter readings)?\. A total of ([\d,]+) ac-ft of groundwater production was reported", text)
        if m:
            y = int(m.group(1))
            pg = next((pi + 1 for pi, pp in enumerate(pages) if "of groundwater production was reported" in " ".join(pp.split())), None)
            out.append(obs(EVG, y, "district", "TOTAL", "reported_production_af", _f(m.group(4)), "reported by permittees (partial: the share of permits that reported is stated)", "ac-ft",
                           _src(rec, pg, "annual reporting summary"), period="reporting period (the District's, as stated)",
                           permits_reporting_pct=_f(m.group(2)), permits_with_meter_readings_pct=_f(m.group(3)) if m.group(3) else None))
            got = True
        pm = re.search(r"Permitted Production= ([\d,]+) ac-ft/yr Active Exempt Wells = ([\d,]+) ac-ft/yr", text)
        if pm and year:
            pg = next((pi + 1 for pi, pp in enumerate(pages) if "Permitted Production=" in " ".join(pp.split())), None)
            out.append(obs(EVG, year, "district", "TOTAL", "permitted_af", _f(pm.group(1)), "permitted (district permits in force)", "ac-ft/yr", _src(rec, pg, "well inventory summary")))
            out.append(obs(EVG, year, "district", "TOTAL", "estimated_exempt_use_af", _f(pm.group(2)), "estimated by the District (active exempt wells)", "ac-ft/yr", _src(rec, pg, "well inventory summary")))
            got = True
        ps = re.search(r"([\d,]+) ac-ft/yr Permitted \((\d+) Permits\) • ([\d,]+) ac-ft Produced in (\d{4})", text)
        if ps:
            y = int(ps.group(4))
            pg = next((pi + 1 for pi, pp in enumerate(pages) if "Produced in" in " ".join(pp.split())), None)
            src = _src(rec, pg, "public water supply permits summary")
            out.append(obs(EVG, y, "use", "Public water supply", "permitted_af", _f(ps.group(1)), "permitted (public-supply permits)", "ac-ft/yr", src, permits=int(ps.group(2))))
            out.append(obs(EVG, y, "use", "Public water supply", "reported_production_af", _f(ps.group(3)), "reported by permittees (public-supply permits)", "ac-ft", src))
            got = True
        if got:
            used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "checks": {}})
        else:
            notes.append(f"{rec['label']}: no district production statement in the text layer")
    return out, used, notes


# ---------------------------------------------------------------- Panhandle GCD
PGCD = "Panhandle Groundwater Conservation District"
PGCD_HYDRO_METHOD = "reported by the District (its District Hydrogeologic Report's production tables; the District says its annual review of production is based on annual flow meter data records)"
PGCD_HYDRO_PERIOD = "the report's year (annual production 2020 through 2024 as the District prints it; calendar basis of the meter readings not stated)"


def read_panhandle() -> tuple[list[dict], list[dict], list[str]]:
    """Performance standard 1.1 A, 'Quantify Permitted Pumping Volumes based on
    Flow Meter Readings of Individual Contiguous Acreage Tracts': the one
    report that prints the volume (FY 2018–2019) is read; the others print
    'Reported to the Board' and no figure, and are listed as such. Then the
    District's 2025 District Hydrogeologic Report (pgcd_hydro), which prints
    production BY COUNTY AND AQUIFER — Ogallala and Dockum, 2020–2024 — with a
    District Total row per aquifer: county rows under scope 'county' with the
    aquifer, the aquifer totals under scope 'district' with the aquifer (never
    summed into a district total the report does not print), a '-' cell a
    county without a figure, not a zero."""
    out, used, notes = [], [], []
    for rec in _docs(PGCD):
        pages = _pages(rec)
        if not pages:
            continue
        hit = None
        for pi, p in enumerate(pages):
            m = re.search(r"1\.1\s*A.{0,200}?([\d,]{5,})\s*(Acre[- ]?Feet)", p, re.S | re.I)
            if m and "Flow Meter" in p:
                hit = (pi + 1, _f(m.group(1)))
                break
        ym = re.search(r"(\d{4})", rec.get("label") or "")
        year = int(ym.group(1)) if ym else None
        if not hit:
            notes.append(f"{rec['label']}: performance standard 1.1 A prints no volume ('Reported to the Board')")
            continue
        pg, v = hit
        out.append(obs(PGCD, year, "district", "TOTAL", "reported_production_af", v, "metered (flow meter readings of contiguous acreage tracts, as the District quantified them)", "Acre-Feet",
                       _src(rec, pg, "Management Objective 1.1, Performance Standard 1.1 A"),
                       period="the annual report's reporting year (fiscal year ending in the report year; calendar basis of the meter readings not stated)"))
        used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "page": pg, "checks": {}})
    import pgcd_hydro  # noqa: PLC0415
    for rep in pgcd_hydro.read_all():
        r = rep["report"]
        base = {"url": rep["url"], "title": rep["label"], "doc_id": None, "sha256": rep["sha256"], "pdf_created": None, "retrieved": rep["retrieved"],
                "linked_from": rep["linked_from"], "linked_as": rep["linked_as"]}
        read_here = []
        for key in ("production_ogallala", "production_dockum"):
            t = r["tables"].get(key)
            if not t:
                notes.append(f"{rep['label']}: {key.replace('_', ' ')} table not read ({'; '.join(n for n in r['notes'] if n.startswith(key)) or 'no title'})")
                continue
            src = {**base, "page": t["page"], "table": t["title_as_printed"]}
            for county, byyear in t["rows"].items():
                for y, v in byyear.items():
                    if v is None:
                        continue
                    out.append(obs(PGCD, y, "county", county, "reported_production_af", v, PGCD_HYDRO_METHOD, t["unit_as_printed"], src, period=PGCD_HYDRO_PERIOD,
                                   aquifer=t["aquifer"], row_kind="county", stated_in_report_year=rep["report_year"]))
            for y, v in (t["district_total"] or {}).items():
                if v is not None:
                    out.append(obs(PGCD, y, "district", "TOTAL", "reported_production_af", v, PGCD_HYDRO_METHOD, t["unit_as_printed"], src, period=PGCD_HYDRO_PERIOD,
                                   aquifer=t["aquifer"], row_kind="aquifer total", stated_in_report_year=rep["report_year"]))
            read_here.append(f"{t['title_as_printed'].split(' in the District')[0]} ({t['years'][0]}–{t['years'][-1]}, {len(t['rows'])} county rows, page {t['page']})")
            for c, ys in (t.get("dashes") or {}).items():
                notes.append(f"{rep['label']}: {c} County is printed '-' for {ys[0]}–{ys[-1]} in the {t['aquifer']} production table (no figure, not a zero)")
        used.append({"label": rep["label"], "url": rep["url"], "doc_id": None, "year": rep["report_year"], "sha256": rep["sha256"], "pages": rep["pages"], "bytes": rep["bytes"],
                     "linked_from": rep["linked_from"], "linked_as": rep["linked_as"], "tables_read": read_here,
                     "checks": {k: v for k, v in r["checks"].items() if k.startswith("production")}})
    notes.append("the 2025 District Hydrogeologic Report prints production BY COUNTY AND AQUIFER (Ogallala, Dockum) for 2020–2024, each with a District Total row; "
                 "a county row is the District's part of that county; the two aquifer totals are carried apart and never summed into a district total the report does not print (the Blaine is not tabulated)")
    return out, used, notes

# ---------------------------------------------------------------- Reeves County GCD (Reeves County): permit approvals, not production
RV = "Reeves County Groundwater Conservation District"


def read_reeves() -> tuple[list[dict], list[dict], list[str]]:
    """The Annual Report's Goal 1 summary "from the RCGCD database": how many
    applications were approved in the year and the acre-feet ALLOTTED under
    them (historic-use applications, operating production permits), and how
    many wells were registered. These are volumes granted under that year's
    approvals — a separately labelled ALLOCATION measure (permits_approved_af),
    not the register's permitted total, not pumping, and not water available
    to anyone. The report prints no production figure. The well registrations
    are kept as a note on the year's observation, with exempt and non-exempt
    apart."""
    out, used, notes = [], [], []
    for rec in _docs(RV):
        pages = _pages(rec)
        if not pages:
            continue
        whole = "\f".join(pages)
        m = re.search(r"(\d{4})\s+Information\s+from\s+RCGCD\s+database:\s*(.{0,600}?)(?:\n\s*Goal\s+2|\Z)", whole, re.S | re.I)
        if not m:
            notes.append(f"{rec['label']}: no 'Information from RCGCD database' summary found")
            continue
        year, block = int(m.group(1)), m.group(2)
        pg = next((i + 1 for i, p in enumerate(pages) if "Information from RCGCD database" in p), None)
        hist = re.search(r"(\d+)\s+applications?\s+for\s+historic\s+use\s+were\s+submitted\s+and\s+approved\.?\s*([\d,]+)\s*AF\s+allotted", block, re.I)
        oper = re.search(r"(\d+)\s+operating\s+production\s+permits?\s+were\s+submitted\s+and\s+approved\.?\s*([\d,]+)\s*AF\s+allotted", block, re.I)
        drill = re.search(r"(\d+)\s+applications?\s+for\s+drilling\s+permits?\s+were\s+submitted\s+and\s+approved", block, re.I)
        reg = re.search(r"(\d+)\s+wells\s+were\s+registered\s+in\s+(\d{4}):\s*(\d+)\s+Exempt\s+(\d+)\s+Non-?exempt", whole, re.I)
        if not (hist or oper):
            notes.append(f"{rec['label']}: the {year} summary prints no allotted volume")
            continue
        src = _src(rec, pg, f"Goal 1, Performance Standard 1.2: '{year} Information from RCGCD database'")
        method = "approved by the District's Board in the year, as the Annual Report summarises its database — acre-feet ALLOTTED under that year's new approvals"
        parts = []
        if hist:
            parts.append((f"historic use applications approved ({int(hist.group(1))})", _f(hist.group(2)), int(hist.group(1))))
        if oper:
            parts.append((f"operating production permits approved ({int(oper.group(1))})", _f(oper.group(2)), int(oper.group(1))))
        for cat, v, n in parts:
            out.append(obs(RV, year, "permit type", cat, "permits_approved_af", v, method, "AF (as printed: 'AF allotted')", src, permits=n, row_kind="allocation"))
        total = round(sum(v for _, v, _ in parts), 2)
        extra = {"permits": sum(n for _, _, n in parts), "row_kind": "allocation",
                 "drilling_permits_approved": int(drill.group(1)) if drill else None,
                 "is_not": "volumes allotted under approvals made in the year — not the register's permitted total, not pumping, and not water available to anyone"}
        if reg:
            extra["wells_registered"] = {"year": int(reg.group(2)), "total": int(reg.group(1)), "exempt": int(reg.group(3)), "non_exempt": int(reg.group(4))}
        out.append(obs(RV, year, "district", "TOTAL", "permits_approved_af", total, method, "AF (as printed: 'AF allotted')", src, **extra))
        used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "page": pg,
                     "checks": {"total_is_the_sum_of_the_printed_parts": True, "production_figure_printed": False}})
        notes.append(f"{rec['label']}: prints permit approvals and well registrations, no production figure; the approvals are stored as permits_approved_af, an allocation measure")
    return out, used, notes


# ---------------------------------------------------------------- assembly
# ---------------------------------------------------------------- Middle Pecos GCD (Pecos County): the District's public dashboard
MP = "Middle Pecos Groundwater Conservation District"
MP_DASH = "https://mpgcd.halff.com/Production/GetProduction"
MP_ZONE = "https://mpgcd.halff.com/Production/GetManagementZoneProduction"
MP_RAW = os.path.join(ROOT, "data", "water", "raw", "production_reports", "middle_pecos_groundwater_conservation_district")
GAL_PER_AF = 325851.0


def read_middle_pecos() -> tuple[list[dict], list[dict], list[str]]:
    """The District's own production dashboard (mpgcd.halff.com, public, no
    login): one row per permittee report — year, month, gallons, acre-feet,
    aquifer, well use, county (and management zone on the second route) —
    summed here to district totals and to the District's own aquifer, use and
    zone breakdowns. Per-report rows are quasi-identifiers (an irrigation
    report of 22,387 acre-feet is one farm) and are not kept. The 2021 Annual
    Manager's Report prints the dashboard's annual totals for 2007–2020 as
    they stood then; where the dashboard's sum today differs, the report's
    figure is kept beside it as the earlier statement (a late report revises
    a year). Gallons and acre-feet are checked against each other row by row.
    """
    out, docs_used, notes = [], [], []
    p = os.path.join(MP_RAW, "dashboard_GetProduction.json")
    pz = os.path.join(MP_RAW, "dashboard_GetManagementZoneProduction.json")
    if not os.path.exists(p):
        notes.append("Middle Pecos: dashboard cache absent (data/water/raw/…/dashboard_GetProduction.json); fetch it first")
        return out, docs_used, notes
    with open(p, encoding="utf-8") as fh:
        rows = json.load(fh)["data"]
    retrieved = _dt.date.fromtimestamp(os.path.getmtime(p)).isoformat()
    src = {"url": MP_DASH, "title": "Middle Pecos GCD Production Explorer (public dashboard, GetProduction route)", "doc_id": "mpgcd-dashboard",
           "sha256": None, "pdf_created": None, "page": None, "table": "rows summed by year, aquifer and well use", "retrieved": retrieved}
    bad = sum(1 for r in rows if r.get("Gallons") and r.get("AcreFeet") and abs(r["Gallons"] / GAL_PER_AF - r["AcreFeet"]) > max(0.5, 0.002 * r["AcreFeet"]))
    monthly = sum(1 for r in rows if r.get("Month") != 12)
    by_year: dict[int, float] = {}
    by_aq: dict[tuple, float] = {}
    by_use: dict[tuple, float] = {}
    for r in rows:
        y, af = int(r["Year"]), float(r.get("AcreFeet") or 0)
        by_year[y] = by_year.get(y, 0) + af
        by_aq[(y, r.get("Aquifer") or "Unknown")] = by_aq.get((y, r.get("Aquifer") or "Unknown"), 0) + af
        by_use[(y, r.get("WellUse") or "Unknown")] = by_use.get((y, r.get("WellUse") or "Unknown"), 0) + af
    this_year = _dt.date.today().year
    method = "reported by permittees to the District (annual well reports summed; per-report rows not kept)"
    stated = int(retrieved[:4])  # the dashboard is the District's current statement; a printed report is an earlier one
    for y, v in sorted(by_year.items()):
        extra: dict = {"reports_summed": sum(1 for r in rows if int(r["Year"]) == y), "stated_in_report_year": stated}
        if y >= this_year:
            extra["partial_year"] = f"{y} is the current year at retrieval ({retrieved}); reports are still arriving"
        out.append(obs(MP, y, "district", "TOTAL", "reported_production_af", round(v, 2), method, "AcreFeet (Gallons beside)", src, **extra))
    for (y, aq), v in sorted(by_aq.items()):
        out.append(obs(MP, y, "aquifer", aq, "reported_production_af", round(v, 2), method, "AcreFeet (Gallons beside)", src, stated_in_report_year=stated))
    for (y, use), v in sorted(by_use.items()):
        out.append(obs(MP, y, "use", use, "reported_production_af", round(v, 2), method, "AcreFeet (Gallons beside)", src, stated_in_report_year=stated))
    checks = {"rows": len(rows), "rows_where_gallons_and_acre_feet_disagree": bad, "rows_dated_to_a_month_other_than_december": monthly,
              "aquifer_subtotals_sum_to_year_af": round(max(abs(sum(v for (yy, _), v in by_aq.items() if yy == y) - by_year[y]) for y in by_year), 3),
              "use_subtotals_sum_to_year_af": round(max(abs(sum(v for (yy, _), v in by_use.items() if yy == y) - by_year[y]) for y in by_year), 3)}
    if os.path.exists(pz):
        with open(pz, encoding="utf-8") as fh:
            zrows = json.load(fh)["data"]
        by_zone: dict[tuple, float] = {}
        for r in zrows:
            k = (int(r["Year"]), r.get("ManagementZone"))
            by_zone[k] = by_zone.get(k, 0) + float(r.get("AcreFeet") or 0)
        zsrc = dict(src, url=MP_ZONE, title="Middle Pecos GCD Production Explorer (public dashboard, GetManagementZoneProduction route)",
                    table="rows summed by year and management zone")
        for (y, z), v in sorted(by_zone.items(), key=lambda t: (t[0][0], str(t[0][1]))):
            out.append(obs(MP, y, "management zone", f"Management Zone {z}" if z is not None else "zone not stated", "reported_production_af", round(v, 2),
                           method, "AcreFeet (Gallons beside)", zsrc, stated_in_report_year=stated,
                           note="the zone route carries fewer reports than the production route (rows without a zone are absent from it), so zone figures do not sum to the district total"))
        zy = {y: sum(v for (yy, _), v in by_zone.items() if yy == y) for y in by_year}
        checks["zone_route_year_totals_vs_production_route_af"] = {y: round(zy.get(y, 0) - by_year[y], 2) for y in by_year if abs(zy.get(y, 0) - by_year[y]) > 0.5}
    docs_used.append({"label": src["title"], "url": MP_DASH, "doc_id": "mpgcd-dashboard", "year": None, "table_page": None, "checks": checks,
                      "narrative": None, "years": sorted(by_year)})
    # The 2021 Annual Manager's Report prints the annual totals 2007–2020 as they stood in early 2022 (OCR'd scan).
    for rec in _docs(MP):
        if "2021" not in (rec.get("label") or ""):
            continue
        pages = _pages(rec)
        for pi, pg in enumerate(pages):
            m = re.search(r"Pecos\s+((?:[\d,]+\.\d{2}\s+){5,})", pg)
            hdr = re.findall(r"[»>]\s*(20\d{2})", pg)
            if m and hdr:
                vals = [_f(x) or 0.0 for x in m.group(1).split()]
                yrs = [int(h) for h in hdr][:len(vals)]
                psrc = _src(rec, pi + 1, "Annual groundwater production (the dashboard's chart as printed)")
                how = " — read by OCR from a scan" if rec.get("ocr") else ""
                pub = int((rec.get("creationdate") or "2022")[-8:-4]) if rec.get("creationdate") else 2022
                for y, v in zip(yrs, vals):
                    out.append(obs(MP, y, "district", "TOTAL", "reported_production_af", v,
                                   "reported by permittees to the District, as the 2021 Annual Report printed the dashboard's total" + how,
                                   "unit not printed on the page (the dashboard's AcreFeet field)", psrc, stated_in_report_year=pub))
                docs_used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": 2021, "table_page": pi + 1,
                                  "checks": {"years_printed": yrs, "agree_with_dashboard_today_within_1af": [y for y, v in zip(yrs, vals) if abs(v - by_year.get(y, 0)) <= 1.0],
                                             "differ_from_dashboard_today": {y: round(by_year.get(y, 0) - v, 2) for y, v in zip(yrs, vals) if abs(v - by_year.get(y, 0)) > 1.0}},
                                  "narrative": None, "ocr": (rec.get("ocr") or {}).get("method")})
                break
    return out, docs_used, notes


# ---------------------------------------------------------------- Northern Trinity GCD (Tarrant, Parker, Hood, Montague)
NT = "Northern Trinity Groundwater Conservation District"


def read_northern_trinity() -> tuple[list[dict], list[dict], list[str]]:
    """The Annual Report's Groundwater Volume Report paragraph: the two
    semi-annual reporting totals in gallons and the year's total "which is
    approximately N acre-feet" — reported by metered non-exempt wells. The
    2024 report is a scan read by OCR; the District's "Water Production
    Report" documents are the reporting FORMS and carry no total. Checks:
    the halves sum to the total, and the total converted at 325,851 gal/af
    rounds to the printed acre-feet."""
    out, docs_used, notes = [], [], []
    for rec in _docs(NT):
        pages = _pages(rec)
        if not pages:
            continue
        whole = "\n".join(pages)
        # OCR noise sits between the words ("total re Fs\nreported", "3,667,024,637 kag =\ngallons"): the anchors are the phrase,
        # the year, a nine-plus-digit gallons figure and the acre-feet the District itself converts it to.
        m = re.search(r"(?is)pumping\s+volume\s+for\s+(\d{4})\s+is\s+([\d,]{9,})\D{0,20}gallons.{0,80}?approximately\s+([\d,]+)\s+acre-?feet", whole)
        if not m:
            continue
        year, gal, af = int(m.group(1)), _fx(m.group(2)), _fx(m.group(3))
        pg = whole[:m.start()].count("\f") + 1 if "\f" in whole else next((i + 1 for i, p in enumerate(pages) if "reported pumping volume" in p.lower()), None)
        h1 = re.search(r"(?is)semi-?\s*annual\s*1\s+\d{4}\s+reporting\s+totaled\s+([\d,]{9,})\s+gallons", whole)
        h2 = re.search(r"(?is)semi-?\s*\w?\s*annual\s*2\s+totaled\s+([\d,]{9,})\s+gallons", whole)
        checks = {"gallons_at_325851_per_af_vs_printed_af": round(gal / GAL_PER_AF - af, 1)}
        if h1 and h2:
            checks["semi_annual_halves_sum_to_total_gallons"] = round(_fx(h1.group(1)) + _fx(h2.group(1)) - gal)
        how = " — read by OCR from a scan" if rec.get("ocr") else ""
        src = _src(rec, pg, "Groundwater Volume Report (A.2 performance standard paragraph)")
        out.append(obs(NT, year, "district", "TOTAL", "reported_production_af", af, "reported by permittees (metered non-exempt wells, two semi-annual reports)" + how,
                       "gallons, with the District's own acre-feet conversion", src, gallons_as_printed=gal, stated_in_report_year=year + 1))
        docs_used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "table_page": pg, "checks": checks,
                          "narrative": None, "ocr": (rec.get("ocr") or {}).get("method")})
    forms = [r["label"] for r in _docs(NT) if "Production Report" in (r.get("label") or "")]
    if forms:
        notes.append(f"{len(forms)} 'Water Production Report' documents are the District's reporting forms and print no total")
    return out, docs_used, notes


COUNTIES = {CW: ["Bell"], CP: ["Matagorda"], MP: ["Pecos"], NT: ["Tarrant", "Parker", "Hood", "Montague"], PAN: ["Panola"], PRA: ["Ellis", "Hill", "Johnson", "Somervell"], RV: ["Reeves"],
            EVG: ["Atascosa", "Frio", "Karnes", "Wilson"], PGCD: ["Armstrong", "Carson", "Donley", "Gray", "Hutchinson", "Potter", "Roberts", "Wheeler"]}
COUNTY_NOTE = {n: ("the District is one county, so a district total is also that county's district-regulated total — it is still not the county's "
                   "pumping (exempt wells are estimated or excluded, and the county may hold other authorities)" if len(c) == 1 else
                   f"the District spans {len(c)} counties and publishes district totals only; nothing here is split by county")
               for n, c in COUNTIES.items()}
COUNTY_NOTE[PGCD] = ("the District spans 8 counties (all of Carson, Donley, Gray, Roberts and Wheeler and parts of Armstrong, Potter and Hutchinson by its own boundary); its annual reports print "
                     "district totals only, and its 2025 District Hydrogeologic Report prints production BY COUNTY AND AQUIFER (Ogallala, Dockum) for 2020–2024 — a county row is the "
                     "District's part of that county, not the county's whole, and not any parcel's share; an aquifer's District Total is that aquifer's, not the District's whole")
# ---------------------------------------------------------------- Headwaters GCD (Kerr County): the chart of permits, permitted and pumped, and the annual groundwater report
HW = "Headwaters Groundwater Conservation District"
AF_PER_GALLON = 1.0 / 325851.0


def _hw_src(rec: dict, title: str, table: str) -> dict:
    """The source record with the document's own title in place of the website's link text ('Download the … here.')."""
    src = _src(rec, 1, table)
    src["title"], src["link_text"] = title, rec.get("label")
    return src


def _hw_rows(text: str) -> dict[str, list[str]]:
    """The four labelled rows under the chart: 'Year ->', 'Number of Permits', 'Total Permitted Amt', 'Total Pumped'."""
    rows = {}
    for label in ("Year ->", "Number of Permits", "Total Permitted Amt", "Total Pumped"):
        m = re.search(r"^\s*" + re.escape(label) + r"\s+(.+?)\s*$", text, re.M)
        if m:
            rows[label] = m.group(1).split()
    return rows


def read_headwaters() -> tuple[list[dict], list[dict], list[str]]:
    """Two documents the District's Water Data page links. The 'Historic Permit and Production Totals' chart prints,
    under its bars, a row per year of the number of permits, the total permitted amount and the total pumped
    (acre-feet, the chart's axis), 2003 to the latest year. The 'Annual Groundwater Report' for the latest year prints
    the permitted volume and the permitted production by aquifer (Middle Trinity, Lower Trinity) in gallons and
    acre-feet, TWDB's estimate of exempt-well demand, and the counts of permitted and exempt wells and of permits by
    use. The chart's latest year is checked against the report's totals; the report's aquifer rows are checked to sum
    to its totals; the gallons are checked against the acre-feet at 325,851 gallons per acre-foot."""
    out, used, notes = [], [], []
    chart = next((r for r in _docs(HW) if "historic permit and production" in (r.get("label") or "").lower()), None)
    annual = next((r for r in _docs(HW) if "annual groundwater report" in (r.get("label") or "").lower()), None)
    chart_years: dict[int, dict] = {}
    if chart:
        pages = _pages(chart)
        rows = _hw_rows(pages[0]) if pages else {}
        if len(rows) == 4 and len({len(v) for v in rows.values()}) == 1:
            for y, n, permitted, pumped in zip(rows["Year ->"], rows["Number of Permits"], rows["Total Permitted Amt"], rows["Total Pumped"]):
                year = int(y)
                chart_years[year] = {"permits": int(_fx(n)), "permitted": _fx(permitted), "pumped": _fx(pumped)}
                out.append(obs(HW, year, "district", "TOTAL", "permitted_af", _fx(permitted), "permitted (the District's 'Total Permitted Amt' for the year, as its chart prints it)", "acre-feet (the chart's axis, ACRE FEET)",
                               _hw_src(chart, "Historic Permit and Production Totals chart", "Total Permitted Amt"), permits=int(_fx(n)),
                               period="the year as the chart labels it (calendar or permit year not stated)"))
                out.append(obs(HW, year, "district", "TOTAL", "reported_production_af", _fx(pumped), "reported — 'Total Pumped' as the District's chart prints it (metering basis not stated; the annual report calls the same figure 'Permitted Production', so exempt wells are not in it)", "acre-feet (the chart's axis, ACRE FEET)",
                               _hw_src(chart, "Historic Permit and Production Totals chart", "Total Pumped"),
                               period="the year as the chart labels it (calendar or permit year not stated)"))
            used.append({"label": chart["label"], "url": chart["url"], "doc_id": chart["doc_id"], "year": None, "page": 1,
                         "checks": {"years": [min(chart_years), max(chart_years)], "rows_aligned": True, "years_read": len(chart_years)}})
        else:
            notes.append(f"{chart['label']}: the four labelled rows under the chart were not found aligned ({ {k: len(v) for k, v in rows.items()} })")
    else:
        notes.append("no 'historic permit and production totals' document is registered for the District")
    if annual:
        text = "\f".join(_pages(annual))
        ym = re.search(r"Annual Groundwater Report for Year (\d{4})", text)
        year = int(ym.group(1)) if ym else None
        checks = {}
        if year:
            def grab(label: str):
                m = re.search(r"^\s*" + re.escape(label) + r"\s+(" + NUM + r")\s+(" + NUM + r")\s*$", text, re.M)
                return (_fx(m.group(1)), _fx(m.group(2))) if m else None
            # permitted volume by aquifer, then the total; exempt estimate; permitted production by aquifer, then the total
            perm_mt, perm_lt, perm_tot = grab("Middle Trinity Aquifer"), grab("Lower Trinity Aquifer"), grab("Total Permitted")
            prod_tot = grab("Total Permitted Production")
            # the second 'Middle/Lower Trinity Aquifer' pair (permitted production) follows the 'Permitted Production' heading
            tail = text[text.find("Permitted Production"):] if "Permitted Production" in text else ""
            def grab2(label: str):
                m = re.search(r"^\s*" + re.escape(label) + r"\s+(" + NUM + r")\s+(" + NUM + r")\s*$", tail, re.M)
                return (_fx(m.group(1)), _fx(m.group(2))) if m else None
            prod_mt, prod_lt = grab2("Middle Trinity Aquifer"), grab2("Lower Trinity Aquifer")
            exm = re.search(r"provided by the\s+(" + NUM + r")\s+(" + NUM + r")", text)  # the TWDB exempt-demand row: gallons, acre-feet
            ex = (_fx(exm.group(1)), _fx(exm.group(2))) if exm else None
            demand = re.search(r"Total Permitted plus Exempt current\s+(" + NUM + r")\s+(" + NUM + r")", text)
            wells_perm = re.search(r"Total number of Permitted Wells\s+(" + NUM + r")", text)
            wells_ex = re.search(r"Total number of Exempt Wells \(estimate\)\s+(" + NUM + r")", text)
            permits = {}
            for k in ("Public Water Supply System", "Agriculture", "Commercial"):
                pm = re.search(rf"{k} Permits\s+({NUM})", text)
                if pm:
                    permits[k] = _fx(pm.group(1))
            permits_total = re.search(r"Total Number of Permits\s+(" + NUM + r")", text)
            period = "the report's year (calendar basis not stated; the same totals as the chart's year)"
            title = f"Annual Groundwater Report for Year {year}"
            src_p = _hw_src(annual, title, "Current Water Demands for Kerr County — Permitted Volume")
            src_x = _hw_src(annual, title, "Current Water Demands for Kerr County — Estimated Exempt Well Demands")
            src_q = _hw_src(annual, title, "Permitted Production")
            for cat, pair in (("Middle Trinity", perm_mt), ("Lower Trinity", perm_lt)):
                if pair:
                    out.append(obs(HW, year, "aquifer", cat, "permitted_af", pair[1], "permitted (the District's permitted volume by aquifer, as its annual report prints it)", "acre-feet (gallons printed beside)", src_p, gallons_as_printed=pair[0], row_kind="major", period=period))
            if perm_tot:
                out.append(obs(HW, year, "district", "TOTAL", "permitted_af", perm_tot[1], "permitted (the District's 'Total Permitted' volume, as its annual report prints it)", "acre-feet (gallons printed beside)", src_p,
                               gallons_as_printed=perm_tot[0], permits=int(_fx(permits_total.group(1))) if permits_total else None, permitted_wells=int(_fx(wells_perm.group(1))) if wells_perm else None, period=period))
            if ex:
                out.append(obs(HW, year, "district", "TOTAL", "estimated_exempt_use_af", ex[1],
                               "estimated (TWDB's 2020 estimated exempt-well demand including Edwards wells, as the District's annual report prints it; not a District measurement)", "acre-feet (gallons printed beside)", src_x,
                               gallons_as_printed=ex[0], exempt_wells_estimated=int(_fx(wells_ex.group(1))) if wells_ex else None, period="TWDB's 2020 estimate, carried in the report's year"))
            for cat, pair in (("Middle Trinity", prod_mt), ("Lower Trinity", prod_lt)):
                if pair:
                    out.append(obs(HW, year, "aquifer", cat, "reported_production_af", pair[1], "reported — 'Permitted Production' by aquifer as the District's annual report prints it (the metering basis is not stated)", "acre-feet (gallons printed beside)", src_q, gallons_as_printed=pair[0], row_kind="major", period=period))
            if prod_tot:
                out.append(obs(HW, year, "district", "TOTAL", "reported_production_af", prod_tot[1], "reported — 'Total Permitted Production' as the District's annual report prints it (the metering basis is not stated; exempt wells are not in it)", "acre-feet (gallons printed beside)", src_q,
                               gallons_as_printed=prod_tot[0], period=period))
            # checks: parts to totals, gallons to acre-feet, the report against the chart
            if perm_mt and perm_lt and perm_tot:
                checks["permitted_parts_minus_total_af"] = round(perm_mt[1] + perm_lt[1] - perm_tot[1], 1)
            if prod_mt and prod_lt and prod_tot:
                checks["production_parts_minus_total_af"] = round(prod_mt[1] + prod_lt[1] - prod_tot[1], 1)
            for name, pair in (("permitted_total", perm_tot), ("production_total", prod_tot), ("exempt", ex)):
                if pair:
                    checks[f"{name}_gallons_over_325851_minus_af"] = round(pair[0] * AF_PER_GALLON - pair[1], 1)
            if demand and perm_tot and ex:
                checks["permitted_plus_exempt_minus_printed_demand_af"] = round(perm_tot[1] + ex[1] - _fx(demand.group(2)), 1)
            if year in chart_years:
                checks["report_permitted_minus_chart_af"] = round((perm_tot[1] if perm_tot else 0) - chart_years[year]["permitted"], 1)
                checks["report_production_minus_chart_af"] = round((prod_tot[1] if prod_tot else 0) - chart_years[year]["pumped"], 1)
                checks["report_permits_minus_chart"] = (int(_fx(permits_total.group(1))) - chart_years[year]["permits"]) if permits_total else None
            checks["permits_by_use"] = permits
            used.append({"label": annual["label"], "url": annual["url"], "doc_id": annual["doc_id"], "year": year, "page": 1, "checks": checks})
        else:
            notes.append(f"{annual['label']}: no 'Annual Groundwater Report for Year' line in the text")
    else:
        notes.append("no annual groundwater report is registered for the District")
    return out, used, notes


COUNTIES[HW] = ["Kerr"]
COUNTY_NOTE[HW] = COUNTY_NOTE[CW]

# ---------------------------------------------------------------- Cow Creek GCD (Kendall County): one annual report, three fiscal years
CC = "Cow Creek Groundwater Conservation District"
CC_PERMITS_RE = re.compile(r"As of (\w+ \d{1,2}, (\d{4})), the CCGCD has (\d+) wells with active operating permits.*?combined total of (" + NUM + r") acre feet of available production per year", re.S)
CC_PRODUCTION_RE = re.compile(r"total\s+actual production from these permitted wells was about (" + NUM + r")%\s*\((" + NUM + r") ac/ft\)", re.S | re.I)
CC_PRIOR_RE = re.compile(r"In FY (\d\d)-(\d\d),\s*(" + NUM + r")\s*Ac/Ft\s*was produced", re.I)
CC_HEADING = "Operating Permits for Non-exempt wells"


def cow_creek_figures(text: str) -> dict | None:
    """The figures under 'Operating Permits for Non-exempt wells': the as-of date, the count of wells with active operating
    permits and their combined available production (permitted), the fiscal year's actual production with the share the
    District prints, and the prior fiscal years' production sentences. None where the heading's figures are not printed."""
    if CC_HEADING not in text:
        return None
    body = text[text.find(CC_HEADING):]
    mp, mq = CC_PERMITS_RE.search(body), CC_PRODUCTION_RE.search(body)
    if not mp or not mq:
        return None
    prior = [(2000 + int(b), _fx(v)) for a, b, v in CC_PRIOR_RE.findall(body)]
    return {"as_of": mp.group(1), "as_of_year": int(mp.group(2)), "permitted_wells": int(mp.group(3)), "permitted_af": _fx(mp.group(4)),
            "share_pct_as_printed": _fx(mq.group(1)), "production_af": _fx(mq.group(2)), "prior_years": prior}


def read_cow_creek() -> tuple[list[dict], list[dict], list[str]]:
    """The Staff's Annual Report to the Board for FY 2024–2025 — the one annual report the District's website links. Under
    'Operating Permits for Non-exempt wells' it prints, as of October 1, 2025, the count of wells with active operating
    permits and their combined 'available production per year' (a permitted total), the fiscal year's 'actual production
    from these permitted wells' as a share and a figure, and the two prior fiscal years' production in sentences. The
    District's fiscal year runs October–September and a year here is the fiscal year's ENDING year; the printed share is
    checked against the two figures. Exempt wells (the District registers about 9,400 wells) are outside every figure."""
    out, used, notes = [], [], []
    for rec in _docs(CC):
        pages = _pages(rec)
        if not pages:
            notes.append(f"{rec['label']}: no text cached")
            continue
        pg = next((i + 1 for i, p in enumerate(pages) if CC_HEADING in p), None)
        f = cow_creek_figures("\f".join(pages))
        if not f:
            notes.append(f"{rec['label']}: the '{CC_HEADING}' figures were not found")
            continue
        fy = re.search(r"FY (\d{4})\s*-\s*(\d{4})", rec.get("label") or "")
        year = int(fy.group(2)) if fy else f["as_of_year"]
        period = "the District's fiscal year (October–September) ending in the year"
        title = rec.get("label") or "Annual Report to the Board"
        src = _src(rec, pg, CC_HEADING)
        out.append(obs(CC, year, "district", "TOTAL", "permitted_af", f["permitted_af"],
                       f"permitted — the combined 'available production per year' of the wells with active operating permits as of {f['as_of']}, as the report prints it",
                       "acre feet", src, permits=f["permitted_wells"], permitted_wells=f["permitted_wells"], period=f"as of {f['as_of']}"))
        out.append(obs(CC, year, "district", "TOTAL", "reported_production_af", f["production_af"],
                       "reported — 'actual production from these permitted wells' as the report prints it (metering basis not stated; exempt wells are not in it)",
                       "ac/ft", src, share_of_permitted_pct_as_printed=f["share_pct_as_printed"], period=period))
        for py, v in f["prior_years"]:
            out.append(obs(CC, py, "district", "TOTAL", "reported_production_af", v,
                           "reported — a prior fiscal year's production as the FY 2024–2025 report states it in a sentence (metering basis not stated; exempt wells are not in it)",
                           "Ac/Ft", src, stated_in_report_year=year, period=period))
        checks = {"printed_share_minus_computed_pct": round(f["share_pct_as_printed"] - 100.0 * f["production_af"] / f["permitted_af"], 2) if f["permitted_af"] else None,
                  "prior_years_read": [py for py, _ in f["prior_years"]], "fiscal_year_ending": year}
        used.append({"label": rec["label"], "url": rec["url"], "doc_id": rec["doc_id"], "year": year, "page": pg, "checks": checks})
    return out, used, notes


COUNTIES[CC] = ["Kendall"]
COUNTY_NOTE[CC] = COUNTY_NOTE[CW]


# ---------------------------------------------------------------- North Plains GCD (eight Panhandle counties): the county production tables in its annual reports
NP = "North Plains Groundwater Conservation District"
NP_COUNTIES = ["Dallam", "Hansford", "Hartley", "Hutchinson", "Lipscomb", "Moore", "Ochiltree", "Sherman"]
NP_METHOD = "reported (the annual production reports the District receives from every Groundwater Production Unit, as its Annual Management Plan Progress Report prints them by county)"
COUNTIES[NP] = NP_COUNTIES
COUNTY_NOTE[NP] = ("the District is all of Dallam, Hansford, Lipscomb, Ochiltree and Sherman counties and parts of Hartley, Hutchinson and Moore; its reports "
                   "print production BY COUNTY, so a county row is the District's part of that county — not the county's whole, and not any parcel's share")


def _np_obs(key: str, year: int, value: float, src: dict, report_year: int) -> dict:
    if key in NP_COUNTIES:
        scope, cat, kind = "county", key, "county"
    elif key in ("West", "East"):
        scope, cat, kind = "management zone", f"{key} Management Area", "zone"
    else:
        scope, cat, kind = "district", "TOTAL", "total"
    return obs(NP, year, scope, cat, "reported_production_af", value, NP_METHOD, "acre-feet", src, stated_in_report_year=report_year, row_kind=kind)


def read_north_plains() -> tuple[list[dict], list[dict], list[str]]:
    """North Plains GCD (Dallam, Hansford, Hartley, Hutchinson, Lipscomb, Moore, Ochiltree and Sherman counties) prints in
    each Annual Management Plan Progress Report the groundwater production reported to it BY COUNTY, in acre-feet: Table 1,
    a five-year window (each report reprinting the four years before its own) with the District's West and East management
    areas and the District total, and — in 'Production compared to MAG' — the report year's production by county again,
    beside the modeled available groundwater. Read through npgcd_reports (every report fetched once, a spread split at its
    gutter, a table printed as a picture refused with that reason). A county row is the District's part of that county:
    the District is all of five counties and parts of Hartley, Hutchinson and Moore. A year printed in two reports is
    compared by the store's canonical rule (the later report's figure kept, an earlier one that differs by an acre-foot or
    more kept beside it as a restatement)."""
    import npgcd_reports  # noqa: PLC0415
    out, used, notes = [], [], []
    for rep in npgcd_reports.read_all():
        yr = rep["report_year"]
        base = {"url": rep["url"], "title": f"{yr} Annual Report (Annual Management Plan Progress Report)", "doc_id": None, "sha256": rep["sha256"],
                "pdf_created": None, "retrieved": TODAY, "linked_from": rep["linked_from"], "linked_as": rep["linked_as"]}
        t = rep["tables"]
        read_here = []
        if t["production"]:
            p = t["production"]
            for key, byyear in p["rows"].items():
                for y, v in byyear.items():
                    out.append(_np_obs(key, y, v, {**base, "page": p["page"], "table": p["title"]}, yr))
            read_here.append(f"{p['title']} ({p['years'][0]}–{p['years'][-1]}, {len(p['rows'])} rows)")
            if p["rows_with_the_wrong_cell_count"]:
                notes.append(f"{yr}: Table 1 rows refused for the wrong cell count: {p['rows_with_the_wrong_cell_count']}")
        if t["mag"] and t["mag"].get("production_year"):
            m = t["mag"]
            for key, row in m["rows"].items():
                out.append(_np_obs(key, m["production_year"], row["production_af"], {**base, "page": m["page"], "table": m["title"]}, yr))
            read_here.append(f"{m['title']} ({m['production_year']} production, {len(m['rows'])} rows)")
        refused = [n for n in rep["notes"] if "production" in n.lower() or "none of the five" in n]
        if not read_here and not refused:
            # A report whose text layer prints neither Table 1's title nor the MAG table's (2024: its tables are pictures).
            refused = [f"{yr}: the text layer prints neither the production table's title nor the 'Production compared to MAG' table's (the report's tables are pictures)"]
        notes.extend(refused)
        used.append({"report_year": yr, "url": rep["url"], "linked_from": rep["linked_from"], "linked_as": rep["linked_as"], "sha256": rep["sha256"], "pages": rep["pages"], "bytes": rep["bytes"],
                     "tables_read": read_here, "refused": refused})
    notes.append("the West and East rows are the District's two management areas as it prints them ('West'/'East', 'GMA-West'/'GMA-East' from 2022); a county row is the District's part of that county")
    return out, used, notes


def canonical(observations: list[dict]) -> tuple[list[dict], list[dict]]:
    """One value per (district, year, scope, category, measure, aquifer where a
    row carries one): the LATEST statement wins, and every earlier statement
    that differs is kept as a restatement beside it."""
    groups: dict[tuple, list[dict]] = {}
    for o in observations:
        k = (o["district"], o["year"], o["scope"], o["category"], o["measure"], o.get("aquifer"))
        groups.setdefault(k, []).append(o)
    canon, restated = [], []
    for k, os_ in groups.items():
        os_.sort(key=lambda o: (o.get("stated_in_report_year") or o["year"], o["source"].get("pdf_created") or ""))
        latest = dict(os_[-1])
        # A later report that prints 81,400 for a year an earlier one printed
        # 81,400.37 has rounded, not restated: under one acre-foot is the same figure.
        earlier = [o for o in os_[:-1] if abs((o["value_af"] or 0) - (latest["value_af"] or 0)) >= 1.0]
        if earlier:
            latest["restatements"] = [{"value_af": o["value_af"], "stated_in_report_year": o.get("stated_in_report_year"), "source": o["source"]} for o in earlier]
            restated.append({"key": k, "latest": latest["value_af"], "earlier": [o["value_af"] for o in earlier]})
        canon.append(latest)
    canon.sort(key=lambda o: (o["district"], o["year"], o["scope"], o["measure"], o["category"]))
    return canon, restated


def build(only: str | None = None) -> dict:
    readers = {CW: read_clearwater, CP: read_coastal_plains, PAN: read_panola, PRA: read_prairielands, EVG: read_evergreen, PGCD: read_panhandle, MP: read_middle_pecos, NT: read_northern_trinity, RV: read_reeves,
               HW: read_headwaters, CC: read_cow_creek, NP: read_north_plains}
    all_obs, districts = [], {}
    for name, fn in readers.items():
        if only and only.lower() not in name.lower():
            continue
        o, used, notes = fn()
        all_obs.extend(o)
        yrs = sorted({x["year"] for x in o})
        districts[name] = {"observations": len(o), "years": yrs, "documents_read": used, "notes": notes,
                           "counties": COUNTIES.get(name), "county_note": COUNTY_NOTE.get(name)}
    canon, restated = canonical(all_obs)
    meta = {"version": "district-production-1", "built": TODAY, "retrieved": TODAY,
            "source": "the districts' own published annual and water-usage reports, read from their text layers "
                      "(fetch_production_reports.py cache), one reader per district layout",
            "districts": len(districts), "observations": len(canon), "restatements": len(restated),
            "measures": sorted({o["measure"] for o in canon}),
            "kept_apart": ["permitted_af vs reported_production_af vs estimated_exempt_use_af vs permits_approved_af (volumes allotted under a year's new approvals, an allocation — Reeves)", "district total vs aquifer/use subtotal (row_kind, scope)",
                           "calendar year as the source states it", "reported (metered) vs estimated (per-capita factor)",
                           "a restated year keeps both figures with their reports", "a county row (scope 'county', North Plains and Panhandle) is the District's part of that county, never the county's whole",
                           "a row that carries an aquifer (Panhandle: Ogallala, Dockum) is that aquifer's figure — county rows and the aquifer's District Total alike — and the aquifers are never summed into a district total the report does not print"],
            "is_not": "a district's reported production is not any parcel's share, not water available to a buyer, not sustainable yield, "
                      "and a permitted volume is not a pumped one; where a year's production sits under its permitted total that is a "
                      "fact about permits and reports, not about unused water",
            "retention": "no holder, permit or well identifier and no per-permit volume is carried; Clearwater's Appendix D and Coastal Plains' "
                         "2023 permit rows were read only to the subtotals the sources themselves print"}
    return {"meta": meta, "districts": districts, "observations": canon, "restatements": restated}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--district")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    d = build(a.district)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
    for n, r in d["districts"].items():
        print(f"{n}: {r['observations']} observations, years {r['years'][0] if r['years'] else '-'}–{r['years'][-1] if r['years'] else '-'}, "
              f"{len(r['documents_read'])} documents read, {len(r['notes'])} notes")
        for nt in r["notes"][:6]:
            print("   note:", nt)
    print(f"{d['meta']['observations']} canonical observations, {d['meta']['restatements']} restated; wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

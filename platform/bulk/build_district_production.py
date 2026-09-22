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
        out.append(obs(PAN, year, "district", "TOTAL", "reported_production_af", af, "reported by permittees (production reports)", "gallons, converted", src,
                       gallons_as_printed=gal, acre_feet_as_printed=af_printed, sentence_preposition=prep.group(1) if prep else None,
                       wording_note=("the sentence reads 'by " + str(year) + "', not 'in'; the figure is several times its neighbours and may be cumulative or "
                                     "mis-stated — kept as printed, flagged") if prep and prep.group(1) == "by" else None))
        pm = re.search(r"permitted out a total of ([\d,]{7,}) gallons or ([\d,]+) acre[- ]?feet", text, re.I) or \
             re.search(r"total actual permitted use was ([\d,]{7,}) gallons \(([\d,]+) acre[- ]?feet\) for (\d{4})", text, re.I)
        if pm:
            out.append(obs(PAN, year, "district", "TOTAL", "permitted_af", round(_fx(pm.group(1)) / GAL_PER_AF, 1), "permitted (district permits in force)", "gallons, converted", src,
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


def read_panhandle() -> tuple[list[dict], list[dict], list[str]]:
    """Performance standard 1.1 A, 'Quantify Permitted Pumping Volumes based on
    Flow Meter Readings of Individual Contiguous Acreage Tracts': the one
    report that prints the volume (FY 2018–2019) is read; the others print
    'Reported to the Board' and no figure, and are listed as such."""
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
    return out, used, notes

# ---------------------------------------------------------------- assembly
COUNTIES = {CW: ["Bell"], CP: ["Matagorda"], PAN: ["Panola"], PRA: ["Ellis", "Hill", "Johnson", "Somervell"],
            EVG: ["Atascosa", "Frio", "Karnes", "Wilson"], PGCD: ["Armstrong", "Carson", "Donley", "Gray", "Hutchinson", "Potter", "Roberts", "Wheeler"]}
COUNTY_NOTE = {n: ("the District is one county, so a district total is also that county's district-regulated total — it is still not the county's "
                   "pumping (exempt wells are estimated or excluded, and the county may hold other authorities)" if len(c) == 1 else
                   f"the District spans {len(c)} counties and publishes district totals only; nothing here is split by county")
               for n, c in COUNTIES.items()}
def canonical(observations: list[dict]) -> tuple[list[dict], list[dict]]:
    """One value per (district, year, scope, category, measure): the LATEST
    statement wins, and every earlier statement that differs is kept as a
    restatement beside it."""
    groups: dict[tuple, list[dict]] = {}
    for o in observations:
        k = (o["district"], o["year"], o["scope"], o["category"], o["measure"])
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
    readers = {CW: read_clearwater, CP: read_coastal_plains, PAN: read_panola, PRA: read_prairielands, EVG: read_evergreen, PGCD: read_panhandle}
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
            "kept_apart": ["permitted_af vs reported_production_af vs estimated_exempt_use_af", "district total vs aquifer/use subtotal (row_kind, scope)",
                           "calendar year as the source states it", "reported (metered) vs estimated (per-capita factor)",
                           "a restated year keeps both figures with their reports"],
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

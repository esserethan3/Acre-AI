#!/usr/bin/env python3
"""North Plains GCD's Annual Management Plan Progress Reports — the county tables the District prints each year,
read once from the reports' text layers and shared by two builders:

  * build_district_production.py — the reported (metered) groundwater production by county, in acre-feet, from
    'Table 1' (a five-year window in each report) and the year's figure in 'Production compared to MAG';
  * build_dfc_district_tracking.py — the District's OWN county tracking: average depth to water in its monitor wells,
    the average well decline for the labelled year and the year before, the current and previous five- and ten-year
    average declines, the estimated average saturated thickness, and the year's production set beside the 2020
    modeled available groundwater with the District's own percentage.

The reports are linked from the District's Annual Report page (northplainsgcd.org/about-us/district-annual-report/;
the 2023 and 2024 editions from Google Drive links on that page). Each is fetched once into data/water/raw/npgcd_annual
(hashed, page-counted, git-ignored) and its layout text extracted with pdftotext. A report laid out as two-page spreads
(2017, 2019) is split at the blank band between its columns before any table is read, so a row is never joined to the
words printed beside it. A table printed as a picture (2014–2016's Table 1, 2018's and 2019's Table 1, all of 2020's
and 2024's) has no text and is refused with that reason; a table's rows are read only under its own title.

Nothing here is a well, a permit or a parcel: county figures over the District's part of each county, as the
District itself prints them.
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "npgcd_annual")
UA = "acre-ai water research (urllib; district annual reports)"
DISTRICT = "North Plains Groundwater Conservation District"
PAGE = "https://northplainsgcd.org/about-us/district-annual-report/"
REPORTS = {
    2014: "https://northplainsgcd.org/wp-content/uploads/Annual-Report-2014.pdf",
    2015: "https://northplainsgcd.org/wp-content/uploads/Annual-Report-2015-FINAL.pdf",
    2016: "https://northplainsgcd.org/wp-content/uploads/Annual-Report-2016-FINAL-1.pdf",
    2017: "https://northplainsgcd.org/wp-content/uploads/New-annual-report17Web.pdf",
    2018: "https://northplainsgcd.org/wp-content/uploads/01-New-annual-report18-WEB.pdf",
    2019: "https://northplainsgcd.org/wp-content/uploads/NPlains-report2019-update-spreads.pdf",
    2020: "https://northplainsgcd.org/wp-content/uploads/2020-Annual-Report-Final.pdf",
    2021: "https://northplainsgcd.org/wp-content/uploads/2023/12/2021-Annual-Report.pdf",
    2022: "https://northplainsgcd.org/wp-content/uploads/2023/12/2022-Annual-Report.pdf",
    2023: "https://drive.google.com/uc?export=download&id=120n_ugAAg5WLArI9pSOStrcANqQorTgF",
    2024: "https://drive.google.com/uc?export=download&id=1SBVRAUzL2tE45B0o7qrxgywGgjpkzKhy",
}
LINKED_AS = {2023: "the '2023' Google Drive link on the Annual Report page", 2024: "the '2024' Google Drive link on the Annual Report page"}
COUNTIES = ("Dallam", "Hansford", "Hartley", "Hutchinson", "Lipscomb", "Moore", "Ochiltree", "Sherman")
ZONE_WORDS = {"west": "West", "gmawest": "West", "east": "East", "gmaeast": "East"}
TOTAL_WORDS = {"total", "totals", "districtwide", "district"}
SPREAD_MIN_WIDTH = 150
GUTTER_SHARE = 0.99

_LABEL = re.compile(r"^\s*(Dallam|Hansford|Hartley|Hutchinson|Hutchinso|Lipscomb|Moore|Ochiltree|Sherman|GMA-\s*West|GMA-\s*East|GMA-|West|East|Totals?|District-\s*[Ww]ide|District-)(?![A-Za-z])\s*(.*)$")
_PROSE = re.compile(r"[A-Za-z]{4,}\s+[A-Za-z]{4,}")
_NUM = re.compile(r"-?\(?[\d,]*\.?\d+\)?\.?%?")
_YEAR = re.compile(r"\b(20[0-3]\d)\b")
TITLES = {
    "production": re.compile(r"(?i)(?:groundwater production (?:by county|reported to the district)|annual groundwater production in acre-feet from)[^\d\n]*(20\d\d)\s*(?:-|to)\s*(20\d\d)"),
    "declines": re.compile(r"(?i)average depth to water and comparisons? of average declines?"),
    "depth": re.compile(r"(?i)depth to water by county"),
    "thickness": re.compile(r"(?i)estimated (?:average aquifer|saturated) thickness by county"),
    "mag": re.compile(r"(?i)production compared to (?:mag|modeled available groundwater)"),
}
EXPECTED = {"declines": 7, "mag": 5}


def _get(url: str, tries: int = 4) -> bytes:
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 ** i)
    raise SystemExit(f"{url[:120]}: {last}")


def documents() -> list[dict]:
    """Every report the page links, fetched once, hashed, page-counted and extracted."""
    os.makedirs(RAW, exist_ok=True)
    out = []
    for year, url in sorted(REPORTS.items()):
        pdf = os.path.join(RAW, f"{year}.pdf")
        if not (os.path.exists(pdf) and os.path.getsize(pdf) > 0):
            blob = _get(url)
            with open(pdf + ".part", "wb") as fh:
                fh.write(blob)
            os.replace(pdf + ".part", pdf)
        with open(pdf, "rb") as fh:
            blob = fh.read()
        txt = pdf[:-4] + ".txt"
        if not os.path.exists(txt):
            subprocess.run(["pdftotext", "-layout", pdf, txt + ".part"], check=True, timeout=600, stderr=subprocess.DEVNULL)
            os.replace(txt + ".part", txt)
        with open(txt, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        pages = text.count("\f") + (0 if text.endswith("\f") else 1)
        out.append({"report_year": year, "url": url, "linked_from": PAGE, "linked_as": LINKED_AS.get(year, f"the '{year}' annual report link"), "bytes": len(blob),
                    "sha256": hashlib.sha256(blob).hexdigest(), "pages": pages, "text_chars": len(text), "read_with": "pdftotext -layout", "text": text})
    return out


def _split(page: str) -> list[list[str]]:
    """A page's lines, or — for a page laid out as a spread — its left and right columns as two line lists, split at
    the widest blank band near the middle that is blank on ≥ 99% of the page's non-blank lines."""
    lines = page.split("\n")
    width = max((len(ln) for ln in lines), default=0)
    if width < SPREAD_MIN_WIDTH:
        return [lines]
    nonblank = [ln for ln in lines if ln.strip()]
    if not nonblank:
        return [lines]
    lo, hi = int(width * 0.35), int(width * 0.65)
    blank_col = []
    for c in range(lo, hi):
        share = sum(1 for ln in nonblank if len(ln) <= c or ln[c] == " ") / len(nonblank)
        blank_col.append(share >= GUTTER_SHARE)
    bands, start = [], None
    for i, b in enumerate(blank_col + [False]):
        if b and start is None:
            start = i
        elif not b and start is not None:
            bands.append((start + lo, i + lo))
            start = None
    bands = [b for b in bands if b[1] - b[0] >= 2]
    if not bands:
        return [lines]
    mid = width / 2
    a, b = min(bands, key=lambda x: abs((x[0] + x[1]) / 2 - mid))
    return [[ln[:a].rstrip() for ln in lines], [ln[b:].rstrip() if len(ln) > b else "" for ln in lines]]


def stream(text: str) -> tuple[list[str], list[int]]:
    """The document as one run of lines — each page's left column then its right column where the page is a spread —
    with the page number of every line, so a table whose title sits at the foot of a page is read on the next."""
    lines: list[str] = []
    pages: list[int] = []
    for pno, page in enumerate(text.split("\f"), start=1):
        for col in _split(page):
            lines.extend(col)
            pages.extend([pno] * len(col))
    return lines, pages


def _nums(s: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group()) for m in _NUM.finditer(s) if re.search(r"\d", m.group())]


def _val(tok: str) -> float:
    t = tok.replace(",", "").replace("(", "-").replace(")", "").rstrip("%").rstrip(".")
    return float(t)


def _label_key(s: str) -> str:
    k = re.sub(r"[^a-z]", "", s.lower())
    if k in ("hutchinso", "hutchinson"):
        return "Hutchinson"
    for c in COUNTIES:
        if k == c.lower():
            return c
    if k in ZONE_WORDS:
        return ZONE_WORDS[k]
    if k in TOTAL_WORDS or k.startswith("district"):
        return "Total"
    return ""


def _rows_after(lines: list[str], start: int, expected: int | None, stop_at: int = 60) -> tuple[list[dict], int]:
    """County/zone/total rows under a title: a label and its numbers on one line, a label printed alone above its
    numbers ('GMA-' / 'District-' / 'Hutchinso'), a label's tail printed alone below them ('West' / 'wide' / 'n'), and a
    cell wrapped onto the next line, joined by its position. Returns the rows and the index the scan reached."""
    rows: list[dict] = []
    pending: str | None = None
    i, seen_first = start, False
    blank_run = 0
    while i < len(lines) and i < start + stop_at:
        ln = lines[i]
        if not ln.strip():
            blank_run += 1
            if seen_first and blank_run >= 8:
                break
            i += 1
            continue
        blank_run = 0
        if seen_first and any(rx.search(ln) for rx in TITLES.values()):
            break  # the next table's title: a table's rows are read only under its own
        if rows and re.fullmatch(r"\s*(West|East|wide|Wide|n)\s*", ln) and (rows[-1]["label"].endswith("-") or rows[-1]["label"].lower() == "hutchinso"):
            rows[-1]["label"] = rows[-1]["label"].rstrip() + ln.strip()
            i += 1
            continue
        m = _LABEL.match(ln)
        nums = _nums(ln)
        if m:
            rest = m.group(2)
            rest_nums = _nums(rest)
            if not rest_nums:
                if not rest.strip() or re.fullmatch(r"[A-Za-z]+", rest.strip()):
                    pending = (m.group(1) + rest).strip()
                    i += 1
                    continue
                if seen_first:
                    break
                i += 1
                continue
            label = m.group(1)
            toks = [(p + m.start(2), t) for p, t in rest_nums]
            pending = None
        elif nums and pending is not None and not re.search(r"[A-Za-z]{3,}", _NUM.sub("", ln)):
            label = pending
            toks = nums
            pending = None
        elif nums and rows and expected and len(rows[-1]["tokens"]) < expected and not re.search(r"[A-Za-z]{2,}", ln):
            rows[-1]["tokens"] = sorted(rows[-1]["tokens"] + nums)
            rows[-1]["joined_from_next_line"] += len(nums)
            i += 1
            continue
        elif rows and re.fullmatch(r"\s*(West|East|wide|Wide|n)\s*", ln):
            rows[-1]["label"] = rows[-1]["label"].rstrip() + ln.strip()
            i += 1
            continue
        else:
            if seen_first and not nums and _PROSE.search(ln):
                break
            i += 1
            continue
        rows.append({"label": label.strip(), "tokens": toks, "joined_from_next_line": 0, "line": i})
        seen_first = True
        i += 1
    out = []
    for r in rows:
        r["key"] = _label_key(r["label"])
        r["values"] = [_val(t) for _, t in r["tokens"]]
        if r["key"]:
            out.append(r)
    return out, i


def _header_years(lines: list[str], start: int, until: int) -> list[int]:
    ys: list[int] = []
    for ln in lines[start:until]:
        for y in _YEAR.findall(ln):
            if int(y) not in ys:
                ys.append(int(y))
    return ys


def _horizontal(lines: list[str], start: int) -> dict | None:
    """A county-name header line followed by one line of 'N ft.' cells: values by order, checked by position."""
    for i in range(start, min(start + 8, len(lines))):
        names = [(m.start(), m.group()) for m in re.finditer("|".join(COUNTIES), lines[i])]
        if len(names) < 6:
            continue
        for j in range(i + 1, min(i + 5, len(lines))):
            cells = [(m.start(), m.group(1)) for m in re.finditer(r"(-?[\d,]+(?:\.\d+)?)(?:\s*ft\.?|(?=\s|$))", lines[j])]
            if len(cells) >= 6 and not re.search(r"[A-Za-z]{3,}", re.sub(r"ft\.?", "", lines[j])):
                vals = {}
                misplaced = 0
                for k, (nx, name) in enumerate(names):
                    if k < len(cells):
                        vals[name] = _val(cells[k][1])
                        if abs(cells[k][0] - nx) > 12:
                            misplaced += 1
                return {"values": vals, "cells": len(cells), "names": len(names), "cells_off_their_name": misplaced, "line": j}
    return None


def parse_report(text: str, report_year: int) -> dict:
    """Every table the report's text prints, each under its own title, with counts."""
    found: dict = {"production": None, "declines": None, "depth": None, "thickness": None, "mag": None}
    notes: list[str] = []
    lines, pagenos = stream(text)
    if True:
        for i, ln in enumerate(lines):
            pno = pagenos[i]
            for kind, rx in TITLES.items():
                m = rx.search(ln)
                if not m or found[kind] is not None:
                    continue
                if kind == "production":
                    y0, y1 = int(m.group(1)), int(m.group(2))
                    years = list(range(y0, y1 + 1))
                    rows, _ = _rows_after(lines, i + 1, len(years) + 1)
                    rows = [r for r in rows if len(r["values"]) >= len(years)]
                    if not rows:
                        notes.append(f"{report_year}: '{ln.strip()[:70]}' on page {pno} names {y0}–{y1} but prints no county row in the text layer (a picture)")
                        continue
                    table = {"title": ln.strip(), "page": pno, "years": years, "rows": {}, "average_column": {}, "rows_with_the_wrong_cell_count": []}
                    for r in rows:
                        if len(r["values"]) not in (len(years), len(years) + 1):
                            table["rows_with_the_wrong_cell_count"].append(r["label"])
                            continue
                        table["rows"][r["key"]] = {y: v for y, v in zip(years, r["values"])}
                        if len(r["values"]) == len(years) + 1:
                            table["average_column"][r["key"]] = r["values"][-1]
                    found[kind] = table
                elif kind == "declines":
                    rows, _ = _rows_after(lines, i + 1, 7)
                    rows = [r for r in rows if len(r["values"]) >= 5]
                    if not rows:
                        notes.append(f"{report_year}: '{ln.strip()[:70]}' on page {pno} prints no county row in the text layer")
                        continue
                    hdr = _header_years(lines, i + 1, rows[0]["line"])
                    hdr_text = " ".join(lines[i + 1:rows[0]["line"]])
                    table = {"title": ln.strip(), "page": pno, "column_years_as_labelled": hdr[:2], "previous_window": "4-Year" if re.search(r"Previous\s+4-Year|4-Year Avg", hdr_text) else "5-Year",
                             "rows": {}, "rows_with_the_wrong_cell_count": []}
                    for r in rows:
                        if len(r["values"]) != 7:
                            table["rows_with_the_wrong_cell_count"].append(r["label"])
                            continue
                        v = r["values"]
                        table["rows"][r["key"]] = {"avg_depth_to_water_ft": v[0], "decline_ft": v[1], "previous_year_decline_ft": v[2], "current_5yr_avg_decline_ft": v[3],
                                                   "previous_5yr_avg_decline_ft": v[4], "current_10yr_avg_decline_ft": v[5], "previous_10yr_avg_decline_ft": v[6]}
                    found[kind] = table
                elif kind in ("depth", "thickness"):
                    h = _horizontal(lines, i + 1)
                    if h:
                        found[kind] = {"title": ln.strip(), "page": pno, "form": "county names over one line of cells", "values": h["values"], "cells_off_their_name": h["cells_off_their_name"]}
                    else:
                        rows, _ = _rows_after(lines, i + 1, 1, stop_at=16)
                        rows = [r for r in rows if len(r["values"]) == 1 and r["key"] in COUNTIES or r["key"] == "Total"]
                        if rows:
                            found[kind] = {"title": ln.strip(), "page": pno, "form": "one county a line", "values": {r["key"]: r["values"][0] for r in rows if len(r["values"]) == 1}, "cells_off_their_name": 0}
                        else:
                            notes.append(f"{report_year}: '{ln.strip()[:70]}' on page {pno} prints no cells in the text layer (a picture)")
                elif kind == "mag":
                    rows, _ = _rows_after(lines, i + 1, 5)
                    rows = [r for r in rows if len(r["values"]) >= 3]
                    if not rows:
                        notes.append(f"{report_year}: '{ln.strip()[:70]}' on page {pno} prints no county row in the text layer (a picture)")
                        continue
                    hdr_text = " ".join(x.strip() for x in lines[i:rows[0]["line"]])
                    hdr = _header_years(lines, i, rows[0]["line"])
                    mag_year = next((y for y in hdr if re.search(rf"{y}\s+MAG", hdr_text)), None)
                    win = re.search(r"(20\d\d)\s*-\s*(20\d\d)", hdr_text)
                    prod_year = next((y for y in hdr if y != mag_year and not (win and y in (int(win.group(1)), int(win.group(2))))), None)
                    if prod_year is None and win:
                        prod_year = int(win.group(2))
                    table = {"title": ln.strip(), "page": pno, "mag_label": f"{mag_year} MAG" if mag_year else "MAG", "production_year": prod_year,
                             "average_window": [int(win.group(1)), int(win.group(2))] if win else None, "rows": {}, "rows_with_the_wrong_cell_count": [], "cells_joined_from_the_next_line": 0}
                    for r in rows:
                        v = r["values"]
                        if len(v) != 5:
                            table["rows_with_the_wrong_cell_count"].append(r["label"])
                            continue
                        table["rows"][r["key"]] = {"mag_af": v[0], "production_af": v[1], "pct_difference_as_printed": v[2], "average_production_af": v[3], "average_pct_difference_as_printed": v[4]}
                        table["cells_joined_from_the_next_line"] += r["joined_from_next_line"]
                    found[kind] = table
    if not any(found.values()) and not notes:
        notes.append(f"{report_year}: the text layer prints none of the five tables' titles (the report's tables are pictures)")
    return {"report_year": report_year, "tables": found, "notes": notes}


def read_all() -> list[dict]:
    """Every report with its parsed tables and document record (text dropped)."""
    out = []
    for d in documents():
        p = parse_report(d["text"], d["report_year"])
        rec = {k: v for k, v in d.items() if k != "text"}
        rec.update(p)
        out.append(rec)
    return out


if __name__ == "__main__":
    import json
    for r in read_all():
        t = r["tables"]
        print(r["report_year"], r["pages"], "pages;", {k: (None if v is None else (len(v.get("rows", v.get("values", {}))))) for k, v in t.items()}, r["notes"])
        for k, v in t.items():
            if v:
                print("   ", k, json.dumps({kk: vv for kk, vv in v.items() if kk != "rows"})[:300])
                if "rows" in v:
                    for lab, row in v["rows"].items():
                        print("      ", lab, row)

"""Rainfall tables the groundwater districts publish themselves.

Five county tables from four districts, each read from the document the
District's own website links:

* Cow Creek GCD (Kendall): 'Rainfall Data' CSV, 1893 on — the District's own
  notes name a National Weather Service station at Boerne to May 2011 and the
  average of the county's CoCoRaHS gauges from June 2011.
* Hickory UWCD No. 1 (McCulloch, 1888 on; San Saba, 1917 on): two PDF tables
  on its Rainfall page; the documents name no station.
* South Plains UWCD (Terry): 'Historic Rainfall Data' PDF, 'Rainfall
  Record--Brownfield, TX', 'Source: National Weather Service', 1916 on, with
  'T' for a trace and one year printed 'NO RECORD AVAILABLE'.
* Glasscock GCD (Glasscock): 'Historical rainfall Data 1912-2018' PDF, the
  columns split across page pairs; rows the document stars are '* AVERAGE
  RAINFALL FROM DISTRICT RAIN GAUGE NETWORK' (1996 on), the rest a single
  record the document does not name; 'NO RAIN DATA FOR BLANK AREAS'.

    python3 platform/bulk/build_district_rainfall.py [--no-download]

→ data/water/district_rainfall.json: per table the year rows with their
twelve months as printed (a blank month is null, never zero; a trace 'T'
is 0.0 and listed under trace_months), the annual figure AS PRINTED beside
the sum of the printed months (flagged where they differ), the source each
month falls in (by period, or by the row's marker), each year marked
complete only with twelve months and usable only when no printed value is
implausible, statistics over usable years overall and per source, and the
District's own summary rows as printed. Raw files under
data/water/raw/district_rainfall/ (git-ignored); PDFs are read through
pdftotext (text rows) or pdftotext -tsv (word boxes, for the split table).

A district's rainfall table is contextual evidence for a county — a
station's record, a network average, a county average of volunteer gauges.
It is never rain at a parcel, never a recharge estimate and never a
statement about water under any tract; the rainfall line says so.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
import robotsrule  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "district_rainfall.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "district_rainfall")
VERSION = "district-rainfall-2"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
IMPLAUSIBLE_MONTH_IN = 40.0      # no Texas month has recorded this much; a printed value above it is kept as printed and flagged

TABLES = [
    {
        "key": "ccgcd_kendall", "kind": "csv",
        "district": "Cow Creek Groundwater Conservation District", "county": "Kendall",
        "page": "https://ccgcd.org/education/resources/", "page_link_text": "Rainfall Data",
        "csv": "https://ccgcd.org/wp-content/uploads/2026/09/Rainfall-Data.csv",
        "pdf": "https://ccgcd.org/wp-content/uploads/2026/09/Rainfall.pdf",
        "title_as_printed": None,
        # The District's own two notes under the table, and the month the second takes over — the table itself says 'June 2011'.
        "sources": [
            {"key": "nws_boerne", "through": "2011-05", "as_printed": "Data from National Weather Service Station Index No. 41-0902-06 in Boerne, TX.",
             "what": "one National Weather Service cooperative station at Boerne (station index 41-0902-06), monthly totals"},
            {"key": "cocorahs_kendall_mean", "from": "2011-06", "as_printed": "Data from June 2011 to present are the average of all CoCoRahs rain stations in Kendall County.",
             "what": "the average of the CoCoRaHS volunteer rain stations in Kendall County, month by month — a county average of a changing set of gauges, not a station"},
        ],
    },
    {
        "key": "hickory_mcculloch", "kind": "pdf_rows",
        "district": "Hickory Underground Water Conservation District No. 1", "county": "McCulloch",
        "page": "https://www.hickoryuwcd.org/rainfall", "page_link_text": "Rainfall",
        "pdf": "https://www.hickoryuwcd.org/files/c1d9ad893/mccullochhistoricalrainfall.pdf",
        "title_as_printed": "Rainfall Records for McCulloch County from 1888 to 2020",
        "sources": [{"key": "district_table", "as_printed": None,
                     "what": "the District's own county table (the document names no station or observer; titled 'from 1888 to 2020', it runs to 2025; 'Trace' marks a trace)"}],
    },
    {
        "key": "hickory_san_saba", "kind": "pdf_rows",
        "district": "Hickory Underground Water Conservation District No. 1", "county": "San Saba",
        "page": "https://www.hickoryuwcd.org/rainfall", "page_link_text": "Rainfall",
        "pdf": "https://www.hickoryuwcd.org/files/7f78a93e4/SANSABA100YEARS.pdf",
        "title_as_printed": None,
        "sources": [{"key": "district_table", "as_printed": None,
                     "what": "the District's own county table (the file is named 'SANSABA100YEARS'; the document names no station or observer; 'Trace' marks a trace)"}],
    },
    {
        "key": "spuwcd_terry", "kind": "pdf_rows",
        "district": "South Plains Underground Water Conservation District", "county": "Terry",
        "page": "https://spuwcd.org/rainfall-monitoring/", "page_link_text": "Historic Rainfall Data",
        "pdf": "https://spuwcd.org/wp-content/uploads/2026/03/Historic-Rainfall-Data.pdf",
        "title_as_printed": "Rainfall Record--Brownfield, TX",
        "sources": [{"key": "nws_brownfield", "as_printed": "Source: National Weather Service",
                     "what": "the National Weather Service's record at Brownfield, as the District's own header says; 'T' marks a trace"}],
    },
    {
        "key": "glasscock", "kind": "pdf_split_columns",
        "district": "Glasscock Groundwater Conservation District", "county": "Glasscock",
        "page": "https://www.glasscock-groundwater.org/fileDownloads/index/rainfall-data/sort:1/direction:0", "page_link_text": "Historical rainfall Data 1912-2018",
        "pdf": "https://www.glasscock-groundwater.org/storage/FileDownload/Historical_Rainfall_1912_to_2018.pdf",
        "title_as_printed": None,
        # Rows the document stars are its own rain-gauge network's average; the rest a single record it does not name.
        "sources": [{"key": "single_record", "marker": None, "as_printed": "NO RAIN DATA FOR BLANK AREAS",
                     "what": "the District's table to 1998 — a single record the document does not name; blank cells are months with no data"},
                    {"key": "district_gauge_network_mean", "marker": "*", "as_printed": "*AVERAGE RAINFALL FROM DISTRICT RAIN GAUGE NETWORK",
                     "what": "the average of the District's own rain-gauge network (the rows the document stars, 1996 on)"}],
    },
]


UA = "acre-ai water/1.0"
# BOTH RULES, FROM 2026-11-12. The host's robots.txt is asked first (robotsrule.py) and a document it does not allow is
# not requested; the fetch itself is the network rule's (netrule.py), a 403 or 407 never tried again. Until that day this
# builder asked no robots.txt and tried every failure, a refusal among them, again. A redirect is followed as urllib
# follows it, the rule asked of the address this builder names.
ROBOT_NAMES = (UA, "Python-urllib")
_RULE: "robotsrule.Robots | None" = None


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run under the network rule; status 0 where none came."""
    try:
        return 200, netrule.get(origin + "/robots.txt", "a robots.txt", headers={"User-Agent": UA}, timeout=60).decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        return (c.code if isinstance(c, urllib.error.HTTPError) else 0), ""


def _rule() -> "robotsrule.Robots":
    global _RULE
    if _RULE is None:
        _RULE = robotsrule.Robots(_robots_txt, ROBOT_NAMES)
    return _RULE


def _get(url: str) -> bytes:
    """One document under both rules; any failure, the rule's no among them, a RuntimeError naming the address."""
    rb = _rule()
    if not rb.allows(url):
        raise RuntimeError(f"{url}: not fetched: {rb.why_not(url)}")
    time.sleep(rb.wait(url, 0.0))
    try:
        return netrule.get(url, url, headers={"User-Agent": UA}, timeout=90)
    except Exception as e:                                # noqa: BLE001
        raise RuntimeError(f"{url}: {e}") from e


def _cached(path: str, url: str, download: bool) -> bytes:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "rb") as fh:
            return fh.read()
    if not download:
        raise FileNotFoundError(path)
    body = _get(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh:
        fh.write(body)
    os.replace(path + ".part", path)
    return body


def _pdf_text(path: str) -> str:
    out = path + ".txt"
    if not os.path.exists(out):
        subprocess.run(["pdftotext", "-layout", path, out], check=True)
    with open(out, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _pdf_tsv(path: str) -> str:
    out = path + ".tsv"
    if not os.path.exists(out):
        subprocess.run(["pdftotext", "-tsv", path, out], check=True)
    with open(out, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _num(s: str | None) -> float | None:
    s = (s or "").strip()
    if not s:
        return None
    return float(s.replace(",", ""))


def _year_row(y: int, months: list, printed: float | None, sources: list[dict], *, trace: list[int] | None = None,
              marker: str | None = None, note: str | None = None, source_key: str | None = None) -> dict:
    """One year's row. Months are floats or None; a trace is 0.0 with its index in trace_months."""
    present = [m for m in months if m is not None]
    if source_key is None:
        src = []
        for i in range(12):
            ym = f"{y:04d}-{i + 1:02d}"
            src.append(next((s["key"] for s in sources if ("from" in s and ym >= s["from"]) or ("through" in s and ym <= s["through"])), None))
    else:
        src = [source_key] * 12
    implausible = [i for i, m in enumerate(months) if m is not None and m > IMPLAUSIBLE_MONTH_IN]
    row = {"year": y, "months_in": months, "annual_as_printed": printed,
           "annual_from_months": round(sum(present), 2) if present else None,
           "months_present": len(present), "complete": len(present) == 12,
           "annual_differs_from_months": (printed is not None and len(present) == 12 and abs(sum(present) - printed) > 0.051),
           "source_by_month": src, "trace_months": trace or [], "implausible_months": implausible,
           "usable": len(present) == 12 and not implausible}
    if marker:
        row["marker_as_printed"] = marker
    if note:
        row["note_as_printed"] = note
    return row


def parse_table(text: str, sources: list[dict]) -> dict:
    """The CSV layout (Cow Creek): year rows, the District's summary rows and its notes."""
    rows = list(csv.reader(io.StringIO(text)))
    header = next((r for r in rows if len(r) >= 13 and [c.strip() for c in r[1:13]] == MONTHS), None)
    if header is None:
        raise ValueError("no Jan..Dec header row")
    years: list[dict] = []
    summary: dict[str, dict] = {}
    notes: list[str] = []
    for r in rows:
        if not r or not any(c.strip() for c in r):
            continue
        head = r[0].strip()
        if head.isdigit() and len(head) == 4:
            months = [_num(c) for c in (r[1:13] + [""] * 12)[:12]]
            years.append(_year_row(int(head), months, _num(r[13]) if len(r) > 13 else None, sources))
        elif head and len(r) > 13 and any(c.strip() for c in r[1:14]) and r[1].strip() != "Jan":
            summary[head] = {"months_in": [_num(c) for c in r[1:13]], "annual": _num(r[13])}
        elif head and not any(c.strip() for c in r[1:]):
            notes.append(head)
    return {"years": years, "summary_rows_as_printed": summary, "notes_as_printed": notes}


_ROW = re.compile(r"^\s*((?:18|19|20)\d\d)\b(.*)$")


def _is_trace(tok: str) -> bool:
    """'T' (South Plains) or 'Trace' (Hickory): rain fell, too little to measure — kept as 0.0 and listed, never as a blank."""
    return tok.strip().lower() in ("t", "trace")

_NUMTOK = re.compile(r"^-?\d+(?:\.\d+)?$")


def parse_rows(text: str, sources: list[dict]) -> dict:
    """The text-row layout (Hickory, South Plains): 'YEAR m1 … m12 total' per line, 'T' a trace, a year printed
    with a note instead of figures kept as a note row; lines headed by a word with twelve or more numbers after it are
    the District's own summary rows (Average, Minimum, …)."""
    years: list[dict] = []
    summary: dict[str, dict] = {}
    notes: list[str] = []
    key = sources[0]["key"]
    for line in text.splitlines():
        m = _ROW.match(line)
        if m:
            toks = m.group(2).split()
            if len(toks) in (12, 13) and all(_NUMTOK.match(t) or _is_trace(t) for t in toks):
                months = [0.0 if _is_trace(t) else float(t) for t in toks[:12]]
                trace = [i for i, t in enumerate(toks[:12]) if _is_trace(t)]
                printed = float(toks[12]) if len(toks) == 13 else None
                years.append(_year_row(int(m.group(1)), months, printed, sources, trace=trace, source_key=key))
            elif toks and any(t.isalpha() for t in toks) and sum(1 for t in toks if _NUMTOK.match(t)) < 12:
                # 'NO RECORD AVAILABLE FOR 1922': a year the District prints with a note instead of figures
                years.append(_year_row(int(m.group(1)), [None] * 12, None, sources, note=" ".join(toks), source_key=key))
            continue
        toks = line.split()
        if len(toks) >= 13 and not _NUMTOK.match(toks[0]) and sum(1 for t in toks[1:] if _NUMTOK.match(t)) >= 12:
            head = " ".join(t for t in toks if not _NUMTOK.match(t))
            nums = [float(t) for t in toks if _NUMTOK.match(t)]
            summary[head] = {"months_in": nums[:12], "annual": nums[12] if len(nums) > 12 else None}
        elif line.strip() and not toks[0][0].isdigit() and len(toks) <= 8 and any(w.isalpha() for w in toks):
            notes.append(line.strip())
    return {"years": years, "summary_rows_as_printed": summary, "notes_as_printed": notes}


def _clusters(edges: list[float], gap: float = 12.0) -> list[list[float]]:
    out: list[list[float]] = []
    for e in sorted(edges):
        if out and e - out[-1][-1] <= gap:
            out[-1].append(e)
        else:
            out.append([e])
    return out


def parse_split_columns(tsv: str, sources: list[dict]) -> dict:
    """The split layout (Glasscock): pdftotext -tsv word boxes; the left pages carry YEAR and January–August, the right
    pages September–December and the total, the same rows at the same heights. Columns are the right-edge clusters of the
    page's numbers (the sheet right-aligns them); a row's marker ('*') names its source."""
    words = [r for r in csv.DictReader(io.StringIO(tsv), delimiter="\t") if r["level"] == "5" and r["text"].strip()]
    by_page: dict[int, list[dict]] = collections.defaultdict(list)
    for w in words:
        by_page[int(w["page_num"])].append(w)
    pages = sorted(by_page)
    half = len(pages) // 2
    by_marker = {s.get("marker"): s["key"] for s in sources}
    years: list[dict] = []
    notes: list[str] = []
    checks = {"page_pairs": [], "rows_without_a_right_half": 0}
    for li in range(half):
        lp, rp = pages[li], pages[li + half]

        def rows_of(p):
            d: dict[int, list[dict]] = collections.defaultdict(list)
            for w in by_page[p]:
                d[round(float(w["top"]))].append(w)
            return d

        L, R = rows_of(lp), rows_of(rp)

        def columns(p, n):
            edges = [float(w["left"]) + float(w["width"]) for w in by_page[p] if any(ch.isdigit() for ch in w["text"])]
            cl = _clusters(edges)
            if len(cl) != n:
                raise ValueError(f"page {p}: {len(cl)} number columns, expected {n}")
            return [statistics.median(c) for c in cl]

        lcols, rcols = columns(lp, 9), columns(rp, 5)
        checks["page_pairs"].append({"left": lp, "right": rp, "left_rows": len(L), "right_rows": len(R)})

        def cell_map(ws, cols):
            out: dict[int, str] = {}
            for w in ws:
                e = float(w["left"]) + float(w["width"])
                j = min(range(len(cols)), key=lambda k: abs(cols[k] - e))
                if abs(cols[j] - e) <= 6:
                    out[j] = w["text"]
            return out

        for top in sorted(L):
            ws = sorted(L[top], key=lambda w: float(w["left"]))
            head = ws[0]["text"]
            ym = re.match(r"^(\*?)((?:18|19|20)\d\d)$", head)
            if not ym:
                line = " ".join(w["text"] for w in ws)
                if not re.match(r"^YEAR\b", line):
                    notes.append(line)
                continue
            marker, y = ym.group(1) or None, int(ym.group(2))
            left = cell_map(ws[1:], lcols[1:])           # eight month columns after YEAR
            rmatch = next((t for t in R if abs(t - top) <= 2), None)
            right = cell_map(sorted(R[rmatch], key=lambda w: float(w["left"])), rcols) if rmatch is not None else {}
            if rmatch is None:
                checks["rows_without_a_right_half"] += 1
            months = [_num(left.get(i)) for i in range(8)] + [_num(right.get(i)) for i in range(4)]
            years.append(_year_row(y, months, _num(right.get(4)), sources, marker=marker, source_key=by_marker.get(marker)))
    return {"years": years, "summary_rows_as_printed": {}, "notes_as_printed": notes, "checks": checks}


def _stats(rows: list[dict]) -> dict:
    """Over usable rows (twelve months, nothing implausible), a year printed twice counted once (its first row)."""
    seen: set[int] = set()
    usable: list[dict] = []
    for y in rows:
        if y["usable"] and y["year"] not in seen:
            usable.append(y)
            seen.add(y["year"])
    ann = {y["year"]: (y["annual_as_printed"] if y["annual_as_printed"] is not None else y["annual_from_months"]) for y in usable}
    if not ann:
        return {"usable_years": 0}
    return {"usable_years": len(usable), "usable_span": [usable[0]["year"], usable[-1]["year"]],
            "median_annual_in": round(statistics.median(ann.values()), 2), "mean_annual_in": round(statistics.fmean(ann.values()), 2),
            "driest_year": list(min(ann.items(), key=lambda kv: kv[1])), "wettest_year": list(max(ann.items(), key=lambda kv: kv[1])),
            "month_means_in": [round(statistics.fmean(y["months_in"][i] for y in usable), 2) for i in range(12)]}


def build(download: bool = True) -> dict:
    today = dt.date.today().isoformat()
    tables = []
    for t in TABLES:
        files: dict[str, dict] = {}
        parsed = None
        if t["kind"] == "csv":
            body = _cached(os.path.join(RAW, f"{t['key']}.csv"), t["csv"], download)
            files["csv"] = {"url": t["csv"], "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
            parsed = parse_table(body.decode("utf-8-sig"), t["sources"])
        pdf_path = os.path.join(RAW, f"{t['key']}.pdf")
        try:
            pb = _cached(pdf_path, t["pdf"], download)
            files["pdf"] = {"url": t["pdf"], "sha256": hashlib.sha256(pb).hexdigest(), "bytes": len(pb)}
        except (RuntimeError, FileNotFoundError):
            pb = None
        if t["kind"] == "pdf_rows":
            parsed = parse_rows(_pdf_text(pdf_path), t["sources"])
        elif t["kind"] == "pdf_split_columns":
            parsed = parse_split_columns(_pdf_tsv(pdf_path), t["sources"])
        assert parsed is not None
        years = parsed["years"]
        by_src: dict[str, dict] = {}
        for y in years:
            for i, k in enumerate(y["source_by_month"]):
                if y["months_in"][i] is None or k is None:
                    continue
                b = by_src.setdefault(k, {"months": 0, "from": None, "to": None})
                ym = f"{y['year']:04d}-{i + 1:02d}"
                b["months"] += 1
                b["from"] = ym if b["from"] is None or ym < b["from"] else b["from"]
                b["to"] = ym if b["to"] is None or ym > b["to"] else b["to"]
        complete = [y for y in years if y["complete"]]
        cnt = collections.Counter(y["year"] for y in years)
        stats = _stats(years)
        stats.update({
            "years_printed": len(years), "complete_years": len(complete),
            "complete_span": [complete[0]["year"], complete[-1]["year"]] if complete else None,
            "latest_year": years[-1]["year"] if years else None, "latest_year_months_present": years[-1]["months_present"] if years else None,
            "latest_complete_year": complete[-1]["year"] if complete else None,
            "latest_complete_year_annual_in": (complete[-1]["annual_as_printed"] if complete[-1]["annual_as_printed"] is not None else complete[-1]["annual_from_months"]) if complete else None,
            "years_whose_printed_annual_differs_from_their_months": [y["year"] for y in years if y["annual_differs_from_months"]],
            "incomplete_years": [[y["year"], y["months_present"]] for y in years if not y["complete"]],
            "years_with_a_note_instead_of_figures": [[y["year"], y["note_as_printed"]] for y in years if y.get("note_as_printed")],
            "trace_months": sum(len(y["trace_months"]) for y in years),
            "implausible_values": [[y["year"], MONTHS[i], y["months_in"][i]] for y in years for i in y["implausible_months"]],
            "years_printed_twice": sorted(k for k, v in cnt.items() if v > 1),
            "by_source": {k: _stats([y for y in years if set(y["source_by_month"]) == {k}]) for k in by_src},
        })
        avg = (parsed["summary_rows_as_printed"].get("Average") or {})
        printed_avg = avg.get("annual")
        tables.append({
            **{k: t.get(k) for k in ("key", "kind", "district", "county", "page", "page_link_text", "title_as_printed")},
            "retrieved": today, "files": files,
            "unit": "inches, monthly totals as the District prints them",
            "sources": t["sources"], "months_by_source": by_src,
            "years": years, "summary_rows_as_printed": parsed["summary_rows_as_printed"], "notes_as_printed": parsed["notes_as_printed"],
            "parse_checks": parsed.get("checks"),
            "stats": stats,
            "average_row_check": {"printed_annual": printed_avg,
                                  "mean_of_all_printed_annuals_including_incomplete_years": round(statistics.fmean(y["annual_as_printed"] for y in years if y["annual_as_printed"] is not None), 2) if any(y["annual_as_printed"] is not None for y in years) else None,
                                  "mean_over_usable_years": stats.get("mean_annual_in"),
                                  "note": "the District's printed 'Average' row is kept as printed and compared with the mean of every printed annual figure (the current partial year included) and with the mean over usable years, which is the figure rendered"} if printed_avg is not None else None,
        })
    meta = {
        "version": VERSION, "built": today, "retrieved": today,
        "publisher": "the groundwater districts themselves, from the rainfall tables their own websites publish",
        "public_evidence": "a CSV or PDF linked from the District's own website (a Rainfall or Resources page), read without login",
        "tables": len(tables), "counties": sorted({t["county"] for t in tables}), "districts": sorted({t["district"] for t in tables}),
        "what_a_value_is": "a monthly rainfall total in inches as the District prints it, from the source the District's own document names for that period or row; a blank month is a month not printed (null), never zero; a 'T' or 'Trace' is a trace (rain too little to measure), kept as 0.0 and listed under trace_months",
        "what_is_derived": {"annual_from_months": "the sum of the printed months, kept beside the annual AS PRINTED; where they differ by more than 0.05 in the year is flagged and both are kept",
                            "complete": "a year with twelve printed months; usable adds that no printed value is implausible (a month above 40 in is kept as printed and flagged)",
                            "stats": "medians, means, driest and wettest over usable years — overall (a year printed twice counted once) and per source; an overall statistic spans every source the table carries and says so where rendered",
                            "source_by_month": "which of the District's named sources a month falls in — by the month the District's note gives, or by the row's marker"},
        "is_not": "not rain at any parcel, not a recharge estimate, not a water-availability figure and not a district rule: a county's rainfall context from a station's record, a network average or a volunteer-gauge county average, each named as the District names it",
        "retention": "none needed — no personal data in these tables (Glasscock's per-year calendars, which list observers by name, are not read)",
        "not_read": {"glasscock_rainfall_calendars": "the District's per-year 'Rainfall Calendar' files (2016–2021) list its gauges by the observers' names; not read",
                     "spuwcd_2026_totals": "the District's '2026 Totals' PDF is a scanned image with no text layer; not read",
                     "hickory_current_year": "the District's Rainfall page carries the two historical tables and no current-year file"},
    }
    return {"meta": meta, "tables": tables}


def write(store: dict, out: str = OUT) -> None:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(store, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out + ".tmp", out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    store = build(download=not a.no_download)
    write(store, a.out)
    for t in store["tables"]:
        s = t["stats"]
        print(f"{t['district']} ({t['county']}): {s['years_printed']} year rows, {s['usable_years']} usable {s.get('usable_span')}, median {s.get('median_annual_in')} in, "
              f"driest {s.get('driest_year')}, wettest {s.get('wettest_year')}, latest complete {s['latest_complete_year']} {s['latest_complete_year_annual_in']} in; "
              f"flagged {s['years_whose_printed_annual_differs_from_their_months']}, incomplete {s['incomplete_years']}, notes {s['years_with_a_note_instead_of_figures']}, "
              f"trace {s['trace_months']}, implausible {s['implausible_values']}, twice {s['years_printed_twice']}")
    print(f"→ {a.out} ({os.path.getsize(a.out):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

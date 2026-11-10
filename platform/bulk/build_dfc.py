#!/usr/bin/env python3
"""Adopted desired future conditions (DFCs) of the 2021 joint groundwater
planning cycle, from TWDB's per-GMA summaries → data/water/dfc_2021.json.

What. Under Water Code §36.108 the districts of each groundwater management
area (GMA) adopt, for each relevant aquifer, a desired future condition —
the state of the aquifer they plan to (e.g. "no more than 30 feet of
average drawdown from 2010 to 2080") — and declare other aquifers
non-relevant with a justification. TWDB publishes one summary PDF per GMA
("GMA{n}_DFC_2021.pdf") listing the adopted conditions verbatim with the
aquifer, the county or district they apply to and the adoption date, and
the non-relevant aquifers with their location and justification. The
summaries are laid out several ways (a statement per aquifer; per county
and aquifer; per district and aquifer; a matrix of counties or districts
by aquifer holding a drawdown figure; a statement per county under a
GMA-wide statement). This builder reads each table by the whitespace
gutters between its data cells — the printed headers are centred over
the columns and cannot cut them — keeps every statement as written with
the file and page it came from, and parses a number only where the
wording is unambiguous: one figure of average drawdown or recovery in
feet, a share of storage remaining, the target year and the baseline
year. A statement carrying several figures (one per county) is kept
whole and not reduced to a number.

What it is not. A DFC is the districts' planning target for an aquifer
across a county or district — not a measurement at any well, not a
permit and not a ceiling on any parcel's pumping; the modeled available
groundwater (build_mag.py) is the pumping TWDB's model says achieves it.
GMA 5 (El Paso and Hudspeth counties, Hueco–Mesilla Bolson) has no
groundwater conservation district and so no joint planning and no
adopted DFC: that is not a missing file, and the meta says so.

Sources (read 2026-09-16):
  https://www.twdb.texas.gov/groundwater/dfc/2021jointplanning.asp
  https://www.twdb.texas.gov/groundwater/dfc/docs/summary/GMA{n}_DFC_2021.pdf  (n = 1..16; GMA 5 answers an HTML page)

Usage:
  python3 platform/bulk/build_dfc.py [--no-download] [--raw DIR] [--dump]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
import urllib.request

VERSION = "dfc-2021-2"
UA = "Mozilla/5.0 (ACRE AI; desired future conditions)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "dfc_2021.json")
RAW_DIR = os.path.join(ROOT, "data", "mag", "raw")            # shared with build_mag.py, which fetched the same files
SOURCE_BASE = "https://www.twdb.texas.gov/groundwater/dfc/docs/summary/"
PAGE = "https://www.twdb.texas.gov/groundwater/dfc/2021jointplanning.asp"
GMAS = list(range(1, 17))
NO_DISTRICTS = {5: ("no groundwater conservation district lies in GMA 5 (El Paso and Hudspeth counties; Hueco–Mesilla Bolson), so there is no joint "
                    "planning under Water Code §36.108 and no adopted desired future condition; TWDB's summary URL answers an HTML page. The area's "
                    "supply picture comes from Region E in the state water plan workbook and TWDB reports R-364 (Hudspeth County hydrogeology, 2005) "
                    "and R-324 (El Paso County, 1990).")}
DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
TITLE_RE = re.compile(r"Adopted Desired Future Conditions|Non-Relevant Aquifers")
FOOT_RE = re.compile(r"^\s*(\*+\s|[“\"]--|Note:|See the GMA|Page \d+ of)")
YEAR_RE = re.compile(r"\b(19\d\d|20\d\d)\b")
PERIOD_RE = re.compile(r"\b(19\d\d|20\d\d)\b.{0,40}?\b(19\d\d|20\d\d)\b")


def fetch(gma: int, raw_dir: str, do_download: bool) -> str | None:
    path = os.path.join(raw_dir, f"GMA{gma}_DFC_2021.pdf")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    if not do_download:
        return None
    os.makedirs(raw_dir, exist_ok=True)
    req = urllib.request.Request(SOURCE_BASE + f"GMA{gma}_DFC_2021.pdf", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, open(path + ".part", "wb") as fh:
            fh.write(resp.read())
        os.replace(path + ".part", path)
    except (OSError, ValueError) as exc:
        print(f"  GMA {gma}: {exc}", file=sys.stderr)
        return None
    return path


def is_pdf(path: str) -> bool:
    with open(path, "rb") as fh:
        return fh.read(5) == b"%PDF-"


def pages(path: str) -> list[str]:
    r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext exited {r.returncode}")
    return r.stdout.decode("utf-8", "replace").split("\f")


# ------------------------------------------------------------- layout reading

def tokens(line: str) -> list[tuple[str, int, int]]:
    """[(text, start, end)] for the runs of text separated by two or more spaces."""
    return [(m.group(0), m.start(), m.end()) for m in re.finditer(r"\S+(?: \S+)*", line)]


def classify(text: str) -> str | None:
    if text.startswith("Groundwater Conservation"):
        return "gcd"
    if text == "GCD/County":
        return "gcd_or_county"
    if text == "County":
        return "county"
    if text == "Aquifer":
        return "aquifer"
    if text.startswith("Desired Future Condition") or text == "DFC Statement":
        return "statement"
    if text.startswith("Date DFC"):
        return "date"
    if text == "Location":
        return "location"
    if text == "Justification":
        return "justification"
    return None


def gutters(body: list[str]) -> list[tuple[int, int]]:
    """Runs of character positions that are blank on every body line."""
    width = max((len(ln) for ln in body), default=0)
    runs, start = [], None
    for x in range(width + 1):
        free = all(x >= len(ln) or ln[x] == " " for ln in body)
        if free and start is None:
            start = x
        elif not free and start is not None:
            runs.append((start, x - 1))
            start = None
    if start is not None:
        runs.append((start, width))
    return runs


def cuts(labels: list[dict], body: list[str]) -> tuple[list[int], list[str]]:
    """The character position each column after the first starts at: the widest
    blank run between one header label's end and the next label's start."""
    runs = gutters(body)
    out, problems = [], []
    for i in range(len(labels) - 1):
        lo, hi = labels[i]["end"], labels[i + 1]["start"]
        cands = [r for r in runs if r[1] >= lo and r[0] <= hi]
        if not cands:
            out.append(hi)
            problems.append(f"no blank run between '{labels[i]['name']}' and '{labels[i + 1]['name']}'; cut at the label")
            continue
        best = max(cands, key=lambda r: (r[1] - r[0], r[0]))
        out.append(best[1] + 1)
    return out, problems


def blocks(lines: list[str]) -> list[list[str]]:
    out, cur = [], []
    for ln in lines:
        if ln.strip():
            cur.append(ln)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def split_at_dates(blk: list[str]) -> list[list[str]]:
    """A block holding several dated rows without blank lines between them
    (GMA 8's Edwards table) splits where each date line begins a row."""
    idx = [i for i, ln in enumerate(blk) if DATE_RE.search(ln)]
    if len(idx) < 2:
        return [blk]
    if idx[0] != 0:
        idx = [0] + idx
    return [blk[a:b] for a, b in zip(idx, idx[1:] + [len(blk)])]


def cell(blk: list[str], start: int, end: int | None, split_columns: bool = False) -> str | list[str]:
    parts = []
    for ln in blk:
        seg = ln[start:end] if end is not None else ln[start:]
        if split_columns:
            parts.extend(t for t, _, _ in tokens(seg))
        elif seg.strip():
            parts.append(re.sub(r"\s+", " ", seg.strip()))
    return parts if split_columns else " ".join(parts)


def title_aquifer(title: str) -> str | None:
    m = re.search(r"[—–]\s*(.+?)\s*$", title)
    if m:
        return m.group(1).strip()
    m = re.search(r"\(([^()]*?aquifers?[^()]*)\)\s*$", title, re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"\bfor the (.+?)\s*$", title)
    if m:
        return m.group(1).strip()
    return None


def statement_aquifer(stmt: str) -> str | None:
    """'0 feet of drawdown of the Gulf Coast Aquifer System' → 'Gulf Coast Aquifer System'; None unless the wording names one."""
    for pat in (r"(?:drawdown|recovery) of (?:the )?([A-Z][^,.]*?Aquifers?(?: System)?)\b", r"\bfor the ([A-Z][^,.]*?Aquifers?(?: System)?)\b"):
        m = re.search(pat, stmt)
        if m:
            return m.group(1).strip()
    return None


COUNTY_IN_RE = re.compile(r"\b(?:in|In|for|For) ((?:[A-Z][A-Za-z]+(?: [A-Z][a-z]+)?)(?:, (?:[A-Z][A-Za-z]+(?: [A-Z][a-z]+)?))*(?:,? and (?:[A-Z][A-Za-z]+(?: [A-Z][a-z]+)?))?) [Cc]ount(?:y|ies)\b")


def statement_counties(stmt: str) -> list[str]:
    """Counties a statement names in its own words ('in Kendall and Bandera
    counties', 'In Uvalde County:', 'for Gonzales County') — read only for
    rows that have no county column, so a GMA-wide table's county-specific
    condition is not attached to every county in the GMA."""
    out = []
    for m in COUNTY_IN_RE.finditer(stmt):
        for n in _names(m.group(1)):
            if n not in out:
                out.append(n)
    return out


def _date(text: str) -> str | None:
    m = DATE_RE.search(text or "")
    if not m:
        return None
    mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return _dt.date(y, mo, d).isoformat()
    except ValueError:
        return None


def _marker(text: str) -> tuple[str, str | None]:
    m = re.search(r"\s*(\*{1,3})\s*$", text)
    return (text[:m.start()].strip(), m.group(1)) if m else (text.strip(), None)


def county_keys(names: list[str]) -> list[str]:
    out = []
    for n in names:
        s = re.sub(r"\(.*?\)", "", n)
        s = re.sub(r"\s+-\s+[NS] of Red River", "", s)
        s = re.sub(r"\b[Cc]ount(?:y|ies)\b", "", s)
        for part in re.split(r",|&|\band\b", s):
            p = re.sub(r"\s+", " ", part).strip().lower()
            if p and p not in out:
                out.append(p)
    return out


def _names(text: str) -> list[str]:
    """'Childress, Foard,' → ['Childress', 'Foard']; 'Ward & Winkler' → both; 'Childress - N of Red River' stays one; case kept."""
    out = []
    for part in re.split(r",|&|\band\b", text):
        p = re.sub(r"\s+", " ", re.sub(r"\b[Cc]ount(?:y|ies)\b", "", part)).strip()
        if p:
            out.append(p)
    return out


def who(text) -> dict:
    """A county cell or a district cell as printed → {"counties": [...], "gcd": ..., "marker": ...}."""
    names = text if isinstance(text, list) else [text]
    counties, gcd, marker = [], None, None
    for raw in names:
        t, mk = _marker(raw)
        marker = marker or mk
        if not t:
            continue
        head, par = t, None
        m = re.match(r"^(.*?)\s*\((.*)\)\s*$", t)
        if m:
            head, par = m.group(1).strip(), m.group(2).strip()
        if par and "no district" in par.lower():
            counties.append(re.sub(r"\s+County$", "", head))
        elif par and re.search(r"count", par, re.I) and re.search(r"GCD|UWCD|District", head):
            gcd = head                                  # "Brazos Valley GCD (Brazos and Robertson counties)"
            counties.extend(_names(par))
        elif par and re.search(r"GCD|UWCD|District", par):
            counties.append(head)                       # "Pecos (Middle Pecos GCD)": the county, and its district
            gcd = gcd or par
        elif par:
            counties.append(t)                          # "Armstrong (partial)"
        elif re.search(r"\b(GCD|UWCD|CD|District|No\. \d+)$", head):
            gcd = t
        else:
            counties.extend(_names(t))
    return {"counties": counties, "gcd": gcd, "marker": marker}


# ------------------------------------------------------------- statement parsing

QUALIFIERS = r"\b(no more than|not more than|not to exceed|shall not exceed|approximately|at least|up to|no less than|maximum of)\b"


def parse_numbers(statement: str, period: tuple[int, int] | None = None, period_source: str | None = None) -> dict:
    """Numbers the wording states unambiguously; anything else is left out."""
    s = statement
    out: dict = {}
    tol = re.search(r"\(\+/-\s*(\d+(?:\.\d+)?)\s*(?:feet|foot|ft)\)", s, re.I)
    body = re.sub(r"\(\+/-[^)]*\)", "", s)
    feet = []
    for m in re.finditer(r"(?<![\d,])(\d+(?:\.\d+)?)[\s-]*(?:feet|foot|ft)\b(?!\s*(?:mean sea level|msl))", body, re.I):
        feet.append(float(m.group(1)))
    kind = None
    if re.search(r"recover|\brise\b", s, re.I) and not re.search(r"drawdown|decline", s, re.I):
        kind = "recovery"
    elif re.search(r"decrease", s, re.I) and re.search(r"saturated thickness", s, re.I):
        kind = "saturated thickness decrease"
    elif re.search(r"drawdown|decline", s, re.I):
        kind = "drawdown"
    if feet and kind:
        if len(set(feet)) == 1:
            out["feet"] = feet[0]
            out["feet_kind"] = kind
            if tol:
                out["tolerance_feet"] = float(tol.group(1))
        else:
            out["feet_note"] = "several figures in one statement; not reduced to one number"
    q = re.search(QUALIFIERS, s, re.I)
    if q and "feet" in out:
        out["qualifier"] = q.group(1).lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*percent(?: of)?(?: the)?\s+(volume in storage|average available drawdown|median available drawdown|saturated thickness)\b[^.]*?\bremain", s, re.I)
    if m:
        out["percent_remaining"] = float(m.group(1))
        out["percent_of"] = m.group(2).lower()
    if "feet" not in out and re.search(r"\bno (?:\(zero\) )?(?:net increase in )?(?:average )?(?:regional well )?(?:water level )?(?:drawdown|decline)\b", s, re.I):
        out["feet"] = 0.0
        out["feet_kind"] = "drawdown"
        out["qualifier"] = "no drawdown"
    years = [int(y) for y in YEAR_RE.findall(s)]
    if years:
        out["target_year"] = max(years)
        base = [y for y in years if y < out["target_year"]]
        if base:
            out["baseline_year"] = min(base)
        m = re.search(r"compared (?:to|with) (?:(?:aquifer |water )?levels in )?(\d{4})", s, re.I)
        if m:
            out["baseline_year"] = int(m.group(1))
    elif period:
        out["baseline_year"], out["target_year"] = period
        out["period_source"] = period_source or "table header"
    return out


def _period(text: str) -> tuple[int, int] | None:
    m = PERIOD_RE.search(text or "")
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return (a, b) if b > a else None


# ------------------------------------------------------------- one table

def read_table(gma: int, title: str, region: list[str], pno: int, fname: str) -> tuple[list[dict], list[str], list[str]]:
    """Records, footnotes and problems of one titled table on one page."""
    recs, problems = [], []
    is_nonrel = "Non-Relevant" in title
    # header block: from the title to the first data line
    if is_nonrel:
        h_end = next((i + 1 for i, ln in enumerate(region) if "Justification" in ln), None)
    else:
        h_end = next((i for i, ln in enumerate(region) if DATE_RE.search(ln)), None)
    if h_end is None:
        return recs, [], [f"GMA {gma} p{pno} '{title[:40]}': no data line found"]
    header = [ln for ln in region[:h_end] if ln.strip()]
    pre, hdr = [], []
    for ln in header:                                         # GMA 15 prints a GMA-wide statement and a period note above its header
        if pre and not classify_any(ln) and not re.match(r"^(GMA-wide|County DFCs)", ln.strip()) and not hdr and ln.startswith(" ") is False:
            pre.append(ln)
        elif re.match(r"^\s*(GMA-wide|County DFCs)", ln):
            pre.append(ln)
        elif pre and not hdr and not classify_any(ln):
            pre.append(ln)
        else:
            hdr.append(ln)
    hdr_text = " ".join(re.sub(r"\s+", " ", ln.strip()) for ln in hdr)
    period_note = None
    for ln in pre:
        t = ln.strip()
        if t.startswith("GMA-wide DFC statement:"):
            stmt = re.sub(r"\s+", " ", " ".join(x.strip() for x in pre[pre.index(ln):] if not x.strip().startswith("County DFCs"))).split("GMA-wide DFC statement:", 1)[1].strip()
            recs.append({"gma": gma, "table": "gma_wide", "title": title, "aquifer": statement_aquifer(stmt), "counties": [], "county_keys": [], "gcd": None,
                         "statement": stmt, "adopted": None, "page": pno, "file": fname, "parsed": parse_numbers(stmt)})
        elif t.startswith("County DFCs"):
            period_note = t
    matrix = (not is_nonrel) and bool(re.search(r"by Aquifer|Average Drawdown \(ft\)|Feet of Drawdown", hdr_text))
    labels, seen = [], set()
    for ln in hdr:
        for text, s, e in tokens(ln):
            key = classify(text)
            if key and key not in seen and not (matrix and key == "statement"):
                labels.append({"key": key, "name": text, "start": s, "end": e})
                seen.add(key)
    if matrix:
        if re.search(r"by Aquifer|Feet of Drawdown", hdr_text):
            for text, s, e in tokens(hdr[-1]):
                labels.append({"key": "value", "name": text, "start": s, "end": e})
        else:
            for ln in hdr:
                for text, s, e in tokens(ln):
                    if "Average Drawdown (ft)" in text:
                        labels.append({"key": "value", "name": title_aquifer(title) or text, "start": s, "end": e})
    labels.sort(key=lambda d: d["start"])
    if not labels or (not is_nonrel and not matrix and "statement" not in seen):
        return recs, [], [f"GMA {gma} p{pno} '{title[:40]}': header not understood: {hdr_text[:80]}"]
    # body and footnotes
    body, foot = [], []
    for ln in region[h_end:]:
        if not foot and FOOT_RE.match(ln):
            foot.append(ln)
        elif foot:
            foot.append(ln)
        else:
            body.append(ln)
    footnotes = []
    for ln in foot:
        t = ln.strip()
        if not t or t.startswith("Page "):
            continue
        if re.match(r"^(\*+\s|[“\"]--|Note:|See the GMA)", t) or not footnotes:
            footnotes.append(t)
        else:
            footnotes[-1] = footnotes[-1] + " " + t
    marker_notes = {}
    for n in footnotes:
        m = re.match(r"^(\*{1,3})\s+(.*)$", n)
        if m:
            marker_notes[m.group(1)] = m.group(2)
    nonblank = [ln for ln in body if ln.strip()]
    if not nonblank:
        return recs, footnotes, [f"GMA {gma} p{pno} '{title[:40]}': empty body"]
    col_cuts, probs = cuts(labels, nonblank)
    problems.extend(f"GMA {gma} p{pno}: {p}" for p in probs)
    spans = [(0 if i == 0 else col_cuts[i - 1], col_cuts[i] if i < len(col_cuts) else None) for i in range(len(labels))]
    rows = []
    for blk in blocks(body):
        rows.extend(split_at_dates(blk) if not is_nonrel else [blk])
    hdr_period = _period(" ".join(l["name"] for l in labels if l["key"] == "statement") + " " + " ".join(l["name"] for l in labels if l["key"] == "value") + " " + hdr_text)
    hdr_period = _period(period_note) if period_note else hdr_period
    derived_from = re.sub(r"\s+", " ", " ".join(t for ln in hdr for t, _, _ in tokens(ln) if t.startswith("Desired Future Condition") or "Drawdown" in t)).strip()
    for blk in rows:
        cells = {}
        for lab, (s, e) in zip(labels, spans):
            cells.setdefault(lab["key"], [])
            cells[lab["key"]].append((lab["name"], cell(blk, s, e, split_columns=lab["key"] in ("county",))))
        if is_nonrel:
            aq = cells.get("aquifer", [("", "")])[0][1]
            if not aq or aq.startswith("*"):
                problems.append(f"GMA {gma} p{pno}: non-relevant row without an aquifer: {cell(blk, 0, None)[:60]}")
                continue
            recs.append({"gma": gma, "table": "non_relevant", "title": title, "aquifer": aq, "location": cells.get("location", [("", "")])[0][1] or None,
                         "justification": cells.get("justification", [("", "")])[0][1] or None, "page": pno, "file": fname})
            continue
        adopted = _date(cells.get("date", [("", "")])[0][1])
        w = {"counties": [], "gcd": None, "marker": None}
        for key in ("county", "gcd", "gcd_or_county"):
            if key in cells:
                got = who(cells[key][0][1])
                w["counties"] += got["counties"]
                w["gcd"] = w["gcd"] or got["gcd"]
                w["marker"] = w["marker"] or got["marker"]
        note = marker_notes.get(w["marker"]) if w["marker"] else None
        if matrix:
            for name, val in cells.get("value", []):
                v, mk = _marker(val)
                v = DATE_RE.sub("", v).strip()
                if v in ("", "--", "—", "-"):
                    if mk and marker_notes.get(mk) and re.search(r"non-relevant", marker_notes[mk], re.I):
                        recs.append({"gma": gma, "table": "non_relevant", "title": title, "aquifer": name, "location": ", ".join(w["counties"]) or w["gcd"],
                                     "justification": marker_notes[mk], "page": pno, "file": fname})
                    continue
                try:
                    feet = float(v.replace(",", ""))
                except ValueError:
                    problems.append(f"GMA {gma} p{pno}: matrix cell not a number: {name} = {val!r}")
                    continue
                period, psrc = hdr_period, "table header"
                if note and _period(note):
                    period, psrc = _period(note), "table footnote"
                who_txt = ", ".join(w["counties"]) + (" County" if len(w["counties"]) == 1 else " counties") if w["counties"] else (w["gcd"] or "")
                stmt = f"{feet:g} feet of average drawdown{' from %d through %d' % period if period else ''}, {name}, {who_txt}".strip(", ")
                rec = {"gma": gma, "table": "matrix", "title": title, "aquifer": name, "counties": w["counties"], "county_keys": county_keys(w["counties"]),
                       "gcd": w["gcd"], "statement": stmt, "derived_from": derived_from, "adopted": adopted, "page": pno, "file": fname,
                       "parsed": {"feet": feet, "feet_kind": "drawdown", **({"baseline_year": period[0], "target_year": period[1], "period_source": psrc} if period else {})}}
                if note:
                    rec["note"] = note
                if mk and marker_notes.get(mk):
                    rec["cell_note"] = marker_notes[mk]
                recs.append(rec)
            continue
        stmt = cells.get("statement", [("", "")])[0][1]
        if not stmt or len(stmt) < 8:
            problems.append(f"GMA {gma} p{pno}: row without a statement: {cell(blk, 0, None)[:60]}")
            continue
        aq = cells.get("aquifer", [("", "")])[0][1] or title_aquifer(title) or statement_aquifer(stmt)
        rec = {"gma": gma, "table": "relevant", "title": title, "aquifer": aq or None, "counties": w["counties"], "county_keys": county_keys(w["counties"]),
               "gcd": w["gcd"], "statement": stmt, "adopted": adopted, "page": pno, "file": fname, "parsed": parse_numbers(stmt, hdr_period)}
        if not w["counties"] and not w["gcd"]:
            named = statement_counties(stmt)
            if named:
                rec["statement_counties"] = named
                rec["county_keys"] = county_keys(named)
        if period_note:
            rec["period_note"] = period_note
        if note:
            rec["note"] = note
        recs.append(rec)
    return recs, footnotes, problems


def classify_any(line: str) -> bool:
    return any(classify(t) for t, _, _ in tokens(line))


# ------------------------------------------------------------- per-file driver

def read_gma(gma: int, path: str) -> tuple[list[dict], dict, list[str]]:
    recs, problems, notes = [], [], []
    fname = os.path.basename(path)
    for pno, page in enumerate(pages(path), start=1):
        lines = page.split("\n")
        idx = [i for i, ln in enumerate(lines) if TITLE_RE.search(ln) and not FOOT_RE.match(ln)]
        for k, i in enumerate(idx):
            end = idx[k + 1] if k + 1 < len(idx) else len(lines)
            title = re.sub(r"\s+", " ", lines[i].strip())
            r, foot, probs = read_table(gma, title, lines[i + 1:end], pno, fname)
            recs.extend(r)
            problems.extend(probs)
            for n in foot:
                if n not in notes and not n.startswith("* Districts in a groundwater management area may"):
                    notes.append(n)
    revised = None
    for n in notes:
        if re.search(r"revis", n, re.I):
            ds = sorted(d for d in (_date(m.group(0)) for m in DATE_RE.finditer(n)) if d)
            if len(ds) >= 2:
                revised = ds[-1]
    if revised:
        for r in recs:
            if r["table"] in ("relevant", "matrix", "gma_wide"):
                r["revised"] = revised
    info = {"records": len(recs), "relevant": sum(1 for r in recs if r["table"] == "relevant"), "matrix": sum(1 for r in recs if r["table"] == "matrix"),
            "gma_wide": sum(1 for r in recs if r["table"] == "gma_wide"), "non_relevant": sum(1 for r in recs if r["table"] == "non_relevant"),
            "adopted_dates": sorted({r["adopted"] for r in recs if r.get("adopted")}), "revised": revised, "notes": notes,
            "status": "read" if recs else "no table read"}
    if not recs:
        problems.append(f"GMA {gma}: no table read")
    return recs, info, problems


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    records, problems, per_gma = [], [], {}
    for gma in GMAS:
        if gma in NO_DISTRICTS:
            per_gma[str(gma)] = {"records": 0, "status": "not applicable", "why": NO_DISTRICTS[gma]}
            continue
        path = fetch(gma, raw_dir, do_download)
        if not path or not is_pdf(path):
            per_gma[str(gma)] = {"records": 0, "status": "missing"}
            problems.append(f"GMA {gma}: no PDF on hand")
            continue
        recs, info, probs = read_gma(gma, path)
        problems.extend(probs)
        records.extend(recs)
        per_gma[str(gma)] = info
    meta = {"version": VERSION, "cycle": "2021 joint planning", "retrieved": _dt.date.today().isoformat(), "source_page": PAGE, "source_base": SOURCE_BASE,
            "records": len(records), "relevant": sum(1 for r in records if r["table"] in ("relevant", "matrix", "gma_wide")),
            "non_relevant": sum(1 for r in records if r["table"] == "non_relevant"), "gmas": per_gma, "problems": problems,
            "note": ("Each adopted desired future condition as TWDB's summary prints it, with the aquifer, the counties or district it names, the adoption "
                     "date (and the date of a later revision the summary notes) and the page; a matrix table's cell is written out as a statement and "
                     "marked derived_from; a footnote a row points to is carried as note. parsed holds only what the wording states outright (one "
                     "figure of drawdown or recovery in feet, a share of storage remaining, target and baseline years, the qualifier); a statement "
                     "with several figures keeps them in words. A DFC is a planning target for an aquifer over a county or district — not a "
                     "measurement at a well, a permit or a parcel's pumping.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "records": records}, fh, indent=0, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--raw", default=RAW_DIR)
    ap.add_argument("--dump", action="store_true", help="print every record read, for checking against the PDFs")
    a = ap.parse_args(argv)
    m = build(raw_dir=a.raw, do_download=not a.no_download)
    print(f"{m['records']} desired-future-condition records ({m['relevant']} adopted conditions, {m['non_relevant']} non-relevant declarations) → {OUT_PATH}")
    for g, v in m["gmas"].items():
        print(f"  GMA {g:>2}: " + ", ".join(f"{k}={v[k]}" for k in ("records", "relevant", "matrix", "gma_wide", "non_relevant", "adopted_dates", "revised", "status") if k in v))
    if m["problems"]:
        print("  problems:")
        for p in m["problems"]:
            print("   ", p)
    if a.dump:
        with open(OUT_PATH, encoding="utf-8") as fh:
            for r in json.load(fh)["records"]:
                whom = ", ".join(r.get("counties") or []) or r.get("gcd") or ""
                print(f"GMA{r['gma']:>2} p{r['page']} {r['table']:<12} {r.get('aquifer') or '':<45.45} {whom:<40.40} {r.get('adopted') or '':<10} {(r.get('statement') or r.get('justification') or '')[:90]}  {r.get('parsed', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

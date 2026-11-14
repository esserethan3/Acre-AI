#!/usr/bin/env python3
"""Total estimated recoverable storage (TERS) by county and aquifer, from
TWDB's per-GMA reports → data/water/ters.json.

What. Water Code §36.108(d) requires TWDB to give each groundwater
management area the total estimated recoverable storage of each aquifer
before its districts vote on desired future conditions. TWDB's reports
(GAM Tasks 13-025 through 13-038, GAM Run 12-025 and Task 15-006, the
aquifer assessments 14-01 and 16-01; 2013–2016) table, for each aquifer
in each GMA, the total storage volume in each county's and each district's
part of the aquifer and the 25 percent and 75 percent recoverable range
the rule (30 TAC §356.10) defines, in acre-feet, rounded as each table
states. This builder reads those tables from the PDFs (pdftotext -layout)
and keeps every row with its report, page and rounding note; GMA 1's 2013
report is superseded by its 2015 one and is not read; the High Plains UWCD
report (by county within one district) is a subset and is not read.

What it is not. TERS is a volume in storage at a point in time from
aquifer geometry and specific yield: not an annual supply, not a well
yield, not water available to any parcel, and — TWDB's own caveat — a
figure that ignores water levels dropping below wells, water quality,
subsidence and effects on streams. Modeled available groundwater
(build_mag.py) is the planning quantity; the site line says so.

Sources (read 2026-09-16):
  https://www.twdb.texas.gov/groundwater/management_areas/TERS.asp
  https://www.twdb.texas.gov/groundwater/docs/GAMruns/Task13-0nn.pdf, GR12-025.pdf, Task15-006.pdf; docs/AA/AA-14-01.pdf, AA16-01_TERS.pdf

Usage:
  python3 platform/bulk/build_ters.py [--no-download] [--dump]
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

VERSION = "ters-1"
UA = "Mozilla/5.0 (ACRE AI; recoverable storage)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "ters.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "twdb_ters")
BASE = "https://www.twdb.texas.gov/groundwater/docs/"
PAGE = "https://www.twdb.texas.gov/groundwater/management_areas/TERS.asp"
# TWDB's TERS page table (read 2026-09-16): id, file, date, GMAs. GMA 5 has no districts and no report.
REPORTS = [
    ("GMA01_TERS_Task15-006", "GAMruns/Task15-006.pdf", "2015-12-17", [1]),
    ("GMA02_TERS", "GAMruns/Task13-026.pdf", "2013-09-19", [2]),
    ("GMA03_TERS", "GAMruns/Task13-027.pdf", "2013-09-19", [3]),
    ("GMA04_TERS", "GAMruns/Task13-028.pdf", "2014-01-15", [4]),
    ("GMA06_TERS", "GAMruns/Task13-029.pdf", "2013-09-19", [6]),
    ("GMA07_TERS", "GAMruns/Task13-030.pdf", "2013-10-02", [7]),
    ("GMA08_TERS", "GAMruns/Task13-031.pdf", "2014-01-15", [8]),
    ("GMA09_TERS", "GAMruns/Task13-032.pdf", "2013-10-02", [9]),
    ("GMA10_TERS", "GAMruns/Task13-033.pdf", "2013-08-20", [10]),
    ("AA 16-01 TERS", "AA/AA16-01_TERS.pdf", "2016-12-09", [10]),
    ("AA_Leona_Gravel", "AA/AA-14-01.pdf", "2014-03-20", [10, 13]),
    ("GMA11_TERS", "GAMruns/Task13-034.pdf", "2014-04-02", [11]),
    ("GMA12_TERS_Ver2", "GAMruns/Task13-035_v2.pdf", "2014-05-16", [12]),
    ("GMA13_TERS", "GAMruns/Task13-036revised.pdf", "2013-07-15", [13]),
    ("GMA14_TERS", "GAMruns/Task13-037.pdf", "2014-06-09", [14]),
    ("GMA15_TERS", "GAMruns/Task13-038.pdf", "2014-01-15", [15]),
    ("GMA16_TERS", "GAMruns/GR12-025.pdf", "2013-03-28", [16]),
]
NOT_READ = {"GMA01_TERS_Task13-025": "superseded by GAM Task 15-006", "High Plains UWCD No. 1 TERS (Task13-042)": "by county within one district; a subset of GMA 1 and 2's tables"}
TITLE_RE = re.compile(r"^\s*TABLE\s+(\d+)[.:]\s*(.*)$", re.I)
NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?![\w,.])")
HEADER_TOKEN = re.compile(r"^(county|storage|total storage|groundwater|conservation|district(\s*\(gcd\))?|conservation district|groundwater conservation( district)?|"
                          r"\(acre-feet\)|\(gcd\)|(25|75) ?(percent|%) of( total)?( storage)?|total storage \(acre-feet\)|per year)$", re.I)


class _HeaderRe:
    """Matches a column-header line: every run of text (split at two or more spaces) is a header word."""

    @staticmethod
    def search(line: str):
        toks = [t for t in re.split(r"\s{2,}", line.strip()) if t]
        if not toks:
            return None
        return True if all(HEADER_TOKEN.match(t) for t in toks) else None


HEADER_RE = _HeaderRe()


def fetch(rel: str, raw_dir: str, do_download: bool) -> str | None:
    path = os.path.join(raw_dir, os.path.basename(rel))
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    if not do_download:
        return None
    os.makedirs(raw_dir, exist_ok=True)
    req = urllib.request.Request(BASE + rel, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp, open(path + ".part", "wb") as fh:
            fh.write(resp.read())
        os.replace(path + ".part", path)
    except (OSError, ValueError) as exc:
        print(f"  {rel}: {exc}", file=sys.stderr)
        return None
    return path


def pages(path: str) -> list[str]:
    r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError(f"pdftotext exited {r.returncode}")
    return r.stdout.decode("utf-8", "replace").split("\f")


def _title(lines: list[str], i: int) -> tuple[str, int]:
    """The table title starting at lines[i], joined over its continuation lines; returns (text, index after)."""
    m = TITLE_RE.match(lines[i])
    assert m is not None
    parts = [m.group(2).strip()]
    j = i + 1
    while j < len(lines) and lines[j].strip() and len(NUM_RE.findall(lines[j])) < 3 and not (HEADER_RE.search(lines[j]) and len(lines[j].strip()) < 45):
        parts.append(lines[j].strip())
        j += 1
    return re.sub(r"\s+", " ", " ".join(parts)), j


def aquifer_of(title: str) -> str | None:
    t = re.sub(r"\s+", " ", title)
    t = re.sub(r"\s+DETERMINED AS RELEVANT", "", t, flags=re.I)
    m = re.search(r"\bFOR (?:THE )?(.+?)(?: AQUIFER SYSTEM| AQUIFER| FORMATION)?(?: BY COUNTY)?(?: FOR THE | WITHIN | IN |, )", t, re.I)
    if not m:
        return None
    a = m.group(1).strip().rstrip(",")
    a = re.sub(r"\s*\d+$", "", a)                      # a footnote digit glued to the last word
    return a.title().replace("(Bfz)", "(BFZ)").replace("-San Saba", "-San Saba")


def kind_of(title: str) -> str | None:
    t = title.upper()
    if "BY COUNTY" in t:
        return "county"
    if "GROUNDWATER CONSERVATION DISTRICT" in t or "CONSERVATION DISTRICT" in t:
        return "district"
    return None


def gma_of(title: str) -> int | None:
    m = re.search(r"GROUNDWATER MANAGEMENT AREA (\d+)", title, re.I)
    return int(m.group(1)) if m else None


def rounding_of(title: str) -> str | None:
    m = re.search(r"ROUNDED (?:TO|WITHIN) ([A-Z ]+?(?:DIGITS|FIGURES|PERCENT OF THE TOTAL))|Rounding of the total storage estimates is to ([a-z ]+ figures)", title, re.I)
    return (m.group(1) or m.group(2)).strip().lower() if m else None


def _clean_name(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(?<=[A-Za-z)])\d{1,2}\b", "", s)          # a footnote digit glued to a word ("UWCD10"); "No.1" keeps its digit
    s = re.sub(r"\b(GCD|UWCD|WCD|UWD|District|Authority) \d\b", r"\1", s)   # "Jeff Davis Co. UWCD 7": a superscript set off by a space
    return re.sub(r"\s+", " ", s).strip()


FRAGMENT_RE = re.compile(r"^((GCD|UWCD|WCD|WD|CD|UWD|District|Conservation|Groundwater|Underground|Water|Authority|County|Subsidence|Ground|&|No\.?\s*\d*|\d+)\s*)+$", re.I)
STOP_RE = re.compile(r"^\s*(REFERENCES|LIMITATIONS|Tables? \d+ (and \d+ )?summari|The total estimated|Note:|UWCD is|WD =|GCD =|UWCD =|FIGURE \d|\d+\s+(The|Note|UWCD|WD|GCD))", re.I)
SKIP_RE = re.compile(r"^\s*(GAM (Task|Run)|Aquifer Assessment|Page \d+ of|(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}\s*$)", re.I)


def read_rows(lines: list[str], start: int) -> tuple[list[dict], int]:
    """Rows (name, total, p25, p75) from the header's end to the table's end,
    across page breaks. pdftotext prints a row's figures on its label's
    line, or on the line above the label when the cell text sits lower than
    the figures; a long label wraps onto the line before or after its
    figures; a Total row may split its figures over two lines. A row is
    closed when its label and its three figures have met; the Total row
    ends the table."""
    rows: list[dict] = []
    i, n = start, len(lines)
    first_seen = False
    pending_nums: list[int] | None = None       # figures printed above their label
    held: str | None = None                      # a label (or fragment) waiting for figures or for the next line to say what it is
    in_prose = False

    def close(name: str, vals: list[int]) -> bool:
        rows.append({"name": _clean_name(name), "total_af": vals[0], "p25_af": vals[1], "p75_af": vals[2]})
        return _clean_name(name).lower().startswith("total")

    def fragment(t: str) -> bool:
        return bool(rows) and bool(FRAGMENT_RE.match(t.strip()))

    while i < n:
        ln = lines[i]
        s = ln.strip()
        if TITLE_RE.match(ln) or STOP_RE.match(ln):
            break
        if not s or SKIP_RE.match(ln):
            in_prose = in_prose and bool(s)
            i += 1
            continue
        if re.match(r"^\s*\d{1,2}\s*$", ln):                   # a footnote marker on its own line ("No." + "1" keeps it)
            if rows and rows[-1]["name"].endswith("No.") and held is None and pending_nums is None and len(s) == 1:
                rows[-1]["name"] += " " + s
            i += 1
            continue
        nums = NUM_RE.findall(ln)
        if len(nums) < 3 and not HEADER_RE.search(ln) and (len(s) > 60 or in_prose):   # a footnote's prose, mid-table at a page break
            in_prose = True
            i += 1
            continue
        in_prose = False
        held_nums = [x for x in (NUM_RE.findall(held) if held else []) if "," in x]      # "Total 25,560,000" continued below; never a header's "25"
        if held and held_nums and nums and len(held_nums) + len(nums) >= 3 and not HEADER_RE.search(ln):
            allnums = held_nums + nums                          # "Total 25,560,000" / "6 6,390,000 19,170,000"
            if len(allnums) > 3 and len(allnums[-3]) == 1 and len(allnums) - 3 <= 1:
                allnums = allnums[:len(held_nums)] + nums[1:]
            if len(allnums) >= 3:
                name = held[:held.find(held_nums[0])].strip()
                held = None
                first_seen = True
                if close(name, [int(x.replace(",", "")) for x in allnums[:3]]):
                    return rows, i + 1
                i += 1
                continue
        if len(nums) >= 3 and not HEADER_RE.search(ln):
            first_seen = True
            name = ln[:ln.find(nums[-3])].strip()
            vals = [int(x.replace(",", "")) for x in nums[-3:]]
            if held is not None:
                if fragment(held) and name:
                    rows[-1]["name"] = _clean_name(rows[-1]["name"] + " " + held)
                elif fragment(held) and not name and pending_nums is None:
                    rows[-1]["name"] = _clean_name(rows[-1]["name"] + " " + held)
                else:
                    name = (held + " " + name).strip()         # "High Plains UWCD" / "No.1 31,000,000"
                held = None
            if not name:
                if pending_nums is None:
                    pending_nums = vals                       # figures above their label
                    i += 1
                    continue
                name = "?"
            if close(name, vals):
                return rows, i + 1
            i += 1
            continue
        if HEADER_RE.search(ln) or (not first_seen and len(s) < 3):
            i += 1
            continue
        # a label line
        if pending_nums is not None:                          # figures printed above: this is their label
            name = (held + " " + s).strip() if held else s
            held = None
            done = close(name, pending_nums)
            pending_nums = None
            if done:
                return rows, i + 1
            i += 1
            continue
        if held is None and fragment(s):                      # "GCD" / "District" / "Authority" under the row just closed
            rows[-1]["name"] = _clean_name(rows[-1]["name"] + " " + s)
            i += 1
            continue
        held = (held + " " + s) if held else s
        i += 1
    if held and fragment(held):
        rows[-1]["name"] = _clean_name(rows[-1]["name"] + " " + held)
    return rows, i


def read_report(rep: tuple, path: str) -> tuple[list[dict], list[dict], list[str]]:
    rid, rel, date, gmas = rep
    recs, tables, problems = [], [], []
    fname = os.path.basename(rel)
    lines, page_of = [], []
    for pno, page in enumerate(pages(path), start=1):
        for ln in page.split("\n"):
            lines.append(ln)
            page_of.append(pno)
    i = 0
    while i < len(lines):
        if tm := TITLE_RE.match(lines[i]):
            tno = tm.group(1)
            pno = page_of[i]
            title, j = _title(lines, i)
            if "RECOVERABLE STORAGE" not in title.upper():
                i = j
                continue
            kind, aq, gma = kind_of(title), aquifer_of(title), gma_of(title)
            if not kind or not aq:
                problems.append(f"{rid} table {tno} p{pno}: title not understood: {title[:90]}")
                i = j
                continue
            rows, k = read_rows(lines, j)
            total = next((r for r in rows if r["name"].lower().startswith("total")), None)
            body = [r for r in rows if not r["name"].lower().startswith("total")]
            if not body:
                problems.append(f"{rid} table {tno} p{pno}: no rows read ({title[:60]})")
            if total and body:
                ssum = sum(r["total_af"] for r in body)
                if abs(ssum - total["total_af"]) > max(0.02 * total["total_af"], 1):
                    problems.append(f"{rid} table {tno} p{pno}: rows sum {ssum:,} but the table's Total is {total['total_af']:,} ({title[:50]})")
            if kind == "district":
                for r in body:
                    if not re.search(r"(GCD|UWCD|WCD|UWD|ASRCD|CD|District|Authority|No\.?\s*\d)$", r["name"]) and not re.match(r"^(no |non-)", r["name"], re.I):
                        problems.append(f"{rid} table {tno} p{pno}: district row named {r['name']!r} does not read as a district")
            if any(r["name"] in ("?", "") for r in body):
                problems.append(f"{rid} table {tno} p{pno}: a row without a label ({title[:50]})")
            tgma = gma or (gmas[0] if len(gmas) == 1 else None)
            tables.append({"report": rid, "table": int(tno), "page": pno, "kind": kind, "aquifer": aq, "gma": tgma, "rows": len(body),
                           "total": total and {k2: total[k2] for k2 in ("total_af", "p25_af", "p75_af")}, "title": title})
            for r in body:
                rec = {"gma": tgma, "aquifer": aq, "kind": kind, "name": r["name"], "total_af": r["total_af"], "p25_af": r["p25_af"], "p75_af": r["p75_af"],
                       "rounding": rounding_of(title), "report": rid, "report_date": date, "file": fname, "table": int(tno), "page": pno}
                if kind == "county":
                    rec["county_key"] = re.sub(r"[^a-z]", "", re.sub(r"\s+county$", "", r["name"].lower()))
                recs.append(rec)
            i = max(k, j)
            continue
        i += 1
    return recs, tables, problems


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    records, tables, problems, reports = [], [], [], []
    for rep in REPORTS:
        rid, rel, date, gmas = rep
        path = fetch(rel, raw_dir, do_download)
        if not path:
            problems.append(f"{rid}: no PDF on hand")
            reports.append({"id": rid, "file": os.path.basename(rel), "date": date, "gmas": gmas, "status": "missing"})
            continue
        recs, tbls, probs = read_report(rep, path)
        records.extend(recs)
        tables.extend(tbls)
        problems.extend(probs)
        reports.append({"id": rid, "file": os.path.basename(rel), "date": date, "gmas": gmas, "url": BASE + rel, "tables": len(tbls),
                        "county_rows": sum(1 for r in recs if r["kind"] == "county"), "district_rows": sum(1 for r in recs if r["kind"] == "district"),
                        "aquifers": sorted({r["aquifer"] for r in recs}), "status": "read" if recs else "no table read"})
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "source_page": PAGE, "reports": reports, "not_read": NOT_READ,
            "records": len(records), "county_rows": sum(1 for r in records if r["kind"] == "county"), "district_rows": sum(1 for r in records if r["kind"] == "district"),
            "counties": len({r["county_key"] for r in records if r.get("county_key")}), "tables": tables, "problems": problems, "units": "acre-feet",
            "note": ("Each row as the report's table prints it: the total storage volume in the county's or district's part of the aquifer within the GMA, "
                     "and 25 and 75 percent of it (the recoverable range 30 TAC §356.10 defines), rounded as the table's title states. A point-in-time "
                     "volume from aquifer geometry and specific yield: not an annual supply, not a well yield, not water available to a parcel; TWDB's "
                     "reports say the estimate ignores water levels dropping below wells, water quality, subsidence and stream effects. GMA 5 has no "
                     "districts and no report.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "records": records}, fh, indent=0, ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--dump", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['records']} TERS rows ({m['county_rows']} county, {m['district_rows']} district; {m['counties']} counties) → {OUT_PATH}")
    for r in m["reports"]:
        print(f"  {r['id']:<24} {r['date']} GMA {r['gmas']}: tables={r.get('tables')} county={r.get('county_rows')} district={r.get('district_rows')} aquifers={r.get('aquifers')}")
    if m["problems"]:
        print("  problems:")
        for p in m["problems"]:
            print("   ", p)
    if a.dump:
        with open(OUT_PATH, encoding="utf-8") as fh:
            for r in json.load(fh)["records"]:
                print(f"GMA{r['gma']!s:>4} {r['kind']:<8} {r['aquifer']:<32.32} {r['name']:<40.40} {r['total_af']:>15,} {r['p25_af']:>15,} {r['p75_af']:>15,}  {r['report']} t{r['table']} p{r['page']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

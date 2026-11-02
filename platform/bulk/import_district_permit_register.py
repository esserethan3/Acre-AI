#!/usr/bin/env python3
"""A groundwater district's permit register, imported as AGGREGATES ONLY
→ data/water/district_permit_registers/<slug>.json.

    python3 platform/bulk/import_district_permit_register.py --district "Post Oak Savannah GCD" \\
        --file response.xlsx --received 2026-10-15 \\
        [--sheet NAME] [--map use=Use,volume="Permitted Amount (AF/yr)",county=County,aquifer=Aquifer,status=Status] \\
        [--unit af|gal|mg] [--request-ref PIR-...]

THE IMPORT PATH, BUILT BEFORE ANY REGISTER ARRIVES. Exactly one register is
held today (the Edwards Aquifer Authority's, read_eaa_permits.py), and the
locator (fetch_district_permit_registers.py) says which other districts
publish one and which will have to be asked. Whichever way a list comes —
downloaded from a district's site, or as the answer to a records request —
this is how it enters, and the rule it enters under is the EAA's:

  HOLDER NAMES, PERMIT NUMBERS AND PER-PERMIT VOLUMES ARE NEVER CARRIED.
  The register is reduced at the row it is read to counts, sums and a size
  distribution per use, county and aquifer. A per-permit volume is a
  quasi-identifier — a district's largest municipal permit IS the city — and
  the project's standing rule keeps holders out of every store, memo, index,
  tile and answer. Anyone who needs a named holder reads the district's own
  page, which is where the authoritative answer lives.

WHAT IS KEPT PER ROW: use class (as the district spells it, and a folded
class), county, aquifer, status, and the permitted volume in acre-feet a
year. WHAT IS NEVER KEPT: any column whose header names a holder, owner,
permittee, applicant, address, permit or well number, or tract; those
columns are dropped by name before a value is read, and the dropped headers
are listed in the store so the drop is auditable.

PERMITTED IS NOT PUMPED. A register states what may be produced. Where a
district also publishes production, that is a different file and a different
importer; this store carries nothing about actual use and says so.

A DISTRICT'S PRODUCER SHEETS (--producer-sheets FILE ...). Some districts keep
the permit totals and the reported production in one workbook a year: a block
per producer, the producer's permit total beside its months, and the sheet's
own totals at the foot. Lost Pines GCD answered its records request that way on
2026-11-02 (LPGCD_WProd2021-2025.xls). Each year enters as AGGREGATES: the
sheet's own printed totals (the permits' total, acre-feet pumped, acre-feet
exported), the same sums taken over every producer row, how many producer rows
the sheet's printed pumped total adds up, and a size distribution of the permit
totals. No label is read and no producer's figure is kept; a sum over fewer
than three producer rows is not carried, since it could be one producer's.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(ROOT, "data", "water", "district_permit_registers")

# Columns the importer will NOT read, matched on the folded header. A header
# naming a holder in any of these ways is dropped before its values are seen.
DROP = re.compile(r"(holder|owner|permittee|applicant|name|address|street|city\b|zip|phone|email|contact|"
                  r"permit\s*(?:no|num|number|id|#)|well\s*(?:no|num|number|id|#)|tract|legal|abstract|survey\s*(?:no|num)|"
                  r"parcel|account|lat|lon|coord|location)", re.I)
# The fields this store keeps, and the header spellings that mean them.
FIELDS = {
    "use": ("use", "use type", "type of use", "purpose", "use class", "water use", "permitted use", "category"),
    "volume": ("permitted amount", "permitted volume", "authorized amount", "authorized volume", "annual production",
               "permitted af", "af/yr", "acre-feet", "acre feet", "amount", "volume", "gallons per year", "gal/yr",
               "permitted production", "allocation", "annual withdrawal"),
    "county": ("county",),
    "aquifer": ("aquifer", "formation", "source aquifer"),
    "status": ("status", "permit status", "active"),
    "term_end": ("expiration", "expires", "expiration date", "term end", "end date"),
}
UNIT_TO_AF = {"af": 1.0, "gal": 1.0 / 325851.0, "mg": 1000000.0 / 325851.0}
# Use classes, folded the way the water-use survey folds them.
USE_CLASS = [("municipal", r"munic|public\s*supply|pws|city|utility|water\s*supply\s*corp|wsc|domestic\s*supply"),
             ("irrigation", r"irrig|agric|farm|crop"),
             ("industrial", r"indust|manufact|commercial|mining|oil|gas|power|steam|electric"),
             ("livestock", r"livestock|stock|cattle|ranch|dairy|poultry"),
             ("domestic", r"domestic|household|residential"),
             ("recreation", r"recreat|golf|park|amenity"),
             ("other", r".")]
BINS = [(0, 10), (10, 50), (50, 100), (100, 500), (500, 1000), (1000, 5000), (5000, 10000), (10000, float("inf"))]


def _fold(h) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(h or "").lower()).strip()


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def map_columns(header: list, explicit: dict | None = None) -> tuple[dict, list]:
    """(field → column, dropped columns). Explicit --map wins; a column whose
    header names a holder is dropped even when --map points at it."""
    explicit = explicit or {}
    folded = {h: _fold(h) for h in header}
    dropped = [h for h, f in folded.items() if DROP.search(f)]
    cols: dict[str, str] = {}
    for f, col in explicit.items():
        if col in header and col not in dropped:
            cols[f] = col
    for f, spellings in FIELDS.items():
        if f in cols:
            continue
        for h, fh in folded.items():
            if h in dropped:
                continue
            if any(fh == sp or (len(sp) > 4 and sp in fh) for sp in spellings):
                cols[f] = h
                break
    return cols, dropped


def read_rows(path: str, sheet: str | None = None) -> tuple[list, list]:
    if path.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
        it = ws.iter_rows(values_only=True)
        header = [str(c).strip() if c is not None else "" for c in next(it)]
        rows = [dict(zip(header, r)) for r in it if any(c is not None and str(c).strip() for c in r)]
        return header, rows
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        header = list(rd.fieldnames or [])
        return header, [r for r in rd if any((v or "").strip() for v in r.values())]


def _num(v) -> float | None:
    s = re.sub(r"[^0-9.\-]", "", str(v or ""))
    try:
        return float(s) if s not in ("", "-", ".") else None
    except ValueError:
        return None


def _use_class(u: str) -> str:
    for cls, pat in USE_CLASS:
        if re.search(pat, u or "", re.I):
            return cls
    return "other"


def build(district: str, header: list, rows: list, received: str, request_ref: str | None, source_file: str,
          sha: str, unit: str, explicit_map: dict | None = None, source_url: str | None = None) -> dict:
    cols, dropped = map_columns(header, explicit_map)
    if "volume" not in cols:
        raise SystemExit(f"no permitted-volume column found (columns were {header}); pass --map volume=<column>")
    factor = UNIT_TO_AF[unit]
    n = 0
    unread = 0
    by_use: dict[str, dict] = {}
    by_county: dict[str, dict] = {}
    by_aquifer: dict[str, dict] = {}
    by_status: dict[str, int] = {}
    uses_as_spelled: dict[str, str] = {}
    bins = {f"{lo}-{'' if hi == float('inf') else hi}": 0 for lo, hi in BINS}
    vols: list[float] = []

    def add(bucket: dict, key: str, af: float) -> None:
        b = bucket.setdefault(key, {"permits": 0, "permitted_af_per_year": 0.0})
        b["permits"] += 1
        b["permitted_af_per_year"] += af

    for r in rows:
        g = lambda f: (str(r.get(cols[f]) or "").strip() if f in cols else "")   # noqa: E731
        v = _num(r.get(cols["volume"]))
        if v is None:
            unread += 1
            continue
        af = v * factor
        n += 1
        vols.append(af)
        use_raw = g("use") or "unstated"
        cls = _use_class(use_raw) if g("use") else "unstated"
        uses_as_spelled.setdefault(use_raw, cls)
        add(by_use, cls, af)
        add(by_county, (g("county") or "unstated").title(), af)
        add(by_aquifer, g("aquifer") or "unstated", af)
        st = g("status") or "unstated"
        by_status[st] = by_status.get(st, 0) + 1
        for lo, hi in BINS:
            if lo <= af < hi:
                bins[f"{lo}-{'' if hi == float('inf') else hi}"] += 1
                break
    for b in (by_use, by_county, by_aquifer):
        for v in b.values():
            v["permitted_af_per_year"] = round(v["permitted_af_per_year"], 3)
    vols.sort()
    total = round(sum(vols), 3)
    return {"meta": {
        "version": "district-permit-register-1", "district": district, "received": received, "retrieved": received,
        "request_ref": request_ref, "source_file": os.path.basename(source_file), "source_sha256": sha,
        "source_url": source_url, "imported": _dt.date.today().isoformat(),
        "unit_as_received": unit, "columns_read": cols, "columns_dropped_by_name": dropped,
        "columns_ignored": [h for h in header if h not in cols.values() and h not in dropped],
        "rows": len(rows), "permits_counted": n, "rows_without_a_readable_volume": unread,
        "what_is_not_here": "no holder, permit number, well number, address, tract or per-permit volume — dropped at the row; "
                            "and nothing about what was PUMPED: a register states what may be produced",
        "is_not": "not a statement that any tract holds a permit, not water available to a parcel, not actual production",
    }, "totals": {"permits": n, "permitted_af_per_year": total,
                  "median_permit_af": vols[len(vols) // 2] if vols else None,
                  "largest_permit_share": round(vols[-1] / total, 4) if vols and total else None,
                  "largest_permit_share_note": "the share alone — a single volume would name its holder"},
        "by_use": dict(sorted(by_use.items())), "uses_as_spelled_by_the_district": uses_as_spelled,
        "by_county": dict(sorted(by_county.items())), "by_aquifer": dict(sorted(by_aquifer.items())),
        "by_status": dict(sorted(by_status.items())), "size_distribution_af": bins}


# ---------------------------------------------------------------- a district's producer sheets, one workbook a year
AF_GAL = 325851.0
MIN_ROWS = 3                       # a sum over fewer producer rows than this is not carried: it could be one producer's
_UNITS = re.compile(r"gal\.?/1000", re.I)
_LABELS = {"permitted": "operating permit total af", "pumped": "acre ft. pumped ytd", "exported": "acre ft. exported ytd",
           "share": "ytd pumping % of permited total"}


def _xlsx(path: str) -> str:
    """An .xls workbook converted to .xlsx by LibreOffice in a fresh temporary folder (openpyxl reads only .xlsx)."""
    if not path.lower().endswith(".xls"):
        return path
    import shutil
    import subprocess
    import tempfile
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise SystemExit(f"{path}: an .xls workbook needs LibreOffice (soffice) to convert it; or save it as .xlsx first")
    out = tempfile.mkdtemp(prefix="producer_sheet_")
    subprocess.run([soffice, "--headless", "--norestore", "--convert-to", "xlsx", "--outdir", out, os.path.abspath(path)],
                   check=True, capture_output=True, timeout=300, cwd=out)
    conv = os.path.join(out, os.path.splitext(os.path.basename(path))[0] + ".xlsx")
    if not os.path.exists(conv):
        raise SystemExit(f"{path}: LibreOffice did not convert it")
    return conv


def _n(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _refs(formula, col: str) -> set[int]:
    """The rows of column col a formula adds: O6+O9 and O6:O9 alike."""
    f = str(formula or "")
    rows = {int(x) for x in re.findall(rf"(?<![A-Z]){col}(\d+)", f)}
    for a, b in re.findall(rf"(?<![A-Z]){col}(\d+):{col}(\d+)", f):
        rows |= set(range(int(a), int(b) + 1))
    return rows


def producer_year(rows: list[list], formulas: dict | None = None) -> dict:
    """One year's aggregates from a producer sheet's cell values (rows, first row = sheet row 1) and, where the workbook
    keeps them, its formulas ({"O59": "=SUM(O6+O9)", ...}). Layout (Lost Pines GCD's): a title naming the year; a header
    row whose third cell is January; per producer a label row (never read) and a units row: col A the permit total in
    acre-feet a year, col B 'Gal./1000', C-N the months and O the year in thousands of gallons, P the year in acre-feet;
    at the foot the sheet's own totals beside their labels."""
    rows = [list(r) + [None] * max(0, 19 - len(r)) for r in rows]
    title = next((str(c) for r in rows[:4] for c in r if isinstance(c, str) and re.search(r"\b(19|20)\d{2}\b", c)), "")
    year = int(re.search(r"\b((?:19|20)\d{2})\b", title).group(1)) if title else None
    hdr = next((i for i, r in enumerate(rows) if isinstance(r[2], str) and r[2].strip().lower() == "january"), None)
    if hdr is None or year is None:
        raise SystemExit("not a producer sheet: no title naming the year, or no header row with the months")
    units = [i for i, r in enumerate(rows) if i > hdr and isinstance(r[1], str) and _UNITS.fullmatch(r[1].strip())]
    if not units:
        raise SystemExit("not a producer sheet: no producer row with its 'Gal./1000' unit")
    printed, where = {}, {}
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            lab = re.sub(r"\s+", " ", c.strip().lower()) if isinstance(c, str) else ""
            for k, want in _LABELS.items():
                if lab != want or k in printed:
                    continue
                if k == "permitted":
                    v, at = (_n(rows[i + 1][j]), (i + 1, j)) if i + 1 < len(rows) else (None, None)
                elif k == "share":
                    v, at = (_n(r[j - 1]), (i, j - 1)) if j else (None, None)
                else:
                    at = next(((i, x) for x in range(j + 1, len(r)) if _n(r[x]) is not None), None)
                    v = _n(r[at[1]]) if at else None
                if v is not None:
                    printed[k], where[k] = v, at
    ok = {"months_sum_to_year": 0, "year_converts_to_acre_feet": 0, "share_of_permit_matches": 0}
    permits, af_all, months = [], 0.0, [0.0] * 12
    for i in units:
        r = rows[i]
        permit, ytd, af = _n(r[0]), _n(r[14]), _n(r[15])
        ms = [_n(x) or 0.0 for x in r[2:14]]
        months = [a + b for a, b in zip(months, ms)]
        ok["months_sum_to_year"] += ytd is not None and abs(sum(ms) - ytd) <= max(1.0, 0.001 * abs(ytd))
        ok["year_converts_to_acre_feet"] += ytd is not None and af is not None and abs(ytd * 1000 / AF_GAL - af) <= max(0.05, 0.002 * abs(af))
        pct = _n(r[17])
        ok["share_of_permit_matches"] += bool(permit and af is not None and pct is not None and abs(af / permit - pct) <= 0.002)
        if permit:
            permits.append(permit)
        af_all += af or 0.0
    bins = {f"{lo}-{'' if hi == float('inf') else hi}": 0 for lo, hi in BINS}
    for v in permits:
        for lo, hi in BINS:
            if lo <= v < hi:
                bins[f"{lo}-{'' if hi == float('inf') else hi}"] += 1
                break
    y = {"year": year, "title": re.sub(r"\s+", " ", title).strip(), "producer_rows": len(units),
         "producer_rows_with_a_permit_total": len(permits), "months_with_production": sum(1 for m in months if m > 0),
         "printed": {"permitted_af_per_year": printed.get("permitted"), "pumped_af": printed.get("pumped"),
                     "exported_af": printed.get("exported"), "pumped_share_of_permitted": printed.get("share")},
         "from_every_producer_row": {"permitted_af_per_year": round(sum(permits), 3)},
         "checks": {k: f"{v} of {len(units)}" for k, v in ok.items()},
         "size_distribution_of_permit_totals_af": bins}
    if len(units) >= MIN_ROWS:
        y["from_every_producer_row"]["pumped_af"] = round(af_all, 3)
    f = formulas or {}
    pc = where.get("pumped")
    src = re.search(r"O(\d+)", str(f.get(f"O{pc[0] + 1}") or "")) if pc and pc[1] == 14 else None
    summed = _refs(f.get(f"O{src.group(1)}"), "O") if src else set()
    if summed:
        left = [i for i in units if i + 1 not in summed]
        y["printed_pumped_total_adds"] = f"{len(units) - len(left)} of {len(units)} producer rows"
        y["producer_rows_left_out_of_printed_pumped_total"] = len(left)
        if len(units) - len(left) < MIN_ROWS or 0 < len(left) < MIN_ROWS:
            y["from_every_producer_row"].pop("pumped_af", None)     # the difference would be fewer than three producers' sum
        pt = where.get("permitted")
        psum = _refs(f.get(f"A{pt[0] + 1}"), "A") if pt else set()
        if psum:
            y["printed_permit_total_adds"] = f"{sum(1 for i in units if i + 1 in psum and _n(rows[i][0]))} of {len(permits)} permit totals"
    else:
        y["printed_pumped_total_adds"] = "not checked: the workbook keeps no formula for it"
    return y


def read_producer_sheet(path: str) -> dict:
    """One workbook's year (producer_year), read twice: its cached values and its formulas."""
    import openpyxl
    p = _xlsx(path)
    vals = [list(r) for r in openpyxl.load_workbook(p, read_only=True, data_only=True).worksheets[0].iter_rows(values_only=True)]
    fws = openpyxl.load_workbook(p, data_only=False).worksheets[0]
    forms = {c.coordinate: c.value for r in fws.iter_rows() for c in r if isinstance(c.value, str) and c.value.startswith("=")}
    with open(path, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    return {**producer_year(vals, forms), "source_file": os.path.basename(path), "source_sha256": sha}


def build_producer_sheets(district: str, years: list[dict], received: str, request_ref: str | None) -> dict:
    return {"meta": {
        "version": "district-producer-sheets-1", "district": district, "received": received, "retrieved": received,
        "request_ref": request_ref,
        "imported": _dt.date.today().isoformat(), "years": sorted(y["year"] for y in years),
        "layout": "one workbook a year: per producer its permit total (acre-feet a year) beside its monthly production "
                  "(thousands of gallons) and the year in acre-feet, and the sheet's own totals at the foot",
        "units": "acre-feet; the sheets' months are thousands of gallons, converted at 325,851 gallons an acre-foot as the "
                 "sheets themselves convert",
        "kept_apart": ["the sheet's printed totals vs the same sums over every producer row (they differ where the printed "
                       "pumped total leaves rows out; printed_pumped_total_adds says how many it adds)",
                       "permitted (what the permits allow) vs pumped (what the producers reported) vs exported (the part "
                       "the sheet counts as moved out of the District)"],
        "what_is_not_here": "no holder, permit number, well or per-producer figure — no label is read, and a sum over fewer "
                            "than three producer rows is not carried; exempt wells' use is not on the sheets",
        "is_not": "not any parcel's share, not water available to a buyer, not sustainable yield; a permitted volume is not a "
                  "pumped one, and pumping under the permitted total is a fact about permits and reports, not unused water",
    }, "years": {str(y["year"]): y for y in sorted(years, key=lambda y: y["year"])}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="a district's permit register, imported as aggregates only")
    ap.add_argument("--district", required=True)
    ap.add_argument("--file", help="a permit register (CSV or XLSX)")
    ap.add_argument("--producer-sheets", nargs="+", metavar="FILE",
                    help="instead of --file: a district's producer sheets, one workbook a year (.xls or .xlsx)")
    ap.add_argument("--sheet")
    ap.add_argument("--received", required=True, help="YYYY-MM-DD the list was received or downloaded")
    ap.add_argument("--request-ref")
    ap.add_argument("--source-url")
    ap.add_argument("--unit", choices=sorted(UNIT_TO_AF), default="af")
    ap.add_argument("--map", help="field=Column,field=Column for use, volume, county, aquifer, status, term_end")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.received):
        raise SystemExit("--received must be YYYY-MM-DD")
    if a.producer_sheets:
        ys = [read_producer_sheet(f) for f in a.producer_sheets]
        if len({y["year"] for y in ys}) != len(ys):
            raise SystemExit("two workbooks name the same year")
        d = build_producer_sheets(a.district, ys, a.received, a.request_ref)
        out = a.out or os.path.join(OUT_DIR, _slug(a.district) + ".json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1)
        for y in d["years"].values():
            pr = y["printed"]
            print(f"{y['year']}: {y['producer_rows']} producer rows; printed: permits {pr['permitted_af_per_year']:,.0f} af/yr, "
                  f"pumped {pr['pumped_af']:,.1f} af, exported {pr['exported_af']:,.1f} af; the printed pumped total adds "
                  f"{y['printed_pumped_total_adds']}")
        print(f"wrote {out}")
        return 0
    if not a.file:
        raise SystemExit("--file or --producer-sheets is needed")
    explicit = dict(kv.split("=", 1) for kv in a.map.split(",")) if a.map else {}
    header, rows = read_rows(a.file, a.sheet)
    with open(a.file, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    d = build(a.district, header, rows, a.received, a.request_ref, a.file, sha, a.unit, explicit, a.source_url)
    out = a.out or os.path.join(OUT_DIR, _slug(a.district) + ".json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    m, t = d["meta"], d["totals"]
    print(f"{a.district}: {t['permits']:,} permits, {t['permitted_af_per_year']:,.0f} af/yr; dropped by name: "
          f"{m['columns_dropped_by_name']}; wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""A district's own production readings, sent in answer to a records request, kept as yearly sums under a floor of
three — data/water/district_reply_production/<slug>_readings.json, read by platform/etl/replyproduction.py on the groundwater
line beside the printed reports a person reads into district_reply_production.yaml.

A district that keeps its pumping as readings — a row for each well and date, a volume on each (Hemphill County
UWCD's metered readings, received 2026-11-12) — is summed here by the year each reading's date falls in, and the
store says what that date is (when the reading was reported, or the month it measures). A year is stated only where
three wells or more read above zero in it: a zero adds nothing to a sum, so the floor counts the wells above it. A
year the file covers in part — before its first January or after its last December — is marked partial.

WHAT IS NOT KEPT. No well, permit or holder identifier, no reading, and no column the importer was not told to read:
the three columns read are named, and every other column is passed over unread, its label alone recorded. A year
under the floor keeps its counts and says why it has no sum. A reading that names no well is counted and left out of
every sum: it is no well of its own for the floor, and could be any well's. A well named as 7, 7.0 or "7" is one
well. Nothing here is what a permit allows (the register says that) or any parcel's water.

    python3 platform/bulk/import_district_production_readings.py --district "<name>" --received YYYY-MM-DD \\
        --request-ref "<log> n=<n>" --file records_requests/water/replies/<log>_<n>/<id>/<file> [--sheet NAME] \\
        --entity-col COL --date-col COL --date-is reported|measured --volume-col COL --unit af|gal [--out PATH]
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_DIR = os.path.join(ROOT, "data", "water", "district_reply_production")
GAL_PER_AF = 325851.429
FLOOR = 3
VERSION = "district-production-readings-1"


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _rows(path: str, sheet: str | None) -> list[list]:
    """Every row of the file as a list of cells (a CSV's as text, a workbook's as typed)."""
    if path.lower().endswith(".csv"):
        with open(path, encoding="utf-8-sig", errors="replace", newline="") as fh:
            return [list(r) for r in csv.reader(fh)]
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    ws = wb[sheet] if sheet else wb.worksheets[0]
    return [list(r) for r in ws.iter_rows(values_only=True)]


def _date(v) -> dt.date | None:
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v or "").strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{4})", s)                     # 06/2025: a month
    if m:
        return dt.date(int(m.group(2)), int(m.group(1)), 1)
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
    return None


def _well(v) -> str | None:
    """The well a reading names, as one key however the cell is typed (7, 7.0 and "7" are one well), or None."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip() if v is not None else ""
    return s or None


def _number(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").strip().replace(",", "")
    try:
        return float(s) if s else None
    except ValueError:
        return None


def build(a: argparse.Namespace) -> dict:
    rows = _rows(a.file, a.sheet)
    want = (a.entity_col, a.date_col, a.volume_col)
    hdr = next((i for i, r in enumerate(rows[:20]) if all(w in [str(c).strip() if c is not None else "" for c in r] for w in want)), None)
    if hdr is None:
        raise SystemExit(f"no row in the first twenty names all three columns {want}")
    labels = [str(c).strip() if c is not None else "" for c in rows[hdr]]
    ie, idt, iv = (labels.index(w) for w in want)
    years: dict[int, dict] = {}
    seen: dict[int, set] = collections.defaultdict(set)
    above: dict[int, set] = collections.defaultdict(set)
    sums: dict[int, float] = collections.defaultdict(float)
    count: collections.Counter = collections.Counter()
    pairs: collections.Counter = collections.Counter()
    no_volume = no_date = no_well = 0
    first = last = None
    for r in rows[hdr + 1:]:
        if all(c is None or str(c).strip() == "" for c in r):
            continue
        d = _date(r[idt] if idt < len(r) else None)
        v = _number(r[iv] if iv < len(r) else None)
        e = _well(r[ie] if ie < len(r) else None)
        if d is None:
            no_date += 1
            continue
        if v is None:
            no_volume += 1
            continue
        if e is None:                       # no well is named: not a well of its own, and in no sum
            no_well += 1
            continue
        af = v / GAL_PER_AF if a.unit == "gal" else v
        y = d.year
        first = d if first is None or d < first else first
        last = d if last is None or d > last else last
        count[y] += 1
        seen[y].add(e)
        pairs[(e, d)] += 1
        if af > 0:
            above[y].add(e)
            sums[y] += af
    if first is None or last is None:
        raise SystemExit("no row carries a date, a volume and a well")
    for y in sorted(count):
        n = len(above[y])
        row: dict = {"readings": count[y], "wells": len(seen[y]), "wells_above_zero": n}
        ends = ([f"begin in {first:%B %Y}"] if y == first.year and first.month > 1 else []) + \
            ([f"end in {last:%B %Y}"] if y == last.year and last.month < 12 else [])
        if ends:
            row["partial"] = "the file's readings " + " and ".join(ends)
        if n >= FLOOR:
            row["af"] = round(sums[y], 1)
        else:
            row["why_no_sum"] = f"fewer than {FLOOR} wells read above zero: the sum would be one or two wells' own"
        years[y] = row
    passed = [x for j, x in enumerate(labels) if x and j not in (ie, idt, iv)]
    with open(a.file, "rb") as fh:
        sha = hashlib.sha256(fh.read()).hexdigest()
    return {
        "meta": {
            "version": VERSION, "district": a.district, "received": a.received,
            "retrieved": a.received,    # the day the District's file reached us: what water_freshness.py dates a store by
            "imported": dt.date.today().isoformat(),
            "request_ref": a.request_ref, "source_file": os.path.basename(a.file), "source_sha256": sha,
            "sheet": a.sheet, "header_row": hdr,
            "columns_read": {"well": a.entity_col, "date": a.date_col, "volume": a.volume_col},
            "columns_passed_over_unread": passed,
            "date_is": {"reported": "the date the reading was reported to the District",
                        "measured": "the month the reading measures"}[a.date_is],
            "unit_as_received": a.unit, "unit_from": a.unit_from,
            "rows_read": sum(count.values()), "rows_without_a_volume": no_volume, "rows_without_a_date": no_date,
            "rows_without_a_well": no_well,
            "well_dates_with_more_than_one_reading": sum(1 for c in pairs.values() if c > 1),
            "first_date": first.isoformat(), "last_date": last.isoformat(), "min_wells_for_a_sum": FLOOR,
            "what_is_not_here": ("no well, permit or holder identifier and no reading; a year with fewer than three "
                                 "wells above zero keeps its counts and no sum; a reading that names no well is "
                                 "counted and in no sum; every column but the three read is passed over unread"),
            "is_not": "not what any permit allows, not every well in the District, and not any parcel's water",
        },
        "years": {str(y): v for y, v in years.items()},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--district", required=True)
    ap.add_argument("--received", required=True)
    ap.add_argument("--request-ref", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--sheet")
    ap.add_argument("--entity-col", required=True)
    ap.add_argument("--date-col", required=True)
    ap.add_argument("--date-is", required=True, choices=("reported", "measured"))
    ap.add_argument("--volume-col", required=True)
    ap.add_argument("--unit", required=True, choices=("af", "gal"))
    ap.add_argument("--unit-from", required=True, help="how the unit is known, in words")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    d = build(a)
    # "_readings": the district's register store (district_permit_registers/) already carries the slug's own name
    out = a.out or os.path.join(OUT_DIR, slug(a.district) + "_readings.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(out + ".tmp", out)
    stated = [y for y, v in d["years"].items() if "af" in v]
    print(f"{os.path.relpath(out, ROOT) if out.startswith(ROOT) else out}: {d['meta']['rows_read']} readings, "
          f"{len(d['years'])} years, {len(stated)} with a sum")
    return 0


if __name__ == "__main__":
    sys.exit(main())

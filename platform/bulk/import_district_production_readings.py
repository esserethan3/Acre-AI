"""A district's own production figures, sent in answer to a records request, kept as yearly sums under a floor of
three — data/water/district_reply_production/<slug>_readings.json, read by platform/etl/replyproduction.py on the groundwater
line beside the printed reports a person reads into district_reply_production.yaml.

A district that keeps its pumping as readings — a row for each well and date, a volume on each (Hemphill County
UWCD's metered readings, received 2026-11-12) — is summed here by the year each reading's date falls in, and the
store says what that date is (when the reading was reported, or the month it measures). A year is stated only where
three wells or more read above zero in it: a zero adds nothing to a sum, so the floor counts the wells above it. A
year the file covers in part — before its first January or after its last December — is marked partial.

WHAT IS NOT KEPT. No well, permit or holder identifier, no reading, and no column the importer was not told to read:
the columns read are named, and every other column is passed over unread, its label alone recorded. A year
under the floor keeps its counts and says why it has no sum. A reading that names no well is counted and left out of
every sum: it is no well of its own for the floor, and could be any well's. A well named as 7, 7.0 or "7" is one
well. Nothing here is what a permit allows (the register says that) or any parcel's water.

THREE MORE LAYOUTS, AND A YEAR BY USE AND BY COUNTY (district-production-readings-2, 2026-12-12). Three districts'
files read on 2026-12-12 showed what the first version could not read:
  * A FIGURE A YEAR, A FILE A YEAR (Lone Star GCD's five workbooks, 2021 to 2025): a row is a permit, its cell a
    year's total produced, and the year is a column of its own. --file takes several files of one layout, a date
    cell that is a bare year is that year (--date-is year), and --entity permit says a row's subject is a permit:
    the store then counts permits, not wells.
  * A COLUMN A YEAR (Southwestern Travis County GCD's operating permits): a row is a permit and each year's
    production a column. --year-col COLUMN=YEAR, once a column, reads them; with no --entity-col a row is its own
    subject. --part-year YEAR=WHY marks a year the office says is not whole.
  * A YEAR BY USE AND BY COUNTY (Prairielands GCD's production by well and month, which carries each well's use
    and county): --class-col use=COLUMN and --class-col county=COLUMN split each year. A use is folded to the
    register importer's classes, so a use that names oil and gas work is its own class; a county must be one of
    the 254. Each group is under the same floor, counted over the subjects above zero. Where a split's small groups
    hold one or two subjects between them, the stated group with the fewest goes with them (the oil and gas class
    last), so the year's total less the stated groups is never one or two subjects' own. And no sum is stated
    that, with the year's others, gives one subject's figure back: the year's sums are checked together as the
    register's are, and the smallest group sum that holds a subject given back is withheld until none is.
  * A FIGURE BELOW ZERO is a correction, not production: it is counted (readings_below_zero) and in no sum.

    python3 platform/bulk/import_district_production_readings.py --district "<name>" --received YYYY-MM-DD \\
        --request-ref "<log> n=<n>" --file records_requests/water/replies/<log>_<n>/<id>/<file> [FILE ...] \\
        [--sheet NAME] [--entity-col COL] [--entity well|permit] --unit af|gal --unit-from "<words>" \\
        (--date-col COL --date-is reported|measured|year --volume-col COL | --year-col COLUMN=YEAR ...) \\
        [--class-col use=COL] [--class-col county=COL] [--part-year YEAR=WHY ...] [--out PATH]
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
VERSION = "district-production-readings-2"
KEEP_LAST = "oil_and_gas"          # the use class held back last where a stated group must go with the small ones
NOT_SPELLED = "(not spelled here)"
SPLITS = ("use", "county")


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


def _year(v) -> int | None:
    """A cell that is a bare year, 2025 or "2025" or 2025.0, as that year; anything else is none."""
    if isinstance(v, bool):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip() if v is not None else ""
    return int(s) if re.fullmatch(r"(?:19|20)\d{2}", s) else None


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


def _pairs(items: list[str] | None, what: str) -> dict[str, str]:
    """--year-col, --class-col and --part-year values, each LEFT=RIGHT split at its last equals sign."""
    out: dict[str, str] = {}
    for it in items or []:
        left, sep, right = it.rpartition("=")
        if not sep or not left.strip() or not right.strip():
            raise SystemExit(f"{what} {it!r}: write it as LEFT=RIGHT")
        out[left.strip()] = right.strip()
    return out


def _class(split: str, value) -> str:
    """A cell's group in a split: a use folded to the register importer's classes ("unstated" for an empty cell), a
    county as one of the 254, or NOT_SPELLED."""
    import import_district_permit_register as reg
    s = re.sub(r"\s+", " ", str(value if value is not None else "")).strip()
    if not s:
        return "unstated"
    if split == "county":
        return reg.label("county", s)
    return reg._use_class(s)


def _floor_split(above: dict[str, set], sums: dict[str, float]) -> dict:
    """One year's groups in one split, under the floor: label -> {subjects_above_zero, af or why_no_sum}. A group of
    one or two subjects states no sum; where such groups hold one or two subjects between them, the stated group with
    the fewest subjects states none either (the oil and gas class last)."""
    small = {k for k, e in above.items() if 0 < len(e) < FLOOR}
    held = set(small)
    if small and len(set().union(*(above[k] for k in small))) < FLOOR:
        rest = sorted((k for k, e in above.items() if len(e) >= FLOOR),
                      key=lambda k: (k == KEEP_LAST, len(above[k]), k))
        if rest:
            held.add(rest[0])
    out = {}
    for k in sorted(above):
        n = len(above[k])
        g: dict = {"above_zero": n}
        if n >= FLOOR and k not in held:
            g["af"] = round(sums[k], 1)
        elif n:
            g["why_no_sum"] = (f"fewer than {FLOOR} above zero: the sum would be one or two subjects' own" if k in small
                               else "held back with the smaller groups, so that the year's total less the stated "
                                    "groups is not one or two subjects' own")
        out[k] = g
    return out


def _withhold_given_back(year_row: dict, members: dict[str, dict[str, set]], everyone: set) -> int:
    """Withhold group sums of one year, the smallest first (the oil and gas class last), until no subject's own figure
    follows from the year's stated sums taken together. members: split -> label -> the subjects above zero in it.
    The year's own total is the last to go, after every group sum."""
    import import_district_permit_register as reg
    order = sorted(everyone)
    idx = {e: i for i, e in enumerate(order)}
    why = "withheld: with the year's other sums it would give one subject's figure back"
    withheld = 0
    while order:
        eqs = []
        if "af" in year_row:
            eqs.append([1] * len(order))
        for split, groups in members.items():
            for k, es in groups.items():
                if "af" in (year_row.get(f"by_{split}") or {}).get(k, {}):
                    row = [0] * len(order)
                    for e in es:
                        row[idx[e]] = 1
                    eqs.append(row)
        back = {order[i] for i in reg._given_back(eqs)} if eqs else set()
        if not back:
            break
        stated = sorted((k == KEEP_LAST, len(es), split, k)
                        for split, groups in members.items() for k, es in groups.items()
                        if "af" in (year_row.get(f"by_{split}") or {}).get(k, {}))
        # first a group that holds a subject given back; with none left, any stated group, since the year's total
        # less the others can still give one back; the year's own total goes last
        cands = [c for c in stated if members[c[2]][c[3]] & back] or stated
        if not cands:
            year_row.pop("af", None)
            year_row["why_no_sum"] = why
            withheld += 1
            continue
        _, _, split, k = cands[0]
        g = year_row[f"by_{split}"][k]
        g.pop("af")
        g["why_no_sum"] = why
        withheld += 1
    return withheld


def build(a: argparse.Namespace) -> dict:
    files = a.file if isinstance(a.file, list) else [a.file]
    year_cols = {c: int(y) for c, y in _pairs(getattr(a, "year_col", None), "--year-col").items()}
    class_cols = _pairs(getattr(a, "class_col", None), "--class-col")
    part_years = {int(y): why for y, why in _pairs(getattr(a, "part_year", None), "--part-year").items()}
    entity = getattr(a, "entity", None) or "well"
    plural = entity + "s"
    for split in class_cols:
        if split not in SPLITS:
            raise SystemExit(f"--class-col {split}=...: a split is one of {', '.join(SPLITS)}")
    wide = bool(year_cols)
    if wide and (a.date_col or a.volume_col):
        raise SystemExit("--year-col reads a column a year; --date-col and --volume-col are for a row a reading")
    if not wide and not (a.date_col and a.volume_col and a.entity_col and a.date_is):
        raise SystemExit("a row a reading needs --entity-col, --date-col, --date-is and --volume-col")
    if wide and len(files) > 1 and not a.entity_col:
        raise SystemExit("rows with no --entity-col are their own subjects in one file only")
    date_is = "year" if wide else a.date_is
    want = (([a.entity_col] if a.entity_col else []) + ([a.date_col, a.volume_col] if not wide else list(year_cols))
            + list(class_cols.values()))

    seen: dict[int, set] = collections.defaultdict(set)
    above: dict[int, set] = collections.defaultdict(set)
    sums: dict[int, float] = collections.defaultdict(float)
    count: collections.Counter = collections.Counter()
    below: collections.Counter = collections.Counter()
    pairs: collections.Counter = collections.Counter()
    cl_above: dict = {s: collections.defaultdict(lambda: collections.defaultdict(set)) for s in class_cols}
    cl_sums: dict = {s: collections.defaultdict(lambda: collections.defaultdict(float)) for s in class_cols}
    no_volume = no_date = no_well = 0
    first = last = None
    sources, passed_all = [], []
    for path in files:
        rows = _rows(path, a.sheet)
        hdr = next((i for i, r in enumerate(rows[:20])
                    if all(w in [str(c).strip() if c is not None else "" for c in r] for w in want)), None)
        if hdr is None:
            raise SystemExit(f"{os.path.basename(path)}: no row in the first twenty names all the columns "
                             f"{tuple(want)}")
        labels = [str(c).strip() if c is not None else "" for c in rows[hdr]]
        ie = labels.index(a.entity_col) if a.entity_col else None
        ic = {s: labels.index(c) for s, c in class_cols.items()}
        vcols = [(labels.index(c), y) for c, y in year_cols.items()] if wide else [(labels.index(a.volume_col), None)]
        idt = None if wide else labels.index(a.date_col)
        read_here = 0
        for n, r in enumerate(rows[hdr + 1:]):
            if all(c is None or str(c).strip() == "" for c in r):
                continue
            e = _well(r[ie] if ie < len(r) else None) if ie is not None else f"row {n}"
            groups = {s: _class(s, r[i] if i < len(r) else None) for s, i in ic.items()}
            for iv, y_of_col in vcols:
                d = None
                if wide:
                    y = y_of_col
                else:
                    cell = r[idt] if idt is not None and idt < len(r) else None
                    if date_is == "year":
                        y = _year(cell)
                    else:
                        d = _date(cell)
                        y = d.year if d else None
                v = _number(r[iv] if iv < len(r) else None)
                if y is None:
                    no_date += 1
                    continue
                if v is None:
                    no_volume += 1
                    continue
                if e is None:                   # no well is named: not a well of its own, and in no sum
                    no_well += 1
                    continue
                af = v / GAL_PER_AF if a.unit == "gal" else v
                if d is not None:
                    first = d if first is None or d < first else first
                    last = d if last is None or d > last else last
                count[y] += 1
                read_here += 1
                seen[y].add(e)
                pairs[(e, d or y)] += 1
                if af < 0:
                    below[y] += 1
                if af > 0:
                    above[y].add(e)
                    sums[y] += af
                    for s, k in groups.items():
                        cl_above[s][y][k].add(e)
                        cl_sums[s][y][k] += af
        with open(path, "rb") as fh:
            sha = hashlib.sha256(fh.read()).hexdigest()
        sources.append({"file": os.path.basename(path), "sha256": sha, "header_row": hdr, "rows_read": read_here})
        passed_all += [x for x in labels if x and x not in want and x not in passed_all]
    if not count:
        raise SystemExit("no row carries a date, a volume and a well")
    years: dict[int, dict] = {}
    withheld = 0
    for y in sorted(count):
        n = len(above[y])
        row: dict = {"readings": count[y], plural: len(seen[y]), f"{plural}_above_zero": n}
        if below[y]:
            row["readings_below_zero"] = below[y]
        ends = []
        if first is not None and last is not None:
            ends = ([f"begin in {first:%B %Y}"] if y == first.year and first.month > 1 else []) + \
                ([f"end in {last:%B %Y}"] if y == last.year and last.month < 12 else [])
        if ends:
            row["partial"] = "the file's readings " + " and ".join(ends)
        if y in part_years:
            row["partial"] = part_years[y]
        if n >= FLOOR:
            row["af"] = round(sums[y], 1)
        else:
            row["why_no_sum"] = (f"fewer than {FLOOR} {plural} read above zero: the sum would be one or two "
                                 f"{plural}' own")
        for s in class_cols:
            row[f"by_{s}"] = _floor_split(cl_above[s][y], cl_sums[s][y])
        if class_cols:
            withheld += _withhold_given_back(row, {s: cl_above[s][y] for s in class_cols}, above[y])
        years[y] = row
    for y in part_years:
        if y not in years:
            raise SystemExit(f"--part-year {y}: the file holds no figure for it")
    meta = {
        "version": VERSION, "district": a.district, "received": a.received,
        "retrieved": a.received,        # the day the District's file reached us: water_freshness.py dates a store by it
        "imported": dt.date.today().isoformat(),
        "request_ref": a.request_ref, "source_file": sources[0]["file"], "source_sha256": sources[0]["sha256"],
        "sheet": a.sheet, "header_row": sources[0]["header_row"],
        "columns_read": dict(([("well", a.entity_col)] if a.entity_col else [])
                             + ([("date", a.date_col), ("volume", a.volume_col)] if not wide else [])),
        "columns_passed_over_unread": passed_all,
        "date_is": {"reported": "the date the reading was reported to the District",
                    "measured": "the month the reading measures",
                    "year": "the year the figure is for"}[date_is],
        "unit_as_received": a.unit, "unit_from": a.unit_from,
        "rows_read": sum(count.values()), "rows_without_a_volume": no_volume, "rows_without_a_date": no_date,
        "rows_without_a_well": no_well,
        "well_dates_with_more_than_one_reading": sum(1 for c in pairs.values() if c > 1),
        "first_date": first.isoformat() if first else f"{min(count)}",
        "last_date": last.isoformat() if last else f"{max(count)}",
        "min_wells_for_a_sum": FLOOR,
        "what_is_not_here": ("no well, permit or holder identifier and no reading; a year with fewer than three "
                             "wells above zero keeps its counts and no sum; a reading that names no well is "
                             "counted and in no sum; every column but "
                             + ("the three read" if len(want) == 3 else "those read") + " is passed over unread"),
        "is_not": "not what any permit allows, not every well in the District, and not any parcel's water",
    }
    second = entity != "well" or wide or date_is == "year" or len(sources) > 1 or class_cols or part_years
    if second or sum(below.values()):
        meta["a_row_is"] = entity
        meta["readings_below_zero"] = sum(below.values())
        if len(sources) > 1:
            meta["source_files"] = sources
        if wide:
            meta["columns_read"]["a_column_a_year"] = {c: y for c, y in year_cols.items()}
            if not a.entity_col:
                meta["a_row_is_its_own_subject"] = "the sheet names no well or permit on a row: each row is one"
        if class_cols:
            meta["splits"] = {s: {"column": c,
                                  "groups_are": ("the register importer's use classes, folded from the cell as written"
                                                 if s == "use" else "the 254 counties, as the platform spells them")}
                              for s, c in class_cols.items()}
            meta["columns_read"].update({s: c for s, c in class_cols.items()})
            meta["sums_withheld_across_a_year"] = withheld
        if part_years:
            meta["part_years_as_the_office_says"] = {str(y): w for y, w in part_years.items()}
    return {"meta": meta, "years": {str(y): v for y, v in years.items()}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--district", required=True)
    ap.add_argument("--received", required=True)
    ap.add_argument("--request-ref", required=True)
    ap.add_argument("--file", required=True, nargs="+", help="the file, or several of one layout (a workbook a year)")
    ap.add_argument("--sheet")
    ap.add_argument("--entity-col", help="the column that names a row's well or permit")
    ap.add_argument("--entity", choices=("well", "permit"), default="well", help="what a row's subject is")
    ap.add_argument("--date-col")
    ap.add_argument("--date-is", choices=("reported", "measured", "year"))
    ap.add_argument("--volume-col")
    ap.add_argument("--year-col", action="append", metavar="COLUMN=YEAR", help="a column that holds one year's figures")
    ap.add_argument("--class-col", action="append", metavar="SPLIT=COLUMN", help="use=COLUMN or county=COLUMN")
    ap.add_argument("--part-year", action="append", metavar="YEAR=WHY", help="a year the office says is not whole")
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

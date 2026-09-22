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
        "version": "district-permit-register-1", "district": district, "received": received,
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="a district's permit register, imported as aggregates only")
    ap.add_argument("--district", required=True)
    ap.add_argument("--file", required=True)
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

#!/usr/bin/env python3
"""TWDB's water loss audits, every retail utility that filed, 2015 onward
→ data/water/water_loss.json keyed by PWS id.

What. Texas retail public water utilities file a water loss audit with
TWDB (annually where they hold TWDB financial assistance or serve more
than 3,300 connections, every five years otherwise; Water Code §16.0121).
TWDB publishes the audits it accepted as one workbook, a sheet per audit
year: the utility's own figures for population and connections served,
miles of main, water produced and purchased, wholesale sales, total
system input volume, billed and authorized consumption, apparent and real
losses, the infrastructure leakage index, losses per connection per day,
gallons per capita per day, costs, and TWDB's data-validity score. This
builder keeps, per PWS id and audit year, the fields a site line can read,
converts volumes to million gallons (the workbook's unit column is read
per row), and derives an average daily system input in MGD from the
report period.

What it is not. An audit is the utility's own statement of one year's
water balance, accepted by TWDB: not a capacity, not spare capacity, not
a will-serve, and not a finding by TWDB about the system. A system input
volume is what the system put into its distribution that year, which
includes purchased water and excludes wholesale sales; a loss figure is a
balance term, not a leak map. The site line (waterloss.py) says so.

Source (read 2026-09-16):
  https://www.twdb.texas.gov/conservation/data/doc/water-loss-data/sources/historical-water-loss-audit-data.xlsx
  https://www.twdb.texas.gov/conservation/data/water-loss-dashboard.asp   (the dashboard page that links it)
  https://www.twdb.texas.gov/conservation/municipal/waterloss/index.asp   (program, thresholds, validation)

Usage:
  python3 platform/bulk/build_water_loss.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import urllib.request

VERSION = "water-loss-1"
UA = "Mozilla/5.0 (ACRE AI; water loss audits)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "water_loss.json")
RAW_PATH = os.path.join(ROOT, "data", "water", "raw", "waterloss", "historical-water-loss-audit-data.xlsx")
URL = "https://www.twdb.texas.gov/conservation/data/doc/water-loss-data/sources/historical-water-loss-audit-data.xlsx"
UNIT_TO_GAL = {"G": 1.0, "GAL": 1.0, "GALLONS": 1.0, "KG": 1_000.0, "MG": 1_000_000.0, "AF": 325_851.0, "ACRE-FEET": 325_851.0, "CF": 7.48052, "CCF": 748.052}
# workbook header (normalised) → store field; volumes are converted to million gallons
FIELDS = {
    "pws name": ("name", "text"), "required type": ("required", "text"), "county name": ("county", "title"), "basin name": ("basin", "title"),
    "report period start": ("period_start", "date"), "report period end": ("period_end", "date"),
    "surface water percentage utilization": ("surface_water_pct", "num"), "ground water percentage utilization": ("groundwater_pct", "num"),
    "retail population served": ("retail_population", "int"), "wholesale population served": ("wholesale_population", "int"),
    "length of main lines (miles)": ("main_miles", "num"), "retail connections served": ("retail_connections", "int"),
    "service connections": ("service_connections", "int"), "wholesale connections served": ("wholesale_connections", "int"),
    "produced water": ("produced_mg", "vol"), "corrected input volume": ("corrected_produced_mg", "vol"),
    "total treated purchased water": ("purchased_mg", "vol"), "total treated wholesale water sales": ("wholesale_sales_mg", "vol"),
    "total system input volume": ("system_input_mg", "vol"), "billed metered": ("billed_metered_mg", "vol"),
    "total authorized consumption": ("authorized_mg", "vol"), "water losses": ("water_losses_mg", "vol"),
    "total apparent losses": ("apparent_losses_mg", "vol"), "total real losses": ("real_losses_mg", "vol"), "non-revenue water": ("non_revenue_mg", "vol"),
    "infrastructure leakage index (3000 or more connections)": ("ili_3000", "num"), "ili (all utilities)": ("ili", "num"),
    "real loss per connection per day": ("real_loss_gal_per_conn_day", "num"), "water loss per connection per day": ("loss_gal_per_conn_day", "num"),
    "real loss per mile per day": ("real_loss_gal_per_mile_day", "num"), "gpcd input": ("gpcd_input", "num"), "gpcd loss": ("gpcd_loss", "num"),
    "cost of real losses": ("cost_real_losses_usd", "num"), "total cost impact of apparent and real losses": ("cost_losses_usd", "num"),
    "total assessment score": ("assessment_score", "num"), "data issue (primary)": ("data_issue", "text"),
}


def fetch(raw_path: str = RAW_PATH, do_download: bool = True) -> str:
    if do_download:
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as resp:
                data = resp.read()
            if not data.startswith(b"PK"):
                raise ValueError("not a workbook")
            os.makedirs(os.path.dirname(raw_path), exist_ok=True)
            with open(raw_path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(raw_path + ".part", raw_path)
        except (OSError, ValueError) as exc:
            print(f"  download failed ({exc}); using the copy on disk if any", file=sys.stderr)
    return raw_path


def _norm(h) -> str:
    return re.sub(r"\s+", " ", str(h or "").replace("\n", " ")).strip().lower()


def _num(v):
    if v in (None, "", "N/A", "n/a"):
        return None
    try:
        x = float(str(v).replace(",", ""))
    except ValueError:
        return None
    return x if x == x else None


def _date(v) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, _dt.datetime):
        return v.date().isoformat()
    s = str(v).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y"):
        try:
            return _dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def row_to_audit(hdr: list, row: tuple) -> dict | None:
    """One workbook row → {pwsid, year, ...fields}, volumes in million gallons; None without a PWS id or year."""
    rec = {_norm(h): v for h, v in zip(hdr, row)}
    pws = str(rec.get("pws code") or "").strip().upper()
    year = _num(rec.get("audit year"))
    if not re.fullmatch(r"TX\d{7}", pws) or not year:
        return None
    unit = str(rec.get("volume units of measure") or "G").strip().upper()
    gal = UNIT_TO_GAL.get(unit)
    out = {"pwsid": pws, "year": int(year), "submitted": str(rec.get("submitted") or "").strip().lower() == "yes", "volume_unit_as_filed": unit}
    for key, (field, kind) in FIELDS.items():
        v = rec.get(key)
        if kind == "text":
            out[field] = str(v).strip() if v not in (None, "") else None
        elif kind == "title":
            out[field] = str(v).strip().title() if v not in (None, "") else None
        elif kind == "date":
            out[field] = _date(v)
        elif kind == "int":
            x = _num(v); out[field] = int(round(x)) if x is not None else None
        elif kind == "num":
            x = _num(v); out[field] = round(x, 3) if x is not None else None
        elif kind == "vol":
            x = _num(v)
            out[field] = round(x * gal / 1e6, 3) if (x is not None and gal) else None
    # average daily system input over the report period, in MGD
    s, e = out.get("period_start"), out.get("period_end")
    days = None
    if s and e:
        try:
            days = (_dt.date.fromisoformat(e) - _dt.date.fromisoformat(s)).days + 1
        except ValueError:
            days = None
    if out.get("system_input_mg") is not None and days and days > 0:
        out["system_input_mgd"] = round(out["system_input_mg"] / days, 3)
    out["period_days"] = days
    return out


def read(path: str = RAW_PATH) -> list[dict]:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    audits = []
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        hdr = next(rows, None)
        if not hdr or "PWS Code" not in [str(h).strip() for h in hdr if h]:
            continue
        for row in rows:
            a = row_to_audit(list(hdr), row)
            if a:
                audits.append(a)
    return audits


def build(out_path: str = OUT_PATH, raw_path: str = RAW_PATH, do_download: bool = True) -> dict:
    fetch(raw_path, do_download)
    audits = read(raw_path)
    by: dict[str, list] = {}
    for a in audits:
        by.setdefault(a["pwsid"], []).append(a)
    systems = {}
    for pws, rows in by.items():
        rows.sort(key=lambda r: r["year"])
        dedup = {r["year"]: r for r in rows}          # one audit per year; the workbook's later row wins
        systems[pws] = {"name": rows[-1].get("name"), "county": rows[-1].get("county"), "audits": [dict((k, v) for k, v in r.items() if k not in ("pwsid", "name")) for r in dedup.values()]}
    years = sorted({a["year"] for a in audits})
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "source_url": URL, "systems": len(systems), "audits": sum(len(s["audits"]) for s in systems.values()),
            "years": years, "units": "volumes in million gallons (converted from the unit each audit filed in); system_input_mgd is the audit's total system input over its report period; "
                                     "per-connection figures in gallons per connection per day; GPCD in gallons per capita per day; costs in dollars as filed",
            "note": ("each audit is the utility's own water balance for one year, accepted by TWDB: not a capacity, not spare capacity, not a will-serve, not a finding "
                     "about the system. Total system input includes purchased water and excludes wholesale sales. Read at render time by the water_system line through waterloss.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "systems": dict(sorted(systems.items()))}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['systems']:,} systems, {m['audits']:,} audits, years {m['years'][0]}–{m['years'][-1]} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

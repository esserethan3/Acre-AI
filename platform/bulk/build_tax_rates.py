#!/usr/bin/env python3
"""
build_tax_rates — every Texas taxing unit's total rate, from the Comptroller's
statewide report, for the popup's tax line and the industrial card:

    python3 platform/bulk/build_tax_rates.py            # newest year the Comptroller has posted

    data/facilities/tax_rates.json   {year, units: {unit id: [name, rate per $100]},
                                      county_code: {county name: 3-digit Comptroller code}}

Tax Code 5.091 makes the Comptroller list the total rate of every taxing
unit; the unit id is CCC-UUU-TT (county code, unit number, unit type — 00
county, 02 school district, 03 city, 04 MUD, 40 ESD, and so on). What a
parcel owes is the sum of the units it sits in; the county, the school
district and the city are known per parcel from the intake passes, and the
special districts (MUD, ESD, hospital, college, water) are not — their
boundaries are not a layer this program reads — so every rendering of a
rate says which units it counted. Needs openpyxl (pip install openpyxl).
"""
from __future__ import annotations
import json, os, ssl, sys, urllib.request
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FACILITIES = os.path.join(ROOT, "data", "facilities")
URL = "https://comptroller.texas.gov/taxes/property-tax/docs/{year}-total-rates-levies.xlsx"
_CA = "/root/.ccr/ca-bundle.crt"
TYPES = {"00": "county", "02": "school district", "03": "city", "04": "MUD", "05": "hospital district",
         "06": "water district", "08": "junior college", "10": "road district", "40": "ESD"}


def fetch(year: int) -> bytes | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(URL.format(year=year), headers={"User-Agent": "Mozilla/5.0 (acre-tax)"})
    try:
        with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
            body = r.read()
    except Exception:
        return None
    return body if len(body) > 20000 and body[:2] == b"PK" else None


def parse(rows) -> tuple[dict, dict]:
    """(units, county_code) from the sheet's rows: a header row naming
    'Taxing Unit Name' / 'Taxing Unit ID' / 'Total Tax Rate', then one row per unit."""
    units, county_code, started = {}, {}, False
    for row in rows:
        vals = [v for v in row]
        if not started:
            if any(isinstance(v, str) and "Taxing Unit ID" in v for v in vals):
                started = True
            continue
        if len(vals) < 3 or not vals[1] or not isinstance(vals[1], str):
            continue
        name, uid, rate = str(vals[0] or "").strip().rstrip("*").strip(), vals[1].strip(), vals[2]
        try:
            rate = float(rate)
        except (TypeError, ValueError):
            continue
        units[uid] = [name, rate]
        if uid.endswith("-000-00"):
            county_code[name] = uid[:3]
    return units, county_code


def main() -> None:
    import openpyxl, io
    for year in (date.today().year, date.today().year - 1, date.today().year - 2):
        body = fetch(year)
        if body:
            break
    else:
        raise SystemExit("Comptroller rates workbook unreachable for the last three years")
    wb = openpyxl.load_workbook(io.BytesIO(body), read_only=True)
    units, county_code = parse(wb[wb.sheetnames[0]].iter_rows(values_only=True))
    if len(units) < 3000 or len(county_code) < 250:
        raise SystemExit(f"parsed {len(units)} units and {len(county_code)} counties — layout changed?")
    os.makedirs(FACILITIES, exist_ok=True)
    dest = os.path.join(FACILITIES, "tax_rates.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"year": year, "source": URL.format(year=year), "retrieved": date.today().isoformat(),
                   "types": TYPES, "units": units, "county_code": county_code},
                  fh, separators=(",", ":"), sort_keys=True)
    print(f"  tax_rates.json  {year}: {len(units):,} taxing units, {len(county_code)} counties  "
          f"{os.path.getsize(dest)/1e6:.1f} MB")


if __name__ == "__main__":
    print("Comptroller statewide tax rates → local table")
    main()

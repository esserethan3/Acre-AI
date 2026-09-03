#!/usr/bin/env python3
"""
build_permits — housing units permitted per Texas county, from the Census
Building Permits Survey (BPS) annual county files.
    python3 platform/bulk/build_permits.py            # writes data/facilities/permits.json
One row per county per year with buildings, units and value for 1-unit,
2-unit, 3-4-unit and 5+-unit structures; the units columns are summed.
Only counties with a permit-issuing place appear in the file (223 of 254 in
2024): a county absent from the file is NOT COVERED, which is not zero, and
the growth pass leaves the field off there. Census is public domain.
"""
from __future__ import annotations
import json, os, ssl, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEST = os.path.join(ROOT, "data", "facilities", "permits.json")
YEARS = (2022, 2023, 2024)
URL = "https://www2.census.gov/econ/bps/County/co{yr}a.txt"
UNIT_COLS = (7, 10, 13, 16)          # units for 1, 2, 3-4, 5+ unit structures (see the file's two header rows)
_CA = "/root/.ccr/ca-bundle.crt"


def fetch(yr: int, retries: int = 4) -> str:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = ""
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(yr=yr), headers={"User-Agent": "Mozilla/5.0 (acre-permits)"}),
                                        timeout=120, context=ctx) as r:
                return r.read().decode("latin-1")
        except Exception as e:
            last = str(e)[:120]; time.sleep(3 * 2 ** attempt)
    raise SystemExit(f"BPS {yr} unreachable ({last})")


def parse(text: str) -> dict:
    """'48201' -> {'name': ..., 'units': n, 'single_family': n, 'value_1unit': $}"""
    out = {}
    for line in text.splitlines()[2:]:
        c = [x.strip() for x in line.split(",")]
        if len(c) < 18 or c[1] != "48":
            continue
        try:
            units = sum(int(c[i] or 0) for i in UNIT_COLS)
            out["48" + c[2].zfill(3)] = {"name": c[5], "units": units, "single_family": int(c[7] or 0),
                                         "value_1unit": int(c[8] or 0)}
        except ValueError:
            continue
    return out


def main() -> None:
    by_year = {yr: parse(fetch(yr)) for yr in YEARS}
    fips = sorted(set().union(*(set(v) for v in by_year.values())))
    counties = {}
    for f in fips:
        rows = {str(yr): by_year[yr].get(f) for yr in YEARS}
        name = next((r["name"] for r in rows.values() if r), f)
        counties[f] = {"name": name,
                       "units": {yr: (r["units"] if r else None) for yr, r in rows.items()},
                       "single_family": {yr: (r["single_family"] if r else None) for yr, r in rows.items()},
                       "value_1unit": {yr: (r["value_1unit"] if r else None) for yr, r in rows.items()}}
    doc = {"_meta": {"source": "Census Building Permits Survey, annual county files " + ", ".join(URL.format(yr=y) for y in YEARS),
                     "retrieved": time.strftime("%Y-%m-%d"), "licence": "public domain (US Census Bureau)",
                     "note": "a county absent here has no permit-issuing place in the survey — not covered, not zero",
                     "years": list(YEARS), "counties": len(counties)},
           "counties": counties}
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    with open(DEST, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    tot = {yr: sum((c["units"][str(yr)] or 0) for c in counties.values()) for yr in YEARS}
    top = sorted(counties.values(), key=lambda c: -(c["units"]["2024"] or 0))[:5]
    print(f"{len(counties)} Texas counties; units permitted {tot}; top 2024: "
          + ", ".join(f"{c['name']} {c['units']['2024']:,}" for c in top))


if __name__ == "__main__":
    main()

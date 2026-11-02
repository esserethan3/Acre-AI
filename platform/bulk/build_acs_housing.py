#!/usr/bin/env python3
"""
build_acs_housing — American Community Survey 2020–2024 5-year housing and
income estimates for Texas census tracts and counties, from the Census Bureau's
table-based Summary File (www2.census.gov; no API key):

    python3 platform/bulk/build_acs_housing.py [--raw DIR]

    data/market/acs5_2024_tx.json.gz
        {"meta": …, "tracts": {GEOID11: {"B25077_001": [E, M], …}}, "counties": {GEOID5: {…}}}

THE CELLS. Estimate E and its 90% margin of error M, exactly as published:
    B25077_001  median value, owner-occupied housing units (dollars)
    B25064_001  median gross rent, renter-occupied units paying cash rent (dollars)
    B25003_001/002/003  occupied units: total / owner / renter
    B25004_001..006     vacant units: total / for rent / rented, not occupied / for sale only / sold, not occupied / seasonal-recreational
    B25035_001  median year structure built
    B19013_001  median household income in the past 12 months (2024 inflation-adjusted dollars)

MISSING AND OPEN-ENDED VALUES ARE KEPT, NOT CLEANED. The Summary File writes
its annotations as numbers: -666666666 (estimate not computable: too few
sample cases, or an open-ended median), -999999999 / -888888888 (not
available / not applicable), -222222222 (MOE not computable), -333333333 (MOE
not appropriate: the estimate is open-ended), -555555555 (estimate controlled,
MOE not appropriate). A top- or bottom-coded median is written as a "jam value"
(2000001 for "$2,000,000 or more" in B25077; JAM lists the ones Texas carries). The store keeps these raw codes;
the reader (market.py) turns every one into words and never into a number.

GEOGRAPHY. 2020 census tracts (summary level 140) and counties (050); the 2020–
2024 ACS is tabulated on 2020 tract definitions, the same vintage as
parcel.tract_geoid. Estimates are period estimates for 2020–2024, not a single
year, and a tract estimate has a sampling error the MOE states.

Terms: U.S. Census Bureau public data. Files, sizes and checksums in the meta.
"""
from __future__ import annotations
import argparse, gzip, hashlib, io, json, os, ssl, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "market", "acs5_2024_tx.json.gz")
BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/"
DOCS = "https://www.census.gov/programs-surveys/acs/data/summary-file.html"
CELLS = {"b25077": ["001"], "b25064": ["001"], "b25003": ["001", "002", "003"],
         "b25004": ["001", "002", "003", "004", "005", "006"], "b25035": ["001"], "b19013": ["001"]}
ANNOTATIONS = {-666666666: "estimate not computable (too few sample cases, or an open-ended median)",
               -999999999: "not available", -888888888: "not applicable",
               -222222222: "MOE not computable (too few sample cases)",
               -333333333: "MOE not appropriate: the estimate is open-ended (top- or bottom-coded)",
               -555555555: "estimate controlled: MOE not appropriate"}
# Jam values: an open-ended median written as a number, always with MOE -333333333. These are the
# ones the Texas rows actually carry (counted on the 2020-2024 file); the reader says any other
# open-ended value as "open-ended" with no reading of its own.
JAM = {"B25077_001": {"2000001": "$2,000,000 or more", "9999": "$9,999 or less"},
       "B25064_001": {"3501": "$3,500 or more", "99": "$99 or less"},
       "B19013_001": {"250001": "$250,000 or more", "2499": "$2,499 or less"},
       "B25035_001": {"1938": "in the table's earliest year-built interval", "2021": "in the table's latest year-built interval"}}
_CA = "/root/.ccr/ca-bundle.crt"


def _fetch(name: str, raw: str | None) -> bytes:
    if raw and os.path.exists(os.path.join(raw, name)):
        with open(os.path.join(raw, name), "rb") as fh:
            return fh.read()
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + name, headers={"User-Agent": "Mozilla/5.0 (acre-acs)"}), timeout=600, context=ctx) as r:
                return r.read()
        except OSError as e:
            last = e
    raise SystemExit(f"{name}: {last}")


def _n(v: str):
    v = v.strip()
    if v == "":
        return None
    try:
        x = float(v)
    except ValueError:
        return None
    return int(x) if x.is_integer() else x


def build(raw: str | None) -> dict:
    tracts: dict = {}
    counties: dict = {}
    files = {}
    for table, cells in CELLS.items():
        name = f"acsdt5y2024-{table}.dat"
        blob = _fetch(name, raw)
        files[table] = {"url": BASE + name, "bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}
        lines = io.StringIO(blob.decode("utf-8", "replace"))
        head = next(lines).rstrip("\n").split("|")
        T = table.upper()
        want = {c: (head.index(f"{T}_E{c}"), head.index(f"{T}_M{c}")) for c in cells}
        for line in lines:
            if not (line.startswith("1400000US48") or line.startswith("0500000US48")):
                continue
            p = line.rstrip("\n").split("|")
            gid = p[0].split("US", 1)[1]
            dest = tracts if p[0].startswith("140") else counties
            row = dest.setdefault(gid, {})
            for c, (ie, im) in want.items():
                row[f"{T}_{c}"] = [_n(p[ie]), _n(p[im])]
    meta = {"source": "U.S. Census Bureau, American Community Survey 2020-2024 5-year estimates, table-based Summary File",
            "docs": DOCS, "files": files, "period": "2020-2024 (5-year period estimate)", "retrieved": date.today().isoformat(),
            "moe": "90% margin of error, as published", "annotations": {str(k): v for k, v in ANNOTATIONS.items()},
            "jam_values": JAM,
            "geography": "2020 census tracts (summary level 140, 11-digit GEOID) and counties (050, 5-digit), Texas",
            "cells": {"B25077_001": "median value of owner-occupied units, $", "B25064_001": "median gross rent, $/month",
                      "B25003_001": "occupied units", "B25003_002": "owner-occupied", "B25003_003": "renter-occupied",
                      "B25004_001": "vacant units", "B25004_002": "vacant: for rent", "B25004_003": "vacant: rented, not occupied",
                      "B25004_004": "vacant: for sale only", "B25004_005": "vacant: sold, not occupied", "B25004_006": "vacant: seasonal/recreational",
                      "B25035_001": "median year structure built", "B19013_001": "median household income, 2024 $"},
            "counts": {"tracts": len(tracts), "counties": len(counties)}, "terms": "U.S. Census Bureau public data"}
    return {"meta": meta, "tracts": tracts, "counties": counties}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", help="directory already holding the .dat files")
    a = ap.parse_args()
    doc = build(a.raw)
    if len(doc["tracts"]) < 6000 or len(doc["counties"]) != 254:
        raise SystemExit(f"incomplete read (tracts {len(doc['tracts'])}, counties {len(doc['counties'])}); the old store is kept")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"ACS 2020-2024 → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.2f} MB): "
          f"{doc['meta']['counts']['tracts']:,} Texas tracts, {doc['meta']['counts']['counties']} counties, {sum(len(v) for v in CELLS.values())} cells")


if __name__ == "__main__":
    main()

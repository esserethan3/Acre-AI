#!/usr/bin/env python3
"""
build_census_tracts — the inner point and the land area of every census tract of Texas, from the Census Bureau's
Gazetteer of 2020 (www2.census.gov, no key):

    python3 platform/bulk/build_census_tracts.py [--file 2020_gaz_tracts_48.txt]

    data/market/census_tracts_2020_tx.json.gz
        {"meta": …, "tracts": {GEOID11: [latitude, longitude, square miles of land]}}

The tracts are those of parcel.tract_geoid and of the ACS store, and stand until the census of 2030. The inner point is
the Bureau's own: the middle of the tract, or a point inside it where the middle lies outside.
platform/qa/location_fit.py reads them. U.S. Census Bureau public data.
"""
from __future__ import annotations
import argparse, gzip, json, os, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "market", "census_tracts_2020_tx.json.gz")
URL = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2020_Gazetteer/2020_gaz_tracts_48.txt"


def tracts(text: str) -> dict[str, list[float]]:
    """{the tract's number: [latitude, longitude, square miles of land]} of the Gazetteer's table."""
    head, *rows = ([cell.strip() for cell in line.split("\t")] for line in text.splitlines() if line.strip())
    number, lat, lon, land = (head.index(name) for name in ("GEOID", "INTPTLAT", "INTPTLONG", "ALAND_SQMI"))
    return {r[number]: [round(float(r[lat]), 5), round(float(r[lon]), 5), float(r[land])]
            for r in sorted(rows, key=lambda r: r[number])}


def write(found: dict[str, list[float]], out: str = OUT) -> None:
    meta = {"source": "U.S. Census Bureau, 2020 Gazetteer, census tracts of Texas", "url": URL,
            "columns": ["latitude", "longitude", "land_sq_mi"]}
    with open(out, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as gz:
        gz.write(json.dumps({"meta": meta, "tracts": found}, separators=(",", ":")).encode())


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--file", help="the Gazetteer's text file, already fetched")
    a = ap.parse_args()
    if a.file:
        with open(a.file, encoding="utf-8") as fh:
            text = fh.read()
    else:
        ask = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (compatible; records-reader)"})
        with urllib.request.urlopen(ask, timeout=120) as answer:
            text = answer.read().decode("utf-8")
    found = tracts(text)
    write(found)
    print(f"{len(found):,} census tracts written to {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()

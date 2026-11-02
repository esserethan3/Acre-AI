#!/usr/bin/env python3
"""
build_radon — EPA's Map of Radon Zones for the 254 Texas counties, from EPA's
own text version of the map (the spreadsheet linked from
www.epa.gov/radon/epa-map-radon-zones, last saved 2025-09-22), checked against
the county polygons of EPA's Report on the Environment radon service
(geodata.epa.gov … /ORD/ROE_Radon/MapServer/0):

    python3 platform/bulk/build_radon.py

    data/hazards/radon_zones_tx.json.gz
        {"meta": …, "counties": {FIPS5: {"name", "zone"}}}

WHAT IT IS. A COUNTY-LEVEL screening map from 1993 (indoor measurements,
geology, aerial radioactivity, soils, foundation types). EPA's legend (the
map's PDF): Zone 1 — highest potential, average indoor radon may be greater
than 4 pCi/L; Zone 2 — moderate, 2 to 4 pCi/L; Zone 3 — low, less than 2 pCi/L.
EPA says the map is for targeting programs and radon-resistant building codes
and "should not be used to determine if individual homes need to be tested":
every home should be tested whatever the zone. It is not a reading for any
building on this parcel.

The spreadsheet names counties ("Anderson, TX"); names are matched to the
tracked county boundaries' FIPS codes. The ROE service's zone per county is
read too, and any county where the two disagree stops the build.

Terms: U.S. EPA; U.S. government work.
"""
from __future__ import annotations
import io, json, os, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import restpull  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "hazards", "radon_zones_tx.json.gz")
PAGE = "https://www.epa.gov/radon/epa-map-radon-zones"
XLS = "https://www.epa.gov/system/files/documents/2024-05/radon_zones-spreadsheet.xls"
ROE = "https://geodata.epa.gov/arcgis/rest/services/ORD/ROE_Radon/MapServer/0"
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
LEGEND = {1: "highest potential — average indoor radon may be greater than 4 pCi/L",
          2: "moderate potential — average indoor radon may be between 2 and 4 pCi/L",
          3: "low potential — average indoor radon may be less than 2 pCi/L"}


def _key(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalpha())


def main() -> None:
    import xlrd
    import hashlib
    raw = restpull.fetch(XLS)
    book = xlrd.open_workbook(file_contents=raw)
    sh = book.sheet_by_name("un-filtered-raw-data")
    with open(COUNTIES, encoding="utf-8") as fh:
        fips_by = {_key(f["properties"]["name"]): str(f["properties"]["fips"]).zfill(5) for f in json.load(fh)["features"]}
    counties: dict = {}
    unmatched = []
    for r in range(sh.nrows):
        row = sh.row_values(r)
        label, state, zone = str(row[0]), str(row[2]).strip(), row[4]
        if state != "Texas" or not label.endswith(", TX"):
            continue
        name = label[:-4].strip()
        fips = fips_by.get(_key(name))
        if fips is None:
            unmatched.append(name)
            continue
        if not isinstance(zone, float) or int(zone) not in LEGEND:
            raise SystemExit(f"{name}: zone {zone!r} is not 1, 2 or 3; nothing written")
        counties[fips] = {"name": name, "zone": int(zone)}
    if unmatched or len(counties) != 254:
        raise SystemExit(f"{len(counties)} of 254 counties matched; unmatched {unmatched}; nothing written")
    roe = restpull.get(ROE + "/query", {"where": "STATEFP='48'", "outFields": "CNTYIDFP,RadonZone", "returnGeometry": "false", "f": "json"})
    roe_zone = {str(f["attributes"]["CNTYIDFP"]).zfill(5): f["attributes"]["RadonZone"] for f in roe.get("features") or []}
    disagree = {k: (v["zone"], roe_zone.get(k)) for k, v in counties.items() if roe_zone.get(k) != v["zone"]}
    if disagree:
        raise SystemExit(f"the spreadsheet and EPA's ROE service disagree for {len(disagree)} counties: {dict(list(disagree.items())[:5])}; nothing written")
    meta = {"source": "U.S. EPA Map of Radon Zones — text version (spreadsheet, last saved 2025-09-22), checked against EPA's ROE radon service",
            "page": PAGE, "spreadsheet": XLS, "check_service": ROE, "retrieved": date.today().isoformat(),
            "sha256": hashlib.sha256(raw).hexdigest(), "map_year": 1993, "legend": {str(k): v for k, v in LEGEND.items()},
            "counts": {"counties": len(counties), **{f"zone_{z}": sum(1 for v in counties.values() if v["zone"] == z) for z in (1, 2, 3)},
                       "roe_agreement": f"{len(counties) - len(disagree)}/{len(counties)}"},
            "meaning": "county-level screening for targeting programs and building codes; EPA: not for deciding whether a home needs testing — test every home",
            "terms": "U.S. EPA; U.S. government work"}
    mb = restpull.write(OUT, {"meta": meta, "counties": counties})
    print(f"EPA radon zones → {os.path.relpath(OUT, ROOT)} ({mb:.3f} MB): {meta['counts']}")


if __name__ == "__main__":
    main()

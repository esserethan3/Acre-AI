#!/usr/bin/env python3
"""
build_flash_flood_risk — TWDB's flash flood hazard grid and provisional Flash Flood Risk Areas for the 30 counties of the
July 2025 disaster declaration, from TWDB's Senate Bill 3 map service:

    python3 platform/bulk/build_flash_flood_risk.py

    data/water/flash_flood_risk.json   every cell of TWDB's 1 km Flash Flood Hazard Analysis Grid (0.01°): the Flash Flood
                                       Hazard Index, the buildings and population TWDB counts in the cell's 0.2 percent
                                       (500-year) floodplain, and how many pieces of the provisional Flash Flood Risk Area
                                       of each kind the cell holds; and each county's totals

WHAT IT IS. Senate Bill 3 (89th Legislature, 2nd called session, 2025) added Subchapter M to Water Code chapter 16. A
"flash flood-prone area" is an area in the governor's disaster declaration for the July 2025 Hill Country floods
(§ 16.501). TWDB "shall identify each area in a flash flood-prone area that: (1) has a history of consistent or severe
flooding; and (2) ... warrants the installation, maintenance, and operation of one or more outdoor warning sirens"
(§ 16.502(a)); inside a city the city, and in a county's unincorporated area the county, "shall install, maintain, and
operate" the siren (§ 16.502(c)); and TWDB's identification "is final and binding" (§ 16.502(g)).

TWDB's provisional map (User Guide version 2.0, effective October 2026) scores a Flash Flood Hazard Index (FFHI) from 13
weighted factors on a 1 km grid: low below 0.525, medium from 0.525, high from 0.55. A provisional Flash Flood Risk
Area is where FFHI of at least 0.525 meets exposure in the 2024 Flood Quilt's 0.2 percent annual chance floodplain:
within 500 m of a camp, campground or RV park, over a park, or over a building (or a building within 500 m of a NOAA
flash flood record).

WHAT IT IS NOT. TWDB: the results "are not intended for site-specific or parcel-level determinations", the product
"should not be used for regulatory determinations", and "Absence from the mapped areas should not be interpreted as
absence of risk". The map is provisional: counties may request revisions and Siren Not Warranted determinations before
TWDB finalizes it.

The grid is read whole, geometry at the service's own WGS84 to six decimals. Every cell must be a 0.01° square on one
lattice, a location two subbasins' grids share must carry the same values, and a risk-area piece must name a cell the
grid holds, or nothing is written. The pieces are counted on the server by cell, class and county, and the counts must
add up to the layer's own count of included pieces. Fewer than 83,000 cells, a class not read here, or other than 30
counties stops the build. Queries follow the network rule (arcgis_pull.query). TWDB's disclaimer is kept in the meta.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import query                                      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "flash_flood_risk.json")
SERVICE = "https://gis1.twdb.texas.gov/server/rest/services/WSC-FSCA-FM/SB3_PFFRA_and_Grid/MapServer"
GRID, PIECES = 0, 1
STEP = 0.01
PAGE = 10000
GRID_FIELDS = "OBJECTID,Unique_ID,Hazard_Index,Building_Count_500_year,Population_Total_500_year"
CLASSES = {"Moderate to High and Contains Buildings": "buildings",
           "Contains a Park": "park",
           "Contains a Camp, Campground, and or RV Park": "camp"}
ORDER = ("buildings", "park", "camp")
PAGES = ("https://www.twdb.texas.gov/about/sb3/",
         "https://www.twdb.texas.gov/about/sb3/doc/Provisional-Flash-Flood-Risk-Area-Map-User-Guide.pdf",
         "https://capitol.texas.gov/tlodocs/892/billtext/html/SB00003F.htm")
DISCLAIMER = ("Results are dependent on the quality, resolution, and recency of available datasets, and are generalized "
              "at a 1-kilometer scale. Therefore, they are not intended for site-specific or parcel-level determinations. "
              "This product should not be used for regulatory determinations. ... Absence from the mapped areas should "
              "not be interpreted as absence of risk. ... Neither the State of Texas nor the TWDB assumes any legal "
              "liability or responsibility or makes any guarantees or warranties as to the accuracy, completeness, or "
              "suitability of the information for any particular purpose.")


def _corner(f: dict) -> tuple[float, float, float, float]:
    ring = ((f.get("geometry") or {}).get("rings") or [[]])[0]
    if len(ring) < 4:
        raise RuntimeError(f"grid cell {(f.get('attributes') or {}).get('Unique_ID')} has no ring; nothing is written")
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)


def lattice(features: list[dict]) -> tuple[float, float, dict[str, tuple[int, int]], dict[tuple[int, int], list]]:
    """The grid's origin, each cell id's (i, j) and each location's values [FFHI, buildings, population]. A cell that is
    not a 0.01° square on the first cell's lattice, or a shared location whose values differ, stops the build."""
    if not features:
        raise RuntimeError("TWDB's grid answered no cells; nothing is written")
    x0, y0, _, _ = _corner(features[0])
    ox, oy = round(x0 - round(x0 / STEP) * STEP, 6), round(y0 - round(y0 / STEP) * STEP, 6)
    ids: dict[str, tuple[int, int]] = {}
    cells: dict[tuple[int, int], list] = {}
    for f in features:
        a = f.get("attributes") or {}
        uid = str(a.get("Unique_ID") or "").strip()
        xa, ya, xb, yb = _corner(f)
        i, j = round((xa - ox) / STEP), round((ya - oy) / STEP)
        if (abs(i * STEP + ox - xa) > 2e-6 or abs(j * STEP + oy - ya) > 2e-6
                or abs(xb - xa - STEP) > 2e-6 or abs(yb - ya - STEP) > 2e-6):
            raise RuntimeError(f"grid cell {uid} at ({xa}, {ya}) is not a {STEP}° square on the grid's lattice; "
                               "nothing is written")
        if not uid or uid in ids:
            raise RuntimeError(f"grid cell id {uid!r} is missing or repeated; nothing is written")
        h = a.get("Hazard_Index")
        if h is None:
            raise RuntimeError(f"grid cell {uid} has no Flash Flood Hazard Index; nothing is written")
        v = [float(h), int(a.get("Building_Count_500_year") or 0), int(a.get("Population_Total_500_year") or 0)]
        if (i, j) in cells and cells[(i, j)] != v:
            raise RuntimeError(f"grid cell {uid} shares its location with another cell whose values differ; "
                               "nothing is written")
        ids[uid] = (i, j)
        cells[(i, j)] = v
    return ox, oy, ids, cells


def pieces(rows: list[dict], ids: dict[str, tuple[int, int]]) -> tuple[dict[tuple[int, int], list[int]], dict[str, dict]]:
    """Each location's count of included risk-area pieces by class, and each county's totals, from the server's counts
    by cell, class and county. A class not read here or a cell the grid does not hold stops the build."""
    at: dict[tuple[int, int], list[int]] = {}
    county: dict[str, dict] = {}
    for r in rows:
        cls = CLASSES.get(str(r.get("Visualization") or ""))
        if cls is None:
            raise RuntimeError(f"a risk-area class {r.get('Visualization')!r} is not one this build reads; nothing is written")
        uid = str(r.get("FFRA_Grid") or "").strip()
        if uid not in ids:
            raise RuntimeError(f"risk-area pieces name grid cell {uid!r}, which the grid does not hold; nothing is written")
        n = int(r.get("n") or 0)
        k = ORDER.index(cls)
        at.setdefault(ids[uid], [0, 0, 0])[k] += n
        c = county.setdefault(str(r.get("County_Name") or "").strip(), {"pieces": [0, 0, 0], "cells": set()})
        c["pieces"][k] += n
        c["cells"].add(ids[uid])
    return at, {name: {"pieces": dict(zip(ORDER, c["pieces"])), "cells": len(c["cells"])}
                for name, c in sorted(county.items())}


def build(out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    feats: list[dict] = []
    offset = 0
    while True:
        d = query(f"{SERVICE}/{GRID}", {"where": "1=1", "outFields": GRID_FIELDS, "orderByFields": "OBJECTID",
                                        "resultOffset": offset, "resultRecordCount": PAGE, "returnGeometry": "true",
                                        "outSR": "4326", "geometryPrecision": 6, "f": "json"})
        got = d.get("features")
        if got is None:
            raise RuntimeError(f"TWDB's grid answered without features at offset {offset}; nothing is written")
        feats.extend(got)
        if not got or (not d.get("exceededTransferLimit") and len(got) < PAGE):
            break
        offset += len(got)
    n_grid = int(query(f"{SERVICE}/{GRID}", {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    if len(feats) != n_grid or n_grid < 83000:
        raise RuntimeError(f"{len(feats):,} grid cells read against the {n_grid:,} TWDB's layer counts (83,551 on "
                           "2026-11-06); nothing is written")
    ox, oy, ids, cells = lattice(feats)
    stats = query(f"{SERVICE}/{PIECES}", {
        "where": "Include = 1", "groupByFieldsForStatistics": "FFRA_Grid,Visualization,County_Name",
        "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}]),
        "f": "json"})
    rows = [f.get("attributes") or {} for f in stats.get("features") or []]
    if stats.get("exceededTransferLimit"):
        raise RuntimeError("the server's counts of risk-area pieces came back cut short; nothing is written")
    n_pieces = int(query(f"{SERVICE}/{PIECES}", {"where": "Include = 1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    if sum(int(r.get("n") or 0) for r in rows) != n_pieces:
        raise RuntimeError(f"the counts by cell add up to {sum(int(r.get('n') or 0) for r in rows):,} pieces against the "
                           f"{n_pieces:,} TWDB's layer counts; nothing is written")
    at, counties = pieces(rows, ids)
    if len(counties) != 30:
        raise RuntimeError(f"the risk areas name {len(counties)} counties, not SB 3's 30; nothing is written")
    out_cells = {f"{i},{j}": v + at.get((i, j), [0, 0, 0]) for (i, j), v in sorted(cells.items())}
    h = [v[0] for v in cells.values()]
    meta = {
        "source": "TWDB — Senate Bill 3 provisional Flash Flood Risk Area map: the Flash Flood Hazard Analysis Grid (1 km) "
                  "and the provisional Flash Flood Hazard Areas from the 2024 Flood Quilt",
        "layers": [f"{SERVICE}/{GRID}", f"{SERVICE}/{PIECES}"],
        "pages": list(PAGES),
        "user_guide": "User Guide for the Provisional Flash Flood Risk Area Mapping Tool, version 2.0, effective October 2026",
        "retrieved": read_at[:10],             # the freshness page's date: it reads retrieved, fetched or built
        "read_at": read_at,
        "grid_cells": len(feats),
        "locations": len(cells),
        "classes": {"low": "FFHI below 0.525", "medium": "0.525 to below 0.55", "high": "0.55 and up"},
        "by_class": {"low": sum(1 for x in h if x < 0.525), "medium": sum(1 for x in h if 0.525 <= x < 0.55),
                     "high": sum(1 for x in h if x >= 0.55)},
        "pieces": n_pieces,
        "pieces_by_kind": {k: sum(c["pieces"][k] for c in counties.values()) for k in ORDER},
        "cells_with_pieces": len(at),
        "disclaimer": DISCLAIMER,
    }
    out = {"meta": meta, "grid": {"step": STEP, "x0": ox, "y0": oy},
           "columns": ["ffhi", "buildings_500yr", "population_500yr"] + [f"pieces_{k}" for k in ORDER],
           "counties": counties, "cells": out_cells}
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, separators=(",", ":"))
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("TWDB SB 3 flash flood hazard grid and provisional risk areas →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['grid_cells']:,} cells at {m['locations']:,} locations; {m['by_class']}; {m['pieces']:,} risk-area pieces "
          f"in {m['cells_with_pieces']:,} cells {m['pieces_by_kind']}")

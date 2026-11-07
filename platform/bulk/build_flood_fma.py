#!/usr/bin/env python3
"""
build_flood_fma — the FEMA Flood Mitigation Assistance projects TWDB maps for Texas (its 2015-2022 applications), per
county, from TWDB's grants map service:

    python3 platform/bulk/build_flood_fma.py

    data/water/flood_fma.json   each county's projects: the project, the city, county or district that applied, its type
                                (elevation, acquisition, drainage, planning), fiscal year, structures mitigated, status and
                                the federal, local and total amounts

WHAT IT IS. TWDB: "The Flood Mitigation Assistance (FMA) grant program under the Federal Emergency Management Agency
(FEMA), provides federal funding to help states and communities pay for cost-effective ways to reduce or eliminate the
long-term risk of flood damage to repetitive-loss and severe repetitive-loss structures that are insured under the
National Flood Insurance Program (NFIP). The Texas Water Development Board (TWDB) administers the FMA grant program for
the State of Texas on behalf of FEMA." Communities apply on owners' behalf: "Property owners cannot apply directly to the
TWDB or FEMA for an FMA grant" (TWDB's FMA page, read 2026-11-06).

WHAT IT IS NOT. A list of applications and grants, some still under review; not a finding about any structure or parcel.
The layer is TWDB's "2015-2022 Applications": later cycles are not on it.

Each project is placed in the county holding the point TWDB maps for it (a community-level point: the city, county or
district that applied), by the point's own geometry rather than its two-decimal LAT/LON fields. A point in no Texas
county, a type or status not read here, a missing amount or fewer than 100 projects stops the build. The projects'
summaries are not kept. Queries follow the network rule (arcgis_pull.query).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import query                                      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import landoverlay                                                 # noqa: E402

OUT = os.path.join(ROOT, "data", "water", "flood_fma.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
LAYER = "https://gis1.twdb.texas.gov/server/rest/services/WSC-FSCA-Grants/TWDB_FMA_Projects/MapServer/0"
PAGE_URL = "https://www.twdb.texas.gov/financial/programs/FMA/index.asp"
FIELDS = "OBJECTID,PROJECT_NAME,SUBAPPLICANT,TYPE,FY,Structures_Mitigated,STATUS,FEDERAL,LOCAL,TOTAL"
TYPES = ("Elevation", "Acquisition", "Drainage", "Planning")
STATUSES = ("Complete", "In Progress", "Application Under Review")
COLUMNS = ["project", "applicant", "type", "fy", "structures", "status", "federal", "local", "total"]


def _bbox(geom: dict) -> tuple[float, float, float, float]:
    t, c = geom.get("type"), geom.get("coordinates") or []
    pts = [p for poly in ([c] if t == "Polygon" else c) for ring in poly for p in ring]
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def counties(path: str = COUNTIES) -> list[tuple[str, str, tuple, dict]]:
    with open(path, encoding="utf-8") as fh:
        return [(f["properties"]["fips"], f["properties"]["name"], _bbox(f["geometry"]), f["geometry"])
                for f in json.load(fh)["features"]]


def county_of(lon: float, lat: float, cs: list) -> str | None:
    for fips, _, bb, geom in cs:
        if bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3] and landoverlay._in_geom(lon, lat, geom):
            return fips
    return None


def rows(features: list[dict], cs: list) -> dict[str, list[list]]:
    """{county FIPS: [project rows]} from the layer's features. A point in no Texas county, an unread type or status,
    or a missing amount stops the build."""
    out: dict[str, list[list]] = {}
    for f in features:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        name = str(a.get("PROJECT_NAME") or "").strip()
        if a.get("TYPE") not in TYPES or a.get("STATUS") not in STATUSES:
            raise RuntimeError(f"FMA project {name!r}: type {a.get('TYPE')!r} or status {a.get('STATUS')!r} is not one "
                               "this build reads; nothing is written")
        if any(a.get(k) is None for k in ("FEDERAL", "LOCAL", "TOTAL")):
            raise RuntimeError(f"FMA project {name!r} has no federal, local or total amount; nothing is written")
        x, y = g.get("x"), g.get("y")
        fips = county_of(float(x), float(y), cs) if x is not None and y is not None else None
        if fips is None:
            raise RuntimeError(f"FMA project {name!r} at {g.get('x')}, {g.get('y')} lies in no Texas county; "
                               "nothing is written")
        out.setdefault(fips, []).append([name, str(a.get("SUBAPPLICANT") or "").strip(), a["TYPE"], a.get("FY"),
                                         a.get("Structures_Mitigated"), a["STATUS"],
                                         round(float(a["FEDERAL"]), 2), round(float(a["LOCAL"]), 2),
                                         round(float(a["TOTAL"]), 2)])
    for v in out.values():
        v.sort(key=lambda r: (-r[8], r[0]))
    return dict(sorted(out.items()))


def build(out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    d = query(LAYER, {"where": "1=1", "outFields": FIELDS, "orderByFields": "OBJECTID", "returnGeometry": "true",
                      "outSR": "4326", "resultRecordCount": 2000, "f": "json"})
    feats = d.get("features")
    if feats is None or d.get("exceededTransferLimit"):
        raise RuntimeError("TWDB's FMA layer answered without its features, or cut short; nothing is written")
    n = int(query(LAYER, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    if len(feats) != n or n < 100:
        raise RuntimeError(f"{len(feats)} FMA projects read against the {n} TWDB's layer counts (102 on 2026-11-06); "
                           "nothing is written")
    by = rows(feats, counties())
    flat = [r for v in by.values() for r in v]
    meta = {
        "source": "TWDB — FEMA Flood Mitigation Assistance projects, 2015-2022 applications (TWDB's grants map service)",
        "layer": LAYER,
        "page": PAGE_URL,
        "retrieved": read_at[:10],             # the freshness page's date: it reads retrieved, fetched or built
        "read_at": read_at,
        "projects": len(flat),
        "counties": len(by),
        "by_type": {t: sum(1 for r in flat if r[2] == t) for t in TYPES},
        "by_status": {s: sum(1 for r in flat if r[5] == s) for s in STATUSES},
        "fiscal_years": [min(r[3] for r in flat), max(r[3] for r in flat)],
        "federal": round(sum(r[6] for r in flat), 2),
        "total": round(sum(r[8] for r in flat), 2),
        "structures": sum(int(r[4] or 0) for r in flat),
        "placement": "the county holding the point TWDB maps for the project (a community-level point), by its geometry",
    }
    out = {"meta": meta, "columns": COLUMNS, "counties": by}
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=0, separators=(",", ":"))
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("TWDB FEMA Flood Mitigation Assistance projects →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['projects']} projects in {m['counties']} counties, FY{m['fiscal_years'][0]}–{m['fiscal_years'][1]}; "
          f"{m['by_type']}; {m['by_status']}; ${m['federal']:,.0f} federal of ${m['total']:,.0f}")

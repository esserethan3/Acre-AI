#!/usr/bin/env python3
"""
build_low_water_crossings — the low water crossings the 2023 regional flood plans map in Texas, from TWDB's State Flood
Plan viewer:

    python3 platform/bulk/build_low_water_crossings.py

    data/water/low_water_crossings.json   {"meta": …, "columns": […], "crossings": [[…], …]}

WHAT A ROW IS. One point of the plans' existing-condition flood exposure (ExFldExpAll) that the planning group marked a
low water crossing (EXP_LWC Yes): its position as the service gives it in WGS84, to the source's own precision; its
county; its exposure type (a roadway stream crossing, a roadway segment, or other, with the group's description where
it gave one); the lowest annual chance of a flood reaching it (10, 4, 1 or 0.2 percent, or Unknown); the flood risk
types the group recorded (riverine, coastal, urban or local, playa, other); and, where the group gave them, the
inundation depth in feet and the velocity in feet per second. TWDB's Exhibit D, Data Submittal Guidelines for Regional
Flood Planning (April 2021, Table 14), defines each field: FLOOD_FREQ is the "Lowest annual probability of occurrence".

WHAT IT IS NOT. A planning group's inventory of crossings its existing-condition flood hazard reaches, not a closure
record, a road's flood history or a design flood elevation. A crossing the inventory misses is not shown to be dry.

The layer's count must be met and every row must carry the Exhibit's values, a position in Texas and EXP_LWC Yes, or
nothing is written. The population, critical-facility and vulnerability fields are not kept. The county is kept as the
group wrote it: Exhibit D asks for one county on an exposure, and 15 crossings list several (counted in the meta). Queries follow the
network rule (arcgis_pull.query).
"""
from __future__ import annotations

import collections
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import in_texas, query                            # noqa: E402
from positions import keep                                         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "low_water_crossings.json")
LAYER = "https://gis2.twdb.texas.gov/server/rest/services/OOP_FP_SFPV/Existing_Flood_Risk_Map/MapServer/5"
EXHIBIT_D = ("https://www.twdb.texas.gov/flood/planning/planningdocu/2023/doc/05_Exhibit_D_DataSubmittalGuidelines_July2021.pdf",
             "54cf14ed168d4f712a2bcf0fa991c62b644d62b210eb67f1bc62e917e41359be")
FIELDS = ("OBJECTID,EXPORIG_ID,EXEXPALLID,COUNTY,RFPG_NUM,EXP_TYPE,EXP_DESC,EXP_LWC,FLOOD_FREQ,INUN_DEPTH,VELOCITY,"
          "FLD_TP_RIV,FLD_TP_CST,FLD_TP_LOC,FLD_TP_PLY,FLD_TP_OTH")
TYPES = {"Roadway Stream Crossing": "roadway stream crossing", "Roadway Segment": "roadway segment", "Other": "other"}
FREQS = {"10": 10.0, "4": 4.0, "1": 1.0, "0.2": 0.2, "Unknown": None}
RISKS = (("FLD_TP_RIV", "riverine"), ("FLD_TP_CST", "coastal"), ("FLD_TP_LOC", "urban or local"), ("FLD_TP_PLY", "playa"),
         ("FLD_TP_OTH", "other"))
COLUMNS = ["id", "lat", "lon", "county", "type", "description", "annual_chance_pct", "risks", "depth_ft", "velocity_fps", "rfpg"]
PAGE = 2000


def row(f: dict) -> list:
    a = f.get("attributes") or {}
    g = f.get("geometry") or {}
    lon, lat = g.get("x"), g.get("y")
    rid = str(a.get("EXPORIG_ID") or a.get("EXEXPALLID") or a.get("OBJECTID") or "").strip()
    if lat is None or lon is None or not in_texas(lat, lon):
        raise RuntimeError(f"crossing {rid}: no position in Texas ({lat}, {lon}); nothing is written")
    if str(a.get("EXP_LWC") or "").strip() != "Yes":
        raise RuntimeError(f"crossing {rid}: EXP_LWC is {a.get('EXP_LWC')!r} on the low water crossing layer; nothing is written")
    t = str(a.get("EXP_TYPE") or "").strip()
    if t not in TYPES:
        raise RuntimeError(f"crossing {rid}: exposure type {a.get('EXP_TYPE')!r} is not one read here; nothing is written")
    fq = str(a.get("FLOOD_FREQ") or "").strip()
    if fq not in FREQS:
        raise RuntimeError(f"crossing {rid}: FLOOD_FREQ {a.get('FLOOD_FREQ')!r} is not one of {sorted(FREQS)}; nothing is written")
    risks = []
    for field, word in RISKS:
        v = str(a.get(field) or "No").strip()
        if v not in ("Yes", "No"):
            raise RuntimeError(f"crossing {rid}: {field} is {a.get(field)!r}; nothing is written")
        if v == "Yes":
            risks.append(word)
    desc = " ".join(str(a.get("EXP_DESC") or "").split()) or None
    num = str(a.get("RFPG_NUM") or "").strip()
    depth, vel = a.get("INUN_DEPTH"), a.get("VELOCITY")
    return [rid, keep(lat), keep(lon), str(a.get("COUNTY") or "").strip() or None, TYPES[t], desc, FREQS[fq], risks,
            float(depth) if isinstance(depth, (int, float)) and depth > 0 else None,
            float(vel) if isinstance(vel, (int, float)) and vel > 0 else None,
            int(num) if num.isdigit() and 1 <= int(num) <= 15 else None]


def fetch() -> tuple[list[dict], int]:
    n = int(query(LAYER, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(LAYER, {"where": "1=1", "outFields": FIELDS, "returnGeometry": "true", "outSR": "4326",
                          "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": PAGE, "f": "json"})
        page = d.get("features") or []
        if not page:
            raise RuntimeError(f"TWDB's layer stopped at {len(out)} of {n} crossings; nothing is written")
        out.extend(page)
    return out, n


def build(out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    feats, n = fetch()
    rows = [row(f) for f in feats]
    if len(rows) != n or n < 9000:
        raise RuntimeError(f"{len(rows)} crossings read against the {n} the layer counts (9,322 on 2026-11-06); nothing is written")
    ids = collections.Counter(r[0] for r in rows)
    dup = [k for k, c in ids.items() if c > 1]
    meta = {
        "source": "Texas Water Development Board — the 2024 State Flood Plan viewer's Existing Flood Risk Map: the low "
                  "water crossings of the 2023 regional flood plans' existing-condition flood exposure",
        "source_url": LAYER,
        "read_at": read_at,
        "retrieved": read_at[:10],
        "exhibit_d": {"url": EXHIBIT_D[0], "sha256": EXHIBIT_D[1], "where": "section 3.5.3, ExFldExpAll, Table 14"},
        "note": ("A planning group's inventory of the crossings its existing-condition flood hazard reaches: not a closure "
                 "record, a road's flood history or a design flood elevation, and a crossing it misses is not shown to "
                 "be dry. annual_chance_pct is the lowest annual chance of a flood reaching the crossing (Exhibit D: "
                 "'Lowest annual probability of occurrence'); None where the group recorded Unknown."),
        "crossings": len(rows),
        "by_type": dict(collections.Counter(r[4] for r in rows).most_common()),
        "by_annual_chance_pct": {str(k): v for k, v in collections.Counter(r[6] for r in rows).most_common()},
        "with_depth": sum(1 for r in rows if r[8] is not None),
        "with_velocity": sum(1 for r in rows if r[9] is not None),
        "counties": len({c.strip() for r in rows if r[3] for c in r[3].split(",")}),
        "rows_listing_several_counties": sum(1 for r in rows if r[3] and "," in r[3]),
        "duplicate_ids": len(dup),
    }
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "columns": COLUMNS, "crossings": sorted(rows, key=lambda r: (r[1], r[2]))}, fh,
                  separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("TWDB State Flood Plan — low water crossings →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['crossings']:,} crossings in {m['counties']} counties; {m['by_type']}; annual chance {m['by_annual_chance_pct']}; "
          f"depth on {m['with_depth']}, velocity on {m['with_velocity']}")

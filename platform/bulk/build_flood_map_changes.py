#!/usr/bin/env python3
"""
build_flood_map_changes — FEMA's letters of map change in Texas, from the National Flood Hazard Layer's map service:

    python3 platform/bulk/build_flood_map_changes.py

    data/water/flood_map_changes.json   {"meta": …, "loma_columns": […], "lomas": [[…], …],
                                         "lomr_columns": […], "lomrs": [{"p": […], "rings": [[[lon, lat], …], …]}, …]}

WHAT IS READ. Two layers of FEMA's NFHL (hazards.fema.gov, public/NFHL/MapServer), both filtered to Texas:
- layer 34, LOMAs: FEMA's completed determinations on a structure or lot — a Letter of Map Amendment (LOMA), or a
  Letter of Map Revision based on Fill (LOMR-F, LOMR-FW, LOMR-VZ) — each with its case number, the date the case ended,
  its category, the kind of lot (a single structure or lot, or several), FEMA's outcome ("Structure removed-Property
  partially inundated", "Property removed", "Structure denied" and so on), FEMA's revalidation status and a point;
- layer 1, LOMRs: the areas a Letter of Map Revision revised, with the case number, the effective date and the status
  (Effective, Superseded, Incorporated, Revalidated).
Texas is the community number's state code (CID 48…) for the letters and the DFIRM id's (48…) for the revisions.

WHAT IS NOT KEPT. The letters' PROJECTNAME, which names the property and can carry an owner's name or a street address,
and the link to the letter's PDF, which does. No person's name or address is stored. The status (every one Completed)
and the determination type (every one a determination letter) are checked and not kept.

WHAT IT IS NOT. A letter is FEMA's determination for the structure or lot it names, on the map then effective. It is not
a determination for any other property, and a later map supersedes it unless FEMA revalidated it. FEMA's fact sheet
(October 2012, "Understanding FEMA's Summary of Map Actions and Revalidation Letter") gives the rule: when a revised
FIRM panel becomes effective, all previous map changes for that panel are superseded; FEMA's Summary of Map Actions
sorts each earlier letter as incorporated, superseded or revalidated; a superseded letter "is no longer valid and the
property or structure is considered to be located within a Special Flood Hazard Area" on the revised map; and the
Revalidation Letter lists the ones that remain valid. The layer's REVAL_STAT is carried as FEMA writes it.

Positions are the service's own, in WGS84, kept to eight decimals (positions.keep). A letter whose point is not in a
Texas county (or within 1 km of one, for a point on the shore) is set aside and listed in meta, though its community
number is a Texas one: 43 on 2026-11-07, 18 east of the Sabine in Louisiana, 14 north of the Red River in Oklahoma, 10
farther north in Kansas, Missouri and beyond, and 1 in New Mexico. A letter dated after the day it was read keeps no
date and is listed too (one, dated 2028-05-31). Counts must meet the service's own
counts for the same query, or nothing is written. Queries follow the network rule (arcgis_pull.query).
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
OUT = os.path.join(ROOT, "data", "water", "flood_map_changes.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
SERVICE = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
LOMA_LAYER, LOMR_LAYER = SERVICE + "/34", SERVICE + "/1"
LOMA_WHERE, LOMR_WHERE = "CID LIKE '48%'", "DFIRM_ID LIKE '48%'"
LOMA_FIELDS = "OBJECTID,CASENUMBER,STATUS,PROJECTCATEGORY,DATEENDED,CID,DETERMINATIONTYPE,REVAL_STAT,LOTTYPE,OUTCOME"
LOMR_FIELDS = "OBJECTID,DFIRM_ID,LOMR_ID,EFF_DATE,CASE_NO,SCALE,STATUS"
CATEGORIES = ("LOMA", "LOMR-F", "LOMR-FW", "LOMR-VZ")
LOMR_STATUSES = ("Effective", "Superseded", "Incorporated", "Revalidated")
LOMA_COLUMNS = ["case", "category", "ended", "outcome", "lot", "reval", "cid", "lat", "lon"]
LOMR_COLUMNS = ["case", "lomr_id", "effective", "status", "dfirm_id", "scale"]
PAGE = 2000
SOMA_FACT_SHEET = {"title": "Understanding FEMA's Summary of Map Actions and Revalidation Letter (FEMA, October 2012)",
                   "copy_read": "https://lakejackson-tx.gov/DocumentCenter/View/4652/"
                                "understanding_fema_s_summary_of_map_actions_and_revalidation_letter",
                   "sha256": "9b980021adce561e6a4459acdad4b96521b5af9e650aacff2434fab3bb1e6138"}


def _day(ms) -> str | None:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d") if isinstance(ms, (int, float)) else None


def fetch(layer: str, where: str, fields: str, page: int = PAGE) -> list[dict]:
    """Every feature the query selects, in WGS84, paged by OBJECTID; the count must be the service's own."""
    n = int(query(layer, {"where": where, "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(layer, {"where": where, "outFields": fields, "returnGeometry": "true", "outSR": "4326",
                          "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": page, "f": "json"})
        got = d.get("features") or []
        if not got:
            raise RuntimeError(f"FEMA's layer stopped at {len(out):,} of the {n:,} it counts; nothing is written")
        out.extend(got)
    if len(out) != n or len({f["attributes"]["OBJECTID"] for f in out}) != n:
        raise RuntimeError(f"{len(out):,} features read against the {n:,} FEMA's layer counts; nothing is written")
    return out


class Codes:
    """A value's index in a table kept in meta, so the store does not repeat FEMA's long outcome words."""
    def __init__(self):
        self.values: list[str] = []
        self._i: dict[str, int] = {}

    def __call__(self, v) -> int | None:
        v = " ".join(str(v).split()) if v is not None else None
        if not v:
            return None
        if v not in self._i:
            self._i[v] = len(self.values)
            self.values.append(v)
        return self._i[v]


class InTexas:
    """Whether a point lies in a Texas county, or within EDGE_M of one (a point on the coast or a shoreline): the
    bounding box of arcgis_pull.in_texas reaches into Oklahoma, New Mexico and Louisiana, and fourteen letters with a
    Texas community number sit there (measured 2026-11-07)."""
    EDGE_M = 1000.0

    def __init__(self, path: str = COUNTIES):
        import shapely
        from shapely.strtree import STRtree
        with open(path, encoding="utf-8") as fh:
            self.geoms = [shapely.geometry.shape(f["geometry"]) for f in json.load(fh)["features"]]
        self.tree = STRtree(self.geoms)

    def __call__(self, lat: float, lon: float) -> bool:
        import shapely
        from pyproj import Geod
        from shapely.ops import nearest_points
        p = shapely.Point(lon, lat)
        if any(self.geoms[i].covers(p) for i in self.tree.query(p)):
            return True
        g = self.geoms[int(self.tree.nearest(p))]
        q = nearest_points(g, p)[0]
        return Geod(ellps="GRS80").inv(lon, lat, q.x, q.y)[2] <= self.EDGE_M


def lomas(feats: list[dict], read_day: str, in_tx=None):
    outcome, lot, reval = Codes(), Codes(), Codes()
    in_tx = in_tx or InTexas()
    rows, outside, after = [], [], []
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        case = str(a.get("CASENUMBER") or "").strip()
        if str(a.get("STATUS") or "") != "Completed" or str(a.get("DETERMINATIONTYPE") or "") != "DetermLetter":
            raise RuntimeError(f"letter {case}: status {a.get('STATUS')!r}, type {a.get('DETERMINATIONTYPE')!r} — not the "
                               "completed determinations read on 2026-11-07; nothing is written")
        cat = str(a.get("PROJECTCATEGORY") or "").strip()
        if cat not in CATEGORIES:
            raise RuntimeError(f"letter {case}: category {cat!r} is not one of {CATEGORIES}; nothing is written")
        lat, lon = g.get("y"), g.get("x")
        if lat is None or lon is None or not in_texas(lat, lon) or not in_tx(lat, lon):
            outside.append({"case": case, "cid": a.get("CID"), "lat": keep(lat), "lon": keep(lon)})
            continue
        day = _day(a.get("DATEENDED"))
        if day and day > read_day:
            after.append({"case": case, "ended": day})
            day = None
        rows.append([case, cat, day, outcome(a.get("OUTCOME")), lot(a.get("LOTTYPE")), reval(a.get("REVAL_STAT")),
                     str(a.get("CID") or "").strip() or None, keep(lat), keep(lon)])
    return rows, {"outcomes": outcome.values, "lots": lot.values, "reval": reval.values}, outside, after


def lomrs(feats: list[dict]):
    out = []
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        st = str(a.get("STATUS") or "").strip()
        if st not in LOMR_STATUSES:
            raise RuntimeError(f"LOMR {a.get('CASE_NO')}: status {st!r} is not one of {LOMR_STATUSES}; nothing is written")
        rings = [[[keep(x), keep(y)] for x, y in r] for r in g.get("rings") or []]
        if not rings or not all(in_texas(p[1], p[0]) for r in rings for p in r):
            raise RuntimeError(f"LOMR {a.get('CASE_NO')}: no area, or a vertex outside Texas; nothing is written")
        out.append({"p": [str(a.get("CASE_NO") or "").strip(), a.get("LOMR_ID"), _day(a.get("EFF_DATE")), st,
                          a.get("DFIRM_ID"), a.get("SCALE")], "rings": rings})
    return out


def build(out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lf = fetch(LOMA_LAYER, LOMA_WHERE, LOMA_FIELDS)
    rows, codes, outside, after = lomas(lf, read_at[:10])
    rf = fetch(LOMR_LAYER, LOMR_WHERE, LOMR_FIELDS, page=1000)
    areas = lomrs(rf)
    def by(i: int, tbl: list | None = None) -> dict:
        return dict(collections.Counter(("(unstated)" if r[i] is None else tbl[r[i]] if tbl is not None else r[i])
                                        for r in rows).most_common())
    meta = {
        "source": "FEMA — the National Flood Hazard Layer's letters of map change: LOMAs and LOMR-Fs (layer 34) and LOMR "
                  "areas (layer 1), Texas communities",
        "source_url": SERVICE, "loma_layer": LOMA_LAYER, "lomr_layer": LOMR_LAYER,
        "where": {"lomas": LOMA_WHERE, "lomrs": LOMR_WHERE},
        "read_at": read_at, "retrieved": read_at[:10],
        "lomas": len(rows), "lomas_read": len(lf), "lomrs": len(areas),
        "loma_by_category": by(1), "loma_by_outcome": by(3, codes["outcomes"]), "loma_by_reval": by(5, codes["reval"]),
        "lomr_by_status": dict(collections.Counter(a["p"][3] for a in areas).most_common()),
        "set_aside_outside_texas": outside, "dated_after_the_read": after,
        "codes": codes, "soma_fact_sheet": SOMA_FACT_SHEET,
        "not_kept": "PROJECTNAME (it names the property and can carry an owner's name or a street address) and the link "
                    "to the letter's PDF; the status and determination type, checked uniform",
        "note": ("A letter is FEMA's determination for the structure or lot it names, on the map then effective, not for "
                 "any other property; a revised map supersedes it unless FEMA revalidated it. reval is FEMA's "
                 "REVAL_STAT as written."),
    }
    doc = {"meta": meta, "loma_columns": LOMA_COLUMNS, "lomas": sorted(rows, key=lambda r: (r[7], r[8])),
           "lomr_columns": LOMR_COLUMNS, "lomrs": sorted(areas, key=lambda a: a["p"][0])}
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("FEMA NFHL letters of map change, Texas →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['lomas']:,} letters ({m['loma_by_category']}), {len(m['set_aside_outside_texas'])} set aside outside "
          f"Texas, {len(m['dated_after_the_read'])} dated after the read; {m['lomrs']:,} LOMR areas ({m['lomr_by_status']})")

#!/usr/bin/env python3
"""FEMA's Limit of Moderate Wave Action on Texas flood maps → data/water/wave_action.json.gz, each line with the side
that faces the waves, read from FEMA's own zones beside it.

WHAT IT IS. On a coastal flood map FEMA draws the Limit of Moderate Wave Action (LiMWA, the National Flood Hazard
Layer's layer 19) as the inland limit of the area where the 1%-annual-chance flood brings breaking waves of 1.5 ft or
more. The AE ground between it and the VE zone is what FEMA calls a Coastal A Zone. There FEMA recommends the open
foundations of a V zone, and a community's flood ordinance or adopted building code may require them. Landward of the
line the waves are smaller. On 2026-11-07 Texas maps carry 384 such lines on 11 maps. Five maps with VE zones draw
none: Calhoun, Cameron, Jackson, Kleberg and Victoria counties' (48057C, 48061C, 48239C, 48273C, 48469C).

WHICH SIDE FACES THE WAVES. FEMA does not digitize the line in one direction: on the same map the waves lie to its
left on some lines and to its right on others (169 and 123 of the lines given a side on 2026-11-07). So the builder
reads the side from FEMA's own flood zones on either side of the line, probing 15 m and 40 m out from the middle of
every segment:
- VE ADJACENCY. Where one side lies in a VE zone and the other does not, the VE side is seaward: FEMA draws the line
  landward of the VE zone, by definition.
- AN ELEVATION STEP. Where both sides lie in AE zones that carry one elevation for the zone (STATIC_BFE), on the same
  datum and unit, and the two differ, the higher side is seaward: a coastal elevation carries the wave on top of the
  surge, and the waves shrink landward.
Each line's evidence is summed by the length of the segments that show it, in whole metres, and stored with the line.
A line is given a side when its VE adjacency points one way for at least 90% of that length, and its elevation steps
do not point the other way. With no VE adjacency, it is given a side when its elevation steps point one way for at
least 90% of over 100 m of length. Every other line keeps no side (92 of the 384, 154 of their 1,920 km, on
2026-11-07). The two tests both speak on 74 lines and agree on 73. One line's side holds along all of it: a line that
parts wave ground from calmer ground keeps the waves on one side whichever way it bends.

WHAT IT IS NOT. A side read this way is FEMA's zones' account, not a survey. The FIRM panel itself shows the line,
and only a survey places a building against it. Nothing here is a flood zone determination.

Source: https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer, layers 19 (Limit of Moderate Wave Action)
and 28 (Flood Hazard Zones, read for the sides only and not stored). U.S. government work, public domain.

Usage:
  python3 platform/bulk/build_wave_action.py
"""
from __future__ import annotations

import gzip
import json
import math
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(1, os.path.join(ROOT, "platform", "etl"))
from arcgis_pull import query                                      # noqa: E402  (netrule: a 403 or 407 is never retried)
from build_flood_map_changes import InTexas                        # noqa: E402  (county polygons, 1 km of shore)
from positions import keep                                         # noqa: E402
import pointgrid                                                   # noqa: E402  (platform/etl: GRS80's local frame)

OUT = os.path.join(ROOT, "data", "water", "wave_action.json.gz")
NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer"
LIMWA_LAYER = NFHL + "/19"
ZONE_LAYER = NFHL + "/28"
WHERE = "DFIRM_ID LIKE '48%'"
LIMWA_FIELDS = "OBJECTID,DFIRM_ID,LIMWA_ID,SHOWN_FIRM"
ZONE_FIELDS = "OBJECTID,DFIRM_ID,FLD_ZONE,STATIC_BFE,V_DATUM,LEN_UNIT"
COLUMNS = ["id", "dfirm", "seaward", "ve_left_m", "ve_right_m", "step_left_m", "step_right_m"]
PROBES_M = (15.0, 40.0)                    # metres out from a segment's middle, on each side
SHARE = 0.9                                # the share of a line's evidence that must point one way
STEP_MIN_M = 100.0                         # an elevation step must show along more than this much of a line


def fetch(layer: str, where: str, fields: str, page: int = 500) -> list[dict]:
    n = int(query(layer, {"where": where, "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(layer, {"where": where, "outFields": fields, "returnGeometry": "true", "outSR": "4326",
                          "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": page, "f": "json"})
        got = d.get("features") or []
        if not got:
            raise RuntimeError(f"{layer}: stopped at {len(out):,} of the {n:,} it counts; nothing is written")
        out.extend(got)
    if len(out) != n:
        raise RuntimeError(f"{layer}: {len(out):,} read against the {n:,} it counts; nothing is written")
    return out


def lines(f: dict, what: str) -> list:
    ls = [[[keep(x), keep(y)] for x, y in path] for path in (f.get("geometry") or {}).get("paths") or []]
    ls = [p for p in ls if len(p) > 1]
    if not ls:
        raise RuntimeError(f"{what}: no line; nothing is written")
    return ls


def segments(paths: list) -> list[tuple]:
    """Each segment's middle, its unit left normal in degrees per metre, and its length in metres."""
    out = []
    for path in paths:
        for a, b in zip(path, path[1:]):
            mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
            kx, ky = pointgrid.local_m_per_deg(my)
            dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
            ln = math.hypot(dx, dy)
            if ln > 0:
                out.append((mx, my, -dy / ln / kx, dx / ln / ky, ln))
    return out


def verdict(left: float, right: float, floor: float = 0.0) -> str | None:
    """'L' or 'R' when SHARE of the evidence points one way, 'mixed' when it does not, None with too little."""
    total = left + right
    if total <= floor:
        return None
    if max(left, right) / total < SHARE:
        return "mixed"
    return "L" if left > right else "R"


def decide(ve_left: float, ve_right: float, step_left: float, step_right: float) -> str | None:
    """The seaward side of a line from its evidence, or None: VE adjacency first, an elevation step where there is none,
    and no side where the two point opposite ways or either is mixed."""
    v = verdict(ve_left, ve_right)
    s = verdict(step_left, step_right, STEP_MIN_M)
    if v in ("L", "R"):
        return None if s in ("L", "R") and s != v else v
    if v is None and s in ("L", "R"):
        return s
    return None


class Zones:
    """FEMA's zones on the maps that carry a LiMWA: each probe point's zone, VE or AE, and its elevation for the zone."""

    def __init__(self, feats: list[dict]):
        import shapely                                                  # build time only; the reader does not need it
        from shapely import STRtree
        self._shapely = shapely
        polys, attrs = [], []
        for f in feats:
            rings = (f.get("geometry") or {}).get("rings") or []
            outers, holes = [], []
            for r in rings:
                twice = sum((x2 - x1) * (y2 + y1) for (x1, y1), (x2, y2) in zip(r, r[1:]))
                (outers if twice > 0 else holes).append(r)               # ArcGIS: outer rings clockwise
            for o in outers:
                po = shapely.Polygon(o)
                p = shapely.Polygon(o, [h for h in holes if po.contains(shapely.Point(h[0]))])
                polys.append(p if p.is_valid else shapely.make_valid(p))
                attrs.append(f.get("attributes") or {})
        self.attrs = attrs
        self.tree = STRtree(polys)

    def at(self, xs, ys) -> list:
        """(2 for VE else 1, elevation for the zone or None, datum, unit) at each point, the VE zone where two overlap."""
        out: list = [None] * len(xs)
        hits = self.tree.query(self._shapely.points(xs, ys), predicate="within")
        for pi, zi in zip(*hits):
            a = self.attrs[zi]
            bfe = a.get("STATIC_BFE")
            v = (2 if a.get("FLD_ZONE") == "VE" else 1, float(bfe) if isinstance(bfe, (int, float)) and bfe > 0 else None,
                 a.get("V_DATUM"), a.get("LEN_UNIT"))
            if out[pi] is None or v[:1] > out[pi][:1]:
                out[pi] = v
        return out


def evidence(segs: list[tuple], zones: Zones) -> tuple[float, float, float, float]:
    """Metres of the line whose probes show VE on the left or the right only, and an elevation step up to the left or
    the right (each segment counted once per test, at the nearest probe that shows it)."""
    ve = [0] * len(segs)
    step = [0] * len(segs)
    for d in PROBES_M:
        zl = zones.at([s[0] + s[2] * d for s in segs], [s[1] + s[3] * d for s in segs])
        zr = zones.at([s[0] - s[2] * d for s in segs], [s[1] - s[3] * d for s in segs])
        for k, (lz, rz) in enumerate(zip(zl, zr)):
            lv, rv = lz is not None and lz[0] == 2, rz is not None and rz[0] == 2
            if ve[k] == 0 and lv != rv:
                ve[k] = 1 if lv else -1
            if (step[k] == 0 and lz is not None and rz is not None and lz[0] == rz[0] == 1 and lz[1] is not None
                    and rz[1] is not None and lz[2:] == rz[2:] and lz[1] != rz[1]):
                step[k] = 1 if lz[1] > rz[1] else -1
    m = [s[4] for s in segs]
    return (sum(x for x, v in zip(m, ve) if v == 1), sum(x for x, v in zip(m, ve) if v == -1),
            sum(x for x, v in zip(m, step) if v == 1), sum(x for x, v in zip(m, step) if v == -1))


def placed(paths: list, in_tx) -> bool:
    return any(in_tx(y, x) for path in paths for x, y in path)


def build(out_path: str = OUT) -> dict:
    read = datetime.now(timezone.utc)
    feats = fetch(LIMWA_LAYER, WHERE, LIMWA_FIELDS)
    maps = sorted({str((f.get("attributes") or {}).get("DFIRM_ID")) for f in feats})
    in_tx = InTexas()
    zone_where = f"DFIRM_ID IN ({', '.join(repr(m) for m in maps)}) AND (FLD_ZONE = 'VE' OR STATIC_BFE > 0)"
    zones = Zones(fetch(ZONE_LAYER, zone_where, ZONE_FIELDS, page=200))
    rows, outside = [], []
    for f in feats:
        a = f.get("attributes") or {}
        lid, dfirm = str(a.get("LIMWA_ID") or a.get("OBJECTID")), str(a.get("DFIRM_ID"))
        paths = lines(f, f"LiMWA {lid}")
        if not placed(paths, in_tx):
            outside.append({"id": lid, "dfirm": dfirm})
            continue
        vl, vr, sl, sr = (round(x) for x in evidence(segments(paths), zones))     # decided on the metres it stores
        rows.append({"p": [lid, dfirm, decide(vl, vr, sl, sr), vl, vr, sl, sr], "paths": paths})
    rows.sort(key=lambda r: (r["p"][1], r["p"][0]))
    ve_maps = query(ZONE_LAYER, {"where": WHERE + " AND FLD_ZONE = 'VE'", "returnGeometry": "false", "f": "json",
                                 "outStatistics": json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID",
                                                               "outStatisticFieldName": "n"}]),
                                 "groupByFieldsForStatistics": "DFIRM_ID"})
    with_ve = sorted(str(g["attributes"]["DFIRM_ID"]) for g in ve_maps.get("features") or [])
    km = {s: round(sum(sum(x[4] for x in segments(r["paths"])) for r in rows if r["p"][2] == s) / 1000.0, 1) for s in ("L", "R", None)}
    meta = {
        "source": "FEMA National Flood Hazard Layer, layer 19 (Limit of Moderate Wave Action); layer 28 (Flood Hazard Zones) "
                  "read for the sides only",
        "service": NFHL, "retrieved": read.date().isoformat(), "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "lines_read": len(feats), "lines": len(rows), "vertices": sum(len(p) for r in rows for p in r["paths"]),
        "maps": maps, "maps_with_ve_and_no_limwa": [m for m in with_ve if m not in maps],
        "seaward_left": sum(1 for r in rows if r["p"][2] == "L"), "seaward_right": sum(1 for r in rows if r["p"][2] == "R"),
        "no_side": [r["p"][0] for r in rows if r["p"][2] is None],
        "km_seaward_left": km["L"], "km_seaward_right": km["R"], "km_no_side": km[None],
        "set_aside_outside_texas": outside,
        "method": "the seaward side is read from FEMA's zones 15 m and 40 m either side of each segment: a VE zone on one "
                  "side only, else a higher elevation for the zone on one side (same datum and unit); 90% of a line's "
                  "evidence by length must point one way, over 100 m for an elevation step; else no side",
        "note": "the Limit of Moderate Wave Action is the inland limit of breaking waves of 1.5 ft or more in the "
                "1%-annual-chance flood; the AE ground between it and the VE zone is a Coastal A Zone; a side read from "
                "the zones is not a survey and not a flood zone determination",
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with gzip.open(out_path + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump({"meta": meta, "columns": COLUMNS, "lines": rows}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main() -> int:
    m = build()
    print(f"FEMA Limit of Moderate Wave Action, Texas: {m['lines']} lines on {len(m['maps'])} maps "
          f"({m['seaward_left'] + m['seaward_right']} with a seaward side, {len(m['no_side'])} without; "
          f"{len(m['set_aside_outside_texas'])} outside Texas) → {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

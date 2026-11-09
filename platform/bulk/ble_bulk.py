#!/usr/bin/env python3
"""
ble_bulk — FEMA's Base Level Engineering floodplains, an ESTIMATE, on ground
where FEMA's digital flood map has no zone at all.
    python3 platform/bulk/ble_bulk.py --county Gillespie
    python3 platform/bulk/ble_bulk.py --county Gillespie --dry-run
Stamps, per parcel outside FEMA's mapped area (terrain_bulk.MappedArea, the
zone polygons the flood pass caches) whose centroid lies in a Base Level
Engineering study area FEMA marks as having its data available:
    parcel.ble_checked          True — the pass ran here; absent fractions mean 0
    parcel.ble_1pct_fraction    share of the parcel in the estimated 1% annual
                                chance floodplain (BLE's zone A)
    parcel.ble_02pct_fraction   share in the estimated 0.2% annual chance
                                floodplain, outside the 1% (BLE's zone X)
    parcel.ble_study            the study area(s) holding the centroid, as
                                "HUC8 12090206 Pedernales" or "county 48299 Llano"

WHAT IT IS. Base Level Engineering is FEMA's hydrology and hydraulics modelled
and mapped for whole HUC8 basins, or a county, at once. TWDB, which delivers it
for Texas with FEMA, says it "aims to provide technically credible flood hazard
data" and "is meant to complement the current effective Flood Insurance Rate
Map (FIRM) data, but not replace it. For areas where no flood hazard data
exists, the BLE dataset may be the only source of flood risk data." And: "BLE
is considered an approximate study and users should always default to the
detailed studies on the FIRM if they are available. This BLE data can be used
as best available information for areas with no flood mapping information and
areas identified on regulatory FIRM as Zone A" (twdb.texas.gov/flood/science/
ble.asp, read 2026-11-08). This pass reads it only in the first case, ground
FEMA's digital map has no zone on. Inside the map the FIRM governs and nothing
is stamped here.

WHAT IT IS NOT. Not a FIRM and not regulatory: no lender's flood insurance
requirement, no floodway and no permit follow from it. A share of 0 is not a
dry tract: the estimate maps the floodplains of the streams its models carry,
and a draw, a pond or local runoff they do not carry reads as outside it.
The parcel is placed by its centroid: a tract whose centroid lies outside
FEMA's map but whose outline reaches into it is measured on its whole
outline, the mapped part included (the FIRM stamps nothing on such a tract;
the portal's tract geometry reads the estimate on the unmapped ground only).

THE SOURCE. FEMA Region 6's Estimated Base Flood Elevation viewer
(webapps.usgs.gov/infrm/estbfe), whose map service is SERVICE below: layer 0,
each study area with its status ("Data Available" or "In Progress"), and
layer 8, the 1 and 0.2 percent estimated flood extents (FLD_ZONE A or AE for
the 1%, X for the 0.2%). Only studies with their data available are read.
Both are pulled once per county box and cached in cad_local, the extents at
the SFHA pull's generalisation, paged by OBJECTID, a partial pull refused,
and only where some parcel lies outside FEMA's map: a county held wholly
inside it reads nothing.

Same sampling as the flood pass: a tract of 100 acres or more is measured on
its outline by area, a smaller one by its interior points (FloodIndex's own).
The measuring differs in one way. A 1% extent here is a whole basin's stream
network in one polygon, and FloodIndex unions every extent a tract touches,
whole, for each tract: Blanco's 108 tracts ran for over ten minutes that way.
Extents clips each extent to the tract's box before the union. The 0.2% share
is the share in the 1% and 0.2% extents together less the 1% share, so it is
outside the 1% whichever way a study draws its zone X.
"""
from __future__ import annotations
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shapely                                                     # noqa: E402
from shapely.geometry import LinearRing, Polygon                  # noqa: E402
from shapely.strtree import STRtree                               # noqa: E402
import cadio                                                       # noqa: E402
from arcgis_pull import query as arcgis_query                     # noqa: E402  (the network rule)
from netrule import Refused                                       # noqa: E402
from terrain_bulk import FloodIndex, MappedArea, pull_mapped_area, county_bbox, _valid   # noqa: E402

SERVICE = "https://txgeo.usgs.gov/arcgis/rest/services/FEMA_EBFE/EBFE/MapServer"
STATUS = SERVICE + "/0"
EXTENT = SERVICE + "/8"
AVAILABLE = "Data Available"
ONE = "FLD_ZONE IN ('A','AE')"
POINT2 = "FLD_ZONE='X'"
FIELDS = ("parcel.ble_checked", "parcel.ble_1pct_fraction", "parcel.ble_02pct_fraction", "parcel.ble_study")
# The service's maxRecordCount is 2,000, but a 1% extent is a whole stream
# network at 5 m: a page of 1,000 took 20 to 40 s and one in Real's box never
# answered, while a page of 250 answers in about 2 s (2026-11-08). One feature
# can still run to 419,169 vertices (Blanco's box), and a page of 250 holding
# such features in Gillespie's box timed out four times running. So a page that
# does not answer within TIMEOUT is asked once, not again as it was (the server
# may still be drawing it), and then at a fifth of the size, down to a single
# feature, which is asked once more with TIMEOUT_ONE; the size grows back after
# each page that answers. A feature the service does not draw even alone is
# read on a grid instead: Llano's 1% extent (12090204, OBJECTID 47046474) is one
# polygon with 28,860 km of outline, which the service never answered for at
# 5, 10 or 20 m of generalisation, but which it gave on a 10 m grid in 32 s
# (ArcGIS's quantizationParameters snap each vertex to a grid instead of
# simplifying the line, 2026-11-08). The grid is the generalisation's own size,
# and each ring is then simplified here at that size, as the service simplifies
# every other feature: a vertex moves at most about 8.5 m, and the 6.7 million
# vertices Llano's extent has on a 5 m grid come down to what a cache can hold.
#
# Found that way, such a feature costs the service dearly: each page that held
# it was drawn on after it was given up, and in Gillespie's and Real's pulls the
# service, still drawing them, did not answer even for the two small extents
# just ahead of it, which went to the grid too. Its outline gives it away
# first. The service keeps SHAPE_Length in Web Mercator metres (layer 8's
# spatial reference, 102100), about 1.16 times the ground in Texas: Llano's
# reads 33,532 km, and the next longest in Gillespie's box, Buchanan-LBJ's
# (16,625 km, 14,300 on the ground), the service drew in a page. A feature past
# HEAVY_M is read on the grid at once, and the pages leave it out. Upper Frio's
# 1% extent (12110106, OBJECTID 48013966, 36,761 km) passes it too, though the
# service drew it in Real's first pull: length does not tell the two apart, and
# on the grid it moved 111 of Real's 255 shares, by 0.003 at most. Asked first,
# Gillespie's pass ran in 12 minutes where it had taken 27, and Real's in 19
# where it had taken 32.
PAGE = 250
PAGE_MIN = 1
TIMEOUT = 60
TIMEOUT_ONE = 300
HEAVY_M = 20_000_000
CHUNK = 20000


def pull(url: str, bbox: tuple, where: str, fields: str, offset_deg: str = "0.00005", page: int = PAGE,
         shrink: bool = True, heavy_m: float | None = None) -> list:
    """Every feature of the layer matching `where` in the box, as (attributes,
    rings): paged by OBJECTID, read under the network rule (arcgis_pull.query:
    a 403 or 407 stops the pass at once, never retried; a timeout or a server
    error is tried three more times). A page that does not answer is asked
    once at each size, at a fifth of the last, down to one feature, which
    has TIMEOUT_ONE; a feature that does not answer even alone is read on a
    grid the generalisation's size (grid()), its attributes marked "_grid".
    One that does not answer even so stops the pull, refused rather than
    kept in part. With shrink False (a tract page, which should not wait out
    a slow service) the first page that does not answer, after the rule's
    retries, stops it. With heavy_m, the features whose SHAPE_Length passes
    it are read on the grid first and the pages leave them out by OBJECTID;
    if the service does not answer which they are, the pages read them as
    any other."""
    xmin, ymin, xmax, ymax = bbox
    out, offset, seen, size, ids = [], 0, set(), page, None
    if heavy_m:
        try:
            heavy = sorted(arcgis_query(url, {
                "geometry": f"{xmin},{ymin},{xmax},{ymax}", "geometryType": "esriGeometryEnvelope",
                "inSR": "4326", "spatialRel": "esriSpatialRelIntersects",
                "where": f"({where}) AND SHAPE_Length > {heavy_m:.0f}", "returnIdsOnly": "true", "f": "json"},
                timeout=TIMEOUT, tries=1).get("objectIds") or [])
        except Refused as e:
            raise SystemExit(f"FAILED: FEMA's BLE service refused the long-outline query: {e}")
        except RuntimeError:
            heavy = []
        for oid in heavy:
            try:
                got = grid(url, bbox, oid, fields, float(offset_deg), tries=None if shrink else 1)
            except Refused as e:
                raise SystemExit(f"FAILED: FEMA's BLE service refused OBJECTID {oid} on a grid: {e}")
            except RuntimeError as e:
                raise SystemExit(f"FEMA's BLE service unreachable for OBJECTID {oid} on a grid ({e}) — aborting "
                                 "rather than writing a partial estimate")
            for a, rings in got:
                if a.get("OBJECTID") not in seen:
                    seen.add(a.get("OBJECTID"))
                    out.append((a, rings))
        if heavy:
            where = f"({where}) AND OBJECTID NOT IN ({','.join(str(o) for o in heavy)})"
    while True:
        step = shrink and size > PAGE_MIN          # a page that can still be asked for in smaller pieces
        try:
            d = arcgis_query(url, {
                "geometry": f"{xmin},{ymin},{xmax},{ymax}", "geometryType": "esriGeometryEnvelope",
                "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "where": where,
                "outFields": fields, "orderByFields": "OBJECTID", "returnGeometry": "true", "outSR": "4326",
                "maxAllowableOffset": offset_deg, "geometryPrecision": "6", "f": "json",
                "resultOffset": offset, "resultRecordCount": size},
                timeout=TIMEOUT if (step or not shrink) else TIMEOUT_ONE, tries=1 if (step or shrink) else None)
        except Refused as e:
            raise SystemExit(f"FAILED: FEMA's BLE service refused at offset {offset}: {e}")
        except RuntimeError as e:
            if step:
                size = max(PAGE_MIN, size // 5)
                continue
            if not shrink:
                raise SystemExit(f"FEMA's BLE service unreachable at offset {offset} ({where[:60]}; {e}) — aborting "
                                 "rather than writing a partial estimate")
            try:
                if ids is None:
                    ids = sorted(arcgis_query(url, {
                        "geometry": f"{xmin},{ymin},{xmax},{ymax}", "geometryType": "esriGeometryEnvelope",
                        "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "where": where,
                        "returnIdsOnly": "true", "f": "json"}, timeout=TIMEOUT_ONE).get("objectIds") or [])
                if offset >= len(ids):
                    raise RuntimeError(f"offset {offset} is past the {len(ids)} features the service counts ({e})")
                got = grid(url, bbox, ids[offset], fields, float(offset_deg))
            except Refused as e2:
                raise SystemExit(f"FAILED: FEMA's BLE service refused at offset {offset}: {e2}")
            except RuntimeError as e2:
                raise SystemExit(f"FEMA's BLE service unreachable at offset {offset} ({where[:60]}; {e2}) — aborting "
                                 "rather than writing a partial estimate")
            for a, rings in got:
                if a.get("OBJECTID") not in seen:
                    seen.add(a.get("OBJECTID"))
                    out.append((a, rings))
            offset += 1
            continue
        feats = d.get("features")
        if feats is None:
            raise SystemExit(f"FEMA's BLE service unreachable at offset {offset} ({where[:60]}) — aborting "
                             "rather than writing a partial estimate")
        for f in feats:
            a = f.get("attributes") or {}
            rings = (f.get("geometry") or {}).get("rings")
            if rings and a.get("OBJECTID") not in seen:
                seen.add(a.get("OBJECTID"))
                out.append((a, rings))
        if not feats or (len(feats) < size and not d.get("exceededTransferLimit")):
            return out
        offset += len(feats)
        size = min(page, size * 2)
        time.sleep(0.2)


def grid(url: str, bbox: tuple, oid: int, fields: str, tol: float, tries: int | None = None) -> list:
    """One feature by its OBJECTID, its vertices snapped to a grid of `tol`
    degrees (quantizationParameters, view mode) rather than its line
    simplified, decoded to lon/lat and each ring then simplified here at
    `tol`: [(attributes marked "_grid", rings)]. The grid's origin is the
    box's upper left; the feature is not clipped to it. tries as
    arcgis_pull.query takes it (None: the network rule's own)."""
    import numpy as np
    xmin, ymin, xmax, ymax = bbox
    qp = {"mode": "view", "originPosition": "upperLeft", "tolerance": tol,
          "extent": {"xmin": xmin, "ymin": ymin, "xmax": xmax, "ymax": ymax, "spatialReference": {"wkid": 4326}}}
    d = arcgis_query(url, {"objectIds": str(oid), "outFields": fields, "returnGeometry": "true", "outSR": "4326",
                           "quantizationParameters": json.dumps(qp), "f": "json"}, timeout=TIMEOUT_ONE, tries=tries)
    if d.get("features") is None:
        raise RuntimeError(f"no features in the answer for OBJECTID {oid}")
    tr = d.get("transform") or {}
    sx, sy = tr.get("scale") or (tol, tol)
    tx, ty = tr.get("translate") or (xmin, ymax)
    out = []
    for f in d["features"]:
        rings = []
        for r in (f.get("geometry") or {}).get("rings") or []:
            if len(r) < 4:
                continue
            steps = np.cumsum(np.asarray(r, dtype=np.float64), axis=0)       # the first vertex absolute, then steps
            xy = np.column_stack((tx + steps[:, 0] * sx, ty - steps[:, 1] * sy))
            ring = LinearRing(xy).simplify(tol, preserve_topology=False)
            pts = [[round(float(a), 7), round(float(b), 7)] for a, b in ring.coords] if not ring.is_empty else []
            if len(pts) >= 4:
                rings.append(pts)
        if rings:
            out.append((dict(f.get("attributes") or {}, _grid=tol), rings))
    return out


def pull_county(bbox: tuple, shrink: bool = True) -> dict:
    """The box's available studies and their 1% and 0.2% extents, ready to cache."""
    studies = pull(STATUS, bbox, f"StatusText='{AVAILABLE}'", "OBJECTID,StudyAreaID,NAME,HUC,FIPS", "0.0005", shrink=shrink)
    ids = sorted({a.get("StudyAreaID") for a, _ in studies if a.get("StudyAreaID")})
    one, point2, gridded = [], [], []
    if ids:
        inlist = ",".join("'" + i.replace("'", "''") + "'" for i in ids)
        f1 = pull(EXTENT, bbox, f"{ONE} AND StudyAreaID IN ({inlist})", "OBJECTID", shrink=shrink, heavy_m=HEAVY_M)
        # the 0.2% extents are small pieces: the service's own page of 2,000
        f2 = pull(EXTENT, bbox, f"{POINT2} AND StudyAreaID IN ({inlist})", "OBJECTID", page=2000, shrink=shrink,
                  heavy_m=HEAVY_M)
        one, point2 = [rr for _, rr in f1], [rr for _, rr in f2]
        gridded = sorted(a.get("OBJECTID") for a, _ in f1 + f2 if a.get("_grid"))
    return {"read": time.strftime("%Y-%m-%d"), "studies": [[study_label(a), rr] for a, rr in studies],
            "one": one, "point2": point2, "gridded": gridded}


def study_label(a: dict) -> str:
    """'HUC8 12090206 Pedernales' for a basin's study, 'county 48299 Llano' for a county's, else its id."""
    name = " ".join(str(a.get("NAME") or "").split())
    if a.get("HUC"):
        return f"HUC8 {a['HUC']} {name}".strip()
    if a.get("FIPS"):
        return f"county {a['FIPS']} {name}".strip()
    return str(a.get("StudyAreaID") or name)


def _polygon(rings):
    """One ring list as a valid polygon, or None."""
    try:
        g = Polygon(rings[0], [r for r in rings[1:] if len(r) >= 4])
    except Exception:
        return None
    if not g.is_valid:
        g = _valid(g)
    return g if g is not None and not g.is_empty else None


class Extents:
    """The estimated extents in an STRtree. A tract measured by area has its
    outline intersected with the extents it touches, each clipped to the
    tract's box first; a tract measured by points counts its sample points
    inside any extent."""

    def __init__(self, polys: list):
        self.geoms = [g for g in (_polygon(rr) for rr in polys if rr and len(rr[0]) >= 4) if g is not None]
        self.tree = STRtree(self.geoms) if self.geoms else None

    def fraction(self, rings, lon, lat, acres, parts=None):
        if rings and (acres or 0) >= FloodIndex.AREA_MIN_ACRES:
            pieces = [g for g in (_polygon(rg) for rg in [rings] + [x for x in (parts or []) if x]) if g is not None]
            p = shapely.union_all(pieces) if pieces else None
            if p is not None and not p.is_empty and p.area > 0:
                if self.tree is None:
                    return 0.0
                near = [shapely.clip_by_rect(self.geoms[int(i)], *p.bounds) for i in self.tree.query(p)]
                near = [g for g in near if not g.is_empty]
                if not near:
                    return 0.0
                try:
                    inter = shapely.union_all(near).intersection(p).area
                except Exception:
                    inter = shapely.union_all([g.buffer(0) for g in near]).intersection(p.buffer(0)).area
                return round(min(1.0, inter / p.area), 3)
        pts = FloodIndex.sample_points(rings, lon, lat, acres)
        if not pts:
            return None
        if self.tree is None:
            return 0.0
        hit = self.tree.query(shapely.points(pts), predicate="within")
        return round(len(set(hit[0].tolist())) / len(pts), 3)


def run(path: str, cad_dir: str, dry: bool = False) -> dict:
    county = os.path.basename(path)[:-5]
    data, st = cadio.read_lite(path, ("location.lon", "location.lat", "rings", "parcel.part_rings", "parcel.gross_acres") + FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    bb = county_bbox(data)
    # FEMA's mapped area, from the flood pass's own cache when it has run here.
    mcache = os.path.join(cad_dir, f".mapped_{county}.json")
    if os.path.exists(mcache):
        with open(mcache) as fh:
            zones = json.load(fh)
    else:
        zones = pull_mapped_area(bb)
        with open(mcache, "w") as fh:
            json.dump(zones, fh)
    xs = [r["location.lon"] for r in recs]
    ys = [r["location.lat"] for r in recs]
    mapped = MappedArea(zones).inside_many(xs, ys)
    bcache = os.path.join(cad_dir, f".ble_{county}.json")
    if bool(mapped.all()):
        # Every parcel lies inside FEMA's map, where the FIRM governs: nothing is
        # read, and in most of the 143 counties with a digital map that is all.
        ble = {"read": time.strftime("%Y-%m-%d"), "studies": [], "one": [], "point2": []}
    elif os.path.exists(bcache):
        with open(bcache) as fh:
            ble = json.load(fh)
    else:
        ble = pull_county(bb)
        ble["box"] = [round(v, 6) for v in bb]       # what the cache covers: the portal reads it only inside this box
        with open(bcache, "w") as fh:
            json.dump(ble, fh)
    for r in recs:
        for k in FIELDS:
            r.pop(k, None)
    held = [[] for _ in recs]
    for label, rings in ble["studies"]:
        inside = FloodIndex([rings]).inside_many(xs, ys)
        for i, (m, s) in enumerate(zip(mapped, inside)):
            if s and not m:
                held[i].append(label)
    cand = [(r, h) for r, h in zip(recs, held) if h]
    one = Extents(ble["one"])
    both = Extents(ble["one"] + ble["point2"])
    counts = {"checked": 0, "one": 0, "point2": 0}
    for s in range(0, len(cand), CHUNK):
        part = cand[s:s + CHUNK]
        items = [(r.get("rings"), r["location.lon"], r["location.lat"], r.get("parcel.gross_acres"), r.get("parcel.part_rings"))
                 for r, _ in part]
        f1 = [one.fraction(*it) for it in items]
        fb = [both.fraction(*it) for it in items]
        for (r, h), a, b in zip(part, f1, fb):
            if a is None or b is None:
                continue                    # no outline and no sample points: nothing measured, nothing stamped
            r["parcel.ble_checked"] = True
            r["parcel.ble_study"] = "; ".join(sorted(set(h)))
            counts["checked"] += 1
            if a > 0:
                r["parcel.ble_1pct_fraction"] = a
                counts["one"] += 1
            if b - a >= 0.001:
                r["parcel.ble_02pct_fraction"] = round(b - a, 3)
                counts["point2"] += 1
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": len(recs), "unmapped": int(len(recs) - int(mapped.sum())), "in_study": len(cand),
            "studies": len(ble["studies"]), "polygons": {"one": len(ble["one"]), "point2": len(ble["point2"])}, "stamped": counts,
            "gridded": len(ble.get("gridded") or [])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    t0 = time.time()
    try:
        r = run(os.path.join(a.cad_dir, f"{a.county}.json"), a.cad_dir, a.dry_run)
    except SystemExit as e:
        print(f"{a.county}: {e}"); return
    print(f"{a.county:16s} {r['parcels']:9,d} parcels  outside FEMA's map {r['unmapped']:7,d}  in a BLE study {r['in_study']:7,d}  "
          f"studies {r['studies']}  polygons {r['polygons']}  stamped {r['stamped']}  read on a grid {r['gridded']}  "
          f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})",
          flush=True)


if __name__ == "__main__":
    main()

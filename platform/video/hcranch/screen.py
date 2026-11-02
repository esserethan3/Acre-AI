#!/usr/bin/env python3
"""Screen every Hill Country tract of 2,000 acres or more for the ranch film, on facts only.

    python3 platform/video/hcranch/screen.py [--only County:APN] [--workers 4]

Region: the portal's own "hill country" (criteria.py): Bandera, Blanco, Burnet, Comal, Edwards, Gillespie, Hays, Kendall,
Kerr, Kimble, Llano, Mason, Medina, Real, Travis, Uvalde. Tracts: data/inventory/statewide_large_tracts.csv.gz at 2,000
acquisition acres or more (the roll's legal acreage, or the drawn outline where the roll has none).

Per tract, measured on its own outline (TxGIO StratMap, every polygon carrying the account's number):
  wells    TWDB Submitted Drillers' Reports within 2 and 5 miles of the boundary: the yield the driller reported, its form
           (exact, at least, range, approximate) and its test (pump, jetted, bailer, estimated), the level while drilling,
           the depth; the use and completion date from the TWDB WellReports service. Owner fields are never asked for.
  creeks   USGS NHD large-scale flowlines clipped to the outline: length by GNIS name and by kind.
  terrain  USGS 3DEP at 10 m: relief inside the outline, ground under 15% grade, the 1% floodplain (FEMA NFHL) taken out.
  public   PAD-US 4.1: fee-owned public land and conservation easements overlapping the outline.
  power    HIFLD transmission lines (crossing, nearest, voltage), HIFLD substations (nearest), the retail electric territory.
  roads    TxDOT Roadway Inventory 2023 (state system and county roads): frontage along the boundary, the nearest roads.
Each tract's answer is cached in $ACRE_HC_BUILD/cache/<County>__<apn>.json (default cad_local/hcranch, gitignored);
screen.json beside it holds every row.
"""
from __future__ import annotations
import argparse, csv, gzip, io, json, math, os, ssl, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy.spatial import cKDTree
import shapely
from shapely.geometry import Polygon, MultiPolygon, LineString, Point, box
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BUILD = os.environ.get("ACRE_HC_BUILD") or os.path.join(REPO, "cad_local", "hcranch")   # build output, gitignored
sys.path[:0] = [os.path.join(REPO, "platform", "portal")]
import outline                                                     # noqa: E402

HC = ["Bandera", "Blanco", "Burnet", "Comal", "Edwards", "Gillespie", "Hays", "Kendall", "Kerr", "Kimble", "Llano", "Mason",
      "Medina", "Real", "Travis", "Uvalde"]
MIN_ACRES = 2000.0
MILE = 1609.344
SQM_AC = 4046.8564224
FT = 3.28084
CACHE = os.path.join(BUILD, "cache")
CA = "/root/.ccr/ca-bundle.crt"
CTX = ssl.create_default_context(cafile=CA)
TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:26914", always_xy=True)
TO_LL = Transformer.from_crs("EPSG:26914", "EPSG:4326", always_xy=True)

WELLREPORTS = "https://services.twdb.texas.gov/arcgis/rest/services/Public/WellReports/MapServer/0/query"
NHD = "https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/6/query"
DEM = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage"
NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query"
PADUS = "https://services.arcgis.com/v01gqwM5QqNysAAi/arcgis/rest/services/Manager_Name_PADUS/FeatureServer/0/query"
LINES = "https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/US_Electric_Power_Transmission_Lines/FeatureServer/0/query"
SUBS = "https://services6.arcgis.com/OO2s4OoyCZkYJ6oE/arcgis/rest/services/Substations/FeatureServer/0/query"
ROADS = "https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/Roadway_Inventory_2023/FeatureServer/0/query"
SUPPLY = ("Domestic", "Irrigation", "Stock", "Public Supply", "Industrial", "Rig Supply", "Fracking Supply")
NHD_KIND = {46006: "perennial", 46003: "intermittent", 46007: "ephemeral", 55800: "artificial path", 46000: "stream", 33600: "canal",
            33400: "connector", 42800: "pipeline", 56600: "coastline", 46602: "pipeline"}


# ------------------------------------------------------------------ http --
def get(url: str, params: dict | None = None, *, raw=False, timeout=120, tries=5):
    q = url + ("?" + urllib.parse.urlencode(params) if params else "")
    last = None
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": "Mozilla/5.0 (acre-hc-screen)"}), timeout=timeout,
                                        context=CTX) as r:
                b = r.read()
            if raw:
                return b
            d = json.loads(b.decode("utf-8", "replace"))
            if isinstance(d, dict) and "error" in d:
                raise RuntimeError(str(d["error"])[:200])
            return d
        except Exception as e:                                       # noqa: BLE001
            last = e
            time.sleep(2.0 * 2 ** k)
    raise RuntimeError(f"{url.split('/rest/')[-1][:60]}: {last}")


def query_all(url: str, params: dict, page: int = 1000) -> list[dict]:
    out, off = [], 0
    while True:
        d = get(url, {**params, "resultOffset": off, "resultRecordCount": page})
        feats = d.get("features") or []
        out += feats
        if len(feats) < page and not d.get("exceededTransferLimit"):
            return out
        off += len(feats) or page


def env(bb, extra=None):
    return {"geometry": f"{bb[0]},{bb[1]},{bb[2]},{bb[3]}", "geometryType": "esriGeometryEnvelope", "inSR": 4326,
            "spatialRel": "esriSpatialRelIntersects", "f": "json", **(extra or {})}


# --------------------------------------------------------------- geometry --
def utm(geom):
    return shapely.transform(geom, lambda c: np.column_stack(TO_UTM.transform(c[:, 0], c[:, 1])))


def esri_polygon(rings) -> MultiPolygon | Polygon | None:
    """ESRI rings: outer rings clockwise, holes counter-clockwise; every hole goes to the outer that holds it."""
    outers, holes = [], []
    for r in rings:
        if len(r) < 4:
            continue
        a = 0.0
        for (x1, y1), (x2, y2) in zip(r, r[1:]):
            a += (x2 - x1) * (y2 + y1)
        (outers if a > 0 else holes).append(Polygon(r))             # a > 0: clockwise in x-right/y-up
    if not outers:
        outers, holes = [Polygon(r) for r in rings if len(r) >= 4], []
    polys = []
    for o in outers:
        o = shapely.make_valid(o)
        for h in holes:
            if o.contains(h.representative_point()):
                o = o.difference(h)
        polys.append(o)
    g = shapely.make_valid(unary_union(polys))
    return g if not g.is_empty else None


def acres(g) -> float:
    return 0.0 if g is None or g.is_empty else g.area / SQM_AC


def rasterize(geom_utm, x0, y1, res, w, h) -> np.ndarray:
    """1 inside the (multi)polygon, on a grid whose top-left corner is (x0, y1)."""
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    geoms = []
    for part in shapely.get_parts(geom_utm):                        # collections and multipolygons flattened to polygons
        geoms += list(shapely.get_parts(part)) if part.geom_type in ("MultiPolygon", "GeometryCollection") else [part]
    for g in geoms:
        if g.geom_type != "Polygon" or g.is_empty:
            continue
        ext = [((x - x0) / res, (y1 - y) / res) for x, y in g.exterior.coords]
        dr.polygon(ext, fill=1)
        for hole in g.interiors:
            dr.polygon([((x - x0) / res, (y1 - y) / res) for x, y in hole.coords], fill=0)
    return np.array(img, dtype=bool)


# ------------------------------------------------------------------ wells --
def sdr_yield(rec):
    """(gpm, form, type, low, high) from the report's first test that states a figure (the water desk's rule)."""
    for t in (rec or {}).get("tests") or []:
        form, typ = t.get("form") or "", t.get("type") or "Unknown"
        if form == "range" and t.get("gpm_low") is not None:
            return (t["gpm_low"] + t["gpm_high"]) / 2.0, form, typ, t["gpm_low"], t["gpm_high"]
        if t.get("gpm") is not None:
            return float(t["gpm"]), form, typ, None, None
    return None, None, None, None, None


def sdr_depth(rec):
    vals = [b.get("bottom_ft") for b in (rec or {}).get("borehole") or [] if b.get("bottom_ft") is not None]
    vals += [b.get("bottom_ft") for b in (rec or {}).get("lithology") or [] if b.get("bottom_ft") is not None]
    return max(vals) if vals else None


def sdr_level(rec):
    rows = [r for r in (rec or {}).get("levels") or [] if r.get("ft") is not None]
    if not rows:
        return None, None
    r = sorted(rows, key=lambda r: r.get("date") or "")[-1]
    return r["ft"], r.get("date")


class Wells:
    """Every SDR report with coordinates in the shards around the region, with its yield, level and depth."""
    def __init__(self, counties):
        rows, seen = [], set()
        for c in counties:
            p = os.path.join(REPO, "data", "water", "sdr_tech", c + ".json.gz")
            if not os.path.exists(p):
                continue
            d = json.load(gzip.open(p))
            pts = {tn: (lat, lon) for tn, lat, lon in d["points"]}
            for tn, rec in d["wells"].items():
                if tn not in pts or tn in seen:                      # a report filed in two county shards counts once
                    continue
                seen.add(tn)
                gpm, form, typ, lo, hi = sdr_yield(rec)
                lvl, lvl_date = sdr_level(rec)
                strata = [s.get("water") for s in rec.get("strata") or [] if s.get("water")]
                rows.append((tn, c, pts[tn][0], pts[tn][1], gpm, form, typ, lo, hi, lvl, lvl_date, sdr_depth(rec),
                             len(rec.get("lithology") or []), "; ".join(strata[:2]) or None))
        self.rows = rows
        lat = np.array([r[2] for r in rows]); lon = np.array([r[3] for r in rows])
        x, y = TO_UTM.transform(lon, lat)
        self.xy = np.column_stack([x, y])
        self.tree = cKDTree(self.xy)

    def near(self, poly_utm, radius_m):
        c = poly_utm.centroid
        reach = max(Point(c).distance(Point(p)) for p in np.asarray(poly_utm.convex_hull.exterior.coords)) + radius_m
        idx = self.tree.query_ball_point([c.x, c.y], reach)
        if not idx:
            return []
        pts = shapely.points(self.xy[idx])
        d = shapely.distance(pts, poly_utm)
        return [(self.rows[i], float(dd)) for i, dd in zip(idx, d) if dd <= radius_m]


def well_uses(bb):
    """Use, completion date and plugging for every report in the box (TWDB WellReports; no owner fields)."""
    fields = "WellReportTrackingNumber,ProposedUse,DateOfWellCompletion,PluggingReportTrackingNumber,WellType"
    out = {}
    for f in query_all(WELLREPORTS, env(bb, {"where": "1=1", "outFields": fields, "returnGeometry": "false", "orderByFields": "ObjectId"}), 2000):
        a = f.get("attributes") or {}
        ms = a.get("DateOfWellCompletion")
        out[str(a.get("WellReportTrackingNumber"))] = {
            "use": (a.get("ProposedUse") or "").strip() or "Unstated",
            "completed": time.strftime("%Y-%m-%d", time.gmtime(ms / 1000)) if isinstance(ms, (int, float)) else None,
            "plugged": bool(a.get("PluggingReportTrackingNumber"))}
    return out


# ---------------------------------------------------------------- outline --
def outline_of(county, apn, lon, lat, want_acres):
    o = outline.fetch(county, apn, lon, lat)
    if not o:
        return None, None
    polys = [esri_polygon(o["rings"])]
    pieces = 1
    if (o.get("drawn_acres") or 0) < 0.92 * want_acres:
        # the account in several polygons: every polygon carrying its number within ~7 km
        x0, y0, x1, y1 = outline.bbox(o["rings"])
        d = 0.06
        try:
            more = outline.polygons_in(x0 - d, y0 - d, x1 + d, y1 + d)
        except Exception:                                           # noqa: BLE001
            more = []
        seen = {json.dumps(o["rings"][0][:3])}
        for r in more:
            if not outline._is_account(r, outline._digits(apn)):
                continue
            rings = (r.get("geometry") or {}).get("rings") or []
            k = json.dumps([[round(c[0], 7), round(c[1], 7)] for c in rings[0][:3]]) if rings else None
            if not rings or k in seen:
                continue
            seen.add(k)
            polys.append(esri_polygon(rings)); pieces += 1
    g = shapely.make_valid(unary_union([p for p in polys if p is not None]))
    return g, {"prop_id": o.get("prop_id"), "matched": o.get("matched"), "tax_year": o.get("tax_year"), "source": o.get("source"),
               "polygons": pieces}


# ---------------------------------------------------------------- layers --
def creeks(poly_ll, poly_utm):
    bb = poly_ll.bounds
    feats = query_all(NHD, env(bb, {"where": "1=1", "outFields": "gnis_name,fcode", "returnGeometry": "true", "outSR": 4326,
                                   "geometryPrecision": 6}), 1000)
    by_name, by_kind, lines = {}, {}, []
    for f in feats:
        a = f.get("attributes") or {}
        kind = NHD_KIND.get(a.get("fcode"), str(a.get("fcode")))
        for path in (f.get("geometry") or {}).get("paths") or []:
            if len(path) < 2:
                continue
            ln = utm(LineString(path)).intersection(poly_utm)
            m = ln.length
            if m <= 0:
                continue
            name = (a.get("gnis_name") or "").strip()
            by_kind[kind] = by_kind.get(kind, 0.0) + m
            if name:
                k = by_name.setdefault(name, {"m": 0.0, "kinds": {}})
                k["m"] += m; k["kinds"][kind] = k["kinds"].get(kind, 0.0) + m
            lines.append({"name": name or None, "kind": kind, "path": [[round(x, 6), round(y, 6)] for x, y in path]})
    named = sorted(({"name": n, "mi": round(v["m"] / MILE, 2), "kinds": {k: round(m / MILE, 2) for k, m in v["kinds"].items()}}
                    for n, v in by_name.items()), key=lambda r: -r["mi"])
    return {"named": named, "by_kind_mi": {k: round(m / MILE, 2) for k, m in by_kind.items()},
            "stream_mi": round(sum(v for k, v in by_kind.items() if k in ("perennial", "intermittent", "ephemeral", "artificial path", "stream")) / MILE, 2),
            "lines": lines}


def flood(poly_ll, poly_utm):
    feats = query_all(NFHL, env(poly_ll.bounds, {"where": "1=1", "outFields": "FLD_ZONE,ZONE_SUBTY,SFHA_TF", "returnGeometry": "true",
                                                "outSR": 4326, "geometryPrecision": 6}), 1000)
    fz = []
    for f in feats:
        a = f.get("attributes") or {}
        sub = str(a.get("ZONE_SUBTY") or "").upper(); zone = str(a.get("FLD_ZONE") or "").upper()
        if "FLOODWAY" in sub or str(a.get("SFHA_TF") or "").upper() == "T" or zone in {"A", "AE", "AH", "AO", "A99", "AR", "V", "VE"}:
            rings = (f.get("geometry") or {}).get("rings")
            if rings:
                g = esri_polygon(rings)
                if g is not None:
                    fz.append(utm(g))
    if not fz:
        return None, 0.0
    u = shapely.make_valid(unary_union(fz)).intersection(poly_utm)
    return u, acres(u)


def terrain(poly_utm, flood_utm):
    x0, y0, x1, y1 = poly_utm.bounds
    pad, res = 50.0, 10.0
    x0, y0, x1, y1 = math.floor((x0 - pad) / res) * res, math.floor((y0 - pad) / res) * res, math.ceil((x1 + pad) / res) * res, math.ceil((y1 + pad) / res) * res
    w, h = int((x1 - x0) / res), int((y1 - y0) / res)
    b = get(DEM, {"bbox": f"{x0},{y0},{x1},{y1}", "bboxSR": 26914, "imageSR": 26914, "size": f"{w},{h}", "format": "tiff",
                  "pixelType": "F32", "noDataInterpretation": "esriNoDataMatchAny", "interpolation": "RSP_BilinearInterpolation", "f": "image"},
            raw=True, timeout=180)
    z = np.array(Image.open(io.BytesIO(b))).astype("float64")
    z[(z < -1000) | (z > 10000)] = np.nan
    inside = rasterize(poly_utm, x0, y1, res, w, h)
    zp = np.pad(z, 1, mode="edge")
    # Horn's method, 10 m cells
    dzdx = ((zp[:-2, 2:] + 2 * zp[1:-1, 2:] + zp[2:, 2:]) - (zp[:-2, :-2] + 2 * zp[1:-1, :-2] + zp[2:, :-2])) / (8 * res)
    dzdy = ((zp[2:, :-2] + 2 * zp[2:, 1:-1] + zp[2:, 2:]) - (zp[:-2, :-2] + 2 * zp[:-2, 1:-1] + zp[:-2, 2:])) / (8 * res)
    slope = 100 * np.hypot(dzdx, dzdy)
    fl = rasterize(flood_utm, x0, y1, res, w, h) if flood_utm is not None and not flood_utm.is_empty else np.zeros_like(inside)
    ok = inside & np.isfinite(z)
    cell_ac = res * res / SQM_AC
    zi = z[ok]
    steep = ok & (slope >= 15)
    build = ok & (slope < 15) & ~fl
    return {"elev_min_ft": round(float(np.nanmin(zi)) * FT), "elev_max_ft": round(float(np.nanmax(zi)) * FT),
            "relief_ft": round(float(np.nanpercentile(zi, 99.5) - np.nanpercentile(zi, 0.5)) * FT),
            "relief_full_ft": round(float(np.nanmax(zi) - np.nanmin(zi)) * FT),
            "steep_ac": round(steep.sum() * cell_ac), "under15_ac": round((ok & (slope < 15)).sum() * cell_ac),
            "under8_ac": round((ok & (slope < 8)).sum() * cell_ac), "buildable_ac": round(build.sum() * cell_ac),
            "measured_ac": round(ok.sum() * cell_ac), "median_slope_pct": round(float(np.nanmedian(slope[ok])), 1),
            "grid": {"x0": x0, "y1": y1, "res": res, "w": w, "h": h}}


def public_land(poly_ll, poly_utm):
    feats = query_all(PADUS, env(poly_ll.bounds, {"where": "1=1", "outFields": "Category,Own_Type,Mang_Type,Des_Tp,Unit_Nm,Loc_Ds",
                                                 "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 6}), 1000)
    out = {}
    for f in feats:
        a = f.get("attributes") or {}
        rings = (f.get("geometry") or {}).get("rings")
        if not rings:
            continue
        g = esri_polygon(rings)
        if g is None:
            continue
        ov = acres(utm(g).intersection(poly_utm))
        if ov < 1:
            continue
        cat = a.get("Category") or "Unknown"
        r = out.setdefault(cat, {"acres": 0.0, "units": []})
        r["acres"] += ov
        r["units"].append({"name": a.get("Unit_Nm"), "own_type": a.get("Own_Type"), "designation": a.get("Des_Tp"), "acres": round(ov)})
    for r in out.values():
        r["acres"] = round(r["acres"])
    return out


def power(poly_ll, poly_utm):
    x0, y0, x1, y1 = poly_ll.bounds
    d = 0.16                                                         # ~16 km
    bb = (x0 - d, y0 - d, x1 + d, y1 + d)
    lines = query_all(LINES, env(bb, {"where": "1=1", "outFields": "VOLTAGE,VOLT_CLASS,OWNER,STATUS", "returnGeometry": "true",
                                      "outSR": 4326, "geometryPrecision": 6}), 1000)
    best, crossing, near = None, [], []
    for f in lines:
        a = f.get("attributes") or {}
        for path in (f.get("geometry") or {}).get("paths") or []:
            if len(path) < 2:
                continue
            g = utm(LineString(path))
            dist = g.distance(poly_utm)
            inside_m = g.intersection(poly_utm).length
            kv = a.get("VOLTAGE")
            kv = None if kv in (None, -999999) or (isinstance(kv, (int, float)) and kv <= 0) else kv
            rec = {"kv": kv, "class": a.get("VOLT_CLASS"), "owner": a.get("OWNER"), "dist_mi": round(dist / MILE, 2),
                   "inside_mi": round(inside_m / MILE, 2), "path": [[round(x, 5), round(y, 5)] for x, y in path]}
            near.append(rec)
            if inside_m > 0:
                crossing.append(rec)
            if best is None or dist < best["dist_mi"] * MILE:
                best = rec
    subs = query_all(SUBS, env(bb, {"where": "STATUS <> 'NOT IN SERVICE'", "outFields": "NAME,MAX_VOLT,MIN_VOLT,LATITUDE,LONGITUDE,STATUS,CITY",
                                    "returnGeometry": "false"}), 1000)
    srows = []
    for f in subs:
        a = f.get("attributes") or {}
        if a.get("LATITUDE") is None:
            continue
        p = Point(TO_UTM.transform(a["LONGITUDE"], a["LATITUDE"]))
        srows.append({"name": a.get("NAME"), "max_kv": a.get("MAX_VOLT"), "min_kv": a.get("MIN_VOLT"), "city": a.get("CITY"),
                      "lat": a["LATITUDE"], "lon": a["LONGITUDE"], "dist_mi": round(p.distance(poly_utm) / MILE, 2)})
    srows.sort(key=lambda r: r["dist_mi"])
    near.sort(key=lambda r: r["dist_mi"])
    return {"nearest_line": {k: v for k, v in (best or {}).items() if k != "path"} or None,
            "crossing": [{k: v for k, v in r.items() if k != "path"} for r in crossing],
            "lines_within_5mi": [{k: v for k, v in r.items() if k != "path"} for r in near if r["dist_mi"] <= 5][:12],
            "line_paths": [{"kv": r["kv"], "owner": r["owner"], "path": r["path"]} for r in near if r["dist_mi"] <= 8],
            "nearest_substation": srows[0] if srows else None, "substations_within_10mi": [s for s in srows if s["dist_mi"] <= 10][:8]}


_TERR = None
def territory(poly_ll):
    global _TERR
    if _TERR is None:
        g = json.load(open(os.path.join(REPO, "data", "overlays", "electric_territories.geojson")))
        _TERR = [(f["properties"], shapely.make_valid(shapely.geometry.shape(f["geometry"]))) for f in g["features"] if f.get("geometry")]
    out = []
    a0 = poly_ll.area
    for props, g in _TERR:
        if g.intersects(poly_ll):
            share = g.intersection(poly_ll).area / a0 if a0 else 0
            if share > 0.01:
                out.append({"name": props.get("NAME"), "type": props.get("TYPE"), "share": round(share, 3)})
    return sorted(out, key=lambda r: -r["share"])


def roads(poly_ll, poly_utm):
    x0, y0, x1, y1 = poly_ll.bounds
    d = 0.03
    feats = query_all(ROADS, env((x0 - d, y0 - d, x1 + d, y1 + d), {"where": "1=1", "outFields": "HWY,HSYS,STE_NAM,SRF_TYPE,F_SYSTEM",
                                                                   "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 6}), 2000)
    edge = poly_utm.boundary
    front, nearest, segs = {}, {}, []
    for f in feats:
        a = f.get("attributes") or {}
        name = (a.get("HWY") or a.get("STE_NAM") or "").strip()
        sysn = (a.get("HSYS") or "").strip()
        for path in (f.get("geometry") or {}).get("paths") or []:
            if len(path) < 2:
                continue
            g = utm(LineString(path))
            dist = g.distance(poly_utm)
            if dist <= 40:
                fr = edge.intersection(g.buffer(20)).length
                if fr > 0:
                    front[name or sysn or "road"] = front.get(name or sysn or "road", 0.0) + fr
            key = name or sysn or "road"
            if key not in nearest or dist < nearest[key]["m"]:
                nearest[key] = {"name": key, "sys": sysn, "m": round(dist)}
            if dist <= 3000:
                segs.append({"name": name or None, "sys": sysn, "path": [[round(x, 6), round(y, 6)] for x, y in path]})
    return {"frontage_ft": {k: round(v * FT) for k, v in sorted(front.items(), key=lambda kv: -kv[1])},
            "frontage_total_ft": round(sum(front.values()) * FT),
            "nearest": sorted(nearest.values(), key=lambda r: r["m"])[:6], "segments": segs}


# ------------------------------------------------------------------- run --
def screen_one(row, W: Wells):
    county, apn = row["county"], row["apn"]
    key = f"{county}__{apn}".replace("/", "-")
    path = os.path.join(CACHE, key + ".json")
    if os.path.exists(path):
        return json.load(open(path))
    want = float(row["acquisition_acres"])
    poly_ll, meta = outline_of(county, apn, float(row["lon"]), float(row["lat"]), want)
    res = {"county": county, "apn": apn, "acres": want, "basis": row["acquisition_basis"], "legal_acres": row["legal_acres"] or None,
           "polygon_acres_inventory": row["polygon_acres"] or None, "lat": float(row["lat"]), "lon": float(row["lon"])}
    if poly_ll is None:
        res["error"] = "no outline"
        return res
    poly_utm = utm(poly_ll)
    res["outline"] = {**meta, "drawn_acres": round(acres(poly_utm), 1),
                      "geojson": shapely.geometry.mapping(shapely.set_precision(poly_ll, 1e-6))}
    rp = poly_ll.representative_point()
    res["point"] = [round(rp.x, 6), round(rp.y, 6)]
    # wells
    rows = W.near(poly_utm, 5 * MILE)
    bb = shapely.box(*poly_ll.bounds).buffer(0.08).bounds
    try:
        uses = well_uses(bb)
    except Exception as e:                                           # noqa: BLE001
        uses, res["wells_use_error"] = {}, str(e)[:120]
    wl = []
    for r, dist in rows:
        tn, c, lat, lon, gpm, form, typ, lo, hi, lvl, lvl_date, depth, nlith, strata = r
        u = uses.get(tn, {})
        wl.append({"report": tn, "county": c, "lat": lat, "lon": lon, "dist_mi": round(dist / MILE, 2), "on_tract": dist == 0.0,
                   "gpm": gpm, "form": form, "test": typ, "gpm_low": lo, "gpm_high": hi, "level_ft": lvl, "level_date": lvl_date,
                   "depth_ft": depth, "log_rows": nlith, "strata": strata, "use": u.get("use"), "completed": u.get("completed"),
                   "plugged": u.get("plugged")})
    supply = [w for w in wl if (w["use"] in SUPPLY or w["use"] is None)]
    def stats(ws):
        ys = [w["gpm"] for w in ws if w["gpm"] is not None and w["form"] != "reported zero"]
        return {"reports": len(ws), "with_yield": len(ys), "ge35": sum(1 for y in ys if y >= 35), "ge50": sum(1 for y in ys if y >= 50),
                "ge100": sum(1 for y in ys if y >= 100), "max_gpm": max(ys) if ys else None,
                "median_gpm": float(np.median(ys)) if ys else None,
                "median_depth_ft": float(np.median([w["depth_ft"] for w in ws if w["depth_ft"]])) if any(w["depth_ft"] for w in ws) else None}
    res["wells"] = {"on_tract": stats([w for w in supply if w["on_tract"]]), "within2": stats([w for w in supply if w["dist_mi"] <= 2]),
                    "within5": stats(supply), "unknown_use": sum(1 for w in wl if w["use"] is None),
                    "other_holes": sum(1 for w in wl if w["use"] is not None and w["use"] not in SUPPLY),
                    "list": sorted(supply, key=lambda w: (-(w["gpm"] or -1), w["dist_mi"]))}
    # creeks, flood, terrain, public land, power, roads
    for name, fn in (("creeks", lambda: creeks(poly_ll, poly_utm)),):
        try:
            res[name] = fn()
        except Exception as e:                                       # noqa: BLE001
            res[name] = {"error": str(e)[:160]}
    try:
        fl_utm, fl_ac = flood(poly_ll, poly_utm)
        res["flood_ac"] = round(fl_ac, 1)
    except Exception as e:                                           # noqa: BLE001
        fl_utm, res["flood_error"] = None, str(e)[:160]
    try:
        res["terrain"] = terrain(poly_utm, fl_utm)
    except Exception as e:                                           # noqa: BLE001
        res["terrain"] = {"error": str(e)[:160]}
    for name, fn in (("public_land", lambda: public_land(poly_ll, poly_utm)), ("power", lambda: power(poly_ll, poly_utm)),
                     ("roads", lambda: roads(poly_ll, poly_utm))):
        try:
            res[name] = fn()
        except Exception as e:                                       # noqa: BLE001
            res[name] = {"error": str(e)[:160]}
    try:
        res["electric_territory"] = territory(poly_ll)
    except Exception as e:                                           # noqa: BLE001
        res["electric_territory"] = {"error": str(e)[:160]}
    res["screened"] = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
    errs = [k for k in ("creeks", "terrain", "public_land", "power", "roads") if isinstance(res.get(k), dict) and res[k].get("error")]
    if not errs and "flood_error" not in res:
        os.makedirs(CACHE, exist_ok=True)
        json.dump(res, open(path, "w"))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    rows = [r for r in csv.DictReader(gzip.open(os.path.join(REPO, "data", "inventory", "statewide_large_tracts.csv.gz"), "rt"))
            if r["county"] in HC and float(r["acquisition_acres"] or 0) >= MIN_ACRES]
    if a.only:
        c, p = a.only.split(":", 1)
        rows = [r for r in rows if r["county"] == c and r["apn"] == p]
    print(f"{len(rows)} tracts of {MIN_ACRES:,.0f}+ acres in the Hill Country", flush=True)
    # SDR shards for the region and its neighbours (a well over the county line is as good as one inside it)
    idx = json.load(open(os.path.join(REPO, "data", "water", "sdr_tech.json")))
    lats = [float(r["lat"]) for r in rows]; lons = [float(r["lon"]) for r in rows]
    t0 = time.time()
    near_counties = set(HC) | {"Lampasas", "San Saba", "McCulloch", "Menard", "Sutton", "Val Verde", "Kinney", "Zavala", "Frio",
                               "Atascosa", "Bexar", "Guadalupe", "Caldwell", "Bastrop", "Williamson", "Bell", "Coryell", "Schleicher",
                               "Crockett", "Concho", "Maverick"}
    W = Wells(sorted(near_counties))
    print(f"{len(W.rows):,} driller's reports with coordinates loaded in {time.time() - t0:.0f} s", flush=True)
    out = []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(screen_one, r, W): r for r in rows}
        for f in as_completed(futs):
            r = futs[f]
            try:
                res = f.result()
            except Exception as e:                                   # noqa: BLE001
                res = {"county": r["county"], "apn": r["apn"], "error": str(e)[:200]}
            out.append(res)
            w = (res.get("wells") or {}).get("within5") or {}
            t = res.get("terrain") or {}
            print(f"{res['county']:9s} {res['apn']:24s} {res.get('acres', 0):8.0f} ac  wells5 {w.get('reports', '-')}/{w.get('ge35', '-')}  "
                  f"relief {t.get('relief_ft', '-')}  build {t.get('buildable_ac', '-')}  creeks {((res.get('creeks') or {}).get('named') or [{}])[0].get('name', '-')}"
                  f"  {res.get('error', '')}", flush=True)
    json.dump(out, open(os.path.join(BUILD, "screen.json"), "w"))
    print("done", len(out))


if __name__ == "__main__":
    main()

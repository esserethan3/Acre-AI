#!/usr/bin/env python3
"""The assets one property's scenes are drawn from, built from its screen record ($ACRE_HC_BUILD/cache/<key>.json).

    python3 platform/video/hcranch/prep.py <out dir> <County:APN> [...]      # out dir: $ACRE_HC_BUILD/film/data

Writes <out dir>/<key>/:
  dem.bin     float32 metres, 10 m UTM 14N grid over the tract and a margin (3DEP), row 0 = north
  naip.jpg    USDA NAIP over the same box (USGS image service), north up
  build.png   the tract's ground classes on the DEM grid: buildable (under 15% grade, outside the FEMA 1% floodplain),
              steep (15% or more), floodplain; transparent outside the outline
  hill.jpg    3DEP multidirectional hillshade over the wide box (the outline plus 5 miles)
  data.json   everything else, in UTM metres: outline, creeks, roads, wells within 5 miles with their yields, the top
              wells' driller's logs, transmission lines and substations, the 2- and 5-mile rings, the nearest town, facts
No owner name, owner address or coordinate in degrees is written.
"""
from __future__ import annotations
import gzip, io, json, math, os, re, sys
import numpy as np
from PIL import Image
import shapely
from shapely.geometry import shape, LineString, Point, mapping
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import screen as S                                                 # noqa: E402

PAD_M = 450.0
WIDE_MI = 5.6
STATE_SYS = {"IH", "US", "SH", "FM", "RM", "SL", "SS", "BU", "BI", "PR", "RE", "UA", "UP"}


def ll2utm(coords):
    xs, ys = S.TO_UTM.transform([c[0] for c in coords], [c[1] for c in coords])
    return [[round(x, 1), round(y, 1)] for x, y in zip(xs, ys)]


def rings_of(geom):
    out = []
    for p in shapely.get_parts(geom):
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        out.append([[[round(x, 1), round(y, 1)] for x, y in p.exterior.coords]] +
                   [[[round(x, 1), round(y, 1)] for x, y in r.coords] for r in p.interiors])
    return out


def image(url, params, timeout=240):
    return Image.open(io.BytesIO(S.get(url, params, raw=True, timeout=timeout)))


def bearing_word(dx, dy):
    a = (math.degrees(math.atan2(dx, dy)) + 360) % 360
    return ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"][int((a + 22.5) // 45) % 8]


def nearest_town(pt_utm):
    g = json.load(open(os.path.join(S.REPO, "data", "overlays", "cities.geojson")))
    best = None
    for f in g["features"]:
        p = f.get("properties") or {}
        if (p.get("POP2020") or 0) < 300 or not f.get("geometry"):
            continue
        c = shape(f["geometry"]).representative_point()
        x, y = S.TO_UTM.transform(c.x, c.y)
        d = math.hypot(x - pt_utm.x, y - pt_utm.y)
        if best is None or d < best["m"]:
            best = {"name": p.get("NAME"), "pop": p.get("POP2020"), "m": d, "x": x, "y": y}
    if not best:
        return None
    return {"name": best["name"], "pop": best["pop"], "dist_mi": round(best["m"] / S.MILE, 1),
            "dir": bearing_word(pt_utm.x - best["x"], pt_utm.y - best["y"]), "x": round(best["x"]), "y": round(best["y"])}


def towns_in(bb):
    g = json.load(open(os.path.join(S.REPO, "data", "overlays", "cities.geojson")))
    out = []
    for f in g["features"]:
        p = f.get("properties") or {}
        if not f.get("geometry"):
            continue
        c = shape(f["geometry"]).representative_point()
        x, y = S.TO_UTM.transform(c.x, c.y)
        if bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]:
            out.append({"name": p.get("NAME"), "pop": p.get("POP2020"), "x": round(x), "y": round(y)})
    return out


FORMATIONS = (("dolomite", ("ELLENBURGER", "HONEYCUT")), ("shale", ("BEXAR", "HAMMETT", "PEARSALL", "DEL RIO")),
              ("sand", ("HENSELL", "HOSSTON", "TRAVIS PEAK", "HICKORY", "PALUXY", "TWIN MOUNTAIN", "SYCAMORE SAND")),
              ("limestone", ("EDWARDS", "GLEN ROSE", "GLENROSE", "COW CREEK", "SLIGO", "WALNUT", "COMANCHE PEAK", "KAINER", "PERSON FM",
                             "GEORGETOWN", "BUDA", "MARBLE FALLS", "SAN SABA", "AUSTIN CHALK")))
DEPTH_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:-|\u2013|to)\s*(\d+(?:\.\d+)?)\s*(?:ft\.?|')?\s*[:,-]?\s*(.*)$", re.I)


ROCKS = (("granite", r"GRANITE|GNEISS|SCHIST|IGNEOUS"), ("sand", r"SAND(?!Y)"), ("gravel", r"GRAVEL|CONGLOM"),
         ("shale", r"SHALE(?!Y)"), ("clay", r"CLAY(?!EY)|SOIL|DIRT|CALICHE"), ("dolomite", r"DOLOMITE"),
         ("limestone", r"LIME(?!Y)|\bLS\b|ROCK(?!Y)|CHERT|MARBLE"))


def litho_class(desc: str) -> str:
    """The rock a log row names: a formation's own rock first, else the rock named first ("tan red LS w/ clay" is a
    limestone); "sandy", "shaly" and "clayey" describe a rock and do not name one."""
    d = (desc or "").upper()
    for key, words in FORMATIONS:
        if any(w in d for w in words):
            return key
    best = None
    for key, pat in ROCKS:
        m = re.search(pat, d)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), key)
    return best[1] if best else "other"


def lithology(rec):
    """The driller's log rows with their depths: where a form put the depths into the description ("15-23 brown sand")
    they are read back out of it."""
    out = []
    for r in rec.get("lithology") or []:
        top, bot, desc = r.get("top_ft"), r.get("bottom_ft"), (r.get("desc") or "").strip()
        if top is None or bot is None:
            m = DEPTH_RE.match(desc)
            if m:
                top, bot, desc = float(m[1]), float(m[2]), m[3].strip()
        out.append({"top_ft": top, "bottom_ft": bot, "desc": desc, "cls": litho_class(desc)})
    return out


def water_zones(rec):
    """Where the driller logged water, as (top, bottom) feet: the strata rows' own depths, or the numbers in the
    migrated depth text ("618-630" a zone, "354, 489" two depths)."""
    zones = []
    for st in rec.get("strata") or []:
        if st.get("top_ft") is not None:
            zones.append([st["top_ft"], st.get("bottom_ft") if st.get("bottom_ft") is not None else st["top_ft"]])
            continue
        txt = str(st.get("migrated_depth") or "")
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:-|\u2013)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)", txt):
            if m[1]:
                zones.append([float(m[1]), float(m[2])])
            else:
                zones.append([float(m[3]), float(m[3])])
    return zones


def well_logs(wells, n=3):
    """The driller's logs shown on screen: 35 gpm or more, a log of five rows or more, within 2 miles before beyond;
    on the tract first, then pumping tests, then the larger yield. A report whose yield and water level are the same
    number is left out: one figure keyed into both boxes is the likelier reading."""
    pick = [w for w in wells if w["gpm"] is not None and w["gpm"] >= 35 and w["form"] != "reported zero" and (w["log_rows"] or 0) >= 5
            and not (w["level_ft"] is not None and abs(w["level_ft"] - w["gpm"]) < 0.01)]
    key = lambda w: (not w["on_tract"], w["test"] != "Pump", -w["gpm"], -(w["log_rows"] or 0), w["dist_mi"])
    near = sorted([w for w in pick if w["dist_mi"] <= 2], key=key)
    far = sorted([w for w in pick if w["dist_mi"] > 2], key=key)
    chosen = (near + far)[:n]
    out = []
    for w in chosen:
        d = json.load(gzip.open(os.path.join(S.REPO, "data", "water", "sdr_tech", w["county"] + ".json.gz")))
        rec = d["wells"].get(w["report"]) or {}
        out.append({**{k: w[k] for k in ("report", "county", "dist_mi", "gpm", "form", "test", "gpm_low", "gpm_high", "level_ft", "level_date",
                                        "depth_ft", "use", "completed", "strata", "on_tract")},
                    "tests": rec.get("tests") or [], "levels": rec.get("levels") or [], "strata_rows": rec.get("strata") or [],
                    "lithology": lithology(rec), "water_zones": water_zones(rec),
                    "casing": rec.get("casing") or [], "borehole": rec.get("borehole") or [],
                    "method": rec.get("drilling_method") or []})
    return out


def build(out_dir, key):
    rec = json.load(open(os.path.join(S.CACHE, key + ".json")))
    poly_ll = shapely.make_valid(shape(rec["outline"]["geojson"]))
    poly = S.utm(poly_ll)
    od = os.path.join(out_dir, key)
    os.makedirs(od, exist_ok=True)
    # ---- the tract box (10 m grid)
    x0, y0, x1, y1 = poly.bounds
    res = 10.0
    x0, y0 = math.floor((x0 - PAD_M) / res) * res, math.floor((y0 - PAD_M) / res) * res
    x1, y1 = math.ceil((x1 + PAD_M) / res) * res, math.ceil((y1 + PAD_M) / res) * res
    w, h = int((x1 - x0) / res), int((y1 - y0) / res)
    z = np.array(image(S.DEM, {"bbox": f"{x0},{y0},{x1},{y1}", "bboxSR": 26914, "imageSR": 26914, "size": f"{w},{h}", "format": "tiff",
                               "pixelType": "F32", "noDataInterpretation": "esriNoDataMatchAny",
                               "interpolation": "RSP_BilinearInterpolation", "f": "image"})).astype("float32")
    bad = (z < -1000) | (z > 10000)
    if bad.any():
        z[bad] = np.nanmedian(z[~bad])
    z.tofile(os.path.join(od, "dem.bin"))
    nw = 2048 if w >= h else int(round(2048 * w / h))
    nh = int(round(nw * h / w))
    image(S.NAIP_SVC if hasattr(S, "NAIP_SVC") else "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer/exportImage",
          {"bbox": f"{x0},{y0},{x1},{y1}", "bboxSR": 26914, "imageSR": 26914, "size": f"{nw},{nh}", "format": "jpg", "f": "image"}
          ).convert("RGB").save(os.path.join(od, "naip.jpg"), quality=90)
    # ---- ground classes
    fl_utm, fl_ac = S.flood(poly_ll, poly)
    zp = np.pad(z.astype("float64"), 1, mode="edge")
    dzdx = ((zp[:-2, 2:] + 2 * zp[1:-1, 2:] + zp[2:, 2:]) - (zp[:-2, :-2] + 2 * zp[1:-1, :-2] + zp[2:, :-2])) / (8 * res)
    dzdy = ((zp[2:, :-2] + 2 * zp[2:, 1:-1] + zp[2:, 2:]) - (zp[:-2, :-2] + 2 * zp[:-2, 1:-1] + zp[:-2, 2:])) / (8 * res)
    slope = 100 * np.hypot(dzdx, dzdy)
    inside = S.rasterize(poly, x0, y1, res, w, h)
    fl = S.rasterize(fl_utm, x0, y1, res, w, h) if fl_utm is not None and not fl_utm.is_empty else np.zeros_like(inside)
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    rgba[inside & (slope < 15) & ~fl] = (63, 179, 127, 255)          # buildable
    rgba[inside & (slope >= 15) & ~fl] = (227, 162, 26, 255)         # steep
    rgba[inside & fl] = (77, 163, 255, 255)                          # floodplain
    Image.fromarray(rgba, "RGBA").save(os.path.join(od, "build.png"))
    cell = res * res / S.SQM_AC
    ground = {"buildable_ac": round(float((inside & (slope < 15) & ~fl).sum() * cell)), "steep_ac": round(float((inside & (slope >= 15) & ~fl).sum() * cell)),
              "flood_ac": round(float((inside & fl).sum() * cell)), "measured_ac": round(float(inside.sum() * cell)),
              "elev_min_ft": round(float(z[inside].min()) * S.FT), "elev_max_ft": round(float(z[inside].max()) * S.FT),
              "relief_ft": round(float(np.percentile(z[inside], 99.5) - np.percentile(z[inside], 0.5)) * S.FT)}
    # high point and low point inside, for labels
    zi = np.where(inside, z, np.nan)
    hi = np.unravel_index(np.nanargmax(zi), zi.shape); lo = np.unravel_index(np.nanargmin(zi), zi.shape)
    ground["high"] = [round(x0 + (hi[1] + 0.5) * res), round(y1 - (hi[0] + 0.5) * res)]
    ground["low"] = [round(x0 + (lo[1] + 0.5) * res), round(y1 - (lo[0] + 0.5) * res)]
    # ---- creeks and roads in the tract box
    bb_ll = S.TO_LL.transform([x0, x1], [y0, y1])
    tbox_ll = (bb_ll[0][0], bb_ll[1][0], bb_ll[0][1], bb_ll[1][1])
    feats = S.query_all(S.NHD, S.env(tbox_ll, {"where": "1=1", "outFields": "gnis_name,fcode", "returnGeometry": "true", "outSR": 4326,
                                             "geometryPrecision": 6}), 1000)
    creeks = []
    for f in feats:
        a = f.get("attributes") or {}
        kind = S.NHD_KIND.get(a.get("fcode"), str(a.get("fcode")))
        if kind not in ("perennial", "intermittent", "ephemeral", "artificial path", "stream"):
            continue
        for p in (f.get("geometry") or {}).get("paths") or []:
            if len(p) >= 2:
                creeks.append({"name": (a.get("gnis_name") or "").strip() or None, "kind": kind, "path": ll2utm(p)})
    # ---- the wide box: outline plus 5.6 miles, squared up
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    half = max(x1 - x0, y1 - y0) / 2 + WIDE_MI * S.MILE
    wb = [round(cx - half), round(cy - half * 0.62), round(cx + half), round(cy + half * 0.62)]   # the map panel's 16:10-ish shape
    if (poly.bounds[1] - 5 * S.MILE) < wb[1] or (poly.bounds[3] + 5 * S.MILE) > wb[3]:
        hh = max(cy - (poly.bounds[1] - 5.3 * S.MILE), (poly.bounds[3] + 5.3 * S.MILE) - cy)
        wb = [round(cx - hh / 0.62), round(cy - hh), round(cx + hh / 0.62), round(cy + hh)]
    ww = 2400
    wh = int(round(ww * (wb[3] - wb[1]) / (wb[2] - wb[0])))
    image(S.DEM, {"bbox": f"{wb[0]},{wb[1]},{wb[2]},{wb[3]}", "bboxSR": 26914, "imageSR": 26914, "size": f"{ww},{wh}", "format": "jpg",
                  "renderingRule": json.dumps({"rasterFunction": "Hillshade Multidirectional"}), "f": "image"}
          ).convert("L").save(os.path.join(od, "hill.jpg"), quality=88)
    wbll = S.TO_LL.transform([wb[0], wb[2]], [wb[1], wb[3]])
    wbox_ll = (wbll[0][0], wbll[1][0], wbll[0][1], wbll[1][1])
    rfeats = S.query_all(S.ROADS, S.env(wbox_ll, {"where": "1=1", "outFields": "HWY,HSYS,STE_NAM", "returnGeometry": "true", "outSR": 4326,
                                                "geometryPrecision": 5}), 2000)
    roads_wide, roads_tract = [], []
    tb = shapely.box(x0, y0, x1, y1)
    for f in rfeats:
        a = f.get("attributes") or {}
        sysn = (a.get("HSYS") or "").strip()
        name = (a.get("HWY") or a.get("STE_NAM") or "").strip() or None
        for p in (f.get("geometry") or {}).get("paths") or []:
            if len(p) < 2:
                continue
            pu = ll2utm(p)
            if sysn in STATE_SYS:
                roads_wide.append({"name": name, "sys": sysn, "path": pu})
            if LineString(pu).intersects(tb):
                roads_tract.append({"name": name, "sys": sysn, "path": pu})
    # ---- wells
    wells = []
    for w_ in rec["wells"]["list"]:
        x, y = S.TO_UTM.transform(w_["lon"], w_["lat"])
        wells.append({k: w_[k] for k in ("report", "dist_mi", "gpm", "form", "test", "use", "completed", "depth_ft", "level_ft", "strata", "on_tract",
                                         "gpm_low", "gpm_high")} | {"x": round(x), "y": round(y)})
    logs = well_logs(rec["wells"]["list"])
    for lg in logs:
        src = next(w_ for w_ in rec["wells"]["list"] if w_["report"] == lg["report"])
        x, y = S.TO_UTM.transform(src["lon"], src["lat"])
        lg["x"], lg["y"] = round(x), round(y)
        near_pt = shapely.ops.nearest_points(poly, Point(x, y))[0]
        lg["dir"] = bearing_word(x - near_pt.x, y - near_pt.y) if lg["dist_mi"] > 0 else None
    # ---- power
    pw = rec.get("power") or {}
    lines = [{"kv": l["kv"], "owner": l["owner"], "path": ll2utm(l["path"])} for l in pw.get("line_paths") or []]
    subs = []
    for s_ in pw.get("substations_within_10mi") or []:
        x, y = S.TO_UTM.transform(s_["lon"], s_["lat"])
        subs.append({"x": round(x), "y": round(y), "max_kv": s_["max_kv"], "min_kv": s_["min_kv"], "dist_mi": s_["dist_mi"], "city": s_["city"]})
    near_line = None
    best = None
    for l in lines:
        g = LineString(l["path"])
        d = g.distance(poly)
        if best is None or d < best:
            best = d
            a, b = shapely.ops.nearest_points(poly, g)
            near_line = {"kv": l["kv"], "owner": l["owner"], "dist_mi": round(d / S.MILE, 2), "from": [round(a.x), round(a.y)], "to": [round(b.x), round(b.y)]}
    near_sub = None
    if subs:
        s0 = min(subs, key=lambda s: s["dist_mi"])
        a, _ = shapely.ops.nearest_points(poly, Point(s0["x"], s0["y"]))
        near_sub = {**s0, "from": [round(a.x), round(a.y)]}
    # ---- rings
    rings = {str(r): rings_of(poly.buffer(r * S.MILE, quad_segs=24)) for r in (2, 5)}
    for r in (2, 5):                                                  # each ring's label sits on its northernmost point
        top = max((pt for poly_ in rings[str(r)] for pt in poly_[0]), key=lambda pt: pt[1])
        rings[f"lab{r}"] = [top[0], top[1] + 260]
    rp = poly.representative_point()
    data = {"key": key, "county": rec["county"], "apn": rec["apn"], "acres": rec["acres"], "basis": rec["basis"],
            "drawn_acres": rec["outline"]["drawn_acres"], "polygons": rec["outline"]["polygons"], "tax_year": rec["outline"].get("tax_year"),
            "outline_source": rec["outline"].get("source"), "town": nearest_town(rp),
            "tract": {"bbox": [x0, y0, x1, y1], "outline": rings_of(poly), "dem": {"file": "dem.bin", "w": w, "h": h, "res": res,
                      "zmin": float(z.min()), "zmax": float(z.max())}, "naip": {"file": "naip.jpg", "w": nw, "h": nh},
                      "build": {"file": "build.png", "w": w, "h": h}, "creeks": creeks, "roads": roads_tract},
            "wide": {"bbox": wb, "hill": {"file": "hill.jpg", "w": ww, "h": wh}, "roads": roads_wide, "rings": rings, "towns": towns_in(wb)},
            "ground": ground, "creeks_named": rec["creeks"]["named"], "creeks_by_kind_mi": rec["creeks"]["by_kind_mi"],
            "wells": wells, "wells_stats": {k: rec["wells"][k] for k in ("on_tract", "within2", "within5", "unknown_use", "other_holes")}, "logs": logs,
            "power": {"lines": lines, "subs": subs, "nearest_line": near_line, "nearest_sub": near_sub, "crossing": pw.get("crossing") or [],
                      "territory": rec.get("electric_territory") or []},
            "frontage": rec["roads"]["frontage_ft"], "frontage_total_ft": rec["roads"]["frontage_total_ft"], "roads_nearest": rec["roads"]["nearest"],
            "public_land": rec.get("public_land") or {}, "terrain_screen": {k: v for k, v in (rec.get("terrain") or {}).items() if k != "grid"}}
    json.dump(data, open(os.path.join(od, "data.json"), "w"))
    print(key, f"grid {w}x{h}", f"naip {nw}x{nh}", f"wide {ww}x{wh}", f"{len(creeks)} creek lines, {len(wells)} wells, {len(logs)} logs, {len(lines)} power lines",
          ground, flush=True)


if __name__ == "__main__":
    out = sys.argv[1]
    for arg in sys.argv[2:]:
        c, a = arg.split(":", 1)
        build(out, f"{c}__{a}".replace("/", "-"))

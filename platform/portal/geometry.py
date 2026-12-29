"""
geometry — the parcel measured on its own polygon.

Every statewide pass reads a parcel-sized circle on the centroid, and every
row says so. Where the district's outline is held (outline.py caches it on
the first look), this module measures the tract itself: the floodway, the
1% floodplain and the 0.2% zone clipped to the polygon (FEMA NFHL, one
envelope query); the mapped wetlands inside it (the USFWS inventory on this
host); the ground over 8% and over 15% grade from a 10 m 3DEP window; the
transmission lines and RRC pipelines that cross it, with a typical easement
width; the mapped building footprints inside it; and the road frontage —
the length of the boundary that runs beside a mapped public road.

The headline is **net developable acres**: the polygon less the union of
the floodway, the 1% floodplain, the mapped wetlands, the ground over 15%
and the transmission and pipeline corridors. Each constraint is reported
twice — its gross acres inside the tract and the acres it adds beyond the
constraints above it — so the table sums to the total excluded and a reader
sees where the acres went. The net polygon itself is kept for the pad
generator.

A layer that cannot be read (a service out of reach, the inventory not on
this host) is named as unmeasured and nothing is subtracted for it; the
result is not cached until every layer answered, so the next look tries
again. Nothing here is a survey, a wetland delineation, a flood study or a
title search — the notes say so on every answer.
"""
from __future__ import annotations
import datetime as _dt
import gzip, json, math, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for p in (ROOT, os.path.join(ROOT, "platform", "bulk"), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
import outline                                                     # noqa: E402

GEOM_DIR = os.environ.get("ACRE_GEOMETRY") or os.path.join(ROOT, "cad_local", "geometry")
SQM_PER_ACRE = 4046.8564224
FT_PER_M = 3.28084
STEEP_PCT = 15.0             # ground a pad is not graded on without cut and fill that changes the budget
MODERATE_PCT = 8.0
DEM_RES_M = 10.0
DEM_PAD_M = 60.0
ROAD_NEAR_M = 20.0           # a boundary within this of a mapped centreline runs beside the road — frontage
ROAD_MERGE_M = 25.0          # an OSM edge this close to a state highway segment is the same road
PIPE_ROW_M = 15.24           # a 50 ft pipeline easement, the common width in Texas gathering and transmission grants
# Typical transmission easement widths by voltage (feet → metres): the utility's own grant governs; these are the widths
# the Texas TSPs commonly take (345 kV 150 ft, 230 kV 125 ft, 138/115 kV 100 ft, 69 kV 80 ft, distribution 60 ft).
ROW_M = ((345, 45.72), (230, 38.10), (100, 30.48), (60, 24.38), (0, 18.29))
SIMPLIFY_M = 2.0
NFHL_FIELDS = "OBJECTID,FLD_ZONE,ZONE_SUBTY,SFHA_TF"
SFHA_ZONES = {"A", "AE", "AH", "AO", "A99", "AR", "V", "VE"}     # the 1% zones; "AREA NOT INCLUDED" and "OPEN WATER" are not


# ------------------------------------------------------------------ geometry --

def _tf(lon0: float, lat0: float):
    import pyproj
    crs = pyproj.CRS.from_proj4(f"+proj=aeqd +lat_0={lat0} +lon_0={lon0} +datum=WGS84 +units=m +no_defs")
    fwd = pyproj.Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    inv = pyproj.Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    return fwd, inv


def _apply(geom, tf):
    import numpy as np, shapely
    return shapely.transform(geom, lambda c: np.column_stack(tf.transform(c[:, 0], c[:, 1])))


def polygon(rings):
    """A valid shapely polygon (lon/lat) from ring lists."""
    from shapely.geometry import Polygon
    from shapely import make_valid
    if not rings:
        return None
    poly = Polygon(rings[0], holes=[r for r in rings[1:] if len(r) >= 4] or None)
    if not poly.is_valid:
        poly = make_valid(poly)
        if poly.geom_type != "Polygon":
            parts = [g for g in getattr(poly, "geoms", [poly]) if g.geom_type == "Polygon"]
            if not parts:
                return None
            poly = max(parts, key=lambda g: g.area) if len(parts) == 1 else __import__("shapely").MultiPolygon(parts)
    return poly


def _rings_of(geom) -> list:
    """The polygon(s) as GeoJSON-style coordinate lists (MultiPolygon → list of polygons)."""
    if geom is None or geom.is_empty:
        return []
    polys = [geom] if geom.geom_type == "Polygon" else [g for g in getattr(geom, "geoms", []) if g.geom_type == "Polygon"]
    out = []
    for p in polys:
        out.append([[list(c) for c in p.exterior.coords]] + [[list(c) for c in r.coords] for r in p.interiors])
    return out


def _lines_of(geom) -> list:
    """The line(s) as coordinate lists (a MultiLineString → several)."""
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        return [[list(c) for c in geom.coords]]
    return [[list(c) for c in g.coords] for g in getattr(geom, "geoms", []) if g.geom_type == "LineString"]


def _acres(geom) -> float:
    return round(geom.area / SQM_PER_ACRE, 2) if geom is not None and not geom.is_empty else 0.0


# -------------------------------------------------------------------- layers --

def flood_polys(bb: tuple) -> list[tuple[str, list]] | None:
    """NFHL flood-hazard polygons in the box as (kind, rings): "floodway",
    "sfha" (the 1% zone outside the floodway), "x500" (the 0.2% zone), and
    every zone polygon again as "mapped", Zone X included: FEMA's mapped area
    is tiled by its zones, so ground under none of them was never mapped.
    None when FEMA is out of reach — the caller says so, never 'no flood'."""
    from landingest import _http_get_json, FemaNfhlConnector
    xmin, ymin, xmax, ymax = bb
    out, offset, seen = [], 0, set()
    while True:
        d = _http_get_json(FemaNfhlConnector.QUERY, {
            "geometry": f"{xmin},{ymin},{xmax},{ymax}", "geometryType": "esriGeometryEnvelope", "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects", "where": "1=1", "outFields": NFHL_FIELDS, "orderByFields": "OBJECTID",
            "returnGeometry": "true", "outSR": "4326", "geometryPrecision": "6", "f": "json",
            "resultOffset": offset, "resultRecordCount": 1000}, timeout=90, retries=4)
        feats = (d or {}).get("features")
        if feats is None:
            return None
        for f in feats:
            a = f.get("attributes") or {}; rings = (f.get("geometry") or {}).get("rings")
            oid = a.get("OBJECTID")
            if not rings or oid in seen:
                continue
            seen.add(oid)
            out.append(("mapped", rings))
            sub = str(a.get("ZONE_SUBTY") or "").upper(); zone = str(a.get("FLD_ZONE") or "").upper()
            if "FLOODWAY" in sub:
                out.append(("floodway", rings))
            elif str(a.get("SFHA_TF") or "").upper() == "T" or zone in SFHA_ZONES:
                out.append(("sfha", rings))
            elif zone == "X" and "0.2 PCT" in sub:
                out.append(("x500", rings))
        if len(feats) < 1000:
            return out
        offset += 1000
        time.sleep(0.2)


def _ring_box(rings: list) -> tuple:
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0.0, 0.0, -1.0, -1.0)


def ble_polys(bb: tuple, county: str | None = None, cad_dir: str | None = None) -> dict | None:
    """FEMA's Base Level Engineering estimate in the box: the studies FEMA
    marks as having their data available, labelled, with their 1% and 0.2%
    extents. From the BLE pass's county cache where it covers the box
    (cad_local/.ble_<County>.json: what the parcels' shares were measured on,
    with the features FEMA's service can only give on a grid), else read by
    the pass's own pull without its smaller pages (a page view does not wait
    out a slow service). None when the service does not answer in full, and
    the tract's facts say so. Asked only where FEMA's zones leave part of the
    tract unmapped."""
    import ble_bulk
    x0, y0, x1, y1 = bb
    p = os.path.join(cad_dir or os.path.join(ROOT, "cad_local"), f".ble_{county}.json") if county else None
    c = None
    if p and os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as fh:
                c = json.load(fh)
        except (OSError, ValueError):
            c = None
    box = c.get("box") if isinstance(c, dict) else None
    if isinstance(c, dict) and box and box[0] <= x0 and box[1] <= y0 and box[2] >= x1 and box[3] >= y1:
        def near(rr):
            a0, b0, a1, b1 = _ring_box(rr)
            return a0 <= x1 and a1 >= x0 and b0 <= y1 and b1 >= y0
        return {"read": c.get("read"), "studies": [[lab, rr] for lab, rr in c.get("studies") or [] if near(rr)],
                "one": [rr for rr in c.get("one") or [] if near(rr)], "point2": [rr for rr in c.get("point2") or [] if near(rr)]}
    try:
        return ble_bulk.pull_county(bb, shrink=False)
    except SystemExit:
        return None


def all_mapped(flood: list | None, rings: list) -> bool:
    """Whether FEMA's zones cover the outline (on lon/lat), so that its
    estimate need not be asked. True when FEMA did not answer: then flood is
    not measured at all and no estimate stands in for it."""
    from shapely.ops import unary_union
    if flood is None:
        return True
    p = polygon(rings)
    if p is None or p.area <= 0:
        return True
    zones = [z for z in (polygon(rr) for kind, rr in flood if kind == "mapped") if z is not None]
    return bool(zones) and unary_union(zones).intersection(p).area / p.area >= 0.995


def wetland_polys(bb: tuple) -> list[tuple[str, object]] | None:
    """(type, lon/lat polygon) for the inventory's vegetated wetlands touching
    the box; None when the geodatabase is not on this host."""
    try:
        import wetlands_bulk as W
    except ImportError:
        return None
    if not os.path.isdir(W.GDB):
        return wetland_polys_service(bb)
    try:
        geoms, props = W.load_county(bb)
    except Exception:
        return None
    return [(W.type_text(p[1]), g) for g, p in zip(geoms, props)]


# The same inventory, served by USGS for the Fish and Wildlife Service, for a host without the 2.4 GB state
# geodatabase: the tract's box only, every page or nothing (a half-read box would subtract half the wetlands and
# call the rest developable), kept to the vegetated types the bulk pass keeps, cached per box for 30 days.
NWI_SERVICE = "https://fwspublicservices.wim.usgs.gov/wetlandsmapservice/rest/services/Wetlands/MapServer/0/query"


def wetland_polys_service(bb: tuple) -> list[tuple[str, object]] | None:
    """(type, lon/lat polygon) for the vegetated wetlands touching the box, from the NWI map service; None when it
    does not answer in full."""
    try:
        import urllib.parse, urllib.request
        import wetlands_bulk as W
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        import landrecords as L
    except ImportError:
        return None
    feats, off = [], 0
    while True:
        q = {"where": W.WHERE, "geometry": f"{bb[0]},{bb[1]},{bb[2]},{bb[3]}", "geometryType": "esriGeometryEnvelope",
             "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "ATTRIBUTE,WETLAND_TYPE,ACRES",
             "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 6, "orderByFields": "OBJECTID",
             "resultOffset": off, "resultRecordCount": 500, "f": "json"}
        url = NWI_SERVICE + "?" + urllib.parse.urlencode(sorted(q.items()))
        hit = L._read_cache("nwi", url, 30 * 86400)
        if hit is None:
            for attempt in range(4):
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": L.UA})
                    with urllib.request.urlopen(req, timeout=90, context=L._ctx()) as r:
                        hit = json.loads(r.read().decode("utf-8", "replace"))
                    if "error" in hit or hit.get("features") is None:
                        raise RuntimeError(str(hit.get("error"))[:200])
                    L._write_cache("nwi", url, hit)
                    break
                except Exception:                                   # noqa: BLE001
                    hit = None
                    time.sleep(2.0 * 2 ** attempt)
            if hit is None:
                return None
        page = hit.get("features") or []
        feats += page
        if not (hit.get("exceededTransferLimit") or len(page) >= 500):
            break
        off += len(page)
    out = []
    for f in feats:
        rings = (f.get("geometry") or {}).get("rings") or []
        polys = [Polygon(r) for r in rings if len(r) >= 4]
        polys = [p if p.is_valid else p.buffer(0) for p in polys]
        if polys:
            out.append((W.type_text((f.get("attributes") or {}).get("WETLAND_TYPE")), unary_union(polys)))
    return out


def slope_grid(bb: tuple, cache_dir: str):
    """(slope % array, affine transform, EPSG code) over the box at 10 m from
    the 3DEP image service; None when the service is out of reach."""
    try:
        import slope_bulk as S, rasterio
    except ImportError:
        return None
    os.makedirs(cache_dir, exist_ok=True)
    dest = os.path.join(cache_dir, f".dem_{abs(hash(bb)) % 10**8}.tif")
    try:
        S.fetch(bb, dest, retries=3, res=DEM_RES_M)
    except (SystemExit, Exception):
        return None
    try:
        with rasterio.open(dest) as ds:
            a = ds.read(1); tr = ds.transform
        slope, _z = S.horn_slope_pct(a, DEM_RES_M)
    finally:
        try:
            os.remove(dest)
        except OSError:
            pass
    return slope, tr, 5070


def grid_lines(county: str, cad_dir: str | None = None) -> list[tuple[dict, list]] | None:
    """(attributes, path) for the HIFLD transmission lines the grid pass cached for the county."""
    p = os.path.join(cad_dir or os.path.join(ROOT, "cad_local"), f".grid_{county}.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        g = json.load(fh)
    out = []
    for f in g.get("lines") or []:
        for path in (f.get("geometry") or {}).get("paths") or []:
            if len(path) >= 2:
                out.append((f.get("attributes") or {}, path))
    return out


def pipelines(bb: tuple) -> list[tuple[dict, list]] | None:
    """(attributes, path) for the RRC pipelines in service in the box; None when the RRC is out of reach."""
    try:
        import rrc_infra_bulk as R
    except ImportError:
        return None
    try:
        feats = R.pull(R.PIPELINES, bb, "OBJECTID,OPERATOR,COMMODITY_DESCRIPTION,DIAMETER,STATUS,SYSTEM_TYPE")
    except (SystemExit, Exception):
        return None
    out = []
    for f in feats:
        a = f.get("attributes") or {}
        if not R.in_service(a.get("STATUS")):
            continue
        for path in (f.get("geometry") or {}).get("paths") or []:
            if len(path) >= 2:
                out.append((a, path))
    return out


def road_lines(county: str, bb: tuple, cad_dir: str | None = None) -> list[tuple[str, str, list]] | None:
    """(system, name, path) for the mapped roads touching the box: the TxDOT
    Roadway Inventory from the road pass's cache (county roads and local streets
    included) or, without one, the state system from the highway pass's cache,
    then OpenStreetMap's drivable
    ways from the drive-time extract, by name where the way has one and as
    "local road" where it does not. None when neither is on this host."""
    cad_dir = cad_dir or os.path.join(ROOT, "cad_local")
    xmin, ymin, xmax, ymax = bb
    out = []
    found = False
    # The road pass's cache (TxDOT Roadway Inventory: county roads and local streets as
    # well as the state system, each with its name) when the county has one; else the
    # highway pass's cache, the state system alone.
    rn = os.path.join(cad_dir, f".roadnet_{county}.json")
    hp = os.path.join(cad_dir, f".highways_{county}.json")
    if os.path.exists(rn):
        found = True
        with open(rn, encoding="utf-8") as fh:
            segs = [(str(s[0]), str(s[1]), s[2]) for s in json.load(fh) if len(s) >= 3 and s[2]]
    elif os.path.exists(hp):
        found = True
        with open(hp, encoding="utf-8") as fh:
            h = json.load(fh)
        segs = [(s, n, path) for s, n, path in (h.get("interstates") or []) + (h.get("highways") or [])]
    else:
        segs = []
    for sysname, name, path in segs:
        if any(xmin <= x <= xmax and ymin <= y <= ymax for x, y in path) or _crosses_box(path, bb):
            out.append((sysname, name, path))
    fips = None
    try:
        with open(os.path.join(ROOT, "platform", "app", "tx", "counties.geojson"), encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                if str((f.get("properties") or {}).get("name", "")).lower() == county.lower():
                    fips = str(f["properties"]["fips"]); break
    except (OSError, ValueError, KeyError):
        fips = None
    rp = os.path.join(ROOT, "data", "osm", "roads", f"{fips}.json.gz") if fips else None
    if rp and os.path.exists(rp):
        found = True
        with gzip.open(rp, "rt", encoding="utf-8") as fh:
            g = json.load(fh)
        nodes = g.get("nodes") or {}
        for e in g.get("edges") or []:
            a, b = nodes.get(str(e[0])), nodes.get(str(e[1]))
            if not a or not b:
                continue
            if (xmin <= a[0] <= xmax and ymin <= a[1] <= ymax) or (xmin <= b[0] <= xmax and ymin <= b[1] <= ymax):
                out.append(("OSM", (e[5] if len(e) > 5 and e[5] else "") or "local road", [a, b]))   # a named way is reported by name
    return out if found else None


def _crosses_box(path: list, bb: tuple) -> bool:
    xs = [p[0] for p in path]; ys = [p[1] for p in path]
    return not (max(xs) < bb[0] or min(xs) > bb[2] or max(ys) < bb[1] or min(ys) > bb[3])


def _row_m(kv) -> float:
    try:
        v = float(kv or 0)
    except (TypeError, ValueError):
        v = 0.0
    for lo, w in ROW_M:
        if v >= lo:
            return w
    return ROW_M[-1][1]


# ------------------------------------------------------------------ analysis --

def analyse(rings: list, lon0: float, lat0: float, *, flood, wetlands, slope, lines, pipes, roads, footprints: dict | None,
            roll_acres=None, ble=()) -> dict:
    """The measurement, from layers already fetched (each None when unmeasured;
    `ble`, FEMA's Base Level Engineering estimate as ble_polys gives it, is ()
    when it was not asked). Pure: nothing is read from disk or the network here."""
    import numpy as np, shapely
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    fwd, inv = _tf(lon0, lat0)
    parcel_ll = polygon(rings)
    if parcel_ll is None:
        return {"why_none": "the outline has no usable ring"}
    parcel = _apply(parcel_ll, fwd)
    gross = parcel.area / SQM_PER_ACRE
    out: dict = {"gross_acres": round(gross, 2), "perimeter_m": round(parcel.length), "unmeasured": [], "notes": [],
                 "constraints": [], "crossings": [], "frontage": [], "structures": None}
    minx, miny, maxx, maxy = parcel.bounds
    out["extent_m"] = [round(maxx - minx), round(maxy - miny)]
    out["compactness"] = round(4 * math.pi * parcel.area / (parcel.length ** 2), 3) if parcel.length else None
    excluded = None                      # the running union of what is taken out
    order = []
    shapes: dict = {}                    # each constraint's geometry inside the parcel, by key

    def take(key: str, label: str, geom, basis: str, exclude: bool = True):
        nonlocal excluded
        if geom is None or geom.is_empty:
            inside = None
        else:
            inside = geom.intersection(parcel)
        gross_a = _acres(inside) if inside is not None else 0.0
        add = 0.0
        if exclude and inside is not None and not inside.is_empty:
            new = inside if excluded is None else inside.difference(excluded)
            add = _acres(new)
            excluded = inside if excluded is None else unary_union([excluded, inside])
        if inside is not None and not inside.is_empty:
            shapes[key] = inside
        klass, why = CONSTRAINT_CLASS.get(key, ("conditional", "not classified"))
        out["constraints"].append({"key": key, "label": label, "acres": gross_a, "added_acres": add if exclude else None,
                                   "share": round(gross_a / gross, 4) if gross else None, "basis": basis, "excluded": exclude,
                                   "constraint_class": klass, "class_basis": why,
                                   "rings": _rings_of(_apply(inside.simplify(SIMPLIFY_M), inv)) if inside is not None and not inside.is_empty else []})
        order.append(key)
        return inside

    # flood
    if flood is None:
        out["unmeasured"].append("flood (FEMA's NFHL service did not answer)")
    else:
        parts = {"floodway": [], "sfha": [], "x500": [], "mapped": []}
        for kind, rr in flood:
            g = polygon(rr)
            if g is not None:
                parts[kind].append(_apply(g, fwd))
        # Where no zone polygon lies, FEMA never mapped the ground: that part
        # is unmeasured, not dry, and the tract's facts say so.
        mapped_a = unary_union(parts["mapped"]).intersection(parcel).area if parts["mapped"] else 0.0
        share = min(1.0, mapped_a / parcel.area) if parcel.area else 0.0
        out["flood_mapped_share"] = round(share, 3)
        if share < 0.005:
            out["unmeasured"].append("flood (FEMA has no digital flood map here: the tract was never mapped, not measured dry)")
        elif share < 0.995:
            out["unmeasured"].append(f"flood (FEMA has no digital flood map over {100 * (1 - share):.0f}% of the tract: "
                                     "that part was never mapped, not measured dry)")
        fwy = unary_union(parts["floodway"]) if parts["floodway"] else None
        sfha = unary_union(parts["sfha"] + parts["floodway"]) if (parts["sfha"] or parts["floodway"]) else None
        x500 = unary_union(parts["x500"]) if parts["x500"] else None
        take("floodway", "Regulatory floodway", fwy, "FEMA NFHL — no fill, no structures (44 CFR 60.3(d))")
        take("sfha", "1% annual chance floodplain (SFHA)", sfha, "FEMA NFHL zones A/AE/AO/AH/V — fill needs a permit and a no-rise; insurance")
        take("x500", "0.2% annual chance zone", x500, "FEMA NFHL shaded X — freeboard and lender insurance, not a ban", exclude=False)
        out["flood_panels"] = sum(1 for kind, _ in flood if kind != "mapped")
        # Where FEMA never mapped the tract, its Base Level Engineering estimate
        # on the ground no zone covers, by the BLE pass's own pull: listed beside
        # the FIRM's rows and never taken out of any figure, being an approximate
        # study and not a regulatory map (class "estimate", counted neither hard
        # nor conditional). Each piece is clipped to the tract's box in lon/lat
        # first: one 1% extent can be a basin's whole stream network.
        if share < 0.995 and ble is None:
            out["unmeasured"].append("flood estimate (FEMA's Base Level Engineering service did not answer)")
        elif share < 0.995 and ble:
            gap = parcel.difference(unary_union(parts["mapped"])) if parts["mapped"] else parcel
            box_ll = parcel_ll.bounds

            def _here(rr):
                p = polygon(rr)
                if p is None:
                    return None
                c = shapely.clip_by_rect(p, *box_ll)
                return None if c.is_empty else _apply(c, fwd)

            studied = []
            for lab, rr in ble.get("studies") or []:
                s = _here(rr)
                if s is not None and s.intersection(gap).area > 0:
                    studied.append((lab, s))
            out["ble"] = {"read": ble.get("read"), "studies": sorted({lab for lab, _ in studied})}
            if studied:
                modeled = unary_union([s for _, s in studied]).intersection(gap)
                out["ble"]["modeled_share"] = round(modeled.area / gap.area, 3) if gap.area else 0.0
                one = [p for p in (_here(rr) for rr in ble.get("one") or []) if p is not None]
                two = [p for p in (_here(rr) for rr in ble.get("point2") or []) if p is not None]
                b1 = unary_union(one).intersection(modeled) if one else None
                b2 = unary_union(two).intersection(modeled) if two else None
                if b1 is not None and b2 is not None:
                    b2 = b2.difference(b1)
                take("ble1", "Estimated 1% annual chance floodplain (FEMA Base Level Engineering)", b1,
                     "FEMA's Base Level Engineering where FEMA has no digital map — an approximate study, not a regulatory "
                     "floodplain; reported, not taken out", exclude=False)
                take("ble02", "Estimated 0.2% annual chance floodplain (FEMA Base Level Engineering)", b2,
                     "FEMA's Base Level Engineering estimate of the 0.2% flood — reported, not taken out", exclude=False)
    # wetlands
    if wetlands is None:
        out["unmeasured"].append("wetlands (the USFWS inventory is not on this host)")
    else:
        wg = [_apply(g, fwd) for _, g in wetlands]
        wg = [g for g in wg if g.intersects(parcel)]
        inside = take("wetlands", "Mapped wetlands", unary_union(wg) if wg else None, "USFWS National Wetlands Inventory — drawn from imagery, not a jurisdictional determination; Section 404")
        types = sorted({t for t, g in wetlands if _apply(g, fwd).intersects(parcel)})
        out["wetland_types"] = types
        out["wetland_count"] = len(wg)
    # slope
    if slope is None:
        out["unmeasured"].append("slope (the 3DEP elevation service did not answer)")
    else:
        arr, tr, epsg = slope
        try:
            import pyproj, rasterio.features
            to_dem = pyproj.Transformer.from_crs("EPSG:4326", f"EPSG:{epsg}", always_xy=True)
            from_dem = pyproj.Transformer.from_crs(f"EPSG:{epsg}", "EPSG:4326", always_xy=True)
            parcel_dem = _apply(parcel_ll, to_dem)
            mask = rasterio.features.geometry_mask([parcel_dem.__geo_interface__], out_shape=arr.shape, transform=tr, invert=True)
            vals = arr[mask]
            ok = vals[np.isfinite(vals)]
            cell_ac = (DEM_RES_M * DEM_RES_M) / SQM_PER_ACRE
            out["slope"] = {"cells": int(ok.size), "mean_pct": round(float(ok.mean()), 2) if ok.size else None,
                            "p90_pct": round(float(np.percentile(ok, 90)), 2) if ok.size else None,
                            "over_8_acres": round(float((ok > MODERATE_PCT).sum() * cell_ac), 2),
                            "over_15_acres": round(float((ok > STEEP_PCT).sum() * cell_ac), 2), "res_m": DEM_RES_M, "source": "USGS 3DEP"}
            steep = np.where(np.isfinite(arr) & (arr > STEEP_PCT), 1, 0).astype("uint8")
            polys = []
            for geom, v in rasterio.features.shapes(steep, mask=(steep == 1), transform=tr):
                polys.append(shapely.geometry.shape(geom))
            steep_ll = [_apply(g, from_dem) for g in polys]
            steep_local = unary_union([_apply(g, fwd) for g in steep_ll]) if steep_ll else None
            take("steep", f"Ground over {STEEP_PCT:.0f}% grade", steep_local, f"USGS 3DEP at {DEM_RES_M:.0f} m, Horn slope — cut and fill beyond a pad's budget; not a geotechnical read")
        except Exception as e:                                   # a raster that would not mask is an unmeasured slope, not a crash
            out["unmeasured"].append(f"slope ({type(e).__name__})")
    # transmission
    if lines is None:
        out["unmeasured"].append("transmission (no grid cache for the county)")
    else:
        rows = []; buf = []
        for a, path in lines:
            ln = _apply(LineString(path), fwd)
            if not ln.intersects(parcel):
                continue
            x = ln.intersection(parcel)
            w = _row_m(a.get("VOLTAGE"))
            b = ln.buffer(w / 2.0)
            buf.append(b)
            rows.append({"kind": "transmission", "kv": a.get("VOLTAGE"), "owner": a.get("OWNER"), "crossing_m": round(x.length),
                         "row_m": w, "row_acres": _acres(b.intersection(parcel)), "path": _lines_of(_apply(x, inv))})
        out["crossings"] += rows
        take("transmission", "Transmission easements", unary_union(buf) if buf else None,
             "HIFLD lines that cross the tract, at a typical easement width by voltage (150 ft at 345 kV, 100 ft at 138 kV, 80 ft at 69 kV) — the recorded grant governs")
    # pipelines
    if pipes is None:
        out["unmeasured"].append("pipelines (the Railroad Commission's service did not answer)")
    else:
        rows = []; buf = []
        for a, path in pipes:
            ln = _apply(LineString(path), fwd)
            if not ln.intersects(parcel):
                continue
            x = ln.intersection(parcel)
            b = ln.buffer(PIPE_ROW_M / 2.0)
            buf.append(b)
            rows.append({"kind": "pipeline", "commodity": a.get("COMMODITY_DESCRIPTION"), "operator": a.get("OPERATOR"), "diameter_in": a.get("DIAMETER"),
                         "crossing_m": round(x.length), "row_m": PIPE_ROW_M, "row_acres": _acres(b.intersection(parcel)), "path": _lines_of(_apply(x, inv))})
        out["crossings"] += rows
        take("pipelines", "Pipeline easements", unary_union(buf) if buf else None,
             "RRC pipelines in service that cross the tract, at a 50 ft easement — the recorded grant governs")
    # structures
    if footprints:
        out["structures"] = dict(footprints, acres=round((footprints.get("footprint_m2") or 0) / SQM_PER_ACRE, 2))
    # frontage
    if roads is None:
        out["unmeasured"].append("roads (no road cache for the county)")
    else:
        boundary = parcel.exterior if parcel.geom_type == "Polygon" else unary_union([g.exterior for g in parcel.geoms])
        named = []; osm = []
        for sysname, name, path in roads:
            ln = _apply(LineString(path), fwd)
            if ln.distance(parcel) > ROAD_NEAR_M * 2:
                continue
            (osm if sysname == "OSM" and name == "local road" else named).append((sysname, name, ln))   # named OSM ways count as named roads
        by_name: dict = {}
        named_union = unary_union([ln for _, _, ln in named]) if named else None
        segs: dict = {}
        for sysname, name, ln in named:
            seg = boundary.intersection(ln.buffer(ROAD_NEAR_M))
            if seg.length > 1:
                k = (sysname, name)
                by_name[k] = by_name.get(k, 0.0) + seg.length
                segs[k] = segs.get(k, []) + _lines_of(_apply(seg, inv))
        local = 0.0; local_segs: list = []
        if osm:
            keep = [ln for _, _, ln in osm if named_union is None or ln.distance(named_union) > ROAD_MERGE_M]
            if keep:
                seg = boundary.intersection(unary_union(keep).buffer(ROAD_NEAR_M))
                local = seg.length; local_segs = _lines_of(_apply(seg, inv))
        fr = [{"system": s, "name": _road_name(s, n), "m": round(m), "ft": round(m * FT_PER_M), "lines": segs.get((s, n), [])} for (s, n), m in sorted(by_name.items(), key=lambda kv: -kv[1])]
        if local > 1:
            fr.append({"system": "local", "name": "county road or local street (OpenStreetMap)", "m": round(local), "ft": round(local * FT_PER_M), "lines": local_segs})
        out["frontage"] = fr
        out["frontage_m"] = round(sum(f["m"] for f in fr))
        out["frontage_share"] = round(sum(f["m"] for f in fr) / boundary.length, 3) if boundary.length else None
    # the net
    net = parcel.difference(excluded) if excluded is not None else parcel
    out["excluded_acres"] = round(gross - net.area / SQM_PER_ACRE, 2)
    out["net_developable_acres"] = round(net.area / SQM_PER_ACRE, 2)
    out["net_share"] = round(net.area / parcel.area, 4) if parcel.area else None
    out["net_pieces"] = 1 if net.geom_type == "Polygon" else len([g for g in getattr(net, "geoms", []) if g.geom_type == "Polygon"])
    if out["net_pieces"] > 1:
        pieces = sorted([g.area / SQM_PER_ACRE for g in net.geoms if g.geom_type == "Polygon"], reverse=True)
        out["net_largest_piece_acres"] = round(pieces[0], 2)
    out["net_rings"] = _rings_of(_apply(net.simplify(SIMPLIFY_M), inv))
    out["excluded_rings"] = _rings_of(_apply(excluded.simplify(SIMPLIFY_M), inv)) if excluded is not None and not excluded.is_empty else []

    # ---- estimated usable acreage, by constraint class and by project ----
    # The hard/conditional split is what stops "net developable" from reading as
    # a prohibition. Every figure below is a union, so overlapping constraints
    # are never counted twice, and each profile states which conditional
    # constraints IT treats as unusable rather than one number pretending to
    # suit every project.
    def _union(keys):
        gs = [shapes[k] for k in keys if k in shapes]
        return unary_union(gs) if gs else None

    hard_keys = [k for k in shapes if CONSTRAINT_CLASS.get(k, ("conditional",))[0] == "hard"]
    cond_keys = [k for k in shapes if CONSTRAINT_CLASS.get(k, ("conditional",))[0] == "conditional"]
    hard_u = _union(hard_keys)
    cond_u = _union(cond_keys)
    both = unary_union([g for g in (hard_u, cond_u) if g is not None]) if (hard_u or cond_u) else None
    out["constraint_classes"] = {"hard": sorted(hard_keys), "conditional": sorted(cond_keys)}
    out["hard_excluded_acres"] = round(_acres(hard_u), 2) if hard_u is not None else 0.0
    # conditional acreage BEYOND the hard exclusions, so the two never double count
    out["conditional_acres"] = round(_acres(cond_u.difference(hard_u)) if (cond_u is not None and hard_u is not None)
                                     else (_acres(cond_u) if cond_u is not None else 0.0), 2)
    out["combined_constraint_acres"] = round(_acres(both), 2) if both is not None else 0.0
    out["unconstrained_acres"] = round(gross - (_acres(both) if both is not None else 0.0), 2)

    usable = {}
    for name, (keys, why) in PROFILES.items():
        take_out = [k for k in hard_keys] + [k for k in cond_keys if k in keys]
        u = _union(take_out)
        rem = parcel.difference(u) if u is not None else parcel
        pieces = sorted([g.area / SQM_PER_ACRE for g in getattr(rem, "geoms", [rem])
                         if g.geom_type == "Polygon"], reverse=True)
        usable[name] = {
            "estimated_usable_acres": round(rem.area / SQM_PER_ACRE, 2),
            "excluded_acres": round(gross - rem.area / SQM_PER_ACRE, 2),
            "largest_contiguous_acres": round(pieces[0], 2) if pieces else 0.0,
            "pieces": len(pieces),
            "treated_as_unusable": sorted(set(take_out)),
            "conditional_kept": sorted(k for k in cond_keys if k not in keys),
            "basis": why,
        }
    out["usable"] = usable
    out["usable_label"] = ("ESTIMATED USABLE ACREAGE under the stated screening assumptions — not surveyed acreage, "
                           "not an engineering determination, and not an approval. A conditional constraint is a "
                           "permit, a cost or a design change, not a prohibition; the profile says which ones that "
                           "project treats as unusable.")
    out["thresholds"] = {"steep_grade_pct": STEEP_PCT, "dem_resolution_m": DEM_RES_M,
                         "simplify_m": SIMPLIFY_M,
                         "note": "thresholds are screening choices recorded here so a different one can be argued"}
    out["calculated"] = _dt.date.today().isoformat()
    # A recorded restriction with no mapped location is NOT drawn and NOT
    # subtracted. It stays visible as unresolved so it is neither lost nor
    # placed somewhere the document does not support.
    out.setdefault("unresolved_restrictions", [])

    out["roll_acres"] = roll_acres
    out["basis"] = "measured on the district's outline (TxGIO StratMap) in a local azimuthal equidistant projection"
    out["notes"] = ["Not a survey, a delineation, a flood study or a title search: the outline is the district's drawing, the wetlands are an inventory, the flood zones are FEMA's map, "
                    "the easement widths are typical grants, and the recorded instruments govern.",
                    "Net developable acres subtracts the floodway, the 1% floodplain, mapped wetlands, ground over 15% and the corridors; it does not subtract setbacks, detention, "
                    "internal roads or a buffer a jurisdiction may require — the pad generator and the site concept take those."]
    return out


def _road_name(sysname: str, name: str) -> str:
    n = str(name or "")
    for pref in ("IH", "US", "SH", "FM", "RM", "SL", "SS", "BI", "BU", "BS", "BF", "PR", "UA"):
        if n.startswith(pref) and n[len(pref):].isdigit():
            return f"{pref} {int(n[len(pref):])}"
    return n or sysname


# --------------------------------------------------------------------- cache --

def paths(county: str, apn: str, root: str | None = None) -> str:
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in apn)
    return os.path.join(root or GEOM_DIR, county, f"{safe}.json")


def cached(county: str, apn: str, root: str | None = None) -> dict | None:
    p = paths(county, apn, root)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


# Which constraints actually FORBID a building pad, and which are a permit, a
# cost or a design change. Treating every mapped floodplain and wetland as a
# prohibition understates usable land badly — a 1% floodplain is buildable with
# fill, a CLOMR and elevation above base flood, and an NWI polygon is an
# inventory drawn from imagery, not a jurisdictional determination. Exactly one
# thing FEMA maps comes close to a ban, and it is the floodway.
CONSTRAINT_CLASS = {
    "floodway": ("hard", "44 CFR 60.3(d) forbids encroachment that raises the base flood elevation; "
                         "a pad here needs a no-rise certification that fill generally cannot support"),
    "sfha": ("conditional", "buildable with fill, a CLOMR/LOMR and finished floor above base flood — a cost and a "
                            "permit, not a prohibition"),
    "x500": ("conditional", "freeboard and lender insurance, not a restriction on building"),
    # FEMA's estimate where it has no digital map: neither class, so no figure counts it
    "ble1": ("estimate", "an approximate study where FEMA has no digital map, not a regulatory floodplain: no permit or "
                         "insurance requirement follows from it, though its model floods this ground in the 1% storm"),
    "ble02": ("estimate", "an approximate study of the 0.2% flood where FEMA has no digital map"),
    "wetlands": ("conditional", "the inventory is drawn from imagery; a delineation may find no jurisdictional "
                                "wetland, and a Section 404 permit can authorise fill"),
    "steep": ("conditional", "gradeable at a cost; the grade threshold is a screening choice, not a rule"),
    "transmission": ("conditional", "a typical easement width, not the recorded grant — the instrument governs, and "
                                    "many grants permit access, parking and laydown while excluding structures"),
    "pipelines": ("conditional", "a typical easement width, not the recorded grant — the instrument governs"),
}

# What a given project treats as unusable among the CONDITIONAL constraints.
# Hard exclusions come out for every profile; these are the project's call.
PROFILES = {
    "screening_default": (("sfha", "wetlands", "steep", "transmission", "pipelines"),
                          "the cautious screen: every conditional constraint treated as unusable"),
    "data_center": (("sfha", "wetlands", "steep", "transmission", "pipelines"),
                    "a hyperscale pad does not sit in a mapped floodplain or a wetland and wants flat ground"),
    "industrial": (("sfha", "wetlands", "transmission", "pipelines"),
                   "grading is in the budget; floodplain and wetlands are not"),
    "solar": (("wetlands", "transmission", "pipelines"),
              "panels tolerate slope and are routinely built on floodplain ground; racking does not sit in a wetland "
              "or under a transmission line"),
}


def measure(county: str, apn: str, rec: dict | None = None, root: str | None = None, cad_dir: str | None = None,
            o: dict | None = None) -> dict | None:
    """Measure the parcel on its cached outline; cache the answer when every
    layer answered. None when no outline is held."""
    o = o or outline.cached(county, apn)
    if not o or not o.get("rings"):
        return None
    hit = cached(county, apn, root)
    # A complete measurement is kept. An incomplete one is asked again on the next
    # look when a SERVICE did not answer (that can change in a minute), but when the
    # only gaps are layers this host does not hold at all (the wetlands inventory, a
    # county's grid or road cache) asking again cannot help, and on a large ranch it
    # costs minutes of FEMA, 3DEP and RRC reads on every look; that measurement is
    # reused for the day it was taken, still listing what it did not measure.
    if hit and (hit.get("complete") or (hit.get("measured") == time.strftime("%Y-%m-%d") and host_absent_only(hit))):
        return hit
    rings = o["rings"]
    x0, y0, x1, y1 = outline.bbox(rings)
    pad = 0.001
    bb = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    lon0, lat0 = (x0 + x1) / 2, (y0 + y1) / 2
    dem_pad = DEM_PAD_M / 111_000.0
    fp = o.get("footprints") or outline.footprints_inside(rings)
    fl = flood_polys(bb)
    g = analyse(rings, lon0, lat0, flood=fl, ble=() if all_mapped(fl, rings) else ble_polys(bb, county, cad_dir),
                wetlands=wetland_polys(bb),
                slope=slope_grid((x0 - dem_pad, y0 - dem_pad, x1 + dem_pad, y1 + dem_pad), os.path.join(root or GEOM_DIR, ".dem")),
                lines=grid_lines(county, cad_dir), pipes=pipelines(bb), roads=road_lines(county, bb, cad_dir), footprints=fp,
                roll_acres=(rec or {}).get("parcel.gross_acres"))
    if g.get("why_none"):
        return g
    g["county"] = county; g["apn"] = apn; g["measured"] = time.strftime("%Y-%m-%d"); g["outline_fetched"] = o.get("fetched")
    g["complete"] = not g["unmeasured"]
    if g["complete"] or host_absent_only(g):
        p = paths(county, apn, root)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(g, fh)
        os.replace(p + ".tmp", p)
    return g


HOST_ABSENT = ("not on this host", "no grid cache", "no road cache")
# A layer its source never drew here: asking again the same day finds the same gap.
SOURCE_ABSENT = ("no digital flood map",)


def host_absent_only(g: dict) -> bool:
    """True when every unmeasured layer is one this host does not hold, or one
    its source never mapped here (pure)."""
    u = g.get("unmeasured") or []
    return bool(u) and all(any(k in x for k in HOST_ABSENT + SOURCE_ABSENT) for x in u)


# --------------------------------------------------------------------- words --

def summary(g: dict) -> dict:
    """The site payload's block: everything but the rings. One cache serves every customer of a portal, so of the day
    on which somebody's look filled it only the month is told: how old the maps are that it was measured against."""
    out = {k: v for k, v in g.items() if k not in ("net_rings", "excluded_rings", "outline_fetched")}
    out.update({k: str(g[k])[:7] for k in ("measured", "calculated") if g.get(k)})
    out["constraints"] = [{k: v for k, v in c.items() if k != "rings"} for c in g.get("constraints") or []]
    out["crossings"] = [{k: v for k, v in c.items() if k != "path"} for c in g.get("crossings") or []]
    out["frontage"] = [{k: v for k, v in f.items() if k != "lines"} for f in g.get("frontage") or []]
    return out


def facts(g: dict) -> list[str]:
    """What the measurement says, in the engine's voice."""
    if not g or g.get("why_none"):
        return []
    out = []
    gross = g.get("gross_acres") or 0
    net = g.get("net_developable_acres")
    taken = [c for c in g.get("constraints") or [] if c.get("excluded") and c.get("acres")]
    if net is not None:
        what = ", ".join(f"{c['label'].lower()} {c['acres']:,.1f}" for c in taken) or "nothing mapped against it"
        line = f"net developable {net:,.1f} of {gross:,.1f} acres on the outline itself ({g.get('net_share', 0) * 100:.0f}%) — taken out: {what}"
        if g.get("net_pieces", 1) > 1:
            line += f"; the developable ground is in {g['net_pieces']} pieces, the largest {g.get('net_largest_piece_acres', 0):,.1f} acres"
        out.append(line)
    # The split that stops "net developable" reading as a prohibition. One line,
    # because the difference between the cautious screen and what a project can
    # actually use is often the biggest number on the page.
    u = g.get("usable") or {}
    if u:
        hard = g.get("hard_excluded_acres") or 0
        cond = g.get("conditional_acres") or 0
        # the conditional union counts the 0.2% zone, which the screen keeps: say so, so the two figures reconcile
        kept = cond - max(0.0, (g.get("excluded_acres") or 0) - hard)
        both = (f" (the screen's {cond - kept:,.1f} and {kept:,.1f} in the 0.2% zone alone, which the screen keeps)"
                if kept >= 0.05 and "x500" in (g.get("constraint_classes") or {}).get("conditional", []) else "")
        out.append(f"of the {gross:,.1f} acres, {hard:,.1f} are HARD exclusion (the regulatory floodway — 44 CFR 60.3(d)) and "
                   f"{cond:,.1f} more carry a CONDITIONAL constraint{both}: a permit, a cost or a design change, not a ban. "
                   f"{g.get('unconstrained_acres', 0):,.1f} acres carry no mapped constraint at all")
        alt = [(n, v) for n, v in u.items() if n != "screening_default"]
        if alt:
            best = max(alt, key=lambda kv: kv[1]["estimated_usable_acres"])
            out.append("estimated usable acreage by project: "
                       + "; ".join(f"{n.replace('_', ' ')} {v['estimated_usable_acres']:,.1f} ac "
                                   f"(largest contiguous {v['largest_contiguous_acres']:,.1f})"
                                   for n, v in sorted(u.items(), key=lambda kv: -kv[1]["estimated_usable_acres"]))
                       # Name only what this profile keeps that the CAUTIOUS SCREEN takes out.
                       # The 0.2% zone is kept by every profile, so listing it as a reason one
                       # profile does better than another would be noise.
                       + f" — {best[0].replace('_', ' ')} reaches {best[1]['estimated_usable_acres']:,.1f} because it keeps "
                       + (", ".join(sorted(set(u["screening_default"]["treated_as_unusable"])
                                           - set(best[1]["treated_as_unusable"]))) or "nothing the cautious screen takes out")
                       + ". ESTIMATED under the stated screening assumptions: not surveyed acreage, not an engineering "
                         "determination and not an approval")
    if g.get("unresolved_restrictions"):
        out.append(f"{len(g['unresolved_restrictions'])} recorded restriction(s) have no mapped location and are NOT "
                   "subtracted from any figure above — they stay unresolved until an instrument places them")
    x500 = next((c for c in g.get("constraints") or [] if c["key"] == "x500"), None)
    if x500 and x500.get("acres"):
        out.append(f"{x500['acres']:,.1f} acres more in the 0.2% zone — freeboard and a lender's insurance, not a ban")
    bl = g.get("ble")
    if bl:
        unm = 1 - (g.get("flood_mapped_share") or 0)
        where = "here" if unm >= 0.995 else f"over {unm * 100:.0f}% of the tract"
        if not bl.get("studies"):
            out.append(f"FEMA has no digital flood map {where}, and no Base Level Engineering study with its data available "
                       "covers that ground either")
        else:
            cons = {c["key"]: c for c in g.get("constraints") or []}
            b1 = (cons.get("ble1") or {}).get("acres") or 0
            b2 = (cons.get("ble02") or {}).get("acres") or 0
            if b1 or b2:
                est = (f"puts {b1:,.1f} acres of the tract in its estimated 1% annual chance floodplain" if b1
                       else "puts none of the tract in its estimated 1% annual chance floodplain")
                est += (f" and {b2:,.1f} {'more' if b1 else 'acres'} in the 0.2%" if b2 else "")
            else:
                est = ("puts none of the tract in its estimated 1% or 0.2% floodplain — a draw its models do not carry reads "
                       "as outside it")
            part = (f", whose studies cover {bl['modeled_share'] * 100:.0f}% of that ground,"
                    if (bl.get("modeled_share") or 0) < 0.995 else "")
            out.append(f"FEMA has no digital flood map {where}; its Base Level Engineering estimate ({'; '.join(bl['studies'])}){part} "
                       f"{est} — an approximate study, not a regulatory map: no insurance requirement, floodway or permit "
                       "follows from it, and nothing above is taken out for it")
    sl = g.get("slope") or {}
    if sl.get("cells"):
        out.append(f"grade on the tract: mean {sl['mean_pct']:.1f}%, p90 {sl['p90_pct']:.1f}%; {sl['over_8_acres']:,.1f} acres over 8% and {sl['over_15_acres']:,.1f} over 15% (3DEP at {sl['res_m']:.0f} m)")
    for c in g.get("crossings") or []:
        if c["kind"] == "transmission":
            out.append(f"a {c.get('kv') or '—'} kV line crosses the tract for {c['crossing_m'] * FT_PER_M:,.0f} ft ({c.get('owner') or 'HIFLD'}); about {c['row_acres']:,.1f} acres at a {c['row_m'] * FT_PER_M:.0f} ft easement")
        else:
            out.append(f"a {c.get('commodity') or 'pipeline'} line ({c.get('operator') or 'RRC'}{', ' + str(c['diameter_in']) + ' in' if c.get('diameter_in') else ''}) crosses for {c['crossing_m'] * FT_PER_M:,.0f} ft; about {c['row_acres']:,.1f} acres at a 50 ft easement")
    fr = g.get("frontage") or []
    if g.get("frontage_m") is not None:
        if fr:
            out.append("road frontage " + ", ".join(f"{f['ft']:,} ft on {f['name']}" for f in fr) + f" — {g.get('frontage_share', 0) * 100:.0f}% of the boundary runs beside a mapped road (centreline within {ROAD_NEAR_M:.0f} m; not a survey of access)")
        else:
            out.append("no mapped road runs along the boundary — access is by easement or a private drive; the survey settles it")
    st = g.get("structures")
    if st:
        if st.get("count"):
            out.append(f"{st['count']:,} mapped footprint{'s' if st['count'] != 1 else ''} inside the outline, {st['acres']:,.2f} acres of roof (Overture) — not subtracted from the net; a plan around them or a demolition line")
    if g.get("unmeasured"):
        out.append("not measured on this look: " + "; ".join(g["unmeasured"]) + " — nothing subtracted for it")
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="measure a parcel on its cached outline")
    ap.add_argument("county"); ap.add_argument("apn")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    if a.refresh:
        p = paths(a.county, a.apn)
        if os.path.exists(p):
            os.remove(p)
    t0 = time.time()
    g = measure(a.county, a.apn)
    if not g:
        print("no outline cached — open the site page first"); sys.exit(1)
    print(json.dumps(summary(g), indent=1)[:3000])
    for f in facts(g):
        print(" -", f)
    print(f"{time.time() - t0:.1f}s")

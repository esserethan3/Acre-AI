#!/usr/bin/env python3
"""
assembly — the Parcel Assembly Engine.

    "Build me a contiguous 400–700 acre site within 5 miles of this substation."

The index holds every parcel's centroid, acreage and engine fields but no
outline, so contiguity is read live: TxGIO's most-recent StratMap parcel
service answers an envelope with every polygon inside it (2,000 at a time;
the search box is tiled finer wherever that cap is hit). The polygons are
matched to the index by county and account, buffered a few metres and
tested for touching — a county road between two tracts is not contiguity
but is said as "across a road" when the gap is under ROAD_GAP_M — and the
touching graph is grown from every worthwhile seed into assemblages that
land in the acreage window. Each assemblage is scored on how well it fits
the window, how many tracts and owners it takes (the owner count comes
from the service's owner field hashed with a per-process salt and never
written anywhere), road frontage, flood and floodway share, slope, what is
built on it, power distance and compactness; the best distinct ones come
back with their union outline, the parcels they take and the issues a
buyer would raise. A parcel the service has no polygon for stands in as a
circle of its own area and the assemblage says it is approximate there.

Everything here is a screen: the outlines are the districts' drawings,
the flood and slope shares are the passes' centroid reads weighted by
acreage, and "owners" is a count of distinct names on the roll, not a
title search.
"""
from __future__ import annotations
import functools, glob, hashlib, json, math, os, re, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "platform", "portal"))

MI = 1609.344
SQM_PER_ACRE = 4046.8564224
TOUCH_M, ROAD_GAP_M = 4.0, 45.0
MIN_PARCEL_ACRES, MAX_PARCELS, TOP = 5.0, 12, 10
FIELDS = ["county", "apn", "location.lon", "location.lat", "parcel.gross_acres", "parcel.sfha_fraction", "parcel.floodway_fraction",
          "parcel.dem_slope_pct", "parcel.avg_slope_pct", "parcel.wetland_m", "parcel.wetlands_500m", "parcel.nearest_road_m", "parcel.nearest_road",
          "parcel.nearest_road_sys", "parcel.highway_m", "parcel.interchange_m", "parcel.grid_hv_m", "parcel.grid_hv_kv", "parcel.substation_m",
          "parcel.substation_name", "parcel.bldg_count", "parcel.bldg_footprint_m2", "parcel.protected_area_kind", "parcel.in_city", "parcel.etj_of",
          "parcel.land_value", "parcel.special_appraisal", "parcel.rollback_est", "ownership.tenure_min_years", "ownership.owner_is_entity",
          "parcel.water_ccn", "parcel.sewer_ccn", "parcel.pipeline_m", "parcel.critical_habitat", "parcel.tree_pct", "parcel.homestead", "parcel.tax_exempt"]
CELLS_DIR = os.environ.get("ACRE_OUTLINES") or os.path.join(ROOT, "cad_local", "outlines")


@functools.lru_cache(maxsize=1)
def _salt() -> bytes:
    """A secret kept on this box (cad_local, never in git) that keys the
    owner hashes, so a cached cell can still count owners in a later run
    while the names themselves are never written. Made when the first
    name is hashed: loading the module writes nothing."""
    p = os.path.join(CELLS_DIR, ".owner_salt")
    try:
        with open(p, "rb") as fh:
            b = fh.read()
        if len(b) >= 16:
            return b
    except OSError:
        pass
    b = os.urandom(32)
    try:
        os.makedirs(CELLS_DIR, exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(b)
    except OSError:
        pass
    return b


# ------------------------------------------------------------- the ask ---
def parse_request(text: str) -> dict:
    """The sentence as parameters: the acreage window, the radius, the place."""
    t = " " + (text or "").lower().replace("–", "-").replace("—", "-") + " "
    out: dict = {"acres_min": None, "acres_max": None, "radius_mi": None, "substation": None, "understood": []}
    m = re.search(r"(\d[\d,]*)\s*(?:-|to|and)\s*(\d[\d,]*)\s*(?:acres?|ac\b)", t)
    if m:
        out["acres_min"], out["acres_max"] = float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))
        out["understood"].append(f"{out['acres_min']:,.0f}–{out['acres_max']:,.0f} acres")
    else:
        m = re.search(r"(\d[\d,]*)\s*\+?\s*(?:acres?|ac\b)", t)
        if m:
            a = float(m.group(1).replace(",", "")); out["acres_min"], out["acres_max"] = a, a * 1.5
            out["understood"].append(f"{a:,.0f}–{a * 1.5:,.0f} acres (the ask plus half)")
    m = re.search(r"within\s*(\d+(?:\.\d+)?)\s*(?:mi(?:les?)?)\s*of\s+(?:the\s+)?([a-z0-9 .'&-]+?)(?:\s+substation)?(?:[,.]|$| for| with| that)", t)
    if m:
        out["radius_mi"] = float(m.group(1)); out["substation"] = re.sub(r"\s+substation$", "", m.group(2).strip())
        out["understood"].append(f"within {out['radius_mi']:g} miles of {out['substation'].title()}")
    return out


def substations(cad_dir: str | None = None) -> dict:
    """name -> [(lon, lat, county)] from the grid pass's county caches (HIFLD)."""
    cad_dir = cad_dir or os.path.join(ROOT, "cad_local")
    out: dict = {}
    for p in glob.glob(os.path.join(cad_dir, ".grid_*.json")):
        county = os.path.basename(p)[6:-5]
        try:
            with open(p, encoding="utf-8") as fh:
                subs = json.load(fh).get("subs") or []
        except (OSError, ValueError):
            continue
        for s in subs:
            a, g = s.get("attributes") or {}, s.get("geometry") or {}
            name = str(a.get("NAME") or "").strip().upper()
            if not name or g.get("x") is None:
                continue
            key = (name, round(float(g["x"]), 4), round(float(g["y"]), 4))
            out.setdefault(name, [])
            if not any((round(x, 4), round(y, 4)) == key[1:] for x, y, _ in out[name]):
                out[name].append((float(g["x"]), float(g["y"]), county))
    return out


def find_substation(name: str, table: dict, county: str | None = None) -> tuple | None:
    key = re.sub(r"\s+", " ", str(name or "")).strip().upper()
    hits = table.get(key) or table.get(key.replace(" SUBSTATION", "")) or []
    if not hits:
        cands = [k for k in table if key and key in k]
        hits = [h for k in cands[:5] for h in table[k]]
    if county:
        pref = [h for h in hits if h[2].lower() == county.lower()]
        hits = pref or hits
    return hits[0] if hits else None


# ------------------------------------------------------- candidates ------
def candidates(con, lon: float, lat: float, radius_m: float, min_parcel_acres: float = MIN_PARCEL_ACRES) -> list[dict]:
    """Every parcel of min_parcel_acres or more within the radius, from the
    index's `parcels` view, with the fields the engine reads."""
    ky = 110540.0; kx = 111320.0 * math.cos(math.radians(lat))
    dx, dy = radius_m / kx, radius_m / ky
    have = {r[0] for r in con.execute("describe parcels").fetchall()}
    cols = [f for f in FIELDS if f in have]
    sql = ("select " + ", ".join(f'"{c}"' for c in cols) + " from parcels where \"location.lon\" between ? and ? and \"location.lat\" between ? and ? "
           "and \"parcel.gross_acres\" >= ?")
    rows = con.execute(sql, (lon - dx, lon + dx, lat - dy, lat + dy, min_parcel_acres)).fetchall()
    out = []
    for row in rows:
        r = {c: v for c, v in zip(cols, row) if v is not None}
        d = math.hypot((r["location.lon"] - lon) * kx, (r["location.lat"] - lat) * ky)
        if d <= radius_m and r.get("parcel.protected_area_kind") != "fee":
            r["_dist_m"] = d
            out.append(r)
    return out


def _digits(s) -> str:
    return re.sub(r"[^0-9]", "", str(s or ""))


def owner_key(name) -> str:
    """A per-process hash of the normalised owner name: enough to count
    distinct owners inside one answer, useless to anyone afterwards."""
    n = re.sub(r"[^A-Z0-9 ]", " ", str(name or "").upper())
    n = re.sub(r"\b(ET ?UX|ET ?AL|ET ?VIR|TRUSTEE|TRUST|LLC|LP|LTD|INC|CO)\b", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    if not n:
        return ""
    return hashlib.blake2b(n.encode(), key=_salt(), digest_size=8).hexdigest()


CELL_DEG, MAX_CELLS = 0.02, 80


def polygons_for(bbox: tuple, points: list | None = None, cell: float = CELL_DEG, max_cells: int = MAX_CELLS) -> list[dict]:
    """{'county','prop_id','rings','owner'} for the parcels the
    service holds in the box — the owner is a salted hash, nothing else of
    the record survives. The box is walked in cells of `cell` degrees
    (about 2 km) and only the cells that hold a candidate's centroid are
    asked, each tiled finer where the service's cap is hit; a cell the
    service will not answer is skipped and its parcels stand in as circles."""
    import outline
    x0, y0, x1, y1 = bbox
    cells = []
    if points:
        seen = set()
        for lon, lat in points:
            k = (math.floor((lon - x0) / cell), math.floor((lat - y0) / cell))
            if k not in seen:
                seen.add(k); cells.append((x0 + k[0] * cell, y0 + k[1] * cell, x0 + (k[0] + 1) * cell, y0 + (k[1] + 1) * cell))
    else:
        cells.append(bbox)
    out, seen_obj = [], set()
    cdir = os.path.join(CELLS_DIR, "cells")
    for i, (cx0, cy0, cx1, cy1) in enumerate(cells[:max_cells]):
        cpath = os.path.join(cdir, f"{cx0:.4f}_{cy0:.4f}_{cell:.4f}.json")
        items = None
        if os.path.exists(cpath):
            try:
                with open(cpath, encoding="utf-8") as fh:
                    items = json.load(fh)
            except (OSError, ValueError):
                items = None
        if items is None:
            try:
                res = outline.polygons_in(cx0, cy0, cx1, cy1)
            except Exception:                               # noqa: BLE001 — said in the answer as circles, never an error page
                continue
            items = []
            for r in res:
                a = r.get("attributes") or {}; rings = (r.get("geometry") or {}).get("rings") or []
                if not rings:
                    continue
                items.append({"oid": a.get("objectid"), "county": str(a.get("COUNTY") or "").strip().upper(), "prop_id": _digits(a.get("PROP_ID")),
                              "owner": owner_key(a.get("OWNER_NAME")), "rings": rings})
            try:
                os.makedirs(cdir, exist_ok=True)
                tmp = cpath + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(items, fh)
                os.replace(tmp, cpath)
            except OSError:
                pass
            time.sleep(0.15)
        for it in items:
            if it["oid"] in seen_obj:
                continue
            seen_obj.add(it["oid"])
            out.append(it)
    return out


# --------------------------------------------------------- geometry ------
def _proj(lon0: float, lat0: float):
    from pyproj import Transformer
    return Transformer.from_crs("EPSG:4326", f"+proj=aeqd +lat_0={lat0} +lon_0={lon0} +datum=WGS84 +units=m", always_xy=True)


def build(cands: list[dict], polys: list[dict], lon0: float, lat0: float) -> tuple[list[dict], dict]:
    """Attach a projected shapely polygon to every candidate (the service's
    outline where one matches by county and account, else a circle of the
    parcel's area, flagged) and return the touching graph."""
    import outline
    from shapely.geometry import Point, Polygon
    from shapely.strtree import STRtree
    from shapely.ops import unary_union
    tr = _proj(lon0, lat0)
    by_key: dict = {}
    for p in polys:
        by_key.setdefault((p["county"], p["prop_id"]), p)
    # the spatial fallback: a candidate whose account is written differently on the 2025 layer takes the polygon its centroid falls in
    ptree = None
    if polys:
        try:
            pshapes = [Polygon(p["rings"][0]) if len(p["rings"][0]) >= 4 else None for p in polys]
            valid = [(i, g) for i, g in enumerate(pshapes) if g is not None and not g.is_empty]
            ptree = (STRtree([g for _, g in valid]), [i for i, _ in valid])
        except Exception:
            ptree = None
    for c in cands:
        key = (str(c.get("county") or "").upper(), _digits(c.get("apn")))
        p = by_key.get(key)
        ac = float(c.get("parcel.gross_acres") or 0.0)
        if p is None and ptree is not None:
            pt = Point(c["location.lon"], c["location.lat"])
            for k in ptree[0].query(pt):
                cand = polys[ptree[1][int(k)]]
                if Polygon(cand["rings"][0]).contains(pt):
                    ga = outline.drawn_acres(cand["rings"])                 # (the service files another unit in places)
                    if ga is None or ac <= 0 or 0.5 <= ga / ac <= 2.0:      # the polygon under the centroid, unless its size says it is a different tract
                        p = cand
                    break
        if p:
            rings = []
            for ring in p["rings"]:
                xs, ys = tr.transform([q[0] for q in ring], [q[1] for q in ring])
                rings.append(list(zip(xs, ys)))
            try:
                geom = unary_union([Polygon(r) for r in rings if len(r) >= 4]).buffer(0)
            except Exception:
                geom = None
            if geom is not None and not geom.is_empty:
                c["_geom"], c["_approx"], c["_owner"] = geom, False, p["owner"]
                continue
        x, y = tr.transform(c["location.lon"], c["location.lat"])
        c["_geom"] = Point(x, y).buffer(max(15.0, math.sqrt(max(ac, 0.1) * SQM_PER_ACRE / math.pi)))
        c["_approx"], c["_owner"] = True, ""
    geoms = [c["_geom"] for c in cands]
    tree = STRtree(geoms)
    adj: dict = {i: {} for i in range(len(cands))}
    for i, g in enumerate(geoms):
        for j in tree.query(g.buffer(ROAD_GAP_M)):
            j = int(j)
            if j == i:
                continue
            d = g.distance(geoms[j])
            if d <= TOUCH_M:
                adj[i][j] = "touch"
            elif d <= ROAD_GAP_M:
                adj[i][j] = "road"
    return cands, adj


# ------------------------------------------------------------ growth -----
def _num(v):
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) else None


def parcel_quality(c: dict) -> float:
    """What a parcel brings to an assemblage per acre: flood, floodway, built
    cover, wetland at the centroid and steep ground all cost."""
    q = 1.0
    q -= 0.6 * min(1.0, _num(c.get("parcel.sfha_fraction")) or 0.0)
    q -= 0.8 * min(1.0, _num(c.get("parcel.floodway_fraction")) or 0.0)
    if (_num(c.get("parcel.wetland_m")) or 1.0) == 0.0:
        q -= 0.3
    slope = _num(c.get("parcel.dem_slope_pct"))
    if slope is not None and slope > 5:
        q -= min(0.4, (slope - 5.0) / 25.0)
    bfp = _num(c.get("parcel.bldg_footprint_m2")) or 0.0
    if bfp >= 1000:
        q -= 0.3
    if str(c.get("parcel.in_city") or "NONE").upper() not in ("NONE", "NULL", ""):
        q -= 0.1
    return max(0.0, q)


def grow(cands: list[dict], adj: dict, lo: float, hi: float, max_parcels: int = MAX_PARCELS) -> list[frozenset]:
    """Assemblages grown greedily from every seed: at each step the touching
    neighbour with the best acres × quality lands, a road-gap neighbour only
    when nothing touches, until the window is reached; a set that overshoots
    the ceiling is kept when the ceiling was crossed by the last parcel and
    the total is under 115% of it."""
    acres = [float(c.get("parcel.gross_acres") or 0.0) for c in cands]
    qual = [parcel_quality(c) for c in cands]
    order = sorted(range(len(cands)), key=lambda i: -acres[i] * (0.5 + qual[i]))
    found: dict = {}
    for seed in order:
        if acres[seed] > hi * 1.15:
            continue
        members = [seed]; total = acres[seed]; roads = 0
        while total < lo and len(members) < max_parcels:
            best, bkind, bval = None, None, -1.0
            for m in members:
                for n, kind in adj[m].items():
                    if n in members:
                        continue
                    if total + acres[n] > hi * 1.15:
                        continue
                    val = acres[n] * (0.5 + qual[n]) * (1.0 if kind == "touch" else 0.35)
                    if val > bval:
                        best, bkind, bval = n, kind, val
            if best is None:
                break
            members.append(best); total += acres[best]; roads += (bkind == "road")
        if lo <= total <= hi * 1.15:
            key = frozenset(members)
            if key not in found:
                found[key] = True
    return list(found)


def assess(members, cands: list[dict], adj: dict, lo: float, hi: float, lon0: float, lat0: float) -> dict:
    """One assemblage's facts, issues and score."""
    from shapely.ops import unary_union
    from pyproj import Transformer
    ms = sorted(members, key=lambda i: -float(cands[i].get("parcel.gross_acres") or 0.0))
    recs = [cands[i] for i in ms]
    acres = [float(c.get("parcel.gross_acres") or 0.0) for c in recs]; total = sum(acres)
    wa = lambda field: (sum((_num(c.get(field)) or 0.0) * a for c, a in zip(recs, acres)) / total) if total else 0.0
    flood, fw = wa("parcel.sfha_fraction"), wa("parcel.floodway_fraction")
    slope = wa("parcel.dem_slope_pct")
    built = sum((_num(c.get("parcel.bldg_footprint_m2")) or 0.0) for c in recs) * 10.7639
    owners = {c.get("_owner") for c in recs if c.get("_owner")}
    unknown_owner = sum(1 for c in recs if not c.get("_owner"))
    n_owners = len(owners) + unknown_owner
    # a road at the line: the mapped road is nearer the centroid than the tract's own radius, so it touches or crosses the tract
    frontage = [c for c, a in zip(recs, acres) if (_num(c.get("parcel.nearest_road_m")) or 9e9) <= math.sqrt(max(a, 0.1) * SQM_PER_ACRE / math.pi) + 30.0]
    roads_between = sum(1 for a in ms for b in ms if a < b and adj[a].get(b) == "road" and not any(adj[a].get(x) == "touch" and adj[x].get(b) == "touch" for x in ms))
    approx = sum(1 for c in recs if c.get("_approx"))
    geom = unary_union([c["_geom"] for c in recs])
    hull = geom.convex_hull.area or 1.0
    compact = min(1.0, geom.area / hull)
    sub_m = min((_num(c.get("parcel.substation_m")) or 9e9) for c in recs); hv_m = min((_num(c.get("parcel.grid_hv_m")) or 9e9) for c in recs)
    hv_kv = max((_num(c.get("parcel.grid_hv_kv")) or 0.0) for c in recs)
    # the score
    fit = 1.0 if lo <= total <= hi else max(0.0, 1.0 - (total - hi) / (0.15 * hi))
    complexity = min(1.0, (n_owners - 1) * 0.18 + (len(recs) - 1) * 0.05 + roads_between * 0.15)
    front = min(1.0, len(frontage) / 2.0)
    power = 1.0 if sub_m <= 3 * MI else max(0.0, 1.0 - (sub_m - 3 * MI) / (12 * MI))
    score = 100.0 * (0.30 * fit + 0.20 * (1.0 - complexity) + 0.15 * (1.0 - min(1.0, 2.0 * flood + 3.0 * fw)) + 0.10 * front + 0.10 * power
                     + 0.10 * compact + 0.05 * (1.0 - min(1.0, built / 200000.0)))
    label = "low" if n_owners <= 1 and roads_between == 0 else "medium" if n_owners <= 3 and roads_between <= 1 else "high"
    issues, facts = [], []
    facts.append(f"{total:,.0f} acres in {len(recs)} tract{'s' if len(recs) != 1 else ''} from {n_owners} owner{'s' if n_owners != 1 else ''} on the roll" + (f" ({unknown_owner} unread)" if unknown_owner else ""))
    if roads_between:
        issues.append(f"{roads_between} road gap{'s' if roads_between != 1 else ''} inside the assemblage — a public road between tracts, crossed only with a permit or a bridge")
    if flood >= 0.05:
        issues.append(f"{flood:.0%} of the acreage in the 1% floodplain (area-weighted centroid reads)")
    if fw > 0:
        issues.append(f"{fw:.0%} regulatory floodway — no fill, no structures there")
    if any((_num(c.get("parcel.wetland_m")) or 1.0) == 0.0 for c in recs):
        issues.append("a tract's centroid sits in a mapped wetland (NWI) — a Section 404 delineation")
    if slope > 5:
        issues.append(f"mean grade {slope:.1f}% across the assemblage — cut and fill on the pads")
    if built >= 20000:
        issues.append(f"{built:,.0f} sq ft of mapped building footprint on the tracts (Overture) — occupied or built land inside the assemblage")
    if not frontage:
        issues.append("no tract has a mapped public road within its own radius of the centroid — access is a title question")
    else:
        facts.append(f"{len(frontage)} tract{'s' if len(frontage) != 1 else ''} with a public road at the line ({', '.join(sorted({c.get('parcel.nearest_road') or 'unnamed' for c in frontage}))})")
    if any(str(c.get("parcel.in_city") or "NONE").upper() not in ("NONE", "NULL", "") for c in recs):
        issues.append("part of the assemblage lies inside city limits — zoning applies there")
    if any(c.get("parcel.homestead") for c in recs):
        issues.append("a residence homestead among the tracts — an occupied home to buy")
    if any(c.get("parcel.tax_exempt") for c in recs):
        issues.append("a totally exempt account among the tracts — a church, a school or a government; ask whether it can sell")
    rb = sum((_num(c.get("parcel.rollback_est")) or 0.0) for c in recs)
    if rb:
        facts.append(f"open-space rollback exposure about ${rb:,.0f} across the tracts (estimated at today's values)")
    if hv_m < 9e9:
        facts.append(f"nearest transmission {hv_m / MI:.1f} mi ({hv_kv:,.0f} kV); nearest substation {sub_m / MI:.1f} mi" if sub_m < 9e9 else f"nearest transmission {hv_m / MI:.1f} mi ({hv_kv:,.0f} kV)")
    if approx:
        issues.append(f"{approx} tract{'s' if approx != 1 else ''} without a service polygon — drawn as a circle of its acreage; contiguity there is estimated")
    tenure = [(_num(c.get("ownership.tenure_min_years")) or 0.0) for c in recs]
    if tenure and min(tenure) >= 7:
        facts.append("every tract held seven years or more on the rolls compared")
    back = Transformer.from_crs(f"+proj=aeqd +lat_0={lat0} +lon_0={lon0} +datum=WGS84 +units=m", "EPSG:4326", always_xy=True)
    def to_ll(g):
        from shapely.ops import transform
        return transform(lambda x, y, z=None: back.transform(x, y), g)
    outline = to_ll(geom.simplify(2.0))
    cen = to_ll(geom.centroid)
    return {"acres": round(total, 1), "tracts": len(recs), "owners": n_owners, "complexity": label, "score": round(score, 1), "fit": round(fit, 2),
            "flood_pct": round(100 * flood, 1), "floodway_pct": round(100 * fw, 1), "slope_pct": round(slope, 1), "built_sqft": round(built),
            "frontage_tracts": len(frontage), "road_gaps": roads_between, "compactness": round(compact, 2), "substation_mi": round(sub_m / MI, 1) if sub_m < 9e9 else None,
            "hv_mi": round(hv_m / MI, 1) if hv_m < 9e9 else None, "hv_kv": hv_kv or None, "approximate": approx,
            "facts": facts, "issues": issues,
            "parcels": [{"county": c.get("county"), "apn": c.get("apn"), "acres": round(a, 1), "flood_pct": round(100 * (_num(c.get("parcel.sfha_fraction")) or 0.0)),
                         "road_m": _num(c.get("parcel.nearest_road_m")), "built_sqft": round((_num(c.get("parcel.bldg_footprint_m2")) or 0.0) * 10.7639),
                         "approximate": bool(c.get("_approx")), "lon": c.get("location.lon"), "lat": c.get("location.lat")} for c, a in zip(recs, acres)],
            "geometry": json.loads(json.dumps(outline.__geo_interface__)), "centroid": [cen.x, cen.y]}


def assemble(con, lon: float, lat: float, radius_mi: float, acres_min: float, acres_max: float, top: int = TOP,
             polygons=None, min_parcel_acres: float = MIN_PARCEL_ACRES, label: str = "") -> dict:
    """The whole thing: candidates, polygons, graph, growth, ranking."""
    t0 = time.time()
    radius_m = radius_mi * MI
    cands = candidates(con, lon, lat, radius_m, min_parcel_acres)
    if not cands:
        return {"assemblages": [], "candidates": 0, "polygons": 0, "note": "no parcels of that size inside the radius", "centre": [lon, lat], "radius_mi": radius_mi, "acres": [acres_min, acres_max]}
    ky = 110540.0; kx = 111320.0 * math.cos(math.radians(lat))
    bbox = (lon - radius_m / kx, lat - radius_m / ky, lon + radius_m / kx, lat + radius_m / ky)
    polys = polygons if polygons is not None else polygons_for(bbox, [(c["location.lon"], c["location.lat"]) for c in cands])
    cands, adj = build(cands, polys, lon, lat)
    sets = grow(cands, adj, acres_min, acres_max)
    out = [assess(s, cands, adj, acres_min, acres_max, lon, lat) for s in sets]
    out.sort(key=lambda a: (-a["score"], a["tracts"], -a["acres"]))
    # distinct answers: an assemblage that shares most of its acreage with a better one is a variation, not a second site
    kept: list = []; used: list = []
    acre_of = {i: float(c.get("parcel.gross_acres") or 0.0) for i, c in enumerate(cands)}
    shared = lambda s, u: sum(acre_of[i] for i in s & u) / max(1.0, sum(acre_of[i] for i in s | u))
    for a, s in sorted(zip(out, sets), key=lambda z: (-z[0]["score"], z[0]["tracts"])):
        if any(shared(s, u) >= 0.5 for u in used):
            continue
        kept.append(a); used.append(s)
        if len(kept) >= top:
            break
    for i, a in enumerate(kept, 1):
        a["rank"] = i
    matched = sum(1 for c in cands if not c.get("_approx"))
    return {"assemblages": kept, "candidates": len(cands), "polygons": matched, "grown": len(sets), "centre": [lon, lat], "radius_mi": radius_mi,
            "acres": [acres_min, acres_max], "label": label, "seconds": round(time.time() - t0, 1),
            "note": ("every candidate has the district's outline" if matched == len(cands) else
                     f"{len(cands) - matched} of {len(cands)} candidates have no polygon on TxGIO's layer and stand in as circles of their acreage")}


def connect(index_dir: str | None = None):
    import duckdb
    d = index_dir or os.path.join(ROOT, "cad_local", "index")
    con = duckdb.connect()
    con.execute(f"create view parcels as select * from read_parquet('{d}/*.parquet', union_by_name=true)")
    return con


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?", default="")
    ap.add_argument("--lon", type=float); ap.add_argument("--lat", type=float); ap.add_argument("--radius", type=float)
    ap.add_argument("--acres", help="lo-hi"); ap.add_argument("--substation"); ap.add_argument("--county"); ap.add_argument("--top", type=int, default=TOP)
    a = ap.parse_args()
    req = parse_request(a.text)
    lo, hi = (map(float, a.acres.split("-")) if a.acres else (req["acres_min"] or 400.0, req["acres_max"] or 700.0))
    radius = a.radius or req["radius_mi"] or 5.0
    lon, lat, label = a.lon, a.lat, ""
    name = a.substation or req["substation"]
    if lon is None and name:
        hit = find_substation(name, substations(), a.county)
        if not hit:
            raise SystemExit(f"no substation named {name!r} in the grid caches")
        lon, lat, label = hit[0], hit[1], f"{name.title()} substation ({hit[2]})"
    if lon is None:
        raise SystemExit("give --lon/--lat or a substation")
    r = assemble(connect(), lon, lat, radius, lo, hi, a.top, label=label)
    print(f"{r['candidates']} candidates, {r['polygons']} with outlines, {r.get('grown', 0)} grown, {len(r['assemblages'])} kept ({r.get('seconds')}s) — {r['note']}")
    for x in r["assemblages"]:
        print(f"#{x['rank']} {x['score']:5.1f}  {x['acres']:7,.0f} ac  {x['tracts']} tracts  {x['owners']} owners  {x['complexity']:6s}  flood {x['flood_pct']}%  frontage {x['frontage_tracts']}  built {x['built_sqft']:,} sq ft")
        for t in x["issues"]:
            print("      !", t)


if __name__ == "__main__":
    main()

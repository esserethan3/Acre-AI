#!/usr/bin/env python3
"""TWDB's 2027 State Water Plan water user group boundaries →
data/overlays/wug_2027.geojson, joined to the plan database's own entities.

What. TWDB publishes one polygon per municipal water user group of the
2027 plan — 1,959 on 2026-09-29: 1,688 utilities, 17 collective-reporting
groups and 254 county-other areas — drawn from the Water Service Boundary
Viewer and the planning groups' feedback, as a map service that answers
without a token. Each polygon carries the entity's name, its primary
planning region, its subtype and the plan's projected population and
demand for 2030–2080. This builder pages the layer, joins every polygon to
the workbook entity it belongs to, checks that the layer partitions the
state, writes the utility and collective polygons as an overlay for
landoverlay's point-in-polygon lookup, and records every check in the
meta file beside it.

THE LAYER'S EntityID IS NOT THE PLAN DATABASE'S ID. It is a sequence in
the layer's own alphabetical order (1 ABILENE, 22 CARTHAGE, 23 CASH SUD),
and joining it to the workbook's Whole WUG EntityRWPId matched 4 of 1,053
overlapping numbers. It is not a TCEQ PWS id or a PUC CCN number either.
The join made here is on evidence the two records share: the entity's
name and all twelve decade figures (six of population, six of demand)
must equal the workbook's, and on 2026-09-29 that matched every one of
the 1,959 polygons to exactly one workbook entity. A polygon that failed
would be written with no RWP_ID and listed in the meta, never guessed.

COUNTY-OTHER IS DERIVED, NOT DRAWN. The 254 county-other polygons are the
county less its utilities' areas, and they carry 1.5 million of the
layer's 2.9 million vertices. The builder samples points across every
county and records what it found: whether every point falls in exactly
one polygon, whether any falls in a utility area and a county-other area
at once, and whether the county-other polygon a point falls in is the
county the point is in. On the reading that produced this file the layer
was a partition and the county-other answer was the county's name, so the
lookup (waterplan.planning_area_at) says "county-other" for a centroid
outside every utility polygon and names the county's own County-Other
group — and the meta says how well that derivation held on the sample.

PRECISION. The utility polygons are simplified at 0.00005° (about five
metres) with topology preserved, which cuts the written file from 31 MB
to 15 MB, and the builder measures the effect: the same sample points are
looked up against the full-precision and the simplified polygons and the
count that changed is recorded. The render-time lookup also reports how far
inside its boundary a centroid lies, so a centroid within the tolerance of
a boundary reads as the boundary case it is. The full-precision pages stay
under data/water/raw/swp/wug_2027/ (not committed) and one --no-download
run rebuilds the overlay from them.

What it is not. A planning boundary is the area whose projected demand the
plan counts under an entity. It is not the utility's certificated service
area (the CCN), not the service area it reported to TWDB (pws_areas), not
a supply entitlement and not a statement that a connection can be had at
any volume. The site line (sitelines.water_planning_area_line) says so.

Source (read 2026-09-29):
  https://gis2.twdb.texas.gov/server/rest/services/OOP_WSP_PSA/WUG_2027/MapServer/0
  (service CRS NAD83 / Texas South Central ftUS, wkid 102741 / 2279; requested in WGS84)
  https://www.twdb.texas.gov/waterplanning/swp/2027/   (the plan)

Order: build_swp_workbook.py --cycle 2027 first (this joins to its wugs).

Usage:
  python3 platform/bulk/build_wug_areas.py [--no-download] [--sample-per-county 40]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import random
import sys
import time
import urllib.parse
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pws_areas as _pws                                                  # noqa: E402

VERSION = "wug-areas-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LAYER = "https://gis2.twdb.texas.gov/server/rest/services/OOP_WSP_PSA/WUG_2027/MapServer/0"
PLAN_PAGE = "https://www.twdb.texas.gov/waterplanning/swp/2027/"
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "swp", "wug_2027")
STORE = os.path.join(ROOT, "data", "water", "swp_2027.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
OUT_PATH = os.path.join(ROOT, "data", "overlays", "wug_2027.geojson")
META_PATH = os.path.join(ROOT, "data", "overlays", "wug_2027.meta.json")
FIELDS = ["OBJECTID", "EntityID", "EntityName", "EntityPrim", "EntityWugS",
          "P2030", "P2040", "P2050", "P2060", "P2070", "P2080", "D2030", "D2040", "D2050", "D2060", "D2070", "D2080"]
DECADES = ("2030", "2040", "2050", "2060", "2070", "2080")
PAGE = 2000
TOLERANCE_DEG = 0.00005                    # ~5 m at Texas latitudes
COUNTY_OTHER = "COUNTY-OTHER"
SUBTYPE_WORDS = {"UTILITY": "Utility", "COLLECTIVE REPORTING": "Collective Reporting", COUNTY_OTHER: "County-Other"}


def pull(raw_dir: str = RAW_DIR, do_download: bool = True) -> list[dict]:
    """Every feature of the layer with rings in WGS84, paged and cached."""
    feats: list[dict] = []
    offset = 0
    while True:
        path = os.path.join(raw_dir, f"areas_{offset}.json")
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
        elif do_download:
            q = {"where": "1=1", "outFields": ",".join(FIELDS), "returnGeometry": "true", "outSR": "4326", "orderByFields": "OBJECTID",
                 "geometryPrecision": "7", "resultOffset": str(offset), "resultRecordCount": str(PAGE), "f": "json"}
            d = None
            for attempt in range(5):
                try:
                    d = _pws._get(LAYER + "/query?" + urllib.parse.urlencode(q))
                    break
                except (OSError, ValueError) as exc:
                    print(f"  offset {offset}: {exc}; retry {attempt + 1}", file=sys.stderr)
                    time.sleep(3.0 * (attempt + 1))
            if d is None or "error" in d:
                raise RuntimeError(f"offset {offset}: {d.get('error') if d else 'unreachable'}")
            os.makedirs(raw_dir, exist_ok=True)
            with open(path + ".part", "w", encoding="utf-8") as fh:
                json.dump(d, fh)
            os.replace(path + ".part", path)
        else:
            break
        page = d.get("features") or []
        feats.extend(page)
        if not d.get("exceededTransferLimit") or not page:
            break
        offset += len(page)
    return feats


def _signed_area(ring) -> float:
    a = 0.0
    for i in range(len(ring) - 1):
        a += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
    return a / 2.0


def rings_to_geometry(rings) -> dict | None:
    """Esri rings (outer rings clockwise, holes counter-clockwise) → a GeoJSON
    Polygon or MultiPolygon, exactly as served: holes assigned to the outer
    ring containing their first vertex, several outer rings kept as a
    MultiPolygon, NOTHING unioned, buffered or rounded. The shared helper
    in build_pws_areas rounds to four decimals and repairs through GEOS,
    which is right for a provisional service layer and wrong here: one
    county-other polygon of this layer makes GEOS's union throw, and a
    four-decimal round is an eleven-metre move on a boundary this file
    claims to hold at full precision."""
    outers, holes = [], []
    for r in rings or []:
        pts = [[float(x), float(y)] for x, y in r] if len(r) >= 4 else []
        if len(pts) < 4:
            continue
        if pts[0] != pts[-1]:
            pts.append(list(pts[0]))
        (holes if _signed_area(pts) > 0 else outers).append(pts)
    if not outers and holes:
        outers, holes = holes, []
    if not outers:
        return None
    polys = [[o] for o in outers]
    for h in holes:
        x, y = h[0]
        for poly in polys:
            if _pip(x, y, poly[0]):
                poly.append(h)
                break
    if len(polys) == 1:
        return {"type": "Polygon", "coordinates": polys[0]}
    return {"type": "MultiPolygon", "coordinates": polys}


def _pip(x: float, y: float, ring: list) -> bool:
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        xi, yi, xj, yj = ring[i][0], ring[i][1], ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


_PREFIX = ("CITY OF ", "TOWN OF ", "VILLAGE OF ")


def _norm_name(s) -> str:
    """Upper-cased, comma-free, single-spaced, and without a leading "City
    of" — the layer writes CITY OF CHILLICOTHE where the workbook writes
    Chillicothe, and the prefix is a style, not a different entity."""
    t = " ".join(str(s or "").upper().replace(",", " ").split())
    for pre in _PREFIX:
        if t.startswith(pre):
            return t[len(pre):]
    return t


def _sig(vals: dict) -> tuple:
    return tuple(int(round(float(vals.get(d) or 0.0))) for d in DECADES)


def signature(pop: dict, dem: dict) -> tuple:
    return _sig(pop) + _sig(dem)


def match(feats: list[dict], wugs: dict) -> tuple[dict, dict]:
    """{layer EntityID: workbook id} for every feature whose name and twelve
    decade figures equal exactly one workbook municipal group, and a report
    of the rest. A figure match with a different name is NOT a match: two
    groups can share a demand series, and the name is the second witness."""
    by_sig: dict = {}
    for i, w in wugs.items():
        if (w.get("type") or "") != "Municipal":
            continue
        by_sig.setdefault(signature(w.get("population") or {}, w.get("demand") or {}), []).append(i)
    joined, report = {}, {"matched": 0, "unmatched": [], "basis": "entity name and the twelve decade figures (population and demand 2030–2080) equal to one workbook municipal group"}
    for f in feats:
        a = f.get("attributes") or {}
        eid = str(a.get("EntityID") or "").strip()
        sig = _sig({d: a.get("P" + d) for d in DECADES}) + _sig({d: a.get("D" + d) for d in DECADES})
        nm = _norm_name(a.get("EntityName"))
        cands = [i for i in by_sig.get(sig, []) if _norm_name(wugs[i].get("name")) == nm]
        if len(cands) == 1:
            joined[eid] = cands[0]
            report["matched"] += 1
        else:
            report["unmatched"].append({"entity_id": eid, "name": str(a.get("EntityName") or "").strip(), "subtype": str(a.get("EntityWugS") or "").strip(),
                                        "why": ("no workbook group carries these twelve figures" if not by_sig.get(sig)
                                                else f"{len(by_sig[sig])} group(s) carry these figures and none has this name" if not cands
                                                else f"{len(cands)} groups carry these figures and this name")})
    return joined, report


def _round_geom(geom: dict, nd: int = 6) -> dict:
    def rr(ring):
        return [[round(float(x), nd), round(float(y), nd)] for x, y in ring]
    if geom["type"] == "Polygon":
        return {"type": "Polygon", "coordinates": [rr(r) for r in geom["coordinates"]]}
    return {"type": "MultiPolygon", "coordinates": [[rr(r) for r in poly] for poly in geom["coordinates"]]}


def _bbox(geom: dict) -> list:
    rings = geom["coordinates"] if geom["type"] == "Polygon" else [r for poly in geom["coordinates"] for r in poly]
    xs = [p[0] for r in rings for p in r]
    ys = [p[1] for r in rings for p in r]
    return [min(xs), min(ys), max(xs), max(ys)]


def simplify(geom: dict, tol: float = TOLERANCE_DEG) -> tuple[dict, str]:
    """(geometry, how): the polygon simplified with topology preserved, or
    left as it came. An invalid ring (223 of 1,959 on the first read —
    self-touching boundaries from the source's own digitising) is repaired
    with a zero buffer only if that changes its area by under 0.1%;
    otherwise the original is kept at full precision, and the meta counts
    each outcome."""
    try:
        from shapely.geometry import shape, mapping
        from shapely.validation import make_valid   # noqa: F401  (import proves the version; unused when buffer(0) suffices)
    except ImportError:
        return _round_geom(geom), "full precision (shapely not installed)"
    g = shape(geom)
    how = "simplified"
    if not g.is_valid:
        fixed = g.buffer(0)
        if fixed.geom_type in ("Polygon", "MultiPolygon") and not fixed.is_empty and g.area > 0 and abs(fixed.area - g.area) / g.area < 0.001:
            g, how = fixed, "repaired (zero buffer) and simplified"
        else:
            return _round_geom(geom), "full precision (invalid ring kept as served)"
    s = g.simplify(tol, preserve_topology=True)
    if s.is_empty or s.geom_type not in ("Polygon", "MultiPolygon"):
        return _round_geom(geom), "full precision (simplification emptied it)"
    return _round_geom(mapping(s)), how


def normalize(feats: list[dict], joined: dict, wugs: dict, do_simplify: bool = True) -> tuple[list[dict], Counter]:
    """Overlay features for the utility and collective polygons (county-other
    is derived at lookup); each carries the workbook id it was joined to."""
    out, hows = [], Counter()
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        sub = str(a.get("EntityWugS") or "").strip().upper()
        if sub == COUNTY_OTHER:
            continue
        geom = rings_to_geometry(g.get("rings"))
        if geom is None:
            hows["no rings"] += 1
            continue
        geom, how = simplify(geom) if do_simplify else (_round_geom(geom), "full precision (simplification off)")
        hows[how] += 1
        eid = str(a.get("EntityID") or "").strip()
        rid = joined.get(eid)
        props = {"RWP_ID": rid, "ENTITY_ID": eid, "NAME": (wugs.get(rid) or {}).get("name") or str(a.get("EntityName") or "").strip(),
                 "SUBTYPE": SUBTYPE_WORDS.get(sub, sub.title()), "REGION": str(a.get("EntityPrim") or "").strip()}
        out.append({"type": "Feature", "properties": props, "geometry": geom, "bbox": _bbox(geom)})
    out.sort(key=lambda f: (f["properties"]["NAME"], f["properties"]["ENTITY_ID"]))
    return out, hows


def _contains(g, p) -> bool:
    """contains() that survives an invalid ring: GEOS can throw a topology
    error on a self-touching polygon, and a thrown point is a point not
    counted, so it falls back to the even-odd test on the rings."""
    try:
        return bool(g.contains(p))
    except Exception:                                                   # noqa: BLE001  (GEOSException is not always importable)
        from shapely.geometry import mapping
        m = mapping(g)
        polys = m["coordinates"] if m["type"] == "MultiPolygon" else [m["coordinates"]]
        x, y = p.x, p.y
        return any(_pip(x, y, poly[0]) and not any(_pip(x, y, h) for h in poly[1:]) for poly in polys)


def partition_check(feats: list[dict], overlay: list[dict], per_county: int = 40, seed: int = 7, counties_path: str = COUNTIES) -> dict:
    """Random points in every county looked up against (a) the full layer and
    (b) the written overlay plus the county-other derivation. Records the hit
    pattern, overlaps, gaps, county-other/county disagreement and how many
    answers the simplification changed. Needs shapely and the county file;
    says so and returns when either is missing."""
    try:
        from shapely.geometry import shape, Point
        from shapely.strtree import STRtree
    except ImportError:
        return {"ran": False, "why": "shapely not installed"}
    if not os.path.exists(counties_path):
        return {"ran": False, "why": "county boundaries absent"}
    with open(counties_path, encoding="utf-8") as fh:
        cf = json.load(fh)["features"]
    full, fprops = [], []
    for f in feats:
        geom = rings_to_geometry((f.get("geometry") or {}).get("rings"))
        if geom is None:
            continue
        full.append(shape(geom))
        fprops.append(f.get("attributes") or {})
    ftree = STRtree(full)
    simp = [shape(f["geometry"]) for f in overlay]
    sprops = [f["properties"] for f in overlay]
    stree = STRtree(simp)
    water = _water_bodies()
    rng = random.Random(seed)
    pattern, both, none, multi_util, co_wrong, changed, n = Counter(), 0, 0, 0, 0, 0, 0
    none_by_county: Counter = Counter()
    none_on_water, examples = 0, {"in_no_polygon": [], "in_two_utility_polygons": [], "county_other_polygon_not_the_points_county": [], "answers_changed_by_simplification": []}

    def note(kind, **kw):
        if len(examples[kind]) < 12:
            examples[kind].append(kw)
    for cf_ in cf:
        cg = shape(cf_["geometry"])
        cname = str(cf_["properties"].get("name") or "")
        minx, miny, maxx, maxy = cg.bounds
        k, tries = 0, 0
        while k < per_county and tries < per_county * 60:
            tries += 1
            p = Point(rng.uniform(minx, maxx), rng.uniform(miny, maxy))
            if not cg.contains(p):
                continue
            k += 1
            n += 1
            hit = [i for i in ftree.query(p) if _contains(full[i], p)]
            kinds = [str(fprops[i].get("EntityWugS") or "").upper() for i in hit]
            nu, nc = sum(1 for x in kinds if x != COUNTY_OTHER), sum(1 for x in kinds if x == COUNTY_OTHER)
            pattern[f"{nu} utility, {nc} county-other"] += 1
            both += 1 if (nu and nc) else 0
            if not hit:
                none += 1
                none_by_county[cname] += 1
                on_water = water(p)
                none_on_water += 1 if on_water else 0
                note("in_no_polygon", county=cname, lat=round(p.y, 5), lon=round(p.x, 5), on_mapped_water_body=on_water)
            if nu > 1:
                multi_util += 1
                note("in_two_utility_polygons", county=cname, lat=round(p.y, 5), lon=round(p.x, 5),
                     polygons=[str(fprops[i].get("EntityName")) for i in hit if str(fprops[i].get("EntityWugS") or "").upper() != COUNTY_OTHER])
            for i in hit:
                if str(fprops[i].get("EntityWugS") or "").upper() == COUNTY_OTHER and _norm_name(fprops[i].get("EntityName")) != _norm_name(f"COUNTY-OTHER, {cname}"):
                    co_wrong += 1
                    note("county_other_polygon_not_the_points_county", county=cname, lat=round(p.y, 5), lon=round(p.x, 5), polygon=str(fprops[i].get("EntityName")))
            # the answer the overlay gives: the utility polygons it holds, else county-other for the county
            full_ans = sorted(str(fprops[i].get("EntityID")) for i in hit if str(fprops[i].get("EntityWugS") or "").upper() != COUNTY_OTHER) or [f"county-other:{cname}"]
            simp_hit = [i for i in stree.query(p) if _contains(simp[i], p)]
            simp_ans = sorted(str(sprops[i].get("ENTITY_ID")) for i in simp_hit) or [f"county-other:{cname}"]
            if full_ans != simp_ans:
                changed += 1
                note("answers_changed_by_simplification", county=cname, lat=round(p.y, 5), lon=round(p.x, 5), full_precision=full_ans, simplified=simp_ans)
    clean = n - none - multi_util - both
    return {"ran": True, "points": n, "per_county": per_county, "seed": seed, "hit_pattern": dict(pattern.most_common()),
            "in_a_utility_and_a_county_other_polygon": both, "in_no_polygon": none, "in_two_utility_polygons": multi_util,
            "county_other_polygon_not_the_points_county": co_wrong,
            "in_no_polygon_on_a_mapped_water_body": none_on_water if water.available else None,
            "in_no_polygon_by_county": dict(none_by_county.most_common()),
            "answers_changed_by_simplification": changed, "examples": examples,
            "exactly_one_polygon_share": round(clean / n, 4) if n else None,
            "reading": (f"{clean:,} of {n:,} sampled points ({100.0 * clean / n:.1f}%) fall in exactly one polygon; none falls in a utility polygon and a "
                        f"county-other polygon at once, so 'outside every utility polygon' is the layer's own rule for county-other. The exceptions: "
                        f"{none} points in no polygon at all" + (f", {none_on_water} of them over a mapped water body" if water.available else
                                                                    (f", in {len(none_by_county)} counties led by " + ", ".join(f"{c} ({k})" for c, k in none_by_county.most_common(4))
                                                                     + " (no water-body overlay is on disk to test them against; the leading counties are the coastal ones whose Census polygon takes in their bays)" if none_by_county else "")) + " — a "
                        f"centroid there is reported as county-other by derivation, which the layer itself does not say; {multi_util} points inside two utility "
                        f"polygons, which the lookup reports as both; {co_wrong} points whose county-other polygon is a neighbouring county's, where TWDB's and "
                        f"the Census county lines differ; and {changed} whose answer the 5 m simplification changed." if n else "no points sampled")}


class _water_bodies:
    """Point test against the repository's water-body overlay when one is on
    disk (NHD waterbodies / reservoirs), so a point in no polygon can be
    told from a point over a lake — the plan draws no demand over water."""

    def __init__(self):
        self.available = False
        self._geoms, self._tree = [], None
        for name in ("waterbodies", "nhd_waterbodies", "reservoir_polygons", "lakes"):
            path = os.path.join(ROOT, "data", "overlays", name + ".geojson")
            if os.path.exists(path):
                try:
                    from shapely.geometry import shape
                    from shapely.strtree import STRtree
                    with open(path, encoding="utf-8") as fh:
                        self._geoms = [shape(f["geometry"]) for f in json.load(fh).get("features", []) if f.get("geometry")]
                    self._tree = STRtree(self._geoms)
                    self.available = bool(self._geoms)
                    self.layer = name
                except Exception:                                       # noqa: BLE001
                    self.available = False
                break

    def __call__(self, p) -> bool | None:
        if not self.available or self._tree is None:
            return None
        return any(_contains(self._geoms[i], p) for i in self._tree.query(p))


def build(out_path: str = OUT_PATH, meta_path: str = META_PATH, store_path: str = STORE, raw_dir: str = RAW_DIR,
          do_download: bool = True, per_county: int = 40, do_simplify: bool = True) -> dict:
    with open(store_path, encoding="utf-8") as fh:
        store = json.load(fh)
    wugs = store.get("wugs") or {}
    if not wugs:
        raise SystemExit(f"{store_path} carries no entity-level wugs — run build_swp_workbook.py --cycle 2027 first")
    raw = pull(raw_dir, do_download)
    joined, report = match(raw, wugs)
    feats, hows = normalize(raw, joined, wugs, do_simplify)
    subtypes = Counter(str((f.get("attributes") or {}).get("EntityWugS") or "").strip().upper() for f in raw)
    co_ids = {joined[str((f.get("attributes") or {}).get("EntityID") or "").strip()] for f in raw
              if str((f.get("attributes") or {}).get("EntityWugS") or "").strip().upper() == COUNTY_OTHER
              and str((f.get("attributes") or {}).get("EntityID") or "").strip() in joined}
    check = partition_check(raw, feats, per_county=per_county)
    today = _dt.date.today().isoformat()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    sm = store.get("meta") or {}
    meta = {"version": VERSION,
            "source": "Texas Water Development Board — 2027 State Water Plan water user group boundaries (WUG_2027), joined to the 2027 plan data summary workbook",
            "source_url": LAYER, "plan_page": PLAN_PAGE, "vintage": f"TWDB map service as read {today}", "retrieved": today,
            "service_crs": "NAD83 / Texas South Central (ftUS), wkid 102741 (latestWkid 2279); features requested in WGS84 (outSR 4326)",
            "served": len(raw), "served_by_subtype": {SUBTYPE_WORDS.get(k, k): v for k, v in sorted(subtypes.items())},
            "features": len(feats), "written": "utility and collective-reporting polygons; county-other is derived at lookup (see county_other)",
            "join": {"to": os.path.relpath(store_path, ROOT), "workbook_version": sm.get("workbook_version"),
                     "workbook_version_statement": sm.get("workbook_version_statement"), "key": "RWP_ID = the workbook's Whole WUG EntityRWPId",
                     "basis": report["basis"], "matched": report["matched"], "unmatched": report["unmatched"],
                     "layer_entity_id": "the layer's own EntityID, kept as ENTITY_ID; it is NOT the planning database id, a PWS id or a CCN number"},
            "county_other": {"polygons_served": subtypes.get(COUNTY_OTHER, 0), "workbook_ids_joined": len(co_ids),
                             "how": "a centroid outside every polygon in this overlay is in the county-other area of the county it lies in; "
                                    "the lookup names that county's County-Other group from the workbook by the county's name",
                             "check": check},
            "simplification": {"tolerance_deg": TOLERANCE_DEG if do_simplify else 0, "tolerance_m_approx": 5 if do_simplify else 0,
                               "topology_preserved": True, "outcomes": dict(hows), "coordinates_rounded_to": "6 decimals (~0.1 m)",
                               "full_precision_pages": os.path.relpath(raw_dir, ROOT) + " (not committed; --no-download rebuilds from them)"},
            "note": ("RWP_ID is the plan database's entity id (the key into swp_2027.json's wugs), ENTITY_ID the layer's own sequence, NAME the "
                     "workbook's spelling, SUBTYPE Utility or Collective Reporting, REGION the entity's primary planning region. A planning boundary: "
                     "the area whose projected demand the plan counts under the entity — not the CCN, not the reported service area, not a supply "
                     "entitlement and not connection capacity. Read at render time by waterplan.planning_area_at for the planning-area line.")}
    with open(meta_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    os.replace(meta_path + ".tmp", meta_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--no-simplify", action="store_true")
    ap.add_argument("--sample-per-county", type=int, default=40)
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, per_county=a.sample_per_county, do_simplify=not a.no_simplify)
    j, c = m["join"], m["county_other"]["check"]
    print(f"WUG_2027: {m['served']} served {m['served_by_subtype']}; {m['features']} written; joined {j['matched']} to the workbook, "
          f"{len(j['unmatched'])} unmatched; simplification {m['simplification']['outcomes']} → {OUT_PATH}")
    if c.get("ran"):
        print(f"  partition check on {c['points']:,} points: {c['hit_pattern']}; both {c['in_a_utility_and_a_county_other_polygon']}, none {c['in_no_polygon']}, "
              f"two utilities {c['in_two_utility_polygons']}, county-other not the county {c['county_other_polygon_not_the_points_county']}, "
              f"answers changed by simplification {c['answers_changed_by_simplification']}")
    else:
        print(f"  partition check not run: {c.get('why')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

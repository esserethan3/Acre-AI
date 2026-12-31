#!/usr/bin/env python3
"""
precision_audit — how much do the simplified overlay polygons change which
parcels they claim, measured against each layer's own source geometry.

    python3 platform/bulk/precision_audit.py RAW_DIR [--layers ccn_water ...] [--counties Comal ...] [--out report.json]

RAW_DIR holds the sources as each builder reads them: the PUC CCN zips, TWDB's
major_aquifers.zip and pgmas_DD_NAD83.zip, and the two service pulls saved as
edwards_zones_full.geojson (TCEQ EdwardsViewer_PRD layer 9) and
cities_full.geojson (TxDOT City Boundaries), fetched with no generalisation.

For every parcel centroid in the criteria index (cad_local/index/*.parquet) it
answers the layer's question twice, with the same inclusive predicate
(shapely `covers`: a point on an edge counts as inside):

    committed  the polygons in data/overlays/<layer>.geojson (simplified at the
               builder's tolerance, coordinates to 5 decimals)
    source     the source's own vertices, reprojected by the same transform
               the builder uses, not simplified and not rounded

and compares the SETS of matches: CCNs, aquifers and cities can legitimately
overlap, so nothing here assumes one answer per point. A parcel whose sets
differ is a false positive (the committed layer claims a polygon the source
does not), a false negative (the reverse), or both. Its distance to the
nearest edge of the source polygons in the difference is measured in metres
in EPSG:3083 (Texas Centric Albers Equal Area) and banded.

It also checks the version: per-feature Hausdorff distance between committed
and source polygon, and the source features the committed layer is missing
(the builders drop a polygon that simplifies to nothing). A Hausdorff distance
far beyond the builder's tolerance means the SOURCE changed, not the
simplification, and is reported as such rather than counted as an error of
simplification. And it compares the index's own stamps with the committed
recompute, so a stale or differently computed stamp is not mistaken for either.

POINT MEMBERSHIP ONLY. A centroid inside a polygon says nothing about whether
the whole parcel is; parcel intersection and containment are different
questions this tool does not answer.
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import sys
import time
import zipfile

import numpy as np
import shapely
from pyproj import CRS, Transformer
from shapely.geometry import shape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import with_holes                                     # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OVERLAYS = os.path.join(ROOT, "data", "overlays")
INDEX = os.path.join(ROOT, "cad_local", "index")
ZONES = ("TXNorth", "TXNorthCentral", "TXCentral", "TXSouthCentral", "TXSouth")
BANDS = (1, 5, 10, 30, 60, 100, 200, 500)
TO_M = Transformer.from_crs(4326, 3083, always_xy=True)

# layer -> (key function over feature properties, the index field its stamp lives in, how the stamp is written)
def _title(p, k):
    return str(p.get(k) or "").strip().title()


LAYERS = {
    "ccn_water": (lambda p: str(p.get("UTILITY") or "").strip(), "parcel.water_ccn", "all"),
    "ccn_sewer": (lambda p: str(p.get("UTILITY") or "").strip(), "parcel.sewer_ccn", "all"),
    "edwards_zones": (lambda p: str(p.get("TYPE") or "").strip(), "parcel.edwards_zone", "first"),
    "pgma": (lambda p: str(p.get("PGMA_SHORT") or p.get("PGMA_NAME") or "").strip(), "parcel.pgma", "first"),
    "aquifers": (lambda p: _title(p, "AQ_NAME"), "parcel.major_aquifer", "all_slash"),
    "cities": (lambda p: str(p.get("NAME") or p.get("CITY_NM") or "").strip(), "parcel.in_city", "all"),   # TxDOT names the field CITY_NM; the committed layer renamed it NAME
}


def _unzip(raw: str, name: str) -> str:
    dest = os.path.join(raw, "_src", name)
    if not os.path.isdir(dest):
        with zipfile.ZipFile(os.path.join(raw, name)) as z:
            z.extractall(dest)
    return dest


def _shp(path: str) -> list[tuple[dict, object]]:
    """(properties, lon/lat geometry) from a shapefile, reprojected from its .prj
    when that is a projected system — the builders' own transform."""
    import shapefile
    prj = os.path.splitext(path)[0] + ".prj"
    tr = None
    if os.path.exists(prj):
        with open(prj, encoding="utf-8", errors="replace") as fh:
            wkt = fh.read().strip()
        if wkt.upper().startswith("PROJCS"):
            tr = Transformer.from_crs(CRS.from_wkt(wkt), CRS.from_epsg(4326), always_xy=True)
    r = shapefile.Reader(path)
    fields = [f[0] for f in r.fields[1:]]
    out = []
    for sr in r.iterShapeRecords():
        assert sr.record is not None and sr.shape is not None
        g = dict(sr.shape.__geo_interface__)
        if g.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        geom = shape(g)
        if tr is not None:
            geom = shapely.transform(geom, lambda xy: np.column_stack(tr.transform(xy[:, 0], xy[:, 1])))
        props = {k: (v.strip() if isinstance(v, str) else v) for k, v in zip(fields, sr.record)}
        out.append((props, geom))
    return out


def source_features(layer: str, raw: str) -> list[tuple[dict, object]]:
    if layer.startswith("ccn_"):
        kind = layer.split("_")[1].upper()
        src = _unzip(raw, f"PUCT_CCN_{kind}_TXSP.zip")
        feats = []
        for z in ZONES:
            base = glob.glob(os.path.join(src, "**", f"PUCT_CCN_{kind}_{z}.shp"), recursive=True)
            for p in base[:1]:
                feats += [({**pr, "ZONE": z}, g) for pr, g in _shp(p)]
        return feats
    if layer == "aquifers":
        src = _unzip(raw, "major_aquifers.zip")
        return _shp(glob.glob(os.path.join(src, "**", "NEW_major_aquifers_dd.shp"), recursive=True)[0])
    if layer == "pgma":
        src = _unzip(raw, "pgmas_DD_NAD83.zip")
        return _shp(glob.glob(os.path.join(src, "**", "pgma09_dd83.shp"), recursive=True)[0])
    name = {"edwards_zones": "edwards_zones_full.geojson", "cities": "cities_full.geojson"}[layer]
    with open(os.path.join(raw, name), encoding="utf-8") as fh:
        fc = json.load(fh)
    out = []
    for f in fc["features"]:
        g = f.get("geometry") or {}
        if g.get("type") == "MultiPolygon":                  # the service writes a hole as a polygon of its own
            g = {"type": "MultiPolygon", "coordinates": with_holes(g["coordinates"])}
        if g.get("type") in ("Polygon", "MultiPolygon"):
            out.append((f.get("properties") or {}, shape(g)))
    return out


def committed_features(layer: str) -> list[tuple[dict, object]]:
    with open(os.path.join(OVERLAYS, f"{layer}.geojson"), encoding="utf-8") as fh:
        fc = json.load(fh)
    return [(f.get("properties") or {}, shape(f["geometry"])) for f in fc["features"] if f.get("geometry")]


def to_m(g):
    return shapely.transform(g, lambda xy: np.column_stack(TO_M.transform(xy[:, 0], xy[:, 1])))


def align(com: list, src: list, keyf) -> tuple[list, list]:
    """Pair committed features with the source features they were built from:
    the builders keep file order and drop only what simplifies to nothing, so a
    walk down both lists matching on the shared property values pairs them.
    Returns (pairs, unmatched source indices)."""
    shared = None
    pairs, missing, j = [], [], 0
    for i, (sp, _) in enumerate(src):
        if j < len(com):
            cp = com[j][0]
            if shared is None:
                shared = [k for k in cp if k in sp and k not in ("OBJECTID", "FID", "Shape__Area", "Shape__Length",
                                                               "SHAPE_Leng", "SHAPE_Area", "Shape_Leng", "Shape_Area")]
            if all(str(cp.get(k)) == str(sp.get(k)) for k in shared):
                pairs.append((j, i))
                j += 1
                continue
        missing.append(i)
    return pairs, missing


def _sampled_hausdorff(a, b, k: int = 2000) -> float:
    """The larger of the two directed distances, each from up to k vertices of one
    polygon to the other's edge — the exact discrete Hausdorff distance is quadratic
    in the vertex count and takes hours on a full-precision city limit. A lower bound
    on the true value, exact when both have k vertices or fewer."""
    def directed(x, y):
        pts = shapely.get_coordinates(x)
        if len(pts) > k:
            pts = pts[np.linspace(0, len(pts) - 1, k).astype(int)]
        edge = shapely.boundary(y)
        shapely.prepare(edge)
        return float(shapely.distance(shapely.points(pts), edge).max()) if len(pts) else 0.0
    return max(directed(a, b), directed(b, a))


def version_check(layer: str, com: list, src: list, keyf, tol_m: float) -> dict:
    pairs, missing = align(com, src, keyf)
    hd = []
    for j, i in pairs:
        a, b = to_m(com[j][1]), to_m(src[i][1])
        hd.append(_sampled_hausdorff(a, b))
    hd = np.array(hd) if hd else np.array([0.0])
    over = int((hd > max(3 * tol_m, 5)).sum())
    return {
        "committed_features": len(com), "source_features": len(src), "paired": len(pairs),
        "source_missing_from_committed": [keyf(src[i][0]) for i in missing],
        "hausdorff_m_sampled": {"median": round(float(np.median(hd)), 1), "p95": round(float(np.percentile(hd, 95)), 1),
                        "max": round(float(hd.max()), 1)},
        "pairs_beyond_3x_tolerance": over,
        "invalid": {"committed": int(sum(not g.is_valid for _, g in com)),
                    "source": int(sum(not g.is_valid for _, g in src))},
    }


def _members(tree_geoms, keys, pts) -> list[set]:
    """For each point, the set of keys of the polygons that cover it."""
    out = [set() for _ in range(len(pts))]
    if not len(pts):
        return out
    ptree = shapely.STRtree(pts)
    for gi, g in enumerate(tree_geoms):
        hit = ptree.query(g, predicate="covers")
        k = keys[gi]
        for pj in hit:
            out[pj].add(k)
    return out


def repair(g):
    """A valid polygon for the predicate. An invalid MultiPolygon is repaired
    PART BY PART and the parts merged: a city whose annexation pieces overlap
    covers a point inside any piece, which is how the stamping passes read it.
    make_valid on the whole MultiPolygon instead turns a piece that lies inside
    another into a hole. That is wrong for a piece of land and was right for
    TxDOT's cities, whose holes were kept as pieces until 2026-12-30: the
    161,475 parcels that this audit once reported as outside their city lie in
    them (tx_geom.with_holes)."""
    if g.is_valid:
        return g
    if g.geom_type == "MultiPolygon":
        parts = [p if p.is_valid else shapely.make_valid(p) for p in g.geoms]
        try:
            return shapely.union_all(parts)
        except shapely.errors.GEOSException:
            return shapely.union_all([p.buffer(0) for p in parts])
    return shapely.make_valid(g)


def _stamp_set(v, mode: str) -> set | None:
    if v is None:
        return None
    s = str(v).strip()
    if s in ("", "NONE"):
        return set()
    if mode == "all":
        return {x.strip() for x in s.split(" | ")}
    if mode == "all_slash":
        return {x.strip() for x in s.split(" / ")}
    return {s}


def audit_layer(layer: str, raw: str, counties: list[str] | None, tol_m: float) -> dict:
    import duckdb
    keyf, field, mode = LAYERS[layer]
    t0 = time.time()
    com = committed_features(layer)
    src = source_features(layer, raw)
    ver = version_check(layer, com, src, keyf, tol_m)
    # valid polygons for the predicate; an invalid ring is repaired the way GEOS does and counted above
    cg = [repair(g) for _, g in com]
    sg = [repair(g) for _, g in src]
    ck = [keyf(p) for p, _ in com]
    sk = [keyf(p) for p, _ in src]
    ctree, stree = shapely.STRtree(cg), shapely.STRtree(sg)  # pyright: ignore[reportArgumentType]  (geometries)
    edges = {}                                             # source polygon edges in metres, projected on first use

    def src_edge(i):
        if i not in edges:
            edges[i] = shapely.boundary(to_m(sg[i]))
        return edges[i]

    files = sorted(glob.glob(os.path.join(INDEX, "*.parquet")))
    if counties:
        files = [f for f in files if os.path.basename(f)[:-8] in set(counties)]
    con = duckdb.connect()
    tot = collections.Counter()
    by_county = collections.Counter()
    bands = collections.Counter()
    examples = []
    stamp_by_county = collections.Counter()               # where a stamp disagrees with the committed recompute
    stamp_examples = []
    multi_src, multi_com = collections.Counter(), collections.Counter()
    for f in files:
        county = os.path.basename(f)[:-8]
        rows = con.execute(f"select apn, \"location.lon\", \"location.lat\", \"{field}\" from read_parquet('{f}')").fetchall()
        have = [r for r in rows if r[1] is not None and r[2] is not None]
        tot["parcels"] += len(rows)
        tot["no_centroid_not_evaluated"] += len(rows) - len(have)
        tot["evaluated"] += len(have)
        if not have:
            continue
        lon = np.array([r[1] for r in have], dtype=float)
        lat = np.array([r[2] for r in have], dtype=float)
        pts = shapely.points(lon, lat)
        env = shapely.box(lon.min(), lat.min(), lon.max(), lat.max())
        ci = ctree.query(env)
        si = stree.query(env)
        cm = _members([cg[i] for i in ci], [ck[i] for i in ci], pts)
        sm = _members([sg[i] for i in si], [sk[i] for i in si], pts)
        # the source polygons each point sits in or near, by key, for the distance
        s_by_key = collections.defaultdict(list)
        for i in si:
            s_by_key[sk[i]].append(i)
        for n, r in enumerate(have):
            c, s = cm[n], sm[n]
            if len(s) > 1:
                multi_src[len(s)] += 1
            if len(c) > 1:
                multi_com[len(c)] += 1
            st = _stamp_set(r[3], mode)
            if st is None and mode == "first":     # the designations pass writes nothing outside every zone
                st = set()
            if st is None:
                tot["stamp_absent"] += 1
            else:
                want = c if mode != "first" else ({sorted(c)[0]} if c else set())
                tot["stamp_matches_committed" if st == want else "stamp_differs_from_committed"] += 1
                if st != want:
                    stamp_by_county[county] += 1
                    if len(stamp_examples) < 12:
                        stamp_examples.append({"county": county, "apn": r[0], "stamp": r[3], "committed": sorted(c)})
            if c == s:
                tot["same"] += 1
                continue
            fp, fn = c - s, s - c
            kind = "fp_and_fn" if fp and fn else "fp" if fp else "fn"
            tot[kind] += 1
            by_county[county] += 1
            p_m = shapely.points(*TO_M.transform(r[1], r[2]))
            cand = [i for k in (fp | fn) for i in s_by_key.get(k, [])]
            if not cand:                          # a key the county's box did not reach: every source polygon with it
                cand = [i for i, kk in enumerate(sk) if kk in (fp | fn)]
            d = min((float(shapely.distance(p_m, src_edge(i))) for i in cand), default=float("inf"))
            band = ("no source polygon with that name" if d == float("inf")
                    else next((f"<= {b} m" for b in BANDS if d <= b), f"> {BANDS[-1]} m"))
            bands[band] += 1
            if len(examples) < 12:
                examples.append({"county": county, "apn": r[0], "stamp": r[3], "committed": sorted(c),
                                 "source": sorted(s), "edge_m": round(d, 1)})
    return {
        "layer": layer, "stamp_field": field, "stamp_mode": mode, "simplify_tolerance_m": tol_m,
        "version": ver, "points": dict(tot), "differs_by_county": dict(by_county.most_common()),
        "counties_affected": len(by_county), "difference_edge_distance": dict(bands),
        "multi_membership": {"source": {str(k): v for k, v in sorted(multi_src.items())},
                             "committed": {str(k): v for k, v in sorted(multi_com.items())}},
        "examples": examples, "stamp_differs_by_county": dict(stamp_by_county.most_common()),
        "stamp_examples": stamp_examples, "seconds": round(time.time() - t0),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("--layers", nargs="*", default=list(LAYERS))
    ap.add_argument("--counties", nargs="*")
    ap.add_argument("--out", default=os.path.join(ROOT, "cad_local", "precision_audit.json"))
    a = ap.parse_args()
    report = {}
    if os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as fh:
            report = json.load(fh)
    for layer in a.layers:
        with open(os.path.join(OVERLAYS, f"{layer}.meta.json"), encoding="utf-8") as fh:
            tol = float(json.load(fh).get("simplify_tolerance_m") or 0)
        r = audit_layer(layer, a.raw, a.counties, tol)
        r["scope"] = "counties: " + ", ".join(a.counties) if a.counties else "statewide (every indexed county)"
        report[layer] = r
        with open(a.out + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=1)
        os.replace(a.out + ".tmp", a.out)
        p = r["points"]
        print(f"LAYER {layer}: evaluated {p.get('evaluated', 0):,}, differ {p.get('fp', 0) + p.get('fn', 0) + p.get('fp_and_fn', 0):,} "
              f"(fp {p.get('fp', 0):,} fn {p.get('fn', 0):,} both {p.get('fp_and_fn', 0):,}) in {r['counties_affected']} counties; "
              f"bands {r['difference_edge_distance']}; source missing {len(r['version']['source_missing_from_committed'])}; "
              f"hausdorff (sampled) {r['version']['hausdorff_m_sampled']}; {r['seconds']}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

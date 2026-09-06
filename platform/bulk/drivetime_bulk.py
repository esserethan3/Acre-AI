#!/usr/bin/env python3
"""
drivetime_bulk — minutes by road, not miles as the crow flies: from every
parcel to the nearest freeway exit, hospital and town of 5,000, on the
OpenStreetMap graph build_roads_osm.py wrote.
    python3 platform/bulk/drivetime_bulk.py --county Llano
    python3 platform/bulk/drivetime_bulk.py --all
Stamps, per parcel:
    parcel.drive_checked      the graph's vintage, "osm 2026-09-05", on every
                              parcel the pass routed
    parcel.drive_exit_min     minutes by road to the nearest freeway exit
                              (highway_bulk's interchange layer), absent when
                              none is reachable within MAX_MIN
    parcel.drive_hospital_min minutes to the nearest hospital (services_bulk's
                              structures layer)
    parcel.drive_town_min     minutes to the nearest city or town of 5,000 or
                              more people (city_bulk's city polygons, POP2022)
    parcel.drive_snap_m       metres from the centroid to the road the route
                              starts on — a long snap is a ranch road the
                              graph does not carry, and the minutes start at
                              the public road
One Dijkstra per target class from every target at once (a super-source
with free edges to each target), so a county costs three shortest-path
runs however many parcels it has; a parcel then reads the minutes at the
node its centroid snaps to. Speeds are the way's tagged maximum or the
class default — planning minutes, not a measured trip, and the row says so.
Attribution: © OpenStreetMap contributors (ODbL).
"""
from __future__ import annotations
import argparse, glob, gzip, json, math, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

ROADS = os.path.join(ROOT, "data", "osm", "roads")
ROADS_META = os.path.join(ROOT, "data", "osm", "roads.meta.json")
COUNTIES = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
EXITS = os.path.join(ROOT, "data", "facilities", "interchanges.geojson")
STRUCTURES = os.path.join(ROOT, "data", "facilities", "structures.geojson")
CITIES = os.path.join(ROOT, "data", "overlays", "cities.geojson")
MAX_MIN = 120.0
SNAP_M = 3000.0            # a centroid farther than this from any drivable road is not routed
TOWN_POP = 5000
FIELDS = ("parcel.drive_checked", "parcel.drive_exit_min", "parcel.drive_hospital_min", "parcel.drive_town_min", "parcel.drive_snap_m")


def fips_for(county: str) -> str | None:
    with open(COUNTIES, encoding="utf-8") as fh:
        for f in json.load(fh)["features"]:
            if str((f.get("properties") or {}).get("name", "")).lower() == county.lower():
                return str(f["properties"]["fips"])
    return None


def load_graph(fips: str):
    """nodes as arrays, edges as CSR seconds, from the county's gzipped graph."""
    import numpy as np
    from scipy.sparse import csr_matrix
    with gzip.open(os.path.join(ROADS, f"{fips}.json.gz"), "rt", encoding="utf-8") as fh:
        g = json.load(fh)
    ids = list(g["nodes"])
    index = {int(nid): i for i, nid in enumerate(ids)}          # JSON keys are strings; the edges carry ints
    lon = np.array([g["nodes"][n][0] for n in ids], dtype=float)
    lat = np.array([g["nodes"][n][1] for n in ids], dtype=float)
    rows, cols, secs = [], [], []
    for u, v, m, s, oneway in g["edges"]:
        a, b = index.get(u), index.get(v)
        if a is None or b is None:
            continue
        rows.append(a); cols.append(b); secs.append(s)
        if not oneway:
            rows.append(b); cols.append(a); secs.append(s)
    n = len(ids)
    return lon, lat, csr_matrix((secs, (rows, cols)), shape=(n, n)), n


class Snapper:
    def __init__(self, lon, lat, lat0: float):
        import numpy as np, shapely
        from shapely import STRtree
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.tree = STRtree(shapely.points(lon * self.kx, lat * self.ky))
        self.np, self.sh = np, shapely

    def snap(self, lons, lats, far_m: float):
        """(node index or -1, metres) for each point."""
        np, sh = self.np, self.sh
        pts = sh.points(np.asarray(lons, float) * self.kx, np.asarray(lats, float) * self.ky)
        idx, dist = self.tree.query_nearest(pts, max_distance=far_m, return_distance=True, all_matches=False)
        node = np.full(len(lons), -1, dtype=int); d = np.full(len(lons), np.nan)
        node[idx[0]] = idx[1]; d[idx[0]] = dist
        return node, d


def targets_in(bb: tuple) -> dict:
    """Exit, hospital and town points inside the padded box."""
    def inside(x, y):
        return bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]
    out = {"exit": [], "hospital": [], "town": []}
    if os.path.exists(EXITS):
        with open(EXITS, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                x, y = f["geometry"]["coordinates"][:2]
                if inside(x, y):
                    out["exit"].append((x, y))
    if os.path.exists(STRUCTURES):
        with open(STRUCTURES, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                p = f.get("properties") or {}
                if str(p.get("KIND") or p.get("kind") or "").lower() != "hospital":
                    continue
                x, y = f["geometry"]["coordinates"][:2]
                if inside(x, y):
                    out["hospital"].append((x, y))
    if os.path.exists(CITIES):
        with open(CITIES, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                p = f.get("properties") or {}
                pop = p.get("POP2022") or p.get("pop2022") or 0
                try:
                    pop = float(pop)
                except (TypeError, ValueError):
                    pop = 0
                if pop < TOWN_POP:
                    continue
                g = f["geometry"]; rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
                pts = [q for poly in rings for q in poly[0]]
                cx, cy = sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)
                if inside(cx, cy):
                    out["town"].append((cx, cy))
    return out


def minutes_from(graph_csr, n: int, snapper: Snapper, pts: list):
    """Seconds from the nearest of `pts` to every node: one Dijkstra from a
    super-source joined to each target's snapped node by a free edge."""
    import numpy as np
    from scipy.sparse import csr_matrix, vstack, hstack
    from scipy.sparse.csgraph import dijkstra
    if not pts:
        return None
    node, _ = snapper.snap([p[0] for p in pts], [p[1] for p in pts], SNAP_M)
    src = sorted({int(i) for i in node if i >= 0})
    if not src:
        return None
    extra_col = csr_matrix((n, 1))
    extra_row = csr_matrix((np.full(len(src), 1e-6), (np.zeros(len(src), int), np.array(src))), shape=(1, n))
    g2 = vstack([hstack([graph_csr, extra_col]), hstack([extra_row, csr_matrix((1, 1))])]).tocsr()
    d = dijkstra(g2, directed=True, indices=n, limit=MAX_MIN * 60.0)
    return d[:n]


def run(path: str, dry: bool = False) -> dict:
    import numpy as np
    county = os.path.basename(path).split(".")[0]
    fips = fips_for(county)
    if fips is None or not os.path.exists(os.path.join(ROADS, f"{fips}.json.gz")):
        raise SystemExit(f"{county}: no road graph — run build_roads_osm.py --county {county}")
    with open(ROADS_META, encoding="utf-8") as fh:
        vintage = "osm " + (json.load(fh).get("retrieved") or "")
    lon, lat, csr, n = load_graph(fips)
    was_gz = cadio.is_gzipped(path)
    data, st = cadio.read_lite(path, ("location.lon", "location.lat"))
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit(f"{county}: no coordinates")
    plons = [r["location.lon"] for r in recs]; plats = [r["location.lat"] for r in recs]
    lat0 = sum(plats) / len(plats)
    snapper = Snapper(lon, lat, lat0)
    pad = 0.15
    bb = (min(plons) - pad, min(plats) - pad, max(plons) + pad, max(plats) + pad)
    tg = targets_in(bb)
    secs = {k: minutes_from(csr, n, snapper, v) for k, v in tg.items()}
    node, snap_d = snapper.snap(plons, plats, SNAP_M)
    counts = {"parcels": len(recs), "routed": 0, "exit": 0, "hospital": 0, "town": 0, "targets": {k: len(v) for k, v in tg.items()}}
    for i, rec in enumerate(recs):
        for k in FIELDS:
            rec.pop(k, None)
        if node[i] < 0:
            continue
        rec["parcel.drive_checked"] = vintage
        rec["parcel.drive_snap_m"] = round(float(snap_d[i]), 1)
        counts["routed"] += 1
        for k, field in (("exit", "parcel.drive_exit_min"), ("hospital", "parcel.drive_hospital_min"), ("town", "parcel.drive_town_min")):
            d = secs.get(k)
            if d is None:
                continue
            s = float(d[node[i]])
            if np.isfinite(s) and s / 60.0 <= MAX_MIN:
                rec[field] = round(s / 60.0, 1); counts[k] += 1
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
        if was_gz:                                              # the stamp writes plain; a giant left plain is 3 GB of disk
            cadio.compress(path)
    return counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            c = run(p, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        print(f"{os.path.basename(p)[:-5]:<14} {c['parcels']:>8,} parcels  {c['routed']:>8,} routed  exit {c['exit']:>8,}  hospital {c['hospital']:>8,}  "
              f"town {c['town']:>8,}  (targets {c['targets']})  {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
build_roads_osm — a routable road graph per county from OpenStreetMap, the
layer drivetime_bulk.py routes on:

    python3 platform/bulk/build_roads_osm.py --county Llano
    python3 platform/bulk/build_roads_osm.py --all [--workers 2]
    python3 platform/bulk/build_roads_osm.py --all --pbf data/osm/texas-latest.osm.pbf   # one pass over a state extract

    data/osm/roads/<fips>.json.gz     nodes (id -> lon, lat) and edges
                                      (u, v, metres, seconds, one-way, name) for every
                                      drivable way in the county's box padded by
                                      PAD_KM, so a route may leave the county
    data/osm/roads.meta.json          provenance: the Overpass mirror, the date,
                                      the speed table, counts

Why OpenStreetMap and not the TxDOT inventory already on disk: the inventory
is a set of route segments cut at mile points, not at intersections — Llano's
3,685 cached segments make 1,840 disconnected pieces — while OSM ways share
node ids where roads meet, which is what a graph needs. Geofabrik's Texas
extract refuses this network; the public Overpass mirrors answer a county in
seconds to minutes, and the build rotates through three of them. Drivable means the highway tags a car may use; service
roads and tracks are left out, so a ranch road to the gate is not routed and
the drive time is to the public road nearest the parcel. Speeds are the way's
maxspeed where tagged and the class default where not — a planning speed,
not a measured trip.
"""
from __future__ import annotations
import argparse, datetime, glob, gzip, json, math, os, sys, time, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "data", "osm", "roads")
META = os.path.join(ROOT, "data", "osm", "roads.meta.json")
COUNTIES = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
OVERPASS = ["https://overpass.openstreetmap.fr/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter"]      # in the order they answered from here; overpass-api.de is blocked
UA = {"User-Agent": "Mozilla/5.0 (acre-routing; drive times for a land-scoring tool)"}
PAD_KM = 15.0
DRIVABLE = ("motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
            "tertiary", "tertiary_link", "unclassified", "residential", "living_street")
MPH = {"motorway": 70, "motorway_link": 45, "trunk": 65, "trunk_link": 40, "primary": 55, "primary_link": 35, "secondary": 50,
       "secondary_link": 30, "tertiary": 45, "tertiary_link": 30, "unclassified": 40, "residential": 30, "living_street": 15}
TILE_DEG = 0.6        # a county box wider than this is fetched in tiles, so Harris does not time the mirror out


def county_boxes() -> dict:
    """name -> (fips, (xmin, ymin, xmax, ymax)) from the map's county layer."""
    with open(COUNTIES, encoding="utf-8") as fh:
        c = json.load(fh)
    out = {}
    for f in c["features"]:
        g = f["geometry"]; rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        xs = [p[0] for poly in rings for p in poly[0]]; ys = [p[1] for poly in rings for p in poly[0]]
        out[f["properties"]["name"]] = (f["properties"]["fips"], (min(xs), min(ys), max(xs), max(ys)))
    return out


def speed_mps(tags: dict) -> float:
    ms = str(tags.get("maxspeed") or "").strip().lower()
    mph = None
    if ms:
        try:
            v = float(ms.split()[0].split(";")[0])
            mph = v if "mph" in ms else v / 1.609            # OSM's unitless maxspeed is km/h
        except ValueError:
            mph = None
    if mph is None or mph <= 0 or mph > 85:
        mph = MPH.get(tags.get("highway") or "", 30)
    return mph * 0.44704


def _query(bbox: tuple, tries: int = 2) -> dict:
    """One tile from the first mirror that answers; two rounds over the three
    mirrors at 120 s each, then the caller quarters the tile. A round that
    fails is printed, so a stalled county says where it is stalling."""
    s, w, n, e = bbox[1], bbox[0], bbox[3], bbox[2]
    q = (f'[out:json][timeout:110];(way["highway"~"^({"|".join(DRIVABLE)})$"]({s:.5f},{w:.5f},{n:.5f},{e:.5f}););out geom;')
    last = None
    for attempt in range(tries):
        for url in OVERPASS:
            t0 = time.time()
            try:
                req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(), headers=UA)
                with urllib.request.urlopen(req, timeout=120) as r:
                    return json.loads(r.read())
            except Exception as e:                                  # 429 / 504 / reset: the mirror is busy
                last = e
                print(f"    tile {w:.2f},{s:.2f} {url.split('/')[2]}: {type(e).__name__} {str(e)[:60]} after {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
        time.sleep(10 * (attempt + 1))
    raise SystemExit(f"Overpass would not answer: {type(last).__name__} {last}")


def _fetch(tile: tuple, depth: int = 0) -> list:
    """The tile's ways; a tile the mirror drops (Harris at 0.6 degrees) is
    quartered and fetched in pieces, twice over before giving up."""
    try:
        return _query(tile).get("elements", [])
    except SystemExit:
        if depth >= 2:
            raise
    x0, y0, x1, y1 = tile; xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    out = []
    for q in ((x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1)):
        out.extend(_fetch(q, depth + 1))
    return out


def tiles(bbox: tuple) -> list:
    x0, y0, x1, y1 = bbox
    nx, ny = max(1, math.ceil((x1 - x0) / TILE_DEG)), max(1, math.ceil((y1 - y0) / TILE_DEG))
    out = []
    for i in range(nx):
        for j in range(ny):
            out.append((x0 + i * (x1 - x0) / nx, y0 + j * (y1 - y0) / ny, x0 + (i + 1) * (x1 - x0) / nx, y0 + (j + 1) * (y1 - y0) / ny))
    return out


def build_graph(ways: list) -> dict:
    """OSM ways -> nodes {id: [lon, lat]} and edges [u, v, metres, seconds, oneway, name]."""
    nodes, edges, seen = {}, [], set()
    for w in ways:
        tags = w.get("tags") or {}
        if tags.get("highway") not in DRIVABLE or tags.get("access") in ("private", "no") or tags.get("motor_vehicle") == "no":
            continue
        ids, geom = w.get("nodes") or [], w.get("geometry") or []
        if len(ids) != len(geom) or len(ids) < 2:
            continue
        v = speed_mps(tags)
        name = (tags.get("name") or tags.get("ref") or "").strip()[:60]     # the way's name, so frontage can say which road
        oneway = 1 if tags.get("oneway") in ("yes", "1", "true") or tags.get("junction") == "roundabout" else (-1 if tags.get("oneway") == "-1" else 0)
        for i in range(len(ids) - 1):
            a, b = ids[i], ids[i + 1]
            pa, pb = geom[i], geom[i + 1]
            nodes[a] = [pa["lon"], pa["lat"]]; nodes[b] = [pb["lon"], pb["lat"]]
            kx = 111320.0 * math.cos(math.radians((pa["lat"] + pb["lat"]) / 2))
            m = math.hypot((pb["lon"] - pa["lon"]) * kx, (pb["lat"] - pa["lat"]) * 110540.0)
            if oneway == -1:
                a, b = b, a
            key = (a, b) if oneway else (min(a, b), max(a, b))
            if key in seen:
                continue
            seen.add(key)
            edges.append([a, b, round(m, 1), round(m / v, 1), 1 if oneway else 0, name])
    return {"nodes": nodes, "edges": edges}


def build_county(name: str, fips: str, bbox: tuple, out_dir: str = OUT_DIR) -> dict:
    pad = PAD_KM / 100.0
    box = (bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad)
    ways, ids = [], set()
    for t in tiles(box):
        for e in _fetch(t):
            if e.get("type") == "way" and e["id"] not in ids:
                ids.add(e["id"]); ways.append(e)
    g = build_graph(ways)
    os.makedirs(out_dir, exist_ok=True)
    with gzip.open(os.path.join(out_dir, f"{fips}.json.gz"), "wt", encoding="utf-8") as fh:
        json.dump(g, fh, separators=(",", ":"))
    return {"ways": len(ways), "nodes": len(g["nodes"]), "edges": len(g["edges"])}


def build_from_pbf(pbf: str, boxes: dict, out_dir: str = OUT_DIR, only: set | None = None) -> dict:
    """Every county's graph from one pass over a state extract (geo2day.com's
    texas.pbf, 800 MB), for when the Overpass mirrors will not answer: each
    drivable way is spooled to every county whose padded box it touches, then
    each spool becomes a graph. Needs the osmium wheel (pip install osmium)."""
    import osmium
    pad = PAD_KM / 100.0
    spool_dir = os.path.join(out_dir, "_spool"); os.makedirs(spool_dir, exist_ok=True)
    todo = {name: (fips, (b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad)) for name, (fips, b) in boxes.items()
            if (only is None or name in only) and not os.path.exists(os.path.join(out_dir, f"{fips}.json.gz"))}
    if not todo:
        return {}
    spools = {name: gzip.open(os.path.join(spool_dir, f"{fips}.jsonl.gz"), "wt", encoding="utf-8") for name, (fips, _) in todo.items()}
    # a coarse grid over the county boxes so a way is tested against a few counties, not 254
    cell = 0.5
    grid: dict = {}
    for name, (_, bb) in todo.items():
        for i in range(int(bb[0] // cell), int(bb[2] // cell) + 1):
            for j in range(int(bb[1] // cell), int(bb[3] // cell) + 1):
                grid.setdefault((i, j), []).append(name)
    counts = {"ways": 0, "drivable": 0}

    class H(osmium.SimpleHandler):
        def way(self, w):
            counts["ways"] += 1
            hw = w.tags.get("highway")
            if hw not in DRIVABLE or w.tags.get("access") in ("private", "no") or w.tags.get("motor_vehicle") == "no":
                return
            pts = []
            for n in w.nodes:
                if n.location.valid():
                    pts.append((n.ref, n.location.lon, n.location.lat))
            if len(pts) < 2:
                return
            counts["drivable"] += 1
            tags = {k: w.tags.get(k) for k in ("highway", "maxspeed", "oneway", "junction") if k in w.tags}
            hit = set()
            for _, lon, lat in pts:
                for name in grid.get((int(lon // cell), int(lat // cell)), ()):
                    if name not in hit:
                        bb = todo[name][1]
                        if bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3]:
                            hit.add(name)
            if not hit:
                return
            line = json.dumps({"id": w.id, "tags": tags, "nodes": [p[0] for p in pts], "geometry": [{"lon": p[1], "lat": p[2]} for p in pts]}, separators=(",", ":")) + "\n"
            for name in hit:
                spools[name].write(line)

    t0 = time.time()
    H().apply_file(pbf, locations=True, idx="flex_mem")
    for fh in spools.values():
        fh.close()
    print(f"  {counts['ways']:,} ways read, {counts['drivable']:,} drivable, spooled to {len(todo)} counties in {time.time() - t0:.0f}s", flush=True)
    done = {}
    for name, (fips, _) in sorted(todo.items()):
        t1 = time.time(); ways = []
        sp = os.path.join(spool_dir, f"{fips}.jsonl.gz")
        with gzip.open(sp, "rt", encoding="utf-8") as fh:
            for line in fh:
                ways.append(json.loads(line))
        g = build_graph(ways)
        with gzip.open(os.path.join(out_dir, f"{fips}.json.gz"), "wt", encoding="utf-8") as fh:
            json.dump(g, fh, separators=(",", ":"))
        os.remove(sp)
        done[name] = {"ways": len(ways), "nodes": len(g["nodes"]), "edges": len(g["edges"])}
        print(f"{name:<14} {len(ways):>8,} ways  {len(g['nodes']):>9,} nodes  {len(g['edges']):>9,} edges  {time.time() - t1:.0f}s", flush=True)
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--pbf", help="build from a state extract on disk instead of the Overpass mirrors")
    a = ap.parse_args()
    boxes = county_boxes()
    if a.pbf:
        if not a.county and not a.all:
            ap.error("--county NAME or --all")
        done = build_from_pbf(a.pbf, boxes, only={a.county} if a.county else None)
        meta = {"source": f"OpenStreetMap state extract {os.path.basename(a.pbf)} (geo2day.com), drivable highway tags, county box padded 15 km",
                "licence": "ODbL 1.0 — © OpenStreetMap contributors; the sentence carries the attribution",
                "retrieved": datetime.date.fromtimestamp(os.path.getmtime(a.pbf)).isoformat(), "speeds_mph": MPH, "drivable": list(DRIVABLE),
                "counties_on_disk": len(glob.glob(os.path.join(OUT_DIR, "48*.json.gz")))}
        os.makedirs(os.path.dirname(META), exist_ok=True)
        with open(META, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=1)
        print(f"{len(done)} counties built")
        return
    names = [a.county] if a.county else sorted(boxes)
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    done = {}
    for name in names:
        if name not in boxes:
            print(f"{name}: not in the county layer"); continue
        fips, bbox = boxes[name]
        dest = os.path.join(OUT_DIR, f"{fips}.json.gz")
        if a.all and os.path.exists(dest):
            continue
        t0 = time.time()
        try:
            r = build_county(name, fips, bbox)
        except SystemExit as e:
            print(f"{name}: {e}", flush=True); continue
        done[name] = r
        print(f"{name:<14} {r['ways']:>8,} ways  {r['nodes']:>9,} nodes  {r['edges']:>9,} edges  {time.time() - t0:.0f}s", flush=True)
    meta = {"source": "OpenStreetMap via the Overpass API (openstreetmap.fr, private.coffee and kumi.systems mirrors), drivable highway tags, county box padded 15 km",
            "licence": "ODbL 1.0 — © OpenStreetMap contributors; the sentence carries the attribution",
            "retrieved": datetime.date.today().isoformat(), "speeds_mph": MPH, "drivable": list(DRIVABLE),
            "counties_on_disk": len(glob.glob(os.path.join(OUT_DIR, "48*.json.gz")))}
    os.makedirs(os.path.dirname(META), exist_ok=True)
    with open(META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)


if __name__ == "__main__":
    main()

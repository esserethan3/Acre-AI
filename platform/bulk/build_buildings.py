#!/usr/bin/env python3
"""
build_buildings — every mapped building footprint in Texas, from Overture.
    python3 platform/bulk/build_buildings.py [--release 2026-08-19.0] [--cell 1.0]
Overture Maps' buildings theme (Microsoft's and Google's ML-derived
footprints, Esri community footprints and OpenStreetMap, conflated) is
published as GeoParquet on S3 with a bbox column per row, so DuckDB can pull
one cell of Texas at a time without a download of the theme. This writes,
per cell, data/buildings/parts/<cell>.parquet with the centroid, the
footprint area in square metres (spheroidal), subtype, class, height, floors
and the source dataset — no names, no addresses — and a ledger so an
interrupted pull resumes. The cells are the 1° squares that touch a Texas
county's bounding box.
Licence: Overture's buildings theme is ODbL (OpenStreetMap contributions are
in it); the derived counts are stamped on parcels as facts with attribution
in the data-rights matrix. The footprints themselves are ML detections on
imagery of various dates: a building is where the model saw one.
"""
from __future__ import annotations
import argparse, json, os, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "buildings")
PARTS = os.path.join(OUT, "parts")
LEDGER = os.path.join(OUT, "pull.json")
META = os.path.join(OUT, "tx_buildings.meta.json")
RELEASE = "2026-08-19.0"
BUCKET = "s3://overturemaps-us-west-2/release/{rel}/theme=buildings/type=building/*"
TX = (-106.65, 25.83, -93.50, 36.51)

SQL = """
SELECT id,
       (bbox.xmin + bbox.xmax) / 2 AS lon, (bbox.ymin + bbox.ymax) / 2 AS lat,
       ST_Area(ST_Transform(geometry, 'EPSG:4326', 'EPSG:3083', true)) AS area_m2,
       subtype, class, height, num_floors,
       sources[1].dataset AS source
FROM read_parquet('{path}', hive_partitioning=1)
WHERE bbox.xmin >= {x0} AND bbox.xmin < {x1} AND bbox.ymin >= {y0} AND bbox.ymin < {y1}
"""


def connect():
    import duckdb
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
    px = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    if px:
        con.execute(f"SET http_proxy='{px}'")
    # the bucket is public; the box's environment carries a placeholder key that must not be sent
    con.execute("CREATE SECRET anon (TYPE s3, KEY_ID '', SECRET '', REGION 'us-west-2', URL_STYLE 'path')")
    return con


def cells(step: float) -> list[tuple[float, float, float, float]]:
    """1° squares (step°) over the Texas box that touch a county's bounding box."""
    with open(os.path.join(ROOT, "platform", "app", "tx", "counties.geojson"), encoding="utf-8") as fh:
        g = json.load(fh)
    boxes = []
    for f in g["features"]:
        rings = [f["geometry"]["coordinates"][0]] if f["geometry"]["type"] == "Polygon" else [p[0] for p in f["geometry"]["coordinates"]]
        xs = [c[0] for r in rings for c in r]; ys = [c[1] for r in rings for c in r]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    out = []
    x = TX[0]
    while x < TX[2]:
        y = TX[1]
        while y < TX[3]:
            x1, y1 = min(x + step, TX[2]), min(y + step, TX[3])
            if any(b[0] < x1 and b[2] > x and b[1] < y1 and b[3] > y for b in boxes):
                out.append((round(x, 3), round(y, 3), round(x1, 3), round(y1, 3)))
            y += step
        x += step
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=RELEASE)
    ap.add_argument("--cell", type=float, default=1.0)
    ap.add_argument("--limit", type=int, default=0, help="stop after N cells (a timing run)")
    a = ap.parse_args()
    os.makedirs(PARTS, exist_ok=True)
    led = json.load(open(LEDGER, encoding="utf-8")) if os.path.exists(LEDGER) else {"release": a.release, "cells": {}}
    if led.get("release") != a.release:
        raise SystemExit(f"ledger is for release {led.get('release')}; remove {LEDGER} and the parts to pull {a.release}")
    con = connect()
    todo = cells(a.cell)
    done = 0
    for (x0, y0, x1, y1) in todo:
        key = f"{x0}_{y0}"
        if key in led["cells"]:
            continue
        part = os.path.join(PARTS, f"{key}.parquet")
        t0 = time.time()
        con.execute(f"COPY ({SQL.format(path=BUCKET.format(rel=a.release), x0=x0, x1=x1, y0=y0, y1=y1)}) TO '{part}' (FORMAT PARQUET, COMPRESSION ZSTD)")
        row = con.execute(f"SELECT count(*) FROM read_parquet('{part}')").fetchone()
        n = row[0] if row else 0
        led["cells"][key] = {"n": n, "s": round(time.time() - t0), "bytes": os.path.getsize(part)}
        with open(LEDGER, "w", encoding="utf-8") as fh:
            json.dump(led, fh, indent=1)
        print(f"cell {key}: {n:,} buildings in {time.time() - t0:.0f}s ({os.path.getsize(part) / 1e6:.1f} MB)", flush=True)
        done += 1
        if a.limit and done >= a.limit:
            break
    left = [c for c in todo if f"{c[0]}_{c[1]}" not in led["cells"]]
    total = sum(v["n"] for v in led["cells"].values())
    with open(META, "w", encoding="utf-8") as fh:
        json.dump({"source": "Overture Maps buildings theme", "release": a.release, "licence": "ODbL",
                   "cells": len(led["cells"]), "cells_left": len(left), "buildings": total,
                   "pulled": time.strftime("%Y-%m-%d")}, fh, indent=1)
    print(f"{len(led['cells'])} of {len(todo)} cells, {total:,} buildings; {len(left)} cells left")


if __name__ == "__main__":
    main()

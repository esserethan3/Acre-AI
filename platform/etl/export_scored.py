#!/usr/bin/env python3
"""
Export scored parcels to GeoJSON for the map — parcels ⨝ parcel_scores.

Two paths, one output shape (app/scored_<county>.geojson):

  # from the live database (the real stack; needs psycopg2 + a loaded/scored DB)
  python3 etl/export_scored.py --county Comal --strategy develop_and_sell_lots

  # DB-free: score cad_local directly and export — no Docker/PostGIS needed,
  # so the map has real engine output the moment txgio_pull.py has run.
  python3 etl/export_scored.py --county Llano --from-cad

Both emit the best parcels first (gates passed, STANDARD conduct only — SENSITIVE
distress signals stay OUT of the ranked map), capped by --limit so the map stays
snappy. The feature builder is pure and unit-tested without a database.
"""

from __future__ import annotations
import os, sys, json, glob, argparse

sys.path.insert(0, os.path.dirname(__file__))                       # load_cad_local, score_to_db
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))


# ---- pure GeoJSON builder (no DB, unit-tested) ------------------------------

def feature_from(row: dict, rank: int) -> dict:
    """A joined parcels⨝parcel_scores row -> a GeoJSON Feature.

    `row["geometry"]` is a parsed GeoJSON geometry dict (Point today from a
    centroid, Polygon later from full parcel boundaries). Properties match what
    app/index.html reads."""
    return {
        "type": "Feature",
        "geometry": row["geometry"],
        "properties": {
            "rank": rank,
            "apn": row.get("apn"),
            "score": row.get("score"),
            "band_lo": row.get("band_lo"),
            "band_hi": row.get("band_hi"),
            "owner": row.get("owner_name"),
            "acres": _round(row.get("gross_acres"), 2),
            "land_val": _num(row.get("land_value")),
            "conduct": row.get("conduct"),
            "water": _round(row.get("water"), 0),
            "physical": _round(row.get("physical"), 0),
            "entitlement": _round(row.get("entitlement"), 0),
            "financial": _round(row.get("financial"), 0),
            "location": _round(row.get("location"), 0),
            "acquisition": _round(row.get("acquisition"), 0),
        },
    }


def _round(v, n):
    return None if v is None else round(float(v), n) if n else int(round(float(v)))


def _num(v):
    return None if v is None else float(v)


def collection(features: list[dict]) -> dict:
    return {"type": "FeatureCollection", "features": features}


def _passes(rec: dict) -> bool:
    """Ranked-map eligibility: gate-clean, not SENSITIVE, has a real score."""
    return bool(rec.get("gates_passed")) and rec.get("conduct") != "SENSITIVE" \
        and rec.get("score") is not None


# ---- DB path (psycopg2, lazy) -----------------------------------------------

_SELECT = """
SELECT p.apn, p.county, ST_AsGeoJSON(p.geom) AS geom_json, p.gross_acres,
       p.owner_name, p.land_value,
       s.score, s.band_lo, s.band_hi, s.gates_passed, s.conduct,
       s.water, s.physical, s.entitlement, s.financial, s.location, s.acquisition
FROM parcels p JOIN parcel_scores s USING (apn)
WHERE p.county = %s AND s.strategy = %s AND p.geom IS NOT NULL
ORDER BY s.score DESC NULLS LAST
LIMIT %s
"""


def export_from_db(county: str, strategy: str, limit: int) -> dict:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    from load_cad_local import connect
    conn = connect(); cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute(_SELECT, (county, strategy, limit))
    feats, rank = [], 0
    for row in cur:
        row = dict(row)
        if not _passes(row):
            continue
        row["geometry"] = json.loads(row.pop("geom_json"))
        rank += 1
        feats.append(feature_from(row, rank))
    conn.close()
    return collection(feats)


# ---- DB-free path: score cad_local directly ---------------------------------

def export_from_cad(county: str, strategy: str, limit: int, cad_dir: str) -> dict:
    """Score a county's cad_local parcels in memory and export the top N. Same
    output as the DB path; lets the map show real engine output with no database."""
    from load_cad_local import record_to_row, COLUMNS
    from landspec import load
    import score_to_db as s2d
    spec = load(os.path.join(cad_dir, "..", "county_rules.yaml"))
    path = os.path.join(cad_dir, f"{county}.json")
    with open(path) as fh:
        data = json.load(fh)

    scored = []
    for apn, rec in data.items():
        if not isinstance(rec, dict):
            continue
        row = dict(zip(COLUMNS, record_to_row(county, apn, rec)))
        if row["lon"] is None or row["lat"] is None:
            continue                                   # no centroid -> nothing to map
        sc = s2d.score_row(spec, row, strategy)
        if not _passes(sc):
            continue
        merged = {**row, **sc, "owner_name": row.get("owner_name"),
                  "geometry": {"type": "Point", "coordinates": [row["lon"], row["lat"]]}}
        scored.append(merged)

    scored.sort(key=lambda r: r["score"], reverse=True)
    feats = [feature_from(r, i + 1) for i, r in enumerate(scored[:limit])]
    return collection(feats)


# ---- CLI --------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="Export scored parcels to GeoJSON for the map.")
    ap.add_argument("--county", required=True)
    ap.add_argument("--strategy", default="develop_and_sell_lots")
    ap.add_argument("--limit", type=int, default=500, help="max parcels (best first)")
    ap.add_argument("--from-cad", action="store_true",
                    help="score cad_local directly instead of reading the database")
    ap.add_argument("--cad-dir", default=os.path.join(
        os.path.dirname(__file__), "..", "..", "cad_local"))
    ap.add_argument("--out", help="output path (default app/scored_<county>.geojson)")
    args = ap.parse_args()

    if args.from_cad:
        fc = export_from_cad(args.county, args.strategy, args.limit,
                             os.path.abspath(args.cad_dir))
    else:
        fc = export_from_db(args.county, args.strategy, args.limit)

    out = args.out or os.path.join(os.path.dirname(__file__), "..", "app",
                                   f"scored_{args.county.lower()}.geojson")
    out = os.path.abspath(out)
    with open(out, "w") as fh:
        json.dump(fc, fh)
    print(f"wrote {len(fc['features'])} scored parcels -> {out}")


if __name__ == "__main__":
    main()

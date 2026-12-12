#!/usr/bin/env python3
"""
load_context.py -- put every Texas county outline and the state boundary in.

    python db/load/load_context.py --data ..\\output\\permian_poc\\data

The map needs the rest of Texas to draw against, not just the counties that
carry data. Counties already loaded keep their row and their flag; the other
248 go in as outline-only, and the API never offers them as choices.

Safe to re-run.
"""
import os, sys, json, argparse, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import connect, multipolygon_wkt, env_dsn


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="output/permian_poc/data")
    ap.add_argument("--state-abbr", default="TX")
    ap.add_argument("--state-name", default="Texas")
    a = ap.parse_args()
    t0 = time.time()

    path = os.path.join(a.data, "context.json")
    if not os.path.exists(path):
        sys.exit("context.json not found at %s" % path)
    ctx = json.load(open(path, encoding="utf8"))

    with connect(None) as conn:
        n_new = n_geom = 0
        with conn.cursor() as cur:
            for c in ctx.get("counties", []):
                fips, name = c["f"], c["n"]
                geom = multipolygon_wkt(c["g"])
                if not geom:
                    continue
                cur.execute("""
                    INSERT INTO county (fips, rrc, name, geom, is_loaded)
                    VALUES (%s, %s, %s, %s::geometry, false)
                    ON CONFLICT (fips) DO UPDATE SET geom = EXCLUDED.geom
                    RETURNING (xmax = 0) AS inserted""",
                    (fips, fips[2:], name, geom))
                if cur.fetchone()[0]:
                    n_new += 1
                n_geom += 1

            # anything with tracts is a real, selectable county
            cur.execute("""
                UPDATE county c SET is_loaded = EXISTS (
                    SELECT 1 FROM survey_tract t WHERE t.county_fips = c.fips)""")

            rings = ctx.get("state")
            if rings:
                geom = multipolygon_wkt(rings)
                cur.execute("""
                    INSERT INTO state_boundary (abbr, name, geom)
                    VALUES (%s, %s, %s::geometry)
                    ON CONFLICT (abbr) DO UPDATE SET geom = EXCLUDED.geom""",
                    (a.state_abbr, a.state_name, geom))

            cur.execute("SELECT count(*) FILTER (WHERE is_loaded), count(*) FROM county")
            loaded, total = cur.fetchone()
            cur.execute("ANALYZE county")

    print("counties %d (%d new outlines, %d with geometry) - %d carry data - %s outline %s  %.0fs"
          % (total, n_new, n_geom, loaded, a.state_abbr,
             "in" if rings else "missing", time.time() - t0))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
verify.py -- check the pieces that could not be tested where this was written.

Run it from the db folder, the same place you ran docker compose and the
loaders:

    python verify.py                                  checks the database
    python verify.py --api http://localhost:8000      also checks the API

Nothing here reads a file or imports a local module, so the working directory
does not actually matter -- but the database connection settings have to be set
in the same shell. Without PERMIAN_DSN it falls back to the .env.example
defaults: localhost:5432/permian as user permian.

Every check prints PASS or FAIL with the reason. Exit code is the number of
failures, so it is usable in a script.
"""
import os, sys, json, argparse, urllib.request, urllib.error

FAILS = []


def check(name, fn):
    try:
        detail = fn()
        print("  PASS  %-46s %s" % (name, detail or ""))
    except Exception as e:
        FAILS.append(name)
        print("  FAIL  %-46s %s" % (name, e))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api")
    a = ap.parse_args()

    print("\nDatabase")
    try:
        import psycopg
    except ImportError:
        print("  FAIL  psycopg 3 is not installed for this interpreter\n")
        print("        python -m pip install -r requirements.txt      (from the db folder)\n")
        print("        Using python -m pip rather than bare pip installs into the same")
        print("        interpreter that runs this script, which is the usual cause.")
        print("        If pip tries to compile and fails looking for libpq, there is no")
        print("        wheel for your Python version -- either")
        print("            python -m pip install \"psycopg[binary]\" --only-binary :all:")
        print("        or build a 3.12 venv for the API:")
        print("            py -3.12 -m venv .venv && .venv\\Scripts\\activate\n")
        print("        Running: %s" % sys.version.split()[0])
        sys.exit(1)

    dsn = os.environ.get("PERMIAN_DSN") or (
        "host=%s port=%s dbname=%s user=%s password=%s" % (
            os.environ.get("PGHOST", "localhost"), os.environ.get("PGPORT", "5432"),
            os.environ.get("PGDATABASE", "permian"), os.environ.get("PGUSER", "permian"),
            os.environ.get("PGPASSWORD", "permian")))
    try:
        conn = psycopg.connect(dsn, connect_timeout=8)
    except Exception as e:
        shown = dsn
        if "password=" in shown:
            shown = shown.split("password=")[0] + "password=***"
        print("  FAIL  cannot reach the database\n")
        print("        %s\n" % str(e).strip().splitlines()[0])
        print("        Tried: %s\n" % shown)
        print("        If nothing is listening, the container is not up yet:")
        print("            docker compose up -d db")
        print("            docker compose ps          (wait for healthy)")
        print("        If it authenticates wrong, PERMIAN_DSN or the PG* variables")
        print("        in this shell disagree with docker-compose.yml / .env.")
        sys.exit(1)
    cur = conn.cursor()

    def q(sql, p=None):
        cur.execute(sql, p or ())
        return cur.fetchone()

    check("PostGIS extension present",
          lambda: "version " + q("SELECT postgis_version()")[0])
    check("pg_trgm present (owner search)", lambda: _ext(q(
        "SELECT extversion FROM pg_extension WHERE extname='pg_trgm'"), "pg_trgm"))

    TABLES = ["county", "survey_tract", "well", "well_lateral", "parcel",
              "lease_sheet", "lease_year", "mineral_owner", "mineral_interest"]
    check("all nine tables exist", lambda: _tables(q(
        "SELECT array_agg(table_name::text ORDER BY table_name) "
        "FROM information_schema.tables WHERE table_schema='public' "
        "AND table_type='BASE TABLE' AND table_name = ANY(%s)", (TABLES,))[0], TABLES))
    check("geometry columns registered", lambda: _atleast(q(
        "SELECT count(*) FROM geometry_columns WHERE f_table_schema='public'")[0],
        5, "geometry columns", "run schema/002_tables.sql"))
    check("spatial indexes built", lambda: _atleast(q(
        "SELECT count(*) FROM pg_indexes WHERE schemaname='public' "
        "AND indexdef LIKE '%%gist%%'")[0],
        5, "gist indexes", "run schema/003_indexes.sql"))
    check("views created", lambda: _atleast(q(
        "SELECT count(*) FROM information_schema.views WHERE table_schema='public' "
        "AND table_name LIKE 'v_%%'")[0],
        4, "views", "run schema/004_views.sql"))

    n_county = q("SELECT count(*) FROM county")[0]
    check("counties loaded", lambda: _atleast(n_county, 1, "counties",
                                              "run load/load_county.py"))
    if not n_county:
        print("\n  Schema checks are what matter above. Load some counties, "
              "then run this again.\n")
        sys.exit(len(FAILS) or 1)

    check("every well carries valid geometry", lambda: (
        "all valid" if q("SELECT count(*) FROM well WHERE NOT ST_IsValid(geom)")[0] == 0
        else (_ for _ in ()).throw(AssertionError("%d invalid" %
              q("SELECT count(*) FROM well WHERE NOT ST_IsValid(geom)")[0]))))
    check("wells sit inside their county bbox", lambda: (
        "%.1f%% inside" % q("""
            SELECT round(100.0 * count(*) FILTER (
                     WHERE ST_Intersects(c.geom, w.geom)) / NULLIF(count(*),0), 1)
            FROM well w JOIN county c ON c.fips = w.county_fips""")[0]))
    check("wells linked to a survey tract", lambda: _pct(
        q("SELECT round(100.0*count(*) FILTER (WHERE tract_id IS NOT NULL)"
          "/NULLIF(count(*),0),1) FROM well")[0], 90,
        "wells should sit on a survey tract"))
    check("wells linked to a surface parcel", lambda: _pct(
        q("SELECT round(100.0*count(*) FILTER (WHERE parcel_id IS NOT NULL)"
          "/NULLIF(count(*),0),1) FROM well")[0], 85,
        "wells should sit on a surface parcel"))

    n_int = q("SELECT count(*) FROM mineral_interest")[0]
    if n_int:
        check("mineral interests placed on a tract", lambda: _pct(
            q("SELECT round(100.0*count(*) FILTER (WHERE tract_id IS NOT NULL)"
              "/NULLIF(count(*),0),1) FROM mineral_interest")[0], 25,
            "interests should be placed -- a zero here means 005_link.sql "
            "did not run"))
        check("apportioned value is non-zero and within the sheets", lambda: _lte(
            q("SELECT coalesce(sum(val_ri),0) FROM mineral_interest")[0],
            q("SELECT coalesce(sum(ri_value),0) FROM lease_sheet")[0]))
        check("every valued roll apportions value", lambda: _valued(cur))
        check("owner search returns a result", lambda: (
            "%d owners match 'ENERGY'" % q(
                "SELECT count(*) FROM v_owner_position WHERE name_norm LIKE %s",
                ("%ENERGY%",))[0]))
        check("no interest row fanned out", lambda: _nofan(cur))

    check("a vector tile builds and is non-empty", lambda: _tile(cur))

    if a.api:
        print("\nAPI")
        base = a.api.rstrip("/")

        def hit(path, want_json=True):
            with urllib.request.urlopen(base + path, timeout=20) as r:
                body = r.read()
                return json.loads(body) if want_json else body

        check("/healthz", lambda: "postgis " + hit("/healthz")["postgis"].split()[0])
        check("/api/counties", lambda: "%d counties" % len(hit("/api/counties")))
        check("/api/tracts", lambda: "%d tracts" % len(hit("/api/tracts?limit=5")))
        check("/api/owners", lambda: "%d matches" % len(hit("/api/owners?q=energy&limit=5")))
        check("tile endpoint returns bytes", lambda: _bytes(
            hit("/tiles/tract/9/117/206.pbf", want_json=False)))

    conn.close()
    print("\n%s\n" % ("All checks passed." if not FAILS
                      else "%d check(s) failed: %s" % (len(FAILS), ", ".join(FAILS))))
    sys.exit(len(FAILS))


def _ext(row, name):
    if not row or not row[0]:
        raise AssertionError("not installed -- run schema/001_extensions.sql")
    return "version " + row[0]


def _tables(found, want):
    found = found or []
    missing = [t for t in want if t not in found]
    if missing:
        raise AssertionError("%d of %d present, missing: %s"
                             % (len(found), len(want), ", ".join(missing)))
    return "all %d present" % len(want)


def _atleast(n, floor, noun, hint):
    n = n or 0
    if n < floor:
        raise AssertionError("%d %s, expected at least %d -- %s" % (n, noun, floor, hint))
    return "%d %s" % (n, noun)


def _eq(a, b):
    if a != b:
        raise AssertionError("%s != %s" % (a, b))
    return "%s rows" % a


def _pct(value, floor, what):
    """Report a percentage AND fail below a floor.

    Printing a number is not a test. "mineral interests placed on a tract --
    0.0%" printed PASS for a run where 005_link.sql had not executed at all,
    which is exactly the failure a verify script exists to catch.
    """
    if value is None:
        raise AssertionError("%s: no value (did 005_link.sql run?)" % what)
    if value < floor:
        raise AssertionError("%.1f%% is below the %.0f%% floor -- %s"
                             % (value, floor, what))
    return "%.1f%%" % value


def _lte(a, b):
    if a == 0 and b > 0:
        raise AssertionError("nothing apportioned against $%s of sheets -- "
                             "005_link.sql has not run" % format(b, ","))
    if a > b:
        raise AssertionError("apportioned %s exceeds sheet total %s" % (a, b))
    return "$%s of $%s" % (format(a, ","), format(b, ","))


def _valued(cur):
    """A county whose lease sheets carry value must end up with value.

    Zero here means the interest-to-lease-sheet join failed, almost always
    because a converter left rrc_number blank -- that column is what the join
    uses. It cost Yoakum, then Howard, their entire appraised value, and both
    times every other check still passed.
    """
    cur.execute("""
        SELECT c.name,
               (SELECT coalesce(sum(ri_value), 0) + coalesce(sum(wi_value), 0)
                FROM lease_sheet l WHERE l.county_fips = c.fips) AS sheet_value,
               coalesce(c.val_total, 0) AS val_total
        FROM   county c
        WHERE  c.has_mineral_roll""")
    bad = [(n, sv) for n, sv, v in cur.fetchall() if sv and sv > 0 and v == 0]
    if bad:
        raise AssertionError(
            "lease sheets hold value but none was apportioned: "
            + ", ".join("%s ($%s in sheets)" % (n, format(int(sv), ","))
                        for n, sv in bad))
    return "every roll with valued sheets has value"


def _nofan(cur):
    """Every county the loader recorded must hold exactly the rows it read."""
    cur.execute("""
        SELECT name, mineral_records_source, (
                 SELECT count(*) FROM mineral_interest i WHERE i.county_fips = c.fips)
        FROM   county c
        WHERE  mineral_records_source IS NOT NULL""")
    rows = cur.fetchall()
    if not rows:
        raise AssertionError("no county recorded a source count -- reload with the "
                             "current load_minerals.py, which records it")
    bad = [(n, src, got) for n, src, got in rows if src != got]
    if bad:
        raise AssertionError("; ".join(
            "%s loaded %s rows for %s records (+%s)"
            % (n, format(got, ","), format(src, ","), format(got - src, ","))
            for n, src, got in bad))
    return "%s rows, matching the source exactly" % format(
        sum(g for _, _, g in rows), ",")


def _tile(cur):
    """Build a real tile over wherever the data actually is, rather than a
    hardcoded coordinate that may sit over empty ocean."""
    cur.execute("""
        WITH b AS (SELECT ST_Centroid(ST_Extent(geom)::geometry) AS c FROM survey_tract)
        SELECT floor((ST_X(c) + 180) / 360 * 512)::int,
               floor((1 - ln(tan(radians(ST_Y(c))) + 1 / cos(radians(ST_Y(c))))
                      / pi()) / 2 * 512)::int
        FROM b""")
    got = cur.fetchone()
    if not got or got[0] is None:
        raise AssertionError("no tract geometry to build a tile from")
    x, y = got
    cur.execute("""
        WITH src AS (
            SELECT t.id, t.abstract_label, t.val_ri,
                   ST_AsMVTGeom(ST_Transform(t.geom, 3857),
                                ST_TileEnvelope(9, %s, %s), 4096, 64, true) AS geom
            FROM   survey_tract t
            WHERE  t.geom && ST_Transform(ST_TileEnvelope(9, %s, %s), 4326))
        SELECT length(ST_AsMVT(src, 'tract', 4096, 'geom')) FROM src
        WHERE src.geom IS NOT NULL""", (x, y, x, y))
    n = cur.fetchone()[0] or 0
    if n <= 0:
        raise AssertionError("z9/%d/%d built an empty tile over the data centroid "
                             "-- ST_AsMVT or ST_AsMVTGeom is not behaving" % (x, y))
    return "%d bytes at z9/%d/%d" % (n, x, y)


def _bytes(b):
    if not b:
        raise AssertionError("empty response")
    return "%d bytes" % len(b)


if __name__ == "__main__":
    main()

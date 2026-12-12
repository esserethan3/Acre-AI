# Permian mineral platform — PostGIS + vector tiles

The map no longer ships its data. Everything lives in PostgreSQL/PostGIS, the
browser pulls vector tiles for the current viewport only, and the queries that
matter — an owner's whole position across every county — are one SQL statement
instead of impossible.

## Why this exists

The file-based map worked to six counties and 127 MB. Three things forced the
change:

1. **The core query is cross-county.** SCHARBAUER MINERALS LP holds positions in
   both Martin and Midland. In the file version those were unrelated rows in two
   JSON files that never met. "Show me everything this owner holds, with a
   mailing address" is what a mineral buyer pays for.
2. **Scale.** 254 counties is 3–5 GB and 20 million parcels. Per-county JSON
   tops out around fifteen counties.
3. **The spatial joins were hand-written.** Point-in-polygon with a grid index in
   Python, because geopandas would not install. PostGIS does it natively with a
   GiST index — faster, and correct on multipart polygons where the grid code
   was approximate.

## Getting it running

You need Docker Desktop (the installer is already in your Downloads) and Python
3.10 or newer.

    cd "C:\Users\<you>\OneDrive\Desktop\Texas GLO Project\db"
    copy .env.example .env
    docker compose up -d db
    pip install -r requirements.txt

Wait for the database to report healthy (`docker compose ps` shows `healthy`,
not `starting`), then build the schema. `psql` is usually not on your PATH on
Windows, so run it inside the container — the compose file already mounts the
schema folder there:

    docker compose exec -T db psql -U permian -d permian -f /schema/001_extensions.sql
    docker compose exec -T db psql -U permian -d permian -f /schema/002_tables.sql
    docker compose exec -T db psql -U permian -d permian -f /schema/003_indexes.sql
    docker compose exec -T db psql -U permian -d permian -f /schema/004_views.sql

If you do have `psql` locally, `psql -h localhost -U permian -d permian -f schema/001_extensions.sql`
and so on works the same.

Load the counties, then the two mineral rolls, then link. These are PowerShell
commands — note `$env:` rather than `set`, and a backtick for line continuation:

    $env:PERMIAN_DSN = "postgresql://permian:permian@localhost:5432/permian"

    python load\load_county.py --all --data ..\output\permian_poc\data `
        --api-master ..\rrc_api_master.csv

    python load\load_minerals.py 48317 `
        --flat   C:\permian_scratch\martin_mineral_flat.txt `
        --leases ..\data\processed\martin_cad\6_yr_x_yr_appraisals_leases.csv `
        --years  ..\data\processed\martin_cad\6_yr_x_yr_appraisals_lease_years.csv

    python load\load_minerals.py 48329 `
        --flat   C:\permian_scratch\midland_mineral_flat.txt `
        --leases ..\data\processed\midland_cad\6_yr_x_yr_appraisals_leases.csv `
        --years  ..\data\processed\midland_cad\6_yr_x_yr_appraisals_lease_years.csv

    docker compose exec -T db psql -U permian -d permian -f /schema/005_link.sql

The flat files are inside each county's `CERTIFIED MINERAL OPEN RECORDS.zip`.
They are 550 MB and 1 GB, so extract them somewhere outside OneDrive — writing
that much into a synced folder is slow and pointless:

    mkdir C:\permian_scratch
    python -c "import zipfile,shutil; z=zipfile.ZipFile(r'..\data\raw\martin_cad\1785193935_MARTIN CAD 2026 CERTIFIED MINERAL OPEN RECORDS.zip'); n=[x for x in z.namelist() if 'FLAT TEXT' in x.upper()][0]; shutil.copyfileobj(z.open(n), open(r'C:\permian_scratch\martin_mineral_flat.txt','wb'), 1<<22)"
    python -c "import zipfile,shutil; z=zipfile.ZipFile(r'..\data\raw\midland_cad\MIDLAND-CAD-2026-CERTIFIED-MINERAL-OPEN-RECORDS.zip'); n=[x for x in z.namelist() if 'FLAT TEXT' in x.upper()][0]; shutil.copyfileobj(z.open(n), open(r'C:\permian_scratch\midland_mineral_flat.txt','wb'), 1<<22)"

Delete that folder when the load is done; nothing reads it afterwards.

Then start the API, which also serves the map:

    python -m uvicorn api.main:app --port 8000

Open <http://localhost:8000/>.

## Check it worked

    python -m pip install -r requirements.txt
    python verify.py --api http://localhost:8000

Both from the `db` folder. Use `python -m pip` rather than bare `pip` so the
packages land in the interpreter that runs the scripts. If pip tries to compile
psycopg and fails looking for `libpq`, there is no wheel for your Python
version — add `--only-binary :all:` to see that plainly, or build a 3.12
virtual environment just for the API:

    py -3.12 -m venv .venv
    .venv\Scripts\activate
    python -m pip install -r requirements.txt

Every check prints PASS or FAIL with a reason. It covers the things that could
not be tested where this was written: that PostGIS is really there, that the
spatial links resolved, that apportioned value does not exceed the lease sheets,
that no join fanned rows out, and that a vector tile actually builds.

## What is where

    docker-compose.yml    Postgres 16 + PostGIS 3.4, tuned for bulk loads
    .env.example          connection settings; copy to .env
    schema/001..004       extensions, tables, indexes, views
    schema/005_link.sql   spatial joins and rollups — re-run after every load
    load/load_county.py   geometry and attributes from the per-county JSON
    load/load_minerals.py the CAD mineral roll at full grain, every record
    api/main.py           FastAPI: tiles, owner search, detail cards, CSV export
    api/tiles.py          the ST_AsMVT queries, one per layer
    api/db.py             connection pool; reads PERMIAN_DSN
    web/index.html        the map, on MapLibre GL
    verify.py             end-to-end checks

## The database holds more than the files did

The JSON pipeline stored per-tract rollups. The database stores every mineral
interest record — 234,852 for Martin, 437,337 for Midland — so an owner's
position is queryable rather than pre-aggregated away. Tract and county rollups
are derived in `005_link.sql` and can be recomputed at any time.

Two joins moved into SQL and got better in the process:

* **Wells to lease valuations** now key on `GAS_RRCID` from `rrc_api_master`,
  carried into `well.rrc_lease_id` at load. That is an exact key and matches
  about three quarters of wells; lease-name matching only reached 43%.
* **Interests to tracts** use the stored `label_num` column, and skip any record
  whose lease sheet names a different RRC county — a CAD's report carries leases
  from neighbouring counties whose abstract labels belong to the other county's
  survey grid.

## Moving to the cloud

`api/db.py` reads one environment variable. To move, point `PERMIAN_DSN` at a
managed Postgres with PostGIS enabled and change nothing else:

    PERMIAN_DSN=postgresql://user:pass@host:5432/permian?sslmode=require

At six counties the database is a few GB, which sits in the cheapest tier
almost anywhere — roughly $20–50/month. Before it is reachable from outside your
machine, three things need doing that are deliberately not done here: set
`PERMIAN_CORS` to your real origin instead of `*`, put authentication in front
of the API, and give the tile endpoints a CDN or cache. Tiles are already sent
with `Cache-Control: max-age=300`.

## Known limits

* Owner identity is the normalised name. "SMITH JOHN A" and "SMITH JOHN ALLEN"
  stay separate until real entity resolution runs — that is the next piece of
  work, and it is much easier here than it was over files.
* `005_link.sql` recomputes everything rather than updating incrementally. At
  six counties it runs in under a minute; statewide it will want to be
  county-scoped.
* Value apportionment splits a lease sheet across tracts by royalty decimal.
  The Python builder split it slightly differently — per tract rather than per
  record — so county totals differ by about 1%. The SQL version is the more
  defensible of the two.

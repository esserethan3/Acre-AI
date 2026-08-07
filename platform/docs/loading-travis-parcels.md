> **Superseded.** This page describes the original `data/etl/load_parcels.py`
> route into the old `geoid`/EPSG:4269 schema, both of which were removed in the
> engine/platform merge. Travis County parcels now load via
> `txgio_pull.py Travis` → `platform/etl/load_cad_local.py --county Travis`.
> See `platform/RUN.md`. Kept for the Travis-specific source notes.

---

# Loading Travis County parcels (first real data)

Goal: get real Travis County parcels into the database and onto the map. This is
the first end-to-end run with official, free data — no scraping, no cost.

## Step 1 — Download the parcels file

Travis County publishes its parcels layer on its official open-data hub:

**https://tnr-traviscountytx.opendata.arcgis.com/**

1. Search that site for **"Parcels"**.
2. On the Parcels dataset page, click **Download**.
3. Choose **GeoJSON**. Save it as `travis_parcels.geojson`.

(Statewide alternative: TNRIS StratMap Land Parcels —
https://tnris.org/stratmap/land-parcels.html — same idea, county-by-county.)

> The file may be large (hundreds of MB). That's fine; the loader streams it.

## Step 2 — Start the database

```bash
docker compose up -d
```

## Step 3 — Set up the Python tools (one time)

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r connectors/requirements.txt
```

## Step 4 — See what columns the file has

Every county names its fields differently, so look before loading:

```bash
python data/etl/load_parcels.py --inspect travis_parcels.geojson
```

This prints the real column names (owner, value, acreage, a unique parcel id,
etc.). Open `data/etl/load_parcels.py` and edit the `FIELD_MAP` near the top so
each of our table columns points at the matching column from that list. The
important one is `geoid` — map it to whatever uniquely identifies a parcel
(often `PROP_ID` or `GEOID`).

## Step 5 — Load it

```bash
python data/etl/load_parcels.py travis_parcels.geojson --county Travis
```

## Step 6 — Confirm it landed

```bash
docker compose exec postgis psql -U postgres -d texas_land_gis \
  -c "SELECT county, COUNT(*) FROM parcels GROUP BY county;"
```

You should see a Travis row with a real parcel count.

## Next

Once real parcels are in, the follow-ups are:
- enrich them with flood zone + demographics (`connectors/fema_flood.py`,
  `connectors/census_acs.py`) writing into the `flood_zones` / scoring inputs;
- point the map at live parcels instead of the in-browser demo data;
- run `calculate_opportunity_scores()` against the real rows.

Send me the output of the `--inspect` step and I'll set the `FIELD_MAP` for you.

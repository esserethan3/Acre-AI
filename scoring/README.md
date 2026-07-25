# Scoring a parcel file without a database

`score_parcels.py` runs the Opportunity Score on a **Regrid parcel CSV** in
plain Python — no Docker, no PostGIS. It's the low-friction path: buy a county
export from Regrid, run one command, get a ranked shortlist.

```bash
python scoring/score_parcels.py tx_burnet.csv                 # balanced, top 20
python scoring/score_parcels.py tx_burnet.csv --profile landbank --out scored.csv
```

Why it can skip the database: Regrid's "enhanced" export already includes
everything the score needs on each row — owner mailing address (absentee
signal), land/improvement/total value, acreage, sale date, FEMA flood zone, and
population/housing growth projections. So the same five-component model from
`../data/sql/02_scoring.sql` (motivation, growth, developability, price, minus a
flood penalty) is computed directly from the file.

Same **lenses** as the SQL model — re-rank without changing anything:
`--profile balanced | subdivide | landbank | flip`.

**Size bands.** Parcels are grouped into acreage tiers and ranked *within* each
tier, so small lots compete with small lots and big tracts with big tracts. The
"price/bargain" signal is also computed within the band (a parcel's price-per-
acre is compared to other similar-sized parcels, not the whole county). Default
tiers are 0–10, 10–100, 100–1,000, 1,000–10,000, 10,000+ acres; change them with
`--bands 10,100,1000,10000`.

Absentee detection: out-of-state owners always count; in-state owners count as
absentee if their mailing town isn't in the local set (defaults cover the
Burnet/Llano area — override for other counties with
`--local-cities "town1,town2,..."`).

> This script and the SQL model are two front-ends to the *same* scoring logic.
> Use this one for quick scoring of a Regrid file; use the SQL model when the
> full database is running and you're combining many data sources.

## Enrichment (add flood + growth to free data)

`enrich_parcels.py` adds the two signals a StratMap/CAD file lacks — **FEMA
flood zone** and a **growth score** — from free, no-Regrid sources, so the free
path can score on all five components:

```bash
# get a free Census key (2 min): https://api.census.gov/data/key_signup.html
python scoring/enrich_parcels.py stratmap_burnet.geojson --out enriched.csv --census-key YOUR_KEY
python scoring/score_parcels.py enriched.csv
```

- **flood** — FEMA National Flood Hazard Layer at each parcel point → adds
  `fema_flood_zone` (the scorer's flood penalty). FEMA is public/no-key, but some
  networks block it; use `--no-fema` there.
- **growth** — Census county 5-yr population growth + tract median income →
  `growth_score` (0–100), which the scorer uses directly. Needs a free Census
  key (the data API now enforces it).

Input needs coordinates: a CSV with `lat`/`lon` columns, or a GeoJSON (a parcel
centroid is used).

**Note:** purchased Regrid data is licensed — it's git-ignored on purpose. Keep
parcel CSVs out of the repo.

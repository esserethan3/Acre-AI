# The owned, no-Regrid parcel data route

How to feed the scoring model from **free, public** Texas data instead of a
paid Regrid file. The pipeline (`scoring/score_parcels.py`, `data/etl/`) now
reads these schemas natively, so a free file scores with zero editing.

## The source: TxGIO StratMap Land Parcels

The state's **StratMap** program compiles parcel data from every County
Appraisal District into one standardized statewide layer — and it's **free and
public**. Critically, it includes the value fields we need:

`owner_name`, `mail_addr` / `mail_city` / `mail_stat`, `gis_area` (acreage),
`land_value`, `imp_value`, `mkt_value`, `county`, `prop_id`, plus geometry.

That covers four of the five scoring components (motivation, developability,
price, plus size bands). Sale date and flood zone aren't in it — tenure needs
the CAD roll, and flood we add from our own FEMA connector.

### Verified reality on *how* to get it

- **Download (works):** the StratMap parcel file per county from the TxGIO
  DataHub / StratMap page — https://tnris.org/stratmap/land-parcels.html —
  as shapefile or geodatabase (convert to CSV/GeoJSON). This is the reliable
  free route.
- **Live API (gated):** the statewide service at
  `feature.geographic.texas.gov/.../stratmap_land_parcels_48_most_recent` lists
  Query as supported but **rejects every query** from automated clients — the
  same gating TxGIO puts on its DataHub portal. Don't build a live connector
  against it; use the download.
- **Hosted API (queryable but thin):** the ArcGIS Online copy is queryable but
  **stripped of the value and county fields**, so it's not enough on its own.

## County appraisal roll (for what StratMap lacks)

For sale dates, exemptions, and the freshest values, request the roll directly
(public record):
- **Burnet CAD** — https://esearch.burnet-cad.org/ · Public Information Request:
  info@burnetad.org · (512) 756-8291
- **Llano CAD** — https://esearch.llanocad.net/ · (325) 247-3065

## The wired flow

```
1. Download the Burnet StratMap parcel file (free) and export it to CSV/GeoJSON.
2. Score it — no database, no editing:
     python scoring/score_parcels.py stratmap_burnet.csv
   (or load into PostGIS: python data/etl/load_parcels.py stratmap_burnet.geojson --county Burnet)
3. Enrich later from our own free connectors: FEMA flood, Census growth, GLO leases.
```

Same command, same output as the Regrid flow — but on data you fully own and
can build a sellable product on. See `docs/data-sourcing-and-product.md` for the
licensing/product rationale.

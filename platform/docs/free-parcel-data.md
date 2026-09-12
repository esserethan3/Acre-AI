# The owned, no-Regrid parcel data route

How to feed the scoring model from **free, public** Texas data instead of a
paid Regrid file.

> **Updated after the engine/platform merge.** The runnable path is now
> `txgio_pull.py` (repo root) → `cad_local/*.json` → `platform/etl/`. The
> scripts this page originally referenced (`scoring/score_parcels.py`,
> `data/etl/`) were a second, competing implementation and have been removed —
> see `docs/MERGE-PLAN.md` and `platform/RUN.md`. The source background below is
> still accurate and worth reading.

## The source: TxGIO StratMap Land Parcels

The state's **StratMap** program compiles parcel data from every County
Appraisal District into one standardized statewide layer — and it's **free and
public**. Critically, it includes the value fields we need:

`owner_name`, `mail_addr` / `mail_city` / `mail_stat`, `gis_area` (acreage),
`land_value`, `imp_value`, `mkt_value`, `county`, `prop_id`, plus geometry.

That covers four of the five scoring components (motivation, developability,
price, plus size bands). Sale date and flood zone aren't in it — tenure needs
the CAD roll, and flood we add from our own FEMA connector.

### `gis_area` is not acreage, and has been wrong three separate ways

This is the single least trustworthy field in the source, and every defect in
it was found by something downstream making an impossible claim rather than by
reading the data.

1. **Wrong unit (Travis).** The field arrived in ft² divided by m²/acre —
   off by exactly 10.7639 across all 380,870 parcels. Corrected per county in
   `landingest.STRATMAP_ACRE_FIX`.
2. **Planar area in a projected CRS (51 counties).** `gis_area` is measured in
   whatever plane the shapefile is drawn in, and 51 of 254 counties publish in
   Web Mercator, whose area scale factor is exactly **1/cos²(latitude)** — 30%
   too large at the Rio Grande, 53% in the Panhandle. Measured against 4,622
   Karnes parcels whose true ground area came from their own reprojected
   boundaries: as published, median 1.3047× truth; multiplied by cos²(lat),
   median 1.0001×. Repaired in place by `bulk/acres_repair.py` (527,352
   parcels) and prevented at the converter, which now reads the `.prj`.
3. **Individually impossible values.** Parcels claiming a large share of their
   entire county, one of them 10.2 million acres inside a county of 578,000.
   Repaired: `acres_repair.drop_impossible` nulls any acreage above a quarter
   of the county's published area — a bound set by the largest REAL Texas
   parcel, a King Ranch tract at 13.8% of Kenedy — keeps the claim in
   `_acres_impossible`, and `build_index` refuses the same value and every
   field measured over a window sized by it.

### The `county` column names the file, not the row

`county` and `fips` are **file-level constants**: every one of Comanche's
17,581 rows says `48093 / COMANCHE`, every one of Bexar's 709,541 says
`48029 / BEXAR`. They identify the download and say nothing about any
individual record — which matters because the download itself is not clean.
458 of Comanche's rows carry geometry lying in **Erath or Eastland**, all
stamped COMANCHE, and 398 of those have no `geo_id`, no owner, no legal
description and no situs. Statewide, measured against the full-resolution
county line (`data/boundaries/tx_counties.geojson`) after subtracting the
boundary's own 20.4 m simplification and each parcel's bounding-box slack:

| class | n | what it is |
|---|---:|---|
| `shell_duplicate` | 3,984 | no identity of any kind, and the neighbouring county's own file already holds the same ground |
| `attributed_stray` | 2,064 | an owner, a legal description, a median 59 m out — a real parcel on a county line |
| `shell_orphan` | 1,366 | the same absence of identity, and nobody else holds the ground |
| `keyed_no_identity` | 240 | a district account number and nothing behind it, median 4.3 km |
| `outside_texas` | 13 | attributed, in no Texas county — the Red River and the Rio Grande, not a defect |

The two shell classes are marked `_quarantine` by `bulk/county_repair.py`
(and at ingest by `etl/stratmap_convert.py`) and kept out of the statewide
index; nothing is deleted, nothing is reassigned on a centroid, and
`bulk/county_audit.py` re-segments the finding on demand. See
[`texas-map.md`](texas-map.md) for why the display county layer cannot answer
this and `data/boundaries/` exists.

`legal_area` is a **character** field — `'68.691 a'`, not `68.691` — so it
needs parsing, and it is a different measurement (the district's stated legal
acreage, not the geometry's). It agrees with truth about as well as the
corrected `gis_area` and is the fallback where `gis_area` is absent.

A fourth problem is open: a tail of counties still claims 2× to 15× their own
area after all of the above, which is very likely one tract carried once for
the surface and again per mineral or royalty interest. `bulk/acreage_audit.py`
reports it and deliberately does not diagnose it.

**Why the value screen barely moved when this was fixed.** Re-screening all 51
corrected counties changed the lead count in exactly one (Montague, 1,243 →
1,063). A screen that compares a parcel to its own neighbourhood's median —
computed the same wrong way — is immune to a uniform scale error, which is
precisely why these survived so long. The correction matters wherever a number
is *absolute*: lots by right, $/acre quoted to a buyer, and any search radius
that scales with parcel size.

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
1. Pull Burnet parcels for free: python3 txgio_pull.py Burnet   -> cad_local/Burnet.json
2. Score it — no database, no editing:
     python3 platform/etl/export_scored.py --county Burnet --from-cad   # (see RUN.md)
   (or load into PostGIS: python3 platform/etl/load_cad_local.py --county Burnet)
3. Enrich later from our own free connectors: FEMA flood, Census growth, GLO leases.
```

Same command, same output as the Regrid flow — but on data you fully own and
can build a sellable product on. See `docs/data-sourcing-and-product.md` for the
licensing/product rationale.

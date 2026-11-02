# Precipitation normals: the current period, the grid, and the months

`platform/bulk/build_prism_normals.py` → `data/water/prism_normals.json` →
`platform/etl/prismnormals.py` → the `rainfall` line.

## What was held, and what this adds

The rainfall line carried one figure: the 1981–2010 annual normal from TWDB's
NRCS/PRISM shapefile, drawn as one-inch **bands** in a file dated 2014. Three
things were missing, and each one changes what the line can say:

| | before | now |
|---|---|---|
| normal period | 1981–2010 | **1991–2020**, the current period, beside the old one |
| resolution | one-inch bands drawn from a grid | **the 4 km grid itself** (2.5 arc-minute cells) |
| season | annual only | **the twelve months** — warm-season share, wettest and driest months |

The months are the part that matters for a water question. Two tracts with the
same 32-inch year are different propositions when one gets most of it in May
and October storms and the other spreads it evenly; irrigation demand, pond and
tank sizing and the drought-contingency picture all turn on *when*, and a
single annual figure cannot say.

## The source, exactly

| | |
|---|---|
| publisher | PRISM Climate Group, Oregon State University |
| product | 30-year normals, 1991–2020, precipitation (`ppt`), 4 km (`25m` = 2.5 arc-minutes) |
| files | `prism_ppt_us_25m_2020_avg_30y.zip` (annual), `prism_ppt_us_25m_2020MM_avg_30y.zip` (months 01–12) |
| directory | `https://data.prism.oregonstate.edu/normals/us/4km/ppt/monthly/` |
| dataset version | M4, created 2022-11-29 (from each zip's `info.txt`) |
| format | GeoTIFF, EPSG:4269, 0.041667° cells, millimetres, nodata −9999 |
| retrieved | 2026-09-21 |
| terms | free for use with attribution to the PRISM Climate Group |

PRISM's own documentation says the 30-year normals are **not** served by its web
service; they are downloaded from the data directory above, and the `fetchData`
route on the main site returns an empty body to a script. The 800 m annual grid
(`prism_ppt_us_30s_2020_avg_30y.zip`, 63 MB) is the finer product; this box had
no disk for it, and the 4 km grid is PRISM's own resampling of it.

## What the store is

A Texas window — 263 rows by 330 columns, lon −107.05 to −93.35, lat 25.75 to
36.65 — of the thirteen CONUS grids, each stored as **int16 tenths of a
millimetre**, little-endian, base64, with the window's affine so a reader
indexes a cell from a coordinate without a raster library. 2.9 MB for all
thirteen layers against 15 MB of float digits. Of the window's 86,790 cells,
61,479 carry a normal; the rest are Mexico and the Gulf, which PRISM does not
model and the store reports as no data rather than zero.

**The store checks itself.** A normal's annual grid *is* the sum of its monthly
grids, so the builder computes the sum on every cell and records the largest
difference; the test refuses a store where it exceeds a millimetre.

## What the line says

> mean annual precipitation about 30 in — the 1981–2010 normal (NRCS/PRISM,
> TX_Precip_1981_2010_NRCS…) for the band the centroid falls in in Llano County;
> … ; PRISM's 1991–2020 normal at this centroid's 4 km cell is 29.1 in a year;
> 66% of it falls May–October, the wettest months are May, June, October (3.7,
> 3.4, 3.4 in) and the driest is January (1.5 in) (PRISM Climate Group, Oregon
> State University, 1991-2020 normals, published 2022-11-29, read 2026-09-21) —
> a 30-year mean over a 4 km cell, not a measurement at the parcel, not a
> forecast and not recharge

**Both periods, never reconciled.** Where the two differ by an inch or more the
line says so — "3 in more than the 1981–2010 band the line opens with, and
neither figure is corrected to the other." A normal that moved between two
periods is information about the climate, not an error in one of the files.

## What a normal is not

A 30-year mean over a 4 km cell. Not a measurement at the parcel, not a
forecast, not this year's rain (the drought line says this week), and **not
recharge**: precipitation minus evapotranspiration is not groundwater recharge
without a validated method, and nothing here subtracts anything. Evaporation
has its own line (TWDB's quadrangle series) and the two are never combined.

## Validated

`platform/etl/test_etl.py`, block `PRISM 1991-2020 precipitation normals`: a
fixture window proves the indexing, the unit conversion, the no-data handling
and the wording; the committed store must reproduce four known climates — the
Hill Country in the thirties of inches, El Paso under twelve, Beaumont in the
sixties, and nothing at all in the Gulf of Mexico — and its annual grid must
equal the sum of its months to within a millimetre on every cell.

## Not done

- **OpenET evapotranspiration** (priority 8's other half): evaluated 2026-09-21.
  CONUS coverage from 2016, monthly, Landsat-scale, ensemble and six models.
  Access is by API key on a free account with a monthly query budget (100
  queries and 50,000 acres per request on the first tier; 400 and 200,000 with
  an Earth Engine account linked; 20 requests a minute, 500 an hour), and the
  Terms of Service permit charging for an application built on it. That budget
  rules out per-parcel calls statewide; the route is a county or region raster
  export per month. **Creating the account is a person's step.** Nothing is
  built until it exists, and when it is, ET is labelled satellite-derived and
  is never subtracted from these normals to produce a "recharge".
- The 800 m grid, when disk allows.

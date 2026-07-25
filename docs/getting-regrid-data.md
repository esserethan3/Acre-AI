# Getting reliable parcel data from Regrid

The reliable, no-scraping way to get parcels (with owner mailing addresses,
acreage, and values) for the scoring model. Regrid sells standardized parcel
data for all 254 Texas counties, sourced from the county offices.

## Buy Burnet + Llano (proof of concept)

1. Go to the Texas store: **https://app.regrid.com/store/us/tx**
2. Open **Burnet County** (and separately **Llano County**).
3. Choose a download format — **CSV** or **GeoJSON** both work with our loader
   (GeoJSON keeps the map boundaries; CSV is the flat table).
4. Purchase and download. For two rural counties this is a small, one-time cost.

## What you get (and why it matters here)

Regrid's standard columns map straight onto the scoring model:

| Regrid column | Feeds |
|---|---|
| `parcelnumb` | parcel id |
| `owner` | owner name |
| `mailadd` / `mail_address3` | **owner mailing address → absentee/motivation** |
| `ll_gisacre` | acreage |
| `landval`, `improvval`, `parval` | developability + price |
| `saledate`, `saleprice` | ownership tenure → motivation |
| geometry (GeoJSON) | the map + flood/infrastructure checks |

The loader (`load_parcels.py`) already recognizes these column names, so a
Regrid file loads with no editing.

## Then hand it to me

Before loading, paste me the **header row** (first line) of the downloaded CSV
— or run `python data/etl/load_parcels.py --inspect <file>` and paste that. I'll
confirm the column mapping is exactly right for the file you actually got
(Regrid occasionally varies field availability by county), and we load it.

> Loading writes into the PostGIS database, which needs the local stack running
> (`docker compose up -d`). That's a separate hurdle from *getting* the data —
> if the Docker setup is a blocker, tell me and we'll find a lower-friction way
> to run the scoring on the file.

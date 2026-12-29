# cad_local — bring-your-own CAD data

For counties with no public REST parcel endpoint (e.g. **Comal**, whose appraisal
data is vendor-hosted behind a license), the engine reads a local export here.

- File name: `<County>.json` (e.g. `Comal.json`), keyed by **APN**.
- Each record uses **either** the dotted field names of a manual parcel file
  (`parcel.*`, `ownership.*`, `location.*` — see `Comal.example.json`) **or** the raw
  CAD / TxGIO StratMap common-schema columns, which are mapped automatically:
  `owner_name` → entity vs. individual, `mail_stat` (or `mail_addr`) → out-of-state,
  `legal_area` + `lgl_area_unit` (or `gis_area` + `gis_area_unit`) → acreage. (`date_acq` is the
  day the State received the county's file, one date for every row, and is not read.)
- **Free source for any county:** TxGIO StratMap "Land Parcels" publishes each county's
  appraisal parcels as a free download (tnris.org / geographic.texas.gov). Export a county,
  key it by APN, drop it here — no license, no per-county code.
- Obtaining/licensing the data is a human step. Once the file exists, that county
  scores like any other — `LocalCadConnector` picks it up automatically.
- Real `<County>.json` files are gitignored (licensed data shouldn't be committed);
  the `.example.json` is kept as the format reference.

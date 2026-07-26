# cad_local — bring-your-own CAD data

For counties with no public REST parcel endpoint (e.g. **Comal**, whose appraisal
data is vendor-hosted behind a license), the engine reads a local export here.

- File name: `<County>.json` (e.g. `Comal.json`), keyed by **APN**.
- Each record uses the same dotted field names as a manual parcel file
  (`parcel.*`, `ownership.*`, `location.*`). See `Comal.example.json`.
- Obtaining/licensing the data is a human step. Once the file exists, that county
  scores like any other — `LocalCadConnector` picks it up automatically.
- Real `<County>.json` files are gitignored (licensed data shouldn't be committed);
  the `.example.json` is kept as the format reference.

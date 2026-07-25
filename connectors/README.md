# Data connectors

Code that pulls external data into Acre-AI. Each connector fetches from one
source and returns plain Python dicts; the ETL layer (see `../data/etl/`) is
what will write those into the PostGIS tables from `../data/sql/`.

## What's here

| File | Source | Status | Cost |
|------|--------|--------|------|
| `fema_flood.py` | FEMA flood zones (NFHL) | ✅ Real, working | Free |
| `census_acs.py` | Census tract + ACS demographics | ✅ Real, working | Free |
| `glo_energy.py` | Texas GLO oil & gas / mineral leases | ✅ Real, working | Free |

All hit **real, public, no-key APIs**, which is why they're the starting point
for the zero-cost MVP. Smoke-test:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r connectors/requirements.txt
python connectors/fema_flood.py
python connectors/census_acs.py
# GLO: Oil & Gas leases in Burnet + Llano counties -> GeoJSON + CSV
python -m connectors.glo_energy --layer 1 --counties Burnet,Llano --out glo_oil_gas.geojson --csv
```

The GLO connector carries the **authoritative layer map** (Oil & Gas = layer 1,
Hard Mineral Leases = 6, Patent Mineral Lands = 19), verified against the live
service, and pages past the 2000-row cap. See its module docstring for the
gotchas (disabled service directory; older AI scripts mislabeled the layers).

> **No local Python?** `../notebooks/glo_pull_colab.ipynb` does the same GLO
> pull in Google Colab — open it in the browser, Run all, and it downloads the
> CSV/GeoJSON. No install, no command line. (GLO's server is slow with automated
> requests, so a pull can take a minute; that's the server, not you.)

> ⚠️ Each connector has a note at the top about the one or two values worth
> verifying against the live service (a FEMA layer number, an ACS vintage year).
> APIs drift; confirm before trusting a batch run.

## Source landscape (the honest version)

This is the assessment distilled from the planning docs, cleaned up to
separate what's actually reachable by API from what isn't. Anything marked
"needs verifying" had specifics invented during planning that must be checked.

### Free, real APIs — build these first

| Source | Provides | Access |
|--------|----------|--------|
| FEMA NFHL | Flood zones | REST (no key) — **done** |
| Census (Geocoder + ACS) | Tract, demographics | REST (no key) — **done** |
| TNRIS / TxGIO | Statewide parcels, imagery | REST + bulk download |
| TxDOT Open Data | Road/infrastructure projects | ArcGIS REST |
| Texas GLO | Land survey / lease layers | ArcGIS REST |
| TWDB | Water district / aquifer boundaries | WFS / REST |

### Paid aggregators — only if the free path falls short

| Source | Provides | Note |
|--------|----------|------|
| ATTOM | National property, valuation, foreclosure | Per-call pricing; you chose the zero-cost path, so this is deferred |
| TaxNetUSA | TX appraisal + tax delinquency | Subscription; deferred |
| TexasFile | Deed/court document images | Subscription; deferred |

### County appraisal / clerk / court data — the hard part

Most Texas counties have **no clean API**. The planning session generated
scraper code for ~25 Hill Country counties, but it relied on **invented URLs
and endpoints** (e.g. a made-up `haystackcad.org` for Hays County, and
`.../export/property_data.csv` bulk links that don't exist), plus
CAPTCHA-solving and proxy rotation. That code is **not committed** — it would
point at dead URLs and carries terms-of-service risk. See
`../docs/architecture/source-catalog.md` for how to approach county data
properly (official bulk data first, verify each site, respect ToS).

## Adding a connector

Keep the shape consistent so the ETL layer can treat them uniformly:

- one class per source, constructor takes config (keys, timeouts);
- methods return plain dicts / lists of dicts — no DB writes here;
- a top-of-file note on anything that needs verifying against the live API;
- a `if __name__ == "__main__":` smoke test.

# Frozen copies of refreshable stores

The ETL suite (`platform/etl/test_etl.py`) pins exact figures from a few stores that the scheduled refreshes rewrite
(`.github/workflows/oilfield-refresh.yml` on `main`, with `platform/refresh.sh`). A refresh changes those figures, so
the checks that pin them read these frozen copies instead: they test the readers and builders against fixed figures,
not against this month's. The live stores are still checked, against their sources, by the golden set
(`platform/etl/goldenparcels.py`) and the re-reads at source.

Each copy is the store as committed on 2026-10-30 (oilfield-water round 5, step 41), byte for byte, but for the names
taken out of four confirming passages of `produced_water_permits.json` on 2026-12-29, by the rule its builder now has.
`gauges.json` and `spring_flow.json.gz` were added in round 6, step 52, as committed before the move to USGS's Water
Data APIs (built 2026-09-18 and 2026-09-22): the move rewrote both stores, and the checks that pin their figures read
these.
`flow_stats.json` was added in round 7, step 63, as committed before the switch to the computed day-of-year statistics
(built 2026-09-16 on WaterServices' tables): the frozen conditions copy's percentile series are that store's. In the suite,
`_frozen(name, module)` opens a copy and points the store's reader module at it, and `_thaw()` points the module back
at the live store once the pinned block is done.

| Copy | Live store | Pinned by |
|---|---|---|
| `twdb_recorder_wells.json.gz` | `data/water/twdb_recorder_wells.json.gz` | the recorder-well checks (well counts, one Dallam well's series, the Kerrville clause) |
| `ghcn_precip.json.gz`, `ghcn_precip_rows.json.gz` | `data/water/ghcn_precip*.json.gz` | the GHCN checks (station accounting, Kerrville's and Thorndale's records) |
| `nclimdiv_county.json.gz`, `nclimdiv_county_rows.json.gz` | `data/water/nclimdiv_county*.json.gz` | the climate-division checks (Kerr County's figures, the drought classes, the divisions' SPI) |
| `gauge_conditions.json.gz`, `gauge_conditions_rows.json.gz` | `data/water/gauge_conditions*.json.gz` | the gauge-condition checks (the class counts, Kerrville's and Austin's days) |
| `produced_water_permits.json` | `data/water/produced_water_permits.json` | the check that names the applications on TCEQ's pending list |
| `bgpz.json` | `data/water/bgpz.json` | the check that TWDB's 2026 zone release keeps the 2019 one's designations |
| `sra.geojson` | `data/overlays/sra.geojson` | the Seismic Response Area checks (the rings, a point's distance outside them) |
| `gauges.json` | `data/water/gauges.json` | the gauge-condition checks' flow sites (the gauge store the frozen conditions copy was built on) |
| `flow_stats.json` | `data/water/flow_stats.json` | the gauge-condition checks' series (each frozen table's series is the one this copy kept) |
| `spring_flow.json.gz` | `data/water/spring_flow.json.gz` | the springflow checks (the 17 records and their catalogued days, Comal Springs' record and days of no flow, San Solomon's two series, the springs-line clause) |

Refreshing a copy is a choice, not upkeep: copy the live store over it when the pinned figures should move. Then re-read
the figures in the checks against the copy's source, and update them.

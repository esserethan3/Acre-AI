# Water evidence per parcel

What the platform can say about the water under and around a parcel, where
each statement comes from, and the line it will not cross: **nearby evidence
is reported as nearby evidence.** A measurement in a well two miles away is
written with its distance, its aquifer and its date. Nothing here says a
parcel's own water is present, absent, safe, unsafe or treatable.

## Layers already on every parcel

| Field(s) | Source | What it is |
|---|---|---|
| `parcel.gcd`, `parcel.major_aquifer`, `parcel.edwards_zone`, `parcel.pgma`, `parcel.lcra_wqz` | TWDB and TCEQ boundaries (`designations_bulk`) | the district that permits wells, the mapped major aquifer, the Edwards zone, the PGMA, LCRA's Water Quality Zone (its septic permits; not its watershed ordinance) |
| `parcel.well_*`, `parcel.wells_1mi`, `parcel.area_well_median_depth_ft`, `parcel.existing_well` | TWDB Submitted Drillers' Reports (`build_wells`, `wellstatus_bulk`, `twdb_wells_bulk`) | how deep neighbours **drilled**, whether a well on the tract has a plugging report See [well-depth.md](well-depth.md): a borehole depth is not a depth to water, a screened interval, a test yield or a sustainable production rate, and `SUPPLY_USES` named a use the layer has never written. |
| `parcel.water_ccn*`, `parcel.sewer_ccn*` | PUC CCN layers (`ccn_bulk`) | who holds the certificate to serve |
| `parcel.district*` | Comptroller special-purpose districts | MUD, WCID and the rest |
| `parcel.stream_*`, `parcel.waterbody_*`, `parcel.wetland_*`, `parcel.flood*` | NHD, NWI, NFHL | surface water, wetlands, flood zones |
| `parcel.water_right_m`, `parcel.water_right_id`, `parcel.outfall_m` | TCEQ | nearest surface-water diversion point and permitted outfall |
| `parcel.hydrologic_group`, `parcel.drainage_class`, `parcel.septic_suitability` | SSURGO | soil hydrology |

## Groundwater observation evidence (`gwdb_bulk`, fields `parcel.gw_*`)

**Source.** The Texas Water Development Board's Groundwater Database (GWDB),
"Full GWDB Database Download" on its Groundwater Data and Well Reports page,
https://www.twdb.texas.gov/groundwater/data/data-well-reports.asp (gwdbrpt.asp until TWDB moved it) — pipe-delimited
tables updated nightly, with a column-description workbook in the zip. The
tables read: WellMain (143,249 wells), the four WaterLevels tables
(2,387,050 measurements), the four WaterQuality tables (2,908,930 analyte
results) and WellTest (7,860 tests). `build_gwdb.py` turns them into
compact parquet tables and a manifest (`data/gwdb/gwdb.meta.json`: the zip's
sha256, size, Last-Modified, retrieval time, row counts, transformation
version). Owner, driller and owner-well-number columns are never read past
the parser; wells are identified by TWDB's StateWellNumber.

TWDB's own disclaimer travels with the data: most well locations are not
verified by state staff and may be inaccurate; users are responsible for
checking accuracy, completeness and currency.

**What a parcel gets.** From `data/gwdb/well_summary.json` (one record per
located well: latest publishable level, trend, latest chemistry per analyte,
latest test), each parcel searches a two-mile radius from its centroid and
reports, independently:

- **Level** — the nearest well holding a publishable measurement, in the
  parcel's mapped major aquifer before any other, recent (within 15 years of
  the download) before old, nearest first inside each tier. Written: distance,
  state well number, the well's aquifer, whether it matches the parcel's,
  depth to water in feet below land surface, the date, the method.
- **Trend** — only at that well, only where at least five calendar years have
  a publishable, unannotated measurement spanning at least ten years within
  the last thirty. Each year is reduced to its median depth first, so a
  recorder logging hourly counts no more than a well read once a year; the
  slope is ordinary least squares of annual median depth on year, in feet per
  year, **positive = depth growing = water level falling**. Written with the
  number of years, the span and the first year. No rule met, no trend.
- **Chemistry** — the nearest sampled well (same tiers; a sample is recent
  within 25 years), then for each analyte the latest result there from samples
  TWDB does not mark as insufficiently purged or contaminated: TDS, chloride,
  nitrate as nitrogen, arsenic, fluoride, uranium, radium 226+228. Units are
  read per row (nitrate as NO3 × 0.2259 to N; arsenic mg/L × 1000 to µg/L).
  A result flagged `<` is censored: the number stored is the reporting limit
  and the analyte is named in `parcel.gw_quality_censored`. Each analyte
  carries its own sample date.
- **Yield** — the nearest tested well's reported yield in gallons per minute
  (a trailing plus in the source becomes `gw_yield_at_least`), drawdown and
  hours, with the test date where the source has one.

Three depths are kept apart and never combined: where the water **stands**
(`gw_level_ft`), how deep drillers **drilled** (`well_depth_ft`,
`area_well_median_depth_ft`) and what a pump test **produced** (`gw_yield_gpm`).

**Statuses.** `parcel.gw_checked_m` = 3,219 is written on every parcel the
pass measured; `parcel.gw_evidence` says which kinds of observation the
radius held (`levels+quality`, `levels`, `quality`, `none`). A county in the
ledger `cad_local/.gwdb_done.json` is *processed*; its parcels are *with
usable evidence* only where `gw_evidence` is not `none`. A parcel without
coordinates is left alone. `parcel.gw_source_vintage` is the download's own
date on every stamped parcel.

**Comparison thresholds** appear in the site line, not in the fields: EPA's
primary MCLs (arsenic 10 µg/L, nitrate 10 mg/L as N, fluoride 4.0 mg/L,
uranium 30 µg/L, combined radium 5 pCi/L) and secondary standards (TDS 500
mg/L, chloride 250 mg/L, fluoride 2.0 mg/L), read from
epa.gov/ground-water-and-drinking-water/national-primary-drinking-water-regulations
and epa.gov/sdwa/secondary-drinking-water-standards-guidance-nuisance-chemicals
on 2026-09-15. Texas adopts them for public systems at 30 TAC §290.104–.105
and §290.118. None applies to a private well by law; the line says "above"
and never "unsafe".

### How the cited wells are built

**Source.** The same GWDB zip's WellCasing, WellFilter and WellBoreHole
tables (`build_gwdb_construction.py` → `data/water/gwdb_construction.json`,
keyed by state well number; the meta records the zip's sha256 and retrieval
time). Casing rows are kept by type: screen, perforated or slotted and open
hole become open intervals with their top and bottom in feet below land
surface; the deepest blank-casing bottom becomes `blank_to`; the first
diameter and material are kept; WellFilter rows become gravel-pack
intervals; the deepest WellBoreHole bottom becomes `bore_to`. Rows without
both depths are dropped and counted in the meta (18,043 casing rows). Owner
and driller columns are never read past the parser.

**What a parcel gets.** Nothing new in the fields. The groundwater evidence
line, which already names the state well number of the nearest measured
well and of the nearest sampled well, appends each one's construction:
"; that well is screened 125–470 ft, blank casing to 125 ft, 16-in steel
(GWDB construction record) — how the well was built, not the aquifer's
thickness or where water stands". A sampled well that is the same well as
the measured one gets one clause; a well without a record gets none.

**What it is not.** A screened interval is where one driller placed screen
in one hole, as reported to TWDB, on the date it was built. It is not the
aquifer's thickness, not the water level (that is the separate depth-to-
water clause with its own date), not the productive zone under the parcel
and not a specification for a new well. A well with only a bore depth had
no casing rows filed, which says nothing about how it was completed.

**The driller's log.** The same zip's WellLithology table
(`build_gwdb_lithology.py` → `data/water/gwdb_lithology.json`; 7,185
wells, 96,232 intervals) holds the driller's own description of each
depth interval, kept verbatim (trimmed to 60 characters) and in filed
order. The evidence line shows the measured well's log after its
construction clause — "; the driller's log at that well: 0–60 ft Top
Soil, Caliche and Sand; 60–85 ft Clay; 85–145 ft Medium Sand; … and 3
more intervals to 470 ft (GWDB lithology record) — one driller's
description of one hole, not the aquifer's extent or what lies under
this parcel". Six intervals are shown and the rest counted. No word in a
log is classified or summed: "sand" is what the driller wrote, not a
water-bearing thickness.

**Scoring.** Nothing in the readiness or persona scores reads these fields.
A populated field is not a better site; a rule that uses this evidence has to
say what a falling level or a censored arsenic result means for a stated
water demand, and that rule does not exist yet.

**Refresh.** `build_gwdb.py` (download and rebuild, ~1 minute), then
`gwdb_bulk.py --summarize`, then `gwdb_bulk.py --counties … --redo`. Counties
the intake chain is working on are stamped after the chain leaves them; the
pass is registered in the chain's pass order for future runs.

## USGS groundwater levels (USGS Water Data API) — the nearest USGS-measured well

**Source.** The USGS Water Data OGC API
(`https://api.waterdata.usgs.gov/ogcapi/v0`): `monitoring-locations`
filtered to Texas groundwater sites of agency USGS, and
`field-measurements` for parameter 72019 (depth to water, feet below land
surface), pulled county by county by `build_usgs_gwlevels.py --fetch` and
summarised per site into `data/water/raw/usgs_gw/<fips>.json` (fetch time,
rows seen, rows skipped). Rows TWDB submitted to USGS (agency TX001) are
skipped: they are TWDB's own measurements and already live in the GWDB
store. `--build` writes `data/water/usgs_gwlevels.json`: per site the
coordinates, USGS national and local aquifer codes, constructed depth,
count of readings, first and last dates, the latest reading and annual
medians; a site whose USGS local name carries a Texas state well number
(YD-58-50-301 → 5850301) is flagged `in_gwdb` when the GWDB wells table
holds that number.

**What a parcel gets.** The `usgs_groundwater` line, read at render time
from the parcel's coordinates: "USGS groundwater: the nearest
USGS-measured site 0.4 mi away (USGS-301237097464801, the same hole the
GWDB store holds as state well 5850301, USGS aquifer code S500EDRTRN,
constructed depth 388 ft) has 643 depth-to-water readings 1949–2026,
latest 196 ft below land surface on 2026-09-01; annual medians 1949–2026
(78 years with readings): 209 ft then 199 ft, shallower; deepest annual
median 231 ft (2011), shallowest 178 ft (1992); 4 such sites within 2 mi
(USGS Water Data API, readings through 2026-09-01, read 2026-09-16) —
field readings at a USGS well, not this parcel's water, not today's
level, not a yield or a supply". Without a site within 2 mi the line says
the network is sparse there and that this is not evidence about the water.

**What it is not.** A reading is one field measurement on one date; an
annual median is the median of that year's readings, not a level for the
year. The same hole can appear in both this store and the GWDB
(cross-referenced, never summed); when the site is the very well the
groundwater evidence line cites (`parcel.gw_level_well`), the line says
so. Nothing here is a yield, a supply, a
permit or a statement about water under the parcel. Nothing scores it.

## Groundwater setting (`gwcontext_bulk`, fields `parcel.aquifer_zone`, `parcel.minor_aquifer`, `parcel.minor_aquifer_zone`, `parcel.gma`, `parcel.brackish_aquifer`, `parcel.gw_context_vintage`)

**Sources.** TWDB's own boundary files, converted by `build_overlays.py`
into `data/overlays/` with a meta sidecar each: the major aquifers the
designations pass already reads (2007 file; polygons carry `AQUIFER` 1 =
outcrop, 2 = subcrop, the coding the shipped `NEW_major_aquifers.lyr` legend
labels; 30 of 139 polygons carry 0, written "unclassified"), the minor
aquifers (Minor_Aquifers_100417, same coding), the Groundwater Management
Areas (TWDB_GMAs_05212021) and the BRACS brackish-aquifer extents
(Texas_brackish_aquifers_2024_nad83). The GMA and minor-aquifer files ship in
TWDB's "GAM" Albers projection and are reprojected to lon/lat on conversion.

**What a parcel gets.** For each mapped major aquifer under the centroid,
whether the parcel is on its outcrop (at the surface, recharging where it
rains) or its downdip (buried, confined, deeper to reach); the minor
aquifer(s) there and their zone; the GMA number — the planning area whose
districts adopt desired future conditions and receive modeled available
groundwater, which says who plans, never how much this parcel may pump; and
whether BRACS maps brackish water in an aquifer somewhere within an extent
that covers the centroid — an extent, not a salinity; the salinity nearest
the parcel is the evidence line's measured TDS. NONE is written where no
polygon holds the centroid, so an absence is a statement, not a blank.

**Modeled available groundwater (MAG) and desired future conditions (DFC)
— read as a county table, said as one.** `build_mag.py` reads TWDB's 2021
joint-planning summaries, one per Groundwater Management Area ("Modeled
Available Groundwater for Relevant Aquifers by County",
twdb.texas.gov/groundwater/dfc/docs/summary/GMA{n}_MAGsbyCounty_2021.pdf),
into `data/mag/mag_2021.csv`: 986 rows over 229 counties and 30 aquifer
groups, each row the MAG in acre-feet a year by decade for an aquifer (often
a subunit — Trinity (Paluxy), Carrizo-Wilcox (Simsboro)), a county, a
regional water planning area and a river basin, with the GAM Run it came
from (21-007 to 21-021). The PDFs come in five row shapes (a name wrapped
below its row, wrapped above it, split around its numbers, a starred county,
an `n/a` decade) and the parser names each; every county name and row count
was reconciled against the text independently of the parser, and each file's
own per-aquifer totals are compared with the sum of its county rows and the
deltas written into `mag.meta.json` — TWDB's totals do not always equal its
county tables (GMA 3's Capitan Reef total 1,388 against three county rows
summing to 381; GMA 12's Brazos River Alluvium 195,984 against two rows
summing to 86,799), and the county row is what is reported for a county. GMA
5's summary URL serves an HTML page, not a PDF; El Paso and Hudspeth get a
"gap in the source" line, not a figure. The DFC summaries are kept with their
adoption dates (the statements themselves are laid out differently in every
GMA — county lists, drawdown grids by district, storage percentages — and
are referenced, not parsed).

Nothing is stamped on a parcel. A MAG belongs to a county-aquifer inside a
GMA, so the `groundwater_planning` site line (`platform/etl/mag.py`) asks
the table at render time with the parcel's county, its GMA (from the
setting pass) and the aquifers mapped under it, sums the subunits, basins and
planning areas per aquifer, and says: "modeled available groundwater, Bell
County, GMA 8 (TWDB 2021 joint planning, GAM Run 21-013): for the aquifer
mapped here — Trinity 18,275 acre-ft/yr (2030–2080) · other aquifers planned
in the county: Edwards (Balcones Fault Zone) 6,469 acre-ft/yr — the
districts' planning quantity for the county-aquifer under the desired future
conditions, adopted 2021-11-04, 2022-07-26: not an allocation to this parcel,
not a permit ceiling for a well here, and not a measurement; the next
planning cycle can change it". A changing figure is given as a span (Harris
County's Gulf Coast 290,584 in 2030 → 228,827 in 2080); a GMA whose table has
no row for the county falls back to the county's rows elsewhere and says so;
a county with no rows is told that its aquifers were not planned as relevant
aquifers there. The line is in the portal's water section, the memo, the
value-lead export and the map popup. No readiness score reads it. The 2026
cycle's DFCs and MAGs are in preparation
(twdb.texas.gov/groundwater/dfc/2026jointplanning.asp); re-running the
builder against the 2026 summaries, once published, is the refresh.

## Research status of the next priorities (2026-09-15)

- **Utility capacity and service constraints.** TCEQ's Drinking Water Watch
  is decommissioned; its replacement, the Drinking Water Viewer
  (dwv.tceq.texas.gov), is a script-only application with no bulk export
  reachable from here. The PUC's Water Utility Database page has moved
  (404). What is reachable and already integrated is EPA SDWIS
  (`build_pws.py`): population served, connections, primary source and
  violations per public water system — reported system size, which is not
  capacity, not tap availability and not a will-serve commitment. Those
  three stay with the water verification workflow's requests.
- **CCN-release screening (Water Code §13.254, §13.2541) — screened.**
  statutes.capitol.texas.gov serves only a script shell here, so the text
  was read from texas.public.law's mirror (its copy accessed 2025-05-26,
  with the amendment history through the 88th Legislature's H.B. 2442 and
  H.B. 4559, 2023): §13.254(a-1) lets the owner of a tract of at least 50
  acres not in a platted subdivision actually receiving service petition
  for expedited release after a written service request the holder refuses,
  cannot meet or conditions improperly; §13.254(a-2) bars a petition inside
  a city of more than 500,000 or its ETJ when the city or its utility holds
  the certificate; §13.2541(b) entitles the owner of a tract of at least 25
  acres not receiving service to streamlined release in a county of at
  least 1.2 million, a county adjacent to one, or a county of more than
  200,000 and less than 233,500 without a 40,000-enrolment university, and
  not in a county of more than 50,500 and less than 52,000. "Population" is
  the 2020 decennial census (Government Code §311.005(3)); read from the
  Census Bureau's TIGERweb Census 2020 layers, the tests reach Harris,
  Dallas, Tarrant, Bexar and Travis, their 28 neighbours less Medina (the
  excluded bracket holds Medina alone), and Smith (the middle bracket holds
  Smith alone) — 33 counties; the six cities over 500,000 are Houston, San Antonio,
  Dallas, Austin, Fort Worth and El Paso. `build_ccn_release.py` writes the
  county table with each county's reason (`data/water/ccn_release.json`);
  `ccnrelease.py` screens a parcel at render time from the stamped water
  and sewer CCNs, the roll's acreage, the county and the city or ETJ, and
  the `ccn_release` site line says which tests the tract meets, which bar
  applies, and what the screen cannot see — whether the tract is receiving
  service or sits in a platted subdivision that is, and the holder's
  compensation. Every rendering ends "a screening … not an entitlement".
  Verify the statute at statutes.capitol.texas.gov before reliance.
- **Surface-water rights — joined; WAM — research.** TCEQ's water-rights
  database (`wractive.xlsx`, 1.0 MB, and `wrinactive.xlsx`; TCEQ's
  Last-Modified 2026-12-21, read 2026-12-30) is read by `build_water_rights.py` into
  `data/water/water_rights.json`: one entry per water right,
  aggregated from its authorization lines per the data dictionary (Seq
  numbers the lines; Divert Amt is the amount authorized for diversion per
  year in acre-feet; priority is a date, or a class on the Rio Grande below
  Amistad), with the instrument, issue date, the sum of the lines'
  diversion, consumptive and storage amounts, uses, earliest and latest
  priority dates, basin, watermaster area and, for inactive rights, the
  status and cancellation date. The owner column is never written. The
  points the environment pass already stamps (`parcel.water_right_m`,
  `parcel.water_right_id`, the viewer's WR_ID such as "P4288" or "C3795")
  join by the instrument AND the number: of the 6,207 distinct ids on the
  15,787 points, 6,190 are in the active workbook, 12 in the inactive one and
  5 in neither (said as "terms unread").
  **A number alone names no right** (found 2026-12-30). TCEQ numbers its
  permits, its certificates of adjudication and its contracts each in a
  series of its own: permit 5452 is a lake in the Colorado basin, certificate
  5452 irrigates on the Rio Grande. Until then the store was kept by the bare
  number, so such pairs were told as one right with their amounts summed. The
  7,693 rights of the two workbooks carry 6,539 numbers, 1,152 of them more
  than one right; of the 842 numbers that a permit shares with a certificate
  762 lie in two river basins. 1,976 of the 6,207 mapped ids, with 5,229 of
  the 15,787 points, carry such a number, and 5,125 points read other terms
  now: 3,864 another diversion, 4,098 another priority date, 2,059 another
  river. The check is TCEQ's own: a mapped point's eleven-digit id begins with
  its right's instrument (1 a permit, 6 a certificate) and basin (two
  digits), and the right lies in that basin for 15,764 of 15,781 points,
  against 13,711 when it was read by the number.
  TCEQ's republication of 2026-12-21 itself moved little: nine rights added,
  two moved to the inactive workbook, and the lines, uses or amounts of nine
  others changed. That of 2026-11-02, 49 days after the
  2026-09-14 version, moved 78 rights from the active workbook to the
  inactive one (73 water supply contracts and 5 temporary permits, 77
  marked expired and one cancelled, between 2014 and 2026), added one (a
  temporary permit that expired in 2017, whose point had read as "terms
  unread") and changed the lines, uses, amounts, basin or priority of 18
  active ones, 16 of them at stamped points. The `water_rights` site line
  reads the join at render
  time and words every rendering as a neighbour's right that confers nothing
  on the parcel; availability to appropriate or buy is left to TCEQ and the
  Water Availability Models. WAM availability per control point is not
  read: TCEQ publishes each basin's WRAP model as a zip of input and
  output files (twenty-two basins at
  tceq.texas.gov/downloads/permitting/water-rights/wams/<basin>/<basin>-full.zip,
  with a model-status PDF dated September 2023 and a resolved-issues note
  of 2019-08-05; page read 2026-09-15), and turning a WRAP run's outputs
  into "unappropriated flow at the control point nearest this parcel" is a
  modelling exercise with its own assumptions, kept for a later step
  rather than approximated here.

## Stream gauges (USGS NWIS) — nearest gauge and its record

**Since 2026-10-31 (oilfield-water round 6, step 52)** `build_gauges.py` reads USGS's Water Data APIs, because USGS
retires WaterServices in 2027: the active sites from `latest-continuous` and `monitoring-locations` (stream, canal, ditch
and tidal-stream sites with a continuous value in the last 183 days, USGS's own test) and each site's water-year means from
the Statistics API's `observationIntervals`, counted from USGS's statistics period (`usgs_statistics_periods.json`). The
retired service's annual report, read until then, gave **calendar** years, which this store called water years; the
comparison is in `platform/docs/oilfield-water.md`, round 6, step 52. The text below is the 2026-09-15 build's.

`build_gauges.py` reads the active USGS stream-gauging stations in Texas
(NWIS site service: type ST, active, with instantaneous data) and, ten
sites per call as the statistics service allows, each station's annual
mean discharge by water year; a water year counts as complete with at
least 300 daily values. `data/water/gauges.json` holds the station, its
coordinates and HUC, and the summary of the complete years: their span
and count, the median, lowest and highest annual mean, and the latest
year's. The `gauge` site line finds the nearest station to the centroid
at render time (within 25 mi, else it says none) and reads: "nearest USGS
stream gauge 08114000 Brazos Rv at Richmond, TX 3.1 mi: median annual
mean flow 7,410 cfs over 86 complete water years (1939–2025; lowest 1,100,
highest 22,000; 2025: 5,300) (USGS NWIS, read 2026-09-15) — the river's
measured flow at the gauge, which may not be the parcel's stream (the
streams line names that) and is already appropriated to the rights TCEQ
lists; not water available to this parcel, and not a right to divert".
No score reads it.

### NWS flood categories, crests and impact statements on the gauge line

`build_floodstages.py` reads the National Water Prediction Service's gauge
list, keeps the Texas gauges (722 on 2026-09-15, 724 on 2026-11-07) and
reads each gauge's record: the USGS site number where the gauge is a USGS
station, the forecast office's flood categories (action, minor, moderate
and major stages in feet; 475 gauges carry them), the historic crests on
record, the service status and, since 2026-11-07, the office's impact
statements, into `data/water/flood_stages.json`. `floodstages.py` joins
them by USGS site number at render time, and the gauge line appends them
only when the nearest USGS gauge is the same station. A gauge without an
NWS record, or an NWS gauge that is not a USGS station, adds nothing;
nothing is inferred from a different gauge nearby. Stages are gauge datum
feet, not elevations.

**Impact statements (2026-11-07).** An impact statement is the forecast
office's own description of what floods near the gauge at a stage: 387
of the 724 gauges carry them, 2,305 in all (median 5 a gauge, up to 25),
mostly 100 to 300 characters. They are kept by stage, in the office's
words with only whitespace collapsed; a statement whose stage is the
missing sentinel, or with no text, is dropped. The line gives how many
there are and the stages they span, and quotes one: the lowest at or
above the gauge's minor flood stage, where the office's own categories
say flooding begins. With no minor stage (a lake gauge whose statements
mark its spillway and dam) or every statement below it, only the count
and span are said. Beside Hubbard Creek below Albany it reads "NWS flood
stages action 32, minor 35, moderate 38, major 43 ft; record crest 41.41
ft on 1978-08-04; 5 NWS impact statements from 32 to 41 ft, the lowest at
or above minor flood stage, at 35 ft: “Flooding of pastures and oil field
areas will occur. Secondary roads and low water crossings will be flooded
and impassible.” (NWS National Water Prediction Service, read 2026-11-07)
— impact stages the forecast office set for that gauge, in gauge-datum
feet, and the office's words for what floods near it, not a finding about
this parcel". Of the 793 USGS gauges the line can name, 468 are NWS
gauges, 308 of those carry statements and 295 one the line quotes. The
statements name roads, subdivisions, parks and landmarks; a
scan of all 2,305 found no house number and no one named as a person,
and the suite checks the store for a house number before a street name on
every run.

**The network rule.** The builder reads under `netrule.py`: a reset, a
timeout, a 429 or a server error is tried three more times, a body short
of its stated length is a dropped request, and a 403 or 407 is a refusal,
raised at once, never retried, which stops the build with nothing written.
Before 2026-11-07 it retried any failure, a refusal included. A gauge still
failing after three retries is reported and counted unread in the store's
meta (none on 2026-11-07).


### What a normal and a dry year look like there

**Computed since round 7, step 63 (2026-11-01).** These figures were read from WaterServices' statistics service, which
USGS retires in 2027, until round 7. They are now computed from USGS's approved daily means by that service's own method,
over each site's *statistics period* as the service set it, which at a regulated river starts once the dam closed (water
year 1965 on the Canadian below Lake Meredith, 1992 on the South Sulphur below Cooper Lake, 1960 on the Red at Arthur
City). The Water Data Statistics API that replaces the service computes over the whole approved record and publishes no
period, so it is not used for them. Held to the service's own tables at 545 gauges before the switch, the computed figures
equal its figures at 97.2% of 1.29 million and lie one unit in the last place from the rest (status doc, step 63).

**Source.** `build_usgs_doy_stats.py` reads every daily mean of discharge (parameter 00060, statistic 00003) at the 569
sites in `data/water/usgs_statistics_periods.json` from the Water Data OGC API's daily collection, and computes, for each
site and each day of the year, the percentiles of the approved daily means from the period's first water year on (the
Weibull rank p(n+1), published only where it falls inside the record), the mean, the record minimum and maximum with their
water years and how many years went into that day, rounded as USGS rounds discharge statistics
(`data/water/usgs_doy_stats.json.gz`). `build_flow_stats.py` summarises each site into `data/water/flow_stats.json`: the
span of water years, the lowest and highest day-of-year median with the days they fall on, the median across days of the
tenth percentile, how many days of the year have a zero tenth percentile or a zero median, and the record minimum with its
water year.

**What a parcel gets.** The gauge line gains, at the Colorado River at
Austin gauge: "over 1898–2026, 128 years behind a typical day, day-of-year
discharge statistics computed from USGS's approved daily flows for the
gauge say a normal year runs from a median of 304 cfs around November 23
to 2,120 cfs around June 11 (2,130 on WaterServices' own reading);
a dry year's typical day is 184 cfs (the median of the day-by-day tenth
percentiles); no day of the year has a zero tenth percentile; the lowest
daily flow on record is no flow (1914) — a climatology over the record,
not a forecast, not today's flow and not water available to this
parcel". The springs line gains the same clause for a spring site that
has discharge statistics, which is the one thing that line could not say
before.

**What it is not.** A day-of-year percentile is a summary of what
happened on that calendar day across the years of record, not a
prediction for any future day and not the flow now. The record's length
differs site to site, and the count of years behind a typical day is
printed for that reason. A flow at a gauge is the river's, already
appropriated to the rights TCEQ lists; it is not a yield and not water
available to any parcel. Nothing scores it.

## Reservoirs (TWDB Water Data for Texas) — nearest monitored reservoir and its day

`build_reservoirs.py` reads TWDB's recent-conditions document (every
monitored reservoir's gauge location, conservation capacity, the storage
held on the reported day and the share full, pool elevations, area and the
tags naming basin, region, purpose and the supplied city) into
`data/water/reservoirs.json`. The `reservoir` site line finds the nearest
gauge point to the centroid at render time (within 25 mi, else none) and
reads: "nearest monitored reservoir Lake Abilene 12 mi: 8.7% of
conservation storage on 2026-09-15 (689 of 7,900 acre-ft), water supply for
Abilene, Brazos basin (TWDB Water Data for Texas, read 2026-09-15) — the
reservoir's condition on that day, held under the operating authority's
own rights; not water available to this parcel, and a supply contract is
that authority's and TCEQ's to give". A flood-control lake is said as one. No score reads
it; refreshing is rerunning the builder.

### Storage history on the reservoir line

`build_reservoir_history.py` downloads each monitored reservoir's daily
series from Water Data for Texas (the slug from the statewide page, one
CSV per reservoir, kept under `data/water/raw/wdft_reservoirs/` and never
committed) and writes `data/water/reservoir_history.json`: per reservoir
the period of record and readings, the record low and high share full with
their dates, the long-term median, the last ten years' share of readings
below half and below a quarter full with the lowest reading, one row per
year (readings, minimum, median, maximum), and the conservation capacity
at the first and last reading. The `reservoir` line appends
`reservoirhist.clause`: "; over 27 years of record (1999-03-05 to
2026-09-15, 9,597 readings) its conservation storage ranged from 3.1% full
(2014-08-12) to 100% (2007-07-01), median 41.2%; in the 10 years to
2026-09-15 it read below half full on 62% of readings and below a quarter
on 18%, lowest 5.2% (2022-09-30) (TWDB daily series, read 2026-09-16) —
TWDB's estimates from measured elevation against the capacity in effect on
each date, the lake's own record and not a supply figure or a forecast".
Where TWDB restated the conservation capacity over the record (a
volumetric survey), the clause says so with both figures, because a share
from 1965 and one from 2025 then rest on different surveys. Readings are
daily in recent decades and monthly or sparser in the early record, so the
shares are of readings, and the clause says "readings". Nothing scores it.

## Dams (USACE National Inventory of Dams) — the dams near the parcel, by hazard potential and condition

`build_nid_dams.py` reads the Texas rows of the U.S. Army Corps of Engineers' National Inventory of Dams into
`data/water/nid_dams.json`. In USACE's words (the layer's item page), "The National Inventory of Dams (NID) consists of
dams meeting at least one of the following criteria":
- dams whose failure would likely cause loss of human life downstream (high hazard potential);
- dams whose failure would likely disrupt access to critical facilities and damage facilities (significant hazard
  potential);
- dams of a minimum height and storage.

"The NID does not yet contain all dams in the U.S. that meet these criteria."

**Hazard potential is not condition.** In the NID Data Dictionary's words (August 2022), the hazard potential is a
"Category to indicate the potential hazard to the downstream area resulting from failure or mis-operation of the dam or
facilities", and it "does not speak to the condition of the dam or the risk of the dam failing". The condition
assessment is the field that does: "Assessment that best describes the condition of the dam based on available
information".

**What is read.** The NID as Esri's federal data team publishes it on ArcGIS Online (NID_v1, layer 0). In the item
page's words, "This layer is checked weekly for updates" from USACE's enterprise source; it is CC BY 4.0, credited to
USACE. The build reads the rows whose STATE is Texas, held to the layer's own count, with only the fields it names.
USACE's own national CSV, which `build_dams.py` read for the map in September, carries every dam's owner names and
designer names, so it is not read here.
- **Never requested:** the designer names, the congressional representative, and the dam's other and former names. The
  layer carries no owner name.
- **Names only where every owner is public.** A dam's name is requested only for the rows whose every owner type is
  public (federal, state, local government, public utility or tribe), and held to that query's own count. In the
  dictionary's words, "if multiple individuals own one dam, it will list Private", and such a dam is often named for
  its owner, as an oil lease is. So a dam with any private owner, or with no owner listed, keeps no name; its NID id,
  county and river identify it.
- **Associated structures.** A saddle dike or other associated structure keeps its own structure id beside the dam's
  NID id. Seven Texas records are associated structures. Toledo Bend's three saddle dikes share LA00030, and Wright
  Patman Dam's saddle dike shares TX00021 with the dam, which is why 7,421 structures are 7,418 dams. The other three,
  at Canyon Lake, Stillhouse Hollow and Whitney, carry ids of their own.

The build stops on any of these:
- a query that is not its own count;
- a field missing from a row, or one never asked;
- an NID id not in USACE's form, or an id and structure read twice;
- a hazard potential, condition, owner type or EAP value not in the dictionary's lists;
- a name returned for a dam with a private owner;
- a point missing;
- fewer than 7,000 dams.

A 403 or 407 is never retried.

**What Texas holds.** On 2026-11-08 the layer held 7,421 Texas structures of 7,418 dams, with records updated to
2026-11-04. They are in 242 counties.

| Hazard potential | Dams | | Condition assessment | Dams |
|---|---:|---|---|---:|
| High | 1,648 | | Satisfactory | 288 |
| Significant | 544 | | Fair | 882 |
| Low | 5,229 | | Poor | 166 |
| | | | Unsatisfactory | 133 |
| | | | Not rated | 5,914 |
| | | | Not available | 38 |

- **High hazard and deficient:** 217 records of high hazard potential are assessed poor or unsatisfactory.
- **Enforcement:** 266 records carry the operational status "Enforcement Pending/Ongoing".
- **NRCS watershed dams:** 2,002 were built under the NRCS watershed authorities (the Flood Control Act of 1944, the
  Watershed Protection and Flood Prevention Act of 1954 and two others), 685 of them of high hazard potential.
- **Most high hazard dams:** Collin County has 88, Montgomery 51 and Travis 50.
- **Names:** 4,594 records have a private owner or none listed, and are not named.
- **Emergency Action Plans:** only 32 Texas records answer whether a plan is prepared, all "Yes". 1,669 more leave that
  blank but date the plan's latest revision, which the dictionary defines as the "Date of the most recent revision of
  the Emergency Action Plan", so they have a plan; 1,281 of them are of high hazard potential. The line names a plan
  where the record says "Yes" or dates a revision, and says so where a record lists "No", which in the dictionary's
  words means "an EAP is required and does not have one". A record with neither is not a finding that there is none.
- **Never measured from:** 12 structures are counted but never measured from. Six have points on the 100th meridian and
  an Oklahoma county; six name no county.

`nidams.py` reads the store at render time for a `dams` line in the water group, beside the reservoir line:
- **Within five miles of the centroid** (the outfalls line's radius), it counts the dams by hazard potential, and
  those within a mile.
- **It names the nearest** and, where it is another, the nearest of high hazard potential. For each: the NID id, the
  name (where every owner is public) and owner type, the distance and river, the height, storage and year completed,
  the hazard potential, and the condition assessment and its date. Then the last inspection, an Emergency Action
  Plan the record shows, an operational status other than normal, the state regulator, and an NRCS watershed
  authority.
- **Always:** the dictionary's words for hazard potential, and its words for a poor, unsatisfactory or not-rated
  condition where a named dam has one. A dam's distance does not say whether the parcel lies below it, and the NID does
  not map the land a failure would flood.
- **With none within five miles,** it says so, and that the NID does not hold every dam.

At Mount Pleasant, Titus County (33.15, -94.97), it reads:

> dams: within 5 mi of the centroid in Titus County, 14 dams in USACE's National Inventory of Dams (6 high, 2
> significant and 6 low hazard potential; records updated to 2026-11-04, read 2026-11-08), none of them within 1 mi:
> the nearest, NID TX04021 ("Old City Lake Dam", local government), 3.6 km away on Tr-Hayes Creek, 21 ft high and
> storing 280 acre-ft, completed 1910, of high hazard potential, its condition unsatisfactory (assessed 2024-01-02),
> last inspected 2022-07-28, with an Emergency Action Plan revised 2010-03-15, its operational status "Enforcement
> Pending/Ongoing" (2024-01-02), regulated by the Texas Commission on Environmental Quality — in the NID Data
> Dictionary's words, the hazard potential indicates "the potential hazard to the downstream area resulting from
> failure or mis-operation of the dam or facilities" and "does not speak to the condition of the dam or the risk of
> the dam failing"; the dictionary's words for an unsatisfactory condition: "A dam safety deficiency is recognized
> that requires immediate or emergency remedial action for problem resolution"; a dam's distance does not say whether
> this parcel lies below it, and the NID does not map the land a failure would flood

Downtown Austin has five dams of high hazard potential within five miles, the nearest the Waterloo Park Dam on Waller
Creek, 1.0 km away. Terlingua and Midland have none.

**The map layer.** The services line used to name the nearest NID dam within 2 km from `build_dams.py`'s map layer
(`data/facilities/dams.geojson`), through the `parcel.dam` fields. Where this store is present, that clause gives way
to the dams line. The layer was read once from USACE's national CSV on 2026-09-02 and named every dam, private ones
included.
- **Since 2026-11-08** `build_dams.py` derives the layer from this store and reads nothing from the network. It follows
  the store's rule, so the layer names no dam with a private owner or none listed: 2,827 of its 7,421 points are named.
- **What stayed the same.** Its points, hazard potentials, heights, conditions, purposes, years and owner types match
  September's for every dam.
- **What changed.** Its storage is the mirror's. That differs from the CSV for 464 dams: 383 with another value and 81
  now blank. 368 of those records were updated by USACE after 2026-08-28. The other 96 were not, and which source is
  right for them is not settled here. The twelve structures with no Texas county carry none, where the CSV named an
  Oklahoma county for six.
- **Stamps made before.** A parcel the services pass stamped before keeps the old name in its `parcel.dam` fields until
  the pass runs again. Those stamps are in the local county files, not in any committed file.

## Drought (US Drought Monitor) — the county's week

`build_drought.py` reads the Drought Monitor's county statistics for
Texas — every county in one call per week, in the cumulative form (share
of the county at D1 or worse, D2 or worse, …) and the categorical form —
for the latest map and the twelve before it, into `data/water/drought.json`.
The `drought` site line finds the parcel's county through the county
layer's FIPS at render time and reads: "drought (week of 2026-09-08): D1
moderate drought over at least half of Travis County — shares of the
county's area: D0 or worse 100%, D1 or worse 78%, D2 or worse 35% — deepened
since the map of 2026-06-16 (13 weekly maps) (US Drought Monitor county
statistics, read 2026-09-15) — a county-scale weekly map, not a measurement
at this parcel; it says nothing about a well, a right or a reservoir here".
The "over at least half" rule is the deepest category whose cumulative
share is 50% or more. No score reads it; rerunning the builder is the
weekly refresh.

## Impaired waters (TCEQ Integrated Report, 303(d)) — nearest listed segment

`build_impaired.py` pulls the stream segments and reservoirs TCEQ's current
Integrated Report lists as impaired from TCEQ's Segments map services
(2026 report: 503 stream segments, 118 reservoirs), each with its id, name,
basin, size, report year and a flag per use it fails (aquatic life, contact
recreation, general use, fish consumption, public water supply, oyster
waters, recreational beaches), with geometry simplified to about 100 m,
into `data/water/impaired.json`. The `impaired` site line finds the
nearest listed segment within 6 mi of the centroid at render time (inside
a listed reservoir is said as inside) and reads: "nearest impaired water:
Days Creek (stream segment 0304, Sulphur River Basin, 5 miles) 1.2 mi,
listed for contact recreation (TCEQ Integrated Report 2026, 303(d), read
2026-09-15); the parcel's nearest mapped reach is … — a segment TCEQ lists
as not meeting a use; nearness to it is not a finding about this parcel's
water, well or runoff". No score reads it.

## Flood history (NOAA NCEI Storm Events) — flood reports near the centroid and the county's record (added 2026-11-05)

`build_flood_events.py` reads NCEI's Storm Events Database bulk files, one per year from 1996 (the first year the
database holds every event type; before it, only tornado, wind and hail), and keeps every Texas Flash Flood, Flood,
Coastal Flood and Storm Surge/Tide event into `data/water/flood_events.json`: 16,126 events in 5,181 storms,
1996-01-26 to 2026-07-23 (14,026 flash floods, 1,854 floods, 112 coastal floods, 134 storm surges). Each row keeps
the county it was filed under (zone-filed rows take the zone's counties from NWS's current zone-county correlation
file, by the ordered rule in the builder; 5 rows under a renamed zone whose old name names no county stay unplaced),
the begin and end positions the NWS office gave (10,302 rows; 5,824 have none and are counted by county only), the
direct and indirect deaths and injuries, property and crop damage in nominal dollars as entered, the flood cause, the
report's source and the place name. Heavy Rain reports, the narratives and NCEI's per-person fatality table are not
kept. Every year's file is re-read on each run, because NCEI re-issues the current year monthly and corrects earlier
years (2012's file was re-issued on 2026-10-26).

The `flood_history` site line (flood_events.py, read at render time) gives the reports whose position lies within
2 mi of the centroid, with the deaths recorded with them and the latest, then the county's whole record: "flood
history (NOAA Storm Events, 1996 to 2026-07, read 2026-11-05): 6 flood reports within 2 mi of the centroid (6 flash
floods, 1 death recorded with them), the latest a flash flood on 2025-07-04 near Hunt, 0.9 mi away; Kerr County's
record: 124 events in 89 storms (113 flash floods, 11 floods), 121 deaths, the latest a flash flood on 2026-07-16 —
reported positions and counts, not flood extents: not a flood zone determination and not a finding that this parcel
flooded". A report is where an office says flooding was observed; a county's count also depends on how many people
there were to report it. No score reads it.

Checked against three floods the record should hold: Kerr County in July 2025 (13 events, 116 direct and 1 indirect
deaths), Hays County at Memorial Day 2015 (5 flash floods, 10 deaths) and Harris County in Harvey (14 flash floods,
36 direct and 2 indirect deaths). Declared in `freshness.yaml` (recheck 45 days, by hand until it joins the refresh
schedule) and counted in the county coverage (`flood_events`, 254 of 254 counties).

### USGS high-water marks on the same line (added 2026-11-05)

`build_high_water_marks.py` reads USGS's Short-Term Network data services (`api.waterdata.usgs.gov/stnservices/`, the
service the Flood Event Viewer reads, which answers its event mark lists without a key) and keeps every Texas
high-water mark into `data/water/high_water_marks.json`: 2,987 marks from three floods — Harvey (2017, 2,298), the
July 2025 Texas flood (681, in Kerr, Kendall, Tom Green and Kimble counties) and the March 2016 Sabine River flood
(8). STN's Ike and Beryl events list no marks, and Rita's and Laura's are all in Louisiana. Each mark keeps its
position, county, waterbody, type, quality class, environment, the water's elevation in feet on its filed datum
(NAVD88), the height of the water above the ground where the crew measured it (2,342 marks), the uncertainty and the
flag and survey dates. The crew members' names and the free-text notes are not kept. Every event's mark list is read
to find the Texas ones; one event's list (2016 Aug LA Flood) answers 500 every time, and its site list shows no
Texas site, so it is passed over and recorded in the meta.

The `flood_history` line adds the marks within 1 mi of the centroid: "14 USGS high-water marks within 1 mi, from
2025 July TX Flood; the nearest 248 m away on Guadalupe River: water reached 1,854.8 ft NAVD88". An elevation is the
water's, never compared here with the parcel's ground; the height above the ground is given where the crew measured
it. Declared in `freshness.yaml` (recheck 90 days) and counted in the county coverage (`high_water_marks`).

### FEMA's multiple-loss structures on the same line (added 2026-11-05)

`build_nfip_multiple_loss.py` reads FEMA's NFIP Multiple Loss Properties file from OpenFEMA
(`NfipMultipleLossProperties` v1, `stateAbbreviation eq 'TX'`, as of 2026-10-21): 39,286 Texas structures that have had
more than one NFIP flood claim and fall in one of the four repetitive-loss categories FEMA tracks. 34,476 are flagged
NFIP repetitive loss now (two or more claims of more than $1,000 in any ten years) and 6,933 severe repetitive loss
(four or more claims over $5,000 each and over $20,000 together, or two or more building claims together above the
building's value). 2,055 are mitigated, and a mitigated structure's flags may have been cleared. 16,094 are insured by
the NFIP now, and 16,867 were rated outside the Special Flood Hazard Area (zones B, C and X). Only counts are written,
per census tract code as FEMA files it (3,300 codes) and per county (157). The builder never asks FEMA for a structure's
redacted coordinates, ZIP code, reported city, construction or policy dates, or occupancy. It reads each structure's
block group, to find its tract, and its latest loss date, for the tract's latest loss, and keeps neither.

FEMA places each structure by geocoding its reported address to a block group, and says the placement can be wrong.
A tract counts the structures whose block group lies in it. A county counts every structure filed under its county code.
So 691 structures with no block group count in their county and in no tract, and 195 whose block
group lies in another county (mostly Harris and its neighbours) count in their filed county and their geocoded tract.
8 Texas rows filed under another state's county code or "Unknown" take their block group's county
where it is in Texas, and 6 are in no county.

The block group is of the vintage FEMA geocoded the record on, 2010 or 2020: 7,851 structures sit under tract codes that
exist only in 2010 geography (6,870 under codes only in 2020), so a parcel's 2020 tract read none of them until
2026-11-07. The store keeps, from the Census Bureau's 2020-to-2010 tract relationship file (`tract_vintage.py`), the
2010-only tracts holding 5% or more of each 2020 tract's land wherever they hold structures (1,648 2020 tracts reach
one), and the line gives those apart from the tract's own count, as the older tract's whole count. For Galveston's 2020
tract 48167726101: "FEMA's multiple-loss file (as of 2026-10-21) places 25 structures with repeated NFIP flood claims in
the parcel's census tract by geocoded address (3 flagged severe repetitive loss, 1 mitigated), the latest loss
2024-07-08; and 120 structures filed under the 2010 census tract that covered it, counted over that whole older tract;
3,278 in Galveston County".

The `flood_history` line adds the parcel's tract (`parcel.tract_geoid`) and the county. For Kerr County's tract
48265960800, the one holding the most: "FEMA's multiple-loss file (as of 2026-10-21) places 6 structures with repeated
NFIP flood claims in the parcel's census tract by geocoded address (1 flagged severe repetitive loss), the latest loss
2026-07-16; 27 in Kerr County". Where the tract has none it says so, and with no tract on the record the county's count
stands alone. It is a count of where claims were paid, under the line's own caveat: not a flood extent, a flood zone
determination or a finding that this parcel flooded. Declared in `freshness.yaml` (observed, recheck 45 days) and
counted in the county coverage (`nfip_multiple_loss`).

### FEMA's disaster assistance registrations on the same line (added 2026-11-07)

`build_flood_assistance.py` reads OpenFEMA's Individuals and Households Program valid registrations
(`IndividualsAndHouseholdsProgramValidRegistrations` v2, refreshed by OpenFEMA on 2026-11-07) for Texas's major
disasters since fiscal 2015 that were declared for floods, hurricanes, tropical or coastal storms, severe storms or a dam
or levee break and opened the program somewhere: 14 disasters, from the May 2015 floods to the July 2026
floods, in 128 counties between them. The counties each disaster opened the program in come from OpenFEMA's
`DisasterDeclarationsSummaries`, one row per designated county with the program's flag. For each disaster the builder
reads the registrations FEMA marked with flood damage, held to OpenFEMA's own count for the same query: 281,000,
193,618 of them after Hurricane Harvey. It counts them per census tract, the first 11 digits of the block group
FEMA geocodes the damaged dwelling's address to:
- the registrations;
- those with the water's depth recorded, and with 1, 2 and 4 ft or more of water at the dwelling;
- the homes FEMA recorded as destroyed.

Nothing about a registrant is asked for or kept: no name, address, city, ZIP code, age, income or insurance. 1,561
registrations carry no Texas block group and count in no tract. 67 (0.02% of the placed ones) lie in
a tract outside the counties their disaster opened the program in, mostly just across a county line, and count where
FEMA placed them; the build stops if more than 1% of a disaster's placed registrations do.

FEMA files the disasters through 2019 on 2010 census geography and those from 2024 on 2020 geography (each row says
which; the build stops on a disaster filed on both): 2,478 2010 tracts and 2,287 2020 tracts hold registrations.
A parcel's tract is a 2020 tract, so the store keeps, from the Census Bureau's 2020-to-2010 tract relationship file for
Texas, the 2010 tracts holding each 2020 tract's land and the share each holds, for the 3,662 2020 tracts that touch a
2010 tract with registrations. The reader counts a disaster filed on 2010 geography on the 2010 tracts holding at least 5%
of the parcel's tract. Where a 2010 tract was later split, the whole 2010 tract's count is given, and the line says the
count is the 2010 tract's.

The July 2026 floods (DR-4935, declared 2026-09-01, 20 counties) had 632 registrations in OpenFEMA on
2026-11-07, none yet marked with flood damage or placed in a block group. A disaster with nothing recorded is kept as
pending, and the line says it is not yet counted, never that a tract had none, until a rebuild finds its registrations.

The `flood_history` line adds the parcel's tract after the multiple-loss part. For Houston's 2020 tract 48201232303, cut
with 48201232304 from the 2010 tract 48201232301: "FEMA disaster assistance registrations with flood damage recorded
(OpenFEMA, read 2026-11-07; households that applied for help, not every flooded home) in the parcel's census tract: 3
after the May 2015 floods; 6 after the April 2016 floods, 1 of them with water 2 ft deep or more; 1,954 after Hurricane
Harvey (2017), 620 of them with water 2 ft deep or more and 2 destroyed; 7 after Tropical Storm Imelda (2019), 2 of them
with water 2 ft deep or more; 2 after the April 2024 floods, 1 of them with water 2 ft deep or more; 2 more after 2
other disasters; none after the May 2016 floods, another flood disaster that opened individual assistance in Harris
County; the disasters FEMA filed on 2010 census tracts counted on the 2010 tract covering the parcel's tract". In Kerr
County's tract 48265960301 it gives 196 after the July 2025 floods, 104 of them with water 2 ft deep or more and 51
destroyed, and the July 2026 floods as not yet counted. The line names at most five disasters, those with the most
registrations, in date order, and counts the rest together. Where the tract has none it names the county's disasters it
had none after; where no flood disaster opened the program in the county it says so. A named storm keeps its name; any
other disaster is named by the month it began.

A registration is a household that applied for help: renters and owners register alike, insured households often do not,
and a tract holds thousands of homes. So the count is the tract's, never this parcel's, under the line's own caveat. A
depth is the water FEMA recorded at the dwelling, not on the land. Hand check, against OpenFEMA's own count for the same
block groups on 2026-11-07: the 2010 tract 48201232301's Harvey registrations (1,954 with flood damage, 620 with 24
inches of water or more, 2 destroyed) and tract 48265960301's July 2025 ones (196, 104 and 51). Declared in
`freshness.yaml` (observed, recheck 45 days) and counted in the county coverage (`flood_assistance`).

## Flood insurance standing (FEMA NFIP Community Status Book) — the parcel's community (added 2026-11-05)

`build_nfip_communities.py` reads FEMA's NFIP Community Status Book from OpenFEMA (`NfipCommunityStatusBook` v1,
`state eq 'TX'`) into `data/water/nfip_communities.json`: 1,399 Texas communities, 1,262 participating (67 of them in
the Emergency Program, with its limited coverage) and 137 not, all of those sanctioned. Each row keeps whether the
community participates and in which program since when, its first flood hazard boundary map and first flood insurance
rate map, the map in effect now with FEMA's note on it ("no elevation determined — all Zone A, C and X", "original
FIRM by letter", "no Special Flood Hazard Area — all Zone C"), its Community Rating System class with the premium
discounts that class gives inside and outside the Special Flood Hazard Area (81 communities hold a class; Houston's is 4
since 2026-10-01, 30% and 10%), and its sanction with its date and kind (4 suspended, 1 withdrawn). The book writes its
dates as MM/DD/YY; years 68 and above are read as 19YY and the rest as 20YY (the program began in 1968, and the book holds
map dates up to 2027). A date code the builder does not know stops the build.

Which community holds a parcel: the status book names communities, not places. FEMA's NFIP Community Layer
(`NfipCommunityLayerComprehensive` v1, as of December 2024; FEMA calls it a reference, not authoritative) ties each CID to
a census code, a county FIPS for a county's own community and a census place GEOID for a city's. The TxDOT city limits the
platform reads (`parcel.in_city`) are matched to those places: 1,146 of the 1,227 by TxDOT's FIPS field, 56 by name
where TxDOT's code is not the census place's (Denton, Allen and Victoria among them; "Lakeside (San Patricio)" by the
county TxDOT names, and "Spring Valley" by a checked alias for FEMA's Spring Valley Village), 18 to census places the
layer ties to no community (Penitas, Sandy Oaks and Escobares among them), and 7 to nothing by code or name (Starbase,
Poetry and Brock among them). None of those 25 appears in the status book under its name. The builder also tries the
book's own names, so a city that joins after the layer's date is still found.

The `nfip_community` line names the city whose limits hold the centroid, else the county's community, which answers for
the county outside its cities: "Houston (CID 480296), whose limits hold the centroid: in the NFIP's Regular Program since
1979-12-11; flood map 2021-01-29; first rate map 1979-12-11; Community Rating System class 4 since 2026-10-01: NFIP
premiums 30% lower inside the Special Flood Hazard Area, 10% outside; FEMA hazard mitigation plan Houston,
single jurisdiction: approved 2023-11-16, expires 2028-11-15". Where city limits were not checked for a parcel it says so. A city the store cannot tie to a community gets no standing, and the county's community is added for
reference. The line ends by saying it gives the community's standing in the program, not the parcel's flood zone. The
flood zone is FEMA's map, on the `floodzones` line.

Thirty counties' own communities are not in the book: Andrews, Armstrong, Briscoe, Camp, Carson, Cottle, Dallam, Deaf
Smith, Delta, Donley, Falls, Fisher, Hamilton, Hardeman, Hartley, Hemphill, Knox, Lipscomb, Lynn, McCulloch, Moore,
Ochiltree, Pecos, Red River, Reeves, Roberts, Sherman, Wheeler, Winkler and Yoakum. The book lists every participating
community and every one FEMA has sanctioned, so these have not joined and are not sanctioned. Outside their cities the
line says no NFIP policy is sold there. FEMA's redacted claims bear this out. Of those counties' 72 NFIP claims since
1978 (OpenFEMA `NfipClaims`, read 2026-11-05), every one sits under a city (Denver City, Hereford, Clarendon, Dalhart
and others) or another county's community, and none under the county's own. The policy table could not be asked the
same question here: OpenFEMA's `NfipPolicies` v3 has no county field.

FEMA's web pages for the status book answered 403 from FEMA's own front end on 2026-11-05. Under the network rule they
were not retried; the OpenFEMA API, which serves the same book, answered. Declared in `freshness.yaml` (observed basis,
recheck 30 days) and in the gap inventory as a measure (224 of 254 counties' own communities listed). No score reads it.

Beside each community's standing the store keeps its newest FEMA hazard mitigation plan, from OpenFEMA's
`HazardMitigationPlanStatuses` (2,255 Texas rows; the newest plan for each community is the one with the highest plan
id, FEMA's number for each new or updated version). 1,293 communities have one, 850 of them approved. The line adds it
after the standing: "FEMA hazard mitigation plan Kerr County, multi-jurisdiction: approved 2025-06-06, expires
2030-06-05". An expired plan, one approvable pending the community's adoption, and none in FEMA's list are each said as
such. Rows with no community id (school districts, utilities, hospitals) are not kept. A plan is the community's, like
its standing, and says nothing about the parcel.

For the county the line adds FEMA's residential take-up, from OpenFEMA's `NfipResidentialPenetrationRates`: the
residential policy contracts in force over the residential structures, inside the county's Special Flood Hazard Area and
county-wide. Kerr County, as of 2026-08-03: 382 of 1,172 in the Special Flood Hazard Area, and 520 of 21,349
county-wide. Where FEMA counts no residential structure in a Special Flood Hazard Area, as in Blanco County (84 policies
county-wide on 5,901 structures), the line says that instead of a rate. FEMA's table gives that for 126 of the 254
counties. The table does not say why. The flood zones line gives a parcel's zones only where FEMA's map covers it. It is
a county's count, not the parcel's.

## NFIP policies in force (OpenFEMA) — the tract's, beside its claims on the flood zones row (added 2026-11-07)

`build_nfip_policies.py` reads FEMA's redacted NFIP policies from OpenFEMA (`NfipPolicies` v3, `propertyState eq 'TX'`)
into `data/facilities/nfip_policies.json`: the 537,911 Texas policies in force on 2026-09-09, the day OpenFEMA last
refreshed the file. They insure 565,265 units, and 188,540 of the policies were rated in the Special Flood Hazard Area
(an A or V zone). A policy is in force when it took effect on or before the day and terminates after it. Three fields
are read: the census block group of the insured address, the zone the policy was rated in and the units it insures.
Nothing about the insured, the building or the premium is asked for, and only counts per 2020 census tract are kept
(6,316 tracts).

**The slices.** One whole-state query, sorted by id as paging needs, answers 503. So the builder asks month by month of
effective date over the 36 months to the day, each month paged by id and held to OpenFEMA's own count for it under the
network rule. A standard policy runs one year and a Group Flood Insurance Policy three. No Texas policy that took effect
in the five years before the window was still in force: a month-by-month count from 2018-09 to 2023-08, run on
2026-11-07, found none. The 972 policies in force that took effect before 2025-09 carry no block group, nor do 523 of
the rest, and 9 carry another state's. Those 1,504 count statewide and in no tract.

**The vintage and the zone.** No Texas policy in force carries a tract code that exists only in 2010 geography, so the
parcel's 2020 tract reads its own count, unlike the claims. The builder checks this against the Census Bureau's
relationship file at every build and writes nothing if more than 1% of policies sit on such codes. The zone is the one
the policy was rated in. The file's current-map zone is blank on 35% of the policies, so it is not read.

**The line.** The `floodzones` row gives the tract's policies right after its claims. For Galveston's tract
48167726101: "NFIP policies in force in this census tract on 2026-09-09: 2,218, 2,218 of them rated in the Special
Flood Hazard Area — OpenFEMA; the tract's insured buildings, not this parcel's insurance". The insured units are given
where they differ from the policies, as where a condominium's master policy insures each unit: Cameron County's tract
48061012305 holds 2,812 policies covering 8,417 units. A tract with none says so. It is the tract's count on the day,
never this parcel's insurance. Beside the claims, it shows whether a tract that has flooded is insured now. Take-up
outside the mapped floodplain is low, so a tract with few policies may still flood.

**Against the tract's housing units (added 2026-11-07).** The sentence also sets the tract's insured units against its
housing units, occupied and vacant, from the 2020–2024 ACS that the housing market line reads
(`data/market/acs5_2024_tx.json.gz`). Galveston's 48167726101 reads "about 74 insured units for every 100 of the tract's
3,014 housing units (ACS 2020–2024 5-year)", Houston's 48201232303 about 14 of 1,994, and Kerr County's 48265960800
about 3 of 1,969. Of the 6,316 tracts with a policy, 6,294 carry the figure: half are under 1 for every 100, three in
four under 5, and one in twenty above 24. The other 22 hold fewer than 50 housing units or an estimate of low
reliability (its margin over 30% of it), and say the policies alone. Insured units count every policy, a business's
included, so in 8 coastal tracts (6 of them in Nueces County) they outnumber the housing units, and the sentence says so
in place of a figure. It is the tract's share, never this parcel's insurance; FEMA's own take-up rate, residential
policies over residential buildings, stays on the community line for the county.

**Hand check.** OpenFEMA's own count for the same day, asked by block group prefix with no effective-date slices, gave
2,218 in force (2,218 rated in an A or V zone) for Galveston's 48167726101 and 58 (43) for Kerr County's 48265960800,
as the store holds. Declared in `freshness.yaml` (observed, recheck 45 days). It lies outside `data/water/`, beside the
claims, so the county coverage does not count it.

## NFIP claims by year of loss — one storm or many, in the tract's claims sentence (added 2026-11-07)

`build_nfip.py` now keeps, for each tract code in `data/facilities/nfip_claims.json`, the years of loss its claims fell
in: how many different years, the most claims with one year of loss, and the year or years holding that many. Nothing
new is read. `yearOfLoss` was already one of the five fields asked of OpenFEMA, and the store was rebuilt from the same
answers with its other four columns and the 2010 crosswalk unchanged. A count alone does not tell a tract that one storm
flooded from one that floods again and again. Of the 5,825 tract codes with a claim, 1,101 have every claim from one
year, and in 2,893 one year holds half or more. 1,601 have claims from ten or more different years, up to 44 of the 49
from 1978 to 2026. Where one year holds the most claims on its own, it is most often 2017, the year of Harvey (1,180
tract codes), then 2015 (239), 2008 (194), 2016 (176) and 2001 (169).

**The sentence.** The claims sentence on the `floodzones` row gives the years after the dollars, for the tract's own
claims. For Houston's tract 48201232303: "NFIP claims in this census tract since 1978: 68 (66 since 2015, 90% outside
the mapped SFHA), $5.8M paid, from floods in 6 different years, the most in 2017 (61, Hurricane Harvey); …". Harris
County's 48201522500 reads "150 (42 since 2015, 25% outside the mapped SFHA), $2.4M paid, from floods in 29 different
years, the most in 2008 (17, Hurricane Ike)". A tract whose claims all fall in one year reads "all from floods in 2017"
("from a flood in 1994" for a single claim). Where every year holds one claim, no year is named. A tie names up to three
years ("the most in 1997 and 2001 (7 each)"); more than three are counted instead. The claims filed under the 2010
tracts that covered the parcel's keep their count alone, since two tract codes' different years cannot be added without
the claims themselves. The sentence is still a tract count over the programme's history, never this parcel's.

**The storm.** Where one year holds the most, the store also keeps the tropical storm that FEMA's own flood event label
(`floodEvent`, now one of the six fields asked of OpenFEMA) names for half or more of that year's claims in the tract.
The sentence says it beside the peak year's count, as in the two tracts above, or after the year when every claim fell
in it: Harris County's 48201321102 reads "61 (…), $5.3M paid, all from floods in 2017 (Hurricane Harvey)". FEMA labels
317,550 of the 394,204 Texas claims (81%) with an event, and only a hurricane or tropical storm is said. FEMA's other
labels name no storm: "Flooding" (53,342 claims), "Spring severe storms", "Early summer storms", "2025 July Central TX
Flooding" and the rest. FEMA's coded forms ("June TS Alberto", "2026-06-Arthur-TS") read as "Tropical Storm Alberto" and
"Tropical Storm Arthur", and its "Hurricane Chantel" as the National Hurricane Center's 1989 Chantal. Two storms holding
half each, or years tied at the top, name none. Of the 5,825 tract codes, 1,950 name one: Hurricane Harvey for 1,219,
then Tropical Storm Allison (148), Hurricane Ike (141) and Tropical Storm Imelda (100).

## Regional flood plans (TWDB) — the projects, evaluations and strategies listed for the county (added 2026-11-05)

`build_flood_plan_projects.py` reads TWDB's compiled list of what the fifteen regional flood planning groups put in
their amended 2023 regional flood plans (`FMX_Amended_postRFI_2024_02_02.xlsx`, in the zip on TWDB's flood planning data
page, file of 2024-02-20) into `data/water/flood_plan_projects.json`. The list holds 615 flood mitigation projects
($49.06B in estimated cost), 3,097 flood management evaluations and 897 flood management
strategies, in 237 counties. A project keeps its id, name, type, estimated cost, the plans' funding field and how
many counties it names. Evaluations and strategies are counted with their cost. The plans' funding field reads yes for
311 of the projects; only some of those name a source or an amount, so the line repeats the field and does not
call a project funded.

Each row names its counties in one text field, which the builder splits on commas. It drops a trailing "County" and
Excel's carriage-return code, reads "De Witt" as DeWitt, and splits a space-joined pair whose parts are both counties
("Taylor Terry"). 11 rows naming a whole region ("All", "All of Region 14") are counted for the region, and
12 rows whose field names no county (a city, a blank, a fragment) are
kept in the meta and placed nowhere. A project naming several counties is listed under each. The spreadsheet's watershed
codes are not read: Excel turned its multi-code cells into floating-point numbers.

The `flood_plan` line reads the parcel's county: "regional flood plans (TWDB's compiled list from the amended 2023 plans, read 2026-11-05): Kerr County: 5 flood mitigation projects ($30.0M in all; types: low-water crossing upgrade 2, preparedness 2, detention pond 1), the largest Kendall County Cypress Creek Detention ($14.3M, shared with 1 other county); the plans' funding field reads yes for none of them; 35 flood management evaluations ($63.3M); 8 flood management strategies ($33.8M) — the plans' recommendations and estimated costs, not funded or built works". A county with no project says so: "regional flood plans (TWDB's compiled list from the amended 2023 plans, read 2026-11-05): Uvalde County: no flood mitigation project; 14 flood management evaluations ($56.1M); 2 flood management strategies ($200,000) — the plans' recommendations and estimated costs, not funded or built works". A project is a plan's
recommendation with its estimated cost, never a funded or a built work, and the line says so. The list is the first
planning cycle's and closed, so it is declared in `freshness.yaml` as a one-off, superseded by the second cycle's list.
It is counted in the county coverage (`flood_plan_projects`). No score reads it.

## Flood Infrastructure Fund (TWDB) — what the fund has committed in the county, on the same line (added 2026-11-05)

`build_flood_funding.py` reads the workbook behind TWDB's FIF Project Reporting Dashboard
(`FIFProjectReportingDashboardData.xlsx`, whose Read Me says "Data last updated September 30, 2026") into
`data/water/flood_funding.json`. It
lists 231 commitments to 157 projects in 63 counties from 2020-12-03 to 2026-09-10:
$851.5M in all, $302.1M in grants and $549.5M in loans, 12 of them not yet closed ("OPEN",
which the workbook's note reads as "the project has not yet closed"). The categories are the fund's own: FIF Category 1
to 4 for the first cycles (48, 141, 13 and
8 commitments), and a flood management evaluation, project or strategy from the state flood plan
for the latest (14, 5 and
2). The responsible authority is a city, county or district; no person is named.

The sheet's last row names no county: it is the sheet's own total, $851.5M over a count of
231 closing dates. The builder drops it and writes nothing unless it is the sum and the count of the
rows it read. Every other row names one county, matched as the flood plan builder matches them ("De Witt" is DeWitt); a
row naming no county, a repeated commitment code or a type other than grant or loan stops the build. Commitments are
grouped by project within a county, largest first.

The `flood_plan` line adds the fund's clause after the plans' own caveat: "TWDB's Flood Infrastructure Fund (its project data of 2026-09-30) has committed $253.3M to 5 projects in Dallas County since 2020 ($59.1M in grants and $194.2M in loans), the largest West Irving Creek Channel Improvements for Irving ($115.0M, FIF - Category 2 then Flood Management Project (FMP)) — money committed to the authority's project, not a finished work". Where the fund has committed
nothing, it says so: "TWDB's Flood Infrastructure Fund has committed nothing in Kerr County (its project data of 2026-09-30)". A commitment is money TWDB has committed to the authority's project, never a finished
work, and the clause says so. It is declared in `freshness.yaml` (rechecked every 45 days against the workbook's own
date) and in the gap inventory, and counted in the county coverage (`flood_funding`). No score reads it.

TWDB's all-programs workbook behind its Financial Assistance Project Details dashboard (6,532 commitments from 1958 to 2026-09-10,
SWIFT, the state revolving funds, EDAP and the rest) was read too and is not built: it names the authority and no county,
so placing it needs the provider links, not a county field.

## Flood Mitigation Assistance (FEMA, through TWDB) — on the same line (added 2026-11-06)

`build_flood_fma.py` reads the FEMA Flood Mitigation Assistance projects TWDB maps on its grants service, the layer TWDB
names for its "2015-2022 Applications", into `data/water/flood_fma.json`: 102 projects in 25
counties, FY2015 to FY2022 (39 elevations, 27
acquisitions, 19 drainage projects, 17 planning grants; 12 complete,
46 in progress, 44 applications under review), $451.2M federal of $526.1M. Each project is placed in the
county holding the point TWDB maps for it, a community-level point, by its geometry rather than its two-decimal LAT/LON
fields. The projects' summaries are not kept. TWDB's Structures_Mitigated field counts the 1,132 homes the elevations and acquisitions treat, and on the drainage projects and planning grants the 128,275 structures in their areas; the line gives only the first.

TWDB's FMA page: the program "provides federal funding to help states and communities pay for cost-effective ways to
reduce or eliminate the long-term risk of flood damage to repetitive-loss and severe repetitive-loss structures that are
insured under the National Flood Insurance Program (NFIP)", TWDB "administers the FMA grant program for the State of
Texas on behalf of FEMA", and "Property owners cannot apply directly to the TWDB or FEMA for an FMA grant".

The flood plan line adds, after the Flood Infrastructure Fund's clause, the county's projects: their kinds, structures,
money and statuses and the largest. In Guadalupe County it reads: "FEMA's Flood Mitigation Assistance, which TWDB administers for Texas (TWDB's map of the 2015–2022 applications, read 2026-11-06), lists 1 project in Guadalupe County (1 elevation; 27 structures to elevate or acquire; $6.6M federal of $7.4M; 1 complete): Guadalupe County Elevations for Guadalupe County (FY2015) — FEMA grants a city, county or district applies for (an owner cannot apply directly) to reduce flood damage to NFIP-insured repetitive-loss structures; an application under review is not a grant". Where TWDB's map holds no project the line
adds nothing. The store is declared in `freshness.yaml` (rechecked every 180 days), counted in the county coverage and in
the gap inventory.

## FEMA Hazard Mitigation Assistance — the flood work it funded naming the county, on the same line (added 2026-11-07)

`build_hma_mitigation.py` reads OpenFEMA's `HmaSubapplications` v2 into `data/water/hma_mitigation.json`: every
subapplication a Texas city, county, district or state agency filed (4,515, as of 2026-11-06). FEMA's Hazard Mitigation
Assistance covers the Hazard Mitigation Grant Program after a disaster, Flood Mitigation Assistance, Pre-Disaster
Mitigation, BRIC and the programs before them. Four flood activities are counted per county: acquisition (a buyout),
elevation, floodproofing and flood control. A subapplication counts as funded once FEMA approved, obligated or awarded
it or the subrecipient accepted the subaward: 710 of the 1,416 flood ones. It counts as completed once it is closed or
its closeout has begun. Only the fiscal year, status, activity, benefiting counties, building locations and federal
dollars obligated are read; nothing about the subapplicant, the owners or the addresses.

| Activity | Funded | Completed | Building locations | Federal obligated | Fiscal years |
|---|---|---|---|---|---|
| Buyouts | 254 | 212 | 7,848 | $686.1M | 1997–2023 |
| Elevations | 69 | 29 | 1,624 | $254.0M | 2003–2023 |
| Floodproofing | 41 | 39 | 30 | $11.2M | 2001–2020 |
| Flood control | 346 | 266 | 137 | $666.4M | 1999–2026 |

**The counties.** FEMA lists a subapplication's benefiting counties as free text, separated by semicolons. A list naming
only Texas counties counts in each county it names. "Statewide" and "Texas" name no county. A list that also names a
county outside Texas is not placed at all, since its Texas names cannot be trusted either: Riverside, Chickasaw and
Snohomish all appear on Texas subapplications. Of the 710 funded, 649 are placed in 82 counties, 51 are not placed, 5
are statewide and 5 name no county. In Harris County, 7 funded buyouts are not placed because their lists also name
Chickasaw, La Porte or Los Angeles; they hold 165 building locations. For FEMA's older systems (eGrants, NEMIS) a
building location may be vacant land.

**The line.** The flood plan line adds, after the FMA projects, the county's funded flood work. For Galveston County:
"FEMA's Hazard Mitigation Assistance (OpenFEMA's subapplications, as of 2026-11-06) has funded, naming Galveston County
since FY2008, 6 buyouts (641 building locations, all completed), 11 elevations (437 building locations), 3 floodproofing
projects and 8 flood control projects, $152.9M federal obligated — grants a city, county or district applied for across
FEMA's mitigation programs, counted where they name the county (one naming several counts in each), never a finding
about the parcel; a bought-out property's land stays open space for good (44 CFR 80.19)". A bought-out property's land
is kept as open space for good, so a buyout near a parcel is land that will not be built on. Where FEMA funded none
naming the county, the line adds nothing. FMA is one of the programs counted here, so a funded FMA project can appear in
both clauses.

**Hand check.** OpenFEMA's own query for Texas acquisitions whose benefiting counties contain "Harris" or "HARRIS" (its
filter is case-sensitive) returned 79 funded. Of those, 70 place in Harris County under the rule, with 4,391 building
locations, as the store holds. The other 9 are two Harrison County subapplications and the 7 lists naming a county
outside Texas. Declared in `freshness.yaml` (observed, recheck 90 days), counted in the county coverage
(`hma_mitigation`) and in the gap inventory.

## Floodplain management practices (2023 regional flood plans) — on the same line (added 2026-11-06)

`build_floodplain_practices.py` reads the 2023 regional flood plans' Existing Floodplain Management Practices table from
TWDB's State Flood Plan viewer (`OOP_FP_SFPV/Floodplain_Management_Map`, its county and city layers) into
`data/water/floodplain_practices.json`. That is an entry for all 254 counties and 1,219 cities. Each field is the
planning group's answer to the question TWDB's Exhibit D asks (Data Submittal Guidelines, April 2021, section 3.7,
Table 20; sha256 `54cf14ed168d4f71…`):
- whether the entity has floodplain management regulations;
- whether it has adopted minimum regulations under Water Code § 16.3145;
- whether it is an NFIP participant;
- whether it has adopted higher standards;
- its level of enforcement (high, moderate, low, none);
- its floodplain management practices (strong, moderate, low, none);
- whether it has a stormwater or drainage fee.

The served rows also carry Unknown, and the clause says unknown. TWDB's layer of entities with a drainage fee holds
exactly the 87 cities whose own row says yes. No county row says yes.

The flood plan line gives the entry for the parcel's community: the city whose limits hold the centroid, else the
county, as on the NFIP community line. A city with no entry gives the county's, which answers outside city limits. The
clause says it is a planning group's entry, not a review of the ordinance.

**The NFIP answer is set beside FEMA's book.** The table's NFIP answer and FEMA's NFIP Community Status Book (the
program's own record, `nfip_communities.json`) disagree for 12 counties and 24 cities:
- *counties the table puts out that FEMA has in:* eleven. Cameron has been in the Regular Program since 1979. The other
  ten (Bailey, Castro, Crosby, Dickens, Garza, Kent, Lamb, Parmer, Stonewall and Throckmorton) have been in the
  Emergency Program since a date between 2000 and 2014.
- *a county the table puts in that FEMA does not list:* Yoakum, which FEMA's book has no entry for.
- *cities:* nineteen the table puts out that FEMA has in (Del Rio, Harlingen, Raymondville and Roma among them), and five
  the other way.

Sixteen joined cities have no NFIP community in FEMA's layer, so no comparison is made for them. Where the two
disagree, the clause names what FEMA's book holds.

**Joining.** Counties are joined by name, comparing without spaces or a trailing "County": the table writes "De Witt"
and, once, "Hudspeth County". The table's own codes are not used for the join, because some are another entity's:
- *a single other community's number:* the county rows for Hidalgo, Lampasas, Hamilton and Comanche carry their county
  seat's NFIP community number, and Hidalgo's carries the city's census code too. For those four the clause says the row
  may be the city's entry.
- *lists that omit the county:* the rows for Galveston, Chambers and Harris carry 481080 and 481542, which FEMA's book
  gives Jasper County and the Town of Browndell. Jefferson's and Trinity's carry longer lists, none of them the county's
  own. Fourteen county rows list several numbers.

Cities are joined in this order:
- by the census place code TxDOT's city layer shares with the table (1,159);
- else by the NFIP community that one row alone carries (45; never the placeholder 999999, which two rows share);
- else by a name no other row has (12).

Eleven of TxDOT's 1,227 city limits have no entry: Bloomington, Brazos Bend, Brock, Corral City, Dennis, Ellinger,
Hidalgo, Kingsbury, Peaster, Poetry and Starbase. The store is declared in `freshness.yaml` (rechecked every 180 days)
and the gap inventory (COMPLETE), and counted in the county coverage. No score reads it.

## Low water crossings (2023 regional flood plans) — a line of their own (added 2026-11-06)

`build_low_water_crossings.py` reads the low water crossings of the 2023 regional flood plans from TWDB's State Flood
Plan viewer (`OOP_FP_SFPV/Existing_Flood_Risk_Map`, layer 5) into `data/water/low_water_crossings.json`. There are
9,322 crossings in 247 counties:
- by kind: 8,675 roadway stream crossings, 236 roadway segments and 411 typed other;
- by flood: 8,810 in the plans' 1 percent annual chance flood, 333 in the 0.2 percent one, and 179 whose chance is
  recorded as unknown.

Each is a point of a planning group's existing-condition flood exposure that the group marked a low water crossing.
Exhibit D (April 2021, section 3.5.3, Table 14) defines the fields: the exposure type, FLOOD_FREQ ("Lowest annual
probability of occurrence"), inundation depth in feet and velocity in feet per second, and the flood risk types. No row
carries a depth or a velocity. The population, critical-facility and vulnerability fields are not kept. Exhibit D asks
for one county on an exposure, but 15 crossings list several, and the county coverage counts each one in every county it
lists.

The `low_water_crossings` line counts those within 3 mi of the centroid and names the nearest: its kind, the group's
description where it gave one, the flood the plans put it in, and the risk types. It gives the next two distances. With
none inside 3 mi it names the nearest within 10. In Johnson City it reads: "7 within 3 mi of the centroid, the nearest
151 m away, a roadway stream crossing (“25 FT W OF AVENUE I AT TOWN CREEK”) in the plans' 1 percent annual chance flood
(riverine flooding); the next 0.1 mi and 0.3 mi away". It says it is a planning group's inventory, not a closure record,
and that a road the inventory misses is not shown to stay dry. The line sits in the portal's water section, in the
memo's flooding section and in the lead export. The store is declared in `freshness.yaml` (rechecked every 180 days) and
the gap inventory, and counted in the county coverage.

Not built: the same viewer's Existing Flood Mapping Gaps (layer 11). That is 6,399 polygons, each tied to a HUC12
watershed and given one of seven reasons:
- no available floodplain data (2,755);
- data that lacks analytical rigor, Fathom (1,015);
- effective data more than 10 years old (764);
- approximate data (745);
- incomplete coverage (566);
- an Atlas 14 update required (414);
- data that lacks analytical rigor, BLE (140).

A parcel carries no HUC12 code, so the layer would need its polygons stored as an overlay. Measured on 2026-11-08, it stays unbuilt:
- **It overlaps itself.** 4,832 pairs of its polygons overlap by more than a twentieth of the smaller one, and one HUC12 holds 282 of them.
- **It covers most of the state.** Together the polygons cover about 222,600 sq mi, some 83 percent of Texas.
- **It mostly restates FEMA's map.** Most of its reasons repeat what the flood map status and flood zones lines already read from FEMA's own map: no panel, an effective date more than ten years old, an approximate Zone A. Only the planning groups' judgement of Fathom, BLE and Atlas 14 data would be new.
- **It is large.** At a 100 m tolerance it is still a 25 MB overlay.

## Unique reservoir sites and stream segments (Water Code § 16.051) — a line of their own (added 2026-11-07)

`build_unique_sites.py` reads TWDB's `Designated_Streams_Reservoirs_TWDB_2021.gdb` (ArcGIS Online item
7d77974afaa1440ea24bfdf5631cd6f1, staged in TWDB's `twdb-gis-data` bucket on 2025-08-18, the only such file there)
into `data/water/unique_sites.json`. The Legislature makes both designations; the state water plan recommends them.

- **A designated reservoir site.** No state agency or political subdivision may obtain a fee title or an easement that
  would significantly prevent the reservoir (§ 16.051(g)). Acquiring one to give property in the site retail utility
  service, or allowing an owner there to improve or develop the property, is not such an impairment (§ 16.051(i)). A
  former owner of farmland acquired for the reservoir may lease it back at its agricultural rental value until
  construction (§ 16.143), and mitigation outside the site is first offered as an easement (§ 16.144).
- **A designated stream segment.** It means only that no state agency or political subdivision may finance the
  construction of a reservoir in it (§ 16.051(f)).

**The file's stream layers are named the wrong way round.** The layer it calls designated holds five segments: Alamito
Creek (TPWT), Black Cypress Bayou, Black Cypress Creek, Pecan Bayou and Terlingua Creek. Those are exactly the five the
2022 and 2027 State Water Plans both ask the Legislature to designate (Legislative Recommendation 1). The layer it calls
recommended holds the 25 designated reaches:
- the five Region L rivers of H.B. 1016 (84th Legislature, effective 2015-09-01), whose text names them and whose notes
  in the file read "Lege designation effective 9/1/15": the Nueces, Frio, Sabinal, San Marcos and Comal;
- the twenty reaches of Regions E and H that S.B. 3 (80th Legislature, 2007) § 4.02 designated by reference to the 2007
  State Water Plan. Both plans count nineteen segments from S.B. 3, and Armand Bayou here is in two reaches. The 2007
  plan's Region H chapter endorses "the eight ecologically unique stream segments recommended in the 2006 Region H
  Regional Water Plan", which are nine reaches here.

So each status is set from the acts, by name, and the build stops if either layer stops holding exactly those names.

**The reservoir sites.** There are 22 designated sites:
- three before the 80th Legislature: Allens Creek (S.B. 1593, 76th), Post (H.B. 3096, 2001) and Lake Columbia
  (S.B. 1362, 2003);
- nineteen by S.B. 3 through § 16.051(g-1). That subsection ended their designation on 2015-09-01 "unless there is an
  affirmative vote by a proposed project sponsor to make expenditures necessary in order to construct or file
  applications for permits". The file records no such vote, so eighteen sites carry the rule and the line says so;
- Lake Ringgold, one of the nineteen, which H.B. 1042 (84th Legislature, 2015) designated again under § 16.051(g).

The 2027 State Water Plan (Phase I, adopted 2026-07-23; its proposed Amendment No. 1 says the same) recommends four
sites. Three are in the file: Coryell County Off-Channel, Millers Creek Off-Channel (the file's "Millers Creek Reservoir
Augmentation", also known as Lake Creek) and George Parkhouse II (North). The fourth, George Parkhouse I (South), is
not; meta names it with no position.

Each site is one point, its LAT and LONG, which its geometry reproduces exactly. A point is not the reservoir's pool, so
the line never says whether a parcel lies in a future lake or in land taken to mitigate one. Two county details:
- the file's "Sommervell" is Somervell County;
- Allens Creek's point, which the file places in Austin County, lies 7 m over the Brazos in Fort Bend. So the line says
  where the file places a site, and the build stops if a point lies more than 100 m outside every county named for it.

A segment's counties are those it runs at least 100 m inside. The Frio and the Nueces stray 22 m and 30 m into Real
County, Menard Creek 9 m into Hardin, and Oyster Bayou touches Galveston; none of those counts. The sites and segments
reach 49 counties.

Each site carries the projects in the 2027 plan's workbook (`swp_2027.json`, version 1) that are that reservoir. They
are matched by a name pattern read by hand, never a conveyance, intake or treatment project, and the build stops if a
pattern finds nothing. Recommended strategies:
- Marvin Nichols: Upper Trinity Regional WD, North Texas MWD and Tarrant Regional WD, online 2070, $7.36 billion;
- Lake Ringgold: Wichita Falls, 2040;
- Lake Columbia: the Angelina and Neches River Authority, 2040;
- Allens Creek: the Brazos River Authority, 2040;
- Cedar Ridge: Abilene, 2040;
- Tehuacana: Tarrant Regional WD, 2050;
- Brushy Creek: Marlin, 2040;
- Jim Bertram Lake 7: Lubbock, 2040;
- Coryell County: Multi County WSC, 2050;
- Lake Creek: the North Central Texas Municipal Water Authority, 2050.

Post, the Brownsville weir and both Parkhouse sites are alternatives only. Ten sites have no project that is the
reservoir, among them Lower Bois d'Arc, which is built. At render time, a reservoir that TWDB's Water Data for Texas
monitors within 3 km of a site's point, under a shared name, is named: Bois d'Arc Lake, 0.3 mi from the site's point.

The `unique_sites` line names the nearest site within 15 mi of the centroid and the nearest segment within 3 mi, and is
silent with neither. In New Braunfels it reads: "Comal River, 128 m from the centroid, a stream segment of unique
ecological value designated by H.B. 1016 (84th Legislature, effective 2015-09-01): designation means only that no state
agency or political subdivision may finance the construction of a reservoir in it (§ 16.051(f)); the act adds that it
does not reach a weir, a water diversion, flood control, drainage or water supply system, a low water crossing or a
recreational facility, and does not alter any landowner's existing property right". Region D's three recommended
segments carry its plan's condition: legislation affirming that the designation is unrelated to the federal wild and
scenic program or any initiative that could bring buffer zones, and that landowners keep all existing private property
rights.

The line sits in the portal's water section, in the memo's flooding and surface water section, in the lead export and
in the map popup. The store is declared in `freshness.yaml`, rechecked every 240 days so that the recheck falls after
the 90th Legislature's 2027 session. It is also in the gap inventory (NOT_APPLICABLE) and counted in the county
coverage. No score reads it.

## FEMA letters of map change — a line of their own (added 2026-11-07)

`build_flood_map_changes.py` reads two layers of FEMA's National Flood Hazard Layer
(`hazards.fema.gov`, `public/NFHL/MapServer`) for Texas communities into `data/water/flood_map_changes.json`:
- **Layer 34, the letters.** FEMA's completed determinations on a structure or lot, kept as 28,573: 22,400 Letters
  of Map Amendment and 5,533 LOMR-F, 636 LOMR-FW and 4 LOMR-VZ Letters of Map Revision based on Fill. Each has its case
  number, the date the case ended (1975 to 2026), the kind of lot, FEMA's outcome and FEMA's revalidation status.
- **Layer 1, the revisions.** 2,089 areas that a Letter of Map Revision revised: 1,993 Effective, 83 Superseded, 11
  Incorporated and 2 Revalidated, effective from 1994-06-15 to 2026-11-06.

By outcome, 22,010 letters removed a structure or property, or part of one, from the special flood hazard area; 3,461
were denied (some with the floodway named); 2,180 found it already outside as mapped; and 922 carry another outcome
(several on one case, unknown, an informational letter, or a case dropped or withdrawn). FEMA's revalidation status
reads None on 13,783, Not incorporated on 12,028, Contact Community on 1,641, Superseded on 1,018, Reevaluated on 98
and Incorporated on 5.

**What is not kept.** The letters' PROJECTNAME names the property and can carry an owner's name or a street address,
and the link to each letter's PDF leads to the letter, which does. Neither is stored. The status (every letter
Completed) and the determination type (every one a determination letter) are checked and dropped.

**What a letter means.** FEMA's fact sheet "Understanding FEMA's Summary of Map Actions and Revalidation Letter"
(October 2012; read in the copy the City of Lake Jackson publishes) gives the rule. FEMA's longer guidance on the
subject, "Summary of Map Actions and Revalidation Letters" (February 2019), answered 403 from FEMA's site and was not
retried. The fact sheet's rule:
- when a revised FIRM panel becomes effective, all earlier map changes for that panel are superseded;
- FEMA's Summary of Map Actions sorts each earlier letter as incorporated, superseded or revalidated;
- a superseded letter "is no longer valid and the property or structure is considered to be located within a Special
  Flood Hazard Area" on the revised map;
- the Revalidation Letter is the final, legally binding list of the letters that remain valid.

So the line quotes FEMA where the status is Superseded and gives every other status as FEMA writes it. A letter is
FEMA's determination for the structure or lot it names, never for a neighbour.

**Set aside.** 43 letters carry a Texas community number but a point outside every Texas county (beyond 1 km, which
allows for a point on the shore): 18 east of the Sabine, 14 north of the Red River, 10 farther north and 1 in New Mexico.
They are listed in meta and not kept. One letter is dated 2028-05-31, after the read, and keeps no date.

**The line.** The `flood_map_changes` line works from the parcel's reach: 1 km of the centroid, or half the diagonal
of a square of its gross acreage, as on the coastal barrier line.
- It counts the letters within reach by outcome and names the nearest, with its case, category, date, kind of lot,
  outcome and revalidation status.
- With none in reach it names the nearest within a mile.
- It says when a LOMR area holds the centroid, with that revision's case, effective date and status.
- It is silent with neither a letter within a mile nor a revision area.

East of Austin it reads: "the centroid lies in an area FEMA revised by LOMR 07-06-0779P, effective 2007-08-30; 14
letters within 1.0 km of the centroid, the parcel's reach — 12 removing a structure or property, or part of one, from
the special flood hazard area and 2 denied; the nearest, 278 m away: LOMR-F 99-06-1942A, ended 1999-10-19, several
lots, “Property removed” (FEMA's revalidation status: Not incorporated)".

The line sits beside the flood zones line: in the portal's development section, in the memo's Flood block and its
soils, ground and hazards section, in the lead export and in the map popup. The store is declared in `freshness.yaml`
(rechecked every 90 days; FEMA adds letters as it issues them, 728 in Texas in 2025) and in the gap inventory
(NOT_APPLICABLE). The letters are counted in the county coverage by the county holding each point: 195 counties. No
score reads it.

## FEMA flood map status — the panel in effect and the maps coming (added 2026-11-07)

`build_flood_map_status.py` reads five layers of FEMA's flood map services (`hazards.fema.gov`) for Texas maps, the DFIRM
ids beginning 48, into `data/water/flood_map_status.json`:
- **The effective panels (`public/NFHL` layer 3).** 5,445 FIRM panels on 139 maps: 136 countywide maps and three
  community-based ones (Live Oak County's of 2003, the City of El Paso's of 2006 and the City of Leona's of 2002). Each
  keeps its number, its map, its type, its effective date and scale, and the reason FEMA gives for a panel it did not
  print: 337 were not printed, 135 of them as lying outside the county and 117 as holding no special flood hazard area.
- **The preliminary maps (`PrelimPending/Prelim_NFHL` layers 0 and 3).** The areas of 17 maps issued from 2020-11-13 to
  2026-06-10, and the panels issued with them.
- **The pending maps (`PrelimPending/Pending_NFHL` layers 0 and 3).** The areas and dates of 5 maps, and their panels.

800 of the effective panels took effect before 2010, 2,406 in 2010-2012 and 866 since 2020. Half the maps' latest
panels date from 2014-08-18 or earlier.

**New panels.** A preliminary or pending map lists every panel of its map, the unrevised ones with the date they
already took effect. A new panel is one issued with the map and not already effective under its number: 495 for the
open preliminary maps and 64 for the pending ones. 42 take the place of an effective panel under their number with an
earlier letter, which the store keeps. 430 lie on the six countywide maps that would be their counties' first in the
NFHL (El Paso 152, Morris 104, Camp 70, Falls 40, Trinity 34 and Panola 30). The other 87 are new numbers on mapped
counties.

**Where FEMA's layers lag.** A map can stay listed as preliminary or pending after it took effect. The store calls a map
in effect when every new panel it lists is already in the effective layer under its number, keeps it in meta and does
not say it:
- the preliminary maps for Johnson (48251C, issued 2021-09-24) and Somervell (48425C, 2021-10-25), in effect since
  2023-09-21;
- the pending maps for Caldwell and Freestone (48055C and 48161C, 2026-06-10) and San Augustine (48405C, 2026-07-21),
  in effect on their dates.

Trinity's and Panola's preliminary maps of 2024 have reached the pending stage, and their pending maps speak for them.
Tarrant's and Dallas's preliminary maps, issued 2020-11-13, list no panels. FEMA's submittal records for them
(`Prelim_NFHL` layer 29, read for the two maps only, since a statewide query answered 500) name each a countywide
physical map revision. Their maps' latest effective panels date from 2019-03-21, so none of the revision has taken
effect. They are said as preliminary, with the note that FEMA's layer lists none of their panels.

**A county's map.** FEMA's panels lie on one statewide grid, and a panel at a county line reaches into the next county:
2,851 of the 5,445 hold a point that another map's panel also holds. So the store keeps each map's county: a countywide
map's from its DFIRM id (48 and the county's FIPS code), a community-based map's from FEMA's NFIP Community Status Book.
The reader names only the parcel's county's maps. In Daingerfield, Morris County, a panel of Cass County's map
(48067C0325C) holds the point. Morris County has no digital map, so the line says no digital panel for Morris County
holds the centroid, and then names Morris County's preliminary map. Where a county has both, the countywide map is
the one named: Leon County's 2013 map covers Leona, whose own 2002 panels remain in the layer. FEMA's
Community Status Book gives Leona's current map date as 2013-11-20.

**The line.** The `flood_map_status` line:
- names the effective panel of the county's map at the centroid, its map, its effective date and its age at the read,
  with FEMA's reason where it did not print the panel;
- where no panel of the county's maps holds the centroid, says so: the community's flood map may be on paper only, or
  there may be none;
- names a pending map of the county reaching the centroid, with the date its final maps take effect and its new panel
  there;
- names a preliminary map of the county reaching the centroid, with the date FEMA issued it, said as "a proposal, not
  final and not in effect", and its new panel there.

A map reaches the centroid where the area FEMA's layer marks for it holds the centroid, or where one of its new panels
does. A panel's rectangle can reach past that area, and the line then says the area does not reach the centroid. A
pending date that has passed since the read is said as passed. The line always ends "which map is in effect and since
when, not the flood zone on the parcel".

In Groveton, Trinity County, it reads: "no digital FIRM panel for Trinity County holds the centroid: the community's
flood map may be on paper only, or there may be none; FEMA's final maps for map 48455C (Trinity County's countywide map)
are pending and take effect on 2027-01-22: new panel 48455C0320B holds the centroid".

The line sits beside the flood zones line: in the portal's development section, in the memo's Flood block and its
soils, ground and hazards section, in the lead export and in the map popup. The store is declared in `freshness.yaml`,
rechecked every 60 days so that each pending map is read before its date. It is in the gap inventory as a MEASURE: 138
counties have a digital map. It is counted in the county coverage by each panel's map's county. No score reads it.

**Not done.** The preliminary and pending flood hazard zones themselves (`Prelim_NFHL` layer 21, `Pending_NFHL` layer
34), which would say what a new map proposes at the parcel, are not read.

## FEMA's mapped area — the zones, not the panel rectangles (fixed 2026-11-08)

Where FEMA has drawn no flood map, "no flood zone on the parcel" is not a measurement. Since the bulk passes were built,
the SFHA pass (`terrain_bulk.py --flood`) and the flood zones pass (`floodzones_bulk.py`) have left a parcel outside
FEMA's map unstamped, so its flood gate reads unknown rather than dry. They decided "outside FEMA's map" by the FIRM
panels (NFHL layer 3), and that was the defect.

**The panels are not the map.** FEMA lays its panels on one statewide grid of rectangles. The panel at a county line
reaches into the next county, whether or not FEMA mapped that county. The flood map status line already names only the
parcel's own county's maps for this reason ("A county's map", above). The two bulk passes did not. They took a parcel
inside a neighbouring county's panel as mapped, found no SFHA polygon there, since FEMA never drew one, and stamped it
dry.

Measured on 2026-11-08:
- **In the local files.** Gillespie, Blanco and Real have no digital map. The panel rule took 364 of their 757 large
  tracts in `cad_local` as mapped. FEMA's zones hold 2 of those centroids, both across the line in Hays and Kendall,
  and a third lies 1 m from the edge of Kendall's map. The other 361 were never mapped, and 359 of them were stamped
  `parcel.sfha_fraction` 0.0. Forty of them were queried at FEMA's zone layer one by one; not one had a zone.
- **Statewide.** On a 500 m grid, 11.4% of the land of the 111 counties with no digital map lies inside some effective
  panel and outside FEMA's availability layer: 67% of Blanco, 53% of Gillespie and 35% of Real. In the 143 counties
  with a map, 2.3% does.

**The rule now.** A point is inside FEMA's map where a zone polygon of the NFHL (layer 28), of any zone, Zone X
included, holds it: a digital map is tiled by its zones. `terrain_bulk.pull_mapped_area` pulls every zone polygon in
the county's box at the SFHA pull's own generalisation (`maxAllowableOffset` 0.00005, about 5 m), paged by OBJECTID,
and refuses a partial pull. `MappedArea` grows their union by 5 m, so a centroid in a thin sliver between two zones
still counts. Both are kept small, since both push the map's outer edge out. Both passes cache it as
`cad_local/.mapped_<County>.json` and no longer read the old panel caches. FEMA's availability layer (NFHL layer 0) was
tried and is not the rule. Its polygon for Live Oak County's community map (481179) leaves out ground where that map's
zones lie.

On the five counties held here, the fixed passes leave Burnet's 157 and Travis's 69 tracts exactly as they were. They
take the stamps off 64 Blanco tracts, 217 in Gillespie and 80 in Real, and those now read unknown.

**The rest of the fix.**
- *The live connector.* `landingest.FemaNfhlConnector` now returns nothing, an unknown, where no sample point of the
  parcel lies in any zone. It used to report 0.0 there, at its usual confidence. Where only some points do, the share is
  given as a floor: the provenance says how many points lie outside FEMA's map, and the confidence drops to 0.6. A
  reply the service cut short measures nothing.
- *The tract geometry.* The portal's usable-acreage measure (`geometry.py`) reads every zone the box holds. Where none
  covers the tract it lists flood as unmeasured, "FEMA has no digital flood map here: the tract was never mapped, not
  measured dry". Where zones cover part of it, it says how much was never mapped. It used to subtract nothing and say
  nothing. A gap of the source's is kept with the day's measurement, as a layer the host lacks is.
- *The flood zones line.* `floodzones_line` checks a stamp against the flood map status store. Where no panel of the
  parcel's own county's maps holds the centroid, it says nothing of zones: such a stamp came from the old rule. So the
  line stops claiming a measurement before the passes are re-run statewide.

**Still to do.** The statewide parcel files are not held here. Every county's flood and flood zones stamps are re-made
once with `python3 platform/bulk/intake_chain.py --redo flood,floodzones,ble` on the machine that holds them (`ble`
for FEMA's estimate, the next section). Until then a
stamped Gillespie-like tract keeps its `parcel.sfha_fraction` of 0.0 in the scores, though the flood zones line no
longer repeats it.

## FEMA's Base Level Engineering — an estimate where FEMA has no digital map (added 2026-11-08)

Where FEMA's digital flood map has no zone (the section above), the flood gates read unknown. On most of that ground
FEMA has a second, lesser product: **Base Level Engineering** (BLE), hydrology and hydraulics modelled and mapped for a
whole HUC8 basin, or a county, at once. TWDB, which delivers it for Texas with FEMA, says it "aims to provide technically
credible flood hazard data" and "is meant to complement the current effective Flood Insurance Rate Map (FIRM) data, but
not replace it. For areas where no flood hazard data exists, the BLE dataset may be the only source of flood risk data."
And: "BLE is considered an approximate study and users should always default to the detailed studies on the FIRM if
they are available. This BLE data can be used as best available information for areas with no flood mapping
information and areas identified on regulatory FIRM as Zone A" (twdb.texas.gov/flood/science/ble.asp, read
2026-11-08). The program reads it only in the first case, on ground FEMA's digital map has no zone on.

**What it is not.** Not a FIRM, and not regulatory: no lender's flood insurance requirement, no floodway and no permit
follows from it. A share of 0 is not a dry tract. The estimate maps the floodplains of the streams its models carry, and
a draw, a pond or local runoff they do not carry reads as outside it.

**The source.** FEMA Region 6's Estimated Base Flood Elevation viewer (webapps.usgs.gov/infrm/estbfe). Its map service
(txgeo.usgs.gov, `FEMA_EBFE/EBFE`) holds each study area with its status in layer 0 ("Data Available" or "In
Progress"), and the estimated flood extents in layer 8: `FLD_ZONE` A or AE for the 1%, X for the 0.2%. Only studies
with their data available are read.

**The pass.** `platform/bulk/ble_bulk.py --county <County>` stamps a parcel only where FEMA's mapped area
(`terrain_bulk.MappedArea`, the section above) does not hold its centroid and a study area does:

| field | what it holds |
|---|---|
| `parcel.ble_checked` | true where the pass measured; an absent share means 0 |
| `parcel.ble_1pct_fraction` | the share of the parcel in the estimated 1% annual chance floodplain |
| `parcel.ble_02pct_fraction` | the share in the estimated 0.2% floodplain, outside the 1% |
| `parcel.ble_study` | the study area(s) holding the centroid, as "HUC8 12090206 Pedernales" or "county 48299 Llano" |

Inside FEMA's map the FIRM governs and nothing is stamped. A parcel is placed by its centroid, so a tract whose centroid
lies outside FEMA's map but whose outline reaches into it is measured on its whole outline, the mapped part included;
the flood passes stamp nothing on such a tract, and the portal's tract geometry reads the estimate on the unmapped ground
only. The pass measures as the flood pass does: a tract of 100 acres or more on its outline by area, a smaller one by its
interior points. The chain runs it as `ble`, after `floodzones`.

**The pull.** The studies and extents are pulled once per county box, at the SFHA pull's generalisation (5 m), paged by
OBJECTID under the network rule, and cached as `cad_local/.ble_<County>.json` with the box they cover; a partial pull is
refused, and a county held wholly inside FEMA's map reads nothing, which is most of the 143 counties with one. A re-run
reads the cache, so the studies FEMA adds later are read by removing it.

**One extent can be a basin's whole stream network.** Llano's 1% extent (HUC8 12090204) is one polygon with 28,860 km of
outline. The service never answered for it at 5, 10 or 20 m of generalisation, but gave it on a 10 m grid in 32 seconds
(ArcGIS's `quantizationParameters` snap each vertex to a grid rather than simplify the line). So the pull first asks
which extents in the box have an outline over 20,000 km as the service keeps it: `SHAPE_Length`, in Web Mercator
metres, about 1.16 times the ground in Texas. Llano's reads 33,532 km; the next longest in Gillespie's box,
Buchanan-LBJ's at 16,625 km, the service drew in a page. Those are read on a 5 m grid, each ring then simplified here at
5 m as the service simplifies every other feature, so a vertex moves at most about 8.5 m, and the pages leave them out.
A page that still does not answer within a minute is not asked again as it was, since the server may still be drawing
it, but at a fifth of the size, down to one feature, which has five minutes; a feature that does not answer even alone
goes to the grid as well, and the size grows back after each page that answers (`arcgis_pull.query` takes a `tries` for
this; a refusal is never retried either way). The cache lists the features read on a grid under `gridded`. Before the
pull asked about outlines, Gillespie's and Real's each found Llano's extent by timing out on the pages that held it, and
the service, still drawing those, did not answer for two small extents just ahead of it either; their passes took 27
and 32 minutes. Asking first, they took 12 and 19. The question also sends Upper Frio's 1% extent (HUC8 12110106,
36,761 km as the service keeps it) to the grid, though the service had drawn it: an outline's length does not tell the
two apart. On the grid it moved 111 of Real's 255 shares, by 0.3 points at most, and none of Gillespie's.

**Measured on 2026-11-08**, on the five counties held here (the large tracts in `cad_local`):

| county | large tracts | outside FEMA's map | in a study with its data | with some 1% share | with some 0.2% share | studies read | 1% / 0.2% polygons read |
|---|---|---|---|---|---|---|---|
| Blanco | 108 | 105 | 105 | 87 | 81 | 6 | 6,729 / 38,684 |
| Burnet | 157 | 0 | — | — | — | none: every tract is inside FEMA's map | — |
| Gillespie | 394 | 394 | 394 | 371 | 364 | 6 | 5,867 / 74,012 (1 on a grid) |
| Real | 255 | 255 | 255 | 255 | 254 | 5 | 8,448 / 184,114 (2 on a grid) |
| Travis | 69 | 0 | — | — | — | none: every tract is inside FEMA's map | — |

**Checked a second way.** 14 of the stamped tracts in Blanco, Gillespie and Real were drawn at random, in each county
four with a 1% share and one without (Real has none without), and measured again apart from the pass: the studies and
extents read afresh from FEMA's service in each tract's own box on a 5 m grid with no simplification, where the pass
simplifies the line at 5 m, each hole given to the outer ring that holds it, and the overlap measured on the Texas
Centric Albers equal-area projection (EPSG:3083). The pass's 1% shares agree to within 0.2 percentage points (median
0.0), its 0.2% shares to within 0.4 (median 0.1). The 0.2% band outside the 1% is narrow, so 5 m of simplification moves
its share most: on the 656-acre Gillespie tract where the two differ by 0.4 points, it is 9.5 acres averaging 7 m wide.

**Where it reaches.** The flood zones line says it where it is stamped, in place of the zones it cannot speak of: "FEMA
has no digital flood map here; its Base Level Engineering estimate (HUC8 12090206 Pedernales) puts 11% of the parcel in
its estimated 1% annual chance floodplain and 6% more in the 0.2% — an approximate study, not a regulatory map: no
insurance requirement, floodway or permit follows from it, and a draw its models do not carry reads as outside it". The
portal's tract geometry asks for the estimate only where FEMA's zones leave the tract unmapped. It reads the pass's
county cache where that covers the tract's box (the cache records the box it was read for; Real's, the largest here at
108 MB, takes about 4 seconds and 0.8 GB of memory to read, once per tract, since the portal keeps a complete
measurement), else FEMA's service as the pass reads it but without the smaller pages, so a measurement does not wait out
a slow service; an extent with a long outline is still read on the grid, asked once. It lists the estimate beside the
FIRM's rows on that ground, under the class `estimate` (`usable-acreage.md`), with the studies read and the share of the
unmapped ground they cover.

**What it moves: nothing.** No score, gate, net developable figure, usable acreage or cost input reads it. Whether FEMA's
estimate should count against a tract where FEMA has no map is a policy choice left open.

**Still to do.** The pass runs where the statewide parcel files are held, with the flood fix:
`python3 platform/bulk/intake_chain.py --redo flood,floodzones,ble`.

## FEMA base flood elevations — the lines and cross-sections near the parcel (added 2026-11-07)

`build_flood_elevations.py` reads two layers of FEMA's National Flood Hazard Layer (`hazards.fema.gov`,
`public/NFHL/MapServer`) for Texas maps into `data/water/flood_elevations.json.gz`:
- **Layer 16, the base flood elevation lines.** 78,330 lines on 122 maps, each with the elevation FEMA prints for the
  1%-annual-chance flood's water surface where the line crosses the floodplain: 5 to 6,353 ft, all on NAVD 88, all in
  feet but six in U.S. survey feet, which are kept so.
- **Layer 14, the cross-sections.** 57,854 cross-sections of the flood studies on 119 maps, 36,324 of them lettered on
  the map, each with its stream, letter, station and FEMA's regulatory water surface elevation. 57,381 carry an
  elevation. 26 on the City of El Paso's 2006 map are on NGVD 29 and are said so: the two datums differ by a foot or
  more in places, and no conversion is made.

**Set aside.** 333 lines and 76 cross-sections filed under Henderson County's map (48213C) lie on the Ohio River and
Harmon Creek, by East Liverpool, Ohio: no vertex is in a Texas county or within 1 km of one. They are listed in meta and
not kept. A cross-section across the Red River or the Sabine reaches the far bank, has vertices in Texas, and is kept.

**Values that cannot be FEMA's meaning.** FEMA's -8888 and -9999 placeholders mean no value (337 cross-sections), and so
does 0: no Texas flood surface sits at zero, and the 84 that read 0 are all lettered cross-sections on Hunt County's map.
52 more elevations are set aside and listed, each with its reason:
- 25 where the cross-section's length unit is miles: its station is in miles, and its elevation's unit is unstated;
- 12 where elevation and station are equal, one field copied into the other: on Escondido Creek and a tributary in
  Bexar County (elevations of 2,639 to 2,647 ft beside a creek at 570 to 620 ft), and on two Tarrant County streams
  (stations of 585.1 and 595.4 ft at the head of a stream whose next station is 4,171.6 ft);
- one above Texas's highest ground: 52,518 ft on Sloan Creek in Collin County, whose other 48 cross-sections read
  524.57 to 628.22 ft;
- 14 where the two FEMA layers disagree: the cross-section's water surface lies more than 100 ft from every base flood
  elevation line of its own map within 300 m of its middle, where the stream runs, which no 300 m of Texas stream
  falls. Leon Creek's 2.0 ft beside lines at 950 to 956 ft is one; Kerr County's Elm Creek at 156.8 ft beside lines at
  1,650 to 1,674 ft, a misplaced decimal, another. Each is listed with the lines' elevations. 31,127 cross-sections have
  a line of their map so near and are checked; the other 26,268 are not.

Nothing subtler is judged. A check of each elevation against its neighbours on the same stream was tried and refused:
on Escondido's tributary four wrong values agree with one another and outvote the one right one, and long creeks such
as Leon Creek rise 500 ft along a single map. A value FEMA publishes otherwise is kept as FEMA's.

**What it is not.** A base flood elevation is the flood's water surface where FEMA draws the line or the cross-section.
Between them a surveyor reads it along the stream from FEMA's Flood Insurance Study profile. It is not the ground's
height, and the line makes no comparison with any ground: only an elevation certificate puts a structure's floor beside
it. Zones FEMA maps with one elevation for the whole zone (lakes, much of the coast, AH and AO zones) carry it on the
flood zone, which this does not read, so the line's silence does not mean there is no base flood elevation.

**The line.** The `flood_elevations` line works from the parcel's reach: 1 km of the centroid, or half the diagonal of a
square of its gross acreage, as on the coastal barrier line.
- It counts the base flood elevation lines within reach, gives their range in each unit and datum, and names the
  nearest, with its distance and elevation.
- With none in reach, it names the nearest within a mile.
- It names the nearest cross-section carrying a regulatory water surface elevation, with its stream, letter, station,
  elevation, datum and distance: within reach, or, where no line lies in reach, within a mile.
- It is silent with neither within a mile.

Beside Onion Creek in south Austin it reads: "3 base flood elevation lines within 1.0 km of the centroid, the parcel's
reach, from 515 to 521 ft (NAVD 88), the nearest 242 m away at 521 ft; the nearest cross-section with a regulatory
water surface elevation, on Onion Creek (an unlettered cross-section, station 74,752 ft), 53 m away: 520.5 ft (NAVD 88)".

The line sits beside the flood zones line: in the portal's development section, in the memo's Flood block and its
soils, ground and hazards section, in the lead export and in the map popup. The store is declared in `freshness.yaml`
(rechecked every 90 days) and in the gap inventory as a MEASURE (135 counties hold a line or a cross-section with an
elevation), and counted in the county coverage by each line's first vertex. No score reads it.

## FEMA's Limit of Moderate Wave Action — Coastal A Zones near the parcel (added 2026-11-07)

`build_wave_action.py` reads the National Flood Hazard Layer's layer 19 for Texas maps into
`data/water/wave_action.json.gz`: 384 lines on 11 coastal maps, 166,714 vertices and 1,920 km in all. FEMA draws the
Limit of Moderate Wave Action as the inland limit of the area where the 1%-annual-chance flood brings breaking waves of
1.5 ft or more. The AE ground between it and the VE zone is what FEMA calls a Coastal A Zone. FEMA recommends a V
zone's open foundation there, and a community's flood ordinance or adopted building code may require one. Five coastal
maps with VE zones draw no such line: Calhoun, Cameron, Jackson, Kleberg and Victoria counties' (48057C, 48061C, 48239C,
48273C, 48469C). They mark no Coastal A Zone, and the line is silent there.

**Which side faces the waves.** FEMA does not digitize the line in one direction. Of the lines given a side, 169 have
the waves on their left and 123 on their right, both ways on the same maps. So the builder reads each line's seaward
side from FEMA's own zones beside it (layer 28, read for this and not stored), probing 15 m and 40 m out from the middle
of every segment:
- **VE adjacency.** Where one side lies in a VE zone and the other does not, the VE side is seaward: FEMA draws the line
  landward of the VE zone.
- **An elevation step.** Where both sides lie in AE zones that carry one elevation for the zone, on the same datum and
  unit, and the two differ, the higher side is seaward: a coastal elevation carries the wave on top of the surge, and
  the waves shrink landward.

A line gets a side when its VE adjacency points one way along at least 90% of the length that shows it, and no
elevation step points the other way. With no VE adjacency, it gets a side when its elevation steps point one way along
90% of over 100 m. 292 lines get a side. 92 lines (154 km) keep none, and the line says so. Where both tests speak, on
74 lines, they agree on 73. Each line's evidence, in metres, is stored with it, and the suite checks that every stored
side is the one its evidence decides.

**A check of the reader.** Points inside VE zones are seaward by definition. Of 5,686 such points within a mile of a
line with a side, 15 of the 2,675 within 250 m of the line read landward (0.6%). Beyond 250 m, 94 of 3,011 do (3.1%),
where another shore or a channel can lie between the point and the line. So the line says the side only within 250 m.
The check uses the same zones the sides were read from, so it tests the reader's geometry and the one-side-per-line
rule more than the sides themselves.

**The line.** The `wave_action` line names the nearest such line within a mile, its map and its distance, and whether
it lies within the parcel's reach (1 km, or half the diagonal of a square of its gross acreage), so that it may cross the
parcel. Within 250 m it says which side the centroid lies on: seaward, toward the VE zone, or landward. Past 250 m, past
the end of the line, or on a line with no side, it gives no side and points to the FIRM panel. It always says the side
is read from FEMA's zones, not surveyed, and is not a flood zone determination. It is silent with no line within a mile.

At a point in Galveston County (29.26615° N, 94.87493° W) it reads: "the line FEMA draws on map 48167C runs 114 m from the centroid, within the
parcel's reach (1.0 km), so it may cross the parcel, and the centroid lies on its seaward side, toward the VE zone —
the inland limit of breaking waves of 1.5 ft or more in the 1%-annual-chance flood. FEMA calls the AE ground between it
and the VE zone a Coastal A Zone and recommends a V zone's open foundation there; a community's flood ordinance or
building code may require one. The side is read from FEMA's zones either side of the line, not surveyed, and is not a
flood zone determination".

The line sits beside the base flood elevations line: in the portal's development section, in the memo's Flood block
and its soils, ground and hazards section, in the lead export and in the map popup. The store is declared in
`freshness.yaml` (rechecked every 90 days) and in the gap inventory as a MEASURE (14 counties hold a line's first
vertex), and counted in the county coverage. No score reads it.

## NOAA's tide stations — the sea level trend, extreme water levels and flooding days near a low-lying parcel (added 2026-11-07)

`build_tide_stations.py` reads three records from NOAA CO-OPS's Derived Product API
(`api.tidesandcurrents.noaa.gov/dpapi/prod/webapi/`) for every long-term water level station within a Texas county or
1 km of one, into `data/water/tide_stations.json`:
- **The sea level trend.** A linear trend in the station's monthly mean sea level over its record, in inches a decade
  with its 95% error. It is relative sea level, so the land's own sinking is in it. 13 Texas stations carry one, from
  1.38 in a decade at Freeport Harbor to 4.8 at Eagle Point, in Galveston Bay.
  Galveston Pier 21's record runs from 1904: 2.61 inches a decade (± 0.04). Five records join two stations, and NOAA's
  note saying so is kept.
- **The extreme water levels.** NOAA's generalized extreme value fit to the station's annual highest water levels,
  giving the level with a 50%, 10%, 2% and 1% chance of being reached in any year, each with its 90% interval, in feet
  above mean higher high water. Beside it are the annual highs themselves, restated by NOAA at the sea level of the
  station's datum epoch. 9 stations have a fit; Port Mansfield is listed without one. At Galveston Pier 21 the 1%
  level is 8.49 ft (6.35 to 12.44), and the highest of its 118 annual highs is 10.53 ft, in 2008. At Texas Point the 1%
  level is 5.41 ft, yet its record holds 12.47 ft in 2008, the year of Hurricane Ike: the fit is NOAA's, and its
  interval is wide.
- **The high tide flooding days.** How many days of each calendar year the station's water reached NOAA's minor,
  moderate and major high tide flooding thresholds. The builder keeps the latest finished year the record covers to
  90%: 2025 at 8 stations, 2019 at Sabine Pass and 2021 at Corpus Christi. Eagle Point had 23 minor days in 2025,
  Galveston Pier 21 had 4. NOAA's decadal projections of those days, under the 2022 report's five scenarios, are kept
  for the 6 stations NOAA projects: Morgans Point, Eagle Point, Galveston Pier 21, Rockport, Corpus Christi (NOAA's Bob
  Hall Pier) and Port Isabel. They come from one read of NOAA's `htf_projection_decadal` product for every station it
  projects, held to NOAA's own row count; a count that is not days in a year, a missing threshold or two sources for one
  station stops the build. At Galveston Pier 21 minor flooding averages 30 to 35 days a year in the 2030s and 120 to 250
  in the 2050s, from the Low to the High scenario (35 and 170 on the Intermediate); at Eagle Point, 60 to 75 and 185 to
  280.
- **The sea level rise scenarios** (added the same day, from NOAA's `slr_projections` product). The 2022 Interagency Sea
  Level Rise Technical Report's five scenarios of relative sea level (Low, Intermediate-Low, Intermediate,
  Intermediate-High and High), in cm above each site's 2005 level, every decade from 2020 to 2150, each with NOAA's
  range. NOAA projects 9 sites on the Texas coast:
  - 5 of the 13 stations: Sabine Pass, Galveston Pier 21, Rockport, Corpus Christi and Port Isabel;
  - the closed gauges at Galveston's Pleasure Pier and at Freeport;
  - the PSMSL sites at Port Mansfield and Padre Island.

  The report's 1-degree grid is left out: its points interpolate between sites. At Galveston Pier 21 the scenarios put
  relative sea level 1.4 to 2.1 ft above its 2005 level by 2050, from the Low to the High (1.6 ft on the Intermediate),
  and 2.7 to 8.1 ft by 2100 (4.8 ft on the Intermediate). The build stops on an answer short of NOAA's own count, on
  projections in another unit or from another report, and on a site missing a scenario or not starting at zero.

**The line.** The `tide_station` line names the nearest station within 50 km and its distance, then its trend, its 10%
and 1% annual-chance levels with the 1% interval, its highest annual high, and its flooding days. After the trend it
gives the scenarios at the nearest site NOAA projects within 50 km, named where it is not the station: the Low to High
range by 2050 and by 2100, and the Intermediate. After the flooding days, it gives NOAA's projected minor flooding days
there in the 2030s and the 2050s, where NOAA projects them. It speaks only where
NOAA's sea level rise mapping puts the centroid's pixel, or one beside it, under water at some rise through 10 ft, the
parcels for which the station's water matters. It always says this is the water at the station, not on the parcel; that
a trend is a past rate, and a scenario a possible future, not a forecast; and that an extreme level is still water,
without its waves. The scenarios' feet are above the sea level of 2005, and the sea level line's above mean higher
high water, a tidal datum: the two do not share a zero, so a scenario's foot is not the sea level line's.

At 29.30° N, 94.80° W, beside Galveston Pier 21, it reads: "NOAA's nearest tide station, Galveston Pier 21 (8771450), 1.3 km from the centroid
(NOAA CO-OPS, read 2026-11-07): relative sea level there rose 2.61 inches a decade (± 0.04 in) over 1904–2025, the
land's sinking included; NOAA's 2022 interagency sea level rise scenarios there put relative sea level, above its 2005
level, at 1.4 to 2.1 ft by 2050 from the Low to the High scenario (1.6 ft on the Intermediate) and 2.7 to 8.1 ft by 2100
(4.8 ft on the Intermediate); NOAA's extreme water levels there are 3.66 ft above mean higher high water with a 10% chance in
any year and 8.49 ft with a 1% chance (90% interval 6.35 to 12.44 ft), and the highest of its 118 annual highs,
restated at the sea level of its 1997–2001 datum epoch as NOAA does, was 10.53 ft, in 2008; 4 days of minor high tide
flooding in 2025; NOAA's 2022 projections put minor high tide flooding there at 30 to 35 days a year in the 2030s and
120 to 250 in the 2050s, from the Low to the High scenario (35 and 170 on the Intermediate) — the water at the station,
in the bay or pass it stands in, not on the parcel …".

The line sits beside the sea level line: in the portal's development section, in the memo's hazard history and area
risk block, in the lead export and in the map popup. The store is declared in `freshness.yaml` (rechecked every 180
days) and in the gap inventory as a MEASURE, and counted in the county coverage by each station's position. No score
reads it.

## NOAA's storm surge risk maps — the area around the parcel, Category 1 to 5 (added 2026-11-07)

`build_storm_surge.py` reads the National Hurricane Center's National Storm Surge Risk Maps, version 4 (Texas to Maine,
reprocessed in June 2026), into `data/water/storm_surge.json.gz`:
- **What NHC maps.** For each hurricane category, the Maximum of MEOWs (MOM): in each SLOSH model cell, the highest water
  of tens of thousands of hypothetical hurricanes of that category (varying forward speed, radius of maximum winds,
  landfall and direction), from a high tide initial water level. NHC merges the basins into one surface, subtracts the
  ground (NOAA OCM's coastal DEMs, else USGS 3DEP, at about 10 m) and bins the depth in whole feet: class 1 is 0 to 1 ft,
  21 is more than 20 ft, and 99 marks leveed areas NHC does not assess. Water bodies and dry ground are no data.
- **What is kept.** The Texas window summed into cells of 7.5 arc-seconds (about 230 m by 200 m): per cell and category,
  the share flooded, and flooded more than 3, 6 and 9 ft deep (the steps of NHC's Potential Storm Surge Flooding Map,
  beside 1 ft); and the leveed share, the same at every category (checked). Only the five category GeoTIFFs and their
  metadata are read from NHC's 1.65 GB archive, by byte range, each held to the archive's size and CRC-32. A class outside
  1 to 21 and 99, or mapped ground on the window's west, north or south edge, stops the build.
- **What it holds.** Of the cells whose centre lies in a Texas county, 145,840 hold flooded ground at Category 1 and
  428,727 at Category 5, in 23 counties: the most in Brazoria (47,419 at Category 5), Jefferson (44,448) and Kenedy
  (41,991). Fort Bend, Jasper and Newton have flooded ground only from Category 3. The 8,748 leveed cells lie in Brazoria
  (Freeport), Galveston (Texas City), Jefferson (Port Arthur) and Matagorda counties.
- **Checked by hand.** At Galveston Island, Baytown, downtown Corpus Christi, Beaumont and Rockport, the store's shares
  within 1 km were set against the raw 10 m pixels within 1 km, category by category: within 1.8 points everywhere (at
  Baytown in a Category 3, raw 48.7%, 30.4%, 19.2% and 13.1%; the store 49.0%, 31.4%, 19.8% and 13.4%). The differences
  are the cells' edge on the 1 km circle.

**The line.** The `storm_surge` line takes the cells whose centres lie within the parcel's reach of the centroid (1 km,
or half the diagonal of a square of its acreage where that is more). For each category it gives the share of that area
NHC maps as flooded ground, and as flooded more than 3, 6 and 9 ft deep, and then the share inside a levee system NHC does
not assess. With nothing flooded within the reach, it gives the nearest flooded ground within 10 km and the lowest
category there; farther than that it says nothing. At 29.30° N, 94.80° W, on Galveston Island, it reads "Category 1,
59%, 14%, under 1%, 0%; Category 2, 99%, 69%, 27%, under 1%; Category 3, over 99%, 99%, 99%, 58%" and so on. In downtown
Houston (29.76° N, 95.37° W) 1% of the area within 1 km is flooded in a Category 1 and 13% in a Category 5, all of it
along Buffalo Bayou. Inside Texas City's levee the whole area within 1 km is leveed ground NHC does not assess.

**Its limits.** It never reads one pixel. NHC gives the maps "for general education/awareness of the storm surge hazard
at a city/community level (not for a parcel level or grid cell assessment)", showing "the scale of potential flooding,
not the exact location". A MOM is the near worst case for its category, the highest water of thousands of modeled
storms, not one storm and not a probability. The maps are not the evacuation zones, they do not account for erosion,
subsidence, sea-level change or future construction, and surge can reach beyond the SLOSH grids. Open water counts in
the area but is never mapped as flooded ground. No score reads it.

## Flash flood risk areas (TWDB, Senate Bill 3) — the parcel's 1 km cell (added 2026-11-06)

`build_flash_flood_risk.py` reads TWDB's Senate Bill 3 map service into `data/water/flash_flood_risk.json`: the Flash
Flood Hazard Analysis Grid, 83,551 cells of 0.01° (about 1 km) at 83,509 locations (a location
two subbasins' grids share is kept once, their values agreeing), and the provisional Flash Flood Hazard Areas drawn from
the 2024 Flood Quilt. The 12,149 pieces TWDB includes in the risk area (9,800 with buildings at
moderate to high hazard, 1,833 over a park, 516 with a camp, campground or RV park) are counted on
the server by cell, class and county; they fall in 6,994 cells across the 30 counties. By TWDB's
classes, 63,421 locations are low, 11,274 medium and 8,814 high. The floodplain pieces TWDB
leaves out of the risk area are not read.

What the law says. Senate Bill 3 (89th Legislature, 2nd called session) added Water Code §§ 16.501–16.502. A "flash
flood-prone area" is an area in the governor's disaster declaration for the July 2025 Hill Country floods. TWDB "shall
identify each area in a flash flood-prone area that: (1) has a history of consistent or severe flooding; and (2) ...
warrants the installation, maintenance, and operation of one or more outdoor warning sirens". Inside a city the city,
and in a county's unincorporated area the county, "shall install, maintain, and operate" the siren. TWDB's
identification "is final and binding", and TWDB "may not approve financial assistance, other than financial assistance
for an outdoor warning siren, ... for a county or municipality until the county or municipality certifies to the board
that it is in compliance".

What the map is. TWDB's User Guide (version 2.0, effective October 2026): the Flash Flood Hazard Index combines 13
weighted factors at 1 km, low below 0.525, medium from 0.525 and high from 0.55, the classes set against Base Level
Engineering depth and velocity in 22 watersheds. The risk area is where an index of at least 0.525 meets exposure in the
0.2 percent annual chance floodplain: within 500 m of a camp, campground or RV park, over a park, over a building, or a
building within 500 m of a NOAA flash flood record, with waterbodies excluded. It is provisional: counties may request
revisions and Siren Not Warranted determinations before TWDB finalizes it.

The `flash_flood_risk` line reads the parcel's cell at render time. At Hunt, in Kerr County, it reads: "flash flood risk: the parcel's 1 km cell scores 0.556 on TWDB's Flash Flood Hazard Index, TWDB's high class (0.55 and up), and holds part of TWDB's provisional Flash Flood Risk Area, in the 0.2 percent (500-year) floodplain: 2 pieces with a camp, campground or RV park; TWDB counts 55 buildings and an estimated 116 people in the cell's 500-year floodplain (TWDB's Senate Bill 3 provisional Flash Flood Risk Area map, read 2026-11-06) — a provisional 1 km screening of where outdoor warning sirens may be warranted in the 30 counties of the July 2025 disaster declaration, which TWDB says is not for site-specific or parcel-level determinations and whose absence is not absence of risk; a required siren is the city's or the county's to install (Water Code §16.502(c)), not the landowner's". The
index is cut, not rounded, to three decimals, so an index just under 0.525 never reads as the medium class. Outside the
grid it says nothing. No score reads it.

What it is not, in TWDB's words: "not intended for site-specific or parcel-level determinations"; "This product should
not be used for regulatory determinations"; "Absence from the mapped areas should not be interpreted as absence of
risk". It is not a FEMA flood zone (the floodzones line gives that) and not a forecast. The store is declared in
`freshness.yaml` (rechecked every 30 days while the map is provisional), counted in the county coverage, and in the gap
inventory as not applicable outside the 30 counties.

## Coastal Barrier Resources System (USFWS) — the unit, its type and its dates (added 2026-11-06)

`build_cbrs.py` reads the CBRS Mapper's map service (USFWS's data, served by USGS) for Texas, the units whose numbers
start with T: the prohibition-date polygons and the units' names, into `data/overlays/cbrs.geojson`. That is
67 polygons in 35 units, 17 of them System Units and
18 Otherwise Protected Areas, by type and flood insurance date: 2 Otherwise Protected Area, flood insurance from 1983-10-01; 20 Otherwise Protected Area, flood insurance from 1991-11-16; 15 System Unit, flood insurance from 1983-10-01; 29 System Unit, flood insurance from 1990-11-16; 1 System Unit, flood insurance from 1991-11-16. The
1982 units' other prohibitions date from 1982-10-18. Geometry is kept to 0.5 m and six decimals.

FWS's metadata gives the words the line uses. In a System Unit "most new Federal expenditures and financial
assistance, including Federal flood insurance, are prohibited"; in an Otherwise Protected Area "the only Federal
spending prohibition ... is the prohibition on Federal flood insurance". FI_Date is "the date on which the prohibition
on Federal flood insurance first took effect for a given area": a structure built, or permitted and under construction,
before it may be insured, and a policy cannot be renewed once the structure is substantially improved or damaged.
SU_Date is when the other prohibitions ("dredging and disaster assistance") took effect.

The `coastal_barrier` line reads the centroid at render time. On Matagorda Peninsula it reads: "coastal barrier: the centroid lies inside CBRS unit T07 Matagorda Peninsula, a System Unit, where most new federal expenditures and financial assistance, including federal flood insurance, are prohibited: federal flood insurance covers only a structure built (or permitted and under construction) before 1990-11-16, the area's flood insurance prohibition date, and a policy cannot be renewed once the structure is substantially improved or damaged; the other prohibitions (FWS names dredging and disaster assistance) took effect 1990-11-16; the centroid is 62 m inside the unit's mapped boundary (USFWS CBRS prohibition-date polygons, read 2026-11-06) — the official CBRS maps control and FWS makes the official determination; not a flood zone". Within 20
feet of a unit's mapped boundary, FWS's buffer zone, the line says FWS's data are not to be used for an in/out
determination, and names the unit across a shared boundary. Outside every unit it names the nearest within the
parcel's reach (1 km, or half the diagonal of a square of the parcel's gross acreage when that is larger), since a
parcel can reach into a unit its centroid misses. Inland it says nothing. The official CBRS maps control and FWS makes
the official determination. It is not a flood zone, and no score reads it.

FWS's use constraints are kept in the overlay's meta and in `platform/docs/data-rights.md`. One of them is "User must
share data products developed using this source data set with the U.S. Fish and Wildlife Service". Whether a derived
report goes to FWS is Ethan's decision. The overlay is declared in `freshness.yaml` (rechecked every 180 days) and among
the gap inventory's water overlays.

## Rainfall normals and planning areas (TWDB overlays) — read at render time

`build_overlays.py` now also converts TWDB's precipitation shapefile (the
NRCS/PRISM 1981–2010 annual normals in one-inch bands, 54 polygons, file of
2014-10-29) and the regional water planning areas (16 regions, A–P) into
`data/overlays/precip_normals.geojson` and `rwpa.geojson`; `rainfall.py`
looks both up by point through `landoverlay.Overlays`. The `rainfall` site
line reads "mean annual precipitation about 33 in — the 1981–2010 normal
(NRCS/PRISM, …) for the band the centroid falls in in Travis County; a
30-year average for a one-inch band, not a measurement at this parcel and
not this year's rain (the drought line says this week)". The planning
area's letter and name join the modeled-available-groundwater line's head
("regional water planning area K (Lower Colorado)"). No score reads either.

## Springs (USGS NWIS) — nearest registered spring

**Since 2026-10-31 (round 6, step 52)** `build_springs.py` reads the Water Data OGC API's `monitoring-locations`, site
type SP, in place of the retired NWIS site service: the same 2,149 springs, coordinates within a ten-millionth of a
degree, the hydrologic unit kept to eight digits with the twelve beside it. The text below is the 2026-09-15 build's.

`build_springs.py` reads every Texas site of type SP the USGS has
registered (2,149 on 2026-09-15) with its site number, name, coordinates,
county and hydrologic-unit codes and the local aquifer code where one was
assigned, into `data/water/springs.json`; USGS's aquifer-code reference
serves only an HTML page here, so codes stay codes. The `springs` site
line finds the nearest within 6 mi at render time, counts the others in
that radius, sets the parcel's groundwater district beside it, and says
that a registered point at its recorded coordinates is not a statement
that the spring flows today and nothing about water under the parcel.
No score reads it.


**Aquifer names.** The legacy code reference the builder read answers HTML
now, so the committed springs store carries codes without names; the
springs lookup names a code at render time from
`data/water/usgs_aquifer_codes.json` (`build_usgs_aquifer_codes.py`, the
USGS API's `aquifer-codes` collection, 8,856 codes), which names all 130
codes on the store. A name for a code, nothing about the spring's flow.

## Surface water quality monitoring stations (TCEQ SWQM) — where samples are taken

`build_swqm_stations.py` reads TCEQ's SWQM station layer (10,291 stations
with a location; 2,860 active; 1,136 with a co-located USGS gauge; read
2026-09-16) into `data/water/swqm_stations.json` with the station id its
results are published under, the water body and place in words, the type
(stream, reservoir, estuary, tidal stream, canal, pipe or outfall, spring…),
whether it is ambient monitoring, the classified segment and whether the
station sits on it, basin, county and status. `swqm.py` finds the nearest
at render time and the `water_quality_monitoring` line reads "water quality
monitoring: nearest TCEQ SWQM station 248 m from the centroid in Harris
County is 11348 Buffalo Bayou At Ih 35 (tidal stream; ambient monitoring;
not active; on segment 1013); 90 stations within 5 mi, 32 active (TCEQ SWQM
stations, read 2026-09-16) — a place TCEQ samples, keyed by the station id
its results are published under; no result is carried here, so this says
nothing about the water's quality — the impaired-waters line reads TCEQ's
assessment — and nothing about water under this parcel". No score reads it.


**The portal's record for the nearest station.** The Water Quality Portal
(EPA, USGS and NWQMC; https://www.waterqualitydata.us) summarises, per
station, year and characteristic, how many results each organisation has
submitted and when the last arrived. `build_wqp_stations.py --fetch`
pulls that summary county by county (`dataProfile=periodOfRecord`) and
keeps per station the organisation, name, type, coordinates, first and
last year, results by characteristic type with their last years, and the
last submission date (`data/water/wqp_stations.json`). The monitoring
line appends: "; the Water Quality Portal holds 67,483 results 1973–2024
for the nearest station with results, 0.8 mi away (TCEQMAIN-12302, LAKE
TRAVIS NEAR DAM, a lake or reservoir station of TCEQ SWQM): physical
41,808, major ions and non-metals 21,866, nutrients 2,398, field notes
484 and 9 more types; last result submitted 2025-02-02; 6 such stations
within 3 mi (Water Quality Portal summaries read 2026-09-16) — what has
been sampled there and when, not a result, not a standard and not the
water's condition; the results stay at the portal by station id". No
value is carried: a count of nutrient results is not a nutrient level.

**What those samples found.** `build_wqp_results.py` pulls the portal's
own results for six characteristics a water screen actually turns on —
total dissolved solids, chloride, sulfate, nitrate as nitrogen, specific
conductance and arsenic — statewide, one characteristic at a time. Each
zipped archive is streamed, summarised per station and deleted; the
manifest keeps its bytes, sha256 and row counts, so the pull is
traceable and resumable. `data/water/wqp_results.json` holds 18,925
stations and 2,585,799 kept results: per station and characteristic the
count, the non-detects, the first and last sample dates, the latest
value with its date and sample fraction, and the median, lowest and
highest.

Three rules protect the numbers. Units are converted only from an
explicit allowlist per characteristic, so a per-mass figure (mg/kg,
µg/g — sediment or fish tissue) is dropped rather than read as a
concentration in water, and a load (tons per day) is dropped rather than
read as one; a ton per acre-foot is a concentration and is converted at
735.5 mg/L. A reference temperature is a condition, not a unit, so
"µS/cm @25C" is read as µS/cm. Nitrate is kept only where the unit or
the method specification says the result is as nitrogen: a
nitrate-ion figure, and one with no basis stated at all, are both left
out rather than silently treated as nitrogen. Non-detects are counted
separately and never valued at zero — a reporting limit is not a
measurement of nothing.

The monitoring line carries them after the station's sampling record:
"; samples there found TDS 292 mg/L on 2024-08-28 (unstated; 1,085
results 1982–2024, median 269) · chloride 56.7 mg/L on 2024-08-28
(Total; 686 results 1973–2024, median 53) · …". A station whose every
result for a characteristic was a non-detect says that instead. What a
sample found at a station on a day is not the water's condition today,
not a standard — no drinking-water limit applies to raw surface water —
and not this parcel's water. Nothing scores it.

## Watersheds (USGS WBD subbasins via TWDB) — the drainage unit

`build_overlays.py` converts TWDB's copy of the USGS Watershed Boundary
Dataset's 8-digit subbasins (208 in and around Texas) into
`data/overlays/huc8.geojson`; `rainfall.py` looks the centroid up in it,
and the `watershed` site line reads "watershed: Austin-Travis Lakes (HUC8
12090205) in the Middle Colorado-Llano basin; the nearest mapped reach is …
(USGS Watershed Boundary Dataset via TWDB) — the drainage unit the centroid
lies in, a hydrologic boundary and not a permit or planning boundary". The
12-digit units (8,161 in TCEQ's copy) are not carried: their geometry is
too large to commit for a name. No score reads it.

## Design storms (NOAA Atlas 14 Volume 11) — the cell's rainfall depths

`build_designstorm.py` pulls NOAA's Texas precipitation-frequency grids
(30 arc-seconds, NAD83, published 2018-09-26) for the 24-hour duration at
the 2-, 10-, 25-, 100- and 500-year return periods and packs them as
hundredths of an inch into `data/water/designstorm.npz` (about 1.8 MB, the
header beside it in `designstorm.meta.json`). `designstorm.py` reads the
centroid's cell at render time, and the `design_storm` site line reads
"design storm: 24-hour rainfall of 2-year 5.1 in, 10-year 8.0 in, 25-year
9.9 in, 100-year 13.9 in, 500-year 18.6 in at the 30-arc-second grid cell
the centroid falls in in Travis County (NOAA Atlas 14 Volume 11, 2018) —
precipitation-frequency estimates for a cell about 800 m across, with
NOAA's 90% confidence limits published separately; not a drainage design
and not a flood finding: the county's or city's drainage criteria name the
storm a plan must carry". The estimates are the partial-duration-series
values NOAA gridded; the confidence-limit grids, the other durations (5
minutes to 60 days) and the annual-maximum series are not carried. Cells
NOAA left missing (the Gulf and beyond the state's buffer) give no line.
No score reads it.

## Disposal wells (RRC public viewer) — nearest mapped permitted point

`build_disposal.py` pages the Railroad Commission's "Injection/Disposal"
(47,075 points) and "Commercial Disposal" (1,920) layers into
`data/water/disposal_wells.json`; each point carries the API number and
mapped location only. `disposal.py` finds the nearest point within 5 mi
at render time, with counts within 1 and 2 mi and the nearest commercial
disposal point, and the `disposal_wells` site line reads "disposal wells:
nearest RRC-mapped injection/disposal well point 1.2 mi of the centroid in
Reeves County (API 42-389-33012; 3 within 1 mi, 11 within 2 mi); nearest
commercial disposal facility point 4.0 mi (RRC public viewer, read
2026-09-16) — the Commission's map carries the API number and location
only, not status, interval or volumes; the UIC permit record says those,
and nearness is not a finding about the parcel's groundwater". No point
within 5 mi is said as none within the searched radius. No score reads it.

## Lake evaporation (TWDB) — the quad's balance for open water

`build_evaporation.py` reads TWDB's Water Data for Texas routes for the
91 one-degree quadrangles: the quad polygons and each quad's yearly
gross lake-surface evaporation, precipitation and net evaporation (1954
to the latest complete year; data through December 2025 on the
2026-04-23 update), into `data/water/evaporation.json` (33 KB).
`evaporation.py` finds the centroid's quad at render time, and the
`evaporation` site line reads "lake evaporation: TWDB quad 811 (Travis
County) averages 50 in/yr gross lake-surface evaporation against 42 in/yr
precipitation, net 8 in/yr (1954–2025, 72 complete years; 2025: gross 52,
precipitation 33, net 19; …) — a one-degree quad average for open water
surfaces: what a lake there tends to lose to the air beyond what rain
returns, not a measurement at this parcel or of any pond on it". No
score reads it.

## Water system (TWDB service boundaries + SDWIS) — who reports serving here

`build_pws_areas.py` pages TWDB's Water Service Boundary Viewer layer of
public water system service areas (4,621 provisional polygons submitted
by the systems, with the TCEQ PWS id, name, active flag, who drew the
boundary and when; geometry simplified at the service to about 50 m)
into `data/overlays/pws_areas.geojson`, and reads EPA SDWIS's
WATER_SYSTEM table for Texas through `build_pws`'s projected pull (type,
activity, source, population served, service connections, wholesaler
flag; the contact columns are never read) into `data/pws/systems.json`.
`pwsarea.py` finds the area(s) holding the centroid at render time and
the `water_system` site line reads "water system: the centroid lies
inside the mapped service area of TX0220001 CITY OF ALPINE, boundary
updated 2025-08-18 — SDWIS: community system, groundwater, 6,035 served,
2,911 connections (TWDB water service boundaries, provisional, read
2026-09-16; SDWIS read 2026-09-16) — where the utility reports serving on
the date it drew the boundary: not a will-serve commitment, not an
available-capacity figure and not a tap; the system's own capacity
statement is the record to request; the utilities line's water CCN (…)
is the right to serve, which this map does not settle". Outside every
area the line says so and says it is not evidence that none could serve.
Since 2026-11-05 it also says how many active community systems have no
boundary on the layer at all: "(4,590 provisional boundaries, read
2026-09-16; 172 of the 4,749 systems SDWIS lists as active community water
systems have none on it)". `pwsarea.community_coverage` counts it at render
time from the two stores, so it moves with either; a boundary is a system's
own submission, and an outside can be an unmapped system's area.
A boundary is the utility's own drawing on a date; the CCN is the legal
right; neither is capacity. No score reads it.

Checked against SDWIS's own rows on 2026-09-16, for the county roll-up in
`data/pws/pws.json` (`build_pws.py`): 16,594 Texas systems, 7,410 active;
the GEOGRAPHIC_AREA table carries exactly one county row for each of the
16,497 systems it names, no active system names more than one county and
none names a county twice, so the sum of the counties' `systems` (7,410)
equals the active systems and nothing is double-counted; every active
system has a county row, so none is left out of the roll-up. "A system
serving several counties is counted in each" in the file's note is the
rule the builder applies; SDWIS's Texas table gives it nothing to apply
it to today. The 31 systems TWDB lists without a drawn boundary are kept
by id in `pws_areas.meta.json` (`without_geometry`, with the reason: no
rings at the service, at full precision too); no boundary is drawn for
them and `pwsarea.py` says nothing about them.

Since 2026-09-29 the same line also prints, for each system, the water CCNs
whose certificated area overlaps the system's reported area as "candidate
water CCNs by boundary overlap: 10640 SAN ANTONIO WATER SYSTEM (the two areas
are coincident: 100% of the system's area inside the CCN area, 99% the other
way; names agree) — candidates, unverified …" from
`data/water/provider_links.json` (`build_provider_links.py`,
`providerlinks.py`); the utilities line prints the same relation from the
CCN's side, and the planning-area line from the plan entity's. For a city
or an investor-owned utility the link between a certificate and a system is
not held anywhere public — the PUC publishes CCNs with no PWS id and TCEQ
dropped its CCN and rate information in 2014 — so an overlap of two
agencies' drawings is printed as the candidate it is, with the shares and
the name witness, and never used to attach a system's record to a parcel.
For a district it is held: see the next section and
[ccn-provider.md](ccn-provider.md).

### TCEQ's district registry — which systems and certificates a district holds (added 2026-09-30)

A district's record in TCEQ's Water Districts Database lists the public
water systems it operates (name, PWS ID, status, CCN, utility name) and the
utility certificates it holds, with its type, functions, counties (the
primary one flagged) and activity status. `build_district_registry.py`
takes the district list WDD gives for each pilot county — which includes a
district headquartered next door, such as Green Valley SUD (Guadalupe), and
the authorities, such as GBRA and the Edwards Aquifer Authority — and reads
every active or inactive district's record: 126, and in each county exactly
the number TCEQ's own District Count Report gives (Bexar 17, Comal 39,
Gillespie 4, Hays 61, Kendall 12, Kerr 3). Each pair is judged on
identifiers: a PWS ID against SDWIS's Texas inventory, a CCN against the
PUC's water and sewer layers — which also say whether it is a water or a
sewer certificate, so a water system is never linked to a sewer CCN as its
water certificate. Accepted: 28 district–system, 15 CCN–system, 10
district–water-CCN and 7 district–sewer-CCN pairs, now VERIFIED rows in
`provider_links.json`; where a boundary overlap exists for the same pair it
is added to that row as evidence instead of a second, candidate row (10
such). None of the 15 CCN–system pairs contradicts a coincident candidate.
Unresolved, with reasons: 6 district–system and 2 CCN–system rows whose
system SDWIS no longer lists, 13 CCN–system rows and 21 district
certificates that neither PUC layer holds.

TCEQ's district boundary layer is kept as a cross-check. It lacks 25 of the
registry's districts (the groundwater districts, GBRA and the EAA among
them), and 7 of its pilot-county numbers are unknown to the registry lists;
one is a transposition (Comal County WCID 6 is 2393850 in the registry and
2339850 in the layer). The records name no wastewater permit, so permits
stay unlinked.

On the utilities line, by water and by sewer CCN, and on the water-system
line, by PWS ID: "TCEQ's Water Districts Database (read 2026-09-30): water
CCN 10646 is held by GREEN VALLEY SPECIAL UTILITY DISTRICT (district 3419500;
special utility district; active in the registry; counties Bexar, Comal,
Guadalupe; functions include supplying treated or retail water); the same
record lists sewer CCN 20973, system TX0940020 — a registry record of who
holds what, not a statement that this tract is served or could be."

## Documented charges (the providers' own tariffs, fees and schedules) — what serving here is published to cost

`data/water/provider_costs.yaml` is a curated table: for SAWS, New
Braunfels Utilities, Kerrville, Kyle, San Marcos, Fredericksburg, SJWTX
(the PUC-regulated Canyon Lake systems), Green Valley SUD and the pilot
counties' groundwater districts, every charge the provider publishes, each
with its customer class, meter size, side of the city limits, tier,
effective date, the unit exactly as printed and the sentence or table row
it was read from. `build_provider_costs.py` fetches (or reads the cached
copy of) every source, converts HTML and PDF to text the same way,
normalises whitespace, table pipes, dotted leaders and hyphenated breaks
and nothing else, and marks a figure VERIFIED only if its quote is in that
text and its amount in the quote; a source whose sha256 has changed is
flagged for re-reading. On 2026-09-30, 316 figures verified this way and
23 more were read from rendered scan pages (below); none prints from an OCR
layer. `providercosts.py` prints them — on the water-system line by
PWS id ("documented charges — San Antonio Water System's own rate
schedules, fee pages and regulations, read 2026-09-30, every figure
checked against the page it was read from: general class (commercial,
industrial, apartment) water service availability $65.62/month on a 2″
meter inside city limits ($81.23 outside; 5/8″ $12.70/$16.00); general
water volume $1.958 per 1,000 gal at base use rising to $3.427 above 175%
of base …; impact fees on plats recorded on or after 2024-07-01, per EDU:
water supply $2,592 + flow $1,368 + system development $1,510/$1,744/$2,027
by elevation (a 5/8″ meter is 1 EDU, $5,470.00–$5,987.00 in total; a 2″
meter is 14 EDU, $76,580.00–$83,818.00) … — the provider's published
charges for a customer it agrees to serve: not a will-serve, not capacity,
and not the cost of extending a main to this tract"), on the utilities line
by CCN number, and on the groundwater line by district ("the District's own
published FY 2025–26 fee schedule …: production fee, non-agricultural use
$10 per acre-foot per year … — the price of permitted water and of applying
for a permit, not a permit"). Kinds of money are never added: an
availability charge, a volume charge and an impact fee are printed apart.
SAWS's clause is assembled by hand from its figure keys; every other
utility prints the generic form — the monthly charge by meter and side,
volume as a span by class and tier, sewer, one-time fees, with each
schedule's own effective date said once and an undated page called
undated ("documented charges — New Braunfels Utilities's own rate
schedules …: monthly water charge 5/8-Inch residential $19.39; 5/8-Inch
small commercial $26.57; 2-Inch residential $48.31 … (effective 2026-08-01
(fiscal year 2027)); … one-time: maximum impact fees, simple 5/8" x 3/4"
meter, water $19,448.00 plus sewer $6,244.00, total $25,692.00 one-time …
(effective 2023-02-01, for plats recorded prior to 1987-06-20 or after
2023-01-31 …)"). San Marcos's inside-city and outside-city tables were
attributed by page and, on the sewer page, by the position of the table
under its heading, because the PDF's text stream prints both headings
after both tables. Green Valley SUD's fee notice is in the store but reaches
no line: the notice states no PWS id or CCN, and the repository does not
join by name. That was the position until 2026-09-30; the registry join below now
connects it. What is not here is said in the store's meta with a reason
each: Boerne (no rates page found), Crystal Clear SUD (challenge page),
GBRA (no fee figures in its developer guide), Goforth, East Central and
County Line SUDs (unreachable), SJWTX's seven other area schedules and its
sewer tariff, and the schedules of five districts whose sites refused this
crawler or publish none.

### Scans, split tariffs and fee bases (added 2026-09-30)

**Scans.** A text layer does not make a document born-digital. The PUC's
Interchange passes every filing through a recognition engine, so SJWTX's
stamped tariff has text, and the text is OCR: Kendall West's 3-inch minimum
is $1,080.00 on the page and "$19080.00" in the layer. The builder now marks
a PDF page OCR when a full-page image carries invisible text, and a figure
found only on OCR pages is `OCR_ONLY_UNCONFIRMED` and never prints. The 23
SJWTX figures were read from the pages rendered at 100 dpi; each carries a
`visual_check` (PDF page, tariff page, how it was read, when) and is
`VERIFIED_VISUAL` only while the cached file's sha256 is the one recorded at
the reading. Whether the OCR agrees is recorded; in 13 of 23 it does not.

**Which schedule.** SJWTX, Inc. dba The Texas Water Company (formerly
Canyon Lake Water Service Company; water CCN 10692, sewer CCN 20877) has one
PUC tariff with nine rate schedules: a general schedule and separate pages
for Saddle Ridge, Deer Creek, Clear Water Estates, Kendall West, Bridlegate,
Latigo Ranch, Summit Ridge and Texas Country Water (Tariff Control No.
58457, approved 2026-02-06; the Deer Creek pages were replaced by Tariff
Control No. 59040, approved 2026-04-23). The CCN cannot say which schedule a
tract is on, so the utilities line prints no SJWTX figure by the CCN and
says why. The water-system line prints the general schedule for the seven
systems the tariff's own list leaves on it (TX0460019, TX0460172, TX0160019,
TX0460246, TX0460235, TX0460250, TX0460202), naming the Saddle Ridge and
Clear Water Estates exceptions inside two of them, and the Kendall West
schedule for TX1300033. The base rates are the "1/1/2019 (until changed)"
column of a phase-in table whose earlier columns are superseded; the $1.26
water pass-through is effective 2025-10-01 for the systems the Docket No.
58457 order names, which do not include Elm Ridge (TX0460202), so Elm
Ridge's line has no pass-through. Dockets 60060 (a pass-through filed
2026-07-30) and 58739 (a system improvement charge amendment at SOAH) are
pending and named without their proposed figures. The tariff's extension
policy is quoted: developers may be required to fund all facilities needed
to meet PUC rules — a per-project cost, not a published figure.

**Codified is not current by assumption.** Fredericksburg's rates were
read from its Code of Ordinances (Appendix A, Art. 16.000) through
Municode's API, which says the code is codified through Ord. No. 2026-36
(2026-09-15) with no uncodified ordinances pending; the water, sewer and
connection sections cite Ord. No. 2025-29 (adopted 2025-09-16) and Sec.
16.100(f) puts it in effect on 2025-10-01, which the City's rate pages
repeat. The earlier lead named "chapter 32"; chapter 32 of this code is
Solid Waste. The impact-fee section states both a maximum allowed
assessment ($7,187 per service unit) and the amount collected ($7,000,
since 2021-07-01); the line prints both and labels the maximum as a
maximum. The outside-city rule (double the inside rates, including
minimums) is printed as the rule, not as computed figures. The Code and the
City's page disagree on the outside-city commercial sewer-only rate ($78.41
against $78.71), so that rate is withheld and the conflict kept in the
store.

**Identity through a registry.** Green Valley SUD's fee notice names no
system. TCEQ's Water District Database record for the district (3419500)
lists public water system 0940020 under CCN 10646 and the district's CCNs as
10646 and 20973 (its sewer certificate in the PUC layer). The builder
re-finds those rows at every rebuild and withdraws the identifiers if they
are gone. The water acquisition fee joins on the water identity; the two
CIACs are for named wastewater plants and join only on sewer CCN 20973,
each with the plant it applies to, because which plant would serve a tract
is not in this record. The notice states no basis for any of the three
fees, and the earlier "per connection" unit, which it does not state, was
removed.

### A schedule a district replaced: Barton Springs/EACD, fiscal year 2027 (added 2026-11-11)

The re-read of the District's board order (below, "District board orders") led
to its governing documents page, which links a fee schedule for fiscal year
2027, "Effective Date: September 1, 2026". All three stores that carry the
District's fees still held the FY25 schedule, read on 2026-09-30, and the
clause a reader was given printed it as the District's published schedule.

**What changed.** A Trinity Production Permit's production fee is $0.51 per
1,000 gallons, where FY25 charged $0.37, and a new Class A, B or C Conditional
Permit's is $0.51, where it was $0.48. The Historical Edwards fee ($0.17), the
agricultural fee ($1 per acre-foot) and the transport fee ($0.31) are as
before. The production permit application scale is rewritten, with Edwards and
Trinity volumes apart. There is a Transport Permit application fee of $800. And
an exempt well's application costs $450: the schedule lists "Oil and Gas
Drilling and Exploration Wells" among the exempt wells.

**Why the stores had not seen it.** `fetch_district_fee_docs.py` admits a
document when its label or file name names a fee, and its words were separated
by whitespace. The FY25 schedule's file name was matched on the "ADOPTED" that
followed "fee-schedule". The FY 27 schedule is
"BSEACD-FY27-fee-schedule_FINAL.pdf" behind a link that reads "View Document":
hyphens where the pattern wanted spaces, so it matched nothing. A file name's
hyphens, underscores, plus signs and %20 are now read as the spaces they stand
for; the words still have to be the pattern's. A crawl from the home page the
same day followed six other pages and never reached the governing documents
page, which is the page budget's limit and not the site's, so that page alone
was read, and the record says so.

**What each store holds now.** `provider_costs.yaml` has nine hand-read figures
from the FY 27 schedule in place of FY25's seven, each with the sentence it was
read from, and `build_provider_costs.py`'s own check, run for this provider
alone, found every quote in the document and every amount in its quote.
`district_fee_docs.json` lists the FY 27 schedule as linked and keeps the FY25
schedule, marked as no longer linked: the file is still served at its own
address, the same bytes. `district_fee_schedules.json` holds both as
`read_district_fee_docs.py` reads them. The FY25 schedule read again from the
same bytes gave the entry the store already held, to the character.

**Newest first is now a rule.** A district's documents were kept in the order
its site listed them, which put the newest first only where the district listed
it so, and the clause reads the first. They are sorted by finding, then by the
date each states as effective, adopted or approved, newest first. No other
district's order moved.

**As printed.** The schedule itself prints the Trinity fee as "$0. 51", with a
space, and the stores keep it so; the schedule reading mends it to $0.51 only
because "per 1,000 gallons" follows. Its application scale prints $600, $900
and $1200, then $3,000 for requests of 400,000,001 to 500,000,000 gallons a
year and $5,000 above that, and no row for 40,000,001 to 400,000,000. That gap
is recorded in the figure's note and is not filled in.

**Not done.** `district_fees.json`, the rulebook reading, still cites the
District's rules of August 2025. Both stores rebuilt for one district say which
and when; the other districts' entries stand as read on the day each store was
built. The other districts' sites were looked at again under the fixed pattern
later that day (next subsection).

### The locator's second look, with each site's robots.txt asked first (added 2026-11-11)

The fee update above mended the locator's name pattern and read one district's
page again. Every other district's site was still as September's look had left
it. On 2026-11-11 `fetch_district_fee_docs.py` looked again at all 67 districts
whose rules do not settle a production rate, and what it found was read the
same day.

**A site is asked for its robots.txt before anything else.** None of this
program's district-site crawlers had asked. The locator now asks each site
once, before any page: a page or a document the rule disallows is not
requested, a Crawl-delay is kept between requests in place of the shorter pause
(up to 60 seconds; a site asking for longer is left for a person), and the rule
is asked for the crawler's own name and for `python-requests`, the library it
is made of, because Python's parser matches a group against a client's name up
to its first "/". A site with no robots.txt has no rule. A robots.txt the site
refuses (401, 403, 407) is the site declining, and nothing of it is read; one
that cannot be reached, or that a server error answers, is the look failing,
and is filed apart. The 64 districts reached have 108 origins between them, a
district's pages often sitting on more than one: 98 answered with a robots.txt,
9 publish none and 1 refused, and two Crawl-delays, of 5 and 10 seconds, were
kept. The looks of September asked no site, and a record with no `robots` entry
is from before.

**Two sites turned the crawler away.** Brazoria County GCD's robots.txt names
the search engines and accessibility crawlers it admits and ends "# Block
everything else", "User-agent: *", "Disallow: /". Its three documents were read
in September, before any site was asked. They are kept as seen and read then:
the locator's record holds September's sighting under `previously`, the
schedules store marks the district's readings with the look that was turned
away and fetches none of them again, and the requests store says the district
published a fee document at the earlier look. South Plains UWCD answered the
request for its robots.txt with HTTP 403, so nothing of its site was read. In
September its site was read and showed no fee document; the request prepared
from that look is withdrawn until a person has looked at the site.

**What turned up.** Saratoga UWCD's schedule, "suwcd_fee_schedule_08282026.pdf"
behind a link reading "SUWCD FEES", is the fixed pattern's find: flat fees
only, and Lampasas County now sits under a district that publishes its
schedule. Blanco-Pedernales GCD links its "Fee Schedule for FY2026-2027",
"Adopted on October 15, 2026, with effective date of November 1, 2026": "Export
Fees", "Assessed monthly on actual exported volume", "$0.206/1,000 gallons".
That is the district's first figure priced by volume here, and it is a charge
on exported water: the schedule states no production fee, and a reader is told
it as a charge on water taken out of the district. The FY26 schedule is no
longer linked, is still served, and is kept behind the new one. Northern
Trinity GCD's "District-Fee-Schedule-2026.pdf", effective January 1, 2026,
states no figure priced by volume, and its rate letter stays the document a
reader is given. Post Oak Savannah GCD's "Draft 2027 POSGCD Fee Schedule" is
filed as proposed and gives a reader nothing.

**A notice is not a schedule.** Two finds named a fee and were notices of
hearings. Brazos Valley GCD's announces a public hearing on Thursday, November
12, 2026, "on the adoption of export fees for FY 2027, pursuant to §
36.122(e-3), Texas Water Code". Kimble County GCD's announces one "for proposed
amendments of the Districts Rules on November 30, 2026, at 6:00 p.m.": "The
amendments include changes to RULE 6.103 WATER EXPORT FEE." Neither states a
figure. Filed among the fee documents, each made its district read as
publishing a schedule, which is the finding that withdraws a records request. A
document whose own label or file name calls it a notice of a hearing or a
rulemaking is now set apart, the district stays among those showing no fee
document, and its prepared request names the notice and says to look again
before asking. Both were read by eye; nothing of either is in a store but its
address and its label.

**What a later look keeps.** A document an earlier look found and this one does
not is kept behind the ones linked now, with the day it was last seen linked
and what its own address answers; a district stays one that publishes while a
document it published is still served. The pages a document was found on before
are read straight after the home page, three at most and outside the budget of
six, so a find does not depend on the crawl reaching its page again. A site the
look cannot reach keeps the earlier sighting, dated, with the day it was tried:
Bee GCD, Goliad County GCD and Southwestern Travis County GCD were not reached
at two attempts each, and McMullen GCD was at the second. A site that turns the
crawler away is news, and its record changes.

**The stores now.** The locator: 40 districts' sites show no fee document, 25
publish one, 2 turned the crawler away; 43 documents and 2 notices. The
schedules read: 46 documents across 26 districts, 12 of them stating a rate
priced by volume. `read_district_fee_docs.py --only` and `--limit` now read the
districts they name and keep the rest, where they had written a store of those
districts alone. The requests: 40 prepared and not sent, 27 districts needing
none. The requests file had also kept September's county lists, from before a
district's counties were counted by one rule on 2026-11-10: it names 104
counties now, where it said 175. The county coverage: a district publishing a
schedule in 41 counties, stating a rate in 20, read by OCR in 8.

**Not done.** The two notices are worth a second look after 2026-11-12 and
2026-11-30. The three sites not reached and the two that turned the crawler
away have not been looked at by a person. The other district-site crawlers, for
rules, management plans and permit registers, still ask no site for its
robots.txt. Where a schedule states both the day it was adopted and the day it
takes effect, the clause a reader was given printed the first of the two, the
adoption day at five districts: mended the same day (next subsection).

### The day a schedule takes effect (added 2026-11-11)

The clause a reader is given dates a district's schedule from the dates the
document prints beside a word. It printed the first of "effective", "adopted"
or "approved" to appear, and at five districts that was an adoption day.
Northern Trinity GCD's rate letter names the rule its fee is charged under,
"originally adopted on December 17, 2018, and most recently amended on
September 21, 2023", ahead of a rate "effective January 1, 2026": a reader was
told the schedule was adopted in 2018.

**The rule now.** A schedule that prints an effective day is dated by it. One
that prints several is dated by the latest, and the clause says it is the
latest of that many. Its adoption or approval day is printed only where it
prints no effective day, and a schedule that prints neither is said to print
none, as before.

**Read in the documents.** The five, and one more that prints two effective
days, were fetched again on 2026-11-11, each allowed by its site's robots.txt
and each the bytes the store had read. Northern Trinity GCD's is now "effective
January 1, 2026"; Southwestern Travis County GCD's, "Adopted: September 10,
2025" with "The Effective Date for these fees is October 1, 2025", is effective
October 1, 2025; Blanco-Pedernales GCD's is effective November 1, 2026. Comal
Trinity GCD's document holds two orders, each "Revised October 19, 2020 by
Board Order; effective October 19, 2020", and is dated by that day, the latest
of the three it prints. Trinity Glen Rose GCD's schedule is "EFFECTIVE DECEMBER
14, 2023" and marks one rate "*Effective January 1, 2024*": it is dated by the
later. Bluebonnet GCD's "Fee Schedule (effective October 1, 2025)" also prints
the day its excess pumpage fee began, December 1, 2010, and is dated as it was,
now saying it is the latest of two.

**Not done.** The latest day a document prints is the day the last change in it
began, and the clause does not say which figure each day belongs to. Trinity
Glen Rose GCD's schedule prints two rates for non-agricultural use, $0.00009207
a gallon "*through December 31, 2023*" and $0.00012276 a gallon "*Effective
January 1, 2024*", and the clause still lists both.

## TCEQ water-system plan reviews — designs put to TCEQ, by PWS id

`build_plan_reviews.py` reads TCEQ's Water District Database, where every
public-water-system plan put to TCEQ's Plan and Technical Review section is
a "WATER SYSTEM PLAN REVIEW" document. The database lists documents by site
name, not by PWS ID, so each system is reached by jumping the alphabetical
list to its name (from the TWDB service-area layer) and keeping only the rows
filed under the system's own PWS ID; a plan filed under another site name
for the same system is missed, and the store records the name used. Scope:
the 16 systems of the providers with curated charges plus the City of Boerne
— not statewide. Each document keeps its log number, TCEQ's description,
the log numbers it refers back to, the review-type and status codes as TCEQ
prints them, and the received, letterhead and final-action dates. On
2026-09-30: 913 documents, 851 once a submission, its
resubmissions and its completion report are joined by their reference log
numbers; the PTR Plan Review Report (run 2026-09-29) lists 379 plans
waiting statewide, 8 of them for these systems. Every cached page
re-parses to the same store.

What the documents establish, and what they do not. A plan review is TCEQ
checking a design against 30 TAC 290.38–290.47 before construction. It
establishes that a plan for this system was submitted, what TCEQ called it,
and when TCEQ acted. It does not establish that anything was built or is in
service, the system's capacity, its available connections, or that any
tract can be served. 22 descriptions state a size ("KNIGHTS CROSS
1.0MG STANDPIPE", "22.5 MGD PUMP STATION/GST/DISINFECTION", "CROSS MOUNTAIN
1.0 MILLION GALLON GST"); the size is kept verbatim as the size of a
submitted design, never added across documents, never set against demand.
TCEQ does not publish the legend of its status codes (A, CA, AK, D, W and
spelled-out values appear) or its review-type codes (1B, 3B, 7F, 31…), so
they are printed raw; 322 documents carry no status code at all.

On the water-system line, by PWS id: the count and years, the two latest
documents, up to three storage, supply or plant items from the last ten
years (one per chain, chosen by the words in TCEQ's own description), and
the plans waiting for review — then what a plan review is not, and that the
capacity statement (production, storage and pumping against connections)
is the utility's to give. Example, Green Valley SUD (TX0940020): "PLANT NO.9
GST IMPROVEMENTS" received 2026-04-29, final action 2026-05-26, status code
CA.

## Planning area (TWDB 2027 plan water user group boundaries + the plan workbook's entity level) — whose planning demand the centroid is counted under

`build_swp_workbook.py --cycle 2027` now keeps the 2027 State Water Plan
data summary workbook per WATER USER GROUP as well as per county: 2,993
groups by the planning database's own `Whole WUG EntityRWPId`, each with
its county-and-basin split rows (population, demand, existing supply,
need, surplus and unmet need by decade), its existing supplies by source
and seller, its strategies with supply and unit cost, and the projects
that serve it; 3,177 projects stored once each with sponsors, capital
cost, online decade, components and the groups and counties served. The
builder sums the splits back to the county roll-up for every county and
decade and refuses to write if they differ (`meta.reconciliation`).
`build_wug_areas.py` pages TWDB's `WUG_2027` boundary layer (1,959
municipal polygons) and joins every polygon to its workbook entity **by
name and all twelve decade figures** — the layer's `EntityID` is an
alphabetical sequence that matched the planning id on 4 of 1,053
overlapping numbers, and it is not a PWS id or a CCN either — then
writes the 1,705 utility and collective-reporting polygons to
`data/overlays/wug_2027.geojson` (5 m topology-preserving simplification,
the full-precision pages kept uncommitted). The 254 county-other polygons
are derived at lookup: the meta records a 10,160-point statewide sample
in which no point fell in a utility and a county-other polygon at once,
98.5% fell in exactly one polygon, 137 fell in none (coastal counties'
bays), 11 in two utility polygons and 5 across a county line.

`waterplan.planning_area_at` finds the boundary holding the centroid at
render time, the metres from the centroid to that boundary, and — from
`parcel.gross_acres` — every boundary within the parcel's own extent
about the centroid; the `water_planning_area` site line reads "planning
area: the centroid lies inside the 2027 State Water Plan boundary of New
Braunfels (Utility, planning region L; plan database entity 1987), 515 m
inside its boundary: projected population 140,358 in 2030 and 594,914 in
2080; demand 28,111 acre-ft/yr in 2030 and 118,858 in 2080; existing
supply 30,496 in 2030 (Canyon Lake/Reservoir bought from
Guadalupe-Blanco River Authority 8,400; …); identified need 0 in 2030 and
88,362 in 2080; recommended strategies would supply 24,543 in 2030 and
94,513 in 2080, led by …; 10 recommended projects serve the group,
capital cost $602,429,000 in the plan's estimate, largest … (TWDB
WUG_2027 boundaries, read 2026-09-29, 1959 of 1959 joined to the plan
workbook by name and twelve decade figures, simplified to about 5 m;
workbook v1, …) — a planning boundary is where the plan counts demand:
not the utility's CCN, not its reported service area, not a supply
entitlement and not connection capacity; the utilities and water-system
lines say who serves here, and the plan's figures are its estimates in
acre-feet a year, not commitments". Outside every utility boundary the
line says the demand is counted under the county's County-Other group
"named from the county, not from a drawn polygon" and gives that group's
figures; a centroid within the layer's tolerance of its boundary is
called "a boundary case at this layer's precision"; a boundary the
parcel's extent reaches is named with its distance as "a circle standing
in for the outline, not an intersection with it — the parcel may
straddle a planning boundary"; a record with no centroid is "not
evaluated for a water user group" with the county named; a centroid with
no county on the record says why county-other cannot be named. On the
four pilot-county lead layers held in `platform/app/` (Comal, Hays,
Kendall, Gillespie: 1,698 leads) the line placed 1,199 inside a utility
boundary, 499 under county-other and named a second boundary within the
parcel's extent for 115, at 4 ms a lead; downtown San Antonio reads San
Antonio Water System, western Kerr County reads County-Other, Kerr. No
score reads it.

## Water loss audits (TWDB) — the utility's own water balance

`build_water_loss.py` reads TWDB's historical water-loss audit workbook
(one sheet per audit year, 2015–2024; the utilities that must file
annually hold TWDB financial assistance or serve more than 3,300
connections, the rest file every five years) into
`data/water/water_loss.json`: 2,706 systems, 9,744 audits keyed by PWS id,
volumes converted from the unit each audit filed in to million gallons,
and the total system input divided by the report period into an average
daily volume. The `water_system` line appends the latest audit after the
SDWIS facts and any restriction: "; TWDB water loss audit for 2024: total
system input 316.2 MGD on average (115,718 million gallons over 366 days,
86.54% surface water); 1,052,949 retail connections, 2,230,617 people
served, 7,221 miles of main; 61,333 million gallons sold wholesale; water
losses 19.7% of input, real losses 59.17 gallons per connection per day,
142 gallons per capita per day input; TWDB data-validity score 77 of 100
(10 audits filed 2015–2024; TWDB water loss audit data, read 2026-09-16) —
the utility's own water balance for that year, not a capacity, not spare
capacity and not a will-serve". Total system input includes purchased
water and excludes wholesale sales; a loss figure is a balance term, not
a leak map; the validity score is TWDB's grading of the audit's data, not
of the system. Nothing scores it.

## Water-use restrictions (TCEQ list) — systems reporting limits

`build_pws_restrictions.py` reads TCEQ's "List of Texas PWSs Limiting Water
Use to Avoid Shortages" (165 systems on 2026-09-16; self-reported since
2025-01-01; PWS id, name, county, date notified, TCEQ stage code M1/M2/M3/V,
supply-outlook priority, population) into `data/water/pws_restrictions.json`.
`pwsrestrict.py` joins it by SDWIS id and the `water_system` line adds, for
a system on the list, "; reported water-use restrictions: TCEQ stage M3,
Greater than 180-day supply, notified 2024-12-30 (TCEQ's list of systems
limiting water use, self-reported since 2025-01-01, read 2026-09-16) — the
system's own report, not a capacity finding", and for one that is not,
that the list is one systems report themselves onto, so absence is not a
finding that no restriction is in force. TCEQ's stage dictionary page
(`/drinkingwater/trot/droughtdic.html`) explains the codes; they stay as
codes here. No score reads it.

## Public water system sources (TCEQ SWAP layer) — where systems draw water

`build_pws_sources.py` reads TCEQ's public GIS layer of public water
system sources (developed for the Source Water Assessment and Protection
program): 18,595 wells with the system id and name, the aquifer code TCEQ
assigns, the depth and who reported it, the drill date and the operating
status, and 527 surface intakes with their water body, for 6,207 systems
(read 2026-09-18) into `data/water/pws_sources.json`. `pwssources.py`
finds the nearest source at render time and the `pws_sources` site line
reads "public water sources: nearest TCEQ-mapped source 616 m of the
centroid is a well of 1010013 CITY OF HOUSTON (aquifer 121EVGL (Gulf
Coast), 2,025 ft deep, status P); 11 sources of 1 system within 1 mi;
70 of 5 within 5 mi (TCEQ SWAP source layer, read 2026-09-18) — where a
system draws water as TCEQ recorded it; not a yield, not spare capacity
to serve anyone, and not a statement about water under this parcel".
Codes are TCEQ's own (aquifer and status) and stay as codes where the
agency publishes no legend. The year a well was drilled is told where
TCEQ or TWDB dates it (`platform/docs/pws-source-wells.md`, "The day a
well was drilled"). No score reads it.

## Source-water capture zones (TCEQ SWAP) — whose well's zone a parcel sits in

`build_capture_zones.py` reads the Source Water Assessment viewer's capture
zones — for each public water system well the area from which groundwater
reaches the well within 2 years (10,915 polygons) and 5 years (10,914), and
a half-mile fixed-radius circle where no travel-time zone is delineated
(1,621); the 10-year layer is published with no features — into
`data/overlays/capture_zones.geojson` (23,450 polygons of 5,728 systems,
simplified to about 50 m, read 2026-09-16), each with TCEQ's PWS id and
the well's source id. `capturezones.py` looks the centroid up at render
time, names the system from SDWIS, and the `source_water_protection` site
line reads "source-water protection: the centroid in Bastrop County lies in
the 2-year time of travel and 5-year time of travel zones of well
G0110004B of TX0110004 (AQUA WATER SUPPLY CORP) (TCEQ Source Water
Assessment capture zones, read 2026-09-16; boundaries simplified to about
50 m) — TCEQ's delineation for planning protection of that system's
source: not a restriction on this parcel, not a finding about water under
it, not service, and nothing about a private well". Outside every zone
the line says so and that the layer maps zones around public water system
wells only. No score reads it.

### Surface-water watersheds on the same line

`build_swap_watersheds.py` reads the same TCEQ service's Truncated
Watersheds (374: the drainage area upstream of a public water system's
surface-water source, cut to the reach TCEQ assesses) and Areas of Primary
Influence (370: the part of each TCEQ treats as most sensitive) into
`data/overlays/swap_watersheds.geojson`, simplified to about 100 m, and
keeps in the metadata the reservoir names TCEQ's PWS Reservoir layer files
under each watershed id (216 of the 374 watersheds have one; the service's
id 0 gathers reservoirs assigned to no watershed and is left out). The
`source_water_protection` line appends "; the centroid lies in TCEQ's
source-water assessment watershed 120 draining to Lake Austin, inside its
area of primary influence (TCEQ SWAP truncated watersheds, read
2026-09-16) — the drainage area TCEQ delineated upstream of a public
system's surface-water source for protection planning, not a restriction
on this parcel, a finding about its runoff, or a statement about that
reservoir's supply", or that the centroid is outside every delineated
watershed. Drainage-area and storage figures the service publishes without
units are not read. Nothing scores it.

## Sole source aquifers (EPA) — the federal review area over the Edwards (added 2026-11-06)

`build_sole_source_aquifers.py` reads EPA's national Sole Source Aquifer layer, as EPA's NEPAssist map service serves
it, within Texas's bounding box into `data/overlays/sole_source_aquifers.geojson`. Texas has two designations, both of
the Edwards, in 5 polygons. Edwards Aquifer I (San Antonio Area), 40 FR 58344 (1975), is mapped as its recharge
zone and its streamflow source area, in Bandera, Bexar, Blanco, Comal, Edwards, Gillespie, Hays, Kendall, Kerr, Kinney, Medina, Real and Uvalde counties. Edwards Aquifer II (Austin Area), 53 FR 20897 (1988), is
mapped as its streamflow source, recharge and artesian zones, in Blanco, Hays and Travis counties. Four polygons of three
neighbouring designations reach the box and are left out: Arbuckle-Simpson (Oklahoma), Chicot (Louisiana, whose edge on
the Sabine overlaps Texas counties by a digitizing sliver) and Española (New Mexico). Geometry is kept to 0.5 m. Only the
identifier, the name and the citation are read, not the layer's coordinator, phone and e-mail fields.

What a designation does, in the sources' words. Section 1424(e) of the Safe Drinking Water Act: after the notice, "no
commitment for federal financial assistance (through a grant, contract, loan guarantee, or otherwise) may be entered into
for any project which the Administrator determines may contaminate such aquifer through a recharge zone so as to create
a significant hazard to public health". EPA's project review page: projects "are not subject to EPA review if they
either: Lie outside the SSA project review area; Do not receive federal financial assistance"; "If negotiations are not
successful, federal funding can be denied"; a project funded "Entirely by state, local or private entities" is excluded;
and among the projects EPA has reviewed are "Housing subdivisions and other building construction projects not served by
public water, sewer and storm water drainage systems", financed through HUD and USDA Rural Development. For the San
Antonio area, 40 CFR part 149 subpart B: the Regional Administrator reviews "all projects located in the recharge or
streamflow source zone of the aquifer for which a draft or final EIS is submitted which may have an impact on ground
water quality and which involve Federal financial assistance" (§ 149.105(a)), and "a loan to a developer by a lending
institution which in turn receives Federal assistance not specifically related to the project in question is not
Federal financial assistance" (§ 149.101(g)).

The `sole_source_aquifer` line reads the centroid at render time. At Kerrville it reads: "sole source aquifer: the centroid lies in the streamflow source area of EPA's Edwards Aquifer I (San Antonio Area) sole source aquifer, designated in 1975 (40 FR 58344): a project in the area that receives federal financial assistance (through a grant, contract, loan guarantee or otherwise) is subject to EPA review under Safe Drinking Water Act section 1424(e), and if EPA finds it may contaminate the aquifer and the project is not changed, the federal funding can be denied; a project funded entirely by state, local or private money is not reviewed, and under 40 CFR 149.101 a loan to a developer from a lender whose own federal assistance is not tied to the project is not federal financial assistance; EPA names among the projects it has reviewed housing subdivisions not served by public water, sewer and storm drainage, financed through HUD or USDA Rural Development (EPA's national sole source aquifer layer, read 2026-11-06; EPA gives its positional accuracy as unknown) — a federal review area, not TCEQ's Edwards rules (the groundwater line gives those), not a permit and nothing about the water under the parcel". When the area's
mapped edge lies within the parcel's reach (1 km, or half the diagonal of a square of the parcel's gross acreage, as on
the coastal barrier line) it says part of the parcel may lie outside the area; outside every area it names the nearest
within that reach; elsewhere it says nothing. No score reads it.

EPA's map is not TCEQ's (30 TAC ch. 213, on the groundwater line). Measured on 2026-11-06 against
`edwards_zones.geojson`: 77% of EPA's San Antonio recharge zone lies in TCEQ's recharge zone and
20% in its contributing zone; 80% of the San Antonio streamflow source area (about
13,000 km²) lies outside every TCEQ Edwards zone, Kerrville, Bandera and Boerne among it; and
35% of the Austin artesian zone lies outside every TCEQ zone. EPA's Austin-area polygons lie between
29.99° and 30.25° N and do not reach Barton Springs. EPA's 2009 metadata for the national layer gives its
horizontal positional accuracy as unknown and states no access or use constraints. The overlay is declared in
`freshness.yaml` (rechecked every 365 days) and among the gap inventory's water overlays.

## Municipal setting designations (TCEQ) — groundwater barred from drinking use (added 2026-11-07)

`build_msd.py` reads TCEQ's map of municipal setting designations (gisweb.tceq.texas.gov, Public/MSD_Polys) and TCEQ's
own list of MSD certificates (*Search for Municipal Setting Designation Certificates*) into `data/overlays/msd.geojson`.
In TCEQ's words, an MSD "certifies that designated groundwater at the property is not used as potable water, and is
prohibited from future use as potable water because that groundwater is contaminated in excess of the applicable
potable-water protective concentration level. The prohibition must be in the form of a city ordinance, or a restrictive
covenant that is enforceable by the city and filed in the property records" (Texas Health and Safety Code
§§361.801-808). For a buyer who means to drill a well, the parcel's groundwater may be barred from drinking use by
ordinance.

**The map is not a list of designations.** On 2026-11-07 it drew 550 approximate boundaries, keyed by the MSD
application number. TCEQ's certificate list gives 523 of them as certified, 14 as under review, 5 as denied and 1 as
withdrawn, and does not list 7, the newest (543 to 548 and 550); it lists 2 applications the map does not draw (440
and 441), and neither carries a 549.
Each boundary keeps the list's status and certification date; 3 certified MSDs carry no date there. TCEQ certified 16
to 21 a year from 2020 to 2024, 9 in 2025 and 3 in 2026 by the read, the newest on 2026-01-07. The certified boundaries
cover 21,632 acres in 36 counties: Dallas and Harris counties hold 341 of the 523, Dallas County 44% of the acreage,
and Brazos County's one covers 1,285 acres. The applicant's name and the site's name and address are never read, nor
are the list's hand-typed city, county and size columns, so the acreage is the map boundary's own, measured in
EPSG:3083.

The `municipal_setting` line reads the centroid at render time. Inside a boundary it names the MSD, its status and
date, the boundary's acreage and the centroid's depth inside it; an application under review is named as no
designation yet, a denied or withdrawn one as none. Outside every boundary it counts those within half a mile, the
distance within which TCEQ's MSD page asks an applicant about potable wells that might require assessment (or within
the parcel's reach, where that is larger), says how many of them are certified, and names the nearest. It says an MSD
removes the drinking-water use of the designated groundwater only, not any other exposure pathway, and that the
certificate and the ordinance, not TCEQ's approximate boundary, define it. At Dallas City Hall (32.7767, -96.7970) it
reads: "municipal setting designation: no MSD boundary holds the centroid; 5 lie, all certified, within half a mile of
it, the distance within which TCEQ's MSD page asks an applicant about potable wells that might require assessment: the
nearest, MSD 211, certified by TCEQ 2012-12-05, covering 1.6 acres, 203 m away (TCEQ's municipal setting designations
map and certificate list, read 2026-11-07) — …". In downtown Austin (30.2672, -97.7431) it says nothing: no boundary
lies within half a mile. No score reads it. The overlay is declared in `freshness.yaml` (rechecked every 90 days) and
among the gap inventory's water overlays.

## Aquifer exemptions (EPA) — groundwater exempted from drinking-water protection (added 2026-11-07)

`build_aquifer_exemptions.py` reads EPA's aquifer exemption data into `data/overlays/aquifer_exemptions.geojson`.
Both files come from the links on EPA's *Aquifer Exemption Data* page: the 2025 Aquifer Exemptions Geodatabase and
the Aquifer Exemption Public Spreadsheet. In the words of EPA's users guide (July 2025), "The Underground Injection
Control regulations allow EPA to exempt aquifers or portions of an aquifer that do not currently serve as a source of
drinking water and will not serve as a source of drinking water in the future, based on certain criteria. Aquifer
exemptions allow these underground sources of water to be used by energy, mining and other companies for oil or
mineral extraction or disposal purposes". An exempted aquifer is, by definition, not an underground source of drinking
water (40 CFR 144.3). For a buyer, it is a formation under the land that the Safe Drinking Water Act no longer
protects as drinking water, where injection or mining may be authorized.

**Most of Texas's exemptions came with the Class II program.** The Railroad Commission's page: "On the date of
primacy, EPA granted aquifer exemptions for all existing Class II injection wells and all existing hydrocarbon
producing zones". That date, 1982-04-23, is the approval date of 2,702 of Texas's 2,816 exemptions on 2026-11-07:

| Well class at approval | Exemptions | What EPA's records describe |
|---|---:|---|
| II | 2,313 | the hydrocarbon-producing zones of oil fields, each record named for the RRC field and its reservoir (2,312 "Class II activity", 1982), and one 2022 Carrizo recovery project |
| II disposal (IID) | 410 | quarter-mile circles around single disposal wells, "wastewater disposal into a non-producing formation" or into the producing interval |
| III (solution mining) | 56 | uranium mining in the Goliad, Oakville and Catahoula of South Texas, sulfur and sodium sulfate mining |
| II enhanced recovery (IIR) | 35 | quarter-mile circles around single recovery wells |
| I and V | 2 | an industrial waste disposal well in Navarro County's Woodbine, desalination concentrate in El Paso County |

The boundaries cover 8.3 million acres where they do not overlap, in 147 counties: Duval holds 255, Pecos 162, Webb
138, Live Oak 131. Most exempted zones lie deep, but 163 have their top 500 ft or less below ground. The formations
named include aquifers that are drinking water elsewhere in the state: the Oakville in 17 records, the Catahoula in 14,
the Goliad in 13, the Carrizo in 12, the Paluxy in 9. The 2022 exemption 6_2904 in Anderson County is of the Carrizo
from 560 ft, for enhanced oil recovery. 6_1356 in Val Verde County (2024) is of the Paluxy Sandstones from 225 ft.

**EPA's two files disagree, and the spreadsheet is the one its users guide counts.** On 2026-11-07:
- The geodatabase rated 2,811 Texas exemptions "Precise location", where the spreadsheet rated 2,664.
- The geodatabase gave a depth of 0 for 148 exemptions whose depth the spreadsheet leaves blank.
- For 6_1356 the geodatabase kept a 1982 field record where the spreadsheet gives the 2024 approval.

So the boundaries are the geodatabase's and the attributes the spreadsheet's, joined by EPA's id, and the meta counts
each disagreement. The geodatabase drew 6_2904 twice, a 4,759-acre and a 6,128-acre boundary. The spreadsheet gives it
6,131 acres, so the second is kept and the first is named in the meta. Nothing is dropped for privacy: EPA's
"Injection Well ID" is the wells or "the name of a common area, such as a mine or oil field".

The `aquifer_exemption` line reads the centroid at render time. Inside a boundary it names each exemption holding the
centroid, shallowest first and up to three:
- EPA's id and the name its record gives;
- the activity and well class;
- the formation, where EPA names it;
- the depth to its top, or its elevation;
- the approval date;
- EPA's data quality, where it rates the location less precise.

Outside every boundary it names the nearest within a quarter mile, the radius of the circle EPA draws around a single
disposal or recovery well, or within the parcel's reach where that is larger. It says an exemption covers the named
formation inside the boundary, not the aquifers above or below it, and that the approval, not EPA's drawing, defines
it. At Kingsville Dome in Kleberg County it reads: "aquifer exemption: the centroid lies inside the boundaries EPA draws
for 2 aquifer exemptions: AE 6_73 ("Kingsville Dome Ext"), uranium mining (Class III solution
mining), exempting the Goliad, its top at 420 ft below sea level, approved 1994-07-01; AE 6_72 ("Kingsville Dome"), …".
In downtown Austin and in Midland it says nothing. No score reads it. The overlay is declared in `freshness.yaml` (EPA
updates the data annually) and among the gap inventory's water overlays.

## TCEQ water districts at the parcel — the boundaries (added 2026-11-07)

`build_water_district_overlay.py` reads TCEQ's Water Districts layer, the one the registry (`water_districts.json`)
is built from, with its polygons, into `data/overlays/water_districts.geojson`: 2,838 features of 2,793
districts, at full precision (5 decimals, about 1 m, never simplified, so a shared edge is the same on both sides). Each
keeps TCEQ's district number, the registry's key, its name, its type and status codes and its boundary-change date;
the acreages, the county and a staff member's initials are not kept. The newest boundary change on the layer is of
2026-08-20.

**The status the line gives is the Water Districts Database's, not the map's.** Each feature carries the layer's own
STATUS letter, and the letters are the activity-status codes of TCEQ's Water Districts Database (its District
Information Report form names them: A active, I inactive, P proposed, U unknown, meaning no activity or
non-responsive, and six more). But the layer is not kept in step with the database. On 2026-11-07 the two disagreed
for 366 of the 2,793 districts, 278 of them coded I on the map and active in the database; six of those, checked one
by one on the database's own pages, were each ACTIVE there. So the registry now carries the database's status as
`activity_status`, keyed by the same district number, and the line reads that. It comes from TCEQ's own Texas Water
Districts dataset on the Texas Open Data Portal for 2,704 districts (only the number, the name and the status are
read; the dataset's business-contact columns never are) and from the database's own list of districts for 75 more
that the dataset omits or lists with two statuses. The 14 whose numbers the database does not hold are left without one, never
matched by name, and for them the line gives the map's code and says it is the map's. By the database, 2,213 of the
2,793 are active, 491 inactive, 58 of unknown status, 12 deleted or dissolved and 5 merged or annexed; the county
district clause and the coverage counts now count the active by the database too, and a district it holds no status
for is not counted active (165 counties have one, 162 by the map's code).

TCEQ's terms, on the service's ArcGIS Online item: "This product is for informational purposes and may not have been
prepared for or be suitable for legal, engineering, or surveying purposes. It does not represent an on-the-ground
survey and represents only the approximate relative location of property boundaries." A district's legal boundary is
the one in its creating order or act and its annexations.

The `water_district` line reads the centroid at render time. It names every district that holds it, the active ones
first, each group in the order `districts_bulk.py` uses for `parcel.district` (the tightest taxing body first: a
municipal utility district before the levee district, water authority or river authority around it), then the smaller,
with TCEQ's number, the type in the words TCEQ's own viewer uses, and the database's status. `districts_bulk.py`
does not look at status; the line does, since an inactive district is not a provider. In Sienna, in Fort Bend County, it reads: "water districts: the centroid lies inside 4: Sienna MUD 3 (TCEQ district 7573650, a municipal utility district, active); Sienna Plantation LID (TCEQ district 7573000, a levee improvement district, active); Brazos River Authority (TCEQ district 1685000, a river authority, active); Brazos Bend Water Authority (TCEQ district 1665000, a district TCEQ's viewer lists as Other, status unknown to TCEQ: no activity, or non-responsive); the first's mapped boundary is 165 m from the centroid, within the parcel's reach (1.0 km), so part of the parcel may lie outside it (TCEQ's Water Districts layer, read 2026-11-07, which TCEQ says "represents only the approximate relative location of property boundaries"; each status is the one TCEQ's Water Districts Database records; a district's legal boundary is the one in its creating order or act) — a district is an authority over the land, not a service commitment: whether it will serve this tract, and with what capacity, is the district's to say". When the first district's mapped edge lies
within the parcel's reach (1 km, or half the diagonal of a square of its gross acreage), the line says part of the
parcel may lie outside it. An active district within that reach whose boundary does not hold the centroid is named too
when it is of a tighter kind than every active district that does: at 30.10° N, 97.30° W, east of Bastrop, only the
Lower Colorado River Authority holds the centroid, and the line adds that Bastrop County WCID 2 is 810 m away and
the parcel may extend into it. Outside every district it names the nearest within that reach; with none it says
nothing. A district is an authority over the land, not a service commitment: whether it will serve the tract, and with
what capacity, is the district's to say. No score reads it. The overlay is declared in `freshness.yaml` (rechecked
every 180 days) and among the gap inventory's water overlays.

The other district layer: `build_districts.py` draws the same districts from the viewer's own service
(iwud/WaterDistricts_PRD) into `data/overlays/districts.geojson`, simplified to 25 m and kept out of git, for
`districts_bulk.py`, which stamps `parcel.district` and its fields into the county stores. It is not on a fresh
checkout, so no line reads it. This layer is the one a line reads; the ETL suite checks that its kind order is
`districts_bulk.py`'s.

## Wastewater outfalls (TCEQ outfalls viewer) — where permits discharge

`build_outfalls.py` reads TCEQ's mapped TPDES outfalls: 4,626 points under
3,631 permits with the permit, outfall and NPDES numbers, the permittee,
the status and discharge-type codes, the county and the receiving segment
and basin (read 2026-09-16) into `data/water/outfalls.json`. The
`outfalls` site line names the nearest outfall and the counts within a
mile and five, and says what the layer lacks: no permitted flow, no
reported discharge, no plant capacity, and nearness is not a sewer
connection. Codes stay as codes where TCEQ publishes no legend.

**Permitted flows (added 2026-09-16).** `build_npdes_permits.py` reads the
Texas rows of EPA ECHO's ICIS-NPDES permit table (cut from the weekly
`npdes_downloads.zip` into `data/water/raw/echo/ICIS_PERMITS_TX.csv`) into
`data/water/npdes_permits.json`: the current version (ECHO's VERSION_NMBR 0,
which its DMR summary page defines as the current permit; the newest
historical version where no 0 exists) of 6,428 Texas individual permits
(3,603 with a design flow, 1,885 POTW), keyed by NPDES
id. The outfall layer's NPDES number is the seven digits after "TX", so
3,595 of its 3,622 permit ids join and 2,916 carry a design flow. The line
adds "; the permit (NPDES TX0027243, individual NPDES permit,
administratively continued, POTW, major): design flow 2.25 MGD; actual
average 2.25 MGD as recorded on the permit (issued 2020-03-18, expires
2025-03-18), to Guadalupe River Below San Marcos River (EPA ECHO
ICIS-NPDES, read 2026-09-16) — the flow the facility was permitted for,
not spare capacity and not a will-serve". Status codes are EPA's (ADC
administratively continued, EFF effective, EXP expired, TRM terminated,
PND pending…) and stay beside their documented words.

### Reported discharges on the same line

`build_dmr_flows.py` streams one or more federal fiscal years of Texas discharge
monitoring reports (ECHO's per-state `TX_FY20nn_NPDES_DMRS_LIMITS.zip`,
374 MB unzipped, read without extracting; the flow rows are kept beside it
under `data/water/raw/echo/`, never in git) and keeps the flow parameter
(ICIS 50050, MGD) reported at an external outfall (feature type EXO) at
the effluent-gross monitoring location (codes 1 and EG, from ECHO's DMR
summary page) with a numeric value and no no-data indicator. Per permit
and outfall `data/water/dmr_flows.json` holds the average-type readings
(statistical bases ECHO's reference table flags as monthly-average class:
daily average, monthly average, 30-day average) as a count of monitoring
periods, mean, low, high and last period end, the permit's limit on that
base where the file states one value, the highest maximum-type reading
(daily maximum, 2-hour peak), and how many values the permittee qualified
(estimated, less-than). FY2025 holds 3,641 outfalls of 2,810 permits;
3,005 of the outfall layer's 4,606 permit-and-outfall pairs join. The
`outfalls` line appends `dmrflow.clause`: "; reported discharge at outfall
001 in federal FY2025 (2024-10-01 to 2025-09-30): daily average flow
averaged 1.47 MGD over 12 monitoring periods (1.11 MGD to 1.68 MGD, last
period ending 2025-09-30), highest maximum-type reading 2.64 MGD (period
ending 2025-01-31) (EPA ECHO discharge monitoring reports, read
2026-09-16) — what the permittee reported to its regulator, not plant
capacity, not spare capacity and not a will-serve". Influent, internal
outfalls, process-stage locations and no-discharge periods are dropped
and counted in the store's metadata. Nothing scores it.

Three fiscal years are held — FY2024, FY2025, FY2026 — and which one the headline quotes
is a decision, not a default. A federal fiscal year runs October to
September, so on 2026-09-16 FY2026 has not closed; the store's headline
figures come from FY2025, the newest year whose last monitoring period
has passed, and every year asked for sits under that outfall's `years`.
Closed is not the same as final: ECHO refreshes every state-year file
weekly and late reports land in years long closed, so the store says
"closed" and never "final". Across the three years 3,998 outfalls appear
at least once against 3,641 in the headline year alone. After the
headline clause the `outfalls` line appends `dmrflow.history_clause`: ",
and in the other years held: FY2024 averaged 3.44 MGD over 11 periods,
FY2026 averaged 1.72 MGD over 11 periods (a fiscal year still running) —
each year is what was reported in it, not a trend". The years are listed
and never differenced, because in this data a year can show a higher mean
for having two reported monitoring periods instead of twelve, which is a
fact about reporting and not about discharge.

### Permits with no mapped outfall, on the same line

The outfall map shows a permit only through an outfall, where the permit
lets a discharge enter a water body. `build_wq_permits.py` reads TCEQ's own
"Water Quality Individual Permits Active/Pending" dataset on the Texas Open
Data Portal (7fq8-wig2), the individual permits its Water Quality Division
administers, into `data/water/wq_permits.json`: 4,107 on 2026-11-07, 3,780
active and 327 pending, each with its number, the kind of authorization in
the dataset's codes, the status, the date coverage began, the
regulated-entity number, the county and the coordinates. The permittee's
name and customer number and the site's name and address are never
requested. The permit number is TCEQ's key on both sides (WQ0010027005 in
the dataset is permit 10027-005 on the map), and 3,467 of the 4,107 match a
mapped outfall. Of the 640 that do not, 23 are Phase I municipal separate
storm sewer system permits, which cover a city's whole stormwater system at
a nominal point and are never named as near. That leaves 617: 267 active
public domestic wastewater permits, 141 active private domestic, 91 active
industrial wastewater, 49 active concentrated animal feeding operations, 8
active water treatment permits and 61 pending applications. A plant that
applies its effluent to land has no outfall to map, and an application has
none yet.

The `outfalls` line closes with `wqpermits.clause`, over the same five-mile
radius as its outfall counts. At Dripping Springs, Hays County (30.1902,
-98.0867), it reads:

> ; TCEQ's water quality individual permits list (read 2026-11-07) has 13
> more permits within 5 mi that no mapped outfall carries (11 active, 2
> pending applications): the nearest, 836 m away, is an active private
> domestic wastewater permit (WQ0016241001); the nearest pending
> application, 4.3 km away, is for a public domestic wastewater permit
> (WQ0016927001) — a permit with no mapped outfall may apply its effluent to
> land or not yet be granted, and a pending one is an application TCEQ has
> not yet acted on, for a new permit, an amendment or a renewal

Both permits were read again at the portal by number on 2026-11-07, with
the type, status and coordinates the store holds, and neither has an
outfall on the map. Where no mapped outfall lies within the radius, the
count is given without "more". The dataset does not say whether a pending
application is for a new permit, an amendment or a renewal, and the line
says so rather than guess. Nor does it carry a flow: a permit here is an
authorization, not a capacity and not a sewer connection. The county
coverage counts each county's permits, those on no mapped outfall and the
pending applications among them. Nothing scores it.

## Water quality general permits (TCEQ) — feeding operations, plants and industrial sites near the parcel

`build_wq_general_permits.py` reads TCEQ's own "Water Quality General Permits
Active/Pending" dataset on the Texas Open Data Portal (6pm5-am5m) into
`data/water/wq_general_permits.json`. A general permit covers a class of
facility, so a feeding operation, a concrete plant or an industrial yard can
operate under one with no individual permit and, mostly, no mapped outfall:
none of them reached the outfalls line. On 2026-11-07 the dataset held 15,954
rows under ten general permits. 154 of them repeat an authorization exactly
(121 numbers, 104 of them feeding operations) and are kept once, leaving
15,800 authorizations:

| Program | General permit | Active | Pending |
|---|---|---:|---:|
| Industrial stormwater, multi-sector: authorizations | TXR050000 | 9,212 | — |
| Industrial stormwater, multi-sector: no exposure certifications | TXR050000 | 4,357 | — |
| Concrete production facilities | TXG110000 | 1,035 | — |
| Concentrated animal feeding operations | TXG920000 | 481 | 3 |
| Phase II MS4s (authorizations and waivers) | TXR040000 | 439 | 114 |
| Water treatment plants | TXG640000 | 51 | — |
| Aquaculture production | TXG130000 | 34 | — |
| Oil and gas extraction | TXG310000 | 26 | — |
| Petroleum bulk stations and terminals | TXG340000 | 25 | — |
| Pesticides | TXG870000 | 17 | — |
| Quarries in water quality protection areas | TXG500000 | 6 | — |

Each keeps its number, TCEQ's program code, the kind (an authorization, a no
exposure certification or a waiver), the status, the date of initial
approval, the regulated-entity number, the county and the coordinates. The
permittee (the dataset's principal name) and customer number and the site's
name and address are never requested.

The points need a test the individual permits list hardly did. 954 of the
15,800 lie more than a mile outside the county their own record names, 841
of them industrial stormwater sites, some far out: a Galveston County concrete
plant (TXG111259) sits in Medina County. Another 227 have no location.
Nothing in a record says which half is wrong, so `countyplace.py` measures
each point's distance outside its own county at build time, as
`producedwater.py` does for the USGS samples, and the reader never measures
from one more than a mile out: 14,619 are placed. The same test now runs on
the individual permits list: 11 of its 4,107 lie over a mile out, 2 of them
among the 617 the outfalls line can name.

`wqgeneral.py` reads the store at render time for a new `general_permits`
line. Within five miles of the centroid it gives each class in the dataset's
words, with its count, how many are pending and the nearest: the feeding
operations first, the industrial stormwater sites last. Phase II MS4 and
pesticide coverage is area-wide at a nominal point, so it is never named as
near. The general permits list does not hold the feeding operations TCEQ
permits individually (50 on 2026-11-07, 34 of them in Erath County), so the
line names those from the individual permits list after its own. At
Stephenville, Erath County (32.2207, -98.2023), it reads:

> general permits: TCEQ's water quality general permits list (read
> 2026-11-07) has 23 authorizations within 5 mi of the centroid in Erath
> County: 1 concentrated animal feeding operation, 5.9 km away (TXG921747); 4
> concrete production facilities, the nearest 1.3 km away (TXG113566); 18
> industrial sites under the multi-sector stormwater general permit (15
> authorizations and 3 no exposure certifications, by which an operator states
> that no industrial material or activity there is exposed to stormwater), the
> nearest 135 m away (TXR05FO65); TCEQ's individual permits list has 2
> concentrated animal feeding operations under individual permits within 5 mi,
> the nearest 4.0 km away (WQ0004920000) — coverage under a general permit
> says a facility of that class operates there under terms TCEQ set for the
> whole class: it carries no discharge volume, no limit met or missed and no
> inspection, the operator is not named here, and the list holds no
> construction stormwater coverage; a point more than a mile outside the
> county its own record names is not measured from

At Hereford, Deaf Smith County, the line counts 12 feeding operations under
the general permit within 5 mi, the nearest 2.7 km away (TXG920146). That
authorization and the Stephenville concrete plant (TXG113566) were read again
at the portal by number on 2026-11-07, with the program, status and
coordinates the store holds. Coverage is an authorization. The list carries
no discharge volume, no limit met or missed and no inspection, and it holds
no construction stormwater coverage. The county coverage counts each
county's authorizations, its feeding operations (92 counties) and concrete
production facilities (177 counties), and the points over a mile outside their own
record's county. Nothing scores it.

## Toxic releases to water and underground (EPA TRI) — the facilities that reported them near the parcel

`build_tri_releases.py` reads EPA's Toxics Release Inventory basic data files for Texas into
`data/water/tri_releases.json`, one file per reporting year the files' page lists: 1987 to 2024 on 2026-11-07, with
forms "processed as of" November 5, 2025. In EPA's words (*Factors to Consider When Using TRI Data*, revised 2025), TRI
"contains data on certain toxic chemicals that are manufactured, processed, otherwise used, and/or managed at thousands
of facilities". A facility reports when three things hold: it is in a covered industry sector or is federal, it has 10
or more full-time employee equivalents, and it passes a chemical's threshold. "If a facility does not meet all three of
these criteria, it is not required to file a TRI reporting form." The store keeps the two kinds of release that reach
water:
- **Section 5.3, surface water discharges.** In EPA's words, it "Includes discharges to streams, rivers, lakes, oceans
  and other bodies of water", and "Facilities must identify the name of each water body into which the TRI chemical is
  being discharged" (*Common TRI Terms*).
- **Section 5.4, underground injection on site.** It is one total from 1987 through 1995, then split into Class I wells
  and Class II–V wells (the basic files' guide).

**What is read, and what is not.** Each year's file arrives with no stated length, so its rows are held to Envirofacts'
own count of the year's Texas forms. All 38 years matched: 299,199 forms, 27,998 of them Form A. Each row is projected
as it arrives, and the street address, city, ZIP and parent companies are never kept. The basic files put a zero
wherever a form gave "NA", left a quantity blank, or was a Form A, which reports no quantities at all. So a facility is
held only for a positive quantity on a Form R, and a Form A is counted, never read. "Quantities of dioxin and
dioxin-like compounds are reported in grams, while all other chemicals are reported in pounds" (the files' page): the
grams stay apart. The build stops on any of these: a year whose rows are not Envirofacts' count, a form type, unit or
facility id not in EPA's form, grams for any chemical but dioxin, a quantity on a Form A, or a quantity negative or not
a number.

Each facility keeps EPA's TRI facility id and FRS id, and the name, county, sector and point its newest report gives.
In EPA's words, the TRI facility id "identifies a specific geographical location", unchanged when ownership changes.
It also keeps its pounds by year and kind, the chemicals of each kind's newest year (largest first, with the file's
OSHA carcinogen, PBT and PFAS flags), and the water bodies its newest releases to water entered. The water bodies come
from Envirofacts' TRI_WATER_STREAM table, read alone by document control number for the 2,599 forms of each facility's
newest year of releases to water. 2,563 of those forms name a water body, so 1,095 facilities have one. The table is
never joined to the facility or form tables, whose rows carry the names, telephone numbers and e-mail addresses of a
facility's contacts and certifying official.

On 2026-11-07 Texas held 1,157 facilities that reported either kind in some year:

| Kind | Facilities, 1987–2024 | Counties | Facilities in 2024 | Pounds in 2024 |
|---|---:|---:|---:|---:|
| To water (5.3) | 1,122 | 126 | 392 | 16.6 million, and 26.6 g of dioxin and dioxin-like compounds |
| Into Class I wells (5.4.1, from 1996) | 54 | 22 | 32 | 67.2 million |
| Into Class II–V wells (5.4.2, from 1996) | 22 | 16 | 9 | 74.3 million |
| Underground, before 1996 (5.4) | 79 | 37 | — | — |

Nitrate compounds were 15.1 million of the 16.6 million pounds to water in 2024, 91 percent. Valero's Houston refinery
reported the most, 2.05 million lb into Buffalo Bayou, then the Sanderson Farms plant in Brazos County and Pilgrim's
Pride at Mount Pleasant. The largest injections into Class I wells were at Ascend Performance Materials' Chocolate Bayou
plant (18.3 million lb), the INEOS Nitriles Green Lake plant (14.7 million) and TM Deer Park Services (14.1 million). Of
the Class II–V total, 73.2 million lb were at the Midway gas plant in Crane County, 73 million of them hydrogen sulfide.
11 of the 17 natural gas processing plants held first reported in 2022 or 2023. Six facilities' points lie more than a mile outside the county
their own record names. One is BP Amoco Chemicals' Cedar Bayou plant, whose record names Harris County and whose point
lies 5.1 miles outside it. They are counted in their county and never measured from (`countyplace.CONFLICT_MI`).

`trireleases.py` reads the store at render time for a new `tri_releases` line in the water group:
- **Within five miles of the centroid** (the outfalls line's radius), it counts the facilities that reported a release
  to water or an underground injection, by kind, and those within 1 km.
- **It names the nearest** and, where it is another, the largest in the newest year. For each: the TRI facility id,
  name, sector, a federal facility as one, and its distance. Then, for each kind, the newest year's amount, the
  chemical with the largest part of it as the file flags it, the water bodies for water, and the years with one.
- **It always says** what TRI's numbers are: in EPA's words, "usually annual estimates" that "do not reflect the
  duration or frequency of releases", and not a measurement on the parcel. A release to water enters the water body
  the facility names and moves down it, so a facility's distance is not the distance along the water.
- **Underground,** it gives EPA's words for each class named: Class I wells "inject hazardous and non-hazardous wastes
  into deep, isolated rock formations". TRI does not separate Class II from Class V: Class II wells "inject fluids
  associated with oil and natural gas production", and most Class V wells "dispose of wastes into or above underground
  sources of drinking water" (EPA's *General Information About Injection Wells*).
- **With none within five miles,** it says so, and that TRI holds only the facilities its criteria reach: an absence
  in TRI, not a finding that nothing is discharged near the parcel.

At Mount Pleasant, Titus County (33.15, -94.97), it reads:

> toxic releases to water and underground: within 5 mi of the centroid in Titus County, 5 facilities reported to EPA's
> Toxics Release Inventory a release to water or an underground injection (5 to water; TRI's basic data files for
> Texas, reporting years 1987–2024, forms processed as of 2025-11-05, read 2026-11-07), none of them within 1 km: the
> nearest, TRI 75455PLGR11000S ("PILGRIM'S PRIDE CORP MT PLEASANT COMPLEX", Food), 1.7 km away: 1,648,679 lb to water
> in 2024, the largest part nitrate compounds (1,647,491 lb), into "TANKERSLEY CREEK", in 34 of the years 1988–2024 —
> TRI's quantities are each facility's own estimates, in EPA's words "usually annual estimates" that "do not reflect
> the duration or frequency of releases", not a measurement on this parcel; a release to water enters the water body
> the facility names and moves down it, so a facility's distance is not the distance along the water; TRI holds only
> facilities in its covered industry sectors, and federal facilities, with 10 or more full-time employees and above
> its chemical thresholds

At the INEOS Green Lake plant in Calhoun County it gives the plant's releases to water, its Class I injections since
1996 and its underground injections of 1987 to 1995, with EPA's words for Class I wells. In Brewster County, at
Terlingua, it names none. Two 2024 forms were read again on 2026-11-08 in Envirofacts' TRI_RELEASE_QTY table by
document control number, and each matched the store:
- Valero Houston's nitrate compounds: 2,051,661 lb to water.
- INEOS Green Lake's acetonitrile: 5,481,961 lb into Class I wells.

The county coverage counts each county's facilities that reported to water and underground, and those never measured
from. The line is on the leads export, the portal's water group, the memo's wastewater facts and the map popup. Nothing
scores it.

## TMDL watersheds (TCEQ) — whether the parcel drains to a water body under a total maximum daily load

`build_tmdl_watersheds.py` reads TCEQ's TMDL map service into `data/overlays/tmdl_watersheds.geojson`, with the dates
of TCEQ's *Summary of Completed TMDLs and I-Plans* table. In TCEQ's words (*TMDLs and Their Implementation*), "A TMDL
is like a budget for pollution—determining how much is too much of a particular pollutant. In other words, it
estimates the amount (or load) of a pollutant that a body of water can assimilate and still support its designated
uses", and "An I-Plan puts the TMDL into action by outlining the steps necessary to reduce pollutant loads through
regulatory and voluntary activities". In EPA's words (*Overview of Total Maximum Daily Loads*), a TMDL "allocates load
reductions necessary to the source(s) of the pollutant". The point sources, "all sources subject to regulation under
the National Pollutant Discharge Elimination System (NPDES) program, e.g. wastewater treatment facilities, some
stormwater discharges and concentrated animal feeding operations (CAFOs)", receive a wasteload allocation.

**What is read.** Three layers of TCEQ's Public/TMDL_Data map service, each held to its own count:
- **Layer 1, TMDL Projects:** 100 features on 2026-11-08. The layer repeats a project's watershed once for each
  nonpoint source project TCEQ lists in it, so a watershed is kept once per TMDL id and distinct boundary: 64
  watersheds of 59 TMDL ids. A nonpoint source project's contract number, contractor, description and dates are never
  requested.
- **Layer 0, Addendum Watersheds:** 116 assessment unit watersheds, 23 of them addenda to an earlier TMDL.
- **Layer 2, I-Plans:** 37 implementation plan areas.

The summary table is linked from TCEQ's TMDL program page. It gives 482 rows for 345 assessment units: each one's
segment, pollutant, use, the date TCEQ adopted its TMDL, the date EPA approved it, and the I-Plan's status and approval
date. An assessment unit watershed takes the dates of the table's rows for its id and the same pollutant ("PCBs in
tissue" for the layer's PCB). The build stops on any of these:
- a layer that is not its own count, or a boundary missing;
- a field missing from a layer, or a column from the table;
- a pollutant code with no words here, or an assessment unit id not in TCEQ's form;
- fewer than 50 project watersheds, 100 assessment units or 30 I-Plans.

A 403 or 407 is never retried. The boundaries are simplified to 30 m.

On 2026-11-08 the map held:

| Kind | Boundaries | Pollutants | Dates |
|---|---:|---|---|
| TMDL project watersheds | 64, of 59 TMDL ids | bacteria 50; dissolved oxygen 3; one each of 11 others, from atrazine and zinc to salinity and legacy pollutants | adopted in fiscal 2001 to 2024; 50 name an I-Plan |
| Assessment unit watersheds | 116, 23 of them addenda | bacteria 111, dissolved oxygen 3, PCBs 2 | in the table, adopted 2000-11-17 to 2025-07-23 (113 units), with an I-Plan approved (109) |
| I-Plan areas | 37 | bacteria 24; legacy pollutants 2; dissolved oxygen 2; one each of 9 others | — |

**Where the map and the table disagree, the line goes by the table.**
- **Status.** The addendum layer's STATUS reads "Development" for 27 assessment units whose TMDLs the summary table
  dates as adopted by TCEQ and approved by EPA, from 2021 to 2025. Among them is TMDL 114C, for Halls Bayou Tidal and
  Willow Bayou, adopted 2025-07-23 and approved 2025-10-14. The layer stamps every unit 2025-06-11, and the table's workbook
  was last modified 2026-09-18. So the line gives the table's dates, and says "in development" only for a unit the
  table does not date. On 2026-11-08 there is none.
- **Units the table does not list.** The addendum layer draws three units the table does not list: 0806_01, 1403_01
  and 1403_02. The line calls each "complete on TCEQ's map".
- **Units the map does not draw.** The table lists 345 assessment units, and the addendum layer draws 113 of them as
  their own watersheds. The other 232 include the newest adoption, Cotton Bayou Above Tidal (0801E_01) on 2026-06-30.
  Where a project watershed holds the centroid, the line names the project. It never names a unit the map does not
  draw.

`tmdlmap.py` reads the overlay at render time for a `tmdl_watershed` line in the water group, beside the impaired water
line:
- **Each TMDL project watershed** holding the centroid: TCEQ's TMDL id, the pollutant, the fiscal year TCEQ adopted it
  and its I-Plan. Where the plan's own area holds the centroid too, it gives the plan's id.
- **Each assessment unit watershed** holding it: its segment, the dates TCEQ adopted and EPA approved its TMDL and the
  I-Plan's approval, and whether it is an addendum.
- **Each I-Plan area** holding it that no project named.
- **Always:** what a TMDL and an I-Plan are, in TCEQ's words, and that a TMDL allocates loads to the sources, a
  wasteload allocation to the NPDES point sources, in EPA's. A watershed is TCEQ's drawing of the land that drains to
  the water body, not a finding about this parcel's water.
- **Silent** outside every watershed, and without the layer or a position.

At Dickinson, Galveston County (29.46, -95.05), it reads:

> tmdl watershed: the centroid lies in the watershed of TCEQ's TMDL project "Dickinson Bayou" (TMDL 080) for bacteria,
> adopted in fiscal 2012, with the I-Plan "Dickinson Bayou" (IP-080), whose own area holds the centroid; in the
> watershed of assessment unit 1103_02 (Dickinson Bayou Tidal), its bacteria TMDL adopted by TCEQ 2012-02-08 and
> approved by EPA 2012-06-06, its I-Plan approved 2014-01-15 (TCEQ's TMDL map and its summary of completed TMDLs, read
> 2026-11-08) — in TCEQ's words, a TMDL "is like a budget for pollution—determining how much is too much of a
> particular pollutant", …

In downtown Austin, which lies in none of the watersheds, it says nothing.

**What the line does not say.**
- **What a plan requires.** What an I-Plan requires is in the plan's own document, which the line does not read.
  After an I-Plan is developed, in TCEQ's words, "stakeholders meet periodically to measure their progress and to
  determine whether the plan needs to be revised".
- **Impaired waters without a TMDL.** A TMDL is written for one water body's impairment by one pollutant. A parcel
  outside every watershed may still drain to a water body TCEQ lists as impaired without one; the impaired water line
  names the nearest.
- **Watershed protection plans.** A Clean Water Act §319 watershed protection plan is a different plan, locally
  written, voluntary and nonregulatory; the source-water protection line names the one over the centroid.
- **When TCEQ updates.** TCEQ states no schedule for the map or the table. The overlay's meta keeps the workbook's
  modified date and each layer's own DATE_ stamp, and freshness.yaml rechecks them every 90 days.

## Groundwater contamination cases (Texas Groundwater Protection Committee) — files near the parcel

`build_gw_contamination.py` reads TCEQ's Groundwater Contamination Viewer:
the Committee's active cases as of 2023 (2,869 points after duplicates)
and its inactive cases (1,850), each with the reporting agency (TCEQ, RRC,
TAGD…), county, site or file name, file number, a description of the
contamination, the case date and status codes (read 2026-09-16) into
`data/water/gw_contamination.json`; the operator field is not carried.
The `gw_contamination` site line names the nearest active case and the
counts of active and inactive cases within a mile and two, and says that
a case is an agency file about a site on a date, not a measurement under
the parcel, and that inactive means closed or no longer reported, not
shown clean. No score reads it.

## Leaking petroleum storage tanks (TCEQ LPST list) — reported releases near the parcel

`build_lpst.py` reads TCEQ's own "Leaking Petroleum Storage Tank (LPST) Sites"
dataset on the Texas Open Data Portal (hedz-nn4q) into `data/water/lpst_sites.json`:
29,866 releases reported since the 1970s, in all 254 counties, 1,071 of them
still open on 2026-11-07. Each keeps its LPST id, regulated-entity number, PST
registration ids, county, the date the release was reported and the date TCEQ
closed it. The site's name, address, city and ZIP are never requested. A
release is groundwater evidence of a particular kind: a case TCEQ opened on a
reported leak, which may or may not have reached groundwater, and a closed case
is one TCEQ closed, not a finding that the ground is clean.

The list carries no coordinates, and nothing is geocoded here from its
addresses. TCEQ's own map of the cases (gisweb.tceq.texas.gov, Public/LPST)
gives a point for 29,851 of the 29,866 releases, keyed by the same LPST id, with
TCEQ's code for how the point was obtained: 22,790 by address matching to a house
number, 3,773 from digital orthophoto quarter quads (aerial photographs), 1,793
by a method TCEQ records as unknown, and the rest by intersection or by codes its
data dictionary does not define. 75% of the points were collected before 2000.
The 15 newest releases are not on the map yet; 14 of them are placed at the
registered tank facility with the same RN, and one has no point. Where the map
and the registered tank facility both place a release (7,575), they agree within
19 m at the median. A point is not measured from if it lies more than a mile
outside the release's own county (318) or more than a mile from the site's
registered tank facility (188 more), which leaves 29,359 placed, 1,060 of the
1,071 open. Before the map was read, only the 8,478 placed through a held site
could be measured from. The full account is in
`platform/docs/environmental-screen.md`.

The `leaking_tanks` line gives, within the 2 km the environment pass searches
tanks at, how many releases are placed, how many are still open and the nearest
of each, with TCEQ's dates and how TCEQ obtained each point, and how many of the
county's releases are never measured from. At Marfa (30.3094, -104.0206),
Presidio County, it reads: "places 8 reported releases within 2 km of the
centroid in Presidio County, 1 still open, 821 m away (LPST 122252, reported
2026-04-06, placed at a registered petroleum storage tank facility with its
regulated-entity number, TCEQ's map not listing it); the nearest, 46 m away, is
LPST 109784, reported 1995-05-07 and closed 1996-08-16, placed on TCEQ's map by
address matching to a house number — …". Before the map, the same point found
only the open release. LPST 109784, and Austin's open LPST 121887 and nearest
LPST 118164, were read again at the map and the portal by id on 2026-11-07, with
the RN, county, dates, point and method the store holds; LPST 122252 is still
absent from the map. One release carries a reported date after the read
(2027-07-05), and 87 were closed before the date they were reported; both are
kept as the list gives them and counted. Nothing scores it. Since 2026-12-30 the
`property_line` line measures the same releases from the tract's own line, half
a mile out.

## Brackish groundwater evidence (TWDB BRACS database) — salinity records at wells

`build_bracs.py` reads TWDB's public BRACS database — an Access file,
721 MB inside the 127 MB `dbBracs_Public_01272025.zip` under
`data/water/raw/bracs/`, never committed — in memory with the pure-Python
`access_parser` package (its sdist's setup.py trips on newer setuptools,
so the package directory is vendored and `ACRE_ACCESS_PARSER` names its
parent; no Access, no ODBC), writes the tables it needs as CSVs beside the
zip (so an Access user can export the same tables by name and run
`--no-extract`), and builds `data/water/bracs.json`: every Texas well with
a salinity record — 8,269 wells in 182 counties, release
2025-01-27. Four kinds are kept apart: **samples** TWDB gathered beyond
its Groundwater Database (2,554 wells, 3,610 samples; measured
TDS in mg/L, date as precise as given, sampled interval, the source TWDB
cites; 1,435 of the wells are also GWDB wells and the line says so),
**salinity zones by depth** from TWDB's hydrochemical picks
(3,037 wells: fresh, slightly saline, moderately saline, very saline,
brine by depth interval, consecutive same-class intervals merged, open
bottoms kept open), the **Gulf Coast study's zone determinations**
(2,893 wells: each zone's top and bottom depth, keyed by state well
number where the study assigned no BRACS id), and **log-interpreted TDS**
(77 wells: a figure estimated from a geophysical log by a stated
method). TWDB's TDS classes (0–999 fresh, 1,000–2,999 slightly saline,
3,000–9,999 moderately saline, 10,000–34,999 very saline, 35,000+ brine)
are kept in the store and read from it. Owner names, addresses, directions
to the site, remarks and initials are not extracted; coordinates are
rounded to four decimals.

The `brackish_evidence` line (render time, from the centroid) reads:
"brackish groundwater evidence: 4 BRACS wells with a salinity record
within 5 mi of the centroid in Dallas County; nearest sampled well 2.0 mi
(well depth 1,590 ft, irrigation): TDS 708 mg/L on 2013-05-22 — fresh
(0–999 mg/L) by TWDB's classes, sampled 1,512–1,574 ft, from INTERA NTGAM;
2 samples at the well; the well is also in TWDB's Groundwater Database
(TWDB BRACS database, public release 2025-01-27, read 2026-09-16) — TWDB's
records and interpretations at those wells, not water under this parcel;
salinity changes with depth and place, and a brackish supply is a test
well's and a treatment design's question". A depth ladder reads "fresh
0–997 ft (Chicot Aquifer), slightly saline 997–1,626 ft (Chicot Aquifer),
moderately saline 1,626–2,292 ft (Evangeline Aquifer)…"; a ladder longer
than six rungs reads its first four, then how many more there are, how
deep they go and which classes alternate. No well within five miles reads
as "no record here is not a finding about the water", because BRACS
studies the mapped brackish aquifers, not the state. Nothing scores it;
the groundwater setting line's "TWDB maps brackish water in the …" clause
is the extent, this line the evidence.

## Groundwater availability model areas (TWDB) — which regional model exists here

`build_gam_boundaries.py` reads TWDB's 15 major-aquifer groundwater
availability model boundaries (read 2026-09-16) into
`data/overlays/gam_boundaries.geojson`; the `groundwater_model` site line
says which model area holds the centroid — the model the desired future
conditions and modeled available groundwater come from — and that a model
cell is miles across, so nothing parcel-scale is read from it.

**What TWDB publishes for that model.** `build_gam_registry.py` reads
TWDB's GAM Downloads table into `data/water/gam_models.json`: all 32
published groundwater availability models with every artifact TWDB
distributes — model file sets, geodatabases, model grids, reports and
other data, 180 in all — each carrying the compressed and uncompressed
size TWDB itself states. The totals are the point: **65.6 GB compressed,
278 GB uncompressed**. That is what "acquire the modelled heads" actually
costs, and it turns a wish into a plan with numbers in it.

The register is joined to the boundary layer on TWDB's own model code,
and where the boundary layer writes a code the download table does not
have (`qcsp_c_czwx` against the table's `czwx_c`), on the model page the
boundary layer's own `TWDB_URL` field names. Each join records which of
the two rules made it. Thirteen of the fifteen mapped polygons join; the
two that do not — the central and southern Gulf Coast, whose pages the
table no longer lists separately because it now publishes them as one
combined model — are recorded unjoined with that reason, and the
render-time reader returns nothing for them rather than reaching for the
combined model.

**The register holds no model output.** No head, no drawdown, no
hydraulic conductivity, no storativity, no recharge, no aquifer top or
bottom. It says which model covers a place and what evidence TWDB
publishes for it. TWDB's own disclaimer travels with every mention,
verbatim on the site line: the modelling data "were developed for
regional scale use only, and should not be used for local scale or
individual site locations." A model cell is square miles. Reading a
number out of one of these files for a single tract is a different act,
and one this platform has not performed.

Sizes stay exactly as TWDB states them. Where TWDB gives only the
compressed figure the uncompressed one is null, never derived: the ratio
between the two across this table runs from under 2× to over 3,000×, and
is not something to interpolate with. Two rows state an uncompressed size
*smaller* than the compressed one — the Edwards-Trinity (Plateau) and the
northern Trinity/Woodbine GAM Properties archives — which no archive does.
Both figures are kept as published and the pair is listed under
`sizes_that_cannot_both_be_right`, because swapping them would invent a
fact and dropping one would hide that TWDB's own table disagrees with
itself there.

**The page's sizes and the files' sizes are different claims.** Every one
of the 180 artifacts was asked directly — one HTTP HEAD, `Content-Length`
only, nothing downloaded. All 180 answered. They come to **87.7 GB as
served against 65.6 GB as published**, and on eleven the page is out by
more than a tenth, in both directions: the Rustler model's page says
17 MB and the bucket serves 1.27 GB (75×), the Lower Rio Grande transport
model's page says 5 GB and the bucket serves 284 MB (0.06×), the Brazos
River Alluvium model's page says 63 MB and the bucket serves 3.7 GB
(59×). Planning a download off the published numbers would be wrong by
gigabytes each way. Both figures are kept in separate fields with the day
the server was asked; neither is corrected, because a page that misstates
its own file is a fact about the source and recording it is the register's
job.

**Where the next acquisition goes.** The register makes the backlog
arithmetic rather than aspirational. Of the 109 artifacts TWDB gives a
compressed size for, 54 are 100 MB or less and 93 are 1 GB or less; the
single largest is 14 GB. The 24 **GAM Properties** archives — TWDB's own
per-model property datasets, the likeliest home of hydraulic conductivity,
storativity and layer structure — come to 10.6 GB compressed and 25.6 GB
uncompressed between them, and 14 of the 24 are 200 MB or less. That is
the first tranche worth taking, and it is bounded. Nothing has been
downloaded: this session's disk allowance had under 3 GB free, and an
artifact is not a dataset until it has been read, parsed and reconciled.

## Desired future conditions (TWDB 2021 joint planning) — what the districts adopted, verbatim

**Source.** TWDB's per-GMA summaries of the 2021 joint-planning cycle
(`https://www.twdb.texas.gov/groundwater/dfc/docs/summary/GMA{n}_DFC_2021.pdf`,
linked from `groundwater/dfc/2021jointplanning.asp`, read 2026-09-16), the same
files `build_mag.py` fetched into `data/mag/raw/`. `build_dfc.py` turns them into
`data/water/dfc_2021.json`: 348 records — 282 adopted conditions (245 rows of
statement tables, 117 cells of county- or district-by-aquifer matrices, GMA 15's
GMA-wide statement) and 66 non-relevant declarations — across 15 GMAs. GMA 5
(El Paso and Hudspeth) has no groundwater conservation district and so no joint
planning and no DFC; the store says *not applicable*, not *missing*.

**How the tables are read.** `pdftotext -layout` keeps the columns; the
printed headers are centred over them, so the builder cuts columns at the
widest run of blank characters between one header label and the next across
the table's data lines, splits rows on blank lines (or on dated lines where a
table prints none, GMA 8's Edwards table), and joins a cell's lines. The
layouts it handles: county × aquifer × statement × date (GMAs 1, 3, 6, 7),
aquifer × statement × date (2, 9, 10, 13, 14), district × aquifer × statement
(4), GCD-or-county × statement (16), a county × aquifer matrix of drawdown
figures (11, GMA 8's Llano Uplift), a district × aquifer matrix (12), a
single-aquifer district matrix (12 Yegua-Jackson), GMA-wide aquifer statements
with a period in the heading (8 Trinity formations), and a GMA-wide statement
above county rows (15). Footnotes a row points to (`*`) travel with the record
(`note`: Brazos Valley GCD's 2000–2070 period, Fayette County GCD's two GMAs);
a `*` on a `--` cell that declares an aquifer non-relevant becomes a
non-relevant record (Williamson County's Calvert Bluff, 5/6/2022). The notes
that GMA 8 revised its conditions on 7/26/2022 and GMA 16 on 6/28/2022 are kept
as `revised` beside `adopted`. Every record carries the file and page.

**What is structured, what stays in words.** `statement` is the summary's
text as printed (a matrix cell is written out — "134 feet of average drawdown
from 2011 through 2070, Carrizo, Lost Pines GCD" — and marked `derived_from`
the heading). `parsed` holds only what the wording states outright: one figure
of drawdown or recovery in feet (`feet`, `feet_kind`, a `qualifier` such as
"not to exceed", a `tolerance_feet` where the statement gives ±), a share
remaining (`percent_remaining`, `percent_of`), the target and baseline years,
and where the period comes from the table heading rather than the statement,
`period_source`. A statement with two figures (GMA 13's Yegua-Jackson: 3 feet
for Gonzales, 1 foot for Karnes) is not reduced to a number; springflow
conditions, a well's elevation floor, acre-feet per month and subsidence stay
in words. GMA-wide rows whose statement names counties in its own words ("In
Uvalde County: …", "in Kendall and Bandera counties") carry
`statement_counties` and reach those counties only.

**On a parcel.** The `desired_future_conditions` site line (`platform/etl/dfc.py`)
takes the parcel's county, `parcel.gcd` and `parcel.gma` (or, before the
groundwater-setting pass has stamped the GMA, the GMAs whose rows name the
county, and says so), leads with the conditions for the aquifer mapped under
the parcel — a formation carries its aquifer, so a Trinity parcel in GMA 8 meets
the Antlers, Glen Rose, Hensell… rows and a Carrizo parcel in GMA 12 meets
Simsboro and Calvert Bluff — then the county's or district's other conditions,
the GMA-wide ones, and the aquifers declared non-relevant where the parcel is.
Every rendering ends by saying what a DFC is not: the districts' planning target
for the aquifer across the county or district, not a measurement at any well,
not a permit and not a limit on this parcel's pumping. The explanatory reports
(`GMA{n}_DFCExpRep_2021.pdf`, on disk in `data/mag/raw/`) hold the
district-by-district and outcrop/subcrop detail the summaries point to; they are
not yet read.

### The explanatory reports behind the conditions

`build_dfc_reports.py --fetch` lists every document TWDB posts on its 2021
joint-planning page per GMA — explanatory reports (27, one per GMA or per
aquifer where a GMA filed several), resolutions (6), non-relevant-aquifer
documentation (5) and technical memos (3) — streams each PDF to disk,
converts it to text with `pdftotext -layout` so page breaks survive,
records URL, bytes, SHA-256, Last-Modified and page count in a manifest,
and deletes the PDF; the 8 appendices and zip bundles (model files, up to
1.7 GB) are listed and not fetched. The fetch is resumable through the
manifest. `--build` (`build_dfc_reports_parse.py`) keeps per document:
table captions with pages; every paragraph that speaks of a desired
future condition and carries a number or an adoption word, verbatim; every
line stating a quantity in the DFC vocabulary — "9 ft decline from 2010 -
2080", "50 percent of storage remaining", "two hundred (200) feet below
water levels" — with the counties and aquifers the line names (an aquifer
label at the head of a table is carried down its rows and flagged as
carried; "N of Red River" is a river, not the county), the period named,
and the page; dates named beside an adoption word; planning horizons; and
the aquifers named. `data/water/dfc_reports.json` holds 41 documents,
1,311 statements, 206 quantified rows and 304 date mentions.

The `desired_future_conditions` line appends, from `dfcreports.py`: "; the
GMA 6 explanatory report (GMA6_DFCExpRep_2021.pdf; 27 pages; TWDB posting
Mon, 18 Apr 2022; adoption dates named …) state for Collingsworth County:
Blaine (label carried from the table's first row): 9 ft of drawdown
2010–2080 (p. 8); Seymour: 33 ft of drawdown 2010–2080 (p. 8) — the
districts' own report of their planning targets and model results for the
management area, read from the page cited; not a measurement at this
parcel, not a permit and not a limit on a well", or that the reports hold
the justification and no line states a quantity beside the county. The
verbatim statements and captions stay in the store for a detail view; the
line reads only rows naming the county. Nothing scores it.

## Total estimated recoverable storage (TWDB per-GMA reports) — the volume in storage, by county and aquifer

**Source.** Water Code §36.108(d) has TWDB give each GMA the total estimated
recoverable storage of every aquifer before its districts adopt desired
future conditions; 30 TAC §356.10 defines it as the 25–75 percent range of
the porosity-adjusted aquifer volume. TWDB's reports (GAM Tasks 13-025 to
13-038, GAM Run 12-025, GAM Task 15-006 superseding GMA 1's 2013 report, and
Aquifer Assessments 14-01 and 16-01; dated 2013-03-28 to 2016-12-09; linked
from `groundwater/management_areas/TERS.asp`, read 2026-09-16) table, for
each aquifer in each GMA, the total storage in each county's and each
district's part of the aquifer and its 25 and 75 percent, in acre-feet,
rounded as each table says. `build_ters.py` reads the 17 PDFs with
`pdftotext -layout` into `data/water/ters.json`: 1,144 rows — 731 county
rows over 251 counties and 413 district rows — each with report, date,
table, page and rounding note; the per-table sum check against the printed
Total passes everywhere except GMA 7's Marble Falls district table, whose
own Total omits its "No District" row (kept as TWDB printed it and listed
under `meta.problems`). A row's figures sometimes print on the line above
their label and a long district name wraps around them, so 36 district
names read imperfectly and are listed in `meta.problems`; county names are
clean. GMA 5 has no districts and no report; the High Plains UWCD
by-county report is a subset and is not read.

**On a parcel.** The `recoverable_storage` site line (`platform/etl/ters.py`)
reads the county from `parcel.county`, orders the county's aquifers with the
parcel's GMA first and the aquifer mapped under the parcel first, adds the
parcel's district's row for that aquifer, and reads "recoverable storage,
Dallas County (TWDB total estimated recoverable storage, reports dated
2014-01-15; acre-feet as the tables round them): for the aquifer mapped
here — Trinity 77 million acre-ft in the county's part, recoverable range
19.2 million–57.8 million (GMA 8); Woodbine 30 million acre-ft …" and ends
every time with what the figure is not: a volume in storage at a point in
time from aquifer geometry and specific yield, not an annual supply, not a
well yield, not water available to this parcel, ignoring — as TWDB's
reports say — water levels falling below wells, water quality, subsidence
and stream effects; the modeled available groundwater line carries the
planning quantity. No score reads it.

## County water use (TWDB water use survey estimates) — what each category used

`build_water_use.py` reads the workbook TWDB's planning-data dashboard
publishes (`HistoricalUseAndProjections.xlsx`, sheet `wateruse`; TWDB
data of 2026-09-01): a row per year, planning region, county and
category with the Water Use Survey estimate of use (source WUS,
2000–2024) or the demand the adopted 2026 regional water plans project
(source 2026_RWP_Adopted, 2030–2080), in acre-feet per year. Counties
split across regions appear once per region; the builder sums the splits
to county totals per year and category, keeps history and projections
apart, canonicalises county spellings to the boundary file's and drops
the workbook's out-of-state rows. `data/water/water_use.json` holds the
254 counties. The `water_use` line reads: "county water use: 2024 use
228,721 acre-ft — municipal 209,045 acre-ft (91%), manufacturing 15,409
acre-ft (7%), steam-electric 1,909 acre-ft (1%), irrigation 1,758 acre-ft
(1%), the rest 600 acre-ft; 2000 use 188,980 acre-ft (up 21% to 2024);
adopted 2026 regional plan demand 2030: 314,373 acre-ft, 2050: 419,133
acre-ft, 2070: 509,391 acre-ft (municipal 470,613 acre-ft in 2070) (TWDB
water use survey estimates and adopted regional plan projections, TWDB
data of 2026-09-01, read 2026-09-16) — county totals of what TWDB
estimates each category used, survey responses and TWDB's estimates for
non-respondents together, and planning demand for the decades ahead;
never a permit, a supply, or this parcel's use". The workbook does not
separate surveyed from estimated volumes, so the line says both are in
the figure. Nothing scores it; the water plan line beside it carries the
state plan's need and strategies.

## Groundwater pumpage (TWDB water use survey estimates) — where groundwater was pumped

**Source.** TWDB's "Historical Groundwater Pumpage" report
(`SumFinal_Groundwater_Pumpage`, 1980 onward), a Microsoft ReportViewer
form with a Year dropdown and an export menu, no login or CAPTCHA.
`build_gw_pumpage.py --fetch` does per year what a browser does — opens
the report, selects the year, presses View Report and follows the viewer's
own Export → CSV link — pausing between years, and caches each CSV with a
manifest (bytes, sha256, rows, fetch time, the report's own execution
time). `--build` writes `data/water/gw_pumpage.json`: county → aquifer →
year → [municipal, manufacturing, mining, steam-electric, irrigation,
livestock] in acre-feet, all-zero rows dropped, county spellings
canonicalised to the boundary file's. A year whose export holds
no rows twice (1981, 1982 and 1983 at the report on 2026-09-16) is
recorded in the manifest as empty at the source, not stored as zero.

**What a parcel gets.** The `groundwater_pumpage` line, read at render
time from the county and the parcel's aquifer names: "groundwater
pumpage, Bastrop County: TWDB estimates 2024 pumping at … acre-ft from 4
aquifers — Carrizo-Wilcox … acre-ft (municipal …, irrigation …) [mapped
here]; Sparta …; Queen City …; … · the Carrizo-Wilcox row peaked at …
acre-ft in 2011; 1980: … acre-ft, 2000: … acre-ft (TWDB water use survey
groundwater pumpage estimates 1980–2024, report run 2026-09-16, read
2026-09-16) — TWDB's estimate of where groundwater was pumped in the
county that year, refreshed periodically; not where it was used, not a
permit, not what remains in the aquifer, and not this parcel's
entitlement". The mapped aquifer's row gets its category split and its
history; other aquifers get their totals. The parcel's aquifer names
(`Carrizo`, `Edwards`, `Edwards-Trinity`, `Hueco Bolson`, `Pecos Valley`)
are matched to the report's (`CARRIZO-WILCOX`, `EDWARDS-BFZ`,
`EDWARDS-TRINITY-PLATEAU`, `HUECO-MESILLA BOLSON`, `PECOS`) by an explicit
alias table; no other match is attempted.

**What it is not.** Pumpage is located where TWDB estimates water was
pumped from the aquifer; the water-use line beside it is located where
water was used, and the two differ wherever water is moved or sold. The
figures are survey responses plus TWDB's estimates for irrigation,
livestock, mining and non-respondents, refreshed periodically, so a
year's figure can change between report runs (the manifest keeps the run
time). A county's pumping is not a permit, not the aquifer's remaining
storage, not a district's cap, and not what a parcel may pump. Nothing
scores it.

### Where that water came from

**Source.** The Water Use Survey's county report with reuse
(`SumFinal_CountyReportWithReuse`), pulled a year at a time through the
same report viewer as the pumpage series — a Year dropdown, View Report,
the viewer's own Export → CSV, no login or CAPTCHA.
`build_water_use_sources.py` caches each year and writes
`data/water/water_use_sources.json`: per county and year the population
the survey counted, and each category's total split into groundwater,
surface water and reuse, 2000 through 2024.

**Reconciliation.** The report repeats the statewide totals on every row
(the columns suffixed "1"). Those are never read as county values; the
build sums the 254 counties and compares. Every year and every category
reconciles exactly, and the population difference is reported rather
than hidden, so a future refresh that drifts will show it.

**What a parcel gets.** A clause on the county water-use line: "; in
2024 that water came 20% groundwater, 79% surface water, 1% reuse (8,174
acre-ft) — municipal mostly surface water; manufacturing mostly surface
water; the survey counted 5,009,302 people in the county (TWDB water use
survey county report with reuse) — where the water came from, not a
permit, and reuse is water used again after treatment, not a new supply".

**What it is not.** A source split is where a county's reported water
came from in a year, survey responses and TWDB's estimates for
non-respondents together. It is not a permit, not an entitlement, and
not a statement that the same source is available to this parcel. Reuse
in particular is water used again after treatment: counting it as new
supply would double-count the water it came from. Nothing scores it.

## Subsidence rate history — the same monument, five-year windows that overlap

**What was added.** The two districts publish more than the current
window. `build_subsidence.py` now takes 2016–2020, 2017–2021, 2018–2022,
2019–2023 and 2020–2024 for Harris-Galveston, and 2020–2024 and
2021–2025 for Fort Bend — whose monuments the HGSD layer does not carry
at all. **250 monuments, 1,157 readings.** The subsidence line reports
them after the current rate.

**Three things the source makes easy to get wrong, and what was done.**

*The window is not in the data.* Every one of these layers carries
`StartYr`, `EndYr` and `History`, and they are the **monument's period of
record**: the 2017–2021 layer gives ADKS `StartYr` 1993.5 and `EndYr`
2022.0, twenty-eight years, for a five-year rate. 994 of the 1,157
readings carry a record longer than six years. The window is taken from
the district's own layer and column names and from nowhere else, and a
test pins that.

*The windows are not independent.* They slide by one year and overlap by
four — repeated fits over one continuing series. Five of them trending
together is one observation seen five times, not five confirmations. The
line says so and they are never averaged.

*The source disagrees with itself about one window.* The layer named
`AGOL_SubsRate18_22` has its rate in a column called `Rate1721`. Neither
name is documented elsewhere, so neither is treated as authoritative:
the reading carries the layer's window marked **disputed**, the column's
implied window is recorded beside it, and the site line says in words
that the district's layer and its own column disagree about which years
those are. The check that found it is automatic and compares the two
names on every window, so a future vintage carrying the same slip is
caught too. It also produced a false positive on its first run — it read
`Rate2025` as a 2020–2025 span when 2025 is the window's end year — and
the rule now treats a plausible four-digit calendar year as one year
rather than two.

The sign convention is no better documented for these windows than for
the current one, and rates of both signs appear in every window. The raw
values are kept as published.

## Regional water authorities, and cumulative contours

**Water authorities.** The district maps seven regional water
authorities (45 polygon parts). The layer carries `Authority`, `NAME` and
an `ACRE` column that is zero on every row as published. **There is no
fee, rate or charge column in it.** So it answers which authority covers
a place and not what that authority charges to pump; the charge is in the
authority's own rate order, which is a different document and has not
been read here.

**Cumulative contours.** The layer the district calls `Sub_06_2k` holds
21 contour lines with a bare `CONTOUR` number from 1 to 10 and **no unit
column, no period and no datum** anywhere the build can read. The values
are stored exactly as published and are not called feet or centimetres
here. A rate and a cumulative total are different quantities and are
never mixed. And open contour lines are not a surface: which band holds a
point cannot be read off them, so nothing parcel-facing uses this and no
geometry is kept beyond the count of parts and vertices.

## Per-entity pumpage — acquired in full, attached to nothing

**Source.** TWDB Water Use Survey report `SumFinal_CountyPumpage`, one
county at a time through the same public report viewer as the county
pumpage report, exported as the viewer's own CSV. 254 of 254 counties,
185,261 rows, 2000 through 2024, in `data/water/entity_pumpage.json`.
Each row is an entity's reported groundwater pumping in a county in a
year: the aquifer, whether it was self-supplied or purchased, the seller
where one is named, the well count where one is given, and the volume.

**Why nothing on a parcel reads it.** Rows are keyed by TWDB's
`SurveyNo`, the Water Use Survey's own identifier for a surveyed entity.
A SurveyNo is not a TCEQ public water system number — different agency,
different registry — and no authoritative crosswalk between the two is in
hand. Thirty-four of them were tested against the PWS ids already held,
with and without the `TX` prefix: none matched. Attaching these volumes
to a water system by entity name would be a name match, and a name match
is not a join. So the store carries `pws_linkage: unresolved`, and a
test asserts that no site line, lead export or portal section reads it
while that is true. The dataset is worth having under its own identifier
now; the link is a separate piece of work with a separate standard of
proof.

**What established the unit.** The report labels the column `Pumpage` and
states no unit anywhere on the page or in the export. Summing the entity
gallons by county, year, aquifer and category and dividing by 325,851
gallons per acre-foot reproduces the county pumpage store's published
acre-feet on 53,541 of 53,628 comparable cells, to the acre-foot. That is
what the unit rests on — a measurement, not a guess — and `--check` runs
it again on demand and writes the result into the store.

**What the 87 disagreements are.** Every one is irrigation; every one has
the county report higher than the sum of the entities; they cluster in
Jeff Davis, Madison, Gonzales, Presidio, Upton, Dallas and El Paso. That
is TWDB's own two reports disagreeing about irrigation in those counties,
and neither is adjusted here to make them agree. All 87 are listed in the
store.

**What a row does not say.** 60,372 rows carry SurveyNo `0000000`, which
the source itself names `NON-SURVEYED ESTIMATE` — TWDB's estimate for
pumping it did not survey. They are kept, flagged, and never counted as a
surveyed entity. A well count of zero is the source's own zero, not a
finding that there are no wells, and a blank is stored as null rather
than as zero. Pumpage is located where the water was pumped, not where it
was used or sold. It is not a permit, not a right, not what remains in
the aquifer, and never a parcel's entitlement.

**What the grain is.** One row as the report exports it, in source order.
The exported columns do not uniquely identify a row: rows sharing all
eight dimension values while reporting different volumes occur in the
source, so the report is summarising a finer record it does not export.
No unique key is invented here to paper over that.

## District board orders — whether you can apply at all, not how much

**Source.** Each district's own published resolution. The first entry is the
Barton Springs/Edwards Aquifer Conservation District's **Resolution and Order
No. 091026-01**, adopted 10 September 2026 and noticed 17 September 2026
(`data/water/district_orders.json`).

**The gap this closed.** `district_rules.yaml` holds what a district's rules
say. It cannot hold what a board is doing between rulemakings, and the two have
different lifetimes. A buyer sizing a well against BSEACD's per-acre machinery
would read rules that are entirely open while the District is not accepting the
application at all. A production limit answers *how much*; an order like this
answers *can I even apply*, and the second question can be closed while the
first still reads open.

**The document was a scan and OCR was the tool, not a blocker.** The resolution
is seven pages of bitonal CCITT image at 300 dpi with no text layer —
`pdftotext` returns only the Docusign envelope id. Pages were rendered at 300
dpi and read with tesseract. Page 7, which carries the termination clause,
returned nothing at `--psm 6`; re-read at `--psm 3` and `--psm 4` it came back
cleanly and the two modes agreed. Every provision recorded was read from the
rendered pages. The notice page says only that a resolution was adopted, and on
its own would have supported none of it.

**What the order does.** The Board delays the District's acceptance and
processing of covered applications: the General Manager may not accept for
filing, file, docket, review for administrative completeness or otherwise
process one, and only the Board may accept one. A covered application is not
deemed filed or administratively complete for any purpose, the Section 36.114
Texas Water Code deadlines are not triggered, no right vests, and the
application and any fee tendered are returned.

**Covered**, in any management zone: a Well Drilling Authorization for a new
nonexempt well; a new Production Permit; an amendment to increase authorized
annual production; a Limited Production Permit under Rule 3-1.20.B; and an
application proposing a new Test Well under Rule 3-1.20.D.

**Not covered**, and this is the half a buyer acts on: exempt-well registrations
and authorizations, renewals, change of ownership, replacement wells that do not
increase production, amendments that do not increase production, plugging,
aquifer tests on existing wells or on wells authorized before the effective
date, applications relating solely to the **Saline Edwards Management Zone**,
anything not proposing new production or a new well, and anything
administratively complete before the effective date.

**It terminates on its own**, automatically and without further Board action, on
the earliest of the effective date of the Pending Amendments; the sixtieth
consecutive day on which the District is in neither Stage 3 Exceptional Drought
nor a Stage 4 Emergency Response Period; or **11 December 2026**. No renewal
occurs by operation of law.

**Status is as read, never as of today.** Two of those three conditions produce
no publication when they fire, so the clause names the test and the read date
and gives the outside date rather than asserting a present state. It is recorded
IN FORCE as read on 18 September 2026.

**It is not a rule and it is not in the rulebook.** The order says so itself —
it "does not adopt a new rule, but implements existing District Rules" 3-1.4(E),
3-1.6(A)(12) and 3-7.7(F). A test asserts the order number never appears in
`district_rules.yaml`, because merging it would leave an expired order sitting
among standing rules after it lapsed.

**And it moves none of the three quantities.** Authorized production, reported
pumping and modelled planning volumes come from different processes. Suspending
the *issuing* of authorizations changes none of them; it changes whether a new
one can be obtained. The Pending Amendments behind it — Historical and
Conditional Trinity Production Permits, the latter limited per acre of
contiguous controlled acreage — are recorded as **proposed and not adopted**,
and nothing from them is encoded as a rule.

**Re-read on 11 November 2026: the order ended on 16 October.** The store's
sixty days were nearly up. The District's notices since 18 September were read
from its own site. On 19 October it posted that the Board had "adopted
Resolution No. 101626, approving amendments to the District’s Rules and
Bylaws". That resolution is another scan, nine pages, read the same way. Its
paragraph 4: "The attached amendments to the Rules take effect upon their
adoption on October 16, 2026." The order's first termination test is the
effective date of the Pending Amendments, so the order ended that day, by its
own terms and with no notice saying that it had: the case the rule above was
written for. The order itself was fetched again, the same file by its hash, and
its paragraph 7 re-read.

**An ended order says so.** The clause had no way to: it printed "Status IN
FORCE as read on" for every order in the store. An entry now carries `ended`
and `ended_by` once a later document shows that a termination test was met,
with that document's address, its hash and how it was read. The clause then
speaks in the past tense: the day and the test that ended the order, what it
kept the District from accepting while it ran, what is in force in its place,
and the day the ending was read. The order stays in the store, since a reader
who met it in September should learn that it is over.

**And the rulebook changed under it.** The amendments are now the District's
rules, so its entry in `district_rules.yaml` was re-read from the Rules &
Bylaws Volume 1 effective 16 October 2026, which carries a text layer. The
entry had said the rules set no per-acre figure. They now set one for the
Trinity zones: a new Trinity production permit, a Conditional Trinity
Production Permit, is limited to a production allowable per acre of contiguous
controlled acreage, initially 10,000 gallons per acre a year in each of the
Middle and Lower Trinity Management Zones and 5,000 in the Upper (Rule
3-1.24.2(C)), less what other permits and exempt wells tied to the same acreage
already take. The rule says the figure is expected to fall, and that "no
permittee acquires a vested right in the initial amount". The store keeps it in
acre-feet, 0.03069 and 0.01534, and in the rule's own gallons. The Freshwater
Edwards zones keep their aggregate ceiling of 16.0 cfs and have no per-acre
figure.

**Three more things the entry had wrong or had not read.** A new well is exempt
only when it cannot produce more than 10,000 gallons a day and stands on a
tract over 10 acres, not at the statute's 25,000 (Rule 3-1.3(B)). A Transport
Permit is needed before water from a well in the District leaves it (Rule
3-1.3.1). And a well in a Trinity zone stands at least 100 feet from a property
line and 200 from another well, farther where its drawdown at the line would
pass five percent (Rule 3-1.12(I)). Every passage the entry quotes was held to
the document's own text before it went in.

**What the water read says of it.** For a tract in the District it names the
permit the cap is on, gives the three Trinity figures with the rule's gallons
beside them, and says the Freshwater Edwards zones are outside the cap. The
directory of authorities and its table give the District's rules as VERIFIED.

**Not read.** Volume 2 of the Rules, the Well Construction Standards, amended
by the same resolution. The District's fee schedule for fiscal year 2027,
effective 1 September 2026, which its governing-documents page links: the fee
store carries the FY25 schedule, read 2026-09-30. The District's drought stage,
which the order's second test turned on and its first made moot. And no other
district's site was searched for an order: this store holds the orders found,
and a board's order between rulemakings has no feed.

### A second order, found in another crawler's record (2026-12-13)

**How it was found.** Not by a search for orders. The fee-document locator
keeps the link text of each page it follows, and at its look of 2026-11-11 four
districts' sites each had a page named "Temporary Moratorium": Calhoun County,
Refugio, Texana and Victoria County GCDs, whose sites are built alike and
whose fee schedules of October 2024 are word for word the same.
Nobody had read the pages as orders. A search of the fee locator's, the rules
crawler's and the management-plan stores for "moratorium", "suspension",
"interim" and "emergency order" finds these four and Bee GCD, and no other.
That is a search of what three crawlers happened to see, not of every
district's site.

**Refugio GCD's order.** Resolution and Order No. RES-20260615-01, "declaring
a temporary moratorium on processing applications for and consideration of
high-capacity and deep-saline production permits", passed, approved and
effective on 15 June 2026. The Board directs the District, through its general
manager, "to cease all activities related to accepting and processing new
applications for any high-capacity or deep-saline production permits" and "to
suspend and postpone all deadlines and requirements related to applications
for new high-capacity or deep-saline production permits during this temporary
moratorium". It says the moratorium "only applies to new applications for
high-capacity and deep-saline production permits".

**The two classes are the District's own.** Its Rules adopted 21 October 2024
define them (Rule 1.1): high-capacity non-historic use is production for
non-exempt use whose cumulative authorized rate is 500 gallons per minute or
more, or whose cumulative authorized amount is 250 acre-feet a year or more;
deep-saline non-historic use produces from a zone of saline groundwater at
least 1,300 feet below ground surface. The definitions were read from the
rules' own text, the bytes `district_rules.yaml` was read from.

**Its expiry.** In force from adoption through 31 January 2027, "or until
final adoption of amendments to the Rules are approved by the Board, whichever
occurs earlier". On 19 October 2026 the Board closed its rulemaking hearings
and had notice posted of a hearing for 10 December 2026 to consider adopting
the 2026 Proposed Rules. As read on 2026-12-13 the District's site still posts
the order and lists no rules later than those of October 2024, so the store
records it IN FORCE AS READ, with both tests and the outside date. Whether the
Board adopted the amendments on 10 December is not on its site.

**How the document was read.** A 2-page scan with no text layer, and no OCR
engine on the machine. Page 1 and the part of page 2 above the signatures were
rendered at 120 dpi and read by eye. The signature block was not rendered: an
order's signatures name people, and nothing of them is kept.

**The three sister districts.** Their rules pages say each Board adopted
revised Rules this December: Victoria County GCD on the 1st, Texana GCD on the
8th and Calhoun County GCD on the 9th, each page saying the rules adopted in
October 2024 "have been superseded". By the test Refugio's order carries, that
adoption would have ended a moratorium of the same kind, and Calhoun County's
moratorium page answers 404. Their orders were never read and are not
recorded: an order is recorded from its document.

**What that means for the rules store.** The three districts' entries in
`district_rules.yaml` were read from the superseded rules. Their oilfield
clauses now say so before any answer, with the day the revised rules were
adopted, and that the revised rules are not yet read here. The entries are
NOT yet re-read against the revised rules. A first look at Victoria County's
and Texana's, which are text, finds each limit the entries hold still in them,
reworded: half an acre-foot a year per contiguous acre (Rule 6.1.1(2), and now
also a limit on all of a tract's permits together), three-quarters for each
well of a well system, 100 gallons per minute per contiguous acre and one
gallon per minute per foot of separation. A comparison of Victoria County's
rules of 2024 and 2026, word by word without regard to capital letters, finds
a little under a fifth of the words changed, most of it in the special
policies for high-capacity and deep-saline permits: conditions on drawdown at
a tract's boundary are taken out, and protective limits of drawdown and of
salinity change are put in, with curtailment by order of the Board. A first
search for the words "one-half acre-foot" had missed them, the revised rules
writing "one-half acre-feet" across a line break, and the record was corrected
before it was pushed. Reading the revised rules into the entries is the next
work on this store.

**Bee GCD.** The fee locator's look of 2026-09-17 followed a link named
"Moratorium Resolution" on the District's application-forms page. The
District's site reset the connection on 2026-11-11 and again on 2026-12-13, so
the resolution is unread and nothing of it is recorded. A person with a
browser can read it there.

## Drought exposure — how often it is dry here, not whether it is dry now

**Source.** The same US Drought Monitor county-statistics service that already
backed the current-status line, requested a calendar year at a time and cached
under `data/water/raw/usdm_history/` (~32 MB, not committed).
254 counties x 1,394 weekly maps,
2000–2026.

**The gap this closed.** `drought.json` keeps the latest map and the twelve
before it, which answers "is this county dry now and is it deepening". That is
the wrong time-scale for someone deciding whether to hold a tract for twenty
years, and the rest of a quarter-century of weekly maps was being discarded a
quarter at a time.

**The rule is deliberately the one already in use** — a county counts as being
at a level on a week when that level *or worse* covers at least half its area,
read off the service's cumulative statistics. A different rule here would put
two incomparable numbers in one sentence on the same line. A test does not take
that on trust from the prose: it re-derives the current-status store's answer
from the raw shares using this builder's threshold and requires agreement on
every one of the 254 counties.

**The caveat that matters most in Texas.** The record begins in 2000. Texas
water planning is built on the drought of record, which for most of the state
is the 1950s, and no 1950s week is here. A county whose worst week in this
store is 2011 has had its worst drought *since 2000* characterised, not its
worst drought. And every Texas county reached D4 at some point in this period,
so "has it ever been in exceptional drought" does not distinguish one county
from another at all — the **share of weeks** does, which is why the clause leads
with it.

**A share of past weeks is not a probability.** The figures are exposure over a
fixed past period. They are not the chance of drought next year and nothing here
is a climate projection. The last ten years are reported beside the whole record
so a reader can see the difference, and the clause says in so many words that
two shares are not a trend and no significance is claimed for the gap.

**Researched is not found**, and the county matrix keeps them apart: all
254 counties hold the record;
95 have actually spent a quarter of
it or more at severe drought or worse.

**Validation.** 130 of 254 counties first reached their deepest level in 2011,
the worst single-year drought in the state's modern record; Travis first reached
D4 in December 2008, the Central Texas drought of 2008–09. Presidio in the
Trans-Pecos carries 34% of weeks at D2 or worse against Harris's 10% on the
upper coast, and its longest unbroken severe spell is the 143 weeks running from
August 2023. The signal is the state's actual drought history.

**What it is not.** A weekly expert assessment of a county-sized area,
synthesising precipitation, soil moisture, streamflow, reservoir and impact
indicators. Not an instrument reading, not a measurement at any parcel, and it
says nothing about a particular well, right or reservoir.

## Streamflow trend — whether the river is carrying less than it used to

**Since 2026-10-31 (round 6, step 52)** the trend is fitted from the Statistics API's water-year means: 341 of 545
gauges over 1996–2026, 15 detectable (13 falling, 2 rising). The figures below are the 2026-09-18 build's, fitted from
the retired service's calendar-year means.

**Source.** The same USGS NWIS annual-statistics pull that already backed the
gauge's flow record (parameter 00060, annual mean of daily means by water
year). `build_gauges.py` was keeping the summary and discarding the series; it
now fits a trend from it, refitted **from the cached request batches under
`data/water/raw/usgs/stat/`, so nothing was downloaded again**.
345 of the 549 gauges with a flow record
hold enough of the common window 1995–2025
to fit one.

**The method is not the one used for groundwater, on purpose.** Annual mean
discharge is heavily right-skewed: two flood years carry the mean and a
least-squares line then chases them, so an OLS slope on streamflow reports the
wet years rather than the river. Sen's slope — the median of every pairwise
slope — gives the magnitude, and the Mann-Kendall S statistic asks whether a
monotonic direction exists at all. Groundwater depth is fitted with OLS
deliberately, because that rule has to stay identical to the one `gwdb_bulk`
applies at the parcel and a test fails if the two drift apart. Streamflow had
no prior rule to match, so it got the right one.

**Direction and magnitude are different questions.** A gauge can carry a steep
Sen slope and no direction the test can see, which means its record is noisy,
not that its river is falling. The clause reports both and says which is which.

**The multiple-testing correction is the load-bearing part.**
345 gauges tested at p < 0.05 would hand back about
17 "trending" rivers out of noise alone.
p-values are Benjamini-Hochberg corrected across every gauge at once and only
q < 0.05 is called detectable, which leaves 19:
17 falling and 2 rising. The declines are
where Texas hydrology would put them — the Pedernales near Johnson City, the
Guadalupe above Kerrville, the Sabinal, the Medina near Macdona, the Colorado
at Bastrop.

**Two guards the data forced.** A slope as a percent of the gauge's own median
is withheld below 10 cfs: the Colorado at Robert Lee runs
about 1 cfs inside the window, and −0.43 cfs/yr off that is −49%/yr —
arithmetically true and completely misleading. And
11 sites whose NAME names a canal, ditch, diversion,
flume, aqueduct, wasteway or siphon are flagged, because what runs through a
conveyance is an operator's decision rather than a basin's hydrology. The flag
is stated to be name-based: USGS publishes no structure class here, so it is a
prompt to check what the gauge measures, not an assertion about it.

**Regulation is not distinguished at all.** USGS's site file carries no
regulation flag and none is inferred. A gauge below a reservoir looks exactly
like a free-flowing one in this store, and a trend there is a change in how the
reservoir is operated. Every rendered clause says so rather than leaving the
reader to assume the river was measured.

**What it is not.** The trend is in the annual mean of daily means. A river can
lose mean flow and hold its base flow, or the reverse; the day-of-year low-flow
statistics in `flow_stats.json` answer that separately and sit beside this
clause rather than inside it. And what runs past a gauge is already
appropriated to the rights TCEQ lists — what an applicant could divert is a
Water Availability Model question this store does not answer.

## The four layers that reached nobody

**What happened.** The gap inventory measures which stores any render module
actually opens, and found five layers acquired, parsed, counted in the county
coverage matrix, and read by no reader at all: desalination plants, the
rate-regulated utilities, the water districts, and the two GAM property stores.
The matrix credited numbers nobody could see. `waterinfra.py` now reads four of
them at render time; the fifth is the raw grid, which reaches readers through
the county roll-up it was built into, and that link is declared and verified
rather than assumed.

**And each one is a different KIND of thing**, which is the whole difficulty —
they all sound like "water infrastructure" and none of them means what the next
one means:

| layer | what it says | what it does NOT say |
|---|---|---|
| 2,765 water districts, 1,990 active (179 counties) | somebody may already have built water or wastewater infrastructure in this county — MUDs, WCIDs, supply corporations, irrigation districts, beside the GCDs the groundwater line names | that any of them serves this tract, or has capacity to. A boundary is not a service commitment |
| 879 rate-regulated utilities (131 counties) | who sets and approves the tariff — the PUC rate-regulates investor-owned utilities | who can serve, or at what volume. A municipal or district system in the same county sets its own rates and is simply absent here, which is not "none" |
| 59 desalination plants, 52 operating (43 counties) | brackish supply is being developed in this region, with the plant's source water, process, rating as published and raw-water TDS | that a drop of it is available to this parcel. It is somebody else's plant, treating somebody else's water, under somebody else's contract |
| modelled hydraulic conductivity and thickness (252 counties) | which order of magnitude of well performance the region is in | anything about this parcel. It is a MODEL INPUT — the value TWDB's calibrated model was *given* so it would reproduce measured levels, over cells hundreds of metres across. Not a measurement, not a well's yield, not a specific capacity, not a permitted volume |

**Where TWDB publishes no file, the line says so.** El Paso and Presidio carry
no modelled properties because TWDB releases a grid for the models covering
them and no properties archive. That is an absent published file, not a finding
about the rock, and the clause says which of the two it is rather than going
silent — a silence would read as "nothing here".

**Two of the county lines now carry them**: the water-system line gains the
districts, the rate-regulated utilities and the nearest plant *whether or not*
the centroid falls inside a mapped service area, because a tract outside every
boundary is exactly the one whose reader needs to know a municipal utility
district already operates in the county. The groundwater-model line, which
previously said only that a calibrated model *exists*, now quotes a number out
of one.

## Well chemistry — the rest of the panel, including the two constituents most often measured

**Source.** The `WaterQuality` tables of the TWDB Groundwater Database.
`build_gwdb_chemistry.py` writes `data/water/gwdb_chemistry.json`: a
chemistry panel for each of **58,079 wells**, keyed by state well number and
read at render time by `gwdbchem.py` off `parcel.gw_quality_well`, the well
the parcel pass already chose and stamped.

**The gap this closed.** The parcel pass stamps seven analytes — TDS,
chloride, nitrate, arsenic, fluoride, uranium, radium. Two of the
constituents a buyer actually asks about were not among them, and they are
the two TWDB measures **more than any other in the whole database**:

| constituent | results | wells | why it matters |
|---|---|---|---|
| hardness | 110,437 | 54,660 | whether a supply needs softening before a cooling tower or boiler will take it |
| sulfate | 83,622 | 56,358 | a 250 mg/L secondary standard; bitter taste and a laxative effect |

Alongside them the panel now carries specific conductance (48,391 wells —
TWDB records it more widely than TDS itself), sodium, the sodium adsorption
ratio (50,986 wells, which is what decides whether water can be used on
crops at all), boron, iron, pH and alkalinity.

**A censored result is never printed as a number, and this is most of the
evidence rather than an edge case.** 479,361 results in the store carry
TWDB's `<` flag: the laboratory did not find the analyte and is reporting
the smallest amount it could have found. Arsenic is the sharp case — 18,099
of its 27,243 results are censored, so two thirds of everything GWDB knows
about arsenic is "not above the reporting limit". Those are stored as
`{"lt": true, "limit": N}` with **no value key at all**, so nothing
downstream can average, rank or print them as measurements by accident, and
the line reads "arsenic not found above a reporting limit of 2 µg/L". It is
never written as 2, and it is never written as 0: a non-detect at a 10 µg/L
limit is not the same evidence as a non-detect at 1 µg/L, and neither is a
measured zero. A third state exists for results reported absent with no limit
stated at all, and it is kept separate from both.

That paragraph used to end "neither is a measured zero, **which does not occur
here**". That was wrong, and it was wrong when it was written: **54,955 records
carry a measured value of exactly zero**. Most are carbonate (50,985), where
zero is ordinary chemistry rather than an oddity — below about pH 8.3 the
carbonate ion is essentially absent — but nitrate (1,939), sulfate (412), iron
(332) and manganese (328) have them too. The store always distinguished the two
by structure, since a measured zero is a `v` of 0 and a non-detect has no `v` at
all; it was the prose that denied it. The clause now marks one explicitly, as
"a measured zero, not a non-detect".

### The second tier: the other constituents

The panel above is fourteen analytes built from twenty-nine parameter codes.
The database holds **688 parameters**, and 1,629,919 results across 659 of them
at 57,627 wells reached no reader at all — nothing on the page let a reader
learn that the well in front of them had also been sampled for selenium, or
barium, or silica. Nineteen more analytes from thirty-two more codes are now
carried, grouped by the question they answer:

| group | analytes | what it decides |
|---|---|---|
| the rest of the major-ion analysis | calcium, magnesium, potassium, bicarbonate, carbonate | what the water *is*, and what will scale |
| treatment and industrial use | silica, strontium, lithium, temperature | silica fouls reverse-osmosis membranes and concentrates in cooling towers, which is often the binding constraint on serving a cooling load |
| health-based limits not already carried | barium, selenium, chromium, manganese, nitrite, ammonia, lead, copper, vanadium | most are non-detects at most wells, and *that* is the finding |
| irrigation | percent sodium | beside the sodium adsorption ratio already carried |

They run through the **same** aggregation and the **same** compaction as the
first tier, so the censored-result discipline above applies to them without
being restated. After both tiers each well still says how many *other*
constituents TWDB holds for it, so the list cannot be mistaken for the sample.

**Residual sodium carbonate is deliberately excluded** even though 98,438
results on 51,745 wells make it one of the most-measured parameters in the
database. All 98,913 of its rows carry an empty unit string and the parameter
dictionary states no unit for it either. It is conventionally meq/L — but a
convention is not the source, and an irrigation figure whose unit we supplied
ourselves could not support a decision. It is counted among the other
constituents instead, so the well still says it was measured.

**`parameters.json` became a control rather than a display.** The database
publishes its own dictionary of all 688 codes, with the description, the units
and the row count for each; until now nothing read it, which the gap inventory
recorded as a rendering gap. The build now **refuses** if a code it names is
absent from that dictionary — so a typo in a parameter code cannot quietly
select nothing and read as "the analyte was never measured" — and **refuses**
if any unit string the parse carries for a code is one the dictionary does not
publish for it, which checks the parse against the source's own summary of
itself. The agency's description and units travel into the store beside our
labels.

**An action level is not an MCL.** Lead's 15 µg/L and copper's 1,300 µg/L come
from the Lead and Copper Rule: they are measured at a consumer's tap, after
treatment and after the water has stood in a building's own plumbing, and a
system exceeds one when more than a tenth of its sampled taps are above it. A
raw sample from a well in the ground is not that measurement and cannot exceed
that level, so it is offered as context for treatment and never listed as an
exceedance. Fixing this exposed a related defect: the exceedance code took the
*threshold* from one standard and the *wording* from the analyte's kind, so
copper — which has both a secondary standard of 1,000 and an action level —
would have had its taste-and-staining threshold announced as a "primary MCL
(health-based)". Threshold and description now travel together.

**Where the source disagrees with itself, both numbers are printed.** Well
0764914's barium runs 268–453 µg/L across fifteen samples and its most recent
row — the one the "latest informative result" rule selects — reads 0.4655. That
looks like milligrams recorded in a microgram column, since 0.4655 mg/L is
465.5 µg/L and lands exactly where the series sits. But "looks like" is not a
measurement, and multiplying somebody's published number by a thousand because
it would then look right is inventing data. **379 records** carry the flag,
concentrated in the trace metals where that slip is the obvious explanation
(lithium, strontium, boron, iron, lead). The published value is kept exactly as
TWDB gives it, the well's own median is printed beside it, and the clause says
the two disagree. A flagged value is also never reported as exceeding a
standard: "above the limit" asserted off a number the well's own other samples
deny would be the worst kind of false finding.

**Some published reporting limits are implausibly small** — 6,239 of the
395,245 censored µg/L rows state a limit below 0.01 µg/L. They are printed as
the limits they are, at full precision. The formatter used to round every value
below 1 to two decimals, which turned a copper result of 0.0021 µg/L into "0"
and a chromium reporting limit of 0.0004 into "a reporting limit of 0" — a
trace measurement reading as an absolute absence, produced by the page's own
formatter rather than by its data.

**Only a measured value can exceed a standard.** A reporting limit sitting
above a standard means the laboratory could not have seen an exceedance, not
that there was one, so the exceedance test reads `v` and never `limit`.
Primary MCLs (health-based, enforceable on a public system) and secondary
standards (taste, odour, staining, appliances, not enforceable) are named
apart wherever one is quoted, and hardness has neither — its classes are a
USGS naming convention and the clause says so in those words. None of these
applies to a private well by law in any case.

**Why a store and not parcel fields.** `gwdb_bulk` had already chosen the
nearest quality well and stamped its number. Fourteen more analytes across
twelve million parcels would have cost hundreds of megabytes and a statewide
re-stamp of the intake chain to deliver what a 25 MB lookup delivers for
nothing. Written naively the store was 100 MB and almost all of it was
repetition — most wells were sampled once, so every analyte repeated the
same date and aquifer — so the well carries the date and aquifer its panel
agrees on and an analyte states one only where it disagrees. The censored
keys are never touched by that compaction, because compaction must not be
able to turn a limit into a measurement.

**And it is one well.** Every panel belongs to the numbered well TWDB
sampled, on the dates given, in the aquifer named. It is not a test of any
parcel, and a sample from a well down the road is evidence about the
aquifer's character, never a result for the property being looked at. The
line says so.

## Aquifer condition — what the county's observation wells measured the level doing

**Source.** The `WaterLevels` table of the TWDB Groundwater Database,
joined to the well inventory for county and aquifer.
`build_gw_levels_county.py` writes `data/water/gw_levels_county.json`:
2,186,929 of the store's 2,387,050
measurements are usable — TWDB marks the row Publishable, does not
annotate it as questionable, and it carries both a depth and a date —
and 9,618 wells earn a fitted slope over
1996–2026.

**The gap this closed.** `gwdb_bulk` already fits a trend at the well
nearest a parcel, and that well is often two miles away, in another
aquifer, or absent. Nothing answered the county-scale question, which has
an answer almost everywhere: across everything TWDB measures here, is the
level going down. The county coverage matrix made it worse by counting
`gwdb_wells` at 254 of 254 and saying nothing about levels, which reads as
complete statewide water-level coverage. It is not.
254 counties hold a usable level,
254 hold a well with enough history to
fit a trend, and 246
hold the 3 wells a median is quoted
from. The matrix carries them apart because the last of them is short of
the first, and a published median only ever comes off that last rung.

**A correction to what this section said before.** It reported 253 counties
with a usable level and named Parmer as the county holding 412 inventoried
wells and not one publishable measurement, calling that a real geographic
gap in TWDB's record. That was our defect, not TWDB's gap. `build_gwdb`
read the pipe-delimited download with the csv module's default quote
character, so an inch mark in a driller's free text opened a phantom quoted
field and the reader swallowed every following line until it met the next
quote — 142,952 water levels destroyed silently, almost all of them
Panhandle Ogallala, including every measurement Parmer had. The reader now
passes `quoting=csv.QUOTE_NONE`, which is the correct read of a file in
which all 5,694,082 lines split to exactly their header's field count, and
it raises rather than continuing if a line ever splits wider. Parmer holds
6,566 measurements on 256 wells back to 1953, 108 of them trendable, and
its Ogallala is falling at a median 1.55 ft/yr with 97 of 108 wells
agreeing. Twenty-five other counties were understated rather than emptied —
Castro read 62 measurements and holds 8,471, Lipscomb read 38 and holds
2,355. Five separate coverage measures did not catch this because all five
were computed from the same truncated parse; only reconciling the parsed
row count against the file's physical line count did.

**The quantity is depth below land surface.** A positive median means the
depth to water is growing, which means the level is falling, and the site
line says the direction in words rather than leaving a reader to infer it
from a sign. Water-level elevation is in the same table and is
deliberately never trended: elevation is depth subtracted from a land
surface that is itself derived, and 1,081,333 of the level rows carry
that surface "Interpolated From Topo Map" against 934,121 from a DEM.
Trending elevation would trend the topographic map's error along with the
water. Depth is what the tape measured.

**The comparison method, stated because county figures invite ranking.**
Each well is reduced to one annual median depth per calendar year first,
so a recorder logging hourly cannot outvote a well read once with a steel
tape. A well earns an ordinary-least-squares slope only from at least
5 annual medians spanning at least
10 years inside the one
30-year window — the same rule `gwdb_bulk`
applies at the parcel, so the county figure and the parcel figure are the
same kind of number, and a test fails if the two rules ever drift apart.
The county statistic is the median of WELL slopes, never a line fitted to
pooled measurements. Wells share the window but not identical periods
inside it, so every summary carries its earliest and latest fitted year.

**A median without agreement is not a trend.** Every summary carries the
middle half of its wells and the share that share the median's sign, and
the line refuses to call the figure a trend where the middle half straddle
zero. Travis is the case that made this necessary: its Edwards wells give
a median of +0.15 ft/yr with a middle half running −0.28 to +0.69, which
is a county whose karstic wells do different things, while its Trinity
wells give +2.25 ft/yr with all thirteen falling. One line, two findings,
and only one of them is a trend.

**What it is not.** Measured observation-well behaviour and nothing else:
not a permitted amount, not a desired future condition, not a modelled
available yield, not recharge, and not a statement of what a new well on
any tract would produce or for how long. A county median is not the
aquifer under a parcel.

## Well tests — what one well produced, and what kind of test said so

**Source.** `WellTest`, the one table in the TWDB Groundwater Database
that records production: test type, yield in gallons per minute,
drawdown in decimal feet below the static level and duration in decimal
hours, per TWDB's own column descriptions.
`build_gwdb_welltest.py` keeps every row into
`data/water/gwdb_welltest.json` — 7,749 tests at 7,291
wells.

**The defect this closed.** `gwdb_bulk` already stamped the nearest
tested well's latest yield on every parcel, and the site line rendered it
as "a pump test … yielded". The table says otherwise: only
2,270 of the rows are recorded as `Pump`. 1,227 are
`Jetted` and 266 `Bailer` — figures taken while the hole was
being made — 845 are `Estimated`, which are not
measurements at all, and 2,593 are `Unknown`. Calling all of
them pump tests overstated every one. The line now names the recorded
type, matching the four values the stamp carries — date, yield, drawdown
and duration — back to their own row in the same table. Where two rows
share all four and disagree on type, the type is left unsaid rather than
picked.

**The reported form.** The Yield column is free text. Most rows are a
plain number, 221 are written "30+", which is a
lower bound, 3 are written "170+-", which is
approximate, and 127 are bands like "15-20". Each is
kept as what it is and none becomes a midpoint presented as a
measurement. 11 rows whose yield is a
fraction, a slash or a word are dropped with their raw values recorded
('1/2', '1/4', '30/50', '95/100', '?', 'APP 100', 'CAVE', 'CAVE ?', 'N/A', 'undterm', 'unknown') rather than guessed
at, and 20 rows the source repeats exactly
are counted once.

**Specific capacity.** Yield divided by drawdown, gallons per minute per
foot, computed only where a `Pump` test reports both an exact yield and
a positive drawdown — 1,715 tests. The ratio
means nothing for a bailed hole or an estimate, so it is not computed
there. It is a single-point ratio from one test, not a transmissivity
and not a well efficiency.

**County distributions.** Pump tests with an exact yield only, published
per county and aquifer where at least five such tests exist;
94 counties qualify. The line uses one
only where no tested well was stamped near the parcel, so it is context
in the absence of evidence rather than an addition to it.

**What a parcel gets.** On the groundwater-evidence line: every test
recorded at the well the water-level evidence already cites, and the
stamped nearby yield with its recorded type named.

**What it is not.** A test yield is what one well produced during one
test of a stated type and length on a date. It is not a sustained rate,
not the aquifer's capacity, and not what a new well on another tract
would make. A county distribution is the spread of past test
observations, not a yield this tract would get. Nothing scores it.

## Land subsidence — the rule, the monument and the area's own pumping

The upper Texas coast sinks where groundwater is withdrawn, and two
districts regulate withdrawal because of it. Their layers answer three
different questions, and the store keeps the three apart.

**Source.** The Harris-Galveston Subsidence District's own ArcGIS Online
feature services, which also carry the Fort Bend district's layers.
Public, no key, no login. `build_subsidence.py` pulls five
regulatory-area polygons (HGSD Areas 1, 2 and 3; FBSD Areas A and B),
184 continuous GNSS monuments with an annual
subsidence rate for 2021–2025 in centimetres per year referenced to
GOM25, and HGSD's reported groundwater use per area in million gallons
per day, 1976 through 2025, into `data/water/subsidence.json`.

**What the build measures rather than assumes, and what it cannot.**
Four properties of the published data decide whether the store can be read
at all. Two are settled by geometry and two are not settled at all:

* *Ring structure — settled.* Area 1 is published in 46 rings. Testing
  every pair for edge crossings and for containment shows no crossings and
  one ring nested inside another, winding against its parent: a hole of
  about 210 by 180 metres. Even-odd ray casting excludes a hole and unions
  the parts, so it returns exactly the published extent. An earlier
  version of this check sampled a 0.005-degree grid and concluded there
  were no holes; the grid is about 550 metres across and never landed in
  a 210-metre hole. Sampling cannot prove a negative about geometry.
* *Area overlap — settled, and it is a shared boundary.* Pairs of areas do
  flag: their edges cross and each holds a few of the other's vertices.
  Measuring how far inside shows the deepest reach is 17 metres, which is
  digitising difference along an edge the two areas share, not an
  overlapping region. Within about 25 metres of such an edge the
  assignment is genuinely two-sided, and the line says so rather than
  picking a side.
* *The rate's sign — NOT documented.* The service's item description
  gives the unit (centimetres per year), the window (2021–2025) and the
  reference frame (GOM25), and calls the field an annual subsidence rate.
  It does not state a sign convention, and neither the layer metadata, the
  renderer nor the district's public subsidence pages do. On
  141 of the 150 monuments that have moved measurably the rate and the
  signed total displacement disagree in sign, against 9 that agree,
  which is consistent with a positive rate meaning downward movement. That
  is internal evidence, not the agency's statement, and the site line
  attributes the direction to the field's own name rather than to the
  district.
* *The letter classes — NOT documented.* In this snapshot the letters fall
  on non-overlapping bands of the signed rate at half-centimetre steps.
  The service documents nothing about them, so that is an observation
  about the values on hand and not a class definition. No site line uses
  the letter.

**Coverage.** Sampled on a 0.01-degree grid inside each county
boundary, 4286 of
4294 Harris points
and 2129 of
2133 Fort Bend
points fall in a published area. Galveston's share is lower
(976 of
2104) because
Area 1 follows land and the county boundary encloses Galveston Bay and
West Bay — water, not a gap in the rules.

**What a parcel gets.** A `subsidence` site line. Inside an area it
names the area as a rule about withdrawing groundwater, adds that area's
latest reported withdrawal as an area total, and then the nearest
monument's measured movement. Outside every area but within 2 km of one,
it says the centroid falls in no published area and how far it sits from
the nearest mapped edge, and refers the boundary question to the
district rather than guessing an area. Outside the districts entirely it
falls silent unless a monument lies within 10 miles, in which case it
reports the monument and says plainly that no district permit rule on
withdrawal follows from this layer.

**What it is not.** A regulatory area is a rule about pumping, never a
finding that the ground under a tract is sinking. A rate is one surveyed
monument's movement over a stated window — not this parcel's settlement,
not a foundation assessment and not a forecast. Reported use is what
permittees reported for a whole area by a deadline, which the district
revises as late reports arrive; it is never a tract's supply or
entitlement. Only three counties have a subsidence district, and silence
elsewhere is a statement about the districts, not about the ground.
Nothing scores it.

## State water plan (TWDB 2022) — the county's projected demand and need

`build_water_plan.py` reads the 2022 State Water Plan viewer's statewide
CSVs (3,340 water user group rows: demand, identified need, existing
supply by source and population for 2020–2070, each row already split by
county and region where a group spans them), sums them by county and
water-use type, keeps each county's three largest 2030 and 2070 needs by
group, and writes `data/water/water_plan.json`. `waterplan.py` reads the
parcel's county at render time and the `water_plan` site line reads
"state water plan: Travis County's water user groups project demand of …
acre-ft/yr in 2030 and … in 2070 against existing supply of … in 2030;
identified needs — demand beyond existing supply — of … in 2030
(municipal …) and … in 2070 (…); the largest 2070 needs by group: …
(TWDB 2022 State Water Plan, read 2026-09-16) — regional planning
projections for water user groups summed by county, not a permit, not
supply available to this parcel and not a finding about it; the
water-system and CCN lines say who serves here". A county with no
identified need is said as one whose groups project supply to meet
demand under the plan's drought-of-record assumptions. The 2027 plan's
draft tables sit beside these on the viewer and are not carried until
adopted. No score reads it.

## State water plan cycles (TWDB data summary workbooks) — 2027 beside 2022

`build_swp_workbook.py --cycle 2027` reads TWDB's 2027 State Water Plan
Data Summary Workbook (v1, "based on the 2026 Board-adopted Regional Water
Plans" in its own version sheet; the 2027 state plan itself is adopted
after the regional plans) and `--cycle 2022` the 2022 workbook (v4, the
plan as amended) into `data/water/swp_<cycle>.json`, one document per
cycle so a cycle is never mistaken for another: per county, population
and demand by decade (2030–2080) and use type, existing supply, need and
surplus, recommended strategy supply by decade and strategy type (the
alternatives kept apart), the largest strategies, the recommended
projects serving groups in the county with their capital cost and online
decade (a project serving several counties is listed under each without
splitting its cost), and the sources sited in the county with their
availability. Volumes are acre-feet per year and costs dollars, as the
workbook's column descriptions state and the meta records. `waterplan.py`
serves the cycle at render time and the `water_plan` line adds a 2027
clause after its 2022 sentence: "2027 cycle (workbook v1, First version…
based on the 2026 Board-adopted Regional Water Plans.): demand 314,373
acre-ft/yr in 2030 and 556,427 in 2080, identified need 5,133 and
163,755; recommended strategies would supply 51,328 in 2030 and 316,310
in 2080, led by Municipal conservation (92,702 in 2080)…; 73 recommended
projects serve groups in the county, capital cost $18,015,666,000,
largest … — the plan's estimates, not commitments". No score reads it.

## Watermaster areas (TCEQ) — how diversions are administered here

`build_watermaster.py` reads the Water Rights Viewer's four watermaster
areas (Rio Grande, South Texas, Concho, Brazos) and 56 final-determination
watersheds into `data/overlays/watermaster.geojson` and
`fd_watersheds.geojson` (simplified at the service to about 100 m).
`watermaster.py` looks the centroid up at render time and the
`watermaster` site line reads "surface-water administration: the centroid
in McLennan County lies in the Brazos Watermaster area, where TCEQ's
watermaster allocates, monitors and enforces diversions under the
existing rights; adjudication watershed Brazos III (TCEQ Water Rights
Viewer, read 2026-09-16) — how diversions are administered, not a right, a
permit or water attached to this parcel; the water-rights line names the
nearest mapped right and the rights line's terms are that holder's".
Outside the four areas the line says diversions are administered through
TCEQ's permitting without a watermaster. TCEQ maps the Rio Grande area as
a corridor along the river and its reservoirs (about a tenth of its
bounding box), so a parcel in a border county a few miles from the river
reads as outside it; the layer's answer is reported as the layer's. No
score reads it.

## Not yet built (in order)

1. Utility capacity figures (reported capacity, available capacity, tap
   availability and a will-serve commitment kept distinct). The water-system
   line now names the system whose mapped service area holds the centroid
   and its SDWIS inventory; TCEQ's per-system capacity fields (well or plant
   capacity, storage, maximum daily demand) sit in Drinking Water Watch one
   system at a time, with no bulk file found on 2026-09-16, so the utility's
   own statement remains the record to request.
2. Water Availability Model availability per control point from the
   basin WRAP runs TCEQ publishes (URLs recorded above), with the run's
   vintage and assumptions (the water-rights terms themselves are joined).
3. The DFC statements themselves (per GMA, aquifer and district), once a
   reading per layout is written and checked; TWDB's DFC pages
   (groundwater/dfc, read 2026-09-16) link no structured table, only the
   process documents, so the statements live in each GMA's resolution and
   explanatory report as prose; and GMA 5's MAG when TWDB publishes a
   readable summary (its GMA page lists none).
4. Remaining district rules, coastal and levee layers, tariffs,
   wastewater utilization, SSURGO water table (the soil pass drops the
   map-unit key on purpose — `soil_bulk.py` pops `parcel.soil_mukey` after
   the lookup because a 13-character key on 12 million records is 800 MB
   of disk for a column nothing read — so the water-table depth, flooding
   and ponding frequencies in NRCS's `muaggatt` table cannot be joined at
   render time; the change is for the pass to stamp those derived fields
   itself, which re-pulls every county's ratings cache (RATING_FIELDS) and
   so waits for the chain to be idle rather than being edited under it;
   Soil Data Access answered the tabular query on 2026-09-16:
   13,187 Texas map units, 2,352 with an annual minimum water-table depth,
   12,607 with a flooding-frequency class, all with a hydric share — a
   1 MB table to join by `mukey` once the pass writes the key), irrigation and county water use (TWDB's water-use
   survey reports are a script-driven application; no bulk file found on
   2026-09-15).

## The districts' own rules: located, read, and encoded one at a time

`build_district_rule_docs.py` sweeps every groundwater authority TWDB lists
and records the document each district's own site calls its rules —
discovery only, nothing downloaded. `fetch_district_rules.py` then reads
those documents: one download at a time with a pause into
`data/water/raw/district_rules/` (gitignored), `pdftotext -layout`, and a
regex per question that returns up to four candidate passages with the page
and the nearest numbered heading above them. Contents lines and defined
terms rank last rather than being dropped, because a definition is
sometimes exactly where a district states its cap — Panhandle GCD's
per-acre limit lives in one.

Encoding into `data/water/district_rules.yaml` is done by hand, a value at a
time, because the difference between a cap and a number that merely looks
like one is not something a pattern can see. Sterling County UWCD is the
case that proves it. Its rules state "greater than 3 acre-feet of water per
year per contiguous acreage owned or served will require additional
information", and then say, in the same paragraph, that "This 3 acre-feet
per contiguous acre owned or served metric is solely used for triggering the
provision of additional scientific data and is not intended to be considered
an indicator of the amount of water to be authorized or permitted. The
District does not approve permits solely based on contiguous acreage owned
or served." Any extractor keying on "3 acre-feet per contiguous acre" would
have recorded a 3 af/ac production cap for the district. What is recorded
instead is `production_limit_afy_per_acre: null`, status `NO_CAP`, and the
figure kept in `permit_threshold_afy_per_acre` with the district's own
sentence quoted beside it.

A per-acre quantity is the most consequential thing in these documents and
the easiest to miss. Districts write it at least four ways — "0.7
acre-feet/acre/year", "1 acre-foot per Contiguous Controlled Acre", "1/2
acre-foot per surface acre", "80,000 gallons per acre per year" — and the
first detector here, which wanted the figure touching the word "acre",
reported 6 documents with one where 20 have one. A fraction, a spelled-out
number, or an adjective between "per" and "acre" each defeated it. The
`per_acre_quantity` topic now matches all four shapes, and the count is in
the store. It is a count of documents that state some quantity per acre, not
of production caps: several of those figures are an application threshold, a
historic-use allocation or an irrigation entitlement attached to existing
rights, and which one a district's figure is has to be read. 15 of the 20
are not yet encoded.

Five authorities were encoded from this batch: Headwaters GCD (Rule 7.A.3,
80,000 gallons per acre per year outside the East Kerr Management Zone —
0.245 af/ac; 65,000 gal/ac inside it for wells and tracts dated after
15 June 2022), Cow Creek GCD (Rule 10.2.C, 0.7 af/ac/yr for all aquifers
combined, with lower per-aquifer ceilings of 0.1 to 0.7), Duval County GCD
(Rule 11.2.C, 2 af/ac/yr), Trinity Glen Rose GCD (Rule 6.5(a), 1.0 af/ac/yr
from the Trinity), and Sterling County UWCD as the `NO_CAP` case above. That
takes the store from 15 authorities to 20, and the statewide backlog in
`platform/docs/groundwater-districts.md` from 86 unresearched to 81.

A per-acre ceiling is not an entitlement, and where a district says so the
`not_an_entitlement` field carries its words: Headwaters' Rule 7.A.4,
"Operating Permits do not automatically receive the maximum allowed by the
Production Cap per acre per year"; Cow Creek's per-aquifer limits, each of
which "may be less than that amount".

A second batch of five followed, and between them they show that a per-acre
figure in a rules document can be at least four different things. Central
Texas GCD sets a different ceiling per aquifer — Rule 5.02(c)(2): 1
acre-foot per Contiguous Controlled Acre in the Ellenburger-San Saba, 1/2
elsewhere, 1/4 in the Northeast Burnet County Trinity management zone — and
makes it the LESSER of that figure and the Board's own determination, so
`production_limit_by_aquifer_afy_per_acre` carries the set while the scalar
records the case that applies most widely. Colorado County GCD has two
figures that are not comparable: Rule 3.5.7(b) caps an operating permit in
Management Zone 2 at one acre-foot per acre, while Rule 3.5.7(a) caps an
existing-and-historic-use permit in Management Zone 1 at a three-year
rolling average of 10.5 — ten times larger, and not a quantity a new
applicant may ask for, so it sits in `grandfathered_ceiling_afy_per_acre`
with that said. Brewster County GCD caps nothing per acre at all: § 5.102
holds aggregate production per aquifer to "the amount necessary to achieve
the DFC", which `aggregate_not_per_acre` records cannot be divided by
acreage to size a well. And Brazoria County GCD's § 6.11 says in terms that
"aggregate production within the district is not limited, except to the
extent necessary to ensure that the groundwater is put to a beneficial,
non-wasteful use" — with `not_unlimited` carrying the rest of that rule, that
the Board reserves the right to impose limits later and that all permits are
issued subject to them, so a null does not read as "as much as you like".

The Edwards Aquifer Authority is now encoded too, as the case it actually is
rather than the case its numbers resemble. Its rules state 1.0 and 2.0
acre-feet per acre, but neither is a production cap. § 711.94 says
"Irrigation use of groundwater from the Aquifer in the volume of two
acre-feet per irrigated acre is rebuttably presumed to constitute beneficial
use without waste" — a presumption about beneficial use. The 1.0 figure
allocates unrestricted irrigation groundwater across historically irrigated
land, distributing rights that already exist. And the EAA is not a Chapter 36
district with a per-acre permitting rule at all: it administers a statutorily
capped aquifer where new production is obtained by acquiring existing
permitted rights. So `production_limit_afy_per_acre` is null,
`not_a_district_cap` says why, and nothing is stated about how much a new
user could obtain, because that permit system has not been read here.

A third batch of four added a fifth kind. Kimble County GCD's Rule 3.204
makes two acre-feet per acre the point at which an application "shall be
accompanied by a hydrogeological report" — the same shape as Sterling's, and
recorded the same way. Pecan Valley GCD's Rule 8.1 is different again: above
one-half acre-foot per surface acre a permit "shall contain specific
monitoring and performance criteria", and the Board "may, if good cause is
shown, authorize increased groundwater production amounts". That is neither
a cap nor a quantity granted but the point at which conditions attach, so it
has its own field, `conditions_threshold_afy_per_acre`. Medina County GCD
allocates by aquifer under § 5.9 — two acre-feet per acre from the
Carrizo-Wilcox, one from the Trinity, one-half where none of the three named
aquifers is the source — and for the Leona Gravel sets no per-acre figure at
all, which `leona_gravel_note` says rather than borrowing one from a
neighbouring clause. Sutton County UWCD's Rule 7.2 caps a permit at the lower
of the well's tested capability and one acre-foot per acre, with a
historical-use exception that is an existing-use allowance rather than
something a new applicant may ask for.

Reading the next four stopped at the first one, because Calhoun County GCD's
document is not the district's rules. Its site posts "2026 Proposed Rules of
the District — Suggested Revisions", and its first page is an email carrying
one commenter's redlines on that draft. The per-acre figures inside it — one
half acre-foot per contiguous acre for a non-historic-use well system, among
others — are a proposal, and one outside party's edits to a proposal at that.
Encoding any of them would have recorded a suggestion as the district's law.
The crawler had marked the document `names_itself_rules` because "Proposed
Rules" contains the word.

So `looks_like_a_draft` and `draft_marks` now record the claim, read from the
document's title, its URL and the link that named it. Not from its body: the
first version of this check searched the whole text and flagged 42 of the 50
documents, because an adopted rulebook routinely describes the procedure for
proposing rules — notice of proposed rules, hearings on them. Restricted to
the title and the link it flags 7, and three of the four districts queued
behind Calhoun (Refugio, Texana and Victoria, which share its wording) are
among them. An empty flag is not proof of adoption; it means nothing in the
title or the link says otherwise. Nothing flagged is encoded, and a test
holds that invariant against the whole store.

The four unflagged documents left in that queue then added two more
distinctions. Llano Estacado UWCD and South Plains UWCD each set a pumping
RATE per acre and a VOLUME per acre, and whether those say the same thing is
arithmetic. Llano Estacado's Rule 7.1 caps a well at 10 gallons per minute
per contiguous acre and its year at 16.13 acre-feet per acre — and 10 gpm
run continuously is 16.13 acre-feet a year exactly, so the two subsections
are one constraint in two units rather than a ceiling and a looser one.
South Plains' Rule 7.1 caps the rate at 5 gallons per minute per acre, whose
annual equivalent would be 8.07 acre-feet, but caps the year at 4. There the
volume binds first, at about half the pump-rate equivalent: sizing a well
from the rate alone would double what may actually be produced. Both are
recorded with `rate_limit_gpm_per_acre` beside the volume, and a test
recomputes the conversion rather than trusting the note.

Llano Estacado's document also carries no date at all — not one four-digit
year anywhere in its text. `undated` says so and asks for the value to be
re-checked against the district, which is better than inventing a date or
dropping the district for lacking one.

Fayette County GCD is recorded as REPORTED rather than VERIFIED. The
document its site links is the district's own four-page "Approved Rules
Summary for Well Drillers", which quotes a two acre-feet per contiguous acre
limit but is a summary written for drillers, not the adopted rules, and
carries no rule number for that provision. The figure is the district's own,
so it is held; the tier says what was read.

The store now holds 33 of the 101 authorities and the statewide backlog
stands at 68 — 18 VERIFIED, 10 NO_CAP, 4 REPORTED, 1 PARTIAL. Seven of the
remaining documents are drafts and need an adopted version located before
anything in them can be read as a rule.

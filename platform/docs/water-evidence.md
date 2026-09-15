# Water evidence per parcel

What the platform can say about the water under and around a parcel, where
each statement comes from, and the line it will not cross: **nearby evidence
is reported as nearby evidence.** A measurement in a well two miles away is
written with its distance, its aquifer and its date. Nothing here says a
parcel's own water is present, absent, safe, unsafe or treatable.

## Layers already on every parcel

| Field(s) | Source | What it is |
|---|---|---|
| `parcel.gcd`, `parcel.major_aquifer`, `parcel.edwards_zone`, `parcel.pgma`, `parcel.lcra_wqz` | TWDB and TCEQ boundaries (`designations_bulk`) | the district that permits wells, the mapped major aquifer, the Edwards zone, the PGMA |
| `parcel.well_*`, `parcel.wells_1mi`, `parcel.area_well_median_depth_ft`, `parcel.existing_well` | TWDB Submitted Drillers' Reports (`build_wells`, `wellstatus_bulk`, `twdb_wells_bulk`) | how deep neighbours **drilled**, whether a well on the tract has a plugging report |
| `parcel.water_ccn*`, `parcel.sewer_ccn*` | PUC CCN layers (`ccn_bulk`) | who holds the certificate to serve |
| `parcel.district*` | Comptroller special-purpose districts | MUD, WCID and the rest |
| `parcel.stream_*`, `parcel.waterbody_*`, `parcel.wetland_*`, `parcel.flood*` | NHD, NWI, NFHL | surface water, wetlands, flood zones |
| `parcel.water_right_m`, `parcel.water_right_id`, `parcel.outfall_m` | TCEQ | nearest surface-water diversion point and permitted outfall |
| `parcel.hydrologic_group`, `parcel.drainage_class`, `parcel.septic_suitability` | SSURGO | soil hydrology |

## Groundwater observation evidence (`gwdb_bulk`, fields `parcel.gw_*`)

**Source.** The Texas Water Development Board's Groundwater Database (GWDB),
"Full GWDB Database Download" at
https://www.twdb.texas.gov/groundwater/data/gwdbrpt.asp — pipe-delimited
tables updated nightly, with a column-description workbook in the zip. The
tables read: WellMain (143,246 wells), the four WaterLevels tables
(2,244,098 measurements), the four WaterQuality tables (2,908,930 analyte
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

**Scoring.** Nothing in the readiness or persona scores reads these fields.
A populated field is not a better site; a rule that uses this evidence has to
say what a falling level or a censored arsenic result means for a stated
water demand, and that rule does not exist yet.

**Refresh.** `build_gwdb.py` (download and rebuild, ~1 minute), then
`gwdb_bulk.py --summarize`, then `gwdb_bulk.py --counties … --redo`. Counties
the intake chain is working on are stamped after the chain leaves them; the
pass is registered in the chain's pass order for future runs.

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

**Modeled available groundwater and desired future conditions — research,
not yet stamped.** The figures in force come from the 2021 joint-planning
cycle's GAM Run MAG reports (GR21-007 to GR21-021, one per GMA, at
twdb.texas.gov/groundwater/docs/GAMruns/), whose tables give MAG in
acre-feet per year by decade (2020–2080) by groundwater conservation district
and county, and by county, river basin and regional water planning area;
the 2026 cycle's DFCs and MAGs are in preparation
(twdb.texas.gov/groundwater/dfc/2026jointplanning.asp). Reading the PDF
tables into a county × aquifer × GMA table is the next step; when stamped it
will be labelled as the GMA's planning quantity for the county-aquifer,
never as an allocation to a parcel or a legal ceiling on a well.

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
- **CCN-release screening (Water Code §13.254, §13.2541).** The statute
  site (statutes.capitol.texas.gov) serves a script-only shell to this
  environment; the section text could not be read here, so nothing is
  encoded. Verify the current text (the 2023 amendments changed the county
  list and the acreage threshold) before any rule is written.
- **Surface-water rights and WAM.** TCEQ's water-rights database is
  published as `wractive.xlsx` / `wrinactive.xlsx` (verified 2026-09-14,
  1.0 MB) with a data dictionary and water-use data workbooks; the points of
  diversion the platform already stamps (`parcel.water_right_m`,
  `parcel.water_right_id`) can be joined to it by water-right number for the
  authorized amount, purpose and priority date. WAM Run 3 availability was
  not yet located as a download.

## Not yet built (in order)

1. Modeled Available Groundwater and Desired Future Conditions per GMA,
   county and aquifer, parsed from the GAM Run MAG reports (above).
2. Utility capacity and service constraints tied to CCN identifiers
   (reported capacity, available capacity, tap availability and a will-serve
   commitment kept distinct).
3. CCN-release screening under Water Code §13.254 and §13.2541, statute
   verified before encoding, presented as screening.
4. TCEQ water-rights detail and Water Availability Model availability, with
   vintages and model assumptions.
5. Subsidence districts, EAA zones, springs, remaining district rules, USGS
   gauges, reservoirs, watersheds, impaired waters, coastal and levee layers,
   tariffs, State Water Plan shortages (release and vintage to be confirmed),
   wastewater utilization, SSURGO water table, rainfall, evaporation, drought,
   design storms, irrigation, disposal wells.

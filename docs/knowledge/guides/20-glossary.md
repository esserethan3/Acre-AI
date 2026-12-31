# Glossary: Texas land, water, records and Acre AI terms

- **1-d-1 (open-space) appraisal** — Texas Tax Code ch. 23 subchapter D: agricultural land appraised on productivity, not
  market value. Changing the use triggers a **rollback** tax (Tax Code 23.55); `parcel.rollback_est` estimates it.
- **Abstract / original survey** — the GLO's original land grants; Texas legal descriptions name the survey and abstract
  number (e.g. "A-346"), often with section and block in railroad surveys.
- **ACRE SITE READINESS** — `readiness.py`'s 0–100 for a target use, with LIKELY GO / INVESTIGATE / LIKELY NO-GO.
- **Acquisition sub-score** — how likely a parcel becomes available (tenure, absentee, entity); distress signals excluded.
- **AADT** — annual average daily traffic, from TxDOT count stations.
- **Appraisal district (CAD)** — the county's appraisal district: owner, values, exemptions, the roll. Not the clerk.
- **Authorized agent (OSSF)** — a local government TCEQ has approved to run its own septic program (30 TAC 285.10).
- **Backfile** — a clerk's historical recorded documents (index + images) sold as a bulk copy; **updates** are the
  ongoing subscription.
- **Band (confidence band)** — the range around a score; wider = less known. Never collapsed silently.
- **BLOCKING / MATERIAL / ADVISORY** — severity of a fact in `county_rules.yaml`; an unverified BLOCKING fact stops scoring.
- **BRACS** — TWDB's Brackish Resources Aquifer Characterization System. **BGPZ** — Brackish Groundwater Production Zone.
- **CAD-reported deed reference** — the deed number/volume-page/date an appraisal district prints beside an account;
  unchecked against the clerk.
- **CCN** — Certificate of Convenience and Necessity (PUC): the right and obligation of a retail utility to serve an area.
  An obligation to serve, not a pipe at the fence. **CCN release** — Water Code §13.254 / §13.2541 decertification.
- **ComCat** — USGS's earthquake catalogue, TexNet's located events among its contributors; the earthquakes row
  (`seismicity.py`) counts the events within 25 km.
- **Conduct quarantine / SENSITIVE** — distress signals (probate, heirship, delinquency) route to human conduct handling,
  never a ranked buy list.
- **Confirm** — a figure no public layer answers; an engineer, utility, district or attorney must.
- **County clerk / OPR** — the recording office; Official Public Records (deeds, deeds of trust, liens, easements, leases,
  plats, probate).
- **cad_local/** — the gitignored folder of county files, index, portal database and raw downloads.
- **DFC** — Desired Future Condition: the adopted condition of an aquifer (e.g. drawdown) a GMA sets each joint-planning
  cycle. **MAG** — Modeled Available Groundwater derived from the DFC. **TERS** — Total Estimated Recoverable Storage.
- **GAM** — Groundwater Availability Model (TWDB).
- **Delinquent (tax)** — asserted by the collector under a named rule; never inferred from an unpaid balance. Statuses
  include PAID, CURRENT_BALANCE, DEFERRED, DELINQUENT, DELINQUENT_TAX_SUIT/_FORECLOSURE/_TAX_SALE.
- **Developer presentation mode** — `ACRE_PRESENTATION=developer`: the portal's facts without its scoring model or oil
  and gas subjects, for demonstrations.
- **dsl-2, dsl-2.1** — the develop-and-sell-lots model's versions: dsl-2 of 2026-10-08, and dsl-2.1 of 2026-12-31
  (current), which has a new location part.
- **Edwards zones** — TCEQ's regulatory Edwards Aquifer recharge, transition and contributing zones (30 TAC ch. 213);
- **EAA** — the Edwards Aquifer Authority; **CPM** — its critical-period management stages.
- **ERCOT** — the Texas grid operator; **TPIT** — its transmission project tracker; **4CP** — the four coincident summer
  peaks that set transmission charges; **TSP** — transmission service provider; **large-load interconnection** — the
  study process for loads of 75 MW and more at one site on ERCOT's grid (16 TAC 25.194), which ERCOT studies in
  **batches**.
- **ETJ** — extraterritorial jurisdiction: the area beyond city limits where a city regulates subdivision (LGC 212).
- **Fact / estimate / confirm** — the three tiers every figure is filed under.
- **Floodway / SFHA / 0.2%** — FEMA's regulatory floodway (no fill, no structure), the 1% annual chance Special Flood
  Hazard Area, and the 0.2% (500-year) zone. **LOMR/CLOMR** — map revisions after fill.
- **FracFocus** — the hydraulic fracturing disclosure registry (GWPC / IOGCC): each job's dates and the base water it
  disclosed; read from a download Ethan makes by hand, since its file host refuses automated clients (`fracfocus.py`,
  the frac jobs row).
- **Full Wellbore file** — the Railroad Commission's bulk file of every well bore's records (`dbf900.txt.gz`); Acre
  reads from it the depth of usable water each bore's records give, in its protection letter, its W-3 and its H-15
  (`build_protection_depths.py`).
- **Gate** — a binary pass/fail test run before scoring; curable or terminal.
- **GAU** — the Railroad Commission's Groundwater Advisory Unit. Its water classes: fresh under 1,000 mg/L,
  usable-quality (BUQW) under 3,000 mg/L, underground source of drinking water (USDW) under 10,000 mg/L.
- **GCD / UWCD** — groundwater conservation district / underground water conservation district (Water Code ch. 36);
- **GMA** — groundwater management area; **PGMA** — priority groundwater management area (TCEQ).
- **Golden parcels** — eight parcel records whose 37 oilfield rows each were read by hand against their sources
  (`goldenparcels.py`): while a row's stores are unchanged it must be the text checked, and once a store is refreshed
  a person re-reads it.
- **GWDB** — TWDB's Groundwater Database (observation wells, levels, quality, tests). **SDR** — Submitted Drillers'
  Reports (every well a driller reported).
- **Heirship / probate** — inheritance situations; SENSITIVE signals.
- **HIFLD** — the federal Homeland Infrastructure Foundation-Level Data (transmission lines, substations).
- **Index (statewide index)** — `cad_local/index/<County>.parquet`, every parcel's engine fields for DuckDB screens.
- **Intake pass** — a `*_bulk.py` tool that stamps `parcel.*` fields onto every parcel of a county from a local layer.
- **Instrument** — a recorded document (deed, deed of trust, release, easement, lease, …). Only a conveyance-class
  instrument is a transfer.
- **JETI** — Texas Jobs, Energy, Technology and Innovation Act (successor to Chapter 313 school-tax limitation).
- **Chapter 312 / 380 / 381** — tax abatement; city and county economic-development agreements.
- **LGS** — the Martin County clerk's records vendor; also the prefix of the archive pipeline modules (`lgs_*.py`).
- **Lead** — a parcel worth a call; never a price. **Value lead** — assessed 45–95% below its neighbourhood.
- **Lot floor / min lot** — the smallest lot the binding rule allows; the yield divisor can be larger (density caps).
- **Model Subdivision Rules** — 31 TAC ch. 364 (TWDB's model rules); the corridor's 5-acre planning unit traces to them.
- **Net developable acres** — the tract less floodway, 1% floodplain, wetlands, ground over 15% and corridors.
- **Non-disclosure state** — Texas does not require sale prices to be disclosed; no public comps.
- **NFHL** — FEMA's National Flood Hazard Layer. **NWI** — National Wetlands Inventory. **NLCD** — National Land Cover
  Database. **SSURGO** — USDA soil survey. **3DEP** — USGS elevation. **NHD** — National Hydrography Dataset.
- **Oilfield lens** — `oilfieldlens.py`: a parcel's oilfield water rows in three parts (supply, demand, disposal), each
  fact with its reach and the date its stores were read; kept out of the Readiness Water score. The oilfield
  presentation (`ACRE_PRESENTATION=oilfield`) opens on it.
- **LCRA** — the Lower Colorado River Authority: permits building on land that drains to the Highland Lakes (its
  watershed ordinance) and the septic systems along them (its Water Quality Zone).
- **OSSF** — on-site sewage facility (septic); 30 TAC ch. 285; **285.4** sets the state lot floor (½ acre on public
  water, 1 acre on a well).
- **PACS / TrueProdigy / BIS** — appraisal-district software vendors whose export formats the importer reads.
- **PIA** — Texas Public Information Act request (Gov't Code ch. 552); letters ask for an estimate before any charge
  over $40 (552.2615).
- **Provenance** — where a value came from: source, URL, as-of date, confidence, TTL, status.
- **PWS / SDWIS** — public water system / EPA's Safe Drinking Water Information System.
- **Quoting phase** — the clerk campaign's current phase: collect prices and requirements only.
- **Readiness components** — Power, Water, Development, Transportation, Commercial, Land fit.
- **Residual land value** — the most a buyer can pay for the land after the program's costs and margin.
- **Refresh pull request** — what a scheduled refresh opens when a source's stores change, one per source, naming the
  golden rows to re-read; nothing merges by itself, and the open ones reach main together in the **Tuesday batch**.
- **Roll diff** — changes between two StratMap vintages (new accounts, owner changed, acreage moved).
- **RRC** — Railroad Commission of Texas (oil, gas, pipelines, injection/disposal wells). **W-1** — drilling permit.
- **Seismic Response Area** — one of the Railroad Commission's three areas in the Permian drawn for seismicity and
  disposal (February 2023 notice, revised December 2023), each with rings: the row says which and which ring, and the
  disposal-site screen what review a new disposal well would meet under RRC's 2025 Permian guidelines
  (`swdscreen.py`).
- **StratMap Land Parcels** — TxGIO's free statewide parcel collection (the appraisal rolls joined to geometry).
- **State floor** — the 30 TAC 285.4 minimum used where a county's own order is unread (an upper bound on yield).
- **Strategy** — develop_and_sell_lots, hold_and_entitle, recreational_hold, ag_exempt_split.
- **TexNet** — the Texas seismic network. Its located earthquakes reach Acre through ComCat; the daily volume and
  pressure disposal wells report to the Railroad Commission through it are the daily injection row
  (`texnetinjection.py`).
- **Tier 1 / Qualified** — the funnel's top classes (readiness ≥ 68 or LIKELY GO; ≥ 55 and not NO-GO).
- **TPDES / NPDES** — wastewater discharge permits (TCEQ / EPA); **DMR** — discharge monitoring report; **SSO** —
  sanitary sewer overflow.
- **TTL** — time-to-live of a fact; past it, the fact is stale and not a reading.
- **TWDB / TCEQ / PUC / GLO / TxGIO / TxDOT** — Texas Water Development Board; Commission on Environmental Quality;
  Public Utility Commission; General Land Office; Texas Geographic Information Office (formerly TNRIS); Department of
  Transportation.
- **UIC** — the Railroad Commission's Underground Injection Control records: the disposal wells within 5 mi, how many
  under a W-14 and how many under an H-1, and the barrels their H-10 reports give (`uic.py`, the disposal wells row).
- **UNKNOWN (three-valued)** — a gate whose inputs are absent reports UNKNOWN, never a silent pass.
- **W-3 / H-15** — two of the Railroad Commission's forms in the Full Wellbore file: the W-3, a well's plugging record
  (the plugs set and the depth of usable water), and the H-15, a test of an inactive well, whose base of usable water
  and top of fluid Acre reads.
- **WAM / WRAP** — TCEQ's Water Availability Models (surface-water rights) and the model code.
- **Will-serve letter** — a utility's written statement it will serve a development; always a *confirm* item.
- **WUG** — water user group in the State Water Plan.

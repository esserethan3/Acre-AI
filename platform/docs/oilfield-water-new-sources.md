# Oilfield water: new sources (acquisition queue)

*Acre AI water stack · drafted 2026-10-28 · companion: `oilfield-water-from-held-data.md`*

Status words follow `water-coverage.md`:

- **researched:** the public route was checked on 2026-10-28.
- **verify:** named in a source but not opened from here.

Nothing below has been downloaded, and no request has been sent. Items are ordered by value to the oilfield lens at the end of this file.

## Queue at a glance

| # | Source | Agency | Access | Joins on | Status |
|---|---|---|---|---|---|
| 1 | Injection and wellbore datasets | RRC on the Texas Open Data Portal | Socrata API / CSV, no login | UIC no., API no. | researched |
| 2 | Daily injection volumes and pressures | BEG TexNet Injection Volume Reporting Tool | web tool; public access stated | well id (verify) | verify export |
| 3 | Earthquake catalog | BEG TexNet (also in USGS ComCat) | CSV export | lat/lon | researched |
| 4 | Seismic Response Areas | RRC | NCR shapefile; maps for the other two | polygon | researched (geometry partial) |
| 5 | 2025 Permian disposal-well permitting rules | RRC | notices and review page | rules file | researched |
| 6 | Frac jobs and water volumes | FracFocus (GWPC / IOGCC) | bulk CSV / SQL, click-through terms | API no., lat/lon | researched |
| 7 | Wells, permits, completions, production | RRC free data sets | bulk ASCII / EBCDIC / shapefile / CSV | API no. | researched |
| 8 | Produced-water chemistry | USGS PWGD v3.0 | ScienceBase bulk | API no., lat/lon, formation | researched |
| 9 | Groundwater protection depths | RRC GAU, BEG Surface Casing Estimator, Full Wellbore | interactive; bulk segment to verify | API no., lat/lon | verify |
| 10 | Produced-water discharge and land-application permits | TCEQ | pending-applications page, permit documents | permit no., lat/lon | researched |
| 11 | Regional produced-water context | TXPWC, GWPC, BEG/AAPG | reports | none (memo context) | researched |
| 12 | Produced-water ownership rule | Texas Supreme Court | opinion | title tracer | researched |

---

## 1. RRC injection and wellbore datasets (Texas Open Data Portal)

This fills exactly what `disposal.py` says is missing: today's store has the API number and location only, with no status, interval or volumes.

| Dataset (RRC title) | Content | ID in data.gov's harvest |
|---|---|---|
| RRC-UIC H10 Injection Monitoring | monthly injected volume and pressure from Form H-10; one row per UIC no. per month | `qq2j-f2zm` |
| RRC-UIC well location | every UIC no. with permit parameters and lat/long | `givw-z9t4` (older copy `t9ai-tqhm`) |
| RRC-Wellbore Casing | casing strings from Form G-1/W-2; one row per API no. per string | `u9m4-xnh6` (older copy `8nns-qz94`) |
| RRC-Wellbore Plugging | plugs from Form W-3; one row per API no. per plug | `wfzn-9fje` |
| RRC-Well Bottom Location | bottom-hole spots from the RRC GIS map | `uumf-5r4y` |
| RRC-UIC Bottom Hole Pressure Test Results | every bottom-hole pressure report UIC received | find on ODP |
| RRC-UIC Step Rate Test Results | every step-rate test report UIC received | find on ODP |

**Host.** RRC's page points to data.texas.gov, while data.gov's harvest lists the same items under data.austintexas.gov. Resolve the canonical host (SODA: `/resource/<id>.json`) before wiring the builder. Where two copies exist (an unprefixed January 2026 one and an "RRC-" prefixed February 2026 one), take the newer and record the choice.

**Complement.** RRC's monthly "UIC Database" download (EBCDIC / ASCII) covers inventory, permit data, H-10 monitoring, H-5 pressure tests and UIC enforcement.

**Builds.**

- `build_uic.py` → `data/water/uic_wells.json`, `data/water/uic_h10.json`
- `build_rrc_casing.py` → `data/water/rrc_casing.json`
- `build_rrc_plugging.py` → `data/water/rrc_plugging.json`
- Reader: extend `disposal.py`, or add `uic.py`.

**What the `disposal_wells` line gains,** for the nearest disposal well and those nearby:

- permitted maximum daily volume and surface pressure;
- the last 12 reported months of volume and pressure;
- reported volume divided by permitted volume, labelled as a ratio of a reported figure to a permit figure, never as spare capacity;
- injection interval and formation, where the permit parameters carry them;
- the commercial flag;
- the latest bottom-hole pressure and step-rate results.

**Source rules to respect.**

- The H-10 form tells operators to report 0 for months with no injection. A 0 is a reported zero; a missing filing is None.
- Permitted is not injected. Keep the same separation the groundwater-permits page keeps.
- Operator names: decide retention up front. The contamination store's precedent is to drop them.

**Two side products.**

- **A usable-water bound from casing.** RRC rules require surface casing to be set at least 25 ft below the base of usable-quality water. So at a compliant oil or gas well, the base of usable-quality water is no deeper than the surface-casing shoe minus 25 ft.
  - That gives thousands of control points in the counties where the state groundwater database is thin.
  - Identify the surface string by casing type.
  - Older wells, rule exceptions and operators who set casing deeper all loosen the bound.
  - Print it as a bound, never as the RRC Groundwater Advisory Unit's determination.
- **Old-wellbore density.** Count plugged and unplugged wellbores within ½ mile. That is what the 2025 Permian rules scrutinize (§5), and it is conduit-risk context for water wells.

**Gap semantics:** NOT_APPLICABLE, the same as `disposal_wells` (injection follows oil and gas activity).
**Freshness:** H-10 is monthly. Record the portal's own last-modified date (the H-10 entry reads 2026-04-15 in the harvest).

---

## 2. TexNet Injection Volume Reporting Tool (daily data)

- `https://injection.texnet.beg.utexas.edu/` is the RRC/BEG tool built to store daily injection volume and pressure and make them accessible to the RRC and the public.
- Since the RRC's December 19, 2023 notice, new and amended Permian disposal permits must collect daily volume and surface pressure and report monthly through this tool. Existing Permian disposal wells permitted at 5,000 bbl/day or more are asked to report too.
- **Status: verify.** Confirm that the public view exposes an export. If the data sits behind an account, record that and stop; no workaround.
- **Value:** daily resolution inside the Seismic Response Areas, and pressure trends between H-10 cycles.

---

## 3. Earthquakes: TexNet catalog

- **TexNet Earthquake Catalog** (`https://catalog.texnet.beg.utexas.edu/`): filter, then export CSV, one row per event (time, location, magnitude, quality fields). TexNet catalogs smaller events than the USGS's M2.5 national mandate.
- **USGS ComCat route.** TexNet also feeds USGS ComCat (contributor TX), which offers a scripted route through ComCat's FDSN event service. Verify that ComCat carries TexNet's smaller events before relying on it.
- **High Resolution Catalog.** TexNet also publishes one with relocated events. If used, read it as its own dataset.
- **Builds:** `build_seismicity.py` → `data/water/seismicity.json` (event id, time, lat/lon, depth, magnitude type and value, catalog); reader `seismicity.py`.
- **Parcel line:**
  - events within 25 km (count, largest, latest);
  - the nearest M3+ event;
  - the radius matters because an application within 25 km of an event triggers RRC seismicity review for a new disposal well (§5).
- **Not** a hazard rating, an attribution to injection, or anything at the parcel.
- **Gap semantics:** MEASURE.

---

## 4. Seismic Response Areas

The RRC Seismicity Response page lists three areas:

- **Gardendale**, between Odessa and Midland. It was expanded with a 9.08 km "Range Hill" radius after the M5.2 earthquake of December 16, 2022 in southwestern Martin County.
- **Northern Culberson-Reeves**, expanded to the New Mexico line (about 2,601 sq mi), with response rings at 4.5, 9, 15 and 25 km.
- **Stanton**, about 14 mi across in Martin County, north of Midland.

**Geometry.** The Northern Culberson-Reeves shapefile is published as a zip on that page. Gardendale and Stanton appear as maps in their response plans. Look for shapefiles first; otherwise digitize from the dated RRC map and say so in the store.

**Builds:** `data/overlays/sra.geojson`, with name, ring, source document and its date.

**Parcel line:** inside an SRA or not, and which ring, with the area's current operating limits from its response plan (rules file, §5).

**Gap semantics:** NOT_APPLICABLE. There are three areas; a county outside them has nothing to record.

---

## 5. RRC 2025 Permian disposal-well rules (encode, don't fetch)

Create `data/water/rrc_swd_rules.yaml`, hand-encoded like `district_rules.yaml`, each value with its document and date:

- **Scope:** effective June 1, 2025 for new and amended disposal permits in the Permian (RRC Districts 7C, 8 and 8A).
- **Area of review:** widened from ¼ to ½ mile, as reported. The RRC's review template asks for existing wells within two miles. Record both as the documents state them, and check the "Permian Basin Disposal Well Review" page.
- **Limits:** surface injection pressure set from geologic properties; daily volume set from reservoir pressure.
- **Seismicity:** applications within 25 km of a seismic event go through seismicity review.
- **Monitoring:** bottom-hole pressure gauges on new deep Permian disposal wells and on new shallow ones inside Seismic Response Areas (February 2023 notice, revised December 2023). Daily volume and pressure reporting through TexNet (December 2023).

**Use: a disposal-site screen (`swd_screen` line).** It asks four questions:

- Is the parcel inside an SRA?
- Has there been an event within 25 km?
- How many old wellbores are within ½ mile, plugged and unplugged?
- How heavily used are nearby disposal wells?

Tiers say what a permit application would face, never whether it would be granted.

---

## 6. FracFocus: frac jobs and water volumes

- **Source.** `https://www.fracfocus.org/data-download` offers CSV and a SQL Server backup, refreshed five days a week.
  - Tables: a header (well, location, treatment dates, total base fluid volume), additives and ingredients.
  - Optional water-source fields since FracFocus 4.0 (December 1, 2023).
  - The data dictionary is in the readme.
- **Terms.** The terms of use are a click-through. Record them in `ref-data-rights.md` before the first pull.
- **Builds:** `build_fracfocus.py` → `data/water/fracfocus_tx.json.gz`, Texas jobs only: API no., job start and end, lat/lon, total base water volume (gallons), and water source where disclosed. The chemistry tables are not needed for water.
- **Checks:**
  - coordinates fall inside the stated county;
  - duplicate and amended disclosures: deduplicate on API no. plus job dates, keep the latest, count the rest;
  - zero or missing volumes stay None.
- **Parcel line (`frac_activity`):**
  - jobs within 5 and 10 mi, by year;
  - total base water in acre-feet and the median per job;
  - the source split where disclosed.
- **Weighting note.** BEG (AAPG Bulletin, 2024) found Delaware Basin produced water was about 3.6 times its frac demand, while the Midland Basin's were roughly matched. The same signals mean disposal is the constraint in the Delaware and supply or recycling in the Midland.
- **Not** water available, and not where a job's water came from unless the operator disclosed it.
- **Gap semantics:** NOT_APPLICABLE.

---

## 7. RRC wells, permits, completions and production (free bulk)

From RRC "Data Sets Available for Download":

| Data set | Format · refresh | Use |
|---|---|---|
| Well Layers by County | shapefile · twice a week | surface well points |
| Statewide API Data | ASCII / dBase · twice a week | API no., lease, completion date, plug date |
| Drilling Permit Master and Trailer (with lat/long) | ASCII · nightly and month-end | permits since 1976, spud dates |
| Drilling Permits Pending Approval (with lat/long) | ASCII · twice daily | forward activity — on 2026-11-08 its link listed 46 files, dated 2020-08-30 to 2021-02-01 and none since, so it is not read |
| Horizontal Drilling Permits | ASCII · monthly | horizontal activity: read 2026-11-09 into the wells store (`data/oil/wells/`), where a well bore on such a permit is horizontal |
| Full Wellbore | ASCII / EBCDIC · weekly | completion, plugging and formation per API no. |
| Completion Information in Data Format | ASCII · nightly | G-1, W-2 and related forms |
| Production Data Query Dump | CSV · monthly | lease production since 1993: built 2026-11-09 into the wells store (`data/oil/wells/`), each well bore's production, the `oil_wells` and `offset_design` lines |
| Oil and Gas Well Status (26-month W-10 / G-10) | EBCDIC · monthly | test-day water by well: built 2026-11-08 as `data/water/well_tests.json.gz`, the `produced_water_tests` line |
| UIC Database | ASCII / EBCDIC · monthly | see §1 |
| RRC Oil / ICE (inspections and violations) | TXT · weekly | violation context: the violations built 2026-11-08 as `data/water/rrc_violations.json.gz`, the `oilfield_violations` line |

- **Coordinates.** RRC digital map data are NAD 27. Reproject before any join to TIGER / NAD 83.
- **Builds:** `data/oilgas/wells.parquet` (beside `data/gwdb/`) and `data/oilgas/permits.parquet`.
- **Parcel line:**
  - wellbores within ½ mile and 1 mile, plugged or not;
  - permits and spuds nearby in the last 12 and 36 months, as a forward look at demand.
- **Permits built 2026-11-08** as `data/water/drilling_permits.json.gz` (JSON, as the other oilfield stores are, not the
  parquet above), from the Drilling Permit Master of 2026-11-07: the 98,290 permits issued, or with a well spudded under
  them, in the ten years to the file's date, each at its surface location, on the `drilling_permits` line in the lens's
  demand part: permits and spuds within 5 and 10 mi in the 12 and 36 months to the file's date (`oilfield-water.md`,
  "The drilling permits from RRC's Drilling Permit Master"). The coordinates come from RRC's GIS viewer in NAD83, so
  nothing is reprojected; the end-of-month file's NAD27 points are not read.

---

## 8. Produced-water chemistry: USGS PWGD v3.0

- **Source.** USGS National Produced Waters Geochemical Database v3.0 (December 2023): ScienceBase item `64fa1e71d34ed30c2054ea11`, DOI 10.5066/P9DSRCZJ. Bulk Excel and shapefile; v2.3 is also available as CSV. There is no query API.
- **Builds:** `build_produced_water_chem.py` → `data/water/produced_water_chem.json`.
  - Texas samples: API no., formation, depth, date, TDS, chloride and major ions, as reported.
  - Censored values are kept as limits, the same rule as the GWDB chemistry.
- **Parcel line:** the nearest samples by formation within 10 mi. Each is a sample's chemistry, not this parcel's produced water.
- **Gap semantics:** NOT_APPLICABLE.

---

## 9. Groundwater protection depths

- **RRC Groundwater Advisory Unit (GAU) water classes:** fresh under 1,000 mg/L; usable-quality (BUQW) under 3,000 mg/L; underground source of drinking water (USDW) under 10,000 mg/L.
- **Surface Casing Estimator** (RRC with BEG): base of fresh water, base of usable-quality water, base of USDW, and selected water-bearing units. It is interactive; check whether bulk access exists.
- **Full Wellbore "usable quality water protection" segment.** It is listed in the 2014 wellbore manual. Check the current `wba091` manual. If the segment is still there, it gives the GAU depth per API no. and beats the casing bound in §1. **Check this first.**
- **GW-2 letters:** online search is for registered operators only, so not a route.
- **Builds:** `data/water/protection_depths.json`. The reader adds a clause to the groundwater line: "oil and gas wells near here protect usable water to about X ft", with the kind of source named.
- **Built 2026-11-08** as `data/water/protection_depths.json.gz`, from the Full Wellbore file of 2026-11-07: 456,974 wells, each at its latest letter's depth, on the usable-water line ahead of the casing bound, which the line now tests well by well against them (`oilfield-water.md`, "The protection depths from RRC's Full Wellbore file").

---

## 10. Produced-water discharge and land-application permits

**Pending applications.** TCEQ's pending TPDES applications page (`https://www.tceq.texas.gov/permitting/wastewater/pending-permits/tpdes-applications`) includes applications from produced-water treatment and disposal facilities in Reeves County:

| Applicant | Facility | Permit no. |
|---|---|---|
| NGL Water Solutions Permian | Red Bluff | WQ0005445000 |
| Texas Pacific Water Resources | TWS Reeves 1 | WQ0005454000 |
| Solaris Water Midstream | Red Bluff Produced Water Treatment Facility | WQ0005471000 |
| Select Water Solutions | Orla Kessler SWD 1 | WQ0005495000 |

**Status.**

- Sierra Club comments (September 2026) say TCEQ is reviewing eight produced-water discharge applications in the Pecos watershed.
- An Eagle Ford discharge permit (Dorchester, Atascosa County) was reported issued in 2024.
- West of the 98th meridian, TCEQ requires an individual permit for produced-water discharges.

**Land application and liability.**

- SB 1145 moved land-application permitting from the RRC to TCEQ. Proposed rules (Rule Project No. 2026-006-309-OW) were published April 30, 2026; comments closed June 16, 2026; adoption is targeted for 2027.
- HB 49 (effective September 1, 2025) limits tort liability for treating and transferring produced water for beneficial use.

**Builds:** `data/water/produced_water_permits.json`, a watch list keyed by permit number (status, receiving water, document, date). It joins `npdes_permits.json` and `outfalls.json` once permits issue.

**Parcel line:** the nearest pending or issued produced-water discharge or land-application permit, by status only, never as a volume available.

---

## 11. Regional context (memo only, never a parcel line)

- Texas does not require operators to report produced-water volumes.
- The Texas Produced Water Consortium's 2024 report: about 12 million bbl/day of produced water from horizontal wells in the Texas Permian, split roughly evenly between the Midland and Delaware basins, and 15 million a day in 2042 in its base case.
- **Correction (2026-10-29):** an earlier version of this list gave "about 8.1 million bbl/day" as current Permian oil and gas water use, from Texas Tech's newsletter. That figure equals the consortium's forecast *peak* for frac water (381,000 acre-feet a year). It is not current use. Found by the repo's regional memo (`platform/docs/produced-water-context.md`).
- GWPC's *Produced Water Volumes* (4th edition): Texas produced about 8.1 billion bbl of produced water in 2021, approximated from injection reports.
- BEG / AAPG Bulletin (2024): Permian unconventional wells produced about 5 billion bbl of water in 2022, 70% of it in the Delaware Basin.

---

## 12. Produced-water ownership: join to the title tracer

- **The case.** *Cactus Water Services v. COG Operating*, 718 S.W.3d 214 (Tex. 2025), was decided June 27, 2025; rehearing was denied September 5, 2025.
  - Under typical oil and gas grant language, produced water goes with the mineral estate unless the surface owner expressly reserved it.
  - The court expressed no view on non-hydrocarbon minerals in that water.
- **Title flags to extract**, Martin and Midland County records first:
  - express produced-water reservations;
  - groundwater severances or reservations;
  - water purchase and sale agreements;
  - disposal-well leases and surface use agreements;
  - free-use-of-water clauses in oil and gas leases.
- **Not legal advice.** The flags route a tract to an attorney's review.

---

## How the pieces combine: an oilfield lens (proposal)

Keep oilfield signals out of the Readiness Water score, which is about supplying development. Add a separate lens with three parts:

| Part | Signals | From |
|---|---|---|
| Supply | oilfield supply wells, frac-grade brackish band, district permit regime and export charges, no-district status | held §1, 2, 4, 5 |
| Demand | frac jobs and base water nearby, drilling permits and spuds, mining demand context | new §6, 7; held §3 |
| Disposal | disposal-well density and use, Seismic Response Areas and events within 25 km, old wellbores within ½ mile | new §1–5, 7 |

Each part reports facts with dates and distances. None promises water, a permit or a buyer.

---

## Sources

**RRC data and rules**
- [RRC Injection-Storage Resources (UIC data on ODP)](https://www.rrc.state.tx.us/oil-and-gas/applications-and-permits/injection-storage-permits/resources/)
- data.gov harvest entries: [H-10](https://catalog.data.gov/dataset/uic-h10-injection-monitoring), [UIC well location](https://catalog.data.gov/dataset/uic-well-location), [Wellbore Casing](https://catalog.data.gov/dataset/wellbore-casing), [Wellbore Plugging](https://catalog.data.gov/dataset/wellbore-plugging), [Well Bottom Location](https://catalog.data.gov/dataset/well-bottom-location)
- [RRC Data Sets Available for Download](https://www.rrc.texas.gov/resource-center/research/data-sets-available-for-download/)
- [Form H-10 (zero-reporting instruction)](https://texashistory.unt.edu/ark:/67531/metapth190847/m3/21/high_res_d/in-addition/201103449-1.pdf)
- [RRC Well Bore user's guide, 2014 (usable-quality water segment)](https://webarchive.library.unt.edu/dentonfracking/20141022171616/http://www.rrc.state.tx.us/media/1236/wba091k.pdf)
- [NGI: surface casing 25 ft below usable-quality water](https://www.naturalgasintel.com/?p=88091)
- [RRC notice to operators, May 15, 2025](https://rrc.texas.gov/media/a5rlopdp/051525-nto-permian-swd-guidelines.pdf) · [RRC news release, May 16, 2025](https://rrc.state.tx.us/news/05162025-permian-disposal-wells-guidance-release/) · [JPT on the ½-mile review area](https://jpt.spe.org/with-pressure-rising-texas-regulators-stiffen-disposal-well-guidelines)
- [RRC notice to operators, February 2023](https://www.rrc.state.tx.us/media/l1on5x0d/2023-nto-disposal-well-monitoring-reporting-requirements-in-the-permian-basin-2-6-2023.pdf) · [RRC notice to operators, December 19, 2023](https://www.rrc.texas.gov/media/sm5bzzpg/nto-disposal-well-monitoring-reporting-requirements-in-the-permian-basin-12-19-2023.pdf)

**Seismicity**
- [TexNet injection tool notice, 2021](https://rrc.texas.gov/media/zwnay4sj/2021-nto-texnet-volume-reporting-tool-11-03-2021.pdf)
- [RRC Seismicity Response page](https://rrc.texas.gov/oil-and-gas/applications-and-permits/injection-storage-permits/oil-and-gas-waste-disposal/injection-disposal-permit-procedures/seismicity-review/seismicity-response) · [Gardendale response plan (revised)](https://www.rrc.texas.gov/media/mijltmkn/gardendale-operator-led-response-plan-revised.pdf) · [NCR SRA map](https://www.rrc.texas.gov/media/j1xpjhhz/map-sra-northern-culberson-reeves-2022-12-09.pdf) · [RRC 2022 Year in Review](https://issuu.com/txrrc/docs/2022_rrc_year_in_review_1b/s/17732156) · [RRC Energy News, June 2022](https://issuu.com/txrrc/docs/energy_news_june_2022/s/16283200)
- [TexNet catalog address (BEG CISR)](https://cisr.beg.utexas.edu/node/7) · [TexNet catalog CSV export (lesson plan)](https://texnet.beg.utexas.edu/files/outreach/texNet-lessonPlan-seismicityAcrossTexas.pdf) · [TexNet in ComCat](https://news.utexas.edu/2021/03/08/texas-earthquake-system-strengthens-national-network/) · [USGS contributor TX](https://earthquake.usgs.gov/data/catalog/contributors/tx/) · [Dallas News on catalog thresholds](https://dallasnews.com/news/2017/10/20/what-s-shaking-new-online-map-shows-texans-where-earthquakes-strike)

**Frac water and produced water**
- [FracFocus data download](https://www.fracfocus.org/data-download)
- [AAPG Bulletin 2024: Permian produced water](https://archives.datapages.com/data/bulletns/2024/12dec/BLTN24025/bltn24025.html)
- [USGS PWGD v3.0 (ScienceBase)](https://sciencebase.gov/catalog/item/64fa1e71d34ed30c2054ea11) · [USGS announcement](https://www.usgs.gov/news/technical-announcement/usgs-updates-database-oil-and-gas-and-other-energy-wastewaters-23-new)
- [Texas Produced Water Consortium, 2024 report to the Legislature](https://www.depts.ttu.edu/research/tx-water-consortium/TXPWCFINALDRAFT.pdf) · [Texas Tech TAWC newsletter (source of the corrected 8.1 million figure)](https://www.depts.ttu.edu/tawc/news/newsletter/SpringSummer25.pdf) · [Click2Houston: no produced-water reporting](https://www.click2houston.com/news/texas/2024/12/10/recycled-oilfield-water-could-aid-drought-stricken-west-texas/) · [GWPC Produced Water Volumes](https://gwpc.org/?p=1231)

**Groundwater protection**
- [RRC Groundwater Advisory Unit](https://www.rrc.texas.gov/oil-and-gas/applications-and-permits/groundwater-advisory-unit) · [GAU water classes](https://www.searchanddiscovery.com/abstracts/html/2012/90158gcags/abstracts/traylor.htm) · [Surface Casing Estimator (GSA abstract)](https://gsa.confex.com/gsa/2015SC/webprogram/Paper251855.html) · [BEG SCE page](https://www.beg.utexas.edu/sce)

**Produced-water permits and law**
- [TCEQ pending TPDES applications](https://www.tceq.texas.gov/permitting/wastewater/pending-permits/tpdes-applications) · [NGL Red Bluff application](https://www.tceq.texas.gov/downloads/permitting/wastewater/title-iv/tpdes/nglwatersolutionspermianllc-nglredbluffswdfacility-wq0005445000-adminpackage.pdf) · [TPWR TWS Reeves 1 application](https://www.tceq.texas.gov/downloads/permitting/wastewater/title-iv/tpdes/wq0005454000-texaspacificwaterresourcesllc-twsreeves1-reeves-tpdes-adminpackage.pdf/@@download/file/wq0005454000-texaspacificwaterresourcesllc-twsreeves1-reeves-tpdes-adminpackage.pdf) · [Solaris Red Bluff application](https://www.tceq.texas.gov/downloads/permitting/wastewater/title-iv/tpdes/wq0005471000-solariswatermidstreamllc-redbluffproducedwatertreatmentfacility-reeves-tpdes-adminpackage.pdf) · [Select Orla Kessler application](https://www.tceq.texas.gov/downloads/permitting/wastewater/title-iv/tpdes/wq0005495000-selectwatersolutionsllc-orlakesslerswd1-reeves-tpdes-adminpackage.pdf)
- [TCEQ oil and gas wastewater permits](https://www.tceq.texas.gov/assistance/industry/oil-and-gas/oil-and-gas-wastewater-permits) · [Sierra Club comments, September 2026](https://www.sierraclub.org/sites/default/files/2026-08/sc-comments-to-senate-water-2026-9-2.pdf) · [Texas Tribune, April 2024 (Dorchester permit)](https://www.texastribune.org/2024/04/29/texas-treated-produced-water-disposal-discharge-rivers/)
- [Beatty Wozniak: SB 1145 proposed rules](https://www.bwenergylaw.com/blog/2026/05/produced-water-reuse-splits-at-the-permian-basin-texass-tceq-builds-a-permit-pathway-while-new-mexicos-wqcc-reopens-the-reuse-fight/) · [HB 49 bill analysis](https://capitol.texas.gov/tlodocs/89R/analysis/html/HB00049E.htm)
- [Texas Supreme Court case page, 23-0676](https://txcourts.gov/supreme/case-summaries/23-0676-cactus-water-servs-llc-v-cog-operating-llc) · [FNREL summary (citation, rehearing)](https://www.fnrel.org/publications/bookstore/secure/wln3-2025ccc/texlead) · [OGJ on what the opinion left open](https://www.ogj.com/members/article/55306926/cactus-water-services-v-cog-operating-decision-potentially-invites-further-litigation-over-produced-water) · [Liskow summary](https://perspectives.liskow.com/post/102lyzu/texas-supreme-court-rules-produced-water-belongs-to-lessees)

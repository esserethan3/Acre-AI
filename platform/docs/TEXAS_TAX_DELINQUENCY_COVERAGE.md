# Texas property-tax delinquency: statewide coverage

Generated 2026-09-16 from `data/tax_delinquency/sources.yaml` by `platform/delinquency/cli.py coverage`. Do not edit by hand.

## The milestone

Two measurements, and they are not the same measurement. A county that is portal-only is fully RESEARCHED and not yet MACHINE-READABLE; quoting one figure as the other is the mistake this split exists to prevent.

| | Counties | Share | ACRE parcels | Share |
|---|---:|---:|---:|---:|
| **Researched** | 254 / 254 | 100.0% | 6,986,464 | 100.0% |
| Machine-readable (download/API) | 14 | 5.5% | 3,192,539 | 45.7% |
| Ingesting here today | 13 | 5.1% | 3,192,539 | 45.7% |

**NOT_RESEARCHED: 0** — the target is zero. Every Texas county is now in a defensible state.

ACRE holds parcels in 31 counties.

## Seven counts, kept apart

Each row is measured from a different artifact, and a county may sit in several rows at once: Williamson is in the first six, and a county whose file has aged past its `max_age_days` is both ingested and *needing refresh*. No row is inferred from the row above it. The two rows that read licensed, gitignored artifacts (retained bytes, the search index) are marked when they could not be measured where this page was generated.

| Stage | Counties | ACRE parcels | Means |
|---|---:|---:|---|
| Researched | 254 | 6,986,464 | research_status is not NOT_RESEARCHED: a person here fetched the county's official pages and wrote down what they saw |
| Acquisition method verified | 17 | 3,729,050 | a route to the data was seen to work — a bulk file, an API or a per-account portal (CONFIRMED_* in the registry); a portal counts here and nowhere below |
| Data acquired | 14 | 3,192,539 | bytes are on hand: a fetch succeeded in cad_local/.delinquency.json or a file is retained under cad_local/raw/tax_delinquency/<fips>/ |
| Ingested | 14 | 3,192,539 | a QA report exists in reports/tax_delinquency/ with parsed records — the parser has run on the real file |
| Reconciled to the county's own total | 9 | 1,774,197 | the QA report's reconciliation block says ok: our totals equal a figure the county itself states, to the cent |
| Parcel linkage verified | 13 | 3,192,539 | the QA report is publishable — the match gate passed (reject rate and match rate) and records attached to parcels by a verified identifier |
| Results available in ACRE | 9 | 3,192,539 | the index a customer's search reads carries the collector's stamps and is at least as new as the county file, which is at least as new as the artifact |
| Awaiting records, blocked or needing refresh | 232 | 1,993,380 | awaiting records (RECORDS_REQUEST_REQUIRED), BLOCKED, the last fetch failed, or the source date is older than the county's max_age_days — overlaps with every other stage |

All 254 counties are accounted for: every county is in *Researched*, and the 237 that are not in *Acquisition method verified* are PARTIAL, RECORDS_REQUEST_REQUIRED or BLOCKED — the last two are the bulk of *Awaiting records*.

### The sale-list signal, kept apart from the seven

Three delinquent-tax counsel firms publish the properties they have in the foreclosure process. Linebarger Goggan Blair & Sampson lists statewide at taxsales.lgbs.com (scheduled for a tax sale or resale, struck off and held for resale, or listed for a future sale); `cli.py sales` reads it and, for each county it names, matches the listings to parcels and checks every match against the listing's own point. McCreary, Veselka, Bragg & Allen (MVBA) posts a PDF bid sheet per county sold in person each month and an in-trust list per county holding struck-off land at mvbalaw.com; `cli.py sales --provider mvba` reads those, matching on the district's own prop_id crosswalk (the sheets carry no point). Perdue, Brandon, Fielder, Collins & Mott (PBFCM) posts a PDF sale sheet per county sale at pbfcm.com/taxsale.html, each office in its own layout; `cli.py sales --provider pbfcm` reads a county's sheet only under the account rule measured for it in the registry, and a county without one is fetched and not accepted. Each is the *tail* of delinquency: a parcel absent from a list is not thereby current, no county is counted as ingested or checked because of it, a minimum bid is never a balance, and none carries a tax year. A parcel on more than one list is one parcel here.

| Signal | Counties | Parcels named | Means |
|---|---:|---:|---|
| Sale list names parcels, gate passed | 67 | 3,375 | the delinquent-tax counsel's tax-sale list names parcels here and the run's gate passed (reports/tax_delinquency/<fips>_sales_qa.json publishable, at least one listing attached to a parcel) — a partial signal about the parcels it names, not coverage of the county, and not one of the seven |
| …and the stage is in the ACRE index | 10 | — | the index a customer's search reads carries parcel.tax_sale_stage on at least one parcel, and sales artifact → county file → index are in that order of age |

Linebarger: last complete read 2026-09-15, 59 counties, 3,155 parcels; MVBA: last complete read 2026-09-15, 7 counties, 175 parcels; PBFCM: last complete read —, 3 counties, 45 parcels — **the last attempt (2026-09-16) failed and published nothing:** a county document was not accepted; every county's signal stands on its previous read. A match is made on the county's identifier basis (crosswalk, measured rule, registry statement, or verbatim equality); the *Within 2 km* column is proximity corroboration — the listing's geocoded point against the matched parcel's centroid — which can only detach a match, never make one, and is blank where a publisher's list carries no point.

| County | Source | Listings | Attached | Parcels named | Basis | Within 2 km | Gate | In ACRE | Read |
|---|---|---:|---:|---:|---|---:|---|---|---|
| Anderson | Linebarger | 1 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Angelina | Linebarger | 32 | 30 | 30 | crosswalk | 94% | passed | yes | 2026-09-14 |
| Aransas | Linebarger | 6 | 6 | 6 | crosswalk | 100% | passed | yes | 2026-09-15 |
| Atascosa | Linebarger | 64 | 58 | 58 | crosswalk | 94% | passed | yes | 2026-09-14 |
| Bandera | MVBA | 31 | 31 | 28 | crosswalk | — | passed | no: index predates the county file: a search answers from before the stamp (build_index.py --stale) | 2026-09-14 |
| Bee | Linebarger | 4 | 3 | 3 | crosswalk | 100% | passed | no: no index for this county | 2026-09-14 |
| Bexar | Linebarger | 70 | 69 | 69 | rule | 100% | passed | yes | 2026-09-14 |
| Bosque | Linebarger | 18 | 15 | 15 | default | 94% | passed | no: no index for this county | 2026-09-14 |
| Brazoria | PBFCM | 16 | 16 | 16 | rule | — | passed | no: county file predates the artifact: the pass has not stamped it (platform/bulk/delinquency_bulk.py) | 2026-09-16 |
| Brooks | Linebarger | 6 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Brown | MVBA | 27 | 27 | 27 | crosswalk | — | passed | no: no index for this county | 2026-09-14 |
| Caldwell | Linebarger | 4 | 2 | 2 | crosswalk | 100% | passed | no: no index for this county | 2026-09-14 |
| Cameron | Linebarger | 79 | 76 | 76 | rule | 100% | passed | yes | 2026-09-14 |
| Camp | Linebarger | 1 | 1 | 1 | crosswalk | 100% | passed | no: no index for this county | 2026-09-14 |
| Cass | Linebarger | 43 | 42 | 42 | rule | 100% | passed | no: no index for this county | 2026-09-14 |
| Cherokee | Linebarger | 10 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Coleman | Linebarger | 8 | 8 | 8 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Collin | Linebarger | 1 | 1 | 1 | rule | 100% | passed | yes | 2026-09-14 |
| Concho | Linebarger | 2 | 2 | 0 | — | — | not published | no: no sale-list signal | — |
| Dallas | Linebarger | 536 | 511 | 511 | registry | 99% | passed | yes | 2026-09-14 |
| DeWitt | Linebarger | 3 | 3 | 3 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Delta | Linebarger | 2 | 2 | 2 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Duval | Linebarger | 19 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Ector | Linebarger | 48 | 46 | 46 | crosswalk | 98% | passed | no: no index for this county | 2026-09-14 |
| El Paso | Linebarger | 41 | 41 | 41 | default | 100% | passed | yes | 2026-09-14 |
| Ellis | Linebarger | 9 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Erath | Linebarger | 2 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Falls | Linebarger | 11 | 10 | 10 | default | 91% | passed | no: no index for this county | 2026-09-14 |
| Fannin | Linebarger | 6 | 5 | 5 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Fort Bend | Linebarger | 11 | 5 | 0 | — | — | not published | no: no sale-list signal | — |
| Franklin | Linebarger | 2 | 1 | 1 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Freestone | MVBA | 29 | 23 | 20 | rule | — | passed | no: no index for this county | 2026-09-15 |
| Frio | Linebarger | 12 | 10 | 10 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Galveston | Linebarger | 173 | 163 | 163 | rule | 99% | passed | no: index predates the county file: a search answers from before the stamp (build_index.py --stale) | 2026-09-14 |
| Goliad | Linebarger | 1 | 1 | 1 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Gonzales | Linebarger | 13 | 12 | 12 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Gregg | Linebarger | 35 | 1 | 0 | — | — | not published | no: no sale-list signal | — |
| Hamilton | Linebarger | 7 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Hardin | Linebarger | 9 | 1 | 0 | — | — | not published | no: no sale-list signal | — |
| Harris | Linebarger, PBFCM | 430 | 205 | 205 | registry; rule | 99% | passed | no: index predates the county file: a search answers from before the stamp (build_index.py --stale); county file predates the artifact: the pass has not stamped it (platform/bulk/delinquency_bulk.py) | 2026-09-16 |
| Hays | Linebarger | 10 | 6 | 6 | default | 100% | passed | yes | 2026-09-14 |
| Henderson | Linebarger | 13 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Hidalgo | Linebarger, PBFCM | 66 | 66 | 66 | default; rule | 100% | passed | no: index predates the county file: a search answers from before the stamp (build_index.py --stale); county file predates the artifact: the pass has not stamped it (platform/bulk/delinquency_bulk.py) | 2026-09-16 |
| Hill | MVBA | 58 | 58 | 58 | crosswalk | — | passed | no: no index for this county | 2026-09-14 |
| Hopkins | Linebarger | 1 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Houston | Linebarger | 3 | 3 | 3 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Hunt | Linebarger | 66 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Jackson | Linebarger | 17 | 15 | 15 | default | 94% | passed | no: no index for this county | 2026-09-14 |
| Jasper | Linebarger | 143 | 142 | 142 | rule | 99% | passed | no: no index for this county | 2026-09-14 |
| Jefferson | Linebarger | 223 | 221 | 221 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Jim Hogg | Linebarger | 7 | 5 | 0 | — | — | not published | no: no sale-list signal | — |
| Jim Wells | Linebarger | 23 | 22 | 22 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Kaufman | Linebarger | 12 | 11 | 11 | crosswalk | 100% | passed | no: no index for this county | 2026-09-14 |
| Kerr | Linebarger | 9 | 7 | 7 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Kleberg | Linebarger | 7 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| La Salle | Linebarger | 8 | 5 | 5 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Lamar | Linebarger | 31 | 2 | 0 | — | — | not published | no: no sale-list signal | — |
| Lampasas | MVBA | 8 | 5 | 5 | crosswalk | — | passed | no: no index for this county | 2026-09-15 |
| Leon | Linebarger | 84 | 81 | 81 | crosswalk | 99% | passed | no: no index for this county | 2026-09-15 |
| Liberty | Linebarger | 113 | 82 | 82 | rule | 100% | passed | no: no index for this county | 2026-09-14 |
| Limestone | Linebarger | 6 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Live Oak | Linebarger | 30 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Llano | Linebarger | 18 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Madison | Linebarger | 1 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Marion | Linebarger | 22 | 10 | 0 | — | — | not published | no: no sale-list signal | — |
| Mason | MVBA | 7 | 4 | 0 | — | — | not published | no: no sale-list signal | — |
| Matagorda | Linebarger | 36 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Maverick | Linebarger | 14 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| McLennan | Linebarger | 48 | 41 | 41 | default | 87% | passed | no: no index for this county | 2026-09-14 |
| Midland | MVBA | 19 | 18 | 18 | crosswalk | — | passed | no: no index for this county | 2026-09-14 |
| Montague | Linebarger | 7 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Montgomery | Linebarger | 87 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Morris | Linebarger | 6 | 5 | 5 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Navarro | Linebarger | 204 | 188 | 188 | crosswalk | 96% | passed | no: no index for this county | 2026-09-15 |
| Newton | MVBA | 22 | 20 | 19 | crosswalk | — | passed | no: no index for this county | 2026-09-14 |
| Nueces | Linebarger | 48 | 47 | 47 | default | 100% | passed | no: index predates the county file: a search answers from before the stamp (build_index.py --stale) | 2026-09-14 |
| Orange | Linebarger | 223 | 220 | 220 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Panola | Linebarger | 1 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Parker | Linebarger | 9 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Pecos | Linebarger | 1 | 1 | 1 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Polk | Linebarger | 19 | 19 | 19 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Red River | Linebarger | 24 | 12 | 12 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Reeves | Linebarger | 2 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Robertson | Linebarger | 15 | 15 | 15 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Rockwall | Linebarger | 1 | 1 | 0 | — | — | not published | no: no sale-list signal | — |
| Runnels | MVBA | 1 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Rusk | Linebarger | 1 | 1 | 1 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Sabine | Linebarger | 2 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| San Augustine | Linebarger | 1 | 1 | 1 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| San Patricio | Linebarger | 109 | 100 | 100 | crosswalk | 97% | passed | no: no index for this county | 2026-09-14 |
| Shelby | Linebarger | 13 | 12 | 12 | crosswalk | 100% | passed | no: no index for this county | 2026-09-14 |
| Smith | Linebarger | 27 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Starr | Linebarger | 44 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Tarrant | Linebarger | 407 | 389 | 387 | crosswalk | 100% | passed | yes | 2026-09-14 |
| Titus | Linebarger | 4 | 4 | 4 | crosswalk | 100% | passed | no: no index for this county | 2026-09-14 |
| Tom Green | Linebarger | 5 | 5 | 5 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Tyler | Linebarger | 30 | 28 | 28 | default | 93% | passed | no: no index for this county | 2026-09-14 |
| Upshur | Linebarger | 16 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Val Verde | Linebarger | 33 | 31 | 31 | rule | 100% | passed | no: no index for this county | 2026-09-14 |
| Van Zandt | Linebarger | 4 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Victoria | Linebarger | 55 | 45 | 45 | rule | 98% | passed | no: no index for this county | 2026-09-14 |
| Wilson | Linebarger | 4 | 3 | 0 | — | — | not published | no: no sale-list signal | — |
| Wise | Linebarger | 15 | 0 | 0 | — | — | not published | no: no sale-list signal | — |
| Wood | Linebarger | 17 | 15 | 15 | crosswalk | 100% | passed | no: no index for this county | 2026-09-15 |
| Zapata | Linebarger | 11 | 11 | 11 | default | 100% | passed | no: no index for this county | 2026-09-14 |
| Zavala | Linebarger | 15 | 14 | 14 | default | 100% | passed | no: no index for this county | 2026-09-14 |

### Where each county with data on hand stands

Freshness is a separate column from status: a county can be fully published and stale.

| County | Acquired | Ingested | Reconciled | Linkage | In ACRE | Source date | Days old | Limit | Fresh | Last fetch | Waiting because |
|---|---|---|---|---|---|---|---:|---:|---|---|---|
| Angelina | yes | yes | yes | yes | yes | — | — | — | — | 2026-09-14 | — |
| Bell | yes | yes | no | yes | yes | 2026-07-17 | 61 | 120 | yes | 2026-09-12 | — |
| Cameron | yes | yes | no | yes | yes | — | — | — | — | 2026-09-11 | — |
| Collin | yes | yes | yes | yes | yes | — | — | — | — | 2026-09-14 | — |
| Dallas | yes | yes | yes | yes | yes | 2026-09-14 | 2 | — | — | 2026-09-14 | — |
| Denton | yes | yes | yes | yes | yes | 2026-09-08 | 8 | — | — | 2026-09-14 | — |
| Ector | yes | yes | yes | yes | no: no index for this county | 2026-08-20 | 27 | 60 | yes | 2026-09-14 | — |
| Kendall | yes | yes | no | no | no: no delinquency artifact (platform/delinquency/cli.py update) | 2026-08-31 | 16 | 120 | yes | — | the last fetch failed: qa failed |
| Midland | yes | yes | yes | yes | no: no index for this county | 2025-12-31 | 259 | 400 | yes | 2026-09-12 | — |
| Sabine | yes | yes | yes | yes | no: no index for this county | 2026-07-27 | 51 | 400 | yes | 2026-09-12 | — |
| Tarrant | yes | yes | no | yes | yes | — | — | — | — | 2026-09-14 | — |
| Taylor | yes | yes | yes | yes | no: no index for this county | 2026-09-11 | 5 | — | — | 2026-09-12 | — |
| Travis | yes | yes | no | yes | yes | — | — | — | — | 2026-09-11 | — |
| Williamson | yes | yes | yes | yes | yes | 2026-09-08 | 8 | 60 | yes | 2026-09-14 | — |

| Status | Counties | Means |
|---|---:|---|
| CONFIRMED_AUTOMATED | 13 | a verified delinquency source AND ingestion running against it here |
| CONFIRMED_DOWNLOAD | 1 | a verified bulk file of delinquent accounts; ingestion not yet built |
| CONFIRMED_API | 0 | a verified API that returns delinquent tax information |
| CONFIRMED_PORTAL | 3 | the official portal shows delinquency per account; no bulk route confirmed |
| PARTIAL | 6 | some delinquency information exists; countywide completeness unverified |
| RECORDS_REQUEST_REQUIRED | 229 | no usable public electronic bulk source found; PIA request prepared |
| BLOCKED | 2 | a technical or access barrier prevents responsible collection |
| NOT_RESEARCHED | 0 | not yet examined |

A county is only above NOT_RESEARCHED when a URL was actually fetched and what was seen in it is recorded in the registry's `evidence`. Finding a tax website is not a status; establishing that a source exposes DELINQUENCY is.

## What each county's data is worth

Availability and usefulness are different questions. `Access` and `Automation` answer the first; `Semantic`, `Match`, `Reconciled`, `Current year` and `Tax suit` answer the second, and any of them may be UNKNOWN on a county whose file we ingest daily.

| County | Access | Automation | Semantic | Match | Reconciled | Current year | Tax suit | Vendor |
|---|---|---|---|---:|---|---|---|---|
| Angelina | BULK_DOWNLOAD | AUTOMATED | MEDIUM | 68.7% | PASSED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | ACT 'trwfile' delinquent export (CONFIRMED) |
| Bell | BULK_DOWNLOAD | AUTOMATED | MEDIUM | 84.6% | NO_AGGREGATE_PUBLISHED | SOURCE_IS_DELINQUENT_ONLY | NONE_IN_SOURCE | PACS condensed delinquent roll (workbook) (CONFIRMED) |
| Cameron | BULK_DOWNLOAD | AUTOMATED | HIGH | 99.5% | NO_AGGREGATE_PUBLISHED | EXCLUDED_NOT_ASSERTED | POSSIBLE | EZ-TAX 3.6 (CONFIRMED) |
| Collin | BULK_DOWNLOAD | AUTOMATED | HIGH | 76.7% | PASSED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | AM/AR receivable family (PROBABLE) |
| Dallas | BULK_DOWNLOAD | AUTOMATED | HIGH | 71.5% | PASSED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | Dallas TRW (county-built) (CONFIRMED) |
| Denton | BULK_DOWNLOAD | BUILDABLE | MEDIUM | — | NOT_ATTEMPTED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | AM/AR receivable family (PROBABLE) |
| Ector | BULK_DOWNLOAD | AUTOMATED | HIGH | 95.7% | PASSED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | ACT TRW unpaid-balance file (CONFIRMED) |
| Midland | BULK_DOWNLOAD | AUTOMATED | HIGH | 92.2% | PASSED | SOURCE_IS_DELINQUENT_ONLY | CONFIRMED | Collection-system delinquent attorney export (export_dlqatty) (CONFIRMED) |
| Sabine | BULK_DOWNLOAD | AUTOMATED | HIGH | 79.1% | PASSED | SOURCE_IS_DELINQUENT_ONLY | CONFIRMED | Collection-system delinquent attorney export (export_dlqatty) (CONFIRMED) |
| Tarrant | BULK_DOWNLOAD | AUTOMATED | HIGH | 98.2% | PARTIAL | EXCLUDED_NOT_ASSERTED | CONFIRMED | AM/AR receivable family (PROBABLE) |
| Taylor | BULK_DOWNLOAD | AUTOMATED | HIGH | 90.0% | PASSED | SOURCE_IS_DELINQUENT_ONLY | POSSIBLE | True Automation Collection Transfer File 8.0.50.x / 8_1_0_x (CONFIRMED) |
| Travis | BULK_DOWNLOAD | AUTOMATED | LOW | 90.5% | NO_AGGREGATE_PUBLISHED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | Travis delinquent open-data CSV (CONFIRMED) |
| Williamson | BULK_DOWNLOAD | AUTOMATED | HIGH | 86.4% | PASSED | EXCLUDED_NOT_ASSERTED | UNKNOWN | Fixed-Width Data Export (WTAXSaaS / ATC-Orion family) layout 08.21.19 (CONFIRMED) |
| Kendall | BULK_DOWNLOAD | BUILDABLE | HIGH | — | NOT_ATTEMPTED | INCLUDED_COUNTY_ASSERTS | NONE_IN_SOURCE | True Automation PACS condensed delinquent roll (CONFIRMED) |
| Harris | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jefferson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| McLennan | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Bexar | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Comal | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Fort Bend | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Galveston | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Kimble | BULK_DOWNLOAD | NOT_BUILT | MEDIUM | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | True Automation Collection Transfer File (SUSPECTED) |
| Morris | BULK_DOWNLOAD | BUILDABLE | MEDIUM | — | NOT_ATTEMPTED | SOURCE_IS_LEVY_ONLY | NONE_IN_SOURCE | Collector tax roll CSV (Dpi / monthly-PI schema) (PROBABLE) |
| Anderson | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Andrews | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Aransas | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Archer | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Armstrong | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Atascosa | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Austin | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Bailey | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Bandera | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Bastrop | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Baylor | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Bee | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Blanco | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Borden | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Bosque | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Bowie | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Brazoria | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Brazos | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Brewster | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Briscoe | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Brooks | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Brown | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Burleson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Burnet | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Caldwell | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Calhoun | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Callahan | NONE_FOUND | NOT_POSSIBLE | HIGH | — | NOT_ATTEMPTED | SOURCE_IS_LEVY_ONLY | UNKNOWN | — (UNKNOWN) |
| Camp | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Carson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Cass | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Castro | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Chambers | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Cherokee | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Childress | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Clay | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Cochran | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Coke | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Coleman | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Collingsworth | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Colorado | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Comanche | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Concho | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Cooke | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Coryell | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Cottle | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Crane | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Crockett | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Crosby | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Culberson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Dallam | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Dawson | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| DeWitt | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Deaf Smith | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Delta | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Dickens | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Dimmit | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Donley | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Duval | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Eastland | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Edwards | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| El Paso | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Ellis | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Erath | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Falls | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Fannin | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Fayette | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Fisher | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Floyd | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Foard | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Franklin | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Freestone | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Frio | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Gaines | NONE_FOUND | NOT_BUILT | HIGH | — | NOT_ATTEMPTED | SOURCE_IS_LEVY_ONLY | UNKNOWN | — (UNKNOWN) |
| Garza | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Gillespie | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Glasscock | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Goliad | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Gonzales | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Gray | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Gregg | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Grimes | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Guadalupe | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hale | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hall | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hamilton | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Hansford | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Hardeman | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Hardin | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Harrison | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Hartley | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Haskell | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hays | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hemphill | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Henderson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Hidalgo | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hill | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Hockley | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hood | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hopkins | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Houston | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Howard | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Hudspeth | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Hunt | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hutchinson | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Irion | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jack | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jackson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jasper | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Jeff Davis | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jim Hogg | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jim Wells | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Johnson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Jones | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Karnes | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Kaufman | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Kenedy | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Kent | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Kerr | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| King | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Kinney | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Kleberg | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Knox | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| La Salle | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Lamar | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Lamb | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Lampasas | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Lavaca | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Lee | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Leon | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Limestone | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Lipscomb | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Live Oak | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Llano | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Loving | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Lubbock | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Lynn | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Madison | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Marion | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Martin | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Mason | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Matagorda | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Maverick | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| McCulloch | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| McMullen | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Medina | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Menard | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Milam | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Mills | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Mitchell | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Montague | NONE_FOUND | NOT_POSSIBLE | HIGH | — | NOT_ATTEMPTED | SOURCE_IS_LEVY_ONLY | UNKNOWN | — (UNKNOWN) |
| Montgomery | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Moore | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Motley | NONE_FOUND | NOT_BUILT | HIGH | — | NOT_ATTEMPTED | SOURCE_IS_DELINQUENT_ONLY | CONFIRMED | — (UNKNOWN) |
| Nacogdoches | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Navarro | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Newton | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Nolan | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Nueces | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation rate site (NOT a delinquency source) (SUSPECTED) |
| Ochiltree | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Oldham | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Orange | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Palo Pinto | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Panola | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Parker | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Parmer | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Pecos | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Polk | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Potter | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Presidio | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Rains | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Randall | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Reagan | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Real | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Red River | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Reeves | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Refugio | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Roberts | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Robertson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Rockwall | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Runnels | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Rusk | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| San Augustine | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| San Jacinto | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | true_automation (SUSPECTED) |
| San Patricio | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| San Saba | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Schleicher | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Scurry | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Shackelford | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Shelby | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Sherman | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Smith | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Somervell | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Starr | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Stephens | PORTAL | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Sterling | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Stonewall | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Sutton | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Swisher | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Terrell | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Terry | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Throckmorton | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Titus | NONE_FOUND | NOT_POSSIBLE | HIGH | — | NOT_ATTEMPTED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | — (UNKNOWN) |
| Tom Green | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Trinity | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Tyler | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Upshur | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Upton | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Uvalde | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Val Verde | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Van Zandt | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Victoria | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Walker | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Waller | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Ward | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Washington | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Webb | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | go2gov.net (CONFIRMED) |
| Wharton | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Wheeler | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Wichita | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Wilbarger | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Willacy | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Wilson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Winkler | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | tyler (SUSPECTED) |
| Wise | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Wood | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Yoakum | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Young | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | go2gov.net (CONFIRMED) |
| Zapata | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Zavala | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Grayson | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Liberty | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |

`NO_AGGREGATE_PUBLISHED` is not a pass — it means the county publishes nothing to check our total against. `EXCLUDED_NOT_ASSERTED` means the source carries a current-year balance that the county does not call delinquent, and we hold it out rather than claim it. A tax suit is `POSSIBLE` where the only signal is a cause number.

## Researched counties

| County | FIPS | Collector | Source type | Bulk | API | Delinquency confirmed | Status | Confidence | Update | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| Anderson | 48001 | Tommy Cross | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Andrews | 48003 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Angelina | 48005 | Angelina County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | Discovered by the statewide sweep: the only DISCOVERY_HIGH in the first 63 counties probed |
| Aransas | 48007 | Anna Marshall | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 6 Aransas properties under accounts shaped 99999 (6) (digits as 9); ACRE's Aransas |
| Archer | 48009 | Dawn Vieth | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Armstrong | 48011 | Jamie Craig | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Atascosa | 48013 | Loretta Holley | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): the sale list writes the district's prop_id (63 of 64 in the CAD's export); crosswalk |
| Austin | 48015 | Kim Rinn | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Bailey | 48017 | Maria Gonzalez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Bandera | 48019 | Andrea Jankoski | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): MVBA's bid sheet (10 tracts) and the county's land-held-in-trust list (18 suited rows |
| Bastrop | 48021 | Ms. Ellen Owens | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Baylor | 48023 | Jeanette Holub | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Bee | 48025 | Michelle Matus | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): the sale list writes the district's prop_id (4 of 4 in the CAD's export); crosswalk E |
| Bell | 48027 | Tax Appraisal District of Bell County (the CAD collects; the county contracts collection to it) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | A good illustration of why the collector must be identified rather than assumed: in Bell the appraisal district collects, and the delinquent |
| Bexar | 48029 | Bexar County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — the contracted portal is the county's public tax system and per-account balances exist, but it is not yet verified that the portal |
| Blanco | 48031 | Kristen Spies | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Borden | 48033 | Benny Allison | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Bosque | 48035 | Arlene Swiney | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Bowie | 48037 | Josh Davis | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Brazoria | 48039 | Brazoria County Tax Assessor-Collector | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | Second-largest unresearched county in ACRE |
| Brazos | 48041 | Melissa Leonard | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Brewster | 48043 | Sylvia Vega | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Briscoe | 48045 | Jon Etta Ziegler | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Brooks | 48047 | Sheriff Benny Martinez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Brown | 48049 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): MVBA's in-trust list (27 tracts, each struck off at an earlier sale on the date the s |
| Burleson | 48051 | Jessica Lucero | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Burnet | 48053 | DeAnne Fisher | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Caldwell | 48055 | Debbie Sanders | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): the sale list writes the district's prop_id for 2 of its 4 listings (the other two ar |
| Calhoun | 48057 | Kerri Boyd | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Callahan | 48059 | — | printed_roll_pdf | yes | no | no | RECORDS_REQUEST_REQUIRED | HIGH | UNKNOWN | Callahan CAD publishes a 'Tax Roll' for each year 2020-2025 from its front-page menu |
| Cameron | 48061 | Cameron County Tax Office (Tax Assessor-Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Tenth-largest county in ACRE (175,338 parcels) |
| Camp | 48063 | Mary Huffman | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): the sale list writes the district's prop_id (1 of 1); crosswalk EXACT; 1 attached, wi |
| Carson | 48065 | Ashley Montgomery | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Cass | 48067 | Angela Young | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Castro | 48069 | Connie Gilbreath | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Chambers | 48071 | Laurie Payton | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Cherokee | 48073 | Shonda Potter | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Childress | 48075 | Kathy Dobbs | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Clay | 48077 | Patti Jackson | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Cochran | 48079 | Dixie Mendoza | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Coke | 48081 | Gina Williams | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Coleman | 48083 | Jamie Dodgen | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Collin | 48085 | Collin County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | Real property only: accounts are filtered to the R prefix, so business personal property and mineral accounts cannot attach to a land parcel |
| Collingsworth | 48087 | Sharon Sherwood | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Colorado | 48089 | Melinda Zajicek | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Comal | 48091 | Comal County Tax Assessor-Collector | RECORDS_REQUEST | no | no | partial | PARTIAL | HIGH | UNKNOWN | PARTIAL pending a successful fetch |
| Comanche | 48093 | Grace Everhart | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Concho | 48095 | Brent Frazier | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Cooke | 48097 | Brandy Ann Carr | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Coryell | 48099 | Justin Carothers | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Cottle | 48101 | Kayla Box | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Crane | 48103 | Judy Crumrine | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Crockett | 48105 | Michelle Medley | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Crosby | 48107 | Michele Cook | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Culberson | 48109 | Aida Balcazar | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Dallam | 48111 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Dallas | 48113 | Dallas County Tax Office (Tax Assessor/Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Delinquency is established by the COUNTY'S OWN documented rule (DUE-DATE in the past with a remaining balance), not by inferring debt from a |
| Dawson | 48115 | Yvonne Moreno | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| DeWitt | 48123 | Ashley Mraz | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 3 DeWitt properties under accounts shaped 99999-99999-99999 (3) (digits as 9); ACR |
| Deaf Smith | 48117 | Gina Nunez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Delta | 48119 | Dawn Moody | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST CROSSWALK (2026-09-14): 0 of 2 live listings matched through the district's export crosswalk (cad_local/crosswalks/Delta |
| Denton | 48121 | Denton County Tax Assessor/Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Source quality is HIGH and independent of the matching problem: a dedicated weekly delinquent roll with full per-year per-unit detail and th |
| Dickens | 48125 | Rhonda Brendle | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Dimmit | 48127 | Mary E. Sandoval | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Donley | 48129 | Kristy Christopher | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Duval | 48131 | Robert Elizondo | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Eastland | 48133 | Andrea May | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Ector | 48135 | — | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | MONTHLY | ACT TRW, PUBLISHED UNDER A DIFFERENT NAME |
| Edwards | 48137 | Mistee Splawn | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| El Paso | 48141 | El Paso Consolidated Tax Office | paid_records_request | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | El Paso is a CONSOLIDATED tax office, not a county assessor-collector — the collector for the city, county and several districts together |
| Ellis | 48139 | Ellis County Tax Assessor-Collector (Richard Rozier) | records_request_product | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | Fee is cost recovery under the PIA, not a vendor licence, so this stays inside the free-source rule |
| Erath | 48143 | Valerie Stephen | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Falls | 48145 | Kayci Nehring | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Fannin | 48147 | Amber Sutherland | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Fayette | 48149 | Sylvia Mendoza | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Fisher | 48151 | Jonnye Lu Speck | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Floyd | 48153 | Priscilla De Hoyos | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Foard | 48155 | Perry Shaw | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Fort Bend | 48157 | Fort Bend County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — actweb |
| Franklin | 48159 | Melissa McSwain Clawson | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 2 Franklin properties under accounts shaped 99999-99999-99999 (2) (digits as 9); A |
| Freestone | 48161 | Daniel Ralstin | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | MVBA SALE LIST (2026-09-14): MVBA's October 2026 bid sheet names 22 tracts under 29 accounts (46729000001, 00456-00039-04000-000000 …), none |
| Frio | 48163 | Anna Alaniz | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Gaines | 48165 | — | appraisal_roll_only | yes | no | no | RECORDS_REQUEST_REQUIRED | HIGH | UNKNOWN | Thirteen pages read, twelve of them about property tax |
| Galveston | 48167 | Galveston County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — acttax portal linked from the county's Lookup/Pay Property Taxes page |
| Garza | 48169 | Nancy Wallace | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Gillespie | 48171 | Carol Rode Durst | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Glasscock | 48173 | Tina Flores | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Goliad | 48175 | Michelle Garcia | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 1 Goliad property under accounts shaped 9999999999999999 (1) (digits as 9); ACRE's |
| Gonzales | 48177 | Crystal Cedillo | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 12 Gonzales properties under accounts shaped 99999-99999-99999-999999 (13) (digits |
| Gray | 48179 | Christie Johnson | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Grayson | 48181 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Gregg | 48183 | Michelle Terry | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Grimes | 48185 | Mary Ann Waters | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Guadalupe | 48187 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hale | 48189 | Israel Flores | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hall | 48191 | Teresa Altman | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hamilton | 48193 | Terry Short | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hansford | 48195 | Linda Cummings | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hardeman | 48197 | Jan Evans | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hardin | 48199 | Steve Smith | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | 

SALE-LIST CROSSWALK (2026-09-14): 11 |
| Harris | 48201 | Harris County Tax Assessor-Collector | official_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | Delinquency IS exposed per account, so the source is confirmed as a portal; countywide bulk coverage is not |
| Harrison | 48203 | Elizabeth Cook | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hartley | 48205 | Chanze Fowler | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Haskell | 48207 | Connie Benton | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hays | 48209 | Hays County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Nothing published; a request to the assessor-collector is the route |
| Hemphill | 48211 | Chris Jackson | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Henderson | 48213 | Peggy Goodall | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hidalgo | 48215 | Hidalgo County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Weakly researched: the tax assessor-collector's own site was not reached directly |
| Hill | 48217 | Krystal Hightower | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): MVBA's bid sheet writes the district's prop_id (58 of 58 in Hill CAD's export); cross |
| Hockley | 48219 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hood | 48221 | Andrea Ferguson | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hopkins | 48223 | Chasity Campbell | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Houston | 48225 | James Angerstein | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 3 Houston properties under accounts shaped R99999 (2) and R9999 (1) (digits as 9); |
| Howard | 48227 | Tiffany Sayles | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hudspeth | 48229 | Patricia Rose | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hunt | 48231 | Randy Wineinger | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hutchinson | 48233 | Carrie Kimmell | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Irion | 48235 | Joyce Gray | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jack | 48237 | Trasi Ogle | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jackson | 48239 | Monica Foster | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jasper | 48241 | Joe Hawthorn | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jeff Davis | 48243 | Sheriff Victor Lopez | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jefferson | 48245 | Jefferson County Tax Assessor-Collector (Kate Carroll) | account_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN |  |
| Jim Hogg | 48247 | Norma Liza S. Hinojosa | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 7 Jim Hogg properties under accounts shaped 999999999999999999999 (7) (digits as 9 |
| Jim Wells | 48249 | Mary C. Lozano | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Johnson | 48251 | Johnson County Tax Assessor-Collector (Scott Porter) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jones | 48253 | Gloria Little | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Karnes | 48255 | Tammy Braudaway | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kaufman | 48257 | Kaufman County Tax Assessor-Collector (Teressa Floyd) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): the sale list writes the district's prop_id (11 of 12 in the CAD's export); crosswalk |
| Kendall | 48259 | — | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | UNKNOWN | Found only because relabel recovered the county's own link text: the file is called KENDALL-COUNTY-AS-OF-8-31-26 |
| Kenedy | 48261 | Irma Longoria | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kent | 48263 | William D. Scogin | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kerr | 48265 | Bob Reeves | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kimble | 48267 | — | bulk_download | yes | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL rather than CONFIRMED_DOWNLOAD because what is published is FOUR YEARS OLD |
| King | 48269 | Amy McCauley | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kinney | 48271 | Martha Pena-Padron | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kleberg | 48273 | Maria Valadez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Knox | 48275 | Penny Eaton | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| La Salle | 48283 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lamar | 48277 | Brooke Hill | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lamb | 48279 | Tammy Kirkland | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lampasas | 48281 | Betty Salinas | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | MVBA SALE LIST (2026-09-14): MVBA's October 2026 bid sheet names 7 tracts under twelve-digit zero-padded accounts (000000000068 …), the dist |
| Lavaca | 48285 | Deborah Sevcik | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lee | 48287 | David Matthijetz, AAP | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Leon | 48289 | Victoria Willis | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 84 Leon properties under accounts shaped 99999999999999999999 (83) and 99999999999 |
| Liberty | 48291 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Limestone | 48293 | Stacy Hall | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lipscomb | 48295 | Raelene Copeland | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Live Oak | 48297 | Deanna Atkinson | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Llano | 48299 | Kris Fogelberg | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Loving | 48301 | David Landersman | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lubbock | 48303 | Lubbock County Tax Assessor-Collector | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | Paid aggregators advertise a Lubbock delinquent list; a paid vendor is not taken as a source for this layer |
| Lynn | 48305 | Kathy Grant | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Madison | 48313 | Karen Lane | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Marion | 48315 | Karen Jones | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 22 Marion properties under accounts shaped 9999999 (22) (digits as 9); ACRE's Mari |
| Martin | 48317 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Mason | 48319 | Sheriff Joe Lancaster | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | MVBA SALE LIST (2026-09-14): MVBA's October 2026 bid sheet names 5 tracts under 7 accounts (2501, 10389, 1795 …); 4 of 7 equal an ACRE apn v |
| Matagorda | 48321 | Becky Cook | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Maverick | 48323 | Ruben Montemayor | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| McCulloch | 48307 | Silvia Campos | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| McLennan | 48309 | McLennan County Tax Assessor-Collector | account_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | GovEase handles the county's tax SALES |
| McMullen | 48311 | Bessilia Guerrero | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Medina | 48325 | Melissa Lutz | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Menard | 48327 | Tim Powell | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Midland | 48329 | — | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | MEDIUM | ANNUALLY | The file exists, is current to January 2026, and is named unambiguously |
| Milam | 48331 | Melissa Fritz | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Mills | 48333 | Lori King | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Mitchell | 48335 | Teresa Hughes | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Montague | 48337 | — | printed_roll_pdf | yes | no | no | RECORDS_REQUEST_REQUIRED | HIGH | UNKNOWN | The same product Callahan publishes, from an unrelated county on an unrelated host — see the printed_taxroll_pdf vendor family |
| Montgomery | 48339 | Montgomery County Tax Office | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | No bulk delinquent roll found on the tax office site |
| Moore | 48341 | Chris Rivera | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Morris | 48343 | — | BULK_FILE | yes | no | partial | PARTIAL | HIGH | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 6 Morris properties under accounts shaped 99999999999999 (6) (digits as 9); ACRE's |
| Motley | 48345 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Nacogdoches | 48347 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Navarro | 48349 | Mike Dowd | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 204 Navarro properties under accounts shaped 99999 (196) and R99999 (8) (digits as |
| Newton | 48351 | Tracy M Noble | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): MVBA's bid sheet writes the geo_id and the prop_id side by side (000565-001000/18953) |
| Nolan | 48353 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Nueces | 48355 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Ochiltree | 48357 | Angel Hernandez | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Oldham | 48359 | Adriana Cano | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Orange | 48361 | Octavia Guzman | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Palo Pinto | 48363 | Margaret Griffith | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Panola | 48365 | Holly Gibbs | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 1 Panola property under accounts shaped 99999 (1) (digits as 9); ACRE's Panola apn |
| Parker | 48367 | Parker County Tax Assessor-Collector (Jenny Gentry) | — | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN |  |
| Parmer | 48369 | Awyna Sanchez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Pecos | 48371 | Veronica Bernal | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 1 Pecos property under accounts shaped 99999-99999-99999-999999 (1) (digits as 9); |
| Polk | 48373 | Tatum White | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Potter | 48375 | Thomas Warren | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Presidio | 48377 | Nancy Valdez Arevalo | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Rains | 48379 | Sheila Floyd | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Randall | 48381 | Christina McMurray | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Reagan | 48383 | Cynthia Aguilar | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Real | 48385 | Terrie Pendley | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Red River | 48387 | Tonya R. Martin | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Reeves | 48389 | Sandra Soto | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Refugio | 48391 | Liz Kelley | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Roberts | 48393 | Hether Williams | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Robertson | 48395 | Michael Brewer | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Rockwall | 48397 | Kim Sweet | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Runnels | 48399 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | MVBA SALE LIST (2026-09-14): MVBA's in-trust list names one struck-off property (struck off 2023-04-04) under an R-prefixed account; Runnels |
| Rusk | 48401 | Nesha Partin | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 1 Rusk property under accounts shaped 99999-99999-99999-999999 (1) (digits as 9);  |
| Sabine | 48403 | — | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | MEDIUM | UNKNOWN | The county publishes no layout and no totals, so column meanings rest on their headers |
| San Augustine | 48405 | Regina Barthol | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 1 San Augustine property under accounts shaped 99999-99999-99999-999999 (1) (digit |
| San Jacinto | 48407 | Betty Davis | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| San Patricio | 48409 | Marcela Thormaehlen | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): the sale list writes the district's prop_id (96 of 109 in the CAD's export; the five- |
| San Saba | 48411 | Sheriff David Jenkins | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Schleicher | 48413 | Vanessa Covarrubiaz | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Scurry | 48415 | Jana Young | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Shackelford | 48417 | Edward Miller | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Shelby | 48419 | Debora Riley | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | CROSSWALK FROM THE DISTRICT'S OWN EXPORT (2026-09-14): the sale list writes the district's twelve-digit zero-padded prop_id (12 of 13); cros |
| Sherman | 48421 | Kalee Flippin | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Smith | 48423 | Smith County Tax Assessor-Collector | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Somervell | 48425 | April Gann | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Starr | 48427 | Ameida Salinas | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Stephens | 48429 | — | — | — | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Sterling | 48431 | Ellen Clark | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Stonewall | 48433 | Lacy English | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Sutton | 48435 | Kathy Marshall | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Swisher | 48437 | Deborah Lemons | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Tarrant | 48439 | Tarrant County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Best-documented delinquency source found so far — an explicit Delinquency Date, lawsuit number, judgment date, bankruptcy number, deferral w |
| Taylor | 48441 | — | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | A NEW VENDOR FAMILY, NOT JUST A COUNTY |
| Terrell | 48443 | Thad Cleveland | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Terry | 48445 | Rexann Wilkes Furlow | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Throckmorton | 48447 | Glen Whitfield | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Titus | 48449 | — | scanned_struck_off_list | no | no | no | RECORDS_REQUEST_REQUIRED | HIGH | UNKNOWN | Titus CAD's front page links six documents |
| Tom Green | 48451 | Becky Robles | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Travis | 48453 | Travis County Tax Office | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | COMPLETENESS NOT INDEPENDENTLY VERIFIED |
| Trinity | 48455 | Nancy Shanafelt | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Tyler | 48457 | Melissa Carson | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Upshur | 48459 | Luana Howell | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Upton | 48461 | Monica Zarate | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Uvalde | 48463 | Rita Verstuyft | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Val Verde | 48465 | Elodia Garcia | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Van Zandt | 48467 | Misty Stanberry | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Victoria | 48469 | Ashley Hernandez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Walker | 48471 | Diana L. McRae | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Waller | 48473 | Carolyn Miedke | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Ward | 48475 | Vicki Heflin | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Washington | 48477 | Cheryl Gaskamp | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Webb | 48479 | Webb County Tax Assessor-Collector (Patricia Barrera) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Wharton | 48481 | Cindy Hernandez | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Wheeler | 48483 | Cindy Brown | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Wichita | 48485 | Tommy Smyth | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Wilbarger | 48487 | Tissha Taylor | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Willacy | 48489 | Melissa Muniz | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Williamson | 48491 | Williamson County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | MEDIUM | UNKNOWN | CONFIRMED_DOWNLOAD on a verified file that was actually fetched and opened |
| Wilson | 48493 | Dawn Polasek Barnett | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | 

SALE-LIST CROSSWALK (2026-09-14): Through the district's export crosswalk (27,325 prop_ids, 97 |
| Winkler | 48495 | Minerva Soltero | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Wise | 48497 | Monte S. Shaw | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Wood | 48499 | Angie Luman | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | SALE-LIST NAMESPACE (2026-09-15): Linebarger's list names 17 Wood properties under accounts shaped R99999 (16) and 99999 (1) (digits as 9);  |
| Yoakum | 48501 | Ann Saxon | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Young | 48503 | Christina Centers | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Zapata | 48505 | Delia Mendoza | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Zavala | 48507 | Rosario Benavidez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |

## Not yet researched (0)

0 of them hold ACRE parcels and are worked first. `cli.py next` gives the queue; the registry is the checkpoint, so a run resumes rather than restarting.

Next twenty: Bexar, Fort Bend, Galveston, El Paso, Hidalgo, Montgomery, Brazoria, Nueces, Lubbock, Hays, Ellis, Parker, Anderson, Atascosa, Bandera, Aransas, Comanche, Andrews, Archer, Bailey

<details><summary>All unresearched counties</summary>



</details>

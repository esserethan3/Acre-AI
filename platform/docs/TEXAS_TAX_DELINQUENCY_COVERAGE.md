# Texas property-tax delinquency: statewide coverage

Generated 2026-09-11 from `data/tax_delinquency/sources.yaml` by `platform/delinquency/cli.py coverage`. Do not edit by hand.

## The milestone

Two measurements, and they are not the same measurement. A county that is portal-only is fully RESEARCHED and not yet MACHINE-READABLE; quoting one figure as the other is the mistake this split exists to prevent.

| | Counties | Share | ACRE parcels | Share |
|---|---:|---:|---:|---:|
| **Researched** | 32 / 254 | 12.6% | 7,820,184 | 64.5% |
| Machine-readable (download/API) | 9 | 3.5% | 3,179,782 | 26.2% |
| Ingesting here today | 5 | 2.0% | 1,691,623 | 14.0% |

**NOT_RESEARCHED: 222** — the target is zero. 222 counties remain unexamined.

ACRE holds parcels in 253 counties.

| Status | Counties | Means |
|---|---:|---|
| CONFIRMED_AUTOMATED | 5 | a verified delinquency source AND ingestion running against it here |
| CONFIRMED_DOWNLOAD | 4 | a verified bulk file of delinquent accounts; ingestion not yet built |
| CONFIRMED_API | 0 | a verified API that returns delinquent tax information |
| CONFIRMED_PORTAL | 3 | the official portal shows delinquency per account; no bulk route confirmed |
| PARTIAL | 4 | some delinquency information exists; countywide completeness unverified |
| RECORDS_REQUEST_REQUIRED | 10 | no usable public electronic bulk source found; PIA request prepared |
| BLOCKED | 6 | a technical or access barrier prevents responsible collection |
| NOT_RESEARCHED | 222 | not yet examined |

A county is only above NOT_RESEARCHED when a URL was actually fetched and what was seen in it is recorded in the registry's `evidence`. Finding a tax website is not a status; establishing that a source exposes DELINQUENCY is.

## What each county's data is worth

Availability and usefulness are different questions. `Access` and `Automation` answer the first; `Semantic`, `Match`, `Reconciled`, `Current year` and `Tax suit` answer the second, and any of them may be UNKNOWN on a county whose file we ingest daily.

| County | Access | Automation | Semantic | Match | Reconciled | Current year | Tax suit | Vendor |
|---|---|---|---|---:|---|---|---|---|
| Angelina | BULK_DOWNLOAD | AUTOMATED | MEDIUM | 68.7% | NOT_ATTEMPTED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | ACT 'trwfile' delinquent export (CONFIRMED) |
| Cameron | BULK_DOWNLOAD | AUTOMATED | HIGH | 99.5% | PARTIAL | EXCLUDED_NOT_ASSERTED | POSSIBLE | EZ-TAX 3.6 (CONFIRMED) |
| Collin | BULK_DOWNLOAD | AUTOMATED | HIGH | 76.7% | PASSED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | AM/AR receivable family (PROBABLE) |
| Dallas | BULK_DOWNLOAD | AUTOMATED | HIGH | 71.5% | NO_AGGREGATE_PUBLISHED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | Dallas TRW (county-built) (CONFIRMED) |
| Travis | BULK_DOWNLOAD | AUTOMATED | MEDIUM | 90.5% | NOT_ATTEMPTED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | Travis delinquent open-data CSV (CONFIRMED) |
| Bell | BULK_DOWNLOAD | BUILDABLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | AM/AR receivable family (SUSPECTED) |
| Denton | BULK_DOWNLOAD | BUILDABLE | MEDIUM | — | NOT_ATTEMPTED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | AM/AR receivable family (PROBABLE) |
| Tarrant | BULK_DOWNLOAD | BUILDABLE | MEDIUM | — | NOT_ATTEMPTED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | AM/AR receivable family (PROBABLE) |
| Williamson | BULK_DOWNLOAD | BUILDABLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Harris | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jefferson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| McLennan | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Bexar | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Comal | UNKNOWN | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Fort Bend | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Galveston | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| El Paso | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Ellis | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Hays | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hidalgo | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Johnson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Kaufman | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Montgomery | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Parker | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Smith | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Webb | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | go2gov.net (CONFIRMED) |
| Brazoria | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Grayson | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Guadalupe | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Liberty | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Lubbock | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Nueces | BLOCKED | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation rate site (NOT a delinquency source) (SUSPECTED) |

`NO_AGGREGATE_PUBLISHED` is not a pass — it means the county publishes nothing to check our total against. `EXCLUDED_NOT_ASSERTED` means the source carries a current-year balance that the county does not call delinquent, and we hold it out rather than claim it. A tax suit is `POSSIBLE` where the only signal is a cause number.

## Researched counties

| County | FIPS | Collector | Source type | Bulk | API | Delinquency confirmed | Status | Confidence | Update | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| Angelina | 48005 | Angelina County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | Discovered by the statewide sweep: the only DISCOVERY_HIGH in the first 63 counties probed |
| Bell | 48027 | Tax Appraisal District of Bell County (the CAD collects; the county contracts collection to it) | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | UNKNOWN | A good illustration of why the collector must be identified rather than assumed: in Bell the appraisal district collects, and the delinquent |
| Bexar | 48029 | Bexar County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — the contracted portal is the county's public tax system and per-account balances exist, but it is not yet verified that the portal |
| Brazoria | 48039 | Brazoria County Tax Assessor-Collector | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN | Second-largest unresearched county in ACRE |
| Cameron | 48061 | Cameron County Tax Office (Tax Assessor-Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Tenth-largest county in ACRE (175,338 parcels) |
| Collin | 48085 | Collin County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | Real property only: accounts are filtered to the R prefix, so business personal property and mineral accounts cannot attach to a land parcel |
| Comal | 48091 | Comal County Tax Assessor-Collector | official_page | — | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL pending a successful fetch |
| Dallas | 48113 | Dallas County Tax Office (Tax Assessor/Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Delinquency is established by the COUNTY'S OWN documented rule (DUE-DATE in the past with a remaining balance), not by inferring debt from a |
| Denton | 48121 | Denton County Tax Assessor/Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | WEEKLY | Source quality is HIGH and independent of the matching problem: a dedicated weekly delinquent roll with full per-year per-unit detail and th |
| El Paso | 48141 | El Paso Consolidated Tax Office | paid_records_request | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | El Paso is a CONSOLIDATED tax office, not a county assessor-collector — the collector for the city, county and several districts together |
| Ellis | 48139 | Ellis County Tax Assessor-Collector (Richard Rozier) | records_request_product | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | Fee is cost recovery under the PIA, not a vendor licence, so this stays inside the free-source rule |
| Fort Bend | 48157 | Fort Bend County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — actweb |
| Galveston | 48167 | Galveston County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — acttax portal linked from the county's Lookup/Pay Property Taxes page |
| Grayson | 48181 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Guadalupe | 48187 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Harris | 48201 | Harris County Tax Assessor-Collector | official_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | Delinquency IS exposed per account, so the source is confirmed as a portal; countywide bulk coverage is not |
| Hays | 48209 | Hays County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Nothing published; a request to the assessor-collector is the route |
| Hidalgo | 48215 | Hidalgo County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Weakly researched: the tax assessor-collector's own site was not reached directly |
| Jefferson | 48245 | Jefferson County Tax Assessor-Collector (Kate Carroll) | account_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN |  |
| Johnson | 48251 | Johnson County Tax Assessor-Collector (Scott Porter) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kaufman | 48257 | Kaufman County Tax Assessor-Collector (Teressa Floyd) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Liberty | 48291 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Lubbock | 48303 | Lubbock County Tax Assessor-Collector | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN | Paid aggregators advertise a Lubbock delinquent list; a paid vendor is not taken as a source for this layer |
| McLennan | 48309 | McLennan County Tax Assessor-Collector | account_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | GovEase handles the county's tax SALES |
| Montgomery | 48339 | Montgomery County Tax Office | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | No bulk delinquent roll found on the tax office site |
| Nueces | 48355 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Parker | 48367 | Parker County Tax Assessor-Collector (Jenny Gentry) | — | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN |  |
| Smith | 48423 | Smith County Tax Assessor-Collector | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Tarrant | 48439 | Tarrant County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | WEEKLY | Best-documented delinquency source found so far — an explicit Delinquency Date, lawsuit number, judgment date, bankruptcy number, deferral w |
| Travis | 48453 | Travis County Tax Office | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | COMPLETENESS NOT INDEPENDENTLY VERIFIED |
| Webb | 48479 | Webb County Tax Assessor-Collector (Patricia Barrera) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Williamson | 48491 | Williamson County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | MEDIUM | UNKNOWN | CONFIRMED_DOWNLOAD on a verified file that was actually fetched and opened |

## Not yet researched (222)

221 of them hold ACRE parcels and are worked first. `cli.py next` gives the queue; the registry is the checkpoint, so a run resumes rather than restarting.

Next twenty: Henderson, Ector, Brazos, Midland, Hunt, Taylor, Randall, Tom Green, Gregg, Wichita, Polk, Bastrop, Potter, Bowie, Rockwall, Hood, Burnet, Wise, Harrison, Orange

<details><summary>All unresearched counties</summary>

Anderson, Andrews, Aransas, Archer, Armstrong, Atascosa, Austin, Bailey, Bandera, Bastrop, Baylor, Bee, Blanco, Borden, Bosque, Bowie, Brazos, Brewster, Briscoe, Brooks, Brown, Burleson, Burnet, Caldwell, Calhoun, Callahan, Camp, Carson, Cass, Castro, Chambers, Cherokee, Childress, Clay, Cochran, Coke, Coleman, Collingsworth, Colorado, Comanche, Concho, Cooke, Coryell, Cottle, Crane, Crockett, Crosby, Culberson, Dallam, Dawson, DeWitt, Deaf Smith, Delta, Dickens, Dimmit, Donley, Duval, Eastland, Ector, Edwards, Erath, Falls, Fannin, Fayette, Fisher, Floyd, Foard, Franklin, Freestone, Frio, Gaines, Garza, Gillespie, Glasscock, Goliad, Gonzales, Gray, Gregg, Grimes, Hale, Hall, Hamilton, Hansford, Hardeman, Hardin, Harrison, Hartley, Haskell, Hemphill, Henderson, Hill, Hockley, Hood, Hopkins, Houston, Howard, Hudspeth, Hunt, Hutchinson, Irion, Jack, Jackson, Jasper, Jeff Davis, Jim Hogg, Jim Wells, Jones, Karnes, Kendall, Kenedy, Kent, Kerr, Kimble, King, Kinney, Kleberg, Knox, La Salle, Lamar, Lamb, Lampasas, Lavaca, Lee, Leon, Limestone, Lipscomb, Live Oak, Llano, Loving, Lynn, Madison, Marion, Martin, Mason, Matagorda, Maverick, McCulloch, McMullen, Medina, Menard, Midland, Milam, Mills, Mitchell, Montague, Moore, Morris, Motley, Nacogdoches, Navarro, Newton, Nolan, Ochiltree, Oldham, Orange, Palo Pinto, Panola, Parmer, Pecos, Polk, Potter, Presidio, Rains, Randall, Reagan, Real, Red River, Reeves, Refugio, Roberts, Robertson, Rockwall, Runnels, Rusk, Sabine, San Augustine, San Jacinto, San Patricio, San Saba, Schleicher, Scurry, Shackelford, Shelby, Sherman, Somervell, Starr, Stephens, Sterling, Stonewall, Sutton, Swisher, Taylor, Terrell, Terry, Throckmorton, Titus, Tom Green, Trinity, Tyler, Upshur, Upton, Uvalde, Val Verde, Van Zandt, Victoria, Walker, Waller, Ward, Washington, Wharton, Wheeler, Wichita, Wilbarger, Willacy, Wilson, Winkler, Wise, Wood, Yoakum, Young, Zapata, Zavala

</details>

# Texas property-tax delinquency: statewide coverage

Generated 2026-09-11 from `data/tax_delinquency/sources.yaml` by `platform/delinquency/cli.py coverage`. Do not edit by hand.

## The milestone

Two measurements, and they are not the same measurement. A county that is portal-only is fully RESEARCHED and not yet MACHINE-READABLE; quoting one figure as the other is the mistake this split exists to prevent.

| | Counties | Share | ACRE parcels | Share |
|---|---:|---:|---:|---:|
| **Researched** | 109 / 254 | 42.9% | 9,378,700 | 77.4% |
| Machine-readable (download/API) | 13 | 5.1% | 3,411,278 | 28.1% |
| Ingesting here today | 6 | 2.4% | 2,381,461 | 19.6% |

**NOT_RESEARCHED: 145** — the target is zero. 145 counties remain unexamined.

ACRE holds parcels in 253 counties.

| Status | Counties | Means |
|---|---:|---|
| CONFIRMED_AUTOMATED | 6 | a verified delinquency source AND ingestion running against it here |
| CONFIRMED_DOWNLOAD | 7 | a verified bulk file of delinquent accounts; ingestion not yet built |
| CONFIRMED_API | 0 | a verified API that returns delinquent tax information |
| CONFIRMED_PORTAL | 3 | the official portal shows delinquency per account; no bulk route confirmed |
| PARTIAL | 5 | some delinquency information exists; countywide completeness unverified |
| RECORDS_REQUEST_REQUIRED | 82 | no usable public electronic bulk source found; PIA request prepared |
| BLOCKED | 6 | a technical or access barrier prevents responsible collection |
| NOT_RESEARCHED | 145 | not yet examined |

A county is only above NOT_RESEARCHED when a URL was actually fetched and what was seen in it is recorded in the registry's `evidence`. Finding a tax website is not a status; establishing that a source exposes DELINQUENCY is.

## What each county's data is worth

Availability and usefulness are different questions. `Access` and `Automation` answer the first; `Semantic`, `Match`, `Reconciled`, `Current year` and `Tax suit` answer the second, and any of them may be UNKNOWN on a county whose file we ingest daily.

| County | Access | Automation | Semantic | Match | Reconciled | Current year | Tax suit | Vendor |
|---|---|---|---|---:|---|---|---|---|
| Angelina | BULK_DOWNLOAD | AUTOMATED | MEDIUM | 68.7% | NOT_ATTEMPTED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | ACT 'trwfile' delinquent export (CONFIRMED) |
| Cameron | BULK_DOWNLOAD | AUTOMATED | HIGH | 99.5% | PARTIAL | EXCLUDED_NOT_ASSERTED | POSSIBLE | EZ-TAX 3.6 (CONFIRMED) |
| Collin | BULK_DOWNLOAD | AUTOMATED | HIGH | 76.7% | PASSED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | AM/AR receivable family (PROBABLE) |
| Dallas | BULK_DOWNLOAD | AUTOMATED | HIGH | 71.5% | NO_AGGREGATE_PUBLISHED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | Dallas TRW (county-built) (CONFIRMED) |
| Tarrant | BULK_DOWNLOAD | AUTOMATED | HIGH | 27.7% | PARTIAL | EXCLUDED_NOT_ASSERTED | CONFIRMED | AM/AR receivable family (PROBABLE) |
| Travis | BULK_DOWNLOAD | AUTOMATED | LOW | 90.5% | NOT_ATTEMPTED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | Travis delinquent open-data CSV (CONFIRMED) |
| Bell | BULK_DOWNLOAD | BUILDABLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | AM/AR receivable family (SUSPECTED) |
| Denton | BULK_DOWNLOAD | BUILDABLE | MEDIUM | — | NOT_ATTEMPTED | SOURCE_IS_DELINQUENT_ONLY | UNKNOWN | AM/AR receivable family (PROBABLE) |
| Ector | BULK_DOWNLOAD | BUILDABLE | HIGH | — | NOT_ATTEMPTED | INCLUDED_COUNTY_ASSERTS | CONFIRMED | ACT 'trwfile' delinquent export tc404_file v1.41 (CONFIRMED) |
| Midland | BULK_DOWNLOAD | NOT_BUILT | MEDIUM | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Sabine | BULK_DOWNLOAD | BUILDABLE | MEDIUM | — | NO_AGGREGATE_PUBLISHED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Taylor | BULK_DOWNLOAD | BUILDABLE | HIGH | — | NOT_ATTEMPTED | SOURCE_IS_DELINQUENT_ONLY | CONFIRMED | True Automation Collection Transfer File 8.0.50.x / 8.1.0.x (CONFIRMED) |
| Williamson | BULK_DOWNLOAD | BUILDABLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Harris | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jefferson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| McLennan | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Bexar | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Comal | UNKNOWN | UNKNOWN | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Fort Bend | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Galveston | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Kimble | BULK_DOWNLOAD | NOT_BUILT | MEDIUM | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | True Automation Collection Transfer File (SUSPECTED) |
| Bailey | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Blanco | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Borden | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Bosque | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Brooks | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Burleson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Burnet | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Calhoun | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Cass | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Castro | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Cherokee | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Childress | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Collingsworth | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Concho | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Coryell | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Crockett | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Deaf Smith | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Dickens | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Dimmit | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| El Paso | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Ellis | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Falls | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Fannin | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Freestone | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Frio | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Gillespie | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Glasscock | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Grimes | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Hale | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hall | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hartley | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Hays | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hidalgo | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hood | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Hudspeth | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Jackson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Jim Wells | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Johnson | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Kaufman | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Kleberg | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Knox | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Lamb | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Lavaca | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Lee | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Madison | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Marion | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| McMullen | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Medina | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Menard | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Milam | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Montgomery | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Newton | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Ochiltree | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Panola | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Parker | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Parmer | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Potter | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Presidio | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Randall | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (CONFIRMED) |
| Reagan | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Real | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Reeves | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Roberts | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Rockwall | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Sherman | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Smith | RECORDS_REQUEST | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | propertytaxpayments.net tax-office platform (PROBABLE) |
| Stonewall | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Sutton | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Swisher | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Terrell | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Tom Green | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | southwest_data (SUSPECTED) |
| Upshur | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Upton | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Uvalde | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Val Verde | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Van Zandt | NONE_FOUND | NOT_BUILT | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Waller | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | ACT (acttax.com) (CONFIRMED) |
| Ward | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
| Webb | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | go2gov.net (CONFIRMED) |
| Wood | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | — (UNKNOWN) |
| Zapata | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | Truth-in-Taxation sites (truthintaxes.com and kin) (CONFIRMED) |
| Zavala | PORTAL | NOT_POSSIBLE | UNKNOWN | — | NOT_ATTEMPTED | UNKNOWN | UNKNOWN | certified_payments (CONFIRMED) |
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
| Bailey | 48017 | Maria Gonzalez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Bell | 48027 | Tax Appraisal District of Bell County (the CAD collects; the county contracts collection to it) | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | UNKNOWN | A good illustration of why the collector must be identified rather than assumed: in Bell the appraisal district collects, and the delinquent |
| Bexar | 48029 | Bexar County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — the contracted portal is the county's public tax system and per-account balances exist, but it is not yet verified that the portal |
| Blanco | 48031 | Kristen Spies | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Borden | 48033 | Benny Allison | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Bosque | 48035 | Arlene Swiney | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Brazoria | 48039 | Brazoria County Tax Assessor-Collector | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN | Second-largest unresearched county in ACRE |
| Brooks | 48047 | Sheriff Benny Martinez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Burleson | 48051 | Jessica Lucero | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Burnet | 48053 | DeAnne Fisher | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Calhoun | 48057 | Kerri Boyd | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Cameron | 48061 | Cameron County Tax Office (Tax Assessor-Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Tenth-largest county in ACRE (175,338 parcels) |
| Cass | 48067 | Angela Young | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Castro | 48069 | Connie Gilbreath | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Cherokee | 48073 | Shonda Potter | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Childress | 48075 | Kathy Dobbs | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Collin | 48085 | Collin County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | Real property only: accounts are filtered to the R prefix, so business personal property and mineral accounts cannot attach to a land parcel |
| Collingsworth | 48087 | Sharon Sherwood | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Comal | 48091 | Comal County Tax Assessor-Collector | official_page | — | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL pending a successful fetch |
| Concho | 48095 | Brent Frazier | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Coryell | 48099 | Justin Carothers | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Crockett | 48105 | Michelle Medley | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Dallas | 48113 | Dallas County Tax Office (Tax Assessor/Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Delinquency is established by the COUNTY'S OWN documented rule (DUE-DATE in the past with a remaining balance), not by inferring debt from a |
| Deaf Smith | 48117 | Gina Nunez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Denton | 48121 | Denton County Tax Assessor/Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | WEEKLY | Source quality is HIGH and independent of the matching problem: a dedicated weekly delinquent roll with full per-year per-unit detail and th |
| Dickens | 48125 | Rhonda Brendle | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Dimmit | 48127 | Mary E. Sandoval | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Ector | 48135 | — | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | UNKNOWN | ACT TRW, PUBLISHED UNDER A DIFFERENT NAME |
| El Paso | 48141 | El Paso Consolidated Tax Office | paid_records_request | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | El Paso is a CONSOLIDATED tax office, not a county assessor-collector — the collector for the city, county and several districts together |
| Ellis | 48139 | Ellis County Tax Assessor-Collector (Richard Rozier) | records_request_product | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | Fee is cost recovery under the PIA, not a vendor licence, so this stays inside the free-source rule |
| Falls | 48145 | Kayci Nehring | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Fannin | 48147 | Amber Sutherland | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Fort Bend | 48157 | Fort Bend County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — actweb |
| Freestone | 48161 | Daniel Ralstin | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Frio | 48163 | Anna Alaniz | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Galveston | 48167 | Galveston County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — acttax portal linked from the county's Lookup/Pay Property Taxes page |
| Gillespie | 48171 | Carol Rode Durst | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Glasscock | 48173 | Tina Flores | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Grayson | 48181 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Grimes | 48185 | Mary Ann Waters | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Guadalupe | 48187 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Hale | 48189 | Israel Flores | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hall | 48191 | Teresa Altman | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Harris | 48201 | Harris County Tax Assessor-Collector | official_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | Delinquency IS exposed per account, so the source is confirmed as a portal; countywide bulk coverage is not |
| Hartley | 48205 | Chanze Fowler | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hays | 48209 | Hays County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Nothing published; a request to the assessor-collector is the route |
| Hidalgo | 48215 | Hidalgo County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Weakly researched: the tax assessor-collector's own site was not reached directly |
| Hood | 48221 | Andrea Ferguson | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Hudspeth | 48229 | Patricia Rose | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jackson | 48239 | Monica Foster | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Jefferson | 48245 | Jefferson County Tax Assessor-Collector (Kate Carroll) | account_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN |  |
| Jim Wells | 48249 | Mary C. Lozano | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Johnson | 48251 | Johnson County Tax Assessor-Collector (Scott Porter) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kaufman | 48257 | Kaufman County Tax Assessor-Collector (Teressa Floyd) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Kimble | 48267 | — | bulk_download | yes | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL rather than CONFIRMED_DOWNLOAD because what is published is FOUR YEARS OLD |
| Kleberg | 48273 | Maria Valadez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Knox | 48275 | Penny Eaton | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lamb | 48279 | Tammy Kirkland | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lavaca | 48285 | Deborah Sevcik | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Lee | 48287 | David Matthijetz, AAP | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Liberty | 48291 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Lubbock | 48303 | Lubbock County Tax Assessor-Collector | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN | Paid aggregators advertise a Lubbock delinquent list; a paid vendor is not taken as a source for this layer |
| Madison | 48313 | Karen Lane | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Marion | 48315 | Karen Jones | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| McLennan | 48309 | McLennan County Tax Assessor-Collector | account_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | GovEase handles the county's tax SALES |
| McMullen | 48311 | Bessilia Guerrero | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Medina | 48325 | Melissa Lutz | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Menard | 48327 | Tim Powell | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Midland | 48329 | — | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | MEDIUM | UNKNOWN | The file exists, is current to January 2026, and is named unambiguously |
| Milam | 48331 | Melissa Fritz | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Montgomery | 48339 | Montgomery County Tax Office | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | No bulk delinquent roll found on the tax office site |
| Newton | 48351 | Tracy M Noble | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Nueces | 48355 | — | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN |  |
| Ochiltree | 48357 | Angel Hernandez | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Panola | 48365 | Holly Gibbs | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Parker | 48367 | Parker County Tax Assessor-Collector (Jenny Gentry) | — | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN |  |
| Parmer | 48369 | Awyna Sanchez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Potter | 48375 | Thomas Warren | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Presidio | 48377 | Nancy Valdez Arevalo | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Randall | 48381 | Christina McMurray | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Reagan | 48383 | Cynthia Aguilar | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Real | 48385 | Terrie Pendley | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Reeves | 48389 | Sandra Soto | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Roberts | 48393 | Hether Williams | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Rockwall | 48397 | Kim Sweet | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Sabine | 48403 | — | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | MEDIUM | UNKNOWN | The county publishes no layout and no totals, so column meanings rest on their headers |
| Sherman | 48421 | Kalee Flippin | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Smith | 48423 | Smith County Tax Assessor-Collector | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Stonewall | 48433 | Lacy English | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Sutton | 48435 | Kathy Marshall | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Swisher | 48437 | Deborah Lemons | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Tarrant | 48439 | Tarrant County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Best-documented delinquency source found so far — an explicit Delinquency Date, lawsuit number, judgment date, bankruptcy number, deferral w |
| Taylor | 48441 | — | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | UNKNOWN | A NEW VENDOR FAMILY, NOT JUST A COUNTY |
| Terrell | 48443 | Thad Cleveland | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Tom Green | 48451 | Becky Robles | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Travis | 48453 | Travis County Tax Office | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | COMPLETENESS NOT INDEPENDENTLY VERIFIED |
| Upshur | 48459 | Luana Howell | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Upton | 48461 | Monica Zarate | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Uvalde | 48463 | Rita Verstuyft | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Val Verde | 48465 | Elodia Garcia | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Van Zandt | 48467 | Misty Stanberry | — | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Waller | 48473 | Carolyn Miedke | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Ward | 48475 | Vicki Heflin | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Webb | 48479 | Webb County Tax Assessor-Collector (Patricia Barrera) | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Williamson | 48491 | Williamson County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | MEDIUM | UNKNOWN | CONFIRMED_DOWNLOAD on a verified file that was actually fetched and opened |
| Wood | 48499 | Angie Luman | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Zapata | 48505 | Delia Mendoza | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Zavala | 48507 | Rosario Benavidez | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |

## Not yet researched (145)

144 of them hold ACRE parcels and are worked first. `cli.py next` gives the queue; the registry is the checkpoint, so a run resumes rather than restarting.

Next twenty: Henderson, Brazos, Hunt, Gregg, Wichita, Polk, Bastrop, Bowie, Wise, Harrison, Orange, Navarro, Victoria, Hill, San Patricio, Hardin, Nacogdoches, Chambers, Matagorda, Llano

<details><summary>All unresearched counties</summary>

Anderson, Andrews, Aransas, Archer, Armstrong, Atascosa, Austin, Bandera, Bastrop, Baylor, Bee, Bowie, Brazos, Brewster, Briscoe, Brown, Caldwell, Callahan, Camp, Carson, Chambers, Clay, Cochran, Coke, Coleman, Colorado, Comanche, Cooke, Cottle, Crane, Crosby, Culberson, Dallam, Dawson, DeWitt, Delta, Donley, Duval, Eastland, Edwards, Erath, Fayette, Fisher, Floyd, Foard, Franklin, Gaines, Garza, Goliad, Gonzales, Gray, Gregg, Hamilton, Hansford, Hardeman, Hardin, Harrison, Haskell, Hemphill, Henderson, Hill, Hockley, Hopkins, Houston, Howard, Hunt, Hutchinson, Irion, Jack, Jasper, Jeff Davis, Jim Hogg, Jones, Karnes, Kendall, Kenedy, Kent, Kerr, King, Kinney, La Salle, Lamar, Lampasas, Leon, Limestone, Lipscomb, Live Oak, Llano, Loving, Lynn, Martin, Mason, Matagorda, Maverick, McCulloch, Mills, Mitchell, Montague, Moore, Morris, Motley, Nacogdoches, Navarro, Nolan, Oldham, Orange, Palo Pinto, Pecos, Polk, Rains, Red River, Refugio, Robertson, Runnels, Rusk, San Augustine, San Jacinto, San Patricio, San Saba, Schleicher, Scurry, Shackelford, Shelby, Somervell, Starr, Stephens, Sterling, Terry, Throckmorton, Titus, Trinity, Tyler, Victoria, Walker, Washington, Wharton, Wheeler, Wichita, Wilbarger, Willacy, Wilson, Winkler, Wise, Yoakum, Young

</details>

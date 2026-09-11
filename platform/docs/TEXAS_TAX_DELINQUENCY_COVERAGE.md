# Texas property-tax delinquency: statewide coverage

Generated 2026-09-11 from `data/tax_delinquency/sources.yaml` by `platform/delinquency/cli.py coverage`. Do not edit by hand.

**21 of 254 counties researched** (8.3%). ACRE holds parcels in 253 counties.

| Status | Counties | Means |
|---|---:|---|
| CONFIRMED_AUTOMATED | 4 | a verified delinquency source AND ingestion running against it here |
| CONFIRMED_DOWNLOAD | 4 | a verified bulk file of delinquent accounts; ingestion not yet built |
| CONFIRMED_API | 0 | a verified API that returns delinquent tax information |
| CONFIRMED_PORTAL | 2 | the official portal shows delinquency per account; no bulk route confirmed |
| PARTIAL | 4 | some delinquency information exists; countywide completeness unverified |
| RECORDS_REQUEST_REQUIRED | 5 | no usable public electronic bulk source found; PIA request prepared |
| BLOCKED | 2 | a technical or access barrier prevents responsible collection |
| NOT_RESEARCHED | 233 | not yet examined |

A county is only above NOT_RESEARCHED when a URL was actually fetched and what was seen in it is recorded in the registry's `evidence`. Finding a tax website is not a status; establishing that a source exposes DELINQUENCY is.

## Researched counties

| County | FIPS | Collector | Source type | Bulk | API | Delinquency confirmed | Status | Confidence | Update | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| Bell | 48027 | Tax Appraisal District of Bell County (the CAD collects; the county contracts collection to it) | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | UNKNOWN | A good illustration of why the collector must be identified rather than assumed: in Bell the appraisal district collects, and the delinquent |
| Bexar | 48029 | Bexar County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — the contracted portal is the county's public tax system and per-account balances exist, but it is not yet verified that the portal |
| Brazoria | 48039 | Brazoria County Tax Assessor-Collector | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN | Second-largest unresearched county in ACRE |
| Cameron | 48061 | Cameron County Tax Office (Tax Assessor-Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Tenth-largest county in ACRE (175,338 parcels) |
| Collin | 48085 | Collin County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | Real property only: accounts are filtered to the R prefix, so business personal property and mineral accounts cannot attach to a land parcel |
| Comal | 48091 | Comal County Tax Assessor-Collector | official_page | — | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL pending a successful fetch |
| Dallas | 48113 | Dallas County Tax Office (Tax Assessor/Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Delinquency is established by the COUNTY'S OWN documented rule (DUE-DATE in the past with a remaining balance), not by inferring debt from a |
| Denton | 48121 | Denton County Tax Assessor/Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | WEEKLY | Source quality is HIGH and independent of the matching problem: a dedicated weekly delinquent roll with full per-year per-unit detail and th |
| El Paso | 48141 | El Paso Consolidated Tax Office | paid_records_request | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN | El Paso is a CONSOLIDATED tax office, not a county assessor-collector — the collector for the city, county and several districts together |
| Fort Bend | 48157 | Fort Bend County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — actweb |
| Galveston | 48167 | Galveston County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — acttax portal linked from the county's Lookup/Pay Property Taxes page |
| Harris | 48201 | Harris County Tax Assessor-Collector | official_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | Delinquency IS exposed per account, so the source is confirmed as a portal; countywide bulk coverage is not |
| Hays | 48209 | Hays County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Nothing published; a request to the assessor-collector is the route |
| Hidalgo | 48215 | Hidalgo County Tax Assessor-Collector | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | Weakly researched: the tax assessor-collector's own site was not reached directly |
| Lubbock | 48303 | Lubbock County Tax Assessor-Collector | — | — | no | no | BLOCKED | UNKNOWN | UNKNOWN | Paid aggregators advertise a Lubbock delinquent list; a paid vendor is not taken as a source for this layer |
| McLennan | 48309 | McLennan County Tax Assessor-Collector | account_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | GovEase handles the county's tax SALES |
| Montgomery | 48339 | Montgomery County Tax Office | none_found | no | no | no | RECORDS_REQUEST_REQUIRED | LOW | UNKNOWN | No bulk delinquent roll found on the tax office site |
| Smith | 48423 | Smith County Tax Assessor-Collector | account_portal | no | no | no | RECORDS_REQUEST_REQUIRED | MEDIUM | UNKNOWN |  |
| Tarrant | 48439 | Tarrant County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | WEEKLY | Best-documented delinquency source found so far — an explicit Delinquency Date, lawsuit number, judgment date, bankruptcy number, deferral w |
| Travis | 48453 | Travis County Tax Office | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | UNKNOWN | COMPLETENESS NOT INDEPENDENTLY VERIFIED |
| Williamson | 48491 | Williamson County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | MEDIUM | UNKNOWN | CONFIRMED_DOWNLOAD on a verified file that was actually fetched and opened |

## Not yet researched (233)

232 of them hold ACRE parcels and are worked first. `cli.py next` gives the queue; the registry is the checkpoint, so a run resumes rather than restarting.

Next twenty: Nueces, Jefferson, Liberty, Johnson, Webb, Ellis, Guadalupe, Kaufman, Parker, Grayson, Henderson, Ector, Brazos, Midland, Hunt, Taylor, Randall, Tom Green, Gregg, Wichita

<details><summary>All unresearched counties</summary>

Anderson, Andrews, Angelina, Aransas, Archer, Armstrong, Atascosa, Austin, Bailey, Bandera, Bastrop, Baylor, Bee, Blanco, Borden, Bosque, Bowie, Brazos, Brewster, Briscoe, Brooks, Brown, Burleson, Burnet, Caldwell, Calhoun, Callahan, Camp, Carson, Cass, Castro, Chambers, Cherokee, Childress, Clay, Cochran, Coke, Coleman, Collingsworth, Colorado, Comanche, Concho, Cooke, Coryell, Cottle, Crane, Crockett, Crosby, Culberson, Dallam, Dawson, DeWitt, Deaf Smith, Delta, Dickens, Dimmit, Donley, Duval, Eastland, Ector, Edwards, Ellis, Erath, Falls, Fannin, Fayette, Fisher, Floyd, Foard, Franklin, Freestone, Frio, Gaines, Garza, Gillespie, Glasscock, Goliad, Gonzales, Gray, Grayson, Gregg, Grimes, Guadalupe, Hale, Hall, Hamilton, Hansford, Hardeman, Hardin, Harrison, Hartley, Haskell, Hemphill, Henderson, Hill, Hockley, Hood, Hopkins, Houston, Howard, Hudspeth, Hunt, Hutchinson, Irion, Jack, Jackson, Jasper, Jeff Davis, Jefferson, Jim Hogg, Jim Wells, Johnson, Jones, Karnes, Kaufman, Kendall, Kenedy, Kent, Kerr, Kimble, King, Kinney, Kleberg, Knox, La Salle, Lamar, Lamb, Lampasas, Lavaca, Lee, Leon, Liberty, Limestone, Lipscomb, Live Oak, Llano, Loving, Lynn, Madison, Marion, Martin, Mason, Matagorda, Maverick, McCulloch, McMullen, Medina, Menard, Midland, Milam, Mills, Mitchell, Montague, Moore, Morris, Motley, Nacogdoches, Navarro, Newton, Nolan, Nueces, Ochiltree, Oldham, Orange, Palo Pinto, Panola, Parker, Parmer, Pecos, Polk, Potter, Presidio, Rains, Randall, Reagan, Real, Red River, Reeves, Refugio, Roberts, Robertson, Rockwall, Runnels, Rusk, Sabine, San Augustine, San Jacinto, San Patricio, San Saba, Schleicher, Scurry, Shackelford, Shelby, Sherman, Somervell, Starr, Stephens, Sterling, Stonewall, Sutton, Swisher, Taylor, Terrell, Terry, Throckmorton, Titus, Tom Green, Trinity, Tyler, Upshur, Upton, Uvalde, Val Verde, Van Zandt, Victoria, Walker, Waller, Ward, Washington, Webb, Wharton, Wheeler, Wichita, Wilbarger, Willacy, Wilson, Winkler, Wise, Wood, Yoakum, Young, Zapata, Zavala

</details>

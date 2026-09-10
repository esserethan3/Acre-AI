# Texas property-tax delinquency: statewide coverage

Generated 2026-09-10 from `data/tax_delinquency/sources.yaml` by `platform/delinquency/cli.py coverage`. Do not edit by hand.

**4 of 254 counties researched** (1.6%). ACRE holds parcels in 253 counties.

| Status | Counties | Means |
|---|---:|---|
| CONFIRMED_AUTOMATED | 1 | a verified delinquency source AND ingestion running against it here |
| CONFIRMED_DOWNLOAD | 1 | a verified bulk file of delinquent accounts; ingestion not yet built |
| CONFIRMED_API | 0 | a verified API that returns delinquent tax information |
| CONFIRMED_PORTAL | 1 | the official portal shows delinquency per account; no bulk route confirmed |
| PARTIAL | 1 | some delinquency information exists; countywide completeness unverified |
| RECORDS_REQUEST_REQUIRED | 0 | no usable public electronic bulk source found; PIA request prepared |
| BLOCKED | 0 | a technical or access barrier prevents responsible collection |
| NOT_RESEARCHED | 250 | not yet examined |

A county is only above NOT_RESEARCHED when a URL was actually fetched and what was seen in it is recorded in the registry's `evidence`. Finding a tax website is not a status; establishing that a source exposes DELINQUENCY is.

## Researched counties

| County | FIPS | Collector | Source type | Bulk | API | Delinquency confirmed | Status | Confidence | Update | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| Bexar | 48029 | Bexar County Tax Assessor-Collector | contracted_portal | no | no | partial | PARTIAL | LOW | UNKNOWN | PARTIAL — the contracted portal is the county's public tax system and per-account balances exist, but it is not yet verified that the portal |
| Dallas | 48113 | Dallas County Tax Office (Tax Assessor/Collector) | bulk_download | yes | no | yes | CONFIRMED_AUTOMATED | HIGH | WEEKLY | Delinquency is established by the COUNTY'S OWN documented rule (DUE-DATE in the past with a remaining balance), not by inferring debt from a |
| Harris | 48201 | Harris County Tax Assessor-Collector | official_portal | no | no | yes | CONFIRMED_PORTAL | MEDIUM | UNKNOWN | Delinquency IS exposed per account, so the source is confirmed as a portal; countywide bulk coverage is not |
| Tarrant | 48439 | Tarrant County Tax Assessor-Collector | bulk_download | yes | no | yes | CONFIRMED_DOWNLOAD | HIGH | WEEKLY | Best-documented delinquency source found so far — an explicit Delinquency Date, lawsuit number, judgment date, bankruptcy number, deferral w |

## Not yet researched (250)

249 of them hold ACRE parcels and are worked first. `cli.py next` gives the queue; the registry is the checkpoint, so a run resumes rather than restarting.

Next twenty: Anderson, Andrews, Angelina, Aransas, Archer, Armstrong, Atascosa, Austin, Bailey, Bandera, Bastrop, Baylor, Bee, Bell, Blanco, Borden, Bosque, Bowie, Brazoria, Brazos

<details><summary>All unresearched counties</summary>

Anderson, Andrews, Angelina, Aransas, Archer, Armstrong, Atascosa, Austin, Bailey, Bandera, Bastrop, Baylor, Bee, Bell, Blanco, Borden, Bosque, Bowie, Brazoria, Brazos, Brewster, Briscoe, Brooks, Brown, Burleson, Burnet, Caldwell, Calhoun, Callahan, Cameron, Camp, Carson, Cass, Castro, Chambers, Cherokee, Childress, Clay, Cochran, Coke, Coleman, Collin, Collingsworth, Colorado, Comal, Comanche, Concho, Cooke, Coryell, Cottle, Crane, Crockett, Crosby, Culberson, Dallam, Dawson, DeWitt, Deaf Smith, Delta, Denton, Dickens, Dimmit, Donley, Duval, Eastland, Ector, Edwards, El Paso, Ellis, Erath, Falls, Fannin, Fayette, Fisher, Floyd, Foard, Fort Bend, Franklin, Freestone, Frio, Gaines, Galveston, Garza, Gillespie, Glasscock, Goliad, Gonzales, Gray, Grayson, Gregg, Grimes, Guadalupe, Hale, Hall, Hamilton, Hansford, Hardeman, Hardin, Harrison, Hartley, Haskell, Hays, Hemphill, Henderson, Hidalgo, Hill, Hockley, Hood, Hopkins, Houston, Howard, Hudspeth, Hunt, Hutchinson, Irion, Jack, Jackson, Jasper, Jeff Davis, Jefferson, Jim Hogg, Jim Wells, Johnson, Jones, Karnes, Kaufman, Kendall, Kenedy, Kent, Kerr, Kimble, King, Kinney, Kleberg, Knox, La Salle, Lamar, Lamb, Lampasas, Lavaca, Lee, Leon, Liberty, Limestone, Lipscomb, Live Oak, Llano, Loving, Lubbock, Lynn, Madison, Marion, Martin, Mason, Matagorda, Maverick, McCulloch, McLennan, McMullen, Medina, Menard, Midland, Milam, Mills, Mitchell, Montague, Montgomery, Moore, Morris, Motley, Nacogdoches, Navarro, Newton, Nolan, Nueces, Ochiltree, Oldham, Orange, Palo Pinto, Panola, Parker, Parmer, Pecos, Polk, Potter, Presidio, Rains, Randall, Reagan, Real, Red River, Reeves, Refugio, Roberts, Robertson, Rockwall, Runnels, Rusk, Sabine, San Augustine, San Jacinto, San Patricio, San Saba, Schleicher, Scurry, Shackelford, Shelby, Sherman, Smith, Somervell, Starr, Stephens, Sterling, Stonewall, Sutton, Swisher, Taylor, Terrell, Terry, Throckmorton, Titus, Tom Green, Travis, Trinity, Tyler, Upshur, Upton, Uvalde, Val Verde, Van Zandt, Victoria, Walker, Waller, Ward, Washington, Webb, Wharton, Wheeler, Wichita, Wilbarger, Willacy, Williamson, Wilson, Winkler, Wise, Wood, Yoakum, Young, Zapata, Zavala

</details>

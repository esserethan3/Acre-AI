# Features A to T

Where each feature appears, and whether it is shown in full, in part (with what is missing), or not available.

| | Feature | Status | What is shown | Scenes | acre-ai-central-texas | acre-ai-central-texas-short |
|---|---|---|---|---|---|---|
| A | Search, location, parcel identity | shown | a sentence search over the index of large tracts; each tract's account, acreage basis, coordinates and county check | search, region, lamp_page, s_region, s_tract | 2:41; 1:27; 3:50 | 0:49; 1:33 |
| B | Aerial and satellite imagery | shown | USDA NAIP aerials (0.6 m) with the StratMap outline; two NAIP years compared for change | lamp_page, s_tract | 3:50 | 1:33 |
| C | Elevation, LiDAR, slope | partly | USGS 3DEP 10 m elevation and slope on the outline; no LiDAR point cloud is held on this host | lamp_page | 3:50 | — |
| D | Usable acreage | shown | net developable acres after floodway, floodplain, wetlands, ground over 15% and corridors, measured on the outline | lamp_page, t_mason, s_tract | 3:50; 21:08 | 1:33 |
| E | Flooding, drainage, wetlands | shown | FEMA NFHL zones and the National Wetlands Inventory on the outline; no drainage study (said on screen) | lamp_page | 3:50 | — |
| F | Public water | shown | PUC water service areas (CCN), named; not a commitment to serve (said on screen) | lamp_water, bell_water, s_tract | 5:43; 12:37 | 1:33 |
| G | Groundwater and wells | shown | aquifer, groundwater district and its production rule; TWDB drillers' reports within 2 miles; the county's water-level trend | lamp_water | 5:43 | — |
| H | Regional water supply | shown | State Water Plan demand and existing supply for the county, 2030 and 2070 | lamp_water | 5:43 | — |
| I | Wastewater and septic | shown | sewer service area; septic and slab ratings of the soil map unit | lamp_more | 7:23 | — |
| J | Power and internet | partly | electric provider territory and transmission distance; the FCC broadband layer is not on this host, and the page says so | lamp_more | 7:23 | — |
| K | Transportation and access | shown | road frontage on the outline, highway and interstate distances; legal access left to title (said on screen) | lamp_page, lamp_more | 3:50; 7:23 | — |
| L | Schools, services, surroundings | shown | school district, nearest hospital and fire station from the HIFLD layers (their vintage is not checked here; a newer hospital may be missing), towns, county population change; TEA letter ratings left out with the scores | lamp_more | 7:23 | — |
| M | Soils, environment, hazards | shown | SSURGO ratings, FEMA National Risk Index, NOAA severe-weather reports, EPA radon zone | lamp_more | 7:23 | — |
| N | Jurisdiction and evidence checklist | shown | city limits / ETJ / county; checklist of statuses with the authority that answers each | lamp_water, bell_water, gill_water, s_tract | 5:43; 12:37; 17:45 | 1:33 |
| O | Market and taxes | partly | Census home values and rents, FHFA prices, USDA farmland values, the roll's assessed value, kept apart in a value ledger; tax rates, exemptions and housing or infrastructure programs are not shown | lamp_econ | 8:33 | — |
| P | Scenarios and economics without scoring | shown | lot arithmetic on the measured net developable acres (a lot size under the county's minimum left out, with the reason), entitlement timeline; no dollar ranges (no development allowances, no asking-price bands), no verdict, no required price, no sell-out pace, no IRR or residual | lamp_econ | 8:33 | — |
| Q | Land records and data room | partly | the records desk by survey and abstract; the eighteen counties' clerk records are not loaded yet (the acquisition is in progress); the data room is empty until documents exist | lamp_desk | 9:30 | — |
| R | Verification workflow (draft only) | shown | a will-serve request to the water service area's holder drafted and saved as a draft; nothing sent, no one contacted | lamp_desk | 9:30 | — |
| S | Compare, projects, monitoring | shown | compare side by side with no ranking; the seven tracts in one project; a saved search monitoring the unranked list | compare, s_tour | 26:34 | 3:02 |
| T | Reports and exports | shown | the fact memo (HTML, Markdown, PDF where the host prints); CSV, GeoJSON, KML and Excel exports | lamp_memo, exports, search, s_tract | 10:22; 27:06; 2:41 | 1:33 |

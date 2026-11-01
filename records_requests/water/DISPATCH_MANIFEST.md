# Records requests — water (dispatch manifest, 2026-09-22)

**Sent so far:** the 33 district letters and TCEQ's reclaimed-water request, on
2026-10-31 at Ethan's instruction (`sent/2026-10-31/`); nothing else on this page
has been sent. Sending, accepting a fee, buying data or licensing a feed is a
decision a person makes; this manifest exists so that decision can be made with
the letter, the recipient and the reason in front of it. Every letter asks for
the charge estimate FIRST. For the 34 that went, Ethan has said cost doesn't
matter (2026-11-01; "When a district answers", below).

| Bin | Requests | Meaning |
|---|---:|---|
| quote_first | 2 | ready: a recipient is on file, no fee has been quoted, the letter asks for the estimate first (the TCEQ crosswalk letter of 2026-09-21 is withdrawn and replaced by the PUCT letter — see the table) |
| prepared_as_a_document | 1 | ready in prose rather than as a letter: `platform/docs/reclaimed-water-request.md` (Chapter 210 authorisations); its import path is built. Since round 6, step 55 (2026-10-31), a send packet for the channel TCEQ designates: `TCEQ_RECLAIMED_WATER_PACKET.md`, logged in `tceq_reclaimed_request_log.csv`. **Sent 2026-10-31** by e-mail to openrecs@tceq.texas.gov, by Claude Code from Ethan's Gmail at his instruction (the text sent: `sent/2026-10-31/`); reply due 2026-11-17 |
| district_letters_prepared | 64 letters · 21 sent (2026-10-31) | one quote-first letter per authority under `districts/` (`prepare_district_requests.py`, from the template): the 58 the locator found without a published record (REACHED_NO_PERMIT_RECORD 32, SITE_REFUSED 12, SITE_UNREACHABLE 7, NO_WEBSITE 7) and the six DATABASE_APP_ONLY districts, each reconciled against what public services have since supplied — readiness READY_TO_SEND 26, NEEDS_HUMAN_LOOK_FIRST 15, NEEDS_CONTACT_ROUTE 6, NARROWED 17 (see the table below) |
| hand_prepared_district_letters | 1 · 0 sent | written by hand outside the template, because the ask is not the permit register: Kinney County GCD's monitor-well levels and rain-gauge readings (`districts/kinney_county_groundwater_conservation_district_water_level_request.txt`, 2026-09-23); the District publishes its permitted production, and its network's positions are already held |
| district_oilfield_questions | 32 · 32 sent (2026-10-31) | the frac-water question (2026-10-29, `prepare_district_requests.py`): every district whose rules, read by hand into its `oilfield:` block, are SILENT on a well supplying water for hydraulic fracturing is asked for its existing records on such a well — inside its permit-register letter as item 3 where it has one (20), in a short letter of its own from `district_oilfield_question_TEMPLATE.txt` otherwise (12), so no district is written to twice; reworded 2026-10-30 to ask only for the records that govern such a well, never a yes or no; the eight with the most frac-supply reports, with Duval, were readied as the oil set and the other 24 held (see the checklist below); all 32 were sent on 2026-10-31, at Ethan's instruction |
| district_rules_questions | 1 · 1 sent (2026-10-31) | Duval County GCD's rules as adopted (2026-10-29): its posted 2026 rules leave the effective date blank under a file named proposed and stop at printed page 75, before Rule 13 on oil, gas and mining wells; asked as item 3 of its permit-register letter |
| sent | 34 | already sent — awaiting a response: the 33 district e-mails and TCEQ's, on 2026-10-31 (`sent/2026-10-31/`; replies due 2026-11-17) |

## quote_first (2)

| Request | Recipient | Contact page | What it unlocks | Why no public route | Letter |
|---|---|---|---|---|---|
| SDWIS/State facility and capacity extract | TCEQ Public Information / Records Management | https://www.tceq.texas.gov/agency/data/records-services/reqinfo | design capacity by facility type, reported maximum and average daily demand, purchased-water relationships and quantities, connections and population — joined to every PWS-keyed store by PWS id | the DW ArcGIS service carries only intakes, regions and counties; the Drinking Water Viewer's backend answers HTTP 500 to every direct request including `$metadata` (probed 2026-09-21); no bulk export is offered | `tceq_sdwis_facility_capacity_request.txt` |
| Utility registry identifiers (CCN number ↔ PWS id) | PUCT Central Records (Public Information Act) | https://www.puc.texas.gov/agency/about/contact/pia/ (centralrecords@puc.texas.gov) | the pairing from a parcel's CCN number to the PWS id every SDWIS, water-loss, compliance and enforcement store is keyed by; one-to-many and historical rows kept with dates; imported by `platform/etl/import_provider_links.py` with accepted / unresolved / rejected accounting | the PUC's CCN mapping data and its investor-owned register carry no PWS id, the TWDB service-area layer no CCN, EPA's SDWIS neither; the PUC has been the CCN custodian since 2014 and its CCN application form asks for the PWS id, so the registry or the application records are where the pairing exists. **Replaces** `tceq_water_utility_database_request.txt` (withdrawn 2026-09-29: TCEQ's guidance states CCN information was removed from its database in the 2014 transfer) | `puct_ccn_pws_identifiers_request.txt` |


## District letters (64; 21 sent on 2026-10-31) — `districts/`

Sent on 2026-10-31: the oil set's five (Santa Rita, Glasscock, Mesa, Pecan Valley and Duval) and 16 of the other 24;
`sent/2026-10-31/README.md` names each. The readiness column below is as prepared.

Each letter is the template filled for one authority, with a block at the top (not part of the letter) that states its readiness, the counties the TWDB boundary touches, the website on record, what the locator read and when, what is already held and NOT asked for, the fields, periods and formats asked, the reason, the retention rule on receipt, and that the charge estimate comes first. The contact route is the district's own website, its TWDB directory entry and TCEQ's GCD contact list; a person confirms the officer and address from those before sending, and this project stores no officer's name or address.

| Readiness | Meaning | Districts |
|---|---:|---|
| READY_TO_SEND | the site answered HTTP 200 on the read date and showed no permit list or production report | 26 |
| NEEDS_HUMAN_LOOK_FIRST | the site refused or did not answer this crawler; a person opens it once first, since a refusal is a fact about the crawler | 15 |
| NEEDS_CONTACT_ROUTE | no website on record at TWDB; TCEQ's contact list is the route | 6 |
| NARROWED | part of the ask is already held from a public service (HGSD/FBSD well registers and area totals; High Plains' register, water levels back to 1976 and aquifer atlas from its own server; South Plains water levels; Comal Trinity well locations; Hickory rainfall; Blanco-Pedernales nothing — re-checked 2026-09-23: the public map's well layer answers without a sign-in but returns owners' names, e-mail addresses, telephone numbers, addresses, parcel ids and a gate-combination field, so it was not read and nothing from it is kept; the letter asks for an export limited to non-personal fields, and the District should be told its layer exposes them; and the well registers of Middle Trinity, Brewster, Brush Country, Culberson, Duval, Lost Pines, Pecan Valley, Rusk and Starr from the public well layers their dashboards load on the Halff GMS server; Hickory's register from its own ArcGIS Online account) and the letter asks only for the remainder — the permitted volumes and production the layers do not carry | 17 |

| District | Finding | Readiness | Already held | Ask | Letter |
|---|---|---|---|---|---|
| Bandera County River Authority and Groundwater District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `bandera_county_river_authority_and_groundwater_district_permit_register_request.txt` |
| Bee Groundwater Conservation District | SITE_UNREACHABLE | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `bee_groundwater_conservation_district_permit_register_request.txt` |
| Blanco-Pedernales Groundwater Conservation District | DATABASE_APP_ONLY | NARROWED | nothing: the well database's data route redirects to a login and was not entered | an export of the well and permit database the public viewer draws from (the fields the viewer shows), the perm… | `blanco_pedernales_groundwater_conservation_district_permit_register_request.txt` |
| Brewster County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | NARROWED | the District's well register (1,182 wells) from the public well layer it publishes through its dashboard vendo… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `brewster_county_groundwater_conservation_district_permit_register_request.txt` |
| Brush Country Groundwater Conservation District | SITE_REFUSED | NARROWED | the District's well register (3,701 wells) from the public well layer it publishes through its dashboard vendo… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `brush_country_groundwater_conservation_district_permit_register_request.txt` |
| Central Texas Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `central_texas_groundwater_conservation_district_permit_register_request.txt` |
| Clear Fork Groundwater Conservation District | NO_WEBSITE | NEEDS_CONTACT_ROUTE |  | the permit register and five years of reported production (the template's two records) | `clear_fork_groundwater_conservation_district_permit_register_request.txt` |
| Coke County Underground Water Conservation District | NO_WEBSITE | NEEDS_CONTACT_ROUTE |  | the permit register and five years of reported production (the template's two records) | `coke_county_underground_water_conservation_district_permit_register_request.txt` |
| Colorado County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `colorado_county_groundwater_conservation_district_permit_register_request.txt` |
| Comal Trinity Groundwater Conservation District | DATABASE_APP_ONLY | NARROWED | well locations (TCEQ's Submitted Drillers Report layers, which the District's map shows) | the permit register and reported production, which the map does not carry | `comal_trinity_groundwater_conservation_district_permit_register_request.txt` |
| Crockett County Groundwater Conservation District | NO_WEBSITE | NEEDS_CONTACT_ROUTE |  | the permit register and five years of reported production (the template's two records) | `crockett_county_groundwater_conservation_district_permit_register_request.txt` |
| Culberson County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | NARROWED | the District's well register (945 wells) from the public well layer it publishes through its dashboard vendor… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `culberson_county_groundwater_conservation_district_permit_register_request.txt` |
| Duval County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | NARROWED | the District's well register (965 wells) from the public well layer it publishes through its dashboard vendor… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `duval_county_groundwater_conservation_district_permit_register_request.txt` |
| Fort Bend Subsidence District | SITE_REFUSED | NARROWED | the District's well register — 2,774 wells with intended use, status, year drilled, depth and screen — from th… | permitted groundwater volume by regulatory area and calendar year for the most recent five years, at whatever… | `fort_bend_subsidence_district_permit_register_request.txt` |
| Garza County Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `garza_county_underground_water_conservation_district_permit_register_request.txt` |
| Gateway Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `gateway_groundwater_conservation_district_permit_register_request.txt` |
| Glasscock Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `glasscock_groundwater_conservation_district_permit_register_request.txt` |
| Goliad County Groundwater Conservation District | SITE_UNREACHABLE | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `goliad_county_groundwater_conservation_district_permit_register_request.txt` |
| Gonzales County Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | NARROWED | the District's well register (5,960 wells, 4 confidential rows counted and not carried) from the public well l… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `gonzales_county_underground_water_conservation_district_permit_register_request.txt` |
| Guadalupe County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `guadalupe_county_groundwater_conservation_district_permit_register_request.txt` |
| Harris-Galveston Subsidence District | SITE_REFUSED | NARROWED | the District's well register — 15,206 wells with intended use, status, year drilled, depth and screen — from t… | permitted groundwater volume by regulatory area and calendar year for the most recent five years, at whatever… | `harris_galveston_subsidence_district_permit_register_request.txt` |
| Hays Trinity Groundwater Conservation District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `hays_trinity_groundwater_conservation_district_permit_register_request.txt` |
| Hemphill County Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `hemphill_county_underground_water_conservation_district_permit_register_request.txt` |
| Hickory Underground Water Conservation District No. 1 | DATABASE_APP_ONLY | NARROWED | rainfall at the District's gauges (its published layers), its well register as its own 'Public' web map draws… | the permit register and reported production, which the published layers do not carry | `hickory_underground_water_conservation_district_no_1_permit_register_request.txt` |
| High Plains Underground Water Conservation District No. 1 | DATABASE_APP_ONLY | NARROWED | the District's well register as its public map draws it (102,677 rows: permit type and status, use, aquifer, d… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `high_plains_underground_water_conservation_district_no_1_permit_register_request.txt` |
| Hill Country Underground Water Conservation District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `hill_country_underground_water_conservation_district_permit_register_request.txt` |
| Hudspeth County Underground Water Conservation District No. 1 | NO_WEBSITE | NEEDS_CONTACT_ROUTE |  | the permit register and five years of reported production (the template's two records) | `hudspeth_county_underground_water_conservation_district_no_1_permit_register_request.txt` |
| Jeff Davis County Underground Water Conservation District | NO_WEBSITE | NEEDS_CONTACT_ROUTE |  | the permit register and five years of reported production (the template's two records) | `jeff_davis_county_underground_water_conservation_district_permit_register_request.txt` |
| Kenedy County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `kenedy_county_groundwater_conservation_district_permit_register_request.txt` |
| Lipan-Kickapoo Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `lipan_kickapoo_water_conservation_district_permit_register_request.txt` |
| Live Oak Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `live_oak_underground_water_conservation_district_permit_register_request.txt` |
| Lone Star Groundwater Conservation District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `lone_star_groundwater_conservation_district_permit_register_request.txt` |
| Lone Wolf Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `lone_wolf_groundwater_conservation_district_permit_register_request.txt` |
| Lost Pines Groundwater Conservation District | SITE_REFUSED | NARROWED | the District's well register (5,239 wells, 13 confidential rows counted and not carried) from the public well… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `lost_pines_groundwater_conservation_district_permit_register_request.txt` |
| Lower Trinity Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `lower_trinity_groundwater_conservation_district_permit_register_request.txt` |
| McMullen Groundwater Conservation District | SITE_UNREACHABLE | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `mcmullen_groundwater_conservation_district_permit_register_request.txt` |
| Medina County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `medina_county_groundwater_conservation_district_permit_register_request.txt` |
| Menard County Underground Water District | NO_WEBSITE | NEEDS_CONTACT_ROUTE |  | the permit register and five years of reported production (the template's two records) | `menard_county_underground_water_district_permit_register_request.txt` |
| Mesa Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `mesa_underground_water_conservation_district_permit_register_request.txt` |
| Mesquite Groundwater Conservation District | SITE_UNREACHABLE | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `mesquite_groundwater_conservation_district_permit_register_request.txt` |
| Middle Trinity Groundwater Conservation District | DATABASE_APP_ONLY | NARROWED | the District's well register (31,226 wells, 7 confidential rows counted) from the public well layer its own ma… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `middle_trinity_groundwater_conservation_district_permit_register_request.txt` |
| Neches and Trinity Valleys Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `neches_and_trinity_valleys_groundwater_conservation_district_permit_register_request.txt` |
| North Texas Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `north_texas_groundwater_conservation_district_permit_register_request.txt` |
| Pecan Valley Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | NARROWED | the District's well register (4,560 wells, 17 confidential rows counted and not carried) from the public well… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `pecan_valley_groundwater_conservation_district_permit_register_request.txt` |
| Pineywoods Groundwater Conservation District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `pineywoods_groundwater_conservation_district_permit_register_request.txt` |
| Plateau Underground Water Conservation and Supply District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `plateau_underground_water_conservation_and_supply_district_permit_register_request.txt` |
| Plum Creek Conservation District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `plum_creek_conservation_district_permit_register_request.txt` |
| Presidio County Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `presidio_county_underground_water_conservation_district_permit_register_request.txt` |
| Real-Edwards Conservation and Reclamation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `real_edwards_conservation_and_reclamation_district_permit_register_request.txt` |
| Red River Groundwater Conservation District | SITE_UNREACHABLE | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `red_river_groundwater_conservation_district_permit_register_request.txt` |
| Red Sands Groundwater Conservation District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `red_sands_groundwater_conservation_district_permit_register_request.txt` |
| Rolling Plains Groundwater Conservation District | SITE_UNREACHABLE | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `rolling_plains_groundwater_conservation_district_permit_register_request.txt` |
| Rusk County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | NARROWED | the District's well register (5,699 wells) from the public well layer it publishes through its dashboard vendo… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `rusk_county_groundwater_conservation_district_permit_register_request.txt` |
| San Patricio County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `san_patricio_county_groundwater_conservation_district_permit_register_request.txt` |
| Santa Rita Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `santa_rita_underground_water_conservation_district_permit_register_request.txt` |
| Saratoga Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `saratoga_underground_water_conservation_district_permit_register_request.txt` |
| South Plains Underground Water Conservation District | DATABASE_APP_ONLY | NARROWED | the District's 139-well water-level series 2014–2025 from its published item | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `south_plains_underground_water_conservation_district_permit_register_request.txt` |
| Southern Trinity Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `southern_trinity_groundwater_conservation_district_permit_register_request.txt` |
| Southwestern Travis County Groundwater Conservation District | SITE_UNREACHABLE | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `southwestern_travis_county_groundwater_conservation_district_permit_register_request.txt` |
| Starr County Drainage and Groundwater Conservation District | NO_WEBSITE | NARROWED | the District's well register (1,649 wells) from the public well layer it publishes through its dashboard vendo… | the permit register with permitted annual volume where the District keeps one, and reported production if any… | `starr_county_drainage_and_groundwater_conservation_district_permit_register_request.txt` |
| Terrell County Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `terrell_county_groundwater_conservation_district_permit_register_request.txt` |
| Upper Trinity Groundwater Conservation District | SITE_REFUSED | NEEDS_HUMAN_LOOK_FIRST |  | the permit register and five years of reported production (the template's two records) | `upper_trinity_groundwater_conservation_district_permit_register_request.txt` |
| Uvalde County Underground Water Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `uvalde_county_underground_water_conservation_district_permit_register_request.txt` |
| Wes-Tex Groundwater Conservation District | REACHED_NO_PERMIT_RECORD | READY_TO_SEND |  | the permit register and five years of reported production (the template's two records) | `wes_tex_groundwater_conservation_district_permit_register_request.txt` |

The queue itself is `data/water/district_request_queue.json` (sent, fee_quoted and response are recorded per row, all empty: its tests hold the prepared queue to that, so the reply logs are the record of what went). Nothing here sends.

## The frac-water question (32, all sent on 2026-10-31)

Each district below has rules that, as read by hand, say nothing either way about a well that supplies water for hydraulic fracturing. SILENT is not NO: the statute's rig-supply exemption (Water Code § 36.117(b)(2)) is all such rules offer, and whether a frac-supply well fits it is the district's to say. The letter asks for the existing records that govern such a well — any rule, board order or resolution, written policy or guidance, notice, or permit or registration form that applies to it, including any record that applies or declines to apply the rig-supply exemption — and accepts a statement that none exists, or a link, as a complete answer. Reworded 2026-10-30 so that no letter asks a yes-or-no question: the Public Information Act reaches records that exist and does not require a district to answer questions or create information. The charge estimate comes first. An answer is read by hand into the district's `oilfield:` block with the record it rests on.

| District | Asked in | Rules read | Letter |
|---|---|---|---|
| Bee Groundwater Conservation District | item 3 of its permit-register letter | Bee GCD Rules of the District, amended October 18, 2012 (read by hand 2026-10-29) | `bee_groundwater_conservation_district_permit_register_request.txt` |
| Brewster County Groundwater Conservation District | item 3 of its permit-register letter | Brewster County GCD Rules, December 11, 2025 (read by hand 2026-10-29) | `brewster_county_groundwater_conservation_district_permit_register_request.txt` |
| Coastal Bend Groundwater Conservation District | a letter of its own | Rules of the Coastal Bend GCD, adopted April 13, 2004, last amended November 14, 2023 (read by hand 2026-10-29) | `coastal_bend_groundwater_conservation_district_oilfield_water_question.txt` |
| Coastal Plains Groundwater Conservation District | a letter of its own | Rules of the Coastal Plains GCD, adopted May 25, 2004, effective August 1, 2004, amended September 15, 2022 (read by hand 2026-10-29) | `coastal_plains_groundwater_conservation_district_oilfield_water_question.txt` |
| Colorado County Groundwater Conservation District | item 3 of its permit-register letter | Colorado County GCD Rules & Regulations, originally adopted September 15, 2010, last amended March 18, 2026 (read by hand 2026-10-29) | `colorado_county_groundwater_conservation_district_permit_register_request.txt` |
| Crockett County Groundwater Conservation District | item 3 of its permit-register letter | Rules of the Crockett County GCD, as amended February 6, 2017 (read by hand 2026-10-29) | `crockett_county_groundwater_conservation_district_permit_register_request.txt` |
| Culberson County Groundwater Conservation District | item 3 of its permit-register letter | Rules of the Culberson County GCD, originally adopted August 24, 2011, as amended through April 22, 2026 (read by hand 2026-10-29) | `culberson_county_groundwater_conservation_district_permit_register_request.txt` |
| Evergreen Underground Water Conservation District | a letter of its own | Rules of the Evergreen UWCD, last amended by Board action August 21, 2026 (read by hand 2026-10-29) | `evergreen_underground_water_conservation_district_oilfield_water_question.txt` |
| Glasscock Groundwater Conservation District | item 3 of its permit-register letter | Rules and By-Laws of the Glasscock GCD, amended and adopted November 21, 2023 (read by hand 2026-10-29) | `glasscock_groundwater_conservation_district_permit_register_request.txt` |
| High Plains Underground Water Conservation District No. 1 | item 3 of its permit-register letter | Rules of the High Plains UWCD No. 1, adopted November 14, 2023, effective December 1, 2023 (read by hand 2026-10-29) | `high_plains_underground_water_conservation_district_no_1_permit_register_request.txt` |
| Irion County Water Conservation District | a letter of its own | Rules and Regulations of the Irion County WCD, adopted March 9, 2026 (read by hand 2026-10-29) | `irion_county_water_conservation_district_oilfield_water_question.txt` |
| Jeff Davis County Underground Water Conservation District | item 3 of its permit-register letter | Rules of the Jeff Davis County UWCD bound into the district's 2024 management plan, TWDB's copy (read by hand 2026-10-29) | `jeff_davis_county_underground_water_conservation_district_permit_register_request.txt` |
| Lipan-Kickapoo Water Conservation District | item 3 of its permit-register letter | Rules of the Lipan-Kickapoo WCD, adopted August 4, 2004 and amended November 1, 2006 and September 5, 2007, the full text the District's site links (read by hand 2026-10-29) | `lipan_kickapoo_water_conservation_district_permit_register_request.txt` |
| Llano Estacado Underground Water Conservation District | a letter of its own | Rules of the Llano Estacado UWCD as the District's website posts them (undated) (read by hand 2026-10-29) | `llano_estacado_underground_water_conservation_district_oilfield_water_question.txt` |
| Lone Wolf Groundwater Conservation District | item 3 of its permit-register letter | Lone Wolf GCD District Rules, adopted November 9, 1999 and amended through February 5, 2020, the scan the District's site links (read by hand 2026-10-29) | `lone_wolf_groundwater_conservation_district_permit_register_request.txt` |
| Lost Pines Groundwater Conservation District | item 3 of its permit-register letter | Rules of the Lost Pines GCD, last amended October 15, 2025 (read by hand 2026-10-29) | `lost_pines_groundwater_conservation_district_permit_register_request.txt` |
| Lower Trinity Groundwater Conservation District | item 3 of its permit-register letter | Lower Trinity GCD District Rules, adopted January 23, 2026 (read by hand 2026-10-29) | `lower_trinity_groundwater_conservation_district_permit_register_request.txt` |
| Mesa Underground Water Conservation District | item 3 of its permit-register letter | Rules of Mesa UWCD, effective December 17, 2014, amended and republished November 29, 2023 (read by hand 2026-10-29) | `mesa_underground_water_conservation_district_permit_register_request.txt` |
| Mid-East Texas Groundwater Conservation District | a letter of its own | Mid-East Texas GCD Rules, effective October 24, 2023 (read by hand 2026-10-29) | `mid_east_texas_groundwater_conservation_district_oilfield_water_question.txt` |
| Middle Pecos Groundwater Conservation District | a letter of its own | Middle Pecos GCD Rules, effective November 18, 2025 (read by hand 2026-10-29) | `middle_pecos_groundwater_conservation_district_oilfield_water_question.txt` |
| Neches and Trinity Valleys Groundwater Conservation District | item 3 of its permit-register letter | Neches and Trinity Valleys GCD Rules, effective June 11, 2003, last amended July 18, 2024 (read by hand 2026-10-29) | `neches_and_trinity_valleys_groundwater_conservation_district_permit_register_request.txt` |
| North Plains Groundwater Conservation District | a letter of its own | Adopted Rules of the North Plains GCD, adopted August 13, 2025 and effective September 1, 2025 (read by hand 2026-10-29) | `north_plains_groundwater_conservation_district_oilfield_water_question.txt` |
| North Texas Groundwater Conservation District | item 3 of its permit-register letter | Rules of the North Texas GCD, as amended on July 14, 2026 (read by hand 2026-10-29) | `north_texas_groundwater_conservation_district_permit_register_request.txt` |
| Panhandle Groundwater Conservation District | a letter of its own | Rules of the Panhandle GCD, approved July 9, 2026 (read by hand 2026-10-29) | `panhandle_groundwater_conservation_district_oilfield_water_question.txt` |
| Pecan Valley Groundwater Conservation District | item 3 of its permit-register letter | Rules of the Pecan Valley GCD, first adopted February 16, 2004, revision adopted and effective November 21, 2023 (read by hand 2026-10-29) | `pecan_valley_groundwater_conservation_district_permit_register_request.txt` |
| Pineywoods Groundwater Conservation District | item 3 of its permit-register letter | Pineywoods GCD District Rules, revised March 23, 2026 (read by hand 2026-10-29) | `pineywoods_groundwater_conservation_district_permit_register_request.txt` |
| Santa Rita Underground Water Conservation District | item 3 of its permit-register letter | Santa Rita UWCD Rules, amended November 28, 2023 (read by hand 2026-10-29) | `santa_rita_underground_water_conservation_district_permit_register_request.txt` |
| South Plains Underground Water Conservation District | item 3 of its permit-register letter | South Plains UWCD Rules, amended September 1, 2009, effective October 6, 2009 (read by hand 2026-10-29) | `south_plains_underground_water_conservation_district_permit_register_request.txt` |
| Southeast Texas Groundwater Conservation District | a letter of its own | Southeast Texas GCD District Rules, published as amended November 9, 2023 (read by hand 2026-10-29) | `southeast_texas_groundwater_conservation_district_oilfield_water_question.txt` |
| Sutton County Underground Water Conservation District | a letter of its own | Amended District Rules of the Sutton County UWCD, approved November 14, 2023 (read by hand 2026-10-29) | `sutton_county_underground_water_conservation_district_oilfield_water_question.txt` |
| Terrell County Groundwater Conservation District | item 3 of its permit-register letter | Terrell County GCD Rules, adopted October 29, 2014, as amended September 3, 2025 (read by hand 2026-10-29) | `terrell_county_groundwater_conservation_district_permit_register_request.txt` |
| Wintergarden Groundwater Conservation District | a letter of its own | Wintergarden GCD Official District Rules and Regulations, adopted May 13, 2026 (read by hand 2026-10-29) | `wintergarden_groundwater_conservation_district_oilfield_water_question.txt` |

Duval County GCD is asked for its rules as adopted, as item 3 of `duval_county_groundwater_conservation_district_permit_register_request.txt`.

## The oil set: send checklist (prepared 2026-10-30; sent 2026-10-31)

**Sent on 2026-10-31**, all nine, by Claude Code from Ethan's Gmail (esserethan3@gmail.com) at his instruction that day: "gather
the drafts and send the emails ... I want them to provide everything." The texts sent, each recipient, where its address came
from and the Gmail id are in `sent/2026-10-31/`; the replies are due 2026-11-17 (`oil_set_reply_log.csv`). The other 24 frac
questions went the same evening, at Ethan's word, the same way (`frac24_reply_log.csv`; replies due 2026-11-17). The
paragraph below is the checklist as prepared.

**The send packet** is `OIL_SET_SEND_PACKET.md` (round 5, step 45, 2026-10-31): for each of the nine, the District's
office contact as its own website published it, its TWDB and TCEQ entries, a subject line, and the letter as
ready-to-send text, written from the letter files by `make_oil_set_packet.py`. Replies go in `oil_set_reply_log.csv`,
apart from rule text; `pia_due.py --log` sets each reply date, ten business days after the send.

Ethan chose, on 2026-10-30, to ready the letters for the eight districts where oilfield water is most sought, and Duval
County, and to hold the other 24 frac questions. **Nothing below has been sent, and nothing is sent until Ethan says so.**
The districts are ordered by drillers' reports filed for frac supply since 2016 inside each district's mapped boundary
(TWDB's submitted drillers' reports, ProposedUse Fracking Supply and Rig Supply, counted against TWDB's district map on
2026-10-30). Those reports undercount frac water, which also comes from older wells and recycled produced water.

| # | District | Frac / rig reports since 2016 (all years) | Letter | What else the letter asks | Readiness | Website on record |
|---:|---|---|---|---|---|---|
| 1 | Santa Rita UWCD | 249 / 263 (369 / 913) | `santa_rita_underground_water_conservation_district_permit_register_request.txt` | items 1–2: the permit register and five years of reported production; the frac question is item 3 | READY_TO_SEND | http://www.santaritauwcd.org/ |
| 2 | Glasscock GCD | 161 / 331 (185 / 964) | `glasscock_groundwater_conservation_district_permit_register_request.txt` | the same, frac as item 3 | READY_TO_SEND | http://glasscock-groundwater.org/ |
| 3 | Mesa UWCD | 105 / 94 (106 / 147) | `mesa_underground_water_conservation_district_permit_register_request.txt` | the same, frac as item 3 | READY_TO_SEND | https://www.mesauwcd.org/ |
| 4 | Wintergarden GCD | 94 / 35 (157 / 517) | `wintergarden_groundwater_conservation_district_oilfield_water_question.txt` | nothing else: a letter of its own | — | https://wgcd.net/ |
| 5 | Middle Pecos GCD | 65 / 43 (70 / 145) | `middle_pecos_groundwater_conservation_district_oilfield_water_question.txt` | nothing else; the Fort Stockton golden parcel lies under it, so an answer changes that row and it is re-checked by hand | — | https://www.middlepecosgcd.org/ |
| 6 | Evergreen UWCD | 55 / 77 (161 / 580) | `evergreen_underground_water_conservation_district_oilfield_water_question.txt` | nothing else | — | http://www.evergreenuwcd.org |
| 7 | Irion County WCD | 31 / 67 (130 / 264) | `irion_county_water_conservation_district_oilfield_water_question.txt` | nothing else | — | http://www.irionwcd.org/ |
| 8 | Pecan Valley GCD | 31 / 61 (98 / 597) | `pecan_valley_groundwater_conservation_district_permit_register_request.txt` | permitted volumes and production only (its well register is already held from the Halff GMS layer); frac as item 3 | NARROWED | https://www.pvgcd.org/ |
| 9 | Duval County GCD | 0 / 5 (0 / 40) | `duval_county_groundwater_conservation_district_permit_register_request.txt` | permitted volumes and production (its well register is already held); item 3 asks for its rules as adopted on July 29, 2026 with their effective date | NARROWED | http://www.duvalgcd.com/ |

**Before any of these is sent, a person:**

1. Confirms the recipient (the Public Information Officer or General Manager, and their e-mail or postal address) from
   the district's own website, its TWDB directory entry and TCEQ's GCD contact list. This project stores no officer's name
   or address.
2. Replaces `{REQUESTER NAME}` and `{REQUESTER E-MAIL OR ADDRESS}` with the requester's own.
3. Reads the letter once more. Each asks only for existing records; a statement that none exists, or a link, is a
   complete answer; the itemised estimate is asked for first if the charge would exceed $40 (§ 552.2615).
4. Sends it, and records the date in `data/water/district_request_queue.json` (`sent`), one row per letter.

**Checked before this list was made (2026-10-30):** Ethan's Gmail holds no thread with any of the nine districts, by
their web domains or by name beside "groundwater" or "water conservation district", and no earlier Public Information
Act request about groundwater. None of them has been written to, so none would be asked twice. Checked again on
2026-10-31 for the packet: still none (the threads the names turn up are the county clerks' deed-records campaign, a
different office).

**When a district answers:** a charge estimate came back to Ethan, and no charge was accepted without him. Since
2026-11-01, when Ethan said "i dont care what it cost", an estimate is answered the same day with an acceptance drafted
in the district's own thread for him to send, and any invoice or deposit goes to him to pay (the status doc, round 6
step 55, "Fees"). Records are read by hand into the district's `oilfield:` block in `data/water/district_rules.yaml`, with the record each answer rests
on and its date; a statement that no record exists is kept as the district's statement, dated, apart from rule text, and
the row stays SILENT. The response is noted in the queue (`response`, `fee_quoted`).

**Held, then sent:** the other 24 frac questions — Bee, Brewster, Coastal Bend, Coastal Plains, Colorado, Crockett,
Culberson, High Plains, Jeff Davis, Lipan-Kickapoo, Llano Estacado, Lone Wolf, Lost Pines, Lower Trinity, Mid-East Texas,
Neches and Trinity Valleys, North Plains, North Texas, Panhandle, Pineywoods, South Plains, Southeast Texas, Sutton and
Terrell — each with from 0 to 22 frac-supply reports since 2016. They were sent on the evening of 2026-10-31, at Ethan's
word, from his Gmail the same way as the oil set: the texts are in `sent/2026-10-31/` (11 to 34), the log is
`frac24_reply_log.csv`, and the replies are due 2026-11-17.

## What arrives, and where it goes

| Response | Importer | Store | Line |
|---|---|---|---|
| Chapter 210 authorisations list | `platform/bulk/import_reclaimed_auth.py` (built) | `data/water/reclaimed_auth.json` | wastewater outfalls line |
| SDWIS/State capacity extract | to be built against the agency's field list | `data/water/pws_capacity.json` | water-system line, keeping design capacity, reported use, screening headroom, committed demand and provider-confirmed availability in separate fields |
| WUD extract | to be built against the agency's field list | `data/water/ccn_pws.json` | `ccnprovider` resolves the UNRESOLVED_PWS sentence by number |
| a district's permit register (CSV/XLSX) | `platform/bulk/import_district_permit_register.py` (built; aggregates only, holder columns dropped by name) | `data/water/district_permit_registers/<slug>.json` | beside the district's rules on the water line, once a render module reads the folder |

Sending is a decision a person makes. Nothing here sends.

# The permit-register letters ready to send (oilfield-water round 10, step 88)

**Not sent.** Round 10 approved sending these, by Ethan or by Claude Code in a session he is present in, at his word.
Each file holds the text as it would go: the drafted letter under `districts/` with the same three changes the 10-31
letters carried (copies of the records themselves even where posted online, delivery as e-mail attachments, the
sign-off filled in). Once sent, each row of `../../registers_reply_log.csv` gets its sent date and Gmail id, and
`python3 records_requests/water/pia_due.py --log records_requests/water/registers_reply_log.csv` fills the due dates.

**Who is on the list (36).** Round 6's count left 43 of the 64 drafted permit-register letters unsent. The plan skips any
district whose register is already read from a public source, or that has answered:
- *Skipped, register held (8):* Brush Country, Fort Bend Subsidence, Gonzales County, Harris-Galveston Subsidence,
  Hickory, Middle Trinity, Rusk County and Starr County. Each one's well register is read from its public layer, and its
  letter asked only for permitted volumes and production.
- *None has answered:* Gmail holds no earlier thread with any of the 36, searched by each one's domain or address on
  2026-11-04.
- *Added:* Prairielands GCD, by round 10's own decision (its letter is hand-prepared, below).

**Addresses.** From TCEQ's GCD contact list of 2026-06-12 (`gcd-contact-list.pdf`, sha256 `153be4a7c670e2f4…`) and,
where the District's own site gives a general address, from the site, as on 10-31. Where only a named staff member's
mailbox is published, the request goes there and this folder records only the mailbox's domain, keeping no officer's name
or address. Notes:
- *San Patricio County GCD:* TCEQ's list gives Live Oak UWCD's address for it; the District's own site gives its own,
  which is used.
- *Medina County GCD:* its site and TCEQ's list give different general-manager addresses; one is To, the other Cc.
- *Garza County UWCD and Wes-Tex GCD* are reached at county mailboxes (`co.garza.tx.us`, `co.nolan.tx.us`). Those are
  the districts' contacts, not the county clerks the deed-records campaign wrote to.
- *Red Sands GCD:* TCEQ's list gives a mailbox at a law firm; the District's site answered 503 on 2026-09-22 and again
  on 2026-11-04.
- *Hudspeth County UWCD No. 1:* TWDB listed no website; TCEQ's list now gives one.

**Readiness.** As prepared on 2026-09-22:
- *READY_TO_SEND (16):* the site showed no register.
- *NARROWED (3):* the letter asks only for what is not held.
- *NEEDS_CONTACT_ROUTE (4):* no website; TCEQ's list is the route.
- *NEEDS_HUMAN_LOOK_FIRST (13):* the site refused or did not answer the reader. The queue's rule is that a person opens
  it once before sending, in case the District publishes the register. The letters ask for copies even where records are
  posted, so a District that does publish can attach them.

**Prairielands GCD.** The plan's reason (its register frozen behind a token) holds only in part. What answers "Token
Required" is a consultant's 105-point subset on ArcGIS Online; the District's own register on Halff's server, 3,482 wells
when read on 2026-09-22, still answers. So its letter is narrowed like the eight skipped above, asking for permitted
volumes and production. The 2026-09-22 store is kept.

| # | District | To | Readiness as prepared | File |
|---|---|---|---|---|
| 35 | Central Texas Groundwater Conservation District | district@centraltexasgcd.org | READY_TO_SEND | `35_central_texas_groundwater_conservation_district.txt` |
| 36 | Garza County Underground Water Conservation District | a named staff mailbox at co.garza.tx.us | READY_TO_SEND | `36_garza_county_underground_water_conservation_district.txt` |
| 37 | Gateway Groundwater Conservation District | gatewaygcd@att.net | READY_TO_SEND | `37_gateway_groundwater_conservation_district.txt` |
| 38 | Guadalupe County Groundwater Conservation District | gcgcd@gcgcd.org | READY_TO_SEND | `38_guadalupe_county_groundwater_conservation_district.txt` |
| 39 | Hemphill County Underground Water Conservation District | a named staff mailbox at hemphilluwcd.org | READY_TO_SEND | `39_hemphill_county_underground_water_conservation_district.txt` |
| 40 | Kenedy County Groundwater Conservation District | general_manager@kenedygcd.com | READY_TO_SEND | `40_kenedy_county_groundwater_conservation_district.txt` |
| 41 | Live Oak Underground Water Conservation District | louwcd@yahoo.com | READY_TO_SEND | `41_live_oak_underground_water_conservation_district.txt` |
| 42 | Medina County Groundwater Conservation District | gm@mcgcd.org; cc gmmcgcd@att.net | READY_TO_SEND | `42_medina_county_groundwater_conservation_district.txt` |
| 43 | Plateau Underground Water Conservation and Supply District | a named staff mailbox at plateauuwcsd.com | READY_TO_SEND | `43_plateau_underground_water_conservation_and_supply_district.txt` |
| 44 | Presidio County Underground Water Conservation District | info@pcuwcd.org | READY_TO_SEND | `44_presidio_county_underground_water_conservation_district.txt` |
| 45 | Real-Edwards Conservation and Reclamation District | info@recrd.org | READY_TO_SEND | `45_real_edwards_conservation_and_reclamation_district.txt` |
| 46 | San Patricio County Groundwater Conservation District | spcgcd@yahoo.com | READY_TO_SEND | `46_san_patricio_county_groundwater_conservation_district.txt` |
| 47 | Saratoga Underground Water Conservation District | saratogauwcd@gmail.com | READY_TO_SEND | `47_saratoga_underground_water_conservation_district.txt` |
| 48 | Southern Trinity Groundwater Conservation District | stgcd@stgcd.org | READY_TO_SEND | `48_southern_trinity_groundwater_conservation_district.txt` |
| 49 | Uvalde County Underground Water Conservation District | ucuwcd@sbcglobal.net | READY_TO_SEND | `49_uvalde_county_underground_water_conservation_district.txt` |
| 50 | Wes-Tex Groundwater Conservation District | a named staff mailbox at co.nolan.tx.us | READY_TO_SEND | `50_wes_tex_groundwater_conservation_district.txt` |
| 51 | Blanco-Pedernales Groundwater Conservation District | office@blancogroundwatertx.gov | NARROWED | `51_blanco_pedernales_groundwater_conservation_district.txt` |
| 52 | Comal Trinity Groundwater Conservation District | admin@comaltrinitygcd.com | NARROWED | `52_comal_trinity_groundwater_conservation_district.txt` |
| 53 | Prairielands Groundwater Conservation District | a named staff mailbox at prairielandsgcd.org | NARROWED | `53_prairielands_groundwater_conservation_district.txt` |
| 54 | Clear Fork Groundwater Conservation District | clearforkgcd@gmail.com | NEEDS_CONTACT_ROUTE | `54_clear_fork_groundwater_conservation_district.txt` |
| 55 | Coke County Underground Water Conservation District | ccuwcd@wcc.net | NEEDS_CONTACT_ROUTE | `55_coke_county_underground_water_conservation_district.txt` |
| 56 | Hudspeth County Underground Water Conservation District No. 1 | hcuwcd1@dellcity.com | NEEDS_CONTACT_ROUTE | `56_hudspeth_county_underground_water_conservation_district_no_1.txt` |
| 57 | Menard County Underground Water District | manager@menardcountyuwd.org | NEEDS_CONTACT_ROUTE | `57_menard_county_underground_water_district.txt` |
| 58 | Bandera County River Authority and Groundwater District | a named staff mailbox at bcragd.org | NEEDS_HUMAN_LOOK_FIRST | `58_bandera_county_river_authority_and_groundwater_district.txt` |
| 59 | Goliad County Groundwater Conservation District | gcgcd@goliadcogcd.org | NEEDS_HUMAN_LOOK_FIRST | `59_goliad_county_groundwater_conservation_district.txt` |
| 60 | Hays Trinity Groundwater Conservation District | gm@haysgroundwater.com | NEEDS_HUMAN_LOOK_FIRST | `60_hays_trinity_groundwater_conservation_district.txt` |
| 61 | Hill Country Underground Water Conservation District | hcuwcd@austin.rr.com | NEEDS_HUMAN_LOOK_FIRST | `61_hill_country_underground_water_conservation_district.txt` |
| 62 | Lone Star Groundwater Conservation District | info@lonestargcd.org | NEEDS_HUMAN_LOOK_FIRST | `62_lone_star_groundwater_conservation_district.txt` |
| 63 | McMullen Groundwater Conservation District | mcmullengcd@yahoo.com | NEEDS_HUMAN_LOOK_FIRST | `63_mcmullen_groundwater_conservation_district.txt` |
| 64 | Mesquite Groundwater Conservation District | manager@mesquitegcd.gov | NEEDS_HUMAN_LOOK_FIRST | `64_mesquite_groundwater_conservation_district.txt` |
| 65 | Plum Creek Conservation District | info@pccd.org | NEEDS_HUMAN_LOOK_FIRST | `65_plum_creek_conservation_district.txt` |
| 66 | Red River Groundwater Conservation District | rrgcd@redrivergcd.org | NEEDS_HUMAN_LOOK_FIRST | `66_red_river_groundwater_conservation_district.txt` |
| 67 | Red Sands Groundwater Conservation District | a named staff mailbox at ekrattorneys.com | NEEDS_HUMAN_LOOK_FIRST | `67_red_sands_groundwater_conservation_district.txt` |
| 68 | Rolling Plains Groundwater Conservation District | info@rollingplainsgcd.gov | NEEDS_HUMAN_LOOK_FIRST | `68_rolling_plains_groundwater_conservation_district.txt` |
| 69 | Southwestern Travis County Groundwater Conservation District | generalmanager@swtcgcd.org | NEEDS_HUMAN_LOOK_FIRST | `69_southwestern_travis_county_groundwater_conservation_district.txt` |
| 70 | Upper Trinity Groundwater Conservation District | a named staff mailbox at uppertrinitygcd.com | NEEDS_HUMAN_LOOK_FIRST | `70_upper_trinity_groundwater_conservation_district.txt` |

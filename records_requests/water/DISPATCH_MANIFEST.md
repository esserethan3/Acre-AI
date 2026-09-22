# Records requests — water (dispatch manifest, 2026-09-21)

**Nothing on this page has been sent.** Sending, accepting a fee, buying data
or licensing a feed is a decision a person makes; this manifest exists so that
decision can be made with the letter, the recipient and the reason in front of
it. Every letter asks for the charge estimate FIRST.

| Bin | Requests | Meaning |
|---|---:|---|
| quote_first | 2 | ready: a recipient is on file, no fee has been quoted, the letter asks for the estimate first |
| prepared_as_a_document | 1 | ready in prose rather than as a letter: `platform/docs/reclaimed-water-request.md` (Chapter 210 authorisations); its import path is built |
| sent | 0 | already sent — awaiting a response |

## quote_first (2)

| Request | Recipient | Contact page | What it unlocks | Why no public route | Letter |
|---|---|---|---|---|---|
| SDWIS/State facility and capacity extract | TCEQ Public Information / Records Management | https://www.tceq.texas.gov/agency/data/records-services/reqinfo | design capacity by facility type, reported maximum and average daily demand, purchased-water relationships and quantities, connections and population — joined to every PWS-keyed store by PWS id | the DW ArcGIS service carries only intakes, regions and counties; the Drinking Water Viewer's backend answers HTTP 500 to every direct request including `$metadata` (probed 2026-09-21); no bulk export is offered | `tceq_sdwis_facility_capacity_request.txt` |
| Water Utility Database extract (CCN ↔ PWS) | TCEQ Public Information / Records Management | https://www.tceq.texas.gov/agency/data/records-services/reqinfo | the crosswalk from a parcel's CCN number to the PWS id every SDWIS, water-loss, compliance and enforcement store is keyed by; one-to-many and historical rows kept with dates | the PUC register carries no PWS id, the TWDB service-area layer no CCN, TCEQ's map services neither; the WUD is the one official record with both, and it sits behind a viewer | `tceq_water_utility_database_request.txt` |

## What arrives, and where it goes

| Response | Importer | Store | Line |
|---|---|---|---|
| Chapter 210 authorisations list | `platform/bulk/import_reclaimed_auth.py` (built) | `data/water/reclaimed_auth.json` | wastewater outfalls line |
| SDWIS/State capacity extract | to be built against the agency's field list | `data/water/pws_capacity.json` | water-system line, keeping design capacity, reported use, screening headroom, committed demand and provider-confirmed availability in separate fields |
| WUD extract | to be built against the agency's field list | `data/water/ccn_pws.json` | `ccnprovider` resolves the UNRESOLVED_PWS sentence by number |

Sending is a decision a person makes. Nothing here sends.

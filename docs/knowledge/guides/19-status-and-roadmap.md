# Status, open items and the roadmap (as of 2026-10-28; the water and CI rows 2026-11-16)

Every figure below carries the date of the document it comes from; the generated files in this pack (`30-`, `31-`,
`32-`) were counted on the day the pack was built. When a number matters, re-run the generator named beside it.

## Where things stand

| Area | State | As of / source |
|---|---|---|
| **Parcels** | 12,122,481 parcels in 253 counties with 248 engine fields in the statewide index; Donley had no parcel file; Burnet's Regrid-based file was destroyed 2026-10-09 and its large tracts reloaded from the state collection (StratMap) on 2026-10-18 | README; `docs/data-licensing.md`; git history |
| **Intake passes** | 31 passes / 183 fields (README); the field dictionary now lists 388 fields across 44 modules; ledger 2026-09-16: most passes ok in 144–146 of 253 counties with the parcel-repair re-run pending in the rest; `gwdb` later completed in all 253 | `data-intake-plan.md`, `site-fields.md`, `water-coverage.md` |
| **County rules** | all 254 counties encoded: 154 from a county's or groundwater district's own document, 6 on a reported figure, 94 at the state floor with their order unread; 1,089 cited facts (729 verified, 357 unverified, 2 in flux); 5 stale; 36 counties' blocking facts lapse between 2027-01-18 and 2027-03-04 unless a person opens their documents (`docs/spec-freshness.md`) | `county_rules.yaml` 0.3.0-alpha, counted 2026-12-30 |
| **Engine** | gate-then-score with bands; dsl-2.1 develop-lots model (2026-12-31); 231/231 self-consistency checks pass; **calibration not started** (no broker verdicts) | `landbacktest.py` |
| **Leads** | 234,440 leads in 724 datasets (82,249 value, 75,891 industrial, 43,600 energy, 32,700 solar) | README |
| **Statewide develop-lots screen** | 56 tracts statewide at 65+, 22 in the Hill Country at 60+ (financial imputed at 25 everywhere) | 2026-10-08 screen |
| **Water** | the state's public water record from every agency integrated (GWDB, SDR, USGS, WQP, PWS/SDWIS, CCNs, districts, DFC/MAG/TERS/GAM, water rights, WAM inputs, climate); 16 datasets with real work remaining; the oilfield-water stack on top (the Railroad Commission, FracFocus, TexNet, USGS, and 91 districts' rules on oilfield water read by hand); 71 records requests sent at Ethan's instruction (34 on 2026-10-31, 37 on 2026-11-04), 30 answered and four charges quoted by 2026-11-16 | `water-gaps.md` (2026-09-22), `water-coverage.md`, `oilfield-water.md`, the request logs (2026-11-16) |
| **Tax roll** | 131 of 254 counties stamped from the districts' own exports; 112 PIA letters ready, none sent | `taxroll-sweep.md`, taxroll manifest (2026-09-15) |
| **Delinquency** | 254 of 254 researched (13 automated, 1 download, 3 portal, 6 partial, 2 blocked, 229 records request required); 238 letters prepared, none sent | registry; manifest (2026-09-14) |
| **Deeds** | CAD deed references in 64 counties (5.4 M parcels); 300 Harris clerk index rows; 0 document images read | `deeds-coverage.md` (2026-09-21) |
| **Clerk bulk-records campaign** | 157 counties quoted, 19 quote pending, 11 acknowledged, 13 with a question/form open, 47 no reply recorded, 5 no bulk offered, Bexar ordered (free; drive to send), Martin purchased; quoting phase | tracker (2026-10-17) |
| **Martin archive** | delivered archive manifest, page reading, index reconciliation and links built and run (347,085 index entries, 46,421 confirmed; 47,143 documents linked); **paused 2026-10-25** | `data/records/martin/` |
| **Portal** | feature-complete product (search, site intelligence, memo, pipeline, monitoring, verification, research agent, data room, CRM, knowledge network, API, presentation mode); security-reviewed; **not deployed** (hosting is the account owner's decision) | `hosting-handoff.md` (2026-09-23) |
| **Films** | a series of films since 2026-10-08 (statewide, land records, product demo, showcase, Hill Country, Martin, Central Texas, Hill Country ranches); the developer demonstration (water, infrastructure, subdivision feasibility, clerk records) delivered 2026-10-28 at native 1920×972 with a private player page | `16-films-and-media.md` |
| **CI** | a smoke job on pull requests, the full job on main and nightly; run 3512 passed, 21.4 min | 2026-11-16 |
| **Customers** | 0 paying (demo workspace); the plan targets five design partners | `company-plan.md` |

## What limits the product (in order of how much it moves the result)

1. **Revenue / comparable sales** — Texas is non-disclosure; asking bands at 0.20–0.45 confidence are the weakest input,
   and the Regrid subscription is cancelled. Closing it needs an MLS/IDX feed through a broker, title-company data, a
   licensed deed index, or the clerk records themselves (transfer prices are not on deeds, but transfers and timing are).
2. **Discovery** — what is for sale. MLS is the only real "for sale" signal.
3. **County ordinances** — 94 counties at the state floor (upper-bound yields); the ordinance queue orders them by the
   value leads they hold; PIA letters are drafted.
4. **Calibration** — a broker's blind read of a packet, then outcomes from the portal's pipeline (200 for the success model).
5. **Clerk records at scale** — the quotes are in for 157 counties; buying is Ethan's decision county by county; the
   import, index format and archive pipeline are ready for the first drive.

## Roadmap (from `ROADMAP.md`, `ENGINE.md` part 2 and `company-plan.md`)

- **The deal-flow pivot**: (1) assessed-value mispricing screen — shipped; (2) real asking prices from licensed listing
  feeds joined to the same parcels; (3) path-of-growth targeting (septic-permit archives, new plat filings, CCN expansion
  applications, TxDOT lettings) crossed with the mispricing screen; (4) calibration against outcomes (deed-transfer
  evidence on flagged vs unflagged parcels).
- **Company, next twelve months**: five paid design partners (two data-center, one industrial, one residential, one land)
  on pilot terms in exchange for recorded outcomes and a quarterly "money saved" number; measure money saved on every
  project; train the score on outcomes once 200 decisions exist; remove founder dependency (every step a documented
  command); data before datasets — the freeway-exit stamp statewide and roll-history depth for tenure.
- **Engine**: carry parcel polygons into the bulk path; self-hosted routing for volume; provenance re-verification on a
  schedule; privately severed minerals from clerk records; RRC production data.
- **2028 goals**: 20 paying customers, $2.0M+ ARR, 1,000+ recorded outcomes, all 254 counties' rules read from an instrument.

## Decisions waiting on a person (Ethan)

- Which clerk backfiles to buy, and when (and the drive and label logistics each county asked for).
- Whether and when to send the prepared request batches (tax rolls, delinquency, ordinances, and the water letters
  still unsent), county by county; paying the water requests' four quoted charges (TCEQ $72.00, Colorado County GCD
  $50.00, Jeff Davis County UWCD $36.00, Hemphill County UWCD $15.00); and sending the follow-up drafts, from
  2026-11-18.
- Hosting for the portal (VM, domain, backups) and the first design partners.
- Licensing a listing or sales feed (MLS/IDX, title data) — terms to get in writing are in `ref-regrid-call-playbook.md`.
- Whether the Martin archive work resumes.
- Sharing the developer film's player page (it is private until shared).

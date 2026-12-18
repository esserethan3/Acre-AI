# Data dictionary

The integration's own vocabulary. Every term here is defined in code under `platform/integration/`.

## Property identity

| Term | Meaning |
|---|---|
| `uid` | canonical id: `tx:<fips>:a<abstract>:b<block>:s<section>`, or `tx:<fips>:cad:<account>` |
| survey unit | `{county_fips, abstract, block, section}`, each normalised; a missing part is null |
| identifier kinds | county_fips, county, cad_account, parcel_id, geo_id, abstract, survey, block, section, tract, |
| | legal_description, instrument, volume_page, rrc_lease, api, water_well, mineral_property, |
| | renovo_tract, acre_site |
| match | one identifier attached to a property: `id`, `identifier {kind, value, source, as_of}`, `method`, |
| | `confidence`, `evidence[]`, `conflicts[]`, `source`, `source_date`, `verification`, `needs_review`, |
| | `linked` |
| method | exact_identifier, survey_section, user_confirmed (high); survey_partial, legal_description, |
| | spatial_overlap (medium, review); account_pattern, name_only (low, review) |
| verification | unverified, machine_checked, human_reviewed, confirmed, rejected |
| conflict | a stated disagreement between sources; it lowers a match to low confidence and puts it in review |
| `linked` | true for a match that needs no review, or one a person confirmed; never when rejected |

## Provenance

| Term | Meaning |
|---|---|
| basis `measured` | computed from geometry or counted from records held here |
| basis `reported` | as a source states it (the roll's acres, the Commission's map, a permit) |
| basis `estimated` | computed from stated assumptions (wells at a yield, a score) |
| basis `inferred` | drawn from other facts (an outline grouped without a centroid) |
| basis `unverified` | not checked by a person (machine checks, linked citations) |
| availability | `available`, `stale`, `incomplete`, `unavailable`, `restricted`, `not_configured`, each |
| | with `source`, `reason`, `as_of` and `detail` |
| evidence | `{claim, basis, source, value?, unit?, locator?, as_of?, note?}` |

## Acreage

| Field | Meaning |
|---|---|
| `mapped_acres` | the drawn acres of the distinct outlines, each counted once (measured) |
| `appraisal_acres` | the sum of the accounts' legal acres on the roll (reported) |
| `discrepancy_acres`, `discrepancy_pct` | mapped minus appraisal, and as a share of the appraisal acres |
| `drawn_acres_if_each_account_were_counted` | what double counting would give; shown, never used |
| `outlines[]` | groups of accounts on one outline: `accounts`, `acres`, `grouped_by`, `basis` |
| requirement `status` | `met`, `not_met`, or `unresolved` when the measures disagree or a figure is missing |
| `verify_by_survey` | true whenever the requirement is not plainly met by every measure |

## Account properties (no dossier)

| Field | Meaning |
|---|---|
| `kind` | `account` for a property known by its appraisal accounts; a dossier's workspace has no `kind` |
| outline group | accounts the inventory draws on one outline: the same centroid, drawn acres within 0.05 ac |
| link status | the archive's tie of a document to an account: `corroborated`, `candidate` (used); |
| | `same_survey_only`, `names_only`, `conflict` (counted, never used) |
| `documents[]` | `doc_id`, `link`, `kind`, `type`, `filed`, `series`, `volume`, `page`, `ref`, `instrument`, |
| | `parties` (withheld); read from the archive's own document files |
| `links_as_of` | the date the archive's links were built (their own summary) |

## The pilot manifest

`data/integration/martin_pilot.json`: `rules` (the rules' version), `built`, `tracts[]` with `uid`, `accounts`,
`point`, `roll_acres`, `drawn_acres`, `discrepancy_pct`, `pieces`, `links` (counts by status),
`wells_within_a_mile`, `aquifers`, `surface` (overlay layers at the point), `chosen_by`, `categories`, and
`covered` (tracts per category) and `short` (a category the records could not fill).

## Water demand

`profile(value, unit, days, peak_factor, well_yield_gpm)` gives `average` and `peak` in gpm, gpd, bbl/day, afy
and mgd, the `period` volume in gallons and acre-feet, and `wells_at_yield` (estimated). 1 acre-foot =
325,851.43 gallons; 1 barrel = 42 gallons. The tab's `never` line states what the figures do not say.

## Wells

| Field | Meaning |
|---|---|
| `api10` | the Commission's API number as `42-ccc-nnnnn` |
| `on_tract`, `lateral_under` | the dossier's reading of the Commission's map (reported) |
| `surface_survey` | the drilling permit's surface section, block and abstract (reported) |
| `placement.kind` | `on` (both sources agree it is on the tract), `off` (a lateral from elsewhere), `disputed`, |
| | `near` (an account property's well within a mile of the point; on or off is not known) |
| `placement.say` | the placement in words, naming both sources when they disagree |
| `position` | surface and bottom-hole coordinates from the county's well store |

## Renovo's tracts (the Minerals tab)

| Field | Meaning |
|---|---|
| `renovo_tract` | Renovo's survey-tract id |
| `labels` | Renovo's county, abstract, block and section for it, normalised as Acre's are |
| `agree`, `conflict` | the parts that agree with the property's survey unit, and those that differ |
| `method` | what a match would be: `survey_section` (all agree), `survey_partial`, or none (a conflict) |
| `acres`, `wells`, `hbp`, `opportunity` | as Renovo reports them; unverified here |
| `mineral_desk` | `<RENOVO_WEB_URL>/mineral/#/tract/<id>/overview`, only when every label agrees |

A candidate is never merged into the property: it is listed, and a person decides (D-05, D-34).

## Outline

`location.outline` and `tabs.surface.outline`: `availability` and `outlines[]`, each `accounts`, `prop_id`,
`drawn_acres` (measured from the rings), `gis_acres`, `legal_acres`, `tax_year`, `fetched`, `synthetic`, `source`
(and `rings` in the surface tab and the places file). Read only from the portal's outline cache; never fetched.

## Title

| Field | Meaning |
|---|---|
| `register_as_of` | the date the dossier's register was made (the historical snapshot) |
| `reconcile_as_of` | the date of the later reconciliation of index entries to documents |
| `then`, `now` | located and read counts as of each date, kept side by side |
| `instruments[]` | `ref`, `filed`, `type`, `lane`, `part_of_section`, `index_entries`, `index_sources`, `located`, |
| | `doc_id`, `pdf_pages`, `read`, `machine_checked`, `tied`, `cites`, `cited_by`, `parties` (withheld) |
| `lease_release[]` | a lease and the release that cites it, with the link's basis and the cited volume's series |
| `unresolved_citations` | citations made by read instruments, by status: not located, not read yet, not delivered |
| `search_limits` | the index's own limits by years, as the dossier records them |

## Infrastructure (platform/integration/sources/acre_infra.py)

From the tract's point: the nearest state or US highway, rail line, interchange, public airport, freight terminal
and traffic count station (`nearest[]`: what, name, `distance_mi`, the layer's `retrieved` date, or `within_mi`
when none is inside the search); the wind turbines, solar projects, dams and restricted bridges within a radius
(`within[]`: count, `radius_mi`, solar `mw_ac`, dams `high_hazard`); and the electric, water and sewer
territories and public water system areas at the point (`territories[]`). All `measured`, as straight lines.
`not_held` names what is not on this machine (transmission, substations, pipelines), so the status is
`incomplete`.

## Feasibility (platform/integration/feasibility.py)

Inputs are the user's alone, per scenario (low, base, high), and the platform supplies none. Figures, each on the
mapped outline's acres and on the roll's: land cost, acquisition total, water development, development total,
financing, total project cost, cost per gross and per usable acre, water cost per acre-foot and per thousand
gallons, operating total, net cash a year, break-even revenue a year, years to recover, return on investment, net
present value and internal rate of return. Sensitivity: each money input of the base scenario moved 10% either
way, ranked by its swing in the net present value (or the total cost). Every figure is `estimated`; the formulas
are returned with it and printed in the report.

## Supply search near a place (platform/integration/search.py, water_near)

| Field | Meaning |
|---|---|
| `distance_mi` | great-circle miles from the place's point to the tract's centroid (measured between points) |
| `tier` | over a mapped major aquifer, over a minor aquifer only, or over no aquifer mapped at the point |
| `readiness_water` | Acre's Readiness Water component read at the centroid for the stated need: score, confidence, |
| | what to confirm, penalties (estimated) |
| `supply_evidence` | the oilfield lens's supply facts at the centroid for the nearest ten: drillers' reports, |
| | brackish studies, desalination plants, University Lands, the district's own rules (reported); the |
| | later tracts say why they are not read |
| `infrastructure` | `line_mi_at_least` (the straight line, the shortest a line could run) and `wells_at_yield` (the |
| | wells the demand's peak asks for at the stated yield), both estimated |
| `questions` | for the district, a driller and an engineer: questions sized to the demand, never answers |

The order is stated, not scored: tier, then distance. Nothing in the answer says water can be produced (D-35).

## Comparison (platform/integration/compare.py)

Seventeen rows, each with its basis: kind, county, accounts on the outline, mapped, appraisal and difference acres,
the requirement, the groundwater district and major aquifer, the Readiness Water score, the wells, the disputed
well placements, the records, the nearest state or US highway and rail line (measured from the point), and the
counts of risks and checklist items. There is no total, rank or score of the comparison's own (D-37).

## Coverage (platform/integration/coverage.py)

Each kind's parts, and the store each part is counted from:

- **parcel maps:** the statewide parcel index (`cad_local/index`); the large-tract inventory's accounts; the
  outlines the portal has cached.
- **mineral data:** Renovo (connected or not); wellbores and frac jobs, from the water coverage store's county
  counts.
- **clerk indexes:** index books read and index entries reconciled (`data/records/<county>/`).
- **document images:** the delivery's manifest (the images themselves); the archive's readings (team only).
- **title research:** research dossiers; document-to-account links (corroborated and candidate).
- **water evidence:** `data/water/county_coverage.json`, the datasets with records for the county out of all.
- **infrastructure data:** the statewide layers held (TxDOT, NBI, NID, CCNs, service territories, FCC, ERCOT);
  transmission lines, substations and pipelines are not held here.

On the page a status is said in words: available is *held*, incomplete *part held*, restricted *team only*,
unavailable *not here*, not_configured *not connected*. A zero is an absence of records here, never a finding.

## Stored tables (portal SQLite, created only with the flag on)

`integ_reviews(id, workspace_id, match_id, uid, decision ∈ {confirm, reject}, reviewer_id, note, at)`,
`integ_saved(id, workspace_id, project_id, uid, county, dossier, requirement_json, demand_json, note,
created_by, at)` and `integ_snapshots(id, workspace_id, saved_id, uid, taken_by, at, snapshot_json)`, each
indexed by workspace. Times are Unix seconds.

The public preview adds `integ_events(id, at, kind ∈ {check, find}, session, county, outcome ∈ {found, not_found,
met, none})`, with no address, agent or name, and `integ_demo_requests(id, workspace_id, at, session, email, role,
organisation, use, counties, note, qualified)`, kept for the operator's workspace. A search is complete when its
outcome is `found` or `met`; a request is qualified when its session completed a search before it.

Verification requests add `integ_requests(id, workspace_id, uid, item, why, kind, status ∈ {open, requested,
received, verified}, note, source, created_by, created, updated)`, indexed by workspace. An item is the
checklist's own wording, so a request follows the item while the records keep it on the checklist.

Saved searches add `integ_searches(id, workspace_id, project_id, kind ∈ {project, water, near}, name,
params_json, created_by, at, checked_at, uids_json, counts_json)`, indexed by workspace and time. `params_json`
holds the search's own route parameters; `uids_json` and `counts_json` hold the ids of every tract it matched, and
its counts, when it was last acknowledged (`checked_at`). A check compares a new run's ids with these; its times
are when the search ran, not event dates (D-38).

The pipeline adds `integ_stage_moves(id, workspace_id, saved_id, at, user_id, from_stage, to_stage, reason)`,
indexed by workspace, saved row and time. The stages are the portal's own (`platform/portal/db.py`): identified,
viewed, contacted, interested (owner interested), loi (LOI), diligence, rejected, closed. A saved row without a
move stands at identified since it was saved; a history is that row, its snapshots and its moves (D-39).

Notices add `integ_notices(id, workspace_id, kind ∈ {saved, search}, target_id, uid, at, digest, summary,
detail_json, provider, status, read_at)`, indexed by workspace and time and by workspace and digest. `detail_json`
is the observed change (a saved property's differing facts, before and now; or the ids that entered and left a
kept search's matches); `digest` is a hash of the row, its own time and the change, so a change is noticed once;
`status` is what the provider did with it, in words (D-40).

A snapshot (`platform/integration/monitor.py`) holds a saved property's record facts as read at one moment:
`taken` (the date), `records` (each source's date), `acreage` (mapped and appraisal), `title` (instruments,
register and reconcile dates, located, open citations, lease-release pairs; or, for an account property, linked
documents and the links' date), `wells` (listed, the date retrieved, disputed), `water` (district, major aquifer,
Readiness Water score) and `availability` (each source's status). It holds no party's name. A change is a
flattened key whose value differs between two snapshots, such as `title.located_now`.

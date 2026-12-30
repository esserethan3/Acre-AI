# The Acre API — reference

The portal's bearer-key API answers what the portal answers, for a
customer's own GIS, model or integration. FastAPI's generated docs are
switched off on purpose (`docs_url`, `openapi_url`); this page is the reference, and
the portal suite (`platform/portal/test_portal.py`) drives every route below
under a key on every push.

## Authentication and limits

- An admin creates a key under **Settings → API keys** (`POST /api/keys`);
  it is shown once and stored as a SHA-256 hash. Send it as
  `Authorization: Bearer acre_…`. A key carries a scope chosen when it is
  made: **write** acts as an analyst of its workspace — it reads and writes
  the pipeline; **read** acts as a viewer — the search, the sites, the
  projects list, the readiness route and the session reads answer, a saved
  search runs, and every write is `403` with the reason. Neither manages
  people, keys or webhooks, and neither follows a site or a county.
- **300 requests in five minutes per key** (a sliding window). Past that the
  answer is `429` with `Retry-After` in seconds and the limit in words.
- Bodies are JSON (`Content-Type: application/json`); anything else is read
  as empty. Errors are `{"detail": "…"}` with the reason in a sentence:
  `400` for a bad request, `401` for a bad key, `403` for something a key
  may not do, `404` for a parcel, project or site the workspace does not
  hold, `429` past the window.
- A time (`at`, `created`, `due_at`) is in seconds since 1970. A date in a
  text, a file or a `day` field is the day in Texas, and a task is `overdue`
  once that day has passed there. A `due_at` is sent as `YYYY-MM-DD`, or in
  seconds: midnight in universal time then means that same day. The audit
  log's `from` and `to` are days of universal time.
- Nothing the API returns is licensed roll data or about an owner: counties,
  accounts, coordinates, scores, stages, prices and the engine's reads.

Base path: `/api/v1`. Every route is also served under `/api/…` to the
signed-in session (the cookie), which is what the portal's own pages call.

## POST /api/v1/search — the funnel for a sentence

```json
{"text": "Data center site 200 to 600 acres in Central Texas, 345 kV within 3 miles, under 5% floodplain, no floodway, an interstate within 15 miles, 150 MW, strong groundwater",
 "overrides": {"load_mw": 300, "acres_max": 900},
 "area": {"bbox": [-97.9, 30.4, -97.2, 30.9]}}
```

`area` is optional and is the map's own screen: `{"bbox": [west, south,
east, north]}` — what the Map page's *Search this view* sends — or
`{"circle": [lon, lat, miles]}`. Degrees; a box wider or taller than 6° and
a circle over 250 miles are refused, and the area narrows whatever the
sentence already said (a county list still applies) rather than widening
it. It comes back on `profile.area` with the label the chips show, and
`POST /api/searches` takes the same object so a saved search re-runs inside
it.

`overrides` is optional (the Scenario Engine's knobs: `load_mw`,
`water_afy`, `acres_min`, `acres_max`, `transmission_max_mi`,
`transmission_min_kv`, `substation_max_mi`, `interstate_max_mi`,
`exit_max_mi`, `rail_max_mi`, `fiber_max_mi`, `pipeline_max_mi`,
`hospital_max_mi`, `flood_max_pct`, `floodway_max_pct`, `slope_max_pct`,
`min_readiness`, and how far a tract keeps from a thing: `transmission_min_mi`,
`substation_min_mi`, `interstate_min_mi`, `exit_min_mi`, `highway_min_mi`,
`rail_min_mi`, `airport_min_mi`, `fiber_min_mi`, `pipeline_min_mi`,
`hospital_min_mi`; each range-checked, and a null drops the term).

Answer:

| field | meaning |
|---|---|
| `analysed`, `matched`, `qualified` | parcels analysed statewide, meeting the hard requirements, qualified (readiness ≥ 55 and no NO-GO) |
| `tier1` | the ranked shortlist (up to 25): `rank`, `county`, `apn`, `lon`, `lat`, `acres`, `readiness`, `verdict`, `components` (`power`, `water`, `development`, `transportation`, `commercial`, `land` — each `{score, coverage}`), `coverage`, `highlights`, `reasons`, `penalties`, `bldg_count`, `bldg_footprint_m2`, `top_pct`; and, where the workspace already holds the parcel in a pipeline, `stage` (its furthest stage) and `project` |
| `in_pipeline` | how many of the rows the workspace already holds in a pipeline |
| `qualified_rows` | the qualified parcels beyond Tier 1, same shape, up to the search limit |
| `profile` | the sentence as read — `use`, `counties`, `acres_min/max`, `flood_max_pct`, `exclude_floodway`, `transmission_max_mi` ("within 3 miles of"), `pipeline_min_mi` ("no pipeline within 2 miles"), `not_counties` ("not in Travis County"), `away_from` (each `[lon, lat, miles]`: "at least 10 miles from Waco"), `near_any` (each `[lon, lat, miles]`, any of which will do: "Waco or Temple"; with `near_or_counties` the counties named beside them will do as well), `sides` (each `[east, north, lon, lat]`, 1, 0 or −1 for which way: "west of Fort Worth") … and `understood`, `ignored` (what the parser said back: what it read, and what it did not, in the sentence's own words); in a presentation `not_shown`, how many of each it leaves out |
| `target` | `{use, label, load_mw, water_afy, acres: [lo, hi]}` |
| `read`, `note`, `where`, `truncated`, `seconds` | the chips, the caveats, the screen as SQL, whether the read was capped, the time |

The same body under `POST /api/search/counties` answers **where to look**: `counties`
(each with `matched`, `acres_median`, `acres_max`, `transmission_median_mi`, the
`parcels` that county has indexed and `per_1k`, the matched per thousand of them, and `rules` — `own` where the county's lot minimums were read from its own order, `floor` where they are the 30 TAC 285.4 statewide minimum, `none` where no rule set exists, with `rules_own` counting the listed counties read from their own order),
`counties_all`, `matched` and `rest` — one group-by over the same screen the
funnel counts, with no readiness scored, so it says where the inventory is and
not which parcel to buy. The Map page paints it: *Paint the ask by county* shades
every county on the count or on the rate, in fixed classes so one ask can be
compared with another, with a county holding none in a neutral class of its own,
a legend, and the same figures as a table under the map.

`POST /api/search/explain {text, county, apn, overrides?, area?}` answers **why not this parcel**: every hard requirement of the ask asked about one account, each with `met` and the parcel's own figure, plus `met`, `requirements`, `failed` and `meets_all`. A parcel the index does not hold comes back `found: false` with a sentence, not an error. A viewer reads it; an external consultant does not.

`POST /api/v1/search` with the same body under `/api/search/scenarios` and
`variants: [{label?, overrides}]` (up to six) runs the base and the
variants and answers with each variant's counts, its entrants and leavers
against the base, and the scores that moved; an `area` holds all of them to it.

## GET /api/v1/site/{county}/{apn} — one parcel, every read

Query: `use` (`data_center`, `industrial`, `residential`, `land`; the
workspace's default otherwise), `load_mw`, `water_afy`. The county is the
name as the roll writes it (`Bastrop`, `Bell`); the account as the district
writes it (`R71307`, `2G0047-0000-00900-0-00`).

Answer, top level:

| field | meaning |
|---|---|
| `county`, `apn`, `lon`, `lat`, `acres`, `target`, `generated` | the parcel and the target it was scored against |
| `readiness`, `verdict`, `components`, `coverage`, `weights`, `reasons`, `penalties`, `success_probability` | the engine's answer (`success_probability` says "not yet calibrated" under 200 recorded outcomes) |
| `facts`, `estimates`, `confirm` | every input by tier: a verified fact with its source, an Acre estimate against the target, a confirmation still needed and who answers it |
| `analysis`, `overview`, `sections`, `lines`, `card`, `fits`, `next_actions`, `engine_note` | the page's prose, the overview grid, the six sections, the intake rows, the industrial card, the buyer fits |
| `price`, `values`, `value_facts`, `budget`, `residual`, `feasibility`, `incentives`, `incentive_facts`, `power_economics`, `power_facts` | the price card and ledger, the development budget, the residual land value, the underwriting, the incentives, the power economics |
| `geometry`, `geometry_facts`, `pads`, `pads_facts`, `encumbrances`, `encumbrance_facts`, `changes`, `change_facts` | the parcel measured on its own outline (net developable acres), the buildable pads, the encumbrance layer, the year-to-year change — each with the layers that did not answer named |
| `timeline`, `gates`, `verifications`, `research`, `research_facts`, `dataroom`, `diligence`, `knowledge`, `knowledge_facts`, `acquisition`, `acquisition_facts` | the entitlement timeline, the county's cited gates (`load_bearing` leaves out a lot rule written for another part of the county, and gives the `place` of one written for this part), the verification requests on file, the research plan, the data room's findings by label, what the network knows, the offer rounds (prices, dates, counts — never a contact) |
| `pipeline`, `development_score` | where the parcel sits in the workspace's pipelines; the industrial development score with its band |
| `strategy_scores` | the develop-and-sell-lots score under `develop_and_sell_lots`, with its band, its components' evidence, what was assumed and what is missing. Its `lots` is the lot count: `products` (each size: how many lots, or why none), `floor_place` (the part of the county the binding rule is written for, or null), `rows_here` (the county's lot rules that hold at the tract, by their place in the record; null where no map was read), `rules_lapsed` (the day the county's own rules were last read, where that is too long ago to count lots by them; a reading whose document was found unchanged later says both days, "2026-08-29, unchanged 2026-12-30", here and in every `as_of` of a lot rule; null otherwise), `well_minimums` (the groundwater districts' minimum tracts for a new lot's own well, each with its sentence in `said`), `small_plat` (what a plat of so few lots that the rule spares it may hold) and `most_lots` (the most lots of a size that the rule lets one plat have, null where the area alone decides) |

The per-read JSON routes under `/api/site/{county}/{apn}/…` —
`geometry.json`, `pads.json`, `concept.json`, `underwrite.json`,
`scenarios.json`, `timeline.json`, `encumbrances.json`, `changes.json`,
`values.json`, `incentives.json`, `power.json`, `knowledge.json`,
`outline.json`, `aerial.json` — answer under the session and carry the same
objects one at a time, with their own query parameters (the program and its
size for a concept, the years for a change comparison, the loads and waters
for a scenario grid). `outline.json` also carries `lines`: the page's two rows
measured from the tract's own line (`property_line`, `property_line_wells`),
read from the outline it gives, for a page drawn before the outline was held;
`{}` where neither the outline's number nor its acres tie it to the account. Its
`geometry` and the `outline` of `pads.json` are a Polygon, or a MultiPolygon for
a tract drawn in several pieces, and its `source` says whether TxGIO's service
gave it or the county file, which holds the outline of a tract of 40 acres and
more. In a presentation `incentives.json`, `power.json` and
`GET /api/incentives/compare`, which are worked out from an assumed load,
answer `{"why": "not part of this presentation"}`.

An outside consultant's answers carry `kept_back`: an object with a sentence for
each thing that is on file and not told to them. `deal` (the negotiation) stands
on every tract, on a project's page and in the digest; `file` on a tract that is
on none of their live projects (its page, `values.json`, `encumbrances.json` and
the runsheet's notes), where the letters, the research, the papers, the prices,
the notes and the pipeline are left out and the routes that serve them answer
403. A list, a site's history and the other files of a tract leave out and do
not say so. A number that is not theirs is 403 to them, and so is one that no
row has. A memo of a project or of its site is written with a copy for the
project's consultants, without the negotiation; `GET /api/reports` and a
project's page give a consultant the copies, by a `token` of their own, and the
workspace's people each memo with its copy's as `guest_token` (null where there
is none). The memos without one, those written until 2026-12-28 among them, a
consultant finds counted as `kept_back.memos`. A saved search that they run screens for the workspace's own
target and answers with the usual one of its use.

## GET /api/v1/locate — a street address or coordinates to a parcel

`?q=1100 Congress Ave, Austin, TX 78701` or `?q=30.2764, -97.7398` (either
order). An address is one request to the US Census Bureau's geocoder — the
typed line and nothing else; coordinates are read here. The answer is
`point` (`kind` `address` or `coordinates`, `lon`, `lat`, the matched
`address`, the `source`) and `parcels`, up to eight, each with `county`,
`apn`, `acres`, `lon`, `lat` and `distance_m`, the distance to its centroid.
First comes the tract that the point lies on, marked `on_it`: the index holds
the outline of every tract of 40 acres and more. Where several lie over each
other the smallest is first. After it, or alone where the point is on none, come
the nearest parcel centroids of the index within `radius_m` (1,200 m, widened
once to 5,000 m when nothing is found), nearest first: of smaller parcels the
closest centroid is not always the one under the point, and the site page's
outline settles it. `note` says which of the two the first row is. `400` for an
empty or overlong line, `404` for no match or an address outside Texas, `502`
when the geocoder does not answer.

## POST /api/v1/readiness — the engine on a record you hold

```json
{"record": {"parcel.county": "Bell", "parcel.gross_acres": 380, "grid.hv_line_kv": 345, "grid.hv_line_dist_mi": 0.8, "...": "any of the 248 engine fields"},
 "use": "data_center", "load_mw": 150, "water_afy": 1500, "acres_min": 200, "acres_max": 600}
```

The record's keys are the engine's field names (`platform/docs/site-fields.md`);
a field left out is read as unmeasured, which widens the answer rather than
scoring as a guess. The answer is the engine's own object: `target`,
`readiness`, `verdict`, `reasons`, `coverage`, `components`, `detail` (each
component's inputs), `facts`, `estimates`, `confirm`, `penalties`,
`success_probability`, `weights`, `note`.

## Projects and the pipeline

| route | body | answer |
|---|---|---|
| `GET /api/v1/locate?q=` | — | above: a place to a parcel |
| `GET /api/v1/projects` | — | `projects`: `id`, `name`, `description`, `criteria_text`, `use`, `profile`, `target`, `counts` (sites by stage), `sites` (total), `members`, `created`, `updated`, `archived` |
| `POST /api/v1/projects/{id}/import` | `{"text": "County,Account,Note\nBell,R12345,broker A\n…"}` or `{"content_b64": "…"}` (CSV; a header naming a county and an account column, else county, account, note; up to 500 lines and 2 MB) | `rows`, `added`, `already`, `not_found`, `missing`, `ids` (the new site ids), `results` — one per line: `line`, `county`, `apn`, `status` (`added` / `already` / `not_found` / `missing`), `site_id`, `readiness`, `verdict`, `acres` or `why`; and `asked`, the number of the line, with `why` where its land is listed under another account's number, `apn` |
| `POST /api/v1/projects/{id}/report` | `{}` | the pipeline memo (with how the pipeline has moved: live, stale, closed and rejected, the median days at each stage, the rejection reasons): `url` (`/r/{token}`, a page anyone can open; `.pdf` and `.md` beside it), `token`, `title`, `sites`, `live`, `likely_go`, `seconds`; in a presentation (`ACRE_PRESENTATION`) a 409 with the reason |
| `POST /api/v1/projects/{id}/rescore` | `{}` | the monitor's pass for this project now: `sites` read, `alerts` raised, `moved` (`id`, `county`, `apn`, `from`, `to`, `verdict`, `was`), `gone` (sites told now that no tract has their number any more), `papers_read_again` (the data room's papers that an older reader had read, read again first), `seconds` |
| `POST /api/v1/projects/{id}/move` | `{"ids": [7, 9], "stage": "contacted", "reason": "letters out 9/8"}` — `stage` is one of `identified`, `viewed`, `contacted`, `interested`, `loi`, `diligence`, `rejected`, `closed`; a reason is required for `rejected` and `closed`; up to 200 ids, all in this project | `moved`, `skipped` (already at the stage), `ids`, `stage` |
| `POST /api/v1/reports/compare` | `{"sites": [{"county": "Bastrop", "apn": "R71307"}, {"county": "Williamson", "apn": "R641664"}]}` (two to eight; an account the index does not hold is dropped) | the comparison memo: `url`, `token`, `title`, `sites`, `likely_go`, `stages`, `seconds`; in a presentation a 409 with the reason |

A stage move writes a `stage` event on each site with the reason, and one
activity line; a rejection's reason is what the outcome model learns from.

## Reading the rest under the session

`GET /api/data` lists every read the portal offers beyond these routes —
the per-site JSON reads above, the requests, market, acquisition and
research reads, `GET /api/incentives/compare?sites=County:APN,…`, the
knowledge network and its export, `GET /api/tasks?scope=&mine=` (and
`POST /api/tasks/bulk {ids, done | assigned_to | due_at}` for up to 200 tasks at
once, answering `changed` and `skipped`),
`GET /api/digest?days=&project=` and `GET /api/digest.md` (the window's digest for
the workspace or, with `project=`, one project — with `sitting`, the sites at a live
stage for thirty days or more, the longest first), and
`GET /api/alerts?kind=&unread=&q=&limit=&offset=` (the alerts the caller can
see, newest first — `kind` one of `new_tier1`, `left_tier1`, `site_changed`,
`number_gone` (no tract of the index has a saved site's account number any more; the
alert names the one that lists its land, where there is one), `search_read` (the sentence
of a saved search or of a project's criteria that an earlier version took otherwise: what it
no longer asks for and what it does),
`list_entered`, `list_left`, `deadline`, `diligence`, `rules`, `assigned`, `mention`,
`watched` — the last three are addressed to one person and answer to that person
alone; `unread=1` for the caller's own unread; `q` a word
on the text, the site's county or account or the search's name; `limit` up
to 500 and `offset` for the next page — answering `alerts` with the site and
the project each names, `total` under the filter, `unread` for the caller and
`kinds` as counts), and `POST /api/search/edge` (the ask's own edge: the parcels that meet every hard requirement but one, grouped by the one they miss, each group with how many parcels sit there, how many fall short by no more than `within` — a fraction of the figure the ask named, a quarter of it by default — the median miss in that requirement's own unit, and the nearest few by county and account; a requirement with no distance in it counts its parcels and reports no gap), and `POST` or `DELETE /api/counties/{county}/watch` follows a county or stops (a viewer may; an external consultant may not), and `GET /api/counties/watching` lists the caller's, each with what is known of its rules and how many live sites the workspace holds there — following is how a prospector hears a county's own order being read at last before they hold anything in it, and the `rules` alert then reaches them with `data.followed` set. `GET /api/coverage` (the counties the index holds, each with its parcels and the day it was indexed; with `county=`, that county's reads — the label, the source, the parcels the pass stamped, the share of the county, and what a blank means for that read, since a pass that writes a `checked` marker can say it ran while a value-only read cannot tell "did not run" from "ran and found nothing in range"; and `rules` — whether that county's lot minimums are read from its own order or sit at the 30 TAC 285.4 state floor, the minimums themselves, each with the `place` it holds in where that is not the whole county, what it was read from and when, `well_minimums`, the groundwater districts' own minimum tracts for a new lot's well, and how many of the county's cited rule nodes are verified), and
`GET /api/sessions` (the caller's own live sessions —
the device, the address, when opened and last used, this one marked — with
`DELETE /api/sessions/{id}` and `POST /api/sessions/end_others`; a key has
none), `GET /api/calendar` (whether the caller holds a calendar-feed link and
when it was issued — `POST` issues one, or a new one in place of the old, and
answers `url` and `mine_url` once; `DELETE` ends it; a consultant and a key
have none), and `GET /api/activity?from=&to=&user=&q=&limit=&offset=` (the
workspace's audit log, newest first, with `total` and the people to filter
by; `format=csv` for an admin; a key is refused) — each answering to the
signed-in session. The feed itself is `GET /cal/{link}.ics` — read by Outlook, Google Calendar or
Apple Calendar under the link alone, no session: an iCalendar document with an
all-day entry per open task with a date that the link's person can see (the
task's title, county and account, kind, project, stage and holder, and the
site page's address — never a contact or an owner), `?mine=1` for the ones
assigned to them; the store keeps the link's hash, and a replaced, removed or
unknown link is `404`. `POST /api/reports/search {text, overrides?, area?}` writes the **shortlist memo** — the ask's Tier 1 (up to 25) on one page with the funnel that produced it, the ask as the parser read it, each site's score, verdict and reasons and the stage where the workspace already holds one — under the same share token, PDF and markdown; the figures are the screen's own, not each parcel opened, and the footer says so. An ask with nothing in Tier 1 is a 400. `POST /api/reports/county {county, text?, overrides?, area?}` writes the **county brief** — one county read as a county: the land by size band, the median and largest tract, what the roll says about value, exemptions and how long it has been held, the grid and the queue, the county's own encoded rules, and which of Acre's reads have run there — with, when a `text` is given, what that ask finds in this county (inside the `area` and under the `overrides` that came with it, which the memo names beside the ask). Same share token, PDF and markdown. A name outside `[A-Za-z .'-]{2,40}` is a 400 and a county not in the index is a 404. `POST /api/projects/{id}/packet {sites?, note?}` writes the **packet** — a cover with the target, the funnel and an optional line, a contents, then each site's own acquisition memo in full, one after another in a single document with one share token, one PDF and one markdown twin. Without `sites` it takes the project's live pipeline; twelve sites at most. A parcel no longer in the index is left out and named in `left_out`, and each site's record says the packet was sent. `POST /api/reports/counties {counties: [2..4], text?, overrides?, area?}` writes the **counties compared** memo — the same rows the brief carries, one column per county: the land by size, what the ask finds in each, the grid and the queue, the roll, the rules each county has encoded and what Acre knows there. Nothing is scored or ranked, and a row no county has a figure for is left out rather than printed blank. Fewer than two counties, more than four, the same county twice, a name that is not one and a viewer are each refused; a county not in the index is a 404. `POST /api/searches/{id}/run` runs a saved search again
and answers with the funnel plus `since` — the parcels that entered and left
Tier 1 since the search's last run, or `read_anew` where an earlier version took the
sentence otherwise and the two runs are not compared — with `new: true` on each Tier 1 row
that was not there before. `POST /api/projects/{id}/copy {name?, sites?, stage?}` makes a project again
under a new name (`name`, else the original's with "(copy)") — the criteria,
profile, target, use, description and the consultants on it — and, unless
`sites` is `false`, its pipeline: each site with its score, verdict, tier,
snapshot and holder, every one at `identified` (`stage: "reset"`, the default)
or where it stands with its reason (`stage: "keep"`); the tasks, offers,
contacts, documents, questions, memos and saved searches stay with the
original; answers `id`, `name`, `sites`, `members`, `stage`. `GET /api/pipeline` reads the live pipelines as one funnel — `by_stage`, `live`, `stale`, `closed`, `rejected`, `win_rate` (closed over decided, null until one is decided), `days_by_stage` (the median days a site spent at each stage before it moved, with the count of stays), `reasons` (the top rejection reasons), `moves_30d`, `added_30d` — the caller's own projects for a consultant. `GET /api/sites?stage=&mine=&stale=&watching=` lists the live pipelines' sites, each with `days_in_stage` and `stale` (a live stage for thirty days or more; a rejected or closed site never is), `stale=1` keeping those alone, and with `watchers` (how many people follow it) and `watching` (whether the caller does), `watching=1` keeping the caller's own. `PATCH /api/sites/{id} {stage, reason}` moves a site along the pipeline (`rejected` and `closed` need the reason). With the stage that it has it is not moved: a `reason` takes the place of the one on file and is written in its history as a note, the days at the stage go on, and without one nothing is changed. `POST /api/sites/{id}/watch` follows a site and `DELETE` stops — a person of the workspace on a site they can see, never a key — answering `watching`, `watchers` and `was`; from then on the site's stage moves, notes, offers and verified answers reach the follower as `watched` alerts of their own (never the person who did it, nor one already told by a mention). `POST /api/sites/assign {ids, assigned_to}` hands
up to 200 sites of the workspace to one person (or to nobody with `null`) at
once — a site already with them is left as it is — and answers with
`assigned`, `skipped` and the `assignee`; each hand-over writes the site's
history and the person's own alert, as the single site's `assigned_to` does.

`POST /api/reports/property {county, apn, site_id?, short?, access?, expires_days?}` writes the **property report**: the
tract in plain words, of the public record alone, under the same share token, PDF and markdown as a memo. `site_id` is a
saved site of the workspace, whose project's consultants then read the same text; `short` leaves out the full record at
the end. It answers `id`, `token`, `url`, `title`, `seconds` and `pdf`; a viewer is refused (403), a tract with no
position on file is a 400, an account that the index does not hold a 404, and in the oilfield presentation it is a 409
with the reason. One report is written at a time, in one to ten seconds, the first after a start in up to a minute.

## Being told, instead of asking

Webhooks post every alert — a parcel entering or leaving a saved search's
Tier 1, a live site whose score moved, a deadline, a document finding, and
the day's digest — to a customer's own HTTPS endpoint as JSON signed with
the endpoint's secret. Endpoints are registered by an admin under Settings;
the events, the request, the signature and its verification are in
`platform/docs/webhooks.md`.

## Exports

`POST /api/export` (`{"format": "csv" | "geojson" | "kml" | "xlsx", "project_id": 3}`
or `{"text": "…", "all": true}`, with the `overrides` and the `area` that a
search takes, or `{"rows": [...]}`) answers with the file as an attachment; a
cell that would start a spreadsheet formula is quoted.

`GET /api/workspace/export` (`?format=zip`, the default, or `json`) is the
whole workspace for an admin signed in to the portal — a bearer key is
refused: one CSV per table the workspace owns (the team, keys by name,
projects and members, sites with their snapshots, site events, saved
searches, alerts, reports with their share tokens, activity, verification
requests and their attachments by name, models, data-room documents with
their findings by label, market facts, offers and counters, communications,
tasks, research plans, webhook endpoints) with a README and
`workspace.json`, or the same tables in one JSON document. Contacts,
letters, hashes, secrets, files and excerpts stay in the portal; the README
lists what was left out. In a presentation it answers 409 with the reason.

## An example, end to end

```bash
KEY=acre_…                                   # from Settings → API keys
H='Authorization: Bearer '$KEY
# 1. screen the state
curl -s -H "$H" -H 'content-type: application/json' -d '{"text": "Industrial site 50 to 300 acres within 10 miles of an interstate exit in the DFW region"}' https://app.acreai.com/api/v1/search | jq '.analysed, .qualified, (.tier1[0] | {county, apn, readiness, verdict})'
# 2. read the leader
curl -s -H "$H" 'https://app.acreai.com/api/v1/site/Denton/R123456?use=industrial' | jq '{readiness, verdict, reasons, confirm}'
# 3. put a broker's list into a pipeline, write the memo, and hear about changes
curl -s -H "$H" -H 'content-type: application/json' -d '{"text": "County,Account\nDenton,R123456\nDenton,R123457\n"}' https://app.acreai.com/api/v1/projects/3/import | jq '{added, not_found}'
curl -s -H "$H" -H 'content-type: application/json' -d '{}' https://app.acreai.com/api/v1/projects/3/report | jq .url
```

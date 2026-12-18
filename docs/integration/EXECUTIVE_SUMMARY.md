# Executive summary — Acre AI and Renovo integration

Branch `feature/renovo-acre-integration`, cut from `main` at 5327d2ec on 2026-12-18 and pushed to GitHub at
each milestone after the repository's whole gate passed. No pull request was opened and nothing was merged into
`main`. Nothing was deployed, published to a website, charged or sent to anyone. Written 2026-12-18 (UTC).

The other documents in this folder hold the detail: [FEATURE_MATRIX.md](FEATURE_MATRIX.md) (live statuses),
[TEST_RESULTS.md](TEST_RESULTS.md) (every run), [BLOCKERS.md](BLOCKERS.md), [DATA_RIGHTS.md](DATA_RIGHTS.md),
[DEPLOYMENT.md](DEPLOYMENT.md), [DECISIONS.md](DECISIONS.md) (D-01 to D-40) and [RESUME.md](RESUME.md).

## In one paragraph

Acre's portal now has an integration layer, off unless `ACRE_INTEGRATION` is on, that opens a researched tract,
or any Martin County tract in the large-tract inventory, as one property workspace: surface, water, minerals,
ownership, title, infrastructure, financial scenarios, risks and monitoring together, every figure with its
basis and date, and no party named. The pilot tract (Section 70, Block B, Bauer & Cockrell Survey, Abstract 346)
works end to end in a browser, and so do the 25-tract pilot, a project search in a sentence, the water evidence
and supply searches, a coverage explorer for all 254 counties and a public preview behind its own switch. Renovo
is reached only over HTTP in both directions, and neither product imports the other's code. Renovo cannot run on
this machine (no PostGIS, no database, two schema files and its loaders never imported), so everything that needs
Renovo's own data is built, tested against a stand-in server, and marked `not_configured` or Blocked rather than
shown.

## 1. What existed before integration

**Acre AI** (`main` at 5327d2ec), audited in [01-system-audit.md](01-system-audit.md):

- One FastAPI portal over SQLite, 190 routes: sign-in with sessions, TOTP and bearer keys; workspaces with roles
  (admin, analyst, viewer, external) and plans that were shown but never enforced; the site page; assembly; the
  land records desk; projects, saved searches, alerts and watches; reports and share links; ten `/api/v1` routes.
- Scoring: `readiness.py` (six weighted components, the Readiness Water component among them) and
  `landscore.py`; the oilfield water lens apart from the score (`oilfieldlens.py`, `present.py`).
- Data on this machine: the large-tract inventory (`data/inventory/statewide_large_tracts.csv.gz`), the
  overlays, the Commission's wells per county, dated statewide facility layers, and the Martin County clerk
  archive (18 series, 1,496,730 pages; 309,269 index rows; 389 instrument files; a reconciliation of 347,085
  index entries; 164,858 citations; 212,532 document-to-account links over 446 accounts) with one research
  dossier, Section 70 Block B. Not on this machine: the licensed statewide parcel index, outlines and map tiles.
- Tests: plain Python suites with `check()`, the local gate `platform/checks.sh`, and GitHub Actions (a smoke job
  per pull request into `main`, the full job on `main` and nightly).

**Renovo** (imported under `renovo/` on 2026-12-12; 90 files left out on purpose, listed in
`renovo/ACRE_IMPORT.md`):

- FastAPI with a psycopg pool over PostGIS: 82 routes for tracts, wells, parcels, owners, tiles, the clerk API,
  a subscriber app API (held by production, opportunity, water, permits, pay zones) and a title API (chains and
  chain packages). Four single-file front ends; the Mineral Desk has a fifteen-tab tract page.
- No authentication, default database credentials, a SQL runner, CORS `*`, free document routes beside a paid one,
  and personal data (owners, mailing addresses, clerk parties) served without a sign-in. No automated tests.
- On this machine it cannot start: no PostGIS server, no psycopg, no database dump (25–31 GB); schema 046 and 058,
  `scripts/` and `ocr_pre1993/` were never imported.

**Between them:** different keys for a property (Acre: county and appraisal account; Renovo: a serial
survey-tract id, joined to parcels spatially), no crosswalk and no communication. Both had a water desk, an RRC
wells reader, a CAD loader and a clerk pipeline, on different stacks (files and SQLite against PostGIS).

## 2. What was implemented

Eighteen milestone commits, each pushed after the repository's whole gate passed on it or on a later commit
pushed with it (706f2402 went out with 665d6a8f):

| Commit | Milestone |
|---|---|
| feeb9376 | The integration layer behind a flag, and the Martin pilot's twelve-tab property workspace |
| 649b73c1 | Any Martin inventory account opens as a property; the oilfield lens; the 25-tract pilot by rule |
| 6c93c26b | Project search in a sentence (Acre's parser) and the water evidence search |
| 73df795a | Acre's surface and water reading in Renovo's Mineral Desk, behind a switch |
| 706f2402 | Monitoring of saved properties: a snapshot, and only observed changes; nothing sent |
| 665d6a8f | Security fix: the records desk's three write routes need a writer |
| 6d7cfe36 | The coverage explorer (254 counties, seven kinds) and the routes' timings |
| 1ab675c3 | The public preview, its analytics, and a component a website can embed (off unless authorized) |
| e6eb6d16 | Feasibility from the user's own low, base and high assumptions, formulas shown |
| 27de074a | Infrastructure near the tract from the statewide layers the portal holds |
| d1b86e8a | Verification requests: a checklist item tracked from open to verified, with its source |
| 46ee5cc8 | Renovo's tracts in the Minerals tab, and links between the products both ways |
| e2726a97 | A water supply search around a property, a well or a point, sized to a demand |
| 60480c39 | The report as PDF, an Excel workbook and KML |
| cb902619 | Properties side by side, from their own workspaces, with no combined score |
| 3bdf826d | Saved searches, checked again for the tracts entering or leaving their matches |
| 7f794382 | A pipeline of the portal's own stages for saved properties, and each one's history |
| cdc7de66 | Notification providers: notices from observed changes in an outbox, a webhook only when live |

What they add, by part (`platform/integration/` unless said otherwise):

- **Foundation:** `flags.py` (four switches), `identity.py` (canonical ids such as `tx:48317:a346:bB:s70` and
  `tx:<fips>:cad:<account>`, normalisation, legal-description parsing, a crosswalk of matches with method,
  confidence, evidence, conflicts and review), `provenance.py` (measured, reported, estimated, inferred,
  unverified; available, stale, incomplete, unavailable, restricted, not_configured), `acreage.py` (outlines
  grouped so nothing is counted twice; a requirement is met, not met or unresolved), `water_demand.py` (a demand
  in every unit, a stated peak, wells at a stated yield), `entitlements.py` (features by plan), `store.py` (nine
  additive tables and their rollback).
- **Adapters** (`sources/`): the county records and dossier (`acre_records.py`), the overlays, Readiness Water
  and the oilfield lens (`acre_land.py`), document links (`acre_links.py`), the outline cache
  (`acre_outline.py`), the infrastructure layers (`acre_infra.py`), and the Renovo client (`renovo.py`), which
  also gives links into Renovo's Mineral Desk.
- **Workspaces:** `workspace.py` (the researched tract) and `accounts.py` (any inventory account), twelve tabs:
  overview, surface, water, minerals, ownership, title, infrastructure, assembly, financial, risks, activity,
  reports; a due diligence checklist with reasons.
- **Features:** `search.py` (the project, water evidence and supply searches), `pilot.py` with
  `data/integration/martin_pilot.json` (the 25 tracts and each one's reasons), `monitor.py`, `coverage.py`,
  `compare.py` (properties side by side), `notify.py` (the notice providers),
  `feasibility.py`, `preview.py`, `report.py` (Markdown, HTML and PDF, an Excel workbook, instruments CSV without
  parties, places GeoJSON and KML).
- **API:** `api.py`, mounted at `/api/v1/integration` (search, property, lens, reviews, saved, snapshots and
  changes, the pipeline and history, requests, feasibility, report, pilot, coverage, comparison, project and
  water searches, saved searches, notices, health, the preview); every answer carries a correlation id
  ([API_CONTRACTS.md](API_CONTRACTS.md)).
- **Pages:** `/property` (`platform/portal/static/property.*`) and `/preview` (`preview.*`, also the component a
  website embeds, [EMBED.md](EMBED.md)).
- **Renovo side:** `renovo/api/acre_api.py` (`/api/acre/status`, `/api/acre/tract`) and a Surface & Water tab in
  the Mineral Desk, both shown only when switched on.
- **Tests:** `test_integration.py` (121 checks), `browser_check.js` (36), `preview_check.js` (11), `timing.py`.
- **Documents:** this folder, 20 files.

## 3. What was reused

From Acre, unchanged and called in place:

- The portal's access control (`current()` with session cookies and bearer keys, `require()` for roles,
  `project_for()`), its SQLite connection and activity log, its static pages and its demo workspace.
- `criteria.py`, Acre's plain-English project parser, for the project search; `readiness.water_readiness` for
  the Readiness Water component; `oilfieldlens.lens` for the oilfield water lens; `landoverlay.Overlays` for the
  overlays and the facility layers; `designations_bulk.groundwater` for the groundwater designations at a point.
- The Martin archive's index readings, reconciliation, citations, links and instrument files; the Section 70
  dossier and its exported register and gaps; the records desk, which the Title tab links into.
- The large-tract inventory, the Commission's wells per county, the county coverage store and the outline cache.
- The repository's test style, its gate (`platform/checks.sh`) and its type ratchet.

From Renovo: its identifiers (its survey-tract id, the survey unit by abstract, block and section, API numbers
and Commission lease numbers) as kinds in the crosswalk, its route shapes as the contract of the HTTP client, and
its FastAPI app and Mineral Desk page as the host of the Surface & Water tab. No Renovo code is imported by Acre.

## 4. What changed in the existing products

Five existing files, 56 lines added and 5 removed in all; nothing else in either product:

- `platform/portal/app.py` — mounts the integration and `/property` only when `ACRE_INTEGRATION` is on (handing it
  the headless browser it prints reports with), and `/preview` only with its own switch; the records desk's three
  write routes now need an admin or analyst (D-25).
- `platform/checks.sh` — runs the integration suite in the gate.
- `platform/qa/type_ratchet.py` — holds `platform/integration` to the Pyright ratchet.
- `renovo/api/main.py` — mounts `/api/acre` only when `RENOVO_ACRE_INTEGRATION` is on with Acre's address and key.
- `renovo/web/mineral/index.html` — a Surface & Water tab, shown only when `/api/acre` answers.

Scoring is unchanged (`readiness.py` and `landscore.py` are untouched). No existing table is altered. With
`ACRE_INTEGRATION` off the portal has no integration route, table or page; the suite starts it both ways.

## 5. How the two systems communicate

Over HTTP only, each direction behind its own switch:

```mermaid
flowchart LR
  P["Acre portal<br/>/api/v1/integration"] -- "RENOVO_API_URL<br/>retry, breaker, no names" --> R["Renovo API"]
  M["Renovo Mineral Desk<br/>Surface & Water tab"] --> A["Renovo /api/acre"]
  A -- "ACRE_API_URL + ACRE_API_KEY<br/>(server side)" --> P
```

- **Acre reads Renovo** through `sources/renovo.py` when `ACRE_INTEGRATION_RENOVO=on` and `RENOVO_API_URL` is
  set: five-second timeouts, one retry, a circuit breaker (three failures, then a minute's wait), and every
  answer passed through `strip_names`, which keeps counts and drops names. Every workspace says `renovo:
  not_configured`, `unavailable` or `available`, and builds the same way whatever Renovo answers.
- **Renovo reads Acre** through `renovo/api/acre_api.py` when `RENOVO_ACRE_INTEGRATION=on`, `ACRE_API_URL` and
  `ACRE_API_KEY` are set. The key is a read key issued by Acre's portal for a workspace whose plan holds `land`
  and `water.advanced`; it stays on Renovo's server, and the browser only asks Renovo (D-22).
- **Links between them:** with Renovo connected, Acre's Minerals tab lists Renovo's tracts for the survey
  unit, and one whose every label agrees gets "Open in Renovo" into the Mineral Desk (`RENOVO_WEB_URL`, the
  address browsers reach Renovo at); Renovo's Surface & Water tab has "Open in Acre". A link merges nothing (D-34).
- **The shared contract** is the canonical property id, the crosswalk (a match is never merged on overlap alone;
  a person confirms or rejects it per workspace), the basis and availability on every figure, and the API in
  [API_CONTRACTS.md](API_CONTRACTS.md).

## 6. Workflows that work end to end

Verified in headless Chromium against the running portal (`browser_check.js`, 36 checks; `preview_check.js`, 11):

1. Search by survey unit (A-346, Block B, Section 70) or by appraisal account, and open the property.
2. The twelve tabs render; the 630-acre requirement is **unresolved** (mapped 638.1 ac meets it, the roll's
   625.0 ac does not), never a confirmed match.
3. Water: the Readiness Water component and the oilfield lens in three parts, kept apart.
4. Minerals: wells placed by the Commission's map and by their permits; the five that disagree shown as disputed.
5. Title: the 125 instruments as of 2026-10-16 and of 2026-10-21; the 1948 lease and its 1958 release; a
   document opened from it in the records desk (team access; checked by hand in the browser).
6. A crosswalk match confirmed by a person, stored with the reviewer and time.
7. A checklist item tracked from the Risks & Verification tab (open → requested).
8. Infrastructure measured from the tract's point; financial scenarios worked on both acreage measures.
9. Save to a project; the Activity tab watches it and reports only observed changes, moves it along the
   pipeline with a reason and keeps its history; the saved properties listed by stage.
10. Exports: Markdown, HTML, PDF, an Excel workbook, instruments CSV, and the places as GeoJSON and KML.
11. A project described in a sentence; the water evidence search over an aquifer, kept, checked again from Saved
    searches and removed.
12. The 25-tract pilot list, two of its tracts compared side by side; an account property without a dossier
    (Section 69's account).
13. The coverage explorer for all 254 counties.
14. The public preview: check a tract, find land for a project, the Martin demonstration, coverage, a
    demonstration request, and the operator's analytics (search completion, qualified requests).
15. The page at phone width (400 px) without sideways scroll or script errors.
16. Around the property, the tracts to investigate for a water supply of the page's demand, with the evidence at
    each and the questions for the district, a driller and an engineer.
17. Notices: a check of every saved item, which makes a notice only of an observed change; the outbox provider.

Renovo's `/api/acre` router is tested end to end against Acre's API over HTTP in the suite; the Mineral Desk page
itself has not been run, since Renovo cannot start here.

## 7. Tests that passed

Final runs on the code of cdc7de66 (2026-12-18):

- **Integration suite** — 121 passed, 0 failed (`python3 platform/integration/test_integration.py`).
- **Property browser check** — 36 passed, 0 failed.
- **Preview browser check** — 11 passed, 0 failed (a fresh portal, 17:31:49–17:32:06Z).
- **Type check** — `pyright platform/integration`: 0 errors.
- **The repository's whole gate** (`sh platform/checks.sh --pyright`: every suite, the portal's browser smoke,
  the integration suite and Pyright over the held files) passed before every push, the integration suite inside
  it growing from 64 checks to 121; each run, with its times, is in [TEST_RESULTS.md](TEST_RESULTS.md).
- **Route timings** on this machine (`timing.py`, a fresh portal at 6d7cfe36): first answers up to 17.7 s (the
  oilfield lens), the pilot property 9.0 s first and 0.011 s cached, statewide coverage 0.27 s.

## 8. Tests that failed

None in the final runs. The gate's log carries six FAIL lines in every run: they are the tax-delinquency
suite's own negative examples, and that suite passes.

Defects found during the work, by the checks or in their screenshots, each fixed before its milestone landed:

- An account search answered "exact, high" while the crosswalk held the same account at "overlap, low, in review".
- A tract with no roll acreage was said to meet a requirement "by both measures".
- A removed saved property left its snapshot, and SQLite gave its id to the next saved row.
- The preview page scrolled sideways at 400 px; a doubled colon, and a wrong prompt under a count of tracts.
- Layout faults (a squeezed title, "4 account(s)", a reason in lower case).
- In Acre as it stood before this work: a read-only key could save a records search (now 403; D-25).

Not run, and why:

- **Renovo's own behaviour.** It has no automated tests and cannot start here.
- **CI on this branch.** GitHub Actions runs on `main` and on pull requests into it; no pull request was opened.
  The integration suite runs in `platform/checks.sh`, not in the CI workflow, whose files this work did not edit.
- **Statewide scale.** The statewide parcel index is not on this machine.

## 9. Features that remain incomplete

| Feature | Status | Why |
|---|---|---|
| Renovo's per-tract sections (production, leases, water) | Blocked | needs a running Renovo with its database |
| Project search across Renovo's tracts | Blocked | as above |
| Surface & Water tab inside the Mineral Desk | Implemented | the page cannot run here |
| Website components | Implemented | Renovo's homepage source is not in the import; nothing placed on a site |
| Project-specific order | Implemented | a stated order with reasons, no score of its own (D-20) |
| Surface constraints at the point | In progress | overlays only; floodplain, wetlands and slope not joined |
| Tract outline on this machine | Requires additional data | no outline cached here; never fetched |
| Transmission, substations, pipelines | Requires additional data | in the statewide parcel index |
| Parcel assembly in the workspace | Requires additional data | needs outlines |
| Parcel assembly with integrated research | Not started | needs outlines |
| Records-desk plan checks and party names for keys | Not started | changes what customers see; its own change |
| Dossiers for the other 24 pilot tracts | In progress | they open as account properties; research and review remain |
| Performance at statewide scale | Requires additional data | the index is not here |
| Live notifications (the webhook provider) | Requires external authorization | built, tested here, switched off (B14) |
| Production deployment | Requires external authorization | nothing deployed |

## 10. External resources required

- A machine with PostGIS 16/3.4 and psycopg, Renovo's database (25–31 GB) or its loaders, and the four missing
  pieces of Renovo: schema 046 and 058, `scripts/`, `ocr_pre1993/` (B1–B4).
- The licensed statewide parcel index, and an outline cache or network rules that let the portal fetch
  outlines from TxGIO, for statewide search, assembly, adjacency and scale tests (B5, B6).
- Research time and a person's review: dossiers for the other 24 pilot tracts, and a human review of the
  machine-checked instruments (B7).
- Decisions: the Martin archive's licence for customer display (B8), demonstration-request retention and its
  notice, and authorization to switch the preview on publicly and place it on Renovo's site (B13), with that
  site's source.
- Authentication in Renovo before it is reachable by anyone else (B9).
- Agency hosts this machine's network rules hold back, for live layers (B11). OCR stays out: its install was
  declined (B10).
- Authorization before any notice leaves the machine: the webhook provider's live switch, its address and its
  signing key (B14); until then notices stay in each workspace's outbox.
- For production: hosting, error monitoring and alerting, backups with a rehearsed restore, and a shared store
  for rate limits if more than one portal runs.

## 11. Remaining security and licensing concerns

- **Acre's records desk** returns the clerk index's party names to any signed-in user and to bearer keys, which
  `platform/docs/api.md` says the API does not do, and its routes check no plan. The integration does not widen
  this, and its write routes are fixed; the rest is open (audit finding 1).
- **Acre, other findings:** `/api/site` gives an external user an acquisition summary and other projects'
  pipeline rows that their own `/acquisition` call is refused; `/openapi.json` is served without a sign-in; rate
  limits live in memory, and SQLite limits the portal to one instance (findings 3–5).
- **Renovo** must not be exposed beyond a trusted network: no authentication, default database password with
  port 5432 published, a SQL runner, exception text in errors, CORS `*`, free document routes beside the paid
  one, unauthenticated writes, a script that logs part of an API key, and personal data as its product.
- **Names the Renovo import sweep missed** are in five places (listed by place in [DATA_RIGHTS.md](DATA_RIGHTS.md))
  and in git history; scrubbing them waits on Ethan's agreement.
- **Licences and terms:** the Martin archive's licence for customers is undocumented; the clerk bulk-data resale
  terms of Renovo's counties are unknown; Renovo's readers send record text to a paid model API, which customer
  use would have to disclose; the preview's demonstration requests hold an address, so their retention and
  notice need a decision first.
- **What the integration itself holds:** no party name in any answer, export or table (the suite scans for the
  register's party strings); the preview's events keep no address, agent or name.

## 12. Running the combined platform

```sh
# Acre with the integration, on a throwaway database (port 8311)
T=/tmp/acre-int; mkdir -p $T
export ACRE_PORTAL_DB=$T/portal.sqlite ACRE_REPORTS=$T/reports ACRE_INDEX=$T/index ACRE_TILES=$T/tiles
export ACRE_AERIALS=$T/aerials ACRE_OUTLINES=$T/outlines ACRE_REQUEST_FILES=$T/requests ACRE_GEOMETRY=$T/geometry
export ACRE_CHANGES=$T/changes ACRE_DOCS=$T/docs ACRE_DEMO_PASSWORD=<pick one> ACRE_INTEGRATION=on
# optional: the public preview, with the demo workspace keeping its requests
export ACRE_INTEGRATION_PREVIEW=on ACRE_PREVIEW_WORKSPACE=acre-demo
python3 platform/portal/app.py --port 8311
```

Sign in at `http://127.0.0.1:8311/` with the demo account the portal prints at start-up, then open `/property`.
To connect a running Renovo, add `ACRE_INTEGRATION_RENOVO=on RENOVO_API_URL=http://<renovo>:8000` (and
`RENOVO_WEB_URL` for links into its Mineral Desk) and check `GET /api/v1/integration/health`. To show Acre
inside Renovo, issue a read key in the portal and start Renovo with `RENOVO_ACRE_INTEGRATION=on`,
`ACRE_API_URL=http://<acre>:8311` and `ACRE_API_KEY=<the key>`.

Tests: `python3 platform/integration/test_integration.py`, `pyright platform/integration`, and with the portal
running `ACRE_DEMO_PASSWORD=<the same> node platform/integration/browser_check.js http://127.0.0.1:8311` (and
`preview_check.js` on a fresh database). `sh platform/checks.sh --pyright` is the whole gate.

## 13. Demonstrating the Martin County pilot

With the portal running as above and signed in:

1. Open `/property`, search Abstract `A-346`, Block `B`, Section `70`: one hit, a survey match at high confidence.
2. Open it with the pilot's requirement and demand:
   `/property?uid=tx:48317:a346:bB:s70&min_acres=630&demand=1&unit=mgd&days=90&yield_gpm=250`.
3. **Overview:** 638.1 mapped acres against 625.0 on the roll, 13.1 ac apart; the 630-acre requirement is
   unresolved, with "verify the acreage by survey before relying on it".
4. **Water:** the Readiness Water component, then the oilfield lens (produced water, disposal, brackish), each
   with dates; nothing says water is available. Then "Find tracts to investigate": the 85 tracts within 10 miles,
   sized to 1 MGD for 90 days (276.2 acre-feet, 3 wells at 250 gpm), each with its questions.
5. **Minerals:** the map with wells and laterals; the disputed wells in their own colour.
6. **Ownership and Title:** four roll accounts, owner withheld; the register then and now, the 1948 lease and
   the 1958 release, open citations and the index's search limits.
7. **Infrastructure:** the nearest highway, airport and rail line, the territories at the point, what is not held.
8. **Financial:** enter a base scenario (say, 1,000 an acre): the land is $638,100 by the outline and $625,000 by
   the roll, with every formula shown.
9. **Risks & Verification:** confirm or reject a crosswalk match; track "Order a boundary survey" and move it.
10. **Save** to a project; the **Activity** tab watches it, moves it along the pipeline (say, to viewed, with a
    reason) and keeps its history; **Saved properties** lists them by stage. **Reports:** the HTML report, its PDF,
    the workbook.
11. **Martin County pilot** button: the 25 tracts and why each was chosen; tick two and compare them side by side;
    open Section 69's account.
12. **Find land:** type "600 to 700 acres in Martin County for a 1 MGD project", keep the search from under its
    results, and check it again from **Saved searches**; **Notices** checks every saved item at once (a notice
    only of an observed change); then "Coverage by county".
13. With the preview on, open `/preview` signed out: check a tract, the six-step demonstration, a request.

[MARTIN_PILOT.md](MARTIN_PILOT.md) lists the pilot's twenty steps: 11 verified end to end, 7 tested, the
boundary waiting on an outline and the surface constraints in progress.

## 14. Deploying each product on its own

- **Acre alone:** unchanged, `python3 platform/portal/app.py` or `deploy/docker-compose.yml`. Leave
  `ACRE_INTEGRATION` unset and nothing of the integration is mounted or created.
- **Acre with the integration:** set `ACRE_INTEGRATION=on`; the nine tables are created at start-up by
  `create table if not exists`. Rollback: switch it off and restart (data kept), or after a backup run
  `store.ROLLBACK` (nine `drop table if exists`). The preview stays off unless `ACRE_INTEGRATION_PREVIEW=on`.
- **Renovo alone:** unchanged; PostGIS from its `docker-compose.yml`, its schema in order, its loaders, then
  `python -m uvicorn api.main:app --port 8000` from `renovo/`. Without `RENOVO_ACRE_INTEGRATION` it mounts
  nothing of Acre's and shows no tab. Before any shared use it needs the fixes in section 11.
- The production checklist in [DEPLOYMENT.md](DEPLOYMENT.md) is open; nothing has been signed off.

## 15. Recommended next steps toward commercialization

1. **Close the records desk's open finding** (plan checks, and no party names for keys) before any customer
   is given a key; it changes what existing users see, so it is its own change.
2. **Decide the rights questions:** the Martin archive's licence, demonstration-request retention and notice,
   and the disclosure of model-read records ([DATA_RIGHTS.md](DATA_RIGHTS.md)).
3. **Stand Renovo up privately** with PostGIS, its missing schema files and loaders, and authentication; then run
   the Mineral Desk tab and the Renovo-dependent features against it and lift their Blocked statuses.
4. **Hold the statewide parcel index and outlines** where licensed; run the integration's routes at scale, and
   build parcel assembly and adjacency on real outlines.
5. **Deepen the pilot:** dossiers for the other 24 tracts, a person's review of the machine-checked instruments,
   and the surface constraints read for the workspace.
6. **Design-partner demonstrations** on the Martin pilot, with the preview switched on only when authorized,
   measuring search completion and qualified requests through its analytics.
7. **Commercial terms:** define plans and prices with Ethan (the plans in `entitlements.py` are feature
   defaults, not terms, and no billing is active), then production hosting, monitoring and a security review.
8. **Scrub the names the Renovo import missed**, and decide whether history needs rewriting.

## File-change summary

Against `main` at 5327d2ec, at cdc7de66: **64 files, 12,802 lines added, 5 removed**; 59 new, 5 changed.
Rebuilt from `git diff --numstat` at that commit.

**Changed (5):** `platform/checks.sh` (+1), `platform/portal/app.py` (+26 −2), `platform/qa/type_ratchet.py`
(+4 −2), `renovo/api/main.py` (+3), `renovo/web/mineral/index.html` (+22 −1).

**New — the integration package (`platform/integration/`, 31):**

| File | Lines | File | Lines |
|---|---|---|---|
| `__init__.py` | 11 | `provenance.py` | 91 |
| `accounts.py` | 264 | `report.py` | 464 |
| `acreage.py` | 129 | `search.py` | 444 |
| `api.py` | 1,434 | `sources/__init__.py` | 7 |
| `browser_check.js` | 287 | `sources/acre_infra.py` | 158 |
| `compare.py` | 102 | `sources/acre_land.py` | 175 |
| `coverage.py` | 251 | `sources/acre_links.py` | 28 |
| `entitlements.py` | 49 | `sources/acre_outline.py` | 72 |
| `feasibility.py` | 223 | `sources/acre_records.py` | 531 |
| `flags.py` | 70 | `sources/renovo.py` | 140 |
| `identity.py` | 270 | `store.py` | 69 |
| `monitor.py` | 64 | `test_integration.py` | 1,282 |
| `notify.py` | 90 | `timing.py` | 78 |
| `pilot.py` | 243 | `water_demand.py` | 77 |
| `preview.py` | 188 | `workspace.py` | 385 |
| `preview_check.js` | 101 | | |

**New — pages (`platform/portal/static/`, 6):** `preview.css` (20), `preview.html` (49), `preview.js` (148),
`property.css` (41), `property.html` (97), `property.js` (627).

**New — Renovo (1):** `renovo/api/acre_api.py` (114).

**New — data (1):** `data/integration/martin_pilot.json` (862), the 25 tracts the pilot's rules give.

**New — documents (`docs/integration/`, 20):** 01-system-audit (102), 02-feature-inventory (71),
03-gap-analysis (66), 04-architecture (127), 05-implementation-roadmap (50), API_CONTRACTS (272), ARCHITECTURE
(14), BLOCKERS (47), DATA_DICTIONARY (217), DATA_RIGHTS (75), DECISIONS (203), DEPLOYMENT (109), EMBED (80),
EXECUTIVE_SUMMARY (507), FEATURE_MATRIX (89), MARTIN_PILOT (94), MASTER_PLAN (96), PROGRESS (230), RESUME
(124), TEST_RESULTS (438).

## Feature completion matrix

64 features: 31 verified end to end, 21 tested, 3 implemented, 1 in progress, 2 not started, 2 blocked, 3
requiring additional data and 1 requiring external authorization. The live matrix, with the evidence for each
row, is [FEATURE_MATRIX.md](FEATURE_MATRIX.md); this is its state when the summary was last brought up to
date.

### Foundation

| Feature | Status | Evidence or reason |
|---|---|---|
| Feature flags (integration, Renovo, party names) | Tested | suite: flags; mount off and on |
| Portal unchanged with the flag off | Tested | suite starts the portal both ways |
| Canonical property id and normalisation | Tested | suite: identity |
| Identity crosswalk with evidence and review | Verified end to end | browser: confirm a match |
| Provenance bases and availability | Tested | suite: provenance |
| Acreage reconciliation without double counting | Tested | suite: acreage and pilot |
| Water demand in every unit | Tested | suite: water demand |
| Additive tables and rollback | Tested | suite: tables appear only with the flag |
| Entitlements by plan | Tested | suite: restricted tabs, 403 for a missing feature |
| Correlation ids, request validation | Tested | suite: API |

### Integration with Renovo

| Feature | Status | Evidence or reason |
|---|---|---|
| Renovo HTTP client (timeouts, retry, breaker) | Tested | suite against a stand-in server |
| Name stripping of Renovo answers | Tested | suite against a stand-in server |
| Renovo tract lookup by survey unit | Tested | stand-in only; Renovo cannot run here |
| Renovo's tracts listed in the Minerals tab | Tested | suite; seen in a browser with a stand-in Renovo |
| Links between the products, both ways | Tested | suite; Renovo's own page not run here |
| Renovo sections in the Minerals tab | Blocked | needs a running Renovo (PostGIS, schema 046/058) |
| Renovo's /api/acre router (server-side key) | Tested | suite: against Acre's API over HTTP |
| Surface & Water tab inside the Mineral Desk | Implemented | the page cannot run here (Renovo needs PostGIS) |
| Public preview: check, find, demonstration, coverage, request | Verified end to end | preview_check.js; suite |
| Website components to embed ([EMBED.md](EMBED.md)) | Implemented | Renovo's homepage source is not in the import |
| Preview analytics: search completion, qualified requests | Verified end to end | browser, signed in as the operator |

### The property workspace

| Feature | Status | Evidence or reason |
|---|---|---|
| Search by survey unit or account (dossiers, then the inventory) | Verified end to end | browser and suite |
| Twelve-tab property page | Verified end to end | browser: every tab renders |
| Map: point, wells, laterals, legend | Verified end to end | browser (basemap tiles blocked in tests) |
| Tract outline from the portal's cache | Tested | suite: a synthetic cached outline; none cached here |
| Tract outline on this machine | Requires additional data | no outline is cached here; never fetched |
| Surface constraints at the point | In progress | overlays only; live layers not joined |
| Readiness Water component | Verified end to end | browser: Water tab |
| Oilfield water lens in the Water tab | Verified end to end | browser: three parts, apart from the score |
| Wells with placement by two sources | Verified end to end | browser: five disputed, none "on" |
| Recorded instruments, then and now | Verified end to end | browser: Title tab |
| Lease-to-release relationship | Verified end to end | browser: 1948 and 1958 |
| Open documents (records desk link) | Verified end to end | team access; customer use needs the licence |
| Unresolved citations, search limits | Tested | suite |
| Ownership with owners withheld | Tested | suite: no party name reaches any answer |
| Infrastructure near the tract, from the held layers | Verified end to end | browser: the Infrastructure tab |
| Transmission, substations and pipelines | Requires additional data | in the statewide parcel index, not held |
| Parcel assembly in the workspace | Requires additional data | StratMap outlines |
| Financial: reported value, and the user's scenarios | Verified end to end | no cost or price is supplied here |
| Due diligence checklist | Verified end to end | browser: the Risks tab's table, an item tracked |
| Save to a project | Verified end to end | browser |
| Exports: Markdown, HTML, PDF, CSV, GeoJSON, KML, Excel | Verified end to end | browser and suite |
| Phone-width layout | Verified end to end | browser at 400 px |

### Larger features

| Feature | Status | Evidence or reason |
|---|---|---|
| Project search in a sentence (Acre's parser) over the inventory | Verified end to end | browser and suite |
| Project search across Renovo's tracts | Blocked | needs a running Renovo |
| Project-specific order with reasons | Implemented | a stated order, no score; scoring unchanged |
| Water evidence search (facts at each tract's point) | Verified end to end | browser and suite |
| Water supply search near a property, a well or a point | Verified end to end | browser and suite |
| Parcel assembly with integrated research | Not started | needs outlines |
| Feasibility: low, base and high scenarios, formulas shown | Verified end to end | browser; suite worked by hand |
| Monitoring of saved properties | Verified end to end | browser: Activity tab; suite: observed changes only |
| Verification requests: checklist items tracked to verified | Verified end to end | browser and suite |
| Coverage explorer: 254 counties, seven kinds each | Verified end to end | browser: the table, Martin's parts |
| 25-tract Martin pilot, chosen by rule | Verified end to end | browser: the list; suite: manifest = rules |
| Properties side by side (two to six), no combined score | Verified end to end | browser and suite |
| Saved searches: kept, checked again for tracts entering or leaving | Verified end to end | browser and suite |
| Saved properties in a pipeline of the portal's stages, with a history | Verified end to end | browser and suite |
| Notices from observed changes, kept in the workspace's outbox | Verified end to end | browser and suite |
| Webhook notification provider, sending only when switched live | Tested | suite: a stand-in on this machine |
| Properties by appraisal account (no dossier) | Verified end to end | browser: Section 69's account |
| Records-desk write routes need a writer | Tested | suite: a read-only key gets 403; pricing stays a read |
| Records-desk plan checks and party names for keys | Not started | changes what customers see; its own change |
| Route timings on this machine | Tested | `timing.py`: first answers up to 17.7 s, repeats in milliseconds |
| Production deployment | Requires external authorization | nothing deployed |

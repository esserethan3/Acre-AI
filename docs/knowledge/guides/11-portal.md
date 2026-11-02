# The portal (app.acreai.com): the product a customer logs into

`platform/portal/` is the customer-facing product — the **Texas Site Readiness Engine behind a login**. One FastAPI
process (`app.py`, ~6,400 lines) serves the single-page front end (`static/index.html`, `app.js`, `app.css`), the JSON
API it calls, share links for reports, and a bearer-key API (`/api/v1`). Its own state is SQLite (`db.py`, at
`cad_local/portal.sqlite`, gitignored). Sources: the module docstrings (`extended/code-portal.md`),
`platform/docs/api.md`, `portal-security.md`, `deploy.md`, `verification.md`, `research.md`, `data-room.md`,
`offers.md`, `knowledge.md`, `webhooks.md`, `pilot-packet.md`, `platform/docs/meeting/hosting-handoff.md`.

**Status**: runs locally (`python3 platform/portal/app.py` → http://127.0.0.1:8300, bootstrapping a demo workspace on
first run). **Nothing is deployed** — hosting is a billable decision for the account owner that had not been made as
of the hosting handoff (2026-09-23); `platform/docs/deploy.md` is the procedure (one VM: 4 vCPU, 16 GB, 200 GB; Docker;
Caddy for HTTPS; nightly backups).

## What it is built on

The statewide index (DuckDB over `cad_local/index/*.parquet`), the readiness engine (`readiness.py`), the criteria
parser and funnel (`criteria.py`), the site sentences (`platform/etl/sitelines.py`), personas, the industrial card, the
price card, the county gates (`county_rules.yaml`), the develop-lots score (`strategyscore.py`), and the site engines in
`10-site-intelligence-engines.md`. **What never leaves**: owner names, mailing addresses, situs and legal descriptions are
not in the index and are never served; site pages carry ownership *flags* (entity, out-of-state, tenure). The
acquisition CRM is the one place a workspace writes a name — its own contacts on its own deal — read by the acquisition
routes alone.

## Pages and features

| Feature | What it does | Code |
|---|---|---|
| **Home / AI Search** | "What are you trying to find?" — a sentence becomes a parsed profile (shown back), the funnel runs over 12.1M parcels in about two seconds: analysed → meet the hard requirements → qualified → Tier 1 | `criteria.py`, `/api/search` |
| **Address search** | a street address (Census geocoder) or coordinates → the nearest parcels → the site page | `locate.py`, `/api/locate` |
| **Map** | every parcel of an acre or more from the PMTiles archive, read by byte range | `build_tiles.py`, `platform/app/vendor/pmtiles.js` |
| **Site Intelligence page** | one parcel, every read: readiness by use with fact / estimate / confirm, the develop-lots score with its model version, the industrial card, the price card and value ledger, water desk, geometry, pads, concept, budget and residual, timeline, incentives, power economics, encumbrances, change detection, environmental screen, records, research plan | `/api/site/...` (34 routes) |
| **Compare** | up to eight sites side by side on the same reads (incentives, readiness, the evidence records) | `/api/incentives/compare`, `evidence.py` |
| **Assemble** | contiguous assemblages of adjoining tracts for an acreage and a radius | `assembly.py`, `/api/assemble` |
| **Scenarios** | change the ask (load, water, acres, distances, ceilings) and see what moves | `/api/search/scenarios` |
| **Acquisition memo** | "the document a customer would pay a consultant $5,000 and three weeks for", in about a minute — seventeen sections in the order a buyer reads (executive recommendation, overview, ownership flags, power, water, sewer, transportation, environmental, flood, topography, restrictions and the county's gates, market, comparable land, potential problems, outstanding diligence, next actions); every figure keeps its tier; PDF (headless Chromium), markdown, share link (`/r/{id}`) | `memo.py`, `/api/reports` |
| **Projects and the pipeline** | sites move identified → viewed → contacted → interested → LOI → diligence → rejected / closed, and a site leaving carries **why** (`stage_reason`) — the outcome dataset | `db.py`, `/api/projects`, `/api/pipeline` |
| **Outcomes** | what happened to every site Acre recommended; a success-probability model that fits once 200 outcomes exist (leave-one-project-out accuracy beside the base rate) and says "not yet calibrated" until then | `outcomes.py` |
| **Saved searches, monitoring, alerts** | saved searches re-run every six hours; a parcel entering or leaving Tier 1, or a watched site whose readiness or verdict moved, becomes an alert; `movement.py` says whether the record, the target or Acre's engine moved it | `monitor.py`, `/api/alerts` |
| **Digest** | what changed in a workspace over a week: alerts by kind, sites that joined a pipeline, stage moves | `digest.py`, `/api/digest(.md)` |
| **Verification workflow** | utility capacity requests, groundwater-district and CCN inquiries, zoning, access and title asks written from the site's facts; tracked draft → requested → received → verified; a verified answer is read by the engine and the memo as a fact with its provenance | `verify.py` (`ref-verification.md`) |
| **Research agent** | "Investigate site": every question the parcel's reads left open, classed as a letter, lookup, order, call or pass with the authority that answers it; drafts the letters, sets the tasks, moves each question UNKNOWN → REQUESTED → RECEIVED → VERIFIED | `research.py` (`ref-research.md`) |
| **Diligence data room** | title commitment, survey, Phase I, geotechnical, utility letters uploaded to a site and read for easements, reservations, liens, conditions and refusals; findings move the score, alert the team and reach the memo | `diligence.py` (`ref-data-room.md`) |
| **Acquisition CRM and offers** | the opening offer the evidence supports (the price card's anchor, the residual's ceiling), contingencies from the facts, LOI, offer to purchase, counter responses; rounds with the gap and the days; contacts, calls, emails, deadlines and alerts | `offers.py` (`ref-offers.md`) |
| **Knowledge network** | everything a workspace learns by working its sites (authorities' verified answers and their days, lookups and sources, offers and settled prices, outcomes and reasons, durations, market facts, document findings), read back by authority, county or parcel; an opt-in pooled network of county and authority aggregates at three entries or more — never a parcel, a workspace, a name, a reason's text or one deal's price | `knowledge.py` (`ref-knowledge.md`) |
| **Land records desk** | the original survey and abstract a tract lies in, the wells on and around it with what the RRC says, the recorded instruments that run with the tract (matched by legal description, labelled by how they were matched), the property's research register, the county's delivered archive searchable | `landrecords.py`, `instruments.py`, `dossier.py`, `docarchive.py`, `recordstatus.py` (`13-land-records-and-deeds.md`) |
| **Calendar** | the open deadlines as an iCal feed (`/cal/{id}.ics`) | `ical.py` |
| **Webhooks** | up to ten HTTPS endpoints per workspace receive the alerts as JSON signed with the endpoint's secret: `new_tier1`, `left_tier1`, `site_changed` (readiness moved 5+ or verdict changed), `deadline`, `diligence`, `assigned`, `mention`, `rules` (a county's own rules changed under a live site), `watched`, `digest`, `ping` | `hooks.py` (`ref-webhooks.md`) |
| **Exports** | CSV, GeoJSON, KML, Excel of any list; the whole workspace as CSV-in-a-zip or one JSON document | `memo.py`, `wsexport.py` |
| **Team, roles, settings** | admin / analyst / viewer / external consultant (reads and annotates only their projects); API keys; webhook endpoints; the audit log on the Team page | `db.py` |

## Developer presentation mode

`ACRE_PRESENTATION=developer python3 platform/portal/app.py --port 8320` (`present.py`) — for demonstrations to land
developers. **Only the responses change**; nothing stored is touched. The scoring model's fields leave every response
(readiness, verdicts, weights, strategy/industrial/acquisition scores, ranks, success probability), so no screen, memo
or export shows one; oil, gas and mineral subjects leave the fact lists (a pipeline that crosses the tract stays, as the
corridor it is); a search lists tracts meeting the stated requirements by county and acreage instead of ranking them;
the memo is the fact memo. Every figure that stays keeps its source, date and tier. The developer films use this mode.

Its oilfield counterpart, `ACRE_PRESENTATION=oilfield`, keeps the same fact-only screens with the scoring model out but
the oil and gas subjects in. The tract page and the fact memo open on the oilfield lens (`platform/etl/oilfieldlens.py`):
supply, demand and disposal, each fact the row's own sentence with its reach and the date its stores were read. The
water section lists the oilfield rows first, the records desk keeps its well views, and the lot cards are left out.
The default region is the Permian Basin's Texas counties without Martin, and the smallest tract is a 640-acre section.
Nothing of it feeds the Readiness Water score (`platform/docs/oilfield-water.md`).

## The API (`/api/v1`, `ref-api.md`)

Bearer keys (`Authorization: Bearer acre_…`), created by an admin, shown once, stored as a SHA-256 hash; scope *write*
(acts as an analyst) or *read* (acts as a viewer); 300 requests per five minutes per key (429 with Retry-After).
Core routes: `POST /api/v1/search` (the funnel for a sentence), `GET /api/v1/site/{county}/{apn}` (one parcel, every
read), `GET /api/v1/locate`, `POST /api/v1/readiness` (the engine on a record the customer holds), projects and the
pipeline, exports. FastAPI's generated docs are switched off; the portal suite drives every route under a key on every
push. About 190 routes in all (the largest groups: `/api/site` 34, `/api/records` 22, `/api/archive` 15).

## Security (`ref-portal-security.md`, review of 2026-09-06 + SAST sweep 2026-09-07)

Secure, HttpOnly, SameSite cookies; sign-in throttling (five bad passwords in ten minutes lock the email for ten);
temporary passwords enforced server-side; JSON-only bodies; exports neutralise spreadsheet formulas; security headers
and a Content-Security-Policy; scrypt password hashes; optional TOTP second factor (`totp.py`, RFC 6238 on the standard
library); parameter-bound SQL and a funnel whose sentence never enters SQL; an audit log. **Tenancy** is tested by
enumeration: `test_tenancy.py` runs customer A against customer B on every id-taking route. Still to do before a public
deployment: a dedicated security plugin scan.

## Run and check

```bash
pip install -r requirements-optional.txt                 # duckdb, pyarrow, fastapi, uvicorn, …
python3 platform/bulk/build_index.py --all               # the index (needs the county files)
python3 platform/portal/app.py                           # http://127.0.0.1:8300, prints the demo sign-in
python3 platform/portal/app.py --create-workspace "Acme Data Centers" --admin cto@acme.com
python3 platform/portal/test_portal.py                   # end to end on a two-parcel index
python3 platform/portal/test_tenancy.py                  # customer A vs customer B on every route
python3 platform/portal/smoke_portal.py                  # every page in headless Chromium
python3 platform/launch_check.py --quick                 # LAUNCH READY / NOT LAUNCH READY with the reasons
```

The company side of the product (who pays, pricing, the design-partner pilot) is in `02-company-and-product.md`.

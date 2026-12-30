# The portal (app.acreai.com): the product a customer logs into

`platform/portal/` is the customer-facing product — the **Texas Site Readiness Engine behind a login**. One FastAPI
process (`app.py`, ~6,900 lines) serves the single-page front end (`static/index.html`, `app.js`, `app.css`; the page
names each script but `app.js` by its contents, and a browser asks whether one that it kept still stands, so an
upgrade reaches it), the JSON API it calls, share links for reports, and a bearer-key API (`/api/v1`). Its own state
is SQLite (`db.py`, at `cad_local/portal.sqlite`, gitignored). Sources: the module docstrings
(`extended/code-portal.md`), `platform/docs/api.md`, `portal-security.md`, `deploy.md`, `verification.md`,
`research.md`, `data-room.md`, `offers.md`, `knowledge.md`, `webhooks.md`, `pilot-packet.md`,
`platform/docs/meeting/hosting-handoff.md`.

**Status**: runs locally (`python3 platform/portal/app.py` → http://127.0.0.1:8300, bootstrapping a demo workspace on
first run). **Nothing is deployed** — hosting is a billable decision for the account owner that had not been made as
of the hosting handoff (2026-09-23); `platform/docs/deploy.md` is the procedure (one VM: 4 vCPU, 16 GB, 200 GB; Docker;
Caddy for HTTPS; nightly backups).

## What it is built on

The statewide index (DuckDB over `cad_local/index/*.parquet`), the readiness engine (`readiness.py`), the criteria
parser and funnel (`criteria.py`, which reads a sentence through `sentence.py` and names through `leftover.py` what
nothing read), the site sentences
(`platform/etl/sitelines.py`), personas, the industrial card, the price card, the county gates (`county_rules.yaml`),
the develop-lots score (`strategyscore.py`), and the site engines in `10-site-intelligence-engines.md`. **What never
leaves**: owner names, mailing addresses, situs and legal descriptions are not in the index and are never served; site
pages carry ownership *flags* (entity, out-of-state, tenure). The acquisition CRM is the one place a workspace writes
a name — its own contacts on its own deal — read by the acquisition routes alone.

## Pages and features

| Feature | What it does | Code |
|---|---|---|
| **Home / AI Search** | "What are you trying to find?" — a sentence becomes a parsed profile (shown back), the funnel runs over 12.1M parcels in about two seconds: analysed → meet the hard requirements → qualified → Tier 1 | `criteria.py`, `/api/search` |
| **Address search** | a street address (Census geocoder) or coordinates → the tract of 40 acres or more that the point lies on, by its outline in the index, then the nearest parcels by centroid → the site page | `locate.py`, `/api/locate` |
| **Map** | every parcel of an acre or more from the PMTiles archive, read by byte range | `build_tiles.py`, `platform/app/vendor/pmtiles.js` |
| **Site Intelligence page** | one parcel, every read: readiness by use with fact / estimate / confirm, the develop-lots score with its model version, the industrial card, the price card and value ledger, water desk, geometry, pads, concept, budget and residual, timeline, incentives, power economics, encumbrances, change detection, environmental screen, records, research plan | `/api/site/...` (34 routes) |
| **Compare** | up to eight sites side by side on the same reads (incentives, readiness, the evidence records) | `/api/incentives/compare`, `evidence.py` |
| **Assemble** | contiguous assemblages of adjoining tracts for an acreage and a radius | `assembly.py`, `/api/assemble` |
| **Scenarios** | change the ask (load, water, acres, distances, ceilings) and see what moves | `/api/search/scenarios` |
| **Acquisition memo** | "the document a customer would pay a consultant $5,000 and three weeks for", in about a minute — an executive recommendation and twenty numbered sections in the order a buyer reads (overview, ownership flags, power, water, sewer, transportation, development, environmental, flood, hazard history, topography, restrictions and the county's gates, market, comparable land and price, land fit, the development budget and residual value, potential problems, outstanding diligence, next actions, the evidence register); every figure keeps its tier; PDF (headless Chromium), markdown, share link (`/r/{id}`) | `memo.py`, `/api/reports` |
| **Property report** | one tract in plain words for somebody who develops land: a short version, the lots its acres could hold under the rules on file, whom to call in which order, nineteen sections in tables that say what they mean, a source on every row, what no public record can tell, and at the end the full record line by line; measured from the tract's own line and written of the public record alone, with no score, no price and nothing that the workspace has on file; PDF, markdown, share link, and `--out` on the command line | `propertyreport.py`, `tractfacts.py`, `/api/reports/property` |
| **Projects and the pipeline** | sites move identified → viewed → contacted → interested → LOI → diligence → rejected / closed, and a site leaving carries **why** (`stage_reason`) — the outcome dataset | `db.py`, `/api/projects`, `/api/pipeline` |
| **Outcomes** | what happened to every site Acre recommended; a success-probability model that fits once 200 outcomes exist (leave-one-project-out accuracy beside the base rate) and says "not yet calibrated" until then | `outcomes.py` |
| **Saved searches, monitoring, alerts** | saved searches re-run every six hours, each inside the map area it was saved with; a parcel entering or leaving Tier 1, or a watched site whose readiness or verdict moved, becomes an alert; `movement.py` says whether the record, the target or Acre's engine moved it; a saved search or a project whose sentence a newer version of the reader takes otherwise says so once, and its runs are compared from the next one on | `monitor.py`, `/api/alerts` |
| **Digest** | what changed in a workspace over a week: alerts by kind, sites that joined a pipeline, stage moves | `digest.py`, `/api/digest(.md)` |
| **Verification workflow** | utility capacity requests, groundwater-district and CCN inquiries, zoning, access and title asks written from the site's facts; tracked draft → requested → received → verified; a verified answer is read by the engine and the memo as a fact with its provenance | `verify.py` (`ref-verification.md`) |
| **Research agent** | "Investigate site": every question the parcel's reads left open, classed as a letter, lookup, order, call or pass with the authority that answers it; drafts the letters, sets the tasks, moves each question UNKNOWN → REQUESTED → RECEIVED → VERIFIED | `research.py` (`ref-research.md`) |
| **Diligence data room** | title commitment, survey, Phase I, geotechnical, utility letters uploaded to a site and read for easements, reservations, liens, conditions and refusals; findings move the score, alert the team and reach the memo; what a paper names in order to deny it is no finding and is listed under them with its sentence | `diligence.py`, `denials.py`, `paper_*.py` (`ref-data-room.md`) |
| **Acquisition CRM and offers** | the opening offer the evidence supports (the price card's anchor, the residual's ceiling), contingencies from the facts, LOI, offer to purchase, counter responses; rounds with the gap and the days; contacts, calls, emails, deadlines and alerts | `offers.py` (`ref-offers.md`) |
| **Knowledge network** | everything a workspace learns by working its sites (authorities' verified answers and their days, lookups and sources, offers and settled prices, outcomes and reasons, durations, market facts, document findings), read back by authority, county or parcel; an opt-in pooled network of county and authority aggregates, each count, median and range over three entries or more — never a parcel, a workspace, a person's name, one deal's price or anything typed but the name of an office that two customers wrote to | `knowledge.py` (`ref-knowledge.md`) |
| **Land records desk** | the original survey and abstract a tract lies in, the wells on and around it with what the RRC says, the recorded instruments that run with the tract (matched by legal description, labelled by how they were matched), the property's research register, the county's delivered archive searchable | `landrecords.py`, `instruments.py`, `dossier.py`, `docarchive.py`, `recordstatus.py` (`13-land-records-and-deeds.md`) |
| **Calendar** | the open deadlines as an iCal feed (`/cal/{id}.ics`) | `ical.py` |
| **Webhooks** | up to ten HTTPS endpoints per workspace receive the alerts as JSON signed with the endpoint's secret: `new_tier1`, `left_tier1`, `site_changed` (readiness moved 5+ or verdict changed), `deadline`, `diligence`, `assigned`, `mention`, `rules` (a county's own rules changed under a live site), `watched`, `digest`, `ping`; in a presentation `list_entered` and `list_left` stand for the first two; `site_changed` is still sent, but Settings does not offer it and the Alerts page does not list it | `hooks.py` (`ref-webhooks.md`) |
| **Exports** | CSV, GeoJSON, KML, Excel of any list; the whole workspace as CSV-in-a-zip or one JSON document | `memo.py`, `wsexport.py` |
| **Team, roles, settings** | admin / analyst / viewer / external consultant (reads and annotates only their projects, and never the negotiation: below); API keys; webhook endpoints; the audit log on the Team page | `db.py`, `guest.py` |

**What is typed on a page is kept until it is saved** (the head of `static/app.js`, held by `smoke_portal.py`). What
comes of a press belongs to where it was pressed: an answer that comes late closes no form opened since, draws nothing
on another tract's page and takes nobody off the page they went on to; a card or a page that is drawn again gives back
what stands typed in it; and two presses do a thing once. A save that no answer came to says that it may not have been
saved. Where a login runs out the page is hidden with what is typed on it, shown again as it stood once the same person
has signed in, and what they were saving is sent then. Signing out, or somebody else signing in there, clears the
page and what the browser kept of the person (recent searches, the comparison, the desk's last search). A new handler
that has the portal do something is written with `press`.

**A day is a day in Texas** (`texasday.py`): what a letter, a memo, a list or the calendar dates, and when a deadline is
overdue, namely once its whole day has passed there. The store keeps seconds, and a due date as the last minute of its
day in universal time. The audit log and its filter keep to universal time, and say so.

**The land records desk's saved searches** stand on its advanced search page, each by what it asks for, with a button
that runs it. **The view for recordings** (`?privacy=1`, kept by the browser until `acre.privacy` is taken out of its
storage) blurs people's names wherever the desk prints one, in the platform's own sentences too; where nothing says
whose names a page holds, the page is covered whole (`platform/docs/martin-archive.md`).

## Developer presentation mode

`ACRE_PRESENTATION=developer python3 platform/portal/app.py --port 8320` (`present.py`) — for demonstrations to land
developers. **Only the responses change**; nothing stored is touched. The scoring model's fields leave every response
(readiness, verdicts, weights, strategy/industrial/acquisition scores, ranks, success probability), so no screen, memo
or export shows one; oil, gas and mineral subjects leave the fact lists (a pipeline that crosses the tract stays, as
the corridor it is); a search lists tracts meeting the stated requirements by county and acreage instead of ranking
them; the memo is the fact memo, and the property report stands beside it. Every figure that stays keeps its source,
date and tier. The developer films use this mode. Start `monitor.py` with the same variable
(`deploy/docker-compose.yml` gives both the one in `.env`): a pass re-runs the saved searches for the portal it was
started for, and the Data page and Saved searches say so when the last pass, and every other of the last day and a
half, was the other portal's. (That no pass has come for twelve hours is said on the Data page alone.) A value that is
no mode (`dev`, `oil`) stops both with the ones it may be; it used to start the portal with its scores and say
nothing.

Its oilfield counterpart, `ACRE_PRESENTATION=oilfield`, keeps the same fact-only screens with the scoring model out but
the oil and gas subjects in. The tract page and the fact memo open on the oilfield lens (`platform/etl/oilfieldlens.py`):
supply, demand and disposal, each fact the row's own sentence with its reach and the date its stores were read. The
water section lists the oilfield rows first, the records desk keeps its well views, and the lot cards are left out.
The default region is the Permian Basin's Texas counties without Martin, and the smallest tract is a 640-acre section.
Nothing of it feeds the Readiness Water score (`platform/docs/oilfield-water.md`).

What the two leave out, and how they say so (2026-12-26):

- **The files follow the pages.** A tract's text, a packet, a county's brief, the digest, the activity log's file
  and the runsheet say what their pages say. A memo that is nothing without the scores (a pipeline's, a
  comparison's, a shortlist's) and a copy of the whole workspace are refused, with the reason; so are a research
  package's register and zip file in the developer mode. The three files worked out from an assumed load
  (`power.json`, `incentives.json` and the comparison of incentives) say that they are not part of it, and the Data
  page's lists of routes leave out what would be refused. A memo written with the scores is only counted; so is one
  that opens on the oilfield lens, in the developer mode.
- **The property report is the developer mode's too** (2026-12-30), as a "property fact report". It holds no score and
  no price in any mode. What the ground holds of oil and gas, the pipelines and the old wells, stays in the one section
  named for it, since the lots are laid out round them and a developer asks for them first; its appendix, the record
  line by line, leaves out what the mode's pages leave out. The oilfield mode, which shows no lots, has no button for
  it and answers the route with the reason (409).
- **What a person typed is never lost to it.** A note, an answer or a project's criteria is read by the same rules
  as any other line, and is shown whole or as "not shown in this presentation", never with a phrase cut out of it.
  The rules read a text as its reader does, whatever stands between its words (the end of a line, a tab, a blank or
  a hyphen that does not break), and a recorded page over the ends of its lines; what is shown stands as it was
  typed. A form that holds such a text says so under the box, and a text saved as it was shown stays on file as it
  was: the forms of a letter, a response and an answer send only what was changed on them, in every mode, so a save
  takes back no text that a colleague filed meanwhile; nor does it take back a request that a colleague has sent, or
  whose answer they have verified: the server refuses such a save with the reason, and the form stays open with what
  was typed. A letter that is listed is shown whole: it is the workspace's own document. The utility's, which asks
  for a load in megawatts, is only counted; of its answer the knowledge page keeps that it came, and in how many
  days. A page opened in one mode, or in neither, is answered nothing more once the portal has been started again in
  another: it says so, and has to be opened again.
- **What is left out is counted** beside what is listed: the plan's questions, the letters, a paper's findings, a
  tract's source lines, the memos, the conditions that a search read and the words that it did not, and the records
  desk's instruments (the runsheet's first column numbers the whole list, so a gap is one that is left out). An
  alert of a document names the findings that may be shown and counts the others, and so does the engine's sentence
  on the data room. A list with a length (the Reports page, a search of a delivered archive, what is still to do on a
  tract, the commonest reasons for a rejection) is cut to it after they are left out, so it holds as many as it would
  without them; an archive's then says that it has counted to the last one listed.
- **An offer's amount is not shown,** nor anything it can be worked out from (its price an acre, how it stands to the
  asking price), except in the offer's own letter, which opens whole at its address and which no page of either mode
  links. Its kind, its dates and its state are.
- **The records desk of the developer mode lists an instrument by what it is about**, read from the type that the
  county's index gives it, in the clerks' short forms too ("MIN & ROY CONV", "REL OGL"), and from its title; the
  index's remarks on it are read by the same rule ("LESS MIN" is not shown, "LESS 2 AC" is). A lease or an assignment
  that says no more is taken as one of oil and gas, as the desk's own kinds take it. A grazing, farm, wind or solar
  lease is listed under "Other leases and assignments". The easement of a line stays, a pipeline's or a gas line's;
  one for a well, a drill site or a disposal site does not. A page on which only papers that are left out stand does
  not open, in the archive either; one that a listed instrument shares does, its picture whole and its text without
  the lines on oil and gas.
- **A saved search's runs are kept apart.** A presentation watches the list of what meets the search, the ordinary
  portal its Tier 1, each against its own last run, so that turning one on or off raises no alert. The list holds
  10,000 tracts at most; one that is cut there says in which county, and its runs are compared as far as that
  county. A search's name is shown as it was given, in its alerts too.
- **Not changed by either:** what a webhook sends to the workspace's own endpoint and what the calendar feed holds
  (both carry the figures and words on file), and the share link of a memo that was written with the scores, which
  still opens.

`platform/portal/smoke_present.py` opens, in a real browser and in both, every page that the rail lists and those of
a project, a tract and the records desk's sample tract; saves the letters', a response's and an answer's forms as they
stand and sends the other texts back through the API; and holds the store to what was on it before. (It does not open
a delivered archive's pages, a research package, or the desk's wells and zones.) `smoke_portal.py` runs it after its
own pass, both presentations at once, each over a portal and in a browser of its own.

## The API (`/api/v1`, `ref-api.md`)

Bearer keys (`Authorization: Bearer acre_…`), created by an admin, shown once, stored as a SHA-256 hash; scope *write*
(acts as an analyst) or *read* (acts as a viewer); 300 requests per five minutes per key (429 with Retry-After).
Core routes: `POST /api/v1/search` (the funnel for a sentence), `GET /api/v1/site/{county}/{apn}` (one parcel, every
read), `GET /api/v1/locate`, `POST /api/v1/readiness` (the engine on a record the customer holds), projects and the
pipeline, exports. FastAPI's generated docs are switched off; the portal suite drives every route under a key on every
push. About 190 routes in all (the largest groups: `/api/site` 34, `/api/records` 23, `/api/archive` 15).

## Security (`ref-portal-security.md`, review of 2026-09-06 + SAST sweep 2026-09-07)

Secure, HttpOnly, SameSite cookies; sign-in throttling (five bad passwords in ten minutes lock the email for ten);
temporary passwords enforced server-side; JSON-only bodies; exports neutralise spreadsheet formulas; security headers
and a Content-Security-Policy; scrypt password hashes; optional TOTP second factor (`totp.py`, RFC 6238 on the standard
library); parameter-bound SQL and a funnel whose sentence never enters SQL; an audit log. **Tenancy** is tested by
enumeration: `test_tenancy.py` runs customer A against customer B on every id-taking route. Still to do before a public
deployment: a dedicated security plugin scan.

**What an outside consultant is told** (`guest.py`; held by the second half of `test_tenancy.py`, by every route).
What the workspace has on file for a tract (letters and answers, papers, prices, saved models, notes, its stage) is
told to a consultant where a live project of theirs holds the tract; of any other tract they read what the platform
itself holds, with a sentence that there is more. The negotiation (offers, contacts, calls, the deadlines they set, a
model run on an offer that somebody typed) is told to no consultant, on their own project either: they see the stage.
A memo of a project or of its site is written with a copy for them, under a link of its own, in which the negotiation
is not told. Four things to know when working with one. They find no memo that was written before 2026-12-28, nor one
of a site that has gone to another project since: write it anew. What a colleague types on the project (a note, the
reason of a stage, a deadline of their own) is read by its consultants as it stands, so keep the price out of it. The
client's own link of a memo opens for whoever holds it, where it is open to anyone: send a consultant the link of the
copy (Reports, "Consultants' copy"). And the keys and webhooks that a person made go on when that person is made a
consultant or leaves; the Team page names them then.

## Run and check

```bash
pip install -r requirements-optional.txt                 # duckdb, pyarrow, fastapi, uvicorn, …
python3 platform/bulk/build_index.py --all               # the index (needs the county files)
python3 platform/portal/app.py                           # http://127.0.0.1:8300, prints the demo sign-in
python3 platform/portal/app.py --create-workspace "Acme Data Centers" --admin cto@acme.com
python3 platform/portal/test_portal.py                   # end to end on a two-parcel index
python3 platform/portal/test_tenancy.py                  # customer A vs customer B, and a consultant, on every route
python3 platform/portal/smoke_portal.py                  # every page in headless Chromium
python3 platform/launch_check.py --quick                 # LAUNCH READY / NOT LAUNCH READY with the reasons
```

The company side of the product (who pays, pricing, the design-partner pilot) is in `02-company-and-product.md`.

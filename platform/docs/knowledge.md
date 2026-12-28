# The ACRE Proprietary Knowledge Network

Everything a workspace learns by working its sites, kept as structured
entries and read back as intelligence: what each authority has answered
and how fast, what land has settled at in each county, how long each
stage and each deliverable took, why deals died, what the documents
turned up — and, for one parcel, what the network already knows about
the utility, the district and the county it sits in. This is the dataset
nobody else holds; the platform's answers get better with every deal a
customer works.

`platform/portal/knowledge.py`; the routes in `platform/portal/app.py`;
the `share_knowledge` column on `workspaces` in `platform/portal/db.py`.

## The entries

Nothing is entered by hand. Every entry is read from a record the
platform already keeps, so the network is always the workspace's own
work and never a second copy:

| Kind | From | Fields |
|---|---|---|
| Utility capacity response, district response, water and sewer will-serve, zoning answer, TxDOT access answer, title read | a *verified* verification request | the authority, the structured answer (MW, station, in-service; AF/yr, permit class; gpd; zoning and process; permit outcome), the days from sent to received |
| Verified lookup | a research-plan row at *verified* | the question, the answer, the source |
| Offer decided | an offer accepted, rejected or expired | the letter, the price, the price an acre, the days to the answer |
| Site outcome | a site at *rejected* or *closed* | the stage, the reason, the project's use, the readiness and verdict at the time |
| Duration measured | the site's own stage events; a finished title, survey, feasibility, earnest, contract or closing task | the stage or the deliverable and its days |
| Market fact | the workspace's own market facts | the kind, the price, the price an acre, the licence |
| Document finding | a document read in the data room | the document's kind and the findings' labels and severities |

## The reads

- **By authority** — for each utility, district, CCN holder, city or
  office that answered: how many answers, the median and range of days
  to answer, the megawatts, the acre-feet, the stations, the in-service
  years, the processes named, the counties, the last answer.
- **By county** — the entries and the parcels they came from; the
  answers and the verified lookups; the offers accepted at their median
  and range an acre, the offers refused, the median days to an answer;
  the market facts by kind at their median; the outcomes closed and
  rejected with the median days to the decision and the top reasons; the
  stage and deliverable durations at their medians; the findings the
  documents turned up.
- **For a parcel** — the authorities that serve it, matched on the
  utility the designations pass stamped (either name of a pair), the
  district, the CCN holders and the city or the ETJ city; the county's
  block; and, where the workspace shares, the pooled aggregates beside
  them, each line saying whether it is this workspace's own file or the
  pooled network.

## The pool

Sharing is off by default and an admin turns it on in Settings. A
workspace that shares contributes to the pooled network and reads it in
return; one that does not sees only its own file. The pooled form is
aggregates only: an authority enters at three answers or more with its
counts, medians and ranges; a county at three entries or more with its
counts, medians and durations but without the parcel count, any reason's
text, a price kind or a finding under three, or one deal's price. Every
count, median and range of an office or a county is of three entries or
more (a smaller count is left out, and the page says "under 3"; so are
the counties where an office gave fewer than three answers, and the day
of its last one), and nothing that a person typed goes out: no station,
year in service, process or permit. The name of the office that a letter
went to is typed as well, and is told where two workspaces have it on
file. (Until 2026-12-28 all of these but the stations went out, and a
count or a range could be of one entry, which is another customer's own.)
No workspace is named. A workspace that turns sharing off leaves the pool
at once.

## Where it shows

- **The Knowledge page** (`#/knowledge`): the entries by kind, the
  authorities as a table, the counties as cards, the pooled network
  beneath when the workspace shares, and CSV and JSON exports of the
  workspace's own entries for its analysts.
- **The site page.** A "What the network knows" card before the
  verification: the authorities on file for this parcel and the lines,
  or a note that nothing is on file yet.
- **Compare sites.** A "Network knows" row.
- **The memo.** Section 16, after the research plan: the authorities'
  record as a table and the county's lines.
- **Settings.** The sharing toggle, with what it sends and what it opens.
- **The API.** `GET /api/knowledge` (`county`, `pooled=1` — a 403 to a
  workspace that does not share), `GET /api/knowledge/export?format=csv|json`
  (admins and analysts), `GET /api/site/{county}/{apn}/knowledge.json`;
  the site payload carries `knowledge` and `knowledge_facts`;
  `PATCH /api/workspace {share_knowledge}`. Viewers read; external
  consultants are refused.

## What it is not

A source of facts about a parcel. The network says what an authority
has answered before and what a county's deals have looked like on this
workspace's file and, aggregated, on others'; it changes no score and
writes no fact onto a parcel — the readiness engine reads the index and
the verified answers on that parcel alone. Its medians are the medians
of a small file until the file grows, and every read carries its count.

Tests: `platform/etl/test_etl.py` ("knowledge network") builds the
entries from fixture tables through a fake query function and checks
each kind, the days, the stage and task durations, the authority and
county aggregates, the pooled form's thresholds and omissions, the read
for a parcel and for one the network knows nothing about, the memo
lines and the export; `platform/portal/test_portal.py` reads the
workspace's network after the suite's own deals, the roles, the pool
closed and then opened by the toggle, the county filter, the exports,
the site payload, the route and the memo.

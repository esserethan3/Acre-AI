# API contracts

Base path `/api/v1/integration`, mounted by the Acre portal only when `ACRE_INTEGRATION` is on. With the flag
off every path below answers 404 and `/property` is not served.

## Common rules

- **Sign-in.** The portal's own: the `acre_session` cookie, or a bearer key `Authorization: Bearer acre_…`.
  No sign-in gives `401`.
- **Plan features.** Each route needs a feature of the workspace's plan (`entitlements.py`); a plan without it
  gives `403` with the feature named. Defaults: `pilot` and `enterprise` have every feature but
  `title.parties`; `land` has `land` and `reports`; `trial` has `land` and `title`. `ACRE_ENTITLEMENTS`
  (JSON, plan → features) replaces the defaults.
- **Roles.** Writes need the `admin` or `analyst` role (`403` otherwise). An `external` user sees only saved
  properties in projects shared with them.
- **Workspaces.** Every stored row carries the workspace id; one workspace never reads another's rows or
  review decisions.
- **Correlation.** Every answer carries `X-Correlation-ID`: the caller's (up to 64 characters) or a new one.
- **Errors.** `{"detail": "<a sentence>"}` with `401`, `403`, `404` (no such property, match or saved row),
  `422` (a value out of range, an unknown unit or decision, an empty search).
- **Names.** No answer carries a party's, owner's, operator's, lease's or well's name.

## Routes

### GET /health — feature `land`
`{"flags": {...}, "sources": {"acre.records": {"status"}, "acre.overlays": {"status"},
"renovo": {"status", "source", "reason", ...}}}`. The flags snapshot never includes a URL.

### GET /coverage?county= — feature `land`
What this machine holds for one county: `{"county", "fips", "families": {"parcel maps" | "mineral data" |
"clerk indexes" | "document images" | "title research" | "water evidence" | "infrastructure data": {"status",
"detail", "parts": [{"name", "status", "detail", "as_of"?, <counts>}]}}, "note"}`. A kind's status comes from its
parts: `available` when every part is, `incomplete` when some are, `restricted` when a part is held for the team
only, `not_configured` when its only source is not connected, `unavailable` otherwise. The county is matched by
name in any case; a name that is not a Texas county is `404`. Counts and dates only, never a record's content.

### GET /coverage/statewide — feature `land`
`{"categories", "counties": [{"county", "fips", "status": {<kind>: <status>}}], "totals": {<kind>: {<status>:
<counties>}}, "note", "water_store_built"}` for the 254 counties, read once per start.

### Property ids

A researched property is `tx:<fips>:a<abstract>:b<block>:s<section>`. Any account the large-tract inventory
holds is also a property, `tx:<fips>:cad:<account>`, with the other accounts drawn on its outline; an account a
dossier holds opens the dossier's property instead. An unknown id is `404`.

### GET /search — feature `land`
Query: `county` (a name) or `county_fips`, `abstract`, `block`, `section`, `account` (at least one of the last
four; `422` otherwise). An unknown county is `404`.
`{"query": {...}, "results": [{"uid", "title", "county", "method", "matched", "confidence",
"needs_review"?, "conflicts"?}], "renovo": {"status"}}`. A survey search matches only when no given part
conflicts; an account search answers with the crosswalk's own method, confidence and conflicts for that account.
An account no dossier holds is looked up in the inventory (in the county given, or in every county) and answers
`kind: "account"`, exact and high: the property is keyed by that account, with no survey unit claimed.

### GET /property/{uid} — feature `land`
Query: `min_acres`, `max_acres`, `demand`, `unit` (`gpd`, `gpm`, `bbl_per_day`, `afy`, `mgd`), `days`, `peak`
(1–20), `yield_gpm`. Answers the workspace: `uid`, `title`, `identity` (`unit`, `crosswalk` with `matches` and
`review_queue`), `availability` per source, `tabs` (twelve: `overview`, `surface`, `water`, `minerals`,
`ownership`, `title`, `infrastructure`, `assembly`, `financial`, `risks`, `activity`, `reports`), `checklist`,
`disclaimer`, `correlation_id`. A plan without `minerals` or `title` gets that tab as
`{"availability": {"status": "restricted", ...}}`. Field meanings are in [DATA_DICTIONARY.md](DATA_DICTIONARY.md).
The Minerals tab's `renovo` is `{"availability", "candidates": [{"renovo_tract", "labels", "agree", "conflict",
"method", "acres", "wells", "hbp", "opportunity", "mineral_desk"}]}`; `mineral_desk` is a link into Renovo's
Mineral Desk when `RENOVO_WEB_URL` is set and every label agrees, otherwise null.

### GET /property/{uid}/report.{md,html,pdf}, instruments.csv, places.{geojson,kml}, workbook.xlsx — `reports`
The same query as the property. Markdown and HTML reports; the HTML printed to PDF by the portal's headless
browser (`501` where the host has none); the instruments as CSV without party columns; the property's point, well
surfaces (with `placement` and `placement_note`) and surface-to-bottom lines as GeoJSON (`application/geo+json`)
and as KML, a placemark a feature; and an Excel workbook (Summary, Instruments, Wells, Checklist, and Demand and
Feasibility when asked for), in which no cell starts a formula. Each export is logged in the activity log.

### GET /compare?uid=&uid=... — feature `land`
Two to six properties (`uid` repeated; a repeat counts once), with the property's own query (`min_acres`,
`max_acres`, the demand fields). `{"columns": [{"uid", "title"}], "rows": [{"label", "basis", "values"}], "note"}`:
each column read from that property's workspace with this workspace's review decisions and plan, in the order
asked. A fact not held says `not held`; a tab outside the plan says `restricted (not in the plan)`. Fewer than two
or more than six is `422`; an unknown property `404`.

### GET /property/{uid}/oilfield-lens — feature `water.advanced`
The oilfield water lens at the property's point (`platform/etl/oilfieldlens.py`, as the portal's oilfield
presentation reads it): `{"uid", "what", "read_at", "basis": "reported", "district", "district_from", "basin",
"parts": [{"part": "supply" | "demand" | "disposal", "title", "about", "facts": [{"row", "reach", "text" |
"silence", "stores", "read", "read_last"}], "not_held"}], "is_not", "facts", "silent", "read_from", "read_to",
"availability", "correlation_id"}`. Cached for ten minutes; the first read takes about twenty seconds. The
Markdown and HTML reports carry it for a plan with `water.advanced`; the CSV and the places file do not wait for it.

### GET /property/{uid}/feasibility — feature `land`
The user's own scenarios worked through stated formulas. Query: the workspace's parameters (for the water
demand) and up to three scenarios as `low.<input>`, `base.<input>`, `high.<input>`, each input one of
`purchase_price`, `price_per_acre`, `acquisition_expenses`, `survey_expenses`, `title_expenses`, `well_drilling`,
`pumping_equipment`, `water_storage`, `pipeline`, `electrical`, `roads`, `site_preparation`, `clearing`, `grading`,
`permitting`, `contingency_pct`, `financing_rate_pct`, `operating_per_year`, `revenue_per_year`, `hold_years` (a
whole number), `discount_rate_pct`, `usable_acres`. Answer: `{"acreage", "water_demand_afy", "scenarios":
[{"scenario", "inputs", "by_measure": {"mapped" | "appraisal": {"figures", "needs"}}}], "sensitivity",
"formulas", "inputs", "basis": "estimated", "never"}`. A figure whose inputs are missing is `null`, and `needs`
says what it needs. A bad number is `422`. `report.md` and `report.html` take the same keys and add the section.

### GET /projects/search — feature `land`
Query: `q` (a sentence, read by the portal's own parser), or `county` (comma-separated), `min_acres`,
`max_acres`, `water_afy`; `limit` (1–200, default 25). `{"query", "understood", "order", "counts":
{"considered", "met", "unresolved", "not_met"}, "returned", "results": [{"uid", "county", "accounts", "point",
"dossier", "kind", "requirement", "met_by_both", "mapped_acres", "appraisal_acres", "discrepancy_pct", "links", "why",
"water"?}], "note"}`. No county or no acreage is `422`. The order is stated in `order`; there is no score of the
search's own. With a water need each returned tract carries the Readiness Water component read at its point.

### GET /water/search — feature `water.advanced`
Query: `county` (required), `aquifer` (part of a major or minor aquifer's name), `brackish` (true or false),
`district` (part of a name, or `none`), `rule` (`no_cap` or `cap`), `min_acres`, `limit` (1–500, default 100).
`{"county", "filters", "counts": {"considered", "matched"}, "results": [{"uid", "accounts", "point", "kind",
"mapped_acres", "appraisal_acres", "facts": {"district", "district_rules", "major_aquifers", "minor_aquifers",
"brackish_studied", "gma", "planning_region"}, "read_at"}], "order", "never", "sources"}`. An unknown county is
`404`; an unknown rule `422`. Both searches are cached for ten minutes.

### GET /water/near — feature `water.advanced`
One place: `uid` (a property; its own outline is left out), `api` (a Commission well, `42-ccc-nnnnn`), or `lat` and
`lon` (in Texas). Query: `within_mi` (above 0, at most 25; default 10), the property's demand fields (`demand`,
`unit`, `days`, `peak`, `yield_gpm`), `aquifer` (part of a name), `min_acres`, `limit` (1–50, default 25).
`{"center": {"point", "district", "aquifers", "uid"? | "api10"? | "given"?}, "within_mi", "demand", "need_afy",
"counts": {"counties", "considered", "within", "matched"}, "order", "results": [{"uid", "county", "kind",
"accounts", "point", "distance_mi", "tier", "mapped_acres", "appraisal_acres", "facts", "readiness_water",
"supply_evidence", "infrastructure", "questions": {"district", "driller", "engineer"}}], "limitations",
"next_steps", "never", "read_at", "sources"}`. Two places, a radius out of range, a point outside Texas or a bad API
number is `422`; an unknown well or property `404`. Cached for ten minutes; the first answer after a start waits
about twenty seconds on the oilfield lens.

### GET /pilot?county=Martin — feature `land`
The 25 Martin County tracts chosen by rule: `{"county", "rules", "built", "tracts": [{"uid", "accounts",
"point", "roll_acres", "drawn_acres", "discrepancy_pct", "pieces", "links", "wells_within_a_mile",
"aquifers", "surface", "chosen_by", "categories", ...}], "covered", "short", "note", "from"}`, read from
`data/integration/martin_pilot.json` when it is there, computed otherwise. Another county is `404`.

### GET /reviews?uid= — feature `land`
`{"matches": [{"uid", "title", "id", "identifier", "method", "confidence", "conflicts", "evidence",
"verification", "needs_review", "decided_at"?, "decided_by"?, "decision_note"?}]}`: every match waiting for
review, and every match this workspace has decided. With `uid`, one property (`404` if unknown).

### POST /reviews/{match_id} — feature `reviews.write`, role admin or analyst
Body `{"uid", "decision": "confirm" | "reject", "note"?}`. `{"id", "match_id", "decision"}`. The decision applies
to this workspace's answers from then on; the latest decision for a match wins. Logged.

### GET /property/{uid}/requests — feature `land`
`{"uid", "requests": [{"id", "item", "why", "kind", "status", "note", "source", "created", "updated"}], "moves",
"note"}`: the checklist items this workspace tracks for the property.

### POST /property/{uid}/requests — feature `land`, role admin or analyst
Body `{"item"}`, an item of the property's checklist as read with the query's workspace parameters. Starts
`open`. `422` for an item not on the checklist; `409` when it is already tracked. Logged.

### PATCH /requests/{id} — feature `land`, role admin or analyst
Body `{"status"?, "note"?, "source"?}`. A request moves one step: open → requested → received → verified, or
back one. `verified` needs a `source` (where the answer came from). `422` for any other move; `404` outside the
workspace. Nothing is sent anywhere. Logged. The report ticks a verified item and gives each tracked item's state.

### GET /saved — feature `land`
`{"saved": [{"id", "workspace_id", "project_id", "uid", "county", "dossier", "requirement", "demand", "note",
"created_by", "at", "stage", "stage_at", "stage_reason"}], "stages": [{"id", "label"}]}`, newest first. A row
not yet moved stands at `identified` since it was saved; `stages` are the portal's own, in its order.

### POST /saved — feature `land`, role admin or analyst
Body `{"uid", "project_id"?, "min_acres"?, "max_acres"?, "demand"?: {"value", "unit", "days"}, "note"?}`.
`project_id` must be a project the user may open. `{"id", "uid", "project_id"}`. Logged.

### DELETE /saved/{id} — feature `land`, role admin or analyst
`{"deleted": id}`; `404` for a row outside the workspace. The row's snapshots and moves go with it. Logged.

### GET /saved/{id}/changes — feature `land`
What has changed in a saved property's records since its last snapshot (one is kept when it is saved):
`{"saved_id", "uid", "since", "checked", "changes": [{"what", "before", "after"}], "note"}`. A change is a fact
that differs between the snapshot and a read made now (a record's date, an instrument or document count, the
located instruments, open citations, acreage by each measure, wells listed and disputed, the district, aquifer
and Readiness Water score, each source's availability). Nothing else is reported and nothing is sent. A row saved
before monitoring existed has no snapshot: `since` is `null`, `changes` is empty and the note says to take one.
`404` for a row outside the workspace (an external user sees only rows of projects shared with them).

### POST /saved/{id}/snapshot — feature `land`, role admin or analyst
Acknowledge the records as they are now: a new snapshot, against which the next check is held.
`{"saved_id", "taken"}`. Logged.

### PATCH /saved/{id} — feature `land`, role admin or analyst
Body `{"stage", "reason"?}`: move the saved property to any of the portal's pipeline stages (identified, viewed,
contacted, interested, loi, diligence, rejected, closed). Rejecting or closing needs a reason (`422` without one);
the stage it is at already is `409`. Each move is kept. `{"saved_id", "from", "stage", "reason", "at"}`. Logged;
nothing is sent.

### GET /saved/{id}/history — feature `land`
`{"saved_id", "uid", "stage", "events": [{"at", "kind": "saved" | "snapshot" | "stage", "from"?, "to"?,
"reason"?, "by_you"}], "labels", "note"}`, newest first, built from the workspace's own rows: the saved row, its
snapshots and its moves. No one is named: `by_you` says whether the caller did it.

### POST /notices/sweep — feature `land`, role admin or analyst
Check every saved property (its records against its last snapshot) and every kept search (its matches against
those acknowledged) once, and make a notice of each change observed that was not noticed before.
`{"checked": {"saved", "searches"}, "new": [{"id", "kind", "target_id", "uid", "summary", "change", "at",
"provider", "status"}], "noticed_before", "provider", "note"}`. Each notice is kept in the workspace's outbox
and handed to the configured provider (`notify.py`); `status` says what it did. A scheduler may call this with an
analyst's key; none is set up. Logged.

### GET /notices — feature `land`
`{"notices": [{"id", "kind", "target_id", "uid", "at", "summary", "change", "provider", "status", "read_at"}],
"unread", "provider"}`, newest first (the latest 200). An external user sees none.

### POST /notices/{id}/read — feature `land`, role admin or analyst
Mark a notice read: `{"id"}`; `404` outside the workspace.

### GET /searches — feature `land`
`{"searches": [{"id", "kind", "name", "params", "project_id", "at", "checked_at", "matched", "counts"}]}`, newest
first; `matched` is how many tracts the search matched when it was last acknowledged.

### POST /searches — feature `land` (and `water.advanced` for a water search), role admin or analyst
Body `{"kind": "project" | "water" | "near", "name", "params", "project_id"?}`. `params` are the search's own
route parameters (those of `/projects/search`, `/water/search` or `/water/near`), held to their names and types.
The search runs once as its route would, and the tracts it matches are kept. `{"id", "kind", "name", "params",
"project_id", "matched"}`. An unknown kind or parameter, an empty name, or a search its route refuses is `422`.
Logged.

### GET /searches/{id}/changes — the feature of its kind
The search run again: `{"search_id", "kind", "name", "since", "checked", "entered", "left", "kept",
"counts_then", "counts_now", "note"}`. `entered` and `left` are the ids of the tracts that joined or left its
matches since it was last acknowledged, counting every tract it matches, not only the first page it shows. The
times are when the search ran, not event dates. Nothing is sent. `404` outside the workspace.

### POST /searches/{id}/snapshot — the feature of its kind, role admin or analyst
Acknowledge its matches as they are now: `{"search_id", "checked_at", "matched"}`. Logged.

### DELETE /searches/{id} — feature `land`, role admin or analyst
`{"deleted": id}`; `404` outside the workspace. Logged.

### GET /property (page)
The property workspace page (`platform/portal/static/property.html`), served only with the flag on.

## The public preview (ACRE_INTEGRATION_PREVIEW)

No sign-in. Off, every route below is `404`. Each client address gets sixty reads a minute and five requests an
hour (`429` with `Retry-After`). A browser at an origin in `ACRE_PREVIEW_ORIGINS` gets
`Access-Control-Allow-Origin`; `OPTIONS` answers its preflight. `session` is the visitor's random token, kept only
when it is 8 to 64 letters, digits, `-` or `_`. Embedding: [EMBED.md](EMBED.md).

- `GET /preview/coverage` — the statewide coverage, statuses only.
- `GET /preview/check?county=&abstract=&block=&section=&account=&session=` — `{"county", "found", "tract":
  {"title", "kind"}?, "holds": [sentences], "kinds": {<kind>: <status>}, "next", "not"}`. An unknown county is
  `404`; no tract numbers, `422`. Counts, dates and public names only.
- `GET /preview/find?q=&session=` — `{"understood", "query", "counts", "note", "next"}`: never the tracts.
- `GET /preview/demo` — `{"title", "uid", "steps": [{"step", "basis", "text"}], "note"}`: the pilot tract held
  to a 630-acre requirement, from its records.
- `POST /preview/demo-request` — body `{"email", "organisation"?, "role"?, "counties"?, "use"?, "note"?,
  "session"?}`. `{"received", "id", "qualified", "note"}`. `503` without an operator workspace
  (`ACRE_PREVIEW_WORKSPACE`); `422` for a bad address, role or county. Nothing is sent.
- `GET /preview/analytics?days=30` and `GET /preview/requests` — signed in, an admin of the operator's workspace
  only (`403` otherwise).

## What Renovo asks of Acre (the Mineral Desk's Surface & Water tab)

Renovo mounts `renovo/api/acre_api.py` at `/api/acre` only when `RENOVO_ACRE_INTEGRATION` is on and
`ACRE_API_URL` and `ACRE_API_KEY` are set. Its routes call Acre's integration API from the server with the key
(`Authorization: Bearer`); the browser never holds the key.

- `GET /api/acre/status` — `{"enabled": true, "acre": {"status": "available" | "unavailable", ...}}`.
- `GET /api/acre/tract?county_fips=&abstract=&block=&section=` — `{"status": "matched" | "candidate" |
  "no_match", "match": {"uid", "method", "confidence", "note"}, "title", "acreage", "surface", "water",
  "acre_page", "never"}`. Matched only when Acre's search finds the survey section itself (high confidence);
  otherwise a candidate for a person to confirm. A key Acre refuses is `502` with the reason; Acre unreachable
  after one retry is `503`. Acre's search takes the tract's `county_fips`, so the same survey numbers in another
  county never match.

## What the integration asks of Renovo

Through `RenovoClient` (GET only, JSON, 5-second timeout): `/healthz`, `/api/tracts?county=&q=`,
`/api/tract/{id}`, `/api/app/tract/{id}/hbp|opportunity|water|permits|payzones`, `/api/title/chain?tract_id=`.
Name fields in any answer are replaced by counts (`<key>_count`) before use. A candidate tract is reported with
the parts of the survey unit that agree and conflict; it is never linked without review.

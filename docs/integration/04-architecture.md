# 04 — Architecture

The integration is a layer beside the two products, not a merger of them. Acre's portal mounts it when a flag
is on; Renovo is reached over HTTP when a URL is configured. Either product runs without the other, and the
portal without the layer answers exactly as before.

```mermaid
flowchart LR
  UI["/property page<br/>(portal static)"] -->|same-origin JSON| API["/api/v1/integration<br/>(api.py router)"]
  API --> WS[workspace.py]
  WS --> REC["sources/acre_records<br/>data/records/&lt;county&gt;"]
  WS --> LAND["sources/acre_land<br/>overlays + Readiness Water"]
  WS --> LINKS["sources/acre_links<br/>document links"]
  WS --> RN["sources/renovo<br/>HTTP client"]
  WS --> OUT["sources/acre_outline<br/>portal's outline cache"]
  API --> ACC["accounts.py<br/>account properties"]
  ACC --> REC
  API --> PIL["pilot.py<br/>25 tracts by rule"]
  API --> LENS["oilfield lens<br/>(platform/etl)"]
  MD["Renovo Mineral Desk<br/>Surface & Water tab"] --> RA["Renovo /api/acre<br/>(server-side key)"]
  RA -->|Bearer key| API
  RN -.->|RENOVO_API_URL| RENOVO[(Renovo API<br/>PostGIS)]
  WS --> ID[identity.py crosswalk]
  WS --> AC[acreage.py]
  WS --> WD[water_demand.py]
  API --> STORE[("six integ_ tables<br/>(portal SQLite)")]
  API --> REP[report.py exports]
```

## Switches

| Flag | Default | Effect |
|---|---|---|
| `ACRE_INTEGRATION` | off | mounts the router and `/property`; creates the nine tables |
| `ACRE_INTEGRATION_RENOVO` | off | allows the Renovo client (also needs `RENOVO_API_URL`) |
| `ACRE_INTEGRATION_PARTY_NAMES` | off | reserved; nothing reads names yet, and no plan has `title.parties` |
| `ACRE_INTEGRATION_NOTIFY` | outbox | the notice provider: `outbox`, or `webhook` (with `_URL` and `_SECRET`) |
| `ACRE_INTEGRATION_NOTIFY_LIVE` | off | lets the webhook provider send; needs the operator's authorization |
| `ACRE_INTEGRATION_PREVIEW` | off | serves the public preview and `/preview` without a sign-in ([EMBED.md](EMBED.md)) |

`flags.on()` accepts 1, true, on, yes (any case) and refuses an unknown flag name. `flags.snapshot()` reports
the switches without any URL.

## The canonical property

A property is keyed by its survey unit when the records give one, `tx:<fips>:a<abstract>:b<block>:s<section>`
(the pilot is `tx:48317:a346:bB:s70`), otherwise by county and account, `tx:<fips>:cad:<account>`. Abstract,
block and section are normalised (`A-346`, `Abst. 346` and `346` are one abstract). `parse_legal` reads a legal
description and marks plurals ("Sections 69 and 70") ambiguous rather than picking one.

Every other identifier is attached through the crosswalk as a **match** with a method, a confidence, evidence,
conflicts, a verification state and a review flag:

| Method | Confidence | Review |
|---|---|---|
| exact_identifier, survey_section, user_confirmed | high | no |
| survey_partial, legal_description, spatial_overlap | medium | yes |
| account_pattern, name_only | low | yes |

A conflict lowers a match to low confidence and puts it in review. Nothing is merged on overlap alone; a person
confirms or rejects a match, and the decision is stored per workspace (`integ_reviews`) and applied only to that
workspace's answers.

## Provenance and availability

Every figure carries a basis: measured, reported, estimated, inferred or unverified. Every source carries an
availability: available, stale, incomplete, unavailable, restricted or not_configured, with a reason and the
record's own date. Historical snapshots keep their dates (the register as of 2026-10-16, the reconciliation as
of 2026-10-21) and the current reading is shown beside them, never in their place.

## Acreage without double counting

Accounts that share one outline (same geometry id, or the same drawn acres within 0.05 ac and centroids within
25 m) are grouped and the outline is counted once. The mapped acreage, the appraisal roll's acreage and their
difference are reported with their bases; a requirement is `met`, `not_met` or `unresolved`, and it is
unresolved whenever the measures disagree about it, with "verify by survey".

## Properties without a dossier

`accounts.py` builds the same twelve tabs for any account the large-tract inventory holds, with the accounts the
inventory draws on its outline: the roll's and the drawn acres, the overlays and the water read at the outline's
centroid, the oilfield lens there, the Commission's wells within a mile of it (placement `near`: on or off the tract
is not known without the outline), and the documents the archive's links tie to the accounts (corroborated and
candidate links; the others counted, never used). It claims no survey unit; the property keeps its account id.

## Wells and placement

Each well from the dossier's Commission file is placed by two sources: the Commission's map (a surface on the
section, or a lateral under it) and its drilling permit's surface section. Agreement gives `on` or `off`;
disagreement gives `disputed`, shown in its own colour, listed as a risk and put on the checklist. The line
drawn from surface to bottom hole is a straight line between the two ends, and the map legend says so.

## The Renovo client

`RenovoClient(base_url, timeout=5.0, retries=1, breaker_after=3, breaker_seconds=60.0)`: one retry on a 5xx or a
connection error, then after three failures the circuit opens for a minute and calls answer `unavailable` at
once. Every answer passes through `strip_names`, which replaces name fields with counts. With no URL the client
answers `not_configured`. The workspace builds the same way whatever Renovo answers.

## Storage

Nine additive tables in the portal's own SQLite database, created by `store.ensure()` when the flag is on:
`integ_reviews` (workspace, match, property, decision, reviewer, note, time), `integ_saved` (workspace,
project, property, county, dossier, requirement, demand, note, creator, time), `integ_snapshots` (workspace,
saved row, property, taker, time, the snapshot of record facts that monitoring compares against),
`integ_requests` (workspace, property, checklist item, state, note, source, creator, times), and the public
preview's `integ_events` (kind, time, the browser's random session token, county, outcome; no address or name)
and `integ_demo_requests` (a demonstration request, kept for the operator's workspace alone); `integ_searches`
(workspace, project, kind, name, parameters, creator, times, the tracts matched when last acknowledged); and
`integ_stage_moves` (workspace, saved row, time, the member's id, from, to, why); and `integ_notices`
(workspace, kind, row, property, time, digest, summary, the change, provider, status, read). Rollback is
`store.ROLLBACK`, which drops the nine. No existing table is altered.

## Access

The router uses the portal's own `current()` (session cookie or bearer key) and `require()` (roles), its
`project_for()` for project access, and its activity log for writes. On top of that, `entitlements.py` maps the
workspace's plan to features (`land`, `water.advanced`, `minerals`, `title`, `title.parties`, `reports`,
`reviews.write`); a plan without `minerals` or `title` gets those tabs as `restricted`. `ACRE_ENTITLEMENTS`
overrides the plans with JSON. Every answer carries an `X-Correlation-ID` (the caller's, or a new one).

## Performance

A workspace builds in about ten seconds on this machine (most of it the overlays' first load) and is cached for
ten minutes as a JSON string, so a cached answer is a fresh copy that a restricted plan cannot alter for others.
Statewide data is never scanned on a request: the records adapter reads one dossier's files, the wells adapter
one county's store filtered by API, the links adapter one county's file filtered by account.

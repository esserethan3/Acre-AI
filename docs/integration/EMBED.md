# Embedding the public preview on a website

The master plan asks for changes to the Renovo Atlas homepage behind feature flags if its source is available,
and otherwise for a reusable component and how to embed it. The homepage's source is not in the Renovo import
(`renovo/web/index.html` is Renovo's analyst map, not its marketing site), so this is the component. Nothing has
been published to any live website.

## What it is

One script, `platform/portal/static/preview.js`, served by the Acre portal at `/static/preview.js`. It finds
every element with a `data-acre-preview` attribute and fills it with one component:

- **`check`** — check a tract: held or not, and what is held for it (counts, dates, the district's public name)
  and for its county (the seven kinds). Never an acreage figure, the requirement's verdict, a document reference
  or a party.
- **`find`** — find land for a project: the sentence as read, and how many tracts meet it. Never which tracts.
- **`demo`** — the Martin County demonstration: the pilot tract read in six steps from its records. No party, no
  document reference.
- **`coverage`** — the coverage explorer: 254 counties, seven kinds each, as statuses.
- **`request`** — request a demonstration: an address to reply to, organisation, kind of work, counties and the
  project.

The portal's own `/preview` page places all five (`platform/portal/static/preview.html`), styled by
`preview.css`. Every class the components use starts with `acp-`, so a website can restyle them.

## Placing it on a site

```html
<div data-acre-preview="check"></div>
<div data-acre-preview="demo"></div>
<script src="https://<acre portal>/static/preview.js" data-api="https://<acre portal>" defer></script>
<link rel="stylesheet" href="https://<acre portal>/static/preview.css">   <!-- optional -->
```

`data-api` is the portal's address. The site's own Content-Security-Policy must allow that script and
`connect-src` to that address.

## What the portal needs

- `ACRE_INTEGRATION` — the integration (required).
- `ACRE_INTEGRATION_PREVIEW` — `on` serves the preview's routes and the `/preview` page; off, every preview route
  is `404`.
- `ACRE_PREVIEW_ORIGINS` — comma-separated website origins (`https://www.example.com`) whose browsers may read
  the answers; any other origin gets no `Access-Control-Allow-Origin`.
- `ACRE_PREVIEW_WORKSPACE` — the operator's workspace (an id or a slug) that keeps demonstration requests; unset,
  requests are refused (`503`).

The preview answers without a sign-in, so it is off by default and must not be switched on for a public address
without Ethan's authorization. Each client address gets sixty reads a minute and five requests an hour (kept in
memory, keyed on the last `X-Forwarded-For` entry, as the portal's own sign-in throttle is). No cookie is sent or
read.

## What is recorded

- **Events** (`integ_events`): each check and each project description, with its kind, time, county, outcome
  (`found`, `not_found`, `met`, `none`) and the visitor's session token: a random value the script keeps in the
  tab's `sessionStorage`. No address, agent or name.
- **Demonstration requests** (`integ_demo_requests`): what the visitor typed, for the operator's workspace alone,
  and whether its session completed a search first. Nothing is sent from the portal; the team replies.

`GET /api/v1/integration/preview/analytics` (an admin of the operator's workspace) gives search completion and
qualified requests; `GET /api/v1/integration/preview/requests` lists the requests. Definitions:

- a search is **complete** when it finds something: a check that finds the tract, or a project some tract meets;
- a request is **qualified** when its session completed a search before it;
- the **conversion rate** is sessions with a qualified request over sessions that completed a search.

## Checking it

```sh
ACRE_DEMO_PASSWORD=... node platform/integration/preview_check.js http://127.0.0.1:8311
```

drives the `/preview` page signed out, then reads the analytics signed in (11 checks). The portal must run with
the variables above, `ACRE_PREVIEW_WORKSPACE=acre-demo` naming the demo workspace.

## Turning it off

Unset `ACRE_INTEGRATION_PREVIEW` and restart: the routes answer `404` and the page is gone. The two tables stay
until `store.ROLLBACK` is run (see [DEPLOYMENT.md](DEPLOYMENT.md)).

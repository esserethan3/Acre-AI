# Deployment

Nothing has been deployed. This file says how each product runs on its own, how the integration is switched
on and off, and what must be true before any production use. It is not a claim of production readiness.

## Acre AI on its own

Unchanged by this work: `python3 platform/portal/app.py` (port 8300), or `deploy/docker-compose.yml` with the
portal, monitor and import services. With `ACRE_INTEGRATION` unset the portal has no integration route, table or
page.

## The integration

| Variable | Purpose |
|---|---|
| `ACRE_INTEGRATION` | `on` mounts `/api/v1/integration` and `/property`, and creates the nine tables |
| `ACRE_INTEGRATION_RENOVO` | `on` allows the Renovo client |
| `RENOVO_API_URL` | Renovo's base URL, e.g. `http://renovo.internal:8000` (both Renovo variables are needed) |
| `RENOVO_WEB_URL` | optional: Renovo's address as a browser reaches it, for links into its Mineral Desk |
| `ACRE_INTEGRATION_PARTY_NAMES` | reserved; leave off |
| `ACRE_INTEGRATION_NOTIFY` | `outbox` (default) keeps notices in each workspace; `webhook` also posts them |
| `ACRE_INTEGRATION_NOTIFY_URL` | the webhook's address (http or https) |
| `ACRE_INTEGRATION_NOTIFY_SECRET` | the key the webhook's body is signed with (header `X-Acre-Signature`) |
| `ACRE_INTEGRATION_NOTIFY_LIVE` | `on` lets the webhook send: off unless authorized (off, it logs what it would send) |
| `ACRE_INTEGRATION_PREVIEW` | `on` serves the public preview and `/preview` without a sign-in: off unless authorized |
| `ACRE_PREVIEW_WORKSPACE` | the operator's workspace (id or slug) that keeps demonstration requests |
| `ACRE_PREVIEW_ORIGINS` | comma-separated website origins allowed to read the preview from a browser |
| `ACRE_ENTITLEMENTS` | optional JSON, plan → feature list, replacing the default plans |

The portal's own variables still apply (`ACRE_PORTAL_DB`, `ACRE_REPORTS`, `ACRE_INDEX`, `ACRE_TILES`,
`ACRE_AERIALS`, `ACRE_OUTLINES`, `ACRE_REQUEST_FILES`, `ACRE_GEOMETRY`, `ACRE_CHANGES`, `ACRE_DOCS`,
`ACRE_DEMO_PASSWORD`). The PDF export is printed by the browser the portal prints its own reports with
(`ACRE_CHROME`, or Playwright's Chromium at `/opt/pw-browsers`; `ACRE_CHROME_SANDBOX=1` keeps its sandbox where the
host allows); without one it answers `501`. For local work, point them all at one throwaway folder:

```sh
T=/tmp/acre-int; mkdir -p $T
export ACRE_PORTAL_DB=$T/portal.sqlite ACRE_REPORTS=$T/reports ACRE_INDEX=$T/index ACRE_TILES=$T/tiles
export ACRE_AERIALS=$T/aerials ACRE_OUTLINES=$T/outlines ACRE_REQUEST_FILES=$T/requests ACRE_GEOMETRY=$T/geometry
export ACRE_CHANGES=$T/changes ACRE_DOCS=$T/docs ACRE_DEMO_PASSWORD=<pick one> ACRE_INTEGRATION=on
python3 platform/portal/app.py --port 8311
```

The integration reads `data/records/<county>/`, `data/inventory/statewide_large_tracts.csv.gz`,
`data/oil/wells/<code>.json.gz`, `data/overlays/` and `docs/video/acre-ai-martin/exports/` from the
repository checkout; nothing else is needed.

## Database migration and rollback

**Migration.** With the flag on, the portal calls `store.ensure()` at start-up, which runs `create table if not
exists` for `integ_reviews`, `integ_saved`, `integ_snapshots`, `integ_events`, `integ_demo_requests`,
`integ_requests`, `integ_searches`, `integ_stage_moves` and `integ_notices` and their indexes. It alters no
existing table and is safe to run repeatedly. A deployment that ran an earlier version of this branch gains the
newer tables at its next start; its saved rows have no snapshot until one is taken (the Activity tab offers it),
and they stand at identified until moved.

**Rollback.** Switch the flag off and restart: the routes and page disappear and the tables are left untouched.
To remove the data as well (after a backup):

```sql
drop table if exists integ_reviews;
drop table if exists integ_saved;
drop table if exists integ_snapshots;
drop table if exists integ_events;
drop table if exists integ_demo_requests;
drop table if exists integ_requests;
drop table if exists integ_searches;
drop table if exists integ_stage_moves;
drop table if exists integ_notices;
```

This is `store.ROLLBACK`. Back up first with the portal's own backup script (`deploy/backup.sh`).

## Renovo on its own

Unchanged by this work unless `RENOVO_ACRE_INTEGRATION` is on (then `/api/acre` is mounted; see below), and
not runnable on this machine. Its own instructions: PostGIS 16/3.4 from its
`docker-compose.yml`, the schema files in order, its loaders, then `python -m uvicorn api.main:app --port 8000`
from `renovo/`. Before any shared use: add authentication, change the default database password and stop
publishing port 5432, set CORS to known origins, stop returning exception text, and remove or protect the SQL
runner ([01-system-audit.md](01-system-audit.md)).

## Connecting them

**Acre inside Renovo (the Mineral Desk's Surface & Water tab).** Issue a read key in the Acre portal for a
workspace whose plan holds `land` and `water.advanced`, then start Renovo with `RENOVO_ACRE_INTEGRATION=on`,
`ACRE_API_URL` (the portal's address) and `ACRE_API_KEY` (the key). Without all three Renovo mounts nothing and
shows no tab. The key is read only by Renovo's server.

**Renovo inside Acre.**

Run Renovo on a private network, set `ACRE_INTEGRATION_RENOVO=on` and `RENOVO_API_URL`, and check
`GET /api/v1/integration/health`: `renovo.status` should read `available`. If Renovo goes down the workspace still
builds and says `unavailable`; after three failures the client waits a minute before trying again. The
Minerals tab then lists Renovo's tracts for the survey unit; with `RENOVO_WEB_URL` set (the address people's
browsers reach Renovo at, which may differ from the private `RENOVO_API_URL`), a tract whose labels all agree
gets an "Open in Renovo" link into the Mineral Desk.

## Before production (not yet done)

- [ ] The records-desk access findings closed, or the integration's document links held back for customers
- [ ] The archive's licence for customer display confirmed
- [ ] Renovo behind authentication if it is connected
- [ ] The integration's routes load-tested against the statewide index where it is held
- [ ] Error monitoring and alerting on the integration's routes (the activity log records writes only)
- [ ] A restore from backup rehearsed with the nine tables present
- [ ] The public preview's retention and notice decided, and its switch authorized, before it faces the public
- [ ] The preview's allowance moved to a shared store if more than one portal instance runs
- [ ] Sign-off from Ethan

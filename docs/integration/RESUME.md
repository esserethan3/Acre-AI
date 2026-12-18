# Resume here — Acre AI + Renovo integration

Last updated 2026-12-18 (UTC). Branch `feature/renovo-acre-integration`, cut from `main` at 5327d2ec.
Read this file first; it says where the work stands and what to do next without repeating the audit. The
whole work is summed up, for Ethan and anyone after, in [EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md).

## Where things stand

- **Built and tested:** an integration layer in `platform/integration/`, mounted by the Acre portal at
  `/api/v1/integration` only when `ACRE_INTEGRATION` is on, and a property workspace page at `/property`.
  With the flag off the portal is unchanged: no route, no table, no page (a suite check proves it).
- **Martin County pilot:** Section 70, Block B, Bauer & Cockrell Survey, Abstract 346 opens end to end from the
  county records on the machine. Every figure is derived from the records at request time; none is hard-coded.
  See [MARTIN_PILOT.md](MARTIN_PILOT.md) for the twenty steps and their status.
- **Renovo:** reached only through an HTTP adapter (`sources/renovo.py`) with timeouts, one retry, a circuit
  breaker and name stripping. Renovo itself cannot run on this machine (no PostGIS server, no psycopg, two schema
  files and its `scripts/` folder were never imported), so the adapter is tested against a stand-in server and
  every workspace says `renovo: not_configured` until `RENOVO_API_URL` points at a running Renovo. When it
  answers, the Minerals tab lists its tracts, with links into its Mineral Desk where `RENOVO_WEB_URL` is set.
- **Beyond the pilot tract:** any large-tract inventory account opens as a property without a dossier
  (`tx:<fips>:cad:<account>`), and the 25-tract Martin pilot is chosen by rule (`platform/integration/pilot.py`,
  `data/integration/martin_pilot.json`, the "Martin County pilot" button on the page). The Water tab reads the
  oilfield lens; outlines are drawn where the portal has cached them.
- **Monitoring:** a saved property keeps a snapshot of its record facts; its Activity tab lists only the facts
  a later read finds different, and nothing is sent (`platform/integration/monitor.py`).
- **Verification requests:** each item of a property's checklist can be tracked open → requested → received →
  verified, one step at a time, and is verified only with the source of its answer; nothing is sent (D-33).
- **Records desk:** its three write routes now need a writer; its plan checks and party names for keys remain.
- **Coverage:** "Coverage by county" on the page says what this machine holds for each of the 254 counties in
  seven kinds, each counted from a store held here (`platform/integration/coverage.py`).
- **Public preview:** off unless `ACRE_INTEGRATION_PREVIEW` is on; `/preview` and a component to embed on a
  website ([EMBED.md](EMBED.md), `platform/integration/preview.py`). It shows holdings, never readings, except the
  Martin demonstration tract; requests go to the operator's workspace and nothing is sent.
- **Not yet built:** see [FEATURE_MATRIX.md](FEATURE_MATRIX.md) (statuses) and [BLOCKERS.md](BLOCKERS.md).

## Run it

```sh
# the portal on a throwaway database with the integration on (port 8311)
export ACRE_PORTAL_DB=/tmp/acre-int/portal.sqlite ACRE_INTEGRATION=on ACRE_DEMO_PASSWORD=<pick one>
python3 platform/portal/app.py --port 8311
# with ACRE_INTEGRATION_PREVIEW=on ACRE_PREVIEW_WORKSPACE=acre-demo as well, the public preview is at /preview
# sign in at http://127.0.0.1:8311/ with the demo account the portal prints at start-up, then open
# http://127.0.0.1:8311/property?uid=tx:48317:a346:bB:s70&min_acres=630&demand=1&unit=mgd&days=90&yield_gpm=250
```

The other state paths (`ACRE_REPORTS`, `ACRE_INDEX`, `ACRE_TILES`, ...) can point at the same throwaway folder;
[DEPLOYMENT.md](DEPLOYMENT.md) lists them. Renovo stays off unless `ACRE_INTEGRATION_RENOVO=on` and
`RENOVO_API_URL` are both set.

## Test it

```sh
python3 platform/integration/test_integration.py      # 121 checks: units, adapters, pilot, API, mount
pyright platform/integration                          # 0 errors
sh platform/checks.sh                                 # the repository's whole gate (the suite is in it)
```

With the portal running as above, the browser check drives the page in headless Chromium (every host but the
portal's is blocked) and prints 36 PASS lines:

```sh
ACRE_DEMO_PASSWORD=<the same> node platform/integration/browser_check.js http://127.0.0.1:8311
ACRE_DEMO_PASSWORD=<the same> python3 platform/integration/timing.py http://127.0.0.1:8311   # the routes' times
ACRE_DEMO_PASSWORD=<the same> node platform/integration/preview_check.js http://127.0.0.1:8311  # the preview, 11
```

## Rules that hold everywhere in this work

- A party's name (grantor, grantee, lessor, lessee, owner, operator, lease or well name) is never returned,
  printed or stored by the integration. `ACRE_INTEGRATION_PARTY_NAMES` exists and is off; the entitlement
  `title.parties` is in no plan. The suite scans every answer for the register's party strings.
- An uncertain identity match is never merged. Overlap is evidence, not proof; a match carries its method,
  confidence, evidence and conflicts, and waits for a person to confirm or reject it per workspace.
- Every figure says its basis: measured, reported, estimated, inferred or unverified. A source that could not be
  read says so (`unavailable`, `not_configured`, `restricted`, `stale`, `incomplete`) with its reason.
- Nothing says water is available, a yield, a production right or a permit. The Readiness Water score and the
  oilfield water lens stay separate.
- Acre and Renovo stay independently operable. Neither imports the other's code.

## Next steps, in order

1. Run the Mineral Desk's Surface & Water tab against a running Renovo (it needs its PostGIS database).
2. The records desk's plan checks and withholding party names from keys ([01-system-audit.md](01-system-audit.md),
   finding 1): a change of its own, since it alters what existing customers see.
3. Join the verification requests to Acre's research flow where the statewide parcel index is held (the states
   already match).
4. Scrub the names the Renovo import sweep missed (files listed in [DATA_RIGHTS.md](DATA_RIGHTS.md)) once Ethan
   agrees; they are also in git history.

## Map of the work

| Path | What it is |
|---|---|
| `platform/integration/flags.py` | the three flags and the Renovo URL rule |
| `platform/integration/identity.py` | canonical ids, identifiers, match methods, the crosswalk |
| `platform/integration/provenance.py` | bases, availability, evidence, staleness, plurals |
| `platform/integration/acreage.py` | outline grouping (no double counting), requirement checks |
| `platform/integration/water_demand.py` | demand in every unit, peak, wells at a stated yield |
| `platform/integration/sources/` | adapters: county records, land overlays, document links, Renovo |
| `platform/integration/workspace.py` | the twelve-tab property workspace and its checklist |
| `platform/integration/accounts.py` | the same workspace for an inventory account without a dossier |
| `platform/integration/pilot.py` | the 25-tract pilot's rules; `--write` rebuilds the manifest |
| `platform/integration/search.py` | the project search, the water evidence search and the supply search near a place |
| `renovo/api/acre_api.py` | Renovo's router to Acre (off unless switched on), and the Mineral Desk's tab |
| `data/integration/martin_pilot.json` | the 25 tracts the rules give, with each one's reasons |
| `platform/integration/report.py` | Markdown, HTML (and PDF), Excel, instruments CSV, places GeoJSON and KML |
| `platform/integration/monitor.py` | snapshots of a saved property's record facts, and what changed |
| `platform/integration/coverage.py` | what this machine holds per county, in seven kinds |
| `platform/integration/compare.py` | properties side by side, each from its own workspace, no combined score |
| `platform/integration/timing.py` | the routes' times against a running portal |
| `platform/integration/feasibility.py` | the user's scenarios through stated formulas |
| `platform/integration/sources/acre_infra.py` | infrastructure near the tract, from the held layers |
| `platform/integration/preview.py` | the public preview: allowances, origins, events, analytics, the demo |
| `platform/portal/static/preview.*` | the `/preview` page and the component a website embeds |
| `platform/integration/preview_check.js` | the preview's browser check |
| `platform/integration/store.py` | the nine additive tables and their rollback |
| `platform/integration/notify.py` | notice providers: the outbox, and a webhook that sends only when switched live |
| `platform/integration/entitlements.py` | features by workspace plan |
| `platform/integration/api.py` | the router mounted under `/api/v1/integration` |
| `platform/portal/static/property.*` | the property workspace page |
| `platform/integration/test_integration.py` | the suite |
| `platform/integration/browser_check.js` | the browser workflow check |
| `docs/integration/` | these documents |

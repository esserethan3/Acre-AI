# Test results

Every result here was produced by running the command named, on this machine, on the date given. Nothing is
recorded as passing that was not run. Newest first.

## 2026-12-18 — first milestone (branch `feature/renovo-acre-integration`)

**Integration suite** — `python3 platform/integration/test_integration.py` (Python 3, FastAPI 0.141.1):
**64 passed, 0 failed**. It covers the flags; provenance; identity normalisation, legal-description parsing
and the crosswalk; acreage grouping and requirements; water demand units and wells at a yield; entitlements;
the Renovo client against a stand-in HTTP server (name stripping, one retry, the circuit breaker, not
configured); the Martin pilot from the records (sixteen checks, among them the snapshot figures, the
reconciliation, citations, the lease and release, wells and their placement, the water read, Renovo absent, no
party name in any answer, the exports, and the build time, 7.5 s); the API through a test client (sign-in,
plans, roles, validation, correlation ids, reviews, saving, workspace isolation); and the portal started as a
subprocess with the flag off (no integration path, no table) and on (twelve API paths and the page, two
tables).

**Type check** — `pyright platform/integration` (Pyright 1.1.414 locally): **0 errors, 0 warnings**. The
package is now in the repository's type-check scope (`platform/qa/type_ratchet.py`), which CI runs with
Pyright 1.1.408.

**Browser check** — `node platform/integration/browser_check.js http://127.0.0.1:8311` against the portal
started with the integration on and a throwaway database, headless Chromium, every host but the portal's
blocked (the basemap tiles too): **17 passed, 0 failed**, on a database an earlier run had written to; its
scratch forerunner passed the same checks on a fresh database.
Checked: sign-in; search by abstract, block and section (survey match, high); search by the fourth account
(overlap, low, in review); the overview's unresolved 630-acre requirement; the water tab's separate oilfield lens
and its never line; the minerals tab's five disputed wells, none called "on the tract"; the 1948 lease and 1958
release in the title tab; confirming a match takes it out of the queue; the decision stored with its reviewer and
time; saving to a project with the requirement and demand; the four exports (status, type, content); no sideways
scroll at 400 px; no script error on the page.

**Document link (step 14)** — run by hand in the same browser: the Title tab's "Open the lease" link opened the
1948 lease in the portal's records desk (200, 73 KB). The archive's first open after a start took 98 s (its
text index is built on first use); the next took 0.06 s. No screenshot was kept: the records desk shows the
index's parties.

**Layout fixes found by looking** — the header squeezed the property's title into a narrow column; number
inputs ignored their size; API numbers wrapped; counts read "4 account(s)"; a reason began in lower case after
a full stop. All fixed and seen fixed in screenshots.

**The repository's gate** — `sh platform/checks.sh --pyright`, with the integration suite added after the land
records suite: runs before this milestone is pushed; its result is recorded in the next update here.

## Not run, and why

- **Renovo's own behaviour.** Renovo has no automated tests, and it cannot start here (no PostGIS server, no
  psycopg, no database). Its import into the repository changed no code path that this work touches.
- **CI.** The integration suite is in `platform/checks.sh`; CI's workflow does not run it yet, because changing
  the workflow files is outside what this work may do without authorization.
- **Scale.** The statewide parcel index is not on this machine, so no statewide benchmark was run. The workspace
  reads one dossier's files and one county's well and link files per request.

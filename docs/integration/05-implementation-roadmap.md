# 05 — Implementation roadmap

The order of work and what each step depends on. Statuses live in [MASTER_PLAN.md](MASTER_PLAN.md) and
[FEATURE_MATRIX.md](FEATURE_MATRIX.md); this file is the sequence.

## Done (2026-12-18)

1. Audit, inventory, gaps, architecture (this folder).
2. The integration package: flags, identity and crosswalk, provenance, acreage, water demand, entitlements,
   the four adapters, the workspace, the exports, the store, the router.
3. The portal mount behind `ACRE_INTEGRATION`, and the `/property` page.
4. The Martin pilot end to end, with the suite and the browser check.
5. The oilfield water lens in the Water tab, on its own route.
6. Outlines read from the portal's cache (none cached here).
7. Account properties without a dossier, and the 25-tract pilot chosen by rule (suite 78, browser 19).

## Next, in order

1. **Mineral Desk component.** A flag-gated "Surface & Water" panel in Renovo's Mineral Desk that calls this API
   with a key. Depends on a running Renovo to test against.
2. **Records-desk access controls.** Plan and role checks on the existing records and archive routes, and
   withholding party names there for keys; with tests of their own. Touches existing behaviour, so it is a change
   of its own with its own review.
3. **Project search across both products.** Join Acre's plain-English search to these properties, then to
   Renovo's tracts when it runs. Scoring stays unchanged and explainable.
4. **Water opportunity search.** Over the inventory, by county: districts, aquifers and the lens's facts, said as
   facts on record, never as water available.
5. **Monitoring.** Store a property's record dates and counts at save time; report only observed changes on a
   later read. No notification is sent during development.
6. **Deployment.** Production checklist, monitoring and sign-off; nothing is deployed without authorization.

## External dependencies

- A running Renovo (PostGIS 16/3.4, its database, schema 046 and 058, its loaders) — for every Renovo feature.
- Parcel outlines (TxGIO StratMap) — for the boundary, assembly and adjacency.
- The statewide parcel index — for statewide search and scale tests.
- Decisions on the archive's licence and on Renovo's exposure — for customer access.

# 05 — Implementation roadmap

The order of work and what each step depends on. Statuses live in [MASTER_PLAN.md](MASTER_PLAN.md) and
[FEATURE_MATRIX.md](FEATURE_MATRIX.md); this file is the sequence.

## Done (2026-12-18)

1. Audit, inventory, gaps, architecture (this folder).
2. The integration package: flags, identity and crosswalk, provenance, acreage, water demand, entitlements,
   the four adapters, the workspace, the exports, the store, the router.
3. The portal mount behind `ACRE_INTEGRATION`, and the `/property` page.
4. The Martin pilot end to end, with the suite (64 checks) and the browser check (17 checks).

## Next, in order

1. **Oilfield water lens in the Water tab.** Read the lens the portal's oilfield presentation uses, at the
   tract's point, as its own section beside the Readiness Water component. Depends on nothing outside the repo.
2. **Outline from the cache.** Read the portal's outline cache when it holds the accounts' outline; otherwise keep
   the centroid and say so. Depends on an outline having been fetched by the portal elsewhere.
3. **Section 69, Block B, the second dossier.** Built from the links and inventory already held (account
   00600-00069-00100-000000; 640.0 legal against 650.5 drawn acres), then more tracts the same way toward
   twenty-five, with the mix the master plan asks for. Synthetic fixtures only where labelled.
4. **Mineral Desk component.** A flag-gated "Surface & Water" panel in Renovo's Mineral Desk that calls this API
   with a key. Depends on a running Renovo to test against.
5. **Records-desk access controls.** Plan and role checks on the existing records and archive routes, and
   withholding party names there for keys; with tests of their own. Touches existing behaviour, so it is a change
   of its own with its own review.
6. **Project search across both products.** Join Acre's plain-English search to researched properties, then to
   Renovo's tracts when it runs. Scoring stays unchanged and explainable.
7. **Monitoring.** Store a property's record dates and counts at save time; report only observed changes on a
   later read. No notification is sent during development.
8. **Deployment.** Production checklist, monitoring and sign-off; nothing is deployed without authorization.

## External dependencies

- A running Renovo (PostGIS 16/3.4, its database, schema 046 and 058, its loaders) — for every Renovo feature.
- Parcel outlines (TxGIO StratMap) — for the boundary, assembly and adjacency.
- The statewide parcel index — for statewide search and scale tests.
- Decisions on the archive's licence and on Renovo's exposure — for customer access.

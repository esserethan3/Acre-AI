# Architecture

The architecture is written once, in [04-architecture.md](04-architecture.md). In brief:

- `platform/integration/` is a package beside the portal. The portal mounts its router under
  `/api/v1/integration` and the `/property` page only when `ACRE_INTEGRATION` is on.
- Adapters read Acre's county records, overlays, Readiness Water component and document links; a client reaches
  Renovo over HTTP when `ACRE_INTEGRATION_RENOVO` is on and `RENOVO_API_URL` is set.
- A canonical property id, a crosswalk of matches with evidence and review, and a basis and availability on every
  figure tie the sources together without merging uncertain records.
- Six additive SQLite tables hold review decisions, saved properties, their monitoring snapshots, verification
  requests, and the public preview's events and demonstration requests; dropping them is the rollback.

Decisions behind this shape are in [DECISIONS.md](DECISIONS.md); the API is in [API_CONTRACTS.md](API_CONTRACTS.md).

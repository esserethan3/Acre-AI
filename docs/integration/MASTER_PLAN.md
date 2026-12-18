# Master plan

The goal: one land intelligence platform in which a customer describes a project, finds Texas land, and reads
surface, water, minerals and title together, with every figure's source and certainty shown, while Acre AI and
Renovo each keep working on their own. The first proof is a working Martin County integration; statewide comes
after.

Principles: [04-architecture.md](04-architecture.md). Rights: [DATA_RIGHTS.md](DATA_RIGHTS.md). Where things
stand day to day: [RESUME.md](RESUME.md) and [PROGRESS.md](PROGRESS.md). The work in brief:
[EXECUTIVE_SUMMARY.md](EXECUTIVE_SUMMARY.md).

## Checklist

Statuses: Not started · In progress · Implemented · Tested · Verified end to end · Blocked · Requires external
authorization · Requires additional data.

### Phase 0 — Baseline
- [x] Repository instructions read — Implemented
- [x] Git status recorded; branch cut from `main` at 5327d2ec with no uncommitted work — Implemented
- [x] Baseline tests: the repository's gate passed on `main` before the branch (pull request #303) — Tested
- [x] Environment limits identified ([01-system-audit.md](01-system-audit.md)) — Implemented

### Phase 1 — Architecture and identity
- [x] System audit, feature inventory, gap analysis — Implemented
- [x] Integration contracts ([API_CONTRACTS.md](API_CONTRACTS.md)) — Implemented
- [x] Canonical property model and crosswalk — Tested
- [x] Provenance and coverage model — Tested
- [x] Feature flags — Tested

### Phase 2 — First working integration
- [x] Adapters to Acre's records, overlays, water read and links — Tested
- [x] Renovo adapter (stand-in tested; Renovo not runnable here) — Tested
- [x] Martin County Abstract 346, unified property details — Verified end to end
- [x] Acreage reconciliation — Tested
- [x] First integrated report — Verified end to end
- [x] Surface & Water tab inside Renovo's Mineral Desk — Implemented (its router tested end to end against
  Acre's API; the page itself cannot run here)

### Phase 3 — Mapping and research
- [ ] Unified map with outlines and layers from both products — In progress (point, wells, laterals; outlines
  drawn when the portal has cached them)
- [ ] Mineral intelligence from Renovo — Blocked (Renovo cannot run here)
- [x] Ownership and title workflow for a researched property — Tested
- [x] Document relationships (lease and release, citations) — Verified end to end
- [x] Infrastructure near the tract, from the held statewide layers — Verified end to end (transmission,
  substations and pipelines — Requires additional data)
- [x] Oilfield water lens joined to the workspace — Verified end to end

### Phase 4 — Project intelligence
- [x] Project-based search and plain-English interpretation (Acre's parser, over the inventory) — Verified end
  to end; across Renovo's tracts — Blocked
- [x] Project-specific order, stated with each answer, with reasons per tract — Implemented
- [x] Water opportunity search (evidence only): by county, and around a property, a well or a point, sized to a
  demand, with the questions for the district, a driller and an engineer — Verified end to end
- [ ] Parcel assembly with integrated research — Requires additional data
- [x] Development feasibility and financial scenarios (the user's assumptions, low, base and high; formulas in
  the report) — Verified end to end

### Phase 5 — Customer workflows
- [x] Save a property to a project — Verified end to end
- [x] Watchlists and monitoring (a snapshot at save; only observed changes; nothing sent) — Verified end to end
- [x] Verification requests (a checklist item tracked from open to verified, with its source) — Verified end to end
- [x] Review decisions per workspace (collaboration) — Verified end to end
- [x] Property comparison: two to six side by side, each from its own workspace, no combined score — Verified end
  to end
- [x] Saved searches: the three searches kept, and checked again for the tracts entering or leaving their matches —
  Verified end to end
- [x] Acquisition pipeline: saved properties moved along the portal's own stages, each move kept, and each one's
  history — Verified end to end
- [x] Notification providers behind one interface: notices only from observed changes, each once, kept in the
  outbox (Verified end to end); a signed webhook that sends only when switched live (Tested on this machine)
- [x] Professional exports (Markdown, HTML, PDF, CSV, GeoJSON, KML, Excel) — Verified end to end
- [x] Product entitlements for the integration's routes — Tested

### Phase 6 — Product experience
- [x] Texas Land Desk property workspace page — Verified end to end
- [x] Renovo navigation integration: the Mineral Desk's tab, Renovo's tracts listed in Acre's Minerals tab, and
  links both ways — Tested (against a stand-in Renovo; not run against a running one)
- [x] Public preview, its analytics, and website components to embed ([EMBED.md](EMBED.md); Renovo's homepage
  source is not in the import) — Verified end to end on the portal's own `/preview` page
- [x] Coverage explorer (254 counties, seven kinds, each county's parts) — Verified end to end
- [x] Martin County demonstration — Verified end to end

### Phase 7 — Pilot and validation
- [x] Expand to 25 Martin County tracts (chosen by rule; account properties without a dossier) — Verified end
  to end
- [ ] Regression runs of both products — In progress (Acre's gate; Renovo has no tests and no database here)
- [ ] Performance tests at statewide scale — Requires additional data (the routes' times on the Martin data
  are measured: `platform/integration/timing.py`, [TEST_RESULTS.md](TEST_RESULTS.md))
- [ ] Security controls on existing records routes — In progress (the three write routes need a writer —
  Tested; plan checks and party names for keys — Not started)

### Phase 8 — Deployment readiness
- [x] Environment configuration and local instructions ([DEPLOYMENT.md](DEPLOYMENT.md)) — Implemented
- [x] Migration and rollback procedure — Tested
- [ ] Operational monitoring and production checklist sign-off — Requires external authorization

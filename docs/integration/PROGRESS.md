# Progress

A dated log of milestones, newest first. Statuses per feature are in [FEATURE_MATRIX.md](FEATURE_MATRIX.md).

## 2026-12-18 — the first working integration (Phases 0–2)

- Branch `feature/renovo-acre-integration` cut from `main` at 5327d2ec, at Ethan's request.
- Audit of Acre, Renovo and the Martin County records, verified against code and data
  ([01-system-audit.md](01-system-audit.md)); feature inventory, gap analysis, architecture and roadmap written.
- `platform/integration/` built: flags, identity and crosswalk, provenance, acreage, water demand,
  entitlements, adapters (county records, land overlays and the Readiness Water read, document links, Renovo
  over HTTP), the twelve-tab workspace, exports, two additive tables, and the router.
- The portal mounts the integration and the `/property` page only with `ACRE_INTEGRATION` on; with it off the
  portal answers as before (checked by starting it both ways).
- The Martin County pilot (Section 70, Block B, Abstract 346) works end to end in a browser: search, open, the
  tabs, the unresolved 630-acre requirement, the lease and its release, a review decision, saving to a project,
  the exports. Fourteen of the twenty steps are verified end to end or tested; the boundary needs an outline;
  surface constraints are partial ([MARTIN_PILOT.md](MARTIN_PILOT.md)).
- Found by looking at the page: five of the pilot's eighteen wells are placed differently by the Commission's map
  and by their drilling permits. They are now shown as disputed, listed as risks and put on the checklist,
  rather than drawn as on the tract.
- Found by the browser check: an account search answered "exact, high" while the property's crosswalk held the
  same account at "overlap, low, in review". The search now answers with the crosswalk's own reading.
- The review queue now reads only the crosswalk (not every workspace), can be asked for one property, and says
  who decided a match and when.
- Tests: integration suite 64 of 64; type check clean; browser check 17 of 17
  ([TEST_RESULTS.md](TEST_RESULTS.md)). The integration suite is in `platform/checks.sh`, and the package is in
  the type check's scope.

## Next

See [RESUME.md](RESUME.md), "Next steps, in order".

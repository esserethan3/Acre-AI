# Progress

## 2026-12-20

- 05:25 UTC. Brief received. Branch `feature/renovo-subsurface` cut from the integration's 84583324. Audit
  (REPOSITORY_AUDIT.md): the wells store, the dossier, the drillers' reports and the raw Commission downloads are
  held; no survey stations anywhere; completion packets barred to automated retrieval.
- DrillResults' public pages read as a functional reference only (camera, layers, sections, inspector, timeline,
  stories, share links); nothing copied.
- Phase 1: units, minimum curvature (matches wellpathpy to 3e-12 ft on 300 random surveys), the local frame, the four
  geometry classes, well ids, record-built paths with checks.
- The Commission's map service read for a 6-mile box round Section 70 (robots-checked): 56 survey polygons, 322
  drawn lines (194 with an API), 193 surface locations. Section 70's polygon: 639.6 acres.
- Phase 2: the scene builder, the API behind `ACRE_SUBSURFACE`, the 3D viewer (three.js 0.160, vendored), the
  inspector, layers, filters, colouring, timeline, sections, measurement, stories, reports and exports, the property
  page's "Explore underground".
- Record errors caught rather than drawn: an impossible FracFocus TVD, a mistyped elevation, two TVD records 300 ft
  or more apart, a depth below the deepest mapped top.
- A name leak caught by the suite and closed: the dossier's P-16 record lists leases by name; only its acres are read.
- Findings for the record: eight 2023 horizontals under Section 70 missing from the dossier's Commission list; two
  the list puts on the tract pass nowhere under it.
- Tests: the suite 78 of 78; pyright 0 errors; the browser check 32 of 32 with screenshots.

## Next

See MASTER_PLAN.md, "Next, in order".

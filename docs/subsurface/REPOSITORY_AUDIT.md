# Repository audit for Renovo Subsurface

Written 2026-12-20 (UTC) before the first change, on branch `feature/renovo-subsurface`, cut from
`feature/renovo-acre-integration` at 84583324 (the integration's last commit). The working tree was clean.

## What the repository already had

Each need, what exists for it, and its state:

- **Well identity.** API numbers in every store; `platform/integration/identity.py` (property ids, crosswalk).
  State: operational.
- **Well locations.** `data/oil/wells/<county>.json.gz` (`platform/bulk/build_oil_wells.py`): surface and
  bottom-hole positions for 1.2 million bores. State: operational.
- **Depths, completions.** The same store: total depth, perforated interval, casing, liners, plug-back, elevation,
  filing dates. State: operational.
- **Formation tops.** The same store, `forms`: the operator's formation record on each completion filing. State:
  operational, unread before now.
- **Directional surveys.** The store says whether a survey or an inclination report is on file (`dir_survey`,
  `w12`); no stations. State: stations not held.
- **Horizontal laterals.** Renovo's `well_lateral_path` (`renovo/load/load_laterals.py`,
  `schema/026_lateral_allocation.sql`). State: needs Renovo's PostGIS, not on this machine.
- **Production.** The store's per-bore summaries on their reporting basis; Renovo's `production_pdq` (schema 024,
  025). State: summaries operational; monthly needs the raw dump.
- **Permits.** The store's horizontal permits (DAF318); Renovo's `permit`, `permit_pad` (schema 033, 036). State:
  store operational; Renovo's needs PostGIS.
- **Lateral allocation.** Renovo's footage split by tract (schema 026b, 028). State: needs PostGIS.
- **Completions water.** The store's FracFocus job per bore (water, proppant, fluid, TVD). State: operational.
- **Water wells.** `data/water/sdr_tech/<County>.json.gz` (TWDB drillers' reports: depth, screens, levels, tests).
  State: operational.
- **Property.** The Martin dossier (`data/records/martin/dossiers/sec70-blk-b`): scope, accounts, the Commission's
  export. State: operational, read only.
- **Property outline.** The portal's outline cache (TxGIO StratMap), `cad_local/outlines`. State: none cached on
  this machine.
- **Map.** MapLibre in the portal (`platform/app/vendor`). State: operational.
- **3D.** None. State: built here.
- **Portal.** FastAPI (`platform/portal/app.py`), same-origin scripts only, sessions and bearer keys. State:
  operational.
- **Integration.** `platform/integration` behind `ACRE_INTEGRATION`, the `/property` workspace page. State:
  operational on its branch.

Raw downloads present on this machine (git-ignored, under `data/water/raw`): the Commission's Full Wellbore file
(`rrc_wellbore/dbf900.txt.gz`, 388 MB) and its Production Data Query dump (`rrc_pdq/PDQ_DSV.zip`, 3.7 GB).

## Findings that shaped the work

1. **No survey stations are held anywhere.** The Commission files directional surveys inside completion packets on
   `webapps.rrc.texas.gov`, whose robots.txt bars automated retrieval (`platform/portal/landrecords.py` records it).
   So no well can be class A here; the viewer and the engine support class A and say plainly that none is held.
2. **The records do fix an approximate path.** For a horizontal, the surface location, the bottom-hole spot, a true
   vertical depth (FracFocus, or the Full Wellbore file's total depth), the first perforation's measured depth and
   the deepest casing shoe are enough to construct one build curve and a lateral, and to check the construction
   against the records it did not use (within 1 to 3 per cent on Section 70's wells).
3. **Operator formation tops are a real, unused source.** Within 4 miles of Section 70, 365 wells' filings give
   1,501 tops the crosswalk reads (24 names unread); surfaces from them cross-validate to 17 to 57 ft.
4. **The records have errors that must be caught, not drawn.** A FracFocus TVD of 11,000 ft on a well whose first
   perforation is at 8,924 ft measured depth; an elevation filed as 247 ft KB in country 2,700 ft above sea level.
5. **The dossier's Commission list is stale.** Eight producing horizontals completed in 2023 pass about 5,340 ft
   under Section 70 on both the wells store and the Commission's own drawn lines; the dossier (read 2026-10-16)
   does not name them. Two horizontals it lists as on the tract pass nowhere under it.
6. **Renovo cannot run here** (no PostGIS; integration finding). Nothing in this work depends on it; its laterals,
   allocations and permit pads are the same Commission records the store already reads.
7. **Names.** The store keeps no operator, lease or well name or number; the dossier's export does (in git). The
   subsurface module reads only identifiers and numbers from it, and a suite check proves no name reaches a scene.
   The Martin dossier's P-16 record lists the leases of the wells it carries by name; only its acres are read.
8. **One appraisal account is missing from the parcel inventory** (`00600-00070-00100-000006`): the four accounts
   share one drawn polygon of 638.1 acres; their roll acres total 625.0; the survey drawing holds 639.6.

## Reused, not duplicated

`platform/integration` (property ids, the dossier adapter, the outline adapter), `platform/bulk/robotsrule.py`
(every fetch), `platform/oil` stores as built, the portal's sessions and page serving, the vendored fonts.

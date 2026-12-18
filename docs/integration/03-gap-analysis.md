# 03 — Gap analysis

What the master prompt asks for against what exists, and what closing each gap needs. "Here" is this machine.

| Area | Gap | What closes it |
|---|---|---|
| Identity | No crosswalk in either product | Built: `identity.py` and the workspace crosswalk |
| Identity | Acre's index has no FIPS, no polygon | County FIPS from the dossier; outlines from TxGIO |
| Boundary | No tract outline held here | Read the portal's outline cache when present |
| Renovo | Cannot run here | PostGIS, psycopg, schema 046 and 058, its loaders |
| Renovo | No auth, personal data served | Put Renovo behind auth before any shared use |
| Renovo UI | No Surface & Water tab in the Mineral Desk | A flag-gated component calling this API |
| Water | Oilfield lens not joined to the workspace | Read the lens at the tract's point |
| Water | No water opportunity search | A search over districts, aquifers and wells |
| Minerals | Production, HBP, opportunity need Renovo | A running Renovo API |
| Title | The dossier's register is a snapshot | Rebuild from the clerk instruments file |
| Title | 4 instruments not located; 57 open citations | Read the volumes the archive holds |
| Title | No human review of any reading | A person's review, recorded per instrument |
| Assembly | Needs StratMap polygons | Outline fetches or a held outline store |
| Financial | No cost data for this tract | User-supplied assumptions only |
| Monitoring | No change feed for the dossier | Compare later reads; notify only on change |
| Access | Records routes ungated; some writes unchecked | Plan and role checks on those routes |
| Pilot | One dossier, not 25 | Build dossiers from links already held |
| Scale | Statewide index not here | Test against the index where it is held |

## Notes on the larger gaps

**Renovo cannot run here.** Two schema files and the loader scripts were never imported, the database is not
held, and the machine has no PostGIS server. The adapter, its failure behaviour and name stripping are tested
against a stand-in server; nothing is claimed about Renovo's own answers.

**The boundary.** The workspace shows the parcel inventory's centroid of the accounts' shared outline and says
that the outline itself is not held. The portal can fetch outlines per site from TxGIO; doing so from here is not
allowed by this machine's network rules, so the safe interface is to read an outline cache when one exists.

**Twenty-five tracts.** Only one research dossier exists. The links hold document-to-account rows for 446
Martin accounts (432 corroborated, 78 with at least 100 documents), and the inventory holds 459 Martin
accounts. A second dossier for Section 69, Block B (account 00600-00069-00100-000000) can be built from those
without inventing anything; the rest follow the same way, and synthetic fixtures, if used, are labelled.

**Security in Acre.** The records desk routes serve the clerk index's party names to any signed-in user and to
bearer keys. The integration does not widen that: its own answers withhold names, and its document links lead
to the records desk the same user can already open. Closing the finding means plan and role checks on those
routes, which touches suites this work keeps untouched; it is planned as its own change. The role checks on the
three write routes were added on this branch (2026-12-18), tested from the integration suite; the plan checks
and the party names for keys remain for that change.

## Where each gap stands at the end of the work (2026-12-18)

- **Identity:** the crosswalk — Tested; county FIPS from the dossier — Tested; outlines — Requires additional
  data.
- **Boundary:** the outline cache reader — Tested; no outline is cached here — Requires additional data.
- **Renovo:** cannot run here — Blocked; authentication — Requires external authorization.
- **Renovo UI:** the Surface & Water tab — Implemented (its router tested against Acre's API; the page not run).
- **Water:** the oilfield lens in the workspace, the water evidence search and the supply search near a place —
  Verified end to end.
- **Minerals:** production, held by production and opportunity — Blocked (Renovo).
- **Title:** the register shown as of both dates — Verified end to end; a rebuilt register — Not started; the four
  instruments and open citations — Blocked (the volumes are unread and OCR was declined); a person's review —
  Not started (tracked as a checklist item).
- **Assembly:** Requires additional data (outlines).
- **Financial:** the user's own scenarios, formulas shown — Verified end to end.
- **Monitoring:** snapshots and observed changes, nothing sent — Verified end to end.
- **Access:** the write routes — Tested; plan checks and party names for keys — Not started.
- **Pilot:** 25 tracts by rule, 24 as account properties — Verified end to end; their dossiers — In progress.
- **Scale:** Requires additional data (the statewide index).

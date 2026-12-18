# Decisions

Each decision, the reason for it, and what would change it. Newest last.

**D-01 · A layer beside the products, not a merger (2026-12-18).** The integration is a package,
`platform/integration/`, that the portal mounts; Renovo is reached over HTTP. *Why:* the master plan requires both
products to stay independently operable, and Renovo cannot run here. Importing Renovo's code would tie the portal
to psycopg and PostGIS. *Revisit:* never for the portal's core; a shared service could come later.

**D-02 · One flag mounts everything (2026-12-18).** `ACRE_INTEGRATION` off means no route, no table, no page.
*Why:* an integration that can be switched off without a trace cannot break the portal. A suite check starts the
portal both ways and counts the routes.

**D-03 · Party names are withheld everywhere (2026-12-18).** *Why:* the repository's rule, Acre's API promise,
and the master plan's rule on restricted personal information. A flag and an entitlement are reserved so a
licensed, audited use could be added deliberately; neither is on.

**D-04 · A canonical id from the survey unit (2026-12-18).** `tx:<fips>:a<abstract>:b<block>:s<section>`.
*Why:* in West Texas the survey unit is how deeds, leases, permits and the Commission describe land, and it is
stable when appraisal accounts are split, merged or renumbered. Account-only properties fall back to
`tx:<fips>:cad:<account>`.

**D-05 · Never merge on overlap (2026-12-18).** Matches carry method, confidence, evidence and conflicts; a
conflict lowers confidence; people decide, per workspace. *Why:* geographic overlap is not legal correspondence,
and the pilot itself has accounts whose legal descriptions do not name the section.

**D-06 · Keep both dates of a snapshot (2026-12-18).** The register as of 2026-10-16 and the reconciliation as
of 2026-10-21 are shown side by side. *Why:* the master plan asks for the historical snapshot to be kept and
for updated findings to be told apart from it.

**D-07 · A requirement is unresolved when the measures disagree (2026-12-18).** *Why:* the pilot's mapped
acreage (638.1) meets 630 and its roll acreage (625.0) does not; calling it a match would be a claim the records
do not support.

**D-08 · Two additive tables in the portal's database (2026-12-18).** *Why:* the portal is one SQLite file; new
tables with a one-line rollback alter nothing that exists. A separate database would need its own backups.

**D-09 · Entitlements by plan, in the integration only (2026-12-18).** *Why:* the portal shows plans but never
enforced them; enforcing them on existing routes would change behaviour the untouched suites hold. The
integration's routes check features; the existing routes are a separate, planned change.

**D-10 · Cache the workspace as a string (2026-12-18).** *Why:* a restricted plan's answer was editing the cached
object for everyone; caching JSON text and returning a fresh copy makes that impossible.

**D-11 · Place a well by two sources (2026-12-18).** *Why:* the Commission's map and the drilling permit
disagree for five of the pilot's eighteen wells. Drawing them as "on the tract" on one source's word would be a
claim; they are shown as disputed and put on the checklist.

**D-12 · An account search says what the crosswalk says (2026-12-18).** *Why:* a search answer of "exact, high"
for an account the crosswalk holds at "overlap, low, in review" would contradict the property page.

**D-13 · No OCR, no new dependency (2026-12-18).** *Why:* installing an OCR engine was declined for this machine,
and the master plan asks for no unnecessary dependencies. The integration uses only what the portal already has.

# Feature matrix

Statuses: Not started · In progress · Implemented · Tested · Verified end to end · Blocked · Requires external
authorization · Requires additional data. A feature is never marked done because a file or route exists.
Updated 2026-12-18.

## Foundation

| Feature | Status | Evidence or reason |
|---|---|---|
| Feature flags (integration, Renovo, party names) | Tested | suite: flags; mount off and on |
| Portal unchanged with the flag off | Tested | suite starts the portal both ways |
| Canonical property id and normalisation | Tested | suite: identity |
| Identity crosswalk with evidence and review | Verified end to end | browser: confirm a match |
| Provenance bases and availability | Tested | suite: provenance |
| Acreage reconciliation without double counting | Tested | suite: acreage and pilot |
| Water demand in every unit | Tested | suite: water demand |
| Additive tables and rollback | Tested | suite: tables appear only with the flag |
| Entitlements by plan | Tested | suite: restricted tabs, 403 for a missing feature |
| Correlation ids, request validation | Tested | suite: API |

## Integration with Renovo

| Feature | Status | Evidence or reason |
|---|---|---|
| Renovo HTTP client (timeouts, retry, breaker) | Tested | suite against a stand-in server |
| Name stripping of Renovo answers | Tested | suite against a stand-in server |
| Renovo tract lookup by survey unit | Tested | stand-in only; Renovo cannot run here |
| Renovo's tracts listed in the Minerals tab | Tested | suite; seen in a browser with a stand-in Renovo |
| Links between the products, both ways | Tested | suite; Renovo's own page not run here |
| Renovo sections in the Minerals tab | Blocked | needs a running Renovo (PostGIS, schema 046/058) |
| Renovo's /api/acre router (server-side key) | Tested | suite: against Acre's API over HTTP |
| Surface & Water tab inside the Mineral Desk | Implemented | the page cannot run here (Renovo needs PostGIS) |
| Public preview: check, find, demonstration, coverage, request | Verified end to end | preview_check.js; suite |
| Website components to embed ([EMBED.md](EMBED.md)) | Implemented | Renovo's homepage source is not in the import |
| Preview analytics: search completion, qualified requests | Verified end to end | browser, signed in as the operator |

## The property workspace

| Feature | Status | Evidence or reason |
|---|---|---|
| Search by survey unit or account (dossiers, then the inventory) | Verified end to end | browser and suite |
| Twelve-tab property page | Verified end to end | browser: every tab renders |
| Map: point, wells, laterals, legend | Verified end to end | browser (basemap tiles blocked in tests) |
| Tract outline from the portal's cache | Tested | suite: a synthetic cached outline; none cached here |
| Tract outline on this machine | Requires additional data | no outline is cached here; never fetched |
| Surface constraints at the point | In progress | overlays only; live layers not joined |
| Readiness Water component | Verified end to end | browser: Water tab |
| Oilfield water lens in the Water tab | Verified end to end | browser: three parts, apart from the score |
| Wells with placement by two sources | Verified end to end | browser: five disputed, none "on" |
| Recorded instruments, then and now | Verified end to end | browser: Title tab |
| Lease-to-release relationship | Verified end to end | browser: 1948 and 1958 |
| Open documents (records desk link) | Verified end to end | team access; customer use needs the licence |
| Unresolved citations, search limits | Tested | suite |
| Ownership with owners withheld | Tested | suite: no party name reaches any answer |
| Infrastructure near the tract, from the held layers | Verified end to end | browser: the Infrastructure tab |
| Transmission, substations and pipelines | Requires additional data | in the statewide parcel index, not held |
| Parcel assembly in the workspace | Requires additional data | StratMap outlines |
| Financial: reported value, and the user's scenarios | Verified end to end | no cost or price is supplied here |
| Due diligence checklist | Verified end to end | browser: the Risks tab's table, an item tracked |
| Save to a project | Verified end to end | browser |
| Exports: Markdown, HTML, PDF, CSV, GeoJSON, KML, Excel | Verified end to end | browser and suite |
| Phone-width layout | Verified end to end | browser at 400 px |

## Larger features

| Feature | Status | Evidence or reason |
|---|---|---|
| Project search in a sentence (Acre's parser) over the inventory | Verified end to end | browser and suite |
| Project search across Renovo's tracts | Blocked | needs a running Renovo |
| Project-specific order with reasons | Implemented | a stated order, no score; scoring unchanged |
| Water evidence search (facts at each tract's point) | Verified end to end | browser and suite |
| Water supply search near a property, a well or a point | Verified end to end | browser and suite |
| Parcel assembly with integrated research | Not started | needs outlines |
| Feasibility: low, base and high scenarios, formulas shown | Verified end to end | browser; suite worked by hand |
| Monitoring of saved properties | Verified end to end | browser: Activity tab; suite: observed changes only |
| Verification requests: checklist items tracked to verified | Verified end to end | browser and suite |
| Coverage explorer: 254 counties, seven kinds each | Verified end to end | browser: the table, Martin's parts |
| 25-tract Martin pilot, chosen by rule | Verified end to end | browser: the list; suite: manifest = rules |
| Properties side by side (two to six), no combined score | Verified end to end | browser and suite |
| Saved searches: kept, checked again for tracts entering or leaving | Verified end to end | browser and suite |
| Saved properties in a pipeline of the portal's stages, with a history | Verified end to end | browser and suite |
| Notices from observed changes, kept in the workspace's outbox | Verified end to end | browser and suite |
| Webhook notification provider, sending only when switched live | Tested | suite: a stand-in on this machine |
| Properties by appraisal account (no dossier) | Verified end to end | browser: Section 69's account |
| Records-desk write routes need a writer | Tested | suite: a read-only key gets 403; pricing stays a read |
| Records-desk plan checks and party names for keys | Not started | changes what customers see; its own change |
| Route timings on this machine | Tested | `timing.py`: first answers up to 17.7 s, repeats in milliseconds |
| Production deployment | Requires external authorization | nothing deployed |

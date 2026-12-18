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

**D-08 · Additive tables in the portal's database (2026-12-18).** *Why:* the portal is one SQLite file; new
tables with a one-line rollback alter nothing that exists. A separate database would need its own backups.
Monitoring added a third table (D-24).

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

**D-14 · The oilfield lens on its own route (2026-12-18).** The lens takes about twenty seconds the first time;
the workspace takes about eight. *Why:* the page should open at once and read the lens when its tab opens, and
the CSV and the places file need not wait for it. The written reports carry it.

**D-15 · The lens reads the record the index would hold (2026-12-18).** It is handed the tract's point, county
and groundwater-district stamp, the stamp made by the same function the statewide index uses. *Why:* the lens then
reads here exactly as it reads in the portal's oilfield presentation, with no second engine.

**D-16 · Read outlines only from the portal's cache (2026-12-18).** *Why:* the portal already fetches and caches
an outline, without its owner fields, when a site page opens; the integration fetching on its own would be a
second fetcher outside the network rules this machine keeps. Where none is cached, the workspace says so.

**D-17 · Any inventory account is a property (2026-12-18).** `tx:<fips>:cad:<account>`, with the accounts on its
outline. *Why:* most land has no research dossier, and the inventory, the overlays, the wells and the archive's
links say a good deal without one. The workspace says plainly what a dossier would add, and claims no survey unit.

**D-18 · Use only corroborated and candidate links (2026-12-18).** Links on names alone, on the survey alone, or in
conflict are counted and shown as counts, never used. *Why:* a name match is not land, and a survey match alone
does not place a document on the account's part of the survey.

**D-19 · Choose the pilot by rule, and keep the rule's answer in the repository (2026-12-18).** *Why:* a pilot
picked by hand cannot be checked; one picked by written rules from the records can, and the suite holds the file
to what the rules give today.

**D-20 · The project search has no score of its own (2026-12-18).** It holds each outline to the requirement by
both measures, returns the met and the unresolved, and orders them by a rule it states with every answer. *Why:*
the master plan asks that scoring stay explainable and that existing scoring not change silently; a new composite
score would be neither. The Readiness Water component is shown beside the order, never folded into it.

**D-21 · The water search returns facts, not opportunities (2026-12-18).** *Why:* what the records hold at a point
(a district and its rules as read, aquifers, a brackish study) is evidence; calling a tract a water opportunity
would be a claim about availability the records cannot make. The answer says what it is not.

**D-22 · Renovo reaches Acre from its server, with a key (2026-12-18).** The Mineral Desk asks Renovo's own
`/api/acre` routes, which call Acre's integration API with `ACRE_API_KEY`. *Why:* a key in a browser page is a key
anyone can read; on the server it is Renovo's, and Acre's plans and the key's role still decide what it may read.

**D-23 · A tract matches only within its county (2026-12-18).** Acre's search takes the tract's county FIPS.
*Why:* survey abstract, block and section numbers repeat from county to county; without the county a Martin
section could answer for a Midland one.

**D-24 · Monitoring reports what two reads observed, and sends nothing (2026-12-18).** Saving a property keeps a
snapshot of its record facts; a check reads the property again and lists each fact that differs, before and now;
a person acknowledges, which takes a new snapshot. *Why:* the master plan allows change notices only from
observed changes and no real notification during development. A count or a date that moved is observed; a
claim that something "may have changed" is not, so none is made. A snapshot holds no party's name, and removing
a saved property removes its snapshots (SQLite would give its id to the next saved row).

**D-25 · A viewer reads the records desk and never writes it (2026-12-18).** Saving a records search, setting a
note and keeping a copy request now need an admin or analyst, by the portal's own `require`; pricing a copy
request without keeping it stays a read. *Why:* the audit found a read-only key could write there, which the
portal's roles say it may not. This changes no answer a writer gets. The plan checks and withholding party names
from keys would change what existing customers see, so they wait for a change of their own.

**D-26 · Coverage is counted, kind by kind, from what this machine holds (2026-12-18).** Each of the seven kinds
the master plan names has its own status, made from parts that are each counted from a store, with the store's
date. *Why:* "verifying actual dataset coverage" means a count from the data, not a list of what the platform
could hold; one status for a county would hide that, say, its water evidence is rich while its clerk index is
absent. A zero is an absence of records here, never a finding about the land or its water.

**D-27 · The public preview shows what is held, not the reading (2026-12-18).** Without a sign-in a visitor learns
whether a tract is held, what is held for it as counts, dates and public names, and how many tracts a project
meets; the one tract read in full is the Martin pilot tract, as a demonstration. *Why:* the master plan asks for a
preview that demonstrates the platform "without exposing restricted records or paid functionality"; the reading
of a tract (its acreage verdict, its documents) is what a plan pays for, and parties are never shown.

**D-28 · The preview's analytics keep no personal data (2026-12-18).** Searches are counted with their kind, time,
county, outcome and a random token the visitor's browser makes; no address, agent or name is stored, and the
rate limit's addresses live in memory only. *Why:* completion and conversion need a session, not a person.

**D-29 · Demonstration requests belong to one operator workspace, and nothing is sent (2026-12-18).**
`ACRE_PREVIEW_WORKSPACE` names it; without it requests are refused. *Why:* the portal has no staff role, and a
request kept in any customer's workspace would hand one customer another's leads; and no real notification may be
sent during development.

**D-30 · A component to embed, since Renovo's homepage source is not here (2026-12-18).** *Why:* the master plan's
section 20 asks for flagged changes to the homepage if its source is available, and otherwise for a reusable
component; `renovo/web/index.html` is Renovo's analyst map, not the homepage. Nothing was published.

**D-31 · Feasibility runs on the user's figures, with its formulas shown (2026-12-18).** Every money input is
entered per scenario; the tract supplies its acreage by each measure and the stated water demand; a figure
without its inputs is left empty with what it needs. *Why:* the master plan forbids fabricated construction costs
and market prices and asks for formulas in the exports. Acre's own lot model (`landfinance.py`) was not joined:
its asking-price bands are for residential lots in thirteen Hill Country and Central Texas counties, none of them
Martin, and would read as evidence for an industrial project they do not describe.

**D-32 · Infrastructure is measured from the held layers, as straight lines from the tract's point
(2026-12-18).** *Why:* the portal already holds statewide copies of TxDOT's roads and counts, rail, airports,
freight terminals, wind and solar projects, dams and restricted bridges, with their dates, so "read live per site"
undersold what this machine can say. The outline is not held, so distances run from the point; a road's presence
is not access, and a territory is not service. Transmission, substations and pipelines stay "not held".

**D-33 · Verification requests are tracked here and sent nowhere (2026-12-18).** A checklist item moves open →
requested → received → verified, one step at a time, and is verified only with the source of its answer. *Why:*
Acre's own request and research flow reads the statewide parcel index, which is not on this machine, so it could
not be joined and tested here; and nothing real may be sent during development. The states match the research
flow's, so the two can be joined where the index is held.

**D-34 · A link to the other product opens its own reading; it merges nothing (2026-12-18).** Acre's Minerals
tab lists Renovo's tracts for the survey unit, as Renovo reports them, and gives an "Open in Renovo" link only to
a tract whose every label agrees; Renovo's Surface & Water tab already links to Acre's property. *Why:* the master
plan's navigation between the products, without letting a link stand for a match (D-05). The link uses
`RENOVO_WEB_URL`, an http or https address of its own, since `RENOVO_API_URL` is a server's private address.

**D-35 · The supply search sorts on evidence it can state, and asks rather than answers (2026-12-18).** Tracts
within a radius of a place are ordered by what is mapped under them (a major aquifer, a minor one only, neither)
and then by distance, with Acre's Readiness Water component shown beside the order, not folded into it. The
supporting well evidence is the oilfield lens's own supply facts, read again for each tract rather than from the
raw registers, which name people. Each tract carries questions for the district, a driller and an engineer, sized
to the demand. *Why:* the master plan's water opportunity search, without a new score, a duplicated reader or a
claim that water is there. The radius stops at 25 miles: a wider one reads too many counties' tracts for an answer
someone waits on.

**D-36 · The other formats come from the same report, with the portal's own tools (2026-12-18).** The PDF is the
printable HTML printed by the headless browser the portal already prints its shared reports with, handed to the
integration through `bind()`; the workbook uses openpyxl, which the portal's exports already use, and keeps their
rule that no cell starts a formula; the KML is the places file's features, with the same notes. *Why:* the master
plan's professional formats, without a new dependency or a second source of figures. The printable HTML now
renders the Markdown's emphasis, which the PDF showed as raw asterisks.

**D-37 · A comparison sets facts side by side and ranks nothing (2026-12-18).** Each column is the property's own
workspace, read with the asking workspace's review decisions and plan, in the order the properties were picked;
each row names its basis; no total, rank or score is added. *Why:* the master plan's property comparisons, without
a new score that would mix unrelated measures (its rule for the scoring engine), and with the restrictions of the
plan kept.

**D-38 · A kept search is held to all its matches (2026-12-18).** A check compares every tract the search matches
(met or unresolved, inside the radius, or through the filters) with those it matched when last acknowledged, not
the first page it shows, so no tract is said to have entered or left because another moved ahead of it in the
order; its times are when the search ran. *Why:* the master plan's saved searches, and its rules that a change is
reported only when observed and that refresh dates stay apart from event dates.

**D-39 · A saved property's pipeline is the portal's own (2026-12-18).** The stages are those of the portal's site
pipeline, held equal to them by the suite; rejecting or closing needs a reason, as in the portal; each move is kept
with its time, its reason and the member's id. A history is built from the workspace's own rows (the saved row,
its snapshots, its moves) and names no one: an entry is the caller's own or another member's. *Why:* the master
plan's saved properties, acquisition pipelines and project history, in one vocabulary across both products, and
without reading the portal's people or showing a name.

**D-40 · Notices: always the outbox, a webhook only when live (2026-12-18).** A check of the saved items makes a
notice only of a change two reads observed (a saved property's record facts against its snapshot, or the tracts a
kept search matches against those acknowledged), and of each change once. Every notice is kept in the
workspace's outbox; the configured provider decides what leaves the machine. The outbox provider sends nothing;
the webhook provider posts signed JSON only while `ACRE_INTEGRATION_NOTIFY_LIVE` is on, which needs the operator's
authorization, and otherwise records what it would have sent. No check runs by itself: a person asks, or a
scheduler set up later. *Why:* the master plan's notification providers behind configurable interfaces, its rule
that notices come only from observed changes, and no real external notification during development.


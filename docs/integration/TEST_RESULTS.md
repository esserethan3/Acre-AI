# Test results

Every result here was produced by running the command named, on this machine, on the date given. Nothing is
recorded as passing that was not run. Newest first.

## 2026-12-18 — seventeenth milestone: notification providers

**Integration suite** — **121 passed, 0 failed**. New checks: a check with nothing observed makes no
notice; with the saved tract's snapshot and a kept search's matches altered by hand, one notice each, kept in the
outbox and sent nowhere, and a second check makes none (both noticed before); a viewer may read notices but not
check, and another workspace sees none; no party name in any notice; with the webhook provider set and its live
switch off, a further change is recorded as not sent; with the switch on, the next is posted once to a stand-in
on this machine, signed with the key set (the signature checked); a notice marked read by an analyst alone; the
portal's database gains nine tables.

**Property browser check** — **36 passed, 0 failed**. New check: Notices, then a check of the saved
items with nothing changed: no notice made, and the provider is the outbox.

## 2026-12-18 — the gate for the pipeline milestone

`sh platform/checks.sh --pyright` on cbbf4abc (the pipeline, 7f794382, and the summary's refresh),
17:09:58–17:25:49Z (15.9 min): **all checks passed**; the integration suite inside it 119 of 119; Pyright 1.1.408
over 835 files, 798 held clean, 37 on the pending list; the six FAIL lines are the delinquency suite's own negative
examples. Pushed 17:25:51Z.

## 2026-12-18 — sixteenth milestone: a pipeline and a history for saved properties

**Integration suite** — **119 passed, 0 failed**. New checks: the saved pilot tract moved along the
portal's own stages, which the suite reads from `platform/portal/db.py`; an unknown stage, rejecting or closing
without a reason, the stage it is at, a viewer and another workspace refused (422, 422, 409, 403, 404); moved to
viewed and then closed, each with its reason; its history the two moves, the snapshot and the save, newest first,
another member's to a viewer; and a removed saved property taking its moves with it, so a later one given its id
starts at identified; the portal's database gains eight tables.

**Property browser check** — **35 passed, 0 failed**. New checks: the saved tract moved to viewed
from its Activity tab with a reason, its history keeping the move as the user's own; the saved properties listed
by stage, the tract under viewed.

## 2026-12-18 — the gate for the saved-searches milestone

`sh platform/checks.sh --pyright` on 62c39180 (the saved searches, 3bdf826d, and the summary's refresh),
16:47:42–17:03:24Z (15.7 min): **all checks passed**; the integration suite inside it 117 of 117; Pyright 1.1.408
over 835 files, 798 held clean, 37 on the pending list; the six FAIL lines are the delinquency suite's own negative
examples. Pushed 17:03:27Z.

## 2026-12-18 — fifteenth milestone: saved searches

**Integration suite** — **117 passed, 0 failed**. New checks: the project search for 600 to 700 acres
in Martin County kept with the 297 tracts it matches (met or unresolved), and checked again at once
none entered or left; a bad kind, parameter, name or search refused, as are a viewer, a plan without the search
and another workspace's project; with the kept matches altered by hand (the pilot tract taken out, a synthetic id
put in), exactly that tract entered and that id left, and after acknowledging nothing; the water evidence search
kept with its 79 tracts and the supply search with its 85 within 10 miles, as their routes
count them; a kept search removed by an analyst of its workspace alone, and once; the portal's database gains
seven tables.

**Property browser check** — **33 passed, 0 failed**. New checks: the water evidence search kept
from under its results, checked again from Saved searches (no tract entered or left), and removed.

## 2026-12-18 — the gate for the comparison milestone

`sh platform/checks.sh --pyright` on 76ca4d76 (the comparison, cb902619, and the summary's refresh),
16:23:20–16:38:52Z (15.5 min): **all checks passed**; the integration suite inside it 114 of 114; Pyright 1.1.408
over 835 files, 798 held clean, 37 on the pending list; the six FAIL lines are the delinquency suite's own negative
examples. Pushed 16:38:55Z.

## 2026-12-18 — fourteenth milestone: properties side by side

**Integration suite** — **114 passed, 0 failed**. New check: the pilot tract and Section 69's account
side by side with a 630-acre requirement, for a viewer: the columns in the order asked; 638.1 and 625.0 acres and
the unresolved requirement in the pilot's column; a dossier beside an account; 125 instruments beside 171 linked
documents; five disputed well placements beside "not known (no outline)"; no score anywhere; for a plan without
minerals, the wells row restricted in both columns; and `422` for one property, the same one twice and seven,
`404` for an unknown one.

**Property browser check** — **31 passed, 0 failed**. New check: two pilot tracts ticked and
compared, a row for each fact and a column for each tract.

## 2026-12-18 — the gate for the export-formats milestone

`sh platform/checks.sh --pyright` on 3b4a7227 (the export formats, 60480c39, and the summary's refresh),
15:57:12–16:13:26Z (16.2 min): **all checks passed**; the integration suite inside it 113 of 113; Pyright 1.1.408
over 834 files, 797 held clean, 37 on the pending list; the six FAIL lines are the delinquency suite's own negative
examples. Pushed 16:13:28Z.

## 2026-12-18 — thirteenth milestone: the report as PDF, an Excel workbook and KML

**Integration suite** — **113 passed, 0 failed**. New check: the places as KML, a placemark for each of
the GeoJSON's features; the workbook's five sheets for a demand without scenarios, its Instruments sheet the CSV's
rows, its Summary's 638.1 and 625.0 acres and the unresolved 630-acre requirement; the PDF printed by the browser
(`%PDF`); no party name in the KML or any cell; no cell that starts a formula; the printable report's emphasis
rendered; and `403` for all three for a plan without reports.

**Property browser check** — **30 passed, 0 failed**: the export loop now reads seven exports (the
workbook and the PDF by their first bytes).

## 2026-12-18 — the gate for the supply-search milestone

`sh platform/checks.sh --pyright` on f6b468fe (the supply search, e2726a97, and the summary's refresh),
15:29:27–15:47:38Z (18.2 min): **all checks passed**; the integration suite inside it 112 of 112; Pyright 1.1.408
over 834 files, 797 held clean, 37 on the pending list; the six FAIL lines are the delinquency suite's own negative
examples. Pushed 15:48:05Z.

## 2026-12-18 — twelfth milestone: a water supply search near a place

**Integration suite** — **112 passed, 0 failed**. New checks: around the pilot tract within 10 miles for
1 MGD over 90 days at 250 gpm a well, twelve of 85 tracts, in tier and then distance order, none farther than 10
miles and not the tract itself; the need sized (1,120.1 acre-feet a year, 276.2 in all, 694.4 gpm, 3 wells); the
lens's supply facts for the nearest ten and not the other two; questions for each, the district's naming the need;
the never-line; a viewer may read it. Around a Commission well by its API number; a 25-mile radius reaching more
than two counties; and `422` for a radius of 0 or 26 miles, two places at once, a bad API number, a point outside
Texas or half a point, `404` for an unknown well, `403` for a plan without advanced water.

**Property browser check** — **27 passed, 0 failed**. New check: the Water tab's form lists tracts to
investigate around the property, sized to the page's demand, with the questions. **Preview browser check** — **11
passed, 0 failed**.

**Timings** (the search module on this machine, the pilot's point): 10 miles 24.7 s first (the lens's first read)
and 3.3 s after; 25 miles 7.5 s; 50 miles 43.6 s (4,049 tracts in 15 counties), which is why the radius stops at 25.

## 2026-12-18 — the gate for the Renovo-tracts milestone and the summary's refresh

`sh platform/checks.sh --pyright` on 0190479b (Renovo's tracts in the Minerals tab, 46ee5cc8, and the summary's
refresh, 92f4eb69 and 0190479b), 14:49:21–15:06:05Z (16.7 min): **all checks passed**; the integration suite inside
it 110 of 110; Pyright 1.1.408 over 834 files, 797 held clean, 37 on the pending list; the six FAIL lines are the
delinquency suite's own negative examples. Pushed 15:06:07Z. A run begun on 92f4eb69 at 14:48:34Z was stopped by
hand in its first minute, to add 0190479b's wording fixes first; it finished nothing and pushed nothing.

## 2026-12-18 — eleventh milestone: Renovo's tracts in the Minerals tab

**Integration suite** — **110 passed, 0 failed**. New checks: `RENOVO_WEB_URL` is used only with the
Renovo adapter on and only as an http or https address; a Mineral Desk link only for a tract whose labels agree
(none for a conflict, an id that is not a whole number, or no address); and, with Renovo answering, the pilot's
Minerals tab lists both of the stand-in's tracts with the link on the agreeing one alone.

**Property browser check** — **26 passed, 0 failed** (Renovo not configured, as before).

**A look with a stand-in Renovo** — the portal run from a scratch copy of this change, pointed at a
stand-in Renovo with two synthetic tracts for A-346, Block B (Section 70, which agrees, and Section 71, which
differs), with `RENOVO_WEB_URL` set: the Minerals tab listed both, with "Open in Renovo" on Section 70 alone,
pointing at its Mineral Desk page, and no script error. Found by looking: the link's column was pushed past the
tab's edge; the link now sits under the tract's id. The preview's browser check on this code: 11 of 11.

## 2026-12-18 — the gate for the executive summary

`sh platform/checks.sh --pyright` on f0bae878 (the executive summary), 14:25:48–14:41:59Z (16.2 min): **all
checks passed**; the integration suite inside it 107 of 107; Pyright 1.1.408 over 834 files, 797 held clean, 37 on
the pending list; the six FAIL lines are the delinquency suite's own negative examples. Pushed 14:42:02Z.

## 2026-12-18 — the preview's browser check on the final code

`node platform/integration/preview_check.js` against a fresh portal on the code of d1b86e8a: **11 passed, 0 failed**.

## 2026-12-18 — the gate for the tenth milestone

`sh platform/checks.sh --pyright` on d1b86e8a (verification requests), 14:07:06–14:23:18Z (16.2 min): **all checks
passed**; the integration suite inside it 107 of 107; Pyright 1.1.408 over 834 files, 797 held clean, 37 on the
pending list; the six FAIL lines are the delinquency suite's own negative examples. Pushed 14:23:21Z.

## 2026-12-18 — tenth milestone: verification requests

**Integration suite** — **107 passed, 0 failed**. New check: tracking the pilot tract's survey item
(once: a second time is `409`; an item not on the checklist `422`; a viewer `403`); moving it straight to verified
is refused, then requested (with a note), received, verified without a source (refused) and with one; another
workspace neither moves (`404`) nor sees it; the report ticks it and says "verified"; the database gains six
tables with the flag on.

**Property browser check** — **26 passed, 0 failed**. New check: an item tracked from the Risks &
Verification tab and marked requested, read back from the API.

## 2026-12-18 — the gate for the ninth milestone

`sh platform/checks.sh --pyright` on 27de074a (infrastructure), 13:41:42–13:58:43Z (17.0 min): **all checks
passed**; the integration suite inside it 106 of 106; Pyright 1.1.408 over 834 files, 797 held clean, 37 on the
pending list; the six FAIL lines are the delinquency suite's own negative examples. Pushed 13:58:46Z.

## 2026-12-18 — ninth milestone: infrastructure near the tract

**Integration suite** — **106 passed, 0 failed**. New check: the pilot tract's infrastructure from the
held layers (SH0137 under a mile from the point; Stanton Municipal airport between 15 and 25 miles; every layer
dated; the four radius counts; an electric territory named at the point; transmission, substations and pipelines
said to be not held, so the status is incomplete), with the distance arithmetic held to known cases (a point a
mile from a segment; an airport's own point at nought).

**Property browser check** — **25 passed, 0 failed**. New check: the Infrastructure tab shows the
nearest highway, airport and rail line, the territories, and what is not held.

## 2026-12-18 — the gate for the eighth milestone

`sh platform/checks.sh --pyright` on e6eb6d16 (feasibility), 13:19:15–13:36:29Z (17.2 min): **all checks passed**; the
integration suite inside it 105 of 105; Pyright 1.1.408 over 833 files, 796 held clean, 37 on the pending list;
the six FAIL lines are the delinquency suite's own negative examples. Pushed 13:36:32Z.

## 2026-12-18 — eighth milestone: feasibility

**Integration suite** — **105 passed, 0 failed**. New checks: the formulas worked by hand on one scenario
(price per acre 1,000 on 638.1 acres; well drilling 100,000 with a 10% contingency; 5% simple financing over ten
years: total 1,122,150; water 110,000 over 11,200 acre-feet; net present value at 8% matched to the cent; an
internal rate of return of 15.2382% for 100 against 30 a year for five years, and none for no income); nothing is
worked without an input; bad inputs are refused with the reason; through the API, the scenarios run on both
measures ($638,100 and $625,000 of land at 1,000 an acre) and the stated 1 MGD demand, for a viewer too; the
report carries the section with its formulas.

**Property browser check** — **24 passed, 0 failed**. New check: the Financial tab's form, a base scenario
entered, the results on both acreage measures with the formulas and a link to the report.

## 2026-12-18 — the gate for the seventh milestone

`sh platform/checks.sh --pyright` on 1ab675c3 (the public preview), 12:57:21–13:14:15Z (16.9 min): **all checks
passed**; the integration suite inside it 103 of 103; Pyright 1.1.408 over 832 files, 795 held clean, 37 on the
pending list; the six FAIL lines are the delinquency suite's own negative examples. Pushed 13:14:17Z.

## 2026-12-18 — seventh milestone: the public preview

**Integration suite** — **103 passed, 0 failed**. New checks: the preview answers nothing with its flag off;
checking a tract needs no sign-in and answers with counts, dates and public names, never an acreage figure, a
verdict, a document reference or a party name; a tract not held says so; an unknown county is `404`, a check
without numbers `422`; finding land gives the signed-in search's counts (216 of 375) and never the tracts; the
demonstration's six steps hold 638.1 and 625.0 acres and the 630-acre requirement unresolved; a demonstration
request needs the operator's workspace (`503` without) and an address (`422`), checks its role and counties, is
qualified when its session completed a search, and an address gets five an hour (the sixth is `429` with
`Retry-After`); the events table holds kind, county, outcome and session only (its columns are checked); the
analytics give 2 of 3 searches completed and 1 of 2 requests qualified, to the operator's admin alone (`403` for
others, `401` signed out); a listed origin gets `Access-Control-Allow-Origin` and a preflight answer, another
does not; sixty reads a minute, then `429`; the address is the proxy's last; a token that is not one is dropped;
the portal mounts `/preview` only with its own flag; five tables with the flag on.

**Preview browser check** (`platform/integration/preview_check.js`) — **11 passed, 0 failed**: the page opens
signed out; the pilot tract is held, with counts and dates and no reading; a tract not held is said to be; finding
land gives 216 tracts and no list; the demonstration's six steps; the coverage table's 254 counties and its filter;
a request is received and nothing is sent; no cookie goes with the preview's calls; signed in as the operator's
admin, the analytics read 3 searches, 2 completed, 1 qualified request, and the request itself; no sideways
scroll at 400 px; no script errors. Found by the check: the page scrolled sideways at 400 px, the coverage table
widening the page's grid column (fixed with a bounded column). Found by looking at the screenshot: a doubled colon
in the requirement step, and "sign in to read the tract" under a count of tracts (both fixed).

**Property browser check** — **23 passed, 0 failed**, on the same portal with the preview on.

## 2026-12-18 — the gate for the sixth milestone

`sh platform/checks.sh --pyright` on 6d7cfe36 (the coverage explorer), 12:28:31–12:45:53Z (17.4 min): **all checks
passed**; the integration suite inside it 94 of 94; Pyright 1.1.408 over 831 files, 794 held clean, 37 on the
pending list; the six FAIL lines are the delinquency suite's own negative examples. Pushed 12:45:55Z.

## 2026-12-18 — the routes' times on this machine

`python3 platform/integration/timing.py http://127.0.0.1:8311 --runs 5`, against the portal started fresh on
throwaway state (12:26Z): each route asked once, then five more times. Seconds; one machine, the data held here.

| Route | First | Median of the next five | Slowest of the next five |
|---|---|---|---|
| coverage, statewide | 0.266 | 0.005 | 0.007 |
| coverage, one county | 0.003 | 0.003 | 0.004 |
| property: the pilot tract | 8.971 | 0.011 | 0.011 |
| property: an account without a dossier | 3.329 | 0.008 | 0.009 |
| oilfield water lens | 17.707 | 0.002 | 0.003 |
| report (HTML) | 2.117 | 0.004 | 0.005 |
| project search in a sentence | 1.702 | 0.005 | 0.006 |
| water evidence search | 11.569 | 0.007 | 0.008 |
| the 25-tract pilot | 0.003 | 0.003 | 0.003 |
| review queue | 0.493 | 0.481 | 2.862 |

The first answers build the caches (the lens's stores, the county's outlines and water reads); the review queue
is read afresh each time. Not measured: anything at statewide scale, which needs the statewide parcel index.

## 2026-12-18 — sixth milestone: the coverage explorer

**Integration suite** — **94 passed, 0 failed**. New checks: Martin's coverage tells the seven kinds apart
(title research held, document images for the team only, mineral data part held: Renovo not connected, the
Commission's wellbores held); Martin's figures are the stores' own (25 index books, 347,085 entries, the
inventory's accounts, one dossier; no parcel index or page image here; no party name); the statewide answer
lists 254 counties once each with totals that add up in every kind, a viewer may read it, a name that is not a
county is not found, and a name in any case finds its county.

**Browser check** — **23 passed, 0 failed**. New check: "Coverage by county" lists 254 counties, the filter
finds Martin alone, and Martin's parts are told apart in words (held, team only, not connected). Found by
looking at the screenshot: the closing note repeated the introduction, and the totals listed statuses in no
order (both fixed).

## 2026-12-18 — the gate for the fifth milestone

`sh platform/checks.sh --pyright` on 665d6a8f (monitoring, then the records desk's write routes),
12:05:01–12:21:21Z (16.3 min): **all checks passed**; the integration suite inside it 92 of 92; Pyright 1.1.408
over 829 files, 792 held clean, 37 on the pending list; the six FAIL lines are the delinquency suite's own
negative examples. Pushed 12:21:23Z.

## 2026-12-18 — the records desk's write routes

**Integration suite** — **92 passed, 0 failed**. New check: the portal started on throwaway state with the
integration off, a read-only key and a write key made by the demo admin; the read key is refused (403) saving a
records search, setting a note and keeping a copy request, and is not refused by role pricing one; the write key
saves a records search (200) and is refused by role nowhere. The tract routes then stop at the throwaway
portal's empty parcel index (500), which the check says. Run by hand against the portal before the fix, the
read key saved a records search (200): the finding was real.

## 2026-12-18 — fifth milestone: monitoring of saved properties

**Integration suite** — **91 passed, 0 failed**. New checks: saving the pilot tract keeps a snapshot (125
instruments, no party name) and a check at once observes no change; with the snapshot set back (located
instruments 120, the reconcile date 2026-10-01), exactly those two facts are reported, before and now, and the
answer says nothing is sent; acknowledging takes a new snapshot; a viewer cannot acknowledge; another workspace
cannot see the row; no snapshot is left without its saved row; a row without a snapshot says so, never "no
change", and taking one starts the watch; the portal's database gains three tables with the flag on.

**Browser check** — **22 passed, 0 failed**. New check: after saving, the Activity tab says the records are as
of the snapshot and no change was observed, and that nothing is sent. Found by the suite: a removed saved
property left its snapshot, and SQLite gave its id to the next saved row (fixed). Found by looking at the
screenshot: the tab's closing note began in lower case (fixed).

## 2026-12-18 — the gate for the fourth milestone

`sh platform/checks.sh --pyright` on 73df795a, 11:28:10–11:45:14Z (17.1 min): **all checks passed**; the integration
suite inside it 87 of 87; Pyright 1.1.408 over 828 files, 791 held clean, 37 on the pending list; the six FAIL lines
are the delinquency suite's own negative examples. Pushed 11:45:17Z.

## 2026-12-18 — fourth milestone: Renovo's Surface & Water tab

**Integration suite** — **87 passed, 0 failed**. New checks: Renovo mounts its `/api/acre` router only
with the flag, Acre's address and a key; with the Acre integration API served over HTTP in a thread, the router
reads the pilot tract (A-346, Block B, Section 70) with the server's bearer key: matched by survey section,
638.1 and 625.0 acres, the district, a link to Acre's page, no party name; the same numbers in Midland County
match nothing; a tract without numbers is refused; a key Acre refuses is reported as such; with Acre unreachable
the router says so and Renovo keeps answering.

**Not run:** the Mineral Desk page itself (`renovo/web/mineral/index.html`) cannot be served here, since Renovo
needs its PostGIS database; its script was checked to parse before and after the change.

## 2026-12-18 — the gate for the third milestone

`sh platform/checks.sh --pyright` on 6c93c26b, 11:06:04–11:22:34Z (16.5 min): **all checks passed**; the integration
suite inside it 82 of 82; Pyright 1.1.408 over 828 files, 791 held clean (search.py among them), 37 on the pending
list; the six FAIL lines are the delinquency suite's own negative examples. Pushed 11:22:36Z. The browser check, 21
of 21, was run again after the Renovo-side change.

## 2026-12-18 — third milestone: project search and the water evidence search

**Integration suite** — **82 passed, 0 failed**. New checks: a project in a sentence through the API
(375 outlines held to 600–700 acres by both measures: 216 met, 81 unresolved, 78 not
met; the researched tract first; every result with why; met before unresolved; the water need read at each);
refusals without a county or an acreage; the water evidence search over the Edwards-Trinity (79 Martin
outlines, each with its district's rules) and its refusals (no advanced water, an unknown rule, an unknown county).

**Browser check** — **21 passed, 0 failed**. New checks: a project typed into the page lists the tracts
that meet it, the researched one first, each with why; the water evidence search lists the tracts over the
Edwards-Trinity and says what it is not. Found by looking at the screenshot: a tract with no roll acreage was
said to meet the requirement "by both measures"; the search now gives the requirement's own reason ("every known
measure meets it, and one measure is unknown") and ranks such tracts after those met by both, which the suite
now holds.

## 2026-12-18 — the gate for the second milestone

`sh platform/checks.sh --pyright` on 649b73c1, 10:40:38–10:57:02Z (16.4 min): **all checks passed**; the integration
suite inside it 78 of 78; Pyright 1.1.408 over 827 files, 790 held clean, 37 on the pending list; the six FAIL lines
are the delinquency suite's own negative examples. Pushed 10:57:05Z.

## 2026-12-18 — second milestone: the oilfield lens, outlines, account properties, the 25-tract pilot

**Integration suite** — **78 passed, 0 failed** (about a minute). New checks: county FIPS and names from the
boundaries; the inventory's outline groups (three of Section 70's accounts on one outline, the fourth absent;
Section 69's account alone); Section 69's linked documents (31 corroborated, 140 candidate, links of
2026-10-21, no party field, no link text); the outline cache read with a synthetic outline labelled as one, and
nothing fetched without one; the overview's outline status; the oilfield lens (three parts, 29 facts, each with
its reach, an absence said as one, apart from the Readiness Water score); no lens for a plan without advanced
water, and no party name in it; the written report carries the lens for such a plan only; Section 69 as an
account property (640.0 roll and 650.5 drawn acres, a 645-acre requirement unresolved, 171 documents, wells near
the point never called on the tract, no party name); an account a dossier holds opens the dossier; inventory
search; the account's report and CSV; the pilot (25 tracts, the researched one first, every category covered);
and the committed manifest equal to what the rules give today.

The changes were first applied and tested in a shadow copy of the tree in the session's scratch folder (symlinks
to the data, a copy of the code) while the gate below ran, then applied to the repository unchanged and tested
again there.

**Type check** — `pyright platform/integration`: **0 errors, 0 warnings** after fixing ten (an optional county
code, an unannotated dict, an optional manifest).

**Browser check** — **19 passed, 0 failed** on a fresh database (54 s), then again after two fixes found by
looking at the screenshots: the places file waited on the lens, so an account's map was still empty when captured
(the CSV and the places file no longer wait for it), and wells near an account's point were drawn in the colour of
laterals from off the tract (they have their own colour and legend line now). New checks: the Water tab's lens in
its three parts; the pilot's list of 25; Section 69's account opening with no survey unit claimed, the 645-acre
requirement unresolved and its 171 documents.

## 2026-12-18 — the gate for the first milestone

`sh platform/checks.sh --pyright` on feeb9376, 10:10:36–10:27:55Z (17.3 min): **all checks passed**; the
integration suite inside it 64 of 64; Pyright 1.1.408 over 824 files, 787 held clean (the integration package
among them), 37 on the pending list; the six FAIL lines in the log are the delinquency suite's own negative
examples, as in every run. Pushed 10:28:25Z. A first run of the gate was cut off when the machine restarted
during the ETL suite; it was run again from the start.

## 2026-12-18 — first milestone (branch `feature/renovo-acre-integration`)

**Integration suite** — `python3 platform/integration/test_integration.py` (Python 3, FastAPI 0.141.1):
**64 passed, 0 failed**. It covers the flags; provenance; identity normalisation, legal-description parsing
and the crosswalk; acreage grouping and requirements; water demand units and wells at a yield; entitlements;
the Renovo client against a stand-in HTTP server (name stripping, one retry, the circuit breaker, not
configured); the Martin pilot from the records (sixteen checks, among them the snapshot figures, the
reconciliation, citations, the lease and release, wells and their placement, the water read, Renovo absent, no
party name in any answer, the exports, and the build time, 7.5 s); the API through a test client (sign-in,
plans, roles, validation, correlation ids, reviews, saving, workspace isolation); and the portal started as a
subprocess with the flag off (no integration path, no table) and on (twelve API paths and the page, two
tables).

**Type check** — `pyright platform/integration` (Pyright 1.1.414 locally): **0 errors, 0 warnings**. The
package is now in the repository's type-check scope (`platform/qa/type_ratchet.py`), which CI runs with
Pyright 1.1.408.

**Browser check** — `node platform/integration/browser_check.js http://127.0.0.1:8311` against the portal
started with the integration on and a throwaway database, headless Chromium, every host but the portal's
blocked (the basemap tiles too): **17 passed, 0 failed**, on a database an earlier run had written to; its
scratch forerunner passed the same checks on a fresh database.
Checked: sign-in; search by abstract, block and section (survey match, high); search by the fourth account
(overlap, low, in review); the overview's unresolved 630-acre requirement; the water tab's separate oilfield lens
and its never line; the minerals tab's five disputed wells, none called "on the tract"; the 1948 lease and 1958
release in the title tab; confirming a match takes it out of the queue; the decision stored with its reviewer and
time; saving to a project with the requirement and demand; the four exports (status, type, content); no sideways
scroll at 400 px; no script error on the page.

**Document link (step 14)** — run by hand in the same browser: the Title tab's "Open the lease" link opened the
1948 lease in the portal's records desk (200, 73 KB). The archive's first open after a start took 98 s (its
text index is built on first use); the next took 0.06 s. No screenshot was kept: the records desk shows the
index's parties.

**Layout fixes found by looking** — the header squeezed the property's title into a narrow column; number
inputs ignored their size; API numbers wrapped; counts read "4 account(s)"; a reason began in lower case after
a full stop. All fixed and seen fixed in screenshots.

**The repository's gate** — see "the gate for the first milestone" above.

## Not run, and why

- **Renovo's own behaviour.** Renovo has no automated tests, and it cannot start here (no PostGIS server, no
  psycopg, no database). Its import into the repository changed no code path that this work touches.
- **CI.** The integration suite is in `platform/checks.sh`; CI's workflow does not run it yet, because changing
  the workflow files is outside what this work may do without authorization.
- **Scale.** The statewide parcel index is not on this machine, so no statewide benchmark was run. The workspace
  reads one dossier's files and one county's well and link files per request.

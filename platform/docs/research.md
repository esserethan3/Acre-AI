# The ACRE Research Agent

"Investigate site" turns every question a parcel's reads left open into a
research plan — each question with the authority that can answer it and
the way to ask — and moves each one **UNKNOWN → REQUESTED → RECEIVED →
VERIFIED**, on the site page, in the memo and on the comparison.

`platform/portal/research.py`; the routes in `platform/portal/app.py`; the
`research` table in `platform/portal/db.py`. It builds on the verification
workflow (`platform/docs/verification.md`), which writes and tracks the
letters, and on the deadlines of the acquisition CRM.

## Where the questions come from

Every read the platform makes ends with what it could not answer, and
the agent reads them all off the site payload:

- the readiness engine's *requires confirmation* lines on each component
  — power, water, development, transportation, commercial, land;
- the industrial card's inputs not measured;
- the geometry layers that did not answer when the tract was measured;
- the incentive programmes marked *uncertain*;
- the county's load-bearing gates not yet verified;
- the encumbrance layer's map-versus-commitment questions;
- the deliverables every buyer orders — the title commitment and survey,
  a Phase I, geotechnical borings — so the plan is complete on a parcel
  with no other question.

Each is classed by a rule table (the first rule whose pattern matches
wins): a **letter** to an authority — the utility capacity request, the
groundwater-district inquiry, the will-serves, the zoning ask, the TxDOT
access permit, the title commitment — which the verification workflow
writes; a **lookup** in a public record (ERCOT's Regional Transmission
Plan, TCEQ's water-rights database, the State Water Plan, the county
clerk's real property records, IPaC, the Railroad Commission's layer, a
licensed comps feed); an **order** to a consultant (a hydrogeologist and
a test well, a Phase I, borings, a wetland delineation); a **call** (the
owner — or an exempt owner's governing body — through the CRM); a **pass** to run (an intake layer that has not
run here, a scan to OCR); or a **record** to read (the aerial, the
outline). The authority is the one the designations pass stamped — the
utility, the district, the CCN holder, the city or the ETJ city and the
county — with a plain fallback where none is stamped. The questions are
ordered by the read they belong to (power first, then water, the ground,
transportation, the market) and, within a read, by the way: letters
before orders before lookups before passes.

## The states

| State | A letter | A lookup, an order, a call |
|---|---|---|
| UNKNOWN | no request on file, or a draft ("letter drafted") | no answer yet |
| REQUESTED | the request is *requested* | asked or assigned |
| RECEIVED | the request is *received* | the answer's text recorded |
| VERIFIED | the request is *verified* — or the utility's or the district's confirmation is on the record | the answer and its source — the document, the office, the person, the date |

A letter's state is the verification request's of its kind and moves on
the Verification card; a document in the data room (the commitment, the
survey, the Phase I, the geotechnical report) puts its question at
*received*; the rest is recorded in the `research` table, one row a
question a workspace, and verified only when the source is named. A
verified question closes its task.

## Investigate

`POST /api/site/{county}/{apn}/investigate` reads the plan and turns every
unknown into work: one letter drafted for each kind the workflow writes
and not yet on file (the suggestion's authority and question, the letter
from the site's facts and at the target on the address, which is the
page's — the Verification card carries it from there), a task due in
fourteen days and a plan row for every lookup, order and call, a plan row
for every pass to run. It is idempotent: a second run adds nothing and
says so. `GET /api/site/{county}/{apn}/research` returns the plan with
each question's status, basis, answer and source, the progress (the counts
by state, the share verified, the next three unknowns, each read's tally)
and the states, methods and transitions; `PATCH /api/research/{id}` moves
a lookup, an order or a call along with its answer and source — a jump to
verified is refused, an answer received needs its text, verification its
source (so neither is emptied where it stands on file), and a letter's
state is refused here with a pointer to the Verification card. Admins and
analysts investigate and record; viewers read, and an external consultant
for the tracts of their own live projects.

## Where it shows

- **The site page.** An Investigate card before the verification: the
  tally ("4 of 14 verified · 2 answered · 3 requested · 5 unknown"), the
  button, and the plan as a table — status with its basis, the question
  under its read, who answers, how (the method and the specific step),
  and the actions: a letter's question points at the Verification card; a
  lookup's opens the drawer to record the answer and its source and tick
  verified. Verified questions fold away unless asked for.
- **Compare sites.** A Research row: verified of total, unknown.
- **The memo.** Section 16 opens with the plan — read, question, who
  answers, status, verified rows tagged as facts — before the
  confirmations on file and the diligence list.
- **The API.** The three routes above; the site payload carries
  `research` (the progress and the questions) and `research_facts`.

## What it is not

An answer. The agent knows who to ask and how, drafts the letters the
workflow already writes and keeps the score; the utility, the district,
the city, the clerk and the consultants answer, and a question is
verified only when a person records the answer with its source. The
plan is the engine's own open questions, so a read that is silent about
something leaves no question; the deliverables every buyer orders are
added so the plan is never empty.

Tests: `platform/etl/test_etl.py` ("research agent") classes a synthetic
site's questions — the utility's study, the RTP, the will-serve, the
permit, the test well, the unrun layer, TxDOT, the owner's call, the exempt owner's, the
clerk, the zoning in an ETJ, the unmeasured input, the unanswered layer,
the uncertain programme, the unverified gate, the map-versus-commitment
question, the standard deliverables — checks the order and the distinct
keys, merges requests (verified, drafted, withdrawn), plan rows, a
document and a confirmation on the record, and checks the progress, the
memo lines and the validation; `platform/portal/test_portal.py` reads the
plan on the demo tract with the utility's answer verified, investigates
twice, records and verifies a lookup with its source, reads the payload,
the memo and the workspace's tasks, and checks the roles.

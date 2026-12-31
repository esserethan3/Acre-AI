# The verification workflow — from an estimate to a written answer

Every power read the readiness engine writes ends with "the transmission
service provider's study"; every water read ends with "the district's board".
Those are the two facts no public layer holds: what the utility will actually
serve at this substation, and what the district will actually permit on this
tract. The verification workflow (`platform/portal/verify.py`, the `requests`
and `request_files` tables, the Verification card on the Site Intelligence
page) writes the request, tracks it, stores the answer, and turns a verified
answer into a fact the engine and the memo read with its provenance.

## What the site suggests

The card's "Suggested by the facts" list comes from the site's own record:

| Kind | Asked of | When | The asks |
|---|---|---|---|
| `power` — utility capacity request | the electric utility on file for the place, or each that may serve it ("A, B or C", `elecprovider.named`), else "the transmission service provider" | the target's load is 5 MW or more | where more than one may serve, first whether the tract lies in its certified area; hosting capacity at the nearest substation and along the nearest line of the stamped class; a spare bay or a new bay and the customer's share; the study process and the earliest in-service year; any planned project at the station (ERCOT's TPIT list on ERCOT's grid); for a load of 75 MW and more the study it enters — ERCOT's batch, and whether a request is on file, or the utility's own on another grid — and first which grid the meter would lie on, where the record leaves that open |
| `water` — groundwater district inquiry | the groundwater conservation district over the parcel | the target asks for water and a district is stamped | whether the acre-feet are permittable on this tract; permit class, spacing, tract-size and export rules; moratoria and DFC limits; the application steps and the board's calendar |
| `water` (no district) | the county and a hydrogeologist | the target asks for water and no district is stamped | rule-of-capture supply: a yield estimate and a test well |
| `water_ccn` — water will-serve | the water CCN holder | a water CCN covers the parcel | a will-serve letter for the acre-feet (gallons a day stated); the connection point, main size and fees; capacity reservation terms |
| `sewer` — sewer will-serve | the sewer CCN holder | a sewer CCN covers the parcel | will-serve and connection point; treatment capacity and expansions; impact fees |
| `zoning` — zoning and entitlement | the city, or the ETJ city and the county | inside a city, or in an ETJ | the district and permitted uses; the process the program needs and its timeline; overlays, development agreements, annexation. A letter to a county for a tract outside every city and ETJ asks for its rules and orders on the use and for any moratorium instead |
| `access` — TxDOT access and driveway | the TxDOT district office | a state highway within 400 m | an access permit; spacing, turn-lane and sight-distance rules; planned projects on the frontage |
| `title` — title commitment and survey | a title company | always | Schedule B exceptions; a survey with every easement; deed restrictions and mineral severance; where the General Land Office's lease map has the oil and gas at the tract's center, or its surface, as the State's, whether they are, in the whole tract or a part, and any lease of them; where that office maps a pooled oil and gas unit there, whether the tract or a part of it is committed to it, and its recorded designation |

`verify.plan(site)` builds the list; `verify.letter(kind, site, …)` writes
the request from the site's facts (county, account, acreage, coordinates, the
program with its megawatts and acre-feet, the numbered asks, what is
attached). The letter names the appraisal account and the coordinates; it
never carries the owner's name, the situs or the legal description.

## The life of a request

```
draft ──▶ requested ──▶ received ──▶ verified
  │           │            │            │
  └─ withdrawn ◀───────────┘            └──▶ received (amend)
        └──▶ draft (reopen)
```

- **draft** — the letter as generated, editable: the authority, a recipient
  (a person's name, email or address, kept in the workspace and never in the
  memo), the question and the body. `GET /api/requests/{id}/letter` downloads
  it as text.
- **requested** — it went out; `sent_at` is stamped.
- **received** — the answer is on file: the response text and who answered
  (`responded_by`, workspace-only); `response_at` is stamped. Attachments —
  the utility's letter, the district's email, a study — are stored under
  `ACRE_REQUEST_FILES` (default `cad_local/portal_requests/<workspace>/<request>/`,
  never in git), 8 MB each, sent as base64 JSON because the portal takes JSON
  bodies only.
- **verified** — an analyst has read the answer and recorded it structured:
  for power the megawatts, the station, the in-service date and any quoted
  cost; for water the acre-feet and the permit class or terms; for sewer the
  gallons a day; for zoning the district and the process; for access the
  permit outcome; for title the exceptions of note. The transition is refused
  without the structured result.

What is on file is corrected where it stands: a text or a result sent
without a `status`. It cannot be emptied there: a blank response is refused
(400) once a request is received, a blank result once it is verified.

Viewers read the card and download letters and attachments; analysts and
admins draft, move and verify. An external consultant reads them for the
tracts of their own live projects, and is refused (403) for any other. Every
transition is logged and, when the
parcel is in a project, written to the site's event stream.

## What a verified answer changes

`site_payload` overlays the workspace's verified answers on the parcel's
record before the readiness engine runs — `confirmed.power` and
`confirmed.water` — and the engine reads them first:

- **Power.** The fact line becomes "utility confirmed: 150 MW available at
  Navo by 2028-Q2 (Oncor Electric Delivery, 2026-09-08) — a written response
  on file". Capacity at or above the target scores the full forty points the
  hosting-capacity estimate could never reach; capacity below it scores in
  proportion and adds a penalty that says the shortfall. The confirm list
  stops asking for hosting capacity and asks for the interconnection agreement
  itself and its cost allocation.
- **Water.** The fact line becomes "Clearwater UWCD confirmed: about 1,200
  AF/yr operating permit — 1,500 ft spacing (2026-09-08) — a written response
  on file". At or above the target the thirty points are earned; below it
  the score is proportional and the shortfall is a penalty. The confirm list
  drops the permit, district and will-serve asks and asks for the operating
  permit or the service agreement itself.
- **The underwriting.** A land play's exit is taken at the higher share of
  the residual land value (see [underwriting](underwriting.md)) once the
  utility has confirmed the capacity that the program asks for and, for a
  data center, the water is confirmed too. A refusal, or an answer short of
  the program, leaves the share where it was.

The site page shows the request with a verified-fact tier; the memo's
section 16 opens with "Requests and confirmations on file" — the request,
its status and date, and the structured answer with the authority — before
the diligence list. The recipient's name and the response text never leave
the workspace.

## Routes

| Route | Who | What |
|---|---|---|
| `GET /api/site/{county}/{apn}/requests` | any role | the requests on file (with files and a one-line summary), the suggested ones not yet open, the kinds and states |
| `POST /api/site/{county}/{apn}/requests` | admin, analyst | draft one: `kind`, optional `authority`, `recipient`, `question`, `body`, `use`; the letter asks for the target on the address (`load_mw`, `water_afy`, `acres_min`, `acres_max`), the one that the site page is screened for |
| `PATCH /api/requests/{id}` | admin, analyst | edit fields; `status` moves it along the transitions above; `response`, `responded_by`, `result` |
| `GET /api/requests/{id}/letter` | any role | the letter as a text attachment |
| `POST /api/requests/{id}/files` | admin, analyst | `{name, content_b64}`, 8 MB cap, stored under a safe name |
| `GET /api/requests/{id}/files/{fid}` | any role | the attachment |

## What it is not

It is not the interconnection study or the permit. A verified answer is
what a named authority wrote on a date; the engine carries it as such and
still asks for the agreement or the permit itself. Well-log research and
test-well specifications for the water workflow are the hydrogeologist's
work the `water` request names; the portal records the answer, it does not
do the hydrogeology.

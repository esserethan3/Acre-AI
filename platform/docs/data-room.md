# The Diligence Data Room

A document room per site: the papers a deal produces — the title
commitment with its Schedule B, the survey, the Phase I, the geotechnical
report, a utility's or a district's letter, a zoning letter, an appraisal —
uploaded to the parcel, read once for their text, and read the way an
acquisition officer reads them: for the easements, the reservations, the
liens, the encroachments, the recognised environmental conditions, the
expansive clay, the capacity refusals and the moratoria in them. A finding
moves the site's score, writes the site's events, alerts the team, and
reaches the memo — by label, never by excerpt.

## The reader

`platform/portal/diligence.py` holds the rules — a regular expression per
issue, per kind of document, each with a label and a severity:

| Kind | Blocking | Material | Minor | In the buyer's favour |
|---|---|---|---|---|
| Title commitment | no access of record; a lien, judgment or lis pendens | a pipeline easement; a transmission-line easement; a mineral reservation or severed estate; restrictive covenants; an oil and gas lease; an encroachment | a utility, drainage or access easement | a surface-use waiver |
| Survey | no access shown | an encroachment; a gap, overlap or hiatus | a fence off the line; a flood zone; a line crossing | — |
| Phase I ESA | — | a recognised environmental condition; a controlled REC; a tank; a landfill; oil and gas wells or pits | a historical REC; asbestos or lead paint | no RECs |
| Geotechnical | — | expansive clay (PVR); undocumented fill | groundwater in the borings; rock; drilled piers | — |
| Utility letter | capacity refused | — | a study or deposit first | megawatts stated; an in-service date |
| Water or district letter | a permit denied or a moratorium | — | a spacing or production limit | a will-serve; acre-feet stated |
| Zoning letter | a moratorium | a rezoning required | a specific use permit | permitted by right |
| Any | a lis pendens or litigation | condemnation | — | — |

Each finding carries the rule that fired, its count and a 160-character
excerpt that stays in the room. Text comes from a PDF (pypdf, then
`pdftotext`), a `.docx` (its XML) or a text file; a scan with no text layer
reads as nothing, the room says so, and the development read asks for OCR.
An "other" upload is typed from its name and its text.

## What a finding changes

`overlay()` lays the room's findings on the parcel's record before the
readiness engine runs — the same overlay that carries the verified answers
and the outline's measurement, now used by the site page, the memo and the
monitor's re-scoring alike. The development read states "data room: 2
documents read (phase1, title) — blocking: a lien, judgment or lis pendens
(Title commitment) — material: a pipeline easement (Title commitment); …"
and takes 12 points a blocking finding (24 at most) and 4 a material one
(16 at most). On upload, a blocking or material finding writes an alert
("Title commitment on Bell DEMO-1: 1 blocking, 2 material — …"), the
pipeline site's events record the document, and the site is re-scored on
the spot with a "rescored" event where the score or the verdict moved. The
memo's section 16 lists the room — each document's kind, date, and its
findings' labels and counts.

## Routes

| Route | Who | What |
|---|---|---|
| `GET /api/site/{county}/{apn}/documents` | any role; an external consultant on a live project with the tract | the documents with their findings, the kinds, a one-line summary |
| `POST /api/site/{county}/{apn}/documents` | admin, analyst | `{kind, name, content_b64}`, 20 MB, PDF / Word / text; stored under a safe name at `ACRE_DOCS/<workspace>/<county>/<apn>/`, never in git |
| `GET /api/documents/{id}` | any role; an external consultant on a live project with the tract | the file as an attachment, never rendered |

## What it is not

A reader, not a lawyer or an engineer: a pattern that fires is a place to
look, a pattern that does not fire is not a clean bill. The title company's
exceptions, the surveyor's notes, the consultant's opinion and the
geotechnical recommendations govern; the room makes sure they are read
and that what they say reaches the score, the memo and the team.

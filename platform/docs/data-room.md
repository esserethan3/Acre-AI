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
issue, per kind of document, each with a label and a severity — and
`platform/portal/denials.py` reads the sentence round what a rule matches:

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
`pdftotext`), a `.docx` (its XML, a paragraph at a time) or a text file; a
scan with no text layer reads as nothing, the room says so, and the
development read asks for OCR. What a file is, its first bytes say: a name
can have lost its ending. An "other" upload is typed from its name and its
text.

## A mention is not yet a finding

A commitment names the liens that were looked for, a Phase I every tank
that was not seen, and the State's own form of a title commitment ([Form
T-7](https://www.tdi.texas.gov/title/documents/form_t-07.pdf)) speaks of
minerals, covenants and encroachments before a line of it is filled in. So
the reader joins the lines that the page broke, reads the sentence round
each mention, and counts none of these:

- what the sentence denies: "no tax lien is of record", "not in Zone AE",
  "RECs: none", an item of a list under "The following were not observed:";
- what it only names: "any encroachments", "tax liens, if any", what a term
  means, what a study was for, a permit that is needed "if" something is;
- what has ended: a lien that was released, a lease that was terminated, a
  moratorium that was lifted, an item that was struck off Schedule B;
- the printed form's own words: the covenants of Schedule B's item 1 where
  no recording data follow, the exception for what a survey would show, the
  notice on minerals, and all minerals excepted by rote.

A thing stands where something else is denied: "no easements other than a
pipeline easement", "no house may be built within the pipeline easement",
"the lien has not been released", "no leaks from the tank were seen". That
there are no recognised environmental conditions counts in the buyer's
favour where the assessment concludes it and names none.

A rule about words can be wrong, so what is left out is not lost: under a
paper's findings the page lists, in a fold, "Named, and not counted as a
finding", each with the sentence that it was taken from. A person who adds
a paper should read that fold once. It is no finding: the score, the
alerts, the memo and the workspace's export leave it out, and so does a
presentation.

**How well it reads.** 669 passages were written for this, many of them
meant to be hard, and labelled by readers who had not seen the rules. The
reader tells exactly what the passage says at 375 of them (56 in 100), the
one before did at 295 (44). It tells 100 things that are not so, where that
one told 215. Of the 633 things that the passages do say it finds 357, where
that one found 330. So nearly half goes unread, and a paper without a
finding is not a clean paper.

**Papers read before.** `documents.reader` holds the number of the reader
that read a paper (`diligence.READER`). After an upgrade the monitor's first
pass, or "Re-score" on a project, reads the older papers again before it
scores: a paper whose findings changed is named in the activity log and in
its tract's history, and a blocking or material finding that the older
reader had missed alerts the team as a new paper's would. One whose file is
gone, or gives no text any more, stays as it was.

Until 2026-12-28 every mention counted. The blank Form T-7 read as a
mineral reservation and restrictive covenants, 8 points off each Texas
tract with a commitment; a Phase I that found nothing read as one that had
found a condition; "no moratorium is in force" was a blocking finding; a
royalty that carries no right to the surface read as a waiver of the
surface, in the buyer's favour. And "judgment liens" and "encroachments"
went unread, since the rules knew only the singular.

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
| `GET /api/site/{county}/{apn}/documents` | any role; an external consultant on a live project with the tract | the documents with their findings and with what each only names (`passed`), the kinds, a one-line summary |
| `POST /api/site/{county}/{apn}/documents` | admin, analyst | `{kind, name, content_b64}`, 20 MB, PDF / Word / text; stored under a safe name at `ACRE_DOCS/<workspace>/<county>/<apn>/`, never in git |
| `GET /api/documents/{id}` | any role; an external consultant on a live project with the tract | the file as an attachment, never rendered |

## What it is not

A reader, not a lawyer or an engineer: a pattern that fires is a place to
look, a pattern that does not fire is not a clean bill, and a sentence that
is put under "not counted" is a sentence to read. The title company's
exceptions, the surveyor's notes, the consultant's opinion and the
geotechnical recommendations govern; the room makes sure they are read
and that what they say reaches the score, the memo and the team.

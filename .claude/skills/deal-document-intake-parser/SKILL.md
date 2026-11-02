---
name: deal-document-intake-parser
description: Parse the documents that arrive with a land deal — an offering memorandum, a broker flyer, a listing sheet, an LOI, a purchase contract, a title commitment, a survey, a Phase I, a will-serve letter, a district permit — into the facts Acre can act on, each with its source page, and route them to where the platform keeps them (the market file, the project's notes, the memo's confirmations). Use when a PDF, image, spreadsheet or email lands on a project, when a broker's numbers need to be reconciled against the roll, or when a diligence deliverable answers one of the memo's open questions.
---

# Deal document intake

A deal document is a claim with an author. This skill turns it into facts the
platform can hold beside its own public-record facts — never in place of them —
and says on every fact where it came from.

## What comes in

| Document | The facts it usually carries | Where they go |
|---|---|---|
| Offering memorandum, flyer, listing | asking price, acreage, APN(s), utilities claimed, zoning claimed, frontage, "ag exempt" | `market_import.py --kind asking` (price); the rest as **claims to verify** on the project |
| LOI, purchase contract | price, earnest money, feasibility period, closing date, contingencies, survey/title obligations | project notes; the pipeline stage (LOI → diligence) |
| Title commitment (Schedule A/B/C) | vesting, legal description, exceptions, easements, mineral reservations, liens | `title-and-survey-reviewer` skill |
| ALTA/NSPS or boundary survey | acreage as surveyed, easements plotted, encroachments, access, flood note | `title-and-survey-reviewer` skill |
| Phase I ESA, wetland delineation, geotech | RECs, delineated wetland acres, boring results, groundwater depth | `property-condition-and-environmental-review` skill |
| Will-serve letters, GCD permits, TSP studies | capacity committed, conditions, dates | answers to the memo's *requires confirmation* list |
| Closed-sale evidence (title company, broker) | price, date, acres | `market_import.py --kind sales` or `--kind comps` with `--licence` |

## Procedure

1. **Identify the document** — type, author, date, and the parcel(s) it concerns.
   Match APNs to `cad_local/<County>.json` keys; where the document carries only
   a legal description or an address, say so and match by the survey's acreage
   and the roll's acreage before trusting the join.
2. **Extract facts as a table**: `fact | value | unit | page | author | date`.
   Numbers keep their units; acreage keeps whether it is gross, net or surveyed.
3. **Reconcile against the platform** for the same parcel — `python3
   platform/etl/site_memo.py --county <C> --apn <apn>` shows every stamped row.
   Flag every disagreement: acreage off by more than 5%, "ag exempt" claimed
   where `parcel.special_appraisal` says none, utilities claimed where no CCN
   holds the parcel, zoning claimed inside no city. A broker's number does not
   overwrite the roll; it sits beside it as a claim.
4. **Route** each fact by the table above. Prices and comps go through
   `market_import.py` with `--source` and `--licence` so provenance survives;
   nothing licensed is written anywhere else.
5. **Report**: the fact table, the disagreements, what the document answers
   from the memo's diligence list, and what it leaves open.

## Guardrails

- Owner names, mailing addresses and signatures in the documents are read to
  match the parcel and never written into notes, memos, indexes or git.
- Distress signals in a document (probate, heirship, delinquency, divorce,
  foreclosure) route to the SENSITIVE conduct queue and never into a ranked
  list — the same rule the engine enforces.
- A scanned PDF goes through OCR with one Tesseract thread (`OMP_THREAD_LIMIT=1`);
  a page that will not read is reported as unread, never guessed.
- A document is a claim: the memo keeps its fact / estimate / requires-confirmation
  tiers, and a document upgrades a confirmation only when it is the instrument
  itself (the letter, the permit, the commitment), not a summary of one.

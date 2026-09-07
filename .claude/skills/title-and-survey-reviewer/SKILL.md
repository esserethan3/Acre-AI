---
name: title-and-survey-reviewer
description: Review a title commitment (Schedule A, B and C) and a boundary or ALTA/NSPS survey for a land purchase against what the platform knows about the parcel — the roll's acreage and legal description behind it, the CCNs, pipelines, transmission lines and roads that should appear as easements, the floodplain note, access to a public road, mineral and water reservations, and the county's platting gates — producing an exceptions list with a disposition for each (accept, cure, insure over, walk) and the survey items the closing depends on. Use when a commitment or survey arrives on a project in diligence, or before an LOI to price the title risk.
---

# Title and survey review

The platform cannot read a title; it can tell a reviewer what *should* be on
the commitment and the survey, and catch what is missing. This skill is that
cross-check plus the reviewer's disposition list. It is not legal advice; the
closing attorney and the surveyor own the instruments.

## Before the documents arrive

From `python3 platform/etl/site_memo.py --county <C> --apn <apn>`, list what
the record should show:

- **Acreage and description** — the roll's gross acres and whether the county
  file's acreage was reprojected; a surveyed figure more than 5% off is a
  price question.
- **Easements the layers predict** — a water or sewer CCN holding the parcel;
  RRC pipelines and the nearest gas line within the checked radius; HIFLD
  transmission lines and substations; TxDOT roads and the nearest mapped
  public road (`parcel.nearest_road_m` — a parcel with no public road within
  a kilometre needs an access easement or it is landlocked); rail.
- **Water and minerals** — the groundwater district and its rules; RRC wells
  and disposal wells on or near the tract (a severed mineral estate is the
  norm in producing counties).
- **Flood** — the SFHA and floodway shares and the NFHL panel, which the
  survey's flood note should match.
- **Jurisdiction** — city, ETJ, zoning; the county's subdivision and platting
  gates from `county_rules.yaml` / `platform/docs/gates.md` (minimum lot
  size, platting trigger, OSSF agent) that a resale or split will meet.

## Reading the commitment

1. **Schedule A** — vesting matches the roll's owner class (entity or
   individual; the name itself is read and not written); the legal
   description matches the roll's; the amount and the proposed insured.
2. **Schedule B exceptions**, each with a disposition:
   - standard exceptions (survey, taxes, rights of parties in possession) —
     accept or delete by survey/affidavit;
   - recorded easements — locate each on the survey; an easement the layers
     predicted but the commitment omits is a question for the title company,
     and one the commitment shows but no layer predicts is a question for the
     surveyor;
   - mineral reservations and leases — surface-use terms, accommodation
     doctrine, any surface waiver; a producing lease is a hard constraint for
     a building pad;
   - restrictive covenants, plat notes, deed restrictions — read against the
     intended use;
   - water rights, CCN certificates, road dedications;
   - rollback: land on open-space appraisal (`parcel.special_appraisal`)
     carries the additional tax on a change of use (Tax Code 23.55); who pays
     it is a contract term.
3. **Schedule C requirements** — releases, affidavits, entity documents,
   the survey itself.

## Reading the survey

Boundary closes to the description; acreage; all Schedule B easements plotted
with recording data; encroachments and fences off the line; access to a
dedicated public road (name it and match the roads row); flood note and panel;
utilities observed; pipeline markers; wells and tanks; cemeteries (the
services row flags one within 500 m — a cemetery on a tract is an access and
setback matter under Health and Safety Code ch. 711).

## Produce

- The **exceptions table**: item | source (commitment/survey/layer) | affects
  the use? | disposition (accept / cure / insure over / walk) | who acts | by
  when.
- The **gaps**: predicted easements missing from the record, record
  easements missing from the survey, acreage disagreements, access unproven.
- The **closing conditions** this review adds to the contract.

## Guardrails

- Owner names, vesting parties and signatories are read to check the chain
  and never written into notes, memos or git.
- The platform's layers are straight-line, public and dated; they raise
  questions, they do not settle title.
- Distress found in the chain (probate, heirship, tax suit) goes to the
  SENSITIVE conduct queue, not into a deal note.

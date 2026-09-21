# Skip tracing an owner

`platform/etl/skiptrace.py`

`contact_sheet` answers **who is worth asking**: it groups scored parcels by
owner and applies the gates — public owner, SENSITIVE conduct, the engine's own
gates. This module answers the next question: **how is that owner reached, and
what proves it.** It calls `contact_sheet.build` rather than re-deciding who may
be approached, because two copies of that judgement would eventually disagree
and the copy that disagreed would be the one writing the outreach file.

    cd platform
    python3 etl/skiptrace.py --county Burnet --min-acres 500 --raw <export.geojson>
    python3 etl/skiptrace.py --county Burnet --min-acres 500 --offline
    python3 etl/skiptrace.py --county Burnet --min-acres 500 --portfolio Llano,Lampasas

Output is `contacts/skiptrace/<County>_skiptrace.csv` — **gitignored**, carrying
owner names and addresses under the source export's licence. The JSON written
beside it, and the console summary, carry counts only: no name and no address,
so a run can be reported without moving owner data anywhere it does not belong.

## What it traces against

The Texas Comptroller's **Active Franchise Taxpayers** file
(`data.texas.gov` 9cir-efmm, 3,463,622 rows at the 2026-09-21 read), published
by the agency as public business information under Tax Code ch. 171. Per entity
it carries the name and address of record, the SOS or COA file number, the
charter date, the **SOS status code** and the **right-to-transact-business
code**.

Every code meaning this module reports is the agency's own, read from the record
layout the agency attaches to the dataset (`Franchise Layout.docx`, retrieved
2026-09-21). That is the difference between reporting *"SOS status K"* and
reporting *"the state records this entity's registered agent as forfeited"* —
the second is a fact about whether there is anybody to write to, and it is only
available because the layout was read rather than the codes guessed.

The most useful thing recovered is therefore not an address. It is whether

* the registered **agent or office is forfeited** (status `K`/`L`) — the agent
  route is closed and the mail to the registered office will bounce;
* the **right to transact business is forfeited** (`N`/`I`, or status `F`) — the
  entity cannot convey until it is reinstated, which is a diligence problem
  before it is a contact problem;
* the entity is **dissolved, terminated, merged, converted or withdrawn** — title
  stands in a name the state no longer carries as standing, and who succeeded it
  is a deed question;
* the file number is **Comptroller-assigned** (record type `X`) — the layout
  states the SOS/COA field is blank for those, so there is no file number to look
  up and the registry address is the only route it offers.

## The match rule

Names are the only join available between a county roll and a state registry, so
the rule is built to refuse rather than to guess.

| basis | meaning |
|---|---|
| `exact` | one eligible registry entity carries this exact identity key |
| `corroborated_zip` | several do; exactly one agrees with the owner's mailing ZIP5 |
| `corroborated_city` | several do; exactly one agrees with the mailing city and state |
| `ambiguous` | several do and nothing separates them — **no record is chosen**; the candidate count is reported instead |
| `none` | no eligible entity carries the key |
| `none_person_only` | the only entities under the key are filed under a natural person's organisational type |
| `not_asked` | the sweep has not reached this identity — an absence of measurement, not an absence of record |

The identity key canonicalises entity-suffix spelling (`L.L.C.`/`LLC`,
`L.P.`/`LP`, `&`/`AND`) and nothing else. Non-alphanumerics become spaces rather
than vanishing, so digits keep their separators: `BAR 9.9 LP` keys to
`BAR 9 9 LP` and stays a different entity from `BAR 99 LP`. Collapsing them would
merge two holders in a way no later evidence could undo.

There is no edit distance, no token-subset rule and no "probably the same
family". An owner that does not match exactly comes back unmatched; a colliding
name is promoted only when a **second** field singles exactly one candidate out.
Two candidates in the same ZIP stay ambiguous.

`not_asked` is a separate outcome because the first live run collapsed it into
`none`: running offline against a cold cache reported sixteen owners as having no
registry record, which was a measurement nobody had made.

## Who is never traced

* **Individuals.** An owner the sheet reads as a household is not matched against
  a business registry. A person's name matching a business name is not the same
  legal person.
* **Registry rows filed under a natural person** — `ES` estate, `IS` individual
  sole owner, `S` sole proprietorship, `PI`/`PZ` individual partnerships. These
  are dropped from the candidate list before matching, so an entity owner can
  never be resolved onto a person's filing.
* **Estate, heirship, life-estate and guardianship language** in the owner name.
  That is somebody's death or incapacity and routes to the conduct queue, never
  to outreach. This gate is deliberately narrower than `enrich_legal`'s
  `estate_or_heirs_signal` on one point: a **trustee** is not excluded, because a
  trust is an ordinary way to hold Texas land and is reachable through its
  trustee.

## What this module will not do, and why

| | |
|---|---|
| phone numbers and email addresses | not produced. Reaching them means a consumer data broker (`ENGINE.md` names BatchData and PropStream for the acquisition pipeline); no such feed is held here and none is bought. |
| people-search sites | not read. Anti-bot controls, terms that forbid automated retrieval, and household data with no stated source. |
| SOSDirect | not queried — it sits behind an account. The trace stops at the file number the Comptroller publishes and leaves the lookup to a person. |
| USPS address validation | not called; the API needs credentials. **Addresses here are classified by shape and are never certified deliverable.** |

Those four lines are written into the header of every CSV the module produces,
above the column names, and the suite fails if any of them stops being written.

## The address read

`address_class` reports the **shape** of a mailing address — `po_box`,
`rural_route`, `street`, `unnumbered`, `none` — and never a deliverability
claim. A well-formed address can be years stale; nothing here has been validated
against the USPS.

Two further facts come out of the addresses rather than any single one of them:

* **mail in somebody else's care** (`C/O`, `ATTN`) — not a defect, but it decides
  who opens the envelope and therefore what the first letter should say;
* **a shared address** — when three or more traced owners resolve to the same
  street and ZIP, across the sheet's own mailing addresses *and* the registry
  addresses they matched to, the count is reported. That is evidence the mail
  reaches an office — an agent, an accountant, a management company — rather than
  a holder. It is evidence, not proof, and the count is published so it can be
  judged.

## Portfolio

`--portfolio <counties>` counts the same identity's other holdings in the county
files named. A holder of eight tracts across three counties is one conversation,
not eight. It also surfaces a second mailing address for the same identity: when
two rolls disagree, at least one is stale, and the roll refreshed most recently
is the better bet. It is opt-in because it reads every record of each county file
named.

## Run record — 2026-09-21, Burnet County

Traced the owners of Burnet tracts of 100 acres and over, top 300 by best parcel
score. Figures are from that run and are not regenerated by CI.

| | |
|---|---|
| Owners on the sheet | 300 |
| Not traced — individual | 129 (a household is not traced through a business registry) |
| Not traced — sensitive conduct | 10 (estate / heirship / life-estate language in the owner name) |
| Entity identities asked of the registry | 161 |
| Registry rows read to answer them | 3,463,622 — the whole file, once |
| Matched `exact` | 91 |
| Matched `ambiguous` | 1 (2 candidates; no record chosen) |
| `none` — no active franchise entity of that identity | 69 |
| Reads: `AGENT_ON_FILE` | 90 |
| Reads: `NO_SOS_FILE_NUMBER` | 1 |

So 90 of Burnet's 161 entity owners came back with an SOS file number, the legal
form the state files them under (54 Texas LLC, 32 Texas limited partnership, and
the rest corporations and a foreign LLC), the charter date and an address of
record — from a public file, with no broker and no login.

**Not one forfeiture in the county.** Every one of the 93 matched registry rows
carries `right to transact = A` (Active); the SOS status is Active on 83,
Reinstated on 8, blank on 2. The `AGENT_PATH_CLOSED`,
`RIGHT_TO_TRANSACT_FORFEITED` and `ENTITY_NOT_STANDING` reads are exercised by
the suite but did not fire on real data here. That is the county, not a dead
branch — and part of it is a selection effect worth stating plainly: the source
is the **active** taxpayer file, so an entity that was dissolved and dropped off
the roster is not in it at all. It lands in `none`, not in `ENTITY_NOT_STANDING`.

Which means the 69 `none` owners are a mixed bag in unmeasured proportions —
entities never liable for franchise tax, entities the roll spells differently,
and entities that really are gone. The module says exactly that and sends the
question to the deed, because nothing here can separate the three.


**No raw export was available to this run**, so no owner mailing address was in
hand: `corroborated_zip` and `corroborated_city` could not fire, and a colliding
name could only come back `ambiguous`. The match counts below are therefore a
floor, not the rate this rule achieves when the export is present.

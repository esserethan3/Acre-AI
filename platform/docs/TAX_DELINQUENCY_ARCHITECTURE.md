# Property-tax delinquency: architecture

How ACRE learns that a Texas parcel is behind on its property taxes, and what
it is allowed to say about it.

## Why this is 254 separate problems

There is no statewide delinquent tax roll in Texas. Property tax is levied by
thousands of taxing units and collected by county tax assessor-collectors,
consolidated collectors, school and city tax offices and contracted portals,
each with its own file, identifier and vocabulary. So this layer is a
**registry of 254 counties** plus a small set of generic parsers, not one
importer.

The registry — `data/tax_delinquency/sources.yaml` — is the source of truth
and the checkpoint. Research across 254 counties is not one sitting; a run
picks up whatever is still `NOT_RESEARCHED` and never restarts at Anderson.
It is seeded from `county_rules.yaml`, which the engine already keeps for
every county, so the county list and FIPS cannot drift from the rest of the
system.

## The rule that governs everything

**Delinquency must be asserted by the source. It is never inferred from an
unpaid balance.**

A bill can be unpaid and not yet delinquent, split into instalments under Tax
Code 31.031, deferred under 33.06, or under protest. So a record becomes
`DELINQUENT` only under one of three **named** rules, declared per county and
justified by that county's evidence:

| rule | means |
|---|---|
| `rows_are_delinquent` | the file IS the delinquent roll, and the county says so |
| `flag_column` | an explicit per-row delinquent indicator |
| `past_due_date_with_balance` | the county documents this reading of its own file |

There is deliberately no expression language. An arbitrary expression is an
arbitrary claim about somebody's debt.

On Dallas's weekly file this leaves 3,859,462 of 5,245,709 rows as `UNKNOWN` —
correctly, because the county asserts nothing about them.

## "No delinquency found" is not "taxes are current"

A delinquent roll lists accounts that owe. A parcel absent from it has two
possible explanations the file cannot separate: the taxes are paid, or the
account is not covered by this collector's roll. So the status vocabulary has
**no `CURRENT` that a pipeline can reach on its own**:

```
UNKNOWN  →  NO_DELINQUENCY_FOUND  →  DEFERRED  →  DELINQUENT
                                              →  DELINQUENT_TAX_SUIT
                                              →  DELINQUENT_FORECLOSURE
                                              →  DELINQUENT_TAX_SALE
```

A parcel's standing is the **worst** among its records, never the best: one
taxing unit in suit makes the parcel's standing a suit however current the
other five are.

A parcel with no delinquent record is not written to the parcel file at all.
Absence is a **county-level** fact carried by the registry's status, not a row
asserted against each of 690,295 parcels.

## Two layers, and a wall that is structural

```
DelinquentRecord      restricted (cad_local/, gitignored)
  may carry owner name, mailing address, situs, legal description
  because the MATCHER NEEDS THEM for match levels 3-5
        │
        │  schema.summarise()  ── the only door
        ▼
ParcelDelinquency     publishable
  counts, years, money, status, provenance
  NO OWNER FIELDS AT ALL — not redacted, absent from the type
```

The wall is a type boundary rather than a redaction step because a redaction
step is something a future caller forgets. `schema.PII_FIELDS` is named so
validators can assert the absence rather than trust it, and `aggregate.write`
refuses to write a parcel file that carries one. Persisted detail rows go
through `stream.detail()`, which redacts: owner identity has done its job by
match time and is not written to disk.

This is the same rule the rest of ACRE follows — owner names, mailing
addresses, situs and legal descriptions never reach an index, a memo, a map
product or an answer.

## Matching: a false match is worse than a missed one

| level | evidence | confidence | auto-attaches |
|---|---|---|---|
| 1 | normalised account == parcel apn | EXACT | yes |
| 2 | county crosswalk | EXACT | yes |
| 3 | legal description, unique in county | HIGH | yes |
| 4 | situs address, unique in county | MEDIUM | **no** |
| 5 | owner name AND a property key | LOW | **never** |
| 6 | spatial | — | not implemented; no source read so far publishes a coordinate |

A key resolving to two parcels attaches to **neither** and is counted as
ambiguous. Owner name alone is not a level: a landowner holds many parcels, so
the name says nothing about which one carries the debt. Levels 4 and 5 are
recorded on the record but leave `parcel_id` unset unless a county is
explicitly opted in with `attach_below_high`.

Matching is a hash join built once per county — 5.2M rows against 693,556
parcels is O(n+m), not the 3.6 trillion comparisons the nested loop invites.

## Account numbers

`source_account_number` is preserved verbatim, always. `normalized_account_number`
is derived for matching, and normalisation is **county-aware**: stripping
dashes is right for Bexar's `04007-002-1920` and would merge `12-345` with
`123-45` somewhere else. A county whose rule has not been read off its own
file gets the conservative treatment (case only), which can never merge two
distinct accounts.

Real property is separated from the rest either by the account's own prefix
(`account_prefix_filter` — Collin's R/P/M) or by the county's property-class
column (`property_type_filter` — Cameron's R/P/MH/M/SPE). Both **exclude**
rather than **reject**: a business's personal-property debt and a mineral
account's debt must never attach to a land tract, and counting those rows as
parse failures once made a working parser fail its own QA at a 70% reject
rate. A mobile home is excluded with them — it is taxed as personalty, and its
debt belongs to the home and not to the tract it stands on.

## Money

`Decimal`, never float. A tax balance is a legal quantity and binary floating
point drifts by cents across 18,000 accounts. Counties that write amounts as
zero-padded integers with implied decimals declare `implied_decimals`: Dallas's
`LEVY` of `00000002003` is **$20.03**, and reading it as $2,003.00 would
overstate every row in the file by a hundredfold.

A source that publishes a **levy and a payment** rather than a balance declares
`base_tax_paid`, and the base still owed is the subtraction its own layout sets
up: Cameron heads its per-entity columns BASETAX DUE and BASETAX PAID while
every other money column in the same block is headed BALANCE. An overpayment
stays negative rather than being clamped — a credit is a real fact about an
account.

## One row per taxing unit, even when the county writes one row per account

Two counties publish the same fact in opposite shapes. Collin writes one
fixed-width record per account **per year per taxing unit**. Cameron writes one
3,082-byte record per account **per year** and packs twenty fixed 118-byte
taxing-unit blocks inside it — entity code, base tax due, base tax paid,
penalty/interest balance, attorney-fee balance, five additional amounts —
starting at offset 722. Six blocks is its commonest row; eleven is the most
seen.

A county config declares that shape with `repeat_block: {start, stride, count,
anchor, fields}` and the fixed-width reader expands one line into one row per
populated block. Two things follow, and both matter:

- **Taxing-unit detail survives.** A parcel owing a school district and a
  drainage district keeps both rows, and `dedupe_key` — which already includes
  the unit — tells them apart.
- **Nothing is double counted.** Cameron publishes no account-level total to
  add on top of the blocks, so an account's balance simply *is* the sum of its
  unit rows, computed once by the parcel fold. A file that *did* publish a
  total would map `total_due` and leave `total_from_parts` off; the two are
  mutually exclusive by design, because adding a published total to the parts
  that make it up is the double count this layer exists to avoid.

Line numbering follows: a record's `raw_record_reference` is `line.block`, so a
disputed figure resolves to one byte range rather than to a line holding twenty
of them. And `source_record_count` counts the county's LINES while
`parsed_record_count` counts our records — Cameron's 336,882 lines become
1,799,518 records, and reporting the second number as the first would quietly
restate how much we made out of the file as how big the file is.

## Which years a combined roll is allowed to call delinquent

Cameron titles its file **"Tax Current Year and Prior Year Delinquent"**, and
the file is exactly that: the prior years carry a balance on essentially 100%
of their rows, while the current year is the whole roll with 91% of it paid.
The `prior_year_with_balance` rule reads only the part the county calls
delinquent — a row is delinquent when its tax year is strictly older than the
config's declared `current_tax_year` *and* something is still owed. A
current-year row owing money stays UNKNOWN, because the county has not called
that year delinquent and this layer does not call it for them.

The county's own summary workbook settles the question rather than leaving it
to judgement: it publishes DELDUE and CURDUE per account, and the parser's
prior-year total equals DELDUE **to the cent on 31,431 of its 31,753 accounts**.
The 2025 balances are in CURDUE.

`current_tax_year` is a declaration that goes stale in the direction of
silence — when the roll advances, the newly prior year stops qualifying and a
year of debt would disappear with nothing failing — so a file carrying a year
beyond it is a hard QA stop, not a warning.

## Validation: suspicious data is not published

`validate.py` refuses a run rather than thinning it. FAIL stops publication and
**leaves the previous snapshot's parcel file exactly as it was**:

- zero records, or no money column mapped, or no tax year anywhere
- reject rate over 10% — the parser is reading the wrong file
- no record establishable as delinquent
- match rate under 50% — the identifier does not line up
- record count collapsed to under 40% of the last run
- total balance moved by a factor of 10 against the last run
- owner identity reached a parcel summary

A fetch whose bytes disagree with the shape the registry declares fails before
a parser sees it — an HTML challenge page saved as `delinquent.csv` is the most
common way a pipeline like this starts publishing nonsense.

## Raw data

Every fetch lands in an immutable dated snapshot under
`cad_local/raw/tax_delinquency/{fips}/{YYYY-MM-DD}/`, inside the tree git is
told to ignore, because a delinquent roll carries owner names. Snapshots are
never overwritten — comparing them over time is the only way to see a parcel
cure its delinquency — but identical bytes on the same day reuse the existing
file rather than duplicating 276 MB.

A failed run never deletes good data: the ledger records
`latest_attempt_status=failed` beside `latest_successful_source_date`, and the
product goes on showing the older data with its own date attached.

## Large counties

`stream.py` folds a file into per-parcel aggregates without holding it.
Dallas's 5,247,132 rows over 2.8 GB would be several gigabytes as record
objects; the aggregation is associative, so it folds, and the accumulator is
bounded by the county's *delinquent* parcel count (30,221) rather than the
file's length. The zip is never extracted.

## Commands

```bash
python3 platform/delinquency/cli.py status              # the coverage dashboard
python3 platform/delinquency/cli.py status --json       # machine-readable
python3 platform/delinquency/cli.py next --n 20         # what to research next
python3 platform/delinquency/cli.py validate-registry   # every way a row can be wrong
python3 platform/delinquency/cli.py coverage            # regenerate the tracker
python3 platform/delinquency/cli.py requests            # PIA templates (NOT SENT)
python3 platform/delinquency/cli.py update --county Dallas [--dry-run]
python3 platform/delinquency/cli.py update --all
python3 platform/delinquency/cli.py import --county Kerr   # adopt a records-request response
```

## Adding a county whose file arrives by records request

1. Drop the file in `incoming/tax_delinquency/<County>/`.
2. `cli.py import --county <County>` copies it into an immutable snapshot.
3. Add an `ingestion:` block to that county's registry row describing the
   file's columns — adapter, field map, `delinquent_rule`, and
   `implied_decimals` if its amounts carry them.
4. `cli.py update --county <County>`.

No new pipeline is written. If the shape is not one the adapters know, that is
a reason to add an adapter, not to hand-roll a script.

## Limitations, stated

- **Coverage is 4 of 254 counties.** Everything else is `NOT_RESEARCHED` and
  the product must say so rather than implying taxes are current.
- **Tarrant is blocked on an identifier crosswalk.** Its roll keys on an
  11-digit tax account; ACRE's Tarrant apn is `14437-2-1` style. The crosswalk
  has to be built from `MASTER.DAT`'s Appraisal District Number before
  ingestion.
- **Dallas's file URL rotates weekly** (`trwfile.<n>.zip`), so the landing page
  must be re-read rather than the URL hard-coded. Not yet automated.
- **Penalty and interest are not separable in Dallas.** The file publishes a
  levy and a total; the difference is penalty, interest, court cost and
  abstract fee together, so `total_penalty_interest` is left null rather than
  filled with a subtraction the county does not publish.
- **The tax distress score is designed for, not implemented.** A score without
  transparent methodology is worse than no score.

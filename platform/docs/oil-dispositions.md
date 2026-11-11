# Where the oil and gas went: dispositions by reporting entity (2026-11-11)

The production store (`oil-production.md`) says what each lease and gas well reported producing. Form PR also asks
where it went, and the roadmap lists that beside production: by pipeline or truck, to a transmission line or a
processing plant, used on the lease, vented or flared. This store holds that record.

## Where from

The same dump (`PDQ_DSV.zip`, listed 2026-10-27), its `OG_LEASE_CYCLE_DISP` table: 48,872,690 monthly rows (9.4 GB), one
column a disposition code for each of the four streams, 100,985,418 volumes in all. `build_oil_dispositions.py` reads it
after `build_oil_production.py` has built the production store from the same dump, and writes
`data/oil/dispositions/`. Nothing goes to the network.

## What the codes mean

Every meaning is RRC's own, from the data dictionary of its manual for the dump (the Production Data Query Dump user
manual, on its Data Sets Available for Download page, read 2026-11-10), and is kept in `meta.json` under `codes`. None
is supplied from memory. A code here is the stream and RRC's two digits: `oil00` is oil moved off the lease by
pipeline and `oil01` by truck; `csg03` is casinghead gas sent to a processing plant; `csg04` and `gas04` are gas
vented or flared.

Three things the manual and the form do not say alike, recorded as found and not resolved here:

- **Flared and vented.** RRC's Form PR instructions of 2022-01-25 give gas two codes, 10 for flared and 11 for
  vented. The dump has one column, 04, which its manual calls "vented or flared", and it carries volume in every year
  through 2026. Flared cannot be told from vented in this store.
- **Code 07.** The manual calls the oil and condensate column 07 a legacy code "not used in current system". It
  carries volume in every year through 2026 (224,795 bbl of oil in 2025). The form's current codes 71 to
  75 ("Other": change of operator, road oil use, lease use, production lost to formation, other) have no column of
  their own in the dump.
- **Code 09 for gas.** The manual says RRC calculates it, 1.1 times the condensate reported, "to account for
  separation extraction loss", and that operators do not submit it. It is kept as a code like the others and is not
  part of the gas an operator reported disposing of: the check below leaves it out, and the gas adds up without it.

## What is kept

328,452 entities report a disposition. For each, and each code it ever reports, the volume by calendar year. By
month as well for four codes: gas vented or flared (`csg04`, `gas04`) and oil and condensate lost or stolen (`oil05`,
`cnd05`). The monthly detail of the other codes stays in RRC's dump: the whole table by month is as large as the
production store again (155 MB), and a year answers where a lease's oil and gas go; this store is
37 MB. The key is the production store's, RRC's lease or gas identification number with the dump's district
number (Ethan, 2026-11-10: lease and operator numbers kept, names never). No name is read, each line being split short
of the table's name columns, and no operator number is kept here: the production store has the operator by month.

An oil lease reports oil and casinghead gas, a gas well gas and condensate, and the table holds no other pairing.

## Closed and recent

As the production store, and on its dates: the years through 2024 are a closed history, one file a county, filed
under the county the production store files the entity under; the years after it are in `recent.json.gz`, rewritten
by every build. A later dump's change to a closed year or month is appended to `revisions.json`, the figure that was
and the one that is, and `oildispositions.py` applies it on read and marks a revised month. `--reclose` follows the
production store's.

## Reading it

`platform/etl/oildispositions.py`, at render time:

- `by_year(key)`: the entity's years, each a volume by code, revisions applied.
- `monthly(key, code)`: the months of a code kept by month.
- `flared(key)`: gas vented or flared by month, beside the gas the entity reported producing that month and the
  production store's state for the month.
- `what(code)`: RRC's words for a code.

## What it is not

A sale, a price or a revenue. Oil moved off a lease in a month is not that month's production, which sits in stock
until it moves. Gas reported vented or flared is what the operator reported under that code: not a measurement, and
not a finding that any of it was unauthorised. The authority an operator cites for flaring is in the form's remarks,
which the dump does not carry.

## Statewide, for scale

From the store's own year totals (`meta.json`, `statewide_by_year`):

| Year | Oil by pipeline, bbl | Oil by truck, bbl | Casinghead gas vented or flared, mcf | Gas well gas vented or flared, mcf |
|---|---|---|---|---|
| 1993 | 391,963,441 | 183,408,759 | 8,385,543 | 3,716,091 |
| 2000 | 249,868,636 | 149,972,691 | 10,008,619 | 1,462,406 |
| 2005 | 199,098,998 | 148,729,854 | 2,763,595 | 4,979,414 |
| 2010 | 166,076,528 | 199,867,263 | 5,990,012 | 2,952,997 |
| 2015 | 510,164,704 | 544,062,628 | 74,001,198 | 30,960,439 |
| 2019 | 1,094,505,088 | 429,802,443 | 147,987,133 | 57,626,833 |
| 2020 | 1,079,641,770 | 366,617,230 | 84,490,837 | 38,511,471 |
| 2021 | 1,115,102,065 | 323,646,304 | 64,871,618 | 19,148,880 |
| 2022 | 1,201,816,017 | 334,708,865 | 75,140,443 | 14,601,897 |
| 2023 | 1,329,448,215 | 318,334,546 | 108,214,987 | 16,128,818 |
| 2024 | 1,404,411,040 | 308,280,281 | 105,310,323 | 14,694,667 |
| 2025 | 1,437,528,657 | 286,971,366 | 95,135,714 | 16,785,558 |

## Checked

The ETL suite drives a synthetic dump through the production builder and this one: a lease's year by code, its flared
gas and lost oil by the month, the close on the production store's month, a row past the latest month dropped, no
name and no operator number in the store, a refresh's changes to a closed year and month logged and applied on read,
and the builder's refusal without a production store. On the store as built it holds the two stores to Form PR's own
rule, that the gas reported produced equals the gas reported disposed of: over 7,934 entity-years in Andrews,
Karnes, Midland and Reeves counties with every month filed, the two agree within 1% in 7,878. They are read from two
tables of the dump, so the agreement is a check on both. Apart from the suite, an independent pass over the table by
column and year gave the store's 1,226 statewide year totals exactly.

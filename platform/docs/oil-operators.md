# Operators by P-5 number (2026-11-11)

The production store (`oil-production.md`) keeps, with each month of a lease or gas well, the number of the operator
it was reported under. This store says what RRC's dump holds about that number, and what the number reported in the
last twelve months. The roadmap lists operator identity and history among the statewide layers; the history is the
production store's (`oilproduction.operators`), and this is the rest.

An operator here is a number. RRC gives every organization that files Form P-5 a six-digit number, and Ethan's
decision of 2026-11-10 is that lease and operator numbers are kept and names never. The organizations RRC lists
include sole proprietorships (its organization query form offers the type), so a name could be a person's; none is
read into the store, and nothing in it says who is behind a number.

## Where from

The same dump (`PDQ_DSV.zip`, listed 2026-10-27), its operator table `OG_OPERATOR_DW`, 78,413 rows, one an
organization; and the production store, for what each number reported. `build_oil_operators.py` runs after
`build_oil_production.py`, refuses a dump the production store was not built from, and writes
`data/oil/operators.json.gz` with its record `data/oil/operators.meta.json`. Nothing goes to the network.

## What is kept

By number, five columns as the dump holds them: the P-5 status code, the date of the last P-5 filed, the tax
certificate flag, the SB 639 flag and the financial assurance option code. The name is the table's second column and
may hold the separator, so each line is cut once from the left for the number and from the right for the columns
after the name. The table's record, e-file, creation and modification columns are not kept.

## What the codes mean, and what no document says

Every meaning is from an RRC document, named in `operators.meta.json` under `codes`, and none is supplied from memory.
Where no document read defines a code it is kept as the code it is, and the reader returns no meaning for it.

- **P-5 status.** RRC's P-5 Organization data set manual (ora001, October 2014) defines four: A, active, required to
  refile Form P-5 annually; I, inactive, and D, delinquent, both required to refile and not refiled, told apart by
  whether the organization holds specialty codes or activity indicators; and S, see remarks, not required to file.
  The dump also carries X (440 operators), H (9) and R (4), which that manual does not list. RRC's organization
  query form lists the statuses in words (Active, Active-Ext, Conditional, Delinquent, Division, Hearing, Inactive,
  Injunction, Revoked), nine words for seven letters, and no document read ties a letter to a word, so none is tied
  here. What the data shows of X, and no more than that: every one of the 440 is of record on a lease or gas well in
  the twelve months, every one's last P-5 was filed on or after 2025-03-12, and together they reported 17.1% of the oil
  and condensate.
- **Tax certificate.** The same manual: Y on file, N not on file, X not required, blank not requested.
- **SB 639.** The dump manual says only: "Indicates the SB639 status of the Operator." The flag is kept as it is;
  what Y and N mean is not said in any RRC document read.
- **Financial assurance option.** The dump manual calls the column the option code and describes option 1 as its
  example: the individual performance bond or letter of credit based on the total aggregate depth of the wells an
  organization operates, open only to organizations that are oil or gas operators and nothing else. RRC's summary of
  requirements for Form P-5 describes option 2, an amount set by the number of wells operated. The manual lists no
  code, so 01 and 02 are read as options 1 and 2 by their numbers, and 03, 41, 42, 99 and NS are kept undefined. Of
  the 3,499 operators that filed a month in the twelve, 3,055 are on 02, with 99.9% of the oil.

## What a number reported

From the production store's recent window, over the twelve months to its latest month (2025-09 to 2026-08), each month
under the operator it is under:

- the oil leases and gas wells whose latest month on RRC's cycle in the twelve is under the number, filed or not: it
  is the operator of record;
- the counties they are filed in;
- the oil, gas, condensate and casinghead gas of the months it filed, and how many such months.

A lease that changed hands inside the twelve months gives each operator the months it filed, so nothing is counted
twice and the operators' totals are the state's: 1,664,649,419 bbl of oil, 8,033,063,435 mcf of gas well gas, 338,290,568 bbl of
condensate and 5,731,274,428 mcf of casinghead gas. 8,453 numbers are of record on 241,859 leases and gas wells;
3,499 of them filed a month. The other 4,954 filed none: every month under their numbers is one RRC marks not
filed, though a lease one of them took over may have a month the operator before it filed. They are kept with zero
months and no latest month, which is not a report of zero production.

| P-5 status | Operators | Of record in the twelve months | Filed a month | Oil and condensate, bbl | Gas and casinghead gas, mcf |
|---|---|---|---|---|---|
| A (active) | 5,920 | 2,909 | 2,531 | 1,632,950,599 | 11,197,618,135 |
| X (not defined in a document read) | 440 | 440 | 419 | 342,797,022 | 2,313,914,057 |
| D (delinquent) | 4,970 | 1,960 | 416 | 18,693,215 | 129,980,212 |
| H (not defined in a document read) | 9 | 9 | 9 | 6,867,189 | 23,919,404 |
| I (inactive) | 66,891 | 2,984 | 123 | 1,631,962 | 98,906,055 |
| S (see remarks) | 179 | 148 | 1 | 0 | 0 |
| R (not defined in a document read) | 4 | 3 | 0 | 0 | 0 |
| All | 78,413 | 8,453 | 3,499 | 2,002,939,987 | 13,764,337,863 |

The ten largest by oil reported 50% of the state's, and the fifty largest 85%.

## Held to RRC's own table

The dump also carries RRC's production by operator and month (`OG_OPERATOR_CYCLE`, 3,746,768 rows). Every build reads
its twelve months and compares, operator by operator, the four totals there with the ones summed here from the leases
and gas wells. On this dump all 3,165 operators with a volume are equal in all four, and so are the state's totals.
The roadmap asks that operator transfers and reporting-entity changes create no duplicate production; this is that
check, made against RRC's own sums. A number that differs in a later dump is listed in `operators.meta.json`
(`held_to.differing`) and is a question about the dump or the builder, never settled by taking one figure.

## Reading it

`platform/etl/oiloperators.py`, at render time:

- `get(number)`: the number's P-5 record, each code with RRC's words beside it where a document defines them, and
  what it reported, with the window and the dump's date.
- `of_entity(key)`: an entity's operators, oldest first, each with the month it took over and its record.
- `means(kind, code)`: RRC's words for a code, or nothing.

## What it is not

A finding about any operator. A status is RRC's on the dump's date and changes with a filing; an inactive or
delinquent P-5 is a filing status and not a statement about a lease's wells. A financial assurance option says which
form of assurance is on file and nothing of an operator's means. An operator of record that filed nothing is a fact
about reports, not about production. And a number is not a person.

## Checked

The ETL suite drives a synthetic dump through the production builder and this one: a lease that changes hands gives
each operator its own months and the lease to the operator of record last; the month before the twelve is left out;
an operator of record that filed nothing has no months and no latest month; a name with a brace in it reaches neither
the store nor its record; a row that cannot be read and a dump the production store was not built from are refused;
an operator whose total in RRC's table differs is named by number; and the reader returns no meaning for a status the
manual does not list. On the store as built it recomputes the twelve months from the production store's recent window
and holds the operators' totals to it exactly, holds the count agreeing with RRC's table by operator, and finds every
key a six-digit number and every column a code of a letter or two, a date or nothing, so no name fits in the store.

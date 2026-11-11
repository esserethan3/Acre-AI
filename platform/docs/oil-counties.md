# Production by county, and a lease in more than one (2026-11-11)

An operator reports a lease whole, and the production store (`oil-production.md`) keeps it whole, filed under the
county most of its wells are in. Some leases have wells in two counties or more, and a county's production is the sum
of what lies in it. RRC's dump carries a county table for both questions, and its manual is plain about what the table
is: production "aggregated by lease and county in which the wells are located. This is an estimate only based on
allowables and potentials."

So this store keeps two things apart. A lease's months are a report. Its split between counties is RRC's estimate.
Nothing here changes a lease's total, and every answer that rests on the split says it is an estimate.

## Where from

The same dump (`PDQ_DSV.zip`, listed 2026-10-27): its table of production by lease and county
(`OG_COUNTY_LEASE_CYCLE`, 77,212,240 rows, 12.8 GB), its table by county (`OG_COUNTY_CYCLE`) and its county list.
`build_oil_counties.py` runs after `build_oil_production.py`, refuses a dump the production store was not built from,
and writes `data/oil/counties/`. Nothing goes to the network.

## What is kept

- `entities.json.gz`: for each of 383,139 entities, the county or counties RRC puts it in, the one holding most of
  its production first. 375,569 are in one county, 7,493 in two, 74 in three and 3 in four or more.
- `split.json.gz`: for the 7,570 entities in more than one county, each county's volumes by calendar year, the
  streams an entity of its kind reports (an oil lease oil and casinghead gas, a gas well gas and condensate).
- `months.json.gz`: each county's months since January 1993, from RRC's own table by county.
- `meta.json`: the counts, RRC's county list by number, and the checks below.

RRC numbers its offshore areas beside the counties, so a county number is not always a county. The entities lie in
254 county numbers: 241 of the state's 254 counties and 13 offshore areas. 242 of the 254 have a
volume in RRC's table by county; the others have entities and no volume in any month.

The key is the production store's, RRC's lease or gas identification number with the dump's district number (Ethan,
2026-11-10: lease and operator numbers kept, names never). No name is read: each line is cut short of its name
columns, the county's among them, which the dump's own county list gives by number. No operator or field number is
kept. A county's name is the name of a place and is kept in the county list as RRC prints it. For an offshore area the
list's FIPS column repeats RRC's own number, which is no FIPS code, and none is kept for it.

## Held to the other tables

Every build makes these comparisons and records them in `meta.json`:

- **A split must add up to the lease.** Each entity's four totals over all its counties, against the same entity's
  totals in the production store, which is read from the lease table: 383,102 of 383,139 are equal in all four
  streams. 10 are not, and the record lists each with what it is short by. All 10 are short by exactly the
  figures the lease table carries on months it flags not filed, which the production store keeps as it finds them.
  Read row by row on 2026-11-11, they are ten gas wells with one such month each, January 2022, a month the county
  table has no row for; in every other month the two tables agree.
- **The entities one table holds alone.** 27 entities are in the county table and not the lease table, and
  3,700 are in the lease table and not the county table. None of either has a volume. Read row by row on
  2026-11-11, the 27 are gas wells whose only rows, a year's twelve months or a single month, are flagged not
  filed with nothing in them.
- **A county's months.** Summed here from the county table's rows, against RRC's own table by county:
  102,616 county-months equal and none differing, every month since January 1993 for each of the 254 county
  numbers.
- **The county itself.** The production store files an entity under the county most of its wells' API numbers carry.
  382,451 entities are filed under one of the counties RRC gives them and 631 under another; 30 the
  production store could file under no county, having no well on file, have a county here.

One more comparison was made by hand on 2026-11-11 and a part of it is in the test suite. RRC's table by county and
its lease table are two tables of one dump, so for a county number every one of whose entities lies wholly in it, the
county's months must be the sum of those entities' own months in the production store. There are 49 such county
numbers, and the two agree in every one of their 10,938 county-months with a volume.

## Reading it

`platform/etl/oilcounties.py`, at render time:

- `counties_of(key)`: the entity's county numbers, the one with the most production first.
- `split(key)`: for an entity in more than one county, each county's volumes by year. An estimate.
- `shares(key, stream, since=None)`: each county's part of the entity's volume of a stream, flagged as resting on
  RRC's estimate; an entity in one county has the whole and no estimate.
- `entities_in(county)`: every entity RRC puts in a county, wholly or partly: the list a county's account starts from.
- `county_months(county)`: the county's months, from RRC's own table.
- `county_name(county)`: RRC's name for a county number, a county or an offshore area.

## What it is not

A report by county: operators do not file one. Where a lease's wells are in more than one county the split is RRC's
estimate from allowables and potentials, and a county's months include those estimates. It is not the county a tax
roll or a deed puts a tract in, and not a sale, a price or a revenue.

## Checked

The ETL suite drives a synthetic dump through the production builder and this one: a lease in two counties listed
with both, the larger first, and split by county and year; an entity in one county with no split; an entity with no
well on file placed; the cycle's coming month dropped; no name and no operator number in the store; a split that does
not add up to its lease named by key with what it is short by, and a county whose month is not RRC's own named by
number; a closed month the production store logs as revised read as revised; a gas well short by exactly the figure
on a month flagged not filed listed apart; an entity each table holds alone counted, with no volume; and an offshore
area counted as one. On the store as built it holds the record's counts to the files, repeats the comparison of a
county's months with its entities' own on five county numbers whose entities all lie wholly in them, and finds every
key an entity key or a county number.

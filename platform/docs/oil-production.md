# Oil and gas production by reporting entity, month by month (2026-11-10)

The oil-and-gas roadmap Ethan shared on 2026-11-10 names production history the first thing to verify. The wells store
(`data/oil/wells/`, 2026-11-09) already carried each well's production as summaries: cumulative, the first 6, 12 and 24
months, the last 12 and the peak. What it did not keep was the month-by-month record, the reporting entity behind each
figure, or the operator that reported it. So a decline could not be read, a month not filed looked the same as a month
of nothing, and a total over wells could not count a lease of several wells once. This store holds the record itself.

**Ethan's decision, 2026-11-10.** RRC's lease and operator numbers are kept; names never. The wells store had dropped
both, because a lease or field is often named for a landowner. Those names still are not read: an operator here is its
RRC (P-5) number and a lease its RRC number.

## Where from

RRC's Production Data Query dump (`PDQ_DSV.zip`, listed 2026-10-27, downloaded 2026-11-09, 3.7 GB, held under
`data/water/raw/rrc_pdq/` and fetched by `build_oil_wells.py --fetch` under the network rule). Two of its tables:
`OG_LEASE_CYCLE` (79,374,069 monthly rows, 12.9 GB) and `OG_WELL_COMPLETION` (each well's API number on the entity it
reports on now). The wells on an entity also come from RRC's Full Wellbore file (`dbf900.txt.gz`, held for
`build_protection_depths.py`), whose completion segments name every lease or gas identification number a well bore has
reported on, a lease it has since left among them. `build_oil_production.py` reads them and writes
`data/oil/production/`; nothing goes to the network.

## What an entity is

Texas reports production by reporting entity, not by well. An oil lease may hold many wells and reports them together;
a gas well reports alone. The key is RRC's own, as the dump files it: `O-10-012345` is an oil lease, 012345, in the
dump's district 10, and `G-09-123456` a gas well's identification number in its district 09. The dump numbers RRC's
districts its own way, so 10 is RRC's District 08 and 09 District 7C; `meta.json`'s `districts` maps each from the
dump's own district table.
386,812 entities: 164,247 oil leases and 222,565 gas wells; 386,319 carry at least one well's API number, from
806,635 well-to-entity links in the completion table and 226,728 more from the wellbore file. The table lists a
well only where it reports now, so without the file a lease whose wells had all moved on had none, and a well's months
there could not be found from its API number. A lease's production is the lease's. It is never split among its wells, and `oilproduction.total` counts each entity once.

## What a month is

`OG_LEASE_CYCLE` holds a row for every month of an entity's reporting cycle, with RRC's flag for whether the month's
report was filed: 65,185,227 rows filed and 14,181,927 (17.9%) not. A month filed with nothing produced is 0. A month not filed is
not a zero: its volumes are null and its state is N. A month with no row is outside the cycle (`-`). Each entity's
months are a string of those states from its first row on, and one array per stream it ever reports: oil and
condensate in barrels, gas and casinghead gas in thousand cubic feet, as RRC holds them, an adjustment's negative figure
included (0 such figures). The operator number is kept with each month it changed, so a transfer reads as the
month a new number took over. 181 months not filed carry a figure anyway, and keep it; 6,915 rows carry no
flag at all and are kept with their state `?`. The table also carries the reporting cycle's coming months, not filed or
filed at nothing: the 713,915 rows past 2026-08, the latest month any entity reported production in (the wells
store's latest month by the same rule), are not reports, and the build drops them.

## Closed and recent

RRC revises: a late report fills a month that read not filed, and a correction replaces a figure. So the months
through 2024-12 are a closed history, one file a county (`closed/<county code>.json.gz`, by the county most of the
entity's wells are in; `000` for an entity with no well on file), and the months after it one recent window
(`recent.json.gz`, 2025-01 to 2026-08). An entity stays in the county its closed history is filed under until
`--reclose` files it afresh, so a well added to a lease in another county never moves its history out of the file it is
in. A build rewrites the recent window from the dump. Every later build compares
the dump's closed months with the closed history and appends each difference to `revisions.json`: the entity, the
month, the state and figures that were and those that are, under the dump's own date. A corrected month is recorded,
never overwritten in silence; `oilproduction.series` applies the latest revision and marks the month revised, and a
month the closed history did not hold (a row RRC added late) is put in its place, its operator not logged.
`--reclose` moves the closed history to December two years before the latest month, rewriting it from the dump, about
once a year. The split is for git as much as for the record: the whole history is 155 MB gzipped, so a monthly
rewrite would add that much to the repository each month, where the recent window is 10.3 MB. Every file is
gzipped with no name or time in its header, so a county whose history did not change writes the same bytes.

`index.json.gz` lists every entity with its county, first and last month, how many months were filed and not, and its
wells' API numbers. Where every other bore on file for an entity was plugged before its first month on file with
production, by the bores' own records in the Full Wellbore file, it names the one left as the entity's
`sole_producer`, beside that month (`first_produced`): the entity's months on file are that bore's alone. Where they
were all plugged by a later month, it names under `sole_from` the bore left and the month after the last of their
dates plugged (`from`), where that month falls after the entity's first month on file with production and not after
its last: the entity's months from then are that bore's alone. Neither names a bore that was itself plugged, by the
same records, before the entity's last month on file with production: the entity filed production after its one bore
left was gone, so its file does not hold every bore that produced for it. The wells store reads both rules by the same
functions (`oilfield-water.md`, 2026-11-12).

## Reading it

`platform/etl/oilproduction.py`, at render time:

- `series(key)`: every month of the entity's cycle, its state, the four volumes and the operator number, revisions
  applied.
- `entities_of(apis)`: the entities those wells report on, each with all of its wells, so a well on a lease of several
  is seen as one of them. A well can report on more than one entity in its life, an oil lease and later a gas well's
  identification number, or a lease it was moved to; each is returned.
- `total(apis, last=12)`: the entities' own last 12 months reported, each entity once, with how many entities and
  wells were summed and how many months not filed were passed over. Never a well's share of a lease.
- `operators(key)`: the operator numbers the entity reported under, with the month each took over.
- `alone_on(api)`: the entities whose months on file are that bore's alone: each it is the only bore on file for,
  and each whose index names it as the sole producer.

## What it is not

What operators reported to RRC, as RRC holds it on the dump's date: not a sale, revenue, an allocation to wells, a
reserve or a forecast. RRC's own note on the dump applies: a month's report lags the month, and figures are revised.

## Checked

The ETL suite drives a synthetic dump through the builder: rows out of order come back in month order, a month not
filed is null and a month filed with nothing 0, an operator number keeps the month it took over, the cycle's coming
months are dropped, and no lease, operator or field name reaches the store, a brace inside a name included. A second
build with a corrected month and a late-filed one logs both, leaves the closed history as it was, and the reader
applies them; two wells of one lease total the lease once. A synthetic Full Wellbore file puts on a gas well's
identification number a well its own filings name and the completion table no longer does, and a refresh that gives an
entity a majority of wells in another county leaves it in the county its history is filed under. Another gives a lease
whose two other bores were plugged before its first month on file with production a sole producer, and four leases
none: one whose other bore's W-2 reached RRC after its plugging, one whose other bore was plugged in the lease's first
month, one whose other bore has a plugging record its root does not mark, and one every bore of which was plugged
first; the narrow pass (`--sole-producers`) marks the same from the store as held. A third names, on a lease whose two
other bores were plugged later, the bore left from the month after the later of their dates plugged, and on five
leases none: one whose bore left was plugged itself before the lease's last month with production, one whose two bores
were plugged in one month, one with a bore re-entered after its plugging, one whose other bore was plugged after the
lease's last month, and one whose other bore was plugged before its first month and whose producer before its last,
which names no sole producer either. On the store as built, 100 wells among the first forty with production of their
own in Andrews, Ector, Karnes, Midland, Reagan and Upton counties report only on entities no other well is on, and
each has here, summed over those entities, the wells store's cumulative volumes and first month. The two stores are
built from the same dump, and the suite holds them to each other: a refresh rebuilds both. The check's first run found
two of those wells at twice their production in the wells store, which summed a lease once for each time a well's
filings named it; that store was corrected the same day (`oilfield-water.md`, "A lease a well's filings name twice is
one lease"). The store holds no name: once its keys and nulls are taken out, its only letters are an entity key's O
and G and a month's Y, N or ?.

## Next

Three stores are built from the same dump after this one: where each month's oil and gas went, gas vented or
flared among it (`oil-dispositions.md`); what RRC holds about each operator number, with what the number reported in
the last twelve months (`oil-operators.md`); and the county or counties each entity's wells are in, with RRC's
estimate of how a lease in more than one county divides between them (`oil-counties.md`). EIA's prices by month are a
store of their own, for context (`oil-prices.md`). With these the statewide layers Ethan set as the bar for the
Martin County proof of concept are in place. A reporting entity's dossier reads them together, and five Martin County
entities chosen by rule are held to the dump a second time, row by row (`oil-dossier.md`).

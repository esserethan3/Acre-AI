# Prices for context: EIA's Texas first purchase price, WTI and Henry Hub, by month (2026-11-11)

The roadmap's economics module names the U.S. Energy Information Administration as the source of "benchmark market
context", and sets the limit in the same breath: a market benchmark price is not a realized net price, and reported
production is not profit. This store is that context and nothing more: three of EIA's monthly series, so a lease's
month in the production store (`oil-production.md`) can be set beside what oil and gas were quoted at that month.

## The three series

| Series | EIA's title | Unit | From | Latest month | Its figure | EIA's release |
|---|---|---|---|---|---|---|
| `texas_first_purchase` | Texas Crude Oil First Purchase Price | Dollars per Barrel | 1977-07 | 2026-08 | 80.77 | 2026-11-02 |
| `wti` | Cushing, OK WTI Spot Price FOB | Dollars per Barrel | 1986-01 | 2026-10 | 102.07 | 2026-11-04 |
| `henry_hub` | Henry Hub Natural Gas Spot Price | Dollars per Million Btu | 1997-01 | 2026-10 | 2.99 | 2026-11-04 |

- **Texas first purchase price.** EIA's own survey, Form EIA-182. EIA's words for a first purchase: "An equity (not
  custody) transaction involving an arms-length transfer of ownership of crude oil associated with the physical removal
  of the crude oil from a property (lease) for the first time." The reported cost is "the actual amount paid by the
  purchaser, allowing for any adjustments (deductions or premiums) passed on to the producer or royalty owner", and
  the price "represents the average price at the lease (or wellhead) at which domestic crude oil is purchased". Of the
  three it is the one nearest a Texas lease: an average over the state, every grade and every lease.
- **WTI at Cushing.** The spot price of West Texas Intermediate at Cushing, Oklahoma, the marker other crude streams
  are priced against.
- **Henry Hub.** The spot price of natural gas delivered at the Henry Hub in Louisiana, by the million Btu.

There is no gas series like the first. EIA's monthly page of Texas natural gas prices, read 2026-11-11, lists a
citygate price and the prices residential, commercial, industrial and electric power customers paid, and none at the
wellhead.

## Where from, and how it is read

Each series is one page of EIA's, its monthly history table. `build_eia_prices.py` fetches the three pages under the
network rule (a refusal is never retried), keeps each as served under `data/water/raw/eia_prices/` (git-ignored) with
its URL, sha256 and dates, and writes `data/oil/benchmark_prices.json`. A page is read only if it is the table
expected: titled with the series' own words and unit, headed Year and the twelve months, a year a row with none
skipped, and the months with a price one unbroken run from the series' first month, so an empty cell is only a month
before the series began or one not yet published. No price may be for a month that was not over on the page's own
release date. Anything else stops the build with nothing written.

## Whose figures these are

EIA's Copyrights and Reuse page, read 2026-11-11: "U.S. government publications are in the public domain and are not
subject to copyright protection. You may use and/or distribute any of our data, files, databases, reports, graphs,
charts, and other information products that are on our website", with an acknowledgment that includes the publication
date; the store carries the line, "Source: U.S. Energy Information Administration (Nov 2026)". The same page adds that resources "contributed or licensed by private
individuals, companies, or organizations" may be protected.

That matters for two of the three. EIA's definitions pages, read the same day, give the first purchase price as its
own survey, the Henry Hub spot price's source as "Refinitiv, an LSEG business", and no source for the petroleum spot
prices. So the two hub series are EIA's monthly figures drawn from a private vendor's daily quotes. Only EIA's monthly
figures are kept, never a daily quote, and each series carries where EIA says its figures come from (`figures_from`).
**For Ethan to decide:** whether the product shows the two hub series at all. The first purchase price stands on
EIA's own survey either way, and dropping the other two is a two-line change to the builder.

## Revisions

EIA says a first purchase price for the current month is preliminary and the month before may be revised. A build
over an earlier store records each month whose figure changed, the figure that was and the one that is
(`meta.revised_from_the_store_before`), and stops if a month the store holds is gone from the page.

## Reading it

`platform/etl/oilprices.py`, at render time:

- `price(series, month)`: the figure, in the series' own unit, or nothing for a month EIA has not published. The
  nearest month's price is never carried over.
- `at(month)`: the three series for a month, each with its unit and EIA's title, with EIA's release date, the
  acknowledgement and the store's own limit.
- `latest(series)`, `series(series)`.

## What it is not

What any lease's oil or gas sold for. The hub prices carry no basis differential, gravity or quality adjustment,
transport or marketing charge, tax or royalty. The first purchase price is a statewide average, not a lease's price.
Gas is priced by the million Btu and RRC reports gas by the mcf; the store converts neither to the other. Reported
production times any of these is a context figure, never revenue or profit.

## Checked

The ETL suite reads synthetic pages through the builder: a page's months as printed and its release date; a month
missing inside the run, a year skipped, a cell that is not a number, another table's title, a series starting
elsewhere, a price for a month not over, a table not by month and a page with no release date each stopping the
build; the store's dates and acknowledgement; a later page's revision recorded and a lost month refused; and the
reader returning nothing for a month a series has not reached. On the store as built it holds each series to an
unbroken run of months from its first, and finds both hub prices for the production store's latest month. Apart from
the suite, every month of every series was held to the workbook EIA publishes for it: 1,438 months, all equal.

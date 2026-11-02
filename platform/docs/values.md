# The value ledger and the market feed

Texas is a non-disclosure state: no sale price is public. The figures a
buyer sees on a tract come from four places that mean four different
things, and the platform keeps them apart — on the site page, in the
memo, and in what the budget and the residual read. Nothing is averaged;
every figure names its kind and its source.

## The four kinds

| Kind | What it is | Where it comes from | Verified? |
|---|---|---|---|
| **Assessed** | the district's value for taxation — a floor a seller will not go under, not a price; and, on open-space land, the appraiser's market value behind the 1-d-1 appraisal | the appraisal roll (`parcel.land_value`) and the district's own roll export (`parcel.ag_market_value`, `platform/docs/taxroll-sweep.md`) | a public record, yes — of a valuation, not a sale |
| **Asking** | what a seller asks, not what a buyer pays; a listing goes stale and a price is negotiated | a licensed feed or a hand entry, with its source, its date and its licence | never — an ask is not a transaction |
| **Transaction** | a closed sale of this parcel, and the comparable closed sales near it with their dates and distances | a licensed feed (a title company's closing statements, a brokerage's export) or a hand entry from a recorded instrument | verified when it rests on a licence or a recorded instrument (a deed, a title or closing document, the county clerk); reported otherwise, and said so |
| **Modeled** | Acre's own figures — the assessed-to-market estimate (an assumed factor, said so), the roll neighbours' implied value, the residual land value (the most the program can pay, `platform/docs/costs.md`) and the USDA pasture average (the floor raw dirt fetches) | arithmetic on the roll, the budget and a state average | no — assumptions, labelled |

`platform/etl/values.py` builds the ledger from the record, the parcel's
market facts, the price card and the residual: a list of entries, each
with its kind, label, value, per-acre figure, date, source, licence, basis
and verified flag; a summary with the price card's evidence tier, a
headline ("asking $8.82M · last sale $5.00M (2019-03) · 3 closed comps —
evidence tier CLOSED_SALES") and where the named price stands against the
central residual ("the asking price ($8.82M) sits under the central
residual ($12.00M) — the program carries it"); and the facts, one line per
kind, that the memo carries. When there is no listing, no sale and no comp
on file, the ledger says so in a line rather than filling the gap with the
model.

## The feed

Market facts reach the platform two ways, both under a source and a
licence, never as a guess:

- **A licensed feed as CSV.** The Data page's *Licensed feed* card (an
  admin or analyst) or the command line —
  `python3 platform/etl/market_import.py sales.csv --county Llano --source "Title company" --licence "licensed:title-2026" --kind sales` —
  reads asking prices (`apn, asking[, date, acres]`), closed sales
  (`apn, price, date[, acres]`) or comparable sales
  (`apn, price_per_acre, date, acres[, distance_mi]`; comps hang off the
  subject parcel's apn). The page's import stores each row as the
  workspace's own market facts (`market_facts` in the portal database);
  the command line writes the operator's file,
  `cad_local/<County>.market.json` (gitignored — licensed data never
  enters git), which the portal re-reads whenever it changes on disk. Rows
  without an apn or a number are rejected and named.
- **A single fact by hand.** The site page's Price card takes an asking
  price, a closed sale of the parcel or a comparable closed sale with its
  price (or price per acre and acres), its date, the miles away, the source
  and the licence. A fact without a source, a sale without its date, a
  comp without its acres and a price that is not a number are refused.

The workspace's facts are laid over the operator's file — the newest
asking and last sale win, the comps are unioned — and stay in the
workspace: a licence granted to one customer never shows to another.

## Where it reaches

- **The price card** (`platform/etl/pricecard.py`) takes the best evidence
  for its tier: closed comps set the comparable implied value (tier
  `CLOSED_SALES`, the score uncapped); an asking price sets the estimated
  acquisition (`ASKING`, capped at 85); the roll alone gives an assessed
  comparison (`ASSESSED`, capped at 70).
- **The budget's land line and the residual** (`platform/etl/costs.py`)
  read the card's estimate, so an asking price prices the land at the
  asking ±10–20% and the residual is placed against it; the underwriting's
  default offer follows.
- **The site page.** Under the Price card: the ledger as a table (kind,
  figure, value, per acre, date, source with its licence and, for a
  transaction, verified or not), the headline, the residual comparison,
  the workspace's facts on file with a remove button, and the form to add
  one.
- **The memo.** Section 13 carries the ledger after the card, with the
  headline and the residual line.
- **The API.** `GET /api/site/{county}/{apn}/values.json`;
  `GET /api/site/{county}/{apn}/market` (the workspace's facts, the
  operator's file, the merged view); `POST /api/site/{county}/{apn}/market`
  (`kind` asking | sale | comp, `price` or `price_per_acre`, `acres`,
  `date`, `distance_mi`, `source`, `licence`); `DELETE /api/market/{id}`;
  `POST /api/market/import` (`county`, `kind` asking | sales | comps,
  `source`, `licence`, `content_b64`, 5 MB).

## What it is not

An appraisal or a bid. A closed sale is a fact about one day and two
parties; a comp's median is a summary of a few of them; an asking price is
an opening; the roll is a tax figure; the residual is what a program could
pay, not what a seller will take. The ledger's job is to let a reader see
which figure is which and where each came from — and the memo says which
kind it is quoting every time.

Tests: `platform/etl/test_etl.py` ("value ledger") builds the ledger on
the roll alone and with a listing, a deed-record sale and three licensed
comps, and checks the entries, the tier, the residual comparison, the
verification rule and the facts; `platform/portal/test_portal.py` adds an
asking price and three comps by hand, imports a CSV of closed sales,
checks the card, the ledger, the budget's land line, the memo, the
validation and the removal.

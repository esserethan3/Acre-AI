# Production

Two layers, each saying what it is.

1. **The wells store's summaries** (`data/oil/wells`, oil-wells-12): each bore's production summed from the
   Commission's Production Data Query dump listed 2026-10-27 (January 1993 to 2026-08), months flagged filed only.
2. **The months themselves** for an area (`platform/subsurface/prodmonthly.py`), read from the newer dump held on
   this machine (listed 2026-11-27, extracted by the Commission 14-NOV-26, January 1993 to 2026-09) and kept small in
   `data/subsurface/production/<name>.json.gz`. The analytics (`platform/subsurface/production.py`) work on these.

Where the two differ, the months are the newer: the Commission restates a lease's months between dumps. One case
here: 42-317-44896 was moved onto a lease of its own (O-10-064580) with its history from 2023-07, so the older
store still counts its oil in the shared lease O-10-059378.

## The extract

    python3 platform/subsurface/prodmonthly.py --name martin-sec70 --lat 32.42992 --lon -101.890252 --miles 3

It takes every bore the scene builder could draw for a radius up to `--miles` (its candidate box, 1.6 times the
radius), finds each bore's leases in the Commission's well-completion table (OG_WELL_COMPLETION), and reads those
leases' months from OG_LEASE_CYCLE. For Section 70: 1,518 bores in the box, 1,203 on 571 leases, 515 leases with
months, 75,944 filed months; 419 KB compressed; 2 minutes on this machine.

Rules (the wells store's own, `platform/bulk/oil_sources.py`, so the two agree):

- a month counts only where its report is flagged filed. A figure the table holds for a month not flagged filed is
  listed under `unfiled_with_a_figure` and never summed;
- months after the dump's newest production month are the coming cycle's, not reports, and are not read;
- volumes as reported: oil and condensate in barrels, gas well gas and casinghead gas in thousand cubic feet;
- produced water is not in Texas production reports: it is unavailable, never nought;
- kept: lease keys, by month the operator's Commission number (P-5) and the field number (as runs), the months.
  Never kept: the district, lease, operator and field names on each line (the split stops before them) and the
  well-number column.

**Reconciled with the store**: for every bore the store calls its own production from one lease, the months held
through the store's latest month (2026-08) were summed and compared: 210 identical, 1 within 1 per cent, none apart.

## A bore's basis

| Basis | When | What is shown |
|---|---|---|
| well | the bore has a lease or gas well id of its own | its months, figures, per-foot figures, fitted curves |
| lease | every lease it is on has other bores | the lease's months, once, marked shared; no per-foot figure, no fit |
| allocated | a horizontal on one shared lease | a model: the lease's months given out by three rules (below) |
| unavailable | no filed month for its leases | said as such; never nought |

A bore with a lease of its own and also a shared one: its own lease's months are its figures; the shared lease is
listed under `also_on` and never added. Where its own lease starts after its months on the shared lease, the first
months are not its own lease's first and are not said as such (`own_months_start_late`).

A bore on production before the dump begins (January 1993), by its first month or its completion date, has no
"first months", no peak and no fitted decline: its months here are a later part of its life (`before_the_dump`).

## Figures from the months

Cumulative oil, gas, condensate and casinghead gas; oil and condensate together ("liquids"); barrels of oil
equivalent at 6 mcf a barrel (an energy convention, said); the first 1, 2, 3, 6, 12 and 24 calendar months from the
first month with production, said as about 30, 60, 90, 180 and 365 days, with the first month possibly partial; the
best month of the first twelve, with its average daily rate (the month's volume over its days, said as an average);
the last twelve months; gas-oil ratio to date and over the last twelve months; condensate yield for a gas well; shut-in
runs (filed months of nought), months with no filed report (unknown), and nought since a month; water cut from the
latest filed well test (W-10 or G-10), said to be a test's and not a volume; per 1,000 completed feet (the gross
perforated interval where the completion filing gives both ends, else the lateral length on file, said which) on a
"well" or an "allocated" basis only.

## Decline curves (modelled)

Arps' exponential, harmonic, hyperbolic and modified hyperbolic curves, fitted by least squares on the logarithm of
the monthly average daily rate of oil and condensate (a month's error is a share of it), from the best of the first
twelve months with production; months of nought are left out of the fit. Bounds: b from 0.01 to 2; the initial
nominal decline from 0.0001 to 50 a year.

Each fit carries: qi, Di, b, the first-year (effective) decline, R² on the logarithm, the typical miss as a share of
a month's rate, AIC for comparing the four, standard errors from the fit's Jacobian, any parameter at its bound, and
a grade: "weak" where R² on the logarithm is under 0.5 or a parameter other than b's floor sits at a bound (b at 2,
or qi or Di), "fair" under 0.75, else "good". A weak fit is shown and said to be weak, and is left out of colours
and group figures. Only a "well" basis with at least 12 months from the peak is fitted. In the Section 70 scene: 8
good, 8 fair, 2 weak.

The forecast adds the curve's months to the reported ones until the rate falls to 5 barrels a day or 30 years from
first production (both assumptions, stated on every result); the modified hyperbolic turns exponential at a terminal
decline of 8 per cent a year (an assumption). The result is "modelled recovery": a research estimate and never
reserves. On request, a residual bootstrap (200 resamplings of the fit's monthly misses) gives the P90, P50 and P10
of the modelled recovery; it measures the fit, not the rock.

**Checked**: on a synthetic hyperbolic series (qi 800 bbl/d, Di 2.0, b 0.9, 36 months) the fit recovers qi to 1 per
cent, Di to 2 and b to 0.03, with R² above 0.999, and AIC prefers it to the exponential. The modified hyperbolic is
continuous where it turns exponential, and its decline there is the terminal rate (the suite holds both).

In the Section 70 scene (1.5 miles): 18 bores fitted; the 2022-23 horizontals' first-year declines run 71 to 88 per
cent.

## Allocation (modelled)

Texas takes oil by lease; 113 of the 144 drilled horizontals within 3 miles of Section 70 share a lease with a bore
not plugged before their completion. For a horizontal on one shared lease, the lease's months are given out among
the bores on production that month (completed by then, not plugged, not yet moved to a lease of its own) by three
rules:

- by the latest filed well test's oil (gas for a gas well); equal shares in a month where a bore has no test above
  nought;
- equal shares;
- by completed length (the median of the others where a bore has none).

Every rule adds back to the lease's months to rounding (checked on every allocation: the largest miss on the Section
70 leases is 5e-10 barrels). The spread between the rules is shown as the allocation's uncertainty. A month no bore
is on record as producing in stays unallocated and is counted. The operator's own allocation is not public here;
this is a model and is labelled one wherever it appears. In the Section 70 scene: 40 shared-lease horizontals.

## Groups, type curves and operators

- **Comparable groups** (`/production/compare`): the drilled horizontals by landing unit, completion year, lateral
  band or operator number, each figure as P90, P50 and P10 with how many bores it has. Per-foot figures come from
  well-basis bores only; a lease-basis bore is counted, never given the lease's production.
- **Type curves** (`/production/typecurve`): by calendar month from first production, the P90, P50 and P10 of
  monthly oil and condensate (a thousand completed feet's, where asked), with the number of bores reporting each
  month; filters by landing unit, completion years and lateral length. A shared lease's months are left out.
- **Operators** (`/operators`): the scene's wells by the operator number their lease reports under now (P-5):
  wells, horizontals, wells under the property, leases, the leases' oil and gas (each lease summed once, never once
  a well), completions by year, landing units, and the median first twelve months a 1,000 ft of their own-lease
  horizontals. Numbers only; a person can look a number up in the Commission's organization query.

## Operators statewide (`platform/subsurface/operators.py`)

A profile of every operator number, statewide, built from the stores the repository already holds (the production
store's months with the number that reported each, the operator store's P-5 codes, the wells store's bores) by
`python3 platform/subsurface/operators.py --build` into `data/subsurface/operators/`: 23,592 numbers in about three
minutes (1.3 GB at its peak). Numbers only: no name is read, kept or returned.

- Production: every filed month to the number that filed it, so a lease that changed hands gives each number its own
  months; the numbers' years add up to the state's, and every one of the 8,453 numbers' twelve months to 2026-08
  equals the operator store's own reading (none differs). A month not filed is not credited.
- Standing: current where the number is the operator of record of a lease or gas well on RRC's cycle in the twelve
  months (8,257 numbers), historical otherwise; RRC's P-5 status code beside it, with a meaning only where an RRC
  document gives one.
- Bores: 722,254 bores on a lease or gas well with months; 583,928 with a number of record now, 138,326 with the
  last number before their lease left the cycle. Against the Section 70 area's own extract, 92 of 93 bores carry the
  same number; the one apart is on a lease that stopped filing in 2005 but stayed on the cycle under a later number
  until 2013, and the extract keeps the last filed month's number.
- The bores' figures: completions by year, perforated length, FracFocus water and proppant a foot, fluid systems,
  first twelve months a 1,000 ft for horizontals on a lease of their own, plays, and landing by filed tops (only
  where the filing gives a top below the FracFocus depth too; otherwise counted as not read). A number may not have
  drilled a bore it operates now.
- Water sources, as filed: the FracFocus jobs with base water on a number's bores (joined by API number to
  `data/water/fracfocus_tx.json.gz`), how many file a FracFocus 4.0 water-source table, and each category's share of
  the water those tables cover, each table weighed by its job's water; a table short of 100% shows the rest as not
  stated. 1,149 numbers have such jobs on their bores (105,477 jobs), 346 of them at least one table (10,923
  tables). A job with no table is unknown, never taken as fresh water; the operator card says so, and the comparison
  sets the produced-water share of two numbers side by side, empty where no table is filed.
- Transfers (741,675 changes of the number of record), counties first filed in the last 36 months (expansion), and
  the share of active bores in the largest county (concentration). Corporate relationships are not in any record
  held; permits carry no operator number.

In the viewer: the operator numbers in the production tab open a profile (standing, P-5 code, key figures,
production and completions by year, counties, landing, recent activity); `Show only its wells in 3D` sets the new
Operator filter; `Follow this number` adds it to the workspace's watchlist, which lists the completions and
transfers the stores hold since the date and keeps items marked seen apart; `Compare` sets two numbers side by side.
Nothing is sent.

## In the viewer

The inspector draws a well's months (log or linear, monthly or cumulative), the fitted curves dashed, the
allocation's share dashed with the rules' spread as a band, and completion, frac and first-production marks; a table
of the four fits; the bootstrap spread on request. Colour modes: a well's own oil to date, first twelve months,
either a 1,000 ft, oil in the timeline's month, gas to date, in the first twelve months and in the timeline's month
(gas-well and casinghead gas together, unknown when either part is), gas-oil ratio, water cut (test), first-year
decline (fitted), modelled recovery, operator number; percentiles within the whole scene, a landing unit, a
completion year or a lateral band, with the group sizes on the legend; shared-lease wells are coloured by their
modelled allocation only when the viewer asks. A filter keeps the top or bottom quarter or tenth of a numeric
colouring alone, by the same percentile within the same group, the wells without a value hidden and said so, kept in
views and stories. The production tab holds the groups, the type curve, the operators and every well's figures on
its own basis.

## Economics on stated assumptions (`platform/subsurface/economics.py`)

A research scenario, never a valuation, a reserves report, an offer or engineering-certified economics. Every price,
differential, cost, interest and rate is an input the person states; one left blank takes a labelled example, and the
result lists the examples still in use. Two defaults rest on something else and say so: Texas's production-tax rates
(4.6% of oil's market value, Tax Code 202.052; 7.5% of gas's, 201.052), and the gas-oil ratio, the bore's own over
its last twelve reported months (a type curve's: its comparables' median over their first twelve).

- **A well on production** (`POST /economics/well`): the fitted modified hyperbolic's months from the month after
  the last on file, exactly the months the fit's forecast counts. Only a well-basis bore whose fit is not weak and
  is still above its rate limit is priced; a shared lease is never fitted, so never priced.
- **A new well** (`POST /economics/typecurve`): the area's type curve (P50 by month from first production, a
  1,000 completed ft's, months with five or more bores reporting) scaled to a stated lateral; the months before its
  peak as given, then a curve fitted from the peak to the rate limit or the horizon. Without a stated development
  cost the result says it leaves one out.
- **Interests**: a working interest's net revenue interest is WI x (1 - royalty - override), and it bears its share
  of the costs and the outlay; a royalty is the owner's stated decimal, cost-free, and is refused without it. No
  interest is ever assumed or read from the land records.
- **Month by month**: gross revenue at price plus differential; production taxes and ad valorem on the net revenue;
  operating costs a month and a barrel of oil equivalent (6 Mcf), oil transport, gas gathering. The months end at
  the economic limit, the first month whose 8/8ths operating cash flow is below nought (the operator's limit, which
  ends a royalty's income too). Discounting: the stated annual rate, monthly, at mid-month; month 0 undiscounted.
- **Results**: present value at the stated rate and at 0 to 25%; undiscounted; the rate of return and payout where
  there is an outlay; the oil price that repays the outlay; the first month's operating break-even; low, base and
  high (unstated, the oil and gas prices a quarter below and above the base); each input moved 20% either side; the
  base by year and, on request, every case by month.
- **Left out, and said so**: income tax, depreciation and depletion, hedges, the Commission's regulatory fees,
  severance exemptions and reduced rates, workovers, and escalation of prices or costs.

The Economics tab holds the three forms (a well, a new well, water supply), each input with its source tag, the
three cases, the cumulative cash flow, what moves the present value, the base by year and the method.

## Limits

- No produced water volumes: Texas production reports carry none. Water cut is a test's.
- The dump begins in January 1993.
- Monthly reports only: no daily figure is derived except a month's average, said as one.
- An extract is per area; a new area needs one run of `prodmonthly.py` against the held dump (two minutes).
- The operator number is the lease's now; a well may have been drilled under another.

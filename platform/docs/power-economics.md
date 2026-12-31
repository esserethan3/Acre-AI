# Industrial Power Economics

What a load at this parcel would pay for its power, and why: the ERCOT
load zone the meter settles in and that zone's own prices year by year,
the congestion the zone is known for, the generation mix and the plants
and renewables around the site, what is queued to connect in the county,
and the annual cost of the program's load under scenarios — each recent
year's market at the zone, the same load managing its four coincident
peaks, and a renewable power purchase agreement.

`platform/etl/power_econ.py`, on `data/ercot/power_prices.json` (built by
`platform/bulk/build_power_prices.py`) and `data/ercot/power_economics.yaml`.

## The prices

ERCOT publishes its real-time settlement point prices — every 15-minute
interval at the eight load zones (North, Houston, South, West, Austin
Energy, CPS Energy, LCRA, Rayburn) and the trading hubs — as a yearly
archive (MIS report 13061, `RTMLZHBSPP_<year>`, an Excel workbook of
about 70,000 intervals a point). The builder reads each year's workbook
and reduces every settlement point to the mean, the median, the 95th
percentile, the maximum and minimum, the shares of intervals under $0,
over $100 and over $1,000, the monthly means and the mean by hour of the
day across June–September — the 4CP season's shape. Beside the prices it
keeps EIA-930's daily generation by energy source for ERCOT (the year's
mix by fuel) and EIA-861M's Texas industrial average retail price by
month (the all-in figure a smaller customer's bill runs at).

```
python3 platform/bulk/build_power_prices.py --years 2022 2023 2024 2025 2026
```

| Year | North mean | West mean | 2022→ | Mix (gas / wind / solar) |
|---|---|---|---|---|
| 2022 | $62.93 | $62.35 | the post-Uri, high-gas year | 43% / 25% / 6% |
| 2023 | $48.69 | $59.44 | the August 2023 scarcity summer | 45% / 24% / 7% |
| 2024 | $26.41 | $35.72 | the cheap year — gas low, solar up | 44% / 24% / 10% |
| 2025 | $32.66 | $42.18 | — | 40% / 23% / 14% |

The West zone, once the cheap one, has settled above the North since
2023: the Permian's own load growth binds the import paths into the
basin, while the wind and solar behind the export paths still print low
or negative on windy hours. ERCOT market information is public under
ERCOT's own terms; EIA data is public domain. A year's average is what
that year did, not a forecast, and every answer says which year.

## The zone

The zone is assigned from the utilities that may serve the tract
(`elecprovider.who`: the likely one in or beside a town, else all on file
for the county) against a keyword table — CenterPoint is
Houston, Austin Energy and CPS their own zones, LCRA's coops the LCRA
zone, the Valley and coastal coops the South, the West Texas coops and AEP
North the West, Oncor and its coops the North unless the location is west
of the 100th meridian — with a fallback by location. Where they differ,
the zone and the grid are those of most of them, and the basis says how
many ("3 of the 4 electric utilities on file for Bell County are in it");
a tie goes to the place's side of the seam, or to its own West, Houston or
South zone, else to the cooperatives'. Utilities on two grids leave the
grid open: the one that answers the capacity request says which. El Paso
Electric (WECC), Southwestern Public Service and SWEPCO (SPP) and Entergy Texas
(MISO) are named as outside ERCOT and the zone prices do not apply. So are
the thirteen city utilities that the Public Utility Commission lists there:
Brownfield, Electra, Floydada and Tulia (SPP), Caldwell, Hemphill, Jasper,
Kirbyville, Liberty, Livingston, Newton, San Augustine and Timpson (MISO).
Sixteen cooperatives stand under `either_grid`: a public paper puts them on
two grids without saying which meter lies on which, so for a load of 75 MW
and more the utility is asked first (`largeload.py`). The settlement point
on the interconnection agreement governs.

## The scenarios

For the program's load (the ask's MW) at the use's load factor (a campus
80–90%, a plant 45–65%), each scenario prices a year:

- **Market, each year on file** — the zone's real-time average on a flat
  load, plus ancillary services and the retail adder ($3–8/MWh), the 4CP
  transmission charge on the full load ($55–80/kW-year, ERCOT's
  transmission cost of service), and the TDSP's delivery ($12–36/kW-year).
- **4CP-managed** — the latest year with the load dropped through the four
  summer coincident peaks, at the use's typical avoidance (a plant 30–80%
  of the transmission charge, a campus 0–30%).
- **Renewable PPA** — 70% of the energy under a Texas wind or solar PPA
  ($28–55/MWh) plus firming ($5–12), the rest at the latest market.

Each scenario gives the energy, the ancillary and retail, the
transmission, the delivery, the year's total, the $/MWh and the $/kW-year,
a low and a high each. The charges are assumptions in the yaml file; the
utility's tariff, the REP's contract and ERCOT's protocols govern.

## The rest of the read

- **Congestion** — a description per zone as of the file's date (the
  Permian import and export paths and the 765 kV plan; the Houston import
  constraint; the Rio Grande Valley; the DFW load pocket) beside the
  nearest planned transmission project the energy pass stamped (ERCOT
  TPIT) and how many project terminals lie within ten miles.
- **The mix nearby** — the EIA-860 plants within fifty miles by
  technology, the renewable share, the nearest six with their retirement
  years, and the renewables nearest — where a physical PPA or a co-located
  supply would come from.
- **The queue** — the county's ERCOT interconnection queue by fuel, the
  megawatts with a signed agreement and the first COD; a queue is a
  request, not a build.
- **The retail check** — the Texas industrial average over the last
  twelve months on file, ¢/kWh and $/MWh.
- **ERCOT's mix** — the latest year's generation by source.

## Where it shows

- **The site page.** A Power economics card after the incentives: the
  zone line, three estimates, the prices by year (mean, 95th percentile,
  intervals over $100 and under $0, the summer afternoon mean, the North
  mean beside), the scenario table, the mix, the queue, the congestion,
  the nearest plants, the sources.
- **Compare sites.** Three rows: the load zone, the latest year's mean,
  the annual power cost on the latest market.
- **The memo.** Section 3, after the power read: the estimates, the
  prices by year, the scenarios.
- **The API.** `GET /api/site/{county}/{apn}/power.json` (`use`,
  `load_mw`) — the block, the facts and a summary row.

## What it is not

A quote. A retail contract, a PPA and the TDSP's tariff set the real
figures; the zone's average is a flat load's price on a year that has
already happened; a campus's actual shape, its interconnection voltage,
its 4CP behaviour and the market's next year all move the bill. The read
says what the market at this zone has done and what a load like this
would have paid — the question to take to a REP and the utility.

Tests: `platform/etl/test_etl.py` ("power economics") checks the zone
assignment on utility names and locations, the scenario arithmetic on a
synthetic price file, the mix within a radius on the real plants file, the
queue read, the facts and the summary, and reads the committed price file
for the North zone's 2024 average; `platform/portal/test_portal.py` reads
the route, the payload, the memo and the comparison rows.

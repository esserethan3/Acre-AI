# The environmental screen: what was searched, how far, and what it is not

`platform/etl/envscreen.py` · rendered on the `environment` site line ·
measured 2026-09-21 on the held county files for Llano and Burnet

The environment pass (`platform/bulk/environment_bulk.py`) has been measuring
TCEQ registry distances under every parcel for months. Nothing new is fetched
here. What was missing was honesty about the search: which radius each finding
came from, what a finding at that distance does and does not mean, and whether
an empty row meant nothing was found or that something was found and dropped.

## The defect: a 77.7% silent drop

The line reported a petroleum storage tank only when it was within 500 m:

```python
pst = _num(r.get("parcel.pst_m"))
if pst is not None and pst <= 500:
    bits.append(f"petroleum storage tanks {pst:,.0f} m")
```

The pass searches tanks to 2,000 m and stores whatever it finds. Measured
across Llano and Burnet:

| | |
|---|---|
| parcels in the two counties | 87,552 |
| parcels carrying `parcel.pst_m` | 34,421 |
| **of those, beyond the 500 m cut and never rendered** | **26,736 (77.7%)** |
| distance range | 2 m – 2,000 m |
| median distance | 946 m |

A reader saw an environment row with no tank on it and could not tell whether
the search had found nothing or found something past a threshold nobody had
declared. Most of what was dropped sat inside the half-mile band a Phase I
database search actually uses.

Every finding is now reported at the distance it was found, and finding none is
reported as an absence **within a named radius**.

## The radii, declared rather than implied

The pass does not use one radius. It uses five:

| search | radius | `environment_bulk` constant |
|---|---|---|
| listed remediation / waste / contamination sites | 10,000 m | `ENV_FAR_M` |
| petroleum storage tanks | 2,000 m | `PST_FAR_M` |
| permitted wastewater outfalls | 10,000 m | `OUTFALL_FAR_M` |
| enforcement records | 5,000 m | `ENFORCE_FAR_M` |
| the "within N" counts | 1,000 m | `NEAR_M` |

`parcel.env_checked_m` carries 10,000 on every screened parcel and is the
**listed-site radius only**. Reading it as the radius everything was searched at
overstates the tank search by five times. The suite asserts `envscreen.RADII`
against `environment_bulk`'s own constants, so the sentence the reader sees
cannot drift away from the search that produced it.

## What each registry is not

Presence in a registry is not contamination; absence is not a clean site.
Two entries need more than the general caveat.

**A tank record is a registration, not a release.** All 19,405 petroleum
storage tank records in `data/facilities/tceq_sites.geojson` carry
`STATUS = ACTIVE` and a blank `DTYPE`. This is TCEQ's register of *active
tanks*. The leaking petroleum storage tank record — LPST — is a separate TCEQ
dataset. Until 2026-11-07 it was not held. It now is (`build_lpst.py`,
`lpst.py`), and the `leaking_tanks` line beside this one reads it (below). A
tank reported 946 m away still says only that a tank is registered there, and
the line points to the leaking tanks line for whether a release was reported.

**A quarter of the tank layer has no position.** 4,383 of the 19,405 tank
facilities sit at 0, 0 in the held layer. TCEQ's live layer gives them the same,
and its own `LAT_D` and `LONG_D` fields are 0 there too (read 2026-11-07). No
distance can find them. The nearest tank on this line is the nearest of the
15,022 the layer places, and "no registered petroleum storage tank within 2 km"
is an absence among those. The line says so on every screened parcel, found or
not, and the suite counts the held layer against `envscreen.TANK_LAYER`.

**Each listed kind is a different claim.** Superfund is a *listing*; a
brownfield is a site *enrolled for assessment*; `gw_contam` is an *open case in
an agency file*; a landfill polygon is *mapped, not surveyed*; `ihw` and `msw`
are *permitted facilities*, not releases. The line now states the right one
beside the finding, and a kind the table does not know still gets "a listing,
not a measurement on this parcel" rather than silence.

**Positions may be addresses.** The layer carries a horizontal-accuracy field,
`ACC_M`, and it is empty on every one of the 19,405 tank records. A facility's
point may be a geocoded address rather than a surveyed location, so a reported
distance is a distance to a point of unstated accuracy.

## Geotechnical: not held, and SSURGO is not a substitute

`envscreen.geotechnical()` always returns `{"held": None, ...}` and names what
would carry it. Bearing capacity, expansive-soil behaviour at depth,
groundwater at foundation level and fill history come from **borings on the
tract** — a geotechnical investigation with boring logs. The SSURGO ratings this
platform carries (including the Dwellings W/O Basements rating on the soil row)
are a soil survey interpreted at map-unit scale. They are a screening input and
are not a foundation design input. The field is `None` with its source named,
never a number derived from the soil survey.

## The layer, counted

28,246 TCEQ site features are held, by type:

| type | features |
|---|---|
| petroleum storage tanks (`pst`) | 19,405 (4,383 of them at 0, 0: no position) |
| outfalls | 4,625 |
| groundwater contamination cases | 2,870 |
| dry cleaners | 389 |
| brownfields | 213 |
| landfills | 193 |
| industrial / hazardous waste | 192 |
| municipal solid waste | 191 |
| Superfund | 168 |

## A guard measured and kept

`environment_line` returns `None` when neither `parcel.env_checked_m` nor
`parcel.outfall_m` is stamped. Before widening it to admit a tank-only parcel I
measured whether such a parcel exists: across the 87,552 parcels in Llano and
Burnet, **0** carry `parcel.pst_m` without also carrying
`parcel.env_checked_m` — the pass stamps the checked radius on every parcel it
screens. The guard refuses no genuine data, so it stands unchanged.

## What renders

A parcel with a tank found and no listed site:

> Superfund site (KINGSLAND) 1.0 mi — a listed site, not a measurement on this
> parcel · registered petroleum storage tank 401 m — an ACTIVE REGISTERED tank,
> not a release — whether a release was reported is TCEQ's separate leaking
> petroleum storage tank (LPST) list, which the leaking tanks line reads; TCEQ's
> tank layer gives no position for 4,383 of its 19,405 registered facilities,
> which no distance here can find · wastewater outfall (KINGSLAND MUD) 0.4 mi —
> a plant, not a sewer tap — TCEQ registries, not a Phase I. searched to: listed
> remediation, waste and contamination sites 10 km, petroleum storage tanks 2 km,
> permitted outfalls 10 km, enforcement records 5 km, and the within-count 1 km —
> parcel.env_checked_m carries the listed-site radius only and is not the radius
> the tanks were searched at. …

A parcel where both searches found nothing:

> no listed remediation, waste or contamination site within 10 km · no
> registered petroleum storage tank within 2 km; TCEQ's tank layer gives no
> position for 4,383 of its 19,405 registered facilities, which no distance here
> can find — TCEQ registries, not a Phase I. …

## The leaking tanks line

`build_lpst.py` reads TCEQ's "Leaking Petroleum Storage Tank (LPST) Sites"
dataset on the Texas Open Data Portal (hedz-nn4q) into `data/water/lpst_sites.json`:
29,866 releases on 2026-11-07, 1,071 of them open. Each keeps its LPST id,
regulated-entity number, PST registration ids, county, reported and closure
dates; the site's name and address are never requested.

The list carries **no position**. A release is placed only where its RN matches
a site held with one, in this order: a registered tank facility in the layer
above, a placed water quality general or individual permit site, then an
industrial or hazardous waste or solid waste site. 8,570 match: 7,589 tank
facilities, 840 general permit sites, 124 individual permit sites and 17 waste
sites. A matched point then takes the county test (`countyplace.py`), which 92
of them fail by more than a mile, leaving **8,478 placed, 551 of them open**.
The other 21,388 are counted in their county and never measured from. Nothing
is geocoded from an address.

The `leaking_tanks` line gives, within the 2 km the tanks are searched at:
- how many releases are placed, how many are still open, and the nearest of each, with TCEQ's dates;
- how many of the county's releases no held site places.

In downtown Austin it reads: "places 19 reported releases within 2 km of the
centroid in Travis County, 1 still open, 1.2 km away (LPST 121887, reported
2024-03-26); the nearest, 511 m away, is LPST 105043, reported 1992-09-14 and
closed 1997-01-10; Travis County has 815 releases on the list (8 open), 578 of
them (5 open) at sites no held layer places …". It says a release is a case TCEQ
opened on a reported leak, not a measurement under the parcel, and that a closed
case is not a finding that the ground is clean.

## Blocked

**Positions for most leaking-tank releases.** The LPST record has been held
since 2026-11-07, keyed by the RN that joins it to the held sites. It carries no
coordinates of its own, so 21,388 of its 29,866 releases (520 of the 1,071 open)
cannot be placed: no held site carries their RN, or the one that does lies more
than a mile outside the release's own county. Missing input: a TCEQ source that
positions a regulated entity by its RN. The Central Registry files on the portal
carry addresses and no coordinates, and the tank layer's own latitude and
longitude are 0 wherever its geometry is.

## Tests

`platform/etl/test_etl.py`, block `envscreen`:

- every declared radius equals the `environment_bulk` constant it came from, and
  the tank radius is asserted to differ from the listed-site radius
- a tank at 946 m and at 2,000 m both render — the 500 m cut is gone
- finding no tank renders the absence at the named radius
- an unmeasured distance is `None`, never `0.0`
- the registration-not-a-release, leaking-tanks-line, unplaced-tanks,
  geocoded-position, not-a-Phase-I and no-borings statements are all present on
  a rendered line, and the tank layer's count and its 0, 0 facilities match
  `envscreen.TANK_LAYER`
- each listed kind renders its own "this is not", and an unknown kind still gets one
- an unscreened parcel adds nothing

Block `leaking petroleum storage tanks`:

- a release keeps its id, RN, PST ids, county, dates and region, never the
  site's name or address; a report after the read and a closure before the
  report are flagged, and a malformed id stops the build
- a release is placed from a registered tank first; a tank at 0, 0 places
  nothing, so a permit or waste site with the same RN does; a match 100 mi
  outside its own county and an RN no held site carries stay unplaced
- the line names the nearest open release and the nearest of all with TCEQ's
  dates, counts the county's unplaced releases, says so when none is near and is
  silent without a position
- the committed list holds every release once, no site name or address, and its
  placement counts add up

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
dataset and is **not held here**. A tank reported 946 m away says a tank is
registered there, not that anything has leaked. The line says so in those words
on every parcel where a tank is found.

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
| petroleum storage tanks (`pst`) | 19,405 |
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

> Superfund site (KINGSLAND) 1.0 mi · registered petroleum storage tank 401 m —
> an ACTIVE REGISTERED tank, not a release — TCEQ's leaking petroleum storage
> tank (LPST) record is a separate dataset and is not held here, so this says a
> tank is registered there, not that anything has leaked · wastewater outfall
> (KINGSLAND MUD) 0.4 mi — a plant, not a sewer tap — TCEQ registries, not a
> Phase I. searched to: listed remediation, waste and contamination sites 10 km,
> petroleum storage tanks 2 km, permitted outfalls 10 km, enforcement records
> 5 km, and the within-count 1 km — parcel.env_checked_m carries the listed-site
> radius only and is not the radius the tanks were searched at. …

A parcel where both searches found nothing:

> no listed remediation, waste or contamination site within 10 km · no
> registered petroleum storage tank within 2 km — TCEQ registries, not a Phase I. …

## Blocked

**The LPST (leaking petroleum storage tank) record is not held.** It is the
dataset that would turn a registration into a release, and it is what a reader
of the tank row most wants. Missing input: TCEQ's LPST/PST release dataset as a
retrievable table or service with a site identifier that joins to the site layer
already held. Until it is here, the tank row states what it states and names
what it is not.

## Tests

`platform/etl/test_etl.py`, block `envscreen`:

- every declared radius equals the `environment_bulk` constant it came from, and
  the tank radius is asserted to differ from the listed-site radius
- a tank at 946 m and at 2,000 m both render — the 500 m cut is gone
- finding no tank renders the absence at the named radius
- an unmeasured distance is `None`, never `0.0`
- the registration-not-a-release, LPST-not-held, geocoded-position, not-a-Phase-I
  and no-borings statements are all present on a rendered line
- each listed kind renders its own "this is not", and an unknown kind still gets one
- an unscreened parcel adds nothing

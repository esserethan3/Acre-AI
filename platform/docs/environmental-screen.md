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
> a plant, not a sewer tap — TCEQ registries, not a Phase I. searched from the
> centroid to: listed remediation, waste and contamination sites 10 km, petroleum
> storage tanks 2 km, permitted outfalls 10 km, enforcement records 5 km, and the
> within-count 1 km — parcel.env_checked_m carries the listed-site radius only and
> is not the radius the tanks were searched at. …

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

The list carries **no position**, and nothing here is geocoded from an address.
TCEQ's own map of the cases (`gisweb.tceq.texas.gov`, Public/LPST, layer 0)
gives a point for each case it lists, keyed by the same LPST id. With it comes
TCEQ's code for how the point was obtained, in the words of its Spatial Data
Dictionary (Point). On 2026-11-07 the map listed 29,851 of the 29,866 releases:

| How TCEQ obtained the point | Releases |
|---|---:|
| Address Matching - House Number (`ADDMAT_NUM`, and 9 spelled `ADDMT_NUM` or `ADDMATnUM`) | 22,790 |
| Digital Orthophoto Quarter Quads (`DOQ`): read off aerial photographs | 3,773 |
| Method Unknown (`UNKNOWN`) | 1,793 |
| `ADDMAT`, a code the dictionary does not define (and 1 spelled `ADDNAT`) | 903 |
| Address Matching - Intersection (`ADDMAT_INT`, and 3 spelled `ADMAT_INT`) | 584 |
| `LAT/LONG` and `MAP`, codes the dictionary does not define | 8 |

The map's point is a release's first. The 15 releases the map does not list
are the newest cases, which the dataset carries before the map does. They are
placed where their RN matches a site held with a position, in this order: a
registered tank facility in the layer above, a placed water quality general or
individual permit site, then an industrial or hazardous waste or solid waste
site. 14 of the 15 match a registered tank facility; one has no point.

Where the map and the site's registered tank facility are both held (7,575
releases), the two points agree within 19 m at the median and 77 m at the 90th
percentile. That agreement is the reason a disagreement is not used. Every
placed point takes two tests and is kept, never measured from, if it fails
either:
- the county test (`countyplace.py`): more than a mile outside the county the
  release's own record names (318, 228 of them address-matched to a house
  number, some hundreds of miles out);
- the tank test: more than a mile from the registered tank facility with the
  same RN (188 more, a median 2.3 mi apart, both points inside the county in
  175 of them). The two are TCEQ's points for one site, and nothing says which
  is right.

That leaves **29,359 placed, 1,060 of the 1,071 open**. The meta also measures
the map against the permit and waste sites with the same RN, which agree far
less (a median 194 m for the general permit sites), so no release is set aside
on them. 133 releases sit on a point the map gives three or more regulated
entities at once, which may mark a town or a street rather than the site. They
are kept, and the line says so when it names one.

The `leaking_tanks` line gives, within the 2 km the tanks are searched at:
- how many releases are placed, how many are still open, and the nearest of
  each, with TCEQ's dates and how TCEQ obtained the point;
- how many of the county's releases are counted but never measured from.

In downtown Austin it reads: "places 94 reported releases within 2 km of the
centroid in Travis County, 1 still open, 1.2 km away (LPST 121887, reported
2024-03-26, placed on TCEQ's map from aerial photographs); the nearest, 113 m
away, is LPST 118164, reported 2009-09-18 and closed 2009-11-03, placed on
TCEQ's map by address matching to a house number; Travis County has 815
releases on the list (8 open), 3 of them (none open) counted but never measured
from …". Until the map was read, the same point found 19 releases, the nearest
511 m away. It says a release is a case TCEQ opened on a reported leak, not a
measurement under the parcel, and that a closed case is not a finding that the
ground is clean.

## The cleanup programs line

`build_remediation_sites.py` reads three of TCEQ's Remediation Division
program layers (`gisweb.tceq.texas.gov`, Public/VCP, Public/IHWCA and
Public/IOP, layer 0 of each) into `data/water/remediation_sites.json`. On
2026-11-07 they held:
- 3,264 Voluntary Cleanup Program sites, in 149 counties;
- 5,737 Industrial and Hazardous Waste Corrective Action sites, in 241;
- 1,334 Innocent Owner/Operator Program sites, in 86.

Each keeps its program's site id, the regulated-entity number, the county,
TCEQ's point at the decimals the layer publishes, and TCEQ's code for how the
point was obtained. The site's name, address, city and ZIP are never requested.
651 regulated entities appear in more than one program. None of the three is
among the registries the environment line searches: `build_tceq.py` reads TCEQ's
permitted industrial and hazardous waste sites (IHW/IHW_PRD), a different layer
from the corrective action sites here, and its brownfield, superfund and
dry-cleaner layers are other programs.

What each program is, in the layers' own descriptions:
- **VCP**: "established by the Texas Legislature in 1995 ... to encourage the
  cleanup of contaminated sites in Texas". Once TCEQ issues a VCP certificate of
  completion, "all non-responsible parties, including future lenders and
  landowners, receive protection from liability to the state of Texas for
  cleanup of sites under the VCP".
- **IOP**: "provides a certificate to an innocent owner or operator if their
  property is contaminated as a result of a release or migration of
  contaminants from a source or sources not located on the property", and
  "unlike the VCP release of liability, IOCs are not transferable to future
  owners/operators".
- **IHWCA**: remediation at industrial and hazardous waste facilities "which
  have released hazardous contaminants to the environmental media", under a
  permit's compliance plan, a post-closure care order or an enforcement order.

**The layers carry no status.** A site on a program's map may have finished its
cleanup with a certificate, withdrawn, or still be in the program, and nothing on
the layer says which. So the line names a site as one TCEQ took into the
program. It never calls a site clean, or contaminated now.

| How TCEQ obtained the point | VCP | IHWCA | IOP |
|---|---:|---:|---:|
| Address Matching - House Number (`ADDMAT_NUM`; 1 IOP spelled `ADDNAMT_NUM`) | 1,879 | 3,543 | 733 |
| Digital Orthophoto Quarter Quads (`DOQ`): read off aerial photographs | 1,048 | 1,667 | 545 |
| Method Unknown (`UNKNOWN`) | 254 | 358 | 44 |
| Address Matching - Intersection (`ADDMAT_INT`) | 53 | 64 | 8 |
| Codes the dictionary does not define (`ADDMAT`, `FUDS_GIS`, `LAT/LONG`, `DOD_GIS`, `GPS`, `ADD`) | 29 | 98 | 3 |
| Address Matching - Center Line or Midpoint of Line, GPS - Differential Correction | 1 | 7 | 1 |

1,005 of the VCP points and 158 of the IOP points were collected before 2000.
1,835 IHWCA points count as undated: 1,834 carry TCEQ's placeholder date,
1901-01-01, and one (IHWCA 30543) a date in the year 2921. The county test
(`countyplace.py`) sets aside 111 sites more than a mile outside the county the
layer gives them: 20 VCP, 77 IHWCA and 14 IOP. That leaves 3,244, 5,660 and
1,320 placed. 69 sites sit on a point the layers give three or more regulated
entities, which may mark a town or a street rather than the site, and the line
says so when it names one.

The `cleanup_programs` line gives, within the 2 km the leaking tanks line uses:
- how many sites of each program are placed, and the nearest of each, with how
  TCEQ obtained its point;
- how many of the county's sites are counted but never measured from;
- where a VCP or IOP site is near, what that program's certificate does.

At Dallas City Hall (32.7767, -96.7970) it reads: "place 167 sites within 2 km
of the centroid in Dallas County: 120 in the Voluntary Cleanup Program, the
nearest VCP 2362, 55 m away (placed on TCEQ's map by address matching to a house
number); 21 in Industrial and Hazardous Waste Corrective Action, the nearest
IHWCA 38638, 207 m away (…); 26 in the Innocent Owner/Operator Program, the
nearest IOP 554, 1.2 km away (…) …". VCP 2362, IHWCA T3489 and IOP 207 were read
again at the layers by id; each layer gave the RN, county, point and method the
store holds.

## The superfund site line

The environment line names the nearest listed Superfund site from TCEQ's Superfund points (168 of them), at a
distance. It cannot say whether a parcel lies inside a site. `build_npl_sites.py` reads EPA's own boundaries of the
sites on the National Priorities List: EPA's *National NPL Superfund Site Boundaries, U.S. EPA (Public)* layer
(FAC_Superfund_Site_Boundaries_EPA_Public), the Texas sites, into `data/overlays/npl_sites.geojson`. In the layer's
words, "Boundaries represent the footprint of a whole site, defined for purposes of this effort as the sum of all of
the Operable Units (OUs) and the current understanding of the full Extent of Contamination", and "As site
investigation and remediation progress, OUs may be added, modified or refined, and the total site polygon is updated
accordingly". Regional teams maintain them, and the layer is "harvested from regional datasets on a weekly basis".

On 2026-11-07 it held 70 Texas sites, one boundary each:

| NPL status, in the layer's own domain | Sites |
|---|---:|
| Currently on the Final NPL | 55 |
| Deleted from the Final NPL | 14 |
| Proposed for NPL | 1 |

Four are federal facilities. EPA drew 34 as a comprehensive site area, 19 as a current ground boundary, 9 as a total
site polygon or aggregation of operable units, 7 as an extent of contamination and 1 as an aggregation of operable
unit boundaries. They cover 41,984 acres, and the newest change to any of them is of 2024-04-01. Each keeps EPA's id,
the site's name, the status and federal-facility words of the layer's own domains, the kind of boundary, the date EPA
last changed it and its own acreage. The layer also carries the site's street address and an EPA contact's name,
telephone number and e-mail address; none of them is requested.

The `superfund_site` line reads the centroid at render time:
- Inside a boundary, it names the site, its EPA id and NPL status, a federal facility as one, the kind of boundary,
  its acreage and the date EPA last changed it.
- Outside every boundary, it names the nearest within 1 km, the environment screen's count radius, or within the
  parcel's reach where that is larger.
- It says the boundary is EPA's footprint of the site, not a measurement on the parcel.
- Where it names a site deleted from the final NPL, it says what deletion means in the National Contingency Plan's
  words: "Releases may be deleted from or recategorized on the NPL where no further response is appropriate", and
  "All releases deleted from the NPL are eligible for further Fund-financed remedial actions should future conditions
  warrant such action" (40 CFR 300.425(e)).

EPA's Superfund Institutional Control Boundaries layer, the land and resource use restrictions at sites, holds no
Texas feature on 2026-11-07, so no line reads it.

## The aggregate sites line

`build_apo_sites.py` reads TCEQ's register of aggregate production operations (data.texas.gov, `9ixa-7k3m`, "Update
Frequency: Daily") into `data/water/apo_sites.json`. Read on 2026-11-10, its rows last updated 2026-11-09, it held
1,064 registrations, 1,064 of them active, in 190 counties, with 166,084 acres disturbed among them by the
registrants' own figures. The materials, each counted once per registration: sand at 609, gravel at 351, limestone at
334, soil at 271, caliche at 96, other at 70 and granite at 20. The most acres are in Parker (7 registrations, 8,164
acres), Uvalde (12 registrations, 8,134 acres), Williamson (44 registrations, 7,611 acres), Colorado (23
registrations, 7,263 acres) and Comal (16 registrations, 7,144 acres). In the Permian Basin there are 13 registrations
in Winkler (6,937 acres), 5 in Ward (2,451 acres), 3 in Crane (2,529 acres), 4 in Loving (1,449 acres) and 1 in
Andrews (50 acres); the register does not say which sand is industrial sand sold for proppant and which is
construction sand.

What a registration is, in TCEQ's words (its "How to Register" page, read 2026-11-10): "Owners/operators of quarries,
sand pits, gravel pits, or other aggregate production operations (APO) in Texas must register", one registration for
"each location where you remove or extract aggregate from the ground", aggregates being stone, sand, gravel,
"industrial sand, dirt, soil, or caliche". Under 30 TAC chapter 342 a commercial operation registers and renews each
year, pays a fee, and undergoes "inspection every three years". **Who need not register:** an operation whose
aggregate is used "as fill or for other construction purposes on site or at an adjacent site", "exclusively in a
public works project of a state agency or local government", in a lime kiln or for cement or lightweight aggregate on
site or at a related site the operator controls, or to build a landfill, or whose "primary purpose ... is not for
commercial sale"; decorative stone on up to five acres; clay or shale for brick and tile; and, since 2016-09-01, a
plant that only processes aggregate. So a caliche pit dug for a lease's own pads and roads, or a county's own pit, may
not be on the list.

Each record keeps its registration number, status, RN, county, TCEQ's point, the nearest city, the current
registration's start and expiry, the last application's kind, status and dates, the materials and the acres disturbed.
The customer and its number, the regulated entity's and the site's names, the site's address, location description and
ZIP, and the owning or operating organization and its mailing address are never requested: a pit's operator can be a
person. 61 active registrations have a point more than a mile outside the county their own record names (the furthest
290 mi from Guadalupe County, the county its record names); they are kept and counted, never measured from.

The `aggregate_sites` line sits beside the mineral sites line, whose USGS MRDS inventory stopped its systematic
updates in 2011: this is the register of the operations working now. It counts the active registrations within 5 mi of
the centroid, their materials and the acres disturbed among them, and names the nearest and, where it is another, the
largest; with none within 5 mi it names the nearest within 25, and past that says there is none. Among the golden
parcels it counts registrations within 5 mi at the Kendall County parcel, names a nearest within 25 mi at Orla,
Gardendale, Fort Stockton, Stanton and the Reagan County parcel, and finds none within 25 mi at Tilden and Sandy Land.
At the Kendall County parcel:

> aggregate operations: TCEQ's register of aggregate production operations (its rows updated 2026-11-09, read 2026-11-10) has 3 active registrations within 5 mi of the centroid, producing limestone (2 of them), gravel (1), sand (1) and soil (1), with 35 acres disturbed among them; the nearest, 1.4 mi away, produces limestone on 10 acres disturbed (AP0002668, registered since 2018-04-25); the largest, 4.5 mi away, 15 acres disturbed (gravel, sand and soil; AP0001115) — a registration TCEQ requires of a quarry or pit that extracts stone, sand, gravel, caliche, dirt or soil for sale, renewed each year and inspected every three years (30 TAC chapter 342): not a mining permit, a mineral right or a reserve, and the acres disturbed are the registrant's own figure; an operation whose material is used on site or next door, only in public works, or not for sale need not register, nor a plant that only processes, so a lease's own caliche pit may not be here; no operator is named, and a point more than a mile outside the county its own record names is not measured from

**Checked.** A reader written apart from the builder and the line asked the portal's own geospatial filter, SoQL's
`within_circle` on the dataset's point column, for the active registrations near the eight golden parcels and three
more points: north of New Braunfels among the Comal County limestone quarries, southwest Bexar County and east of
Kermit. Asked for exactly 5 mi on 2026-11-10, the portal's circle left out a registration in southwest Bexar County
that lies 8,042.8 m from the point on the ellipsoid and 8,030.4 m on the sphere, inside the 8,046.7 m of five miles by
either measure, so the reader asks for 2% more and holds each registration to the radius by the haversine on a sphere
of 6,371 km. It takes nothing from the store but the county test. It agrees with the line on the count within 5 mi,
the acres among them, the nearest, the largest and the nearest within 25 mi at 11 of the 11 points.

## The rows at the property line (2026-12-30)

Every distance above is measured from the centroid, the one point a county file gives. A buyer's environmental review
does not search from there: the federal rule on "all appropriate inquiries" sets its distances "from the subject
property boundary" (40 CFR 312.26(c) and (d); its passages are in
`sources/epa/40-cfr-312.26-records-review.excerpt.txt`). On a large tract the two are far apart. On the 3,871-acre
tract in Burnet County that showed it, the page told of no registered fuel tank within 2 km of the centroid, and one
stands 0.2 mi outside the fence.

The `property_line` line (`propertyline.py`, read at render time) measures from the tract's own line. It says what
stands on the tract, then what stands beside it and how near the nearest is, then what was looked for and not found.
The rule sets the first five distances:

| looked for | from the tract's line | the register held here |
|---|---|---|
| Superfund (NPL) sites | 1 mile | TCEQ's Superfund points and EPA's boundaries of the sites, whichever is nearer |
| hazardous waste facilities under corrective action | 1 mile | TCEQ's IHWCA program |
| cleanup programs | half a mile | TCEQ's VCP and IOP programs, brownfields, dry cleaner program |
| leaking fuel tanks | half a mile | TCEQ's LPST releases, how many still open |
| landfills and waste facilities | half a mile | TCEQ's landfills, solid waste and hazardous waste facilities, one that two layers map counted once |
| registered fuel tanks | half a mile (the rule: on the tract and next door) | TCEQ's registered tank facilities |
| open groundwater contamination cases | half a mile (the rule sets none) | TCEQ's cases |
| cemeteries, public supply wells, springs, dams, wastewater outfalls, quarries, towers of 200 ft and more | half a mile (this module's) | USGS structures, TCEQ, USGS, the National Inventory of Dams, FAA obstacles |

The `property_line_wells` line does the same with the Railroad Commission's wellbores (how many have a plugging
report, how many neither that nor casing on file), injection and disposal wells without a plugging report, wells on
the orphan list and commercial oil and gas waste sites. It is a line of its own so that a developer's presentation,
which leaves oil and gas out, can leave it out whole.

**What the centroid missed.** Measured on 2026-12-30 over 2,020 tracts of 500 acres and more, about eight in each of
253 counties, with their own outlines. The first two figures count tracts with the thing on them, and with it on them
or within half a mile of their line (a mile where the table says so):

| | on the tract | on it or near its line | of these, none within 2 km of the centroid | on the tract, none within 500 m of the centroid | found from a circle of the acres |
|---|---:|---:|---:|---:|---:|
| leaking fuel tank releases (LPST) | 14 | 89 | 30 | 10 | 58 |
| registered fuel tank facilities | 10 | 67 | 30 | 7 | 45 |
| cleanup programs, brownfields, dry cleaners | 0 | 16 | 6 | 0 | 11 |
| open groundwater contamination cases | 14 | 43 | 15 | 13 | 32 |
| landfills and waste facilities | 5 | 16 | 5 | 4 | 12 |
| corrective action listings (a mile) | 17 | 116 | 54 | 12 | 95 |
| Superfund sites (a mile) | 1 | 7 | 6 | 1 | 5 |
| cemeteries | 24 | 223 | 74 | 23 | 149 |
| public supply wells | 34 | 163 | 42 | 26 | 130 |
| mapped springs | 18 | 49 | 13 | 14 | 42 |
| dams | 106 | 274 | 50 | 90 | 228 |
| wastewater outfalls | 37 | 107 | 29 | 34 | 85 |
| quarries and pits | 10 | 54 | 19 | 7 | 37 |
| towers of 200 ft and more | 44 | 217 | 69 | 38 | 158 |
| oil and gas wellbores | 1,208 | 1,522 | 35 | 504 | 1,488 |
| injection wells with no plugging report | 162 | 329 | 39 | 108 | 291 |
| orphan wells | 39 | 123 | 24 | 27 | 102 |
| commercial oil and gas waste sites | 0 | 1 | 0 | 0 | 1 |

So of the 89 tracts with a leaking-tank release within half a mile of their line, 30 were told of none within 2 km;
and of the 24 with a cemetery on the land, the page, which looks 500 m about the centroid, told 1.

**What stands for the line.** In this order: the outline the portal holds, where its number or its acres tie it to the
account (`outline.confirmed`; a neighbour's polygon is no line of this tract's); the outline in the county's file; a
circle of the tract's acres about its centroid. The circle finds 58 of the 89 releases that the outlines find: a
square's corners reach a quarter farther than its circle, and a long tract's ends farther still. So the line says
which of the two it measured from, and of a circle never that a thing stands on the tract. Since 2026-12-30 a county
file and the index hold the outline of every tract of 40 acres and more, so the first look at a page and the leads map
measure from it too; a smaller tract's rows measure from the circle until the site page has fetched its outline, and
are then drawn again.

**What the thinning costs.** Those outlines have their corners thinned to within two metres of the State's drawing.
Over the 2,020 tracts the register row reads otherwise from the thinned outline at 18 and the wells row at 59, by ten
feet at most, but for one supply well and one wellbore that stand on the line itself.

**What two findings ask of a plan.** A cemetery on the tract: ground with burials is dedicated, may be used for
nothing else until a court removes the dedication, no street or utility line crosses it without consent, and visitors
may cross the land around it to reach it where no public way does (Health and Safety Code 711.035 and 711.041). A
public supply well on the tract or within 150 ft of its line: the State asks the water system for a sanitary control
easement over that ground, or a substitute it accepts (30 TAC 290.41(c)(1)(F)), so the title is read for one. Both
passages are on file (`sources/state/hs-711.035-and-711.041-cemeteries.excerpt.txt`,
`sources/state/30-tac-290.41-supply-well-sites.excerpt.txt`).

**What it is not.** A register's point can be an address; a site its register does not place is not counted; a
wellbore is placed where it ends; a closed case is not a finding of clean ground. No site, owner or operator is named,
nothing is stamped and no score reads it. The registers take 2.6 seconds to read, once in a process; after that both
rows take 6 milliseconds a tract from an outline and 4 from a circle.

**What would carry it further.** The distances that the passes stamp on a county's parcels, and the scores that read
them, still measure from the centroid. The outlines are in the county files now, so those passes could measure from
the line; it would move scores, and is to be measured first. So could the rows that say in which district, water
certificate, city or zone a tract lies: they ask at the centroid, and over the same 2,020 tracts 141 have land inside
a water certificate that their centroid is not in, 25 inside city limits, 18 inside a groundwater district and 43
inside critical habitat.

## Blocked

**A better position for most leaking-tank releases.** Since 2026-11-07 the
LPST record is placed from TCEQ's own map of the cases. 76% of those points were
obtained by matching an address to a house number and 1,793 by a method TCEQ
records as unknown, and 75% of all of them were collected before 2000 (the map's
`HORZ_DATE`, counted in the meta). So a distance on the line is to
TCEQ's point, not a surveyed position of the tanks, and the line names the
method for each release it names. 506 releases are set aside by the county and
tank tests and one has no point at all. Missing input: a surveyed or GPS
position for each case, which neither the map nor the Central Registry files on
the portal carry.

**A status for each cleanup program site.** The VCP, IHWCA and IOP layers carry
no status and no certificate date. So the cleanup programs line cannot say
whether a site finished its cleanup, withdrawn or is still in the program.
TCEQ's Remediation Division documents dataset on the portal (bssc-pq4k) logs
five years of documents per program, and is not a status table. Missing input:
each site's status and certificate date.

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
- TCEQ's map: an id listed twice or one that is not a number stops the build, a
  five-digit id is padded to the list's six, a point keeps the decimals the map
  publishes, and a point at 0, 0 is no position
- a release is placed at TCEQ's map point first, with TCEQ's method; one the map
  does not list, or lists at 0, 0, is placed by its RN from a registered tank, a
  permit or a waste site, a tank at 0, 0 placing nothing; a point 100 mi outside
  its own county, a map point 9 mi from the site's own registered tank and a
  release with no point stay unplaced; a point the map gives three regulated
  entities is marked
- the line names the nearest open release and the nearest of all with TCEQ's
  dates and where each point came from, counts the county's releases it never
  measures from, says so when none is near and is silent without a position
- each named release says how TCEQ obtained its point, an undefined code is named
  as the code, and a shared point is said to be one
- the committed list holds every release once, every map point accounted for, no
  site name, address or description of the point, and its placement counts add
  up

Block `cleanup programs`:

- a site keeps its id, RN (none where it is not one), county, TCEQ's point at
  the decimals the layer publishes and its method; a point outside Texas is no
  position, and TCEQ's placeholder date counts as undated
- a VCP id the layer gives as a number reads as its digits, and a site id listed
  twice, or one that is not a site id, stops the build
- a site more than a mile outside the county the layer gives it is kept and never
  measured from, and a point three regulated entities share is marked
- the line counts each program's sites within 2 km, names the nearest of each
  with how TCEQ obtained its point, counts the county's sites never measured
  from, says what a VCP or IOP certificate does when one of those is near, says
  so when none is near and is silent without a position
- the line says "owner" only in the program's own name, Innocent
  Owner/Operator, which the suite's whole-export checks that no owner name is
  printed set aside, so any other "owner" still fails them
- the committed store holds each program's sites once, no site name or address,
  every point inside Texas, and its placed counts as the meta gives them

Block `superfund site boundaries`:

- the layer's NPL status and federal-facility domains are the ones read on 2026-11-07, and a changed domain stops the
  build
- a site keeps EPA's id, its name, its status in EPA's words, a federal facility as one, the kind of boundary, the date
  EPA last changed it and its own acreage; an id that is not EPA's, a code outside the domains, an address or contact
  field, or a site drawn twice stops the build
- inside a boundary the line names the site and what its boundary is; outside every boundary it names the nearest
  within 1 km or a large parcel's reach, says what a deletion from the NPL means in the NCP's words, and is silent
  beyond reach or without a position
- the committed layer holds each Texas NPL site once, with EPA's status words and no address or contact

Block `at the property line`:

- a tract is read from the outline the portal holds, else its county file's with its holes and further pieces, else a
  circle of its acres; a line that a mended outline brings along is no part of it, and without a position it is not read
- a point in a hole stands beside the tract, one on a far piece on it, and half a mile (a mile for Superfund and
  corrective action) is counted from the line on every side
- a facility of two rows under one number counts once, a landfill that two layers map stands under one number, and a
  closed case, a plugged injection well, another program's listing and a surface intake are not counted
- the whole sentence is held for a tract with something on it, one with nothing, a circle, a point and an outline whose
  acres differ from the record's; a register that is not held is not told as one that found nothing
- the distances are the federal rule's, and what the line says of cemeteries and supply wells stands in the passages on
  file
- each of the 18 registers is read whole and from its own store: a tract laid 200 m from one of its points has it at
  200 m, and one laid around it has it on the land; EPA's boundary of a Superfund site is measured from the line
- the evidence register names whose registers the two rows read, and takes no figure of theirs for the tract's own

`platform/portal/test_tenancy.py` holds that a neighbour's outline leaves the circle and that the outline's own answer
reads the rows as the page does; `smoke_portal.py` and `smoke_present.py` that the page draws the two rows again, in
its evidence register too, and no other, once the outline has come. 171 faults were planted in the module and its
wiring, and each is noticed by a check.

Block `a large tract keeps its own outline` holds the outlines themselves: which tracts keep one, how far thinning may
move it, how its rings are sorted into pieces and holes (against shapely, over fifteen shapes), that every pass, export
and page that reads a boundary reads every piece and no hole, that no search reads the column, and that a lead's two
rows are those of its own line. `test_tenancy.py` holds that the first look measures from the index's outline, that
of the portal's answers on a tract only those that draw it hold a corner of it, and that an address leads to the
tract it lies on before a smaller neighbour whose centroid is nearer.

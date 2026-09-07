---
name: property-condition-and-environmental-review
description: Review a land parcel's physical condition and environmental exposure from what the platform already holds — flood share and floodway, wetlands, land cover and built cover, slope and relief, soils and septic suitability, wildfire fuels, TCEQ registries, pipelines and disposal wells, critical habitat, protected land, seismicity, NFIP claims and disaster history — into a Phase I-style screen with the questions only a site visit, a Phase I ESA, a wetland delineation or geotech can close. Use when a site enters diligence, when a memo's environmental section needs a reviewer's read, or when a buyer asks "what is wrong with this land".
---

# Property condition and environmental review

The platform stamps every parcel with public environmental layers; this skill
reads them the way a reviewer would, names what they can and cannot say, and
writes the order list for the studies that close the gaps. It never calls a
parcel clean — no public layer can.

## Read, in this order

Run `python3 platform/etl/site_memo.py --county <C> --apn <apn>` (or open the
Site Intelligence page) and read these rows against the intended use:

1. **Water on the land** — `parcel.sfha_fraction`, `parcel.floodway_fraction`,
   `parcel.flood_500yr_fraction`, `parcel.flood_ve_fraction`; the NFIP claims
   and disaster declarations on the flood zones row; the nearest NHD reach and
   perennial water (streams row). A floodway share is a hard constraint, not a
   penalty. Note the NFHL panel date.
2. **Wetlands** — `parcel.wetland_m`, `parcel.wetland_type`,
   `parcel.wetland_acres`, centroid-inside flag. NWI is a map, not a
   delineation; a mapped wetland inside the tract is a Section 404 question.
3. **Ground** — slope and relief (`parcel.dem_slope_pct`, `parcel.dem_slope_p90_pct`, `parcel.relief_m`; say
   whether the read was 10 m or 30 m), SSURGO map unit, hydrologic group,
   `parcel.septic_suitability`, dwellings-on-slab rating, Geologic Atlas unit,
   lithology, faults and collapse structures, earthquakes within 25 km.
4. **Cover** — NLCD class mix over the parcel window; built cover on a parcel
   the roll lists as land is a lead note and a demolition question.
5. **Contamination signals** — the environment row: nearest TCEQ remediation,
   waste or contamination site (`parcel.env_site_kind`, `_name`, `_m`),
   petroleum storage tanks, wastewater outfalls; RRC pipelines, the nearest gas
   line and disposal wells; wells on the tract (TWDB). A registry hit within
   the checked radius is a Phase I question with a name on it.
6. **Habitat and protected land** — USFWS critical habitat (ESA consultation),
   PAD-US inside or within 1 km, the wildfire fuel model and burnable share.
7. **Air** — nonattainment designation for the county (permitting burden for
   an emitting use).

## Produce

- **Condition screen**: one line per row above — *what the layer says*, *what
  it cannot say*, *matters for this use? (yes / no / depends)* — with the layer
  and its date. Distances are straight-line; say so.
- **Constraints** (hard): floodway, mapped wetland inside, critical habitat,
  fee protected land, a registry site on the parcel.
- **Order list**, priced by what the screen found: Phase I ESA (always),
  wetland delineation (if NWI within the tract or a stream crosses it),
  geotechnical borings (always for building pads; note expansive-clay
  hydrologic groups), a LOMA/LOMR study (if the SFHA share is small and
  the pad can sit above it), a Phase II (only if the Phase I finds a REC).
- **What the memo should change**: which *requires confirmation* items the
  review sharpens, and any new penalty the engine does not yet model.

## Guardrails

- Never write "no environmental issues". Write what was checked, to what
  radius, on which date, and what was not checked.
- A registry name is a public record; an owner name found on the way is not
  written.
- Where a layer was not stamped (a blank row), say the pass has not run for
  that county rather than treating absence as absence of risk.

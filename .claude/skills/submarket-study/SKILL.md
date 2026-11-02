---
name: submarket-study
description: Build a submarket study for a land use and an area — a county, a city's trade area, a radius round a site — from the statewide index and the platform's own layers: parcel supply by size band and readiness tier, assessed-value bands and value-lead discounts, what the appraisal roll did between vintages (new accounts, turnover, platted lots), population and permit growth, jobs by tract, the ERCOT queue and planned transmission, freight and drive-time access, and whatever licensed asking-price or comp evidence has been imported. Use when a buyer asks "where should we look" or "is this the right submarket", when a memo needs its market section, or when pricing a pipeline.
---

# Submarket study

Texas is a non-disclosure state, so a submarket study here is built from
supply, activity and readiness — things the platform measures on every
parcel — with price evidence quoted only from a licensed source that names
itself. The study says which of its numbers are measured, which are inferred
and which are absent.

## Define the submarket

State the use (data center, industrial, residential lots, ranch), the target
(MW, acre-feet a year, acreage band) and the area: a county, a city and its
ETJ, a drive-time ring round an exit, or a radius round a subject. Name the
parcel count the definition covers; it is the denominator for everything below.

## Measure, from the index

`cad_local/index/*.parquet` through DuckDB (`criteria.py` builds the WHERE for
a plain-language profile; `readiness.py` scores a parcel against the target):

1. **Supply** — parcels by size band (10–50, 50–200, 200–600, 600+ acres);
   how many pass the hard requirements and how many reach Tier 1; the
   readiness verdict mix. Supply is the parcels that could, not the parcels
   that are for sale.
2. **Ownership and tenure** — share of supply held 7+ years (the measured
   bracket), entity vs individual owners, out-of-state mailing share, total
   exemptions (public or institutional owners who rarely sell), homesteads,
   open-space appraisal share and the rollback exposure that comes with it.
3. **Activity** — new accounts and turnover since the earlier StratMap
   vintage (`parcel.roll_new`, `parcel.roll_owner_changed`, the within-a-mile
   counts), platted lots within a mile (`parcel.lots_1mi`), county permits per
   1,000 (`parcel.county_permits_per_1k`), county population added 2020–24.
4. **Economy** — LODES jobs by tract and per square mile, the nearest 50k+
   city and 5k+ town by road minutes, freeway exit and intermodal terminal
   distance, rail.
5. **Power and water** — MW with a signed interconnection agreement in the
   county, MW asking, planned transmission projects and their in-service
   years, the groundwater district and its per-acre cap, CCN coverage.
6. **Price** — assessed land value per acre by band (`parcel.land_value`);
   the value-lead discount clusters (Moran's I / Gi* from the product
   evidence page); and, **only where imported**, asking prices and closed
   comps from `cad_local/<County>.market.json` with their source and licence.

## Produce

- A one-page study: the definition and denominator; a supply table by size
  band × readiness; the ownership, activity, economy and power/water reads,
  each as *measured* figures with their source and date; the price section
  headed by its evidence tier (assessed only / asking / closed comps).
- The submarket's *questions*: what would change the read (a queue project
  energising, a district cap, a planned exit), and what evidence is missing
  (no comps; no permits data for the city).
- The candidate list: the Tier 1 parcels, exported with `platform/portal`'s
  CSV/GeoJSON so the reader can map them.

## Guardrails

- No absorption rate, cap rate or price forecast is asserted from assessed
  values; those need a licensed feed, and the study says so.
- Rankings inside a submarket carry the weight sensitivity from
  `docs/product-evidence.md`; where the county is on the fragile list, say
  the top ten is partly a weight choice.
- Owner names never appear; ownership is described by class and tenure.

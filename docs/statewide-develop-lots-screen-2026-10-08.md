# Texas statewide screen: develop and sell lots, 500+ acres (2026-10-08)

Every Texas county was screened for tracts a lot developer would look at first.
The model is dsl-2, with the fixes listed below, each of which has a regression check.

> **2026-12-28:** the list of large tracts that this run read has been built anew. 5,695 of its 92,183 rows were no
> tract of their own (the same land under several accounts, codes read as accounts, one county's outlines in another's
> file), and 1,291 tracts were missing from it, 537 of them because eleven counties file their areas in square metres;
> `platform/docs/large-tracts.md` tells it whole. The counts below are the October run's and stay as they were. Of its
> 1,214 measured tracts 1,143 stand in the new list with the same acres, 8 of them under another number. Of the 57 at
> 65 or more (one of them stopped by a gate) 47 do (one, in Ellis, under another number). Three in Parker are one
> tract that ten accounts stand on; four in Johnson are parts of tracts of 507 to 654 acres, and hold 331 to 452
> themselves, as the district records the whole's acres on each part; and the accounts of three in Denton and Collin
> hold 130 to 435 acres in the files that the State has put out since.

## Result

| Search (the portal's own) | Tracts | Where |
|---|---|---|
| Texas · 500+ acres · score at least 65 | **56** | 35 around Dallas–Fort Worth, 9 near Houston, 7 near San Antonio, 3 near Austin, 1 each in El Paso and Lubbock counties |
| Hill Country (the portal's 16-county region) · 500+ acres · score at least 60 | **22** | Comal 9, Travis 6, Burnet 4, Hays 3 |

The highest statewide score is 68.8. In the Hill Country region it is 66.7. Every
result is a screening result:

- The financial value is **25** on every tract.
  - Usually it is imputed for insufficient evidence: the lot test cannot be
    supported without a sourced absorption rate.
  - Where no pro forma could run (no county minimum lot size on file, or no land
    basis), 25 is held as a placeholder.
  - Neither case is a finding.
- Lot-test results are indicative only.
- No result establishes profitability, utility capacity, legal access or
  development approval.

### The three examples in the video

All three passed every gate. They are ranked #1, #2 and #4 in the Hill Country search.
Their flood shares agree with the boundary measurement within 0.1 point.

| Parcel | Acquisition acres | Score (dsl-2) | Heuristic range | Evidence |
|---|---|---|---|---|
| Travis 0456180304 | 1,012.2 (district legal; mapped 1,008.0) | **66.7** | 49.1–84.3 | Austin ETJ. In Creedmoor-Maha WSC's water CCN (100%) and the City of Austin's sewer CCN (98%). 1,263 ft of mapped frontage on SH 45. 8.7% in the 1% floodplain; mean slope 4.0%. Net developable about 920 ac (estimated). Financial: no pro forma ran (Travis's rules carry no minimum lot size for public-water lots), so 25 is held as a placeholder. |
| Comal 780802000100 | 1,515.2 (district legal; mapped 1,506.4) | **66.6** | 48.4–84.9 | Unincorporated. In SJWTX's water CCN (100%); no sewer CCN. 1,768 ft of mapped frontage on SH 46. 5.7% in the floodplain; mean slope 5.8%. Net developable about 1,394 ac (estimated). Financial 25, imputed for insufficient evidence; the lot test is indicative only. |
| Comal 740151001800 | 751.6 (district legal; mapped 751.7) | **64.4** | 45.1–83.7 | Inside the City of Bulverde. In SJWTX's water CCN (100%); no sewer CCN. 5.9% in the floodplain; mean slope 6.5%. Net developable about 704 ac (estimated). Financial 25, imputed for insufficient evidence. |

The Hill Country tracts not used as examples were left out for these reasons:

- **Travis 0464080504** (#3) is the same owner's neighbouring tract.
- **Comal 730386000100** (#5) is held by a homebuilder.
- **Comal 740151001100** (#6) is mapped as a narrow strip through existing
  subdivisions.
- The **Hays** leaders share one boundary across 15 to 17 appraisal accounts
  with no legal acreage, so what a single account would buy is unclear.

## How the state was screened

| Step | Count |
|---|---|
| Counties | 254. Burnet from its enriched record; 253 from TxGIO StratMap Land Parcels 2026. |
| Tracts reaching 500 acres by any measure, one record per tract | 92,026 (13,757 duplicate accounts on an identical boundary folded in) |
| With 500+ acquisition acres, scored on local layers (location, CCN share, city/ETJ, aquifers, gates) | 80,276 |
| Passing every gate even in the best case for the slow inputs | 71,745 |
| Shortlisted for full measurement (best case ≥ 62 statewide, or ≥ 55 in the Hill Country) | 1,307 in 66 counties |
| Measured and rescored (FEMA flood and floodway, 3DEP zonal slope, SSURGO, TWDB wells, TxDOT roads) | 1,214 still at 500+ acquisition acres |

**Why the funnel loses nothing above the cut.** A tract's best case sets every slow
input to its most favourable value: no floodplain, flat ground, frontage, a strong
well field. A tract whose best case is below the cut cannot reach it once
measured.

The gates that removed tracts (best case):

| Gate | Tracts removed |
|---|---|
| Publicly owned | 4,709 |
| Not a development holding | 3,378 |
| No attribute data | 1,953 |
| Floodplain dominant | 164 |
| GCD permit moratorium | 46 (most of Hays) |
| Floodway dominant | 32 |

## What changed, and why

Every change was found on this run. Each has a check in `platform/etl/test_dsl2.py`
or `platform/etl/test_etl.py`.

1. **Job centres statewide.** The location model drew its job centres from within
   100 miles of 13 Central Texas counties. A tract near Dallas or Houston never
   saw those cities: a Denton tract 30 miles from Dallas scored 0 for location.
   A county outside the 13 now adds the places within 100 miles of its own centre.
   The 13 keep exactly the set they had, so no Burnet score moves.
2. **Public owners, statewide spellings.** The gate now also matches:
   - "U S A" and "U S ARMY CORP OF ENGINEERS";
   - a county named without "of" ("TRAVIS COUNTY", "TRAVIS COUNTY TRUSTEE");
   - port, transit, river and airport authorities, and DART;
   - flood-control and other special districts;
   - parks boards and the state university systems.
3. **Not a development holding (new gate, develop and sell lots only).** The
   best-case top 60 was mostly land no developer can buy:
   - a refinery carried on fourteen accounts;
   - Corps of Engineers lake land;
   - a railroad corridor;
   - quarries, landfills and a conservancy preserve.

   The gate uses two sources:
   - the district's state land-use category, when **every** code on the account is
     commercial/industrial, utility/railroad, mineral or exempt;
   - the owner's name, when it names a railroad, utility, landfill, quarry,
     refinery, cemetery or church, conservation trust, school, airport or
     industrial plant.

   A code or name that is missing never gates. In Burnet the gate removes two
   tracts, aggregate and lime holdings at 53.3 and 56.6. Both are below 58, so
   Burnet's 12 qualifying tracts are unchanged.
4. **Financial, no county minimum.** With no county minimum lot size on file, the
   financial line opened at 60. That let "we could not test the economics"
   outscore "we tested them" by five points, and every Travis tract on public
   water led the state. It now uses the same anchor (25) as a missing land
   basis. No Burnet result moves.
5. **Flood share by area on large tracts.** The county pass tested about a dozen
   interior points. On a 1,500-acre ranch that read 0% where the boundary held
   86 acres of floodplain (5.7%), and 6.9% where a two-piece tract held 17.2%.
   Tracts of 100+ acres are now measured by area, every piece.
6. **Data, not model.** The large-tract pull (`platform/bulk/large_tracts.py`)
   cleans the source data:
   - The polygon acreage is measured on the boundary. Tarrant publishes square
     feet as "acres" in both LEGAL_AREA and GIS_AREA.
   - A legal acreage 20× or more from the boundary is rejected (a unit or
     placeholder error).
   - A legal figure repeated on several accounts and at least double the
     account's boundary is the parent tract's, not the account's. Johnson put
     542.9 and 6,995.1 on dozens of sub-accounts.
   - Where a district published no LAND_VALUE, the land basis is its market value
     less improvements (labelled).
7. **Label.** The no-pro-forma state now says that 25 is held as a placeholder.

## Limitations

- **Burnet's flood shares are still sampled.** Its record predates the area
  method. Its leading tracts agree with the boundary measurement within 2
  points, except two where sampling overstates the floodplain, which
  understates the score.
- **Partial county files.** The 253 county files hold only the large tracts, so
  the portal's "parcels analysed" figure (142,582) is Burnet's full roll plus
  every large tract elsewhere.
- **Travis minimum lot size.** Travis's rules carry no minimum lot size for
  public-water lots. A verified ordinance value would let the lot test run
  there.
- **Road frontage** comes from TxDOT's inventory of state-system roads. A zero is
  left unknown, never written as landlocked.
- **County rules.** `county_rules.yaml` has an entry for all 254 counties, but
  their depth varies. Travis's gap is the clearest one this run found.
- **Drive times** are estimated, not routed.

## Files

- **`data/inventory/statewide_large_tracts.csv.gz`**: every tract, with its
  acreage measures. Public source, no owner names.
- **`data/statewide/prescore.csv.gz`**: the funnel. Each tract's score on local
  inputs and its best case, with the gate that removed it.
- **`data/statewide/scores_shortlist.jsonl.gz`**: the 1,214 measured tracts'
  full payloads (score, range, gates, components, evidence, lot test, next
  steps).
- **`data/statewide/outline_measure/`**: the boundary measurements of the
  example candidates.

## Reproduce

```sh
python3 platform/bulk/large_tracts.py pull --all --workers 3      # --again where the files are October's
python3 platform/bulk/large_tracts.py dedupe
python3 platform/bulk/large_tracts.py inventory
python3 platform/bulk/large_tracts.py check
python3 platform/bulk/statewide_screen.py local --all
python3 platform/bulk/statewide_screen.py prescore --out prescore.csv
python3 platform/bulk/statewide_screen.py shortlist --prescore <selected rows> --cut 0 --out cad_local/shortlist
python3 platform/bulk/statewide_screen.py slow --cad-dir cad_local/shortlist
python3 platform/bulk/outline_bulk.py --county <County> --apns <list> --cache-dir data/statewide/outline_measure --cad cad_local/shortlist/<County>.json --measure
python3 platform/bulk/statewide_screen.py score --cad-dir cad_local/shortlist --out scores.jsonl
python3 platform/bulk/statewide_screen.py merge --cad-dir cad_local/shortlist
python3 platform/bulk/build_index.py --all --redo --strategy-scores
```

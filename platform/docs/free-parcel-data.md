# The owned, no-Regrid parcel data route

How to feed the scoring model from **free, public** Texas data instead of a
paid Regrid file.

> **Updated after the engine/platform merge.** The runnable path is now
> `txgio_pull.py` (repo root) → `cad_local/*.json` → `platform/etl/`. The
> scripts this page originally referenced (`scoring/score_parcels.py`,
> `data/etl/`) were a second, competing implementation and have been removed —
> see `docs/MERGE-PLAN.md` and `platform/RUN.md`. The source background below is
> still accurate and worth reading.

## The source: TxGIO StratMap Land Parcels

The state's **StratMap** program compiles parcel data from every County
Appraisal District into one standardized statewide layer — and it's **free and
public**. Critically, it includes the value fields we need:

`owner_name`, `mail_addr` / `mail_city` / `mail_stat`, `gis_area` (acreage),
`land_value`, `imp_value`, `mkt_value`, `county`, `prop_id`, plus geometry.

That covers four of the five scoring components (motivation, developability,
price, plus size bands). Sale date and flood zone aren't in it — tenure needs
the CAD roll, and flood we add from our own FEMA connector.

### `date_acq` is the day the State received the file

TxGIO's schema says of `DATE_ACQ`: "The date TxGIO acquired this data."
(<https://www.geographic.texas.gov/_uploads/TxGIO-land-parcel-schema.pdf>). In
the 2026 edition it is one date for every row of a county, in all 253 of them
(14,396,934 rows). Until 2026-12-28 two converters and two connectors read it
as the day the owner bought, wherever a file held it as digits (`20250301`):
each parcel of such a county was "held" for the age of its file, 1.6 years,
which cost it twelve points of its acquisition score as "recently traded" and
put a sentence in its memo. (The 2026 files hold a date, which none of the four
could read, so a county pulled from them has no years held.) How long an owner
has held is measured by comparing rolls (`bulk/roll_diff.py`:
`ownership.tenure_min_years`, `ownership.tenure_max_years`), or read from a
county's own deed dates where its service has them. A county file that carries
the false figure keeps it until it is pulled anew, or until
`bulk/acres_repair.py --apply` takes it out: one figure on every parcel of a
county is no owner's, nor are the two or three of a file that was added to on
a later day.

### `gis_area` is not acreage, and has been wrong four separate ways

This is the single least trustworthy field in the source, and every defect in
it was found by something downstream making an impossible claim rather than by
reading the data. **Since 2026-12-28 it is not read.** `parcel.gross_acres` is
measured on each outline (`landingest.outline_acres`), and the roll's
`legal_area` stands in only where there is no outline to measure (every one of
the 14,396,934 rows of 2026 has one). Parcel Assembly (`etl/assembly.py`)
measures its outlines too. The Texas map (`bulk/build_tx_map.py`) does not yet:
it still takes `gis_area` for acres.

1. **Wrong unit (Travis).** The field arrived in ft² divided by m²/acre —
   off by exactly 10.7639 across all 380,870 parcels. Corrected per county in
   `landingest.STRATMAP_ACRE_FIX`.
2. **Planar area in a projected CRS (51 counties).** `gis_area` is measured in
   whatever plane the shapefile is drawn in, and 51 of 254 counties publish in
   Web Mercator, whose area scale factor is exactly **1/cos²(latitude)** — 30%
   too large at the Rio Grande, 53% in the Panhandle. Measured against 4,622
   Karnes parcels whose true ground area came from their own reprojected
   boundaries: as published, median 1.3047× truth; multiplied by cos²(lat),
   median 1.0001×. Repaired in place by `bulk/acres_repair.py` (527,352
   parcels) and prevented at the converter, which now reads the `.prj`.
3. **Individually impossible values.** Parcels claiming a large share of their
   entire county, one of them 10.2 million acres inside a county of 578,000.
   Repaired: `acres_repair.drop_impossible` nulls any acreage above a quarter
   of the county's published area — a bound set by the largest REAL Texas
   parcel, a King Ranch tract at 13.8% of Kenedy — keeps the claim in
   `_acres_impossible`, and `build_index` refuses the same value and every
   field measured over a window sized by it.
4. **Another unit, county by county and edition by edition.** In the 2026 files
   the field is not in acres in 51 of 253 counties. Eighteen say so (eleven
   file square metres, seven square feet). Fifteen file another unit than they
   say: square feet as "square meters" in six, areas of the Mercator plane in
   seven, acres times 10.76 in two. Eighteen file nothing or wreckage. Travis,
   Panola, Hansford and Hemphill, which the 2025 edition had wrong, are right,
   so the table that corrected them would have made them 10.76 times too small.
   Read as before, 37 of the 253 files give 2.83 million parcels acres that are
   off by more than a tenth. A table of counties is out of date with the next
   edition.

**An outline is measured by the way its rings run**, as the shapefile format has
it: land one way round, a hole the other. The 2026 files hold 163,990 outlines
of more than one ring. In 163,989 of them the area is the same when it is worked
out by which ring lies in which (the last, of over 400 parts, was not looked at).

**A county file made before is put right record by record.**
`bulk/acres_repair.py` corrects what was wrong when it was written and passes
over the rest, since a file can hold both kinds: rows of the first conversion,
and rows that `bulk/deficit_repair.py` added later. The converter has corrected
the plane and the unit itself since 2026-08-28, and left the hash of the drawing
on each record since 2026-09-12. A file made between those days shows no trace
of it and is known by its town lots: in each of the eight counties of
`STRATMAP_ACRE_FIX` at least 18 in 100 accounts are under half an acre, and at
most 6 in 100 are where every figure is 10.76 times too large. Until 2026-12-28
the repair went by a mark on the file alone, which the converter did not write,
and would have divided right acres a second time.

**The outlines are held to something they do not know: the county's own area.**
Added up, the parcels of 204 of the 253 counties come to within a fifth of it;
read as before they do in 175, and Lipscomb's come to 43,246 times the county.
87,782 parcels were each larger than their county, and none is now.

**What still adds up to more than the county is ground drawn more than once.**
In 37 counties the parcels come to more than 1.2 times the county, in Frio to
4.4 times. This was open until 2026-12-28 (one tract carried for the surface and
again for each mineral interest was the guess). Laid over each other, so that
each patch of ground counts once, the outlines cover 94 to 100 percent of 35 of
those counties, 85 of Harris and 68 of Chambers on the coast; the middle of all
253 is 98. The ground is drawn again for a further account, in the same outline
or in one of its own; Cottle's file holds most of Crockett County's outlines as
well. So a county's acres are not to be added up from its parcels.

### A county can be filed in two shapefiles, and values as text

Harris is: its east (542,330 rows) and its west (1,004,444). The converter read
the first shapefile of an archive, and so did the outlines' reader, the audit
and the county inventory; all of them go through one reader now
(`stratmap_convert.archive_rows`), which takes every shapefile. Twenty-five
counties file `mkt_value` as text ("$1,234.00"), and all of them `year_built`
("1985,2003" for two buildings): both were passed over for not being numbers.

### One key can cover several parcels, and `out[apn] = row` kept one of them

The converter keyed parcels by the district's APN and assigned. Whichever row
came last under a key survived; the rest were deleted with nothing written
down. Measured on the two counties whose source archive is still on disk:

| | source rows | keyed | parcels then | parcels now | recovered |
|---|---:|---:|---:|---:|---:|
| Comanche | 17,581 | 17,354 | 14,329 | 17,173 | **2,844** |
| Bexar | 709,541 | 709,541 | 703,258 | 708,864 | **5,606** |

They are not duplicates. Of Comanche's 3,025 lost rows, **2,844 are distinct
ground** — 1,565 keys cover more than one drawing — and exactly ONE key in the
county is an exact repeat of the same row. The independent check is the
county's own area: the surviving parcels summed to 0.850× Comanche's published
607,894 acres, because a sixth of its land had been deleted; grouped by (key,
published geometry) they sum to 1.014×, which is what parcels tiling a county
do. Treating every row as a parcel gives 1.038× — the double count that
grouping avoids.

The two counties differ in kind, which is why both were measured. Comanche's
duplicate keys are mostly **distinct ground**: its GEO_IDs are plat-style
references (`SCO-08-163`) that several tracts can share. Bexar's are mostly
**the same ground under several accounts**: 519 of its 630 duplicate keys have
zero separation, and one 10.84-acre tract is carried under ten accounts with
ten different owner names — Texas districts open an account per undivided
interest. A rule that split Bexar's would count the same acres ten times; a
rule that merged Comanche's would delete land. Grouping by (key, published
geometry) does the right thing in both without a distance threshold.

Bexar also publishes **99 rows keyed `0`**, spread across the county with the
furthest pair 70,606 m apart and none carrying an owner, a legal description
or a value. Under the old line they were one parcel.

See `etl/stratmap_convert.py` for the identity model, `bulk/parcel_recover.py`
for putting back what was lost without disturbing what survived, and
`cad_local/conversion.json` for the per-county arithmetic the launch gate now
checks.

**The other 251 counties carry an unmeasured deficit.** What the old converter
deleted it did not record, and only a re-ingest from source can measure or
close it. Nothing in the index is wrong; there is less of it than the source
holds.

### `keyed_no_identity`: 240 records with a number and nothing behind it

These carry a district-format GEO_ID but no owner, no legal description, no
situs and no value, and sit a median 4.3 km outside the county they are filed
under. They are not shells — the district issued a number — and they are not
key duplicates: **none of the 240 keys appears in the county its geometry
falls in**. What the evidence does show:

* **150 (62%)** have a same-size parcel at the same spot in the neighbouring
  county under that county's own key — the same ground held twice, once as an
  alias with no attributes.
* **194 of the 240 are Carson filed over Gray**, and their key shape
  (`DDDD.DDDDDDDD`) matches **Carson's** own minority numbering, not Gray's
  (`D-DD-DDDDDDDDDDDDDDDDDD`). Carson issued these numbers; it is the geometry
  that is in the wrong county, which the county-offset provenance already
  records.
* A further 23, Martin→Midland and San Augustine→Sabine, are keyed `AAA DD` —
  three letters and two digits — a shape neither county uses for accounts and
  which reads as a survey or abstract label standing in for one.
* The remaining **90 are unresolved**: no twin, and no entry in any district
  roll held here.

No district roll on disk contains any of them, and resolving them needs
records only the appraisal districts hold. They are left in place with their
provenance; nothing is deleted and no attribute is invented.

### The `county` column names the file, not the row

`county` and `fips` are **file-level constants**: every one of Comanche's
17,581 rows says `48093 / COMANCHE`, every one of Bexar's 709,541 says
`48029 / BEXAR`. They identify the download and say nothing about any
individual record — which matters because the download itself is not clean.
458 of Comanche's rows carry geometry lying in **Erath or Eastland**, all
stamped COMANCHE, and 398 of those have no `geo_id`, no owner, no legal
description and no situs. Statewide, measured against the full-resolution
county line (`data/boundaries/tx_counties.geojson`) after subtracting the
boundary's own 20.4 m simplification and each parcel's bounding-box slack:

| class | n | what it is |
|---|---:|---|
| `shell_duplicate` | 3,984 | no identity of any kind, and the neighbouring county's own file already holds the same ground |
| `attributed_stray` | 2,064 | an owner, a legal description, a median 59 m out — a real parcel on a county line |
| `shell_orphan` | 1,366 | the same absence of identity, and nobody else holds the ground |
| `keyed_no_identity` | 240 | a district account number and nothing behind it, median 4.3 km |
| `outside_texas` | 13 | attributed, in no Texas county — the Red River and the Rio Grande, not a defect |

The two shell classes are marked `_quarantine` by `bulk/county_repair.py`
(and at ingest by `etl/stratmap_convert.py`) and kept out of the statewide
index; nothing is deleted, nothing is reassigned on a centroid, and
`bulk/county_audit.py` re-segments the finding on demand. See
[`texas-map.md`](texas-map.md) for why the display county layer cannot answer
this and `data/boundaries/` exists.

`legal_area` was a **character** field in the older editions — `'68.691 a'`, not
`68.691` — and is a number in the 2026 one. It is a different measurement (the
district's stated legal acreage, not the geometry's), and the fallback where a
row has no outline.

**Why the value screen barely moved when this was fixed.** Re-screening all 51
corrected counties changed the lead count in exactly one (Montague, 1,243 →
1,063). A screen that compares a parcel to its own neighbourhood's median —
computed the same wrong way — is immune to a uniform scale error, which is
precisely why these survived so long. The correction matters wherever a number
is *absolute*: lots by right, $/acre quoted to a buyer, and any search radius
that scales with parcel size.

### Verified reality on *how* to get it

- **Download (works):** the StratMap parcel file per county from the TxGIO
  DataHub / StratMap page — https://tnris.org/stratmap/land-parcels.html —
  as shapefile or geodatabase (convert to CSV/GeoJSON). This is the reliable
  free route.
- **Live API (gated):** the statewide service at
  `feature.geographic.texas.gov/.../stratmap_land_parcels_48_most_recent` lists
  Query as supported but **rejects every query** from automated clients — the
  same gating TxGIO puts on its DataHub portal. Don't build a live connector
  against it; use the download.
- **Hosted API (queryable but thin):** the ArcGIS Online copy is queryable but
  **stripped of the value and county fields**, so it's not enough on its own.

## County appraisal roll (for what StratMap lacks)

For sale dates, exemptions, and the freshest values, request the roll directly
(public record):
- **Burnet CAD** — https://esearch.burnet-cad.org/ · Public Information Request:
  info@burnetad.org · (512) 756-8291
- **Llano CAD** — https://esearch.llanocad.net/ · (325) 247-3065

### The roll's rows are not accounts

The same shape as `out[apn] = row`, one stage further on, in the file that
carries money. Thirteen readers in `taxroll_import.py` ended
`out[key] = _rec(...)` and then published `accounts = n` where `n` counted the
rows they had just overwritten. Measured across the 59 roll files on disk:
**7,331,932 accounts claimed, 7,329,168 keys kept, 2,764 rows gone** with the
artifact's own books saying otherwise.

The obvious reading of that — several taxable accounts colliding on one
geographic id — is wrong, and it was worth proving rather than assuming. The
four affected counties' exports were downloaded again and read row by row:

| county | source rows | keys | district accounts | keys carrying >1 account |
|---|---|---|---|---|
| Johnson | 111,072 | 108,530 | 108,508 | **0** |
| Bastrop | 71,521 | 71,390 | 71,390 | **0** |
| Smith | 144,373 | 144,312 | (the key *is* the account) | 0 |
| Bell | 166,812 | 166,777 | (the pid *is* the account) | 0 |

A PACS export joins each account to its buildings, its agents and its situs and
legal lines, so an account arrives on as many rows as it has of those. Of
Johnson's 2,516 duplicate keys, 1,315 differ only on `YEAR_BUILT`, 759 only on
the agent's name and address, 399 are byte-identical, and **two** disagree
about money.

Which makes the obvious repair the dangerous one. Counting each row as an
account would have overstated Johnson's land market value by **5.7%**
(12.72bn against 12.03bn) and Bastrop's by **2.8%** — a property priced once
per building it happens to carry. Nothing is summed.

**The model.** One record per parcel key, built from rows grouped by the
district's own account. A record asserts only what its rows agree on: a field
they disagree about is dropped rather than taken from whichever loaded last,
and the record says why. Exemptions go to *unknown* rather than to a union no
district published. Where a key carries several distinct accounts — undivided
interests, a tract split across accounts — every account id is kept and the
count is stated, because choosing one of them would be this defect wearing a
different hat. The district's own account id rides on every record whatever
key ACRE files it under, so the source identity is never lost.

Johnson's account `R000055121` appears twice, saying 209,383 and 78,467. The
old importer published 78,467 because that row loaded last; the record now
says the market value is unknown and names the reason.

**And a second population, in a different reader.** The fixed-width PACS
export (`pacs_fixed`, the flavour most small districts post) was *keep-first*
rather than keep-last, so its counts balanced by construction while it dropped
rows just the same — which is why it had to be re-imported to be seen at all.
There, one parcel key really does carry several district accounts: Bandera 171
of 34,060, Bandera's export read directly:

```
geo_id 00286-09420-0021, 310.13 acres, three accounts
  139009   market 1,170,025   ag use 12,490      <- the whole tract
  195941   market   585,013   ag use  6,245      <- an undivided half
  195942   market   585,013   ag use  6,245      <- the other half
```

585,013 + 585,013 = 1,170,026, and 6,245 + 6,245 = 12,490 exactly: the parent
account and its two fractional interests are all in the same file. Summing
them would price a 1.17m tract at 2.34m. Keeping the first would say 1,170,025
and keeping the last 585,013, and the old importer's answer depended on
nothing but file order.

The population is not one thing, which is why no single arithmetic is right:

| shape | evidence | Bandera |
|---|---|---|
| fractional interests, values are shares | shares sum to the parent account | — |
| undivided interests, each account states the whole | rows identical, legal says "Und" | — |
| genuinely different tracts under one district geo key | different acreage and state class | 23 |
| same ground, several accounts | same legal acreage on every account | 148 |

So the record keeps every account id, states how many, and leaves what they
disagree on unknown. Where the acreage differs the accounts are different
tracts sharing a district survey-and-tract key, and which one the county
parcel is cannot be settled without the district's own parcel-to-account
mapping — so ACRE says that rather than choosing.

**The books.** Every reader feeds one accumulator, which raises unless
`source rows = keyed + not keyed` and `keyed = merged + records`, with the
reason a row was not keyed written down. Six of the thirteen readers were
silently *keep-first* rather than keep-last: their counts balanced by
construction while they dropped rows just the same, which is why the ledger
had to be built into the read rather than inferred from the artifact.
`platform/etl/taxroll_recheck.py` re-imports a county from the district's own
export and reports what changed without touching production, because a county
whose records come out identical does not need a rebuild.

**What the statewide re-read found.** 57 of the 59 districts' exports were
downloaded again and re-read (Gregg's site serves a challenge page instead of
the zip; Williamson's open-data pull failed — both stay unmeasured, and the
gate says so rather than counting them clean):

```
9,696,934 source rows = 2,623,263 not keyed + 125,634 merged + 6,948,037 records
37,433 parcel keys carry several district accounts
30,302 records leave a field unknown because those accounts disagree
```

The visible 2,764 was the tip. 125,634 rows folded into a record, and 37,433
parcel keys had a published value decided by nothing but the order of lines in
a file. Gillespie has a key carrying 98 accounts and Travis one carrying 24 —
those keys are survey abstracts rather than parcels.

The artifacts were also five days old, so the differences had to be
attributed rather than assumed. Nine counties come out of the accumulator as a
pure pass-through — no rows merged, no key with several accounts, nothing
disputed — so this repair provably changed no record in them; two of those nine
differ from disk anyway, Fort Bend by 44,410 records, which is code drift that
predates this work. Both Fort Bend and Ector re-read the *same file* they were
built from, so neither is a new roll vintage. The split: **32,056 records
differ because of this repair, 44,414 because of changes before it.**

**Downstream.** `taxroll_bulk` no longer reads an absent field as a measured
no. An unknown `sa` was becoming `"none"` — turning "the roll cannot settle
whether this land is appraised at productivity value" into the confident claim
that it is not. `parcel.taxroll_note` carries the reason to the site document
and the tax row.

## The wired flow

```
1. Pull Burnet parcels for free: python3 txgio_pull.py Burnet   -> cad_local/Burnet.json
2. Score it — no database, no editing:
     python3 platform/etl/export_scored.py --county Burnet --from-cad   # (see RUN.md)
   (or load into PostGIS: python3 platform/etl/load_cad_local.py --county Burnet)
3. Enrich later from our own free connectors: FEMA flood, Census growth, GLO leases.
```

Same command, same output as the Regrid flow — but on data you fully own and
can build a sellable product on. See `docs/data-sourcing-and-product.md` for the
licensing/product rationale.

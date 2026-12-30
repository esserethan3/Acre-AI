# The statewide list of large tracts

`data/inventory/statewide_large_tracts.csv.gz` lists the Texas tracts that have an account number and reach 500 acres
by their recorded acreage or by their outline: 87,054 tracts in 253 counties, 67.91 million acres of outline on 67.56
million acres of land. (Donley County has no file of its own.) It is built by `platform/bulk/large_tracts.py` from the
State's parcel files, TxGIO's StratMap Land Parcels 2026, as they stood on 2026-12-26. No owner's name is in it.

| Column | What it holds |
|---|---|
| `county`, `apn` | the county in whose file the tract stands, and its account number there: the GEO_ID, or the property number where no GEO_ID is filed (7,732 tracts) or one GEO_ID stands over several accounts (600). Some end in "_2" or "_3", as several tracts stand under one number there (Culberson, Terrell; see below) |
| `acquisition_acres`, `acquisition_basis` | the acres on the roll: the recorded legal acres, or the outline's where none are recorded or the recorded ones cannot be right. Where `accounts` is over 1 they are the acres of all the accounts together, and those have different owners as a rule (4,089 of 5,382 tracts) |
| `legal_acres`, `polygon_acres`, `discrepancy_pct` | both measures side by side, and how far apart they are |
| `pieces`, `accounts` | in how many outlines the tract is drawn (they may touch), and how many accounts stand on it |
| `lat`, `lon`, `tax_year` | a point in the tract (the middle of its largest outline or, where that lies in a bend or a hole, a point on its land), and the roll's year |

The county files behind it (`cad_local/<County>.json`, gitignored) hold each tract's boundary, its values and the
numbers of the other accounts on it (`parcel.shared_ground_accounts`). The land value there is the district's
LAND_VALUE, or the market value less improvements where the district files none (15,705 tracts) or one under a quarter
of that (1,365 tracts in 49 counties, 415 of them in Webb): such a figure is a homesite's as a rule, 1.71 dollars an
acre in Webb beside 1,845. At 339 more it is so for some of the accounts on the tract. The record says which it is
(`parcel.land_value_source`).

## What was wrong with the list of October 2026

It had 92,183 rows. All 253 of the State's files were read again between 2026-12-26 and 28, and each row was held to
them:

| Rows | Acres | What became of them |
|---:|---:|---|
| 81,399 | 60.74 million | stand with the same number and outline. At 11,020 of them the acres to buy are others now (10,024 more, 996 fewer): at 4,906 the outline is measured on the ellipsoid and comes out 0.4% larger, at 3,198 the accounts on the tract are added up, at 2,003 the acres that one account records in parts, and at 890 a record is taken where October's list had none (most of them small holdings drawn with a whole section) |
| 436 | 0.27 million | stand with another outline, nearly all with a smaller one: it was filed twice and counted twice (McCulloch, Menard), part of it was another county's (Cottle), or the State's new file draws it otherwise |
| 4,243 | 3.28 million | the same land under another number: the State's new file has new numbers (Frio, Dawson, Goliad) or has them cut short (Culberson), or the old number was a code over several accounts or several owners |
| 2,477 | 2.38 million | the same land as another account's, and folded into it: undivided interests, or a section drawn whole for each who owns a part of it |
| 1,284 | 0.67 million | another county's outline. Cottle's file holds Crockett's over again, 200 miles off (1,271); the rest are tracts on a county line that stand on both rolls |
| 1,934 | 0.77 million | no tract of 500 acres: the code of a survey, a block or a section, read as one account with all the land under it (Hale, Gillespie, Terrell, Kinney, Edwards); a smaller tract with its outline counted twice or another county's added to it (McCulloch, Menard, Cottle); or a part of a tract on which the district records the whole's acres (294 of them: Johnson 204, Reeves 28, Hutchinson 27) |
| 410 | 0.22 million | no tract of their own in the files that the State has replaced since (most of them in Goliad 163, Frio 128 and Culberson 93) |

So 5,695 of its rows, 6 in 100, were no tract of their own, the 410 not counted. The State has replaced the files of
eleven counties since: Cameron, Collin, Culberson, Dawson, Denton, Frio, Goliad, Hunt, Lubbock, Montgomery and Smith.

And 1,291 tracts of today's list stood in no row of it, by any of their numbers or by their land:

| Tracts | Acres | Why |
|---:|---:|---|
| 537 | 247,440 | their areas are filed in square metres and were read as square feet, a tenth of what they are: Roberts 191, Motley 145, Palo Pinto 70, Floyd 37, Jefferson 27, Runnels 20, Archer 17, Sabine 15, McLennan 7, Hopkins and Somervell 4 each |
| 504 | 410,565 | 379 lay inside a row that was made of several accounts (Gillespie 86, Terrell 60, Kinney 50, Hale 25, Edwards 24, Zapata 23), 45 record 500 acres or more and are drawn with less than a twentieth of them, which was taken for an error of the unit, 37 stand in the second half of Harris County's file, which was not read, and nearly all of the other 43 have their acres recorded in parts |
| 128 | 60,927 | they pass 500 acres by less than 3, nearly all of them by the better measure of the outline |
| 122 | 84,066 | they stand in the files that the State has replaced since, 101 of them in Culberson's. (That one is in square metres now and has its numbers cut short: October's builder makes 2,526 tracts of it, where this list has 3,107.) |

## What the list does not settle

- **Which of the two measures is right.** A tract is listed by either. 6,074 have under 500 acres to buy (1,202 under
  100), and at 12,625 the two are 10% or more apart. The recorded acres are the appraisal roll's, not a deed's or a
  survey's. In Eastland, Frio, Goliad, Houston and Smith they are the outline's own measure (825 tracts): that the two
  agree there confirms nothing.
- **Land that is not for sale.** By the owner's name 4,858 of the tracts (3.80 million acres) are a public body's.
  1,666 more (1.24 million) are held by others who do not sell to a developer: 1,418 by the owner's name (conservation
  land 863, schools, universities and institutes 180, refineries and chemical plants 144, utilities and pipelines 56,
  cemeteries and churches 49, quarries and cement works 41, railroads 40, landfills 29 and other plants 15) and 248 by
  the district's land-use code (commercial, industrial, utility or exempt property). The list does not mark them, as
  it holds no owner; the county files and the screen do. At 8,949 tracts the county file names no owner: at 1,138 none
  is filed, at 7,811 the accounts or rows on the tract do not agree on one. Where the accounts name different owners,
  the screen's two owner gates (public land, holders who do not sell) stop the tract if those who do not sell have
  half of it or more: by the recorded acres, or by the number of records where some record none.
- **Tracts of which the roll says nothing.** 1,113 (1.17 million acres; 104 counties; Hudspeth 356, Deaf Smith 83,
  Schleicher 69, Pecos 47) have a number and an outline, and neither an owner, acres nor a value: public land, or an
  outline whose account did not find its way into the State's file.
- **Large outlines without an account number** are not in it, as nobody can ask for them. The State's files have 1,674
  outlines of 500 acres or more numbered "0" or not at all that lie on no listed tract, 1.81 million acres in 109
  counties: Brewster 282, Pecos 150, Jeff Davis 103, Jim Hogg 96, Reeves 89. A large tract that is missing here may be
  one of these.
- **A tract inside a larger one.** In 313 places a listed tract lies within another listed one of its county, and in
  10 within one of the next county's: both accounts are on the roll with that land drawn, and nothing in the file says
  whose it is. That is why the acres of outline are half a percent more than the land. Presidio (78), Frio (21) and
  Refugio (21) have the most such places. Another 190 pairs overlap in part (105,117 acres).
- **Holdings of which hardly anything is drawn.** 56 tracts record 500 acres or more (94,202 together) on an outline
  of less than a twentieth of that: 8,959.5 acres in Trinity, 68 of them drawn. At every one the land value is that of
  the recorded acres, so they stand. But their point and their outline tell where that small part lies, and what is
  measured on the outline holds for it alone.
- **Small holdings drawn with a whole section.** 673 tracts record a twentieth of their outline or less (2 acres on a
  section of 640). At 651 of them the land value is nearer to that of the recorded acres than to the outline's (within
  a factor of two at 437), and 17 have no value to ask: they stay on the list, with the acres they record as what
  could be bought. At the other 5 it is nearer to the outline's, and the record is taken for a placeholder.
- **Recorded acres that are not used.** At 146 tracts they are refused, and the tract's record in the county file says
  why (`parcel.legal_acres_rejected`): only some of the accounts on it record any (59); together they record more than
  the land they stand on (50); the land value is the whole outline's (the 5 above); the figure is a parent tract's
  (30); or it is a unit's or a filled-in one (2).
- **Culberson's account numbers cannot be looked up.** The State's file of November 2026 has only the first ten
  characters of the district's 24, and up to 10 tracts under one of them. They are told apart by their outlines and
  recorded acres, and "_2", "_3" is added after the first: 281 rows. A tract of several pieces may stand there as
  several tracts.
- **One number over several owners.** Terrell's file has no property number on any row, and under 231 of its numbers,
  a section's as a rule, stand outlines of several owners; so they do under ten of Matagorda's and two of Willacy's.
  Each owner's outlines are a tract of their own, with "_2" or "_3" after the first: 99 rows. Two accounts of one
  owner under one number cannot be told apart, and stand as one tract.
- **Tracts in scattered pieces.** `pieces` counts them. At 448 tracts the pieces within a mile of the largest one come
  to less than 500 acres; 87 of these reach 500 acres of outline by the pieces further off.
- **Neighbouring accounts of one owner** are not joined: each is a tract of its own, and those under 500 acres are not
  listed. (`platform/portal/assembly.py` looks for them round a chosen tract.)

## Building it again

```sh
python3 platform/bulk/large_tracts.py pull --all [--again]
python3 platform/bulk/large_tracts.py dedupe        # a tract over a county line that stands on both rolls, once
python3 platform/bulk/large_tracts.py inventory     # the list, from the county files
python3 platform/bulk/large_tracts.py check         # what the list must not hold; exits 1 if it holds any of it
```

One of the first three runs at a time; a second one stops and says so. A pull that is stopped is taken up by the same
command, which leaves the finished counties as they are and says how many; a stopped `--again` starts from its first
county. Where one county holds a tract that stands on another's roll as well, `pull` takes the two together, as the
one that keeps the tract holds the other's account. `dedupe` is run after every pull, and `check` names the counties
that were pulled since the last one.

A county is pulled once, and `--again` pulls it anew. County files from before 2026-12-28 have the old list's faults
in them, and so has an index that was built from them: they are put right only by `pull --all --again`. (A county
whose file came from another source, as Burnet's did, is left as it is and has to be moved away first.) That replaces
each file, and with it what other passes stamped on it, so those passes have to be run again:

- `statewide_screen.py local --all` for the screen's own. It sees for itself which counties were pulled anew.
- `rings_bulk.py --all` for the outlines of tracts of 40 to 500 acres (this pull keeps those of its own tracts), before
  the passes that read an outline (guide 07 names them).
- `intake_chain.py --redo <passes>` for the intake's. Without `--redo` its ledger takes them for done. Its grid pass
  has a second ledger: a county in `cad_local/.grid_play.json` needs `grid_bulk.py --county` as well.
- the screen's slow passes on a shortlist cut anew, into a folder of its own: `shortlist` refuses one that holds an
  earlier cut, and `merge` writes back what the passes changed and nothing else, and passes over a tract whose outline
  or acres are others now.
- last the index: `build_index.py --all --redo --strategy-scores`. Without the flag no tract has a score, and a search
  that ranks by it finds none.

A project saved on a number that was folded into another, changed or gone has no tract in the new files. Where another
tract of the county lists the number in `parcel.shared_ground_accounts` the page of the old number names that tract,
and the monitor says once that no tract has the number any more. A saved search tells the same land as one tract that
left and another that is new.

`check` holds the list to what no list of distinct land can break: no county has more land listed than it has, no
outline lies more than 5 km outside its county (unless in Donley) or outside the State, no two rows are the same land
or the same number, each reaches 500 acres and has an account number, and every county with a file of its own has a
row. October's list broke it 10,864 times. It does not see a tract that lies within another, nor two that overlap.

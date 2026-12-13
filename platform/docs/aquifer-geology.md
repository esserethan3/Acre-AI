# Aquifer geology: the July 2026 BRACS release, and what kind of number each figure is

`platform/bulk/build_bracs_gis.py` → `data/water/bracs_geology.json` ·
`platform/etl/aquifergeology.py` → the `aquifer geology` site row ·
source read 2026-09-21, TWDB release dated 2026-07-29

## What was held, and what is held now

The platform already carried `data/water/bracs.json`, read from TWDB's BRACS
**Microsoft Access** release of **2025-01-27**: 8,269 wells with a salinity
record. TWDB also publishes the same database as six **GIS point datasets**,
updated quarterly, and the release on the page today is dated **2026-07-29**.

| | held before (Access, 2025-01-27) | added (GIS, 2026-07-29) |
|---|---|---|
| wells | 8,269 | **86,582** in Texas |
| stratigraphic picks (formation top/bottom) | — | **106,707** on 31,524 wells |
| lithologic picks | — | **453,858** on 21,674 wells |
| TDS interpreted from a geophysical log | 77 | **49,101** on 3,436 wells |
| measured laboratory analyses | 3,610 samples | **4,153** on 2,678 wells |
| geophysical log references | — | on 86,437 wells |
| counties | 182 | **255** |

Both stores are kept. 6,767 of the 8,269 Access wells appear in the GIS
release; **1,502 do not**, so discarding the older store would lose them. They
are different exports of one database and neither is a superset.

From 2026-12-13 a log's address is kept only where its file's name is numbers
and codes for the kind of log: 61,932 of the 66,473 in the release of
2026-10-28. One filed under other words, a lease's name among them, is counted
on its well and not kept (`platform/docs/oilfield-water.md`, "A well log's
address is kept only where its file's name names no one").

Source: <https://www.twdb.texas.gov/groundwater/bracs/GISdata.asp>

## Three kinds of evidence, never mixed

A salinity number is useless unless the reader can tell what kind it is, so the
row always names it:

- **measured** — a laboratory analysis of a water sample, carrying the agency
  that ran it, TWDB's own reliability note, the screened interval and the date.
- **interpreted** — a TDS *calculated from a geophysical log* by a named method
  (SP Method, Rwa Method, Mean Ro Method, Alger Harrison Method, Estepp Method,
  Torres-Verdin ETP). An interpretation of a physical measurement, not a sample.
- **picked** — a formation top or a lithology read from a log by a
  hydrogeologist. A depth, not a water quality at all.

No modelled surface is in this store and none is reported.

## Five defects in the source, each measured and handled

**1. The `.cpg` misdeclares the encoding.** Every shapefile ships a `.cpg`
saying UTF-8. Nearly every byte is UTF-8 — but not all, and GDAL dies on the
first exception with `UnicodeDecodeError` whatever encoding is requested.
Decoding everything as Latin-1 instead corrupts the correctly-encoded names.
Measured: **1,465 values are genuine UTF-8 and exactly 1 needs the fallback.**
So each value is decoded as UTF-8 and only the failures fall back, both counted.
`Los Medaños Limestone` survives intact rather than becoming `Los MedaÃ±os`.

**2. A header off-by-one that silently divides depths by a thousand.** The DBF
header ends with a `0x0D` terminator. Leaving it unread shifts every field by
one byte, and `"  7.75100000000e+03"` (7,751 ft) becomes `"   7.75100000000e+0"`
— **7.751 ft**, which parses cleanly and reads as a shallow well. Caught by
cross-checking the sentinel counts against an independent GDAL read: both give
14,346 refused hole depths.

**3. Three no-value sentinels, two of them negative and one positive.**

| field | sentinel rows | real values |
|---|---|---|
| `DEPTHTOTAL` | 14,347 at −99,999 | 72,231 |
| `DEPTH_WELL` | 62,428 at −999,999 or −99,999 | 24,154 |
| `ELEVATION` | 99 at −99,999 or −9,999 | — |
| `DEPTHTOTAL` / `DEPTH_WELL` | also 99,999 **positive** | — |

Ingested as depths these would put boreholes 99,999 ft down. Every numeric is
refused at or below −9,999 and at exactly 99,999, and the refusals are counted
in the store's own meta.

**4. Implausible depths.** Three rows carry 128,500 and 167,112 ft. The deepest
borehole ever drilled is about 40,000 ft, so that is the ceiling; 4 values are
refused and counted rather than averaged into a county's typical depth.

**5. A bottom of zero means "not picked", not the land surface.** **24,692 of
the 24,696** stratigraphic picks whose top exceeds their bottom have a bottom of
exactly 0.0 — "Dockum Group, 210 ft to 0 ft" beneath "Pecos Valley Alluvium,
0 ft to 210 ft" is the Dockum starting at 210 with **no bottom picked**. Read
literally, a fifth of the state's stratigraphic evidence would put a formation's
base above its top. The zero becomes `None` and the row renders "from 210 ft,
base not picked". Same for 1,799 of 1,814 lithologic picks; 5,970 strat picks
have neither end picked. The **4 strat and 15 litho picks that remain genuinely
inverted are kept exactly as TWDB published them and counted** — an inverted
pick is a fact about the source, not something to silently swap.

## Total depth is not well depth

`DEPTHTOTAL` is how deep the hole went (median **3,260 ft**); `DEPTH_WELL` is the
depth of the water well (median **420 ft**). They differ by an order of magnitude
because most BRACS boreholes are oil and gas holes whose logs TWDB read —
48,702 rows are well type "Oil or Gas" against 35,835 "Withdrawal of Water".
They are separate fields and the well type rides with them, so nothing
downstream can use an oil hole's total depth as a water well's drilling depth.

## Other source handling

- **2,276 rows are outside Texas** (New Mexico, Oklahoma, Louisiana, Arkansas):
  BRACS follows aquifers across the state line. Texas rows only; the rest are
  counted, not silently dropped.
- **250 of the 255 county strings appear in more than one case** (`WINKLER` and
  `Winkler`), which is why a naive distinct count returns 508. Title-cased on
  read.
- **120 `BRACS_ID`s appear on more than one row.** First kept, rest counted.
- `OWNER`, `REMARKS`, `INITIALS` and `COMMENTS` are not extracted; coordinates
  are rounded to four decimals.

## What a parcel report now shows

Winkler County:

> aquifer geology: nearest logged column 0.6 mi: Pecos Valley Aq 0 ft–199 ft;
> Lower Dockum Group 199 ft–556 ft; Permian - Dewey Lake or Rustler from 556 ft,
> base not picked · nearest INTERPRETED TDS 199 mg/L at 305 ft at 1.8 mi by the
> SP Method — interpreted from a geophysical log by the stated method, not a
> sample · 546 lithologic interval(s) logged within 5 mi (TWDB BRACS GIS point
> release 2026-07-29, read 2026-09-21) — every depth and every analysis here
> belongs to the well named, at the distance given, not to this parcel …

Hill Country Trinity (Kerr County):

> aquifer geology: nearest logged column 0.3 mi: Glen Rose Formation, Lower from
> 151 ft, base not picked · nearest INTERPRETED TDS 832 mg/L at 243 ft in the
> Glen Rose Formation, Lower at 0.8 mi by the Alger Harrison Method — …

Where nothing is within five miles (Llano County):

> aquifer geology: no BRACS well with a formation, lithology or salinity record
> within 5 mi of the centroid in Llano County … BRACS logs the mapped brackish
> aquifers, so no record here is not a finding about the rock or the water

**Spatial resolution is the distance, and it is always published.** There is no
interpolation, no surface, no kriging: the nearest evidence is reported with how
far away it is, which is the honest resolution of point evidence.

## Found while doing this, and since taken up

The stratigraphic-picks zip contains a file the GIS page does not link:
**`BGPZ_20260910_GIS.zip`**, dated 2026-09-11 — designated Brackish Groundwater
Production Zone boundaries far newer than the **2019-03-28** set the page offers.
The open question was whether the newer file is the current designation, since a
production zone is a regulatory act and the page still points at 2019.

**It was answered from the data rather than by asking.** Both releases are now
held and both are read by `platform/bulk/build_bgpz.py`. The 2026 file is a
strict superset of the 2019 file, and — the part that mattered — it does **not
re-date the older designations**:

| release | zones | `DESIG_DATE` | aquifers |
|---|---:|---|---:|
| 2019-03-28 (the page links this) | 31 | 2016-10-20 ×8, 2019-03-28 ×23 | 6 |
| 2026-09-10 (unlinked, nested) | 35 | 2016-10-20 ×8, 2019-03-28 ×23, **2026-09-10 ×4** | 7 |

Every 2019 zone appears in the 2026 file under the same BGPZ id, aquifer,
geologic unit **and designation date**. None was dropped and none was re-dated.
The builder asserts all three and refuses the verdict otherwise, because a newer
file that quietly moved 31 regulatory dates forward would be changing an act of
the State, not refreshing a layer.

The four added zones are the **Hill Country Trinity**, designated 2026-09-10:

| BGPZ | aquifer (TWDB's `AQ_NAME`) | geologic unit |
|---|---|---|
| `HCTU1`, `HCTU2` | SOUTHERN TRINITY | Upper: Glen Rose |
| `HCTM1` | SOUTHERN TRINITY | Middle: Glen Rose–Hensell–Cow Creek |
| `HCTL1` | SOUTHERN TRINITY | Lower: Sligo–Hosston |

A seventh aquifer joins the register, and the Hill Country — where this
platform's priority counties sit — gains a designation it did not have. See
`platform/docs/water-coverage.md` and the `brackish_production_zone` row.

### What the row says, and what it refuses to say

A BGPZ is a **regulatory designation with a date**, not a measurement. The row is
kept off the brackish-evidence row beside it on purpose: that one carries TDS
somebody measured in a sample or interpreted from a geophysical log, this one
carries an act of the State under House Bill 30. Folding them together is how a
legal boundary starts reading as a finding about the water.

> brackish production zone: the centroid lies inside a designated Brackish
> Groundwater Production Zone — Lower:Sligo-Hosston (HCTL1) in the SOUTHERN
> TRINITY, designated 2026-09-10 under House Bill 30, 84th Legislature (2015);
> Texas Water Code §16.060 — a designation is not a measurement, not a yield and
> not a permit …

**Per-zone dates are never folded.** The zones stack by depth, so one point can
sit over three designations in three geologic units; where those carry different
dates the row reports each, oldest first. A designation made in 2016 and one made
this month are different regulatory facts ten years apart.

**The row is silent outside every zone.** Thirty-five zones do not cover Texas,
and "not in a BGPZ" on every parcel in the state is noise, not a finding.

**The row names the county**, because a designation is a regulatory fact and the
district that will actually permit a well under it is local. A zone spans many
counties, so the row names the one the centroid is in. This is also what the
marker audit reads: every siteline's source must mention a `parcel.*` field so
`spotcheck --markers` can pair a marker family with the row that renders it. The
first version of this row read only `location.lat`/`location.lon` and the audit
caught it — correctly, since a row invisible to the audit is a row whose backing
nobody checks.

### Still open

The **2019 package also carries per-aquifer depth grids** —
`HB30_BGPZ_grid_depth_values_*` for CzWx1, GCLL1, GCLL2, GCML1 and more, 256
files in all — which are the modelled top and base surfaces of each zone. Those
are *interpreted/modelled* surfaces, not picks, and are not in this store. The
2026 release ships boundaries only, so the depth grids have no 2026 counterpart
and it is not established that the 2019 grids describe the 2026 zones. Next
action: read the grid schema and decide whether a depth surface can be published
against the newer boundaries at all, or only against the 2019 ones.

## Tests

`platform/etl/test_etl.py`, block `aquifergeology`: the release date is the
source's and not the build date; the release is held whole; non-Texas rows and
duplicate ids are counted; county strings are folded to a Texas-sized count; the
sentinels are refused and no sentinel or impossible depth survives; hole depth
and well depth stay an order of magnitude apart; the zero-bottom convention is
read as an unpicked base and almost nothing remains inverted; accented names
decode rather than becoming mojibake; a salinity figure always says whether it
was measured or interpreted; every figure carries its distance; and a search
that finds nothing says so at its radius instead of going silent.

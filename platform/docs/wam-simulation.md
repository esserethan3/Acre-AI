# Running a WAM: what it would take, and why this environment cannot

**Determination date: 2026-09-18.** This page records a feasibility finding, not a
result. It exists because `data/water/wam.json` deliberately holds **no availability
figure**, and a reader is owed the reason and the exact conditions under which that
would change.

## The question

Texas allocates surface water by prior appropriation. TCEQ decides whether a new
water right can be granted by running a Water Availability Model for the basin. The
figure that answers "could a new right be granted here" is **unappropriated flow**,
and it is a model *output*. What this repository holds — 21 basin decks, 15,280
control points, 10,570 water-right records, 486 naturalized flow series — is the
model *input*. The question was whether the simulation itself could be run here for
one basin, reproducibly and with validation, so that a derived store could carry a
real modelled figure.

The answer is **no**, for reasons that are structural rather than temporary.

## What the authoritative documentation establishes

TCEQ's own WAM page states that TCEQ publishes the basin input files and that
"Texas A&M University maintains these programs, executables, and manuals." The
maintainer's site is `https://wrap.engr.tamu.edu/` (read 2026-09-18; the site states
it was last updated 8 September 2025).

**The simulation engine is SIM**, one of eight WRAP programs. From the WRAP
Fundamentals Manual (TWRI TR-283, August 2025, 116 pages), Chapter 1:

> "Executable program files are available for use on desktop computers with the
> Microsoft Windows operating system. The public domain executable software and
> documentation may be freely copied."

and

> "The programs can be executed using any of the optional means provided by
> Microsoft Windows."

The WRAP Programs page says the same in distribution terms: "All eight of the WRAP
programs (executable files with filename extension exe) are stored together at the
download site in a compressed zip file with filename ProgramsWRAP.zip." The current
versions are dated August 2025 for WinWRAP, SIM, SIMD, TABLES and HYD.

**Licensing is not the obstacle.** The manual says the software is public domain and
may be freely copied. The obstacles are the runtime and the distribution channel.

### Required input files for one SIM run

Fundamentals Manual Table 1.2. A simulation is performed with SIM using a file
describing water resources development, allocation and management, plus hydrology:

| Extension | Role |
|---|---|
| `root1.DAT` | **Required.** Water resources development, management and use — control points, water rights, job control. |
| `root2.FLO` | Monthly naturalized river flows. |
| `root2.EVA` | Monthly net evaporation-precipitation depths. |
| `root2.DIS` | Watershed parameters for distributing naturalized flows from gaged to ungaged control points. |
| `root2HYD.DSS` | *Alternative* to FLO/EVA — the same hydrology as binary HEC-DSS records. |

**Every one of the 21 acquired decks carries the complete set: `.dat`, `.flo`, `.eva`
and `.dis`, 21 of 21 verified 2026-09-18.** The inputs are not the gap. Nothing needs
to be re-acquired to run a basin; only the engine is missing.

### Output files, and which one carries availability

| Extension | Role |
|---|---|
| `root1.MSS` | Message file — trace, **warning and error** messages. The first thing to read; a run that produced an OUT file is not a run that succeeded. |
| `root1.OUT` | Main simulation results, read by TABLES. |
| `root1.SOU` | Main results as columnar tables. |
| `root1.DSS` | Main results as binary HEC-DSS, read by HEC-DSSVue. |
| `root1.YRO` | Yield-reliability analysis output. |

SIM computes **three** stream flows at every control point, and they are not
interchangeable. From Chapter 3:

> "Regulated flows are physical flows considering all water rights in the input
> dataset. Unappropriated flows are available for further appropriation after all the
> water rights receive their allocated share. Regulated flows may be greater than
> unappropriated flows due to instream flow requirements at the site or commitments
> to other rights at downstream control points."

The availability series is extracted from the SIM `.OUT` file by the post-processor
TABLES, driven by a `root.TIN` input file whose record identifiers select the table.
The relevant identifier is **`2UNA` — unappropriated stream flow (control points)**;
its neighbours `2NAT` (naturalized) and `2REG` (regulated) answer different
questions and must not be substituted for it.

## The blocker, stated exactly

Three layers, any one of which is sufficient on its own.

1. **The engine is distributed only as a Windows executable, and no source is
   published.** TAMU distributes `.exe` files. The Fortran source for SIM is not
   offered on the WRAP site. `gfortran` is installable in this container, but there
   is nothing to compile.

2. **The download endpoint refuses unauthenticated requests.** The "Download WRAP
   Programs" link on the WRAP Programs page points at a personal Microsoft
   SharePoint/OneDrive folder, which returned **HTTP 403** to a plain request on
   2026-09-18. That is a refusal and it is recorded as one. It was not retried and no
   attempt was made to work around it.

3. **This environment has no Windows runtime and no room to build one.** No Wine is
   installed; `wine64` from the distribution would pull **101 new packages**, against
   **1.4 GB** of free disk, and existing data is not deleted to make room. Even
   granting all of that, a WRAP run under a compatibility layer would be an unvalidated
   execution path, and an unvalidated path cannot produce a defensible availability
   figure.

## Minimum requirements to unblock

Anyone picking this up needs all of the following. Nothing else is missing.

- A Microsoft Windows environment (the documented and only supported runtime), or an
  equivalently validated Win32 compatibility layer.
- `SIM.exe` and `TAB.exe` (TABLES) from the TAMU distribution, obtained through
  authorized access to that OneDrive folder. `WinWRAP.exe` is convenience, not a
  requirement — the manual states the programs "can be run as individual executable
  programs without using WinWRAP."
- The basin's four input files. **Already held, for all 21 basins.**
- A `root.TIN` file selecting `2UNA` so TABLES writes unappropriated flow out of the
  SIM `.OUT` into a `.TOU`.
- Validation evidence before any figure is published: the `.MSS` message file read
  for warnings and errors; the simulation period confirmed against the deck's own JD
  record; the units confirmed rather than assumed; and the extracted series confirmed
  to be `2UNA` and not `2NAT` or `2REG`.

### One practical trap already found

Four of the 21 decks mix filename case between the `.dat` and its hydrology files —
`cyp03.dat` with `Cyp03.eva`; `red8.dat` with `Red8.eva`; `red3.dat` with `Red3.eva`
and `Red3.fad`; `trin3.dat` with `Trin3.eva` and `Trin3.flo`. On Windows this is
invisible, because the filesystem is case-insensitive and the manual's rule that
"certain files used in a single execution must have the same filename root" is
satisfied. **On a case-sensitive filesystem those are different roots and SIM would
not find the hydrology.** Whoever runs a pilot on Linux under a compatibility layer
must normalize case first, and should say so in the run record.

## What must remain true of any future result

- `data/water/wam.json` stays an **input inventory**. Its guard against carrying an
  availability field stays in place. A simulation result does not belong in the store
  that describes the simulation's inputs.
- A verified result goes in a **separate derived store**, carrying explicit links to
  the input versions, the WRAP program version, the scenario configuration, the
  execution date, and the validation evidence above.
- **A file produced by a process is not a result.** Availability is published only
  after the output is confirmed to represent the claimed quantity.
- Any modelled unappropriated flow is a **scenario-dependent model result**. It does
  not establish a parcel's deliverable supply and it does not establish legal
  authorization to divert. The decks themselves are scenario-specific — the "Full
  Authorization" runs held here assume every water right diverting its full
  authorized amount, which is a modelling assumption, not a description of the river.

## Sources read

| Document | URL | Read |
|---|---|---|
| TCEQ Water Availability Models | `https://www.tceq.texas.gov/permitting/water_rights/wr_technical-resources/wam.html` | 2026-09-18 |
| WRAP Modeling System (TAMU) | `https://wrap.engr.tamu.edu/` | 2026-09-18 |
| WRAP Programs | `https://wrap.engr.tamu.edu/wrap-programs/` | 2026-09-18 |
| Manuals and Reports | `https://wrap.engr.tamu.edu/wrap-manuals/` | 2026-09-18 |
| Fundamentals Manual, TWRI TR-283 (Aug 2025) | `https://wrap.engr.tamu.edu/wp-content/uploads/sites/84/2021/07/FundamentalsManual.pdf` | 2026-09-18 |

The Reference Manual (TR-255), Users Manual (TR-256), Hydrology Manual (TR-431),
Daily Manual (TR-430) and the December 2025 Synthesis Report are on the same page and
are the next documents to read when an executable becomes runnable — the Users Manual
carries the complete file table (its Table 1.2) of which the table above is the
subset pertinent to a monthly SIM run.

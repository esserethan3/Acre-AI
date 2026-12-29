# County call sheet — closing the spec gaps

Written in August 2026 for the last of the first 14 counties; all of them have
been read since. The questions are the same for any county whose order nobody
has read: `platform/docs/ordinance-queue.md` lists those, the ones with the most
leads first.

**Why this is the bottleneck:** a county scoring on statutory floors carries
±40-point confidence bands. A verified spec tightens the band *and* unlocks real
yield — Burnet went from unknown to "80 lots on a 40-acre tract" the moment its
rules were confirmed. No vendor sells this. It's the moat.

---

## Call the County Clerk first

Adopted subdivision regulations are enacted by an **order of Commissioners
Court**, and those orders are **recorded with the County Clerk**. The Clerk can
confirm the adopting order and date from the record — that is the authoritative
answer.

Development Services / Environmental will hand you whatever PDF is on their
shelf. That is how you end up with a draft. Ask them for *detail*; ask the Clerk
*which document is law*.

## The four questions

1. **"What's the currently adopted version of the county's subdivision /
   development regulations, and what date did Commissioners Court adopt it?"**
2. **"Is the version dated ______ the adopted one, or still a draft?"**
   (Fill in whatever the county website is serving.)
3. **"For a lot on an individual water well with a septic system, what's the
   minimum lot size? And is there also a cap on the total number of lots based
   on the subdivision's total acreage?"**

   **The second half is the most important question on this sheet.** In every
   single county checked so far that has both numbers, the *density divisor*
   governs yield and is stricter than the stated lot minimum:

   | County | Stated minimum | Actual divisor | Error if you only ask #1 |
   |---|---|---|---|
   | Blanco | 5 ac | ÷ 6 | 20% too many lots |
   | Kendall | 3 ac | 10 ac/lot | **3.3x too many** |
   | Gillespie | 6 ac | ÷ 8 | 33% too many |

   Ask for both numbers, every time.
4. **"Can you email me the PDF of the adopted version, or tell me where it's
   posted?"** Always get the document; the citation is the provenance.

Optional, if they're willing (each one is a field the engine already models):
- Does the county still ask for a **preliminary plat**? (State law has barred a
  county from requiring one since September 1, 2019, unless another law of the
  State lets it: Local Government Code 232.00285. Many rule books still print it.)
- What **fiscal surety** is required — amount, instrument, how long the developer
  has to build, and what bond for the upkeep follows, for how long?
- On wells: how many **test wells** does the plat need, by the acre or by the lot?
- Minimum **road frontage** per lot?

## What to bring back

Three things and it can be recorded as VERIFIED:

1. The adopted document (PDF or URL)
2. The adoption / last-amended date
3. The lot minimum **and** any density cap, with section numbers

## If the phone doesn't work

Email the County Clerk as custodian of records:

> Under the Texas Public Information Act (Gov't Code ch. 552), I request a copy
> of the currently adopted [County] Subdivision/Development Rules and
> Regulations, together with the Commissioners Court order adopting them and the
> date of adoption.

They must respond promptly — generally within 10 business days, or explain why
not. Slower than a call, but it produces a paper trail, which is better
provenance than a verbal answer anyway.

---

## Contacts

Verify names when you call — elected officials change. Numbers below were
gathered from public directories and county sites and are a starting point, not
a guarantee.

| County | Status | Courthouse | Clerk / main |
|---|---|---|---|
| **Travis** | ✅ verified | Austin | — |
| **Comal** | ✅ verified | New Braunfels | — |
| **Burnet** | ✅ verified 2026-08-07 | 220 S. Pierce St, Burnet 78611 | Development Services (512) 756-5437 |
| **Gillespie** | ✅ verified 2026-08-07 | 101 W. Main St, Fredericksburg | Engineering Dept |
| **Kendall** | ✅ verified 2026-08-07 | Boerne | — |
| **Bandera** | ✅ verified 2026-08-07 | Bandera | — |
| **Medina** | ✅ verified 2026-08-07 | Hondo | — |
| **Guadalupe** | ✅ verified 2026-08-07 | Seguin | — |
| **Blanco** | ⚠️ draft only — **call this one** | 101 E. Pecan, Johnson City 78636 | Clerk (830) 868-7357 · Judge (830) 868-4266 |
| **Atascosa** | ✅ verified 2026-08-07 | Jourdanton | — |
| **Real** | ✅ verified 2026-08-07 | Leakey | — |
| **Williamson** | ✅ verified 2026-08-07 | Georgetown | — |
| Hays | ✗ unverified (moratorium — see note) | San Marcos | — |

**Note on Hays:** verifying its spec will *not* make Hays parcels scoreable. A
verified groundwater permit moratorium currently excludes all 115,534 of them —
that gate is real and correct. Verify Hays for when the moratorium lifts, not to
unlock inventory today.

## Recording the answer

Send the document + date + sections and it gets written into
`county_rules.yaml` with full provenance. What "verified" requires:

- `status: VERIFIED`, `severity: BLOCKING`, `source_type: primary_ordinance`
- a `source_url` that actually resolves
- a `note` quoting the provision **verbatim** with its section number

A draft is never promoted. A value without a section citation is never promoted.
That discipline is the reason the scores mean anything.

See `docs/gap-closure-protocol.md` for the batching strategy and the field notes
from the Burnet, Blanco, Bandera, Medina, Guadalupe, Kendall and Gillespie work.

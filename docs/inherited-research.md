# Inherited research — what came in from earlier AI chats, and what survived

Before Acre-AI existed in this form, the same problems were worked through in
other AI chat sessions (DeepSeek). Those transcripts contain real findings mixed
with confident-sounding fabrication, and the two are indistinguishable by tone.
This page is the triage record so the same material never has to be argued about
twice.

## The rule

**Nothing from a transcript enters the repo as fact. It enters as a hypothesis
to check against the live source.**

A prior chat is a lead, not a citation. It has no provenance: you cannot tell
which claims came from reading a service and which came from predicting what a
service probably looks like. That is exactly the failure mode the rest of this
engine is built to refuse — `landingest` makes every field carry a `source_url`
and a `status` for the same reason.

Three outcomes, all recorded below:

| Outcome | What happens |
|---|---|
| **Verified against the live source** | goes into code, with the verification date |
| **Already known** | nothing changes; noted so it is not re-investigated |
| **Contradicted** | written down here explicitly, so it cannot come back |

## Verified and absorbed

### GLO layer 13 is a real data layer — our map wrongly omitted it

The transcript's GLO `EnergyResources` layer list included
`13 = Historical Pooling Agreements`. `platform/bulk/glo_energy_bulk.py` had 13
in its *label-only, omitted* list.

Checked against `MapServer?f=json` on 2026-08-09: **13 is a Feature Layer with
3,169 statewide records**, and 14 is its label layer. The transcript was right
and our file was wrong. Fixed.

Also learned in the same read: ids **15–17 do not exist on the service at all**,
so a gap in the id map is not always a deliberate omission. That note is now in
the file, because the absence of a comment explaining a gap is how the gap gets
"fixed" wrongly later.

Everything else in the transcript's layer list matched the live service exactly.
That corroborates the warning already at the top of `glo_energy_bulk.py` — that
earlier AI-generated scripts called layer 0 "Oil & Gas Leases" when layer 0 is
the Well Inventory and layer 1 is Oil & Gas. The transcript is where those
scripts came from, and it hallucinated layer names repeatedly elsewhere in the
same conversation. **One correct list in a transcript does not make the
transcript reliable** — it was checked line by line, not adopted.

### The transcript's paging bug was in our code too

Every ArcGIS downloader in the transcript paged with `resultOffset` and no
`orderByFields`. That is the exact bug that cost `twdb_wells_bulk.py` 6 of
11,006 well records in total silence — the service is free to return rows in a
different order per request, so consecutive pages overlap and skip, and nothing
errors.

Reading it in someone else's code sent me back to ours: `glo_energy_bulk.py`
had the same bug and the same missing reconciliation. Both are now fixed there —
sorted paging, plus an **unconditional** count check against the service's own
`returnCountOnly`.

Re-verified after the fix: layer 13 statewide pulls 3,169 of 3,169 reported,
with 3,169 distinct OBJECTIDs — no duplicates, no gaps.

Note the shape of this one. The transcript contributed nothing correct here; it
contributed a *pattern to go look for*, and the bug it found was ours. That is
the most valuable thing an old chat can do.

## Already known — no change needed

**`data.geographic.texas.gov` is not machine-accessible.** The transcript burned
significant effort discovering that every API path there returns 403/404 because
the portal is a reCAPTCHA-protected SPA, not a CKAN instance.

This is already documented in three places from independent discovery:
`ROADMAP.md` ("advertises Query but rejects every query op"),
`platform/docs/free-parcel-data.md` ("Live API (gated)"), and `cad_local/README.md`.

The one detail worth adding is the *mechanism* — it is reCAPTCHA gating, not a
misconfigured endpoint or a missing key. Nothing to negotiate and nothing to fix
with a better User-Agent. **Use the per-county download.** That is what
`txgio_pull.py` does.

## Contradicted — do not re-absorb

### The vendor comparison table is wrong about Regrid

The transcript contains a data-vendor comparison describing **reGrid** as a
"renewable energy site selection tool" with "no ownership/title data."

This is flatly false. Regrid is a parcel-data company; ownership is its core
product. Acre-AI is currently running on **50,601 licensed Regrid parcels for
Burnet County**, whose owner names drive the acquisition sub-score and the
contact sheet. The table describes a different company.

If that table is consulted again, discard it. Regrid's actual terms are recorded
verbatim in `docs/data-licensing.md`, from the license itself.

### Its pricing figures are estimates and conflict with observed reality

The table's dollar figures are self-labeled estimates. The Regrid Data Store
was read directly in 2026-08: **$300 Standard / $500 Premium per county**, plus
per-add-on pricing. Use the store, not a remembered number — and note that
these pages change, so re-read rather than cite this line.

(Related and separate: I quoted a stale $100–$400 range from a blog post earlier
in this project and was corrected by a screenshot of the live store. Same
lesson, same direction.)

### Its file-count scans are not usable

A county-scan run in the transcript reported "235 Burnet/Llano references across
54 files." The matches include occurrences inside `.py` source — county names
appearing in argument defaults, docstrings, and test fixtures — so the number
counts code mentioning a county alongside data about one. It measures nothing.

## What was already superseded

The transcript's bulk-download scripts are obsolete. `platform/bulk/` already
does this work with the properties those scripts lack: sorted paging,
unconditional reconciliation, checkpoint/resume on long jobs, and — the part
that matters most — **verification of each fast path against the live per-parcel
connector it replaces** (12/12 agreement for wells, 12/12 for flood). A bulk
path that quietly disagrees with the reference implementation is worse than no
bulk path, and none of the inherited scripts check.

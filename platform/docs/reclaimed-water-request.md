# Reclaimed water under 30 TAC Chapter 210 — one records request, sent 2026-10-31

**Round 6, step 55 (2026-10-31): the send packet is built**, for the channels TCEQ designates for public information
requests, read that day: `records_requests/water/TCEQ_RECLAIMED_WATER_PACKET.md`, logged in
`records_requests/water/tceq_reclaimed_request_log.csv`. Ethan sends it; nothing has been sent. The packet's letter
follows this page's asks, and asks for an itemized estimate before any charge at all, because TCEQ fills a request
costing $15 to $40 and invoices it unless an estimate is asked for.

**Sent 2026-10-31; TCEQ's estimate of 2026-11-13.** The request went from Ethan's Gmail on 2026-10-31 at Ethan's
instruction, and TCEQ received it on 11-02 (PIR 122177). On 11-13 TCEQ wrote that it had located information
responsive to the request and sent an Itemized Estimate of Charges: $72.00, for 240 minutes of non-programming labor
and overhead, with no deposit. A written acceptance is due by the tenth business day after its letter, or the request
is withdrawn; the acceptance is a draft for Ethan, and the records follow within ten business days of it
(`oilfield-water.md`, round 6, step 55). The rest of this page is the request as prepared.

Prepared 2026-09-18. **Nothing on this page sends anything.** There is no mailer, no
address book and no transport behind this page; it exists so that a person can
decide whether to ask, and so that the search which made the request necessary
is on the record rather than assumed.

## What we hold already, and where it stops

`platform/etl/wateruse.py` carries TCEQ's Chapter 210 rules, read from the
agency's own Requirements for Reclaimed Water page on 2026-09-18, and the
outfalls site line renders them beside any permitted discharge near a parcel:

| | |
|---|---|
| **municipal** | TCEQ must give written approval before a provider supplies Type I or Type II reclaimed water to another party. Form TCEQ‑20427, with a water reuse **contract** and an operation and maintenance plan attached (30 TAC 210 subch. A–D). |
| **industrial, on site** | a producer of **Level I** industrial reclaimed water may use it **on site with no notification to or approval by TCEQ at all**. |
| **industrial, off site** | written approval is required before Level I water is reused off site, and before any Level II reuse. Form TCEQ‑20094 (30 TAC 210 subch. A, B, E). |
| **water rights** | reclaimed water that never enters a state watercourse does not become state water, so it is not subject to water‑right restrictions or calls. |
| **Edwards** | special requirements apply in the Edwards Aquifer area. |

That answers *what the rules are*. It does not answer the question a buyer
actually asks — **is there reclaimed water available near this property, and to
whom has it already been committed** — because a permitted discharge is not an
available reclaimed supply, and a contract between a provider and one customer
is what decides whether any of it is spoken for.

## The search that makes this request necessary

Three TCEQ sources, read 2026-09-18, each answering HTTP 200:

1. **Requirements for Reclaimed Water** (`/assistance/water/reclaimed_water.html`)
   — describes how to apply; publishes no list of who has been authorised.
2. **Look Up Data and Records Online** (`/agency/data/lookup-data`) — no link
   whose text or address mentions reuse, reclaimed water, Chapter 210 or
   effluent.
3. **Download Raw Datasets** (`/agency/data/lookup-data/download-data.html`) —
   the same, and it is the index that does list the Water Rights Database,
   Groundwater Conservation Districts and the Surface Water Quality Monitoring
   system. Fourteen water‑related datasets; no reuse register among them.

So the conclusion is not "we could not find it" but "the agency's own two data
indexes do not publish one." That is what a request is for.

## The request, as it was made

**To:** TCEQ, through the agency's public information process
(`https://www.tceq.texas.gov/agency/data/records-services/reqinfo.html`). The
exact office and address should be taken from that page at the time of sending,
not from here.

**Ask for, under the Public Information Act:**

1. A list of **authorisations granted under 30 TAC Chapter 210** — municipal
   reuse authorisations on Form TCEQ‑20427 and industrial reuse authorisations
   on Form TCEQ‑20094 — showing for each: the authorisation number, the
   authorised **provider**, the county, the date granted, the **type or level**
   (Type I / Type II municipal; Level I / Level II industrial), and whether the
   authorisation is current.
2. Whether the agency maintains that list in a **database or spreadsheet**, and
   if so the export format, so that a future request can be for the data rather
   than for documents.
3. If no such list is maintained, a statement to that effect, and the record
   series or file location where individual Chapter 210 authorisations are held.

**Ask FIRST for the cost.** Request the charge estimate before any production,
as the other prepared requests in this repository do.

**What must NOT be asked for:** the reuse contracts themselves. A contract
between a provider and a customer is commercial information, is not needed to
answer whether a supply exists, and asking for it would make a simple request a
contested one.

## What an answer would and would not establish

- It would establish **who is authorised to supply reclaimed water, where, and
  at what level** — the missing half of the rules we already hold.
- It would **not** establish a volume. An authorisation is permission to reuse,
  not a quantity, and none of these forms states one.
- It would **not** establish availability to a particular property. A provider
  authorised to supply reclaimed water has not thereby agreed to supply it to
  anyone, and Level I industrial water used on site needs no authorisation at
  all — so an absence from any register is not an absence of reuse.

## The import path, built before the answer (2026-09-21)

Nothing waits on this request but the data. When a response arrives — a CSV or
a workbook, with whatever column names the agency uses — it drops in with:

    python3 platform/bulk/import_reclaimed_auth.py --file <response> --received YYYY-MM-DD --request-ref <TCEQ's reference>

`import_reclaimed_auth.py` maps the agency's columns to fields by meaning
(permittee / WQ permit / NPDES / PWS id / type / level / approved uses / county /
date / status), records the mapping it made in the store's meta beside the file's
SHA-256 and the received date, and refuses — naming the columns it saw — a
response with no identifier column at all.

**Joined on an identifier, never a name.** A WQ or NPDES permit number is
normalised the way the rest of the estate normalises it and looked up in
`data/water/outfalls.json` for a point; a PWS id reaches a location through the
service-area layer. A row carrying a provider name and neither identifier is
kept, counted as `unlinked_name_only`, and reaches no parcel — two utilities can
share a trading name. Where a row does reach an outfall, the store's own TPDES
label (`WQ0010001-001`) is the permit the line renders, because that is the
name the estate already uses for that outfall; the value the response carried,
when it differs (a bare NPDES number in a "permit" column), is kept beside it
as `permit_as_received`, not overwritten.

`platform/etl/reclaimedauth.py` then renders, on the wastewater-outfalls line,
the documented authorisations within 5 mi of a centroid or serving its area:
provider, permit, type or level, approved uses, date, status, distance — and,
every time, that an authorisation is permission, not a volume, not a contract
and not availability to that parcel. Until the store exists the module answers
with nothing and the line keeps saying no register is held, which is the truth.
`data/water/freshness.yaml` declares the store so the freshness page reports it
as **MISSING** rather than letting an absent file pass unnoticed.

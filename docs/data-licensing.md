# Licensing parcel + records data — Regrid and TexasFile

How to actually buy it, and the contract terms that matter for an engine whose
product is a **derived score**. Verified against the vendors' published terms
2026-08-08.

> **The one thing to understand before either call.** Acre-AI does not resell
> parcel data. It reads attributes, computes a 0–100, and delivers the score.
> Under both vendors' *standard* terms that is a **derivative work**, and both
> standard terms prohibit it. So the purchase is not "can I buy the data" —
> it is "can I buy a license that permits derived output." Raise it in the
> first call, in writing, before money moves. Discovering it at renewal or at
> termination is the expensive version.

---

## Regrid

Regrid publishes a standard license, which makes it the tractable one.

### Purged — 2026-10-09

The Regrid subscription was cancelled. On 2026-10-09, on Ethan's instruction, everything that involved the Regrid
data was destroyed:
- the Data Store export (`cad_local/regrid/`), the county file built on it (`cad_local/Burnet.json`), its index file
  and every per-parcel Burnet cache, on the build box;
- every Burnet derivative that had been committed (`data/burnet/`, `data/inventory/burnet_*`,
  `platform/app/scored_burnet_develop_and_sell_lots.geojson`, the Burnet report, storyboard and captions), removed
  from this branch's entire history (history rewritten; the branch was force-pushed).

Burnet is out of the index until it is rebuilt from a public source (TxGIO StratMap Land Parcels). Copies outside
this repository (other branches, the VM's data directory, files already delivered) are not covered by this note.

On 2026-10-12 the Regrid Burnet exports that had been uploaded to the build session (`tx_burnet` in CSV, SQL, KML,
GeoJSON, Shapefile and GeoPackage form, eight archives, about 1.4 GB unpacked) were found in the session's upload folder
and destroyed as well.

### Standing permissions on file — Burnet County, 2026-08-09

Obtained in writing from Regrid before any data was processed. Keep this
section current: it is the answer to "under what terms do you hold this?" in
diligence, and an unrecorded permission is the same as no permission.

> "AI-assisted development tooling is permitted for writing, testing, and
> debugging the ingest code as described, provided the parcel data is not used
> for AI training or otherwise shared with third parties."
>
> "For the Burnet data, you may proceed under the Data Store license terms. I'm
> comfortable with those terms governing the data going forward."

Two things this settles, and one it does not:

- **AI-assisted development is permitted**, bounded by two conditions: no use
  for AI training, and no sharing with third parties. Both hold — the assistant
  reads files to write and debug ingest code, and the export redaction already
  prevents raw values reaching anyone else.
- **The Data Store license governs**, notwithstanding the refund. Worth having
  explicitly: the store EULA attaches to a purchase, so a refunded purchase
  leaves the terms ambiguous, and ambiguity is worse than a restrictive license
  because it grants nothing at all.
- **It does not grant anything beyond the Data Store terms.** Attribution,
  no-resale, no-sublicensing and delete-on-expiry all still bind. Anything
  wider still needs the enterprise conversation
  (`docs/regrid-call-playbook.md`).

Regrid also refunded the Burnet purchase and provided the data at no cost,
saying they were "excited to see what we can get done within Burnet County."
That is a business-development posture, not a license — it is leverage for the
derivative-works rider, not a substitute for one.

### What the Data Store license requires of us

Distinct from the API terms quoted below, and this is the document that governs
Burnet. Verbatim, from `app.regrid.com/store/license`:

| Topic | Clause |
|---|---|
| Grant | "Loveland grants a nonexclusive, non-transferable license to LICENSEE to use the data" |
| **Permitted — explicitly** | "Load the data and associated attributes into databases or search servers" · "Use the data as features in machine learning models" · "Render high resolution parcel polygons on maps viewable by Licensee's customers" |
| Prohibited | "(a) creating, offering, or selling a website, product, or service that may compete with any of Loveland's products or services; (b) reselling the Data to third parties; (c) sublicensing the Data to third parties; or (d) otherwise making the Data available to third parties" |
| AI / blockchain | "may not upload the Data to, or use any Data with, any public artificial intelligence … or other public or third party AI product or service" — **waived for development tooling per the permission above** |
| **Attribution** | "credit LOVELAND Technologies as a Data Source with a **link to regrid.com** on each public facing webpage" |
| Updates | "a one time export of the selected data, with no further data updates" |
| Termination | "Upon expiration of the Term the LICENSEE will promptly either cease all use of the data or delete the data entirely" |
| Refunds | "All purchases are final" |

**The derivative-works restriction in the API terms does not appear here.** The
Data Store agreement instead names databases, ML features and customer-facing
parcel maps as permitted uses — which is most of what this engine does. The
binding constraints for us are attribution (a real link, not text),
no-redistribution of raw values, and delete-on-expiry.

### What the standard license says

From `https://regrid.com/terms/api` (verbatim):

| Topic | Clause |
|---|---|
| Grant | "a non-exclusive, **non-sublicensable**, non-transferable license, during the Term … to access, use the Services" |
| Transfer | may not "sublicense, lease, rent, loan, distribute, or otherwise transfer the Software, API, or Documentation to any third party" |
| Integration — **allowed** | "Integrate parcel data into Customer's apps, products, and services"; may "show parcel boundaries on Customer's Leaflet, Mapbox or ESRI, or other interactive map" |
| **Derivative works** | may not "… extract or process the Data … in any derivative works other than the web and mobile applications" — requires "written approval from Company, and additional fees may be applicable" |
| Termination | "must destroy all parcel records in accordance with Section 9" |

Two readings of the derivative-works clause are live: a narrow one (you may
derive, but only inside your app) and a broad one (any processing outside the
app needs written approval). **A delivered PDF scorecard, a CSV export, or an
emailed shortlist is outside the app under either reading.** Get it named
explicitly.

No attribution requirement appears in the grant section. Confirm anyway —
attribution is cheap and worth trading for.

### The four ways to buy

| Path | Where | Fit |
|---|---|---|
| **County / state data store** | `app.regrid.com/store` — card or ACH, self-serve | Fastest. Standard license, no negotiation. Fine for internal evaluation. |
| **Nationwide / state bulk** | `regrid.com/parcels` | Whole-state files; still standard terms unless negotiated |
| **Self-serve API plans** | `app.regrid.com/api/plans` — monthly | Per-parcel lookups; standard API ToS |
| **Enterprise** | `regrid.com/enterprise` form · `parcels@regrid.com` · (888) 4RE-GRID | **The only path where the derivative-works rider is negotiable.** Their stated process: consult → evaluate data in your workflow → delivery + support |

Delivery formats: Shapefile, GeoPackage, GeoJSON, CSV, SQL, FileGDB, Parquet —
via S3, SFTP, cloud delivery, Parcel API, or Esri Feature Service.

### Leverage worth knowing

**Acre-AI does not need Regrid for Texas parcels.** TxGIO StratMap publishes
statewide parcels free, and the county-viewer FeatureServer path (the Llano
technique) covers the rest. Regrid buys *convenience, normalization, and
nationwide reach* — not a dependency. That matters twice: it is real
negotiating position, and it caps the blast radius of the destroy-on-termination
clause. Keep it that way — never let a licensed field become the only source
for a gate.

---

## TexasFile

Different animal. TexasFile is a **retail research service**, not a data vendor,
and its terms are written accordingly.

### What the standard terms say

From `https://www.texasfile.com/about/tos/` (verbatim):

- "information in or derived from the Website may not be copied, republished,
  redistributed, transmitted, altered, edited or exploited"
- "Information obtained from TexasFile may not be resold online or utilized for
  building title abstract plants"
- "Retrieving information by any automated means is specifically prohibited" —
  naming screen scraping and bulk image download
- "TexasFile has no obligation to store purchased information for customer for
  future use"

Note what is *absent*: **there is no affirmative license grant at all.** The
document is a prohibition list over content offered "for informational purposes
only," and it states no procedure for obtaining the written permission it
requires. Also note the phrase "or **derived from**" — that is broader than
Regrid's clause and squarely covers a computed score.

### What this means operationally

Until a negotiated agreement exists in writing, TexasFile is a **human research
tool, not a connector.** A person may look up a deed to verify a severance or a
lien and hand-key the finding — the same way county-clerk phone calls already
enter `county_rules.yaml`. What must not happen is an automated fetch, a bulk
pull, or a TexasFile-sourced field flowing into a delivered scorecard.

That restriction is survivable because the records underneath are public. The
county clerk is the source of record; TexasFile is a convenience layer over it.
Where a clerk publishes an online index, that index carries the county's terms,
not TexasFile's.

### How to buy

There is no enterprise or bulk-licensing page. The only path is direct:

- **support@texasfile.com** · **(214) 705-6400**
- Ask for whoever handles **data licensing / commercial use**, not support.
- Ask for a **written data-use letter** naming Acre-AI, the use, and the output.
  A support-ticket reply is not a license.

Expect the answer to be scoped narrowly, or to be a referral to a title-data
vendor. Both are useful outcomes — they tell you where to spend next.

---

## The six terms to nail down — either vendor

Bring this list to the call. Get answers in the agreement, not the email thread.

1. **Derived output.** Explicit right to compute, store, and deliver scores,
   rankings, and reports derived from licensed attributes. Name the artifacts:
   in-app view, PDF scorecard, CSV export, API response to your customer.
2. **Display vs. redistribution.** May a client see a parcel boundary in the
   map? May a lender receive a PDF containing licensed attribute values? These
   are different permissions and vendors price them differently.
3. **Caching and storage.** How long may attributes sit in PostGIS, and does a
   refresh obligation attach? Get a number, not "reasonable."
4. **Termination and destruction.** Exactly what must be destroyed. Negotiate a
   **carve-out for derived output already delivered** — a scorecard sent to a
   client eighteen months ago cannot be recalled, and a clause requiring it is
   one you will breach by default. Also ask for a wind-down window.
5. **Sublicensing / end-user pass-through.** Default on both is **no**. If your
   customers hold the data — not just view it — you need an express pass-through
   clause, or every customer needs their own license.
6. **Attribution and audit.** What credit is required and where; what audit
   rights the vendor holds and with what notice.

Add, if you can get it: **carve-out for public-record-equivalent facts.** The
fact that a parcel sits in Blanco County is not proprietary to anyone. A clause
acknowledging that facts independently obtainable from public sources are not
encumbered protects you from an argument that touching the licensed file taints
a fact you could have gotten from the clerk.

---

## What the engine owes the contract — and what it now enforces

Compliance has to be **provable**, not asserted. Provenance said where a value
came from; a **license** says what we may do with it. Both now travel with every
field.

`landingest.py` defines a `License` (`code`, `redistributable`, `attribution`,
`purge_on_termination`), every `Connector` declares one, and `assemble()` stamps
it onto each `FieldValue` alongside `source` and `confidence` — so a connector
added later cannot forget. The default is **fail-closed**: an untagged value
reads as `UNKNOWN_LICENSE`, which is not redistributable, exactly as an unknown
attribute is never read as a value. An unrecognised license code falls through
to the same place rather than being ignored.

The distinction the whole scheme rests on: **the six sub-scores, the composite,
the band and the conduct flag are engine output — our own work product.** Raw
attribute values (owner, APN, acres, assessor figures) belong to their source.
So a restricted source does not mean no export; it means an export that keeps
every score and withholds the raw values.

That makes three commitments demonstrable:

| Commitment | Mechanism |
|---|---|
| **Purge on termination** | `purge_licensed(prov, vendor="regrid")` — selects one agreement's fields, leaves other vendors and public-source data standing |
| **Export gating** | `redact()` in `export_scored.py` nulls `ATTRIBUTE_PROPERTIES`, records what it removed, keeps engine output. The map says "owner withheld (license)", not "unknown" |
| **Attribution** | `Assembled.attributions()` collects required credits; the dataset manifest carries them and the map displays them |

Two guards in `platform/etl/test_etl.py` keep it honest: the suite fails if any
declared connector lacks a license, and fails if a **live** connector ever
carries restricted data. Today every live source is public-domain,
public-record, ODbL or hand-keyed — **nothing licensed is in the system.**

`RegridConnector` is declared and deliberately **unavailable**, carrying the
`REGRID` license, so the moment an agreement exists the terms are already
modelled. Widen `REGRID` to match the signed agreement — never to match a sales
conversation.

**The database carries it too.** `parcels.license` holds each row's terms,
stamped by the loader from the county export's declared `_license`, so
`export_from_db` gates per row — the database can hold counties from different
sources side by side. `etl/purge_licensed.py` executes a termination clause:

```
python3 etl/purge_licensed.py --report                    # what's here, under what terms
python3 etl/purge_licensed.py --vendor regrid --dry-run   # what would go
python3 etl/purge_licensed.py --vendor regrid --confirm   # do it
```

Verified against a live PostGIS database, not just by reading the SQL: 7,715
Real County parcels loaded under `proprietary:regrid`, scored, exported (all
attribute values redacted, all scores intact), then purged — vendor values
NULLed, `apn`/`county`/`geom` retained, **all 7,715 `parcel_scores` rows
untouched**, and 0 rows left under the vendor code.

Two deliberate limits on what the purge takes:

- **Not the derived scores.** `parcel_scores` is our own work product computed
  *from* the data, not a copy of it. A clause reaching our scores would also
  reach every scorecard already delivered — see the carve-out in
  `docs/regrid-call-playbook.md`, step 3.
- **Not identity or geometry.** `apn`, `county` and `geom` are public-record
  facts, not the vendor's to recall, and keeping them means the parcel can be
  re-loaded from a free source. Rows are marked `purged:<vendor>` rather than
  deleted, so the purge itself stays auditable.

One thing the tag still does not cover:

- **`cad_local` files.** These are operator-supplied, so their terms vary by
  where the operator got them. A file may declare its own with a top-level
  `"_license"` key; absent that it is treated as public record, true of every
  county pulled so far. **Tag the file when you buy the data** — that is when
  the information exists and when it is cheap.

---

## Recommended sequence

1. **Regrid enterprise call first.** They publish terms, they have a rider path,
   and you have real leverage because Texas parcels are already free. Get the
   derivative-works permission priced. Do not buy self-serve first — a standard
   license on file weakens the ask.
2. **Add the `license` tag** before any licensed data lands in PostGIS.
   Retrofitting provenance after ingest is how compliance debt starts.
3. **TexasFile stays manual** pending a written data-use letter. Keep using it
   the way the county call sheet is used: a human reads, a human keys the
   finding, provenance records the document.
4. **Revisit comps separately.** Neither vendor solves the revenue gap
   (`ENGINE.md` §A). TexasFile's ToS explicitly forecloses title-plant use,
   which is the closest thing it has to a comps product.

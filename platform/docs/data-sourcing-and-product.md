# Data sourcing & the path to a sellable product

Two related questions: where the *free* public data actually lives, and how to
build a product we own and can sell — without copying Regrid.

> Not legal advice. Before commercializing, get IP / data-licensing counsel.

---

## 1. Free public sources (Burnet & Llano)

The appraisal *facts* (owner, value, acreage, legal, sale) are **public record**.
The catch: neither appraisal district posts a one-click bulk file — you get it
per-parcel free online, or in bulk via a **Public Information Request** (usually
a small statutory fee for the electronic roll). Parcel **geometry** is free from
the state (TNRIS).

**Burnet CAD**
- Official: https://burnet-cad.org/
- Free property search: https://esearch.burnet-cad.org/
- Free interactive GIS map: https://gis.bisclient.com/burnetcad/
- Bulk data: Public Information Request — info@burnetad.org, (512) 756-8291

**Llano CAD**
- Official: https://llanocad.net/
- Free property search: https://esearch.llanocad.net/
- GIS data: sold via a third-party vendor (texascountygisdata.com); or free from TNRIS
- Bulk data: Public Information Request (posted fee schedule), (325) 247-3065

**Free parcel geometry, both counties (and statewide)**
- TNRIS StratMap Land Parcels: https://tnris.org/stratmap/land-parcels.html

**Bottom line:** "free" = a Public Information Request (maybe a nominal fee) for
the roll + TNRIS for geometry + our own enrichment. That's the tradeoff against
Regrid's convenience — real, but more legwork per county.

---

## 2. What Regrid actually is (dissected from public info)

Regrid is not a secret algorithm — it's a **pipeline**:
1. ETL: pull 3,000+ county appraisal rolls, normalize into one schema.
2. Geometry conflation: standardize parcel boundaries.
3. Enrichment joins: FEMA flood, Census demographics, USPS deliverability,
   transmission lines, elevation, etc.
4. Proprietary layers: `insite_score`, `ll_uuid`/identifiers, growth projections.

What people pay for is **coverage + freshness + standardization at national
scale** — genuinely hard to reproduce for all 3,000 counties, but very doable
for a **niche** (a handful of Hill Country counties).

---

## 3. The legal line — facts vs. compilation

- **Facts aren't copyrightable** (*Feist v. Rural Telephone*). The appraisal
  roll, FEMA zones, and Census stats are free for anyone to source and build on.
- **Regrid owns**: their *compiled dataset*, their proprietary fields
  (`insite_score`), their identifiers, and their software. Don't copy those.
- **Their license** is use-only: no redistribution or derivative-for-sale
  without written approval. So a *commercial* product built **on Regrid input**
  needs the right Regrid commercial/derivative license — **or** we source direct
  from the public data and the question disappears.

**The clean, sellable path:** independently source the same underlying *public*
facts, build our own enrichment, and layer our own scoring on top. That is a
legitimate, ownable product.

---

## 4. Our own (clean-room) pipeline — we're already building it

| Capability Regrid provides | Our own primary source | Status |
|---|---|---|
| Parcel geometry | TNRIS StratMap / county GIS | free public |
| Owner, value, acreage, sale | County CAD roll (PIR) | free public |
| Flood zone | FEMA NFHL — `landingest.py` (FemaNfhlConnector) | ✅ built |
| Demographics / growth | Census ACS — `landingest.py` (CensusAcsConnector) + our projection | ✅ built + our model |
| Mineral / lease context | Texas GLO — `landingest.GloMineralConnector` (per parcel) + `platform/bulk/glo_energy_bulk.py` | ✅ built |
| Vacancy / deliverability | License USPS (CASS/DPV) directly, or skip | licensable |
| **Opportunity Score** | **Our model** — the engine (`landscore.py`, `county_rules.yaml`) | ✅ **our IP** |

Nearly everything useful is reproducible from primary sources we control. The
one thing we never need to copy is `insite_score` — because our Opportunity
Score is our own equivalent, and it's the actual product.

---

## 5. Strategic positioning

- **Don't sell raw parcel data.** That's a commodity and a scale game Regrid
  wins (3,000 counties).
- **Sell the layer above:** ranked land-acquisition *leads / opportunity
  intelligence* for a niche — "here are the best Hill Country land deals to
  chase this week, and why."
- Data becomes a commodity **input** (self-sourced free, or licensed with the
  right terms); the **scoring model + workflow is the moat.**
- The Regrid file was a convenient bootstrap for the proof of concept. The
  sellable version runs on data we source and own.

---

## 6. Before selling — checklist

- [ ] IP / data-licensing counsel review.
- [ ] Confirm each source's terms allow commercial use of derived products
      (Census / FEMA / TNRIS are permissive; USPS and any vendor have terms).
- [ ] If Regrid is ever an input to the commercial product, secure the proper
      commercial/derivative license — or source direct from CAD/TNRIS to avoid it.
- [ ] Keep purchased/licensed data out of the repo (already git-ignored).

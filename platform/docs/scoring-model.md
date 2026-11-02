# How the Opportunity Score works

Every parcel gets a single **0–100 Opportunity Score** — higher means "worth a
closer look." It's the heart of Acre-AI: the map and the weekly ranked list are
just ways to see this number.

The score is built from **five components**, each also 0–100:

| Component | Plain-English question | What raises it |
|---|---|---|
| **Motivation** | Is the owner likely to sell — and cheap? | Out-of-area (absentee) owner, owned a long time, any distress signal (probate, tax delinquency, foreclosure) |
| **Growth** | Is this in the path of development? | Close to active road/infrastructure projects (and, once loaded, growing towns) |
| **Developability** | Is there room to build/subdivide? | Mostly raw land (little existing improvement value) |
| **Price** | Is it a bargain? | Cheaper per acre than other parcels in the same county |
| **Penalty** | Any deal-killers? | Sitting in a FEMA flood zone (subtracts points) |

Per your setup, the model **does not penalize** for parcel size or for oil & gas
/ mineral leases.

## The "lenses"

The same parcels can be ranked differently depending on your play. The weights
live in a small table (`scoring_profiles`) — change a number, re-run, done:

| Lens | Leans on | Use when |
|---|---|---|
| **balanced** (default) | motivation + growth equally | general scanning |
| **subdivide** | developability + growth | you're cutting lots / building |
| **landbank** | growth + price | buy-and-hold for appreciation |
| **flip** | motivation + growth | acquire and resell to builders |

Run a lens like this (once the database has parcels in it):

```sql
SELECT * FROM calculate_opportunity_scores('landbank') LIMIT 25;
```

## Honest note on data

The score is only as good as the data behind it. Today:

- **Works now:** developability and price (from the parcel data itself), and the
  flood penalty (from the FEMA connector).
- **Needs data loaded to matter:** motivation depends on distress signals
  (probate / tax / foreclosure — the hard-to-get county records) and on owner
  mailing addresses; growth depends on TxDOT projects and town locations.

Until those are loaded, the model still ranks parcels — it just leans on the
components it can see. Each component "degrades gracefully" (an empty source
table simply contributes a neutral value), so nothing breaks; scores just get
sharper as more data comes in.

## Tuning it

Two easy levers, no code required:
1. **Change a lens's weights** — edit the numbers in the `scoring_profiles`
   table.
2. **Add a lens** — insert a new row with your own weights.

The math is intentionally simple and transparent (a weighted average minus a
penalty) so you can always explain *why* a parcel scored the way it did — which
is the whole point.

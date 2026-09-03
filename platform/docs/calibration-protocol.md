# Calibration protocol for the value engine

The engine ranks land by a modelled discount and a set of gates. It has
never been calibrated against what land actually sold for, and the README
says so. When the broker verdicts (`landbacktest.calibrate_packet`) or a
sales file arrive, this is the protocol — written before the data so the
split cannot be chosen after seeing the answer.

## The split is spatial, always

Parcels are near-duplicates of their neighbours: the same subdivision, the
same assessment practice (Llano's value-screen discounts carry a Moran's I
of 0.24, p = 0.001 — `platform/etl/lead_clusters.py`). A random train/test
split scores the model on parcels it has effectively seen. The rule and
its recipe are the canonical one in
`.claude/skills/ml-experiment-standards/references/spatial-cv-protocol.md`:

1. Block IDs from a 5 km grid over the parcel centroids in flat-earth
   metres (larger than the discount autocorrelation range; re-estimate it
   from the value-ratio variogram once the sample exists).
2. Split by block with `GroupKFold` (5 folds), never by parcel. Hold out
   whole counties for the cross-county claim — that is the claim the
   product makes.
3. Assert the minimum train-to-test distance per fold (≥ 5 km) and keep
   the fold map with the run.
4. Group by owner as well: one owner's twenty lots straddling a split is
   the same leak in a different key.

## What must not leak

- `area_value_pct` and `local_comps` are computed from the same county's
  roll — inside a fold they must be recomputed from training blocks only.
- `parcel.area_income`, the tract's LODES jobs and the NFIP tract counts
  are tract-level: a tract that straddles blocks leaks; block at tract
  size or drop the tract from the test fold.
- The live GCD state (`load_state`) is a today value; a backtest against
  past sales must use the state as of the sale date or drop the gate.

## The packet, scored

`calibration_packet.py` hands a broker ten real parcels, blind and shuffled,
for a bucket each (chase / look / pass / not_touch); `calibration_score.py`
reads the answers back against the key: Spearman of the engine score
against the bucket with a permutation p-value and a bootstrap interval,
concordance (the chance a chase/look parcel outranks a pass/not_touch one),
the acreage-only and bulk-score baselines the engine must beat, class
agreement at declared cuts, and band coverage where a human score is
given. Ten parcels give a wide interval; the interval is the result, and
"no clear difference" is a finding. Runs land in `runs/<date>_calibration_<County>.json`.

## Metric, baseline, uncertainty

- Target: sale price per acre (log). Metric: MAE on log price (robust to
  the one ranch that sold for a wind lease) and Spearman of the engine's
  rank against realised discount — the product is a ranking. RMSE is
  reported beside, never alone.
- Baseline: assessed land value per acre. The engine must beat the roll
  it is built from, on the blocked split, by more than the across-fold
  standard deviation — otherwise "no clear difference" is the finding.
- Every number is mean ± std across folds; a single fold is not a result.

## Report (per run, `runs/<date>.json` and this shape in the PR)

```
## Experiment: value engine vs realised prices, <counties>
- Data: n = <>, split: 5 km blocks, GroupKFold(5), owner-grouped; min train-test distance <> km
- Baseline: assessed $/ac -> MAE_log <> ± <>, Spearman <> ± <>
- Engine: -> MAE_log <> ± <>, Spearman <> ± <>
- Leakage audit: comps and area percentiles recomputed in-fold; tract fields blocked; GCD state as of sale
- Next step: <one recommendation>
```

Random-split numbers may appear only as "upper bound under leakage", never
as the headline.

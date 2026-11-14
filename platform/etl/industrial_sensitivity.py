#!/usr/bin/env python3
"""
industrial_sensitivity — is the industrial ranking a result or an opinion with
a legend? A suitability composite has to survive its own weights:

    python3 platform/etl/industrial_sensitivity.py                    # every industrial export on disk
    python3 platform/etl/industrial_sensitivity.py --county Wise      # one county's export
    python3 platform/etl/industrial_sensitivity.py --synthetic 400    # no exports yet: random records

One-at-a-time: each of the six weights in industrialscore.WEIGHTS is moved
±20% (the others renormalised), the composite is recomputed from the stored
sub-scores, and the report says how much the ranking moves (Spearman rank
correlation against the baseline) and what share of parcels changes class
(fixed classes 0-40 / 40-60 / 60-80 / 80-100 — fixed, so the classes mean
the same thing in every county; quantiles would not). Parcels whose class
never changes across the twelve perturbations are the stable set.

Criteria and directions the composite carries (mcda: the direction check is
where suitability bugs hide):
    freight    distance to highway / interstate / exit / rail / terminal — lower is better
    power      distance to transmission and substation — lower is better (hosting capacity unknown)
    utilities  water and sewer CCN, gas line — inside / nearer is better
    buildable  flood, floodway, wetland, slope, soil, cover — less of each is better
    momentum   growth, zoning, traffic change, labour shed — more is better; habitat and nonattainment cost
    cost       assessed value per acre, tax rate, Opportunity Zone — cheaper is better
Constraints (public land, floodway-dominant, military, airport) are gates
in the vet and the export, never weights here — a forbidden site cannot
score "acceptable" by compensation.
"""
from __future__ import annotations
import argparse, json, os, random, sys
from typing import cast
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import industrialscore as isc                                              # noqa: E402
import leadfile                                                            # noqa: E402

CLASSES = ((0, 40), (40, 60), (60, 80), (80, 101))
PERTURB = 0.20
APP = os.path.join(ROOT, "platform", "app")


def composite(subs: dict, weights: dict) -> float | None:
    """The composite as industrialscore.score builds it, from resolved sub-scores."""
    live = {k: v for k, v in subs.items() if v is not None}
    if "freight" not in live:
        return None
    wsum = sum(weights[k] for k in live)
    return sum(live[k] * weights[k] for k in live) / wsum


def klass(v: float) -> int:
    for i, (lo, hi) in enumerate(CLASSES):
        if lo <= v < hi:
            return i
    return len(CLASSES) - 1


def perturbations(weights: dict, frac: float = PERTURB) -> list:
    """[(label, weights)] — each weight up and down by frac, renormalised."""
    out = []
    for k in weights:
        for sign in (1, -1):
            w = dict(weights)
            w[k] = w[k] * (1 + sign * frac)
            tot = sum(w.values())
            out.append((f"{k}{'+' if sign > 0 else '-'}{int(frac * 100)}%", {j: v / tot for j, v in w.items()}))
    return out


def spearman(a: list, b: list) -> float:
    """Rank correlation without scipy: average ranks for ties, Pearson on ranks."""
    def ranks(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    ra, rb = ranks(a), ranks(b)
    n = len(a)
    if n < 2:
        return 1.0
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return cov / (va * vb) if va and vb else 1.0


def analyse(records: list, weights: dict | None = None) -> dict:
    """records: [{sub: value or None, ...}] of resolved sub-scores.
    Returns the baseline, per-perturbation rank correlation and class change,
    and the stable share."""
    weights = weights or isc.WEIGHTS
    base = [composite(r, weights) for r in records]
    keep = [i for i, v in enumerate(base) if v is not None]
    base = [v for v in base if v is not None]
    recs = [records[i] for i in keep]
    base_cls = [klass(v) for v in base]
    rows, ever_changed = [], [False] * len(recs)
    for label, w in perturbations(weights):
        vals = [cast(float, composite(r, w)) for r in recs]
        cls = [klass(v) for v in vals]
        changed = [a != b for a, b in zip(cls, base_cls)]
        for i, c in enumerate(changed):
            ever_changed[i] = ever_changed[i] or c
        rows.append({"perturbation": label, "spearman": round(spearman(base, vals), 4),
                     "class_changed_pct": round(100 * sum(changed) / max(1, len(changed)), 1)})
    return {"n": len(recs), "dropped_no_freight": len(records) - len(recs),
            "stable_pct": round(100 * (len(recs) - sum(ever_changed)) / max(1, len(recs)), 1),
            "min_spearman": min((r["spearman"] for r in rows), default=1.0),
            "max_class_changed_pct": max((r["class_changed_pct"] for r in rows), default=0.0),
            "rows": rows, "weights": weights}


def records_from_export(path: str) -> list:
    """Sub-score values from an industrial export's feature properties (i_<sub> keys)."""
    feats = leadfile.load(path).get("features", [])
    out = []
    for f in feats:
        p = f.get("properties") or {}
        out.append({k: (float(p[f"i_{k}"]) if p.get(f"i_{k}") is not None else None) for k in isc.WEIGHTS})
    return out


def synthetic(n: int, seed: int = 7) -> list:
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        base = rnd.uniform(20, 90)
        r: dict[str, float | None] = {k: max(0.0, min(100.0, rnd.gauss(base, 15))) for k in isc.WEIGHTS}
        if rnd.random() < 0.15:
            r["power"] = None
        out.append(r)
    return out


def report(name: str, a: dict) -> None:
    print(f"{name}: {a['n']:,} parcels ({a['dropped_no_freight']} without a freight score dropped)")
    print(f"  stable across all twelve perturbations: {a['stable_pct']}%   worst rank correlation {a['min_spearman']}   "
          f"most class change {a['max_class_changed_pct']}%")
    for r in a["rows"]:
        print(f"    {r['perturbation']:<16} Spearman {r['spearman']:.4f}   class changed {r['class_changed_pct']:5.1f}%")
    verdict = ("a result" if a["min_spearman"] >= 0.95 and a["max_class_changed_pct"] <= 10
               else "fragile — the ranking depends on the weights more than on the sites")
    print(f"  verdict: {verdict}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--synthetic", type=int, metavar="N")
    a = ap.parse_args()
    if a.synthetic:
        report(f"synthetic ({a.synthetic})", analyse(synthetic(a.synthetic)))
        return
    paths = ([p for p in [leadfile.path_for(APP, f"leads_industrial_{a.county.lower()}")] if p] if a.county
             else leadfile.paths(APP, "leads_industrial_"))   # the export's file names, either format
    if not paths:
        raise SystemExit("no industrial export on disk — run export_industrial_leads first, or --synthetic N")
    for p in paths:
        recs = records_from_export(p)
        if recs:
            report(os.path.basename(p), analyse(recs))


if __name__ == "__main__":
    main()

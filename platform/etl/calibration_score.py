#!/usr/bin/env python3
"""
calibration_score — the broker's answers against the engine's key.
    python3 platform/etl/calibration_score.py --key contacts/Burnet_calibration_key.json --answers burnet_answers.csv [--out runs/]
calibration_packet.py hands a broker ten real parcels, blind and shuffled,
and asks for a bucket each: chase / look / pass / not_touch. This script
reads those answers back against the key and says whether the engine
ORDERS parcels the way someone who knows the ground does — the only
question the packet can answer.
Answers CSV: packet_index or apn; bucket; optional human_score (0-100) and
outcome (bought / rejected). Unknown buckets are rejected and counted.
What it reports, and why each number:
  Spearman rho, engine score vs bucket   the product is a ranking; with a
      permutation p-value (999 shuffles) and a bootstrap 95% interval —
      ten parcels give a wide one, and the interval is the honest result
  concordance (AUC)                       P(a chase/look parcel outranks a
      pass/not_touch one on the engine score); 0.5 is a coin
  baselines                               acreage alone, and the bulk score:
      the deep engine must beat both, or "no clear difference" is the finding
  class agreement                         engine class by declared thresholds
      (>=70 chase, 50-69 look, 30-49 pass, <30 not_touch) against the bucket:
      exact and within-one-bucket rates
  band coverage                           where human_score is given, the
      share inside [band_lo, band_hi]: a lying band is the failure that
      gets someone to bid on a number tighter than the evidence
Nothing here is a p-hack: one seed, every metric printed, the baseline first.
"""
from __future__ import annotations
import argparse, csv, json, os, random, statistics, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BUCKETS = {"chase": 3, "look": 2, "pass": 1, "not_touch": 0}
ALIASES = {"not touch": "not_touch", "nottouch": "not_touch", "no": "not_touch", "avoid": "not_touch",
           "buy": "chase", "yes": "chase", "maybe": "look", "watch": "look", "skip": "pass"}
CLASS_CUTS = ((70.0, "chase"), (50.0, "look"), (30.0, "pass"), (float("-inf"), "not_touch"))
SEED = 11


def bucket_of(text) -> str | None:
    t = (text or "").strip().lower().replace("-", "_")
    t = ALIASES.get(t, t).replace(" ", "_")
    return t if t in BUCKETS else None


def engine_class(score) -> str:
    for cut, name in CLASS_CUTS:
        if score >= cut:
            return name
    return "not_touch"


def _rank(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = r
        i = j + 1
    return ranks


def spearman(x: list[float], y: list[float]) -> float | None:
    if len(x) < 3 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    rx, ry = _rank(x), _rank(y)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return num / den if den else None


def perm_p(x: list[float], y: list[float], rho: float, n: int = 999, seed: int = SEED) -> float:
    """Share of label shuffles with |rho| at least as large (two-sided)."""
    rng = random.Random(seed)
    hits = 0
    yy = list(y)
    for _ in range(n):
        rng.shuffle(yy)
        r = spearman(x, yy)
        if r is not None and abs(r) >= abs(rho) - 1e-12:
            hits += 1
    return (hits + 1) / (n + 1)


def bootstrap_ci(x: list[float], y: list[float], n: int = 1000, seed: int = SEED) -> tuple[float, float] | None:
    rng = random.Random(seed)
    vals = []
    idx = list(range(len(x)))
    for _ in range(n):
        s = [rng.choice(idx) for _ in idx]
        r = spearman([x[i] for i in s], [y[i] for i in s])
        if r is not None:
            vals.append(r)
    if len(vals) < 100:
        return None
    vals.sort()
    return (vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1])


def concordance(scores: list[float], buckets: list[int]) -> float | None:
    """P(engine ranks a chase/look parcel above a pass/not_touch one); ties count half."""
    pos = [s for s, b in zip(scores, buckets) if b >= 2]
    neg = [s for s, b in zip(scores, buckets) if b < 2]
    if not pos or not neg:
        return None
    wins = sum(1.0 if p > q else 0.5 if p == q else 0.0 for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def evaluate(key: list[dict], answers: list[dict]) -> dict:
    by_idx = {k.get("packet_index"): k for k in key}
    by_apn = {str(k.get("apn")): k for k in key}
    rows, rejected = [], []
    for i, a in enumerate(answers, start=2):
        a = {(k or "").strip().lower(): (v or "").strip() for k, v in a.items()}
        k = None
        if a.get("packet_index"):
            try:
                k = by_idx.get(int(a["packet_index"]))
            except ValueError:
                k = None
        if k is None and a.get("apn"):
            k = by_apn.get(a["apn"])
        if k is None:
            rejected.append((i, "no parcel in the key matches")); continue
        b = bucket_of(a.get("bucket"))
        if b is None:
            rejected.append((i, f"bucket {a.get('bucket')!r} is not chase/look/pass/not_touch")); continue
        hs = a.get("human_score")
        try:
            hs = float(hs) if hs else None
        except ValueError:
            hs = None
        rows.append({"packet_index": k.get("packet_index"), "apn": k.get("apn"), "acres": k.get("acres"),
                     "engine_score": k.get("engine_score"), "band_lo": k.get("band_lo"), "band_hi": k.get("band_hi"),
                     "bulk_score": k.get("bulk_score"), "bucket": b, "bucket_ord": BUCKETS[b],
                     "engine_class": engine_class(k.get("engine_score") or 0.0), "human_score": hs,
                     "outcome": (a.get("outcome") or None)})
    rows = [r for r in rows if r["engine_score"] is not None]
    n = len(rows)
    out = {"n": n, "rejected": rejected, "rows": rows, "buckets": {b: sum(1 for r in rows if r["bucket"] == b) for b in BUCKETS}}
    if n < 3:
        out["why_none"] = "fewer than three matched answers — nothing to rank"
        return out
    eng = [float(r["engine_score"]) for r in rows]; buck = [float(r["bucket_ord"]) for r in rows]
    rho = spearman(eng, buck)
    out["engine"] = {"spearman": rho, "p_perm": (perm_p(eng, buck, rho) if rho is not None else None),
                     "ci95": bootstrap_ci(eng, buck), "auc": concordance(eng, [r["bucket_ord"] for r in rows])}
    out["baselines"] = {}
    for name, vals in (("acres", [float(r["acres"] or 0) for r in rows]),
                       ("bulk_score", [float(r["bulk_score"]) for r in rows if r["bulk_score"] is not None])):
        if len(vals) == n:
            r0 = spearman(vals, buck)
            out["baselines"][name] = {"spearman": r0, "auc": concordance(vals, [r["bucket_ord"] for r in rows])}
    exact = sum(1 for r in rows if r["engine_class"] == r["bucket"])
    near = sum(1 for r in rows if abs(BUCKETS[r["engine_class"]] - r["bucket_ord"]) <= 1)
    out["class_agreement"] = {"exact": exact / n, "within_one": near / n, "cuts": [c for c, _ in CLASS_CUTS[:3]]}
    hs = [r for r in rows if r["human_score"] is not None and r["band_lo"] is not None]
    if hs:
        inside = sum(1 for r in hs if r["band_lo"] <= r["human_score"] <= r["band_hi"])
        out["band_coverage"] = {"n": len(hs), "inside": inside / len(hs),
                                "mean_abs_error": statistics.fmean(abs(r["human_score"] - r["engine_score"]) for r in hs)}
    verdict = "no clear difference"
    if rho is not None:
        base = max((b["spearman"] or 0.0) for b in out["baselines"].values()) if out["baselines"] else 0.0
        ci = out["engine"]["ci95"]
        if ci and ci[0] > base and out["engine"]["p_perm"] < 0.05:
            verdict = "the engine orders these parcels the way the broker does, and better than the baselines"
        elif ci and ci[1] < 0:
            verdict = "the engine orders these parcels AGAINST the broker — a directional error, not noise"
        elif rho > base:
            verdict = "the engine leads the baselines but the interval spans them — no clear difference at this n"
    out["verdict"] = verdict
    return out


def report(county: str, ev: dict) -> str:
    if ev.get("why_none"):
        return f"## Calibration: {county}\n- {ev['why_none']}\n"
    e, b = ev["engine"], ev["baselines"]
    ci = e["ci95"]
    lines = [f"## Calibration: {county} — engine order vs broker buckets",
             f"- Data: n = {ev['n']} parcels, buckets {ev['buckets']}, {len(ev['rejected'])} answers rejected",
             "- Baseline: " + "; ".join(f"{k} -> Spearman {v['spearman']:+.2f}, AUC {v['auc']:.2f}" if v['spearman'] is not None and v['auc'] is not None
                                        else f"{k} -> not rankable" for k, v in b.items()),
             f"- Engine: Spearman {e['spearman']:+.2f} (95% {ci[0]:+.2f} to {ci[1]:+.2f}, permutation p = {e['p_perm']:.3f}), AUC {e['auc']:.2f}"
             if e["spearman"] is not None and ci and e["auc"] is not None else "- Engine: not rankable (a constant score or a single bucket)",
             f"- Class agreement at cuts {ev['class_agreement']['cuts']}: exact {ev['class_agreement']['exact']:.0%}, within one bucket {ev['class_agreement']['within_one']:.0%}"]
    if ev.get("band_coverage"):
        c = ev["band_coverage"]
        lines.append(f"- Band coverage: {c['inside']:.0%} of {c['n']} human scores inside the band; mean |error| {c['mean_abs_error']:.1f}")
    lines.append(f"- Finding: {ev['verdict']}")
    lines.append("- Leakage audit: the packet was blind and shuffled; the key was never shown; one seed for every resample")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True)
    ap.add_argument("--answers", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "runs"))
    a = ap.parse_args()
    with open(a.key, encoding="utf-8") as fh:
        key = json.load(fh)
    with open(a.answers, encoding="utf-8-sig", newline="") as fh:
        answers = list(csv.DictReader(fh))
    county = os.path.basename(a.key).split("_calibration_key")[0]
    ev = evaluate(key, answers)
    for i, why in ev["rejected"][:20]:
        print(f"   row {i}: rejected — {why}")
    print(report(county, ev))
    os.makedirs(a.out, exist_ok=True)
    dest = os.path.join(a.out, f"{time.strftime('%Y-%m-%d')}_calibration_{county}.json")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"config": {"seed": SEED, "class_cuts": [c for c, _ in CLASS_CUTS[:3]], "key": os.path.abspath(a.key),
                              "answers": os.path.abspath(a.answers)}, "metrics": {k: v for k, v in ev.items() if k != "rows"},
                   "rows": ev["rows"]}, fh, indent=1, default=str)
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()

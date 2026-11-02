#!/usr/bin/env python3
"""
outcomes — the dataset nobody else has: what happened to every site Acre
recommended, and the model that turns it into a success probability.

    python3 platform/portal/outcomes.py --status              # how many outcomes, by use and by result
    python3 platform/portal/outcomes.py --csv outcomes.csv    # every decided site: components, target, stage, reason
    python3 platform/portal/outcomes.py --fit                 # fit the success model → cad_local/.outcomes_model.json (needs 200 outcomes)
    python3 platform/portal/outcomes.py --fit --min-n 20      # a pilot fit, flagged as such (the engine still waits for 200)

An outcome is a site that reached a decision: POSITIVE when it reached LOI,
diligence or closed; NEGATIVE when it was rejected. Sites still moving are
not outcomes. Features are the six readiness components at the time the
site was added (the snapshot), scaled 0–1, so the model answers "given how
Acre scored it, how often did a site like this go to serious diligence".

The fit is a regularised logistic regression by Newton's method (numpy
only), one model per use, with leave-one-out accuracy beside the base rate
so a fit that cannot beat "always guess the majority" is reported as such
and not written. The file format is the one readiness.success_probability
reads; the engine ignores the file until n reaches min_n, which stays 200
whatever --min-n asks, because a probability from twenty outcomes is a
story, not a statistic.

Leakage note: every row is one site, and the components come from the
snapshot taken BEFORE the outcome was known — the label never feeds the
features. Sites are spatially clustered (a project's sites share a
county), so the leave-one-out figure is optimistic; when there are enough
projects, the fit also reports leave-one-PROJECT-out accuracy.
"""
from __future__ import annotations
import argparse, csv, json, os, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import db                                                         # noqa: E402

FEATURES = ("power", "water", "development", "transportation", "commercial", "land")
POSITIVE = ("loi", "diligence", "closed")
NEGATIVE = ("rejected",)
MODEL = os.path.join(ROOT, "cad_local", ".outcomes_model.json")
MIN_N = 200


def rows(con) -> list[dict]:
    out = []
    for s in db.rows(con.execute("select s.*, p.name as project, p.use as project_use, p.target_json from sites s left join projects p on p.id=s.project_id "
                                 "where s.stage in (%s)" % ",".join("'%s'" % x for x in POSITIVE + NEGATIVE))):
        snap = db.loads(s.get("snapshot_json")) or {}
        comps = snap.get("components") or {}
        target = snap.get("target") or db.loads(s.get("target_json")) or {}
        r = {"site_id": s["id"], "workspace_id": s["workspace_id"], "project": s.get("project"), "project_id": s.get("project_id"), "county": s["county"], "apn": s["apn"],
             "use": target.get("use") or s.get("project_use") or "data_center", "load_mw": target.get("load_mw"), "water_afy": target.get("water_afy"),
             "acres": s.get("acres"), "readiness": snap.get("readiness", s.get("readiness")), "verdict": snap.get("verdict", s.get("verdict")),
             "outcome": 1 if s["stage"] in POSITIVE else 0, "stage": s["stage"], "reason": s.get("stage_reason"), "decided": s.get("stage_at"), "added": s.get("added")}
        for k in FEATURES:
            c = comps.get(k)
            r[k] = (c.get("score") if isinstance(c, dict) else c)
        out.append(r)
    return out


def write_csv(rs: list[dict], path: str) -> None:
    cols = ["site_id", "workspace_id", "project_id", "project", "county", "apn", "use", "load_mw", "water_afy", "acres", "readiness", "verdict", *FEATURES, "outcome", "stage", "reason", "added", "decided"]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rs)


def _design(rs: list[dict]):
    import numpy as np
    def feat(r: dict, k: str) -> float:
        v = r.get(k)
        return (50.0 if v is None else float(v)) / 100.0
    X = np.array([[1.0] + [feat(r, k) for k in FEATURES] for r in rs])
    y = np.array([r["outcome"] for r in rs], dtype=float)
    return X, y


def _fit(X, y, l2: float = 1.0, iters: int = 50):
    """Ridge-penalised logistic regression, Newton–Raphson; the intercept is not penalised."""
    import numpy as np
    w = np.zeros(X.shape[1]); pen = np.full(X.shape[1], l2); pen[0] = 0.0
    for _ in range(iters):
        p = 1.0 / (1.0 + np.exp(-X @ w))
        g = X.T @ (p - y) + pen * w
        H = (X * (p * (1 - p))[:, None]).T @ X + np.diag(pen)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def _loo(X, y, groups=None) -> float:
    """Leave-one-out (or leave-one-group-out) accuracy at the 0.5 cut."""
    import numpy as np
    n = len(y); hit = 0
    gs = groups if groups is not None else np.arange(n)
    for g in np.unique(gs):
        m = gs != g
        if m.sum() < 5:
            continue
        w = _fit(X[m], y[m])
        p = 1.0 / (1.0 + np.exp(-X[~m] @ w))
        hit += int(((p >= 0.5) == (y[~m] >= 0.5)).sum())
    return hit / n


def fit(rs: list[dict], min_n: int = MIN_N) -> dict:
    import numpy as np
    by_use: dict = {}
    for r in rs:
        by_use.setdefault(r["use"], []).append(r)
    uses, report = {}, []
    for use, sub in by_use.items():
        n = len(sub); pos = sum(r["outcome"] for r in sub)
        if n < min_n or pos == 0 or pos == n:
            report.append(f"{use}: {n} outcomes ({pos} positive) — not fitted (needs {min_n} with both results)"); continue
        X, y = _design(sub)
        w = _fit(X, y)
        base = max(pos, n - pos) / n
        loo = _loo(X, y)
        groups = np.array([r.get("project_id") or -r["site_id"] for r in sub])
        lopo = _loo(X, y, groups) if len(np.unique(groups)) >= 5 else None
        line = f"{use}: n={n}, positive {pos} ({pos / n:.0%}), base rate {base:.0%}, leave-one-out accuracy {loo:.0%}" + (f", leave-one-project-out {lopo:.0%}" if lopo is not None else "")
        if loo <= base + 0.02:
            report.append(line + " — does not beat the base rate; not written"); continue
        uses[use] = {"intercept": round(float(w[0]), 4), "coef": {k: round(float(c), 4) for k, c in zip(FEATURES, w[1:])}, "n": n, "positive": pos, "loo_accuracy": round(loo, 3),
                     "lopo_accuracy": (round(lopo, 3) if lopo is not None else None), "base_rate": round(base, 3)}
        report.append(line + " — written")
    return {"n": len(rs), "min_n": MIN_N, "fitted": time.strftime("%Y-%m-%d"), "features": list(FEATURES), "positive_stages": list(POSITIVE), "negative_stages": list(NEGATIVE),
            "uses": uses, "report": report, "pilot": min_n < MIN_N}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true"); ap.add_argument("--csv"); ap.add_argument("--fit", action="store_true")
    ap.add_argument("--min-n", type=int, default=MIN_N); ap.add_argument("--db", default=db.PATH); ap.add_argument("--out", default=MODEL)
    a = ap.parse_args()
    con = db.connect(a.db)
    rs = rows(con)
    if a.csv:
        write_csv(rs, a.csv); print(f"{len(rs)} outcomes → {a.csv}")
    if a.status or not (a.csv or a.fit):
        by: dict = {}
        for r in rs:
            by.setdefault(r["use"], [0, 0]); by[r["use"]][r["outcome"]] += 1
        print(f"{len(rs)} recorded outcomes ({MIN_N} needed before the engine reports a success probability)")
        for use, (neg, pos) in sorted(by.items()):
            print(f"  {use:<14} {pos:>4} advanced to LOI or beyond   {neg:>4} rejected")
        reasons: dict = {}
        for r in rs:
            if r["outcome"] == 0 and r.get("reason"):
                reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
        if reasons:
            print("  why sites died:"); [print(f"    {n:>3}  {t[:90]}") for t, n in sorted(reasons.items(), key=lambda x: -x[1])[:15]]
    if a.fit:
        m = fit(rs, a.min_n)
        for line in m["report"]:
            print("  " + line)
        if m["uses"]:
            os.makedirs(os.path.dirname(a.out), exist_ok=True)
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(m, fh, indent=1)
            print(f"model → {a.out}" + ("  (a pilot fit below the 200-outcome floor: the engine keeps reporting 'not yet calibrated')" if m["pilot"] and m["n"] < MIN_N else ""))
        else:
            print("nothing fitted; no model written")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
lead_clusters — are the value-screen discounts clustered, and where?

    python3 platform/etl/lead_clusters.py --county Llano
    python3 platform/etl/lead_clusters.py --county Llano --json out.json

A discount that clusters is the assessment practice showing, not twenty
separate bargains: export_leads already says so with a count. This is the
inference behind that sentence. Units are the county's value-screen targets
(one point each, the centroid); the variable is the value ratio (assessed
value per acre against the area's, lower = deeper discount).

    W        k-nearest neighbours (k = 8, row-standardised): points, and a
             county always has islands under contiguity. Sensitivity W: k = 12.
    Global   Moran's I with 999 permutations — p_sim, not the analytic p.
    Local    Getis-Ord Gi* (star: the point counts itself) — where the deep
             discounts concentrate; z-scores turned into two-sided p-values
             and FDR-corrected (Benjamini-Hochberg, q = 0.05) before a point
             is called a hotspot. Uncorrected LISA maps overstate clusters.
Distances are flat-earth metres at the county's mean latitude (within 1%
across a county). MAUP: the unit is the parcel, so no aggregation choice is
made here; the screen's own area definition is the sensitivity to disclose.
Pure numpy: no scipy or pysal on the box.
"""
from __future__ import annotations
import argparse, json, math, os
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
K, K_ALT, PERMS, Q = 8, 12, 999, 0.05


def knn_weights(xs, ys, k: int):
    """Row-standardised k-nearest-neighbour weights as (n, k) index and weight arrays."""
    import numpy as np
    pts = np.column_stack([xs, ys])
    n = len(pts)
    k = min(k, n - 1)
    idx = np.empty((n, k), dtype=int)
    chunk = 2048
    for s in range(0, n, chunk):
        d = ((pts[s:s + chunk, None, :] - pts[None, :, :]) ** 2).sum(axis=2)
        d[np.arange(d.shape[0]), np.arange(s, s + d.shape[0])] = np.inf
        idx[s:s + chunk] = np.argpartition(d, k, axis=1)[:, :k]
    return idx, np.full((n, k), 1.0 / k)


def morans_i(z, idx, w, perms: int = PERMS, seed: int = 7) -> dict:
    import numpy as np
    z = z - z.mean()
    lag = (z[idx] * w).sum(axis=1)
    s0 = w.sum()
    denom = (z * z).sum()
    i_obs = (len(z) / s0) * (z * lag).sum() / denom
    rng = np.random.default_rng(seed)
    sims = np.empty(perms)
    for p in range(perms):
        zp = rng.permutation(z)
        sims[p] = (len(z) / s0) * (zp * (zp[idx] * w).sum(axis=1)).sum() / denom
    p_sim = (1 + (sims >= i_obs).sum() if i_obs >= 0 else 1 + (sims <= i_obs).sum()) / (perms + 1)
    return {"I": float(i_obs), "p_sim": float(p_sim), "expected": -1.0 / (len(z) - 1),
            "sim_mean": float(sims.mean()), "sim_sd": float(sims.std())}


def gi_star(x, idx) -> "np.ndarray":
    """Getis-Ord Gi* z-scores (binary weights, self included)."""
    import numpy as np
    n = len(x)
    xbar, s = x.mean(), x.std()
    nb = idx.shape[1] + 1
    sums = x[idx].sum(axis=1) + x
    num = sums - xbar * nb
    den = s * math.sqrt((n * nb - nb * nb) / (n - 1))
    return num / den if den else np.zeros(n)


def fdr(p, q: float = Q):
    """Benjamini-Hochberg: True where the null is rejected at q."""
    import numpy as np
    order = np.argsort(p)
    ranked = p[order] * len(p) / (np.arange(len(p)) + 1)
    passed = ranked <= q
    out = np.zeros(len(p), dtype=bool)
    if passed.any():
        last = np.max(np.nonzero(passed)[0])
        out[order[:last + 1]] = True
    return out


def normal_sf(z):
    import numpy as np
    return 0.5 * np.array([math.erfc(v / math.sqrt(2)) for v in np.asarray(z, dtype=float)])


def analyse(lons, lats, values, k: int = K, k_alt: int = K_ALT) -> dict:
    """Global Moran's I under two W, and FDR-corrected Gi* hot/cold spots of the value ratio."""
    import numpy as np
    lons, lats, values = (np.asarray(v, dtype=float) for v in (lons, lats, values))
    keep = np.isfinite(values) & np.isfinite(lons) & np.isfinite(lats)
    lons, lats, values = lons[keep], lats[keep], values[keep]
    n = len(values)
    if n < 10:
        return {"n": n, "note": "fewer than 10 targets — no inference"}
    lat0 = float(lats.mean())
    xs, ys = lons * 111320.0 * math.cos(math.radians(lat0)), lats * 110540.0
    idx, w = knn_weights(xs, ys, k)
    idx2, w2 = knn_weights(xs, ys, k_alt)
    mi, mi2 = morans_i(values, idx, w), morans_i(values, idx2, w2)
    z = gi_star(values, idx)
    p = 2 * normal_sf(np.abs(z))
    sig = fdr(p)
    cold = sig & (z < 0)          # low value ratio = deep discount concentrates here
    hot = sig & (z > 0)
    return {"n": n, "dropped": int((~keep).sum()), "W": f"knn k={k}, row-standardised", "W_alt": f"knn k={k_alt}",
            "moran": mi, "moran_alt": mi2,
            "gi_star": {"deep_discount_clusters": int(cold.sum()), "shallow_clusters": int(hot.sum()),
                        "significant_after_fdr": int(sig.sum()), "q": Q},
            "cluster_flags": [("deep" if c else "shallow" if h else None) for c, h in zip(cold.tolist(), hot.tolist())]}


def load_targets(county: str) -> tuple:
    p = os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run value_screen first")
    with open(p, encoding="utf-8") as fh:
        t = json.load(fh).get("targets", [])
    apns = [x.get("apn") for x in t]
    lons = [x.get("lon") for x in t]; lats = [x.get("lat") for x in t]
    vals = [x.get("value_ratio") for x in t]
    return apns, lons, lats, vals


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--json", help="write the report and per-target flags here")
    a = ap.parse_args()
    apns, lons, lats, vals = load_targets(a.county)
    r = analyse([v if v is not None else float("nan") for v in lons], [v if v is not None else float("nan") for v in lats],
                [v if v is not None else float("nan") for v in vals])
    m = r.get("moran")
    print(f"{a.county}: {r['n']:,} targets  W {r.get('W')}")
    if m:
        print(f"  Moran's I = {m['I']:.3f} (expected {m['expected']:.3f}, p_sim = {m['p_sim']:.3f}, 999 permutations)"
              f"   under {r['W_alt']}: I = {r['moran_alt']['I']:.3f}, p_sim = {r['moran_alt']['p_sim']:.3f}")
        g = r["gi_star"]
        print(f"  Gi*: {g['deep_discount_clusters']:,} targets in deep-discount clusters, {g['shallow_clusters']:,} in shallow ones "
              f"({g['significant_after_fdr']:,} significant after FDR at q={g['q']})")
        print("  a deep-discount cluster is the area's assessment practice, not that many separate bargains; the digest's "
              "cluster count says the same thing without the test")
    if a.json:
        flags = r.pop("cluster_flags", None)
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump({"report": r, "targets": ({apn: f for apn, f in zip(apns, flags)} if flags else {})}, fh)
        print(f"  wrote {a.json}")


if __name__ == "__main__":
    main()

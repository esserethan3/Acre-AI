#!/usr/bin/env python3
"""
well_depth_surface — an expected well depth at each target from the county's
drillers' reports, with the error it carries.

    python3 platform/etl/well_depth_surface.py --county Llano
    python3 platform/etl/well_depth_surface.py --county Llano --json out.json

The wells pass says "median depth of the supply wells within the radius";
this is the interpolated companion: inverse-distance weighting over the
k nearest supply wells (TWDB drillers' reports cached by twdb_wells_bulk),
in flat-earth metres at the county's latitude, on log depth (borehole depths
are right-skewed) and back-transformed by the median (no lognormal bias
correction is claimed). IDW has no error model and bullseyes around
extremes, so what it says is earned by leave-one-out cross-validation
against the global-mean baseline: ME (bias), RMSE and MAE for powers 1, 2
and 3, and the power that wins is the one used. A target whose nearest
well is farther than SUPPORT_M is flagged as beyond support: the surface
is extrapolating there and the number should not be read. Duplicate well
coordinates are averaged before anything else (they distort weights).

Kriging with a fitted variogram is the professional step up; it needs a
variogram the sampling supports, and drillers' reports cluster where the
subdivisions are. This is the honest baseline, reported as one.
"""
from __future__ import annotations
import argparse, json, math, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
K, POWERS, SUPPORT_M = 16, (1.0, 2.0, 3.0), 3000.0


def load_wells(county: str) -> list:
    """[(lon, lat, depth_ft)] supply wells with a coordinate and a depth."""
    p = os.path.join(ROOT, "cad_local", f".twdb_wells_{county}.json")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run twdb_wells_bulk first (its cache is the sample)")
    with open(p, encoding="utf-8") as fh:
        rows = json.load(fh)
    out = []
    for r in rows if isinstance(rows, list) else rows.get("wells", []):
        a, g = r.get("attributes") or {}, r.get("geometry") or {}
        d, x, y = a.get("BoreholeDepthFt"), g.get("x"), g.get("y")
        try:
            d = float(d)
        except (TypeError, ValueError):
            continue
        if x is None or y is None or not (10 <= d <= 5000):
            continue
        out.append((float(x), float(y), d))
    return out


def dedupe(wells: list) -> list:
    """Average depth over identical coordinates."""
    acc: dict = {}
    for x, y, d in wells:
        k = (round(x, 6), round(y, 6))
        s, n = acc.get(k, (0.0, 0))
        acc[k] = (s + d, n + 1)
    return [(k[0], k[1], s / n) for k, (s, n) in acc.items()]


class IDW:
    """Inverse-distance weighting over the k nearest samples, log space."""

    def __init__(self, wells: list, lat0: float | None = None, k: int = K):
        import numpy as np
        self.np = np
        xs = np.array([w[0] for w in wells]); ys = np.array([w[1] for w in wells])
        self.log_d = np.log(np.array([w[2] for w in wells]))
        lat0 = float(ys.mean()) if lat0 is None else lat0
        self.kx, self.ky = 111320.0 * math.cos(math.radians(lat0)), 110540.0
        self.px, self.py = xs * self.kx, ys * self.ky
        self.k = min(k, len(wells) - 1)
        self._tree = None
        try:
            import shapely
            from shapely import STRtree
            self._pts = shapely.points(self.px, self.py)
            self._tree = STRtree(self._pts)
        except ImportError:
            pass

    def neighbours(self, lons, lats, exclude_self: bool = False):
        """(idx (n,k), dist_m (n,k)) of the k nearest samples per point."""
        np = self.np
        qx, qy = np.asarray(lons, float) * self.kx, np.asarray(lats, float) * self.ky
        n, k = len(qx), self.k + (1 if exclude_self else 0)
        idx = np.empty((n, k), dtype=int); dist = np.empty((n, k))
        chunk = 1024
        for s in range(0, n, chunk):
            d = np.hypot(qx[s:s + chunk, None] - self.px[None, :], qy[s:s + chunk, None] - self.py[None, :])
            part = np.argpartition(d, k - 1, axis=1)[:, :k]
            dd = np.take_along_axis(d, part, axis=1)
            order = np.argsort(dd, axis=1)
            idx[s:s + chunk] = np.take_along_axis(part, order, axis=1)
            dist[s:s + chunk] = np.take_along_axis(dd, order, axis=1)
        if exclude_self:
            idx, dist = idx[:, 1:], dist[:, 1:]
        return idx, dist

    def predict(self, lons, lats, power: float = 2.0, exclude_self: bool = False):
        """(depth_ft, nearest_m) per point; a coincident sample returns its own depth."""
        np = self.np
        idx, dist = self.neighbours(lons, lats, exclude_self)
        w = 1.0 / np.maximum(dist, 1.0) ** power
        est = np.exp((w * self.log_d[idx]).sum(axis=1) / w.sum(axis=1))
        return est, dist[:, 0]

    def loocv(self, powers=POWERS) -> dict:
        """Leave-one-out: each well predicted from its neighbours, per power, against the mean baseline."""
        np = self.np
        lons, lats = self.px / self.kx, self.py / self.ky
        truth = np.exp(self.log_d)
        base = np.full(len(truth), float(np.exp(self.log_d.mean())))
        out = {"n": int(len(truth)), "baseline_geomean_rmse": float(np.sqrt(((base - truth) ** 2).mean())),
               "baseline_geomean_mae": float(np.abs(base - truth).mean()), "powers": {}}
        for p in powers:
            est, _ = self.predict(lons, lats, p, exclude_self=True)
            err = est - truth
            out["powers"][str(p)] = {"ME": float(err.mean()), "RMSE": float(np.sqrt((err ** 2).mean())), "MAE": float(np.abs(err).mean())}
        out["best_power"] = float(min(out["powers"], key=lambda k: out["powers"][k]["RMSE"]))
        return out


def analyse(county: str, targets: list | None = None) -> dict:
    wells = dedupe(load_wells(county))
    if len(wells) < 30:
        return {"county": county, "n_wells": len(wells), "note": "fewer than 30 wells — no surface"}
    idw = IDW(wells)
    cv = idw.loocv()
    out = {"county": county, "n_wells": len(wells), "k": idw.k, "cv": cv, "support_m": SUPPORT_M}
    if targets:
        est, near = idw.predict([t[1] for t in targets], [t[2] for t in targets], cv["best_power"])
        out["targets"] = {t[0]: {"well_depth_idw_ft": round(float(e)), "nearest_well_m": round(float(d)),
                                 "beyond_support": bool(d > SUPPORT_M)} for t, e, d in zip(targets, est, near)}
    return out


def load_targets(county: str) -> list:
    p = os.path.join(ROOT, "cad_local", f"{county}.value_screen.json")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as fh:
        return [(t.get("apn"), t.get("lon"), t.get("lat")) for t in json.load(fh).get("targets", [])
                if t.get("lon") is not None and t.get("lat") is not None]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True); ap.add_argument("--json")
    a = ap.parse_args()
    r = analyse(a.county, load_targets(a.county))
    if "note" in r:
        print(f"{a.county}: {r['note']}"); return
    cv = r["cv"]
    print(f"{a.county}: {r['n_wells']:,} supply wells after de-duplication, k = {r['k']} nearest, log depth")
    print(f"  baseline (geometric mean): RMSE {cv['baseline_geomean_rmse']:,.0f} ft, MAE {cv['baseline_geomean_mae']:,.0f} ft")
    for p, m in cv["powers"].items():
        print(f"  IDW power {p}: ME {m['ME']:+,.0f} ft, RMSE {m['RMSE']:,.0f} ft, MAE {m['MAE']:,.0f} ft"
              + ("   <- used" if float(p) == cv["best_power"] else ""))
    if r.get("targets"):
        beyond = sum(1 for t in r["targets"].values() if t["beyond_support"])
        print(f"  {len(r['targets']):,} targets estimated, {beyond:,} beyond support (nearest well > {SUPPORT_M / 1000:.0f} km) — do not read those")
    print("  IDW has no error model: the LOOCV RMSE is the error to carry, and a kriged surface with a fitted variogram is the step up")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(r, fh)
        print(f"  wrote {a.json}")


if __name__ == "__main__":
    main()

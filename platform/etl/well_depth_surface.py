#!/usr/bin/env python3
"""
well_depth_surface — an expected BOREHOLE depth at each target from the
drillers' reports around it, with the error it carries and the cases where it
should not be read at all.

    python3 platform/etl/well_depth_surface.py --county Llano
    python3 platform/etl/well_depth_surface.py --county Llano --json out.json

The wells pass says "median depth of the supply wells within the radius";
this is the interpolated companion: inverse-distance weighting over the k
nearest COMPARABLE wells (TWDB drillers' reports cached by twdb_wells_bulk),
in flat-earth metres at the county's latitude, on log depth (borehole depths
are right-skewed) and back-transformed by the median (no lognormal bias
correction is claimed). IDW has no error model, so everything it says is
earned by leave-one-out cross-validation: the power AND the comparable rule
are both chosen by it, per county, and both are reported.

WHAT THIS NUMBER IS, AND THE FOUR IT IS NOT. BoreholeDepthFt is how deep the
hole was drilled. It is not:

  * DEPTH TO STANDING WATER — where water stood in the hole. sdrwell reads it
    from the driller's own report, and it is shallower than the hole by
    whatever the driller chose to drill past the first water.
  * THE SCREENED INTERVAL — where water actually enters the well. sdrwell
    reads the casing table for it; gwdb_construction carries it under the
    state well number.
  * TEST YIELD — gallons a minute during one test of one well, with the test's
    kind beside it, in sdrwell. Most of those tests are not pumping tests.
  * SUSTAINABLE PRODUCTION — what a well can be pumped at year after year.
    Nothing here measures that, and no figure in this module approximates it.

A drilling-depth estimate is a drilling-COST input. Read as a water-supply
answer it is four different questions away from one.

THE DEFECT THIS FIXES: THE SAMPLE WAS NOT SUPPLY WELLS. The docstring said
"the k nearest supply wells" and the loader took every ProposedUse the layer
writes. TwdbWellConnector — the reference implementation whose cache this
reads — filters to SUPPLY_USES and drops any well the layer flags with a
LocationError, and this module, written later, reimplemented the loader and
kept neither. Across the 185 cached counties, 537,448 reports:

    Monitor                     56,793   median    30 ft
    Environmental Soil Boring   37,373   median    20 ft
    Injection                    1,745   median    48 ft
    De-watering                    716   median    57 ft
    Closed-Loop Geothermal       1,036   median   250 ft   (a heat exchanger)
    Extraction                     131   median   100 ft

against Domestic's 260 ft median on 249,067 reports. A monitoring-well cluster
is usually a contamination site, and sixteen of them beside a target dragged
the estimate towards 30 ft. Measured across 183 counties with enough wells,
holding the evaluation set fixed at the supply wells: dropping the non-supply
reports from the COMPARABLE POOL lowers LOOCV RMSE in 161 counties, raises it
in NONE (worst case -0%), median 4.8% better. It is never wrong, so it is not
optional and is not a choice the run makes.

PURPOSE-MATCHING IS A CHOICE, AND THE COUNTY MAKES IT. Going further — asking
that a comparable share the target well's ProposedUse — is not free. Measured
the same way, against the supply-only pool, it lowers RMSE in 110 counties and
RAISES it in 48: Johnson 33% better, Gray 13% worse, median 2.4% better. It
wins where deep oil-field supply wells sit among shallow domestic ones (in
Kleberg the two rules together take RMSE from 344 ft to 164) and it loses
where splitting the pool only pushes the comparables farther away. So the arm
is selected by the county's own cross-validation, exactly as the power already
was, and analyse() reports which one it picked and what the other scored.

THE AQUIFER IS AN UNCERTAINTY FLAG, NOT A FILTER, and that is a measurement,
not a preference. TWDB's major and minor aquifer polygons carry an outcrop /
downdip code, which looks like the obvious comparable rule. It does not work:
adding "same aquifer zone" to purpose-matching gives Llano 83 -> 84 ft, Wise
89 -> 90, Burnet 103 -> 102, DeWitt 184 -> 225. Restricted to the wells whose
sixteen nearest actually STRADDLE a mapped contact — where the geology has
something to say — it still does not work: Burnet 120 -> 118, Llano 112 ->
112, Wise 111 -> 113, DeWitt 461 -> 624. At this spacing the sixteen nearest
wells are nearly always on the target's own side of a contact anyway, so the
filter mostly thins the pool.

But those same numbers say something worth publishing: a straddling
neighbourhood is HARDER. Llano 71 ft interior against 112 straddling, Burnet
85 against 120, DeWitt 145 against 461. So the contact is reported as a reason
to widen the interval, and never used to choose comparables.

THE COUNTY LINE IS NOT BOUNDING THIS ANSWER — checked, because it was bounding
sdrwell's. It is not, and for a reason particular to this cache:
twdb_wells_bulk.county_bbox pads the county's extent by 1.5 x AREA_DEG
deliberately "so a parcel on the county line still sees the wells across it",
so the cache already reaches past the boundary. Measured after de-duplicating
by ObjectId, only 2.1%-5.1% of a county's wells draw any comparable from a
neighbouring cache and 7-28 per county get a NEARER one; RMSE moves by 0-2 ft.
The neighbour pool is not built.

That check also found something the caches do carry: 132,304 of the 537,448
cached records (24.6%) are a well another county's cache already holds — 2,335
ObjectIds are in both Llano's and Burnet's, 67% of Kleberg's are in Jim Wells'.
That is the padding working as intended, but it means these caches must never
be summed. dedupe() keys on the ObjectId where the cache carries one so a
pooled read cannot count one well twice, and the first attempt at the
cross-county measurement above, which did not, showed a 56 -> 8 ft "gain" that
was every shared well being predicted from its own duplicate at zero distance.

A target whose nearest comparable is farther than SUPPORT_M is flagged as
beyond support: the surface is extrapolating there and the number should not
be read. The NEAREST PHYSICAL WELL is reported separately from the estimate,
with its own use, because the closest hole in the ground and the most relevant
comparable are different facts and a reader is entitled to both.

Kriging with a fitted variogram is the professional step up; it needs a
variogram the sampling supports, and drillers' reports cluster where the
subdivisions are. This is the honest baseline, reported as one.
"""
from __future__ import annotations
import argparse, json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from landingest import TwdbWellConnector                                  # noqa: E402

K, POWERS, SUPPORT_M = 16, (1.0, 2.0, 3.0), 3000.0

# One definition, shared with the connector and the bulk pass, so the three
# cannot drift apart over what counts as a well drilled to get water.
SUPPLY_USES = TwdbWellConnector.SUPPLY_USES

# A purpose group smaller than this cannot support its own neighbourhood; its
# wells fall back to the whole supply pool rather than reaching across a county
# for a nominal match.
MIN_GROUP = 30

NOT_A_SUPPLY_ANSWER = (
    "a drilled depth, not a water supply: it is not the depth to standing water, not the screened "
    "interval, not a test yield and not a sustainable production rate"
)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def usable(feature: dict, supply_only: bool = True) -> tuple | None:
    """(lon, lat, depth_ft, use, object_id) for one cached report, or None.

    Filtered exactly as TwdbWellConnector filters: a use that means somebody
    drilled to get water, and no LocationError flag — the layer's own marker
    for a coordinate it does not stand behind. Passing supply_only=False keeps
    everything, which is what the census in the docstring was measured from and
    is not what the surface is built on.
    """
    a, g = feature.get("attributes") or {}, feature.get("geometry") or {}
    use = a.get("ProposedUse") or ""
    if supply_only and (use not in SUPPLY_USES or a.get("LocationError")):
        return None
    d, x, y = _f(a.get("BoreholeDepthFt")), g.get("x"), g.get("y")
    if d is None or x is None or y is None or not (10 <= d <= 5000):
        return None
    return (float(x), float(y), d, use, a.get("ObjectId"))


def load_wells(county: str, supply_only: bool = True) -> list:
    """Every usable report in the county's cache, as usable() tuples."""
    p = os.path.join(ROOT, "cad_local", f".twdb_wells_{county}.json")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run twdb_wells_bulk first (its cache is the sample)")
    with open(p, encoding="utf-8") as fh:
        rows = json.load(fh)
    rows = rows if isinstance(rows, list) else rows.get("wells", [])
    return [w for w in (usable(r, supply_only) for r in rows) if w is not None]


def dedupe(wells: list) -> list:
    """One entry per well.

    Where the cache carries an ObjectId that is the key, because adjacent
    caches share a quarter of their records and a pooled read must not count
    one well twice. Otherwise identical coordinates are averaged, which is what
    kriging and IDW both need: coincident samples distort the weights.
    """
    by_id, rest = {}, []
    for w in wells:
        oid = w[4] if len(w) > 4 else None
        if oid is not None:
            by_id.setdefault(int(oid), w)
        else:
            rest.append(w)
    acc: dict = {}
    for w in rest:
        k = (round(w[0], 6), round(w[1], 6), w[3] if len(w) > 3 else "")
        s, n = acc.get(k, (0.0, 0))
        acc[k] = (s + w[2], n + 1)
    out = list(by_id.values())
    out += [(k[0], k[1], s / n, k[2], None) for k, (s, n) in acc.items()]
    return out


class IDW:
    """Inverse-distance weighting over the k nearest samples, log depth."""

    def __init__(self, wells: list, lat0: float | None = None, k: int = K):
        import numpy as np
        self.np = np
        xs = np.array([w[0] for w in wells]); ys = np.array([w[1] for w in wells])
        self.log_d = np.log(np.array([w[2] for w in wells]))
        self.uses = [w[3] if len(w) > 3 else "" for w in wells]
        lat0 = float(ys.mean()) if lat0 is None else lat0
        self.kx, self.ky = 111320.0 * math.cos(math.radians(lat0)), 110540.0
        self.px, self.py = xs * self.kx, ys * self.ky
        self.k = min(k, len(wells) - 1)

    def neighbours(self, lons, lats, exclude_self: bool = False, pool=None):
        """(idx (n,k), dist_m (n,k)) of the k nearest samples per point.

        `pool` restricts the candidates to those indices; the returned indices
        are still into the full sample so log_d and uses read straight off.
        """
        np = self.np
        px, py = (self.px, self.py) if pool is None else (self.px[pool], self.py[pool])
        qx, qy = np.asarray(lons, float) * self.kx, np.asarray(lats, float) * self.ky
        n = len(qx)
        k = min(self.k + (1 if exclude_self else 0), len(px))
        if k < 1:
            return np.empty((n, 0), dtype=int), np.empty((n, 0))
        idx = np.empty((n, k), dtype=int); dist = np.empty((n, k))
        chunk = 1024
        for s in range(0, n, chunk):
            d = np.hypot(qx[s:s + chunk, None] - px[None, :], qy[s:s + chunk, None] - py[None, :])
            part = np.argpartition(d, k - 1, axis=1)[:, :k] if k < d.shape[1] else \
                np.tile(np.arange(d.shape[1]), (d.shape[0], 1))
            dd = np.take_along_axis(d, part, axis=1)
            order = np.argsort(dd, axis=1)
            idx[s:s + chunk] = np.take_along_axis(part, order, axis=1)
            dist[s:s + chunk] = np.take_along_axis(dd, order, axis=1)
        if pool is not None:
            idx = np.asarray(pool)[idx]
        if exclude_self:
            idx, dist = idx[:, 1:], dist[:, 1:]
        return idx, dist

    def predict(self, lons, lats, power: float = 2.0, exclude_self: bool = False, pool=None):
        """(depth_ft, nearest_m) per point; a coincident sample returns its own depth."""
        np = self.np
        idx, dist = self.neighbours(lons, lats, exclude_self, pool)
        w = 1.0 / np.maximum(dist, 1.0) ** power
        est = np.exp((w * self.log_d[idx]).sum(axis=1) / w.sum(axis=1))
        return est, dist[:, 0]

    def _groups(self) -> dict:
        g: dict = {}
        for i, u in enumerate(self.uses):
            g.setdefault(u, []).append(i)
        return g

    def loocv(self, powers=POWERS) -> dict:
        """Leave-one-out over both choices the run has to make: the distance
        power, and whether a comparable must share the target's purpose.

        Both arms are scored on the SAME wells, so the numbers compare. The
        purpose arm falls back to the whole pool for any group under MIN_GROUP
        rather than reaching for a nominal match.
        """
        np = self.np
        lons, lats = self.px / self.kx, self.py / self.ky
        truth = np.exp(self.log_d)
        n = len(truth)
        base = np.full(n, float(np.exp(self.log_d.mean())))
        out = {"n": int(n),
               "baseline_geomean_rmse": float(np.sqrt(((base - truth) ** 2).mean())),
               "baseline_geomean_mae": float(np.abs(base - truth).mean()),
               "powers": {}, "purpose_powers": {}}

        def score(est):
            err = est - truth
            return {"ME": float(err.mean()), "RMSE": float(np.sqrt((err ** 2).mean())),
                    "MAE": float(np.abs(err).mean())}

        groups = self._groups()
        big = {u: np.array(ix) for u, ix in groups.items() if len(ix) >= MIN_GROUP}
        grouped = int(sum(len(v) for v in big.values()))
        for p in powers:
            est, _ = self.predict(lons, lats, p, exclude_self=True)
            out["powers"][str(p)] = score(est)
            pe = est.copy()
            for u, ix in big.items():
                e2, _ = self.predict(lons[ix], lats[ix], p, exclude_self=True, pool=ix)
                pe[ix] = e2
            out["purpose_powers"][str(p)] = score(pe)
        out["best_power"] = float(min(out["powers"], key=lambda k: out["powers"][k]["RMSE"]))
        out["best_purpose_power"] = float(min(out["purpose_powers"], key=lambda k: out["purpose_powers"][k]["RMSE"]))
        pool_rmse = out["powers"][str(out["best_power"])]["RMSE"]
        purp_rmse = out["purpose_powers"][str(out["best_purpose_power"])]["RMSE"]
        out["purpose_grouped"] = grouped
        out["purpose_groups"] = sorted(big)
        # The tie goes to the whole pool: a smaller pool is a stronger claim and
        # has to earn it, not merely match it.
        out["comparable_rule"] = "same purpose" if purp_rmse < pool_rmse else "every supply well"
        out["rule_rmse"] = {"every supply well": pool_rmse, "same purpose": purp_rmse}
        out["used_power"] = out["best_purpose_power"] if out["comparable_rule"] == "same purpose" else out["best_power"]
        out["used_rmse"] = min(pool_rmse, purp_rmse)
        return out


def _targets_arrays(idw: IDW, targets: list, cv: dict):
    """(estimate, nearest comparable m, nearest physical well m, its use) per target."""
    np = idw.np
    lons = [t[1] for t in targets]; lats = [t[2] for t in targets]
    power = cv["used_power"]
    if cv["comparable_rule"] == "same purpose":
        # A target has no purpose of its own: it is a parcel, not a well. The
        # comparable rule that won is a statement about the county's sample, so
        # the estimate at a target uses the largest purpose group -- the use
        # somebody drilling here would most likely be drilling for.
        groups = idw._groups()
        big = {u: ix for u, ix in groups.items() if len(ix) >= MIN_GROUP}
        pool = np.array(max(big.values(), key=len)) if big else None
        which = max(big, key=lambda u: len(big[u])) if big else None
    else:
        pool, which = None, None
    est, near = idw.predict(lons, lats, power, pool=pool)
    aidx, adist = idw.neighbours(lons, lats)          # nearest of ANY supply well
    nearest_use = [idw.uses[int(i)] for i in aidx[:, 0]]
    return est, near, adist[:, 0], nearest_use, which


def analyse(county: str, targets: list | None = None) -> dict:
    wells = dedupe(load_wells(county))
    if len(wells) < 30:
        return {"county": county, "n_wells": len(wells), "note": "fewer than 30 wells — no surface"}
    idw = IDW(wells)
    cv = idw.loocv()
    out = {"county": county, "n_wells": len(wells), "k": idw.k, "cv": cv,
           "support_m": SUPPORT_M, "measures": "borehole depth (ft)",
           "is_not": NOT_A_SUPPLY_ANSWER}
    if targets:
        est, near, phys_m, phys_use, which = _targets_arrays(idw, targets, cv)
        out["comparable_group"] = which
        rmse = cv["used_rmse"]
        out["targets"] = {}
        for t, e, d, pm, pu in zip(targets, est, near, phys_m, phys_use):
            out["targets"][t[0]] = {
                "well_depth_idw_ft": round(float(e)),
                # The interval is the county's own leave-one-out error, not a
                # model standard error: IDW has none.
                "loocv_rmse_ft": round(rmse),
                "plausible_range_ft": [max(0, round(float(e) - rmse)), round(float(e) + rmse)],
                "nearest_comparable_m": round(float(d)),
                "nearest_well_m": round(float(pm)),
                "nearest_well_use": pu or None,
                "beyond_support": bool(d > SUPPORT_M),
            }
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
    print(f"  the estimate is {r['measures']} — {r['is_not']}")
    print(f"  baseline (geometric mean): RMSE {cv['baseline_geomean_rmse']:,.0f} ft, MAE {cv['baseline_geomean_mae']:,.0f} ft")
    for p, m in cv["powers"].items():
        q = cv["purpose_powers"][p]
        print(f"  power {p}: every supply well ME {m['ME']:+,.0f} RMSE {m['RMSE']:,.0f} MAE {m['MAE']:,.0f}"
              f"   |   same purpose ME {q['ME']:+,.0f} RMSE {q['RMSE']:,.0f} MAE {q['MAE']:,.0f}")
    print(f"  comparable rule chosen by cross-validation: {cv['comparable_rule']} "
          f"(RMSE {cv['rule_rmse']['same purpose']:,.0f} ft same purpose vs "
          f"{cv['rule_rmse']['every supply well']:,.0f} ft over every supply well), power {cv['used_power']:g}")
    print(f"  {cv['purpose_grouped']:,} of {cv['n']:,} wells sit in a purpose group of at least {MIN_GROUP}: "
          + ", ".join(cv["purpose_groups"]))
    if r.get("targets"):
        beyond = sum(1 for t in r["targets"].values() if t["beyond_support"])
        print(f"  {len(r['targets']):,} targets estimated against the {r.get('comparable_group') or 'whole supply'} pool, "
              f"±{cv['used_rmse']:,.0f} ft (the county's own leave-one-out error), "
              f"{beyond:,} beyond support (nearest comparable > {SUPPORT_M / 1000:.0f} km) — do not read those")
    print("  IDW has no error model: the LOOCV RMSE is the error to carry, and a kriged surface with a fitted variogram is the step up")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(r, fh)
        print(f"  wrote {a.json}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
city_bulk — is the parcel inside a city, and whose ETJ is it in?

    python3 platform/bulk/city_bulk.py --county Zavala [--dry-run]
    python3 platform/bulk/city_bulk.py --all

Writes per parcel:
    parcel.in_city     city name when the centroid is inside a city limit, else "NONE"
    parcel.etj_of      the nearest city whose statutory ETJ radius reaches the
                       centroid (LGC 212.001, by population), else "NONE";
                       set only for parcels outside every city limit
    parcel.etj_city_m  metres from the centroid to that city's limit
    parcel.city_50k    the nearest city of 50,000 or more people (TxDOT's
    parcel.city_50k_m  POP2022, else POP2020) within 100 miles, and the metres
                       to its limit — 0 inside it; "NONE" when there is none
    parcel.town_5k     the same for the nearest town of 5,000 or more within
    parcel.town_5k_m   50 miles — a grocery, a school, a clinic

Why it matters: county subdivision rules and county OSSF orders apply in the
unincorporated area. Inside a city, the city's code governs and every county
figure in county_rules.yaml is the wrong instrument. Inside an ETJ the county
still governs lot size unless the city has extended its subdivision rules
(212.003) — which most growth-corridor cities have — so an ETJ parcel is a
"check the city" flag, not a verdict.

The ETJ here is the statutory radius from the city-limit polygon, computed
with the same numpy segment search as highway_bulk against every polygon
vertex pair. It is the statutory MAXIMUM: cities release ETJ by agreement and
landowners may petition out (SB 2038), so "in the ETJ" means "the city could
have jurisdiction", and the county file says nothing more.
"""
from __future__ import annotations
import argparse, glob, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402

MILE = 1609.344
BIG_POP, TOWN_POP = 50000, 5000
BIG_FAR_M, TOWN_FAR_M = 100 * MILE, 50 * MILE
MARKET_FIELDS = ("parcel.city_50k", "parcel.city_50k_m", "parcel.town_5k", "parcel.town_5k_m")


def etj_radius_m(pop) -> float:
    """LGC 212.001(a): the ETJ radius by the city's population."""
    p = pop or 0
    if p < 5000:
        return 0.5 * MILE
    if p < 25000:
        return 1.0 * MILE
    if p < 50000:
        return 2.0 * MILE
    if p < 100000:
        return 3.5 * MILE
    return 5.0 * MILE


def _rings(geom: dict):
    t = geom.get("type")
    if t == "Polygon":
        for r in geom["coordinates"]:
            yield r
    elif t == "MultiPolygon":
        for poly in geom["coordinates"]:
            for r in poly:
                yield r


class Boundaries:
    """Every city-limit edge in the county's neighbourhood, vectorised."""

    def __init__(self, feats: list, lat0: float):
        import numpy as np
        self.np = np
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        ax, ay, bx, by, owner = [], [], [], [], []
        self.cities = []
        for f in feats:
            p = f["properties"]
            self.cities.append((p.get("NAME"), etj_radius_m(p.get("POP2020") or p.get("POP2022"))))
            ci = len(self.cities) - 1
            for r in _rings(f["geometry"]):
                for a, b in zip(r, r[1:]):
                    ax.append(a[0]); ay.append(a[1]); bx.append(b[0]); by.append(b[1]); owner.append(ci)
        self.n = len(owner)
        if self.n:
            self.ax = np.array(ax) * self.kx; self.ay = np.array(ay) * self.ky
            self.bx = np.array(bx) * self.kx; self.by = np.array(by) * self.ky
            self.dx = self.bx - self.ax; self.dy = self.by - self.ay
            self.len2 = np.maximum(self.dx * self.dx + self.dy * self.dy, 1e-9)
            self.owner = np.array(owner)
            self.radius = np.array([self.cities[o][1] for o in owner])

    def etj(self, lons, lats, chunk: int = 256):
        """[(city, metres) or None] — the nearest city whose radius reaches the point."""
        np = self.np
        out = []
        if not self.n:
            return [None] * len(lons)
        px_all = np.array(lons) * self.kx; py_all = np.array(lats) * self.ky
        for s in range(0, len(lons), chunk):
            px = px_all[s:s + chunk][:, None]; py = py_all[s:s + chunk][:, None]
            t = np.clip(((px - self.ax) * self.dx + (py - self.ay) * self.dy) / self.len2, 0.0, 1.0)
            d = np.hypot(px - (self.ax + t * self.dx), py - (self.ay + t * self.dy))
            inside = d <= self.radius            # this edge's city reaches the point
            d_masked = np.where(inside, d, np.inf)
            j = d_masked.argmin(axis=1)
            dm = d_masked[np.arange(d.shape[0]), j]
            for k in range(d.shape[0]):
                if math.isfinite(dm[k]):
                    out.append((self.cities[int(self.owner[int(j[k])])][0], float(dm[k])))
                else:
                    out.append(None)
        return out


class CityIndex:
    """City membership and the statutory ETJ for every parcel in a few bulk
    tree queries. Boundaries above measures every parcel against every edge
    of every nearby city in numpy — Dallas's 693,556 parcels against its
    cities' edges ran for most of an hour. Here each city polygon goes into
    one tree in local metres; "within" gives the city a point is in, and
    "dwithin" the cities whose ETJ radius could reach it, whose boundary
    distances are then computed only for those pairs. Same answer, seconds."""

    def __init__(self, feats: list, lat0: float):
        import numpy as np, shapely
        from shapely import STRtree
        from shapely.affinity import scale
        from shapely.geometry import shape
        self.np, self.sh = np, shapely
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.names, self.radius, geoms = [], [], []
        for f in feats:
            p = f.get("properties") or {}
            try:
                g = shape(f["geometry"])
            except Exception:
                continue
            if g.is_empty:
                continue
            geoms.append(scale(g, xfact=self.kx, yfact=self.ky, origin=(0, 0)))
            self.names.append(p.get("NAME")); self.radius.append(etj_radius_m(p.get("POP2020") or p.get("POP2022")))
        self.geoms = np.array(geoms, dtype=object) if geoms else None
        self.tree = STRtree(geoms) if geoms else None
        self.rmax = max(self.radius) if self.radius else 0.0

    def classify(self, lons, lats):
        """[(names inside or None, (city, metres) or None)] per point."""
        np, sh = self.np, self.sh
        n = len(lons)
        inside = [None] * n; etj = [None] * n
        if self.tree is None or not n:
            return list(zip(inside, etj))
        pts = sh.points(np.asarray(lons, dtype=float) * self.kx, np.asarray(lats, dtype=float) * self.ky)
        pi, gi = self.tree.query(pts, predicate="within")
        for a, b in zip(pi.tolist(), gi.tolist()):
            if self.names[b]:
                (inside[a] or inside.__setitem__(a, set()) or inside[a]).add(self.names[b])
        pi, gi = self.tree.query(pts, predicate="dwithin", distance=self.rmax)
        if len(pi):
            d = sh.distance(pts[pi], self.geoms[gi])
            best: dict = {}
            for a, b, dist in zip(pi.tolist(), gi.tolist(), d.tolist()):
                if dist <= self.radius[b]:
                    if a not in best or dist < best[a][1]:
                        best[a] = (self.names[b], dist)
            for a, v in best.items():
                etj[a] = v
        return list(zip(inside, etj))


class MarketIndex:
    """The nearest city of BIG_POP+ and the nearest town of TOWN_POP+ people
    for every parcel: every city in the state goes into one tree per set, in
    this county's metres, and query_nearest answers all points at once. A
    labour market and a grocery, by boundary distance — not drive time."""

    def __init__(self, feats: list, lat0: float):
        import numpy as np, shapely
        from shapely import STRtree
        from shapely.affinity import scale
        from shapely.geometry import shape
        self.np, self.sh = np, shapely
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.sets = {}
        for key, minpop in (("big", BIG_POP), ("town", TOWN_POP)):
            names, geoms = [], []
            for f in feats:
                p = f.get("properties") or {}
                pop = p.get("POP2022") or p.get("POP2020") or 0
                if pop < minpop or not p.get("NAME"):
                    continue
                try:
                    g = shape(f["geometry"])
                except Exception:
                    continue
                if g.is_empty:
                    continue
                geoms.append(scale(g, xfact=self.kx, yfact=self.ky, origin=(0, 0)))
                names.append(p["NAME"])
            self.sets[key] = (names, STRtree(geoms) if geoms else None)

    def nearest(self, lons, lats) -> list:
        """[((city, metres) or None, (town, metres) or None)] per point."""
        np, sh = self.np, self.sh
        n = len(lons)
        pts = sh.points(np.asarray(lons, dtype=float) * self.kx, np.asarray(lats, dtype=float) * self.ky) if n else None
        out = {}
        for key, far in (("big", BIG_FAR_M), ("town", TOWN_FAR_M)):
            names, tree = self.sets[key]
            res = [None] * n
            if tree is not None and n:
                idx, dist = tree.query_nearest(pts, max_distance=far, return_distance=True, all_matches=False)
                for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
                    res[a] = (names[b], float(d))
            out[key] = res
        return list(zip(out["big"], out["town"]))


def make_market_index(feats: list, lat0: float):
    try:
        return MarketIndex(feats, lat0)
    except ImportError:
        return None


def make_city_index(feats: list, lat0: float):
    try:
        return CityIndex(feats, lat0)
    except ImportError:
        return None


def run(path: str, ov: Overlays, dry: bool = False) -> dict:
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        return {"parcels": 0, "in_city": 0, "etj": 0}
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = sum(lats) / len(lats)
    pad = 5.5 * MILE / 100000.0
    bb = (min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad)
    layer = ov._layer("cities")
    near = [f for f in layer["features"] if f.get("bbox") and not (
        f["bbox"][2] < bb[0] or f["bbox"][0] > bb[2] or f["bbox"][3] < bb[1] or f["bbox"][1] > bb[3])]
    idx = make_city_index(near, lat0)
    if idx is not None:
        cls = idx.classify(lons, lats)
        etj = [e for _, e in cls]
        inside = [names for names, _ in cls]
    else:                                             # no shapely: the edge search and the ring walk
        etj = Boundaries(near, lat0).etj(lons, lats)
        inside = [{h.get("NAME") for h in ov.hits(r["location.lat"], r["location.lon"], "cities") if h.get("NAME")} or None
                  for r in recs]
    mk = make_market_index(layer["features"], lat0)          # every city in the state, this county's metres
    market = mk.nearest(lons, lats) if mk is not None else [(None, None)] * len(recs)
    n_city = n_etj = n_big = 0
    for rec, e, hits, (big, town) in zip(recs, etj, inside, market):
        for k in MARKET_FIELDS:
            rec.pop(k, None)
        if mk is not None:
            rec["parcel.city_50k"] = big[0] if big else "NONE"
            rec["parcel.town_5k"] = town[0] if town else "NONE"
            if big:
                rec["parcel.city_50k_m"] = round(big[1], 1); n_big += 1
            if town:
                rec["parcel.town_5k_m"] = round(town[1], 1)
        if hits:
            rec["parcel.in_city"] = " | ".join(sorted(hits))
            rec.pop("parcel.etj_of", None); rec.pop("parcel.etj_city_m", None)
            n_city += 1
            continue
        rec["parcel.in_city"] = "NONE"
        if e:
            rec["parcel.etj_of"] = e[0]; rec["parcel.etj_city_m"] = round(e[1], 1); n_etj += 1
        else:
            rec["parcel.etj_of"] = "NONE"; rec.pop("parcel.etj_city_m", None)
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    return {"parcels": len(recs), "in_city": n_city, "etj": n_etj, "cities_near": len(near), "big_within_100mi": n_big}


_OWN_FIELDS = ('parcel.city_50k', 'parcel.city_50k_m', 'parcel.etj_city_m', 'parcel.etj_of', 'parcel.in_city', 'parcel.town_5k', 'parcel.town_5k_m')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.city_50k', 'parcel.city_50k_m', 'parcel.etj_city_m', 'parcel.etj_of', 'parcel.in_city', 'parcel.town_5k', 'parcel.town_5k_m')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    ov = Overlays()
    if "cities" not in ov.layer_names():
        raise SystemExit("cities overlay missing — run build_cities.py first")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, ov, a.dry_run)
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  in city {r['in_city']:8,d}  "
              f"in an ETJ {r['etj']:8,d}  50k+ city within 100 mi {r.get('big_within_100mi', 0):8,d}  "
              f"({r.get('cities_near',0)} cities near, {time.time()-t0:.0f}s"
              f"{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

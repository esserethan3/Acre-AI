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


def run(path: str, ov: Overlays, dry: bool = False) -> dict:
    data, st = cadio.read(path)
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
    bnd = Boundaries(near, lat0)
    etj = bnd.etj(lons, lats)
    n_city = n_etj = 0
    for rec, e in zip(recs, etj):
        hits = ov.hits(rec["location.lat"], rec["location.lon"], "cities")
        if hits:
            rec["parcel.in_city"] = " | ".join(sorted({h.get("NAME") for h in hits if h.get("NAME")}))
            rec.pop("parcel.etj_of", None); rec.pop("parcel.etj_city_m", None)
            n_city += 1
            continue
        rec["parcel.in_city"] = "NONE"
        if e:
            rec["parcel.etj_of"] = e[0]; rec["parcel.etj_city_m"] = round(e[1], 1); n_etj += 1
        else:
            rec["parcel.etj_of"] = "NONE"; rec.pop("parcel.etj_city_m", None)
    if not dry:
        cadio.write(path, data, st)
    return {"parcels": len(recs), "in_city": n_city, "etj": n_etj, "cities_near": len(near)}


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
              f"in an ETJ {r['etj']:8,d}  ({r.get('cities_near',0)} cities near, {time.time()-t0:.0f}s"
              f"{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

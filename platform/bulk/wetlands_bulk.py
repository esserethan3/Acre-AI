#!/usr/bin/env python3
"""
wetlands_bulk — the mapped wetland nearest every parcel, from the USFWS
National Wetlands Inventory.
    python3 platform/bulk/wetlands_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/wetlands_bulk.py --all
Reads the county's box straight from the state file geodatabase that
build_wetlands.py fetched (pyogrio; a Hill Country county in 0.2 s), keeps the
VEGETATED wetlands — freshwater emergent, freshwater forested/shrub, estuarine
and marine wetland, "other" — and leaves ponds, lakes, riverine and deepwater
to the streams pass, then one tree query measures every parcel centroid. Stamps:
    parcel.wetland_checked_m  FAR_M, on every parcel the pass measured
    parcel.wetland_m          metres from the centroid to the nearest kept
                              polygon — 0 when the centroid is inside one
    parcel.wetland_type       "freshwater emergent wetland", ...
    parcel.wetland_code       the Cowardin code as mapped, e.g. PEM1C
    parcel.wetland_acres      that polygon's mapped acres
    parcel.wetlands_500m      how many kept polygons lie within COUNT_M
NWI is an inventory drawn from imagery, not a jurisdictional determination:
whether a mapped wetland is a water of the United States, and so whether
filling it needs a Section 404 permit, is the Corps' call after a delineation.
The sentence rendered from these fields says so every time.
"""
from __future__ import annotations
import argparse, glob, math, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402
from build_wetlands import GDB, LAYER                              # noqa: E402

FAR_M = 1000.0              # a wetland a kilometre off is not a fact about this parcel
COUNT_M = 500.0
KEEP = ("Freshwater Emergent Wetland", "Freshwater Forested/Shrub Wetland",
        "Estuarine and Marine Wetland", "Other")
WHERE = "WETLAND_TYPE IN (" + ",".join(f"'{k}'" for k in KEEP) + ")"
FIELDS = ("parcel.wetland_checked_m", "parcel.wetland_m", "parcel.wetland_type", "parcel.wetland_code",
          "parcel.wetland_acres", "parcel.wetlands_500m")


def type_text(t: str | None) -> str:
    """NWI's type as a sentence says it: 'Other' is 'other mapped wetland'."""
    s = (t or "").strip()
    return "other mapped wetland" if s.lower() == "other" else (s.lower() or "wetland")


def load_county(bb: tuple):
    """(lon/lat shapely polygons, [(code, type, acres)]) for the kept wetlands
    touching the box, read from the geodatabase in its Albers CRS."""
    if not os.path.isdir(GDB):
        raise SystemExit(f"{GDB} missing — run build_wetlands.py first")
    import numpy as np, pyogrio, pyproj, shapely, warnings
    # GDAL warns that a wetland with 100+ rings takes a while to organise; it
    # takes a second, and the warning would read as a failure in the chain log.
    warnings.filterwarnings("ignore", message="organizePolygons")
    info = pyogrio.read_info(GDB, layer=LAYER)
    crs = pyproj.CRS.from_wkt(info["crs"])
    to_alb = pyproj.Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    to_ll = pyproj.Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    xs, ys = to_alb.transform([bb[0], bb[2], bb[0], bb[2]], [bb[1], bb[1], bb[3], bb[3]])
    abb = (min(xs), min(ys), max(xs), max(ys))
    meta, _idx, wkb, fields = pyogrio.raw.read(GDB, layer=LAYER, columns=["ATTRIBUTE", "WETLAND_TYPE", "ACRES"],
                                               bbox=abb, where=WHERE, force_2d=True)
    if not len(wkb):
        return [], []

    def tf(coords):
        x, y = to_ll.transform(coords[:, 0], coords[:, 1])
        return np.column_stack([x, y])
    geoms = shapely.transform(shapely.from_wkb(wkb), tf)
    cols = {n: i for i, n in enumerate(meta["fields"])}
    props = list(zip(fields[cols["ATTRIBUTE"]].tolist(), fields[cols["WETLAND_TYPE"]].tolist(),
                     [round(float(a or 0.0), 1) for a in fields[cols["ACRES"]].tolist()]))
    return list(geoms), props


class WetlandIndex:
    """One tree of the county's wetland polygons in local metres: the nearest
    polygon's distance (0 inside) and the count within COUNT_M, for every
    parcel at once."""

    def __init__(self, geoms: list, props: list, lat0: float):
        import numpy as np, shapely
        from shapely import STRtree
        self.np, self.sh = np, shapely
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.props = props
        scaled = shapely.transform(np.array(geoms, dtype=object), lambda c: c * np.array([self.kx, self.ky])) if geoms else []
        self.tree = STRtree(scaled) if len(scaled) else None

    def measure(self, lons, lats) -> tuple:
        """([(metres, (code, type, acres)) or None], [count within COUNT_M]) per point."""
        np, sh = self.np, self.sh
        n = len(lons)
        near, counts = [None] * n, [0] * n
        if self.tree is None or not n:
            return near, counts
        pts = sh.points(np.asarray(lons, dtype=float) * self.kx, np.asarray(lats, dtype=float) * self.ky)
        idx, dist = self.tree.query_nearest(pts, max_distance=FAR_M, return_distance=True, all_matches=False)
        for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
            near[a] = (float(d), self.props[b])
        pi, _gi = self.tree.query(pts, predicate="dwithin", distance=COUNT_M)
        for a, c in zip(*np.unique(pi, return_counts=True)):
            counts[int(a)] = int(c)
        return near, counts


def run(path: str, dry: bool = False) -> dict:
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    geoms, props = load_county(county_bbox(data))
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = sum(lats) / len(lats)
    near, counts = WetlandIndex(geoms, props, lat0).measure(lons, lats)
    inside = close = 0
    vals = []
    for rec, h, c in zip(recs, near, counts):
        for k in FIELDS:
            rec.pop(k, None)
        rec["parcel.wetland_checked_m"] = FAR_M
        if h is None:
            continue
        d, (code, wtype, acres) = h
        rec["parcel.wetland_m"] = round(d, 1)
        rec["parcel.wetland_type"] = type_text(wtype)
        if code:
            rec["parcel.wetland_code"] = code
        if acres:
            rec["parcel.wetland_acres"] = acres
        if c:
            rec["parcel.wetlands_500m"] = c
        vals.append(d)
        if d <= 0:
            inside += 1
        elif d <= 100:
            close += 1
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    vals.sort()
    return {"parcels": len(recs), "polygons": len(geoms), "within_1km": len(vals), "inside": inside,
            "within_100m": close, "median_m": vals[len(vals) // 2] if vals else None}


_OWN_FIELDS = ('parcel.wetland_acres', 'parcel.wetland_checked_m', 'parcel.wetland_code', 'parcel.wetland_m', 'parcel.wetland_type', 'parcel.wetlands_500m')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.wetland_acres', 'parcel.wetland_checked_m', 'parcel.wetland_code', 'parcel.wetland_m', 'parcel.wetland_type', 'parcel.wetlands_500m')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  {r['polygons']:7,d} wetland polygons  "
              f"within 1 km {r['within_1km']:9,d}  inside {r['inside']:7,d}  within 100 m {r['within_100m']:8,d}  "
              f"median {r['median_m'] or 0:5,.0f} m  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
energy_bulk — the grid that is coming and the plants that are here: ERCOT's
interconnection queue for the county and the nearest EIA-860 power plant.
    python3 platform/bulk/energy_bulk.py --county Wharton
    python3 platform/bulk/energy_bulk.py --all
Reads the layers build_power_queue.py and build_generators.py wrote and
stamps, per parcel:
    parcel.ercot_queue_mw     megawatts of generation and storage queued for
                              a grid connection in this county (ERCOT GIS report)
    parcel.ercot_queue_ia_mw  ... of which with a signed interconnection agreement
    parcel.ercot_queue_n      how many projects
    parcel.ercot_queue_top    the largest: "Big Canyon Wind — wind, 1,500 MW,
                              agreement signed, COD 2030-07"
    parcel.ercot_queue_asof   the report month, "2026-08"
    parcel.plant_checked_m    FAR_M, on every parcel the pass measured
    parcel.plant_m            metres to the nearest operating power plant
    parcel.plant_name         its name, "W A Parish"
    parcel.plant_tech         the technology carrying most of its capacity —
                              gas, solar, wind, battery, coal, nuclear
    parcel.plant_mw           its nameplate megawatts
    parcel.plant_since        the year its first unit ran
    parcel.plant_retire       the earliest planned retirement year, where the
                              owner has stated one
    parcel.plant_proposed_m   metres to the nearest plant a utility has told
    parcel.plant_proposed     EIA it is building (name), and
    parcel.plant_proposed_mw  its megawatts
    parcel.grid_upgrade_m     metres to the nearest planned or future transmission
    parcel.grid_upgrade       project terminal (ERCOT TPIT, build_grid_upgrades.py),
    parcel.grid_upgrade_kv    "Oasis 345kV Substation Expansion — CNP, 345 kV,
    parcel.grid_upgrade_year  Planned, in service 2027", its voltage, its year,
    parcel.grid_upgrade_status  its status (Planned, Under Construction, Conceptual)
    parcel.grid_upgrades_10mi   how many project terminals within 10 mi
    parcel.grid_upgrade_asof    the TPIT report date
A queue is a request, not a build, so the queue numbers are said with the
agreement share beside them. A plant next door is where a transmission
connection already exists; nothing in it says a substation has room. The
queue is by county because ERCOT locates a project by its point of
interconnection, not a coordinate.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

QUEUE = os.path.join(ROOT, "data", "ercot", "queue_by_county.json")
QUEUE_META = os.path.join(ROOT, "data", "ercot", "queue_by_county.meta.json")
PLANTS = os.path.join(ROOT, "data", "eia", "plants_tx.geojson")
UPGRADES = os.path.join(ROOT, "data", "ercot", "grid_upgrades.geojson")
UPGRADES_META = os.path.join(ROOT, "data", "ercot", "grid_upgrades.meta.json")
FAR_M = 25000.0
NEAR_M = 16093.44                                                  # ten miles
FIELDS = ("parcel.ercot_queue_mw", "parcel.ercot_queue_ia_mw", "parcel.ercot_queue_n", "parcel.ercot_queue_top", "parcel.ercot_queue_asof",
          "parcel.plant_checked_m", "parcel.plant_m", "parcel.plant_name", "parcel.plant_tech", "parcel.plant_mw", "parcel.plant_since",
          "parcel.plant_retire", "parcel.plant_proposed_m", "parcel.plant_proposed", "parcel.plant_proposed_mw",
          "parcel.grid_upgrade_m", "parcel.grid_upgrade", "parcel.grid_upgrade_kv", "parcel.grid_upgrade_year", "parcel.grid_upgrade_status",
          "parcel.grid_upgrades_10mi", "parcel.grid_upgrade_asof")


def queue_fields(entry: dict | None, asof: str | None) -> dict:
    """The county's queue as stamps; a county with nothing queued reads 0, not absent."""
    if entry is None:
        return {"parcel.ercot_queue_mw": 0, "parcel.ercot_queue_ia_mw": 0, "parcel.ercot_queue_n": 0, "parcel.ercot_queue_asof": asof}
    out = {"parcel.ercot_queue_mw": int(entry.get("queue_mw") or 0), "parcel.ercot_queue_ia_mw": int(entry.get("ia_mw") or 0),
           "parcel.ercot_queue_n": int(entry.get("queue_n") or 0), "parcel.ercot_queue_asof": asof}
    top = entry.get("top") or {}
    if top.get("name"):
        phase = {"agreement": "agreement signed", "full study": "in full study", "screening": "in screening"}.get(top.get("phase"), top.get("phase"))
        out["parcel.ercot_queue_top"] = (f"{top['name']} — {top.get('fuel')}, {top.get('mw', 0):,.0f} MW, {phase}"
                                         + (f", COD {top['cod']}" if top.get("cod") else ""))
    return out


class PointTree:
    """Nearest point feature within a cutoff, on a local metre grid."""

    def __init__(self, feats: list, lat0: float):
        import math, numpy as np, shapely
        from shapely import STRtree
        self.np, self.sh = np, shapely
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.props = [f.get("properties") or {} for f in feats]
        xy = [(f["geometry"]["coordinates"][0] * self.kx, f["geometry"]["coordinates"][1] * self.ky) for f in feats]
        self.tree = STRtree(shapely.points(np.asarray(xy))) if xy else None

    def nearest_many(self, lons, lats, far_m: float) -> list:
        np, sh = self.np, self.sh
        out = [None] * len(lons)
        if self.tree is None or not len(lons):
            return out
        pts = sh.points(np.asarray(lons, dtype=float) * self.kx, np.asarray(lats, dtype=float) * self.ky)
        idx, dist = self.tree.query_nearest(pts, max_distance=far_m, return_distance=True, all_matches=False)
        for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
            out[a] = (float(d), self.props[b])
        return out


    def count_within(self, lons, lats, r_m: float) -> list:
        """How many features lie within r_m of each point."""
        np, sh = self.np, self.sh
        if self.tree is None or not len(lons):
            return [0] * len(lons)
        pts = sh.points(np.asarray(lons, dtype=float) * self.kx, np.asarray(lats, dtype=float) * self.ky)
        idx = self.tree.query(pts, predicate="dwithin", distance=r_m)
        out = [0] * len(lons)
        for a in idx[0].tolist():
            out[a] += 1
        return out


def upgrade_fields(near: tuple | None, n10: int, asof: str | None) -> dict:
    if asof is None:
        return {}
    out = {"parcel.grid_upgrades_10mi": int(n10), "parcel.grid_upgrade_asof": asof}
    if near is not None:
        d, p = near
        kv = p.get("kv")
        out.update({"parcel.grid_upgrade_m": round(d, 1), "parcel.grid_upgrade_status": p.get("status"),
                    "parcel.grid_upgrade": f"{p.get('title') or p.get('project')} — {p.get('owner') or 'TSP'}" + (f", {kv:,.0f} kV" if kv else "")
                                           + (f", {p.get('status')}" if p.get("status") else "") + (f", in service {p['year']}" if p.get("year") else "")})
        if kv:
            out["parcel.grid_upgrade_kv"] = kv
        if p.get("year"):
            out["parcel.grid_upgrade_year"] = int(p["year"])
    return out


def plant_fields(near: tuple | None, proposed: tuple | None) -> dict:
    out = {"parcel.plant_checked_m": FAR_M}
    if near is not None:
        d, p = near
        out.update({"parcel.plant_m": round(d, 1), "parcel.plant_name": p.get("NAME"), "parcel.plant_mw": p.get("MW")})
        if p.get("TECH"):
            out["parcel.plant_tech"] = p["TECH"]
        if p.get("SINCE"):
            out["parcel.plant_since"] = int(p["SINCE"])
        if p.get("RETIRE"):
            out["parcel.plant_retire"] = int(p["RETIRE"])
    if proposed is not None:
        d, p = proposed
        out.update({"parcel.plant_proposed_m": round(d, 1), "parcel.plant_proposed": p.get("NAME"),
                    "parcel.plant_proposed_mw": p.get("PROPOSED_MW")})
    return out


_LAYERS: dict = {}


def layers() -> dict:
    if not _LAYERS:
        with open(QUEUE, encoding="utf-8") as fh:
            _LAYERS["queue"] = json.load(fh)
        with open(QUEUE_META, encoding="utf-8") as fh:
            _LAYERS["asof"] = json.load(fh).get("as_of")
        with open(PLANTS, encoding="utf-8") as fh:
            feats = json.load(fh)["features"]
        _LAYERS["operating"] = [f for f in feats if (f["properties"].get("MW") or 0) >= 1]
        _LAYERS["proposed"] = [f for f in feats if f["properties"].get("PROPOSED_MW")]
    ups, ups_asof = [], None
    if os.path.exists(UPGRADES):
        with open(UPGRADES, encoding="utf-8") as fh:
            ups = json.load(fh).get("features", [])
        try:
            with open(UPGRADES_META, encoding="utf-8") as fh:
                ups_asof = json.load(fh).get("asof")
        except (OSError, ValueError):
            ups_asof = time.strftime("%Y-%m")
    out = _LAYERS
    out["upgrades"] = ups; out["upgrades_asof"] = ups_asof
    return out


def run(path: str, dry: bool = False) -> dict:
    county = os.path.basename(path).split(".")[0]
    L = layers()
    data, st = cadio.read_lite(path, ("location.lon", "location.lat"))
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit(f"{county}: no coordinates")
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = sum(lats) / len(lats)
    pad = FAR_M / 100000.0
    bb = (min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad)
    inbox = lambda f: bb[0] <= f["geometry"]["coordinates"][0] <= bb[2] and bb[1] <= f["geometry"]["coordinates"][1] <= bb[3]
    op = PointTree([f for f in L["operating"] if inbox(f)], lat0).nearest_many(lons, lats, FAR_M)
    pr = PointTree([f for f in L["proposed"] if inbox(f)], lat0).nearest_many(lons, lats, FAR_M)
    ut = PointTree([f for f in L["upgrades"] if inbox(f)], lat0)
    up = ut.nearest_many(lons, lats, FAR_M); up_n = ut.count_within(lons, lats, NEAR_M)
    q = queue_fields(L["queue"].get(county), L["asof"])
    n = near = prop = 0
    for i, rec in enumerate(recs):
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        rec.update(q)
        rec.update(plant_fields(op[i], pr[i]))
        rec.update(upgrade_fields(up[i], up_n[i], L["upgrades_asof"]))
        near += op[i] is not None; prop += pr[i] is not None
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
    return {"parcels": n, "near_plant": near, "near_proposed": prop, "queue_mw": q["parcel.ercot_queue_mw"], "queue_ia_mw": q["parcel.ercot_queue_ia_mw"],
            "near_upgrade": sum(1 for u in up if u is not None), "upgrades_asof": L["upgrades_asof"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    for p, what in ((QUEUE, "build_power_queue.py"), (PLANTS, "build_generators.py")):
        if not os.path.exists(p):
            raise SystemExit(f"{os.path.relpath(p, ROOT)} missing — run {what} first")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        print(f"{os.path.basename(p)[:-5]:<14} {r['parcels']:>8,} parcels  {r['near_plant']:>8,} within {FAR_M / 1000:.0f} km of a plant  "
              f"{r['near_proposed']:>8,} of a proposed one  queue {r['queue_mw']:,} MW ({r['queue_ia_mw']:,} with an agreement)  {time.time() - t0:.0f}s",
              flush=True)


if __name__ == "__main__":
    main()

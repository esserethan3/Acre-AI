#!/usr/bin/env python3
"""
environment_bulk — TCEQ registry distances per parcel.

    python3 platform/bulk/environment_bulk.py --county Wise
    python3 platform/bulk/environment_bulk.py --all

Reads data/facilities/tceq_sites.geojson (build_tceq.py) and stamps:

    parcel.env_checked_m      ENV_FAR_M — written on every parcel so an absent
                              env_site_m reads "none within 10 km", not "unchecked"
    parcel.env_site_m         metres to the nearest listed remediation, waste or
                              contamination site (superfund, brownfield, ihw, msw,
                              landfill, drycleaner, gw_contam)
    parcel.env_site_kind      which registry
    parcel.env_site_name      the site's name as the registry carries it
    parcel.env_sites_1km      how many of those lie within 1 km
    parcel.pst_m              metres to the nearest petroleum storage tank facility
    parcel.outfall_m          metres to the nearest permitted wastewater outfall
    parcel.outfall_permittee  who holds the permit (a city, a WSC, a plant)
    parcel.water_right_m      metres to the nearest surface-water diversion point
    parcel.water_right_id     the right's id
    parcel.enforce_checked_m  ENFORCE_FAR_M — written on every parcel this pass
                              queried the ENFORCEMENT layer for, which env_checked_m
                              cannot stand in for: a county last stamped before that
                              layer existed carries env_checked_m and no enforce_m,
                              and the row would read a never-measured absence as a
                              measured one
    parcel.enforce_m          metres to the nearest facility a regulator has ACTED
                              on — one carrying a formal action, a penalty, or a
                              year or more out of compliance (EPA ECHO)
    parcel.enforce_name       that facility's name as EPA carries it
    parcel.enforce_actions    how many formal enforcement actions are on its record
    parcel.enforce_penalties  how many penalties it has paid
    parcel.enforce_penalty_usd  those penalties totalled, in dollars
    parcel.enforce_last       the date of its last formal action
    parcel.enforce_qtrs_nc    quarters out of compliance on the record
    parcel.enforce_1km        how many such facilities lie within 1 km

A REGISTRY ENTRY AND AN ENFORCEMENT RECORD ARE DIFFERENT FACTS. The env_site
fields say a site is on a list. The enforce fields say an agency did something
about a facility — which is the sharper signal, and still not a finding about
this land.

Distances are straight-line metres from the parcel centroid to the registry's
point, and several registries locate a site at its address or a digitised map
position. A registry is not a Phase I: presence is not contamination, absence
is not a clean site, and an outfall is a plant, not a sewer tap.
"""
from __future__ import annotations
import argparse, json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402

FACILITIES = os.path.join(ROOT, "data", "facilities")
ENV_FAR_M = 10000.0        # a listed site 10 km away is not this parcel's problem
NEAR_M = 1000.0            # the count radius
# The far caps are also a DISK decision: every stamped field costs its key
# name on 12 million records, so a distance nobody would act on is left
# absent. A tank 2 km away, an outfall or a diversion point 10 km away are
# not this parcel's facts.
PST_FAR_M = 2000.0
OUTFALL_FAR_M = 10000.0
WR_FAR_M = 10000.0
ENV_KINDS = ("superfund", "brownfield", "ihw", "msw", "landfill", "drycleaner", "gw_contam")
# Same cap as the registry sites, for the same reason: a compliance history five
# kilometres away is a fact about the region, not about this tract, and every
# stamped field costs its key name on twelve million records.
ENFORCE_FAR_M = 5000.0

FIELDS = ("parcel.env_checked_m", "parcel.env_site_m", "parcel.env_site_kind", "parcel.env_site_name",
          "parcel.env_sites_1km", "parcel.pst_m", "parcel.outfall_m", "parcel.outfall_permittee",
          "parcel.water_right_m", "parcel.water_right_id",
          "parcel.enforce_checked_m", "parcel.enforce_m", "parcel.enforce_name", "parcel.enforce_actions",
          "parcel.enforce_penalties", "parcel.enforce_penalty_usd", "parcel.enforce_last",
          "parcel.enforce_qtrs_nc", "parcel.enforce_1km")


def _load(name: str, builder: str = "build_tceq.py") -> list:
    p = os.path.join(FACILITIES, f"{name}.geojson")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run {builder} first")
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("features", [])


class Points:
    """Nearest point and a within-radius count, vectorised, flat-earth metres."""

    def __init__(self, feats: list, lat0: float):
        import numpy as np
        self.np = np
        self.kx = 111320.0 * math.cos(math.radians(lat0))
        self.ky = 110540.0
        xs, ys, meta = [], [], []
        for f in feats:
            g = f.get("geometry") or {}
            if g.get("type") != "Point":
                continue
            lon, lat = g["coordinates"][:2]
            if not (math.isfinite(lon) and math.isfinite(lat)):
                continue            # a NaN coordinate sorts first in argmin
            xs.append(lon * self.kx); ys.append(lat * self.ky); meta.append(f.get("properties") or {})
        self.xs, self.ys, self.meta = np.array(xs), np.array(ys), meta
        self._tree = None
        if meta:
            # One tree of the sites: nearest and within-radius counts for every
            # parcel in two C calls. Tarrant took eighteen minutes in the
            # chunked numpy search below, which stays as the fallback.
            try:
                import shapely
                from shapely import STRtree
                self._tree = STRtree(np.asarray(shapely.points(self.xs, self.ys)))   # an array of points, as built
            except ImportError:
                self._tree = None

    def query(self, lons: list, lats: list, far: float, count_within: float | None = None,
              chunk: int = 2048) -> list:
        """[(metres, props, count_within_radius) or None] per point."""
        np = self.np
        out = []
        if not len(self.meta):
            return [None] * len(lons)
        px_all = np.array(lons) * self.kx; py_all = np.array(lats) * self.ky
        if self._tree is not None and len(lons):
            import shapely
            pts = shapely.points(px_all, py_all)
            idx, dist = self._tree.query_nearest(pts, max_distance=far, return_distance=True, all_matches=False)
            cnt = np.zeros(len(lons), dtype=int)
            if count_within:
                pi, _ = self._tree.query(pts, predicate="dwithin", distance=count_within)
                if len(pi):
                    cnt = np.bincount(pi, minlength=len(lons))
            out: list = [(None, None, int(c)) for c in cnt]
            for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
                out[a] = (float(d), self.meta[b], int(cnt[a]))
            return out
        for s in range(0, len(lons), chunk):
            px = px_all[s:s + chunk][:, None]; py = py_all[s:s + chunk][:, None]
            d = np.hypot(px - self.xs, py - self.ys)
            j = d.argmin(axis=1)
            dm = d[np.arange(d.shape[0]), j]
            cnt = (d <= count_within).sum(axis=1) if count_within else None
            for k in range(d.shape[0]):
                if dm[k] <= far:
                    out.append((float(dm[k]), self.meta[int(j[k])], int(cnt[k]) if cnt is not None else 0))
                else:
                    out.append((None, None, int(cnt[k]) if cnt is not None else 0))
        return out


def stamp(path: str, sites: list, rights: list, enforce: list | None = None, dry: bool = False) -> dict:
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = (sum(lats) / len(lats)) if lats else 31.0
    # Only the points that can possibly be within each cap: the layers are
    # statewide (19,405 tank facilities, 15,787 diversion points) and a full
    # distance matrix against every one of them took 160 s on a 100,000-parcel
    # county. A point outside the county box padded by the cap cannot be the
    # nearest within it, so the box filter changes nothing but the time.
    xmin, xmax = min(lons), max(lons)
    ymin, ymax = min(lats), max(lats)
    kx = 111320.0 * math.cos(math.radians(lat0))

    def near(feats: list, cap_m: float) -> list:
        px, py = cap_m / kx, cap_m / 110540.0
        out = []
        for f in feats:
            c = (f.get("geometry") or {}).get("coordinates") or (None, None)
            if c[0] is not None and xmin - px <= c[0] <= xmax + px and ymin - py <= c[1] <= ymax + py:
                out.append(f)
        return out

    env = near([f for f in sites if (f.get("properties") or {}).get("KIND") in ENV_KINDS], ENV_FAR_M)
    pst = near([f for f in sites if (f.get("properties") or {}).get("KIND") == "pst"], PST_FAR_M)
    outf = near([f for f in sites if (f.get("properties") or {}).get("KIND") == "outfall"], OUTFALL_FAR_M)
    q_env = Points(env, lat0).query(lons, lats, ENV_FAR_M, NEAR_M)
    q_pst = Points(pst, lat0).query(lons, lats, PST_FAR_M)
    q_out = Points(outf, lat0).query(lons, lats, OUTFALL_FAR_M)
    q_wr = Points(near(rights, WR_FAR_M), lat0).query(lons, lats, WR_FAR_M)
    enf = near(enforce or [], ENFORCE_FAR_M)
    q_enf = Points(enf, lat0).query(lons, lats, ENFORCE_FAR_M, NEAR_M)
    n_env = n_near = n_out = n_enf = 0
    for rec, e, p, o, w, f in zip(recs, q_env, q_pst, q_out, q_wr, q_enf):
        for k in FIELDS:
            rec.pop(k, None)
        rec["parcel.env_checked_m"] = ENV_FAR_M
        if enforce is not None:
            rec["parcel.enforce_checked_m"] = ENFORCE_FAR_M
        if e and e[0] is not None:
            rec["parcel.env_site_m"] = round(e[0], 1)
            rec["parcel.env_site_kind"] = e[1].get("KIND")
            if e[1].get("NAME"):
                rec["parcel.env_site_name"] = e[1]["NAME"]
            n_env += 1
        if e and e[2]:
            rec["parcel.env_sites_1km"] = e[2]
            n_near += 1
        if p and p[0] is not None:
            rec["parcel.pst_m"] = round(p[0], 1)
        if o and o[0] is not None:
            rec["parcel.outfall_m"] = round(o[0], 1)
            if o[1].get("NAME"):
                rec["parcel.outfall_permittee"] = o[1]["NAME"]
            n_out += 1
        if w and w[0] is not None:
            rec["parcel.water_right_m"] = round(w[0], 1)
            if w[1].get("NAME"):
                rec["parcel.water_right_id"] = w[1]["NAME"]
        if f and f[0] is not None:
            rec["parcel.enforce_m"] = round(f[0], 1)
            fp = f[1]
            rec["parcel.enforce_name"] = fp.get("NAME") or "unnamed facility"
            for prop, field in (("FORMAL_ACTIONS", "parcel.enforce_actions"),
                                ("PENALTY_COUNT", "parcel.enforce_penalties"),
                                ("PENALTIES_USD", "parcel.enforce_penalty_usd"),
                                ("QTRS_IN_NC", "parcel.enforce_qtrs_nc"),
                                ("LAST_FORMAL_ACTION", "parcel.enforce_last")):
                if fp.get(prop) is not None:
                    rec[field] = fp[prop]
            n_enf += 1
        if f and f[2]:
            rec["parcel.enforce_1km"] = f[2]
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    return {"parcels": len(recs), "env": n_env, "near": n_near, "outfall": n_out,
            "enforce": n_enf, "sites": len(env), "pst": len(pst), "outfalls": len(outf)}


_OWN_FIELDS = tuple(sorted(FIELDS))
_LITE_FIELDS = ("location.lon", "location.lat") + _OWN_FIELDS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--resume", action="store_true",
                    help="skip counties already carrying parcel.env_checked_m — for continuing an "
                         "interrupted run, NOT for re-running after a change to this pass")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = cadio.county_paths(a.cad_dir, a.county)
    if a.resume:
        before = len(paths)
        # BOTH markers: env_checked_m predates the enforcement layer and every
        # county already carries it, so keying on it alone skipped all 253.
        paths = [p for p in paths
                 if not cadio.carries_all(p, ("parcel.env_checked_m", "parcel.enforce_checked_m"))]
        print(f"--resume: {before - len(paths)} of {before} counties already stamped, "
              f"{len(paths)} to do", flush=True)
    sites, rights = _load("tceq_sites"), _load("tceq_water_rights")
    enforce = _load("enforcement", "build_enforcement.py")
    for p in paths:
        t0 = time.time()
        try:
            r = stamp(p, sites, rights, enforce, dry=a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}")
            continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}")
            continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  listed site within 10 km {r['env']:9,d}  "
              f"within 1 km {r['near']:7,d}  outfall within 10 km {r['outfall']:9,d}  "
              f"enforcement within 5 km {r['enforce']:9,d}  ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()

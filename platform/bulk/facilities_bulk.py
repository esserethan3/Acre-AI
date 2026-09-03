#!/usr/bin/env python3
"""
facilities_bulk — rail, airport and military distance and membership per parcel.

    python3 platform/bulk/facilities_bulk.py --county Wise
    python3 platform/bulk/facilities_bulk.py --all

Reads the layers build_facilities.py wrote and stamps, per parcel:

    parcel.rail_m           metres to the nearest ACTIVE rail line (main, branch,
                            industrial lead, siding, yard); absent past FAR_M
    parcel.rail_class       "main line", "branch line", "industrial lead", ...
    parcel.rail_owner       owning railroad reporting mark, e.g. "UP", "BNSF"
    parcel.rail_line        subdivision name where the layer carries one
    parcel.airport_m        metres to the nearest public-use airport
    parcel.airport_name     its name
    parcel.airport_faa      its FAA identifier
    parcel.airport_customs  True where it is a customs port of entry
    parcel.in_military      installation name, or "NONE" (checked, not inside)
    parcel.in_airport       airport name when the parcel is on airport property

Distances are straight-line, flat-earth metres from the parcel centroid — the
same numpy segment search highway_bulk uses. Rail distance is NOT rail service:
a spur needs a switch, a siding agreement and the railroad's consent, and the
popup says so wherever the number appears.
"""
from __future__ import annotations
import argparse, glob, json, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import county_bbox                                # noqa: E402
from highway_bulk import Index                                     # noqa: E402
from landoverlay import Overlays                                   # noqa: E402

FACILITIES = os.path.join(ROOT, "data", "facilities")
FAR_M = 40000.0            # 25 miles: past that "no rail" is the honest answer
AIRPORT_FAR_M = 25000.0    # ~15 miles; an airport further off is not a site fact, and
                           # every stamped field costs its key on 12M records
ACTIVE_NET = ("M", "O", "I", "S", "Y")


def _load(name: str) -> list:
    p = os.path.join(FACILITIES, f"{name}.geojson")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run build_facilities.py first")
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("features", [])


def rail_segments(feats: list, bb: tuple, pad_deg: float) -> list:
    """[(NET, 'OWNER|SUBDIV|CLASS', path), ...] for active lines touching the padded box."""
    xmin, ymin, xmax, ymax = bb[0] - pad_deg, bb[1] - pad_deg, bb[2] + pad_deg, bb[3] + pad_deg
    out = []
    for f in feats:
        p = f.get("properties") or {}
        if p.get("NET") not in ACTIVE_NET:
            continue
        b = f.get("bbox")
        if b and (b[2] < xmin or b[0] > xmax or b[3] < ymin or b[1] > ymax):
            continue
        g = f.get("geometry") or {}
        paths = ([g["coordinates"]] if g.get("type") == "LineString"
                 else g.get("coordinates", []) if g.get("type") == "MultiLineString" else [])
        tag = f"{p.get('OWNER') or ''}|{p.get('SUBDIV') or ''}|{p.get('CLASS') or ''}"
        for path in paths:
            if len(path) >= 2:
                out.append((p.get("NET") or "", tag, path))
    return out


class Points:
    """Nearest of a few hundred points, vectorised."""

    def __init__(self, feats: list, lat0: float):
        import numpy as np
        self.np = np
        kx = 111320.0 * math.cos(math.radians(lat0))
        ky = 110540.0
        self.kx, self.ky = kx, ky
        xs, ys, meta = [], [], []
        for f in feats:
            g = f.get("geometry") or {}
            if g.get("type") != "Point":
                continue
            lon, lat = g["coordinates"][:2]
            xs.append(lon * kx); ys.append(lat * ky); meta.append(f.get("properties") or {})
        self.xs, self.ys, self.meta = np.array(xs), np.array(ys), meta

    def nearest_many(self, lons: list, lats: list, chunk: int = 4096) -> list:
        np = self.np
        out = []
        if not len(self.meta):
            return [None] * len(lons)
        px_all = np.array(lons) * self.kx; py_all = np.array(lats) * self.ky
        for s in range(0, len(lons), chunk):
            px = px_all[s:s + chunk][:, None]; py = py_all[s:s + chunk][:, None]
            d = np.hypot(px - self.xs, py - self.ys)
            j = d.argmin(axis=1)
            dm = d[np.arange(d.shape[0]), j]
            for k in range(d.shape[0]):
                out.append((float(dm[k]), self.meta[int(j[k])]) if dm[k] <= AIRPORT_FAR_M else None)
        return out


def stamp(path: str, rail: list, airports: list, ov: Overlays, dry: bool = False) -> dict:
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = (sum(lats) / len(lats)) if lats else 31.0
    bb = county_bbox(data)
    segs = rail_segments(rail, bb, FAR_M / 100000.0)
    idx = Index(segs, lat0)
    hits = idx.nearest_many(lons, lats)
    apts = Points(airports, lat0).nearest_many(lons, lats)
    layers = set(ov.layer_names())
    n_rail = n_mil = n_apt = 0
    rail_vals = []
    for rec, hit, apt in zip(recs, hits, apts):
        for k in ("parcel.rail_m", "parcel.rail_class", "parcel.rail_owner", "parcel.rail_line",
                  "parcel.airport_m", "parcel.airport_name", "parcel.airport_faa",
                  "parcel.airport_customs", "parcel.in_airport"):
            rec.pop(k, None)
        if hit is not None:
            d, _net, tag = hit
            owner, subdiv, cls = (tag.split("|") + ["", "", ""])[:3]
            rec["parcel.rail_m"] = round(d, 1)
            rec["parcel.rail_class"] = cls or None
            rec["parcel.rail_owner"] = owner or None
            if subdiv:
                rec["parcel.rail_line"] = subdiv
            n_rail += 1
            rail_vals.append(d)
        if apt is not None:
            d, p = apt
            rec["parcel.airport_m"] = round(d, 1)
            rec["parcel.airport_name"] = p.get("NAME")
            if p.get("FAA"):
                rec["parcel.airport_faa"] = p["FAA"]
            if p.get("CUSTOMS"):
                rec["parcel.airport_customs"] = True
            n_apt += 1
        lon, lat = rec["location.lon"], rec["location.lat"]
        if "military" in layers:
            names = [h.get("NAME") for h in ov.hits(lat, lon, "military") if h.get("NAME")]
            rec["parcel.in_military"] = names[0] if names else "NONE"
            if names:
                n_mil += 1
        if "airport_boundaries" in layers:
            names = [h.get("NAME") for h in ov.hits(lat, lon, "airport_boundaries") if h.get("NAME")]
            if names:
                rec["parcel.in_airport"] = names[0]
    for rec in recs:
        for k in ("parcel.rail_class", "parcel.rail_owner"):
            if k in rec and rec[k] is None:
                del rec[k]
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    rail_vals.sort()
    return {"parcels": len(recs), "rail": n_rail, "segments": len(segs),
            "rail_median_m": rail_vals[len(rail_vals) // 2] if rail_vals else None,
            "airports": n_apt, "military": n_mil}


_OWN_FIELDS = ('parcel.airport_customs', 'parcel.airport_faa', 'parcel.airport_m', 'parcel.airport_name', 'parcel.in_airport', 'parcel.in_military', 'parcel.rail_class', 'parcel.rail_line', 'parcel.rail_m', 'parcel.rail_owner')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.airport_customs', 'parcel.airport_faa', 'parcel.airport_m', 'parcel.airport_name', 'parcel.in_airport', 'parcel.in_military', 'parcel.rail_class', 'parcel.rail_line', 'parcel.rail_m', 'parcel.rail_owner')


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
    rail, airports, ov = _load("rail"), _load("airports"), Overlays()
    for p in paths:
        t0 = time.time()
        try:
            r = stamp(p, rail, airports, ov, dry=a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}")
            continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}")
            continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  rail within 25 mi {r['rail']:9,d} "
              f"({r['segments']:,} segs, median {r['rail_median_m'] or 0:7,.0f} m)  airport {r['airports']:9,d}  "
              f"on a base {r['military']:5,d}  ({time.time()-t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()

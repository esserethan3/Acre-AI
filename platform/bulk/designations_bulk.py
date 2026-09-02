#!/usr/bin/env python3
"""
designations_bulk — federal designations drawn over the parcel: what a
place-based incentive or a permitting regime says about this ground.
    python3 platform/bulk/designations_bulk.py --county Wise
    python3 platform/bulk/designations_bulk.py --all
Reads the overlays build_incentives.py and build_air_quality.py wrote and
stamps, per parcel:
    parcel.opportunity_zone   "rural" or "urban" inside a designated Opportunity
                              Zone tract (HUD's Rural flag), "NONE" once checked
                              and outside — so an unstamped parcel reads as
                              "not checked", never as "not designated"
    parcel.nonattainment      "Dallas-Fort Worth — 8-hour ozone (2015 NAAQS), Serious"
                              inside an EPA nonattainment area (the worst
                              classification where several overlap), "NONE"
                              once checked and outside
    parcel.electric_utility   who serves the meter (HIFLD retail service
                              territories) — "Oncor Electric Delivery Company LLC",
                              or "Oncor ... / CoServ ..." where Texas has
                              dual-certificated the ground; "NONE" once checked
    parcel.electric_utility_type  cooperative / municipal / investor owned
Point-in-polygon tests against the designated boundaries, not a tract-id or
county-name join: the Opportunity Zone designation is on 2010 tracts, the
growth pass stamps 2020 tracts, and a split tract has a new number. An
Opportunity Zone is a capital-gains deferral for a qualified fund — an
equity-cost fact, not a grant. Nonattainment is offsets and LAER for a NEW
MAJOR SOURCE under nonattainment NSR — a permitting cost that depends on the
project's own emissions, not a prohibition. The popup says both.
"""
from __future__ import annotations
import argparse, glob, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402


class PolyIndex:
    """Every parcel against every polygon of one overlay in a few numpy passes.

    landoverlay's per-point ring walk is fine for city limits; a retail
    electric territory is one polygon with a hundred thousand vertices, and
    walking it once per parcel made Wise County 85 seconds and Harris an
    afternoon. Here each polygon is prepared once and asked about all the
    points inside its box at once (shapely.contains_xy), the way the flood
    pass does — same polygons, same answer, seconds."""

    def __init__(self, ov: Overlays, layer: str):
        import json, numpy as np
        from shapely import prepare
        from shapely.geometry import shape
        self.np = np
        self.items = []
        with open(os.path.join(ROOT, "data", "overlays", f"{layer}.geojson"), encoding="utf-8") as fh:
            feats = json.load(fh).get("features", [])
        for f in feats:
            g = f.get("geometry")
            if not g:
                continue
            geom = shape(g)
            if geom.is_empty:
                continue
            prepare(geom)
            self.items.append((geom.bounds, geom, f.get("properties") or {}))

    def hits_many(self, lons: list, lats: list) -> list:
        """[[props, ...] per point] — every polygon containing the point."""
        from shapely import contains_xy
        np = self.np
        xs, ys = np.asarray(lons, dtype=float), np.asarray(lats, dtype=float)
        out = [[] for _ in lons]
        for (x0, y0, x1, y1), geom, props in self.items:
            cand = np.nonzero((xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1))[0]
            if not len(cand):
                continue
            inside = contains_xy(geom, xs[cand], ys[cand])
            for i in cand[inside]:
                out[int(i)].append(props)
        return out

LAYER = "opportunity_zones"
AIR = "nonattainment"
ELECTRIC = "electric_territories"
FIELDS = ("parcel.opportunity_zone", "parcel.nonattainment", "parcel.electric_utility",
          "parcel.electric_utility_type")
SEVERITY = {"marginal": 1, "moderate": 2, "serious": 3, "severe": 4, "extreme": 5}


def designation(hits: list) -> str:
    """HUD's Rural flag -> the label the popup and the engine use."""
    for h in hits:
        if h.get("GEOID"):
            return "rural" if str(h.get("RURAL") or "").upper().startswith("Y") else "urban"
    return "NONE"


def nonattainment(hits: list) -> str:
    """The worst-classified area over the point, as one sentence fragment."""
    best = None
    for h in hits:
        if not h.get("AREA"):
            continue
        c = str(h.get("CLASS") or "").strip().lower()
        sev = max((v for k, v in SEVERITY.items() if c.startswith(k)), default=0)
        if best is None or sev > best[0]:
            best = (sev, h)
    if best is None:
        return "NONE"
    h = best[1]
    cls = f", {h['CLASS']}" if h.get("CLASS") else ""
    part = " (part of the county)" if h.get("PART") else ""
    return f"{h['AREA']} — {h.get('POLLUTANT') or 'nonattainment'} ({h.get('STANDARD') or 'NAAQS'}){cls}{part}"


def utility(hits: list) -> tuple[str, str | None]:
    """(names, type) for the territories over the point — both names where two
    are certificated, the type of the first; "NONE" when none."""
    names, kinds = [], []
    for h in hits:
        n = h.get("NAME")
        if n and n not in names:
            names.append(n); kinds.append(h.get("TYPE"))
    if not names:
        return "NONE", None
    return " / ".join(names[:2]), next((k for k in kinds if k), None)


def run(path: str, ov: Overlays, dry: bool = False, idx: dict | None = None) -> dict:
    data, st = cadio.read(path)
    layers = set(ov.layer_names())
    idx = idx if idx is not None else {}
    for layer in (LAYER, AIR, ELECTRIC):
        if layer in layers and layer not in idx:
            idx[layer] = PolyIndex(ov, layer)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    oz_hits = idx[LAYER].hits_many(lons, lats)
    air_hits = idx[AIR].hits_many(lons, lats) if AIR in layers else None
    el_hits = idx[ELECTRIC].hits_many(lons, lats) if ELECTRIC in layers else None
    n = inside = rural = air = served = 0
    for i, rec in enumerate(recs):
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        d = designation(oz_hits[i])
        rec["parcel.opportunity_zone"] = d
        if d != "NONE":
            inside += 1
            rural += d == "rural"
        if air_hits is not None:
            a = nonattainment(air_hits[i])
            rec["parcel.nonattainment"] = a
            air += a != "NONE"
        if el_hits is not None:
            u, kind = utility(el_hits[i])
            rec["parcel.electric_utility"] = u
            if kind:
                rec["parcel.electric_utility_type"] = kind
            served += u != "NONE"
    if not dry:
        cadio.write(path, data, st)
    return {"parcels": n, "opportunity_zone": inside, "rural": rural,
            "nonattainment": air if AIR in layers else None,
            "electric": served if ELECTRIC in layers else None}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    ov = Overlays()
    if LAYER not in ov.layer_names():
        raise SystemExit(f"data/overlays/{LAYER}.geojson missing — run build_incentives.py first")
    if AIR not in ov.layer_names():
        print(f"  !! data/overlays/{AIR}.geojson missing — run build_air_quality.py; "
              f"nonattainment stays UNSTAMPED (not 'NONE') on this run", flush=True)
    if ELECTRIC not in ov.layer_names():
        print(f"  !! data/overlays/{ELECTRIC}.geojson missing — run build_electric.py; "
              f"the electric utility stays UNSTAMPED on this run", flush=True)
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    idx: dict = {}                       # one prepared index per layer, shared across counties
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, ov, a.dry_run, idx)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        air = f"nonattainment {r['nonattainment']:8,d}" if r["nonattainment"] is not None else "nonattainment unread"
        el = f"electric utility {r['electric']:8,d}" if r["electric"] is not None else "electric utility unread"
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  opportunity zone {r['opportunity_zone']:8,d} "
              f"({r['rural']:,d} rural)  {air}  {el}  ({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

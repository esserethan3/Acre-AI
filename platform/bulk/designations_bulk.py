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
    parcel.electric_utility   whose retail territory HIFLD's map draws here, two
                              at most, a town's own utility first — "Oncor
                              Electric Delivery Company LLC", or "Oncor ... /
                              CoServ ..." where it draws both over the county;
                              "NONE" once checked. Who may serve the tract is
                              read from it, the county and the town
                              (elecprovider.who)
    parcel.electric_utility_type  cooperative / municipal / investor owned, by the
                              State's directories where they hold the name
Point-in-polygon tests against the designated boundaries, not a tract-id or
county-name join: the Opportunity Zone designation is on 2010 tracts, the
growth pass stamps 2020 tracts, and a split tract has a new number. An
Opportunity Zone is a capital-gains deferral for a qualified fund — an
equity-cost fact, not a grant. Nonattainment is offsets and LAER for a NEW
MAJOR SOURCE under nonattainment NSR — a permitting cost that depends on the
project's own emissions, not a prohibition. The popup says both.
"""
from __future__ import annotations
import argparse, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from landoverlay import Overlays                                   # noqa: E402
sys.path.append(os.path.join(ROOT, "platform", "etl"))
import elecprovider                                                # noqa: E402
from polytree import PolyTree                                     # noqa: E402


LAYER = "opportunity_zones"
AIR = "nonattainment"
ELECTRIC = "electric_territories"
PROTECTED = "protected_areas"
PROTECTED_NEAR_M = 1000.0   # a park or refuge within a kilometre is a fact about the neighbourhood
AMENITY_MIN_ACRES = 20.0    # ... if it is a park, not a half-acre playground
GCD, AQUIFERS, EDWARDS, PGMA, LCRA = "gcd", "aquifers", "edwards_zones", "pgma", "lcra_wqz"
HABITAT = "critical_habitat"
FIELDS = ("parcel.opportunity_zone", "parcel.nonattainment", "parcel.electric_utility",
          "parcel.electric_utility_type", "parcel.protected_area", "parcel.protected_area_kind",
          "parcel.protected_area_type", "parcel.protected_area_m",
          "parcel.gcd", "parcel.major_aquifer", "parcel.edwards_zone", "parcel.pgma", "parcel.lcra_wqz",
          "parcel.critical_habitat")
# which hit wins where PAD-US polygons overlap: the ground's ownership first
KIND_RANK = {"fee": 0, "easement": 1, "designation": 2, "proclamation": 3, "marine": 4, "other": 5}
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
    """(names, type) for the territories over the point — two at most, a town's own utility first, since the map draws
    it by a line of its own and the others over whole counties; the type of the first; "NONE" when none. (Who may
    serve the place, out of every paper on file, is elecprovider.who.)"""
    named = {h["NAME"]: h.get("TYPE") for h in hits if h.get("NAME")}
    held = sorted(named, key=lambda n: not elecprovider.drawn(n))
    if not held:
        return "NONE", None
    return " / ".join(held[:2]), next((k for n in held if (k := elecprovider.kind(n) or named[n])), None)


def protected(hits: list) -> tuple | None:
    """(name, kind, type) of the protected area the point is in — the fee
    parcel over an easement over a designation over a proclamation."""
    best = None
    for h in hits:
        kind = str(h.get("CATEGORY") or "other").lower()
        rank = KIND_RANK.get(kind, 9)
        if best is None or rank < best[0]:
            best = (rank, h)
    if best is None:
        return None
    h = best[1]
    return (h.get("NAME") or h.get("MANAGER") or "unnamed", str(h.get("CATEGORY") or "other").lower(),
            h.get("DESIGNATION") or None)


class NearTree:
    """Distance from each point to the nearest of a set of polygons' edges,
    within a cutoff — the CityIndex idea, for the public land next door."""

    def __init__(self, feats: list, lat0: float):
        import math, numpy as np, shapely
        from shapely import STRtree
        from shapely.affinity import scale
        from shapely.geometry import shape
        self.np, self.sh = np, shapely
        self.kx = 111320.0 * math.cos(math.radians(lat0)); self.ky = 110540.0
        self.props, geoms = [], []
        for f in feats:
            try:
                g = shape(f["geometry"])
            except Exception:
                continue
            if g.is_empty:
                continue
            geoms.append(scale(g, xfact=self.kx, yfact=self.ky, origin=(0, 0))); self.props.append(f.get("properties") or {})
        self.tree = STRtree(geoms) if geoms else None

    def nearest_many(self, lons, lats, far_m: float) -> list:
        np, sh = self.np, self.sh
        out: list = [None] * len(lons)
        if self.tree is None or not len(lons):
            return out
        pts = sh.points(np.asarray(lons, dtype=float) * self.kx, np.asarray(lats, dtype=float) * self.ky)
        idx, dist = self.tree.query_nearest(pts, max_distance=far_m, return_distance=True, all_matches=False)
        for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
            out[a] = (float(d), self.props[b])
        return out


def is_amenity(props: dict) -> bool:
    """Public land worth naming as the neighbour: fee or designation, twenty
    acres or more. Inside-stamps take every category and size; this is only
    for the park next door."""
    try:
        acres = float(props.get("ACRES") or 0)
    except (TypeError, ValueError):
        acres = 0.0
    return (str(props.get("CATEGORY") or "").lower() in ("fee", "designation")
            and acres >= AMENITY_MIN_ACRES)


def groundwater(gcd_hits: list, aq_hits: list, ed_hits: list, pgma_hits: list, lcra_hits: list | tuple = ()) -> dict:
    """The stamps for the water under the parcel: the district that permits
    wells ("NONE" once checked — rule of capture, no district), the major
    aquifer(s), the TCEQ Edwards zone and the PGMA where the parcel sits."""
    out = {}
    names = sorted({str(h.get("SHORTNAM") or h.get("NAME") or "").strip() for h in gcd_hits} - {""})
    out["parcel.gcd"] = " / ".join(names) if names else "NONE"
    aq = sorted({str(h.get("AQ_NAME") or "").strip().title() for h in aq_hits} - {""})
    out["parcel.major_aquifer"] = " / ".join(aq) if aq else "NONE"
    # Every zone and PGMA the point is in, never the alphabetically first of them: TCEQ's
    # Edwards zones do not overlap in the source, but a layer simplified at 60 m made 186
    # centroids fall in two at once (measured 2026-09-23, precision_audit.py), and picking
    # one silently hid the conflict. Two names on the stamp is the honest answer.
    ed = sorted({str(h.get("TYPE") or "").strip() for h in ed_hits} - {""})
    if ed:
        out["parcel.edwards_zone"] = " / ".join(ed)
    pg = sorted({str(h.get("PGMA_SHORT") or h.get("PGMA_NAME") or "").strip() for h in pgma_hits} - {""})
    if pg:
        out["parcel.pgma"] = " / ".join(pg)
    if lcra_hits:
        out["parcel.lcra_wqz"] = True
    return out


def habitat(hits: list) -> str | None:
    """'Fountain darter (final) / Texas hornshell (proposed)' for the critical
    habitat over the point, final before proposed; None outside every unit."""
    seen = []
    for h in sorted(hits, key=lambda h: (0 if h.get("STATUS") == "final" else 1, str(h.get("SPECIES") or ""))):
        tag = f"{h.get('SPECIES') or 'unnamed species'} ({h.get('STATUS') or 'final'})"
        if tag not in seen:
            seen.append(tag)
    return " / ".join(seen) if seen else None


def run(path: str, ov: Overlays, dry: bool = False, idx: dict | None = None) -> dict:
    # Streamed, not loaded: the pass reads centroids only, and Bexar loaded
    # whole is eight gigabytes — its designations pass died there, alone.
    data, st = cadio.read_lite(path, ("location.lon", "location.lat"))
    layers = set(ov.layer_names())
    idx = idx if idx is not None else {}
    for layer in (LAYER, AIR, ELECTRIC, PROTECTED, GCD, AQUIFERS, EDWARDS, PGMA, LCRA, HABITAT):
        if layer in layers and layer not in idx:
            idx[layer] = PolyTree(ov._layer(layer)["features"])     # the shared bulk tree lookup
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    pr_hits = idx[PROTECTED].all_many(lons, lats) if PROTECTED in layers else None
    hab_hits = idx[HABITAT].all_many(lons, lats) if HABITAT in layers else None
    water = None
    if GCD in layers and AQUIFERS in layers:
        gw = [idx[L].all_many(lons, lats) if L in layers else [[] for _ in recs] for L in (GCD, AQUIFERS, EDWARDS, PGMA, LCRA)]
        water = [groundwater(*hits) for hits in zip(*gw)]
    pr_near = None
    if PROTECTED in layers and recs:
        # the public land next door: fee and designation polygons only (an
        # easement on a neighbour's ranch is not an amenity), within the county
        # box padded by the cutoff
        pad = PROTECTED_NEAR_M / 100000.0
        bb = (min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad)
        near_feats = [f for f in ov._layer(PROTECTED)["features"]
                      if is_amenity(f.get("properties") or {})
                      and f.get("bbox") and not (f["bbox"][2] < bb[0] or f["bbox"][0] > bb[2] or f["bbox"][3] < bb[1] or f["bbox"][1] > bb[3])]
        pr_near = NearTree(near_feats, sum(lats) / len(lats)).nearest_many(lons, lats, PROTECTED_NEAR_M)
    oz_hits = idx[LAYER].all_many(lons, lats)
    air_hits = idx[AIR].all_many(lons, lats) if AIR in layers else None
    el_hits = idx[ELECTRIC].all_many(lons, lats) if ELECTRIC in layers else None
    n = inside = rural = air = served = prot = near = habitat_n = 0
    for i, rec in enumerate(recs):
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        if water is not None:
            rec.update(water[i])
        if hab_hits is not None:
            hb = habitat(hab_hits[i])
            if hb:
                rec["parcel.critical_habitat"] = hb
                habitat_n += 1
        if pr_hits is not None:
            pa = protected(pr_hits[i])
            if pa:
                rec["parcel.protected_area"], rec["parcel.protected_area_kind"] = pa[0], pa[1]
                if pa[2]:
                    rec["parcel.protected_area_type"] = pa[2]
                prot += 1
            elif pr_near is not None and pr_near[i] is not None:
                d, ph = pr_near[i]
                rec["parcel.protected_area_m"] = round(d, 1)
                rec["parcel.protected_area"] = ph.get("NAME") or ph.get("MANAGER") or "unnamed"
                if ph.get("DESIGNATION"):
                    rec["parcel.protected_area_type"] = ph["DESIGNATION"]
                near += 1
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
        cadio.stamp(path, data, st, drop=FIELDS)      # the light records carry the stamps; every record loses the old ones first
    return {"parcels": n, "opportunity_zone": inside, "rural": rural,
            "nonattainment": air if AIR in layers else None,
            "electric": served if ELECTRIC in layers else None,
            "protected": (prot, near) if PROTECTED in layers else None,
            "habitat": habitat_n if HABITAT in layers else None}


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
    if PROTECTED not in ov.layer_names():
        print(f"  !! data/overlays/{PROTECTED}.geojson missing — run build_protected.py; "
              f"protected land stays UNSTAMPED on this run", flush=True)
    if ELECTRIC not in ov.layer_names():
        print(f"  !! data/overlays/{ELECTRIC}.geojson missing — run build_electric.py; "
              f"the electric utility stays UNSTAMPED on this run", flush=True)
    paths = cadio.county_paths(a.cad_dir, a.county)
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
        pr = (f"protected land: inside {r['protected'][0]:,d}, within 1 km {r['protected'][1]:,d}"
              if r["protected"] is not None else "protected land unread")
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  opportunity zone {r['opportunity_zone']:8,d} "
              f"({r['rural']:,d} rural)  {air}  {el}  {pr}  critical habitat {r['habitat'] if r['habitat'] is not None else 'unread'}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

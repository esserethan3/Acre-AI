#!/usr/bin/env python3
"""
rrc_wells_bulk — oil & gas wells on and around each lead, from the RRC.

    python3 platform/bulk/rrc_wells_bulk.py --county Atascosa --leads

    parcel.wells_checked_m  400 m on every parcel the pass measured, so an
                            absent distance reads "no well within 400 m" rather
                            than "never looked"
    parcel.nearest_well_m   metres to the nearest RRC well of any status
    parcel.nearest_well_status  that well's RRC status text — a plugged well and
                            a producing one are not the same fact about a tract
    parcel.wells_on_site    COUNT of wells inside the parcel boundary, and only
                            where a boundary is held; a centroid cannot answer
                            "on this parcel" and the field is left absent
    parcel.wells_live_on_site  how many of those are producing
    parcel.nearest_live_well_m  metres to the nearest PRODUCING well, measured
                            at pooled-unit scale rather than parcel scale
    parcel.live_well_checked_m  1,600 m, the unit-scale radius that was searched
    parcel.orphan_well_near  True when an orphan well is within 400 m — a
                            liability question of its own, never a lease answer

WHY. Texas splits the surface estate from the mineral estate, and a producing
well is the most visible consequence: a pad, a tank battery, an access road and
a lease road easement the surface owner did not choose and usually cannot move.
The engine already carries mineral_lease_active and prices it; nothing had ever
supplied it in bulk.

WHERE FROM. The RRC's own public map service, queried by county bbox and paged —
not the "data sets available for download" page, which serves this as EBCDIC
mainframe records (30 of its links) against 2 in CSV. A spatial query answers
the question actually being asked, which is "is there a well on THIS parcel",
and a statewide fixed-width dump does not.

WHAT IT IS NOT. A well location is not a minerals answer. Whether the mineral
estate under a parcel was severed, and to whom, is a deed-records question that
no RRC layer answers. So this can say "there is a producing well on it", which
is real and worth knowing before a drive out, and it can never say the minerals
are intact. Same asymmetry as road frontage: it adds doubt, it does not clear
title.

STATUS MATTERS, so it is kept. A plugged oil well and a producing one are not
the same fact about a parcel: in a 1,000-well Atascosa sample, 417 were Oil Well
and 325 Plugged Oil Well. Plugged wells still leave a pad and a road, but they
carry no active operator traffic and no royalty stream — and an ORPHAN well is a
liability question of its own, so it is counted separately.
"""

from __future__ import annotations
import argparse, json, math, os, sys, time, urllib.parse, urllib.request, ssl

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402

from landingest import _inside_any, outline_rings                 # noqa: E402

BASE = ("https://gis.rrc.texas.gov/server/rest/services/rrc_public/"
        "RRC_Public_Viewer_Srvs/MapServer")
WELLS, ORPHANS = 1, 2
PAGE = 1000                       # the service's own maxRecordCount
CELL = 0.01                       # ~1.1 km index cell
NEAR_M = 400.0                    # beyond this a well is the neighbourhood's, not the parcel's
# The scale of a pooled drilling unit, not of a parcel. A 640-acre unit is
# ~1.6 km on a side and a 1,280-acre unit ~2.3 km; one producing well anywhere
# on it holds the lease over every tract in it.
POOL_M = 1600.0
_CA = "/root/.ccr/ca-bundle.crt"

# A well that is still capable of producing, versus one that is finished with.
# Both leave a pad; only the first brings an operator onto the land.
_LIVE = ("OIL WELL", "GAS WELL", "OIL/GAS WELL", "SHUT-IN", "INJECTION", "DISPOSAL",
         "WATER SUPPLY")


def _live(desc: str | None) -> bool:
    d = (desc or "").upper()
    if d.startswith("PLUGGED") or "CANCELED" in d or "DRY HOLE" in d:
        return False
    return any(k in d for k in _LIVE)


def _get(layer: int, params: dict, timeout: int = 60) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    url = f"{BASE}/{layer}/query?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-rrc)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def pull(layer: int, bbox: tuple, fields: str) -> list[dict]:
    """Every point in the box. orderByFields is mandatory, not tidiness: paging
    by resultOffset with no sort lets the service reorder rows between requests,
    so pages overlap and skip."""
    xmin, ymin, xmax, ymax = bbox
    out, offset = [], 0
    while True:
        d = _get(layer, {"geometry": f"{xmin},{ymin},{xmax},{ymax}",
                         "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                         "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                         "outFields": fields, "orderByFields": "OBJECTID",
                         "returnGeometry": "true", "outSR": "4326",
                         "geometryPrecision": "6", "resultOffset": offset,
                         "resultRecordCount": PAGE, "f": "json"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"RRC layer {layer} stopped answering at offset "
                             f"{offset} — aborting rather than reporting a "
                             f"count measured against half the wells")
        for f in feats:
            g = f.get("geometry") or {}
            if g.get("x") is not None:
                out.append({**(f.get("attributes") or {}),
                            "x": g["x"], "y": g["y"]})
        print(f"    {len(out):>7,}", flush=True)
        if len(feats) < PAGE:
            return out
        offset += PAGE


class WellIndex:
    """Grid of well points, same scheme as FloodIndex and RoadIndex."""

    def __init__(self, wells: list[dict], cell: float = CELL):
        self.cell = cell
        self.grid: dict = {}
        for w in wells:
            self.grid.setdefault((int(w["x"] / cell), int(w["y"] / cell)), []).append(w)

    def near(self, lon: float, lat: float, d_m: float) -> list[dict]:
        dx = d_m / (111320.0 * max(math.cos(math.radians(lat)), 0.1))
        dy = d_m / 110540.0
        hit = []
        for i in range(int((lon - dx) / self.cell), int((lon + dx) / self.cell) + 1):
            for j in range(int((lat - dy) / self.cell), int((lat + dy) / self.cell) + 1):
                for w in self.grid.get((i, j), ()):
                    if _dist_m(lon, lat, w["x"], w["y"]) <= d_m:
                        hit.append(w)
        return hit

    def inside(self, rings: list) -> list[dict]:
        """Wells within the parcel POLYGON — the only ones that are certainly
        on the land rather than near it."""
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        out = []
        for i in range(int(min(xs) / self.cell), int(max(xs) / self.cell) + 1):
            for j in range(int(min(ys) / self.cell), int(max(ys) / self.cell) + 1):
                for w in self.grid.get((i, j), ()):
                    if _inside_any(w["x"], w["y"], [rings]):
                        out.append(w)
        return out


def _dist_m(ax: float, ay: float, bx: float, by: float) -> float:
    kx = 111320.0 * math.cos(math.radians((ay + by) / 2))
    return math.hypot((bx - ax) * kx, (by - ay) * 110540.0)


def county_bbox(data: dict, pad: float = 0.02) -> tuple:
    la = [r["location.lat"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lat") is not None]
    lo = [r["location.lon"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lon") is not None]
    return (min(lo) - pad, min(la) - pad, max(lo) + pad, max(la) + pad)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--leads", action="store_true",
                    help="restrict to the county's value-screen targets")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    cad_path = os.path.join(args.cad_dir, f"{args.county}.json")
    data, _stamp = cadio.read(cad_path)

    cache = os.path.join(args.cad_dir, f".wells_{args.county}.json")
    if os.path.exists(cache):
        with open(cache) as fh:
            blob = json.load(fh)
        wells, orphans = blob["wells"], blob["orphans"]
        print(f"wells from cache: {len(wells):,} ({len(orphans):,} orphan)")
    else:
        bbox = county_bbox(data)
        print("pulling RRC well locations")
        wells = pull(WELLS, bbox, "API,GIS_SYMBOL_DESCRIPTION")
        print("pulling RRC orphan wells")
        orphans = pull(ORPHANS, bbox, "API")
        with open(cache, "w") as fh:
            json.dump({"wells": wells, "orphans": orphans}, fh)
        print(f"pulled {len(wells):,} wells, {len(orphans):,} orphan")

    idx, oidx = WellIndex(wells), WellIndex(orphans)

    scope = data
    if args.leads:
        scr = os.path.join(args.cad_dir, f"{args.county}.value_screen.json")
        if not os.path.exists(scr):
            raise SystemExit(f"--leads needs {os.path.basename(scr)}")
        with open(scr) as fh:
            apns = [t["apn"] for t in json.load(fh).get("targets", [])]
        scope = {a: data[a] for a in apns if a in data}
        print(f"leads: {len(scope):,} of {len(data):,} parcels")

    on, near, orph, n, boundaried = 0, 0, 0, 0, 0
    for rec in scope.values():
        if not isinstance(rec, dict) or rec.get("location.lon") is None:
            continue
        lon, lat = rec["location.lon"], rec["location.lat"]
        n += 1
        rings = outline_rings(rec)
        # ON the parcel is only answerable with a boundary. Without one the
        # field is left ABSENT rather than guessed from the centroid — a well
        # 300 m from a centroid may be on the parcel or on the neighbour's.
        if rings:
            boundaried += 1
            hits = idx.inside(rings)
            rec["parcel.wells_on_site"] = len(hits)
            rec["parcel.wells_live_on_site"] = sum(1 for w in hits
                                                   if _live(w.get("GIS_SYMBOL_DESCRIPTION")))
            if hits:
                on += 1
        else:
            rec.pop("parcel.wells_on_site", None)
            rec.pop("parcel.wells_live_on_site", None)
        # A MEASURED absence, recorded as one. Popping the distance fields
        # when nothing is in range left "checked, no well within 400 m" byte
        # for byte identical to "this pass never ran here" — so every parcel
        # in open country read as unexamined, and the proven, availability
        # and liability sub-scores all declined to score it. The pops below
        # are still right (a stale distance is worse than none); what was
        # missing is the record that we looked, and how far.
        rec["parcel.wells_checked_m"] = NEAR_M
        # A DEAD WELL ON THE PARCEL IS NOT A LAPSED LEASE IF A LIVE ONE IS ON
        # THE UNIT. Texas horizontal wells are drilled on pooled units of
        # 640-1,280 acres — 1.6 to 2.3 km across — and one well holds the whole
        # unit by production. Measured on Karnes: of 654 parcels carrying only
        # plugged wells, 62% have an ACTIVE well within 800 m and 89% within
        # 1,600 m. Reading those as lapsed leases would be wrong for nine in
        # ten. So the distance to the nearest LIVE well is its own field, at
        # unit scale rather than parcel scale.
        pooled = idx.near(lon, lat, POOL_M)
        alive = [w for w in pooled if _live(w.get("GIS_SYMBOL_DESCRIPTION"))]
        if alive:
            rec["parcel.nearest_live_well_m"] = round(
                min(_dist_m(lon, lat, w["x"], w["y"]) for w in alive), 1)
        else:
            rec.pop("parcel.nearest_live_well_m", None)
        rec["parcel.live_well_checked_m"] = POOL_M
        close = idx.near(lon, lat, NEAR_M)
        if close:
            near += 1
            rec["parcel.nearest_well_m"] = round(
                min(_dist_m(lon, lat, w["x"], w["y"]) for w in close), 1)
            rec["parcel.nearest_well_status"] = min(
                close, key=lambda w: _dist_m(lon, lat, w["x"], w["y"])
            ).get("GIS_SYMBOL_DESCRIPTION")
        else:
            rec.pop("parcel.nearest_well_m", None)
            rec.pop("parcel.nearest_well_status", None)
        if oidx.near(lon, lat, NEAR_M):
            rec["parcel.orphan_well_near"] = True
            orph += 1
        else:
            rec.pop("parcel.orphan_well_near", None)

    cadio.write(cad_path, data, _stamp)
    print(f"\n{args.county}: {n:,} parcels checked against {len(wells):,} wells")
    # Zero here would otherwise read as "no wells on any parcel" when it
    # actually means "no parcel had a boundary to test against".
    print(f"  a well ON the parcel (polygon)      {on:,}"
          + (f" of {boundaried:,} with a boundary" if boundaried
             else "  — NO parcel here has a boundary yet; run geom_bulk first"))
    print(f"  a well within {NEAR_M:.0f} m of the centroid  {near:,}")
    print(f"  an ORPHAN well within {NEAR_M:.0f} m       {orph:,}")
    print(f"wrote {cad_path}")


if __name__ == "__main__":
    main()

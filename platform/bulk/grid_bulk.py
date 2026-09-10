#!/usr/bin/env python3
"""
grid_bulk — how far is each parcel from the electric grid, and at what voltage?

    python3 platform/bulk/grid_bulk.py --county Pecos

For a solar or storage lease this is the number that dominates every other:
interconnection cost scales with distance to a line you can actually land on,
and a 69 kV distribution tap will not take a utility-scale project no matter how
close it is. Acreage and slope matter afterwards.

TWO LAYERS, because they answer different halves:
  * transmission lines (11,079 over Texas) carry VOLTAGE and VOLT_CLASS — the
    capacity question
  * substations (8,457 over Texas) are where you can actually interconnect

VOLTAGE IS KEPT, NOT AVERAGED. A parcel 300 m from a 69 kV line and 8 km from a
345 kV line is two different propositions depending on project size, so both
are reported rather than reduced to "nearest line".

WHAT THIS IS NOT. Proximity is not interconnection. Queue position, hosting
capacity, curtailment history and whether the substation has a spare bay are all
ERCOT questions this cannot answer — so a short distance is a NECESSARY
condition and never a sufficient one. Same asymmetry as road frontage: it can
rule a parcel out, it cannot rule one in.
"""

from __future__ import annotations
import argparse, json, math, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cadio                                                       # noqa: E402
from landscore import volts                                        # noqa: E402

from access_bulk import _seg_dist_m                                # noqa: E402

LINES = ("https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/"
         "US_Electric_Power_Transmission_Lines/FeatureServer/0/query")
SUBS = ("https://services6.arcgis.com/OO2s4OoyCZkYJ6oE/arcgis/rest/services/"
        "Substations/FeatureServer/0/query")
_CA = "/root/.ccr/ca-bundle.crt"
PAGE = 2000
CELL = 0.02
FAR_M = 40_000.0        # past this the interconnect cost dominates everything


def _get(url: str, params: dict) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-grid)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))
    return None


def pull(url: str, bbox: tuple, fields: str, geom: bool = True) -> list[dict]:
    xmin, ymin, xmax, ymax = bbox
    out, offset = [], 0
    while True:
        d = _get(url, {"geometry": f"{xmin},{ymin},{xmax},{ymax}",
                       "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                       "spatialRel": "esriSpatialRelIntersects", "where": "1=1",
                       "outFields": fields, "orderByFields": "OBJECTID",
                       "returnGeometry": str(geom).lower(), "outSR": "4326",
                       "geometryPrecision": "6", "resultOffset": offset,
                       "resultRecordCount": PAGE, "f": "json"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"grid service stopped answering at offset {offset} — "
                             f"aborting rather than measuring against half a network")
        out += feats
        if len(feats) < PAGE:
            return out
        offset += PAGE


def _volt_class(v) -> str:
    try:
        kv = float(v)
    except (TypeError, ValueError):
        return "unknown"
    if kv >= 345: return "345kV+"
    if kv >= 200: return "230kV"
    if kv >= 100: return "115-161kV"
    if kv > 0:    return "sub-100kV"
    return "unknown"


class LineIndex:
    def __init__(self, feats, cell=CELL):
        self.cell, self.grid = cell, {}
        for f in feats:
            # HIFLD writes -999999 for an unrecorded voltage. Kept raw it is a
            # number every downstream truthiness test believes.
            v = volts((f.get("attributes") or {}).get("VOLTAGE"))
            for path in (f.get("geometry") or {}).get("paths", []):
                for a, b in zip(path, path[1:]):
                    for i in range(int(min(a[0], b[0]) / cell), int(max(a[0], b[0]) / cell) + 1):
                        for j in range(int(min(a[1], b[1]) / cell), int(max(a[1], b[1]) / cell) + 1):
                            self.grid.setdefault((i, j), []).append((a, b, v))

    def nearest(self, lon, lat):
        """(metres, kV) to the closest line, and separately to the closest line
        of transmission class — a 69 kV tap next door does not substitute."""
        best = best_hv = None
        ring = 0
        while ring <= int(FAR_M / (self.cell * 100000)) + 2:
            ci, cj = int(lon / self.cell), int(lat / self.cell)
            for i in range(ci - ring, ci + ring + 1):
                for j in range(cj - ring, cj + ring + 1):
                    if ring and max(abs(i - ci), abs(j - cj)) != ring:
                        continue
                    for a, b, v in self.grid.get((i, j), ()):
                        d = _seg_dist_m(lon, lat, a[0], a[1], b[0], b[1])
                        if best is None or d < best[0]:
                            best = (d, v)
                        try:
                            if float(v) >= 100 and (best_hv is None or d < best_hv[0]):
                                best_hv = (d, v)
                        except (TypeError, ValueError):
                            pass
            if best and best[0] <= ring * self.cell * 100000:
                break
            ring += 1
        return best, best_hv


_OWN_FIELDS = ('parcel.grid_hv_kv', 'parcel.grid_hv_m', 'parcel.grid_line_class', 'parcel.grid_line_kv', 'parcel.grid_line_m', 'parcel.substation_m', 'parcel.substation_name')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.grid_hv_kv', 'parcel.grid_hv_m', 'parcel.grid_line_class', 'parcel.grid_line_kv', 'parcel.grid_line_m', 'parcel.substation_m', 'parcel.substation_name')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county", required=True)
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    args = ap.parse_args()

    path = os.path.join(args.cad_dir, f"{args.county}.json")
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, _stamp = cadio.read_lite(path, _LITE_FIELDS)
    la = [r["location.lat"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lat") is not None]
    lo = [r["location.lon"] for r in data.values()
          if isinstance(r, dict) and r.get("location.lon") is not None]
    if not la:
        raise SystemExit(f"{args.county}: no coordinates")
    bbox = (min(lo) - 0.3, min(la) - 0.3, max(lo) + 0.3, max(la) + 0.3)

    cache = os.path.join(args.cad_dir, f".grid_{args.county}.json")
    if os.path.exists(cache):
        with open(cache) as fh:
            blob = json.load(fh)
        lines, subs = blob["lines"], blob["subs"]
        print(f"grid from cache: {len(lines):,} lines, {len(subs):,} substations")
    else:
        print("pulling transmission lines")
        lines = pull(LINES, bbox, "OBJECTID,VOLTAGE,VOLT_CLASS,OWNER")
        print("pulling substations")
        subs = pull(SUBS, bbox, "OBJECTID,NAME,STATUS")
        with open(cache, "w") as fh:
            json.dump({"lines": lines, "subs": subs}, fh)
        print(f"pulled {len(lines):,} lines, {len(subs):,} substations")

    idx = LineIndex(lines)
    spts = [((f.get("geometry") or {}).get("x"), (f.get("geometry") or {}).get("y"),
             (f.get("attributes") or {}).get("NAME"))
            for f in subs if (f.get("geometry") or {}).get("x") is not None]

    def near_sub(lon, lat):
        if not spts:
            return None
        kx = 111320.0 * math.cos(math.radians(lat))
        best = min(((math.hypot((x - lon) * kx, (y - lat) * 110540.0), nm)
                    for x, y, nm in spts), key=lambda t: t[0])
        return best if best[0] <= FAR_M else None

    n = hit = 0
    memo: dict = {}
    for rec in data.values():
        if not isinstance(rec, dict) or rec.get("location.lat") is None:
            continue
        n += 1
        lon, lat = rec["location.lon"], rec["location.lat"]
        key = (round(lat / 0.003), round(lon / 0.003))
        if key not in memo:
            best, best_hv = idx.nearest(lon, lat)
            memo[key] = (best, best_hv, near_sub(lon, lat))
        best, best_hv, sub = memo[key]
        if best:
            rec["parcel.grid_line_m"] = round(best[0], 1)
            # a line whose voltage the source did not record still has a
            # distance; the field is left absent rather than filled with a
            # number that means "unknown"
            if best[1] is None:
                rec.pop("parcel.grid_line_kv", None)
            else:
                rec["parcel.grid_line_kv"] = best[1]
            rec["parcel.grid_line_class"] = _volt_class(best[1])
            hit += 1
        else:
            for k in ("parcel.grid_line_m", "parcel.grid_line_kv", "parcel.grid_line_class"):
                rec.pop(k, None)
        if best_hv:
            rec["parcel.grid_hv_m"] = round(best_hv[0], 1)
            rec["parcel.grid_hv_kv"] = best_hv[1]
        else:
            rec.pop("parcel.grid_hv_m", None); rec.pop("parcel.grid_hv_kv", None)
        if sub:
            rec["parcel.substation_m"] = round(sub[0], 1)
            rec["parcel.substation_name"] = sub[1]
        else:
            rec.pop("parcel.substation_m", None); rec.pop("parcel.substation_name", None)

    cadio.stamp(path, data, _stamp, drop=_OWN_FIELDS)
    d1 = sorted(r["parcel.grid_line_m"] for r in data.values()
                if isinstance(r, dict) and r.get("parcel.grid_line_m") is not None)
    print(f"\n{args.county}: {hit:,} of {n:,} parcels within {FAR_M/1000:.0f} km of a line "
          f"({len(memo):,} cells)")
    if d1:
        print(f"  nearest line   median {d1[len(d1)//2]:,.0f} m")
    hv = sorted(r["parcel.grid_hv_m"] for r in data.values()
                if isinstance(r, dict) and r.get("parcel.grid_hv_m") is not None)
    if hv:
        print(f"  nearest >=100kV median {hv[len(hv)//2]:,.0f} m  ({len(hv):,} parcels)")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()

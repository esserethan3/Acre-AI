#!/usr/bin/env python3
"""
highway_bulk — how far is each parcel from a state highway, and which one?

    python3 platform/bulk/highway_bulk.py --county Freestone
    python3 platform/bulk/highway_bulk.py --all

access_bulk answers "is there ANY mapped road near this parcel" for leads.
This answers the industrial-site question for every parcel: distance to the
nearest ON-SYSTEM highway — interstate, US, state highway, loop, spur, toll or
business route — and separately to the nearest interstate. Farm-to-market and
ranch roads are state-maintained too but are not highways in the sense a
freight tenant means, so they are excluded here and stay in access_bulk.

Source: TxDOT Roadway Inventory (the same layer as access_bulk), filtered on
HSYS. Straight-line centroid-to-centreline distance, flat-earth in metres —
proximity, not an interchange or a curb cut. Written per parcel:

    parcel.highway_m        metres to the nearest highway centreline (None if
                            none within FAR_M)
    parcel.highway_name     e.g. "IH 45", "US 84", "SH 179" — the HSYS class is
                            its prefix (IH US SH SL SS TL BI BU BS BF)
    parcel.interstate_m     metres to the nearest interstate, or None
    parcel.interchange_m    metres to the nearest freeway exit (an OpenStreetMap
    parcel.interchange      motorway_junction node, build_interchanges.py) within
                            FAR_M — the ramp a truck uses, not the centreline —
                            and its exit ref or name where mapped

The county's highway segments are cached once in cad_local/.highways_<County>.json.
"""
from __future__ import annotations
import argparse, glob, json, math, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from access_bulk import _seg_dist_m, county_bbox                   # noqa: E402

URL = ("https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/"
       "TxDOT_Roadway_Inventory/FeatureServer/0/query")
PAGE = 2000
CELL = 0.1                         # 11 km cells: highway networks are sparse, so wide cells keep the ring search short
FAR_M = 40000.0                    # 25 miles; beyond that "no highway" is the honest answer
HIGHWAY = ("IH", "US", "SH", "SL", "SS", "TL", "BI", "BU", "BS", "BF")
_CA = "/root/.ccr/ca-bundle.crt"


def _get(params: dict, timeout: int = 90) -> dict | None:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-highway)"})
    # The inventory service drops a page now and then in a long county pull
    # (Dallas and Fort Bend both lost their roads pass at one offset); six
    # tries with a capped backoff outlast a wobble without hiding an outage.
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 5:
                return None
            time.sleep(min(60, 3 * 2 ** attempt))
    return None


def pull(bbox: tuple, classes: tuple = HIGHWAY) -> list:
    """[(HSYS, HWY, path), ...] for every segment of `classes` touching the box.

    Pages by OBJECTID (WHERE OBJECTID > last, ordered, one page at a time)
    rather than by resultOffset: the inventory service answers the second
    offset page of a large box with "Cannot perform query. Invalid query
    parameters" (Liberty and Grayson lost their highway pass to it twice),
    while a keyset page is a fresh first page every time."""
    xmin, ymin, xmax, ymax = bbox
    out, last = [], -1
    base = "HSYS IN (" + ",".join(f"'{h}'" for h in classes) + ")"
    while True:
        d = _get({"geometry": f"{xmin},{ymin},{xmax},{ymax}",
                  "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                  "spatialRel": "esriSpatialRelIntersects", "where": f"{base} AND OBJECTID > {last}",
                  "outFields": "OBJECTID,HSYS,HWY", "orderByFields": "OBJECTID",
                  "returnGeometry": "true", "outSR": "4326",
                  "maxAllowableOffset": "0.0002", "geometryPrecision": "6",
                  "resultRecordCount": PAGE, "f": "json"})
        feats = (d or {}).get("features")
        if feats is None:
            raise SystemExit(f"TxDOT roadway inventory unreachable after OBJECTID {last} — "
                             f"aborting rather than measuring against half a network"
                             + (f" ({(d or {}).get('error', {}).get('message')})" if isinstance(d, dict) and d.get("error") else ""))
        for f in feats:
            a = f.get("attributes") or {}
            try:
                last = max(last, int(a.get("OBJECTID")))
            except (TypeError, ValueError):
                pass
            for path in (f.get("geometry") or {}).get("paths", []):
                if len(path) >= 2:
                    out.append((str(a.get("HSYS") or ""), str(a.get("HWY") or ""), path))
        if len(feats) < PAGE:
            return out


def pretty(hwy: str, hsys: str) -> str:
    """'IH0045' -> 'IH 45', 'US0084' -> 'US 84', 'SL0007' -> 'SL 7'."""
    s = hwy.strip()
    if len(s) > 2 and s[:2].isalpha():
        num = s[2:].lstrip("0") or "0"
        return f"{s[:2]} {num}"
    return f"{hsys} {s}".strip()


class Index:
    """Vectorised nearest-segment search.

    Every parcel in a county is measured against every highway segment in one
    numpy pass, chunked so memory stays flat: 690,000 Tarrant parcels against
    10,000 segments is seven billion point-segment distances, which numpy does
    in a couple of minutes and a Python ring search does in a day. Flat-earth
    metres scaled at the county's mean latitude — across one county the
    latitude term moves by well under 1%, which is inside the centreline
    offset the layer itself carries.
    """

    def __init__(self, segs: list, lat0: float):
        import numpy as np
        self.np = np
        self.kx = 111320.0 * math.cos(math.radians(lat0))
        self.ky = 110540.0
        ax, ay, bx, by, meta = [], [], [], [], []
        for hsys, hwy, path in segs:
            for a, b in zip(path, path[1:]):
                ax.append(a[0]); ay.append(a[1]); bx.append(b[0]); by.append(b[1])
                meta.append((hsys, hwy))
        self.meta = meta
        self.n = len(meta)
        self._tree = None
        if self.n:
            self.ax = np.array(ax) * self.kx; self.ay = np.array(ay) * self.ky
            self.bx = np.array(bx) * self.kx; self.by = np.array(by) * self.ky
            self.dx = self.bx - self.ax; self.dy = self.by - self.ay
            self.len2 = np.maximum(self.dx * self.dx + self.dy * self.dy, 1e-9)
            # One tree of the segments: shapely finds each point's nearest
            # segment in C for every point at once. Dallas's 693,556 parcels
            # against 12,400 segments took twenty minutes in the chunked numpy
            # search below, which stays as the fallback without shapely.
            try:
                import shapely
                from shapely import STRtree
                coords = np.stack([np.stack([self.ax, self.ay], axis=1),
                                   np.stack([self.bx, self.by], axis=1)], axis=1)
                self._tree = STRtree(shapely.linestrings(coords))
            except ImportError:
                self._tree = None

    def nearest_many(self, lons: list, lats: list, chunk: int = 512) -> list:
        """[(metres, HSYS, HWY) or None] per point — None past FAR_M."""
        np = self.np
        out = []
        if not self.n:
            return [None] * len(lons)
        px_all = np.array(lons) * self.kx
        py_all = np.array(lats) * self.ky
        if self._tree is not None and len(lons):
            import shapely
            pts = shapely.points(px_all, py_all)
            idx, dist = self._tree.query_nearest(pts, max_distance=FAR_M, return_distance=True,
                                                 all_matches=False)
            out = [None] * len(lons)
            for a, b, d in zip(idx[0].tolist(), idx[1].tolist(), dist.tolist()):
                hs, hw = self.meta[b]
                out[a] = (float(d), hs, hw)
            return out
        for s in range(0, len(lons), chunk):
            px = px_all[s:s + chunk][:, None]; py = py_all[s:s + chunk][:, None]
            t = ((px - self.ax) * self.dx + (py - self.ay) * self.dy) / self.len2
            t = np.clip(t, 0.0, 1.0)
            cx = self.ax + t * self.dx; cy = self.ay + t * self.dy
            d = np.hypot(px - cx, py - cy)
            j = d.argmin(axis=1)
            dm = d[np.arange(d.shape[0]), j]
            for k in range(d.shape[0]):
                if dm[k] <= FAR_M:
                    hs, hw = self.meta[int(j[k])]
                    out.append((float(dm[k]), hs, hw))
                else:
                    out.append(None)
        return out


INTERCHANGES = os.path.join(ROOT, "data", "facilities", "interchanges.geojson")


def load_interchanges() -> list:
    """The exit nodes, or [] when the layer is not built (the pass then leaves
    the interchange fields off rather than stamping a guess)."""
    if not os.path.exists(INTERCHANGES):
        return []
    with open(INTERCHANGES, encoding="utf-8") as fh:
        return json.load(fh).get("features", [])


def exit_label(props: dict) -> str:
    ref, name = (props.get("REF") or "").strip(), (props.get("NAME") or "").strip()
    if ref and name:
        return f"exit {ref} ({name})"
    if ref:
        return f"exit {ref}"
    return name or "freeway exit"


def run(path: str, cad_dir: str, exits: list | None = None, dry: bool = False) -> dict:
    county = os.path.basename(path)[:-5]
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    cache = os.path.join(cad_dir, f".highways_{county}.json")
    if os.path.exists(cache):
        with open(cache) as fh:
            c = json.load(fh)
        segs = [tuple(s) for s in c["highways"]]
        ih = [tuple(s) for s in c["interstates"]]
    else:
        bb = county_bbox(data)
        segs = pull(bb)
        # Interstates are pulled from a box padded to FAR_M so a county with no
        # interstate of its own still measures the one twenty miles away —
        # the county-box pull alone made Wise read "no interstate" with IH-35W
        # fifteen miles east of its line.
        pad = FAR_M / 100000.0
        ih = pull((bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad), classes=("IH",))
        with open(cache, "w") as fh:
            json.dump({"highways": segs, "interstates": ih}, fh)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = (sum(lats) / len(lats)) if lats else 31.0
    idx = Index(segs, lat0)
    idx_ih = Index(ih, lat0)
    hits = idx.nearest_many(lons, lats)
    hits_ih = idx_ih.nearest_many(lons, lats)
    exits = load_interchanges() if exits is None else exits
    if exits:
        from environment_bulk import Points
        pad = FAR_M / 100000.0
        x0, x1, y0, y1 = min(lons) - pad, max(lons) + pad, min(lats) - pad, max(lats) + pad
        near = [f for f in exits if x0 <= f["geometry"]["coordinates"][0] <= x1 and y0 <= f["geometry"]["coordinates"][1] <= y1]
        hits_ix = Points(near, lat0).query(lons, lats, FAR_M)
    else:
        hits_ix = [None] * len(recs)
    n = far = n_ix = 0
    vals, ix_vals = [], []
    for rec, hit, hit_ih, hit_ix in zip(recs, hits, hits_ih, hits_ix):
        n += 1
        rec.pop("parcel.interchange_m", None); rec.pop("parcel.interchange", None)
        if hit_ix is not None and hit_ix[0] is not None:
            rec["parcel.interchange_m"] = round(hit_ix[0], 1)
            rec["parcel.interchange"] = exit_label(hit_ix[1])
            n_ix += 1; ix_vals.append(hit_ix[0])
        if hit is None:
            far += 1
            for k in ("parcel.highway_m", "parcel.highway_class", "parcel.highway_name", "parcel.interstate_m"):
                rec.pop(k, None)
            continue
        d, hsys, hwy = hit
        rec["parcel.highway_m"] = round(d, 1)
        # The class is the name's prefix ("SH 294" -> SH); a second field on
        # 12 million records is 300 MB of disk. Readers split the name.
        rec.pop("parcel.highway_class", None)
        rec["parcel.highway_name"] = pretty(hwy, hsys)
        vals.append(d)
        if hit_ih is None:
            rec.pop("parcel.interstate_m", None)
        else:
            rec["parcel.interstate_m"] = round(hit_ih[0], 1)
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    vals.sort()
    med = vals[len(vals) // 2] if vals else None
    ix_vals.sort()
    return {"parcels": n, "measured": len(vals), "far": far, "segments": len(segs), "ih_segments": len(ih), "median_m": med,
            "exits": n_ix, "exit_median_m": ix_vals[len(ix_vals) // 2] if ix_vals else None}


_OWN_FIELDS = ('parcel.highway_class', 'parcel.highway_m', 'parcel.highway_name', 'parcel.interchange', 'parcel.interchange_m', 'parcel.interstate_m')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.highway_class', 'parcel.highway_m', 'parcel.highway_name', 'parcel.interchange', 'parcel.interchange_m', 'parcel.interstate_m')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    exits = load_interchanges()
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, a.cad_dir, exits, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}")
            continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}")
            continue
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  {r['segments']:6,d} hwy / {r['ih_segments']:5,d} IH segs  "
              f"measured {r['measured']:9,d}  none within 25 mi {r['far']:7,d}  "
              f"median {r['median_m'] or 0:7,.0f} m  exit within 25 mi {r['exits']:9,d} (median {(r['exit_median_m'] or 0) / 1609.344:5.1f} mi)  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

"""The usable-water bound re-read at source at each golden parcel, written apart from build_surface_casing.py.

Wells are placed from the RRC GIS viewer's own surface points: layer 9 (Horiz/Dir Surface Locations) where a well has one,
else layer 1 (Well Locations) -- not the bottom-spot store the builder uses for vertical wells. Casing rows come live from
RRC-Wellbore Casing (data.texas.gov u9m4-xnh6): current record, completed 2014-01-01 or later, strings 100 ft or deeper.
The surface string is chosen by the rule the builder's docstring states, re-coded here. No operator or lease is read."""
import json, math, sys, time, urllib.parse, urllib.request, statistics, datetime
from typing import cast
from pyproj import Geod as _Geod  # distances on the GRS80 ellipsoid, as the platform measures (round 7, step 62)
_GEOD = _Geod(ellps="GRS80")

MILE = 1609.344
GIS = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{}/query"
SODA = "https://data.texas.gov/resource/u9m4-xnh6.json"


def get(url):
    for i in range(4):                  # three retries at most; a 403 or 407 is never retried (round 6's network rule)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ACRE AI golden check"}), timeout=300) as r:
                return json.loads(r.read().decode())
        except OSError as e:
            if getattr(e, "code", None) in (403, 407):
                raise SystemExit(f"refused ({getattr(e, 'code', None)}), not retried: {url[:200]}")
            print("retry", e, file=sys.stderr); time.sleep(2 ** (i + 1))
    raise SystemExit("no answer: " + url[:200])


def hav(a, b, c, d):
    return _GEOD.inv(b, a, d, c)[2]     # metres along the GRS80 ellipsoid


def layer_points(layer, lat, lon, miles):
    dlat = miles * MILE / 111_320.0
    dlon = dlat / math.cos(math.radians(lat))
    out, off = {}, 0
    while True:
        q = {"where": "1=1", "geometry": f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat}", "geometryType": "esriGeometryEnvelope",
             "inSR": "4326", "spatialRel": "esriSpatialRelIntersects", "outFields": "OBJECTID,API,GIS_LAT83,GIS_LONG83",
             "returnGeometry": "false", "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000, "f": "json"}
        d = get(GIS.format(layer) + "?" + urllib.parse.urlencode(q))
        if "error" in d:
            raise SystemExit(d["error"])
        feats = d.get("features") or []
        for f in feats:
            a = f["attributes"]
            api = "".join(ch for ch in str(a.get("API") or "") if ch.isdigit())[-8:]
            try:
                la, lo = float(a["GIS_LAT83"]), float(a["GIS_LONG83"])
            except (TypeError, ValueError, KeyError):
                continue
            if len(api) == 8 and la and lo:
                out.setdefault(api, (la, lo))
        if not d.get("exceededTransferLimit") or not feats:
            return out
        off += len(feats)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def surface(strings):
    s = sorted((r for r in strings if num(r.get("csg_depth"))), key=lambda r: cast(float, num(r["csg_depth"])))
    if len(s) < 2:
        return None
    a, b, deepest = s[0], s[1], s[-1]
    da = cast(float, num(a["csg_depth"]))       # s holds only the strings with a depth
    wa, wb = num(a.get("csg_size")), num(b.get("csg_size"))
    if wa and wb:
        if wa <= wb:
            return None
    elif da > cast(float, num(deepest["csg_depth"])) / 2:
        return None
    toc = num(a.get("toc"))
    if toc is not None and toc > 50:
        return None
    td = max((num(r.get("total_depth_g1w2")) or 0) for r in s)
    if td and da >= td:
        return None
    if da > 5000:
        return None
    return da


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q / 100
    f = math.floor(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def wells_within(lat, lon):
    """([(metres, shoe ft, completion year, API)] of the wells within 2 mi completed since 2014 with a readable surface
    string, nearest first; how many wells the viewer locates within 2 mi). casing_depths_check.py joins the first to the
    protection depths."""
    # Layer 1 marks a horizontal well away from its surface hole (toward the lateral's end), and surface casing is set
    # at the surface hole, so every well layer 9 places (its surface hole, searched 8 mi out, past any lateral) is
    # placed there; layer 1 places the rest.
    pos = layer_points(1, lat, lon, 2.4)
    pos.update(layer_points(9, lat, lon, 8.0))
    near = {a: hav(lat, lon, *xy) for a, xy in pos.items()}
    near = {a: m for a, m in near.items() if m < 2 * MILE}
    rows = []
    apis = sorted(near)
    for i in range(0, len(apis), 80):
        chunk = ",".join(f"'{a}'" for a in apis[i:i + 80])
        where = (f"api_no in ({chunk}) AND on_top_record = true AND completion_date >= '2014-01-01T00:00:00' "
                 "AND csg_depth >= 100")
        select = "api_no,csg_depth,csg_size,toc,completion_date,total_depth_g1w2"
        rows += get(SODA + "?" + urllib.parse.urlencode({"$select": select, "$where": where, "$limit": 50000}))
    by = {}
    for r in rows:
        by.setdefault("".join(ch for ch in r["api_no"] if ch.isdigit())[-8:], []).append(r)
    wells = []
    for a, strings in by.items():
        year = max(int(str(r.get("completion_date") or "")[:4]) for r in strings
                   if str(r.get("completion_date") or "")[:4].isdigit())
        if year > datetime.date.today().year:
            continue
        shoe = surface(strings)
        if shoe is not None:
            wells.append((near[a], int(round(shoe)), year, a))
    wells.sort()
    return wells, len(near)


def main():
    parcels = json.load(open(sys.argv[1]))["parcels"]
    res = {}
    for name, p in parcels.items():
        lat, lon = p["record"]["location.lat"], p["record"]["location.lon"]
        wells, located = wells_within(lat, lon)
        if not wells:
            res[name] = {"n": 0, "located_within_2mi": located}
            print(f"{name}: no well completed since 2014 with a readable surface string within 2 mi "
                  f"({located} located wells)")
            continue
        shoes = [w[1] for w in wells]
        r = {"n": len(wells), "years": [min(w[2] for w in wells), max(w[2] for w in wells)], "median": round(statistics.median(shoes)),
             "p10": round(pct(shoes, 10)), "p90": round(pct(shoes, 90)), "min": min(shoes), "max": max(shoes),
             "nearest": {"api": wells[0][3], "mi": round(wells[0][0] / MILE, 2), "shoe": wells[0][1]},
             "edge": sorted(round(w[0] / MILE, 4) for w in wells if w[0] > 1.97 * MILE), "located_within_2mi": located}
        res[name] = r
        print(f"{name}: {r['n']} wells {r['years'][0]}-{r['years'][1]}, median {r['median']}, middle 80% {r['p10']}-{r['p90']}, "
              f"all {r['min']}-{r['max']}, nearest {r['nearest']}, near the ring {r['edge']}")
    json.dump(res, open(sys.argv[2], "w"), indent=1)


if __name__ == "__main__":
    main()

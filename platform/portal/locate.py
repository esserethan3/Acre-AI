"""Find a parcel by a street address or a pair of coordinates.

An address goes to the US Census Bureau's geocoder (one public request, the
typed address and nothing else); a pair of numbers inside Texas is read as
coordinates without any request. The statewide index holds the outline of every
tract of 40 acres and more (build_index.py), so the tract that the point lies on
comes first (`holding`); after it the closest centroids within a radius, with
the distance to each. For a smaller parcel those are the whole answer, and the
site page settles which of them the point is on.

Until 2026-12-30 the centroids answered alone. Of 6,000 points strewn over the
tracts of 40 acres and more in Llano County, and as many in Burnet's, the first
row was the tract under the point at 52% and 48%, and it was not among the eight
rows at all at 10% and 18%; on tracts of 2,000 acres and more at 75% and 62%.
"""
from __future__ import annotations
import json, math, os, re, ssl, sys, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "platform", "bulk")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from county_shapes import county_of                          # noqa: E402
from landingest import _inside_any                           # noqa: E402

GEOCODER = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
BENCHMARK = "Public_AR_Current"
SOURCE = "US Census Bureau geocoder"
CA = "/root/.ccr/ca-bundle.crt"
TX_LAT = (25.6, 36.6)
TX_LON = (-106.8, -93.4)
RADIUS_M = 1200.0            # the first look: centroids within this of the point
WIDE_M = 5000.0              # the second look when the first finds nothing — a large tract's centroid can sit a mile from its gate
LINE_M = 2000.0              # a county whose line is this close is looked in too: a tract can reach over it
LIMIT = 8
MAX_LEN = 200
COORDS = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*[,;\s]\s*(-?\d{1,3}(?:\.\d+)?)\s*$")


def parse_coords(text: str) -> tuple[float, float] | None:
    """A pair of numbers inside Texas, in either order, as (lon, lat); None otherwise."""
    m = COORDS.match(text or "")
    if not m:
        return None
    a, b = float(m.group(1)), float(m.group(2))
    for lat, lon in ((a, b), (b, a)):
        if TX_LAT[0] <= lat <= TX_LAT[1] and TX_LON[0] <= lon <= TX_LON[1]:
            return lon, lat
    return None


def geocode(text: str, timeout: float = 12.0) -> dict | None:
    """The Census geocoder's best match for one line of address: {lon, lat, address}, or None when it has no match.
    A network failure raises, and the caller says the geocoder did not answer."""
    q = {"address": text[:MAX_LEN], "benchmark": BENCHMARK, "format": "json"}
    ctx = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
    req = urllib.request.Request(GEOCODER + "?" + urllib.parse.urlencode(q), headers={"User-Agent": "acre-locate"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        d = json.loads(r.read().decode("utf-8"))
    matches = ((d.get("result") or {}).get("addressMatches") or [])
    if not matches:
        return None
    m = matches[0]; c = m.get("coordinates") or {}
    if c.get("x") is None or c.get("y") is None:
        return None
    return {"lon": float(c["x"]), "lat": float(c["y"]), "address": m.get("matchedAddress") or text}


def resolve(text: str) -> dict | None:
    """What the words mean as a point: coordinates read here, or an address the geocoder matched; None for no match."""
    text = (text or "").strip()
    xy = parse_coords(text)
    if xy:
        return {"kind": "coordinates", "lon": xy[0], "lat": xy[1], "address": None, "source": "typed coordinates"}
    g = geocode(text)
    if not g:
        return None
    if not (TX_LAT[0] <= g["lat"] <= TX_LAT[1] and TX_LON[0] <= g["lon"] <= TX_LON[1]):
        return {"kind": "address", "lon": g["lon"], "lat": g["lat"], "address": g["address"], "source": SOURCE, "outside_texas": True}
    return {"kind": "address", "lon": g["lon"], "lat": g["lat"], "address": g["address"], "source": SOURCE}


def _haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371008.8 * 2 * math.asin(math.sqrt(a))


def counties(lon: float, lat: float) -> list[str]:
    """The county that a point lies in, first, and any that begins within LINE_M of it to the four sides."""
    dlat = LINE_M / 111320.0; dlon = dlat / max(0.2, math.cos(math.radians(lat)))
    found = (county_of(lon + x, lat + y) for x, y in ((0, 0), (dlon, 0), (-dlon, 0), (0, dlat), (0, -dlat)))
    return list(dict.fromkeys(c for c in found if c))


def holding(con, files: list[tuple[str, str | None]], lon: float, lat: float) -> list[dict] | None:
    """The tracts that the point lies on by their own outlines, the smallest first. `files` names each county to look in
    and its file of the index, the point's own county first; in a tract's hole a point is not on it. An empty list says
    that it lies on none, and None that nothing is known: the county's file is missing, or was built before 2026-12-30
    and holds no outline."""
    out: list[dict] = []; known = False
    for i, (county, path) in enumerate(files):
        if not path or not con.execute("select 1 from parquet_schema(?) where name = 'rings'", (path,)).fetchone():
            continue
        known = known or not i
        rows = con.execute('select apn, "parcel.gross_acres", "location.lon", "location.lat", rings '
                           'from read_parquet(?) where rings is not null and "location.lon" is not null '
                           'and "location.lat" is not null', (path,)).fetchall()
        for apn, acres, plon, plat, rings in rows:
            if _inside_any(lon, lat, [json.loads(rings)]):
                out.append({"county": county, "apn": apn, "acres": float(acres), "lon": float(plon), "lat": float(plat),
                            "distance_m": round(_haversine_m(lon, lat, float(plon), float(plat)), 1), "on_it": True})
    out.sort(key=lambda p: (p["acres"], p["distance_m"], p["county"], p["apn"]))
    return out if out or known else None


def note(on: list[dict] | None) -> str:
    """What the rows are, for `holding`'s answer: the tracts under the point first, or the nearest centroids alone."""
    if on:
        first = ("first tract, by the outline that the statewide index holds of it" if len(on) == 1 else
                 f"first {len(on)} tracts, by the outlines that the statewide index holds of them")
        return f"the point lies on the {first}; after that come the nearest parcel centroids"
    if on is None:
        return ("the nearest parcel centroids on the statewide index; no tract's outline is held here, so a large "
                "tract can sit closer than its centroid says, and the site page's outline settles it")
    return ("the nearest parcel centroids on the statewide index; it holds the outlines of tracts of 40 acres and "
            "more, and the point lies on none of them, so which smaller parcel it is on is for the site page's outline "
            "to settle")


def nearest(con, lon: float, lat: float, n: int = LIMIT, radius_m: float = RADIUS_M) -> tuple[list[dict], float]:
    """The n parcels of the index whose centroids lie closest to the point, within radius_m — widened once to WIDE_M when the
    first look finds nothing — each with its distance in metres; and the radius that answered."""
    out: list[dict] = []; used = radius_m
    for r in (radius_m, WIDE_M) if radius_m < WIDE_M else (radius_m,):
        dlat = r / 111320.0; dlon = r / (111320.0 * max(0.2, math.cos(math.radians(lat))))
        cur = con.execute('select county, apn, "parcel.gross_acres", "location.lon", "location.lat" from parcels '
                          'where "location.lat" between ? and ? and "location.lon" between ? and ?', (lat - dlat, lat + dlat, lon - dlon, lon + dlon))
        rows = cur.fetchall(); used = r
        cand = []
        for county, apn, acres, plon, plat in rows:
            if plon is None or plat is None:
                continue
            d = _haversine_m(lon, lat, float(plon), float(plat))
            if d <= r:
                cand.append({"county": county, "apn": apn, "acres": float(acres) if acres is not None else None, "lon": float(plon), "lat": float(plat), "distance_m": round(d, 1)})
        cand.sort(key=lambda x: x["distance_m"])
        out = cand[:n]
        if out:
            break
    return out, used

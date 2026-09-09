"""Find a parcel by a street address or a pair of coordinates.

An address goes to the US Census Bureau's geocoder (one public request, the
typed address and nothing else); a pair of numbers inside Texas is read as
coordinates without any request. The point is then matched to the nearest
parcels of the statewide index by their centroids — the index holds no
outlines, so the answer is the closest centroids within a radius, with the
distance to each, and the site page settles which tract the point is on.
"""
from __future__ import annotations
import json, math, os, re, ssl, urllib.parse, urllib.request

GEOCODER = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
BENCHMARK = "Public_AR_Current"
SOURCE = "US Census Bureau geocoder"
CA = "/root/.ccr/ca-bundle.crt"
TX_LAT = (25.6, 36.6)
TX_LON = (-106.8, -93.4)
RADIUS_M = 1200.0            # the first look: centroids within this of the point
WIDE_M = 5000.0              # the second look when the first finds nothing — a large tract's centroid can sit a mile from its gate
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

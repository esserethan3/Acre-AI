"""The Railroad Commission's public map service, read for one area and kept: survey polygons, the horizontal and
directional well lines, and the surface locations that carry their API numbers.

    python3 platform/subsurface/rrcgis.py --name martin-sec70 --lat 32.43 --lon -101.89 --miles 3

Only geometry and identifiers are asked for: the survey layer's abstract, block and section numbers (never its survey
names, which are grantees' names), the line layer's object id, the surface layer's API number and location source.
Every request is made under robots.txt (platform/bulk/robotsrule.py), one at a time with the site's pause, as a
read-only GET; a 403 or 407 stops the fetch and is never retried. The answer is written to
data/subsurface/rrcgis/<name>.json with the service's address, the layers, the box and the date read.

What a line is: the Commission's drawing of a horizontal or directional hole from its filed plat, from the surface
location through any penetration point to the terminus. It is a mapped lateral (geometry class B evidence), not a
survey: the hole's true course between the drawn points is not held. A line carries no API number of its own; it is
given the API of the surface location within 60 m of one of its ends, as the records desk does
(platform/portal/landrecords.py), and a line no surface location claims keeps none.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "subsurface", "rrcgis")
BASE = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer"
UA = "Mozilla/5.0 (compatible; records-reader)"
CA = "/root/.ccr/ca-bundle.crt"
LAYERS = {
    "surface": (9, "API,GIS_LOCATION_SOURCE,OBJECTID"),
    "lines": (10, "OBJECTID"),
    "surveys": (24, "ABSTRACT_NUMBER,LEVEL2_BLOCK_NUMBER,LEVEL3_SURVEY_NUMBER,OBJECTID"),
}
PAUSE_S = 1.5
MATCH_M = 60.0


class Refused(RuntimeError):
    pass


def _session():
    import requests

    sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
    import robotsrule

    s = requests.Session()
    s.headers["User-Agent"] = UA
    if os.path.exists(CA):
        s.verify = CA
    rb = robotsrule.for_session(s, ["records-reader", "python-requests"])
    return s, rb


def _get(s, rb, url: str, params: dict) -> dict:
    if not rb.allows(url):
        raise Refused(f"robots.txt does not allow {url}: {rb.why_not(url)}")
    time.sleep(rb.wait(url, PAUSE_S))
    last = None
    for attempt in range(3):
        r = s.get(url, params=params, timeout=90)
        if r.status_code in (401, 403, 407):
            raise Refused(f"{url} answered {r.status_code}; not asked again")
        if r.status_code >= 500:
            last = f"HTTP {r.status_code}"
            time.sleep(PAUSE_S * (attempt + 2))
            continue
        d = r.json()
        if "error" in d:
            last = str(d["error"])[:200]
            time.sleep(PAUSE_S * (attempt + 2))
            continue
        return d
    raise RuntimeError(f"the map service did not answer {url}: {last}")


def box(lat: float, lon: float, miles: float) -> tuple[float, float, float, float]:
    dlat = miles / 69.05
    dlon = miles / (69.17 * math.cos(math.radians(lat)))
    return (lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def query(s, rb, layer: int, fields: str, bb: tuple[float, float, float, float]) -> list[dict]:
    url = f"{BASE}/{layer}/query"
    base = {
        "f": "json",
        "geometry": ",".join(f"{v:.6f}" for v in bb),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
        "outSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "where": "1=1",
    }
    n = _get(s, rb, url, {**base, "returnCountOnly": "true"}).get("count") or 0
    if n == 0:
        return []
    if n <= 1000:
        # a box under one page is asked for whole: the line layer refuses resultOffset paging outright
        return (
            _get(s, rb, url, {**base, "outFields": fields, "returnGeometry": "true", "geometryPrecision": 7}).get(
                "features"
            )
            or []
        )
    # more than a page: the box in quarters, each asked the same way, joined on the object id
    x0, y0, x1, y1 = bb
    xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    seen, out = set(), []
    for q in ((x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1)):
        for f in query(s, rb, layer, fields, q):
            oid = (f.get("attributes") or {}).get("OBJECTID")
            if oid in seen:
                continue
            seen.add(oid)
            out.append(f)
    return out


def _api8(v) -> str | None:
    d = re.sub(r"[^0-9]", "", str(v or ""))
    return d[-8:] if len(d) >= 8 else None


def _m(a, b) -> float:
    lat = math.radians((a[1] + b[1]) / 2.0)
    return math.hypot((a[0] - b[0]) * 111320.0 * math.cos(lat), (a[1] - b[1]) * 110574.0)


def assemble(surface: list[dict], lines: list[dict], surveys: list[dict]) -> dict:
    pts = []
    for f in surface:
        g, a = f.get("geometry") or {}, f.get("attributes") or {}
        if g.get("x") is None:
            continue
        pts.append(
            {
                "api8": _api8(a.get("API")),
                "lon": g["x"],
                "lat": g["y"],
                "location_source": (a.get("GIS_LOCATION_SOURCE") or "").strip() or None,
            }
        )
    out_lines = []
    for f in lines:
        for path in (f.get("geometry") or {}).get("paths") or []:
            if len(path) < 2:
                continue
            ends = [path[0], path[-1]]
            best, api, end = MATCH_M, None, None
            for p in pts:
                if not p["api8"]:
                    continue
                for k, e in enumerate(ends):
                    d = _m((p["lon"], p["lat"]), e)
                    if d < best:
                        best, api, end = d, p["api8"], k
            if api and end == 1:  # drawn from the terminus: turned to run from the surface
                path = list(reversed(path))
            out_lines.append(
                {
                    "objectid": (f.get("attributes") or {}).get("OBJECTID"),
                    "api8": api,
                    "match_m": round(best, 1) if api else None,
                    "path": [[round(x, 7), round(y, 7)] for x, y in path],
                }
            )
    polys = []
    for f in surveys:
        a = f.get("attributes") or {}
        rings = (f.get("geometry") or {}).get("rings") or []
        if not rings:
            continue
        polys.append(
            {
                "objectid": a.get("OBJECTID"),
                "abstract": str(a.get("ABSTRACT_NUMBER") or "").strip() or None,
                "block": str(a.get("LEVEL2_BLOCK_NUMBER") or "").strip() or None,
                "section": str(a.get("LEVEL3_SURVEY_NUMBER") or "").strip() or None,
                "rings": [[[round(x, 7), round(y, 7)] for x, y in r] for r in rings],
            }
        )
    return {"surface_locations": pts, "lines": out_lines, "surveys": polys}


def fetch(name: str, lat: float, lon: float, miles: float) -> dict:
    if not re.fullmatch(r"[a-z0-9][a-z0-9\-]*", name):
        raise ValueError("a name is lower-case letters, digits and hyphens")
    s, rb = _session()
    bb = box(lat, lon, miles)
    got = {k: query(s, rb, layer, fields, bb) for k, (layer, fields) in LAYERS.items()}
    doc = {
        "meta": {
            "source": "Railroad Commission of Texas, public map service (RRC_Public_Viewer_Srvs)",
            "url": BASE,
            "layers": {k: {"id": v[0], "fields": v[1]} for k, v in LAYERS.items()},
            "box_wgs84": bb,
            "center": [lon, lat],
            "miles": miles,
            "read": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "not_kept": "survey names (grantees' names), operator, lease and well names: none is asked for",
            "is_not": "a survey of any hole: the lines are the Commission's drawing from filed plats",
            "match_rule": f"a line takes the API of the surface location within {MATCH_M:g} m of one of its ends",
        },
        **assemble(got["surface"], got["lines"], got["surveys"]),
    }
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, f"{name}.json")
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, p)
    return doc


def load(name: str) -> dict | None:
    p = os.path.join(OUT, f"{name}.json")
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--name", required=True)
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--miles", type=float, default=3.0)
    a = ap.parse_args(argv)
    if a.miles > 6:
        raise SystemExit("an area of more than six miles a side is a bulk job: use the Commission's county downloads")
    doc = fetch(a.name, a.lat, a.lon, a.miles)
    print(
        f"surface locations {len(doc['surface_locations'])}, lines {len(doc['lines'])} "
        f"({sum(1 for x in doc['lines'] if x['api8'])} with an API), survey polygons {len(doc['surveys'])}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

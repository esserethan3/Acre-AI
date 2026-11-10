#!/usr/bin/env python3
"""Located earthquakes in and near Texas, from USGS ComCat → data/water/seismicity.json.gz.

    python3 platform/bulk/build_seismicity.py

WHY COMCAT AND NOT TEXNET'S OWN SITE. TexNet, the state network the Bureau of Economic Geology runs, catalogues events
far smaller than the USGS's national M2.5 threshold, and it contributes them to the USGS Comprehensive Catalog (ComCat)
as catalog "tx": 41,134 events since 2017 inside a Texas bounding box, 38,175 of them below M2.5 (counted 2026-10-29).
ComCat's FDSN event service is a documented, scripted route; TexNet's own hosts fail TLS verification from where this
runs, and verification is not turned off. ComCat's preferred origin is kept, whichever network contributed it.

WHAT IS KEPT, per event: the ComCat id, origin time (UTC, to the second), latitude and longitude as ComCat publishes
them (unrounded since round 7, step 62), depth in km, magnitude and its type, the contributing network, and the review
status. Only eventtype=earthquake is asked for (quarry blasts and explosions are ComCat's other types), and only events
within 25 km of the state — an event across the line in New Mexico's Delaware Basin is as near to a Reeves County tract
as one inside Texas. Nothing else is read.

THE READ TIME (round 10, step 85). ComCat posts an event minutes to hours after its origin, and revises events long after
(a 2025 event's record was updated on 2026-11-03). So the store's meta says when it was read, in UTC to the second:
`read_at`, the moment the first window was asked for, and `read_ended`. An event ComCat updated at or after `read_at` may
be missing from the store or held in an older form than ComCat's record now; the golden reader
(platform/qa/seismicity_check.py) sets those apart and lists them, rather than counting them as differences.

WHAT A RECORD IS NOT. A catalogue of located events: not a hazard rating, a ground-motion estimate, or an attribution
of any event to injection or to anything else. Completeness changes with time — before TexNet (2017) the catalogue
holds mostly the larger events — so a count before and after 2017 is not a trend, and no event is not no earthquake.

Source: USGS Earthquake Hazards Program, ComCat FDSN event web service,
https://earthquake.usgs.gov/fdsnws/event/1/ (public domain).
"""
from __future__ import annotations

import csv
import datetime as _dt
import gzip
import hashlib
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "seismicity.json.gz")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
SERVICE = "https://earthquake.usgs.gov/fdsnws/event/1/query"
COUNT = "https://earthquake.usgs.gov/fdsnws/event/1/count"
BBOX = {"minlatitude": 25.5, "maxlatitude": 36.8, "minlongitude": -107.0, "maxlongitude": -93.2}
NEAR_M = 25_000
MAX_PER_QUERY = 20_000
FIRST_YEAR_ALONE = 2017            # one request reaches back to 1900 for the sparse years before TexNet
UA = "ACRE AI (reading the USGS earthquake catalogue)"


def _get(params: dict, tries: int = 4, service: str = SERVICE) -> str:
    url = service + "?" + urllib.parse.urlencode(params)

    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.read().decode("utf-8")
    try:                                                     # a 503 under load is ComCat's answer to wait; a 403 is never retried
        return netrule.retry(once, "ComCat", tries=min(tries, netrule.RETRIES + 1))
    except netrule.Refused:
        raise
    except RuntimeError as e:
        raise SystemExit(f"ComCat did not answer {url}: {e}") from e


def _window(params: dict) -> str:
    """One window's CSV, held to ComCat's own count of the same query (round 6, step 54): ComCat sends its answers
    chunked with no length, so a body cut at a line would otherwise read as fewer events. An event added between the two
    calls is a real difference, so the pair is asked again, three more times at most, before the build fails."""
    q = {k: v for k, v in params.items() if k not in ("format", "orderby", "limit")}
    for i in range(netrule.RETRIES + 1):
        body = _get(params)
        n = int(json.loads(_get({**q, "format": "geojson"}, service=COUNT))["count"])
        read = len(list(csv.DictReader(io.StringIO(body))))
        if read == n:
            return body
        if i < netrule.RETRIES:
            time.sleep(10)
    netrule.counted(read, n, f"ComCat {params.get('starttime')}–{params.get('endtime')}")
    return body


def windows(today: _dt.date) -> list[tuple[str, str]]:
    out = [("1900-01-01", f"{FIRST_YEAR_ALONE}-01-01")]
    for y in range(FIRST_YEAR_ALONE, today.year + 1):
        out.append((f"{y}-01-01", f"{y + 1}-01-01"))
    return out


def near_texas():
    """A prepared test for 'within 25 km of Texas', in Texas Centric Albers (EPSG:3083, metres)."""
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform, unary_union
    from shapely.prepared import prep
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    fwd = Transformer.from_crs("EPSG:4326", "EPSG:3083", always_xy=True)
    tx = unary_union([shape(f["geometry"]) for f in feats])
    zone = prep(transform(fwd.transform, tx).buffer(NEAR_M))
    from shapely.geometry import Point
    return lambda lat, lon: zone.contains(Point(*fwd.transform(lon, lat)))


def row(r: dict) -> list | None:
    try:
        lat, lon = float(r["latitude"]), float(r["longitude"])
    except (KeyError, ValueError):
        return None
    def num(k, nd=2):
        try:
            return round(float(r[k]), nd)
        except (KeyError, TypeError, ValueError):
            return None
    t = (r.get("time") or "")[:19]
    # The position as ComCat publishes it, unrounded (round 7, step 62): rounded to four decimals, about 11 m, an event
    # 4.5 m inside a parcel's 25 km ring sat 1.7 m outside it, and the store and a reader of ComCat disagreed by one.
    return [r.get("id"), t, lat, lon, num("depth"), num("mag"), (r.get("magType") or None),
            (r.get("net") or None), (r.get("status") or None)]


def _utc_now() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0)


def _stamp(t: _dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def build(out_path: str = OUT) -> dict:
    inside = near_texas()
    read_at = _utc_now()                   # before the first window is asked for: anything ComCat updates later may be absent
    today = read_at.date()
    events, read, sha = [], 0, hashlib.sha256()
    per_window = []
    for a, b in windows(today):
        body = _window({"format": "csv", "starttime": a, "endtime": b, "eventtype": "earthquake", "orderby": "time-asc",
                        "limit": MAX_PER_QUERY, **BBOX})
        sha.update(body.encode("utf-8"))
        rows = list(csv.DictReader(io.StringIO(body)))
        if len(rows) >= MAX_PER_QUERY:
            raise SystemExit(f"{a}–{b} returned {len(rows):,} events, the service's cap; split the window. Nothing is written")
        read += len(rows)
        kept = [x for x in (row(r) for r in rows) if x and inside(x[2], x[3])]
        events += kept
        per_window.append({"from": a, "to": b, "read": len(rows), "kept": len(kept)})
        time.sleep(1.0)
    read_ended = _utc_now()
    events.sort(key=lambda e: (e[1], e[0] or ""))
    mags = [e[5] for e in events if e[5] is not None]
    by_net = Counter(e[7] for e in events)
    by_year = Counter(e[1][:4] for e in events)
    meta = {
        "version": "seismicity-1",
        "source": "USGS ComCat (Comprehensive Catalog), FDSN event service; TexNet contributes as catalog 'tx'",
        "source_url": SERVICE,
        "query": {**BBOX, "eventtype": "earthquake", "windows": len(per_window)},
        "retrieved": today.isoformat(),
        "read_at": _stamp(read_at),
        "read_ended": _stamp(read_ended),
        "read_at_is": ("when the first window was asked for, UTC to the second (round 10, step 85): an event ComCat "
                       "updated at or after it may be missing here or held in an older form than ComCat's record now, and "
                       "the golden reader sets such events apart rather than counting them as differences"),
        "pull_sha256": sha.hexdigest(),
        "read": read,
        "events": len(events),
        "kept": "events within 25 km of Texas (the Census county boundaries, buffered in EPSG:3083); the rest of the bounding box is dropped",
        "windows": per_window,
        "by_network": dict(by_net.most_common()),
        "by_year": dict(sorted(by_year.items())),
        "largest": max(mags) if mags else None,
        "m3_or_more": sum(1 for m in mags if m >= 3.0),
        "layout": "events: [ComCat id, origin time UTC (YYYY-MM-DDTHH:MM:SS), lat, lon, depth km, magnitude, magnitude type, "
                  "contributing network, review status]",
        "completeness": ("TexNet's network began in 2017 and catalogues events far below M2.5; before it the catalogue holds "
                         "mostly larger events, so counts across 2017 are not a trend and no event is not no earthquake"),
        "is_not": "a hazard rating, a ground-motion estimate, or an attribution of any event to injection or anything else",
    }
    store = {"meta": meta, "events": events}
    raw = json.dumps(store, separators=(",", ":")).encode("utf-8")
    with gzip.open(out_path + ".tmp", "wb", compresslevel=9) as fh:
        fh.write(raw)
    os.replace(out_path + ".tmp", out_path)
    print(f"{len(events):,} earthquakes within 25 km of Texas of {read:,} read ({', '.join(f'{k} {v:,}' for k, v in by_net.most_common(4))}); "
          f"largest M{meta['largest']}; {meta['m3_or_more']:,} of M3 or more → {os.path.relpath(out_path, ROOT)} "
          f"({os.path.getsize(out_path) / 1e6:.1f} MB)")
    return store


if __name__ == "__main__":
    build()

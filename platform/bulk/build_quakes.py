#!/usr/bin/env python3
"""
build_quakes — the earthquakes of magnitude 2.5 and over in and around Texas
since 2015, from the USGS catalog, pulled once:

    python3 platform/bulk/build_quakes.py

    data/facilities/earthquakes.geojson   about 9,000 events as points: magnitude,
                                          year, depth

Public domain (USGS ComCat). Texas's earthquakes since 2015 are overwhelmingly
induced — the Permian's disposal wells, the Fort Worth Basin's — and cluster
where the injection is: a count within 25 km is a fact about the neighbourhood's
oil-field plumbing, not about a fault under the parcel. The Geologic Atlas's
mapped faults are aseismic and on a different row.
"""
from __future__ import annotations
import json, os, ssl, sys, urllib.parse, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

USGS = "https://earthquake.usgs.gov/fdsnws/event/1/query"
BOX = {"minlatitude": 25.8, "maxlatitude": 36.5, "minlongitude": -106.7, "maxlongitude": -93.5}
MIN_MAG, SINCE = 2.5, "2015-01-01"
_CA = "/root/.ccr/ca-bundle.crt"


def main() -> None:
    print("USGS earthquake catalog, Texas box, M2.5+ since 2015 → data/facilities/earthquakes.geojson")
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    url = USGS + "?" + urllib.parse.urlencode({**BOX, "format": "geojson", "minmagnitude": MIN_MAG, "starttime": SINCE,
                                               "limit": 20000, "orderby": "time"})
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=300, context=ctx) as r:
        d = json.loads(r.read())
    feats = []
    for f in d.get("features", []):
        p = f.get("properties") or {}
        c = (f.get("geometry") or {}).get("coordinates") or []
        if len(c) < 2 or p.get("mag") is None:
            continue
        year = int(p["time"] // 1000 // 31557600 + 1970) if p.get("time") else None
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(c[0], 5), round(c[1], 5)]},
                      "properties": {"KIND": "quake", "NAME": f"M{p['mag']:.1f} ({year})" if year else f"M{p['mag']:.1f}",
                                     "MAG": round(float(p["mag"]), 1), "YEAR": year,
                                     "DEPTH_KM": round(c[2], 1) if len(c) > 2 and c[2] is not None else None,
                                     "PLACE": p.get("place"), "ID": f.get("id")}})
    if len(feats) >= 20000:
        raise SystemExit("the catalog answer hit the 20,000 limit — split the pull by year before trusting it")
    _write(os.path.join(FACILITIES, "earthquakes.geojson"), feats, {
        "source": "USGS ComCat earthquake catalog (FDSN event service) — public domain", "query": {**BOX, "minmagnitude": MIN_MAG, "starttime": SINCE},
        "fields": {"MAG": "magnitude", "YEAR": "event year", "DEPTH_KM": "hypocentre depth"},
        "note": "Texas's events since 2015 are overwhelmingly induced by disposal wells: a count is a fact about the "
                "neighbourhood's injection, not a fault under the parcel"})
    from collections import Counter
    print("  by year:", dict(sorted(Counter(f["properties"]["YEAR"] for f in feats).items())))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
build_cities — Texas city limits as an overlay: data/overlays/cities.geojson.

    python3 platform/bulk/build_cities.py

Source: TxDOT City Boundaries (ArcGIS feature service, 1,227 incorporated
cities with 2020 and 2022 populations). Pulled in pages of 1,000, already in
WGS84, simplified at 30 m. The population is what the statutory ETJ radius
turns on (Local Government Code 212.001), so it is kept on every feature.

A county's subdivision rules stop at the city limit; inside the ETJ the city
may also apply its subdivision rules (212.003). Neither line is in any county
order, which is why the parcel needs the polygon.
"""
from __future__ import annotations
import json, os, ssl, sys, urllib.parse, urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "overlays")
URL = ("https://services.arcgis.com/KTcxiTD9dsQw4r7Z/arcgis/rest/services/"
       "TxDOT_City_Boundaries/FeatureServer/0/query")
_CA = "/root/.ccr/ca-bundle.crt"
PAGE = 1000


def _get(params: dict) -> dict:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{URL}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-cities)"})
    with urllib.request.urlopen(req, timeout=180, context=ctx) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def build(tol_m: float = 30.0) -> None:
    os.makedirs(OUT, exist_ok=True)
    feats, offset = [], 0
    while True:
        d = _get({"where": "1=1", "outFields": "CITY_NM,CITY_FIPS,POP2020,POP2022,CNTY_SEAT_FLAG",
                  "outSR": "4326", "f": "geojson", "resultRecordCount": PAGE, "resultOffset": offset})
        page = d.get("features") or []
        for f in page:
            g = simplify_geometry(f.get("geometry"), tol_m, nd=5)
            if g is None:
                continue
            p = f.get("properties") or {}
            props = {"NAME": (p.get("CITY_NM") or "").strip(), "FIPS": p.get("CITY_FIPS"),
                     "POP2020": p.get("POP2020"), "POP2022": p.get("POP2022"),
                     "COUNTY_SEAT": p.get("CNTY_SEAT_FLAG")}
            ff = {"type": "Feature", "properties": props, "geometry": g}
            bb = bbox(g)
            if bb:
                ff["bbox"] = [round(v, 5) for v in bb]
            feats.append(ff)
        if len(page) < PAGE:
            break
        offset += PAGE
    dest = os.path.join(OUT, "cities.geojson")
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    meta = {
        "source": "TxDOT City Boundaries (Texas Department of Transportation, ArcGIS Online feature service)",
        "source_url": URL.replace("/query", ""),
        "vintage": "TxDOT's maintained city-limits layer; POP2020 is the decennial count, POP2022 the estimate carried on the layer",
        "note": ("Incorporated city limits only — no ETJ polygons are published statewide. city_bulk.py derives "
                 "the ETJ from the statutory radius in LGC 212.001 by population (under 5,000: 1/2 mile; "
                 "5,000-24,999: 1 mile; 25,000-49,999: 2 miles; 50,000-99,999: 3 1/2 miles; 100,000+: 5 miles), "
                 "measured from the city-limit polygon. Cities adjust ETJs by agreement and release, and "
                 "SB 2038 (2023) lets landowners petition out, so the radius is the statutory maximum, not a survey."),
        "retrieved": date.today().isoformat(),
        "features": len(feats),
        "simplify_tolerance_m": tol_m,
    }
    with open(os.path.join(OUT, "cities.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  cities: {len(feats):,} polygons -> {dest} ({os.path.getsize(dest)/1e6:.1f} MB)")


if __name__ == "__main__":
    build()

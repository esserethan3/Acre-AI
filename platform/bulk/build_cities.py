#!/usr/bin/env python3
"""
build_cities — Texas city limits as an overlay: data/overlays/cities.geojson.

    python3 platform/bulk/build_cities.py [--from saved.geojson] [--tol METRES]

Source: TxDOT City Boundaries (ArcGIS feature service, 1,227 incorporated
cities with 2020 and 2022 populations). Pulled in pages of 1,000, already in
WGS84. The population is what the statutory ETJ radius turns on (Local
Government Code 212.001), so it is kept on every feature.

FULL PRECISION by default (tolerance 0; coordinates rounded to 5 decimals,
about 1 m). The layer used to be simplified at 30 m. Measured against the
source on 2026-09-23 (precision_audit.py, every indexed centroid): 4,361 of
12,459,998 parcels in 203 counties read a different city, almost all within
30 m of the source edge. A city limit decides whose subdivision rules and
zoning apply, so the edge is kept as TxDOT draws it.

A HOLE IS NO LAND OF THE CITY. The service writes each hole of a city that lies
in several pieces as a polygon of its own, and until 2026-12-30 the layer kept
653 of them, in 95 cities, as the city's land: 320 square miles, 67 of them
another city's (Alamo Heights stood inside San Antonio). tx_geom.with_holes
sets each into the polygon round it.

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


def _pages(src: str | None):
    """The source features: a saved GeoJSON of the layer, or the live service in pages."""
    if src:
        with open(src, encoding="utf-8") as fh:
            yield json.load(fh).get("features") or []
        return
    offset = 0
    while True:
        d = _get({"where": "1=1", "outFields": "CITY_NM,CITY_FIPS,POP2020,POP2022,CNTY_SEAT_FLAG",
                  "outSR": "4326", "f": "geojson", "resultRecordCount": PAGE, "resultOffset": offset})
        page = d.get("features") or []
        yield page
        if len(page) < PAGE:
            return
        offset += PAGE


def build(tol_m: float = 0.0, src: str | None = None) -> None:
    os.makedirs(OUT, exist_ok=True)
    feats, n_src = [], 0
    for page in _pages(src):
        n_src += len(page)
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
    if len(feats) != n_src:
        raise SystemExit(f"{n_src} source polygons, {len(feats)} converted — nothing written")
    dest = os.path.join(OUT, "cities.geojson")
    with open(dest + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(dest + ".tmp", dest)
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
        "holes": sum(len(p) - 1 for f in feats for p in (
            [f["geometry"]["coordinates"]] if f["geometry"]["type"] == "Polygon" else f["geometry"]["coordinates"])),
        "simplify_tolerance_m": tol_m,
        "precision": ("source vertices, coordinates rounded to 5 decimals (~1 m)" if not tol_m else f"simplified at {tol_m:g} m")
                     + ("; replaces a 30 m simplification that put 4,361 parcel centroids on the other side of a city limit "
                        "(precision_audit.py, 2026-09-23)" if not tol_m else ""),
    }
    with open(os.path.join(OUT, "cities.meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(f"  cities: {len(feats):,} polygons -> {dest} ({os.path.getsize(dest)/1e6:.1f} MB)")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", help="a saved GeoJSON of the TxDOT layer instead of the live service")
    ap.add_argument("--tol", type=float, default=0.0, help="simplification tolerance in metres (default 0: the source's own vertices)")
    a = ap.parse_args()
    build(a.tol, a.src)

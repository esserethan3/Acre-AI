#!/usr/bin/env python3
"""
build_hud_fmr — HUD's Fair Market Rents (FMRs) for every Texas county and its
Small Area Fair Market Rents (SAFMRs) for Texas ZIP Code Tabulation Areas,
read once from HUD's own published feature services (ArcGIS Online, owner
HUD.Official.Content):

    python3 platform/bulk/build_hud_fmr.py

    data/market/hud_fmr_tx.json.gz
        {"meta": …,
         "counties": {FIPS5: {"code", "area", "rents": [0BR, 1BR, 2BR, 3BR, 4BR]}},
         "zcta": [{"zcta", "bbox", "rings"}, …],
         "safmr": {ZCTA5: {HUD_CODE: [0BR, 1BR, 2BR, 3BR, 4BR]}}}

WHAT THEY ARE. An FMR is HUD's estimate of the gross rent (shelter plus
essential utilities) of a standard-quality unit, set near the 40th percentile
of recent movers' rents in the FMR area, for each bedroom count. It is a
PAYMENT STANDARD for housing programs (vouchers, HOME rent ceilings, flat
rents), published for a fiscal year (1 October to 30 September) — not a market
rent, not this parcel's achievable rent and not an appraisal input. An SAFMR is
the same figure computed for a ZIP code inside a metropolitan FMR area; HUD
requires its use for vouchers only in designated metros (the designation list
is on HUD's site and is NOT read here), and housing agencies elsewhere may opt
in. A ZIP can overlap several FMR areas; HUD publishes one SAFMR row per
(ZIP, FMR area) pair and every pair is kept.

HOW A PARCEL IS PLACED. The FMR area by the parcel's county: every Texas FMR
area is made of whole counties, so each county's FMR area is found once here by
asking HUD's FMR layer which area contains a point inside the county (shapely's
representative point of the tracked county polygon, else a grid of interior
points until two agree — a county polygon includes bay water HUD's leaves out); an FMR code that names a
county (…N48xxx) must name that county or the build stops. The SAFMR by the
ZCTA polygon under the centroid — HUD's ZCTA polygons, generalised to about
30 m here, so a centroid within 250 m of a ZCTA edge is reported as near it.

VINTAGE. The FMR layer's metadata names FY2026 (ModDate 2025-09-30), while its
description text still reads "FY2024"; the metadata date and the SAFMR item's
"Fiscal Year 2026" agree, and both are recorded in the meta with the conflict.
HUD USER's own FY2026 workbooks (huduser.gov) answer this host with a
bot-challenge page (HTTP 202, empty body) and are not read.

Terms: HUD's item notes (no warranty on spatial or attribute accuracy); U.S.
government work.
"""
from __future__ import annotations
import gzip, hashlib, json, os, ssl, time, urllib.parse, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "market", "hud_fmr_tx.json.gz")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
SVC = "https://services.arcgis.com/VTyQ9soqVukalItT/arcgis/rest/services"
FMR = f"{SVC}/Fair_Market_Rents/FeatureServer/0"
ZCTA = f"{SVC}/HUD_PDR_Small_Area_Fair_Market_Rents/FeatureServer/0"
SAFMR = f"{SVC}/HUD_PDR_Small_Area_Fair_Market_Rents/FeatureServer/1"
ITEMS = {"fmr": "https://www.arcgis.com/home/item.html?id=12d2516901f947b5bb4da4e780e35f07",
         "safmr": "https://www.arcgis.com/home/item.html?id=6458c67bad2a4cc7aa97514ef7ba8a0e"}
FMR_META = "https://www.arcgis.com/sharing/rest/content/items/12d2516901f947b5bb4da4e780e35f07/info/metadata/metadata.xml"
TX_ZCTA = "(GEOID >= '75000' AND GEOID < '80000') OR GEOID LIKE '885%'"
GENERALISE_DEG = 0.0003
_CA = "/root/.ccr/ca-bundle.crt"
BR = ("0BDR", "1BDR", "2BDR", "3BDR", "4BDR")


def _open(url: str, timeout: int = 180) -> bytes:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-hud-fmr)"}), timeout=timeout, context=ctx) as r:
                return r.read()
        except OSError as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"{url}: {last}")


def _get(url: str, params: dict) -> dict:
    d = json.loads(_open(url + "?" + urllib.parse.urlencode(params)))
    if "error" in d:
        raise SystemExit(f"{url}: {str(d['error'])[:200]}")
    return d


def _paged(url: str, params: dict) -> tuple[list, bytes]:
    out, off, h = [], 0, hashlib.sha256()
    while True:
        q = {**params, "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID", "f": "json"}
        raw = _open(url + "/query?" + urllib.parse.urlencode(q))
        h.update(raw)
        d = json.loads(raw)
        if "error" in d:
            raise SystemExit(f"{url}: {str(d['error'])[:200]}")
        feats = d.get("features") or []
        out += feats
        if len(feats) < 1000 and not d.get("exceededTransferLimit"):
            return out, h.hexdigest().encode()
        off += len(feats)


def _count(url: str, where: str) -> int:
    return int(_get(url + "/query", {"where": where, "returnCountOnly": "true", "f": "json"})["count"])


def _areas_in(poly) -> list:
    """FMR rows at points inside the county: its representative point, then a
    grid of interior points until two answer (a county polygon includes bay
    water HUD's land polygons leave out — Galveston's representative point
    falls in the bay). Every answer is returned so the caller can require one
    area."""
    from shapely.geometry import Point
    pts = [poly.representative_point()]
    x0, y0, x1, y1 = poly.bounds
    pts += [q for q in (Point(x0 + (x1 - x0) * (i + 0.5) / 9, y0 + (y1 - y0) * (j + 0.5) / 9) for i in range(9) for j in range(9)) if poly.contains(q)]
    hits = []
    for p in pts:
        d = _get(FMR + "/query", {"geometry": f"{p.x},{p.y}", "geometryType": "esriGeometryPoint", "inSR": 4326,
                                  "spatialRel": "esriSpatialRelIntersects", "outFields": "FMR_CODE,FMR_AREANAME," + ",".join("FMR_" + b for b in BR),
                                  "returnGeometry": "false", "f": "json"})
        hits += [f["attributes"] for f in d.get("features") or []]
        if len(hits) >= 2 or (hits and p is pts[0]):
            break
        time.sleep(0.15)
    return hits


def main() -> None:
    from shapely.geometry import shape
    with open(COUNTIES, encoding="utf-8") as fh:
        cf = json.load(fh)["features"]
    counties: dict = {}
    for f in cf:
        fips = str(f["properties"]["fips"]).zfill(5)
        hits = _areas_in(shape(f["geometry"]))
        if len({h["FMR_CODE"] for h in hits}) != 1:
            raise SystemExit(f"{f['properties']['name']} ({fips}): FMR areas at its interior points {sorted({h['FMR_CODE'] for h in hits})}; nothing written")
        a = hits[0]
        code = a["FMR_CODE"]
        if "N48" in code and not code.endswith("N" + fips):
            raise SystemExit(f"{fips}: FMR code {code} names another county; nothing written")
        rents = [a.get("FMR_" + b) for b in BR]
        if any(not isinstance(r, (int, float)) or r <= 0 for r in rents):
            raise SystemExit(f"{fips}: FMR row without five positive rents ({rents}); nothing written")
        counties[fips] = {"code": code, "area": a["FMR_AREANAME"], "rents": rents}
        time.sleep(0.15)
    if len(counties) != 254:
        raise SystemExit(f"{len(counties)} of 254 counties placed; nothing written")

    n_z = _count(ZCTA, TX_ZCTA)
    zf, zsha = _paged(ZCTA, {"where": TX_ZCTA, "outFields": "GEOID", "returnGeometry": "true", "outSR": 4326,
                             "geometryPrecision": 5, "maxAllowableOffset": GENERALISE_DEG})
    if len(zf) != n_z:
        raise SystemExit(f"ZCTA pull incomplete ({len(zf)} of {n_z}); nothing written")
    zcta = []
    for f in zf:
        rings = (f.get("geometry") or {}).get("rings") or []
        if not rings:
            continue
        xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
        zcta.append({"zcta": str(f["attributes"]["GEOID"]).zfill(5), "bbox": [min(xs), min(ys), max(xs), max(ys)], "rings": rings})

    tx_codes = sorted({c["code"] for c in counties.values() if c["code"].startswith("METRO")})
    where = "HUD_CODE IN (" + ",".join(f"'{c}'" for c in tx_codes) + ")"
    n_s = _count(SAFMR, where)
    sf, ssha = _paged(SAFMR, {"where": where, "outFields": "HUD_CODE,FMR_NAME,ID," + ",".join(f"SAFMR_{b[0]}BR" for b in BR), "returnGeometry": "false"})
    if len(sf) != n_s:
        raise SystemExit(f"SAFMR pull incomplete ({len(sf)} of {n_s}); nothing written")
    safmr: dict = {}
    for f in sf:
        a = f["attributes"]
        rents = [a.get(f"SAFMR_{b[0]}BR") for b in BR]
        if not a.get("ID") or any(not isinstance(r, (int, float)) or r <= 0 for r in rents):
            continue
        safmr.setdefault(str(a["ID"]).zfill(5), {})[a["HUD_CODE"]] = rents

    meta_xml = _open(FMR_META).decode("utf-8", "replace")
    import re
    fy_meta = sorted(set(re.findall(r"FY ?20\d\d", meta_xml)))
    mod = re.findall(r"<ModDate>(\d{8})</ModDate>", meta_xml)
    meta = {"source": "HUD Office of Policy Development and Research — Fair Market Rents and Small Area Fair Market Rents (HUD.Official.Content feature services)",
            "fmr_layer": FMR, "zcta_layer": ZCTA, "safmr_table": SAFMR, "items": ITEMS, "retrieved": date.today().isoformat(),
            "fiscal_year": "FY2026" if fy_meta == ["FY2026"] else None,
            "vintage_evidence": {"fmr_metadata_names": fy_meta, "fmr_metadata_moddate": mod[:1],
                                 "fmr_description_text": "reads 'Date of Coverage: FY2024' (stale text; the metadata and the data edit date say FY2026)",
                                 "safmr_item": "Date of Coverage: Fiscal Year 2026"},
            "effective": "federal fiscal year 1 October 2025 – 30 September 2026",
            "placement": {"fmr": "county → FMR area by HUD's FMR polygon at the county's representative point (every Texas FMR area is whole counties)",
                          "safmr": f"ZCTA polygon under the centroid; HUD's ZCTA polygons generalised to {GENERALISE_DEG} degrees (~30 m); within 250 m of an edge → near"},
            "counts": {"counties": len(counties), "fmr_areas": len({c['code'] for c in counties.values()}), "metro_areas": len(tx_codes),
                       "zcta": len(zcta), "safmr_zips": len(safmr), "safmr_rows": sum(len(v) for v in safmr.values())},
            "sha256": {"zcta_pages": zsha.decode(), "safmr_pages": ssha.decode()},
            "meaning": "payment standards for HUD programs (gross rent incl. utilities, ~40th percentile of recent movers), never a market rent or this parcel's rent",
            "not_read": "HUD's list of metros where SAFMRs are mandatory; huduser.gov FY2026 workbooks (bot challenge, HTTP 202)",
            "terms": "HUD item notes (no warranty); U.S. government work"}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump({"meta": meta, "counties": counties, "zcta": zcta, "safmr": safmr}, fh, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"HUD FMR/SAFMR → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.2f} MB): {meta['counts']}")


if __name__ == "__main__":
    main()

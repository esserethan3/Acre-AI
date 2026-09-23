#!/usr/bin/env python3
"""
build_hud_lihtc — HUD's 2026 LIHTC geographies for Texas, read once from HUD's
own published feature services (ArcGIS Online, owner HUD.Official.Content):

    python3 platform/bulk/build_hud_lihtc.py

    data/incentives/hud_lihtc_2026_tx.json.gz
        {"meta": …, "qct": [GEOID11, …],
         "dda": [{"code", "type", "name", "zcta", "bbox", "rings"}, …]}

WHAT THEY ARE. A Qualified Census Tract (IRC §42(d)(5)(B)(ii)) is a 2020
census tract where at least half the households earn under 60% of area median
gross income or the poverty rate is 25% or more. A Difficult Development Area
(§42(d)(5)(B)(iii)) is an area of high construction, land and utility cost
against income: in metropolitan areas a ZIP Code Tabulation Area ("SA", small
area), elsewhere a whole county ("NM"). A LIHTC building in either may take the
basis boost of up to 130%; that is the whole of it. Neither designation is an
award, an allocation, a credit amount or a statement that a project here would
be competitive — the state's qualified allocation plan decides that.

HOW A PARCEL IS PLACED. QCTs are matched by the parcel's own 2020 tract GEOID
(parcel.tract_geoid, the tract under the centroid); DDAs by point-in-polygon at
the centroid against HUD's polygons, pulled at 1e-5 degree precision (about a
metre). Both are statements about the centroid: a parcel across a boundary may
be partly in and partly out, and the site line says so. HUD's 2026 lists are
effective for allocations and bond issuances from 1 January 2026 under HUD's
notice; an earlier or later year's list can differ, and the §42 rules on which
year's list applies to a given project are the syndicator's question.

Terms: HUD's item notes (no warranty on spatial or attribute accuracy); U.S.
government work. Item ids and the retrieval date go in the meta.
"""
from __future__ import annotations
import gzip, hashlib, json, os, ssl, time, urllib.parse, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "incentives", "hud_lihtc_2026_tx.json.gz")
SVC = "https://services.arcgis.com/VTyQ9soqVukalItT/arcgis/rest/services"
QCT = f"{SVC}/QUALIFIED_CENSUS_TRACTS_2026/FeatureServer/0"
DDA = f"{SVC}/Difficult_Development_Areas_2026/FeatureServer/0"
ITEMS = {"qct": "https://www.arcgis.com/home/item.html?id=f55f80843c9a436ba8e578a54cdd8cea",
         "dda": "https://www.arcgis.com/home/item.html?id=87d645f216024a07936c0f8bb0f20366"}
TX_BOX = {"xmin": -106.65, "ymin": 25.84, "xmax": -93.51, "ymax": 36.5, "spatialReference": {"wkid": 4326}}
_CA = "/root/.ccr/ca-bundle.crt"


def _get(url: str, params: dict) -> dict:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    q = url + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": "Mozilla/5.0 (acre-hud)"}), timeout=180, context=ctx) as r:
                d = json.loads(r.read())
            if "error" in d:
                raise OSError(str(d["error"])[:200])
            return d
        except OSError as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"{url}: {last}")


def _paged(url: str, params: dict) -> list:
    out, off = [], 0
    while True:
        d = _get(url + "/query", {**params, "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "OBJECTID", "f": "json"})
        feats = d.get("features") or []
        out += feats
        if len(feats) < 1000 and not d.get("exceededTransferLimit"):
            return out
        off += len(feats)


def main() -> None:
    q = _paged(QCT, {"where": "STATE='48'", "outFields": "GEOID", "returnGeometry": "false"})
    qct = sorted({str(f["attributes"]["GEOID"]).zfill(11) for f in q if f["attributes"].get("GEOID")})
    d = _paged(DDA, {"where": "1=1", "geometry": json.dumps(TX_BOX), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                     "spatialRel": "esriSpatialRelIntersects", "outFields": "ZCTA5,DDA_CODE,DDA_TYPE,DDA_NAME",
                     "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 5})
    dda = []
    for f in d:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings") or []
        if not rings:
            continue
        xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
        dda.append({"code": a.get("DDA_CODE"), "type": a.get("DDA_TYPE"), "name": a.get("DDA_NAME"),
                    "zcta": str(a["ZCTA5"]).zfill(5) if a.get("ZCTA5") else None,
                    "bbox": [min(xs), min(ys), max(xs), max(ys)], "rings": rings})
    if len(qct) < 500 or len(dda) < 50:
        raise SystemExit(f"incomplete pull (QCT {len(qct)}, DDA {len(dda)}); the old store is kept")
    blob = json.dumps({"qct": qct, "dda": dda}, sort_keys=True).encode()
    meta = {"source": "HUD Office of Policy Development and Research — 2026 Qualified Census Tracts and Difficult Development Areas (LIHTC)",
            "items": ITEMS, "layers": {"qct": QCT, "dda": DDA}, "page": "https://www.huduser.gov/portal/datasets/qct.html",
            "designation_year": 2026, "effective": "allocations and bond issuances from 2026-01-01, per HUD's notice",
            "retrieved": date.today().isoformat(), "sha256": hashlib.sha256(blob).hexdigest(),
            "geography": {"qct": "2020 census tracts (GEOID, 11 digits), Texas", "dda": "metro small-area DDAs by ZCTA (SA) and non-metro county DDAs (NM) intersecting Texas; polygons at 1e-5 degree"},
            "counts": {"qct": len(qct), "dda": len(dda), "dda_sa": sum(1 for x in dda if x["type"] == "SA"), "dda_nm": sum(1 for x in dda if x["type"] == "NM")},
            "terms": "HUD item notes: no warranty on spatial or attribute accuracy; U.S. government work",
            "meaning": "basis-boost eligibility geography under IRC §42(d)(5)(B) — not an award, an allocation or a credit amount"}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump({"meta": meta, "qct": qct, "dda": dda}, fh, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"HUD 2026 → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.2f} MB): {len(qct):,} Texas QCTs, "
          f"{len(dda)} DDAs ({meta['counts']['dda_sa']} small-area, {meta['counts']['dda_nm']} non-metro county)")


if __name__ == "__main__":
    main()

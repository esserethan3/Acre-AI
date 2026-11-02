#!/usr/bin/env python3
"""
build_nri — FEMA's National Risk Index for Texas census tracts and counties,
read once from FEMA's own published feature services (the NRI website's data
page is refused to automated clients at the CDN; the same release is published
by FEMA's ArcGIS Online account, FEMA_NationalRiskIndex):

    python3 platform/bulk/build_nri.py

    data/hazards/nri_tx.json.gz   {"meta": …, "tracts": {GEOID11: row}, "counties": {GEOID5: row}}

A row keeps FEMA's own values, keyed by FEMA's field names so a reader can
check them against the published data dictionary:
    RISK_RATNG / RISK_SCORE          composite Risk Index rating and score (0-100 percentile-based)
    EAL_RATNG / EAL_VALT             Expected Annual Loss rating and total dollars per year for the WHOLE
                                     tract or county (buildings, population equivalence, agriculture)
    SOVI_RATNG / RESL_RATNG          social vulnerability and community resilience ratings
    <HZ>_RISKR / <HZ>_EALT / <HZ>_AFREQ   per hazard: rating, total EAL dollars, annualized frequency
    POPULATION / BUILDVALUE          the tract's population and building value the EAL is computed over

WHAT IT IS NOT. An area's expected annual loss is FEMA's modelled average over
everything in the tract; it is not this parcel's loss, a premium or a
probability of damage, and FEMA's own terms say the index is for planning and is
no substitute for a local risk assessment. Ratings are relative to the nation
("Relatively High" means high among U.S. tracts). The index uses 2020 census
tracts, the same vintage as parcel.tract_geoid.

Terms: FEMA's NRI terms and conditions (planning use; no reverse engineering;
FEMA retains version control). The release version is read from the data
(NRI_VER) and kept in the meta.
"""
from __future__ import annotations
import gzip, hashlib, json, os, ssl, sys, time, urllib.parse, urllib.request
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "hazards", "nri_tx.json.gz")
SVC = "https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services"
LAYERS = {"tracts": f"{SVC}/National_Risk_Index_Census_Tracts/FeatureServer/0",
          "counties": f"{SVC}/National_Risk_Index_Counties/FeatureServer/0"}
ITEM = "https://www.arcgis.com/home/item.html?id=9da4eeb936544335a6db0cd7a8448a51"
# the hazards a Texas developer meets; FEMA's own abbreviations
HAZARDS = {"HAIL": "hail", "TRND": "tornado", "SWND": "strong wind", "IFLD": "inland flooding", "CFLD": "coastal flooding",
           "HRCN": "hurricane", "WFIR": "wildfire", "HWAV": "heat wave", "DRGT": "drought", "WNTW": "winter weather",
           "ISTM": "ice storm", "CWAV": "cold wave", "LTNG": "lightning", "ERQK": "earthquake", "LNDS": "landslide"}
BASE_FIELDS = ["NRI_VER", "STCOFIPS", "COUNTY", "POPULATION", "BUILDVALUE", "RISK_SCORE", "RISK_RATNG", "EAL_VALT", "EAL_SCORE",
               "EAL_RATNG", "SOVI_RATNG", "RESL_RATNG"]
HZ_FIELDS = [f"{h}_{s}" for h in HAZARDS for s in ("RISKR", "EALT", "AFREQ")]
_CA = "/root/.ccr/ca-bundle.crt"


def _get(url: str, params: dict) -> dict:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    q = url + "?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(q, headers={"User-Agent": "Mozilla/5.0 (acre-nri)"}),
                                        timeout=180, context=ctx) as r:
                d = json.loads(r.read())
            if "error" in d:
                raise OSError(str(d["error"])[:200])
            return d
        except OSError as e:
            last = e
            time.sleep(2 * (attempt + 1))
    raise SystemExit(f"{url}: {last}")


def pull(layer: str, key: str) -> tuple[dict, list]:
    fields = list(dict.fromkeys(BASE_FIELDS + HZ_FIELDS + [key]))       # the county layer's key is already a base field
    out, offset, raw = {}, 0, []
    while True:
        d = _get(LAYERS[layer] + "/query", {"where": "STATEABBRV='TX'", "outFields": ",".join(fields), "returnGeometry": "false",
                                 "orderByFields": "OBJECTID", "resultOffset": offset, "resultRecordCount": 2000, "f": "json"})
        feats = d.get("features") or []
        for f in feats:
            a = f["attributes"]
            gid = str(a.get(key) or "").strip()
            if not gid:
                continue
            gid = gid.zfill(11 if layer == "tracts" else 5)          # GEOIDs are strings with their leading zeros
            out[gid] = {k: a.get(k) for k in fields if k != "TRACTFIPS"}
        raw.append(json.dumps(feats, sort_keys=True))
        if len(feats) < 2000 and not d.get("exceededTransferLimit"):
            return out, raw
        offset += len(feats)


def main() -> None:
    tracts, rt = pull("tracts", "TRACTFIPS")
    counties, rc = pull("counties", "STCOFIPS")
    vers = sorted({r.get("NRI_VER") for r in list(tracts.values()) + list(counties.values()) if r.get("NRI_VER")})
    for r in list(tracts.values()) + list(counties.values()):
        r.pop("NRI_VER", None)
    meta = {"source": "FEMA National Risk Index, via FEMA's published ArcGIS feature services", "item": ITEM,
            "layers": LAYERS, "version": vers, "retrieved": date.today().isoformat(),
            "terms": "FEMA NRI terms and conditions: planning purposes; not a substitute for a local risk assessment; no reverse engineering",
            "geography": "2020 census tracts (TRACTFIPS, 11 digits) and counties (STCOFIPS, 5 digits), Texas",
            "hazards": HAZARDS, "counts": {"tracts": len(tracts), "counties": len(counties)},
            "sha256": hashlib.sha256("".join(rt + rc).encode()).hexdigest(),
            "definitions": {"EAL_VALT": "expected annual loss, dollars per year, whole area (buildings + population equivalence + agriculture)",
                            "RISK_RATNG": "composite Risk Index rating relative to all U.S. areas of the same level",
                            "_AFREQ": "annualized frequency: modelled events (or event-days) per year in the area",
                            "_RISKR": "hazard-type risk rating relative to the nation"}}
    if len(tracts) < 6000 or len(counties) != 254:
        raise SystemExit(f"incomplete pull (tracts {len(tracts)}, counties {len(counties)}); the old store is kept")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump({"meta": meta, "tracts": tracts, "counties": counties}, fh, separators=(",", ":"))
    os.replace(tmp, OUT)
    print(f"NRI {vers} → {os.path.relpath(OUT, ROOT)} ({os.path.getsize(OUT) / 1e6:.2f} MB): {len(tracts):,} tracts, {len(counties)} counties")


if __name__ == "__main__":
    main()

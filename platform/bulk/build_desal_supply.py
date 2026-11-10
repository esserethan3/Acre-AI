#!/usr/bin/env python3
"""TWDB's desalination plants by source water and capacity, without their names → data/water/desal_supply.json.

What. TWDB's Operational map service "Desalination Plants" holds the public water supply desalination plants its
Desalination Plant Database tracks: 59 on 2026-10-31, the 59 the database's own application describes. For each, this reads
the county, the water it treats (WaterSource), its operational status, its treatment process, the total dissolved solids
of its raw water as published, its PlantProduction figure, and its position from the layer's Latitude and Longitude fields.

Read without names (round 6, step 55). The query names its fields, and PlantName is not among them; no query asks for
every field. The layer's point geometry is rounded to 0.01 degrees (about a kilometre), so the position is taken from the
Latitude and Longitude attributes, which carry six decimals; it is kept to five.

The figure. PlantProduction is a bare number. TWDB's facts page puts it in million gallons per day, and its prose calls
the same figures both "desalination capacity" and "design capacity" (build_desal_plants.py sets out the evidence). It is kept
as published, with that said, and never called production, spare capacity or water available to anyone.

What it is not. desal_plants.json (build_desal_plants.py) keeps the plant names, for the water-system line; this store is
the oilfield supply row's (desalsupply.py), which names no plant.

Completeness. The layer states its length, and the features read are held to its own count of the same query
(round 6, step 54). The network rule is netrule.py's.

Source (read 2026-10-31):
  https://services.twdb.texas.gov/arcgis/rest/services/Operational/DesalinationPlants/MapServer/0

Usage:
  python3 platform/bulk/build_desal_supply.py
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)
from positions import keep  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

VERSION = "desal-supply-1"
UA = "Mozilla/5.0 (ACRE AI; TWDB desalination plants by source water and capacity)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "desal_supply.json")
LAYER = "https://services.twdb.texas.gov/arcgis/rest/services/Operational/DesalinationPlants/MapServer/0"
FIELDS = ("ObjectId", "County", "WaterSource", "OperationalStatus", "ProcessTypes", "TotalDissolvedSolids", "PlantProduction",
          "Latitude", "Longitude")
NOT_READ = ("PlantName",)
TEXAS = (25.0, 37.0, -107.0, -93.0)


def _get(url: str) -> dict:
    def fetch():
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180) as r:
            body = r.read()
            length = r.headers.get("Content-Length")
        if length is not None and len(body) != int(length):
            raise OSError(f"{len(body):,} of {int(length):,} bytes")
        d = json.loads(body.decode("utf-8", "replace"))
        if isinstance(d, dict) and "error" in d:
            if (d["error"] or {}).get("code") in (403, 407):
                raise netrule.Refused(f"{url.split('?')[0]}: the layer answered {d['error'].get('code')} (not retried)")
            raise ValueError(f"the layer answered an error: {d['error']}")
        return d
    return netrule.retry(fetch, url.split("?")[0])


def pull() -> list[dict]:
    count = int(_get(LAYER + "/query?" + urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"}))["count"])
    d = _get(LAYER + "/query?" + urllib.parse.urlencode({"where": "1=1", "outFields": ",".join(FIELDS), "returnGeometry": "false",
                                                          "orderByFields": "ObjectId", "resultRecordCount": "1000", "f": "json"}))
    feats = d.get("features") or []
    if d.get("exceededTransferLimit"):
        raise RuntimeError("TWDB's desalination layer holds more plants than one page; page it before building")
    netrule.counted(len(feats), count, "TWDB's desalination plants")
    return feats


def _num(v):
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x


def _tds(v) -> dict | None:
    """TWDB's raw-water TDS as published, and its numbers: one figure, or a range written low to high."""
    s = str(v or "").strip()
    if not s or s.lower() in ("no data", "n/a", "na", "none", "unknown"):
        return {"as_published": s or None} if s else None
    nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s)]
    out: dict = {"as_published": s}
    if len(nums) == 1:
        out["value"] = nums[0]
    elif len(nums) == 2 and nums[0] <= nums[1]:
        out["low"], out["high"] = nums
    return out


def normalize(feats: list[dict]) -> tuple[list[dict], dict]:
    plants, dropped = [], collections.Counter()
    for f in feats:
        a = f.get("attributes") or {}
        lat, lon = _num(a.get("Latitude")), _num(a.get("Longitude"))
        if lat is None or lon is None or not (TEXAS[0] <= lat <= TEXAS[1] and TEXAS[2] <= lon <= TEXAS[3]):
            dropped["no Texas position"] += 1
            continue
        mgd = _num(a.get("PlantProduction"))
        p = {"lat": keep(lat), "lon": keep(lon), "county": (a.get("County") or "").strip() or None,
             "water_source": (a.get("WaterSource") or "").strip() or None, "status": (a.get("OperationalStatus") or "").strip() or None,
             "process": (a.get("ProcessTypes") or "").strip() or None, "raw_water_tds": _tds(a.get("TotalDissolvedSolids")),
             "mgd_as_published": mgd, "mgd_text": str(a.get("PlantProduction")).strip() if a.get("PlantProduction") is not None else None,
             "af_yr_converted": round(mgd * 365 * 1e6 / 325851) if mgd is not None else None}
        plants.append(p)
    plants.sort(key=lambda p: (p["county"] or "", p["lat"], p["lon"]))
    return plants, dict(dropped)


def build(out_path: str = OUT_PATH, feats: list[dict] | None = None) -> dict:
    plants, dropped = normalize(pull() if feats is None else feats)
    if not plants:
        raise RuntimeError("TWDB's desalination layer gave no plant with a Texas position; nothing is written")
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(),
            "source": "Texas Water Development Board — Desalination Plants (Operational map service)", "source_url": LAYER,
            "plants": len(plants), "by_source": dict(sorted(collections.Counter(p["water_source"] or "not given" for p in plants).items())),
            "by_status": dict(sorted(collections.Counter(p["status"] or "not given" for p in plants).items())), "dropped": dropped,
            "fields_read": list(FIELDS), "fields_not_read": list(NOT_READ),
            "unit": "million gallons per day (MGD), as TWDB's facts page states it; the service gives none",
            "what_the_figure_is": "TWDB's PlantProduction field; TWDB's prose calls the same figures both desalination capacity "
                                  "and design capacity, and this store does not choose between them",
            "position": "the layer's Latitude and Longitude fields (six decimals, kept to five); its point geometry is "
                        "rounded to 0.01 degrees",
            "note": "a public water supply plant TWDB tracks, serving its own system: not water available to anyone, spare capacity or a buyer"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "plants": plants}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.parse_args(argv)
    m = build()
    print(f"{m['plants']:,} TWDB desalination plants by source water ({m['by_source']}) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

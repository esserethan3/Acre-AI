#!/usr/bin/env python3
"""RRC's commercial waste disposal sites, by permit type → data/water/rrc_waste_sites.json.

What. The Railroad Commission's public GIS viewer carries a point layer, "Commercial Waste Disposal Sites" (layer 36): 88
commercial sites on 2026-10-31, each with RRC's permit type for it — "RECLAMATION_PLANT" (46) or "STATIONARY TREATMENT
FACILITY" (42) — its county, its RRC district office and its position. Its discharge-type and permit-expiration columns
were empty on every site that day; they are read, and kept only where RRC fills them.

Read by type only (round 6, step 55). The query names its fields: OBJECTID, PERMIT_TYPE, DISCHARGE_TYPE,
PERMIT_EXPIRATION, COUNTY, RRC_DISTRICT_OFFICE, LATITUDE, LONGITUDE and the point. The operator, facility-name,
permit-number and permit-URL columns are never asked for, and no query asks for every field.

What it is not. A permit type is all the layer says of a site: not what it takes, treats or holds, its capacity, or whether
it is operating, and nothing about produced water in particular. Round 5, step 44 found nothing RRC publishes that marks a
site as treating or recycling produced water, so none is read so here. The site line (wastesites.py) words each site as
RRC's type and says what the map leaves out.

Completeness. The layer states its length, and the features read are held to the count the layer gives for the same
query (round 6, step 54). The network rule is netrule.py's: a 403 or 407 is never retried; a reset, a timeout, a 429 or a
5xx is tried three more times.

Source (read 2026-10-31):
  https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/36

Usage:
  python3 platform/bulk/build_rrc_waste_sites.py
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import json
import os
import sys
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)
from positions import SCALE, Tally, keep  # noqa: E402  (round 9, step 80: the source's published precision)

VERSION = "rrc-waste-sites-2"
UA = "Mozilla/5.0 (ACRE AI; RRC commercial waste sites by type)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "rrc_waste_sites.json")
LAYER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/36"
FIELDS = ("OBJECTID", "PERMIT_TYPE", "DISCHARGE_TYPE", "PERMIT_EXPIRATION", "COUNTY", "RRC_DISTRICT_OFFICE", "LATITUDE", "LONGITUDE")
NOT_READ = ("OPERATOR_NAME", "LEASE_OR_FACILITY_NAME", "PERMIT_NO", "PERMIT_URL")
PAGE = 1000
TEXAS = (25.0, 37.0, -107.0, -93.0)                      # lat min, lat max, lon min, lon max


def _get(url: str) -> dict:
    def fetch():
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180) as r:
            body = r.read()
            length = r.headers.get("Content-Length")
        if length is not None and len(body) != int(length):
            raise OSError(f"{len(body):,} of {int(length):,} bytes")
        d = json.loads(body.decode("utf-8", "replace"))
        if isinstance(d, dict) and "error" in d:
            code = (d["error"] or {}).get("code")
            if code in (403, 407):
                raise netrule.Refused(f"{url.split('?')[0]}: the layer answered {code} (not retried)")
            raise ValueError(f"the layer answered an error: {d['error']}")
        return d
    return netrule.retry(fetch, url.split("?")[0])


def pull() -> list[dict]:
    """Every site, paged by OBJECTID, held to the layer's own count of the same query."""
    count = int(_get(LAYER + "/query?" + urllib.parse.urlencode({"where": "1=1", "returnCountOnly": "true", "f": "json"}))["count"])
    feats, offset = [], 0
    while True:
        q = {"where": "1=1", "outFields": ",".join(FIELDS), "returnGeometry": "true", "outSR": "4326", "orderByFields": "OBJECTID",
             "resultOffset": str(offset), "resultRecordCount": str(PAGE), "f": "json"}
        d = _get(LAYER + "/query?" + urllib.parse.urlencode(q))
        page = d.get("features") or []
        feats += page
        if not d.get("exceededTransferLimit") or not page:
            break
        offset += len(page)
    netrule.counted(len(feats), count, "RRC's commercial waste disposal sites (layer 36)")
    return feats


def normalize(feats: list[dict]) -> tuple[list[dict], dict]:
    """One record a site: RRC's permit type, its county and district, its point (LATITUDE and LONGITUDE as published, to eight decimals at most: round 9, step 80). Off-Texas or unplaced
    points are counted and left out."""
    sites, dropped = [], collections.Counter()
    for f in feats:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        try:
            lon, lat = float(g["x"]), float(g["y"])
        except (KeyError, TypeError, ValueError):
            try:
                lon, lat = float(a["LONGITUDE"]), float(a["LATITUDE"])
            except (KeyError, TypeError, ValueError):
                dropped["no position"] += 1
                continue
        if not (TEXAS[0] <= lat <= TEXAS[1] and TEXAS[2] <= lon <= TEXAS[3]):
            dropped["outside Texas"] += 1
            continue
        kind = (a.get("PERMIT_TYPE") or "").strip()
        if not kind:
            dropped["no permit type"] += 1
            continue
        s = {"type": kind, "lat": keep(lat), "lon": keep(lon),
             "county": (a.get("COUNTY") or "").strip().upper() or None, "district": (a.get("RRC_DISTRICT_OFFICE") or "").strip() or None}
        for col, key in (("DISCHARGE_TYPE", "discharge"), ("PERMIT_EXPIRATION", "expires")):
            v = (str(a.get(col)).strip() if a.get(col) is not None else "")
            if v:
                s[key] = v
        sites.append(s)
    sites.sort(key=lambda s: (s["type"], s["county"] or "", s["lat"], s["lon"]))
    return sites, dict(dropped)


def build(out_path: str = OUT_PATH, feats: list[dict] | None = None) -> dict:
    sites, dropped = normalize(pull() if feats is None else feats)
    if not sites:
        raise RuntimeError("RRC's layer 36 gave no site with a permit type and a Texas position; nothing is written")
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "source": "Railroad Commission of Texas — public GIS "
            "viewer, Commercial Waste Disposal Sites (layer 36)", "source_url": LAYER,
            "sites": len(sites), "by_type": dict(sorted(collections.Counter(s["type"] for s in sites).items())),
            "dropped": dropped, "fields_read": list(FIELDS), "fields_not_read": list(NOT_READ),
            "filled": {k: sum(1 for s in sites if k in s) for k in ("discharge", "expires")},
            "note": "a site RRC maps as commercial, by its permit type and position only: not what it takes, treats or "
                    "holds, its capacity or whether it is operating"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "sites": sites}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.parse_args(argv)
    m = build()
    print(f"{m['sites']:,} RRC commercial waste sites by type ({m['by_type']}) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

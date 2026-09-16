"""USGS aquifer-code names → data/water/usgs_aquifer_codes.json.

The USGS Water Data OGC API's `aquifer-codes` collection
(https://api.waterdata.usgs.gov/ogcapi/v0/collections/aquifer-codes) lists
every local aquifer code with its name (8,856 codes nationally). The
legacy rdb endpoint the springs builder used answers HTML now; this
collection answers JSON. The store is a plain code → name map with the
count and the read date, so the springs line (and any other USGS-coded
record) can name a code at render time.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "usgs_aquifer_codes.json")
URL = "https://api.waterdata.usgs.gov/ogcapi/v0/collections/aquifer-codes/items"
VERSION = "usgs-aquifer-codes-1"


def fetch() -> dict[str, str]:
    import requests
    names, url, params = {}, URL, {"f": "json", "limit": 10000}
    while url:
        r = requests.get(url, params=params, timeout=120, headers={"User-Agent": "acre-ai water research (python-requests)"})
        r.raise_for_status()
        d = r.json()
        for f in d.get("features") or []:
            p = f.get("properties") or {}
            if p.get("id") and p.get("aquifer_name"):
                names[str(p["id"]).strip()] = str(p["aquifer_name"]).strip()
        nxt = [l.get("href") for l in d.get("links") or [] if l.get("rel") == "next"]
        url, params = (nxt[0], None) if nxt else (None, None)
    return names


def build(out_path: str = OUT) -> dict:
    names = fetch()
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "source": "USGS Water Data OGC API — aquifer-codes collection", "source_url": URL, "codes": len(names),
            "note": "USGS local aquifer codes and their names, nationwide; a name for a code, nothing about any well or parcel."}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "names": dict(sorted(names.items()))}, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(names)} aquifer codes named")
    return meta


if __name__ == "__main__":
    build()
    sys.exit(0)

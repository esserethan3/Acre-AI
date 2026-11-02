"""GWDB drillers' lithology logs → data/water/gwdb_lithology.json.

Reads WellLithology from the GWDB zip build_gwdb.py already downloaded
(data/gwdb/raw/GWDBDownload.zip, sha256 in data/gwdb/gwdb.meta.json):
one row per depth interval with the driller's own description of what
the hole passed through. Kept verbatim (trimmed, at most 60 characters),
in the order filed, keyed by state well number; rows without both
depths are dropped and counted.

A log is what one driller wrote down for one hole on the day it was
drilled: not the aquifer's extent, not a water-bearing thickness, not
what lies under a parcel. gwdbwell.log_clause says so.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_gwdb                                                   # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "gwdb_lithology.json")
META = os.path.join(ROOT, "data", "gwdb", "gwdb.meta.json")
VERSION = "gwdb-lithology-1"
MAX_DESC = 60


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def build(out_path: str = OUT) -> dict:
    import zipfile
    z = zipfile.ZipFile(build_gwdb.RAW)
    wells: dict = {}
    dropped, rows = 0, 0
    for r in build_gwdb._rows(z, "WellLithology"):
        top, bot = _int(r.get("TopDepth")), _int(r.get("BottomDepth"))
        if top is None or bot is None or bot < top:
            dropped += 1
            continue
        desc = re.sub(r"\s+", " ", str(r.get("LithologyDescription") or "")).strip()
        if len(desc) > MAX_DESC:
            desc = desc[:MAX_DESC - 1].rstrip() + "…"
        w = wells.setdefault(str(r["StateWellNumber"]).strip().zfill(7), {"county": r.get("County"), "aquifer": r.get("Aquifer") or None, "log": []})
        w["log"].append([top, bot, desc])
        rows += 1
    for w in wells.values():
        w["log"].sort(key=lambda x: (x[0], x[1]))
    gm = {}
    if os.path.exists(META):
        with open(META, encoding="utf-8") as fh:
            gm = json.load(fh)
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "source": "Texas Water Development Board — Groundwater Database (GWDB), Full GWDB Database Download, table WellLithology",
            "source_url": gm.get("source_url") or build_gwdb.URL, "zip_sha256": gm.get("zip_sha256"), "zip_retrieved": gm.get("retrieved"), "update_cadence": "nightly (the page's own statement)",
            "wells": len(wells), "intervals": rows, "dropped_without_depths": dropped, "units": "depths in feet below land surface as filed", "description_max_chars": MAX_DESC,
            "note": ("the driller's own interval descriptions, verbatim and in filed order, per state well number. What one driller wrote down for one hole on the day it was drilled — not the aquifer's extent, "
                     "not a water-bearing thickness, not what lies under a parcel. TWDB's disclaimer on well data applies. Read at render time by the groundwater_evidence line through gwdbwell.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "wells": wells}, fh, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(wells)} wells, {rows} intervals, {dropped} rows without depths dropped")
    return meta


if __name__ == "__main__":
    build()

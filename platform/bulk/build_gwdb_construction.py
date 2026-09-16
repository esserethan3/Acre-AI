#!/usr/bin/env python3
"""How TWDB's observation wells are built — casing, screens, open hole,
gravel pack, bore — from the GWDB download → data/water/gwdb_construction.json.

What. The Groundwater Database download ACRE already holds (build_gwdb.py,
data/gwdb/raw/GWDBDownload.zip) carries three construction tables the
observation store does not read: WellCasing (each string's type — blank,
screen, perforated or slotted, open hole — with top and bottom depth,
diameter and material), WellFilter (gravel-pack intervals) and
WellBoreHole (bore diameter by depth). This builder reads them from the
same zip and keeps, per state well number, the screened or open intervals
(top, bottom, kind), the depth blank casing reaches, the casing diameter
and material, the gravel-pack intervals and the bore depth. It joins on
the well number the evidence line already cites for a parcel's nearest
measured and sampled wells, so the line can say which interval that
well's readings come from.

What it is not. A screened interval is how one well was built, as
reported to TWDB: not the aquifer's thickness, not where water stands,
not how a new well here should be built. Depths are feet below land
surface as filed; a string without both depths is left out and counted.

Source: the GWDB zip already on disk (its SHA-256 and TWDB's nightly
cadence are in data/gwdb/gwdb.meta.json); TWDB's disclaimer applies.

Usage:
  python3 platform/bulk/build_gwdb_construction.py
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_gwdb import _rows, RAW  # noqa: E402

VERSION = "gwdb-construction-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "gwdb_construction.json")
GWDB_META = os.path.join(ROOT, "data", "gwdb", "gwdb.meta.json")
OPEN_KINDS = {"screen": "screen", "perforated or slotted": "perforated", "open hole": "open hole"}
MATERIAL = {"steel": "steel", "plastic (pvc)": "PVC", "stainless steel": "stainless steel", "galvanized iron": "galvanized iron",
            "wrought iron": "wrought iron", "concrete": "concrete", "fiberglass": "fiberglass"}


def _f(v):
    try:
        x = float(str(v).strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and x >= 0 else None


def build(out_path: str = OUT_PATH, zip_path: str = RAW) -> dict:
    z = zipfile.ZipFile(zip_path)
    wells: dict[str, dict] = {}
    drop = {"casing_without_depths": 0, "filter_without_depths": 0, "bore_without_depths": 0}
    for r in _rows(z, "WellCasing"):
        w = (r.get("StateWellNumber") or "").strip()
        top, bot = _f(r.get("TopDepth")), _f(r.get("BottomDepth"))
        if not w or top is None or bot is None or bot < top:
            drop["casing_without_depths"] += 1
            continue
        e = wells.setdefault(w, {"county": (r.get("County") or "").strip() or None, "aquifer": (r.get("Aquifer") or "").strip() or None,
                                 "open": [], "blank_to": None, "diameter_in": None, "material": None, "filter": [], "bore_to": None})
        kind = OPEN_KINDS.get((r.get("CasingType") or "").strip().lower())
        if kind:
            e["open"].append([round(top), round(bot), kind])
        elif (r.get("CasingType") or "").strip().lower() == "blank":
            e["blank_to"] = max(e["blank_to"] or 0, round(bot))
            if e["diameter_in"] is None:
                e["diameter_in"] = _f(r.get("Diameter"))
                e["material"] = MATERIAL.get((r.get("CasingMaterial") or "").strip().lower())
    for r in _rows(z, "WellFilter"):
        w = (r.get("StateWellNumber") or "").strip()
        top, bot = _f(r.get("TopDepth")), _f(r.get("BottomDepth"))
        if not w or top is None or bot is None or bot < top:
            drop["filter_without_depths"] += 1
            continue
        wells.setdefault(w, {"county": (r.get("County") or "").strip() or None, "aquifer": (r.get("Aquifer") or "").strip() or None,
                             "open": [], "blank_to": None, "diameter_in": None, "material": None, "filter": [], "bore_to": None})["filter"].append([round(top), round(bot)])
    for r in _rows(z, "WellBoreHole"):
        w = (r.get("StateWellNumber") or "").strip()
        bot = _f(r.get("BottomDepth"))
        if not w or bot is None:
            drop["bore_without_depths"] += 1
            continue
        e = wells.get(w)
        if e is not None:
            e["bore_to"] = max(e["bore_to"] or 0, round(bot))
    for e in wells.values():
        e["open"].sort()
        e["filter"].sort()
        for k in ("blank_to", "diameter_in", "material", "bore_to"):
            if e[k] is None:
                del e[k]
        if not e["filter"]:
            del e["filter"]
    gm = {}
    if os.path.exists(GWDB_META):
        with open(GWDB_META, encoding="utf-8") as fh:
            gm = json.load(fh)
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "source": gm.get("source"), "source_url": gm.get("source_url"),
            "zip_sha256": gm.get("zip_sha256"), "zip_retrieved": gm.get("retrieved"), "update_cadence": gm.get("update_cadence"),
            "wells": len(wells), "with_open_interval": sum(1 for e in wells.values() if e["open"]), "with_filter": sum(1 for e in wells.values() if e.get("filter")),
            "dropped": drop, "units": "depths in feet below land surface as filed; diameter in inches",
            "note": ("casing strings by type from WellCasing (screen, perforated or slotted and open hole kept as open intervals; the deepest blank bottom as "
                     "blank_to), gravel-pack intervals from WellFilter, the deepest bore bottom from WellBoreHole; keyed by state well number. How one well was "
                     "built as reported to TWDB — not the aquifer's thickness, not where water stands, not how a new well should be built. TWDB's disclaimer on "
                     "well data applies. Read at render time by the groundwater_evidence line through gwdbwell.py.")}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "wells": dict(sorted(wells.items()))}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


if __name__ == "__main__":
    m = build()
    print(f"{m['wells']:,} wells with construction ({m['with_open_interval']:,} with a screened or open interval, {m['with_filter']:,} with a gravel pack); dropped {m['dropped']} → {OUT_PATH}")

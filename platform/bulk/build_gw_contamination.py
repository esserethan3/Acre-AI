#!/usr/bin/env python3
"""Groundwater contamination cases the Texas Groundwater Protection Committee
reports (TCEQ, RRC and TAGD cases) → data/water/gw_contamination.json.

What. TCEQ's Groundwater Contamination Viewer maps the cases in the
Committee's Joint Groundwater Monitoring and Contamination Report: the
active cases as of each report year and the cases made inactive. This
builder takes the newest active layer (as of 2023: 3,307 points) and the
inactive layer (as of 2023: 1,871 points), each with the reporting agency,
county, file or site name, file number, a description of the
contamination, the case date, its enforcement and activity status and how
well the point is located.

What it is not. A case is an agency file about contamination found at a
site on a date; nearness to one says nothing about the water under a
parcel, and an inactive case is one the agency closed or no longer
reports, not one shown clean. The operator field is not carried. The site
line (gwcontam.py) says so.

Sources (read 2026-09-16):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/GW/GW_Contam_Viewer_PRD/MapServer/23  (active, as of 2023)
  https://gisweb.tceq.texas.gov/arcgis/rest/services/GW/GW_Contam_Viewer_PRD/MapServer/4   (inactive, as of 2023)

Usage:
  python3 platform/bulk/build_gw_contamination.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP  # noqa: E402

VERSION = "gwcontam-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "gw_contamination.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_gw_contamination")
BASE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/GW/GW_Contam_Viewer_PRD/MapServer"
ACTIVE, INACTIVE = BASE + "/23", BASE + "/4"
ACTIVE_AS_OF, INACTIVE_AS_OF = 2023, 2023


def _s(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _date(v) -> str | None:
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        try:
            return _dt.datetime.fromtimestamp(int(v) / 1000, _dt.timezone.utc).date().isoformat()
        except (TypeError, ValueError, OverflowError, OSError):
            return None
    t = _s(v)
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return _dt.datetime.strptime(t[:10], fmt).date().isoformat()
        except ValueError:
            continue
    return t[:10] or None


def normalize(feats: list[dict], active: bool) -> list[dict]:
    out, seen = [], set()
    for f in feats:
        a = f.get("attributes") or {}
        pt = AP.point(f)
        if pt is None:
            continue
        file_no = _s(a.get("FILE_NUMBER"))
        site = _s(a.get("FILE_OR_SITE_NAME") or a.get("FILE_NAME"))
        key = (_s(a.get("AGENCY")), file_no, site, pt)
        if key in seen:
            continue
        seen.add(key)
        out.append({"agency": _s(a.get("AGENCY")), "county": _s(a.get("COUNTY")).title(), "site": site, "file_no": file_no,
                    "contamination": _s(a.get("CONTAMINATION_DESCRIPTION") or a.get("CONTAMINANTS")),
                    "date": _date(a.get("DATE_")), "enforcement": _s(a.get("ENFORCEMENT_STATUS")), "activity": _s(a.get("ACTIVITY_STATUS")),
                    "year_deleted": _s(a.get("YEAR_DELETED")) or None, "active": active,
                    "location_confidence": _s(a.get("GEO_ACC_CONF_LVL") or a.get("GEOLOCATION_ACCURACY_CONFIDENC")),
                    "lat": pt[0], "lon": pt[1]})
    out.sort(key=lambda c: (not c["active"], c["agency"], c["county"], c["file_no"], c["lat"], c["lon"]))
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    from collections import Counter
    cases = normalize(AP.pull(ACTIVE, os.path.join(raw_dir, "active"), do_download, page=2000, precision=8), True)
    cases += normalize(AP.pull(INACTIVE, os.path.join(raw_dir, "inactive"), do_download, page=2000, precision=8), False)
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "sources": {"active": ACTIVE, "inactive": INACTIVE},
            "active_as_of": ACTIVE_AS_OF, "inactive_as_of": INACTIVE_AS_OF, "active": sum(1 for c in cases if c["active"]),
            "inactive": sum(1 for c in cases if not c["active"]), "agencies": dict(Counter(c["agency"] for c in cases).most_common(6)),
            "note": "Texas Groundwater Protection Committee cases as TCEQ maps them: agency file, site, contamination described, status. A case is a file about a site on a date — not a measurement under any parcel; inactive means closed or no longer reported, not shown clean. Read at render time by gwcontam.py."}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "cases": cases}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['active']:,} active (as of {m['active_as_of']}) and {m['inactive']:,} inactive groundwater contamination cases → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

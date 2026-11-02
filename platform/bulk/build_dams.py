#!/usr/bin/env python3
"""
build_dams — Texas's dams from the National Inventory of Dams, pulled once:

    python3 platform/bulk/build_dams.py

    data/facilities/dams.geojson    every NID dam in Texas (7,421 in the 2026-08
                                    inventory) as a point: name, NID id, hazard
                                    potential, NID height and storage, purpose,
                                    river, condition assessment, owner type

USACE's inventory, public domain (nid.sec.usace.army.mil). The hazard class
is about what is DOWNSTREAM if the dam failed — High means probable loss of
life — and says nothing about the dam's condition; the condition assessment
is a separate field and is usually "Not Rated" for a private stock-tank dam.
"""
from __future__ import annotations
import csv, io, os, ssl, sys, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _write, FACILITIES                     # noqa: E402

NID = "https://nid.sec.usace.army.mil/api/nation/csv"
_CA = "/root/.ccr/ca-bundle.crt"


def _num(v):
    try:
        return float(str(v).replace(",", "")) if str(v).strip() else None
    except ValueError:
        return None


def pull() -> tuple:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    b = urllib.request.urlopen(urllib.request.Request(NID, headers={"User-Agent": "Mozilla/5.0"}),
                               timeout=300, context=ctx).read()
    txt = b.decode("utf-8", "replace")
    stamp, body = txt.split("\n", 1)                 # the first line is "Data Last Updated:,YYYY-M-D"
    rows = list(csv.DictReader(io.StringIO(body)))
    return stamp.strip().strip(","), rows


def main() -> None:
    print("National Inventory of Dams → data/facilities/dams.geojson")
    stamp, rows = pull()
    feats = []
    for r in rows:
        if (r.get("State") or "").strip().lower() not in ("texas", "tx"):
            continue
        lat, lon = _num(r.get("Latitude")), _num(r.get("Longitude"))
        if lat is None or lon is None:
            continue
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [round(lon, 6), round(lat, 6)]},
                      "properties": {"KIND": "dam", "NAME": (r.get("Dam Name") or "").strip() or None,
                                     "NID_ID": r.get("NID ID"), "HAZARD": (r.get("Hazard Potential Classification") or "").strip() or None,
                                     "HEIGHT_FT": _num(r.get("NID Height (Ft)")), "STORAGE_AF": _num(r.get("NID Storage (Acre-Ft)")),
                                     "PURPOSE": (r.get("Primary Purpose") or "").strip() or None,
                                     "RIVER": (r.get("River or Stream Name") or "").strip() or None,
                                     "CONDITION": (r.get("Condition Assessment") or "").strip() or None,
                                     "OWNER_TYPE": (r.get("Primary Owner Type") or "").strip() or None,
                                     "YEAR": r.get("Year Completed") or None, "COUNTY": r.get("County")}})
    _write(os.path.join(FACILITIES, "dams.geojson"), feats, {
        "source": "USACE National Inventory of Dams, national CSV — public domain", "url": NID, "inventory": stamp,
        "state": "TX", "fields": {"HAZARD": "High | Significant | Low — what is downstream, not the dam's condition",
                                  "HEIGHT_FT": "NID height", "STORAGE_AF": "NID storage, acre-feet",
                                  "CONDITION": "condition assessment, usually Not Rated for a private dam"},
        "note": "a point, not an inundation map: nothing here says a parcel is downstream"})
    from collections import Counter
    print("  hazard:", dict(Counter(f["properties"]["HAZARD"] for f in feats)))


if __name__ == "__main__":
    main()

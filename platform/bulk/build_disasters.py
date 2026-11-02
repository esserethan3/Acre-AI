#!/usr/bin/env python3
"""
build_disasters — federal disaster declarations per Texas county since 2015,
from OpenFEMA, pulled once:

    python3 platform/bulk/build_disasters.py

    data/facilities/disasters.json   {county: {total, by_type, last_year}} —
                                     major, emergency and fire-management
                                     declarations by incident type, the
                                     COVID "Biological" ones left out

Public domain (OpenFEMA DisasterDeclarationsSummaries v2). A county count of
what Washington declared, not what fell on this parcel: the 2021 ice storm
was declared for every county in the state, and a flood declaration says the
county flooded somewhere.
"""
from __future__ import annotations
import json, os, re, ssl, sys, urllib.parse, urllib.request
from datetime import date
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import FACILITIES                             # noqa: E402

API = "https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries"
SINCE = "2015-01-01"
SKIP_TYPES = ("Biological",)
_CA = "/root/.ccr/ca-bundle.crt"


def pull() -> list:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    out, skip = [], 0
    while True:
        url = API + "?" + urllib.parse.urlencode({
            "$filter": f"state eq 'TX' and declarationDate ge '{SINCE}T00:00:00.000z'",
            "$select": "disasterNumber,declarationDate,incidentType,designatedArea,declarationType",
            "$orderby": "id", "$top": 10000, "$skip": skip})
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (acre-disasters)"}),
                                    timeout=300, context=ctx) as r:
            rows = json.loads(r.read()).get("DisasterDeclarationsSummaries") or []
        out += rows
        if len(rows) < 10000:
            return out
        skip += 10000


def main() -> None:
    print("OpenFEMA disaster declarations, Texas since 2015 → data/facilities/disasters.json")
    counties: dict = {}
    seen = set()
    for r in pull():
        m = re.match(r"^(.*?)\s*\(County\)\s*$", r.get("designatedArea") or "")
        if not m or r.get("incidentType") in SKIP_TYPES:
            continue
        county = m.group(1).strip()
        key = (county, r.get("disasterNumber"))
        if key in seen:                       # one declaration can carry several rows for a county
            continue
        seen.add(key)
        year = int((r.get("declarationDate") or "0000")[:4] or 0)
        d = counties.setdefault(county, {"total": 0, "by_type": {}, "last_year": 0})
        d["total"] += 1
        t = r.get("incidentType") or "other"
        d["by_type"][t] = d["by_type"].get(t, 0) + 1
        d["last_year"] = max(d["last_year"], year)
    dest = os.path.join(FACILITIES, "disasters.json")
    os.makedirs(FACILITIES, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump({"source": "FEMA OpenFEMA DisasterDeclarationsSummaries v2, Texas — public domain", "api": API,
                   "since": SINCE, "retrieved": date.today().isoformat(), "skipped_types": list(SKIP_TYPES),
                   "note": "a county count of federal declarations (major, emergency, fire management), one per "
                           "declaration per county; the 2021 ice storm reached every county",
                   "counties": counties}, fh, separators=(",", ":"), sort_keys=True)
    print(f"  {os.path.basename(dest):<28} {len(counties):>6,} counties  {sum(d['total'] for d in counties.values()):,} declarations")


if __name__ == "__main__":
    main()

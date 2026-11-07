#!/usr/bin/env python3
"""
build_wq_permits — TCEQ's water quality individual permits, active and pending, from TCEQ's own dataset on the Texas
Open Data Portal:

    python3 platform/bulk/build_wq_permits.py

    data/water/wq_permits.json      one record per permit, keyed by TCEQ's permit number (WQ + ten digits)

WHAT. TCEQ's "Water Quality Individual Permits Active/Pending" (data.texas.gov, 7fq8-wig2) lists "the stormwater and
wastewater individual permits administered by the TCEQ Water Quality Division": concentrated animal feeding
operations, conventional water treatment, Phase I municipal separate storm sewer systems, industrial stormwater,
industrial wastewater, public domestic wastewater, private domestic wastewater and reverse osmosis water treatment
(the dataset's own list). Each row is one permit: its number, the kind of authorization, whether TCEQ lists it as
active or pending, the date its coverage began, the regulated entity's number, the county and the coordinates.

WHY. The outfalls line reads TCEQ's outfall map, and a permit appears there only through an outfall: where a permit
lets a discharge enter a water body. A plant whose permit has no outfall on that map (on 2026-11-07, 617 of the 4,107
permits here, the 23 Phase I MS4 permits apart, among them 267 active public domestic wastewater permits and 61
pending applications) was invisible to the line. The permit number is TCEQ's own key on both sides (WQ0010027005 here is outfall permit 10027-005 there), so
the line can tell which permits near a parcel no mapped outfall carries, and say what each one is, in TCEQ's words.

KEPT: the permit number, the authorization type (the dataset's code and its words for it), the status, the date
coverage began, the regulated-entity number (RN), the county, the coordinates as published (a row at 0, 0 has no
location and is kept without one), how far the point lies outside the county its own record names (countyplace.py: the
reader never measures from a point more than a mile out, which disagrees with its own record) and the nearest city.
NOT KEPT: the permittee's name and customer number, the site's name, address and location description. A private
domestic plant's permittee can be a person, and no person's name is stored.

The rows read are held to the portal's own count (the portal sends no length); a type the dataset does not describe
is kept as its code and listed in the meta; and with fewer than 4,000 permits, or a permit number that is not WQ and
ten digits, nothing is written. Queries follow the network rule: a 403 or 407 is refused at once and never retried.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import countyplace                                                 # noqa: E402
import netrule                                                     # noqa: E402
import storeio                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "wq_permits.json")
HOST = "https://data.texas.gov"
DATASET = "7fq8-wig2"
PAGE_URL = f"{HOST}/d/{DATASET}"
UA = "ACRE AI (reading TCEQ's open data)"
_CA = "/root/.ccr/ca-bundle.crt"
FIELDS = ("permit_number", "authorization_type", "authorization_status", "date_coverage_began", "rn",
          "facility_county", "latitude", "longitude", "nearest_city")
MIN_PERMITS = 4000
# The authorization types, in the dataset's own description's words ("Concentrated Animal Feeding Operations (CAFO),
# Conventional Water Treatment, Municipal Separate Storm Sewer System (MS4) Phase I, Industrial Stormwater, Industrial
# Wastewater, Public Domestic Wastewater, Private Domestic Wastewater, and Reverse Osmosis Water Treatment").
TYPE_WORDS = {"CAFO IP": "concentrated animal feeding operation", "CONV WT": "conventional water treatment",
              "MS4 PHI": "Phase I municipal separate storm sewer system", "IND SW": "industrial stormwater",
              "IND WW": "industrial wastewater", "PUB DOM WW": "public domestic wastewater",
              "PRIV DOM WW": "private domestic wastewater", "RO WT": "reverse osmosis water treatment"}
_PERMIT = re.compile(r"^WQ\d{10}$")


def soda(dataset: str, params: dict) -> list:
    """One query of the Texas Open Data Portal under the network rule."""
    url = f"{HOST}/resource/{dataset}.json?" + urllib.parse.urlencode(params)
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)

    def once() -> list:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=300, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    return netrule.retry(once, f"the portal ({dataset})")


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _xy(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if abs(x) > 1e-9 else None


def record(row: dict) -> dict:
    """One portal row as the store keeps it; RuntimeError on a permit number that is not WQ and ten digits."""
    num = _s(row.get("permit_number")).upper()
    if not _PERMIT.match(num):
        raise RuntimeError(f"a permit number that is not WQ and ten digits: {num!r}; nothing is written")
    lat, lon = _xy(row.get("latitude")), _xy(row.get("longitude"))
    if lat is None or lon is None or not (25.0 < lat < 37.0 and -107.0 < lon < -93.0):
        lat = lon = None
    began = _s(row.get("date_coverage_began"))[:10] or None
    return {"permit": num, "type": _s(row.get("authorization_type")).upper(),
            "status": _s(row.get("authorization_status")).upper(),
            "began": None if began in (None, "1800-01-01") else began,
            "rn": _s(row.get("rn")).upper() or None, "county": _s(row.get("facility_county")).title() or None,
            "lat": lat, "lon": lon, "off_county_mi": None, "city": _s(row.get("nearest_city")).title() or None}


def build() -> dict:
    rows = soda(DATASET, {"$select": ",".join(FIELDS), "$order": "permit_number", "$limit": 50000})
    netrule.counted(len(rows), netrule.portal_count(soda, DATASET, {}), DATASET)   # the portal sends no length
    if len(rows) < MIN_PERMITS:
        raise RuntimeError(f"the dataset holds {len(rows)} permits, fewer than {MIN_PERMITS}; nothing is written")
    recs = [record(r) for r in rows]
    if len({r["permit"] for r in recs}) != len(recs):
        raise RuntimeError("a permit number appears twice; nothing is written")
    off = countyplace.miles_outside()
    for r in recs:
        if r["lat"] is not None and r["county"]:
            r["off_county_mi"] = off(r["county"], r["lat"], r["lon"])
    by: dict[str, dict[str, int]] = {}
    for r in recs:
        by.setdefault(r["type"], {}).setdefault(r["status"], 0)
        by[r["type"]][r["status"]] += 1
    unnamed = sorted(t for t in by if t not in TYPE_WORDS)
    return {
        "meta": {
            "version": "wq-permits-1",
            "retrieved": _dt.date.today().isoformat(),
            "source": PAGE_URL,
            "source_name": ("Texas Commission on Environmental Quality - Water Quality Individual Permits "
                            "Active/Pending"),
            "permits": len(recs),
            "by_type_and_status": dict(sorted(by.items())),
            "without_a_location": sum(1 for r in recs if r["lat"] is None),
            "outside_own_county_over_1mi": sum(1 for r in recs if r["off_county_mi"] is not None
                                               and r["off_county_mi"] > countyplace.CONFLICT_MI),
            "county_not_held": sum(1 for r in recs if r["lat"] is not None and r["off_county_mi"] is None),
            "placed": sum(1 for r in recs if r["off_county_mi"] is not None
                          and r["off_county_mi"] <= countyplace.CONFLICT_MI),
            "type_words": TYPE_WORDS,
            "types_the_dataset_does_not_describe": unnamed,
            "kept": "permit number, authorization type, status, coverage-began date, RN, county, coordinates, "
                    "miles outside the record's own county, nearest city",
            "not_kept": "the permittee's name and customer number, the site's name, address and location "
                        "description: a private domestic plant's permittee can be a person",
            "note": "a permit is an authorization, not a measurement and not capacity; a pending one is an "
                    "application TCEQ has not yet acted on, and the dataset does not say whether it is for a new "
                    "permit, an amendment or a renewal",
        },
        "permits": recs,
    }


def main() -> int:
    store = build()
    storeio.write_json(OUT_PATH, store)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['permits']:,} permits, {m['placed']:,} placed, {m['without_a_location']} without a "
          f"location, {m['outside_own_county_over_1mi']} over a mile outside their own county; types the dataset does "
          f"not describe: {m['types_the_dataset_does_not_describe'] or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

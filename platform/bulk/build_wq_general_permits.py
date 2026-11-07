#!/usr/bin/env python3
"""
build_wq_general_permits — TCEQ's water quality general permit authorizations, active and pending, from TCEQ's own
dataset on the Texas Open Data Portal:

    python3 platform/bulk/build_wq_general_permits.py

    data/water/wq_general_permits.json      one record per authorization, keyed by TCEQ's authorization number

WHAT. TCEQ's "Water Quality General Permits Active/Pending" (data.texas.gov, 6pm5-am5m) lists the authorizations
under ten of the stormwater and wastewater general permits its Water Quality Division administers, in the dataset's
own words: TXR040000 MS4 Phase II (notice of intent and waiver), TXR050000 Multi-Sector (notice of intent and no
exposure certification), TXG110000 Concrete Production Facilities, TXG130000 Aquaculture Production, TXG310000 TPDES
Oil and Gas Extraction, TXG340000 Petroleum Bulk Stations and Terminals, TXG500000 Quarries in Certain Water Quality
Protection Areas, TXG640000 Water Treatment Plant, TXG870000 Pesticides and TXG920000 Concentrated Animal Feeding
Operation. Each row is one authorization: its number, TCEQ's program code, the kind (an authorization, a no exposure
certification or a waiver), whether TCEQ lists it as active or pending, the date of its initial approval, the regulated
entity's number, the county and the coordinates.

WHY. A general permit covers a class of facility. A feeding operation, a concrete plant or an industrial yard operates
under the coverage TCEQ grants the whole class, with no individual permit and, mostly, no mapped outfall, so none of
them reached the outfalls line or the individual permits list (build_wq_permits.py). Near a tract, a feedlot or a
batch plant is among the first things a buyer asks about.

KEPT: the authorization number, the program code and the general permit it falls under, the kind, the status, the
initial approval date, the regulated-entity number (RN), the county, the coordinates as published (a row at 0, 0 or
outside Texas has no location and is kept without one), how far the point lies outside the county its own record
names (countyplace.py; a reader never measures from a point more than a mile out) and the nearest city.
NOT KEPT: the permittee (the dataset's principal name) and customer number, the site's name, address and location
description. A feeding operation's or a small plant's operator can be a person, and no person's name is stored.

The rows read are held to the portal's own count (the portal sends no length). The dataset lists some authorizations
more than once, identical in every column read (154 extra rows under 121 numbers on 2026-11-07, 104 of those numbers
feeding operations); each is kept once and the repeats are counted in the meta, and a number listed twice with
different values stops the build. A program code the dataset does not describe is kept as its code and listed in the
meta. With fewer than 15,000 authorizations, or a number that is not TXG or TXR and six more letters or digits,
nothing is written. Queries follow the network rule: a 403 or 407 is refused at once and never retried.
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import countyplace                                                 # noqa: E402
import netrule                                                     # noqa: E402
import storeio                                                     # noqa: E402
from build_wq_permits import HOST, soda                            # noqa: E402  the same portal and client

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "wq_general_permits.json")
DATASET = "6pm5-am5m"
PAGE_URL = f"{HOST}/d/{DATASET}"
FIELDS = ("permit_no", "program_area", "permit_type", "permit_status", "permit_start_dt", "rn", "county_name",
          "physaddr_lat_coord", "physaddr_long_coord", "physaddr_near_city_name")
MIN_AUTHORIZATIONS = 15000
# TCEQ's program codes, each with the master general permit its authorizations fall under (the numbers' own prefixes
# say so: WW92 authorizations are TXG92…, SWD's are TXR05… and the no exposure certifications TXRNE…) and the
# dataset's words for it, singular and plural.
PROGRAMS = {
    "SWM": ("TXR040000", "Phase II municipal separate storm sewer system", "Phase II municipal separate storm sewer systems"),
    "SWD": ("TXR050000", "industrial site under the multi-sector stormwater general permit",
            "industrial sites under the multi-sector stormwater general permit"),
    "WW11": ("TXG110000", "concrete production facility", "concrete production facilities"),
    "WW13": ("TXG130000", "aquaculture production facility", "aquaculture production facilities"),
    "WW31": ("TXG310000", "oil and gas extraction facility", "oil and gas extraction facilities"),
    "WW34": ("TXG340000", "petroleum bulk station or terminal", "petroleum bulk stations or terminals"),
    "WW50": ("TXG500000", "quarry in a water quality protection area", "quarries in a water quality protection area"),
    "WW64": ("TXG640000", "water treatment plant", "water treatment plants"),
    "WW87": ("TXG870000", "pesticide application", "pesticide applications"),
    "WW92": ("TXG920000", "concentrated animal feeding operation", "concentrated animal feeding operations"),
}
KINDS = {"GENERAL PERMIT AUTHORIZATION": "authorization", "GENERAL PERMIT NO EXPOSURE": "no exposure certification",
         "GENERAL PERMIT WAIVER": "waiver"}
_NUMBER = re.compile(r"^TX[GR][0-9A-Z]{6}$")


def _s(v) -> str:
    return " ".join(str(v).split()) if v not in (None, "") else ""


def _xy(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if abs(x) > 1e-9 else None


def record(row: dict) -> dict:
    """One portal row as the store keeps it, before its county test; RuntimeError on an authorization number that is
    not TXG or TXR and six more letters or digits."""
    num = _s(row.get("permit_no")).upper()
    if not _NUMBER.match(num):
        raise RuntimeError(f"an authorization number that is not TXG or TXR and six more: {num!r}; nothing is written")
    lat, lon = _xy(row.get("physaddr_lat_coord")), _xy(row.get("physaddr_long_coord"))
    if lat is None or lon is None or not (25.0 < lat < 37.0 and -107.0 < lon < -93.0):
        lat = lon = None
    prog = _s(row.get("program_area")).upper()
    kind = _s(row.get("permit_type")).upper()
    return {"permit": num, "program": prog, "general_permit": (PROGRAMS.get(prog) or (None,))[0],
            "kind": KINDS.get(kind, kind.lower() or None), "status": _s(row.get("permit_status")).upper(),
            "began": _s(row.get("permit_start_dt"))[:10] or None, "rn": _s(row.get("rn")).upper() or None,
            "county": _s(row.get("county_name")).title() or None, "lat": lat, "lon": lon, "off_county_mi": None,
            "city": _s(row.get("physaddr_near_city_name")).title() or None}


def build() -> dict:
    rows = soda(DATASET, {"$select": ",".join(FIELDS), "$order": "permit_no", "$limit": 50000})
    netrule.counted(len(rows), netrule.portal_count(soda, DATASET, {}), DATASET)   # the portal sends no length
    recs: dict[str, dict] = {}
    repeats: dict[str, int] = {}
    for row in rows:
        r = record(row)
        held = recs.get(r["permit"])
        if held is None:
            recs[r["permit"]] = r
        elif held == r:
            repeats[r["permit"]] = repeats.get(r["permit"], 0) + 1
        else:
            raise RuntimeError(f"{r['permit']} is listed twice with different values; nothing is written")
    if len(recs) < MIN_AUTHORIZATIONS:
        raise RuntimeError(f"the dataset holds {len(recs)} authorizations, fewer than {MIN_AUTHORIZATIONS}; nothing is "
                           "written")
    off = countyplace.miles_outside()
    for r in recs.values():
        if r["lat"] is not None and r["county"]:
            r["off_county_mi"] = off(r["county"], r["lat"], r["lon"])
    out = sorted(recs.values(), key=lambda r: r["permit"])
    by: dict[str, dict[str, int]] = {}
    for r in out:
        k = f"{r['program']} {r['kind']}"
        by.setdefault(k, {}).setdefault(r["status"], 0)
        by[k][r["status"]] += 1
    placed = [r for r in out if r["off_county_mi"] is not None and r["off_county_mi"] <= countyplace.CONFLICT_MI]
    return {
        "meta": {
            "version": "wq-general-permits-1",
            "retrieved": _dt.date.today().isoformat(),
            "source": PAGE_URL,
            "source_name": ("Texas Commission on Environmental Quality - Water Quality General Permits "
                            "Active/Pending"),
            "rows_read": len(rows),
            "authorizations": len(out),
            "listed_more_than_once": {"numbers": len(repeats), "extra_rows": sum(repeats.values())},
            "by_program_kind_and_status": dict(sorted(by.items())),
            "without_a_location": sum(1 for r in out if r["lat"] is None),
            "outside_own_county_over_1mi": sum(1 for r in out if r["off_county_mi"] is not None
                                               and r["off_county_mi"] > countyplace.CONFLICT_MI),
            "county_not_held": sum(1 for r in out if r["lat"] is not None and r["off_county_mi"] is None),
            "placed": len(placed),
            "programs": {k: {"general_permit": v[0], "one": v[1], "many": v[2]} for k, v in PROGRAMS.items()},
            "programs_the_dataset_does_not_describe": sorted({r["program"] for r in out} - set(PROGRAMS)),
            "kept": "authorization number, program code and general permit, kind, status, initial approval date, RN, "
                    "county, coordinates, miles outside the record's own county, nearest city",
            "not_kept": "the permittee (principal name) and customer number, the site's name, address and location "
                        "description: a feeding operation's or a small plant's operator can be a person",
            "note": "coverage under a general permit is an authorization, not a measurement: no discharge, no limit "
                    "met or missed and no inspection is implied. A point more than a mile outside the county its own "
                    "record names is kept and counted, never measured from",
        },
        "permits": out,
    }


def main() -> int:
    store = build()
    storeio.write_json(OUT_PATH, store)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['authorizations']:,} authorizations from {m['rows_read']:,} rows "
          f"({m['listed_more_than_once']['extra_rows']} repeats), {m['placed']:,} placed, {m['without_a_location']} "
          f"without a location, {m['outside_own_county_over_1mi']} over a mile outside their own county; programs the "
          f"dataset does not describe: {m['programs_the_dataset_does_not_describe'] or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

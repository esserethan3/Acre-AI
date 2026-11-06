#!/usr/bin/env python3
"""
build_floodplain_practices — each Texas county's and city's floodplain management practices as the regional flood
planning groups recorded them in the 2023 regional flood plans, from TWDB's State Flood Plan viewer:

    python3 platform/bulk/build_floodplain_practices.py

    data/water/floodplain_practices.json   {"meta": …, "columns": […], "counties": {county FIPS: row},
                                            "municipalities": {ENTITY_ID: row}, "cities": {TxDOT city name: [ENTITY_ID, how]}}

WHAT A ROW IS. One entity's entry in the plans' "Existing Floodplain Management Practices" table (ExFpMP), which TWDB's
Exhibit D, Data Submittal Guidelines for Regional Flood Planning (April 2021, section 3.7, Table 20), defines field by
field:
    FLD_REG    "Does entity have floodplain management regulations?"                                  Yes, No, Unknown
    MIN_CODE   "Has the entity adopted minimum regulations pursuant to Texas Water Code Section 16.3145?" Yes, No
    NFIP       "Is the entity an NFIP participant?"                                                    Yes, No
    HIGHER     "Are higher standards adopted?"                                                         Yes, No
    LEV_ENFRC  "Level of enforcement of practices"                                         High, Moderate, Low, None
    LEV_FPMP   "Floodplain Management Practices"                                         Strong, Moderate, Low, None
    DRAIN_FEE  "Does the entity already have stormwater or drainage fee"                                   Yes, No
The served rows also carry Unknown where the Exhibit lists none, and the four optional fields (HIGHER, LEV_ENFRC,
LEV_FPMP, DRAIN_FEE) are kept as Unknown where blank. Values are stripped (the service has "Unknown " and "No ").

WHAT IT IS NOT. A planning group's entry, not a review of the entity's ordinance, and not FEMA's record of the NFIP:
the line sets the NFIP flag beside FEMA's Community Status Book (nfip_communities.json), which is the program's own
record, and says where they differ. The plans' table puts eleven counties out of the NFIP that FEMA's book has in it,
ten of them in its Emergency Program, and Yoakum County in it, which FEMA's book does not list (read 2026-11-06).

WHICH ENTRY HOLDS A PARCEL. A county's entry by its name: the table's own codes are not used to join, because some are
another entity's: the rows for Galveston, Chambers and Harris counties carry 481080 and 481542, which FEMA's book gives
Jasper County and the Town of Browndell, and the rows for Hidalgo, Lampasas, Hamilton and Comanche counties carry their
county seat's NFIP community number (Hidalgo's its census code too), so the line says those four may be the city's
entry. Each such row is named in the meta, with the name FEMA's book gives a single number. A city's entry by the census place code TxDOT's city layer
(data/overlays/cities.geojson, whose names parcel.in_city carries) shares with the table, else by the NFIP community
FEMA's layer ties the city to (nfip_communities.json's city table), where one table row alone carries it, else by a name
no other table row has. The rule each city took is kept beside it; a city none reaches is listed in the meta.

Every county must match exactly one row by name, a value outside the domains above stops the build, and so do fewer
than 1,200 city rows. TWDB's layer 9 (entities with a stormwater or drainage fee) must be the cities whose DRAIN_FEE is
Yes, and is not kept. Queries follow the network rule (arcgis_pull.query).
"""
from __future__ import annotations

import collections
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import query                                      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "floodplain_practices.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
CITIES = os.path.join(ROOT, "data", "overlays", "cities.geojson")
NFIP = os.path.join(ROOT, "data", "water", "nfip_communities.json")
SERVICE = "https://gis2.twdb.texas.gov/server/rest/services/OOP_FP_SFPV/Floodplain_Management_Map/MapServer"
COUNTY_LAYER, CITY_LAYER, FEE_LAYER = 6, 5, 9
EXHIBIT_D = ("https://www.twdb.texas.gov/flood/planning/planningdocu/2023/doc/05_Exhibit_D_DataSubmittalGuidelines_July2021.pdf",
             "54cf14ed168d4f712a2bcf0fa991c62b644d62b210eb67f1bc62e917e41359be")
FIELDS = ("OBJECTID,ENTITY_ID,ENT_NAME,RFPG_NUM,RFPG_NAME,ENT_TYPE,ACTIVE,FIPS,CID,FLD_REG,MIN_CODE,NFIP,HIGHER,"
          "LEV_ENFRC,LEV_FPMP,DRAIN_FEE")
YES_NO = {"Yes": "yes", "No": "no", "Unknown": "unknown"}
ENFORCEMENT = {"High": "high", "Moderate": "moderate", "Low": "low", "None": "none", "Unknown": "unknown"}
PRACTICES = {"Strong": "strong", "Moderate": "moderate", "Low": "low", "None": "none", "Unknown": "unknown"}
# (served field, store column, its values, required: a blank stops the build rather than reading as Unknown)
VALUES = (("FLD_REG", "regulations", YES_NO, True), ("MIN_CODE", "minimum_code", YES_NO, True),
          ("NFIP", "nfip", YES_NO, True), ("HIGHER", "higher", YES_NO, False),
          ("LEV_ENFRC", "enforcement", ENFORCEMENT, False), ("LEV_FPMP", "practices", PRACTICES, False),
          ("DRAIN_FEE", "drainage_fee", YES_NO, False))
COLUMNS = ["entity_id", "name"] + [c for _f, c, _v, _r in VALUES] + ["active", "rfpg", "fips", "cid"]
DEFINITIONS = {
    "regulations": "Does entity have floodplain management regulations? (FLD_REG)",
    "minimum_code": "Has the entity adopted minimum regulations pursuant to Texas Water Code Section 16.3145? (MIN_CODE)",
    "nfip": "Is the entity an NFIP participant? (NFIP)",
    "higher": "Are higher standards adopted? (HIGHER)",
    "enforcement": "Level of enforcement of practices: High, Moderate, Low, None (LEV_ENFRC)",
    "practices": "Floodplain Management Practices: Strong, Moderate, Low, None (LEV_FPMP)",
    "drainage_fee": "Does the entity already have stormwater or drainage fee (DRAIN_FEE)",
}


def norm(name) -> str:
    """A name compared without case, spaces or punctuation: the plans write "De Witt", the county layer "DeWitt"."""
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def county_norm(name) -> str:
    """A county's name compared as norm() does, with a trailing "County" dropped (one row writes "Hudspeth County")."""
    return norm(re.sub(r"\s+county\s*$", "", str(name or ""), flags=re.I))


def code(v) -> str:
    return str(v or "").strip()


def row(attrs: dict) -> list:
    """One served row in the store's columns: values stripped and checked against their domains."""
    name = code(attrs.get("ENT_NAME"))
    if not name:
        raise RuntimeError(f"a row of TWDB's table has no entity name (ENTITY_ID {attrs.get('ENTITY_ID')!r}); nothing is written")
    out = [code(attrs.get("ENTITY_ID")), name]
    for field, _col, dom, required in VALUES:
        v = code(attrs.get(field))
        if not v and not required:
            v = "Unknown"
        if v not in dom:
            raise RuntimeError(f"{name}: {field} is {attrs.get(field)!r}, not one of {sorted(dom)}; nothing is written")
        out.append(dom[v])
    active = code(attrs.get("ACTIVE"))
    if active not in YES_NO:
        raise RuntimeError(f"{name}: ACTIVE is {attrs.get('ACTIVE')!r}; nothing is written")
    num, rname = code(attrs.get("RFPG_NUM")), code(attrs.get("RFPG_NAME"))
    rfpg = f"Region {num}, {rname}" if num.isdigit() and 1 <= int(num) <= 15 and rname else None
    return out + [YES_NO[active], rfpg, code(attrs.get("FIPS")) or None, code(attrs.get("CID")) or None]


def fetch(layer: int) -> list[dict]:
    url = f"{SERVICE}/{layer}"
    n = int(query(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    rows: list[dict] = []
    while len(rows) < n:
        d = query(url, {"where": "1=1", "outFields": FIELDS, "returnGeometry": "false", "orderByFields": "OBJECTID",
                        "resultOffset": len(rows), "resultRecordCount": 1000, "f": "json"})
        page = [f.get("attributes") or {} for f in d.get("features") or []]
        if not page:
            raise RuntimeError(f"TWDB's layer {layer} stopped at {len(rows)} of {n} rows; nothing is written")
        rows.extend(page)
    return rows


def county_rows(served: list[dict], counties: dict) -> tuple[dict, list[dict]]:
    """{county FIPS: row} by name, every county exactly once, and the rows whose own codes are another entity's."""
    by_norm = {county_norm(n): f for f, n in counties.items()}
    out, notes = {}, []
    for a in served:
        if code(a.get("ENT_TYPE")) != "County":
            raise RuntimeError(f"{a.get('ENT_NAME')!r} on the county layer is a {a.get('ENT_TYPE')!r}; nothing is written")
        f = by_norm.get(county_norm(a.get("ENT_NAME")))
        if f is None:
            raise RuntimeError(f"county {a.get('ENT_NAME')!r} matches no Texas county by name; nothing is written")
        if f in out:
            raise RuntimeError(f"two rows name {counties[f]} County; nothing is written")
        r = row(a)
        out[f] = r
        if r[COLUMNS.index("fips")] not in (None, f):
            notes.append({"county": counties[f], "fips": r[COLUMNS.index("fips")], "cid": r[COLUMNS.index("cid")],
                          "what": "the row carries a census code that is not the county's"})
    if len(out) != len(counties):
        missing = sorted(counties[f] for f in set(counties) - set(out))
        raise RuntimeError(f"{len(out)} county rows against {len(counties)} counties (missing {missing[:5]}); nothing is written")
    return out, notes


def city_rows(served: list[dict], cities: list[dict], nfip_city_cid: dict) -> tuple[dict, dict, list[str]]:
    """({ENTITY_ID: row}, {TxDOT name: [ENTITY_ID, how]}, the TxDOT cities no rule reaches)."""
    rows = {}
    for a in served:
        if code(a.get("ENT_TYPE")) != "Municipality":
            raise RuntimeError(f"{a.get('ENT_NAME')!r} on the city layer is a {a.get('ENT_TYPE')!r}; nothing is written")
        r = row(a)
        if r[0] in rows:
            raise RuntimeError(f"ENTITY_ID {r[0]} is on two rows; nothing is written")
        rows[r[0]] = r
    fi, ci, ni = COLUMNS.index("fips"), COLUMNS.index("cid"), COLUMNS.index("name")
    by_fips, by_cid, by_name = (collections.defaultdict(list) for _ in range(3))
    for k, r in rows.items():
        if r[fi]:
            by_fips[r[fi]].append(k)
        if r[ci] and r[ci] != "999999":
            by_cid[r[ci]].append(k)
        by_name[norm(r[ni])].append(k)
    joined, unmatched = {}, []
    for c in cities:
        name, fips = str(c.get("NAME") or "").strip(), code(c.get("FIPS"))
        if not name:
            continue
        hits = by_fips.get(fips) or []
        if len(hits) == 1:
            joined[name] = [hits[0], "census code"]
            continue
        cid = nfip_city_cid.get(name)
        hits = by_cid.get(cid) or [] if cid else []
        if len(hits) == 1:
            joined[name] = [hits[0], "NFIP community"]
            continue
        hits = by_name.get(norm(name)) or []
        if len(hits) == 1:
            joined[name] = [hits[0], "name"]
            continue
        unmatched.append(name)
    return rows, joined, sorted(unmatched)


def build(out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(COUNTIES, encoding="utf-8") as fh:
        counties = {f["properties"]["fips"]: f["properties"]["name"] for f in json.load(fh)["features"]}
    with open(CITIES, encoding="utf-8") as fh:
        cities = [f.get("properties") or {} for f in json.load(fh)["features"]]
    with open(NFIP, encoding="utf-8") as fh:
        nf = json.load(fh)
    nfip_city_cid = {k: (v or {}).get("cid") for k, v in (nf.get("cities") or {}).items()}
    fema_county_cid = {f: cid for f, cid in (nf.get("counties") or {}).items()}
    served_c, served_m, served_fee = fetch(COUNTY_LAYER), fetch(CITY_LAYER), fetch(FEE_LAYER)
    crows, notes = county_rows(served_c, counties)
    mrows, joined, unmatched = city_rows(served_m, cities, nfip_city_cid)
    if len(mrows) < 1200:
        raise RuntimeError(f"{len(mrows)} city rows, fewer than the 1,200 the layer has held; nothing is written")
    fee = {code(a.get("ENTITY_ID")) for a in served_fee}
    yes_fee = {k for k, r in mrows.items() if r[COLUMNS.index("drainage_fee")] == "yes"}
    if fee != yes_fee:
        raise RuntimeError(f"TWDB's fee layer holds {len(fee)} entities and the city rows say Yes for {len(yes_fee)}: they "
                           "differ; nothing is written")
    ci = COLUMNS.index("cid")
    flagged = {n["county"] for n in notes}
    several = 0
    for f, r in crows.items():
        listed = [c.strip() for c in str(r[ci] or "").split(",") if c.strip()]
        several += len(set(listed)) > 1
        if listed and fema_county_cid.get(f) and fema_county_cid[f] not in listed:
            if counties[f] in flagged:
                for n in notes:
                    if n["county"] == counties[f]:
                        n.update(fema_cid=fema_county_cid[f], what=n["what"] + ", and its NFIP community number is not "
                                 "the one FEMA's layer gives the county")
                continue
            notes.append({"county": counties[f], "fips": r[COLUMNS.index("fips")], "cid": r[ci],
                          "fema_cid": fema_county_cid[f], "what": "none of the row's NFIP community numbers is the one "
                          "FEMA's layer gives the county"})
    # A row carrying one number that is another community's may be that community's entry: the county rows for Hidalgo,
    # Lampasas, Hamilton and Comanche counties carry their county seat's (FEMA's book: "LAMPASAS, CITY OF").
    cols_n = nf.get("columns") or []
    for n in notes:
        listed = [c.strip() for c in str(n.get("cid") or "").split(",") if c.strip()]
        hit = (nf.get("communities") or {}).get(listed[0]) if len(listed) == 1 else None
        if hit:
            n["fema_name"] = dict(zip(cols_n, hit)).get("name")

    def dist(rows, col):
        return dict(collections.Counter(r[COLUMNS.index(col)] for r in rows.values()).most_common())
    meta = {
        "source": "Texas Water Development Board — the 2024 State Flood Plan viewer's Floodplain Management Map: the "
                  "2023 regional flood plans' Existing Floodplain Management Practices table, by county and by city",
        "source_url": SERVICE,
        "layers": {"counties": f"{SERVICE}/{COUNTY_LAYER}", "cities": f"{SERVICE}/{CITY_LAYER}",
                   "fee_check": f"{SERVICE}/{FEE_LAYER}"},
        "read_at": read_at,
        "retrieved": read_at[:10],
        "definitions": DEFINITIONS,
        "exhibit_d": {"url": EXHIBIT_D[0], "sha256": EXHIBIT_D[1],
                      "where": "section 3.7, Existing Floodplain Management Practices [ExFpMP], Table 20"},
        "note": ("A regional flood planning group's entry for each entity, not a review of its ordinance. FEMA's NFIP "
                 "Community Status Book (nfip_communities.json) is the program's record of participation, and the line "
                 "sets the two side by side. Counties are joined by name; a row whose own codes are another entity's is "
                 "listed under codes_not_the_entitys."),
        "counties": len(crows),
        "municipalities": len(mrows),
        "cities_joined": dict(collections.Counter(h for _k, h in joined.values())),
        "cities_unmatched": unmatched,
        "codes_not_the_entitys": notes,
        "county_rows_listing_several_cids": several,
        "county_values": {col: dist(crows, col) for _f, col, _v, _r in VALUES},
        "city_values": {col: dist(mrows, col) for _f, col, _v, _r in VALUES},
    }
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "columns": COLUMNS, "counties": dict(sorted(crows.items())),
                   "municipalities": dict(sorted(mrows.items())), "cities": dict(sorted(joined.items()))},
                  fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("TWDB State Flood Plan — floodplain management practices →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  {m['counties']} counties, {m['municipalities']} cities; TxDOT cities joined {m['cities_joined']}, "
          f"{len(m['cities_unmatched'])} not: {m['cities_unmatched']}; rows with another entity's codes: "
          f"{[n['county'] for n in m['codes_not_the_entitys']]}")

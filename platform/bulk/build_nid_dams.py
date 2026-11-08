#!/usr/bin/env python3
"""
build_nid_dams — the Texas dams in the U.S. Army Corps of Engineers' National Inventory of Dams (NID), each with its
hazard potential, condition assessment and last inspection as USACE publishes them:

    python3 platform/bulk/build_nid_dams.py

    data/water/nid_dams.json   one record per NID structure in Texas: the NID id (and the structure's own id for an
                               associated structure such as a saddle dike), the dam's name where every owner is public,
                               the owner type, county, river or stream, purposes, dam type, height, year completed,
                               storage, surface and drainage areas, the hazard potential, the condition assessment and
                               its date, the last inspection and its frequency, the Emergency Action Plan answer and
                               the plan's last revision, the operational status, the state regulator, an NRCS
                               watershed authority, the date the record was last updated, and the point

WHAT THE NID HOLDS. In USACE's words (the layer's item page), "The National Inventory of Dams (NID) consists of dams
meeting at least one of the following criteria": dams where downstream flooding would likely result in loss of human
life (high hazard potential) or in disruption of access to critical facilities and damage to facilities (significant
hazard potential), and dams that meet minimum height and reservoir size requirements. "The NID does not yet contain all
dams in the U.S. that meet these criteria."

HAZARD POTENTIAL IS NOT CONDITION. In the NID Data Dictionary's words (August 2022), the hazard potential is a "Category
to indicate the potential hazard to the downstream area resulting from failure or mis-operation of the dam or
facilities", and it "does not speak to the condition of the dam or the risk of the dam failing". The condition
assessment is the one that does: "Assessment that best describes the condition of the dam based on available
information".

WHAT IS READ. The NID as Esri's federal data team publishes it on ArcGIS Online (NID_v1, layer 0; "This layer is checked
weekly for updates" from USACE's enterprise source; CC BY 4.0, credited to the U.S. Army Corps of Engineers), the rows
whose STATE is 'Texas', held to the layer's own count, with only the fields in FIELDS. The designer names, the
congressional representative and the dam's other and former names are never requested, and the layer carries no
owner name. A dam's name is requested only for the rows whose every owner type is public (NAMED_WHERE), and held to
that query's own count: NID lists a dam owned by individuals as Private, such a dam is often named for its owner as an
oil lease is, so a dam with any private owner, or with no owner listed, keeps no name. Its NID id, county and river
identify it.

STOPS THE BUILD. A query that is not its own count; a field missing from a row; an NID id not in USACE's form; an id
and structure read twice; a hazard potential, condition, owner type or EAP value not in the dictionary's lists; a name
returned for a dam with a private owner; a point missing; fewer than MIN dams; a 403 or 407, never retried.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import query                                      # noqa: E402
import countyplace                                                 # noqa: E402
from netrule import counted                                        # noqa: E402
from positions import keep                                         # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "nid_dams.json")
LAYER = "https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/NID_v1/FeatureServer/0"
ITEM = "https://www.arcgis.com/home/item.html?id=a4c195b7a6b74f278ff43e5d60c6915d"
DICTIONARY = "https://www.arcgis.com/home/item.html?id=4a48d1f8123c43478922721313a9e2d4"
WHERE = "STATE='Texas'"
PUBLIC = ("Federal", "State", "Local Government", "Public Utility", "Tribe")
NAMED_WHERE = (WHERE + " AND OWNER_TYPES IS NOT NULL AND OWNER_TYPES NOT LIKE '%Private%' "
               "AND OWNER_TYPES NOT LIKE '%Not Listed%'")
FIELDS = ("OBJECTID", "NIDID", "OTHER_STRUCTURE_ID", "IS_ASSOCIATED_STRUCTURE", "OWNER_TYPES", "PRIMARY_OWNER_TYPE",
          "COUNTYSTATE", "RIVER_OR_STREAM", "PRIMARY_PURPOSE", "PURPOSES", "PRIMARY_DAM_TYPE", "NID_HEIGHT",
          "YEAR_COMPLETED", "NID_STORAGE", "SURFACE_AREA", "DRAINAGE_AREA", "LAST_INSPECTION_DATE",
          "INSPECTION_FREQUENCY", "HAZARD_POTENTIAL", "CONDITION_ASSESSMENT", "CONDITION_ASSESS_DATE", "EAP_PREPARED",
          "EAP_LAST_REV_DATE", "OPERATIONAL_STATUS", "OPERATIONAL_STATUS_DATE", "STATE_REGULATORY_AGENCY",
          "FEDERALLY_REGULATED_DAM", "NRCS_WATERSHED_DAM_AUTH", "DATA_UPDATED", "LATITUDE", "LONGITUDE")
NAME_FIELDS = ("OBJECTID", "NIDID", "OTHER_STRUCTURE_ID", "IS_ASSOCIATED_STRUCTURE", "OWNER_TYPES", "NAME")
NEVER = ("NAME", "OTHER_NAMES", "FORMER_NAMES", "DESIGNER_NAMES", "CONG_REPRESNTATIVE", "OWNER_NAMES")
HAZARDS = ("High", "Significant", "Low", "Undetermined", "Not Available")
CONDITIONS = ("Satisfactory", "Fair", "Poor", "Unsatisfactory", "Not Rated", "Not Available")
OWNERS = PUBLIC + ("Private", "Not Listed")
EAPS = ("Yes", "No", "Not Required")
MIN = 7000
PAGE = 2000
_ID = re.compile(r"^[A-Z]{2}\d{5}$")


def _words(v) -> str | None:
    s = " ".join(str(v).split()) if v is not None else ""
    return s or None


def _day(ms) -> str | None:
    """An ArcGIS date (milliseconds since 1970, UTC) as its UTC day."""
    if ms in (None, ""):
        return None
    return _dt.datetime.fromtimestamp(int(ms) / 1000, tz=_dt.timezone.utc).date().isoformat()


def _num(v):
    if v in (None, ""):
        return None
    f = float(v)
    return int(f) if f == int(f) else round(f, 2)


def _owners(v) -> list[str]:
    return [t.strip() for t in re.split(r"[;,]", str(v or "")) if t.strip()]


def rows(where: str, fields: tuple, log=print) -> list[dict]:
    """Every row of the layer for the where clause, with only the fields asked, held to the layer's own count."""
    n = int(query(LAYER, {"where": where, "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < max(n, 0):
        d = query(LAYER, {"where": where, "outFields": ",".join(fields), "orderByFields": "OBJECTID",
                          "resultOffset": len(out), "resultRecordCount": PAGE, "returnGeometry": "false",
                          "f": "json"})
        got = [f.get("attributes") or {} for f in d.get("features") or []]
        if not got:
            break
        out.extend(got)
    counted(len(out), n, f"the NID layer, {where}")
    for a in out:
        extra = [k for k in a if k not in fields]
        missing = [k for k in fields if k not in a]
        if extra or missing:
            raise RuntimeError(f"an NID row came back with {extra or 'no field'} never asked and without {missing or 'none'}; "
                               "nothing is written")
    log(f"NID, {where}: {len(out):,} rows")
    return out


def _check(a: dict) -> None:
    nid = a["NIDID"]
    if not _ID.match(str(nid or "")):
        raise RuntimeError(f"an NID id {nid!r} not in USACE's form; nothing is written")
    for f, allowed in (("HAZARD_POTENTIAL", HAZARDS), ("CONDITION_ASSESSMENT", CONDITIONS),
                       ("PRIMARY_OWNER_TYPE", OWNERS), ("EAP_PREPARED", EAPS)):
        if a.get(f) is not None and a[f] not in allowed:
            raise RuntimeError(f"NID {nid}: {f} {a[f]!r} is not in the dictionary's list; nothing is written")
    if any(t not in OWNERS for t in _owners(a.get("OWNER_TYPES"))):
        raise RuntimeError(f"NID {nid}: an owner type {a.get('OWNER_TYPES')!r} not in the dictionary's list; "
                           "nothing is written")
    if a.get("LATITUDE") is None or a.get("LONGITUDE") is None:
        raise RuntimeError(f"NID {nid} has no point; nothing is written")


def _key(a: dict) -> str:
    """The NID id, and the structure's own id for an associated structure (LA00030's three Texas dikes share its id)."""
    s = _words(a.get("OTHER_STRUCTURE_ID"))
    return a["NIDID"] + (f"/{s}" if s and a.get("IS_ASSOCIATED_STRUCTURE") == "Yes" else "")


def record(a: dict, name: str | None, off) -> dict:
    owners = _owners(a.get("OWNER_TYPES"))
    county = None
    cs = _words(a.get("COUNTYSTATE"))
    if cs and cs.endswith(", Texas"):
        county = cs[: -len(", Texas")]
    lat, lon = keep(a["LATITUDE"]), keep(a["LONGITUDE"])
    rec = {
        "id": a["NIDID"], "structure": _words(a.get("OTHER_STRUCTURE_ID")) if a.get("IS_ASSOCIATED_STRUCTURE") == "Yes"
        else None,
        "name": name, "public": bool(owners) and all(t in PUBLIC for t in owners),
        "owner_type": a.get("PRIMARY_OWNER_TYPE"), "owner_types": owners, "county": county,
        "river": _words(a.get("RIVER_OR_STREAM")), "purpose": _words(a.get("PRIMARY_PURPOSE")),
        "purposes": _words(a.get("PURPOSES")), "dam_type": _words(a.get("PRIMARY_DAM_TYPE")),
        "height_ft": _num(a.get("NID_HEIGHT")), "year": _num(a.get("YEAR_COMPLETED")),
        "storage_af": _num(a.get("NID_STORAGE")), "surface_ac": _num(a.get("SURFACE_AREA")),
        "drainage_sqmi": _num(a.get("DRAINAGE_AREA")), "hazard": a.get("HAZARD_POTENTIAL"),
        "condition": a.get("CONDITION_ASSESSMENT"), "condition_on": _day(a.get("CONDITION_ASSESS_DATE")),
        "inspected": _day(a.get("LAST_INSPECTION_DATE")), "inspect_every_yr": _num(a.get("INSPECTION_FREQUENCY")),
        "eap": a.get("EAP_PREPARED"), "eap_revised": _day(a.get("EAP_LAST_REV_DATE")),
        "status": _words(a.get("OPERATIONAL_STATUS")), "status_on": _day(a.get("OPERATIONAL_STATUS_DATE")),
        "regulator": _words(a.get("STATE_REGULATORY_AGENCY")),
        "federally_regulated": a.get("FEDERALLY_REGULATED_DAM") == "Yes",
        "nrcs": None if _words(a.get("NRCS_WATERSHED_DAM_AUTH")) in (None, "N/A") else _words(a["NRCS_WATERSHED_DAM_AUTH"]),
        "updated": _day(a.get("DATA_UPDATED")), "lat": lat, "lon": lon,
    }
    rec["off_county_mi"] = off(county, lat, lon) if county else None
    return {k: v for k, v in rec.items() if v is not None or k in ("name", "off_county_mi")}


def build(log=print) -> dict:
    base = rows(WHERE, FIELDS, log)
    named = rows(NAMED_WHERE, NAME_FIELDS, log)
    seen: set[str] = set()
    for a in base:
        _check(a)
        k = _key(a)
        if k in seen:
            raise RuntimeError(f"NID {k} read twice; nothing is written")
        seen.add(k)
    names: dict[str, str] = {}
    for a in named:
        owners = _owners(a.get("OWNER_TYPES"))
        if not owners or any(t not in PUBLIC for t in owners):
            raise RuntimeError(f"a name came back for NID {a.get('NIDID')}, whose owners are {owners}; nothing is written")
        if _words(a.get("NAME")):
            names[_key(a)] = _words(a["NAME"]) or ""
    off = countyplace.miles_outside()
    recs = sorted((record(a, names.get(_key(a)), off) for a in base),
                  key=lambda r: (r["id"], r.get("structure") or ""))
    if len({r["id"] for r in recs}) < MIN:
        raise RuntimeError(f"{len(recs):,} Texas dams in the NID, fewer than {MIN:,}; nothing is written")

    def by(f: str) -> dict[str, int]:
        vals = sorted({str(r[f]) for r in recs if r.get(f)})
        return {v: sum(1 for r in recs if r.get(f) == v) for v in vals}
    meta = {
        "source": "U.S. Army Corps of Engineers, National Inventory of Dams, as Esri's federal data team publishes it on "
                  "ArcGIS Online (NID_v1), the Texas rows",
        "layer": LAYER, "item": ITEM, "dictionary": DICTIONARY, "license": "CC BY 4.0, credited to USACE",
        "retrieved": _dt.date.today().isoformat(),
        "records_updated_to": max((r["updated"] for r in recs if r.get("updated")), default=None),
        "structures": len(recs), "dams": len({r["id"] for r in recs}),
        "associated_structures": sum(1 for r in recs if r.get("structure")),
        "named": sum(1 for r in recs if r.get("name")), "unnamed_not_public": sum(1 for r in recs if not r["public"]),
        "by_hazard": by("hazard"), "by_condition": by("condition"), "by_owner_type": by("owner_type"),
        "nrcs_watershed_dams": sum(1 for r in recs if r.get("nrcs")),
        "unplaced": sum(1 for r in recs if r.get("off_county_mi") is None
                        or r["off_county_mi"] > countyplace.CONFLICT_MI),
        "never_requested": [f for f in NEVER if f != "NAME"],
        "name_rule": "a dam's name is requested only where every owner type is public (" + ", ".join(PUBLIC) + ")",
    }
    meta.update(layer_dates())
    log(f"NID Texas: {meta['dams']:,} dams ({meta['structures']:,} structures), {meta['by_hazard']}")
    return {"meta": meta, "dams": recs}


def layer_dates() -> dict:
    """The layer's own edit dates (editingInfo), the date the mirror last changed its data."""
    import ssl
    import urllib.request
    from arcgis_pull import UA, _CA                                 # noqa: E402
    from netrule import retry                                       # noqa: E402
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)

    def once():
        with urllib.request.urlopen(urllib.request.Request(LAYER + "?f=json", headers={"User-Agent": UA}),
                                    timeout=120, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    info = (retry(once, LAYER) or {}).get("editingInfo") or {}
    return {"layer_data_edited": _day(info.get("dataLastEditDate")),
            "source_date": _day(info.get("dataLastEditDate"))}


def main() -> int:
    d = build()
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(d, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, OUT)
    print(f"  {os.path.relpath(OUT, ROOT)}  {os.path.getsize(OUT) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())

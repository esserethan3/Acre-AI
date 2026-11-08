#!/usr/bin/env python3
"""
build_tmdl_watersheds — the watersheds of TCEQ's total maximum daily loads (TMDLs) and their implementation plans
(I-Plans), from TCEQ's own TMDL map service, with the adoption and approval dates of TCEQ's summary table:

    python3 platform/bulk/build_tmdl_watersheds.py

    data/overlays/tmdl_watersheds.geojson   one boundary per TMDL project watershed, per assessment unit watershed and per
                                            I-Plan area: TCEQ's TMDL id, the project's name, the pollutant in TCEQ's words,
                                            the fiscal year of adoption, the I-Plan, and for an assessment unit the dates
                                            TCEQ adopted and EPA approved its TMDL

WHAT A TMDL IS. In TCEQ's words (TMDLs and Their Implementation), "A TMDL is like a budget for pollution—determining
how much is too much of a particular pollutant. In other words, it estimates the amount (or load) of a pollutant that
a body of water can assimilate and still support its designated uses", and "An I-Plan puts the TMDL into action by
outlining the steps necessary to reduce pollutant loads through regulatory and voluntary activities". In EPA's words
(Overview of TMDLs), a TMDL "allocates load reductions necessary to the source(s) of the pollutant": point sources
"subject to regulation under the National Pollutant Discharge Elimination System (NPDES) program, e.g. wastewater
treatment facilities, some stormwater discharges and concentrated animal feeding operations (CAFOs)" receive a
wasteload allocation.

WHAT IS READ. gisweb.tceq.texas.gov, Public/TMDL_Data/MapServer: layer 1 (TMDL Projects), layer 0 (Addendum
Watersheds, one per assessment unit) and layer 2 (I-Plans), each held to its own count, with only the fields in
FIELDS: never a nonpoint source project's contract, contractor, description or dates, which layer 1 repeats a
watershed once for each. A project watershed is kept once per TMDL id and distinct boundary. TCEQ's "Summary of
Completed TMDLs and I-Plans" table, linked from the TMDL program page, gives each assessment unit's segment, pollutant,
use, the date TCEQ adopted its TMDL, the date EPA approved it and the I-Plan's status and approval date; it is joined
by assessment unit id.

STOPS THE BUILD. A layer that is not its own count; a field missing from a layer or a column from the table; a
pollutant code with no words here; a boundary missing; fewer than MIN of any kind; a 403 or 407, never retried.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import io
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arcgis_pull import query                                      # noqa: E402
from build_facilities import _feature, _write, OVERLAYS            # noqa: E402
from netrule import Refused, retry                                 # noqa: E402

SERVICE = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/TMDL_Data/MapServer"
PAGE_URL = "https://www.tceq.texas.gov/waterquality/tmdl"
TABLE_LINK = re.compile(r'href="([^"]*tmdl_summary_table[^"]*\.xlsx)"', re.I)
LAYERS = {
    "project": (1, "OBJECTID,TMDL_DOCID_1,TMDL_DOC,PARAMETER,FY_ADOPT,IPLANNAME,AU_ID"),
    "au": (0, "OBJECTID,AU_ID,PARAMETER,STATUS,TYPE,TMDL_ID_AW,DATE_"),
    "iplan": (2, "OBJECTID,IPLANID,IPLANNA,PARAMETER,DATE_"),
}
NEVER = ("CONTRACTNO", "CONTRACTOR", "DESCRIPTIO", "NPSPROJECTNAME", "PARTNERPAGE", "STARTDATE", "ENDDATE")
HEADER = ["AU ID", "Segment", "Parameter", "Use", "TMDL Type", "Adoption", "EPA Approval Date", "I-plan Status",
          "I-plan Approval Date", "Status of TMDL AU", "Webpage"]
# the layers' pollutant codes, in the words of TCEQ's summary table where it has them
WORDS = {"BacT": "bacteria", "BacT Oyster": "bacteria in oyster waters", "DO": "dissolved oxygen",
         "BacT, DO": "bacteria and dissolved oxygen", "DO, BacT, pH": "dissolved oxygen, bacteria and pH", "TDS, Chloride": "total dissolved solids and chloride",
         "TDS, Sulfate": "total dissolved solids and sulfate", "Phosphorus": "phosphorus", "Zinc": "zinc",
         "Salinity": "salinity", "PCB": "PCBs", "Nitrate-Nitrogen": "nitrate-nitrogen", "Atrazine": "atrazine",
         "Legacy": "legacy pollutants"}
MIN = {"project": 50, "au": 100, "iplan": 30}
SIMPLIFY_M = 30.0
UA = "Mozilla/5.0 (ACRE AI; water layers)"
_CA = "/root/.ccr/ca-bundle.crt"
_AU = re.compile(r"^\d{4}[A-Z]{0,2}_\d{2}$")


def _words(s) -> str:
    return " ".join(str(s or "").split())


def _get(url: str) -> bytes:
    """One file under the network rule, the length the server states; redirects followed (TCEQ moves the table)."""
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)

    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=180, context=ctx) as resp:
                body = resp.read()
                n = resp.headers.get("Content-Length")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{url}: refused ({e.code}), not retried") from e
            raise
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        return body
    return retry(once, url)


def layer(kind: str) -> list[dict]:
    """Every feature of one layer (GeoJSON in WGS84), its fields only those in LAYERS, held to the layer's count."""
    lid, fields = LAYERS[kind]
    url = f"{SERVICE}/{lid}"
    n = int(query(url, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(url, {"where": "1=1", "outFields": fields, "returnGeometry": "true", "outSR": "4326",
                        "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": 500,
                        "f": "geojson"})
        got = d.get("features") or []
        if not got:
            break
        out.extend(got)
    if n < 0 or len(out) != n:
        raise RuntimeError(f"TCEQ's TMDL layer {lid}: {len(out):,} features read against the {n:,} it counts; nothing "
                           "is written")
    for f in out:
        p = f.get("properties") or {}
        if any(k in p for k in NEVER):
            raise RuntimeError(f"TCEQ's TMDL layer {lid} returned a field that was never requested; nothing is written")
        missing = [k for k in fields.split(",") if k not in p]
        if missing:
            raise RuntimeError(f"TCEQ's TMDL layer {lid} has no {', '.join(missing)}; nothing is written")
        if not f.get("geometry"):
            raise RuntimeError(f"TCEQ's TMDL layer {lid}, feature {p.get('OBJECTID')}, has no boundary; nothing is "
                               "written")
    return out


def table() -> tuple[dict[str, list[dict]], str | None]:
    """AU id -> its rows in TCEQ's summary table, the link read from the TMDL program page; and the day the workbook's
    own properties say it was last modified."""
    import openpyxl
    page = _get(PAGE_URL).decode("utf-8", "replace")
    m = TABLE_LINK.search(page)
    if not m:
        raise RuntimeError("the TMDL program page no longer links its summary table; nothing is written")
    href = m.group(1)
    url = href if href.startswith("http") else "https://www.tceq.texas.gov" + href
    wb = openpyxl.load_workbook(io.BytesIO(_get(url)), read_only=True, data_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    head = [_words(h) for h in rows[0][:len(HEADER)]]
    if head != HEADER:
        raise RuntimeError(f"TCEQ's TMDL summary table has the header {head!r}; nothing is written")
    out: dict[str, list[dict]] = {}
    for r in rows[1:]:
        if not r or not r[0]:
            continue
        d = dict(zip(HEADER, r))
        au = _words(d["AU ID"]).upper()
        out.setdefault(au, []).append({
            "segment": _words(d["Segment"]) or None, "pollutant": _words(d["Parameter"]) or None,
            "use": _words(d["Use"]) or None, "type": _words(d["TMDL Type"]) or None,
            "adopted": _day(d["Adoption"]), "epa_approved": _day(d["EPA Approval Date"]),
            "iplan": _words(d["I-plan Status"]) or None, "iplan_approved": _day(d["I-plan Approval Date"]),
            "status": _words(d["Status of TMDL AU"]) or None})
    return out, _day(wb.properties.modified)


def _day(v) -> str | None:
    if v in (None, ""):
        return None
    if isinstance(v, _dt.datetime):
        return v.date().isoformat()
    if isinstance(v, _dt.date):
        return v.isoformat()
    s = _words(v)
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y"):
        try:
            return _dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _acres(geom: dict) -> float:
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    return round(transform(to_m, shape(geom)).area / 4046.8564224, 1)


def _pollutant(code) -> str:
    c = _words(code)
    if c not in WORDS:
        raise RuntimeError(f"a TMDL pollutant code {c!r} with no words here; nothing is written")
    return WORDS[c]


def features(raw: dict[str, list[dict]], rows: dict[str, list[dict]]) -> list[dict]:
    feats, seen = [], set()
    for f in raw["project"]:
        p = f["properties"]
        key = (_words(p["TMDL_DOCID_1"]), hashlib.md5(json.dumps(f["geometry"], sort_keys=True).encode()).hexdigest())
        if key in seen:
            continue
        seen.add(key)
        au = _words(p.get("AU_ID")).upper() or None
        props = {"KIND": "project", "TMDL_ID": key[0] or None, "NAME": _words(p["TMDL_DOC"]) or None,
                 "POLLUTANT": _pollutant(p["PARAMETER"]), "FY_ADOPTED": _words(p["FY_ADOPT"]) or None,
                 "IPLAN": _words(p["IPLANNAME"]) or None, "AU_ID": au if au and _AU.match(au) else None,
                 "ACRES": _acres(f["geometry"])}
        ff = _feature(f["geometry"], {k: v for k, v in props.items() if v is not None}, SIMPLIFY_M, nd=6)
        if ff:
            feats.append(ff)
    for f in raw["au"]:
        p = f["properties"]
        au = _words(p["AU_ID"]).upper()
        if not _AU.match(au):
            raise RuntimeError(f"TCEQ's addendum watersheds hold an assessment unit {au!r}; nothing is written")
        poll = _pollutant(p["PARAMETER"])
        # the table's rows for the same pollutant: its words begin with the layer's ("PCBs in tissue" for PCB)
        mine = [r for r in rows.get(au, []) if r["pollutant"] and r["pollutant"].lower().split()[0] == poll.lower().split()[0]]
        props = {"KIND": "au", "AU_ID": au, "TMDL_ID": _words(p["TMDL_ID_AW"]) or None, "POLLUTANT": poll,
                 "STATUS": _words(p["STATUS"]) or None, "ADDENDUM": _words(p["TYPE"]) == "Addendum",
                 "SEGMENT": next((r["segment"] for r in mine if r["segment"]), None),
                 "ADOPTED": max((r["adopted"] for r in mine if r["adopted"]), default=None),
                 "EPA_APPROVED": max((r["epa_approved"] for r in mine if r["epa_approved"]), default=None),
                 "IPLAN_APPROVED": max((r["iplan_approved"] for r in mine if r["iplan_approved"]), default=None),
                 "ACRES": _acres(f["geometry"])}
        ff = _feature(f["geometry"], {k: v for k, v in props.items() if v is not None}, SIMPLIFY_M, nd=6)
        if ff:
            feats.append(ff)
    for f in raw["iplan"]:
        p = f["properties"]
        props = {"KIND": "iplan", "IPLAN_ID": _words(p["IPLANID"]) or None, "NAME": _words(p["IPLANNA"]) or None,
                 "POLLUTANT": _pollutant(p["PARAMETER"]), "ACRES": _acres(f["geometry"])}
        ff = _feature(f["geometry"], {k: v for k, v in props.items() if v is not None}, SIMPLIFY_M, nd=6)
        if ff:
            feats.append(ff)
    return feats


def build(log=print) -> dict:
    raw = {k: layer(k) for k in LAYERS}
    rows, modified = table()
    feats = features(raw, rows)
    by = {k: sum(1 for f in feats if f["properties"]["KIND"] == k) for k in LAYERS}
    for k, n in by.items():
        if n < MIN[k]:
            raise RuntimeError(f"TCEQ's TMDL layers hold {n} {k} boundaries, fewer than {MIN[k]}; nothing is written")
    meta = {"source": "TCEQ TMDL map service (gisweb.tceq.texas.gov, Public/TMDL_Data: TMDL Projects, Addendum "
                      "Watersheds, I-Plans) and TCEQ's Summary of Completed TMDLs and I-Plans",
            "service": SERVICE, "retrieved": _dt.date.today().isoformat(), "simplified_m": SIMPLIFY_M,
            "read": {k: len(v) for k, v in raw.items()}, "kept": by, "table_rows": sum(len(v) for v in rows.values()),
            "table_units": len(rows), "never_requested": list(NEVER)}
    # the source's own dates: the workbook's last modification and each dated layer's DATE_ (TCEQ stamps one date on
    # every feature of a layer); TCEQ states no schedule, so these are what a recheck compares
    dates = {k: max(filter(None, (_day(f["properties"].get("DATE_")) for f in raw[k])), default=None)
             for k in ("au", "iplan")}
    aus = [f["properties"] for f in feats if f["properties"]["KIND"] == "au"]
    meta.update({"table_modified": modified, "layer_dates": dates,
                 # the layer's STATUS against the table: units the layer calls in development that the table dates
                 "au_development_dated_in_table": sum(1 for p in aus if p.get("STATUS") == "Development"
                                                      and p.get("ADOPTED")),
                 "au_without_table_dates": sorted(p["AU_ID"] for p in aus if not p.get("ADOPTED")),
                 "table_newest_adoption": max((r["adopted"] for v in rows.values() for r in v if r["adopted"]),
                                              default=None),
                 "source_date": max(filter(None, [modified, *dates.values()]), default=None)})
    log(f"TMDL watersheds: {by}")
    return {"features": feats, "meta": meta}


def main() -> int:
    d = build()
    _write(os.path.join(OVERLAYS, "tmdl_watersheds.geojson"), d["features"], d["meta"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

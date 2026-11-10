#!/usr/bin/env python3
"""
build_aquifer_exemptions — the aquifer exemptions EPA has approved in Texas under the Safe Drinking Water Act's
underground injection control (UIC) program, from EPA's own aquifer exemption data:

    python3 platform/bulk/build_aquifer_exemptions.py

    data/overlays/aquifer_exemptions.geojson   one boundary per Texas exemption: EPA's id, the well class and activity,
                                               the formation, the depth to its top, the approval date, EPA's data
                                               quality category and the boundary's own acreage

WHAT AN AQUIFER EXEMPTION IS. EPA's users guide (July 2025): "The Underground Injection Control regulations allow EPA to
exempt aquifers or portions of an aquifer that do not currently serve as a source of drinking water and will not serve
as a source of drinking water in the future, based on certain criteria. Aquifer exemptions allow these underground
sources of water to be used by energy, mining and other companies for oil or mineral extraction or disposal purposes".
An exempted aquifer is, by definition, not an underground source of drinking water (40 CFR 144.3). The Railroad
Commission's page on them: "On the date of primacy, EPA granted aquifer exemptions for all existing Class II injection
wells and all existing hydrocarbon producing zones" — 1982-04-23, the day Texas took over the Class II program, which is
the approval date of 2,702 of Texas's 2,816.

WHAT IS READ. EPA's Aquifer Exemption Data page (epa.gov/uic/aquifer-exemption-data) links the current release: the
Aquifer Exemptions Geodatabase (zip) and the Aquifer Exemption Public Spreadsheet (xlsx). Both are fetched from the
links the page gives, under the network rule (a 403 or 407 is never retried), each the length the server states. The
geodatabase's AquiferExemptions_polygons layer gives each exemption's boundary, in NAD83 as EPA publishes it; the
spreadsheet gives its attributes. The two disagree, and the spreadsheet is the one EPA's users guide counts: on
2026-11-07 the geodatabase rated 2,811 of Texas's exemptions "Precise location" where the spreadsheet rated 2,664, gave
a depth of 0 for 148 whose depth the spreadsheet leaves blank, and kept a 1982 field record for one (6_1356) that the
spreadsheet gives a 2024 approval. So the attributes are the spreadsheet's, joined by EPA's id; the meta counts each
disagreement.

A BOUNDARY DRAWN TWICE. The geodatabase drew 6_2904 twice, a 4,759-acre and a 6,128-acre boundary; the spreadsheet gives
it 6,131 acres. Where an id is drawn more than once, the boundary whose own acreage is nearest the spreadsheet's area in
acres is kept and the meta names the others; an id drawn twice without an area in acres to choose by stops the build.

NOT READ. Nothing is dropped for privacy, because nothing in the data names a person: EPA's "Injection Well ID" is "the
Well ID(s) of individual wells associated with an exemption or the name of a common area, such as a mine or oil field",
and for Texas's 1982 exemptions it is the Railroad Commission's field name with its reservoir. It is kept as EPA gives
it. The spreadsheet's centroid columns and EPA's area figure are not kept: the boundary gives both.

A boundary keeps EPA's polygon, simplified to 5 m at six decimals. A changed spreadsheet header, a geodatabase in another
coordinate system, an id that is not EPA's Region 6 form, an id drawn twice that cannot be resolved, a date that does
not parse, or fewer than 2,500 Texas boundaries stops the build.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import html
import os
import re
import ssl
import sys
import urllib.error
import urllib.request
from typing import Any, cast

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import _feature, _write, OVERLAYS            # noqa: E402
from netrule import Refused, retry                                 # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RAW = os.path.join(ROOT, "data", "water", "raw", "aquifer_exemptions")
PAGE_URL = "https://www.epa.gov/uic/aquifer-exemption-data"
MAP_URL = "https://www.epa.gov/uic/aquifer-exemptions-map"
RRC_URL = ("https://www.rrc.texas.gov/oil-and-gas/applications-and-permits/injection-storage-permits/"
           "oil-and-gas-waste-disposal/injection-disposal-permit-procedures/aquifer-exemptions/")
GDB_LINK = re.compile(r'href="([^"]*aquiferexemptions_geodatabase[^"]*\.zip)"', re.I)
XLSX_LINK = re.compile(r'href="([^"]*aquifer_exemptions_public_spreadsheet[^"]*\.xlsx)"', re.I)
GDB = "AquiferExemptions.gdb"
LAYER = "AquiferExemptions_polygons"
CRS = "EPSG:4269"
SHEET = "Data"
HEADER = ["Region", "Number", "ID", "Injection Well ID", "Well Class", "More Info Hyperlink (TX only)",
          "Injection Activity", "State", "County", "Tribe", "Formatted state and tribe field", "AE Latitude",
          "AE Longitude", "AE Area", "AE Area Units", "AE Area Notes", "Depth", "Depth Units", "Injection Zone",
          "Formation Thickness", "Lithology", "Injectate Characteristics", "Approval Date", "Data Quality Category"]
MIN = 2500
SIMPLIFY_M = 5.0
ACRE_M2 = 4046.8564224
PRIMACY = "1982-04-23"
UA = "Mozilla/5.0 (ACRE AI; water layers)"
_CA = "/root/.ccr/ca-bundle.crt"
_ID = re.compile(r"^6_\d{1,5}$")
_DAY = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*(?:\((.+)\))?\s*$")
UNITS = {"feet below ground (BGS, TVD, or MD)": "below ground", "feet bgs": "below ground",
         "feet above sea level (MSL)": "sea level"}
DEFINITION = ("The Underground Injection Control regulations allow EPA to exempt aquifers or portions of an aquifer that "
              "do not currently serve as a source of drinking water and will not serve as a source of drinking water in "
              "the future, based on certain criteria. Aquifer exemptions allow these underground sources of water to be "
              "used by energy, mining and other companies for oil or mineral extraction or disposal purposes")


def _ctx():
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str) -> tuple[bytes, dict]:
    """One file under the network rule: a 403 or 407 is refused at once, never retried; the body must be the length
    the server states."""
    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=300, context=_ctx()) as resp:
                body = resp.read()
                n = resp.headers.get("Content-Length")
                headers = dict(resp.headers)
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{url}: refused ({e.code}), not retried") from e
            raise
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        return body, headers
    return retry(once, url)


def links(page: str) -> tuple[str, str]:
    """The geodatabase and spreadsheet links EPA's data page gives, absolute; exactly one of each."""
    out = []
    for rx, what in ((GDB_LINK, "geodatabase"), (XLSX_LINK, "spreadsheet")):
        found = sorted({html.unescape(m) for m in rx.findall(page)})
        if len(found) != 1:
            raise RuntimeError(f"EPA's aquifer exemption data page links {len(found)} {what} files, not one; nothing is "
                               "written")
        u = found[0]
        out.append(u if u.startswith("http") else "https://www.epa.gov" + u)
    return out[0], out[1]


def fetch(log=print) -> dict:
    """The data page, then the two files it links, into RAW."""
    page = _get(PAGE_URL)[0].decode("utf-8", "replace")
    gdb_url, xlsx_url = links(page)
    os.makedirs(RAW, exist_ok=True)
    got = {}
    for key, url in (("geodatabase", gdb_url), ("spreadsheet", xlsx_url)):
        body, headers = _get(url)
        path = os.path.join(RAW, os.path.basename(url))
        with open(path + ".part", "wb") as fh:
            fh.write(body)
        os.replace(path + ".part", path)
        log(f"fetched {os.path.basename(url)} ({len(body):,} bytes)")
        got[key] = {"url": url, "path": path, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
                    "last_modified": headers.get("Last-Modified")}
    return got


def release(url: str) -> str | None:
    """The release year EPA's spreadsheet file is named for ("aquifer_exemptions_public_spreadsheet_2025.xlsx")."""
    m = re.search(r"(20\d\d)", os.path.basename(url or ""))
    return m.group(1) if m else None


def day(v) -> tuple[str | None, str | None]:
    """(ISO date, note) for the spreadsheet's approval date: a datetime, M/D/YYYY with an optional note in parentheses
    ("2/11/2003 (state permit)"), or blank. Anything else stops the build."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None, None
    if isinstance(v, _dt.datetime):
        return v.date().isoformat(), None
    m = _DAY.match(str(v))
    if not m:
        raise RuntimeError(f"an approval date {v!r} does not parse; nothing is written")
    try:
        d = _dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat()
    except ValueError as e:
        raise RuntimeError(f"an approval date {v!r} is no date; nothing is written") from e
    return d, (m.group(4) or "").strip() or None


def _text(v) -> str | None:
    s = " ".join(str(v if v is not None else "").split())
    return s or None


def top(depth, units) -> tuple[float | None, str | None]:
    """(feet, reference) for the top of the exempted aquifer: below ground, or an elevation relative to sea level. A
    blank depth is none; a depth whose units are blank keeps no reference."""
    if depth is None or (isinstance(depth, str) and not depth.strip()):
        return None, None
    try:
        ft = float(depth)
    except (TypeError, ValueError) as e:
        raise RuntimeError(f"a depth {depth!r} that is no number; nothing is written") from e
    u = _text(units)
    if u is not None and u not in UNITS and u.lower() not in UNITS:
        raise RuntimeError(f"depth units {u!r} the build does not know; nothing is written")
    return ft, (UNITS.get(u) or UNITS.get((u or "").lower())) if u else None


def sheet(path: str) -> dict[str, dict]:
    """{EPA id: the spreadsheet's row} for Texas, the header checked against the one read on 2026-11-07."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if SHEET not in wb.sheetnames:
        raise RuntimeError(f"the spreadsheet has no {SHEET!r} sheet ({wb.sheetnames}); nothing is written")
    rows = wb[SHEET].iter_rows(values_only=True)
    head = [_text(h) for h in next(rows)]
    if head[:len(HEADER)] != HEADER:
        raise RuntimeError(f"the spreadsheet's header changed: {head!r}; nothing is written")
    out: dict[str, dict] = {}
    for r in rows:
        rec = dict(zip(HEADER, r))
        if rec.get("State") != "TX" or not rec.get("ID"):
            continue
        k = str(rec["ID"]).strip()
        if not _ID.match(k):
            raise RuntimeError(f"the spreadsheet lists a Texas exemption {k!r}; nothing is written")
        if k in out:
            raise RuntimeError(f"the spreadsheet lists {k} twice; nothing is written")
        out[k] = rec
    return out


def polygons(path: str) -> list[tuple[str, object, dict]]:
    """[(EPA id, 2-D shapely geometry, the geodatabase's attributes)] for Texas, in NAD83 as EPA publishes it."""
    import warnings
    import shapely
    from pyogrio import raw, read_info
    src = f"/vsizip/{os.path.abspath(path)}/{GDB}"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")            # "Measured 3D MultiPolygon" is read as MultiPolygon Z; Z and M go
        info = read_info(src, layer=LAYER)
        if str(info.get("crs") or "") != CRS:
            raise RuntimeError(f"{LAYER} is in {info.get('crs')!r}, not {CRS}; nothing is written")
        meta, _f, geom, fields = raw.read(src, layer=LAYER, where="State = 'TX'", return_fids=True)
    names = list(meta["fields"])
    out = []
    for i, g in enumerate(shapely.from_wkb(geom)):
        a = {n: fields[j][i] for j, n in enumerate(names)}
        k = str(a.get("ID_1") or "").strip()
        if not _ID.match(k):
            raise RuntimeError(f"the geodatabase holds a Texas exemption {k!r}; nothing is written")
        if g is None or g.is_empty:
            raise RuntimeError(f"{k} has no boundary in the geodatabase; nothing is written")
        out.append((k, shapely.force_2d(g), a))
    return out


def _acres(g) -> float:
    from pyproj import Transformer
    from shapely.ops import transform
    to_m = Transformer.from_crs(4269, 3083, always_xy=True).transform
    return transform(to_m, g).area / ACRE_M2


def _sheet_acres(rec: dict | None) -> float | None:
    if not rec:
        return None
    try:
        a = float(cast(Any, rec.get("AE Area")))          # a missing area is None, which float() refuses below
    except (TypeError, ValueError):
        return None
    u = (_text(rec.get("AE Area Units")) or "").lower()
    return a if u == "acres" else a / 43560.0 if u == "square feet" else a * 640.0 if u == "square miles" else None


def resolve(polys: list[tuple[str, object, dict]], rows: dict[str, dict]) -> tuple[list, list]:
    """One boundary per id: where the geodatabase draws an id more than once, the one whose own acreage is nearest the
    spreadsheet's area in acres; (kept, [the set-aside ids with their acreage])."""
    by: dict[str, list] = {}
    for k, g, a in polys:
        by.setdefault(k, []).append((g, a, _acres(g)))
    kept, aside = [], []
    for k, alts in by.items():
        if len(alts) == 1:
            kept.append((k,) + alts[0])
            continue
        want = _sheet_acres(rows.get(k))
        if want is None:
            raise RuntimeError(f"the geodatabase draws {k} {len(alts)} times and the spreadsheet gives no area in acres "
                               "to choose by; nothing is written")
        alts.sort(key=lambda t: abs(t[2] - want))
        kept.append((k,) + alts[0])
        aside.extend({"ae": k, "acres": round(t[2], 1), "kept_acres": round(alts[0][2], 1),
                      "spreadsheet_acres": round(want, 1)} for t in alts[1:])
    return kept, aside


def props(k: str, rec: dict | None, a: dict, acres: float) -> dict:
    """The overlay's properties for one exemption: the spreadsheet's attributes where it carries the id, else the
    geodatabase's (a depth of 0 there with nothing beside it is none)."""
    if rec:
        cls, act, name = rec.get("Well Class"), rec.get("Injection Activity"), rec.get("Injection Well ID")
        zone, thick, lith = rec.get("Injection Zone"), rec.get("Formation Thickness"), rec.get("Lithology")
        inj, county, quality = rec.get("Injectate Characteristics"), rec.get("County"), rec.get("Data Quality Category")
        ft, ref = top(rec.get("Depth"), rec.get("Depth Units"))
        approved, note = day(rec.get("Approval Date"))
    else:
        cls, act, name = a.get("Well_Class"), a.get("Injection_Activity"), a.get("Injection_Well_ID")
        zone, thick, lith = a.get("Injection_Zone"), a.get("Formation_Thickness"), a.get("Lithology")
        inj, county, quality = a.get("Injectate_Characteristics"), a.get("County"), a.get("Data_Quality_Category")
        d = a.get("Depth")
        ft, ref = top(None if d in (0, "0") and not _text(a.get("Depth_Units")) else d, a.get("Depth_Units"))
        approved, note = day(a.get("Decision_Date"))
    p = {"AE": k, "CLASS": _text(cls), "ACTIVITY": _text(act), "NAME": _text(name), "ZONE": _text(zone),
         "TOP_FT": ft, "TOP_REF": ref, "THICK": _text(thick), "LITH": _text(lith), "INJECTATE": _text(inj),
         "APPROVED": approved, "APPROVED_NOTE": note, "QUALITY": _text(quality), "COUNTY": _text(county),
         "ACRES": round(acres, 1)}
    return {kk: v for kk, v in p.items() if v is not None}


def _disagree(rows: dict[str, dict], polys: list) -> dict:
    """How often the geodatabase and the spreadsheet disagree, field by field, for the ids both carry."""
    out: dict[str, int] = {}
    pairs = (("Data Quality Category", "Data_Quality_Category"), ("Injection Zone", "Injection_Zone"),
             ("Injection Well ID", "Injection_Well_ID"), ("Well Class", "Well_Class"))
    for k, _g, a, _ac in polys:
        rec = rows.get(k)
        if not rec:
            continue
        for s, gname in pairs:
            if _text(rec.get(s)) != _text(a.get(gname)):
                out[s] = out.get(s, 0) + 1
        sd = rec.get("Depth")
        if (sd in (None, "") and a.get("Depth") not in (None, "")) or (
                sd not in (None, "") and a.get("Depth") not in (None, "") and float(sd) != float(a.get("Depth"))):
            out["Depth"] = out.get("Depth", 0) + 1
        if day(rec.get("Approval Date"))[0] != day(a.get("Decision_Date"))[0]:
            out["Approval Date"] = out.get("Approval Date", 0) + 1
    return dict(sorted(out.items()))


def build(fetched: dict | None = None) -> dict:
    fetched = fetched or fetch()
    rows = sheet(fetched["spreadsheet"]["path"])
    raw_polys = polygons(fetched["geodatabase"]["path"])
    kept, aside = resolve(raw_polys, rows)
    if len(kept) < MIN:
        raise RuntimeError(f"the geodatabase holds {len(kept)} Texas exemptions, fewer than {MIN}; nothing is written")
    from shapely.geometry import mapping
    feats = []
    for k, g, a, acres in sorted(kept, key=lambda t: int(t[0].split("_")[1])):
        ff = _feature(mapping(g), props(k, rows.get(k), a, acres), SIMPLIFY_M, nd=6)
        if ff:
            feats.append(ff)
    ids = {f["properties"]["AE"] for f in feats}
    by_class: dict[str, int] = {}
    by_quality: dict[str, int] = {}
    for f in feats:
        p = f["properties"]
        by_class[p.get("CLASS") or "none"] = by_class.get(p.get("CLASS") or "none", 0) + 1
        by_quality[p.get("QUALITY") or "none"] = by_quality.get(p.get("QUALITY") or "none", 0) + 1
    meta = {
        "source": "U.S. EPA, Aquifer Exemption Data: the Aquifer Exemptions Geodatabase (the AquiferExemptions_polygons "
                  "layer) and the Aquifer Exemption Public Spreadsheet, Texas records",
        "page": PAGE_URL,
        "map": MAP_URL,
        "rrc_page": RRC_URL,
        "files": {k: {kk: v.get(kk) for kk in ("url", "bytes", "sha256", "last_modified")} for k, v in fetched.items()},
        "release": release(fetched["spreadsheet"]["url"]),
        "definition": DEFINITION,
        "regulation": "40 CFR 146.4 (the criteria for exempting an aquifer); 40 CFR 144.3 (an exempted aquifer is not an "
                      "underground source of drinking water)",
        "primacy": PRIMACY,
        "crs": CRS + " as EPA publishes it, read as longitude and latitude",
        "simplified_m": SIMPLIFY_M,
        "fields": {"AE": "EPA's id (Region 6 and its record number)",
                   "CLASS": "the injection well class at approval: I, II, IID (disposal), IIR (enhanced recovery), III "
                            "(solution mining) or V",
                   "ACTIVITY": "EPA's description of the activity", "NAME": "EPA's Injection Well ID: the wells, or the "
                   "mine or oil field the exemption names", "ZONE": "the formation exempted, where EPA names it",
                   "TOP_FT": "the depth in feet to the top of the exempted aquifer, or its elevation",
                   "TOP_REF": "below ground, or sea level for an elevation; absent where EPA gives no units",
                   "THICK": "the exempted aquifer's thickness in feet, as EPA gives it", "LITH": "EPA's lithology",
                   "INJECTATE": "EPA's description of the fluid injected", "APPROVED": "the approval date",
                   "APPROVED_NOTE": "a note EPA's date carries (\"state permit\")",
                   "QUALITY": "EPA's data quality category", "COUNTY": "EPA's county, where it gives one",
                   "ACRES": "the boundary's own area, measured in EPSG:3083"},
        "exemptions": len(feats),
        "by_class": dict(sorted(by_class.items(), key=lambda kv: -kv[1])),
        "by_quality": dict(sorted(by_quality.items(), key=lambda kv: -kv[1])),
        "approved_at_primacy": sum(1 for f in feats if f["properties"].get("APPROVED") == PRIMACY),
        "top_within_500_ft": sum(1 for f in feats if f["properties"].get("TOP_REF") == "below ground"
                                 and f["properties"].get("TOP_FT") is not None and f["properties"]["TOP_FT"] <= 500),
        "without_a_depth": sum(1 for f in feats if f["properties"].get("TOP_FT") is None),
        "drawn_twice_set_aside": aside,
        "on_the_map_not_in_the_spreadsheet": sorted(ids - set(rows)),
        "in_the_spreadsheet_not_on_the_map": sorted(set(rows) - ids),
        "geodatabase_and_spreadsheet_disagree": _disagree(rows, kept),
        "acres": round(sum(f["properties"]["ACRES"] for f in feats), 1),
        "note": "a boundary is EPA's two-dimensional drawing of the exempted area, for information; the approval defines "
                "the exempted aquifer and its depth. An exemption covers the named formation inside the boundary, not "
                "the aquifers above or below it. The attributes are the spreadsheet's, which EPA's users guide counts",
    }
    _write(os.path.join(OVERLAYS, "aquifer_exemptions.geojson"), feats, meta)
    return meta


if __name__ == "__main__":
    print("EPA aquifer exemptions in Texas → overlay")
    m = build()
    print(f"  {m['exemptions']:,} exemptions, {m['by_class']}; {m['by_quality']}; {m['approved_at_primacy']:,} approved at "
          f"primacy; {m['top_within_500_ft']} with a top within 500 ft; set aside: {m['drawn_twice_set_aside']}; "
          f"disagreements: {m['geodatabase_and_spreadsheet_disagree']}")

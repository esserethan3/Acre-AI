#!/usr/bin/env python3
"""TCEQ's water district registry — every special-purpose water district the
agency maps, with its own district number → data/water/water_districts.json.

What. TCEQ publishes, on its public GIS server, the districts it regulates:
municipal utility districts, water control and improvement districts, fresh
water supply districts, special utility districts, irrigation, navigation,
drainage and levee districts, and the river and regional water authorities.
Each carries TCEQ's own DISTRICT_ID, a type code, the county TCEQ recorded, an
active/inactive status, a boundary accuracy class, and creation and
boundary-change dates.

Why it is worth holding. These are the entities that would actually serve a
site, and the DISTRICT_ID is a defensible identifier — districts are attached
by TCEQ's own number, never by name. It is also the roster of regional water
authorities, which is where a pumping-fee question starts.

WHAT THIS IS NOT, and the distinctions that survive here:
  - A district boundary is not a service commitment. Being inside a MUD says
    the district exists over the land, not that it will serve a project, has
    capacity, or has any water to sell.
  - This store holds NO capacity figure of any kind. Permitted capacity,
    installed capacity, actual production, committed demand and available
    headroom are five different quantities and none of them is here.
  - STATUS is the layer's code, kept as the layer gives it; an inactive
    district is not a provider. The status a reader is told is
    activity_status, the one TCEQ's Water Districts Database records, read
    from TCEQ's own dataset on the Texas Open Data Portal and, where it is
    silent, from the database's list: the layer's letters are the database's
    codes but are not kept in step with it (meta.activity_status counts the
    districts where the two disagree). The type codes are kept as codes, each
    beside the name TCEQ's own viewer gives it (below).
  - COUNTY is the single county TCEQ recorded on the feature. Districts cross
    county lines; this is not a statement of full extent.
  - Acreage is COGO_ACRES as the layer gives it, a boundary computation, not
    a service area or a developable area.

Two source-quality findings, recorded rather than cleaned away:

  1. THE TYPE CODES CONTAIN EVIDENT ERRORS, and they are not corrected here.
     TYPE=NYD has one member, "Caldwell County MUD 8". TYPE=GCD has one,
     "Harris Galveston Subsidence District" — a subsidence district, not a
     groundwater conservation district. TCEQ's own viewer draws neither code
     (finding 2). Reassigning them would be inventing a classification TCEQ
     did not publish, so each record keeps the code the source gave it and the
     contradiction is reported in meta.type_codes. (TYPE=RD's two members,
     both named Water Authority, were listed here as a third until 2026-11-07:
     the viewer draws RD as "Regional District", which two regional water
     authorities' names do not contradict.)

     TCEQ's own renderer does group MD with MMD ("MD -> MMD/MD") and folds the
     trailing-space "MUD " into MUD, so those two groupings are applied and
     attributed to the renderer rather than assumed.

  2. THE CODES' NAMES ARE THE ONES TCEQ'S OWN VIEWER GIVES. This layer's
     legend labels each code with the code itself, and until 2026-11-07 that
     was read as TCEQ publishing no expansion. But the Water Districts Viewer
     reads another TCEQ service (iwud/WaterDistricts_PRD, the one its ArcGIS
     Online web map names), which draws each type as a sublayer named in
     words: MUD as "Municipal Utility District", RD as "Regional District",
     OTH as "Other". build_districts.py, which draws the boundaries from that
     service, has typed those names by sublayer since 2026-09-09; this builder
     reads them from the service itself, and the ETL suite checks that the
     two agree. It reads each sublayer's name and the codes its features
     carry. A code that exactly one sublayer draws, alone, takes that
     sublayer's name as meta.type_codes[code].tceq_name. A code no sublayer
     draws (NYD, GCD and MD on 2026-11-07) has none, and nothing is guessed
     for it. A sublayer that mixes codes, or a code two sublayers draw, stops
     the build. name_agrees still measures how often a code's own members
     carry a corroborating word in their NAME: evidence about the coding, not
     a name for it.

DISTRICT_ID is not unique per FEATURE: on 2026-11-07, 2,838 features carried
2,793 distinct ids (2,809 and 2,764 on 2026-09-17), because the layer repeats
some districts and splits others into parts.
Districts are therefore keyed by id with a feature count, and where the parts
disagree on acreage every distinct value is kept rather than summed — summing
would double-count a repeated row and understate nothing that is real.

Two features carry no DISTRICT_ID at all. They cannot be attached by
identifier and are listed separately instead of being given a made-up key.

Source (read 2026-09-17 and 2026-11-07):
  https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/WaterDistricts/MapServer/0
and, for the type names (read 2026-11-07), the Water Districts Viewer's own service:
  https://gisweb.tceq.texas.gov/arcgis/rest/services/iwud/WaterDistricts_PRD/MapServer

Usage:
  python3 platform/bulk/build_water_districts.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull as AP                                            # noqa: E402
import storeio                                                      # noqa: E402
from netrule import Refused, counted, portal_count, retry           # noqa: E402

VERSION = "water-districts-1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "water_districts.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "tceq_water_districts")
LAYER = ("https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/"
         "WaterDistricts/MapServer/0")
# The service TCEQ's Water Districts Viewer itself reads (its ArcGIS Online web map, VIEWER_MAP, names it). Each type
# is a sublayer of its "Water Districts" group layer, named in words: the only place TCEQ names the codes.
VIEWER = ("https://gisweb.tceq.texas.gov/arcgis/rest/services/iwud/"
          "WaterDistricts_PRD/MapServer")
VIEWER_MAP = "https://www.arcgis.com/home/item.html?id=21f5cc507d584ca6bb6b0adb9971f3cf"
# Each district's activity status as TCEQ's Water Districts Database (WDD) records it. The layer's STATUS letters are
# the database's codes, but they are not kept in step with it (meta.activity_status measures by how much), so the
# status a reader is told comes from the database: TCEQ's own "Texas Water Districts" dataset on the Texas Open Data
# Portal, which lists the database's active and inactive districts (only the number, the name and the status are read;
# its business-contact columns, a person's name, address and telephone among them, never are), and, for a district the
# dataset does not list or lists with two statuses, the database's own list of districts, one request per district.
PORTAL = "https://data.texas.gov"
WDD_DATASET = "hr84-s96f"
WDD_DATASET_PAGE = f"{PORTAL}/d/{WDD_DATASET}"
WDD_LIST = "https://www14.tceq.texas.gov/iwud/dist/index.cfm?fuseaction=ListDistricts&COMMAND=LIST"
# The activity statuses as the database's District Information Report form names them (read 2026-11-07,
# https://www14.tceq.texas.gov/iwud/reports/index.cfm, fuseaction ERPT0001).
WDD_CODES = {"A": "ACTIVE", "C": "CCN CANCELLED", "D": "DELETED/DISSOLVED", "G": "SB 361", "I": "INACTIVE",
             "M": "MERGED/ANNEXED", "N": "NON-PUBLIC", "P": "PROPOSED", "U": "UNKNOWN-NO ACTIVITY OR NON-RESPONSIVE",
             "W": "UTILITY WATER SYS XFER"}
WDD_PAUSE = 1.0                                                     # seconds between the database's list pages

# TCEQ's own renderer groups these; see the module docstring. Nothing else is
# regrouped, and no code is given a name its viewer does not give it.
RENDER_GROUP = {"MD": "MMD/MD", "MMD": "MMD/MD"}
# A word in the district's NAME that corroborates its TYPE code. Used only to
# MEASURE how well the coding holds, never to reassign a record.
CORROBORATING = {
    "MUD": r"\bMUD\b|Municipal Utility", "WCID": r"\bWCID\b|Water Control",
    "MMD": r"\bMMD\b|Management District", "FWSD": r"\bFWSD\b|Fresh Water",
    "SUD": r"\bSUD\b|Special Utility", "DD": r"Drainage", "LID": r"\bLID\b|Levee",
    "WID": r"\bWID\b|Water Improvement", "RA": r"River Authority|Water Authority",
    "ID": r"Irrigation", "ND": r"Navigation",
}


def _s(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _code(v) -> str:
    """A coded field as the source meant it: whitespace and case are noise."""
    return _s(v).upper()


def _date(v) -> str | None:
    """Esri epoch milliseconds → ISO date. A zero or a negative is not a date."""
    if v in (None, ""):
        return None
    try:
        ms = int(v)
    except (TypeError, ValueError):
        return _s(v)[:10] or None
    if ms <= 0:
        return None
    try:
        return _dt.datetime.fromtimestamp(ms / 1000, _dt.timezone.utc).date().isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _acres(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return round(f, 2) if f > 0 else None


COUNTIES_GEOJSON = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")


def _canonical_counties() -> list[str]:
    import json as _json
    with open(COUNTIES_GEOJSON, encoding="utf-8") as fh:
        return [f["properties"]["name"] for f in _json.load(fh)["features"]]


def _edits(a: str, b: str) -> int:
    """Levenshtein distance, small strings only."""
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def resolve_county(raw: str, district_name: str, canon: list[str],
                   canon_lower: dict) -> tuple[str | None, str | None]:
    """(canonical county, correction note).

    TCEQ's COUNTY field carries typos — 'Hidalog', 'Mongomery', 'Wallwe'. A typo
    is only corrected where the DISTRICT'S OWN NAME names the county, which is
    evidence inside the same record rather than a guess from spelling alone.
    Where nothing corroborates it the value is left unresolved and reported, so
    a plausible-looking fix never silently becomes a county assignment.
    """
    r = (raw or "").strip()
    if not r:
        return None, None
    hit = canon_lower.get(r.lower())
    if hit:
        return hit, None
    near = sorted(((_edits(r.lower(), c.lower()), c) for c in canon), key=lambda t: (t[0], t[1]))
    dist, cand = near[0]
    if dist > 2:
        return None, f"{r!r}: no county within two edits; left unresolved"
    if cand.lower() in (district_name or "").lower():
        return cand, f"{r!r} -> {cand!r}: the district's own name says {cand}"
    return None, (f"{r!r}: nearest county is {cand!r} ({dist} edit(s)) but the district's name "
                  f"does not corroborate it, so it is left unresolved")


def collect(rows: list[dict]) -> tuple[dict, list]:
    """Features → {district_id: district}, plus the features that carry no id."""
    out: dict[str, dict] = {}
    unidentified = []
    for a in rows:
        did = _s(a.get("DISTRICT_ID"))
        rec = {"name": _s(a.get("NAME")), "type": _code(a.get("TYPE")),
               "county": _s(a.get("COUNTY")), "status": _code(a.get("STATUS")),
               "accuracy": _code(a.get("ACCURACY")), "acres": _acres(a.get("COGO_ACRES")),
               "created": _date(a.get("CREATION_DATE")),
               "boundary_changed": _date(a.get("BNDRY_CHANGE")),
               "updated": _date(a.get("UPDATED")), "fips": _s(a.get("FIPS"))}
        if not did:
            unidentified.append(rec)
            continue
        d = out.setdefault(did, {"district_id": did, "name": rec["name"], "type": rec["type"],
                                 "type_group": RENDER_GROUP.get(rec["type"], rec["type"]),
                                 "counties": [], "status": rec["status"],
                                 "accuracy": [], "acres_distinct": [], "features": 0,
                                 "created": rec["created"], "boundary_changed": rec["boundary_changed"],
                                 "updated": rec["updated"], "fips": []})
        d["features"] += 1
        for key, val in (("counties", rec["county"]), ("accuracy", rec["accuracy"]), ("fips", rec["fips"])):
            if val and val not in d[key]:
                d[key].append(val)
        if rec["acres"] is not None and rec["acres"] not in d["acres_distinct"]:
            d["acres_distinct"].append(rec["acres"])
        # Keep the latest date any of the district's features carries.
        for key in ("created", "boundary_changed", "updated"):
            if rec[key] and (not d[key] or rec[key] > d[key]):
                d[key] = rec[key]
    canon = _canonical_counties()
    canon_lower = {c.lower(): c for c in canon}
    notes: list[str] = []
    for d in out.values():
        resolved = []
        for c in d["counties"]:
            hit, note = resolve_county(c, d["name"], canon, canon_lower)
            if hit and hit not in resolved:
                resolved.append(hit)
            if note and note not in notes:
                notes.append(note)
        d["counties_resolved"] = sorted(resolved)
        d["counties"].sort()
        d["acres_distinct"].sort()
        # One distinct value is the district's acreage; more than one means the
        # layer's parts disagree and the store refuses to pick between them.
        d["acres"] = d["acres_distinct"][0] if len(d["acres_distinct"]) == 1 else None
    collect.county_notes = sorted(notes)                            # noqa: B010
    return out, unidentified


def _viewer_get(url: str) -> dict:
    """One read of the viewer's service info under the network rule (netrule.py), as arcgis_pull.query reads a
    layer: a 403 or 407, as the status or in the body, is refused at once and never retried; a reset, a timeout, a
    429 or a server error is tried three more times; a body short of its stated length is a dropped request."""
    ctx = ssl.create_default_context(cafile=AP._CA if os.path.exists(AP._CA) else None)

    def once() -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": AP.UA})
        with urllib.request.urlopen(req, timeout=180, context=ctx) as resp:
            body = resp.read()
            n = resp.headers.get("Content-Length")
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        d = json.loads(body.decode("utf-8", "replace"))
        err = d.get("error") if isinstance(d, dict) else None
        if err:
            code = err.get("code")
            if code in (403, 407):
                raise Refused(f"{url}: refused ({code}), not retried")
            if code == 429 or (isinstance(code, int) and code >= 500):
                raise ValueError(f"the service answered {code}: {err.get('message')}")
            raise RuntimeError(f"{url}: the service answered {code}: {err.get('message')}")
        return d
    return retry(once, url)


def _soda(dataset: str, params: dict) -> list:
    """One query of the Texas Open Data Portal under the network rule."""
    url = f"{PORTAL}/resource/{dataset}.json?" + urllib.parse.urlencode(params)
    ctx = ssl.create_default_context(cafile=AP._CA if os.path.exists(AP._CA) else None)

    def once() -> list:
        req = urllib.request.Request(url, headers={"User-Agent": AP.UA})
        with urllib.request.urlopen(req, timeout=300, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    return retry(once, f"the portal ({dataset})")


def _wdd_get(number: str) -> str:
    """The database's district list from this district number on, under the network rule; a page shorter than its
    stated length is a dropped request."""
    form = urllib.parse.urlencode({"ListStart": number, "DistTypeCode": "", "CreationTypeCode": "",
                                   "DistFunctionTypeCode": "", "CountyCode": "", "FinancialStatus": "",
                                   "ActivityStatus": "", "RegionCode": "", "compress": "Y"}).encode()
    ctx = ssl.create_default_context(cafile=AP._CA if os.path.exists(AP._CA) else None)

    def once() -> str:
        req = urllib.request.Request(WDD_LIST, data=form, headers={"User-Agent": AP.UA})
        with urllib.request.urlopen(req, timeout=180, context=ctx) as resp:
            body = resp.read()
            n = resp.headers.get("Content-Length")
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        return body.decode("utf-8", "replace")
    return retry(once, f"TCEQ's Water Districts Database ({number})")


# One row of the database's list: the district's name (the link), its number and its activity status.
_WDD_ROW = re.compile(r'aria-labelledby="dn(\d+)">\s*([^<]+?)\s*</a>\s*</td>\s*<td[^>]*id="dn\1">\s*\1\s*</td>'
                      r'\s*<td[^>]*>\s*([^<]+?)\s*</td>', re.S)


def wdd_list_rows(page: str) -> list[tuple[str, str, str]]:
    """(number, name, status) for each district the database's list page prints."""
    return [(num, " ".join(html.unescape(name).split()), " ".join(html.unescape(st).split()).upper())
            for num, name, st in _WDD_ROW.findall(page)]


def _num(number) -> str:
    """A district number as a key: the layer writes some with a leading zero (0501963) that the database does not."""
    return str(number or "").strip().lstrip("0") or "0"


def _name_key(name) -> str:
    return " ".join(re.sub(r"[.,'’]", "", str(name or "")).replace("&", " AND ").upper().split())


def _pick(rows: list[tuple[str, str]], name: str) -> str | None:
    """The status among (name, status) rows sharing a district number: the one status they all carry, else the status
    of the one row whose name is the district's own (or begins with it); else none, rather than a guess."""
    statuses = {st for _, st in rows if st}
    if len(statuses) == 1:
        return statuses.pop()
    key = _name_key(name)
    same = {st for n, st in rows if _name_key(n) == key} or {st for n, st in rows if _name_key(n).startswith(key + " ")}
    return same.pop() if len(same) == 1 else None


def wdd_status(districts: dict, raw_dir: str, do_download: bool) -> tuple[dict, dict]:
    """({district_id: (status, "open data" | "database list")}, a report) for the registry's districts, from TCEQ's
    open dataset and, where it is silent or ambiguous, from the database's own list. Both answers are cached beside the
    layer's pages; under --no-download with nothing cached, ({}, a report that says the status was not read)."""
    path = os.path.join(raw_dir, "wdd_open_data.json")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            rows = json.load(fh)
    elif do_download:
        rows = _soda(WDD_DATASET, {"$select": "district_number,distict_name,activity_status",
                                   "$order": "district_number,distict_name,activity_status", "$limit": 50000})
        counted(len(rows), portal_count(_soda, WDD_DATASET, {}), WDD_DATASET)   # the portal sends no length
        os.makedirs(raw_dir, exist_ok=True)
        with open(path + ".part", "w", encoding="utf-8") as fh:
            json.dump(rows, fh)
        os.replace(path + ".part", path)
    else:
        return {}, {"read": False, "why": "neither TCEQ's open dataset nor the database was read in this build"}
    by_num: dict[str, list[tuple[str, str]]] = {}
    for r in rows:
        num = _s(r.get("district_number"))
        if num:
            st = _s(r.get("activity_status")).upper()
            by_num.setdefault(_num(num), []).append((_s(r.get("distict_name")), st))
    out: dict[str, tuple[str, str]] = {}
    asked, unanswered = [], []
    for did, d in districts.items():
        st = _pick(by_num[_num(did)], d["name"]) if _num(did) in by_num else None
        if st:
            out[did] = (st, "open data")
            continue
        page_path = os.path.join(raw_dir, f"wdd_list_{did}.html")
        if os.path.exists(page_path) and os.path.getsize(page_path) > 0:
            with open(page_path, encoding="utf-8") as fh:
                page = fh.read()
        elif do_download:
            page = _wdd_get(did)
            with open(page_path + ".part", "w", encoding="utf-8") as fh:
                fh.write(page)
            os.replace(page_path + ".part", page_path)
            time.sleep(WDD_PAUSE)
        else:
            unanswered.append(did)
            continue
        asked.append(did)
        st = _pick([(n, s) for num, n, s in wdd_list_rows(page) if _num(num) == _num(did)], d["name"])
        if st:
            out[did] = (st, "database list")
        else:
            unanswered.append(did)
    counts: dict[str, int] = {}
    for st, _ in out.values():
        counts[st] = counts.get(st, 0) + 1
    disagree: dict[str, int] = {}
    for did, d in districts.items():
        if did in out and WDD_CODES.get(d["status"]) != out[did][0]:
            k = f"layer {d['status'] or 'none'}, database {out[did][0]}"
            disagree[k] = disagree.get(k, 0) + 1
    return out, {
        "read": True,
        "source": WDD_DATASET_PAGE, "database_list": WDD_LIST,
        "how": ("TCEQ's Texas Water Districts dataset on the Texas Open Data Portal lists the Water Districts "
                "Database's active and inactive districts; its number, name and status columns are read and its "
                "business-contact columns never are. A district it does not list, or lists with two statuses that "
                "its name cannot settle, is read from the database's own list of districts, one request per district. "
                "A district number the database gives two districts is settled by the district's name or not at all, "
                "and a district whose number the database does not hold is left without a status: it is never matched "
                "by name. Numbers are compared without their leading zeros, which the layer writes and the database "
                "does not."),
        "codes": WDD_CODES,
        "counts": dict(sorted(counts.items(), key=lambda kv: -kv[1])),
        "from_open_data": sum(1 for _, src in out.values() if src == "open data"),
        "from_database_list": sum(1 for _, src in out.values() if src == "database list"),
        "asked_of_the_database": len(asked),
        "unanswered": sorted(unanswered),
        "layer_code_disagrees": dict(sorted(disagree.items(), key=lambda kv: -kv[1])),
        "layer_code_disagrees_total": sum(disagree.values()),
    }


def viewer_type_names(raw_dir: str, do_download: bool) -> tuple[dict, list]:
    """({code: name}, [names of sublayers that draw nothing]) as TCEQ's Water Districts Viewer draws the types, from
    its own service: each sublayer of the "Water Districts" group layer is one type, named in words, and the codes
    its features carry are read with one grouped count. A code that one sublayer draws, alone, takes the sublayer's
    name. A sublayer that mixes codes, or a code two sublayers draw, stops the build: neither names anything. The
    answers are cached beside the layer's pages, as arcgis_pull caches those; ({}, []) under --no-download with
    nothing cached."""
    def cached(name: str, fetch):
        path = os.path.join(raw_dir, name)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            with open(path, encoding="utf-8") as fh:
                return json.load(fh)
        if not do_download:
            return None
        d = fetch()
        os.makedirs(raw_dir, exist_ok=True)
        with open(path + ".part", "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        os.replace(path + ".part", path)
        return d

    svc = cached("viewer_service.json", lambda: _viewer_get(f"{VIEWER}?f=json"))
    if svc is None:
        return {}, []
    layers = svc.get("layers") or []
    group = [lyr for lyr in layers if lyr.get("parentLayerId") == -1 and lyr.get("name") == "Water Districts"]
    if len(group) != 1:
        raise RuntimeError(f"{VIEWER}: no single 'Water Districts' group layer "
                           f"({[lyr.get('name') for lyr in layers]}); nothing is written")
    names: dict[str, str] = {}
    empty: list[str] = []
    count = json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}])
    for lyr in (x for x in layers if x.get("parentLayerId") == group[0]["id"]):
        stats = cached(f"viewer_types_{lyr['id']}.json", lambda lyr=lyr: AP.query(
            f"{VIEWER}/{lyr['id']}", {"where": "1=1", "groupByFieldsForStatistics": "TYPE",
                                    "outStatistics": count, "f": "json"}))
        label = " ".join(str(lyr.get("name") or "").split())
        if stats is None:
            raise RuntimeError(f"the viewer's sublayer {label!r} has no cached statistics and downloads are off; "
                               "nothing is written")
        codes = sorted({_code((f.get("attributes") or {}).get("TYPE")) for f in stats.get("features") or []} - {""})
        if not codes:
            empty.append(label)
            continue
        if len(codes) > 1:
            raise RuntimeError(f"the viewer's sublayer {label!r} draws {codes}: a mixed sublayer names no code; "
                               "nothing is written")
        if codes[0] in names:
            raise RuntimeError(f"two of the viewer's sublayers draw {codes[0]} ({names[codes[0]]!r} and {label!r}); "
                               "nothing is written")
        names[codes[0]] = label
    return names, empty


def type_report(rows: list[dict], names: dict | None = None) -> dict:
    """Per type code: how many, how TCEQ renders it, the name TCEQ's own viewer gives it (None where the viewer
    draws no such type), and how often the members' own names corroborate the code."""
    names = names or {}
    rep: dict[str, dict] = {}
    for a in rows:
        t = _code(a.get("TYPE"))
        r = rep.setdefault(t, {"features": 0, "render_group": RENDER_GROUP.get(t, t), "tceq_name": names.get(t),
                               "name_agrees": None, "examples": []})
        r["features"] += 1
        if len(r["examples"]) < 3:
            r["examples"].append(_s(a.get("NAME")))
    for t, r in rep.items():
        pat = CORROBORATING.get(t)
        if not pat:
            continue
        members = [a for a in rows if _code(a.get("TYPE")) == t]
        ok = sum(1 for a in members if re.search(pat, _s(a.get("NAME")), re.I))
        r["name_agrees"] = round(ok / len(members), 3) if members else None
    return dict(sorted(rep.items(), key=lambda kv: -kv[1]["features"]))


def is_active(d: dict, database_read: bool) -> bool:
    """Active as TCEQ's Water Districts Database records it. A district the database holds no status for is not taken
    to be active; the layer's code A counts only in a build that never read the database (meta.activity_status.read)."""
    if database_read:
        return d.get("activity_status") == "ACTIVE"
    return d.get("status") == "A"


def by_county(districts: dict, database_read: bool) -> dict:
    out: dict[str, dict] = {}
    for d in districts.values():
        for c in d.get("counties_resolved") or []:
            e = out.setdefault(c, {"districts": 0, "active": 0, "by_type": {}})
            e["districts"] += 1
            if is_active(d, database_read):
                e["active"] += 1
            e["by_type"][d["type_group"]] = e["by_type"].get(d["type_group"], 0) + 1
    return dict(sorted(out.items()))


def build(do_download: bool) -> dict:
    feats = AP.pull(LAYER, RAW_DIR, do_download, out_fields="*", page=2000, geometry=False)
    rows = [f.get("attributes") or {} for f in feats]
    names, empty = viewer_type_names(RAW_DIR, do_download)
    codes = sorted({_code(a.get("TYPE")) for a in rows})
    districts, unidentified = collect(rows)
    activity, activity_report = wdd_status(districts, RAW_DIR, do_download)
    for did, d in districts.items():
        st, src = activity.get(did, (None, None))
        d["activity_status"] = st
        d["activity_status_from"] = src
    counties = by_county(districts, bool(activity_report.get("read")))
    statuses: dict[str, int] = {}
    for d in districts.values():
        statuses[d["status"]] = statuses.get(d["status"], 0) + 1
    return {
        "meta": {
            "version": VERSION,
            "retrieved": _dt.date.today().isoformat(),
            "source_url": LAYER,
            "service_description": ("Local MXD used to publish map service for the "
                                    "ArcGIS Online Water Districts Viewer (TCEQ's own wording)"),
            "features": len(rows),
            "districts": len(districts),
            "unidentified_features": len(unidentified),
            "counties_with_a_district": len(counties),
            "counties_in_texas": 254,
            "status_counts": dict(sorted(statuses.items())),
            "status_counts_are": ("the layer's own STATUS codes, per district; the status a reader is told is "
                                  "activity_status, the Water Districts Database's"),
            "activity_status": activity_report,
            "county_spelling": {
                "why": ("TCEQ's COUNTY field carries typos. A typo is corrected only where the "
                        "district's OWN NAME names the county — evidence inside the same record. "
                        "Where nothing corroborates it the value is left unresolved rather than "
                        "assigned to the nearest-looking county."),
                "notes": getattr(collect, "county_notes", []),
            },
            "type_codes": type_report(rows, names),
            "type_names": ({
                "source": VIEWER, "web_map": VIEWER_MAP,
                "how": ("TCEQ's Water Districts Viewer draws each type as a sublayer of its own map service, named "
                        "in words; a code takes the name of the one sublayer that draws it"),
                "named": sorted(c for c in codes if c in names),
                "not_drawn": sorted(c for c in codes if c not in names),
                "sublayers_drawing_nothing": empty,
            } if names else {"source": VIEWER, "read": False,
                             "why": "the viewer's service was not read in this build, so no code carries a name"}),
            "geometry": ("not in this store, which holds attributes only. The registry answers "
                         "which districts exist and where TCEQ records them; the polygons, from the "
                         "same layer and keyed by the same DISTRICT_ID, are in "
                         "data/overlays/water_districts.geojson (build_water_district_overlay.py), "
                         "which the water district line reads to say whether a PARCEL falls inside one"),
            "identifier": ("TCEQ DISTRICT_ID. Districts are keyed by it and never matched by name. "
                           "It is unique per DISTRICT but not per FEATURE: the layer repeats some "
                           "districts and splits others, so each district carries a feature count"),
            "limitations": [
                "A district boundary is not a service commitment, and nothing here says a "
                "district will serve a site or has water to sell.",
                "No capacity figure of any kind is in this store. Permitted capacity, installed "
                "capacity, actual production, committed demand and available headroom are five "
                "different quantities and none of them is here.",
                "COUNTY is the single county TCEQ recorded on the feature; districts cross county "
                "lines and this is not a statement of full extent.",
                "STATUS is the layer's code. It is not kept in step with TCEQ's Water Districts Database, whose "
                "status is activity_status (meta.activity_status); the active counts here are the database's, and a "
                "district the database holds no status for is not counted active.",
                "A type code's name is the one TCEQ's own Water Districts Viewer gives it (meta.type_names); "
                "this layer's legend labels each code with the code. A code the viewer does not draw has no "
                "name, and none is guessed.",
                "The type codes contain evident errors which are NOT corrected here: NYD's only "
                "member is named MUD 8 and GCD's only member is a subsidence district, and the "
                "viewer draws neither code. Each keeps the code the source gave it.",
                "Acreage is the layer's COGO_ACRES boundary computation, not a service or "
                "developable area. Where a district's features disagree, every distinct value is "
                "kept and none is chosen.",
                f"{254 - len(counties)} of the 254 counties have no district in this layer. That is an "
                "answer — most of rural Texas has no special-purpose water district — not missing data.",
            ],
        },
        "districts": dict(sorted(districts.items())),
        "unidentified": unidentified,
        "by_county": counties,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--no-download", action="store_true",
                    help="use only pages already cached under data/water/raw/")
    args = ap.parse_args()
    store = build(not args.no_download)
    storeio.write_json(OUT_PATH, store, indent=1, sort_keys=False)
    m = store["meta"]
    print(f"→ {OUT_PATH}: {m['districts']} districts from {m['features']} features, "
          f"{m['unidentified_features']} without an id, "
          f"{m['counties_with_a_district']} of 254 counties")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
build_msd — TCEQ's municipal setting designations (MSDs), the properties where the use of designated groundwater as
potable water is prohibited, from TCEQ's own map of them and its own list of MSD certificates:

    python3 platform/bulk/build_msd.py

    data/overlays/msd.geojson   one approximate boundary per MSD application on TCEQ's map: its number, the status and
                                certification date TCEQ's certificate list gives it, and the boundary's own acreage

WHAT AN MSD IS. In TCEQ's words (the layer's description and its MSD page): "An MSD is an official state designation
given to property within a municipality or its extraterritorial jurisdiction that certifies that designated groundwater
at the property is not used as potable water, and is prohibited from future use as potable water because that
groundwater is contaminated in excess of the applicable potable-water protective concentration level. The prohibition
must be in the form of a city ordinance, or a restrictive covenant that is enforceable by the city and filed in the
property records." The program is Texas Health and Safety Code §§361.801-808. An MSD addresses the drinking-water use of
the designated groundwater: TCEQ's page asks an applicant what exposure pathways would still require assessment and
remediation after one, and about the potable wells within half a mile of the MSD boundary "that might require
assessment under THSC §361.808".

WHAT IS READ. TCEQ's map (gisweb.tceq.texas.gov, Public/MSD_Polys, layer 0): every application's "Approximate
Boundary", keyed by MSD_ID ("the application number"), held to the layer's own count. TCEQ's "Search for Municipal
Setting Designation Certificates" page (tceq.texas.gov/remediation/msd-certificate): a table of every application with
its number, status and certification date; its number "will match the MSD Certification Number for the majority".

THE MAP IS NOT A LIST OF DESIGNATIONS. On 2026-11-07 it held 550 boundaries. TCEQ's certificate list calls 523 of them
certified, 14 under review, 5 denied and 1 withdrawn, and does not list 7, the newest; it lists 2 applications the map
does not draw. Each boundary keeps the status the list gives it, and the reader names an application under review as no
designation yet and a denied or withdrawn one as none.

NOT READ. The applicant's name and the site's name and address, on the map or the list, and the list's city, county and
size columns, which TCEQ types by hand ("Luflin", "Crayson", "1,895" for 1.895 acres): the map's polygon gives the size,
measured here in EPSG:3083. An applicant can be a person, and no person's name or address is stored. The certificate
itself is not fetched; the list links each one by its number.

A boundary keeps TCEQ's polygon, simplified to 0.5 m at six decimals, well inside an approximate boundary. An MSD number
listed twice on the map or the list, a table whose header changed, a status outside the four, a date that does not parse
or lies before the program's first certificate (2003) or after the read, fewer than 500 boundaries or 500 listed
applications, stops the build. A certified MSD the list gives no date is kept and counted. Queries follow the network
rule: a 403 or 407 stops the build at once and is never retried.
"""
from __future__ import annotations

import datetime as _dt
import html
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

LAYER = "https://gisweb.tceq.texas.gov/arcgis/rest/services/Public/MSD_Polys/MapServer/0"
LIST_URL = "https://www.tceq.texas.gov/remediation/msd-certificate"
PAGE_URL = "https://www.tceq.texas.gov/remediation/msd.html"
FIELDS = "OBJECTID,MSD_ID,POLY_TYPE"
HEADER = ["MSD Application Number", "Applicant Name", "City", "County", "Location", "Size (acres)", "Status",
          "Certification Date"]
KEEP = (0, 6, 7)                              # the number, the status and the date: never the applicant or the address
STATUSES = ("Certified", "Under Review", "Denied", "Withdrawn")
MIN = 500
FIRST_YEAR = 2003
PAGE = 1000
ACRE_M2 = 4046.8564224
UA = "Mozilla/5.0 (ACRE AI; water layers)"
_CA = "/root/.ccr/ca-bundle.crt"
_ID = re.compile(r"^\d{1,4}R?$")
DEFINITION = ("An MSD is an official state designation given to property within a municipality or its extraterritorial "
              "jurisdiction that certifies that designated groundwater at the property is not used as potable water, and "
              "is prohibited from future use as potable water because that groundwater is contaminated in excess of the "
              "applicable potable-water protective concentration level. The prohibition must be in the form of a city "
              "ordinance, or a restrictive covenant that is enforceable by the city and filed in the property records.")


def _get(url: str) -> str:
    """One page under the network rule: a 403 or 407 is refused at once, never retried."""
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)

    def once() -> str:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
                body = resp.read()
                n = resp.headers.get("Content-Length")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{url}: refused ({e.code}), not retried") from e
            raise
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        return body.decode("utf-8", "replace")
    return retry(once, url)


def _cells(row: str) -> list[str]:
    return [html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip()
            for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]


def day(text: str, today: str) -> str | None:
    """The list's certification date (M/D/YY or M/D/YYYY) as an ISO date; None for "No Data". A date that does not parse,
    or lies before 2003 or after the read, stops the build."""
    t = (text or "").strip()
    if t in ("", "No Data"):
        return None
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$", t)
    if not m:
        raise RuntimeError(f"a certification date {t!r} does not parse; nothing is written")
    y = int(m.group(3))
    y = 2000 + y if y < 100 else y
    try:
        d = _dt.date(y, int(m.group(1)), int(m.group(2))).isoformat()
    except ValueError as e:
        raise RuntimeError(f"a certification date {t!r} is no date; nothing is written") from e
    if y < FIRST_YEAR or d > today:
        raise RuntimeError(f"a certification date {t!r} lies outside {FIRST_YEAR} to the read; nothing is written")
    return d


def listing(page: str, today: str) -> dict[str, dict]:
    """{MSD number: {status, certified}} from the certificate list's table; only the number, status and date are read."""
    tables = re.findall(r"<table.*?</table>", page, re.S)
    if len(tables) != 1:
        raise RuntimeError(f"the certificate page holds {len(tables)} tables, not one; nothing is written")
    rows = re.findall(r"<tr.*?</tr>", tables[0], re.S)
    if not rows or _cells(rows[0]) != HEADER:
        raise RuntimeError(f"the certificate list's header changed: {(_cells(rows[0]) if rows else None)!r}; nothing is "
                           "written")
    out: dict[str, dict] = {}
    for r in rows[1:]:
        c = _cells(r)
        if len(c) != len(HEADER):
            raise RuntimeError(f"a certificate list row has {len(c)} cells, not {len(HEADER)}; nothing is written")
        num, status, date = (c[i] for i in KEEP)
        if not _ID.match(num):
            raise RuntimeError(f"an MSD number {num!r} on the certificate list; nothing is written")
        if num in out:
            raise RuntimeError(f"MSD {num} is listed twice on the certificate list; nothing is written")
        if status not in STATUSES:
            raise RuntimeError(f"MSD {num}: a status {status!r} outside {STATUSES}; nothing is written")
        out[num] = {"status": status, "certified": day(date, today)}
    return out


def boundaries() -> list[dict]:
    """Every boundary on TCEQ's map (GeoJSON in WGS84), held to the layer's own count."""
    n = int(query(LAYER, {"where": "1=1", "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(LAYER, {"where": "1=1", "outFields": FIELDS, "returnGeometry": "true", "outSR": "4326",
                          "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": PAGE,
                          "f": "geojson"})
        got = d.get("features") or []
        if not got:
            raise RuntimeError(f"TCEQ's MSD map stopped at {len(out):,} of the {n:,} boundaries it counts; nothing is "
                               "written")
        out.extend(got)
    if n < 0 or len(out) != n or len({(f.get("properties") or {}).get("OBJECTID") for f in out}) != n:
        raise RuntimeError(f"{len(out):,} boundaries read against the {n:,} TCEQ's MSD map counts; nothing is written")
    return out


def _acres(geom: dict) -> float:
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    return round(transform(to_m, shape(geom)).area / ACRE_M2, 2)


def features(polys: list[dict], listed: dict[str, dict]) -> list[dict]:
    """The overlay's features: each boundary with its number, the list's status and date ("Not listed" where the list
    does not carry it) and its own acreage."""
    feats, seen = [], set()
    for f in polys:
        p = f.get("properties") or {}
        num = str(p.get("MSD_ID") or "").strip().upper()
        if not _ID.match(num):
            raise RuntimeError(f"TCEQ's MSD map holds a boundary numbered {num!r}; nothing is written")
        if num in seen:
            raise RuntimeError(f"TCEQ's MSD map holds MSD {num} twice; nothing is written")
        seen.add(num)
        g = f.get("geometry")
        if not g:
            raise RuntimeError(f"MSD {num} has no boundary on the map; nothing is written")
        li = listed.get(num) or {}
        ff = _feature(g, {"MSD": num, "STATUS": li.get("status") or "Not listed", "CERTIFIED": li.get("certified"),
                          "ACRES": _acres(g)}, 0.5, nd=6)
        if ff:
            feats.append(ff)
    return feats


def build() -> dict:
    today = _dt.date.today().isoformat()
    listed = listing(_get(LIST_URL), today)
    polys = boundaries()
    if len(polys) < MIN or len(listed) < MIN:
        raise RuntimeError(f"TCEQ's map holds {len(polys)} MSD boundaries and its list {len(listed)} applications, "
                           f"fewer than {MIN}; nothing is written")
    feats = features(polys, listed)
    on_map = {f["properties"]["MSD"] for f in feats}
    by: dict[str, int] = {}
    for f in feats:
        by[f["properties"]["STATUS"]] = by.get(f["properties"]["STATUS"], 0) + 1
    meta = {
        "source": "Texas Commission on Environmental Quality: the Municipal Setting Designations map layer "
                  "(Public/MSD_Polys) and the Search for Municipal Setting Designation Certificates list",
        "layer": LAYER,
        "list": LIST_URL,
        "page": PAGE_URL,
        "definition": DEFINITION,
        "statute": "Texas Health and Safety Code §§361.801-808",
        "simplified_m": 0.5,
        "fields": {"MSD": "the MSD application number, which is the certificate's for most",
                   "STATUS": "the certificate list's status: Certified, Under Review, Denied or Withdrawn, or Not listed",
                   "CERTIFIED": "the certificate list's certification date",
                   "ACRES": "the map boundary's own area, measured in EPSG:3083"},
        "boundaries": len(feats),
        "by_status": dict(sorted(by.items(), key=lambda kv: -kv[1])),
        "certified_without_a_date": sum(1 for f in feats if f["properties"]["STATUS"] == "Certified"
                                        and not f["properties"]["CERTIFIED"]),
        "listed": len(listed),
        "listed_not_on_the_map": sorted(k for k in listed if k not in on_map),
        "acres": round(sum(f["properties"]["ACRES"] for f in feats), 1),
        "acres_certified": round(sum(f["properties"]["ACRES"] for f in feats if f["properties"]["STATUS"] == "Certified"), 1),
        "not_read": "the applicant's name, the site's name and address, and the list's hand-typed city, county and size",
        "note": "a boundary is TCEQ's approximate one; the certificate and the city's ordinance or restrictive covenant "
                "define the designated groundwater. The map is not a list of designations: the status is the certificate "
                "list's",
        "acknowledgment": "Acknowledgment of the Texas Commission on Environmental Quality in products derived from this "
                          "dataset would be appreciated (the layer's copyright text)",
    }
    _write(os.path.join(OVERLAYS, "msd.geojson"), feats, meta)
    return meta


if __name__ == "__main__":
    print("TCEQ municipal setting designations → overlay")
    m = build()
    print(f"  {m['boundaries']} boundaries, {m['by_status']}; {m['acres']:,} acres, {m['acres_certified']:,} certified; "
          f"{m['certified_without_a_date']} certified without a date; listed but not mapped: {m['listed_not_on_the_map']}")

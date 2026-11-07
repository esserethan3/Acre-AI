#!/usr/bin/env python3
"""
build_npl_sites — EPA's boundaries of the Superfund sites on the National Priorities List (NPL) in Texas, from EPA's own
national feature service:

    python3 platform/bulk/build_npl_sites.py

    data/overlays/npl_sites.geojson   one boundary per Texas NPL site: EPA's id, the site's name, its NPL status in EPA's
                                      words, whether it is a federal facility, the kind of boundary EPA drew, the date
                                      EPA last changed it, and the boundary's own acreage

WHAT A BOUNDARY IS. In the layer's description (National NPL Superfund Site Boundaries, U.S. EPA (Public)): "Boundaries
represent the footprint of a whole site, defined for purposes of this effort as the sum of all of the Operable Units
(OUs) and the current understanding of the full Extent of Contamination. For Federal Facility sites, the total site
polygon may be the Facility boundary. As site investigation and remediation progress, OUs may be added, modified or
refined, and the total site polygon is updated accordingly." EPA's regional teams maintain them, and "Data are
harvested from regional datasets on a weekly basis".

WHAT IS READ. services.arcgis.com/cJ9YHowT8TU7DUyn, FAC_Superfund_Site_Boundaries_EPA_Public, layer 0, where
STATE_CODE='TX', held to the layer's own count of them: EPA_ID, SITE_NAME, SITE_FEATURE_TYPE, NPL_STATUS_CODE,
FEDERAL_FACILITY_DETER_CODE, LAST_CHANGE_DATE and COUNTY, with the polygon in WGS84. The status and federal-facility
codes are read through the layer's own coded-value domains, so the words are EPA's ("Currently on the Final NPL").

NOT READ. The layer also carries the site's street address, city and ZIP, and an EPA site contact's name, telephone
number and e-mail address. None of them is requested.

A boundary keeps EPA's polygon, simplified to 1 m at six decimals. An EPA id that is not one, a site drawn twice, a
status or federal code outside the layer's domains, a domain that changed, or fewer than 50 Texas sites stops the
build; a 403 or 407 is never retried.
"""
from __future__ import annotations

import datetime as _dt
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

LAYER = ("https://services.arcgis.com/cJ9YHowT8TU7DUyn/ArcGIS/rest/services/FAC_Superfund_Site_Boundaries_EPA_Public/"
         "FeatureServer/0")
WHERE = "STATE_CODE='TX'"
FIELDS = "OBJECTID,EPA_ID,SITE_NAME,SITE_FEATURE_TYPE,NPL_STATUS_CODE,FEDERAL_FACILITY_DETER_CODE,LAST_CHANGE_DATE,COUNTY"
NEVER = ("STREET_ADDR_TXT", "ADDR_COMMENT", "CITY_NAME", "ZIP_CODE", "SITE_CONTACT_NAME", "PRIMARY_TELEPHONE_NUM",
         "SITE_CONTACT_EMAIL")
# the layer's coded-value domains as read on 2026-11-07; a change stops the build
STATUS = {"A": "Site is Part of NPL Site", "D": "Deleted from the Final NPL", "F": "Currently on the Final NPL",
          "N": "Not on the NPL", "O": "Not Valid Site or Incident", "P": "Proposed for NPL",
          "R": "Removed from Proposed", "S": "Pre-proposal Site", "W": "Withdrawn"}
FEDERAL = {"Y": "Federal Facility", "N": "Not a Federal Facility", "D": "Status Undetermined"}
MIN = 50
SIMPLIFY_M = 1.0
ACRE_M2 = 4046.8564224
_ID = re.compile(r"^TX[0-9A-Z]{10}$")
UA = "Mozilla/5.0 (ACRE AI; water layers)"
_CA = "/root/.ccr/ca-bundle.crt"
DESCRIPTION = ("Boundaries represent the footprint of a whole site, defined for purposes of this effort as the sum of all "
               "of the Operable Units (OUs) and the current understanding of the full Extent of Contamination. For Federal "
               "Facility sites, the total site polygon may be the Facility boundary. As site investigation and remediation "
               "progress, OUs may be added, modified or refined, and the total site polygon is updated accordingly.")


def _words(s) -> str:
    return " ".join(str(s or "").split())


def layer_info() -> dict:
    """The layer's own description (its fields and their domains) under the network rule: a 403 or 407 is refused at
    once, never retried."""
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)

    def once() -> dict:
        req = urllib.request.Request(LAYER + "?f=json", headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
                body = resp.read()
                n = resp.headers.get("Content-Length")
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise Refused(f"{LAYER}: refused ({e.code}), not retried") from e
            raise
        if n is not None and int(n) != len(body):
            raise ValueError(f"{len(body):,} bytes against a stated {int(n):,}")
        d = json.loads(body.decode("utf-8", "replace"))
        if isinstance(d, dict) and d.get("error"):
            code = d["error"].get("code")
            if code in (403, 407):
                raise Refused(f"{LAYER}: refused ({code}), not retried")
            raise RuntimeError(f"{LAYER}: the service answered {code}: {d['error'].get('message')}")
        return d
    return retry(once, LAYER)


def domains(info: dict) -> None:
    """The layer's status and federal-facility domains must be the ones read on 2026-11-07."""
    got = {f["name"]: {str(c["code"]): _words(c["name"]) for c in (f.get("domain") or {}).get("codedValues") or []}
           for f in info.get("fields") or []}
    for name, want in (("NPL_STATUS_CODE", STATUS), ("FEDERAL_FACILITY_DETER_CODE", FEDERAL)):
        have = got.get(name)
        if have != {k: _words(v) for k, v in want.items()}:
            raise RuntimeError(f"the layer's {name} domain changed: {have!r}; nothing is written")


def boundaries() -> list[dict]:
    """Every Texas site boundary on the layer (GeoJSON in WGS84), held to the layer's own count."""
    domains(layer_info())
    n = int(query(LAYER, {"where": WHERE, "returnCountOnly": "true", "f": "json"}).get("count", -1))
    out: list[dict] = []
    while len(out) < n:
        d = query(LAYER, {"where": WHERE, "outFields": FIELDS, "returnGeometry": "true", "outSR": "4326",
                                     "orderByFields": "OBJECTID", "resultOffset": len(out), "resultRecordCount": 1000,
                                     "f": "geojson"})
        got = d.get("features") or []
        if not got:
            raise RuntimeError(f"EPA's NPL layer stopped at {len(out):,} of the {n:,} Texas sites it counts; nothing is "
                               "written")
        out.extend(got)
    if n < 0 or len(out) != n:
        raise RuntimeError(f"{len(out):,} Texas sites read against the {n:,} EPA's NPL layer counts; nothing is written")
    return out


def _acres(geom: dict) -> float:
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    return round(transform(to_m, shape(geom)).area / ACRE_M2, 1)


def _day(ms) -> str | None:
    if ms in (None, ""):
        return None
    return _dt.datetime.fromtimestamp(int(ms) / 1000, _dt.timezone.utc).date().isoformat()


def features(polys: list[dict]) -> list[dict]:
    """The overlay's features: each site's boundary with its id, name, EPA's status and federal words, boundary type,
    last change date and acreage."""
    feats, seen = [], set()
    for f in polys:
        p = f.get("properties") or {}
        if any(k in p for k in NEVER):
            raise RuntimeError("the layer returned an address or contact field that was never requested; nothing is "
                               "written")
        sid = _words(p.get("EPA_ID")).upper()
        if not _ID.match(sid):
            raise RuntimeError(f"EPA's NPL layer holds a Texas site {sid!r}; nothing is written")
        if sid in seen:
            raise RuntimeError(f"EPA's NPL layer draws {sid} twice; nothing is written")
        seen.add(sid)
        st, fed = _words(p.get("NPL_STATUS_CODE")).upper(), _words(p.get("FEDERAL_FACILITY_DETER_CODE")).upper()
        if st not in STATUS or fed not in FEDERAL:
            raise RuntimeError(f"{sid}: a status {st!r} or federal code {fed!r} outside the layer's domains; nothing is "
                               "written")
        g = f.get("geometry")
        if not g:
            raise RuntimeError(f"{sid} has no boundary on EPA's layer; nothing is written")
        props = {"EPA_ID": sid, "NAME": _words(p.get("SITE_NAME")) or None, "STATUS": STATUS[st],
                 "FEDERAL": fed == "Y", "FEATURE": _words(p.get("SITE_FEATURE_TYPE")) or None,
                 "CHANGED": _day(p.get("LAST_CHANGE_DATE")), "COUNTY": _words(p.get("COUNTY")).title() or None,
                 "ACRES": _acres(g)}
        ff = _feature(g, {k: v for k, v in props.items() if v is not None}, SIMPLIFY_M, nd=6)
        if ff:
            feats.append(ff)
    return feats


def build() -> dict:
    feats = features(boundaries())
    if len(feats) < MIN:
        raise RuntimeError(f"EPA's NPL layer holds {len(feats)} Texas sites, fewer than {MIN}; nothing is written")
    by_status: dict[str, int] = {}
    by_feature: dict[str, int] = {}
    for f in feats:
        p = f["properties"]
        by_status[p["STATUS"]] = by_status.get(p["STATUS"], 0) + 1
        by_feature[p.get("FEATURE") or "none"] = by_feature.get(p.get("FEATURE") or "none", 0) + 1
    meta = {
        "source": "U.S. EPA, National NPL Superfund Site Boundaries, U.S. EPA (Public) (FAC_Superfund_Site_Boundaries_"
                  "EPA_Public, layer 0), Texas sites",
        "layer": LAYER,
        "description": DESCRIPTION,
        "cadence": "Data are harvested from regional datasets on a weekly basis (the layer's description)",
        "simplified_m": SIMPLIFY_M,
        "fields": {"EPA_ID": "EPA's site id", "NAME": "the site's name as EPA gives it",
                   "STATUS": "the NPL status in the words of the layer's own domain",
                   "FEDERAL": "whether the layer codes the site a federal facility",
                   "FEATURE": "the kind of boundary EPA drew (SITE_FEATURE_TYPE)",
                   "CHANGED": "the date EPA last changed the boundary (LAST_CHANGE_DATE)",
                   "COUNTY": "EPA's county", "ACRES": "the boundary's own area, measured in EPSG:3083"},
        "sites": len(feats),
        "by_status": dict(sorted(by_status.items(), key=lambda kv: -kv[1])),
        "by_feature": dict(sorted(by_feature.items(), key=lambda kv: -kv[1])),
        "federal_facilities": sum(1 for f in feats if f["properties"]["FEDERAL"]),
        "newest_change": max((f["properties"].get("CHANGED") or "" for f in feats), default=None) or None,
        "acres": round(sum(f["properties"]["ACRES"] for f in feats), 1),
        "not_read": "the site's street address, city and ZIP, and the EPA site contact's name, telephone and e-mail",
    }
    _write(os.path.join(OVERLAYS, "npl_sites.geojson"), feats, meta)
    return meta


if __name__ == "__main__":
    print("EPA NPL Superfund site boundaries in Texas → overlay")
    m = build()
    print(f"  {m['sites']} sites, {m['by_status']}; {m['by_feature']}; {m['federal_facilities']} federal facilities; "
          f"{m['acres']:,} acres; newest change {m['newest_change']}")

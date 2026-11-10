#!/usr/bin/env python3
"""Surface casing of the oil and gas wells completed since 2014, placed at their surface holes → data/water/surface_casing.json.gz.

    python3 platform/bulk/build_surface_casing.py

WHY. Statewide Rule 13 has an operator set surface casing through the usable-quality water the Railroad Commission's
Groundwater Advisory Unit names for the location, and no more than 200 ft below that protection depth without the
district director's approval. A well's surface-casing shoe therefore brackets the protection depth where it was drilled:
commonly between shoe − 200 ft and the shoe. Read across the wells near a tract, that is a bound on how deep usable-quality
water reaches there, from records already public, without a Groundwater Advisory Unit letter. It is a bound, not a
determination: the district director can approve more surface casing than specified for well control by field or area,
and less only well by well (§3.13(b)(1)(H)); field rules approved before the rule can set their own casing; the protection
depth can take in brackish or salt zones tied to usable-quality water (§3.13(a)(2)(C)); and depths are as the operator
reported them, from the kelly bushing or the ground. The rule names no 25-ft margin below the protection depth.

WHAT THE SOURCES ARE.

    u9m4-xnh6   RRC-Wellbore Casing on the Texas Open Data Portal (Form G-1/W-2, one row per casing string): only the
                current record set (on_top_record), only wells completed on or after 2014-01-01, the date from which
                the current rule applies to wells spudded ("Operators shall comply with this section for any wells that
                will be spudded on or after January 1, 2014"), and only strings set 100 ft or deeper, which leaves out
                conductor pipe
    layer 9     "Horiz/Dir Surface Locations" of the RRC GIS viewer's public map service
                (gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/9): the surface hole
                of every horizontal and directional well, NAD83, keyed by the 8-digit API number
    bottom spot data/water/rrc_wellbores.json.gz (build_rrc_wellbores.py): for a well not in layer 9, a vertical one,
                the bottom spot lies under the surface hole

The casing table names no string's purpose, so the surface string is read: the shallowest string set 100 ft or deeper,
taken only when the well reports at least one deeper string, the shallow one is the wider of the two where both sizes are
reported (or no deeper than half the deepest string where they are not), it is not reported with cement topping out more
than 50 ft below the surface (the rule cements surface casing to the surface), and it sits shallower than the well's total
depth and no deeper than 5,000 ft. A well that fails any of these is counted by reason and left out; nothing is guessed.

WHAT A SHOE IS NOT. A depth the operator reported for one well: not a Groundwater Advisory Unit protection depth, not the
base of fresh water (usable-quality water runs to 3,000 mg/L), not a measurement of the aquifer, and not today's
determination — RRC's Permian Basin Disposal Well Review notes a determination can deepen after a well is drilled. No operator or lease is
read. Source: Railroad Commission of Texas, https://data.texas.gov and https://gis.rrc.texas.gov (no login).
"""
from __future__ import annotations

import datetime as _dt
import gzip
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402  (platform/bulk: round 6's network rule and completeness checks)
from positions import SCALE, Tally, keep  # noqa: E402  (round 9, step 80: the source's published precision)
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "surface_casing.json.gz")
WELLBORES = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")
HOST = "https://data.texas.gov"
CASING = "u9m4-xnh6"
LAYER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/9"
RULE_URL = "https://www.law.cornell.edu/regulations/texas/16-Tex-Admin-Code-SS-3-13"
SINCE = "2014-01-01"
PAGE = 50_000
UA = "ACRE AI (reading the Railroad Commission's open data)"
MIN_FT, MAX_SHOE_FT, TOC_SURFACE_FT = 100, 5_000, 50
RULE = {
    "citation": "16 Tex. Admin. Code §3.13 (Statewide Rule 13), as published by Cornell LII, read 2026-10-29",
    "source_url": RULE_URL,
    "applies": ("(a): \"Operators shall comply with this section for any wells that will be spudded on or after January 1, "
                "2014.\""),
    "amount_required": ("(b)(1)(B)(i): \"An operator shall set and cement sufficient surface casing to protect all "
                        "usable-quality water strata, as defined by the Groundwater Advisory Unit of the Oil and Gas Division.\""),
    "not_deeper": ("(b)(1)(B)(i): \"In no case, however, is surface casing to be set deeper than 200 feet below the "
                   "specified depth without prior approval from the district director.\""),
    "alternative": ("(b)(1)(H)(i): \"Alternative programs for setting less than specified amounts of surface casing will be "
                    "considered on an individual well basis only.\""),
    "more_casing": ("(b)(1)(H)(i): \"Alternative programs for setting more than specified amounts of surface casing for well "
                    "control purposes may be requested on a field or area basis.\""),
    "letter": ("(b)(1)(B)(i): \"Unless surface casing requirements are specified in field rules approved prior to the "
               "effective date of this rule, before drilling any well, an operator shall obtain a letter from the Groundwater "
               "Advisory Unit of the Oil and Gas Division stating the protection depth.\""),
    "protection_depth": ("(a)(2)(C): \"Protection depth--Depth to which usable-quality water must be protected, as "
                         "determined by the Groundwater Advisory Unit of the Oil and Gas Division, which may include zones "
                         "that contain brackish or saltwater if such zones are correlative and/or hydrologically connected "
                         "to zones that contain usable-quality water.\""),
    "shallow_wells": ("(b)(1)(B)(ii): \"Any well drilled to a total depth of 1,000 feet or less below the ground surface may "
                      "be drilled without setting surface casing\" (where no shallow gas or abnormal pressure is known and "
                      "production casing is cemented to the surface)"),
    "deep_approval": ("(b)(1)(A): \"Any proposal to set surface casing to a depth of 3,500 feet or greater shall require "
                      "prior approval of the appropriate district director.\""),
    "not_in_the_rule": ("the rule names no 25-ft margin below the protection depth; the plan's 25 ft came from a news report, "
                        "so the bound's shallow edge is the shoe itself"),
}


def _get(url: str, tries: int = 5, timeout: int = 600):

    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    try:                                                     # a refusal is never retried (round 6's network rule)
        return netrule.retry(once, url[:120], tries=min(tries, netrule.RETRIES + 1))
    except netrule.Refused:
        raise
    except RuntimeError as e:
        raise SystemExit(f"no answer from {url[:200]}: {e}") from e


def soda(params: dict) -> list:
    return _get(f"{HOST}/resource/{CASING}.json?" + urllib.parse.urlencode(params))


def view_meta() -> dict:
    v = _get(f"{HOST}/api/views/{CASING}.json", timeout=120)
    ts = v.get("rowsUpdatedAt")
    return {"name": v.get("name"),
            "rows_updated": _dt.datetime.fromtimestamp(ts, _dt.timezone.utc).date().isoformat() if ts else None}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _api(v) -> int | None:
    s = re.sub(r"\D", "", str(v or ""))
    return int(s[-8:]) if len(s) >= 8 else None


def casing_rows(sha) -> list:
    out, off = [], 0
    where = f"on_top_record = true AND completion_date >= '{SINCE}T00:00:00' AND csg_depth >= {MIN_FT}"
    while True:
        rows = soda({"$select": "api_no,csg_depth,csg_size,toc,completion_date,total_depth_g1w2",
                     "$where": where, "$order": "api_no,csg_depth,id", "$limit": PAGE, "$offset": off})
        sha.update(json.dumps(rows, sort_keys=True).encode("utf-8"))
        out += rows
        if len(rows) < PAGE:
            break
        off += PAGE
        time.sleep(0.5)
    netrule.counted(len(out), netrule.portal_count(lambda _d, q: soda(q), CASING, {"$where": where}), CASING)   # round 6, step 54
    return out


def surface_points(sha) -> tuple[dict, int]:
    """{api: (lat, lon)} from layer 9, and the layer's own count."""
    count = _get(f"{LAYER}/query?where=1%3D1&returnCountOnly=true&f=json", timeout=120).get("count") or 0
    pts, off = {}, 0
    while True:
        q = urllib.parse.urlencode({"where": "1=1", "outFields": "API,GIS_LAT83,GIS_LONG83", "returnGeometry": "false",
                                    "orderByFields": "OBJECTID", "resultOffset": off, "resultRecordCount": 1000, "f": "json"})
        feats = _get(f"{LAYER}/query?{q}", timeout=180).get("features") or []
        sha.update(json.dumps(feats, sort_keys=True).encode("utf-8"))
        for f in feats:
            a = f.get("attributes") or {}
            api, la, lo = _api(a.get("API")), _num(a.get("GIS_LAT83")), _num(a.get("GIS_LONG83"))
            if api and la and lo and 25.5 <= la <= 36.8 and -106.9 <= lo <= -93.3:
                pts.setdefault(api, (la, lo))
        if len(feats) < 1000:
            return pts, count
        off += 1000
        time.sleep(0.3)


def _depth(r: dict) -> float:
    """A casing row's depth, on the rows surface_string reads: those that report one."""
    d = _num(r["csg_depth"])
    assert d is not None
    return d


def surface_string(strings: list) -> tuple[dict | None, str]:
    """(the surface string, '') or (None, the reason it could not be read). `strings` are one well's casing rows with
    csg_depth >= MIN_FT, any order."""
    s = sorted((r for r in strings if _num(r.get("csg_depth"))), key=_depth)
    if len(s) < 2:
        return None, "one string only"
    s0, s1, deep = s[0], s[1], s[-1]
    d0 = _depth(s0)
    z0, z1 = _num(s0.get("csg_size")), _num(s1.get("csg_size"))
    if z0 and z1:
        if not z0 > z1:
            return None, "shallowest string no wider than the next"
    elif d0 > 0.5 * _depth(deep):
        return None, "sizes unreported and the shallowest string sits below half the deepest"
    toc = _num(s0.get("toc"))
    if toc is not None and toc > TOC_SURFACE_FT:
        return None, "cement reported topping out below the surface"
    td = max((_num(r.get("total_depth_g1w2")) or 0 for r in s), default=0)
    if td and d0 >= td:
        return None, "at or below total depth"
    if d0 > MAX_SHOE_FT:
        return None, f"deeper than {MAX_SHOE_FT:,} ft"
    return s0, ""


def _bottoms() -> dict:
    if not os.path.exists(WELLBORES):
        raise SystemExit(f"{os.path.relpath(WELLBORES, ROOT)} is needed (build_rrc_wellbores.py) for the vertical wells")
    with gzip.open(WELLBORES, "rt", encoding="utf-8") as fh:
        d = json.load(fh)
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)        # 10^8 since round 8, step 73; 10^5 before
    return {a: (la / s, lo / s) for a, la, lo in zip(d["api"], d["lat"], d["lon"]) if a > 0}


def build(out_path: str = OUT) -> dict:
    sha = hashlib.sha256()
    src = view_meta()
    rows = casing_rows(sha)
    by: dict = {}
    for r in rows:
        a = _api(r.get("api_no"))
        if a:
            by.setdefault(a, []).append(r)
    pts, layer_count = surface_points(sha)
    bottoms = _bottoms()
    cols = {"api": [], "lat": [], "lon": [], "shoe": [], "year": [], "surface_point": []}
    tally = Tally()
    dropped, unlocated = Counter(), 0
    for a, strings in sorted(by.items()):
        year = max(int(y) for y in (str(r.get("completion_date") or "")[:4] for r in strings) if y.isdigit())
        if year > _dt.date.today().year:
            dropped["completion date after today"] += 1
            continue
        s0, why = surface_string(strings)
        if s0 is None:
            dropped[why] += 1
            continue
        if a in pts:
            (la, lo), sp = pts[a], 1
        elif a in bottoms:
            (la, lo), sp = bottoms[a], 0
        else:
            unlocated += 1
            continue
        cols["api"].append(a)
        cols["lat"].append(round(keep(la) * SCALE))
        cols["lon"].append(round(keep(lo) * SCALE))
        tally.add(la, lo)
        cols["shoe"].append(int(round(_depth(s0))))
        cols["year"].append(year)
        cols["surface_point"].append(sp)
    n = len(cols["api"])
    meta = {
        "version": "surface-casing-2",
        "position_scale": SCALE,
        "decimals_published": tally.meta(),
        "source": ("Railroad Commission of Texas: RRC-Wellbore Casing on the Texas Open Data Portal; Horiz/Dir Surface "
                   "Locations of the RRC GIS viewer's public map service; RRC-Well Bottom Location for vertical wells"),
        "datasets": {CASING: src, "rrc_gis_layer_9": {"url": LAYER, "features": layer_count}},
        "retrieved": _dt.date.today().isoformat(),
        "pull_sha256": sha.hexdigest(),
        "completed_since": SINCE,
        "casing_rows_read": len(rows),
        "wells_read": len(by),
        "wells_with_a_surface_string": n,
        "placed_at_surface_point": sum(cols["surface_point"]),
        "placed_at_bottom_spot": n - sum(cols["surface_point"]),
        "unlocated": unlocated,
        "left_out": dict(dropped.most_common()),
        "rule": RULE,
        "selection": (f"the shallowest string set {MIN_FT} ft or deeper, when the well reports a deeper string, is the wider "
                      f"of the two where both sizes are reported (or no deeper than half the deepest string), is not reported "
                      f"with cement topping out more than {TOC_SURFACE_FT} ft down, and sits above total depth and no deeper "
                      f"than {MAX_SHOE_FT:,} ft"),
        "layout": ("columns, one position per well: api (8-digit, county code and well number), lat and lon (NAD83 degrees "
                   "× position_scale, 10^8 since round 9, step 80: every decimal the source gives, up to eight — the surface hole for a horizontal or directional well, the bottom spot for a vertical one), "
                   "shoe (ft, as reported), year (completion), surface_point (1 from layer 9, 0 from the bottom spot)"),
        "is_not": ("a depth an operator reported for one well: not a Groundwater Advisory Unit protection depth, not the base of "
                   "fresh water, not a measurement of the aquifer. No operator or lease is read"),
    }
    store = {"meta": meta, **cols}
    raw = json.dumps(store, separators=(",", ":")).encode("utf-8")
    with gzip.open(out_path + ".tmp", "wb", compresslevel=9) as fh:
        fh.write(raw)
    os.replace(out_path + ".tmp", out_path)
    print(f"{len(by):,} wells completed since {SINCE} read; {n:,} with a surface string placed "
          f"({meta['placed_at_surface_point']:,} at a surface point, {meta['placed_at_bottom_spot']:,} at a bottom spot); "
          f"{sum(dropped.values()):,} left out by reason, {unlocated:,} unlocated → "
          f"{os.path.relpath(out_path, ROOT)} ({os.path.getsize(out_path) / 1e6:.1f} MB)")
    return store


if __name__ == "__main__":
    sys.exit(0 if build() else 1)

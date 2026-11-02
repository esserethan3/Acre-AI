#!/usr/bin/env python3
"""Every oil and gas wellbore the Railroad Commission maps, with its plugging and casing records on file
→ data/water/rrc_wellbores.json.gz.

    python3 platform/bulk/build_rrc_wellbores.py

WHAT THE SOURCES ARE. Three Railroad Commission tables on the Texas Open Data Portal (data.texas.gov), joined on the
8-digit API number (county code and well number):

    uumf-5r4y   RRC-Well Bottom Location — "all the well bottom spots on the RRC GIS map", NAD83 latitude and longitude
                for 1.4 million wells. For a vertical well the bottom spot is where it was drilled; for a directional or
                horizontal one it is where the hole ends, which can be a mile or more from the pad
    wfzn-9fje   RRC-Wellbore Plugging — Form W-3, one row per plug; kept per API: the latest W-3 date and its total depth
    u9m4-xnh6   RRC-Wellbore Casing — Form G-1/W-2, one row per casing string; kept per API: how many strings, how many
                carry a top of cement, the deepest string and the total depth

Only each well's current record set is read (on_top_record), and the plugging and casing tables are rolled up by the
portal itself (SoQL group by API), so no plug or string row is downloaded.

WELLS WITH NO API NUMBER. About 363,000 bottom spots carry only the 3-digit county code where the API number goes: wells
the Commission maps without a number of their own. They are kept, marked by a negative county code, because an
undocumented old hole is precisely what a review of nearby wellbores looks for; no plugging or casing record can join
to them.

WHAT A RECORD IS NOT. A bottom spot with a W-3 on file says a plugging report was filed, not that the plugs are sound;
casing on file says strings were reported, not that the cement isolates anything; a well with neither may be one whose
paper predates the digital record. None of it is the half-mile review the Commission makes of a disposal application,
which reads every penetration's records against the injection interval. No operator or lease is read.

Source: Railroad Commission of Texas, datasets on the Texas Open Data Portal, https://data.texas.gov (no login).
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
from collections import Counter
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "rrc_wellbores.json.gz")
HOST = "https://data.texas.gov"
BOTTOM, PLUG, CASING = "uumf-5r4y", "wfzn-9fje", "u9m4-xnh6"
PAGE = 50_000
UA = "ACRE AI (reading the Railroad Commission's open data)"
TX = (25.5, 36.8, -106.9, -93.3)          # a bottom spot outside this box is a mapping error, counted and dropped
SCALE = 100_000_000                       # lat and lon in degrees × 10^8: the eight decimals RRC publishes, kept whole
                                          # (round 8, step 73; five, 10^5, until then, which put spots up to 0.7 m off)


def soda(dataset: str, params: dict, tries: int = 5) -> list:
    url = f"{HOST}/resource/{dataset}.json?" + urllib.parse.urlencode(params)

    def once():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.loads(r.read().decode("utf-8"))
    try:                                                     # a refusal is never retried (round 6's network rule)
        return netrule.retry(once, f"the portal ({dataset})", tries=min(tries, netrule.RETRIES + 1))
    except netrule.Refused:
        raise
    except RuntimeError as e:
        raise SystemExit(f"the portal did not answer {url[:200]}: {e}") from e


def paged(dataset: str, params: dict, order: str, sha) -> list:
    out, off = [], 0
    while True:
        rows = soda(dataset, {**params, "$limit": PAGE, "$offset": off, "$order": order})
        sha.update(json.dumps(rows, sort_keys=True).encode("utf-8"))
        out += rows
        if len(rows) < PAGE:
            break
        off += PAGE
        time.sleep(0.5)
    netrule.counted(len(out), netrule.portal_count(soda, dataset, params), dataset)   # the portal sends no length (round 6, step 54)
    return out


def view_meta(dataset: str) -> dict:
    req = urllib.request.Request(f"{HOST}/api/views/{dataset}.json", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        v = json.loads(r.read().decode("utf-8"))
    ts = v.get("rowsUpdatedAt")
    return {"name": v.get("name"), "rows_updated": _dt.datetime.fromtimestamp(ts, _dt.timezone.utc).date().isoformat() if ts else None}


def _api(v) -> int | None:
    """The 8-digit API as an integer; a bottom spot mapped with only its 3-digit county code comes back as minus that
    code; None for anything else."""
    s = re.sub(r"\D", "", str(v or ""))
    if len(s) >= 8:
        return int(s[-8:])
    return -int(s) if len(s) == 3 and int(s) > 0 else None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _fixed(v) -> int | None:
    """A coordinate as RRC publishes it, in units of 10^-8 degree, exactly: read from the decimal string itself, so no
    binary rounding comes between RRC's digits and the store. A ninth decimal (none was published on 2026-11-02) is
    rounded half to even."""
    try:
        return int(Decimal(str(v).strip()).scaleb(8).to_integral_value(ROUND_HALF_EVEN))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _places(v) -> int:
    """How many decimals RRC published for a coordinate."""
    s = str(v or "").strip()
    return len(s.split(".", 1)[1]) if "." in s else 0


def build(out_path: str = OUT) -> dict:
    sha = hashlib.sha256()
    sources = {k: view_meta(k) for k in (BOTTOM, PLUG, CASING)}
    bottoms = paged(BOTTOM, {"$select": "api,gis_lat83,gis_long83"}, "api", sha)
    plugs = paged(PLUG, {"$select": "api_no,max(w3_date) as w3,max(total_depth_w3) as td",
                         "$where": "on_top_record = true", "$group": "api_no"}, "api_no", sha)
    casing = paged(CASING, {"$select": "api_no,count(*) as n,count(toc) as toc,max(csg_depth) as deep,max(total_depth_g1w2) as td",
                            "$where": "on_top_record = true", "$group": "api_no"}, "api_no", sha)
    p = {}
    for r in plugs:
        a = _api(r.get("api_no"))
        if a is not None:
            y = int(str(r.get("w3") or "")[:4]) if re.match(r"\d{4}", str(r.get("w3") or "")) else 0
            p[a] = (y, _num(r.get("td")))
    c = {}
    for r in casing:
        a = _api(r.get("api_no"))
        if a is not None:
            c[a] = (int(r.get("n") or 0), int(r.get("toc") or 0), _num(r.get("deep")), _num(r.get("td")))
    cols = {"api": [], "lat": [], "lon": [], "w3": [], "csg": [], "toc": [], "td": []}
    seen, dup, outside, bad = set(), 0, 0, 0
    places = {"lat": Counter(), "lon": Counter()}
    for r in bottoms:
        a = _api(r.get("api"))
        la, lo = _num(r.get("gis_lat83")), _num(r.get("gis_long83"))
        fla, flo = _fixed(r.get("gis_lat83")), _fixed(r.get("gis_long83"))
        if a is None or la is None or lo is None or fla is None or flo is None:
            bad += 1
            continue
        if not (TX[0] <= la <= TX[1] and TX[2] <= lo <= TX[3]):
            outside += 1
            continue
        if a > 0 and a in seen:
            dup += 1
            continue
        seen.add(a)
        w3, td_w3 = p.get(a, (0, None))
        n, toc, _deep, td_c = c.get(a, (0, 0, None, None))
        td = max([x for x in (td_w3, td_c) if x], default=0)
        cols["api"].append(a)
        cols["lat"].append(fla)
        cols["lon"].append(flo)
        places["lat"][_places(r.get("gis_lat83"))] += 1
        places["lon"][_places(r.get("gis_long83"))] += 1
        cols["w3"].append(w3)
        cols["csg"].append(min(n, 99))
        cols["toc"].append(min(toc, 99))
        cols["td"].append(int(td) if td and td < 60000 else 0)
    n = len(cols["api"])
    no_api = sum(1 for a in cols["api"] if a < 0)
    plugged = sum(1 for y in cols["w3"] if y)
    with_csg = sum(1 for k in cols["csg"] if k)
    neither = sum(1 for y, k in zip(cols["w3"], cols["csg"]) if not y and not k)
    meta = {
        "version": "rrc-wellbores-2",
        "source": "Railroad Commission of Texas on the Texas Open Data Portal: RRC-Well Bottom Location, RRC-Wellbore Plugging (W-3), RRC-Wellbore Casing (G-1/W-2)",
        "datasets": {BOTTOM: sources[BOTTOM], PLUG: sources[PLUG], CASING: sources[CASING]},
        "retrieved": _dt.date.today().isoformat(),
        "pull_sha256": sha.hexdigest(),
        "bottom_spots_read": len(bottoms),
        "wellbores": n,
        "with_no_api_number": no_api,
        "dropped": {"no_api_or_coordinate": bad, "outside_texas": outside, "repeated_api": dup},
        "with_w3_plugging_record": plugged,
        "with_casing_record": with_csg,
        "with_neither": neither,
        "plug_records_not_mapped": sum(1 for a in p if a not in seen),
        "casing_records_not_mapped": sum(1 for a in c if a not in seen),
        "by_county_code": dict(Counter(f"{(a // 100000) if a > 0 else -a:03d}" for a in cols["api"]).most_common()),
        "position_scale": SCALE,
        "decimals_published": {k: {str(n): c for n, c in sorted(v.items(), reverse=True)} for k, v in places.items()},
        "layout": ("columns, one position per wellbore: api (8-digit, county code and well number; minus the county code "
                   "for a well mapped with no API number), lat and lon (NAD83 "
                   "degrees × 100,000,000, position_scale: RRC's published decimals, up to eight, kept whole; "
                   "decimals_published counts them), w3 (year of the latest W-3 plugging record, 0 for none), csg (casing strings on the "
                   "current G-1/W-2, capped at 99), toc (of those, strings with a top of cement recorded), td (total depth ft "
                   "as the W-3 or G-1/W-2 states it, 0 where neither does)"),
        "bottom_spot": ("RRC's GIS bottom spot: for a vertical well where it was drilled, for a directional or horizontal one "
                        "where the hole ends, which can be a mile or more from the pad"),
        "is_not": ("a W-3 on file is a plugging report filed, not plugs found sound; casing on file is strings reported, not "
                   "cement that isolates; neither on file may be paper that predates the digital record. Not the Commission's "
                   "half-mile review of a disposal application. No operator or lease is read"),
    }
    store = {"meta": meta, **cols}
    raw = json.dumps(store, separators=(",", ":")).encode("utf-8")
    with gzip.open(out_path + ".tmp", "wb", compresslevel=9) as fh:
        fh.write(raw)
    os.replace(out_path + ".tmp", out_path)
    print(f"{n:,} wellbores mapped ({no_api:,} with no API number; {plugged:,} with a W-3, {with_csg:,} with casing, {neither:,} with neither); dropped "
          f"{bad + outside + dup:,} → {os.path.relpath(out_path, ROOT)} ({os.path.getsize(out_path) / 1e6:.1f} MB)")
    return store


if __name__ == "__main__":
    sys.exit(0 if build() else 1)

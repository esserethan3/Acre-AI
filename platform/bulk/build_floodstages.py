#!/usr/bin/env python3
"""NWS flood categories and record crests for Texas river gauges
→ data/water/flood_stages.json.

What. The National Water Prediction Service's gauge API lists every NWS
forecast-point gauge with its location id, USGS site number where the
gauge is a USGS station, county, coordinates, service status, the flood
categories the local forecast office set (action, minor, moderate and
major stages in feet, with flows where defined) and the historic crests
on record. This builder reads the national list, keeps Texas, reads each
Texas gauge's record (722 on 2026-09-15; about 455 carry defined flood
categories) and writes one compact record per gauge, caching the raw
answers so a re-run reads nothing twice.

Impact statements (added 2026-11-07). Each gauge's record also carries
the forecast office's impact statements: what floods near the gauge at a
stage, in the office's own words ("Minor overbank flooding of pasture
land and oil fields will occur..."). 387 of the 724 Texas gauges carry
them on 2026-11-07, 2,305 statements in all. They are kept with their
stage, sorted by stage, whitespace collapsed and nothing else changed; a
statement with the missing sentinel for its stage, or no text, is
dropped. They name roads, subdivisions, parks and landmarks; a scan of
all 2,305 found no house number and no one named as a person.

The network rule (netrule.py). A reset, a timeout, a 429 or a server
error is tried three more times; a 403 or 407 is a refusal, raised at
once, never retried, and it stops the build with nothing written.

What it is not. A flood category is the stage at which the forecast
office expects impacts near the gauge, not a finding about any parcel; a
record crest is one day at one gauge. The gauge site line (sitelines.py)
adds the categories beside the nearest USGS gauge's record only when that
gauge is the same station (joined on the USGS site number), and says so.

Sources (read 2026-09-15; re-read 2026-11-07):
  https://api.water.noaa.gov/nwps/v1/gauges            (the national list; the state filter is applied locally)
  https://api.water.noaa.gov/nwps/v1/gauges/{lid}      (one gauge's record)

Usage:
  python3 platform/bulk/build_floodstages.py [--no-download] [--pause 0.3]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import Refused, retry  # noqa: E402  (round 6's network rule: a 403 or 407 is never retried)

VERSION = "floodstages-2"                       # -2 (2026-11-07): the impact statements are kept
UA = "Mozilla/5.0 (ACRE AI; flood stages)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "flood_stages.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "nwps")
LIST_URL = "https://api.water.noaa.gov/nwps/v1/gauges"
DETAIL_URL = "https://api.water.noaa.gov/nwps/v1/gauges/{lid}"
STATE = "TX"
MISSING = -9999
CATEGORIES = ("action", "minor", "moderate", "major")
CRESTS_KEPT = 3
RETRY_PAUSE = 2.0                               # seconds before the first retry, doubled each time (netrule.retry)


def _get(url: str) -> dict:
    """One GET of a gauge answer, whole: a body short of its stated length is a dropped request (OSError), and one that
    does not parse is a cut-off answer (ValueError), each tried again under the rule."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read()
        length = resp.headers.get("Content-Length")
    if length is not None and len(body) != int(length):
        raise OSError(f"{len(body):,} of {int(length):,} bytes")
    return json.loads(body.decode("utf-8", "replace"))


def _cached(path: str, url: str, do_download: bool, pause: float = 0.0) -> dict | None:
    """The cached answer, else one read under the network rule. A refusal (netrule.Refused) is raised, never retried,
    and stops the build; a read that still fails after three retries is reported and counted unread."""
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    if not do_download:
        return None
    try:
        d = retry(lambda: _get(url), url, pause=RETRY_PAUSE)
    except Refused:
        raise
    except RuntimeError as exc:
        print(f"  {url}: failed ({exc})", file=sys.stderr)
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(path + ".part", path)
    if pause:
        time.sleep(pause)
    return d


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f <= MISSING or f != f else f


def normalize(d: dict) -> dict | None:
    """One gauge's API record → the compact record, or None without a location."""
    lat, lon = _num(d.get("latitude")), _num(d.get("longitude"))
    if lat is None or lon is None:
        return None
    flood = d.get("flood") or {}
    cats = {}
    for name in CATEGORIES:
        c = (flood.get("categories") or {}).get(name) or {}
        st, fl = _num(c.get("stage")), _num(c.get("flow"))
        if st is not None or fl is not None:
            cats[name] = {k: v for k, v in (("stage_ft", st), ("flow_cfs", fl)) if v is not None}
    crests = []
    for c in ((flood.get("crests") or {}).get("historic") or []):
        st = _num(c.get("stage"))
        when = str(c.get("occurredTime") or "")[:10]
        if st is None or not when or when.startswith("0001"):
            continue
        e = {"stage_ft": st, "date": when}
        fl = _num(c.get("flow"))
        if fl is not None:
            e["flow_cfs"] = fl
        if str(c.get("preliminary") or "").upper() == "P":
            e["preliminary"] = True
        crests.append(e)
    crests.sort(key=lambda e: (-e["stage_ft"], e["date"]))
    impacts = sorted({(st, text) for st, text in ((_num(i.get("stage")), " ".join(str(i.get("statement") or "").split()))
                                                  for i in (flood.get("impacts") or []) if isinstance(i, dict))
                      if st is not None and text})
    svc = d.get("inService")
    in_service = bool(svc.get("enabled", True)) if isinstance(svc, dict) else (True if svc is None else bool(svc))
    rec = {"lid": str(d.get("lid") or "").strip(), "name": str(d.get("name") or "").strip(),
           "county": str((d.get("county") or "")).strip(), "lat": lat, "lon": lon,
           "in_service": in_service, "stage_unit": str(flood.get("stageUnits") or "ft")}
    if isinstance(d.get("inundation"), dict) and d["inundation"].get("enabled"):
        rec["fim"] = True                       # NWS flood inundation mapping is published for this gauge
    usgs = str(d.get("usgsId") or "").strip()
    if usgs:
        rec["usgs"] = usgs
    if cats:
        rec["categories"] = cats
    if crests:
        rec["crests"] = crests[:CRESTS_KEPT]
    if impacts:
        rec["impacts"] = [{"stage_ft": st, "statement": text} for st, text in impacts]   # the office's words, by stage
    return rec


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True, pause: float = 0.3, state: str = STATE) -> dict:
    lst = _cached(os.path.join(raw_dir, "gauges.json"), LIST_URL, do_download) or {}
    lids = sorted({str(g.get("lid")) for g in (lst.get("gauges") or []) if ((g.get("state") or {}).get("abbreviation") == state) and g.get("lid")})
    recs, missing = [], 0
    for i, lid in enumerate(lids, 1):
        d = _cached(os.path.join(raw_dir, f"{lid}.json"), DETAIL_URL.format(lid=lid), do_download, pause)
        if not d or d.get("code"):
            missing += 1
            continue
        r = normalize(d)
        if r:
            recs.append(r)
        if i % 100 == 0:
            print(f"  {i}/{len(lids)} gauges read", file=sys.stderr)
    recs.sort(key=lambda r: r["lid"])
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(), "list_url": LIST_URL, "detail_url": DETAIL_URL, "state": state,
            "listed": len(lids), "read": len(recs), "unread": missing,
            "with_usgs_site": sum(1 for r in recs if r.get("usgs")), "with_categories": sum(1 for r in recs if r.get("categories")),
            "with_crests": sum(1 for r in recs if r.get("crests")), "in_service": sum(1 for r in recs if r["in_service"]),
            "with_impacts": sum(1 for r in recs if r.get("impacts")), "impact_statements": sum(len(r.get("impacts") or []) for r in recs),
            "note": "a flood category is the stage at which the forecast office expects impacts near the gauge, not a finding about any parcel; "
                    "an impact statement is the office's own description of what floods near the gauge at that stage, kept in its words "
                    "with only whitespace collapsed; the missing sentinel -9999 is dropped"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "gauges": recs}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--pause", type=float, default=0.3, help="seconds between gauge reads")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, pause=a.pause)
    print(f"{m['read']} Texas NWS gauges ({m['with_categories']} with flood categories, {m['with_usgs_site']} at USGS sites, "
          f"{m['with_crests']} with crests, {m['with_impacts']} with {m['impact_statements']:,} impact statements; "
          f"{m['unread']} unread) → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

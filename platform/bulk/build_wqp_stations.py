"""Water Quality Portal period-of-record summaries for Texas monitoring
stations → data/water/wqp_stations.json.

Source: the Water Quality Portal (EPA, USGS and NWQMC;
https://www.waterqualitydata.us), whose `summary/monitoringLocation`
service answers, per station, year and characteristic, how many
activities and results every contributing organisation (TCEQ's SWQM
program, the USGS, others) has submitted and when the last result was
submitted. Pulled county by county (`statecode=US:48&countycode=US:48:nnn`,
dataProfile=periodOfRecord), each county's CSV summarised in memory and
cached as data/water/raw/wqp/<fips>.json (fetch time, rows, stations), so
the pull is resumable.

Per station: organisation, name, type, coordinates, county, first and
last summarised year, the number of results, the characteristic types
sampled with their result counts and last years, and the date the last
result was submitted. This is a record of what has been sampled where
and when — not a result, not a standard, not a condition of the water
today, and never a parcel's water. Results themselves stay at the portal
by station id (the `Result` service), which the store's meta names.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import os
import sys
import time
from typing import Any, Iterator, cast

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import Refused                                       # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "wqp")
OUT = os.path.join(ROOT, "data", "water", "wqp_stations.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
URL = "https://www.waterqualitydata.us/data/summary/monitoringLocation/search"
RESULTS_URL = "https://www.waterqualitydata.us/data/Result/search"
VERSION = "wqp-stations-1"
PAUSE_S = 1.0


def _get(params: dict, tries: int = 4) -> str:
    """The portal's answer under the network rule (netrule.py): a 403 or 407 is refused at once and never asked again,
    any other client error but a 429 raised at once; a reset, a timeout, a 429 or a server error tried again."""
    import requests
    last: Exception | None = None
    for i in range(tries):
        try:
            r = requests.get(URL, params=params, timeout=300, headers={"User-Agent": "acre-ai water research (python-requests)"})
        except Exception as e:                       # noqa: BLE001 — a reset or a timeout: retried, then raised
            last = e
        else:
            if r.status_code == 200:
                return r.text
            if r.status_code in (403, 407):
                raise Refused(f"{URL}: {r.status_code} (not retried)")
            if r.status_code != 429 and r.status_code < 500:
                raise RuntimeError(f"{URL}: {r.status_code} {r.text[:200]}")
            last = RuntimeError(f"{r.status_code} {r.text[:200]}")
        time.sleep(2 ** i)
    raise last if last is not None else RuntimeError(f"{URL}: asked {tries} times, no answer")


def counties() -> list[tuple[str, str]]:
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    return sorted((f["properties"]["fips"], f["properties"]["name"]) for f in feats)


def summarise(text: str) -> list[dict]:
    """Per-station summaries from the portal's periodOfRecord CSV."""
    by: dict = {}
    # each row's cells as text, or None where a row runs short; float() refuses a None below, and the row is passed over
    for r in cast(Iterator[Any], csv.DictReader(io.StringIO(text))):
        sid = r.get("MonitoringLocationIdentifier")
        if not sid:
            continue
        try:
            lat, lon = float(r.get("MonitoringLocationLatitude")), float(r.get("MonitoringLocationLongitude"))
        except (TypeError, ValueError):
            continue
        try:
            n = int(float(r.get("ResultCount") or 0))
        except ValueError:
            n = 0
        y = str(r.get("YearSummarized") or "").strip()
        s = by.setdefault(sid, {"id": sid, "org": r.get("OrganizationIdentifier"), "org_name": r.get("OrganizationFormalName"), "name": r.get("MonitoringLocationName"),
                                "type": r.get("ResolvedMonitoringLocationTypeName") or r.get("MonitoringLocationTypeName"), "lat": lat, "lon": lon, "huc8": r.get("HUCEightDigitCode"),
                                "results": 0, "years": set(), "types": {}, "last_submitted": None})
        s["results"] += n
        if y.isdigit():
            s["years"].add(int(y))
        t = r.get("CharacteristicType") or "unstated"
        ty = s["types"].setdefault(t, {"results": 0, "last_year": None, "names": set()})
        ty["results"] += n
        if y.isdigit():
            ty["last_year"] = max(ty["last_year"] or 0, int(y))
        if r.get("CharacteristicName"):
            ty["names"].add(r["CharacteristicName"])
        d = str(r.get("LastResultSubmittedDate") or "")[:10]
        if d and (s["last_submitted"] is None or d > s["last_submitted"]):
            s["last_submitted"] = d
    out = []
    for s in by.values():
        ys = sorted(s.pop("years"))
        s["first_year"], s["last_year"] = (ys[0], ys[-1]) if ys else (None, None)
        s["types"] = {k: {"results": v["results"], "last_year": v["last_year"], "characteristics": len(v["names"])} for k, v in sorted(s["types"].items(), key=lambda kv: -kv[1]["results"])}
        out.append(s)
    out.sort(key=lambda s: s["id"])
    return out


def fetch(limit=None, pause=PAUSE_S, only=None) -> int:
    os.makedirs(RAW, exist_ok=True)
    n = 0
    for fips, name in counties():
        if only and name not in only:
            continue
        path = os.path.join(RAW, f"{fips}.json")
        if os.path.exists(path):
            continue
        if limit is not None and n >= limit:
            break
        text = _get({"statecode": "US:48", "countycode": f"US:48:{fips[2:]}", "mimeType": "csv", "dataProfile": "periodOfRecord"})
        rows = text.count("\n")
        summ = summarise(text)
        rec = {"fips": fips, "county": name, "fetched": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "rows": rows, "stations": summ}
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(rec, fh, separators=(",", ":"))
        os.replace(path + ".tmp", path)
        n += 1
        print(f"  {name} ({fips}): {rows:,} summary rows, {len(summ)} stations, {sum(s['results'] for s in summ):,} results on record", flush=True)
        time.sleep(pause)
    return n


def build(out_path: str = OUT) -> dict:
    stations, fetched = [], {}
    for fn in sorted(os.listdir(RAW)) if os.path.exists(RAW) else []:
        if not fn.endswith(".json"):
            continue
        with open(os.path.join(RAW, fn), encoding="utf-8") as fh:
            rec = json.load(fh)
        fetched[rec["county"]] = rec["fetched"]
        for s in rec["stations"]:
            stations.append(dict(s, county=rec["county"]))
    stations.sort(key=lambda s: s["id"])
    orgs: dict = {}
    for s in stations:
        orgs[s["org"]] = orgs.get(s["org"], 0) + 1
    meta = {"version": VERSION, "built": _dt.date.today().isoformat(), "source": "Water Quality Portal (EPA/USGS/NWQMC) — summary/monitoringLocation, dataProfile periodOfRecord, per Texas county",
            "source_url": URL, "results_url": RESULTS_URL, "counties_fetched": len(fetched), "stations": len(stations), "results_on_record": sum(s["results"] for s in stations),
            "organisations": dict(sorted(orgs.items(), key=lambda kv: -kv[1])), "latest_submission": max((s["last_submitted"] or "" for s in stations), default=None) or None,
            "years": [min(s["first_year"] for s in stations if s["first_year"]), max(s["last_year"] for s in stations if s["last_year"])] if stations else None,
            "fetched": {"first": min(fetched.values()) if fetched else None, "last": max(fetched.values()) if fetched else None},
            "note": ("what has been sampled where and when, per station: result counts by characteristic type and years, the last submission date. Not a result, not a standard, "
                     "not a condition of the water today and never a parcel's water; results stay at the portal by station id. Read at render time by the water_quality_monitoring line through wqp.py.")}
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "stations": stations}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    print(f"→ {out_path}: {len(stations)} stations in {len(fetched)} counties, {meta['results_on_record']:,} results on record; organisations {list(meta['organisations'])[:5]}")
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--counties", help="comma-separated names")
    a = ap.parse_args(argv)
    if a.fetch:
        fetch(a.limit, only=set(a.counties.split(",")) if a.counties else None)
    if a.build:
        build()
    if not (a.fetch or a.build):
        ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""NOAA's Texas tide stations: relative sea level trends, extreme water levels and high tide flooding days
→ data/water/tide_stations.json.

WHAT IT IS. NOAA's Center for Operational Oceanographic Products and Services (CO-OPS) publishes, through its Derived
Product API, three records for its long-term water level stations:
- THE SEA LEVEL TREND. A linear trend in the station's monthly mean sea level over its record, in inches a decade with
  its 95% error. It is relative sea level: the land's own sinking or rising is in it. On the Texas coast the land sinks,
  so these are among the highest rates in the country (Eagle Point, in Galveston Bay, 4.8 in a decade).
- THE EXTREME WATER LEVELS. A generalized extreme value fit to the station's annual highest water levels, giving the
  level with a 50%, 10%, 2% and 1% chance of being reached in any year, each with a 90% interval, in feet above mean
  higher high water (MHHW). Beside it, the annual highs themselves. NOAA detrends the record to the station's datum
  epoch before fitting, so an old peak is stated as if it came at the epoch's sea level.
- THE HIGH TIDE FLOODING DAYS. How many days each calendar year the station's water reached NOAA's minor, moderate and
  major high tide flooding thresholds, with the share of the year the record covers.

Texas stations are those within a Texas county or 1 km of one. On 2026-11-07, 13 have a trend. 9 of those have an
extreme water level fit (Port Mansfield is listed without one), and 10 have a year of flooding days covered to 90%, 8 of
them for 2025: Sabine Pass's last such year is 2019 and Corpus Christi's 2021.

WHAT IT IS NOT. A station's record is the water at the station: the bay or the pass it stands in, not the parcel. A
trend is a past rate, not a projection, and an exceedance level is still water, without the waves that ride on it.
Neither compares any ground with the water. The sea level line and the flood zones line do that.

Source: https://api.tidesandcurrents.noaa.gov/dpapi/prod/webapi/ (sealvltrends, extremewaterlevels, htf_annual).
U.S. government work, public domain. Reads under netrule.py: a 403 or 407 stops the build, never retried.

Usage:
  python3 platform/bulk/build_tide_stations.py [--no-download]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_flood_map_changes import InTexas                        # noqa: E402  (county polygons, 1 km of shore)
from netrule import retry                                          # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "tide_stations.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "tides")
API = "https://api.tidesandcurrents.noaa.gov/dpapi/prod/webapi/"
UA = "Mozilla/5.0 (ACRE AI; tide stations)"
LEVELS = (0.5, 0.1, 0.02, 0.01)            # the annual chances kept from NOAA's exceedance table
FLOOD_YEAR_MIN_COMPLETE = 90.0             # a flooding year is said only when the record covers this share of it
PAUSE = 0.3


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read()
        length = resp.headers.get("Content-Length")
    if length is not None and len(body) != int(length):
        raise OSError(f"{len(body):,} of {int(length):,} bytes")
    return json.loads(body.decode("utf-8"))


def cached(name: str, path: str, params: dict, do_download: bool) -> dict | None:
    """The cached answer, else one read of API + path under the network rule; None when not cached and not reading."""
    p = os.path.join(RAW, name)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    if not do_download:
        return None
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    d = retry(lambda: _get(url), url)
    os.makedirs(RAW, exist_ok=True)
    with open(p + ".part", "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    os.replace(p + ".part", p)
    time.sleep(PAUSE)
    return d


def _month(s) -> str | None:
    """NOAA's '01/15/1904' → '1904-01'."""
    try:
        m, _d, y = str(s).split("/")
        return f"{int(y):04d}-{int(m):02d}"
    except ValueError:
        return None


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and v == v else None


def trend(s: dict) -> dict:
    if s.get("trendUnits") != "inches/decade":
        raise RuntimeError(f"{s.get('stationId')}: trend in {s.get('trendUnits')!r}, not inches a decade; nothing is written")
    out = {"in_per_decade": _num(s.get("trend")), "error_in": _num(s.get("trendError")),
           "from": _month(s.get("startDate")), "to": _month(s.get("endDate"))}
    note = s.get("annotation")
    if note and str(note).strip().lower() not in ("none", "null"):
        out["note"] = " ".join(str(note).split())          # NOAA's note on a record joined from two stations
    return out


def extremes(ewl: dict | None, exc: dict | None, ann: dict | None) -> dict | None:
    """The kept exceedance levels [chance, ft, low ft, high ft], the highest annual high and the years behind it."""
    rows = ((ewl or {}).get("ExtremeWaterLevels") or [])
    gev = ((exc or {}).get("GEV_HI") or {}).get("exceedanceLevels") or []
    if not rows or not gev:
        return None
    if str((exc or {}).get("units")).lower() != "feet" or str((exc or {}).get("datum")).upper() != "MHHW":
        raise RuntimeError(f"extreme levels in {(exc or {}).get('units')!r} above {(exc or {}).get('datum')!r}; nothing is written")
    by = {round(float(x["probability"]), 3): x for x in gev}
    levels = [[p, by[p]["level"], by[p].get("lower90CI"), by[p].get("upper90CI")] for p in LEVELS if p in by]
    if len(levels) != len(LEVELS):
        raise RuntimeError(f"{rows[0].get('stationId')}: NOAA's exceedance table lacks one of {LEVELS}; nothing is written")
    highs = [x for x in ((ann or {}).get("extremes") or []) if _num(x.get("value")) is not None]
    top = max(highs, key=lambda x: (x["value"], -x["year"])) if highs else None
    return {"epoch": rows[0].get("epoch"), "datum": "MHHW", "levels": levels, "years": len(highs),
            "highest": {"ft": top["value"], "year": top["year"]} if top else None}


def flood_days(htf: dict | None, this_year: int | None = None) -> dict | None:
    """The latest finished calendar year (before this_year, the read's) that NOAA's record covers to
    FLOOD_YEAR_MIN_COMPLETE%, with its minor, moderate and major high tide flooding days."""
    this_year = this_year or datetime.now(timezone.utc).year
    rows = [x for x in ((htf or {}).get("AnnualFloodCount") or [])
            if (_num(x.get("percent_completeness")) or 0) >= FLOOD_YEAR_MIN_COMPLETE and x.get("year") is not None
            and x["year"] < this_year]
    if not rows:
        return None
    r = max(rows, key=lambda x: x["year"])
    return {"year": r["year"], "minor": r.get("minCount"), "moderate": r.get("modCount"), "major": r.get("majCount"),
            "complete_pct": r.get("percent_completeness")}


def build(out_path: str = OUT, do_download: bool = True) -> dict:
    read = datetime.now(timezone.utc)
    t = cached("sealvltrends.json", "product/sealvltrends.json", {}, do_download) or {}
    in_tx = InTexas()
    tx = sorted((s for s in t.get("SeaLvlTrends") or [] if in_tx(s["latitude"], s["longitude"])), key=lambda s: s["stationId"])
    if not tx:
        raise RuntimeError("no Texas station in NOAA's trend list; nothing is written")
    stations = []
    for s in tx:
        sid = str(s["stationId"])
        ewl = cached(f"ewl_{sid}.json", "product/.json", {"name": "extremewaterlevels", "station": sid, "units": "english"}, do_download)
        exc = ann = None
        if (ewl or {}).get("ExtremeWaterLevels"):
            exc = cached(f"ewl_exc_{sid}.json", "product.json", {"name": "extremewaterlevels", "station": sid,
                                                                 "details": "exceedancelevels", "levelType": "high",
                                                                 "units": "english"}, do_download)
            ann = cached(f"ewl_ann_{sid}.json", "product.json", {"name": "extremewaterlevels", "station": sid,
                                                                 "extremeType": "annuals", "levelType": "high",
                                                                 "units": "english"}, do_download)
        htf = cached(f"htf_{sid}.json", "htf/htf_annual.json", {"station": sid}, do_download)
        rec = {"id": sid, "name": " ".join(str(s.get("stationName") or sid).split()), "lat": s["latitude"],
               "lon": s["longitude"], "trend": trend(s)}
        x = extremes(ewl, exc, ann)
        if x:
            rec["extremes"] = x
        f = flood_days(htf, read.year)
        if f:
            rec["flood_days"] = f
        stations.append(rec)
    meta = {"source": "NOAA CO-OPS Derived Product API: sea level trends, extreme water levels, high tide flooding days",
            "api": API, "retrieved": read.date().isoformat(), "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "stations": len(stations), "with_extremes": sum(1 for r in stations if r.get("extremes")),
            "with_flood_days": sum(1 for r in stations if r.get("flood_days")),
            "levels_kept": list(LEVELS),
            "note": "relative sea level at the station, the land's sinking included; extreme levels are still water above "
                    "MHHW from NOAA's detrended annual highs; a station's record is the water at the station, not at a parcel"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "stations": stations}, fh, indent=1)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['stations']} Texas tide stations ({m['with_extremes']} with extreme levels, {m['with_flood_days']} with "
          f"flooding days) → {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

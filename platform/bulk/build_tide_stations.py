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
- THE HIGH TIDE FLOODING PROJECTIONS. NOAA's decadal projections of those days under the same report's five scenarios:
  the average days a year each decade from the 2020s to the 2100s reach the station's minor, moderate and major
  thresholds, kept for the stations NOAA projects.
- THE SEA LEVEL RISE SCENARIOS. The 2022 Interagency Sea Level Rise Technical Report's five scenarios (Low,
  Intermediate-Low, Intermediate, Intermediate-High, High) of relative sea level at a tide gauge, in cm above the level
  of 2005 (the year NOAA's data start from, at zero), every decade from 2020 to 2150, each with NOAA's range. They are
  kept for the gauges and PSMSL sites on the Texas coast, not for the report's 1-degree grid, whose points interpolate.

Texas stations are those within a Texas county or 1 km of one. On 2026-11-07, 13 have a trend. 9 of those have an
extreme water level fit (Port Mansfield is listed without one), and 10 have a year of flooding days covered to 90%, 8 of
them for 2025: Sabine Pass's last such year is 2019 and Corpus Christi's 2021. NOAA projects sea level at 9 sites on the
Texas coast: 5 of the 13 (Sabine Pass, Galveston Pier 21, Rockport, Corpus Christi and Port Isabel), two closed gauges
(Galveston's Pleasure Pier and Freeport) and two PSMSL sites (Port Mansfield and Padre Island). It projects high tide
flooding days at 6 of the 13: Morgans Point, Eagle Point, Galveston Pier 21, Rockport, Corpus Christi and Port Isabel.

WHAT IT IS NOT. A station's record is the water at the station: the bay or the pass it stands in, not the parcel. A
trend is a past rate, not a projection, and an exceedance level is still water, without the waves that ride on it. A
scenario is a possible future the report sets out, not a forecast. None of them compares any ground with the water. The
sea level line and the flood zones line do that.

Source: https://api.tidesandcurrents.noaa.gov/dpapi/prod/webapi/ (sealvltrends, extremewaterlevels, htf_annual,
htf_projection_decadal, slr_projections).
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
MDAPI = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/"     # station metadata: a closed gauge's name
UA = "Mozilla/5.0 (ACRE AI; tide stations)"
LEVELS = (0.5, 0.1, 0.02, 0.01)            # the annual chances kept from NOAA's exceedance table
FLOOD_YEAR_MIN_COMPLETE = 90.0             # a flooding year is said only when the record covers this share of it
SCENARIOS = ("Low", "Intermediate-Low", "Intermediate", "Intermediate-High", "High")
PROJECTION_REPORT = 2022                   # the Interagency Sea Level Rise Technical Report the projections come from
PROJECTION_BOX = {"min_lat": 25.5, "max_lat": 30.5, "min_lon": -98.0, "max_lon": -93.4}   # the Texas coast, and a margin
HTF_THRESHOLDS = ("minor", "moderate", "major")
HTF_KEYS = ("low", "intLow", "intermediate", "intHigh", "high")        # NOAA's keys for SCENARIOS, in the same order
PAUSE = 0.3


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        body = resp.read()
        length = resp.headers.get("Content-Length")
    if length is not None and len(body) != int(length):
        raise OSError(f"{len(body):,} of {int(length):,} bytes")
    return json.loads(body.decode("utf-8"))


def cached(name: str, path: str, params: dict, do_download: bool, base: str = API) -> dict | None:
    """The cached answer, else one read of base + path under the network rule; None when not cached and not reading."""
    p = os.path.join(RAW, name)
    if os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    if not do_download:
        return None
    url = base + path + ("?" + urllib.parse.urlencode(params) if params else "")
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


def _site_name(r: dict, names: dict) -> str:
    """Our name for a gauge we keep a trend for; a gauge's name in NOAA's metadata, with its id; else NOAA's label for a
    PSMSL site in title case, with its PSMSL id."""
    sid = r.get("stationId")
    if sid and sid in names:
        return names[sid]
    words = str(r.get("stationName") or "").replace("_", " ").split()
    base = " ".join(w if w in ("I", "II", "III") else w.capitalize() for w in words)
    return f"{names.get('md:' + str(sid)) or base} ({sid})" if sid else f"{base} (PSMSL {r.get('psmslId')})"


def projection_sites(p: dict | None, names: dict | None = None, in_tx=None) -> list[dict]:
    """NOAA's scenarios at the gauges and PSMSL sites of the answer (not its 1-degree grid): [{"name", "station", "psmsl",
    "lat", "lon", "baseline", "scenarios": {scenario: [[year, cm, low cm, high cm], ...]}}], north to south."""
    rows = (p or {}).get("SlrProjections") or []
    if not rows:
        return []
    if (p or {}).get("totalPages") not in (None, 1) or (p or {}).get("count") != len(rows):
        raise RuntimeError(f"NOAA's projections answered {len(rows):,} rows of the {(p or {}).get('count')} it counts, on "
                           f"page 1 of {(p or {}).get('totalPages')}; nothing is written")
    by: dict = {}
    for r in rows:
        if str(r.get("stationName") or "").startswith("grid_"):
            continue
        if r.get("units") != "cm" or r.get("reportYear") != PROJECTION_REPORT:
            raise RuntimeError(f"{r.get('stationName')}: projections in {r.get('units')!r} from report {r.get('reportYear')}, "
                               f"not cm from {PROJECTION_REPORT}; nothing is written")
        k = (r.get("stationId"), r.get("psmslId"))
        site = by.setdefault(k, {"name": _site_name(r, names or {}), "station": r.get("stationId"), "psmsl": r.get("psmslId"),
                                 "lat": r["latitude"], "lon": r["longitude"], "scenarios": {}})
        site["scenarios"].setdefault(r["scenario"], []).append(
            [r["projectionYear"], _num(r.get("projectionRsl")), _num(r.get("projectionCiLow")), _num(r.get("projectionCiHigh"))])
    out = []
    for site in by.values():
        sc = site["scenarios"]
        if set(sc) != set(SCENARIOS):
            raise RuntimeError(f"{site['name']}: scenarios {sorted(sc)}, not the report's five; nothing is written")
        for v in sc.values():
            v.sort()
        years = {tuple(y[0] for y in v) for v in sc.values()}
        first = [v[0] for v in sc.values()]
        if len(years) != 1 or any(f[1:] != [0, 0, 0] for f in first) or not {2050, 2100} <= set(next(iter(years))):
            raise RuntimeError(f"{site['name']}: the scenarios do not share their years, start at zero, or reach 2050 and "
                               "2100; nothing is written")
        site["baseline"] = first[0][0]
        site["scenarios"] = {k: sc[k] for k in SCENARIOS}
        if in_tx is None or in_tx(site["lat"], site["lon"]):
            out.append(site)
    return sorted(out, key=lambda x: (-x["lat"], x["lon"]))


def flood_projections(p: dict | None, ids: set) -> dict:
    """{station id: {"source", "minor": [[decade, days under each of SCENARIOS], ...], "moderate": ..., "major": ...}} for
    the stations in ids, from NOAA's decadal high tide flooding projections (one answer for every station it projects)."""
    blocks = (p or {}).get("DecadalProjection") or []
    if not blocks:
        return {}
    block = blocks[0]
    total = sum(len(block.get(t) or []) for t in HTF_THRESHOLDS)
    if len(blocks) != 1 or set(block) != set(HTF_THRESHOLDS) or (p or {}).get("count") != total:
        raise RuntimeError(f"NOAA's flooding projections: {len(blocks)} blocks with {sorted(block)}, {total:,} rows of the "
                           f"{(p or {}).get('count')} it counts; nothing is written")
    out: dict = {}
    for t in HTF_THRESHOLDS:
        for r in block[t]:
            sid = str(r.get("stnId"))
            if sid not in ids:
                continue
            days = [r.get(k) for k in HTF_KEYS]
            if not all(isinstance(v, int) and 0 <= v <= 366 for v in days) or not isinstance(r.get("decade"), int):
                raise RuntimeError(f"{sid} {t} {r.get('decade')}: {days} are not days in a year; nothing is written")
            st = out.setdefault(sid, {"sources": set()})
            st["sources"].add(str(r.get("source") or ""))
            st.setdefault(t, []).append([r["decade"], *days])
    for sid, st in out.items():
        sources = st.pop("sources")
        if len(sources) != 1 or set(st) != set(HTF_THRESHOLDS):
            raise RuntimeError(f"{sid}: projections from {sorted(sources)} at {sorted(st)}; nothing is written")
        st["source"] = sources.pop()
        for t in HTF_THRESHOLDS:
            st[t].sort()
        decades = {tuple(x[0] for x in st[t]) for t in HTF_THRESHOLDS}
        if len(decades) != 1 or not {2030, 2050} <= set(next(iter(decades))):
            raise RuntimeError(f"{sid}: the thresholds do not share their decades, or miss the 2030s or 2050s; nothing is written")
    return out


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
    htfp = cached("htf_projection_decadal.json", "htf/htf_projection_decadal.json", {}, do_download)
    fp = flood_projections(htfp, {r["id"] for r in stations})
    for rec in stations:
        if rec["id"] in fp:
            rec["flood_projection"] = fp[rec["id"]]
    proj = cached("slr_projections_tx.json", "product/slr_projections.json", PROJECTION_BOX, do_download)
    names = {r["id"]: r["name"] for r in stations}
    for sid in sorted({str(r["stationId"]) for r in (proj or {}).get("SlrProjections") or [] if r.get("stationId")} - set(names)):
        md = cached(f"md_{sid}.json", f"stations/{sid}.json", {}, do_download, base=MDAPI) or {}
        nm = " ".join(str(((md.get("stations") or [{}])[0]).get("name") or "").split())
        if nm:
            names["md:" + sid] = nm
    sites = projection_sites(proj, names, in_tx)
    meta = {"source": "NOAA CO-OPS Derived Product API: sea level trends, extreme water levels, high tide flooding days, "
                      "sea level rise scenarios",
            "api": API, "retrieved": read.date().isoformat(), "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "stations": len(stations), "with_extremes": sum(1 for r in stations if r.get("extremes")),
            "with_flood_days": sum(1 for r in stations if r.get("flood_days")),
            "with_flood_projections": len(fp),
            "projection_sites": len(sites),
            "projections": (f"the {PROJECTION_REPORT} Interagency Sea Level Rise Technical Report's five scenarios of relative "
                            "sea level at each site, cm above its level of the first year (2005), with NOAA's range; gauges "
                            "and PSMSL sites only, not the report's 1-degree grid"),
            "levels_kept": list(LEVELS),
            "note": "relative sea level at the station, the land's sinking included; extreme levels are still water above "
                    "MHHW from NOAA's detrended annual highs; a station's record is the water at the station, not at a parcel"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "stations": stations, "projection_sites": sites}, fh, indent=1)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{m['stations']} Texas tide stations ({m['with_extremes']} with extreme levels, {m['with_flood_days']} with "
          f"flooding days, {m['with_flood_projections']} with projected ones), {m['projection_sites']} sites with sea level rise "
          f"scenarios → {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

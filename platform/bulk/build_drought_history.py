#!/usr/bin/env python3
"""US Drought Monitor, the whole record → data/water/drought_history.json:
how much of the last quarter-century each Texas county has spent in drought.

WHY THIS EXISTS BESIDE drought.json. That store keeps the latest map and the
twelve before it, which answers "is this county in drought now and is it
deepening". It cannot answer the question a buyer actually has about a tract
they intend to hold for twenty years: how often is it dry here, and how bad
does it get. The Drought Monitor has published a map every week since 2000 and
that record was being thrown away a quarter at a time.

THE RULE IS THE ONE drought.json ALREADY USES, deliberately. A county counts as
being at a level on a given week when that level or worse covers AT LEAST HALF
the county's area, read off the service's cumulative statistics. Using a
different rule here would make the history and the current status two
incomparable numbers on the same page.

WHAT THE DROUGHT MONITOR IS. A weekly expert assessment that synthesizes
precipitation, soil moisture, streamflow, reservoir and impact indicators into
one category. It is not an instrument reading, it is not a forecast, and it is
not a measurement at any parcel — it is a judgement about a county-sized area
on a date, and the line says so.

THE CAVEAT THAT MATTERS MOST IN TEXAS. This record BEGINS IN 2000. Texas water
planning is built on the drought of record, which for most of the state is the
1950s, and no 1950s week appears here. A county whose worst week in this store
is 2011 has not had its worst drought characterised; it has had its worst
drought SINCE 2000 characterised. The store says that in its own metadata and
every rendered clause repeats it.

AND A SHARE OF PAST WEEKS IS NOT A PROBABILITY. "23% of weeks at severe drought
or worse" is exposure over a fixed past period, not the chance of drought next
year, and nothing here is a climate projection.

Source (same service as build_drought.py):
  https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent
    ?aoi=TX&startdate=M/D/YYYY&enddate=M/D/YYYY&statisticsType=1

Usage:
  python3 platform/bulk/build_drought_history.py [--no-download] [--from YEAR]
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
import urllib.request

VERSION = "drought-history-1"
UA = "Mozilla/5.0 (ACRE AI; drought history)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "drought_history.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "usdm_history")
API = ("https://usdmdataservices.unl.edu/api/CountyStatistics/GetDroughtSeverityStatisticsByAreaPercent"
       "?aoi=TX&startdate={start}&enddate={end}&statisticsType=1")
FIRST_YEAR = 2000          # the Drought Monitor's own first full year
LEVELS = ("D0", "D1", "D2", "D3", "D4")
NAMES = {"D0": "abnormally dry", "D1": "moderate drought", "D2": "severe drought",
         "D3": "extreme drought", "D4": "exceptional drought"}
HALF = 50.0                # "at this level" means this level or worse over at least half the county
RECENT_Y = 10              # the second window, for comparison against the whole record


def _get(url: str, tries: int = 4) -> str:
    delay = 2.0
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as resp:
                return resp.read().decode("utf-8", "replace")
        except (OSError, ValueError):
            if attempt == tries - 1:
                raise
            time.sleep(delay)
            delay *= 2
    return ""


def year_csv(year: int, do_download: bool) -> str:
    """One calendar year of weekly county statistics, cached so a rerun resumes."""
    os.makedirs(RAW_DIR, exist_ok=True)
    path = os.path.join(RAW_DIR, f"tx_cumulative_{year}.csv")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    if not do_download:
        return ""
    text = _get(API.format(start=f"1/1/{year}", end=f"12/31/{year}"))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    return text


def worst_level(row: dict) -> str | None:
    """The deepest category covering at least half the county on this map, or
    None. Read off the CUMULATIVE statistics, so D2 means D2 or worse."""
    out = None
    for lv in LEVELS:
        try:
            if float(row.get(lv) or 0) >= HALF:
                out = lv
        except ValueError:
            continue
    return out


def _run_summary(weeks: list[tuple[str, str | None]], floor: str) -> dict | None:
    """The longest unbroken run of weeks at `floor` or worse, with its dates."""
    want = LEVELS[LEVELS.index(floor):]
    best, cur = None, None
    for date, lv in weeks:
        if lv in want:
            cur = cur or {"from": date, "to": date, "weeks": 0}
            cur["to"], cur["weeks"] = date, cur["weeks"] + 1
        else:
            if cur and (best is None or cur["weeks"] > best["weeks"]):
                best = cur
            cur = None
    if cur and (best is None or cur["weeks"] > best["weeks"]):
        best = cur
    return best


def _shares(weeks: list[tuple[str, str | None]]) -> dict:
    n = len(weeks)
    at = {lv: 0 for lv in LEVELS}
    for _, lv in weeks:
        if lv is None:
            continue
        for cand in LEVELS[:LEVELS.index(lv) + 1]:
            at[cand] += 1
    return {"weeks": n,
            "weeks_at_or_worse": at,
            "share_at_or_worse": {lv: (round(at[lv] / n, 4) if n else None) for lv in LEVELS}}


def build(out_path: str = OUT_PATH, do_download: bool = True, first_year: int = FIRST_YEAR) -> dict:
    today = _dt.date.today()
    by_fips: dict[str, dict] = {}
    years_read = []
    for year in range(first_year, today.year + 1):
        text = year_csv(year, do_download)
        if not text.strip():
            continue
        rdr = csv.DictReader(io.StringIO(text))
        got = 0
        for row in rdr:
            fips = (row.get("FIPS") or "").strip()
            date = (row.get("MapDate") or "").strip()
            if not fips or not date:
                continue
            rec = by_fips.setdefault(fips, {"county": (row.get("County") or "").replace(" County", "").strip(),
                                            "weeks": {}})
            rec["weeks"][date] = worst_level(row)
            got += 1
        if got:
            years_read.append(year)

    counties: dict[str, dict] = {}
    cut = str(today.year - RECENT_Y) + "0000"
    for fips, rec in by_fips.items():
        weeks = sorted(rec["weeks"].items())
        if not weeks:
            continue
        full = _shares(weeks)
        recent = _shares([w for w in weeks if w[0] >= cut])
        deepest, deepest_date = None, None
        for date, lv in weeks:
            if lv and (deepest is None or LEVELS.index(lv) > LEVELS.index(deepest)):
                deepest, deepest_date = lv, date
        counties[fips] = {
            "county": rec["county"],
            "first_map": weeks[0][0], "last_map": weeks[-1][0],
            "full": full,
            f"last_{RECENT_Y}_years": recent,
            "worst_level": deepest,
            "worst_level_name": NAMES.get(deepest) if deepest else None,
            "worst_level_first_reached": deepest_date,
            "longest_run_D2_plus": _run_summary(weeks, "D2"),
            "longest_run_D3_plus": _run_summary(weeks, "D3"),
        }

    doc = {
        "meta": {
            "version": VERSION,
            "built": today.isoformat(),
            "source": API,
            "statistics_type": "1 (cumulative: the share of the county at a level OR WORSE)",
            "years_read": years_read,
            "counties": len(counties),
            "weeks_per_county": (max((c["full"]["weeks"] for c in counties.values()), default=0)),
            "the_rule": (f"a county counts as being at a level on a week when that level or worse covers at least "
                         f"{HALF:.0f}% of its area. This is the same rule drought.json uses for the current status, "
                         f"on purpose: a different one here would make the history and the current reading two "
                         f"incomparable numbers on one page."),
            "levels": NAMES,
            "THE_RECORD_BEGINS_IN_2000": (
                "The Drought Monitor's first maps are from 2000, so nothing here reaches the 1950s drought of "
                "record that Texas water planning is actually built on. A county whose worst week in this store is "
                "2011 has had its worst drought SINCE 2000 characterised, not its worst drought."),
            "what_the_drought_monitor_is": (
                "a weekly expert assessment synthesising precipitation, soil moisture, streamflow, reservoir and "
                "impact indicators into one category for an area. It is not an instrument reading, not a forecast, "
                "and not a measurement at any parcel."),
            "a_share_of_past_weeks_is_not_a_probability": (
                "the shares here are exposure over a fixed past period, not the chance of drought in any future "
                "year, and nothing in this store is a climate projection."),
            "recent_window_years": RECENT_Y,
            "comparing_the_two_windows_is_not_a_trend_test": (
                f"the last {RECENT_Y} years are reported beside the whole record so a reader can see the difference, "
                f"but two shares are not a trend and no significance is claimed for the gap between them."),
        },
        "counties": {k: counties[k] for k in sorted(counties)},
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    os.replace(out_path + ".tmp", out_path)
    return doc["meta"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--from", dest="first", type=int, default=FIRST_YEAR)
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, first_year=a.first)
    if not m["counties"]:
        print("no county statistics read", file=sys.stderr)
        return 2
    print(f"{m['counties']} counties, {m['weeks_per_county']} weekly maps each, "
          f"{m['years_read'][0]}-{m['years_read'][-1]} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

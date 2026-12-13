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

THE FETCH KEEPS THE NETWORK RULE, AND A YEAR IS HELD TO ITS OWN SHAPE (2026-12-12). Each year is one request under
netrule.get: a reset, a timeout, a rate limit or a server error is tried again, three times at most, and a 403 or 407
never. Until that day every failure was tried four times, a refusal among them. The service states no length, so an
answer that ends early and cleanly would read as whole: each year's answer is held to what a year of weekly maps is
(held(), below), and one that is cut or uneven stops the build with nothing written. A year's file is kept and read
again only once its last map falls in the year's last week; a year in progress is asked for again, where any file
found used to be read as the year.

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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402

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


COUNTIES = 254             # every weekly map names each Texas county once
LAST_WEEK = "1225"         # a year whose newest map is dated on or after December 25 is whole: the maps are weekly
FIRST_WEEK = "0107"        # and its oldest is dated January 7 or before (the map in force on January 1)
LATE_DAYS = 14             # a year in progress: its newest map is no older than this


def _get(url: str) -> str:
    """One year's body under the network rule (netrule.get): a refused connection is tried again, a 403 or 407 never."""
    return netrule.get(url, "the Drought Monitor's county statistics", headers={"User-Agent": UA},
                       timeout=180).decode("utf-8", "replace")


def maps(text: str) -> dict[str, int]:
    """{map date (YYYYMMDD): the counties it names} in one answer."""
    out: dict[str, int] = {}
    for row in csv.DictReader(io.StringIO(text)):
        date = (row.get("MapDate") or "").strip()
        if date and (row.get("FIPS") or "").strip():
            out[date] = out.get(date, 0) + 1
    return out


def whole(text: str, year: int) -> bool:
    """True where the answer's newest map falls in the year's last week: the year has ended in it."""
    got = maps(text)
    return bool(got) and max(got) >= f"{year}{LAST_WEEK}"


def held(text: str, year: int, today: _dt.date) -> None:
    """Hold one year's answer to what a year of weekly maps is; RuntimeError names the first thing that fails.

    The service sends no Content-Length, so a stream it ends early and cleanly raises nothing. Its rows come a county
    at a time, newest map first, so an answer cut short loses counties from some maps or all of them: every map must
    name each of the 254 counties once, the maps must be a week apart with none missing, the oldest must be the one in
    force on January 1, and the newest must reach the year's last week, or within two weeks of today in a year still
    running."""
    got = maps(text)
    if not got:
        raise RuntimeError(f"{year}: the service answered no county statistics")
    uneven = sorted(d for d, n in got.items() if n != COUNTIES)
    if uneven:
        raise RuntimeError(f"{year}: the map of {uneven[0]} names {got[uneven[0]]} counties, not {COUNTIES} "
                           f"({len(uneven)} of {len(got)} maps do): the answer is cut or changed")
    days = [_dt.date(int(d[:4]), int(d[4:6]), int(d[6:8])) for d in sorted(got)]
    gap = next((b for a, b in zip(days, days[1:]) if (b - a).days != 7), None)
    if gap is not None:
        raise RuntimeError(f"{year}: the maps are not a week apart at {gap.isoformat()}: one is missing or added")
    if days[0] > _dt.date(year, int(FIRST_WEEK[:2]), int(FIRST_WEEK[2:])):
        raise RuntimeError(f"{year}: the oldest map is {days[0].isoformat()}, after the year's first week")
    if year < today.year:
        if days[-1] < _dt.date(year, int(LAST_WEEK[:2]), int(LAST_WEEK[2:])):
            raise RuntimeError(f"{year}: the newest map is {days[-1].isoformat()}, short of the year's last week")
    elif (today - days[-1]).days > LATE_DAYS:
        raise RuntimeError(f"{year}: the newest map is {days[-1].isoformat()}, more than {LATE_DAYS} days before "
                           f"{today.isoformat()}")


def year_csv(year: int, do_download: bool, today: _dt.date | None = None) -> str:
    """One calendar year of weekly county statistics. A year's file is kept, and read again in place of a request, once
    it is whole (whole()). A year in progress, or a file written before its year ended, is asked for again. With no
    download, whatever file is there is read as it is."""
    os.makedirs(RAW_DIR, exist_ok=True)
    path = os.path.join(RAW_DIR, f"tx_cumulative_{year}.csv")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        if not do_download or whole(text, year):
            return text
    if not do_download:
        return ""
    text = _get(API.format(start=f"1/1/{year}", end=f"12/31/{year}"))
    held(text, year, today or _dt.date.today())
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)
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
        text = year_csv(year, do_download, today)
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

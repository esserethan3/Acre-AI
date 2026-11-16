#!/usr/bin/env python3
"""The Edwards Aquifer Authority's OWN monitoring wells — 68 sites and their
daily high water elevations back to 1932 — from the Authority's own data
portal → data/water/eaa_wells.json

    python3 platform/bulk/build_eaa_wells.py [--only J17WL] [--cache DIR]

The Authority's website (edwardsaquifer.org) links its data portal,
data.edwardsaquifer.org, whose Groundwater page lists every monitoring well
the Authority reads (68 sites, 61 active, in Bexar, Comal, Uvalde, Medina,
Hays and Atascosa) and whose per-site page embeds, in the page itself, the
site's whole DAILY HIGH WATER ELEVATION record ("DHE", feet above mean sea
level, with the depth from land surface beside it and a status on every
day: Approved, Imputed, Provisional, Questionable, Estimated) together with a
table of the site's sensors and their periods of record. The 15-minute
depth-to-water and elevation sensors ("DTW", "WLE", from 2013 at the index
wells) are counted from that table and not carried: the daily high is the
Authority's own summary of them, and the record before 2013 exists only as
daily highs.

WHAT IS CARRIED. Per site: the Authority's public site code (and, for the
two index wells only, the name its rules use: J-17, J-27), county, basin, aquifer zone, aquifer, position, land elevation, well
depth, status, TWDB's state well number and the USGS site number where the
portal prints them; the sensors with their periods of record and counts;
and the daily-high record folded to YEAR rows — days read, the year's lowest,
median and highest daily-high elevation and the matching depths, the status
mix — with the record's own extremes (the highest and lowest daily high and
their dates), the latest day and its status. Every site's days are counted
against the sensor table's own count for the site (see COUNTS).

THE INDEX WELLS. J-17 (San Antonio Pool) and J-27 (Uvalde Pool) are the
wells the Authority's critical-period rules name: a stage is declared when
the 10-day average at the index well (or a spring's flow) falls below the
stage's level. The stage table is carried from data/water/eaa_program.json
beside those two sites so the reader can put the latest reading against the
triggers — and say, as the rule does, that a stage follows 10-day averages
and springflow, never one day's reading.

WHAT IT IS NOT. A daily high is the Authority's reading at that well on that
day, PROVISIONAL unless the status says Approved (the portal's own words:
"ALL DATA ARE PROVISIONAL UNLESS OTHERWISE STATED"); an Imputed day is the
Authority's fill, not a measurement. None of it is the water table under any
parcel, a yield, a permit or a supply; the Authority's permitted pool is
closed (eaaprogram.py) and a level at J-17 says nothing about what a tract
may obtain.

RETENTION. The portal names some sites after the private owner of the well
("<name> - Owner"), so site NAMES are dropped at the row for every site but
the two index wells, whose names (J-17, J-27) the Authority's rules use; the
Authority's site CODE is kept as its public key. The portal's per-site
comment field (measuring-point notes, building and yard descriptions), the
"entity" field, the Authority's GIS id (eagisid) and the TWDB report link
are dropped. The write is atomic; a refresh of one site keeps the others.

COUNTS. Each site's daily rows are counted against the portal's own sensor
table; a few sites' pages carry a handful fewer days than the table counts,
which the row records, and a site is refused where the page carries more
than the table or falls short by over one percent.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import sys
import time
import urllib.error
from collections import Counter
from statistics import median

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule  # noqa: E402
import robotsrule  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT = os.path.join(ROOT, "data", "water", "eaa_wells.json")
PROGRAM = os.path.join(ROOT, "data", "water", "eaa_program.json")
PORTAL = "https://data.edwardsaquifer.org"
LIST_URL = f"{PORTAL}/GroundWater"
DETAIL_URL = f"{PORTAL}/GroundWater/Details/{{id}}"
UA = "AcreAI water programme (public data read; contact via repository)"
# BOTH RULES, FROM 2026-11-16. The portal's robots.txt is asked first, once a run (robotsrule.py), and a page it does
# not allow is not requested; its Crawl-delay, or a pause of PAUSE_S where it states none, is kept between pages. The
# fetch itself is the network rule's (netrule.py): a reset, a timeout, a rate limit or a server error tried again three
# times at most, a 403 or 407 never tried again. Until that day this builder asked no robots.txt and tried every
# failure, a refusal among them, five times.
ROBOT_NAMES = (UA, "Python-urllib")
PAUSE_S = 1.0
_RULE: "robotsrule.Robots | None" = None
PUBLISHER = "the Edwards Aquifer Authority itself, from its own data portal (data.edwardsaquifer.org, linked from edwardsaquifer.org)"
DROP = ["comments", "entity", "eagisid", "twdbLink", "siteName (except the two index wells)"]
NAMED = {"J17WL", "J27WL"}  # the names the Authority's rules use; every other site's name is dropped (see RETENTION)
STATUS_KEYS = {"Approved": "approved", "Imputed": "imputed", "Provisional": "provisional", "Questionable": "questionable", "Estimated": "estimated", "Calculated": "calculated"}


def _robots_txt(origin: str) -> tuple[int, str]:
    """(status, text) of a host's robots.txt, asked once a run under the network rule; status 0 where none came."""
    try:
        body = netrule.get(origin + "/robots.txt", "a robots.txt", headers={"User-Agent": UA}, timeout=60)
        return 200, body.decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        c = e.__cause__
        return (c.code if isinstance(c, urllib.error.HTTPError) else 0), ""


def _rule() -> "robotsrule.Robots":
    global _RULE
    if _RULE is None:
        _RULE = robotsrule.Robots(_robots_txt, ROBOT_NAMES)
    return _RULE


def _text(url: str) -> str:
    """One portal page under both rules; a page the rule bars, or any failure, ends the run naming the address."""
    rb = _rule()
    if not rb.allows(url):
        raise SystemExit(f"{url}: not fetched: {rb.why_not(url)}")
    time.sleep(rb.wait(url, PAUSE_S))
    try:
        return netrule.get(url, url, headers={"User-Agent": UA}, timeout=300).decode("utf-8", "replace")
    except Exception as e:                                # noqa: BLE001
        raise SystemExit(f"{url}: {e}") from e


def _page(url: str, cache: str | None, name: str) -> str:
    if cache:
        p = os.path.join(cache, name)
        if os.path.exists(p) and os.path.getsize(p) > 0:
            with open(p, encoding="utf-8") as fh:
                return fh.read()
    t = _text(url)
    if cache:
        os.makedirs(cache, exist_ok=True)
        with open(os.path.join(cache, name), "w", encoding="utf-8") as fh:
            fh.write(t)
    return t


def embedded(html: str, name: str) -> list[dict]:
    """The JSON array the page assigns to `var <name> = [...];`."""
    m = re.search(r"var %s = (\[.*?\]);\s*\n" % re.escape(name), html, re.S)
    if not m:
        raise SystemExit(f"{name}: not on the page")
    return json.loads(m.group(1))


def sites(cache: str | None) -> list[dict]:
    return embedded(_page(LIST_URL, cache, "GroundWater.html"), "allWellsLocationsJSON")


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def fold(days: list[dict]) -> tuple[list[dict], dict]:
    """Year rows from the daily-high record, plus the record's own extremes."""
    by_year: dict[int, list[dict]] = {}
    for d in days:
        el, dp = _num(d.get("waterLevelElevation")), _num(d.get("depthFromLsd"))
        date = (d.get("dailyHighDate") or "")[:10]
        if el is None or len(date) != 10:
            continue
        by_year.setdefault(int(date[:4]), []).append({"date": date, "el": el, "dp": dp, "st": d.get("measStatusDesc") or "not stated"})
    years = []
    for y in sorted(by_year):
        rows = by_year[y] = sorted(by_year[y], key=lambda r: r["date"])  # the page lists some sites newest first
        els = [r["el"] for r in rows]
        dps = [r["dp"] for r in rows if r["dp"] is not None]
        st = Counter(r["st"] for r in rows)
        years.append({"year": y, "days": len(rows), "first": rows[0]["date"], "last": rows[-1]["date"],
                      "low_ft_msl": min(els), "median_ft_msl": round(median(els), 2), "high_ft_msl": max(els),
                      "depth_shallowest_ft": min(dps) if dps else None, "depth_median_ft": round(median(dps), 2) if dps else None, "depth_deepest_ft": max(dps) if dps else None,
                      "status": {STATUS_KEYS.get(k, k.lower()): n for k, n in sorted(st.items())}})
    allrows = [r for y in sorted(by_year) for r in by_year[y]]
    if not allrows:
        return years, {}
    hi = max(allrows, key=lambda r: r["el"])
    lo = min(allrows, key=lambda r: r["el"])
    last = max(allrows, key=lambda r: r["date"])
    return years, {"days_read": len(allrows), "first": allrows[0]["date"], "last": last["date"],
                   "highest": {"ft_msl": hi["el"], "date": hi["date"]}, "lowest": {"ft_msl": lo["el"], "date": lo["date"]},
                   "latest": {"date": last["date"], "ft_msl": last["el"], "depth_ft": last["dp"], "status": last["st"].lower()},
                   "status": {STATUS_KEYS.get(k, k.lower()): n for k, n in sorted(Counter(r["st"] for r in allrows).items())}}


def read_site(s: dict, cache: str | None) -> dict:
    html = _page(DETAIL_URL.format(id=s["siteInfoId"]), cache, f"{s['siteInfoId']}.html")
    days = embedded(html, "wellAllDailyHighElevationJSON")
    stats = embedded(html, "wellSensorStatsJSON")
    sensors = {}
    for st in stats:
        sensors[st["sensorName"]] = {"what": st.get("sensorDesc"), "unit": st.get("unitsDesc"), "first": (st.get("mn") or "")[:10] or None,
                                     "last": (st.get("mx") or "")[:10] or None, "readings": st.get("nm")}
    years, record = fold(days)
    dhe = sensors.get("DHE") or {}
    if not dhe and days:
        raise SystemExit(f"{s['siteId']}: daily highs on the page but no DHE sensor in the table — refused")
    counted = int(dhe.get("readings") or 0) if dhe else 0
    check: dict[str, object] = {"sensor_table_daily_highs": counted, "page_rows": len(days)}
    if dhe and counted != len(days):
        # the portal's sensor table and the page's embedded series disagree by a few days at some sites; the
        # shortfall is recorded on the row, and a site is refused only where the page carries MORE than the
        # table counts or falls short by over one percent
        if len(days) > counted or (counted and (counted - len(days)) / counted > 0.01):
            raise SystemExit(f"{s['siteId']}: the sensor table counts {counted} daily highs, the page carries {len(days)} — refused")
        check["discrepancy"] = f"the page carries {counted - len(days)} fewer days than the sensor table counts"
    row = {"site": s["siteId"], "name": s.get("siteName") if s["siteId"] in NAMED else None, "status": s.get("siteStatus"), "county": s.get("county"), "basin": s.get("basin"),
           "aquifer_zone": s.get("aquiferZone"), "aquifer": s.get("aquifer"), "lat": _num(s.get("latitude")), "lon": _num(s.get("longitude")),
           "land_elevation_ft": _num(s.get("landElevation")), "well_depth_ft": _num(s.get("wellDepth")),
           "state_well_number": (s.get("stateWellNumber") or "").strip() or None, "usgs_site": (s.get("usgssiteNo") or "").strip() or None,
           "sensors": sensors, "count_check": check, "daily_high_record": record, "years": years}
    return row


def index_wells() -> dict:
    """{site code: {pool, stages: [...]}} from the Authority's own critical-period table (eaa_program.json)."""
    if not os.path.exists(PROGRAM):
        return {}
    with open(PROGRAM, encoding="utf-8") as fh:
        p = json.load(fh)
    cp = (p.get("critical_period") or {})
    pools, names = cp.get("pools") or {}, cp.get("index_wells") or {}
    out = {}
    for pool, well in names.items():
        code = well.replace("-", "").upper() + "WL"
        stages = []
        for st in pools.get(pool) or []:
            lvl = st.get("index_well_ft_msl_below")
            lvl_n = _num((lvl or "").replace("<", "").strip()) if lvl else None
            stages.append({"stage": st.get("stage"), "index_well_below_ft_msl": lvl_n, "withdrawal_reduction": st.get("withdrawal_reduction"),
                           "comal_springs_cfs_below": st.get("comal_springs_cfs_below"), "san_marcos_springs_cfs_below": st.get("san_marcos_springs_cfs_below")})
        out[code] = {"pool": pool.title(), "index_well": well, "stages": stages,
                     "how_a_stage_is_declared": "the Authority declares a stage from 10-day averages at the index well and the springs (a stage tightens when any one trigger's 10-day average falls below its level and loosens only when all are back above), never from one day's reading",
                     "source": "data/water/eaa_program.json (the Authority's rules, read_eaa_program.py)"}
    return out


def _load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh) or {}


def build(only: str | None = None, cache: str | None = None) -> dict:
    listed = sites(cache)
    prev = _load(OUT) if only else {}
    wells = [w for w in prev.get("wells") or [] if only and w["site"] != only]
    n_read = 0
    for s in listed:
        if only and s["siteId"] != only:
            continue
        w = read_site(s, cache)
        wells.append(w)
        n_read += 1
        rec = w["daily_high_record"]
        print(f"{w['site']:<12} {(w['name'] or '')[:34]:<34} {rec.get('days_read', 0):>6} days {rec.get('first', '—')}..{rec.get('last', '—')} latest {rec.get('latest', {}).get('ft_msl')} ft msl", flush=True)
    idx = index_wells()
    for w in wells:
        if w["site"] in idx:
            w["critical_period"] = idx[w["site"]]
        else:
            w.pop("critical_period", None)
    wells.sort(key=lambda w: (w.get("county") or "~", w["site"]))
    today = _dt.date.today().isoformat()
    days = sum(w["daily_high_record"].get("days_read", 0) for w in wells)
    years = sorted({y["year"] for w in wells for y in w["years"]})
    by_county = Counter(w.get("county") for w in wells)
    return {"meta": {"version": "eaa-wells-1", "built": today, "retrieved": today, "publisher": PUBLISHER,
                     "public_evidence": "the Authority's website (edwardsaquifer.org) links data.edwardsaquifer.org from its home page; the Groundwater page lists the sites and each site's page embeds its daily-high record and sensor table, read without login",
                     "source": {"sites": LIST_URL, "site_page": DETAIL_URL, "csv_download": f"{PORTAL}/GroundWater/DownloadGroundwaterCsv?siteId=<site>&sensorName=<DHE|DTW|WLE> (the same series as a file; not used here)"},
                     "sites_listed": len(listed), "sites": len(wells), "sites_read_this_run": n_read, "active": sum(1 for w in wells if w.get("status") == "Active"),
                     "days": days, "years": [years[0], years[-1]] if years else None, "by_county": dict(sorted(by_county.items())),
                     "index_wells": {k: v["pool"] for k, v in idx.items()},
                     "series_note": "a year row folds the Authority's daily high water elevations (ft above mean sea level, the depth from land surface beside them): days read, the year's lowest, median and highest daily high and the status mix; the record's own highest and lowest days and the latest day are kept as dated values; the 15-minute sensors are counted, not carried",
                     "provisional": "the portal's own words on every download: ALL DATA ARE PROVISIONAL UNLESS OTHERWISE STATED — a day is a measurement only where its status is Approved; Imputed days are the Authority's fill",
                     "is_not": "a daily high is the Authority's reading at that well on that day — not the water table under any parcel, not a yield, not a permit and not a supply; the Authority's permitted pool is closed and a level at an index well says nothing about what a tract may obtain; a critical-period stage follows 10-day averages and springflow, never one day's value",
                     "retention": "site names are dropped for every site but the two index wells (the portal names some sites after the private owner of the well); the portal's per-site comment field, the entity field, the Authority's GIS id and the TWDB report link are dropped at the row; the Authority's public site codes, TWDB's state well numbers and USGS site numbers are public keys and are kept",
                     "checks": "every site's daily rows are counted against the portal's own sensor table (DHE readings); a shortfall is recorded on the row (count_check) and a site is refused where the page carries more days than the table or falls short by over one percent",
                     "sites_with_count_discrepancy": sorted(w["site"] for w in wells if w.get("count_check", {}).get("discrepancy")),
                     "sites_without_a_daily_high_record": sorted(w["site"] for w in wells if not w["years"]),
                     "dropped_fields": DROP, "access": "public pages read without login; the write is atomic; a refresh of one site keeps the others"},
            "wells": wells}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="one site code (e.g. J17WL); the other sites are kept from the existing store")
    ap.add_argument("--cache", help="a directory of saved portal pages (GroundWater.html, <siteInfoId>.html); pages missing there are fetched and saved")
    a = ap.parse_args(argv)
    doc = build(a.only, a.cache)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, OUT)
    m = doc["meta"]
    print(f"wrote {OUT}: {m['sites']} sites, {m['days']:,} daily highs, {m['years']}, {m['by_county']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

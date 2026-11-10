"""NOAA's GHCN-Daily precipitation at Texas stations, folded to months and years.

NCEI's Global Historical Climatology Network – Daily publishes a station
list (ghcnd-stations.txt), an inventory of which element each station
holds over which years (ghcnd-inventory.txt) and, per station, a csv of
every day's observations with NOAA's own flags
(https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/<ID>.csv).
PRCP is the day's precipitation total in tenths of a millimetre; its
attributes are the measurement flag (T a trace, P 'missing presumed
zero'), the quality flag (any value here failed NOAA's checks), the source
code and, for cooperative stations, the observation time the day ends at.

    python3 platform/bulk/build_ghcn_precip.py [--only ID,...] [--limit N] [--refetch] [--no-download]

Which stations: the National Weather Service's cooperative (USC) and
first-order (USW) stations in Texas whose PRCP record is CURRENT (a last
year of 2024 or later and a first year of 2015 or earlier) or LONG (thirty
years or more, whenever it ended) — the volunteer CoCoRaHS stations (US1)
NOAA also archives are counted in the inventory and not read. Each csv is
streamed and folded to MONTHS — days with a value, the total, trace days,
presumed-zero days, the day of most rain — and years (a year complete only
with twelve complete months); the daily rows are not kept, and the folded
months are cached per station under data/water/raw/ghcn/ (git-ignored)
with the csv's sha256 and row count. A value NOAA flagged is left out and
counted; a trace is a day with a value of zero and a trace mark; a day
without a row or with a blank PRCP is a day with no observation, never a
zero. County by point in the county polygons.

A station's rainfall is context for the county — the 24 hours ending at
the station's observation time, at the station. It is never rain at a
parcel, never a recharge estimate and never a statement about water under
any tract; the rainfall line says so.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re
import statistics
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "ghcn_precip.json.gz")               # the stations and their derived facts — what the rainfall line reads
ROWS_OUT = os.path.join(ROOT, "data", "water", "ghcn_precip_rows.json.gz")     # every station's month and year rows — the record behind the facts, read by the tests and by anyone re-deriving
RAW = os.path.join(ROOT, "data", "water", "raw", "ghcn")
STATIONS_URL = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-stations.txt"
INVENTORY_URL = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/ghcnd-inventory.txt"
STATION_CSV = "https://www.ncei.noaa.gov/data/global-historical-climatology-network-daily/access/{id}.csv"
README_URL = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme.txt"
VERSION = "ghcn-precip-1"
MONTH_COLUMNS = ("ym", "days", "mm", "trace_days", "presumed_zero_days", "max_day_mm", "max_day", "complete")   # a month row's columns, in this order
FOLD_VERSION = 2   # 2: a repeated date read once and counted; blank PRCP rows counted; the per-station cache gzipped
NETWORKS = ("USC", "USW")           # NWS cooperative and first-order stations, read while current or long
VOLUNTEER_NETWORKS = ("US1",)     # CoCoRaHS volunteers: read only while the gauge still reports and has spanned VOLUNTEER_MIN_YEARS; the rest inventoried, not read
VOLUNTEER_MIN_YEARS = 5
CURRENT_LAST = 2024
CURRENT_FIRST = 2015
LONG_YEARS = 30
NETWORK_NAMES = {"USC": "a National Weather Service cooperative station", "USW": "a first-order (airport/WBAN) station", "US1": "a CoCoRaHS volunteer station"}
MFLAGS = {"T": "trace of precipitation", "P": "identified as 'missing presumed zero' in DSI 3200 and 3206 (the value is zero by presumption, not measurement)",
          "B": "precipitation total formed from two 12-hour totals", "D": "precipitation total formed from four six-hour totals", "H": "represents highest or lowest hourly temperature",
          "K": "converted from knots", "L": "temperature appears to be lagged with respect to reported hour of observation", "O": "converted from oktas", "W": "converted from 16-point WBAN code"}


def _get(url: str, tries: int = 4, timeout: int = 300) -> bytes:
    last: Exception | None = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"}), timeout=timeout) as r:
                return r.read()
        except Exception as e:                            # noqa: BLE001
            if getattr(e, "code", None) in (403, 407):     # a refusal is never retried (round 6's network rule)
                raise RuntimeError(f"{url}: refused ({getattr(e, 'code', None)}), not retried") from e
            last = e
            time.sleep(4 * (i + 1))
    raise RuntimeError(f"{url}: {last}")


def _cached(path: str, url: str, download: bool) -> bytes:
    """The station list, inventory and readme, from disk; when downloading, only a copy fetched within REUSE_DAYS, so a later
    refresh reads them again rather than the first copy cached (round 5, step 42)."""
    if os.path.exists(path) and os.path.getsize(path) > 0 and (not download or time.time() - os.path.getmtime(path) < REUSE_DAYS * 86400):
        with open(path, "rb") as fh:
            return fh.read()
    if not download:
        raise FileNotFoundError(path)
    body = _get(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as fh:
        fh.write(body)
    os.replace(path + ".part", path)
    return body


def sflag_codes(readme: str) -> dict[str, str]:
    """The readme's SFLAG1 list → {code: meaning}, so the store documents a source flag in NCEI's words."""
    m = re.search(r"SFLAG1\s+is the source flag.*?(?=\nSFLAG2)", readme, flags=re.S)
    out: dict[str, str] = {}
    if not m:
        return out
    cur = None
    for ln in m.group(0).expandtabs(8).splitlines()[1:]:     # the readme indents with tabs and spaces both
        mm = re.match(r"\s{5,}(\S|Blank)\s+= (.*)", ln)
        if mm:
            cur = mm.group(1)
            out[cur] = mm.group(2).strip()
        elif cur and ln.strip() and re.match(r"\s{12,}\S", ln):
            out[cur] += " " + ln.strip()
    return out


def stations_tx(text: str) -> dict[str, dict]:
    """ghcnd-stations.txt (fixed columns) → {id: {lat, lon, elev_m, name, gsn, hcn, wmo}} for the Texas rows."""
    out: dict[str, dict] = {}
    for ln in text.splitlines():
        if len(ln) < 40 or ln[38:40] != "TX":
            continue
        out[ln[0:11]] = {"lat": float(ln[12:20]), "lon": float(ln[21:30]), "elev_m": float(ln[31:37]) if ln[31:37].strip() not in ("", "-999.9") else None,
                         "name": ln[41:71].strip(), "gsn": ln[72:75].strip() or None, "hcn": ln[76:79].strip() or None, "wmo": ln[80:85].strip() or None}
    return out


def inventory_prcp(text: str, ids: set[str]) -> dict[str, tuple[int, int]]:
    """ghcnd-inventory.txt → {id: (first_year, last_year)} for PRCP at the given stations."""
    out: dict[str, tuple[int, int]] = {}
    for ln in text.splitlines():
        f = ln.split()
        if len(f) >= 6 and f[0] in ids and f[3] == "PRCP":
            out[f[0]] = (int(f[4]), int(f[5]))
    return out


def selected(inv: dict[str, tuple[int, int]]) -> dict[str, str]:
    """{id: 'current' | 'long' | 'current+long' | 'volunteer-current'} under the selection rule, over the networks read."""
    out: dict[str, str] = {}
    for sid, (a, b) in inv.items():
        if sid[:3] in VOLUNTEER_NETWORKS:
            if b >= CURRENT_LAST and b - a + 1 >= VOLUNTEER_MIN_YEARS:
                out[sid] = "volunteer-current"
            continue
        if sid[:3] not in NETWORKS:
            continue
        cur = b >= CURRENT_LAST and a <= CURRENT_FIRST
        lng = b - a + 1 >= LONG_YEARS
        if cur or lng:
            out[sid] = "current+long" if cur and lng else "current" if cur else "long"
    return out


def _days_in_month(y: int, m: int) -> int:
    return (dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.date(y, m, 1)).days


def fold_csv(text_iter) -> dict:
    """Daily rows → months. {'months': {ym: [days, total_tenths_mm, trace, presumed_zero, max_tenths, max_date]}, 'rows', 'prcp_rows',
    'quality_flagged', 'blank_prcp', 'duplicate_dates', 'first', 'last', 'mflags', 'qflags', 'sflags', 'obstimes', 'latest', 'fold_version'}.
    A flagged value is left out and counted; a trace is a zero with its mark; a blank PRCP is no observation and is counted; a date
    the csv repeats is read once (the first row) and counted, so a month's day count is a count of distinct days."""
    rd = csv.DictReader(text_iter)
    months: dict[str, list] = {}
    rows = prcp_rows = qflagged = blank = dup = 0
    seen: set[str] = set()
    mflags: dict[str, int] = {}
    qflags: dict[str, int] = {}
    sflags: dict[str, int] = {}
    obstimes: dict[str, int] = {}
    first = last = None
    latest = None
    for r in rd:
        rows += 1
        v = (r.get("PRCP") or "").strip()
        if not v:
            blank += 1
            continue
        d = r["DATE"]
        if d in seen:
            dup += 1
            continue
        seen.add(d)
        attrs = (r.get("PRCP_ATTRIBUTES") or "").split(",")
        mflag, qflag, sflag = (attrs + ["", "", ""])[:3]
        obstime = attrs[3] if len(attrs) > 3 else ""
        if qflag:
            qflagged += 1
            qflags[qflag] = qflags.get(qflag, 0) + 1
            continue
        prcp_rows += 1
        x = int(v)
        if mflag:
            mflags[mflag] = mflags.get(mflag, 0) + 1
        sflags[sflag] = sflags.get(sflag, 0) + 1
        if obstime:
            obstimes[obstime] = obstimes.get(obstime, 0) + 1
        ym = d[:7]
        a = months.get(ym)
        if a is None:
            a = months[ym] = [0, 0, 0, 0, -1, None]
        a[0] += 1
        a[1] += x
        if mflag == "T":
            a[2] += 1
        if mflag == "P":
            a[3] += 1
        if x > a[4]:
            a[4], a[5] = x, d
        if first is None or d < first:
            first = d
        if last is None or d > last:
            last = d
            latest = {"date": d, "tenths_mm": x, "mflag": mflag or None}
    return {"months": months, "rows": rows, "prcp_rows": prcp_rows, "quality_flagged": qflagged, "blank_prcp": blank, "duplicate_dates": dup, "first": first, "last": last,
            "mflags": mflags, "qflags": qflags, "sflags": sflags, "obstimes": obstimes, "latest": latest, "fold_version": FOLD_VERSION}


def fold_bytes(data: bytes) -> dict:
    buf = io.BytesIO(data)
    wrapper = io.TextIOWrapper(buf, encoding="utf-8", newline="")
    folded = fold_csv(wrapper)
    wrapper.detach()
    folded["sha256"] = hashlib.sha256(data).hexdigest()
    folded["bytes"] = len(data)
    return folded


REUSE_DAYS = 3   # a station fetched within three days is reused, so a stopped run resumes; an older fold is fetched again


def _recent(retrieved: str | None) -> bool:
    try:
        return (dt.date.today() - dt.date.fromisoformat(retrieved or "")).days < REUSE_DAYS
    except (TypeError, ValueError):
        return False


def refused_fails(refused: list, what: str) -> None:
    """A station that would not download fails the build (round 5, step 42): the store on disk is kept, and the folds
    read are cached, so a re-run fetches only the rest."""
    if refused:
        raise SystemExit(f"{len(refused)} {what} refused: " + ", ".join(str(r.get("swn") or r.get("id")) for r in refused[:10])
                         + ". The store on disk is kept; a re-run fetches only these.")


def _whole(got: int, length: str | None, url: str) -> None:
    """A body cut off before its Content-Length is an error, and so a retry (round 5, step 42). http.client's r.read(n)
    ends a cut-off body with b"" rather than raising: GHCN's Oak Creek Lake station came back with 38,818 of its 2,721,590
    bytes on 2026-10-30, and was folded as if whole."""
    if length is not None and got != int(length):
        raise OSError(f"{url}: {got:,} of {int(length):,} bytes arrived")


def fetch_fold(sid: str, refetch: bool, download: bool) -> dict:
    os.makedirs(os.path.join(RAW, "stations"), exist_ok=True)
    path = os.path.join(RAW, "stations", f"{sid}.json.gz")
    if os.path.exists(path) and not refetch:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            cached = json.load(fh)
        if not download or (cached.get("fold_version") == FOLD_VERSION and _recent(cached.get("retrieved"))):
            return cached                                   # a fold made under an older rule, or before this refresh, is refetched
    if not download:
        raise FileNotFoundError(path)
    url = STATION_CSV.format(id=sid)
    last: Exception | None = None
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"}), timeout=600) as r:
                buf = io.BytesIO()
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    buf.write(chunk)
                _whole(buf.tell(), r.headers.get("Content-Length"), url)
                folded = fold_bytes(buf.getvalue())
                del buf
                folded["retrieved"] = dt.date.today().isoformat()
                folded["url"] = url
                break
        except Exception as e:                            # noqa: BLE001
            if getattr(e, "code", None) in (403, 407):     # a refusal is never retried (round 6's network rule)
                raise RuntimeError(f"{url}: refused ({getattr(e, 'code', None)}), not retried") from e
            last = e
            time.sleep(5 * (i + 1))
    else:
        raise RuntimeError(f"{url}: {last}")
    with gzip.open(path + ".part", "wt", encoding="utf-8") as fh:
        json.dump(folded, fh, separators=(",", ":"))
    os.replace(path + ".part", path)
    return folded


def series(f: dict) -> dict:
    """Month rows (complete only with every day), year rows (complete only with twelve complete months), the record's facts."""
    months = []
    for ym, a in sorted(f["months"].items()):
        y, m = int(ym[:4]), int(ym[5:7])
        months.append({"ym": ym, "days": a[0], "mm": round(a[1] / 10.0, 1), "trace_days": a[2], "presumed_zero_days": a[3],
                       "max_day_mm": round(a[4] / 10.0, 1) if a[4] >= 0 else None, "max_day": a[5], "complete": a[0] == _days_in_month(y, m)})
    by_year: dict[int, list[dict]] = {}
    for mo in months:
        by_year.setdefault(int(mo["ym"][:4]), []).append(mo)
    years = []
    for y, ms in sorted(by_year.items()):
        comp = [mo for mo in ms if mo["complete"]]
        years.append({"year": y, "months_with_values": len(ms), "months_complete": len(comp), "days": sum(mo["days"] for mo in ms),
                      "mm": round(sum(mo["mm"] for mo in ms), 1), "complete": len(comp) == 12, "trace_days": sum(mo["trace_days"] for mo in ms),
                      "presumed_zero_days": sum(mo["presumed_zero_days"] for mo in ms)})
    complete = [yr for yr in years if yr["complete"]]
    ann = [yr["mm"] for yr in complete]
    maxes = [mo for mo in months if mo["max_day_mm"] is not None]
    mx = max(maxes, key=lambda mo: mo["max_day_mm"]) if maxes else None
    cm = [mo for mo in months if mo["complete"]]
    # The current calendar year through its last complete month, January onward, beside the median of the same months over
    # the other years that hold them complete: an unfinished year against finished ones for the same months, never a forecast.
    ytd = None
    if months:
        cy = int(months[-1]["ym"][:4])
        run: list[dict] = []
        for mo in by_year.get(cy, []):
            if int(mo["ym"][5:7]) != len(run) + 1 or not mo["complete"]:
                break
            run.append(mo)
        if run:
            n = len(run)
            same = []
            for y, ms in sorted(by_year.items()):
                head = [mo for mo in ms if int(mo["ym"][5:7]) <= n]
                if y != cy and len(head) == n and all(mo["complete"] for mo in head):
                    same.append(round(sum(mo["mm"] for mo in head), 1))
            ytd = {"year": cy, "through": run[-1]["ym"], "months": n, "mm": round(sum(mo["mm"] for mo in run), 1),
                   "median_same_months_mm": round(statistics.median(same), 1) if same else None, "years_compared": len(same)}
    return {"from": f["first"], "to": f["last"], "days_with_a_value": f["prcp_rows"], "csv_rows": f["rows"], "quality_flagged_left_out": f["quality_flagged"],
            "blank_prcp_rows": f.get("blank_prcp", 0), "duplicate_dates": f.get("duplicate_dates", 0),
            "calendar_days_spanned": ((dt.date.fromisoformat(f["last"]) - dt.date.fromisoformat(f["first"])).days + 1) if f["first"] and f["last"] else 0,
            "trace_days": sum(mo["trace_days"] for mo in months), "presumed_zero_days": sum(mo["presumed_zero_days"] for mo in months),
            "max_day": {"mm": mx["max_day_mm"], "date": mx["max_day"]} if mx else None,
            "latest": {"date": f["latest"]["date"], "mm": round(f["latest"]["tenths_mm"] / 10.0, 1), "trace": f["latest"]["mflag"] == "T"} if f.get("latest") else None,
            "months": len(months), "complete_months": len(cm), "last_complete_month": cm[-1] if cm else None,
            "complete_years": len(complete), "complete_year_span": [complete[0]["year"], complete[-1]["year"]] if complete else None,
            "median_complete_year_mm": round(statistics.median(ann), 1) if ann else None,
            "wettest_complete_year": max(complete, key=lambda yr: yr["mm"]) if complete else None, "driest_complete_year": min(complete, key=lambda yr: yr["mm"]) if complete else None,
            "last_complete_year": complete[-1] if complete else None,
            "year_to_date": ytd, "month_rows": [[mo[c] for c in MONTH_COLUMNS] for mo in months], "year_rows": years}


def build(only: list[str] | None = None, limit: int | None = None, refetch: bool = False, download: bool = True, pause: float = 0.3, workers: int = 4, log=print) -> dict:
    today = dt.date.today().isoformat()
    st = stations_tx(_cached(os.path.join(RAW, "ghcnd-stations.txt"), STATIONS_URL, download).decode("utf-8", "replace"))
    inv = inventory_prcp(_cached(os.path.join(RAW, "ghcnd-inventory.txt"), INVENTORY_URL, download).decode("utf-8", "replace"), set(st))
    sel = selected(inv)
    readme = _cached(os.path.join(RAW, "readme.txt"), README_URL, download).decode("utf-8", "replace")
    ids = sorted(sel)
    if only:
        ids = [i for i in ids if i in set(only)]
    if limit:
        ids = ids[:limit]
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from build_water_county_coverage import Counties  # noqa: PLC0415
    cs = Counties()
    stations, refused, no_values = [], [], []
    checks = {"inventory_first_year_matches": 0, "inventory_first_year_differs": [], "inventory_last_year_matches": 0, "inventory_last_year_differs": []}
    import concurrent.futures as cf

    def _one(sid: str):
        # A few stations fetched at once (each csv streamed and folded on its own thread); the results are consumed in id order, so the store is the same whatever the order of arrival.
        try:
            f = fetch_fold(sid, refetch, download)
        except (RuntimeError, FileNotFoundError) as e:
            return sid, None, e
        if download and pause and f.get("retrieved") == today and not refetch:
            time.sleep(pause)
        return sid, f, None

    ex = cf.ThreadPoolExecutor(max_workers=max(1, workers))
    for k, (sid, f, err) in enumerate(ex.map(_one, ids)):
        if err is not None or f is None:
            refused.append({"id": sid, "error": str(err)[:200]})
            log(f"{k + 1}/{len(ids)} {sid} REFUSED {err}")
            continue
        if not f["prcp_rows"]:
            no_values.append({"id": sid, "csv_rows": f["rows"], "quality_flagged": f["quality_flagged"]})
            log(f"{k + 1}/{len(ids)} {sid}: no precipitation value in the csv ({f['rows']} rows)")
            continue
        s = series(f)
        a, b = inv[sid]
        if int(s["from"][:4]) == a:
            checks["inventory_first_year_matches"] += 1
        else:
            checks["inventory_first_year_differs"].append([sid, a, s["from"]])
        if int(s["to"][:4]) == b:
            checks["inventory_last_year_matches"] += 1
        else:
            checks["inventory_last_year_differs"].append([sid, b, s["to"]])
        meta_st = st[sid]
        stations.append({"id": sid, "network": sid[:3], "network_name": NETWORK_NAMES.get(sid[:3]), "name": meta_st["name"], "lat": meta_st["lat"], "lon": meta_st["lon"], "elev_m": meta_st["elev_m"],
                         "hcn": meta_st["hcn"], "gsn": meta_st["gsn"], "wmo": meta_st["wmo"], "county": cs.at(meta_st["lat"], meta_st["lon"]),
                         "selected_as": sel[sid], "inventory_prcp_years": [a, b],
                         "csv": {"url": f.get("url"), "sha256": f.get("sha256"), "bytes": f.get("bytes"), "rows": f["rows"], "retrieved": f.get("retrieved"), "fold_version": f.get("fold_version", 1),
                                 "mflags": f["mflags"], "qflags": f["qflags"], "sflags": f["sflags"], "obstimes": dict(sorted(f["obstimes"].items(), key=lambda kv: -kv[1])[:5])},
                         "series": s})
        log(f"{k + 1}/{len(ids)} {sid} {meta_st['name']} ({cs.at(meta_st['lat'], meta_st['lon'])}): {s['days_with_a_value']:,} days {s['from']}..{s['to']}, {s['complete_years']} complete years")
    ex.shutdown(wait=True)
    counties = sorted({x["county"] for x in stations if x.get("county")})
    by_net: dict[str, int] = {}
    for x in stations:
        by_net[x["network"]] = by_net.get(x["network"], 0) + 1
    inv_by_net: dict[str, int] = {}
    for sid in inv:
        inv_by_net[sid[:3]] = inv_by_net.get(sid[:3], 0) + 1
    refused_fails(refused, "stations")
    meta = {
        "version": VERSION, "built": today, "retrieved": today,
        "publisher": "NOAA National Centers for Environmental Information — Global Historical Climatology Network – Daily (GHCN-Daily)",
        "urls": {"stations": STATIONS_URL, "inventory": INVENTORY_URL, "station_csv": STATION_CSV, "readme": README_URL},
        "public_evidence": "NCEI's public station list, inventory and per-station csv files, read without login",
        "selection": {"networks_read": list(NETWORKS), "current": f"PRCP last year >= {CURRENT_LAST} and first year <= {CURRENT_FIRST}", "long": f"PRCP record of {LONG_YEARS}+ years whenever it ended",
                      "volunteer_networks_read": list(VOLUNTEER_NETWORKS), "volunteer": f"PRCP last year >= {CURRENT_LAST} and a span of {VOLUNTEER_MIN_YEARS}+ years",
                      "rule": "a Texas USC or USW station whose PRCP inventory is current or long, and a CoCoRaHS (US1) volunteer station whose inventory is current and spans five years; the other CoCoRaHS stations are inventoried and not read"},
        "accounting": {"texas_stations_in_list": len(st), "texas_stations_with_prcp_in_inventory": len(inv), "prcp_inventory_by_network": inv_by_net,
                       "selected": len(sel), "attempted": len(ids), "read": len(stations), "refused": refused, "without_a_value": no_values,
                       "rule": "read = a csv with at least one unflagged PRCP value; without_a_value = a csv with none; refused = the download failed after four tries"},
        "stations_read_by_network": by_net, "counties": len(counties), "hcn_stations": sum(1 for x in stations if x["hcn"]),
        "counts": {"days_with_a_value": sum(x["series"]["days_with_a_value"] for x in stations), "quality_flagged_left_out": sum(x["series"]["quality_flagged_left_out"] for x in stations),
                   "blank_prcp_rows": sum(x["series"]["blank_prcp_rows"] for x in stations), "duplicate_dates": sum(x["series"]["duplicate_dates"] for x in stations),
                   "trace_days": sum(x["series"]["trace_days"] for x in stations), "presumed_zero_days": sum(x["series"]["presumed_zero_days"] for x in stations),
                   "months": sum(x["series"]["months"] for x in stations), "complete_months": sum(x["series"]["complete_months"] for x in stations),
                   "complete_years": sum(x["series"]["complete_years"] for x in stations)},
        "period": [min(x["series"]["from"] for x in stations), max(x["series"]["to"] for x in stations)] if stations else None,
        "unit": "millimetres (GHCN-Daily publishes PRCP in tenths of a millimetre; the fold sums the tenths and stores millimetres to one decimal; the rainfall line converts to inches at 25.4 mm/in)",
        "month_columns": list(MONTH_COLUMNS),
        "what_a_value_is": "a station's daily precipitation total as NOAA archives it — for a cooperative station the 24 hours ending at its observation time (obstimes, most often 0700), for a first-order station the calendar day; a trace is a zero with NOAA's T mark; a P mark is NOAA's 'missing presumed zero' (kept as zero and counted apart); a value carrying any quality flag failed NOAA's checks and is left out and counted; a day with no row or a blank PRCP is a day with no observation, never a zero; a date the csv repeats is read once and counted",
        "what_is_derived": {"month": "the month's total over the days with a value, complete only when every day of the month has one", "year": "the calendar year's total over its months, complete only with twelve complete months; medians, wettest and driest over complete years",
                            "county": "by point in the county polygons",
                            "year_to_date": "the current calendar year's total through its last complete month, January onward, beside the median of the same months over the other complete years — an unfinished year against finished ones for the same months, never a forecast"},
        "flags_as_documented": {"mflag": MFLAGS, "qflag": "any code — the value failed one of NOAA's quality checks (readme.txt lists them) and is left out here", "sflag": sflag_codes(readme) or "the source NOAA took the value from (readme.txt)"},
        "checks": checks,
        "is_not": "not rain at any parcel, not a recharge estimate, not a water-availability figure: a station's observed totals as context for the county; the PRISM normals (prism_normals) and the districts' own tables (district_rainfall) stay separate stores",
        "retention": "none needed — NOAA's station identifiers, place names and positions only",
    }
    return {"meta": meta, "stations": stations}


def split_rows(store: dict) -> dict:
    """Moves every station's month and year rows out of the store into {id: {"month_rows", "year_rows"}} — the facts file stays small
    enough to read at render time, and the rows file holds the record behind them."""
    rows: dict[str, dict] = {}
    for st in store["stations"]:
        se = st["series"]
        rows[st["id"]] = {"month_rows": se.pop("month_rows", []), "year_rows": se.pop("year_rows", [])}
    return rows


def _dump(obj: dict, out: str) -> None:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.open(out + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(obj, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out + ".tmp", out)


def write(store: dict, out: str = OUT, rows_out: str | None = None) -> None:
    rows_out = rows_out or (out[: -len(".json.gz")] + "_rows.json.gz" if out.endswith(".json.gz") else out + ".rows.json.gz")
    rows = split_rows(store)
    store["meta"]["rows_file"] = os.path.basename(rows_out)
    store["meta"]["rows_file_holds"] = "every station's month rows (month_columns order) and year rows, keyed by station id; the facts here are derived from them"
    _dump({"meta": {"version": store["meta"]["version"], "built": store["meta"]["built"], "month_columns": store["meta"]["month_columns"], "facts_file": os.path.basename(out),
                    "what_a_row_is": store["meta"]["what_a_value_is"]}, "rows": rows}, rows_out)
    _dump(store, out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--only")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--refetch", action="store_true")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--rows-out", default=ROWS_OUT)
    a = ap.parse_args(argv)
    store = build(only=a.only.split(",") if a.only else None, limit=a.limit, refetch=a.refetch, download=not a.no_download, workers=a.workers, log=lambda s: print(s, flush=True))
    write(store, a.out, a.rows_out)
    m = store["meta"]
    print(f"{m['accounting']['read']} of {m['accounting']['attempted']} stations read ({m['stations_read_by_network']}) in {m['counties']} counties, {m['counts']['days_with_a_value']:,} days with a value {m['period']}, "
          f"{m['counts']['complete_years']:,} complete years, {len(m['accounting']['refused'])} refused → {a.out} ({os.path.getsize(a.out):,} bytes gzipped) + {a.rows_out} ({os.path.getsize(a.rows_out):,} bytes gzipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""TWDB's automated groundwater recorder wells, from Water Data for Texas.

waterdatafortexas.org/groundwater publishes the state's network of
automated water-level recorders: a well inventory (wells.geojson — state
well number, county, aquifer, confined/unconfined, the entity that operates
the recorder, active or inactive), a download page whose table gives each
well's period of record, a recent-conditions file with each active well's
latest daily high water level, and per well an hourly CSV
(/groundwater/well/<swn>.csv: datetime, timezone, water level in feet
below land surface, sometimes temperature and conductivity, battery, source,
status, comment) over its whole period of record.

    python3 platform/bulk/build_twdb_recorder_wells.py [--only SWN,...] [--limit N] [--refetch] [--no-download]

The hourly rows are NOT kept (about two gigabytes across 408 wells): each
well's CSV is streamed and folded to DAYS — the day's shallowest reading
(the site's own 'daily high water level'), its deepest, the count of
readings and how many were approved — and the folded days are cached per
well under data/water/raw/twdb_recorders/ (git-ignored) with the CSV's
sha256 and row count. The store (gzip) carries, per well, the inventory
fields, the day arrays on a continuous daily index from the first day (a
missing day is null, never a reading), month rows (mean of the daily highs,
complete only with every day) and water-year rows (complete only once the
year has ended with 300+ days), the record's extremes and latest day, and
a check of the latest day against the recent-conditions file.

A recorder's reading is the depth to water in that well on that day. It is
never the water table under a parcel, never a yield, never a supply and
never a district finding; the groundwater evidence line says so.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import html
import io
import json
import os
import re
import statistics
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "twdb_recorder_wells.json.gz")
RAW = os.path.join(ROOT, "data", "water", "raw", "twdb_recorders")
BASE = "https://waterdatafortexas.org/groundwater"
WELLS_URL = BASE + "/wells.geojson"
DOWNLOAD_PAGE = BASE + "/download"
RECENT_URL = BASE + "/recent-conditions.json"
WELL_CSV = BASE + "/well/{swn}.csv"
VERSION = "twdb-recorder-wells-1"
FOLD_VERSION = 2               # 1: first fold; 2: exact duplicate timestamps kept once and counted
COMPLETE_DAYS = 300
LEVEL_COL = "water_level(ft below land surface)"
FOOTNOTE_IDS = {"pumping-footnote": "pumping", "CTEMP-footnote": "CTEMP", "TEMP_COND-footnote": "TEMP_COND",
                "Edwards Aquifer Authority-footnote": "Edwards Aquifer Authority", "U.S. Geological Survey-footnote": "U.S. Geological Survey"}

FOOTNOTES_AS_PRINTED = {
    "pumping": "This well is equipped with a pump which may turn on during data collection. Be advised that some water level measurements for this well may be influenced by pumping.",
    "CTEMP": "This well also collects hourly temperature readings in Celsius (°C). The temperature data are available in the downloads (csv, txt, json).",
    "TEMP_COND": "This well also collects hourly temperature readings in Celsius (°C) and conductivity in microsiemens/centimeter (uS/cm). These data are available in the downloads (csv, txt, json).",
    "Edwards Aquifer Authority": "Water level data are maintained by the Edwards Aquifer Authority (EAA). Original data reported in feet above mean sea level, and transcribed by TWDB to feet below land surface using the estimated land surface elevation provided by the EAA.",
    "U.S. Geological Survey": "Water level data are maintained by the United States Geological Survey (USGS). The data displayed here are provisional values. Provisional data may be inaccurate due to instrument malfunctions or physical changes at the measurement site. Subsequent review based on field inspections and measurements may result in significant revisions to the data. Information concerning the accuracy and appropriate uses of these data or approved versions of the data may be obtained from the USGS.",
}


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
    """The well list, download table and recent conditions, from disk; when downloading, only a copy fetched within REUSE_DAYS, so a later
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


def inventory(geojson: bytes) -> list[dict]:
    g = json.loads(geojson)
    out = []
    for f in g["features"]:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        out.append({"swn": p["well_number"], "county": p.get("county"), "aquifer": p.get("aquifer"), "aquifer_type": p.get("aquifer_type"),
                    "entity": p.get("entity"), "status": p.get("status"), "lat": lat, "lon": lon})
    return sorted(out, key=lambda w: w["swn"])


def periods(download_html: str) -> dict[str, dict]:
    """{swn: {county, entity, status, from, to, period_as_printed, footnotes}} from the download page's table. A footnote mark
    (a superscript number linking '#pumping-footnote', '#CTEMP-footnote', …) sits inside the well or entity cell; it is
    stripped from the cell and kept as the footnote's name."""
    out: dict[str, dict] = {}
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", download_html, re.S):
        raw = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        notes = sorted({str(FOOTNOTE_IDS.get(h) or h) for h in re.findall(r'href="#([^"]+)"', r)})
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r'<a href="#[^"]+"[^>]*>.*?</a>', " ", c, flags=re.S)))).strip() for c in raw]
        if len(cells) >= 5 and re.fullmatch(r"\d{7}", cells[1]):
            m = re.search(r"(\d{4}-\d\d-\d\d) to (\d{4}-\d\d-\d\d)", cells[4])
            out[cells[1]] = {"county": cells[0], "entity": cells[2], "status": cells[3], "from": m.group(1) if m else None, "to": m.group(2) if m else None,
                             "period_as_printed": cells[4], "footnotes": notes}
    return out


def fold_csv(text_iter) -> dict:
    """Hourly rows → days. Returns {'days': {date: [n, high, low, approved]}, 'rows', 'blank', 'duplicate_timestamps', 'columns',
    'statuses', 'sources', 'timezones', 'fold_version'}. A level is kept as the csv prints it — a negative depth (a flowing
    well) is a reading; a blank is counted and never a zero; a second row at the same timestamp is counted and not folded;
    the day is the local date the csv prints (its timezone column is kept by count, not applied)."""
    rd = csv.DictReader(text_iter)
    days: dict[str, list] = {}
    rows = blank = dup = 0
    statuses: dict[str, int] = {}
    sources: dict[str, int] = {}
    tz: dict[str, int] = {}
    last_ts = None
    for r in rd:
        rows += 1
        ts = r.get("datetime") or ""
        if ts and ts == last_ts:
            dup += 1
            continue
        last_ts = ts
        v = (r.get(LEVEL_COL) or "").strip()
        if not v:
            blank += 1
            continue
        x = float(v)
        d = ts[:10]
        st = (r.get("status") or "").strip()
        statuses[st] = statuses.get(st, 0) + 1
        sources[(r.get("source") or "").strip()] = sources.get((r.get("source") or "").strip(), 0) + 1
        tz[(r.get("timezone") or "").strip()] = tz.get((r.get("timezone") or "").strip(), 0) + 1
        a = days.get(d)
        if a is None:
            days[d] = [1, x, x, 1 if st.startswith("approved") else 0]
        else:
            a[0] += 1
            if x < a[1]:
                a[1] = x
            if x > a[2]:
                a[2] = x
            if st.startswith("approved"):
                a[3] += 1
    return {"days": days, "rows": rows, "blank": blank, "duplicate_timestamps": dup, "columns": rd.fieldnames or [], "statuses": statuses, "sources": sources,
            "timezones": tz, "fold_version": FOLD_VERSION}


def fold_bytes(data: bytes) -> dict:
    """fold_csv over csv bytes, with the bytes' sha256 and length on the result — the whole per-well read after the download,
    so a byte fixture exercises the same path a streamed download takes (the text wrapper is detached before the buffer is
    measured; closing it through the wrapper was the first version's fault)."""
    buf = io.BytesIO(data)
    wrapper = io.TextIOWrapper(buf, encoding="utf-8", newline="")
    folded = fold_csv(wrapper)
    wrapper.detach()
    folded["sha256"] = hashlib.sha256(data).hexdigest()
    folded["bytes"] = len(data)
    return folded


REUSE_DAYS = 3   # a well fetched within three days is reused, so a stopped run resumes; an older fold is fetched again


def _recent(retrieved: str | None) -> bool:
    try:
        return (dt.date.today() - dt.date.fromisoformat(retrieved or "")).days < REUSE_DAYS
    except (TypeError, ValueError):
        return False


def refused_fails(refused: list, what: str) -> None:
    """A well that would not download fails the build (round 5, step 42): the store on disk is kept, and the folds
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


def fetch_fold(swn: str, refetch: bool, download: bool) -> dict:
    """The folded days for a well, from the per-well cache or a fresh streamed download (hourly rows never kept)."""
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, f"{swn}.json")
    if os.path.exists(path) and not refetch:
        with open(path, encoding="utf-8") as fh:
            cached = json.load(fh)
        if not download or _recent(cached.get("retrieved")):
            return cached                                   # a fold from an earlier refresh is fetched again (round 5, step 42)
    if not download:
        raise FileNotFoundError(path)
    url = WELL_CSV.format(swn=swn)
    last: Exception | None = None
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "acre-ai water/1.0"}), timeout=600) as r:
                buf = io.BytesIO()
                while True:                                  # streamed in megabyte chunks; the hourly rows live only in this buffer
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
    with open(path + ".part", "w", encoding="utf-8") as fh:
        json.dump(folded, fh, separators=(",", ":"))
    os.replace(path + ".part", path)
    return folded


def _water_year(d: str) -> int:
    y, m = int(d[:4]), int(d[5:7])
    return y + 1 if m >= 10 else y


def _days_in_month(y: int, m: int) -> int:
    return (dt.date(y + (m == 12), (m % 12) + 1, 1) - dt.date(y, m, 1)).days


def series(days: dict[str, list]) -> dict:
    """Continuous daily arrays from the first day, month and water-year rows, extremes and the latest day."""
    if not days:
        return {"from": None, "to": None, "days": 0, "calendar_days_spanned": 0, "readings": 0, "approved_readings": 0, "days_fully_approved": 0, "shallowest": None, "deepest": None,
                "latest": None, "complete_water_years": 0, "complete_water_year_span": None, "first_complete_water_year": None, "last_complete_water_year": None,
                "change_first_to_last_complete_water_year_ft": None, "daily": None, "months": [], "water_years": []}
    keys = sorted(days)
    d0, d1 = dt.date.fromisoformat(keys[0]), dt.date.fromisoformat(keys[-1])
    n_idx = (d1 - d0).days + 1
    high: list = [None] * n_idx
    low: list = [None] * n_idx
    n: list = [None] * n_idx
    appr: list = [None] * n_idx
    for k in keys:
        i = (dt.date.fromisoformat(k) - d0).days
        a = days[k]
        n[i], high[i], low[i], appr[i] = a[0], round(a[1], 2), round(a[2], 2), a[3]
    mo: dict[str, list[float]] = {}
    wy: dict[int, list[float]] = {}
    for k in keys:
        mo.setdefault(k[:7], []).append(days[k][1])
        wy.setdefault(_water_year(k), []).append(days[k][1])
    today = dt.date.today()
    months = [{"ym": k, "days": len(v), "mean_high_ft": round(statistics.fmean(v), 2), "complete": len(v) == _days_in_month(int(k[:4]), int(k[5:7]))} for k, v in sorted(mo.items())]
    water_years = [{"wy": y, "days": len(v), "mean_high_ft": round(statistics.fmean(v), 2), "shallowest_ft": round(min(v), 2), "deepest_ft": round(max(v), 2),
                    "complete": len(v) >= COMPLETE_DAYS and dt.date(y, 9, 30) <= today} for y, v in sorted(wy.items())]
    complete = [w for w in water_years if w["complete"]]
    shallow_k = min(keys, key=lambda k: days[k][1])
    deep_k = max(keys, key=lambda k: days[k][2])
    tot_read = sum(a[0] for a in days.values())
    tot_appr = sum(a[3] for a in days.values())
    return {"from": keys[0], "to": keys[-1], "days": len(keys), "calendar_days_spanned": n_idx, "readings": tot_read, "approved_readings": tot_appr,
            "days_fully_approved": sum(1 for a in days.values() if a[3] == a[0]),
            "shallowest": {"ft": round(days[shallow_k][1], 2), "date": shallow_k}, "deepest": {"ft": round(days[deep_k][2], 2), "date": deep_k},
            "latest": {"date": keys[-1], "high_ft": round(days[keys[-1]][1], 2), "low_ft": round(days[keys[-1]][2], 2), "readings": days[keys[-1]][0],
                       "status": "approved" if days[keys[-1]][3] == days[keys[-1]][0] else "raw (not yet approved)" if days[keys[-1]][3] == 0 else "partly approved"},
            "complete_water_years": len(complete), "complete_water_year_span": [complete[0]["wy"], complete[-1]["wy"]] if complete else None,
            "first_complete_water_year": complete[0] if complete else None, "last_complete_water_year": complete[-1] if complete else None,
            "change_first_to_last_complete_water_year_ft": round(complete[-1]["mean_high_ft"] - complete[0]["mean_high_ft"], 2) if len(complete) >= 2 else None,
            "daily": {"from": keys[0], "high_ft": high, "low_ft": low, "readings": n, "approved": appr},
            "months": months, "water_years": water_years}


GWDB_WELLS = os.path.join(ROOT, "data", "gwdb", "wells.parquet")
GWDB_CARRIED = "carried from twdb_recorder_wells.json.gz as built"


def overlap_by_state_well_number(swns: list[str], previous_path: str = OUT, gwdb_path: str = GWDB_WELLS) -> dict:
    """How many of the recorders' state well numbers the other level stores also hold — by identifier only, never by name
    or position. The GWDB count names the table it came from; without the table (it is git-ignored, and a refresh job
    restores it from the workflow's cache), or when it cannot be read, the count is carried from the store as built and
    says so (round 8, step 75). Until then such a build wrote "not read: ..." in place of the count."""
    out: dict = {"rule": "matched on the seven-digit state well number the site prints; no name or position matching"}
    want = set(swns)
    try:
        import pyarrow.parquet as pq  # noqa: PLC0415
        import build_gwdb             # noqa: PLC0415
        t = pq.read_table(gwdb_path, columns=["well"])
        gw = {str(x).zfill(7) for x in t.column("well").to_pylist()}
        out["gwdb_wells"] = len(want & gw)
        out["gwdb_read"] = build_gwdb.described(gwdb_path)
    except Exception as e:                                    # noqa: BLE001
        why = ("the GWDB parquet is not in this checkout (gitignored)" if not os.path.exists(gwdb_path)
               else f"the GWDB parquet could not be read ({type(e).__name__}: {e})"[:160])
        prev = {}
        try:
            with gzip.open(previous_path, "rt", encoding="utf-8") as fh:
                prev = (json.load(fh).get("meta") or {})
        except (OSError, ValueError):
            pass
        po = prev.get("overlap_by_state_well_number") or {}
        if isinstance(po.get("gwdb_wells"), int):
            out["gwdb_wells"] = po["gwdb_wells"]
            was = str(po.get("gwdb_carried") or "")
            out["gwdb_carried"] = was if was.startswith(GWDB_CARRIED) else (
                f"{GWDB_CARRIED} {prev.get('built')}: {why}" + (f"; that build read {po['gwdb_read']}" if po.get("gwdb_read") else ""))
        else:
            out["gwdb_wells"] = None
            out["gwdb_not_read"] = f"{why}, and the store on disk holds no count to carry"
    for name, path, field in (("district_water_levels", "district_water_levels.json", "state_well_number"), ("eaa_wells", "eaa_wells.json", "state_well_number"), ("usgs_gwlevels", "usgs_gwlevels.json", "swn")):
        p = os.path.join(ROOT, "data", "water", path)
        if not os.path.exists(p):
            out[name] = "store absent"
            continue
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        ids = {str(w.get(field)).zfill(7) for w in (d.get("wells") or d.get("sites") or []) if w.get(field)}
        out[name] = len(want & ids)
    return out


def build(only: list[str] | None = None, limit: int | None = None, refetch: bool = False, download: bool = True, pause: float = 0.5, log=print) -> dict:
    today = dt.date.today().isoformat()
    inv = inventory(_cached(os.path.join(RAW, "wells.geojson"), WELLS_URL, download))
    per = periods(_cached(os.path.join(RAW, "download.html"), DOWNLOAD_PAGE, download).decode("utf-8", "replace"))
    recent = json.loads(_cached(os.path.join(RAW, "recent-conditions.json"), RECENT_URL, download))
    recent_by = {v["state_well_number"]: v for v in recent.get("values", [])}
    if only:
        inv = [w for w in inv if w["swn"] in set(only)]
    if limit:
        inv = inv[:limit]
    wells, refused, no_readings = [], [], []
    checks = {"latest_matches_recent_conditions": 0, "latest_differs_from_recent_conditions": [], "wells_without_a_recent_condition": 0,
              "period_from_matches_download_table": 0, "period_from_differs": [], "blank_level_rows": 0, "csv_columns_seen": {}}
    for k, w in enumerate(inv):
        try:
            f = fetch_fold(w["swn"], refetch, download)
        except (RuntimeError, FileNotFoundError) as e:
            refused.append({"swn": w["swn"], "error": str(e)[:200]})
            log(f"{k + 1}/{len(inv)} {w['swn']} REFUSED {e}")
            continue
        s = series(f["days"])
        if not s["days"]:
            # a well whose csv carries no water-level reading (rows blank, or none at all): listed, never a series
            no_readings.append({"swn": w["swn"], "county": w.get("county"), "entity": w.get("entity"), "status": w.get("status"), "csv_rows": f["rows"], "blank_level_rows": f["blank"],
                                "csv_columns": f["columns"], "download_table_period": (per.get(w["swn"]) or {}).get("period_as_printed")})
            log(f"{k + 1}/{len(inv)} {w['swn']} {w['county']}: no water-level readings in the csv ({f['rows']} rows)")
            continue
        cols = ",".join(f["columns"])
        checks["csv_columns_seen"][cols] = checks["csv_columns_seen"].get(cols, 0) + 1
        checks["blank_level_rows"] += f["blank"]
        p = per.get(w["swn"]) or {}
        if p.get("from") and s["from"]:
            if p["from"] == s["from"]:
                checks["period_from_matches_download_table"] += 1
            else:
                checks["period_from_differs"].append([w["swn"], p["from"], s["from"]])
        rc = recent_by.get(w["swn"])
        if rc and s.get("latest"):
            if rc.get("date") == s["latest"]["date"] and abs(float(rc.get("daily_high_water_level(ft below land surface)") or 0) - s["latest"]["high_ft"]) < 0.011:
                checks["latest_matches_recent_conditions"] += 1
            else:
                checks["latest_differs_from_recent_conditions"].append([w["swn"], rc.get("date"), rc.get("daily_high_water_level(ft below land surface)"), s["latest"]["date"], s["latest"]["high_ft"]])
        elif not rc:
            checks["wells_without_a_recent_condition"] += 1
        wells.append({**w, "period_as_printed": p.get("period_as_printed"), "download_table": {k2: p.get(k2) for k2 in ("county", "entity", "status")} if p else None,
                      "footnotes": p.get("footnotes") or [],
                      "csv": {"url": f.get("url"), "sha256": f.get("sha256"), "bytes": f.get("bytes"), "rows": f["rows"], "retrieved": f.get("retrieved"),
                              "columns": f["columns"], "statuses": f["statuses"], "sources": f["sources"], "timezones": f["timezones"],
                              "blank_level_rows": f["blank"], "duplicate_timestamps": f.get("duplicate_timestamps"), "fold_version": f.get("fold_version", 1),
                              "temperature": "temperature(C)" in f["columns"], "conductivity": any("conductivity" in c for c in f["columns"])},
                      "series": s})
        log(f"{k + 1}/{len(inv)} {w['swn']} {w['county']} {w['aquifer']}: {s['days']:,} days {s['from']}..{s['to']}, latest high {s['latest']['high_ft']} ft")
        if download and pause and not (os.path.exists(os.path.join(RAW, f"{w['swn']}.json")) and not refetch):
            time.sleep(pause)
    all_inv = inventory(_cached(os.path.join(RAW, "wells.geojson"), WELLS_URL, download))
    in_recent_only = sorted(set(recent_by) - {w["swn"] for w in all_inv})
    counties = sorted({w["county"] for w in wells if w.get("county")})
    tz_all: dict[str, int] = {}
    for w in wells:
        for k, v in w["csv"]["timezones"].items():
            tz_all[k] = tz_all.get(k, 0) + v
    overlap = overlap_by_state_well_number([w["swn"] for w in wells])
    footnote_counts: dict[str, int] = {}
    for w in wells:
        for n in w["footnotes"]:
            footnote_counts[n] = footnote_counts.get(n, 0) + 1
    entities: dict[str, int] = {}
    for w in wells:
        entities[w["entity"]] = entities.get(w["entity"], 0) + 1
    refused_fails(refused, "wells")
    meta = {
        "version": VERSION, "built": today, "retrieved": today,
        "publisher": "Texas Water Development Board — Water Data for Texas, Automated Groundwater Level Wells",
        "urls": {"wells": WELLS_URL, "download_page": DOWNLOAD_PAGE, "recent_conditions": RECENT_URL, "well_csv": WELL_CSV},
        "public_evidence": "the site's own download page links the inventory, the recent-conditions file and each well's csv/json/txt, read without login",
        "wells_in_inventory": len(all_inv), "wells_attempted": len(inv), "wells_read": len(wells), "wells_refused": refused,
        "wells_in_recent_conditions_only": in_recent_only, "wells_without_readings": no_readings,
        "accounting": "every inventoried well is attempted; read = a csv with at least one level reading; without_readings = a csv whose level column is blank throughout (listed with its columns and the download table's period, which the csv does not bear out); refused = the download failed after four tries; recent_conditions_only = a well the recent-conditions file names that the inventory does not, not attempted (no position, county or aquifer to carry)",
        "footnotes_per_well": footnote_counts, "wells_folded_before_duplicate_rule": sum(1 for w in wells if w["csv"]["fold_version"] < FOLD_VERSION),
        "duplicate_timestamps": sum(w["csv"]["duplicate_timestamps"] or 0 for w in wells), "negative_daily_highs": sum(1 for w in wells for v in w["series"]["daily"]["high_ft"] if v is not None and v < 0),
        "time_zones_seen": tz_all, "day_boundary": "the local date the csv prints on each row (Central Standard or Daylight Time, Mountain for the far west, as the site posts them); the timezone column is kept by count and never applied, so a day is the site's own day",
        "datum": "the csv carries depth to water in feet below land surface only — no elevation, no land-surface datum; the Authority's wells are transcribed from elevation by TWDB (footnote) and their csv here carries no level",
        "overlap_by_state_well_number": overlap,
        "counties": len(counties), "entities": dict(sorted(entities.items(), key=lambda kv: -kv[1])),
        "active": sum(1 for w in wells if w["status"] == "Active"), "inactive": sum(1 for w in wells if w["status"] != "Active"),
        "counts": {"days": sum(w["series"]["days"] for w in wells), "readings": sum(w["series"]["readings"] for w in wells), "approved_readings": sum(w["series"]["approved_readings"] for w in wells),
                   "complete_water_years": sum(w["series"]["complete_water_years"] for w in wells), "months": sum(len(w["series"]["months"]) for w in wells)},
        "period": [min(w["series"]["from"] for w in wells), max(w["series"]["to"] for w in wells)] if wells else None,
        "what_a_value_is": "an hourly depth to water (feet below land surface) from the recorder's datalogger, folded here to the day's shallowest reading (the site's own 'daily high water level'), its deepest and the count; status 'R' is a raw reading and 'approved:final' one TWDB has approved; a day absent from the series is a day with no reading, never a level",
        "what_is_derived": {"month_mean_high_ft": "the mean of the month's daily highs, complete only with every day", "water_year_mean_high_ft": f"the mean of the water year's (October–September) daily highs, complete only once the year has ended with {COMPLETE_DAYS}+ days",
                            "change_first_to_last_complete_water_year_ft": "positive means deeper to water (a lower water level) in the last complete water year than in the first"},
        "footnotes_as_printed": FOOTNOTES_AS_PRINTED,
        "footnote_rule": "a well's footnotes are the marks the download table prints in its well and entity cells (pumping, CTEMP, TEMP_COND, the Authority's transcription, USGS provisional data), kept by the footnote's name; a well's csv columns say independently whether it logs temperature or conductivity",
        "checks": checks,
        "is_not": "not the water table under any parcel, not a yield, not a supply, not a district finding and not a trend at the parcel: a reading at the recorder well, named with its distance, its aquifer and its operator, rendered on the groundwater evidence line beside the GWDB's measured wells and the districts' own networks; the USGS-agency recorders (usgs_gwlevels) and the Authority's own daily-high records (eaa_wells) are separate stores read from their own publishers",
        "retention": "none needed — state well numbers, positions, aquifers and operating entities (agencies and districts) only",
    }
    return {"meta": meta, "wells": wells}


def write(store: dict, out: str = OUT) -> None:
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with gzip.open(out + ".tmp", "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(store, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(out + ".tmp", out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--only", help="comma-separated state well numbers")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--refetch", action="store_true", help="ignore the per-well folded cache")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args(argv)
    store = build(only=a.only.split(",") if a.only else None, limit=a.limit, refetch=a.refetch, download=not a.no_download, log=lambda s: print(s, flush=True))
    write(store, a.out)
    m = store["meta"]
    print(f"{m['wells_read']} wells ({m['active']} active) in {m['counties']} counties, {m['counts']['days']:,} days, {m['counts']['readings']:,} readings {m['period']}, "
          f"{len(m['wells_refused'])} refused → {a.out} ({os.path.getsize(a.out):,} bytes gzipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Each monitored reservoir's daily storage series (TWDB Water Data for Texas)
→ data/water/reservoir_history.json, a compact history per reservoir.

What. Water Data for Texas publishes one CSV per monitored reservoir:
a dated series (daily in recent decades, sparser early on) of the lake's
measured elevation, the surface area and storage TWDB estimates from it,
the conservation storage and capacity in effect on that date, and the
percent full those give. This builder downloads the 122 series (one file
per reservoir, kept under data/water/raw/wdft_reservoirs/, never in git),
reads them, and keeps what a site line can say in a sentence: the period
of record and how many readings it holds, the record low and high share
full and their dates, the long-term median, the last ten years' share of
readings below half and below a quarter full with the lowest reading, and
one row per year (readings, minimum, median, maximum). The conservation
capacity at the first and the last reading is kept beside them because
TWDB restates capacities after volumetric surveys, and a percentage from
1965 and one from 2025 can rest on different surveys of the same lake.

What it is not. The series are TWDB's best estimates from measured
elevation (its methodology page says so, and its disclaimer heads every
file), not gauged volumes; a reservoir's history is the reservoir's, never
water available to a parcel near it, and a share of readings below half
full is a description of the record, not a forecast. The site line
(reservoirhist.py) says so.

Source (read 2026-09-16):
  https://www.waterdatafortexas.org/reservoirs/statewide      (the reservoir slugs)
  https://www.waterdatafortexas.org/reservoirs/individual/<slug>.csv
  https://www.waterdatafortexas.org/reservoirs/methodology

Usage:
  python3 platform/bulk/build_reservoir_history.py [--no-download] [--refresh]
    --no-download  read only the files already on disk
    --refresh      re-download series already on disk (default: keep them)
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import os
import re
import statistics
import sys
import time
import urllib.request

VERSION = "reservoir-history-1"
UA = "Mozilla/5.0 (ACRE AI; reservoir history)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "reservoir_history.json")
RESERVOIRS = os.path.join(ROOT, "data", "water", "reservoirs.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "wdft_reservoirs")
STATEWIDE_URL = "https://www.waterdatafortexas.org/reservoirs/statewide"
SERIES_URL = "https://www.waterdatafortexas.org/reservoirs/individual/{slug}.csv"
METHOD_URL = "https://www.waterdatafortexas.org/reservoirs/methodology"
SLUG_RE = re.compile(r"reservoirs/individual/([a-z0-9-]+)")
PAUSE_S = 0.5
RECENT_YEARS = 10


REUSE_DAYS = 3   # a series fetched within three days is reused, so a stopped run resumes; an older one is fetched again


def _get(url: str, timeout: int = 180, tries: int = 3) -> bytes:
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except OSError as e:                     # TWDB answered HTTP 500 for Conroe once on 2026-10-30, and the next try read it
            if getattr(e, "code", None) in (403, 407):               # a refusal is never retried (round 6's network rule)
                raise RuntimeError(f"{url}: refused ({getattr(e, 'code', None)}), not retried") from e
            last = e
            time.sleep(5 * (i + 1))
    raise OSError(f"{url}: {last}")


def slugs(raw_dir: str = RAW_DIR, do_download: bool = True) -> list[str]:
    """The reservoir slugs the statewide page links, cached beside the series."""
    path = os.path.join(raw_dir, "statewide.html")
    if do_download and not _recent(path):                 # a list from an earlier refresh is fetched again (round 5, step 42)
        os.makedirs(raw_dir, exist_ok=True)
        with open(path + ".part", "wb") as fh:
            fh.write(_get(STATEWIDE_URL))
        os.replace(path + ".part", path)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as fh:
        return sorted(set(SLUG_RE.findall(fh.read())))


def _alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def match_slugs(keys: list[str], slug_list: list[str]) -> dict[str, str]:
    """{store key: slug} where the slug without hyphens equals the key
    lowercased ('BoisDArc' ↔ 'bois-darc'); unmatched keys are left out."""
    by = {_alnum(s): s for s in slug_list}
    return {k: by[_alnum(k)] for k in keys if _alnum(k) in by}


def _recent(path: str) -> bool:
    return os.path.exists(path) and time.time() - os.path.getmtime(path) < REUSE_DAYS * 86400


def fetch_series(slug: str, raw_dir: str = RAW_DIR, do_download: bool = True, refresh: bool = False) -> str | None:
    """The series' path. Downloading, a copy older than REUSE_DAYS is fetched again, and a download that fails after its
    retries raises (round 5, step 42): the copy on disk is never passed off as today's read."""
    path = os.path.join(raw_dir, slug + ".csv")
    if do_download and (refresh or not _recent(path)):
        try:
            data = _get(SERIES_URL.format(slug=slug))
            if b"date,water_level" not in data:
                raise ValueError("not a series file")
            os.makedirs(raw_dir, exist_ok=True)
            with open(path + ".part", "wb") as fh:
                fh.write(data)
            os.replace(path + ".part", path)
            time.sleep(PAUSE_S)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"{slug}: {exc}") from exc
    return path if os.path.exists(path) else None


def _num(s: str | None) -> float | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return None if v != v else v


def read_series(path: str) -> list[tuple[str, float | None, float | None]]:
    """[(date, percent_full or None, conservation_capacity or None)] in date order."""
    rows = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    for rec in csv.DictReader(lines):
        d = (rec.get("date") or "").strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            continue
        rows.append((d, _num(rec.get("percent_full")), _num(rec.get("conservation_capacity"))))
    rows.sort()
    return rows


def _extreme(pts, low: bool) -> dict | None:
    if not pts:
        return None
    d, p = (min if low else max)(pts, key=lambda t: (t[1], t[0]) if low else (t[1], -int(t[0].replace("-", ""))))
    return {"percent_full": p, "date": d}


def summarize(rows: list[tuple[str, float | None, float | None]]) -> dict | None:
    """The compact history of one series, or None for an empty file."""
    if not rows:
        return None
    pts = [(d, p) for d, p, _ in rows if p is not None]
    caps = [c for _, _, c in rows if c is not None]
    out = {"first": rows[0][0], "last": rows[-1][0], "readings": len(rows), "readings_with_percent": len(pts),
           "capacity_first": caps[0] if caps else None, "capacity_last": caps[-1] if caps else None}
    if not pts:
        return out
    out["record_low"] = _extreme(pts, True)
    out["record_high"] = _extreme(pts, False)
    out["median_percent_full"] = round(statistics.median(p for _, p in pts), 1)
    last = _dt.date.fromisoformat(rows[-1][0])
    start = last.replace(year=last.year - RECENT_YEARS).isoformat()
    recent = [(d, p) for d, p in pts if d >= start]
    if recent:
        n = len(recent)
        out["recent"] = {"from": start, "to": rows[-1][0], "readings": n,
                         "share_below_50": round(sum(1 for _, p in recent if p < 50) / n, 3),
                         "share_below_25": round(sum(1 for _, p in recent if p < 25) / n, 3),
                         "low": _extreme(recent, True), "median_percent_full": round(statistics.median(p for _, p in recent), 1)}
    years = {}
    for d, p in pts:
        years.setdefault(int(d[:4]), []).append(p)
    out["years"] = [[y, len(v), min(v), round(statistics.median(v), 1), max(v)] for y, v in sorted(years.items())]
    return out


def build(out_path: str = OUT_PATH, do_download: bool = True, refresh: bool = False, raw_dir: str = RAW_DIR) -> dict:
    with open(RESERVOIRS, encoding="utf-8") as fh:
        keys = [r["key"] for r in json.load(fh).get("reservoirs", [])]
    slug_list = slugs(raw_dir, do_download)
    mapping = match_slugs(keys, slug_list)
    unmatched = sorted(set(keys) - set(mapping))
    res, missing, empty, failed = {}, [], [], []
    for key in sorted(mapping):
        try:
            path = fetch_series(mapping[key], raw_dir, do_download, refresh)
        except RuntimeError as exc:
            failed.append(f"{key} ({exc})")
            continue
        if path is None:
            missing.append(key)
            continue
        s = summarize(read_series(path))
        if s is None:
            empty.append(key)
            continue
        s["slug"] = mapping[key]
        res[key] = s
    if failed:
        # A reservoir whose series failed is never left out of a store that says it was read today (round 5, step 42).
        raise SystemExit(f"{len(failed)} series did not download: {'; '.join(failed)}. The store on disk is kept; "
                         "the ones read are cached, so a re-run fetches only these.")
    firsts = sorted(s["first"] for s in res.values())
    lasts = sorted(s["last"] for s in res.values())
    meta = {"version": VERSION, "retrieved": _dt.date.today().isoformat(),
            "source": SERIES_URL.format(slug="<slug>"), "slugs_from": STATEWIDE_URL, "methodology": METHOD_URL,
            "reservoirs": len(res), "with_percent": sum(1 for s in res.values() if s.get("record_low")),
            "readings": sum(s["readings"] for s in res.values()),
            "earliest": firsts[0] if firsts else None, "latest": lasts[-1] if lasts else None,
            "recent_years": RECENT_YEARS, "unmatched_keys": unmatched, "missing_series": missing, "empty_series": empty,
            "units": "percent_full is TWDB's conservation storage over the conservation capacity in effect on the date; "
                     "capacities in acre-feet; shares are of readings, daily in recent decades and sparser early on",
            "note": "TWDB's disclaimer heads every file: best estimates from measured elevation, no warranty; "
                    "capacities are restated after volumetric surveys, so early and late percentages can rest on different surveys"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "reservoirs": res}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download, refresh=a.refresh)
    print(f"{m['reservoirs']} reservoirs ({m['with_percent']} with a percent-full record), {m['readings']:,} readings, "
          f"{m['earliest']} to {m['latest']}; unmatched {m['unmatched_keys']}, missing {m['missing_series']} → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

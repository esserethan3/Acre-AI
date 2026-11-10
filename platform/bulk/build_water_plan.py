#!/usr/bin/env python3
"""TWDB 2022 State Water Plan by county → data/water/water_plan.json.

What. The State Water Plan viewer publishes the plan's statewide tables
as CSV: for every water user group (a city, utility, county-other,
irrigation, manufacturing, mining, steam-electric or livestock group,
split by county and region where it spans them) the projected demand,
existing supply by source, identified need (demand beyond existing
supply) and population for each decade 2020–2070, in acre-feet per year.
This builder sums them by county and water-use type, keeps each county's
largest identified needs by group, and records the plan and the read date.

What it is not. Planning projections adopted by the regional planning
groups and TWDB — a statement of what the plan expects groups to need,
not a permit, a supply available to any parcel, or a finding about it;
a county with no identified need is a county whose groups project
supply to meet demand under the plan's drought-of-record assumptions.
The site line (waterplan.py) says so.

Sources (read 2026-09-16; the 2027 plan's draft tables also exist there
and are not carried until adopted):
  https://2022.texasstatewaterplan.org/download/statewide/2022/{needs,demands,existing,population}.csv

Usage:
  python3 platform/bulk/build_water_plan.py [--no-download]
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import os
import sys
import urllib.request

VERSION = "water-plan-2022-1"
PLAN = "2022 State Water Plan"
UA = "Mozilla/5.0 (ACRE AI; state water plan)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "water_plan.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "swp")
BASE = "https://2022.texasstatewaterplan.org/download/statewide/2022/{table}.csv"
TABLES = ("needs", "demands", "existing", "population")
DECADES = (2020, 2030, 2040, 2050, 2060, 2070)
PREFIX = {"needs": "N", "demands": "D", "existing": "WS", "population": "P"}
TOP = 3


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8-sig", "replace")


def _cached(path: str, url: str, do_download: bool) -> str:
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, encoding="utf-8-sig") as fh:
            return fh.read()
    if not do_download:
        return ""
    text = _get(url)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".part", path)
    return text


def rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text))) if text else []


def _num(v) -> float:
    try:
        return float(str(v).replace(",", "")) if v not in (None, "") else 0.0
    except ValueError:
        return 0.0


def _county(v) -> str:
    return " ".join(w.capitalize() for w in str(v or "").strip().lower().split())


def summarize(needs: list[dict], demands: list[dict], existing: list[dict], population: list[dict]) -> dict:
    """{county: {"demand": {type: {decade: af}}, "need": {...}, "supply": {...},
    "population": {decade: n}, "top_needs": {decade: [{name, type, af}]}}}"""
    out: dict = {}

    def bucket(c):
        return out.setdefault(c, {"demand": {}, "need": {}, "supply": {}, "population": {}, "top_needs": {}})

    def add(kind, key, r):
        c = _county(r.get("WugCounty"))
        if not c:
            return
        t = str(r.get("WugType") or "").strip().upper() or "UNKNOWN"
        b = bucket(c)[kind]
        for d in DECADES:
            b.setdefault(t, {})[str(d)] = round(b.get(t, {}).get(str(d), 0.0) + _num(r.get(f"{key}{d}")), 1)

    for r in demands:
        add("demand", "D", r)
    for r in needs:
        add("need", "N", r)
    for r in existing:
        add("supply", "WS", r)
    for r in population:
        c = _county(r.get("WugCounty"))
        if not c:
            continue
        b = bucket(c)["population"]
        for d in DECADES:
            b[str(d)] = int(round(b.get(str(d), 0) + _num(r.get(f"P{d}"))))
    for r in needs:
        c = _county(r.get("WugCounty"))
        if not c:
            continue
        for d in (2030, 2070):
            v = _num(r.get(f"N{d}"))
            if v > 0:
                bucket(c)["top_needs"].setdefault(str(d), []).append({"name": str(r.get("EntityName") or "").strip(), "type": str(r.get("WugType") or "").strip().upper(), "af": round(v, 1)})
    for c, b in out.items():
        for d, lst in b["top_needs"].items():
            lst.sort(key=lambda e: (-e["af"], e["name"]))
            b["top_needs"][d] = lst[:TOP]
        for kind in ("demand", "need", "supply"):
            b[kind]["TOTAL"] = {str(d): round(sum(v.get(str(d), 0.0) for t, v in b[kind].items() if t != "TOTAL"), 1) for d in DECADES}
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    tabs = {t: rows(_cached(os.path.join(raw_dir, f"2022_{t}.csv"), BASE.format(table=t), do_download)) for t in TABLES}
    if not all(tabs.values()):
        raise SystemExit("a plan table could not be read; nothing written")
    counties = summarize(tabs["needs"], tabs["demands"], tabs["existing"], tabs["population"])
    meta = {"version": VERSION, "plan": PLAN, "retrieved": _dt.date.today().isoformat(), "source": BASE, "decades": list(DECADES), "units": "acre-feet per year; population in people",
            "counties": len(counties), "water_user_groups": len(tabs["demands"]), "rows": {t: len(v) for t, v in tabs.items()},
            "note": "planning projections by water user group summed by county; a need is demand beyond existing supply under the plan's assumptions — not a permit, not supply available to a parcel"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "counties": counties}, fh, separators=(",", ":"), sort_keys=True)
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(do_download=not a.no_download)
    print(f"{PLAN}: {m['counties']} counties from {m['water_user_groups']:,} water user group rows → {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""A State Water Plan cycle's data summary workbook (TWDB Regional Water
Planning Database) → data/water/swp_<cycle>.json, one document per cycle.

What. TWDB publishes one Excel workbook per state water plan cycle
(2027StateWaterPlanDataSummaryWorkbook_v1.zip, 2022…_v4.zip) with the
planning database's summaries: every water user group's projected
population and demand by decade, its existing supply and its need or
surplus, each recommended and alternative water management strategy with
the supply it provides by decade and its unit cost, the infrastructure
projects behind the strategies with their sponsors and capital costs, the
existing sources with their availability by decade, and the wholesale
contracts. Rows are split by county (a group that spans counties appears
once per county with that county's share), so a county roll-up is a sum of
the county rows. This builder keeps per county: population and demand by
decade and use type; existing supply, need and surplus by decade; strategy
supply by decade and strategy type; the largest strategies; the projects
that serve a group in the county (count, capital cost, the largest); the
sources sited in the county with their availability; and the workbook's
own version statement, so a cycle is never mistaken for another.

What it is not. A plan projection is the region's planning figure, not a
measurement, a permit or a commitment to any parcel; a need is demand
beyond existing supply under drought-of-record conditions as the plan
defines them; a strategy supply is what a plan says a strategy would
provide if built; a project's capital cost is the plan's estimate and a
project serving several counties is listed under each without splitting
its cost. The site line (waterplan.py) says so.

Units. Volumes are acre-feet per year and costs are dollars, as the
workbook's WorksheetColumnDescriptions state; both are recorded in meta.

Source (read 2026-09-16):
  https://www.twdb.texas.gov/waterplanning/data/rwp-database/index.asp
  …/doc/2027StateWaterPlanDataSummaryWorkbook_v1.zip  (from the 2026 Board-adopted regional water plans)
  …/doc/2022StateWaterPlanDataSummaryWorkbook_v4.zip

Usage:
  python3 platform/bulk/build_swp_workbook.py --cycle 2027 [--no-download]
  python3 platform/bulk/build_swp_workbook.py --cycle 2022 [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import io
import json
import os
import re
import sys
import urllib.request
import zipfile
from collections import defaultdict

VERSION = "swp-workbook-1"
UA = "Mozilla/5.0 (ACRE AI; state water plan workbook)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW_DIR = os.path.join(ROOT, "data", "water", "raw", "swp")
PAGE = "https://www.twdb.texas.gov/waterplanning/data/rwp-database/index.asp"
FILES = {"2027": "2027StateWaterPlanDataSummaryWorkbook_v1.zip", "2022": "2022StateWaterPlanDataSummaryWorkbook_v4.zip"}
DECADES = ("2030", "2040", "2050", "2060", "2070", "2080")
TOP = 6


def out_path(cycle: str) -> str:
    return os.path.join(ROOT, "data", "water", f"swp_{cycle}.json")


def _fetch(cycle: str, do_download: bool) -> str:
    name = FILES[cycle]
    path = os.path.join(RAW_DIR, name)
    if not os.path.exists(path):
        if not do_download:
            raise FileNotFoundError(path)
        os.makedirs(RAW_DIR, exist_ok=True)
        req = urllib.request.Request(PAGE.rsplit("/", 1)[0] + "/doc/" + name, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=600) as resp, open(path + ".part", "wb") as fh:
            fh.write(resp.read())
        os.replace(path + ".part", path)
    return path


def _norm(h) -> str:
    return re.sub(r"\s+", " ", str(h or "")).strip()


def sheets(zip_path: str) -> tuple[dict, dict]:
    """{sheet: (columns, rows)} for the data sheets, plus {sheet: version text}."""
    import openpyxl
    z = zipfile.ZipFile(zip_path)
    member = next(i for i in z.infolist() if i.filename.lower().endswith(".xlsx"))
    wb = openpyxl.load_workbook(io.BytesIO(z.read(member)), read_only=True)
    out, notes = {}, {}
    for ws in wb.worksheets:
        it = ws.iter_rows(values_only=True)
        if ws.title in ("WorkbookOverview", "WorkbookVersionInfo", "AcronymList"):
            notes[ws.title] = [" | ".join(str(c) for c in r if c is not None) for r in it if any(c is not None for c in r)]
            continue
        hdr = None
        rows = []
        for i, r in enumerate(it):
            if i < 3:
                continue
            if hdr is None:
                hdr = [_norm(c) for c in r]
                continue
            if any(c is not None for c in r):
                rows.append(dict(zip(hdr, r)))
        out[ws.title] = (hdr or [], rows)
    return out, notes


def _f(v) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return 0.0
    return x if x == x else 0.0


def _dec(row: dict, prefix: str) -> dict:
    """{decade: value} for the columns whose name starts with prefix."""
    got = {}
    for k, v in row.items():
        if k.startswith(prefix):
            m = re.search(r"(20[3-8]0)$", k)
            if m:
                got[m.group(1)] = _f(v)
    return got


def _add(acc: dict, vals: dict) -> None:
    for d, v in vals.items():
        acc[d] = round(acc.get(d, 0.0) + v, 1)


def county_key(v) -> str | None:
    s = _norm(v)
    return s if s and s.lower() not in ("none", "reservoir", "multiple", "statewide") else None


def summarize(data: dict) -> dict:
    """Per-county roll-ups from the sheets. Every figure is a sum of the
    county's split rows; the source rows keep the county the source is
    sited in."""
    by: dict = defaultdict(lambda: {"population": {}, "demand": {}, "demand_by_type": {}, "existing_supply": {}, "need": {}, "surplus": {},
                                    "wugs": 0, "wugs_with_need": 0, "strategy_supply": {}, "strategy_supply_alternative": {},
                                    "strategy_by_type": {}, "strategies": [], "projects": {}, "sources": [], "source_availability": {}})
    cols, rows = data.get("WUGPopulation&Demand", ([], []))
    for r in rows:
        c = county_key(r.get("WUG Split County"))
        if not c:
            continue
        s = by[c]
        s["wugs"] += 1
        _add(s["population"], _dec(r, "Projected Population"))
        dem = _dec(r, "Projected Water Demand")
        _add(s["demand"], dem)
        t = _norm(r.get("WUG Type")) or "unstated"
        _add(s["demand_by_type"].setdefault(t, {}), dem)
    cols, rows = data.get("WUGSurplus&Need", ([], []))
    for r in rows:
        c = county_key(r.get("WUG Split County"))
        if not c:
            continue
        s = by[c]
        _add(s["existing_supply"], _dec(r, "Existing WUG Supply Total"))
        _add(s["need"], _dec(r, "Water Supply Need Only"))
        ns = _dec(r, "Water Supply Need (-)/Surplus (+)")
        _add(s["surplus"], {d: max(v, 0.0) for d, v in ns.items()})
        if str(r.get("WUG has a water supply need in at least one planning decade?") or "").strip().lower().startswith("y"):
            s["wugs_with_need"] += 1
    cols, rows = data.get("WMSSupply", ([], []))
    strat: dict = defaultdict(dict)
    for r in rows:
        c = county_key(r.get("WUG Split County"))
        if not c:
            continue
        s = by[c]
        sup = _dec(r, "Strategy Supply")
        rec = _norm(r.get("WMS Recommendation Type")).lower()
        if rec == "recommended":
            _add(s["strategy_supply"], sup)
            t = _norm(r.get("State Water Plan WMS Type")) or "unstated"
            _add(s["strategy_by_type"].setdefault(t, {}), sup)
            key = (_norm(r.get("State Water Plan WMS Name")) or _norm(r.get("Planning Database WMS Name")), _norm(r.get("WMS Sponsor/Seller Name")))
            e = strat[c].setdefault(key, {"strategy": key[0], "sponsor": key[1], "type": t, "supply": {}, "source_type": _norm(r.get("Source Type")),
                                          "salinity": _norm(r.get("Salinity Type"))})
            _add(e["supply"], sup)
        else:
            _add(s["strategy_supply_alternative"], sup)
    for c, d in strat.items():
        by[c]["strategies"] = sorted(d.values(), key=lambda e: -max(e["supply"].get("2080", 0.0), e["supply"].get("2030", 0.0)))[:TOP]
    cols, prows = data.get("WMSInfrastructureProjects", ([], []))
    proj = {}
    for r in prows:
        pid = _norm(r.get("WMS Project Id"))
        if pid:
            proj[pid] = {"name": _norm(r.get("Project Name")), "sponsors": _norm(r.get("List of Project Sponsors")).strip(", "),
                         "capital_cost": _f(r.get("Capital Cost")), "online": _norm(r.get("Online Decade")),
                         "recommendation": _norm(r.get("Project Recommendation Type")), "region": _norm(r.get("Project Sponsor Region"))}
    cols, rows = data.get("WMSSupply&ProjectRelationships", ([], []))
    seen: dict = defaultdict(set)
    for r in rows:
        c = county_key(r.get("WUG Split County"))
        pid = _norm(r.get("WMS Project Id"))
        if not c or c not in by or pid not in proj or pid in seen[c]:
            continue                              # a county with no WUG rows is not created from a project link
        seen[c].add(pid)
        p = proj[pid]
        s = by[c]["projects"]
        if p["recommendation"].lower() == "recommended":
            s["count"] = s.get("count", 0) + 1
            s["capital_cost"] = round(s.get("capital_cost", 0.0) + p["capital_cost"], 0)
        else:
            s["alternative_count"] = s.get("alternative_count", 0) + 1
        s.setdefault("largest", []).append(dict(p, id=pid))
    for c in by:
        L = by[c]["projects"].get("largest") or []
        by[c]["projects"]["largest"] = sorted([p for p in L if p["recommendation"].lower() == "recommended"], key=lambda p: -p["capital_cost"])[:TOP]
    cols, rows = data.get("ExistingSourceTotalAvailability", ([], []))
    for r in rows:
        c = county_key(r.get("Source County"))
        if not c:
            continue
        s = by[c]
        av = _dec(r, "Source Total Availability")
        t = f"{_norm(r.get('Source Type'))} · {_norm(r.get('Salinity Type'))}".strip(" ·")
        _add(s["source_availability"].setdefault(t, {}), av)
        s["sources"].append({"source": _norm(r.get("Source Name")), "type": _norm(r.get("Source Type")), "subtype": _norm(r.get("Source Subtype")),
                             "salinity": _norm(r.get("Salinity Type")), "availability": av, "method": _norm(r.get("Methodology Used to Determine Availability Volumes"))[:120]})
    for c in by:
        by[c]["sources"] = sorted(by[c]["sources"], key=lambda e: -e["availability"].get("2030", 0.0))[:TOP]
    return {c: dict(v) for c, v in sorted(by.items())}


def units(data: dict) -> dict:
    cols, rows = data.get("WorksheetColumnDescriptions", ([], []))
    out = {}
    for r in rows:
        name, desc = _norm(r.get("Worksheet Column Name")), _norm(r.get("Worksheet Column Description"))
        if any(w in name for w in ("Demand 2030", "Supply 2030", "Need (-)/Surplus (+) 2030", "Capital Cost", "Availability 2030", "Unit Cost 2030")):
            out[name] = desc[:240]
    return out


def build(cycle: str, do_download: bool = True) -> dict:
    zip_path = _fetch(cycle, do_download)
    data, notes = sheets(zip_path)
    counties = summarize(data)
    # The version sheet lists every version; the highest number is the file on hand.
    vers = [(int(m.group(1)), m.group(2).strip()) for line in notes.get("WorkbookVersionInfo", [])
            for m in [re.match(r"\s*(\d+)\s*\|\s*(.+)", line)] if m]
    vers.sort()
    stmt = vers[-1] if vers else None
    meta = {"version": VERSION, "cycle": cycle, "retrieved": _dt.date.today().isoformat(), "source_page": PAGE, "file": FILES[cycle],
            "workbook_version": stmt[0] if stmt else None, "workbook_version_statement": (stmt[1] if stmt else "")[:400],
            "workbook_versions": [f"{n}: {t[:200]}" for n, t in vers],
            "sheets": {k: len(v[1]) for k, v in data.items()}, "counties": len(counties), "decades": list(DECADES),
            "units": {"volumes": "acre-feet per year", "costs": "dollars", "as_stated": units(data)},
            "note": ("Planning figures from the regional water plans TWDB compiles: projected population and demand, existing supply, need, "
                     "recommended strategy supply, the projects behind the strategies and their capital costs, existing sources and their "
                     "availability, each summed over the county's split rows. Not a measurement, a permit or a commitment to any parcel; "
                     "a project serving several counties is listed under each without splitting its cost.")}
    path = out_path(cycle)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "counties": counties}, fh, separators=(",", ":"))
    os.replace(path + ".tmp", path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cycle", default="2027", choices=sorted(FILES))
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    m = build(a.cycle, do_download=not a.no_download)
    print(f"{a.cycle} plan workbook v{m['workbook_version']}: {m['counties']} counties, sheets {m['sheets']} → {out_path(a.cycle)}")
    print(f"  {m['workbook_version_statement'][:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

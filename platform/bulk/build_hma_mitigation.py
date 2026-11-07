#!/usr/bin/env python3
"""
build_hma_mitigation — FEMA Hazard Mitigation Assistance flood work per Texas county, from OpenFEMA:

    python3 platform/bulk/build_hma_mitigation.py [--raw DIR]

    data/water/hma_mitigation.json   {"meta": …, "columns": […], "activities": […],
                                      "counties": {county FIPS: {activity: [funded, completed, building locations,
                                                                            federal dollars obligated, first FY, last FY]}}}

Public domain (FEMA OpenFEMA, HmaSubapplications v2: every subapplication a Texas city, county, district or state agency
filed under FEMA's Hazard Mitigation Grant Program, Flood Mitigation Assistance, Pre-Disaster Mitigation, BRIC and the
programs before them). Four of its mitigation activities are counted: acquisition (a buyout: the community buys the
flood-prone property, removes the building and keeps the land as open space for good, 44 CFR 80.19), elevation,
floodproofing and flood control. A subapplication counts as funded once FEMA approved, obligated or awarded it or the
subrecipient accepted the subaward, and as completed once it is closed or its closeout has begun. Nothing about the
subapplicant, the property owners or the addresses is read: only the fiscal year, the status, the activity, the
benefiting counties, the building locations and the federal dollars obligated.

THE COUNTIES. FEMA lists a subapplication's benefiting counties as free text, delimited by semicolons. A list naming
only Texas counties counts in each, so a subapplication naming three counties counts in all three. "Statewide" and
"Texas" name no county. A list that also names a county outside Texas (Riverside, Chickasaw and Snohomish appear on
Texas subapplications) is not placed at all, since its Texas names cannot be trusted either; it is counted apart. The
building locations are FEMA's: for its older systems (eGrants, NEMIS) the count may include vacant land.

Reads under netrule.py: a 403 or 407 stops the build, never retried, and the rows are held to OpenFEMA's own count for
the query. The store is dated by OpenFEMA's own record of its last refresh of the file (lastDataSetRefresh).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_flood_plan_projects import ALIASES, county_names     # noqa: E402
from netrule import counted, retry                                # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "hma_mitigation.json")
DATASET = "HmaSubapplications"
VERSION = 2
API = f"https://www.fema.gov/api/open/v{VERSION}/{DATASET}"
DATASETS = "https://www.fema.gov/api/open/v1/DataSets"
UA = "Mozilla/5.0 (ACRE AI; FEMA hazard mitigation)"
FIELDS = ("id", "fiscalYear", "status", "benefitingCounties", "primaryActivity", "numberBuildingLocations",
          "totalObligatedAmount")
PAGE = 1000
PAUSE = 0.5
FLOOR = 4000                 # fewer Texas subapplications than this is a broken read: 4,515 on 2026-11-07
ACTIVITIES = {"Acquisition": "acquisition", "Elevation": "elevation", "Floodproofing": "floodproofing",
              "Flood control": "flood_control"}
COLUMNS = ["funded", "completed", "building_locations", "obligated", "first_fy", "last_fy"]
FUNDED = {"Approved", "Obligated", "Awarded", "Subaward Accepted", "Closeout Initiated", "Closed"}
COMPLETED = {"Closeout Initiated", "Closed"}
NO_COUNTY = {"statewide", "texas", "state of texas"}


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = resp.read()
        length = resp.headers.get("Content-Length")
    if length is not None and len(body) != int(length):
        raise OSError(f"{len(body):,} of {int(length):,} bytes")
    return body


def _json(url: str) -> dict:
    return retry(lambda: json.loads(_get(url).decode("utf-8")), url, pause=10.0)


def cached(name: str, fetch, raw: str | None):
    """fetch()'s answer, read from raw/name when a cache directory is given and holds it; written whole or not at all."""
    p = os.path.join(raw, name) if raw else None
    if p and os.path.exists(p) and os.path.getsize(p) > 0:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    d = fetch()
    if p:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p + ".part", "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        os.replace(p + ".part", p)
    return d


def dataset_refreshed(raw: str | None) -> str:
    """OpenFEMA's own record of when it last refreshed the subapplications (the DataSets entry's lastDataSetRefresh)."""
    url = DATASETS + "?" + urllib.parse.urlencode({"$filter": f"name eq '{DATASET}'",
                                                   "$select": "name,version,lastDataSetRefresh"})
    d = cached("dataset.json", lambda: _json(url), raw) or {}
    rows = [r for r in d.get("DataSets") or [] if r.get("name") == DATASET and r.get("version") == VERSION]
    if len(rows) != 1 or not rows[0].get("lastDataSetRefresh"):
        raise RuntimeError("OpenFEMA's DataSets record for the HMA subapplications is missing or doubled; nothing is written")
    return str(rows[0]["lastDataSetRefresh"])


def subapplications(raw: str | None) -> list[dict]:
    """Every subapplication a Texas subapplicant filed, the fields above, paged by id and held to OpenFEMA's count."""
    def fetch():
        got, skip, total = [], 0, None
        while True:
            d = _json(API + "?" + urllib.parse.urlencode({"$filter": "subapplicantStateAbbreviation eq 'TX'",
                                                          "$select": ",".join(FIELDS), "$orderby": "id", "$top": PAGE,
                                                          "$skip": skip, "$inlinecount": "allpages"}))
            page = d.get(DATASET) or []
            total = int((d.get("metadata") or {}).get("count") or 0) if total is None else total
            got += [{f: r.get(f) for f in FIELDS} for r in page]
            skip += PAGE
            if not page or skip >= total:
                break
            time.sleep(PAUSE)
        counted(len(got), total, "OpenFEMA's Texas HMA subapplications")
        return {"count": total, "rows": got}
    d = cached("subapplications.json", fetch, raw)
    counted(len(d["rows"]), d["count"], "the cached Texas HMA subapplications")
    return d["rows"]


def place(field, names: dict[str, str]) -> tuple[list[str], str]:
    """A subapplication's benefiting counties -> (county FIPS codes, how): 'county', 'statewide', 'unplaced' (a name
    that is no Texas county) or 'none'."""
    parts = [re.sub(r"\s+county$", "", " ".join(p.split()), flags=re.I).strip().lower()
             for p in str(field or "").split(";")]
    parts = [ALIASES.get(p, p).lower() for p in parts if p]
    if not parts:
        return [], "none"
    if any(p not in names and p not in NO_COUNTY for p in parts):
        return [], "unplaced"
    fips = sorted({names[p] for p in parts if p in names})
    return (fips, "county") if fips else ([], "statewide")


def tally(rows: list[dict], names: dict[str, str]) -> tuple[dict, dict]:
    """({county FIPS: {activity: [funded, completed, building locations, obligated, first FY, last FY]}}, counts)."""
    counties: dict = {}
    how_n = {"county": 0, "statewide": 0, "unplaced": 0, "none": 0}
    funded_how = dict.fromkeys(how_n, 0)
    funded_n = {k: 0 for k in ACTIVITIES.values()}
    for r in rows:
        act = ACTIVITIES.get(str(r.get("primaryActivity") or ""))
        if not act:
            continue
        fips, how = place(r.get("benefitingCounties"), names)
        how_n[how] += 1
        status = str(r.get("status") or "")
        if status not in FUNDED:
            continue
        funded_n[act] += 1
        funded_how[how] += 1
        fy = r.get("fiscalYear")
        for f in fips:
            a = counties.setdefault(f, {}).setdefault(act, [0, 0, 0, 0.0, None, None])
            a[0] += 1
            a[1] += 1 if status in COMPLETED else 0
            a[2] += int(r.get("numberBuildingLocations") or 0)
            a[3] = round(a[3] + float(r.get("totalObligatedAmount") or 0), 2)
            if isinstance(fy, int):
                a[4] = fy if a[4] is None else min(a[4], fy)
                a[5] = fy if a[5] is None else max(a[5], fy)
    order = list(ACTIVITIES.values())
    counties = {f: {k: v[k] for k in order if k in v} for f, v in sorted(counties.items())}
    counts = {"subapplications": len(rows), "flood_work": sum(how_n.values()), "placed_by_county": how_n,
              "funded": funded_n, "funded_placed_by_county": funded_how, "counties": len(counties)}
    return counties, counts


def build(raw: str | None = None, out_path: str = OUT) -> dict:
    read = datetime.now(timezone.utc)
    refreshed = dataset_refreshed(raw)
    rows = subapplications(raw)
    if len(rows) < FLOOR:
        raise RuntimeError(f"{len(rows):,} Texas HMA subapplications, fewer than {FLOOR:,}; nothing is written")
    counties, counts = tally(rows, county_names())
    meta = {
        "source": f"FEMA OpenFEMA — Hazard Mitigation Assistance subapplications ({DATASET} v{VERSION}), Texas "
                  "subapplicants, public domain",
        "url": API,
        "retrieved": read.date().isoformat(),
        "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_as_of": refreshed[:10],
        "dataset_refreshed": refreshed,
        "counts": counts,
        "funded_statuses": sorted(FUNDED),
        "completed_statuses": sorted(COMPLETED),
        "notes": [
            "Counts per county only; no subapplicant, owner or address is read or kept.",
            "A subapplication naming several Texas counties counts in each; one naming a county outside Texas is not "
            "placed; Statewide names no county.",
            "Building locations are FEMA's count; for its older systems (eGrants, NEMIS) it may include vacant land.",
            "A bought-out property's land is kept as open space for good (44 CFR 80.19).",
        ],
    }
    doc = {"meta": meta, "columns": COLUMNS, "activities": list(ACTIVITIES.values()), "counties": counties}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(tmp, out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="FEMA Hazard Mitigation Assistance flood work per Texas county")
    ap.add_argument("--raw", help="cache directory for OpenFEMA's answers (read from it when they are there)")
    a = ap.parse_args(argv)
    m = build(a.raw)
    c = m["counts"]
    print(f"OpenFEMA HMA subapplications, Texas → {OUT}: {c['subapplications']:,} read, {c['flood_work']:,} flood "
          f"work ({c['placed_by_county']}), funded {c['funded']}, {c['counties']} counties")
    return 0


if __name__ == "__main__":
    sys.exit(main())

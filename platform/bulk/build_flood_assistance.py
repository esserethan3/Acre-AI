#!/usr/bin/env python3
"""FEMA's disaster assistance registrations with flood damage in Texas, counted per census tract
→ data/water/flood_assistance.json.

WHAT IT IS. When a disaster declaration opens FEMA's Individuals and Households Program in a county, people whose homes
were hit register for help, and FEMA's inspectors visit many of them. OpenFEMA publishes every valid registration,
without names or addresses: the census block group of the damaged dwelling, whether flood damage was recorded, the
depth of the water that affected the dwelling in inches, whether the home was destroyed, and more. This builder reads
Texas's major disasters since fiscal 2015 that were declared for floods, hurricanes, tropical or coastal storms, severe
storms or a dam or levee break and opened the program somewhere, with the counties each opened it in. For each it reads
the registrations with flood damage recorded and counts them per census tract (the block group's first 11 digits):
- the registrations with flood damage;
- those with the water's depth recorded, and with 1, 2 and 4 ft or more;
- those whose home was destroyed.

On 2026-11-07: 14 disasters, from the May 2015 floods to the July 2026 floods, and 281,000 registrations with flood
damage, 193,618 of them after Hurricane Harvey. The July 2026 floods (DR-4935, declared 2026-09-01) had none recorded
yet: OpenFEMA held 632 of their registrations, none yet marked with flood damage or placed in a block group. A disaster
with none recorded is kept as pending, and the reader says it is not yet counted rather than that a tract had none.

THE TWO CENSUS VINTAGES. FEMA files a disaster's registrations on the census geography of its day: 2010 block groups
for the disasters through 2019, 2020 block groups for those from 2024 (each row says which, and the build stops on a
disaster filed on both). A parcel's tract is a 2020 tract, so the builder keeps the Census Bureau's 2020-to-2010 tract
relationship file for Texas: for each 2020 tract, the 2010 tracts holding its land and the share of it each holds. The
reader counts a disaster filed on 2010 geography on the 2010 tracts covering the parcel's tract, and says so.

WHAT IT IS NOT. A registration is a household that applied for help, not every flooded home, and none of it is this
parcel: renters and owners register alike, insured households often do not, and a tract is thousands of homes. A depth
is the water FEMA recorded at the dwelling, not on the land. 1,561 registrations carry no Texas block group and count
in no tract; 67 lie in a tract outside the counties their disaster opened the program in, and count there.

Source: https://www.fema.gov/api/open/v2/IndividualsAndHouseholdsProgramValidRegistrations and DisasterDeclarationsSummaries
(public domain under OpenFEMA's terms of use);
https://www2.census.gov/geo/docs/maps-data/data/rel2020/tract/tab20_tract20_tract10_st48.txt (public domain, U.S. Census
Bureau). Reads under netrule.py: a 403 or 407 stops the build, never retried; every disaster's rows are held to
OpenFEMA's own count for the same query, and the build stops if more than 1% of a disaster's placed registrations lie
outside the counties it opened the program in. The store is dated by OpenFEMA's own record of its last refresh of the
registrations (the DataSets entry's lastDataSetRefresh).

Usage:
  python3 platform/bulk/build_flood_assistance.py [--raw DIR]
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import counted, retry                                  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "flood_assistance.json")
OPENFEMA = "https://www.fema.gov/api/open/v2/"
REGISTRATIONS = "IndividualsAndHouseholdsProgramValidRegistrations"
DECLARATIONS = "DisasterDeclarationsSummaries"
DATASETS = "https://www.fema.gov/api/open/v1/DataSets"
RELATION = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/tract/tab20_tract20_tract10_st48.txt"
UA = "Mozilla/5.0 (ACRE AI; flood assistance)"
PAGE = 10000
SINCE_FY = 2015
INCIDENTS = ("Coastal Storm", "Dam/Levee Break", "Flood", "Hurricane", "Severe Storm", "Tropical Storm")
FIELDS = ("censusGeoid", "censusYear", "waterLevel", "destroyed")
COLUMNS = ["flooded", "depth_recorded", "depth_1ft", "depth_2ft", "depth_4ft", "destroyed"]
VINTAGES = (2010, 2020)
OUTSIDE_MAX = 0.01           # the share of a disaster's placed registrations allowed outside its designated counties
PAUSE = 0.2


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = resp.read()
        length = resp.headers.get("Content-Length")
    if length is not None and len(body) != int(length):
        raise OSError(f"{len(body):,} of {int(length):,} bytes")
    return body


def openfema(entity: str, params: dict) -> dict:
    url = OPENFEMA + entity + "?" + urllib.parse.urlencode(params)
    return retry(lambda: json.loads(_get(url).decode("utf-8")), url)


def cached(name: str, fetch, raw: str | None):
    """fetch()'s answer, read from raw/name when a cache directory is given and holds it; the cache is written whole
    or not at all."""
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
    """OpenFEMA's own record of when it last refreshed the registrations (the DataSets entry's lastDataSetRefresh)."""
    url = DATASETS + "?" + urllib.parse.urlencode({"$filter": f"name eq '{REGISTRATIONS}'",
                                                    "$select": "name,version,lastDataSetRefresh"})
    d = cached("dataset.json", lambda: retry(lambda: json.loads(_get(url).decode("utf-8")), url), raw) or {}
    rows = [r for r in d.get("DataSets") or [] if r.get("name") == REGISTRATIONS and r.get("version") == 2]
    if len(rows) != 1 or not rows[0].get("lastDataSetRefresh"):
        raise RuntimeError("OpenFEMA's DataSets record for the registrations is missing or doubled; nothing is written")
    return str(rows[0]["lastDataSetRefresh"])


def _fips(st, cty) -> str | None:
    st, cty = str(st or "").strip(), str(cty or "").strip()
    if not (st.isdigit() and cty.isdigit()) or int(cty) == 0:
        return None
    return f"{int(st):02d}{int(cty):03d}"


def disasters(raw: str | None) -> dict:
    """{disaster number: {"title", "incident", "declared", "began", "counties"}} for Texas's major disasters since
    SINCE_FY of the incident types in INCIDENTS, with the counties each opened the Individuals and Households Program in
    (OpenFEMA gives one row per designated area, and the program's flag per row)."""
    kinds = " or ".join(f"incidentType eq '{t}'" for t in INCIDENTS)
    params = {"$filter": (f"state eq 'TX' and declarationType eq 'DR' and ihProgramDeclared eq true and "
                          f"fyDeclared ge {SINCE_FY} and ({kinds})"),
              "$select": ("disasterNumber,declarationTitle,incidentType,declarationDate,incidentBeginDate,"
                          "fipsStateCode,fipsCountyCode"),
              "$top": 1000, "$inlinecount": "allpages"}
    d = cached("declarations.json", lambda: openfema(DECLARATIONS, params), raw) or {}
    rows = d.get(DECLARATIONS) or []
    counted(len(rows), int((d.get("metadata") or {}).get("count") or 0), "OpenFEMA's Texas declarations")
    out: dict = {}
    for r in rows:                                   # one row per designated county; the disaster's fields repeat
        if r.get("incidentType") not in INCIDENTS:
            continue
        info = out.setdefault(str(r["disasterNumber"]), {"title": " ".join(str(r["declarationTitle"]).split()),
                                                         "incident": r["incidentType"],
                                                         "declared": str(r["declarationDate"])[:10],
                                                         "began": str(r.get("incidentBeginDate") or "")[:10],
                                                         "counties": []})
        f = _fips(r.get("fipsStateCode"), r.get("fipsCountyCode"))
        if f and f.startswith("48") and f not in info["counties"]:
            info["counties"].append(f)
    for n, info in out.items():
        if not info["counties"]:
            raise RuntimeError(f"DR-{n} opened the program in no Texas county OpenFEMA names; nothing is written")
        info["counties"].sort()
    return dict(sorted(out.items(), key=lambda kv: kv[1]["declared"]))


def registrations(number: str, raw: str | None) -> list[list]:
    """[[censusGeoid, censusYear, waterLevel, destroyed], ...] for the disaster's registrations with flood damage,
    every row OpenFEMA counts for the same query."""
    def fetch():
        flt = f"disasterNumber eq {number} and floodDamage eq true"
        rows, skip, total = [], 0, None
        while True:
            d = openfema(REGISTRATIONS, {"$filter": flt, "$select": ",".join(("id",) + FIELDS), "$orderby": "id",
                                         "$top": PAGE, "$skip": skip, "$inlinecount": "allpages"})
            page = d.get(REGISTRATIONS) or []
            total = int((d.get("metadata") or {}).get("count") or 0) if total is None else total
            rows += [[r.get(f) for f in FIELDS] for r in page]
            skip += PAGE
            if not page or skip >= total:
                break
            time.sleep(PAUSE)
        counted(len(rows), total, f"OpenFEMA's flood-damaged registrations for DR-{number}")
        return {"count": total, "rows": rows}
    d = cached(f"registrations_{number}.json", fetch, raw) or {"count": 0, "rows": []}
    counted(len(d["rows"]), d["count"], f"the cached registrations for DR-{number}")
    return d["rows"]


def tally(rows: list[list]) -> tuple[dict, dict]:
    """({tract: [flooded, depth recorded, ≥1 ft, ≥2 ft, ≥4 ft, destroyed]}, {"rows", "unplaced", "vintages"})."""
    tracts: dict = {}
    unplaced, vintages = 0, {}
    for geoid, year, level, destroyed in rows:
        g = str(geoid or "")
        if not (len(g) == 12 and g.isdigit() and g.startswith("48")):
            unplaced += 1
            continue
        vintages[str(year)] = vintages.get(str(year), 0) + 1
        c = tracts.setdefault(g[:11], [0] * len(COLUMNS))
        lv = level if isinstance(level, (int, float)) else 0
        c[0] += 1
        c[1] += lv > 0
        c[2] += lv >= 12
        c[3] += lv >= 24
        c[4] += lv >= 48
        c[5] += destroyed is True
    return tracts, {"rows": len(rows), "unplaced": unplaced, "vintages": vintages}


def relation(raw: str | None) -> dict:
    """{2020 tract: [[2010 tract, the share of the 2020 tract's land it holds], ...]} for Texas, largest share first."""
    def fetch():
        return {"text": retry(lambda: _get(RELATION), RELATION).decode("utf-8-sig")}
    d = cached("tract20_tract10_st48.json", fetch, raw) or {}
    rows = list(csv.DictReader(io.StringIO(d.get("text") or ""), delimiter="|"))
    if not rows or {"GEOID_TRACT_20", "GEOID_TRACT_10", "AREALAND_TRACT_20", "AREALAND_PART"} - set(rows[0]):
        raise RuntimeError("the Census relationship file lacks its tract and land-area columns; nothing is written")
    out: dict = {}
    for r in rows:
        t20, t10 = r["GEOID_TRACT_20"], r["GEOID_TRACT_10"]
        land20, part = int(r["AREALAND_TRACT_20"] or 0), int(r["AREALAND_PART"] or 0)
        if not (t20.startswith("48") and t10.startswith("48")) or land20 <= 0 or part <= 0:
            continue
        out.setdefault(t20, []).append([t10, round(part / land20, 4)])
    for v in out.values():
        v.sort(key=lambda x: -x[1])
    return out


def build(raw: str | None = None, out_path: str = OUT) -> dict:
    read = datetime.now(timezone.utc)
    refreshed = dataset_refreshed(raw)
    dis = disasters(raw)
    if not dis:
        raise RuntimeError("no Texas flood disaster with individual assistance since 2015; nothing is written")
    tracts: dict = {}
    for n, info in dis.items():
        t, s = tally(registrations(n, raw))
        if len(s["vintages"]) > 1:
            raise RuntimeError(f"DR-{n}: registrations on census years {sorted(s['vintages'])}; nothing is written")
        year = int(next(iter(s["vintages"]))) if s["vintages"] else None
        if year is not None and year not in VINTAGES:
            raise RuntimeError(f"DR-{n}: census year {year}, not one of {VINTAGES}; nothing is written")
        placed = sum(c[0] for c in t.values())
        outside = sum(c[0] for tr, c in t.items() if tr[:5] not in info["counties"])
        if placed and outside / placed > OUTSIDE_MAX:
            raise RuntimeError(f"DR-{n}: {outside:,} of {placed:,} placed registrations lie outside the counties it "
                               "opened the program in; nothing is written")
        info.update({"census_year": year, "registrations": s["rows"], "unplaced": s["unplaced"],
                     "outside_counties": outside, "tracts": len(t), "pending": s["rows"] == 0})
        for tract, c in t.items():
            tracts.setdefault(tract, {})[n] = c
    rel = relation(raw)
    old = {t for t, by in tracts.items() if any(dis[n]["census_year"] == 2010 for n in by)}
    crosswalk = {t20: v for t20, v in rel.items() if any(t10 in old for t10, _s in v)}
    meta = {"source": "FEMA OpenFEMA, Individuals and Households Program valid registrations with flood damage recorded, "
                      "Texas, counted per census tract",
            "api": OPENFEMA + REGISTRATIONS, "relation": RELATION,
            "retrieved": read.date().isoformat(), "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_as_of": refreshed[:10], "dataset_refreshed": refreshed,
            "since_fy": SINCE_FY, "incidents": list(INCIDENTS), "columns": COLUMNS,
            "disasters": len(dis), "pending": [n for n, d in dis.items() if d["pending"]],
            "registrations": sum(d["registrations"] for d in dis.values()),
            "unplaced": sum(d["unplaced"] for d in dis.values()),
            "outside_counties": sum(d["outside_counties"] for d in dis.values()), "tracts": len(tracts),
            "note": ("a registration is a household that applied for help, not every flooded home, and none of it is a "
                     "parcel; a depth is the water FEMA recorded at the dwelling; a disaster filed on 2010 geography "
                     "is counted on the 2010 tracts covering a 2020 tract, through the Census relationship file"),
            "terms": "FEMA OpenFEMA, public domain under its terms of use; U.S. Census Bureau, public domain"}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "disasters": dis, "tracts": dict(sorted(tracts.items())),
                   "tract20_to_10": dict(sorted(crosswalk.items()))}, fh, separators=(",", ":"))
    os.replace(out_path + ".tmp", out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", help="cache directory for OpenFEMA's and the Census Bureau's answers (read from it when "
                                  "they are there)")
    a = ap.parse_args(argv)
    m = build(a.raw)
    print(f"{m['registrations']:,} flood-damaged registrations after {m['disasters']} disasters in {m['tracts']:,} "
          f"tracts ({m['unplaced']:,} unplaced, {len(m['pending'])} pending) → {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

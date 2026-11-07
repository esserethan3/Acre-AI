#!/usr/bin/env python3
"""
build_nfip_policies — NFIP flood-insurance policies in force per census tract, Texas, from OpenFEMA:

    python3 platform/bulk/build_nfip_policies.py [--raw DIR]

    data/facilities/nfip_policies.json   {"meta": …, "columns": ["policies", "insured_units", "rated_in_sfha"],
                                          "tracts": {2020 tract GEOID: [policies, insured units, rated in the SFHA]}}
                                          on the day OpenFEMA last refreshed its policies file

Public domain (FEMA OpenFEMA, NfipPolicies v3, the redacted policies file). A policy is in force on the day when it
took effect on or before it and terminates after it. Three of the file's fields are read: the census block group of
the insured address, the flood zone the policy was rated in, and the insured units it covers. Nothing about the
insured, the building or the premium is asked for. A tract's count is its insured buildings on the day, never this
parcel's insurance, and a tract with few policies may still flood: take-up outside the mapped floodplain is low.

THE CENSUS VINTAGE. FEMA places each policy in the block group of the insured address. In the 2026-09-09 file no Texas
policy in force carries a tract code that exists only in 2010 geography, so a parcel's 2020 tract reads its own count.
The builder counts those on 2010-only codes against the Census Bureau's relationship file (tract_vintage.py) and
writes nothing if they pass 1% of the policies, since the reader would miss them.

THE ZONE. ratedFloodZone is the zone the policy was rated in; an A or V zone is the Special Flood Hazard Area. The
file's current-map zone (floodZoneCurrent) is blank on a third of the 2026 policies, so it is not used.

THE SLICES. One whole-state query, sorted by id as paging needs, answers 503. So the builder asks month by month of
effective date, over the 36 months up to the day (a standard policy runs one year, a Group Flood Insurance Policy
three), each month paged by id and held to OpenFEMA's own count for it under netrule.py; a 403 or 407 stops the
build, never retried. The day is OpenFEMA's own record of its last refresh of the file (lastDataSetRefresh).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import FACILITIES                             # noqa: E402
from netrule import counted, retry                                  # noqa: E402
import tract_vintage                                                # noqa: E402

DATASET = "NfipPolicies"
API = f"https://www.fema.gov/api/open/v3/{DATASET}"
DATASETS = "https://www.fema.gov/api/open/v1/DataSets"
UA = "Mozilla/5.0 (ACRE AI; NFIP policies)"
FIELDS = ("censusGeoid", "ratedFloodZone", "policyCount")
COLUMNS = ["policies", "insured_units", "rated_in_sfha"]
PAGE = 10000
MONTHS_BACK = 36
PAUSE = 0.5
FLOOR = 400_000              # fewer Texas policies in force than this is a broken read: 537,911 on 2026-09-09
MAX_ON_2010_ONLY = 0.01      # the share of policies on 2010-only tract codes past which nothing is written


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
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
    """OpenFEMA's own record of when it last refreshed the policies file (the DataSets entry's lastDataSetRefresh)."""
    url = DATASETS + "?" + urllib.parse.urlencode({"$filter": f"name eq '{DATASET}'",
                                                   "$select": "name,version,lastDataSetRefresh"})
    d = cached("dataset.json", lambda: _json(url), raw) or {}
    rows = [r for r in d.get("DataSets") or [] if r.get("name") == DATASET and r.get("version") == 3]
    if len(rows) != 1 or not rows[0].get("lastDataSetRefresh"):
        raise RuntimeError("OpenFEMA's DataSets record for the policies is missing or doubled; nothing is written")
    return str(rows[0]["lastDataSetRefresh"])


def months(day: date, back: int = MONTHS_BACK) -> list[tuple[str, str]]:
    """[start, end) effective-date slices: each month from the first of the month `back` months before the day's, the
    last ending the day after the day."""
    y, m = day.year, day.month - back
    while m < 1:
        y, m = y - 1, m + 12
    out, a = [], date(y, m, 1)
    stop = date.fromordinal(day.toordinal() + 1)
    while a < stop:
        b = date(a.year + (a.month == 12), a.month % 12 + 1, 1)
        out.append((a.isoformat(), min(b, stop).isoformat()))
        a = b
    return out


def in_force(day: date, raw: str | None) -> list[list]:
    """[[censusGeoid, ratedFloodZone, policyCount], ...] for every Texas policy in force on the day: every row
    OpenFEMA counts for each month's query."""
    rows = []
    for a, b in months(day):
        flt = (f"propertyState eq 'TX' and policyEffectiveDate ge '{a}' and policyEffectiveDate lt '{b}' "
               f"and policyTerminationDate gt '{day.isoformat()}'")

        def fetch(flt=flt, a=a, b=b):
            got, skip, total = [], 0, None
            while True:
                d = _json(API + "?" + urllib.parse.urlencode({"$filter": flt, "$select": ",".join(("id",) + FIELDS),
                                                              "$orderby": "id", "$top": PAGE, "$skip": skip,
                                                              "$inlinecount": "allpages"}))
                page = d.get(DATASET) or []
                total = int((d.get("metadata") or {}).get("count") or 0) if total is None else total
                got += [[r.get(f) for f in FIELDS] for r in page]
                skip += PAGE
                if not page or skip >= total:
                    break
                time.sleep(PAUSE)
            counted(len(got), total, f"OpenFEMA's Texas policies effective {a} to {b}")
            return {"count": total, "rows": got}
        d = cached(f"policies_{a}.json", fetch, raw)
        counted(len(d["rows"]), d["count"], f"the cached Texas policies effective {a} to {b}")
        rows += d["rows"]
        print(f"  {a} to {b}: {d['count']:,} in force, {len(rows):,} in all", flush=True)
    return rows


def tally(rows: list[list]) -> tuple[dict, dict]:
    """({tract: [policies, insured units, rated in the SFHA]}, {"policies", "no_block_group"}); a policy with no Texas
    block group counts in no tract."""
    tracts: dict = {}
    none = 0
    for geoid, zone, units in rows:
        t = str(geoid or "").strip()[:11]
        if len(t) != 11 or not t.isdigit() or not t.startswith("48"):
            none += 1
            continue
        a = tracts.setdefault(t, [0, 0, 0])
        a[0] += 1
        a[1] += int(units or 0)
        a[2] += 1 if str(zone or "").strip().upper()[:1] in ("A", "V") else 0
    return tracts, {"policies": len(rows), "no_block_group": none}


def build(raw: str | None = None, out_path: str | None = None) -> dict:
    read = datetime.now(timezone.utc)
    refreshed = dataset_refreshed(raw)
    day = date.fromisoformat(refreshed[:10])
    slices = months(day)
    tracts, n = tally(in_force(day, raw))
    if n["policies"] < FLOOR:
        raise RuntimeError(f"{n['policies']:,} Texas policies in force, fewer than {FLOOR:,}; nothing is written")
    _cw, kinds = tract_vintage.only10_crosswalk(tract_vintage.relation(raw, UA), ())
    on10 = sum(v[0] for t, v in tracts.items() if t in kinds["only_2010"])
    if on10 > MAX_ON_2010_ONLY * n["policies"]:
        raise RuntimeError(f"{on10:,} Texas policies sit under 2010-only tract codes, which a parcel's 2020 tract does "
                           "not read; nothing is written")
    known = kinds["only_2010"] | kinds["only_2020"] | kinds["both"]
    counts = {"policies": n["policies"], "insured_units": sum(v[1] for v in tracts.values()),
              "rated_in_sfha": sum(v[2] for v in tracts.values()), "no_block_group": n["no_block_group"],
              "on_2010_only_codes": on10,
              "on_codes_in_neither": sum(v[0] for t, v in tracts.items() if t not in known),
              "tracts": len(tracts), "months": len(slices)}
    meta = {
        "source": f"FEMA OpenFEMA — NFIP redacted policies ({DATASET} v3), Texas, public domain",
        "url": API,
        "relation": tract_vintage.RELATION,
        "retrieved": read.date().isoformat(),
        "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_as_of": refreshed[:10],
        "dataset_refreshed": refreshed,
        "in_force_on": day.isoformat(),
        "effective_from": slices[0][0],
        "counts": counts,
        "notes": [
            "A tract's policies in force on the day, with the insured units they cover and those rated in an A or V "
            "zone; never this parcel's insurance.",
            "A policy is in force when it took effect on or before the day and terminates after it; policies that took "
            "effect before effective_from are not read, since none runs longer than three years.",
            "Counts per 2020 census tract only; no policy-level field is kept.",
        ],
    }
    doc = {"meta": meta, "columns": COLUMNS, "tracts": dict(sorted(tracts.items()))}
    dest = out_path or os.path.join(FACILITIES, "nfip_policies.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(dest + ".tmp", dest)
    return meta | {"dest": dest}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="OpenFEMA NFIP policies in force per census tract, Texas")
    ap.add_argument("--raw", help="cache directory for OpenFEMA's answers (read from it when they are there)")
    a = ap.parse_args(argv)
    print("OpenFEMA NFIP policies in force, Texas → data/facilities/nfip_policies.json")
    m = build(a.raw)
    c = m["counts"]
    print(f"  {os.path.basename(m['dest']):<28} {c['tracts']:>6,} tracts, {c['policies']:,} policies in force on "
          f"{m['in_force_on']} ({c['rated_in_sfha']:,} rated in the SFHA, {c['no_block_group']:,} with no block group)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

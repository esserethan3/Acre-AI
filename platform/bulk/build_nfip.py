#!/usr/bin/env python3
"""
build_nfip — NFIP flood-insurance claims per census tract, Texas, from
OpenFEMA, pulled once:

    python3 platform/bulk/build_nfip.py [--raw DIR]

    data/facilities/nfip_claims.json   {"tracts": {tract GEOID: [claims, claims since 2015,
                                        dollars paid on buildings and contents,
                                        claims rated outside the SFHA, years of loss,
                                        the most claims with one year of loss,
                                        [the years of loss with that many], the
                                        tropical storm FEMA names for that year's
                                        claims or null]} for every
                                        Texas tract code with a claim, as FEMA files it,
                                        "tract20_to_10only": {2020 tract: [[2010 tract, share], ...]}}
                                        (394,204 claims as of the 2026-11-07 pull)

Public domain (FEMA OpenFEMA, NfipClaims v3; FEMA retired the v2 FimaNfipClaims
endpoint this builder read until 2026-09, which now answers 404). A tract's claim
count is the empirical complement to the flood map: Houston's worst floods paid
out mostly in X zones. It is a count over the tract and its 45-year history,
never this parcel's — and a tract with no NFIP policies has no claims however
often it floods. The sentence says both.

THE YEARS OF LOSS. A count alone does not tell a tract one storm flooded from one
that floods again and again, so the store keeps, per tract code, how many different
years its claims' losses fell in and the year with the most (every year tied at the
top, where several are). The sentence gives both after the dollars: Houston's tract
48201232303 holds 68 claims from floods in 6 different years, 61 of them in 2017,
while Harris County's 48201522500 holds 150 from floods in 29, no year more than 17.
Where one year holds the most, the store also keeps the tropical storm FEMA's own
flood event label names for half or more of that year's claims in the tract
(floodEvent: "Hurricane Harvey", "Tropical Storm Imelda"), so the sentence reads
"the most in 2017 (61, Hurricane Harvey)". FEMA's other labels ("Flooding", "Spring
severe storms", "2025 July Central TX Flooding") name no storm and are not said.

THE TWO CENSUS VINTAGES. FEMA places each claim in the census block group of the
insured address, on the geography of the day it was geocoded: 113,457 Texas claims
(29%) carry a tract code that exists only in 2010 geography, 26,653 one that exists
only in 2020, and most a code both share. Which a record carries follows its own
geocoding, not its year of loss (Harvey's 2017 claims are split 24,115 to 15,240
between 2010-only and 2020-only codes). A parcel's tract is a 2020 tract, so the
store keeps, from the Census Bureau's 2020-to-2010 tract relationship file, the
2010-only tracts holding each 2020 tract's land and the share each holds, wherever
such a 2010 tract holds claims. The sentence gives the tract's own count and then,
separately, the claims filed under the 2010 tracts holding 5% or more of its land:
a split 2010 tract's claims are the whole old tract's, said as such. tract_vintage.py
reads the relationship file and keeps the crosswalk, for this builder and the
multiple-loss one alike.

Reads under netrule.py: a 403 or 407 stops the build, never retried, and the rows
are held to OpenFEMA's own count for the same query. The store is dated by
OpenFEMA's own record of its last refresh of the claims (lastDataSetRefresh).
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

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_facilities import FACILITIES                             # noqa: E402
from netrule import counted, retry                                  # noqa: E402
import tract_vintage                                                # noqa: E402

DATASET = "NfipClaims"
API = f"https://www.fema.gov/api/open/v3/{DATASET}"
DATASETS = "https://www.fema.gov/api/open/v1/DataSets"
UA = "Mozilla/5.0 (ACRE AI; NFIP claims)"
FIELDS = ("censusGeoid", "yearOfLoss", "amountPaidOnBuildingClaim", "amountPaidOnContentsClaim", "floodZoneCurrent",
          "floodEvent")
# FEMA's spelling of the National Hurricane Center's 1989 storm, read as the Center names it
STORM_ALIASES = {"Hurricane Chantel": "Hurricane Chantal"}
PAGE = 10000
SINCE = 2015
PAUSE = 0.2


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = resp.read()
        length = resp.headers.get("Content-Length")
    if length is not None and len(body) != int(length):
        raise OSError(f"{len(body):,} of {int(length):,} bytes")
    return body


def _json(url: str) -> dict:
    return retry(lambda: json.loads(_get(url).decode("utf-8")), url)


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
    """OpenFEMA's own record of when it last refreshed the claims (the DataSets entry's lastDataSetRefresh)."""
    url = DATASETS + "?" + urllib.parse.urlencode({"$filter": f"name eq '{DATASET}'", "$select": "name,version,lastDataSetRefresh"})
    d = cached("dataset.json", lambda: _json(url), raw) or {}
    rows = [r for r in d.get("DataSets") or [] if r.get("name") == DATASET and r.get("version") == 3]
    if len(rows) != 1 or not rows[0].get("lastDataSetRefresh"):
        raise RuntimeError("OpenFEMA's DataSets record for the claims is missing or doubled; nothing is written")
    return str(rows[0]["lastDataSetRefresh"])


def storm(label) -> str | None:
    """FEMA's flood event label as a tropical cyclone's name ('Hurricane Harvey', 'Tropical Storm Imelda'), its coded
    forms read as one ('June TS Alberto' and '2026-06-Arthur-TS' as 'Tropical Storm Alberto' and 'Tropical Storm
    Arthur'); None for any other label ('Flooding', 'Spring severe storms', '2025 July Central TX Flooding') or none."""
    s = " ".join(str(label or "").split())
    s = STORM_ALIASES.get(s, s)
    m = re.fullmatch(r"(?:\w+ )?TS (\w+)", s) or re.fullmatch(r"\d{4}-\d{2}-(\w+)-TS", s)
    if m:
        return f"Tropical Storm {m.group(1)}"
    return s if re.fullmatch(r"(?:Hurricane|Tropical Storm|Tropical Depression) [A-Z][a-z]+", s) else None


def claims(raw: str | None) -> list[list]:
    """[[censusGeoid, yearOfLoss, building paid, contents paid, current zone, flood event], ...] for every Texas claim,
    every row OpenFEMA counts for the same query. A cache read with other fields is refused."""
    def fetch():
        rows, skip, total = [], 0, None
        while True:
            d = _json(API + "?" + urllib.parse.urlencode({"$filter": "state eq 'TX'", "$select": ",".join(("id",) + FIELDS),
                                                          "$orderby": "id", "$top": PAGE, "$skip": skip,
                                                          "$inlinecount": "allpages"}))
            page = d.get(DATASET) or []
            total = int((d.get("metadata") or {}).get("count") or 0) if total is None else total
            rows += [[r.get(f) for f in FIELDS] for r in page]
            skip += PAGE
            print(f"  {len(rows):,} of {total:,} claims", flush=True)
            if not page or skip >= total:
                break
            time.sleep(PAUSE)
        counted(len(rows), total, "OpenFEMA's Texas NFIP claims")
        return {"count": total, "fields": list(FIELDS), "rows": rows}
    d = cached("claims.json", fetch, raw) or {"count": 0, "rows": []}
    if d.get("fields") != list(FIELDS):
        raise RuntimeError(f"the cached claims were read with other fields ({d.get('fields')}); read them again into an "
                           "empty cache directory; nothing is written")
    counted(len(d["rows"]), d["count"], "the cached Texas NFIP claims")
    return d["rows"]


def tally(rows: list[list]) -> tuple[dict, dict]:
    """({tract code: [claims, since SINCE, dollars paid, rated outside the SFHA, years of loss, the most claims with one
    year of loss, [the years of loss with that many], the tropical storm named for half or more of that year's claims
    where one year holds the most, else None]}, {"claims", "no_block_group"}). A claim without a year of loss counts in
    the first four and in no year; a row without the flood event names no storm."""
    tracts: dict = {}
    years: dict = {}
    storms: dict = {}
    none = 0
    for row in rows:
        geoid, year, building, contents, zone = row[:5]
        event = row[5] if len(row) > 5 else None
        t = str(geoid or "").strip()[:11]
        if len(t) != 11 or not t.isdigit() or not t.startswith("48"):
            none += 1
            continue
        a = tracts.setdefault(t, [0, 0, 0.0, 0])
        a[0] += 1
        if (year or 0) >= SINCE:
            a[1] += 1
        a[2] += float(building or 0) + float(contents or 0)
        if str(zone or "").strip().upper()[:1] in ("X", "B", "C"):
            a[3] += 1
        if isinstance(year, (int, float)) and not isinstance(year, bool) and year > 0:
            by = years.setdefault(t, {})
            by[int(year)] = by.get(int(year), 0) + 1
            name = storm(event)
            if name:
                ev = storms.setdefault((t, int(year)), {})
                ev[name] = ev.get(name, 0) + 1
    for t, a in tracts.items():
        a[2] = round(a[2])
        by = years.get(t) or {}
        top = max(by.values(), default=0)
        peak = sorted(y for y, k in by.items() if k == top) if top else []
        named = None
        if len(peak) == 1:
            ranked = sorted((storms.get((t, peak[0])) or {}).items(), key=lambda kv: (-kv[1], kv[0]))
            if ranked and ranked[0][1] * 2 >= top and (len(ranked) == 1 or ranked[1][1] < ranked[0][1]):
                named = ranked[0][0]
        a += [len(by), top, peak, named]
    return tracts, {"claims": len(rows), "no_block_group": none}


def build(raw: str | None = None, out_path: str | None = None) -> dict:
    read = datetime.now(timezone.utc)
    refreshed = dataset_refreshed(raw)
    tracts, n = tally(claims(raw))
    cw, kinds = tract_vintage.only10_crosswalk(tract_vintage.relation(raw, UA), tracts)
    known = kinds["only_2010"] | kinds["only_2020"] | kinds["both"]
    vintage = {"claims_on_2010_only_codes": sum(v[0] for t, v in tracts.items() if t in kinds["only_2010"]),
               "claims_on_2020_only_codes": sum(v[0] for t, v in tracts.items() if t in kinds["only_2020"]),
               "claims_on_codes_in_both": sum(v[0] for t, v in tracts.items() if t in kinds["both"]),
               "claims_on_codes_in_neither": sum(v[0] for t, v in tracts.items() if t not in known),
               "claims_without_a_block_group": n["no_block_group"]}
    doc = {"source": f"FEMA OpenFEMA {DATASET} v3, state TX — public domain", "api": API,
           "relation": tract_vintage.RELATION,
           "retrieved": read.date().isoformat(), "read_at": read.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "source_as_of": refreshed[:10], "dataset_refreshed": refreshed,
           "claims": n["claims"], "since": SINCE, "min_share": tract_vintage.MIN_SHARE,
           "fields": ["claims", f"claims with year of loss {SINCE} or later",
                      "dollars paid on building and contents claims", "claims whose current-rated zone is X/B/C (outside the SFHA)",
                      "different years of loss", "the most claims with one year of loss",
                      "the years of loss with that many",
                      "the tropical storm FEMA's flood event label names for half or more of that year's claims, where "
                      "one year holds the most"],
           "vintage": vintage,
           "note": ("a tract's count over the programme's history, never this parcel's; a tract without policies has no "
                    "claims however often it floods; FEMA files a claim under the tract code of its own geocoding, 2010 or "
                    "2020, and tract20_to_10only names the 2010-only tracts holding 5% or more of a 2020 tract's land"),
           "tracts": dict(sorted(tracts.items())), "tract20_to_10only": cw}
    dest = out_path or os.path.join(FACILITIES, "nfip_claims.json")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    os.replace(dest + ".tmp", dest)
    return {k: v for k, v in doc.items() if k not in ("tracts", "tract20_to_10only")} | {
        "tracts": len(tracts), "crosswalked": len(cw), "dest": dest}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="OpenFEMA NFIP claims per census tract, Texas")
    ap.add_argument("--raw", help="cache directory for OpenFEMA's and the Census Bureau's answers (read from it when "
                                  "they are there)")
    a = ap.parse_args(argv)
    print("OpenFEMA NFIP claims, Texas → data/facilities/nfip_claims.json")
    m = build(a.raw)
    print(f"  {os.path.basename(m['dest']):<28} {m['tracts']:>6,} tract codes, {m['claims']:,} claims "
          f"({m['vintage']['claims_on_2010_only_codes']:,} on 2010-only codes; {m['crosswalked']:,} 2020 tracts reach them)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
build_nfip_multiple_loss — how many structures with repeated NFIP flood claims FEMA places in each Texas census tract,
from FEMA's NFIP Multiple Loss Properties file on OpenFEMA:

    python3 platform/bulk/build_nfip_multiple_loss.py [--raw DIR]

    data/water/nfip_multiple_loss.json   {"meta": …, "columns": […], "tracts": {tract GEOID: […]},
                                          "counties": {county FIPS: […]},
                                          "tract20_to_10only": {2020 tract: [[2010-only tract, land share], ...]}}

WHAT IS COUNTED. FEMA's file lists every NFIP-insured structure that has had more than one flood claim and falls in one
of the four categories it tracks: NFIP repetitive loss (two or more claims of more than $1,000 in any ten years), NFIP
severe repetitive loss (four or more claims over $5,000 each and over $20,000 together, or two or more building claims
together above the building's value), and the Flood Mitigation Assistance program's two. It keeps structures since
mitigated or demolished, and a mitigated structure's repetitive-loss flags may have been cleared. Each tract's row:
the structures, those flagged NFIP repetitive loss and severe repetitive loss now, those mitigated, those insured by the
NFIP now, those rated outside the Special Flood Hazard Area (zones B, C and X), and the latest loss.

WHAT IS LEFT OUT. Every structure-level field: the redacted coordinates, ZIP code, reported city, block group,
construction and policy dates, occupancy. Only the tract counts are written.

WHERE A STRUCTURE IS. FEMA places each by geocoding its reported address to a census block group, and says the
placement can be wrong and statistics from the file may differ from FEMA's own. The block group is of the vintage the
record was geocoded on, 2010 or 2020: in the 2026-10-21 file 7,851 structures sit under tract codes that exist only in
2010 geography (tract_vintage.py). A parcel's tract is a 2020 tract, so the store keeps, from the Census Bureau's
relationship file, the 2010-only tracts holding 5% or more of each 2020 tract's land wherever they hold structures, and
the flood history line gives those apart from the tract's own count. A tract counts the structures whose block group
lies in it; a county counts every structure filed under its county code, so a structure with no block group
is in its county and in no tract, and one whose block group lies in another county (195 in 2026, mostly Harris and its
neighbours) is in its filed county and its geocoded tract. A Texas row filed under another state's county code or
"Unknown" (8 in 2026) takes its block group's county where it has a Texas one, and is otherwise in no county. Each of
these numbers goes in the meta.

Public domain (FEMA OpenFEMA, NfipMultipleLossProperties v1). The file's as-of date, the read time and the counts go
in the meta.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from netrule import counted, retry  # noqa: E402
import tract_vintage  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "nfip_multiple_loss.json")
API = "https://www.fema.gov/api/open/v1/"
DATASET = "NfipMultipleLossProperties"
FIELDS = ("id", "fipsCountyCode", "censusBlockGroup", "nfipRl", "nfipSrl", "fmaRl", "fmaSrl", "mitigatedIndicator",
          "insuredIndicator", "mostRecentDateofLoss", "floodZone", "asOfDate")
COLUMNS = ["structures", "nfip_rl", "nfip_srl", "mitigated", "insured", "outside_sfha", "latest_loss"]
PAGE = 1000
_CA = "/root/.ccr/ca-bundle.crt"


def _ctx():
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get_json(url: str) -> dict:
    def once() -> dict:
        req = urllib.request.Request(url, headers={"User-Agent": "acre-ai-water-data/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=180, context=_ctx()) as r:
            body = r.read()
            n = r.headers.get("Content-Length")
            if n is not None and int(n) != len(body):
                raise ValueError(f"{url}: {len(body):,} bytes against a stated {int(n):,}")
            return json.loads(body)
    return retry(once, url)


def _cached(name: str, url: str, raw: str | None) -> dict:
    if raw and os.path.exists(os.path.join(raw, name)):
        with open(os.path.join(raw, name), encoding="utf-8") as fh:
            return json.load(fh)
    answer = _get_json(url)
    if raw:                                             # the cache is written whole or not at all
        os.makedirs(raw, exist_ok=True)
        target = os.path.join(raw, name)
        with open(target + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(answer, fh)
        os.replace(target + ".tmp", target)
    return answer


def read_all(raw: str | None) -> list[dict]:
    rows: list[dict] = []
    total = None
    while total is None or len(rows) < total:
        q = {"$filter": "stateAbbreviation eq 'TX'", "$select": ",".join(FIELDS), "$orderby": "id", "$top": str(PAGE),
             "$skip": str(len(rows)), "$inlinecount": "allpages", "$format": "json"}
        url = API + DATASET + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)
        d = _cached(f"{DATASET}_{len(rows)}.json", url, raw)
        page = d.get(DATASET) or []
        total = int((d.get("metadata") or {}).get("count") or 0)
        if not page:
            break
        rows.extend(page)
    counted(len(rows), total or 0, f"OpenFEMA {DATASET} (Texas)")
    return rows


def outside_sfha(zone) -> bool | None:
    """True for a B, C or X zone; False for an A or V zone (the Special Flood Hazard Area); None for D (possible flood,
    undetermined), a blank, or a value FEMA's field does not list."""
    z = str(zone or "").strip().upper()
    if not z:
        return None
    if z[0] in "AV":
        return False
    if z in ("B", "C") or z.startswith("X"):
        return True
    return None


def _add(t: list, r: dict) -> None:
    t[0] += 1
    t[1] += bool(r.get("nfipRl"))
    t[2] += bool(r.get("nfipSrl"))
    t[3] += bool(r.get("mitigatedIndicator"))
    t[4] += bool(r.get("insuredIndicator"))
    t[5] += outside_sfha(r.get("floodZone")) is True
    loss = str(r.get("mostRecentDateofLoss") or "")[:10] or None
    if loss and (t[6] is None or loss > t[6]):
        t[6] = loss


def tally(rows: list[dict]) -> tuple[dict[str, list], dict[str, list], dict]:
    """Tract GEOID and county FIPS -> [structures, nfip_rl, nfip_srl, mitigated, insured, outside_sfha, latest_loss];
    and the counts. A county counts every structure FEMA files under it, placed in a tract or not."""
    tracts: dict[str, list] = {}
    counties: dict[str, list] = {}
    seen: set = set()
    no_place = other_county = not_texas_code = no_county = 0
    for r in rows:
        if r.get("id") in seen:
            raise RuntimeError(f"structure {r.get('id')} appears twice in the file; nothing is written")
        seen.add(r.get("id"))
        f = str(r.get("fipsCountyCode") or "")
        bg = str(r.get("censusBlockGroup") or "")
        if bg and not re.fullmatch(r"\d{12}", bg):
            raise RuntimeError(f"structure {r.get('id')}: block group {bg!r} is not a 12-digit block group")
        texas_bg = bg if bg.startswith("48") else ""
        if not re.fullmatch(r"48\d{3}", f):            # filed under Texas with another state's county or "Unknown"
            not_texas_code += 1
            f = texas_bg[:5]
        if f:
            _add(counties.setdefault(f, [0, 0, 0, 0, 0, 0, None]), r)
        else:
            no_county += 1
        if not texas_bg:
            no_place += 1
            continue
        if texas_bg[:5] != f:                           # FEMA's geocode and the filed county disagree: kept, counted
            other_county += 1
        _add(tracts.setdefault(texas_bg[:11], [0, 0, 0, 0, 0, 0, None]), r)
    counts = {"structures": len(rows), "placed_in_a_tract": len(rows) - no_place, "no_block_group": no_place,
              "block_group_in_another_county": other_county, "county_code_not_texas": not_texas_code,
              "in_no_county": no_county, "tracts": len(tracts), "counties": len(counties), "nfip_rl": sum(t[1] for t in counties.values()),
              "nfip_srl": sum(t[2] for t in counties.values()), "mitigated": sum(t[3] for t in counties.values()),
              "insured": sum(t[4] for t in counties.values()),
              "outside_sfha": sum(t[5] for t in counties.values())}
    return dict(sorted(tracts.items())), dict(sorted(counties.items())), counts


def build(raw: str | None = None, out_path: str = OUT) -> dict:
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = read_all(raw)
    if len(rows) < 35_000:
        raise RuntimeError(f"FEMA's file lists {len(rows):,} Texas structures, fewer than in 2026 (39,286); nothing is written")
    as_of = sorted({str(r.get("asOfDate") or "")[:10] for r in rows if r.get("asOfDate")})
    tracts, counties, counts = tally(rows)
    cw, kinds = tract_vintage.only10_crosswalk(tract_vintage.relation(raw), tracts)
    counts["structures_on_2010_only_codes"] = sum(v[0] for t, v in tracts.items() if t in kinds["only_2010"])
    counts["structures_on_2020_only_codes"] = sum(v[0] for t, v in tracts.items() if t in kinds["only_2020"])
    counts["tracts_reaching_2010_only_codes"] = len(cw)
    meta = {
        "source": "FEMA OpenFEMA — NFIP Multiple Loss Properties (NfipMultipleLossProperties v1), Texas, public domain",
        "url": API + DATASET,
        "retrieved": read_at[:10],
        "read_at": read_at,
        "source_as_of": as_of[-1] if as_of else None,
        "as_of_dates": as_of,
        "counts": counts,
        "notes": [
            "Counts per census tract code as FEMA files it (2010 or 2020) and per county only; no structure-level "
            "field is kept. tract20_to_10only names the 2010-only tracts holding 5% or more of a 2020 tract's land.",
            "FEMA places each structure by geocoding its reported address and says the placement can be wrong.",
            "The file keeps structures since mitigated or demolished; a mitigated structure's repetitive-loss flags may "
            "have been cleared.",
            "Outside the SFHA means rated in zone B, C or X.",
        ],
    }
    doc = {"meta": meta, "columns": COLUMNS, "tracts": tracts, "counties": counties, "tract20_to_10only": cw}
    tmp = out_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, out_path)
    return meta


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--raw", help="cache directory for OpenFEMA's pages (read from it when they are there)")
    a = ap.parse_args(argv)
    m = build(a.raw)
    c = m["counts"]
    print(f"{c['structures']:,} Texas structures with repeated NFIP claims ({c['nfip_srl']:,} severe repetitive loss, "
          f"{c['mitigated']:,} mitigated), {c['placed_in_a_tract']:,} in {c['tracts']:,} tracts, as of "
          f"{m['source_as_of']} -> {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

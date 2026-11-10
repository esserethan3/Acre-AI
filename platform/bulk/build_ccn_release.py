#!/usr/bin/env python3
"""CCN-release screening inputs → data/water/ccn_release.json: which Texas
counties meet Water Code §13.2541(b)'s county tests, from the 2020 decennial
census counts and county adjacency; the cities whose size triggers
§13.254(a-2); the acreage thresholds; and where every rule came from.

The statute (Water Code ch. 13, subch. G), as amended through the 88th
Legislature (2023, H.B. 2442 and H.B. 4559), read on 2026-09-15 from
texas.public.law's mirror (its copy accessed 2025-05-26 from
statutes.capitol.texas.gov, which serves only a script shell to this
environment):

  §13.254(a-1)  the owner of a tract of at least 50 acres that is not in a
                platted subdivision actually receiving water or sewer service
                may petition the PUC for expedited release of the area from a
                certificate of convenience and necessity (CCN), on showing a
                written service request the holder refused, could not meet,
                or conditioned improperly, after at least 90 days.
  §13.254(a-2)  no petition under (a-1) or §13.2541 where the property is
                inside a municipality of more than 500,000 or its ETJ and the
                municipality or its utility holds the certificate, or in a
                platted subdivision actually receiving service; the remedy
                there is contesting involuntary certification.
  §13.2541(b)   the owner of a tract of at least 25 acres that is not
                receiving water or sewer service is entitled to streamlined
                expedited release if the property is in a county of at least
                1.2 million, a county adjacent to one, or a county of more
                than 200,000 and less than 233,500 without a university of
                40,000 or more — and not in a county of more than 50,500 and
                less than 52,000. The PUC grants within 60 days; compensation
                to the holder is set by appraisal.

"Population" in a Texas statute means the most recent federal decennial
census (Government Code §311.005(3)): the 2020 counts, read from the Census
Bureau's TIGERweb Census 2020 layers (county POP100; incorporated places
POP100). Adjacency is computed from data/boundaries/tx_counties.geojson.
The university clause is decided against the campuses that report 40,000 or
more (Texas A&M, UT Austin, Texas Tech, University of Houston, UT Arlington,
UNT, UTSA, Texas State — verify at THECB before reliance); the bracket holds
one county, Smith, whose largest campus is far below that.

What the output is for. platform/etl/ccnrelease.py reads it at render time
and screens a parcel: is a CCN there to be released from, which acreage test
the tract meets, whether its county qualifies for the streamlined path, and
whether the big-city bar applies. The screen cannot see whether the tract is
"actually receiving service" or sits in a platted subdivision that is, and
says so; it is a screening, never an entitlement.

Usage:
  python3 platform/bulk/build_ccn_release.py [--no-download]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
import urllib.request

VERSION = "ccnrel-1"
UA = "Mozilla/5.0 (ACRE AI; CCN release screening)"
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT_PATH = os.path.join(ROOT, "data", "water", "ccn_release.json")
RAW_DIR = os.path.join(ROOT, "data", "water", "raw")
COUNTIES_GEOJSON = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
TIGER_COUNTIES = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer/55/query"
                  "?where=STATE%3D%2748%27&outFields=NAME,GEOID,POP100&returnGeometry=false&f=json")
TIGER_PLACES = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_Census2020/MapServer/26/query"
                "?where=STATE%3D%2748%27+AND+POP100%3E%3D500000&outFields=NAME,GEOID,POP100&returnGeometry=false&f=json")
STATUTE = {
    "sections": ["Water Code §13.254(a-1), (a-2)", "Water Code §13.2541(b)"],
    "amended_through": "Acts 2023, 88th Leg., R.S., Ch. 644 (H.B. 4559) and Ch. 718 (H.B. 2442), eff. September 1, 2023",
    "source": "https://texas.public.law/statutes/tex._water_code_section_13.2541 (mirror; its copy of statutes.capitol.texas.gov accessed 2025-05-26)",
    "read": "2026-09-15",
    "official": "https://statutes.capitol.texas.gov/Docs/WA/htm/WA.13.htm#13.2541",
    "population_rule": "Government Code §311.005(3): the most recent federal decennial census (2020)",
}
BIG_COUNTY = 1_200_000
MID_LO, MID_HI = 200_000, 233_500
EXCL_LO, EXCL_HI = 50_500, 52_000
BIG_CITY = 500_000
ACRES_A1 = 50.0
ACRES_2541 = 25.0
# Campuses reporting 40,000 or more, by county (fall 2024 headcounts as the
# universities publish them; the clause matters only inside the 200,000–233,500
# bracket, where no such campus sits). Verify at THECB before reliance.
UNIVERSITY_40K_COUNTIES = {"Brazos": "Texas A&M University", "Travis": "The University of Texas at Austin",
                           "Lubbock": "Texas Tech University", "Harris": "University of Houston",
                           "Tarrant": "The University of Texas at Arlington", "Denton": "University of North Texas",
                           "Bexar": "The University of Texas at San Antonio", "Hays": "Texas State University"}


def _fetch(url: str, cache: str, do_download: bool) -> dict:
    if do_download:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(cache + ".part", "wb") as fh:
                fh.write(data)
            os.replace(cache + ".part", cache)
        except (OSError, ValueError) as exc:
            print(f"  {url[:60]}…: download failed ({exc}); using the cached copy if any", file=sys.stderr)
    with open(cache, encoding="utf-8") as fh:
        return json.load(fh)


def county_populations(doc: dict) -> dict[str, int]:
    out = {}
    for f in doc.get("features", []):
        a = f["attributes"]
        out[str(a["NAME"]).replace(" County", "").strip()] = int(a["POP100"])
    return out


def big_cities(doc: dict) -> dict[str, int]:
    out = {}
    for f in doc.get("features", []):
        a = f["attributes"]
        if int(a["POP100"]) >= BIG_CITY:
            out[str(a["NAME"]).replace(" city", "").strip()] = int(a["POP100"])
    return out


def adjacency(geojson_path: str = COUNTIES_GEOJSON, tol_deg: float = 0.0005) -> dict[str, list[str]]:
    """Counties sharing a boundary, from the simplified county layer: a
    50 m tolerance keeps neighbours that Douglas-Peucker pulled apart."""
    from shapely.geometry import shape
    from shapely.strtree import STRtree
    with open(geojson_path, encoding="utf-8") as fh:
        g = json.load(fh)
    names = [f["properties"]["name"] for f in g["features"]]
    geoms = [shape(f["geometry"]) for f in g["features"]]
    tree = STRtree(geoms)
    adj = {}
    for i, gm in enumerate(geoms):
        b = gm.buffer(tol_deg)
        adj[names[i]] = sorted(names[j] for j in tree.query(b) if j != i and geoms[j].intersects(b))
    return adj


def eligible_counties(pop: dict[str, int], adj: dict[str, list[str]], campuses: dict[str, str] = UNIVERSITY_40K_COUNTIES) -> dict[str, dict]:
    """§13.2541(b)'s county tests, county by county, with the reason."""
    big = {c for c, p in pop.items() if p >= BIG_COUNTY}
    out = {}
    for c, p in pop.items():
        why = []
        if c in big:
            why.append(f"population {p:,} is at least {BIG_COUNTY:,}")
        near = sorted(b for b in adj.get(c, []) if b in big)
        if near:
            why.append(f"adjacent to {', '.join(near)} ({', '.join(f'{pop[b]:,}' for b in near)})")
        if MID_LO < p < MID_HI:
            if c in campuses:
                why.append(f"population {p:,} is in the {MID_LO:,}–{MID_HI:,} bracket but {campuses[c]} enrols 40,000 or more — bracket fails")
            else:
                why.append(f"population {p:,} is more than {MID_LO:,} and less than {MID_HI:,}, with no 40,000-enrolment university")
        qualifies = bool(why) and not any("bracket fails" in w for w in why) or (bool(near) or c in big)
        excluded = EXCL_LO < p < EXCL_HI
        if excluded:
            why.append(f"but population {p:,} is more than {EXCL_LO:,} and less than {EXCL_HI:,}, which §13.2541(b) excludes")
        out[c] = {"pop2020": p, "streamlined": bool(qualifies and not excluded), "why": "; ".join(why) or f"population {p:,}: none of the county tests"}
    return out


def build(out_path: str = OUT_PATH, raw_dir: str = RAW_DIR, do_download: bool = True) -> dict:
    pop = county_populations(_fetch(TIGER_COUNTIES, os.path.join(raw_dir, "tiger_counties_pop2020.json"), do_download))
    cities = big_cities(_fetch(TIGER_PLACES, os.path.join(raw_dir, "tiger_places_pop2020.json"), do_download))
    adj = adjacency()
    counties = eligible_counties(pop, adj)
    doc = {
        "version": VERSION, "built": _dt.date.today().isoformat(), "statute": STATUTE,
        "census": {"source": "US Census Bureau TIGERweb, Census 2020 county (POP100) and incorporated-place layers",
                   "urls": [TIGER_COUNTIES, TIGER_PLACES], "retrieved": _dt.date.today().isoformat()},
        "thresholds": {"acres_13_254_a1": ACRES_A1, "acres_13_2541": ACRES_2541, "big_county": BIG_COUNTY,
                       "mid_bracket": [MID_LO, MID_HI], "excluded_bracket": [EXCL_LO, EXCL_HI], "big_city": BIG_CITY},
        "big_cities": cities, "university_40k_counties": UNIVERSITY_40K_COUNTIES, "counties": counties,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    os.replace(out_path + ".tmp", out_path)
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args(argv)
    doc = build(do_download=not a.no_download)
    s = [c for c, e in doc["counties"].items() if e["streamlined"]]
    print(f"{len(doc['counties'])} counties with 2020 counts; {len(s)} meet §13.2541(b)'s county tests: {', '.join(sorted(s))}")
    print(f"cities of {BIG_CITY:,}+ for §13.254(a-2): {', '.join(f'{c} ({p:,})' for c, p in sorted(doc['big_cities'].items(), key=lambda kv: -kv[1]))}")
    print(f"→ {OUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

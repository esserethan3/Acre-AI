"""The line linter (2026-11-10): text in the oilfield lens's rows that reads as a defect, at the golden parcels and at
random points in the oil counties.

The golden parcels are eight places, read by hand; a row's wording is only ever seen there. A plural, a placeholder or
an empty value that only some other place produces stays unseen until someone reads that place. This renders every row
of the lens, and the oil rows beside it, at random points in the oil counties (seeded, so a run repeats) and lists each
piece of text that matches a defect's pattern: a placeholder API number, None or nan, an empty value, an unfilled format,
a count of one with a plural noun, "1 of the 1", a doubled word, a doubled space; and every exception a row raises. The
first run, at 120 points, found a formation topped by "1 wells" in the oil wells row and "1 of the 1 jobs" in the frac
row, and RRC's placeholder API numbers (the county's code and 00000) had been found the same day.

    python3 platform/qa/line_lint.py --golden platform/etl/golden/oilfield_parcels.json
    python3 platform/qa/line_lint.py --points 120 --seed 7 --out OUT.json [--root CHECKOUT]
    python3 platform/qa/line_lint.py --all --points 254 --seed 7 --out OUT.json
    python3 platform/qa/line_lint.py --self-test

--golden lints the rows as the fixture keeps them and exits 1 on any hit (the ETL suite runs the same). --points renders
the rows from the stores on disk, so it needs them; it reads and writes nothing else. What it is not: a pattern catches
the defects it names, not every awkward sentence; a row it passes is not read.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
import traceback

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
# A count is a whole 1, not the end of 18.1 or 2,001; a source's own value is quoted (FEMA's “None”) and a source's own
# name keeps its capitals (TCEQ's station "Lake Meredith Meredith Harbor"), so neither reads as a defect here.
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("placeholder API", re.compile(r"42-\d{3}-00000")),
    ("None or nan", re.compile(r"(?<!“)\bNone\b(?!”)|\bnan\b|\binf\b|\bNaN\b")),
    ("empty value", re.compile(r"\(\s*\)|:\s*[;,)]|,\s*,|;\s*;|\s+,|\s+;|\s+\.$")),
    ("unfilled format", re.compile(r"\{[A-Za-z_][^}]*\}|%[sd]\b")),
    # A district's own number is no count (2026-12-15): "Hudspeth County UWCD No. 1 permits wells here".
    ("one with a plural", re.compile(r"(?<![\d.,])(?<!No\. )\b1 (?:(?!(?:of|in|per|to|and|or|a|an|the) )[a-z-]+ )?"
                                     r"(?:wells|permits|jobs|cases|sites|projects|applications|"
                                     r"reports(?! (?:a|an|no|none)\b)|"
                                     r"reporters|spills|events|tests|samples|stations|gauges|counties|plants|systems|"
                                     r"districts|letters|claims|structures|facilities|outfalls|dams|releases|losses|"
                                     r"violations|segments|units|records|policies|tracts|parcels|areas|zones|panels|plans|"
                                     r"entities|readings|measurements|storms|floods|earthquakes|reservoirs|springs|"
                                     r"operators|leases|formations|intervals|acres|lots|homes|buildings|crossings|"
                                     r"years|months|weeks|days|hours|miles|accounts|phases)\b")),
    ("one of the one", re.compile(r"(?<![\d.,])\b1 of the 1\b(?![.,]\d)")),
    ("doubled word", re.compile(r"\b([a-z]{3,}) \1\b")),
    ("doubled space", re.compile(r"\S  \S")),
]
# The oil counties the random points fall in: the Permian Basin's, the Eagle Ford's, the Gulf Coast's salt domes, East
# Texas, the Fort Worth Basin and the Panhandle.
OIL_COUNTIES = ("Andrews", "Borden", "Crane", "Culberson", "Dawson", "Ector", "Gaines", "Glasscock", "Howard", "Irion",
                "Loving", "Martin", "Midland", "Pecos", "Reagan", "Reeves", "Scurry", "Terry", "Upton", "Ward", "Winkler",
                "Yoakum", "Crockett", "Schleicher", "Sutton", "Karnes", "DeWitt", "Gonzales", "La Salle", "McMullen",
                "Dimmit", "Webb", "Atascosa", "Frio", "Zavala", "Live Oak", "Lavaca", "Fayette", "Brazoria", "Chambers",
                "Jefferson", "Harris", "Liberty", "Matagorda", "Wharton", "Harrison", "Panola", "Rusk", "Gregg", "Jack",
                "Wise", "Parker", "Tarrant", "Cooke", "Clay", "Wichita", "Archer", "Young", "Stephens", "Eastland",
                "Hutchinson", "Gray", "Carson", "Moore", "Ochiltree", "Lipscomb", "Hemphill", "Roberts", "Wheeler")
BESIDE = ("oil_wells", "offset_design")


def lint(text: str) -> list[tuple[str, str]]:
    """Each defect pattern the text matches, with the text around the match."""
    out: list[tuple[str, str]] = []
    for name, rx in PATTERNS:
        for m in rx.finditer(text):
            out.append((name, text[max(0, m.start() - 80):m.end() + 80]))
    return out


def lint_golden(path: str) -> list[tuple[str, str, str, str]]:
    """(parcel, row, pattern, excerpt) for every hit in the golden fixture's rows as kept."""
    parcels = json.load(open(path, encoding="utf-8"))["parcels"]
    hits: list[tuple[str, str, str, str]] = []
    for name, p in parcels.items():
        for key, text in (p.get("lines") or {}).items():
            if isinstance(text, str):
                hits += [(name, key, n, x) for n, x in lint(text)]
    return hits


def self_test() -> bool:
    bad = {"placeholder API": "the nearest is UIC 000127406 (API 42-389-00000) 4.5 mi away",
           "None or nan": "a median top of None ft", "empty value": "the counties named (), and so on",
           "unfilled format": "within {RADIUS_MI} mi", "one with a plural": "GRAYBURG (median 2,660 ft, 1 wells), across 1 reported wells",
           "one of the one": "as 1 of the 1 jobs within 10 mi", "doubled word": "the the wells",
           "doubled space": "the wells  within"}
    good = ("the nearest is UIC 000113443 (API 42-317-40286) 1.4 mi away; 21 wells, 1 well and 11 jobs; as 1 of the 3 "
            "jobs within 10 mi states it; 4,000–4,500 ft; (Statewide Rule 95; its permit active); in effect since "
            "2008-09-26, 18.1 years at the read; 2,001 wells; (FEMA's revalidation status: “None”); station 10050 Lake "
            "Meredith Meredith Harbor")
    ok = all(any(n == name for n, _x in lint(text)) for name, text in bad.items()) and not lint(good)
    # "reports" before a, an, no or none is the verb (2026-11-12): "of them 1 reports a plug across that depth" is said
    # right; "1 reports filed" is still the noun, and caught.
    ok = ok and not lint("of them 1 reports a plug across that depth; 1 reports none across it; 1 reports no depth") \
        and [n for n, _x in lint("1 reports filed")] == ["one with a plural"]
    # "accounts" and "phases" joined the nouns on 2026-12-15, from the readiness engine's and the land score's lines.
    ok = ok and all([n for n, _x in lint(t)] == ["one with a plural"] for t in ("1 accounts new", "1 phases of 18")) \
        and not lint("1 account new within a mile; 11 accounts; 1 phase of 18 months; 21 phases") \
        and not lint("Hudspeth County UWCD No. 1 permits wells here") and bool(lint("of them 1 permits were found"))
    print("line_lint self-test", "passed" if ok else "FAILED")
    return ok


def render(n: int, seed: int, root: str = ROOT, every: bool = False) -> dict:
    """Every lens row and the oil rows beside it at n random points in the oil counties, or with every=True every site
    line at n random points in all 254 counties: what spoke, what matched a pattern, and what raised. A point's record
    carries its coordinates and county only, so a line that needs another field stays silent there, which is not a
    finding. root is the checkout whose readers and stores are read."""
    sys.path.insert(0, os.path.join(root, "platform", "etl"))
    from shapely.geometry import Point, shape                              # noqa: E402
    from shapely.strtree import STRtree                                    # noqa: E402

    import oilfieldlens                                                    # noqa: E402
    import sitelines                                                       # noqa: E402
    if every:
        keys = list(sitelines.LINES)
    else:
        keys = [r[0] for p in oilfieldlens.PARTS for r in p[3]] + [k for k in BESIDE if k in sitelines.LINES]
    feats = json.load(open(os.path.join(root, "data", "boundaries", "tx_counties.geojson"), encoding="utf-8"))["features"]
    geoms = [shape(f["geometry"]) for f in feats]
    names = [str(f["properties"]["name"]) for f in feats]
    tree = STRtree(geoms)
    # a county at random, then a point inside it, so a small county is drawn as often as a large one
    pick = list(range(len(names))) if every else [i for i, nm in enumerate(names) if nm in OIL_COUNTIES]
    rng = random.Random(seed)

    def county_at(lat: float, lon: float) -> str | None:
        p = Point(lon, lat)
        for i in tree.query(p):
            if geoms[int(i)].contains(p):
                return names[int(i)]
        return None

    pts: list[tuple[float, float]] = []
    while len(pts) < n:
        g = geoms[rng.choice(pick)]
        x0, y0, x1, y1 = g.bounds
        lon, lat = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if g.contains(Point(lon, lat)):
            pts.append((round(lat, 6), round(lon, 6)))
    spoke = {k: 0 for k in keys}
    secs = {k: 0.0 for k in keys}
    hits: dict[str, dict[str, list]] = {}
    errors: dict[str, list] = {}
    t0 = time.time()
    for lat, lon in pts:
        rec = {"location.lat": lat, "location.lon": lon, "parcel.county": county_at(lat, lon)}
        for k in keys:
            t1 = time.time()
            try:
                text = sitelines.LINES[k](rec)
            except Exception as e:                                         # noqa: BLE001  (every raise is a finding)
                errors.setdefault(k, []).append([lat, lon, repr(e)[:200], traceback.format_exc().splitlines()[-3:]])
                continue
            finally:
                secs[k] += time.time() - t1
            if not text:
                continue
            if not isinstance(text, str):
                errors.setdefault(k, []).append([lat, lon, f"returned {type(text).__name__}, not text", []])
                continue
            spoke[k] += 1
            for name, x in lint(text):
                hits.setdefault(k, {}).setdefault(name, []).append([lat, lon, x])
    return {"points": len(pts), "seed": seed, "lines": "every" if every else "lens", "seconds": round(time.time() - t0),
            "spoke": spoke, "slowest": sorted(((round(v, 1), k) for k, v in secs.items()), reverse=True)[:10],
            "errors": {k: {"count": len(v), "examples": v[:5]} for k, v in errors.items()},
            "hits": {k: {nm: {"count": len(v), "examples": v[:3]} for nm, v in d.items()} for k, d in hits.items()}}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--golden")
    ap.add_argument("--points", type=int)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out")
    ap.add_argument("--all", action="store_true", help="every site line, at points in all 254 counties")
    ap.add_argument("--root", default=ROOT, help="the checkout to read (default: this file's)")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return 0 if self_test() else 1
    if a.golden:
        hits = lint_golden(a.golden)
        for h in hits:
            print(" | ".join(h))
        print(f"line_lint: {len(hits)} hit(s) in the golden rows")
        return 1 if hits else 0
    if a.points:
        rep = render(a.points, a.seed, os.path.abspath(a.root), every=a.all)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as fh:
                json.dump(rep, fh, indent=1)
        what = "every line" if rep["lines"] == "every" else "the lens rows"
        print(f"line_lint: {what} at {rep['points']} points, {rep['seconds']} s; raised in "
              f"{sorted(rep['errors'])}; hits in "
              f"{ {k: {nm: v['count'] for nm, v in d.items()} for k, d in rep['hits'].items()} }")
        return 1 if rep["hits"] or rep["errors"] else 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())

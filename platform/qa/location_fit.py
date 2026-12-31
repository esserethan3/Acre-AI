#!/usr/bin/env python3
"""
location_fit — what the location part's points are held against: what homes are worth, census tract by census tract.

    python3 platform/qa/location_fit.py

At each census tract's inner point it reads the access to jobs by landlocation's own rule and the State's letter for the
school district, and sets both beside the median value of the tract's owner-occupied homes (Census Bureau, ACS
2020-2024). Land for lots lies outside the cities, so two sets of tracts are read: of 5 square miles and more with fewer
than 250 homes a square mile, and of 25 and more with fewer than 60.

For each set it says how much of the spread of the values (of their logarithm) goes with the access alone, with the
location part's own figure (access and letter, SCHOOL_POINTS), and with the letters' points that would fit best. It is a
correlation: incomes, letters and home values go together, and a tract's median home is not a parcel's price.

Run it when the letters are renewed (each August) or a new ACS is built. Where the points that fit best have left the
ones that count by far, or the letters bring the figure no nearer to the values, SCHOOL_POINTS is to be looked at.
"""
from __future__ import annotations
import argparse, gzip, json, math, os, sys
from typing import Any, Mapping

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (ROOT, os.path.join(ROOT, "platform", "etl"), os.path.join(ROOT, "platform", "bulk")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import county_shapes, landlocation, market, schoolratings                                                  # noqa: E402
from landoverlay import Overlays                                                                           # noqa: E402

TRACTS = os.path.join(ROOT, "data", "market", "census_tracts_2020_tx.json.gz")
SETS = (("5 square miles and more, under 250 homes a square mile", 5.0, 250.0),
        ("25 square miles and more, under 60 homes a square mile", 25.0, 60.0))
TRIED = {"A": range(0, 31), "B": range(-5, 16), "D": range(-40, 1), "F": range(-40, 1)}


def rows() -> list[dict[str, Any]]:
    """Every tract of the first set with a home value, a county and a rated school district at its inner point."""
    with gzip.open(TRACTS, "rt", encoding="utf-8") as fh:
        tracts = json.load(fh)["tracts"]
    layers, out = Overlays(), []
    for number, (lat, lon, area) in tracts.items():
        value, hit = market.home_value(number), market.acs_for(number, None)
        homes = ((hit or {}).get("row", {}).get("B25003_001") or [None])[0]
        if not value or not homes or area < SETS[0][1] or homes / area >= SETS[0][2]:
            continue
        county, district = county_shapes.county_of(lon, lat), layers.hits(lat=lat, lon=lon, layer="school_districts")
        school = schoolratings.row(district[0]["NAME"], county) if county and district else None
        if county and school and school["rating"]:
            access = landlocation.gravity_accessibility(landlocation.estimate_minutes(county, lat, lon))
            out.append({"tract": number, "county": county, "value": value, "area": area, "homes": homes,
                        "base": landlocation.base_score(access), "letter": school["rating"]})
    return out


def explained(x, y) -> float:
    """The share of the spread of y that a straight line in x takes."""
    return float(np.corrcoef(x, y)[0, 1] ** 2) if np.std(x) else 0.0


def fit(tracts: list[dict[str, Any]]) -> dict[str, Any]:
    """What goes with the value of the homes in one set of tracts: the access alone, the location part as it counts, and
    the letters' points that would fit best."""
    y = np.log([t["value"] for t in tracts])
    of = {letter: [i for i, t in enumerate(tracts) if t["letter"] == letter] for letter in landlocation.SCHOOL_POINTS}
    base = np.array([t["base"] for t in tracts])

    def counted(points: Mapping[str, float]):
        x = base.copy()
        for letter, at in of.items():
            x[at] = [landlocation.with_points(float(base[i]), points[letter]) for i in at]
        return x

    best: dict[str, float] = dict(landlocation.SCHOOL_POINTS)
    for _ in range(60):                                     # one letter after the other, until none moves any more
        was = dict(best)
        for letter, tried in TRIED.items():
            best[letter] = max(tried, key=lambda p: explained(counted({**best, letter: p}), y))
        if best == was:
            break
    x = counted(landlocation.SCHOOL_POINTS)
    return {"tracts": len(tracts), "letters": {k: len(v) for k, v in of.items()}, "access": explained(base, y),
            "counted": explained(x, y), "best": explained(counted(best), y), "points": best,
            "doubling": 100 * math.log(2) / float(np.polyfit(x / 100, y, 1)[0])}


def sets(tracts: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    return [(name, fit([t for t in tracts if t["area"] >= area and t["homes"] / t["area"] < homes]))
            for name, area, homes in SETS]


def main() -> None:
    argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0]).parse_args()
    for name, f in sets(rows()):
        print(f"{name}: {f['tracts']:,} census tracts, by letter {f['letters']}")
        print(f"  of the spread of home values, access to jobs alone goes with {f['access']:.1%}, the location part "
              f"as it counts {f['counted']:.1%}, the best points for the letters {f['best']:.1%}")
        print(f"  counted: {landlocation.SCHOOL_POINTS}; best: {f['points']}; homes worth twice as much go with "
              f"{f['doubling']:.0f} more points")


if __name__ == "__main__":
    main()

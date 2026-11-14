#!/usr/bin/env python3
"""TWDB GWDB water-level measurements → data/water/gw_levels_county.json:
what the observation wells in a county, and in each aquifer under it, have
actually been doing.

WHY THIS EXISTS. The GWDB store holds 2.24 million water-level measurements and
gwdb_bulk already fits a trend at the well nearest a parcel. But the nearest
well is often two miles away, in the wrong aquifer, or absent altogether, and
until now nothing answered the county-scale question: across everything TWDB
measures here, is the water level going down? That question has an answer for
almost every county in Texas, and it was being thrown away.

It also fixes an overstated coverage number. The county matrix counted
gwdb_wells at 254 of 254 and said nothing about levels, which reads as complete
statewide water-level coverage. It is not: the count of counties holding the
three wells a median is quoted from is short of 254. Those are separate measures
and this builder emits all of them.

Its first run also reported one county (Parmer) with inventoried wells and not
one publishable level, and that was recorded as a gap in the source. It was a
defect in ours. build_gwdb read the pipe-delimited GWDB members with the csv
module's default quotechar, and free text containing an inch mark opened a
phantom quoted field that swallowed every following line until the next quote --
142,952 water levels, nearly all of them Panhandle Ogallala, Parmer's entire
record among them. The reader now passes quoting=csv.QUOTE_NONE. Five separate
coverage measures did not catch this, because all five agreed with each other:
only reconciling the parsed row count against the file's physical line count
did.

THE QUANTITY IS DEPTH BELOW LAND SURFACE, AND THAT IS DELIBERATE. A positive
slope here means the depth to water is GROWING — the water level is FALLING.
The store also carries water-level ELEVATION and it is not trended, because
elevation is depth subtracted from a land-surface elevation that is itself
derived: of the level rows, 1,081,333 carry land elevation "Interpolated From
Topo Map" and 934,121 from a DEM. Trending elevation would trend that surface's
error along with the water. Depth is what the tape measured.

THE COMPARISON METHOD, because county figures invite ranking. Every well is
reduced to one annual median depth per calendar year, so a recorder logging
every hour cannot outvote a well read once with a steel tape. A well earns a
slope only from at least MIN_YEARS annual medians spanning at least MIN_SPAN
years, all inside the same WINDOW_Y-year window — the same rule gwdb_bulk
applies at the parcel, so the county figure and the parcel figure are the same
kind of number. The county statistic is then the MEDIAN OF WELL SLOPES, never a
line fitted to pooled measurements. Wells share the window but not identical
periods inside it, so each county carries the earliest and latest fitted year
and the spread of its wells; a county whose wells disagree about the sign has
no trend and the `agree` share is how you see that.

WHAT THIS IS NOT. It is measured observation-well behaviour and nothing else.
It is not a permitted amount, not a desired future condition, not a modelled
available yield, not recharge, and it does not say what a new well on any
particular tract would produce or how long it would last. A county median is
not the aquifer under a parcel.

Source: data/gwdb/ (TWDB Groundwater Database, acquired by build_gwdb.py; the
zip's sha256, byte count and retrieval date are in data/gwdb/gwdb.meta.json).
The GWDB store is gitignored; this summary is not.

Usage:
  python3 platform/bulk/build_gw_levels_county.py [--out PATH]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GWDB = os.path.join(ROOT, "data", "gwdb")
LEVELS = os.path.join(GWDB, "levels.parquet")
WELLS = os.path.join(GWDB, "wells.parquet")
OUT = os.path.join(ROOT, "data", "water", "gw_levels_county.json")

VERSION = "gw-levels-county-1"

# The trend rule, held identical to gwdb_bulk so a county figure and a parcel
# figure are the same kind of number. Changing one without the other would make
# them quietly incomparable.
WINDOW_Y = 30        # the fit window, counted back from the store's last year
MIN_YEARS = 5        # annual medians a well needs before it gets a slope
MIN_SPAN = 10        # years the well's own record must span inside the window
MIN_WELLS = 3        # wells a county or aquifer needs before a median is published
RECENT_Y = 10        # "measured recently" means within this many years of the last


def _round(x, n=2):
    return None if x is None else round(float(x), n)


def build(out_path: str = OUT) -> dict:
    try:
        import duckdb
    except ImportError:
        print("duckdb is required: pip install duckdb", file=sys.stderr)
        raise
    for p in (LEVELS, WELLS):
        if not os.path.exists(p):
            print(f"missing {p} — run build_gwdb.py first", file=sys.stderr)
            sys.exit(2)

    con = duckdb.connect()
    con.execute(f"CREATE VIEW lv AS SELECT * FROM read_parquet('{LEVELS}')")
    con.execute(f"CREATE VIEW we AS SELECT * FROM read_parquet('{WELLS}')")

    last = con.execute(
        "SELECT max(CAST(substr(date,1,4) AS INTEGER)) FROM lv WHERE date IS NOT NULL").fetchone()
    last_year = last[0] if last else None
    if last_year is None:
        print(f"{LEVELS} holds no dated measurement — run build_gwdb.py first", file=sys.stderr)
        sys.exit(2)
    lo = last_year - WINDOW_Y

    # Usable measurement = TWDB marks it publishable, does not annotate it as
    # questionable, and it carries a depth and a date. Everything below counts
    # only these; the raw row count is reported separately so the gap is visible.
    con.execute("""CREATE TABLE ok AS
        SELECT l.well, w.county, coalesce(w.aquifer, 'Unassigned') AS aquifer,
               CAST(substr(l.date,1,4) AS INTEGER) AS y, l.depth_ft
        FROM lv l JOIN we w USING(well)
        WHERE l.publishable AND NOT l.questionable
          AND l.depth_ft IS NOT NULL AND l.date IS NOT NULL AND w.county IS NOT NULL""")

    # annual medians inside the window, then one OLS slope per well
    con.execute(f"""CREATE TABLE am AS
        SELECT well, any_value(county) AS county, any_value(aquifer) AS aquifer,
               y, median(depth_ft) AS d
        FROM ok WHERE y >= {lo} GROUP BY well, y""")
    con.execute(f"""CREATE TABLE fit AS
        SELECT well, any_value(county) AS county, any_value(aquifer) AS aquifer,
               count(*) AS n, min(y) AS y0, max(y) AS y1, regr_slope(d, y) AS ft_yr
        FROM am GROUP BY well
        HAVING count(*) >= {MIN_YEARS} AND max(y) - min(y) >= {MIN_SPAN}""")

    counties: dict[str, dict] = {}

    def blank(**kw):
        b = {"wells_inventoried": 0, "wells_with_level": 0, "measurements": 0,
             "first_year": None, "last_year": None, "wells_measured_recently": 0,
             "wells_trendable": 0, "trend": None}
        b.update(kw)
        return b

    for cty, n in con.execute(
            "SELECT county, count(*) FROM we WHERE county IS NOT NULL GROUP BY 1").fetchall():
        counties[cty] = blank(wells_inventoried=int(n))
        counties[cty]["aquifers"] = {}

    for cty, wells, meas, y0, y1 in con.execute(
            "SELECT county, count(DISTINCT well), count(*), min(y), max(y) FROM ok GROUP BY 1").fetchall():
        c = counties.setdefault(cty, blank())
        c.setdefault("aquifers", {})
        c.update({"wells_with_level": int(wells), "measurements": int(meas),
                  "first_year": int(y0), "last_year": int(y1)})
    for cty, wells in con.execute(
            f"SELECT county, count(DISTINCT well) FROM ok WHERE y >= {last_year - RECENT_Y} GROUP BY 1").fetchall():
        counties.setdefault(cty, blank()).setdefault("aquifers", {})
        counties[cty]["wells_measured_recently"] = int(wells)

    for cty, aq, wells, meas, y0, y1 in con.execute(
            "SELECT county, aquifer, count(DISTINCT well), count(*), min(y), max(y) "
            "FROM ok GROUP BY 1,2").fetchall():
        c = counties.setdefault(cty, blank())
        c.setdefault("aquifers", {})[aq] = blank(
            wells_with_level=int(wells), measurements=int(meas),
            first_year=int(y0), last_year=int(y1))
        c["aquifers"][aq].pop("wells_inventoried", None)

    # Recency PER AQUIFER, not only per county. blank() seeds this key at zero
    # and until now only the county-level query above ever wrote it, so all
    # 1,107 county-aquifer rows published "wells_measured_recently": 0 -- a
    # figure that read as a measurement ("nobody has been out there in a
    # decade") when it only ever meant "never computed". Parmer showed the
    # contradiction plainly once its levels came back: last_year 2026 sitting
    # beside a recency of zero.
    for cty, aq, wells in con.execute(
            f"SELECT county, aquifer, count(DISTINCT well) FROM ok "
            f"WHERE y >= {last_year - RECENT_Y} GROUP BY 1,2").fetchall():
        row = counties.get(cty, {}).get("aquifers", {}).get(aq)
        if row is not None:
            row["wells_measured_recently"] = int(wells)

    def summarise(rows: list) -> dict:
        """rows = [(ft_yr, y0, y1), ...] — the median of WELL slopes, with the
        spread and the sign agreement that say whether the median means anything."""
        s = sorted(r[0] for r in rows)
        med = statistics.median(s)
        falling = sum(1 for v in s if v > 0)     # depth growing = level falling
        rising = sum(1 for v in s if v < 0)
        same = falling if med > 0 else (rising if med < 0 else 0)
        q = statistics.quantiles(s, n=4) if len(s) >= 4 else [None, None, None]
        return {"wells": len(s),
                "median_depth_change_ft_yr": _round(med),
                "p25_ft_yr": _round(q[0]), "p75_ft_yr": _round(q[2]),
                "wells_falling": falling, "wells_rising": rising,
                "agree_with_median": _round(same / len(s), 3) if s else None,
                "earliest_fitted_year": min(r[1] for r in rows),
                "latest_fitted_year": max(r[2] for r in rows),
                "enough_wells": len(s) >= MIN_WELLS}

    by_c: dict[str, list] = {}
    by_ca: dict[tuple, list] = {}
    for well, cty, aq, n, y0, y1, slope in con.execute(
            "SELECT well, county, aquifer, n, y0, y1, ft_yr FROM fit WHERE ft_yr IS NOT NULL").fetchall():
        by_c.setdefault(cty, []).append((slope, y0, y1))
        by_ca.setdefault((cty, aq), []).append((slope, y0, y1))
    for cty, rows in by_c.items():
        c = counties.setdefault(cty, blank())
        c.setdefault("aquifers", {})
        c["wells_trendable"] = len(rows)
        c["trend"] = summarise(rows)
    for (cty, aq), rows in by_ca.items():
        a = counties.setdefault(cty, blank()).setdefault("aquifers", {}).setdefault(aq, blank())
        a.pop("wells_inventoried", None)
        a["wells_trendable"] = len(rows)
        a["trend"] = summarise(rows)

    gwmeta = {}
    p = os.path.join(GWDB, "gwdb.meta.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            gwmeta = json.load(fh) or {}

    state = [r for rows in by_c.values() for r in rows]
    doc = {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source": "TWDB Groundwater Database water-level measurements (data/gwdb/levels.parquet), "
                      "joined to the well inventory for county and aquifer",
            "gwdb_retrieved": gwmeta.get("retrieved"),
            "gwdb_sha256": gwmeta.get("sha256"),
            "measurements_in_store": int((con.execute("SELECT count(*) FROM lv").fetchone() or (0,))[0]),
            "measurements_used": int((con.execute("SELECT count(*) FROM ok").fetchone() or (0,))[0]),
            "what_makes_a_measurement_usable":
                "TWDB marks it Publishable, does not annotate it as questionable, and it carries "
                "both a depth below land surface and a date. Everything counted here passed that "
                "filter; the store's raw total is reported beside it so the gap is visible.",
            "THE_QUANTITY_IS_DEPTH_BELOW_LAND_SURFACE":
                "A POSITIVE median_depth_change_ft_yr means the depth to water is GROWING, which "
                "means the water level is FALLING. Negative means the level is rising.",
            "why_depth_and_not_water_level_elevation":
                "The store carries water-level elevation too and it is deliberately not trended. "
                "Elevation is depth subtracted from a land-surface elevation that is itself derived: "
                "1,081,333 level rows carry land elevation 'Interpolated From Topo Map' and 934,121 "
                "from a DEM. Trending elevation would trend that surface's error along with the water. "
                "Depth is the measured quantity.",
            "the_comparison_method":
                f"Each well is reduced to one annual median depth per calendar year, so a recorder "
                f"logging hourly cannot outvote a well read once with a steel tape. A well earns an "
                f"ordinary-least-squares slope only from >= {MIN_YEARS} annual medians spanning >= "
                f"{MIN_SPAN} years inside the {WINDOW_Y}-year window {lo}-{last_year}. The county "
                f"figure is the MEDIAN OF WELL SLOPES, never a line fitted to pooled measurements.",
            "wells_share_the_window_not_the_period":
                "Every fitted well sits inside one common window and meets one common minimum, but "
                "their individual periods differ. Each county and aquifer carries its earliest and "
                "latest fitted year so an incomparable pair is visible before anyone ranks them.",
            "a_median_without_agreement_is_not_a_trend":
                "agree_with_median is the share of a county's wells whose slope has the same sign as "
                "the median. Where that share is near a half the county's wells disagree and the "
                "median describes nothing. It is carried on every summary for exactly that reason.",
            "what_this_is_NOT":
                "measured observation-well behaviour and nothing else. Not a permitted amount, not a "
                "desired future condition, not a modelled available yield, not recharge, and not a "
                "statement of what a new well on any tract would produce or for how long. A county "
                "median is not the aquifer under a parcel.",
            "window": [lo, last_year],
            "min_years_for_a_well": MIN_YEARS,
            "min_span_for_a_well": MIN_SPAN,
            "min_wells_for_a_published_median": MIN_WELLS,
            "recent_means_within_years": RECENT_Y,
            "counties_with_wells_inventoried":
                sum(1 for v in counties.values() if v["wells_inventoried"]),
            "counties_with_a_usable_level":
                sum(1 for v in counties.values() if v["wells_with_level"]),
            "counties_measured_recently":
                sum(1 for v in counties.values() if v["wells_measured_recently"]),
            "counties_with_a_trendable_well":
                sum(1 for v in counties.values() if v["wells_trendable"]),
            "counties_with_enough_wells_to_publish_a_median":
                sum(1 for v in counties.values() if (v.get("trend") or {}).get("enough_wells")),
            "wells_fitted": len(state),
            "statewide_median_depth_change_ft_yr":
                _round(statistics.median([r[0] for r in state])) if state else None,
            "statewide_median_is_a_summary_of_wells_not_of_texas":
                "it is the median of every fitted well in the state, and wells are where TWDB chose "
                "to put them — concentrated in the aquifers under observation. It is not an "
                "area-weighted statewide rate.",
        },
        "counties": {k: counties[k] for k in sorted(counties)},
    }

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
    m = doc["meta"]
    print(f"{os.path.relpath(out_path, ROOT)}: {len(doc['counties'])} counties, "
          f"{m['measurements_used']:,} of {m['measurements_in_store']:,} measurements usable, "
          f"{m['wells_fitted']:,} wells fitted over {lo}-{last_year}")
    print(f"  counties with wells inventoried {m['counties_with_wells_inventoried']}, "
          f"with a usable level {m['counties_with_a_usable_level']}, "
          f"measured in the last {RECENT_Y}y {m['counties_measured_recently']}, "
          f"with a trendable well {m['counties_with_a_trendable_well']}, "
          f"with >= {MIN_WELLS} {m['counties_with_enough_wells_to_publish_a_median']}")
    print(f"  statewide median of fitted well slopes "
          f"{m['statewide_median_depth_change_ft_yr']:+} ft/yr of depth (positive = level falling)")
    return doc


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT)
    build(ap.parse_args().out)


if __name__ == "__main__":
    main()

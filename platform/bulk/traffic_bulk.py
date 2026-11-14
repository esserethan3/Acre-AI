#!/usr/bin/env python3
"""
traffic_bulk — the nearest TxDOT annual count station per parcel.
    python3 platform/bulk/traffic_bulk.py --county Wise
    python3 platform/bulk/traffic_bulk.py --all
Reads the layer build_traffic.py wrote and stamps, per parcel:
    parcel.aadt_checked_m   FAR_M — the pass ran here (measured absence marker)
    parcel.aadt             annual average daily traffic at the nearest station
    parcel.aadt_year        the year of that count
    parcel.aadt_road        the road the station is on, as signed (SH 6, US 287)
    parcel.aadt_m           metres to the station
    parcel.aadt_5yr_pct     change against the station's count five years earlier,
                            absent where that count is under MIN_BASE_AADT or the
                            change exceeds MAX_GROWTH_PCT — see growth_pct
    parcel.aadt_10yr_pct    ...and against its count ten years earlier
    parcel.aadt_19yr_pct    ...and nineteen, the oldest TxDOT's service carries
    parcel.aadt_trend_yr    how many years the longest of those spans, so a reader
                            knows whether the trend is a decade or half a decade

MEASURED, NEVER PROJECTED. TxDOT publishes twenty years of counts and no
forward-looking field. Fitting a line through them and calling the result a
projection would put ACRE's model behind TxDOT's name, and a series that fell
40% in 2020 and recovered unevenly is exactly the series a fitted line lies
about. The spans are reported as they are.
A station is a point on a road, so a parcel 2 km from the station on a
different road gets that road's count: the popup says "at the nearest
station, not this frontage" every time, and FAR_M keeps the reach short.
"""
from __future__ import annotations
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from facilities_bulk import Points, FACILITIES                     # noqa: E402
from access_bulk import county_bbox                                # noqa: E402

FAR_M = 3000.0
FIELDS = ("parcel.aadt_checked_m", "parcel.aadt", "parcel.aadt_year", "parcel.aadt_road",
          "parcel.aadt_m", "parcel.aadt_5yr_pct", "parcel.aadt_10yr_pct",
          "parcel.aadt_19yr_pct", "parcel.aadt_trend_yr")
# {property on the station: (field, years spanned)}. HIST_19 is the oldest the
# service carries — 2006 against a 2025 latest, so nineteen years, not twenty.
SPANS = (("AADT5", "parcel.aadt_5yr_pct", 5), ("AADT10", "parcel.aadt_10yr_pct", 10),
         ("AADT19", "parcel.aadt_19yr_pct", 19))


def load_stations() -> list:
    p = os.path.join(FACILITIES, "aadt.geojson")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run build_traffic.py first")
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("features", [])


# A ratio is only a growth rate if the denominator is a traffic count. TxDOT's
# older records include stations whose count is a handful of vehicles — a
# renumbered station, a service road logged before it carried through traffic —
# and dividing today's count by that produces arithmetic, not a trend. Wilbarger
# read "+164000% over 10 yr" beside 14,769 vehicles a day, off a base of nine;
# Jefferson read "+130440% over 19 yr" off a base of ten.
#
# Both bounds are measured, not guessed, over the 7.8 million parcels carrying a
# ten-year figure. The distribution's 99th percentile is 480%; above 1,000% the
# implied base has a median of 99 vehicles a day and 88% of cases sit under 500,
# which is the signature of a station record that changed identity rather than a
# road that grew. In the 300-1,000% band directly below it the implied base has
# a median of 1,380 and only 8% fall under 100 — those are real corridors, and
# they are left alone.
#
# Past either bound the span is simply absent and the row does not speak about
# it. A number a reader can see is wrong costs more than a number missing.
MIN_BASE_AADT = 100.0
MAX_GROWTH_PCT = 1000.0


def growth_pct(now, before) -> float | None:
    try:
        now, before = float(now), float(before)
    except (TypeError, ValueError):
        return None
    if before < MIN_BASE_AADT:
        return None
    pct = round((now - before) / before * 100.0, 1)
    return pct if abs(pct) <= MAX_GROWTH_PCT else None


def run(path: str, stations: list, dry: bool = False) -> dict:
    # Streamed, not loaded (cadio.read_lite): a giant county loaded whole is eight
    # gigabytes the box kills; the pass reads centroids and its own fields only.
    data, st = cadio.read_lite(path, _LITE_FIELDS)
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    # Only the stations that can be within reach of this county: 42,000
    # statewide against 1.5 million Harris parcels is sixty billion distances;
    # the few hundred inside the padded county box is seconds.
    bb = county_bbox(data); pad = FAR_M / 100000.0
    near = [f for f in stations
            if bb[0] - pad <= f["geometry"]["coordinates"][0] <= bb[2] + pad
            and bb[1] - pad <= f["geometry"]["coordinates"][1] <= bb[3] + pad]
    hits: list = Points(near, sum(lats) / len(lats)).nearest_many(lons, lats) if near else [None] * len(recs)
    n = hit = 0
    vals = []
    for rec, h in zip(recs, hits):
        n += 1
        for k in FIELDS:
            rec.pop(k, None)
        rec["parcel.aadt_checked_m"] = FAR_M
        if h is None or h[0] > FAR_M or h[1].get("AADT") is None:
            continue
        d, p = h
        rec["parcel.aadt"] = p["AADT"]
        if p.get("YEAR"):
            rec["parcel.aadt_year"] = p["YEAR"]
        if p.get("ROAD"):
            rec["parcel.aadt_road"] = p["ROAD"]
        rec["parcel.aadt_m"] = round(d, 1)
        longest = None
        for prop, field, years in SPANS:
            g = growth_pct(p.get("AADT"), p.get(prop))
            if g is not None:
                rec[field] = g
                longest = years
        if longest:
            rec["parcel.aadt_trend_yr"] = longest
        hit += 1
        vals.append(float(p["AADT"]))
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    vals.sort()
    return {"parcels": n, "stationed": hit, "stations": len(near),
            "median_aadt": vals[len(vals) // 2] if vals else None}


_OWN_FIELDS = tuple(sorted(FIELDS))
_LITE_FIELDS = ("location.lon", "location.lat") + _OWN_FIELDS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    stations = load_stations()
    paths = cadio.county_paths(a.cad_dir, a.county)
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, stations, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        med = f"median {r['median_aadt']:,.0f}/day" if r["median_aadt"] else "no station in reach"
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  station within {FAR_M/1000:.0f} km "
              f"{r['stationed']:9,d}  {med}  ({r['stations']:,d} stations in the box)  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

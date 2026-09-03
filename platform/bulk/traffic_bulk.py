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
    parcel.aadt_5yr_pct     change against the station's count five years earlier
A station is a point on a road, so a parcel 2 km from the station on a
different road gets that road's count: the popup says "at the nearest
station, not this frontage" every time, and FAR_M keeps the reach short.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from facilities_bulk import Points, FACILITIES                     # noqa: E402
from access_bulk import county_bbox                                # noqa: E402

FAR_M = 3000.0
FIELDS = ("parcel.aadt_checked_m", "parcel.aadt", "parcel.aadt_year", "parcel.aadt_road",
          "parcel.aadt_m", "parcel.aadt_5yr_pct")


def load_stations() -> list:
    p = os.path.join(FACILITIES, "aadt.geojson")
    if not os.path.exists(p):
        raise SystemExit(f"{p} missing — run build_traffic.py first")
    with open(p, encoding="utf-8") as fh:
        return json.load(fh).get("features", [])


def growth_pct(now, before) -> float | None:
    try:
        now, before = float(now), float(before)
    except (TypeError, ValueError):
        return None
    return round((now - before) / before * 100.0, 1) if before > 0 else None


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
    hits = Points(near, sum(lats) / len(lats)).nearest_many(lons, lats) if near else [None] * len(recs)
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
        g = growth_pct(p.get("AADT"), p.get("AADT5"))
        if g is not None:
            rec["parcel.aadt_5yr_pct"] = g
        hit += 1
        vals.append(float(p["AADT"]))
    if not dry:
        cadio.stamp(path, data, st, drop=_OWN_FIELDS)
    vals.sort()
    return {"parcels": n, "stationed": hit, "stations": len(near),
            "median_aadt": vals[len(vals) // 2] if vals else None}


_OWN_FIELDS = ('parcel.aadt', 'parcel.aadt_5yr_pct', 'parcel.aadt_checked_m', 'parcel.aadt_m', 'parcel.aadt_road', 'parcel.aadt_year')
_LITE_FIELDS = ('location.lon', 'location.lat', 'parcel.aadt', 'parcel.aadt_5yr_pct', 'parcel.aadt_checked_m', 'parcel.aadt_m', 'parcel.aadt_road', 'parcel.aadt_year')


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    stations = load_stations()
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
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

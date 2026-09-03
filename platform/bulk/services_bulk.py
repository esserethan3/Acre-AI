#!/usr/bin/env python3
"""
services_bulk — how far is the nearest hospital, fire station and school, and
is there a cemetery on or beside the land.
    python3 platform/bulk/services_bulk.py --county Llano [--dry-run]
    python3 platform/bulk/services_bulk.py --all
Reads the USGS structures points build_structures.py wrote and stamps, per
parcel, straight-line metres to:
    parcel.hospital / parcel.hospital_m         the nearest hospital or medical
                                                center within HOSPITAL_FAR_M
    parcel.fire_station / parcel.fire_station_m the nearest fire/EMS station
                                                within FIRE_FAR_M
    parcel.school / parcel.school_m             the nearest school within SCHOOL_FAR_M
    parcel.cemetery / parcel.cemetery_m         a cemetery within CEMETERY_M — a
                                                title and access fact: the public
                                                has a right of reasonable access
                                                to a cemetery across private land
                                                (Health & Safety Code 711.041)
    parcel.dam / parcel.dam_m                   a National Inventory of Dams dam
    parcel.dam_hazard / parcel.dam_storage_af   within DAM_M, with its hazard class
                                                (what is downstream, not its
                                                condition) and NID storage
    parcel.wind_project / parcel.wind_project_m the nearest wind turbine within
    parcel.wind_project_mw / parcel.turbines_5km WIND_M (USWTDB): its project, the
                                                project's MW, turbines within 5 km
    parcel.solar_project / parcel.solar_project_m / parcel.solar_project_mw
                                                the utility-scale solar project
                                                within SOLAR_M (USPVDB), its MW ac
    parcel.intermodal / parcel.intermodal_m     the nearest intermodal rail terminal
    parcel.port / parcel.port_m                 and port terminal within FREIGHT_M
                                                (NHS intermodal connectors)
    parcel.quake / parcel.quake_m / parcel.quake_mag / parcel.quakes_25km
                                                the nearest M2.5+ earthquake since
                                                2015 within QUAKE_M and the count —
                                                induced seismicity, a disposal-well
                                                fact, not a fault under the parcel
Straight-line miles are not drive time or a response time, and a point on a
compiled list is not a verified emergency room — the sentence says so.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from environment_bulk import Points                                # noqa: E402
from build_facilities import FACILITIES                            # noqa: E402

MI = 1609.344
HOSPITAL_FAR_M, FIRE_FAR_M, SCHOOL_FAR_M, CEMETERY_M, DAM_M, WIND_M = 100 * MI, 50 * MI, 50 * MI, 500.0, 2000.0, 5000.0
SOLAR_M, QUAKE_M, FREIGHT_M = 10000.0, 25000.0, 100 * MI
RADIUS = {"hospital": HOSPITAL_FAR_M, "fire": FIRE_FAR_M, "school": SCHOOL_FAR_M, "cemetery": CEMETERY_M, "dam": DAM_M,
          "turbine": WIND_M, "solar": SOLAR_M, "quake": QUAKE_M, "intermodal": FREIGHT_M, "port": FREIGHT_M}
KEY = {"hospital": "hospital", "fire": "fire_station", "school": "school", "cemetery": "cemetery", "dam": "dam",
       "turbine": "wind_project", "solar": "solar_project", "quake": "quake", "intermodal": "intermodal", "port": "port"}
EXTRA = {"dam": {"HAZARD": "parcel.dam_hazard", "STORAGE_AF": "parcel.dam_storage_af"},       # props carried beside the name
         "turbine": {"PROJECT_MW": "parcel.wind_project_mw"}, "solar": {"MW_AC": "parcel.solar_project_mw"},
         "quake": {"MAG": "parcel.quake_mag"}}
COUNT = {"turbine": (WIND_M, "parcel.turbines_5km"), "quake": (QUAKE_M, "parcel.quakes_25km")}   # counts, where one is a fact
FIELDS = (tuple(f"parcel.{k}{s}" for k in KEY.values() for s in ("", "_m"))
          + tuple(v for ex in EXTRA.values() for v in ex.values()) + tuple(v[1] for v in COUNT.values()))
LAYERS = {"structures.geojson": "build_structures", "dams.geojson": "build_dams", "wind_turbines.geojson": "build_wind",
          "solar_projects.geojson": "build_solar", "earthquakes.geojson": "build_quakes",
          "freight_terminals.geojson": "build_freight"}


def load_points() -> dict:
    """{KIND: [point features]} from the structures and dams layers."""
    by_kind: dict = {}
    for name, builder in LAYERS.items():
        p = os.path.join(FACILITIES, name)
        if not os.path.exists(p):
            raise SystemExit(f"{p} missing — run {builder}.py first")
        with open(p, encoding="utf-8") as fh:
            for f in json.load(fh).get("features", []):
                by_kind.setdefault((f.get("properties") or {}).get("KIND"), []).append(f)
    return by_kind


def run(path: str, points: dict, dry: bool = False) -> dict:
    data, st = cadio.read_lite(path, ("location.lon", "location.lat") + FIELDS)   # streamed: a giant stays under a gigabyte
    recs = [r for r in data.values() if isinstance(r, dict) and r.get("location.lon") is not None]
    if not recs:
        raise SystemExit("no coordinates")
    lons = [r["location.lon"] for r in recs]; lats = [r["location.lat"] for r in recs]
    lat0 = sum(lats) / len(lats)
    # Only the points that can be within each radius of the county box: the
    # layer is statewide (11,004 cemeteries) and a county needs its corner of it.
    bb = (min(lons), min(lats), max(lons), max(lats))

    def near(kind):
        pad = RADIUS[kind] / 100000.0
        out = []
        for f in points.get(kind, []):
            x, y = (f.get("geometry") or {}).get("coordinates", (None, None))[:2]
            if x is not None and bb[0] - pad <= x <= bb[2] + pad and bb[1] - pad <= y <= bb[3] + pad:
                out.append(f)
        return out
    hits = {kind: Points(near(kind), lat0).query(lons, lats, RADIUS[kind], count_within=COUNT.get(kind, (None,))[0])
            for kind in KEY}
    n: dict = {k: 0 for k in KEY}
    med: dict = {}
    for i, rec in enumerate(recs):
        for k in FIELDS:
            rec.pop(k, None)
        for kind, key in KEY.items():
            h = hits[kind][i]
            if h is None or h[0] is None:            # Points.query says (None, None, count) past the radius
                continue
            d, props, cnt = h
            rec[f"parcel.{key}_m"] = round(d, 1)
            if kind in COUNT and cnt:
                rec[COUNT[kind][1]] = int(cnt)
            rec[f"parcel.{key}"] = props.get("NAME") or (f"unnamed {kind}" if kind != "fire" else "fire/EMS station")
            for prop, field in EXTRA.get(kind, {}).items():
                if props.get(prop) is not None:
                    rec[field] = props[prop]
            n[kind] += 1
            med.setdefault(kind, []).append(d)
    if not dry:
        cadio.stamp(path, data, st, drop=FIELDS)
    for k, v in med.items():
        v.sort(); med[k] = v[len(v) // 2]
    return {"parcels": len(recs), "stamped": n, "median_m": med}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--county"); ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cad-dir", default=os.path.join(ROOT, "cad_local"))
    a = ap.parse_args()
    if not a.county and not a.all:
        ap.error("--county NAME or --all")
    points = load_points()
    paths = ([os.path.join(a.cad_dir, f"{a.county}.json")] if a.county else
             sorted(p for p in glob.glob(os.path.join(a.cad_dir, "*.json"))
                    if "." not in os.path.basename(p)[:-5] and not os.path.basename(p).startswith(".")))
    for p in paths:
        t0 = time.time()
        try:
            r = run(p, points, a.dry_run)
        except SystemExit as e:
            print(f"{os.path.basename(p)[:-5]}: {e}"); continue
        except Exception as e:
            print(f"{os.path.basename(p)[:-5]}: FAILED {e}"); continue
        s, m = r["stamped"], r["median_m"]
        print(f"{os.path.basename(p)[:-5]:16s} {r['parcels']:9,d} parcels  hospital {s['hospital']:9,d} (median {m.get('hospital', 0) / MI:5.1f} mi)  "
              f"fire {s['fire']:9,d} ({m.get('fire', 0) / MI:4.1f} mi)  school {s['school']:9,d} ({m.get('school', 0) / MI:4.1f} mi)  "
              f"cemetery within 500 m {s['cemetery']:7,d}  dam within 2 km {s['dam']:7,d}  turbine within 5 km {s['turbine']:7,d}  "
              f"solar within 10 km {s['solar']:7,d}  quake within 25 km {s['quake']:7,d}  "
              f"intermodal within 100 mi {s['intermodal']:7,d}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

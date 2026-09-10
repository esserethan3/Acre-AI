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
                                                WIND_M (USWTDB), and its project
    parcel.wind_project_mw / parcel.turbines_5km that project's MW, and how many
                                                turbines stand within 5 km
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
    parcel.bridge_posted                        the nearest bridge POSTED FOR LOAD or
                                                CLOSED within BRIDGE_M, named by the road
                                                it carries and what it crosses (FHWA NBI)
    parcel.bridge_posted_m                      how far that structure is, straight-line
    parcel.bridge_posted_tons_us                its operating rating in US short tons —
                                                the load the rating engineer allows,
                                                against a 40-ton legal load
    parcel.bridge_posted_status                 what NBI codes it as: posted for load,
                                                closed, or one of the rarer restrictions
    parcel.bridge_posted_carries                the road that structure carries
    parcel.bridges_posted_5mi                   how many posted or closed structures
                                                are within five miles
    parcel.bridge_low_clear                     the nearest structure with a coded
                                                vertical clearance under 30 m
    parcel.bridge_low_clear_m                   how far that structure is, straight-line
    parcel.bridge_low_clear_ft                  that clearance in feet — the number on
                                                the sign a driver reads
    parcel.bridge_on_road                       true when the nearest posted structure
                                                carries a road named as this parcel's
                                                nearest mapped road is named
    parcel.rail_xing                            the nearest OPEN AT-GRADE highway-rail
                                                crossing within XING_M, named by the
                                                street and the railroad (FRA Form 71)
    parcel.rail_xing_m                          how far that crossing is, straight-line
    parcel.rail_xing_access                     Public or Private — a private crossing
                                                exists by agreement with the railroad,
                                                not by right
    parcel.rail_xing_public                     the same fact as a boolean, because a
                                                screen filters on a flag, not a word
    parcel.rail_xing_devices                    gates, flashing lights, or passive —
                                                a passive crossing is the one a
                                                development can be made to upgrade
    parcel.rail_xing_railroad                   whose track it is
    parcel.rail_xing_trains_day                 through and switching trains per day
    parcel.rail_xings_3mi                       how many open at-grade crossings are
                                                within three miles
    parcel.rail_xing_on_road                    true when that crossing's street is
                                                named as this parcel's nearest mapped
                                                road is named
    parcel.obstacle                             the nearest structure standing 200 ft or
                                                more above ground within OBSTACLE_M,
                                                named by its kind and height (FAA DOF)
    parcel.obstacle_m                           how far it is, straight-line
    parcel.obstacle_ft                          how tall it is, above ground
    parcel.obstacle_type                        what the FAA calls it — TOWER, STACK,
                                                MET, REFINERY, CRANE
    parcel.obstacle_lit                         how it is lit at night, which is what a
                                                buyer standing on the tract will see
    parcel.obstacles_5mi                        how many such structures are within five
                                                miles
Straight-line miles are not drive time or a response time, and a point on a
compiled list is not a verified emergency room — the sentence says so.

THE BRIDGE READ IS PROXIMITY, NOT A ROUTE. NBI gives a point, not a network, so
a posted bridge 1.2 km away is a bridge 1.2 km away — it is not proof that this
tract's trucks must cross it, and its absence is not proof they need not. What
lifts it from proximity toward evidence is parcel.bridge_on_road: when the
posted structure carries a road of the same name as the parcel's own nearest
mapped road, the two facts are probably about the same piece of asphalt. Even
that is a name match, not a traversal, and the sentence says so. Proving it
needs a routed network and the actual access point, neither of which exists at
screening time.
"""
from __future__ import annotations
import argparse, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadio                                                       # noqa: E402
from environment_bulk import Points                                # noqa: E402
from build_facilities import FACILITIES                            # noqa: E402

MI = 1609.344
HOSPITAL_FAR_M, FIRE_FAR_M, SCHOOL_FAR_M, CEMETERY_M, DAM_M, WIND_M = 100 * MI, 50 * MI, 50 * MI, 500.0, 2000.0, 5000.0
SOLAR_M, QUAKE_M, FREIGHT_M = 10000.0, 25000.0, 100 * MI
# Five miles. Past that a straight-line bridge read stops carrying information
# about this tract's way out and starts describing the county's road network.
BRIDGE_M = 5 * MI
# Three miles for crossings, not five. There are 13,986 of them against 3,594
# restricting bridges, so the same radius would put a crossing near almost
# every tract in a rail county and describe the corridor rather than the
# tract's way out. The name match is what carries the signal either way.
XING_M = 3 * MI
# Five miles for obstacles. A 2,000 ft broadcast mast is visible far further,
# but past five miles it stops being a fact about this tract and becomes a fact
# about the horizon.
OBSTACLE_M = 5 * MI
RADIUS = {"hospital": HOSPITAL_FAR_M, "fire": FIRE_FAR_M, "school": SCHOOL_FAR_M, "cemetery": CEMETERY_M, "dam": DAM_M,
          "turbine": WIND_M, "solar": SOLAR_M, "quake": QUAKE_M, "intermodal": FREIGHT_M, "port": FREIGHT_M,
          "bridge_posted": BRIDGE_M, "bridge_lowclear": BRIDGE_M, "rail_crossing": XING_M,
          "obstacle": OBSTACLE_M}
KEY = {"hospital": "hospital", "fire": "fire_station", "school": "school", "cemetery": "cemetery", "dam": "dam",
       "turbine": "wind_project", "solar": "solar_project", "quake": "quake", "intermodal": "intermodal", "port": "port",
       "bridge_posted": "bridge_posted", "bridge_lowclear": "bridge_low_clear",
       "rail_crossing": "rail_xing", "obstacle": "obstacle"}
EXTRA = {"dam": {"HAZARD": "parcel.dam_hazard", "STORAGE_AF": "parcel.dam_storage_af"},       # props carried beside the name
         "turbine": {"PROJECT_MW": "parcel.wind_project_mw"}, "solar": {"MW_AC": "parcel.solar_project_mw"},
         "quake": {"MAG": "parcel.quake_mag"},
         "bridge_posted": {"RATING_TONS_US": "parcel.bridge_posted_tons_us",
                           "STATUS": "parcel.bridge_posted_status",
                           "CARRIES": "parcel.bridge_posted_carries"},
         "bridge_lowclear": {"CLEARANCE_FT": "parcel.bridge_low_clear_ft"},
         "rail_crossing": {"ACCESS": "parcel.rail_xing_access",
                           # The word for the sentence AND the boolean for the
                           # criteria index: "public crossings only" is a filter,
                           # and filtering a string is how a screen goes wrong.
                           "PUBLIC": "parcel.rail_xing_public",
                           "DEVICES": "parcel.rail_xing_devices",
                           "RAILROAD": "parcel.rail_xing_railroad",
                           "TRAINS_PER_DAY": "parcel.rail_xing_trains_day"},
         "obstacle": {"AGL_FT": "parcel.obstacle_ft", "TYPE": "parcel.obstacle_type",
                      "LIGHTING": "parcel.obstacle_lit"}}
COUNT = {"turbine": (WIND_M, "parcel.turbines_5km"), "quake": (QUAKE_M, "parcel.quakes_25km"),
         "bridge_posted": (BRIDGE_M, "parcel.bridges_posted_5mi"),
         "rail_crossing": (XING_M, "parcel.rail_xings_3mi"),
         "obstacle": (OBSTACLE_M, "parcel.obstacles_5mi")}   # counts, where one is a fact
FIELDS = (tuple(f"parcel.{k}{s}" for k in KEY.values() for s in ("", "_m"))
          + tuple(v for ex in EXTRA.values() for v in ex.values()) + tuple(v[1] for v in COUNT.values())
          )
# Two layers answer "is this thing on the road this parcel actually uses" the
# same way: match the road name the layer carries against the road name the
# roads pass stamped. {kind: (property holding the layer's road name, field)}.
ON_ROAD = {"bridge_posted": ("CARRIES", "parcel.bridge_on_road"),
           "rail_crossing": ("STREET", "parcel.rail_xing_on_road")}
FIELDS = FIELDS + tuple(f for _, f in ON_ROAD.values())
# Read but never written: the roads pass's name for this parcel's nearest mapped
# road, which is what turns a nearby structure into a probably-relevant one.
ROAD_FIELD = "parcel.nearest_road"
LAYERS = {"structures.geojson": "build_structures", "dams.geojson": "build_dams", "wind_turbines.geojson": "build_wind",
          "solar_projects.geojson": "build_solar", "earthquakes.geojson": "build_quakes",
          "freight_terminals.geojson": "build_freight", "bridges.geojson": "build_bridges",
          "rail_crossings.geojson": "build_crossings", "obstacles.geojson": "build_obstacles"}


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


# Route designations first, longest phrase first, so "county road 220" becomes
# "cr 220" BEFORE "road" is dropped as a type word. Order matters: putting
# "farm to market" after "farm to market road" would leave a stray "road".
_ROAD_ROUTES = (("farm to market road", "fm"), ("ranch to market road", "rm"),
                ("farm to market", "fm"), ("ranch to market", "rm"),
                ("county road", "cr"), ("park road", "pr"), ("ranch road", "rr"),
                ("interstate highway", "ih"), ("state highway", "sh"),
                ("state hwy", "sh"), ("us highway", "us"), ("u s highway", "us"),
                ("business", "bus"), ("interstate", "ih"), ("f m", "fm"), ("u s", "us"))
# Type words carry no identity: 'Main St' and 'MAIN STREET' are one road.
_ROAD_NOISE = ("road", "rd", "street", "st", "avenue", "ave", "drive", "dr",
               "lane", "ln", "highway", "hwy", "boulevard", "blvd")


def _road_key(name: str | None) -> str | None:
    """A road name reduced to what two sources would agree on.

    TxDOT calls it 'FM 1980' and NBI calls it 'F M 1980'; one writes 'CR 220'
    and the other 'COUNTY ROAD 220'. Expanding the route designations, dropping
    the type words and squeezing out every non-alphanumeric leaves 'fm1980' and
    'cr220', which match. It is deliberately crude: this key only ever
    qualifies a bridge ALREADY within five miles, so a false match costs a
    caveat on one parcel while being too strict costs the whole signal. What it
    must NOT do is collapse two different routes — 'US 190' and 'SH 190' keep
    their prefixes and stay apart.
    """
    if not name:
        return None
    txt = " ".join("".join(c if c.isalnum() else " " for c in str(name).lower()).split())
    for phrase, short in _ROAD_ROUTES:
        txt = txt.replace(phrase, short)
    key = "".join(w for w in txt.split() if w not in _ROAD_NOISE)
    return key or None


def same_road(parcel_road: str | None, bridge_carries: str | None) -> bool:
    a, b = _road_key(parcel_road), _road_key(bridge_carries)
    return bool(a and b and a == b)


def run(path: str, points: dict, dry: bool = False) -> dict:
    data, st = cadio.read_lite(path, ("location.lon", "location.lat", ROAD_FIELD) + FIELDS)   # streamed: a giant stays under a gigabyte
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
            if kind in ON_ROAD:
                prop, field = ON_ROAD[kind]
                if same_road(rec.get(ROAD_FIELD), props.get(prop)):
                    rec[field] = True
                    n[field] = n.get(field, 0) + 1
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
    paths = cadio.county_paths(a.cad_dir, a.county)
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
              f"posted bridge within 5 mi {s['bridge_posted']:7,d} (on the parcel's own road {s.get('parcel.bridge_on_road', 0):6,d})  "
              f"low clearance within 5 mi {s['bridge_lowclear']:7,d}  "
              f"rail crossing within 3 mi {s['rail_crossing']:7,d} (on the parcel's own road {s.get('parcel.rail_xing_on_road', 0):6,d})  "
              f"200 ft+ structure within 5 mi {s['obstacle']:7,d}  "
              f"({time.time()-t0:.0f}s{', dry run' if a.dry_run else ''})", flush=True)


if __name__ == "__main__":
    main()

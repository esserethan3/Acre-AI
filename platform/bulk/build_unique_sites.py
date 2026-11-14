#!/usr/bin/env python3
"""
build_unique_sites — the sites the Texas Legislature has designated as of unique value for the construction of a
reservoir and the river and stream segments it has designated as of unique ecological value (Water Code § 16.051(f),
(g)), with those the 2027 State Water Plan recommends it designate, from TWDB's geodatabase of them:

    python3 platform/bulk/build_unique_sites.py

    data/water/unique_sites.json   {"meta": …, "site_columns": […], "sites": [[…], …],
                                    "segment_columns": […], "segments": [{"p": […], "lines": [[[lon, lat], …], …]}, …]}

THE FILE. TWDB's Designated_Streams_Reservoirs_TWDB_2021.gdb (ArcGIS Online item 7d77974afaa1440ea24bfdf5631cd6f1,
staged in TWDB's twdb-gis-data bucket, last modified 2025-08-18): four feature classes in Texas Centric Albers Equal
Area (EPSG:6580) — reservoir sites designated (22 points) and recommended (3), and stream segments the file calls
designated (5 lines) and recommended (25). It is the only such file TWDB stages (the bucket's listing, 2026-11-07).

THE STREAM LAYERS' NAMES ARE THE WRONG WAY ROUND, and the store does not carry them forward. The five lines the file
calls designated — Alamito Creek (TPWT), Black Cypress Bayou, Black Cypress Creek, Pecan Bayou and Terlingua Creek — are
exactly the five that the 2022 and 2027 State Water Plans both ask the Legislature to designate (Legislative
Recommendation 1 in each), and the 2027 plan (adopted 2026-07-23) still calls them recommendations. The 25 the file
calls recommended are the designated ones: the five Region L segments of H.B. 1016 (84th Legislature, effective
2015-09-01, whose text names them; the layer's own note on each reads "Lege designation effective 9/1/15"), and the
twenty reaches of Regions E and H that S.B. 3 (80th Legislature, 2007) § 4.02 designated by reference to "those river
or stream segment sites recommended in the 2007 state water plan" — nineteen segments, Armand Bayou in two reaches (the
2007 plan's Region H chapter endorses designating "the eight ecologically unique stream segments recommended in the 2006
Region H Regional Water Plan", nine reaches here; both plans count 19 from S.B. 3 and five from H.B. 1016). So each
segment's status is set from those acts, by name, and the build stops if the file's two stream layers no longer hold
exactly these names: a corrected or changed file is read again by hand before anything is written.

THE RESERVOIR SITES. Three designated before the 80th Legislature (Allens Creek by S.B. 1593 of the 76th; Post by H.B.
3096 of the 77th, 2001; Lake Columbia by S.B. 1362 of the 78th, 2003), as the 2022 and 2027 plans give them; nineteen by
S.B. 3 through Water Code § 16.051(g-1), whose designation "terminates on September 1, 2015, unless there is an
affirmative vote by a proposed project sponsor to make expenditures necessary in order to construct or file applications
for permits required in connection with the construction of the reservoir under federal or state law" — a vote this file
does not record, so the store says which sites the rule reaches and no more; and Lake Ringgold, one of the nineteen,
designated again by H.B. 1042 (84th Legislature, 2015) under § 16.051(g), which carries no such end. The 2027 State
Water Plan, and its proposed Amendment No. 1 alike, recommend four sites: three are in the file (Millers Creek
Reservoir Augmentation, which the plan calls Millers Creek Off-Channel Reservoir, also known as Lake Creek Reservoir;
Coryell County Off-Channel Reservoir; Parkhouse II (North), the plan's George Parkhouse Reservoir II (North)), and the
fourth, George Parkhouse Reservoir I (South), is not, so meta names it with no position.

A POINT, NOT A POOL. Each site is one point (its LAT and LONG fields, which its geometry reproduces to the millimetre),
not the reservoir's footprint: nothing here says whether land lies in a future pool or in land taken for mitigation. A
site's counties are the file's (its "Sommervell" is Somervell County); the build stops if one is not a Texas county or
the point lies more than 100 m outside all of them (Allens Creek's, which the file places in Austin County, lies 7 m over
the Brazos in Fort Bend).

THE PLAN'S PROJECTS. For each site the 2027 State Water Plan's workbook (data/water/swp_2027.json, held) is searched for
the projects that ARE that reservoir — by a name pattern read by hand on 2026-11-07, never a conveyance, intake or
treatment project that would draw on it — and each one's recommendation, sponsors, online decade and capital cost are
kept. The build stops if a pattern finds nothing in the workbook it was read against.

Positions are the file's own: the sites' LAT and LONG as published, the lines inverse-projected from EPSG:6580 to NAD83
(2011) geographic (EPSG:6318) with no datum shift and kept to eight decimals (positions.keep); NAD83(2011) and WGS84
differ here by about a metre. Each segment's counties are the county boundaries (data/boundaries/tx_counties.geojson)
it runs at least 100 m inside, so a line that only touches a county does not count there. The download
follows the network rule (netrule.retry) and must be the length the server states.
"""
from __future__ import annotations

import collections
import hashlib
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netrule                                                     # noqa: E402
from arcgis_pull import in_texas                                   # noqa: E402
from positions import keep                                         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "water", "unique_sites.json")
RAW = os.path.join(ROOT, "data", "water", "raw", "unique_sites")
SWP = os.path.join(ROOT, "data", "water", "swp_2027.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
URL = ("https://s3.amazonaws.com/twdb-gis-data/Staged/office-of-planning/flood-planning/flood-data/hydrology/"
       "Designated_Streams_Reservoirs_TWDB_2021.gdb.zip")
ITEM = "https://www.arcgis.com/home/item.html?id=7d77974afaa1440ea24bfdf5631cd6f1"
GDB = "Designated_Streams_Reservoirs_TWDB_2021.gdb"
FILE = GDB + ".zip"
CRS = "EPSG:6580"
MILE_M = 1609.344
COUNTY_MIN_M = 100.0
# A site's point must lie in, or within this of, a county the file names for it (Allens Creek's point, which the file
# places in Austin County, lies 7 m over the Brazos in Fort Bend: measured 2026-11-07).
SITE_COUNTY_M = 100.0
# The file's own spellings of county names that the county boundaries spell otherwise.
COUNTY_SPELLING = {"Sommervell": "Somervell"}

LAYERS = {
    "sites_designated": "Reservoir_Unique_Sites_Desig_TWDB_2021",
    "sites_recommended": "Reservoirs_Unique_Sites_Recommended_TWDB_2021",
    "segments_file_calls_designated": "Streams_Eco_Sig_Desig_TWDB_2021",
    "segments_file_calls_recommended": "Streams_Eco_Sig_Recommended_TWDB_2021",
}

# What each status rests on, read 2026-11-07. Hashes are of the bytes read that day.
EVIDENCE = [
    {"what": "Water Code chapter 16 (§§ 16.051, 16.143, 16.144), current through S.B. 1268 (89th Legislature, 2025)",
     "url": "https://statutes.capitol.texas.gov/Docs/WA/htm/WA.16.htm",
     "served_from": "https://tcss.legis.texas.gov/resources/WA/htm/WA.16.htm",
     "sha256": "75595e7ca2a45757c21fbfdde034c0cf8cdb11d3acdd1852b2c8cbad778293e2"},
    {"what": "S.B. 3, 80th Legislature (2007), enrolled: §§ 3.01-3.02, 4.01-4.03",
     "url": "https://capitol.texas.gov/tlodocs/80R/billtext/html/SB00003F.htm",
     "sha256": "ba12781efd24bb528cb8c1d973c17b88336f9964143be35953dfb6fb004239b0"},
    {"what": "H.B. 1016, 84th Legislature (2015), enrolled: the five Region L segments, effective 2015-09-01",
     "url": "https://capitol.texas.gov/tlodocs/84R/billtext/html/HB01016F.htm",
     "sha256": "384f83e71ac034e54cee8ce7c15909504167f4a029a8dbf0a02155baf2803adc"},
    {"what": "H.B. 1042, 84th Legislature (2015), enrolled: the Ringgold reservoir site",
     "url": "https://capitol.texas.gov/tlodocs/84R/billtext/html/HB01042F.htm",
     "sha256": "5abf6d7a20bee3041924c540dc7558688b4a8d4a3f932d9b3122d29e4ee7c93b"},
    {"what": "2027 State Water Plan, Phase I (adopted by TWDB's Board 2026-07-23), pp. 36-42: Legislative "
             "Recommendations 1 and 2",
     "url": "https://www.twdb.texas.gov/waterplanning/swp/2027/docs/SWP27-Water-For-Texas.pdf",
     "sha256": "b24b2c23455a66a397cae6f826468d16878f9b1b90e60802d30670ed94fc3771"},
    {"what": "Proposed 2027 State Water Plan Amendment No. 1, §§ 2.1.1-2.1.2 (the same recommendations)",
     "url": "https://www.twdb.texas.gov/waterplanning/swp/2027/docs/Draft2027SWP-Water-For-Texas-Amd1.pdf",
     "sha256": "b24c17321e71ac37184beb13f5b5cfb8156830fd083c59db00105b48a97e3e1e"},
    {"what": "2022 State Water Plan, chapter 2, pp. 29-33 (Figures 2-1 to 2-3)",
     "url": "https://www.twdb.texas.gov/waterplanning/swp/2022/docs/SWP22-Water-For-Texas.pdf",
     "sha256": "de88df9bd6c13e682bb03f9042dcd72e3bc10921d1f07459661431671d84596f"},
    {"what": "2007 State Water Plan, Region H chapter: the eight segments of the 2006 Region H plan",
     "url": "https://www.twdb.texas.gov/publications/State_Water_Plan/2007/2007StateWaterPlan/"
            "CHAPTER%202_REGIONAL%20H_FINAL%20112706.pdf",
     "sha256": "1a0e96a8a723c54d331a7448c2a4f691ee0026b93681f4b71102a112341b61a0"},
    {"what": "TWDB, 'Designating Unique Stream Segments and Unique Reservoir Sites' (January 2019)",
     "url": "https://www.twdb.texas.gov/waterplanning/rwp/education/USS_URS.pdf",
     "sha256": "576af317fab1cae479b3167b7beb7638d01fabff7e8ab9d34d07937499416ec7"},
]

# Stream segments, by the file's SEG_NAME.
SEG_RECOMMENDED = frozenset({"Alamito Creek TPWT", "Black Cypress Bayou", "Black Cypress Creek", "Pecan Bayou",
                             "Terlingua Creek"})
SEG_HB1016 = frozenset({"Sabinal River", "Frio River", "Nueces River", "Comal River", "San Marcos River"})
SEG_SB3 = frozenset({
    # Region E (Far West Texas): eleven reaches
    "Rio Grande", "Choza Creek", "Alamito Creek BBRSP", "Upper Cherry Creek", "Cienega Creek (BBRSP)",
    "Little Aguja Creek", "Independence Creek", "Limpia Creek", "McKittrick Canyon Creek", "Cienega Creek (CMSNA)",
    "Madera Creek",
    # Region H: nine reaches, Armand Bayou in two
    "Austin Bayou, Tidal", "Cedar Creek Lake", "Big Creek, San Jacinto County", "Bastrop Bayou, Tidal", "Menard Creek",
    "Armand Bayou, Above Tidal", "Oyster Bayou", "Armand Bayou, Tidal", "Big Creek, Fort Bend County"})
# Region D's plan conditions its three on clarifying legislation (2027 State Water Plan, pp. 37-38).
SEG_REGION_D_CONDITIONED = frozenset({"Black Cypress Bayou", "Black Cypress Creek", "Pecan Bayou"})
ACT_SB3_SEG = "S.B. 3 (80th Legislature, 2007)"
ACT_HB1016 = "H.B. 1016 (84th Legislature, effective 2015-09-01)"
ACT_PLAN_SEG = "the 2027 State Water Plan's Legislative Recommendation 1"

# Reservoir sites, by the file's ResSite_UR.
SITES_BEFORE_80TH = {"Allens Creek Reservoir": "S.B. 1593 (76th Legislature)",
                     "Post Reservoir": "H.B. 3096 (77th Legislature, 2001)",
                     "Lake Columbia": "S.B. 1362 (78th Legislature, 2003)"}
SITES_SB3 = frozenset({
    "Lake Ringgold", "Lower Bois d'Arc Reservoir", "Lake Ralph Hall", "Muenster Reservoir", "Tehuacana Reservoir",
    "Marvin Nichols", "Cedar Ridge Reservoir", "Brushy Creek Reservoir", "Wheeler Branch Reservoir",
    "Little River Reservoir", "Bedias Reservoir", "Lake Fastrill", "Goldthwaite Reservoir",
    "Brownsville Weir & Reservoir", "Nueces Off-Channel Reservoir", "Jim Bertram - Lake 7", "Jim Bertram - Lake 8",
    "Texana (Palmetto Bend) Stage II", "Little River Off-Channel Reservoir"})
RINGGOLD = "Lake Ringgold"
ACT_SB3_SITE = "S.B. 3 (80th Legislature, 2007), through Water Code § 16.051(g-1)"
ACT_RINGGOLD = "S.B. 3 (80th Legislature, 2007), and again by H.B. 1042 (84th Legislature, 2015)"
ACT_PLAN_SITE = "the 2027 State Water Plan's Legislative Recommendation 2"
SITES_RECOMMENDED = {"Millers Creek Reservoir Augmentation": "Millers Creek Off-Channel Reservoir (also known as Lake "
                                                             "Creek Reservoir)",
                     "Coryell County Off-Channel Reservoir": "Coryell County Off-Channel Reservoir",
                     "Parkhouse II (North)": "George Parkhouse Reservoir II (North)"}
UNPLACED = ["George Parkhouse Reservoir I (South)"]
NOTE_BEFORE, NOTE_DURING = "Designated prior to 80th TX Leg", "Designated during 80th TX Leg"

# The 2027 workbook's projects that ARE each reservoir, read 2026-11-07 against workbook version 1. A site with no
# pattern has no such project there (its matches are conveyance, intake, treatment or another lake's, or none).
PROJECTS = {
    "Allens Creek Reservoir": r"^Allens Creek Reservoir$",
    "Lake Columbia": r"Lake Columbia$",
    "Post Reservoir": r"Lubbock Post Reservoir$",
    "Lake Ringgold": r"^Lake Ringgold$",
    "Tehuacana Reservoir": r"Tehuacana Reservoir$",
    "Marvin Nichols": r"^Marvin Nichols\b",
    "Cedar Ridge Reservoir": r"^Cedar Ridge Reservoir$",
    "Brushy Creek Reservoir": r"^Brushy Creek Reservoir\b",
    "Brownsville Weir & Reservoir": r"Brownsville-Matamoros Weir and Reservoir",
    "Jim Bertram - Lake 7": r"Jim Bertram Lake 7$",
    "Millers Creek Reservoir Augmentation": r"Lake Creek Reservoir$",
    "Coryell County Off-Channel Reservoir": r"^Coryell County Off Channel Reservoir\b",
    "Parkhouse II (North)": r"George Parkhouse (Reservoir \()?North\)?$",
    "George Parkhouse Reservoir I (South)": r"George Parkhouse (Reservoir \()?South\)?$",
}

SITE_COLUMNS = ["name", "plan_name", "status", "act", "lapse_rule", "counties", "region", "lat", "lon", "projects"]
SEGMENT_COLUMNS = ["name", "status", "act", "region", "counties", "miles", "description", "note"]
PROJECT_COLUMNS = ["id", "name", "recommendation", "online", "sponsors", "capital_cost"]


def _clean(v) -> str | None:
    s = " ".join(str(v or "").split())
    return s or None


def fetch(log=print) -> dict:
    """Download the file into RAW under the network rule; its length must be the one the server states."""
    def _get():
        req = urllib.request.Request(URL, headers={"User-Agent": "acre-ai water/1.0"})
        with urllib.request.urlopen(req, timeout=300) as r:
            body = r.read()
            stated = r.headers.get("Content-Length")
            if stated is not None and int(stated) != len(body):
                raise OSError(f"{len(body):,} bytes read against the {int(stated):,} stated")
            return body, dict(r.headers)
    body, headers = netrule.retry(_get, "TWDB's designated streams and reservoirs file")
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, FILE)
    with open(path + ".part", "wb") as fh:
        fh.write(body)
    os.replace(path + ".part", path)
    log(f"fetched {FILE} ({len(body):,} bytes)")
    return {"path": path, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(),
            "last_modified": headers.get("Last-Modified"), "etag": (headers.get("ETag") or "").strip('"') or None}


def _layer(src: str, name: str):
    """(field names, field arrays, shapely geometries) of one feature class, which must be in the expected CRS."""
    import shapely
    from pyogrio import raw, read_info
    info = read_info(src, layer=name)
    if str(info.get("crs") or "") != CRS:
        raise RuntimeError(f"{name} is in {info.get('crs')!r}, not {CRS}; nothing is written")
    meta, _fids, geom, fields = raw.read(src, layer=name, return_fids=True)
    return list(meta["fields"]), fields, list(shapely.from_wkb(geom))


def _check_names(have: set, want: set, what: str) -> None:
    if have != want:
        raise RuntimeError(f"{what}: the file now holds {sorted(have - want)} and lacks {sorted(want - have)} against the "
                           "names read on 2026-11-07; read the file against the acts and the state water plan again "
                           "before anything is written")


def projects_for(name: str, workbook: dict) -> list[list]:
    pat = PROJECTS.get(name)
    if not pat:
        return []
    out = []
    for pid, p in sorted((workbook.get("projects") or {}).items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        if re.search(pat, str(p.get("name") or "")):
            out.append([pid, p.get("name"), p.get("recommendation"), p.get("online"), list(p.get("sponsors") or []),
                        p.get("capital_cost")])
    if not out:
        raise RuntimeError(f"{name}: the 2027 workbook carries no project matching {pat!r}, which found one on "
                           "2026-11-07; read the workbook again before anything is written")
    # The recommended strategy first, then alternatives.
    return sorted(out, key=lambda r: (r[2] != "Recommended", int(r[0]) if str(r[0]).isdigit() else 0))


def _county_index():
    import shapely
    from shapely.strtree import STRtree
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    geoms = [shapely.geometry.shape(f["geometry"]) for f in feats]
    return STRtree(geoms), geoms, [f["properties"]["name"] for f in feats]


def _check_site_counties(name: str, counties: list[str], lat: float, lon: float, idx, geod) -> None:
    """Every county the file names for a site is a Texas county, and the site's point lies in or within SITE_COUNTY_M of
    one of them; else nothing is written."""
    import shapely
    from shapely.ops import nearest_points
    _tree, geoms, names = idx
    by_name = dict(zip(names, geoms))
    unknown = [c for c in counties if c not in by_name]
    if unknown or not counties:
        raise RuntimeError(f"{name}: the file names counties {counties}, of which {unknown} are not Texas counties; "
                           "nothing is written")
    p = shapely.Point(lon, lat)
    best = min(geod.inv(lon, lat, q.x, q.y)[2] if not by_name[c].contains(p) else 0.0
               for c in counties for q in [nearest_points(by_name[c], p)[0]])
    if best > SITE_COUNTY_M:
        raise RuntimeError(f"{name}: its point lies {best:,.0f} m from the counties the file names ({counties}); nothing "
                           "is written")


def _counties_crossed(lines: list, idx, geod) -> list[str]:
    """The counties a segment runs at least COUNTY_MIN_M inside (on GRS80): a line that only touches a county line, or
    strays a few metres over it where two digitizings disagree (the Frio and the Nueces 22 m and 30 m into Real County,
    Menard Creek 9 m into Hardin, Oyster Bayou touching Galveston: measured 2026-11-07), is not in that county."""
    import shapely
    tree, geoms, names = idx
    g = shapely.MultiLineString([[tuple(p) for p in part] for part in lines])
    out = set()
    for i in tree.query(g, predicate="intersects"):
        inside = g.intersection(geoms[i])
        if sum(geod.geometry_length(p) for p in shapely.get_parts(inside)) >= COUNTY_MIN_M:
            out.add(names[i])
    return sorted(out)


def build(fetched: dict | None = None, out_path: str = OUT) -> dict:
    import shapely
    from pyproj import Geod, Transformer
    fetched = fetched or fetch()
    read_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    src = f"/vsizip/{os.path.abspath(fetched['path'])}/{GDB}"
    with open(SWP, encoding="utf-8") as fh:
        workbook = json.load(fh)
    to_geo = Transformer.from_crs(CRS, "EPSG:6318", always_xy=True)
    geod = Geod(ellps="GRS80")
    cidx = _county_index()

    # Reservoir sites.
    sites, layer_counts = [], {}
    for key in ("sites_designated", "sites_recommended"):
        cols, fields, geoms = _layer(src, LAYERS[key])
        layer_counts[LAYERS[key]] = len(geoms)
        col = {c: fields[i] for i, c in enumerate(cols)}
        names = {_clean(n) for n in col["ResSite_UR"]}
        _check_names(names, set(SITES_BEFORE_80TH) | SITES_SB3 if key == "sites_designated" else set(SITES_RECOMMENDED),
                     LAYERS[key])
        for i, g in enumerate(geoms):
            name = _clean(col["ResSite_UR"][i])
            if name is None:
                raise RuntimeError(f"{LAYERS[key]}: a row names no site; nothing is written")
            lat, lon = float(col["LAT"][i]), float(col["LONG"][i])
            x, y = to_geo.transform(g.x, g.y)
            if geod.inv(x, y, lon, lat)[2] > 1.0:
                raise RuntimeError(f"{name}: its LAT/LONG and its geometry disagree by more than a metre; nothing is "
                                   "written")
            if not in_texas(lat, lon):
                raise RuntimeError(f"{name}: no position in Texas ({lat}, {lon}); nothing is written")
            if key == "sites_designated":
                note = _clean(col["Notes"][i])
                want = NOTE_BEFORE if name in SITES_BEFORE_80TH else NOTE_DURING
                if note != want:
                    raise RuntimeError(f"{name}: the file's note is {note!r}, not {want!r}; nothing is written")
                act = (SITES_BEFORE_80TH.get(name) or (ACT_RINGGOLD if name == RINGGOLD else ACT_SB3_SITE))
                status, plan_name, lapse = "designated", None, name in SITES_SB3 and name != RINGGOLD
            else:
                act, status, plan_name, lapse = ACT_PLAN_SITE, "recommended", SITES_RECOMMENDED[name], False
            counties = [COUNTY_SPELLING.get(c.strip(), c.strip()) for c in str(col["County"][i] or "").split(",")
                        if c.strip()]
            _check_site_counties(name, counties, lat, lon, cidx, geod)
            sites.append([name, plan_name, status, act, lapse, counties, _clean(col["Region"][i]), keep(lat), keep(lon),
                          projects_for(name, workbook)])

    # Stream segments: status from the acts and the plans, not from the layer that holds them.
    idx = cidx
    segments, named = [], {}
    for key in ("segments_file_calls_designated", "segments_file_calls_recommended"):
        cols, fields, geoms = _layer(src, LAYERS[key])
        layer_counts[LAYERS[key]] = len(geoms)
        col = {c: fields[i] for i, c in enumerate(cols)}
        named[key] = {_clean(n) for n in col["SEG_NAME"]}
        for i, g in enumerate(geoms):
            name = _clean(col["SEG_NAME"][i])
            if name in SEG_RECOMMENDED:
                status, act = "recommended", ACT_PLAN_SEG
            elif name in SEG_HB1016:
                status, act = "designated", ACT_HB1016
            elif name in SEG_SB3:
                status, act = "designated", ACT_SB3_SEG
            else:
                raise RuntimeError(f"stream segment {name!r} is not one read on 2026-11-07; nothing is written")
            lines, metres = [], 0.0
            for part in shapely.get_parts(g):
                xy = shapely.get_coordinates(part)
                lon, lat = to_geo.transform(xy[:, 0], xy[:, 1])
                pts = [[keep(a), keep(b)] for a, b in zip(lon, lat)]
                if not all(in_texas(p[1], p[0]) for p in pts):
                    raise RuntimeError(f"stream segment {name}: a vertex outside Texas; nothing is written")
                lines.append(pts)
                metres += geod.line_length(list(lon), list(lat))
            segments.append({"p": [name, status, act, _clean(col["Region"][i]), _counties_crossed(lines, idx, geod),
                                   round(metres / MILE_M, 1), _clean(col["SEG_DESCRI"][i]), _clean(col["Notes"][i])],
                             "lines": lines})
    _check_names(named["segments_file_calls_designated"], set(SEG_RECOMMENDED),
                 LAYERS["segments_file_calls_designated"] + " (which holds the plans' five recommended segments)")
    _check_names(named["segments_file_calls_recommended"], set(SEG_SB3 | SEG_HB1016),
                 LAYERS["segments_file_calls_recommended"] + " (which holds the designated segments)")

    unplaced = [{"name": n, "status": "recommended", "act": ACT_PLAN_SITE, "projects": projects_for(n, workbook)}
                for n in UNPLACED]
    st = collections.Counter(s[2] for s in sites)
    sg = collections.Counter(s["p"][1] for s in segments)
    wm = workbook.get("meta") or {}
    meta = {
        "source": "Texas Water Development Board — Designated_Streams_Reservoirs_TWDB_2021.gdb: unique reservoir sites "
                  "and ecologically unique river and stream segments, designated and recommended",
        "source_url": URL,
        "item": ITEM,
        "file": {k: fetched.get(k) for k in ("bytes", "sha256", "last_modified", "etag")},
        "read_at": read_at,
        "retrieved": read_at[:10],
        "layers": layer_counts,
        "layer_names_note": ("The file's stream layer named Desig holds the five segments the 2022 and 2027 State Water "
                             "Plans recommend for designation, and the one named Recommended holds the 25 designated "
                             "reaches (S.B. 3, 2007; H.B. 1016, 2015). Status here is set from the acts and the plans, "
                             "by name."),
        "frame": "sites: the file's LAT and LONG; lines: EPSG:6580 inverse-projected to NAD83(2011) geographic "
                 "(EPSG:6318), no datum shift; eight decimals",
        "evidence": EVIDENCE,
        "workbook": {"cycle": wm.get("cycle"), "file": wm.get("file"), "version": wm.get("workbook_version"),
                     "retrieved": wm.get("retrieved")},
        "site_counts": dict(st), "segment_counts": dict(sg),
        "lapse_rule_sites": sum(1 for s in sites if s[4]),
        "recommended_without_position": unplaced,
        "note": ("A site is one point, not the reservoir's pool: nothing here says whether land lies in a future lake or "
                 "its mitigation land. Water Code § 16.051(g-1) ended the designation of the sites S.B. 3 designated "
                 "on 2015-09-01 unless a proposed project sponsor voted to spend on the reservoir's construction or "
                 "permits; the file records no such vote, and lapse_rule marks the sites the rule reaches."),
    }
    doc = {"meta": meta, "site_columns": SITE_COLUMNS, "project_columns": PROJECT_COLUMNS,
           "sites": sorted(sites, key=lambda s: s[0]), "segment_columns": SEGMENT_COLUMNS,
           "segments": sorted(segments, key=lambda s: s["p"][0])}
    tmp = out_path + ".part"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp, out_path)
    return meta


if __name__ == "__main__":
    print("TWDB unique reservoir sites and ecologically unique stream segments →", os.path.relpath(OUT, ROOT))
    m = build()
    print(f"  sites {m['site_counts']} ({m['lapse_rule_sites']} under § 16.051(g-1)), "
          f"{len(m['recommended_without_position'])} recommended without a position; segments {m['segment_counts']}")

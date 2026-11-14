#!/usr/bin/env python3
"""
oil_counties — every Texas county with oil wells on record, grouped by the play
or basin its ACTIVE oil wells sit in.

    python3 platform/bulk/oil_counties.py            # fetch what is not cached, write the table
    python3 platform/bulk/oil_counties.py --refresh  # re-fetch everything

WELLS. The Railroad Commission's public well layer (RRC_Public_Viewer_Srvs,
layer 1, "Well Locations"). It has no county column; the first three digits of
its 8-character API field are the RRC county code, which for Texas counties is
the county's FIPS code (Midland = 329). Per county, one statistics query counts
every well symbol; the ACTIVE oil wells (symbols 4 Oil Well, 6 Oil/Gas Well,
19 Shut-In Oil) are then pulled as points, statewide, paged by OBJECTID.
Codes above 507 are offshore / state-water tracts and are reported apart.

PLAYS AND BASINS. The EIA's own boundaries: TightOil_ShaleGas_Plays_Lower48_EIA
(the same polygons play_bulk.py stamps on parcels) and SedimentaryBasins_US_EIA.
Each active oil well is tested against every play and basin polygon; a county's
group is where MOST of its active oil wells are:

  * a play family (Delaware, Midland, Eagle Ford, Barnett, ...) when at least
    half of the county's active oil wells lie inside that family's play
    boundaries (Permian plays are stacked, so a family is the union of its
    plays: Delaware = Wolfcamp + Bone Spring + Delaware; Midland = Spraberry +
    Wolfcamp-Midland);
  * otherwise the EIA basin holding the most of them, labelled "outside the
    mapped shale plays" — conventional reservoirs the EIA play layer does not
    draw (Central Basin Platform San Andres, East Texas Woodbine, Gulf Coast
    Frio/Wilcox, Panhandle Granite Wash, the Austin Chalk, ...);
  * a county with no active oil well but plugged ones is "historic only".

WHAT THIS IS NOT. A well inside a play boundary is not proof it produces from
that play's formation: a Midland County well inside the Spraberry outline may
produce from the San Andres. The producing reservoir is a field/lease fact in
the RRC's production data, not in this layer. The grouping answers "which play
or basin are this county's oil wells in", not "which formation feeds them".
RRC locations are as the RRC publishes them; a well's status is the RRC map
symbol, not a production test.
"""

from __future__ import annotations
import argparse, collections, csv, gzip, json, os, ssl, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RRC = ("https://gis.rrc.texas.gov/server/rest/services/rrc_public/"
       "RRC_Public_Viewer_Srvs/MapServer/1/query")
BASINS = ("https://services7.arcgis.com/FGr1D95XCGALKXqM/arcgis/rest/services/"
          "SedimentaryBasins_US_EIA/FeatureServer/109/query")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
CAD = os.path.join(ROOT, "cad_local")
C_SYMBOLS = os.path.join(CAD, ".rrc_county_symbols.json")
C_POINTS = os.path.join(CAD, ".rrc_active_oil_points.json.gz")
C_PARTIAL = os.path.join(CAD, ".rrc_active_oil_points.partial.json.gz")
C_BASINS = os.path.join(CAD, ".basins_eia.json")
OUT = os.path.join(ROOT, "data", "energy", "oil_counties.csv")
META = os.path.join(ROOT, "data", "energy", "oil_counties.meta.json")
_CA = "/root/.ccr/ca-bundle.crt"
TX_BBOX = (-107.0, 25.5, -93.0, 36.8)
PAGE = 1000

ACTIVE_OIL = {4: "Oil Well", 6: "Oil/Gas Well", 19: "Shut-In Oil"}
PLUGGED_OIL = {7: "Plugged Oil Well", 10: "Plugged Oil / Gas"}
GAS = {5: "Gas Well", 20: "Shut-In Gas"}

# Oil play families: the EIA play names that make each one (Permian plays are
# stacked). Only the OIL plays group a county. The gas plays in the same EIA layer
# (Haynesville-Bossier, Barnett, Woodford, Bend) draw huge outlines over old
# conventional oil country (the East Texas Field, the Bend Arch), so an oil well
# inside them says nothing about the gas play; those counties group by basin and
# the row still lists every play share.
FAMILIES = [
    ("Permian Basin: Delaware Basin (Wolfcamp / Bone Spring)", {"Wolfcamp", "Bone Spring", "Delaware"}),
    ("Permian Basin: Midland Basin (Spraberry / Wolfcamp)", {"Spraberry", "Wolfcamp - Midland"}),
    ("Eagle Ford", {"Eagle Ford"}),
]
BASIN_LABEL = {
    "PERMIAN": "Permian Basin: outside the Delaware/Midland shale plays (Central Basin Platform, shelves; conventional)",
    "WESTERN GULF": "Gulf Coast (Western Gulf Basin): outside the Eagle Ford (conventional, Austin Chalk)",
    "TX-LA-MS SALT": "East Texas (TX-LA-MS Salt Basin): conventional oil, the East Texas Field (Woodbine) and others",
    "FORT WORTH": "North-Central Texas (Fort Worth Basin / Bend Arch): conventional oil, Barnett shale gas",
    "ANADARKO": "Panhandle (Anadarko Basin)",
    "PALO DURO": "Palo Duro Basin",
    "MARFA": "Marfa Basin",
    "ARDMORE": "North Texas (Marietta and Ardmore basins)",
    "MARIETTA": "North Texas (Marietta and Ardmore basins)",
}
OUTSIDE = "Outside the EIA-drawn basin outlines"
HISTORIC = "Plugged oil wells only (no active oil well on record)"


def _ctx():
    return ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)


def _get(url: str, params: dict, timeout: int = 120, attempts: int = 7) -> dict:
    """POST a query; retry with capped back-off (2, 4, 8, 16, 32, 60 s). A service
    that still does not answer stops the run: nothing is written from part of it."""
    data = urllib.parse.urlencode(params).encode()
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "Mozilla/5.0 (acre-oil-counties)"})
            with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
                d = json.loads(r.read().decode("utf-8", "replace"))
            if "error" in d:
                raise RuntimeError(str(d["error"])[:200])
            return d
        except Exception as e:                                     # noqa: BLE001
            if attempt == attempts - 1:
                raise SystemExit(f"{url.split('/services/')[1][:60]} did not answer ({e}); stopping rather than "
                                 f"writing counts measured against part of the data")
            time.sleep(min(60, 2 * 2 ** attempt))
    raise AssertionError


def counties() -> list[dict]:
    with open(COUNTIES, encoding="utf-8") as fh:
        return [f for f in json.load(fh)["features"]]


def county_symbols(refresh: bool) -> dict:
    """{fips3: {symnum: count}} for every county code, from one statistics query each."""
    have = {} if refresh or not os.path.exists(C_SYMBOLS) else json.load(open(C_SYMBOLS))
    stats = json.dumps([{"statisticType": "count", "onStatisticField": "OBJECTID", "outStatisticFieldName": "n"}])
    for f in counties():
        code = f["properties"]["fips"][2:]
        if code in have:
            continue
        d = _get(RRC, {"where": f"API LIKE '{code}%'", "groupByFieldsForStatistics": "SYMNUM",
                       "outStatistics": stats, "f": "json"})
        row = {}
        for ft in d.get("features", []):
            a = {k.lower(): v for k, v in ft["attributes"].items()}
            row[str(a["symnum"])] = a["n"]
        have[code] = row
        with open(C_SYMBOLS + ".tmp", "w") as fh:
            json.dump(have, fh)
        os.replace(C_SYMBOLS + ".tmp", C_SYMBOLS)
        time.sleep(0.2)
    d = _get(RRC, {"where": "SUBSTRING(API,1,3) > '507'", "returnCountOnly": "true", "f": "json"})
    have["_offshore_or_other"] = d.get("count")
    with open(C_SYMBOLS, "w") as fh:
        json.dump(have, fh)
    return have


def active_oil_points(refresh: bool) -> list:
    """[[county_code, lon, lat], ...] for every active oil well, paged by OBJECTID."""
    if not refresh and os.path.exists(C_POINTS):
        with gzip.open(C_POINTS, "rt") as fh:
            return json.load(fh)
    where = "SYMNUM IN (" + ",".join(str(s) for s in ACTIVE_OIL) + ")"
    expect = _get(RRC, {"where": where, "returnCountOnly": "true", "f": "json"})["count"]
    out, last = [], -1
    # the pull is ~350 pages: keep a checkpoint so a dropped connection costs a page, not the run
    if not refresh and os.path.exists(C_PARTIAL):
        with gzip.open(C_PARTIAL, "rt") as fh:
            cp = json.load(fh)
        out, last = cp["points"], cp["last"]
        print(f"  resuming the pull after OBJECTID {last}: {len(out):,} wells already held", flush=True)
    pages = 0
    while True:
        d = _get(RRC, {"where": f"{where} AND OBJECTID > {last}", "outFields": "OBJECTID,API",
                       "orderByFields": "OBJECTID", "returnGeometry": "true", "outSR": "4326",
                       "geometryPrecision": "5", "resultRecordCount": PAGE, "f": "json"})
        feats = d.get("features") or []
        if not feats:
            break
        for ft in feats:
            g = ft.get("geometry") or {}
            if "x" in g and "y" in g:
                out.append([(ft["attributes"].get("API") or "")[:3], g["x"], g["y"]])
        last = feats[-1]["attributes"]["OBJECTID"]
        pages += 1
        if pages % 10 == 0:
            with gzip.open(C_PARTIAL + ".tmp", "wt") as fh:
                json.dump({"last": last, "points": out}, fh)
            os.replace(C_PARTIAL + ".tmp", C_PARTIAL)
        if len(out) % 20000 < PAGE:
            print(f"  active oil wells pulled: {len(out):,} of {expect:,}", flush=True)
        time.sleep(0.15)
    if len(out) < expect * 0.99:
        raise SystemExit(f"pulled {len(out):,} of {expect:,} active oil wells; not writing a table from part of them")
    with gzip.open(C_POINTS + ".tmp", "wt") as fh:
        json.dump(out, fh)
    os.replace(C_POINTS + ".tmp", C_POINTS)
    if os.path.exists(C_PARTIAL):
        os.remove(C_PARTIAL)
    return out


def _rings_to_geom(rings: list):
    """Esri rings (outer clockwise, holes counter-clockwise) to a valid shapely geometry."""
    import shapely
    from shapely.geometry import LinearRing, Polygon
    shells, holes = [], []
    for r in rings:
        if len(r) < 4:
            continue
        lr = LinearRing(r)
        (holes if lr.is_ccw else shells).append(r)
    if not shells:                         # some publishers wind the other way
        shells, holes = holes, []
    polys = []
    for s in shells:
        sp = Polygon(s)
        mine = [h for h in holes if sp.contains(Polygon(h).representative_point())]
        p = Polygon(s, mine)
        polys.append(p if p.is_valid else shapely.make_valid(p))
    return shapely.union_all(polys) if polys else None


def basins(refresh: bool) -> list[dict]:
    if not refresh and os.path.exists(C_BASINS):
        return json.load(open(C_BASINS))
    xmin, ymin, xmax, ymax = TX_BBOX
    d = _get(BASINS, {"where": "1=1", "geometry": f"{xmin},{ymin},{xmax},{ymax}",
                      "geometryType": "esriGeometryEnvelope", "inSR": "4326",
                      "spatialRel": "esriSpatialRelIntersects", "outFields": "Name",
                      "returnGeometry": "true", "outSR": "4326", "geometryPrecision": "5", "f": "json"})
    out = [{"name": f["attributes"]["Name"], "rings": f["geometry"]["rings"]} for f in d["features"]]
    with open(C_BASINS, "w") as fh:
        json.dump(out, fh)
    return out


def classify(points: list, plays: list, basin_list: list) -> dict:
    """{county_code: {"n": wells, "plays": Counter(play), "basins": Counter(basin)}}."""
    import numpy as np
    import shapely
    xs = np.array([p[1] for p in points]); ys = np.array([p[2] for p in points])
    codes = [p[0] for p in points]
    res: collections.defaultdict = collections.defaultdict(
        lambda: {"n": 0, "plays": collections.Counter(), "basins": collections.Counter()})
    for c in codes:
        res[c]["n"] += 1
    for kind, items, key in (("plays", plays, "name"), ("basins", basin_list, "name")):
        for it in items:
            g = _rings_to_geom(it["rings"])
            if g is None:
                continue
            shapely.prepare(g)
            inside = shapely.contains_xy(g, xs, ys)
            for i in np.nonzero(inside)[0]:
                res[codes[i]][kind][it[key]] += 1
    return res


def build(refresh: bool = False) -> dict:
    import play_bulk
    sym = county_symbols(refresh)
    pts = active_oil_points(refresh)
    plays = [p for p in play_bulk.plays()]
    bas = basins(refresh)
    cls = classify(pts, plays, bas)
    rows = []
    for f in counties():
        name, fips = f["properties"]["name"], f["properties"]["fips"]
        code = fips[2:]
        s = {int(k): v for k, v in (sym.get(code) or {}).items()}
        active = sum(s.get(k, 0) for k in ACTIVE_OIL)
        plugged = sum(s.get(k, 0) for k in PLUGGED_OIL)
        gas = sum(s.get(k, 0) for k in GAS)
        c = cls.get(code) or {"n": 0, "plays": collections.Counter(), "basins": collections.Counter()}
        n = c["n"]
        fam_share = []
        for label, names in FAMILIES:
            # a well inside two stacked plays of one family counts once: take the largest member
            k = max((c["plays"].get(p, 0) for p in names), default=0)
            fam_share.append((k / n if n else 0.0, label))
        fam_share.sort(reverse=True)
        top_basin = c["basins"].most_common(1)[0] if c["basins"] else None
        if active == 0 and plugged == 0:
            group = None
        elif active == 0:
            group = HISTORIC
        elif fam_share and fam_share[0][0] >= 0.5:
            group = fam_share[0][1]
        elif top_basin:
            group = BASIN_LABEL.get(top_basin[0], f"{top_basin[0].title()} Basin")
        else:
            group = OUTSIDE
        rows.append({
            "county": name, "fips": fips, "group": group or "",
            "active_oil_wells": active, "plugged_oil_wells": plugged, "gas_wells": gas,
            "active_oil_points_located": n,
            "plays_share_of_active_oil": "; ".join(f"{p} {v / n:.0%}" for p, v in c["plays"].most_common() if n and v / n >= 0.01),
            "basin_share_of_active_oil": "; ".join(f"{b.title()} {v / n:.0%}" for b, v in c["basins"].most_common() if n and v / n >= 0.01),
        })
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + ".tmp", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in sorted(rows, key=lambda r: (r["group"] == "", r["group"], -r["active_oil_wells"], r["county"])):
            w.writerow(r)
    os.replace(OUT + ".tmp", OUT)
    by = collections.Counter(r["group"] for r in rows if r["group"])
    meta = {
        "built": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
        "wells_source": "Railroad Commission of Texas, public GIS map service, Well Locations (RRC_Public_Viewer_Srvs/MapServer/1)",
        "plays_source": "U.S. EIA, TightOil_ShaleGas_Plays_Lower48_EIA",
        "basins_source": "U.S. EIA, SedimentaryBasins_US_EIA (Lower 48 Sedimentary Basins)",
        "active_oil_symbols": ACTIVE_OIL, "plugged_oil_symbols": PLUGGED_OIL, "gas_symbols": GAS,
        "counties_with_active_oil": sum(1 for r in rows if r["active_oil_wells"]),
        "counties_with_plugged_oil_only": sum(1 for r in rows if not r["active_oil_wells"] and r["plugged_oil_wells"]),
        "counties_with_no_oil_well": sum(1 for r in rows if not r["active_oil_wells"] and not r["plugged_oil_wells"]),
        "active_oil_wells": sum(r["active_oil_wells"] for r in rows),
        "active_oil_points_located": len(pts),
        "offshore_or_other_code_wells": sym.get("_offshore_or_other"),
        "groups": dict(by.most_common()),
        "rule": ("a county is grouped by where most of its active oil wells are: a play family when >= 50% of them lie "
                 "inside that family's EIA play boundaries, else the EIA basin holding the most of them"),
        "caveat": ("a well inside a play boundary is not proof it produces from that play's formation; the producing "
                   "reservoir is in the RRC production data by field and lease, not in this layer"),
    }
    with open(META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    print(json.dumps(build(a.refresh), indent=1))

#!/usr/bin/env python3
"""
build_tx_map — turn the GLO mineral downloads and the StratMap parcel slices
into something a browser can actually open.

    python3 platform/bulk/build_tx_map.py \
        --minerals "C:/Users/jacob/OneDrive/Desktop/Texas GLO Project/data/agol_v2" \
        --parcels  "C:/Users/jacob/OneDrive/Desktop/Texas GLO Project/map_data/parcels"

Then:  python3 -m http.server -d platform/app 8080   ->  localhost:8080/minerals.html

WHAT THIS IS FOR. Two piles of data exist and neither is viewable. The mineral
side is ~26 GeoJSON dumps of GLO ArcGIS Online services (oil & gas, hard mineral,
groundwater, renewables). The parcel side is one GeoJSON per county carved out of
a 11.8 GB GeoPackage of 13.3 million StratMap parcels. Point a browser at either
and you get a blank tab: a 2,000-polygon layer rendered whole was 103 MB of HTML
the first time this was attempted, and browsers give up somewhere under 20 MB.

So this does three things, and the third is the one that matters:

  1. SIMPLIFY. Douglas-Peucker at a metre tolerance, Z dropped, coordinates
     rounded to 5 decimals (~1 m). Slivers below a minimum area are dropped
     entirely rather than drawn as noise.
  2. THIN. Attributes cut to the ones a buyer reads -- owner, acreage, value,
     legal description, lease status. A 41-column parcel row becomes ~12.
  3. SPLIT. Parcels stay one file per county and are fetched only when the map
     is zoomed into that county. Nothing loads the state at once, which is why
     253 counties of parcels can sit behind a map that opens instantly.

WHAT IT WRITES (default platform/app/tx/, gitignored except counties.geojson):

    tx/index.json              what exists, how big, which fields -- the viewer
                               reads this and builds its own layer list
    tx/counties.geojson        254 county boundaries, simplified (Census TIGER,
                               public domain -- the one file checked in)
    tx/minerals/<theme>.geojson
    tx/parcels/<fips>.geojson

LICENSE. The parcel outputs inherit StratMap/TxGIO terms and carry raw owner
names, so tx/parcels/ is gitignored and stays on the machine that built it. See
docs/data-licensing.md. GLO lease data and Census boundaries are public record.

RESUMABLE. A county already written is skipped, so an interrupted run picks up
where it stopped. Pass --force to rebuild.
"""

from __future__ import annotations
import os, sys, json, glob, argparse, ssl, urllib.request
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from tx_geom import (simplify_geometry, bbox, bbox_area, count_points,  # noqa: E402
                     thin_props)

_CA = "/root/.ccr/ca-bundle.crt"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

TIGER = ("https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/"
         "State_County/MapServer/13/query")

# ---------------------------------------------------------------------------
# Themes. Classification is by FILENAME, because the GLO download script named
# each file after the service it pulled and those names are all we can rely on --
# the 26 dumps have no shared schema and no theme attribute. Order matters: the
# first pattern that matches wins, so "historical_oil_gas" must be tested before
# a bare "oil" and "groundwater_lease" before "lease".
#
# 'label' is what the viewer shows; 'color' is that layer's red. The scheme is
# red-on-black throughout, so themes are separated by value and saturation
# rather than by hue -- there is no green channel available to spend.
# ---------------------------------------------------------------------------
THEMES = [
    ("oil_gas_historical", ["historical_oil", "historical_o_g", "oil_gas_historical"],
     "Oil & Gas — historical", "#7A1418"),
    ("oil_gas",            ["oil_gas", "oil_and_gas", "oilgas", "_o_g_"],
     "Oil & Gas leases", "#FF2D2D"),
    ("mineral_historical", ["historical_hard_mineral", "historical_mineral"],
     "Hard mineral — historical", "#6B2230"),
    ("mineral",            ["hard_mineral", "patent_mineral", "mineral"],
     "Mineral rights", "#FF6B4A"),
    ("water",              ["groundwater", "water_well", "waterwell", "water"],
     "Groundwater & wells", "#4FA3D1"),
    ("wind",               ["wind"], "Wind", "#C9A227"),
    ("solar",              ["solar"], "Solar", "#F2C14E"),
    ("renewable",          ["renewable"], "Renewable energy leases", "#E08A3C"),
    ("wells",              ["well_inventory", "wells"], "GLO well inventory", "#FF9AA2"),
    ("pooling",            ["pooling", "communitiz"], "Pooling & communitized", "#B03A48"),
    ("coastal",            ["coastal", "oyster", "bay", "submerged", "shoreline"],
     "Coastal & submerged lands", "#5E7A8A"),
    ("other",              [], "Other GLO layers", "#8C8C8C"),
]

# Fields worth a popup row, best first. Matched case-insensitively; anything not
# listed still comes through until the per-feature field cap is hit.
# Two parcel schemas exist in the wild and both are legitimate inputs here.
# The StratMap GeoPackage ships 41 columns with the state's own names
# (OWNER_NAME, GIS_AREA, SITUS_ADDR, Prop_ID); a per-county slice carved out of
# it by an earlier pass ships six short ones (owner, acres, address, id, fips,
# county). Naming only the first set does not merely lose the popup ordering --
# it silently breaks the minimum-acres filter, which has to name the acreage
# field to compare against it. Both spellings are listed, and the builder
# records which one a county actually carries so the viewer never has to guess.
PARCEL_FIELDS = ["OWNER_NAME", "owner", "SITUS_ADDR", "address", "GIS_AREA", "acres",
                 "LEGAL_AREA", "MKT_VALUE", "LAND_VALUE", "IMP_VALUE", "LEGAL_DESC",
                 "MAIL_STAT", "DATE_ACQ", "COUNTY", "county", "Prop_ID", "id",
                 "GEO_ID", "FIPS", "fips"]

# Best first. The detected name goes in the manifest per county.
PARCEL_ACRE_ALIASES = ["GIS_AREA", "acres", "LEGAL_AREA", "ACRES", "gis_area"]
PARCEL_OWNER_ALIASES = ["OWNER_NAME", "owner", "OWNER", "owner_name"]
MINERAL_FIELDS = ["LEASE_NO", "LEASE_NUMBER", "LEASE_STATUS", "STATUS", "LESSEE",
                  "LESSOR", "OPERATOR", "COMPANY", "MINERAL", "TYPE", "ACRES",
                  "GROSS_ACRES", "NET_ACRES", "COUNTY", "EFFECTIVE_DATE",
                  "EXPIRE_DATE", "PRIMARY_TERM", "TRACT", "SURVEY", "DEPTH"]

FIPS_NAME = {
    "48001": "Anderson", "48003": "Andrews", "48005": "Angelina", "48007": "Aransas",
    "48009": "Archer", "48011": "Armstrong", "48013": "Atascosa", "48015": "Austin",
    "48017": "Bailey", "48019": "Bandera", "48021": "Bastrop", "48023": "Baylor",
    "48025": "Bee", "48027": "Bell", "48029": "Bexar", "48031": "Blanco",
    "48033": "Borden", "48035": "Bosque", "48037": "Bowie", "48039": "Brazoria",
    "48041": "Brazos", "48043": "Brewster", "48045": "Briscoe", "48047": "Brooks",
    "48049": "Brown", "48051": "Burleson", "48053": "Burnet", "48055": "Caldwell",
    "48057": "Calhoun", "48059": "Callahan", "48061": "Cameron", "48063": "Camp",
    "48065": "Carson", "48067": "Cass", "48069": "Castro", "48071": "Chambers",
    "48073": "Cherokee", "48075": "Childress", "48077": "Clay", "48079": "Cochran",
    "48081": "Coke", "48083": "Coleman", "48085": "Collin", "48087": "Collingsworth",
    "48089": "Colorado", "48091": "Comal", "48093": "Comanche", "48095": "Concho",
    "48097": "Cooke", "48099": "Coryell", "48101": "Cottle", "48103": "Crane",
    "48105": "Crockett", "48107": "Crosby", "48109": "Culberson", "48111": "Dallam",
    "48113": "Dallas", "48115": "Dawson", "48117": "Deaf Smith", "48119": "Delta",
    "48121": "Denton", "48123": "DeWitt", "48125": "Dickens", "48127": "Dimmit",
    "48129": "Donley", "48131": "Duval", "48133": "Eastland", "48135": "Ector",
    "48137": "Edwards", "48139": "Ellis", "48141": "El Paso", "48143": "Erath",
    "48145": "Falls", "48147": "Fannin", "48149": "Fayette", "48151": "Fisher",
    "48153": "Floyd", "48155": "Foard", "48157": "Fort Bend", "48159": "Franklin",
    "48161": "Freestone", "48163": "Frio", "48165": "Gaines", "48167": "Galveston",
    "48169": "Garza", "48171": "Gillespie", "48173": "Glasscock", "48175": "Goliad",
    "48177": "Gonzales", "48179": "Gray", "48181": "Grayson", "48183": "Gregg",
    "48185": "Grimes", "48187": "Guadalupe", "48189": "Hale", "48191": "Hall",
    "48193": "Hamilton", "48195": "Hansford", "48197": "Hardeman", "48199": "Hardin",
    "48201": "Harris", "48203": "Harrison", "48205": "Hartley", "48207": "Haskell",
    "48209": "Hays", "48211": "Hemphill", "48213": "Henderson", "48215": "Hidalgo",
    "48217": "Hill", "48219": "Hockley", "48221": "Hood", "48223": "Hopkins",
    "48225": "Houston", "48227": "Howard", "48229": "Hudspeth", "48231": "Hunt",
    "48233": "Hutchinson", "48235": "Irion", "48237": "Jack", "48239": "Jackson",
    "48241": "Jasper", "48243": "Jeff Davis", "48245": "Jefferson", "48247": "Jim Hogg",
    "48249": "Jim Wells", "48251": "Johnson", "48253": "Jones", "48255": "Karnes",
    "48257": "Kaufman", "48259": "Kendall", "48261": "Kenedy", "48263": "Kent",
    "48265": "Kerr", "48267": "Kimble", "48269": "King", "48271": "Kinney",
    "48273": "Kleberg", "48275": "Knox", "48277": "Lamar", "48279": "Lamb",
    "48281": "Lampasas", "48283": "La Salle", "48285": "Lavaca", "48287": "Lee",
    "48289": "Leon", "48291": "Liberty", "48293": "Limestone", "48295": "Lipscomb",
    "48297": "Live Oak", "48299": "Llano", "48301": "Loving", "48303": "Lubbock",
    "48305": "Lynn", "48307": "McCulloch", "48309": "McLennan", "48311": "McMullen",
    "48313": "Madison", "48315": "Marion", "48317": "Martin", "48319": "Mason",
    "48321": "Matagorda", "48323": "Maverick", "48325": "Medina", "48327": "Menard",
    "48329": "Midland", "48331": "Milam", "48333": "Mills", "48335": "Mitchell",
    "48337": "Montague", "48339": "Montgomery", "48341": "Moore", "48343": "Morris",
    "48345": "Motley", "48347": "Nacogdoches", "48349": "Navarro", "48351": "Newton",
    "48353": "Nolan", "48355": "Nueces", "48357": "Ochiltree", "48359": "Oldham",
    "48361": "Orange", "48363": "Palo Pinto", "48365": "Panola", "48367": "Parker",
    "48369": "Parmer", "48371": "Pecos", "48373": "Polk", "48375": "Potter",
    "48377": "Presidio", "48379": "Rains", "48381": "Randall", "48383": "Reagan",
    "48385": "Real", "48387": "Red River", "48389": "Reeves", "48391": "Refugio",
    "48393": "Roberts", "48395": "Robertson", "48397": "Rockwall", "48399": "Runnels",
    "48401": "Rusk", "48403": "Sabine", "48405": "San Augustine", "48407": "San Jacinto",
    "48409": "San Patricio", "48411": "San Saba", "48413": "Schleicher",
    "48415": "Scurry", "48417": "Shackelford", "48419": "Shelby", "48421": "Sherman",
    "48423": "Smith", "48425": "Somervell", "48427": "Starr", "48429": "Stephens",
    "48431": "Sterling", "48433": "Stonewall", "48435": "Sutton", "48437": "Swisher",
    "48439": "Tarrant", "48441": "Taylor", "48443": "Terrell", "48445": "Terry",
    "48447": "Throckmorton", "48449": "Titus", "48451": "Tom Green", "48453": "Travis",
    "48455": "Trinity", "48457": "Tyler", "48459": "Upshur", "48461": "Upton",
    "48463": "Uvalde", "48465": "Val Verde", "48467": "Van Zandt", "48469": "Victoria",
    "48471": "Walker", "48473": "Waller", "48475": "Ward", "48477": "Washington",
    "48479": "Webb", "48481": "Wharton", "48483": "Wheeler", "48485": "Wichita",
    "48487": "Wilbarger", "48489": "Willacy", "48491": "Williamson", "48493": "Wilson",
    "48495": "Winkler", "48497": "Wise", "48499": "Wood", "48501": "Yoakum",
    "48503": "Young", "48505": "Zapata", "48507": "Zavala",
}


# --------------------------------------------------------------------------- io

def _ctx():
    try:
        return ssl.create_default_context(cafile=_CA)
    except Exception:
        return ssl.create_default_context()


def read_geojson(path: str, max_mb: float):
    """Load a FeatureCollection, or None if it is too big / not one.

    The size guard is not arbitrary caution. json.load holds the whole parsed
    document in memory at roughly 8-10x the file size, so a 600 MB statewide
    lease dump wants 5 GB of RAM and will take the machine down rather than fail
    cleanly. Better to skip it by name and say so.
    """
    mb = os.path.getsize(path) / (1 << 20)
    if mb > max_mb:
        print(f"    SKIP {os.path.basename(path)} — {mb:,.0f} MB exceeds "
              f"--max-mb {max_mb:g} (raise it if you have the RAM)")
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        print(f"    SKIP {os.path.basename(path)} — unreadable ({e.__class__.__name__})")
        return None
    if isinstance(d, dict) and d.get("type") == "FeatureCollection":
        return d.get("features") or []
    if isinstance(d, dict) and d.get("type") == "Feature":
        return [d]
    print(f"    SKIP {os.path.basename(path)} — not a FeatureCollection")
    return None


def write_geojson(path: str, features: list, meta: dict | None = None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fc = {"type": "FeatureCollection", "features": features}
    if meta:
        fc["metadata"] = meta
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(fc, fh, separators=(",", ":"))
    return os.path.getsize(path)


def mb(n: int) -> str:
    return f"{n / (1 << 20):,.1f} MB"


# ----------------------------------------------------------------- classify

def theme_for(filename: str) -> tuple:
    n = os.path.basename(filename).lower().replace("-", "_").replace(" ", "_")
    for key, pats, label, color in THEMES:
        if any(p in n for p in pats):
            return key, label, color
    return THEMES[-1][0], THEMES[-1][2], THEMES[-1][3]


def source_label(filename: str) -> str:
    """The GLO service name, made readable, for provenance in the popup."""
    n = os.path.splitext(os.path.basename(filename))[0]
    for junk in ("___General_Land_Office", "_General_Land_Office", "_all", "_complete"):
        n = n.replace(junk, "")
    return n.replace("_", " ").strip()


# ------------------------------------------------------------------ builders

def cap(features: list, limit: int) -> list:
    """Keep the biggest features when there are too many.

    Deliberately not "the first N". These files were written in whatever order
    the ArcGIS pagination returned, so the first 4,000 parcels of a county are an
    arbitrary corner of it. Sorting by extent keeps the tracts a land buyer is
    actually looking for and drops the residential slivers, which is the same
    bias the engine already has -- it scores 100+ acre dirt, not city lots.
    """
    if len(features) <= limit:
        return features
    scored = [(bbox_area(bbox(f.get("geometry"))), i, f) for i, f in enumerate(features)]
    scored.sort(key=lambda t: (-t[0], t[1]))
    return [t[2] for t in scored[:limit]]


def build_minerals(src: str, out: str, args) -> list:
    files = sorted(glob.glob(os.path.join(src, "**", "*.geojson"), recursive=True) +
                   glob.glob(os.path.join(src, "**", "*.json"), recursive=True))
    files = [f for f in files if not os.path.basename(f).startswith("_")]
    if not files:
        print(f"  no .geojson/.json under {src}")
        return []
    print(f"  {len(files)} source files")

    buckets: dict = {}
    for path in files:
        key, label, color = theme_for(path)
        feats = read_geojson(path, args.max_mb)
        if not feats:
            continue
        b = buckets.setdefault(key, {"label": label, "color": color,
                                     "features": [], "sources": [], "raw": 0})
        b["sources"].append(source_label(path))
        b["raw"] += len(feats)
        kept = 0
        for f in feats:
            g = simplify_geometry(f.get("geometry"), args.mineral_tolerance,
                                  min_area_m2=args.min_area)
            if g is None:
                continue
            p = thin_props(f.get("properties"), MINERAL_FIELDS, args.max_fields)
            p["_src"] = source_label(path)
            b["features"].append({"type": "Feature", "properties": p, "geometry": g})
            kept += 1
        print(f"    {os.path.basename(path)[:52]:<52} {len(feats):>7,} -> {kept:>7,}  [{key}]")

    index = []
    for key, label, color in [(k, l, c) for k, _, l, c in THEMES]:
        b = buckets.get(key)
        if not b or not b["features"]:
            continue
        feats = cap(b["features"], args.max_mineral_features)
        path = os.path.join(out, "minerals", f"{key}.geojson")
        size = write_geojson(path, feats, {"theme": label, "sources": b["sources"]})
        kinds = {f["geometry"]["type"] for f in feats}
        index.append({
            "key": key, "label": label, "color": color,
            "file": f"minerals/{key}.geojson",
            "count": len(feats), "source_count": b["raw"],
            "capped": len(feats) < len(b["features"]),
            "geometry": "Point" if kinds <= {"Point", "MultiPoint"} else "Polygon",
            "sources": sorted(set(b["sources"])), "bytes": size,
        })
        print(f"  {label:<32} {len(feats):>7,} features  {mb(size)}")
    return index


def fips_of(path: str) -> str | None:
    """FIPS out of a filename. prepare_map_data wrote <fips>.geojson, but a
    stray 'parcels_48053.geojson' or 'burnet_48053_lp.geojson' should also land."""
    import re
    m = re.search(r"(48\d{3})", os.path.basename(path))
    return m.group(1) if m else None


def detect_field(feats: list, aliases: list) -> str | None:
    """Which of these spellings does this county actually carry?

    Answered from the written features rather than assumed, because the two
    parcel schemas differ and a county can arrive in either. Returns None when
    none of them is present with a usable value -- an honest "this county has no
    acreage" is what lets the viewer show every parcel instead of hiding them
    all behind a filter that can never match.
    """
    for a in aliases:
        for f in feats:
            v = (f.get("properties") or {}).get(a)
            if v is not None and str(v).strip() != "":
                return a
    return None


def build_parcels(src: str, out: str, args) -> list:
    files = sorted(glob.glob(os.path.join(src, "**", "*.geojson"), recursive=True))
    files = [f for f in files if fips_of(f)]
    if not files:
        print(f"  no <fips>.geojson under {src}")
        return []
    print(f"  {len(files)} county files")

    index, done, skipped = [], 0, 0
    for path in files:
        fips = fips_of(path)
        name = FIPS_NAME.get(fips or "", fips)
        dest = os.path.join(out, "parcels", f"{fips}.geojson")
        meta_path = dest + ".meta.json"

        if not args.force and os.path.exists(dest) and os.path.exists(meta_path):
            with open(meta_path, encoding="utf-8") as fh:
                index.append(json.load(fh))
            skipped += 1
            continue

        feats = read_geojson(path, args.max_mb)
        if feats is None:
            continue
        kept, pts = [], 0
        for f in feats:
            g = simplify_geometry(f.get("geometry"), args.parcel_tolerance,
                                  min_area_m2=args.min_area)
            if g is None:
                continue
            p = thin_props(f.get("properties"), PARCEL_FIELDS, args.max_fields)
            kept.append({"type": "Feature", "properties": p, "geometry": g})
            pts += count_points(g)
        if not kept:
            continue
        kept = cap(kept, args.max_parcel_features)

        bb = None
        for f in kept:
            b = bbox(f["geometry"])
            if not b:
                continue
            bb = b if bb is None else [min(bb[0], b[0]), min(bb[1], b[1]),
                                       max(bb[2], b[2]), max(bb[3], b[3])]
        size = write_geojson(dest, kept, {"county": name, "fips": fips})
        entry = {"fips": fips, "name": name, "file": f"parcels/{fips}.geojson",
                 "count": len(kept), "source_count": len(feats),
                 "bbox": [round(v, 5) for v in bb] if bb else None, "bytes": size,
                 "acre_field": detect_field(kept, PARCEL_ACRE_ALIASES),
                 "owner_field": detect_field(kept, PARCEL_OWNER_ALIASES)}
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(entry, fh)
        index.append(entry)
        done += 1
        if done % 10 == 0 or args.verbose:
            print(f"    {name:<18} {len(feats):>6,} -> {len(kept):>6,}  {mb(size)}"
                  f"   ({done + skipped}/{len(files)})")

    print(f"  {done} counties built, {skipped} already present "
          f"(--force to rebuild), {len(index)} in index")
    return sorted(index, key=lambda e: e["name"])


def build_counties(out: str, args) -> dict | None:
    """County boundaries from Census TIGERweb.

    Fetched rather than derived from the parcel data on purpose. A boundary
    reconstructed from parcel extents is wrong wherever a county has unplatted
    land at its edge, which in West Texas is most of the edge -- and it would be
    wrong invisibly. TIGER is the authoritative line, public domain, no key.
    """
    dest = os.path.join(out, "counties.geojson")
    if os.path.exists(dest) and not args.force:
        size = os.path.getsize(dest)
        print(f"  counties.geojson already present ({mb(size)}) — --force to refetch")
        with open(dest, encoding="utf-8") as fh:
            return {"file": "counties.geojson", "count": len(json.load(fh)["features"]),
                    "bytes": size}
    url = (f"{TIGER}?where=STATE%3D%2748%27&outFields=NAME,GEOID"
           f"&returnGeometry=true&outSR=4326&f=geojson")
    print("  fetching county boundaries from Census TIGERweb ...")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        raw = urllib.request.urlopen(req, context=_ctx(), timeout=180).read()
        d = json.loads(raw)
    except Exception as e:
        print(f"  county boundaries unavailable ({e.__class__.__name__}: {e}).")
        print("  The map still works — it just won't draw county lines.")
        return None

    feats = []
    for f in d.get("features", []):
        p = f.get("properties") or {}
        fips = str(p.get("GEOID") or "")
        g = simplify_geometry(f.get("geometry"), args.county_tolerance,
                              nd=4, min_area_m2=args.county_tolerance ** 2 * 8)
        if g is None:
            continue
        feats.append({"type": "Feature", "geometry": g, "properties": {
            "fips": fips, "name": FIPS_NAME.get(fips) or
            str(p.get("NAME", "")).replace(" County", "")}})
    feats.sort(key=lambda f: f["properties"]["name"])
    size = write_geojson(dest, feats, {"source": "US Census TIGERweb, public domain"})
    print(f"  counties.geojson  {len(feats)} counties  {mb(size)}")
    return {"file": "counties.geojson", "count": len(feats), "bytes": size}


# ---------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(
        description="Build the Texas minerals + parcels map data for platform/app/minerals.html")
    ap.add_argument("--minerals", help="GLO download dir (e.g. data/agol_v2)")
    ap.add_argument("--parcels", help="per-county parcel GeoJSON dir (e.g. map_data/parcels)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "..", "app", "tx"))
    ap.add_argument("--no-counties", action="store_true",
                    help="skip the Census boundary fetch")
    ap.add_argument("--force", action="store_true", help="rebuild files that already exist")
    ap.add_argument("--verbose", action="store_true")

    g = ap.add_argument_group("thinning")
    g.add_argument("--parcel-tolerance", type=float, default=8.0,
                   help="metres; parcels are viewed close in, so keep this small (default 8)")
    g.add_argument("--mineral-tolerance", type=float, default=60.0,
                   help="metres; lease blocks are viewed statewide (default 60)")
    g.add_argument("--county-tolerance", type=float, default=200.0, help="metres (default 200)")
    g.add_argument("--min-area", type=float, default=400.0,
                   help="drop polygons under this many m^2 (default 400)")
    g.add_argument("--max-parcel-features", type=int, default=4000,
                   help="per county, biggest kept (default 4000)")
    g.add_argument("--max-mineral-features", type=int, default=12000,
                   help="per theme, biggest kept (default 12000)")
    g.add_argument("--max-fields", type=int, default=12, help="popup fields per feature")
    g.add_argument("--max-mb", type=float, default=400.0,
                   help="skip source files larger than this (default 400)")
    args = ap.parse_args()

    if not args.minerals and not args.parcels and args.no_counties:
        ap.error("nothing to do — pass --minerals and/or --parcels")

    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    index = {"generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
             "minerals": [], "counties": [], "county_boundaries": None}

    if not args.no_counties:
        print("\ncounty boundaries")
        index["county_boundaries"] = build_counties(out, args)

    if args.minerals:
        print(f"\nminerals  <- {args.minerals}")
        if not os.path.isdir(args.minerals):
            print(f"  NOT FOUND: {args.minerals}")
        else:
            index["minerals"] = build_minerals(args.minerals, out, args)

    if args.parcels:
        print(f"\nparcels  <- {args.parcels}")
        if not os.path.isdir(args.parcels):
            print(f"  NOT FOUND: {args.parcels}")
        else:
            index["counties"] = build_parcels(args.parcels, out, args)

    # Merged with any previous index so a minerals-only run does not erase the
    # parcel catalogue built yesterday. The whole point of resumability is that
    # this gets run in pieces.
    ipath = os.path.join(out, "index.json")
    if os.path.exists(ipath):
        try:
            with open(ipath, encoding="utf-8") as fh:
                old = json.load(fh)
            for k in ("minerals", "counties", "county_boundaries"):
                if not index[k]:
                    index[k] = old.get(k) or index[k]
        except (json.JSONDecodeError, OSError):
            pass
    with open(ipath, "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1)

    total = (sum(m["bytes"] for m in index["minerals"]) +
             sum(c["bytes"] for c in index["counties"]))
    print(f"\nwrote {ipath}")
    print(f"  {len(index['minerals'])} mineral themes, {len(index['counties'])} counties, "
          f"{mb(total)} on disk")
    print(f"  no single county file exceeds "
          f"{mb(max([c['bytes'] for c in index['counties']] or [0]))} — "
          f"the browser only ever fetches what is on screen")
    print("\n  python3 -m http.server -d platform/app 8080   ->  "
          "http://localhost:8080/minerals.html")
    if index["counties"]:
        print("\n  NOTE: tx/parcels/ carries raw owner names under StratMap/TxGIO "
              "terms.\n  It is gitignored. Do not forward it. docs/data-licensing.md")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
build_zoning — city zoning districts as one overlay: data/overlays/zoning.geojson.

    python3 platform/bulk/build_zoning.py                # every city in REGISTRY
    python3 platform/bulk/build_zoning.py --city Austin  # one, merged into the file

Texas counties do not zone. Cities do, each with its own code table, its own
GIS and its own field names, and there is no statewide layer. This is a
registry of the cities whose zoning is published as a queryable ArcGIS
service — found by searching ArcGIS Online city by city on 2026-09-02 and
probing each service for its polygon layer and code field — plus one
normaliser that folds forty code tables into seven classes:

    industrial     I, M, LI, HI, IG, BP, "manufacturing", "warehouse"
    commercial     C, B, GC, GB, CC, NS, O, "retail", "office", "business"
    multifamily    MF, R-3+, TH, D, 2F, MH, "apartment", "duplex", "manufactured"
    residential    SF, R-1/R-2, RS, ER, "single family", "estate"
    agricultural   A, AG, AO, RA, "agricultur", "rural"
    planned        PD, PUD, MU, CBD, DT, FBZ, "mixed use", "planned development"
    public         P, PF, CIV, OS, AV, "park", "civic", "open space", "airport"
    other          anything the rules do not reach — the code is kept verbatim

The class is a reading aid, not the ordinance: a PD can permit anything its
ordinance says, and an "other" is not "no zoning". zoning_bulk stamps the
city, the code, the description and the class; the popup shows the code.

Polygons are dissolved per (city, code, description) with shapely so a city
that publishes zoning per parcel (San Antonio: 766,908 polygons) becomes its
districts, then EXPLODED to one feature per part (a district's parts are
scattered across the whole city, and one multipolygon per district defeats
the point-in-polygon grid index — Travis ran past ten minutes that way) and
simplified at 10 m. Parts under 400 m² are slivers of the dissolve and are
dropped. The result is ~60 MB and 140,000 parts, so the .geojson is
gitignored and rebuilt here; the .meta.json beside it is committed as the
record of what was pulled. Cities not in the registry are not "unzoned" —
they are unread, and the popup says so when a parcel sits inside one.
"""
from __future__ import annotations
import argparse, json, os, re, ssl, sys, time, urllib.parse, urllib.request
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tx_geom import simplify_geometry, bbox  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "overlays")
DEST = os.path.join(OUT, "zoning.geojson")
_CA = "/root/.ccr/ca-bundle.crt"

# city -> (service/layer URL, code field, description field or None)
REGISTRY = {
    "Austin": ("https://services.arcgis.com/0L95CJ0VTaxqcmED/arcgis/rest/services/Current_Zoning_gdb/FeatureServer/0", "BASE_ZONE", "ZONE_NAME"),
    "Dallas": ("https://services2.arcgis.com/rwnOSbfKSwyTBcwN/arcgis/rest/services/Dallas_Zoning/FeatureServer/15", "ZONE_DIST", "LONG_ZONE_DIST"),
    "San Antonio": ("https://services.arcgis.com/g1fRTDLeMgspWrYp/arcgis/rest/services/COSA_Zoning/FeatureServer/12", "Zoning", "BaseDescription"),
    "El Paso": ("https://gis.elpasotexas.gov/dev/rest/services/Planning/Zoning/FeatureServer/0", "ZONELABEL", "LABEL"),
    "Frisco": ("https://services6.arcgis.com/OGXLcOSnuy0GwFwi/arcgis/rest/services/FriscoZoning_ODH/FeatureServer/1", "ZONING", None),
    "Killeen": ("https://services6.arcgis.com/1UWmeVkkResmC9lR/arcgis/rest/services/Killeen_Zoning/FeatureServer/0", "CODE", None),
    "Lubbock": ("https://services2.arcgis.com/eYXun6c1pgy8Qpta/arcgis/rest/services/NewZoning_UDC/FeatureServer/0", "ZoningActual", None),
    "Laredo": ("https://services3.arcgis.com/h9QEFLHkUI1SIRs7/arcgis/rest/services/OL_Zoning_Districts/FeatureServer/164", "ZONE_CODE", "Class"),
    "Pflugerville": ("https://maps.pflugervilletx.gov/arcgis/rest/services/Planning/Zoning_Districts/FeatureServer/0", "ZONING_DES", None),
    "Leander": ("https://services1.arcgis.com/L0MLvN0Ay0iEjnCT/arcgis/rest/services/Leander_Current_Zoning/FeatureServer/3", "Descr", None),
    "Cedar Park": ("https://gis.cedarparktexas.gov/mapping/rest/services/VIEW/Zoning/FeatureServer/3", "ZoningAbbrev", "ZoningDescription"),
    "Round Rock": ("https://maps.roundrocktexas.gov/arcgis/rest/services/Planning/Planning_Multi/MapServer/12", "BASE_ZONIN", None),
    "San Marcos": ("https://smgis.sanmarcostx.gov/arcgis/rest/services/MPN/MyPermitNowFeatures/MapServer/6", "ZONECODE", "ZONINGDISTRICT"),
    "Hutto": ("https://services.arcgis.com/YZhxlqU7ABWQBGTG/arcgis/rest/services/Hutto_Zoning_Districts/FeatureServer/0", "ZONING", None),
    "Kyle": ("https://services5.arcgis.com/Zhdeglqfvv6JnrnU/arcgis/rest/services/Jurisdiction_and_Zoning_Finder/FeatureServer/4", "Z_Code", "Description"),
    "Buda": ("https://services5.arcgis.com/IhpxXpZSktiy5PJn/arcgis/rest/services/Zoning_Buda_Clean_2022_08_08/FeatureServer/0", "Zoning_Cat", "Zoning_Des"),
    "Bastrop": ("https://services7.arcgis.com/qOeXJdBtGknaCJC4/arcgis/rest/services/PlaceTypesCharacterDistricts/FeatureServer/1", "PlaceTypeClass", "PlaceType"),
    "Boerne": ("https://services1.arcgis.com/IdcmpjAKMhM2YdbF/arcgis/rest/services/Boerne_Zoning/FeatureServer/0", "Zoning", None),
    "Seguin": ("https://gis.seguintexas.gov/arcgis/rest/services/Data_Download/Zoning_Open_Data/FeatureServer/0", "zone", None),
    "Irving": ("https://services3.arcgis.com/OfsJXUlu8pSkbl7B/arcgis/rest/services/Planning_and_Zoning/FeatureServer/5", "BaseDistrict", "Description"),
    "Lewisville": ("https://services2.arcgis.com/kXGqZY4GIOcEYxoF/arcgis/rest/services/Zoning_Feature_view/FeatureServer/0", "ZONING_CLASS", "Zoning_Desc"),
    "Anna": ("https://services5.arcgis.com/DvFgDXTY4DS4ZXFx/arcgis/rest/services/Zoning_Base_Layer/FeatureServer/0", "Zoning_Abbreviation", None),
    "Princeton": ("https://services6.arcgis.com/KL1aiRJt0tw3BM7h/arcgis/rest/services/princeton_zoning_districts/FeatureServer/79", "Zone", "Zone_Type"),
    "Royse City": ("https://services3.arcgis.com/65cjxRz7QPkb5HMT/arcgis/rest/services/Zoning/FeatureServer/0", "Zone", "Zoning_Description"),
    "Midlothian": ("https://maps.midlothian.tx.us/server/rest/services/Zoning20220803/FeatureServer/1", "Zoning", "Full_Zone_Name"),
    "Mansfield": ("https://services1.arcgis.com/qpT7MgjvrbV0T4gd/arcgis/rest/services/Zoning/FeatureServer/0", "ZONE_CODE", "ZONE_DESC"),
    "Weatherford": ("https://services7.arcgis.com/cpyRdAfuizCFzBhp/arcgis/rest/services/Weatherford_Zoning/FeatureServer/0", "Name", None),
    "Pearland": ("https://services5.arcgis.com/iJ6DPCVBtManqbJU/arcgis/rest/services/Zoning/FeatureServer/215", "Zone_Name", "Zone_Description"),
    "League City": ("https://services3.arcgis.com/B9RpfHT8Gso9BEJP/arcgis/rest/services/Official_Zoning_Map/FeatureServer/5", "ZoningClass", None),
    "Beaumont": ("https://services3.arcgis.com/rUwYlNumaV2hTY7c/arcgis/rest/services/ZONING/FeatureServer/0", "ZONING", "Prop_Zone"),
    "Port Arthur": ("https://services1.arcgis.com/kFBW8xGuknyS8WK0/arcgis/rest/services/PA_Zoning2023_Official/FeatureServer/0", "ZoneClass", None),
    "Abilene": ("https://services6.arcgis.com/iBFmWI3dYPQqS1KF/arcgis/rest/services/Zoning_Districts/FeatureServer/0", "ZoneClassification", None),
    "Longview": ("https://services2.arcgis.com/L4ywDaHbEfVZyfpl/arcgis/rest/services/ArcGISHub_OpenData/FeatureServer/6", "ZONING", "ZONING_DESCRIPTION"),
    "Lufkin": ("https://services6.arcgis.com/Cj2HGLAAprJTsy8b/arcgis/rest/services/Zoning/FeatureServer/0", "ZONE_", None),
    "Tomball": ("https://services2.arcgis.com/Q162lMMZLeb8KwDU/arcgis/rest/services/Current_Zoning_(Public_View)/FeatureServer/344", "District_ID", "District"),
    "Fulshear": ("https://services5.arcgis.com/k1ZyjVw1fpWcwy7h/arcgis/rest/services/ZONING_NEWER/FeatureServer/0", "Zone_Distr", "Zone_Rev"),
    "Angleton": ("https://services3.arcgis.com/KGWVkDBbmA3Jt2Ut/arcgis/rest/services/Zoning/FeatureServer/1", "ZoningDesig", None),
    "El Campo": ("https://services2.arcgis.com/HNMIfnmUIg26wHJa/arcgis/rest/services/Zoning_7_1_2024/FeatureServer/0", "zone", None),
    "Marble Falls": ("https://services8.arcgis.com/IeXFMFwivjBzu9iB/arcgis/rest/services/Zoning_Official/FeatureServer/4", "Zone_ID", "Zone_Name"),
    "Kerrville": ("https://services1.arcgis.com/Ijqs2ihddUy84otW/arcgis/rest/services/ZoningDistrict_Current/FeatureServer/0", "maplabel", "currentzoning"),
    "Uvalde": ("https://services9.arcgis.com/rYuBOBpgZpvgUVEM/arcgis/rest/services/Current_Zoning_Map_4_11_2023_WFL1/FeatureServer/0", "Zone", None),
    "Eagle Pass": ("https://services3.arcgis.com/BqkIAsYysjLDjmUf/arcgis/rest/services/Editable_Zoning/FeatureServer/0", "ZONING", "DESCRIPTIO"),
    "Edinburg": ("https://services7.arcgis.com/z3I4HxFCWafiHSiG/arcgis/rest/services/COE_ZONING_DISTRICTS/FeatureServer/0", "CODE", "DISTRICT"),
    "Weslaco": ("https://services7.arcgis.com/9yzEIJbAp0HzkDjg/arcgis/rest/services/WESLACO_ZONING_DISTRICTS/FeatureServer/106", "CODE", "DISTRICT"),
    "Harlingen": ("https://services3.arcgis.com/gSCPzHZGMdbiljnH/arcgis/rest/services/COH_Zoning_Map_Revised_03_26_2025/FeatureServer/2", "Zone", None),
    "Brownsville": ("https://services2.arcgis.com/6oaLMZEZlktbQpyi/arcgis/rest/services/Zoning_District_Boundaries_view/FeatureServer/0", "ZoningFNI", None),
}

_IND = re.compile(r"^(I|M|LI|HI|IL|IG|IM|IP|BP|MI|GI|LM|HM|I-?\d|M-?\d)(\b|[-\d ]|$)", re.I)
_PLN = re.compile(r"^(MU|DMU|PD|PUD|PDD|CBD|DT|DC|TC|FBZ|SP|MX|P-?\d|PBD)(\b|[-\d ]|$)", re.I)
_COM = re.compile(r"^(C|B|GC|GB|CC|CN|CR|CG|CS|CH|LC|NC|NS|O|GR|GO|LO|MO|NO|HC|CB|LB|CP|OP|NB|SC)(\b|[-\d ]|$)", re.I)
_MFR = re.compile(r"^(MF|MH|MHP|R-?3|R-?4|R-?5|HDR|MDR|TH|D|2F|DU|MR|RM|TF|R3|R4)(\b|[-\d ]|$)", re.I)
_RES = re.compile(r"^(SF|R|RS|RE|ER|SR|LDR|RR|R-?1|R-?2|SUR|ETH|RA)(\b|[-\d ]|$)", re.I)
_AGR = re.compile(r"^(A|AG|AO|A-?1|A-?O|AR|A-?R|FR)(\b|[-\d ]|$)", re.I)
_PUB = re.compile(r"^(P|PF|CIV|CS|OS|AV|AD|GOV|CP|REC|CF|PR|PK|PO)(\b|[-\d ]|$)", re.I)


# Codes the prefix rules read wrong, seen in the first statewide build. "none"
# is not a class: it marks rows that are not zoning at all (San Antonio maps
# "OCL — Outside City Limits" and unzoned right-of-way as districts) and the
# builder drops them.
CODE_TABLE = {
    "OCL": "none", "UZROW": "none",
    "NP": "residential",          # San Antonio Neighborhood Preservation
    "IDZ": "planned",             # San Antonio Infill Development Zone
    "TOD": "planned",             # Austin Transit Oriented Development
    "IHC": "commercial", "IHI": "industrial",   # Lubbock Interstate Highway Commercial / Industrial
    "AM": "multifamily", "MD": "multifamily",   # Lubbock Apartment Medium; Abilene Medium Density
    "RL": "residential", "N": "residential",    # Lufkin Residential Low; Harlingen Neighborhood
}


def classify(code: str | None, desc: str | None = None) -> str:
    """Seven classes from forty code tables. Description first, code prefix second."""
    c = (code or "").strip().upper()
    c = re.sub(r"^ZONE-", "", c)
    head = re.split(r"[-\s/(]", c, 1)[0]
    if head in CODE_TABLE:
        return CODE_TABLE[head]
    # Some cities put the district's NAME in the code field ("Single Family
    # (SF-1)"), so the keyword test reads the code as well as the description.
    t = ((desc or "") + " " + c).upper()
    if any(w in t for w in ("INDUSTR", "MANUFACTUR", "WAREHOUSE", "EMPLOYMENT CENT", "BUSINESS PARK")) or _IND.match(c):
        return "industrial"
    if any(w in t for w in ("MIXED", "PLANNED", "DOWNTOWN", "CENTRAL BUSINESS", "FORM DISTRICT", "TRANSECT",
                            "CORE")) or _PLN.match(c):
        return "planned"
    if any(w in t for w in ("COMMERC", "BUSINESS", "RETAIL", "OFFICE", "HIGHWAY", "SHOPPING")) or _COM.match(c):
        return "commercial"
    if any(w in t for w in ("MULTI", "APARTMENT", "DUPLEX", "TOWNH", "MANUFACTURED", "MOBILE", "TWO-FAMILY",
                            "TWO FAMILY", "HIGH DENSITY", "MEDIUM DENSITY")) or _MFR.match(c):
        return "multifamily"
    if any(w in t for w in ("SINGLE", "RESIDEN", "ESTATE", "DWELLING", "NEIGHBORHOOD")) or _RES.match(c):
        return "residential"
    if any(w in t for w in ("AGRICULT", "RURAL", "RANCH", "FARM")) or _AGR.match(c):
        return "agricultural"
    if any(w in t for w in ("PUBLIC", "CIVIC", "INSTITUTION", "PARK", "OPEN SPACE", "AVIATION", "AIRPORT",
                            "RECREATION", "NATURE", "CONSERVATION", "GOVERNMENT")) or _PUB.match(c):
        return "public"
    return "other"


def _get(url: str, params: dict, timeout: int = 180) -> dict:
    ctx = ssl.create_default_context(cafile=_CA if os.path.exists(_CA) else None)
    req = urllib.request.Request(f"{url}?{urllib.parse.urlencode(params)}",
                                 headers={"User-Agent": "Mozilla/5.0 (acre-zoning)"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    return {}


def pull_city(city: str) -> list:
    """Every polygon of the city's layer as (code, desc, shapely geometry)."""
    from shapely.geometry import shape
    url, code_f, desc_f = REGISTRY[city]
    meta = _get(url, {"f": "json"})
    page = min(int(meta.get("maxRecordCount") or 1000), 2000)
    fields = ",".join(f for f in (code_f, desc_f) if f)
    rows, offset = [], 0
    while True:
        d = _get(url + "/query", {"where": "1=1", "outFields": fields, "outSR": "4326", "f": "geojson",
                                  "orderByFields": "OBJECTID" if any(f["name"] == "OBJECTID" for f in meta.get("fields", [])) else "",
                                  "resultRecordCount": page, "resultOffset": offset})
        got = d.get("features")
        if got is None:
            raise SystemExit(f"{city}: no features at offset {offset} — {str(d)[:140]}")
        for f in got:
            g = f.get("geometry")
            p = f.get("properties") or {}
            if not g or g.get("type") not in ("Polygon", "MultiPolygon"):
                continue
            code = str(p.get(code_f) or "").strip()
            desc = str(p.get(desc_f) or "").strip() if desc_f else ""
            if not code and not desc:
                continue
            try:
                geom = shape(g)
                if not geom.is_valid:
                    geom = geom.buffer(0)
            except Exception:
                continue
            rows.append((code, desc, geom))
        if len(got) < page:
            break
        offset += page
    return rows


def dissolve(city: str, rows: list, tol_m: float = 10.0) -> list:
    """One feature per (code, desc), unioned and simplified."""
    from shapely.ops import unary_union
    from shapely.geometry import MultiPolygon
    from shapely.geometry import mapping
    groups: dict = {}
    for code, desc, geom in rows:
        groups.setdefault((code, desc), []).append(geom)
    feats = []
    for (code, desc), geoms in groups.items():
        try:
            u = unary_union(geoms)
        except Exception:
            u = unary_union([g.buffer(0) for g in geoms])
        cls = classify(code, desc)
        if cls == "none":
            continue                # not a district: outside city limits, right of way
        props = {"CITY": city, "CODE": code or None, "DESC": desc or None, "CLASS": cls}
        # ONE FEATURE PER PART, not one multipolygon per district. A city's
        # "SF-3" is hundreds of separate patches spread over the whole city;
        # as one multipolygon its bbox covers every grid cell in town and
        # every parcel tests every district's thousands of vertices — Travis
        # ran past ten minutes. As parts, the bbox test does its job.
        parts = list(u.geoms) if isinstance(u, MultiPolygon) else [u]
        for part in parts:
            if part.area * 111320.0 * 110540.0 < 400.0:      # a dissolve sliver, not a district
                continue
            g = simplify_geometry(mapping(part), tol_m, nd=5)
            if g is None:
                continue
            ff = {"type": "Feature", "properties": {k: v for k, v in props.items() if v is not None},
                  "geometry": g}
            bb = bbox(g)
            if bb:
                ff["bbox"] = [round(v, 5) for v in bb]
            feats.append(ff)
    return feats


def build(cities: list[str]) -> None:
    os.makedirs(OUT, exist_ok=True)
    existing, meta_cities = [], {}
    if os.path.exists(DEST):
        with open(DEST, encoding="utf-8") as fh:
            existing = [f for f in json.load(fh).get("features", [])
                        if (f.get("properties") or {}).get("CITY") not in cities]
        mp = DEST[:-len(".geojson")] + ".meta.json"
        if os.path.exists(mp):
            with open(mp, encoding="utf-8") as fh:
                meta_cities = json.load(fh).get("cities", {})
    feats = list(existing)
    for city in cities:
        t0 = time.time()
        try:
            rows = pull_city(city)
            new = dissolve(city, rows)
        except SystemExit as e:
            print(f"  {city:<14} FAILED {e}")
            continue
        except Exception as e:
            print(f"  {city:<14} FAILED {e}")
            continue
        feats += new
        mix: dict = {}
        for f in new:
            k = f["properties"]["CLASS"]
            mix[k] = mix.get(k, 0) + 1
        meta_cities[city] = {"source_url": REGISTRY[city][0], "code_field": REGISTRY[city][1],
                             "desc_field": REGISTRY[city][2], "polygons_pulled": len(rows),
                             "districts": len(new), "classes": mix, "retrieved": date.today().isoformat()}
        print(f"  {city:<14} {len(rows):>8,} polygons -> {len(new):>4} districts  "
              + " ".join(f"{k}:{v}" for k, v in sorted(mix.items())) + f"  ({time.time()-t0:.0f}s)", flush=True)
        _write(feats, meta_cities)
    _write(feats, meta_cities)


def _write(feats: list, meta_cities: dict) -> None:
    # Atomic: the file is rewritten after every city, and anything that lists
    # data/overlays (the tests, every Overlays() reader) must never see a
    # half-written JSON.
    tmp = DEST + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "features": feats}, fh, separators=(",", ":"))
    os.replace(tmp, DEST)
    meta = {
        "source": "City zoning district layers published by each city on ArcGIS Online or its own ArcGIS Server; see cities",
        "note": ("Texas counties do not zone and no statewide layer exists. One polygon per (city, code, "
                 "description), dissolved from each city's layer and simplified at 10 m. CLASS folds each "
                 "city's code table into industrial / commercial / multifamily / residential / agricultural / "
                 "planned / public / other and is a reading aid, not the ordinance: a PD permits what its "
                 "ordinance says, and 'other' is not 'unzoned'. A city absent from this file is UNREAD, not "
                 "unzoned; zoning_bulk says which."),
        "cities": meta_cities,
        "features": len(feats),
        "simplify_tolerance_m": 10.0,
    }
    with open(DEST[:-len(".geojson")] + ".meta.json", "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", action="append", help="one registry city (repeatable); default all")
    a = ap.parse_args()
    cities = a.city or list(REGISTRY)
    unknown = [c for c in cities if c not in REGISTRY]
    if unknown:
        sys.exit(f"not in REGISTRY: {unknown}")
    build(cities)
    print(f"  zoning.geojson: {os.path.getsize(DEST)/1e6:.1f} MB")


if __name__ == "__main__":
    main()

"""The orphan-wells row re-read at each golden parcel, apart from build_orphan_wells.py and orphanwells.py.

The list: the workbook in RRC's zip, read as sheet XML with zipfile and ElementTree (not openpyxl), taking only the cells
of columns A (DISTRICT_NAME), B (API), I (COUNTY_NAME), J (CALC_MONTHS_P5_INACT), K and L (latitude, longitude) — the
header row is checked to name them there; columns C to H (operator, lease, their numbers, well number, field) are never
dereferenced. Positions: NAD27 moved to NAD83 with pyproj; distances on the GRS80 ellipsoid (pyproj.Geod), not a sphere.
Cross-checks: the Commission's NAD83 bottom spot for the same API (data.texas.gov uumf-5r4y, queried here), and W-3
plugging records for the APIs within 5 mi (data.texas.gov wfzn-9fje, queried here).

Round 5, step 44: a well the list gives no position is placed here as the builder places it, read apart from it: RRC's
GIS viewer by API number, live (Horiz/Dir Surface Locations, layer 9, then Well Locations, layer 1, asking for the API and
NAD83 position only), else the Commission's bottom spot (uumf-5r4y), kept only within a mile of the county the list names
or the one its API number codes (data/boundaries/tx_counties.geojson, measured in Texas Centric Albers, EPSG:3083).

Since 2026-12-13 the row's statement is written as the row gives it and held to the row text the golden file keeps
(qa_common): the nearest listed well with its API number, its months inactive and how it was placed, the counts within
1, 2 and 5 mi, those of the 5-mi ones with a W-3 on file, and what the list places in the parcel's county. Before, the
reader printed what it measured and a person compared it.

    python3 platform/qa/orphan_golden_check.py data/water/raw/rrc_orphan/<zip> platform/etl/golden/oilfield_parcels.json OUT.json"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET
from typing import Any, cast
from pyproj import Geod, Transformer
from shapely.geometry import Point, shape
from shapely.ops import transform as reproject

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa  # noqa: E402

ROW = "orphan_wells"
STORE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "water",
                     "orphan_wells.json.gz")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
COLS = {"A": "DISTRICT_NAME", "B": "API", "I": "COUNTY_NAME", "J": "CALC_MONTHS_P5_INACT", "K": "latitude", "L": "longitude"}
MILE = 1609.344
geod = Geod(ellps="GRS80")
to83 = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)


def fetch(url) -> Any:
    """Round 6's network rule: a reset, a timeout, a 429 or a 5xx is tried three more times at most; a 403 or 407 stops
    the reader at once, never retried."""
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ACRE AI golden check"}), timeout=120) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (403, 407):
                raise SystemExit(f"refused ({e.code}), not retried: {url[:200]}")
            if (e.code != 429 and e.code < 500) or i == 3:
                raise
        except OSError:
            if i == 3:
                raise
        time.sleep(2 ** (i + 1))


def portal(dataset, params):
    return fetch(f"https://data.texas.gov/resource/{dataset}.json?" + urllib.parse.urlencode(params))


VIEWER = "https://gis.rrc.texas.gov/server/rest/services/rrc_public/RRC_Public_Viewer_Srvs/MapServer/{}/query"
to_albers = Transformer.from_crs("EPSG:4269", "EPSG:3083", always_xy=True).transform


def viewer(layer, apis):
    out = {}
    for i in range(0, len(apis), 100):
        part = apis[i:i + 100]
        q = urllib.parse.urlencode({"where": "API IN (" + ",".join(f"'{a}'" for a in part) + ")",
                                    "outFields": "API,GIS_LAT83,GIS_LONG83", "orderByFields": "OBJECTID",
                                    "returnGeometry": "false", "f": "json"})
        for f in fetch(VIEWER.format(layer) + "?" + q).get("features") or []:
            a = f["attributes"]
            if a.get("API") in part and a["API"] not in out and a.get("GIS_LAT83") and a.get("GIS_LONG83"):
                out[a["API"]] = (float(a["GIS_LAT83"]), float(a["GIS_LONG83"]))
    return out


def place_unlisted(rows, pts, counties):
    """The list's unpositioned wells at RRC's position for the API number, within a mile of a county they name."""
    want = [r["API"] for r, q in zip(rows, pts) if q is None]
    got = viewer(9, want)
    got.update({a: p for a, p in viewer(1, [a for a in want if a not in got]).items()})
    rest = [a for a in want if a not in got]
    for i in range(0, len(rest), 100):
        w = "api in (" + ",".join(f"'{a}'" for a in rest[i:i + 100]) + ")"
        for b in portal("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83", "$where": w, "$limit": 5000}):
            if b.get("gis_lat83") and b["api"] not in got:
                got[b["api"]] = (float(b["gis_lat83"]), float(b["gis_long83"]))
    by_code = {f["properties"]["FIPS"][-3:]: n for n, f in counties.items()}
    placed = {}
    for r, q in zip(rows, pts):
        if q is not None or r["API"] not in got:
            continue
        la, lo = got[r["API"]]
        pt = reproject(to_albers, Point(lo, la))
        named = {(r.get("COUNTY_NAME") or "").upper(), (by_code.get(r["API"][:3]) or "").upper()} - {""}
        if any(n in counties and counties[n]["albers"].distance(pt) <= MILE for n in named):
            placed[r["API"]] = (la, lo)
    return placed


def read_list(zpath):
    outer = zipfile.ZipFile(zpath)
    inner = zipfile.ZipFile(outer.open([n for n in outer.namelist() if n.lower().endswith(".xlsx")][0]))
    shared = [("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"]))) for si in ET.parse(inner.open("xl/sharedStrings.xml")).getroot()]
    sheet = [n for n in inner.namelist() if n.startswith("xl/worksheets/sheet")][0]
    rows = []
    for _ev, row in ET.iterparse(inner.open(sheet)):
        if row.tag != "{%s}row" % NS["m"]:
            continue
        rec = {}
        for c in row.findall("m:c", NS):
            col = cast(re.Match, re.match(r"[A-Z]+", cast(str, c.get("r")))).group(0)   # every cell names its reference
            if col not in COLS:
                continue                                   # C..H are never dereferenced
            v = c.find("m:v", NS)
            if v is None:
                rec[COLS[col]] = None
                continue
            rec[COLS[col]] = shared[int(cast(str, v.text))] if c.get("t") == "s" else v.text
        rows.append(rec)
        row.clear()
    head = rows[0]
    assert all(head.get(v) == v for v in COLS.values()), head
    return rows[1:]


def _api(a):
    return f"42-{a[:3]}-{a[3:]}" if len(a) == 8 and a.isdigit() else (a or "not given")


def phrases(res, county):
    """The row's statement as the list gives it (a parcel's figures as main gathers them), then the statement from
    the row's first word to its source note."""
    cty = str(county).strip() if county and str(county).strip() else None
    where = f" in {cty} County" if cty else ""
    in_cty = ""
    if cty:
        n, by_api, unplaced = res["county_listed"], res["county_placed_by_api"], res["county_unplaced"]
        in_cty = f"; the list places none in {cty} County"
        if n:
            in_cty = (f"; the list places {n:,} in {cty} County"
                      + (f", {by_api:,} of them at RRC's map position for their API number, the list giving none"
                         if by_api else "")
                      + (f", {unplaced:,} {'more ' if by_api else 'of them '}without a position" if unplaced else ""))
    nb = res.get("nearest")
    if not nb:
        said = ("none of the Railroad Commission's listed orphaned wells lies within 5 mi of the "
                f"centroid{where}{in_cty}")
        return [said, f"orphan wells: {said} (RRC's list of orphaned wells, page updated"]
    listed_in = " ".join(w.capitalize() for w in str(nb.get("county") or "").split())
    own = f", listed in {listed_in} County" if listed_in and (not cty or listed_in.upper() != cty.upper()) else ""
    months = f", its operator's P-5 inactive {nb['months']:,} months by RRC's count" if nb.get("months") else ""
    if nb.get("placed_by_api"):
        months += ", placed at RRC's map position for its API number, the list giving none"
    plug = f"; a W-3 plugging report of {nb['w3'][:4]} is on file for its API number" if nb.get("w3") else ""
    n1, n2, n5 = res["within_1mi"], res["within_2mi"], res["within_5mi"]
    counts = (f"{n1:,} within 1 mi, {n2:,} within 2 mi and {n5:,} within 5 mi" if n1 else
              f"none within 1 mi, {n2:,} within 2 mi and {n5:,} within 5 mi" if n2 else
              f"none within 2 mi, {n5:,} within 5 mi")
    if res.get("w3_within_5mi"):
        counts += f", {res['w3_within_5mi']:,} of the 5-mi ones with a W-3 plugging report on file"
    d = nb["m"]
    dist = f"{d:,.0f} m" if d < 1000 else f"{d / MILE:,.1f} mi"
    said = (f"the nearest well on the Railroad Commission's orphan list lies {dist} from the centroid{where} "
            f"(API {_api(nb['api'])}{own}{months}{plug}); {counts}{in_cty}")
    return [said, f"orphan wells: {said} (RRC's list of orphaned wells, page updated"]


def store_read(path: str = STORE) -> tuple[list[dict], str | None]:
    """The list the store says it read, by its sha256 and size, and the day: of the store, its meta alone."""
    meta = qa.store_meta(path) or {}
    if not meta.get("download_sha256"):
        return [], None
    name = str(meta.get("download_url") or "the list").rsplit("/", 1)[-1]
    return ([{"name": name, "sha256": meta["download_sha256"], "bytes": meta.get("download_bytes")}],
            meta.get("retrieved"))


def main():
    print("the list held is " + qa.same_documents([qa.held_file(sys.argv[1])], *store_read())[1])
    rows = read_list(sys.argv[1])
    parcels = qa.parcels(sys.argv[2])
    pts = []
    for r in rows:
        try:
            la, lo = float(r.get("latitude")), float(r.get("longitude"))
        except (TypeError, ValueError):
            pts.append(None)
            continue
        x, y = to83.transform(lo, la)
        pts.append((y, x))
    counties = {}
    for f in json.load(open("data/boundaries/tx_counties.geojson"))["features"]:
        pr = f["properties"]
        name = str(pr.get("NAME") or pr.get("name") or "").upper()
        fips = str(pr.get("GEOID") or pr.get("FIPS") or pr.get("fips") or "")
        counties[name] = {"properties": {"FIPS": fips}, "albers": reproject(to_albers, shape(f["geometry"]))}
    by_api = place_unlisted(rows, pts, counties)
    pts = [q if q is not None else by_api.get(r["API"]) for r, q in zip(rows, pts)]
    print(f"{len(by_api)} wells the list gives no position placed at RRC's position for their API number")
    results = []
    for name, p in parcels.items():
        lat, lon, cty = p["record"]["location.lat"], p["record"]["location.lon"], (p["record"].get("parcel.county") or "").upper()
        near = []
        for r, q in zip(rows, pts):
            if q is None:
                continue
            _a, _b, d = geod.inv(lon, lat, q[1], q[0])
            if d < 5 * MILE:
                near.append((d, r["API"], int(float(r["CALC_MONTHS_P5_INACT"])), r["COUNTY_NAME"], r["API"] in by_api))
        near.sort()
        in_cty = [r for r in rows if (r.get("COUNTY_NAME") or "").upper() == cty]
        res = {"within_1mi": sum(d < MILE for d, *_ in near), "within_2mi": sum(d < 2 * MILE for d, *_ in near), "within_5mi": len(near),
               "county_listed": len(in_cty), "county_placed_by_api": sum(1 for r in in_cty if r["API"] in by_api),
               "county_unplaced": sum(1 for r in in_cty if not r.get("latitude") and r["API"] not in by_api),
               "nearest": None}
        if near:
            d, api, months, ncty, nby = near[0]
            b = portal("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83", "$where": f"api = '{api}'"})
            bd = None
            if b:
                _a, _b, bd = geod.inv(lon, lat, float(b[0]["gis_long83"]), float(b[0]["gis_lat83"]))
            apis = ",".join(f"'{a}'" for _d, a, _m, _c, _b in near)
            w3 = portal("wfzn-9fje", {"$select": "api_no,max(w3_date) as w3", "$where": f"on_top_record = true AND api_no in ({apis})",
                                      "$group": "api_no"})
            w3 = {r["api_no"]: r["w3"][:10] for r in w3 if r.get("w3")}
            res["nearest"] = {"api": api, "m": round(d, 1), "mi": round(d / MILE, 2), "months": months, "county": ncty,
                              "bottom_spot_m": round(bd, 1) if bd is not None else None, "w3": w3.get(api), "placed_by_api": nby}
            res["w3_within_5mi"] = len(w3)
            res["w3_dates"] = sorted(w3.items())
        ph = phrases(res, p["record"].get("parcel.county"))
        results.append({**qa.compare(name, ROW, (p.get("lines") or {}).get(ROW), ph), "read": res})
        print(name, json.dumps(res))
    qa.report(results, sys.argv[3])


if __name__ == "__main__":
    main()

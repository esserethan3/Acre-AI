"""The orphan-wells row re-read at each golden parcel, apart from build_orphan_wells.py and orphanwells.py.

The list: the workbook in RRC's zip, read as sheet XML with zipfile and ElementTree (not openpyxl), taking only the cells
of columns A (DISTRICT_NAME), B (API), I (COUNTY_NAME), J (CALC_MONTHS_P5_INACT), K and L (latitude, longitude) — the
header row is checked to name them there; columns C to H (operator, lease, their numbers, well number, field) are never
dereferenced. Positions: NAD27 moved to NAD83 with pyproj; distances on the GRS80 ellipsoid (pyproj.Geod), not a sphere.
Cross-checks: the Commission's NAD83 bottom spot for the same API (data.texas.gov uumf-5r4y, queried here), and W-3
plugging records for the APIs within 5 mi (data.texas.gov wfzn-9fje, queried here)."""
import json, re, sys, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET
from pyproj import Geod, Transformer

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
COLS = {"A": "DISTRICT_NAME", "B": "API", "I": "COUNTY_NAME", "J": "CALC_MONTHS_P5_INACT", "K": "latitude", "L": "longitude"}
MILE = 1609.344
geod = Geod(ellps="GRS80")
to83 = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)


def portal(dataset, params):
    url = f"https://data.texas.gov/resource/{dataset}.json?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ACRE AI golden check"}), timeout=120) as r:
        return json.loads(r.read().decode())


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
            col = re.match(r"[A-Z]+", c.get("r")).group(0)
            if col not in COLS:
                continue                                   # C..H are never dereferenced
            v = c.find("m:v", NS)
            if v is None:
                rec[COLS[col]] = None
                continue
            rec[COLS[col]] = shared[int(v.text)] if c.get("t") == "s" else v.text
        rows.append(rec)
        row.clear()
    head = rows[0]
    assert all(head.get(v) == v for v in COLS.values()), head
    return rows[1:]


def main():
    rows = read_list(sys.argv[1])
    parcels = json.load(open(sys.argv[2]))["parcels"]
    pts = []
    for r in rows:
        try:
            la, lo = float(r.get("latitude")), float(r.get("longitude"))
        except (TypeError, ValueError):
            pts.append(None)
            continue
        x, y = to83.transform(lo, la)
        pts.append((y, x))
    out = {}
    for name, p in parcels.items():
        lat, lon, cty = p["record"]["location.lat"], p["record"]["location.lon"], (p["record"].get("parcel.county") or "").upper()
        near = []
        for r, q in zip(rows, pts):
            if q is None:
                continue
            _a, _b, d = geod.inv(lon, lat, q[1], q[0])
            if d < 5 * MILE:
                near.append((d, r["API"], int(float(r["CALC_MONTHS_P5_INACT"])), r["COUNTY_NAME"]))
        near.sort()
        in_cty = [r for r in rows if (r.get("COUNTY_NAME") or "").upper() == cty]
        res = {"within_1mi": sum(d < MILE for d, *_ in near), "within_2mi": sum(d < 2 * MILE for d, *_ in near), "within_5mi": len(near),
               "county_listed": len(in_cty), "county_unplaced": sum(1 for r in in_cty if not r.get("latitude")),
               "nearest": None}
        if near:
            d, api, months, ncty = near[0]
            b = portal("uumf-5r4y", {"$select": "api,gis_lat83,gis_long83", "$where": f"api = '{api}'"})
            bd = None
            if b:
                _a, _b, bd = geod.inv(lon, lat, float(b[0]["gis_long83"]), float(b[0]["gis_lat83"]))
            apis = ",".join(f"'{a}'" for _d, a, _m, _c in near)
            w3 = portal("wfzn-9fje", {"$select": "api_no,max(w3_date) as w3", "$where": f"on_top_record = true AND api_no in ({apis})",
                                      "$group": "api_no"})
            w3 = {r["api_no"]: r["w3"][:10] for r in w3 if r.get("w3")}
            res["nearest"] = {"api": api, "m": round(d, 1), "mi": round(d / MILE, 2), "months": months, "county": ncty,
                              "bottom_spot_m": round(bd, 1) if bd is not None else None, "w3": w3.get(api)}
            res["w3_within_5mi"] = len(w3)
            res["w3_dates"] = sorted(w3.items())
        out[name] = res
        print(name, json.dumps(res))
    json.dump(out, open(sys.argv[3], "w"), indent=1)


main()

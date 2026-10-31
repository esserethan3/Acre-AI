"""An independent count of the FracFocus jobs near two golden parcels, read straight from DisclosureList_1.csv, apart from
build_fracfocus.py: Texas disclosures, NAD27 moved to NAD83, one per (API-10, start date, end date), the job's point
within 1 mi of the county it names or of the county its API number codes (county polygons read with shapely, the API
county by its FIPS code), then counts within 5 and 10 mi, base water, the jobs with none, and the parcel county's unplaced jobs."""
import csv, io, json, math, statistics, sys, zipfile, datetime as dt, re
from pyproj import Transformer
from shapely.geometry import shape, Point
from shapely.ops import transform
Z, COUNTIES, RRC = sys.argv[1], sys.argv[2], sys.argv[3]
import gzip
_sc = json.load(gzip.open(RRC, "rt", encoding="utf-8"))
RRCPT = {f"{a:08d}": (y / 1e5, x / 1e5) for a, y, x in zip(_sc["api"], _sc["lat"], _sc["lon"]) if a > 0}
RECOVERED = {}
P = {"orla": (31.82, -103.93), "gardendale": (32.02, -102.37), "fort_stockton": (30.89, -102.88), "tilden": (28.46, -98.55),
     "stanton": (32.13, -101.79), "kendall": (29.95, -98.85), "yoakum": (33.05, -102.75), "reagan": (31.30, -101.55)}
MI = 1609.344
t27 = Transformer.from_crs("EPSG:4267", "EPSG:4269", always_xy=True)
alb = Transformer.from_crs(4269, 3083, always_xy=True)
cty, by_fips = {}, {}
for f in json.load(open(COUNTIES))["features"]:
    nm = (f["properties"].get("NAME") or f["properties"].get("name") or "").upper()
    cty[nm] = transform(lambda x, y, z=None: alb.transform(x, y), shape(f["geometry"]))
    by_fips[str(f["properties"].get("fips"))] = cty[nm]
PCTY = {"orla": "REEVES", "gardendale": "ECTOR", "fort_stockton": "PECOS", "tilden": "MCMULLEN", "stanton": "MARTIN",
        "kendall": "KENDALL", "yoakum": "YOAKUM", "reagan": "REAGAN"}
def hav(a, b, c, d):
    R = 6371008.8; p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))
day = lambda s: dt.datetime.strptime(s.strip(), "%m/%d/%Y %I:%M:%S %p").date().isoformat()
src = {}
with zipfile.ZipFile(Z).open("WaterSource_1.csv") as raw:
    for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")):
        src.setdefault(r["DisclosureId"], []).append((r["Description"].strip(), float(r["Percent"] or 0)))
jobs = {}
with zipfile.ZipFile(Z).open("DisclosureList_1.csv") as raw:
    for r in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")):
        if r["StateName"].strip().lower() != "texas": continue
        api = re.sub(r"\D", "", r["APINumber"])[:10]
        try: s, e = day(r["JobStartDate"]), day(r["JobEndDate"])
        except ValueError: continue
        if e > "2026-10-29" or len(api) < 10: continue
        try: lon, lat = float(r["Longitude"]), float(r["Latitude"])
        except ValueError: continue
        if "27" in r["Projection"]: lon, lat = t27.transform(lon, lat)
        w = float(r["TotalBaseWaterVolume"]) if r["TotalBaseWaterVolume"].strip() else None
        jobs.setdefault((api, s, e), []).append((lat, lon, re.sub(r"(?i)\s+county$", "", r["CountyName"].strip()).upper(), w if w and w > 0 else None, r["FFVersion"], src.get(r["DisclosureId"])))
for name, (la, lo) in P.items():
    out = {"5": 0, "10": 0, "vols": [], "years": {}, "offcounty": 0, "near": None, "latest": None, "f4": 0, "share": {}, "sgal": 0.0,
           "unplaced_in_county": 0}
    for k, copies in jobs.items():
        lat, lon, c, _w, _v, _s = copies[0]
        apart = max(hav(a[0], a[1], b[0], b[1]) for a in copies for b in copies) > MI
        gs = [g for g in (cty.get(c), by_fips.get("48" + k[0][2:5])) if g is not None]
        pt = Point(*alb.transform(lon, lat))
        outside = not gs or min(g.distance(pt) for g in gs) > MI
        byrrc = False
        if apart or outside:
            q = RRCPT.get(k[0][2:10])
            if q is not None and gs and min(g.distance(Point(*alb.transform(q[1], q[0]))) for g in gs) <= MI:
                lat, lon, byrrc = q[0], q[1], True      # placed at RRC's location for the API number
        if c == PCTY[name] and (apart or outside) and not byrrc:
            out["unplaced_in_county"] += 1
        if (apart or outside) and not byrrc:
            continue
        d = hav(la, lo, lat, lon)
        if d > 10 * MI: continue
        if byrrc:
            out["byrrc"] = out.get("byrrc", 0) + 1
            RECOVERED[k[0]] = (lat, lon)
        out["10"] += 1; out["5"] += d < 5 * MI
        vols = {x[3] for x in copies if x[3]}
        kept = None
        if len(vols) == 1: kept = next(iter(vols))
        elif len(vols) > 1:
            top = max(x[4] for x in copies); tv = {x[3] for x in copies if x[4] == top and x[3]}
            if len(tv) == 1: kept = next(iter(tv))
        if kept: out["vols"].append(kept)
        best = sorted(copies, key=lambda x: (-int(x[4] or 0), x[3] is None))[0]
        out["f4"] += best[4] == "4"
        ss = next((x[5] for x in sorted(copies, key=lambda x: (x[3] != kept, -int(x[4] or 0))) if x[5]), None)
        if ss and kept:
            out["sgal"] += kept
            for lab, pct in ss: out["share"][lab] = out["share"].get(lab, 0) + kept * pct / 100
        out["years"][k[2][:4]] = out["years"].get(k[2][:4], 0) + 1
        if out["near"] is None or d < out["near"][0]: out["near"] = (d, k)
        if out["latest"] is None or (k[2], -d) > (out["latest"][1][2], -out["latest"][0]): out["latest"] = (d, k)
    v = out["vols"]
    if not out["10"]:
        print(name, "no job within 10 mi"); continue
    print(name, "nearest", out["near"][1], f"{out['near'][0] / MI:.2f} mi", "| latest", out["latest"][1], f"{out['latest'][0] / MI:.2f} mi")
    tot = out["sgal"]
    print(name, "form-4 jobs", out["f4"], "| sources by volume:", sorted(((k, f"{v / tot:.0%}") for k, v in out["share"].items()), key=lambda kv: -out["share"][kv[0]]) if tot else None)
    print(name, "within 5 mi", out["5"], "within 10 mi", out["10"], "| with a volume", len(v), f"acre-ft {sum(v) / 325851.43:,.0f}", f"median {statistics.median(v):,.0f} gal",
          "| last years", sorted(out["years"].items())[-5:], "| off-county within reach", out["offcounty"],
          "| with no volume", out["10"] - len(v), "| unplaced in the parcel's county", out["unplaced_in_county"], "| placed by RRC", out.get("byrrc", 0))
json.dump(RECOVERED, open(sys.argv[4], "w"))

"""Re-read the shaking row at each golden parcel from USGS ComCat's ShakeMaps, apart from build_shakemaps.py and
shaking.py (2026-11-17).

THE EVENTS. ComCat's FDSN event service is asked for every earthquake of M4 or more since 2000-01-01 that carries a
ShakeMap, inside the box the seismicity store reads, and the answer is held to ComCat's own count of the same query.
Each event's record is read with its superseded products (`includesuperseded`), and the ShakeMap read is the one
ComCat held when the store was read: of each ShakeMap's versions, the last updated by the store's `read_at`, unless
that is a deletion; of those, the one of highest preferred weight, then the latest. An event with no ShakeMap at the
read is set aside, and so is one whose map does not reach Texas's bounding box, which the line does not count.

THE GRIDS. As the store keeps them: the version's medium-resolution MMI coverage (`coverage_mmi_medium_res.covjson`, a
grid of 1/60 degree), or, for an older map, its `grid.xml`, thinned to about 1/60 degree (every k-th node from the
south-west corner, k the whole number nearest 1/60 over the grid's step); every node kept to the tenth. Each is read
here by a parser of its own and held to its axes and shape. A map's extent is the version's own (its minimum and
maximum latitude and longitude, which give the grid's axes to the thousandth), so a grid is fetched only where the
extent comes within 0.1 degree of a golden centroid or of the edge of Texas's box; elsewhere the extent alone says
whether the map reaches Texas.

THE ROW. At each centroid every grid that covers it gives ShakeMap's MMI by bilinear interpolation between the four
nodes around it, and the reader writes what the row says: of the events whose map reaches Texas, the strongest at the
centroid, its Roman numeral (the value rounded) with its name and tenth, the event's magnitude, UTC date and the place
ComCat names, its epicentre's distance along the GRS80 ellipsoid, and how many reach MMI IV (3.5) or more and V (4.5)
or more. The row is silent where none reaches IV.

AS OF THE STORE'S READ. ShakeMaps are revised, and ComCat revises events. A ShakeMap version updated after the read is
not read, and the event is listed under `after_read`; so is an event whose ComCat record was updated after the read,
its magnitude, time and place taken as ComCat gives them now (a difference it makes is for a person to read). An event
that has no ShakeMap as of the read, an origin after it among them, is set aside and listed. Reads time, magnitude,
position, ComCat's place and the MMI layer only.

    python3 platform/qa/shakemap_check.py platform/etl/golden/oilfield_parcels.json OUT.json [--store PATH]
    python3 platform/qa/shakemap_check.py --self-test
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import io
import json
import math
import os
import re
import sys
import time
import urllib.parse
import zipfile
from fractions import Fraction

import qa_common as qa

SERVICE = "https://earthquake.usgs.gov/fdsnws/event/1"
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
STORE = os.path.join(ROOT, "data", "water", "shakemaps.json.gz")
# the box the seismicity store reads, and Texas's own bounding box (west, south, east, north)
BOX = {"minlatitude": 25.5, "maxlatitude": 36.8, "minlongitude": -107.0, "maxlongitude": -93.2}
TEXAS = (-106.65, 25.84, -93.51, 36.50)
SINCE, MIN_MAG = "2000-01-01", 4.0
STEP = 1 / 60                                              # an older map's grid is thinned to about this
NEAR = 0.1                                                 # degrees: a map so near a centroid or the edge is read
COVERAGE = "download/coverage_mmi_medium_res.covjson"
GRID_XML = ("download/grid.xml.zip", "download/grid.xml")
IV, V = 3.5, 4.5
ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII", 9: "IX", 10: "X"}
NAME = {1: "not felt", 2: "weak", 3: "weak", 4: "light", 5: "moderate", 6: "strong", 7: "very strong", 8: "severe",
        9: "violent", 10: "extreme"}
PAUSE = 0.25                                               # seconds between requests to ComCat


def query() -> dict:
    return {**BOX, "starttime": SINCE, "minmagnitude": MIN_MAG, "eventtype": "earthquake", "producttype": "shakemap"}


def _get(url: str) -> bytes:
    time.sleep(PAUSE)
    return qa.get(url)


def event_list() -> list[dict]:
    """ComCat's events with a ShakeMap, held to ComCat's count of the same query."""
    q = query()
    url = f"{SERVICE}/query?" + urllib.parse.urlencode({**q, "format": "geojson", "orderby": "time-asc"})
    feats = json.loads(_get(url))
    n = int(_get(f"{SERVICE}/count?" + urllib.parse.urlencode(q)).decode().strip())
    feats = feats.get("features") or []
    if len(feats) != n:
        raise RuntimeError(f"ComCat gave {len(feats):,} events where its count says {n:,}")
    return feats


def as_of(products: list[dict], read_ms: int) -> tuple[dict | None, bool]:
    """(the ShakeMap ComCat held at the read, whether any of its versions was updated after it). Of each ShakeMap (its
    source and code), the last version updated by the read, unless that is a deletion; of those, the highest preferred
    weight, then the latest."""
    last: dict[tuple, dict] = {}
    later = False
    for s in products:
        t = int(s.get("updateTime") or 0)
        if t > read_ms:
            later = True
            continue
        k = (s.get("source"), s.get("code"))
        if k not in last or t > int(last[k].get("updateTime") or 0):
            last[k] = s
    held = [s for s in last.values() if str(s.get("status") or "").upper() != "DELETE"]
    if not held:
        return None, later
    return max(held, key=lambda s: (int(s.get("preferredWeight") or 0), int(s.get("updateTime") or 0))), later


def extent(sm: dict) -> tuple[float, float, float, float] | None:
    """(west, south, east, north) as the version states its map, or None where it states none."""
    p = sm.get("properties") or {}
    try:
        return (float(p["minimum-longitude"]), float(p["minimum-latitude"]), float(p["maximum-longitude"]),
                float(p["maximum-latitude"]))
    except (KeyError, TypeError, ValueError):
        return None


def reaches(ext: tuple[float, float, float, float]) -> bool:
    w, s, e, n = TEXAS
    return ext[0] <= e and ext[2] >= w and ext[1] <= n and ext[3] >= s


def borderline(ext: tuple[float, float, float, float]) -> bool:
    """Whether the extent lies within NEAR of deciding the other way (an edge of it near the edge of Texas's box)."""
    w, s, e, n = TEXAS
    return min(abs(ext[0] - e), abs(ext[2] - w), abs(ext[1] - n), abs(ext[3] - s)) < NEAR


def near(ext: tuple[float, float, float, float], lat: float, lon: float) -> bool:
    return ext[0] - NEAR <= lon <= ext[2] + NEAR and ext[1] - NEAR <= lat <= ext[3] + NEAR


def from_coverage(cov: dict) -> dict:
    """{x0, y0, dx, dy, nx, ny, t} (t: the nodes in tenths, row by row from the south-west) from an MMI coverage."""
    dom = cov.get("domain") or {}
    if cov.get("type") != "Coverage" or dom.get("domainType") != "Grid":
        raise ValueError("the MMI layer is not a gridded coverage")
    x, y = dom["axes"]["x"], dom["axes"]["y"]
    nx, ny = int(x["num"]), int(y["num"])
    r = cov["ranges"]["MMI"]
    vals = r["values"]
    if r.get("axisNames") != ["y", "x"] or list(r.get("shape") or []) != [ny, nx] or len(vals) != nx * ny:
        raise ValueError("the coverage's values are not its axes' shape")
    if not (nx > 1 and ny > 1 and x["stop"] > x["start"] and y["stop"] > y["start"]):
        raise ValueError("the coverage's axes do not run west to east and south to north")
    if any(v is None or not 0 <= v <= 12 for v in vals):
        raise ValueError("an MMI value is missing or off the scale")
    return {"x0": Fraction(x["start"]), "y0": Fraction(y["start"]),
            "dx": (Fraction(x["stop"]) - Fraction(x["start"])) / (nx - 1),
            "dy": (Fraction(y["stop"]) - Fraction(y["start"])) / (ny - 1), "nx": nx, "ny": ny,
            "t": [int(round(v * 10)) for v in vals]}


def from_grid_xml(text: str) -> dict:
    """The same from an older map's grid.xml (rows from the north-west, longitude fastest), each node held to where its
    specification puts it, thinned to about 1/60 degree from the south-west corner."""
    m = re.search(r"<grid_specification\b([^>]*)>", text)
    if not m:
        raise ValueError("the grid.xml has no grid specification")
    spec = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
    cols = {name: int(i) - 1 for i, name in re.findall(r'<grid_field\s+index="(\d+)"\s+name="(\w+)"', text)}
    if not {"LON", "LAT", "MMI"} <= set(cols):
        raise ValueError("the grid.xml names no LON, LAT and MMI fields")
    nx, ny = int(spec["nlon"]), int(spec["nlat"])
    w, s, e, n = (float(spec[k]) for k in ("lon_min", "lat_min", "lon_max", "lat_max"))
    if not (nx > 1 and ny > 1 and e > w and n > s):
        raise ValueError("the grid.xml's specification is not a grid")
    dx, dy = (e - w) / (nx - 1), (n - s) / (ny - 1)
    data = text.split("<grid_data>", 1)[1].split("</grid_data>", 1)[0].split()
    k = len(cols)
    if len(data) != nx * ny * k:
        raise ValueError(f"the grid.xml holds {len(data):,} values, not {nx} x {ny} nodes of {k}")
    south_up = [0.0] * (nx * ny)
    for r in range(nx * ny):
        row = data[r * k:(r + 1) * k]
        down, across = divmod(r, nx)
        off_x = abs(float(row[cols["LON"]]) - (w + across * dx)) > 0.002
        off_y = abs(float(row[cols["LAT"]]) - (n - down * dy)) > 0.002
        if off_x or off_y:
            raise ValueError(f"the grid.xml's node {r} is not where its specification puts it")
        v = float(row[cols["MMI"]])
        if not 0 <= v <= 12:
            raise ValueError("an MMI value is off the scale")
        south_up[(ny - 1 - down) * nx + across] = v
    kx, ky = max(1, round(STEP / dx)), max(1, round(STEP / dy))
    xs, ys = list(range(0, nx, kx)), list(range(0, ny, ky))
    fdx, fdy = (Fraction(e) - Fraction(w)) / (nx - 1), (Fraction(n) - Fraction(s)) / (ny - 1)
    return {"x0": Fraction(w), "y0": Fraction(s), "dx": fdx * kx, "dy": fdy * ky, "nx": len(xs), "ny": len(ys),
            "t": [int(round(south_up[b * nx + a] * 10)) for b in ys for a in xs]}


def grid_extent(g: dict) -> tuple[float, float, float, float]:
    return (float(g["x0"]), float(g["y0"]), float(g["x0"] + g["dx"] * (g["nx"] - 1)),
            float(g["y0"] + g["dy"] * (g["ny"] - 1)))


def mmi(g: dict, lat: float, lon: float) -> float | None:
    """The MMI at a point by bilinear interpolation between the four nodes around it, worked in exact fractions from
    the source's own axes and the centroid as held, then taken to the billionth as the line takes it: a value on a
    class's bound (MMI IV from 3.5) is on it. None off the grid."""
    fx, fy = (Fraction(lon) - g["x0"]) / g["dx"], (Fraction(lat) - g["y0"]) / g["dy"]
    nx, ny, eps = g["nx"], g["ny"], Fraction(1, 10 ** 6)
    if not (-eps <= fx <= nx - 1 + eps and -eps <= fy <= ny - 1 + eps):
        return None
    fx, fy = min(max(fx, Fraction(0)), Fraction(nx - 1)), min(max(fy, Fraction(0)), Fraction(ny - 1))
    i, j = min(int(fx), nx - 2), min(int(fy), ny - 2)
    a, b = fx - i, fy - j
    t = g["t"]
    v = ((1 - a) * (1 - b) * t[j * nx + i] + a * (1 - b) * t[j * nx + i + 1] + (1 - a) * b * t[(j + 1) * nx + i]
         + a * b * t[(j + 1) * nx + i + 1]) / 10
    return round(float(v), 9)


def grid_of(sm: dict) -> dict:
    c = sm.get("contents") or {}
    if c.get(COVERAGE):
        return from_coverage(json.loads(_get(c[COVERAGE]["url"])))
    key = next((k for k in GRID_XML if c.get(k)), None)
    if key is None:
        raise LookupError("the ShakeMap publishes neither an MMI coverage nor a grid.xml")
    body = _get(c[key]["url"])
    if key.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(body)) as z:
            names = [x for x in z.namelist() if x.endswith("grid.xml")]
            if len(names) != 1:
                raise ValueError(f"the grid.xml.zip holds {len(names)} grid.xml files")
            body = z.read(names[0])
    return from_grid_xml(body.decode("utf-8", "replace"))


def roman(v: float) -> str:
    k = max(1, min(10, int(math.floor(v + 0.5))))
    return f"MMI {ROMAN[k]} ({NAME[k]}, {v:.1f})"


def named(e: dict) -> str:
    place = re.sub(r"^\d{4}\s+", "", re.sub(r"\s+Earthquake$", "", (e.get("place") or "").strip()))
    where = (place if re.match(r"^\d+(\.\d+)? km [NSEW]{1,3} of ", place) else f"at {place}") if place else "unplaced"
    return f"the M{e['mag']:.1f} of {e['time'][:10]} {where}"


def phrases(lat: float, lon: float, n: int, events: list[dict]) -> tuple[list[str], dict]:
    """The row's facts at a point as the row phrases them, and what was read for them."""
    hits = sorted(((v, e) for e in events if e.get("grid") and (v := mmi(e["grid"], lat, lon)) is not None),
                  key=lambda t: (-t[0], t[1]["time"]))
    if not hits or hits[0][0] < IV:
        return [], {"strongest": None, "covering": len(hits)}
    v, e = hits[0]
    km = qa.hav(lat, lon, e["lat"], e["lon"]) / 1000.0
    n4, n5 = sum(1 for x, _e in hits if x >= IV), sum(1 for x, _e in hits if x >= V)
    tail = (f"{n4} of them reached MMI IV or more here" + (f", {n5} V or more" if n5 else "")) if n4 > 1 else \
        "the only one to reach MMI IV here"
    got = [f"of the {n} earthquakes of M4 or more since {SINCE[:4]} whose USGS ShakeMap reaches Texas",
           f"the strongest shaking estimated at the centroid is {roman(v)}",
           f"from {named(e)}, its epicentre {km:,.1f} km away", tail]
    return got, {"strongest": {"id": e["id"], "mmi": round(v, 3), "km": round(km, 2)}, "iv": n4, "v": n5,
                 "covering": len(hits)}


def read_at(path: str) -> tuple[str, dict]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        m = (json.load(fh) or {}).get("meta") or {}
    if not m.get("read_at"):
        raise SystemExit("the store's meta gives no read_at")
    return m["read_at"], m.get("query") or {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("golden")
    ap.add_argument("out")
    ap.add_argument("--store", default=STORE)
    a = ap.parse_args(argv)
    at, asked = read_at(a.store)
    if asked != query():
        raise SystemExit(f"the store was read with another query ({asked}); this reader asks {query()}")
    read_ms = int(dt.datetime.fromisoformat(at.rstrip("Z")).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    ps = qa.parcels(a.golden)
    points = {name: (float(p["record"]["location.lat"]), float(p["record"]["location.lon"])) for name, p in ps.items()}
    feats = event_list()
    kept, aside, after = [], {"no_shakemap_at_the_read": [], "no_mmi_grid": [], "not_reaching_texas": []}, []
    fetched = 0
    for f in feats:
        pr = f["properties"]
        d = json.loads(_get(f"{SERVICE}/query?" + urllib.parse.urlencode({"eventid": f["id"], "format": "geojson",
                                                                          "includesuperseded": "true"})))
        sm, later = as_of(((d.get("properties") or {}).get("products") or {}).get("shakemap") or [], read_ms)
        if later or int(pr.get("updated") or 0) > read_ms:
            after.append({"id": f["id"], "shakemap_updated_after": later,
                          "event_updated_after": int(pr.get("updated") or 0) > read_ms})
        if sm is None:
            aside["no_shakemap_at_the_read"].append(f["id"])
            continue
        lon, lat = f["geometry"]["coordinates"][:2]
        when = dt.datetime.fromtimestamp(pr["time"] / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        e = {"id": f["id"], "time": when, "mag": pr["mag"], "place": pr.get("place"), "lat": lat, "lon": lon,
             "grid": None}
        ext = extent(sm)
        if ext is None or borderline(ext) or any(near(ext, la, lo) for la, lo in points.values()):
            try:
                e["grid"] = grid_of(sm)
            except LookupError:
                aside["no_mmi_grid"].append(f["id"])
                continue
            fetched += 1
            ext = grid_extent(e["grid"])
        if not reaches(ext):
            aside["not_reaching_texas"].append(f["id"])
            continue
        kept.append(e)
    print(f"ComCat: {len(feats)} events of M{MIN_MAG:.0f} or more since {SINCE} with a ShakeMap; {len(kept)} "
          "reach Texas "
          f"as of the store's read ({at}), {fetched} grids read; set aside: "
          + ", ".join(f"{k} {len(v)}" for k, v in aside.items()) + f"; after the read: {len(after)}")
    results = []
    for name, p in ps.items():
        la, lo = points[name]
        got, read = phrases(la, lo, len(kept), kept)
        r = qa.compare(name, "shaking", p["lines"].get("shaking"), got, silent=not got)
        r["read"] = read
        results.append(r)
    if results:
        results[0]["events"] = {"asked": len(feats), "kept": len(kept), "set_aside": aside, "after_read": after,
                                "read_at": at}
    return qa.report(results, a.out)


def self_test(quiet: bool = False) -> int:
    ok = []
    g = {"x0": Fraction(-100), "y0": Fraction(30), "dx": Fraction(1, 2), "dy": Fraction(1, 2), "nx": 3, "ny": 3,
         "t": [10, 20, 30, 40, 50, 60, 70, 80, 90]}
    flat = {"x0": Fraction(-104.11666666666667), "y0": Fraction(30.583333333333332), "dx": Fraction(1, 60),
            "dy": Fraction(1, 60), "nx": 2, "ny": 2, "t": [35, 35, 35, 35]}
    ok.append(mmi(flat, 30.59, -104.11) == 3.5)
    ok.append(mmi(g, 30.25, -99.75) == (10 + 20 + 40 + 50) / 40 and mmi(g, 31.0, -99.0) == 9.0
              and mmi(g, 29.9, -99.5) is None)
    p = [{"source": "us", "code": "a", "preferredWeight": 10, "updateTime": 100, "status": "UPDATE"},
         {"source": "us", "code": "a", "preferredWeight": 10, "updateTime": 300, "status": "UPDATE"},
         {"source": "atlas", "code": "b", "preferredWeight": 20, "updateTime": 150, "status": "UPDATE"},
         {"source": "atlas", "code": "b", "preferredWeight": 1, "updateTime": 180, "status": "DELETE"}]
    sm, later = as_of(p, 200)
    ok.append(sm is not None and sm["updateTime"] == 100 and later)
    sm, later = as_of(p, 160)
    ok.append(sm is not None and sm["code"] == "b" and later)
    ok.append(as_of(p, 50) == (None, True))
    xml = ('<grid_specification lon_min="-100.0" lat_min="30.0" lon_max="-99.95" lat_max="30.05" nlon="7" nlat="7"/>'
           '<grid_field index="1" name="LON"/><grid_field index="2" name="LAT"/><grid_field index="3" name="MMI"/>'
           "<grid_data>" + "\n".join(f"{-100.0 + i * 0.05 / 6:.5f} {30.05 - j * 0.05 / 6:.5f} {3.0 + j / 10:.2f}"
                                     for j in range(7) for i in range(7)) + "</grid_data>")
    t = from_grid_xml(xml)
    ok.append(t["nx"] == 4 and t["ny"] == 4 and abs(t["dx"] - 1 / 60) < 1e-9 and t["t"][:4] == [36, 36, 36, 36]
              and t["t"][-4:] == [30, 30, 30, 30])
    axes = {"x": {"start": -100.0, "stop": -99.0, "num": 3}, "y": {"start": 30.0, "stop": 31.0, "num": 2}}
    cov = {"type": "Coverage", "domain": {"domainType": "Grid", "axes": axes},
           "ranges": {"MMI": {"axisNames": ["y", "x"], "shape": [2, 3], "values": [3.04, 3.05, 3.06, 4.0, 4.44, 4.46]}}}
    c = from_coverage(cov)
    ok.append(c["t"] == [30, 30, 31, 40, 44, 45] and c["dx"] == 0.5 and c["dy"] == 1.0)
    ok.append(roman(4.86) == "MMI V (moderate, 4.9)" and roman(4.44) == "MMI IV (light, 4.4)")
    ok.append(named({"mag": 5.24, "time": "2023-11-08T09:00:00Z", "place": "Coalson Draw, Texas"})
              == "the M5.2 of 2023-11-08 at Coalson Draw, Texas"
              and named({"mag": 4.0, "time": "2020-03-26T00:00:00Z", "place": "17 km NNE of Hermleigh, Texas"})
              == "the M4.0 of 2020-03-26 17 km NNE of Hermleigh, Texas")
    ok.append(reaches((-107.0, 30.0, -106.7, 31.0)) is False and reaches((-107.0, 30.0, -106.6, 31.0))
              and borderline((-107.0, 30.0, -106.7, 31.0)))
    if not quiet:
        print(f"self-test: {sum(ok)} of {len(ok)} pass")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        raise SystemExit(self_test())
    raise SystemExit(main())

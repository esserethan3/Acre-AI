"""A tract and what surrounds it, measured from the tract's own line and handed back as plain figures: what the property
report (platform/portal/propertyreport.py) puts into words.

    import propertyline, tractfacts
    t = propertyline.tract(rec)                             # its outline, or a circle of its acres
    tractfacts.areas(t, "school_districts", key="NAME")     # which areas of a map lie over it, and over how much of it
    tractfacts.areas(t, "cities", 25, key="NAME")           # and which lie within 25 miles of its line
    tractfacts.lines(t, "highways", 25, lambda p: p["HWY"]) # {highway: metres}
    tractfacts.places(t, "structures", 25, "hospital")      # [(metres, the place's properties)]
    tractfacts.wells(t, "Burnet")                           # what drillers reported on it and by distance from it
    tractfacts.neighbours(t, rows)                          # the parcels around it, by size

WHY A MODULE OF ITS OWN. The site lines say one thing each, in one sentence, most of them at the tract's centroid. A
report needs the same facts as figures that it can put into a table, over the whole tract: "two school districts, 72
and 28 percent" where a line names the one at the centroid. Of 2,020 tracts of 500 acres and more, 141 have land inside
a water certificate that their centroid lies outside of (2026-12-30).

THE LINE is propertyline's: the outline where one is held, else a circle of the acres, else the bare point. Whoever
tells a figure says which. Distances are straight lines. Nothing is stamped, no score reads this, and no owner's, no
driller's and no operator's name is read.
"""
from __future__ import annotations

import functools
import json
import math
import os
import statistics
import sys
from typing import Any, Callable, Iterable, NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path += [p for p in (HERE, ROOT) if p not in sys.path]
import landoverlay                                                         # noqa: E402
import pointgrid                                                           # noqa: E402
import propertyline                                                        # noqa: E402
import sdrwell                                                             # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402
from propertyline import FACILITIES, SQM_PER_ACRE, Held                    # noqa: E402

BANDS = (0.0, 0.5, 1.0, 2.0)                               # miles: the well table's rows
SIZES = (1, 2, 5, 10, 50, 200)                             # acres: where one class of neighbours ends, the next begins
OUTLINED_ACRES = 40.0                                      # the statewide index holds the outline from here on
TOUCH_FT = 100.0                                           # so near its line a tract touches: a road can lie between
SAME_LAND = 0.5                                            # a parcel with more of itself than this on the tract is no
#                                                            neighbour: the same land under a second account


# ----------------------------------------------------------- areas of the map --

class Area(NamedTuple):
    share: float                                           # of the tract, 0 to 1
    m: float                                               # metres from the tract's line, 0 where it reaches the tract
    p: dict                                                # what the layer says of it


@functools.lru_cache(maxsize=1)
def _ov() -> landoverlay.Overlays:
    return landoverlay.Overlays()


def _reach(t: dict, far_m: float) -> tuple[float, float, float, float]:
    """The box round the tract, widened by the distance, in degrees: west, south, east, north."""
    kx, ky = pointgrid.local_m_per_deg(t["lat"])
    x0, y0, x1, y1 = t["shape"].bounds
    far = far_m + 1.0                                      # (a bare point has no width)
    return (t["lon"] + (x0 - far) / kx, t["lat"] + (y0 - far) / ky,
            t["lon"] + (x1 + far) / kx, t["lat"] + (y1 + far) / ky)


def _local(g, t: dict, box=None):
    """A drawing in degrees as the tract's own metres (propertyline.tract), cut to the box where one is given."""
    import shapely
    kx, ky = pointgrid.local_m_per_deg(t["lat"])
    if box is not None:
        g = shapely.clip_by_rect(g, *box)
    return shapely.transform(g, lambda a: (a - (t["lon"], t["lat"])) * (kx, ky))


class _Feature:
    """A feature of a layer as a key: the same one again is the same key. (It is a dict, and holds long lists.)"""
    __slots__ = ("f",)

    def __init__(self, f: dict):
        self.f = f

    def __hash__(self) -> int:
        return id(self.f)

    def __eq__(self, other) -> bool:
        return isinstance(other, _Feature) and other.f is self.f


@functools.lru_cache(maxsize=4096)
def _boxes(key: _Feature):
    """The box of each of the feature's polygons in degrees, a row each: west, south, east, north."""
    import numpy
    out = numpy.full((len(key.f["geometry"]["rings"]), 4), numpy.nan)         # (one of no four points meets no box)
    for i, rings in enumerate(key.f["geometry"]["rings"]):
        if rings and len(rings[0][0]) > 3:
            xs, ys = numpy.asarray(rings[0][0]), numpy.asarray(rings[0][1])
            out[i] = xs.min(), ys.min(), xs.max(), ys.max()
    return out


@functools.lru_cache(maxsize=1024)
def _drawn(key: _Feature, which: tuple[int, ...]):
    """These polygons of the feature as one drawing in degrees, mended where its rings cross each other. MENDED BEFORE
    IT IS CUT: cut first, a crossed drawing whose line meets the box's edge can come out as the whole box, and a town
    180 miles off lie over the tract (of 107 tracts asked 2,033 questions, five; 2026-12-30). A long boundary takes a
    tenth of a second and more to mend, so the drawings last asked for are kept: a tract's sections ask for the same
    ones."""
    import numpy
    import shapely
    polygons = []
    for i in which:
        rings = key.f["geometry"]["rings"][i]
        held = [numpy.column_stack([xs, ys]) for xs, ys in rings if len(xs) > 3]
        polygons.append(shapely.Polygon(held[0], held[1:]))
    drawn = shapely.multipolygons(polygons) if len(polygons) != 1 else polygons[0]
    return drawn if shapely.is_valid(drawn) else shapely.make_valid(drawn)


def areas(t: dict, layer: str, miles: float = 0.0, key: str | None = None) -> list[Area]:
    """The areas of one of data/overlays' layers that lie over the tract, the largest share first, then those within
    `miles` of its line, nearest first. `key`: areas that agree in this property are one thing drawn in pieces, told
    once with their shares added up."""
    import numpy
    import shapely
    box = _reach(t, miles * MILE_M)
    north = max(box[3] - t["lat"], t["lat"] - box[1])
    east = max(box[2] - t["lon"], t["lon"] - box[0])
    shape, size, out = t["shape"], t["shape"].area, []
    for f in _ov().near(t["lat"], t["lon"], layer, north, east, whole=False):
        # of a habitat along the whole coast only the polygons that come near are drawn (two seconds a report)
        b = _boxes(_Feature(f))
        near = numpy.flatnonzero((b[:, 0] <= box[2]) & (b[:, 2] >= box[0]) & (b[:, 1] <= box[3]) & (b[:, 3] >= box[1]))
        g = _local(_drawn(_Feature(f), tuple(near.tolist())), t, box) if len(near) else shapely.Polygon()
        if g.is_empty:
            continue
        g = propertyline._areas(g)
        m = float(shapely.distance(shape, g)) if not g.is_empty else math.inf
        if m > miles * MILE_M:
            continue
        share = (float(g.intersection(shape).area) / size if size else 1.0) if m <= 0 else 0.0
        out.append(Area(share, m, f.get("properties") or {}))
    if key:
        one: dict[Any, Area] = {}
        for a in out:
            was = one.get(a.p.get(key))
            # (pieces that lie over each other hold no more of the tract than all of it)
            one[a.p.get(key)] = a if was is None else Area(min(1.0, was.share + a.share), min(was.m, a.m), was.p)
        out = list(one.values())
    return sorted(out, key=lambda a: (a.m, -a.share))


def counties(t: dict, miles: float = 0.0) -> list[str]:
    """The counties that come within `miles` of the tract's farthest corner, its own first."""
    import county_shapes
    far = t["reach_m"] + miles * MILE_M
    near = ((m, c) for c in county_shapes.shapes() if (m := county_shapes.distance_m(c, t["lon"], t["lat"])) is not None
            and m <= far)
    return [c for _m, c in sorted(near)]


@functools.lru_cache(maxsize=512)
def whole_county(layer: str, county: str, key: str = "NAME") -> frozenset:
    """The names whose area holds the whole of a county, asked at a net of points in it. A map that draws by whole
    counties says who works in the county and not whose land a tract is: 71 of the 141 electric territories are such."""
    import county_shapes
    c = county_shapes.shapes().get(county)
    if c is None:
        return frozenset()
    k = 9
    net = [(c.miny + (i + 0.5) / k * (c.maxy - c.miny), c.minx + (j + 0.5) / k * (c.maxx - c.minx))
           for i in range(k) for j in range(k)]
    inside = [(lat, lon) for lat, lon in net if county_shapes.contains(county, lon, lat)]
    held: dict[Any, int] = {}
    for lat, lon in inside:
        for name in {p.get(key) for p in _ov().hits(lat, lon, layer)}:
            held[name] = held.get(name, 0) + 1
    return frozenset(name for name, n in held.items() if n >= 0.95 * len(inside))


# ----------------------------------------------------- lines and points of it --

@functools.lru_cache(maxsize=None)
def _file(name: str) -> tuple:
    """A layer of data/facilities: its shapes in degrees, their boxes and the properties of each. Empty without it."""
    import shapely
    path = os.path.join(FACILITIES, name + ".geojson")
    if not os.path.exists(path):
        return [], None, []
    with open(path, encoding="utf-8") as fh:
        held = [f for f in json.load(fh).get("features") or [] if (f.get("geometry") or {}).get("coordinates")]
    shapes = [shapely.geometry.shape(f["geometry"]) for f in held]
    return shapes, shapely.bounds(shapes) if shapes else None, [f.get("properties") or {} for f in held]


def lines(t: dict, name: str, miles: float, call: Callable[[dict], Any]) -> dict[Any, float]:
    """{what `call` makes of a line's properties: metres from the tract's line to the nearest so called}, the nearest
    first. A line that `call` answers with None is left out."""
    import shapely
    shapes, boxes, rows = _file(name)
    if boxes is None:
        return {}
    w, s, e, n = box = _reach(t, miles * MILE_M)
    found: dict[Any, float] = {}
    for i in ((boxes[:, 0] <= e) & (boxes[:, 2] >= w) & (boxes[:, 1] <= n) & (boxes[:, 3] >= s)).nonzero()[0]:
        called = call(rows[int(i)])
        if called is None:
            continue
        g = _local(shapes[int(i)], t, box)
        m = float(shapely.distance(t["shape"], g)) if not g.is_empty else math.inf
        if m <= miles * MILE_M and m < found.get(called, math.inf):
            found[called] = m
    return dict(sorted(found.items(), key=lambda x: x[1]))


@functools.lru_cache(maxsize=None)
def _spots(name: str, kind: str | None) -> Held | None:
    """The points of a layer of data/facilities, or those of one KIND; a row at 0, 0 has no place."""
    import numpy as np
    path = os.path.join(FACILITIES, name + ".geojson")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        held = [(f["geometry"]["coordinates"], f.get("properties") or {}) for f in json.load(fh).get("features") or []
                if (f.get("geometry") or {}).get("type") == "Point"]
    held = [(c, p) for c, p in held if c[0] and c[1] and (kind is None or p.get("KIND") == kind)]
    return Held(np.array([c[1] for c, _p in held], dtype=float), np.array([c[0] for c, _p in held], dtype=float),
                [p for _c, p in held].__getitem__)


def places(t: dict, name: str, miles: float, kind: str | None = None) -> list[tuple[float, dict]]:
    """[(metres from the tract's line, 0 on it; the place's properties)] of a layer's points within reach, nearest
    first."""
    held = _spots(name, kind)
    return propertyline._points(t, held, miles * MILE_M) if held is not None else []


def traffic(t: dict, miles: float = 10.0) -> list[dict]:
    """TxDOT's yearly counts: the nearest counting spot of each road, nearest first, with what it counted in its last
    year and 5, 10 and 19 years before (None where it was not counted)."""
    one: dict[str, dict] = {}
    for m, p in places(t, "aadt", miles):
        road = str(p.get("ROAD") or "").strip()
        if road and road not in one and p.get("AADT"):
            one[road] = {"road": road, "m": m, "year": p.get("YEAR"), "now": p.get("AADT"), "before": {
                back: p.get(f"AADT{back}") for back in (5, 10, 19)}}
    return list(one.values())


# ------------------------------------------------------- what drillers reported --

class Spread(NamedTuple):
    """How a figure spreads over a number of wells: the lowest, a quarter under, half under, three quarters under and
    the highest."""
    n: int
    low: float
    q1: float
    half: float
    q3: float
    high: float


def spread(values: Iterable[float]) -> Spread | None:
    v = sorted(values)
    if not v:
        return None
    q1, half, q3 = statistics.quantiles(v, n=4) if len(v) > 1 else (v[0], v[0], v[0])
    return Spread(len(v), v[0], max(q1, v[0]), statistics.median(v), min(q3, v[-1]), v[-1])


def _depth(rec: dict) -> float | None:
    """The bottom of the hole, in feet."""
    return max((b["bottom_ft"] for b in rec.get("borehole") or [] if b.get("bottom_ft")), default=None)


def _yield(rec: dict) -> float | None:
    """The most gallons a minute that one of the report's tests gives; the middle of a test's range. 0.0 where every
    test on it is filed as zero, None without a test."""
    found = [x["gpm"] if x.get("gpm") is not None else (x["gpm_low"] + x["gpm_high"]) / 2 for x in rec.get("tests")
             or []
             if x.get("gpm") is not None or (x.get("gpm_low") is not None and x.get("gpm_high") is not None)]
    return max(found, default=None)


def _water(rec: dict) -> float | None:
    """How deep the water stood, in feet: the latest measurement on the report."""
    held = [(str(x.get("date") or ""), x["ft"]) for x in rec.get("levels") or [] if (x.get("ft") or 0) > 0]
    return max(held)[1] if held else None


def wells(t: dict, county: str | None) -> dict | None:
    """What the drillers' reports held here (Texas Water Development Board) say of the wells on the tract and around it:

      {"read": the day the State's file was taken,
       "bands": [{"miles": 0.0 on the tract | 0.5 | 1.0 | 2.0 of its line, "reports": wells reported within,
                  "tested": those whose test gave water, "dry": those whose tests are all filed as zero,
                  "depth_ft", "gpm", "water_ft": the Spread of the tested ones, the last of those that tell a level}],
       "middle": the tested well nearest the centroid that tells its depth: {"tracking", "m", "depth_ft", "gpm"}}

    Only a well whose test gave water speaks of water: drillers also report monitoring wells and soil borings, which
    stand in the first water there is (24,875 reports in Dallas County, 368 of them with a test).

    Each band holds the ones inside it. County lines are not looked at: a well across one counts. None without a store
    or without a report in reach."""
    far = BANDS[-1] * MILE_M
    found: dict[str, tuple[float, float, dict]] = {}
    for name in sdrwell._candidates(t["lat"], t["lon"], t["reach_m"] + far, county):
        points, _grid, held = sdrwell._shard(name)
        if isinstance(points, list) or not len(points):    # (a county without a report)
            continue
        near = propertyline._points(t, Held(points.lats, points.lons, points.__getitem__), far)
        told = held.many(str(r["tn"]) for _m, r in near)
        for m, r in near:
            tn = str(r["tn"])
            if tn not in found:
                found[tn] = (m, pointgrid.distance_m(t["lat"], t["lon"], r["lat"], r["lon"]), told.get(tn) or {})
    if not found:
        return None
    bands = []
    for miles in BANDS:
        mine = [rec for m, _c, rec in found.values() if m <= miles * MILE_M]
        gave = [(rec, _yield(rec)) for rec in mine]
        good = [(rec, g) for rec, g in gave if g]
        bands.append({"miles": miles, "reports": len(mine), "tested": len(good),
                      "dry": sum(1 for _rec, g in gave if g == 0.0),
                      "depth_ft": spread(d for d in (_depth(rec) for rec, _g in good) if d),
                      "gpm": spread(g for _rec, g in good),
                      "water_ft": spread(w for w in (_water(rec) for rec, _g in good) if w)})
    deep = [(c, tn, rec) for tn, (_m, c, rec) in found.items() if _depth(rec) and _yield(rec)]
    c, tn, rec = min(deep, key=lambda x: x[:2]) if deep else (None, None, {})
    return {"read": str(sdrwell.meta().get("retrieved") or sdrwell.meta().get("built") or "")[:10] or None,
            "bands": bands,
            "middle": {"tracking": tn, "m": c, "depth_ft": _depth(rec), "gpm": _yield(rec)} if deep else None}


# ---------------------------------------------------------- the parcels around --

def parcels(con, files: Iterable[str], t: dict, miles: float, apn: str | None) -> tuple[list[dict], bool]:
    """The parcels of the statewide index that can lie within `miles` of the tract, the tract itself (`apn`) not among
    them, as {"acres", "lat", "lon", "rings"}; and whether the index holds outlines. `files`: the index's file of each
    county that comes that near (build_index.py)."""
    kx, ky = pointgrid.local_m_per_deg(t["lat"])
    x0, y0, x1, y1 = t["shape"].bounds
    # a parcel reaches as far as three times the radius of the circle of its acres, or it is a ribbon
    wide = f'({miles * MILE_M} + case when "parcel.gross_acres" >= {OUTLINED_ACRES} ' \
           f'then 3 * sqrt("parcel.gross_acres" * {SQM_PER_ACRE} / pi()) else 0 end)'
    out, outlined = [], False
    for path in files:
        has = con.execute("select 1 from parquet_schema(?) where name = 'rings'", (path,)).fetchone() is not None
        outlined = outlined or has
        rows = con.execute(
            f'select apn, "parcel.gross_acres", "location.lat", "location.lon", {"rings" if has else "null"} '
            f'from read_parquet(?) where "parcel.gross_acres" > 0 '
            f'and ("location.lat" - ?) * {ky} between {y0} - {wide} and {y1} + {wide} '
            f'and ("location.lon" - ?) * {kx} between {x0} - {wide} and {x1} + {wide}',
            (path, t["lat"], t["lon"])).fetchall()
        out += [{"acres": float(a), "lat": float(la), "lon": float(lo), "rings": json.loads(g) if g else None}
                for n, a, la, lo, g in rows if apn is None or str(n) != str(apn)]
    return out, outlined


def neighbours(t: dict, rows: Iterable[dict], miles: tuple = (0.25, 1.0)) -> dict:
    """The parcels around the tract by size: {"bands": [{"miles", "n", "by_size": how many in each class of SIZES, the
    last without an upper end, "half_under": the acres that half of them stay under}], "touching": the acres of those
    with an outline that reach the tract's line, the largest first}.

    A parcel with an outline counts by how near its own line comes, one without by its middle. Land of the tract itself
    under a second account is none."""
    import shapely
    kx, ky = pointgrid.local_m_per_deg(t["lat"])
    held, touching = [], []
    for r in rows:
        g = propertyline.outline([r["rings"]], t["lat"], t["lon"]) if r.get("rings") else None
        if g is None:
            m = float(shapely.distance(t["shape"], shapely.Point((r["lon"] - t["lon"]) * kx,
                                                                 (r["lat"] - t["lat"]) * ky)))
            if m <= 0:
                continue
        else:
            m = float(shapely.distance(t["shape"], g))
            if m <= 0 and g.intersection(t["shape"]).area > SAME_LAND * g.area:
                continue
            if m <= TOUCH_FT / propertyline.FT_PER_M:
                touching.append(r["acres"])
        held.append((m, r["acres"]))
    bands = []
    for far in miles:
        mine = sorted(a for m, a in held if m <= far * MILE_M)
        edges = (0.0, *SIZES, math.inf)
        bands.append({"miles": far, "n": len(mine), "half_under": statistics.median(mine) if mine else None,
                      "by_size": [sum(1 for a in mine if lo <= a < hi) for lo, hi in zip(edges, edges[1:])]})
    return {"bands": bands, "touching": sorted(touching, reverse=True)}

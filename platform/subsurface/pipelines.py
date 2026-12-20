"""Pipelines round a scene (brief sections 18, 20 and 21): the Railroad Commission's pipeline layer, read for one area
and kept, drawn on the ground in the scene's own frame, with the nearest line of each commodity to the property.

    python3 platform/subsurface/pipelines.py --name martin-sec70 --lat 32.42992 --lon -101.890252 --miles 3

Asked for: each line's commodity, diameter, system type, status, whether it is interstate, the T-4 permit it is mapped
under and that permit's miles, the operator's P-5 number, the county's FIPS code and the object id, with the geometry.
Never asked for: the operator's name, its contact telephone, and the system's and subsystem's names, which name
companies and leases. A commodity, system type or status is kept only where every word of it is one this module knows
(WORDS); any other is kept as not shown, so no name can come through a field a filer typed. Every request is made
under robots.txt through the map-service reader's session (rrcgis.py, platform/bulk/robotsrule.py), one at a time
with the site's pause, as a read-only GET; a 403 or 407 stops the fetch and is never retried. Written to
data/subsurface/pipelines/<name>.json.gz with the service's address, the layer, the box and the date read.

What a line is: the Commission's map of a line it permits, as the layer carries it under a T-4 permit number, at map
scale. Its course is approximate: it is not a survey, and nothing here places a line in the field. The layer holds the
lines the Commission permits (natural gas, crude oil, highly volatile liquids and the like); water lines (fresh,
brackish or produced) are not on it, so a water transfer line is neither shown nor ruled out. A line near the property
is not capacity, access or a right to connect: capacity is contracted, a gathering system is often dedicated to
acreage, and a connection is a commercial agreement. A status is said as the layer gives it; a line whose status is
not stated is never counted as in service.
"""

from __future__ import annotations

import argparse
import collections
import datetime as _dt
import gzip
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(ROOT, "data", "subsurface", "pipelines")
VERSION = "subsurface-pipelines-1"
LAYER = 13
FIELDS = "OBJECTID,COMMODITY,DIAMETER,T4PERMIT,T4PERMIT_MILES,INTERSTATE,SYSTEM_TYPE,STATUS,COUNTY_FIPS,P5_NUM"
NOT_ASKED = ("OPERATOR", "CONTACT_PHONE_NUMBER", "SYSTEM_NAME", "SUBSYSTEM_NAME", "COMMODITY_DESCRIPTION")
MI_FT = 5280.0
MAX_MI = 6.0               # a box more than six miles each way from its centre is a bulk job (rrcgis.py says the same)
SAME_PLACE_FT = 2640.0     # an extract serves a scene whose origin lies within half a mile of the extract's centre
DRAW_TOLERANCE_FT = 10.0   # lines are thinned this far for drawing only; lengths and distances use the layer as held
# the words a commodity, a system type or a status may be made of; a value with any other word is not shown
WORDS = frozenset(
    """NATURAL GAS CRUDE OIL HIGHLY VOLATILE LIQUID LIQUIDS HVL CARBON DIOXIDE CO2 PRODUCT PRODUCTS REFINED PETROLEUM
    HYDROGEN SULFIDE NITROGEN ETHANE PROPANE BUTANE NGL NGLS LPG CONDENSATE RESIDUE GATHERING TRANSMISSION
    DISTRIBUTION PRODUCTION INTRASTATE INTERSTATE REGULATED NON IN SERVICE ABANDONED IDLE INACTIVE PROPOSED UNDER
    CONSTRUCTION ACTIVE REMOVED OTHER AND OR""".split()
)
IS_NOT = ("the Commission's map of the lines it permits, at map scale: not a survey, and nothing here places a line in "
          "the field. Water lines (fresh, brackish or produced) are not on the layer, so none is shown and none is "
          "ruled out. A line near the property is not capacity, access or a right to connect: capacity is "
          "contracted, a gathering system is often dedicated to acreage, and a connection is a commercial agreement")

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(HERE))
    from subsurface import geodesy, rrcgis as RG  # noqa: E402
else:
    from . import geodesy, rrcgis as RG


# ---------------------------------------------------------------------------------------------- reading the layer ---

def worded(v) -> tuple[str | None, bool]:
    """A commodity, system type or status as the layer gives it, trimmed, where every word of it is in WORDS: (value,
    True). Empty: (None, True). Any other word: (None, False), the value not shown."""
    s = re.sub(r"\s+", " ", str(v or "")).strip()
    if not s:
        return None, True
    words = re.findall(r"[A-Za-z0-9]+", s)
    if words and all(w.upper() in WORDS for w in words) and not re.search(r"[^A-Za-z0-9 /&(),.\-]", s):
        return s, True
    return None, False


def _pos(v) -> float | None:
    """A measure the layer gives, or None where it gives none or nought: never a nought for a missing figure."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) and f > 0 else None


def _digits(v, most: int, pad: int = 0) -> str | None:
    s = str(v or "").strip()
    if not re.fullmatch(r"\d{1,%d}" % most, s):
        return None
    return s.zfill(pad) if pad else s


def clean(f: dict) -> dict | None:
    """One feature of the layer as kept: the asked-for fields checked, the paths as [lon, lat] to six places."""
    a, g = f.get("attributes") or {}, f.get("geometry") or {}
    paths = [[[round(float(x), 6), round(float(y), 6)] for x, y in p] for p in g.get("paths") or [] if len(p) >= 2]
    if not paths:
        return None
    out: dict = {"oid": a.get("OBJECTID")}
    hidden = []
    for key, src in (("commodity", "COMMODITY"), ("system_type", "SYSTEM_TYPE"), ("status", "STATUS")):
        v, ok = worded(a.get(src))
        out[key] = v
        if not ok:
            hidden.append(key)
    it = str(a.get("INTERSTATE") or "").strip().upper()
    out["interstate"] = True if it in ("YES", "Y") else False if it in ("NO", "N") else None
    out["diameter_in"] = _pos(a.get("DIAMETER"))
    out["t4"] = _digits(a.get("T4PERMIT"), 6)
    out["t4_miles"] = _pos(a.get("T4PERMIT_MILES"))
    out["p5"] = _digits(a.get("P5_NUM"), 6, pad=6)
    out["county_fips"] = _digits(a.get("COUNTY_FIPS"), 3, pad=3)
    if hidden:
        out["not_shown"] = hidden
    out["paths"] = paths
    return out


def status_class(status: str | None) -> str:
    """'in service', 'abandoned', 'other' (idle, removed, proposed and the like, as the layer says) or 'not stated'."""
    s = (status or "").upper()
    if not s:
        return "not stated"
    if "ABANDON" in s:
        return "abandoned"
    if s.replace(" ", "") == "INSERVICE":
        return "in service"
    return "other"


def build(name: str, lat: float, lon: float, miles: float) -> dict:
    if not re.fullmatch(r"[a-z0-9][a-z0-9\-]*", name):
        raise ValueError("a name is lower-case letters, digits and hyphens")
    if not 0 < miles <= MAX_MI:
        raise ValueError(f"miles is more than nought and at most {MAX_MI:g}: a larger area is a bulk job")
    s, rb = RG._session()
    bb = RG.box(lat, lon, miles)
    feats = RG.query(s, rb, LAYER, FIELDS, bb)
    lines = [c for c in (clean(f) for f in feats) if c]
    lines.sort(key=lambda r: (r["oid"] is None, r["oid"] or 0))
    now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    by = collections.Counter(status_class(r["status"]) for r in lines)
    meta = {
        "version": VERSION, "name": name, "read": now,
        "source": "Railroad Commission of Texas, public map service (RRC_Public_Viewer_Srvs), layer 13, Pipelines",
        "url": f"{RG.BASE}/{LAYER}", "fields": FIELDS, "not_asked": list(NOT_ASKED),
        "box_wgs84": [round(v, 7) for v in bb], "center": [lon, lat], "miles": miles,
        "words_rule": "a commodity, system type or status is kept only where every word of it is a known word; "
                      "any other is kept as not shown",
        "counts": {"features": len(feats), "lines": len(lines), "paths": sum(len(r["paths"]) for r in lines),
                   "vertices": sum(len(p) for r in lines for p in r["paths"]),
                   "not_shown": sum(1 for r in lines if r.get("not_shown")), "status": dict(sorted(by.items()))},
        "is_not": IS_NOT,
    }
    return {"meta": meta, "lines": lines}


def write(obj: dict, name: str) -> str:
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{name}.json.gz")
    raw = json.dumps(obj, separators=(",", ":")).encode()
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
            gz.write(raw)
    os.replace(tmp, path)
    return path


# ------------------------------------------------------------------------------------------------------- reading ---

_CACHE: dict = {}


def load_all() -> list[dict]:
    """Every extract held, newest read first; read once a process."""
    if "all" in _CACHE:
        return _CACHE["all"]
    out = []
    if os.path.isdir(OUT_DIR):
        for fn in sorted(os.listdir(OUT_DIR)):
            if fn.endswith(".json.gz"):
                with gzip.open(os.path.join(OUT_DIR, fn), "rt", encoding="utf-8") as fh:
                    out.append(json.load(fh))
    out.sort(key=lambda d: d["meta"].get("read") or "", reverse=True)
    _CACHE["all"] = out
    return out


def for_place(lat0: float, lon0: float) -> tuple[dict | None, float]:
    """The newest extract centred within half a mile of (lat0, lon0), and how far round that point it reaches every
    way (its box's half-width less the offset of its centre), in miles; (None, 0) where none is held."""
    fr = geodesy.Frame(lat0, lon0)
    for ex in load_all():
        c = ex["meta"].get("center")
        if not isinstance(c, list) or len(c) != 2:
            continue
        x, y = fr.to_local(float(c[0]), float(c[1]))
        if math.hypot(x, y) <= SAME_PLACE_FT:
            reach = float(ex["meta"].get("miles") or 0) - max(abs(x), abs(y)) / MI_FT
            return ex, max(0.0, math.floor(reach * 10) / 10)
    return None, 0.0


def _pieces(g) -> list:
    if g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g]
    if hasattr(g, "geoms"):
        out = []
        for x in g.geoms:
            out += _pieces(x)
        return out
    return []


def _bearing(x: float, y: float) -> str:
    a = math.degrees(math.atan2(x, y)) % 360.0
    return ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((a + 22.5) // 45) % 8]


def _property(sc: dict):
    from shapely.geometry import Polygon

    rings = [b.get("rings") for b in sc.get("boundaries") or [] if b.get("kind") == "survey"]
    polys = [Polygon(r) for r in (rings[0] if rings else None) or [] if len(r) >= 3]
    polys = [p if p.is_valid else p.buffer(0) for p in polys]
    if not polys:
        return None
    prop = polys[0]
    for p in polys[1:]:
        prop = prop.union(p)
    return prop if prop.area > 0 else None


def lines_in(ex: dict, frame, within_mi: float, prop=None) -> list[dict]:
    """The extract's lines that reach the square of within_mi round the frame's origin, each with its length inside
    the square, its distance from the property's drawing (or from the origin, where no drawing is held), whether it
    crosses the property and its length on it, and its course inside the square in the frame's feet, thinned for
    drawing."""
    from shapely.geometry import LineString, MultiLineString, Point, box
    from shapely.ops import nearest_points

    half = within_mi * MI_FT
    square = box(-half, -half, half, half)
    target = prop if prop is not None else Point(0.0, 0.0)
    out = []
    for r in ex["lines"]:
        parts = [[frame.to_local(x, y) for x, y in p] for p in r["paths"]]
        ml = MultiLineString(parts)
        inside = ml.intersection(square)
        if inside.is_empty:
            continue
        near = nearest_points(ml, target)[0]
        crosses = prop is not None and ml.intersects(prop)
        draw = []
        for pc in _pieces(inside):
            thin = LineString(pc.coords).simplify(DRAW_TOLERANCE_FT)
            draw.append([[round(x), round(y)] for x, y in thin.coords])
        out.append({
            "oid": r["oid"], "commodity": r["commodity"], "system_type": r["system_type"], "status": r["status"],
            "status_class": status_class(r["status"]), "interstate": r["interstate"],
            "diameter_in": r["diameter_in"], "t4": r["t4"], "t4_miles": r["t4_miles"], "p5": r["p5"],
            "not_shown": r.get("not_shown") or [],
            "length_ft": round(inside.length), "to_property_ft": round(ml.distance(target)),
            "nearest_bearing": _bearing(near.x, near.y), "crosses_property": bool(crosses),
            "on_property_ft": round(ml.intersection(prop).length) if crosses and prop is not None else 0, "draw": draw,
        })
    out.sort(key=lambda d: (d["to_property_ft"], d["oid"] or 0))
    return out


def summary(rows: list[dict], measured_from: str) -> dict:
    """Counts and miles by commodity, status and system type; the nearest line in service of each commodity; the lines
    that cross the property; and the operators' P-5 numbers by miles."""
    by_c: dict = {}
    for r in rows:
        k = r["commodity"] or "not shown or not stated"
        d = by_c.setdefault(k, {"lines": 0, "miles": 0.0, "in_service": 0, "abandoned": 0, "other": 0,
                                "not_stated": 0})
        d["lines"] += 1
        d["miles"] += r["length_ft"] / MI_FT
        d[r["status_class"].replace(" ", "_")] += 1
    for d in by_c.values():
        d["miles"] = round(d["miles"], 2)
    sys_t = collections.Counter(r["system_type"] or "not shown or not stated" for r in rows)
    nearest = {}
    for r in rows:      # rows are nearest first
        if r["status_class"] == "in service" and r["commodity"] and r["commodity"] not in nearest:
            nearest[r["commodity"]] = {k: r[k] for k in ("oid", "to_property_ft", "nearest_bearing", "diameter_in",
                                                        "system_type", "interstate", "t4", "p5")}
    cross = [{k: r[k] for k in ("oid", "commodity", "status", "status_class", "system_type", "diameter_in",
                                "on_property_ft", "t4", "p5")} for r in rows if r["crosses_property"]]
    ops: dict = {}
    for r in rows:
        if r["p5"]:
            o = ops.setdefault(r["p5"], {"p5": r["p5"], "lines": 0, "miles": 0.0})
            o["lines"] += 1
            o["miles"] += r["length_ft"] / MI_FT
    operators = sorted(({**o, "miles": round(o["miles"], 2)} for o in ops.values()),
                       key=lambda o: (-o["miles"], o["p5"]))
    return {
        "lines": len(rows), "miles": round(sum(r["length_ft"] for r in rows) / MI_FT, 2),
        "in_service": sum(1 for r in rows if r["status_class"] == "in service"),
        "by_commodity": dict(sorted(by_c.items(), key=lambda kv: -kv[1]["miles"])),
        "by_system_type": dict(sys_t.most_common()), "interstate": sum(1 for r in rows if r["interstate"]),
        "nearest_in_service": nearest, "measured_from": measured_from, "crossing": cross,
        "operators": operators, "not_shown": sum(1 for r in rows if r["not_shown"]),
    }


def _in_index(no: str) -> bool | None:
    """Whether the operator index holds a number (it is built from wells and leases, so a line's operator may run
    none); None where the index is not held here."""
    try:
        from . import operators as OP
    except ImportError:
        from subsurface import operators as OP  # type: ignore[no-redef]
    try:
        OP.profile(no)
        return True
    except LookupError:
        return False
    except Exception:  # noqa: BLE001
        return None


def for_scene(sc: dict, within_mi: float | None = None) -> dict:
    """The Commission's pipelines within within_mi round a scene's origin (at most as far as the extract reaches),
    each drawn in the scene's frame, with the summary and what the layer is not."""
    fr = sc["frame"]
    lat0, lon0 = round(float(fr["lat0"]), 6), round(float(fr["lon0"]), 6)
    ex, reach = for_place(lat0, lon0)
    if ex is None or reach <= 0:
        return {"held": False, "why": "no pipeline extract is held for this place (python3 "
                "platform/subsurface/pipelines.py --name … --lat … --lon … --miles …)", "lines": [],
                "is_not": IS_NOT}
    w = reach if within_mi is None else min(float(within_mi), reach)
    frame = geodesy.Frame(lat0, lon0)
    prop = _property(sc)
    rows = lines_in(ex, frame, w, prop)
    m = ex["meta"]
    s = summary(rows, "the property's drawing" if prop is not None else "the property's centre")
    for o in s["operators"]:     # whether the operator index (wells and leases) holds the number too
        o["in_index"] = _in_index(o["p5"])
    return {
        "held": True, "within_mi": w, "asked_mi": within_mi, "reach_mi": reach, "read": (m.get("read") or "")[:10],
        "summary": s,
        "lines": rows, "source": f"{m['source']}, read {(m.get('read') or '')[:10]}", "url": m.get("url"),
        "not_asked": m.get("not_asked"), "is_not": IS_NOT,
    }


_FRAME: dict = {}


def frame_lines(sc: dict) -> dict | None:
    """For the screener: the read's lines in service, as held (not thinned), in the scene's frame, by commodity, with
    the read's box in the frame and nearest-line indexes; None where no read is held for the scene's origin."""
    from shapely import STRtree
    from shapely.geometry import MultiLineString

    fr = sc["frame"]
    lat0, lon0 = round(float(fr["lat0"]), 6), round(float(fr["lon0"]), 6)
    key = (lat0, lon0)
    if key in _FRAME:
        return _FRAME[key]
    ex, reach = for_place(lat0, lon0)
    if ex is None or reach <= 0:
        return None
    frame = geodesy.Frame(lat0, lon0)
    x0, y0, x1, y1 = ex["meta"]["box_wgs84"]
    corners = [frame.to_local(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    box_ft = (max(corners[0][0], corners[3][0]), max(corners[0][1], corners[1][1]),
              min(corners[1][0], corners[2][0]), min(corners[2][1], corners[3][1]))
    by: dict = {}
    for r in ex["lines"]:
        if status_class(r["status"]) != "in service" or not r["commodity"]:
            continue
        g = MultiLineString([[frame.to_local(x, y) for x, y in p] for p in r["paths"]])
        by.setdefault(r["commodity"], []).append(g)
    every = [g for gs in by.values() for g in gs]
    trees = {c: (STRtree(gs), gs) for c, gs in by.items()}
    trees["*"] = (STRtree(every), every)
    out = {"read": (ex["meta"].get("read") or "")[:10], "box_ft": box_ft, "trees": trees,
           "commodities": sorted(by)}
    _FRAME[key] = out
    return out


def nearest_ft(pl: dict, x: float, y: float, commodity: str | None = None) -> tuple[float | None, float]:
    """Feet from a point of the scene's frame to the nearest line in service (of a commodity, or of any), and the room
    from the point to the read's edge: a distance past the room may have a nearer line beyond the read. (None, room)
    where the read holds no such line; (None, 0) for a point outside the read."""
    from shapely.geometry import Point

    bx0, by0, bx1, by1 = pl["box_ft"]
    room = min(x - bx0, bx1 - x, y - by0, by1 - y)
    if room <= 0:
        return None, 0.0
    tree, gs = pl["trees"].get(commodity or "*", (None, []))
    if tree is None or not gs:
        return None, room
    p = Point(x, y)
    i = tree.nearest(p)
    return (None if i is None else float(gs[int(i)].distance(p))), room


def near_point(lat: float, lon: float) -> dict | None:
    """The nearest line in service of each commodity to a point, in miles, from an extract whose box holds the point
    with room round it; None where no extract reaches it. For a saved supply's alert, said beside it, never scored."""
    from shapely.geometry import MultiLineString, Point

    for ex in load_all():
        x0, y0, x1, y1 = ex["meta"]["box_wgs84"]
        if not (x0 < lon < x1 and y0 < lat < y1):
            continue
        frame = geodesy.Frame(lat, lon)
        room = min(frame.to_local(x0, lat)[0] * -1, frame.to_local(x1, lat)[0],
                   frame.to_local(lon, y0)[1] * -1, frame.to_local(lon, y1)[1])
        best: dict = {}
        for r in ex["lines"]:
            if status_class(r["status"]) != "in service" or not r["commodity"]:
                continue
            d = MultiLineString([[frame.to_local(x, y) for x, y in p] for p in r["paths"]]).distance(Point(0, 0))
            if d < best.get(r["commodity"], (math.inf,))[0]:
                best[r["commodity"]] = (d, r["diameter_in"], r["system_type"])
        return {"read": (ex["meta"].get("read") or "")[:10], "room_mi": round(room / MI_FT, 1),
                "nearest": {c: {"miles": round(d / MI_FT, 2), "diameter_in": di, "system_type": st,
                                "beyond_room": d > room}
                            for c, (d, di, st) in sorted(best.items(), key=lambda kv: kv[1][0])}}
    return None


CSV_COLS = ("objectid", "commodity", "system_type", "status", "interstate", "diameter_in", "t4_permit",
            "t4_permit_miles", "p5", "length_ft_in_square", "to_property_ft", "crosses_property", "on_property_ft")


def csv_text(d: dict) -> str:
    import csv
    import io

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLS)
    for r in d.get("lines") or []:
        it = "" if r["interstate"] is None else ("yes" if r["interstate"] else "no")
        w.writerow([r["oid"], r["commodity"] or "", r["system_type"] or "", r["status"] or "", it,
                    "" if r["diameter_in"] is None else r["diameter_in"], r["t4"] or "",
                    "" if r["t4_miles"] is None else r["t4_miles"], r["p5"] or "", r["length_ft"],
                    r["to_property_ft"], "yes" if r["crosses_property"] else "no", r["on_property_ft"]])
    return buf.getvalue()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True)
    ap.add_argument("--lat", type=float, required=True)
    ap.add_argument("--lon", type=float, required=True)
    ap.add_argument("--miles", type=float, default=3.0)
    a = ap.parse_args(argv)
    obj = build(a.name, a.lat, a.lon, a.miles)
    path = write(obj, a.name)
    print(f"  wrote {os.path.relpath(path, ROOT)} ({os.path.getsize(path):,} bytes): {obj['meta']['counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

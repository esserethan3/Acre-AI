"""Supply candidates near planned activity (brief section 18): the tracts round the property on the Commission's survey
drawing, by number, each with the planned activity near it, the water evidence held for it, and what a person would
still have to find out.

For each tract (section, block and abstract numbers; never a survey's name, which is a grantee's):
- planned activity: the horizontal permits with no completion on file within PLANNED_MI of the tract's centre, issued
  since the alerts' date, their combined planned lateral and the demand range the area's disclosed completions imply
  (alerts.evaluate, the same construction as a water alert);
- groundwater evidence: TWDB's GWDB wells within EVIDENCE_MI of the centre (how many, how many with water levels, the
  median latest depth to water, the aquifers they are completed in, the latest salinity classes), and the drillers'
  reports within DRILLERS_MI (how many, and the median tested yield where a test is filed);
- the groundwater district holding the centre on TCEQ's layer, and the nearest pipeline in service on the Commission's
  layer where an area's read reaches (approximate courses; water lines are not on it).

Sorted by the planned demand near each tract, then by the permits; nothing is scored. What this is not: a supply, a
seller, a price, a permit or a right to produce water. Who owns a tract and its groundwater is not read here (the
county research is paused), and every lead carries the same questions and the same verification.
"""

from __future__ import annotations

import csv
import io
import math
import statistics
import threading

from . import alerts as AL, districts as GCD, geodesy, groundwater as GW, pipelines as PL, screen as SCR

MI_FT = 5280.0
PLANNED_MI = 6.0      # the alerts' own radius
EVIDENCE_MI = 2.0     # GWDB wells round a tract's centre
DRILLERS_MI = 1.0     # drillers' reports round a tract's centre
QUESTIONS = (
    "Who owns the tract's surface and its groundwater, and would they sell or lease water for completions?",
    "What does the district require for the volume, the use and any export off the tract, and in what time?",
    "What do wells on or near the tract yield, and at what quality, measured now?",
    "Is there access by road, or an easement for a temporary line, to the planned activity?",
    "Do the operators of the permits nearby (by P-5 number) already have water arranged?",
)
VERIFY = (
    "title to the tract and to its groundwater",
    "the district's permit and rules for the use and the volume",
    "a well test: yield and quality",
    "access and easements",
    "the operators' actual water needs and timing",
)
IS_NOT = ("Research leads: a tract near planned activity, with the water evidence held for it, is not a supply, a "
          "seller, a price, a permit or a right to produce water. Who owns a tract and its groundwater is not read "
          "here, and nothing here ranks a tract by value")

_LOCK = threading.Lock()
_CACHE: dict = {}


def _median(xs: list):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def _bearing(x: float, y: float) -> str:
    a = math.degrees(math.atan2(x, y)) % 360.0
    return ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int((a + 22.5) // 45) % 8]


def row(t: dict, frame, prop, gw_wells: list, drillers: list, pl: dict | None, planned_mi: float) -> dict:
    """One tract as a lead: its numbers and size, where it lies from the property, the planned activity within
    planned_mi of its centre, and the water evidence held round it."""
    from shapely.geometry import Point, Polygon

    poly = Polygon(t["ring"])
    poly = poly if poly.is_valid else poly.buffer(0)
    c = poly.centroid
    lon, lat = frame.to_geo(c.x, c.y)
    ev = AL.evaluate(AL.check_inputs({"label": "the tract", "lat": lat, "lon": lon, "max_miles": planned_mi}))
    lat_ft = sum(p["lateral_ft"] or 0 for p in ev["permits"])
    near = [w for w in gw_wells if math.hypot(w["x"] - c.x, w["y"] - c.y) <= EVIDENCE_MI * MI_FT]
    aquifers: dict = {}
    classes: dict = {}
    for w in near:
        if w.get("aquifer"):
            aquifers[w["aquifer"]] = aquifers.get(w["aquifer"], 0) + 1
        k = (w.get("quality") or {}).get("tds_class")
        if k:
            classes[k] = classes.get(k, 0) + 1
    dr = [w for w in drillers if w.get("x") is not None and math.hypot(w["x"] - c.x, w["y"] - c.y)
          <= DRILLERS_MI * MI_FT]
    gpm = [t2.get("gpm") for w in dr for t2 in (w.get("tests") or [])[:1]]
    pipe_ft = None
    if pl:
        d, room = PL.nearest_ft(pl, c.x, c.y)
        pipe_ft = round(d) if d is not None and d <= room else None
    holds_origin = poly.contains(Point(0.0, 0.0))
    from_prop = 0.0 if prop is None or poly.intersects(prop) else poly.distance(prop)
    return {
        **SCR.tract_label(t), "acres": round(poly.area / 43560.0, 1), "is_property": bool(holds_origin),
        "from_property_mi": round(from_prop / MI_FT, 2), "bearing": _bearing(c.x, c.y),
        "planned": {"permits": ev["count"], "lateral_ft": lat_ft,
                    "nearest_mi": min((p["distance_mi"] for p in ev["permits"]), default=None),
                    "demand_bbl": ev["demand_bbl"], "intensity_wells": (ev["intensity"] or {}).get("n"),
                    "since": ev["since"]},
        "groundwater": {"wells": len(near),
                        "with_levels": sum(1 for w in near if (w.get("levels") or {}).get("usable")),
                        "latest_depth_ft": _median([((w.get("levels") or {}).get("latest") or {}).get("depth_ft")
                                                    for w in near]),
                        "aquifers": dict(sorted(aquifers.items(), key=lambda kv: -kv[1])), "tds_classes": classes},
        "drillers_reports": {"wells": len(dr), "tested_gpm": _median(gpm)},
        "district": GCD.at_point(lat, lon), "pipeline_ft": pipe_ft,
    }


def candidates(sc: dict, tracts: list | None, planned_mi: float = PLANNED_MI) -> dict:
    """The tracts round the property as supply leads near planned activity, sorted by the planned demand near each."""
    fr = sc["frame"]
    lat0, lon0 = round(float(fr["lat0"]), 6), round(float(fr["lon0"]), 6)
    if not tracts:
        return {"held": False, "why": "no tract outlines are held round this property (python3 "
                "platform/subsurface/rrcgis.py for its area)", "tracts": [], "is_not": IS_NOT}
    key = (lat0, lon0, len(tracts), planned_mi, (sc.get("store") or {}).get("store"))
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    frame = geodesy.Frame(lat0, lon0)
    prop = PL._property(sc)
    gw = GW.for_scene(sc, GW.MAX_MI)
    pl = PL.frame_lines(sc)
    drillers = (sc.get("water") or {}).get("wells") or []
    rows = [row(t, frame, prop, gw.get("wells") or [], drillers, pl, planned_mi) for t in tracts]
    rows.sort(key=lambda r: (-((r["planned"]["demand_bbl"] or {}).get("median") or 0), -r["planned"]["permits"],
                             r["from_property_mi"]))
    out = {
        "held": True, "planned_mi": planned_mi, "evidence_mi": EVIDENCE_MI, "drillers_mi": DRILLERS_MI,
        "since": rows[0]["planned"]["since"] if rows else None, "tracts": rows,
        "summary": {"tracts": len(rows), "with_planned": sum(1 for r in rows if r["planned"]["permits"]),
                    "with_groundwater_wells": sum(1 for r in rows if r["groundwater"]["wells"])},
        "questions": list(QUESTIONS), "verification": list(VERIFY),
        "basis": ("Planned activity as a water alert reckons it (horizontal permits with no completion on file, the "
                  "demand range from the area's disclosed completion water per lateral foot); TWDB's GWDB wells "
                  "and the drillers' reports as held; the district on TCEQ's layer; the pipeline on the "
                  "Commission's layer"),
        "is_not": IS_NOT,
    }
    with _LOCK:
        _CACHE[key] = out
    return out


CSV_COLS = ("section", "block", "abstract", "acres", "is_property", "from_property_mi", "bearing", "permits",
            "planned_lateral_ft", "nearest_permit_mi", "demand_low_bbl", "demand_median_bbl", "demand_high_bbl",
            "gwdb_wells", "gwdb_with_levels", "latest_depth_to_water_ft", "aquifers", "tds_classes",
            "drillers_reports", "tested_gpm", "district", "nearest_pipeline_ft")


def csv_text(d: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLS)
    for r in d.get("tracts") or []:
        p, g, dm = r["planned"], r["groundwater"], r["planned"]["demand_bbl"] or {}
        w.writerow([r["section"], r["block"], r["abstract"], r["acres"], "yes" if r["is_property"] else "no",
                    r["from_property_mi"], r["bearing"], p["permits"], p["lateral_ft"],
                    "" if p["nearest_mi"] is None else p["nearest_mi"], dm.get("low", ""), dm.get("median", ""),
                    dm.get("high", ""), g["wells"], g["with_levels"],
                    "" if g["latest_depth_ft"] is None else g["latest_depth_ft"],
                    "; ".join(f"{k} {v}" for k, v in g["aquifers"].items()),
                    "; ".join(f"{k} {v}" for k, v in g["tds_classes"].items()), r["drillers_reports"]["wells"],
                    "" if r["drillers_reports"]["tested_gpm"] is None else r["drillers_reports"]["tested_gpm"],
                    " and ".join(r["district"]), "" if r["pipeline_ft"] is None else r["pipeline_ft"]])
    return buf.getvalue()

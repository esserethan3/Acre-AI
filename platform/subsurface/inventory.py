"""Development corridors as hypothetical scenarios, for research (brief section 16): the room in plan for parallel
laterals in one landing unit inside a development area, at a spacing and an orientation a person states, kept a
stated distance from the area's edge and from the unit's existing laterals and permits.

WHAT IT IS NOT. Room between wells is not evidence of reserves, of drillable inventory, of a right to drill or of a
permit. A corridor is a line in plan, drawn at the unit's interpolated top; nothing here chooses a landing depth, a
kickoff, a build or any other drilling step. The rules that set lease-line and between-well distances (a field's
special rules, or the Commission's Statewide Rule 37 where none apply) are not read here: the buffer and the spacing
are the person's, said so.

WHAT A PERSON STATES: the landing unit; the lateral length (the longest a corridor is drawn) and the least worth
keeping; the orientation (an azimuth, or else the median of the unit's existing laterals in the scene); the spacing
between laterals (or else the unit's existing median); the buffer from the area's edge; the clearance from existing
laterals and permits (the spacing unless stated); and whether a permit whose landing unit is not read counts as one.

WHAT IS READ: the property's survey polygon (the only boundary held: lease and unit boundaries are not); the scene's
horizontals whose landing reads in the unit (an inference from filed tops), and its permits; their heels and toes in
plan; the unit's interpolated surface along each corridor; the unit's completions by year in the scene; the own-lease
horizontals' first twelve months a 1,000 ft; and the wells store's parent and child classes.
"""

from __future__ import annotations

import math
import statistics

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from . import formations as F, geodesy, measure as M, production as PR

ACRE_FT2 = 43560.0
LIMITS = {"lateral_ft": (2000, 20000), "min_lateral_ft": (1000, 20000), "azimuth_deg": (0, 180),
          "spacing_ft": (200, 5000), "buffer_ft": (0, 3000), "clearance_ft": (0, 5000)}
PARALLEL_DEG = 15.0  # two laterals within this angle are neighbours for the unit's existing spacing
SAME_BENCH_FT = 150.0  # and within this of each other in depth: a stacked lateral is not a neighbour in plan
IS_NOT = ("a corridor is geometric room in plan between a person's stated buffer and spacing: not evidence of "
          "reserves, of drillable inventory, of a right to drill or of a permit, and not a drilling design")
UNCERTAINTIES = [
    ("reservoir quality", "not measured here: no logs or cores are held; the unit's top is interpolated from "
     "operators' filed tops"),
    ("drainage", "not modelled: the existing laterals' drained area is unknown; production is shown by lease"),
    ("pressure depletion", "not measured: no pressure data is held"),
    ("parent-child relationships", "the wells store's classes for the unit's laterals are counted; a new lateral "
     "beside a producing one is a child well by that reading"),
    ("interference", "not modelled: the spacing is the person's, not a finding"),
    ("geological continuity", "the unit's surface rests on filed tops with a cross-validated error; faults are not "
     "mapped in the held data"),
    ("ownership", "not established here: the corridors are not read against any title"),
    ("lease rights", "lease and unit boundaries are not held; the area is the property's survey polygon only"),
    ("permitting", "the field's rules and Statewide Rule 37 are not read here; spacing exceptions are the "
     "Commission's to grant"),
    ("economic viability", "not assessed: the economics tab prices a type curve on stated inputs, separately"),
]


def check_inputs(d: dict, sc: dict) -> dict:
    """The person's statement, checked against its ranges and the scene; ValueError says what is wrong."""
    units = list(((sc.get("formations") or {}).get("surfaces") or {}).keys())
    unit = str(d.get("unit") or "")
    if unit not in units:
        raise ValueError(f"unit is one of the scene's mapped units: {', '.join(units) or 'none'}")
    out: dict = {"unit": unit}
    for k, (lo, hi) in LIMITS.items():
        v = d.get(k)
        if v is None or v == "":
            out[k] = None
            continue
        if isinstance(v, bool):
            raise ValueError(f"{k} is a number from {lo:g} to {hi:g}")
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"{k} is a number from {lo:g} to {hi:g}")
        if not lo <= f <= hi:
            raise ValueError(f"{k} is a number from {lo:g} to {hi:g}")
        out[k] = f
    out["lateral_ft"] = out["lateral_ft"] or 10000.0
    out["min_lateral_ft"] = out["min_lateral_ft"] or min(5000.0, out["lateral_ft"])
    if out["min_lateral_ft"] > out["lateral_ft"]:
        raise ValueError("min_lateral_ft is at most lateral_ft")
    out["buffer_ft"] = out["buffer_ft"] or 0.0
    out["exclude_unread_permits"] = d.get("exclude_unread_permits", True) is not False
    return out


def _azimuth(heel: dict, toe: dict) -> float:
    return math.degrees(math.atan2(toe["x"] - heel["x"], toe["y"] - heel["y"])) % 180.0


def _area(sc: dict) -> Polygon | None:
    for b in sc.get("boundaries") or []:
        if b.get("kind") == "survey" and b.get("rings"):
            polys = [Polygon([(p[0], p[1]) for p in r]) for r in b["rings"] if len(r) >= 3]
            u = unary_union([p.buffer(0) for p in polys])
            return u if isinstance(u, Polygon) else max(getattr(u, "geoms", []), key=lambda g: g.area, default=None)
    return None


def existing(sc: dict, unit: str, exclude_unread_permits: bool = True) -> dict:
    """The unit's laterals and the permits that count against corridors, with the unit's spacing and orientation."""
    lat, permits, unread = [], [], []
    for w in sc["wells"]:
        if not (w.get("horizontal") and w.get("heel") and w.get("toe")):
            continue
        u = (w.get("landing") or {}).get("unit")
        if w.get("class") == "D":
            (permits if u == unit else unread if u is None else []).append(w)
        elif u == unit:
            lat.append(w)
    azs = [_azimuth(w["heel"], w["toe"]) for w in lat]
    every = [_azimuth(w["heel"], w["toe"]) for w in sc["wells"] if w.get("horizontal") and w.get("heel")
             and w.get("toe") and w.get("class") in ("A", "B")]
    near = []
    for i, a in enumerate(lat):
        best = None
        for j, b in enumerate(lat):
            if i == j:
                continue
            s = M.lateral_spacing(a, b)
            if (s and s.get("plan_spacing_ft") and s.get("overlap_ft", 0) > 0
                    and s["angle_between_deg"] <= PARALLEL_DEG and s["vertical_ft"] <= SAME_BENCH_FT):
                best = s["plan_spacing_ft"] if best is None else min(best, s["plan_spacing_ft"])
        if best:
            near.append(best)
    counts = [w for w in permits] + ([w for w in unread] if exclude_unread_permits else [])
    return {"laterals": lat, "permits": permits, "unread_permits": unread, "against": lat + counts,
            "azimuth_median_deg": statistics.median(azs) if azs else None,
            "azimuth_median_all_deg": statistics.median(every) if every else None,
            "spacing_median_ft": statistics.median(near) if near else None, "spacing_n": len(near)}


def corridors(area: Polygon, azimuth_deg: float, spacing_ft: float, lateral_ft: float, min_lateral_ft: float,
              buffer_ft: float, obstacles: list, clearance_ft: float) -> tuple[list[dict], list[dict], Polygon]:
    """Parallel corridors across the buffered area: (kept, set aside with why, the buffered area)."""
    inner = area.buffer(-buffer_ft) if buffer_ft > 0 else area
    if inner.is_empty:
        return [], [], inner
    a = math.radians(azimuth_deg)
    d = (math.sin(a), math.cos(a))
    n = (math.cos(a), -math.sin(a))
    xs, ys = zip(*inner.exterior.coords)
    offs = [x * n[0] + y * n[1] for x, y in zip(xs, ys)]
    along = [x * d[0] + y * d[1] for x, y in zip(xs, ys)]
    o0, o1, s0, s1 = min(offs), max(offs), min(along) - 10, max(along) + 10
    kept, out = [], []
    k = 0
    o = o0 + spacing_ft / 2.0
    while o < o1:
        line = LineString([(o * n[0] + s0 * d[0], o * n[1] + s0 * d[1]), (o * n[0] + s1 * d[0], o * n[1] + s1 * d[1])])
        cut = line.intersection(inner)
        for piece in getattr(cut, "geoms", [cut]):
            if piece.is_empty or piece.geom_type != "LineString":
                continue
            L = piece.length
            if L < min_lateral_ft:
                if L > 0:
                    out.append({"offset_ft": round(o), "length_ft": round(L), "why": "shorter than the least length"})
                continue
            if L > lateral_ft:
                c = (L - lateral_ft) / 2.0
                p0, p1 = piece.interpolate(c), piece.interpolate(c + lateral_ft)
                piece = LineString([(p0.x, p0.y), (p1.x, p1.y)])
            near = min((piece.distance(ob) for ob in obstacles), default=None)
            k += 1
            row = {"id": k, "offset_ft": round(o), "length_ft": round(piece.length),
                   "ends": [[round(piece.coords[0][0]), round(piece.coords[0][1])],
                            [round(piece.coords[-1][0]), round(piece.coords[-1][1])]],
                   "nearest_existing_ft": None if near is None else round(near)}
            if near is not None and near < clearance_ft:
                out.append({**row, "why": f"within {clearance_ft:,.0f} ft of an existing lateral or permit "
                                          f"({near:,.0f} ft)"})
            else:
                kept.append(row)
        o += spacing_ft
    return kept, out, inner


def evaluate(sc: dict, inp: dict) -> dict:
    """The scenario: the area, the unit's existing development, the corridors kept and set aside, each with the
    unit's interpolated top along it, and the uncertainties the records cannot settle."""
    area = _area(sc)
    if area is None or area.is_empty:
        raise LookupError("the property has no survey polygon in the scene: no development area to read")
    unit = inp["unit"]
    ex = existing(sc, unit, inp["exclude_unread_permits"])
    src = {}
    az = inp.get("azimuth_deg")
    if az is None:
        if ex["azimuth_median_deg"] is not None:
            az, src["azimuth_deg"] = ex["azimuth_median_deg"], "the unit's existing laterals' median"
        elif ex["azimuth_median_all_deg"] is not None:
            az = ex["azimuth_median_all_deg"]
            src["azimuth_deg"] = "the scene's drilled horizontals' median: none lands in the unit"
        else:
            az, src["azimuth_deg"] = 0.0, "north-south: no drilled horizontal in the scene to follow"
    else:
        src["azimuth_deg"] = "stated"
    sp = inp.get("spacing_ft")
    if sp is None:
        if ex["spacing_median_ft"] is None:
            raise ValueError("no spacing stated, and the unit has no neighbouring laterals to read one from")
        sp = ex["spacing_median_ft"]
        src["spacing_ft"] = (f"the unit's existing laterals' median plan spacing to their nearest neighbour in "
                             f"the same bench ({ex['spacing_n']} laterals)")
    else:
        src["spacing_ft"] = "stated"
    cl = inp.get("clearance_ft")
    if cl is None:
        cl = sp
        src["clearance_ft"] = "the spacing"
    else:
        src["clearance_ft"] = "stated"
    src["buffer_ft"] = "stated" if inp.get("buffer_ft") else "none stated: corridors may run to the area's edge"
    obstacles = [LineString([(w["heel"]["x"], w["heel"]["y"]), (w["toe"]["x"], w["toe"]["y"])])
                 for w in ex["against"]]
    kept, aside, inner = corridors(area, az, sp, inp["lateral_ft"], inp["min_lateral_ft"], inp["buffer_ft"],
                                   obstacles, cl)
    surf = ((sc.get("formations") or {}).get("surfaces") or {}).get(unit)
    fr = geodesy.Frame(sc["frame"]["lat0"], sc["frame"]["lon0"])
    ground = sc.get("ground_ft")
    for c in kept:
        (x0, y0), (x1, y1) = c["ends"]
        tops = [F.surface_at(surf, x, y) if surf else None for x, y in ((x0, y0), ((x0 + x1) / 2, (y0 + y1) / 2),
                                                                         (x1, y1))]
        c["unit_top_subsea_ft"] = [None if t is None else round(t) for t in tops]
        c["unit_top_depth_ft"] = [None if t is None or ground is None else round(ground - t) for t in tops]
        c["ends_wgs84"] = [list(fr.to_geo(x0, y0)), list(fr.to_geo(x1, y1))]
        c["azimuth_deg"] = round(az, 1)
    room = inner
    if obstacles and not inner.is_empty:
        room = inner.difference(unary_union([o.buffer(sp / 2.0) for o in obstacles]))
    crossing = [w for w in ex["laterals"] if LineString([(w["heel"]["x"], w["heel"]["y"]),
                                                         (w["toe"]["x"], w["toe"]["y"])]).intersects(area)]
    acres = area.area / ACRE_FT2
    years: dict = {}
    for w in ex["laterals"]:
        y = str((w.get("dates") or {}).get("completed") or "")[:4]
        if y.isdigit():
            years[y] = years.get(y, 0) + 1
    perf = [(((w.get("production") or {}).get("monthly") or {}).get("metrics") or {}).get("per_1000_ft", {})
            .get("first_12_liquids_bbl") for w in ex["laterals"]
            if (((w.get("production") or {}).get("monthly") or {}).get("basis")) == "well"]
    pc: dict = {}
    for w in ex["laterals"]:
        k = ((w.get("parent_child") or {}).get("class")) or "not classed"
        pc[k] = pc.get(k, 0) + 1
    return {
        "inputs": {**{k: inp.get(k) for k in ("unit", "lateral_ft", "min_lateral_ft", "buffer_ft",
                                              "exclude_unread_permits")},
                   "azimuth_deg": round(az, 1), "spacing_ft": round(sp), "clearance_ft": round(cl), "sources": src},
        "area": {"what": "the property's survey polygon", "acres": round(acres, 1),
                 "acres_inside_the_buffer": round(inner.area / ACRE_FT2, 1),
                 "acres_beyond_half_a_spacing_of_existing": (round(room.area / ACRE_FT2, 1)
                                                             if not room.is_empty else 0.0),
                 "not_held": "lease and unit boundaries"},
        "existing": {"unit_laterals_in_scene": len(ex["laterals"]), "crossing_the_area": len(crossing),
                     "per_640_acres_crossing": round(len(crossing) / acres * 640, 1) if acres else None,
                     "permits_in_unit": len(ex["permits"]), "permits_unit_not_read": len(ex["unread_permits"]),
                     "permits_unit_not_read_counted": inp["exclude_unread_permits"],
                     "azimuth_median_deg": (None if ex["azimuth_median_deg"] is None
                                            else round(ex["azimuth_median_deg"], 1)),
                     "spacing_median_ft": None if ex["spacing_median_ft"] is None else round(ex["spacing_median_ft"]),
                     "completed_by_year": dict(sorted(years.items())),
                     "first_12_liquids_per_1000_ft": PR.summary([v for v in perf if v]),
                     "parent_child": dict(sorted(pc.items()))},
        "corridors": kept,
        "set_aside": aside,
        "uncertainties": [{"what": a, "here": b} for a, b in UNCERTAINTIES],
        "is_not": IS_NOT,
        "said_as": "hypothetical corridors for research, drawn at the unit's interpolated top; the landing unit of "
                   "an existing lateral is an inference from filed tops",
    }


def markdown(r: dict, title: str) -> str:
    """The development opportunity research report as Markdown."""
    i, a, e = r["inputs"], r["area"], r["existing"]
    L = [f"# Development corridors, research only: {title}", "", f"_{r['is_not'][0].upper() + r['is_not'][1:]}._", "",
         "## The scenario", "",
         f"- Unit: {i['unit']}; lateral up to {i['lateral_ft']:,.0f} ft, kept from {i['min_lateral_ft']:,.0f} ft.",
         f"- Azimuth {i['azimuth_deg']:g} degrees ({i['sources']['azimuth_deg']}); spacing {i['spacing_ft']:,} ft "
         f"({i['sources']['spacing_ft']}); clearance {i['clearance_ft']:,} ft ({i['sources']['clearance_ft']}); "
         f"buffer {i['buffer_ft']:,.0f} ft ({i['sources']['buffer_ft']}).", "",
         "## The area and what is there", "",
         f"- {a['what']}: {a['acres']:,} acres; {a['acres_inside_the_buffer']:,} inside the buffer; "
         f"{a['acres_beyond_half_a_spacing_of_existing']:,} beyond half a spacing of the unit's laterals and permits.",
         f"- The unit's laterals in the scene: {e['unit_laterals_in_scene']}; crossing the area: "
         f"{e['crossing_the_area']} ({e['per_640_acres_crossing']} a 640 acres); permits in the unit: "
         f"{e['permits_in_unit']}; permits whose unit is not read: {e['permits_unit_not_read']}.",
         f"- Lease and unit boundaries: not held.", "",
         f"## Corridors kept: {len(r['corridors'])}", ""]
    for c in r["corridors"]:
        d = [v for v in c["unit_top_depth_ft"] if v is not None]
        L.append(f"- Corridor {c['id']}: {c['length_ft']:,} ft at {c['azimuth_deg']:g} degrees; nearest existing "
                 f"lateral or permit {c['nearest_existing_ft'] if c['nearest_existing_ft'] is not None else 'none'}"
                 f" ft; unit top {'not interpolated here' if not d else f'{min(d):,} to {max(d):,} ft deep'}.")
    L += ["", f"## Set aside: {len(r['set_aside'])}", ""] + [f"- At offset {s['offset_ft']:,} ft: {s['why']}."
                                                              for s in r["set_aside"]]
    L += ["", "## What the records cannot settle", ""] + [f"- {u['what'].capitalize()}: {u['here']}."
                                                         for u in r["uncertainties"]]
    return "\n".join(L) + "\n"

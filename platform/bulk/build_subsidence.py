"""Land subsidence on the upper Texas coast → data/water/subsidence.json.

Three different things, kept apart because they answer different
questions and only one of them is a measurement:

1. **Regulatory areas.** The Harris-Galveston Subsidence District
   (Areas 1, 2 and 3) and the Fort Bend Subsidence District (Areas A and
   B) regulate groundwater withdrawal because withdrawal is what causes
   the subsidence. Which area a tract falls in decides which permit
   rules and conversion requirements apply to a well there. A polygon is
   a rule about pumping — it is not a statement that the ground under
   the tract is sinking.

2. **Measured displacement at monitored points.** Continuous GNSS
   stations report a total vertical displacement over their period of
   record and an annual subsidence rate in centimetres per year
   referenced to GOM25, estimated from three or more years of data. That
   is the movement of one surveyed monument, over a stated window. It is
   never this parcel's settlement and never a forecast.

3. **Reported groundwater use by area.** The district's Annual
   Groundwater Report gives total reported withdrawal per regulatory
   area in million gallons per day. It is what permittees reported for a
   whole area by a reporting deadline, and the district says late
   reports change it — not a measurement of any tract's supply.

Source: the Harris-Galveston Subsidence District's own ArcGIS Online
feature services (services8.arcgis.com/7yRcAUzp7kyx5Z0i), which also
publish the Fort Bend district's areas and rates. Public, no key, no
login. Each query is cached under data/water/raw/subsidence/ so a rerun
with --no-download rebuilds from disk.

Nothing here is stamped on a parcel; the store is read at render time.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arcgis_pull                                                        # noqa: E402
from positions import keep as keep_place  # noqa: E402  (round 9, step 80: the source's published precision, to eight decimals)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "subsidence")
OUT = os.path.join(ROOT, "data", "water", "subsidence.json")
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
BASE = "https://services8.arcgis.com/7yRcAUzp7kyx5Z0i/arcgis/rest/services"
VERSION = "subsidence-1"

# Regulatory areas: (key, district, district short, area name, layer).
# The Harris-Galveston areas come from the district's dated RegArea
# service; Fort Bend's come from FBSD_Reg, whose layers carry a leftover
# county schema — only the feature with geometry is the regulatory area.
AREAS = [
    ("hgsd-1", "Harris-Galveston Subsidence District", "HGSD", "Area 1", "RegArea/FeatureServer/0"),
    ("hgsd-2", "Harris-Galveston Subsidence District", "HGSD", "Area 2", "RegArea/FeatureServer/1"),
    ("hgsd-3", "Harris-Galveston Subsidence District", "HGSD", "Area 3", "RegArea/FeatureServer/2"),
    ("fbsd-a", "Fort Bend Subsidence District", "FBSD", "Area A", "FBSD_Reg/FeatureServer/0"),
    ("fbsd-b", "Fort Bend Subsidence District", "FBSD", "Area B", "FBSD_Reg/FeatureServer/1"),
]
# Annual subsidence rate, cm/yr, 2021-2025, referenced to GOM25.
RATES = "AGOL_SubsRate21_25_view/FeatureServer/0"
RATE_FIELD = "Rate2025"
RATE_WINDOW = "2021-2025"
# Earlier rate windows the districts still publish, and Fort Bend's own
# monuments, which the 2021-2025 HGSD layer does not carry.
#
# THE WINDOW IS IN THE FIELD NAME, NOT IN THE DATA. Every one of these layers
# carries StartYr, EndYr and History, and they are the MONUMENT'S PERIOD OF
# RECORD — ADKS reads StartYr 1993.5, EndYr 2022.0 in the layer whose rate
# field is `Rate1721`. Reading those two columns as the rate's window would
# put a five-year rate across twenty-eight years. The window below is taken
# from the district's own field and layer names and from nowhere else.
#
# The windows OVERLAP by design: 2016-2020, 2017-2021, 2018-2022 and so on are
# sliding five-year fits over one continuing series, not five independent
# measurements. Four of them moving the same way is one observation seen four
# times, and the store says so.
RATE_HISTORY = [
    ("2016-2020", "HGSD", "Subsrate1620/FeatureServer/0", "F5Y_Rate", ("Site_Name", "Site", "Name")),
    ("2017-2021", "HGSD", "SubsidenceRate_1721/FeatureServer/0", "Rate1721", ("Site", "Site_Name", "Name")),
    # NOTE: the 2018-2022 layer's rate column is named Rate1721, a leftover
    # from the previous vintage. The layer name and the column name disagree
    # about which five years this is, and _window_dispute below catches that
    # and records both rather than choosing.
    ("2018-2022", "HGSD", "AGOL_SubsRate18_22_view/FeatureServer/0", "Rate1721", ("Site", "Site_Name", "Name")),
    ("2019-2023", "HGSD", "AGOL_SubsRate19_23_view/FeatureServer/0", "Rate1923", ("Site", "Site_Name", "Name")),
    ("2020-2024", "HGSD", "AGOL_SubsRate20_24_view/FeatureServer/0", "Rate2024", ("Site", "Site_Name", "Name")),
    ("2020-2024", "FBSD", "FBSD_SubsRate_20_24_view/FeatureServer/0", "Rate2024", ("Name", "Site", "Site_Name")),
    ("2021-2025", "FBSD", "FBSD_SubsRate_21_25_view/FeatureServer/0", "Rate2025", ("Name", "Site", "Site_Name")),
]
# Regional water authorities inside the Harris-Galveston district. The layer
# names the authority and nothing else: there is no fee, rate or charge column
# in it, so it answers WHICH authority covers a place and not what it charges.
AUTHORITIES = "WaterAuthorities/FeatureServer/0"
# Cumulative subsidence contours, published as open polylines with a CONTOUR
# value and NO UNIT COLUMN anywhere in the layer.
CUMULATIVE = ("Sub_06_2k/FeatureServer/0", "CONTOUR")
# Reported groundwater use per HGSD regulatory area, MGD, by calendar year.
USE = [("Area 3", "HGSD_Reg_Area_GW_Use_view/FeatureServer/0"),
       ("Area 2", "HGSD_Reg_Area_GW_Use_view/FeatureServer/1"),
       ("Area 1", "HGSD_Reg_Area_GW_Use_view/FeatureServer/2")]
# The rate table's own letter classes, checked against the rates below.
RATE_CLASS_STEP = 0.5
# Neighbouring regulatory areas were digitised separately, so a shared edge
# shows up as each reaching a few metres into the other. Measured at 17 m at
# worst; within this band of a shared edge an assignment is not settled.
SHARED_EDGE_M = 25.0


def _f(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def areas(do_download: bool) -> tuple[list[dict], list[str]]:
    """The five regulatory-area polygons, with the geometry-less attribute
    rows that share their layers dropped."""
    out, notes = [], []
    for key, district, short, name, layer in AREAS:
        feats = arcgis_pull.pull(f"{BASE}/{layer}", os.path.join(RAW, key), do_download, precision=5)
        keep = [f for f in feats if (f.get("geometry") or {}).get("rings")]
        if len(feats) != len(keep):
            notes.append(f"{short} {name}: {len(feats) - len(keep)} attribute row(s) in the layer carry no "
                         "geometry and are not regulatory areas; dropped")
        if len(keep) != 1:
            raise RuntimeError(f"{layer}: expected one polygon, got {len(keep)}")
        rings = [[[round(p[0], 5), round(p[1], 5)] for p in r] for r in keep[0]["geometry"]["rings"]]
        xs = [p[0] for r in rings for p in r]
        ys = [p[1] for r in rings for p in r]
        out.append({"key": key, "district": district, "district_short": short, "area": name,
                    "layer": layer, "rings": rings, "vertices": sum(len(r) for r in rings),
                    "bbox": [min(xs), min(ys), max(xs), max(ys)]})
    return out, notes


def stations(do_download: bool) -> tuple[list[dict], dict]:
    """GNSS stations with a period of record, a total displacement and an
    annual rate. Rows without coordinates or without a rate are dropped."""
    feats = arcgis_pull.pull(f"{BASE}/{RATES}", os.path.join(RAW, "rates"), do_download, precision=8)   # the geometry: 5 decimals; Lat/Long hold 3
    out, drop = [], {"no_coords": 0, "no_rate": 0}
    seen = set()
    for f in feats:
        a = f.get("attributes") or {}
        g = f.get("geometry") or {}
        # the layer's geometry gives each station to five decimals, its Lat and Long fields to three (about 110 m):
        # the geometry is read, the fields only where it is missing (round 9, step 80)
        lat, lon = (_f(g.get("y")), _f(g.get("x"))) if g.get("x") is not None and g.get("y") is not None else (_f(a.get("Lat")), _f(a.get("Long")))
        rate = _f(a.get(RATE_FIELD))
        if lat is None or lon is None:
            drop["no_coords"] += 1
            continue
        if rate is None:
            drop["no_rate"] += 1
            continue
        nm = (a.get("Name") or "").strip()
        if nm in seen:
            continue
        seen.add(nm)
        out.append({"name": nm, "lat": keep_place(lat), "lon": keep_place(lon),
                    "start_year": _f(a.get("StartYr")), "end_year": _f(a.get("EndYr")),
                    "years": _f(a.get("History")), "total_displacement_cm": _f(a.get("TotDisp")),
                    "rate_cm_yr": rate, "rate_class": (a.get("RateLabel") or "").strip() or None,
                    "operator": (a.get("Operator") or "").strip() or None,
                    "plot_url": (a.get("POR_URL") or "").strip() or None})
    out.sort(key=lambda s: s["name"])
    return out, drop


# Any four-digit run in this band is read as one calendar year, not as two
# two-digit years run together: `Rate2025` names the window's end year, while
# `Rate1721` names its two ends.
PLAUSIBLE_YEAR = range(1990, 2036)


def _years_in(text: str) -> str | None:
    """The five-year window a name implies, or None when it implies only one year.

    `AGOL_SubsRate18_22` -> `2018-2022` (separated, unambiguous).
    `Rate1721` -> `2017-2021` (1721 is no calendar year in this data).
    `Rate2025` -> None: 2025 is a plausible year and names the window's END,
    not a 2020-2025 span. Reading it as a span was a bug that raised a false
    disagreement against the layer's own 2021-2025.
    """
    m = re.search(r"(?<!\d)(\d{2})([_-])(\d{2})(?!\d)", text or "")
    if m:
        a, b = int(m.group(1)), int(m.group(3))
    else:
        m = re.search(r"(?<!\d)(\d{4})(?!\d)", text or "")
        if not m or int(m.group(1)) in PLAUSIBLE_YEAR:
            return None
        a, b = int(m.group(1)[:2]), int(m.group(1)[2:])
    if b <= a or b - a > 9:
        return None
    return f"20{a:02d}-20{b:02d}"


def _window_dispute(window: str, layer: str, field: str) -> dict | None:
    """Does the layer's own name agree with its rate column's name?

    They do not always. The 2018-2022 layer's rate column is called Rate1721.
    Where the two disagree neither is treated as authoritative: both are
    recorded, the reading is marked disputed, and no window is asserted.
    """
    from_layer = _years_in(layer.split("/")[0])
    from_field = _years_in(field)
    if from_layer and from_field and from_layer != from_field:
        return {"window_used": window, "implied_by_layer_name": from_layer,
                "implied_by_column_name": from_field, "layer": layer, "rate_column": field,
                "reading": ("the layer's name and its rate column's name imply different five-year windows. "
                            "Neither is documented elsewhere, so the window recorded on these readings is the "
                            "layer's and is marked disputed; the column's implied window is kept beside it and "
                            "nothing here resolves which the district meant.")}
    return None


def _name(a: dict, fields) -> str:
    for k in fields:
        v = (a.get(k) or "").strip() if isinstance(a.get(k), str) else a.get(k)
        if v:
            return str(v).strip()
    return ""


def rate_history(do_download: bool) -> tuple[dict, list[dict]]:
    """{monument: [{window, rate, ...}]} across every published rate window.

    Each window is a separate reading of the same monument over a stated
    five-year span. They are kept apart and never averaged: overlapping fits
    over one series are not independent samples, and the sign convention is no
    better documented for the earlier windows than for the current one.
    """
    by_site: dict = {}
    layers, disputes = [], []
    for window, operator_district, layer, field, name_fields in RATE_HISTORY:
        dispute = _window_dispute(window, layer, field)
        if dispute:
            disputes.append(dict(dispute, district=operator_district))
        key = layer.split("/")[0].lower()
        try:
            feats = arcgis_pull.pull(f"{BASE}/{layer}", os.path.join(RAW, key), do_download, geometry=False)
        except Exception as exc:                                    # noqa: BLE001 — a retired layer is a finding
            layers.append({"window": window, "district": operator_district, "layer": layer,
                           "rate_field": field, "stations": 0,
                           "error": f"{type(exc).__name__}: {str(exc)[:120]}"})
            continue
        n = 0
        for f in feats:
            a = f.get("attributes") or {}
            nm = _name(a, name_fields)
            rate = _f(a.get(field))
            if not nm or rate is None:
                continue
            by_site.setdefault(nm, []).append({
                "window": window, "district": operator_district, "rate_cm_yr": rate,
                "rate_class": (str(a.get("RateLabel") or "").strip() or None),
                "total_displacement_cm": _f(a.get("TotDisp") if "TotDisp" in a else a.get("Total_Dis")),
                "record_start_year": _f(a.get("StartYr")), "record_end_year": _f(a.get("EndYr")),
                "record_years": _f(a.get("History")), "rate_field": field, "layer": layer,
                "window_disputed": bool(dispute)})
            n += 1
        layers.append({"window": window, "district": operator_district, "layer": layer,
                       "rate_field": field, "stations": n, "window_disputed": bool(dispute)})
    for v in by_site.values():
        v.sort(key=lambda r: (r["window"], r["district"]))
    return by_site, {"layers": layers, "window_disputes": disputes}


def authorities(do_download: bool) -> tuple[list[dict], dict]:
    """The regional water authorities the district maps, by name.

    The layer publishes one row per polygon part, so several rows carry the
    same authority; they are grouped by the authority's own name. ACRE is zero
    on every row in the layer as published and is not reported as an area.
    """
    feats = arcgis_pull.pull(f"{BASE}/{AUTHORITIES}", os.path.join(RAW, "authorities"), do_download, precision=5)
    by_name: dict = {}
    acre_all_zero = True
    for f in feats:
        a = f.get("attributes") or {}
        nm = (a.get("Authority") or "").strip()
        if not nm:
            continue
        if _f(a.get("ACRE")):
            acre_all_zero = False
        rec = by_name.setdefault(nm, {"authority": nm, "abbreviation": (a.get("NAME") or "").strip() or None,
                                      "parts": 0, "rings": []})
        rings = (f.get("geometry") or {}).get("rings") or []
        if rings:
            rec["parts"] += 1
            rec["rings"] += [[[round(p[0], 5), round(p[1], 5)] for p in r] for r in rings]
    out = sorted(by_name.values(), key=lambda r: r["authority"])
    for r in out:
        xs = [p[0] for ring in r["rings"] for p in ring]
        ys = [p[1] for ring in r["rings"] for p in ring]
        r["bbox"] = [min(xs), min(ys), max(xs), max(ys)] if xs else None
    return out, {"rows": len(feats), "authorities": len(out), "acre_is_zero_on_every_row": acre_all_zero,
                 "fee_in_the_layer": False,
                 "note": ("the layer carries Authority, NAME and ACRE and no fee, rate or charge column. It says "
                          "which authority covers a place. What that authority charges to pump is in its own "
                          "published rate order, which is not this layer and has not been read here.")}


def cumulative(do_download: bool) -> tuple[list[dict], dict]:
    """Cumulative-subsidence contours, with the unit left unresolved.

    The layer is called Sub_06_2k and carries a CONTOUR number per polyline.
    There is no unit column, no layer description and no legend the build can
    read, so the value is stored as the source's own number and is NOT called
    feet or centimetres here. Nor is it a surface: these are open contour
    lines, and a band containing a point cannot be derived from them without
    the surface they were drawn from. Nothing parcel-facing reads this.
    """
    layer, field = CUMULATIVE
    feats = arcgis_pull.pull(f"{BASE}/{layer}", os.path.join(RAW, "cumulative"), do_download, precision=5)
    out, closed = [], 0
    for f in feats:
        a = f.get("attributes") or {}
        v = _f(a.get(field))
        paths = (f.get("geometry") or {}).get("paths") or []
        if v is None or not paths:
            continue
        pts = sum(len(p) for p in paths)
        shut = all(p and p[0] == p[-1] for p in paths)
        closed += 1 if shut else 0
        out.append({"contour_value": v, "parts": len(paths), "vertices": pts, "closed": shut})
    vals = sorted({r["contour_value"] for r in out})
    return out, {"lines": len(out), "closed_lines": closed, "contour_values": vals,
                 "unit": None, "unit_stated_by_the_source": False,
                 "note": ("cumulative subsidence contours from the layer the district names Sub_06_2k. The CONTOUR "
                          "column carries a bare number and the layer states no unit, no period and no datum "
                          "anywhere the build can read, so the values are stored exactly as published and are not "
                          "named feet or centimetres here. A rate and a cumulative total are different quantities "
                          "and are never mixed. Open contour lines are not a surface: which band holds a point "
                          "cannot be read off them, so nothing parcel-facing uses this and no geometry is kept "
                          "beyond the count of parts and vertices.")}


def check_sign(st: list[dict]) -> dict:
    """Is a positive rate subsidence? The table carries both a signed total
    displacement (down is negative) and a rate. On stations that have been
    sinking steadily the two must disagree in sign; this counts how often
    they do, so the convention is measured rather than assumed."""
    opp = same = 0
    for s in st:
        d, r = s.get("total_displacement_cm"), s.get("rate_cm_yr")
        if d is None or r is None or abs(d) < 1.0 or abs(r) < 0.1:
            continue
        if (d < 0) != (r < 0):
            opp += 1
        else:
            same += 1
    strong = opp > same * 5 and opp >= 20
    return {"opposite_sign": opp, "same_sign": same,
            "documented_by_the_agency": False,
            "reading": ("The service's own item description calls this field an annual subsidence rate in "
                        "centimetres per year, so a positive value is read as downward movement. The SIGN "
                        "CONVENTION ITSELF IS NOT DOCUMENTED anywhere the build could find — not in the layer "
                        "metadata, not in the renderer, not on the district's public pages. What supports the "
                        f"reading is internal evidence only: on {opp} of the {opp + same} monuments that have moved "
                        f"measurably the rate and the signed total displacement disagree in sign, against {same} "
                        "that agree. That is consistent with the reading and is not the agency stating it."
                        if strong else
                        "UNRESOLVED: the sign convention is not documented and the two fields do not disagree often "
                        "enough to support a reading. The raw values are kept as published and no direction is "
                        "claimed.")}


def check_classes(st: list[dict]) -> dict:
    """The table's letter class against the signed rate. The service does not
    document what the letters mean, so this measures it: if each letter
    occupies its own band of the rate and the bands do not overlap, the
    letters restate the rate and the store can say so. Otherwise they are
    kept as published, unexplained."""
    band: dict = {}
    for s in st:
        c, r = s.get("rate_class"), s.get("rate_cm_yr")
        if not c or r is None:
            continue
        band.setdefault(c, []).append(r)
    rows = {c: {"n": len(v), "min": round(min(v), 2), "max": round(max(v), 2)} for c, v in sorted(band.items())}
    edges = sorted(((v["min"], v["max"], c) for c, v in rows.items()))
    tidy = all(edges[i][1] < edges[i + 1][0] for i in range(len(edges) - 1))
    # Each boundary sits between one band's top and the next band's bottom;
    # it counts as a step boundary when it lands on a multiple of the step.
    bounds = [(edges[i][1] + edges[i + 1][0]) / 2.0 for i in range(len(edges) - 1)]
    step = bool(bounds) and all(abs(b - RATE_CLASS_STEP * round(b / RATE_CLASS_STEP)) < 0.05 for b in bounds)
    return {"bands": rows, "boundaries": [round(b, 3) for b in bounds],
            "documented_by_the_agency": False,
            "reading": (f"IN THIS SNAPSHOT the letters fall on non-overlapping bands of the signed rate at "
                        f"{RATE_CLASS_STEP} cm/yr steps. The service does not document what the letters mean, so "
                        "this is an observation about the values on hand and not a class definition. The letter is "
                        "stored as published and no site line uses it."
                        if tidy and step else
                        "The letters do not fall on clean non-overlapping bands of the rate in this snapshot, and "
                        "the service does not document them. They are kept as published and unused.")}


def use(do_download: bool) -> tuple[dict, list[str]]:
    """Reported groundwater use per HGSD regulatory area, MGD by year."""
    out: dict = {}
    notes: list[str] = []
    for name, layer in USE:
        feats = arcgis_pull.pull(f"{BASE}/{layer}", os.path.join(RAW, "use_" + name.replace(" ", "").lower()),
                                 do_download, geometry=False)
        rows: dict = {}
        bad = 0
        for f in feats:
            a = f.get("attributes") or {}
            low = {k.lower(): v for k, v in a.items()}
            y, v = low.get("year"), _f(low.get("gw_use"))
            if y is None or v is None:
                bad += 1
                continue
            rows[str(int(y))] = round(v, 2)
        if bad:
            notes.append(f"HGSD {name} groundwater use: {bad} row(s) without a year or a value; dropped")
        out[name] = dict(sorted(rows.items()))
    return out, notes


def _ring_area(r) -> float:
    a = 0.0
    n = len(r)
    for i in range(n):
        x1, y1 = r[i]
        x2, y2 = r[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def _edge_m(x: float, y: float, area: dict) -> float:
    """Metres from a point to the nearest edge of an area — how far inside it
    really is, which is what separates a shared boundary from an overlap."""
    ky = 111_320.0
    kx = ky * math.cos(math.radians(y))
    best = float("inf")
    for r in area["rings"]:
        for i in range(len(r)):
            x1, y1 = r[i]
            x2, y2 = r[(i + 1) % len(r)]
            ax, ay = (x1 - x) * kx, (y1 - y) * ky
            bx, by = (x2 - x) * kx, (y2 - y) * ky
            dx, dy = bx - ax, by - ay
            d2 = dx * dx + dy * dy
            if d2 <= 0:
                m = math.hypot(ax, ay)
            else:
                t = max(0.0, min(1.0, -(ax * dx + ay * dy) / d2))
                m = math.hypot(ax + t * dx, ay + t * dy)
            if m < best:
                best = m
    return best


def _bbox(r):
    xs = [p[0] for p in r]
    ys = [p[1] for p in r]
    return min(xs), min(ys), max(xs), max(ys)


def _boxes_touch(a, b) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def _orient(ax, ay, bx, by, cx, cy) -> int:
    v = (by - ay) * (cx - bx) - (bx - ax) * (cy - by)
    return 0 if v == 0 else (1 if v > 0 else -1)


def _segments_cross(p1, p2, p3, p4) -> bool:
    """Do two segments properly cross? Shared endpoints and collinear touching
    do not count: adjacent rings legitimately share a boundary."""
    o1 = _orient(*p1, *p2, *p3)
    o2 = _orient(*p1, *p2, *p4)
    o3 = _orient(*p3, *p4, *p1)
    o4 = _orient(*p3, *p4, *p2)
    return o1 != o2 and o3 != o4 and o1 != 0 and o2 != 0 and o3 != 0 and o4 != 0


def _ring_crossings(a, b, cap: int = 1) -> int:
    """How many proper crossings between two rings, up to cap."""
    hits = 0
    for i in range(len(a)):
        s1, s2 = a[i], a[(i + 1) % len(a)]
        box = (min(s1[0], s2[0]), min(s1[1], s2[1]), max(s1[0], s2[0]), max(s1[1], s2[1]))
        for j in range(len(b)):
            t1, t2 = b[j], b[(j + 1) % len(b)]
            tb = (min(t1[0], t2[0]), min(t1[1], t2[1]), max(t1[0], t2[0]), max(t1[1], t2[1]))
            if not _boxes_touch(box, tb):
                continue
            if _segments_cross(s1, s2, t1, t2):
                hits += 1
                if hits >= cap:
                    return hits
    return hits


def _ring_inside(inner, outer) -> bool:
    """Is every vertex of one ring inside another? That is what a hole looks
    like, and it is decided by containment, not by a sampled grid."""
    return all(_ring_hit(x, y, outer) for x, y in inner)


def check_rings(ar: list[dict]) -> dict:
    """Are the published multi-part polygons safe to read with even-odd ray
    casting? Decided by geometry, not by sampling: for every pair of rings
    in an area, do their edges properly cross, and does either lie wholly
    inside the other? Even-odd equals the union exactly when no ring nests
    inside another and no edges cross."""
    out = {}
    worst_nested = worst_crossing = 0
    for a in ar:
        rings = a["rings"]
        sg = [_ring_area(r) for r in rings]
        boxes = [_bbox(r) for r in rings]
        nested = []
        crossing = []
        for i in range(len(rings)):
            for j in range(len(rings)):
                if i == j or not _boxes_touch(boxes[i], boxes[j]):
                    continue
                if j > i and _ring_crossings(rings[i], rings[j]):
                    crossing.append([i, j])
                if _ring_inside(rings[i], rings[j]):
                    nested.append([i, j])
        worst_nested += len(nested)
        worst_crossing += len(crossing)
        out[a["key"]] = {"rings": len(rings),
                         "clockwise": sum(1 for v in sg if v < 0),
                         "counter_clockwise": sum(1 for v in sg if v > 0),
                         "degenerate_rings": sum(1 for v in sg if v == 0),
                         "rings_nested_in_another": nested[:6],
                         "ring_pairs_whose_edges_cross": crossing[:6]}
    # A ring nested inside another is a HOLE when it winds the other way —
    # that is Esri's convention — and even-odd ray casting excludes a hole
    # correctly. What would break the lookup is a nested ring winding the
    # SAME way as its parent, or edges that cross.
    bad_nest = 0
    for a in ar:
        sg = [_ring_area(r) for r in a["rings"]]
        for i, j in out[a["key"]]["rings_nested_in_another"]:
            if (sg[i] < 0) == (sg[j] < 0):
                bad_nest += 1
        out[a["key"]]["holes"] = [[i, j] for i, j in out[a["key"]]["rings_nested_in_another"]
                                  if (sg[i] < 0) != (sg[j] < 0)]
    holes = sum(len(v.get("holes") or []) for k, v in out.items() if k != "reading")
    ok = bad_nest == 0 and worst_crossing == 0
    out["reading"] = (f"no two rings' edges cross and every nested ring winds against its parent, so the {holes} "
                      "nested ring(s) are holes and the rest are separate pieces of ground. Even-odd ray casting "
                      "excludes a hole and unions the parts, which is exactly the published extent."
                      if ok else
                      f"{bad_nest} ring(s) nested inside a parent they wind WITH, and {worst_crossing} crossing "
                      "pair(s): even-odd casting would not return the published extent")
    return out


def check_overlap(ar: list[dict]) -> dict:
    """Can one tract fall in two regulatory areas? Decided by geometry: do any
    two areas' edges cross, and does either area contain a vertex of the
    other? Shared boundaries between neighbouring areas are expected and do
    not count as overlap."""
    pairs = []
    for i in range(len(ar)):
        for j in range(i + 1, len(ar)):
            a, b = ar[i], ar[j]
            if not _boxes_touch(a["bbox"], b["bbox"]):
                continue
            cross = sum(_ring_crossings(ra, rb) for ra in a["rings"] for rb in b["rings"]
                        if _boxes_touch(_bbox(ra), _bbox(rb)))
            inside = sum(1 for r in b["rings"] for (x, y) in r[::7] if _area_hit(x, y, a))
            inside += sum(1 for r in a["rings"] for (x, y) in r[::7] if _area_hit(x, y, b))
            if cross or inside:
                deep = [_edge_m(x, y, a) for r in b["rings"] for (x, y) in r[::7] if _area_hit(x, y, a)]
                deep += [_edge_m(x, y, b) for r in a["rings"] for (x, y) in r[::7] if _area_hit(x, y, b)]
                pairs.append({"a": a["key"], "b": b["key"], "edge_crossings": cross,
                              "vertices_of_one_inside_the_other": inside,
                              "deepest_metres_inside": round(max(deep), 1) if deep else 0.0})
    worst = max((p["deepest_metres_inside"] for p in pairs), default=0.0)
    return {"overlapping_pairs": pairs, "deepest_overlap_metres": worst,
            "shared_boundary_tolerance_m": SHARED_EDGE_M,
            "reading": ("no two regulatory areas meet at all" if not pairs else
                        f"every flagged pair is a SHARED BOUNDARY, not an overlapping region: the deepest any area "
                        f"reaches into its neighbour is {worst:,.0f} m, which is digitising difference along an edge "
                        f"the two areas share. Within about {SHARED_EDGE_M:.0f} m of such an edge the assignment is "
                        "genuinely unsettled, and the lookup says so rather than picking a side."
                        if worst <= SHARED_EDGE_M else
                        f"areas overlap by up to {worst:,.0f} m, which is more than a shared edge can explain; an "
                        "assignment in that band would be ambiguous")}


def tiling(ar: list[dict]) -> dict:
    """Do the areas cover the counties their districts sit in? Sampled on a
    grid so a gap between published polygons shows up as a number instead
    of silently returning 'no area' for real tracts."""
    import math
    with open(COUNTIES, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    want = {"Harris": ["hgsd-1", "hgsd-2", "hgsd-3"], "Galveston": ["hgsd-1", "hgsd-2", "hgsd-3"],
            "Fort Bend": ["fbsd-a", "fbsd-b"]}
    idx = {a["key"]: a for a in ar}
    out = {}
    for f in feats:
        nm = f["properties"].get("name")
        if nm not in want:
            continue
        geom = f["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        pts = [p for poly in polys for ring in poly for p in ring]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        inside = hit = 0
        step = 0.01
        seen: dict = {}
        y = min(ys)
        while y <= max(ys):
            x = min(xs)
            while x <= max(xs):
                if any(_ring_hit(x, y, ring) for poly in polys for ring in poly[:1]):
                    inside += 1
                    for k in want[nm]:
                        if _area_hit(x, y, idx[k]):
                            hit += 1
                            a = idx[k]
                            seen[a["district_short"]] = a["district"]
                            break
                x += step
            y += step
        out[nm] = {"grid_points_in_county": inside, "covered_by_areas": hit,
                   "share": round(hit / inside, 4) if inside else None,
                   "step_deg": step, "districts": seen}
    return out


def _ring_hit(x: float, y: float, ring) -> bool:
    hit = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                hit = not hit
    return hit


def _area_hit(x: float, y: float, a: dict) -> bool:
    b = a["bbox"]
    if not (b[0] <= x <= b[2] and b[1] <= y <= b[3]):
        return False
    return sum(1 for r in a["rings"] if _ring_hit(x, y, r)) % 2 == 1


def build(do_download: bool = True) -> dict:
    ar, notes = areas(do_download)
    st, drop = stations(do_download)
    gw, n2 = use(do_download)
    notes += n2
    hist, hist_meta = rate_history(do_download)
    auth, auth_n = authorities(do_download)
    cum, cum_n = cumulative(do_download)
    doc = {
        "meta": {
            "version": VERSION,
            "built": _dt.date.today().isoformat(),
            "source": "Harris-Galveston Subsidence District ArcGIS Online feature services",
            "service": BASE,
            "layers": {"areas": [a["layer"] for a in ar], "rates": RATES,
                       "groundwater_use": [layer for _, layer in USE],
                       "rate_history": [layer for _, _, layer, _, _ in RATE_HISTORY],
                       "authorities": AUTHORITIES, "cumulative_contours": CUMULATIVE[0]},
            "units": {
                "rate_cm_yr": f"annual subsidence rate, centimetres per year, {RATE_WINDOW}, referenced to GOM25, "
                              "estimated from three or more years of GPS data at an active station — unit, window "
                              "and reference frame are the service's own words in its item description; the sign "
                              "convention is NOT documented (see sign_check)",
                "total_displacement_cm": "total vertical displacement over the station's own period of record, "
                                         "centimetres, as published (downward is negative)",
                "gw_use_mgd": "total groundwater reported by permittees for the whole regulatory area, million "
                              "gallons per day, from the district's Annual Groundwater Report; the district notes "
                              "late reports change the figure in the following year's report",
            },
            "counts": {"areas": len(ar), "stations": len(st),
                       "use_areas": len(gw), "use_years": sum(len(v) for v in gw.values()),
                       "rate_history_monuments": len(hist),
                       "rate_history_readings": sum(len(v) for v in hist.values()),
                       "authorities": len(auth), "cumulative_contour_lines": len(cum)},
            "rate_history": {
                "layers": hist_meta["layers"],
                "window_disputes": hist_meta["window_disputes"],
                "windows": sorted({w for w, _, _, _, _ in RATE_HISTORY}),
                "window_source": ("the district's own field and layer names (Rate1721, Rate2024, F5Y_Rate, "
                                  "Subsrate1620). NOT StartYr/EndYr, which are the monument's period of record: "
                                  "the 2017-2021 layer gives ADKS StartYr 1993.5 and EndYr 2022.0, a span of "
                                  "twenty-eight years, for a five-year rate."),
                "independence": ("the windows slide by one year and overlap by four, so they are repeated fits over "
                                 "one continuing series and not independent measurements. Several windows agreeing "
                                 "is one observation seen several times. They are never averaged here."),
                "sign_convention": ("undocumented for these windows exactly as for the current one — see "
                                    "sign_check. Rates of both signs appear in every window and the raw values are "
                                    "kept as published."),
                "field_types_vary": ("StartYr and TotDisp arrive as strings in the 2017-2021 layer and as numbers "
                                     "in the others; both are coerced to numbers and a value that will not coerce "
                                     "becomes null rather than zero."),
            },
            "authorities_check": auth_n,
            "cumulative_check": cum_n,
            "dropped": drop,
            "ring_check": check_rings(ar),
            "overlap_check": check_overlap(ar),
            "sign_check": check_sign(st),
            "class_check": check_classes(st),
            "county_coverage": tiling(ar),
            "notes": notes,
            "documentation_gaps": [
                "The sign convention of rate_cm_yr is not documented by the district. The store's reading rests on "
                "the field's own name and on internal evidence; it is not the agency's statement.",
                "The meaning of the RateLabel letters is not documented. Their banding is an observation about this "
                "snapshot, and no site line uses them.",
                "The district's public subsidence pages describe the phenomenon but state neither the sign "
                "convention nor the class definitions; both were checked and neither was found.",
            ],
            "limitations": [
                "A regulatory area is a rule about withdrawing groundwater, not a finding that the ground under a "
                "tract is sinking; the districts regulate because subsidence follows withdrawal.",
                "A rate is the measured movement of one surveyed GNSS monument over a stated window. It is not this "
                "parcel's settlement, not a forecast, and not a foundation assessment.",
                "Reported groundwater use is what permittees reported for an entire regulatory area by a deadline, "
                "not a measurement of any tract's supply or entitlement.",
                "The Harris-Galveston Area 1 polygon is published in many separate parts that follow land, so open "
                "water inside Galveston County's boundary falls in no regulatory area. A sampled-grid coverage "
                "share below 1.0 for that county is water, not a gap in the rules.",
                "Only three counties are covered — Harris and Galveston (HGSD) and Fort Bend (FBSD). Silence "
                "elsewhere means no subsidence district publishes here, not that no subsidence occurs.",
            ],
        },
        "areas": ar,
        "stations": st,
        "groundwater_use_mgd": gw,
        "rate_history": hist,
        "water_authorities": auth,
        "cumulative_contours": cum,
    }
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-download", action="store_true", help="rebuild from the cached pages only")
    a = ap.parse_args(argv)
    doc = build(not a.no_download)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + ".part", "w", encoding="utf-8") as fh:
        json.dump(doc, fh, separators=(",", ":"), sort_keys=False)
    os.replace(OUT + ".part", OUT)
    m = doc["meta"]
    print(f"subsidence: {m['counts']['areas']} regulatory areas, {m['counts']['stations']} GNSS stations, "
          f"{m['counts']['use_years']} area-years of reported use -> {OUT} "
          f"({os.path.getsize(OUT) / 1024:.0f} KB)")
    print("  sign:", m["sign_check"]["reading"])
    print("  classes:", m["class_check"]["reading"])
    for k, v in m["county_coverage"].items():
        print(f"  {k}: {v['covered_by_areas']}/{v['grid_points_in_county']} sampled points fall in a published area")
    for n in m["notes"]:
        print("  note:", n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

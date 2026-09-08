"""
concept — the Site Concept Generator: a program laid out on the parcel's
developable ground, labelled conceptual.

geometry.py measures the tract on its own outline and pads.py finds the
rectangles a building can stand on. This module takes a program — a data
center of so many megawatts, a distribution building of so many square feet,
a manufacturing plant, a solar array — and lays it out: the building blocks
on the pads with their truck courts, yards and parking, an on-site
substation cut from the free ground nearest the transmission corridor that
crosses the tract, detention sized to the impervious area and placed on the
free ground nearest the flood exclusion, a perimeter buffer, an access
drive from the road frontage, and the acres left over. The verdict says
whether the program fits, and where it does not, how much the pads hold at
this layout.

Every dimension is a planning rule of thumb written in PROGRAMS with its
basis; the layout is deterministic and greedy; nothing here is a site plan,
a civil design or a zoning determination, and every answer says so.
"""
from __future__ import annotations
import json, math, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import geometry, pads                                              # noqa: E402

SQM_PER_ACRE = 4046.8564224
SQFT_PER_M2 = 10.7639
FT_PER_M = 3.28084
ROAD_GAP_M = 20.0            # an internal drive between two blocks on a pad
END_APRON_M = 10.0           # a fire lane at a hall's short ends
DRIVE_W_M = 12.0             # a two-lane entrance drive with shoulders
SUB_SIDE_MIN_M = 60.0

PROGRAMS = {
    "data_center": {"label": "Data center", "param": "mw", "default": 150.0, "unit": "MW",
                    "hall_sqft_per_mw": 9000.0,        # halls with their electrical and mechanical support: about 9,000 sq ft of building per MW of critical load (hyperscale campuses run 7,000–11,000)
                    "hall_max_sqft": 300000.0,         # one hall at a time: 300,000 sq ft, about 300 × 1,000 ft
                    "hall_aspect": 3.0,                # long side over short side
                    "yard_depth_frac": 0.45,           # the generator and chiller yard along one long side, as a share of the hall's short side
                    "yard_sides": 1,
                    "parking_per_1000": 0.5,           # spaces per 1,000 sq ft; a campus staffs lightly
                    "sub_acres_per_mw": 0.03, "sub_acres_min": 3.0,   # an on-site 345/138 kV substation: about 3 acres plus 0.03 an MW (300 MW ≈ 12 acres with the switchyard)
                    "detention_frac": 0.12,            # detention at about 12% of the impervious area, a flat-site rule; the drainage engineer sizes it
                    "buffer_m": 30.0,                  # a 100 ft security and landscape buffer inside the line
                    "roads_frac": 0.08},
    "distribution": {"label": "Distribution building", "param": "sqft", "default": 1200000.0, "unit": "sq ft",
                     "hall_max_sqft": 1500000.0, "hall_aspect": 2.5, "yard_depth_frac": 0.0, "yard_sides": 2, "court_m": 56.0,   # 185 ft truck courts on both long sides for a cross-dock
                     "parking_per_1000": 1.0, "sub_acres_per_mw": 0.0, "sub_acres_min": 0.0, "detention_frac": 0.10, "buffer_m": 15.0, "roads_frac": 0.06},
    "manufacturing": {"label": "Manufacturing plant", "param": "sqft", "default": 500000.0, "unit": "sq ft",
                      "hall_max_sqft": 800000.0, "hall_aspect": 1.8, "yard_depth_frac": 0.0, "yard_sides": 1, "court_m": 37.0,   # a 120 ft shipping yard on one long side
                      "parking_per_1000": 1.5, "sub_acres_per_mw": 0.0, "sub_acres_min": 1.0, "detention_frac": 0.10, "buffer_m": 23.0, "roads_frac": 0.06,
                      "expansion_frac": 0.5},          # an expansion pad half the plant's footprint beside it, kept clear
    "solar": {"label": "Solar array", "param": "mwac", "default": None, "unit": "MWac",
              "acres_per_mwac": 6.5,                   # single-axis trackers at today's module efficiency: 6–8 acres an MWac
              "sub_acres_min": 3.0, "om_acres": 1.0, "laydown_acres": 5.0, "buffer_m": 15.0, "roads_frac": 0.04},
}
SPACE_M2 = 32.5              # a parking space with its aisle share: 350 sq ft


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _rect(cx: float, cy: float, w: float, h: float):
    from shapely.geometry import box
    return box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _nearest_point(free, target):
    """A point of `free` nearest `target` (a geometry), or free's centroid."""
    from shapely.ops import nearest_points
    if free is None or free.is_empty or target is None or target.is_empty:
        return free.centroid if free is not None and not free.is_empty else None
    return nearest_points(free, target)[0]


def _cut_square(free, acres: float, near, cell: float, label: str):
    """A square of `acres` on the free ground, from the largest free rectangle's
    corner nearest `near`; clipped to the free ground. (polygon, note)."""
    if free is None or free.is_empty or acres <= 0:
        return None, None
    side = max(SUB_SIDE_MIN_M, math.sqrt(acres * SQM_PER_ACRE))
    parts = [free] if free.geom_type == "Polygon" else [g for g in getattr(free, "geoms", []) if g.geom_type == "Polygon"]
    if not parts:
        return None, None
    # the piece nearest the target first, then the largest
    parts.sort(key=lambda g: (g.distance(near) if near is not None else 0.0, -g.area))
    for part in parts:
        r = pads.best_pad(part, cell, rotations=12)
        if r is None:
            continue
        pad, _acres, long_m, short_m, heading = r
        from shapely import affinity
        rot = affinity.rotate(pad, -heading, origin=pad.centroid)
        minx, miny, maxx, maxy = rot.bounds
        w = min(side, maxx - minx); h = min(side, maxy - miny)
        if w * h < 0.5 * side * side:
            continue
        # the corner nearest the target, in the pad's frame
        from shapely.ops import nearest_points
        tgt_pt = nearest_points(pad, near)[1] if near is not None and not near.is_empty else pad.centroid
        tgt = affinity.rotate(tgt_pt, -heading, origin=pad.centroid)
        cx = minx + w / 2 if abs(tgt.x - minx) <= abs(tgt.x - maxx) else maxx - w / 2
        cy = miny + h / 2 if abs(tgt.y - miny) <= abs(tgt.y - maxy) else maxy - h / 2
        sq = affinity.rotate(_rect(cx, cy, w, h), heading, origin=pad.centroid).intersection(free)
        if sq.is_empty:
            continue
        note = None if sq.area >= 0.9 * side * side else f"{label} is short of its {acres:,.1f} acres: {sq.area / SQM_PER_ACRE:,.1f} fit"
        return sq, note
    return None, f"no room for the {label}"


def layout(program: str, value: float | None, net_rings: list, lon0: float, lat0: float, *, frontage_lines: list | None = None,
           corridor_paths: list | None = None, excluded_rings: list | None = None) -> dict:
    """The concept, pure: from the net polygon rings (lon/lat), the frontage
    segments and corridor paths (lon/lat) and the excluded rings."""
    from shapely import affinity
    from shapely.geometry import LineString, MultiLineString
    from shapely.ops import unary_union
    P = PROGRAMS.get(program)
    if not P:
        return {"why_none": f"program must be one of {', '.join(PROGRAMS)}"}
    fwd, inv = geometry._tf(lon0, lat0)
    pieces = [geometry._apply(geometry.polygon(r), fwd) for r in net_rings or [] if geometry.polygon(r) is not None]
    if not pieces:
        return {"why_none": "no developable polygon"}
    net = unary_union(pieces)
    net_acres = net.area / SQM_PER_ACRE
    buffer_m = P["buffer_m"]
    zone = net.buffer(-buffer_m)
    elements: list[dict] = []; notes: list[str] = []
    placed = None
    front = unary_union([LineString(l) for l in (frontage_lines or []) if len(l) >= 2]) if frontage_lines else None
    front = geometry._apply(front, fwd) if front is not None and not front.is_empty else None
    corr = unary_union([LineString(l) for l in (corridor_paths or []) if len(l) >= 2]) if corridor_paths else None
    corr = geometry._apply(corr, fwd) if corr is not None and not corr.is_empty else None
    excl = unary_union([geometry._apply(geometry.polygon(r), fwd) for r in excluded_rings or [] if geometry.polygon(r) is not None]) if excluded_rings else None
    access_pt = _nearest_point(net.boundary, front) if front is not None else None
    cell = 5.0 if net.area / 25.0 <= pads.MAX_CELLS else 5.0 * math.sqrt(net.area / 25.0 / pads.MAX_CELLS)

    def add(kind, label, geom, **extra):
        nonlocal placed
        if geom is None or geom.is_empty:
            return None
        g = geom.intersection(zone) if kind not in ("buffer", "drive") else geom
        if g.is_empty:
            return None
        placed = g if placed is None else unary_union([placed, g])
        e = {"kind": kind, "label": label, "acres": round(g.area / SQM_PER_ACRE, 2), "sqft": round(g.area * SQFT_PER_M2), "rings": geometry._rings_of(geometry._apply(g, inv))}
        e.update(extra)
        elements.append(e)
        return g

    if program == "solar":
        return _solar(P, value, net, zone, net_acres, buffer_m, corr, cell, add, elements, notes, fwd, inv, access_pt, front)

    # the program's building area
    if program == "data_center":
        mw = _num(value) or P["default"]
        asked_sqft = mw * P["hall_sqft_per_mw"]
        params = {"mw": mw}
    else:
        asked_sqft = _num(value) or P["default"]
        params = {"sqft": asked_sqft}
    n_halls = max(1, math.ceil(asked_sqft / P["hall_max_sqft"]))
    hall_sqft = asked_sqft / n_halls
    # the pads at this program's buffer
    pd = pads.generate(net_rings, lon0, lat0, setback_m=buffer_m, min_pad_acres=1.0, max_pads=8)
    pad_polys = []
    for x in pd.get("pads") or []:
        pg = geometry._apply(geometry.polygon([x["rings"][0]] + x["rings"][1:]), fwd)
        pad_polys.append((pg, x["heading_deg"], x["acres"]))
    # the block a hall needs: hall + court/yard bands on its long sides + end aprons + parking on one short end
    court = P.get("court_m") or 0.0
    placed_sqft = 0.0; halls_placed = 0; free_pads = [(pg, h) for pg, h, _ in pad_polys]
    hall_dims = None
    for i in range(n_halls):
        hall_m2 = hall_sqft / SQFT_PER_M2
        short = math.sqrt(hall_m2 / P["hall_aspect"]); long = hall_m2 / short
        yard = P["yard_depth_frac"] * short if P["yard_depth_frac"] else court
        band = yard * P["yard_sides"]
        parking_m2 = (hall_sqft / 1000.0) * P["parking_per_1000"] * SPACE_M2
        park_depth = 0.0
        need_long, need_short = long + 2 * END_APRON_M, short + band
        done = False
        for j, (pg, h) in enumerate(free_pads):
            rot = affinity.rotate(pg, -h, origin=pg.centroid)
            minx, miny, maxx, maxy = rot.bounds
            pl, ps = maxx - minx, maxy - miny
            flip = False
            if not (pl >= need_long and ps >= need_short):
                if pl >= need_short and ps >= need_long:
                    flip = True
                else:
                    continue
            bl, bs = (need_short, need_long) if flip else (need_long, need_short)
            # the block at the pad end nearest the access point
            tgt = affinity.rotate(access_pt, -h, origin=pg.centroid) if access_pt is not None else rot.centroid
            cx = minx + bl / 2 if abs(tgt.x - minx) <= abs(tgt.x - maxx) else maxx - bl / 2
            cy = miny + bs / 2 if abs(tgt.y - miny) <= abs(tgt.y - maxy) else maxy - bs / 2
            # inside the block: parking at the access end, then the hall with its bands
            ax = 1 if cx == minx + bl / 2 else -1          # +1: the block grows to the right of the access end
            if not flip:
                px = cx - ax * (bl / 2 - park_depth / 2)
                hx = cx + ax * (park_depth / 2) if park_depth else cx
                park = _rect(px, cy, park_depth, bs) if park_depth > 1 else None
                hall = _rect(hx, cy + (band / 2 if P["yard_sides"] == 1 else 0), long, short)
                yards = []
                if yard > 0:
                    yards.append(_rect(hx, cy - bs / 2 + yard / 2, long, yard))
                    if P["yard_sides"] == 2:
                        yards.append(_rect(hx, cy + bs / 2 - yard / 2, long, yard))
            else:
                ay = 1 if cy == miny + bs / 2 else -1
                py = cy - ay * (bs / 2 - park_depth / 2)
                hy = cy + ay * (park_depth / 2) if park_depth else cy
                park = _rect(cx, py, bl, park_depth) if park_depth > 1 else None
                hall = _rect(cx + (band / 2 if P["yard_sides"] == 1 else 0), hy, short, long)
                yards = []
                if yard > 0:
                    yards.append(_rect(cx - bl / 2 + yard / 2, hy, yard, long))
                    if P["yard_sides"] == 2:
                        yards.append(_rect(cx + bl / 2 - yard / 2, hy, yard, long))
            back = lambda g: affinity.rotate(g, h, origin=pg.centroid)
            add("building", f"{P['label']} {i + 1}" if n_halls > 1 else P["label"], back(hall), dims_ft=[round(long * FT_PER_M), round(short * FT_PER_M)], heading_deg=round(h, 1))
            for k, y in enumerate(yards):
                add("yard", "Truck court" if court else "Generator and mechanical yard", back(y))
            placed_sqft += hall_sqft; halls_placed += 1; hall_dims = [round(long * FT_PER_M), round(short * FT_PER_M)]
            # what is left of the pad past the block and a drive
            block = back(_rect(cx, cy, bl, bs)).buffer(ROAD_GAP_M)
            rest = pg.difference(block)
            if rest.geom_type != "Polygon":
                sub = [g for g in getattr(rest, "geoms", []) if g.geom_type == "Polygon"]
                rest = max(sub, key=lambda g: g.area) if sub else rest
            # parking beside the hall, on the free ground nearest the access end
            if parking_m2 > 1:
                free = zone.difference(placed.buffer(ROAD_GAP_M)) if placed is not None else zone
                pk, note = _cut_square(free, parking_m2 / SQM_PER_ACRE, access_pt if access_pt is not None else back(hall), cell, "parking")
                if pk is not None:
                    add("parking", "Parking", pk, spaces=round(parking_m2 / SPACE_M2))
                    rest = rest.difference(pk.buffer(ROAD_GAP_M))
                    if rest.geom_type != "Polygon":
                        sub = [g for g in getattr(rest, "geoms", []) if g.geom_type == "Polygon"]
                        rest = max(sub, key=lambda g: g.area) if sub else rest
                if note:
                    notes.append(note)
            # the remainder is not a rectangle: the next block goes on the largest rectangle left in it
            nxt = pads.best_pad(rest, cell, rotations=12) if not rest.is_empty else None
            free_pads[j] = (nxt[0], nxt[4]) if nxt else (rest.buffer(0).intersection(rest.centroid.buffer(0)), h)
            done = True
            break
        if not done:
            break
    if halls_placed < n_halls:
        # what the pads would hold: the largest pad's block capacity at this program's aspect
        caps = []
        for pg, h, a in pad_polys:
            rot = affinity.rotate(pg, -h, origin=pg.centroid); minx, miny, maxx, maxy = rot.bounds
            pl, ps = maxx - minx, maxy - miny
            short = (ps / (1 + P["yard_depth_frac"] * P["yard_sides"])) if P["yard_depth_frac"] else max(0.0, ps - court * P["yard_sides"])
            long = max(0.0, pl - 2 * END_APRON_M)
            long = min(long, short * P["hall_aspect"])                       # a hall keeps its proportions
            caps.append(min(long * short, P["hall_max_sqft"] / SQFT_PER_M2) * SQFT_PER_M2)
        notes.append(f"the program does not fit: {halls_placed} of {n_halls} building{'s' if n_halls != 1 else ''} placed ({placed_sqft:,.0f} of {asked_sqft:,.0f} sq ft); "
                     f"the largest pad holds a {P['label'].lower()} of about {max(caps) if caps else 0:,.0f} sq ft at this layout, all pads together about {sum(caps):,.0f}")
    # expansion pad (manufacturing)
    if P.get("expansion_frac") and halls_placed and elements:
        b = [e for e in elements if e["kind"] == "building"][0]
        bg = geometry._apply(geometry.polygon(b["rings"][0]), fwd)
        free = zone.difference(placed.buffer(ROAD_GAP_M)) if placed is not None else zone
        exp, note = _cut_square(free, b["acres"] * P["expansion_frac"], bg, cell, "expansion pad")
        if exp is not None:
            add("expansion", "Future expansion (kept clear)", exp)
        if note:
            notes.append(note)
    # substation
    sub_acres = max(P.get("sub_acres_min") or 0.0, (P.get("sub_acres_per_mw") or 0.0) * (params.get("mw") or 0.0))
    if sub_acres > 0:
        free = zone.difference(placed.buffer(ROAD_GAP_M)) if placed is not None else zone
        sub, note = _cut_square(free, sub_acres, corr if corr is not None else (front if front is not None else zone.centroid), cell, "substation")
        if sub is not None:
            add("substation", "On-site substation" + (" by the transmission corridor" if corr is not None else ""), sub)
        if note:
            notes.append(note)
    # detention at a share of the impervious area
    imperv = sum(e["acres"] for e in elements if e["kind"] in ("building", "yard", "parking", "substation"))
    roads_acres = imperv * P["roads_frac"]
    det_acres = (imperv + roads_acres) * P["detention_frac"]
    if det_acres > 0:
        free = zone.difference(placed.buffer(ROAD_GAP_M)) if placed is not None else zone
        det, note = _cut_square(free, det_acres, excl if excl is not None else (front if front is not None else zone.centroid), cell, "detention")
        if det is not None:
            add("detention", "Detention" + (" beside the flood exclusion" if excl is not None else ""), det)
        if note:
            notes.append(note)
    # the drive from the frontage
    _drive(add, front, access_pt, elements, fwd, notes)
    # the buffer ring
    ring = net.difference(zone)
    if not ring.is_empty:
        add("buffer", f"Perimeter buffer ({buffer_m * FT_PER_M:,.0f} ft)", ring)
    remaining = zone.difference(placed) if placed is not None else zone
    tot = {"net_acres": round(net_acres, 2), "building_sqft_asked": round(asked_sqft), "building_sqft_placed": round(placed_sqft), "buildings": halls_placed, "buildings_asked": n_halls,
           "building_dims_ft": hall_dims, "impervious_acres": round(imperv, 2), "internal_roads_acres": round(roads_acres, 2), "detention_acres": round(det_acres, 2),
           "substation_acres": round(sub_acres, 2), "buffer_acres": round(ring.area / SQM_PER_ACRE, 2), "remaining_acres": round(remaining.area / SQM_PER_ACRE, 2),
           "coverage": round(sum(e["acres"] for e in elements if e["kind"] == "building") / net_acres, 3) if net_acres else None}
    fits = halls_placed >= n_halls
    verdict = (f"{P['label']}{' ' + _fmt_param(P, params) if params else ''} fits: {halls_placed} building{'s' if halls_placed != 1 else ''} of {placed_sqft / halls_placed if halls_placed else 0:,.0f} sq ft"
               + (f" ({hall_dims[0]:,} × {hall_dims[1]:,} ft)" if hall_dims else "") + f", {tot['remaining_acres']:,.1f} acres left over" if fits
               else f"{P['label']}{' ' + _fmt_param(P, params) if params else ''} does not fit at this layout")
    return {"program": program, "label": P["label"], "params": params, "elements": elements, "totals": tot, "fits": fits, "verdict": verdict, "notes": notes + _NOTES,
            "pads_used": len(pad_polys), "buffer_m": buffer_m}


def _fmt_param(P: dict, params: dict) -> str:
    if "mw" in params:
        return f"of {params['mw']:,.0f} MW"
    if "sqft" in params:
        return f"of {params['sqft']:,.0f} sq ft"
    return ""


def _drive(add, front, access_pt, elements, fwd, notes):
    from shapely.geometry import LineString
    if not elements:
        return
    if access_pt is None:
        notes.append("no mapped road frontage: the drive is not drawn — access is by easement or a private road the survey settles")
        return
    target = None
    for kind in ("parking", "building", "substation", "yard"):
        cand = [e for e in elements if e["kind"] == kind]
        if cand:
            target = geometry._apply(geometry.polygon(cand[0]["rings"][0]), fwd); break
    if target is None:
        return
    from shapely.ops import nearest_points
    a, b = nearest_points(access_pt, target)
    ln = LineString([a, b])
    if ln.length < 1:
        return
    add("drive", f"Entrance drive from the road frontage ({ln.length * FT_PER_M:,.0f} ft)", ln.buffer(DRIVE_W_M / 2.0), length_ft=round(ln.length * FT_PER_M))


def _solar(P, value, net, zone, net_acres, buffer_m, corr, cell, add, elements, notes, fwd, inv, access_pt, front):
    from shapely.ops import unary_union

    def used():
        polys = [geometry._apply(geometry.polygon(r), fwd) for e in elements for r in e["rings"] if geometry.polygon(r) is not None]
        return unary_union(polys) if polys else None
    sub, note = _cut_square(zone, P["sub_acres_min"], corr if corr is not None else zone.centroid, cell, "substation and point of interconnection")
    if sub is not None:
        add("substation", "Substation and point of interconnection" + (" by the transmission corridor" if corr is not None else ""), sub)
    if note:
        notes.append(note)
    u = used()
    free = zone.difference(u.buffer(ROAD_GAP_M)) if u is not None else zone
    om, _ = _cut_square(free, P["om_acres"] + P["laydown_acres"], access_pt if access_pt is not None else free.centroid, cell, "O&M yard and laydown")
    if om is not None:
        add("yard", "O&M building and laydown", om)
    u = used()
    arrays = zone.difference(u.buffer(ROAD_GAP_M)) if u is not None else zone
    roads = arrays.area * P["roads_frac"]
    array_acres = (arrays.area - roads) / SQM_PER_ACRE
    mwac = array_acres / P["acres_per_mwac"]
    asked = _num(value)
    if asked and asked < mwac:
        anchor = None
        for e in elements:
            if e["kind"] == "substation":
                anchor = geometry._apply(geometry.polygon(e["rings"][0]), fwd).centroid
        arrays = _keep_share(arrays, asked / mwac, anchor or arrays.centroid)
        array_acres = arrays.area * (1 - P["roads_frac"]) / SQM_PER_ACRE; mwac = asked
    add("array", f"Solar arrays ({P['acres_per_mwac']:g} acres an MWac)", arrays, mwac=round(mwac, 1))
    ring = net.difference(zone)
    if not ring.is_empty:
        add("buffer", f"Perimeter buffer ({buffer_m * FT_PER_M:,.0f} ft)", ring)
    left = zone.difference(used()) if elements else zone
    tot = {"net_acres": round(net_acres, 2), "array_acres": round(array_acres, 1), "mwac": round(mwac, 1), "internal_roads_acres": round(roads / SQM_PER_ACRE, 2),
           "substation_acres": round(P["sub_acres_min"], 2), "buffer_acres": round(ring.area / SQM_PER_ACRE, 2), "remaining_acres": round(left.area / SQM_PER_ACRE, 2)}
    fits = not asked or asked <= mwac + 0.05
    verdict = (f"Solar array of about {mwac:,.0f} MWac on {array_acres:,.0f} acres of arrays" + (f" (asked {asked:,.0f} MWac)" if asked else "")) if fits else \
              f"A {asked:,.0f} MWac array does not fit: about {mwac:,.0f} MWac on {array_acres:,.0f} acres at {P['acres_per_mwac']:g} acres an MWac"
    return {"program": "solar", "label": P["label"], "params": {"mwac": asked or round(mwac, 1)}, "elements": elements, "totals": tot, "fits": fits, "verdict": verdict,
            "notes": notes + _NOTES, "buffer_m": buffer_m}


def _keep_share(arrays, share: float, anchor):
    """The part of the array ground nearest `anchor`, a share of its area, by a sweep of increasing radius."""
    if share >= 1 or arrays.is_empty:
        return arrays
    lo, hi = 0.0, max(arrays.bounds[2] - arrays.bounds[0], arrays.bounds[3] - arrays.bounds[1]) * 2
    target = arrays.area * share
    for _ in range(30):
        mid = (lo + hi) / 2
        if arrays.intersection(anchor.buffer(mid)).area < target:
            lo = mid
        else:
            hi = mid
    return arrays.intersection(anchor.buffer(hi))


_NOTES = ["CONCEPTUAL — a program placed on the measured ground by planning rules of thumb, not a site plan: no civil design, no grading, no utility routing, no zoning, "
          "setback or coverage determination, no fire-access review. The pads carry the geometry's limits (the outline is the district's drawing; the flood zones, wetlands "
          "and easements are maps, not surveys).",
          "The layout is greedy and deterministic — the largest pad first, the block at the end nearest the road, the substation by the transmission corridor, detention by the "
          "flood ground; an engineer will find more roof with a different split."]


def build(county: str, apn: str, program: str, value: float | None, root: str | None = None, g: dict | None = None) -> dict | None:
    """The concept for the parcel from its cached geometry; None without a complete measurement."""
    g = g or geometry.cached(county, apn, root)
    if not g or not g.get("complete") or g.get("net_developable_acres") is None:
        return None
    rings = g.get("net_rings") or []
    lons = [c[0] for poly in rings for c in poly[0]]; lats = [c[1] for poly in rings for c in poly[0]]
    if not lons:
        return {"why_none": "no developable polygon"}
    t0 = time.time()
    out = layout(program, value, rings, (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2,
                 frontage_lines=[l for f in g.get("frontage") or [] for l in f.get("lines") or []],
                 corridor_paths=[l for c in g.get("crossings") or [] if c.get("kind") == "transmission" for l in c.get("path") or []],
                 excluded_rings=[poly for poly in g.get("excluded_rings") or []])
    out["seconds"] = round(time.time() - t0, 1); out["county"] = county; out["apn"] = apn
    return out


def features(c: dict) -> dict:
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {k: v for k, v in e.items() if k != "rings"}, "geometry": {"type": "MultiPolygon", "coordinates": e["rings"]}} for e in c.get("elements") or []]}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="a program laid out on a measured parcel")
    ap.add_argument("county"); ap.add_argument("apn"); ap.add_argument("program", choices=list(PROGRAMS)); ap.add_argument("--value", type=float)
    a = ap.parse_args()
    c = build(a.county, a.apn, a.program, a.value)
    if not c:
        print("no complete geometry cached — open the site page first"); sys.exit(1)
    print(c.get("verdict") or c.get("why_none"))
    for e in c.get("elements") or []:
        print(f"  {e['kind']:<11} {e['acres']:>8,.2f} ac  {e['label']}")
    print(json.dumps(c.get("totals"), indent=1)); print(c.get("notes")); print(f"{c.get('seconds')}s")

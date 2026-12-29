"""
pads — the Buildable Pad Generator: the largest contiguous developable pads
inside the parcel after its constraints.

geometry.py leaves the net developable polygon — the outline less the
floodway, the floodplain, the wetlands, the steep ground and the corridors.
This module answers the next question a developer asks: how big a building
can stand on it? For every contiguous piece of the net, inset by a setback,
it finds the largest inscribed rectangle at any orientation — the piece is
rasterised at a few metres, rotated through 36 headings, and the largest
rectangle of free cells is found by the histogram method — then takes the
pad out with a separation strip and looks for the next, until the pads get
small. The answer reads "largest pad 174 acres, 1,900 × 3,990 ft; second
12 acres"; every pad carries its polygon for the map and the concept.

A pad is a rectangle of ground with nothing mapped against it. It is not a
graded site: the geotechnical read, the drainage design, the fire lanes and
a jurisdiction's setbacks and coverage limits all take from it, and the
notes say so.
"""
from __future__ import annotations
import json, math, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import geometry                                                    # noqa: E402

SQM_PER_ACRE = 4046.8564224
FT_PER_M = 3.28084
SETBACK_M = 10.0          # a building line off the net's edge — a drainage strip, a fence line, a perimeter road
GAP_M = 15.0              # the strip between one pad and the next — a fire lane, a swale
MIN_PAD_ACRES = 2.0       # below this a rectangle is a lot, not a pad
MAX_PADS = 6
ROTATIONS = 36            # every 5°
CELL_M = 5.0
MAX_CELLS = 90_000        # the raster is coarsened past this so a 5,000-acre tract still answers in seconds
MIN_SIDE_M = 30.0         # a pad narrower than this is a strip


def _largest_rect(free) -> tuple[int, int, int, int, int] | None:
    """The largest rectangle of True cells: (area, row0, col0, rows, cols).
    Heights by column, the largest rectangle under each row's histogram by
    the stack method — O(rows × cols)."""
    import numpy as np
    if free.size == 0 or not free.any():
        return None
    h = np.zeros(free.shape[1], dtype=np.int32)
    best = None
    for r in range(free.shape[0]):
        h = np.where(free[r], h + 1, 0)
        hl = h.tolist()
        stack: list[int] = []
        for i in range(len(hl) + 1):
            cur = hl[i] if i < len(hl) else 0
            while stack and hl[stack[-1]] >= cur:
                top = stack.pop()
                height = hl[top]
                left = stack[-1] + 1 if stack else 0
                width = i - left
                area = height * width
                if height and width and (best is None or area > best[0]):
                    best = (area, r - height + 1, left, height, width)
            stack.append(i)
    return best


def _rotate(geom, deg: float, origin):
    from shapely import affinity
    return affinity.rotate(geom, deg, origin=origin, use_radians=False)


def _mask(geom, cell: float):
    """(mask, x0, y0) — True where the cell centre lies inside geom."""
    import numpy as np
    import rasterio.features
    from rasterio.transform import from_origin
    minx, miny, maxx, maxy = geom.bounds
    w = max(1, int(math.ceil((maxx - minx) / cell)))
    hgt = max(1, int(math.ceil((maxy - miny) / cell)))
    tr = from_origin(minx, maxy, cell, cell)
    m = rasterio.features.geometry_mask([geom.__geo_interface__], out_shape=(hgt, w), transform=tr, invert=True, all_touched=False)
    return m, minx, maxy, tr


def best_pad(piece, cell: float, rotations: int = ROTATIONS):
    """The largest inscribed rectangle of `piece` (local metres) over the
    headings: (polygon, acres, long_m, short_m, heading_deg) or None."""
    import numpy as np
    from shapely.geometry import box
    if piece.is_empty or piece.area < MIN_PAD_ACRES * SQM_PER_ACRE:
        return None
    origin = piece.centroid
    best = None
    for k in range(rotations):
        deg = 180.0 * k / rotations
        rot = _rotate(piece, -deg, origin) if deg else piece
        m, x0, y1, tr = _mask(rot, cell)
        r = _largest_rect(m)
        if r is None:
            continue
        area, r0, c0, rows, cols = r
        side_a, side_b = rows * cell, cols * cell
        if min(side_a, side_b) < MIN_SIDE_M:
            continue
        if best is None or area > best[0]:
            best = (area, deg, r0, c0, rows, cols, x0, y1)
    if best is None:
        return None
    area, deg, r0, c0, rows, cols, x0, y1 = best
    rect = box(x0 + c0 * cell, y1 - (r0 + rows) * cell, x0 + (c0 + cols) * cell, y1 - r0 * cell)
    pad = _rotate(rect, deg, origin) if deg else rect
    long_m, short_m = max(rows, cols) * cell, min(rows, cols) * cell
    heading = (deg + (90.0 if rows > cols else 0.0)) % 180.0          # the long axis's bearing from east, counter-clockwise
    return pad, pad.area / SQM_PER_ACRE, long_m, short_m, heading


def generate(net_rings: list, lon0: float, lat0: float, *, setback_m: float = SETBACK_M, gap_m: float = GAP_M, max_pads: int = MAX_PADS,
             min_pad_acres: float = MIN_PAD_ACRES, cell_m: float = CELL_M, rotations: int = ROTATIONS) -> dict:
    """Pads for the net polygon(s): pure, from rings in lon/lat."""
    from shapely.ops import unary_union
    fwd, inv = geometry._tf(lon0, lat0)
    pieces = []
    for rings in net_rings or []:
        g = geometry.polygon(rings)
        if g is not None:
            pieces.append(geometry._apply(g, fwd))
    if not pieces:
        return {"pads": [], "pieces": [], "why_none": "no developable polygon"}
    net = unary_union(pieces)
    parts = [net] if net.geom_type == "Polygon" else [g for g in getattr(net, "geoms", []) if g.geom_type == "Polygon"]
    parts.sort(key=lambda g: -g.area)
    total_cells = sum(g.area for g in parts) / (cell_m * cell_m)
    cell = cell_m if total_cells <= MAX_CELLS else cell_m * math.sqrt(total_cells / MAX_CELLS)
    cell = round(cell, 1)
    pads = []
    piece_rows = []
    for pi, part in enumerate(parts, 1):
        piece_rows.append({"piece": pi, "acres": round(part.area / SQM_PER_ACRE, 2), "pads": 0})
        work = part.buffer(-setback_m)
        if work.is_empty:
            continue
        for _ in range(max_pads - len(pads)):
            r = best_pad(work, cell, rotations)
            if r is None or r[1] < min_pad_acres:
                break
            pad, acres, long_m, short_m, heading = r
            pads.append({"piece": pi, "acres": round(acres, 2), "long_ft": round(long_m * FT_PER_M), "short_ft": round(short_m * FT_PER_M),
                         "long_m": round(long_m), "short_m": round(short_m), "heading_deg": round(heading, 1),
                         "rings": geometry._rings_of(geometry._apply(pad, inv))[0], "centroid": list(geometry._apply(pad.centroid, inv).coords[0])})
            piece_rows[-1]["pads"] += 1
            work = work.difference(pad.buffer(gap_m))
            if work.is_empty:
                break
            if work.geom_type != "Polygon":
                sub = [g for g in getattr(work, "geoms", []) if g.geom_type == "Polygon"]
                if not sub:
                    break
                work = max(sub, key=lambda g: g.area)
        if len(pads) >= max_pads:
            break
    pads.sort(key=lambda p: -p["acres"])
    for i, p in enumerate(pads, 1):
        p["rank"] = i
    net_acres = net.area / SQM_PER_ACRE
    return {"pads": pads, "pieces": piece_rows, "net_acres": round(net_acres, 2), "pads_acres": round(sum(p["acres"] for p in pads), 2),
            "pads_share": round(sum(p["acres"] for p in pads) / net_acres, 3) if net_acres else None,
            "setback_m": setback_m, "gap_m": gap_m, "cell_m": cell, "rotations": rotations, "min_pad_acres": min_pad_acres,
            "basis": f"the largest inscribed rectangle of each developable piece at any heading, {setback_m:.0f} m inside its edge, {gap_m:.0f} m between pads, on a {cell:g} m grid",
            "notes": ["A pad is a rectangle of ground with nothing mapped against it — not a graded site: the geotechnical read, drainage, fire lanes, parking and a jurisdiction's "
                      "setbacks and coverage limits all take from it; the site concept lays those out.",
                      "Pads are found greedily, the largest first; a plan that splits the ground differently can fit more roof."]}


# --------------------------------------------------------------------- cache --

def paths(county: str, apn: str, root: str | None = None) -> str:
    p = geometry.paths(county, apn, root)
    return p[:-5] + ".pads.json"


def cached(county: str, apn: str, root: str | None = None) -> dict | None:
    p = paths(county, apn, root)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def build(county: str, apn: str, root: str | None = None, g: dict | None = None) -> dict | None:
    """Pads for the parcel from its cached (complete) geometry; cached beside it."""
    g = g or geometry.cached(county, apn, root)
    if not g or not g.get("complete") or g.get("net_developable_acres") is None:
        return None
    hit = cached(county, apn, root)
    if hit and hit.get("geometry_measured") == g.get("measured") and hit.get("version") == 1:
        return hit
    rings = g.get("net_rings") or []
    lons = [c[0] for poly in rings for c in poly[0]]; lats = [c[1] for poly in rings for c in poly[0]]
    if not lons:
        out = {"pads": [], "pieces": [], "why_none": "no developable polygon"}
    else:
        t0 = time.time()
        out = generate(rings, (min(lons) + max(lons)) / 2, (min(lats) + max(lats)) / 2)
        out["seconds"] = round(time.time() - t0, 1)
    out["county"] = county; out["apn"] = apn; out["geometry_measured"] = g.get("measured"); out["version"] = 1; out["built"] = time.strftime("%Y-%m-%d")
    p = paths(county, apn, root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(out, fh)
    os.replace(p + ".tmp", p)
    return out


def summary(p: dict) -> dict:
    """The site payload's block: the pads without their rings, and of the day of somebody's first look the month."""
    return {**{k: v for k, v in p.items() if k not in ("pads", "geometry_measured")},
            "built": str(p.get("built") or "")[:7],
            "pads": [{k: v for k, v in x.items() if k != "rings"} for x in p.get("pads") or []]}


def facts(p: dict) -> list[str]:
    if not p or p.get("why_none"):
        return []
    pads = p.get("pads") or []
    if not pads:
        return [f"no buildable pad of {p.get('min_pad_acres', MIN_PAD_ACRES):,.0f} acres or more fits inside the developable ground {p.get('setback_m', SETBACK_M):,.0f} m off its edge"]
    first = pads[0]
    line = f"largest buildable pad {first['acres']:,.1f} acres, {first['long_ft']:,} × {first['short_ft']:,} ft"
    if len(pads) > 1:
        line += "; " + "; ".join(f"{'second' if i == 2 else 'third' if i == 3 else f'{i}th'} {x['acres']:,.1f} acres ({x['long_ft']:,} × {x['short_ft']:,} ft)" for i, x in enumerate(pads[1:], 2))
    line += f" — {p.get('pads_acres', 0):,.1f} acres of pad on {p.get('net_acres', 0):,.1f} developable ({(p.get('pads_share') or 0) * 100:.0f}%), rectangles at any heading {p.get('setback_m', SETBACK_M):,.0f} m inside the developable edge; not a graded site"
    return [line]


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="the largest buildable pads on a measured parcel")
    ap.add_argument("county"); ap.add_argument("apn"); ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    if a.refresh and os.path.exists(paths(a.county, a.apn)):
        os.remove(paths(a.county, a.apn))
    out = build(a.county, a.apn)
    if not out:
        print("no complete geometry cached — open the site page first"); sys.exit(1)
    print(json.dumps(summary(out), indent=1)[:2500])
    for f in facts(out):
        print(" -", f)

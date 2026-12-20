"""A vertical cross-section through a scene (brief section 11): the wells within a corridor either side of a line,
projected onto the vertical plane through it, with their perforated intervals and landings; the interpolated tops of
the formation surfaces sampled along the line; and where the line crosses the tract lines of the Commission's survey
drawing and the property's edge.

A research and screening drawing. Each well's part inside the corridor is clipped to it and projected onto the plane,
and its distance off the plane is kept with every point and said on the drawing. A path's geometry class goes with
it: an approximate path is built from the records with estimated parts, a planned one was permitted and never
drilled. The tops are interpolated between the tops filed by nearby wells. The tract lines are the survey drawing's,
which says nothing of ownership. Nothing here is a geological interpretation, an anti-collision study or a design.

The line is given in the scene's frame: feet east and north of its origin. Depths are elevations, feet above mean
sea level as the filings give them, with the depth below the scene's ground beside them.
"""

from __future__ import annotations

import csv
import html
import io
import math
import textwrap

from . import formations as F, screen as SCR

IS_NOT = ("a research and screening section: each well's part within the corridor projected onto the plane, with its "
          "distance off it; tops interpolated between the tops filed by nearby wells; tract lines from the "
          "Commission's survey drawing, which says nothing of ownership; not a geological interpretation, an "
          "anti-collision study or an engineering design")
GEOMETRY = {"A": "surveyed", "B": "approximate: built from the records, its estimated parts included",
            "C": "a location only: no path is drawn under ground", "D": "planned: permitted, not drilled"}
MIN_LEN_FT, MAX_LEN_FT = 200.0, 80000.0
MIN_CORRIDOR_FT, MAX_CORRIDOR_FT = 100.0, 10000.0
REACH_FT = 200000.0


def _num(v, what: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{what} is a number of feet") from None
    if not math.isfinite(f) or abs(f) > REACH_FT:
        raise ValueError(f"{what} lies within {REACH_FT:,.0f} ft of the scene's origin")
    return f


def line_from(ax, ay, bx, by) -> dict:
    """A section line from A to B in the scene's frame, or ValueError."""
    a = [_num(ax, "A's easting"), _num(ay, "A's northing")]
    b = [_num(bx, "B's easting"), _num(by, "B's northing")]
    n = math.hypot(b[0] - a[0], b[1] - a[1])
    if n < MIN_LEN_FT:
        raise ValueError(f"a section line is at least {MIN_LEN_FT:,.0f} ft long")
    if n > MAX_LEN_FT:
        raise ValueError(f"a section line is at most {MAX_LEN_FT:,.0f} ft long")
    az = math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360
    return {"a": [round(a[0], 1), round(a[1], 1)], "b": [round(b[0], 1), round(b[1], 1)],
            "length_ft": round(n, 1), "azimuth_deg": round(az, 1)}


def _axes(line: dict) -> tuple:
    (ax, ay), (bx, by) = line["a"], line["b"]
    n = math.hypot(bx - ax, by - ay)
    return ax, ay, (bx - ax) / n, (by - ay) / n, n


def project(p, line: dict) -> tuple[float, float]:
    """A point's distance along the line from A, and its distance off it: positive to the right looking from A to B."""
    ax, ay, ux, uy, _ = _axes(line)
    dx, dy = p[0] - ax, p[1] - ay
    return dx * ux + dy * uy, dx * uy - dy * ux


def _clip(s0, o0, s1, o1, n, h):
    """The part of a segment, as parameters (t0, t1), inside the corridor 0 <= s <= n, |off| <= h (Liang-Barsky)."""
    t0, t1, ds, do = 0.0, 1.0, s1 - s0, o1 - o0
    for p, q in ((-ds, s0), (ds, n - s0), (-do, o0 + h), (do, h - o0)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return None
            t0 = max(t0, r)
        else:
            if r < t0:
                return None
            t1 = min(t1, r)
    return (t0, t1) if t1 >= t0 else None


def pieces(path, line: dict, half_ft: float) -> list[list[list[float]]]:
    """A path's parts inside the corridor, each a run of [along, elevation, off] in feet."""
    *_, n = _axes(line)
    pts = [(*project(p, line), float(p[2])) for p in path or []]
    out: list = []
    cur: list = []
    for (s0, o0, z0), (s1, o1, z1) in zip(pts, pts[1:]):
        c = _clip(s0, o0, s1, o1, n, half_ft)
        if c is None:
            if cur:
                out.append(cur)
                cur = []
            continue
        a, b = ([s0 + t * (s1 - s0), z0 + t * (z1 - z0), o0 + t * (o1 - o0)] for t in c)
        if cur and abs(cur[-1][0] - a[0]) < 1e-6 and abs(cur[-1][1] - a[1]) < 1e-6:
            cur.append(b)
        else:
            if cur:
                out.append(cur)
            cur = [a, b]
        if c[1] < 1:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [[[round(v, 1) for v in p] for p in run] for run in out]


def _intervals(line: dict, rings) -> list[tuple[float, float]]:
    """Where the line runs inside a polygon, as (from, to) in feet along it."""
    from shapely.geometry import LineString, Polygon

    ls, poly = LineString([line["a"], line["b"]]), Polygon(rings[0], rings[1:]).buffer(0)
    geo = ls.intersection(poly)
    parts = getattr(geo, "geoms", [geo])
    out = []
    for g in parts:
        if g.is_empty or g.geom_type != "LineString":
            continue
        s = sorted(project(c, line)[0] for c in (g.coords[0], g.coords[-1]))
        if s[1] - s[0] >= 1:
            out.append((round(s[0], 1), round(s[1], 1)))
    return sorted(out)


def _tops(sc: dict, line: dict) -> list[dict]:
    ax, ay, ux, uy, n = _axes(line)
    k = max(2, min(400, int(n // max(50.0, n / 300)) + 1))
    out = []
    surfaces = ((sc.get("formations") or {}).get("surfaces")) or {}
    order = [u for u in F.MIDLAND_ORDER if u in surfaces] + [u for u in surfaces if u not in F.MIDLAND_ORDER]
    for unit in order:
        s = surfaces[unit]
        pts = []
        for i in range(k):
            d = n * i / (k - 1)
            z = F.surface_at(s, ax + ux * d, ay + uy * d)
            pts.append([round(d, 1), None if z is None else round(z, 1)])
        if any(p[1] is not None for p in pts):
            out.append({"unit": unit, "color": s.get("color"),
                        "cross_validation_mae_ft": (s.get("cross_validation") or {}).get("mae_ft"), "points": pts})
    return out


def section(sc: dict, line: dict, corridor_ft, tracts: list | None = None) -> dict:
    """The section along line through scene sc: the wells within corridor_ft (its whole width) of it, the tops, the
    tracts and the property, with what the drawing is not."""
    w_ft = _num(corridor_ft, "the corridor")
    if not MIN_CORRIDOR_FT <= w_ft <= MAX_CORRIDOR_FT:
        raise ValueError(f"the corridor is from {MIN_CORRIDOR_FT:,.0f} to {MAX_CORRIDOR_FT:,.0f} ft wide")
    half = w_ft / 2
    *_, n = _axes(line)
    ground = sc.get("ground_ft")
    wells = []
    for w in sc.get("wells") or []:
        cls = w.get("class")
        runs = pieces(w.get("path"), line, half)
        row = {"api": w["api"], "class": cls, "geometry": GEOMETRY.get(cls, "not classed"), "status": w.get("status")}
        if runs:
            offs = [p[2] for r in runs for p in r]
            perf = [r for pf in w.get("perforations") or [] for r in pieces(pf.get("path"), line, half)]
            row.update({"pieces": runs, "perforated": perf, "off_ft": [min(offs), max(offs)],
                        "nearest_off_ft": round(min(abs(o) for o in offs), 1)})
            heel, ld = w.get("heel"), w.get("landing") or {}
            if heel and ld.get("unit"):
                s, off = project((heel["x"], heel["y"]), line)
                if 0 <= s <= n and abs(off) <= half:
                    row["landing"] = {"unit": ld["unit"], "along_ft": round(s, 1), "elevation_ft": heel.get("z"),
                                      "off_ft": round(off, 1), "basis": ld.get("basis")}
        else:
            sf = w.get("surface") or {}
            if cls != "C" or sf.get("x") is None:
                continue
            s, off = project((sf["x"], sf["y"]), line)
            if not (0 <= s <= n and abs(off) <= half):
                continue
            row.update({"surface": {"along_ft": round(s, 1), "off_ft": round(off, 1), "elevation_ft": sf.get("z")}})
        wells.append(row)
    wells.sort(key=lambda r: r["pieces"][0][0][0] if r.get("pieces") else r["surface"]["along_ft"])
    tr = []
    for t in tracts or []:
        if t.get("ring"):
            for a, b in _intervals(line, [t["ring"]]):
                tr.append({"from_ft": a, "to_ft": b, **SCR.tract_label(t)})
    tr.sort(key=lambda r: r["from_ft"])
    prop = []
    for b in sc.get("boundaries") or []:
        if b.get("kind") == "survey" and b.get("rings"):
            prop += [{"from_ft": a, "to_ft": z} for a, z in _intervals(line, b["rings"])]
    by_class: dict = {}
    for r in wells:
        by_class[r["class"]] = by_class.get(r["class"], 0) + 1
    title = (((sc.get("property") or {}).get("dossier")) or {}).get("title")
    tops = _tops(sc, line)
    return {"property": title, "built": sc.get("built"), "line": line, "corridor_ft": round(w_ft, 1),
            "ground_ft": ground, "ground_basis": sc.get("ground_basis"), "z": (sc.get("frame") or {}).get("z"),
            "wells": wells, "tops": tops, "tracts": tr, "property_on_line": prop,
            "counts": {"wells": len(wells), "by_class": dict(sorted(by_class.items())),
                       "perforated": sum(1 for r in wells if r.get("perforated")), "tops": len(tops),
                       "tracts": len(tr)},
            "geometry": GEOMETRY, "is_not": IS_NOT}


def csv_text(sec: dict) -> str:
    """The section's rows: each drawn point of each well's path and perforated part, the tops along the line, and the
    tract and property intervals; numbers only."""
    g = sec.get("ground_ft")
    out = io.StringIO()
    wr = csv.writer(out, lineterminator="\n")
    wr.writerow(["kind", "api", "class", "piece", "along_ft", "to_ft", "elevation_ft", "below_scene_ground_ft",
                 "off_ft", "unit", "section", "block", "abstract"])

    def below(z):
        return "" if z is None or g is None else round(g - z, 1)

    for w in sec["wells"]:
        for kind in ("pieces", "perforated"):
            for i, run in enumerate(w.get(kind) or [], 1):
                for s, z, off in run:
                    wr.writerow(["path" if kind == "pieces" else "perforated", w["api"], w["class"], i, s, "", z,
                                 below(z), off, "", "", "", ""])
        if w.get("surface"):
            sf = w["surface"]
            wr.writerow(["location only", w["api"], w["class"], "", sf["along_ft"], "", sf.get("elevation_ft"), "",
                         sf["off_ft"], "", "", "", ""])
        if w.get("landing"):
            ld = w["landing"]
            wr.writerow(["landing", w["api"], w["class"], "", ld["along_ft"], "", ld["elevation_ft"],
                         below(ld["elevation_ft"]), ld["off_ft"], ld["unit"], "", "", ""])
    for t in sec["tops"]:
        for s, z in t["points"]:
            wr.writerow(["top (interpolated)", "", "", "", s, "", "" if z is None else z, below(z), "", t["unit"], "",
                         "", ""])
    for t in sec["tracts"]:
        wr.writerow(["tract (survey drawing)", "", "", "", t["from_ft"], t["to_ft"], "", "", "", "", t["section"],
                     t["block"], t["abstract"]])
    for p in sec["property_on_line"]:
        wr.writerow(["the property", "", "", "", p["from_ft"], p["to_ft"], "", "", "", "", "", "", ""])
    return out.getvalue()


STYLE = {"A": ("#1d3557", ""), "B": ("#1d3557", "7 4"), "D": ("#6c757d", "2 4")}


def _ticks(lo: float, hi: float, want: int = 8) -> list[float]:
    span = max(hi - lo, 1.0)
    raw = span / want
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step) * step
    return [first + i * step for i in range(int((hi - first) // step) + 1)]


def depth_range(top_ft=None, base_ft=None) -> tuple:
    """A depth range below the scene's ground for the drawing, (top, base) with either open (None), or ValueError."""
    a = None if top_ft in (None, "") else _num(top_ft, "the range's top")
    b = None if base_ft in (None, "") else _num(base_ft, "the range's base")
    for v in (a, b):
        if v is not None and not 0 <= v <= 40000:
            raise ValueError("a depth below the ground is from 0 to 40,000 ft")
    if a is not None and b is not None and a >= b:
        raise ValueError("the range's top lies above its base")
    return a, b


def svg(sec: dict, width: int = 1400, height: int = 860, top_ft: float | None = None,
        base_ft: float | None = None) -> str:
    """The section drawn: distance along the line across, elevation down; each well's distance off the plane in its
    label; the geometry classes, the perforated parts, the interpolated tops, the tract lines and the property. A
    depth range (feet below the scene's ground, either end open) narrows the drawing to it."""
    e = html.escape
    line, ground = sec["line"], sec.get("ground_ft")
    n = line["length_ft"]
    zs = [p[1] for w in sec["wells"] for r in (w.get("pieces") or []) for p in r]
    zs += [p[1] for t in sec["tops"] for p in t["points"] if p[1] is not None]
    g = ground if ground is not None else (max(zs) if zs else 0.0)
    lo = min(zs + [g - 1000.0])
    lo -= 0.04 * (g - lo)
    hi = g + 0.03 * (g - lo)
    if top_ft is not None:
        hi = g - top_ft
    if base_ft is not None:
        lo = g - base_ft
    if hi - lo < 100:
        lo = hi - 100
    ml, mr, mt, mb = 96, 230, 96, 170
    pw, ph = width - ml - mr, height - mt - mb

    def X(s):
        return ml + s / n * pw

    def Y(z):
        return mt + (hi - z) / (hi - lo) * ph

    ve = (ph / (hi - lo)) / (pw / n)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
         'font-family="Inter, Helvetica, Arial, sans-serif" font-size="12">',
         f'<rect width="{width}" height="{height}" fill="#ffffff"/>']
    title = (f"Cross-section A to B: {n:,.0f} ft along azimuth {line['azimuth_deg']:.0f}°, corridor "
             f"{sec['corridor_ft']:,.0f} ft ({sec['corridor_ft'] / 2:,.0f} ft either side)")
    o.append(f'<text x="{ml}" y="34" font-size="18" font-weight="600" fill="#111">{e(title)}</text>')
    sub = (f"{sec.get('property') or 'the scene'} · scene built {sec.get('built') or 'not stated'} · vertical "
           f"exaggeration {ve:.1f}× · A at ({line['a'][0]:,.0f}, {line['a'][1]:,.0f}) ft, B at ({line['b'][0]:,.0f}, "
           f"{line['b'][1]:,.0f}) ft east and north of the scene's origin")
    o.append(f'<text x="{ml}" y="56" fill="#444">{e(sub)}</text>')
    o.append(f'<rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" fill="#fbfbfa" stroke="#bbb"/>')
    o.append(f'<clipPath id="plot"><rect x="{ml}" y="{mt}" width="{pw}" height="{ph}"/></clipPath>')
    for z in _ticks(lo, hi):
        y = Y(z)
        o.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{ml + pw}" y2="{y:.1f}" stroke="#e6e6e3"/>')
        o.append(f'<text x="{ml - 8}" y="{y + 4:.1f}" text-anchor="end" fill="#555">{z:,.0f}</text>')
        if ground is not None:
            o.append(f'<text x="{ml + pw + 8}" y="{y + 4:.1f}" fill="#888">{ground - z:,.0f}</text>')
    for s in _ticks(0, n):
        x = X(s)
        o.append(f'<line x1="{x:.1f}" y1="{mt + ph}" x2="{x:.1f}" y2="{mt + ph + 5}" stroke="#777"/>')
        o.append(f'<text x="{x:.1f}" y="{mt + ph + 19}" text-anchor="middle" fill="#555">{s:,.0f}</text>')
    o.append(f'<text x="{ml + pw / 2}" y="{mt + ph + 38}" text-anchor="middle" fill="#333">feet along the line from A'
             '</text>')
    o.append(f'<text transform="translate(24,{mt + ph / 2}) rotate(-90)" text-anchor="middle" fill="#333">elevation, '
             'ft (sea level 0)</text>')
    if ground is not None:
        o.append(f'<text transform="translate({ml + pw + 62},{mt + ph / 2}) rotate(90)" text-anchor="middle" '
                 'fill="#888">ft below the scene\'s ground</text>')
        yg = Y(ground)
        if lo <= ground <= hi:
            o.append(f'<line x1="{ml}" y1="{yg:.1f}" x2="{ml + pw}" y2="{yg:.1f}" stroke="#8d6e63" '
                     'stroke-width="1.5"/>')
            o.append(f'<text x="{ml + 4}" y="{yg - 6:.1f}" fill="#6d4c41" font-size="11">the scene\'s ground, '
                     f'{ground:,.0f} ft (the median of the filed elevations; no terrain model)</text>')
    o.append(f'<text x="{ml}" y="{mt - 10}" font-weight="600">A</text>')
    o.append(f'<text x="{ml + pw}" y="{mt - 10}" text-anchor="end" font-weight="600">B</text>')
    yb = mt - 26
    for t in sec["tracts"]:
        x0, x1 = X(t["from_ft"]), X(t["to_ft"])
        o.append(f'<line x1="{x0:.1f}" y1="{yb - 6}" x2="{x0:.1f}" y2="{yb + 6}" stroke="#999"/>')
        if x1 - x0 > 70:
            o.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{yb - 2}" text-anchor="middle" font-size="10" fill="#666">'
                     f'{e("Sec " + t["section"] + " Blk " + t["block"])}</text>')
    for p in sec["property_on_line"]:
        x0, x1 = X(p["from_ft"]), X(p["to_ft"])
        o.append(f'<rect x="{x0:.1f}" y="{yb + 4}" width="{max(1.0, x1 - x0):.1f}" height="6" fill="#2a9d8f"/>')
    if sec["property_on_line"]:
        p = sec["property_on_line"][0]
        o.append(f'<text x="{X(p["from_ft"]):.1f}" y="{yb + 22}" font-size="10" fill="#1f7a6f">the property</text>')
    labels = []
    o.append('<g clip-path="url(#plot)">')
    for t in sec["tops"]:
        run: list = []
        runs = []
        for s, z in t["points"]:
            if z is None:
                if run:
                    runs.append(run)
                run = []
            else:
                run.append(f"{X(s):.1f},{Y(z):.1f}")
        if run:
            runs.append(run)
        col = t.get("color") or "#888"
        for r in runs:
            o.append(f'<polyline points="{" ".join(r)}" fill="none" stroke="{e(col)}" stroke-width="2" '
                     'stroke-opacity="0.85"/>')
        last = next((p for p in reversed(t["points"]) if p[1] is not None and lo <= p[1] <= hi), None)
        if last:
            mae = t.get("cross_validation_mae_ft")
            labels.append((Y(last[1]), f"{t['unit']}" + (f" ±{mae:.0f} ft" if mae is not None else ""), col))
    placed: list = []

    def place(x: float, y: float, w: float) -> float | None:
        """Where a label of width w goes near (x, y) without covering one already placed, or None."""
        for dy in (0, 11, -11, 22, -22):
            b = (x, y + dy - 9, x + w, y + dy + 2)
            if b[1] >= mt and b[3] <= mt + ph and b[2] <= ml + pw + 40 and all(
                    b[2] < q[0] or b[0] > q[2] or b[3] < q[1] or b[1] > q[3] for q in placed):
                placed.append(b)
                return y + dy
        return None

    left_off = 0
    for w in sec["wells"]:
        col, dash = STYLE.get(w["class"], ("#1d3557", ""))
        da = f' stroke-dasharray="{dash}"' if dash else ""
        op = ' stroke-opacity="0.75"' if w["class"] == "D" else ""
        for r in w.get("pieces") or []:
            pts = " ".join(f"{X(s):.1f},{Y(z):.1f}" for s, z, _ in r)
            o.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="1.6"{da}{op}/>')
        for r in w.get("perforated") or []:
            pts = " ".join(f"{X(s):.1f},{Y(z):.1f}" for s, z, _ in r)
            o.append(f'<polyline points="{pts}" fill="none" stroke="#d62839" stroke-width="4.5" '
                     'stroke-opacity="0.8"/>')
        if w.get("landing"):
            ld = w["landing"]
            if ld.get("elevation_ft") is not None:
                o.append(f'<circle cx="{X(ld["along_ft"]):.1f}" cy="{Y(ld["elevation_ft"]):.1f}" r="3.5" '
                         'fill="#f4a261" stroke="#7a4b17"/>')
        if w.get("surface") and ground is not None and lo <= ground <= hi:
            sf = w["surface"]
            x = X(sf["along_ft"])
            o.append(f'<path d="M{x:.1f},{Y(ground) - 2:.1f} l-5,-9 h10 z" fill="#6c757d"/>')
            txt = f'{w["api"][-5:]} location only, {abs(sf["off_ft"]):,.0f} ft off'
            y = place(x - 2.6 * len(txt), Y(ground) - 14, 5.2 * len(txt))
            if y is None:
                left_off += 1
            else:
                o.append(f'<text x="{x - 2.6 * len(txt):.1f}" y="{y:.1f}" font-size="9" fill="#555">{e(txt)}</text>')
        if w.get("pieces"):
            r = max(w["pieces"], key=len)
            s, z, _ = r[-1]
            far = max(abs(w["off_ft"][0]), abs(w["off_ft"][1]))
            txt = f'{w["api"][-5:]} ≤{far:,.0f} ft off'
            y = place(X(s) + 4, Y(z) + 12, 5.2 * len(txt)) if lo <= z <= hi else None
            if y is None:
                left_off += 1
            else:
                o.append(f'<text x="{X(s) + 4:.1f}" y="{y:.1f}" font-size="9" fill="{col}">{e(txt)}</text>')
    o.append("</g>")
    labels.sort()
    yprev = -1e9
    for y, txt, col in labels:
        y = max(y, yprev + 13)
        yprev = y
        o.append(f'<text x="{ml + pw + 84}" y="{y + 4:.1f}" font-size="11" fill="{e(col)}">{e(txt)}</text>')
    ly = mt + ph + 58
    keys = [("A surveyed", "#1d3557", "", 1.6), ("B approximate (estimated parts)", "#1d3557", "7 4", 1.6),
            ("D planned, not drilled", "#6c757d", "2 4", 1.6), ("perforated interval", "#d62839", "", 4.5)]
    x = ml
    for txt, col, dash, sw in keys:
        da = f' stroke-dasharray="{dash}"' if dash else ""
        o.append(f'<line x1="{x}" y1="{ly}" x2="{x + 34}" y2="{ly}" stroke="{col}" stroke-width="{sw}"{da}/>')
        o.append(f'<text x="{x + 40}" y="{ly + 4}" fill="#333">{e(txt)}</text>')
        x += 60 + 7 * len(txt)
    o.append(f'<circle cx="{x + 6}" cy="{ly}" r="3.5" fill="#f4a261" stroke="#7a4b17"/>'
             f'<text x="{x + 16}" y="{ly + 4}" fill="#333">landing (heel)</text>')
    c = sec["counts"]
    said = (f"{c['wells']} well{'' if c['wells'] == 1 else 's'} within the corridor, each labelled by the last five "
            "digits of its API number and the farthest its drawn part lies off the plane"
            + (f" ({left_off} label{'' if left_off == 1 else 's'} left off where it would cover another or lies "
               "outside the range drawn; the CSV lists every well)" if left_off else "")
            + "; the coloured lines are the formation tops, interpolated (± the cross-validated error); the ticks "
            "above are the survey drawing's tract lines."
            + (f" Drawn from {top_ft or 0:,.0f} to {'the deepest' if base_ft is None else f'{base_ft:,.0f}'} ft below "
               "the scene's ground." if top_ft is not None or base_ft is not None else ""))
    for i, ln in enumerate(textwrap.wrap(said, 190) + textwrap.wrap("Not: " + IS_NOT + ".", 190)):
        o.append(f'<text x="{ml}" y="{ly + 26 + 15 * i}" font-size="11" fill="#555">{e(ln)}</text>')
    o.append("</svg>")
    return "\n".join(o) + "\n"

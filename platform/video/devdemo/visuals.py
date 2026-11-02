"""
visuals.py — the drawn pictures of the developer demonstration, as inline SVG on the stage's 1600 x 810 frame: the tract's
maps (the screen's constraints, the dams, the LCRA zone, the road and the outline's pieces), the wells around it, the
water charts, the five tracts on the Hill Country map and the Texas records map. Every one is drawn from Acre AI's own
data, and the scene that shows it says so on screen.

Layers carry data-k (and data-f) attributes: the stage reveals each layer on the cue of the narration line that names it
(film.py passes the cues of its own lines).
"""
from __future__ import annotations
import json, math, os
from collections import Counter
import numpy as np
import shapely
from shapely.geometry import shape, Polygon, Point, LineString
from shapely.ops import unary_union
from pyproj import Transformer

W, H = 1600, 810
TO_UTM = Transformer.from_crs(4326, 26914, always_xy=True)
TO_LL = Transformer.from_crs(26914, 4326, always_xy=True)
TO_EA = Transformer.from_crs(26914, 3083, always_xy=True)          # Texas Centric Albers Equal Area, for shares of area


def utm(g):
    return shapely.transform(g, lambda xy: np.column_stack(TO_UTM.transform(xy[:, 0], xy[:, 1])))


def equal_area(g):
    return shapely.transform(g, lambda xy: np.column_stack(TO_EA.transform(xy[:, 0], xy[:, 1])))


def esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def kattr(cue) -> str:
    """data-k / data-f / data-uk (until) attributes for a layer: cue = None (always), k, (k, f) or {"k","f","uk","uf"}."""
    if cue is None:
        return ""
    if isinstance(cue, (int, float)):
        return f' data-k="{int(cue)}"'
    if isinstance(cue, (tuple, list)):
        return f' data-k="{cue[0]}" data-f="{cue[1]}"'
    out = f' data-k="{cue["k"]}"' + (f' data-f="{cue["f"]}"' if cue.get("f") else "")
    if cue.get("uk") is not None:
        out += f' data-uk="{cue["uk"]}"' + (f' data-uf="{cue["uf"]}"' if cue.get("uf") else "")
    return out


class Frame:
    """A projection from UTM metres to stage pixels: bbox fitted into box (x, y, w, h), north up."""

    def __init__(self, bbox, box):
        x0, y0, x1, y1 = bbox
        bx, by, bw, bh = box
        self.s = min(bw / (x1 - x0), bh / (y1 - y0))
        self.ox = bx + (bw - (x1 - x0) * self.s) / 2 - x0 * self.s
        self.oy = by + (bh - (y1 - y0) * self.s) / 2 + y1 * self.s
        self.bbox = bbox

    def x(self, X):
        return self.ox + X * self.s

    def y(self, Y):
        return self.oy - Y * self.s

    def extent(self):
        """The fitted bbox in stage pixels: x0, y0, x1, y1."""
        x0, y0, x1, y1 = self.bbox
        return self.x(x0), self.y(y1), self.x(x1), self.y(y0)

    def path(self, g, simplify_m=0.0, exterior_only=False) -> str:
        """SVG path data for a (multi)polygon or (multi)line in UTM."""
        if g is None or g.is_empty:
            return ""
        if simplify_m:
            g = g.simplify(simplify_m, preserve_topology=True)
        out = []

        def ring(cs, close):
            pts = [f"{self.x(a):.1f},{self.y(b):.1f}" for a, b in cs]
            return "M" + "L".join(pts) + ("Z" if close else "")
        for part in getattr(g, "geoms", [g]):
            if part.geom_type == "Polygon":
                out.append(ring(part.exterior.coords, True))
                if not exterior_only:
                    out += [ring(i.coords, True) for i in part.interiors]
            elif part.geom_type == "LineString":
                out.append(ring(part.coords, False))
            elif part.geom_type in ("MultiPolygon", "MultiLineString", "GeometryCollection"):
                out.append(self.path(part, 0, exterior_only))
        return "".join(out)

    def image(self, href, bbox, opacity=1.0) -> str:
        x0, y0, x1, y1 = bbox
        return (f'<image href="{href}" x="{self.x(x0):.1f}" y="{self.y(y1):.1f}" width="{(x1 - x0) * self.s:.1f}" height="{(y1 - y0) * self.s:.1f}" '
                f'preserveAspectRatio="none" opacity="{opacity}"/>')

    def scalebar(self, miles=1.0) -> str:
        """A scale bar at the bottom right of the drawn extent."""
        mi = 1609.344 * miles * self.s
        ex = self.extent()
        bx, by = ex[2] - mi - 18, ex[3] - 18
        return (f'<g><rect x="{bx - 9:.1f}" y="{by - 24:.1f}" width="{mi + 18:.1f}" height="34" rx="4" fill="rgba(10,18,23,.82)"/>'
                f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{bx + mi:.1f}" y2="{by:.1f}" stroke="#fff" stroke-width="3"/>'
                f'<text x="{bx + mi / 2:.1f}" y="{by - 8:.1f}" font-size="14" fill="#fff" text-anchor="middle" font-family="IBM Plex Mono, monospace">'
                f'{miles:g} mile{"s" if miles != 1 else ""}</text></g>')


def svg_doc(body: str, defs: str = "") -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="IBM Plex Sans, sans-serif">'
            f'<defs>{defs}'
            '<pattern id="hatch" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="9" height="9" fill="rgba(255,150,40,.18)"/>'
            '<line x1="0" y1="0" x2="0" y2="9" stroke="rgba(255,166,64,.9)" stroke-width="2.2"/></pattern>'
            '<pattern id="hatchp" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><rect width="10" height="10" fill="rgba(190,140,255,.16)"/>'
            '<line x1="0" y1="0" x2="0" y2="10" stroke="rgba(206,160,255,.95)" stroke-width="2.2"/></pattern>'
            '<filter id="sh" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="1" stdDeviation="1.6" flood-color="#000" flood-opacity=".9"/></filter>'
            f'</defs>{body}</svg>')


def chip(x, y, text, size=16, sub=None, anchor="start", fill="#fff", border=None) -> str:
    """A label on a dark rounded chip, legible over an aerial or a hillshade; (x, y) is the text's baseline start (or end,
    anchor="end")."""
    w = max(len(text) * size * 0.56, (len(sub) * size * 0.76 * 0.61) if sub else 0) + 18
    h = size * 1.45 + (size * 1.05 if sub else 0)
    x0 = x - 9 if anchor == "start" else x - w + 9
    stroke = f' stroke="{border}" stroke-width="1.6"' if border else ""
    out = (f'<rect x="{x0:.1f}" y="{y - size * 1.1:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" fill="rgba(8,15,20,.88)"{stroke}/>'
           f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="600" fill="{fill}" text-anchor="{anchor}">{esc(text)}</text>')
    if sub:
        out += (f'<text x="{x:.1f}" y="{y + size * 1.05:.1f}" font-size="{size * .76:.1f}" font-weight="500" fill="#d6e2e6" text-anchor="{anchor}" '
                f'font-family="IBM Plex Mono, monospace">{esc(sub)}</text>')
    return out


def leader(x0, y0, x1, y1, col="#fff") -> str:
    return f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{col}" stroke-width="1.7" opacity=".92"/>'


# ------------------------------------------------------------------------------------------------ the tract's maps
class Tract:
    """Burnet's outline and layers in UTM 14N: the earlier film's assets (outline, NAIP, creeks, TxDOT roads) and the
    portal's own geometry and encumbrance payloads (the screen's net and excluded ground, the floodplain, wetlands and
    corridors), the NID dams and the LCRA zone layer Acre AI holds."""

    def __init__(self, hc_dir: str, api_dir: str, root: str):
        self.d = json.load(open(os.path.join(hc_dir, "data.json")))
        t = self.d["tract"]
        self.bbox = t["bbox"]
        self.pieces = sorted([Polygon(p[0], p[1:]).buffer(0) for p in t["outline"]], key=lambda p: -p.area)
        self.outline = unary_union(self.pieces)
        geo = json.load(open(os.path.join(api_dir, "Burnet_geometry.json")))
        self.net = utm(shape(geo["net"])).buffer(0)
        self.excluded = utm(shape(geo["excluded"])).buffer(0)
        self.largest = max(getattr(self.net, "geoms", [self.net]), key=lambda p: p.area)
        enc = json.load(open(os.path.join(api_dir, "Burnet_encumbrances.json")))
        by = {}
        for f in enc["features"]["features"]:
            by.setdefault(f["properties"].get("kind"), []).append(utm(shape(f["geometry"])).buffer(0))
        self.sfha = unary_union(by.get("sfha", [])).intersection(self.outline)
        self.wet = unary_union(by.get("wetlands", [])).intersection(self.outline)
        self.pipes = unary_union([p.intersection(self.outline) for p in by.get("pipeline", [])])
        # ground over the grade screen: what the screen excludes that is not floodplain, wetland or corridor
        self.steep = self.excluded.difference(unary_union([self.sfha.buffer(1), self.wet.buffer(1), self.pipes.buffer(1)]))
        dams = json.load(open(os.path.join(root, "data", "facilities", "dams.geojson")))
        self.dams = []
        for f in dams["features"]:
            p = utm(shape(f["geometry"]))
            if self.outline.buffer(30).contains(p):
                self.dams.append({**f["properties"], "x": p.x, "y": p.y})
        z = json.load(open(os.path.join(root, "data", "overlays", "lcra_wqz.geojson")))
        x0, y0, x1, y1 = self.bbox
        win = shapely.box(*TO_LL.transform(x0 - 5000, y0 - 5000), *TO_LL.transform(x1 + 5000, y1 + 5000))
        self.lcra = utm(unary_union([shape(f["geometry"]).buffer(0) for f in z["features"]]).intersection(win)).intersection(self.outline)
        self.lcra_share = equal_area(self.lcra).area / equal_area(self.outline).area
        self.lcra_acres = equal_area(self.lcra).area / 4046.8564
        self.creeks = t["creeks"]
        self.roads = t.get("roads") or []
        self.wide = self.d["wide"]

    def road(self, name="RM2341"):
        return unary_union([LineString(r["path"]) for r in self.roads if r.get("name") == name and len(r["path"]) > 1])

    def frontage(self, name="RM2341", within=20.0):
        """The road's centreline where it runs within `within` m of the outline (the portal's frontage rule)."""
        return self.road(name).intersection(self.outline.boundary.buffer(within))

    def piece_facts(self):
        """Each piece of the outline: its acres (equal-area), the length of its boundary within 20 m of any mapped road, and
        the distance to the nearest mapped road; and the gaps between the largest piece and the others, in metres."""
        roads = unary_union([LineString(r["path"]) for r in self.roads if len(r.get("path") or []) > 1])
        out = [{"acres": equal_area(p).area / 4046.8564, "frontage_ft": p.boundary.intersection(roads.buffer(20)).length * 3.28084,
                "nearest_road_m": p.distance(roads)} for p in self.pieces]
        return out, [self.pieces[0].distance(q) for q in self.pieces[1:]]


def map_tract(T: Tract, href_naip: str, layers: dict, box=(560, 20, 1020, 770), dam_list_at=(30, 320), labels=None) -> str:
    """The tract on its NAIP aerial, with the requested layers, each at its cue: layers = {name: cue}. Names: creeks,
    excluded, net, steep, sfha, wet, pipes, largest, lcra, pieces, front, dams."""
    F = Frame(T.bbox, box)
    out = []
    clip = f'<clipPath id="tclip"><path d="{F.path(T.outline, 4)}"/></clipPath>'
    out.append(F.image(href_naip, T.bbox, 1.0))
    x0, y0, x1, y1 = T.bbox
    frame_rect = f"M{F.x(x0):.1f},{F.y(y1):.1f}H{F.x(x1):.1f}V{F.y(y0):.1f}H{F.x(x0):.1f}Z"
    out.append(f'<path d="{frame_rect}{F.path(T.outline, 4)}" fill="rgba(6,12,16,.55)" fill-rule="evenodd"/>')
    L = layers
    if "creeks" in L:
        cr = "".join(f'<path d="{F.path(LineString(c["path"]), 6)}" fill="none" stroke="{"#5fc1ff" if c.get("name") else "#3d8fc4"}" '
                     f'stroke-width="{2.0 if c.get("name") else 1.1}" opacity=".95"/>' for c in T.creeks if len(c["path"]) > 1)
        out.append(f'<g clip-path="url(#tclip)"{kattr(L["creeks"])}>{cr}</g>')
    if "excluded" in L:
        out.append(f'<g{kattr(L["excluded"])}><path d="{F.path(T.excluded, 6)}" fill="url(#hatch)" stroke="rgba(255,166,64,.9)" stroke-width=".6"/></g>')
    if "net" in L:
        out.append(f'<g{kattr(L["net"])}><path d="{F.path(T.net, 6)}" fill="rgba(63,179,127,.32)" stroke="none"/></g>')
    if "steep" in L:
        out.append(f'<g{kattr(L["steep"])}><path d="{F.path(T.steep, 6)}" fill="rgba(255,182,72,.78)" stroke="none"/></g>')
    if "sfha" in L:
        out.append(f'<g{kattr(L["sfha"])}><path d="{F.path(T.sfha, 4)}" fill="rgba(77,195,255,.82)" stroke="#bfe9ff" stroke-width=".7"/></g>')
    if "wet" in L:
        out.append(f'<g{kattr(L["wet"])}><path d="{F.path(T.wet, 3)}" fill="rgba(72,230,140,.9)" stroke="#d6ffe6" stroke-width=".9"/></g>')
    if "pipes" in L:
        out.append(f'<g{kattr(L["pipes"])}><path d="{F.path(T.pipes, 2)}" fill="#ff5d6c" stroke="#ff5d6c" stroke-width="1.6"/></g>')
    if "largest" in L:
        out.append(f'<g{kattr(L["largest"])}><path d="{F.path(T.largest, 8)}" fill="rgba(140,255,200,.30)" stroke="none"/>'
                   f'<path d="{F.path(T.largest, 8, exterior_only=True)}" fill="none" stroke="#ffffff" stroke-width="2.6"/></g>')
    if "lcra" in L:
        out.append(f'<g{kattr(L["lcra"])}><path d="{F.path(T.lcra, 8)}" fill="url(#hatchp)" stroke="#cfa2ff" stroke-width="2.2"/></g>')
    # the outline over the layers, then what must read on top of it: the pieces, the road, the dams
    out.append(f'<path d="{F.path(T.outline, 3)}" fill="none" stroke="#03161c" stroke-width="5" opacity=".6"/>')
    out.append(f'<path d="{F.path(T.outline, 3)}" fill="none" stroke="#a8f6ff" stroke-width="2.6"/>')
    if "pieces" in L:
        cols = ["#ffffff", "#ffe066", "#ff9e8f"]
        out.append(f'<g{kattr(L["pieces"])}>' + "".join(f'<path d="{F.path(p, 3, exterior_only=True)}" fill="none" stroke="{cols[i]}" stroke-width="3.4"/>'
                                                        for i, p in enumerate(T.pieces)) + "</g>")
    if "front" in L:
        out.append(f'<g{kattr(L["front"])}><path d="{F.path(T.road(), 2)}" fill="none" stroke="#fff3b0" stroke-width="2" stroke-dasharray="6 5" opacity=".9"/>'
                   f'<path d="{F.path(T.frontage(), 2)}" fill="none" stroke="#ffe066" stroke-width="7" stroke-linecap="round"/></g>')
    if "dams" in L:
        ds = []
        lx, ly = dam_list_at
        for i, d in enumerate(sorted(T.dams, key=lambda d: -(d.get("STORAGE_AF") or 0))):
            col = "#ff6b5d" if d.get("HAZARD") == "High" else "#ffb648"
            x, y = F.x(d["x"]), F.y(d["y"])
            ds.append(f'<path d="M{x:.1f},{y - 13:.1f}L{x + 12:.1f},{y + 8:.1f}L{x - 12:.1f},{y + 8:.1f}Z" fill="{col}" stroke="#fff" stroke-width="2"/>'
                      f'<text x="{x:.1f}" y="{y + 5:.1f}" font-size="12" font-weight="700" fill="#0b141a" text-anchor="middle">{i + 1}</text>')
            hz, cond = (d.get("HAZARD") or "").lower(), (d.get("CONDITION") or "").lower()
            yr = d.get("YEAR") or "no year given"
            st = f' · {int(d["STORAGE_AF"]):,} acre-ft' if d.get("STORAGE_AF") else ""
            ds.append(f'<g transform="translate({lx},{ly + i * 64})"><path d="M14,-14L26,7L2,7Z" fill="{col}" stroke="#fff" stroke-width="2"/>'
                      f'<text x="14" y="4" font-size="12" font-weight="700" fill="#0b141a" text-anchor="middle">{i + 1}</text>'
                      f'<text x="40" y="0" font-size="20" font-weight="600" fill="#fff" filter="url(#sh)">{esc(d["NAME"])}</text>'
                      f'<text x="40" y="23" font-size="15" fill="#c9d6db" font-family="IBM Plex Mono, monospace" filter="url(#sh)">'
                      f'{esc(hz)} hazard · {esc(cond)} · {esc(yr)}{esc(st)}</text></g>')
        out.append(f'<g{kattr(L["dams"])}>{"".join(ds)}</g>')
    out.append(F.scalebar(1))
    for lab in labels or []:            # {cue, x, y (stage px), text, sub, to (UTM x, y) for a leader, anchor, size, col}
        s = leader(lab["x"], lab["y"], F.x(lab["to"][0]), F.y(lab["to"][1]), lab.get("col", "#fff")) if lab.get("to") else ""
        a = lab.get("anchor", "start")
        s += chip(lab["x"] + (8 if a == "start" else -8), lab["y"] + 6, lab["text"], lab.get("size", 17), lab.get("sub"), a, border=lab.get("border"))
        out.append(f'<g{kattr(lab.get("cue"))}>{s}</g>')
    return svg_doc("".join(out), clip)


TEST_COL = {"Jetted": "#ffb648", "Estimated": "#8fb3c9", "Pump": "#3fe08a", "Other": "#c9a2ff", "Unknown": "#c9a2ff", None: "#6f8790"}


def map_wells(T: Tract, href_hill: str, wells: list, obs: list, layers: dict, box=(470, 20, 1110, 770), report="650304") -> str:
    """The drillers' reports for supply wells within two miles of the outline (the water desk's own set, placed by the
    drillers' coordinates), coloured by how the yield was measured, those inside the outline ringed; the state's
    observation and sampled wells; on the hillshade of the wider area."""
    x0, y0, x1, y1 = T.bbox
    m = 3700
    ext = (x0 - m, y0 - m, x1 + m, y1 + m)
    F = Frame(ext, box)
    e = F.extent()
    out = [f'<clipPath id="wclip"><rect x="{e[0]:.1f}" y="{e[1]:.1f}" width="{e[2] - e[0]:.1f}" height="{e[3] - e[1]:.1f}" rx="6"/></clipPath>',
           f'<g clip-path="url(#wclip)">{F.image(href_hill, T.wide["bbox"], 1)}<rect x="0" y="0" width="{W}" height="{H}" fill="rgba(8,16,21,.5)"/>']
    out.append(f'<path d="{F.path(T.outline.buffer(3218.7), 20)}" fill="none" stroke="#dfe8eb" stroke-width="1.8" stroke-dasharray="7 6" opacity=".95"/>')
    out.append(f'<path d="{F.path(T.outline, 4)}" fill="rgba(168,246,255,.07)" stroke="#a8f6ff" stroke-width="2.6"/>')
    pts = [(w, F.x(X), F.y(Y)) for w in wells for X, Y in [TO_UTM.transform(w["lon"], w["lat"])]]
    groups = {"other": [], "Estimated": [], "Jetted": [], "Pump": []}
    for w, x, y in pts:
        k = w["test"] if w["test"] in ("Jetted", "Estimated", "Pump") else "other"
        groups[k].append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.7" fill="{TEST_COL.get(w["test"], "#6f8790")}" stroke="rgba(0,0,0,.65)" stroke-width=".8"/>')
    out.append(f'<g{kattr(layers.get("dots"))}>' + "".join("".join(groups[k]) for k in ("other", "Estimated", "Jetted", "Pump")) + "</g>")
    out.append(f'<g{kattr(layers.get("on"))}>' + "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9.5" fill="none" stroke="#fff" stroke-width="2.6"/>'
                                                        for w, x, y in pts if w["on_tract"]) + "</g>")
    out.append("</g>")
    # the marks and their labels over the clipped map, so a label near its edge is never cut
    rep = next(((x, y) for w, x, y in pts if w["report"] == report), None)
    if rep and "report" in layers:
        x, y = rep
        out.append(f'<g{kattr(layers["report"])}><circle cx="{x:.1f}" cy="{y:.1f}" r="16" fill="none" stroke="#ffe066" stroke-width="3.6"/>'
                   + leader(x + 14, y - 8, x + 70, y - 46, "#ffe066") + chip(x + 78, y - 46, f"Report {report}", 17, "stock well · finished 2023 · 495 ft", border="#ffe066") + "</g>")
    for o in obs:
        X, Y = TO_UTM.transform(o["lon"], o["lat"])
        if not shapely.box(*ext).contains(Point(X, Y)):
            continue
        x, y = F.x(X), F.y(Y)
        col = "#ff6b5d" if o.get("flag") == "sample" else "#5fd3e6"
        mark = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="{col}" stroke="#fff" stroke-width="2.4"/>' if o.get("flag") == "sample"
                else f'<rect x="{x - 7.5:.1f}" y="{y - 7.5:.1f}" width="15" height="15" fill="{col}" stroke="#fff" stroke-width="2.2"/>')
        dx, dy = o.get("off", (60, -30))
        a = "start" if dx >= 0 else "end"
        out.append(f'<g{kattr(layers.get(o["layer"]))}>{mark}' + leader(x, y, x + dx, y + dy)
                   + chip(x + dx + (8 if dx >= 0 else -8), y + dy + 6, o["label"], 16, o.get("sub"), a) + "</g>")
    out.append(F.scalebar(1))
    return svg_doc("".join(out))


# ------------------------------------------------------------------------------------------------ charts
def axis_text(x, y, t, anchor="middle", size=14, fill="#9fb3bb"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-family="IBM Plex Mono, monospace">{esc(t)}</text>'


def chart_yields(wells: list, forms: dict, layers: dict) -> str:
    """The yields the drillers reported, one row per way they measured them, on a log axis; medians marked; a figure
    written as "at least" drawn hollow (forms: report -> the yield's form). Rows reveal at their cues."""
    rows = [("Jetted", "Jetted with air while drilling"), ("Estimated", "The driller's estimate"), ("Pump", "A pump test"),
            ("other", "Bailer, other or not stated")]
    X0, X1 = 560, 1500
    lo, hi = math.log10(0.8), math.log10(500)
    gx = lambda v: X0 + (math.log10(max(v, .8)) - lo) / (hi - lo) * (X1 - X0)
    out = ['<text x="80" y="68" font-size="31" font-weight="600" fill="#fff">What the drillers reported, and how they measured it</text>',
           '<text x="80" y="102" font-size="18.5" fill="#b9c9d0">Gallons a minute on the day each well was finished · supply-well reports within two miles of the outline · TWDB</text>']
    for v in (1, 2, 5, 10, 20, 50, 100, 200, 400):
        out.append(f'<line x1="{gx(v):.1f}" y1="150" x2="{gx(v):.1f}" y2="652" stroke="#26414b" stroke-width="1"/>' + axis_text(gx(v), 674, f"{v}"))
    out.append(axis_text((X0 + X1) / 2, 699, "gallons a minute, log scale", size=14))
    rng = np.random.default_rng(7)
    for i, (key, desc) in enumerate(rows):
        y = 196 + i * 122
        sel = [w for w in wells if (w["test"] == key if key != "other" else w["test"] not in ("Jetted", "Estimated", "Pump"))]
        figs = [w for w in sel if w.get("yield_gpm") is not None]
        zero = sum(1 for w in figs if w["yield_gpm"] == 0)
        med = float(np.median([w["yield_gpm"] for w in figs])) if figs else None
        col = TEST_COL.get(key if key != "other" else "Other")
        sub = f"{len(sel)} reports · {len(figs)} with a figure" + (f", {zero} of them zero" if zero else "")
        # how the figures were written: the records desk counts a pumping test only where the driller wrote one number
        fc = Counter(forms.get(w["report"]) or "not read" for w in figs)
        how = " · ".join(b for b in (f"{fc['number']} as one number" if fc["number"] else "",
                                     f'{fc["at least"]} "at least"' if fc["at least"] else "",
                                     f"{fc['range']} a range" if fc["range"] else "",
                                     f"{sum(fc.values()) - fc['number'] - fc['at least'] - fc['range']} other" if sum(fc.values()) - fc["number"] - fc["at least"] - fc["range"] else "") if b)
        g = [f'<text x="80" y="{y - 6}" font-size="22" font-weight="600" fill="#fff">{esc(desc)}</text>',
             f'<text x="80" y="{y + 21}" font-size="15" fill="#9fb3bb" font-family="IBM Plex Mono, monospace">{esc(sub)}</text>']
        if how and key != "other":
            g.append(f'<text x="80" y="{y + 41}" font-size="13.5" fill="#7f969f" font-family="IBM Plex Mono, monospace">{esc(how)}</text>')
        for w in figs:
            if not w["yield_gpm"]:
                continue
            jy = y + rng.uniform(-30, 30)
            hollow = forms.get(w["report"]) == "at least"
            g.append(f'<circle cx="{gx(w["yield_gpm"]):.1f}" cy="{jy:.1f}" r="4.2" fill="{"none" if hollow else col}" stroke="{col}" '
                     f'stroke-width="{1.8 if hollow else .5}" opacity=".88"/>')
        if med:
            lab = f"median {med:g}"
            g.append(f'<line x1="{gx(med):.1f}" y1="{y - 44}" x2="{gx(med):.1f}" y2="{y + 44}" stroke="#fff" stroke-width="3"/>'
                     f'<rect x="{gx(med) + 6:.1f}" y="{y - 63}" width="{len(lab) * 9.4 + 14:.1f}" height="25" rx="4" fill="rgba(8,15,20,.9)"/>'
                     f'<text x="{gx(med) + 13:.1f}" y="{y - 45}" font-size="16" font-weight="600" fill="#fff">{lab}</text>')
        out.append(f'<g{kattr(layers.get(key))}>{"".join(g)}</g>')
    out.append(f'<g{kattr(layers.get("note"))}><circle cx="90" cy="729" r="5.5" fill="none" stroke="#ffb648" stroke-width="2"/>'
               '<text x="106" y="735" font-size="16" fill="#d6e2e6">hollow: written as "at least". A figure is one well on one day: not a sustained rate, and never added to another.</text></g>')
    return svg_doc("".join(out))


def chart_period(wells: list, layers: dict):
    """Depth of the well, and where water stood while it was drilled, by period: the middle half of reports as a bar, the
    median as a line; reports counted. Returns the SVG and the figures it draws."""
    def yr(w):
        return int(w["completed"][:4]) if w.get("completed") else None
    periods = [("2001–2009", 2001, 2009), ("2010–2019", 2010, 2019), ("2020–2026", 2020, 2026)]
    out = ['<text x="80" y="68" font-size="31" font-weight="600" fill="#fff">Newer reports: deeper wells, water found deeper</text>',
           '<text x="80" y="102" font-size="18.5" fill="#b9c9d0">Supply-well reports within two miles · middle half of reports as a bar, the median as a line · feet below the surface</text>']
    Y0, Y1 = 172, 688
    dmax = 600
    gy = lambda v: Y0 + v / dmax * (Y1 - Y0)
    for v in range(0, dmax + 1, 100):
        out.append(f'<line x1="200" y1="{gy(v):.1f}" x2="1500" y2="{gy(v):.1f}" stroke="#26414b"/>' + axis_text(186, gy(v) + 5, f"{v} ft", anchor="end"))
    stats = {}
    for key, title, px in (("depth_ft", "Depth of the well", 250), ("level_ft", "Water level while drilling", 900)):
        out.append(f'<text x="{px + 240}" y="150" font-size="21" font-weight="600" fill="#fff" text-anchor="middle">{title}</text>')
        for i, (lab, a, b) in enumerate(periods):
            v = sorted(w[key] for w in wells if w.get(key) is not None and yr(w) is not None and a <= yr(w) <= b)
            if not v:
                continue
            q = lambda p: float(np.percentile(v, p))
            stats[f"{key} {lab}"] = {"reports": len(v), "p25": q(25), "median": q(50), "p75": q(75)}
            x = px + 40 + i * 150
            col = ["#8fb3c9", "#6fb3bf", "#ffb648"][i]
            g = (f'<rect x="{x}" y="{gy(q(25)):.1f}" width="96" height="{max(gy(q(75)) - gy(q(25)), 2):.1f}" rx="4" fill="{col}" opacity=".6"/>'
                 f'<line x1="{x - 8}" y1="{gy(q(50)):.1f}" x2="{x + 104}" y2="{gy(q(50)):.1f}" stroke="#fff" stroke-width="3.5"/>'
                 f'<rect x="{x + 18}" y="{gy(q(50)) - 33:.1f}" width="60" height="24" rx="4" fill="rgba(8,15,20,.88)"/>'
                 f'<text x="{x + 48}" y="{gy(q(50)) - 15:.1f}" font-size="18" font-weight="600" fill="#fff" text-anchor="middle">{q(50):.0f}</text>'
                 + axis_text(x + 48, 716, lab, size=14) + axis_text(x + 48, 738, f"{len(v)} reports", size=13, fill="#8fa4ad"))
            out.append(f'<g{kattr(layers.get(f"{key}{i}"))}>{g}</g>')
    return svg_doc("".join(out)), stats


def chart_levels(series: list, layers: dict) -> str:
    """Depth to water over time at the state's observation wells: deeper is lower on the chart."""
    t0, t1 = 2013.2, 2026.9
    out = ['<text x="80" y="68" font-size="31" font-weight="600" fill="#fff">Water levels at the state\'s observation wells</text>',
           '<text x="80" y="102" font-size="18.5" fill="#b9c9d0">Depth to water below the surface, as TWDB measured it · each line one well, its own aquifer and place</text>']
    X0, X1, Y0, Y1 = 190, 1290, 160, 690
    gx = lambda v: X0 + (v - t0) / (t1 - t0) * (X1 - X0)
    dmax = 240
    gy = lambda v: Y0 + v / dmax * (Y1 - Y0)
    for v in range(0, dmax + 1, 40):
        out.append(f'<line x1="{X0}" y1="{gy(v):.1f}" x2="{X1}" y2="{gy(v):.1f}" stroke="#26414b"/>' + axis_text(X0 - 14, gy(v) + 5, f"{v} ft", anchor="end"))
    for y in range(2014, 2027, 2):
        out.append(axis_text(gx(y), Y1 + 26, str(y)))
    for s in series:
        pts = []
        for d, v in s["series"]:
            try:
                yy = int(d[:4]) + (int(d[5:7]) - 1) / 12 + (int(d[8:10]) - 1) / 365
            except ValueError:
                continue
            if t0 <= yy <= t1 and v is not None:
                pts.append((gx(yy), gy(v)))
        if len(pts) > 1600:                                        # a recorder: thinned for the drawing
            pts = pts[:: max(1, len(pts) // 1600)]
        path = "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        g = (f'<path d="{path}" fill="none" stroke="{s["col"]}" stroke-width="2.4" opacity=".95"/>'
             + chip(1306, s["ly"], s["label"], 16, s["sub"], border=s["col"]))
        out.append(f'<g{kattr(layers.get(s["key"]))}>{g}</g>')
    return svg_doc("".join(out))


# ------------------------------------------------------------------------------------------------ the region and Texas
def _lonlat_frame(geoms, box):
    allg = unary_union(geoms)
    x0, y0, x1, y1 = allg.bounds
    k = math.cos(math.radians((y0 + y1) / 2))
    bx, by, bw, bh = box
    s = min(bw / ((x1 - x0) * k), bh / (y1 - y0))
    ox = bx + (bw - (x1 - x0) * k * s) / 2
    oy = by + (bh - (y1 - y0) * s) / 2
    X = lambda lon: ox + (lon - x0) * k * s
    Y = lambda lat: oy + (y1 - lat) * s

    def path(g, tol=0.0):
        if tol:
            g = g.simplify(tol)
        return "".join("M" + "L".join(f"{X(a):.1f},{Y(b):.1f}" for a, b in part.exterior.coords) + "Z"
                       for part in getattr(g, "geoms", [g]) if part.geom_type == "Polygon")
    return X, Y, path


def map_region(root: str, counties: list, tracts: list, layers: dict, box=(470, 30, 1090, 750)) -> str:
    """The Hill Country counties the five tracts are in, and their neighbours, with each tract's centre point."""
    gj = json.load(open(os.path.join(root, "data", "boundaries", "tx_counties.geojson")))
    feats = {f["properties"]["name"]: shape(f["geometry"]) for f in gj["features"]}
    X, Y, path = _lonlat_frame([feats[c] for c in counties if c in feats], box)
    hot = {t["county"] for t in tracts}
    out = []
    for c in counties:
        g = feats.get(c)
        if g is None:
            continue
        out.append(f'<path d="{path(g, 0.003)}" fill="{"#1f3d48" if c in hot else "#14232b"}" stroke="#35525d" stroke-width="1.2"/>')
        rp = g.representative_point()
        out.append(f'<text x="{X(rp.x):.1f}" y="{Y(rp.y) + (24 if c in hot else 5):.1f}" font-size="{14 if c in hot else 12.5}" fill="{"#9fb3bb" if c in hot else "#5d7680"}" '
                   f'text-anchor="middle" font-family="IBM Plex Mono, monospace">{esc(c.upper())}</text>')
    for t in tracts:
        x, y = X(t["lon"]), Y(t["lat"])
        dx, dy = t.get("off", (40, -30))
        a = "start" if dx >= 0 else "end"
        out.append(f'<g{kattr(layers.get(t["key"]))}><circle cx="{x:.1f}" cy="{y:.1f}" r="10" fill="{t.get("col", "#ffb648")}" stroke="#fff" stroke-width="2.6"/>'
                   + leader(x, y, x + dx, y + dy) + chip(x + dx + (8 if dx >= 0 else -8), y + dy + 6, t["label"], 18, t.get("sub"), a) + "</g>")
    return svg_doc("".join(out))


STAGE_COL = {"delivered": "#3fe08a", "ordered": "#4dc3ff", "quoted": "#ffb648", "quote pending": "#b98a3e", "acknowledged": "#8fa36a",
             "replied, a question or form open": "#5f8796", "requested, no reply recorded": "#33454d", "no bulk copy offered": "#a04848"}


def map_texas(root: str, stages: dict, layers: dict, box=(660, 24, 910, 770)) -> str:
    """Texas's 254 counties coloured by where each county's clerk records stand: stages = {county: stage}."""
    gj = json.load(open(os.path.join(root, "data", "boundaries", "tx_counties.geojson")))
    feats = [(f["properties"]["name"], shape(f["geometry"])) for f in gj["features"]]
    X, Y, path = _lonlat_frame([g for _, g in feats], box)
    groups: dict = {}
    for nm, g in feats:
        groups.setdefault(stages.get(nm, "requested, no reply recorded"), []).append(path(g, 0.01))
    out = [f'<path d="{"".join("".join(v) for v in groups.values())}" fill="#16252d" stroke="#2c434d" stroke-width=".7"/>']
    for st, paths in groups.items():
        out.append(f'<g{kattr(layers.get(st))}><path d="{"".join(paths)}" fill="{STAGE_COL.get(st, "#33454d")}" stroke="#0b141a" stroke-width=".8"/></g>')
    names = dict(feats)
    for nm, txt, dx, dy in (("Martin", "Martin: delivered", -80, -70), ("Bexar", "Bexar: ordered", 110, 50)):
        g = names.get(nm)
        if g is not None:
            c = g.representative_point()
            x, y = X(c.x), Y(c.y)
            a = "start" if dx >= 0 else "end"
            out.append(f'<g{kattr(layers.get("lab_" + nm))}>' + leader(x, y, x + dx, y + dy)
                       + chip(x + dx + (8 if dx >= 0 else -8), y + dy + 6, txt, 18, anchor=a) + "</g>")
    return svg_doc("".join(out))

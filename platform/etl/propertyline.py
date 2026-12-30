"""What the public registers place on a tract and beside it, measured from the tract's own line and not from its
centroid: the `property_line` and `property_line_wells` site lines, read at render time.

    import propertyline
    t = propertyline.tract(rec)                        # its shape, and whether that is its outline or a circle
    propertyline.search(t, propertyline.RECORDS)       # each register: its rows on the tract and beside it, how near
    propertyline.line(rec); propertyline.wells(rec)    # the two rows, or None

WHY. The other rows measure from the centroid, the one point a county file gives. On a large tract that point is far
from the fence. Measured 2026-12-30 over 2,020 tracts of 500 acres and more in all 253 counties, with their outlines: 89
have a leaking-tank release within half a mile of their own line, and for 30 of those the search about the centroid, out
to 2 km, finds none; of the 24 with a cemetery on the land, the page, which looks 500 m about the centroid, told one.

HOW FAR. The federal rule on environmental due diligence says which government records a buyer's review searches and
how far "from the subject property boundary" (40 CFR 312.26(c) and (d); RULES): a mile for Superfund sites and
hazardous waste facilities under corrective action; half a mile for cleanup programs, leaking tanks, landfills and
waste facilities. Registered tanks it asks for on the tract and on the property next door. Which property is next door
a point does not say, so they are counted within the half mile like the rest. The rule gives TCEQ's groundwater
contamination cases no distance of their own; half a mile is this module's.

THE LINE is, in this order: the outline the portal holds, where its number or its acres tie it to this account
(geometry.rings: app.overlay, outline.confirmed); the outline in the county's file (rings and the further pieces); or
a circle of the tract's acres about its centroid. The circle finds 58 of the 89 releases that the outlines find: a
square's corners reach a quarter farther than its circle, and a long tract's ends farther still. So the row says which
of the two it measured from, and of a circle never that a thing stands on the tract.

WHAT A FINDING IS NOT. A register's point can be an address. A release is a case the agency opened, and a closed one a
case it closed, not clean ground. This is a search of the registers held here, not a Phase I. No site, owner or operator
is named. Nothing is stamped, and no score reads it.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys
from typing import Any, NamedTuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path += [p for p in (HERE, ROOT) if p not in sys.path]
import aggregates                                                          # noqa: E402
import gwcontam                                                            # noqa: E402
import lpst                                                                # noqa: E402
import nidams                                                              # noqa: E402
import orphanwells                                                         # noqa: E402
import outfalls                                                            # noqa: E402
import pointgrid                                                           # noqa: E402
import pwssources                                                          # noqa: E402
import remediation                                                         # noqa: E402
import springs                                                             # noqa: E402
import superfundmap                                                        # noqa: E402
import uic                                                                 # noqa: E402
import wastesites                                                          # noqa: E402
import wellbores                                                           # noqa: E402
from landscore import acres_phrase                                         # noqa: E402
from pointgrid import MILE_M                                               # noqa: E402

# the laws the rows name, each with its passage on file
RULES = {"records": {"cite": "40 CFR 312.26", "url": "https://www.law.cornell.edu/cfr/text/40/312.26",
                     "excerpt": "sources/epa/40-cfr-312.26-records-review.excerpt.txt"},
         "supply": {"cite": "30 TAC 290.41(c)(1)",
                    "url": "https://www.law.cornell.edu/regulations/texas/30-Tex-Admin-Code-SS-290-41",
                    "excerpt": "sources/state/30-tac-290.41-supply-well-sites.excerpt.txt"},
         "cemetery": {"cite": "Health & Safety Code 711.035, 711.041",
                      "url": "https://tcss.legis.texas.gov/resources/HS/htm/HS.711.htm",
                      "excerpt": "sources/state/hs-711.035-and-711.041-cemeteries.excerpt.txt"}}
FACILITIES = os.path.join(ROOT, "data", "facilities")
SQM_PER_ACRE = 4046.8564224
FT_PER_M = 3.280839895
HALF = 0.5                                                 # miles
WELL_EASEMENT_M = 150 / FT_PER_M                           # 30 TAC 290.41(c)(1)(F)
TWIN_M = 1000.0                                            # a landfill of one TCEQ layer and the same one of the other
APART = 0.05                                               # drawn acres this far from the record's are said


# ------------------------------------------------------------------ the tract --

def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _areas(g):
    """A geometry's polygons alone: an outline that is mended can bring stray lines along."""
    import shapely
    parts = shapely.get_parts(shapely.get_parts(shapely.make_valid(g)))
    return shapely.union_all([p for p in parts if p.geom_type == "Polygon"])


def outline(pieces: list, lat: float, lon: float):
    """The outline in metres east and north of the centroid, or None where nothing is left of it. A piece is a list of
    rings, its holes among them; the map service gives several pieces as one list, so each ring turns what it holds:
    what was outside is in, what was inside is out."""
    import shapely
    kx, ky = pointgrid.local_m_per_deg(lat)
    whole = []
    for rings in pieces:
        piece = shapely.Polygon()
        for ring in rings:
            if len(ring) >= 4:
                held = _areas(shapely.Polygon([((p[0] - lon) * kx, (p[1] - lat) * ky) for p in ring]))
                piece = held if piece.is_empty else shapely.symmetric_difference(piece, held)
        whole.append(_areas(piece))
    g = shapely.union_all(whole)
    return None if g.is_empty else g


def tract(rec: dict) -> dict | None:
    """The tract's shape in metres about its centroid, with "basis": "outline", "circle" or "point"; None without a
    position. "acres" is the record's, "drawn" the outline's own, "reach_m" how far the shape goes from the centroid."""
    import shapely
    lat, lon = _num(rec.get("location.lat")), _num(rec.get("location.lon"))
    if lat is None or lon is None:
        return None
    acres = _num(rec.get("parcel.gross_acres")) or _num(rec.get("parcel.acquisition_acres")) or 0.0
    t: dict = {"lat": lat, "lon": lon, "acres": acres, "drawn": None, "year": None}
    for rings, more, year in ((rec.get("geometry.rings"), [], rec.get("geometry.rings_year")),
                              (rec.get("rings"), rec.get("parcel.part_rings") or [], None)):
        shape = outline([rings, *more], lat, lon) if rings else None
        if shape is not None:
            xy = shapely.get_coordinates(shape)
            return {**t, "basis": "outline", "shape": shape, "drawn": shape.area / SQM_PER_ACRE, "year": year,
                    "reach_m": float(((xy ** 2).sum(axis=1) ** 0.5).max())}
    r, middle = math.sqrt(max(acres, 0.0) * SQM_PER_ACRE / math.pi), shapely.Point(0.0, 0.0)
    return {**t, "basis": "circle" if r else "point", "shape": middle.buffer(r, quad_segs=32) if r else middle,
            "reach_m": r}


# -------------------------------------------------------------- the registers --

class Kind(NamedTuple):
    key: str
    one: str
    many: str
    miles: float = HALF


class Held(NamedTuple):
    """A register's points as two arrays of degrees, the row behind each, and which rows are this kind's."""
    lats: Any
    lons: Any
    row: Any                                               # index -> row
    keep: Any = None                                       # row -> whether it counts; every one without it


# What the federal rule has a buyer's review look for, at its distances, and what else stands on a tract or at its fence
RECORDS = (Kind("superfund", "Superfund site", "Superfund sites", 1.0),
           Kind("corrective", "hazardous waste corrective action listing",
                "hazardous waste corrective action listings", 1.0),
           Kind("tanks", "leaking fuel tank release", "leaking fuel tank releases"),
           Kind("cleanup", "cleanup program listing", "cleanup program listings"),
           Kind("contamination", "open groundwater contamination case", "open groundwater contamination cases"),
           Kind("waste", "landfill or waste facility", "landfills or waste facilities"),
           Kind("registered", "registered fuel tank facility", "registered fuel tank facilities"))
BESIDE = (Kind("cemetery", "cemetery", "cemeteries"),
          Kind("supply", "public supply well", "public supply wells"),
          Kind("springs", "mapped spring", "mapped springs"),
          Kind("dams", "dam", "dams"),
          Kind("outfalls", "wastewater outfall", "wastewater outfalls"),
          Kind("quarries", "registered quarry or pit", "registered quarries or pits"),
          Kind("towers", "tower or structure of 200 ft or more", "towers or structures of 200 ft or more"))
WELLS = (Kind("wellbores", "oil or gas wellbore", "oil or gas wellbores"),
         Kind("injection", "injection or disposal well with no plugging report",
              "injection or disposal wells with no plugging report"),
         Kind("orphans", "well on its list of orphans", "wells on its list of orphans"),
         Kind("oil_waste", "commercial oil and gas waste site", "commercial oil and gas waste sites"))


@functools.lru_cache(maxsize=None)
def _layer(name: str) -> dict[str, list[dict]]:
    """{kind: rows} of one of the map's facility layers. A row its source gives no position stands at 0, 0 there and is
    left out. "same" is TCEQ's number of a regulated entity: a facility of two rows is one facility."""
    out: dict[str, list[dict]] = {}
    path = os.path.join(FACILITIES, name + ".geojson")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for f in json.load(fh).get("features") or []:
                lon, lat = ((f.get("geometry") or {}).get("coordinates") or (None, None))[:2]
                p = f.get("properties") or {}
                if lat and lon:
                    out.setdefault(str(p.get("KIND")), []).append(
                        {"lat": lat, "lon": lon, "same": p.get("ID"), "ft": p.get("AGL_FT")})
    return out


def _waste() -> list[dict]:
    """TCEQ's landfills, solid waste and hazardous waste facilities. Two of its layers map the same landfills, each
    under a number and at a point of its own (188 of 193 within a kilometre): such a pair is one facility."""
    import numpy as np
    layer = _layer("tceq_sites")
    msw, out = layer.get("msw", []), []
    lats, lons = np.array([m["lat"] for m in msw], dtype=float), np.array([m["lon"] for m in msw], dtype=float)
    for r in layer.get("landfill", ()):
        d = pointgrid.distances_m(r["lat"], r["lon"], lats, lons)
        twin = msw[int(d.argmin())] if len(msw) and d.min() <= TWIN_M else r
        out.append(dict(r, same=twin["same"]))
    return [*msw, *layer.get("ihw", ()), *out]


def _held(points, keep=None) -> Held | None:
    """A module's placed points: its list of rows, or the packed rows of pointgrid.Points. None where it holds none."""
    import numpy as np
    if not len(points):
        return None
    if isinstance(points, pointgrid.Points):
        return Held(points.lats, points.lons, points.__getitem__, keep)
    rows = [r for r in points if r.get("lat") is not None and r.get("lon") is not None]
    return Held(np.array([r["lat"] for r in rows], dtype=float), np.array([r["lon"] for r in rows], dtype=float),
                rows.__getitem__, keep)


@functools.lru_cache(maxsize=None)
def _register(key: str) -> Held | None:
    """The points of a kind; None where its store is not held here."""
    tceq = _layer("tceq_sites") if key in ("superfund", "cleanup", "registered") else {}
    if key == "superfund":
        return _held(tceq.get("superfund", []))
    if key == "corrective":
        return _held(remediation._load()[1], lambda r: r["program"] == "ihwca")
    if key == "cleanup":
        mine = [r for r in remediation._load()[1] if r["program"] != "ihwca"]
        return _held([*mine, *tceq.get("brownfield", ()), *tceq.get("drycleaner", ())] if mine else [])
    if key == "tanks":
        return _held(lpst._load()[1])
    if key == "contamination":
        return _held(gwcontam._load()[1], lambda r: r.get("active"))
    if key == "waste":
        return _held(_waste())
    if key == "registered":
        return _held(tceq.get("pst", []))
    if key == "cemetery":
        return _held(_layer("structures").get("cemetery", []))
    if key == "supply":
        return _held(pwssources._load()[1], lambda r: r.get("kind") == "well")
    if key == "springs":
        return _held(springs._load()["springs"])
    if key == "dams":
        return _held(nidams._load()[1])
    if key == "outfalls":
        return _held(outfalls._load()[1])
    if key == "quarries":
        return _held(aggregates._load()[1])
    if key == "towers":
        return _held(_layer("obstacles").get("obstacle", []))
    if key == "injection":
        return _held(uic._load()[1], lambda r: not r.get("plugged"))
    if key == "orphans":
        return _held(orphanwells._load()[1])
    if key == "oil_waste":
        return _held(wastesites._load()[1])
    m, c = wellbores._load()                               # (its rows are places in its columns, as tally takes them)
    return Held(c["lat_deg"], c["lon_deg"], int) if m else None


# ----------------------------------------------------------------- the search --

def _boundaries(t: dict, far_m: float) -> list[float]:
    """How far the Superfund boundaries that EPA draws lie from the tract's line, those within reach, nearest first."""
    import shapely
    if not superfundmap.has_layer():
        return []
    kx, ky = pointgrid.local_m_per_deg(t["lat"])
    x0, y0, x1, y1 = t["shape"].bounds
    north, east = (max(abs(y0), abs(y1)) + far_m) / ky, (max(abs(x0), abs(x1)) + far_m) / kx
    out = []
    for f in superfundmap._ov().near(t["lat"], t["lon"], superfundmap.LAYER, north, east):
        site = shapely.transform(shapely.geometry.shape(f["geometry"]), lambda a: (a - (t["lon"], t["lat"])) * (kx, ky))
        d = float(shapely.distance(t["shape"], shapely.make_valid(site)))
        if d <= far_m:
            out.append(d)
    return sorted(out)


def _points(t: dict, held: Held, far_m: float) -> list[tuple[float, Any]]:
    """[(metres from the tract's line, 0 on the tract; row)] of a register's points within reach, nearest first."""
    import numpy as np
    import shapely
    kx, ky = pointgrid.local_m_per_deg(t["lat"])
    x0, y0, x1, y1 = t["shape"].bounds
    box = np.nonzero((held.lats >= t["lat"] + (y0 - far_m) / ky) & (held.lats <= t["lat"] + (y1 + far_m) / ky)
                     & (held.lons >= t["lon"] + (x0 - far_m) / kx) & (held.lons <= t["lon"] + (x1 + far_m) / kx))[0]
    if not len(box):
        return []
    d = shapely.distance(shapely.points((held.lons[box] - t["lon"]) * kx, (held.lats[box] - t["lat"]) * ky), t["shape"])
    rows = [(float(m), held.row(int(i))) for m, i in zip(d, box) if m <= far_m]      # (read in the order filed)
    rows = [x for x in rows if held.keep is None or held.keep(x[1])]
    rows.sort(key=lambda x: x[0])
    once, out = set(), []
    for m, r in rows:                                      # a facility that stands twice, at its nearest point
        same = r.get("same") if isinstance(r, dict) else None
        if same is None or same not in once:
            once.add(same)
            out.append((m, r))
    return out


def search(t: dict | None, kinds: tuple[Kind, ...]) -> list[dict]:
    """For each kind whose register is held here: its rows "on" the tract (or inside what stands for it), and "near",
    [(metres, row)] of those within the kind's distance of its line, nearest first."""
    out = []
    for k in kinds if t else ():
        held = _register(k.key)
        if t is None or held is None:
            continue
        hits = _points(t, held, k.miles * MILE_M)
        if k.key == "superfund":                           # EPA's boundary of a site reaches farther than its point
            drawn = _boundaries(t, k.miles * MILE_M)
            hits = [(min(m, d), r) for (m, r), d in zip(hits, drawn + [math.inf] * len(hits))] + [
                (d, {}) for d in drawn[len(hits):]]
        out.append({"kind": k, "on": [r for m, r in hits if m <= 0], "near": [x for x in hits if x[0] > 0]})
    return out


# ------------------------------------------------------------------ the words --

def far(m: float) -> str:
    """'300 ft', '0.2 mi'."""
    return f"{max(round(m * FT_PER_M, -1), 10):,.0f} ft" if m < MILE_M / 10 else f"{m / MILE_M:,.1f} mi"


def _list(items: list[str], word: str = "and") -> str:
    """'a, b and c'; with "or" a comma before the last too, since one of the things looked for is itself "a or b"."""
    if len(items) < 3:
        return f" {word} ".join(items)
    return ", ".join(items[:-1]) + (", or " if word == "or" else " and ") + items[-1]


STATUS = {"O": "operational", "A": "abandoned", "P": "proposed", "E": "for emergencies"}     # build_pws_source_wells'


def _state(key: str, rows: list) -> str:
    """What the register itself says of these rows, where that changes what they mean."""
    n = len(rows)
    if key == "tanks":
        live = sum(1 for r in rows if r.get("open"))
        return ("still open" if live else "closed") if n == 1 else f"{live or 'none'} still open"
    if key == "supply":
        live, code = sum(1 for r in rows if r.get("status") == "O"), rows[0].get("status")
        if n == 1:
            return STATUS.get(code, f"status code {code}") if code else "no status given"
        return "all operational" if live == n else f"{live or 'none'} operational"
    if key == "dams":
        high = sum(1 for r in rows if r.get("hazard") == "High")
        return "" if not high else ("" if n == 1 else f"{high} ") + "of the high hazard class"
    if key == "towers":
        tall = max((_num(r.get("ft")) or 0.0 for r in rows), default=0.0)
        return "" if not tall else ("" if n == 1 else "the tallest ") + f"{tall:,.0f} ft high"
    if key == "wellbores":
        w = wellbores.tally(rows)
        if n == 1:
            return ("with a plugging report" if w["w3"] else "with casing on file and no plugging report" if w["casing"]
                    else "with neither a plugging report nor casing on file")
        return f"{w['w3'] or 'none'} with a plugging report" + (
            f", {w['neither']} with neither that nor casing on file" if w["neither"] else "")
    return ""


def _item(k: Kind, rows: list, m: float | None = None, more: str = "") -> str:
    """'1 dam (0.5 mi)', '3 more public supply wells (the nearest 160 ft; 2 operational)'."""
    n = len(rows)
    bits = [] if m is None else [("" if n == 1 else "the nearest ") + far(m)]
    bits += [s for s in (_state(k.key, rows),) if s]
    return f"{n:,} {more}{k.one if n == 1 else k.many}" + (f" ({'; '.join(bits)})" if bits else "")


# what stands for the tract: how a thing on it is told, and its edge
PLACE = {"outline": ("on the tract", "its line"), "circle": ("inside it", "it"), "point": ("at that point", "it")}


def _said(t: dict, found: list[dict], who: str) -> str:
    """What was found on the tract, then beside it, then what was looked for and not found."""
    place, edge = PLACE[t["basis"]]
    on = [_item(f["kind"], f["on"]) for f in found if f["on"]]
    s = f"{who} place " + (f"{place} {_list(on)}" if on else f"nothing {place}")
    missed = []
    for miles, reach in ((HALF, "half a mile of"), (1.0, "a mile of")):
        mine = [f for f in found if f["kind"].miles == miles]
        near = [_item(f["kind"], [r for _m, r in f["near"]], f["near"][0][0], "more " if f["on"] else "")
                for f in mine if f["near"]]
        none = [f["kind"].one for f in mine if not f["on"] and not f["near"]]
        s += f"; within {reach} {edge} {_list(near)}" if near else ""
        missed += [f"no {_list(none, 'or')} within {reach} {edge}"] if none else []
    return s + (f". They place {', and '.join(missed)}" if missed else "")


def _stands(t: dict) -> str:
    """What stands for the tract where no outline does, before the finding."""
    if t["basis"] == "outline":
        return ""
    if t["basis"] == "point":
        return ("neither an outline nor an acreage of this account is held here, so the centroid alone stands for the "
                "tract. ")
    return (f"no outline tied to this account is held here, so a circle of its {acres_phrase(t['acres'])} about the "
            f"centroid, {far(t['reach_m'])} to its edge, stands for the tract. ")


def basis(t: dict) -> str:
    """After the finding: the line it was measured from, and where the rows beside it measure from."""
    if t["basis"] == "point":
        return "How far the tract reaches from that point is not known here"
    if t["basis"] == "circle":
        return ("A square's corners reach a quarter farther than its circle and a long tract's ends more, so only the "
                "outline tells what stands on the tract")
    apart = bool(t["acres"]) and abs(t["drawn"] - t["acres"]) > APART * t["acres"]
    return ("Measured from the tract's own outline" + (f" on the {t['year']} roll" if t["year"] else "")
            + (f", which draws {t['drawn']:,.0f} acres against the record's {t['acres']:,.0f}" if apart else "")
            + f"; its farthest corner lies {far(t['reach_m'])} from the centroid, the point the other rows here "
              "measure their distances from")


def _laws(found: list[dict]) -> str:
    """What a cemetery on the tract, or a public supply well on it or within 150 ft of its line, asks of a plan."""
    by = {f["kind"].key: [(0.0, r) for r in f["on"]] + f["near"] for f in found}
    out = ""
    if any(m <= 0 for m, _r in by.get("cemetery", ())):
        out += (". Ground with burials may be used for nothing else until a court removes its dedication, no street or "
                "utility line may cross it without consent, and visitors may cross the land around it to reach it "
                f"where no public way does ({RULES['cemetery']['cite']})")
    if any(m <= WELL_EASEMENT_M and r.get("status") != "A" for m, r in by.get("supply", ())):
        out += (". The State asks for an easement over the 150 ft around a public supply well, or a substitute it "
                "accepts, that keeps septic drainfields, fuel tanks and other hazards off that ground "
                f"({RULES['supply']['cite']}(F)): read the title for one")
    return out


def _row(t: dict, name: str, who: str, found: list[dict], tail: str) -> str:
    stands = _stands(t)
    said = _said(t, found, who)
    return f"{name}: {stands}{said[0].upper() if stands else said[0]}{said[1:]}{_laws(found)}. {basis(t)} — {tail}"


def line(rec: dict) -> str | None:
    """The property_line row, or None without a position or without the registers a buyer's review begins with."""
    t = tract(rec)
    asked = search(t, RECORDS)
    if t is None or not asked:
        return None
    return _row(t, "property line", "the registers held here", asked + search(t, BESIDE),
                f"the distances are those a buyer's environmental review searches from the boundary "
                f"({RULES['records']['cite']}); a register's point can be an address, a site its register does not "
                "place is not counted, a closed case is not a finding of clean ground, and this is not a Phase I")


def wells(rec: dict) -> str | None:
    """The property_line_wells row: oil and gas wells on the tract and beside it, or None without a position or a
    store."""
    t = tract(rec)
    found = search(t, WELLS)
    if t is None or not found:
        return None
    return _row(t, "wells at the property line", "the Railroad Commission's records", found,
                "a wellbore is placed where it ends, which for a horizontal well can be a mile from where it was "
                "drilled, and a plugging report is a report filed, not plugs found sound")

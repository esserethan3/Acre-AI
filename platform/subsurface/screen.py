"""The well screener: structured filters over a scene's wells, and a sentence read into those filters.

The sentence is read by fixed patterns, never by a model, and the result is the filters, which the page shows for the
user to edit before anything is run: a word the patterns do not read is listed as not understood, never guessed. The
answer to a screen is always the scene's own wells, filtered and sorted: nothing in a reply is generated.

What can be screened beyond the scene's own fields: an operator by its Commission number (P-5), the number of record
of the bore's lease or gas well now or the last before it left the cycle (operators.py); a county by the API number's
code; a distance from a point or from the property's survey polygon; an area a person draws, in which a well's
surface location or any point of its path in plan must lie; and a lease by the Commission's lease or gas well id and a
field by its number, as the monthly extract files them for the bore (a bore with none on file is left out); and a
tract round the property by its section, block or abstract on the Commission's survey drawing, in which a well's
surface location or any point of its path in plan must lie; and a distance from a line in service on the Commission's
pipeline layer, of any commodity or of one, where the area's read of the layer reaches (pipelines.py).

What cannot be screened, and why: an operator, a lease, a well or a survey by name (names are not stored, under
this work's data rules; a survey's name is a grantee's); a distance from infrastructure no read here holds (pits,
transfer routes, water lines), or from a pipeline where the read does not reach all round a well.

Saved screens (a watchlist of a sort): a workspace keeps a screen's statement and the wells it matched when saved, or
when last marked seen; listed again, it says which wells have entered and which have left since.

Table (created when the module is bound; additive; ROLLBACK drops it):
    subsurface_screens  a saved screen: its name, property, statement, the wells matched when last seen, who, when
"""

from __future__ import annotations

import csv
import datetime as _dt
import io
import json
import math
import re

from . import formations as F, pipelines as P

SCHEMA = """
create table if not exists subsurface_screens (id integer primary key, workspace_id integer not null,
    name text not null, pid text not null, body_json text not null, apis_json text not null, created_by integer,
    created_at real not null, seen_at real);
create index if not exists subsurface_screens_ws on subsurface_screens (workspace_id);
"""
ROLLBACK = "drop table if exists subsurface_screens;"


def ensure(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


def _tvd(w: dict):
    """A horizontal's landing depth, else the total depth as filed: feet below the elevation point."""
    if w.get("horizontal"):
        return (w.get("derived") or {}).get("landing_tvd_ft")
    return (w.get("depths") or {}).get("total_depth_ft")


def _plan_points(w: dict) -> list:
    pts = [(p[0], p[1]) for p in (w.get("path") or [])]
    s = w.get("surface") or {}
    if s.get("x") is not None:
        pts.append((s["x"], s["y"]))
    return pts


def _number(f: dict, key: str, lo: float = 0.0):
    v = f.get(key)
    if v is None or v == "":
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{key} is a number")
    if v < lo:
        raise ValueError(f"{key} is at least {lo:g}")
    return v


def _within(v, lo=None, hi=None) -> bool:
    """A figure the record gives, inside the range; a figure it does not give is never inside, nor nought."""
    return v is not None and (lo is None or v >= lo) and (hi is None or v <= hi)

SORTS = {
    "cum_oil": lambda w: ((w.get("production") or {}).get("cumulative") or {}).get("oil_bbl"),
    "first12_oil": lambda w: ((w.get("production") or {}).get("first_12_months") or {}).get("oil_bbl"),
    "lateral": lambda w: (w.get("depths") or {}).get("lateral_ft"),
    "completed": lambda w: (w.get("dates") or {}).get("completed"),
    "under_ft": lambda w: (w.get("relation") or {}).get("path_under_property_plan_ft"),
    "water": lambda w: ((w.get("completion") or {}).get("frac") or {}).get("base_water_gal"),
}


_LEASE = re.compile(r"^(?:([OG])[\s-]*)?(?:(\d{1,2}[A-Z]?)[\s-]+)?(\d{1,6})$")


def _leases(w: dict) -> list:
    """The leases and gas wells the monthly extract files the bore on: their ids, field and operator numbers."""
    return ((w.get("production") or {}).get("monthly") or {}).get("leases") or []


def _lease_key(s: str) -> tuple:
    """(kind, district, number) from a lease id as a person writes it: O-10-nnnnnn, 10-nnnnnn or the number alone."""
    m = _LEASE.match(s.strip().upper())
    if not m:
        raise ValueError("lease is the Commission's lease or gas well id: kind, district and number (O-10-nnnnnn), "
                         "district and number, or the number alone")
    kind, dist, num = m.groups()
    return kind, dist.zfill(2) if dist else None, num.lstrip("0") or "0"


def _lease_hit(key: tuple, lease: dict) -> bool:
    p = str(lease.get("lease") or "").split("-")
    if len(p) != 3:
        return False
    kind, dist, num = key
    return num == (p[2].lstrip("0") or "0") and dist in (None, p[1]) and kind in (None, p[0])


def _disposal(injection: dict | None) -> list:
    """The disposal wells (UIC types 1 and 2) round the property, as points of the scene's frame."""
    return [(q["x"], q["y"]) for q in (injection or {}).get("wells") or [] if q.get("type") in ("1", "2")]


def _nearest(w: dict, pts: list):
    """Feet from a well's surface location to the nearest of the points, or None where either is missing."""
    s = w.get("surface") or {}
    if s.get("x") is None or not pts:
        return None
    return round(min(math.hypot(s["x"] - x, s["y"] - y) for x, y in pts))


def _touches(w: dict, poly) -> bool:
    """A well's surface location in the polygon, or its path crossing it in plan."""
    from shapely.geometry import LineString, Point

    pts = _plan_points(w)
    return bool(pts) and (Point(pts[-1]).intersects(poly) or (len(pts) > 2 and LineString(pts[:-1]).intersects(poly)))


def tract_label(t: dict) -> dict:
    """A tract by its numbers: section, block and abstract (the drawing's county code taken off), never a name."""
    ab = str(t.get("abstract") or "")
    return {"section": str(t.get("section") or ""), "block": str(t.get("block") or ""),
            "abstract": ab[3:] if len(ab) > 3 else ab}


def tract_text(t: dict) -> str:
    lab = tract_label(t)
    return f"Section {lab['section']}, Block {lab['block']}, Abstract {lab['abstract']}"


def _tract_hit(t: dict, want: dict) -> bool:
    lab = tract_label(t)
    if "section" in want and lab["section"].upper() != want["section"].strip().upper():
        return False
    if "block" in want and " ".join(lab["block"].upper().split()) != " ".join(want["block"].upper().split()):
        return False
    if "abstract" in want:
        d = "".join(ch for ch in want["abstract"] if ch.isdigit()).lstrip("0")
        if d not in (lab["abstract"].lstrip("0"), str(t.get("abstract") or "").lstrip("0")):
            return False
    return True


def _surface_tracts(ws: list, tracts: list) -> dict:
    """{api: the tract holding the well's surface location}, by number."""
    from shapely.geometry import Point, Polygon

    polys = [(Polygon(t["ring"]).buffer(0), tract_label(t)) for t in tracts]
    out = {}
    for w in ws:
        s = w.get("surface") or {}
        if s.get("x") is None:
            continue
        p = Point(s["x"], s["y"])
        out[w["api"]] = next((lab for poly, lab in polys if poly.covers(p)), None)
    return out


FOOTAGE_IS_NOT = ("the path's plan length inside each tract of the Commission's survey drawing: a research figure, "
                  "not an allocation, a unit share or a royalty entitlement, and the drawing is not a title survey")


def footage_by_tract(w: dict, tracts: list) -> list[dict]:
    """The tracts a well's path crosses in plan, by number, with the plan length inside each and the part of it that
    the completion's perforated interval covers where that is placed on the path; longest first."""
    from . import measure as M

    path = w.get("path") or []
    perfs = [p["path"] for p in w.get("perforations") or [] if p.get("path")]
    out = []
    for t in tracts:
        ring = t.get("ring")
        if not ring or len(path) < 2:
            continue
        f = M.footage_inside(path, [ring])["plan_ft"]
        if f < 1:
            continue
        pf = sum(M.footage_inside(pp, [ring])["plan_ft"] for pp in perfs) if perfs else None
        out.append({**tract_label(t), "plan_ft": round(f), "perforated_plan_ft": None if pf is None else round(pf)})
    return sorted(out, key=lambda r: -r["plan_ft"])


def _unit_of(w: dict) -> set[str]:
    out = set()
    land = (w.get("landing") or {}).get("unit")
    if land:
        out.add(land)
        if F.PARENT.get(land):
            out.add(F.PARENT[land])
    return out


def run(wells: list[dict], f: dict, limit: int = 200, rings: list | None = None, tracts: list | None = None,
        injection: dict | None = None, pipelines: dict | None = None) -> dict:
    """The scene's wells through the filters; rings are the property's survey polygon in the scene's frame, for a
    distance from the property; tracts are the survey drawing's tracts round it ({section, block, abstract, ring});
    injection is the UIC wells round it (uic.near), for a distance from a disposal well; pipelines is the area's read
    of the Commission's pipeline layer (pipelines.frame_lines), for a distance from a line in service."""
    notes = []
    sel = list(wells)
    if f.get("operator"):
        from . import operators as OP

        want = {o.strip() for o in str(f["operator"]).split(",") if o.strip()}
        for o in want:
            OP.valid(o)
        sel = [w for w in sel if OP.of_bore(w["api"])[0] in want]
        notes.append("operator is the number of record of the bore's lease or gas well now, or the last before it "
                     "left RRC's cycle: a number, never a name")
    if f.get("county"):
        cs = {c.strip().zfill(3) for c in str(f["county"]).split(",") if c.strip()}
        if not all(c.isdigit() and len(c) == 3 for c in cs):
            raise ValueError("county is the API number's three-digit county code")
        sel = [w for w in sel if str(w.get("api8") or "")[:3] in cs]
    if f.get("play"):
        p = str(f["play"]).lower()
        sel = [w for w in sel if p in str(w.get("play") or "").lower()]
    if f.get("api"):
        d = "".join(ch for ch in str(f["api"]) if ch.isdigit())
        if len(d) < 3:
            raise ValueError("api is at least three digits of an API number")
        sel = [w for w in sel if d in "".join(ch for ch in str(w["api"]) if ch.isdigit())]
    if f.get("lease"):
        keys = [_lease_key(x) for x in str(f["lease"]).split(",") if x.strip()]
        n0 = len(sel)
        sel = [w for w in sel if any(_lease_hit(k, L) for k in keys for L in _leases(w))]
        notes.append(f"lease is the Commission's lease or gas well id the monthly extract files the bore on; a bore "
                     f"with none on file is left out ({n0 - len(sel)} left out or on another)")
    if f.get("field"):
        fs = ["".join(ch for ch in x if ch.isdigit()) for x in str(f["field"]).split(",") if x.strip()]
        if not fs or not all(5 <= len(x) <= 8 for x in fs):
            raise ValueError("field is the Commission's field number: eight digits, or the first five for every "
                             "reservoir of the field")
        n0 = len(sel)
        sel = [w for w in sel if any(str(L.get("field_no") or "").startswith(x) for x in fs for L in _leases(w))]
        notes.append(f"field is the field number of a lease the bore is filed on; a bore with none on file is left "
                     f"out ({n0 - len(sel)} left out or in another)")
    for key, cmp in (("permitted_since", lambda d, v: d >= v), ("permitted_before", lambda d, v: d < v)):
        if f.get(key):
            v = str(f[key])
            if not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", v):
                raise ValueError(f"{key} is a date, YYYY or YYYY-MM-DD")
            sel = [w for w in sel if (w["dates"].get("permit_issued") or "")
                   and cmp(w["dates"]["permit_issued"][: len(v)], v)]
    lo, hi = _number(f, "min_tvd_ft"), _number(f, "max_tvd_ft")
    if lo is not None or hi is not None:
        n0 = len(sel)
        sel = [w for w in sel if _within(_tvd(w), lo, hi)]
        notes.append(f"depth is a horizontal's landing depth or a well's total depth as filed; wells without one are "
                     f"left out, not counted as nought ({n0 - len(sel)} left out or outside the range)")
    v = _number(f, "min_cum_oil_bbl")
    if v is not None:
        sel = [w for w in sel if _within(SORTS["cum_oil"](w), v)]
        notes.append("oil to date is on its reporting basis: a lease's oil, shared by its wells, is not one well's")
    v = _number(f, "min_water_gal")
    if v is not None:
        n0 = len(sel)
        sel = [w for w in sel if _within(SORTS["water"](w), v)]
        notes.append(f"water is the frac job's base water as disclosed to FracFocus; a well without a disclosure is "
                     f"left out, not counted as nought ({n0 - len(sel)} left out or under the least)")
    near = f.get("near")
    if near:
        try:
            nx, ny, nft = float(near["x"]), float(near["y"]), float(near["ft"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("near is a point in the scene's frame and a distance: x, y, ft")
        sel = [w for w in sel if (w.get("surface") or {}).get("x") is not None
               and math.hypot(w["surface"]["x"] - nx, w["surface"]["y"] - ny) <= nft]
    v = _number(f, "max_from_property_ft")
    if v is not None:
        if not rings:
            raise ValueError("the property has no survey polygon in the scene: no distance from it")
        from shapely.geometry import Point, Polygon

        poly = Polygon([(p[0], p[1]) for p in rings[0]])
        sel = [w for w in sel if (w.get("surface") or {}).get("x") is not None
               and poly.distance(Point(w["surface"]["x"], w["surface"]["y"])) <= v]
        notes.append("distance from the property is from the well's surface location to the survey polygon")
    disp = _disposal(injection)
    v = _number(f, "max_from_disposal_ft")
    if v is not None:
        if not disp:
            raise ValueError("no disposal well is held round this property: no distance from one")
        sel = [w for w in sel if _within(_nearest(w, disp), None, v)]
        notes.append(f"distance from a disposal well is from the well's surface location to the nearest of the "
                     f"{len(disp)} disposal wells (UIC types 1 and 2) held round the property, surface to surface")
    v = _number(f, "max_from_pipeline_ft")
    if v is not None or f.get("pipeline_commodity"):
        if v is None:
            raise ValueError("pipeline_commodity goes with max_from_pipeline_ft, a distance in feet")
        if not pipelines:
            raise ValueError("no read of the Commission's pipeline layer is held round this property: no distance from "
                             "a pipeline")
        com = _pipe_commodity(f.get("pipeline_commodity"), pipelines)
        keep, edge = [], 0
        for w in sel:
            s = w.get("surface") or {}
            if s.get("x") is None:
                continue
            d, room = P.nearest_ft(pipelines, s["x"], s["y"], com)
            if d is not None and d <= v:
                keep.append(w)
            elif room < v:
                edge += 1
        sel = keep
        notes.append(f"distance from a pipeline is from the well's surface location to the nearest line in service "
                     f"{'carrying ' + com.lower() + ' ' if com else ''}on the Commission's layer (read "
                     f"{pipelines['read']}): a map-scale drawing, not a survey")
        if edge:
            notes.append(f"{edge} well{'s' if edge != 1 else ''} too near the edge of the layer's read to say: "
                         "left out, not counted as far")
    area = f.get("polygon")
    if area:
        try:
            ring = [(float(p[0]), float(p[1])) for p in area]
        except (TypeError, ValueError, IndexError):
            raise ValueError("polygon is a list of [x, y] points in the scene's frame")
        if len(ring) < 3:
            raise ValueError("polygon has at least three points")
        from shapely.geometry import Polygon

        poly = Polygon(ring).buffer(0)
        if poly.is_empty:
            raise ValueError("polygon encloses no area")
        sel = [w for w in sel if _touches(w, poly)]
        notes.append(f"the drawn area ({poly.area / 43560:,.0f} acres) holds a well whose surface location lies in "
                     "it or whose path crosses it in plan")
    want_t = {k: str(f[k]) for k in ("section", "block", "abstract") if str(f.get(k) or "").strip()}
    if want_t:
        if "abstract" in want_t and not any(ch.isdigit() for ch in want_t["abstract"]):
            raise ValueError("abstract is a number: 346 or A-346")
        if not tracts:
            raise ValueError("no tract outlines are held round this property: no section, block or abstract to screen")
        hits = [t for t in tracts if _tract_hit(t, want_t)]
        if not hits:
            raise ValueError("no tract held round this property has that section, block and abstract")
        from shapely.geometry import Polygon

        polys = [Polygon(t["ring"]).buffer(0) for t in hits]
        sel = [w for w in sel if any(_touches(w, p) for p in polys)]
        said = "; ".join(tract_text(t) for t in hits[:4]) + ("; and more" if len(hits) > 4 else "")
        notes.append(f"{'the tract' if len(hits) == 1 else f'the {len(hits)} tracts'} ({said}) of the Commission's "
                     "survey drawing hold a well whose surface location lies in one or whose path crosses one in plan; "
                     "survey names are not kept")
    if f.get("unit"):
        want = {u.strip() for u in str(f["unit"]).split(",") if u.strip()}
        canon = {F.read_name(u) or u for u in want}
        sel = [w for w in sel if _unit_of(w) & canon]
        notes.append("unit is the landing read against the area's filed formation tops: an inference, not a log pick")
    if f.get("class"):
        cs = {c.strip().upper() for c in str(f["class"]).split(",")}
        if not cs <= {"A", "B", "C", "D"}:
            raise ValueError("class is A, B, C or D")
        sel = [w for w in sel if w["class"] in cs]
    if "horizontal" in f:
        sel = [w for w in sel if bool(w.get("horizontal")) == bool(f["horizontal"])]
    for key, cmp in (("completed_since", lambda d, v: d >= v), ("completed_before", lambda d, v: d < v)):
        if f.get(key):
            v = str(f[key])
            if not re.fullmatch(r"\d{4}(-\d{2}(-\d{2})?)?", v):
                raise ValueError(f"{key} is a date, YYYY or YYYY-MM-DD")
            sel = [
                w for w in sel if (w["dates"].get("completed") or "") and cmp(w["dates"]["completed"][: len(v)], v)
            ]
    if "under_property" in f:
        sel = [
            w
            for w in sel
            if bool((w["relation"].get("path_under_property_plan_ft") or 0) > 0) == bool(f["under_property"])
        ]
    if f.get("min_lateral_ft"):
        sel = [w for w in sel if ((w.get("depths") or {}).get("lateral_ft") or 0) >= float(f["min_lateral_ft"])]
    if f.get("status"):
        s = str(f["status"]).lower()
        sel = [w for w in sel if s in (w.get("status") or "").lower()]
    if f.get("sort"):
        key = str(f["sort"])
        desc = key.startswith("-")
        fn = SORTS.get(key.lstrip("-"))
        if not fn:
            raise ValueError(f"sort is one of {', '.join(sorted(SORTS))}, with - for descending")
        have = [w for w in sel if fn(w) is not None]
        missing = [w for w in sel if fn(w) is None]
        have.sort(key=lambda w: fn(w) or 0, reverse=desc)
        sel = have + missing
        if missing:
            notes.append(
                f"{len(missing)} well{'s' if len(missing) != 1 else ''} without the sorted value listed last, "
                f"not as nought"
            )
        if key.lstrip("-") in ("cum_oil", "first12_oil"):
            notes.append(
                "production is on its reporting basis: a lease's oil, shared by its wells, is not one well's"
            )
    tract_of = _surface_tracts(sel[:limit], tracts) if tracts else {}
    rows = [
        {
            "api": w["api"],
            "class": w["class"],
            "horizontal": w["horizontal"],
            "status": w["status"],
            "landing": (w.get("landing") or {}).get("unit"),
            "completed": w["dates"].get("completed"),
            "lateral_ft": (w.get("depths") or {}).get("lateral_ft"),
            "under_property_ft": w["relation"].get("path_under_property_plan_ft"),
            "cum_oil_bbl": ((w.get("production") or {}).get("cumulative") or {}).get("oil_bbl"),
            "production_basis": (w.get("production") or {}).get("basis"),
            "permit_issued": w["dates"].get("permit_issued"),
            "depth_ft": _tvd(w),
            "water_gal": ((w.get("completion") or {}).get("frac") or {}).get("base_water_gal"),
            "play": w.get("play"),
            "county": str(w.get("api8") or "")[:3] or None,
            "operator_no": _operator(w),
            "lease_ids": [L["lease"] for L in _leases(w) if L.get("lease")],
            "field_nos": sorted({str(L["field_no"]) for L in _leases(w) if L.get("field_no")}),
            "surface_tract": tract_of.get(w["api"]),
            "nearest_disposal_ft": _nearest(w, disp),
            "nearest_pipeline_ft": _pipe_row(w, pipelines),
        }
        for w in sel[:limit]
    ]
    return {"filters": f, "count": len(sel), "wells": rows, "notes": notes, "apis": [w["api"] for w in sel]}


def _pipe_commodity(c, pipelines: dict) -> str | None:
    """A commodity as stated, read against the layer's own ("gas", "crude" and "hvl" for short); None for any."""
    s = " ".join(str(c or "").upper().split())
    if not s or s == "ANY":
        return None
    short = {"GAS": "NATURAL GAS", "CRUDE": "CRUDE OIL", "OIL": "CRUDE OIL", "HVL": "HIGHLY VOLATILE LIQUID"}
    s = short.get(s, s)
    if s not in pipelines["commodities"]:
        have = ", ".join(x.lower() for x in pipelines["commodities"])
        raise ValueError(f"pipeline_commodity is one of the read's: {have}")
    return s


def _pipe_row(w: dict, pipelines: dict | None):
    """Feet from a well's surface location to the nearest line in service of any commodity, or None where the read
    does not reach all round it at that distance (a nearer line could lie past its edge) or holds no line."""
    s = w.get("surface") or {}
    if not pipelines or s.get("x") is None:
        return None
    d, room = P.nearest_ft(pipelines, s["x"], s["y"])
    return round(d) if d is not None and d <= room else None


def _operator(w: dict):
    try:
        from . import operators as OP

        return OP.of_bore(w["api"])[0]
    except Exception:  # noqa: BLE001 -- a store not built here leaves the number empty, not guessed
        return None


CSV_COLUMNS = ("api", "class", "horizontal", "status", "landing", "permit_issued", "completed", "lateral_ft",
               "depth_ft", "under_property_ft", "cum_oil_bbl", "production_basis", "water_gal", "play", "county",
               "operator_no", "lease_ids", "field_nos", "surface_section", "surface_block", "surface_abstract",
               "nearest_disposal_ft", "nearest_pipeline_ft")


def _cell(r: dict, c: str):
    v = (r.get("surface_tract") or {}).get(c[8:]) if c.startswith("surface_") else r.get(c)
    return " ".join(v) if isinstance(v, list) else "" if v is None else v


def to_csv(out: dict) -> str:
    """The screened wells as CSV: numbers and codes only, no name; empty where the records give nothing."""
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(CSV_COLUMNS)
    for r in out["wells"]:
        wr.writerow([_cell(r, c) for c in CSV_COLUMNS])
    return buf.getvalue()


def row_to_screen(row) -> dict:
    d = dict(row)
    return {"id": d["id"], "name": d["name"], "pid": d["pid"], "body": json.loads(d["body_json"]),
            "apis": json.loads(d["apis_json"]), "created_by": d.get("created_by"), "created_at": d["created_at"],
            "seen_at": d.get("seen_at")}


_NUM = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "fifteen": 15,
    "twenty": 20,
}


def parse(q: str, today: _dt.date | None = None) -> dict:
    """A sentence read into the screener's filters by fixed patterns."""
    today = today or _dt.date.today()
    s = " " + re.sub(r"\s+", " ", q.lower()) + " "
    f, understood, notes = {}, [], []
    unit = None
    for u, _, rx in F._COMPILED:
        if rx.search(s.upper()):
            unit = u
            break
    if unit:
        f["unit"] = unit
        understood.append(f"formation: {unit}")
    if re.search(r"\bhorizontal|\blaterals?\b", s):
        f["horizontal"] = True
        understood.append("horizontal wells")
    elif re.search(r"\bvertical\b", s):
        f["horizontal"] = False
        understood.append("vertical wells")
    m = re.search(r"(?:last|past) (\d+|[a-z]+) years?", s)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else _NUM.get(m.group(1))
        if n:
            f["completed_since"] = f"{today.year - n:04d}-{today.month:02d}-{today.day:02d}"
            understood.append(f"completed in the last {n} years")
    m = re.search(r"\b(?:since|after) ((?:19|20)\d\d)\b", s)
    if m:
        f["completed_since"] = m.group(1)
        understood.append(f"completed since {m.group(1)}")
    m = re.search(r"\bbefore ((?:19|20)\d\d)\b", s)
    if m:
        f["completed_before"] = m.group(1)
        understood.append(f"completed before {m.group(1)}")
    if re.search(r"\b(under|beneath|underneath|below) (this|the|my) (property|section|tract|land)\b", s):
        f["under_property"] = True
        understood.append("passing under the property")
    if re.search(r"\b(highest|top|best)[- ]producing\b|\bmost oil\b", s):
        f["sort"] = "-cum_oil"
        understood.append("sorted by cumulative oil, highest first")
    elif re.search(r"\b(lowest|worst)[- ]producing\b", s):
        f["sort"] = "cum_oil"
        understood.append("sorted by cumulative oil, lowest first")
    if re.search(r"\bpermits?\b|\bpermitted\b|\bplanned\b", s):
        f["class"] = "D"
        understood.append("permitted wells with no completion on file")
    if re.search(r"\bsurveyed\b", s):
        f["class"] = "A"
        understood.append("surveyed paths only")
    if re.search(r"\bplugged\b", s):
        f["status"] = "plugged"
        understood.append("plugged wells")
    m = re.search(r"within (\d+(?:\.\d+)?|[a-z]+) miles?", s)
    if m:
        v = float(m.group(1)) if m.group(1)[0].isdigit() else _NUM.get(m.group(1))
        if v:
            f["radius_mi"] = min(3.0, float(v))
            understood.append(f"within {v:g} miles" + (" (the scene holds three at most)" if v > 3 else ""))
    if re.search(r"\boperators?\b", s):
        notes.append(
            "operators cannot be screened: their names are not stored, and their Commission numbers (P-5) "
            "are not held yet"
        )
    if re.search(r"\bwater\b", s) and "sort" not in f:
        f["sort"] = "-water"
        understood.append("sorted by reported completion water, most first")
    words = set(re.findall(r"[a-z]+", s)) - {
        "show",
        "me",
        "all",
        "the",
        "in",
        "of",
        "a",
        "an",
        "and",
        "with",
        "find",
        "wells",
        "well",
        "this",
        "that",
        "which",
        "every",
        "my",
        "during",
        "to",
        "near",
        "for",
        "from",
        "by",
        "at",
        "on",
        "is",
        "are",
        "were",
        "any",
    }
    known = set(re.findall(r"[a-z]+", " ".join(understood).lower())) | {
        "completed",
        "last",
        "years",
        "since",
        "under",
        "beneath",
        "property",
        "section",
    }
    return {
        "q": q,
        "filters": f,
        "understood": understood,
        "not_understood": sorted(words - known)[:20],
        "notes": notes,
        "how": "read by fixed patterns; edit the filters before running them",
    }

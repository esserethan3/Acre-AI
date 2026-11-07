"""The reservoir sites and the river and stream segments the Texas Legislature has designated under Water Code § 16.051
near a parcel, with those the 2027 State Water Plan recommends it designate, read at render time from
data/water/unique_sites.json (build_unique_sites.py: TWDB's geodatabase of them, its stream layers' statuses set from
S.B. 3, H.B. 1016 and the plans) and location.lat, location.lon.

THE RESERVOIR SITE. The nearest site within 15 miles of the centroid: whether it is designated and by which act, or only
recommended; the counties the file places it in; and the distance to its point. The point is the one TWDB gives for the
site, not the reservoir's pool, so the line never says the parcel is in or out of a future lake or the land taken to
mitigate one. A site S.B. 3 designated is said with Water Code § 16.051(g-1)'s end: that designation ended on 2015-09-01
unless a proposed project sponsor voted to spend on the reservoir's construction or permits, which the file does not
record. What a designation does is said in the statute's terms: no state agency or political subdivision may obtain a
fee title or an easement that would significantly prevent the reservoir (§ 16.051(g)); one acquired to give property in
the site retail utility service, or allowing an owner of property there to improve or develop it, is not such an
impairment (§ 16.051(i)); and a former owner of farmland acquired for the reservoir may lease it back at its
agricultural rental value until construction (§ 16.143). Where TWDB's Water Data for Texas monitors a reservoir within
3 km of the site's point under a name it shares (Lower Bois d'Arc is Bois d'Arc Lake), the line says so. The projects in
the 2027 State Water Plan's workbook that are the reservoir are named with their recommendation, sponsors, online decade
and capital cost.

THE STREAM SEGMENT. The nearest segment within 3 miles of the centroid, its status and act, and the distance. A
designation means only that no state agency or political subdivision may finance the construction of a reservoir in the
segment (§ 16.051(f)); for the five H.B. 1016 designated, the act adds that it does not reach weirs, diversions, flood
control, drainage or water supply systems, low water crossings or recreational facilities, and does not alter any
landowner's existing property right. Region D's three recommended segments carry its plan's condition.

Nothing is stamped. Silent where no site or segment lies within reach.
"""
from __future__ import annotations

import functools
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402
import reservoirs                                                          # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "unique_sites.json")
SITE_M = 15 * pointgrid.MILE_M
SEGMENT_M = 3 * pointgrid.MILE_M
BUILT_M = 3000.0
_STOP = frozenset({"lake", "reservoir", "the", "of", "and", "off", "channel", "stage", "lower", "upper", "north",
                   "south", "county", "weir", "augmentation", "ii", "i"})


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, sites as dicts, segments as dicts with lines and a bounding box); empty without the file."""
    if not os.path.exists(PATH):
        return {}, [], []
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    sc, pc, gc = d.get("site_columns") or [], d.get("project_columns") or [], d.get("segment_columns") or []
    sites = []
    for row in d.get("sites") or []:
        s = dict(zip(sc, row))
        s["projects"] = [dict(zip(pc, p)) for p in s.get("projects") or []]
        sites.append(s)
    segments = []
    for g in d.get("segments") or []:
        s = dict(zip(gc, g.get("p") or []))
        s["lines"] = g.get("lines") or []
        xs = [p[0] for part in s["lines"] for p in part]
        ys = [p[1] for part in s["lines"] for p in part]
        if xs:
            s["bbox"] = (min(xs), min(ys), max(xs), max(ys))
            segments.append(s)
    return d.get("meta") or {}, sites, segments


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def nearest_site(lat, lon, radius_m: float = SITE_M) -> dict | None:
    """The nearest site point within the radius, as the site's fields plus m (metres on GRS80), or None."""
    best, best_m = None, radius_m
    for s in _load()[1]:
        if s.get("lat") is None or s.get("lon") is None:
            continue
        if abs(float(s["lat"]) - float(lat)) * pointgrid.M_PER_DEG_LAT_MIN > best_m:
            continue
        d = pointgrid.distance_m(float(lat), float(lon), float(s["lat"]), float(s["lon"]))
        if d <= best_m:
            best, best_m = s, d
    return dict(best, m=round(best_m, 1)) if best is not None else None


def segment_m(lat, lon, seg: dict) -> float:
    """Metres from the point to the nearest piece of the segment's lines, on GRS80's local frame about the point (exact
    to a fraction of a metre over the few miles this reads)."""
    kx, ky = pointgrid.local_m_per_deg(lat)
    best = math.inf
    for part in seg.get("lines") or []:
        for a, b in zip(part, part[1:] if len(part) > 1 else part):
            ax, ay = (a[0] - lon) * kx, (a[1] - lat) * ky
            dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
            ll = dx * dx + dy * dy
            t = 0.0 if ll == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / ll))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def nearest_segment(lat, lon, radius_m: float = SEGMENT_M) -> dict | None:
    """The nearest segment within the radius, as its fields plus m, or None."""
    lat, lon = float(lat), float(lon)
    kx, _ky = pointgrid.local_m_per_deg(lat)
    dlat, dlon = radius_m / pointgrid.M_PER_DEG_LAT_MIN, radius_m / max(kx, 1.0)
    best, best_m = None, radius_m
    for s in _load()[2]:
        x0, y0, x1, y1 = s["bbox"]
        if lon < x0 - dlon or lon > x1 + dlon or lat < y0 - dlat or lat > y1 + dlat:
            continue
        d = segment_m(lat, lon, s)
        if d <= best_m:
            best, best_m = s, d
    if best is None:
        return None
    return {k: v for k, v in best.items() if k not in ("lines", "bbox")} | {"m": round(best_m, 1)}


def _tokens(name) -> set[str]:
    words = re.findall(r"[a-z0-9']+", str(name or "").lower().replace("’", "'"))
    return {w for w in words if w not in _STOP and len(w) >= 3}


def built(site: dict) -> dict | None:
    """The reservoir TWDB's Water Data for Texas monitors within BUILT_M of the site's point under a name it shares, as
    reservoirs.nearest gives it, or None."""
    if site.get("lat") is None or site.get("lon") is None:
        return None
    hit = reservoirs.nearest(site["lat"], site["lon"], BUILT_M)
    if not hit:
        return None
    v = hit["reservoir"]
    names = _tokens(v.get("full_name")) | _tokens(v.get("short_name"))
    return hit if _tokens(site.get("name")) & names else None


def _mi(m: float) -> str:
    return f"{m:,.0f} m" if m < 160 else f"{m / pointgrid.MILE_M:,.1f} mi"


def _list(xs) -> str:
    xs = [str(x) for x in xs or [] if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def _money(v) -> str:
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "cost unstated"
    return f"${v / 1e9:,.2f} billion" if v >= 1e9 else f"${v / 1e6:,.0f} million" if v >= 1e6 else f"${v:,.0f}"


def _project(p: dict) -> str:
    who = "; ".join(p.get("sponsors") or []) or "unstated"
    return f"{p.get('name')}: sponsor {who}, online {p.get('online') or 'undated'}, {_money(p.get('capital_cost'))}"


def projects_clause(site: dict) -> str:
    """How the 2027 State Water Plan's workbook carries the reservoir, or that it carries no project that is it."""
    ps = site.get("projects") or []
    wb = (meta().get("workbook") or {})
    src = f"the 2027 State Water Plan's workbook (version {wb.get('version') or '?'})"
    if not ps:
        return f"{src} carries no project that is this reservoir"
    rec = [p for p in ps if p.get("recommendation") == "Recommended"]
    alt = [p for p in ps if p.get("recommendation") != "Recommended"]
    if rec:
        more = f", and in {len(alt)} alternative{'' if len(alt) == 1 else 's'}" if alt else ""
        return f"{src} carries it as a recommended strategy ({_project(rec[0])}){more}"
    more = f" and {len(alt) - 1} more" if len(alt) > 1 else ""
    return f"{src} carries it only as an alternative strategy ({_project(alt[0])}){more}"


def _site_status(s: dict) -> str:
    if s.get("status") == "recommended":
        name = s.get("plan_name") or s.get("name")
        alias = f", “{s['name']}” in TWDB's file" if s.get("name") and s.get("name") != name else ""
        return (f"{name}{alias}, a site the 2027 State Water Plan recommends the Legislature designate as of unique value "
                "for a reservoir — not designated")
    head = f"{s.get('name')}, a site of unique value for a reservoir designated by {s.get('act')}"
    if s.get("lapse_rule"):
        head += (", which ended that designation on 2015-09-01 unless a proposed project sponsor voted to spend on the "
                 "reservoir's construction or permits — a vote the file does not record")
    return head


def _counties(cs) -> str:
    cs = list(cs or [])
    return f"{_list(cs)} {'County' if len(cs) == 1 else 'counties'}" if cs else ""


def site_clause(s: dict) -> str:
    where = f"TWDB's file places it in {_counties(s.get('counties'))} and gives" if s.get("counties") else \
        "TWDB's file gives"
    out = (f"{_site_status(s)}; {where} its point {_mi(s['m'])} from the centroid — a point for the site, not the "
           "reservoir's pool, so whether the parcel lies in a future lake or in land taken to mitigate one is not shown")
    b = built(s)
    if b:
        v = b["reservoir"]
        full = (f", {v['percent_full']:g}% of conservation storage on {v.get('timestamp') or 'an undated day'}"
                if v.get("percent_full") is not None else "")
        out += (f"; TWDB's Water Data for Texas monitors {v.get('full_name') or v.get('short_name')} "
                f"{_mi(b['m'])} from that point{full}")
    out += "; " + projects_clause(s)
    if s.get("status") == "designated":
        out += ("; while a site is designated, no state agency or political subdivision may obtain a fee title or an "
                "easement that would significantly prevent the reservoir (§ 16.051(g)), one acquired to give property in "
                "the site retail utility service, or an owner's own improvement or development of the property, is not "
                "such an impairment (§ 16.051(i)), and a former owner of farmland acquired for the reservoir may lease "
                "it back at its agricultural rental value until construction (§ 16.143)")
    else:
        out += ("; designation would bar a state agency or political subdivision from obtaining a fee title or an "
                "easement that would significantly prevent the reservoir (§ 16.051(g))")
    return out


def segment_clause(g: dict) -> str:
    name = g.get("name")
    if g.get("status") == "recommended":
        out = (f"{name}, {_mi(g['m'])} from the centroid, a stream segment the 2027 State Water Plan recommends the "
               "Legislature designate as of unique ecological value — not designated; designation would mean only that "
               "no state agency or political subdivision may finance the construction of a reservoir in it (§ 16.051(f))")
        if name in ("Black Cypress Bayou", "Black Cypress Creek", "Pecan Bayou"):
            out += ("; Region D's plan conditions its recommendation on legislation affirming, among other provisions, "
                    "that the designation is unrelated to the federal wild and scenic program or any initiative that could "
                    "bring buffer zones, and that landowners keep all existing private property rights")
        return out
    out = (f"{name}, {_mi(g['m'])} from the centroid, a stream segment of unique ecological value designated by "
           f"{g.get('act')}: designation means only that no state agency or political subdivision may finance the "
           "construction of a reservoir in it (§ 16.051(f))")
    if str(g.get("act") or "").startswith("H.B. 1016"):
        out += ("; the act adds that it does not reach a weir, a water diversion, flood control, drainage or water supply "
                "system, a low water crossing or a recreational facility, and does not alter any landowner's existing "
                "property right")
    return out


def clause(lat, lon) -> str:
    """'unique reservoir sites and stream segments (Water Code § 16.051; …): Marvin Nichols, …', or '' without the store, a
    position, or a site within 15 mi or a segment within 3 mi."""
    m = meta()
    if not m or lat is None or lon is None:
        return ""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return ""
    parts = []
    s = nearest_site(lat, lon)
    if s:
        parts.append(site_clause(s))
    g = nearest_segment(lat, lon)
    if g:
        parts.append(segment_clause(g))
    if not parts:
        return ""
    return ("unique reservoir sites and stream segments (Water Code § 16.051; TWDB's file of them, read "
            f"{m.get('retrieved') or 'undated'}, its stream statuses set from S.B. 3, H.B. 1016 and the 2027 State Water "
            "Plan): " + " · ".join(parts) + " — the Legislature's designations and the plan's recommendations, not a "
            "survey of any reservoir's footprint")

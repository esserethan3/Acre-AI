"""The Railroad Commission's Class VI carbon storage applications and the wells its notices place, read at render time
from data/water/class_vi.json (build_class_vi.py) — the carbon storage line.

A Class VI well stores carbon dioxide in a deep saline formation below every underground source of drinking water; RRC
has held the program in Texas since December 15, 2025. Its Class VI tracker lists every application, with its county,
formation, injection interval, wells and status, and for each project at the notice of a draft permit or approved its
fact sheet places the injection wells and states the CO2 planned and the area of review. Within 50 mi of the centroid,
this says the nearest noticed project's distance and figures and how many more lie within the reach; and, from the
tracker, the applications in the parcel's county and in the counties that touch it, which have no position until RRC
notices them. A noticed project in those counties whose wells all lie beyond the reach is said with its distance and
figures, so no project a fact sheet places is called unnoticed (2026-11-16). A withdrawn application is said only beside
others, and never makes the line speak.

WHAT IT IS NOT. An application is not a permit and a permit is not injection. The tonnage is the operator's plan, and
an area of review is the operator's modelled reach for finding and fixing old wells, re-evaluated every five years:
not a plume boundary, an easement, a pore-space right or a finding about any tract in it. Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pointgrid import MILE_M, distance_m                                  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "class_vi.json")
REACH_MI = 50
WITHDRAWN = "withdrawn"


@functools.lru_cache(maxsize=1)
def _load() -> dict:
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as fh:
        return json.load(fh)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load().get("meta") or {}


def _key(name) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def _status(a: dict) -> str:
    """The application's status in RRC's words, lower case; the tracker of 2026-11-05 spells one 'Perdiod'."""
    return re.sub(r"\bperdiod\b", "period", " ".join(str(a.get("status") or "").split()).lower())


def near(lat, lon, county) -> dict | None:
    """{"projects": [(miles, project, application)] within REACH_MI, nearest first; "beyond": the same for the placed
    projects of "county" and "neighbours" whose wells all lie farther out; "county": [applications naming the county];
    "neighbours": [applications naming a county that touches it, none of them already among "county"]}. None without
    the store, or where nothing but withdrawn applications would be said."""
    d = _load()
    if not d.get("applications"):
        return None
    apps = {a["tracking"]: a for a in d["applications"]}
    placed = []
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        la = lo = None
    if la is not None:
        for p in d.get("projects") or []:
            if p["tracking"] in apps:
                m = min(distance_m(la, lo, w["lat"], w["lon"]) for w in p["wells"]) / MILE_M
                placed.append((m, p, apps[p["tracking"]]))
    placed.sort(key=lambda t: t[0])
    projects = [t for t in placed if t[0] <= REACH_MI]
    k = _key(county)
    own = [a for a in d["applications"] if k and k in {_key(c) for c in a["counties"]}]
    nb = [a for a in d["applications"] if k and a not in own and k in {_key(c) for c in a.get("neighbours") or []}]
    beyond = [t for t in placed if t[0] > REACH_MI and any(t[2] is a for a in own + nb)]
    live = [a for a in own + nb if _status(a) != WITHDRAWN]
    if not projects and not live:
        return None
    return {"projects": projects, "beyond": beyond, "county": own, "neighbours": nb}


def _counties(a: dict) -> str:
    c = a["counties"]
    names = c[0] if len(c) == 1 else ", ".join(c[:-1]) + " and " + c[-1]
    return f"{names} {'County' if len(c) == 1 else 'Counties'}" + (" (offshore)" if a.get("offshore") else "")


def _depth(a: dict) -> str:
    top, bottom = a["interval_ft"]
    return (f"{a['wells']} injection well{'s' if a['wells'] != 1 else ''} into the {a['formation']} at {top:,}–{bottom:,} ft "
            "true vertical depth")


def _project(p: dict, a: dict, apps: dict) -> str:
    """A noticed project's standing and figures."""
    if p.get("notice_status", "").lower() == "approved" and a.get("approved"):
        base = apps.get(a.get("amends") or "")
        stand = (f"approved {a['approved']}" + (f", an amendment of the permit approved {base['approved']}"
                                                  if base and base.get("approved") else ""))
    else:
        stand = f"a draft permit noticed; the tracker's status: {_status(a)}"
        if a.get("hearing_referred"):
            stand += f", referred to hearing {a['hearing_referred']}"
    placed = len(p["wells"])
    wells = _depth(a) + (f" ({placed} placed by its fact sheet)" if placed != a["wells"] else "")
    figs = []
    if p.get("mmt_total") is not None:
        figs.append(f"{p['mmt_total']:g} million metric tons of CO2 planned"
                    + (f" over {p['injection_years']} years" if p.get("injection_years") else ""))
    if p.get("aor_sq_mi") is not None:
        figs.append(f"an area of review of {p['aor_sq_mi']:g} sq mi")
    return f"{stand}: {wells}" + "".join(f", {f}" for f in figs)


def _tracked(a: dict) -> str:
    """An application the tracker lists and no notice places."""
    s = f"{_counties(a)}, {_depth(a)}"
    if a.get("submitted"):
        s += f", submitted {a['submitted']}"
    return s + f", {_status(a)}"


def clause(lat, lon, county) -> str | None:
    n = near(lat, lon, county)
    if n is None:
        return None
    d = _load()
    m = d.get("meta") or {}
    apps = {a["tracking"]: a for a in d["applications"]}
    said = {p["tracking"] for _mi, p, _a in n["projects"] + n["beyond"]}
    said |= {apps[t]["amends"] for t in list(said) if apps.get(t, {}).get("amends")}
    parts = []
    if n["projects"]:
        mi, p, a = n["projects"][0]
        parts.append(f"the nearest injection well of a storage project the Railroad Commission has noticed or approved "
                     f"lies {mi:.1f} mi from the centroid, in {_counties(a)} — {_project(p, a, apps)}")
        more = n["projects"][1:]
        if more:
            parts.append(f"{len(more)} more within {REACH_MI} mi: " + "; ".join(
                f"{_counties(a2)}, {mi2:.1f} mi ({_project(p2, a2, apps)})" for mi2, p2, a2 in more))
    else:
        parts.append(f"no storage project the Railroad Commission has noticed or approved has a well within "
                     f"{REACH_MI} mi of the centroid")
    cname = f"{county} County" if county else "the parcel's county"
    if n["beyond"]:
        parts.append(f"{len(n['beyond'])} noticed beyond {REACH_MI} mi in {cname} or a county that touches it: "
                     + "; ".join(f"{_counties(a)}, {mi:.1f} mi ({_project(p, a, apps)})" for mi, p, a in n["beyond"]))
    own = [a for a in n["county"] if a["tracking"] not in said]
    nbr = [a for a in n["neighbours"] if a["tracking"] not in said]
    tracker = f"its Class VI tracker of {m.get('published')}" if not n["projects"] else "the tracker"
    if own:
        parts.append(f"{tracker} lists {len(own)} {'more ' if n['county'] and len(own) < len(n['county']) else ''}"
                     f"application{'s' if len(own) != 1 else ''} in {cname}, not noticed, so placed by no fact sheet: "
                     + "; ".join(_tracked(a) for a in own))
    elif n["county"]:
        parts.append(f"{tracker} lists no other application in {cname}")
    else:
        parts.append(f"{tracker} lists no application in {cname}")
    if nbr:
        parts.append(f"{len(nbr)} in a neighbouring county, not noticed, so placed by no fact sheet: "
                     + "; ".join(_tracked(a) for a in nbr))
    else:
        parts.append("none in a neighbouring county but those already said" if n["neighbours"] else
                     "none in a neighbouring county")
    src = (f"RRC Class VI Application Tracker, last updated {m.get('published')}, and the notices' fact sheets, read "
           f"{m.get('retrieved')}")
    return ("carbon storage (UIC Class VI): " + "; ".join(parts) + f" ({src}) — an application is not a permit and a "
            "permit is not injection: the tonnage is the operator's plan, and an area of review is the operator's "
            "modelled reach for finding and fixing old wells, re-evaluated every five years, not a plume boundary, an "
            f"easement or a finding about this parcel; RRC has held the Class VI program since {m.get('primacy')}")

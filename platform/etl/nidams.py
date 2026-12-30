"""The dams of USACE's National Inventory of Dams near a parcel, read at render time from data/water/nid_dams.json
(build_nid_dams.py: the NID's Texas rows as Esri's federal data team publishes them, checked weekly against USACE's
source) for the dams line.

Within five miles of the centroid (the outfalls line's radius) the line counts the dams by hazard potential and those
within a mile, names the nearest and, where it is another, the nearest of high hazard potential. For each it gives the
NID id, the dam's name where every owner is public (a dam with a private owner, or none listed, is not named), the
owner type, the distance and river, the height, storage and year completed, the hazard potential, the condition
assessment and its date, the last inspection, an Emergency Action Plan the record shows (prepared, or dated by its
last revision) or lists as missing, an operational status other than normal, the state regulator, and an NRCS
watershed authority. A dam more than a mile outside its own county is counted in its county and never measured from
(countyplace.CONFLICT_MI).

In the NID Data Dictionary's words, the hazard potential indicates "the potential hazard to the downstream area
resulting from failure or mis-operation of the dam or facilities" and "does not speak to the condition of the dam or
the risk of the dam failing". A dam's distance does not say whether the parcel lies below it, and the NID does not map
the land a failure would flood. With none within five miles the line says so, and that the NID does not hold every dam.
Nothing is stamped.
"""
from __future__ import annotations

import functools
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                           # noqa: E402
PATH = os.path.join(ROOT, "data", "water", "nid_dams.json")
from pointgrid import MILE_M, Points, grid, rows_within  # noqa: E402

RADIUS_M = 5 * MILE_M             # outfalls.RADIUS_M, the outfalls line's radius
NEAR_M = MILE_M
CONFLICT_MI = 1.0                 # countyplace.CONFLICT_MI
HAZARDS = ("High", "Significant", "Low", "Undetermined", "Not Available")
HAZARD = ("in the NID Data Dictionary's words, the hazard potential indicates \"the potential hazard to the downstream "
          "area resulting from failure or mis-operation of the dam or facilities\" and \"does not speak to the "
          "condition of the dam or the risk of the dam failing\"")
CONDITION = {
    "Poor": "\"A dam safety deficiency is recognized for normal operating conditions which may realistically occur. "
            "Remedial action is necessary\"",
    "Unsatisfactory": "\"A dam safety deficiency is recognized that requires immediate or emergency remedial action for "
                      "problem resolution\"",
    "Not Rated": "\"The dam has not been inspected, is not under state or federal jurisdiction, or has been inspected "
                 "but, for whatever reason, has not been rated\"",
}
BELOW = ("a dam's distance does not say whether this parcel lies below it, and the NID does not map the land a failure "
         "would flood")
NOT_ALL = ("in USACE's words, \"The NID does not yet contain all dams in the U.S. that meet these criteria\", and it "
           "holds only dams of high or significant hazard potential or of a minimum height and storage, so smaller "
           "ponds are not in it")


def stream(raw) -> str | None:
    """Where a dam stands, by the inventory's river: "on a tributary of Lake Ray Hubbard" for its 'Tr-Lake Ray Hubbard',
    "beside Cedar Creek" for 'Off Ch-Cedar Creek', a lake next to the channel. None where it names no water."""
    s = " ".join(str(raw or "").split()).rstrip(".")
    off = re.match(r"Off[- ]?Ch(?:an+el)?\b[-, ]*", s, re.I)
    s = s[off.end():] if off else s
    s = re.sub(r"^\((.+?)(?:\s+\d\S*-Mi\b.*)?\)$", r"\1", s)     # '(Choctaw Creek 1/3-Mi Downstream)'
    s = re.sub(r"^(?:upstream of|adjacent to|near|of)\s+", "", s, flags=re.I) if off else s
    small = False
    while m := re.match(r"(?:Un(?:-?n?am+ed)?\s+|West\s+(?=Tr-))?(?:Tr(?:ib[a-z]*)?\b|Br(?=-))\.?(?:s\b)?"
                        r"(?:\s*-\s*|\s+|$)(?:(?:of|to)\s+)*", s, re.I):
        small, s = True, s[m.end():]
    # What a stream runs into is not its name: 'Spring Creek-Tr of N Bosque River', 'Red Draw Tributary of Beals Creek'.
    s = re.sub(r"(?<=\w)(?:-Tr\b.*|\W+Tr(?:ib[a-z]*)?\b(?:\W+(?:of|to)\b.*|-.*|$))", "", s)
    s = re.sub(r"^the\s+", "", s, flags=re.I)
    s = s.title() if s.islower() else s
    if not s or s == "None" or s.startswith("N/A"):
        return "on a small stream without a name" if small else None
    for short, word in ((r"\bC[rk]$", "Creek"), (r"\bR(?:iv)?$", "River"), (r"\bFk\b", "Fork"),
                        (r"\bMtn\b", "Mountain")):
        s = re.sub(short, word, s)
    named = ("the " if s.endswith(("River", "Rio Grande")) else "") + s
    return ("beside " if off else "on ") + ("a tributary of " if small else "") + named


def _key(name) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}
    d = packedrows.load(PATH, "dams", at=("lat", "lon", "off_county_mi"))
    dams = d.get("dams") or packedrows.Rows()
    placed = Points.of(dams, keep=dams.at["off_county_mi"] <= CONFLICT_MI if dams else None)
    return d.get("meta") or {}, placed, grid(placed)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def near(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(dam, metres)] for the placed dams within the radius, nearest first."""
    _m, pts, g = _load()
    if not pts or lat is None or lon is None:
        return []
    try:
        _ = (float(lat), float(lon))
    except (TypeError, ValueError):
        return []
    return rows_within(pts, g, lat, lon, radius_m)


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def _num(v, unit: str) -> str:
    return f"{v:,.0f} {unit}" if v >= 10 else f"{v:,.1f}".rstrip("0").rstrip(".") + f" {unit}"


def dam(r: dict, m: float) -> str:
    """One dam: its id and name, owner, distance and river, size and year, hazard, condition, inspection, plan, status,
    regulator and NRCS authority."""
    sid = f"NID {r['id']}" + (f" (structure {r['structure']})" if r.get("structure") else "")
    owner = (r.get("owner_type") or "its type not listed").lower()
    who = (f"\"{r['name']}\", {owner}" if r.get("name") else
           "owned privately, not named here" if "Private" in (r.get("owner_types") or [])
           else "its owning party not listed, not named here")
    s = f"{sid} ({who}), {_dist(m)} away" + (f" {at}" if (at := stream(r.get("river"))) else "")
    size = []
    if r.get("height_ft"):
        size.append(_num(r["height_ft"], "ft") + " high")
    if r.get("storage_af"):
        size.append("storing " + _num(r["storage_af"], "acre-ft"))
    if size:
        s += ", " + " and ".join(size)
    if r.get("year"):
        s += f", completed {r['year']}"
    hz = r.get("hazard")
    s += (f", of {hz.lower()} hazard potential" if hz in ("High", "Significant", "Low")
          else ", its hazard potential not designated" if hz == "Undetermined" else ", its hazard potential not given")
    cond = r.get("condition")
    if cond in ("Satisfactory", "Fair", "Poor", "Unsatisfactory"):
        s += f", its condition {cond.lower()}" + (f" (assessed {r['condition_on']})" if r.get("condition_on") else "")
    elif cond == "Not Rated":
        s += ", its condition not rated"
    if r.get("inspected"):
        s += f", last inspected {r['inspected']}"
    if r.get("eap") == "No":
        s += ", listed as having no Emergency Action Plan where one is required"
    elif r.get("eap") == "Yes" or r.get("eap_revised"):
        # The dictionary's revision date is "Date of the most recent revision of the Emergency Action Plan": a record
        # that dates a revision has a plan, though most Texas records leave EAP_PREPARED blank.
        s += ", with an Emergency Action Plan" + (f" revised {r['eap_revised']}" if r.get("eap_revised") else "")
    if r.get("status") and r["status"] not in ("Not Applicable", "Normal Operations"):
        s += f", its operational status \"{r['status']}\"" + (f" ({r['status_on']})" if r.get("status_on") else "")
    if r.get("regulator"):
        s += f", regulated by the {r['regulator']}" if r["regulator"].startswith("Texas") else f", regulated by {r['regulator']}"
    if r.get("nrcs"):
        s += f", built under the {r['nrcs']}"
    return s


def describe(lat, lon, county_name: str | None = None) -> str | None:
    """The dams line, or None without the store or a position."""
    m = meta()
    if not m or lat is None or lon is None:
        return None
    try:
        _ = (float(lat), float(lon))
    except (TypeError, ValueError):
        return None
    hits = near(lat, lon)
    where = f" in {county_name} County" if county_name else ""
    dates = (f"records updated to {m.get('records_updated_to') or 'an undated day'}, read "
             f"{m.get('retrieved') or 'undated'}")
    if not hits:
        return (f"dams: none of the Texas dams in USACE's National Inventory of Dams lies within 5 mi of the "
                f"centroid{where} ({dates}) — {NOT_ALL}")
    words = {"High": "high", "Significant": "significant", "Low": "low", "Undetermined": "undetermined",
             "Not Available": "not given"}
    tally = [f"{sum(1 for r, _d in hits if r.get('hazard') == h)} {words[h]}" for h in HAZARDS
             if any(r.get("hazard") == h for r, _d in hits)]
    tally_s = (", ".join(tally[:-1]) + " and " + tally[-1]) if len(tally) > 1 else tally[0]
    close = sum(1 for _r, d in hits if d <= NEAR_M)
    n = len(hits)
    s = (f"dams: within 5 mi of the centroid{where}, {n} dam{'s' if n != 1 else ''} in USACE's National Inventory of "
         f"Dams ({tally_s} hazard potential; {dates}), "
         + (f"{close} of them within 1 mi" if close else "none of them within 1 mi")
         + f": the nearest, {dam(*hits[0])}")
    high = next(((r, d) for r, d in hits if r.get("hazard") == "High"), None)
    if high and high[0] is not hits[0][0]:
        s += f"; the nearest of high hazard potential, {dam(*high)}"
    shown = [hits[0][0]] + ([high[0]] if high and high[0] is not hits[0][0] else [])
    conds = []
    for c, what in (("Unsatisfactory", "an unsatisfactory condition"), ("Poor", "a poor condition"),
                    ("Not Rated", "a dam not rated")):
        if any(r.get("condition") == c for r in shown):
            conds.append(f"the dictionary's words for {what}: {CONDITION[c]}")
    return s + " — " + HAZARD + ("; " + "; ".join(conds) if conds else "") + "; " + BELOW

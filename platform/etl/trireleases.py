"""EPA's Toxics Release Inventory: the Texas facilities that reported releasing a listed chemical to water or injecting
one underground, read at render time from data/water/tri_releases.json (build_tri_releases.py, from EPA's TRI basic
data files for Texas, every reporting year EPA publishes), for the tri_releases site line beside the outfalls and
general permits lines.

Within five miles of the centroid (the outfalls line's radius), the line counts the facilities that reported a release
to water or an underground injection in any year, by kind, names the nearest and, where it is another, the largest in
the newest year, and counts those within 1 km (the environment screen's count radius). For each it gives EPA's TRI
facility id, the facility's name and sector as its newest report gives them, a federal facility as one, its distance,
and for each kind the newest year's amount, the chemical with the largest part of it, the years with one, and for water
the water bodies the facility named for its newest releases. A facility whose point is more than a mile outside its
own county is counted in its county and never measured from (countyplace.CONFLICT_MI).

TRI's quantities are the facilities' own estimates, in EPA's words "usually annual estimates" that "do not reflect the
duration or frequency of releases", not a measurement on the parcel. A release to water enters the water body the
facility names and moves down it, so a facility's distance is not the distance along the water. TRI holds only
facilities in its covered sectors, and federal ones, with 10 or more full-time employees and above its chemical
thresholds: an absence is an absence in TRI. Grams (dioxin and dioxin-like compounds) are never added to pounds.
Nothing is stamped.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "data", "water", "tri_releases.json")
from pointgrid import MILE_M, grid, within  # noqa: E402

RADIUS_M = 5 * MILE_M             # outfalls.RADIUS_M, the outfalls line's radius
NEAR_M = 1000.0                   # envscreen.RADII["count_within_m"], the environment screen's count radius
CONFLICT_MI = 1.0                 # countyplace.CONFLICT_MI
KINDS = ("water", "class_i", "class_ii_v", "underground")
INTO = {"water": "to water", "class_i": "into Class I wells", "class_ii_v": "into Class II–V wells",
        "underground": "into underground injection wells"}
COUNTED = {"water": "to water", "class_i": "into Class I wells", "class_ii_v": "into Class II–V wells",
           "underground": "underground before 1996"}
ESTIMATES = ("TRI's quantities are each facility's own estimates, in EPA's words \"usually annual estimates\" that \"do "
             "not reflect the duration or frequency of releases\", not a measurement on this parcel")
DOWNSTREAM = ("a release to water enters the water body the facility names and moves down it, so a facility's distance "
              "is not the distance along the water")
CLASS_I = ("in EPA's words, Class I wells \"inject hazardous and non-hazardous wastes into deep, isolated rock "
           "formations\"")
CLASS_II_V = ("TRI does not separate Class II wells from Class V: in EPA's words, Class II wells \"inject fluids "
              "associated with oil and natural gas production\", and most Class V wells \"dispose of wastes into or "
              "above underground sources of drinking water\"")
UNSPLIT = "before 1996 TRI did not split underground injection by class of well"
FLAGS = (("C", "an OSHA carcinogen"), ("P", "a persistent, bioaccumulative and toxic chemical"), ("F", "a PFAS"))
COVERAGE = ("TRI holds only facilities in its covered industry sectors, and federal facilities, with 10 or more "
            "full-time employees and above its chemical thresholds")
_QUAL = re.compile(r"\s*\((?:except|mixed isomers|fume or dust|solution|friable|fibrous forms|water dissociable|"
                   r"acid aerosols|only persons|yellow or white|includes)\b.*\)$", re.I)


def _key(name) -> str:
    """A county name on letters alone, so \"Dewitt\", \"DeWitt\" and \"De Witt\" are one county."""
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def _placed(r: dict) -> bool:
    return (r.get("lat") is not None and r.get("lon") is not None and r.get("off_county_mi") is not None
            and r["off_county_mi"] <= CONFLICT_MI)


@functools.lru_cache(maxsize=1)
def _load():
    if not os.path.exists(PATH):
        return {}, [], {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    recs = list(d.get("facilities") or [])
    placed = [r for r in recs if _placed(r)]
    counties: dict[str, dict[str, int]] = {}
    for r in recs:
        c = counties.setdefault(_key(r.get("county")), {"facilities": 0, "unplaced": 0})
        c["facilities"] += 1
        c["unplaced"] += not _placed(r)
    return d.get("meta") or {}, placed, grid(placed), counties


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def county(name) -> dict | None:
    """{facilities, unplaced} for a county, or None for one the store does not name."""
    return _load()[3].get(_key(name))


def near(lat, lon, radius_m: float = RADIUS_M) -> list:
    """[(facility, metres)] for the placed facilities within the radius, nearest first."""
    _m, pts, g, _c = _load()
    if not pts or lat is None or lon is None:
        return []
    try:
        float(lat), float(lon)
    except (TypeError, ValueError):
        return []
    return [(pts[i], d) for i, d in within(pts, g, lat, lon, radius_m)]


def chem_name(s) -> str:
    """EPA's chemical name, without a trailing reporting qualifier ("(water dissociable; ...)", "(except for ...)"),
    in lower case but for single letters and acronyms ("N-methyl-2-pyrrolidone", "dichlorodifluoromethane (CFC-12)")."""
    s = _QUAL.sub("", " ".join(str(s or "").split()))
    return re.sub(r"[A-Za-z]+", lambda m: (m.group(0).lower() if m.group(0)[0].isupper() and m.group(0)[1:].islower()
                                           else m.group(0)), s)


def amount(v: float, unit: str) -> str:
    if v >= 100:
        return f"{v:,.0f} {unit}"
    if v >= 1:
        return f"{v:,.1f}".rstrip("0").rstrip(".") + f" {unit}"
    return f"{v:.2g} {unit}"


def _dist(m: float) -> str:
    return "under 1 m" if m < 1 else f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def kinds(r: dict) -> list[str]:
    """The kinds of release the facility reported in any year, in KINDS order."""
    have = {ku.rsplit("_", 1)[0] for d in (r.get("q") or {}).values() for ku in d}
    return [k for k in KINDS if k in have]


def years(r: dict, kind: str) -> list[int]:
    return sorted(int(y) for y, d in (r.get("q") or {}).items() if f"{kind}_lb" in d or f"{kind}_g" in d)


def pounds(r: dict, year) -> float:
    """The facility's pounds to water and underground in a year, every kind together (grams apart)."""
    return sum(v for ku, v in ((r.get("q") or {}).get(str(year)) or {}).items() if ku.endswith("_lb"))


def _quoted(names: list[str], most: int = 2) -> str:
    q = [f'"{n}"' for n in names[:most]]
    more = len(names) - most
    if more > 0:
        return f"{', '.join(q)} and {more} more"
    return q[0] if len(q) == 1 else f"{', '.join(q[:-1])} and {q[-1]}"


def _flagged(fl) -> str:
    words = [w for c, w in FLAGS if c in str(fl or "")]
    return f"; {' and '.join(words)}" if words else ""


def kind_clause(r: dict, kind: str) -> str | None:
    """One kind of release at a facility: its newest year's pounds, the chemical with the largest part of them (and
    what TRI's file flags it as), any grams of dioxin, the water bodies for water, and the years with one."""
    ys = years(r, kind)
    if not ys:
        return None
    y = ys[-1]
    d = r["q"][str(y)]
    lb, g = d.get(f"{kind}_lb"), d.get(f"{kind}_g")
    dioxin = f"{amount(g, 'g')} of dioxin and dioxin-like compounds" if g else ""
    if lb:
        s = f"{amount(lb, 'lb')} {INTO[kind]} in {y}"
        top = (r.get("top") or {}).get(f"{kind}_lb")
        if top and top.get("year") == y and top.get("chems"):
            name, v, fl = top["chems"][0]
            s += (f", all of it {chem_name(name)}{' (' + _flagged(fl)[2:] + ')' if _flagged(fl) else ''}"
                  if top.get("of") == 1 else f", the largest part {chem_name(name)} ({amount(v, 'lb')}{_flagged(fl)})")
        if dioxin:
            s += f", and {dioxin}"
    else:
        s = f"{dioxin} {INTO[kind]} in {y}"
    w = r.get("waters") or {}
    if kind == "water" and w.get("year") == y and w.get("names"):
        s += f", into {_quoted(w['names'])}"
    if len(ys) == 1:
        s += ", the only year it reported one"
    elif len(ys) == ys[-1] - ys[0] + 1:
        s += f", in every year {ys[0]}–{ys[-1]}"
    else:
        s += f", in {len(ys)} of the years {ys[0]}–{ys[-1]}"
    return s


def facility(r: dict, m: float) -> str:
    who = f'"{r["name"]}", ' if r.get("name") else ""
    what = r.get("sector") or "sector not given"
    head = f"TRI {r['id']} ({who}{what}{', a federal facility' if r.get('federal') else ''}), {_dist(m)} away"
    return head + ": " + "; ".join(c for c in (kind_clause(r, k) for k in kinds(r)) if c)


def describe(lat, lon, county_name: str | None = None, radius_m: float = RADIUS_M) -> str | None:
    """The tri_releases line, or None without a position or a store."""
    m = meta()
    if not m or lat is None or lon is None:
        return None
    hits = near(lat, lon, radius_m)
    mi = f"{radius_m / MILE_M:g} mi"
    y0, y1 = m.get("years") or [None, None]
    read = (f"TRI's basic data files for Texas, reporting years {y0}–{y1}, forms processed as of "
            f"{m.get('processed_as_of') or 'a date not given'}, read {m.get('retrieved') or 'undated'}")
    where = f" of the centroid{' in ' + county_name + ' County' if county_name else ''}"
    c = county(county_name) if county_name else None
    tail_county = ""
    if c and c["unplaced"]:
        tail_county = (f"; {county_name} County has {c['facilities']:,} such facilit"
                       f"{'y' if c['facilities'] == 1 else 'ies'} in TRI, {c['unplaced']:,} of them counted but never "
                       "measured from, the point TRI gives more than a mile outside the county")
    if not hits:
        return (f"toxic releases to water and underground: EPA's Toxics Release Inventory names no facility that "
                f"reported a release to water or an underground injection within {mi}{where} ({read})" + tail_county
                + f" — {COVERAGE}, so this is an absence in TRI, not a finding that nothing is discharged near the "
                  "parcel")
    n = len(hits)
    have = {k for r, _d in hits for k in kinds(r)}
    by = ", ".join(f"{sum(1 for r, _d in hits if k in kinds(r))} {COUNTED[k]}" for k in KINDS if k in have)
    k1 = sum(1 for _r, d in hits if d <= NEAR_M)
    within_1km = "" if n == 1 else f", {k1 if k1 else 'none'} of them within 1 km"
    r0, d0 = hits[0]
    parts = [f"the nearest, {facility(r0, d0)}"]
    big = max(((r, d) for r, d in hits if pounds(r, y1) > 0), key=lambda t: (pounds(t[0], y1), -t[1]), default=None)
    if big and big[0]["id"] != r0["id"]:
        parts.append(f"the largest in {y1}, {facility(*big)}")
    notes = [ESTIMATES]
    if "water" in have:
        notes.append(DOWNSTREAM)
    if "class_i" in have:
        notes.append(CLASS_I)
    if "class_ii_v" in have:
        notes.append(CLASS_II_V)
    if "underground" in have:
        notes.append(UNSPLIT)
    notes.append(COVERAGE)
    return (f"toxic releases to water and underground: within {mi}{where}, {n} facilit{'y' if n == 1 else 'ies'} "
            f"reported to EPA's Toxics Release Inventory a release to water or an underground injection "
            f"({by + '; ' if n > 1 else ''}{read}){within_1km}: " + "; ".join(parts) + tail_county + " — "
            + "; ".join(notes))

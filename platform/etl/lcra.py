"""
lcra: what the Lower Colorado River Authority asks of a tract near the Highland Lakes, and where it asks it.

    at(rec) -> dict | None         which of its two rules reach the tract, and how surely
    line(rec) -> str | None        the site page's line                          (sitelines.highland_lakes_line)
    read(rec) -> dict | None       what the readiness read says and asks         (readiness.development_readiness)
    step(rec) -> dict | None       the timeline's step                           (timeline.steps_for)
    septic(rec) -> str | None      who permits a septic system, where LCRA does  (the timeline, the readiness read)
    next_step(rec) -> str | None   what a lot developer does about it            (strategyscore.develop_lots)
    row(rec) -> dict | None        the permit in the evidence checklist          (present.checklist)
    fee(acres, light) -> float     the application's fee by LCRA's schedule

TWO RULES IN TWO PLACES. Until 2026-12-30 the platform knew one place. A tract in LCRA's Water Quality Zone was told
that more than 10,000 square feet of impervious cover needs LCRA's permit, and every tract outside it was told nothing.

- THE WATERSHED ORDINANCE holds in the Lake Travis watershed in Travis County, in the Colorado River's watershed in
  Burnet County and in a portion of Llano County. In the first two it is drawn here from TCEQ's own watersheds of the
  lakes (data/overlays/swap_watersheds.geojson): 277.7 square miles of Travis County and 535.8 of Burnet County, where
  the federal basins give 535.9. All of Llano County drains to the lakes, and which portion the ordinance takes in is
  shown on LCRA's map alone, so a tract there is told to ask.
- THE SEPTIC RULES hold in the Water Quality Zone, 2,000 feet deep around the lakes (data/overlays/lcra_wqz.geojson,
  266 square miles). There LCRA, and not the county, permits a septic system.

A tract's record holds its centre and its acres and no outline. Both places are read at the centre and at eight points
on the circle of the tract's own acres about it: where they differ, the line says that the boundary runs there.
Nothing is stamped and nothing is scored: what a permit costs in time and in fees is told in words.
"""
from __future__ import annotations

import functools
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path += [HERE, os.path.dirname(os.path.dirname(HERE))]
import swapwatershed                                                       # noqa: E402
from landscore import acres_phrase                                         # noqa: E402

LAKES = {100: "Inks Lake", 128: "Lake Buchanan", 167: "Lake LBJ", 168: "Lake Marble Falls", 193: "Lake Travis"}
WHERE = {"Burnet": frozenset(LAKES), "Llano": frozenset(LAKES), "Travis": frozenset({193})}
ZONE, ZONE_COUNTIES = "lcra_wqz", frozenset(WHERE) | {"San Saba", "Lampasas"}
BAND = 0.01                                                                # degrees of latitude, about a kilometre
BURNET = (-98.46, 30.40, -97.82, 31.04)                                    # the county's box, west to north
SLIVER_M = 300.0                                                           # TCEQ's simplified outlines part by less

# LCRA's own papers. Each number below stands in the passage on file, and a check holds the two together.
MAP = "https://waterquality.lcra.org/ossf/?layer=nps"
PAPERS = {
    "ordinance": {"since": "2022-01-01", "read": "2026-12-29",
                  "url": "https://www.lcra.org/download/highland-lakes-watershed-ordinance/?wpdmdl=11765",
                  "excerpt": "sources/lcra/highland-lakes-watershed-ordinance-2022-01-01.excerpt.txt"},
    "manual": {"read": "2026-12-29",
               "url": "https://www.lcra.org/download/watershed_technicalmanual-pdf/?wpdmdl=19934",
               "excerpt": "sources/lcra/highland-lakes-technical-manual.excerpt.txt"},
    "fees": {"since": "2022-01-01", "read": "2026-12-29",
             "url": "https://www.lcra.org/download/hlwo-fee-schedule-jan-2022/?wpdmdl=25668",
             "excerpt": "sources/lcra/highland-lakes-fee-schedule-2022-01-01.excerpt.txt"},
    "page": {"read": "2026-12-29",
             "url": "https://www.lcra.org/water/permits-contracts/watershed-management-ordinance/",
             "excerpt": "sources/lcra/watershed-ordinance-page-2026-12-29.excerpt.txt"},
    "septic": {"since": "2010-04-05", "read": "2026-12-30",
               "url": "https://www.lcra.org/download/water_ossforderandfee-pdf/?wpdmdl=12215",
               "excerpt": "sources/lcra/on-site-sewage-facilities-rules-2010-04-05.excerpt.txt"}}
COVER_SQFT, DISTURBED = 10_000, "an acre"                                  # 4.1(b): below both, a written notice alone
PLATTED = {"Travis": "February 1, 1990"}                                   # 4.1(b): land platted before it, likewise
PLATTED_ELSEWHERE = "June 1, 1992"
MEETING_ACRES, MEETING_SHOP = 20, "three"                                  # 5.1(a): homes on more, commercial on more
LIGHT_COVER = 15                                                           # 5.1(b): percent; the "alternate standards"
DAYS = {"complete": 10, "review": 30, "light": 21, "again": 30}            # 6.1(d)
MONTHS_AT_MOST = 6                                                         # 6.1(d): all the time an applicant is given
BUFFER = {"Travis": "25 to 300 ft of a creek's centreline by the acres it drains, or 25 ft of its 100-year floodplain"}
BUFFER_ELSEWHERE = "25 ft of the bank of a creek or swale that drains more than five acres"
FEE_BASE, FEE_RATES = 1_830, {False: ((10, 366), (100, 165), (None, 146)), True: ((100, 73), (None, 18))}
HOUSE_SQFT, FIELD_SQFT, TRAVIS_CONTOUR = 2_500, 5_000, 681                 # septic rules 10.06


class _Places:
    """A few polygons asked at many points, for a search scores thousands of tracts and asks nine points of each: the
    ray that settles a point meets only the edges in its own band of latitude, some tens and not thousands."""

    def __init__(self, shapes) -> None:
        self.bands: dict[int, dict[tuple, list]] = {}
        for n, (value, shape) in enumerate(shapes):
            for part in [shape["coordinates"]] if shape["type"] == "Polygon" else shape["coordinates"]:
                for ring in part:
                    for (x, y, *_), (u, v, *_) in zip(ring, ring[1:] + ring[:1]):
                        for band in range(int(min(y, v) // BAND), int(max(y, v) // BAND) + 1):
                            self.bands.setdefault(band, {}).setdefault((value, n), []).append((x, y, u, v))

    def __call__(self, lat: float, lon: float):
        for (value, _), edges in self.bands.get(int(lat // BAND), {}).items():
            inside = False
            for x, y, u, v in edges:
                if (y > lat) != (v > lat) and lon < (u - x) * (lat - y) / (v - y) + x:
                    inside = not inside
            if inside:
                return value
        return None


@functools.lru_cache(maxsize=1)
def _lake_map() -> _Places | None:
    """The lake whose watershed a point lies in, by TCEQ's number; 0 in another watershed about Burnet County, whose
    east drains to the Brazos and to Austin; None in none."""
    if not swapwatershed.available():
        return None
    mine, others = [], []
    for f in swapwatershed._ov().features(swapwatershed.LAYER, bool):
        lake, box = _whole(f["properties"].get("WSHD_ID")), f.get("bbox")
        if lake in LAKES:
            mine.append((lake, f["geometry"]))
        elif not box or (box[0] <= BURNET[2] and box[2] >= BURNET[0] and box[1] <= BURNET[3] and box[3] >= BURNET[1]):
            others.append((0, f["geometry"]))
    return _Places(mine + others)


@functools.lru_cache(maxsize=1)
def _zone_map() -> _Places | None:
    """Whether a point lies in LCRA's Water Quality Zone."""
    ov = swapwatershed._ov()
    if not os.path.exists(os.path.join(ov.directory, ZONE + ".geojson")):
        return None
    return _Places((True, f["geometry"]) for f in ov.features(ZONE, bool))


def reload() -> None:
    for kept in (_lake_map, _zone_map, _found):
        kept.cache_clear()


def _whole(v) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _num(v) -> float | None:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _named(v) -> bool:
    return bool(v) and str(v).strip().upper() not in ("NONE", "NULL", "")


def county_of(rec: dict) -> str:
    return re.sub(r"\s+county$", "", str(rec.get("parcel.county") or rec.get("county") or "").strip(),
                  flags=re.I).title()


def acres_of(rec: dict) -> float | None:
    a = _num(rec.get("parcel.gross_acres")) or _num(rec.get("parcel.acquisition_acres"))
    return a if a and a > 0 else None


def reach(acres: float | None) -> float:
    """The radius in metres of the circle that holds the tract's acres."""
    return math.sqrt((acres or 0.0) * 4046.8564224 / math.pi)


def _drains(lakes: _Places, county: str, lat: float, lon: float) -> int | None:
    """The lake of WHERE a point drains to, or None. In Burnet and Llano counties every point lies in one watershed or
    another, so a point in none is a gap between two simplified outlines: the ground about it answers. In Travis
    County, where TCEQ maps no watershed over half of the ground, it is outside."""
    v = lakes(lat, lon)
    if v is None and county != "Travis":
        near = [x for x in (lakes(*p) for p in _around(lat, lon, SLIVER_M)) if x is not None]
        v = max(near, key=near.count, default=None)
    return v if v in WHERE[county] else None


def _around(lat: float, lon: float, r: float) -> list[tuple[float, float]]:
    return [(lat + r * math.cos(a) / 111_320.0, lon + r * math.sin(a) / (111_320.0 * math.cos(math.radians(lat))))
            for a in (k * math.pi / 4 for k in range(8))] if r else []


@functools.lru_cache(maxsize=20_000)
def _found(county: str, lat: float, lon: float, acres: float | None) -> tuple:
    """(ordinance, lake, centre, septic) as at() tells them, by the place alone. Kept, since one page and one search
    row ask it several times."""
    points = [(lat, lon), *_around(lat, lon, reach(acres))]
    lakes, zone = _lake_map(), _zone_map()
    ordinance = lake = septic_ = None
    centre = False
    if lakes and county in WHERE:
        found = [_drains(lakes, county, *p) for p in points]
        first = next((i for i in found if i), None)
        if first:
            centre, lake = bool(found[0]), LAKES[first]
            ordinance = "ask" if county == "Llano" else "holds" if all(found) else "edge"
    if zone:
        inside = [zone(*p) for p in points]
        septic_ = "zone" if inside[0] else "edge" if any(inside) else None
    return ordinance, lake, centre, septic_


def at(rec: dict) -> dict | None:
    """Which of LCRA's two rules reach the tract:

        county, acres, city (the city it lies in, or None)
        ordinance   "holds"; "edge", where the watershed's line runs within the reach of the tract's acres; "ask", in
                    Llano County, where LCRA's map alone decides; None
        lake, centre  the lake the tract drains to, and whether its centre does
        septic      "zone", the centre lies in LCRA's Water Quality Zone; "edge"; None

    None where neither does, and in a county that has no part in either."""
    county = county_of(rec)
    if county not in ZONE_COUNTIES:
        return None
    lat, lon, acres = _num(rec.get("location.lat")), _num(rec.get("location.lon")), acres_of(rec)
    ordinance = lake = septic_ = None
    centre = False
    if lat is not None and lon is not None:
        ordinance, lake, centre, septic_ = _found(county, lat, lon, acres)
    if rec.get("parcel.lcra_wqz") is True:
        septic_ = "zone"
    if not ordinance and not septic_:
        return None
    city = rec.get("parcel.in_city")
    return {"county": county, "acres": acres, "city": str(city).title() if _named(city) else None,
            "ordinance": ordinance, "lake": lake, "centre": centre, "septic": septic_}


def fee(acres: float, light: bool) -> float:
    """LCRA's fee for a Development Permit on so many acres, every acre counted; `light` under the alternate
    standards."""
    total, below = float(FEE_BASE), 0.0
    for upto, rate in FEE_RATES[light]:
        top = acres if upto is None else min(acres, float(upto))
        total += max(0.0, top - below) * rate
        below = top
    return total


def _miles(acres: float | None) -> str:
    m = reach(acres) / 1609.344
    return f"{m:.1f} mile" + ("s" if round(m, 1) > 1 else "") if m >= 0.1 else "a tenth of a mile"


def _place(r: dict) -> str:
    """Where the ordinance stands to the tract, as a sentence."""
    if r["ordinance"] == "ask":
        return (f"the land drains to {r['lake']}, and LCRA's Highland Lakes Watershed Ordinance holds in a portion of "
                f"Llano County that its own map shows ({MAP}): ask LCRA whether the tract lies in it")
    basin = "the Lake Travis watershed" if r["county"] == "Travis" else "the Colorado River's watershed"
    if r["ordinance"] == "holds":
        return (f"the land drains to {r['lake']}, in {basin} in {r['county']} County, where LCRA's Highland Lakes "
                "Watershed Ordinance holds beside the county's own rules")
    within = f"within {_miles(r['acres'])} of it, as far as the tract's acres reach,"
    ground = (f"the centre drains to {r['lake']} and ground {within} does not" if r["centre"] else
              f"the centre drains elsewhere, and ground {within} drains to {r['lake']}")
    return (f"the line of {basin}, where LCRA's Highland Lakes Watershed Ordinance holds in {r['county']} County, runs "
            f"through or beside the tract ({ground}): LCRA's map settles which part is in ({MAP})")


def _asks(r: dict) -> str:
    sure = r["ordinance"] == "holds" and not r["city"]
    buffer = BUFFER.get(r["county"], BUFFER_ELSEWHERE)
    platted = PLATTED.get(r["county"], PLATTED_ELSEWHERE)
    a = r["acres"]
    cost = (f". By its schedule of 2022 the application costs ${fee(a, True):,.0f} on {acres_phrase(a)} under those "
            f"lighter standards and ${fee(a, False):,.0f} otherwise, if every acre counts") if a and a >= 1 else ""
    return (("W" if sure else "Where it holds, w")
            + f"ork that makes {COVER_SQFT:,} sq ft of impervious cover or more, or disturbs {DISTURBED} or more, "
            f"needs LCRA's development permit; less of it, and land platted before {platted} and not since, needs a "
            f"written notice alone. The permit asks a meeting with LCRA first, for homes on more than {MEETING_ACRES} "
            f"acres and for a commercial site of more than {MEETING_SHOP}; the runoff cleaned, by planted strips and "
            f"spread flow alone where impervious cover stays at {LIGHT_COVER}% or less; and nothing built within "
            f"{buffer}. LCRA has {DAYS['complete']} days to say whether an application is complete and up to "
            f"{DAYS['review']} more to review it ({DAYS['light']} under the lighter standards)" + cost)


def _city(r: dict) -> str:
    return (f"Inside {r['city']}: LCRA leaves the permit to a city that has an ordinance of its own under an agreement "
            "with LCRA, so ask the city whether it has one")


def _septic(r: dict) -> str:
    who = ("LCRA, and not the county, permits septic systems here" if r["septic"] == "zone" else
           "Part of the tract may lie in LCRA's Water Quality Zone, where LCRA and not the county permits septic "
           "systems")
    where = (": the centre lies in its Water Quality Zone, 2,000 ft deep around the lakes" if r["septic"] == "zone"
             else " (it reaches 2,000 ft around the lakes)")
    travis = (f"; at Lake Travis a new lot's smallest size is counted at or above the {TRAVIS_CONTOUR}-ft contour, "
              "on private wells at least half of it") if r["county"] == "Travis" else ""
    return (who + where + f". Every system needs its permit whatever the lot's size, and a new subdivision's sewage "
            f"plan shows room on each lot for a house ({HOUSE_SQFT:,} sq ft) and for the field "
            f"({FIELD_SQFT:,})" + travis)


def line(rec: dict) -> str | None:
    """What LCRA asks of the tract, for the site page."""
    r = at(rec)
    if not r:
        return None
    parts = []
    if r["ordinance"]:
        parts += [_place(r)] + ([_city(r)] if r["city"] else []) + [_asks(r)]
    if r["septic"]:
        parts.append(_septic(r))
    text = ". ".join(p[:1].upper() + p[1:] if i else p for i, p in enumerate(parts))
    papers = " and ".join(["ordinance of January 1, 2022, technical manual and fee schedule"] * bool(r["ordinance"])
                          + ["septic rules of April 5, 2010"] * bool(r["septic"]))
    drawn = "; the lakes' watersheds are TCEQ's" if r["ordinance"] else ""
    return f"Highland Lakes: {text} (LCRA: {papers}, read December 2026{drawn}, looked up around the tract's centre)"


def read(rec: dict) -> dict | None:
    """The readiness read's facts, estimates and open questions. Each question names LCRA, by which the research plan
    sends it there."""
    r = at(rec)
    if not r:
        return None
    out: dict[str, list[str]] = {"facts": [], "estimates": [], "confirm": []}
    need = f"its development permit from {COVER_SQFT:,} sq ft of impervious cover or {DISTURBED} disturbed"
    if r["ordinance"] == "holds" and not r["city"]:
        out["facts"].append(f"drains to {r['lake']}, where LCRA's Highland Lakes Watershed Ordinance asks {need} "
                            "(LCRA, January 1, 2022)")
        out["confirm"].append("LCRA's pre-development meeting before the site is laid out: what its Highland Lakes "
                              "permit asks for the runoff and along the creeks")
    elif r["ordinance"]:
        out["facts"].append(f"{'part of it ' if r['ordinance'] == 'edge' else ''}drains to {r['lake']}; where LCRA's "
                            f"Highland Lakes Watershed Ordinance holds it asks {need} (LCRA, January 1, 2022)")
        out["confirm"].append(
            f"whether {r['city']} permits runoff to the Highland Lakes itself, under an agreement with LCRA, or LCRA "
            "does" if r["city"] else
            "whether the tract lies where LCRA's Highland Lakes Watershed Ordinance holds: LCRA's own map shows it")
    if r["ordinance"] and r["acres"] and r["acres"] >= 1:
        out["estimates"].append(f"LCRA's fee for its Highland Lakes permit on {acres_phrase(r['acres'])}: "
                                f"${fee(r['acres'], True):,.0f} with impervious cover at {LIGHT_COVER}% or less, "
                                f"${fee(r['acres'], False):,.0f} otherwise, if every acre counts (its schedule "
                                "of 2022)")
    if r["septic"]:
        out["facts"].append(("" if r["septic"] == "zone" else "part of it may lie ") + "in LCRA's Water Quality Zone "
                            "along the lakes, where LCRA and not the county permits septic systems")
    return out


def step(rec: dict) -> dict | None:
    """The permit as a step of the timeline: its label, its authority, its months at best, as expected and in a
    difficult case, what they rest on, and whether it is sure that the tract needs one."""
    r = at(rec)
    if not r or not r["ordinance"]:
        return None
    sure = r["ordinance"] == "holds" and not r["city"]
    month = 365.25 / 12
    return {"label": "Watershed development permit from LCRA" + ("" if sure else ", where its ordinance holds"),
            "authority": "Lower Colorado River Authority (Highland Lakes Watershed Ordinance, sections 4 to 6)"
                         + (f", or {r['city']} under its agreement with LCRA" if r["city"] else ""),
            "months": (round((DAYS["complete"] + DAYS["light"]) / month, 1),
                       round((DAYS["complete"] + DAYS["review"] + DAYS["again"]) / month, 1), float(MONTHS_AT_MOST)),
            "basis": f"{DAYS['complete']} days to find the application complete and {DAYS['light']} to review it at "
                     f"{LIGHT_COVER}% impervious cover or less; {DAYS['review']} days otherwise, and {DAYS['again']} "
                     f"more where the plans are revised; at most {MONTHS_AT_MOST} months for an applicant's answers"
                     + ("" if sure else ". Whether it holds here is LCRA's to say"),
            "sure": sure}


def septic(rec: dict) -> str | None:
    """Who permits a septic system where the tract lies in LCRA's zone or reaches it; None where the county does."""
    r = at(rec)
    if not r or not r["septic"]:
        return None
    return "LCRA" if r["septic"] == "zone" else f"LCRA in its Water Quality Zone and {r['county']} County outside it"


def row(rec: dict) -> dict | None:
    """The permit as a row of the presentation's evidence checklist: item, evidence, authority, next."""
    r = at(rec)
    if not r or not r["ordinance"]:
        return None
    law, sure = "LCRA's Highland Lakes Watershed Ordinance", r["ordinance"] == "holds" and not r["city"]
    seen = {"holds": f"the land drains to {r['lake']}, where {law} holds",
            "ask": f"the land drains to {r['lake']}; {law} holds in a portion of Llano County that LCRA's own map "
                   "shows",
            "edge": f"the line of the watershed where {law} holds runs through or beside the tract"}[r["ordinance"]]
    asks = "a meeting before the application, and the development permit before ground is broken"
    return {"item": "LCRA's watershed permit", "evidence": seen,
            "authority": "the Lower Colorado River Authority"
                         + (f", or the City of {r['city']} under an agreement with it" if r["city"] else ""),
            "next": "LCRA asks " + asks if sure else
                    f"Ask {'the city and ' if r['city'] else ''}LCRA whether it holds here; where it does, {asks}"}


def next_step(rec: dict) -> str | None:
    """What a lot developer does about the ordinance before the lots are laid out."""
    r = at(rec)
    if not r or not r["ordinance"]:
        return None
    need = (f"{COVER_SQFT:,} sq ft of impervious cover or {DISTURBED} of disturbed ground, which a subdivision's roads "
            "pass, needs")
    if r["ordinance"] == "holds" and not r["city"]:
        return (f"Meet with LCRA before laying out lots: the land drains to {r['lake']}, where its Highland Lakes "
                f"Watershed Ordinance holds, and {need} its development permit.")
    if r["ordinance"] == "holds":
        return (f"Ask {r['city']} whether the city or LCRA issues the Highland Lakes watershed permit, before laying "
                f"out lots: {need} one.")
    return ("Ask LCRA whether its Highland Lakes Watershed Ordinance reaches the tract, before laying out lots: where "
            f"it does, {need} {'its development permit' if not r['city'] else 'a permit of the city or of LCRA'}.")

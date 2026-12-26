#!/usr/bin/env python3
"""Re-read the state_minerals and state_lease_terms golden rows from the General Land Office's lease layers as held,
apart from build_glo_state_leases.py and stateleases.py.

    python3 platform/qa/glo_leases_check.py GOLDEN.json OUT.json [RAW_DIR]   # RAW_DIR: data/water/raw/glo_state_leases
    python3 platform/qa/glo_leases_check.py --self-test

WHAT IT READS. The pages of both layers the builder kept, held to the counts of their note. Where the builder draws
each outline to a metre in a projection and the reader counts the edges a line crosses, this reader takes the outline
as served, in degrees, and sums the angle its edges turn about the parcel's center: a point inside is turned about
once, one outside or in a hole not at all. How far off a drawing lies is measured to its nearest side in a projection
laid about the parcel's own center, where every distance from that center is true.

ITS RULES are written again here, and share no function with the builder or the reader:
  * whose the minerals are, and whether the surface was the State's too, is read from the land type by the Land
    Office's own legend (gisweb.glo.texas.gov/webpage/GISWebLegend.pdf): 07 Relinquishment Act Land, 08 Free Royalty
    Land, 13 Judgments, 14 Gifts, 15 Surface Sold / All Minerals Reserved, 16 the same with a part of them, four whose
    surface it has as the State's without a reserve: 04, 12, 18 and 19 (13 and 14 only "unless otherwise noted"), and
    the lands of its agencies, 31 to 64 but for the highways' 56;
  * a lease typed "RAL", or one with no type on land type 07 alone, is made by the surface owner as the State's agent,
    and its royalty and total bonus are the State's half. Where its royalty is more than a half comes to it is the
    State's own if it was made on a day the State made others of its own, and else nothing says who made it, or whose
    the total is; nor does it of one before 1979 at about an eighth, the half of a quarter or the whole. One typed
    "Free Royalty" on land type 07 alone is read as one with no type;
  * a lease typed "HROW" or "RAL HROW" is a road's, "River Fee" a river's, "Upland ..." and "52.190" the State's own
    making, one that names an agency that agency's, and one with no type, or in a federal unit, is what its land type
    says; what is typed as unleased, and an agreement to share a unit's production, is no lease. A strip of a road,
    leased or not, tells nothing of the land it runs through, though its drawing be typed as that land;
  * a bonus was paid on the net acres of the day the lease was made. Where the total and the figure an acre disagree,
    the total holds for a lease sold by sealed bid, and none is told for another. On an owner's lease the figure an acre
    is the whole or the State's half, and none is told where it is neither. Nor is one told where the total alone is
    filed and goes by whole or half dollars into the gross acres and not into the fewer net: it may have been paid on
    either;
  * what a lease holds now is read from its acres of now, the gross and the net. Where no net is filed of now that of
    the first day stands for it, as great a part of the gross; where no gross is, the net if it is more than the lease
    was made for, the acres drawn if they are a good part fewer than those, and else those. It is an undivided share
    where the net is the less, if it is marked as one or was one when made; but not where the drawing covers its net
    acres and no more, for then it holds all that is drawn. One that is neither has given up what its net acres leave
    out;
  * two leases of one sale filed with one bonus and one acreage, to a part of an acre, carry one lease's figures: those
    of the one drawn over so many acres;
  * a lease drawn in several parts counts once. Of several that hold a tract the one told is that which holds the most
    of its oil and gas, by the undivided share it is filed for and the land drawn for it that it does not hold; then the
    newest, that of the most net acres, the last by number. Of those that no longer do, the last to end: one that runs
    on elsewhere and gave this tract up is taken to have held it for its primary term, or to the day read.

WHAT IT TAKES OVER, so that its agreement says nothing about it, are the figures the builder and the reader draw their
lines at: a royalty over 15 percent is a whole one, over half a slip on Relinquishment Act land, under a sixteenth a
part of a unit's, under an eighth not kept under a road since September 1985; before 1979 one of 12 percent or more may
be the whole; three leases of its own make a day the State's; two figures of a bonus agree to a tenth; a sale's total
holds at $10 an acre or more; a bonus is over $10 in all, and $1 to $50,000 an acre; the net acres of now stand for
those of the first day where they are its gross to 2 percent; a total that is a round hundred tells nothing of the acres
it was paid on; a lease carries another's figures where that one is drawn over them to a tenth and it over half as much
again or under two thirds; an undivided share is under 95 percent of the gross acres; the acres of now are others than
the first where they are over 2 percent off; land has been given up where under nine tenths of the first acres are
drawn; a drawing covers its lease's net acres and no more where the two are within a tenth of each other and it is at
most four fifths of the gross; a drawing is wrong 5 kilometres outside of every county of its lease, and says so half as
large again as the lease's acres; two leases hold as much of a tract to 2 percent of it; a depth is from 500 to 30,000
ft; no lease is older than 1917; and the second row's 10 miles and 5 years.

WHAT HOLDS THE FIGURES THEMSELVES is the State's sales: the leases it sold by sealed bid are set beside the tracts of
its Tabulations of Bids (data/oil/glo_lease_bids.json), each beside those of the last sale in the 75 days before it, of
its county and its acreage, and the count of those told at the bid is printed.

WRITES both rows whole, as the lines phrase them. No name is in the pages and none is printed. No request is made.

THE STORE'S PAGES. Before any row it says whether the pages held are the ones the store was built from, by the sha256
the store's meta records of them all: where they are not, a row that differs may differ by the pages.
"""
from __future__ import annotations

import collections
import datetime as _dt
import functools
import hashlib
import json
import math
import os
import re
import statistics
import sys
from typing import Callable

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qa_common as qa                                                     # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
RAW = os.path.join(ROOT, "data", "water", "raw", "glo_state_leases")
STORE = os.path.join(ROOT, "data", "oil", "glo_state_leases.json.gz")
BIDS = os.path.join(ROOT, "data", "oil", "glo_lease_bids.json")
MILES, YEARS = 10, 5
AGENT = ("the surface owner leases them as the State's agent for half of the bonus, rental and royalty, and shares "
         "equally with it what a lessee pays beyond the lease form's own terms, as for surface damages or a pipeline "
         "easement; an agreement for pay over the minerals' development, made apart from the lease, could void it and "
         "forfeit that agency")
SOLE, PART = "on land whose oil and gas the State leases itself", "on land of whose oil and gas the State owns a part, "
WHERE = {"07": "on Relinquishment Act land, whose oil and gas are the State's",
         "08": "on land the State sold keeping a royalty in the oil and gas (free royalty land)",
         "13": "on land where a court's judgment gave the State the oil and gas, or a part of them",
         "04": SOLE, "12": SOLE, "15": SOLE, "19": SOLE, **dict.fromkeys(("14", "16", "18"), PART + "which it leases "
                                                                                                    "itself")}
AGENCY = {**dict.fromkeys(("31", "34", "51", "52", "55", "61", "62", "63", "64"), "Other State Agency Lands"),
          "50": "Texas Department of Criminal Justice Lands", **dict.fromkeys(("59", "60"), "Texas Parks and Wildlife "
                                                                                           "Lands")}
THEIRS = "on land filed as {}, whose oil and gas, or a part of them, the State leases"
WHERE.update((c, THEIRS.format(name)) for c, name in AGENCY.items())
SOME = {"13", "14", "16", "18", *AGENCY}                                   # the State may own but a part of them there
OPEN = {WHERE["08"], WHERE["13"]}                                          # a lease there need not be the State's own
SURFACE = {"04": "School Land Fee", "12": "Escheat Lands", "18": "Surface and Part Minerals Acquired",
           "19": "Surface and All Minerals Acquired"}
MIXED = "on land whose oil and gas the State owns or keeps a royalty in"
BY_STATE = "made by the State itself and filed with no part for the surface owner"
OVER = {"Expired", "Terminated", "Released", "Cancelled", "Forfeited", "Withdrawn", "Inactive"}
NOW = {"Producing": "producing", "Unitized": "in a unit", "Shut-in": "shut in", "Suspended": "suspended",
       "Held by Production": "held by production", "Extended": "its term extended",
       "Expiration Pending": "its end pending", "Termination Pending": "its end pending"}
NOT_LEASES = {"unleased share", "unleased", "agreement"}
SOLD, ITS_OWN = {"state land", "river", "agency"}, {"state land", "river", "agency", "road", "sea"}
ROADS = "by law on terms no less than the best lease's on the land beside {}, where that is leased"
PARTS = (("road", "under a road, " + ROADS.format("it"), "under roads, " + ROADS.format("each")),
         ("relinquishment act", *["on Relinquishment Act land, the State's half and the surface owner's together"] * 2),
         ("the State's own", *["on Relinquishment Act land, made by the State itself"] * 2),
         ("state land", *["on land whose minerals the State leases itself"] * 2),
         ("agency", "on a State agency's land", "on State agencies' land"),
         ("river", "under a river", "under rivers"))
NOT_TITLE = ("the General Land Office's drawing, which it says does not establish boundaries between private and "
             "public land: not a title opinion")
NOT_YOURS = "what these leases drew, not what this parcel's minerals would"


def held(raw: str, layers: tuple[int, ...] = (1, 11)) -> tuple[list[tuple[int, dict]], str, str]:
    """Every drawing with its layer, the day the pages were read and the sha256 of them all, in the builder's order."""
    with open(os.path.join(raw, "note.json"), encoding="utf-8") as fh:
        note = json.load(fh)
    out: list[tuple[int, dict]] = []
    sha = hashlib.sha256()
    for layer in layers:
        paths = sorted(p for p in os.listdir(raw) if re.fullmatch(rf"l{layer}_\d{{5}}\.json", p))
        n = 0
        for p in paths:
            with open(os.path.join(raw, p), "rb") as fh:
                body = fh.read()
            sha.update(body)
            for f in json.loads(body)["features"]:
                out.append((layer, f))
                n += 1
        if n != int(note["counts"][str(layer)]):
            raise SystemExit(f"layer {layer}: {n:,} drawings held against the {note['counts'][str(layer)]:,} counted")
    return out, note["retrieved"], sha.hexdigest()


# ---------------------------------------------------------------- a drawing

def turns(lon: float, lat: float, rings: list) -> bool:
    """Whether the outline holds the point: each ring's edges turn once about a point inside it, so a point in a ring
    and in no hole is turned about an odd number of rings."""
    n = 0
    for r in rings:
        total = 0.0
        for (x1, y1), (x2, y2) in zip(r, r[1:] + r[:1]):
            a, b = math.atan2(y1 - lat, x1 - lon), math.atan2(y2 - lat, x2 - lon)
            total += (b - a + math.pi) % (2 * math.pi) - math.pi
        n += round(abs(total) / (2 * math.pi))
    return n % 2 == 1


@functools.lru_cache(maxsize=8)
def _about(lat: float, lon: float):
    import pyproj
    return pyproj.Transformer.from_crs(4269, f"+proj=aeqd +lat_0={lat} +lon_0={lon} +ellps=GRS80", always_xy=True)


def away(lat: float, lon: float, rings: list) -> float:
    """The metres from the point to the nearest side of the drawing, 0 where the drawing holds it."""
    if turns(lon, lat, rings):
        return 0.0
    import shapely
    to = _about(lat, lon).transform
    drawn = [to([p[0] for p in r], [p[1] for p in r]) for r in rings if len(r) > 3]
    return min(shapely.LinearRing(list(zip(x, y))).distance(shapely.Point(0, 0)) for x, y in drawn)


@functools.lru_cache(maxsize=2)
def _between(a: int, b: int):
    import pyproj
    return pyproj.Transformer.from_crs(a, b, always_xy=True).transform


def middle(rings: list) -> tuple[float, float] | None:
    """(lat, lon) of a point inside a drawing, by which it is held to its counties."""
    import shapely
    from shapely.ops import transform
    to = _between(4326, 3083)
    g = None
    for r in rings:
        if len(r) < 4:
            continue
        p = shapely.make_valid(transform(to, shapely.Polygon(r)))
        g = p if g is None else g.symmetric_difference(p)
    if g is None or g.is_empty:
        return None
    c = g.representative_point()
    lon, lat = _between(3083, 4326)(c.x, c.y)
    return lat, lon


def acres(rings: list) -> float:
    """The acres an outline holds, on the ellipsoid: a hole runs the other way about, and so takes away."""
    import pyproj
    geod = pyproj.Geod(ellps="GRS80")
    return abs(sum(geod.polygon_area_perimeter([p[0] for p in r], [p[1] for p in r])[0] for r in rings)) / 4046.8564224


@functools.lru_cache(maxsize=1)
def _counties() -> dict:
    from shapely.geometry import shape
    with open(os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson"), encoding="utf-8") as fh:
        return {f["properties"]["name"]: shape(f["geometry"]) for f in json.load(fh)["features"]}


def counties(a: dict) -> set[str]:
    return {n.strip() for n in str(a.get("COUNTY") or "").split(";") if n.strip()}


def astray(a: dict, rings: list) -> bool:
    """Whether a drawing lies over five kilometres outside of every county its lease is filed in."""
    import shapely
    from shapely.ops import nearest_points
    at, names = middle(rings), counties(a)
    if at is None or not names:
        return at is None
    here = shapely.Point(at[1], at[0])
    near = [nearest_points(_counties()[n], here)[0] for n in names]
    return min(qa.hav(*at, p.y, p.x) for p in near) > 5_000


# ---------------------------------------------------------------- a lease's terms

def num(v) -> float:
    try:
        return max(float(str(v).strip()), 0.0)
    except ValueError:
        return 0.0


def date(v) -> _dt.date | None:
    try:
        d = _dt.datetime.strptime(str(v).strip(), "%m/%d/%Y").date()
    except ValueError:
        return None
    return d if d.year >= 1917 else None                                   # one is dated January 1, 1901


def lands(a: dict) -> list[str]:
    return [t.strip() for t in str(a.get("LAND_TYPE") or "").split(";") if t.strip()]


def typed(a: dict) -> str:
    """The type of lease as filed; none for "Free Royalty" on Relinquishment Act land, which no lease of it can be."""
    t = " ".join(str(a.get("LEASE_TYPE") or "").split())
    return "" if t == "Free Royalty" and lands(a) == ["07"] else t


def sort(a: dict) -> str:
    """What the drawing is of: a lease of a road, a river, the State's own land and so on, or no lease."""
    t = typed(a)
    if "Unleased" in t:
        return "unleased share" if t.startswith("RAL") else "unleased"
    if re.match(r"(MPAA|CRA|Unit)\b", t):
        return "agreement"
    if t.startswith("Court"):
        return "judgment"
    if "HROW" in t:
        return "road"
    if t in ("RAL", "Free Royalty"):
        return "relinquishment act" if t == "RAL" else "free royalty"
    if re.match(r"Upland|52\.190", t):
        return "state land"
    if re.match(r"(River|Bay|Gulf) Fee", t):
        return "river" if t[0] == "R" else "sea"
    if re.match(r"TDCJ|TPWD|DADS|A&M|SBVI|TYC|TXDot|THC|TWC|Midwestern", t):
        return "agency"
    if t and not t.startswith("Communtized"):
        return "other"
    key = {"07": "relinquishment act", "08": "free royalty", "01": "river", "56": "road", "65": "road",
           "13": "judgment", **dict.fromkeys(AGENCY, "agency")}
    key.update(dict.fromkeys(("04", "12", "14", "15", "16", "18", "19"), "state land"))
    return next((key[c] for c in lands(a) if c in key), "other")


def told(a: dict, rings: list) -> bool:
    """Whether the lines tell of the drawing at all: not one under a bay or the Gulf, without a number or an outline, or
    drawn far outside of its counties."""
    sea = sort(a) == "sea" or bool(lands(a)) and set(lands(a)) <= {"02", "03", "05"}
    return not sea and bool(a.get("LEASE_NUMBER")) and any(len(r) > 3 for r in rings) and not astray(a, rings)


def agent(a: dict) -> bool:
    """A lease the surface owner made as the State's agent."""
    return typed(a) == "RAL" or not typed(a) and lands(a) == ["07"]


def halved(a: dict) -> bool | None:
    """Whether what is filed is the State's half: False of a lease the State made, None where nothing says, as where
    the royalty is more than a half comes to, or about an eighth before 1979."""
    if not agent(a):
        return False
    oil, began = royalties(a)[0], date(a.get("EFFECTIVE_DATE"))
    return None if oil > .15 or oil >= .12 and began and began.year < 1979 else True


def royalties(a: dict) -> tuple[float, float]:
    """The royalties on oil and on gas as filed, nought where one is missing or cannot be."""
    got = tuple(num(a.get(k)) for k in ("LEASE_ROYALTY_OIL", "LEASE_ROYALTY_GAS"))
    top = .5 if agent(a) else .9999
    oil, gas = (x if x <= top else 0.0 for x in got)
    began = date(a.get("EFFECTIVE_DATE"))
    if sort(a) == "road" and 0 < oil < .1249 and began and began >= _dt.date(1985, 9, 1):
        return 0.0, 0.0                                                     # it may be a part of the royalty
    return oil, gas


def royalty(a: dict) -> float | None:
    """The whole royalty on oil; None where none is told."""
    r = royalties(a)[0]
    whole = 2 * r if halved(a) else r
    return whole if whole >= .0624 else None


def _acreage(a: dict) -> tuple[float, float, float, bool]:
    """The gross and the net acres of the day the lease was made, the net acres now, the mark of an undivided one."""
    gross, net, now = (num(a.get(k)) for k in ("ORIGINAL_GROSS_ACRES", "ORIGINAL_NET_ACRES", "CURRENT_NET_ACRES"))
    return gross, net, now, str(a.get("UNDIVIDED_INTEREST") or "").strip().upper() == "YES"


def paid_on(a: dict) -> float:
    """The acres the bonus was paid on; nought where they are not known."""
    gross, net, now, marked = _acreage(a)
    if net:
        on = min(x for x in (net, gross) if x)
    elif now:
        on = now if not gross or .98 <= now / gross <= 1.02 else 0.0
    else:
        on = 0.0 if marked else gross
    total = num(a.get("BONUS_AMOUNT"))
    alone = abs(total - round(total, -2)) > 1 and not num(a.get("BONUS_AMOUNT_PER_ACRE"))
    if alone and on and on / (gross or on) < .95 and by_halves(total, gross) and not by_halves(total, on):
        return 0.0
    return on


def by_halves(total: float, on: float) -> bool:
    """Whether a total goes by whole or half dollars into so many acres, to the cent."""
    halves = round(total / on * 2)
    return abs(halves / 2 * on - total) <= max(.011, total / 1e6)


def hold(a: dict, over: float) -> dict:
    """What a lease holds now, with so many acres drawn for it now: SHARE, the net and the gross acres of an undivided
    share, None where it is none; LEFT, its acres where they are not those it was made for, nought where they are."""
    first, was = num(a.get("ORIGINAL_GROSS_ACRES")), num(a.get("ORIGINAL_NET_ACRES"))
    gross, net = num(a.get("CURRENT_GROSS_ACRES")), num(a.get("CURRENT_NET_ACRES"))
    drawn = not gross                                                      # the drawing tells it, as of older leases
    if first and drawn:
        gross = first if not net else net if net > first else over if over < .9 * first else first
    if not first or first and .98 <= gross / first <= 1.02:                # as many acres as it was made for
        gross, left = first or gross, 0.0
    else:
        left = gross
    net = net or was * (gross / first if first else 1)
    if not net or not gross or net / gross >= .95:
        return {"SHARE": None, "LEFT": left}
    if (drawn or not left) and over <= .8 * (first or gross) and .9 <= net / over <= 1.1:
        return {"SHARE": None, "LEFT": net}                                # drawn over those acres and no others
    if _acreage(a)[3] or 0 < was < .95 * first:
        return {"SHARE": (net, gross), "LEFT": left}
    return {"SHARE": None, "LEFT": left if set(lands(a)) & SOME else net}


def an_acre(a: dict) -> float | None:
    """The whole bonus an acre; None where none is told."""
    total, filed, on = num(a.get("BONUS_AMOUNT")), num(a.get("BONUS_AMOUNT_PER_ACRE")), paid_on(a)
    half = halved(a)
    if total <= 10:
        total = 0.0                                                         # ten dollars and other consideration
    if total and (half is None or filed and not on):
        return None
    state = total / on if on else 0.0
    if not state or not filed:
        got = 2 * state if state and half else state or filed
    elif half:                                                              # the whole filed, or the State's half of it
        got = next((x for x, y in ((filed, 2 * state), (2 * state, state)) if abs(filed - y) <= .1 * y), 0.0)
    elif abs(filed - state) <= .1 * state:
        got = state
    else:                                                                   # sold at a sale, and at no less than $10
        got = state if sort(a) in SOLD and state >= 10 else 0.0
    return round(got, 2) if 1 <= got <= 50_000 else None


def owned_up(drawn: list[tuple[int, dict]]) -> list[tuple[int, dict]]:
    """The drawings, an owner's lease filed at more than a half comes to, on a day with three leases or more of the
    State's own making, typed as one of those."""
    made: dict[_dt.date | None, set[str]] = {}
    for _layer, f in drawn:
        if sort(f["attributes"]) in ITS_OWN:
            made.setdefault(date(f["attributes"].get("EFFECTIVE_DATE")), set()).add(f["attributes"].get("LEASE_NUMBER"))
    made.pop(None, None)
    days = {d for d, numbers in made.items() if len(numbers) > 2}
    out = []
    for n, f in drawn:
        a = f["attributes"]
        if agent(a) and royalties(a)[0] > .15 and date(a.get("EFFECTIVE_DATE")) in days:
            f = {**f, "attributes": {**a, "LEASE_TYPE": "Upland Fee" if "07" in lands(a) else ""}}
        out.append((n, f))
    return out


def copies(drawn: list[tuple[int, dict]]) -> set[str]:
    """The leases sold by sealed bid that carry the figures of another of the same sale."""
    over: dict[str, float] = {}
    alike: dict[tuple, set[str]] = {}
    for _layer, f in drawn:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings") or []
        if sort(a) in SOLD and an_acre(a) and told(a, rings):
            n, on = a["LEASE_NUMBER"], num(a.get("ORIGINAL_NET_ACRES")) or num(a.get("CURRENT_NET_ACRES"))
            over[n] = over.get(n, 0.0) + acres(rings)
            if on != int(on):
                alike.setdefault((a.get("EFFECTIVE_DATE"), an_acre(a), on), set()).add(n)
    out: set[str] = set()
    for (_day, _usd, on), ns in alike.items():
        if any(.9 * on <= over[n] <= 1.1 * on for n in ns):
            out |= {n for n in ns if not on / 1.5 <= over[n] <= 1.5 * on}
    return out


def cleaned(drawn: list[tuple[int, dict]]) -> list[tuple[int, dict]]:
    """The drawings, each lease by who made it, one that carries another's figures without acres or a bonus."""
    drawn = owned_up(drawn)
    wrong = copies(drawn)
    none: dict = dict.fromkeys(("ORIGINAL_GROSS_ACRES", "ORIGINAL_NET_ACRES", "CURRENT_GROSS_ACRES",
                                "CURRENT_NET_ACRES", "BONUS_AMOUNT", "BONUS_AMOUNT_PER_ACRE"))
    return [(n, {**f, "attributes": {**f["attributes"], **none}} if f["attributes"].get("LEASE_NUMBER") in wrong else f)
            for n, f in drawn]


# ---------------------------------------------------------------- the rows

def _day(d: _dt.date) -> str:
    return f"{d:%B} {d.day}, {d.year}"


def _pct(x: float) -> str:
    return f"{100 * x:.4g} percent"


def _size(x: float) -> str:
    return f"{x:,.0f}" if x >= 100 else f"{x:.3g}"


def _shares(ls: list[dict]) -> str:
    got = [_pct(x) for x in (royalty(a) for a in ls) if x is not None]
    kinds = sorted(set(got), key=lambda t: (-got.count(t), -float(t.split()[0])))
    if not kinds:
        return ""
    if len(kinds) == 1 and len(got) == len(ls):
        return f"royalty {kinds[0]}"
    rest = sum(got.count(t) for t in kinds[3:])
    return "royalty " + ", ".join(f"{t} on {got.count(t)}" for t in kinds[:3]) + (
        f", others on {rest}" if rest else "")


def _paid(ls: list[dict]) -> str:
    got = sorted(x for x in (an_acre(a) for a in ls) if x is not None)
    if not got:
        return ""
    on = "" if len(got) == len(ls) else f" on {len(got)}"
    least, most = f"${got[0]:,.0f}", f"${got[-1]:,.0f}"
    if least == most:
        return f"bonus {least} an acre{on}"
    return f"bonus {least} to {most} an acre{on}" + (
        f", a median of ${statistics.median(got):,.0f}" if len(got) > 2 else "")


def _filed(a: dict, now: bool = False) -> tuple[float, bool]:
    """The acres a lease was made for, or has if it has more; or now, those it holds, and that they are those."""
    left, first = a.get("LEFT") or 0.0, num(a.get("ORIGINAL_GROSS_ACRES")) or num(a.get("CURRENT_GROSS_ACRES"))
    return (left, True) if now and left else (max(first, left), False)


def _narrow(a: dict, rings: list, now: bool = False) -> str:
    """What is said of a lease filed for far fewer acres than are drawn for it, or now, that holds far fewer."""
    (n, held_), over = _filed(a, now), acres(rings)
    if not n or over <= 1.5 * n:
        return ""
    return (f"{'now holding' if held_ else 'for'} {_size(n)} of the {_size(over)} "
            f"acre{'' if _size(over) == '1' else 's'} drawn")


def _hold(a: dict, rings: list) -> float:
    """The part of the oil and gas under the land drawn that a lease holds."""
    n, over = a.get("LEFT") or _filed(a)[0], acres(rings)
    part = n / over if n and over > 1.5 * n else 1.0
    return part * a["SHARE"][0] / a["SHARE"][1] if a["SHARE"] and not set(lands(a)) & SOME else part


def _counted(n: int, of: int) -> str:
    if n == of:
        return "both" if of == 2 else "all"
    return f"{n} of them" if n else "neither" if of == 2 else "none"


def _holds(a: dict, read: _dt.date) -> str:
    """What holds a lease: its wells or its unit as filed, or its primary term, which runs or has run out."""
    began, end = date(a.get("EFFECTIVE_DATE")), date(a.get("PRIMARY_TERM_END_DATE"))
    if a.get("LEASE_STATUS") != "Active" or not end or began and end <= began:
        return NOW.get(a.get("LEASE_STATUS") or "", "")
    if end > read:
        return f"its primary term to {_day(end)}"
    return f"its primary term over since {_day(end)} and not filed as producing"


def _terms_now(a: dict, rings: list, read: _dt.date, where: str) -> str:
    began, (oil, gas), paid = date(a.get("EFFECTIVE_DATE")), royalties(a), an_acre(a)
    said = [f"{'to begin' if began > read else 'dated'} {_day(began)}"] if began else []
    if a["SHARE"]:
        said.append(f"an undivided {_size(a['SHARE'][0])} of {_size(a['SHARE'][1])} acres")
    said += [_narrow(a, rings, now=True), _holds(a, read)]
    if oil >= .0624 or oil and (set(lands(a)) & SOME or sort(a) == "judgment"):
        whose = {None: ", the State's half or the whole", False: " to the State", True: " to the State"}[halved(a)]
        if halved(a) and "07" in lands(a) and where in (WHERE["07"], MIXED):
            whose += " and as much to the surface owner"
        said.append(f"{_pct(oil)} royalty{' on oil' if gas and abs(gas - oil) > .0005 else ''}{whose}")
    if paid is not None:
        said.append(f"a bonus of ${paid:,.0f} an acre in all")
    if typed({"LEASE_TYPE": a.get("ALL_DEPTHS")}) not in ("", "Allow All Depths"):
        said.append(deep(a))
    return ", ".join(x for x in said if x)


def deep(a: dict) -> str:
    """The depths of a lease that is not of all of them: one pair filed as those it covers, the upper one first. One
    filed for all of them and for some says nothing: it holds them all on a part of its land."""
    if "Allow All Depths" in a["ALL_DEPTHS"]:
        return ""
    pair = [str(a.get(k) or "").strip() for k in ("DEPTH_FROM", "DEPTH_TO")]
    if a["ALL_DEPTHS"].strip() == "Specified Depths" and "" not in pair and not any(";" in x for x in pair):
        top, bottom = num(pair[0]), num(pair[1])
        if top < bottom and 500 <= bottom <= 30_000:
            return f"only the depths {f'from {top:,.0f}' if top else 'down'} to {bottom:,.0f} ft"
    return "only some depths"


def _where(codes: list[str]) -> set[str]:
    """Where the land types put the land; its agencies' by the names of all of them, or by none where the drawing covers
    land of a type that is no agency's as well."""
    names = " and ".join(dict.fromkeys(AGENCY.get(c, "") for c in codes))
    theirs = THEIRS.format(names if set(codes) <= set(AGENCY) else "a State agency's")
    return {theirs if c in AGENCY else WHERE[c] for c in codes if c in WHERE}


def _over(t: tuple, read: str) -> tuple:
    """The order in which leases that no longer hold the point ended: by the day filed as the end, or of one that runs
    on elsewhere by the end of its primary term, no later than the day read; then as the leases themselves."""
    rank, a, _rings = t
    ended = date(a.get("LEASE_STATUS_DATE")) if a.get("LEASE_STATUS") in OVER else None
    ran = min(read, str(date(a.get("PRIMARY_TERM_END_DATE")) or ""))
    return max(rank[1], str(ended or ran)), rank[1:]


def minerals(lat: float, lon: float, drawn: list[tuple[int, dict]], read: str) -> list[str]:
    """The state_minerals row."""
    day = _dt.date.fromisoformat(read)
    over: dict[str, tuple] = {}
    for layer, f in drawn:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings") or []
        xs, ys = [p[0] for r in rings for p in r], [p[1] for r in rings for p in r]
        if (not set(lands(a)) & set(WHERE) or not xs or not min(xs) <= lon <= max(xs) or not min(ys) <= lat <= max(ys)
                or not turns(lon, lat, rings) or not told(a, rings) or sort(a) in ("road", "unleased")):
            continue
        live = layer == 1 and a.get("LEASE_STATUS") not in OVER
        net = num(a.get("ORIGINAL_NET_ACRES")) or num(a.get("CURRENT_NET_ACRES"))
        name = a["LEASE_NUMBER"]
        rank = (live, str(date(a.get("EFFECTIVE_DATE")) or ""), net, name)
        if name not in over or rank > over[name][0]:
            whole = sum(acres((g.get("geometry") or {}).get("rings") or []) for n, g in drawn
                        if n == layer == 1 and g["attributes"].get("LEASE_NUMBER") == name
                        and told(g["attributes"], (g.get("geometry") or {}).get("rings") or []))
            over[name] = (rank, {**a, **(hold(a, whole) if whole else {"SHARE": None, "LEFT": 0.0})}, rings)
    if not over:
        return []
    ls = sorted(over.values(), key=lambda t: t[0], reverse=True)
    sure = [t for t in ls if not _narrow(t[1], t[2])]
    kinds = [(_where(lands(a)), lands(a)) for _rank, a, _rings in sure or ls]
    where, types = next(((min(k), codes) for k, codes in kinds if len(k) == 1), (MIXED, ["-"]))
    text = [f"By the General Land Office's map of the State's oil and gas leases, read {_day(day)}, the parcel's "
            f"center {'lies' if sure else 'may lie'} {where}"]
    leases = [t for t in ls if sort(t[1]) not in NOT_LEASES]
    now = [(a, rings) for rank, a, rings in leases if rank[0]]
    past = [(a, rings) for rank, a, rings in leases if not rank[0]]
    states = [sort(a) == "state land" and "07" in lands(a) for a, _rings in now]
    agreed = [_holds(a, day) for rank, a, _rings in ls if rank[0] and sort(a) == "agreement"][:1]
    gone = f", and {len(past)} more that no longer {'holds' if len(past) == 1 else 'hold'} it" if past else ""
    if now:
        shares = all(x["SHARE"] and not SOME & set(lands(x)) for x, _rings in now)
        parts = [_hold(*t) for t in now]
        best = [i for i, x in enumerate(parts) if max(parts) - x <= .02]
        a, rings = now[best[0]]
        terms_ = f" ({_terms_now(a, rings, day, where)})" if _terms_now(a, rings, day, where) else ""
        if len(now) == 1:
            ahead = (date(a.get("EFFECTIVE_DATE")) or day) > day
            said = ("an undivided share " if shares else "") + ("leased" if ahead else "leased now")
            text.append(said + (f", {BY_STATE}" if states[0] else "") + terms_ + gone)
        else:
            wells = sum(x.get("LEASE_STATUS") in ("Producing", "Unitized", "Held by Production") for x, _rings in now)
            said = f"under {len(now)} leases{' of undivided shares' if shares else ''} now, "
            said += f"{_counted(wells, len(now))} filed as producing or in a unit"
            text.append(said + (f" and {_counted(sum(states), len(now))} {BY_STATE}" if any(states) else "") + gone)
            said = "the newest" if len(best) == len(now) else "the one that holds the most"
            said = said if len(best) in (1, len(now)) else f"the newest of the {len(best)} that hold the most"
            text.append(said + (", which the State made" if states[best[0]] and not all(states) else "") + terms_)
    elif past:
        _rank, a, rings = max((t for t in leases if not t[0][0]), key=lambda t: _over(t, read))
        began, status, ended = date(a.get("EFFECTIVE_DATE")), a.get("LEASE_STATUS"), date(a.get("LEASE_STATUS_DATE"))
        when = f"of {_day(began)}" if began else ""
        said = "the one lease drawn there" if len(past) == 1 else f"the last of the {len(past)} leases drawn there"
        more = [x for x in ((f"the one {when}" if len(past) > 1 else when) if when else "", _narrow(a, rings)) if x]
        said += "".join(f", {x}" for x in more) + ("," if more else "")
        how = f"is filed as {status.lower()}" if status in OVER else "no longer covers it"
        if status in OVER and ended and (not began or ended >= began):
            how += f" on {_day(ended)}"
        text.append(("no lease drawn there now" if agreed or where in OPEN | {MIXED} else "not leased now")
                    + f": {said} {how}")
    else:
        text.append("no lease drawn there")
    if agreed:
        text.append(f"{'' if now else 'but '}an agreement that gives the State a share of production is in force there"
                    + "".join(f" ({x})" for x in agreed if x))
    if any(rank[0] and sort(a) == "unleased share" for rank, a, _rings in ls):
        text.append("an undivided share there is filed as unleased")
    if all(c in SURFACE for c in types):
        text.append(f"the land is filed as {' and '.join(SURFACE[c] for c in types)}, whose surface is the State's too "
                    "by that office's legend, unless sold since")
    if where == WHERE["07"]:
        text.append(("otherwise " if states and all(states) else "") + AGENT)
    return ["; ".join(text) + f" — {NOT_TITLE}"]


def first_day(end: _dt.date) -> _dt.date:
    """The day five years before; of a February 29 the 28th."""
    try:
        return end.replace(year=end.year - YEARS)
    except ValueError:
        return _dt.date(end.year - YEARS, 2, 28)


def terms(lat: float, lon: float, drawn: list[tuple[int, dict]], read: str) -> list[str]:
    """The state_lease_terms row."""
    end = _dt.date.fromisoformat(read)
    first = first_day(end)
    south, west, north, east = qa.box(lat, lon, MILES)
    near: dict[str, tuple[float, dict]] = {}
    for _layer, f in drawn:
        a, rings = f["attributes"], (f.get("geometry") or {}).get("rings") or []
        d = date(a["EFFECTIVE_DATE"])
        if not d or not first <= d <= end or sort(a) not in {k for k, *_w in PARTS}:
            continue
        xs, ys = [p[0] for r in rings for p in r], [p[1] for r in rings for p in r]
        if not xs or max(xs) < west or min(xs) > east or max(ys) < south or min(ys) > north or not told(a, rings):
            continue
        far = away(lat, lon, rings)
        if far <= MILES * qa.MILE and far < near.get(a["LEASE_NUMBER"], (math.inf,))[0]:
            near[a["LEASE_NUMBER"]] = (far, a)
    if not near:
        return []
    ls = [a for _f, a in near.values()]
    parts = []
    for k, one, many in PARTS:
        some = [a for a in ls if ("the State's own" if sort(a) == "state land" and "07" in lands(a) else sort(a)) == k]
        if some:
            both = "; ".join(x for x in (_shares(some), _paid(some)) if x)
            parts.append(f"{len(some)} {one if len(some) == 1 else many}" + (f" ({both})" if both else ""))
    newest = max(d for d in (date(a["EFFECTIVE_DATE"]) for a in ls) if d)
    far, a = min(((f, a) for f, a in near.values() if date(a["EFFECTIVE_DATE"]) == newest),
                 key=lambda t: (t[0], -(num(t[1].get("ORIGINAL_NET_ACRES")) or num(t[1].get("CURRENT_NET_ACRES"))),
                                [-ord(c) for c in t[1]["LEASE_NUMBER"]]))
    miles = far / qa.MILE
    last = [_day(newest), "over the parcel's center" if not far else "under 0.1 mi off" if miles < .05
            else f"{miles:.1f} mi off"] + ([_shares([a]), _paid([a])] if len(ls) > 1 else [])
    m = re.match(r"(\d+) years?, (\d+) months?, 0 days?$", str(a.get("PRIMARY_TERM_YEAR") or "").strip())
    n = 12 * int(m[1]) + int(m[2]) if m else 0
    if n:
        k, unit = (n // 12, "year") if n % 12 == 0 else (n, "month")
        last.append(f"for {k} {unit}{'' if k == 1 else 's'}")
    return [f"Oil and gas leases the State made within {MILES} mi in the {YEARS} years to {_day(end)}, on the General "
            f"Land Office's map: {'; '.join(parts)}; the {'newest' if len(ls) > 1 else 'lease'} of "
            f"{', '.join(x for x in last if x)} — {NOT_YOURS}"]


def at_the_bid(drawn: list[tuple[int, dict]], tracts: list[dict]) -> collections.Counter:
    """The State's leases sold by sealed bid beside the tracts of its sales: how many are told at the bid of a tract of
    that sale, county and acreage, at another figure or at none, and how many have no such tract."""
    out: collections.Counter = collections.Counter()
    seen: set[str] = set()
    sales = sorted({_dt.date.fromisoformat(t["sale"]) for t in tracts})
    for _layer, f in drawn:
        a, d = f["attributes"], date(f["attributes"].get("EFFECTIVE_DATE"))
        last = max((s for s in sales if d and 0 <= (d - s).days <= 75), default=None)
        if (last is None or sort(a) not in SOLD or a.get("LEASE_NUMBER") in seen
                or not told(a, (f.get("geometry") or {}).get("rings") or [])):
            continue
        seen.add(a["LEASE_NUMBER"])
        on, paid = paid_on(a), an_acre(a)
        bids = [t["usd_per_acre"] for t in tracts if t["sale"] == last.isoformat() and t["acres"] and on
                and counties(a) & set(t["counties"]) and abs(t["acres"] - on) <= max(.011, .002 * on)]
        out["no tract of its county and acreage" if not bids else "no bonus told" if paid is None else "at the bid"
            if any(abs(paid / b - 1) <= .01 for b in bids) else "at another figure"] += 1
    return out


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--self-test"]:
        return 1 if self_test() else 0
    golden, out_path = argv[1], argv[2]
    drawn, read, sha = held(argv[3] if len(argv) > 3 else RAW)
    print(f"{len(drawn):,} drawings held, read {read}, of "
          f"{len({f['attributes']['LEASE_NUMBER'] for _l, f in drawn} - {None}):,} leases")
    meta = qa.store_meta(STORE) or {}
    recorded = [{"sha256": meta["sha256"]}] if meta.get("sha256") else []
    print("they are " + qa.same_documents([{"sha256": sha}], recorded, meta.get("retrieved"))[1])
    drawn = cleaned(drawn)
    with open(BIDS, encoding="utf-8") as fh:
        found = at_the_bid(drawn, json.load(fh)["tracts"])
    print(f"of {sum(found.values())} leases sold at the sales tabulated: "
          + ", ".join(f"{n} {k}" for k, n in found.most_common()))
    results = []
    for name, p in qa.parcels(golden).items():
        lat, lon = p["record"].get("location.lat"), p["record"].get("location.lon")
        for row, f in (("state_minerals", minerals), ("state_lease_terms", terms)):
            got = f(lat, lon, drawn, read)
            results.append(qa.compare(name, row, p["lines"].get(row), got, silent=not got))
    return qa.report(results, out_path)


# ---------------------------------------------------------------- the self-test, on drawings written here

def _square(x: float, y: float, half: float) -> list:
    w, s, e, n = x - half, y - half, x + half, y + half
    return [[w, s], [w, n], [e, n], [e, s], [w, s]]


def _lease(number: str, x: float, y: float, rings: list | None = None, /, **more) -> dict:
    a = {"LEASE_NUMBER": number, "LEASE_STATUS": "Producing", "EFFECTIVE_DATE": "6/3/2024", "BONUS_AMOUNT": "32000",
         "BONUS_AMOUNT_PER_ACRE": "0", "ORIGINAL_NET_ACRES": "320", "LEASE_ROYALTY_OIL": "0.125", "LEASE_TYPE": "RAL",
         "LAND_TYPE": "07", "ALL_DEPTHS": "Allow All Depths", "PRIMARY_TERM_YEAR": "3 years, 0 months, 0 days"}
    return {"attributes": {**a, **more}, "geometry": {"rings": rings or [_square(x, y, .01)]}}


def self_test(quiet: bool = False) -> int:
    """The outlines, the terms and the two rows' phrases on drawings written here; 0 where all hold, a check that
    raises counting as one that fails."""
    fails: list[str] = []

    def ok(cond: bool, what: str, got: object = None) -> None:
        if not cond:
            fails.append(what + ("" if got is None else f" (got {got!r})"))
        elif not quiet:
            print("  ok:", what)

    try:
        _self_checks(ok)
    except Exception as e:                                                 # noqa: BLE001
        fails.append(f"a check raised {type(e).__name__}: {e}")
    if not quiet:
        print(f"{'all' if not fails else len(fails)} of the self-test's checks "
              f"{'hold' if not fails else 'fail: ' + '; '.join(fails)}")
    return len(fails)


def _self_checks(ok: Callable[..., None]) -> None:
    ring = [_square(-103.5, 31.4, .02), _square(-103.5, 31.4, .01)[::-1]]
    got = [turns(x, 31.4, ring) for x in (-103.5, -103.485, -103.47)]
    ok(got == [False, True, False], "a point in a hole or outside an outline is not in it", got)
    got = [round(away(31.4, x, ring)) for x in (-103.5, -103.485, -103.45)]
    ok(got == [951, 0, 2853], "how far off a drawing is goes to its nearest side, and is nought within it", got)
    a = _lease("A", 0, 0)["attributes"]
    got = [an_acre({**a, **q}) for q in (
        {}, {"BONUS_AMOUNT_PER_ACRE": "100"}, {"BONUS_AMOUNT_PER_ACRE": "185"}, {"BONUS_AMOUNT_PER_ACRE": "150"},
        {"BONUS_AMOUNT": "10"}, {"LEASE_ROYALTY_OIL": "0.25"}, {"LEASE_TYPE": "Upland Fee"},
        {"LEASE_TYPE": "Upland Fee", "BONUS_AMOUNT_PER_ACRE": "900"},
        {"LEASE_TYPE": "HROW", "BONUS_AMOUNT_PER_ACRE": "9"},
        {"ORIGINAL_NET_ACRES": "0", "ORIGINAL_GROSS_ACRES": "320", "CURRENT_NET_ACRES": "3"},
        {"ORIGINAL_GROSS_ACRES": "160"})]
    ok(got == [200, 200, 185, None, None, None, 100, 100, None, None, 400], "the State's half of a bonus is made "
       "whole, over the acres it was paid on; of two figures that disagree the total holds at a sale and none "
       "elsewhere, and none is told where nothing says whether the total is the half", got)
    got = [an_acre({**a, "ORIGINAL_GROSS_ACRES": "641.41", "ORIGINAL_NET_ACRES": "120", "BONUS_AMOUNT": t, **q})
           for t, q in (("11224.68", {}), ("11224.68", {"BONUS_AMOUNT_PER_ACRE": "187.08"}), ("12000", {}),
                        ("64141", {}), ("64100", {}), ("11224.68", {"ORIGINAL_NET_ACRES": "641"}))]
    ok(got == [None, 187.08, 200, None, 1068.33, 35.02], "a total that goes by half dollars into the gross acres and "
       "not into the fewer net tells no bonus, but a round hundred does, and one with its figure an acre", got)
    q = dict(zip(("ORIGINAL_GROSS_ACRES", "ORIGINAL_NET_ACRES", "CURRENT_GROSS_ACRES", "CURRENT_NET_ACRES",
                  "UNDIVIDED_INTEREST", "LAND_TYPE"), [""] * 5 + ["07"]))
    got = [tuple(hold({**q, **dict(zip(q, x))}, over).values()) for over, *x in (
        (640, "640", "320"), (322, "640", "320"), (640, "640", "640", "640", "360", "YES"),
        (640, "640", "640", "640", "360", "No"), (129, "2723", "964", "923", "135"),
        (311, "960", "640", "320", "320", "Yes"), (640, "640", "640", "640", "40", "", "14"),
        (145, "71.62", "", "", "155.5"), (640, "640", "", "", "160", "Yes"), (640, "640", "640", "320", "320"),
        (40, "160", "", "", "36", "Yes"), (40, "160", "", "", "35", "Yes"), (40, "160", "", "", "4", ""),
        (17, "21", "14", "", "", "Yes"))]
    ok(got == [((320, 640), 0), (None, 320), ((360, 640), 0), (None, 360), ((135, 923), 923), (None, 320), (None, 0),
               (None, 155.5), ((160, 640), 0), (None, 320), (None, 36), ((35, 40), 40), (None, 4), ((14, 21), 0)],
       "a share is told by the acres of now, one drawn over its net acres alone holds them all, and one that is no "
       "share has given up the rest", got)
    got = [royalty({**a, "LEASE_ROYALTY_OIL": x, "LEASE_TYPE": t}) for x, t in (
        ("0.125", "RAL"), ("0.25", "RAL"), ("0.125", "Upland Fee"), ("0.9375", "RAL"), ("0.03", "RAL"),
        ("0.124", "HROW"), ("0.125", "HROW"))]
    ok(got == [.25, .25, .125, None, None, None, .125], "the State's half of a royalty is made whole, and none under a "
       "road is less than an eighth", got)
    got = [halved({**a, "LEASE_ROYALTY_OIL": x, "EFFECTIVE_DATE": d}) for x, d in (
        ("0.125", "6/3/2024"), ("0.25", "6/3/2024"), ("0.125", "6/3/1978"), ("0.125", "6/3/1979"),
        ("0.0625", "6/3/1969"))]
    ok(got == [True, None, None, True, True], "nothing says whether an eighth of before 1979 is the half", got)
    got = [sort({"LEASE_TYPE": t, "LAND_TYPE": c}) for t, c in (
        ("HROW  56 [State]", "56"), ("32.206 56 (State Unleased HROW PSA)", "56"), ("", "65"), ("", "08"),
        ("River Fee", "01"), ("", "07 ; 08"), ("RAL Unleased Undivided Interest", "07"), ("Upland Fee", "07"),
        ("Bay Fee", "05"), ("Communtized Lease", "08"), ("52.190 [owner]", "07"), ("", "50"), ("TDCJ", "50"),
        ("Court Judgment", "13"), ("Upland Part Minerals", "14"), ("MPAA", "04"), ("?", "15"),
        ("Free Royalty", "07"), ("Free Royalty", "07 ; 08"))]
    ok(got == ["road", "unleased", "road", "free royalty", "river", "relinquishment act", "unleased share",
               "state land", "sea", "free royalty", "state land", "agency", "agency", "judgment", "state land",
               "agreement", "other", "relinquishment act", "free royalty"],
       "a lease's kind is read from its type, or from its land where it gives none", got)
    drawn = [(1, _lease("A", 0, 0, ring)),
             (1, _lease("B", -103.4, 31.4, LEASE_TYPE="HROW  56 [State]", LAND_TYPE="56", LEASE_ROYALTY_OIL="0.225",
                        BONUS_AMOUNT="160000", EFFECTIVE_DATE="1/28/2025")),
             (11, _lease("A", -103.5, 31.4)), (11, _lease("C", 0, 0, ring, EFFECTIVE_DATE="6/3/1990"))]
    got = minerals(31.415, -103.5, drawn, "2026-12-26")
    ok(got == ["By the General Land Office's map of the State's oil and gas leases, read December 26, 2026, the "
               "parcel's center lies on Relinquishment Act land, whose oil and gas are the State's; leased now (dated "
               "June 3, 2024, producing, 12.5 percent royalty to the State and as much to the surface owner, a bonus "
               "of $200 an acre in all), and 1 more that no longer holds it; the surface owner leases them as the "
               "State's agent for half of the bonus, rental and royalty, and shares equally with it what a lessee pays "
               "beyond the lease form's own terms, as for surface damages or a pipeline easement; an agreement for pay "
               "over the minerals' development, made apart from the lease, could void it and forfeit that agency — "
               "the General Land Office's drawing, which it says does not establish boundaries between private and "
               "public land: not a title opinion"],
       "the first row", got)
    got = [minerals(31.4, -103.1, [(1, _lease("D", -103.1, 31.4, LEASE_STATUS="Active", **q))], "2026-12-26")[0]
           for q in ({"EFFECTIVE_DATE": "2/1/2027"}, {"PRIMARY_TERM_END_DATE": "6/3/2027"},
                     {"PRIMARY_TERM_END_DATE": "6/3/2025"}, {"PRIMARY_TERM_END_DATE": "6/3/2024"},
                     {"LEASE_TYPE": "52.190 [owner]"}, {"LAND_TYPE": "18", "ORIGINAL_GROSS_ACRES": "1280"},
                     {"LAND_TYPE": "04"}, {"LAND_TYPE": "04 ; 15"}, {"LAND_TYPE": "50", "LEASE_TYPE": "TDCJ"},
                     {"LAND_TYPE": "13", "LEASE_TYPE": "Court", "LEASE_ROYALTY_OIL": ".001"},
                     {"CURRENT_GROSS_ACRES": "160", "ORIGINAL_GROSS_ACRES": "320"},
                     {"ORIGINAL_GROSS_ACRES": "640"})]
    text = [x.split(" — ")[0].split("; ")[1].split(" (")[1] for x in got[8:]]
    ok(text == ["dated June 3, 2024, 12.5 percent royalty to the State, a bonus of $100 an acre in all)",
                "dated June 3, 2024, 0.1 percent royalty to the State, a bonus of $100 an acre in all)",
                "dated June 3, 2024, now holding 160 of the 1,042 acres drawn, 12.5 percent royalty to the State and "
                "as much to the surface owner, a bonus of $200 an acre in all)",
                "dated June 3, 2024, an undivided 320 of 640 acres, for 640 of the 1,042 acres drawn, 12.5 percent "
                "royalty to the State and as much to the surface owner, a bonus of $200 an acre in all)"]
       and "land filed as Texas Department of Criminal Justice Lands, whose oil and gas, or a part" in got[8]
       and "where a court's judgment gave the State the oil and gas, or a part of them; leased" in got[9],
       "an agency's land, a judgment's small royalty, the acres left of a lease and an undivided share are told", got)
    got = got[:8]
    ok([x.split("; ")[1].split(", 12.5 percent")[0] for x in got] == [
        "leased (to begin February 1, 2027", "leased now (dated June 3, 2024, its primary term to June 3, 2027",
        "leased now (dated June 3, 2024, its primary term over since June 3, 2025 and not filed as producing",
        "leased now (dated June 3, 2024", "leased now, made by the State itself and filed with no part for the surface "
        "owner (dated June 3, 2024", "leased now (dated June 3, 2024, an undivided 320 of 1,280 acres"]
       + ["leased now (dated June 3, 2024"] * 2
       and "; otherwise the surface owner leases them" in got[4] and "the State owns a part, which it" in got[5]
       and [x.count("whose surface is the State's too by that office's legend, unless sold since") for x in got]
       == [0] * 5 + [1, 1, 0],
       "a lease yet to begin, in its primary term, past it, or made by the State itself says so", got)
    got = [round(acres(r)) for r in (ring[:1], ring)]
    ok(got == [4169, 3127], "an outline's acres are taken on the ellipsoid, a hole's taken away", got)
    got = [minerals(31.415, -103.5, [(1, _lease("E", 0, 0, ring, ORIGINAL_GROSS_ACRES=n))], "2026-12-26")
           for n in ("0.7748", "2000", "2500")]
    ok([x[0].split("June 3, 2024, ")[1].split(", producing")[0] for x in got if x] == [
        "for 0.775 of the 3,127 acres drawn", "an undivided 320 of 2,000 acres, for 2,000 of the 3,127 acres drawn",
        "an undivided 320 of 2,500 acres"] and ["may lie" in x[0] for x in got] == [True, True, False],
       "a lease of a small part of the land drawn for it says so, and does not tell whose the minerals are", got)
    got = [f(31.4, -103.5, [(1, _lease("F", -103.5, 31.4, COUNTY=c))], "2026-12-26")
           for f in (minerals, terms) for c in ("Webb", "Webb ; Reeves")]
    ok([bool(x) for x in got] == [False, True] * 2, "a lease drawn far outside of every county it is filed in is "
       "left out", got)
    got = [deep({"ALL_DEPTHS": t, "DEPTH_FROM": x, "DEPTH_TO": y}) for t, x, y in (
        ("Specified Depths", "0.000000", "9000.000000"), ("Specified Depths", "8000", "9000"),
        ("Specified Depths", "8000 ; 1", "9000 ; 2"), ("Specified Depths", None, "9000"),
        ("Specified Depths", "9000", "100"), ("Specified Depths", "0", "100"),
        ("All Depths Save and Except", "0", "9000"), ("Allow All Depths ; Specified Depths", "0", "9000"))]
    ok(got == ["only the depths down to 9,000 ft", "only the depths from 8,000 to 9,000 ft"]
       + ["only some depths"] * 5 + [""],
       "the depths a lease covers are told, those left out are not taken for them", got)
    now = [(1, _lease("K", -103.5, 31.4, EFFECTIVE_DATE="6/3/2020", ORIGINAL_GROSS_ACRES="1042.3",
                      ORIGINAL_NET_ACRES="700")),
           (1, _lease("L", -103.5, 31.4, EFFECTIVE_DATE="6/3/2021", ORIGINAL_GROSS_ACRES="1042.3",
                      ORIGINAL_NET_ACRES="100", LEASE_STATUS="Active")),
           (1, _lease("N", -103.5, 31.4, LEASE_TYPE="52.190 [owner]", ORIGINAL_GROSS_ACRES="1042.3",
                      ORIGINAL_NET_ACRES="100")),
           (11, _lease("O", -103.5, 31.4, EFFECTIVE_DATE="6/3/2004", LEASE_STATUS="Expired",
                       LEASE_STATUS_DATE="6/3/2009")),
           (11, _lease("P", -103.5, 31.4, EFFECTIVE_DATE="6/3/2001", LEASE_STATUS="Terminated",
                       LEASE_STATUS_DATE="7/4/2016"))]
    agreed = (1, _lease("Q", -103.5, 31.4, LEASE_TYPE="MPAA", LEASE_STATUS="Producing"))
    got = [minerals(31.4, -103.5, x, "2026-12-26")[0].split("the State's; ")[1].split("; the surface owner")[0]
           for x in (now, now[:1] + now[2:3], now[1:3], now[3:], [*now[3:], agreed], [*now[1:2], agreed])]
    half = "12.5 percent royalty to the State and as much to the surface owner"
    ok(got == [
        "under 3 leases of undivided shares now, 2 of them filed as producing or in a unit and 1 of them made by the "
        "State itself and filed with no part for the surface owner, and 2 more that no longer hold it; the one that "
        f"holds the most (dated June 3, 2020, an undivided 700 of 1,042 acres, producing, {half}, a bonus of $91 an "
        "acre in all)",
        "under 2 leases of undivided shares now, both filed as producing or in a unit and 1 of them made by the State "
        "itself and filed with no part for the surface owner; the one that holds the most (dated June 3, 2020, an "
        f"undivided 700 of 1,042 acres, producing, {half}, a bonus of $91 an acre in all)",
        "under 2 leases of undivided shares now, 1 of them filed as producing or in a unit and 1 of them made by the "
        "State itself and filed with no part for the surface owner; the newest, which the State made (dated June 3, "
        "2024, an undivided 100 of 1,042 acres, producing, 12.5 percent royalty to the State, a bonus of $320 an acre "
        "in all)",
        "not leased now: the last of the 2 leases drawn there, the one of June 3, 2001, is filed as terminated on July "
        "4, 2016",
        "no lease drawn there now: the last of the 2 leases drawn there, the one of June 3, 2001, is filed as "
        "terminated on July 4, 2016; but an agreement that gives the State a share of production is in force there "
        "(producing)",
        "an undivided share leased now (dated June 3, 2021, an undivided 100 of 1,042 acres, "
        f"{half}, a bonus of $640 an acre in all); an agreement that gives the State a share of production is in force "
        "there (producing)"],
       "of several leases the one that holds the most is told and how many produce, of those that ended the last to "
       "end, and an agreement in force", got)
    made = [(1, _lease(n, -103.5, 31.4, LEASE_TYPE=t, LAND_TYPE=c, LEASE_ROYALTY_OIL=r)) for n, t, c, r in (
        ("R", "HROW", "56", ".25"), ("S", "River Fee", "01", ".25"), ("T", "Upland Fee", "15", ".25"),
        ("U", "RAL", "07", ".25"), ("V", "RAL", "07", ".125"))]
    got = [[(sort(f["attributes"]), halved(f["attributes"])) for _n, f in cleaned(x)[-2:]] for x in (made, made[1:])]
    ok(got == [[("state land", False), ("relinquishment act", True)],
               [("relinquishment act", None), ("relinquishment act", True)]],
       "a lease filed whole on a day the State made three of its own is one of them", got)
    got = minerals(31.4, -103.5, drawn, "2026-12-26")
    ok(bool(got) and "; not leased now: the one lease drawn there, of June 3, 2024, no longer covers it; the surface "
       in got[0], "a part given up is no longer covered", got)
    old = (11, _lease("X", -103.5, 31.4, EFFECTIVE_DATE="6/3/2010", LEASE_STATUS="Expired",
                      LEASE_STATUS_DATE="7/4/2016"))
    got = [minerals(31.4, -103.5, [old, (11, _lease("Y", -103.5, 31.4, EFFECTIVE_DATE="6/3/2015",
                                                    PRIMARY_TERM_END_DATE=x))], read)[0].split("there, ")[1][:24]
           for x, read in (("6/3/2018", "2026-12-26"), ("6/3/2016", "2026-12-26"), ("6/3/2018", "2016-07-01"))]
    ok(got == ["the one of June 3, 2015,", "the one of June 3, 2010,", "the one of June 3, 2010,"], "one that gave the "
       "tract up and runs on elsewhere held it for its primary term, or to the day read", got)
    strip = [(1, _lease(n, -103.5, 31.4, LEASE_TYPE=t, EFFECTIVE_DATE="6/3/2025")) for n, t in (
        ("Z", "RAL HROW"), ("ZZ", "32.207 56 [State Unleased HROW]"))]
    got = [minerals(31.4, -103.5, x, "2026-12-26") for x in (strip, [*strip, (1, _lease("A", -103.5, 31.4))])]
    ok(got[0] == [] and "; leased now (dated June 3, 2024, producing" in got[1][0], "a road's strip on land of another "
       "type tells nothing of that land", got)
    got = terms(31.4, -103.45, drawn, "2026-12-26")
    ok(got == ["Oil and gas leases the State made within 10 mi in the 5 years to December 26, 2026, on the General "
               "Land Office's map: 1 under a road, by law on terms no less than the best lease's on the land beside "
               "it, where that is leased (royalty 22.5 percent; bonus $500 an acre); 1 on Relinquishment Act land, the "
               "State's half and the surface owner's together (royalty 25 percent; bonus $200 an acre); the newest of "
               "January 28, 2025, 2.4 mi off, royalty 22.5 percent, bonus $500 an acre, for 3 years — what these "
               "leases drew, not what this parcel's minerals would"],
       "the second row, a lease drawn twice told once", got)
    got = [bool(terms(31.4, x, [(1, _lease("G", -103.5, 31.4, EFFECTIVE_DATE=d))], "2026-12-26")) for x, d in (
        (-103.67, "6/3/2024"), (-103.69, "6/3/2024"), (-103.5, "12/26/2021"), (-103.5, "12/25/2021"),
        (-103.5, "12/27/2026"))]
    ok(got == [True, False, True, False, False] and first_day(_dt.date(2028, 2, 29)) == _dt.date(2023, 2, 28),
       "the second row's ten miles and five years", got)
    ok(terms(31.4, -103.45, drawn, "2035-01-01") == [] and minerals(33.0, -100.0, drawn, "2026-12-26") == [],
       "no lease of the last five years or none over the point is silence")
    sale = {"LEASE_TYPE": "Upland Fee", "LAND_TYPE": "15", "EFFECTIVE_DATE": "10/20/2026", "COUNTY": "Reeves",
            "LEASE_ROYALTY_OIL": "0.25", "BONUS_AMOUNT": "1024000", "ORIGINAL_NET_ACRES": "1042.2"}
    sold = [(1, _lease("H", -103.5, 31.4, **sale)),
            (1, _lease("I", -103.4, 31.4, [_square(-103.4, 31.4, .005)], **sale)),
            (1, _lease("J", -103.3, 31.4, **{**sale, "BONUS_AMOUNT_PER_ACRE": "5"}))]
    tract = {"sale": "2026-10-20", "counties": ["Reeves"], "acres": 1042.2, "usd_per_acre": 982.54}
    got = [copies(sold), dict(at_the_bid(cleaned(sold), [tract])),
           dict(at_the_bid(sold, [{**tract, "usd_per_acre": 5}]))]
    ok(got == [{"I"}, {"at the bid": 2, "no tract of its county and acreage": 1}, {"at another figure": 3}],
       "a lease that carries the figures of another of its sale tells none, and the sales hold the others", got)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

"""The State's own oil and gas leases at a parcel and near it — the `state_minerals` and `state_lease_terms` site
lines, at render time.

    data/oil/glo_state_leases.json.gz (build_glo_state_leases.py): the land the General Land Office (GLO) draws under
    its oil and gas leases, now and before, with each lease's dates, royalty and bonus, and the outlines of the
    drawings on land whose minerals the State owns or keeps a share in and of the leases of the last ten years

A lease that gave up a part of its land is drawn twice, the part it holds and the part it gave up, so leases are counted
by number, each once. What the map draws beside them is no lease and is not counted as one: a share of the minerals, a
road or a riverbed filed as unleased, and an agreement that gives the State a share of production.

state_minerals speaks where the parcel's center lies in an outline: that the State owns the oil and gas there
(Relinquishment Act land, which the surface owner leases as the State's agent; or land the State leases itself), may own
a part of them only (its agencies' land, land a court's judgment gave it) or keeps a royalty in them, by the land type
filed with the lease and the GLO's legend to it (gisweb.glo.texas.gov/webpage/GISWebLegend.pdf); whether they are leased
now and on what terms, and how many leases no longer hold it; and whether by that type the surface is the State's too,
unless sold since. The agent's half and the payments it shares are the GLO's words (Guidelines for Leasing
Relinquishment Act Lands, revised 5/13/2025): "The State surrenders to the surface owner one-half (½) of any bonus,
rental, and royalty as compensation for acting as its agent, and in lieu of surface damages"; "Any payment of surface
damages or monetary terms other than those authorized in the RAL Lease Form (including pipeline easements) must be
shared equally with the State"; and of an agreement for pay "relating to the mineral development" of the land made apart
from the lease, that it "could render the lease invalid and subject the surface owner's agency rights to forfeiture".
The State leases such land itself where the surface owner's agency is forfeited, where no owner is found, or where the
lessee is the surface owner, and then the surface owner has no part in what the lease pays (Natural Resources Code,
Secs. 52.175, 52.186 and 52.190). A lease filed for far fewer acres than are drawn may not hold the parcel, nor tell
whose its minerals are, and the line says so. A road's strip, leased or filed as unleased, and a riverbed's so filed are
passed over there, whatever land type they are filed with: they are 20 to 370 feet wide.
  Several leases may hold the parcel at once, as owners of undivided shares lease each their own. The line tells how
many, how many of them are filed as producing, and the terms of the one that holds the most of the oil and gas there, by
its acres; the newest of those that hold as much. Of leases that no longer hold it, it tells the last to end: a lease
that runs on elsewhere is taken to have held it to the end of its primary term, for the State's lease form takes no land
back before two years after that.

state_lease_terms speaks where the State leased land within 10 miles in the five years to the day the map was read: how
many leases, by kind, with the royalty and the bonus an acre of each kind, and the newest one's terms. How far off a
lease lies is measured to the nearest of the land drawn for it. The window ends with the reading, not today, so that a
map not read for a year does not lose a year of leases unseen, and the line gives the day. The leases under roads tell
the most: by law one takes a royalty and bonus no less than the best of the leases on the land beside it, where that is
leased (Natural Resources Code, Sec. 32.201; on this map the royalty bears it out on 19 of 22 and the bonus on 12 of 21,
the builder's header), and no other public record here gives what a private lease paid. Both figures are the whole ones:
on Relinquishment Act land the State's half and the surface owner's together, or the whole of a lease the State made
itself, which is told apart.

WHAT THEY ARE NOT. The GLO's own drawing, which it says does not establish a boundary between private and public land:
not a title opinion, and what one lease paid is not what another would. Silence on the first is no sign that the State
owns nothing there. Only land under a lease the GLO keeps is drawn, and it keeps few that ended before 2000 (206 of the
8,234 past leases with a day of ending filed, on 2026-12-26); University Lands, which the University leases itself, are
not on the map; and a private owner's lease on land the State keeps a royalty in reaches it late: the middle one of
those made since 2010 is numbered beside leases of two years later. No name is in the store.
"""
from __future__ import annotations

import datetime as _dt
import functools
import math
import os
import statistics
from typing import Any

import packedrows
import pointgrid

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
PATH = os.path.join(ROOT, "data", "oil", "glo_state_leases.json.gz")
MILES, YEARS = 10, 5
LEAST = 0.0624                   # a royalty under a sixteenth is the State's part of a whole unit's production
WIDE = 1.5                       # drawn over so many times the acres it is filed for, a lease may not hold them all
TIE = 0.02                       # parts of the oil and gas so near each other are as much
KINDS = (("road", "under a road, by law on terms no less than the best lease's on the land beside it, where that is "
                  "leased",
          "under roads, by law on terms no less than the best lease's on the land beside each, where that is leased"),
         ("relinquishment act", *["on Relinquishment Act land, the State's half and the surface owner's together"] * 2),
         ("made by the State", *["on Relinquishment Act land, made by the State itself"] * 2),
         ("state land", *["on land whose minerals the State leases itself"] * 2),
         ("agency", "on a State agency's land", "on State agencies' land"),
         ("river", "under a river", "under rivers"))
TERMS_NOT = "what these leases drew, not what this parcel's minerals would"
MAP_NOT = ("the General Land Office's drawing, which it says does not establish boundaries between private and public "
           "land: not a title opinion")


def _began(end: str, years: int = YEARS) -> str:
    """The day so many years before: the 28th for a 29 February that year does not have."""
    d = _dt.date.fromisoformat(end)
    return d.replace(year=d.year - years, day=28 if (d.month, d.day) == (2, 29) else d.day).isoformat()


@functools.lru_cache(maxsize=1)
def _load() -> tuple:
    """(the store, its drawings packed, or {} without it; the drawings of the leases of KINDS made in the YEARS to the
    day the map was read, without their outlines; the sides of those outlines)."""
    dated: list[str | None] = []
    kinds = {k for k, *_w in KINDS}
    d = {} if not os.path.exists(PATH) else packedrows.load(
        PATH, "leases", fields="meta/fields", corners=packedrows.ringed,
        each=lambda rs: dated.extend(r["dated"] if r["kind"] in kinds and r["rings"] else None for r in rs))
    last = (d.get("meta") or {}).get("retrieved")
    first = _began(last) if last else ""
    recent = [dict(d["leases"][i]) for i, x in enumerate(dated) if x is not None and last and first <= x <= last]
    return d, recent, _sides([r.pop("rings") for r in recent])


def _sides(drawings: list) -> tuple:
    """(the start and the end of every side of the drawings' outlines, as four arrays of degrees; the number of the
    first side of each drawing)."""
    import numpy as np
    a, b, first, n = [], [], [], 0
    for rings in drawings:
        first.append(n)
        for r in rings:
            p = np.asarray(r, dtype=float)
            a.append(p)
            b.append(np.roll(p, -1, axis=0))
            n += len(p)
    p, q = (np.concatenate(x) if x else np.zeros((0, 2)) for x in (a, b))
    return p[:, 0], p[:, 1], q[:, 0], q[:, 1], np.asarray(first, dtype=int)


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0].get("meta") or {}


def _point(lat, lon) -> tuple[float, float] | None:
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    return (la, lo) if math.isfinite(la) and math.isfinite(lo) else None


def _is_lease(r: dict) -> bool:
    return r["kind"] not in ("unleased share", "unleased", "agreement")


def _now(r: dict) -> bool:
    """Whether the land drawn is under it now: drawn so, and not filed as ended."""
    return bool(r["active"]) and r["status"] not in _ENDED


def _new(r: dict) -> tuple:
    """What orders leases by their newness."""
    return r["dated"] or "", r["net_acres"] or 0, r["number"]


def _in(lon: float, lat: float, rings) -> bool:
    """Whether the rings hold the point: an even number of them about it is a hole."""
    inside = False
    for r in rings or ():
        x2, y2 = r[-1]
        for x1, y1 in r:
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                inside = not inside
            x2, y2 = x1, y1
    return inside


def at(lat, lon) -> list[dict]:
    """What is drawn over the point on land whose minerals the State owns or keeps a share in, each number once: what
    holds it now first, the newest first within each (of one day's leases, as owners of undivided shares make them, the
    one of the most net acres). A road's strip, leased or not, and a riverbed's filed as unleased are passed over,
    whatever land type they are filed with."""
    p = _point(lat, lon)
    rows = _load()[0].get("leases")
    if p is None or not rows:
        return []
    la, lo = p
    got = [r for r in (rows[i] for i in packedrows.touching(rows, lo, la, lo, la))
           if r["kind"] not in ("road", "unleased") and any(x in _LAND for x in r["land"]) and _in(lo, la, r["rings"])]
    out: dict = {}
    for r in sorted(got, key=lambda r: (_now(r), *_new(r)), reverse=True):
        out.setdefault(r["number"], r)
    return list(out.values())


def near(lat, lon) -> list[tuple[dict, float]]:
    """[(lease, metres)] of the leases of KINDS made in the YEARS to the day the map was read with land within MILES,
    nearest first, each by the nearest of the land drawn for it: 0 where that holds the point."""
    p = _point(lat, lon)
    _d, recent, (ax, ay, bx, by, first) = _load()
    if p is None or not recent:
        return []
    return nearest(*p, recent, (ax, ay, bx, by, first), MILES * pointgrid.MILE_M)


def nearest(la: float, lo: float, rows: list[dict], sides: tuple, reach: float) -> list[tuple[dict, float]]:
    """[(drawing, metres)] of the drawings with land within so many metres of the point, nearest first: each number
    once, by the nearest of the land drawn for it, 0 where that holds the point. sides: as _sides(their outlines)."""
    import numpy as np
    ax, ay, bx, by, first = sides
    kx, ky = pointgrid.local_m_per_deg(la)                          # a flat frame finds the nearest point of each
    x, y, dx, dy = (ax - lo) * kx, (ay - la) * ky, (bx - ax) * kx, (by - ay) * ky
    ll = dx * dx + dy * dy
    t = np.clip(np.divide(-(x * dx + y * dy), ll, out=np.zeros(len(ll)), where=ll != 0), 0.0, 1.0)
    x, y = x + t * dx, y + t * dy
    far = x * x + y * y
    crossed = (ay > la) != (by > la)
    east = np.divide((bx - ax) * (la - ay), by - ay, out=np.zeros(len(ll)), where=crossed) + ax
    holds = np.add.reduceat(crossed & (lo < east), first) % 2 == 1
    ends = [*first[1:].tolist(), len(far)]
    out: dict = {}
    for i in np.nonzero(holds | (np.minimum.reduceat(far, first) < (1.01 * reach) ** 2))[0].tolist():
        j = int(first[i]) + int(np.argmin(far[first[i]:ends[i]]))    # and the ellipsoid says how far that point is
        d = 0.0 if holds[i] else pointgrid.distance_m(la, lo, la + float(y[j]) / ky, lo + float(x[j]) / kx)
        k = rows[i]["number"]
        if d <= reach and (k not in out or d < out[k][1]):
            out[k] = rows[i], d
    return sorted(out.values(), key=lambda t: (t[1], t[0]["number"]))


def _pct(x: float) -> str:
    return f"{100 * x:.4g} percent"


def _usd(x: float) -> str:
    return f"${x:,.0f}"


def _day(iso: str) -> str:
    d = _dt.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def _acres(x: float) -> str:
    return f"{x:,.0f}" if x >= 100 else f"{x:.3g}"


def _lands(r: dict) -> set[str]:
    """What the State has in the oil and gas under the land, by each of the land types filed."""
    return {_LAND[x] for x in r["land"] if x in _LAND}


def _royalty(r: dict, kind: str) -> str | None:
    """The State's royalty, and the surface owner's beside it on land of that kind. A figure under a sixteenth is the
    State's part of a whole unit's production, told only where the State may own but a part of the oil and gas."""
    x = r["oil"]
    if x is None or x < LEAST and not (_lands(r) & _PARTIAL or r["kind"] == "judgment"):
        return None
    oil = " on oil" if r["gas"] and abs(r["gas"] - x) > 0.0005 else ""
    if r["half"] is None:
        return f"{_pct(x)} royalty{oil}, the State's half or the whole"
    too = r["half"] and "07" in r["land"] and kind in ("relinquishment act", "mixed")
    return f"{_pct(x)} royalty{oil} to the State{' and as much to the surface owner' * bool(too)}"


def _whole(r: dict) -> float | None:
    """The royalty of the lease, the surface owner's half added where the State's alone is filed."""
    return 2 * r["oil"] if r["oil"] and r["half"] else r["oil"]


def _term(r: dict) -> str | None:
    n = r["term_months"]
    return None if not n else f"for {n // 12} year{'s' * (n > 12)}" if n % 12 == 0 else f"for {n} month{'s' * (n > 1)}"


def _held(r: dict, read: str | None) -> str | None:
    """What holds the lease: what is filed of its wells, or else its primary term, which runs or has run out."""
    said, end = _NOW.get(r["status"] or ""), r["term_end"]
    if said or r["status"] != "Active" or not end or not read:
        return said
    return (f"its primary term to {_day(end)}" if end > read
            else f"its primary term over since {_day(end)} and not filed as producing")


def _depths(r: dict) -> str | None:
    if r["depths"] != "some":
        return None
    a, b = r["depth_from"], r["depth_to"]
    if b is None:
        return "only some depths"
    return f"only the depths from {a:,.0f} to {b:,.0f} ft" if a else f"only the depths down to {b:,.0f} ft"


def _wide(r: dict, acres: float | None) -> bool:
    """Whether far more is drawn for the lease than so many acres."""
    return bool(acres and r["drawn_acres"] and r["drawn_acres"] > WIDE * acres)


def _part(r: dict, now: bool = False) -> str | None:
    """A lease filed for far fewer acres than are drawn for it, as one of an undivided few or of a well's own are; or
    now, of one still drawn whole that has given up its land but for a part, the acres it holds."""
    left = r["acres_now"] if now else None
    n = left or max(r["gross_acres"] or 0, r["acres_now"] or 0) or None
    if not n or not _wide(r, n):
        return None
    of = _acres(r["drawn_acres"])
    return f"{'now holding' if left else 'for'} {_acres(n)} of the {of} acre{'s' * (of != '1')} drawn"


def _undivided(r: dict) -> str | None:
    return "an undivided {} of {} acres".format(*map(_acres, r["share"])) if r["share"] else None


def _holds(r: dict) -> float:
    """The part of the oil and gas under what is drawn that the lease holds: its undivided share of them, over as much
    of the land as it is filed for. Where the State owns a part, its lease holds all of that, whatever its net acres."""
    n = r["acres_now"] or r["gross_acres"]
    share = r["share"][0] / r["share"][1] if r["share"] and not _lands(r) & _PARTIAL else 1.0
    return share * (n / r["drawn_acres"] if _wide(r, n) else 1.0)


_OWNED: dict[str, tuple[str, str]] = {                              # where the parcel lies; what that means for it
    "relinquishment act": ("on Relinquishment Act land, whose oil and gas are the State's",
                           "the surface owner leases them as the State's agent for half of the bonus, rental and "
                           "royalty, and shares equally with it what a lessee pays beyond the lease form's own terms, "
                           "as for surface damages or a pipeline easement; an agreement for pay over the minerals' "
                           "development, made apart from the lease, could void it and forfeit that agency"),
    "state land": ("on land whose oil and gas the State leases itself", ""),
    "state part": ("on land of whose oil and gas the State owns a part, which it leases itself", ""),
    "agency": ("on land filed as {}, whose oil and gas, or a part of them, the State leases", ""),
    "judgment": ("on land where a court's judgment gave the State the oil and gas, or a part of them", ""),
    "free royalty": ("on land the State sold keeping a royalty in the oil and gas (free royalty land)", ""),
    "mixed": ("on land whose oil and gas the State owns or keeps a royalty in", ""),
}
_AGENCY = {"50": "Texas Department of Criminal Justice Lands", "59": "Texas Parks and Wildlife Lands",
           "60": "Texas Parks and Wildlife Lands",
           **dict.fromkeys(("31", "34", "51", "52", "55", "61", "62", "63", "64"), "Other State Agency Lands")}
_LAND = {"07": "relinquishment act", "08": "free royalty", "13": "judgment",
         **dict.fromkeys(("14", "16", "18"), "state part"), **dict.fromkeys(("04", "12", "15", "19"), "state land"),
         **dict.fromkeys(_AGENCY, "agency")}
_PARTIAL = {"state part", "agency", "judgment"}                    # where the State may own but a part of them
_FEE = {"04": "School Land Fee", "12": "Escheat Lands", "18": "Surface and Part Minerals Acquired",
        "19": "Surface and All Minerals Acquired"}                   # the types whose surface is the State's as well
_NOW = {"Producing": "producing", "Unitized": "in a unit", "Shut-in": "shut in", "Suspended": "suspended",
        "Held by Production": "held by production", "Extended": "its term extended",
        "Expiration Pending": "its end pending", "Termination Pending": "its end pending"}
_ENDED = {"Expired": "expired", "Terminated": "terminated", "Released": "released", "Cancelled": "cancelled",
          "Forfeited": "forfeited", "Withdrawn": "withdrawn", "Inactive": "inactive"}
_PRODUCES = ("Producing", "Held by Production", "Unitized")
_UNSAID = ("free royalty", "mixed", "judgment")                     # where a private owner's lease may not be drawn
_BY = "made by the State itself and filed with no part for the surface owner"


def _owned(got: list[dict]) -> tuple[str, str | None, bool]:
    """(what the State has in the oil and gas under what is drawn there; the name of the land type where the surface was
    the State's or its agency's as well; whether a drawing bears it out: one that is not far wider than the acres its
    lease was filed for)."""
    sure = [r for r in got if not _part(r)]
    for r in sure or got:
        kinds = _lands(r)
        if len(kinds) == 1:
            names = [(_FEE | _AGENCY).get(x) for x in r["land"]]
            return kinds.pop(), " and ".join(dict.fromkeys(filter(None, names))) if all(names) else None, bool(sure)
    return "mixed", None, bool(sure)


def owner(lat, lon) -> tuple[str | None, str | None]:
    """(what the State has in the oil and gas at the point, by what is drawn over it; the name of the land type filed
    there where the surface was the State's as well). The first is "relinquishment act" (they are the State's, leased by
    the surface owner as its agent), "state land" (its own to lease), "state part" (a part of them is), "agency" (its
    agency's land: the whole or a part), "judgment" (the whole or a part, by a court), "free royalty" (a royalty kept),
    "mixed" where every drawing there covers land of two kinds, "unsure" where each is far wider than the acres it is
    filed for, None where nothing is drawn."""
    got = at(lat, lon)
    if not got:
        return None, None
    kind, fee, sure = _owned(got)
    return (kind, fee) if sure else ("unsure", None)


def _by_state(r: dict) -> bool:
    """A lease of Relinquishment Act land that the State made itself."""
    return r["kind"] == "state land" and "07" in r["land"]


def _of(k: int, n: int) -> str:
    """So many of the n, two or more: "2 of them", or "both", "all", "neither", "none"."""
    return (("neither", "both") if n == 2 else ("none", "all"))[k == n] if k in (0, n) else f"{k} of them"


def _held_now(now: list[dict], past: int, kind: str, read: str | None) -> str:
    """The leases that hold the parcel now, the newest first, and how many no longer do; of several, how many are filed
    as producing, and the terms of the one that holds the most of the oil and gas there."""
    holds = [_holds(r) for r in now]
    lead = [r for r, x in zip(now, holds) if x >= max(holds) - TIE]
    r = lead[0]
    later = bool(read) and (r["dated"] or "") > str(read)            # a few are filed ahead of the day they begin
    told = ", ".join(x for x in (r["dated"] and f"{'to begin' if later else 'dated'} {_day(r['dated'])}",
                                 _undivided(r), _part(r, now=True), _held(r, read), _royalty(r, kind),
                                 r["bonus"] and f"a bonus of {_usd(r['bonus'])} an acre in all", _depths(r)) if x)
    share = all(x["share"] and not _lands(x) & _PARTIAL for x in now)
    more = f", and {past} more that no longer hold{'s' * (past == 1)} it" if past else ""
    n, own = len(now), sum(map(_by_state, now))
    if n == 1:
        text = f"{'an undivided share ' * share}leased{' now' * (not later)}" + f", {_BY}" * own
        return text + (f" ({told})" if told else "") + more
    wells = _of(sum(x["status"] in _PRODUCES for x in now), n)
    text = f"under {n} leases{' of undivided shares' * share} now, {wells} filed as producing or in a unit"
    text += (f" and {_of(own, n)} {_BY}" if own else "") + more
    text += ("; the newest" if len(lead) == n else "; the one that holds the most" if len(lead) == 1 else
             f"; the newest of the {len(lead)} that hold the most")
    return text + ", which the State made" * (_by_state(r) and own < n) + (f" ({told})" if told else "")


def _until(r: dict, read: str | None) -> str:
    """The last day a lease that holds the parcel no longer is taken to have held it: the day it is filed as ended; or
    where none is, as of one that runs on elsewhere and gave the parcel up, the end of its primary term, before which
    the State's lease form takes no land back, or the day the map was read if that came first."""
    ended = r["status_date"] if r["status"] in _ENDED else None
    return max(r["dated"] or "", ended or min(r["term_end"] or "", read or ""))


def _ended(past: list[dict], read: str | None) -> str:
    """How the last to end of the leases that held the parcel ended."""
    r, some = max(past, key=lambda r: (_until(r, read), *_new(r))), len(past) > 1
    said = [f"the last of the {len(past)} leases drawn there" if some else "the one lease drawn there",
            *(x for x in (r["dated"] and f"{'the one ' * some}of {_day(r['dated'])}", _part(r)) if x)]
    how, on = _ENDED.get(r["status"] or ""), r["status_date"]
    text = ", ".join(said) + "," * (len(said) > 1) + (f" is filed as {how}" if how else " no longer covers it")
    return text + (f" on {_day(on)}" if how and on and on >= (r["dated"] or "") else "")


def minerals(lat, lon) -> str | None:
    """The state_minerals line."""
    got = at(lat, lon)
    if not got:
        return None
    read = meta().get("retrieved")
    kind, fee, sure = _owned(got)
    lies, means = _OWNED[kind]
    text = "By the General Land Office's map of the State's oil and gas leases"
    text += (f", read {_day(read)}" if read else "") + f", the parcel's center {'lies' if sure else 'may lie'} "
    text += lies.format(fee or "a State agency's")
    leases = [r for r in got if _is_lease(r)]
    now, past = [r for r in leases if _now(r)], [r for r in leases if not _now(r)]
    agreed = next((r for r in got if r["kind"] == "agreement" and _now(r)), None)       # the newest
    if now:
        text += f"; {_held_now(now, len(past), kind, read)}"
    elif past:
        said = "no lease drawn there now" if agreed or kind in _UNSAID else "not leased now"
        text += f"; {said}: {_ended(past, read)}"
    else:
        text += "; no lease drawn there"
    if agreed:
        how = _held(agreed, read)
        text += f"; {'but ' * (not now)}an agreement that gives the State a share of production is in force there"
        text += f" ({how})" * bool(how)
    if any(r["kind"] == "unleased share" and _now(r) for r in got):
        text += "; an undivided share there is filed as unleased"
    if fee and kind != "agency":
        text += (f"; the land is filed as {fee}, whose surface is the State's too by that office's legend, unless "
                 "sold since")
    if means:
        text += f"; {'otherwise ' * bool(now and all(map(_by_state, now)))}{means}"
    return f"{text} — {MAP_NOT}"


def _shares(rs: list[dict]) -> str | None:
    """The royalties of leases of one kind, the most common first: "royalty 25 percent on 4, 20 percent on 1"."""
    count: dict[str, int] = {}
    for x in sorted((x for x in map(_whole, rs) if x is not None and x >= LEAST), reverse=True):
        count[_pct(x)] = count.get(_pct(x), 0) + 1                 # as told: a sixth filed to four places or to eight
    if not count:
        return None
    most = sorted(count.items(), key=lambda t: -t[1])
    if len(most) == 1 and most[0][1] == len(rs):
        return f"royalty {most[0][0]}"
    rest = sum(n for _x, n in most[3:])
    return "royalty " + ", ".join(f"{x} on {n}" for x, n in most[:3]) + (f", others on {rest}" if rest else "")


def _bonuses(rs: list[dict]) -> str | None:
    """The bonuses of leases of one kind, and how many give one where not all do."""
    b = sorted(r["bonus"] for r in rs if r["bonus"])
    if not b:
        return None
    on = f" on {len(b)}" if len(b) < len(rs) else ""
    if _usd(b[0]) == _usd(b[-1]):                                  # as told: to the dollar
        return f"bonus {_usd(b[0])} an acre{on}"
    mid = f", a median of {_usd(statistics.median(b))}" if len(b) > 2 else ""
    return f"bonus {_usd(b[0])} to {_usd(b[-1])} an acre{on}{mid}"


def _off(m: float) -> str:
    miles = m / pointgrid.MILE_M
    return "over the parcel's center" if not m else "under 0.1 mi off" if miles < 0.05 else f"{miles:.1f} mi off"


def terms(lat, lon) -> str | None:
    """The state_lease_terms line."""
    got = near(lat, lon)
    if not got:
        return None
    parts = []
    for kind, one, many in KINDS:
        rs = [r for r, _d in got if ("made by the State" if _by_state(r) else r["kind"]) == kind]
        if rs:
            told = [x for x in (_shares(rs), _bonuses(rs)) if x]
            parts.append(f"{len(rs)} {one if len(rs) == 1 else many}" + (f" ({'; '.join(told)})" if told else ""))
    text = (f"Oil and gas leases the State made within {MILES} mi in the {YEARS} years to {_day(meta()['retrieved'])}, "
            f"on the General Land Office's map: {'; '.join(parts)}")
    new, far = max(got, key=lambda t: (t[0]["dated"], -t[1], *_new(t[0])))
    last: list[Any] = [_day(new["dated"]), _off(far)]
    if len(got) > 1:
        last += [_shares([new]), _bonuses([new])]
    text += f"; the {'newest' if len(got) > 1 else 'lease'} of {', '.join(x for x in [*last, _term(new)] if x)}"
    return f"{text} — {TERMS_NOT}"

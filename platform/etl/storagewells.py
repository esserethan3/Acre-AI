"""The wells the Railroad Commission's UIC records permit for underground storage or brine mining near a tract, read at
render time from data/water/uic_wells.json.gz through uic.py's own load (build_uic.py) — the storage and brine line.

Four kinds, by the Commission's UIC injection type. Type 5: liquid or liquefied hydrocarbons stored in a cavern in an
underground salt formation (Statewide Rule 95). Type 6: natural gas stored in a depleted or productive reservoir (Rule
96). Type 7: natural gas or another gas stored in a salt cavern (Rule 97). Type 8: brine mining, fresh water injected
to dissolve a salt formation and the brine produced, usually through the same well (Rule 81, UIC Class III); RRC's
brine mining page names the chemical industry's salt and the brine drilling fluid uses, and a mined cavern may later
be permitted for storage. RRC's UIC database manual (uia010) names types 1 to 7 and not 8; its UIC query lists eight
injection types, those seven and Brine Mining, and its well map shows 120 of the 289 type-8 wells it places with a
brine-mining symbol, against 12 of the 1,148 wells of types 5 to 7 (read 2026-11-10), so type 8 is read here as brine
mining.

Within 1 and 5 mi this says how many wells of each kind there are and how many have an active permit (an active
permit and no plugging report, as the disposal and recovery lines count them), and the nearest active well's kind,
distance, permitted interval and pressure; with none active, the nearest.

WHAT IT IS NOT. A permit, not a cavern: the store holds no cavern's size, product or pressure history; the storage
wells' monthly report (Form H-10H in RRC's UIC manual) is not in it, and this line reads none of the H-10 volumes the
store holds for some reservoir gas storage wells. Nearness is not a finding about subsidence, a sinkhole or the
parcel's groundwater. Operator, lease and field are not read. Nothing is stamped.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uic                                                                 # noqa: E402
from pointgrid import MILE_M, within                                       # noqa: E402

KINDS = {5: ("liquid hydrocarbon storage well in a salt formation", "liquid hydrocarbon storage wells in a salt formation",
             "Statewide Rule 95"),
         6: ("gas storage well in a reservoir", "gas storage wells in a reservoir", "Statewide Rule 96"),
         7: ("gas storage well in a salt formation", "gas storage wells in a salt formation", "Statewide Rule 97"),
         8: ("brine mining well", "brine mining wells", "Statewide Rule 81: fresh water injected to dissolve salt and the "
             "brine produced")}
RINGS_MI = (1, 5)


def reload() -> None:
    uic.reload()


def _live(w: dict) -> bool:
    return bool(w["active"]) and not w["plugged"]


def near(lat, lon) -> dict | None:
    """The storage and brine mining wells within 1 and 5 mi: {"rings": {1: ring, 5: ring}, "nearest": (well, metres)}.
    A ring is {type: {"n", "active"}} for each kind with a well in it: how many, and how many with an active permit and
    no plugging report. The nearest is the nearest with an active permit, else the nearest. None without the store or a
    usable point, or where none lies within 5 mi."""
    _m, rows, g = uic._load()
    if not rows:
        return None
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    close = [(rows[i], d) for i, d in within(rows, g, lat, lon, RINGS_MI[-1] * MILE_M)]
    kept = [(w, d) for w, d in close if w["type"] in KINDS]
    if not kept:
        return None
    rings: dict = {}
    for r in RINGS_MI:
        ring: dict = {}
        for w, d in kept:
            if d < r * MILE_M:
                k = ring.setdefault(w["type"], {"n": 0, "active": 0})
                k["n"] += 1
                k["active"] += 1 if _live(w) else 0
        rings[r] = ring
    live = [(w, d) for w, d in kept if _live(w)]
    return {"rings": rings, "nearest": live[0] if live else kept[0]}


def _kinds(ring: dict, rule: bool) -> str:
    """'3 brine mining wells (Statewide Rule 81: ...; 2 with an active permit) and 1 gas storage well in a reservoir
    (Statewide Rule 96; its permit active)', or without the rule and the permits, '3 brine mining wells'."""
    parts = []
    for t in sorted(ring):
        one, many, why = KINDS[t]
        n, a = ring[t]["n"], ring[t]["active"]
        act = ("none with an active permit" if not a else
               ("its permit active" if n == 1 else ("each with an active permit" if a == n else f"{a:,} with an active permit")))
        parts.append(f"{n:,} {one if n == 1 else many}" + (f" ({why}; {act})" if rule else ""))
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def describe(w: dict, m: float) -> str:
    """The nearest well: its kind, UIC and API numbers, distance and permit."""
    s = f"a {KINDS[w['type']][0]}, UIC {w['uic']} (API {uic._api(w['api'])}) {uic._dist(m)} away"
    if not _live(w):
        s += ", its permit not active" + (f" (plugging report {w['plugged']})" if w["plugged"] else "")
    permit = []
    if w["permit_psi"]:
        permit.append(f"up to {w['permit_psi']:,.0f} psi")
    if w["top_ft"] and w["bottom_ft"]:
        permit.append(f"into {w['top_ft']:,.0f}–{w['bottom_ft']:,.0f} ft")
    if permit:
        s += ", permitted " + " ".join(permit)
    return s


def clause(lat, lon) -> str | None:
    """The storage and brine line: the wells permitted for underground storage or brine mining within 1 and 5 mi, by
    kind and active permit, and the nearest active one's permit. None where none lies within 5 mi, or without the
    store."""
    s = near(lat, lon)
    if not s:
        return None
    a, b = s["rings"][RINGS_MI[0]], s["rings"][RINGS_MI[1]]
    total5 = sum(k["n"] for k in b.values())
    total1 = sum(k["n"] for k in a.values())
    held = (f"{_kinds(b, True)} within 5 mi of the centroid" if len(b) == 1 else
            f"{total5:,} wells within 5 mi of the centroid permitted for underground storage or brine mining: "
            f"{_kinds(b, True)}")
    one = (f"; within 1 mi, {_kinds(a, False)}" if total1 else "; none within 1 mi")
    w, m = s["nearest"]
    tail = f"; the nearest{' active' if _live(w) else ''} is {describe(w, m)}"
    return (f"storage and brine mining wells: the Commission's UIC records hold {held}{one}{tail} (RRC-UIC well location, "
            f"Texas Open Data Portal, read {uic.meta().get('retrieved') or 'undated'}; type 8 read as brine mining from "
            "RRC's own query list and well map) — a permit, not a cavern: the store holds no cavern's size, product or "
            "pressure history, this line reads no injection report, and nearness is not a finding about subsidence, a "
            "sinkhole or the parcel's groundwater")

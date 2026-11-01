"""Land subsidence on the upper Texas coast, read at render time from
data/water/subsidence.json (build_subsidence.py).

Three things, deliberately kept apart:

* the **regulatory area** a tract falls in — a rule about withdrawing
  groundwater, published by the Harris-Galveston or Fort Bend Subsidence
  District, never a finding that this tract is sinking;
* the **reported groundwater use** of that whole area in million gallons
  per day, as permittees reported it to the district — never a tract's
  supply or entitlement;
* the **measured movement of one GNSS monument** in centimetres per year
  over a stated window — never this parcel's settlement and never a
  forecast.

Nothing is stamped on a parcel.
"""
from __future__ import annotations

import functools
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                          # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "subsidence.json")
STATION_RADIUS_M = 10 * pointgrid.MILE_M
# Beyond this the centroid is simply outside the districts; inside it the
# line says the boundary is close and names the district, without picking
# an area the published polygon does not place the point in.
EDGE_M = 2000.0
# Neighbouring areas were digitised separately and share edges; the build
# measures the deepest reach of one into another at 17 m. Inside this band
# of another area's edge the assignment is not settled and the line says so.
SHARED_EDGE_M = 25.0
SOURCE = ("published by the subsidence districts on their own map services")


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, areas, stations, station grid, groundwater use, rate history)."""
    if not os.path.exists(PATH):
        return {}, [], [], {}, {}, {}
    with open(PATH, encoding="utf-8") as fh:
        d = json.load(fh)
    st = d.get("stations") or []
    return (d.get("meta") or {}, d.get("areas") or [], st, pointgrid.grid(st),
            d.get("groundwater_use_mgd") or {}, d.get("rate_history") or {})


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def _ring_hit(x: float, y: float, ring) -> bool:
    hit = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                hit = not hit
    return hit


def area_at(lat, lon) -> dict | None:
    """The regulatory area containing the point, or None. Every ring of every
    published area is a separate piece of land — the builder checks that no
    point falls inside two rings of one area — so even-odd casting over the
    rings is the area's true extent."""
    try:
        x, y = float(lon), float(lat)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    for a in _load()[1]:
        b = a.get("bbox") or [0, 0, 0, 0]
        if not (b[0] <= x <= b[2] and b[1] <= y <= b[3]):
            continue
        if sum(1 for r in a["rings"] if _ring_hit(x, y, r)) % 2 == 1:
            return a
    return None


def _seg_m(x, y, x1, y1, x2, y2, kx, ky) -> float:
    ax, ay = (x1 - x) * kx, (y1 - y) * ky
    bx, by = (x2 - x) * kx, (y2 - y) * ky
    dx, dy = bx - ax, by - ay
    d2 = dx * dx + dy * dy
    if d2 <= 0:
        return math.hypot(ax, ay)
    t = max(0.0, min(1.0, -(ax * dx + ay * dy) / d2))
    return math.hypot(ax + t * dx, ay + t * dy)


def edge_distance(lat, lon, limit_m: float = EDGE_M) -> tuple | None:
    """(area, metres) for the nearest published area boundary within limit_m,
    or None. Used only to say that a centroid sits just outside a mapped
    edge — it never assigns the area."""
    try:
        x, y = float(lon), float(lat)
    except (TypeError, ValueError):
        return None
    kx, ky = pointgrid.local_m_per_deg(y)          # GRS80's radii of curvature at the point (round 7, step 62)
    pad = limit_m / ky * 1.5
    best = None
    for a in _load()[1]:
        b = a.get("bbox") or [0, 0, 0, 0]
        if not (b[0] - pad <= x <= b[2] + pad and b[1] - pad <= y <= b[3] + pad):
            continue
        for ring in a["rings"]:
            for i in range(len(ring)):
                x1, y1 = ring[i]
                x2, y2 = ring[(i + 1) % len(ring)]
                if min(x1, x2) - pad > x or max(x1, x2) + pad < x:
                    if min(y1, y2) - pad > y or max(y1, y2) + pad < y:
                        continue
                m = _seg_m(x, y, x1, y1, x2, y2, kx, ky)
                if best is None or m < best[1]:
                    best = (a, m)
    return best if best and best[1] <= limit_m else None


def boundary_note(lat, lon, mine: dict) -> str:
    """Is the centroid close enough to another area's edge that the published
    boundaries do not settle which area it is in? The build measures the
    areas' shared edges reaching at most 17 m into one another, so inside
    this band the answer is genuinely two-sided."""
    near = edge_distance(lat, lon, SHARED_EDGE_M)
    if not near or near[0].get("key") == (mine or {}).get("key"):
        return ""
    other, m = near
    return (f"; the centroid sits {m:,.0f} m from the mapped edge of {other.get('district_short')} "
            f"{other.get('area')}, and at that distance the two published boundaries do not settle which area "
            "governs — ask the district")


def nearest_station(lat, lon, radius_m: float = STATION_RADIUS_M) -> tuple | None:
    """(station, metres) for the closest GNSS monument inside the radius."""
    _, _, st, g = _load()[:4]
    hits = pointgrid.within(st, g, lat, lon, radius_m)
    if not hits:
        return None
    i, m = hits[0]
    return st[i], m


def district_for_county(name: str | None) -> tuple | None:
    """(short, full) for the district whose published areas cover a county,
    measured by the builder over that county's own boundary. Context only —
    it never assigns a regulatory area, which only the polygon can do."""
    if not name:
        return None
    key = str(name).strip().replace(" County", "").strip().lower()
    for cty, row in (meta().get("county_coverage") or {}).items():
        if cty.lower() == key:
            for short, full in (row.get("districts") or {}).items():
                return short, full
    return None


def use_latest(area_name: str) -> tuple | None:
    """(year, MGD) most recently reported for a whole regulatory area."""
    rows = (_load()[4] or {}).get(area_name or "")
    if not rows:
        return None
    y = max(rows, key=lambda k: int(k))
    return int(y), rows[y]


def _mi(m: float) -> str:
    mi = m / pointgrid.MILE_M
    return f"{m:,.0f} m" if m < 1609 else f"{mi:,.1f} mi"


def history(name: str | None) -> list[dict]:
    """The earlier published rate windows for one monument, oldest first."""
    if not name:
        return []
    return list((_load()[5] or {}).get(str(name).strip()) or [])


def history_clause(name: str | None, current_window: str = "2021-2025") -> str:
    """What the same monument read in the districts' earlier windows.

    The windows slide by a year and overlap by four, so they are repeated fits
    over one continuing series rather than independent measurements. The clause
    says that in words, because four windows moving together looks like four
    confirmations and is one observation seen four times.
    """
    rs = [r for r in history(name) if r.get("rate_cm_yr") is not None and r.get("window") != current_window]
    if not rs:
        return ""
    seen, ordered = set(), []
    for r in sorted(rs, key=lambda r: r["window"]):
        if r["window"] in seen:
            continue
        seen.add(r["window"])
        ordered.append(r)
    bits = []
    for r in ordered:
        w = r["window"].replace("-", "\u2013")
        note = " (the district's layer and its own rate column disagree about which years this is)" \
            if r.get("window_disputed") else ""
        bits.append(f"{r['rate_cm_yr']:+.2f} over {w}{note}")
    return ("; the district publishes earlier windows for the same monument — " + ", ".join(bits)
            + " — which slide by a year and overlap by four, so they are repeated fits over one continuing "
              "series and not separate measurements, and they are signed as published under a convention the "
              "district does not document")


def station_clause(s: dict, m: float) -> str:
    """What one monument has measured, said as a measurement at that point."""
    md = meta()
    win = (md.get("units") or {}).get("rate_cm_yr") or ""
    win = "2021–2025" if "2021-2025" in win else "the published window"
    rate = s.get("rate_cm_yr")
    bits = [f"The nearest monitored point is GNSS station {s.get('name')}, {_mi(m)} away"]
    if rate is not None:
        # The service names the field an annual subsidence rate and gives its
        # unit, window and reference frame, but documents no sign convention.
        # The direction is therefore a reading of the field's own name, and
        # the clause says which it is rather than asserting a measurement.
        sense = ("downward on the reading below" if rate > 0
                 else "upward on the reading below" if rate < 0 else "not measurably")
        bits.append(f"measured at {abs(rate):.2f} cm/yr, moving {sense}, over {win} and referenced to GOM25")
    d, yrs = s.get("total_displacement_cm"), s.get("years")
    if d is not None and yrs:
        bits.append(f"{abs(d):,.1f} cm of vertical movement across {yrs:,.1f} years of record")
    op = s.get("operator")
    if op:
        bits.append(f"operated by {op}")
    return ("; ".join(bits) + " — the service calls this field an annual subsidence rate but does not document its "
            "sign convention, so the direction is read from the field's own name and not from a statement by the "
            "district. Either way it is the movement of one surveyed monument over a stated window, not this "
            "parcel's settlement, not a foundation assessment and not a forecast"
            + history_clause(s.get("name")))


def area_clause(a: dict) -> str:
    """The rule the area carries, and the area's own reported withdrawal."""
    s = (f"{a.get('district_short')} {a.get('area')} — the {a.get('district')} regulates groundwater withdrawal "
         "here, because withdrawal is what causes the land to sink; which area a tract falls in decides the permit "
         "and surface-water conversion rules a well on it faces, and says nothing about whether this tract is sinking")
    u = use_latest(a.get("area") or "")
    if u:
        yr, mgd = u
        s += (f"; permittees reported {mgd:,.1f} MGD of groundwater withdrawn across the whole of {a.get('area')} "
              f"in {yr} (the district's Annual Groundwater Report, which revises the figure as late reports arrive) "
              "— an area total, never this tract's supply or entitlement")
    return s


def line(lat, lon, county: str | None = None) -> str | None:
    """The site line, or None where no district and no monument is near."""
    md = meta()
    if not md:
        return None
    asof = md.get("built") or "undated"
    a = area_at(lat, lon)
    near = nearest_station(lat, lon)
    if a:
        body = area_clause(a) + boundary_note(lat, lon, a)
        body += ". " + (station_clause(*near) if near else
                        f"No GNSS monument lies within {STATION_RADIUS_M / pointgrid.MILE_M:,.0f} mi of the "
                        "centroid — a statement about the monitoring network, not about movement here")
        return body + f" ({SOURCE}, read {asof}). Confirm the area and its current rules with the district " \
                      "before relying on either."
    edge = edge_distance(lat, lon)
    if edge:
        ar, m = edge
        d = district_for_county(county)
        seat = (f", and the tract's county ({county}) is one the {d[1]} covers" if d else "")
        body = (f"the centroid falls in no published regulatory area, {_mi(m)} outside the mapped edge of "
                f"{ar.get('district_short')} {ar.get('area')}{seat} — at that distance the published boundary does "
                f"not settle which area, if any, governs a well here; ask the district")
        if near:
            body += ". " + station_clause(*near)
        return body + f" ({SOURCE}, read {asof})"
    if near:
        d = district_for_county(county)
        seat = (f" — though the tract's county ({county}) is one the {d[1]} covers, so ask the district where its "
                "areas run" if d else "")
        return (f"the centroid falls in no published regulatory area, and none lies within "
                f"{EDGE_M:,.0f} m of it, so no district permit rule on withdrawal follows from this layer"
                f"{seat}. " + station_clause(*near) + f" ({SOURCE}, read {asof})")
    return None

"""A county at once: every well bore the store holds for a county, as overview sticks in the property scene's own
frame, for the viewer's county scale.

A STICK, NOT A PATH. Each bore is drawn from its surface location straight down to its depth, and a horizontal or
deviated bore then straight across to its bottom-hole spot: an overview of where the county's wells are and how deep
and long they run, never a path. The property's scene keeps its detailed paths, their classes and their checks.

THE DEPTH. A drilled bore's is its FracFocus true vertical depth, else the store's total depth (a vertical depth for a
horizontal hole); a permit's is its permitted depth; a bore with neither is a location only, and so is one whose depth
is a filing error (at or above nought, or beyond 30,000 ft), counted. Elevations are the filing's, else the median of
the county's filings, said so.

THE KINDS. Drilled horizontal, drilled other (vertical or deviated), plugged, permitted and not drilled, location only.
Each carries a year: its completion's, or a permit's issue.

COMPACT. Columns of whole numbers (feet in the frame; the API number's last eight digits) so a county of seventeen
thousand bores is about a megabyte, read once and kept while the process runs.
"""

from __future__ import annotations

import statistics
from functools import lru_cache

from . import geodesy, store, trajectory

KINDS = ("horizontal", "other", "plugged", "permitted", "location")
VERTICAL_FT = 500.0  # a bottom-hole spot nearer than this to the surface location is drawn as a vertical stick
MAX_DEPTH_FT = 30000.0  # a depth beyond this, or at or above nought, is a filing error: set aside and counted
ELEV_SPREAD_FT = 1500.0  # a filed elevation this far from the county's median is a filing error: the median is used
PERMIT_SLACK = 1.25  # a horizontal permit deeper than this times the drilled horizontals' 99th percentile: set aside


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _elev(r: dict):
    e = r.get("elev")
    return _num(e[0] if isinstance(e, list) and e else e)


def _year(r: dict):
    for k in ("compl", "orig_compl", "drl_compl"):
        v = str(r.get(k) or "")[:4]
        if v.isdigit():
            return int(v)
    hz: dict = r["hz_permit"] if isinstance(r.get("hz_permit"), dict) else {}
    v = str(hz.get("issued") or "")[:4]
    return int(v) if v.isdigit() else 0


@lru_cache(maxsize=16)
def overview(code: str, lat0: float, lon0: float) -> dict:
    """Every bore of a county as columns, in the frame centred at (lat0, lon0)."""
    recs = [r for r in store.county(code).values() if r.get("lat") is not None and r.get("lon") is not None]
    if not recs:
        raise LookupError(f"the store holds no wells for county {code}")
    frame = geodesy.Frame(lat0, lon0)
    elevs = [e for e in (_elev(r) for r in recs) if e is not None]
    ground = statistics.median(elevs) if elevs else None
    set_aside = {"measured_depth": 0, "out_of_range": 0, "permit_deeper_than_drilled": 0}
    no_elev = odd_elev = 0
    rows = []
    for r in recs:
        sx, sy = frame.to_local(r["lon"], r["lat"])
        if r.get("blat") is not None and r.get("blon") is not None:
            bx, by = frame.to_local(r["blon"], r["blat"])
        else:
            bx, by = sx, sy
        if abs(bx - sx) + abs(by - sy) < VERTICAL_FT:
            bx, by = sx, sy
        drilled = trajectory.drilled(r)
        frac = r.get("frac") if isinstance(r.get("frac"), dict) else {}
        hz = r.get("hz_permit") if isinstance(r.get("hz_permit"), dict) else {}
        heel = _num(r.get("perf_top")) if r.get("horizontal") else None
        depth = None
        if drilled:
            # a horizontal's vertical depth cannot reach its heel's measured depth: one that does is a measured depth
            for v in (_num(frac.get("tvd")), _num(r.get("td"))):
                if v and not (heel and v >= heel):
                    depth = v
                    break
            if depth is None and (frac.get("tvd") or r.get("td")):
                set_aside["measured_depth"] += 1
        else:
            depth = _num(hz.get("permitted_td"))
        if depth is not None and not 0 < depth <= MAX_DEPTH_FT:
            set_aside["out_of_range"] += 1
            depth = None
        if r.get("plugged"):
            kind = "plugged"
        elif not drilled:
            kind = "permitted" if depth else "location"
        elif r.get("horizontal"):
            kind = "horizontal"
        else:
            kind = "other"
        z0 = _elev(r)
        if z0 is not None and ground is not None and abs(z0 - ground) > ELEV_SPREAD_FT:
            z0, odd_elev = None, odd_elev + 1
        if z0 is None:
            z0, no_elev = ground, no_elev + 1
        if z0 is None:
            continue
        rows.append([int(str(r["api"])[-8:]), sx, sy, bx, by, z0, depth, kind, _year(r), bool(r.get("horizontal"))])
    # a horizontal permit's depth past what the county's drilled horizontals reach is likely its measured depth
    drilled_hz = sorted(x[6] for x in rows if x[7] == "horizontal" and x[6])
    cap = drilled_hz[int(len(drilled_hz) * 0.99)] * PERMIT_SLACK if drilled_hz else None
    cols: dict = {k: [] for k in ("api8", "sx", "sy", "bx", "by", "z0", "zd", "kind", "year")}
    kinds = {k: 0 for k in KINDS}
    for api8, sx, sy, bx, by, z0, depth, kind, year, horiz in rows:
        if kind == "permitted" and horiz and cap and depth and depth > cap:
            set_aside["permit_deeper_than_drilled"] += 1
            depth = None
        if not depth:
            kind, depth = "location", 0.0
        kinds[kind] += 1
        for k, v in (("api8", api8), ("sx", round(sx)), ("sy", round(sy)), ("bx", round(bx)), ("by", round(by)),
                     ("z0", round(z0)), ("zd", round(z0 - depth)), ("kind", KINDS.index(kind)), ("year", year)):
            cols[k].append(v)
    names = {}
    try:
        from . import alerts

        names = alerts.county_names()
    except Exception:  # noqa: BLE001
        names = {}
    return {
        "code": code,
        "county": names.get(code, code),
        "frame": {"lat0": lat0, "lon0": lon0},
        "bores": len(cols["api8"]),
        "kinds": dict(zip(KINDS, [kinds[k] for k in KINDS])),
        "kind_names": list(KINDS),
        "columns": cols,
        "elevation": {"median_filed_ft": ground, "bores_without_their_own": no_elev,
                      "filings_set_aside": odd_elev},
        "depths_set_aside": {**set_aside, "why": "drawn as locations only: a horizontal's depth at or past its heel's "
                             f"measured depth (a measured depth); a depth at or above nought or past "
                             f"{MAX_DEPTH_FT:,.0f} ft; a horizontal permit deeper than {PERMIT_SLACK:g} times what the "
                             "county's drilled horizontals reach (99th percentile), likely its measured depth"},
        "said_as": "overview sticks: each bore from its surface location straight down to its depth, then straight "
        "to its bottom-hole spot; where the wells are and how deep and long they run, not their paths",
        "store": store.as_of(),
    }

"""The Railroad Commission's oil and gas well tests near a tract — the water the wells reported on their test days, read at
render time and said on the `produced_water_tests` site line, the first row of the oilfield lens's disposal part.

    tests  data/water/well_tests.json.gz (build_well_tests.py): each completion's latest Form W-10 (oil well) or G-10
           (gas well) of the 24 months to its file's own date — oil or gas, the test date, whether it reported
           production, was shut in or neither, the water and the oil or condensate of its test day — at its well,
           joined to its API number through the Full Wellbore file

The line counts, within 5 and 10 mi of the centroid, the completions that reported production on their latest test and
the barrels of water a day they reported between them, the oil wells' and the gas wells' each; the median a completion;
the water's share of the liquids they made on those days; the largest single test; and the completions reported shut in.
It says what span of dates the tests fall in. Where the store is not built, or no completion of the 24 months lies
within 10 mi, it says nothing.

WHAT IT IS NOT. A test-day rate is one day's production as the operator reported it: not an annual volume, not the
well's rate since, and not water anyone sells or has to spare. An oil lease's only producing well and a gas well at or
under 100 MCF a day may file no test, so the counts are a floor. No operator, lease or well name is read.
"""
from __future__ import annotations

import functools
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "well_tests.json.gz")
MILE_M = 1609.344
RADII_MI = (5.0, 10.0)
OIL, GAS = 0, 1
PRODUCING, SHUT_IN = 0, 1
W10_WATER_MAX = 9999     # a W-10's daily water has four digits: a test at 9,999 made at least that


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {column: numpy array}); ({}, {}) without the store."""
    if not os.path.exists(PATH):
        return {}, {}
    import numpy as np
    d = packedrows.load(PATH, "api", "lat", "lon", "placed", "kind", "test", "state", "water", "liquid", "gas",
                        numbers=True)
    meta = d.get("meta") or {}
    s = float(meta.get("position_scale") or 1e8)
    cols = {"lat_deg": np.asarray(d.get("lat", []), dtype=np.float64) / s,
            "lon_deg": np.asarray(d.get("lon", []), dtype=np.float64) / s,
            "kind": packedrows.whole(d.get("kind", []), np.int8),
            "test": packedrows.whole(d.get("test", []), np.int32),
            "state": packedrows.whole(d.get("state", []), np.int8),
            "water": packedrows.whole(d.get("water", []), np.int64),
            "liquid": packedrows.whole(d.get("liquid", []), np.int64)}
    return meta, cols


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def within(lat, lon, radius_m: float):
    """(indices, metres) of the completions inside the radius; None without the store or a point."""
    m, c = _load()
    if not m:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    import numpy as np
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN          # a box that always reaches the ring (round 7, step 62)
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    box = np.nonzero((np.abs(c["lat_deg"] - la) <= dlat) & (np.abs(c["lon_deg"] - lo) <= dlon))[0]
    if not len(box):
        return box, np.asarray([], dtype=float)
    dist = pointgrid.distances_m(la, lo, c["lat_deg"][box], c["lon_deg"][box])   # along the GRS80 ellipsoid
    keep = dist < radius_m
    return box[keep], dist[keep]


def summary(lat, lon) -> dict | None:
    """{as_of, tests: [first, last], rings: {5.0: {...}, 10.0: {...}}} for the completions within 10 mi; None without
    the store or a point, or with none within 10 mi."""
    m, c = _load()
    hit = within(lat, lon, max(RADII_MI) * MILE_M)
    if hit is None:
        return None
    idx, dist = hit
    if not len(idx):
        return None
    import numpy as np
    out: dict = {"as_of": str(m.get("as_of") or ""), "rings": {}}
    for r in RADII_MI:
        sel = idx[dist < r * MILE_M]
        kind, state, water, liquid = c["kind"][sel], c["state"][sel], c["water"][sel], c["liquid"][sel]
        prod = state == PRODUCING
        w = water[prod]
        ring = {"completions": int(len(sel)), "producing": int(prod.sum()), "shut_in": int((state == SHUT_IN).sum()),
                "oil": int((prod & (kind == OIL)).sum()), "gas": int((prod & (kind == GAS)).sum()),
                "water": int(w.sum()), "water_oil": int(water[prod & (kind == OIL)].sum()),
                "water_gas": int(water[prod & (kind == GAS)].sum()),
                "liquid_tenths": int(liquid[prod].sum()),
                "median": float(np.median(w)) if len(w) else None, "largest": int(w.max()) if len(w) else None,
                "at_ceiling": int((prod & (kind == OIL) & (water >= W10_WATER_MAX)).sum()),
                "tests": [int(c["test"][sel].min()), int(c["test"][sel].max())] if len(sel) else None}
        tot = ring["water"] + ring["liquid_tenths"] / 10
        ring["water_share"] = ring["water"] / tot if tot else None
        out["rings"][r] = ring
    return out


def _n(k: int, one: str, many: str) -> str:
    return f"{k:,} {one if k == 1 else many}"


def _month(v: int) -> str:
    s = f"{int(v):08d}"
    return f"{s[:4]}-{s[4:6]}"


def _med(v: float) -> str:
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"


def _ring(r: float, g: dict, first: bool) -> str:
    """One ring: the producing completions' water (the first ring says what the figure is, the second only the numbers)."""
    shut = (f"; {_n(g['shut_in'], 'more completion was', 'more completions were')} reported shut in" if g["producing"]
            else f"; {_n(g['shut_in'], 'completion was', 'completions were')} reported shut in") if g["shut_in"] else ""
    if not g["producing"]:
        return f"within {r:g} mi, no completion reported production on its latest test{shut}"
    both = g["oil"] and g["gas"]
    who = (_n(g["producing"], "completion", "completions") if both
           else _n(g["producing"], "oil well", "oil wells") if g["oil"] else _n(g["producing"], "gas well", "gas wells"))
    if not g["water"]:
        return f"within {r:g} mi, {who} reported production and no water on {'its' if g['producing'] == 1 else 'their'} latest test{shut}"
    what = " barrels of water a day between them on their latest tests" if first else ""
    gas_w = f"{g['water_gas']:,}" if g["water_gas"] else "none"
    oil_w = f"{g['water_oil']:,}" if g["water_oil"] else "none"
    split = (f" ({_n(g['oil'], 'oil well', 'oil wells')}, {oil_w}; {_n(g['gas'], 'gas well', 'gas wells')}, {gas_w})"
             if both else "")
    big = f" and the largest {g['largest']:,}" if g["producing"] > 1 else ""
    share = f", {round(100 * g['water_share']):d} percent of the liquids they made" if g["water_share"] is not None else ""
    ceil = (f" ({_n(g['at_ceiling'], 'test', 'tests')} at 9,999, the most a W-10 records, so at least that)"
            if g["at_ceiling"] else "")
    return (f"within {r:g} mi, {who} reported {g['water']:,}{what}{split}, a median of {_med(g['median'])} a well{big}"
            f"{ceil}{share}{shut}")


def clause(lat, lon) -> str | None:
    s = summary(lat, lon)
    if not s:
        return None
    rings = "; ".join(_ring(r, s["rings"][r], i == 0) for i, r in enumerate(RADII_MI))
    t = s["rings"][max(RADII_MI)]["tests"]
    span = f"; the tests dated {_month(t[0])} to {_month(t[1])}" if t else ""
    m0 = meta()
    return (f"produced water on test: the Railroad Commission's oil and gas well tests (its W-10 and G-10 files of "
            f"{s['as_of'] or 'undated'}, read {m0.get('retrieved') or 'undated'}), each completion's latest of the 24 "
            f"months — {rings}{span} — a test-day rate is one day's production as the operator reported it on Form "
            "W-10 or G-10: not an annual volume and not water anyone sells, and an oil lease's only producing well or a "
            "gas well at or under 100 MCF a day may file no test")

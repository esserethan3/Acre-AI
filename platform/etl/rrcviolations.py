"""The Railroad Commission's inspection violations at oil and gas wells near a tract — read at render time and said on the
`oilfield_violations` site line, in the oilfield lens's disposal part.

    violations  data/water/rrc_violations.json.gz (build_violations.py): every violation RRC's inspectors found at a well
                since August 2015, from the Oil/ICE violations file — the rule and its group, the date first found,
                whether a backcheck found it corrected, whether it was classed major, the last enforcement action — at its
                well

The line counts, within 2 and 5 mi of the centroid, the violations and the wells they were found at, how many were found
in the five years to the file's date, how many under each group of rules (waste and pits, spill cleanup, plugging,
casing and well control, disposal and injection wells, and the rest), how many a backcheck found not corrected, and how
many were classed major or sent to the state's plugging or cleanup programs. Where the store is not built, or no
violation lies within 5 mi, it says nothing.

WHAT IT IS NOT. A violation is an inspector's finding at a well, certified on RRC's technical review: not contamination
found in groundwater, and a finding since corrected stays on file. A lease's or facility's violation with no well named
is not placed. No operator, lease or well name is read.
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
PATH = os.path.join(ROOT, "data", "water", "rrc_violations.json.gz")
MILE_M = 1609.344
RADII_MI = (2.0, 5.0)
RECENT_YEARS = 5
WORDS = ("waste and pit", "spill cleanup", "plugging", "casing and well-control", "disposal and injection well", "other")
STATE_PROGRAMS = ("Referred to State-Managed Plugging", "Referred to State-Managed Cleanup Program")


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {column: numpy array}); ({}, {}) without the store."""
    if not os.path.exists(PATH):
        return {}, {}
    import numpy as np
    d = packedrows.load(PATH, "api", "lat", "lon", "placed", "group", "rule", "found", "backcheck", "major", "action",
                        "action_date", numbers=True)
    meta = d.get("meta") or {}
    s = float(meta.get("position_scale") or 1e8)
    cols = {"api": packedrows.whole(d.get("api", []), np.int64),
            "lat_deg": np.asarray(d.get("lat", []), dtype=np.float64) / s,
            "lon_deg": np.asarray(d.get("lon", []), dtype=np.float64) / s,
            "group": packedrows.whole(d.get("group", []), np.int8),
            "found": packedrows.whole(d.get("found", []), np.int32),
            "backcheck": packedrows.whole(d.get("backcheck", []), np.int8),
            "major": packedrows.whole(d.get("major", []), np.int8),
            "action": packedrows.whole(d.get("action", []), np.int16)}
    return meta, cols


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def within(lat, lon, radius_m: float):
    """(indices, metres) of the violations inside the radius; None without the store or a point."""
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
    """{as_of, since, rings: {2.0: {...}, 5.0: {...}}}; None without the store or a point, or with none within 5 mi."""
    m, c = _load()
    hit = within(lat, lon, max(RADII_MI) * MILE_M)
    if hit is None:
        return None
    idx, dist = hit
    if not len(idx):
        return None
    import numpy as np
    asof = str(m.get("as_of") or "")
    since = int(f"{int(asof[:4]) - RECENT_YEARS:04d}{asof[5:7]}{asof[8:10]}") if len(asof) >= 10 else 0
    actions = list(m.get("actions") or [])
    state = [i for i, a in enumerate(actions) if a in STATE_PROGRAMS]
    out: dict = {"as_of": asof, "since": since, "rings": {}}
    for r in RADII_MI:
        sel = idx[dist < r * MILE_M]
        g = c["group"][sel]
        out["rings"][r] = {"violations": int(len(sel)), "wells": int(len(np.unique(c["api"][sel]))),
                           "recent": int((c["found"][sel] > since).sum()) if since else 0,
                           "groups": [int((g == k).sum()) for k in range(len(WORDS))],
                           "not_corrected": int((c["backcheck"][sel] == 0).sum()),
                           "major": int(c["major"][sel].sum()),
                           "state_programs": int(np.isin(c["action"][sel], state).sum()) if state else 0}
    return out


def _n(k: int, one: str, many: str) -> str:
    return f"{k:,} {one if k == 1 else many}"


def _ring(r: float, g: dict, first: bool) -> str:
    if not g["violations"]:
        return f"within {r:g} mi, none"
    n, k = g["violations"], g["recent"]
    span = f"in the {RECENT_YEARS} years to the file's date"
    when = (f"found {span}" if n == 1 and k else f"found before the {RECENT_YEARS} years to the file's date" if n == 1
            else f"all of them {span}" if k == n else f"none of them {span}" if not k else f"{k:,} of them {span}")
    head = f"within {r:g} mi, {_n(n, 'violation', 'violations')} at {_n(g['wells'], 'well', 'wells')}, {when}"
    if first:
        parts = [f"{x:,} {w}" for x, w in zip(g["groups"], WORDS) if x]
        head += ": by rule, " + (", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0])
    tail = []
    if g["not_corrected"]:
        tail.append(f"{g['not_corrected']:,} found not corrected on a backcheck")
    if g["major"]:
        tail.append(f"{g['major']:,} classed major")
    if g["state_programs"]:
        tail.append(f"{g['state_programs']:,} sent to the state's plugging or cleanup programs")
    return head + ("; " + ", ".join(tail) if tail else "")


def clause(lat, lon) -> str | None:
    s = summary(lat, lon)
    if not s:
        return None
    rings = "; ".join(_ring(r, s["rings"][r], i == 0) for i, r in enumerate(RADII_MI))
    m0 = meta()
    return (f"inspection violations on file: the Railroad Commission's inspectors' findings at oil and gas wells since "
            f"August 2015 (its Oil/ICE violations file of {s['as_of'] or 'undated'}, read {m0.get('retrieved') or 'undated'})"
            f" — {rings} — a violation is an inspector's finding at a well, certified on RRC's review: not contamination "
            "found in water, a finding since corrected stays on file, and a lease's or facility's with no well named is "
            "not counted")

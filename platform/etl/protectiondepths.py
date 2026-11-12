"""The Railroad Commission's usable-quality water protection depths near a tract, well by well — read at render time and
said first on the `usable_water_bound` site line, ahead of the bound from surface casing.

    depths   data/water/protection_depths.json.gz (build_protection_depths.py): each well's WBFRESH intervals from RRC's
             Full Wellbore file — the depth to which usable-quality water must be protected (every interval in the file
             runs from the surface), the date of the letter that set it, and whether field rules apply — placed at the
             well's surface hole, else its bottom spot

The line reports the wells within 2 mi that carry a depth: how many, the depth to which usable-quality water must be
protected at them (the median and range across the wells, and the nearest's), the letters' years and how many wells
field rules govern. A well's depth is its latest letter's: the file keeps a well's letters side by side, and at 3,614 of
the 13,993 placed wells holding more than one depth (the file of 2026-11-07) a later letter set it shallower than an
earlier one did. A well whose letters carry no date (9,011) gives its deepest. Where the store is not built, or no such well lies within 2 mi, it says
nothing and the casing bound stands alone.

against_casing() tests that bound well by well: of the wells within 2 mi with a surface shoe on record, those that also
carry a protection depth, and where it lies against the shoe. Across Texas, of the 119,440 wells completed since 2014 with
both, the depth lies within the 200 ft above the shoe at 64,479 (54.0 percent), below the shoe at 13,767 (11.5) and more
than 200 ft above it at 41,194 (34.5).

plugs_clause() reads the store's second table (protection-depths-4, its flags since protection-depths-5): each plugged
well bore's latest W-3 plugging record in the Full Wellbore file, a bore its own records say is gone (marked plugged, a
date plugged on file and no filing of its after that date: build_oil_production.gone_from, the rule the production
index and the wells store use), the depth of usable water it gives ("THE MAXIMUM DEPTH OF USABLE WATER IN THE BORE")
and the plugs it reports, each a top (measured where given, else calculated) and a bottom. Of the bores within 2 mi
whose W-3 gives the depth within the bore's own total depth, the line counts those reporting a plug across it (a top at
or above it and a bottom at or below it, in that order), those with a plug whose depth is not given, or given out of
order, that could lie across it, and those whose plugs lie above and below it with none across, all above it or all
below it; it names the nearest with none across it, and counts apart a depth the W-3 gives below the bore's own total
depth. Of all those bores it says how many were plugged with state funds, the W-3 giving the number RRC's guide says
"IS ASSIGNED TO EACH LEASE THAT IS PLUGGED WITH STATE FUNDS", and how many report non-drillable material left in the
hole.

WHAT IT IS NOT. A protection depth is what the letter of its date found for that well: not today's determination (a later
letter can change it, and RRC's Permian Basin Disposal Well Review says a determination can deepen after a well is
drilled), not the base of fresh water, and not a measurement of the aquifer. A W-3 is the operator's report of the plugs
set, not a test of them, and its usable-water depth is its own, which can differ from a letter's. No operator or lease
is read.
"""
from __future__ import annotations

import functools
import gzip
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pointgrid                                                           # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "protection_depths.json.gz")
MILE_M = 1609.344
RADIUS_MI = 2.0
RULE_FT = 200


def depth_of(intervals: list) -> int:
    """A well's protection depth: the deepest bottom of its latest dated letter, else its deepest bottom."""
    dated = [iv for iv in intervals if iv[2]]
    if dated:
        last = max(iv[2] for iv in dated)
        return max(iv[1] for iv in dated if iv[2] == last)
    return max(iv[1] for iv in intervals)


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {column: numpy array}) — api (sorted), lat and lon in degrees, depth, the letters' first and last years (0
    where none is dated) and field rules (1 where any interval says they apply); ({}, {}) without the store."""
    if not os.path.exists(PATH):
        return {}, {}
    import numpy as np
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh) or {}
    s = float((d.get("meta") or {}).get("position_scale") or 1e5)        # the store's own unit: 10^5 unless it says
    rows = [(a, la, lo, iv) for a, la, lo, iv in zip(d.get("api") or [], d.get("lat") or [], d.get("lon") or [],
                                                     d.get("intervals") or []) if iv]
    rows.sort(key=lambda r: r[0])
    years = [[int(x[2][:4]) for x in iv if x[2]] for _a, _la, _lo, iv in rows]
    cols = {"api": np.asarray([r[0] for r in rows], dtype=np.int64),
            "lat_deg": np.asarray([r[1] for r in rows], dtype=np.float64) / s,   # float64: the eighth decimal kept
            "lon_deg": np.asarray([r[2] for r in rows], dtype=np.float64) / s,
            "depth": np.asarray([depth_of(r[3]) for r in rows], dtype=np.int32),
            "y0": np.asarray([min(y) if y else 0 for y in years], dtype=np.int16),
            "y1": np.asarray([max(y) if y else 0 for y in years], dtype=np.int16),
            "rules": np.asarray([1 if any(x[3] for x in r[3]) else 0 for r in rows], dtype=np.int8)}
    return d.get("meta") or {}, cols


# A plugged bore's plugs against the usable-water depth its W-3 gives (classes of _plug_class).
NO_DEPTH, ACROSS, AROUND, ABOVE, BELOW, MAYBE, DEEPER = 0, 1, 2, 3, 4, 5, 6
STATE_FUNDED, MATERIAL_LEFT = 1, 2        # the W-3's flags the builder keeps (build_protection_depths._flags)


def _plug_class(depth, td, plugs) -> int:
    """Where a bore's plugs lie against the usable-water depth its W-3 gives. ACROSS where a plug with both depths in
    order (its top at or above its bottom) lies across it, top at or above it and bottom at or below it; else MAYBE
    where a plug with a depth not given, or given out of order, could lie across it; else AROUND where the plugs lie
    above it and below it, ABOVE or BELOW where they all lie on one side. DEEPER where the depth lies below the bore's
    own total depth on the same W-3, so that no plug in the bore could reach it; NO_DEPTH without a depth."""
    if not depth:
        return NO_DEPTH
    if td and depth > td:
        return DEEPER
    across = maybe = above = below = False
    for top, bottom in plugs:
        if top is not None and bottom is not None:
            lo, hi = min(top, bottom), max(top, bottom)
            if lo <= depth <= hi:
                if top <= bottom:
                    across = True
                else:
                    maybe = True                      # a top reported below its bottom, the two around the depth
            elif hi < depth:
                above = True
            else:
                below = True
        elif bottom is not None:
            if bottom < depth:
                above = True
            else:
                maybe = True                          # only a bottom, at or below the depth: its top could be above it
        elif top is not None:
            if top > depth:
                below = True
            else:
                maybe = True                          # only a top, at or above the depth: its bottom could be below it
        else:
            maybe = True                              # neither depth given
    if across:
        return ACROSS
    if maybe:
        return MAYBE
    return AROUND if above and below else ABOVE if above else BELOW


@functools.lru_cache(maxsize=1)
def _plugged():
    """({column: numpy array}, records) of the store's plugged table — api, lat and lon in degrees, the W-3's usable-water
    depth (0 where it gives none), the class of the plugs against it and the W-3's flags (0 where it gives none), beside
    each bore's [date, depth, total depth, plugs, and its flags where either holds]; ({}, []) without the table (a store
    built before protection-depths-3)."""
    if not os.path.exists(PATH):
        return {}, []
    import numpy as np
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        d = json.load(fh) or {}
    t = d.get("plugged") or {}
    if not t.get("api"):
        return {}, []
    sc = float((d.get("meta") or {}).get("position_scale") or 1e5)
    recs = t["record"]
    cols = {"api": np.asarray(t["api"], dtype=np.int64),
            "lat_deg": np.asarray(t["lat"], dtype=np.float64) / sc, "lon_deg": np.asarray(t["lon"], dtype=np.float64) / sc,
            "uw": np.asarray([r[1] or 0 for r in recs], dtype=np.int32),
            "cls": np.asarray([_plug_class(r[1], r[2], r[3]) for r in recs], dtype=np.int8),
            "flags": np.asarray([r[4] if len(r) > 4 else 0 for r in recs], dtype=np.int8)}
    return cols, recs


def reload() -> None:
    _load.cache_clear()
    _plugged.cache_clear()


def meta() -> dict:
    return _load()[0]


def within(lat, lon, radius_m: float):
    """(indices, metres) of the wells inside the radius, nearest first; None without the store or a point."""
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
    idx, dist = box[keep], dist[keep]
    order = np.argsort(dist, kind="stable")
    return idx[order], dist[order]


def depths(apis):
    """Each API's protection depth on file, 0 where the store holds none (a numpy array as long as apis); None without
    the store."""
    m, c = _load()
    if not m:
        return None
    import numpy as np
    a = np.asarray(apis, dtype=np.int64)
    out = np.zeros(len(a), dtype=np.int32)
    if not len(a) or not len(c["api"]):
        return out
    at = np.clip(np.searchsorted(c["api"], a), 0, len(c["api"]) - 1)
    hit = c["api"][at] == a
    out[hit] = c["depth"][at[hit]]
    return out


def summary(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{n, median, shallowest, deepest, letters: [first, last] or None, field_rules: n, nearest: {api, mi, base}} for the wells
    within the radius carrying a depth; None without the store or a point, or with no such well."""
    hit = within(lat, lon, radius_mi * MILE_M)
    if hit is None:
        return None
    idx, dist = hit
    if not len(idx):
        return None
    import numpy as np
    _m, c = _load()
    dep, y0, y1 = c["depth"][idx], c["y0"][idx], c["y1"][idx]
    dated = y0 > 0
    i0 = int(idx[0])
    med = float(np.median(dep))
    return {"n": int(len(idx)), "median": int(med) if med == int(med) else med, "shallowest": int(dep.min()),
            "deepest": int(dep.max()),
            "letters": [str(int(y0[dated].min())), str(int(y1[dated].max()))] if dated.any() else None,
            "field_rules": int(c["rules"][idx].sum()),
            "nearest": {"api": int(c["api"][i0]), "mi": float(dist[0]) / MILE_M, "base": int(c["depth"][i0])}}


def against_casing(apis, shoes) -> dict | None:
    """Where each well's protection depth on file lies against its surface shoe: {n, within, below, above} — within the
    200 ft above the shoe, below the shoe, more than 200 ft above it — over the wells that carry one; None without the
    store or with none of them on file."""
    dep = depths(apis)
    if dep is None:
        return None
    import numpy as np
    sh = np.asarray(shoes, dtype=np.int64)
    on = dep > 0
    if not on.any():
        return None
    d, s = dep[on], sh[on]
    return {"n": int(on.sum()), "within": int(((d >= s - RULE_FT) & (d <= s)).sum()), "below": int((d > s).sum()),
            "above": int((d < s - RULE_FT).sum())}


def _ft(v) -> str:
    return f"{int(round(v)):,} ft"


def _api(a: int) -> str:
    s = f"{a:08d}"
    return f"42-{s[:3]}-{s[3:]}"


def clause(lat, lon) -> str | None:
    s = summary(lat, lon)
    if not s:
        return None
    n, nb, m0 = s["n"], s["nearest"], meta()
    if n == 1:
        depth = f"to {_ft(nb['base'])} there"
    else:
        depth = (f"to a median {_ft(s['median'])} ({_ft(s['shallowest'])[:-3]}–{_ft(s['deepest'])} across the wells), the "
                 f"nearest, API {_api(nb['api'])} at {nb['mi']:.1f} mi, to {_ft(nb['base'])}")
    lt = s["letters"]
    dated = "" if not lt else f"; letters dated {lt[0]}" if lt[0] == lt[1] else f"; letters dated {lt[0]}–{lt[1]}"
    whose = "each well's latest letter" if n > 1 else "its latest letter"
    rules = (f"; field rules apply at {s['field_rules']:,} of them" if n > 1 and s["field_rules"] else
             "; field rules apply there" if s["field_rules"] else "")
    return (f"usable-water protection on file: {n:,} well{'s' if n != 1 else ''} within {RADIUS_MI:g} mi of the centroid "
            f"carr{'y' if n != 1 else 'ies'} the Railroad Commission's protection depths (the Full Wellbore file's WBFRESH "
            f"segment, read {m0.get('retrieved') or 'undated'}): usable-quality water to be protected {depth} ({whose}"
            f"{dated}){rules} — what each letter found for its well: not today's determination, which a later letter can "
            "change, and not the base of fresh water")


def plugs_summary(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{n, across, around, above, below, maybe, deeper, state_funded, material_left, nearest: {api, mi, date, depth,
    plugs} or None} over the plugged well bores within the radius whose W-3 gives a usable-water depth, n those whose
    depth lies within the bore and deeper the others; state_funded and material_left how many of all of them carry each
    of the W-3's flags; the nearest is the nearest with no plug across it (around, above or below). None without the
    table or a point, or with no such bore."""
    c, recs = _plugged()
    if not c:
        return None
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(la) and math.isfinite(lo)):
        return None
    import numpy as np
    radius_m = radius_mi * MILE_M
    dlat = radius_m / pointgrid.M_PER_DEG_LAT_MIN
    dlon = radius_m / (111_320.0 * max(0.2, math.cos(math.radians(la))))
    box = np.nonzero((np.abs(c["lat_deg"] - la) <= dlat) & (np.abs(c["lon_deg"] - lo) <= dlon) & (c["uw"] > 0))[0]
    if not len(box):
        return None
    dist = pointgrid.distances_m(la, lo, c["lat_deg"][box], c["lon_deg"][box])
    keep = dist < radius_m
    idx, dist = box[keep], dist[keep]
    if not len(idx):
        return None
    order = np.argsort(dist, kind="stable")
    idx, dist = idx[order], dist[order]
    cls = c["cls"][idx]
    out = {"n": int((cls != DEEPER).sum()), "across": int((cls == ACROSS).sum()), "around": int((cls == AROUND).sum()),
           "above": int((cls == ABOVE).sum()), "below": int((cls == BELOW).sum()), "maybe": int((cls == MAYBE).sum()),
           "deeper": int((cls == DEEPER).sum()), "nearest": None}
    fl = c["flags"][idx]
    out["state_funded"] = int(((fl & STATE_FUNDED) > 0).sum())
    out["material_left"] = int(((fl & MATERIAL_LEFT) > 0).sum())
    miss = np.nonzero((cls == AROUND) | (cls == ABOVE) | (cls == BELOW))[0]
    if len(miss):
        i = int(idx[miss[0]])
        r = recs[i]
        out["nearest"] = {"api": int(c["api"][i]), "mi": float(dist[miss[0]]) / MILE_M, "date": r[0], "depth": r[1],
                          "plugs": [list(p) for p in r[3]]}
    return out


def plug_records(apis) -> dict:
    """{api8: (class, [date, depth, total depth, plugs])} for those of the API numbers (eight digits) whose latest W-3 the
    plugged table holds, the class as _plug_class gives it; {} without the table."""
    c, recs = _plugged()
    if not c or not len(c["api"]):
        return {}
    import numpy as np
    want = [str(a) for a in apis if str(a).isdigit()]
    if not want:
        return {}
    a = np.asarray([int(x) for x in want], dtype=np.int64)
    at = np.clip(np.searchsorted(c["api"], a), 0, len(c["api"]) - 1)
    return {f"{int(x):08d}": (int(c["cls"][i]), recs[int(i)]) for x, i in zip(a, at) if int(c["api"][i]) == int(x)}


def _and(xs: list) -> str:
    return ", ".join(xs[:-1]) + " and " + xs[-1] if len(xs) > 1 else xs[0] if xs else ""


def _plug_text(plugs: list) -> str:
    """The plugs as reported: those with both depths in order first, 'a–b' each in the file's order ('a' where the two
    are one depth); then each with a depth not given or given out of order, said so."""
    ok = [f"{top:,}" if top == bottom else f"{top:,}–{bottom:,}" for top, bottom in plugs
          if top is not None and bottom is not None and top <= bottom]
    other = []
    for top, bottom in plugs:
        if top is not None and bottom is not None and top > bottom:
            other.append(f"one with its top ({top:,} ft) reported below its bottom ({bottom:,} ft)")
        elif top is None and bottom is not None:
            other.append(f"one with only its bottom given ({bottom:,} ft)")
        elif bottom is None and top is not None:
            other.append(f"one with only its top given ({top:,} ft)")
        elif top is None and bottom is None:
            other.append("one with neither depth given")
    text = f"{_and(ok)} ft" if ok else ""
    if other:
        text = f"{text}, and {_and(other)}" if text else _and(other)
    return text or "none with a depth"


def plugs_clause(lat, lon) -> str | None:
    s = plugs_summary(lat, lon)
    if not s:
        return None
    n, d, m0, nb = s["n"], s["deeper"], meta(), s["nearest"]
    deeper = (f"; {d:,}{' more' if n else ''} give{'s' if d == 1 else ''} a usable-water depth below the bore's own "
              "total depth on the same W-3, not read against the plugs") if d else ""
    if not n:
        said = ""
    elif n == 1:
        said = "; " + next(say for k, say in (("across", "it reports a plug across that depth"),
                                              ("maybe", "a plug it reports with a depth not given, or given out of "
                                               "order, could lie across that depth"),
                                              ("around", "its plugs lie above and below that depth and none across it"),
                                              ("above", "every plug it reports lies above that depth"),
                                              ("below", "every plug it reports lies below that depth")) if s[k])
    else:
        parts = [f"{s['across']:,} report{'s' if s['across'] == 1 else ''} a plug across that depth"]
        for k, say in (("around", "the plugs lie above and below it and none across it"),
                       ("above", "every plug lies above it"), ("below", "every plug lies below it"),
                       ("maybe", "a plug with a depth not given, or given out of order, could lie across it")):
            if s[k]:
                parts.append(f"at {s[k]:,} {say}")
        said = "; of them " + "; ".join(parts)
    near = ""
    if nb:
        when = f", plugged {nb['date']}," if nb["date"] else ""
        near = (f"; {'it is' if n == 1 else 'the nearest with none across it is'} API {_api(nb['api'])} at "
                f"{nb['mi']:.1f} mi{when} giving usable water to {_ft(nb['depth'])} and plugs at {_plug_text(nb['plugs'])}")
    tot = n + d
    fl = []
    for k, said_k in (("state_funded", lambda x: f"{'was' if x == 1 else 'were'} plugged with state funds (a state-funded "
                                                  f"plugging number on {'its' if x == 1 else 'each'} W-3)"),
                      ("material_left", lambda x: f"report{'s' if x == 1 else ''} non-drillable material left in the hole")):
        x = s.get(k) or 0
        if x:
            fl.append(f"{'it' if tot == 1 else f'{x:,} of these {tot:,}'} {said_k(x)}")
    flags = ("; " + "; ".join(fl)) if fl else ""
    count = (f"{n:,} plugged well bore{'s' if n != 1 else ''} within {RADIUS_MI:g} mi of the centroid "
             f"carr{'y' if n != 1 else 'ies'}") if n else f"no plugged well bore within {RADIUS_MI:g} mi of the centroid carries"
    return (f"plugs on file: {count} a W-3 plugging record in the Full Wellbore file (segments 14 and 16, read "
            f"{m0.get('retrieved') or 'undated'}) giving the depth of usable water within the bore and the plugs set"
            f"{said}{near}{deeper}{flags} — each its latest W-3, the operator's report of the plugs set and not a test of "
            "them, its usable-water depth its own, which can differ from a letter's")


def casing_clause(t: dict | None) -> str:
    """The well-by-well test of the casing bound, as a clause to follow it ('' with nothing to test)."""
    if not t or not t.get("n"):
        return ""
    n = t["n"]
    if n == 1:
        where = ("within the 200 ft above its shoe" if t["within"] else "below its shoe" if t["below"]
                 else "more than 200 ft above its shoe")
        return f"; tested well by well, 1 of these wells carries a protection depth on file, and it lies {where}"
    return (f"; tested well by well, {n:,} of these wells carry a protection depth on file: within the 200 ft above the "
            f"shoe at {t['within']:,}, below the shoe at {t['below']:,} and more than 200 ft above it at {t['above']:,}")

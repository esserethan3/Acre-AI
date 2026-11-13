"""The Railroad Commission's usable-quality water protection depths near a tract, well by well — read at render time and
said first on the `usable_water_bound` site line, ahead of the bound from surface casing.

    depths   data/water/protection_depths.json.gz (build_protection_depths.py): each well's WBFRESH intervals from RRC's
             Full Wellbore file — the depth to which usable-quality water must be protected (every interval in the file
             runs from the surface), the date of the letter that set it, and whether field rules apply — placed at the
             well's surface hole, else its own position in the file (segment 13, since protection-depths-6), else its
             bottom spot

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
hole. Then it reads the same plugs against the protection depth the store's letters give each plugged bore within 2 mi
that has one (the WBFRESH table's own, depth_of: its latest dated letter's), whatever depth its W-3 gives or none, by
the same rule, with the same counts and the nearest with none across the letter's depth.

Since protection-depths-7 (2026-11-13) the W-3's usable-water zones are read too: up to four, each "THE DEPTH OF THE
TOP OF USABLE WATER ZONE" and "THE DEPTH OF THE BOTTOM OF USABLE WATER ZONE" (WB-PLUG-UWQP). Each zone whose bottom is
given, at or below its top, is read against the bore's plugs by the same rule, at its bottom, the base of the zone: a
plug across it, one that could be, plugs around it, above it or below it, or a bottom below the bore's own total
depth. The line counts the zones of the plugged bores within 2 mi, those a plug lies across the base of and those none
does, with the nearest bore with such a zone; a W-3 that lists zones and gives no usable-water depth is read for its
zones alone.

h15_clause() reads the store's third table (protection-depths-8, 2026-11-13): each well bore's most current H-15
report that gives a base of usable water (segment 23: WB-H15-BASE-USABLE-WATER, "The bottom of the deepest usable water
in the bore area. This is determined by the Texas Water Commission."), with its test date and type and, for a fluid
level test, the top of fluid it found. Of the bores within 2 mi it gives how many, the median base and its range, how
many carry no protection letter in the WBFRESH table, the nearest, and of those whose report gives the top of fluid how
many found it above the base. A base deeper than the deepest bottom any letter in the file gives is not kept (the
builder's h15_base_cap_ft).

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
import re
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


# The builder writes the store as json.dump({"meta": ..., its columns ..., "plugged": ..., "h15": ...}) with no spaces:
# its metadata first, then the WBFRESH columns, the plugged table and last the h15 table. Each table is read from its
# own part of the text, so a reader of one does not parse the others (the plugged table is half of it and the h15 table
# an eighth, and the store is parsed again after each cache is cleared); a store laid out any other way is parsed whole
# (2026-11-13).
_HEAD = re.compile(r'\{\s*"meta"\s*:\s*')
_TAIL = ',"plugged":'
_H15 = ',"h15":'                  # the third table, after the plugged one (protection-depths-8)
H15_KIND = {"F": "a fluid level test", "M": "a mechanical integrity test"}      # WB-H15-TYPE-TEST-FLAG, as the guide
H15_HOW = {"W": "wire line test", "S": "sonic survey", "V": "visual test",       # WB-H15-FLUID-TEST-FLAG: W, S
           "O": "another kind of test"}                                         # and V as the guide, O its "Other"


def _text() -> str:
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        return fh.read()


def _meta_at_head(t: str) -> dict | None:
    """The metadata block where the text opens with it, else None."""
    m = _HEAD.match(t)
    if m:
        try:
            v, _end = json.JSONDecoder().raw_decode(t, m.end())
        except ValueError:
            return None
        if isinstance(v, dict):
            return v
    return None


def _without_plugged(t: str) -> dict:
    """The store, its plugged table left unread where it stands last: the text before its key, closed, is the rest."""
    i = t.rfind(_TAIL)
    if i > 0 and t.endswith("}") and _HEAD.match(t):
        try:
            d = json.loads(t[:i] + "}")
        except ValueError:
            d = None
        if isinstance(d, dict) and "plugged" not in d:
            return d
    d = json.loads(t) or {}
    d.pop("plugged", None)
    return d


def _plugged_part(t: str) -> tuple[dict, dict]:
    """(the store's metadata, its plugged table), the table read alone where it stands last: its value ends where the
    store's closing brace begins."""
    i, meta = t.rfind(_TAIL), _meta_at_head(t)
    if i > 0 and meta is not None:
        try:
            v, end = json.JSONDecoder().raw_decode(t, i + len(_TAIL))
        except ValueError:
            v, end = None, 0
        if isinstance(v, dict) and (t[end:] == "}" or t.startswith(_H15, end)):
            return meta, v
    d = json.loads(t) or {}
    return d.get("meta") or {}, d.get("plugged") or {}


def _h15_part(t: str) -> tuple[dict, dict]:
    """(the store's metadata, its h15 table), the table read alone where it stands last; no table for a store laid out
    as the builder writes it with none after its plugged table (one built before protection-depths-8), and a store laid
    out any other way parsed whole."""
    i, meta = t.rfind(_H15), _meta_at_head(t)
    if i > 0 and meta is not None:
        try:
            v, end = json.JSONDecoder().raw_decode(t, i + len(_H15))
        except ValueError:
            v, end = None, 0
        if isinstance(v, dict) and t[end:] == "}":
            return meta, v
    if i < 0 and meta is not None and t.rfind(_TAIL) > 0:
        return meta, {}
    d = json.loads(t) or {}
    return d.get("meta") or {}, d.get("h15") or {}


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, {column: numpy array}) — api (sorted), lat and lon in degrees, depth, the letters' first and last years (0
    where none is dated) and field rules (1 where any interval says they apply); ({}, {}) without the store."""
    if not os.path.exists(PATH):
        return {}, {}
    import numpy as np
    d = _without_plugged(_text()) or {}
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
MISSED = (AROUND, ABOVE, BELOW)           # a depth no plug lies across, and none could


def _plug_class(depth, td, plugs) -> int:
    """Where a bore's plugs lie against a depth: the usable-water depth its W-3 gives, or the protection depth its letters
    give. ACROSS where a plug with both depths in order (its top at or above its bottom) lies across it, top at or above
    it and bottom at or below it; else MAYBE where a plug with a depth not given, or given out of order, could lie across
    it; else AROUND where the plugs lie above it and below it, ABOVE or BELOW where they all lie on one side. DEEPER
    where the depth lies below the bore's own total depth on the same W-3, so that no plug in the bore could reach it;
    NO_DEPTH without a depth."""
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


def zone_classes(record) -> tuple[list, int]:
    """([(zone, class), ...], how many zones are not read) for a plugged bore's record: each usable-water zone its W-3
    lists (the record's sixth element, protection-depths-7) whose bottom is given, at or below its top, with the class
    of the record's plugs against that bottom, the base of the zone (_plug_class, DEEPER where it lies below the bore's
    own total depth); a zone with no bottom, or a bottom above its top, is counted and not read."""
    zones = record[5] if len(record) > 5 else []
    got = [(z, _plug_class(z[1], record[2], record[3])) for z in zones if z[1] and (z[0] or 0) <= z[1]]
    return got, len(zones) - len(got)


@functools.lru_cache(maxsize=1)
def _plugged():
    """({column: numpy array}, records) of the store's plugged table — api, lat and lon in degrees, the W-3's usable-water
    depth (0 where it gives none), the class of the plugs against it and the W-3's flags (0 where it gives none), the
    protection depth the bore's letters give in the store's WBFRESH table (depth_of, 0 where it carries none) and the
    class of the plugs against that, and its usable-water zones as zone_classes reads them (zn those read, za, zm, zd
    and zx those a plug lies across the base of, could, lie below the bore, and that none does, zu those not read),
    beside each bore's [date, depth, total depth, plugs, and its flags where either holds or zones follow, and its
    zones]; ({}, []) without the table (a store built before protection-depths-3)."""
    if not os.path.exists(PATH):
        return {}, []
    import numpy as np
    m, t = _plugged_part(_text())
    if not t.get("api"):
        return {}, []
    sc = float(m.get("position_scale") or 1e5)
    recs = t["record"]
    cols = {"api": np.asarray(t["api"], dtype=np.int64),
            "lat_deg": np.asarray(t["lat"], dtype=np.float64) / sc, "lon_deg": np.asarray(t["lon"], dtype=np.float64) / sc,
            "uw": np.asarray([r[1] or 0 for r in recs], dtype=np.int32),
            "cls": np.asarray([_plug_class(r[1], r[2], r[3]) for r in recs], dtype=np.int8),
            "flags": np.asarray([r[4] if len(r) > 4 else 0 for r in recs], dtype=np.int8)}
    w = _load()[1]
    letter = np.zeros(len(cols["api"]), dtype=np.int32)
    if w and len(w["api"]):
        at = np.clip(np.searchsorted(w["api"], cols["api"]), 0, len(w["api"]) - 1)
        hit = w["api"][at] == cols["api"]
        letter[hit] = w["depth"][at[hit]]
    cols["letter"] = letter
    cols["lcls"] = np.asarray([_plug_class(int(x), r[2], r[3]) for x, r in zip(letter.tolist(), recs)], dtype=np.int8)
    z = [zone_classes(r) if len(r) > 5 else ([], 0) for r in recs]
    for key, test in (("zn", lambda k: True), ("za", lambda k: k == ACROSS), ("zm", lambda k: k == MAYBE),
                      ("zd", lambda k: k == DEEPER), ("zx", lambda k: k in MISSED)):
        cols[key] = np.asarray([sum(1 for _z, k in got if test(k)) for got, _u in z], dtype=np.int8)
    cols["zu"] = np.asarray([u for _got, u in z], dtype=np.int8)
    return cols, recs


@functools.lru_cache(maxsize=1)
def _h15():
    """({column: numpy array}, records) of the store's h15 table — api, lat and lon in degrees, the base of usable
    water, the top of fluid (0 where none is given) and the protection depth the bore's letters give in the WBFRESH
    table (0 where it carries none), beside each bore's [test date, base, test type, top of fluid, fluid test kind];
    ({}, []) for a store built before protection-depths-8."""
    if not os.path.exists(PATH):
        return {}, []
    import numpy as np
    m, t = _h15_part(_text())
    if not t.get("api"):
        return {}, []
    sc = float(m.get("position_scale") or 1e5)
    recs = t["record"]
    cols = {"api": np.asarray(t["api"], dtype=np.int64),
            "lat_deg": np.asarray(t["lat"], dtype=np.float64) / sc,
            "lon_deg": np.asarray(t["lon"], dtype=np.float64) / sc,
            "base": np.asarray([r[1] for r in recs], dtype=np.int32),
            "fluid": np.asarray([r[3] or 0 for r in recs], dtype=np.int32)}
    w = _load()[1]
    letter = np.zeros(len(cols["api"]), dtype=np.int32)
    if w and len(w["api"]):
        at = np.clip(np.searchsorted(w["api"], cols["api"]), 0, len(w["api"]) - 1)
        hit = w["api"][at] == cols["api"]
        letter[hit] = w["depth"][at[hit]]
    cols["letter"] = letter
    return cols, recs


def reload() -> None:
    _load.cache_clear()
    _plugged.cache_clear()
    _h15.cache_clear()
    _meta.cache_clear()


@functools.lru_cache(maxsize=1)
def _meta() -> dict:
    """The store's metadata from the head of its file, where the builder puts it, without building a table; else from
    the table _load builds."""
    if not os.path.exists(PATH):
        return {}
    with gzip.open(PATH, "rt", encoding="utf-8") as fh:
        head = fh.read(1 << 20)
    got = _meta_at_head(head)
    return got if got is not None else _load()[0]


def meta() -> dict:
    """The store's metadata: the built table's own where it is built, so the two are of one read, else the file's head."""
    return _load()[0] if _load.cache_info().currsize else _meta()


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
    plugs} or None, letters} over the plugged well bores within the radius whose W-3 gives a usable-water depth, n those
    whose depth lies within the bore and deeper the others; state_funded and material_left how many of all of them carry
    each of the W-3's flags; the nearest is the nearest with no plug across it (around, above or below). letters is the
    same counts and nearest, but for the depth, the protection depth the store's letters give, over every plugged bore
    within the radius that has one, whatever depth its W-3 gives (None where none has). zones is {bores, zones, across,
    maybe, deeper, missed, not_read, without_a_depth, nearest: {api, mi, date, zones, plugs} or None} over the plugged
    bores within the radius whose W-3 lists a usable-water zone, whatever depth it gives or none: how many zones are
    read and of them how many a plug lies across the base of, could, lie below the bore's own total depth or that none
    does, how many are not read, how many of the bores give no usable-water depth beside them, and the nearest bore with
    a zone whose base no plug lies across (None where no bore within the radius lists a zone). None without the table
    or a point, or with no bore of any of these kinds."""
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
    box = np.nonzero((np.abs(c["lat_deg"] - la) <= dlat) & (np.abs(c["lon_deg"] - lo) <= dlon)
                     & ((c["uw"] > 0) | (c["letter"] > 0) | (c["zn"] > 0) | (c["zu"] > 0)))[0]
    if not len(box):
        return None
    dist = pointgrid.distances_m(la, lo, c["lat_deg"][box], c["lon_deg"][box])
    keep = dist < radius_m
    idx, dist = box[keep], dist[keep]
    if not len(idx):
        return None
    order = np.argsort(dist, kind="stable")
    idx, dist = idx[order], dist[order]
    def counted(cl, depth_of_bore) -> dict:
        got = {"n": int(((cl != DEEPER) & (cl != NO_DEPTH)).sum()), "across": int((cl == ACROSS).sum()),
               "around": int((cl == AROUND).sum()), "above": int((cl == ABOVE).sum()), "below": int((cl == BELOW).sum()),
               "maybe": int((cl == MAYBE).sum()), "deeper": int((cl == DEEPER).sum()), "nearest": None}
        miss = np.nonzero((cl == AROUND) | (cl == ABOVE) | (cl == BELOW))[0]
        if len(miss):
            i = int(idx[miss[0]])
            r = recs[i]
            got["nearest"] = {"api": int(c["api"][i]), "mi": float(dist[miss[0]]) / MILE_M, "date": r[0],
                              "depth": depth_of_bore(i), "plugs": [list(p) for p in r[3]]}
        return got

    out = counted(c["cls"][idx], lambda i: recs[i][1])
    fl = c["flags"][idx][c["uw"][idx] > 0]
    out["state_funded"] = int(((fl & STATE_FUNDED) > 0).sum())
    out["material_left"] = int(((fl & MATERIAL_LEFT) > 0).sum())
    out["letters"] = counted(c["lcls"][idx], lambda i: int(c["letter"][i])) if (c["letter"][idx] > 0).any() else None
    zi = (c["zn"][idx] > 0) | (c["zu"][idx] > 0)
    out["zones"] = None
    if zi.any():
        miss = np.nonzero(c["zx"][idx] > 0)[0]
        znear = None
        if len(miss):
            i = int(idx[miss[0]])
            r = recs[i]
            znear = {"api": int(c["api"][i]), "mi": float(dist[miss[0]]) / MILE_M, "date": r[0],
                     "zones": [list(z) for z in r[5]], "plugs": [list(p) for p in r[3]]}
        out["zones"] = {"bores": int(zi.sum()), "zones": int(c["zn"][idx].sum()), "across": int(c["za"][idx].sum()),
                        "maybe": int(c["zm"][idx].sum()), "deeper": int(c["zd"][idx].sum()),
                        "missed": int(c["zx"][idx].sum()), "not_read": int(c["zu"][idx].sum()),
                        "without_a_depth": int((zi & (c["uw"][idx] == 0)).sum()), "nearest": znear}
    return out


def plug_records(apis) -> dict:
    """{api8: (class, [date, depth, total depth, plugs, flags, zones])} for those of the API numbers (eight
    digits) whose latest W-3 the plugged table holds, the class as _plug_class gives it (the record's flags where
    either holds or zones follow, its zones where the W-3 lists any); {} without the table."""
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


def h15_summary(lat, lon, radius_mi: float = RADIUS_MI) -> dict | None:
    """{n, median, low, high, without_a_letter, with_fluid, fluid_above, nearest: {api, mi, date, base, kind, fluid,
    how}} over the well bores within the radius whose most current H-15 that gives one gives a base of usable water
    (the store's h15 table): the median base and its range, how many carry no protection letter in the WBFRESH table,
    how many give the top of fluid and of them how many found it above the base, and the nearest. None without the
    table or a point, or with no such bore within the radius."""
    c, recs = _h15()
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
    box = np.nonzero((np.abs(c["lat_deg"] - la) <= dlat) & (np.abs(c["lon_deg"] - lo) <= dlon))[0]
    if not len(box):
        return None
    dist = pointgrid.distances_m(la, lo, c["lat_deg"][box], c["lon_deg"][box])
    keep = dist < radius_m
    idx, dist = box[keep], dist[keep]
    if not len(idx):
        return None
    order = np.argsort(dist, kind="stable")
    idx, dist = idx[order], dist[order]
    base = c["base"][idx]
    med = float(np.median(base))                  # as the letters' summary takes it: the middle two's mean where even
    fl = c["fluid"][idx]
    i = int(idx[0])
    r = recs[i]
    return {"n": int(len(idx)), "median": int(med) if med == int(med) else med, "low": int(base.min()),
            "high": int(base.max()),
            "without_a_letter": int((c["letter"][idx] == 0).sum()), "with_fluid": int((fl > 0).sum()),
            "fluid_above": int(((fl > 0) & (fl < c["base"][idx])).sum()),
            "nearest": {"api": int(c["api"][i]), "mi": float(dist[0]) / MILE_M, "date": r[0], "base": r[1],
                        "kind": r[2], "fluid": r[3], "how": r[4]}}


def h15_records(apis) -> dict:
    """{api8: [test date, base, test type, top of fluid, fluid test kind]} for those of the API numbers (eight digits)
    that the h15 table holds; {} without the table."""
    c, recs = _h15()
    if not c or not len(c["api"]):
        return {}
    import numpy as np
    want = [str(a) for a in apis if str(a).isdigit()]
    if not want:
        return {}
    a = np.asarray([int(x) for x in want], dtype=np.int64)
    at = np.clip(np.searchsorted(c["api"], a), 0, len(c["api"]) - 1)
    return {f"{int(x):08d}": recs[int(i)] for x, i in zip(a, at) if int(c["api"][i]) == int(x)}


def h15_test_text(r) -> str:
    """An H-15 record's test as said: its date and type, and for a fluid level test the top of fluid and how it was
    found, in the guide's words for the flags."""
    bits = [f"tested {r[0]}" if r[0] else "its test undated"]
    if r[2] in H15_KIND:
        bits.append(H15_KIND[r[2]])
    if r[3]:
        bits.append(f"the top of fluid at {r[3]:,} ft" + (f" by {H15_HOW[r[4]]}" if r[4] in H15_HOW else ""))
    return ", ".join(bits)


def h15_clause(lat, lon) -> str | None:
    s = h15_summary(lat, lon)
    if not s:
        return None
    n, nb, m0 = s["n"], s["nearest"], meta()
    many = n != 1
    test = h15_test_text([nb["date"], nb["base"], nb["kind"], nb["fluid"], nb["how"]])
    spread = (f"a median {s['median']:,} ft ({s['low']:,}–{s['high']:,} ft across them)" if many
              else f"{s['median']:,} ft")
    parts = []
    w = s["without_a_letter"]
    if w:
        parts.append("it carries no protection letter in the file" if not many else
                     f"{w:,} of them carry no protection letter in the file")
    if many:
        parts.append(f"the nearest is API {_api(nb['api'])} at {nb['mi']:.1f} mi, {nb['base']:,} ft, {test}")
    else:
        parts.append(f"it is API {_api(nb['api'])} at {nb['mi']:.1f} mi, {test}")
    k, j = s["with_fluid"], s["fluid_above"]
    where = "above the base" if j else "at or below the base"
    if k and not many:
        parts.append(f"its report found the top of fluid {where}")
    elif k == 1:
        parts.append(f"the one whose report gives the top of fluid found it {where}")
    elif k:
        parts.append(f"of the {k:,} whose report gives the top of fluid, {f'{j:,}' if j else 'none'} found it above "
                     "the base")
    count = (f"{n:,} well bore{'s' if many else ''} within {RADIUS_MI:g} mi of the centroid "
             f"carr{'y' if many else 'ies'}")
    return (f"H-15 reports on file: {count} an H-15 in the Full Wellbore file (segment 23, read "
            f"{m0.get('retrieved') or 'undated'}) giving the base of usable water, \"The bottom of the deepest usable "
            f"water in the bore area. This is determined by the Texas Water Commission.\" in RRC's guide: {spread}; "
            + "; ".join(parts) + " — each its most current H-15 that gives a base")


def letter_records(apis) -> dict:
    """{api8: (class, the protection depth its letters give, [date, depth, total depth, plugs, ...])} for those of the API
    numbers (eight digits) whose latest W-3 the plugged table holds and that carry a letter in the WBFRESH table, the
    class being the plugs' against the letters' depth; {} without the table."""
    c, recs = _plugged()
    if not c or not len(c["api"]):
        return {}
    import numpy as np
    want = [str(a) for a in apis if str(a).isdigit()]
    if not want:
        return {}
    a = np.asarray([int(x) for x in want], dtype=np.int64)
    at = np.clip(np.searchsorted(c["api"], a), 0, len(c["api"]) - 1)
    return {f"{int(x):08d}": (int(c["lcls"][i]), int(c["letter"][i]), recs[int(i)]) for x, i in zip(a, at)
            if int(c["api"][i]) == int(x) and int(c["letter"][i])}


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


def _zone_text(zones: list) -> str:
    """A W-3's usable-water zones as listed: 'a–b ft' each in the file's order; one with no bottom given, or its bottom
    above its top, said so."""
    ok = [f"{t or 0:,}–{b:,}" for t, b in zones if b and (t or 0) <= b]
    other = [f"one from {t:,} ft with no bottom given" if not b else f"one with its bottom ({b:,} ft) above its top "
             f"({t:,} ft)" for t, b in zones if not (b and (t or 0) <= b)]
    text = f"{_and(ok)} ft" if ok else ""
    if other:
        text = f"{text}, and {_and(other)}" if text else _and(other)
    return text


def _zones_part(Z: dict | None) -> str:
    """The plugs clause's part on the usable-water zones the plugged bores' W-3s list (plugs_summary's zones)."""
    if not Z:
        return ""
    b, z = Z["bores"], Z["zones"]
    head = (f"; the latest W-3{'' if b == 1 else 's'} of {b:,} plugged well bore{'' if b == 1 else 's'} within "
            f"{RADIUS_MI:g} mi list{'s' if b == 1 else ''} {z:,} usable-water zone{'' if z == 1 else 's'} "
            + ("(the depth of its top and its bottom)" if z == 1 else "(the depth of the top and the bottom of each)"))
    parts = []
    if Z["across"]:
        parts.append(f"a plug lies across the base of {Z['across']:,}")
    if Z["missed"]:
        parts.append(f"none across the base of {Z['missed']:,}")
    if Z["maybe"]:
        parts.append(f"at {Z['maybe']:,} a plug with a depth not given, or given out of order, could lie across it")
    if Z["deeper"]:
        parts.append(f"{Z['deeper']:,} lie{'s' if Z['deeper'] == 1 else ''} below the bore's own total depth")
    if Z["not_read"]:
        parts.append(f"{Z['not_read']:,} more {'is' if Z['not_read'] == 1 else 'are'} not read, a bottom not given or "
                     "given above its top")
    nb = Z["nearest"]
    if nb:
        when = f", plugged {nb['date']}," if nb["date"] else ""
        parts.append(f"the nearest bore with a zone whose base no plug lies across is API {_api(nb['api'])} at "
                     f"{nb['mi']:.1f} mi{when} listing usable water at {_zone_text(nb['zones'])} and plugs at "
                     f"{_plug_text(nb['plugs'])}")
    w = Z["without_a_depth"]
    if w:
        them = "it" if z + Z["not_read"] == 1 else "them"
        many = f"{w:,} of these W-3{'' if w == 1 else 's'} give{'s' if w == 1 else ''}"
        parts.append(f"its W-3 gives no usable-water depth beside {them}" if b == 1 else
                     f"{many} no usable-water depth beside the zones")
    return head + (": " + "; ".join(parts) if parts else "")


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
    lt, L = "", s.get("letters")
    if L:
        k, lb = L["n"] + L["deeper"], L["nearest"]
        at = (f"API {_api(lb['api'])} at {lb['mi']:.1f} mi, its letters' depth {_ft(lb['depth'])} and its plugs at "
              f"{_plug_text(lb['plugs'])}") if lb else ""
        head = (f"; RRC's protection letters give {k:,} of the plugged well bores within {RADIUS_MI:g} mi a depth to which "
                "usable-quality water must be protected, ")
        if k == 1:                            # one bore, said as one, as the W-3's part says one
            lt = head + "from its latest dated letter: " + next(say for key, say in (
                ("across", "it reports a plug across that depth"),
                ("maybe", "a plug it reports with a depth not given, or given out of order, could lie across that depth"),
                ("around", "its plugs lie above and below that depth and none across it"),
                ("above", "every plug it reports lies above that depth"),
                ("below", "every plug it reports lies below that depth"),
                ("deeper", "that depth lies below the bore's own total depth on its W-3")) if L[key]) + (
                f"; it is {at}" if lb else "")
        else:
            lp = [f"{L['across']:,} report{'s' if L['across'] == 1 else ''} a plug across it"] if L["across"] else []
            for key, say in (("around", "the plugs lie above and below it and none across it"),
                             ("above", "every plug lies above it"), ("below", "every plug lies below it"),
                             ("maybe", "a plug with a depth not given, or given out of order, could lie across it")):
                if L[key]:
                    lp.append(f"at {L[key]:,} {say}")
            if L["deeper"]:
                lp.append(f"{L['deeper']:,} {'has' if L['deeper'] == 1 else 'have'} it below the bore's own total depth")
            if lb:
                lp.append(f"the nearest with none across it is {at}")
            lt = head + "each bore's from its latest dated letter: against that depth, " + "; ".join(lp)
    count = (f"{n:,} plugged well bore{'s' if n != 1 else ''} within {RADIUS_MI:g} mi of the centroid "
             f"carr{'y' if n != 1 else 'ies'}") if n else f"no plugged well bore within {RADIUS_MI:g} mi of the centroid carries"
    return (f"plugs on file: {count} a W-3 plugging record in the Full Wellbore file (segments 14 and 16, read "
            f"{m0.get('retrieved') or 'undated'}) giving the depth of usable water within the bore and the plugs set"
            f"{said}{near}{deeper}{flags}{_zones_part(s.get('zones'))}{lt} — each its latest W-3, the "
            "operator's report of the plugs set and not a test of "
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

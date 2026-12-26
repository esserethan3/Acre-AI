"""FEMA's base flood elevations near a parcel, read at render time from data/water/flood_elevations.json.gz
(build_flood_elevations.py, from FEMA's National Flood Hazard Layer) and location.lat, location.lon and
parcel.gross_acres.

THE LINES. FEMA's base flood elevation lines within the parcel's reach (1 km of the centroid, or half the diagonal of a
square of its gross acreage, as on the coastal barrier line): how many, the lowest and highest elevation among them in
each unit and datum, and the nearest with its distance and elevation. With none in reach, the nearest within a mile.

THE CROSS-SECTIONS. The nearest of FEMA's cross-sections that carries a regulatory water surface elevation, within reach;
where no base flood elevation line lies in reach, the nearest within a mile: its stream, its letter where the map prints
one, its station, its elevation and datum, and its distance.

WHAT IT IS NOT. A base flood elevation is the 1%-annual-chance flood's water surface where FEMA draws the line or the
cross-section; between them a surveyor reads it along the stream from FEMA's Flood Insurance Study profile. It is not
the ground's height: only an elevation certificate compares a structure with it. A zone FEMA maps with one elevation for
the whole zone (lakes, much of the coast, AH and AO zones) carries it on the zone, which this does not read, so silence
does not mean no base flood elevation. Silent with neither within a mile. Nothing is stamped.
"""
from __future__ import annotations

import functools
import math
import os
import sys
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import packedrows                                                          # noqa: E402
import pointgrid                                                           # noqa: E402
from coastalbarrier import reach_m                                         # noqa: E402  (the same parcel reach)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(ROOT, "data", "water", "flood_elevations.json.gz")
NEAREST_M = pointgrid.MILE_M
CELL = 0.02                                 # degrees, about 2 km: the index cell
SMALL_WORDS = frozenset({"a", "an", "and", "at", "by", "for", "in", "of", "on", "the", "to"})


class Lines:
    """The lines of one kind, held as the store's text (packedrows), each one's bounding box beside them, and which of
    them touch each cell."""

    def __init__(self):
        self.columns, self.rows = [], []
        self._corners, self._x, self._y = array("i"), array("d"), array("d")     # how many a line has; all their x, y

    def each(self, block: list) -> None:
        """Takes a block of the lines as the store is read."""
        for a in block:
            pts = [q for p in a.get("lines") or [] for q in p]
            self._corners.append(len(pts))
            self._x.extend([q[0] for q in pts])
            self._y.extend([q[1] for q in pts])

    def held(self, rows, columns) -> Lines:
        import numpy as np
        n = np.array(self._corners, dtype=np.int64)
        of = np.nonzero(n)[0]                                # the lines with a corner; one with none is in no cell
        self.box = np.full((4, len(n)), np.nan)              # west, south, east, north
        if len(of):
            first, xs, ys = (np.cumsum(n) - n)[of], np.array(self._x, dtype=float), np.array(self._y, dtype=float)
            self.box[:, of] = [np.minimum.reduceat(xs, first), np.minimum.reduceat(ys, first),
                               np.maximum.reduceat(xs, first), np.maximum.reduceat(ys, first)]
        corners = np.floor(self.box[:, of] / CELL).astype(int).tolist()
        cells = [(cy, cx, i) for i, x0, y0, x1, y1 in zip(of.tolist(), *corners)
                 for cy in range(y0, y1 + 1) for cx in range(x0, x1 + 1)]
        self.cells = pointgrid.Cells(*np.array(cells, dtype=np.int64).reshape(-1, 3).T)
        self.rows, self.columns = rows, columns or []
        del self._corners, self._x, self._y
        return self

    def touching(self, x0: float, y0: float, x1: float, y1: float) -> list[tuple]:
        """[(a line's fields, its parts)] for those whose bounding box touches the box."""
        at = list(dict.fromkeys(self.cells.box(math.floor(y0 / CELL), math.floor(y1 / CELL),
                                               math.floor(x0 / CELL), math.floor(x1 / CELL))))
        w, s, e, n = self.box[:, at]
        near = [i for i, ok in zip(at, ((x1 >= w) & (x0 <= e) & (y1 >= s) & (y0 <= n)).tolist()) if ok]
        got = {i: self.rows[i] for i in sorted(near)}        # in the order filed: a block of the text holds many
        return [(dict(zip(self.columns, got[i].get("p") or [])), [p for p in got[i]["lines"] if p]) for i in near]


@functools.lru_cache(maxsize=1)
def _load():
    """(meta, the base flood elevation lines, the cross-sections); empty without the file."""
    bfe, xs = Lines(), Lines()
    if not os.path.exists(PATH):
        return {}, None, None
    d = packedrows.load(PATH, {"bfes": {"each": bfe.each, "plain": True}, "xss": {"each": xs.each, "plain": True}})
    return (d.get("meta") or {}, bfe.held(d.get("bfes") or [], d.get("bfe_columns")),
            xs.held(d.get("xss") or [], d.get("xs_columns")))


def reload() -> None:
    _load.cache_clear()


def meta() -> dict:
    return _load()[0]


def line_m(lat: float, lon: float, ls) -> float:
    """Metres from the point to the nearest piece of the lines, on GRS80's local frame about the point (exact to a
    fraction of a metre over the mile this reads)."""
    kx, ky = pointgrid.local_m_per_deg(lat)
    best = math.inf
    for part in ls:
        for a, b in zip(part, part[1:] if len(part) > 1 else part):
            ax, ay = (a[0] - lon) * kx, (a[1] - lat) * ky
            dx, dy = (b[0] - a[0]) * kx, (b[1] - a[1]) * ky
            ll = dx * dx + dy * dy
            t = 0.0 if ll == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / ll))
            best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def near(kind: str, lat, lon, radius_m: float) -> list[dict]:
    """The lines of a kind ("bfe" or "xs") within the radius of the point, nearest first, each as its fields plus m."""
    _meta, bfe, sections = _load()
    lines = bfe if kind == "bfe" else sections
    if lines is None:
        return []
    lat, lon = float(lat), float(lon)
    kx, _ky = pointgrid.local_m_per_deg(lat)
    dlat, dlon = radius_m / pointgrid.M_PER_DEG_LAT_MIN, radius_m / max(kx, 1.0)
    out = []
    for r, parts in lines.touching(lon - dlon, lat - dlat, lon + dlon, lat + dlat):
        if kind != "bfe" and r.get("wsel") is None:              # a cross-section with no regulatory water surface
            continue
        d = line_m(lat, lon, parts)
        if d <= radius_m:
            out.append(r | {"m": round(d, 1)})
    return sorted(out, key=lambda r: r["m"])


def _dist(m: float) -> str:
    return f"{m:,.0f} m" if m < 1000 else f"{m / 1000:,.1f} km"


def _elev(v) -> str:
    """512 -> '512', 606.64 -> '606.64', 1250.5 -> '1,250.5'."""
    s = f"{float(v):,.2f}".rstrip("0").rstrip(".")
    return s


def stream_name(s) -> str:
    """FEMA's capitals as a name ('SANDY CREEK' -> 'Sandy Creek', 'UNNAMED TRIBUTARY 7 TO SYCAMORE CREEK' -> 'Unnamed
    Tributary 7 to Sycamore Creek'); a name FEMA writes in mixed case, or a token with a digit, is kept as written."""
    s = " ".join(str(s or "").split())
    if not s or s != s.upper():
        return s
    words = []
    for i, w in enumerate(s.split()):
        if any(c.isdigit() for c in w):
            words.append(w)
        elif i and w.lower() in SMALL_WORDS:
            words.append(w.lower())
        else:
            words.append("-".join(_cap(p) for p in w.split("-")))
    return " ".join(words)


def _cap(w: str) -> str:
    """'(POOR' -> '(Poor': the first letter up, the rest down, punctuation before it kept."""
    for i, c in enumerate(w):
        if c.isalpha():
            return w[:i] + c.upper() + w[i + 1:].lower()
    return w


def _ranges(hits: list[dict]) -> str:
    """'from 498 to 515 ft (NAVD 88)', a range for each unit and datum among the lines."""
    groups: dict = {}
    for h in hits:
        groups.setdefault((h.get("unit"), h.get("datum")), []).append(float(h["elev"]))
    bits = []
    for (unit, datum), vs in groups.items():
        lo, hi = min(vs), max(vs)
        span = f"{_elev(lo)} {unit}" if lo == hi else f"from {_elev(lo)} to {_elev(hi)} {unit}"
        bits.append(f"{span} ({datum})")
    return " and ".join(bits)


def cross_section(x: dict) -> str:
    """'on Onion Creek (cross-section Z, station 10,785 ft), 310 m away: 513.4 ft (NAVD 88)'."""
    where = []
    if x.get("lettered") and x.get("letter"):
        where.append(f"cross-section {x['letter']}")
    elif not x.get("lettered"):
        where.append("an unlettered cross-section")
    if x.get("station") is not None:
        where.append(f"station {float(x['station']):,.0f} {x.get('station_unit') or 'ft'}"
                     if x.get("station_unit") != "mi" else f"station {float(x['station']):,.2f} mi")
    name = stream_name(x.get("stream"))
    on = f"on {name}" if name else "on an unnamed stream"
    return (f"{on}" + (f" ({', '.join(where)})" if where else "") + f", {_dist(float(x['m']))} away: "
            f"{_elev(x['wsel'])} {x.get('unit') or 'ft'} ({x.get('datum')})")


def clause(lat, lon, gross_acres=None) -> str:
    """'FEMA's base flood elevations near the centroid (FEMA's National Flood Hazard Layer, read …): 6 base flood
    elevation lines within 1.0 km of the centroid, the parcel's reach, from 498 to 515 ft (NAVD 88), the nearest 240 m
    away at 512 ft; …', or '' without the store, a position, or a line or cross-section within a mile."""
    m = meta()
    if not m or lat is None or lon is None:
        return ""
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return ""
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return ""
    reach = reach_m(gross_acres)
    wide = max(NEAREST_M, reach + 1)
    parts = []
    hits = near("bfe", lat, lon, wide)
    inside = [h for h in hits if h["m"] <= reach]
    if inside:
        n, h = len(inside), inside[0]
        parts.append(f"{n} base flood elevation line{'' if n == 1 else 's'} within {_dist(reach)} of the centroid, the "
                     f"parcel's reach, {_ranges(inside)}"
                     + (f", the nearest {_dist(h['m'])} away at {_elev(h['elev'])} {h.get('unit')}" if n > 1
                        else f", {_dist(h['m'])} away"))
    elif hits:
        h = hits[0]
        parts.append(f"no base flood elevation line within {_dist(reach)} of the centroid, the parcel's reach; the "
                     f"nearest, {_dist(h['m'])} away, at {_elev(h['elev'])} {h.get('unit')} ({h.get('datum')})")
    xs = near("xs", lat, lon, reach if inside else wide)    # beside lines in reach, only a cross-section in reach
    if xs:
        x = xs[0]
        parts.append("the nearest cross-section with a regulatory water surface elevation, " + cross_section(x))
    if not parts:
        return ""
    return (f"FEMA's base flood elevations near the centroid (FEMA's National Flood Hazard Layer, read "
            f"{m.get('retrieved') or 'undated'}): " + "; ".join(parts)
            + " — the 1%-annual-chance flood's water surface where FEMA draws it, which a surveyor reads along the "
            "stream between lines from FEMA's Flood Insurance Study; not the ground's height, which only an elevation "
            "certificate compares with it")

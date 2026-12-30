#!/usr/bin/env python3
"""
landoverlay — jurisdiction boundary polygons, and the question they answer:
which district / zone / management area is THIS parcel actually in?

    python3 landoverlay.py                    # run the built-in verification
    python3 landoverlay.py 30.659 -98.440     # what covers this point?

county_rules.yaml carries county-level facts ("EAA covers PART of Atascosa",
"the PGMA drives Hays' 6-acre well override") that are useless per-parcel
without the polygon. These are the polygons. Sources are the agencies' own
published layers, converted to GeoJSON by platform/bulk/build_overlays.py and
stored in data/overlays/ with a .meta.json sidecar recording provenance and
vintage — a boundary without a vintage is a guess wearing a coordinate system.

Pure stdlib on purpose, same reasoning as tx_geom: this must run on the
operator's Python 3.14 box where GDAL has no wheels.
"""

from __future__ import annotations
import json, os, sys, glob
from array import array
from collections.abc import Iterator
from typing import Any

OVERLAY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "overlays")


def _pip(lon: float, lat: float, ring: list) -> bool:
    """Ray cast. Even-odd rule, which is what shapefile rings intend."""
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat):
            x_cross = (xj - xi) * (lat - yi) / (yj - yi) + xi
            if lon < x_cross:
                inside = not inside
        j = i
    return inside


def _packed(d: dict) -> dict:
    """Each object of a layer as json reads it (its object_hook): the "coordinates" of a feature's own polygon give way
    to "rings", every ring as an array of its corners' x and one of their y. A corner takes 16 bytes so, and about 140
    as json's lists of lists; the layers behind one site answer held some 450 MB of corners (2026-12-25)."""
    g = d.get("geometry")
    if isinstance(g, dict) and g.get("type") in ("Polygon", "MultiPolygon") and "coordinates" in g:
        c = g.pop("coordinates") or []
        g["rings"] = [[(array("d", [p[0] for p in r]), array("d", [p[1] for p in r])) for r in rings]
                      for rings in ([c] if g["type"] == "Polygon" else c)]
    return d


def _whole(f: dict) -> dict:
    """A packed feature as GeoJSON again."""
    g = f.get("geometry")
    if not g or "rings" not in g:
        return f
    polys = [[[[x, y] for x, y in zip(xs, ys)] for xs, ys in rings] for rings in g["rings"]]
    out = {k: v for k, v in g.items() if k != "rings"}
    return {**f, "geometry": {**out, "coordinates": polys[0] if g["type"] == "Polygon" else polys}}


def _in_ring(lon: float, lat: float, xs, ys) -> bool:
    """_pip for a packed ring: the same sum for every side, so the same answer."""
    inside = False
    if not xs:
        return inside
    xj, yj = xs[-1], ys[-1]
    for xi, yi in zip(xs, ys):
        if (yi > lat) != (yj > lat):
            if lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
                inside = not inside
        xj, yj = xi, yi
    return inside


def _holds(lon: float, lat: float, geom: dict) -> bool:
    """_in_geom for a packed geometry."""
    return any(rings and _in_ring(lon, lat, *rings[0]) and not any(_in_ring(lon, lat, *h) for h in rings[1:])
               for rings in geom.get("rings") or ())


def _in_geom(lon: float, lat: float, geom: dict) -> bool:
    """Whether the polygon holds the point, as GeoJSON gives it or packed (Overlays.near, whole=False)."""
    if "rings" in geom:
        return _holds(lon, lat, geom)
    t = geom.get("type")
    if t == "Polygon":
        polys = [geom["coordinates"]]
    elif t == "MultiPolygon":
        polys = geom["coordinates"]
    else:
        return False
    for rings in polys:
        if not rings:
            continue
        # outer ring must contain the point; any hole that contains it excludes it
        if _pip(lon, lat, rings[0]) and not any(_pip(lon, lat, h) for h in rings[1:]):
            return True
    return False


def _bbox_ok(lon: float, lat: float, bb) -> bool:
    return bb is None or (bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3])


class Overlays:
    """All overlay layers, lazily loaded, queried by point."""

    def __init__(self, directory: str = OVERLAY_DIR):
        self.directory = directory
        self._layers: dict[str, Any] = {}       # each layer's GeoJSON, its features packed, and its grid

    def layer_names(self) -> list[str]:
        return sorted(os.path.splitext(os.path.basename(p))[0]
                      for p in glob.glob(os.path.join(self.directory, "*.geojson")))

    def _layer(self, name: str) -> dict:
        """The whole layer as its GeoJSON gives it, for a pass over all of it: a point is looked up without it."""
        if name not in self._layers:
            with open(os.path.join(self.directory, name + ".geojson"), encoding="utf-8") as fh:
                self._layers[name] = json.load(fh)
        return self._layers[name]

    def _features(self, name: str) -> list[dict]:
        """The layer's features, each polygon packed (_packed): what a point is looked up in."""
        key = "__features__" + name
        if key not in self._layers:
            with open(os.path.join(self.directory, name + ".geojson"), encoding="utf-8") as fh:
                self._layers[key] = json.load(fh, object_hook=_packed).get("features", [])
        return self._layers[key]

    def properties(self, name: str) -> list[dict]:
        """Every feature's properties, in the order filed."""
        return [f.get("properties") or {} for f in self._features(name)]

    def features(self, name: str, want) -> Iterator[dict]:
        """The features whose properties want() takes, in the order filed, each as its GeoJSON gives it."""
        return (_whole(f) for f in self._features(name) if want(f.get("properties") or {}))

    def meta(self, name: str) -> dict:
        p = os.path.join(self.directory, name + ".meta.json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as fh:
                return json.load(fh)
        return {}

    # Grid index per layer: cell -> feature indices whose bbox touches the
    # cell. A statewide layer (4,000 CCN polygons, 1,200 cities) tested every
    # feature's bbox for every one of 12 million parcels; the bucket cuts that
    # to the handful that share a 0.05-degree cell. Results are identical.
    # A feature whose bbox covers more than _WIDE cells stands in none and is
    # tested every time, like one without a bbox: 18 species ranges that reach
    # far beyond Texas took 814,000 cells and 100 MB (2026-12-30).
    _CELL = 0.05
    _WIDE = 1600

    def _index(self, name: str) -> tuple[dict, list[int], list[int]]:
        """The layer's grid, the features too wide for it and those without a bbox."""
        key = "__index__" + name
        if key not in self._layers:
            grid: dict = {}
            wide, unboxed, c = [], [], self._CELL
            for i, f in enumerate(self._features(name)):
                bb = f.get("bbox")
                if not bb:
                    unboxed.append(i)
                    continue
                across = range(int(bb[0] // c), int(bb[2] // c) + 1)
                up = range(int(bb[1] // c), int(bb[3] // c) + 1)
                if len(across) * len(up) > self._WIDE:
                    wide.append(i)
                    continue
                for ci in across:
                    for cj in up:
                        grid.setdefault((ci, cj), []).append(i)
            self._layers[key] = grid, wide, unboxed
        return self._layers[key]

    def hits(self, lat: float, lon: float, layer: str) -> list[dict]:
        """Feature properties for every polygon in `layer` containing the point."""
        out = []
        feats = self._features(layer)
        # Wide features and those without a bbox are never in the grid, so they
        # are tested every time; everything else comes from the point's cell.
        grid, wide, unboxed = self._index(layer)
        c = self._CELL
        cand = grid.get((int(lon // c), int(lat // c)), ())
        for i in (sorted([*cand, *wide]) if wide else list(cand)) + unboxed:
            f = feats[i]
            g = f.get("geometry")
            if not g:
                continue
            if not _bbox_ok(lon, lat, f.get("bbox")):
                continue
            if _holds(lon, lat, g):
                out.append(f.get("properties") or {})
        return out

    def near(self, lat: float, lon: float, layer: str, dlat: float, dlon: float, whole: bool = True) -> list[dict]:
        """Every feature of `layer` whose bbox touches the box dlat/dlon
        degrees about the point — the candidates for a distance test the
        caller makes with the geometry. Features without a bbox are included,
        as in hits(). Containment is not implied. whole=False gives them as
        they are held (_packed; not to be changed), which saves making GeoJSON
        of long boundaries that are only asked _in_geom and
        coastalbarrier.edge_m."""
        feats = self._features(layer)
        grid, wide, unboxed = self._index(layer)
        c = self._CELL
        idx = set(wide)
        for ci in range(int((lon - dlon) // c), int((lon + dlon) // c) + 1):
            for cj in range(int((lat - dlat) // c), int((lat + dlat) // c) + 1):
                idx.update(grid.get((ci, cj), ()))
        out = []
        for i in sorted(idx) + unboxed:
            f = feats[i]
            bb = f.get("bbox")
            if bb and (bb[0] > lon + dlon or bb[2] < lon - dlon or bb[1] > lat + dlat or bb[3] < lat - dlat):
                continue
            if f.get("geometry"):
                out.append(_whole(f) if whole else f)
        return out

    def where(self, lat: float, lon: float) -> dict[str, list[dict]]:
        """Every layer's hits for one point. Empty list = point is outside."""
        return {name: self.hits(lat, lon, name) for name in self.layer_names()}


def _label(props: dict) -> str:
    for k in ("DISTNAME", "SHORTNAM", "NAME", "PGMA_NAME", "AQ_NAME", "TYPE", "DISTRICT", "ZONE_NAME", "Name"):
        if props.get(k):
            return str(props[k])
    return next((str(v) for v in props.values() if v), "?")


def main():
    ov = Overlays()
    if len(sys.argv) == 3:
        lat, lon = float(sys.argv[1]), float(sys.argv[2])
        for layer, hits in ov.where(lat, lon).items():
            meta = ov.meta(layer)
            tag = f" (vintage {meta.get('vintage', '?')})" if meta else ""
            names = ", ".join(_label(p) for p in hits) if hits else "—"
            print(f"  {layer:<18}{tag:<20} {names}")
        return

    # ---- verification: the county-level claims in the spec, tested as points --
    checks = [
        # (label, lat, lon, layer, expect_hit, expect_name_contains)
        ("Kingsland (Llano)      no GCD",        30.659, -98.440, "gcd",  False, None),
        ("Llano town             no GCD",        30.750, -98.680, "gcd",  False, None),
        ("Georgetown (Wilco)     no GCD",        30.633, -97.677, "gcd",  False, None),
        ("W Williamson           no GCD",        30.650, -97.900, "gcd",  False, None),
        ("Wimberley (Hays)       HTGCD",         29.990, -98.100, "gcd",  True,  "Hays Trinity"),
        ("Kendall                Cow Creek",     29.930, -98.720, "gcd",  True,  "Cow Creek"),
        ("Blanco                 BPGCD",         30.100, -98.420, "gcd",  True,  "Blanco"),
        ("Burnet                 CTGCD",         30.760, -98.230, "gcd",  True,  "Central Texas"),
        ("Wimberley (Hays)       Hill Ctry PGMA", 29.990, -98.100, "pgma", True,  "Hill Country"),
        ("Georgetown             no PGMA",       30.633, -97.677, "pgma", False, None),
        ("Kingsland              no PGMA",       30.659, -98.440, "pgma", False, None),
    ]
    fails = 0
    for label, lat, lon, layer, want_hit, want_name in checks:
        try:
            hits = ov.hits(lat, lon, layer)
        except FileNotFoundError:
            print(f"  SKIP  {label} — layer '{layer}' not built")
            continue
        got_hit = bool(hits)
        names = ", ".join(_label(p) for p in hits)
        ok = got_hit == want_hit and (
            not want_name or any(want_name.lower() in _label(p).lower() for p in hits))
        print(f"  {'ok  ' if ok else 'FAIL'}  {label:<38} -> {names or 'outside'}")
        if not ok:
            fails += 1
    print()
    if fails:
        print(f"{fails} FAILED")
        sys.exit(1)
    print("all overlay checks passed")


if __name__ == "__main__":
    main()

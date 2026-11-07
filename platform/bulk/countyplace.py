"""countyplace — how far a published point lies outside the county its own record names.

    off = countyplace.miles_outside()
    off("Hays", 30.19, -98.09)   → 0.0 inside; miles outside otherwise; None for a county the boundaries do not hold

Measured in EPSG:3083 (Texas Centric Albers Equal Area), so a mile is a mile anywhere in the state, against
data/boundaries/tx_counties.geojson. A record whose point lies more than a mile outside its own county disagrees with
itself, and nothing in the record says which half is wrong, so the readers that measure distances from such stores
count it and never measure from it (CONFLICT_MI): producedwater.py over the USGS samples, wqpermits.py over TCEQ's
water quality individual permits and wqgeneral.py over its general permit authorizations. Moved here from
build_produced_water_chem.py, unchanged, when the second and third builders came to need it.
"""
from __future__ import annotations

import json
import os
import re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
CONFLICT_MI = 1.0


def _key(name) -> str:
    return re.sub(r"[^a-z]", "", str(name or "").lower())


def miles_outside(path: str = COUNTIES):
    """off(county, lat, lon) → miles outside that county (0.0 inside), or None for a county the boundaries do not hold."""
    from pyproj import Transformer
    from shapely.geometry import Point, shape
    from shapely.ops import transform
    from shapely.prepared import prep
    to_m = Transformer.from_crs(4326, 3083, always_xy=True).transform
    with open(path, encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    shapes = {}
    for f in feats:
        p = f.get("properties") or {}
        n = p.get("NAME") or p.get("name")
        if n:
            g = transform(to_m, shape(f["geometry"]))
            shapes[_key(n)] = (g, prep(g))

    def off(county, lat, lon):
        hit = shapes.get(_key(county))
        if hit is None:
            return None
        pt = Point(to_m(lon, lat))
        return 0.0 if hit[1].contains(pt) else round(hit[0].distance(pt) / 1609.344, 1)
    return off

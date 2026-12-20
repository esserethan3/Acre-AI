"""Several counties at once round a property, for the viewer's basin scale: the property's county and every county
whose outline comes within a distance of it, nearest first, each its own tile of overview sticks (county.py) in the
property scene's frame.

A TILE A COUNTY. The viewer reads the tiles one at a time, nearest first, and stops at a drawing budget (a number of
stick segments the machine at hand can keep turning), saying which counties it left out. A tile far from the camera
draws only its horizontals and permits, as the county scale does when zoomed out.

THE DISTANCE is from the property scene's centre to the county's outline in the portal's county map
(platform/app/tx/counties.geojson), measured in the scene's own frame: nought for the county it lies in. A county the
wells store holds no bores for is listed with none and has no tile.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache

from shapely.geometry import Point, shape
from shapely.ops import transform

from . import geodesy, store

MAX_MILES = 60.0  # the farthest a tile is read from; a basin view wider than this is not offered here
DEFAULT_MILES = 25.0
BUDGET_SEGMENTS = 250000  # the viewer's drawing budget on the software renderer measured here; said, not hidden
MI_FT = 5280.0


@lru_cache(maxsize=1)
def outlines() -> list[tuple[str, str, dict]]:
    """[(county code, name, GeoJSON geometry)] from the portal's county map."""
    p = os.path.join(store.ROOT, "platform", "app", "tx", "counties.geojson")
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError):
        return []
    return [(f["properties"]["fips"][2:], f["properties"]["name"], f["geometry"]) for f in d.get("features") or []
            if (f.get("properties") or {}).get("fips") and f.get("geometry")]


@lru_cache(maxsize=8)
def near(lat0: float, lon0: float, miles: float = DEFAULT_MILES) -> list[dict]:
    """The counties whose outline lies within miles of (lat0, lon0), nearest first: code, name, distance and the
    wells store's bore count."""
    if not 0 < miles <= MAX_MILES:
        raise ValueError(f"miles is more than nought and at most {MAX_MILES:g}")
    fr = geodesy.Frame(lat0, lon0)
    boxes = store.meta().get("county_boxes") or {}
    deg_lat = (miles + 5) / 69.0
    out = []
    for code, name, geom in outlines():
        g = shape(geom)
        minx, miny, maxx, maxy = g.bounds
        if miny - deg_lat > lat0 or maxy + deg_lat < lat0:
            continue
        local = transform(lambda x, y, z=None: fr.to_local(x, y), g)
        d = local.distance(Point(0.0, 0.0)) / MI_FT
        if d <= miles:
            box = boxes.get(code) or []
            out.append({"code": code, "name": name, "distance_mi": round(d, 1),
                        "bores": box[4] if len(box) > 4 else None})
    out.sort(key=lambda r: (r["distance_mi"], r["code"]))
    return out

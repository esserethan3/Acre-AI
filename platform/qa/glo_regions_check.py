#!/usr/bin/env python3
"""Read Region 2's counties off the General Land Office's Miscellaneous Easement Regions Map, and hold them to the ones
build_glo_easement_rates.py names.

    python3 platform/qa/glo_regions_check.py [APPLICATION.pdf]      # default: the application under data/water/raw

HOW. The map is the largest image on the application's second page. The state's county outlines (data/boundaries/
tx_counties.geojson) are projected to Texas Centric Albers (EPSG:3083) and an affine from metres to the image's pixels is
fitted to put the state's outline on the map's drawn outline: started from the outline's extremes on the map and refined
by Nelder-Mead on the darkness under the outline. The map's thick lines (darker than 90 of 255; county lines are thinner
and lighter) bound three regions; Region 2 is the area they enclose that holds Kenedy County, the one county the map's own
label sits beside. A county's share in Region 2 is the share of a grid of points inside it, mapped to the image, that
lands there. It prints the fit (the share of the outline on a dark pixel), every county with any share, and whether the
counties wholly inside are the builder's REGION_2; a county partly inside is reported, never rounded.

Needs numpy, scipy, Pillow, shapely, pyproj and poppler's pdfimages. Exits 1 if the counties differ or a county is split.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy import ndimage, optimize
from shapely.geometry import MultiPolygon, Point, Polygon, shape
from shapely.ops import unary_union

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "platform", "bulk"))
import build_glo_easement_rates as b                               # noqa: E402

COUNTIES = os.path.join(ROOT, "data", "boundaries", "tx_counties.geojson")
DARK = 90
# The outline's extremes as the FY 2026 map draws them, in pixels: El Paso's tip (left), the Panhandle (top), the Sabine
# (right) and the Rio Grande's mouth (bottom). A start for the fit, not its answer.
START_BOX = (22.0, 82.0, 785.0, 800.0)


def map_image(pdf: str) -> np.ndarray:
    listing = subprocess.run(["pdfimages", "-f", "2", "-l", "2", "-list", pdf], capture_output=True, text=True,
                             check=True).stdout
    imgs = [(int(f[3]) * int(f[4]), int(f[1])) for f in (ln.split() for ln in listing.splitlines()[2:])
            if len(f) > 4 and f[2] == "image" and f[1].isdigit()]
    num = max(imgs)[1]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pdfimages", "-f", "2", "-l", "2", "-j", pdf, os.path.join(tmp, "i")], check=True,
                       capture_output=True)
        name = next(f for f in os.listdir(tmp) if f.startswith(f"i-{num:03d}."))
        return np.asarray(Image.open(os.path.join(tmp, name)).convert("L"), dtype=float)


def main() -> int:
    pdf = sys.argv[1] if len(sys.argv) > 1 else os.path.join(b.RAW, "application.pdf")
    a = map_image(pdf)
    feats = json.load(open(COUNTIES, encoding="utf-8"))["features"]
    tr = Transformer.from_crs("EPSG:4326", "EPSG:3083", always_xy=True)
    state = unary_union([shape(f["geometry"]).buffer(0) for f in feats])
    outer = max(state.geoms, key=lambda g: g.area) if isinstance(state, MultiPolygon) else state
    if not isinstance(outer, Polygon):
        raise SystemExit("the counties did not union into a polygon")
    ring = np.array(outer.exterior.coords)
    ring = ring[:: max(1, len(ring) // 6000)]
    x, y = (np.asarray(v) for v in tr.transform(ring[:, 0], ring[:, 1]))
    dark = (a < DARK).astype(float)
    dark[:, :8] = dark[:, -8:] = 0
    dark[:8, :] = dark[-8:, :] = 0
    soft = ndimage.gaussian_filter(dark, 2.0)
    sx = (START_BOX[2] - START_BOX[0]) / (x.max() - x.min())
    sy = (START_BOX[3] - START_BOX[1]) / (y.max() - y.min())
    p0 = np.array([sx, 0.0, START_BOX[0] - sx * x.min(), 0.0, -sy, START_BOX[1] + sy * y.max()])

    def cost(p):
        return -ndimage.map_coordinates(soft, [p[3] * x + p[4] * y + p[5], p[0] * x + p[1] * y + p[2]], order=1).mean()
    r = optimize.minimize(cost, p0, method="Nelder-Mead", options={"maxiter": 20000, "xatol": 1e-9, "fatol": 1e-7})
    r = optimize.minimize(cost, r.x, method="Nelder-Mead", options={"maxiter": 20000, "xatol": 1e-10, "fatol": 1e-8})
    p = r.x
    on = ndimage.map_coordinates(dark, [p[3] * x + p[4] * y + p[5], p[0] * x + p[1] * y + p[2]], order=0).mean()
    print(f"fit: {on:.1%} of the state's outline falls on a dark pixel of the map")

    def pix(lon, lat):
        u, v = tr.transform(lon, lat)
        u, v = np.asarray(u), np.asarray(v)
        return p[0] * u + p[1] * v + p[2], p[3] * u + p[4] * v + p[5]
    open_ = a >= DARK
    lab, _n = ndimage.label(open_)  # type: ignore[misc]
    kenedy = next(f for f in feats if f["properties"]["name"] == "Kenedy")
    ku, kv = pix(*shape(kenedy["geometry"]).representative_point().coords[0])
    region2 = lab == lab[int(round(float(kv))), int(round(float(ku)))]
    whole, split = [], []
    for f in feats:
        g = shape(f["geometry"])
        x0, y0, x1, y1 = g.bounds
        gx, gy = np.meshgrid(np.linspace(x0, x1, 60), np.linspace(y0, y1, 60))
        pts = np.array([(u, v) for u, v in zip(gx.ravel(), gy.ravel()) if g.contains(Point(u, v))])
        u, v = pix(pts[:, 0], pts[:, 1])
        openpx = ndimage.map_coordinates(open_.astype(float), [v, u], order=0)
        inside = ndimage.map_coordinates(region2.astype(float), [v, u], order=0)
        share = inside.sum() / max(1.0, openpx.sum())
        if share > 0:
            print(f"  {f['properties']['name']:14s} {share:.3f}")
            (whole if share > 0.99 else split).append(f["properties"]["name"])
    ok = not split and sorted(whole) == sorted(b.REGION_2)
    print(f"Region 2 on the map: {len(whole)} counties wholly inside, {len(split)} split; the builder names "
          f"{len(b.REGION_2)}: {'the same' if ok else 'DIFFERENT'}")
    if split:
        print("  split:", ", ".join(split))
    if sorted(whole) != sorted(b.REGION_2):
        print("  on the map only:", sorted(set(whole) - set(b.REGION_2)), "in the builder only:",
              sorted(set(b.REGION_2) - set(whole)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

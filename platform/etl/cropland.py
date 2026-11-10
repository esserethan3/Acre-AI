"""
cropland — the USDA NASS Cropland Data Layer read at a parcel, where a county
clip is held (data/agriculture/cdl/, built by platform/bulk/build_cdl_county.py).

Two readings, never confused:

  * AREA SUMMARY, when the parcel's drawn outline is cached
    (cad_local/outlines/<County>/<apn>.json, the portal's outline cache): the
    30 m pixels whose centres fall inside the outline, counted by class, with
    the share of the outline's pixels that carry any class at all.
  * CENTROID SAMPLE, otherwise: the class of the ONE pixel under the parcel's
    centroid. Said to be one pixel, never a crop mix.

Value 0 in a clip is background (outside the county): no data, kept apart from
every class — including the non-crop ones — and never reported as "no crops".
Every reading names the source, the CDL year and the 30 m resolution, and says
what the CDL is not: a one-season satellite classification is not proof of
what is planted now, of a yield, or of an agricultural-use appraisal.

A county with no clip returns None: the line is absent, not "no cropland".
"""
from __future__ import annotations

import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CDL = os.path.join(ROOT, "data", "agriculture", "cdl")
OUTLINES = os.environ.get("ACRE_OUTLINES") or os.path.join(ROOT, "cad_local", "outlines")
PIXEL_AC = 900 / 4046.8564224                 # one 30 m pixel in acres (0.2224)
CAVEAT = "a one-season satellite classification, not proof of current planting, yield or agricultural-use appraisal"

_meta: dict | None = None
_open: dict = {}
_tr = None


def _to_albers():
    global _tr
    if _tr is None:
        from pyproj import Transformer
        _tr = Transformer.from_crs(4326, 5070, always_xy=True)
    return _tr


def meta() -> dict:
    global _meta
    m = _meta
    if m is None:
        p = os.path.join(CDL, "cdl.meta.json")
        m = _meta = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return m


def _county_key(county) -> str:
    return re.sub(r"\s+county$", "", str(county or "").strip(), flags=re.I).lower()


def clip_for(county) -> dict | None:
    """The held clip's record for a county name, or None."""
    want = _county_key(county)
    for fips, c in (meta().get("counties") or {}).items():
        if _county_key(c.get("name")) == want:
            return {**c, "fips": fips}
    return None


def _dataset(clip: dict):
    import rasterio
    path = os.path.join(CDL, clip["file"])
    if path not in _open:
        _open[path] = rasterio.open(path)
    return _open[path]


def name_of(code: int) -> str:
    if code == 0:
        return "no data (outside the county clip)"
    return (meta().get("class_names") or {}).get(str(code)) or f"CDL class {code} (unnamed in NASS's county statistics)"


def point_sample(county, lon, lat) -> dict | None:
    """{'year', 'code', 'name', 'nodata'} for the pixel under the point, or None
    when no clip is held or the point falls outside the clip's extent."""
    clip = clip_for(county)
    if not clip or lon is None or lat is None:
        return None
    ds = _dataset(clip)
    x, y = _to_albers().transform(float(lon), float(lat))
    row, col = ds.index(x, y)
    if not (0 <= row < ds.height and 0 <= col < ds.width):
        return {"year": clip["year"], "code": 0, "name": name_of(0), "nodata": True}
    import rasterio.windows
    # rasterio's Window is an attrs class, whose constructor Pyright cannot see
    code = int(ds.read(1, window=rasterio.windows.Window(col, row, 1, 1))[0, 0])  # pyright: ignore[reportCallIssue]
    return {"year": clip["year"], "code": code, "name": name_of(code), "nodata": code == 0}


def area_summary(county, rings: list) -> dict | None:
    """Pixels whose centres fall inside the outline, by class. `rings` are
    lon/lat rings (the outline cache's form; the first is the exterior, the
    rest follow the even-odd rule). None when no clip is held."""
    clip = clip_for(county)
    if not clip or not rings:
        return None
    import numpy as np
    import rasterio.features
    import rasterio.windows
    tr = _to_albers()
    proj = []
    for ring in rings:
        xs, ys = tr.transform([p[0] for p in ring], [p[1] for p in ring])
        proj.append(list(zip(xs, ys)))
    ds = _dataset(clip)
    xs = [x for r in proj for x, _ in r]
    ys = [y for r in proj for _, y in r]
    win = rasterio.windows.from_bounds(min(xs), min(ys), max(xs), max(ys), ds.transform).round_offsets().round_lengths()
    win = win.intersection(rasterio.windows.Window(0, 0, ds.width, ds.height))  # pyright: ignore[reportCallIssue]
    band = ds.read(1, window=win)
    wt = ds.window_transform(win)
    # every ring as its own polygon, burned with the even-odd rule: a hole is a ring inside a ring
    parity = np.zeros(band.shape, dtype=np.uint8)
    for r in proj:
        m = rasterio.features.geometry_mask([{"type": "Polygon", "coordinates": [r]}], out_shape=band.shape,
                                            transform=wt, invert=True, all_touched=False)
        parity ^= m.astype(np.uint8)
    inside = band[parity.astype(bool)]
    total = int(inside.size)
    if not total:
        return {"year": clip["year"], "pixels": 0, "valid": 0, "classes": []}
    codes, counts = np.unique(inside, return_counts=True)
    valid = int(counts[codes != 0].sum())
    classes = sorted(((int(c), int(n)) for c, n in zip(codes, counts) if c != 0), key=lambda t: -t[1])
    return {"year": clip["year"], "pixels": total, "valid": valid,
            "classes": [{"code": c, "name": name_of(c), "pixels": n, "acres": round(n * PIXEL_AC, 1),
                         "share": n / valid} for c, n in classes]}


def cached_outline(county, apn) -> list | None:
    """The drawn outline's rings from the portal's outline cache, or None."""
    if not county or not apn:
        return None
    name = re.sub(r"\s+county$", "", str(county).strip(), flags=re.I)
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(apn))
    for d in (name, name.title()):
        p = os.path.join(OUTLINES, d, f"{safe}.json")
        if os.path.exists(p):
            try:
                with open(p, encoding="utf-8") as fh:
                    return json.load(fh).get("rings") or None
            except (OSError, ValueError):
                return None
    return None


def clause(r: dict) -> str | None:
    """The cropland line: an outline summary where the outline is cached, else
    the centroid pixel; None where no clip is held for the county."""
    county = r.get("parcel.county") or r.get("county")
    clip = clip_for(county)
    if not clip:
        return None
    src = f"USDA NASS Cropland Data Layer {clip['year']}, 30 m"
    rings = cached_outline(county, r.get("apn"))
    s = area_summary(county, rings) if rings else None
    if s and s["pixels"]:
        if not s["valid"]:
            return (f"{src}: the {s['pixels']} pixels inside the drawn outline all fall outside the county clip (no data) — "
                    f"no reading, which is not the same as no cropland")
        top = s["classes"][:4]
        mix = ", ".join(f"{c['name']} {c['share']:.0%}" for c in top)
        rest = len(s["classes"]) - len(top)
        return (f"{src}, pixel centres inside the drawn outline: {mix}"
                + (f" and {rest} more class{'es' if rest > 1 else ''}" if rest > 0 else "")
                + f" of {s['valid']} classified pixels (≈ {s['valid'] * PIXEL_AC:,.0f} ac; "
                f"{s['valid'] / s['pixels']:.0%} of the outline's pixels carry a class) — {CAVEAT}")
    p = point_sample(county, r.get("location.lon"), r.get("location.lat"))
    if not p:
        return None
    if p["nodata"]:
        return (f"{src}: the pixel under the centroid is outside the county clip (no data) — no reading, "
                f"which is not the same as no cropland")
    return (f"{src}: {p['name']} at the centroid — the class of ONE 30 m pixel under the point, not the parcel's crop "
            f"mix (no drawn outline held) — {CAVEAT}")

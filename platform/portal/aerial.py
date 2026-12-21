"""
aerial — one aerial image per site, from NAIP through the Planetary Computer.

The newest NAIP scene at the parcel's centroid (USDA FSA, 0.6 m, public
domain; the Planetary Computer's STAC and a short-lived SAS token, both
without a key), read as one window straight from the cloud-optimised
GeoTIFF — no scene download — with the parcel-sized circle the passes read
drawn on it and the image date printed in the corner. Cached as a PNG per
parcel under ACRE_AERIALS (cad_local/aerials by default; never in git) with
a meta file beside it, so the second look is free and the memo can carry
it. A window is what the camera saw on one day: the sentence says so.

Outbound hosts are fixed (STAC_HOST, TOKEN_HOST and the blob host the STAC
names, checked against BLOB_SUFFIX) — nothing the caller sends becomes a
URL.
"""
from __future__ import annotations
import json, math, os, ssl, time, urllib.request
from io import BytesIO

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
TOKEN = "https://planetarycomputer.microsoft.com/api/sas/v1/token/naip"
BLOB_SUFFIX = ".blob.core.windows.net"
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AERIALS = os.environ.get("ACRE_AERIALS") or os.path.join(ROOT, "cad_local", "aerials")
CA = "/root/.ccr/ca-bundle.crt"
SQM_PER_ACRE = 4046.8564224
MIN_SIDE_M, MAX_SIDE_M, PX = 300.0, 4000.0, 768      # the window's side in metres and its pixels
_token: dict = {}


def _ctx():
    return ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)


def _get(url: str, data: bytes | None = None, timeout: int = 60) -> dict:
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", "User-Agent": "acre-aerial"})
    with urllib.request.urlopen(req, timeout=timeout, context=_ctx()) as r:
        return json.load(r)


def circle_radius_m(acres) -> float:
    """The radius of a circle of the parcel's area, 15 m at least — the
    same circle buildings_bulk reads."""
    if not isinstance(acres, (int, float)) or not math.isfinite(acres) or acres <= 0:
        return 15.0
    return max(15.0, math.sqrt(acres * SQM_PER_ACRE / math.pi))


def window_side_m(acres) -> float:
    """The window's side: 2.4 circle diameters, 300 m at least, 4 km at most."""
    return max(MIN_SIDE_M, min(MAX_SIDE_M, 2.4 * 2.0 * circle_radius_m(acres)))


def newest_scenes(lon: float, lat: float, side_m: float) -> list[dict]:
    """The NAIP scenes of the newest year that touch the window — a window
    of a few kilometres crosses quarter-quad edges, so one scene leaves a
    black band. The scene under the centroid comes first."""
    dx, dy = side_m / 2.0 / (111320.0 * max(0.2, math.cos(math.radians(lat)))), side_m / 2.0 / 110540.0
    body = json.dumps({"collections": ["naip"], "bbox": [lon - dx, lat - dy, lon + dx, lat + dy], "limit": 12,
                       "sortby": [{"field": "datetime", "direction": "desc"}]}).encode()
    out = []
    for f in _get(STAC, body).get("features") or []:
        href = f["assets"]["image"]["href"]
        if not href.split("/")[2].endswith(BLOB_SUFFIX):
            continue
        b = f.get("bbox") or [0, 0, 0, 0]
        out.append({"id": f["id"], "date": (f["properties"].get("datetime") or "")[:10], "gsd": f["properties"].get("gsd"), "href": href,
                    "under": b[0] <= lon <= b[2] and b[1] <= lat <= b[3]})
    if not out:
        return []
    year = max(s["date"][:4] for s in out)
    keep = [s for s in out if s["date"][:4] == year]
    keep.sort(key=lambda s: (not s["under"], s["date"]), reverse=False)
    return keep


def newest_scene(lon: float, lat: float) -> dict | None:
    scenes = newest_scenes(lon, lat, 1.0)
    return scenes[0] if scenes else None


def token() -> str:
    if not _token or _token.get("until", 0) < time.time() + 300:
        t = _get(TOKEN)
        _token.update({"token": t["token"], "until": time.time() + 45 * 60})
    return _token["token"]


def read_window(scenes, lon: float, lat: float, side_m: float, px: int = PX):
    """RGB uint8 array (3, px, px) of the square window centred on the point,
    composited from the scenes in order — the first scene's pixels stand,
    the others fill what it left black — in the first scene's CRS."""
    import numpy as np, rasterio
    from rasterio.warp import transform
    from rasterio.windows import from_bounds
    if isinstance(scenes, str):
        scenes = [{"href": scenes}]
    out = np.zeros((3, px, px), dtype="uint8")
    crs = None; bounds = (0.0, 0.0, 0.0, 0.0)
    with rasterio.Env(CURL_CA_BUNDLE=CA if os.path.exists(CA) else None, GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT=60):
        for sc in scenes:
            with rasterio.open(sc["href"] + "?" + token()) as ds:
                if crs is None:
                    crs = ds.crs
                    pt = transform("EPSG:4326", ds.crs, [lon], [lat])
                    cx, cy, h = float(pt[0][0]), float(pt[1][0]), side_m / 2.0
                    bounds = (cx - h, cy - h, cx + h, cy + h)
                elif ds.crs != crs:
                    continue                                    # a neighbour in the next UTM zone: rare, and a band is better than a misregistered fill
                w = from_bounds(bounds[0], bounds[1], bounds[2], bounds[3], ds.transform)
                a = np.asarray(ds.read([1, 2, 3], window=w, out_shape=(3, px, px), boundless=True, fill_value=0))
            gap = out.max(axis=0) == 0
            out[:, gap] = a[:, gap]
            if not gap.any() or not (out.max(axis=0) == 0).any():
                break
    return out, bounds, crs


def outline_pixels(rings, crs, bounds, px: int = PX) -> list:
    """Lon/lat rings as pixel rings in the rendered window."""
    from rasterio.warp import transform
    x0, y0, x1, y1 = bounds
    sx, sy = px / (x1 - x0), px / (y1 - y0)
    out = []
    for ring in rings or []:
        pt = transform("EPSG:4326", crs, [c[0] for c in ring], [c[1] for c in ring])
        out.append([((x - x0) * sx, (y1 - y) * sy) for x, y in zip(pt[0], pt[1])])
    return out


def render(rgb, side_m: float, radius_m: float, date: str, county: str, apn: str, outline_px=None,
           area: bool = True) -> bytes:
    """The PNG: the window, the parcel-sized circle, the parcel's outline
    when one is known (pixel rings), a centre mark, the caption strip with
    the date and the source. Where the roll gives no acreage (area false)
    the label calls the circle the centroid, not the parcel's area."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.load_default(size=14)
    except TypeError:                                   # Pillow before 10.1 sizes no default font
        font = ImageFont.load_default()
    img = Image.fromarray(np.moveaxis(rgb, 0, -1).astype("uint8"), "RGB")
    px = img.width
    d = ImageDraw.Draw(img, "RGBA")
    c = px / 2.0; r = radius_m / side_m * px
    d.ellipse([c - r, c - r, c + r, c + r], outline=(255, 230, 0, 230), width=3)
    for ring in outline_px or []:
        if len(ring) >= 3:
            d.polygon([(float(x), float(y)) for x, y in ring], outline=(0, 229, 255, 240), width=3)
    d.line([c - 10, c, c + 10, c], fill=(255, 230, 0, 230), width=2); d.line([c, c - 10, c, c + 10], fill=(255, 230, 0, 230), width=2)
    # a scale bar: a round number of metres that fits a fifth of the window
    bar = 10 ** math.floor(math.log10(side_m / 5)); bar = bar * (5 if side_m / 5 >= 5 * bar else 2 if side_m / 5 >= 2 * bar else 1)
    bpx = bar / side_m * px
    # the scale bar bottom-left, the caption top-left: two strips that never meet
    d.rectangle([0, px - 30, 40 + bpx + d.textlength(f"{bar:,.0f} m", font=font), px], fill=(0, 0, 0, 150))
    d.line([12, px - 15, 12 + bpx, px - 15], fill=(255, 255, 255, 255), width=3)
    d.text((18 + bpx, px - 23), f"{bar:,.0f} m", fill=(255, 255, 255, 255), font=font)
    circle = "the parcel's area" if area else "the centroid (no acreage on the roll)"
    label = (f"NAIP {date} · USDA · yellow circle: {circle}"
             + (" · cyan: the parcel's outline (TxGIO StratMap)" if outline_px else ""))
    d.rectangle([0, 0, 24 + d.textlength(label, font=font), 30], fill=(0, 0, 0, 150))
    d.text((12, 7), label, fill=(255, 255, 255, 255), font=font)
    out = BytesIO(); img.save(out, "PNG", optimize=True)
    return out.getvalue()


def paths(county: str, apn: str, root: str | None = None) -> tuple[str, str]:
    safe = lambda s: "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(s))[:80]
    d = os.path.join(root or AERIALS, safe(county))
    return os.path.join(d, safe(apn) + ".png"), os.path.join(d, safe(apn) + ".json")


def cached(county: str, apn: str, root: str | None = None) -> dict | None:
    png, meta = paths(county, apn, root)
    if os.path.exists(png) and os.path.exists(meta):
        with open(meta, encoding="utf-8") as fh:
            m = json.load(fh)
        m["png"] = png
        return m
    return None


def fetch(county: str, apn: str, lon: float, lat: float, acres, root: str | None = None, outline=None) -> dict | None:
    """The cached aerial, fetched if it is not there — re-rendered once when
    an outline has arrived since it was drawn. None when NAIP has no scene
    at the point or the services are out of reach — the caller says 'no
    aerial', never a blank."""
    hit = cached(county, apn, root)
    if hit and (hit.get("outline") or not outline):
        return hit
    try:
        side, radius = window_side_m(acres), circle_radius_m(acres)
        scenes = newest_scenes(lon, lat, side)
        if not scenes:
            return hit
        scene = scenes[0]
        rgb, bounds, crs = read_window(scenes, lon, lat, side)
        opx = outline_pixels(outline.get("rings"), crs, bounds) if outline else None
        png = render(rgb, side, radius, scene["date"], county, apn, opx, area=_acreage(acres) is not None)
    except Exception:
        return hit
    png_path, meta_path = paths(county, apn, root)
    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    meta = {"scene": scene["id"], "scenes": [sc["id"] for sc in scenes], "date": scene["date"], "gsd_m": scene["gsd"], "side_m": round(side), "radius_m": round(radius),
            "source": "USDA NAIP via the Microsoft Planetary Computer (public domain)", "fetched": time.strftime("%Y-%m-%d"), "outline": bool(outline)}
    tmp = png_path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(png)
    os.replace(tmp, png_path)
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    meta["png"] = png_path
    return meta


def _acreage(v) -> float | None:
    """A parcel's acres where the roll gives a positive figure, else None."""
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0
    return float(v) if ok else None


def _acres(n: float) -> str:
    """An acreage with its noun: two decimals under one acre, one under ten, whole above, and one acre as one."""
    return "1 acre" if n == 1 else f"{n:,.2f} acres" if n < 1 else f"{n:,.1f} acres" if n < 10 else f"{n:,.0f} acres"


def alt_text(meta: dict, county: str, apn: str, acres) -> str:
    """What a reader who cannot see the image is told. A size the image's record lacks is left out, and a parcel
    with no acreage on the roll is said to have none: its circle, drawn on the centroid, is not the parcel's area.
    It said 0 acres, 0 m across and a radius of 0 m of a figure that was missing."""
    n = _acreage(acres)
    side, r = meta.get("side_m"), meta.get("radius_m")
    across = f", about {side:,.0f} m across" if isinstance(side, (int, float)) and side > 0 else ""
    radius = f"radius {r:,.0f} m" if isinstance(r, (int, float)) and r > 0 else ""
    if n is not None:
        circle = f"a circle of the parcel's own area ({_acres(n)}" + (f", {radius})" if radius else ")")
        circle, note = circle + " drawn on it", ""
    else:
        circle = "a circle drawn on its centroid" + (f" ({radius})" if radius else "")
        note = "; the roll gives no acreage, so the circle is not the parcel's area"
    return (f"Aerial photograph, NAIP {meta.get('date') or 'undated'} at {meta.get('gsd_m') or 0.6} m{across}, "
            f"centred on {county} parcel {apn} with {circle}"
            + (" and the parcel's outline from TxGIO's StratMap layer" if meta.get("outline") else "")
            + note + "; what the camera saw on that day, not a survey.")

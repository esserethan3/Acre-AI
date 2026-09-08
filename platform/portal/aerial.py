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


def newest_scene(lon: float, lat: float) -> dict | None:
    body = json.dumps({"collections": ["naip"], "intersects": {"type": "Point", "coordinates": [lon, lat]}, "limit": 1,
                       "sortby": [{"field": "datetime", "direction": "desc"}]}).encode()
    feats = _get(STAC, body).get("features") or []
    if not feats:
        return None
    f = feats[0]
    href = f["assets"]["image"]["href"]
    host = href.split("/")[2]
    if not host.endswith(BLOB_SUFFIX):
        return None
    return {"id": f["id"], "date": (f["properties"].get("datetime") or "")[:10], "gsd": f["properties"].get("gsd"), "href": href}


def token() -> str:
    if not _token or _token.get("until", 0) < time.time() + 300:
        t = _get(TOKEN)
        _token.update({"token": t["token"], "until": time.time() + 45 * 60})
    return _token["token"]


def read_window(href: str, lon: float, lat: float, side_m: float, px: int = PX):
    """RGB uint8 array (3, px, px) of the square window centred on the point,
    and the window's bounds in the scene's CRS."""
    import numpy as np, rasterio
    from rasterio.warp import transform
    from rasterio.windows import from_bounds
    with rasterio.Env(CURL_CA_BUNDLE=CA if os.path.exists(CA) else None, GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT=60):
        with rasterio.open(href + "?" + token()) as ds:
            pt = transform("EPSG:4326", ds.crs, [lon], [lat])
            cx, cy, h = float(pt[0][0]), float(pt[1][0]), side_m / 2.0
            w = from_bounds(cx - h, cy - h, cx + h, cy + h, ds.transform)
            a = ds.read([1, 2, 3], window=w, out_shape=(3, px, px), boundless=True, fill_value=0)
    return np.asarray(a), (cx - h, cy - h, cx + h, cy + h)


def render(rgb, side_m: float, radius_m: float, date: str, county: str, apn: str) -> bytes:
    """The PNG: the window, the parcel-sized circle, a centre mark, the
    caption strip with the date and the source."""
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
    d.line([c - 10, c, c + 10, c], fill=(255, 230, 0, 230), width=2); d.line([c, c - 10, c, c + 10], fill=(255, 230, 0, 230), width=2)
    # a scale bar: a round number of metres that fits a fifth of the window
    bar = 10 ** math.floor(math.log10(side_m / 5)); bar = bar * (5 if side_m / 5 >= 5 * bar else 2 if side_m / 5 >= 2 * bar else 1)
    bpx = bar / side_m * px
    d.rectangle([0, px - 30, px, px], fill=(0, 0, 0, 150))
    d.line([12, px - 15, 12 + bpx, px - 15], fill=(255, 255, 255, 255), width=3)
    d.text((18 + bpx, px - 23), f"{bar:,.0f} m", fill=(255, 255, 255, 255), font=font)
    label = f"NAIP {date} · USDA · the circle is the parcel's area"
    d.text((px - 12 - d.textlength(label, font=font), px - 23), label, fill=(255, 255, 255, 255), font=font)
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


def fetch(county: str, apn: str, lon: float, lat: float, acres, root: str | None = None) -> dict | None:
    """The cached aerial, fetched if it is not there. None when NAIP has no
    scene at the point or the services are out of reach — the caller says
    'no aerial', never a blank."""
    hit = cached(county, apn, root)
    if hit:
        return hit
    try:
        scene = newest_scene(lon, lat)
        if not scene:
            return None
        side, radius = window_side_m(acres), circle_radius_m(acres)
        rgb, _ = read_window(scene["href"], lon, lat, side)
        png = render(rgb, side, radius, scene["date"], county, apn)
    except Exception:
        return None
    png_path, meta_path = paths(county, apn, root)
    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    meta = {"scene": scene["id"], "date": scene["date"], "gsd_m": scene["gsd"], "side_m": round(side), "radius_m": round(radius),
            "source": "USDA NAIP via the Microsoft Planetary Computer (public domain)", "fetched": time.strftime("%Y-%m-%d")}
    tmp = png_path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(png)
    os.replace(tmp, png_path)
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    meta["png"] = png_path
    return meta


def alt_text(meta: dict, county: str, apn: str, acres) -> str:
    """What a reader who cannot see the image is told."""
    return (f"Aerial photograph, NAIP {meta.get('date') or 'undated'} at {meta.get('gsd_m') or 0.6} m, about {meta.get('side_m') or 0:,.0f} m across, "
            f"centred on {county} parcel {apn} with a circle of the parcel's own area ({acres or 0:,.0f} acres, radius {meta.get('radius_m') or 0:,.0f} m) drawn on it; "
            "what the camera saw on that day, not a survey.")

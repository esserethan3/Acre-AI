"""
changes — Historical Change Detection: two NAIP windows on the same ground,
years apart, compared for what was cleared, built, paved, dug or planted on
and around a parcel.

The aerial shows one day. The archive holds the same window every two or
three years back to 2010 or so (USDA NAIP, four bands — red, green, blue and
near-infrared — via the Microsoft Planetary Computer), so the question a
buyer asks on the ground — "what has happened here since?" — can be asked
of the photographs: the earlier and the later year read on one grid, the
later shifted onto the earlier by phase correlation where the orthophotos
disagree by a few metres, its bands normalised to the earlier over the
pixels that did not change, and the vegetation index (NDVI), the water index
(NDWI) and the brightness differenced. A pixel that lost its vegetation is
cleared ground, or a new roof, paving or bare earth where it is bright; one
that gained water is a pond or a tank; one that lost it a pond drained; one
that greened is regrowth, planting or irrigation. Patches under a tenth of an
acre are dropped, a patch four times longer than wide is called linear — a
road, a drive, a line's corridor — and each patch is placed on the tract or
around it.

The controls the method needs are reported with every answer, because the
impostors are known: a shift between the orthophotos makes edge-shaped
phantom change (measured, corrected, stated); a camera's gain makes
brightness change (normalised, stated); a June and an October photograph
differ in phenology (the months are stated and a season mismatch is
flagged); the threshold is a robust multiple of the difference's spread, and
the changed acres at a lower and a higher multiple are stated so a fragile
detection says so. A photograph is what the camera saw on two days; it is
not a permit search, a survey or a site visit.
"""
from __future__ import annotations
import json, math, os, sys, time
from io import BytesIO

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import aerial                                                      # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CHANGES = os.environ.get("ACRE_CHANGES") or os.path.join(ROOT, "cad_local", "changes")
SQM_PER_ACRE = 4046.8564224
PX = 768                    # the window's pixels a side — the aerial's
K = 2.0                     # the threshold: K robust standard deviations of the index difference
MMU_ACRES = 0.1             # the minimum mapping unit: a patch under a tenth of an acre is noise or a shadow
MAX_SHIFT_PX = 12           # a phase-correlation shift beyond this is not trusted (the two photographs are not the same ground)
ELONGATED = 4.0             # a patch this much longer than wide is linear: a road, a drive, a corridor
SPAN_YEARS = 10             # the default pair: the latest year and the earliest within a decade of it
SEASON_MONTHS = 2           # photographs more than two months apart in the calendar are a phenology risk
MIN_DNDVI = 0.10            # an index difference under this is not change whatever the spread — two NAIP years disagree by about that on unchanged ground
MIN_DNDWI = 0.10
PIF_DNDVI = 0.05            # a pixel whose vegetation index moved less than this is a pseudo-invariant pixel for the radiometric fit
NDWI_WATER = 0.15           # water on the later (earlier) day: the water index above this and the near-infrared dark
NIR_WATER_MAX = 90.0        # water absorbs near-infrared: a pixel brighter than this in NIR is a roof or soil, not a pond
KINDS = {
    "cleared": {"label": "Cleared or graded", "colour": (255, 140, 0), "hex": "#ff8c00", "means": "vegetation lost — trees, brush or crop removed; grading, a burn or a drought year read the same way"},
    "hard": {"label": "New hard surface", "colour": (230, 30, 30), "hex": "#e61e1e", "means": "vegetation lost and the ground bright — a roof, paving, caliche or bare earth; the aerial says which"},
    "water_new": {"label": "New water", "colour": (30, 120, 255), "hex": "#1e78ff", "means": "a pond, a tank or standing water where there was ground"},
    "water_gone": {"label": "Water gone", "colour": (120, 80, 160), "hex": "#7850a0", "means": "a pond drained, filled or dry on the later day"},
    "greened": {"label": "Greened", "colour": (30, 170, 60), "hex": "#1eaa3c", "means": "vegetation gained — regrowth, planting, irrigation or a wetter year"},
}
ORDER = ["hard", "cleared", "water_new", "water_gone", "greened"]


def _ctx():
    return aerial._ctx()


def scenes_by_year(lon: float, lat: float, side_m: float) -> dict[str, list[dict]]:
    """Every NAIP year with a scene touching the window, the scene under the
    centroid first in each year."""
    dx, dy = side_m / 2.0 / (111320.0 * max(0.2, math.cos(math.radians(lat)))), side_m / 2.0 / 110540.0
    body = json.dumps({"collections": ["naip"], "bbox": [lon - dx, lat - dy, lon + dx, lat + dy], "limit": 120}).encode()
    out: dict[str, list[dict]] = {}
    for f in aerial._get(aerial.STAC, body).get("features") or []:
        href = f["assets"]["image"]["href"]
        if not href.split("/")[2].endswith(aerial.BLOB_SUFFIX):
            continue
        b = f.get("bbox") or [0, 0, 0, 0]
        s = {"id": f["id"], "date": (f["properties"].get("datetime") or "")[:10], "gsd": f["properties"].get("gsd"), "href": href,
             "under": b[0] <= lon <= b[2] and b[1] <= lat <= b[3]}
        out.setdefault(s["date"][:4], []).append(s)
    for y in out:
        out[y].sort(key=lambda s: (not s["under"], s["date"]))
    return dict(sorted(out.items()))


def default_pair(years: list[str]) -> tuple[str, str] | None:
    """The latest year and the earliest within a decade of it; None with fewer than two years."""
    ys = sorted(set(years))
    if len(ys) < 2:
        return None
    late = ys[-1]
    early = [y for y in ys[:-1] if int(late) - int(y) <= SPAN_YEARS]
    return (early[0] if early else ys[-2]), late


def read4(scenes: list[dict], lon: float, lat: float, side_m: float, px: int = PX, crs=None, bounds: tuple[float, float, float, float] | None = None):
    """Four-band float array (4, px, px) — red, green, blue, near-infrared —
    of the square window, composited from the scenes in order on the grid
    given (or the first scene's), and the grid it is on."""
    import numpy as np, rasterio
    from rasterio.warp import transform
    from rasterio.windows import from_bounds
    out = np.zeros((4, px, px), dtype="float32")
    with rasterio.Env(CURL_CA_BUNDLE=aerial.CA if os.path.exists(aerial.CA) else None, GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT=60):
        for sc in scenes:
            with rasterio.open(sc["href"] + "?" + aerial.token()) as ds:
                if crs is None:
                    crs = ds.crs
                    pt = transform("EPSG:4326", ds.crs, [lon], [lat])
                    cx, cy, h = float(pt[0][0]), float(pt[1][0]), side_m / 2.0
                    bounds = (cx - h, cy - h, cx + h, cy + h)
                elif ds.crs != crs:
                    continue
                if ds.count < 4:
                    continue                                    # a three-band year cannot give an infrared index
                bb = bounds if bounds is not None else (0.0, 0.0, 0.0, 0.0)
                w = from_bounds(bb[0], bb[1], bb[2], bb[3], ds.transform)
                a = np.asarray(ds.read([1, 2, 3, 4], window=w, out_shape=(4, px, px), boundless=True, fill_value=0)).astype("float32")
            gap = out.max(axis=0) == 0
            out[:, gap] = a[:, gap]
            if not (out.max(axis=0) == 0).any():
                break
    if bounds is None or crs is None:
        raise RuntimeError("no scene could be read on the window")
    return out, bounds, crs


def _gray(a):
    return a[:3].mean(axis=0)


def coregister(a, b, max_shift: int = MAX_SHIFT_PX):
    """The integer pixel shift (dy, dx) that lays b on a, by phase correlation
    of their grey images; b rolled by it when the shift is within reach.
    Returns (b_aligned, (dy, dx), peak) — the shift is zero and b untouched
    when the peak is out of reach."""
    import numpy as np
    ga, gb = _gray(a), _gray(b)
    valid = (ga > 0) & (gb > 0)
    if valid.sum() < 100:
        return b, (0, 0), 0.0
    ga = np.where(valid, ga - ga[valid].mean(), 0.0); gb = np.where(valid, gb - gb[valid].mean(), 0.0)
    fa, fb = np.fft.fft2(ga), np.fft.fft2(gb)
    cross = fa * np.conj(fb)
    denom = np.abs(cross); denom[denom == 0] = 1.0
    corr = np.real(np.fft.ifft2(cross / denom))
    n0, n1 = corr.shape
    iy, ix = np.unravel_index(int(np.argmax(corr)), corr.shape)
    dy = int(iy) if iy <= n0 // 2 else int(iy) - n0
    dx = int(ix) if ix <= n1 // 2 else int(ix) - n1
    peak = float(corr[iy, ix])
    if abs(dy) > max_shift or abs(dx) > max_shift or (dy == 0 and dx == 0):
        return b, (0, 0), peak
    out = np.roll(b, (dy, dx), axis=(1, 2))
    # the rolled-in edge is not this ground: blank it so it reads as unread
    if dy > 0:
        out[:, :dy, :] = 0
    elif dy < 0:
        out[:, dy:, :] = 0
    if dx > 0:
        out[:, :, :dx] = 0
    elif dx < 0:
        out[:, :, dx:] = 0
    return out, (dy, dx), peak


def normalise(a, b):
    """b's bands fitted to a's over the pseudo-invariant pixels — the half
    whose grey difference is smallest — by a linear gain and offset each;
    returns (b_normalised, [(gain, offset) per band])."""
    import numpy as np
    ga, gb = _gray(a), _gray(b)
    valid = (ga > 0) & (gb > 0)
    if valid.sum() < 100:
        return b, [(1.0, 0.0)] * 4
    eps = 1e-6
    va = (a[3] - a[0]) / (a[3] + a[0] + eps); vb = (b[3] - b[0]) / (b[3] + b[0] + eps)
    pif = valid & (np.abs(vb - va) < PIF_DNDVI)                  # the vegetation index is a ratio — gain-blind — so a pixel it says is unchanged is a candidate invariant
    if pif.sum() < 200:
        pif = valid
    out = b.copy(); fits = []
    for i in range(4):
        x, y = b[i][pif].astype("float64"), a[i][pif].astype("float64")
        g, o = 1.0, 0.0
        for _ in range(2):                                       # a least-squares line, then again without the residual outliers (the pixels that did change)
            if x.std() < 1e-6:
                break
            g = float(np.cov(x, y, bias=True)[0, 1] / x.var()); o = float(y.mean() - g * x.mean())
            r = y - (g * x + o)
            mad = float(np.median(np.abs(r - np.median(r)))) * 1.4826 or float(r.std()) or 1e-3
            keep = np.abs(r) < 2.5 * mad
            if keep.sum() < 100:
                break
            x, y = x[keep], y[keep]
        if not 0.5 <= g <= 2.0:                                  # a fit that far off is not a camera — leave the band alone
            g, o = 1.0, 0.0
        out[i] = np.where(valid, np.clip(b[i] * g + o, 0, 255), 0)
        fits.append((round(g, 3), round(o, 2)))
    return out, fits


def indices(a):
    """NDVI, NDWI (green against near-infrared) and brightness, smoothed 3×3; 0 where unread."""
    import numpy as np
    from scipy import ndimage
    r, g, _b, n = a[0], a[1], a[2], a[3]
    eps = 1e-6
    ndvi = (n - r) / (n + r + eps); ndwi = (g - n) / (g + n + eps); bright = a[:3].mean(axis=0)
    valid = a.max(axis=0) > 0
    sm = lambda x: ndimage.uniform_filter(np.where(valid, x, 0.0), 3)
    return sm(ndvi), sm(ndwi), sm(bright), ndimage.binary_erosion(valid, iterations=2)


def classify(a, b, k: float = K):
    """Per-pixel change class code (0 none; 1..5 in ORDER) between two
    four-band windows on one grid, and the thresholds used."""
    import numpy as np
    from scipy import ndimage
    va, wa, ba, oka = indices(a); vb, wb, bb, okb = indices(b)
    ok = np.asarray(oka, dtype=bool) & np.asarray(okb, dtype=bool)
    dv = vb - va; dw = wb - wa
    na, nb = a[3], b[3]
    def robust_sd(x):
        if x.size == 0:
            return 0.0
        m = np.median(x)
        sd = float(1.4826 * np.median(np.abs(x - m)))
        if sd == 0.0:                                            # a synthetic pair with no noise at all: the middle two-thirds' spread, else nothing (the floor stands)
            lo, hi = np.percentile(x, [16, 84]); sd = float(hi - lo) / 2.0
        return sd
    tv = max(k * robust_sd(dv[ok]), MIN_DNDVI); tw = max(k * robust_sd(dw[ok]), MIN_DNDWI)
    bright_hi = float(np.percentile(bb[ok], 75)) if ok.any() else 255.0
    lost = ok & (dv < -tv) & (va > 0.25)
    gained = ok & (dv > tv) & (vb > 0.25)
    water_new = ok & (dw > tw) & (wb > NDWI_WATER) & (wa < 0.05) & (nb < NIR_WATER_MAX)
    water_gone = ok & (dw < -tw) & (wa > NDWI_WATER) & (wb < 0.05) & (na < NIR_WATER_MAX)
    hard = lost & (bb > bright_hi) & (vb < 0.2) & ~water_new
    code = np.zeros(a.shape[1:], dtype="uint8")
    masks = {"water_new": water_new, "water_gone": water_gone, "hard": hard, "cleared": lost & ~hard & ~water_new, "greened": gained & ~water_gone}
    for kind in ("water_new", "water_gone", "hard", "cleared", "greened"):        # water first: a new pond lost its vegetation too
        m = ndimage.binary_opening(masks[kind], iterations=1)   # slivers a pixel wide are registration edges, not change
        code[(code == 0) & m] = ORDER.index(kind) + 1
    return code, {"ndvi": round(tv, 4), "ndwi": round(tw, 4), "bright_hi": round(bright_hi, 1), "k": k, "valid_share": round(float(ok.mean()), 4)}


def patches(code, m_per_px: float, inside_mask=None, min_acres: float = MMU_ACRES) -> list[dict]:
    """The connected patches of each class at or above the minimum mapping
    unit: acres, share on the tract, elongation, centre (pixels), box."""
    import numpy as np
    from scipy import ndimage
    px_acre = m_per_px * m_per_px / SQM_PER_ACRE
    out = []
    for i, kind in enumerate(ORDER, start=1):
        lab, n = ndimage.label(code == i)  # type: ignore[misc]
        n = int(n)
        if not n:
            continue
        idx = np.arange(1, n + 1)
        sizes = ndimage.sum(np.ones_like(lab), lab, idx)
        for j, sz in zip(idx, sizes):
            acres = float(sz) * px_acre
            if acres < min_acres:
                continue
            ys, xs = np.nonzero(lab == j)
            inside = float(inside_mask[ys, xs].mean()) if inside_mask is not None else None
            cov = np.cov(np.vstack([xs, ys]).astype("float64")) if len(xs) > 2 else np.eye(2)
            ev = np.linalg.eigvalsh(cov)
            elong = float(math.sqrt(max(ev[1], 1e-9) / max(ev[0], 1e-9)))
            out.append({"kind": kind, "label": KINDS[kind]["label"], "acres": round(acres, 2), "inside_share": None if inside is None else round(inside, 2),
                        "on_tract": None if inside is None else inside >= 0.5, "linear": elong >= ELONGATED, "elongation": round(elong, 1),
                        "cx": int(xs.mean()), "cy": int(ys.mean()), "box": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]})
    out.sort(key=lambda p: (not p["on_tract"] if p["on_tract"] is not None else 0, ORDER.index(p["kind"]), -p["acres"]))
    return out


def inside_mask(rings, crs, bounds, px: int = PX):
    """A boolean (px, px) mask of the parcel's outline in the window, or None without an outline."""
    import numpy as np
    from PIL import Image, ImageDraw
    if not rings:
        return None
    img = Image.new("L", (px, px), 0)
    d = ImageDraw.Draw(img)
    for ring in aerial.outline_pixels(rings, crs, bounds, px):
        if len(ring) >= 3:
            d.polygon([(float(x), float(y)) for x, y in ring], fill=255)
    return np.asarray(img) > 0


def _months_apart(d1: str, d2: str) -> int | None:
    try:
        m1, m2 = int(d1[5:7]), int(d2[5:7])
    except (ValueError, TypeError, IndexError):
        return None
    d = abs(m1 - m2)
    return min(d, 12 - d)


def totals(ps: list[dict]) -> dict:
    """Acres by kind on the tract and around it."""
    on: dict = {}; around: dict = {}
    for p in ps:
        tgt = on if p.get("on_tract") else around
        tgt[p["kind"]] = round(tgt.get(p["kind"], 0.0) + p["acres"], 2)
    return {"on_tract": on, "around": around, "on_tract_acres": round(sum(on.values()), 2), "around_acres": round(sum(around.values()), 2)}


def compare(a, b, side_m: float, mask=None, k: float = K) -> dict:
    """The full comparison of two windows: co-registration, normalisation,
    the classes, the patches, the totals and the sensitivity at k ± 0.5."""
    m_per_px = side_m / a.shape[1]
    b2, shift, peak = coregister(a, b)
    b3, fits = normalise(a, b2)
    code, thr = classify(a, b3, k)
    ps = patches(code, m_per_px, mask)
    sens = {}
    for kk in (k - 0.5, k + 0.5):
        c2, _ = classify(a, b3, kk)
        t2 = totals(patches(c2, m_per_px, mask))
        sens[f"{kk:g}"] = {"on_tract_acres": t2["on_tract_acres"], "around_acres": t2["around_acres"], "on_tract_kinds": sorted(t2["on_tract"])}
    t = totals(ps)
    lo, hi = sens[f"{k - 0.5:g}"], sens[f"{k + 0.5:g}"]
    fragile = (lo["on_tract_acres"] > 3 * max(hi["on_tract_acres"], 0.05)) or (set(lo["on_tract_kinds"]) != set(hi["on_tract_kinds"]))
    return {"code": code, "patches": ps, "totals": t, "thresholds": thr, "shift_px": list(shift), "shift_m": round(math.hypot(*shift) * m_per_px, 1), "peak": round(peak, 4),
            "fits": fits, "sensitivity": sens, "fragile": fragile, "m_per_px": round(m_per_px, 2)}


def render(a, b, code, side_m: float, dates: tuple[str, str], outline_px=None, px: int = PX) -> bytes:
    """Three panels — the earlier year, the later year, the later year with
    the change classes painted and the outline — with a caption strip."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.load_default(size=14)
    except TypeError:
        font = ImageFont.load_default()
    px = int(code.shape[0])                                      # the arrays' own size, whatever was asked
    w = px // 2
    def panel(arr):
        img = Image.fromarray(np.clip(np.moveaxis(arr[:3], 0, -1), 0, 255).astype("uint8"), "RGB")
        return img.resize((w, w), Image.Resampling.BILINEAR)
    pa, pb = panel(a), panel(b)
    over = np.zeros((px, px, 4), dtype="uint8")
    for i, kind in enumerate(ORDER, start=1):
        r, g, bl = KINDS[kind]["colour"]
        over[code == i] = (r, g, bl, 170)
    pc = panel(b).convert("RGBA")
    pc.alpha_composite(Image.fromarray(over, "RGBA").resize((w, w), Image.Resampling.NEAREST))
    pc = pc.convert("RGB")
    out = Image.new("RGB", (3 * w + 8, w + 30), (20, 20, 20))
    for i, (img, cap) in enumerate([(pa, f"NAIP {dates[0]}"), (pb, f"NAIP {dates[1]}"), (pc, f"what changed, {dates[0][:4]} to {dates[1][:4]}")]):
        d = ImageDraw.Draw(img, "RGBA")
        for ring in outline_px or []:
            if len(ring) >= 3:
                d.polygon([(float(x) * w / px, float(y) * w / px) for x, y in ring], outline=(0, 229, 255, 240), width=2)
        d.rectangle([0, 0, 16 + d.textlength(cap, font=font), 24], fill=(0, 0, 0, 150))
        d.text((8, 4), cap, fill=(255, 255, 255, 255), font=font)
        out.paste(img, (i * (w + 4), 0))
    d = ImageDraw.Draw(out)
    x = 8
    for kind in ORDER:
        d.rectangle([x, w + 9, x + 12, w + 21], fill=KINDS[kind]["colour"])
        d.text((x + 16, w + 7), KINDS[kind]["label"], fill=(235, 235, 235), font=font)
        x += 28 + d.textlength(KINDS[kind]["label"], font=font)
    bar = 10 ** math.floor(math.log10(side_m / 5)); bar = bar * (5 if side_m / 5 >= 5 * bar else 2 if side_m / 5 >= 2 * bar else 1)
    bpx = bar / side_m * w
    d.line([3 * w + 8 - 12 - bpx, w + 15, 3 * w + 8 - 12, w + 15], fill=(255, 255, 255), width=3)
    d.text((3 * w + 8 - 12 - bpx - 8 - d.textlength(f"{bar:,.0f} m", font=font), w + 7), f"{bar:,.0f} m", fill=(235, 235, 235), font=font)
    buf = BytesIO(); out.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def paths(county: str, apn: str, root: str | None = None, years: tuple[str, str] | None = None) -> tuple[str, str]:
    """Where a comparison is kept, its picture and its figures: the parcel's own, or that of two years somebody chose
    (`years`), in a folder of its own."""
    safe = lambda s: "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in str(s))[:80]
    d = os.path.join(root or CHANGES, safe(county), *(["-".join(years)] if years else []))
    return os.path.join(d, safe(apn) + ".png"), os.path.join(d, safe(apn) + ".json")


def cached(county: str, apn: str, root: str | None = None, years: tuple[str, str] | None = None) -> dict | None:
    """The comparison on file: the parcel's own, or that of two years somebody chose."""
    png, meta = paths(county, apn, root, years)
    if os.path.exists(png) and os.path.exists(meta):
        with open(meta, encoding="utf-8") as fh:
            m = json.load(fh)
        m["png"] = png
        return m
    return None


def build(county: str, apn: str, lon: float, lat: float, acres, outline=None, root: str | None = None, years: tuple[str, str] | None = None, fetch: bool = True) -> dict | None:
    """The comparison for the parcel — cached; a different pair of years that
    is asked for is kept beside it, so the pages and memos of everybody else
    go on showing the parcel's own (until 2026-12-29 the last pair asked for
    took its place). None when NAIP holds fewer than two years at the point,
    when the services are out of reach, or without a fetch and without a
    cache."""
    own = cached(county, apn, root)
    pair_of = (own["from"], own["to"]) if own else None
    # (a pair that somebody chose before that date still stands in the parcel's own place: a look that may ask for the
    # photographs puts the parcel's own back)
    chosen = own is not None and pair_of != default_pair(own.get("years") or [])
    if own and (pair_of == years if years else not (chosen and fetch)):
        return own
    hit = cached(county, apn, root, years) if years else own
    if not fetch or (hit and years):
        return hit
    try:
        side, radius = aerial.window_side_m(acres), aerial.circle_radius_m(acres)
        by_year = scenes_by_year(lon, lat, side)
        avail = sorted(by_year)
        usual = default_pair(avail)
        pair = years if years and years[0] in by_year and years[1] in by_year and years[0] < years[1] else usual
        if not pair:
            return hit
        a, bounds, crs = read4(by_year[pair[0]], lon, lat, side)
        b, _, _ = read4(by_year[pair[1]], lon, lat, side, crs=crs, bounds=bounds)
        rings = (outline or {}).get("rings")
        npx = int(a.shape[1])
        mask = inside_mask(rings, crs, bounds, npx)
        cmp = compare(a, b, side, mask)
        opx = aerial.outline_pixels(rings, crs, bounds, npx) if rings else None
        d0, d1 = by_year[pair[0]][0]["date"], by_year[pair[1]][0]["date"]
        png = render(a, b, cmp["code"], side, (d0, d1), opx)
    except Exception:
        return hit
    from rasterio.warp import transform as _tf
    m_per_px = cmp["m_per_px"]
    for p in cmp["patches"]:
        x = bounds[0] + (p["cx"] + 0.5) * m_per_px; y = bounds[3] - (p["cy"] + 0.5) * m_per_px
        ll = _tf(crs, "EPSG:4326", [x], [y])
        p["lon"], p["lat"] = round(float(ll[0][0]), 6), round(float(ll[1][0]), 6)
    months = _months_apart(d0, d1)
    meta = {"county": county, "apn": apn, "from": pair[0], "to": pair[1], "date_from": d0, "date_to": d1, "years": avail,
            "scenes": {pair[0]: [s["id"] for s in by_year[pair[0]]], pair[1]: [s["id"] for s in by_year[pair[1]]]},
            "gsd_from": by_year[pair[0]][0]["gsd"], "gsd_to": by_year[pair[1]][0]["gsd"], "side_m": round(side), "radius_m": round(radius), "m_per_px": m_per_px,
            "outline": bool(rings), "patches": cmp["patches"], "totals": cmp["totals"], "thresholds": cmp["thresholds"], "shift_px": cmp["shift_px"], "shift_m": cmp["shift_m"],
            "fits": cmp["fits"], "sensitivity": cmp["sensitivity"], "fragile": cmp["fragile"], "season_months_apart": months, "season_mismatch": months is not None and months > SEASON_MONTHS,
            "source": "USDA NAIP via the Microsoft Planetary Computer (public domain)", "fetched": time.strftime("%Y-%m-%d"),
            "notes": ["Two photographs, two days: what the camera saw, read by index differences at typical thresholds — not a permit search, a survey or a site visit; the aerial and the roll's improvement value say what a patch is.",
                      "The later year is shifted onto the earlier by phase correlation and its bands fitted to the earlier over the pixels that did not change; a season mismatch, a wet or a dry year and a shadow read as change too, and the sensitivity line says how firm the count is."]}
    png_path, meta_path = paths(county, apn, root, None if pair == usual else pair)
    os.makedirs(os.path.dirname(png_path), exist_ok=True)
    tmp = png_path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(png)
    os.replace(tmp, png_path)
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    meta["png"] = png_path
    return meta


def _kinds_line(d: dict) -> str:
    return ", ".join(f"{KINDS[k]['label'].lower()} {d[k]:,.1f}" for k in ORDER if d.get(k))


def facts(m: dict | None) -> list[str]:
    """The lines the engine, the page and the memo carry."""
    if not m:
        return []
    t = m.get("totals") or {}
    on, around = t.get("on_tract") or {}, t.get("around") or {}
    span = f"NAIP {m.get('date_from')} → {m.get('date_to')}"
    out = []
    ps = m.get("patches") or []
    n_on = sum(1 for p in ps if p.get("on_tract"))
    if not m.get("outline"):
        allk = {}
        for p in ps:
            allk[p["kind"]] = round(allk.get(p["kind"], 0.0) + p["acres"], 2)
        out.append(f"change since {span}, in a window about {m.get('side_m', 0):,.0f} m across (no outline held, so the tract is not told from its neighbours): " + (_kinds_line(allk) or "no patch of a tenth of an acre or more"))
    elif on:
        out.append(f"change on the tract since {span}: {_kinds_line(on)} — {t.get('on_tract_acres', 0):,.1f} acres in {n_on} patch{'es' if n_on != 1 else ''}")
    else:
        out.append(f"no change on the tract since {span} at a tenth of an acre or more — no clearing, no new roof or paving, no new pond the photographs show")
    if m.get("outline"):
        out.append(f"around the tract, within the window: " + (_kinds_line(around) + f" — {t.get('around_acres', 0):,.1f} acres" if around else "nothing at a tenth of an acre or more"))
    lin = [p for p in ps if p.get("linear") and p.get("on_tract")]
    if lin:
        out.append(f"{len(lin)} linear patch{'es' if len(lin) != 1 else ''} on the tract ({', '.join(sorted({p['label'].lower() for p in lin}))}) — a road, a drive, a pipeline or a line's corridor reads this way")
    hard_on = [p for p in ps if p.get("kind") == "hard" and p.get("on_tract")]
    if hard_on:
        out.append(f"{len(hard_on)} bright patch{'es' if len(hard_on) != 1 else ''} on the tract since {m.get('from')} ({sum(p['acres'] for p in hard_on):,.1f} acres) — a roof, paving or bare earth; the roll's improvement value and the aerial say which")
    if m.get("season_mismatch"):
        out.append(f"the two photographs are {m.get('season_months_apart')} months apart in the calendar ({m.get('date_from')} and {m.get('date_to')}) — a vegetation difference may be the season, not the ground")
    s = m.get("sensitivity") or {}
    if s:
        ks = sorted(s, key=float)
        out.append(f"sensitivity: {s[ks[0]]['on_tract_acres']:,.1f} / {t.get('on_tract_acres', 0):,.1f} / {s[ks[-1]]['on_tract_acres']:,.1f} acres on the tract at k = {ks[0]} / {m.get('thresholds', {}).get('k', K):g} / {ks[-1]}"
                   + (" — a fragile detection; read the photographs, not the count" if m.get("fragile") else " — a firm count"))
    if m.get("shift_m"):
        out.append(f"the later orthophoto was shifted {m['shift_m']:,.1f} m onto the earlier before the comparison")
    return out


def overlay(m: dict | None) -> dict:
    if not m or not m.get("outline"):
        return {}
    t = m.get("totals") or {}
    on = t.get("on_tract") or {}
    return {"change.from": m.get("from"), "change.to": m.get("to"), "change.on_tract_acres": t.get("on_tract_acres"), "change.around_acres": t.get("around_acres"),
            "change.kinds": [KINDS[k]["label"].lower() for k in ORDER if on.get(k)], "change.hard_acres": on.get("hard", 0.0), "change.cleared_acres": on.get("cleared", 0.0),
            "change.water_acres": on.get("water_new", 0.0), "change.fragile": bool(m.get("fragile")), "change.season_mismatch": bool(m.get("season_mismatch"))}


def alt_text(m: dict, county: str, apn: str) -> str:
    t = m.get("totals") or {}
    return (f"Three aerial panels of {county} parcel {apn}, about {m.get('side_m', 0):,.0f} m across: NAIP {m.get('date_from')}, NAIP {m.get('date_to')}, and the later photograph with the changes painted — "
            + (f"{t.get('on_tract_acres', 0):,.1f} acres of change on the tract ({_kinds_line(t.get('on_tract') or {}) or 'none'}) and {t.get('around_acres', 0):,.1f} around it" if m.get("outline") else "no outline held, so the tract is not told from its neighbours")
            + "; orange cleared, red new hard surface, blue new water, purple water gone, green greened; what the camera saw on two days, not a survey.")


def summary(m: dict | None) -> dict | None:
    if not m:
        return None
    return {k: v for k, v in m.items() if k not in ("png", "scenes", "fetched")}
